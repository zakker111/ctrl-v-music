"""CTRL-V SCRATCH DISK: fast lo-fi DOS 8-bit song with a very scratchy bass.

G minor, 188 BPM, 86 bars = 1:50 (109.79 s). Instrumental, no vocals.
The song is short, fast and rough like an old DOS game tune: 16th chip drums,
a very scratchy crushed bass, and a lo-fi 8-bit lead. The last part climbs:
the "climb" section goes up one octave, the "high" section stays one octave up
and the last 8 bars go two octaves up. It ends with a bang on a very high note
(MIDI 108) and a falling high bell echo.

New voices live here: `scratch_bass` (stacked pulses + sub + crushed noise
scrape + 4-sample hold), `scratch_lead` (pulse lead with a light hold) and
`high_chirp` (fast rising high sweep for the ending). The mix and the master
chain come from module6 (`Mix`, `finish`).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from . import chip, dsp
from .bangers import _hook8
from .dsp import SR
from .midi_export import write_midi
from .module6 import Mix, finish, note, secmap
from .wtf import sub_bass

BPM = 188
SECS = [("intro", 4), ("drop1", 8), ("hook", 8), ("drop2", 8), ("break", 4),
        ("hook2", 8), ("drop3", 8), ("climb", 8), ("high", 24), ("end", 6)]
BARS = 86

SCRATCH_CH = {
    "Gm": dict(root=31, pad=[55, 58, 62, 67], arp=[67, 70, 74, 79]),
    "F":  dict(root=29, pad=[53, 57, 60, 65], arp=[65, 69, 72, 77]),
    "Eb": dict(root=27, pad=[51, 55, 58, 63], arp=[63, 67, 70, 75]),
    "D":  dict(root=26, pad=[50, 54, 57, 62], arp=[62, 66, 69, 74]),
}

# busy 16th gates: the hook notes are short and snappy (max 2 steps)
GATES = ["XxxxXxxxXxxxXxxx", "XxxXxxXxXxxxXxXx", "XxXxXxXxXxXxXxXx", "XxxxXxXxXxxXxXx"]

# scratch-bass step patterns: (step, semitone offset above bass root, gain)
SCR_A = [(0, 0, 1.0), (1, 0, 0.62), (2, 12, 0.86), (3, 0, 0.62), (4, 0, 1.0), (5, 7, 0.80),
         (6, 0, 0.66), (7, 12, 0.86), (8, 0, 1.0), (9, 0, 0.62), (10, 12, 0.88), (11, 0, 0.62),
         (12, 7, 0.84), (13, 0, 0.66), (14, 12, 0.88), (15, 7, 0.80)]
SCR_B = [(0, 0, 1.0), (1, 12, 0.78), (2, 0, 0.66), (3, 0, 0.66), (4, 0, 1.0), (5, 0, 0.64),
         (6, 12, 0.86), (7, 7, 0.80), (8, 0, 1.0), (9, 12, 0.80), (10, 0, 0.66), (11, 0, 0.64),
         (12, 0, 0.96), (13, 7, 0.82), (14, 12, 0.88), (15, 0, 0.70)]
SCR_C = [(0, 0, 1.0), (2, 12, 0.86), (3, 0, 0.70), (4, 0, 0.92), (5, 0, 0.66), (6, 7, 0.82),
         (7, 12, 0.88), (8, 0, 1.0), (9, 0, 0.66), (10, 12, 0.86), (11, 0, 0.70), (12, 0, 0.90),
         (14, 12, 0.86), (15, 7, 0.84)]


# ---------------------------------------------------------------- new voices

def scratch_bass(midi, dur, drive=3.4, scratch=0.7, bite=2500.0, hold=4, seed=71):
    """Very scratchy lo-fi bass: pulse stack + sub + crushed noise scrape."""
    f = float(dsp.midi_to_hz(midi))
    n = int(dur * SR)
    t = np.arange(n) / SR
    sq = chip.pulse(f, n, duty=0.5) + 0.6 * chip.pulse(f, n, duty=0.125, phase=0.29)
    sub = np.sin(2 * np.pi * f * t)
    flutter = 0.55 + 0.45 * np.abs(np.sin(2 * np.pi * 61.0 * t))
    nz = dsp.noise(n, seed)
    scrape = dsp.bp(nz, bite, bite * 2.8, 2) * (0.16 + 0.50 * np.abs(sq)) * flutter
    env = dsp.adsr(n, a=0.002, d=0.05, s=0.74, r=min(0.025, dur * 0.3))
    raw = (0.46 * sq * flutter + 0.60 * sub + (0.22 + 0.40 * scratch) * scrape) * env
    y = np.tanh(drive * raw) / np.tanh(drive)
    snarl = dsp.bp(y, bite, bite * 3.2, 2) * (0.10 + 0.42 * scratch)
    x = dsp.lp(y, 6800.0, 2) + 0.55 * snarl
    x = dsp.hp(x, 28.0, 2)
    h = max(1, int(hold))
    crushed = np.repeat(x[::h], h)[:n]
    crushed = 0.72 * crushed + 0.28 * (np.round(crushed * 16.0) / 16.0)
    return dsp.normalize(dsp.fade_edges(crushed, 3.0), 0.92)


def scratch_lead(midi, dur, duty=0.25, bend=0.0, slide=0.022, octave_layer=0.0, hold=2):
    """Lo-fi chip lead: short scoop into the pitch and a light sample hold."""
    f0 = float(dsp.midi_to_hz(midi))
    rel = 0.02
    n = int((dur + rel) * SR)
    t = np.arange(n) / SR
    f = f0 * (2.0 ** (bend / 12.0 * np.exp(-t / slide)))
    cyc = np.cumsum(f) / SR
    body = chip.pulse_phase(cyc, f / SR, duty)
    if octave_layer:
        body = body + octave_layer * chip.pulse_phase(cyc, f / SR, 0.5)
    env = dsp.adsr(n, a=0.002, d=0.05, s=0.72, r=rel)
    y = dsp.lp(body * env, 9500.0, 2)
    h = max(1, int(hold))
    y = np.repeat(y[::h], h)[:n]
    return dsp.normalize(dsp.fade_edges(y, 3.0), 0.9)


def high_chirp(dur=0.9, f0=900.0, f1=4800.0):
    """Fast rising high sweep (pulse + octave sine) for the high ending."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = f0 * (f1 / f0) ** np.clip(t / dur, 0.0, 1.0)
    cyc = np.cumsum(f) / SR
    x = chip.pulse_phase(cyc, f / SR, 0.25) + 0.5 * np.sin(2 * np.pi * cyc * 2.0)
    env = np.exp(-t / (dur * 0.55))
    a = int(0.004 * SR)
    env[:a] *= np.linspace(0.0, 1.0, a)
    return dsp.normalize(dsp.fade_edges(dsp.lp(x * env, 12000.0, 2), 4.0), 0.9)


# ---------------------------------------------------------------- arrangement

def _prog():
    cyc = ["Gm", "F", "Eb", "D"]
    out = []
    for name, nbar in SECS:
        if name == "end":
            out += ["Gm", "Gm", "Eb", "Eb", "Gm", "Gm"]
        else:
            out += [cyc[i % 4] for i in range(nbar)]
    return out


def build_scratch(spec=None):
    at, bars = secmap(SECS)
    assert bars == BARS, bars
    m = Mix(bars, BPM)
    spb, step = m.spb, m.step
    prog = _prog()
    assert len(prog) == bars, len(prog)
    hook_a = _hook8(4101, SCRATCH_CH, prog, 12, 7, 67, 79, GATES, max_steps=2)
    hook_b = _hook8(4202, SCRATCH_CH, prog, 32, 7, 70, 84, GATES, max_steps=2)
    cache = {}
    bang = 80

    KICK = chip.kick(duration=0.22, f_start=240.0, f_end=52.0, pitch_decay=0.026, amp_decay=0.090, drive=2.6, click=0.50)
    DUB = chip.kick(duration=0.20, f_start=160.0, f_end=50.0, pitch_decay=0.026, amp_decay=0.080, drive=1.9, click=0.22)
    SN = chip.snare(0.16, seed=13)
    CLAP = dsp.clap(0.17, seed=31, tail=0.04)
    GHOST = chip.snare(0.09, seed=15)
    HAT, OHAT = chip.hat(), chip.hat(open_=True)
    CRASH = chip.crash(1.0, 0.25)
    TOM_H, TOM_M, TOM_L = chip.tom(136.0, 0.15), chip.tom(104.0, 0.17), chip.tom(78.0, 0.21)
    RISER = dsp.riser(m.bar)
    IMPACT = dsp.impact(1.6)
    COIN = chip.coin()
    CHIRP = high_chirp()
    ARP = [0, 1, 2, 3, 2, 1, 2, 3, 0, 1, 2, 4, 3, 2, 1, 2]

    def tp_at(bar):
        sec, kbar, _slen = at[bar]
        if sec == "high":
            # Fixed: stay one octave up; the old +24 two-octave ending sounded off.
            return 12
        if sec == "climb" and kbar >= 4:
            return 12
        return 0

    for bar in range(bars):
        sec, kbar, _slen = at[bar]
        ch = prog[bar]
        c = SCRATCH_CH[ch]
        tb = bar * m.bar
        tn = c["arp"] + [c["arp"][0] + 12]
        rb = c["root"] + 12
        tp = tp_at(bar)
        energy = sec in ("drop1", "hook", "drop2", "hook2", "drop3", "climb", "high")
        lift = sec in ("hook", "hook2")
        high = sec == "high"

        if bar == bang:
            c0 = SCRATCH_CH["Gm"]
            m.kick(tb, KICK, 1.0)
            m.midi(bar * 4, 0.5, 36, 127, 10)
            m.add("snare", tb, SN, 0.95)
            m.add("snare", tb, CLAP, 0.6)
            m.add("fx", tb, CRASH, 0.72)
            m.add("fx", tb, IMPACT, 0.9)
            m.add("fx", tb, CHIRP, 0.50)
            m.add("bass", tb, note(cache, ("endb",), lambda: scratch_bass(55, 1.5, drive=3.6, scratch=0.95)), 0.60)
            m.add("stab", tb, note(cache, ("endch",), lambda: chip.chord_note([n + 24 for n in c0["pad"]], 2.0, duty=0.25)), 0.40)
            m.add("lead", tb, note(cache, ("endl",), lambda: scratch_lead(100, 1.8, duty=0.25, octave_layer=0.4)), 0.52)
            m.midi(bar * 4, 1.0, 100, 100, 4)
            m.add("lead", tb, note(cache, ("endl2",), lambda: scratch_lead(96, 1.8, duty=0.5)), 0.32)
            m.add("bells", tb, note(cache, ("endbell",), lambda: chip.bell_note(100, 1.5, ratio=3.5, index=2.2, decay=0.45)), 0.32)
            m.add("bells", tb + 2 * step, note(cache, ("endbell2",), lambda: chip.bell_note(103, 1.2, ratio=3.5, index=2.2, decay=0.40)), 0.28)
            continue
        if sec == "end":
            # ring out high: soft heartbeat, high chord and a falling high bell
            g = max(0.20, 0.62 - 0.09 * (kbar - 1))
            m.kick(tb, DUB, g)
            m.kick(tb + 8 * step, DUB, g * 0.72)
            y = note(cache, ("outch", ch), lambda c=c: chip.chord_note([n + 12 for n in c["pad"]], m.bar, duty=0.25))
            m.add("pad", tb, y, max(0.14, 0.34 - 0.04 * (kbar - 1)))
            top = c["arp"][3] + 12
            for bt, off in ((0.0, 0), (1.5, -5), (2.5, 0), (3.0, -7)):
                nn = top + off
                yb = note(cache, ("outbell", nn), lambda q=nn: chip.bell_note(q, 1.1, ratio=3.5, index=2.2, decay=0.42))
                m.add("bells", tb + bt * spb, yb, max(0.12, 0.34 - 0.045 * (kbar - 1)))
                m.midi(bar * 4 + bt, 0.5, nn, 88, 5)
            if kbar in (1, 3):
                m.add("fx", tb, CHIRP, 0.26, pan=0.2 if kbar == 1 else -0.2)
            continue

        # ---- drums
        if energy:
            for s in (0, 4, 8, 12):
                m.kick(tb + s * step, KICK, 1.0)
                m.midi(bar * 4 + s / 4, 0.22, 36, 124, 10)
            if bar % 2 == 1:
                m.kick(tb + 14 * step, KICK, 0.66)
                m.midi(bar * 4 + 3.5, 0.2, 36, 108, 10)
            for s in (4, 12):
                m.add("snare", tb + s * step, SN, 0.86)
                m.add("snare", tb + s * step, CLAP, 0.50)
                m.midi(bar * 4 + s / 4, 0.22, 38, 118, 10)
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
            if kbar == 0 or (high and kbar % 4 == 0):
                m.add("fx", tb, CRASH, 0.48)
                m.midi(bar * 4, 0.5, 49, 106, 10)
            if high and kbar >= 14 and kbar < 16:
                # snare build into the top 8 bars (+24)
                rng = range(8, 16) if kbar == 14 else range(16)
                for i, s in enumerate(rng):
                    m.add("snare", tb + s * step, GHOST, 0.20 + 0.025 * i + (0.26 if kbar == 15 else 0.0))
                if kbar == 15:
                    m.add("fx", tb, RISER, 0.46)
            if high and kbar == 23:
                for i, s in enumerate(range(8, 16)):
                    m.add("snare", tb + s * step, GHOST, 0.20 + 0.04 * i)
                m.add("fx", tb, RISER, 0.48)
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

        # ---- very scratchy bass (16ths)
        if energy:
            pat = SCR_A if sec in ("drop1", "hook", "climb") else SCR_B
            if sec == "drop3":
                pat = SCR_C
            for s, off, g in pat:
                nn = rb + off
                dl = step * 1.7
                y = note(cache, ("sb", nn, round(dl, 3)), lambda q=nn, dd=dl: scratch_bass(q, dd))
                m.add("bass", tb + s * step, y, 0.72 * g)
                m.midi(bar * 4 + s / 4, 0.16, nn - 12, 106, 1)
                if high:
                    yh = note(cache, ("sbh", nn + 12, round(dl, 3)), lambda q=nn, dd=dl: scratch_bass(q, dd, scratch=0.85))
                    m.add("bass", tb + s * step, yh, 0.34 * g, pan=0.10 if off else -0.10)
                    m.midi(bar * 4 + s / 4, 0.16, nn, 96, 1)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.86)
            m.add("bass", tb + 8 * step, note(cache, ("sub", c["root"], 1.5), lambda q=c["root"]: sub_bass(q, 1.5 * spb)), 0.78)
        elif sec == "intro":
            if kbar < 2:
                m.add("bass", tb, note(cache, ("introb", rb), lambda q=rb: chip.fm_bass_note(q, 1.9 * spb)), 0.46)
            else:
                for s in (0, 4, 8, 12):
                    y = note(cache, ("sb", rb, round(step * 1.8, 3)), lambda q=rb: scratch_bass(q, step * 1.8, drive=2.4, scratch=0.45))
                    m.add("bass", tb + s * step, y, 0.50)
        elif sec == "break":
            m.add("bass", tb, note(cache, ("brkb", rb), lambda q=rb: chip.fm_bass_note(q, 1.9 * spb)), 0.34)
            for s, off, g in SCR_A:
                nn = rb + off
                y = note(cache, ("sb", nn, round(step * 1.5, 3)), lambda q=nn: scratch_bass(q, step * 1.5, drive=3.0, scratch=0.8))
                m.add("bass", tb + s * step, y, 0.52 * g)
            m.add("bass", tb, note(cache, ("sub", c["root"], 1.9), lambda q=c["root"]: sub_bass(q, 1.9 * spb)), 0.46)
            if kbar == 3:
                for s in (0, 4, 8, 12):
                    y = note(cache, ("sb", rb, round(step * 3.0, 3)), lambda q=rb: scratch_bass(q, step * 3.0, drive=2.6, scratch=0.6))
                    m.add("bass", tb + s * step, y, 0.42)

        # ---- arp + chords (arp goes up with the climb and the high part)
        if energy or sec == "break":
            g = 0.32 if sec in ("drop1", "drop2", "drop3") else (0.36 if lift else (0.34 if sec == "climb" else 0.38))
            if high:
                g = 0.40
            for s, idx in enumerate(ARP):
                q = tn[idx] + tp
                y = note(cache, ("arp", q), lambda q=q: chip.arp_note(q, step * 0.9, duty=0.125))
                v = 1.0 if s % 4 == 0 else (0.8 if s % 2 == 0 else 0.62)
                m.add("arp", tb + s * step, y, g * v, pan=0.32 if s % 2 == 0 else -0.32)
                if high:
                    yh = note(cache, ("arp", q + 12), lambda q=q: chip.arp_note(q + 12, step * 0.9, duty=0.125))
                    m.add("arp", tb + s * step, yh, 0.62 * v, pan=-0.32 if s % 2 == 0 else 0.32)
            if high:
                # high sparkle bell on the chord top, every beat
                sb = min(c["arp"][3] + tp + 12, 108)
                for bt in (0.0, 1.0, 2.0, 3.0):
                    yb = note(cache, ("spark", sb + bt), lambda q=sb + bt: chip.bell_note(q, 0.9, ratio=3.5, index=2.2, decay=0.35))
                    m.add("bells", tb + bt * spb, yb, 0.46 if bt in (0.0, 2.0) else 0.34, pan=0.22 if bt in (0.0, 2.0) else -0.22)
        if lift or high:
            shift = tp if high else 0
            for s in (2, 6, 10, 14):
                y = note(cache, ("skank", ch, shift), lambda c=c, sh=shift: chip.chord_note([n + sh for n in c["pad"]], 0.18, duty=0.25))
                m.add("stab", tb + s * step, y, 0.42, pan=0.28 if s in (2, 10) else -0.28)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0] + shift, 96, 2)
        elif sec in ("drop1", "drop2", "drop3", "climb"):
            for s in (4, 12):
                y = note(cache, ("skank", ch, 0), lambda c=c: chip.chord_note(c["pad"], 0.16, duty=0.125))
                m.add("stab", tb + s * step, y, 0.34, pan=0.22 if s == 4 else -0.22)
                m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 92, 2)
        elif sec in ("intro", "break"):
            y = note(cache, ("pad", ch), lambda c=c: chip.chord_note(c["pad"], m.bar, duty=0.25))
            m.add("pad", tb, y, 0.24 if sec == "intro" else 0.28)

    # ---- hooks (up one octave in climb 2nd half, one in high, two in high last 8 bars)
    def play(notes, b0, gain, layer=0.0, bell=0.0, fixed_tp=None):
        for b, d, nn in notes:
            bar = b0 + int(b // 4.0)
            tpo = tp_at(bar) if fixed_tp is None else fixed_tp
            q = nn + tpo
            lay = layer if tpo < 24 else max(layer, 0.45)
            y = note(cache, ("ld", q, round(d * spb, 4), lay),
                     lambda q=q, dd=d, ly=lay: scratch_lead(q, dd * spb, duty=0.25, octave_layer=ly))
            m.add("lead", (b0 * 4 + b) * spb, y, gain)
            m.midi(b0 * 4 + b, d, q, 108, 4)
            if tpo >= 24:
                y2 = note(cache, ("ld", q + 12, round(d * spb, 4), 0.0),
                          lambda q=q, dd=d: scratch_lead(q + 12, dd * spb, duty=0.125))
                m.add("lead", (b0 * 4 + b) * spb, y2, gain * 0.30)
            if bell:
                yb = note(cache, ("bl", q + 12), lambda q=q: chip.bell_note(q + 12, 1.0, ratio=3.5, index=2.2, decay=0.4))
                m.add("bells", (b0 * 4 + b) * spb, yb, bell)

    play(hook_a, 4, 0.46)
    play(hook_b, 12, 0.50, bell=0.28)
    play(hook_a, 20, 0.50, layer=0.32)
    play(hook_b, 32, 0.52, layer=0.36, bell=0.30)
    play(hook_a, 40, 0.54, layer=0.42)
    play(hook_b, 48, 0.54, layer=0.42)          # climb: 2nd half goes +12
    play(hook_b, 56, 0.72, layer=0.48, bell=0.60)   # high: +12
    play(hook_a, 64, 0.74, layer=0.48, bell=0.60)   # high: +12
    play(hook_b, 72, 0.78, layer=0.52, bell=0.58)   # high: stays +12 (fixed ending)

    # break: first half of hook B as soft bells
    for b, d, nn in hook_b:
        if b >= 16:
            continue
        y = note(cache, ("bl", nn), lambda q=nn: chip.bell_note(q, 1.0, ratio=3.5, index=2.2, decay=0.42))
        m.add("bells", (28 * 4 + b) * spb, y, 0.22)
        m.midi(28 * 4 + b, d, nn, 92, 5)
    # intro: coin blips + a short teaser of the hook
    for b0, bt in ((2, 0.0), (2, 2.0), (3, 1.0), (3, 3.0)):
        m.add("fx", (b0 * 4 + bt) * spb, COIN, 0.40, pan=0.15)
    for b, d, nn in hook_b:
        if b >= 8:
            continue
        y = note(cache, ("ld", nn, round(d * spb, 4), 0.0), lambda q=nn, dd=d: scratch_lead(q, dd * spb, duty=0.25))
        m.add("lead", (2 * 4 + b) * spb, y, 0.26)
    return m


# ================================================================ spec

SPECS = {
    "scratch": dict(stem="CTRL-V_SCRATCH_DISK", title="SCRATCH DISK", fn=build_scratch,
                    gains=dict(kick=0.98, snare=1.05, hats=1.0, bass=1.65, arp=1.15, stab=1.3, pad=1.0, lead=1.0, bells=1.0, fx=0.95),
                    duck=dict(bass=0.22, arp=0.12, pad=0.12, stab=0.12, lead=0.05, bells=0.08),
                    send=dict(snare=0.10, arp=0.10, stab=0.10, pad=0.20, lead=0.16, bells=0.26, fx=0.12),
                    rms_db=-14.8, fade_out_s=2.4, tp_db=-0.85),
}


def build_all(out_dir="songs", only=None, verbose=True):
    results = []
    for name, spec in SPECS.items():
        if only and name != only:
            continue
        m = spec["fn"](spec)
        mix, stems, stats = finish(m, spec["gains"], spec["duck"], spec["send"],
                                   rms_db=spec.get("rms_db", -13.7), ceiling_db=spec.get("ceiling_db", -1.5),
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
