#!/usr/bin/env python3
"""Loop judge for the CTRL-V SPACE SHOOTER DEMO SONGS_FOR_GAME set (real measurements).

Reads the rendered WAV, MP3 and MIDI of each game loop and measures:
  music score (melody, harmony, rhythm, arrangement/loop, mix, musicality),
  originality against the existing CTRL-V / Slave song library,
  clipped samples, true peak and loudness.

It reuses the measurement code of judge_song.py (same flux, onset, mix and
similarity functions) and adds loop checks: the loop end must join its own
start with no click, no gap, and the same band balance as the loop body.

  .venv/bin/python judge_loop.py --songs scratch/songs --audio audio --json scratch/judge_loops.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from analyze import analyze_wav, measure_loudness                      # noqa: E402
from judge_song import (_env_dev, _flux, _grid_dev, judge_mix, lead_melody,  # noqa: E402
                        pcs_of, read_midi_notes, similarity, song_features)
from studio import space_shooter_demo as ssd                           # noqa: E402


def rms_db(x):
    return 20.0 * math.log10(max(float(np.sqrt(np.mean(np.asarray(x, dtype=np.float64) ** 2))), 1e-9))


def band_db(seg, sr, lo, hi):
    m = seg.mean(axis=1) if seg.ndim > 1 else seg
    f, P = signal.welch(m, sr, nperseg=min(2048, len(m)))
    return 10.0 * math.log10(float(P[(f >= lo) & (f < hi)].sum()) + 1e-12)


def judge_loop_seam(wav_path, bpm, bars):
    x, sr = sf.read(str(wav_path))
    x = np.asarray(x, dtype=np.float64)
    n = len(x)
    expected = bars * 4 * 60.0 / bpm
    d = np.abs(np.diff(x, axis=0)).max(axis=1)
    med, p999 = float(np.median(d)), float(np.percentile(d, 99.9))
    dd = np.abs(np.diff(x, n=2, axis=0)).max(axis=1)
    slope_p999 = float(np.percentile(dd, 99.9))
    jump = float(np.abs(x[0] - x[-1]).max())
    slope = float(np.abs((x[1] - x[0]) - (x[-1] - x[-2])).max())
    w = int(0.05 * sr)
    r_all = rms_db(x)
    r_seam = rms_db(np.concatenate([x[-w // 2:], x[:w // 2]]))
    w3 = int(0.25 * sr)
    r_start, r_end = rms_db(x[:w3]), rms_db(x[-w3:])
    w2 = int(0.50 * sr)
    lo_s, lo_e = band_db(x[:w2], sr, 40, 160), band_db(x[-w2:], sr, 40, 160)
    hi_s, hi_e = band_db(x[:w2], sr, 1000, 5000), band_db(x[-w2:], sr, 1000, 5000)
    r_last1s = rms_db(x[-sr:])
    checks = {
        "loop length is a whole number of bars": abs(n / sr - expected) < 0.0005,
        "no click: seam jump <= 6x median step": jump <= 6.0 * med,
        "no click: seam jump <= loop p99.9 step": jump <= p999,
        "slope continuous: seam slope <= loop p99.9 curve change": slope <= slope_p999 and slope <= 16.0 * med,
        "no gap or drop: seam RMS within 3 dB of adjacent 250 ms": abs(r_seam - 0.5 * (r_start + r_end)) <= 3.0,
        "tail and head loudness fit (250 ms RMS within 4 dB)": abs(r_start - r_end) <= 4.0,
        "low band fits across seam (0.5 s, within 6 dB)": abs(lo_s - lo_e) <= 6.0,
        "high band fits across seam (0.5 s, within 6 dB)": abs(hi_s - hi_e) <= 6.0,
        "last second is alive (RMS within 6 dB of loop RMS)": r_last1s >= r_all - 6.0,
    }
    passed = sum(1 for v in checks.values() if v)
    score = round(100.0 * passed / len(checks), 1)
    parts = dict(checks={k: bool(v) for k, v in checks.items()}, passed=f"{passed}/{len(checks)}",
                 loop_seconds=round(n / sr, 4), expected_seconds=round(expected, 4),
                 seam_jump=jump, median_step=med, p999_step=p999, slope_p999=slope_p999,
                 seam_slope=slope, seam_rms_db=round(r_seam, 2), loop_rms_db=round(r_all, 2),
                 start_250ms_db=round(r_start, 2), end_250ms_db=round(r_end, 2),
                 low_start_end_db=[round(lo_s, 2), round(lo_e, 2)],
                 high_start_end_db=[round(hi_s, 2), round(hi_e, 2)],
                 last_1s_rms_db=round(r_last1s, 2))
    return score, parts


def judge_melody_loop(mel, tonic, prog, chord_of):
    if not mel:
        return 0.0, {}
    scale = {(tonic + o) % 12 for o in ssd.DEG}
    n_mel = len(mel)
    in_scale = sum(1 for n in mel if (n["pitch"] % 12) in scale) / n_mel
    tones_hit = 0.0
    clash = 0
    for n in mel:
        bar = min(len(prog) - 1, int(n["t0"] // 4))
        pc = n["pitch"] % 12
        tones = pcs_of(chord_of[prog[bar]]["pad"])
        if pc in tones:
            tones_hit += 1.0
        elif pc not in scale and any((pc - t) % 12 == 1 for t in tones):
            clash += 1
    steps = [abs(b["pitch"] - a["pitch"]) for a, b in zip(mel, mel[1:]) if 0 < b["t0"] - a["t0"] < 8]
    stepwise = sum(1 for s in steps if 1 <= s <= 2) / max(1, len(steps))
    leap = sum(1 for s in steps if 3 <= s <= 7) / max(1, len(steps))
    durs = {round(n["t1"] - n["t0"], 2) for n in mel}
    pitches = sorted({n["pitch"] for n in mel})
    span = pitches[-1] - pitches[0]
    from collections import Counter
    phrases = [tuple(n["pitch"] for n in mel[i:i + 4]) for i in range(0, len(mel) - 3)]
    cnt = Counter(phrases)
    best_hook = max(cnt.values()) if cnt else 0
    total_beats = (max(n["t1"] for n in mel) // 4 + 1) * 4
    loop_beats = 4 * 32  # filled by caller check below
    s_in = 100.0 * in_scale
    s_tone = 100.0 * tones_hit / n_mel
    s_hook = min(100.0, 20.0 + 12.0 * best_hook)
    # game lead: a healthy mix of steps and small leaps
    mix_ok = 1.0 - min(1.0, abs(stepwise - 0.55) / 0.45)
    s_move = 100.0 * (0.55 + 0.45 * mix_ok)
    s_dur = min(100.0, 30.0 + 12.0 * len(durs))
    s_span = 100.0 if 12 <= span <= 28 else max(40.0, 100.0 - 6.0 * abs(span - 20))
    score = (0.24 * s_in + 0.16 * s_tone + 0.20 * s_hook + 0.16 * s_move + 0.14 * s_dur + 0.10 * s_span)
    parts = dict(in_scale_pct=round(100 * in_scale, 1), chord_tone_pct=round(100 * tones_hit / n_mel, 1),
                 clash_notes=clash, stepwise_pct=round(100 * stepwise, 1), leap_pct=round(100 * leap, 1),
                 hook_phrase_repeats=best_hook, distinct_durations=len(durs), pitch_span=span,
                 notes=len(mel), pitches=len(pitches))
    return round(score, 1), parts


def judge_harmony_loop(notes, mel, prog, chord_of):
    beats_total = strong = weak = 0.0
    for n in mel:
        bar = min(len(prog) - 1, int(n["t0"] // 4))
        d = n["t1"] - n["t0"]
        pc = n["pitch"] % 12
        tones = pcs_of(chord_of[prog[bar]]["pad"])
        beats_total += d
        if pc in tones:
            strong += d
        else:
            weak += d
    fit = (strong + 0.55 * weak) / max(beats_total, 1e-9)
    bars = len(prog)
    bass_bars = {int(n["t0"] // 4) for n in notes if n["ch"] == 1}
    chord_bars = {int(n["t0"] // 4) for n in notes if n["ch"] == 2}
    support = len([b for b in range(bars) if b in bass_bars or b in chord_bars]) / bars
    score = 100.0 * (0.78 * fit + 0.22 * support)
    parts = dict(chord_fit_pct=round(100 * fit, 1), chord_tone_time_pct=round(100 * strong / max(beats_total, 1e-9), 1),
                 bass_or_chord_bars_pct=round(100 * support, 1))
    return round(score, 1), parts


def judge_rhythm_loop(wav_path, bpm, bars, cfg):
    x, sr = sf.read(str(wav_path))
    mono = x.mean(axis=1) if x.ndim > 1 else x
    spb = 60.0 / bpm
    step = spb / 4.0
    bar_t = 4 * spb
    kind = cfg["kind"]
    if kind == "ambient":
        beats = [b * bar_t + k * spb for b in range(bars) for k in (0, 2)]
        off8 = [b * bar_t + k * step for b in range(bars) for k in (2, 6, 10, 14)]
        hats = [b * bar_t + k * step for b in range(bars) for k in range(0, 16, 2)]
    else:
        beats = [b * bar_t + k * spb for b in range(bars) for k in range(4)]
        off8 = [b * bar_t + k * step for b in range(bars) for k in (2, 6, 10, 14)]
        hats = [b * bar_t + k * step for b in range(bars) for k in range(16)]
    tc, fc = _flux(mono, sr, 1500.0, 6000.0, 256, 64)
    beat_dev = _grid_dev(tc, fc, beats, half=0.025)
    beat_on = sum(1 for d in beat_dev if abs(d) <= 10.0) / max(1, len(beat_dev))
    beat_med = float(np.median(np.abs(beat_dev))) if beat_dev else 999.0
    bass_dev, _ = _env_dev(mono, sr, 40.0, 160.0, off8)
    bass_on = sum(1 for d in bass_dev if abs(d) <= 12.0) / max(1, len(bass_dev))
    bass_med = float(np.median(np.abs(bass_dev))) if len(bass_dev) else 999.0
    hat_dev, _ = _env_dev(mono, sr, 7000.0, 16000.0, hats, pre=0.012, post=0.025,
                          smooth_ms=2.0, ratio=1.5, floor=0.10)
    hat_on = sum(1 for d in hat_dev if abs(d) <= 10.0) / max(1, len(hat_dev))
    hat_med = float(np.median(np.abs(hat_dev))) if len(hat_dev) else 999.0
    # tempo from consecutive onsets: kick/snare flux on the beats for the fast
    # loops; for the ambient loop (soft pulse only) from the off-beat bass onsets
    if kind == "ambient":
        on = [g + d / 1000.0 for g, d in zip([g for g in off8][:len(bass_dev)], bass_dev)]
    else:
        b0 = [g for g in beats if g < bars * bar_t / 2][:48]
        dev0 = _grid_dev(tc, fc, b0, half=0.025)
        on = [g + d / 1000.0 for g, d in zip(b0[:len(dev0)], dev0)]
    iv = np.diff(on)
    iv = iv[(iv > 0.6 * spb) & (iv < 1.4 * spb)]
    period = float(np.median(iv)) if len(iv) else 0.0
    bpm_est = 60.0 / period if period else 0.0
    tempo_ok = abs(bpm_est - bpm) <= 0.6
    score = 0.40 * 100.0 * beat_on + 0.30 * 100.0 * bass_on + 0.15 * 100.0 * hat_on + 0.15 * (100.0 if tempo_ok else 60.0)
    parts = dict(beat_hits_on_grid_pct=round(100 * beat_on, 1), beat_hits=len(beat_dev), beat_expected=len(beats),
                 beat_median_dev_ms=round(beat_med, 2),
                 offbeat_bass_on_grid_pct=round(100 * bass_on, 1), bass_hits=len(bass_dev), bass_expected=len(off8),
                 bass_median_dev_ms=round(bass_med, 2),
                 hat_on_grid_pct=round(100 * hat_on, 1), hat_onsets=len(hat_dev), hat_median_dev_ms=round(hat_med, 2),
                 hat_grid="8ths" if kind == "ambient" else "16ths",
                 tempo_bpm_est=round(bpm_est, 2), tempo_ok=bool(tempo_ok))
    return round(score, 1), parts


def judge_arrangement_loop(wav_path, bpm, bars, cfg, mel):
    x, sr = sf.read(str(wav_path))
    mono = x.mean(axis=1) if x.ndim > 1 else x
    bar_t = 4 * 60.0 / bpm
    blocks = []
    for b0 in range(0, bars, 8):
        seg = mono[int(b0 * bar_t * sr):int(min(bars, b0 + 8) * bar_t * sr)]
        blocks.append((f"block{b0 // 8 + 1}", round(rms_db(seg), 1)))
    rv = [v for _, v in blocks]
    spread = max(rv) - min(rv)
    mel_bars = {int(n["t0"] // 4) for n in mel}
    if cfg["kind"] == "ambient":
        # a calm bed should stay steady: a small lift is fine, no big jumps
        first = {"blocks stay steady (RMS spread <= 1.5 dB)": spread <= 1.5}
    else:
        first = {"blocks differ (RMS spread 0.5 .. 6 dB)": 0.5 <= spread <= 6.0}
    checks = {
        **first,
        "no dead block (quietest within 4 dB of loudest)": (max(rv) - min(rv)) <= 4.0,
        "lead plays in >= 75% of bars": len(mel_bars) / bars >= 0.75,
        "melody notes per bar >= 3": len(mel) / bars >= 3.0,
    }
    passed = sum(1 for v in checks.values() if v)
    parts = dict(block_rms_dbfs=dict(blocks), block_spread_db=round(spread, 2),
                 lead_bars_pct=round(100 * len(mel_bars) / bars, 1), lead_notes_per_bar=round(len(mel) / bars, 1),
                 checks={k: bool(v) for k, v in checks.items()}, passed=f"{passed}/{len(checks)}")
    return round(100.0 * passed / len(checks), 1), parts


def judge_musicality_loop(mel, harmony, arr, mix, melody_parts, loop_score):
    pitches = {n["pitch"] for n in mel}
    durs = {round(n["t1"] - n["t0"], 2) for n in mel}
    s_pitch = min(100.0, 40.0 + 3.0 * len(pitches))
    s_core = 0.30 * harmony + 0.25 * arr + 0.25 * mix + 0.20 * loop_score
    s_mel = 0.6 * melody_parts.get("move", 0) + 0.4 * min(100.0, melody_parts.get("distinct_durations", 0) * 10.0)
    score = 0.60 * s_core + 0.15 * s_pitch + 0.25 * s_mel
    parts = dict(distinct_pitches=len(pitches), distinct_durations=len(durs))
    return round(score, 1), parts


def lib_features(audio_dir, skip_names, cache_path=None):
    audio_dir = Path(audio_dir)
    if cache_path and Path(cache_path).exists():
        z = np.load(cache_path, allow_pickle=True)
        names = [str(v) for v in z["names"]]
        feats = z["feats"]
        have = set(names)
        todo = [p for p in sorted(audio_dir.glob("*.mp3")) if p.name not in have and p.name not in skip_names]
    else:
        names, feats, todo = [], None, [p for p in sorted(audio_dir.glob("*.mp3")) if p.name not in skip_names]
    if todo:
        new = []
        for p in todo:
            try:
                new.append(song_features(p))
                names.append(p.name)
                print(f"   library feature {p.name}", flush=True)
            except Exception as e:
                print(f"   skip {p.name}: {e}")
        feats = np.array(new) if feats is None else np.vstack([feats, np.array(new)])
    else:
        feats = np.array(feats)
    if cache_path:
        np.savez_compressed(cache_path, names=np.array(names), feats=feats)
    return names, feats


def judge_originality_loop(mp3_path, names, feats, nn):
    new_v = song_features(mp3_path)
    sims = np.array([similarity(new_v, f) for f in feats])
    order = np.argsort(sims)[::-1]
    nearest_sim = float(sims[order[0]])
    frac = float(np.mean(nn > nearest_sim))
    score = round(100.0 * frac, 1)
    if score >= 80:
        label = "Very original: the melody, chords and sound stand apart from the pack"
    elif score >= 60:
        label = "Original: clearly different from its nearest neighbour"
    elif score >= 40:
        label = "Fairly original: normal distance from the pack"
    else:
        label = "Close to the pack"
    parts = dict(compared=len(names), nearest=names[int(order[0])],
                 nearest_alike_pct=round(100 * nearest_sim, 1),
                 library_nn_median_pct=round(100 * float(np.median(nn)), 1),
                 library_nn_min_pct=round(100 * float(nn.min()), 1),
                 library_songs_closer_to_a_neighbour_pct=round(100 * frac, 1),
                 top5=[(names[int(i)], round(100 * float(sims[int(i)]), 1)) for i in order[:5]], label=label)
    return score, parts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--songs", default=str(ROOT / "songs"))
    ap.add_argument("--audio", default=str(ROOT / "audio"))
    ap.add_argument("--only", type=int, default=0)
    ap.add_argument("--json", default="")
    ap.add_argument("--lib-cache", default=str(ROOT / "scratch" / "lib_feats.npz"))
    args = ap.parse_args()
    songs_dir = Path(args.songs)
    ns = [args.only] if args.only else [1, 2, 3, 4]
    site_names = {f"slave-{cfg['title'].lower().replace(' ', '-').replace('_', '-')}.mp3" for cfg in ssd.SONGS.values()}
    skip = set(site_names) | {f"{cfg['stem']}.mp3" for cfg in ssd.SONGS.values()}
    print("library features ...", flush=True)
    names, feats = lib_features(args.audio, skip, args.lib_cache)
    print(f"library: {len(names)} songs", flush=True)
    M = feats
    nn = []
    for i in range(len(names)):
        best = -1.0
        for j in range(len(names)):
            if i == j:
                continue
            c = similarity(M[i], M[j])
            if c > best:
                best = c
        nn.append(best)
    nn = np.array(nn)
    out = {}
    for n in ns:
        cfg = ssd.SONGS[n]
        ncfg = dict(kind=cfg["kind"])
        wav = songs_dir / f"{cfg['stem']}.wav"
        mp3 = songs_dir / f"{cfg['stem']}.mp3"
        mid = songs_dir / f"{cfg['stem']}.mid"
        chord_of = ssd.make_chords(cfg["tonic"], cfg["chords"], cfg["offs"])
        prog = [cfg["chords"][i % 4] for i in range(cfg["bars"])]
        info = analyze_wav(wav)
        loud = measure_loudness(mp3) or {}
        notes = read_midi_notes(mid)
        mel = lead_melody(notes)
        mel_score, mel_parts = judge_melody_loop(mel, cfg["tonic"], prog, chord_of)
        stepwise = mel_parts.get("stepwise_pct", 0.0) / 100.0
        mix_ok = 1.0 - min(1.0, abs(stepwise - 0.55) / 0.45)
        mel_parts["move"] = round(100.0 * (0.55 + 0.45 * mix_ok), 1)
        har_score, har_parts = judge_harmony_loop(notes, mel, prog, chord_of)
        rhy_score, rhy_parts = judge_rhythm_loop(wav, cfg["bpm"], cfg["bars"], ncfg)
        arr_score, arr_parts = judge_arrangement_loop(wav, cfg["bpm"], cfg["bars"], ncfg, mel)
        loop_score, loop_parts = judge_loop_seam(wav, cfg["bpm"], cfg["bars"])
        mix_score, mix_parts = judge_mix(wav, mp3, info, loud)
        mus_score, mus_parts = judge_musicality_loop(mel, har_score, arr_score, mix_score, mel_parts, loop_score)
        total = round((mel_score + har_score + rhy_score + arr_score + loop_score + mix_score + mus_score) / 7.0, 1)
        orig_score, orig_parts = judge_originality_loop(mp3, names, feats, nn)
        res = dict(title=cfg["title"], n=n, role=cfg["role"], key=cfg["key"], bpm=cfg["bpm"], bars=cfg["bars"],
                   length_s=round(info["duration_s"], 3),
                   overall_score=total, melody=mel_score, harmony=har_score, rhythm=rhy_score,
                   arrangement=arr_score, loop=loop_score, mix=mix_score, musicality=mus_score,
                   originality=orig_score,
                   clipped_samples=info["clipped_samples"], true_peak_dbfs=loud.get("true_peak_dbfs"),
                   loudness_lufs=loud.get("integrated_lufs"), lra_lu=loud.get("lra_lu"),
                   stereo_correlation=round(info["stereo_correlation"], 3),
                   parts=dict(melody=mel_parts, harmony=har_parts, rhythm=rhy_parts, arrangement=arr_parts,
                              loop=loop_parts, mix=mix_parts, musicality=mus_parts, originality=orig_parts))
        out[str(n)] = res
        print(f"\n== {cfg['title']}  overall {total} | mel {mel_score} har {har_score} rhy {rhy_score} arr {arr_score} loop {loop_score} mix {mix_score} mus {mus_score} | orig {orig_score}")
        print(json.dumps(res, indent=2), flush=True)
    if args.json:
        Path(args.json).write_text(json.dumps(out, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
