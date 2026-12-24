"""CTRL-V UPLIFT: three fast, happy, hardcore 16-bit chip bangers, instrumental.

  1. SUNSHINE SPRITE   A major, 184 BPM, 60 bars (1:18)  sunny hardcore bounce
  2. PIXEL PARADE      B major, 178 BPM, 60 bars (1:21)  happy march hardcore anthem
  3. COMET RUSH        G major, 186 BPM, 60 bars (1:17)  fast space-chase hardcore

All songs are in major keys and use NEW chord loops (not used by any other
CTRL-V song):
  SUNSHINE SPRITE: A - E - F#m - D   (I - V - vi - IV)
  PIXEL PARADE:    B - G#m - E - F#  (I - vi - IV - V)
  COMET RUSH:      G - C - Em - D     (I - IV - vi - V)

New voices live here: `bounce_bass` (stacked pulses + sub with a fast pitch
pop up), `march_bass` (2-op FM body + square + deep sine sub), `comet_bass`
(pulse stack + FM sparkle + sub, flat scoop up into the note), `power_stab`
(hardcore detuned saw + pulse chord stab), `menace_bass` (dark ring-modulated
growl on the flat-2 and tritone) and `siren` (rising sweep). The mix and the
master chain come from module6 (`Mix`, `finish`). Lead hooks are written in
the major scale. Form for all: intro 4 | drop1 8 | hook 8 | drop2 8 |
break 4 | hook2 8 | drop3 8 | final 8 | outro 4 (bang at bar 56).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from . import chip, dsp
from .bangers import _rhythm
from .dsp import SR
from .midi_export import write_midi
from .module6 import Mix, finish, note, secmap
from .wtf import sub_bass

MAJOR = (0, 2, 4, 5, 7, 9, 11)
SECS = [("intro", 4), ("drop1", 8), ("hook", 8), ("drop2", 8), ("break", 4),
        ("hook2", 8), ("drop3", 8), ("final", 8), ("outro", 4)]
BARS = 60

# menace riff steps: (step, semitone offset above bass root, gain)
# 1 = flat-2, 6 = tritone: dark, sneering, but the hooks stay bright.
MENACE = [(0, 1, 1.0), (3, 6, 0.85), (4, 1, 0.90), (6, 1, 0.70),
          (8, 1, 1.0), (11, 6, 0.85), (12, 1, 0.90), (14, 6, 0.90)]


# ---------------------------------------------------------------- new voices

def bounce_bass(midi, dur, drive=2.8, pop=0.22, body=0.50):
    """Bouncy happy chip bass: pulse stack + sub with a fast pitch pop up."""
    f0 = float(dsp.midi_to_hz(midi))
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = f0 * (1.0 + pop * np.exp(-t / 0.014))
    cyc = np.cumsum(f) / SR
    sq = chip.pulse_phase(cyc, f / SR, 0.5) + 0.6 * chip.pulse_phase(cyc + 0.31, f / SR, 0.125)
    octv = np.sin(2 * np.pi * cyc * 2.0)
    sub = np.sin(2 * np.pi * f0 * t)
    env = dsp.adsr(n, a=0.002, d=0.06, s=0.78, r=min(0.025, dur * 0.3))
    raw = (body * sq + 0.30 * octv + 0.95 * sub) * env
    y = np.tanh(drive * raw) / np.tanh(drive)
    snarl = dsp.bp(dsp.noise(n, 51), 1500.0, 4500.0, 2) * np.abs(sq) * env
    x = dsp.lp(y, 5600.0, 2) + 0.40 * snarl
    x = dsp.hp(x, 28.0, 2)
    return dsp.normalize(dsp.fade_edges(x, 3.0), 0.92)


def march_bass(midi, dur, drive=2.7, body=0.55):
    """Parade chip bass: 2-op FM body + square + deep sine sub, hard attack."""
    f = float(dsp.midi_to_hz(midi))
    n = int(dur * SR)
    t = np.arange(n) / SR
    fmv = np.sin(2 * np.pi * f * t + 2.0 * np.exp(-t / 0.045) * np.sin(2 * np.pi * 2.0 * f * t))
    sq = chip.pulse(f, n, duty=0.25) + 0.5 * chip.pulse(f, n, duty=0.5, phase=0.23)
    sub = np.sin(2 * np.pi * f * t)
    env = dsp.adsr(n, a=0.002, d=0.06, s=0.76, r=min(0.022, dur * 0.3))
    raw = (body * sq + 0.5 * fmv + 0.92 * sub) * env
    y = np.tanh(drive * raw) / np.tanh(drive)
    x = dsp.lp(dsp.hp(y, 28.0, 2), 5200.0, 2)
    return dsp.normalize(dsp.fade_edges(x, 3.0), 0.92)


def power_stab(midis, dur=0.22, drive=2.4, detune=13.0, cutoff=4200.0):
    """Hardcore chord stab: detuned saw stack + pulse, driven and bright."""
    n = int(dur * SR)
    out = np.zeros(n)
    for i, m in enumerate(midis):
        f = float(dsp.midi_to_hz(m))
        for j, c in enumerate((-detune, 0.0, detune)):
            out += dsp.osc("saw", f, n, phase=((m * 7 + i * 13 + j * 29) % 100) / 100.0, detune_cents=c)
        out += 0.5 * chip.pulse(f, n, duty=0.25, phase=(i * 0.27) % 1.0)
    out /= (len(midis) * 3.5)
    env = dsp.pluck_env(n, attack=0.002, decay=max(dur * 0.55, 0.03))
    y = np.tanh(drive * out * env) / np.tanh(drive)
    x = dsp.lp_sweep(y, cutoff * 1.6, max(320.0, cutoff * 0.45), order=2)
    return dsp.normalize(dsp.fade_edges(x, 3.0), 0.92)


def menace_bass(midi, dur, drive=3.4, growl=0.60, seed=83):
    """Dark growly bass stab: detuned pulses ring-modulated, sub and noise."""
    f0 = float(dsp.midi_to_hz(midi))
    n = int(dur * SR)
    t = np.arange(n, dtype=float) / SR
    sq = chip.pulse(f0, n, duty=0.5) + 0.7 * chip.pulse(f0 * 1.007, n, duty=0.125, phase=0.2)
    ring = np.sin(2 * np.pi * f0 * 1.5 * t)          # tritone ring modulator
    sub = np.sin(2 * np.pi * f0 * t)
    nz = dsp.bp(dsp.noise(n, seed), 300.0, 1800.0, 2)
    env = dsp.adsr(n, a=0.003, d=0.07, s=0.72, r=min(0.03, dur * 0.35))
    raw = (0.45 * sq * (1.0 + growl * ring) + 0.55 * sub + growl * 0.35 * nz) * env
    y = np.tanh(drive * raw) / np.tanh(drive)
    x = dsp.hp(dsp.lp(y, 3600.0, 2), 28.0, 2)
    return dsp.normalize(dsp.fade_edges(x, 3.0), 0.92)


def comet_bass(midi, dur, drive=2.8, scoop=0.10, body=0.50):
    """Space-chase chip bass: pulse stack + FM spark + sub, scoops up to pitch."""
    f0 = float(dsp.midi_to_hz(midi))
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = f0 * (1.0 - scoop * np.exp(-t / 0.020))
    cyc = np.cumsum(f) / SR
    sq = chip.pulse_phase(cyc, f / SR, 0.5) + 0.55 * chip.pulse_phase(cyc + 0.27, f / SR, 0.25)
    fmv = np.sin(2 * np.pi * f0 * t + 1.6 * np.exp(-t / 0.050) * np.sin(2 * np.pi * 2.0 * f0 * t))
    sub = np.sin(2 * np.pi * f0 * t)
    env = dsp.adsr(n, a=0.002, d=0.06, s=0.78, r=min(0.025, dur * 0.3))
    raw = (body * sq + 0.35 * fmv + 0.95 * sub) * env
    y = np.tanh(drive * raw) / np.tanh(drive)
    snarl = dsp.bp(dsp.noise(n, 67), 1600.0, 4600.0, 2) * np.abs(sq) * env
    x = dsp.lp(y, 5400.0, 2) + 0.40 * snarl
    x = dsp.hp(x, 28.0, 2)
    return dsp.normalize(dsp.fade_edges(x, 3.0), 0.92)


def siren(dur=1.6, f_start=260.0, f_end=1100.0, wobble=0.5):
    """Menacing rising pulse siren with a little wobble."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = f_start * (f_end / f_start) ** np.clip(t / dur, 0.0, 1.0)
    f = f * (2.0 ** (wobble / 12.0 * np.sin(2 * np.pi * 2.2 * t)))
    cyc = np.cumsum(f) / SR
    x = chip.pulse_phase(cyc, f / SR, 0.25) + 0.4 * np.sin(2 * np.pi * cyc * 0.5)
    env = np.sin(np.linspace(0.0, np.pi, n)) ** 0.7
    return dsp.normalize(dsp.fade_edges(dsp.lp(x * env, 4500.0, 2), 6.0), 0.85)


# ---------------------------------------------------------------- hook writer (major)

def _melody(rhythm, chords, prog, start_bar, key_pc, lo, hi, seed):
    """Pitches for a motive: chord tones on strong slots, major scale walk between."""
    rng = np.random.default_rng(seed)
    scale = {(key_pc + o) % 12 for o in MAJOR}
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


def _hook8(seed, chords, prog, start_bar, key_pc, lo, hi, gates, max_steps=2):
    """8-bar hook: the same 4-bar rhythm motive twice, new pitches each half."""
    r = _rhythm(gates, max_steps=max_steps)
    a = _melody(r, chords, prog, start_bar, key_pc, lo, hi, seed)
    b = _melody(r, chords, prog, start_bar + 4, key_pc, lo, hi, seed + 101)
    return a + [(round(t + 16.0, 4), d, n) for t, d, n in b]


# ================================================================ 1. SUNSHINE SPRITE
# A major, 184 BPM, 60 bars = 78.26 s. Sunny hardcore bounce.

SUN_BPM = 184
SUN_BARS = BARS

SUN_CH = {
    "A":   dict(root=33, pad=[57, 61, 64, 69], arp=[69, 73, 76, 81]),   # A3 C#4 E4 A4
    "E":   dict(root=28, pad=[56, 59, 64, 68], arp=[68, 71, 76, 80]),   # G#3 B3 E4 G#4
    "F#m": dict(root=30, pad=[54, 57, 61, 66], arp=[66, 69, 73, 78]),   # F#3 A3 C#4 F#4
    "D":   dict(root=26, pad=[50, 57, 62, 66], arp=[62, 66, 69, 74]),   # D3 A3 D4 F#4
}

# busy, bouncy 16th gates: the hook notes are short and snappy
SUN_GATES = ["XxxXxxXxXxxXxxX.", "XxXxXxX.XxXxXxX.", "XxxXxXx.XxxXxXx.", "XxX.XxXxXxX.XxX."]

# bounce-bass steps: (step, semitone offset above bass root, gain)
SUN_A = [(0, 0, 1.0), (2, 12, 0.86), (3, 0, 0.66), (4, 0, 1.0), (6, 7, 0.82), (7, 0, 0.66),
         (8, 0, 1.0), (10, 12, 0.86), (11, 0, 0.66), (12, 0, 0.92), (14, 7, 0.84), (15, 12, 0.86)]
SUN_B = [(0, 0, 1.0), (1, 0, 0.62), (2, 12, 0.86), (4, 0, 1.0), (6, 0, 0.68), (7, 12, 0.84),
         (8, 0, 1.0), (9, 7, 0.78), (10, 0, 0.68), (12, 12, 0.88), (13, 0, 0.64), (14, 7, 0.82), (15, 12, 0.86)]
SUN_C = [(0, 0, 1.0), (2, 12, 0.86), (3, 0, 0.68), (4, 7, 0.82), (5, 0, 0.66), (6, 12, 0.86),
         (8, 0, 1.0), (10, 12, 0.86), (11, 0, 0.68), (12, 7, 0.84), (13, 0, 0.64), (14, 12, 0.86), (15, 0, 0.70)]


def _prog_sun():
    cyc = ["A", "E", "F#m", "D"]
    out = []
    for name, nbar in SECS:
        if name == "break":
            out += ["D", "E", "F#m", "A"]
        elif name == "outro":
            out += ["A", "E", "A", "A"]
        else:
            out += [cyc[i % 4] for i in range(nbar)]
    return out


def build_sun(spec=None):
    at, bars = secmap(SECS)
    assert bars == SUN_BARS, bars
    m = Mix(bars, SUN_BPM)
    spb, step = m.spb, m.step
    prog = _prog_sun()
    assert len(prog) == bars, len(prog)
    chords = SUN_CH
    hook_a = _hook8(5101, chords, prog, 4, 9, 69, 81, SUN_GATES)
    hook_b = _hook8(5303, chords, prog, 12, 9, 72, 85, SUN_GATES)
    cache = {}
    bang = 56
    KICK = chip.kick(duration=0.25, f_start=245.0, f_end=48.0, pitch_decay=0.026, amp_decay=0.10, drive=2.9, click=0.52)
    SN = chip.snare(0.17, seed=13)
    CLAP = dsp.clap(0.19, seed=31, tail=0.04)
    HCLAP = dsp.clap(0.15, seed=57, tail=0.03)
    GHOST = chip.snare(0.10, seed=15)
    HAT, OHAT = chip.hat(), chip.hat(open_=True)
    CRASH = chip.crash(1.0, 0.25)
    TOM_H, TOM_M, TOM_L = chip.tom(138.0, 0.15), chip.tom(106.0, 0.17), chip.tom(80.0, 0.21)
    RISER = dsp.riser(m.bar)
    IMPACT = dsp.impact(1.6)
    COIN = chip.coin()
    SIREN_LONG = siren(dur=2 * m.bar, f_start=220.0, f_end=900.0)
    SIREN_SHORT = siren(dur=m.bar, f_start=300.0, f_end=1200.0)
    ARP = [0, 1, 2, 3, 2, 1, 2, 3, 0, 1, 2, 4, 3, 2, 1, 2]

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
            c0 = chords["A"]
            m.kick(tb, KICK, 1.0)
            m.midi(bar * 4, 0.5, 36, 127, 10)
            m.add("snare", tb, SN, 0.95)
            m.add("snare", tb, CLAP, 0.65)
            m.add("fx", tb, CRASH, 0.74)
            m.add("fx", tb, IMPACT, 0.9)
            m.add("fx", tb, COIN, 0.50)
            m.add("fx", tb, SIREN_SHORT, 0.40)
            m.add("bass", tb, note(cache, ("endb",), lambda: bounce_bass(45, 1.4, drive=3.2)), 0.66)
            m.add("bass", tb, note(cache, ("endmen",), lambda: menace_bass(45, 1.2)), 0.44)
            m.add("stab", tb, note(cache, ("endch",), lambda c0=c0: power_stab(c0["pad"] + [c0["pad"][0] + 12], 0.9)), 0.46)
            m.add("lead", tb, note(cache, ("endl",), lambda: chip.lead_note(88, 1.7, duty=0.25, octave_layer=0.5)), 0.54)
            m.add("bells", tb, note(cache, ("endbell",), lambda: chip.bell_note(100, 1.4, ratio=3.5, index=2.2, decay=0.42)), 0.34)
            continue
        if bar > bang:
            if kbar == 1:
                m.kick(tb, KICK, 0.55)
                m.kick(tb + 8 * step, KICK, 0.42)
                y = note(cache, ("outch", ch), lambda c=c: chip.chord_note(c["pad"], m.bar, duty=0.25))
                m.add("pad", tb, y, 0.38)
                m.add("bass", tb, note(cache, ("outb", c["root"]), lambda q=c["root"]: sub_bass(q, 2.5 * spb)), 0.46)
                m.add("bells", tb, note(cache, ("outbell",), lambda: chip.bell_note(81, 1.6, ratio=3.5, index=2.2, decay=0.45)), 0.30)
            continue

        # ---- drums: hardcore happy bounce
        if energy:
            for s in (0, 4, 8, 12):
                m.kick(tb + s * step, KICK, 1.0)
                m.midi(bar * 4 + s / 4, 0.24, 36, 124, 10)
            if bar % 2 == 1 or hard:
                m.kick(tb + 14 * step, KICK, 0.76 if hard else 0.66)
                m.midi(bar * 4 + 3.5, 0.2, 36, 108, 10)
            for s in (4, 12):
                m.add("snare", tb + s * step, SN, 0.90)
                m.add("snare", tb + s * step, CLAP, 0.56 if (lift or hard) else 0.46)
                m.midi(bar * 4 + s / 4, 0.24, 38, 118, 10)
            for s in (7, 15):
                m.add("snare", tb + s * step, GHOST, 0.30 if (lift or hard) else 0.24)
            for s in range(16):
                v = 0.40 if s % 4 == 0 else (0.28 if s % 2 == 0 else 0.16)
                m.add("hats", tb + s * step, HAT, v, pan=0.26 if s % 2 == 0 else -0.26)
            for s in (2, 6, 10, 14):
                m.add("hats", tb + s * step, OHAT, 0.28 if hard else 0.26, pan=-0.22 if s % 4 == 2 else 0.22)
            if lift or hard:
                # hardcore offbeat handclap layer
                for s in (2, 6, 10, 14):
                    m.add("snare", tb + s * step, HCLAP, 0.30 if hard else 0.24, pan=0.24 if s in (2, 10) else -0.24)
            if kbar % 4 == 3 or (hard and kbar % 2 == 1):
                for i, (s, tom) in enumerate(((12, TOM_H), (13, TOM_M), (14, TOM_L), (15, TOM_L))):
                    m.add("snare", tb + s * step, tom, 0.52 + 0.10 * i, pan=0.3 if i < 2 else -0.3)
                    m.midi(bar * 4 + s / 4, 0.2, 41 + i, 108, 10)
            if kbar == 0:
                m.add("fx", tb, CRASH, 0.52)
                m.midi(bar * 4, 0.5, 49, 106, 10)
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
            for s in (0, 4, 8, 12):
                m.kick(tb + s * step, KICK, 0.74 if kbar < 2 else 0.92)
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.26 if s % 4 == 0 else 0.16, pan=0.2 if s % 4 == 0 else -0.2)
            if kbar == 3:
                for i, s in enumerate(range(16)):
                    m.add("snare", tb + s * step, GHOST, 0.16 + 0.03 * i)
                    m.midi(bar * 4 + s / 4, 0.15, 38, 84 + 3 * i, 10)
                m.add("fx", tb, RISER, 0.42)
        elif sec == "break":
            m.kick(tb, KICK, 0.90)
            m.kick(tb + 8 * step, KICK, 0.80)
            for s in (4, 12):
                m.add("snare", tb + s * step, SN, 0.84)
                m.add("snare", tb + s * step, CLAP, 0.44)
            if kbar == 2:
                for i, s in enumerate(range(8, 16)):
                    m.add("snare", tb + s * step, GHOST, 0.18 + 0.03 * i)
            if kbar == 3:
                for i, s in enumerate(range(16)):
                    m.add("snare", tb + s * step, GHOST, 0.20 + 0.035 * i)
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.22 if s % 4 == 0 else 0.14)
            if kbar == 3:
                m.add("fx", tb, RISER, 0.46)

        # ---- bouncing bass
        if energy:
            pat = SUN_A if sec in ("drop1", "drop3") else (SUN_B if sec in ("hook", "hook2", "final") else SUN_C)
            for s, off, g in pat:
                nn = rb + off
                dl = step * 1.7
                y = note(cache, ("bb", nn, round(dl, 3)), lambda q=nn, dd=dl: bounce_bass(q, dd))
                m.add("bass", tb + s * step, y, 0.74 * g)
                m.midi(bar * 4 + s / 4, 0.18, nn - 12, 108, 1)
                if hard:
                    yh = note(cache, ("bbh", nn + 12, round(dl, 3)), lambda q=nn, dd=dl: bounce_bass(q + 12, dd, pop=0.14))
                    m.add("bass", tb + s * step, yh, 0.30 * g, pan=0.10 if off else -0.10)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.64)
            m.add("bass", tb + 8 * step, note(cache, ("sub", c["root"], 1.5), lambda q=c["root"]: sub_bass(q, 1.5 * spb)), 0.58)
        elif sec == "intro":
            if kbar < 2:
                m.add("bass", tb, note(cache, ("introb", rb), lambda q=rb: chip.fm_bass_note(q, 1.9 * spb)), 0.46)
            else:
                for s in (0, 8):
                    y = note(cache, ("bb", rb, round(step * 3.5, 3)), lambda q=rb: bounce_bass(q, step * 3.5, drive=2.4, pop=0.15))
                    m.add("bass", tb + s * step, y, 0.48)
        elif sec == "break":
            m.add("bass", tb, note(cache, ("brkb", rb), lambda q=rb: chip.fm_bass_note(q, 1.9 * spb)), 0.36)
            for s, off, g in SUN_A:
                nn = rb + off
                y = note(cache, ("bb", nn, round(step * 1.5, 3)), lambda q=nn: bounce_bass(q, step * 1.5, drive=2.4))
                m.add("bass", tb + s * step, y, 0.50 * g)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.46)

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

        # ---- arp + chords
        if energy or sec == "break":
            g = 0.32 if sec in ("drop1", "drop2") else (0.36 if lift else (0.36 if hard else (0.34 if sec == "drop3" else 0.24)))
            for s, idx in enumerate(ARP):
                y = note(cache, ("arp", tn[idx]), lambda q=tn[idx]: chip.arp_note(q, step * 0.9, duty=0.125))
                v = 1.0 if s % 4 == 0 else (0.8 if s % 2 == 0 else 0.62)
                m.add("arp", tb + s * step, y, g * v, pan=0.32 if s % 2 == 0 else -0.32)
                if hard:
                    yh = note(cache, ("arp", tn[idx] + 12), lambda q=tn[idx]: chip.arp_note(q + 12, step * 0.9, duty=0.125))
                    m.add("arp", tb + s * step, yh, 0.58 * g * v, pan=-0.32 if s % 2 == 0 else 0.32)
        if lift or hard:
            for s in (2, 6, 10, 14):
                y = note(cache, ("pstab", ch), lambda c=c: power_stab(c["pad"] + [c["pad"][0] + 12], 0.20))
                m.add("stab", tb + s * step, y, 0.46 if hard else 0.42, pan=0.28 if s in (2, 10) else -0.28)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 96, 2)
            # sunny sparkle bell on the chord top, every beat
            sb = min(c["arp"][3] + 12, 98)
            for bt in (0.0, 1.0, 2.0, 3.0):
                yb = note(cache, ("spark", sb + bt), lambda q=sb + bt: chip.bell_note(q, 0.8, ratio=3.5, index=2.1, decay=0.34))
                m.add("bells", tb + bt * spb, yb, 0.26 if bt in (0.0, 2.0) else 0.20, pan=0.22 if bt in (0.0, 2.0) else -0.22)
        elif sec in ("drop1", "drop2", "drop3"):
            for s in (4, 12):
                y = note(cache, ("pstab", ch), lambda c=c: power_stab(c["pad"], 0.18, drive=2.0, cutoff=3400.0))
                m.add("stab", tb + s * step, y, 0.30, pan=0.22 if s == 4 else -0.22)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 92, 2)
        elif sec in ("intro", "break"):
            y = note(cache, ("pad", ch), lambda c=c: chip.chord_note(c["pad"], m.bar, duty=0.25))
            m.add("pad", tb, y, 0.24 if sec == "intro" else 0.28)

    # ---- hooks + shop-bell teasers
    def play(notes, b0, gain, layer=0.0, bell=0.0, octave=False):
        for b, d, nn in notes:
            y = note(cache, ("ld", nn, round(d * spb, 4), layer, octave), lambda q=nn, dd=d, ly=layer: chip.lead_note(q, dd * spb, duty=0.25, octave_layer=ly))
            m.add("lead", (b0 * 4 + b) * spb, y, gain)
            m.midi(b0 * 4 + b, d, nn, 106, 4)
            if octave:
                y2 = note(cache, ("ld", nn + 12, round(d * spb, 4), 0.0, False), lambda q=nn, dd=d: chip.lead_note(q + 12, dd * spb, duty=0.125))
                m.add("lead", (b0 * 4 + b) * spb, y2, gain * 0.42)
            if bell:
                yb = note(cache, ("bl", nn + 12), lambda q=nn: chip.bell_note(q + 12, 1.0, ratio=3.5, index=2.2, decay=0.4))
                m.add("bells", (b0 * 4 + b) * spb, yb, bell)

    play(hook_a, 4, 0.48)
    play(hook_b, 12, 0.52, bell=0.30)
    play(hook_a, 20, 0.52, layer=0.36, bell=0.14)
    play(hook_b, 32, 0.54, layer=0.42, bell=0.32)
    play(hook_a, 40, 0.56, layer=0.48, bell=0.20)
    play(hook_b, 48, 0.60, layer=0.52, bell=0.36, octave=True)   # final: +12 lead layer
    # break: first half of hook B as soft bells
    for b, d, nn in hook_b:
        if b >= 16:
            continue
        y = note(cache, ("blsoft", nn), lambda q=nn: chip.bell_note(q, 1.1, ratio=3.5, index=2.2, decay=0.42))
        m.add("bells", (28 * 4 + b) * spb, y, 0.22)
        m.midi(28 * 4 + b, d, nn, 92, 5)
    # intro: coin blips + a short teaser of the hook
    for b0, bt in ((2, 0.0), (2, 2.0), (3, 1.0), (3, 3.0)):
        m.add("fx", (b0 * 4 + bt) * spb, COIN, 0.40, pan=0.15)
    for b, d, nn in hook_b:
        if b >= 8:
            continue
        y = note(cache, ("ld", nn, round(d * spb, 4), 0.0, False), lambda q=nn, dd=d: chip.lead_note(q, dd * spb, duty=0.25))
        m.add("lead", (2 * 4 + b) * spb, y, 0.26)
    return m


# ================================================================ 2. PIXEL PARADE
# B major, 178 BPM, 60 bars = 80.90 s. Happy march hardcore anthem.

PAR_BPM = 178
PAR_BARS = BARS

PAR_CH = {
    "B":   dict(root=35, pad=[59, 63, 66, 71], arp=[71, 75, 78, 83]),   # B3 D#4 F#4 B4
    "G#m": dict(root=32, pad=[56, 59, 63, 68], arp=[68, 71, 75, 80]),   # G#3 B3 D#4 G#4
    "E":   dict(root=28, pad=[52, 59, 64, 68], arp=[64, 68, 71, 76]),   # E3 B3 E4 G#4
    "F#":  dict(root=30, pad=[54, 58, 61, 66], arp=[66, 70, 73, 78]),   # F#3 A#3 C#4 F#4
}

# stomp-march 16th gates
PAR_GATES = ["XxXxXxXxXxXxXxXx", "XxxXxxXxXxXxX.X.", "XxXxXxX.XxXxXxX.", "XxxXxXxXxxXxXxX."]

# march-bass steps: (step, semitone offset above bass root, gain)
PAR_A = [(0, 0, 1.0), (2, 0, 0.70), (3, 12, 0.86), (4, 0, 1.0), (6, 7, 0.82), (7, 12, 0.86),
         (8, 0, 1.0), (10, 0, 0.70), (11, 12, 0.86), (12, 0, 0.94), (14, 7, 0.82), (15, 12, 0.86)]
PAR_B = [(0, 0, 1.0), (1, 12, 0.78), (2, 0, 0.70), (4, 0, 1.0), (6, 12, 0.86), (7, 0, 0.68),
         (8, 0, 1.0), (10, 7, 0.82), (11, 12, 0.86), (12, 0, 0.94), (13, 0, 0.64), (14, 12, 0.86), (15, 7, 0.82)]
PAR_C = [(0, 0, 1.0), (2, 12, 0.86), (4, 0, 1.0), (5, 0, 0.66), (6, 7, 0.82), (7, 12, 0.86),
         (8, 0, 1.0), (10, 12, 0.86), (11, 0, 0.68), (12, 0, 0.94), (14, 12, 0.86), (15, 0, 0.70)]


def _prog_par():
    cyc = ["B", "G#m", "E", "F#"]
    out = []
    for name, nbar in SECS:
        if name == "break":
            out += ["E", "F#", "G#m", "B"]
        elif name == "outro":
            out += ["B", "F#", "B", "B"]
        else:
            out += [cyc[i % 4] for i in range(nbar)]
    return out


def build_par(spec=None):
    at, bars = secmap(SECS)
    assert bars == PAR_BARS, bars
    m = Mix(bars, PAR_BPM)
    spb, step = m.spb, m.step
    prog = _prog_par()
    assert len(prog) == bars, len(prog)
    chords = PAR_CH
    hook_a = _hook8(6101, chords, prog, 4, 11, 71, 83, PAR_GATES)
    hook_b = _hook8(6303, chords, prog, 12, 11, 74, 87, PAR_GATES)
    cache = {}
    bang = 56
    KICK = chip.kick(duration=0.27, f_start=220.0, f_end=46.0, pitch_decay=0.029, amp_decay=0.11, drive=2.8, click=0.46)
    SN = chip.snare(0.19, seed=23)
    CLAP = dsp.clap(0.21, seed=39, tail=0.05)
    HCLAP = dsp.clap(0.16, seed=59, tail=0.03)
    GHOST = chip.snare(0.11, seed=27)
    RIM = dsp.clap(0.06, seed=45, tail=0.012)
    HAT, OHAT = chip.hat(), chip.hat(open_=True)
    CRASH = chip.crash(1.0, 0.25)
    TOM_H, TOM_M, TOM_L = chip.tom(132.0, 0.16), chip.tom(102.0, 0.18), chip.tom(78.0, 0.22)
    RISER = dsp.riser(m.bar)
    IMPACT = dsp.impact(1.6)
    COIN = chip.coin()
    SIREN_LONG = siren(dur=2 * m.bar, f_start=210.0, f_end=880.0)
    SIREN_SHORT = siren(dur=m.bar, f_start=290.0, f_end=1160.0)
    ARP = [0, 2, 1, 3, 2, 4, 3, 1, 0, 2, 1, 3, 4, 2, 3, 1]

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
            c0 = chords["B"]
            m.kick(tb, KICK, 1.0)
            m.midi(bar * 4, 0.5, 36, 127, 10)
            m.add("snare", tb, SN, 0.95)
            m.add("snare", tb, CLAP, 0.65)
            m.add("fx", tb, CRASH, 0.74)
            m.add("fx", tb, IMPACT, 0.9)
            m.add("fx", tb, SIREN_SHORT, 0.40)
            m.add("bass", tb, note(cache, ("endb",), lambda: march_bass(47, 1.4, drive=3.2)), 0.66)
            m.add("bass", tb, note(cache, ("endmen",), lambda: menace_bass(47, 1.2)), 0.44)
            m.add("stab", tb, note(cache, ("endch",), lambda c0=c0: power_stab(c0["pad"] + [c0["pad"][0] + 12], 0.9)), 0.46)
            m.add("lead", tb, note(cache, ("endl",), lambda: chip.lead_note(90, 1.7, duty=0.25, octave_layer=0.5)), 0.54)
            m.add("bells", tb, note(cache, ("endbell",), lambda: chip.bell_note(102, 1.4, ratio=3.5, index=2.2, decay=0.42)), 0.34)
            continue
        if bar > bang:
            if kbar == 1:
                m.kick(tb, KICK, 0.55)
                m.kick(tb + 8 * step, KICK, 0.42)
                y = note(cache, ("outch", ch), lambda c=c: chip.chord_note(c["pad"], m.bar, duty=0.25))
                m.add("pad", tb, y, 0.38)
                m.add("bass", tb, note(cache, ("outb", c["root"]), lambda q=c["root"]: sub_bass(q, 2.5 * spb)), 0.46)
                m.add("bells", tb, note(cache, ("outbell",), lambda: chip.bell_note(83, 1.6, ratio=3.5, index=2.2, decay=0.45)), 0.30)
            continue

        # ---- drums: hardcore happy march stomp
        if energy:
            for s, v in ((0, 1.0), (4, 0.95), (8, 1.0), (12, 0.95)):
                m.kick(tb + s * step, KICK, v)
                m.midi(bar * 4 + s / 4, 0.24, 36, 122 if s in (0, 8) else 114, 10)
            if bar % 2 == 1 or hard:
                m.kick(tb + 14 * step, KICK, 0.72 if hard else 0.62)
                m.midi(bar * 4 + 3.5, 0.2, 36, 106, 10)
            for s in (4, 12):
                m.add("snare", tb + s * step, SN, 0.92)
                m.add("snare", tb + s * step, CLAP, 0.58 if (lift or hard) else 0.48)
                m.midi(bar * 4 + s / 4, 0.25, 38, 118, 10)
            for s in (7, 15):
                m.add("snare", tb + s * step, GHOST, 0.30 if (lift or hard) else 0.24)
            for s in (2, 10):
                m.add("hats", tb + s * step, RIM, 0.44, pan=0.18 if s == 2 else -0.18)
            for s in range(16):
                v = 0.40 if s % 4 == 0 else (0.28 if s % 2 == 0 else 0.16)
                m.add("hats", tb + s * step, HAT, v, pan=0.26 if s % 2 == 0 else -0.26)
            for s in (2, 6, 10, 14):
                m.add("hats", tb + s * step, OHAT, 0.28 if hard else 0.26, pan=-0.22 if s % 4 == 2 else 0.22)
            if hard:
                for s in (2, 6, 10, 14):
                    m.add("snare", tb + s * step, HCLAP, 0.30, pan=0.24 if s in (2, 10) else -0.24)
            if kbar % 4 == 2 and (lift or hard):
                for i, s in enumerate((13, 14, 15)):
                    m.add("snare", tb + s * step, GHOST, 0.28 + 0.10 * i)
                    m.midi(bar * 4 + s / 4, 0.15, 38, 98 + 6 * i, 10)
            if kbar % 4 == 3 or (hard and kbar % 2 == 1):
                for i, (s, tom) in enumerate(((12, TOM_H), (13, TOM_M), (14, TOM_L), (15, TOM_L))):
                    m.add("snare", tb + s * step, tom, 0.52 + 0.10 * i, pan=0.3 if i < 2 else -0.3)
                    m.midi(bar * 4 + s / 4, 0.2, 41 + i, 108, 10)
            if kbar == 0:
                m.add("fx", tb, CRASH, 0.52)
                m.midi(bar * 4, 0.5, 49, 106, 10)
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
            for s in (0, 4, 8, 12):
                m.kick(tb + s * step, KICK, 0.72 if kbar < 2 else 0.92)
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.26 if s % 4 == 0 else 0.16, pan=0.2 if s % 4 == 0 else -0.2)
            if kbar == 3:
                for i, s in enumerate(range(16)):
                    m.add("snare", tb + s * step, GHOST, 0.16 + 0.03 * i)
                    m.midi(bar * 4 + s / 4, 0.15, 38, 84 + 3 * i, 10)
                m.add("fx", tb, RISER, 0.42)
        elif sec == "break":
            m.kick(tb, KICK, 0.90)
            m.kick(tb + 8 * step, KICK, 0.80)
            for s in (4, 12):
                m.add("snare", tb + s * step, SN, 0.86)
                m.add("snare", tb + s * step, CLAP, 0.46)
            if kbar == 2:
                for i, s in enumerate(range(8, 16)):
                    m.add("snare", tb + s * step, GHOST, 0.18 + 0.03 * i)
            if kbar == 3:
                for i, s in enumerate(range(16)):
                    m.add("snare", tb + s * step, GHOST, 0.20 + 0.035 * i)
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.22 if s % 4 == 0 else 0.14)
            if kbar == 3:
                m.add("fx", tb, RISER, 0.46)

        # ---- marching bass
        if energy:
            pat = PAR_A if sec in ("drop1", "hook") else (PAR_B if sec == "drop2" else PAR_C)
            for s, off, g in pat:
                nn = rb + off
                dl = step * 1.7
                y = note(cache, ("mb", nn, round(dl, 3)), lambda q=nn, dd=dl: march_bass(q, dd))
                m.add("bass", tb + s * step, y, 0.74 * g)
                m.midi(bar * 4 + s / 4, 0.18, nn - 12, 108, 1)
                if hard:
                    yh = note(cache, ("mbh", nn + 12, round(dl, 3)), lambda q=nn, dd=dl: march_bass(q + 12, dd, drive=2.4))
                    m.add("bass", tb + s * step, yh, 0.30 * g, pan=0.10 if off else -0.10)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.64)
            m.add("bass", tb + 8 * step, note(cache, ("sub", c["root"], 1.5), lambda q=c["root"]: sub_bass(q, 1.5 * spb)), 0.58)
        elif sec == "intro":
            if kbar < 2:
                m.add("bass", tb, note(cache, ("introb", rb), lambda q=rb: chip.fm_bass_note(q, 1.9 * spb)), 0.46)
            else:
                for s in (0, 8):
                    y = note(cache, ("mb", rb, round(step * 3.5, 3)), lambda q=rb: march_bass(q, step * 3.5, drive=2.4))
                    m.add("bass", tb + s * step, y, 0.48)
        elif sec == "break":
            m.add("bass", tb, note(cache, ("brkb", rb), lambda q=rb: chip.fm_bass_note(q, 1.9 * spb)), 0.36)
            for s, off, g in PAR_A:
                nn = rb + off
                y = note(cache, ("mb", nn, round(step * 1.5, 3)), lambda q=nn: march_bass(q, step * 1.5, drive=2.4))
                m.add("bass", tb + s * step, y, 0.50 * g)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.46)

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

        # ---- arp + chords
        if energy or sec == "break":
            g = 0.32 if sec in ("drop1", "drop2") else (0.36 if lift else (0.36 if hard else (0.34 if sec == "drop3" else 0.24)))
            for s, idx in enumerate(ARP):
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
            sb = min(c["arp"][3] + 12, 100)
            for bt in (0.0, 1.0, 2.0, 3.0):
                yb = note(cache, ("spark", sb + bt), lambda q=sb + bt: chip.bell_note(q, 0.8, ratio=3.5, index=2.1, decay=0.34))
                m.add("bells", tb + bt * spb, yb, 0.26 if bt in (0.0, 2.0) else 0.20, pan=0.22 if bt in (0.0, 2.0) else -0.22)
        elif sec in ("drop1", "drop2", "drop3"):
            for s in (4, 12):
                y = note(cache, ("pstab", ch), lambda c=c: power_stab(c["pad"], 0.18, drive=2.0, cutoff=3400.0))
                m.add("stab", tb + s * step, y, 0.30, pan=0.22 if s == 4 else -0.22)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 92, 2)
        elif sec in ("intro", "break"):
            y = note(cache, ("pad", ch), lambda c=c: chip.chord_note(c["pad"], m.bar, duty=0.25))
            m.add("pad", tb, y, 0.24 if sec == "intro" else 0.28)

    # ---- hooks + parade bells
    def play(notes, b0, gain, layer=0.0, bell=0.0, octave=False):
        for b, d, nn in notes:
            y = note(cache, ("ld", nn, round(d * spb, 4), layer, octave), lambda q=nn, dd=d, ly=layer: chip.lead_note(q, dd * spb, duty=0.25, octave_layer=ly))
            m.add("lead", (b0 * 4 + b) * spb, y, gain)
            m.midi(b0 * 4 + b, d, nn, 106, 4)
            if octave:
                y2 = note(cache, ("ld", nn + 12, round(d * spb, 4), 0.0, False), lambda q=nn, dd=d: chip.lead_note(q + 12, dd * spb, duty=0.125))
                m.add("lead", (b0 * 4 + b) * spb, y2, gain * 0.42)
            if bell:
                yb = note(cache, ("bl", nn + 12), lambda q=nn: chip.bell_note(q + 12, 1.0, ratio=3.5, index=2.2, decay=0.4))
                m.add("bells", (b0 * 4 + b) * spb, yb, bell)

    play(hook_a, 4, 0.48)
    play(hook_b, 12, 0.52, bell=0.30)
    play(hook_a, 20, 0.52, layer=0.36, bell=0.14)
    play(hook_b, 32, 0.54, layer=0.42, bell=0.32)
    play(hook_a, 40, 0.56, layer=0.48, bell=0.20)
    play(hook_b, 48, 0.60, layer=0.52, bell=0.36, octave=True)   # final: +12 lead layer
    # break: first half of hook B as soft bells
    for b, d, nn in hook_b:
        if b >= 16:
            continue
        y = note(cache, ("blsoft", nn), lambda q=nn: chip.bell_note(q, 1.1, ratio=3.5, index=2.2, decay=0.42))
        m.add("bells", (28 * 4 + b) * spb, y, 0.22)
        m.midi(28 * 4 + b, d, nn, 92, 5)
    # intro: coin blips + a short teaser of the hook
    for b0, bt in ((1, 0.0), (1, 2.0), (3, 1.0), (3, 3.0)):
        m.add("fx", (b0 * 4 + bt) * spb, COIN, 0.38, pan=0.15)
    for b, d, nn in hook_b:
        if b >= 8:
            continue
        y = note(cache, ("ld", nn, round(d * spb, 4), 0.0, False), lambda q=nn, dd=d: chip.lead_note(q, dd * spb, duty=0.25))
        m.add("lead", (2 * 4 + b) * spb, y, 0.26)
    return m


# ================================================================ 3. COMET RUSH
# G major, 186 BPM, 60 bars = 77.42 s. Fast space-chase hardcore.

COM_BPM = 186
COM_BARS = BARS

COM_CH = {
    "G":  dict(root=31, pad=[55, 59, 62, 67], arp=[67, 71, 74, 79]),   # G3 B3 D4 G4
    "C":  dict(root=36, pad=[52, 55, 60, 64], arp=[64, 67, 72, 76]),   # E3 G3 C4 E4
    "Em": dict(root=28, pad=[52, 55, 59, 64], arp=[64, 67, 71, 76]),   # E3 G3 B3 E4
    "D":  dict(root=26, pad=[50, 57, 62, 66], arp=[62, 66, 69, 74]),   # D3 A3 D4 F#4
}

# fast skip-chase 16th gates
COM_GATES = ["XxXxxXx.XxXxxXx.", "XxxXxXxXxX.XxxX.", "X.XxXxX.XxXxXxX.", "XxXxX.XxXxX.xXxX"]

# comet-bass steps: (step, semitone offset above bass root, gain)
COM_A = [(0, 0, 1.0), (2, 12, 0.86), (3, 7, 0.70), (4, 0, 1.0), (6, 12, 0.86), (7, 0, 0.66),
         (8, 0, 1.0), (10, 12, 0.86), (11, 7, 0.80), (12, 0, 0.92), (14, 7, 0.84), (15, 12, 0.86)]
COM_B = [(0, 0, 1.0), (1, 12, 0.76), (2, 0, 0.68), (4, 0, 1.0), (5, 7, 0.78), (6, 12, 0.86),
         (7, 0, 0.66), (8, 0, 1.0), (10, 12, 0.86), (11, 0, 0.66), (12, 7, 0.86), (13, 12, 0.84),
         (14, 0, 0.70), (15, 7, 0.82)]
COM_C = [(0, 0, 1.0), (2, 12, 0.86), (3, 0, 0.68), (4, 7, 0.82), (6, 12, 0.86), (7, 0, 0.66),
         (8, 0, 1.0), (9, 12, 0.76), (10, 0, 0.68), (12, 7, 0.84), (13, 12, 0.86), (14, 0, 0.70),
         (15, 12, 0.86)]


def _prog_com():
    cyc = ["G", "C", "Em", "D"]
    out = []
    for name, nbar in SECS:
        if name == "break":
            out += ["C", "D", "Em", "G"]
        elif name == "outro":
            out += ["G", "D", "G", "G"]
        else:
            out += [cyc[i % 4] for i in range(nbar)]
    return out


def build_com(spec=None):
    at, bars = secmap(SECS)
    assert bars == COM_BARS, bars
    m = Mix(bars, COM_BPM)
    spb, step = m.spb, m.step
    prog = _prog_com()
    assert len(prog) == bars, len(prog)
    chords = COM_CH
    hook_a = _hook8(7101, chords, prog, 4, 7, 67, 79, COM_GATES)
    hook_b = _hook8(7303, chords, prog, 12, 7, 70, 83, COM_GATES)
    cache = {}
    bang = 56
    KICK = chip.kick(duration=0.26, f_start=235.0, f_end=47.0, pitch_decay=0.027, amp_decay=0.105, drive=2.9, click=0.50)
    SN = chip.snare(0.18, seed=17)
    CLAP = dsp.clap(0.20, seed=35, tail=0.04)
    HCLAP = dsp.clap(0.15, seed=55, tail=0.03)
    GHOST = chip.snare(0.10, seed=25)
    HAT, OHAT = chip.hat(), chip.hat(open_=True)
    CRASH = chip.crash(1.0, 0.25)
    TOM_H, TOM_M, TOM_L = chip.tom(136.0, 0.15), chip.tom(104.0, 0.17), chip.tom(80.0, 0.21)
    RISER = dsp.riser(m.bar)
    IMPACT = dsp.impact(1.6)
    COIN = chip.coin()
    SIREN_LONG = siren(dur=2 * m.bar, f_start=240.0, f_end=960.0)
    SIREN_SHORT = siren(dur=m.bar, f_start=310.0, f_end=1240.0)
    ARP = [0, 2, 3, 1, 2, 4, 3, 2, 0, 1, 3, 2, 4, 3, 1, 2]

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
            c0 = chords["G"]
            m.kick(tb, KICK, 1.0)
            m.midi(bar * 4, 0.5, 36, 127, 10)
            m.add("snare", tb, SN, 0.95)
            m.add("snare", tb, CLAP, 0.65)
            m.add("fx", tb, CRASH, 0.74)
            m.add("fx", tb, IMPACT, 0.9)
            m.add("fx", tb, COIN, 0.50)
            m.add("fx", tb, SIREN_SHORT, 0.40)
            m.add("bass", tb, note(cache, ("endb",), lambda: comet_bass(43, 1.4, drive=3.2)), 0.66)
            m.add("bass", tb, note(cache, ("endmen",), lambda: menace_bass(43, 1.2)), 0.44)
            m.add("stab", tb, note(cache, ("endch",), lambda c0=c0: power_stab(c0["pad"] + [c0["pad"][0] + 12], 0.9)), 0.46)
            m.add("lead", tb, note(cache, ("endl",), lambda: chip.lead_note(86, 1.7, duty=0.25, octave_layer=0.5)), 0.54)
            m.add("bells", tb, note(cache, ("endbell",), lambda: chip.bell_note(98, 1.4, ratio=3.5, index=2.2, decay=0.42)), 0.34)
            continue
        if bar > bang:
            if kbar == 1:
                m.kick(tb, KICK, 0.55)
                m.kick(tb + 8 * step, KICK, 0.42)
                y = note(cache, ("outch", ch), lambda c=c: chip.chord_note(c["pad"], m.bar, duty=0.25))
                m.add("pad", tb, y, 0.38)
                m.add("bass", tb, note(cache, ("outb", c["root"]), lambda q=c["root"]: sub_bass(q, 2.5 * spb)), 0.46)
                m.add("bells", tb, note(cache, ("outbell",), lambda: chip.bell_note(86, 1.6, ratio=3.5, index=2.2, decay=0.45)), 0.30)
            continue

        # ---- drums: hardcore happy comet chase
        if energy:
            for s in (0, 4, 8, 12):
                m.kick(tb + s * step, KICK, 1.0)
                m.midi(bar * 4 + s / 4, 0.24, 36, 124, 10)
            if bar % 2 == 1 or hard:
                m.kick(tb + 14 * step, KICK, 0.74 if hard else 0.64)
                m.midi(bar * 4 + 3.5, 0.2, 36, 108, 10)
            if sec in ("drop3", "final"):
                m.kick(tb + 6 * step, KICK, 0.58)
                m.midi(bar * 4 + 1.5, 0.2, 36, 98, 10)
            for s in (4, 12):
                m.add("snare", tb + s * step, SN, 0.90)
                m.add("snare", tb + s * step, CLAP, 0.56 if (lift or hard) else 0.46)
                m.midi(bar * 4 + s / 4, 0.24, 38, 118, 10)
            for s in (7, 15):
                m.add("snare", tb + s * step, GHOST, 0.30 if (lift or hard) else 0.24)
            for s in range(16):
                v = 0.40 if s % 4 == 0 else (0.28 if s % 2 == 0 else 0.16)
                m.add("hats", tb + s * step, HAT, v, pan=0.26 if s % 2 == 0 else -0.26)
            for s in (2, 6, 10, 14):
                m.add("hats", tb + s * step, OHAT, 0.28 if hard else 0.26, pan=-0.22 if s % 4 == 2 else 0.22)
            if lift or hard:
                for s in (2, 6, 10, 14):
                    m.add("snare", tb + s * step, HCLAP, 0.30 if hard else 0.24, pan=0.24 if s in (2, 10) else -0.24)
            if kbar % 4 == 3 or (hard and kbar % 2 == 1):
                for i, (s, tom) in enumerate(((12, TOM_H), (13, TOM_M), (14, TOM_L), (15, TOM_L))):
                    m.add("snare", tb + s * step, tom, 0.52 + 0.10 * i, pan=0.3 if i < 2 else -0.3)
                    m.midi(bar * 4 + s / 4, 0.2, 41 + i, 108, 10)
            if kbar == 0:
                m.add("fx", tb, CRASH, 0.52)
                m.midi(bar * 4, 0.5, 49, 106, 10)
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
            for s in (0, 4, 8, 12):
                m.kick(tb + s * step, KICK, 0.74 if kbar < 2 else 0.92)
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.26 if s % 4 == 0 else 0.16, pan=0.2 if s % 4 == 0 else -0.2)
            if kbar == 3:
                for i, s in enumerate(range(16)):
                    m.add("snare", tb + s * step, GHOST, 0.16 + 0.03 * i)
                    m.midi(bar * 4 + s / 4, 0.15, 38, 84 + 3 * i, 10)
                m.add("fx", tb, RISER, 0.42)
        elif sec == "break":
            m.kick(tb, KICK, 0.90)
            m.kick(tb + 8 * step, KICK, 0.80)
            for s in (4, 12):
                m.add("snare", tb + s * step, SN, 0.84)
                m.add("snare", tb + s * step, CLAP, 0.44)
            if kbar == 2:
                for i, s in enumerate(range(8, 16)):
                    m.add("snare", tb + s * step, GHOST, 0.18 + 0.03 * i)
            if kbar == 3:
                for i, s in enumerate(range(16)):
                    m.add("snare", tb + s * step, GHOST, 0.20 + 0.035 * i)
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.22 if s % 4 == 0 else 0.14)
            if kbar == 3:
                m.add("fx", tb, RISER, 0.46)

        # ---- comet bass (+ octave layer in final)
        if energy:
            pat = COM_A if sec in ("drop1", "drop3") else (COM_B if sec in ("hook", "hook2", "final") else COM_C)
            for s, off, g in pat:
                nn = rb + off
                dl = step * 1.7
                y = note(cache, ("cb", nn, round(dl, 3)), lambda q=nn, dd=dl: comet_bass(q, dd))
                m.add("bass", tb + s * step, y, 0.74 * g)
                m.midi(bar * 4 + s / 4, 0.18, nn - 12, 108, 1)
                if hard:
                    yh = note(cache, ("cbh", nn + 12, round(dl, 3)), lambda q=nn, dd=dl: comet_bass(q + 12, dd, scoop=0.06))
                    m.add("bass", tb + s * step, yh, 0.30 * g, pan=0.10 if off else -0.10)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.64)
            m.add("bass", tb + 8 * step, note(cache, ("sub", c["root"], 1.5), lambda q=c["root"]: sub_bass(q, 1.5 * spb)), 0.58)
        elif sec == "intro":
            if kbar < 2:
                m.add("bass", tb, note(cache, ("introb", rb), lambda q=rb: chip.fm_bass_note(q, 1.9 * spb)), 0.46)
            else:
                for s in (0, 8):
                    y = note(cache, ("cb", rb, round(step * 3.5, 3)), lambda q=rb: comet_bass(q, step * 3.5, drive=2.4, scoop=0.07))
                    m.add("bass", tb + s * step, y, 0.48)
        elif sec == "break":
            m.add("bass", tb, note(cache, ("brkb", rb), lambda q=rb: chip.fm_bass_note(q, 1.9 * spb)), 0.36)
            for s, off, g in COM_A:
                nn = rb + off
                y = note(cache, ("cb", nn, round(step * 1.5, 3)), lambda q=nn: comet_bass(q, step * 1.5, drive=2.4))
                m.add("bass", tb + s * step, y, 0.50 * g)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.46)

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

        # ---- arp + chords
        if energy or sec == "break":
            g = 0.32 if sec in ("drop1", "drop2") else (0.36 if lift else (0.36 if hard else (0.34 if sec == "drop3" else 0.24)))
            for s, idx in enumerate(ARP):
                y = note(cache, ("arp", tn[idx]), lambda q=tn[idx]: chip.arp_note(q, step * 0.9, duty=0.125))
                v = 1.0 if s % 4 == 0 else (0.8 if s % 2 == 0 else 0.62)
                m.add("arp", tb + s * step, y, g * v, pan=0.32 if s % 2 == 0 else -0.32)
                if hard:
                    yh = note(cache, ("arp", tn[idx] + 12), lambda q=tn[idx]: chip.arp_note(q + 12, step * 0.9, duty=0.125))
                    m.add("arp", tb + s * step, yh, 0.58 * g * v, pan=-0.32 if s % 2 == 0 else 0.32)
        if lift or hard:
            for s in (2, 6, 10, 14):
                y = note(cache, ("pstab", ch), lambda c=c: power_stab(c["pad"] + [c["pad"][0] + 12], 0.20))
                m.add("stab", tb + s * step, y, 0.46 if hard else 0.42, pan=0.28 if s in (2, 10) else -0.28)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 96, 2)
            # space sparkle bell on the chord top, every beat
            sb = min(c["arp"][3] + 12, 98)
            for bt in (0.0, 1.0, 2.0, 3.0):
                yb = note(cache, ("spark", sb + bt), lambda q=sb + bt: chip.bell_note(q, 0.8, ratio=3.5, index=2.1, decay=0.34))
                m.add("bells", tb + bt * spb, yb, 0.26 if bt in (0.0, 2.0) else 0.20, pan=0.22 if bt in (0.0, 2.0) else -0.22)
        elif sec in ("drop1", "drop2", "drop3"):
            for s in (4, 12):
                y = note(cache, ("pstab", ch), lambda c=c: power_stab(c["pad"], 0.18, drive=2.0, cutoff=3400.0))
                m.add("stab", tb + s * step, y, 0.30, pan=0.22 if s == 4 else -0.22)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 92, 2)
        elif sec in ("intro", "break"):
            y = note(cache, ("pad", ch), lambda c=c: chip.chord_note(c["pad"], m.bar, duty=0.25))
            m.add("pad", tb, y, 0.24 if sec == "intro" else 0.28)

    # ---- hooks + shop-bell teasers
    def play(notes, b0, gain, layer=0.0, bell=0.0, octave=False):
        for b, d, nn in notes:
            y = note(cache, ("ld", nn, round(d * spb, 4), layer, octave), lambda q=nn, dd=d, ly=layer: chip.lead_note(q, dd * spb, duty=0.25, octave_layer=ly))
            m.add("lead", (b0 * 4 + b) * spb, y, gain)
            m.midi(b0 * 4 + b, d, nn, 106, 4)
            if octave:
                y2 = note(cache, ("ld", nn + 12, round(d * spb, 4), 0.0, False), lambda q=nn, dd=d: chip.lead_note(q + 12, dd * spb, duty=0.125))
                m.add("lead", (b0 * 4 + b) * spb, y2, gain * 0.42)
            if bell:
                yb = note(cache, ("bl", nn + 12), lambda q=nn: chip.bell_note(q + 12, 1.0, ratio=3.5, index=2.2, decay=0.4))
                m.add("bells", (b0 * 4 + b) * spb, yb, bell)

    play(hook_a, 4, 0.48)
    play(hook_b, 12, 0.52, bell=0.30)
    play(hook_a, 20, 0.52, layer=0.36, bell=0.14)
    play(hook_b, 32, 0.54, layer=0.42, bell=0.32)
    play(hook_a, 40, 0.56, layer=0.48, bell=0.20)
    play(hook_b, 48, 0.60, layer=0.52, bell=0.36, octave=True)   # final: +12 lead layer
    # break: first half of hook B as soft bells
    for b, d, nn in hook_b:
        if b >= 16:
            continue
        y = note(cache, ("blsoft", nn), lambda q=nn: chip.bell_note(q, 1.1, ratio=3.5, index=2.2, decay=0.42))
        m.add("bells", (28 * 4 + b) * spb, y, 0.22)
        m.midi(28 * 4 + b, d, nn, 92, 5)
    # intro: coin blips + a short teaser of the hook
    for b0, bt in ((2, 0.0), (2, 2.0), (3, 1.0), (3, 3.0)):
        m.add("fx", (b0 * 4 + bt) * spb, COIN, 0.40, pan=0.15)
    for b, d, nn in hook_b:
        if b >= 8:
            continue
        y = note(cache, ("ld", nn, round(d * spb, 4), 0.0, False), lambda q=nn, dd=d: chip.lead_note(q, dd * spb, duty=0.25))
        m.add("lead", (2 * 4 + b) * spb, y, 0.26)
    return m


# ================================================================ specs

SPECS = {
    "comet": dict(stem="CTRL-V_COMET_RUSH", title="COMET RUSH", fn=build_com,
                  gains=dict(kick=1.00, snare=2.1, hats=2.0, bass=2.05, arp=1.9, stab=1.4, pad=1.0, lead=1.0, bells=1.0, fx=0.95),
                  duck=dict(bass=0.22, arp=0.12, pad=0.12, stab=0.12, lead=0.05, bells=0.08),
                  send=dict(snare=0.10, arp=0.10, stab=0.12, pad=0.20, lead=0.16, bells=0.26, fx=0.14),
                  rms_db=-13.3, fade_out_s=2.4, tp_db=-0.85),
    "sun": dict(stem="CTRL-V_SUNSHINE_SPRITE", title="SUNSHINE SPRITE", fn=build_sun,
                gains=dict(kick=1.00, snare=2.1, hats=2.0, bass=2.05, arp=1.9, stab=1.4, pad=1.0, lead=1.0, bells=1.0, fx=0.95),
                duck=dict(bass=0.22, arp=0.12, pad=0.12, stab=0.12, lead=0.05, bells=0.08),
                send=dict(snare=0.10, arp=0.10, stab=0.12, pad=0.20, lead=0.16, bells=0.26, fx=0.14),
                rms_db=-13.3, fade_out_s=2.4, tp_db=-0.85),
    "par": dict(stem="CTRL-V_PIXEL_PARADE", title="PIXEL PARADE", fn=build_par,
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
