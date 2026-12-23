"""CTRL-V - 100ЛИЦЯ (STO LITSA) POWER MIX.

A hotter, heavier version of the STO LITSA instrumental. It is built from the
stems of the old track (the old master files stay as they are):

  * rebuilt kick: the pop kick plus a deep 48 Hz thump and a click, pushed
    through soft clipping - more punch on every beat,
  * new power bass: a sub sine plus a driven saw growl on the same bass line,
    pumped hard by the kick (deeper sidechain = stronger tempo feel),
  * rebalanced base: more bass, hook, pluck, claps, hats and toms; less pad,
  * new groove layers: swung 16th shaker, tambourine, rim (3-3-2), flam claps,
  * glue compressor and a loud master (about -10.2 LUFS, true peak <= -0.5 dBFS).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf
from pedalboard import Compressor, Pedalboard

from . import dsp, pop, remix_song
from .chip_song import Bus, _fade_in, _fade_out, _sample
from .dsp import SR, midi_to_hz

TITLE = "100ЛИЦЯ (STO LITSA) - POWER MIX"
STEM = "CTRL-V_STO_LITSA_POWER"
BPM = 124
SPB = 60.0 / BPM
BAR = 4.0 * SPB
SECTIONS = [("intro", 4), ("verse1", 8), ("pre", 4), ("chorus1", 8), ("post", 4),
            ("verse2", 8), ("chorus2", 8), ("outro", 4)]
BARS = sum(l for _, l in SECTIONS)                # 48 bars = 92.90 s
BANG_BAR = 46

# Same harmony and bass line as pop_song.py (G minor)
ROOTS = {"Gm": 43, "Eb": 39, "Bb": 34, "F": 41, "D": 38}
PROG = {
    "intro":  ["Gm", "Gm", "Eb", "F"],
    "verse":  ["Gm", "Eb", "Bb", "F", "Gm", "Eb", "Bb", "F"],
    "pre":    ["Eb", "F", "D", "D"],
    "chorus": ["Gm", "Eb", "Bb", "F", "Gm", "Eb", "Bb", "F"],
    "post":   ["Gm", "Eb", "Bb", "F"],
    "outro":  ["Gm", "Eb", "Gm", "Gm"],
}
BASS_MAIN = [(0, 0, 1.2), (2, 0, 2.4), (4, 0, 1.2), (6, 0, 2.4),
             (8, 0, 1.2), (10, 0, 2.4), (12, 0, 1.2), (14, 12, 2.4)]
BASS_VERSE = [(0, 0, 1.6), (2, 0, 1.9), (4, 0, 1.6), (6, 0, 1.9),
              (8, 0, 1.6), (10, 0, 1.9), (12, 0, 1.6), (14, 0, 1.9), (15, 12, 1.0)]

# Per-stem multipliers for the old mix (kick is rebuilt from scratch -> 0)
BASE_GAIN = dict(kick=0.0, clap=1.25, hats=1.20, toms=1.25, crash=1.00, bass=1.12,
                 pluck=1.45, hook=1.55, pad=0.90, bells=1.30, fx=0.95, reverb=0.95)

# RMS targets (dBFS) for each new bus - this sets the balance of the new parts
BUS_RMS = dict(kick=-5.9, bass=-14.0, shaker=-27.5, tamb=-28.5, rim=-28.5, clap=-24.5)

# Section shaping of the new kick and bass: the verse sits back, the chorus hits
KICK_MUL = {"intro": 0.86, "verse1": 0.88, "pre": 0.93, "chorus1": 1.0, "post": 1.0,
            "verse2": 0.88, "chorus2": 1.0, "outro": 1.0}
BASS_MUL = {"intro": 0.86, "verse1": 0.82, "pre": 0.90, "chorus1": 1.0, "post": 1.0,
            "verse2": 0.82, "chorus2": 1.0, "outro": 1.0}
# Arrangement ride: the verse sits back, the chorus and the post hit full
SEC_FADE = {"intro": 0.94, "verse1": 0.88, "pre": 0.94, "chorus1": 1.0, "post": 1.0,
            "verse2": 0.88, "chorus2": 1.0, "outro": 1.0}

# Master targets
RMS_DB = -11.0            # pre-limit RMS
CEILING_DB = -1.7         # soft-limit ceiling
TP_DB = -0.5              # true-peak ceiling after the 4x oversampled check

_GLUE = None   # no bus compressor: the limiter alone keeps the punch


def _at():
    at, b = {}, 0
    for name, ln in SECTIONS:
        for i in range(ln):
            at[b + i] = (name, i, ln)
        b += ln
    return at


def _prog(sec):
    return PROG[sec[:-1]] if sec[-1].isdigit() and sec[:-1] in PROG else PROG[sec]


def _rms(x):
    return max(float(np.sqrt(np.mean(x ** 2))), 1e-12)


def _set_rms(x, target_db):
    return x * dsp.db(target_db) / _rms(x)


def _windows(x, spb):
    """60 ms RMS right after each kick vs right before the next kick (chorus bars)."""
    m = x.mean(axis=1) if x.ndim == 2 else x
    post, gap = [], []
    for bar in range(16, 44):
        for b in range(4):
            t0 = (bar * 4 + b) * spb
            a0 = int((t0 + 0.03) * SR)
            post.append(np.sqrt(np.mean(m[a0: a0 + int(0.06 * SR)] ** 2)))
            b1 = int((t0 + spb - 0.02) * SR)
            gap.append(np.sqrt(np.mean(m[b1 - int(0.06 * SR): b1] ** 2)))
    f = lambda v: 20.0 * np.log10(max(float(np.sqrt(np.mean(np.square(v)))), 1e-12))
    return f(post), f(gap)


def power_kick(sr=SR):
    """Pop kick + deep thump + click, driven through soft clipping."""
    k = pop.dance_kick(sr)
    n = int(0.60 * sr)
    t = np.arange(n) / sr
    f = 44.0 + 64.0 * np.exp(-t / 0.045)
    thump = np.sin(2.0 * np.pi * np.cumsum(f) / sr) * np.exp(-t / 0.17)
    thump = dsp.fade_edges(dsp.lp(thump, 190.0, 2), 5.0)
    click = dsp.tick(3000.0, 0.03, 0.009, seed=33, sr=sr)
    m = max(len(k), len(thump), len(click))
    out = np.zeros(m)
    out[:len(k)] += dsp.normalize(k, 1.0)
    out[:len(thump)] += 0.95 * dsp.normalize(thump, 1.0)
    out[:len(click)] += 0.62 * dsp.normalize(click, 1.0)
    out = np.tanh(3.0 * dsp.normalize(out, 1.0)) / np.tanh(3.0)
    return dsp.normalize(dsp.fade_edges(out, 3.0), 0.97)


def power_bass(midi, dur, sr=SR):
    """Sub sine + driven saw growl one octave up (audible on phone speakers)."""
    n = int((dur + 0.07) * sr)
    t = np.arange(n) / sr
    f = midi_to_hz(midi)
    sub = np.sin(2.0 * np.pi * f * t)
    saw = 2.0 * ((f * 2.0 * t) % 1.0) - 1.0
    growl = dsp.lp(saw, 1200.0, 2) + 0.45 * np.sin(2.0 * np.pi * f * 2.0 * t + 0.4)
    x = np.tanh(2.0 * (0.80 * sub + 1.05 * growl)) / np.tanh(2.0)
    env = 0.40 + 0.60 * np.exp(-t / 0.18)          # pump: body decays after the hit
    a = max(8, int(0.004 * sr))
    r = max(8, int(0.05 * sr))
    env[:a] = np.linspace(0.0, 1.0, a)
    env[-r:] *= np.linspace(1.0, 0.0, r)
    return dsp.normalize(dsp.fade_edges(x * env, 3.0), 0.95)


def _true_peak_trim(x, target_db=-0.5):
    tp = float(np.max(np.abs(x)))
    if remix_song.resample_poly is not None:
        tp = max(tp, float(np.max(np.abs(remix_song.resample_poly(x, 4, 1, axis=0)))))
    lim = dsp.db(target_db)
    if tp > lim:
        x = x * (lim / tp)
        tp = lim
    return x, tp


def build_sto_power(out_dir="songs", write_stems=True, verbose=True):
    """Render the POWER MIX. Returns a dict with file paths and stats."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    spb, bar_s = SPB, BAR
    n = _sample(BARS * bar_s)
    at = _at()
    old_stems = out_dir / "CTRL-V_STO_LITSA_stems"
    files = sorted(old_stems.glob("*.wav"))
    if len(files) < 10:
        raise FileNotFoundError(f"STO LITSA stems not found: {old_stems}")

    # ---- old mix, rebalanced per stem (kick stem is left out: it is rebuilt)
    base = np.zeros((n, 2), dtype=np.float64)
    for f in files:
        x, sr = sf.read(str(f))
        if x.ndim == 1:
            x = np.stack([x, x], axis=1)
        m = min(n, len(x))
        base[:m] += x[:m] * BASE_GAIN.get(f.stem, 1.0)

    # ---- new kick + power bass
    KB, BB = Bus(n), Bus(n)
    kick_hits, midi = [], []
    KICK = power_kick()
    cache = {}
    for bar in range(BARS):
        sec, kbar, _sl = at[bar]
        t_bar = bar * bar_s
        bang = (sec == "outro" and kbar == 2)
        tail = (sec == "outro" and kbar == 3)
        root = ROOTS[_prog(sec)[kbar]]
        if sec == "outro":
            steps = [0, 4, 8, 12] if kbar < 2 else ([0, 8] if bang else [])
        else:
            steps = [0, 4, 8, 12]
        for s in steps:
            t = t_bar + s * spb / 4.0
            KB.add(t, KICK, gain=KICK_MUL[sec])
            kick_hits.append(_sample(t))
            midi.append((t / spb, 0.2, 36, 118, 10))
        if bang:
            bsteps = [(0, 0, 14)]
        elif tail or (sec == "intro" and kbar < 2) or (sec == "pre" and kbar == 3):
            bsteps = []
        elif sec in ("verse1", "verse2"):
            bsteps = BASS_VERSE
        else:
            bsteps = BASS_MAIN
        for s, off, length in bsteps:
            t = t_bar + s * spb / 4.0
            dur = max(0.08, length * spb / 4.0 * 0.92)
            note = root + off
            sub_note = note if note <= 38 else note - 12
            key = (sub_note, round(dur, 3))
            if key not in cache:
                cache[key] = power_bass(sub_note, dur)
            g = (1.12 if bang else (1.0 if s in (0, 8) else 0.92)) * BASS_MUL[sec]
            BB.add(t, cache[key], gain=g)
            midi.append((t / spb, length * 0.22, sub_note, 108, 1))

    kick_bus = dsp.hp(KB.buf, 28.0, 2)
    kick_bus = dsp.soft_limit(kick_bus, ceiling=0.97, knee=0.80)
    kick_bus = _set_rms(kick_bus, BUS_RMS["kick"])
    sc_hard = dsp.sidechain_curve(n, kick_hits, depth=0.92, release=0.10)
    sc_perc = dsp.sidechain_curve(n, kick_hits, depth=0.55, release=0.10)
    bass_bus = dsp.hp(BB.buf, 30.0, 2) * sc_hard[:, None]
    bass_bus = _set_rms(bass_bus, BUS_RMS["bass"])

    # ---- new groove layers (same engine as the remix tracks, a bit louder)
    gspec = dict(gains=dict(shaker=4.2, tamb=3.8, rim=4.4, clap=4.6),
                 swing=0.045, groove="pop", bang_bar=BANG_BAR)
    lay, gmidi = remix_song._groove_layers(gspec, n, spb, at)
    pump = (0.58 + 0.42 * sc_perc)[:, None]
    shaker_bus = _set_rms(dsp.hp(lay["shaker"].buf, 3200.0, 2) * pump, BUS_RMS["shaker"])
    tamb_bus = _set_rms(dsp.hp(lay["tamb"].buf, 2600.0, 2) * pump, BUS_RMS["tamb"])
    rim_bus = _set_rms(dsp.hp(lay["rim"].buf, 420.0, 2) * pump, BUS_RMS["rim"])
    clap_bus = _set_rms(dsp.hp(lay["clap"].buf, 350.0, 2), BUS_RMS["clap"])

    # ---- small reverb send for the new percussion only
    ir = dsp.make_ir(duration=2.0, decay=0.45, damp=6000.0)
    send = 0.07 * shaker_bus + 0.16 * tamb_bus + 0.12 * clap_bus + 0.10 * rim_bus
    reverb_bus = dsp.with_reverb(send, ir, mix=1.0) - send

    mix = (base + kick_bus + bass_bus + shaker_bus + tamb_bus + rim_bus + clap_bus
           + reverb_bus)
    if verbose:
        e = np.sqrt(np.mean(mix ** 2))
        kh, gp = _windows(mix, spb)
        print(f"    pre-glue: rms {20 * np.log10(e):.1f} dBFS, crest {20 * np.log10(np.max(np.abs(mix)) / e):.1f} dB, "
              f"kick-hit {kh:.1f}, gap {gp:.1f} (pump {kh - gp:+.1f} dB)")
    if _GLUE is not None:
        mix = _GLUE(mix.astype(np.float32), SR)
        mix = np.asarray(mix, dtype=np.float64)
        if mix.ndim == 1:
            mix = np.stack([mix, mix], axis=1)
        if verbose:
            e = np.sqrt(np.mean(mix ** 2))
            kh, gp = _windows(mix, spb)
            print(f"    post-glue: rms {20 * np.log10(e):.1f} dBFS, peak {20 * np.log10(np.max(np.abs(mix))):.1f}, "
                  f"kick-hit {kh:.1f}, gap {gp:.1f} (pump {kh - gp:+.1f} dB)")
    # arrangement ride (60 ms ramps at the section borders)
    ride = np.ones(n, dtype=np.float64)
    for b in range(BARS):
        i0 = _sample(b * bar_s)
        i1 = min(n, _sample((b + 1) * bar_s))
        ride[i0:i1] = SEC_FADE.get(at[b][0], 1.0)
    ker = np.hanning(int(0.06 * SR))
    ride = np.convolve(ride, ker / ker.sum(), mode="same")
    mix *= ride[:, None]
    mix = dsp.hp(mix, 28.0, 2)
    _fade_in(mix, 0.03)
    _fade_out(mix, 0.9 * bar_s)
    mix *= dsp.db(RMS_DB) / _rms(mix)
    if verbose:
        kh, gp = _windows(mix, spb)
        mabs = np.max(np.abs(mix), axis=1)
        imax = int(np.argmax(mabs)); lim = dsp.db(CEILING_DB)
        over = mabs > lim
        print(f"    pre-limit: rms {20 * np.log10(_rms(mix)):.1f} dBFS, peak {20 * np.log10(mabs.max()):.1f} at bar {imax / SR / bar_s:.1f}, "
              f"samples over ceiling {over.mean() * 100:.3f}%, kick-hit {kh:.1f}, gap {gp:.1f} (pump {kh - gp:+.1f} dB)")
    mix = dsp.soft_limit(mix, ceiling=dsp.db(CEILING_DB), knee=0.62)
    if verbose:
        e = np.sqrt(np.mean(mix ** 2))
        kh, gp = _windows(mix, spb)
        print(f"    post-limit: rms {20 * np.log10(e):.1f} dBFS, kick-hit {kh:.1f}, gap {gp:.1f} (pump {kh - gp:+.1f} dB)")
    mix, tp = _true_peak_trim(mix, TP_DB)

    # ---- write files
    wav_path = out_dir / f"{STEM}.wav"
    sf.write(str(wav_path), mix.astype(np.float32), SR, subtype="PCM_24")

    from .midi_export import write_midi
    mid_path = out_dir / f"{STEM}.mid"
    write_midi(mid_path, midi + gmidi, bpm=BPM)

    stems = {"base": base, "kick": kick_bus, "bass": bass_bus, "shaker": shaker_bus,
             "tambourine": tamb_bus, "rim": rim_bus, "clap": clap_bus, "reverb": reverb_bus}
    stem_dir = None
    if write_stems:
        stem_dir = out_dir / f"{STEM}_stems"
        stem_dir.mkdir(exist_ok=True)
        for name, buf in stems.items():
            peak = float(np.max(np.abs(buf)))
            data = buf / peak * 0.98 if peak > 0.99 else buf
            sf.write(str(stem_dir / f"{name}.wav"), data.astype(np.float32), SR, subtype="PCM_24")

    stats = {"bpm": BPM, "bars": BARS, "duration_s": len(mix) / SR,
             "peak": float(np.max(np.abs(mix))), "true_peak": tp,
             "rms": float(np.sqrt(np.mean(mix ** 2))),
             "stems": {k: 20.0 * np.log10(_rms(v)) for k, v in stems.items()}}
    if verbose:
        print(f"[CTRL-V] '{TITLE}' - {BARS} bars, {stats['duration_s']:.2f} s, "
              f"peak {stats['peak']:.3f}, rms {20.0 * np.log10(_rms(mix)):.1f} dBFS")
        for k, v in stats["stems"].items():
            print(f"    {k:11s} {v:6.1f} dBFS RMS")
    return {"wav": wav_path, "midi": mid_path, "stems_dir": stem_dir, "stats": stats}
