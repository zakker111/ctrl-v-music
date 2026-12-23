"""CTRL-V DOS FM toolkit: OPL2/AdLib-style FM voices and drums, modernised.

2-operator / 3-block FM like MS-DOS Sound Blaster music, rendered in high
quality at 44.1 kHz, then driven through modern effects in the mix.
"""
from __future__ import annotations

import numpy as np

from . import dsp
from .dsp import SR


# ---------------------------------------------------------------- pitched voices

def metal_power(midi, dur, drive=2.8, sr=SR):
    """Distorted FM 'metal' power chord: root + fifth + octave, palm-muted."""
    f = float(dsp.midi_to_hz(midi))
    n = int(dur * sr)
    t = np.arange(n) / sr

    def voice(mult):
        fv = f * mult
        idx = (2.8 + 0.8 * np.exp(-t / 0.03)) * np.exp(-t / 0.16) + 0.9
        return np.sin(2.0 * np.pi * fv * t
                      + idx * np.sin(2.0 * np.pi * fv * t)
                      + 0.4 * idx * np.sin(2.0 * np.pi * fv * 2.0 * t))

    raw = voice(1.0) + 0.85 * voice(1.4983) + 0.55 * voice(2.0)
    env = dsp.adsr(n, a=0.002, d=0.07, s=0.62, r=min(0.025, dur * 0.3), sr=sr)
    x = np.tanh(drive * raw * env) / np.tanh(drive)
    x = dsp.lp(dsp.hp(x, 70.0, 2, sr), 4200.0, 2, sr)
    return dsp.normalize(dsp.fade_edges(x, 3.0, sr), 0.9)


def slap_bass(midi, dur, drive=1.9, sr=SR):
    """OPL slap bass: 2 modulating blocks + clean sine sub, punchy attack."""
    f = float(dsp.midi_to_hz(midi))
    n = int(dur * sr)
    t = np.arange(n) / sr
    idx1 = 3.0 * np.exp(-t / 0.055) + 0.5
    idx2 = 2.2 * np.exp(-t / 0.035) + 0.25
    body = np.sin(2.0 * np.pi * f * t
                  + idx1 * np.sin(2.0 * np.pi * f * t)
                  + idx2 * np.sin(2.0 * np.pi * f * 2.0 * t))
    raw = 0.85 * body + 0.5 * np.sin(2.0 * np.pi * f * t)
    env = dsp.pluck_env(n, attack=0.002, decay=max(dur * 0.8, 0.05), sr=sr)
    x = np.tanh(drive * raw * env) / np.tanh(drive)
    x = dsp.lp(dsp.hp(x, 35.0, 2, sr), 1500.0, 2, sr)
    return dsp.normalize(dsp.fade_edges(x, 3.0, sr), 0.9)


def brass(notes, dur, index=1.5, sr=SR):
    """FM brass chord: modulation index swells on the attack, then relaxes."""
    rel = 0.06
    n = int((dur + rel) * sr)
    t = np.arange(n) / sr
    out = np.zeros(n)
    for i, m in enumerate(notes):
        f = float(dsp.midi_to_hz(m))
        idx = index * (0.55 + 0.9 * np.exp(-t / 0.10)) * (1.0 - np.exp(-t / 0.018))
        out += np.sin(2.0 * np.pi * f * t
                      + idx * np.sin(2.0 * np.pi * f * t
                                    + 0.3 * np.sin(2.0 * np.pi * f * 2.0 * t))
                      + 0.02 * i)
    out /= len(notes)
    env = dsp.adsr(n, a=0.012, d=0.18, s=0.72, r=rel, sr=sr)
    x = dsp.lp(out * env, 6000.0, 2, sr)
    return dsp.normalize(dsp.fade_edges(x, 4.0, sr), 0.9)


def epiano(midi, dur=0.5, sr=SR):
    """DX7-style FM electric piano: warm body plus a bright decaying tine."""
    f = float(dsp.midi_to_hz(midi))
    n = int(dur * sr)
    t = np.arange(n) / sr
    i1 = 1.5 * np.exp(-t / 0.45) + 0.18
    i2 = 1.1 * np.exp(-t / 0.03)
    x = np.sin(2.0 * np.pi * f * t
               + i1 * np.sin(2.0 * np.pi * f * t)
               + i2 * np.sin(2.0 * np.pi * f * 14.0 * t))
    env = np.exp(-t / (dur * 0.5))
    a = int(0.002 * sr)
    env[:a] *= np.linspace(0.0, 1.0, a)
    return dsp.normalize(dsp.fade_edges(x * env, 4.0, sr), 0.9)


def lead(midi, dur, vibrato=True, octave_layer=0.0, drive=1.5, sr=SR):
    """FM saw-like lead with delayed vibrato (DOS shooter lead)."""
    f = float(dsp.midi_to_hz(midi))
    rel = 0.04
    n = int((dur + rel) * sr)
    t = np.arange(n) / sr
    if vibrato:
        depth = 0.006 * np.clip((t - 0.10) / 0.08, 0.0, 1.0)
        f_t = f * (1.0 + depth * np.sin(2.0 * np.pi * 5.8 * t))
        ph = 2.0 * np.pi * np.cumsum(f_t) / sr
    else:
        ph = 2.0 * np.pi * f * t
    idx = 1.1 + 1.3 * np.exp(-t / 0.12)
    x = np.sin(ph + idx * np.sin(ph))
    if octave_layer:
        x = x + octave_layer * np.sin(2.0 * ph + 1.2 * np.sin(2.0 * ph))
    env = dsp.adsr(n, a=0.004, d=0.08, s=0.72, r=rel, sr=sr)
    y = np.tanh(drive * x * env) / np.tanh(drive)
    y = dsp.lp(y, 7500.0, 2, sr)
    return dsp.normalize(dsp.fade_edges(y, 3.0, sr), 0.9)


# ---------------------------------------------------------------- OPL drums

def opl_kick(dur=0.26, f_start=185.0, f_end=50.0, pitch_decay=0.028,
             amp_decay=0.095, drive=1.9, click=0.4, seed=3, sr=SR):
    """OPL-style kick: pitch-swept sine/triangle body plus click."""
    n = int(dur * sr)
    t = np.arange(n) / sr
    f = f_end + (f_start - f_end) * np.exp(-t / pitch_decay)
    ph = 2.0 * np.pi * np.cumsum(f) / sr
    body = (0.7 * np.sin(ph) + 0.3 * (2.0 / np.pi) * np.arcsin(np.sin(ph))) * np.exp(-t / amp_decay)
    atk = int(0.002 * sr)
    body[:atk] *= np.linspace(0.0, 1.0, atk)
    nc = int(0.003 * sr)
    clk = dsp.noise(nc, seed) * np.exp(-np.arange(nc) / (0.0007 * sr))
    body[:nc] += click * clk
    body = np.tanh(drive * body) / np.tanh(drive)
    body = dsp.hp(body, 30.0, 2, sr)
    return dsp.normalize(dsp.fade_edges(body, 8.0, sr), 1.0)


def opl_snare(dur=0.2, seed=19, sr=SR):
    """OPL snare: band noise + metallic FM tone + high snap."""
    n = int(dur * sr)
    t = np.arange(n) / sr
    nz = dsp.hp(dsp.noise(n, seed), 1500.0, 2, sr) * np.exp(-t / 0.065)
    f = 180.0 + 60.0 * np.exp(-t / 0.02)
    ph = 2.0 * np.pi * np.cumsum(f) / sr
    tone = np.sin(ph + 1.7 * np.sin(ph * 1.48)) * np.exp(-t / 0.045)
    snap = dsp.hp(dsp.noise(n, seed + 3), 5200.0, 2, sr) * np.exp(-t / 0.028)
    x = 0.9 * nz + 0.55 * tone + 0.35 * snap
    x = dsp.hp(x, 150.0, 2, sr)
    return dsp.normalize(dsp.fade_edges(x, 4.0, sr), 1.0)


def opl_hat(open_=False, seed=29, sr=SR):
    """OPL hi-hat: steep high-passed noise, short or open decay."""
    dur, dec = (0.17, 0.05) if open_ else (0.045, 0.010)
    n = int(dur * sr)
    t = np.arange(n) / sr
    x = dsp.hp(dsp.noise(n, seed), 7800.0, 4, sr) * np.exp(-t / dec)
    a = int(0.0006 * sr)
    x[:a] *= np.linspace(0.0, 1.0, a)
    return dsp.normalize(dsp.fade_edges(x, 2.0, sr), 1.0)


def opl_tom(freq=100.0, dur=0.22, sr=SR):
    """OPL tom: triangle + sine with a downward pitch bend."""
    n = int(dur * sr)
    t = np.arange(n) / sr
    f = freq * (1.0 + 0.6 * np.exp(-t / 0.035))
    ph = 2.0 * np.pi * np.cumsum(f) / sr
    tri = (2.0 / np.pi) * np.arcsin(np.sin(ph))
    x = (0.7 * tri + 0.5 * np.sin(ph)) * np.exp(-t / 0.09)
    a = int(0.002 * sr)
    x[:a] *= np.linspace(0.0, 1.0, a)
    return dsp.normalize(dsp.fade_edges(x, 5.0, sr), 1.0)


def opl_crash(dur=1.0, decay=0.26, seed=37, sr=SR):
    """OPL crash: noise wash plus inharmonic FM cluster."""
    n = int(dur * sr)
    t = np.arange(n) / sr
    nz = dsp.hp(dsp.noise(n, seed), 4500.0, 2, sr) * np.exp(-t / decay)
    cl = np.sin(2.0 * np.pi * 520.0 * t + 2.0 * np.sin(2.0 * np.pi * 520.0 * 1.41 * t))
    cl *= np.exp(-t / (decay * 0.5))
    x = nz + 0.35 * cl
    return dsp.normalize(dsp.fade_edges(x, 5.0, sr), 1.0)


def opl_boom(dur=2.4, f_start=78.0, f_end=27.0, decay=0.55, drive=2.2, seed=43, sr=SR):
    """The final bang: sub sweep + low noise wash + bright crack."""
    n = int(dur * sr)
    t = np.arange(n) / sr
    f = f_end + (f_start - f_end) * np.exp(-t / 0.16)
    sub = np.sin(2.0 * np.pi * np.cumsum(f) / sr) * np.exp(-t / decay)
    wash = dsp.lp(dsp.noise(n, seed), 900.0, 2, sr) * np.exp(-t / (decay * 0.6))
    crack = dsp.hp(dsp.noise(n, seed + 1), 3000.0, 2, sr) * np.exp(-t / 0.08)
    x = np.tanh(drive * (0.95 * sub + 0.35 * wash)) / np.tanh(drive) + 0.3 * crack
    a = int(0.002 * sr)
    x[:a] *= np.linspace(0.0, 1.0, a)
    return dsp.normalize(dsp.fade_edges(x, 8.0, sr), 1.0)
