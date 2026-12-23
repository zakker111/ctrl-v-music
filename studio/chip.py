"""CTRL-V chip toolkit: 16-bit console style voices with modern DSP polish.

Sounds are built from band-limited pulse waves and 2-operator FM (Genesis style),
plus noise drums. Effects and mastering use the normal studio tools (SciPy,
pedalboard, FFmpeg). Sample rate is 44100 Hz, mono signals unless stated.
"""
from __future__ import annotations

import numpy as np

from . import dsp
from .dsp import SR


# ---------------------------------------------------------------- oscillators

def _blep(t, dt):
    """PolyBLEP residual with scalar or per-sample dt."""
    t = np.asarray(t, dtype=float)
    dt = np.asarray(dt, dtype=float)
    if dt.ndim == 0:
        dt = np.full(t.shape, float(dt))
    y = np.zeros_like(t)
    m = t < dt
    y[m] = 2.0 * t[m] / dt[m] - (t[m] / dt[m]) ** 2 - 1.0
    m = t > 1.0 - dt
    u = (t[m] - 1.0) / dt[m]
    y[m] = u * u + 2.0 * u + 1.0
    return y


def pulse_phase(ph, dt, duty=0.25):
    """Band-limited pulse from a phase array and phase step (scalar or array)."""
    ta = np.mod(ph, 1.0)
    tb = np.mod(ph + duty, 1.0)
    sa = 2.0 * ta - 1.0 - _blep(ta, dt)
    sb = 2.0 * tb - 1.0 - _blep(tb, dt)
    # difference of two saws = zero-mean pulse; normalise peak to 1
    return (sa - sb) / (2.0 * max(duty, 1.0 - duty))


def pulse(freq, n, duty=0.25, phase=0.0, sr=SR):
    """Band-limited pulse wave. duty is the high fraction (0.125, 0.25, 0.5)."""
    n = int(n)
    dt = float(freq) / sr
    ph = phase + np.arange(n) * dt
    return pulse_phase(ph, dt, duty)


def pulse_vibrato(freq, n, duty=0.25, rate=6.0, depth=0.007, delay=0.12, sr=SR):
    """Pulse wave with delayed vibrato (classic chip lead)."""
    n = int(n)
    t = np.arange(n) / sr
    env = np.clip((t - delay) / 0.09, 0.0, 1.0)
    f = freq * (1.0 + depth * env * np.sin(2.0 * np.pi * rate * t))
    dt = f / sr
    ph = np.concatenate([[0.0], np.cumsum(dt)[:-1]])
    return pulse_phase(ph, dt, duty)


def fm(freq, n, ratio=2.0, index=2.0, index_decay=None, sr=SR):
    """Two-operator FM: sine carrier with a sine modulator."""
    n = int(n)
    t = np.arange(n) / sr
    idx = index * (np.exp(-t / index_decay) if index_decay else 1.0)
    return np.sin(2.0 * np.pi * freq * t + idx * np.sin(2.0 * np.pi * freq * ratio * t))


# ---------------------------------------------------------------- pitched voices

def lead_note(midi, dur, duty=0.25, vibrato=True, octave_layer=0.0, sr=SR):
    """Chip lead note: pulse wave, delayed vibrato, pluck envelope."""
    f = float(dsp.midi_to_hz(midi))
    rel = 0.03
    n = int((dur + rel) * sr)
    if vibrato:
        body = pulse_vibrato(f, n, duty=duty, sr=sr)
    else:
        body = pulse(f, n, duty=duty, sr=sr)
    if octave_layer:
        body = body + octave_layer * pulse(f * 2.0, n, duty=0.5, sr=sr)
    env = dsp.adsr(n, a=0.003, d=0.06, s=0.72, r=rel, sr=sr)
    y = dsp.lp(body * env, 11000.0, 2, sr)
    return dsp.normalize(dsp.fade_edges(y, 3.0, sr), 0.9)


def arp_note(midi, dur=0.11, duty=0.125, sr=SR):
    """Short bright pulse pluck for 16th-note arpeggios."""
    f = float(dsp.midi_to_hz(midi))
    n = int(dur * sr)
    body = pulse(f, n, duty=duty, sr=sr)
    env = dsp.adsr(n, a=0.002, d=0.05, s=0.25, r=0.02, sr=sr)
    y = dsp.lp(body * env, 9000.0, 2, sr)
    return dsp.normalize(dsp.fade_edges(y, 2.0, sr), 0.9)


def fm_bass_note(midi, dur, sr=SR):
    """Genesis-style FM bass: 2-op FM with decaying index plus clean sine sub."""
    f = float(dsp.midi_to_hz(midi))
    n = int(dur * sr)
    t = np.arange(n) / sr
    idx = 1.9 * np.exp(-t / 0.07) + 0.45
    body = np.sin(2.0 * np.pi * f * t + idx * np.sin(2.0 * np.pi * f * 2.0 * t))
    raw = 0.8 * body + 0.55 * np.sin(2.0 * np.pi * f * t)
    env = dsp.pluck_env(n, attack=0.002, decay=max(dur * 0.9, 0.05), sr=sr)
    x = np.tanh(1.6 * raw * env) / np.tanh(1.6)
    x = dsp.hp(x, 32.0, 2, sr)
    return dsp.normalize(dsp.fade_edges(x, 3.0, sr), 0.9)


def bell_note(midi, dur=0.55, ratio=3.5, index=2.2, decay=0.22, sr=SR):
    """FM bell / music-box tone for 16-bit RPG sparkle."""
    f = float(dsp.midi_to_hz(midi))
    n = int(dur * sr)
    t = np.arange(n) / sr
    mod = index * np.exp(-t / decay) * np.sin(2.0 * np.pi * f * ratio * t)
    x = np.sin(2.0 * np.pi * f * t + mod) * np.exp(-t / (dur * 0.45))
    a = int(0.002 * sr)
    x[:a] *= np.linspace(0.0, 1.0, a)
    return dsp.normalize(dsp.fade_edges(x, 5.0, sr), 0.9)


def chord_note(notes, dur, duty=0.25, sr=SR):
    """Sustained pulse chord: two slightly detuned pulses per note."""
    rel = 0.04
    n = int((dur + rel) * sr)
    out = np.zeros(n)
    for i, m in enumerate(notes):
        f = float(dsp.midi_to_hz(m))
        out += pulse(f, n, duty=duty, phase=(i * 0.27) % 1.0, sr=sr)
        out += 0.8 * pulse(f * 1.006, n, duty=duty, phase=(i * 0.27 + 0.41) % 1.0, sr=sr)
    out /= (len(notes) * 1.8)
    env = dsp.adsr(n, a=0.008, d=0.12, s=0.6, r=rel, sr=sr)
    y = dsp.lp(out * env, 7000.0, 2, sr)
    return dsp.normalize(dsp.fade_edges(y, 4.0, sr), 0.9)


# ---------------------------------------------------------------- drums

def kick(duration=0.28, f_start=210.0, f_end=52.0, pitch_decay=0.03,
         amp_decay=0.11, drive=1.7, click=0.35, seed=5, sr=SR):
    """Chip kick: triangle+sine pitch sweep with a short click."""
    n = int(duration * sr)
    t = np.arange(n) / sr
    f = f_end + (f_start - f_end) * np.exp(-t / pitch_decay)
    ph = 2.0 * np.pi * np.cumsum(f) / sr
    tri = (2.0 / np.pi) * np.arcsin(np.sin(ph))
    body = (0.65 * tri + 0.55 * np.sin(ph)) * np.exp(-t / amp_decay)
    atk = int(0.002 * sr)
    body[:atk] *= np.linspace(0.0, 1.0, atk)
    nc = int(0.003 * sr)
    clk = dsp.noise(nc, seed) * np.exp(-np.arange(nc) / (0.0007 * sr))
    body[:nc] += click * clk
    body = np.tanh(drive * body) / np.tanh(drive)
    body = dsp.hp(body, 30.0, 2, sr)
    return dsp.normalize(dsp.fade_edges(body, 8.0, sr), 1.0)


def snare(duration=0.22, seed=9, sr=SR):
    """Chip snare: band noise + short pitch-swept tone + high snap."""
    n = int(duration * sr)
    t = np.arange(n) / sr
    nz = dsp.hp(dsp.noise(n, seed), 1400.0, 2, sr) * np.exp(-t / 0.07)
    f = 150.0 + 170.0 * np.exp(-t / 0.018)
    tone = np.sin(2.0 * np.pi * np.cumsum(f) / sr) * np.exp(-t / 0.045)
    snap = dsp.hp(dsp.noise(n, seed + 1), 5200.0, 2, sr) * np.exp(-t / 0.03)
    x = 0.9 * nz + 0.5 * tone + 0.35 * snap
    x = dsp.hp(x, 160.0, 2, sr)
    return dsp.normalize(dsp.fade_edges(x, 4.0, sr), 1.0)


def hat(open_=False, seed=17, sr=SR):
    """Closed or open chip hi-hat: steep high-passed noise."""
    dur, dec = (0.16, 0.055) if open_ else (0.045, 0.011)
    n = int(dur * sr)
    t = np.arange(n) / sr
    x = dsp.hp(dsp.noise(n, seed), 7500.0, 4, sr) * np.exp(-t / dec)
    a = int(0.0006 * sr)
    x[:a] *= np.linspace(0.0, 1.0, a)
    return dsp.normalize(dsp.fade_edges(x, 2.0, sr), 1.0)


def crash(dur=0.9, decay=0.22, seed=23, sr=SR):
    """Crash cymbal: long noise wash."""
    n = int(dur * sr)
    t = np.arange(n) / sr
    x = dsp.hp(dsp.noise(n, seed), 4500.0, 2, sr) * np.exp(-t / decay)
    x += 0.5 * dsp.bp(dsp.noise(n, seed + 2), 2500.0, 8000.0, 2, sr) * np.exp(-t / (decay * 0.7))
    return dsp.normalize(dsp.fade_edges(x, 5.0, sr), 1.0)


def tom(freq=90.0, dur=0.22, sr=SR):
    """Chip tom: triangle+sine with a downward pitch bend."""
    n = int(dur * sr)
    t = np.arange(n) / sr
    f = freq * (1.0 + 0.6 * np.exp(-t / 0.035))
    ph = 2.0 * np.pi * np.cumsum(f) / sr
    tri = (2.0 / np.pi) * np.arcsin(np.sin(ph))
    x = (0.7 * tri + 0.5 * np.sin(ph)) * np.exp(-t / 0.09)
    a = int(0.002 * sr)
    x[:a] *= np.linspace(0.0, 1.0, a)
    return dsp.normalize(dsp.fade_edges(x, 5.0, sr), 1.0)


def coin(sr=SR):
    """Retro coin blip: B5 then E6 on a square wave."""
    def blip(freq, dur, decay):
        n = int(dur * sr)
        t = np.arange(n) / sr
        x = pulse(freq, n, duty=0.5, sr=sr) * np.exp(-t / decay)
        a = int(0.001 * sr)
        x[:a] *= np.linspace(0.0, 1.0, a)
        return dsp.fade_edges(x, 2.0, sr)

    a = blip(987.77, 0.075, 0.25)
    b = blip(1318.51, 0.42, 0.16)
    out = np.concatenate([a[: int(0.07 * sr)], b])
    return dsp.normalize(out, 0.9)
