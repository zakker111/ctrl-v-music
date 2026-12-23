"""CTRL-V BANGERS: three fast, silly 16-bit chip songs, instrumental.

  1. PRESS PLAY   176 BPM, A minor, 52 bars (1:11)  arcade start-screen sugar rush
  2. STAY UP      184 BPM, E minor, 60 bars (1:18)  hardcore all-night bounce, v2
  3. STAY DRUNK   160 BPM, D minor, 52 bars (1:18)  limping drunk groove, wobble bass

Not too musical: short looping chip hooks (a 4-bar rhythm motive, played twice
with new pitches), big sub bass with a driven chip bite, odd drum patterns.
New voices live here: `arcade_bass`, `roll_bass`, `drunk_bass`, `drunk_lead`
and `boing`. STAY UP v2 also uses the UPLIFT hardcore voices: `power_stab`
(hardcore chord stab), `menace_bass` (dark growl riff) and `siren`, plus an
octave bass layer in the new `final` part. The mix and the master chain come
from module6 (`Mix`, `finish`).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from . import chip, dsp
from .dsp import SR
from .midi_export import write_midi
from .module6 import Mix, finish, note, secmap
from .wtf import sub_bass

MINOR = (0, 2, 3, 5, 7, 8, 10)


def _ch(root, notes):
    return dict(root=root, pad=[n - 12 for n in notes], arp=list(notes))


PRESS_CH = {
    "Am": _ch(33, [69, 72, 76, 81]),
    "F":  _ch(29, [65, 69, 72, 77]),
    "C":  _ch(36, [72, 76, 79, 84]),
    "G":  _ch(31, [67, 71, 74, 79]),
}
STAY_CH = {
    "Em": _ch(28, [64, 67, 71, 76]),
    "C":  _ch(36, [72, 76, 79, 84]),
    "G":  _ch(31, [67, 71, 74, 79]),
    "D":  _ch(26, [62, 66, 69, 74]),
}
DRUNK_CH = {
    "Dm": _ch(38, [62, 65, 69, 74]),
    "Bb": _ch(34, [70, 74, 77, 82]),
    "C":  _ch(36, [72, 76, 79, 84]),
    "A":  _ch(33, [69, 73, 76, 81]),
}


# ---------------------------------------------------------------- new voices

def arcade_bass(midi, dur, drive=2.8, grit=0.55):
    """Bright arcade bass: stacked pulses + octave pulse + sine sub + grit."""
    f = float(dsp.midi_to_hz(midi))
    n = int(dur * SR)
    t = np.arange(n) / SR
    sq = chip.pulse(f, n, duty=0.5) + 0.65 * chip.pulse(f, n, duty=0.125, phase=0.37)
    hi = chip.pulse(f * 2.0, n, duty=0.25, phase=0.11)
    sub = np.sin(2 * np.pi * f * t)
    env = dsp.adsr(n, a=0.002, d=0.06, s=0.80, r=min(0.025, dur * 0.3))
    raw = (0.50 * sq + 0.35 * hi + 0.85 * sub) * env
    y = np.tanh(drive * raw) / np.tanh(drive)
    snarl = dsp.bp(dsp.noise(n, 41), 1800.0, 5200.0, 2) * np.abs(sq) * env
    x = dsp.lp(y, 5600.0, 2) + grit * 0.45 * snarl
    x = dsp.hp(x, 28.0, 2)
    return dsp.normalize(dsp.fade_edges(x, 3.0), 0.92)


def roll_bass(midi, dur, drive=2.4, body=0.35):
    """Rolling 16th chip bass: pulse + FM edge + deep sine sub."""
    f = float(dsp.midi_to_hz(midi))
    n = int(dur * SR)
    t = np.arange(n) / SR
    sq = chip.pulse(f, n, duty=0.25) + 0.5 * chip.pulse(f, n, duty=0.5, phase=0.23)
    fmv = np.sin(2 * np.pi * f * t + 1.8 * np.exp(-t / 0.045) * np.sin(2 * np.pi * 2.0 * f * t))
    sub = np.sin(2 * np.pi * f * t)
    env = dsp.adsr(n, a=0.002, d=0.055, s=0.72, r=min(0.02, dur * 0.3))
    raw = (body * sq + 0.45 * fmv + 0.95 * sub) * env
    y = np.tanh(drive * raw) / np.tanh(drive)
    x = dsp.lp(dsp.hp(y, 28.0, 2), 4800.0, 2)
    return dsp.normalize(dsp.fade_edges(x, 3.0), 0.92)


def drunk_bass(midi, dur, wobble=0.035, rate=5.2, bend=-1.4, drive=2.6):
    """Lurching chip bass: slur into the note, then a slow pitch wobble."""
    f0 = float(dsp.midi_to_hz(midi))
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = f0 * (1.0 + wobble * np.sin(2 * np.pi * rate * t)) * (2.0 ** (bend / 12.0 * np.exp(-t / 0.05)))
    cyc = np.cumsum(f) / SR
    sq = chip.pulse_phase(cyc, f / SR, 0.5) + 0.55 * chip.pulse_phase(cyc, f / SR, 0.125)
    sub = np.sin(2 * np.pi * f0 * t)
    env = dsp.adsr(n, a=0.006, d=0.08, s=0.78, r=min(0.03, dur * 0.35))
    raw = (0.55 * sq + 0.25 * np.sin(2 * np.pi * f0 * t * 2.0) + 0.90 * sub) * env
    y = np.tanh(drive * raw) / np.tanh(drive)
    x = dsp.lp(dsp.hp(y, 28.0, 2), 5200.0, 2)
    return dsp.normalize(dsp.fade_edges(x, 3.0), 0.92)


def drunk_lead(midi, dur, bend=0.0, slide=0.055, vibrato=0.022, rate=6.5, duty=0.25):
    """Sloppy chip lead: slides into the pitch and sways with a slow vibrato."""
    f0 = float(dsp.midi_to_hz(midi))
    rel = 0.03
    n = int((dur + rel) * SR)
    t = np.arange(n) / SR
    f = f0 * (2.0 ** (bend / 12.0 * np.exp(-t / slide))) * (1.0 + vibrato * np.sin(2 * np.pi * rate * t + 0.5))
    cyc = np.cumsum(f) / SR
    body = chip.pulse_phase(cyc, f / SR, duty)
    env = dsp.adsr(n, a=0.003, d=0.06, s=0.70, r=rel)
    y = dsp.lp(body * env, 9000.0, 2)
    return dsp.normalize(dsp.fade_edges(y, 3.0), 0.9)


def boing(dur=0.45, f0=260.0, f1=90.0):
    """Spring 'boing' hit for the drunk beat."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = f1 + (f0 - f1) * np.exp(-t / 0.12) * (1.0 + 0.25 * np.sin(2 * np.pi * 18.0 * t))
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = (np.sin(ph) + 0.4 * np.sin(2 * ph)) * np.exp(-t / 0.18)
    a = int(0.002 * SR)
    x[:a] *= np.linspace(0.0, 1.0, a)
    return dsp.normalize(dsp.fade_edges(x, 4.0), 0.9)


# ---------------------------------------------------------------- hook writer

def _cycle(names, n):
    return [names[i % len(names)] for i in range(n)]


def _prog_press():
    cyc = ["Am", "F", "C", "G"]
    return (_cycle(cyc, 4) + _cycle(cyc, 8) + _cycle(cyc, 8) + _cycle(cyc, 8)
            + ["F", "F", "G", "G"] + _cycle(cyc, 8) + _cycle(cyc, 8) + ["Am", "F", "G", "Am"])


def _prog_stay():
    cyc = ["Em", "C", "G", "D"]
    return (_cycle(cyc, 4) + _cycle(cyc, 8) + _cycle(cyc, 8) + _cycle(cyc, 8)
            + ["C", "D", "Em", "Em"] + _cycle(cyc, 8) + _cycle(cyc, 8) + _cycle(cyc, 8)
            + ["Em", "C", "D", "Em"])


def _prog_drunk():
    cyc = ["Dm", "Bb", "C", "A"]
    return (_cycle(cyc, 4) + _cycle(cyc, 8) + _cycle(cyc, 8) + _cycle(cyc, 8)
            + ["Bb", "C", "Dm", "A"] + _cycle(cyc, 8) + _cycle(cyc, 8) + ["Dm", "Bb", "C", "Dm"])


PRESS_GATES = ["XxxxXxx.XxxxXxx.", "XxxxXxxxXxX.Xx..", "XxxXxxXxXxxXxxX.", "XxxxXxxxXxxxX.X."]
STAY_GATES = ["X.xX.xX.X.xX.xX.", "Xx.XxX.Xx.XxX.X.", "X.xX.xXxXx.X.xX.", "Xx.XxX.X.XxX.X.."]
DRUNK_GATES = ["X..xX..xX..xX.x.", "X..Xx..xX..xX..x", "X..xX..xX.X.xX..", "X.xX..xX..xX..X."]


def _rhythm(gates, max_steps=4):
    """16th-note gate strings -> (beat, dur, accent)."""
    out = []
    for bar, g in enumerate(gates):
        pos = [i for i, ch in enumerate(g) if ch in "xX"]
        for k, i in enumerate(pos):
            nxt = pos[k + 1] if k + 1 < len(pos) else 16
            steps = min(nxt - i, max_steps)
            out.append((bar * 4.0 + i * 0.25, steps * 0.25, g[i] == "X"))
    return out


def _melody(rhythm, chords, prog, start_bar, key_pc, lo, hi, seed):
    """Pitches for a motive: chord tones on strong slots, scale walk between."""
    rng = np.random.default_rng(seed)
    scale = {(key_pc + o) % 12 for o in MINOR}
    home = (lo + hi) // 2
    c0 = chords[prog[start_bar]]
    pool0 = [n for n in c0["arp"] if lo <= n <= hi] or [int(np.clip(c0["arp"][0], lo, hi))]
    prev = int(min(pool0, key=lambda n: abs(n - home)))
    direction = 1 if rng.random() < 0.5 else -1
    out = []
    for beat, dur, acc in rhythm:
        ch = chords[prog[start_bar + int(beat // 4.0)]]
        tones = {n % 12 for n in ch["arp"]}
        strong = acc or (beat % 1.0 == 0.0) or dur >= 0.5
        pool = [n for n in range(lo, hi + 1) if n % 12 in (tones if strong else (tones | scale))]
        if not pool:
            pool = [n for n in range(lo, hi + 1) if n % 12 in scale] or [prev]
        if not out:
            nn = min(pool, key=lambda n: abs(n - prev))
        else:
            if rng.random() < 0.25:
                direction = -direction
            prim = [n for n in pool if (n > prev if direction > 0 else n < prev)]
            other = [n for n in pool if (n < prev if direction > 0 else n > prev)]
            if not prim:
                prim, other = other, prim
                direction = -direction
            if not prim:
                nn = prev
            else:
                jump = 1 if rng.random() < 0.72 else 2
                nn = prim[min(jump, len(prim)) - 1]
        prev = int(nn)
        out.append((round(beat, 4), round(dur, 4), prev))
    return out


def _hook8(seed, chords, prog, start_bar, key_pc, lo, hi, gates, max_steps=4):
    """8-bar hook: the same 4-bar rhythm motive twice, new pitches each half."""
    r = _rhythm(gates, max_steps=max_steps)
    a = _melody(r, chords, prog, start_bar, key_pc, lo, hi, seed)
    b = _melody(r, chords, prog, start_bar + 4, key_pc, lo, hi, seed + 101)
    return a + [(round(t + 16.0, 4), d, n) for t, d, n in b]


# ================================================================ 1. PRESS PLAY

PRESS_BPM = 176
PRESS_BARS = 52


def build_press(spec=None):
    secs = [("intro", 4), ("drop1", 8), ("hook", 8), ("drop2", 8),
            ("break", 4), ("hook2", 8), ("drop3", 8), ("outro", 4)]
    at, bars = secmap(secs)
    m = Mix(bars, PRESS_BPM)
    spb, step = m.spb, m.step
    prog = _prog_press()
    chords = PRESS_CH
    hook_a = _hook8(1101, chords, prog, 4, 9, 69, 81, PRESS_GATES)
    hook_b = _hook8(1202, chords, prog, 12, 9, 72, 84, PRESS_GATES)
    cache = {}
    bang = 48
    KICK = chip.kick(duration=0.24, f_start=230.0, f_end=52.0, pitch_decay=0.028, amp_decay=0.10, drive=2.4, click=0.45)
    SN = chip.snare(0.17, seed=13)
    CLAP = dsp.clap(0.18, seed=31, tail=0.04)
    GHOST = chip.snare(0.10, seed=15)
    HAT, OHAT = chip.hat(), chip.hat(open_=True)
    CRASH = chip.crash(1.0, 0.25)
    TOM_H, TOM_M, TOM_L = chip.tom(132.0, 0.16), chip.tom(102.0, 0.18), chip.tom(78.0, 0.22)
    RISER = dsp.riser(m.bar)
    IMPACT = dsp.impact(1.6)
    COIN = chip.coin()
    BASS_A = [(0, 0, 1.0), (2, 0, 0.7), (3, 12, 0.9), (4, 0, 1.0), (6, 0, 0.7), (7, 7, 0.85),
              (8, 0, 1.0), (10, 12, 0.85), (11, 0, 0.7), (12, 0, 0.9), (14, 7, 0.85), (15, 12, 0.9)]
    BASS_B = [(0, 0, 1.0), (1, 0, 0.6), (2, 12, 0.9), (4, 0, 1.0), (5, 0, 0.6), (6, 7, 0.85),
              (8, 0, 1.0), (9, 0, 0.6), (10, 12, 0.9), (12, 0, 1.0), (13, 7, 0.85), (14, 12, 0.9), (15, 0, 0.7)]
    BASS_C = [(0, 0, 1.0), (2, 12, 0.85), (3, 0, 0.7), (4, 0, 0.9), (6, 7, 0.8), (7, 12, 0.9),
              (8, 0, 1.0), (10, 12, 0.85), (11, 0, 0.7), (12, 0, 0.9), (14, 12, 0.85), (15, 7, 0.85)]

    for bar in range(bars):
        sec, kbar, _slen = at[bar]
        ch = prog[bar]
        c = chords[ch]
        tb = bar * m.bar
        tn = c["arp"] + [c["arp"][0] + 12]
        rb = c["root"] + 12
        energy = sec in ("drop1", "hook", "drop2", "hook2", "drop3")
        lift = sec in ("hook", "hook2")

        if bar == bang:
            c0 = chords["Am"]
            m.kick(tb, KICK, 1.0)
            m.midi(bar * 4, 0.5, 36, 127, 10)
            m.add("snare", tb, SN, 0.95)
            m.add("snare", tb, CLAP, 0.6)
            m.add("fx", tb, CRASH, 0.7)
            m.add("fx", tb, IMPACT, 0.9)
            m.add("bass", tb, note(cache, ("endb",), lambda: arcade_bass(45, 1.3, drive=3.2, grit=0.8)), 0.62)
            m.add("stab", tb, note(cache, ("endch",), lambda c0=c0: chip.chord_note(c0["pad"] + [c0["pad"][0] + 12], 2.0, duty=0.25)), 0.40)
            m.add("lead", tb, note(cache, ("endl",), lambda: chip.lead_note(81, 1.6, duty=0.25, octave_layer=0.5)), 0.52)
            m.add("bells", tb, note(cache, ("endbell",), lambda: chip.bell_note(93, 1.3, ratio=3.5, index=2.2, decay=0.4)), 0.32)
            continue
        if bar > bang:
            if kbar == 1:
                m.kick(tb, KICK, 0.5)
                m.kick(tb + 8 * step, KICK, 0.4)
                y = note(cache, ("outch", ch), lambda c=c: chip.chord_note(c["pad"], m.bar, duty=0.25))
                m.add("pad", tb, y, 0.36)
                m.add("bass", tb, note(cache, ("outb", c["root"]), lambda q=c["root"]: sub_bass(q, 2.5 * spb)), 0.44)
                m.add("bells", tb, note(cache, ("outbell",), lambda: chip.bell_note(81, 1.6, ratio=3.5, index=2.2, decay=0.45)), 0.30)
            continue

        # ---- drums
        if energy:
            for s in (0, 4, 8, 12):
                m.kick(tb + s * step, KICK, 1.0)
                m.midi(bar * 4 + s / 4, 0.25, 36, 124, 10)
            if bar % 2 == 1:
                m.kick(tb + 14 * step, KICK, 0.66)
                m.midi(bar * 4 + 3.5, 0.2, 36, 108, 10)
            for s in (4, 12):
                m.add("snare", tb + s * step, SN, 0.86)
                m.add("snare", tb + s * step, CLAP, 0.50)
                m.midi(bar * 4 + s / 4, 0.25, 38, 118, 10)
            for s in (7, 15):
                m.add("snare", tb + s * step, GHOST, 0.24 if not lift else 0.30)
            for s in range(16):
                v = 0.40 if s % 4 == 0 else (0.28 if s % 2 == 0 else 0.16)
                m.add("hats", tb + s * step, HAT, v, pan=0.26 if s % 2 == 0 else -0.26)
            for s in (2, 6, 10, 14):
                m.add("hats", tb + s * step, OHAT, 0.26, pan=-0.22 if s % 4 == 2 else 0.22)
            if kbar % 4 == 3:
                for i, (s, tom) in enumerate(((12, TOM_H), (13, TOM_M), (14, TOM_L), (15, TOM_L))):
                    m.add("snare", tb + s * step, tom, 0.50 + 0.10 * i, pan=0.3 if i < 2 else -0.3)
                    m.midi(bar * 4 + s / 4, 0.2, 41 + i, 108, 10)
            if kbar == 0:
                m.add("fx", tb, CRASH, 0.50)
                m.midi(bar * 4, 0.5, 49, 106, 10)
        elif sec == "intro":
            for s in (0, 4, 8, 12):
                m.kick(tb + s * step, KICK, 0.72 if kbar < 2 else 0.90)
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.26 if s % 4 == 0 else 0.16, pan=0.2 if s % 4 == 0 else -0.2)
            if kbar == 3:
                for i, s in enumerate(range(16)):
                    m.add("snare", tb + s * step, GHOST, 0.16 + 0.03 * i)
                    m.midi(bar * 4 + s / 4, 0.15, 38, 84 + 3 * i, 10)
                m.add("fx", tb, RISER, 0.40)
        elif sec == "break":
            m.kick(tb, KICK, 0.90)
            m.kick(tb + 8 * step, KICK, 0.80)
            for s in (4, 12):
                m.add("snare", tb + s * step, SN, 0.80)
            if kbar >= 2:
                rng = range(8, 16) if kbar == 2 else range(16)
                for i, s in enumerate(rng):
                    m.add("snare", tb + s * step, GHOST, 0.18 + 0.03 * i + (0.10 if kbar == 3 else 0.0))
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.22 if s % 4 == 0 else 0.14)
            if kbar == 3:
                m.add("fx", tb, RISER, 0.44)

        # ---- arcade bass
        if energy:
            pat = BASS_A if sec in ("drop1", "drop3") else (BASS_B if sec == "drop2" else BASS_C)
            for s, off, g in pat:
                nn = rb + off
                dl = step * 1.7
                y = note(cache, ("ab", nn, round(dl, 3)), lambda q=nn, dd=dl: arcade_bass(q, dd))
                m.add("bass", tb + s * step, y, 0.72 * g)
                m.midi(bar * 4 + s / 4, 0.18, nn - 12, 108, 1)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.60)
            m.add("bass", tb + 8 * step, note(cache, ("sub", c["root"], 1.5), lambda q=c["root"]: sub_bass(q, 1.5 * spb)), 0.52)
        elif sec == "intro":
            if kbar < 2:
                m.add("bass", tb, note(cache, ("introb", rb), lambda q=rb: chip.fm_bass_note(q, 1.9 * spb)), 0.46)
            else:
                for s in (0, 8):
                    y = note(cache, ("ab", rb, round(step * 3.5, 3)), lambda q=rb: arcade_bass(q, step * 3.5, drive=2.2, grit=0.3))
                    m.add("bass", tb + s * step, y, 0.48)
        elif sec == "break":
            m.add("bass", tb, note(cache, ("brkb", rb), lambda q=rb: chip.fm_bass_note(q, 1.9 * spb)), 0.36)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.44)
            if kbar == 3:
                for s in (0, 4, 8, 12):
                    y = note(cache, ("ab", rb, round(step * 3.2, 3)), lambda q=rb: arcade_bass(q, step * 3.2, drive=2.2, grit=0.4))
                    m.add("bass", tb + s * step, y, 0.40)

        # ---- arp + chords
        if energy or sec == "break":
            g = 0.32 if sec in ("drop1", "drop2") else (0.36 if lift else (0.34 if sec == "drop3" else 0.24))
            arp = [0, 1, 2, 3, 2, 1, 2, 3, 0, 1, 2, 4, 3, 2, 1, 2]
            for s, idx in enumerate(arp):
                y = note(cache, ("arp", tn[idx]), lambda q=tn[idx]: chip.arp_note(q, step * 0.9, duty=0.125))
                v = 1.0 if s % 4 == 0 else (0.8 if s % 2 == 0 else 0.62)
                m.add("arp", tb + s * step, y, g * v, pan=0.32 if s % 2 == 0 else -0.32)
        if lift:
            for s in (2, 6, 10, 14):
                y = note(cache, ("skank", ch), lambda c=c: chip.chord_note(c["pad"], 0.18, duty=0.25))
                m.add("stab", tb + s * step, y, 0.42, pan=0.28 if s in (2, 10) else -0.28)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 96, 2)
        elif sec in ("drop1", "drop2", "drop3"):
            for s in (4, 12):
                y = note(cache, ("skank", ch), lambda c=c: chip.chord_note(c["pad"], 0.16, duty=0.125))
                m.add("stab", tb + s * step, y, 0.34, pan=0.22 if s == 4 else -0.22)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 92, 2)
        elif sec in ("intro", "break"):
            y = note(cache, ("pad", ch), lambda c=c: chip.chord_note(c["pad"], m.bar, duty=0.25))
            m.add("pad", tb, y, 0.24 if sec == "intro" else 0.28)

    # ---- hooks + shop-bell teasers
    def play(notes, b0, gain, layer=0.0, bell=0.0):
        for b, d, nn in notes:
            y = note(cache, ("ld", nn, round(d * spb, 4), layer), lambda q=nn, dd=d, ly=layer: chip.lead_note(q, dd * spb, duty=0.25, octave_layer=ly))
            m.add("lead", (b0 * 4 + b) * spb, y, gain)
            m.midi(b0 * 4 + b, d, nn, 106, 4)
            if bell:
                yb = note(cache, ("bl", nn + 12), lambda q=nn: chip.bell_note(q, 1.0, ratio=3.5, index=2.2, decay=0.4))
                m.add("bells", (b0 * 4 + b) * spb, yb, bell)

    play(hook_a, 4, 0.48)
    play(hook_b, 12, 0.50, bell=0.28)
    play(hook_a, 20, 0.50, layer=0.35)
    play(hook_b, 32, 0.52, layer=0.40, bell=0.30)
    play(hook_a, 40, 0.54, layer=0.50)
    # break: first half of hook B as soft bells
    for b, d, nn in hook_b:
        if b >= 16:
            continue
        y = note(cache, ("bl", nn), lambda q=nn: chip.bell_note(q, 1.1, ratio=3.5, index=2.2, decay=0.42))
        m.add("bells", (28 * 4 + b) * spb, y, 0.22)
        m.midi(28 * 4 + b, d, nn, 92, 5)
    # intro: coin blips + a short teaser of the hook
    for b0, bt in ((2, 0.0), (2, 2.0), (3, 1.0), (3, 3.0)):
        m.add("fx", (b0 * 4 + bt) * spb, COIN, 0.40, pan=0.15)
    for b, d, nn in hook_b:
        if b >= 8:
            continue
        y = note(cache, ("ld", nn, round(d * spb, 4), 0.0), lambda q=nn, dd=d: chip.lead_note(q, dd * spb, duty=0.25))
        m.add("lead", (2 * 4 + b) * spb, y, 0.26)
    return m


# ================================================================ 2. STAY UP

STAY_BPM = 184
STAY_BARS = 60
STAY_SECS = [("intro", 4), ("drop1", 8), ("hook", 8), ("drop2", 8), ("break", 4),
             ("hook2", 8), ("drop3", 8), ("final", 8), ("outro", 4)]


def build_stay(spec=None):
    from .uplift import MENACE, menace_bass, power_stab, siren
    at, bars = secmap(STAY_SECS)
    assert bars == STAY_BARS, bars
    m = Mix(bars, STAY_BPM)
    spb, step = m.spb, m.step
    prog = _prog_stay()
    assert len(prog) == bars, len(prog)
    chords = STAY_CH
    hook_a = _hook8(2101, chords, prog, 4, 4, 64, 79, STAY_GATES)
    hook_b = _hook8(2202, chords, prog, 12, 4, 67, 83, STAY_GATES)
    cache = {}
    bang = 56
    KICK = chip.kick(duration=0.28, f_start=215.0, f_end=46.0, pitch_decay=0.030, amp_decay=0.12, drive=2.8, click=0.44)
    SN = chip.snare(0.19, seed=19)
    CLAP = dsp.clap(0.20, seed=37, tail=0.05)
    HCLAP = dsp.clap(0.15, seed=61, tail=0.03)
    GHOST = chip.snare(0.11, seed=21)
    RIM = dsp.clap(0.06, seed=43, tail=0.012)
    HAT, OHAT = chip.hat(), chip.hat(open_=True)
    CRASH = chip.crash(1.0, 0.25)
    TOM_H, TOM_M, TOM_L = chip.tom(132.0, 0.16), chip.tom(102.0, 0.18), chip.tom(78.0, 0.22)
    RISER = dsp.riser(m.bar)
    IMPACT = dsp.impact(1.6)
    SIREN_LONG = siren(dur=2 * m.bar, f_start=220.0, f_end=920.0)
    SIREN_SHORT = siren(dur=m.bar, f_start=300.0, f_end=1200.0)
    # 16th roll: step, semitone offset above the bass root, gain
    ROLL_A = [(0, 0, 1.0), (1, 0, 0.62), (2, 12, 0.88), (3, 0, 0.62), (4, 0, 1.0), (5, 7, 0.80),
              (6, 0, 0.70), (7, 12, 0.86), (8, 0, 1.0), (9, 0, 0.62), (10, 12, 0.90), (11, 0, 0.62),
              (12, 7, 0.86), (13, 0, 0.70), (14, 12, 0.90), (15, 7, 0.82)]
    ROLL_B = [(0, 0, 1.0), (1, 12, 0.78), (2, 0, 0.66), (3, 0, 0.66), (4, 0, 1.0), (5, 0, 0.66),
              (6, 12, 0.88), (7, 7, 0.82), (8, 0, 1.0), (9, 12, 0.80), (10, 0, 0.66), (11, 0, 0.66),
              (12, 0, 0.96), (13, 7, 0.84), (14, 12, 0.90), (15, 0, 0.72)]

    for bar in range(bars):
        sec, kbar, _slen = at[bar]
        ch = prog[bar]
        c = chords[ch]
        tb = bar * m.bar
        tn = c["arp"] + [c["arp"][0] + 12]
        rb = c["root"] + 12
        energy = sec in ("drop1", "hook", "drop2", "hook2", "drop3", "final")
        lift = sec in ("hook", "hook2")
        hard = sec == "final"

        if bar == bang:
            c0 = chords["Em"]
            m.kick(tb, KICK, 1.0)
            m.midi(bar * 4, 0.5, 36, 127, 10)
            m.add("snare", tb, SN, 0.95)
            m.add("snare", tb, CLAP, 0.62)
            m.add("fx", tb, CRASH, 0.72)
            m.add("fx", tb, IMPACT, 0.9)
            m.add("fx", tb, SIREN_SHORT, 0.40)
            m.add("bass", tb, note(cache, ("endb",), lambda: roll_bass(40, 1.3, drive=3.2, body=0.6)), 0.66)
            m.add("bass", tb, note(cache, ("endmen",), lambda: menace_bass(40, 1.2)), 0.44)
            m.add("stab", tb, note(cache, ("endch",), lambda c0=c0: power_stab(c0["pad"] + [c0["pad"][0] + 12], 0.9)), 0.46)
            m.add("lead", tb, note(cache, ("endl",), lambda: chip.lead_note(76, 1.6, duty=0.25, octave_layer=0.5)), 0.54)
            m.add("bells", tb, note(cache, ("endbell",), lambda: chip.bell_note(88, 1.3, ratio=3.5, index=2.2, decay=0.4)), 0.32)
            continue
        if bar > bang:
            if kbar == 1:
                m.kick(tb, KICK, 0.55)
                m.kick(tb + 6 * step, KICK, 0.42)
                y = note(cache, ("outch", ch), lambda c=c: chip.chord_note(c["pad"], m.bar, duty=0.25))
                m.add("pad", tb, y, 0.36)
                m.add("bass", tb, note(cache, ("outb", c["root"]), lambda q=c["root"]: sub_bass(q, 2.5 * spb)), 0.44)
                m.add("bells", tb, note(cache, ("outbell",), lambda: chip.bell_note(76, 1.6, ratio=3.5, index=2.2, decay=0.45)), 0.30)
            continue

        # ---- drums: hardcore broken bounce
        if energy:
            kicks = (((0, 1.0), (3, 0.80), (4, 0.70), (6, 0.64), (8, 0.98), (11, 0.80), (14, 0.66)) if hard
                     else ((0, 1.0), (3, 0.78), (6, 0.62), (8, 0.96), (11, 0.78), (14, 0.60)))
            for s, v in kicks:
                m.kick(tb + s * step, KICK, v)
                m.midi(bar * 4 + s / 4, 0.22, 36, 122 if s in (0, 8) else 104, 10)
            for s in (4, 12):
                m.add("snare", tb + s * step, SN, 0.90)
                m.add("snare", tb + s * step, CLAP, 0.56 if (lift or hard) else 0.44)
                m.midi(bar * 4 + s / 4, 0.25, 38, 118, 10)
            for s in (7, 15):
                m.add("snare", tb + s * step, GHOST, 0.32 if (lift or hard) else 0.26)
            for s in (2, 10):
                m.add("hats", tb + s * step, RIM, 0.42, pan=0.18 if s == 2 else -0.18)
            for s in range(16):
                v = 0.40 if s % 4 == 0 else (0.28 if s % 2 == 0 else 0.15)
                m.add("hats", tb + s * step, HAT, v, pan=0.26 if s % 2 == 0 else -0.26)
            for s in ((5, 13) if (lift or hard) else (6, 14)):
                m.add("hats", tb + s * step, OHAT, 0.28 if hard else 0.26, pan=-0.24)
            if lift or hard:
                for s in (2, 6, 10, 14):
                    m.add("snare", tb + s * step, HCLAP, 0.30 if hard else 0.24, pan=0.24 if s in (2, 10) else -0.24)
            if kbar % 4 == 3 or (hard and kbar % 2 == 1):
                for i, (s, tom) in enumerate(((10, TOM_H), (13, TOM_M), (14, TOM_L), (15, TOM_L))):
                    m.add("snare", tb + s * step, tom, 0.48 + 0.10 * i, pan=0.3 if i < 2 else -0.3)
                    m.midi(bar * 4 + s / 4, 0.2, 41 + i, 106, 10)
            if kbar == 0:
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
                m.add("fx", tb, RISER, 0.48)
                m.add("fx", tb, SIREN_SHORT, 0.40)
        elif sec == "intro":
            for s, v in ((0, 0.72), (3, 0.55), (8, 0.70), (11, 0.55)):
                m.kick(tb + s * step, KICK, v if kbar < 2 else v + 0.15)
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.25 if s % 4 == 0 else 0.15, pan=0.2 if s % 4 == 0 else -0.2)
            if kbar == 3:
                for i, s in enumerate(range(16)):
                    m.add("snare", tb + s * step, GHOST, 0.15 + 0.03 * i)
                    m.midi(bar * 4 + s / 4, 0.15, 38, 84 + 3 * i, 10)
                m.add("fx", tb, RISER, 0.42)
        elif sec == "break":
            m.kick(tb, KICK, 0.88)
            m.kick(tb + 6 * step, KICK, 0.60)
            m.kick(tb + 10 * step, KICK, 0.72)
            m.add("snare", tb + 12 * step, SN, 0.78)
            if kbar >= 2:
                rng = range(8, 16) if kbar == 2 else range(16)
                for i, s in enumerate(rng):
                    m.add("snare", tb + s * step, GHOST, 0.17 + 0.03 * i + (0.10 if kbar == 3 else 0.0))
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.21 if s % 4 == 0 else 0.13)
            if kbar == 3:
                m.add("fx", tb, RISER, 0.44)

        # ---- rolling bass (+ octave layer in the final)
        if energy:
            pat = ROLL_A if sec in ("drop1", "hook") else ROLL_B
            for s, off, g in pat:
                nn = rb + off
                dl = step * 0.95
                y = note(cache, ("rb", nn, round(dl, 3)), lambda q=nn, dd=dl: roll_bass(q, dd))
                m.add("bass", tb + s * step, y, 0.74 * g, pan=0.06 if off == 12 else -0.06)
                m.midi(bar * 4 + s / 4, 0.16, nn - 12, 106, 1)
                if hard:
                    yh = note(cache, ("rbh", nn + 12, round(dl, 3)), lambda q=nn, dd=dl: roll_bass(q + 12, dd, body=0.2))
                    m.add("bass", tb + s * step, yh, 0.30 * g, pan=-0.10 if off else 0.10)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.64)
            m.add("bass", tb + 8 * step, note(cache, ("sub", c["root"], 1.5), lambda q=c["root"]: sub_bass(q, 1.5 * spb)), 0.56)
        elif sec == "intro":
            if kbar < 2:
                m.add("bass", tb, note(cache, ("introb", rb), lambda q=rb: chip.fm_bass_note(q, 1.9 * spb)), 0.46)
            else:
                for s in (0, 6, 8, 14):
                    y = note(cache, ("rb", rb, round(step * 2.5, 3)), lambda q=rb: roll_bass(q, step * 2.5, drive=2.0, body=0.3))
                    m.add("bass", tb + s * step, y, 0.48)
        elif sec == "break":
            m.add("bass", tb, note(cache, ("brkb", rb), lambda q=rb: chip.fm_bass_note(q, 1.9 * spb)), 0.36)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.46)
            if kbar == 3:
                for s in (0, 4, 8, 12):
                    y = note(cache, ("rb", rb, round(step * 2.5, 3)), lambda q=rb: roll_bass(q, step * 2.5, drive=2.2, body=0.4))
                    m.add("bass", tb + s * step, y, 0.42)

        # ---- menace growl (flat-2 + tritone): intro 2nd half and the break
        if (sec == "intro" and kbar >= 2) or sec == "break":
            mg = 0.40 if sec == "intro" else 0.46
            for s, off, g in MENACE:
                nn = rb + off
                dl = step * 1.4
                y = note(cache, ("mn", nn, round(dl, 3)), lambda q=nn, dd=dl: menace_bass(q, dd))
                m.add("bass", tb + s * step, y, mg * g, pan=-0.12 if off == 1 else 0.12)
                m.midi(bar * 4 + s / 4, 0.16, nn - 12, 100, 1)
            if sec == "intro" and kbar == 2:
                m.add("fx", tb, SIREN_LONG, 0.34)

        # ---- arp + hardcore power stabs
        if energy or sec == "break":
            g = 0.32 if sec in ("drop1", "drop2") else (0.36 if lift else (0.36 if hard else (0.34 if sec == "drop3" else 0.24)))
            arp = [0, 2, 1, 3, 2, 4, 3, 1, 0, 2, 1, 3, 4, 2, 3, 1]
            for s, idx in enumerate(arp):
                y = note(cache, ("arp", tn[idx]), lambda q=tn[idx]: chip.arp_note(q, step * 0.9, duty=0.125))
                v = 1.0 if s % 4 == 0 else (0.8 if s % 2 == 0 else 0.62)
                m.add("arp", tb + s * step, y, g * v, pan=-0.32 if s % 2 == 0 else 0.32)
                if hard:
                    yh = note(cache, ("arp", tn[idx] + 12), lambda q=tn[idx]: chip.arp_note(q + 12, step * 0.9, duty=0.125))
                    m.add("arp", tb + s * step, yh, 0.58 * g * v, pan=0.32 if s % 2 == 0 else -0.32)
        if lift or hard:
            for s in (2, 6, 10, 14):
                y = note(cache, ("pstab", ch), lambda c=c: power_stab(c["pad"] + [c["pad"][0] + 12], 0.20))
                m.add("stab", tb + s * step, y, 0.46 if hard else 0.42, pan=0.28 if s in (2, 10) else -0.28)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 96, 2)
        elif sec in ("drop1", "drop2", "drop3"):
            for s in (2, 10):
                y = note(cache, ("pstab", ch), lambda c=c: power_stab(c["pad"], 0.18, drive=2.0, cutoff=3400.0))
                m.add("stab", tb + s * step, y, 0.30, pan=0.22 if s == 2 else -0.22)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 92, 2)
        elif sec in ("intro", "break"):
            y = note(cache, ("pad", ch), lambda c=c: chip.chord_note(c["pad"], m.bar, duty=0.25))
            m.add("pad", tb, y, 0.24 if sec == "intro" else 0.28)

    # ---- hooks + night bells
    def play(notes, b0, gain, layer=0.0, bell=0.0, octave=False):
        for b, d, nn in notes:
            y = note(cache, ("ld", nn, round(d * spb, 4), layer, octave), lambda q=nn, dd=d, ly=layer: chip.lead_note(q, dd * spb, duty=0.25, octave_layer=ly))
            m.add("lead", (b0 * 4 + b) * spb, y, gain)
            m.midi(b0 * 4 + b, d, nn, 106, 4)
            if octave:
                y2 = note(cache, ("ld", nn + 12, round(d * spb, 4), 0.0, False), lambda q=nn, dd=d: chip.lead_note(q + 12, dd * spb, duty=0.125))
                m.add("lead", (b0 * 4 + b) * spb, y2, gain * 0.42)
            if bell:
                yb = note(cache, ("bl", nn + 12), lambda q=nn: chip.bell_note(q, 1.0, ratio=3.5, index=2.2, decay=0.4))
                m.add("bells", (b0 * 4 + b) * spb, yb, bell)

    play(hook_a, 4, 0.48)
    play(hook_b, 12, 0.52, bell=0.30)
    play(hook_a, 20, 0.52, layer=0.36, bell=0.14)
    play(hook_b, 32, 0.54, layer=0.42, bell=0.32)
    play(hook_a, 40, 0.56, layer=0.48, bell=0.20)
    play(hook_b, 48, 0.60, layer=0.52, bell=0.36, octave=True)   # final: +12 lead layer
    for b, d, nn in hook_b:
        if b >= 16:
            continue
        y = note(cache, ("blsoft", nn), lambda q=nn: chip.bell_note(q, 1.1, ratio=3.5, index=2.2, decay=0.42))
        m.add("bells", (28 * 4 + b) * spb, y, 0.22)
        m.midi(28 * 4 + b, d, nn, 92, 5)
    for b0, bt in ((1, 0.0), (1, 2.0), (3, 0.0), (3, 2.0)):
        y = note(cache, ("nb",), lambda: chip.bell_note(76, 1.4, ratio=2.0, index=1.6, decay=0.5))
        m.add("bells", (b0 * 4 + bt) * spb, y, 0.28)
    return m


# ================================================================ 3. STAY DRUNK

DRUNK_BPM = 160
DRUNK_BARS = 52


def build_drunk(spec=None):
    secs = [("intro", 4), ("drop1", 8), ("hook", 8), ("drop2", 8),
            ("break", 4), ("hook2", 8), ("drop3", 8), ("outro", 4)]
    at, bars = secmap(secs)
    m = Mix(bars, DRUNK_BPM)
    spb, step = m.spb, m.step
    prog = _prog_drunk()
    chords = DRUNK_CH
    hook_a = _hook8(3101, chords, prog, 4, 2, 62, 77, DRUNK_GATES)
    hook_b = _hook8(3202, chords, prog, 12, 2, 65, 81, DRUNK_GATES)
    cache = {}
    bang = 48
    KICK = chip.kick(duration=0.30, f_start=190.0, f_end=44.0, pitch_decay=0.040, amp_decay=0.135, drive=2.4, click=0.30)
    SN = chip.snare(0.19, seed=29)
    CLAP = dsp.clap(0.22, seed=47, tail=0.06)
    GHOST = chip.snare(0.11, seed=33)
    RIM = dsp.clap(0.07, seed=53, tail=0.015)
    HAT, OHAT = chip.hat(), chip.hat(open_=True)
    CRASH = chip.crash(1.0, 0.25)
    TOM_H, TOM_M, TOM_L = chip.tom(120.0, 0.18), chip.tom(92.0, 0.21), chip.tom(68.0, 0.26)
    RISER = dsp.riser(m.bar)
    IMPACT = dsp.impact(1.6)
    BOING = boing()
    # lurching bass: step, semitone offset, gain
    LURCH_A = [(0, 0, 1.0), (2, 0, 0.70), (3, 7, 0.86), (5, 0, 0.66), (6, 12, 0.90),
               (8, 0, 1.0), (10, 0, 0.70), (11, 10, 0.84), (13, 0, 0.66), (14, 7, 0.88), (15, 0, 0.72)]
    LURCH_B = [(0, 0, 1.0), (1, 12, 0.76), (3, 0, 0.70), (4, 7, 0.86), (6, 0, 0.90),
               (8, 12, 0.94), (9, 0, 0.66), (11, 7, 0.86), (12, 0, 0.90), (14, 10, 0.84), (15, 0, 0.70)]

    for bar in range(bars):
        sec, kbar, _slen = at[bar]
        ch = prog[bar]
        c = chords[ch]
        tb = bar * m.bar
        tn = c["arp"] + [c["arp"][0] + 12]
        rb = c["root"] + 12
        energy = sec in ("drop1", "hook", "drop2", "hook2", "drop3")
        lift = sec in ("hook", "hook2")

        if bar == bang:
            c0 = chords["Dm"]
            m.kick(tb, KICK, 1.0)
            m.midi(bar * 4, 0.5, 36, 127, 10)
            m.add("snare", tb, SN, 0.95)
            m.add("snare", tb, CLAP, 0.6)
            m.add("fx", tb, CRASH, 0.7)
            m.add("fx", tb, IMPACT, 0.9)
            m.add("bass", tb, note(cache, ("endb",), lambda: drunk_bass(38, 1.5, wobble=0.05, bend=-2.0, drive=3.0)), 0.64)
            m.add("stab", tb, note(cache, ("endch",), lambda c0=c0: chip.chord_note(c0["pad"] + [c0["pad"][0] + 12], 2.0, duty=0.25)), 0.40)
            m.add("lead", tb, note(cache, ("endl",), lambda: drunk_lead(74, 1.7, bend=-1.2)), 0.52)
            m.add("bells", tb, note(cache, ("endbell",), lambda: chip.bell_note(86, 1.3, ratio=3.5, index=2.2, decay=0.4)), 0.32)
            continue
        if bar > bang:
            if kbar == 1:
                m.kick(tb, KICK, 0.5)
                m.kick(tb + 3 * step, KICK, 0.4)
                m.kick(tb + 7 * step, KICK, 0.35)
                y = note(cache, ("outch", ch), lambda c=c: chip.chord_note(c["pad"], m.bar, duty=0.25))
                m.add("pad", tb, y, 0.36)
                m.add("bass", tb, note(cache, ("outb", c["root"]), lambda q=c["root"]: sub_bass(q, 2.5 * spb)), 0.44)
                m.add("bells", tb, note(cache, ("outbell",), lambda: chip.bell_note(74, 1.6, ratio=3.5, index=2.2, decay=0.45)), 0.30)
            continue

        # ---- drums: limping drunk groove, swung 16th hats
        if energy:
            for s, v in ((0, 1.0), (3, 0.70), (7, 0.58), (8, 0.94), (10, 0.74), (13, 0.60)):
                m.kick(tb + s * step, KICK, v)
                m.midi(bar * 4 + s / 4, 0.22, 36, 120 if s in (0, 8) else 102, 10)
            for s in (4, 12):
                m.add("snare", tb + s * step, SN, 0.88)
                m.add("snare", tb + s * step, CLAP, 0.54 if lift else 0.42)
                m.midi(bar * 4 + s / 4, 0.25, 38, 116, 10)
            m.add("snare", tb + 15 * step, GHOST, 0.28 if not lift else 0.34)
            for s in (2, 9):
                m.add("hats", tb + s * step, RIM, 0.40, pan=0.2 if s == 2 else -0.2)
            for s in range(16):
                v = 0.38 if s % 4 == 0 else (0.27 if s % 2 == 0 else 0.15)
                off = step * 0.30 if s % 2 == 1 else 0.0
                m.add("hats", tb + s * step + off, HAT, v, pan=0.26 if s % 2 == 0 else -0.26)
            for s in ((6, 14) if not lift else (2, 10)):
                m.add("hats", tb + s * step + step * 0.25, OHAT, 0.26, pan=-0.24)
            if kbar % 4 == 3:
                for i, (s, tom) in enumerate(((11, TOM_H), (12, TOM_M), (14, TOM_L), (15, TOM_L))):
                    m.add("snare", tb + s * step, tom, 0.46 + 0.10 * i, pan=0.3 if i < 2 else -0.3)
                    m.midi(bar * 4 + s / 4, 0.2, 41 + i, 104, 10)
            if kbar == 0:
                m.add("fx", tb, CRASH, 0.48)
                m.midi(bar * 4, 0.5, 49, 104, 10)
            if bar % 8 == 4 or (lift and kbar == 5):
                m.add("fx", tb + 12 * step, BOING, 0.30, pan=0.2)
        elif sec == "intro":
            for s, v in ((0, 0.72), (3, 0.52), (7, 0.44), (8, 0.68)):
                m.kick(tb + s * step, KICK, v if kbar < 2 else v + 0.14)
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step + (step * 0.3 if s % 4 == 2 else 0.0), HAT, 0.24 if s % 4 == 0 else 0.14, pan=0.2 if s % 4 == 0 else -0.2)
            if kbar == 3:
                for i, s in enumerate(range(16)):
                    m.add("snare", tb + s * step, GHOST, 0.15 + 0.03 * i)
                    m.midi(bar * 4 + s / 4, 0.15, 38, 84 + 3 * i, 10)
                m.add("fx", tb, RISER, 0.42)
            if kbar == 2:
                m.add("fx", tb + 8 * step, BOING, 0.34, pan=-0.15)
        elif sec == "break":
            m.kick(tb, KICK, 0.88)
            m.kick(tb + 3 * step, KICK, 0.58)
            m.kick(tb + 8 * step, KICK, 0.78)
            m.add("snare", tb + 12 * step, SN, 0.78)
            if kbar >= 2:
                rng = range(8, 16) if kbar == 2 else range(16)
                for i, s in enumerate(rng):
                    m.add("snare", tb + s * step, GHOST, 0.17 + 0.03 * i + (0.10 if kbar == 3 else 0.0))
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step + (step * 0.3 if s % 4 == 2 else 0.0), HAT, 0.21 if s % 4 == 0 else 0.13)
            if kbar == 3:
                m.add("fx", tb, RISER, 0.44)
            if kbar == 1:
                m.add("fx", tb + 10 * step, BOING, 0.30, pan=0.2)

        # ---- lurching drunk bass
        if energy:
            pat = LURCH_A if sec in ("drop1", "hook") else LURCH_B
            for s, off, g in pat:
                nn = rb + off
                dl = step * 1.8
                y = note(cache, ("db", nn, round(dl, 3)), lambda q=nn, dd=dl: drunk_bass(q, dd))
                m.add("bass", tb + s * step, y, 0.72 * g)
                m.midi(bar * 4 + s / 4, 0.18, nn - 12, 106, 1)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.62)
            m.add("bass", tb + 8 * step, note(cache, ("sub", c["root"], 1.5), lambda q=c["root"]: sub_bass(q, 1.5 * spb)), 0.52)
        elif sec == "intro":
            if kbar < 2:
                m.add("bass", tb, note(cache, ("introb", rb), lambda q=rb: chip.fm_bass_note(q, 1.9 * spb)), 0.46)
            else:
                for s in (0, 6, 10):
                    y = note(cache, ("db", rb, round(step * 3.0, 3)), lambda q=rb: drunk_bass(q, step * 3.0, wobble=0.04, bend=-1.0, drive=2.2))
                    m.add("bass", tb + s * step, y, 0.48)
        elif sec == "break":
            m.add("bass", tb, note(cache, ("brkb", rb), lambda q=rb: chip.fm_bass_note(q, 1.9 * spb)), 0.36)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.46)
            if kbar == 3:
                for s in (0, 4, 8, 12):
                    y = note(cache, ("db", rb, round(step * 3.0, 3)), lambda q=rb: drunk_bass(q, step * 3.0, wobble=0.05, bend=-1.2, drive=2.4))
                    m.add("bass", tb + s * step, y, 0.42)

        # ---- arp + chords (arp also swings a little)
        if energy or sec == "break":
            g = 0.31 if sec in ("drop1", "drop2") else (0.36 if lift else (0.34 if sec == "drop3" else 0.24))
            arp = [0, 3, 1, 2, 4, 1, 3, 2, 0, 3, 2, 1, 4, 2, 3, 0]
            for s, idx in enumerate(arp):
                off = step * 0.28 if s % 2 == 1 else 0.0
                y = note(cache, ("arp", tn[idx]), lambda q=tn[idx]: chip.arp_note(q, step * 0.9, duty=0.125))
                v = 1.0 if s % 4 == 0 else (0.8 if s % 2 == 0 else 0.62)
                m.add("arp", tb + s * step + off, y, g * v, pan=0.32 if s % 2 == 0 else -0.32)
        if lift:
            for s in (2, 6, 10, 14):
                y = note(cache, ("skank", ch), lambda c=c: chip.chord_note(c["pad"], 0.18, duty=0.25))
                m.add("stab", tb + s * step + step * 0.2, y, 0.42, pan=0.28 if s in (2, 10) else -0.28)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 96, 2)
        elif sec in ("drop1", "drop2", "drop3"):
            for s in (3, 11):
                y = note(cache, ("skank", ch), lambda c=c: chip.chord_note(c["pad"], 0.16, duty=0.125))
                m.add("stab", tb + s * step, y, 0.34, pan=0.22 if s == 3 else -0.22)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 92, 2)
        elif sec in ("intro", "break"):
            y = note(cache, ("pad", ch), lambda c=c: chip.chord_note(c["pad"], m.bar, duty=0.25))
            m.add("pad", tb, y, 0.24 if sec == "intro" else 0.28)

    # ---- sloppy hooks
    def play(notes, b0, gain, layer=0.0, bell=0.0):
        for i, (b, d, nn) in enumerate(notes):
            bend = -1.3 if i % 3 == 0 else (1.2 if i % 3 == 1 else 0.0)
            y = note(cache, ("ld", nn, round(d * spb, 4), bend), lambda q=nn, dd=d, bd=bend: drunk_lead(q, dd * spb, bend=bd))
            m.add("lead", (b0 * 4 + b) * spb, y, gain)
            m.midi(b0 * 4 + b, d, nn, 106, 4)
            if layer:
                y2 = note(cache, ("ld", nn + 12, round(d * spb, 4), -bend), lambda q=nn, dd=d, bd=-bend: drunk_lead(q, dd * spb, duty=0.125, bend=bd))
                m.add("lead", (b0 * 4 + b) * spb, y2, 0.26)
            if bell:
                yb = note(cache, ("bl", nn + 12), lambda q=nn: chip.bell_note(q, 1.0, ratio=3.5, index=2.2, decay=0.4))
                m.add("bells", (b0 * 4 + b) * spb, yb, bell)

    play(hook_a, 4, 0.48)
    play(hook_b, 12, 0.50, bell=0.28)
    play(hook_a, 20, 0.50, layer=0.30)
    play(hook_b, 32, 0.52, layer=0.34, bell=0.30)
    play(hook_a, 40, 0.54, layer=0.40)
    for b, d, nn in hook_b:
        if b >= 16:
            continue
        y = note(cache, ("bl", nn), lambda q=nn: chip.bell_note(q, 1.1, ratio=3.5, index=2.2, decay=0.42))
        m.add("bells", (28 * 4 + b) * spb, y, 0.22)
        m.midi(28 * 4 + b, d, nn, 92, 5)
    for b0, bt in ((2, 0.0), (2, 1.5), (3, 1.0), (3, 2.5)):
        m.add("fx", (b0 * 4 + bt) * spb, BOING, 0.34, pan=0.15 if b0 == 2 else -0.15)
    return m


# ================================================================ specs

SPECS = {
    "press": dict(stem="CTRL-V_PRESS_PLAY", title="PRESS PLAY", fn=build_press,
                  gains=dict(kick=0.98, snare=2.0, hats=2.0, bass=1.72, arp=1.9, stab=1.3, pad=1.0, lead=1.0, bells=1.0, fx=0.95),
                  duck=dict(bass=0.22, arp=0.12, pad=0.12, stab=0.12, lead=0.05, bells=0.08),
                  send=dict(snare=0.10, arp=0.10, stab=0.10, pad=0.22, lead=0.16, bells=0.26, fx=0.12),
                  rms_db=-14.0, fade_out_s=2.4, tp_db=-0.85),
    "stay": dict(stem="CTRL-V_STAY_UP", title="STAY UP", fn=build_stay,
                 gains=dict(kick=1.00, snare=2.1, hats=2.0, bass=2.05, arp=1.9, stab=1.4, pad=1.0, lead=1.0, bells=1.0, fx=0.95),
                 duck=dict(bass=0.22, arp=0.12, pad=0.12, stab=0.12, lead=0.05, bells=0.08),
                 send=dict(snare=0.10, arp=0.10, stab=0.12, pad=0.20, lead=0.16, bells=0.26, fx=0.14),
                 rms_db=-13.3, fade_out_s=2.4, tp_db=-0.85),
    "drunk": dict(stem="CTRL-V_STAY_DRUNK", title="STAY DRUNK", fn=build_drunk,
                  gains=dict(kick=1.00, snare=1.9, hats=2.0, bass=1.70, arp=1.9, stab=1.3, pad=1.0, lead=1.0, bells=1.0, fx=0.95),
                  duck=dict(bass=0.24, arp=0.12, pad=0.12, stab=0.12, lead=0.05, bells=0.08),
                  send=dict(snare=0.10, arp=0.10, stab=0.10, pad=0.22, lead=0.16, bells=0.26, fx=0.14),
                  rms_db=-13.7, fade_out_s=2.6, tp_db=-0.85),
}


def build_all(out_dir="songs", only=None, verbose=True):
    results = []
    for name, spec in SPECS.items():
        if only and name != only:
            continue
        m = spec["fn"](spec)
        mix, stems, stats = finish(m, spec["gains"], spec["duck"], spec["send"],
                                   rms_db=spec.get("rms_db", -14.3), ceiling_db=spec.get("ceiling_db", -1.5),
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
