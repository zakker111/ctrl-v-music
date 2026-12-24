"""CTRL-V VELOCITY: three fast, clean instrumentals with a big low end.

  1. TURBO HEART   D minor, 176 BPM, 60 bars (1:22)  16-bit chip drive
  2. REDLINE       C minor, 184 BPM, 60 bars (1:18)  DOS FM action
  3. HYPER LANE    F# minor, 192 BPM, 60 bars (1:15)  8-bit pulse + FM

Pure high-tempo music: driving 16th-note bass, four-on-the-floor drums, a
strong lead melody and chord stabs. No bells, no cowbell, no coin blips, no
sirens, no odd noises. Instrumental, no vocals, all melodies original. Each
song has its own hand-written A theme, hook and softer half-time B theme.
Form for all three: intro 4 | A1 8 | A2 8 | hook 8 | B 8 | hook2 8 | break 4 |
final 8 | outro 4 (bang at bar 56).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from . import chip, dos_fm, dsp
from .dsp import SR
from .midi_export import write_midi
from .module6 import Mix, finish, note, secmap
from .wtf import sub_bass

SECS = [("intro", 4), ("A1", 8), ("A2", 8), ("hook", 8), ("B", 8),
        ("hook2", 8), ("break", 4), ("final", 8), ("outro", 4)]
BARS = 60
BANG = 56
ARP = [0, 1, 2, 3, 2, 1, 2, 3, 0, 1, 2, 4, 3, 2, 1, 2]

# 16th-note bass riffs: (step, semitone offset above the bass root, gain)
P1 = [(0, 0, 1.0), (2, 0, 0.72), (3, 12, 0.86), (4, 0, 1.0), (6, 7, 0.82), (7, 12, 0.86),
      (8, 0, 1.0), (10, 0, 0.72), (11, 12, 0.86), (12, 0, 0.94), (14, 7, 0.82), (15, 12, 0.86)]
P2 = [(0, 0, 1.0), (1, 12, 0.78), (2, 0, 0.70), (4, 0, 1.0), (6, 12, 0.86), (7, 0, 0.68),
      (8, 0, 1.0), (10, 7, 0.82), (11, 12, 0.86), (12, 0, 0.94), (13, 0, 0.64), (14, 12, 0.86),
      (15, 7, 0.82)]
P3 = [(0, 0, 1.0), (2, 12, 0.86), (4, 0, 1.0), (5, 0, 0.66), (6, 7, 0.82), (7, 12, 0.86),
      (8, 0, 1.0), (10, 12, 0.86), (11, 0, 0.68), (12, 0, 0.94), (14, 12, 0.86), (15, 0, 0.70)]
P4 = [(0, 0, 1.0), (1, 0, 0.64), (2, 12, 0.86), (3, 0, 0.62), (4, 0, 1.0), (6, 7, 0.82),
      (7, 12, 0.86), (8, 0, 1.0), (9, 0, 0.62), (10, 12, 0.86), (11, 0, 0.62), (12, 7, 0.84),
      (13, 12, 0.86), (14, 0, 0.70), (15, 7, 0.82)]
SOFT = [(0, 0, 1.0), (2, 0, 0.72), (4, 0, 0.94), (6, 7, 0.82), (8, 0, 1.0), (10, 12, 0.86),
        (12, 0, 0.94), (14, 7, 0.82)]


# ---------------------------------------------------------------- new bass voice

def drive_bass(midi, dur, drive=2.2, sr=SR):
    """Clean driving bass: saw + square + FM bite, low-passed, strong low mids."""
    f = float(dsp.midi_to_hz(midi))
    n = int(dur * sr)
    t = np.arange(n) / sr
    idx = 2.2 * np.exp(-t / 0.055) + 0.5
    fm = np.sin(2.0 * np.pi * f * t + idx * np.sin(2.0 * np.pi * f * t))
    fm += 0.35 * np.sin(4.0 * np.pi * f * t + 1.2 * np.sin(2.0 * np.pi * f * t))
    raw = (0.45 * dsp.osc("saw", f, n, sr=sr)
           + 0.25 * dsp.osc("square", f, n, detune_cents=-5.0, sr=sr)
           + 0.60 * fm)
    env = dsp.pluck_env(n, 0.002, max(dur * 0.85, 0.05), sr=sr)
    x = np.tanh(drive * raw * env) / np.tanh(drive)
    x = dsp.lp(dsp.hp(x, 34.0, 2, sr), 2200.0, 2, sr)
    return dsp.normalize(dsp.fade_edges(x, 3.0, sr), 0.9)


# ---------------------------------------------------------------- helpers

def _bass_note(kind, nn, dur, cache):
    key = ("bs", kind, nn, round(dur, 3))
    if kind == "drive":
        return note(cache, key, lambda q=nn, dd=dur: drive_bass(q, dd))
    if kind == "slap":
        return note(cache, key, lambda q=nn, dd=dur: dos_fm.slap_bass(q, dd, drive=2.2))
    return note(cache, key, lambda q=nn, dd=dur: chip.fm_bass_note(q, dd))


def _lead_note(kind, nn, dur, layer, duty, cache):
    if kind == "chip":
        key = ("ld", kind, nn, round(dur, 4), layer, duty)
        return note(cache, key, lambda q=nn, dd=dur, l=layer, du=duty:
                    chip.lead_note(q, dd, duty=du, octave_layer=l))
    key = ("ld", kind, nn, round(dur, 4), layer)
    return note(cache, key, lambda q=nn, dd=dur, l=layer:
                dos_fm.lead(q, dd, vibrato=True, octave_layer=l))


def _play_lead(m, cache, notes, b0, spb, gain, kind, duty, layer=0.0, octave=False, low=False):
    for b, d, nn in notes:
        y = _lead_note(kind, nn, d * spb, layer, duty, cache)
        m.add("lead", (b0 * 4 + b) * spb, y, gain)
        m.midi(b0 * 4 + b, d, nn, 106, 4)
        if octave:
            y2 = _lead_note(kind, nn + 12, d * spb, 0.0, 0.5, cache)
            m.add("lead", (b0 * 4 + b) * spb, y2, gain * 0.40)
        if low:
            y3 = _lead_note(kind, nn - 12, d * spb, 0.0, 0.5, cache)
            m.add("lead", (b0 * 4 + b) * spb, y3, gain * 0.34)


def _brass(c, dur, index, cache):
    key = ("br", tuple(c["pad"]), round(dur, 3), index)
    return note(cache, key, lambda c=c, dd=dur, i=index:
                dos_fm.brass(c["pad"] + [c["pad"][0] + 12], dd, index=i))


def _pad(kind, c, dur, cache):
    key = ("pd", kind, tuple(c["pad"]))
    if kind == "opl":
        return note(cache, key, lambda c=c: dsp.pad_chord(c["pad"], dur, cutoff=1300.0, attack=0.03, release=0.22))
    return note(cache, key, lambda c=c: chip.chord_note(c["pad"], dur, duty=0.25))


def _arp_16(m, cache, c, bar, step, gain, duty=0.25, double=0.0):
    tb = bar * step * 16
    tn = c["arp"] + [c["arp"][0] + 12]
    for s, idx in enumerate(ARP):
        y = note(cache, ("arp", duty, tn[idx]), lambda q=tn[idx], du=duty: chip.arp_note(q, step * 0.9, duty=du))
        v = 1.0 if s % 4 == 0 else (0.8 if s % 2 == 0 else 0.62)
        m.add("arp", tb + s * step, y, gain * v, pan=0.32 if s % 2 == 0 else -0.32)
        if double:
            yh = note(cache, ("arp", duty, tn[idx] + 12), lambda q=tn[idx], du=duty: chip.arp_note(q + 12, step * 0.9, duty=du))
            m.add("arp", tb + s * step, yh, double * v, pan=-0.32 if s % 2 == 0 else 0.32)


def _epiano_8(m, cache, c, bar, spb, step, gain):
    tb = bar * spb * 4
    tn = c["arp"] + [c["arp"][0] + 12]
    for s in range(0, 16, 2):
        idx = ARP[s]
        y = note(cache, ("ep", tn[idx]), lambda q=tn[idx]: dos_fm.epiano(q, step * 1.7))
        m.add("stab", tb + s * step, y, gain * (1.0 if s % 4 == 0 else 0.78), pan=0.20 if s % 4 == 0 else -0.20)


def _drums(kit, m):
    if kit == "chip":
        d = dict(
            kick=chip.kick(duration=0.27, f_start=218.0, f_end=48.0, pitch_decay=0.029, amp_decay=0.108, drive=2.4, click=0.40),
            sn=chip.snare(0.18, seed=41), clap=dsp.clap(0.20, seed=61, tail=0.04),
            ghost=chip.snare(0.10, seed=43), hat=chip.hat(), ohat=chip.hat(open_=True),
            crash=chip.crash(1.05, 0.27),
            toms=(chip.tom(142.0, 0.15), chip.tom(106.0, 0.17), chip.tom(80.0, 0.21)),
            boom=dsp.impact(1.5))
    elif kit == "chip2":
        d = dict(
            kick=chip.kick(duration=0.25, f_start=236.0, f_end=50.0, pitch_decay=0.025, amp_decay=0.098, drive=2.6, click=0.42),
            sn=chip.snare(0.16, seed=47), clap=dsp.clap(0.17, seed=67, tail=0.03),
            ghost=chip.snare(0.09, seed=49), hat=chip.hat(seed=19), ohat=chip.hat(open_=True, seed=19),
            crash=chip.crash(0.9, 0.24),
            toms=(chip.tom(140.0, 0.14), chip.tom(108.0, 0.15), chip.tom(82.0, 0.19)),
            boom=dsp.impact(1.4))
    else:
        d = dict(
            kick=dos_fm.opl_kick(dur=0.27, f_start=205.0, f_end=49.0, pitch_decay=0.029, amp_decay=0.108, drive=2.2, click=0.44),
            sn=dos_fm.opl_snare(0.19, seed=29), clap=dsp.clap(0.20, seed=63, tail=0.04),
            ghost=chip.snare(0.10, seed=31), hat=dos_fm.opl_hat(), ohat=dos_fm.opl_hat(open_=True),
            crash=dos_fm.opl_crash(1.05, 0.26),
            toms=(dos_fm.opl_tom(140.0, 0.16), dos_fm.opl_tom(105.0, 0.18), dos_fm.opl_tom(80.0, 0.22)),
            boom=dos_fm.opl_boom(2.2))
    d["riser"] = dsp.riser(m.bar)
    d["impact"] = dsp.impact(1.5)
    return d


def _prog(cyc, bch, brk, out):
    rows = []
    for name, nbar in SECS:
        if name == "B":
            rows += bch
        elif name == "break":
            rows += brk
        elif name == "outro":
            rows += out
        else:
            rows += [cyc[i % 4] for i in range(nbar)]
    return rows


def _build(cfg, spec=None):
    at, bars = secmap(SECS)
    assert bars == BARS, bars
    m = Mix(bars, cfg["bpm"])
    spb, step = m.spb, m.step
    prog = cfg["prog"]
    assert len(prog) == bars, len(prog)
    chords = cfg["ch"]
    cache = {}
    D = _drums(cfg["kit"], m)
    KICK, SN, CLAP, GHOST = D["kick"], D["sn"], D["clap"], D["ghost"]
    HAT, OHAT, CRASH = D["hat"], D["ohat"], D["crash"]
    BOOM, RISER, IMPACT = D["boom"], D["riser"], D["impact"]
    TOM_H, TOM_M, TOM_L = D["toms"]
    kind_b, kind_l, kind_p = cfg["bass"], cfg["lead"], cfg["pad"]
    arp_duty, lead_duty = cfg["arp_duty"], cfg["duty"]
    tonic = chords[cfg["tonic"]]

    for bar in range(bars):
        sec, kbar, _ = at[bar]
        ch = prog[bar]
        c = chords[ch]
        tb = bar * m.bar
        rb = c["root"] + 12
        energy = sec in ("A2", "hook", "hook2", "final")
        big = sec in ("hook", "hook2", "final")
        hard = sec == "final"

        if bar == BANG:
            m.kick(tb, KICK, 1.0)
            m.midi(bar * 4, 0.5, 36, 127, 10)
            m.add("snare", tb, SN, 0.95)
            m.add("snare", tb, CLAP, 0.62)
            m.add("fx", tb, CRASH, 0.74)
            m.add("fx", tb, IMPACT, 0.9)
            if cfg["kit"] == "opl":
                m.add("fx", tb, BOOM, 0.88)
            m.add("bass", tb, _bass_note(kind_b, tonic["root"] + 12, 1.5, cache), 0.68)
            m.add("bass", tb, note(cache, ("endsub", tonic["root"]), lambda q=tonic["root"]: sub_bass(q, 1.6)), 0.50)
            m.add("stab", tb, _brass(tonic, 0.9, 1.8, cache), 0.46)
            m.add("lead", tb, note(cache, ("endl", tonic["arp"][2] + 12),
                                   lambda q=tonic["arp"][2] + 12:
                                   chip.lead_note(q, 1.7, duty=0.25, octave_layer=0.5) if kind_l == "chip"
                                   else dos_fm.lead(q, 1.7, vibrato=True, octave_layer=0.5)), 0.54)
            m.midi(bar * 4, 1.5, tonic["arp"][2], 112, 4)
            continue
        if bar > BANG:
            if kbar == 1:
                m.kick(tb, KICK, 0.55)
                m.add("pad", tb, _pad(kind_p, c, m.bar, cache), 0.38)
                m.add("bass", tb, note(cache, ("outb", c["root"]), lambda q=c["root"]: sub_bass(q, 2.5 * spb)), 0.46)
            continue

        # ---- drums
        if energy or sec == "A1":
            gk = 0.85 if sec == "A1" else (0.98 if big else 0.92)
            for s in (0, 4, 8, 12):
                m.kick(tb + s * step, KICK, gk)
                m.midi(bar * 4 + s / 4, 0.24, 36, 118 if big else 110, 10)
            if bar % 2 == 1 or hard:
                m.kick(tb + 14 * step, KICK, 0.64 if not hard else 0.74)
                m.midi(bar * 4 + 3.5, 0.2, 36, 104, 10)
            if hard:
                m.kick(tb + 6 * step, KICK, 0.58)
                m.midi(bar * 4 + 1.5, 0.2, 36, 98, 10)
            for s in (4, 12):
                m.add("snare", tb + s * step, SN, 0.88 if big else 0.80)
                m.midi(bar * 4 + s / 4, 0.25, 38, 114, 10)
                if big or sec == "A2":
                    m.add("snare", tb + s * step, CLAP, 0.52 if hard else (0.44 if big else 0.30))
            for s in (7, 15):
                m.add("snare", tb + s * step, GHOST, 0.28 if big else 0.22)
            for s in range(16):
                if sec == "A1" and s % 2 == 1:
                    continue
                v = 0.38 if s % 4 == 0 else (0.26 if s % 2 == 0 else 0.14)
                m.add("hats", tb + s * step, HAT, v, pan=0.26 if s % 2 == 0 else -0.26)
            if big or sec == "A2":
                for s in (2, 6, 10, 14):
                    m.add("hats", tb + s * step, OHAT, 0.24 if not hard else 0.27, pan=-0.22 if s % 4 == 2 else 0.22)
            if hard:
                for s in (2, 6, 10, 14):
                    m.add("snare", tb + s * step, CLAP, 0.26, pan=0.24 if s in (2, 10) else -0.24)
            if kbar % 4 == 3 or (hard and kbar % 2 == 1):
                for i, (s, tom) in enumerate(((12, TOM_H), (13, TOM_M), (14, TOM_L), (15, TOM_L))):
                    m.add("snare", tb + s * step, tom, 0.48 + 0.10 * i, pan=0.3 if i < 2 else -0.3)
                    m.midi(bar * 4 + s / 4, 0.2, 41 + i, 106, 10)
            if kbar == 0 and big:
                m.add("fx", tb, CRASH, 0.50)
                m.midi(bar * 4, 0.5, 49, 104, 10)
            if hard and kbar == 4:
                m.add("fx", tb, CRASH, 0.50)
                m.add("fx", tb, IMPACT, 0.5)
            if hard and kbar == 6:
                for i, s in enumerate(range(8, 16)):
                    m.add("snare", tb + s * step, GHOST, 0.22 + 0.025 * i)
            if hard and kbar == 7:
                for i, s in enumerate(range(16)):
                    m.add("snare", tb + s * step, GHOST, 0.22 + 0.035 * i)
                m.add("fx", tb, RISER, 0.40)
        elif sec == "intro":
            for s in (0, 4, 8, 12):
                m.kick(tb + s * step, KICK, 0.72 if kbar < 2 else 0.86)
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.24 if s % 4 == 0 else 0.14, pan=0.2 if s % 4 == 0 else -0.2)
            if kbar == 3:
                for i, s in enumerate(range(16)):
                    m.add("snare", tb + s * step, GHOST, 0.16 + 0.03 * i)
                    m.midi(bar * 4 + s / 4, 0.15, 38, 84 + 3 * i, 10)
                m.add("fx", tb, RISER, 0.36)
        elif sec == "B":
            m.kick(tb, KICK, 0.82)
            m.kick(tb + 8 * step, KICK, 0.76)
            m.add("snare", tb + 8 * step, SN, 0.82)
            m.add("snare", tb + 8 * step, CLAP, 0.36)
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.24 if s % 4 == 0 else 0.14, pan=0.2 if s % 4 == 0 else -0.2)
            if kbar == 7:
                for i, s in enumerate(range(8, 16)):
                    m.add("snare", tb + s * step, GHOST, 0.18 + 0.03 * i)
                m.add("fx", tb, RISER, 0.34)
        elif sec == "break":
            m.kick(tb, KICK, 0.86)
            m.kick(tb + 8 * step, KICK, 0.78)
            for s in (4, 12):
                m.add("snare", tb + s * step, SN, 0.82)
                m.add("snare", tb + s * step, CLAP, 0.42)
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.22 if s % 4 == 0 else 0.14)
            if kbar >= 2:
                rng = range(8, 16) if kbar == 2 else range(16)
                for i, s in enumerate(rng):
                    m.add("snare", tb + s * step, GHOST, 0.18 + 0.03 * i + (0.08 if kbar == 3 else 0.0))
            if kbar == 3:
                m.add("fx", tb, RISER, 0.40)

        # ---- bass
        if energy or sec == "A1":
            pat = {"A1": P1, "A2": P2, "hook": P3, "hook2": P3, "final": P4}[sec]
            for s, off, g in pat:
                nn = rb + off
                dl = step * 1.65
                y = _bass_note(kind_b, nn, dl, cache)
                m.add("bass", tb + s * step, y, 0.72 * g)
                m.midi(bar * 4 + s / 4, 0.18, nn - 12, 108, 1)
                if hard:
                    yh = _bass_note(kind_b, nn + 12, dl, cache)
                    m.add("bass", tb + s * step, yh, 0.26 * g, pan=0.10 if off else -0.10)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.66)
            m.add("bass", tb + 8 * step, note(cache, ("sub", c["root"], 1.5), lambda q=c["root"]: sub_bass(q, 1.5 * spb)), 0.58)
        elif sec == "intro":
            if kbar < 2:
                m.add("bass", tb, _bass_note(kind_b, rb, 1.9 * spb, cache), 0.46)
                m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.40)
            else:
                for s in (0, 8):
                    m.add("bass", tb + s * step, _bass_note(kind_b, rb, step * 3.5, cache), 0.48)
        elif sec in ("B", "break"):
            for s, off, g in SOFT:
                nn = rb + off
                y = _bass_note(kind_b, nn, step * 1.5, cache)
                m.add("bass", tb + s * step, y, (0.50 if sec == "B" else 0.46) * g)
                m.midi(bar * 4 + s / 4, 0.2, nn - 12, 98, 1)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.48)

        # ---- arp + pad + epiano
        if energy or sec == "A1":
            g = {"A1": 0.22, "A2": 0.27, "hook": 0.31, "hook2": 0.33, "final": 0.37}[sec]
            _arp_16(m, cache, c, bar, step, g, duty=arp_duty, double=0.55 * g if hard else 0.0)
        elif sec in ("intro", "B", "break"):
            _arp_16(m, cache, c, bar, step, 0.20 if sec == "intro" else 0.18, duty=arp_duty)
        if sec in ("intro", "B", "break"):
            m.add("pad", tb, _pad(kind_p, c, m.bar, cache), 0.26)
        elif energy and sec != "A1":
            m.add("pad", tb, _pad(kind_p, c, m.bar, cache), 0.17)
        if sec in ("B", "break"):
            _epiano_8(m, cache, c, bar, spb, step, 0.24 if sec == "break" else 0.22)

        # ---- brass stabs
        if sec in ("A1", "A2"):
            for s in (4, 12):
                m.add("stab", tb + s * step, _brass(c, 0.2, 1.3, cache), 0.24, pan=0.22 if s == 4 else -0.22)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 92, 2)
        if big:
            for s in (2, 6, 10, 14):
                m.add("stab", tb + s * step, _brass(c, 0.22, 1.6, cache), 0.44 if hard else 0.36,
                      pan=0.26 if s in (2, 10) else -0.26)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 96, 2)
            if hard:
                for s in (0, 4, 8, 12):
                    m.add("stab", tb + s * step, _brass(c, 0.30, 1.4, cache), 0.28, pan=0.16 if s % 8 == 0 else -0.16)

    # ---- themes
    A, H, B = cfg["A"], cfg["H"], cfg["B"]
    _play_lead(m, cache, A, 4, spb, 0.48, kind_l, lead_duty)                                   # A1
    _play_lead(m, cache, A, 12, spb, 0.50, kind_l, lead_duty, layer=0.32)                      # A2
    _play_lead(m, cache, H, 20, spb, 0.52, kind_l, lead_duty, layer=0.36)                      # hook
    _play_lead(m, cache, B, 28, spb, 0.46, kind_l, lead_duty)                                  # B
    _play_lead(m, cache, H, 36, spb, 0.54, kind_l, lead_duty, layer=0.42, octave=True)         # hook2
    _play_lead(m, cache, H, 48, spb, 0.57, kind_l, lead_duty, layer=0.48, octave=True, low=True)  # final
    return m


# ================================================================ 1. TURBO HEART
# D minor, 176 BPM, 60 bars = 81.82 s (1:22). 16-bit chip drive.

TURBO_CH = {
    "Dm": dict(root=26, pad=[50, 53, 57, 62], arp=[62, 65, 69, 74]),
    "Bb": dict(root=34, pad=[53, 58, 62, 65], arp=[65, 70, 74, 77]),
    "F":  dict(root=29, pad=[53, 57, 60, 65], arp=[65, 69, 72, 77]),
    "C":  dict(root=36, pad=[52, 55, 60, 64], arp=[64, 67, 72, 76]),
}
TURBO_A = [
    (0, .75, 74), (.75, .25, 72), (1, .5, 74), (1.5, .5, 77), (2, .5, 76), (2.5, .5, 74), (3, 1, 69),
    (4, .75, 69), (4.75, .25, 72), (5, .5, 74), (5.5, .5, 72), (6, .75, 69), (6.75, .25, 67), (7, 1, 69),
    (8, .75, 70), (8.75, .25, 74), (9, .5, 77), (9.5, .5, 74), (10, 1, 70), (11, .5, 74), (11.5, .5, 77),
    (12, .75, 77), (12.75, .25, 74), (13, .5, 72), (13.5, .5, 70), (14, 1.5, 74), (15.5, .5, 70),
    (16, .75, 72), (16.75, .25, 69), (17, .5, 72), (17.5, .5, 77), (18, .5, 76), (18.5, .5, 74), (19, 1, 72),
    (20, .75, 69), (20.75, .25, 72), (21, .5, 77), (21.5, .5, 72), (22, .75, 69), (22.75, .25, 72), (23, 1, 77),
    (24, .5, 76), (24.5, .5, 79), (25, .5, 76), (25.5, .5, 72), (26, .5, 74), (26.5, .5, 76), (27, 1, 79),
    (28, .75, 76), (28.75, .25, 74), (29, .5, 72), (29.5, .5, 76), (30, 1.5, 79), (31.5, .5, 76),
]
TURBO_H = [
    (0, 1, 77), (1, .5, 81), (1.5, .5, 79), (2, 1, 77), (3, .5, 74), (3.5, .5, 72),
    (4, 1, 74), (5, .5, 72), (5.5, .5, 74), (6, 1, 77), (7, .5, 79), (7.5, .5, 77),
    (8, 1, 74), (9, .5, 77), (9.5, .5, 74), (10, 1, 70), (11, .5, 72), (11.5, .5, 74),
    (12, 1, 77), (13, .5, 79), (13.5, .5, 82), (14, 1.5, 77), (15.5, .5, 74),
    (16, 1, 72), (17, .5, 76), (17.5, .5, 79), (18, 1, 77), (19, .5, 72), (19.5, .5, 69),
    (20, 1, 72), (21, .5, 77), (21.5, .5, 81), (22, 1, 77), (23, .5, 72), (23.5, .5, 74),
    (24, 1, 76), (25, .5, 79), (25.5, .5, 76), (26, 1, 72), (27, .5, 74), (27.5, .5, 76),
    (28, 1, 79), (29, .5, 76), (29.5, .5, 72), (30, 1, 74), (31, 1, 72),
]
TURBO_B = [
    (0, 1, 74), (1, .5, 70), (1.5, .5, 74), (2, 1, 77), (3, .5, 74), (3.5, .5, 70),
    (4, 1, 72), (5, .5, 69), (5.5, .5, 72), (6, 1, 77), (7, .5, 72), (7.5, .5, 69),
    (8, 1, 76), (9, .5, 72), (9.5, .5, 76), (10, 1, 79), (11, .5, 76), (11.5, .5, 72),
    (12, 1, 74), (13, .5, 77), (13.5, .5, 74), (14, 1, 69), (15, 1, 74),
    (16, 1, 74), (17, .5, 70), (17.5, .5, 74), (18, 1, 77), (19, .5, 79), (19.5, .5, 77),
    (20, 1, 72), (21, .5, 69), (21.5, .5, 72), (22, 1, 77), (23, .5, 81), (23.5, .5, 77),
    (24, 1, 79), (25, .5, 76), (25.5, .5, 72), (26, 1, 76), (27, .5, 79), (27.5, .5, 76),
    (28, 1, 72), (29, 1, 76), (30, 1, 79), (31, 1, 84),
]
TURBO_CFG = dict(bpm=176, ch=TURBO_CH, A=TURBO_A, H=TURBO_H, B=TURBO_B, tonic="Dm",
                 prog=_prog(["Dm", "Bb", "F", "C"],
                            ["Bb", "F", "C", "Dm", "Bb", "F", "C", "C"],
                            ["Dm", "Bb", "C", "C"], ["Dm", "C", "Dm", "Dm"]),
                 kit="chip", bass="drive", lead="chip", pad="chip", duty=0.25, arp_duty=0.25)


# ================================================================ 2. REDLINE
# C minor, 184 BPM, 60 bars = 78.26 s (1:18). DOS FM action.

RED_CH = {
    "Cm": dict(root=24, pad=[48, 51, 55, 60], arp=[60, 63, 67, 72]),
    "Ab": dict(root=32, pad=[56, 60, 63, 68], arp=[60, 63, 68, 72]),
    "Eb": dict(root=27, pad=[51, 55, 58, 63], arp=[63, 67, 70, 75]),
    "Bb": dict(root=34, pad=[50, 53, 58, 62], arp=[62, 65, 70, 74]),
}
RED_A = [
    (0, .75, 72), (.75, .25, 70), (1, .5, 72), (1.5, .5, 75), (2, .5, 74), (2.5, .5, 72), (3, 1, 67),
    (4, .75, 67), (4.75, .25, 70), (5, .5, 72), (5.5, .5, 70), (6, .75, 67), (6.75, .25, 65), (7, 1, 67),
    (8, .75, 68), (8.75, .25, 72), (9, .5, 75), (9.5, .5, 72), (10, 1, 68), (11, .5, 72), (11.5, .5, 75),
    (12, .75, 75), (12.75, .25, 72), (13, .5, 70), (13.5, .5, 68), (14, 1.5, 72), (15.5, .5, 68),
    (16, .75, 70), (16.75, .25, 67), (17, .5, 70), (17.5, .5, 75), (18, .5, 74), (18.5, .5, 72), (19, 1, 70),
    (20, .75, 67), (20.75, .25, 70), (21, .5, 75), (21.5, .5, 70), (22, .75, 67), (22.75, .25, 70), (23, 1, 75),
    (24, .5, 74), (24.5, .5, 77), (25, .5, 74), (25.5, .5, 70), (26, .5, 72), (26.5, .5, 74), (27, 1, 77),
    (28, .75, 74), (28.75, .25, 72), (29, .5, 70), (29.5, .5, 74), (30, 1.5, 77), (31.5, .5, 74),
]
RED_H = [
    (0, 1, 75), (1, .5, 79), (1.5, .5, 77), (2, 1, 75), (3, .5, 72), (3.5, .5, 70),
    (4, 1, 72), (5, .5, 70), (5.5, .5, 72), (6, 1, 75), (7, .5, 77), (7.5, .5, 75),
    (8, 1, 72), (9, .5, 75), (9.5, .5, 72), (10, 1, 68), (11, .5, 70), (11.5, .5, 72),
    (12, 1, 75), (13, .5, 77), (13.5, .5, 80), (14, 1.5, 75), (15.5, .5, 72),
    (16, 1, 70), (17, .5, 74), (17.5, .5, 77), (18, 1, 75), (19, .5, 70), (19.5, .5, 67),
    (20, 1, 70), (21, .5, 75), (21.5, .5, 79), (22, 1, 75), (23, .5, 70), (23.5, .5, 72),
    (24, 1, 74), (25, .5, 77), (25.5, .5, 74), (26, 1, 70), (27, .5, 72), (27.5, .5, 74),
    (28, 1, 77), (29, .5, 74), (29.5, .5, 70), (30, 1, 72), (31, 1, 70),
]
RED_B = [
    (0, 1, 72), (1, .5, 68), (1.5, .5, 72), (2, 1, 75), (3, .5, 72), (3.5, .5, 68),
    (4, 1, 70), (5, .5, 67), (5.5, .5, 70), (6, 1, 75), (7, .5, 70), (7.5, .5, 67),
    (8, 1, 74), (9, .5, 70), (9.5, .5, 74), (10, 1, 77), (11, .5, 74), (11.5, .5, 70),
    (12, 1, 72), (13, .5, 75), (13.5, .5, 72), (14, 1, 67), (15, 1, 72),
    (16, 1, 72), (17, .5, 68), (17.5, .5, 72), (18, 1, 75), (19, .5, 77), (19.5, .5, 75),
    (20, 1, 70), (21, .5, 67), (21.5, .5, 70), (22, 1, 75), (23, .5, 79), (23.5, .5, 75),
    (24, 1, 77), (25, .5, 74), (25.5, .5, 70), (26, 1, 74), (27, .5, 77), (27.5, .5, 74),
    (28, 1, 70), (29, 1, 74), (30, 1, 77), (31, 1, 82),
]
RED_CFG = dict(bpm=184, ch=RED_CH, A=RED_A, H=RED_H, B=RED_B, tonic="Cm",
               prog=_prog(["Cm", "Ab", "Eb", "Bb"],
                          ["Ab", "Eb", "Bb", "Cm", "Ab", "Eb", "Bb", "Bb"],
                          ["Cm", "Ab", "Bb", "Bb"], ["Cm", "Bb", "Cm", "Cm"]),
               kit="opl", bass="slap", lead="fm", pad="opl", duty=0.25, arp_duty=0.125)


# ================================================================ 3. HYPER LANE
# F# minor, 192 BPM, 60 bars = 75.00 s (1:15). 8-bit pulse + FM.

HYPER_CH = {
    "F#m": dict(root=30, pad=[54, 57, 61, 66], arp=[66, 69, 73, 78]),
    "D":   dict(root=26, pad=[50, 54, 57, 62], arp=[62, 66, 69, 74]),
    "A":   dict(root=33, pad=[52, 57, 61, 64], arp=[64, 69, 73, 76]),
    "E":   dict(root=28, pad=[52, 56, 59, 64], arp=[64, 68, 71, 76]),
}
HYPER_A = [
    (0, .75, 78), (.75, .25, 76), (1, .5, 78), (1.5, .5, 81), (2, .5, 80), (2.5, .5, 78), (3, 1, 73),
    (4, .75, 73), (4.75, .25, 76), (5, .5, 78), (5.5, .5, 76), (6, .75, 73), (6.75, .25, 71), (7, 1, 73),
    (8, .75, 74), (8.75, .25, 78), (9, .5, 81), (9.5, .5, 78), (10, 1, 74), (11, .5, 78), (11.5, .5, 81),
    (12, .75, 81), (12.75, .25, 78), (13, .5, 76), (13.5, .5, 74), (14, 1.5, 78), (15.5, .5, 74),
    (16, .75, 76), (16.75, .25, 73), (17, .5, 76), (17.5, .5, 81), (18, .5, 80), (18.5, .5, 78), (19, 1, 76),
    (20, .75, 73), (20.75, .25, 76), (21, .5, 81), (21.5, .5, 76), (22, .75, 73), (22.75, .25, 76), (23, 1, 81),
    (24, .5, 80), (24.5, .5, 83), (25, .5, 80), (25.5, .5, 76), (26, .5, 78), (26.5, .5, 80), (27, 1, 83),
    (28, .75, 80), (28.75, .25, 78), (29, .5, 76), (29.5, .5, 80), (30, 1.5, 83), (31.5, .5, 80),
]
HYPER_H = [
    (0, 1, 81), (1, .5, 85), (1.5, .5, 83), (2, 1, 81), (3, .5, 78), (3.5, .5, 76),
    (4, 1, 78), (5, .5, 76), (5.5, .5, 78), (6, 1, 81), (7, .5, 83), (7.5, .5, 81),
    (8, 1, 78), (9, .5, 81), (9.5, .5, 78), (10, 1, 74), (11, .5, 76), (11.5, .5, 78),
    (12, 1, 81), (13, .5, 83), (13.5, .5, 86), (14, 1.5, 81), (15.5, .5, 78),
    (16, 1, 76), (17, .5, 80), (17.5, .5, 83), (18, 1, 81), (19, .5, 76), (19.5, .5, 73),
    (20, 1, 76), (21, .5, 81), (21.5, .5, 85), (22, 1, 81), (23, .5, 76), (23.5, .5, 78),
    (24, 1, 80), (25, .5, 83), (25.5, .5, 80), (26, 1, 76), (27, .5, 78), (27.5, .5, 80),
    (28, 1, 83), (29, .5, 80), (29.5, .5, 76), (30, 1, 78), (31, 1, 76),
]
HYPER_B = [
    (0, 1, 78), (1, .5, 74), (1.5, .5, 78), (2, 1, 81), (3, .5, 78), (3.5, .5, 74),
    (4, 1, 76), (5, .5, 73), (5.5, .5, 76), (6, 1, 81), (7, .5, 76), (7.5, .5, 73),
    (8, 1, 80), (9, .5, 76), (9.5, .5, 80), (10, 1, 83), (11, .5, 80), (11.5, .5, 76),
    (12, 1, 78), (13, .5, 81), (13.5, .5, 78), (14, 1, 73), (15, 1, 78),
    (16, 1, 78), (17, .5, 74), (17.5, .5, 78), (18, 1, 81), (19, .5, 83), (19.5, .5, 81),
    (20, 1, 76), (21, .5, 73), (21.5, .5, 76), (22, 1, 81), (23, .5, 85), (23.5, .5, 81),
    (24, 1, 83), (25, .5, 80), (25.5, .5, 76), (26, 1, 80), (27, .5, 83), (27.5, .5, 80),
    (28, 1, 76), (29, 1, 80), (30, 1, 83), (31, 1, 88),
]
HYPER_CFG = dict(bpm=192, ch=HYPER_CH, A=HYPER_A, H=HYPER_H, B=HYPER_B, tonic="F#m",
                 prog=_prog(["F#m", "D", "A", "E"],
                            ["D", "A", "E", "F#m", "D", "A", "E", "E"],
                            ["F#m", "D", "E", "E"], ["F#m", "E", "F#m", "F#m"]),
                 kit="chip2", bass="fm", lead="chip", pad="chip", duty=0.25, arp_duty=0.25)


# ================================================================ specs

def build_turbo(spec=None):
    return _build(TURBO_CFG, spec)


def build_redline(spec=None):
    return _build(RED_CFG, spec)


def build_hyper(spec=None):
    return _build(HYPER_CFG, spec)


_GAINS = dict(kick=1.00, snare=2.1, hats=2.0, bass=2.05, arp=1.9, stab=1.4, pad=1.0, lead=1.0, bells=0.0, fx=0.95)
_DUCK = dict(bass=0.22, arp=0.12, pad=0.12, stab=0.12, lead=0.05)
_SEND = dict(snare=0.10, arp=0.10, stab=0.12, pad=0.20, lead=0.16, fx=0.14)

SPECS = {
    "turbo": dict(stem="CTRL-V_TURBO_HEART", title="TURBO HEART", fn=build_turbo,
                  gains=dict(_GAINS), duck=dict(_DUCK), send=dict(_SEND),
                  rms_db=-13.3, fade_out_s=2.4, tp_db=-0.85),
    "redline": dict(stem="CTRL-V_REDLINE", title="REDLINE", fn=build_redline,
                    gains=dict(_GAINS), duck=dict(_DUCK), send=dict(_SEND),
                    rms_db=-13.3, fade_out_s=2.4, tp_db=-0.85),
    "hyper": dict(stem="CTRL-V_HYPER_LANE", title="HYPER LANE", fn=build_hyper,
                  gains=dict(_GAINS), duck=dict(_DUCK), send=dict(_SEND),
                  rms_db=-13.3, fade_out_s=2.4, tp_db=-1.4),
}


def build_all(out_dir="songs", only=None, verbose=True):
    results = []
    for name, spec in SPECS.items():
        if only and name != only:
            continue
        m = spec["fn"](spec)
        mix, stems, stats = finish(m, spec["gains"], spec["duck"], spec["send"],
                                   rms_db=spec.get("rms_db", -13.3), ceiling_db=spec.get("ceiling_db", -1.5),
                                   tp_db=spec.get("tp_db", -0.85), fade_out_s=spec["fade_out_s"],
                                   ir_kw=spec.get("ir_kw"), verbose=verbose, label=spec["title"])
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        wav = out_dir / f"{spec['stem']}.wav"
        sf.write(str(wav), mix.astype(np.float32), SR, subtype="PCM_24")
        mid = out_dir / f"{spec['stem']}.mid"
        write_midi(mid, m.ev, bpm=m.bpm)
        results.append(dict(name=name, wav=wav, mid=mid, midi=mid, stats=stats, title=spec["title"],
                            bpm=int(m.bpm), bars=m.bars, notes=len(m.ev), duration_s=len(mix) / SR))
        _ = stems
    return results
