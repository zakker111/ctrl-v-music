"""CTRL-V pop / dance voices for the TikTok-style track "100ЛИЦЯ (STO LITSA)".

New sound world, separate from the techno, 16-bit and DOS tracks:
  - dance_kick   punchy short four-on-the-floor kick
  - clap_snare   layered clap + snare body for beats 2 and 4
  - crash, boom  bright crash and deep sub boom for the final bang
  - pluck        detuned supersaw pluck (offbeat chords and the lead hook)
  - chord_pluck  pluck chord
  - pad_saw      wide supersaw chord pad
  - pump_bass    offbeat driven dance bass with sine sub
  - chop         cut a vocal phrase into short slices for vocal chops
"""
from __future__ import annotations

import numpy as np

from . import dsp
from .dsp import SR, fade_edges, lp, lp_sweep, midi_to_hz, normalize, osc, pluck_env


def dance_kick(sr=SR):
    """Short, punchy four-on-the-floor kick."""
    return dsp.kick(duration=0.34, f_start=175.0, f_end=52.0, pitch_decay=0.026,
                    amp_decay=0.12, drive=2.2, click=0.34, seed=7, sr=sr)


def clap_snare(sr=SR):
    """Layered clap + short snare body for beats 2 and 4."""
    c = dsp.clap(duration=0.30, seed=23, tail=0.08, sr=sr)
    n = len(c)
    t = np.arange(n) / sr
    body = 0.5 * np.sin(2.0 * np.pi * 185.0 * t) * np.exp(-t / 0.045)
    body += 0.35 * dsp.noise(n, 29) * np.exp(-t / 0.05)
    body = dsp.bp(body, 150.0, 5000.0, 2, sr)
    return normalize(c + 0.5 * normalize(fade_edges(body, 4.0, sr)))


def crash(dur=1.6, decay=0.40, cutoff=4200.0, seed=37, sr=SR):
    """Bright crash cymbal: high-passed noise with a long decay."""
    n = int(dur * sr)
    t = np.arange(n) / sr
    x = dsp.hp(dsp.noise(n, seed), cutoff, 2, sr)
    e = np.exp(-t / decay)
    a = max(1, int(0.0015 * sr))
    e[:a] *= np.linspace(0.0, 1.0, a)
    return normalize(fade_edges(x * e, 8.0, sr))


def boom(dur=2.6, f_start=78.0, f_end=27.0, decay=0.55, drive=2.2, seed=43, sr=SR):
    """Deep sub boom for the final bang."""
    n = int(dur * sr)
    t = np.arange(n) / sr
    f = f_end + (f_start - f_end) * np.exp(-t / 0.32)
    body = np.sin(2.0 * np.pi * np.cumsum(f) / sr) * np.exp(-t / decay)
    body = np.tanh(drive * body) / np.tanh(drive)
    sub = dsp.lp(dsp.noise(n, seed), 400.0, 2, sr) * np.exp(-t / 0.18) * 0.35
    return normalize(fade_edges(dsp.hp(body + sub, 24.0, 2, sr), 10.0, sr))


def pluck(midi, dur, cutoff=3800.0, detune=12.0, sr=SR):
    """Detuned supersaw pluck for chords and the lead hook."""
    n = int((dur + 0.06) * sr)
    f = midi_to_hz(midi)
    out = np.zeros(n)
    for j, c in enumerate((-detune, -detune * 0.4, 0.0, detune * 0.4, detune)):
        out += osc("saw", f, n, phase=((midi * 7 + j * 19) % 100) / 100.0,
                   detune_cents=c, sr=sr)
    out += 0.5 * osc("square", f, n, detune_cents=-7.0, sr=sr)
    out /= 6.0
    env = pluck_env(n, 0.002, max(dur * 0.55, 0.03), sr)
    x = lp_sweep(out * env, cutoff * 1.7, max(300.0, cutoff * 0.22), order=2, sr=sr)
    return normalize(fade_edges(x, 4.0, sr))


def chord_pluck(notes, dur=0.22, cutoff=3800.0, sr=SR):
    """Pluck chord: the sum of the plucked chord tones."""
    parts = [pluck(m, dur, cutoff, sr=sr) for m in notes]
    n = min(len(p) for p in parts)
    out = sum(p[:n] for p in parts) / len(parts)
    return normalize(out)


def pad_saw(notes, dur, cutoff=1500.0, attack=0.04, release=0.35, sr=SR):
    """Wide detuned-saw chord pad with a short attack and a soft release."""
    n = int((dur + release) * sr)
    out = np.zeros(n)
    for i, m in enumerate(notes):
        f = midi_to_hz(m)
        for j, c in enumerate((-13.0, -6.0, 0.0, 6.0, 13.0)):
            out += osc("saw", f, n, phase=((m * 7 + i * 13 + j * 29) % 100) / 100.0,
                       detune_cents=c, sr=sr)
    out /= (len(notes) * 5)
    a = min(int(attack * sr), n)
    r = min(int(release * sr), n)
    env = np.ones(n)
    env[:a] = np.linspace(0.0, 1.0, a) ** 2
    env[n - r:] *= np.cos(np.linspace(0.0, np.pi / 2.0, r)) ** 2
    x = lp(out, cutoff, 2, sr) * env
    return normalize(fade_edges(x, 6.0, sr))


def pump_bass(midi, dur, cutoff=620.0, drive=2.0, sr=SR):
    """Offbeat dance bass: saw + square + sine sub, driven, with a fast filter pluck."""
    n = int((dur + 0.02) * sr)
    f = midi_to_hz(midi)
    raw = (0.55 * osc("saw", f, n, sr=sr)
           + 0.2 * osc("square", f, n, detune_cents=-5.0, sr=sr)
           + 0.85 * osc("sine", f, n, sr=sr))
    env = pluck_env(n, 0.004, max(dur * 0.6, 0.03), sr)
    x = lp_sweep(raw, cutoff * 1.8, cutoff * 0.5, order=2, sr=sr)
    x = np.tanh(drive * x * env) / np.tanh(drive)
    return fade_edges(x, 4.0, sr)


def chop(y, k=3, sr=SR):
    """Cut a vocal phrase into k short slices at energy minima (for vocal chops)."""
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n < k * 64:
        return [normalize(y.copy())] * k
    win = max(1, int(0.012 * sr))
    e = np.convolve(y ** 2, np.ones(win) / win, mode="same")
    cuts = [0]
    for i in range(1, k):
        target = int(n * i / k)
        span = int(n / k * 0.35)
        a = max(cuts[-1] + int(0.04 * sr), target - span)
        b = min(n - int(0.04 * sr), target + span)
        cuts.append(target if b <= a else a + int(np.argmin(e[a:b])))
    cuts.append(n)
    out = []
    for a, b in zip(cuts, cuts[1:]):
        out.append(normalize(fade_edges(y[a:b].copy(), 4.0, sr), 0.9))
    return out
