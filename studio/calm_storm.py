"""CTRL-V CALM STORM: one new happy-hardcore banger, instrumental.

A minor, 175 BPM, 116 bars = 159.09 s (2:39). 4/4, no vocals.

The lead is calm and sweet: a soft bell and sine melody with long notes and a
gentle bend. The bass is very tight: a punchy rolling off-beat bass with clean
short notes, locked hard to the four-on-the-floor kick. The drums are crisp:
tight fast kick, snare and clap on two and four, tight closed hats, clean
snare rolls into both drops. Happy hardcore energy: fast, bright and uplifting,
with rave stabs and a happy major lift in the second drop (C major, then a
parallel A major lift in the final part).

Form: calm intro 12 | build1 8 | drop1 32 | break 8 | build2 8 |
      lift 16 (C major) | final 24 (A major) | outro 8.

New voices live here: `calm_lead` (sine + soft harmonics, gentle bend, light
vibrato, no saw), `soft_bell` (soft two-partial FM bell), `tight_bass` (clean
short sine sub + saw body, fast attack and tight release) and `tight_kick`.
The mix and the master chain come from module6 (`Mix`, `finish`); rave stabs
come from uplift (`power_stab`); pads from pop (`pad_saw`).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from . import chip, dsp, pop
from .dsp import SR
from .midi_export import write_midi
from .module6 import Mix, finish, note, secmap
from .uplift import power_stab

TITLE = "CALM STORM"
STEM = "CTRL-V_CALM_STORM"
BPM = 175
SECS = [("intro", 12), ("build1", 8), ("drop1", 32), ("break", 8),
        ("build2", 8), ("lift", 16), ("final", 24), ("outro", 8)]
BARS = 116

# Chords. root = bass MIDI root, pad = held chord, arp = 4 rising arp tones.
CH = {
    # A natural minor (main key): Am - Dm - G - Em  (i - iv - VII - v)
    "Am": dict(root=33, pad=[57, 60, 64, 69], arp=[69, 72, 76, 81]),
    "Dm": dict(root=38, pad=[57, 62, 65, 69], arp=[69, 74, 77, 81]),
    "G":  dict(root=43, pad=[55, 59, 62, 67], arp=[67, 71, 74, 79]),
    "Em": dict(root=40, pad=[55, 59, 64, 67], arp=[67, 71, 76, 79]),
    # C major lift (relative major in the second drop): C - Em - F - G
    "C":  dict(root=36, pad=[60, 64, 67, 72], arp=[72, 76, 79, 84]),
    "F":  dict(root=41, pad=[57, 60, 65, 69], arp=[69, 72, 77, 81]),
    # A major lift (parallel major, final part): A - D - E - A
    "A":  dict(root=33, pad=[57, 61, 64, 69], arp=[69, 73, 76, 81]),
    "D":  dict(root=38, pad=[57, 62, 66, 69], arp=[69, 74, 78, 81]),
    "E":  dict(root=40, pad=[56, 59, 64, 68], arp=[68, 71, 76, 80]),
}

# Tight rolling off-beat bass: (step, semitone offset, gain). Short notes that
# land after every kick with a 16th roll into the next beat.
BASS_PAT = [(2, 0, 1.00), (3, 0, 0.60), (6, 0, 1.00), (7, 12, 0.64),
            (10, 0, 1.00), (11, 0, 0.60), (14, 0, 1.00), (15, 12, 0.68)]
# Final part: extra octave pop on the 16th roll.
BASS_PAT_HARD = [(2, 0, 1.00), (3, 12, 0.64), (6, 0, 1.00), (7, 12, 0.66),
                 (10, 0, 1.00), (11, 12, 0.64), (14, 0, 1.00), (15, 12, 0.72)]

# New 16th arp contour (not used by other CTRL-V songs).
ARP = [0, 2, 1, 3, 2, 4, 3, 1, 0, 2, 3, 4, 3, 2, 1, 2]

# ---------------------------------------------------------------- melodies
# (beat offset inside the 4-bar phrase, length in beats, MIDI note)
# Calm and sweet: long notes, mostly steps and small thirds, gentle arches.
D1_A = [(0, 1.5, 76), (1.5, 0.5, 74), (2, 2.0, 72),
        (4, 1.5, 74), (5.5, 0.5, 76), (6, 2.0, 77),
        (8, 1.5, 76), (9.5, 0.5, 74), (10, 2.0, 71),
        (12, 1.5, 72), (13.5, 0.5, 74), (14, 2.0, 76)]
D1_B = [(0, 1.0, 72), (1, 1.0, 74), (2, 2.0, 76),
        (4, 1.5, 77), (5.5, 0.5, 76), (6, 2.0, 74),
        (8, 1.5, 71), (9.5, 0.5, 74), (10, 2.0, 71),
        (12, 1.5, 74), (13.5, 0.5, 76), (14, 2.0, 79)]
D1_C = [(0, 1.5, 81), (1.5, 0.5, 79), (2, 2.0, 76),
        (4, 1.5, 77), (5.5, 0.5, 76), (6, 2.0, 74),
        (8, 1.5, 79), (9.5, 0.5, 76), (10, 2.0, 74),
        (12, 1.5, 76), (13.5, 0.5, 74), (14, 2.0, 71)]
BRK_A = [(0, 2.0, 77), (2, 1.0, 76), (3, 1.0, 74),
         (4, 2.5, 72), (6.5, 0.5, 74), (7, 1.0, 76),
         (8, 1.5, 76), (9.5, 0.5, 74), (10, 2.0, 71),
         (12, 2.0, 74), (14, 2.0, 71)]
BRK_B = [(0, 2.0, 77), (2, 1.0, 79), (3, 1.0, 81),
         (4, 2.0, 81), (6, 2.0, 76),
         (8, 2.0, 79), (10, 1.0, 76), (11, 1.0, 74),
         (12, 3.0, 74)]
L2_A = [(0, 1.5, 79), (1.5, 0.5, 81), (2, 2.0, 84),
        (4, 1.5, 83), (5.5, 0.5, 81), (6, 2.0, 79),
        (8, 1.5, 81), (9.5, 0.5, 84), (10, 2.0, 81),
        (12, 1.5, 79), (13.5, 0.5, 81), (14, 2.0, 83)]
L2_B = [(0, 1.5, 84), (1.5, 0.5, 86), (2, 2.0, 88),
        (4, 1.5, 86), (5.5, 0.5, 83), (6, 2.0, 79),
        (8, 1.5, 84), (9.5, 0.5, 81), (10, 2.0, 77),
        (12, 1.5, 79), (13.5, 0.5, 81), (14, 2.0, 83)]
F2_A = [(0, 1.5, 81), (1.5, 0.5, 83), (2, 2.0, 85),
        (4, 1.5, 86), (5.5, 0.5, 85), (6, 2.0, 81),
        (8, 1.5, 83), (9.5, 0.5, 80), (10, 2.0, 76),
        (12, 1.5, 81), (13.5, 0.5, 85), (14, 1.5, 88), (15.5, 0.5, 85)]
F2_B = [(0, 1.5, 85), (1.5, 0.5, 88), (2, 1.0, 88), (3, 1.0, 85),
        (4, 1.5, 86), (5.5, 0.5, 85), (6, 2.0, 81),
        (8, 1.5, 83), (9.5, 0.5, 80), (10, 1.0, 83), (11, 1.0, 88),
        (12, 1.5, 85), (13.5, 0.5, 83), (14, 2.0, 81)]
OUTRO = [(0, 1.5, 76), (1.5, 0.5, 74), (2, 2.0, 72),
         (4, 1.5, 74), (5.5, 0.5, 76), (6, 2.0, 77),
         (8, 1.5, 76), (9.5, 0.5, 74), (10, 2.0, 71),
         (12, 2.0, 72), (14, 1.0, 71), (15, 1.0, 69),
         (16, 2.0, 76), (18, 2.0, 72), (20, 4.0, 69)]
INTRO_END = [(0, 1.5, 76), (1.5, 0.5, 74), (2, 2.0, 72),
             (4, 1.5, 74), (5.5, 0.5, 72), (6, 2.0, 69)]


# ---------------------------------------------------------------- new voices
def calm_lead(midi, dur, bend=0.55, bend_t=0.085, bright=0.14,
              vib=0.0040, vib_rate=4.6, vib_delay=0.24):
    """Calm sweet lead: sine + soft harmonics, gentle bend, light vibrato.

    bend is the scoop in semitones: the note starts that far below the pitch
    and settles smoothly (no saw, no scream).
    """
    f0 = float(dsp.midi_to_hz(midi))
    rel = 0.12
    n = int((dur + rel) * SR)
    t = np.arange(n, dtype=float) / SR
    f = f0 * (2.0 ** (-bend * np.exp(-t / bend_t) / 12.0))
    venv = np.clip((t - vib_delay) / 0.20, 0.0, 1.0)
    f = f * (1.0 + vib * venv * np.sin(2.0 * np.pi * vib_rate * t))
    cyc = np.cumsum(f) / SR
    body = (np.sin(2.0 * np.pi * cyc)
            + bright * 0.34 * np.sin(4.0 * np.pi * cyc)
            + bright * 0.14 * np.sin(6.0 * np.pi * cyc))
    env = dsp.adsr(n, a=0.024, d=0.28, s=0.78, r=rel)
    y = dsp.lp(body * env, 4200.0, 2)
    return dsp.normalize(dsp.fade_edges(y, 6.0), 0.9)


def soft_bell(midi, dur, ratio=2.0, index=1.25, decay=0.42):
    """Soft sweet bell: gentle two-operator FM plus a light bell partial."""
    f0 = float(dsp.midi_to_hz(midi))
    n = int(max(dur, 0.62) * SR)
    t = np.arange(n, dtype=float) / SR
    idx = index * np.exp(-t / (decay * 0.45))
    y = np.sin(2.0 * np.pi * f0 * t + idx * np.sin(2.0 * np.pi * ratio * f0 * t))
    y = y * np.exp(-t / decay) + 0.22 * np.sin(4.0 * np.pi * f0 * t) * np.exp(-t / (decay * 0.5))
    a = int(0.004 * SR)
    y[:a] *= np.linspace(0.0, 1.0, a)
    y = dsp.lp(y, 7200.0, 2)
    return dsp.normalize(dsp.fade_edges(y, 5.0), 0.9)


def tight_bass(midi, dur, drive=1.8, cutoff=950.0, body=0.58, sub=0.95):
    """Punchy rolling off-beat bass: clean short note, fast attack, tight release.

    A pure sine sub plus a short filtered saw/pulse body. No long tail, so the
    low end stays clean and every hit locks to the kick on the beat grid.
    """
    f = float(dsp.midi_to_hz(midi))
    n = int(dur * SR)
    t = np.arange(n, dtype=float) / SR
    subw = np.sin(2.0 * np.pi * f * t)
    raw = (dsp.osc("saw", f, n) * 0.55 + chip.pulse(f, n, duty=0.5) * 0.35)
    raw = dsp.lp(raw, cutoff, 2)
    env = dsp.adsr(n, a=0.0015, d=0.045, s=0.62, r=min(0.016, dur * 0.3))
    y = np.tanh(drive * (body * raw + sub * subw) * env) / np.tanh(drive)
    x = dsp.hp(y, 32.0, 2)
    return dsp.normalize(dsp.fade_edges(x, 2.0), 0.92)


def tight_kick():
    """Tight fast kick: short pitch sweep, hard click, short body."""
    return chip.kick(duration=0.22, f_start=250.0, f_end=52.0, pitch_decay=0.020,
                     amp_decay=0.080, drive=2.8, click=0.55)


def sub_tone(midi, dur):
    """Clean short sine sub for the beat downbeats (locks the low end)."""
    f = float(dsp.midi_to_hz(midi))
    n = int(dur * SR)
    t = np.arange(n, dtype=float) / SR
    y = np.sin(2.0 * np.pi * f * t) + 0.20 * np.sin(4.0 * np.pi * f * t)
    env = dsp.adsr(n, a=0.004, d=0.09, s=0.70, r=min(0.03, dur * 0.3))
    return dsp.normalize(dsp.fade_edges(y * env, 4.0), 0.9)


# ---------------------------------------------------------------- arrangement
def _prog():
    out = []
    cyc = ["Am", "Dm", "G", "Em"]
    for name, nbar in SECS:
        if name in ("intro", "build1", "drop1", "build2"):
            out += [cyc[i % 4] for i in range(nbar)]
        elif name == "break":
            out += ["Dm", "Am", "Em", "G"] * (nbar // 4)
        elif name == "lift":
            out += ["C", "Em", "F", "G"] * (nbar // 4)
        elif name == "final":
            out += ["A", "D", "E", "A"] * (nbar // 4)
        elif name == "outro":
            out += ["Am", "Dm", "Em", "Am", "Am", "Am", "Am", "Am"]
    return out


def build_calm_storm(spec=None):
    at, bars = secmap(SECS)
    assert bars == BARS, bars
    m = Mix(bars, BPM)
    spb, step = m.spb, m.step
    prog = _prog()
    assert len(prog) == bars, len(prog)
    cache = {}

    KICK = tight_kick()
    SN = chip.snare(0.16, seed=13)
    CLAP = dsp.clap(0.18, seed=31, tail=0.04)
    HCLAP = dsp.clap(0.14, seed=57, tail=0.03)
    GHOST = chip.snare(0.09, seed=15)
    HAT, OHAT = chip.hat(), chip.hat(open_=True)
    CRASH = chip.crash(1.0, 0.25)
    TOM_H, TOM_M, TOM_L = chip.tom(138.0, 0.15), chip.tom(106.0, 0.17), chip.tom(80.0, 0.21)
    RISER = dsp.riser(m.bar)
    IMPACT = dsp.impact(1.6)

    def snare_roll(bar, kind):
        """Clean snare roll: 8ths then 16ths that climb, then 32nds in the last beat."""
        tb = bar * m.bar
        if kind == 0:                      # first roll bar: 8ths, soft
            for i, s in enumerate(range(0, 16, 2)):
                m.add("snare", tb + s * step, SN, 0.20 + 0.022 * i)
                m.midi(bar * 4 + s / 4, 0.2, 38, 76 + 3 * i, 10)
        else:                              # last roll bar: 16ths + 32nds
            for i, s in enumerate(range(16)):
                m.add("snare", tb + s * step, SN, 0.24 + 0.020 * i)
                m.midi(bar * 4 + s / 4, 0.16, 38, 80 + 2 * i, 10)
            for j, h in enumerate((12.0, 12.5, 13.0, 13.5, 14.0, 14.5, 15.0, 15.5)):
                m.add("snare", tb + h * step, GHOST, 0.30 + 0.030 * j)
                m.midi(bar * 4 + h / 4, 0.1, 38, 92 + 3 * j, 10)

    def drums_full(bar, tb, level=1.0, hard=False, lift=False, fill=True):
        # tight four-on-the-floor kick
        for s in (0, 4, 8, 12):
            m.kick(tb + s * step, KICK, (1.0 if s in (0, 8) else 0.92) * level)
            m.midi(bar * 4 + s / 4, 0.24, 36, 124, 10)
        if hard and bar % 2 == 1:
            m.kick(tb + 14 * step, KICK, 0.70 * level)
            m.midi(bar * 4 + 3.5, 0.2, 36, 108, 10)
        # crisp snare + clap on two and four
        for s in (4, 12):
            m.add("snare", tb + s * step, SN, 0.90 * level)
            m.add("snare", tb + s * step, CLAP, (0.54 if (lift or hard) else 0.46) * level)
            m.midi(bar * 4 + s / 4, 0.24, 38, 118, 10)
        for s in (7, 15):
            m.add("snare", tb + s * step, GHOST, (0.30 if (lift or hard) else 0.24) * level)
        # tight closed hats, 16ths, and open hats off the beat
        for s in range(16):
            v = 0.40 if s % 4 == 0 else (0.28 if s % 2 == 0 else 0.16)
            m.add("hats", tb + s * step, HAT, v * level, pan=0.26 if s % 2 == 0 else -0.26)
        for s in (2, 6, 10, 14):
            m.add("hats", tb + s * step, OHAT, (0.28 if hard else 0.26) * level,
                  pan=-0.22 if s % 4 == 2 else 0.22)
        if lift or hard:
            for s in (2, 6, 10, 14):
                m.add("snare", tb + s * step, HCLAP, (0.30 if hard else 0.24) * level,
                      pan=0.24 if s in (2, 10) else -0.24)
        if fill and (bar % 8 == 7 or (hard and bar % 4 == 3)):
            for i, (s, tom) in enumerate(((12, TOM_H), (13, TOM_M), (14, TOM_L), (15, TOM_L))):
                m.add("snare", tb + s * step, tom, (0.50 + 0.10 * i) * level,
                      pan=0.3 if i < 2 else -0.3)
                m.midi(bar * 4 + s / 4, 0.2, 41 + i, 108, 10)

    def bass_bar(bar, tb, ch, c, gain=1.0, hard=False):
        pat = BASS_PAT_HARD if hard else BASS_PAT
        for s, off, g in pat:
            nn = c["root"] + 12 + off
            dl = step * 0.92
            y = note(cache, ("tb", nn, round(dl, 3)), lambda q=nn, dd=dl: tight_bass(q, dd))
            m.add("bass", tb + s * step, y, 0.74 * g * gain)
            m.midi(bar * 4 + s / 4, 0.16, nn, 108, 1)
        # clean sub on the downbeats
        m.add("bass", tb, note(cache, ("sub", c["root"], round(step * 2.6, 3)),
                               lambda q=c["root"]: sub_tone(q, step * 2.6)), 0.50 * gain)
        m.add("bass", tb + 8 * step, note(cache, ("sub", c["root"], round(step * 2.2, 3)),
                                          lambda q=c["root"]: sub_tone(q, step * 2.2)), 0.44 * gain)

    def stabs_bar(bar, tb, ch, c, gain, high=False):
        tones = (c["pad"] + [c["pad"][0] + 12]) if high else c["pad"][:3]
        for s in (2, 6, 10, 14):
            y = note(cache, ("st", ch, high), lambda t=tones: power_stab(t, 0.20))
            m.add("stab", tb + s * step, y, gain, pan=0.26 if s in (2, 10) else -0.26)
            m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 96, 2)

    def arp_bar(bar, tb, c, gain, double=False):
        tn = c["arp"] + [c["arp"][0] + 12]
        for s, idx in enumerate(ARP):
            y = note(cache, ("arp", tn[idx]), lambda q=tn[idx]: chip.arp_note(q, step * 0.9, duty=0.125))
            v = 1.0 if s % 4 == 0 else (0.8 if s % 2 == 0 else 0.62)
            m.add("arp", tb + s * step, y, gain * v, pan=0.3 if s % 2 == 0 else -0.3)
            if double:
                yh = note(cache, ("arp", tn[idx] + 12), lambda q=tn[idx]: chip.arp_note(q + 12, step * 0.9, duty=0.125))
                m.add("arp", tb + s * step, yh, 0.52 * gain * v, pan=-0.3 if s % 2 == 0 else 0.3)

    def play(notes, b0, gain, bell=0.75, sparkle=0.0, octave=0.0):
        for b, d, nn in notes:
            y = note(cache, ("ld", nn, round(d * spb, 4)),
                     lambda q=nn, dd=d: calm_lead(q, dd * spb))
            m.add("lead", (b0 * 4 + b) * spb, y, gain)
            m.midi(b0 * 4 + b, d, nn, 104, 4)
            if bell:
                yb = note(cache, ("bl", nn, round(max(d * spb, 0.5), 3)),
                          lambda q=nn, dd=d: soft_bell(q, dd * spb))
                m.add("bells", (b0 * 4 + b) * spb, yb, gain * bell, pan=0.14)
                m.midi(b0 * 4 + b, d, nn, 96, 5)
            if sparkle:
                ys = note(cache, ("bl", nn + 12, 0.6), lambda q=nn: soft_bell(q + 12, 0.6, index=0.9, decay=0.36))
                m.add("bells", (b0 * 4 + b) * spb, ys, gain * sparkle, pan=-0.2)
            if octave:
                yo = note(cache, ("ld", nn + 12, round(d * spb, 4)),
                          lambda q=nn, dd=d: calm_lead(q + 12, dd * spb, bright=0.10))
                m.add("lead", (b0 * 4 + b) * spb, yo, gain * octave, pan=-0.12)

    for bar in range(bars):
        sec, kbar, _slen = at[bar]
        ch = prog[bar]
        c = CH[ch]
        tb = bar * m.bar

        # ============================== INTRO (12 bars): calm
        if sec == "intro":
            y = note(cache, ("pad", ch), lambda c=c: pop.pad_saw(c["pad"], m.bar, cutoff=1250, attack=0.10, release=0.5))
            m.add("pad", tb, y, 0.26)
            top = c["arp"][3]
            for b, off in ((0.0, 0), (2.0, -5), (3.0, 0)):
                yb = note(cache, ("ib", top + off), lambda q=top + off: soft_bell(q, 1.0, index=1.0, decay=0.5))
                m.add("bells", tb + b * spb, yb, 0.15, pan=0.18 if b == 0.0 else -0.18)
            if kbar >= 6:
                for s in range(0, 16, 4):
                    m.add("hats", tb + s * step, HAT, 0.16, pan=0.2)
            if kbar >= 10:
                for s in (0, 4, 8, 12):
                    m.kick(tb + s * step, KICK, 0.58)
                    m.midi(bar * 4 + s / 4, 0.24, 36, 100, 10)
                for s in range(0, 16, 2):
                    m.add("hats", tb + s * step, HAT, 0.22 if s % 4 == 0 else 0.13, pan=0.2 if s % 4 == 0 else -0.2)
            continue

        # ============================== BUILD 1 (8 bars)
        if sec == "build1":
            for s in (0, 4, 8, 12):
                m.kick(tb + s * step, KICK, 0.90)
                m.midi(bar * 4 + s / 4, 0.24, 36, 118, 10)
            for s in range(16):
                v = 0.36 if s % 4 == 0 else (0.26 if s % 2 == 0 else 0.15)
                m.add("hats", tb + s * step, HAT, v, pan=0.26 if s % 2 == 0 else -0.26)
            if kbar >= 2:
                for s in (2, 6, 10, 14):
                    m.add("hats", tb + s * step, OHAT, 0.24, pan=-0.22 if s % 4 == 2 else 0.22)
            y = note(cache, ("pad", ch), lambda c=c: pop.pad_saw(c["pad"], m.bar, cutoff=1350, attack=0.06, release=0.4))
            m.add("pad", tb, y, 0.22)
            if kbar >= 2:
                arp_bar(bar, tb, c, 0.20 + 0.035 * (kbar - 2))
            if kbar >= 3:
                bass_bar(bar, tb, ch, c, gain=0.66 + 0.06 * (kbar - 3))
            if kbar >= 4:
                stabs_bar(bar, tb, ch, c, 0.26 + 0.03 * (kbar - 4))
            if kbar == 6:
                snare_roll(bar, 0)
                m.add("fx", tb, RISER, 0.30)
            if kbar == 7:
                snare_roll(bar, 1)
                m.add("fx", tb, RISER, 0.42)
            continue

        # ============================== BREAK (8 bars): lead alone
        if sec == "break":
            if kbar <= 4:
                y = note(cache, ("pad", ch), lambda c=c: pop.pad_saw(c["pad"], m.bar, cutoff=1100, attack=0.12, release=0.6))
                m.add("pad", tb, y, 0.12)
                for pn in c["pad"]:
                    m.midi(bar * 4, 4.0, pn, 72, 2)
            else:
                for s in range(0, 16, 2):
                    m.add("hats", tb + s * step, HAT, 0.14 if s % 4 == 0 else 0.09, pan=0.2 if s % 4 == 0 else -0.2)
            if kbar == 7:
                for i, s in enumerate(range(16)):
                    m.add("snare", tb + s * step, GHOST, 0.10 + 0.016 * i)
                m.add("fx", tb, RISER, 0.36)
            continue

        # ============================== BUILD 2 (8 bars)
        if sec == "build2":
            for s in (0, 4, 8, 12):
                m.kick(tb + s * step, KICK, 0.94)
                m.midi(bar * 4 + s / 4, 0.24, 36, 120, 10)
            for s in range(16):
                v = 0.38 if s % 4 == 0 else (0.27 if s % 2 == 0 else 0.16)
                m.add("hats", tb + s * step, HAT, v, pan=0.26 if s % 2 == 0 else -0.26)
            for s in (2, 6, 10, 14):
                m.add("hats", tb + s * step, OHAT, 0.24, pan=-0.22 if s % 4 == 2 else 0.22)
            y = note(cache, ("pad", ch), lambda c=c: pop.pad_saw(c["pad"], m.bar, cutoff=1500, attack=0.05, release=0.4))
            m.add("pad", tb, y, 0.24)
            arp_bar(bar, tb, c, 0.26 + 0.025 * kbar)
            bass_bar(bar, tb, ch, c, gain=0.74 + 0.035 * kbar)
            stabs_bar(bar, tb, ch, c, 0.28 + 0.02 * kbar)
            if kbar == 0:
                m.add("fx", tb, CRASH, 0.40)
            if kbar == 6:
                snare_roll(bar, 0)
                m.add("fx", tb, RISER, 0.34)
            if kbar == 7:
                snare_roll(bar, 1)
                m.add("fx", tb, RISER, 0.48)
            continue

        # ============================== OUTRO bars are built below the loop
        if sec == "outro":
            continue

        # ============================== DROP 1 / LIFT / FINAL
        lift = sec == "lift"
        hard = sec == "final"
        k_in = {"drop1": 32, "lift": 16, "final": 24}[sec]
        first = kbar == 0
        drums_full(bar, tb, level=1.0, hard=hard, lift=lift)
        if first:
            m.add("fx", tb, CRASH, 0.56)
            m.add("fx", tb, IMPACT, 0.55 if not hard else 0.70)
            m.midi(bar * 4, 0.5, 49, 106, 10)
        if hard and kbar in (8, 16):
            m.add("fx", tb, CRASH, 0.46)
            m.add("fx", tb, IMPACT, 0.50)
        pc = 1550 if not hard else 1750
        y = note(cache, ("pad", ch, pc), lambda c=c, pc=pc: pop.pad_saw(c["pad"], m.bar, cutoff=pc, attack=0.04, release=0.35))
        m.add("pad", tb, y, 0.22 if sec == "drop1" else 0.25)
        arp_bar(bar, tb, c, 0.30 if sec == "drop1" else 0.34, double=(lift and kbar >= 8) or hard)
        stabs_bar(bar, tb, ch, c, 0.36 if sec == "drop1" else (0.42 if lift else 0.46), high=(lift or hard))
        bass_bar(bar, tb, ch, c, gain=1.0, hard=hard)
        if lift or hard:
            sb = min(c["arp"][3] + 12, 96)
            for bt in (0.0, 1.0, 2.0, 3.0):
                yb = note(cache, ("spark", sb, round(bt, 1)), lambda q=sb: soft_bell(q, 0.7, index=0.9, decay=0.32))
                m.add("bells", tb + bt * spb, yb, 0.17 if bt in (0.0, 2.0) else 0.12,
                      pan=0.22 if bt in (0.0, 2.0) else -0.22)
        if sec == "lift" and kbar == k_in - 1:
            snare_roll(bar, 1)
            m.add("fx", tb, RISER, 0.42)
        if hard and kbar == k_in - 1:
            snare_roll(bar, 1)
            m.add("fx", tb, RISER, 0.44)
        continue

    # ------------------------------ outro: final hit, then clean resolve
    ob = 108
    tb = ob * m.bar
    c0 = CH["Am"]
    m.kick(tb, KICK, 1.0)
    m.midi(ob * 4, 0.5, 36, 127, 10)
    m.add("snare", tb, SN, 0.92)
    m.add("snare", tb, CLAP, 0.60)
    m.add("fx", tb, CRASH, 0.68)
    m.add("fx", tb, IMPACT, 0.80)
    m.midi(ob * 4, 0.5, 49, 106, 10)
    m.add("stab", tb, note(cache, ("endch",), lambda: power_stab(c0["pad"] + [c0["pad"][0] + 12], 0.9)), 0.44)
    m.add("bass", tb, note(cache, ("endb",), lambda: tight_bass(45, 1.4, drive=2.0)), 0.60)
    m.add("bass", tb, note(cache, ("endsub",), lambda: sub_tone(33, 1.4)), 0.42)
    m.midi(ob * 4, 0.5, 45, 110, 1)

    # ------------------------------ melodies
    play(D1_A, 2, 0.30, bell=0.80)
    play(D1_C, 6, 0.30, bell=0.80)
    play(INTRO_END, 10, 0.28, bell=0.70)

    d1_plan = [(0, D1_A, 0.42, 0.0), (1, D1_B, 0.43, 0.0), (2, D1_C, 0.43, 0.14),
               (3, D1_A, 0.44, 0.0), (4, D1_B, 0.45, 0.22), (5, D1_C, 0.45, 0.14),
               (6, D1_B, 0.46, 0.24), (7, D1_A, 0.46, 0.16)]
    for ci, phr, g, sp in d1_plan:
        play(phr, 20 + ci * 4, g, bell=0.78, sparkle=sp)

    play(BRK_A, 52, 0.42, bell=0.85, sparkle=0.10)
    play(BRK_B, 56, 0.42, bell=0.80, sparkle=0.10)

    lift_plan = [(0, L2_A, 0.46, 0.16, 0.22), (1, L2_B, 0.47, 0.16, 0.26),
                 (2, L2_A, 0.48, 0.22, 0.28), (3, L2_B, 0.48, 0.22, 0.32)]
    for ci, phr, g, sp, oc in lift_plan:
        play(phr, 68 + ci * 4, g, bell=0.76, sparkle=sp, octave=oc)

    final_plan = [(0, F2_A, 0.48, 0.20, 0.30), (1, F2_B, 0.49, 0.20, 0.32),
                  (2, F2_A, 0.50, 0.24, 0.34), (3, F2_B, 0.50, 0.24, 0.34),
                  (4, F2_A, 0.51, 0.26, 0.36), (5, F2_B, 0.52, 0.26, 0.38)]
    for ci, phr, g, sp, oc in final_plan:
        play(phr, 84 + ci * 4, g, bell=0.74, sparkle=sp, octave=oc)

    play(OUTRO, 108, 0.40, bell=0.88, sparkle=0.08)

    for i, name in enumerate(("Am", "Dm", "Em", "Am", "Am", "Am", "Am", "Am")):
        c = CH[name]
        y = note(cache, ("pad", name, 1200), lambda c=c: pop.pad_saw(c["pad"], m.bar, cutoff=1200, attack=0.08, release=0.7))
        m.add("pad", 108 * m.bar + i * m.bar, y, 0.30 - 0.02 * i)
        for pn in c["pad"]:
            m.midi((108 + i) * 4, 4.0, pn, 72 - 2 * i, 2)
    return m


SPECS = {
    "calm": dict(stem=STEM, title=TITLE, fn=build_calm_storm,
                 gains=dict(kick=1.00, snare=2.1, hats=2.0, bass=2.22, arp=1.9, stab=1.4, pad=1.0, lead=1.0, bells=1.0, fx=0.95),
                 duck=dict(bass=0.22, arp=0.12, pad=0.12, stab=0.12, lead=0.05, bells=0.08),
                 send=dict(snare=0.10, arp=0.10, stab=0.12, pad=0.20, lead=0.16, bells=0.28, fx=0.14),
                 rms_db=-13.1, fade_out_s=2.4, tp_db=-0.85),
}


def build_all(out_dir="songs", only=None, verbose=True):
    m = build_calm_storm()
    spec = SPECS["calm"]
    mix, stems, stats = finish(m, spec["gains"], spec["duck"], spec["send"],
                               rms_db=spec.get("rms_db", -13.1), ceiling_db=spec.get("ceiling_db", -1.5),
                               tp_db=spec.get("tp_db", -0.85), fade_out_s=spec["fade_out_s"],
                               ir_kw=spec.get("ir_kw"), verbose=verbose, label=spec["title"])
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    wav = out_dir / f"{spec['stem']}.wav"
    sf.write(str(wav), mix.astype(np.float32), SR, subtype="PCM_24")
    mid = out_dir / f"{spec['stem']}.mid"
    write_midi(mid, m.ev, bpm=m.bpm)
    return [dict(name="calm", wav=wav, mid=mid, midi=mid, stats=stats, title=spec["title"],
                 bpm=int(m.bpm), bars=m.bars, notes=len(m.ev), duration_s=len(mix) / SR)]
