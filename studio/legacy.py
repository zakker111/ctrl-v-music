"""CTRL-V GAME TRIBUTE: three original instrumentals inspired by classic
Nintendo-era game music and MS-DOS game music, instrumental, no vocals.

  1. STARFALL QUEST   F major, 136 BPM, 60 bars (1:46)  16-bit adventure theme
  2. FLOPPY KNIGHT    B minor, 150 BPM, 60 bars (1:36)  DOS AdLib FM action
  3. PIXEL TEMPLE     E major, 168 BPM, 60 bars (1:26)  8-bit pulse + DOS FM

All melodies are original. They only take the feel of the classic eras: pulse
leads and arps, FM bells and brass, OPL drums, fanfare-like hooks, a soft
"map / inner temple" middle part and a big ending bang. Voices come from the
existing chip toolkit (`chip`) and DOS FM toolkit (`dos_fm`). Form for all
three: intro 4 | A1 8 | A2 8 | hook 8 | B 8 | hook2 8 | break 4 | final 8 |
outro 4 (bang at bar 56).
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
BASS_A = [(0, 0, 1.0), (2, 0, 0.72), (3, 12, 0.86), (4, 0, 1.0), (6, 7, 0.82), (7, 12, 0.86),
          (8, 0, 1.0), (10, 0, 0.72), (11, 12, 0.86), (12, 0, 0.94), (14, 7, 0.82), (15, 12, 0.86)]
BASS_B = [(0, 0, 1.0), (1, 12, 0.78), (2, 0, 0.70), (4, 0, 1.0), (6, 12, 0.86), (7, 0, 0.68),
          (8, 0, 1.0), (10, 7, 0.82), (11, 12, 0.86), (12, 0, 0.94), (13, 0, 0.64), (14, 12, 0.86),
          (15, 7, 0.82)]
BASS_C = [(0, 0, 1.0), (2, 12, 0.86), (4, 0, 1.0), (5, 0, 0.66), (6, 7, 0.82), (7, 12, 0.86),
          (8, 0, 1.0), (10, 12, 0.86), (11, 0, 0.68), (12, 0, 0.94), (14, 12, 0.86), (15, 0, 0.70)]
BASS_D = [(0, 0, 1.0), (1, 0, 0.64), (2, 12, 0.86), (3, 0, 0.62), (4, 0, 1.0), (6, 7, 0.82),
          (7, 12, 0.86), (8, 0, 1.0), (9, 0, 0.62), (10, 12, 0.86), (11, 0, 0.62), (12, 7, 0.84),
          (13, 12, 0.86), (14, 0, 0.70), (15, 7, 0.82)]


# ---------------------------------------------------------------- lead helpers

def _play_chip_lead(m, cache, notes, b0, spb, gain, duty=0.25, layer=0.0, bell=0.0,
                    octave=False, tag="ld"):
    for b, d, nn in notes:
        y = note(cache, (tag, nn, round(d * spb, 4), layer, octave),
                 lambda q=nn, dd=d, ly=layer, du=duty: chip.lead_note(q, dd * spb, duty=du, octave_layer=ly))
        m.add("lead", (b0 * 4 + b) * spb, y, gain)
        m.midi(b0 * 4 + b, d, nn, 106, 4)
        if octave:
            y2 = note(cache, (tag + "o", nn + 12, round(d * spb, 4)),
                      lambda q=nn, dd=d: chip.lead_note(q + 12, dd * spb, duty=0.125))
            m.add("lead", (b0 * 4 + b) * spb, y2, gain * 0.42)
        if bell:
            yb = note(cache, ("bl", nn + 12), lambda q=nn: chip.bell_note(q + 12, 1.0, ratio=3.5, index=2.2, decay=0.4))
            m.add("bells", (b0 * 4 + b) * spb, yb, bell)


def _play_fm_lead(m, cache, notes, b0, spb, gain, octave_layer=0.0, bell=0.0, chip_double=0.0):
    for b, d, nn in notes:
        y = note(cache, ("fl", nn, round(d * spb, 4), octave_layer),
                 lambda q=nn, dd=d, ol=octave_layer: dos_fm.lead(q, dd * spb, vibrato=True, octave_layer=ol))
        m.add("lead", (b0 * 4 + b) * spb, y, gain)
        m.midi(b0 * 4 + b, d, nn, 106, 4)
        if chip_double:
            y2 = note(cache, ("cd", nn + 12, round(d * spb, 4)),
                      lambda q=nn, dd=d: chip.lead_note(q + 12, dd * spb, duty=0.125))
            m.add("lead", (b0 * 4 + b) * spb, y2, chip_double)
        if bell:
            yb = note(cache, ("bl", nn + 12), lambda q=nn: chip.bell_note(q + 12, 1.0, ratio=3.5, index=2.2, decay=0.4))
            m.add("bells", (b0 * 4 + b) * spb, yb, bell)


def _arp_16(m, cache, c, bar, spb, step, gain, double=0.0, duty=0.125, tag="arp"):
    tb = bar * spb * 4
    tn = c["arp"] + [c["arp"][0] + 12]
    for s, idx in enumerate(ARP):
        y = note(cache, (tag, tn[idx]), lambda q=tn[idx], du=duty: chip.arp_note(q, step * 0.9, duty=du))
        v = 1.0 if s % 4 == 0 else (0.8 if s % 2 == 0 else 0.62)
        m.add("arp", tb + s * step, y, gain * v, pan=0.32 if s % 2 == 0 else -0.32)
        if double:
            yh = note(cache, (tag, tn[idx] + 12), lambda q=tn[idx], du=duty: chip.arp_note(q + 12, step * 0.9, duty=du))
            m.add("arp", tb + s * step, yh, double * v, pan=-0.32 if s % 2 == 0 else 0.32)


def _epiano_8(m, cache, c, bar, spb, step, gain, tag="ep"):
    tb = bar * spb * 4
    tn = c["arp"] + [c["arp"][0] + 12]
    for s in range(0, 16, 2):
        idx = ARP[s]
        y = note(cache, (tag, tn[idx], round(step * 1.7, 4)), lambda q=tn[idx]: dos_fm.epiano(q, step * 1.7))
        m.add("stab", tb + s * step, y, gain * (1.0 if s % 4 == 0 else 0.78), pan=0.20 if s % 4 == 0 else -0.20)


# ================================================================ 1. STARFALL QUEST
# F major, 136 BPM, 60 bars = 105.88 s (1:46). 16-bit adventure theme.

STAR_BPM = 136

STAR_CH = {
    "F":  dict(root=29, pad=[53, 57, 60, 65], arp=[65, 69, 72, 77]),   # F3 A3 C4 F4
    "Am": dict(root=33, pad=[57, 60, 64, 69], arp=[69, 72, 76, 81]),   # A3 C4 E4 A4
    "Bb": dict(root=34, pad=[53, 58, 62, 65], arp=[65, 70, 74, 77]),   # F3 Bb3 D4 F4
    "C":  dict(root=36, pad=[52, 55, 60, 64], arp=[64, 67, 72, 76]),   # E3 G3 C4 E4
    "Dm": dict(root=26, pad=[53, 57, 62, 65], arp=[62, 65, 69, 74]),   # F3 A3 D4 F4
}

# theme A: 8 bars over F - Am - Bb - C (twice)
STAR_A = [
    (0, .75, 72), (.75, .25, 69), (1, .5, 72), (1.5, .5, 77), (2, .5, 76), (2.5, .5, 74), (3, 1, 72),
    (4, .75, 69), (4.75, .25, 72), (5, .5, 76), (5.5, .5, 72), (6, .75, 69), (6.75, .25, 72), (7, 1, 76),
    (8, .75, 74), (8.75, .25, 72), (9, .5, 70), (9.5, .5, 74), (10, 1, 77), (11, .5, 74), (11.5, .5, 72),
    (12, .75, 72), (12.75, .25, 67), (13, .5, 72), (13.5, .5, 76), (14, 1.5, 79), (15.5, .5, 76),
    (16, .75, 72), (16.75, .25, 69), (17, .5, 72), (17.5, .5, 77), (18, .5, 76), (18.5, .5, 74), (19, 1, 72),
    (20, .75, 69), (20.75, .25, 72), (21, .5, 76), (21.5, .5, 72), (22, .75, 69), (22.75, .25, 72), (23, 1, 76),
    (24, .5, 74), (24.5, .5, 77), (25, .5, 74), (25.5, .5, 70), (26, .5, 72), (26.5, .5, 74), (27, 1, 77),
    (28, .75, 76), (28.75, .25, 74), (29, .5, 72), (29.5, .5, 76), (30, 1.5, 79), (31.5, .5, 76),
]

# soaring 8-bar hook over F - Am - Bb - C
STAR_H = [
    (0, 1, 77), (1, .5, 81), (1.5, .5, 79), (2, 1, 77), (3, .5, 74), (3.5, .5, 72),
    (4, 1, 76), (5, .5, 72), (5.5, .5, 76), (6, 1, 81), (7, .5, 79), (7.5, .5, 76),
    (8, 1, 74), (9, .5, 77), (9.5, .5, 74), (10, 1, 72), (11, .5, 70), (11.5, .5, 74),
    (12, 1, 76), (13, .5, 79), (13.5, .5, 84), (14, 1.5, 79), (15.5, .5, 76),
    (16, 1, 77), (17, .5, 81), (17.5, .5, 84), (18, 1, 81), (19, .5, 77), (19.5, .5, 74),
    (20, 1, 76), (21, .5, 72), (21.5, .5, 76), (22, 1, 81), (23, .5, 84), (23.5, .5, 81),
    (24, 1, 82), (25, .5, 79), (25.5, .5, 77), (26, 1, 74), (27, .5, 77), (27.5, .5, 79),
    (28, 1, 76), (29, .5, 79), (29.5, .5, 84), (30, 1, 79), (31, 1, 76),
]

# B part: 8 bars over Dm - Bb - C - F - Dm - Bb - C - C
STAR_B = [
    (0, 1, 74), (1, .5, 77), (1.5, .5, 74), (2, 1, 69), (3, .5, 72), (3.5, .5, 74),
    (4, 1, 70), (5, .5, 74), (5.5, .5, 70), (6, 1, 77), (7, .5, 74), (7.5, .5, 72),
    (8, 1, 72), (9, .5, 76), (9.5, .5, 72), (10, 1, 79), (11, .5, 76), (11.5, .5, 72),
    (12, 1.5, 69), (13.5, .5, 72), (14, 1, 77), (15, .5, 74), (15.5, .5, 72),
    (16, 1, 74), (17, .5, 77), (17.5, .5, 74), (18, 1, 69), (19, .5, 72), (19.5, .5, 74),
    (20, 1, 70), (21, .5, 74), (21.5, .5, 70), (22, 1, 77), (23, .5, 79), (23.5, .5, 77),
    (24, 1, 76), (25, .5, 72), (25.5, .5, 76), (26, 1, 79), (27, .5, 81), (27.5, .5, 79),
    (28, 1, 76), (29, 1, 79), (30, 1, 84), (31, 1, 79),
]


def _prog_star():
    cyc = ["F", "Am", "Bb", "C"]
    out = []
    for name, nbar in SECS:
        if name == "B":
            out += ["Dm", "Bb", "C", "F", "Dm", "Bb", "C", "C"]
        elif name == "break":
            out += ["Bb", "C", "Dm", "C"]
        elif name == "outro":
            out += ["F", "C", "F", "F"]
        else:
            out += [cyc[i % 4] for i in range(nbar)]
    return out


def build_star(spec=None):
    at, bars = secmap(SECS)
    assert bars == BARS, bars
    m = Mix(bars, STAR_BPM)
    spb, step = m.spb, m.step
    prog = _prog_star()
    assert len(prog) == bars, len(prog)
    chords = STAR_CH
    cache = {}
    KICK = chip.kick(duration=0.27, f_start=210.0, f_end=48.0, pitch_decay=0.030, amp_decay=0.11, drive=2.2, click=0.36)
    SN = chip.snare(0.19, seed=31)
    CLAP = dsp.clap(0.20, seed=47, tail=0.05)
    GHOST = chip.snare(0.11, seed=33)
    HAT, OHAT = chip.hat(), chip.hat(open_=True)
    CRASH = chip.crash(1.1, 0.28)
    TOM_H, TOM_M, TOM_L = chip.tom(140.0, 0.16), chip.tom(104.0, 0.18), chip.tom(80.0, 0.22)
    RISER = dsp.riser(m.bar)
    IMPACT = dsp.impact(1.6)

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
            c0 = chords["F"]
            m.kick(tb, KICK, 1.0)
            m.midi(bar * 4, 0.5, 36, 127, 10)
            m.add("snare", tb, SN, 0.95)
            m.add("snare", tb, CLAP, 0.62)
            m.add("fx", tb, CRASH, 0.74)
            m.add("fx", tb, IMPACT, 0.9)
            m.add("bass", tb, note(cache, ("endb",), lambda: chip.fm_bass_note(41, 1.5)), 0.68)
            m.add("stab", tb, note(cache, ("endbr",), lambda c0=c0: dos_fm.brass(c0["pad"] + [c0["pad"][0] + 12], 0.9, index=1.8)), 0.46)
            m.add("lead", tb, note(cache, ("endl",), lambda: chip.lead_note(77, 1.7, duty=0.25, octave_layer=0.5)), 0.54)
            m.add("bells", tb, note(cache, ("endbell",), lambda: chip.bell_note(89, 1.4, ratio=3.5, index=2.2, decay=0.42)), 0.34)
            continue
        if bar > BANG:
            if kbar == 1:
                m.kick(tb, KICK, 0.55)
                y = note(cache, ("outch", ch), lambda c=c: chip.chord_note(c["pad"], m.bar, duty=0.25))
                m.add("pad", tb, y, 0.38)
                m.add("bass", tb, note(cache, ("outb", c["root"]), lambda q=c["root"]: sub_bass(q, 2.5 * spb)), 0.46)
                m.add("bells", tb, note(cache, ("outbell",), lambda: chip.bell_note(77, 1.6, ratio=3.5, index=2.2, decay=0.45)), 0.30)
            continue

        # ---- drums
        if energy or sec == "A1":
            gk = 0.84 if sec in ("A1", "A2") else (0.98 if big else 0.92)
            for s in (0, 4, 8, 12):
                m.kick(tb + s * step, KICK, gk)
                m.midi(bar * 4 + s / 4, 0.24, 36, 118 if big else 110, 10)
            if bar % 2 == 1 or hard:
                m.kick(tb + 14 * step, KICK, 0.62 if not hard else 0.72)
                m.midi(bar * 4 + 3.5, 0.2, 36, 104, 10)
            for s in (4, 12):
                m.add("snare", tb + s * step, SN, 0.88 if big else 0.80)
                m.midi(bar * 4 + s / 4, 0.25, 38, 114, 10)
                if big:
                    m.add("snare", tb + s * step, CLAP, 0.52 if hard else 0.44)
            for s in (7, 15):
                m.add("snare", tb + s * step, GHOST, 0.28 if big else 0.22)
            for s in range(16):
                if not big and not sec == "A2" and s % 2 == 1:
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
                m.add("fx", tb, RISER, 0.46)
        elif sec == "intro":
            for s in (0, 4, 8, 12):
                m.kick(tb + s * step, KICK, 0.72 if kbar < 2 else 0.86)
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.24 if s % 4 == 0 else 0.14, pan=0.2 if s % 4 == 0 else -0.2)
            if kbar == 3:
                for i, s in enumerate(range(16)):
                    m.add("snare", tb + s * step, GHOST, 0.16 + 0.03 * i)
                    m.midi(bar * 4 + s / 4, 0.15, 38, 84 + 3 * i, 10)
                m.add("fx", tb, RISER, 0.40)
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
                m.add("fx", tb, RISER, 0.36)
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
                m.add("fx", tb, RISER, 0.46)

        # ---- bass
        if energy or sec == "A1":
            pat = BASS_A if sec in ("A1", "A2", "final") else BASS_B
            for s, off, g in pat:
                nn = rb + off
                dl = step * 1.7
                y = note(cache, ("fb", nn, round(dl, 3)), lambda q=nn, dd=dl: chip.fm_bass_note(q, dd))
                m.add("bass", tb + s * step, y, 0.72 * g)
                m.midi(bar * 4 + s / 4, 0.18, nn - 12, 108, 1)
                if hard:
                    yh = note(cache, ("fbh", nn + 12, round(dl, 3)), lambda q=nn, dd=dl: chip.fm_bass_note(q + 12, dd))
                    m.add("bass", tb + s * step, yh, 0.28 * g, pan=0.10 if off else -0.10)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.64)
            m.add("bass", tb + 8 * step, note(cache, ("sub", c["root"], 1.5), lambda q=c["root"]: sub_bass(q, 1.5 * spb)), 0.56)
        elif sec == "intro":
            if kbar < 2:
                m.add("bass", tb, note(cache, ("introb", rb), lambda q=rb: chip.fm_bass_note(q, 1.9 * spb)), 0.46)
            else:
                for s in (0, 8):
                    m.add("bass", tb + s * step, note(cache, ("fb", rb, round(step * 3.5, 3)), lambda q=rb: chip.fm_bass_note(q, step * 3.5)), 0.48)
        elif sec in ("B", "break"):
            for s, off, g in BASS_C:
                nn = rb + off
                y = note(cache, ("fb", nn, round(step * 1.5, 3)), lambda q=nn: chip.fm_bass_note(q, step * 1.5))
                m.add("bass", tb + s * step, y, (0.48 if sec == "B" else 0.44) * g)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.46)

        # ---- arp + epiano + chords
        if energy or sec == "A1":
            g = 0.22 if sec == "A1" else (0.28 if sec == "A2" else (0.36 if hard else 0.32))
            _arp_16(m, cache, c, bar, spb, step, g, double=0.58 * g if hard else 0.0)
        elif sec in ("intro", "B", "break"):
            _arp_16(m, cache, c, bar, spb, step, 0.20 if sec == "intro" else 0.18)
            _epiano_8(m, cache, c, bar, spb, step, 0.22 if sec != "break" else 0.24)
            y = note(cache, ("pad", ch), lambda c=c: chip.chord_note(c["pad"], m.bar, duty=0.25))
            m.add("pad", tb, y, 0.26 if sec != "intro" else 0.24)
        if sec == "B":
            yb = note(cache, ("bpad", ch), lambda c=c: dos_fm.brass(c["pad"], m.bar * 0.9, index=1.1))
            m.add("pad", tb, yb, 0.24)
        if energy and sec != "A1":
            y = note(cache, ("pad", ch), lambda c=c: chip.chord_note(c["pad"], m.bar, duty=0.25))
            m.add("pad", tb, y, 0.16)
        if sec in ("A2", "A1"):
            for s in (4, 12):
                y = note(cache, ("brs", ch, 0.2), lambda c=c: dos_fm.brass(c["pad"], 0.2, index=1.3))
                m.add("stab", tb + s * step, y, 0.24, pan=0.22 if s == 4 else -0.22)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 92, 2)
        if big:
            for s in (2, 6, 10, 14):
                y = note(cache, ("brs", ch, 0.22), lambda c=c: dos_fm.brass(c["pad"] + [c["pad"][0] + 12], 0.22, index=1.6))
                m.add("stab", tb + s * step, y, 0.44 if hard else 0.36, pan=0.26 if s in (2, 10) else -0.26)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 96, 2)
            if hard:
                for s in (0, 4, 8, 12):
                    y = note(cache, ("brs", ch, 0.30), lambda c=c: dos_fm.brass(c["pad"], 0.30, index=1.4))
                    m.add("stab", tb + s * step, y, 0.30, pan=0.16 if s % 8 == 0 else -0.16)

    # ---- themes
    _play_chip_lead(m, cache, STAR_A, 4, spb, 0.48, duty=0.25)                     # A1
    _play_chip_lead(m, cache, STAR_A, 12, spb, 0.50, duty=0.25, layer=0.30, bell=0.12)  # A2
    _play_chip_lead(m, cache, STAR_H, 20, spb, 0.52, duty=0.25, bell=0.28)         # hook
    _play_chip_lead(m, cache, STAR_B, 28, spb, 0.46, duty=0.125)                   # B
    _play_chip_lead(m, cache, STAR_H, 36, spb, 0.53, duty=0.25, layer=0.34, bell=0.30)  # hook2
    _play_chip_lead(m, cache, STAR_H, 48, spb, 0.56, duty=0.25, layer=0.46, bell=0.34, octave=True)  # final
    for b, d, nn in STAR_H:
        if b >= 16:
            continue
        y = note(cache, ("blsoft", nn), lambda q=nn: chip.bell_note(q, 1.1, ratio=3.5, index=2.2, decay=0.42))
        m.add("bells", (44 * 4 + b) * spb, y, 0.22)
        m.midi(44 * 4 + b, d, nn, 92, 5)
    for b, d, nn in STAR_H:
        if b >= 8:
            continue
        y = note(cache, ("bltease", nn), lambda q=nn: chip.bell_note(q + 12, 1.0, ratio=3.5, index=2.2, decay=0.42))
        m.add("bells", (2 * 4 + b) * spb, y, 0.26)
        m.midi(2 * 4 + b, d, nn, 88, 5)
    return m


# ================================================================ 2. FLOPPY KNIGHT
# B minor, 150 BPM, 60 bars = 96.0 s (1:36). DOS AdLib FM action.

FLOP_BPM = 150

FLOP_CH = {
    "Bm": dict(root=35, pad=[59, 62, 66, 71], arp=[66, 71, 74, 78]),   # B3 D4 F#4 B4
    "G":  dict(root=31, pad=[55, 59, 62, 67], arp=[67, 71, 74, 79]),   # G3 B3 D4 G4
    "Em": dict(root=28, pad=[52, 55, 59, 64], arp=[64, 67, 71, 76]),   # E3 G3 B3 E4
    "F#": dict(root=30, pad=[54, 58, 61, 66], arp=[66, 70, 73, 78]),   # F#3 A#3 C#4 F#4
}

FLOP_A = [
    (0, .75, 78), (.75, .25, 74), (1, .5, 78), (1.5, .5, 83), (2, .5, 81), (2.5, .5, 78), (3, 1, 74),
    (4, .75, 71), (4.75, .25, 74), (5, .5, 79), (5.5, .5, 74), (6, .75, 71), (6.75, .25, 74), (7, 1, 79),
    (8, .75, 76), (8.75, .25, 79), (9, .5, 76), (9.5, .5, 71), (10, 1, 76), (11, .5, 74), (11.5, .5, 71),
    (12, .75, 70), (12.75, .25, 73), (13, .5, 78), (13.5, .5, 73), (14, 1.5, 73), (15.5, .5, 70),
    (16, .75, 78), (16.75, .25, 74), (17, .5, 78), (17.5, .5, 83), (18, .5, 81), (18.5, .5, 78), (19, 1, 74),
    (20, .75, 71), (20.75, .25, 74), (21, .5, 79), (21.5, .5, 74), (22, .75, 71), (22.75, .25, 74), (23, 1, 79),
    (24, .75, 76), (24.75, .25, 79), (25, .5, 76), (25.5, .5, 83), (26, .5, 81), (26.5, .5, 79), (27, 1, 76),
    (28, .75, 78), (28.75, .25, 73), (29, .5, 70), (29.5, .5, 73), (30, 1.5, 78), (31.5, .5, 73),
]

FLOP_H = [
    (0, 1, 83), (1, .5, 81), (1.5, .5, 78), (2, 1, 83), (3, .5, 86), (3.5, .5, 83),
    (4, 1, 79), (5, .5, 83), (5.5, .5, 79), (6, 1, 74), (7, .5, 78), (7.5, .5, 79),
    (8, 1, 76), (9, .5, 79), (9.5, .5, 83), (10, 1, 79), (11, .5, 76), (11.5, .5, 79),
    (12, 1, 78), (13, .5, 73), (13.5, .5, 78), (14, 1.5, 82), (15.5, .5, 81),
    (16, 1, 83), (17, .5, 81), (17.5, .5, 78), (18, 1, 83), (19, .5, 86), (19.5, .5, 83),
    (20, 1, 79), (21, .5, 83), (21.5, .5, 79), (22, 1, 74), (23, .5, 78), (23.5, .5, 79),
    (24, 1, 76), (25, .5, 79), (25.5, .5, 83), (26, 1, 86), (27, .5, 83), (27.5, .5, 79),
    (28, 1, 78), (29, .5, 82), (29.5, .5, 81), (30, 1, 78), (31, 1, 73),
]

FLOP_B = [
    (0, 1, 71), (1, .5, 74), (1.5, .5, 79), (2, 1, 74), (3, .5, 71), (3.5, .5, 74),
    (4, 1, 76), (5, .5, 71), (5.5, .5, 76), (6, 1, 79), (7, .5, 76), (7.5, .5, 71),
    (8, 1, 73), (9, .5, 70), (9.5, .25, 73), (10, 1, 78), (11, .5, 73), (11.5, .5, 70),
    (12, 1, 71), (13, .5, 74), (13.5, .5, 78), (14, 1, 74), (15, 1, 71),
    (16, 1, 71), (17, .5, 74), (17.5, .5, 79), (18, 1, 74), (19, .5, 71), (19.5, .5, 74),
    (20, 1, 76), (21, .5, 71), (21.5, .5, 76), (22, 1, 79), (23, .5, 83), (23.5, .5, 79),
    (24, 1, 78), (25, .5, 73), (25.5, .5, 70), (26, 1, 73), (27, .5, 74), (27.5, .5, 73),
    (28, 1, 70), (29, 1, 73), (30, 1, 78), (31, 1, 82),
]


def _prog_floppy():
    cyc = ["Bm", "G", "Em", "F#"]
    out = []
    for name, nbar in SECS:
        if name == "B":
            out += ["G", "Em", "F#", "Bm", "G", "Em", "F#", "F#"]
        elif name == "break":
            out += ["Em", "F#", "G", "F#"]
        elif name == "outro":
            out += ["Bm", "F#", "Bm", "Bm"]
        else:
            out += [cyc[i % 4] for i in range(nbar)]
    return out


def build_floppy(spec=None):
    at, bars = secmap(SECS)
    assert bars == BARS, bars
    m = Mix(bars, FLOP_BPM)
    spb, step = m.spb, m.step
    prog = _prog_floppy()
    assert len(prog) == bars, len(prog)
    chords = FLOP_CH
    cache = {}
    KICK = dos_fm.opl_kick(dur=0.27, f_start=195.0, f_end=49.0, pitch_decay=0.030, amp_decay=0.11, drive=2.0, click=0.42)
    SN = dos_fm.opl_snare(0.20, seed=23)
    GHOST = chip.snare(0.10, seed=27)
    HAT, OHAT = dos_fm.opl_hat(), dos_fm.opl_hat(open_=True)
    CRASH = dos_fm.opl_crash(1.1, 0.27)
    TOM_H, TOM_M, TOM_L = dos_fm.opl_tom(140.0, 0.16), dos_fm.opl_tom(105.0, 0.18), dos_fm.opl_tom(80.0, 0.22)
    BOOM = dos_fm.opl_boom(2.4)
    RISER = dsp.riser(m.bar)
    IMPACT = dsp.impact(1.6)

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
            c0 = chords["Bm"]
            m.kick(tb, KICK, 1.0)
            m.midi(bar * 4, 0.5, 36, 127, 10)
            m.add("snare", tb, SN, 0.95)
            m.add("fx", tb, CRASH, 0.74)
            m.add("fx", tb, BOOM, 0.90)
            m.add("fx", tb, IMPACT, 0.8)
            m.add("bass", tb, note(cache, ("endb",), lambda: dos_fm.slap_bass(47, 1.4, drive=3.2)), 0.66)
            m.add("bass", tb, note(cache, ("endsub",), lambda: sub_bass(35, 1.6)), 0.50)
            m.add("stab", tb, note(cache, ("endbr",), lambda c0=c0: dos_fm.brass(c0["pad"] + [c0["pad"][0] + 12], 0.9, index=1.8)), 0.48)
            m.add("lead", tb, note(cache, ("endl",), lambda: dos_fm.lead(83, 1.7, vibrato=True, octave_layer=0.5)), 0.54)
            m.add("bells", tb, note(cache, ("endbell",), lambda: chip.bell_note(95, 1.4, ratio=3.5, index=2.2, decay=0.42)), 0.34)
            continue
        if bar > BANG:
            if kbar == 1:
                m.kick(tb, KICK, 0.55)
                y = note(cache, ("outbr", ch), lambda c=c: dos_fm.brass(c["pad"], m.bar * 0.9, index=1.1))
                m.add("pad", tb, y, 0.38)
                m.add("bass", tb, note(cache, ("outb", c["root"]), lambda q=c["root"]: sub_bass(q, 2.5 * spb)), 0.46)
                m.add("bells", tb, note(cache, ("outbell",), lambda: chip.bell_note(83, 1.6, ratio=3.5, index=2.2, decay=0.45)), 0.30)
            continue

        # ---- OPL drums
        if energy or sec == "A1":
            gk = 0.86 if sec == "A1" else (1.0 if big else 0.94)
            for s in (0, 4, 8, 12):
                m.kick(tb + s * step, KICK, gk)
                m.midi(bar * 4 + s / 4, 0.24, 36, 118 if big else 110, 10)
            if bar % 2 == 1 or hard:
                m.kick(tb + 14 * step, KICK, 0.64 if not hard else 0.72)
                m.midi(bar * 4 + 3.5, 0.2, 36, 104, 10)
            if hard:
                m.kick(tb + 6 * step, KICK, 0.58)
                m.midi(bar * 4 + 1.5, 0.2, 36, 98, 10)
            for s in (4, 12):
                m.add("snare", tb + s * step, SN, 0.92 if big else 0.86)
                m.midi(bar * 4 + s / 4, 0.25, 38, 114, 10)
            for s in (7, 15):
                m.add("snare", tb + s * step, GHOST, 0.28 if big else 0.22)
            for s in range(16):
                if not big and sec == "A1" and s % 2 == 1:
                    continue
                v = 0.38 if s % 4 == 0 else (0.26 if s % 2 == 0 else 0.14)
                m.add("hats", tb + s * step, HAT, v, pan=0.26 if s % 2 == 0 else -0.26)
            if big or sec == "A2":
                for s in (2, 6, 10, 14):
                    m.add("hats", tb + s * step, OHAT, 0.24 if not hard else 0.27, pan=-0.22 if s % 4 == 2 else 0.22)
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
                m.add("fx", tb, RISER, 0.46)
        elif sec == "intro":
            for s in (0, 8):
                m.kick(tb + s * step, KICK, 0.76 if kbar < 2 else 0.88)
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.24 if s % 4 == 0 else 0.14, pan=0.2 if s % 4 == 0 else -0.2)
            if kbar == 3:
                for i, s in enumerate(range(16)):
                    m.add("snare", tb + s * step, GHOST, 0.16 + 0.03 * i)
                    m.midi(bar * 4 + s / 4, 0.15, 38, 84 + 3 * i, 10)
                m.add("fx", tb, RISER, 0.40)
        elif sec == "B":
            m.kick(tb, KICK, 0.82)
            m.kick(tb + 8 * step, KICK, 0.76)
            m.add("snare", tb + 8 * step, SN, 0.82)
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.24 if s % 4 == 0 else 0.14, pan=0.2 if s % 4 == 0 else -0.2)
            if kbar == 7:
                for i, s in enumerate(range(8, 16)):
                    m.add("snare", tb + s * step, GHOST, 0.18 + 0.03 * i)
                m.add("fx", tb, RISER, 0.36)
        elif sec == "break":
            m.kick(tb, KICK, 0.86)
            m.kick(tb + 8 * step, KICK, 0.78)
            for s in (4, 12):
                m.add("snare", tb + s * step, SN, 0.84)
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.22 if s % 4 == 0 else 0.14)
            if kbar >= 2:
                rng = range(8, 16) if kbar == 2 else range(16)
                for i, s in enumerate(rng):
                    m.add("snare", tb + s * step, GHOST, 0.18 + 0.03 * i + (0.08 if kbar == 3 else 0.0))
            if kbar == 3:
                m.add("fx", tb, RISER, 0.46)

        # ---- slap bass
        if energy or sec == "A1":
            pat = BASS_A if sec in ("A1", "A2", "final") else BASS_B
            for s, off, g in pat:
                nn = rb + off
                dl = step * 1.7
                y = note(cache, ("sb", nn, round(dl, 3)), lambda q=nn, dd=dl: dos_fm.slap_bass(q, dd, drive=2.0))
                m.add("bass", tb + s * step, y, 0.72 * g)
                m.midi(bar * 4 + s / 4, 0.18, nn - 12, 108, 1)
                if hard:
                    yh = note(cache, ("sbh", nn + 12, round(dl, 3)), lambda q=nn, dd=dl: dos_fm.slap_bass(q + 12, dd, drive=1.7))
                    m.add("bass", tb + s * step, yh, 0.28 * g, pan=0.10 if off else -0.10)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.64)
            m.add("bass", tb + 8 * step, note(cache, ("sub", c["root"], 1.5), lambda q=c["root"]: sub_bass(q, 1.5 * spb)), 0.56)
        elif sec == "intro":
            for s in (0, 8):
                m.add("bass", tb + s * step, note(cache, ("sb", rb, round(step * 3.2, 3)), lambda q=rb: dos_fm.slap_bass(q, step * 3.2, drive=1.6)), 0.48)
        elif sec in ("B", "break"):
            for s, off, g in BASS_C:
                nn = rb + off
                y = note(cache, ("sb", nn, round(step * 1.5, 3)), lambda q=nn: dos_fm.slap_bass(q, step * 1.5, drive=1.6))
                m.add("bass", tb + s * step, y, (0.48 if sec == "B" else 0.44) * g)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.46)

        # ---- arp + epiano + brass
        if energy or sec == "A1":
            g = 0.22 if sec == "A1" else (0.28 if sec == "A2" else (0.36 if hard else 0.32))
            _arp_16(m, cache, c, bar, spb, step, g, double=0.55 * g if hard else 0.0)
        elif sec in ("intro", "B", "break"):
            _arp_16(m, cache, c, bar, spb, step, 0.18)
            _epiano_8(m, cache, c, bar, spb, step, 0.22 if sec != "break" else 0.24)
        if sec in ("intro", "B", "break") or (big and not hard):
            y = note(cache, ("bpad", ch), lambda c=c: dos_fm.brass(c["pad"], m.bar * 0.9, index=1.1))
            m.add("pad", tb, y, 0.26 if sec in ("B", "break") else 0.24)
        if sec in ("A1", "A2"):
            for s in (4, 12):
                y = note(cache, ("brs", ch, 0.2), lambda c=c: dos_fm.brass(c["pad"], 0.2, index=1.3))
                m.add("stab", tb + s * step, y, 0.24, pan=0.22 if s == 4 else -0.22)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 92, 2)
        if big:
            for s in (2, 6, 10, 14):
                y = note(cache, ("brs", ch, 0.22), lambda c=c: dos_fm.brass(c["pad"] + [c["pad"][0] + 12], 0.22, index=1.6))
                m.add("stab", tb + s * step, y, 0.44 if hard else 0.36, pan=0.26 if s in (2, 10) else -0.26)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 96, 2)
            if hard:
                for s in (0, 4, 8, 12):
                    y = note(cache, ("brs", ch, 0.30), lambda c=c: dos_fm.brass(c["pad"], 0.30, index=1.4))
                    m.add("stab", tb + s * step, y, 0.30, pan=0.16 if s % 8 == 0 else -0.16)

    # ---- themes
    _play_fm_lead(m, cache, FLOP_A, 4, spb, 0.50)                                       # A1
    _play_fm_lead(m, cache, FLOP_A, 12, spb, 0.52, octave_layer=0.35, chip_double=0.20)  # A2
    _play_fm_lead(m, cache, FLOP_H, 20, spb, 0.54, octave_layer=0.35, bell=0.26, chip_double=0.26)  # hook
    _play_fm_lead(m, cache, FLOP_B, 28, spb, 0.48)                                       # B
    _play_fm_lead(m, cache, FLOP_H, 36, spb, 0.56, octave_layer=0.42, bell=0.28, chip_double=0.28)  # hook2
    _play_fm_lead(m, cache, FLOP_H, 48, spb, 0.60, octave_layer=0.50, bell=0.32, chip_double=0.30)  # final
    for b, d, nn in FLOP_H:
        if b >= 16:
            continue
        y = note(cache, ("blsoft", nn), lambda q=nn: chip.bell_note(q, 1.1, ratio=3.5, index=2.2, decay=0.42))
        m.add("bells", (44 * 4 + b) * spb, y, 0.22)
        m.midi(44 * 4 + b, d, nn, 92, 5)
    for b, d, nn in FLOP_H:
        if b >= 8:
            continue
        y = note(cache, ("bltease", nn), lambda q=nn: chip.bell_note(q + 12, 1.0, ratio=3.5, index=2.2, decay=0.42))
        m.add("bells", (2 * 4 + b) * spb, y, 0.26)
        m.midi(2 * 4 + b, d, nn, 88, 5)
    return m


# ================================================================ 3. PIXEL TEMPLE
# E major, 168 BPM, 60 bars = 85.71 s (1:26). 8-bit pulse + DOS FM.

TEMP_BPM = 168

TEMP_CH = {
    "E":   dict(root=28, pad=[52, 56, 59, 64], arp=[64, 68, 71, 76]),   # E3 G#3 B3 E4
    "A":   dict(root=33, pad=[52, 57, 61, 64], arp=[64, 69, 73, 76]),   # E3 A3 C#4 E4
    "B":   dict(root=35, pad=[54, 59, 63, 66], arp=[66, 71, 75, 78]),   # F#3 B3 D#4 F#4
    "C#m": dict(root=25, pad=[56, 61, 64, 68], arp=[61, 64, 68, 73]),   # G#3 C#4 E4 G#4
}

TEMP_A = [
    (0, .75, 76), (.75, .25, 80), (1, .5, 83), (1.5, .5, 80), (2, .5, 76), (2.5, .5, 80), (3, 1, 83),
    (4, .75, 73), (4.75, .25, 76), (5, .5, 81), (5.5, .5, 76), (6, .75, 73), (6.75, .25, 76), (7, 1, 81),
    (8, .75, 78), (8.75, .25, 75), (9, .5, 78), (9.5, .5, 83), (10, 1, 78), (11, .5, 75), (11.5, .5, 78),
    (12, .75, 76), (12.75, .25, 73), (13, .5, 76), (13.5, .5, 80), (14, 1.5, 76), (15.5, .5, 73),
    (16, .75, 76), (16.75, .25, 80), (17, .5, 83), (17.5, .5, 80), (18, .5, 76), (18.5, .5, 80), (19, 1, 83),
    (20, .75, 73), (20.75, .25, 76), (21, .5, 81), (21.5, .5, 76), (22, .75, 73), (22.75, .25, 76), (23, 1, 81),
    (24, .75, 78), (24.75, .25, 75), (25, .5, 78), (25.5, .5, 83), (26, .5, 80), (26.5, .5, 78), (27, 1, 75),
    (28, .75, 76), (28.75, .25, 73), (29, .5, 76), (29.5, .5, 80), (30, 1.5, 76), (31.5, .5, 73),
]

TEMP_H = [
    (0, 1, 83), (1, .5, 80), (1.5, .5, 83), (2, 1, 88), (3, .5, 87), (3.5, .5, 83),
    (4, 1, 81), (5, .5, 85), (5.5, .5, 81), (6, 1, 76), (7, .5, 80), (7.5, .5, 81),
    (8, 1, 78), (9, .5, 83), (9.5, .5, 87), (10, 1, 83), (11, .5, 78), (11.5, .5, 75),
    (12, 1, 76), (13, .5, 80), (13.5, .5, 85), (14, 1.5, 80), (15.5, .5, 76),
    (16, 1, 83), (17, .5, 80), (17.5, .5, 83), (18, 1, 88), (19, .5, 87), (19.5, .5, 83),
    (20, 1, 81), (21, .5, 85), (21.5, .5, 81), (22, 1, 76), (23, .5, 80), (23.5, .5, 81),
    (24, 1, 78), (25, .5, 83), (25.5, .5, 87), (26, 1, 90), (27, .5, 87), (27.5, .5, 83),
    (28, 1, 85), (29, .5, 80), (29.5, .5, 76), (30, 1, 80), (31, 1, 76),
]

TEMP_B = [
    (0, 1, 76), (1, .5, 73), (1.5, .5, 76), (2, 1, 80), (3, .5, 76), (3.5, .5, 73),
    (4, 1, 73), (5, .5, 76), (5.5, .5, 81), (6, 1, 76), (7, .5, 73), (7.5, .5, 76),
    (8, 1, 75), (9, .5, 78), (9.5, .5, 83), (10, 1, 78), (11, .5, 75), (11.5, .5, 78),
    (12, 1, 76), (13, .5, 80), (13.5, .5, 83), (14, 1, 80), (15, 1, 76),
    (16, 1, 76), (17, .5, 73), (17.5, .5, 76), (18, 1, 80), (19, .5, 76), (19.5, .5, 73),
    (20, 1, 73), (21, .5, 76), (21.5, .5, 81), (22, 1, 76), (23, .5, 80), (23.5, .5, 81),
    (24, 1, 83), (25, .5, 78), (25.5, .5, 83), (26, 1, 87), (27, .5, 83), (27.5, .5, 78),
    (28, 1, 75), (29, 1, 78), (30, 1, 83), (31, 1, 87),
]


def _prog_temple():
    cyc = ["E", "A", "B", "C#m"]
    out = []
    for name, nbar in SECS:
        if name == "B":
            out += ["C#m", "A", "B", "E", "C#m", "A", "B", "B"]
        elif name == "break":
            out += ["A", "B", "E", "B"]
        elif name == "outro":
            out += ["E", "B", "E", "E"]
        else:
            out += [cyc[i % 4] for i in range(nbar)]
    return out


def build_temple(spec=None):
    at, bars = secmap(SECS)
    assert bars == BARS, bars
    m = Mix(bars, TEMP_BPM)
    spb, step = m.spb, m.step
    prog = _prog_temple()
    assert len(prog) == bars, len(prog)
    chords = TEMP_CH
    cache = {}
    KICK = chip.kick(duration=0.25, f_start=238.0, f_end=47.0, pitch_decay=0.027, amp_decay=0.10, drive=2.6, click=0.46)
    SN = chip.snare(0.17, seed=37)
    CLAP = dsp.clap(0.19, seed=51, tail=0.04)
    HCLAP = dsp.clap(0.15, seed=57, tail=0.03)
    GHOST = chip.snare(0.10, seed=39)
    HAT, OHAT = chip.hat(), chip.hat(open_=True)
    CRASH = chip.crash(1.0, 0.25)
    TOM_H, TOM_M, TOM_L = chip.tom(138.0, 0.15), chip.tom(106.0, 0.17), chip.tom(80.0, 0.21)
    RISER = dsp.riser(m.bar)
    IMPACT = dsp.impact(1.6)
    COIN = chip.coin()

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
            c0 = chords["E"]
            m.kick(tb, KICK, 1.0)
            m.midi(bar * 4, 0.5, 36, 127, 10)
            m.add("snare", tb, SN, 0.95)
            m.add("snare", tb, CLAP, 0.62)
            m.add("fx", tb, CRASH, 0.74)
            m.add("fx", tb, IMPACT, 0.9)
            m.add("fx", tb, COIN, 0.50)
            m.add("bass", tb, note(cache, ("endb",), lambda: chip.fm_bass_note(40, 1.4)), 0.66)
            m.add("stab", tb, note(cache, ("endbr",), lambda c0=c0: dos_fm.brass(c0["pad"] + [c0["pad"][0] + 12], 0.9, index=1.8)), 0.46)
            m.add("lead", tb, note(cache, ("endl",), lambda: chip.lead_note(88, 1.7, duty=0.25, octave_layer=0.5)), 0.54)
            m.add("bells", tb, note(cache, ("endbell",), lambda: chip.bell_note(100, 1.4, ratio=3.5, index=2.2, decay=0.42)), 0.34)
            continue
        if bar > BANG:
            if kbar == 1:
                m.kick(tb, KICK, 0.55)
                y = note(cache, ("outch", ch), lambda c=c: chip.chord_note(c["pad"], m.bar, duty=0.25))
                m.add("pad", tb, y, 0.38)
                m.add("bass", tb, note(cache, ("outb", c["root"]), lambda q=c["root"]: sub_bass(q, 2.5 * spb)), 0.46)
                m.add("bells", tb, note(cache, ("outbell",), lambda: chip.bell_note(88, 1.6, ratio=3.5, index=2.2, decay=0.45)), 0.30)
            continue

        # ---- chip drums
        if energy or sec == "A1":
            gk = 0.84 if sec == "A1" else (0.98 if big else 0.92)
            for s in (0, 4, 8, 12):
                m.kick(tb + s * step, KICK, gk)
                m.midi(bar * 4 + s / 4, 0.24, 36, 118 if big else 110, 10)
            if bar % 2 == 1 or hard:
                m.kick(tb + 14 * step, KICK, 0.62 if not hard else 0.72)
                m.midi(bar * 4 + 3.5, 0.2, 36, 104, 10)
            for s in (4, 12):
                m.add("snare", tb + s * step, SN, 0.88 if big else 0.80)
                m.midi(bar * 4 + s / 4, 0.25, 38, 114, 10)
                if big or sec == "A2":
                    m.add("snare", tb + s * step, CLAP, 0.52 if hard else 0.42)
            for s in (7, 15):
                m.add("snare", tb + s * step, GHOST, 0.28 if big else 0.22)
            for s in range(16):
                if not big and sec == "A1" and s % 2 == 1:
                    continue
                v = 0.38 if s % 4 == 0 else (0.26 if s % 2 == 0 else 0.14)
                m.add("hats", tb + s * step, HAT, v, pan=0.26 if s % 2 == 0 else -0.26)
            if big or sec == "A2":
                for s in (2, 6, 10, 14):
                    m.add("hats", tb + s * step, OHAT, 0.24 if not hard else 0.27, pan=-0.22 if s % 4 == 2 else 0.22)
            if big:
                for s in (2, 6, 10, 14):
                    m.add("snare", tb + s * step, HCLAP, 0.30 if hard else 0.22, pan=0.24 if s in (2, 10) else -0.24)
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
                m.add("fx", tb, RISER, 0.46)
        elif sec == "intro":
            for s in (0, 4, 8, 12):
                m.kick(tb + s * step, KICK, 0.72 if kbar < 2 else 0.86)
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.24 if s % 4 == 0 else 0.14, pan=0.2 if s % 4 == 0 else -0.2)
            if kbar == 3:
                for i, s in enumerate(range(16)):
                    m.add("snare", tb + s * step, GHOST, 0.16 + 0.03 * i)
                    m.midi(bar * 4 + s / 4, 0.15, 38, 84 + 3 * i, 10)
                m.add("fx", tb, RISER, 0.40)
        elif sec == "B":
            m.kick(tb, KICK, 0.82)
            m.kick(tb + 8 * step, KICK, 0.76)
            m.add("snare", tb + 8 * step, SN, 0.82)
            m.add("snare", tb + 8 * step, CLAP, 0.34)
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.24 if s % 4 == 0 else 0.14, pan=0.2 if s % 4 == 0 else -0.2)
            if kbar == 7:
                for i, s in enumerate(range(8, 16)):
                    m.add("snare", tb + s * step, GHOST, 0.18 + 0.03 * i)
                m.add("fx", tb, RISER, 0.36)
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
                m.add("fx", tb, RISER, 0.46)

        # ---- FM chip bass
        if energy or sec == "A1":
            pat = BASS_A if sec in ("A1", "A2", "final") else BASS_D
            for s, off, g in pat:
                nn = rb + off
                dl = step * 1.6
                y = note(cache, ("fb", nn, round(dl, 3)), lambda q=nn, dd=dl: chip.fm_bass_note(q, dd))
                m.add("bass", tb + s * step, y, 0.72 * g)
                m.midi(bar * 4 + s / 4, 0.18, nn - 12, 108, 1)
                if hard:
                    yh = note(cache, ("fbh", nn + 12, round(dl, 3)), lambda q=nn, dd=dl: chip.fm_bass_note(q + 12, dd))
                    m.add("bass", tb + s * step, yh, 0.28 * g, pan=0.10 if off else -0.10)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.64)
            m.add("bass", tb + 8 * step, note(cache, ("sub", c["root"], 1.5), lambda q=c["root"]: sub_bass(q, 1.5 * spb)), 0.56)
        elif sec == "intro":
            for s in (0, 8):
                m.add("bass", tb + s * step, note(cache, ("fb", rb, round(step * 3.2, 3)), lambda q=rb: chip.fm_bass_note(q, step * 3.2)), 0.48)
        elif sec in ("B", "break"):
            for s, off, g in BASS_C:
                nn = rb + off
                y = note(cache, ("fb", nn, round(step * 1.5, 3)), lambda q=nn: chip.fm_bass_note(q, step * 1.5))
                m.add("bass", tb + s * step, y, (0.48 if sec == "B" else 0.44) * g)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.46)

        # ---- arp + epiano + FM brass
        if energy or sec == "A1":
            g = 0.22 if sec == "A1" else (0.28 if sec == "A2" else (0.36 if hard else 0.32))
            _arp_16(m, cache, c, bar, spb, step, g, double=0.58 * g if hard else 0.0)
        elif sec in ("intro", "B", "break"):
            _arp_16(m, cache, c, bar, spb, step, 0.20 if sec == "intro" else 0.18)
            _epiano_8(m, cache, c, bar, spb, step, 0.22 if sec != "break" else 0.24)
            y = note(cache, ("pad", ch), lambda c=c: chip.chord_note(c["pad"], m.bar, duty=0.25))
            m.add("pad", tb, y, 0.26 if sec != "intro" else 0.24)
        if sec == "B":
            yb = note(cache, ("bpad", ch), lambda c=c: dos_fm.brass(c["pad"], m.bar * 0.9, index=1.1))
            m.add("pad", tb, yb, 0.24)
        if energy and sec != "A1":
            y = note(cache, ("pad", ch), lambda c=c: chip.chord_note(c["pad"], m.bar, duty=0.25))
            m.add("pad", tb, y, 0.16)
        if sec in ("A1", "A2"):
            for s in (4, 12):
                y = note(cache, ("brs", ch, 0.2), lambda c=c: dos_fm.brass(c["pad"], 0.2, index=1.3))
                m.add("stab", tb + s * step, y, 0.24, pan=0.22 if s == 4 else -0.22)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 92, 2)
        if big:
            for s in (2, 6, 10, 14):
                y = note(cache, ("brs", ch, 0.22), lambda c=c: dos_fm.brass(c["pad"] + [c["pad"][0] + 12], 0.22, index=1.6))
                m.add("stab", tb + s * step, y, 0.44 if hard else 0.36, pan=0.26 if s in (2, 10) else -0.26)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 96, 2)
            if hard:
                for s in (0, 4, 8, 12):
                    y = note(cache, ("brs", ch, 0.30), lambda c=c: dos_fm.brass(c["pad"], 0.30, index=1.4))
                    m.add("stab", tb + s * step, y, 0.30, pan=0.16 if s % 8 == 0 else -0.16)

    # ---- themes
    _play_chip_lead(m, cache, TEMP_A, 4, spb, 0.48, duty=0.125)                           # A1
    _play_chip_lead(m, cache, TEMP_A, 12, spb, 0.50, duty=0.125, layer=0.30)               # A2
    _play_chip_lead(m, cache, TEMP_H, 20, spb, 0.52, duty=0.25, layer=0.32, bell=0.26)     # hook
    _play_chip_lead(m, cache, TEMP_B, 28, spb, 0.46, duty=0.125)                           # B
    _play_chip_lead(m, cache, TEMP_H, 36, spb, 0.54, duty=0.25, layer=0.40, bell=0.28)     # hook2
    _play_chip_lead(m, cache, TEMP_H, 48, spb, 0.58, duty=0.25, layer=0.50, bell=0.32, octave=True)  # final
    for b, d, nn in TEMP_H:
        if b >= 16:
            continue
        y = note(cache, ("blsoft", nn), lambda q=nn: chip.bell_note(q, 1.1, ratio=3.5, index=2.2, decay=0.42))
        m.add("bells", (44 * 4 + b) * spb, y, 0.22)
        m.midi(44 * 4 + b, d, nn, 92, 5)
    for b, d, nn in TEMP_H:
        if b >= 8:
            continue
        y = note(cache, ("bltease", nn), lambda q=nn: chip.bell_note(q + 12, 1.0, ratio=3.5, index=2.2, decay=0.42))
        m.add("bells", (2 * 4 + b) * spb, y, 0.26)
        m.midi(2 * 4 + b, d, nn, 88, 5)
    for b0, bt in ((1, 0.0), (1, 2.0), (3, 1.0), (3, 3.0)):
        m.add("fx", (b0 * 4 + bt) * spb, COIN, 0.38, pan=0.15)
    return m


# ================================================================ specs

SPECS = {
    "star": dict(stem="CTRL-V_STARFALL_QUEST", title="STARFALL QUEST", fn=build_star,
                 gains=dict(kick=1.00, snare=2.1, hats=2.0, bass=2.05, arp=1.9, stab=1.4, pad=1.0, lead=1.0, bells=1.0, fx=0.95),
                 duck=dict(bass=0.22, arp=0.12, pad=0.12, stab=0.12, lead=0.05, bells=0.08),
                 send=dict(snare=0.10, arp=0.10, stab=0.12, pad=0.20, lead=0.16, bells=0.26, fx=0.14),
                 rms_db=-13.3, fade_out_s=2.4, tp_db=-0.85),
    "floppy": dict(stem="CTRL-V_FLOPPY_KNIGHT", title="FLOPPY KNIGHT", fn=build_floppy,
                   gains=dict(kick=1.00, snare=2.1, hats=2.0, bass=2.05, arp=1.9, stab=1.4, pad=1.0, lead=1.0, bells=1.0, fx=0.95),
                   duck=dict(bass=0.22, arp=0.12, pad=0.12, stab=0.12, lead=0.05, bells=0.08),
                   send=dict(snare=0.10, arp=0.10, stab=0.12, pad=0.20, lead=0.16, bells=0.26, fx=0.14),
                   rms_db=-13.3, fade_out_s=2.4, tp_db=-0.85),
    "temple": dict(stem="CTRL-V_PIXEL_TEMPLE", title="PIXEL TEMPLE", fn=build_temple,
                   gains=dict(kick=1.00, snare=2.1, hats=2.0, bass=2.05, arp=1.9, stab=1.4, pad=1.0, lead=1.0, bells=1.0, fx=0.95),
                   duck=dict(bass=0.22, arp=0.12, pad=0.12, stab=0.12, lead=0.05, bells=0.08),
                   send=dict(snare=0.10, arp=0.10, stab=0.12, pad=0.20, lead=0.16, bells=0.26, fx=0.14),
                   rms_db=-13.3, fade_out_s=2.4, tp_db=-0.85),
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
