"""CTRL-V SPACE SHOOTER DEMO SONGS_FOR_GAME_1 .. _4: four looping game tracks.

One set for a fast space-shooter roguelike. Every track is a seamless loop
(tail-wrapped: the reverb and release tail of the last bars is folded onto the
start), so the game engine can repeat it without a click or a gap:

  1. SPACE SHOOTER DEMO SONGS_FOR_GAME_1  main fast loop     D minor, 184 BPM, 32 bars
  2. SPACE SHOOTER DEMO SONGS_FOR_GAME_2  faster chase loop  F# minor, 200 BPM, 32 bars
  3. SPACE SHOOTER DEMO SONGS_FOR_GAME_3  boss / intense loop B minor, 196 BPM, 32 bars
  4. SPACE SHOOTER DEMO SONGS_FOR_GAME_4  calm ambient loop  D minor,  90 BPM, 16 bars

All four use the same four-chord loop (i - VI - III - VII: minor, major,
major, major) in their own key, and the same "signal" motif shape, so they
sound like one game soundtrack at different speeds.

Engine code only: the studio toolkit (module6 Mix/finish, chip voices, dsp,
pop pad, uplift power_stab, calm_storm soft bell / calm lead) with new voices
`fat_bass`, `chase_bass`, `boss_bass`, `arcade_lead`, `fast_kick`, `soft_thump`
defined here. Instrumental, no vocals.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from scipy.signal import resample_poly

from . import chip, dsp, pop
from .calm_storm import calm_lead, soft_bell, sub_tone
from .dsp import SR
from .midi_export import write_midi
from .module6 import Mix, finish, note
from .uplift import power_stab

TITLE_FMT = "SPACE SHOOTER DEMO SONGS_FOR_GAME_{n}"
STEM_FMT = "CTRL-V_SPACE_SHOOTER_DEMO_SONGS_FOR_GAME_{n}"

# Natural minor scale degrees (semitone offsets).
DEG = [0, 2, 3, 5, 7, 8, 10]

# ---------------------------------------------------------------- new voices


def fat_bass(midi, dur, drive=2.4, cutoff=1150.0, body=0.62, sub=0.95, duty=0.5):
    """Fat rolling off-beat bass: sine sub + driven saw/pulse body, short note."""
    f = float(dsp.midi_to_hz(midi))
    n = int(dur * SR)
    t = np.arange(n, dtype=float) / SR
    subw = np.sin(2.0 * np.pi * f * t)
    raw = dsp.osc("saw", f, n) * 0.58 + chip.pulse(f, n, duty=duty) * 0.34
    raw = dsp.lp(raw, cutoff, 2)
    env = dsp.adsr(n, a=0.0015, d=0.05, s=0.66, r=min(0.018, dur * 0.3))
    y = np.tanh(drive * (body * raw + sub * subw) * env) / np.tanh(drive)
    x = dsp.hp(y, 32.0, 2)
    return dsp.normalize(dsp.fade_edges(x, 2.0), 0.92)


def chase_bass(midi, dur):
    """Brighter, harder driven bass for the chase loop."""
    return fat_bass(midi, dur, drive=2.9, cutoff=1450.0, body=0.66, sub=0.92, duty=0.25)


def boss_bass(midi, dur):
    """Heavy boss bass: more drive, dark cut, strong sub."""
    return fat_bass(midi, dur, drive=3.3, cutoff=980.0, body=0.72, sub=1.0, duty=0.5)


def fast_kick():
    """Tight fast arcade kick: short sweep, hard click, short body."""
    return chip.kick(duration=0.23, f_start=235.0, f_end=54.0, pitch_decay=0.021,
                     amp_decay=0.082, drive=2.7, click=0.52)


def soft_thump():
    """Soft low pulse for the ambient loop (gentle kick, almost no click)."""
    return chip.kick(duration=0.30, f_start=120.0, f_end=48.0, pitch_decay=0.040,
                     amp_decay=0.130, drive=1.2, click=0.06)


def arcade_lead(midi, dur, duty=0.25, octave_layer=0.26, drive=1.25, cutoff=9500.0):
    """Bright arcade chip lead: pulse + gentle drive, a touch more body."""
    y = chip.lead_note(midi, dur, duty=duty, vibrato=True, octave_layer=octave_layer)
    y = np.tanh(drive * y) / np.tanh(drive)
    return dsp.normalize(dsp.fade_edges(dsp.lp(y, cutoff, 2), 4.0), 0.9)


# ---------------------------------------------------------------- helpers


def deg2midi(tonic, d, base_oct=24):
    return int(tonic + base_oct + 12 * (d // 7) + DEG[d % 7])


# Chord-tone degrees (scale degree % 7) for the i - VI - III - VII loop.
CHORD_MODES = ({0, 2, 4}, {0, 2, 5}, {2, 4, 6}, {1, 3, 6})


def snap_phrase(notes):
    """Move strong melody notes (beats 1 and 3, or long notes) to a chord tone.

    The chord under a 4-bar phrase is always at the same place (bar % 4), so
    a phrase is always snapped the same way and hook repeats stay intact.
    """
    out = []
    for b, d, dg in notes:
        allowed = CHORD_MODES[int(b // 4) % 4]
        strong = (b % 4) in (0.0, 2.0) or d >= 1.5
        if strong and (dg % 7) not in allowed:
            for delta in (1, -1, 2, -2, 3, -3):
                cand = dg + delta
                if cand >= 0 and (cand % 7) in allowed:
                    dg = cand
                    break
        out.append((b, d, dg))
    return out


def make_chords(tonic, names, offs=(0, 8, 3, 10), minor=(True, False, False, False)):
    ch = {}
    for name, off, mi in zip(names, offs, minor):
        r = tonic + off
        th = 3 if mi else 4
        ch[name] = dict(root=r, third=th,
                        pad=[r + 12, r + 12 + th, r + 12 + 7, r + 24],
                        arp=[r + 24, r + 24 + th, r + 24 + 7, r + 36],
                        tones=[0, th, 7, 12])
    return ch


# ---------------------------------------------------------------- melodies
# (beat inside the 4-bar phrase, length in beats, scale degree; 0 = tonic)
M1_A = [(0, 0.5, 7), (0.5, 0.5, 7), (1, 0.5, 10), (1.5, 0.5, 7), (2, 0.5, 9), (2.5, 0.5, 8), (3, 0.5, 7), (3.5, 0.5, 5),
        (4, 0.75, 7), (4.75, 0.25, 8), (5, 0.5, 9), (5.5, 0.5, 10), (6, 1.0, 12), (7, 0.5, 10), (7.5, 0.5, 9),
        (8, 0.5, 11), (8.5, 0.5, 11), (9, 0.5, 14), (9.5, 0.5, 11), (10, 0.5, 12), (10.5, 0.5, 10), (11, 0.5, 9), (11.5, 0.5, 7),
        (12, 0.5, 8), (12.5, 0.5, 9), (13, 0.5, 10), (13.5, 0.5, 11), (14, 0.75, 12), (14.75, 0.25, 11), (15, 1.0, 9)]
M1_B = [(0, 1, 9), (1, 0.5, 10), (1.5, 0.5, 12), (2, 1, 14), (3, 0.5, 12), (3.5, 0.5, 10),
        (4, 0.5, 9), (4.5, 0.5, 9), (5, 0.5, 12), (5.5, 0.5, 9), (6, 1, 10), (7, 1, 7),
        (8, 1, 8), (9, 0.5, 9), (9.5, 0.5, 10), (10, 1, 12), (11, 0.5, 10), (11.5, 0.5, 8),
        (12, 0.5, 7), (12.5, 0.5, 8), (13, 0.5, 9), (13.5, 0.5, 10), (14, 1, 9), (15, 1, 7)]
M1_C = [(0, 0.5, 7), (0.5, 0.5, 9), (1, 0.5, 10), (1.5, 0.5, 12), (2, 0.5, 10), (2.5, 0.5, 9), (3, 1, 7),
        (4, 0.5, 8), (4.5, 0.5, 10), (5, 0.5, 11), (5.5, 0.5, 13), (6, 0.5, 11), (6.5, 0.5, 10), (7, 1, 8),
        (8, 0.5, 9), (8.5, 0.5, 11), (9, 0.5, 12), (9.5, 0.5, 14), (10, 1, 12), (11, 0.5, 10), (11.5, 0.5, 9),
        (12, 0.5, 8), (12.5, 0.5, 9), (13, 0.5, 10), (13.5, 0.5, 11), (14, 1, 12), (15, 1, 14)]
M1_H = [(0, 0.5, 14), (0.5, 0.5, 12), (1, 0.5, 10), (1.5, 0.5, 12), (2, 1, 14), (3, 0.5, 12), (3.5, 0.5, 10),
        (4, 0.5, 9), (4.5, 0.5, 10), (5, 0.5, 12), (5.5, 0.5, 10), (6, 1, 9), (7, 1, 7),
        (8, 0.5, 10), (8.5, 0.5, 12), (9, 0.5, 14), (9.5, 0.5, 12), (10, 0.5, 10), (10.5, 0.5, 9), (11, 0.5, 10), (11.5, 0.5, 12),
        (12, 1, 14), (13, 0.5, 12), (13.5, 0.5, 10), (14, 1, 9), (15, 1, 7)]

M2_A = [(0, 0.25, 7), (0.25, 0.25, 7), (0.5, 0.5, 9), (1, 0.5, 7), (1.5, 0.5, 10), (2, 0.5, 9), (2.5, 0.5, 7), (3, 1, 5),
        (4, 0.5, 7), (4.5, 0.5, 9), (5, 0.5, 10), (5.5, 0.5, 9), (6, 0.5, 7), (6.5, 0.5, 9), (7, 1, 10),
        (8, 0.25, 12), (8.25, 0.25, 12), (8.5, 0.5, 10), (9, 0.5, 9), (9.5, 0.5, 10), (10, 0.5, 12), (10.5, 0.5, 10), (11, 1, 9),
        (12, 0.5, 8), (12.5, 0.5, 9), (13, 0.5, 10), (13.5, 0.5, 11), (14, 0.5, 12), (14.5, 0.5, 11), (15, 1, 10)]
M2_B = [(0, 0.5, 10), (0.5, 0.5, 12), (1, 0.5, 10), (1.5, 0.5, 9), (2, 1, 10), (3, 0.5, 9), (3.5, 0.5, 7),
        (4, 0.5, 5), (4.5, 0.5, 7), (5, 0.5, 9), (5.5, 0.5, 10), (6, 0.5, 12), (6.5, 0.5, 10), (7, 1, 9),
        (8, 0.5, 7), (8.5, 0.5, 9), (9, 0.5, 10), (9.5, 0.5, 12), (10, 0.5, 14), (10.5, 0.5, 12), (11, 1, 10),
        (12, 0.5, 9), (12.5, 0.5, 10), (13, 0.5, 12), (13.5, 0.5, 10), (14, 1, 9), (15, 1, 7)]
M2_C = [(0, 0.5, 7), (0.5, 0.5, 8), (1, 0.5, 9), (1.5, 0.5, 10), (2, 0.5, 9), (2.5, 0.5, 8), (3, 1, 7),
        (4, 0.5, 9), (4.5, 0.5, 10), (5, 0.5, 11), (5.5, 0.5, 12), (6, 0.5, 11), (6.5, 0.5, 10), (7, 1, 9),
        (8, 0.5, 10), (8.5, 0.5, 12), (9, 0.5, 14), (9.5, 0.5, 12), (10, 0.5, 10), (10.5, 0.5, 9), (11, 1, 10),
        (12, 0.5, 12), (12.5, 0.5, 11), (13, 0.5, 10), (13.5, 0.5, 9), (14, 1, 10), (15, 1, 7)]
M2_H = [(0, 0.5, 14), (0.5, 0.5, 12), (1, 0.5, 14), (1.5, 0.5, 12), (2, 1, 10), (3, 0.5, 12), (3.5, 0.5, 14),
        (4, 0.5, 12), (4.5, 0.5, 10), (5, 0.5, 9), (5.5, 0.5, 7), (6, 1, 9), (7, 0.5, 10), (7.5, 0.5, 12),
        (8, 0.5, 14), (8.5, 0.5, 12), (9, 0.5, 10), (9.5, 0.5, 12), (10, 1, 14), (11, 0.5, 12), (11.5, 0.5, 10),
        (12, 0.5, 9), (12.5, 0.5, 10), (13, 0.5, 12), (13.5, 0.5, 10), (14, 1, 9), (15, 1, 12)]

M3_A = [(0, 1, 7), (1, 1, 7), (2, 0.5, 10), (2.5, 0.5, 9), (3, 1, 7),
        (4, 1, 5), (5, 0.5, 7), (5.5, 0.5, 8), (6, 1, 9), (7, 1, 7),
        (8, 1, 9), (9, 0.5, 10), (9.5, 0.5, 12), (10, 1, 14), (11, 0.5, 12), (11.5, 0.5, 10),
        (12, 1, 9), (13, 0.5, 7), (13.5, 0.5, 8), (14, 1, 9), (15, 1, 5)]
M3_B = [(0, 0.75, 14), (0.75, 0.25, 12), (1, 0.5, 10), (1.5, 0.5, 12), (2, 1, 14), (3, 1, 10),
        (4, 0.75, 12), (4.75, 0.25, 10), (5, 0.5, 9), (5.5, 0.5, 10), (6, 1, 12), (7, 1, 9),
        (8, 1, 7), (9, 0.5, 9), (9.5, 0.5, 10), (10, 1, 12), (11, 0.5, 10), (11.5, 0.5, 9),
        (12, 1, 7), (13, 0.5, 8), (13.5, 0.5, 9), (14, 1, 8), (15, 1, 7)]
M3_C = [(0, 0.5, 5), (0.5, 0.5, 7), (1, 0.5, 8), (1.5, 0.5, 9), (2, 0.5, 10), (2.5, 0.5, 9), (3, 1, 8),
        (4, 0.5, 7), (4.5, 0.5, 8), (5, 0.5, 9), (5.5, 0.5, 10), (6, 0.5, 12), (6.5, 0.5, 10), (7, 1, 9),
        (8, 0.5, 10), (8.5, 0.5, 12), (9, 0.5, 14), (9.5, 0.5, 12), (10, 1, 14), (11, 0.5, 12), (11.5, 0.5, 10),
        (12, 1, 12), (13, 0.5, 10), (13.5, 0.5, 9), (14, 1, 10), (15, 1, 9)]
M3_H = [(0, 0.5, 12), (0.5, 0.5, 12), (1, 1, 14), (2, 0.5, 12), (2.5, 0.5, 10), (3, 1, 12),
        (4, 1, 11), (5, 0.5, 10), (5.5, 0.5, 9), (6, 1, 10), (7, 1, 7),
        (8, 1, 9), (9, 0.5, 10), (9.5, 0.5, 12), (10, 1, 14), (11, 0.5, 12), (11.5, 0.5, 10),
        (12, 1, 9), (13, 0.5, 8), (13.5, 0.5, 9), (14, 1, 10), (15, 1, 7)]

M4_A = [(0, 1, 7), (1, 1, 9), (2, 1, 8), (3, 1, 10), (4, 1.5, 12), (5.5, 0.5, 10), (6, 0.5, 9), (6.5, 0.5, 10), (7, 1, 9),
        (8, 1, 7), (9, 1, 9), (10, 1, 10), (11, 1, 12), (12, 1.5, 10), (13.5, 0.5, 9), (14, 2, 9)]
M4_B = [(0, 1, 12), (1, 0.5, 14), (1.5, 0.5, 12), (2, 1.5, 12), (3.5, 0.5, 10), (4, 1, 10), (5, 1, 9), (6, 1, 9), (7, 1, 10),
        (8, 1, 12), (9, 0.5, 10), (9.5, 0.5, 9), (10, 1.5, 9), (11.5, 0.5, 10), (12, 1.5, 7), (13.5, 0.5, 9), (14, 2, 9)]
M4_C = [(0, 1, 10), (1, 1, 12), (2, 1, 14), (3, 1, 12), (4, 1, 10), (5, 1, 12), (6, 2, 10),
        (8, 1, 9), (9, 1, 10), (10, 1, 12), (11, 1, 10), (12, 1, 9), (13, 1, 9), (14, 2, 7)]

# Bass patterns: (step in the bar, semitone offset, gain).
P_MAIN = [(2, 0, 1.00), (3, 0, 0.60), (6, 0, 1.00), (7, 12, 0.64),
          (10, 0, 1.00), (11, 0, 0.60), (14, 0, 1.00), (15, 12, 0.68)]
P_CHASE = [(2, 0, 1.00), (3, 0, 0.56), (6, 0, 1.00), (7, 12, 0.68),
           (10, 0, 1.00), (11, 0, 0.60), (14, 0, 1.00), (15, 12, 0.74)]
P_BOSS = [(2, 0, 1.00), (3, 0, 0.62), (6, 12, 0.92), (7, 0, 0.66),
          (10, 0, 1.00), (11, 0, 0.62), (14, 0, 1.00), (15, 12, 0.74)]
P_CHASE_HARD = [(1, 0, 0.58), (2, 0, 1.00), (3, 12, 0.64), (5, 0, 0.58), (6, 0, 1.00), (7, 12, 0.66),
                (9, 0, 0.58), (10, 0, 1.00), (11, 12, 0.66), (13, 0, 0.58), (14, 0, 1.00), (15, 12, 0.74)]
P_AMBIENT = [(2, 0, 0.55), (6, 0, 0.55), (10, 0, 0.55), (14, 0, 0.55)]

# 16th arp contours (indices into [arp0..arp3, arp0+12]).
A_MAIN = [0, 2, 1, 3, 2, 4, 3, 1, 0, 2, 3, 4, 2, 1, 3, 2]
A_CHASE = [0, 1, 2, 3, 4, 3, 2, 1, 0, 2, 1, 3, 2, 4, 3, 2]
A_BOSS = [4, 2, 3, 1, 4, 2, 3, 0, 4, 2, 3, 1, 4, 3, 2, 1]
A_AMB = [0, 1, 2, 3, 2, 1, 2, 3]


# ---------------------------------------------------------------- song table
SONGS = {
    1: dict(
        n=1, title=TITLE_FMT.format(n=1), stem=STEM_FMT.format(n=1),
        role="main fast loop", key="D minor", bpm=184, bars=32, tonic=38,
        chords=("Dm", "Bb", "F", "C"), offs=(0, 8, 3, 10),
        kind="fast", plan=["A", "B", "A", "H", "A", "C", "B", "H"],
        mel=dict(A=M1_A, B=M1_B, C=M1_C, H=M1_H), bass=P_MAIN, arp=A_MAIN,
        bass_fn=None, lead_duty=0.25, arp_gain=0.30, stab_gain=0.38, pad_cut=1600.0,
        rms_db=-13.4, tp_db=-0.85, tail_bars=3,
    ),
    2: dict(
        n=2, title=TITLE_FMT.format(n=2), stem=STEM_FMT.format(n=2),
        role="faster chase loop", key="F# minor", bpm=200, bars=32, tonic=42,
        chords=("F#m", "D", "A", "E"), offs=(0, 8, 3, 10),
        kind="chase", plan=["A", "B", "H", "A", "A", "C", "B", "H"],
        mel=dict(A=M2_A, B=M2_B, C=M2_C, H=M2_H), bass=P_CHASE, arp=A_CHASE,
        bass_fn=None, lead_duty=0.125, arp_gain=0.32, stab_gain=0.36, pad_cut=1700.0,
        rms_db=-13.4, tp_db=-0.85, tail_bars=3,
    ),
    3: dict(
        n=3, title=TITLE_FMT.format(n=3), stem=STEM_FMT.format(n=3),
        role="boss / intense loop", key="C minor", bpm=196, bars=32, tonic=36,
        chords=("Cm", "Ab", "Eb", "Bb"), offs=(0, 8, 3, 10),
        kind="boss", plan=["A", "H", "B", "A", "A", "H", "C", "H"],
        mel=dict(A=M3_A, B=M3_B, C=M3_C, H=M3_H), bass=P_BOSS, arp=A_BOSS,
        bass_fn=None, lead_duty=0.5, arp_gain=0.28, stab_gain=0.50, pad_cut=1500.0,
        rms_db=-13.2, tp_db=-0.85, tail_bars=3,
    ),
    4: dict(
        n=4, title=TITLE_FMT.format(n=4), stem=STEM_FMT.format(n=4),
        role="calm ambient loop", key="D minor", bpm=90, bars=16, tonic=38,
        chords=("Dm", "Bb", "F", "C"), offs=(0, 8, 3, 10),
        kind="ambient", plan=["A", "B", "A", "C"],
        mel=dict(A=M4_A, B=M4_B, C=M4_C), bass=P_AMBIENT, arp=A_AMB,
        bass_fn=None, lead_duty=0.25, arp_gain=0.17, stab_gain=0.0, pad_cut=1150.0,
        rms_db=-14.1, tp_db=-1.0, tail_bars=3,
    ),
}

SPECS = {
    1: dict(gains=dict(kick=1.00, snare=2.0, hats=1.9, bass=2.30, arp=1.8, stab=1.4, pad=0.9, lead=1.0, bells=0.9, fx=0.95),
            duck=dict(bass=0.24, arp=0.12, pad=0.12, stab=0.14, lead=0.05, bells=0.08),
            send=dict(snare=0.10, arp=0.09, stab=0.12, pad=0.18, lead=0.15, fx=0.13)),
    2: dict(gains=dict(kick=1.00, snare=2.0, hats=1.85, bass=2.85, arp=1.7, stab=1.4, pad=0.85, lead=0.98, bells=0.9, fx=0.95),
            duck=dict(bass=0.24, arp=0.12, pad=0.12, stab=0.14, lead=0.05, bells=0.08),
            send=dict(snare=0.10, arp=0.10, stab=0.12, pad=0.18, lead=0.15, fx=0.13)),
    3: dict(gains=dict(kick=1.02, snare=2.05, hats=1.85, bass=2.36, arp=1.75, stab=1.65, pad=0.9, lead=1.0, bells=0.9, fx=0.98),
            duck=dict(bass=0.25, arp=0.12, pad=0.12, stab=0.16, lead=0.05, bells=0.08),
            send=dict(snare=0.11, arp=0.09, stab=0.13, pad=0.18, lead=0.15, fx=0.14)),
    4: dict(gains=dict(kick=0.95, snare=1.0, hats=4.2, bass=2.0, arp=2.1, stab=0.0, pad=0.92, lead=1.05, bells=2.0, fx=0.7),
            duck=dict(bass=0.10, arp=0.06, pad=0.06, lead=0.0, bells=0.06),
            send=dict(arp=0.22, pad=0.26, lead=0.24, bells=0.34, hats=0.08, fx=0.12)),
}


def build_song(n):
    cfg = SONGS[n]
    kind = cfg["kind"]
    bpm, bars, tonic = cfg["bpm"], cfg["bars"], cfg["tonic"]
    tail = cfg["tail_bars"]
    m = Mix(bars + tail, bpm)
    spb, step = m.spb, m.step
    CH = make_chords(tonic, cfg["chords"], cfg["offs"])
    prog = [cfg["chords"][i % 4] for i in range(bars)]
    cache = {}

    KICK = fast_kick() if kind != "ambient" else soft_thump()
    SN = chip.snare(0.16, seed=13)
    CLAP = dsp.clap(0.18, seed=31, tail=0.04)
    GHOST = chip.snare(0.09, seed=15)
    HAT, OHAT = chip.hat(), chip.hat(open_=True)
    SHAKER = dsp.hat(duration=0.06, decay=0.022, cutoff=6200.0, seed=19)
    CRASH = chip.crash(1.0, 0.25)
    TOM_H, TOM_M, TOM_L = chip.tom(138.0, 0.15), chip.tom(106.0, 0.17), chip.tom(80.0, 0.21)
    RISER = dsp.riser(m.bar)
    IMPACT = dsp.impact(1.6)

    def snare_roll(bar, last=True):
        tb = bar * m.bar
        for i, s in enumerate(range(16)):
            m.add("snare", tb + s * step, SN, 0.22 + 0.020 * i)
            m.midi(bar * 4 + s / 4, 0.16, 38, 80 + 2 * i, 10)
        if last:
            for j, h in enumerate((12.0, 12.5, 13.0, 13.5, 14.0, 14.5, 15.0, 15.5)):
                m.add("snare", tb + h * step, GHOST, 0.30 + 0.030 * j)
                m.midi(bar * 4 + h / 4, 0.1, 38, 92 + 3 * j, 10)

    def drums_fast(bar, tb, level=1.0, hard=False, extra=False):
        for s in (0, 4, 8, 12):
            m.kick(tb + s * step, KICK, (1.0 if s in (0, 8) else 0.93) * level)
            m.midi(bar * 4 + s / 4, 0.24, 36, 124, 10)
        if extra and bar % 2 == 1:
            m.kick(tb + 14 * step, KICK, 0.68 * level)
            m.midi(bar * 4 + 3.5, 0.2, 36, 108, 10)
        if hard and bar % 4 == 2:
            m.kick(tb + 6 * step, KICK, 0.60 * level)
            m.midi(bar * 4 + 1.5, 0.2, 36, 104, 10)
        for s in (4, 12):
            m.add("snare", tb + s * step, SN, 0.90 * level)
            m.add("snare", tb + s * step, CLAP, (0.54 if hard else 0.46) * level)
            m.midi(bar * 4 + s / 4, 0.24, 38, 118, 10)
        for s in (7, 15):
            m.add("snare", tb + s * step, GHOST, (0.30 if hard else 0.24) * level)
        for s in range(16):
            v = 0.40 if s % 4 == 0 else (0.28 if s % 2 == 0 else 0.16)
            m.add("hats", tb + s * step, HAT, v * level, pan=0.26 if s % 2 == 0 else -0.26)
        for s in (2, 6, 10, 14):
            m.add("hats", tb + s * step, OHAT, (0.29 if hard else 0.26) * level,
                  pan=-0.22 if s % 4 == 2 else 0.22)
        if hard:
            for s in (2, 6, 10, 14):
                m.add("snare", tb + s * step, CLAP, 0.26 * level, pan=0.24 if s in (2, 10) else -0.24)
        if bar % 8 == 7 or (hard and bar % 4 == 3):
            for i, (s, tom) in enumerate(((12, TOM_H), (13, TOM_M), (14, TOM_L), (15, TOM_L))):
                m.add("snare", tb + s * step, tom, (0.50 + 0.10 * i) * level, pan=0.3 if i < 2 else -0.3)
                m.midi(bar * 4 + s / 4, 0.2, 41 + i, 108, 10)

    def drums_ambient(bar, tb, level=1.0, kbar=0):
        # soft heartbeat pulse on beats 1 and 3 (plus a ghost on 2 and 4 every other bar)
        for s, g in ((0, 1.0), (8, 0.92)):
            m.kick(tb + s * step, KICK, g * level)
            m.midi(bar * 4 + s / 4, 0.3, 36, 92, 10)
        if bar % 2 == 1:
            for s, g in ((4, 0.55), (12, 0.60)):
                m.kick(tb + s * step, KICK, g * level)
                m.midi(bar * 4 + s / 4, 0.3, 36, 80, 10)
        for s in range(0, 16, 2):
            m.add("hats", tb + s * step, SHAKER, (0.30 if s % 4 == 0 else 0.20) * level,
                  pan=0.24 if s % 4 == 0 else -0.24)
        for s in (2, 10):
            m.add("hats", tb + s * step, HAT, 0.10 * level, pan=-0.2 if s == 2 else 0.2)

    def bass_bar(bar, tb, c, gain=1.0, hard=False):
        pat = cfg["bass"]
        for s, off, g in pat:
            if kind == "chase":
                # deep F#2 root on the beat, one octave up for the 16th pops
                nn = c["root"] + (12 if off == 12 else 0)
            else:
                nn = c["root"] + 12 + off
            dl = step * 0.92
            if kind == "ambient":
                dl = step * 1.7
                y = note(cache, ("ab", nn, round(dl, 3)), lambda q=nn, dd=dl: fat_bass(q, dd, drive=1.2, cutoff=620.0, body=0.32, sub=1.0))
            elif kind == "chase":
                y = note(cache, ("cb", nn, round(dl, 3)), lambda q=nn, dd=dl: chase_bass(q, dd))
            elif kind == "boss":
                y = note(cache, ("bb", nn, round(dl, 3)), lambda q=nn, dd=dl: boss_bass(q, dd))
            else:
                y = note(cache, ("fb", nn, round(dl, 3)), lambda q=nn, dd=dl: fat_bass(q, dd))
            m.add("bass", tb + s * step, y, 0.74 * g * gain)
            m.midi(bar * 4 + s / 4, 0.16, nn, 108, 1)
        if kind == "ambient":
            d0, d1 = step * 6.0, step * 5.6
            m.add("bass", tb, note(cache, ("subl", c["root"], round(d0, 3)), lambda q=c["root"], dd=d0: sub_tone(q, dd)), 0.50 * gain)
            m.add("bass", tb + 8 * step, note(cache, ("subl", c["root"], round(d1, 3)), lambda q=c["root"], dd=d1: sub_tone(q, dd)), 0.46 * gain)
            d2 = step * 1.9
            m.add("bass", tb + 14 * step, note(cache, ("sube", c["root"], round(d2, 3)), lambda q=c["root"], dd=d2: sub_tone(q, dd)), 0.42 * gain)
            m.midi(bar * 4, 4.0, c["root"] + 12, 92, 1)
        else:
            m.add("bass", tb, note(cache, ("sub", c["root"], round(step * 2.6, 3)), lambda q=c["root"]: sub_tone(q, step * 2.6)), 0.50 * gain)
            m.add("bass", tb + 8 * step, note(cache, ("sub", c["root"], round(step * 2.2, 3)), lambda q=c["root"]: sub_tone(q, step * 2.2)), 0.44 * gain)

    def stabs_bar(bar, tb, ch, c, gain, high=False):
        tones = (c["pad"] + [c["pad"][0] + 12]) if high else c["pad"][:3]
        for s in (2, 6, 10, 14):
            y = note(cache, ("st", ch, high), lambda t=tones: power_stab(t, 0.20))
            m.add("stab", tb + s * step, y, gain, pan=0.26 if s in (2, 10) else -0.26)
            m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 96, 2)

    def arp_bar(bar, tb, c, gain, double=False):
        tn = c["arp"] + [c["arp"][0] + 12]
        contour = cfg["arp"]
        if kind == "ambient":
            for i, s in enumerate(range(0, 16, 2)):
                nn = tn[contour[i % len(contour)]]
                y = note(cache, ("arpl", nn, round(step * 1.9, 3)), lambda q=nn: chip.arp_note(q, step * 1.9, duty=0.25))
                v = 1.0 if s % 4 == 0 else 0.78
                m.add("arp", tb + s * step, y, gain * v, pan=0.3 if i % 2 == 0 else -0.3)
                m.midi(bar * 4 + s / 4, 0.3, nn, 84, 3)
            return
        for s, idx in enumerate(contour):
            nn = tn[idx]
            y = note(cache, ("arp", nn), lambda q=nn: chip.arp_note(q, step * 0.9, duty=0.125))
            v = 1.0 if s % 4 == 0 else (0.8 if s % 2 == 0 else 0.62)
            m.add("arp", tb + s * step, y, gain * v, pan=0.3 if s % 2 == 0 else -0.3)
            m.midi(bar * 4 + s / 4, 0.14, nn, 96, 3)
            if double:
                yh = note(cache, ("arp", nn + 12), lambda q=nn: chip.arp_note(q + 12, step * 0.9, duty=0.125))
                m.add("arp", tb + s * step, yh, 0.52 * gain * v, pan=-0.3 if s % 2 == 0 else 0.3)

    def play(phr, b0, gain, octave=0.0, bell=0.0):
        for b, d, dg in snap_phrase(cfg["mel"][phr]):
            nn = deg2midi(tonic, dg)
            if kind == "ambient":
                y = note(cache, ("cl", nn, round(d * spb, 4)), lambda q=nn, dd=d: calm_lead(q, dd * spb))
                m.add("lead", (b0 * 4 + b) * spb, y, gain)
                m.midi(b0 * 4 + b, d, nn, 104, 4)
                if bell:
                    yb = note(cache, ("sb", nn, round(max(d * spb, 0.5), 3)), lambda q=nn, dd=d: soft_bell(q, dd * spb))
                    m.add("bells", (b0 * 4 + b) * spb, yb, gain * bell, pan=0.16)
                    m.midi(b0 * 4 + b, d, nn, 92, 5)
            else:
                y = note(cache, ("al", nn, round(d * spb, 4)), lambda q=nn, dd=d: arcade_lead(q, dd * spb, duty=cfg["lead_duty"]))
                m.add("lead", (b0 * 4 + b) * spb, y, gain)
                m.midi(b0 * 4 + b, d, nn, 104, 4)
                if octave:
                    yo = note(cache, ("al", nn + 12, round(d * spb, 4)), lambda q=nn, dd=d: arcade_lead(q + 12, dd * spb, duty=0.5, octave_layer=0.0))
                    m.add("lead", (b0 * 4 + b) * spb, yo, gain * octave, pan=-0.12)

    n_blocks = max(1, bars // 8)
    for bar in range(bars):
        ch = prog[bar]
        c = CH[ch]
        tb = bar * m.bar
        bi = bar // 8
        kbar = bar % 8
        last_bar = bar == bars - 1

        if kind == "ambient":
            # ---------------- ambient loop
            y = note(cache, ("pad", ch, cfg["pad_cut"]), lambda c=c: pop.pad_saw(c["pad"], m.bar, cutoff=cfg["pad_cut"], attack=0.22, release=0.9))
            m.add("pad", tb, y, (0.50 if kbar < 4 else 0.46) if bi == 1 else 0.38)
            for pn in c["pad"]:
                m.midi(bar * 4, 4.0, pn, 72, 2)
            drums_ambient(bar, tb, level=1.10 if bi == 1 else 0.86, kbar=kbar)
            bass_bar(bar, tb, c, gain=1.0 if bi == 1 else 0.94)
            arp_bar(bar, tb, c, cfg["arp_gain"] * (1.10 if bi == 1 else 0.55), double=(bi == 1 and kbar >= 4))
            # soft chord pad an octave up, very quiet on the second half
            if bi == 1:
                y2 = note(cache, ("padh", ch), lambda c=c: pop.pad_saw([p + 12 for p in c["pad"][:3]], m.bar, cutoff=1500.0, attack=0.3, release=1.0))
                m.add("pad", tb, y2, 0.22)
                # gentle high sparkle on beats 1 and 3
                for bt, g in ((0.0, 0.13), (2.0, 0.09)):
                    yb = note(cache, ("spark", c["arp"][3] + 12), lambda q=c["arp"][3]: soft_bell(q + 12, 1.0, index=0.9, decay=0.40))
                    m.add("bells", tb + bt * spb, yb, g, pan=0.22 if bt == 0.0 else -0.22)
                    m.midi(bar * 4 + bt, 0.5, c["arp"][3] + 12, 84, 5)
            if kbar == 0:
                m.add("fx", tb, CRASH, 0.20 if bi == 0 else 0.30)
            continue

        # ---------------- fast / chase / boss loops
        # Energy plan over the 8-bar blocks: A light, B full, C light+, D biggest.
        lev = (0.87, 1.00, 0.93, 1.08)[bi % 4]
        bright = bi % 2 == 1
        hard = (kind == "boss") or (bi >= 2)
        drums_fast(bar, tb, level=lev, hard=(kind in ("boss", "chase")) or bi >= 2,
                   extra=(kind == "chase" or kind == "boss" or bi >= 1))
        if bar % 8 == 0:
            if kind == "boss":
                m.add("fx", tb, CRASH, 0.40)
                m.add("fx", tb, IMPACT, 0.35)
            else:
                m.add("fx", tb, CRASH, 0.52 if bi else 0.58)
                m.add("fx", tb, IMPACT, 0.55)
            m.midi(bar * 4, 0.5, 49, 106, 10)
        if kind == "boss" and bar % 4 == 0 and bar % 8 != 0:
            m.add("fx", tb, CRASH, 0.32)
        if bright and bar % 4 == 0:
            m.add("fx", tb, CRASH, 0.28)
        y = note(cache, ("pad", ch, cfg["pad_cut"]), lambda c=c: pop.pad_saw(c["pad"], m.bar, cutoff=cfg["pad_cut"], attack=0.04, release=0.35))
        m.add("pad", tb, y, (0.24 if kind != "boss" else 0.26) * (1.0 if bright else 0.82))
        arp_bar(bar, tb, c, cfg["arp_gain"] * (1.0 if bright else 0.84), double=(bi >= 1))
        if cfg["stab_gain"] > 0:
            stabs_bar(bar, tb, ch, c, cfg["stab_gain"] * (1.0 if bright else 0.84), high=(bi >= 2 or kind == "boss"))
        bass_bar(bar, tb, c, gain=1.0 if bright else 0.92, hard=hard)
        if bright:
            # high sparkle on beats 1 and 3 lifts the full blocks
            sb = min(c["arp"][3] + 12, 96)
            for bt, g in ((0.0, 0.14), (2.0, 0.10)):
                yb = note(cache, ("spark", sb), lambda q=sb: soft_bell(q, 0.7, index=0.9, decay=0.32))
                m.add("bells", tb + bt * spb, yb, g, pan=0.22 if bt == 0.0 else -0.22)
                m.midi(bar * 4 + bt, 0.5, sb, 90, 5)
        if last_bar:
            snare_roll(bar, last=True)
            m.add("fx", tb, RISER, 0.42)
        elif bar == bars - 2:
            m.add("fx", tb, RISER, 0.30)

    # melodies per 4-bar phrase
    plan = cfg["plan"]
    for pi, phr in enumerate(plan):
        b0 = pi * 4
        if kind == "ambient":
            pass
        else:
            lift = 1 if pi >= len(plan) // 2 else 0
            gain = (0.44 if kind != "boss" else 0.46) + 0.015 * lift
            play(phr, b0, gain, octave=(0.0, 0.20)[lift])
        if kind == "ambient":
            play(phr, b0, 0.46 if pi % 2 == 1 else 0.42, bell=0.80)
    return m


def master_loop(y, rms_db, ceiling_db=-1.5, tp_db=-0.85):
    """Static (memoryless) loop master: gain to RMS, soft limit, true-peak trim.

    Because the limiter is memoryless, a periodic loop stays periodic at the
    seam: the joined tail and head are shaped by the same curve.
    """
    mix = np.asarray(y, dtype=np.float64).copy()
    ceil, limtp = dsp.db(ceiling_db), dsp.db(tp_db)
    tp = 0.0
    for _ in range(4):
        mix *= dsp.db(rms_db) / max(float(np.sqrt(np.mean(mix ** 2))), 1e-12)
        mix = dsp.soft_limit(mix, ceiling=ceil, knee=0.70)
        up = resample_poly(mix, 4, 1, axis=0)
        tp = float(np.max(np.abs(up)))
        if tp > limtp:
            up = dsp.soft_limit(up, ceiling=limtp, knee=limtp * 0.82)
            mix = resample_poly(up, 1, 4, axis=0)[:len(mix)]
            tp = float(np.max(np.abs(resample_poly(mix, 4, 1, axis=0))))
        if tp <= limtp * 1.01:
            break
    up = resample_poly(mix, 4, 1, axis=0)
    tp = float(np.max(np.abs(up)))
    if tp > limtp:
        mix = mix * (limtp / tp)
        tp = float(np.max(np.abs(resample_poly(mix, 4, 1, axis=0))))
    return np.ascontiguousarray(mix), tp


def render_loop(n, verbose=True):
    """Render one loop: mix with finish, fold the tail onto the head, master."""
    cfg = SONGS[n]
    spec = SPECS[n]
    m = build_song(n)
    mix, stems, stats = finish(m, spec["gains"], spec["duck"], spec["send"],
                               rms_db=cfg["rms_db"] - 0.3, ceiling_db=-2.5, tp_db=-1.5,
                               fade_out_s=0.0, fade_in_s=0.0,
                               ir_kw=dict(duration=2.0, decay=0.46, damp=5200.0),
                               verbose=verbose, label=cfg["title"])
    T = int(round(cfg["bars"] * m.bar * SR))
    y = mix[:T].copy()
    rest = mix[T:]
    if len(rest):
        k = min(len(rest), T)
        y[:k] += rest[:k]
    y, tp = master_loop(y, cfg["rms_db"], ceiling_db=-1.4, tp_db=cfg["tp_db"])
    stats["loop_rms_db"] = float(20.0 * np.log10(max(float(np.sqrt(np.mean(y ** 2))), 1e-12)))
    stats["loop_true_peak"] = tp
    stats["loop_samples"] = int(len(y))
    return y, m, stats


def build_all(out_dir="songs", only=None, verbose=True):
    out = []
    ns = [only] if isinstance(only, int) else (list(only) if only else sorted(SONGS))
    for n in ns:
        cfg = SONGS[n]
        y, m, stats = render_loop(n, verbose=verbose)
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        wav = out_dir / f"{cfg['stem']}.wav"
        sf.write(str(wav), y.astype(np.float32), SR, subtype="PCM_24")
        mid = out_dir / f"{cfg['stem']}.mid"
        write_midi(mid, m.ev, bpm=m.bpm)
        out.append(dict(n=n, title=cfg["title"], wav=wav, mid=mid, midi=mid, stats=stats,
                        bpm=int(cfg["bpm"]), bars=int(cfg["bars"]), notes=len(m.ev),
                        duration_s=len(y) / SR))
    return out
