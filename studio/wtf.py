"""CTRL-V WTF_MACHINE: rough 8-bit NES-style banger, instrumental.

A minor, 152 BPM, 48 bars = 75.8 s.  New voice: `screech_bass` (driven pulse + sub
+ FM scream through a high band-pass).  The beat is a heartbeat: kick pairs
"lub-dub" (steps 0+2, 8+10) under a popping chip snare.  Form:

  intro 4 | drop1 8 | uplift 8 | down 4 | drop2 12 | uplift2 8 | outro 4 (bang at 44)

Ups and downs: intro and "down" have no snare and a soft heartbeat; "uplift" and
"uplift2" are the bright, high, feel-good parts (major-ish F-G-Am-C lift, bells,
octave lead); the drops are the rough, screeching bass parts.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from . import chip, dsp
from .dsp import SR
from .midi_export import write_midi
from .module6 import Mix, finish, note, secmap

BPM = 152
BARS = 48

WTF_CH = {
    "Am": dict(root=33, pad=[57, 60, 64, 69], arp=[69, 72, 76, 81]),   # A1 root; A3 C4 E4 A4
    "F":  dict(root=29, pad=[53, 57, 60, 65], arp=[65, 69, 72, 77]),   # F1 root; F3 A3 C4 F4
    "G":  dict(root=31, pad=[55, 59, 62, 67], arp=[67, 71, 74, 79]),
    "C":  dict(root=36, pad=[48, 55, 60, 64], arp=[64, 67, 72, 76]),
}

# Rough 8-bar drop hook (32 beats): Am Am F G | Am Am F G
WTF_HOOK_A = [
    (0, .5, 76), (.5, .5, 76), (1, .25, 74), (1.25, .25, 72), (1.5, .5, 74), (2, .5, 76), (2.5, .25, 79), (2.75, .25, 76), (3, .5, 74), (3.5, .5, 72),
    (4, .5, 69), (4.5, .25, 72), (4.75, .25, 76), (5, .5, 81), (5.5, .5, 79), (6, .5, 76), (6.5, .5, 74), (7, 1, 72),
    (8, .5, 72), (8.5, .5, 72), (9, .25, 74), (9.25, .25, 76), (9.5, .5, 77), (10, .5, 81), (10.5, .25, 77), (10.75, .25, 76), (11, .5, 74), (11.5, .5, 72),
    (12, .5, 69), (12.5, .5, 72), (13, .5, 77), (13.5, .5, 76), (14, .5, 74), (14.5, .5, 72), (15, 1, 69),
    (16, .5, 76), (16.5, .5, 76), (17, .25, 74), (17.25, .25, 72), (17.5, .5, 74), (18, .5, 76), (18.5, .25, 79), (18.75, .25, 76), (19, .5, 74), (19.5, .5, 72),
    (20, .5, 69), (20.5, .25, 72), (20.75, .25, 76), (21, .5, 81), (21.5, .5, 79), (22, .5, 76), (22.5, .5, 74), (23, 1, 72),
    (24, .5, 74), (24.5, .5, 74), (25, .25, 76), (25.25, .25, 79), (25.5, .5, 83), (26, .5, 81), (26.5, .25, 79), (26.75, .25, 76), (27, .5, 74), (27.5, .5, 79),
    (28, .5, 81), (28.5, .5, 79), (29, .5, 76), (29.5, .5, 74), (30, .5, 71), (30.5, .5, 74), (31, 1, 79),
]

# Uplifting 8-bar hook (32 beats): F G Am C | F G Am C (bright, high)
WTF_HOOK_B = [
    (0, 1, 81), (1, .5, 84), (1.5, .5, 81), (2, 1, 77), (3, 1, 81),
    (4, 1, 83), (5, .5, 86), (5.5, .5, 83), (6, 1, 79), (7, 1, 83),
    (8, .5, 84), (8.5, .5, 84), (9, 1, 88), (10, .5, 86), (10.5, .5, 84), (11, 1, 81),
    (12, 1, 79), (13, .5, 84), (13.5, .5, 88), (14, 1, 86), (15, .5, 84), (15.5, .5, 79),
    (16, 1, 81), (17, .5, 84), (17.5, .5, 81), (18, 1, 77), (19, 1, 81),
    (20, 1, 83), (21, .5, 86), (21.5, .5, 83), (22, 1, 79), (23, 1, 86),
    (24, .5, 88), (24.5, .5, 88), (25, 1, 84), (26, .5, 81), (26.5, .5, 84), (27, 1, 88),
    (28, 1, 84), (29, 1, 79), (30, .5, 84), (30.5, .5, 88), (31, 1, 91),
]

# 16th arp outline (index into the 4 chord tones plus the octave above the first):
WTF_ARP = [0, 1, 2, 3, 2, 1, 2, 3, 0, 1, 2, 4, 3, 2, 1, 2]

# screech-bass step patterns: (step, semitone offset above bass root, screech amount)
SB_A = [(0, 0, 0.50), (2, 0, 0.25), (3, 0, 0.90), (6, 12, 0.60), (7, 0, 0.30), (8, 0, 0.45), (10, 0, 0.30),
        (11, 0, 0.95), (14, 12, 0.75), (15, 7, 0.55)]
SB_B = [(0, 0, 0.45), (2, 0, 0.20), (4, 12, 0.65), (6, 0, 0.30), (8, 0, 0.40), (10, 12, 0.60), (12, 0, 0.30),
        (14, 12, 0.70), (15, 7, 0.50)]
SB_C = [(0, 0, 0.55), (1, 0, 0.95), (2, 12, 0.45), (4, 0, 0.35), (6, 12, 0.85), (7, 0, 0.40), (8, 0, 0.50),
        (9, 0, 1.00), (10, 12, 0.45), (12, 0, 0.35), (14, 12, 0.90), (15, 7, 0.60)]


# ---------------------------------------------------------------- new voice

def screech_bass(midi, dur, drive=3.0, screech=0.6, bite=2300.0, seed=77):
    """Rough chip bass: pulse stack + sine sub + FM scream + band-passed snarl."""
    f = float(dsp.midi_to_hz(midi))
    n = int(dur * SR)
    t = np.arange(n) / SR
    sq = chip.pulse(f, n, duty=0.5) + 0.55 * chip.pulse(f, n, duty=0.125, phase=0.31)
    sub = np.sin(2 * np.pi * f * t)
    scream = np.sin(2 * np.pi * 4.0 * f * t + 2.6 * np.sin(2 * np.pi * 6.03 * f * t))
    nz = dsp.bp(dsp.noise(n, seed), bite, bite * 2.6, 2)
    env = dsp.adsr(n, a=0.002, d=0.07, s=0.78, r=min(0.03, dur * 0.3))
    snarl = (0.45 * sq + 0.80 * sub + 0.45 * (sq * scream) + 0.32 * nz * np.abs(sq)) * env
    y = np.tanh(drive * snarl) / np.tanh(drive)
    hi = dsp.bp(y, bite, bite * 3.0, 2) * (0.20 + 1.0 * screech)
    x = dsp.lp(y, 7000.0, 2) + 1.15 * hi
    x = dsp.hp(x, 28.0, 2)
    return dsp.normalize(dsp.fade_edges(x, 3.0), 0.92)


def sub_bass(midi, dur, drive=1.7):
    """Clean sub layer under the screech bass (sine + a little 2nd harmonic)."""
    f = float(dsp.midi_to_hz(midi))
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * f * t) + 0.25 * np.sin(4 * np.pi * f * t)
    env = dsp.adsr(n, a=0.006, d=0.10, s=0.85, r=min(0.05, dur * 0.3))
    y = np.tanh(drive * x * env) / np.tanh(drive)
    return dsp.normalize(dsp.fade_edges(y, 4.0), 0.95)


def _prog():
    return (["Am", "Am", "F", "G"]
            + ["Am", "Am", "F", "G", "Am", "Am", "F", "G"]
            + ["F", "G", "Am", "C", "F", "G", "Am", "C"]
            + ["Am", "F", "C", "G"]
            + ["Am", "Am", "F", "G"] * 3
            + ["F", "G", "Am", "C", "F", "G", "Am", "C"]
            + ["Am", "Am", "F", "Am"])


def build_wtf(spec=None):
    secs = [("intro", 4), ("drop1", 8), ("uplift", 8), ("down", 4), ("drop2", 12), ("uplift2", 8), ("outro", 4)]
    at, bars = secmap(secs)
    m = Mix(bars, BPM)
    spb, step = m.spb, m.step
    prog = _prog()
    assert len(prog) == bars, len(prog)
    HEART = chip.kick(duration=0.30, f_start=225.0, f_end=47.0, pitch_decay=0.034, amp_decay=0.125, drive=2.5, click=0.42)
    DUB = chip.kick(duration=0.22, f_start=165.0, f_end=52.0, pitch_decay=0.028, amp_decay=0.085, drive=1.9, click=0.22)
    SN = chip.snare(0.20, seed=9)
    SNB = dsp.clap(0.20, seed=23, tail=0.05)
    GHOST = chip.snare(0.13, seed=11)
    HAT, OHAT = chip.hat(), chip.hat(open_=True)
    CRASH = chip.crash(1.1, 0.28)
    TOM_H, TOM_M, TOM_L = chip.tom(128.0, 0.18), chip.tom(98.0, 0.20), chip.tom(74.0, 0.24)
    IMPACT = dsp.impact(1.8)
    RISER1 = dsp.riser(m.bar)
    RISER2 = dsp.riser(2 * m.bar)
    cache = {}
    bang = 44

    for bar in range(bars):
        sec, kbar, slen = at[bar]
        ch = prog[bar]
        c = WTF_CH[ch]
        tb = bar * m.bar
        tn = c["arp"] + [c["arp"][0] + 12]
        rb = c["root"] + 12
        drop = sec in ("drop1", "drop2")
        lift = sec in ("uplift", "uplift2")

        # ============================== outro: bang at bar 44, then ring out
        if bar == bang:
            c0 = WTF_CH["Am"]
            m.kick(tb, HEART, 0.98)
            m.midi(bar * 4, 0.5, 36, 127, 10)
            m.add("snare", tb, SN, 0.90)
            m.add("snare", tb, SNB, 0.55)
            m.add("fx", tb, CRASH, 0.65)
            m.add("fx", tb, IMPACT, 0.85)
            m.add("bass", tb, note(cache, ("endb",), lambda: screech_bass(45, 1.9, drive=3.4, screech=1.0)), 0.60)
            m.add("stab", tb, note(cache, ("endch",), lambda p=c0["pad"]: chip.chord_note([p[0], p[1], p[2], p[3], p[0] + 12], 2.6, duty=0.25)), 0.44)
            m.add("lead", tb, note(cache, ("endl",), lambda: chip.lead_note(81, 2.3, duty=0.25, octave_layer=0.5)), 0.54)
            m.add("bells", tb, note(cache, ("endbell",), lambda: chip.bell_note(93, 1.8, ratio=3.5, index=2.4, decay=0.5)), 0.34)
            continue
        if bar > bang:
            # ring out: soft heartbeat, bell echo of the hook, chord tail
            if kbar < 3:
                g = 0.52 - 0.10 * (kbar - 1)
                m.kick(tb, DUB, g)
                m.kick(tb + 2 * step, DUB, g * 0.6)
                m.kick(tb + 8 * step, DUB, g * 0.8)
                m.kick(tb + 10 * step, DUB, g * 0.45)
                y = note(cache, ("outch", ch), lambda c=c: chip.chord_note(c["pad"] + [c["pad"][0] + 12], m.bar, duty=0.25))
                m.add("pad", tb, y, 0.40 - 0.08 * (kbar - 1))
            for bt, nn in ((0, 81), (1.5, 84), (2.5, 81), (3, 79)):
                y = note(cache, ("outbell", nn), lambda q=nn: chip.bell_note(q + 12, 1.2, ratio=3.5, index=2.2, decay=0.45))
                m.add("bells", tb + bt * spb, y, (0.34 - 0.09 * (kbar - 1)) * (1.0 if kbar == 1 else 0.6))
            continue

        # ============================== drums: heartbeat
        if sec in ("intro", "down"):
            soft = (sec == "intro" and kbar < 2)
            g = 0.46 if sec == "intro" else 0.40
            if sec == "intro" and kbar >= 2:
                g = 0.64
            for s, v in ((0, 1.0), (2, 0.62), (8, 0.88), (10, 0.52)):
                m.kick(tb + s * step, DUB if soft else HEART, g * v)
            if not soft:
                m.midi(bar * 4, 0.25, 36, 100, 10)
                m.midi(bar * 4 + 2, 0.25, 36, 92, 10)
            # hats: 8ths, quiet
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.22 if s % 4 == 0 else 0.15, pan=0.22 if s % 4 == 0 else -0.22)
        else:
            big = sec in ("drop2", "uplift2")
            for s, v in ((0, 1.0), (2, 0.72), (8, 0.94), (10, 0.66)):
                m.kick(tb + s * step, HEART, v)
                m.midi(bar * 4 + s / 4, 0.25, 36, 122 if s in (0, 8) else 108, 10)
            if bar % 2 == 1:
                m.kick(tb + 14 * step, DUB, 0.70)
                m.midi(bar * 4 + 3.5, 0.2, 36, 104, 10)
            for s in (4, 12):
                m.add("snare", tb + s * step, SN, 0.92)
                m.add("snare", tb + s * step, SNB, 0.46)
                m.midi(bar * 4 + s / 4, 0.25, 38, 118, 10)
            for s in (7, 15):
                m.add("snare", tb + s * step, GHOST, 0.26 if not big else 0.32)
            for s in range(16):
                v = 0.42 if s % 4 == 0 else (0.30 if s % 2 == 0 else 0.18)
                m.add("hats", tb + s * step, HAT, v, pan=0.24 if s % 2 == 0 else -0.24)
            for s in ((6, 14) if not lift else (2, 10)):
                m.add("hats", tb + s * step, OHAT, 0.30, pan=-0.26)
            # tom fills at the end of 4-bar groups
            if kbar % 4 == 3:
                for i, (s, tom) in enumerate(((12, TOM_H), (13, TOM_M), (14, TOM_L), (15, TOM_L))):
                    m.add("snare", tb + s * step, tom, 0.54 + 0.10 * i, pan=0.3 if i < 2 else -0.3)
                    m.midi(bar * 4 + s / 4, 0.2, 41 + i, 108, 10)
                m.add("snare", tb + 15 * step, GHOST, 0.34)
        if sec == "intro" and kbar == 3:
            for i, s in enumerate(range(0, 16)):
                m.add("snare", tb + s * step, GHOST, 0.20 + 0.035 * i)
                m.midi(bar * 4 + s / 4, 0.15, 38, 84 + 3 * i, 10)
            m.add("fx", tb, RISER1, 0.42)
        if sec == "down" and kbar >= 2:
            rng = range(8, 16) if kbar == 2 else range(0, 16)
            for i, s in enumerate(rng):
                m.add("snare", tb + s * step, GHOST, 0.20 + 0.030 * i + (0.10 if kbar == 3 else 0.0))
                m.midi(bar * 4 + s / 4, 0.15, 38, 86 + 2 * i, 10)
            if kbar == 3:
                m.add("fx", tb, RISER1, 0.44)
        if kbar == 0 and drop or kbar == 0 and lift:
            m.add("fx", tb, CRASH, 0.50)
            m.midi(bar * 4, 0.5, 49, 106, 10)
        if kbar == 4 and (drop or lift):
            m.add("fx", tb, CRASH, 0.40)
            m.midi(bar * 4, 0.5, 49, 100, 10)
        if sec == "uplift" and kbar == 6:
            m.add("fx", tb, RISER1, 0.36)
        if sec == "uplift2" and kbar == 0:
            m.add("fx", tb, RISER2, 0.30)

        # ============================== screech bass
        if drop:
            pat = SB_C if sec == "drop2" else SB_A
            for s, off, sc in pat:
                nn = rb + off
                dl = step * (1.75 if s in (0, 8, 4) else 1.5)
                y = note(cache, ("sb", nn, round(dl, 3), sc), lambda q=nn, dd=dl, x=sc: screech_bass(q, dd, screech=x))
                m.add("bass", tb + s * step, y, 0.70)
                m.midi(bar * 4 + s / 4, 0.18, nn - 12, 108, 1)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.46)
            m.add("bass", tb + 8 * step, note(cache, ("sub", c["root"], 1.5), lambda q=c["root"]: sub_bass(q, 1.5 * spb)), 0.40)
        elif lift:
            for s, off, sc in SB_B:
                nn = rb + off
                dl = step * 1.7
                y = note(cache, ("sb", nn, round(dl, 3), sc), lambda q=nn, dd=dl, x=sc: screech_bass(q, dd, screech=x, drive=2.6))
                m.add("bass", tb + s * step, y, 0.66)
                m.midi(bar * 4 + s / 4, 0.18, nn - 12, 104, 1)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.46)
            m.add("bass", tb + 8 * step, note(cache, ("sub", c["root"], 1.5), lambda q=c["root"]: sub_bass(q, 1.5 * spb)), 0.38)
        elif sec == "intro":
            if kbar < 2:
                y = note(cache, ("introb", ch), lambda q=rb: chip.fm_bass_note(q, 1.9 * spb))
                m.add("bass", tb, y, 0.40)
            else:
                for s in (0, 8):
                    y = note(cache, ("sb", rb, step * 3.5, 0.15), lambda q=rb: screech_bass(q, step * 3.5, drive=2.2, screech=0.15))
                    m.add("bass", tb + s * step, y, 0.46)
        elif sec == "down":
            y = note(cache, ("downb", ch), lambda q=rb: chip.fm_bass_note(q, 1.9 * spb))
            m.add("bass", tb, y, 0.32)
            if kbar == 3:
                for s in (0, 4, 8, 12):
                    y = note(cache, ("sb", rb, step * 3.2, 0.4), lambda q=rb: screech_bass(q, step * 3.2, drive=2.4, screech=0.4))
                    m.add("bass", tb + s * step, y, 0.40)

        # ============================== arp (16ths)
        if sec != "outro":
            if sec == "intro":
                g = 0.22 + 0.04 * kbar
            elif sec == "down":
                g = 0.18 if kbar < 2 else 0.21
            elif lift:
                g = 0.36
            elif sec == "uplift2":
                g = 0.38
            else:
                g = 0.34
            for s, idx in enumerate(WTF_ARP):
                y = note(cache, ("arp", tn[idx]), lambda q=tn[idx]: chip.arp_note(q, step * 0.9, duty=0.125))
                v = 1.0 if s % 4 == 0 else (0.8 if s % 2 == 0 else 0.62)
                m.add("arp", tb + s * step, y, g * v, pan=0.32 if s % 2 == 0 else -0.32)
            if sec == "down":
                for bt, nn in ((0, tn[3] + 12), (1.5, tn[2] + 12), (2.5, tn[1] + 12)):
                    m.add("bells", tb + bt * spb, note(cache, ("bell", nn), lambda q=nn: chip.bell_note(q, 1.1, ratio=3.5, index=2.3, decay=0.42)), 0.34)

        # ============================== chords
        if lift:
            for s in (2, 6, 10, 14):
                y = note(cache, ("skank", ch), lambda c=c: chip.chord_note(c["pad"], 0.20, duty=0.25))
                m.add("stab", tb + s * step, y, 0.42, pan=0.28 if s in (2, 10) else -0.28)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 96, 2)
        elif drop:
            for s in (4, 12):
                y = note(cache, ("skank", ch), lambda c=c: chip.chord_note(c["pad"], 0.16, duty=0.125))
                m.add("stab", tb + s * step, y, 0.34, pan=0.22 if s == 4 else -0.22)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 92, 2)
        elif sec in ("intro", "down"):
            y = note(cache, ("pad", ch), lambda c=c: chip.chord_note(c["pad"], m.bar, duty=0.25))
            m.add("pad", tb, y, 0.24 if sec == "intro" else 0.26)

    # ============================== leads
    # drop1: rough hook A (bars 4-11)
    for b0, layer, g in ((4, False, 0.48),):
        for b, d, nn in WTF_HOOK_A:
            y = note(cache, ("la", nn, round(d * spb, 4)), lambda q=nn, dd=d: chip.lead_note(q, dd * spb, duty=0.25, octave_layer=0.35 if layer else 0.0))
            m.add("lead", (b0 * 4 + b) * spb, y, g)
            m.midi(b0 * 4 + b, d, nn, 104, 4)
    # drop2: hook A x3, bigger (bars 24-35)
    for b0, layer, g in ((24, False, 0.50), (28, True, 0.50), (32, True, 0.52)):
        for b, d, nn in WTF_HOOK_A:
            y = note(cache, ("la", nn, round(d * spb, 4)), lambda q=nn, dd=d: chip.lead_note(q, dd * spb, duty=0.25, octave_layer=0.45 if layer else 0.0))
            m.add("lead", (b0 * 4 + b) * spb, y, g)
            m.midi(b0 * 4 + b, d, nn, 106, 4)
            if b0 >= 32:
                y2 = note(cache, ("la", nn + 12, round(d * spb, 4)), lambda q=nn, dd=d: chip.lead_note(q, dd * spb, duty=0.125, vibrato=True))
                m.add("lead", (b0 * 4 + b) * spb, y2, 0.26)
    # uplift (bars 12-19) and uplift2 (bars 36-43): bright hook B + bells
    for b0, layer, bell, g in ((12, False, 0.0, 0.50), (36, True, 0.30, 0.54)):
        for b, d, nn in WTF_HOOK_B:
            y = note(cache, ("lb", nn, round(d * spb, 4)), lambda q=nn, dd=d: chip.lead_note(q, dd * spb, duty=0.25, octave_layer=0.5 if layer else 0.0))
            m.add("lead", (b0 * 4 + b) * spb, y, g)
            m.midi(b0 * 4 + b, d, nn, 108, 4)
            if layer:
                y2 = note(cache, ("lb", nn + 12, round(d * spb, 4)), lambda q=nn, dd=d: chip.lead_note(q, dd * spb, duty=0.125, vibrato=True))
                m.add("lead", (b0 * 4 + b) * spb, y2, 0.28)
            if bell:
                yb = note(cache, ("bell", nn + 12), lambda q=nn: chip.bell_note(q, 1.0, ratio=3.5, index=2.2, decay=0.4))
                m.add("bells", (b0 * 4 + b) * spb, yb, bell)
    # down (bars 20-23): the first half of hook B as soft bells, then quiet
    for b, d, nn in WTF_HOOK_B:
        if b >= 16:
            continue
        y = note(cache, ("bell", nn), lambda q=nn: chip.bell_note(q, 1.2, ratio=3.5, index=2.2, decay=0.45))
        m.add("bells", (20 * 4 + b) * spb, y, 0.22)
        m.midi(20 * 4 + b, d, nn, 92, 5)
    # intro: two bell notes as a teaser (bars 2-3)
    for b0, notes_ in ((2, [(0, 81), (1.5, 84), (2.5, 81), (3, 79)]), (3, [(0, 76), (1.5, 79), (2.5, 74), (3, 71)])):
        for bt, nn in notes_:
            y = note(cache, ("bell", nn), lambda q=nn: chip.bell_note(q + 12, 1.0, ratio=3.5, index=2.2, decay=0.42))
            m.add("bells", (b0 * 4 + bt) * spb, y, 0.30)
            m.midi(b0 * 4 + bt, 0.5, nn, 88, 5)
    return m


SPECS = {
    "wtf": dict(stem="CTRL-V_WTF_MACHINE", title="WTF_MACHINE", fn=build_wtf,
                gains=dict(kick=0.92, snare=1.9, hats=2.0, bass=1.42, arp=1.9, stab=1.3, pad=1.1, lead=1.0, bells=1.0, fx=0.95),
                duck=dict(bass=0.20, arp=0.12, pad=0.12, stab=0.12, lead=0.06, bells=0.08),
                send=dict(snare=0.10, arp=0.10, stab=0.10, pad=0.22, lead=0.18, bells=0.28, fx=0.12),
                rms_db=-14.5, fade_out_s=2.2, tp_db=-0.85),
}


def build_all(out_dir="songs", only=None, verbose=True):
    results = []
    for name, spec in SPECS.items():
        if only and name != only:
            continue
        m = spec["fn"](spec)
        mix, stems, stats = finish(m, spec["gains"], spec["duck"], spec["send"],
                                   rms_db=spec.get("rms_db", -13.6), ceiling_db=spec.get("ceiling_db", -1.5),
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
