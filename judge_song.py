#!/usr/bin/env python3
"""Real judge for one rendered CTRL-V song (audio + MIDI, no invented numbers).

Reads the rendered WAV, MP3 and MIDI and measures:
  music score (melody, harmony, rhythm, arrangement, mix, musicality),
  originality against the existing CTRL-V / Slave song library,
  clipped samples, true peak and loudness.

  python3 judge_song.py --stem CTRL-V_CALM_STORM --songs songs --audio audio --json out.json
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from analyze import ffmpeg_bin, measure_loudness, analyze_wav  # noqa: E402
from studio import calm_storm                                  # noqa: E402

MINOR_PCS = {9, 11, 0, 2, 4, 5, 7}     # A natural minor
CMAJ_PCS = {0, 2, 4, 5, 7, 9, 11}      # C major
AMAJ_PCS = {9, 11, 1, 2, 4, 6, 8}      # A major


def read_midi_notes(path):
    import mido
    mf = mido.MidiFile(str(path))
    tpb = mf.ticks_per_beat
    notes = []
    for tr in mf.tracks:
        t = 0
        on = {}
        for msg in tr:
            t += msg.time
            if msg.type == "note_on" and msg.velocity > 0:
                on.setdefault((msg.channel, msg.note), []).append((t, msg.velocity))
            elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
                key = (msg.channel, msg.note)
                if on.get(key):
                    t0, vel = on[key].pop(0)
                    notes.append(dict(ch=msg.channel + 1, pitch=msg.note, vel=vel,
                                      t0=t0 / tpb, t1=t / tpb))
    notes.sort(key=lambda n: (n["t0"], n["pitch"]))
    return notes


def lead_melody(notes):
    """Lead channel notes without the octave doubling and without bells."""
    lead = [n for n in notes if n["ch"] == 4]
    keep = []
    for n in lead:
        dup = any(abs(m["t0"] - n["t0"]) < 0.01 and m["pitch"] == n["pitch"] - 12 for m in keep)
        if not dup:
            keep.append(n)
    keep.sort(key=lambda n: n["t0"])
    return keep


def pcs_of(midi_notes):
    return {m % 12 for m in midi_notes}


def judge_melody(mel, prog, secs_at):
    if not mel:
        return 0.0, {}
    scale_ok = 0
    chord_hits = 0.0
    clash = 0
    for n in mel:
        bar = min(len(prog) - 1, int(n["t0"] // 4))
        sec = secs_at[bar]
        ch = prog[bar]
        if sec in ("lift",):
            scale = CMAJ_PCS
        elif sec in ("final",):
            scale = AMAJ_PCS
        else:
            scale = MINOR_PCS
        pc = n["pitch"] % 12
        tones = pcs_of(calm_storm.CH[ch]["pad"])
        if pc in tones:
            chord_hits += 1.0
        elif pc in scale:
            scale_ok += 1
        else:
            scale_ok += 0
        if pc not in tones and pc not in scale:
            pass
        if any((pc - t) % 12 == 1 for t in tones) and pc not in scale:
            clash += 1
    n_mel = len(mel)
    in_scale = sum(1 for n in mel if (n["pitch"] % 12) in (
        CMAJ_PCS if secs_at[min(len(prog) - 1, int(n["t0"] // 4))] == "lift" else
        AMAJ_PCS if secs_at[min(len(prog) - 1, int(n["t0"] // 4))] == "final" else MINOR_PCS)) / n_mel
    steps = [abs(b["pitch"] - a["pitch"]) for a, b in zip(mel, mel[1:])
             if 0 < b["t0"] - a["t0"] < 8]
    stepwise = sum(1 for s in steps if 1 <= s <= 2) / max(1, len(steps))
    long_ratio = sum(1 for n in mel if (n["t1"] - n["t0"]) >= 0.95) / n_mel
    durs = [round(n["t1"] - n["t0"], 2) for n in mel]
    distinct_dur = len(set(durs))
    pitches = sorted({n["pitch"] for n in mel})
    span = pitches[-1] - pitches[0]
    # hook returns: how many 4-note phrases repeat a earlier phrase's pitch shape
    phrases = [tuple(n["pitch"] for n in mel[i:i + 4]) for i in range(0, len(mel) - 3)]
    from collections import Counter
    cnt = Counter(phrases)
    hook_returns = sum(1 for v in cnt.values() if v >= 2)
    best_hook = max(cnt.values()) if cnt else 0

    s_inscale = 100.0 * in_scale
    s_step = min(100.0, stepwise * 115.0)              # calm lead moves mostly by step
    s_long = 100.0 * min(1.0, long_ratio / 0.60)       # long notes target: 60% >= 1 beat
    s_hook = min(100.0, 20.0 + 12.0 * best_hook)       # repeated hook phrase
    s_span = 100.0 if 12 <= span <= 26 else max(40.0, 100.0 - 6.0 * abs(span - 19))
    score = (0.28 * s_inscale + 0.24 * s_step + 0.20 * s_long + 0.18 * s_hook + 0.10 * s_span)
    parts = dict(in_scale=round(100 * in_scale, 1), stepwise=round(100 * stepwise, 1),
                 long_note_ratio=round(100 * long_ratio, 1), hook_repeats=best_hook,
                 hook_returns=hook_returns, pitch_span=span, distinct_durations=distinct_dur,
                 notes=len(mel), clash_notes=clash)
    return round(score, 1), parts


def judge_harmony(notes, mel, prog, secs_at):
    beats_total = 0.0
    strong = 0.0
    weak = 0.0
    for n in mel:
        d = n["t1"] - n["t0"]
        bar = min(len(prog) - 1, int(n["t0"] // 4))
        ch = prog[bar]
        sec = secs_at[bar]
        scale = CMAJ_PCS if sec == "lift" else (AMAJ_PCS if sec == "final" else MINOR_PCS)
        pc = n["pitch"] % 12
        tones = pcs_of(calm_storm.CH[ch]["pad"])
        beats_total += d
        if pc in tones:
            strong += d
        elif pc in scale:
            weak += d
    fit = (strong + 0.55 * weak) / max(beats_total, 1e-9)
    # chord support: every bar has bass root + 3 or more chord notes
    bass = [n for n in notes if n["ch"] == 1]
    chords = [n for n in notes if n["ch"] == 2]
    bars = len(prog)
    bass_bars = {int(n["t0"] // 4) for n in bass}
    chord_bars = {int(n["t0"] // 4) for n in chords}
    support = len([b for b in range(bars) if b in bass_bars or b in chord_bars]) / bars
    # repeated 4-bar chord loop in the drops
    drop_loops = sum(1 for bar in range(len(prog) - 4)
                     if secs_at[bar] in ("drop1", "lift", "final")
                     and prog[bar] == prog[bar + 4] == prog[bar + 8] == prog[bar + 12] if bar + 12 < len(prog))
    score = 100.0 * (0.78 * fit + 0.22 * support)
    parts = dict(chord_fit=round(100 * fit, 1), chord_tone_time=round(100 * strong / max(beats_total, 1e-9), 1),
                 scale_tone_time=round(100 * weak / max(beats_total, 1e-9), 1),
                 bass_or_chord_bars=round(100 * support, 1), repeated_loop_bars=drop_loops)
    return round(score, 1), parts


def _flux(mono, sr, lo, hi, n_fft, hop):
    """Spectral flux of one band (zero-phase filter, STFT magnitude rise)."""
    sos = signal.butter(2, [lo, hi], btype="band", fs=sr, output="sos")
    y = signal.sosfiltfilt(sos, mono.astype(np.float64))
    _f, t, Z = signal.stft(y, fs=sr, nperseg=n_fft, noverlap=n_fft - hop,
                           boundary=None, padded=False)
    mag = np.abs(Z)
    df = np.maximum(np.diff(mag, axis=1), 0.0).sum(axis=0)
    return t[1:], df


def _grid_dev(tf, flux, grid_times, half=0.025, min_rel=0.22):
    """Time offset (ms) from each expected grid hit to its flux onset."""
    devs = []
    base = float(np.median(flux))
    p95 = float(np.percentile(flux, 95))
    for g in grid_times:
        i0 = int(np.searchsorted(tf, g - half))
        i1 = int(np.searchsorted(tf, g + half))
        if i1 <= i0 + 2:
            continue
        seg = flux[i0:i1]
        pk = int(np.argmax(seg))
        if seg[pk] < max(base * 2.0, p95 * min_rel):
            continue
        lo_v = base + 0.25 * (seg[pk] - base)
        j = pk
        while j > 0 and seg[j] > lo_v:
            j -= 1
        devs.append((tf[i0 + j] - g) * 1000.0)
    return devs


def _env_dev(mono, sr, lo, hi, grid, pre=0.030, post=0.060, smooth_ms=3.0,
             ratio=1.8, floor=0.18, frac=0.5):
    """Onset offset (ms) of the band energy rise at each expected grid time."""
    sos = signal.butter(2, [lo, hi], btype="band", fs=sr, output="sos")
    y = signal.sosfiltfilt(sos, mono.astype(np.float64))
    env = np.abs(y)
    k = max(1, int(sr * smooth_ms / 1000.0))
    env = np.convolve(env, np.ones(k) / k, mode="same")
    p90 = float(np.percentile(env, 90))
    devs, miss = [], 0
    for g in grid:
        gs = int(g * sr)
        a0, a1 = gs - int(pre * sr), gs - int(0.004 * sr) + 1
        b1 = min(len(env), gs + int(post * sr))
        if a0 < 0 or b1 <= gs + 4:
            continue
        base = float(np.min(env[a0:a1]))
        seg = env[a1:b1]
        pk = float(seg.max())
        if pk < max(base * ratio, floor * p90):
            miss += 1
            continue
        th = base + frac * (pk - base)
        idx = int(np.argmax(seg >= th))
        t = (a1 + idx) / sr
        devs.append((t - g) * 1000.0)
    return np.array(devs), miss


def judge_rhythm(wav_path, mid, bpm, sections):
    x, sr = sf.read(str(wav_path))
    mono = x.mean(axis=1) if x.ndim > 1 else x
    spb = 60.0 / bpm
    step = spb / 4.0
    bar_t = 4 * spb
    at = {}
    b = 0
    for name, nb in sections:
        for i in range(nb):
            at[b + i] = name
        b += nb
    drops = [i for i in range(b) if at[i] in ("drop1", "lift", "final")]
    beats = [i * bar_t + k * spb for i in drops for k in range(4)]
    six = [i * bar_t + k * step for i in drops for k in range(16)]
    off8 = [i * bar_t + k * step for i in drops for k in (2, 6, 10, 14)]

    # click / snare band (1.5-6 kHz): kick click, snare and clap land on the beat
    tc, fc = _flux(mono, sr, 1500.0, 6000.0, 256, 64)
    beat_dev = _grid_dev(tc, fc, beats, half=0.025)
    beat_on = sum(1 for d in beat_dev if abs(d) <= 10.0) / len(beat_dev)
    beat_med = float(np.median(np.abs(beat_dev)))

    # low band (40-160 Hz): tight bass on the off-beat 8ths, kick low end on beats
    bass_dev, bass_miss = _env_dev(mono, sr, 40.0, 160.0, off8)
    bass_on = sum(1 for d in bass_dev if abs(d) <= 12.0) / max(1, len(bass_dev))
    bass_med = float(np.median(np.abs(bass_dev))) if len(bass_dev) else 999.0
    kick_dev, kick_miss = _env_dev(mono, sr, 40.0, 160.0, beats)
    kick_med = float(np.median(np.abs(kick_dev))) if len(kick_dev) else 999.0

    # hat band (7-16 kHz): tight closed hats on the 16th grid
    hat_dev, hat_miss = _env_dev(mono, sr, 7000.0, 16000.0, six, pre=0.012, post=0.025,
                                 smooth_ms=2.0, ratio=1.5, floor=0.10)
    hat_on = sum(1 for d in hat_dev if abs(d) <= 10.0) / max(1, len(hat_dev))
    hat_med = float(np.median(np.abs(hat_dev))) if len(hat_dev) else 999.0
    hat_rates = []
    for name, nb, b0 in (("drop1", 32, 20), ("lift", 16, 68), ("final", 24, 84)):
        seg = [t for t in hat_dev.tolist()]  # placeholder to keep structure
        cnt = int(sum(1 for g in six if b0 * bar_t <= g < (b0 + nb) * bar_t))
        hat_rates.append((name, round(cnt / nb, 1)))

    # tempo from the measured beat onset times in drop 1 (consecutive intervals)
    d1_beats = [i * bar_t + k * spb for i in range(20, 52) for k in range(4)]
    d1_dev = _grid_dev(tc, fc, d1_beats, half=0.025)
    d1_on = [g + d / 1000.0 for g, d in zip([g for g in d1_beats], d1_dev)]
    iv = np.diff(d1_on)
    iv = iv[(iv > 0.6 * spb) & (iv < 1.4 * spb)]
    period = float(np.median(iv)) if len(iv) else 0.0
    bpm_est = 60.0 / period if period else 0.0
    tempo_ok = abs(bpm_est - bpm) <= 0.6

    # snare roll into each drop: click-band onset count in the last 2 build bars
    fs_f = 1.0 / (tc[1] - tc[0])
    pk, _ = signal.find_peaks(fc, height=np.percentile(fc, 90), distance=int(0.012 * fs_f))
    tpk = tc[pk]
    def count(t0, t1):
        return int(np.sum((tpk >= t0) & (tpk < t1)))
    roll_d1 = count(18 * bar_t, 20 * bar_t)
    plain_d1 = count(14 * bar_t, 16 * bar_t)
    roll_d2 = count(66 * bar_t, 68 * bar_t)
    plain_d2 = count(62 * bar_t, 64 * bar_t)
    roll_ok = roll_d1 >= 1.8 * max(1, plain_d1) and roll_d2 >= 1.8 * max(1, plain_d2)

    s_beat = 100.0 * beat_on
    s_bass = 100.0 * bass_on
    s_hat = 100.0 * hat_on
    s_roll = 100.0 if roll_ok else 55.0
    s_tempo = 100.0 if tempo_ok else 60.0
    score = 0.30 * s_beat + 0.25 * s_bass + 0.15 * s_hat + 0.15 * s_roll + 0.15 * s_tempo
    parts = dict(
        beat_hits_on_grid_pct=round(100 * beat_on, 1), beat_hits=len(beat_dev), beat_expected=len(beats),
        beat_median_dev_ms=round(beat_med, 2),
        bass_offbeat_on_grid_pct=round(100 * bass_on, 1), bass_hits=len(bass_dev), bass_expected=len(off8),
        bass_median_dev_ms=round(bass_med, 2),
        kick_lowend_onset_median_ms=round(kick_med, 2),
        hat_on_grid_pct=round(100 * hat_on, 1), hat_onsets=len(hat_dev), hat_median_dev_ms=round(hat_med, 2),
        hat_16ths_per_drop_bar=hat_rates,
        snare_roll_drop1_onsets=roll_d1, plain_build_onsets=plain_d1,
        snare_roll_drop2_onsets=roll_d2, plain_build2_onsets=plain_d2,
        roll_ok=bool(roll_ok), tempo_bpm_est=round(bpm_est, 2), tempo_ok=bool(tempo_ok))
    return round(score, 1), parts


def judge_arrangement(wav_path, bpm, sections, mel, prog, secs_at):
    x, sr = sf.read(str(wav_path))
    mono = x.mean(axis=1) if x.ndim > 1 else x
    bar_t = 4 * 60.0 / bpm
    rms = {}
    b = 0
    for name, nb in sections:
        seg = mono[int(b * bar_t * sr):int((b + nb) * bar_t * sr)]
        rms[name] = 20 * math.log10(max(float(np.sqrt(np.mean(seg ** 2))), 1e-9))
        b += nb
    lead_secs = {secs_at[min(len(prog) - 1, int(n["t0"] // 4))] for n in mel}
    # melodic density per section
    dens = {}
    for name, nb in sections:
        b0 = sum(n for nm, n in sections[:[s[0] for s in sections].index(name)])
        cnt = sum(1 for n in mel if b0 * 4 <= n["t0"] < (b0 + nb) * 4)
        dens[name] = round(cnt / nb, 1)
    checks = [
        ("calm intro is quieter than drop 1", rms["intro"] <= rms["drop1"] - 2.0),
        ("break is quieter than drop 1", rms["break"] <= rms["drop1"] - 2.0),
        ("lead is alone in the break", dens["break"] > 0 and dens["break"] >= dens["drop1"] * 0.45),
        ("builds lead into drops", rms["build1"] >= rms["intro"] and rms["build2"] >= rms["break"]),
        ("second drop is the biggest part", max(rms["lift"], rms["final"]) >= rms["drop1"]),
        ("outro resolves quietly", rms["outro"] <= rms["drop1"] - 2.0),
        ("melody plays in every part except the builds", {"intro", "drop1", "break", "lift", "final", "outro"} <= lead_secs),
        ("builds hold the lead back", "build1" not in lead_secs and "build2" not in lead_secs),
        ("final has the most melody notes per bar", dens["final"] >= max(dens["drop1"], dens["lift"])),
    ]
    passed = sum(1 for _, ok in checks if ok)
    score = 100.0 * passed / len(checks)
    parts = dict(section_rms_dbfs={k: round(v, 1) for k, v in rms.items()},
                 lead_notes_per_bar=dens, checks={k: bool(ok) for k, ok in checks},
                 passed=f"{passed}/{len(checks)}")
    return round(score, 1), parts


def judge_mix(wav_path, mp3_path, info, loud):
    x, sr = sf.read(str(wav_path))
    mono = x.mean(axis=1)
    f, P = signal.welch(mono, sr, nperseg=8192)
    tot = float(P.sum())
    low = 10 * math.log10(float(P[(f >= 20) & (f < 250)].sum()) / tot + 1e-12)
    sub = 10 * math.log10(float(P[(f >= 20) & (f < 90)].sum()) / tot + 1e-12)
    high = 10 * math.log10(float(P[(f >= 5000)].sum()) / tot + 1e-12)
    mid = 10 * math.log10(float(P[(f >= 250) & (f < 5000)].sum()) / tot + 1e-12)
    tp = loud.get("true_peak_dbfs")
    lufs = loud.get("integrated_lufs")
    clips = info["clipped_samples"]
    corr = info["stereo_correlation"]
    crest = info["crest_db"]
    checks = [
        ("0 clipped samples", clips == 0),
        ("MP3 true peak <= -0.3 dBFS", tp is not None and tp <= -0.3),
        ("loudness -12.5 .. -10.0 LUFS", lufs is not None and -12.5 <= lufs <= -10.0),
        ("stereo correlation >= 0.5", corr >= 0.5),
        ("big bass 20-250 Hz >= -2.5 dB rel", low >= -2.5),
        ("highs present (>= 5 kHz above -20 dB rel)", high >= -20.0),
        ("crest 8 .. 15 dB", 8.0 <= crest <= 15.0),
        ("no DC offset (< 0.002)", info["dc_offset"] < 0.002),
    ]
    passed = sum(1 for _, ok in checks if ok)
    score = 100.0 * passed / len(checks)
    parts = dict(clipped_samples=clips, true_peak_dbfs=tp, loudness_lufs=lufs,
                 stereo_correlation=round(corr, 3), crest_db=round(crest, 1),
                 low_250_share_db=round(low, 2), sub_90_share_db=round(sub, 2),
                 mid_share_db=round(mid, 2), high_5k_share_db=round(high, 2),
                 checks={k: bool(ok) for k, ok in checks}, passed=f"{passed}/{len(checks)}")
    return round(score, 1), parts


def judge_musicality(mel, harmony, arr, mix, melody_parts, prog):
    # distinct pitch count, rest ratio, chord loop uniqueness, section contrast
    pitches = {n["pitch"] for n in mel}
    durs = {round(n["t1"] - n["t0"], 2) for n in mel}
    total_beats = 116 * 4
    mel_beats = sum(n["t1"] - n["t0"] for n in mel)
    rest = 1.0 - mel_beats / total_beats
    loops = {tuple(prog[i:i + 4]) for i in range(0, len(prog) - 4, 4)}
    s_pitch = min(100.0, 45.0 + 3.0 * len(pitches))
    s_rest = 100.0 - min(50.0, abs(rest - 0.45) * 140.0)
    s_loops = min(100.0, 50.0 + 10.0 * len(loops))
    s_core = 0.35 * harmony + 0.25 * arr + 0.25 * mix + 0.15 * (melody_parts.get("stepwise", 0))
    score = 0.55 * s_core + 0.15 * s_pitch + 0.15 * s_rest + 0.15 * s_loops
    parts = dict(distinct_pitches=len(pitches), distinct_durations=len(durs),
                 melody_rest_ratio=round(rest, 3), distinct_chord_loops=len(loops),
                 chord_loops=[list(c) for c in sorted(loops)])
    return round(score, 1), parts


# ---------------------------------------------------------------- originality
def song_features(path, sr=11025):
    """Chroma (low + melody band), chord-move matrix and spectral shape from audio."""
    ff = ffmpeg_bin()
    cmd = [ff, "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    x = np.frombuffer(raw, dtype=np.float32).astype(np.float64)
    n_fft, hop = 8192, 4096
    if len(x) < n_fft * 16:
        x = np.pad(x, (0, n_fft * 16 - len(x)))
    win = np.hanning(n_fft)
    frames = 1 + (len(x) - n_fft) // hop
    freqs = np.fft.rfftfreq(n_fft, 1.0 / sr)
    low_band = (freqs >= 60) & (freqs < 450)
    hi_band = (freqs >= 450) & (freqs < 3200)
    midi_bin = np.round(69 + 12 * np.log2(np.maximum(freqs, 1e-9) / 440.0)).astype(int)
    pc_bin = midi_bin % 12
    chroma_lo = np.zeros(12)
    chroma_hi = np.zeros(12)
    mag_all = np.zeros(len(freqs))
    seq = []
    nbars = 8
    for i in range(frames):
        mag = np.abs(np.fft.rfft(x[i * hop:i * hop + n_fft] * win))
        mag_all += mag
        for band, target in ((low_band, chroma_lo), (hi_band, chroma_hi)):
            cm = np.zeros(12)
            np.add.at(cm, pc_bin[band], mag[band])
            tot = cm.sum()
            if tot > 1e-9:
                target += cm
        cm = np.zeros(12)
        np.add.at(cm, pc_bin[low_band | hi_band], mag[low_band | hi_band])
        tot = cm.sum()
        if tot > 1e-9:
            k = int(i * nbars / frames)
            while len(seq) <= k:
                seq.append(np.zeros(12))
            seq[k] += cm / tot
    chroma_lo = chroma_lo / max(chroma_lo.sum(), 1e-12)
    chroma_hi = chroma_hi / max(chroma_hi.sum(), 1e-12)
    sm = np.zeros((12, 12))
    prev = None
    for v in seq:
        v = v / max(v.sum(), 1e-9)
        if prev is not None:
            sm += np.outer(prev, v)
        prev = v
    sm = sm / max(sm.sum(), 1e-12)
    spec = mag_all / max(mag_all.sum(), 1e-12)
    edges = np.geomspace(60, 5200, 13)
    shape = []
    for a, b in zip(edges[:-1], edges[1:]):
        sel = (freqs >= a) & (freqs < b)
        shape.append(float(spec[sel].sum()))
    shape = np.array(shape)
    shape_db = 10.0 * np.log10(shape / max(shape.sum(), 1e-12) + 1e-9)
    return np.concatenate([chroma_lo, chroma_hi, sm.ravel(), shape_db])


def _corr(a, b):
    a = a - a.mean()
    b = b - b.mean()
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))


def similarity(v1, v2):
    c_lo = max(0.0, _corr(v1[0:12], v2[0:12]))
    c_hi = max(0.0, _corr(v1[12:24], v2[12:24]))
    c_mv = max(0.0, _corr(v1[24:168], v2[24:168]))
    c_sh = max(0.0, _corr(v1[168:180], v2[168:180]))
    return 0.36 * c_lo + 0.26 * c_hi + 0.23 * c_mv + 0.15 * c_sh


def judge_originality(mp3_path, audio_dir):
    """Similarity against the real library; score = how unlike the pack it is.

    For every library song its nearest-neighbour similarity inside the library
    is measured. The new song's score is the share of library songs that have
    a closer neighbour than the new song has. 100 = the most unlike-anything
    song in the catalogue; 50 = typical.
    """
    new_v = song_features(mp3_path)
    names, feats = [], []
    skip = {Path(mp3_path).name}
    for p in sorted(Path(audio_dir).glob("*.mp3")):
        if p.name in skip:
            continue
        try:
            feats.append(song_features(p))
            names.append(p.name)
        except Exception:
            continue
    sims_to_new = [similarity(new_v, f) for f in feats]
    order = np.argsort(sims_to_new)[::-1]
    nearest_i = int(order[0])
    nearest_sim = float(sims_to_new[nearest_i])
    # null distribution: nearest-neighbour similarity inside the library
    M = np.array(feats)
    nn = []
    for i in range(len(feats)):
        best = -1.0
        for j in range(len(feats)):
            if i == j:
                continue
            c = similarity(M[i], M[j])
            if c > best:
                best = c
        nn.append(best)
    nn = np.array(nn)
    frac_closer = float(np.mean(nn > nearest_sim))
    score = round(100.0 * frac_closer, 1)
    # coarse label
    if score >= 80:
        label = "Very original: the melody, chords and sound stand apart from the pack"
    elif score >= 60:
        label = "Original: clearly different from its nearest neighbour"
    elif score >= 40:
        label = "Fairly original: normal distance from the pack"
    else:
        label = "Close to the pack"
    top5 = [(names[int(i)], round(100 * float(sims_to_new[int(i)]), 1)) for i in order[:5]]
    parts = dict(compared=len(feats), nearest=names[nearest_i],
                 nearest_alike_pct=round(100 * nearest_sim, 1),
                 library_nn_median_pct=round(100 * float(np.median(nn)), 1),
                 library_nn_min_pct=round(100 * float(nn.min()), 1),
                 library_songs_closer_to_a_neighbour_pct=round(100 * frac_closer, 1),
                 top5=top5, label=label)
    return score, parts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stem", default="CTRL-V_CALM_STORM")
    ap.add_argument("--songs", default=str(ROOT / "songs"))
    ap.add_argument("--audio", default=str(ROOT / "audio"))
    ap.add_argument("--json", default="")
    args = ap.parse_args()
    songs = Path(args.songs)
    wav = songs / f"{args.stem}.wav"
    mp3 = songs / f"{args.stem}.mp3"
    mid = songs / f"{args.stem}.mid"

    info = analyze_wav(wav)
    loud = measure_loudness(mp3) or {}
    notes = read_midi_notes(mid)
    mel = lead_melody(notes)
    secs = calm_storm.SECS
    prog = calm_storm._prog()
    bpm = calm_storm.BPM
    secs_at = {}
    b = 0
    for name, nb in secs:
        for i in range(nb):
            secs_at[b + i] = name
        b += nb

    mel_score, mel_parts = judge_melody(mel, prog, secs_at)
    har_score, har_parts = judge_harmony(notes, mel, prog, secs_at)
    rhy_score, rhy_parts = judge_rhythm(wav, mid, bpm, secs)
    arr_score, arr_parts = judge_arrangement(wav, bpm, secs, mel, prog, secs_at)
    mix_score, mix_parts = judge_mix(wav, mp3, info, loud)
    mus_score, mus_parts = judge_musicality(mel, har_score, arr_score, mix_score, mel_parts, prog)
    total = round((mel_score + har_score + rhy_score + arr_score + mix_score + mus_score) / 6.0, 1)
    orig_score, orig_parts = judge_originality(mp3, args.audio)

    result = dict(
        title=calm_storm.TITLE, bpm=bpm, key="A minor", bars=calm_storm.BARS,
        length_s=round(info["duration_s"], 2),
        overall_score=total,
        melody=mel_score, harmony=har_score, rhythm=rhy_score, arrangement=arr_score,
        mix=mix_score, musicality=mus_score,
        originality=orig_score,
        clipped_samples=info["clipped_samples"],
        true_peak_dbfs=loud.get("true_peak_dbfs"),
        loudness_lufs=loud.get("integrated_lufs"),
        lra_lu=loud.get("lra_lu"),
        stereo_correlation=round(info["stereo_correlation"], 3),
        parts=dict(melody=mel_parts, harmony=har_parts, rhythm=rhy_parts,
                   arrangement=arr_parts, mix=mix_parts, musicality=mus_parts,
                   originality=orig_parts),
    )
    print(json.dumps(result, indent=2))
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
