"""CTRL-V - MIXABDANT: PIXEL HEART + PASTE THE FUTURE in one lead song.

A new studio re-render (not a splice): the PIXEL HEART melodies (C major chip
lead, arps, bells, coin blips) and the PASTE THE FUTURE techno engine (909
kick, rolling 16th bass, offbeat stabs, techno lead) in one track at 150 BPM
(a bit faster than PIXEL HEART 144 and PASTE THE FUTURE 128). Instrumental.

Key: C major / A minor (same white keys). The PASTE THE FUTURE lead melody is
moved up 4 semitones (F minor -> A minor) so it fits the chord cycle
Am-F-C-G, which is the PIXEL HEART cycle C-G-Am-F shifted by two bars.

150 BPM, 80 bars = 128.0 s (2:08). Map:
  intro 0-3 | A1 4-11 | hook1 12-19 | A2 20-27 | B1 28-35 | break 36-39
  leadA 40-47 | hook2 48-55 | leadB 56-63 | build 64-67 | hook3 68-75
  ending 76-79 (BANG, BANG, BANG, BOOM)
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from . import chip, dsp, pop
from .chip_song import (A_MELODY, B_MELODY, BELL_IDX, BUILD_ARP, CHORUS_MELODY,
                        _fade_in, _fade_out, _sample, ARP_IDX)
from .dsp import SR
from .midi_export import write_midi
from .song import BASS_STEPS, LEAD_A as PTF_LEAD

TRACK_NAME = "MIXABDANT"
ARTIST = "CTRL-V"
FILE_STEM = "CTRL-V_MIXABDANT"

BPM = 150
SPB = 60.0 / BPM            # 0.4 s per beat
BAR = 4.0 * SPB             # 1.6 s per bar
TOTAL_BARS = 80             # 128.0 s = 2:08

SECTIONS = [
    ("intro", 4, "intro"),
    ("A1", 8, "A"),
    ("hook1", 8, "hook"),
    ("A2", 8, "A"),
    ("B1", 8, "B"),
    ("break", 4, "break"),
    ("leadA", 8, "lead"),
    ("hook2", 8, "hook"),
    ("leadB", 8, "lead"),
    ("build", 4, "build"),
    ("hook3", 8, "hook"),
    ("ending", 4, "ending"),
]
SECTION_AT = {}
SEC_START = {}
_b = 0
for _name, _len, _prog in SECTIONS:
    SEC_START[_name] = _b
    for _i in range(_len):
        SECTION_AT[_b + _i] = (_name, _i)
    _b += _len
assert _b == TOTAL_BARS

CHORDS = {
    "C":  {"root": 36, "notes": [60, 64, 67]},   # C4 E4 G4
    "G":  {"root": 43, "notes": [59, 62, 67]},   # B3 D4 G4
    "Am": {"root": 45, "notes": [57, 60, 64]},   # A3 C4 E4
    "F":  {"root": 41, "notes": [57, 60, 65]},   # A3 C4 F4
    "Em": {"root": 40, "notes": [59, 64, 67]},   # B3 E4 G4
}
PROGS = {
    "intro":  ["C", "G", "Am", "F"],
    "A":      ["C", "Am", "F", "G", "C", "Am", "F", "G"],
    "hook":   ["C", "G", "Am", "F", "C", "G", "F", "C"],
    "B":      ["F", "G", "Em", "Am", "F", "G", "C", "C"],
    "break":  ["F", "G", "Am", "G"],
    "lead":   ["Am", "F", "C", "G", "Am", "F", "C", "G"],
    "build":  ["F", "G", "Am", "G"],
    "ending": ["C", "G", "C", "C"],
}

# Ending melody tail (2 bars over C, G): up and down the C major scale, lands soft
END_TAIL = [
    (0.0, 0.5, 84), (0.5, 0.5, 83), (1.0, 0.5, 81), (1.5, 0.5, 79),
    (2.0, 0.5, 84), (2.5, 0.5, 88), (2.75, 0.25, 84),
    (4.0, 0.5, 86), (4.5, 0.5, 84), (5.0, 0.5, 83), (5.5, 0.5, 79),
    (6.0, 1.0, 83), (7.0, 0.5, 86), (7.5, 0.5, 88),
]

# Chip lead melody per section: (melody, level, octave_layer)
LEAD = {
    "A1":    (A_MELODY, 1.00, 0.00),
    "A2":    (A_MELODY, 1.00, 0.35),
    "hook1": (CHORUS_MELODY, 1.00, 0.00),
    "hook2": (CHORUS_MELODY, 1.00, 0.50),
    "B1":    (B_MELODY, 0.95, 0.00),
    "hook3": (CHORUS_MELODY, 1.05, 0.60),
}
TLEAD_SECTIONS = {"leadA": 1.00, "leadB": 1.00}       # PASTE THE FUTURE lead (+4 st)

# Snare rolls: (section, bar in section) -> [(16th step, gain), ...]
ROLLS = {
    ("intro", 3):  [(8, 0.55), (10, 0.65), (12, 0.75), (13, 0.82), (14, 0.90), (15, 1.0)],
    ("A1", 7):     [(10, 0.70), (12, 0.80), (14, 0.90), (15, 1.0)],
    ("hook1", 7):  [(8, 0.60), (10, 0.70), (11, 0.76), (12, 0.84), (13, 0.90), (14, 0.95), (15, 1.0)],
    ("A2", 7):     [(8, 0.60), (10, 0.70), (11, 0.76), (12, 0.84), (13, 0.90), (14, 0.95), (15, 1.0)],
    ("B1", 7):     [(10, 0.70), (12, 0.80), (14, 0.90), (15, 1.0)],
    ("break", 3):  [(0, 0.50), (4, 0.56), (8, 0.64), (10, 0.72), (12, 0.80), (13, 0.86), (14, 0.93), (15, 1.0)],
    ("leadA", 7):  [(8, 0.60), (10, 0.70), (11, 0.76), (12, 0.84), (13, 0.90), (14, 0.95), (15, 1.0)],
    ("hook2", 7):  [(8, 0.60), (10, 0.68), (12, 0.78), (13, 0.85), (14, 0.93), (15, 1.0)],
    ("leadB", 7):  [(8, 0.60), (10, 0.70), (11, 0.76), (12, 0.84), (13, 0.90), (14, 0.95), (15, 1.0)],
    ("build", 3):  [(0, 0.48), (4, 0.54), (8, 0.62), (10, 0.70), (12, 0.80), (13, 0.86), (14, 0.93), (15, 1.0)],
    ("hook3", 7):  [(8, 0.62), (10, 0.70), (11, 0.76), (12, 0.84), (13, 0.90), (14, 0.95), (15, 1.0)],
    ("ending", 1): [(8, 0.62), (10, 0.70), (11, 0.76), (12, 0.84), (13, 0.90), (14, 0.95), (15, 1.0)],
}

# Risers (start bar, bars, gain) and impacts (bar, gain)
RISERS = [(2, 2, 0.22), (10, 2, 0.28), (36, 4, 0.40), (46, 2, 0.30),
          (54, 2, 0.26), (64, 4, 0.42), (74, 2, 0.24)]
IMPACTS = [(4, 0.24), (12, 0.32), (20, 0.22), (28, 0.22), (40, 0.34),
           (48, 0.34), (56, 0.32), (68, 0.36), (76, 0.22)]
CRASHES = [(4, 0.60), (12, 0.90), (20, 0.62), (28, 0.70), (40, 0.95),
           (48, 0.95), (56, 0.90), (68, 1.00), (76, 0.70)]
COINS = [(("intro", 3), 0.60), (("hook1", 7), 0.85), (("hook3", 7), 0.90)]

# Master
MASTER_RMS_DB = -10.6
CEILING_DB = -1.5
LIMIT_DB = -1.5
TP_DB = -1.5

# Stem gains (linear, pre-master)
KICK_G = 0.74
BASS_G = 0.78
CLAP_G = 0.62
SNARE_G = 0.48
HAT_G = 0.62
OPEN_G = 0.44
TCH_G = 0.52
TICK_G = 0.28
TOM_G = 0.52
CRASH_G = 0.55
COIN_G = 0.48
STAB_G = 0.64
ARP_G = 0.52
LEAD_G = 0.58
TLEAD_G = 0.56
BELL_G = 0.34
PAD_G = 0.34
CHORD_G = 0.44
FX_G = 1.0


class Bus:
    def __init__(self, n):
        self.buf = np.zeros((n, 2), dtype=np.float64)

    def add(self, t, sig, gain=1.0, pan=0.0):
        s = dsp.to_stereo(sig, pan) * gain
        i = _sample(t)
        if i < 0:
            s = s[-i:]
            i = 0
        j = min(len(self.buf), i + len(s))
        if j > i:
            self.buf[i:j] += s[: j - i]


def _true_peak_trim(x, target_db=-0.5):
    tp = float(np.max(np.abs(x)))
    try:
        from scipy.signal import resample_poly
        tp = max(tp, float(np.max(np.abs(resample_poly(x, 4, 1, axis=0)))))
    except Exception:                                    # pragma: no cover
        pass
    lim = dsp.db(target_db)
    if tp > lim:
        x = x * (lim / tp)
        tp = lim
    return x, tp


def build_mixabdant(out_dir="songs", write_stems=False, verbose=True):
    """Render MIXABDANT. Returns a dict with file paths and stats."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    n = _sample(TOTAL_BARS * BAR)                       # 5 644 800 samples = 128.0 s
    names = ["kick", "snare", "clap", "hats", "tch", "toms", "crash", "perc", "coin",
             "bass", "stab", "arp", "lead", "tlead", "bells", "pad", "chords", "fx"]
    buses = {k: Bus(n) for k in names}
    kick_hits = []
    midi_events = []                                    # (beats, dur_beats, note, vel, channel)

    # ---- one-shot drums / fx (rendered once)
    KICK = dsp.kick()
    CLAP = dsp.clap()
    SNARE = chip.snare()
    HAT = dsp.hat()
    HAT2 = dsp.hat(duration=0.05, decay=0.009, cutoff=8200.0, seed=12)   # bright "tch"
    OHAT = dsp.open_hat()
    TCH = chip.hat(open_=False)
    TICK = dsp.tick()
    CRASH = chip.crash(dur=1.2, decay=0.28)
    COIN = chip.coin()
    TOM = {"hi": chip.tom(160.0), "mid": chip.tom(120.0), "lo": chip.tom(90.0)}
    IMPACT = dsp.impact(dur=1.6)
    BOOM = pop.boom()

    caches = {k: {} for k in ("bass", "stab", "arp", "lead", "tlead", "bell", "pad", "chord")}

    def cached(kind, key, fn):
        c = caches[kind]
        if key not in c:
            c[key] = fn()
        return c[key]

    # ================================================================ arrangement
    for bar in range(TOTAL_BARS):
        sec, kbar = SECTION_AT[bar]
        t_bar = bar * BAR
        prog = PROGS[dict((s[0], s[2]) for s in SECTIONS)[sec]]
        chord_name = prog[kbar % len(prog)]
        chord = CHORDS[chord_name]
        root, notes = chord["root"], chord["notes"]

        # ---------------- kick (4-on-the-floor techno kick = the "umph")
        if sec == "ending":
            kick_on = kbar < 2
        elif sec in ("break", "build"):
            kick_on = kbar == 3
        else:
            kick_on = True
        if kick_on:
            kg = 1.0
            if sec == "intro":
                kg = 0.90 if kbar < 2 else 0.98
            elif sec in ("A1", "A2", "B1"):
                kg = 0.90
            for b in range(4):
                t = t_bar + b * SPB
                buses["kick"].add(t, KICK, gain=KICK_G * kg)
                kick_hits.append(_sample(t))
                midi_events.append((t / SPB, 0.25, 36, int(100 * kg), 10))

        # ---------------- clap + chip snare layer on beats 2 and 4
        clap_lvl = {"A1": 0.70, "A2": 0.76, "B1": 0.66, "hook1": 1.0, "hook2": 1.0,
                    "hook3": 1.0, "leadA": 1.0, "leadB": 1.0}.get(sec, 0.0)
        if sec == "ending":
            clap_lvl = 1.0 if kbar < 2 else 0.0
        if clap_lvl:
            for b in (1, 3):
                t = t_bar + b * SPB
                buses["clap"].add(t, CLAP, gain=CLAP_G * clap_lvl, pan=0.05)
                midi_events.append((t / SPB, 0.25, 39, int(90 + 10 * clap_lvl), 10))
            if clap_lvl >= 0.85:
                for b in (1, 3):
                    t = t_bar + b * SPB
                    buses["snare"].add(t, SNARE, gain=SNARE_G * clap_lvl * 0.9, pan=-0.04)

        # ---------------- snare rolls
        roll = ROLLS.get((sec, kbar))
        if roll:
            for s, g in roll:
                t = t_bar + s * SPB / 4.0
                buses["snare"].add(t, SNARE, gain=SNARE_G * 1.20 * g)
                midi_events.append((t / SPB, 0.1, 38, int(85 + 25 * g), 10))
            # 32nd-note sputter on the last half beat of the big rolls
            if sec in ("build", "break") and kbar == 3:
                for k in range(8):
                    t = t_bar + 3.0 * SPB + k * SPB / 8.0
                    buses["snare"].add(t, SNARE, gain=SNARE_G * 0.62 * (0.55 + 0.06 * k))
                    midi_events.append((t / SPB, 0.05, 38, int(60 + 7 * k), 10))

        # ---------------- hats (techno 16ths + open offbeats + bright chip "tch")
        hat_lvl = {"intro": (0.45, 0.62, 0.78, 0.88), "A1": (0.82,), "A2": (0.88,),
                   "B1": (0.86,), "hook1": (1.0,), "hook2": (1.0,), "leadA": (1.0,),
                   "leadB": (1.0,), "hook3": (1.0,)}
        if sec in hat_lvl:
            hl = hat_lvl[sec][kbar] if len(hat_lvl[sec]) > 1 else hat_lvl[sec][0]
        elif sec == "break":
            hl = 0.55 if kbar < 2 else (0.72 if kbar == 2 else 0.85)
        elif sec == "build":
            hl = (0.62, 0.72, 0.84, 1.0)[kbar]
        elif sec == "ending":
            hl = 1.0 if kbar < 2 else 0.0
        else:
            hl = 0.0
        tch_lvl = {"intro": 0.22, "A1": 0.36, "A2": 0.42, "B1": 0.42, "hook1": 0.85,
                   "hook2": 0.85, "leadA": 0.80, "leadB": 0.80, "hook3": 0.90}.get(sec, 0.0)
        if sec == "build":
            tch_lvl = (0.30, 0.40, 0.55, 0.75)[kbar]
        elif sec == "break":
            tch_lvl = 0.25 if kbar >= 1 else 0.0
        elif sec == "ending":
            tch_lvl = 0.85 if kbar < 2 else 0.0
        if hl > 0.0:
            open_hat = hl >= 0.80 and not (sec in ("break", "build") and kbar < 2)
            eighth_only = (sec == "break" and kbar < 2) or (sec == "build" and kbar < 2) \
                or (sec == "intro" and kbar < 1)
            steps = range(0, 16, 2) if eighth_only else range(16)
            for s in steps:
                t = t_bar + s * SPB / 4.0
                if open_hat and s % 4 == 2:
                    buses["hats"].add(t, OHAT, gain=OPEN_G * hl, pan=-0.10)
                    midi_events.append((t / SPB, 0.25, 46, 92, 10))
                    continue
                if s % 4 == 2:
                    vel = 0.78
                elif s % 2 == 0:
                    vel = 0.44
                else:
                    vel = 0.28
                pan = 0.26 if s % 2 == 0 else -0.26
                sig = HAT if s % 4 != 2 else HAT2
                buses["hats"].add(t, sig, gain=HAT_G * hl * vel, pan=pan)
                midi_events.append((t / SPB, 0.1, 42, int(55 + 80 * vel * hl), 10))
        if tch_lvl > 0.0:
            for s in range(16):
                t = t_bar + s * SPB / 4.0
                vel = 0.95 if s % 4 == 2 else (0.60 if s % 2 == 0 else 0.45)
                pan = 0.34 if s % 2 == 0 else -0.34
                buses["tch"].add(t, TCH, gain=TCH_G * tch_lvl * vel, pan=pan)
                midi_events.append((t / SPB, 0.05, 42, int(40 + 60 * tch_lvl * vel), 10))
        # 32nd tch roll on the last beat before the drops
        if (sec in ("break", "build") and kbar == 3) or (sec == "hook3" and kbar == 7):
            for k in range(8):
                t = t_bar + 3.0 * SPB + k * SPB / 8.0
                buses["tch"].add(t, TCH, gain=TCH_G * (0.45 + 0.09 * k), pan=0.3 if k % 2 == 0 else -0.3)
                midi_events.append((t / SPB, 0.03, 42, int(45 + 8 * k), 10))

        # ---------------- offbeat tick (techno movement)
        tick_lvl = {"A2": 0.75, "hook2": 0.90, "hook3": 0.90, "leadA": 1.0, "leadB": 1.0}.get(sec, 0.0)
        if sec == "ending":
            tick_lvl = 0.9 if kbar < 2 else 0.0
        if tick_lvl:
            for b in range(4):
                t = t_bar + (b + 0.5) * SPB
                buses["perc"].add(t, TICK, gain=TICK_G * tick_lvl, pan=-0.30)
                midi_events.append((t / SPB, 0.1, 37, 82, 10))

        # ---------------- rolling 16th techno bass
        bass_lvl = {"A1": 0.84, "A2": 0.88, "B1": 0.82, "hook1": 1.0, "hook2": 1.0,
                    "leadA": 1.0, "leadB": 1.0, "hook3": 1.0}.get(sec, 0.0)
        if sec == "intro":
            bass_lvl = 0.72 if kbar < 2 else 0.85
        elif sec == "break":
            bass_lvl = 0.70 if kbar == 3 else 0.0
        elif sec == "build":
            bass_lvl = 0.88 if kbar == 3 else 0.0
        elif sec == "ending":
            bass_lvl = 1.0 if kbar < 2 else 0.0
        if bass_lvl:
            dur = 0.90 * SPB / 4.0
            for step, off in BASS_STEPS:
                t = t_bar + step * SPB / 4.0
                note = root + off
                sig = cached("bass", (note, round(dur, 4)), lambda: dsp.bass_note(note, dur))
                g = 1.0 if step % 4 == 0 else 0.88
                buses["bass"].add(t, sig, gain=BASS_G * bass_lvl * g)
                midi_events.append((t / SPB, 0.2, note, 96, 1))

        # ---------------- offbeat chord stab (techno)
        stab_lvl = {"A1": 0.72, "A2": 0.82, "B1": 0.68, "hook1": 1.0, "hook2": 1.0,
                    "leadA": 1.0, "leadB": 1.0, "hook3": 1.0}.get(sec, 0.0)
        if sec == "intro":
            stab_lvl = 0.60 if kbar >= 2 else 0.0
        elif sec == "ending":
            stab_lvl = 1.0 if kbar < 2 else 0.0
        if stab_lvl:
            key = (chord_name, 0.22)
            sig = cached("stab", key, lambda: dsp.stab(notes, dur=0.22))
            hits = [(0.5, 0.92), (2.5, 0.92)] if sec == "B1" else \
                [(0.5, 1.0), (1.5, 0.85), (2.5, 1.0), (3.5, 0.90)]
            for beat, vel in hits:
                t = t_bar + beat * SPB
                pan = 0.20 if int(beat) % 2 == 0 else -0.20
                buses["stab"].add(t, sig, gain=STAB_G * stab_lvl * vel, pan=pan)
                for m in notes:
                    midi_events.append((t / SPB, 0.4, m, int(85 * vel), 2))

        # ---------------- 16th-note chip arp
        arp_lvl = {"intro": 0.85, "A1": 0.50, "A2": 0.62, "B1": 0.70, "break": 0.90,
                   "hook1": 0.55, "hook2": 0.55, "leadA": 0.48, "leadB": 0.62,
                   "build": 0.90, "hook3": 0.60}.get(sec, 0.0)
        if sec == "ending":
            arp_lvl = 0.80 if kbar < 2 else 0.0
        if arp_lvl:
            tones = notes + [notes[0] + 12]
            for s in range(16):
                m = tones[ARP_IDX[s]]
                t = t_bar + s * SPB / 4.0
                sig = cached("arp", m, lambda: chip.arp_note(m, 0.11))
                vel = 0.85 if s % 4 == 0 else 0.55
                pan = 0.42 if s % 2 == 0 else -0.42
                buses["arp"].add(t, sig, gain=ARP_G * arp_lvl * vel, pan=pan)
                midi_events.append((t / SPB, 0.2, m, int(70 + 25 * vel), 3))

        # ---------------- pad (wide warm bed)
        pad_lvl = {"intro": 0.55, "A1": 0.50, "A2": 0.60, "B1": 0.85, "break": 1.0,
                   "hook1": 0.70, "hook2": 0.72, "leadA": 0.60, "leadB": 0.65,
                   "build": 1.0, "hook3": 0.78}.get(sec, 0.0)
        if sec == "ending":
            pad_lvl = 0.80 if kbar < 2 else 0.0
        if pad_lvl:
            key = (chord_name, round(4.0 * SPB, 4))
            sig = cached("pad", key, lambda: dsp.pad_chord(notes, 4.0 * SPB))
            buses["pad"].add(t_bar, sig, gain=PAD_G * pad_lvl)

        # ---------------- sustained chip chord
        chord_lvl = {"B1": 0.50, "break": 0.80, "build": 0.85, "hook2": 0.35, "hook3": 0.45}.get(sec, 0.0)
        if sec == "ending":
            chord_lvl = 0.60 if kbar < 2 else 0.0
        if chord_lvl:
            key = (chord_name, round(4.0 * SPB, 4))
            sig = cached("chord", key, lambda: chip.chord_note(notes, 4.0 * SPB))
            pan = 0.12 if bar % 2 == 0 else -0.12
            buses["chords"].add(t_bar, sig, gain=CHORD_G * chord_lvl, pan=pan)
            for m in notes:
                midi_events.append((t_bar / SPB, 3.8, m, 80, 2))

        # ---------------- FM bells (8th notes, high register)
        bell_lvl = {"B1": 0.85, "break": 0.80, "leadB": 0.55, "hook2": 0.42, "hook3": 0.50,
                    "build": 0.50}.get(sec, 0.0)
        if bell_lvl:
            tones = [notes[0] + 12, notes[1] + 12, notes[2] + 12, notes[0] + 24]
            for k, s in enumerate(range(0, 16, 2)):
                m = tones[BELL_IDX[k]]
                t = t_bar + s * SPB / 4.0
                sig = cached("bell", m, lambda: chip.bell_note(m, 0.5))
                vel = 0.85 if s in (0, 8) else 0.62
                pan = 0.45 if k % 2 == 0 else -0.45
                buses["bells"].add(t, sig, gain=BELL_G * bell_lvl * vel, pan=pan)
                midi_events.append((t / SPB, 0.5, m, 90, 5))

        # ---------------- chip lead melody (PIXEL HEART)
        lead_cfg = LEAD.get(sec) if kbar == 0 else None
        if lead_cfg is not None:
            mel, mel_lvl, oct_layer = lead_cfg
            for (b0, d, m) in mel:
                t = t_bar + b0 * SPB
                dur = max(0.06, d * SPB * 0.86)
                vib = d >= 0.75
                key = (m, round(dur, 3), vib, round(oct_layer, 2))
                sig = cached("lead", key, lambda: chip.lead_note(m, dur, duty=0.25, vibrato=vib,
                                                                octave_layer=oct_layer))
                buses["lead"].add(t, sig, gain=LEAD_G * mel_lvl)
                midi_events.append((t / SPB, d * 0.85, m, 100, 4))
        if sec == "build":
            for k, m in enumerate(BUILD_ARP[chord_name]):
                t = t_bar + k * SPB / 2.0
                dur = 0.45 * SPB
                key = (m, round(dur, 3), False, 0.0)
                sig = cached("lead", key, lambda: chip.lead_note(m, dur, duty=0.25, vibrato=False))
                vel = 1.0 if k in (0, 4) else 0.82
                buses["lead"].add(t, sig, gain=LEAD_G * 0.9 * vel)
                midi_events.append((t / SPB, 0.45, m, int(80 + 20 * vel), 4))
        if sec == "ending" and kbar == 0:
            for (b0, d, m) in END_TAIL:
                if b0 >= 8.0:
                    continue
                t = t_bar + b0 * SPB
                dur = max(0.06, d * SPB * 0.86)
                key = (m, round(dur, 3), d >= 0.75, 0.5)
                sig = cached("lead", key, lambda: chip.lead_note(m, dur, duty=0.25, vibrato=d >= 0.75,
                                                                octave_layer=0.5))
                buses["lead"].add(t, sig, gain=LEAD_G * 1.0)
                midi_events.append((t / SPB, d * 0.85, m, 100, 4))

        # ---------------- techno lead melody (PASTE THE FUTURE, +4 semitones = A minor)
        tl_lvl = TLEAD_SECTIONS.get(sec) if kbar == 0 else None
        if tl_lvl is not None:
            for (b0, d, m, vel) in PTF_LEAD:
                t = t_bar + b0 * SPB
                dur = max(0.07, d * SPB * 0.9)
                mm = m + 4
                key = (mm, round(dur, 3))
                sig = cached("tlead", key, lambda: dsp.lead_note(mm, dur))
                buses["tlead"].add(t, sig, gain=TLEAD_G * tl_lvl * vel)
                midi_events.append((t / SPB, d * 0.9, mm, int(80 + 20 * vel), 4))

        # ---------------- coin blips (PIXEL HEART signature)
        for (csec, cbar), cg in COINS:
            if sec == csec and kbar == cbar:
                t = t_bar + 3.0 * SPB
                buses["coin"].add(t, COIN, gain=COIN_G * cg, pan=0.10)
                midi_events.append((t / SPB, 0.8, 76, 95, 5))

        # ---------------- tom fills on the bar before each new part
        fill = None
        if kbar == 5:
            if sec in ("A1", "B1", "hook1", "hook2", "leadA", "leadB", "hook3"):
                fill = [(10, "hi", 0.80), (12, "mid", 0.90), (14, "lo", 1.0)]
        if sec == "A2" and kbar == 7:
            fill = [(10, "hi", 0.80), (12, "mid", 0.90), (14, "lo", 1.0)]
        if fill:
            for s, key_name, g in fill:
                t = t_bar + s * SPB / 4.0
                buses["toms"].add(t, TOM[key_name], gain=TOM_G * g, pan=-0.2 if key_name == "hi" else 0.2)
                midi_events.append((t / SPB, 0.2, {"hi": 50, "mid": 47, "lo": 45}[key_name],
                                    int(85 + 15 * g), 10))

    # ---------------- crashes, risers and impacts
    for bar, g in CRASHES:
        buses["crash"].add(bar * BAR, CRASH, gain=CRASH_G * g, pan=0.1 if bar % 8 else -0.1)
        midi_events.append((bar * 4.0, 0.5, 49, 95, 10))
    for start_bar, bars, g in RISERS:
        buses["fx"].add(start_bar * BAR, dsp.riser(bars * BAR), gain=g * FX_G)
    for bar, g in IMPACTS:
        buses["fx"].add(bar * BAR, IMPACT, gain=g * FX_G)

    # ---------------- ending: BANG, BANG, BANG, BOOOOM
    t78 = (SEC_START["ending"] + 2) * BAR                 # 124.8 s
    bangs = [(t78, 1.00, False), (t78 + 2 * SPB, 0.95, False),
             (t78 + 3 * SPB, 1.00, False), (t78 + 4 * SPB, 1.28, True)]
    BANG_STAB = dsp.stab([60, 64, 67, 72], dur=0.50, cutoff=2600.0)
    BANG_STAB_LONG = dsp.stab([60, 64, 67, 72], dur=1.60, cutoff=2600.0)
    BANG_CHORD = chip.chord_note([60, 64, 67, 72], 1.5)
    BANG_BASS = dsp.bass_note(36, 0.62)
    BANG_LEAD = chip.lead_note(84, 1.25, duty=0.25, vibrato=True, octave_layer=0.55)
    BANG_LEAD_S = chip.lead_note(88, 0.40, duty=0.25, vibrato=False)
    BANG_IMPACT_S = dsp.impact(dur=0.75, seed=59)
    # held C major bed under the bangs, so the gap between hits is never empty
    END_BED_PAD = dsp.pad_chord([60, 64, 67], 3.0 * SPB, attack=0.02, release=0.5)
    END_BED_CHORD = chip.chord_note([60, 64, 67], 3.0 * SPB)
    buses["pad"].add(t78, END_BED_PAD, gain=PAD_G * 0.85)
    buses["chords"].add(t78, END_BED_CHORD, gain=CHORD_G * 0.80)
    for t, g, full in bangs:
        buses["kick"].add(t, KICK, gain=1.02 * g)
        kick_hits.append(_sample(t))
        midi_events.append((t / SPB, 0.25, 36, 127, 10))
        buses["clap"].add(t, CLAP, gain=CLAP_G * 1.15 * g)
        buses["snare"].add(t, SNARE, gain=SNARE_G * 1.15 * g)
        buses["crash"].add(t, CRASH, gain=CRASH_G * (0.80 if full else 0.45) * g)
        midi_events.append((t / SPB, 0.3, 38, 120, 10))
        buses["stab"].add(t, BANG_STAB_LONG if full else BANG_STAB, gain=STAB_G * (1.15 if full else 0.95) * g)
        buses["bass"].add(t, BANG_BASS, gain=BASS_G * 0.95 * g)
        for m in (60, 64, 67, 72):
            midi_events.append((t / SPB, 0.5 if not full else 1.5, m, 110, 2))
        if full:
            buses["fx"].add(t, BOOM, gain=1.00)
            buses["fx"].add(t, IMPACT, gain=0.62)
            buses["chords"].add(t, BANG_CHORD, gain=CHORD_G * 1.5)
            buses["lead"].add(t, BANG_LEAD, gain=LEAD_G * 1.20)
            midi_events.append((t / SPB, 2.2, 84, 115, 4))
        else:
            buses["fx"].add(t, BANG_IMPACT_S, gain=0.50 * g)
            buses["lead"].add(t, BANG_LEAD_S, gain=LEAD_G * 0.85)

    # ================================================================ mixdown
    sc_hard = dsp.sidechain_curve(n, kick_hits, depth=0.72, release=0.12)
    sc_soft = dsp.sidechain_curve(n, kick_hits, depth=0.42, release=0.15)

    kick_bus = dsp.soft_limit(buses["kick"].buf, ceiling=0.98, knee=0.9)
    snare_bus = dsp.hp(buses["snare"].buf, 150.0, 2)
    clap_bus = dsp.hp(buses["clap"].buf, 200.0, 2)
    hats_bus = dsp.hp(buses["hats"].buf, 320.0, 2)
    tch_bus = dsp.hp(buses["tch"].buf, 600.0, 2)
    toms_bus = dsp.hp(buses["toms"].buf, 60.0, 2)
    crash_bus = dsp.hp(buses["crash"].buf, 300.0, 2)
    perc_bus = dsp.hp(buses["perc"].buf, 300.0, 2)
    coin_bus = dsp.hp(buses["coin"].buf, 300.0, 2)
    coin_bus = dsp.with_delay(coin_bus, 0.5 * SPB, feedback=0.30, mix=0.18, taps=4, damp=6000.0)

    bass_bus = dsp.lp(dsp.hp(buses["bass"].buf, 30.0, 2), 1500.0, 2) * sc_hard[:, None]

    stab_bus = dsp.hp(buses["stab"].buf, 180.0, 2) * (0.40 + 0.60 * sc_soft[:, None])
    stab_bus = dsp.with_delay(stab_bus, 0.75 * SPB, feedback=0.32, mix=0.20, taps=5, damp=5500.0)

    arp_bus = dsp.hp(buses["arp"].buf, 220.0, 2) * (0.55 + 0.45 * sc_soft[:, None])
    arp_bus = dsp.with_delay(arp_bus, 0.5 * SPB, feedback=0.34, mix=0.22, taps=5, damp=5500.0)

    lead_bus = dsp.hp(buses["lead"].buf, 160.0, 2) * (0.62 + 0.38 * sc_soft[:, None])
    lead_bus = dsp.with_delay(lead_bus, 0.75 * SPB, feedback=0.30, mix=0.18, taps=5, damp=6000.0)

    tlead_bus = dsp.hp(buses["tlead"].buf, 200.0, 2) * (0.60 + 0.40 * sc_soft[:, None])
    tlead_bus = dsp.with_delay(tlead_bus, 0.5 * SPB, feedback=0.42, mix=0.28, taps=6, damp=4500.0)

    bells_bus = dsp.hp(buses["bells"].buf, 260.0, 2) * (0.70 + 0.30 * sc_soft[:, None])
    bells_bus = dsp.with_delay(bells_bus, 0.75 * SPB, feedback=0.38, mix=0.24, taps=5, damp=6500.0)

    pad_bus = dsp.hp(buses["pad"].buf, 170.0, 2) * (0.50 + 0.50 * sc_soft[:, None])

    chords_bus = dsp.hp(dsp.lp(buses["chords"].buf, 6500.0, 2), 160.0, 2) * (0.58 + 0.42 * sc_soft[:, None])

    fx_bus = buses["fx"].buf.copy()

    # reverb send
    ir = dsp.make_ir(duration=1.8, decay=0.40, damp=6500.0)
    send = (0.16 * clap_bus + 0.10 * snare_bus + 0.12 * stab_bus + 0.10 * arp_bus
            + 0.14 * lead_bus + 0.16 * tlead_bus + 0.28 * bells_bus + 0.14 * pad_bus
            + 0.12 * chords_bus + 0.10 * coin_bus + 0.08 * fx_bus)
    reverb_bus = dsp.with_reverb(send, ir, mix=1.0) - send

    stems = {
        "kick": kick_bus, "snare": snare_bus, "clap": clap_bus, "hats": hats_bus, "tch": tch_bus,
        "toms": toms_bus, "crash": crash_bus, "perc": perc_bus, "coin": coin_bus, "bass": bass_bus,
        "stab": stab_bus, "arp": arp_bus, "lead": lead_bus, "tlead": tlead_bus, "bells": bells_bus,
        "pad": pad_bus, "chords": chords_bus, "fx": fx_bus, "reverb": reverb_bus,
    }
    mix = sum(stems.values())

    # ================================================================ master
    mix = dsp.hp(mix, 26.0, 2)
    _fade_in(mix, 0.03)
    _fade_out(mix, 0.60)
    rms = float(np.sqrt(np.mean(mix ** 2)))
    mix *= dsp.db(MASTER_RMS_DB) / max(rms, 1e-12)
    mix = dsp.soft_limit(mix, ceiling=dsp.db(CEILING_DB), knee=0.72)
    mix = dsp.limiter(mix, ceiling=dsp.db(LIMIT_DB), lookahead_ms=4.0, release_ms=110.0)
    mix, tp = _true_peak_trim(mix, TP_DB)

    # ================================================================ write files
    wav_path = out_dir / f"{FILE_STEM}.wav"
    sf.write(str(wav_path), mix.astype(np.float32), SR, subtype="PCM_24")

    mid_path = out_dir / f"{FILE_STEM}.mid"
    write_midi(mid_path, midi_events, bpm=BPM)

    stem_dir = None
    if write_stems:
        stem_dir = out_dir / f"{FILE_STEM}_stems"
        stem_dir.mkdir(exist_ok=True)
        for name, buf in stems.items():
            peak = float(np.max(np.abs(buf)))
            data = buf / peak * 0.98 if peak > 0.99 else buf
            sf.write(str(stem_dir / f"{name}.wav"), data.astype(np.float32), SR, subtype="PCM_24")

    stats = {"bpm": BPM, "bars": TOTAL_BARS, "duration_s": len(mix) / SR,
             "peak": float(np.max(np.abs(mix))), "true_peak": tp,
             "rms": float(np.sqrt(np.mean(mix ** 2))),
             "stems": {k: float(np.sqrt(np.mean(v ** 2))) for k, v in stems.items()}}
    if verbose:
        print(f"[CTRL-V] '{TRACK_NAME}' (PIXEL HEART + PASTE THE FUTURE) - {TOTAL_BARS} bars, "
              f"{stats['duration_s']:.2f} s, peak {stats['peak']:.3f}, rms {stats['rms']:.3f}")
    return {"wav": wav_path, "midi": mid_path, "stems_dir": stem_dir, "stats": stats}
