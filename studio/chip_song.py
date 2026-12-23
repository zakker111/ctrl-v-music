"""CTRL-V - PIXEL HEART. A 16-bit style game music track.

144 BPM, C major, 90 bars = exactly 150.0 s (2:30).
Structure:
  intro 4 | A1 8 | A2 8 | B1 8 | chorus1 8 | A3 8 | B2 8 | chorus2 8
  bridge 8 | build 8 | chorus3 8 | outro 6
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from . import chip, dsp
from .dsp import SR
from .midi_export import write_midi

TRACK_NAME = "PIXEL HEART"
ARTIST = "CTRL-V"
FILE_STEM = "CTRL-V_PIXEL_HEART"

BPM = 144
SPB = 60.0 / BPM            # 0.416667 s per beat
BAR = 4.0 * SPB             # 1.666667 s per bar
TOTAL_BARS = 90             # 90 bars = 150.0 s

SECTIONS = [("intro", 4), ("A1", 8), ("A2", 8), ("B1", 8), ("chorus1", 8),
            ("A3", 8), ("B2", 8), ("chorus2", 8), ("bridge", 8), ("build", 8),
            ("chorus3", 8), ("outro", 6)]

SECTION_AT = {}
SEC_START = {}
_bar = 0
for _name, _len in SECTIONS:
    SEC_START[_name] = _bar
    for _i in range(_len):
        SECTION_AT[_bar + _i] = (_name, _i, _len)
    _bar += _len
assert _bar == TOTAL_BARS

# ---------------------------------------------------------------- harmony
CHORDS = {
    "C":  {"root": 36, "notes": [60, 64, 67]},   # C4 E4 G4
    "G":  {"root": 43, "notes": [59, 62, 67]},   # B3 D4 G4
    "Am": {"root": 45, "notes": [57, 60, 64]},   # A3 C4 E4
    "F":  {"root": 41, "notes": [57, 60, 65]},   # A3 C4 F4
    "Em": {"root": 40, "notes": [59, 64, 67]},   # B3 E4 G4
}
PROG = {
    "intro":  ["C", "G", "Am", "F"],
    "A":      ["C", "Am", "F", "G", "C", "Am", "F", "G"],
    "B":      ["F", "G", "Em", "Am", "F", "G", "C", "C"],
    "chorus": ["C", "G", "Am", "F", "C", "G", "F", "C"],
    "bridge": ["Am", "F", "C", "G", "Am", "F", "G", "G"],
    "build":  ["F", "G", "Am", "G", "F", "G", "C", "G"],
    "outro":  ["C", "G", "Am", "F", "C", "C"],
}


def section_prog(sec):
    if sec in ("A1", "A2", "A3"):
        return PROG["A"]
    if sec in ("B1", "B2"):
        return PROG["B"]
    if sec in ("chorus1", "chorus2", "chorus3"):
        return PROG["chorus"]
    return PROG[sec]


# ---------------------------------------------------------------- melodies
# (beat_in_phrase, duration_beats, midi). C major, C5 = 72, C6 = 84.

A_MELODY = [
    (0.0, 0.5, 79), (0.5, 0.5, 76), (1.0, 0.5, 79), (1.5, 1.0, 84), (2.5, 0.5, 83), (3.0, 0.5, 81), (3.5, 0.5, 79),
    (4.0, 0.5, 81), (4.5, 0.5, 76), (5.0, 0.5, 81), (5.5, 1.0, 84), (6.5, 0.5, 83), (7.0, 0.5, 81), (7.5, 0.5, 76),
    (8.0, 0.5, 77), (8.5, 0.5, 81), (9.0, 0.5, 84), (9.5, 0.5, 81), (10.0, 0.5, 77), (10.5, 0.5, 81), (11.0, 0.5, 84), (11.5, 0.5, 86),
    (12.0, 1.0, 83), (13.0, 0.5, 86), (13.5, 0.5, 83), (14.0, 1.0, 79), (15.0, 0.5, 74), (15.5, 0.5, 79),
    (16.0, 0.5, 76), (16.5, 0.5, 79), (17.0, 0.5, 84), (17.5, 1.0, 79), (18.5, 0.5, 76), (19.0, 0.5, 79), (19.5, 0.5, 84),
    (20.0, 1.0, 81), (21.0, 0.5, 76), (21.5, 0.5, 81), (22.0, 1.0, 84), (23.0, 1.0, 81),
    (24.0, 0.5, 81), (24.5, 0.5, 84), (25.0, 0.5, 81), (25.5, 0.5, 77), (26.0, 1.0, 81), (27.0, 0.5, 79), (27.5, 0.5, 77),
    (28.0, 1.0, 79), (29.0, 0.5, 83), (29.5, 0.5, 86), (30.0, 0.5, 79), (30.5, 0.5, 81), (31.0, 1.0, 83),
]

B_MELODY = [
    (0.0, 0.5, 77), (0.5, 0.5, 81), (1.0, 0.5, 84), (1.5, 1.0, 89), (2.5, 0.5, 88), (3.0, 0.5, 86), (3.5, 0.5, 84),
    (4.0, 0.5, 86), (4.5, 0.5, 83), (5.0, 0.5, 79), (5.5, 1.0, 83), (6.5, 0.5, 86), (7.0, 0.5, 88), (7.5, 0.5, 86),
    (8.0, 1.0, 88), (9.0, 0.5, 83), (9.5, 0.5, 79), (10.0, 0.5, 83), (10.5, 0.5, 88), (11.0, 0.5, 86), (11.5, 0.5, 83),
    (12.0, 1.0, 84), (13.0, 0.5, 81), (13.5, 0.5, 76), (14.0, 1.0, 81), (15.0, 0.5, 84), (15.5, 0.5, 88),
    (16.0, 1.0, 89), (17.0, 0.5, 88), (17.5, 0.5, 84), (18.0, 0.5, 81), (18.5, 0.5, 84), (19.0, 0.5, 89), (19.5, 0.5, 88),
    (20.0, 1.0, 86), (21.0, 0.5, 83), (21.5, 0.5, 86), (22.0, 1.0, 91), (23.0, 1.0, 86),
    (24.0, 0.5, 88), (24.5, 0.5, 84), (25.0, 0.5, 79), (25.5, 0.5, 84), (26.0, 0.5, 88), (26.5, 0.5, 86), (27.0, 0.5, 84), (27.5, 0.5, 83),
    (28.0, 2.0, 84), (30.0, 0.5, 79), (30.5, 0.5, 84), (31.0, 1.0, 88),
]
# note: B_MELODY bar 6 has G6 (91) which is fine on FM/pulse (1568 Hz)

CHORUS_MELODY = [
    (0.0, 0.5, 79), (0.5, 0.5, 79), (1.0, 0.5, 76), (1.5, 0.5, 79), (2.0, 1.0, 84), (3.0, 0.5, 83), (3.5, 0.5, 81),
    (4.0, 1.0, 79), (5.0, 0.5, 74), (5.5, 0.5, 79), (6.0, 1.0, 83), (7.0, 0.5, 81), (7.5, 0.5, 79),
    (8.0, 0.5, 81), (8.5, 0.5, 81), (9.0, 0.5, 76), (9.5, 0.5, 81), (10.0, 1.0, 84), (11.0, 0.5, 83), (11.5, 0.5, 84),
    (12.0, 1.0, 86), (13.0, 0.5, 84), (13.5, 0.5, 81), (14.0, 1.0, 77), (15.0, 0.5, 81), (15.5, 0.5, 84),
    (16.0, 1.0, 88), (17.0, 0.5, 86), (17.5, 0.5, 84), (18.0, 1.0, 79), (19.0, 1.0, 84),
    (20.0, 1.0, 86), (21.0, 0.5, 83), (21.5, 0.5, 86), (22.0, 1.0, 79), (23.0, 0.5, 83), (23.5, 0.5, 86),
    (24.0, 0.5, 84), (24.5, 0.5, 81), (25.0, 0.5, 84), (25.5, 0.5, 89), (26.0, 0.5, 88), (26.5, 0.5, 84), (27.0, 0.5, 81), (27.5, 0.5, 84),
    (28.0, 0.5, 79), (28.5, 0.5, 84), (29.0, 0.5, 88), (29.5, 0.5, 86), (30.0, 2.0, 84),
]

BRIDGE_MELODY = [
    (0.0, 2.0, 81), (2.0, 1.0, 88), (3.0, 1.0, 84),
    (4.0, 2.0, 77), (6.0, 1.0, 84), (7.0, 1.0, 81),
    (8.0, 2.0, 79), (10.0, 1.0, 88), (11.0, 1.0, 84),
    (12.0, 2.0, 86), (14.0, 1.0, 83), (15.0, 1.0, 79),
    (16.0, 1.5, 88), (17.5, 0.5, 86), (18.0, 1.0, 84), (19.0, 1.0, 81),
    (20.0, 1.5, 84), (21.5, 0.5, 81), (22.0, 1.0, 77), (23.0, 1.0, 81),
    (24.0, 1.0, 83), (25.0, 1.0, 86), (26.0, 1.0, 91), (27.0, 0.5, 89), (27.5, 0.5, 88),
    (28.0, 1.0, 86), (29.0, 1.0, 83), (30.0, 1.0, 79), (31.0, 0.5, 83), (31.5, 0.5, 86),
]

# Build section: rising 8th-note arpeggio figures per chord
BUILD_ARP = {
    "F":  [77, 81, 84, 81, 77, 81, 84, 89],
    "G":  [79, 83, 86, 83, 79, 83, 86, 83],
    "Am": [81, 84, 88, 84, 81, 84, 88, 84],
    "C":  [76, 79, 84, 79, 76, 79, 84, 88],
}

BASS_PATTERN_8TH = [(0, 0, 2), (2, 0, 2), (4, 12, 2), (6, 0, 2),
                    (8, 0, 2), (10, 12, 2), (12, 0, 2), (14, 7, 2)]
BASS_PATTERN_DRIVE = [(0, 0, 2), (2, 0, 1), (3, 0, 1), (4, 12, 2), (6, 0, 1), (7, 0, 1),
                      (8, 0, 2), (10, 12, 1), (11, 0, 1), (12, 0, 2), (14, 7, 1), (15, 12, 1)]
ARP_IDX = [0, 1, 2, 3, 2, 1, 2, 1, 0, 1, 2, 3, 2, 1, 2, 1]
BELL_IDX = [0, 1, 2, 3, 2, 1, 2, 1]

# Stem gains (linear, pre-master)
KICK_GAIN = 0.85
SNARE_GAIN = 0.90
HAT_GAIN = 0.42
OPEN_GAIN = 0.30
TOMS_GAIN = 0.55
CRASH_GAIN = 0.42
COIN_GAIN = 0.50
BASS_GAIN = 0.62
LEAD_GAIN = 0.38
ARP_GAIN = 0.58
CHORD_GAIN = 0.40
BELL_GAIN = 0.26
FX_GAIN = 0.24

MASTER_RMS_DB = -13.5
CEILING = dsp.db(-1.5)


def _sample(t):
    return int(round(t * SR))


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


def _fade_in(x, seconds):
    k = min(int(seconds * SR), len(x))
    x[:k] *= (np.sin(np.linspace(0.0, np.pi / 2.0, k)) ** 2)[:, None]
    return x


def _fade_out(x, seconds):
    k = min(int(seconds * SR), len(x))
    x[len(x) - k:] *= (np.cos(np.linspace(0.0, np.pi / 2.0, k)) ** 2)[:, None]
    return x


def build_song(out_dir="songs", write_stems=True, verbose=True):
    """Render the full track. Returns a dict with file paths and stats."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    n = _sample(TOTAL_BARS * BAR)          # 6_615_000 samples = 150.0 s
    names = ["kick", "snare", "hats", "toms", "crash", "coin", "bass",
             "lead", "arp", "chords", "bells", "fx"]
    buses = {k: Bus(n) for k in names}
    kick_hits = []
    midi_events = []                       # (time_beats, dur_beats, note, velocity, channel)

    KICK = chip.kick()
    SNARE = chip.snare()
    HAT = chip.hat(open_=False)
    OHAT = chip.hat(open_=True)
    CRASH = chip.crash()
    COIN = chip.coin()
    TOM = {"hi": chip.tom(160.0), "mid": chip.tom(120.0), "lo": chip.tom(90.0)}
    bass_cache, lead_cache, arp_cache, chord_cache, bell_cache = {}, {}, {}, {}, {}

    # ================================================================ arrangement
    for bar in range(TOTAL_BARS):
        sec, kbar, slen = SECTION_AT[bar]
        t_bar = bar * BAR
        chord_name = section_prog(sec)[kbar]
        chord = CHORDS[chord_name]
        root, notes = chord["root"], chord["notes"]

        # ---- kick
        kick_steps = []
        if sec == "intro":
            kick_steps = [0, 8]
        elif sec in ("A1", "A2", "A3"):
            kick_steps = [0, 6, 8]
        elif sec in ("B1", "B2"):
            kick_steps = [0, 6, 8] + ([14] if kbar >= 4 else [])
        elif sec in ("chorus1", "chorus2", "chorus3"):
            kick_steps = [0, 4, 8, 12]
        elif sec == "bridge":
            kick_steps = [0, 8]
        elif sec == "build":
            kick_steps = [0, 6, 8] if kbar < 4 else [0, 4, 8, 12]
        elif sec == "outro":
            if kbar < 4:
                kick_steps = [0, 6, 8]
            elif kbar == 4:
                kick_steps = [0, 8]
        for s in kick_steps:
            t = t_bar + s * SPB / 4.0
            g = 1.0 if s in (0, 8) else 0.85
            buses["kick"].add(t, KICK, gain=KICK_GAIN * g)
            kick_hits.append(_sample(t))
            midi_events.append((t / SPB, 0.2, 36, int(100 * g + 8), 10))

        # ---- snare
        snare_hits = []
        if sec == "intro":
            if kbar == slen - 1:
                snare_hits = [(8, 0.55), (10, 0.65), (12, 0.75), (13, 0.82), (14, 0.9), (15, 1.0)]
        elif sec in ("A1", "A2", "A3", "B1", "B2", "chorus1", "chorus2", "chorus3"):
            snare_hits = [(4, 1.0), (12, 1.0)]
            if sec in ("B1", "B2") and kbar >= 4:
                snare_hits += [(7, 0.35), (15, 0.35)]
        elif sec == "bridge":
            snare_hits = [(8, 1.0)]
            if kbar == slen - 1:
                snare_hits = [(8, 0.8), (10, 0.82), (11, 0.86), (12, 0.9), (13, 0.94), (14, 0.97), (15, 1.0)]
        elif sec == "build":
            if kbar < 7:
                snare_hits = [(4, 1.0), (12, 1.0)]
            else:
                snare_hits = [(8, 0.6), (10, 0.68), (12, 0.78), (13, 0.85), (14, 0.93), (15, 1.0)]
        elif sec == "outro":
            if kbar < 4:
                snare_hits = [(4, 1.0), (12, 1.0)]
        for s, g in snare_hits:
            t = t_bar + s * SPB / 4.0
            buses["snare"].add(t, SNARE, gain=SNARE_GAIN * g)
            midi_events.append((t / SPB, 0.15, 38, int(90 + 30 * g), 10))

        # ---- hats
        hat16 = None
        open_lvl = 0.0
        if sec == "intro":
            hat16 = 1.0
        elif sec in ("A1", "A3"):
            hat16 = 0.9
        elif sec == "A2":
            hat16 = 1.0
        elif sec in ("B1", "B2"):
            hat16, open_lvl = 1.0, 0.9
        elif sec in ("chorus1", "chorus2", "chorus3"):
            hat16, open_lvl = 1.0, 1.0
        elif sec == "bridge":
            hat16 = 0.7
        elif sec == "build":
            hat16 = 0.8 if kbar < 4 else 1.0
            open_lvl = 0.9 if kbar >= 4 else 0.0
        elif sec == "outro":
            if kbar < 4:
                hat16, open_lvl = 0.9, 0.8
            elif kbar == 4:
                hat16 = 0.7
        if hat16:
            if (sec == "intro" and kbar < 2) or sec == "bridge" or (sec == "build" and kbar < 4):
                hat_steps = range(0, 16, 2)          # 8th notes
            else:
                hat_steps = range(16)                # 16th notes
            for s in hat_steps:
                t = t_bar + s * SPB / 4.0
                if open_lvl and s % 4 == 2:
                    continue
                if s % 4 == 2:
                    vel = 0.80
                elif s % 2 == 0:
                    vel = 0.42
                else:
                    vel = 0.24
                pan = 0.30 if s % 2 == 0 else -0.30
                buses["hats"].add(t, HAT, gain=HAT_GAIN * hat16 * vel, pan=pan)
                midi_events.append((t / SPB, 0.1, 42, int(55 + 80 * vel * hat16), 10))
        if open_lvl:
            for b in range(4):
                t = t_bar + (b + 0.5) * SPB
                buses["hats"].add(t, OHAT, gain=OPEN_GAIN * open_lvl, pan=-0.12)
                midi_events.append((t / SPB, 0.2, 46, 95, 10))

        # ---- bass
        bass_on = not (sec == "outro" and kbar >= 5)
        if bass_on:
            if sec == "bridge":
                steps = [(0, 0, 4), (8, 0, 4)]
            elif sec == "outro" and kbar == 4:
                steps = [(0, 0, 8)]
            elif sec in ("chorus1", "chorus2", "chorus3", "outro"):
                steps = BASS_PATTERN_DRIVE
            else:
                steps = BASS_PATTERN_8TH
            for s, off, length in steps:
                t = t_bar + s * SPB / 4.0
                dur = max(0.06, length * SPB / 4.0 * 0.9)
                note = root + off
                key = (note, round(dur, 4))
                if key not in bass_cache:
                    bass_cache[key] = chip.fm_bass_note(note, dur)
                g = 1.0 if s % 8 == 0 else 0.86
                buses["bass"].add(t, bass_cache[key], gain=BASS_GAIN * g)
                midi_events.append((t / SPB, length * 0.85 * 0.25, note, 100, 1))

        # ---- arp (16th-note chord tones)
        arp_lvl = {"intro": 1.0, "A1": 0.55, "A2": 0.72, "A3": 0.75, "B1": 0.5, "B2": 0.55,
                   "chorus1": 0.0, "chorus2": 0.45, "chorus3": 0.5, "bridge": 0.95,
                   "build": 0.0, "outro": 0.85}.get(sec, 0.0)
        if sec == "outro" and kbar >= 4:
            arp_lvl = 0.0
        if arp_lvl:
            tones = notes + [notes[0] + 12]
            for s in range(16):
                m = tones[ARP_IDX[s]]
                t = t_bar + s * SPB / 4.0
                if m not in arp_cache:
                    arp_cache[m] = chip.arp_note(m, 0.11)
                vel = 0.85 if s % 4 == 0 else 0.55
                pan = 0.55 if s % 2 == 0 else -0.55
                buses["arp"].add(t, arp_cache[m], gain=ARP_GAIN * arp_lvl * vel, pan=pan)
                midi_events.append((t / SPB, 0.2, m, int(70 + 25 * vel), 3))

        # ---- chords (sustained pulse chords)
        chord_lvl = 0.0
        if sec in ("chorus1", "chorus2", "chorus3"):
            chord_lvl = 1.0
            if sec == "chorus1" and kbar == 7:
                chord_lvl = 1.0
        elif sec == "B2" and kbar >= 4:
            chord_lvl = 0.65
        elif sec == "bridge":
            chord_lvl = 0.9
        elif sec == "build":
            chord_lvl = 0.85
        elif sec == "outro":
            chord_lvl = 0.85 if kbar < 4 else (0.95 if kbar == 4 else 0.0)
        if chord_lvl:
            ckey = (chord_name, round(4.0 * SPB, 4))
            if ckey not in chord_cache:
                chord_cache[ckey] = chip.chord_note(notes, 4.0 * SPB)
            pan = 0.12 if bar % 2 == 0 else -0.12
            buses["chords"].add(t_bar, chord_cache[ckey], gain=CHORD_GAIN * chord_lvl, pan=pan)
            for m in notes:
                midi_events.append((t_bar / SPB, 3.8, m, 80, 2))

        # ---- FM bells (8th notes, high register)
        bell_lvl = 1.0 if sec == "bridge" else (0.55 if sec in ("chorus2", "chorus3") else 0.0)
        if bell_lvl:
            tones = [notes[0] + 12, notes[1] + 12, notes[2] + 12, notes[0] + 24]
            for k, s in enumerate(range(0, 16, 2)):
                m = tones[BELL_IDX[k]]
                t = t_bar + s * SPB / 4.0
                if m not in bell_cache:
                    bell_cache[m] = chip.bell_note(m, 0.55)
                vel = 0.85 if s in (0, 8) else 0.6
                pan = 0.45 if k % 2 == 0 else -0.45
                buses["bells"].add(t, bell_cache[m], gain=BELL_GAIN * bell_lvl * vel, pan=pan)
                midi_events.append((t / SPB, 0.5, m, 90, 5))

        # ---- lead melodies (each 8-bar phrase starts at the first bar of its section)
        mel = None
        mel_lvl = 1.0
        oct_layer = 0.0
        if kbar == 0:
            if sec in ("A1", "A2", "A3"):
                mel = A_MELODY
            elif sec in ("B1", "B2"):
                mel = B_MELODY
            elif sec in ("chorus1", "chorus2"):
                mel = CHORUS_MELODY
            elif sec == "chorus3":
                mel = CHORUS_MELODY
                oct_layer = 0.55
            elif sec == "bridge":
                mel, mel_lvl = BRIDGE_MELODY, 0.9
            elif sec == "outro":
                mel = [(b, d, m) for (b, d, m) in CHORUS_MELODY if b < 16]
                mel_lvl = 0.95

        if sec == "build":
            # rising 8th-note arpeggio lead
            for k, m in enumerate(BUILD_ARP[chord_name]):
                t = t_bar + k * SPB / 2.0
                dur = 0.45 * SPB
                key = (m, round(dur, 3), 0.25, False, 0.0)
                if key not in lead_cache:
                    lead_cache[key] = chip.lead_note(m, dur, duty=0.25, vibrato=False)
                vel = 1.0 if k in (0, 4) else 0.82
                buses["lead"].add(t, lead_cache[key], gain=LEAD_GAIN * 0.9 * vel)
                midi_events.append((t / SPB, 0.45, m, int(80 + 20 * vel), 4))
        elif mel is not None:
            for (b0, d, m) in mel:
                t = t_bar + b0 * SPB
                dur = max(0.06, d * SPB * 0.88)
                vib = d >= 0.75
                key = (m, round(dur, 3), 0.25, vib, round(oct_layer, 2))
                if key not in lead_cache:
                    lead_cache[key] = chip.lead_note(m, dur, duty=0.25, vibrato=vib, octave_layer=oct_layer)
                buses["lead"].add(t, lead_cache[key], gain=LEAD_GAIN * mel_lvl)
                midi_events.append((t / SPB, d * 0.85, m, 100, 4))
        elif sec == "outro" and kbar == 4:
            # final held note
            dur = 3.2 * SPB * 0.88
            key = (84, round(dur, 3), 0.25, True, 0.0)
            if key not in lead_cache:
                lead_cache[key] = chip.lead_note(84, dur, duty=0.25, vibrato=True)
            buses["lead"].add(t_bar, lead_cache[key], gain=LEAD_GAIN * 1.0)
            midi_events.append((t_bar / SPB, 3.0, 84, 105, 4))

        # ---- coin blips (signature)
        if sec == "intro" and kbar == slen - 1:
            buses["coin"].add(t_bar + 3.0 * SPB, COIN, gain=COIN_GAIN * 0.6, pan=0.1)
            midi_events.append(((t_bar + 3.0 * SPB) / SPB, 0.8, 76, 85, 5))
        elif sec in ("chorus1", "chorus2", "chorus3") and kbar == 7:
            buses["coin"].add(t_bar + 3.0 * SPB, COIN, gain=COIN_GAIN * 0.85, pan=0.1)
            midi_events.append(((t_bar + 3.0 * SPB) / SPB, 0.8, 76, 95, 5))
        elif sec == "outro" and kbar == 4:
            buses["coin"].add(t_bar + 3.5 * SPB, COIN, gain=COIN_GAIN * 1.0, pan=0.1)
            midi_events.append(((t_bar + 3.5 * SPB) / SPB, 0.8, 76, 100, 5))

    # ---- tom fills
    fills = [
        (SEC_START["A2"] + 7, [(10, "hi", 0.8), (12, "mid", 0.9), (14, "lo", 1.0)]),
        (SEC_START["B1"] + 7, [(8, "hi", 0.7), (10, "mid", 0.8), (12, "hi", 0.85), (13, "mid", 0.9), (14, "lo", 0.95), (15, "lo", 1.0)]),
        (SEC_START["B2"] + 7, [(10, "hi", 0.8), (12, "mid", 0.9), (14, "lo", 1.0)]),
        (SEC_START["build"] + 7, [(8, "hi", 0.75), (10, "mid", 0.8), (12, "hi", 0.85), (13, "mid", 0.9), (14, "lo", 0.95), (15, "lo", 1.0)]),
    ]
    for bar_idx, hits in fills:
        for s, key, g in hits:
            t = bar_idx * BAR + s * SPB / 4.0
            buses["toms"].add(t, TOM[key], gain=TOMS_GAIN * g)
            midi_events.append((t / SPB, 0.2, {"hi": 50, "mid": 47, "lo": 45}[key], int(85 + 15 * g), 10))

    # ---- crashes
    for sec_name, g in (("A1", 0.7), ("chorus1", 1.0), ("chorus2", 1.0),
                        ("bridge", 0.7), ("chorus3", 1.0), ("outro", 0.9)):
        buses["crash"].add(SEC_START[sec_name] * BAR, CRASH, gain=CRASH_GAIN * g)
        midi_events.append((SEC_START[sec_name] * 4.0, 0.5, 49, 95, 10))
    # final hit crash (outro bar 88)
    buses["crash"].add((SEC_START["outro"] + 4) * BAR, CRASH, gain=CRASH_GAIN * 1.0)

    # ---- risers into A1 and each chorus
    for start_bar, bars, g in ((SEC_START["intro"] + 2, 2, 0.14),
                               (SEC_START["chorus1"] - 2, 2, 0.24),
                               (SEC_START["chorus2"] - 2, 2, 0.24),
                               (SEC_START["chorus3"] - 2, 2, 0.26)):
        buses["fx"].add(start_bar * BAR, dsp.riser(bars * BAR), gain=g * FX_GAIN / 0.24)

    # ================================================================ mixdown
    sc_hard = dsp.sidechain_curve(n, kick_hits, depth=0.65, release=0.10)
    sc_soft = dsp.sidechain_curve(n, kick_hits, depth=0.38, release=0.12)

    kick_bus = dsp.soft_limit(buses["kick"].buf, ceiling=0.98, knee=0.9)
    snare_bus = dsp.hp(buses["snare"].buf, 150.0, 2)
    hats_bus = dsp.hp(buses["hats"].buf, 300.0, 2)
    toms_bus = dsp.hp(buses["toms"].buf, 60.0, 2)
    crash_bus = dsp.hp(buses["crash"].buf, 300.0, 2)

    coin_bus = dsp.hp(buses["coin"].buf, 300.0, 2)
    coin_bus = dsp.with_delay(coin_bus, 0.5 * SPB, feedback=0.30, mix=0.18, taps=4, damp=6000.0)

    bass_bus = dsp.lp(dsp.hp(buses["bass"].buf, 30.0, 2), 1800.0, 2) * sc_hard[:, None]

    lead_bus = dsp.hp(buses["lead"].buf, 140.0, 2) * (0.62 + 0.38 * sc_soft[:, None])
    lead_bus = dsp.with_delay(lead_bus, 0.75 * SPB, feedback=0.30, mix=0.18, taps=5, damp=6000.0)

    arp_bus = dsp.hp(buses["arp"].buf, 220.0, 2) * (0.62 + 0.38 * sc_soft[:, None])
    arp_bus = dsp.with_delay(arp_bus, 0.5 * SPB, feedback=0.34, mix=0.20, taps=5, damp=5500.0)

    chords_bus = dsp.hp(dsp.lp(buses["chords"].buf, 6500.0, 2), 160.0, 2) * (0.58 + 0.42 * sc_soft[:, None])

    bells_bus = dsp.hp(buses["bells"].buf, 260.0, 2) * (0.70 + 0.30 * sc_soft[:, None])
    bells_bus = dsp.with_delay(bells_bus, 0.75 * SPB, feedback=0.38, mix=0.24, taps=5, damp=6500.0)

    fx_bus = buses["fx"].buf.copy()

    # reverb send
    ir = dsp.make_ir(duration=1.6, decay=0.35, damp=7000.0)
    send = (0.14 * snare_bus + 0.12 * lead_bus + 0.08 * arp_bus + 0.14 * chords_bus
            + 0.26 * bells_bus + 0.10 * coin_bus + 0.08 * crash_bus)
    reverb_bus = dsp.with_reverb(send, ir, mix=1.0) - send

    stems = {
        "kick": kick_bus, "snare": snare_bus, "hats": hats_bus, "toms": toms_bus,
        "crash": crash_bus, "coin": coin_bus, "bass": bass_bus, "lead": lead_bus,
        "arp": arp_bus, "chords": chords_bus, "bells": bells_bus, "fx": fx_bus,
        "reverb": reverb_bus,
    }
    mix = (kick_bus + snare_bus + hats_bus + toms_bus + crash_bus + coin_bus + bass_bus
           + lead_bus + arp_bus + chords_bus + bells_bus + fx_bus + reverb_bus)
    mix = dsp.hp(mix, 26.0, 2)
    _fade_in(mix, 0.03)
    _fade_out(mix, 1.5 * BAR)
    rms = float(np.sqrt(np.mean(mix ** 2)))
    mix *= dsp.db(MASTER_RMS_DB) / max(rms, 1e-12)
    mix = dsp.soft_limit(mix, ceiling=CEILING, knee=0.70)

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

    stats = {
        "bpm": BPM, "bars": TOTAL_BARS, "duration_s": len(mix) / SR,
        "peak": float(np.max(np.abs(mix))),
        "rms": float(np.sqrt(np.mean(mix ** 2))),
        "stems": {k: float(np.sqrt(np.mean(v ** 2))) for k, v in stems.items()},
    }
    if verbose:
        print(f"[CTRL-V] rendered '{TRACK_NAME}' - {TOTAL_BARS} bars, "
              f"{stats['duration_s']:.2f} s, peak {stats['peak']:.3f}")
    return {"wav": wav_path, "midi": mid_path, "stems_dir": stem_dir, "stats": stats}


# ================================================================ sample exports

def sample_pack_items():
    """All one-shot instruments used in the track: (file_name, mono audio, peak)."""
    items = [
        ("drums/01_kick.wav", chip.kick(), 0.95),
        ("drums/02_snare.wav", chip.snare(), 0.95),
        ("drums/03_hat_closed.wav", chip.hat(open_=False), 0.9),
        ("drums/04_hat_open.wav", chip.hat(open_=True), 0.9),
        ("drums/05_tom_hi.wav", chip.tom(160.0), 0.9),
        ("drums/06_tom_mid.wav", chip.tom(120.0), 0.9),
        ("drums/07_tom_lo.wav", chip.tom(90.0), 0.9),
        ("drums/08_crash.wav", chip.crash(), 0.9),
        ("drums/09_coin.wav", chip.coin(), 0.9),
        ("fx/riser_2bar.wav", dsp.riser(2.0 * BAR), 0.9),
    ]
    for name, midi in (("C2", 36), ("D2", 38), ("E2", 40), ("F2", 41), ("G2", 43), ("A2", 45)):
        items.append((f"bass/fm_bass_{name}.wav", chip.fm_bass_note(midi, 0.25), 0.9))
    for name, midi in (("C5", 72), ("E5", 76), ("G5", 79), ("C6", 84)):
        items.append((f"lead/pulse_lead_{name}.wav", chip.lead_note(midi, 0.5, duty=0.25, vibrato=True), 0.9))
    for name, midi in (("C5", 72), ("E5", 76), ("G5", 79), ("C6", 84)):
        items.append((f"arp/pulse_arp_{name}.wav", chip.arp_note(midi, 0.11), 0.9))
    for cname, notes in (("C", [60, 64, 67]), ("G", [59, 62, 67]), ("Am", [57, 60, 64]), ("F", [57, 60, 65])):
        items.append((f"chords/pulse_chord_{cname}.wav", chip.chord_note(notes, 1.0), 0.9))
    for name, midi in (("C5", 72), ("E5", 76), ("G5", 79), ("C6", 84)):
        items.append((f"bells/fm_bell_{name}.wav", chip.bell_note(midi, 0.55), 0.9))
    return items


def export_sample_pack(pack_dir):
    pack_dir = Path(pack_dir)
    pack_dir.mkdir(parents=True, exist_ok=True)
    lines = [f"{ARTIST} - {TRACK_NAME} sample pack (24-bit / 44.1 kHz mono WAV)", ""]
    count = 0
    for rel, sig, peak in sample_pack_items():
        dst = pack_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if peak < 1.0:
            sig = dsp.normalize(sig, peak)
        sf.write(str(dst), sig.astype(np.float32), SR, subtype="PCM_24")
        lines.append(f"{rel:32s} {len(sig) / SR:5.2f} s")
        count += 1
    (pack_dir / "README.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return count


def cut_song_samples(wav_path, out_dir, spb=SPB, bar=BAR):
    """Cut 3 ready-to-use samples (8-bar loops, 13.33 s each) from the master."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    data, sr = sf.read(str(wav_path), always_2d=True)
    clips = [
        ("sample_1_verse.wav", SEC_START["A1"], SEC_START["A1"] + 8, "A1 verse (bars 4-11)"),
        ("sample_2_chorus_hook.wav", SEC_START["chorus1"], SEC_START["chorus1"] + 8, "chorus hook (bars 28-35)"),
        ("sample_3_final_chorus.wav", SEC_START["chorus3"], SEC_START["chorus3"] + 8, "final chorus (bars 76-83)"),
    ]
    made = []
    lines = [f"{ARTIST} - {TRACK_NAME}: 3 samples cut from the master (24-bit / 44.1 kHz stereo WAV)", ""]
    for fname, b0, b1, desc in clips:
        a = int(round(b0 * bar * sr))
        b = int(round(b1 * bar * sr))
        seg = data[a:b].copy()
        seg = dsp.fade_edges(seg, 10.0, sr)
        seg = dsp.normalize(seg, dsp.db(-1.0))
        dst = out_dir / fname
        sf.write(str(dst), seg.astype(np.float32), sr, subtype="PCM_24")
        made.append(dst)
        lines.append(f"{fname:32s} {desc:36s} {len(seg) / sr:5.2f} s")
    (out_dir / "README.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return made
