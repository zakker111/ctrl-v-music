"""CTRL-V ALL IN: one big uplifting drum track with every beat and every voice.

D major, 174 BPM, 112 bars = 154.48 s (2:34). Instrumental, no vocals, original
melodies. A tour through every CTRL-V beat family, then a long finale where
all drum kits, basses, leads, pads, choirs, stabs and arps play together.

Form (bars):
  intro 4 | hardcore 8 | rave 8 | funk 8 | hook1 8 | dnb 8 | tracker 8 |
  dub 4 | soul 8 | rough8 8 | hook2 8 | drumbreak 4 | final 24 | outro 4
  (bang at bar 108)

Sections and the styles they use:
  intro      heartbeat kick (WTF_MACHINE) -> build
  hardcore   UPLIFT + VELOCITY: bounce/march bass, chip + OPL drums, power_stab
  rave       STO LITSA + RAVE WING + SKY MODULE: dance kick, pop pump bass, pluck
  funk       FUNK BYTE + PRESS PLAY: broken kick, slap bass, epiano, brass, cowbell
  hook1      the main hook, chip + FM lead, drive/comet bass, bells
  dnb        JUNGLE FURY + IRON ENGINE: breakbeat, reese, metal_power, taiko, anvil
  tracker    PULSE RUNNER + PHOBIA II + SKY MODULE: OPL drums, fm_bass, fm_lead, roll_bass
  dub        BASS REACTOR: half-time wobble bass, taiko, lazer
  soul       AFTERGLOW + MIDNIGHT MODEM: soft kit, soul bass, epiano, organ, choir
  rough8     WTF_MACHINE + SCRATCH DISK + STAY/PRESS PLAY: screech/scratch bass,
             heartbeat kick, boing, coin, chirp, drunk lead, scratch lead
  hook2      the main hook with more layers
  drumbreak  a 4-bar drum solo: chip kit, OPL kit, pop kit, then all drums
  final      all drums, all basses in a 4-bar rotation, all leads, all pads
  outro      bang at bar 108, quiet resolve, fade
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from . import (bangers, chip, dos_fm, dsp, heroes, phobia_song, pop, remix_song,
               scratch, soul_song, sto_power, uplift, velocity, wtf)
from .dsp import SR
from .midi_export import write_midi
from .module6 import ARP16, Mix, finish, note, secmap

BPM = 174
BARS = 112
BANG = 108
SECS = [("intro", 4), ("hardcore", 8), ("rave", 8), ("funk", 8), ("hook1", 8),
        ("dnb", 8), ("tracker", 8), ("dub", 4), ("soul", 8), ("rough8", 8),
        ("hook2", 8), ("drumbreak", 4), ("final", 24), ("outro", 4)]
ARP = [0, 1, 2, 3, 2, 1, 2, 3, 0, 1, 2, 4, 3, 2, 1, 2]

# ---------------------------------------------------------------- harmony (D major)
CH = {
    "D":   dict(root=26, pad=[50, 54, 57, 62], arp=[62, 66, 69, 74]),   # D F# A
    "Bm":  dict(root=35, pad=[50, 54, 59, 62], arp=[62, 66, 71, 74]),   # B D F#
    "G":   dict(root=31, pad=[50, 55, 59, 62], arp=[59, 62, 67, 71]),   # G B D
    "A":   dict(root=33, pad=[52, 57, 61, 64], arp=[61, 64, 69, 73]),   # A C# E
    "F#m": dict(root=30, pad=[54, 57, 61, 66], arp=[66, 69, 73, 78]),   # F# A C#
}
MAIN = ["D", "Bm", "G", "A"]
FUNK_P = ["D", "G", "D", "A", "D", "G", "D", "A"]
SOUL_P = ["G", "A", "F#m", "Bm", "G", "A", "D", "D"]
DUB_P = ["Bm", "G", "D", "A"]
OUT_P = ["D", "A", "D", "D"]
PROG = (MAIN + MAIN * 2 + MAIN * 2 + FUNK_P + MAIN * 2 + MAIN * 2 + MAIN * 2 + DUB_P
        + SOUL_P + MAIN * 2 + MAIN * 2 + MAIN + MAIN * 6 + OUT_P)

# ---------------------------------------------------------------- bass riffs (16th grid)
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
FUNK_B = [(0, 0, 1.0), (2, 0, 0.90), (3, 12, 0.85), (6, 7, 0.85), (7, 10, 0.80), (8, 0, 1.0),
          (10, 0, 0.85), (11, 12, 0.85), (14, 7, 0.85)]
DNB_B = [(0, 0, 1.0), (1, 12, 0.70), (2, 0, 0.78), (3, 0, 0.60), (4, 0, 0.95), (6, 7, 0.80),
         (7, 0, 0.62), (8, 0, 0.95), (9, 12, 0.70), (10, 0, 0.78), (11, 0, 0.62), (12, 7, 0.82),
         (13, 0, 0.64), (14, 12, 0.85), (15, 7, 0.80)]
SCREECH_B = [(0, 0, 1.0), (1, 0, 0.62), (2, 12, 0.82), (4, 0, 1.0), (5, 0, 0.60), (6, 12, 0.86),
             (7, 0, 0.64), (8, 0, 1.0), (9, 0, 0.62), (10, 12, 0.84), (11, 0, 0.60), (12, 7, 0.82),
             (13, 0, 0.62), (14, 12, 0.86), (15, 0, 0.70)]
GROWL_A = [(0.0, 0.9, 2.33, 0, 0.0), (1.5, 0.5, 4.67, 0, 0.5), (2.0, 0.75, 3.5, "third", 1.0),
           (2.75, 0.25, 7.0, 0, 0.2), (3.25, 0.75, 4.67, 0, 0.8)]
GROWL_B = [(0.0, 1.4, 2.33, 0, 0.0), (1.5, 0.5, 6.0, 12, 0.4), (2.0, 0.5, 4.67, 0, 0.6),
           (2.5, 0.5, 7.0, 7, 0.9), (3.0, 0.5, 4.67, 0, 0.1), (3.5, 0.5, 9.33, 0, 0.5)]

# ---------------------------------------------------------------- melodies (beat, beats, midi)
# A theme (8 bars, over D Bm G A x2)
A_THEME = [
    (0, .75, 74), (.75, .25, 76), (1, .5, 78), (1.5, .5, 81), (2, .5, 78), (2.5, .5, 76), (3, 1, 74),
    (4, .75, 71), (4.75, .25, 74), (5, .5, 78), (5.5, .5, 74), (6, .5, 83), (6.5, .5, 81), (7, 1, 78),
    (8, .75, 79), (8.75, .25, 83), (9, .5, 86), (9.5, .5, 83), (10, .5, 79), (10.5, .5, 83), (11, .75, 86), (11.75, .25, 83),
    (12, .75, 85), (12.75, .25, 83), (13, .5, 81), (13.5, .5, 79), (14, .5, 81), (14.5, .5, 83), (15, 1, 85),
    (16, .75, 78), (16.75, .25, 81), (17, .5, 86), (17.5, .5, 83), (18, .5, 81), (18.5, .5, 78), (19, 1, 74),
    (20, .75, 74), (20.75, .25, 78), (21, .5, 83), (21.5, .5, 81), (22, .5, 78), (22.5, .5, 74), (23, 1, 71),
    (24, .75, 79), (24.75, .25, 83), (25, .5, 86), (25.5, .5, 88), (26, .5, 86), (26.5, .5, 83), (27, .5, 79), (27.5, .5, 83),
    (28, .5, 81), (28.5, .5, 85), (29, .75, 88), (29.75, .25, 85), (30, .5, 83), (30.5, .5, 85), (31, 1, 81),
]
# HOOK (8 bars, the main uplifting theme)
HOOK = [
    (0, .5, 78), (.5, .5, 81), (1, .5, 86), (1.5, .5, 85), (2, .5, 83), (2.5, .5, 81), (3, .75, 78), (3.75, .25, 81),
    (4, .5, 83), (4.5, .5, 81), (5, .5, 83), (5.5, .5, 86), (6, .5, 83), (6.5, .5, 78), (7, 1, 74),
    (8, .5, 79), (8.5, .5, 83), (9, .5, 86), (9.5, .5, 83), (10, .5, 81), (10.5, .5, 79), (11, .75, 83), (11.75, .25, 86),
    (12, .5, 81), (12.5, .5, 85), (13, .75, 88), (13.75, .25, 85), (14, .5, 81), (14.5, .5, 83), (15, 1, 85),
    (16, .5, 78), (16.5, .5, 81), (17, .5, 86), (17.5, .5, 85), (18, .5, 83), (18.5, .5, 81), (19, .75, 86), (19.75, .25, 88),
    (20, .5, 86), (20.5, .5, 85), (21, .5, 83), (21.5, .5, 81), (22, .5, 83), (22.5, .5, 86), (23, 1, 83),
    (24, .5, 83), (24.5, .5, 86), (25, .5, 88), (25.5, .5, 86), (26, .5, 83), (26.5, .5, 81), (27, .75, 83), (27.75, .25, 86),
    (28, .5, 81), (28.5, .5, 85), (29, .5, 88), (29.5, .5, 85), (30, .5, 83), (30.5, .5, 85), (31, 1, 81),
]
# FUNK riff (8 bars, over D G D A x2)
FUNK4 = [
    (0, .25, 74), (.25, .25, 74), (.5, .25, 78), (.75, .25, 74), (1, .5, 81), (1.5, .25, 78), (1.75, .25, 74), (2, .5, 78), (2.5, .5, 81), (3, .5, 78), (3.5, .5, 74),
    (4, .25, 79), (4.25, .25, 79), (4.5, .25, 83), (4.75, .25, 79), (5, .5, 86), (5.5, .25, 83), (5.75, .25, 79), (6, .5, 83), (6.5, .5, 86), (7, .5, 83), (7.5, .5, 79),
    (8, .25, 74), (8.25, .25, 74), (8.5, .25, 78), (8.75, .25, 74), (9, .5, 81), (9.5, .25, 78), (9.75, .25, 74), (10, .5, 78), (10.5, .5, 81), (11, .5, 83), (11.5, .5, 86),
    (12, .25, 81), (12.25, .25, 81), (12.5, .25, 85), (12.75, .25, 81), (13, .5, 88), (13.5, .25, 85), (13.75, .25, 81), (14, .5, 85), (14.5, .5, 81), (15, .25, 83), (15.25, .25, 85), (15.5, .5, 81),
]
FUNK = FUNK4 + [(b + 16, d, n) for b, d, n in FUNK4]
# DNB riff (8 bars, two-step 16th stabs)
DNB4 = [
    (0, .25, 74), (.5, .25, 74), (1, .25, 78), (1.5, .25, 74), (2, .25, 81), (2.5, .25, 78), (3, .25, 74), (3.5, .25, 78),
    (4, .25, 71), (4.5, .25, 71), (5, .25, 74), (5.5, .25, 71), (6, .25, 78), (6.5, .25, 74), (7, .25, 71), (7.5, .25, 74),
    (8, .25, 79), (8.5, .25, 79), (9, .25, 83), (9.5, .25, 79), (10, .25, 86), (10.5, .25, 83), (11, .25, 79), (11.5, .25, 83),
    (12, .25, 81), (12.5, .25, 81), (13, .25, 85), (13.5, .25, 81), (14, .25, 88), (14.5, .25, 85), (15, .25, 81), (15.5, .25, 85),
]
DNB = DNB4 + [(b + 16, d, n) for b, d, n in DNB4]
# TRACKER theme (8 bars, fast FM lead)
TRK = [
    (0, .5, 74), (.5, .5, 78), (1, .5, 81), (1.5, .5, 86), (2, .5, 83), (2.5, .5, 81), (3, .5, 78), (3.5, .5, 81),
    (4, .25, 83), (4.25, .25, 81), (4.5, .25, 78), (4.75, .25, 74), (5, .5, 78), (5.5, .5, 81), (6, .5, 86), (6.5, .5, 83),
    (7, .25, 81), (7.25, .25, 78), (7.5, .5, 83),
    (8, .5, 79), (8.5, .5, 83), (9, .5, 86), (9.5, .5, 83), (10, .5, 79), (10.5, .5, 81), (11, .5, 83), (11.5, .5, 86),
    (12, .5, 85), (12.5, .5, 88), (13, .5, 85), (13.5, .5, 81), (14, .5, 85), (14.5, .5, 83), (15, .5, 85), (15.5, .5, 88),
    (16, .5, 86), (16.5, .5, 83), (17, .5, 81), (17.5, .5, 78), (18, .5, 81), (18.5, .5, 83), (19, .5, 86), (19.5, .5, 88),
    (20, .5, 86), (20.5, .5, 83), (21, .5, 81), (21.5, .5, 78), (22, .5, 83), (22.5, .5, 81), (23, .5, 78), (23.5, .5, 83),
    (24, .5, 79), (24.5, .5, 83), (25, .5, 86), (25.5, .5, 88), (26, .5, 86), (26.5, .5, 83), (27, .5, 86), (27.5, .5, 83),
    (28, .25, 81), (28.25, .25, 83), (28.5, .25, 85), (28.75, .25, 86), (29, .5, 88), (29.5, .25, 86), (29.75, .25, 85),
    (30, .25, 83), (30.25, .25, 81), (30.5, .25, 83), (30.75, .25, 85), (31, .5, 81), (31.5, .5, 85),
]
# DUB hook (4 bars, over Bm G D A)
DUBH = [
    (0, 1, 78), (1, .5, 81), (1.5, .5, 83), (2, 1, 86), (3, .5, 83), (3.5, .5, 81),
    (4, 1, 83), (5, .5, 86), (5.5, .5, 88), (6, 1, 86), (7, 1, 83),
    (8, 1, 86), (9, .5, 83), (9.5, .5, 81), (10, 1, 78), (11, .5, 81), (11.5, .5, 83),
    (12, .5, 81), (12.5, .5, 81), (13, 1, 85), (14, .5, 88), (14.5, .5, 86), (15, 1, 85),
]
# SOUL theme (8 bars, over G A F#m Bm G A D D)
SOUL = [
    (0, 1, 79), (1, .5, 83), (1.5, .5, 86), (2, 1.5, 88), (3.5, .5, 86),
    (4, 1, 85), (5, .5, 88), (5.5, .5, 85), (6, 1, 81), (7, 1, 85),
    (8, 1, 81), (9, .5, 85), (9.5, .5, 81), (10, 1, 78), (11, 1, 81),
    (12, 1, 83), (13, .5, 86), (13.5, .5, 83), (14, 1.5, 78), (15.5, .5, 74),
    (16, .5, 79), (16.5, .5, 83), (17, 1, 86), (18, .5, 88), (18.5, .5, 86), (19, 1, 83),
    (20, .5, 85), (20.5, .5, 88), (21, .5, 86), (21.5, .5, 85), (22, 1, 81), (23, 1, 85),
    (24, 1, 86), (25, .5, 83), (25.5, .5, 81), (26, 1, 78), (27, .5, 81), (27.5, .5, 78),
    (28, .5, 74), (28.5, .5, 78), (29, 1, 81), (30, 2, 86),
]
# ROUGH8 riff (8 bars, busy 8-bit, over D Bm G A x2)
ROUGH4 = [
    (0, .25, 74), (.25, .25, 74), (.5, .25, 86), (.75, .25, 74), (1, .5, 74), (1.5, .25, 78), (1.75, .25, 74), (2, .25, 74), (2.25, .25, 74), (2.5, .25, 86), (2.75, .25, 74), (3, .5, 78), (3.5, .5, 81),
    (4, .25, 71), (4.25, .25, 71), (4.5, .25, 83), (4.75, .25, 71), (5, .5, 71), (5.5, .25, 74), (5.75, .25, 71), (6, .25, 71), (6.25, .25, 71), (6.5, .25, 83), (6.75, .25, 71), (7, .5, 74), (7.5, .5, 78),
    (8, .25, 79), (8.25, .25, 79), (8.5, .25, 86), (8.75, .25, 79), (9, .5, 79), (9.5, .25, 83), (9.75, .25, 79), (10, .25, 79), (10.25, .25, 79), (10.5, .25, 86), (10.75, .25, 79), (11, .5, 83), (11.5, .5, 86),
    (12, .25, 81), (12.25, .25, 81), (12.5, .25, 88), (12.75, .25, 81), (13, .5, 81), (13.5, .25, 85), (13.75, .25, 81), (14, .25, 81), (14.25, .25, 81), (14.5, .25, 88), (14.75, .25, 81), (15, .5, 85), (15.5, .5, 81),
]
ROUGH = ROUGH4 + [(b + 16, d, n) for b, d, n in ROUGH4]
# ================================================================ build

def build_allstars(spec=None):
    at, bars = secmap(SECS)
    assert bars == BARS, bars
    assert len(PROG) == BARS, len(PROG)
    m = Mix(BARS, BPM)
    spb, step, bar_s = m.spb, m.step, m.bar
    cache = {}
    R = {}

    def reg(group, name):
        R.setdefault(group, set()).add(name)

    # ------------------------------------------------------------ drum voices
    D = dict(
        ckick=chip.kick(duration=0.27, f_start=218.0, f_end=48.0, pitch_decay=0.029, amp_decay=0.108, drive=2.4, click=0.40),
        ckick2=chip.kick(duration=0.25, f_start=236.0, f_end=50.0, pitch_decay=0.025, amp_decay=0.098, drive=2.6, click=0.42),
        okick=dos_fm.opl_kick(dur=0.27, f_start=205.0, f_end=49.0, pitch_decay=0.029, amp_decay=0.108, drive=2.2, click=0.44),
        dkick=dsp.kick(),
        pkick=pop.dance_kick(),
        skick=soul_song.soul_kick(),
        csn=chip.snare(0.18, seed=41), csn2=chip.snare(0.16, seed=47),
        osn=dos_fm.opl_snare(0.19, seed=29),
        clap=dsp.clap(0.22, seed=61, tail=0.05),
        pclap=pop.clap_snare(),
        gsn=phobia_song.gated_snare(19, 0.20),
        bsn=soul_song.brush_snare(),
        ghost=chip.snare(0.10, seed=43), ghost2=chip.snare(0.09, seed=49),
        hat=chip.hat(), hat2=chip.hat(seed=19), ohat=chip.hat(open_=True), ohat2=chip.hat(open_=True, seed=19),
        phat=dsp.hat(), pohat=dsp.open_hat(),
        fhat=dos_fm.opl_hat(), fohat=dos_fm.opl_hat(open_=True),
        shat=soul_song.soft_hat(), sohat=soul_song.soft_hat(open_=True),
        shaker=soul_song.shaker(), shakerH=remix_song.shaker_hit(),
        tamb=soul_song.tamb(), tambH=remix_song.tambourine_hit(),
        rimS=soul_song.rim(), rimH=remix_song.rim_hit(), cowbell=remix_song.cowbell_hit(),
        tick=dsp.tick(),
        ccrash=chip.crash(1.05, 0.27), ocrash=dos_fm.opl_crash(1.05, 0.26),
        pcrash=pop.crash(1.5, 0.38), scrash=soul_song.soft_crash(),
        ctomH=chip.tom(142.0, 0.15), ctomM=chip.tom(106.0, 0.17), ctomL=chip.tom(80.0, 0.21),
        otomH=dos_fm.opl_tom(140.0, 0.16), otomM=dos_fm.opl_tom(105.0, 0.18), otomL=dos_fm.opl_tom(80.0, 0.22),
        boom=pop.boom(2.6), oboom=dos_fm.opl_boom(2.2), impact=dsp.impact(1.6),
        riser=dsp.riser(bar_s), riser2=dsp.riser(2 * bar_s),
        tbig=heroes.taiko(33, dur=1.0, drive=2.2, skin=0.25, seed=67),
        tmid=heroes.taiko(38, dur=0.7, drive=1.8, skin=0.20, seed=68),
        thi=heroes.taiko(45, dur=0.45, drive=1.6, skin=0.18, seed=69),
        anvlo=heroes.anvil(freq=186.0, dur=0.7, decay=0.20, drive=1.5, seed=61),
        anvhi=heroes.anvil(freq=415.0, dur=0.45, decay=0.12, drive=1.3, seed=62, bright=1.15),
        boing=bangers.boing(), coin=chip.coin(),
        lazer=heroes.lazer(0.45, 2600.0, 160.0),
        sirenH=heroes.siren(1.4), sirenU=uplift.siren(1.6), chirp=scratch.high_chirp(0.9),
    )

    # ------------------------------------------------------------ synth voices
    def n_bass(kind, midi, dur):
        key = ("b", kind, midi, round(dur, 3))
        def mk():
            if kind == "drive": return velocity.drive_bass(midi, dur)
            if kind == "bounce": return uplift.bounce_bass(midi, dur)
            if kind == "march": return uplift.march_bass(midi, dur)
            if kind == "comet": return uplift.comet_bass(midi, dur)
            if kind == "menace": return uplift.menace_bass(midi, dur)
            if kind == "slap": return dos_fm.slap_bass(midi, dur, drive=2.2)
            if kind == "pump": return pop.pump_bass(midi, dur)
            if kind == "power": return sto_power.power_bass(midi, dur)
            if kind == "reese": return heroes.reese_bass(midi, dur)
            if kind == "fmchip": return chip.fm_bass_note(midi, dur)
            if kind == "fmphob": return phobia_song.fm_bass(midi, dur)
            if kind == "roll": return bangers.roll_bass(midi, dur)
            if kind == "arcade": return bangers.arcade_bass(midi, dur)
            if kind == "drunk": return bangers.drunk_bass(midi, dur)
            if kind == "screech": return wtf.screech_bass(midi, dur)
            if kind == "scratch": return scratch.scratch_bass(midi, dur)
            if kind == "soul": return soul_song.bass_note(midi, dur)
            if kind == "techno": return dsp.bass_note(midi, dur)
            if kind == "sub": return wtf.sub_bass(midi, dur)
            if kind == "subnote": return heroes.sub_note(midi, dur)
            raise KeyError(kind)
        reg("bass", kind)
        return note(cache, key, mk)

    def n_lead(kind, midi, dur, duty=0.25, layer=0.0):
        key = ("l", kind, midi, round(dur, 4), duty, layer)
        def mk():
            if kind == "chip": return chip.lead_note(midi, dur, duty=duty, octave_layer=layer)
            if kind == "fm": return dos_fm.lead(midi, dur, vibrato=True, octave_layer=layer)
            if kind == "fmlead": return phobia_song.fm_lead(midi, dur, layer=bool(layer))
            if kind == "pluck": return pop.pluck(midi, dur)
            if kind == "drunk": return bangers.drunk_lead(midi, dur, duty=duty)
            if kind == "scratch": return scratch.scratch_lead(midi, dur, duty=duty, octave_layer=layer)
            if kind == "ep": return soul_song.ep_note(midi, dur)
            if kind == "organ": return soul_song.organ_note(midi, dur)
            if kind == "epf": return dos_fm.epiano(midi, dur)
            if kind == "techno": return dsp.lead_note(midi, dur)
            raise KeyError(kind)
        reg("lead", kind)
        return note(cache, key, mk)

    def n_pad(kind, name, dur):
        c = CH[name]
        key = ("p", kind, name, round(dur, 3))
        def mk():
            if kind == "chip": return chip.chord_note(c["pad"], dur, duty=0.25)
            if kind == "saw": return pop.pad_saw(c["pad"], dur)
            if kind == "soft": return dsp.pad_chord(c["pad"], dur, cutoff=1300.0, attack=0.03, release=0.22)
            if kind == "choir": return soul_song.vox_chord([p + 12 for p in c["pad"][:3]], dur, "aah")
            if kind == "ooh": return soul_song.vox_chord([p + 12 for p in c["pad"][:3]], dur, "ooh")
            if kind == "choirp": return phobia_song.dark_choir(c["pad"], dur)
            raise KeyError(kind)
        reg("pad", kind)
        return note(cache, key, mk)

    def n_stab(kind, name, dur):
        c = CH[name]
        key = ("s", kind, name, round(dur, 3))
        def mk():
            if kind == "power": return uplift.power_stab(c["pad"] + [c["pad"][0] + 12], dur)
            if kind == "brass": return dos_fm.brass(c["pad"] + [c["pad"][0] + 12], dur)
            if kind == "techno": return dsp.stab(c["pad"], dur)
            if kind == "pluck": return pop.chord_pluck(c["pad"] + [c["pad"][0] + 12], dur)
            raise KeyError(kind)
        reg("stab", kind)
        return note(cache, key, mk)

    def n_bell(midi, dur):
        reg("lead", "bell")
        return note(cache, ("bell", midi, round(dur, 3)), lambda: chip.bell_note(midi, dur))

    # ------------------------------------------------------------ small helpers
    def kd(name, t, g=1.0, note_=36, vel=112):
        m.kick(t, D[name], g)
        m.midi(t / spb, 0.25, note_, vel, 10)
        reg("drum", name)

    def pr(name, t, g=0.7, pan=0.0, note_=None, vel=104, dur=0.22):
        m.add("snare", t, D[name], g, pan)
        if note_ is not None:
            m.midi(t / spb, dur, note_, vel, 10)
        reg("drum", name)

    def ht(name, t, g=0.3, pan=0.0):
        m.add("hats", t, D[name], g, pan)
        reg("drum", name)

    def fxp(name, t, g=0.5, pan=0.0):
        m.add("fx", t, D[name], g, pan)
        reg("drum", name)

    def play(notes, b0, kind, gain, duty=0.25, layer=0.0, octave=False, low=False, pan=0.0):
        for b, d, nn in notes:
            t = (b0 * 4 + b) * spb
            m.add("lead", t, n_lead(kind, nn, d * spb, duty, layer), gain, pan)
            m.midi(b0 * 4 + b, d, nn, 106, 4)
            if octave:
                m.add("lead", t, n_lead(kind, nn + 12, d * spb, 0.5, 0.0), gain * 0.40, pan)
            if low:
                m.add("lead", t, n_lead(kind, nn - 12, d * spb, 0.5, 0.0), gain * 0.34, pan)

    def bells(notes, b0, g, shift=12):
        for b, d, nn in notes:
            if abs(b - round(b)) < 1e-6:
                t = (b0 * 4 + b) * spb
                m.add("bells", t, n_bell(nn + shift, spb * 0.9), g, pan=0.2 if int(b) % 2 == 0 else -0.2)
                m.midi(b0 * 4 + b, 0.5, nn + shift, 96, 4)

    def arp(name, bar, g, duty=0.25, double=0.0):
        c = CH[name]
        tn = c["arp"] + [c["arp"][0] + 12]
        tb = bar * bar_s
        for s, idx in enumerate(ARP):
            y = note(cache, ("arp", duty, tn[idx]), lambda q=tn[idx], du=duty: chip.arp_note(q, step * 0.9, duty=du))
            v = 1.0 if s % 4 == 0 else (0.8 if s % 2 == 0 else 0.62)
            m.add("arp", tb + s * step, y, g * v, pan=0.32 if s % 2 == 0 else -0.32)
            if double:
                yh = note(cache, ("arp", duty, tn[idx] + 12), lambda q=tn[idx], du=duty: chip.arp_note(q + 12, step * 0.9, duty=du))
                m.add("arp", tb + s * step, yh, double * v, pan=-0.32 if s % 2 == 0 else 0.32)
        reg("arp", "chip.arp")

    def arp_t(name, bar, g, contour=ARP16):
        c = CH[name]
        tn = c["arp"] + [c["arp"][0] + 12]
        tb = bar * bar_s
        for s, idx in enumerate(contour):
            y = note(cache, ("arpt", tn[idx]), lambda q=tn[idx]: dsp.arp_note(q, step * 0.9))
            m.add("arp", tb + s * step, y, g * (1.0 if s % 4 == 0 else 0.7), pan=-0.3 if s % 2 else 0.3)
        reg("arp", "techno.arp")

    def ep(name, bar, g):
        c = CH[name]
        tn = c["arp"] + [c["arp"][0] + 12]
        tb = bar * bar_s
        for s in range(0, 16, 2):
            idx = ARP[s]
            y = note(cache, ("epc", tn[idx]), lambda q=tn[idx]: dos_fm.epiano(q, step * 1.7))
            m.add("stab", tb + s * step, y, g * (1.0 if s % 4 == 0 else 0.78), pan=0.20 if s % 4 == 0 else -0.20)
        reg("stab", "fm.epiano")

    def bassline(kind, name, bar, pat, g=0.72, dur_mul=1.65, subg=0.0, octv=0.0, shift=0, sub_kind="sub"):
        c = CH[name]
        rb = c["root"] + 12 + shift
        tb = bar * bar_s
        for s, off, gg in pat:
            nn = rb + off
            y = n_bass(kind, nn, step * dur_mul)
            m.add("bass", tb + s * step, y, g * gg)
            m.midi(bar * 4 + s / 4, 0.18, nn - 12, 108, 1)
            if octv:
                m.add("bass", tb + s * step, n_bass(kind, nn + 12, step * dur_mul), g * octv * gg, pan=0.10 if off else -0.10)
        if subg:
            m.add("bass", tb, n_bass(sub_kind, c["root"], 1.9 * spb), subg)
            m.add("bass", tb + 8 * step, n_bass(sub_kind, c["root"], 1.5 * spb), subg * 0.88)

    # ============================================================ INTRO (bars 0-3)
    for i in range(4):
        name = PROG[i]
        c = CH[name]
        tb = i * bar_s
        for s, g in ((0, 0.92), (2, 0.55), (8, 0.88), (10, 0.52)):          # WTF heartbeat
            kd("ckick2", tb + s * step, g * (0.75 + 0.08 * i))
        if i >= 1:
            for s in (0, 4, 8, 12):
                kd("okick", tb + s * step, 0.40 + 0.08 * i)
            for s in range(16):
                ht("hat2" if s % 2 == 0 else "hat", tb + s * step, 0.16 + 0.01 * i, pan=0.24 if s % 2 == 0 else -0.24)
                ht("shaker", tb + s * step, 0.14, pan=-0.3 if s % 4 < 2 else 0.3)
        if i >= 2:
            m.add("pad", tb, n_pad("saw", name, bar_s), 0.24)
            for s in (2, 6, 10, 14):
                ht("tamb", tb + s * step, 0.20, pan=0.25)
            arp(name, i, 0.15, duty=0.25)
            m.add("bass", tb, n_bass("sub", c["root"], 1.9 * spb), 0.40)
            m.add("bass", tb + 8 * step, n_bass("sub", c["root"], 1.5 * spb), 0.36)
        else:
            m.add("pad", tb, n_pad("soft", name, bar_s), 0.22)
        if i == 0:
            pr("anvlo", tb, 0.40, pan=-0.2)
        if i == 1:
            pr("anvhi", tb + 8 * step, 0.30, pan=0.3)
        if i == 2:
            fxp("riser2", tb, 0.36)
        if i == 3:
            for s, nm in ((0, "tbig"), (6, "tmid"), (10, "tmid"), (12, "tbig"), (14, "thi")):
                pr(nm, tb + s * step, 0.50 + 0.05 * (s % 3))
            for s in range(16):
                pr("ghost" if s < 8 else "csn2", tb + s * step, 0.20 + 0.032 * s, pan=0.2 if s % 2 else -0.2)
            fxp("sirenU", tb, 0.28)
    kd("ckick", 4 * bar_s, 0.92)
    fxp("impact", 4 * bar_s, 0.55)
    fxp("ccrash", 4 * bar_s, 0.55)

    # ============================================================ HARDCORE (bars 4-11) UPLIFT + VELOCITY
    for k in range(8):
        bar = 4 + k
        name = PROG[bar]
        c = CH[name]
        tb = bar * bar_s
        hard = k >= 4
        for s in (0, 4, 8, 12):
            kd("ckick", tb + s * step, 0.92)
        if k % 2 == 1:
            kd("ckick", tb + 14 * step, 0.62)
        if k == 7:
            for s in (6, 10):
                kd("ckick", tb + s * step, 0.56)
        for s in (4, 12):
            pr("csn", tb + s * step, 0.80, note_=38, vel=112)
            pr("clap", tb + s * step, 0.42, pan=0.1)
        for s in (7, 15):
            pr("ghost", tb + s * step, 0.26 if hard else 0.22)
        for s in range(16):
            if k < 4 and s % 2 == 1:
                continue
            v = 0.36 if s % 4 == 0 else (0.25 if s % 2 == 0 else 0.14)
            ht("hat", tb + s * step, v, pan=0.26 if s % 2 == 0 else -0.26)
        if hard:
            for s in (2, 6, 10, 14):
                ht("ohat2", tb + s * step, 0.25, pan=-0.22 if s % 4 == 2 else 0.22)
                pr("clap", tb + s * step, 0.24, pan=0.24 if s in (2, 10) else -0.24)
        if k % 4 == 3:
            for i, (s, tom) in enumerate(((12, "ctomH"), (13, "ctomM"), (14, "ctomL"), (15, "ctomL"))):
                pr(tom, tb + s * step, 0.46 + 0.10 * i, pan=0.3 if i < 2 else -0.3, note_=41 + i, dur=0.2)
        if k == 0 or k == 4:
            fxp("ccrash", tb, 0.52)
            fxp("impact", tb, 0.46 if k == 0 else 0.30)
        if k < 4:
            bassline("bounce", name, bar, P1, g=0.70, subg=0.60)
        else:
            bassline("march", name, bar, P3, g=0.70, subg=0.60)
        arp(name, bar, 0.26 if not hard else 0.31, duty=0.25, double=0.14 if hard else 0.0)
        for s in (2, 6, 10, 14):
            m.add("stab", tb + s * step, n_stab("power", name, 0.22), 0.34 if not hard else 0.40,
                  pan=0.26 if s in (2, 10) else -0.26)
            m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 96, 2)
    tb = 11 * bar_s
    for s in range(8, 16):
        pr("ghost", tb + s * step, 0.22 + 0.03 * (s - 8))
    fxp("riser", tb + 8 * step, 0.36)
    fxp("sirenH", tb + 8 * step, 0.26)
    play(A_THEME, 4, "chip", 0.48, duty=0.25)
    play(A_THEME, 8, "chip", 0.50, duty=0.25, layer=0.32)
    play(A_THEME, 8, "fm", 0.22)

    # ============================================================ RAVE (bars 12-19) STO LITSA + RAVE WING
    for k in range(8):
        bar = 12 + k
        name = PROG[bar]
        c = CH[name]
        tb = bar * bar_s
        hard = k >= 4
        for s in (0, 4, 8, 12):
            kd("pkick", tb + s * step, 0.92)
        for s in (4, 12):
            pr("pclap", tb + s * step, 0.74)
        for s in range(16):
            ht("phat", tb + s * step, 0.26 if s % 4 == 0 else (0.18 if s % 2 == 0 else 0.10),
               pan=0.24 if s % 2 == 0 else -0.24)
            ht("shakerH", tb + s * step, 0.10, pan=-0.28 if s % 4 < 2 else 0.28)
        for s in (2, 6, 10, 14):
            ht("pohat", tb + s * step, 0.24, pan=-0.2 if s % 4 == 2 else 0.2)
            pr("cowbell", tb + s * step, 0.20 if not hard else 0.24, pan=0.2)
        if k % 4 == 3:
            pr("tambH", tb + 12 * step, 0.30, pan=0.2)
            pr("tambH", tb + 15 * step, 0.24, pan=-0.2)
        if k == 0 or k == 4:
            fxp("pcrash", tb, 0.55)
            fxp("impact", tb, 0.45)
        if k == 7:
            fxp("riser", tb + 8 * step, 0.36)
            for s in range(8, 16):
                pr("ghost2", tb + s * step, 0.20 + 0.03 * (s - 8))
        rb = c["root"] + 12
        for s in (2, 6, 10, 14):
            m.add("bass", tb + s * step, n_bass("pump", rb, step * 1.5), 0.80)
            m.add("bass", tb + s * step, n_bass("sub", c["root"], step * 1.6), 0.50)
            if hard:
                m.add("bass", tb + s * step, n_bass("power", rb, step * 1.5), 0.34)
            m.add("stab", tb + s * step, n_stab("pluck", name, 0.22), 0.36, pan=0.25 if s in (2, 10) else -0.25)
        m.add("bass", tb, n_bass("sub", c["root"], 1.9 * spb), 0.44)
        m.add("pad", tb, n_pad("saw", name, bar_s), 0.30)
        arp(name, bar, 0.24, duty=0.125)
    play(A_THEME, 12, "pluck", 0.44)
    play(A_THEME, 16, "pluck", 0.46)
    play(A_THEME, 16, "fm", 0.24, layer=0.32)

    # ============================================================ FUNK (bars 20-27) FUNK BYTE + PRESS PLAY
    for k in range(8):
        bar = 20 + k
        name = PROG[bar]
        c = CH[name]
        tb = bar * bar_s
        for s, g in ((0, 0.95), (6, 0.62), (8, 0.88), (11, 0.60)):
            kd("dkick", tb + s * step, g)
        for s in (4, 12):
            pr("osn", tb + s * step, 0.78, note_=38, vel=112)
            pr("tambH", tb + s * step, 0.26, pan=0.2)
        for s in (2, 7, 10, 15):
            pr("rimH" if s in (7, 15) else "rimS", tb + s * step, 0.30, pan=-0.25 if s in (2, 10) else 0.25,
               note_=37, vel=92, dur=0.1)
        for s in range(16):
            ht("shat", tb + s * step, 0.30 if s % 4 == 0 else 0.16, pan=0.26 if s % 2 == 0 else -0.26)
            ht("shaker", tb + s * step, 0.13, pan=-0.3 if s % 4 < 2 else 0.3)
        for s in (2, 10):
            pr("cowbell", tb + s * step, 0.20, pan=0.25)
        if k % 4 == 3:
            fxp("pcrash", tb, 0.40)
        bassline("slap", name, bar, FUNK_B, g=0.74, subg=0.52)
        ep(name, bar, 0.26)
        for s in (3, 11):
            m.add("stab", tb + s * step, n_stab("brass", name, 0.20), 0.34, pan=0.22 if s == 3 else -0.22)
        m.add("pad", tb, n_pad("soft", name, bar_s), 0.20)
        arp(name, bar, 0.20, duty=0.125)
    play(FUNK, 20, "chip", 0.46, duty=0.125)
    play(FUNK, 24, "chip", 0.48, duty=0.125, layer=0.30)
    play(FUNK, 24, "ep", 0.26)

    # ============================================================ HOOK 1 (bars 28-35)
    for k in range(8):
        bar = 28 + k
        name = PROG[bar]
        c = CH[name]
        tb = bar * bar_s
        hard = k >= 4
        for s in (0, 4, 8, 12):
            kd("ckick", tb + s * step, 0.95)
            if hard:
                kd("pkick", tb + s * step, 0.45)
        if k % 2 == 1:
            kd("ckick", tb + 14 * step, 0.62)
        for s in (4, 12):
            pr("csn", tb + s * step, 0.84, note_=38, vel=114)
            pr("pclap", tb + s * step, 0.52)
        for s in (7, 15):
            pr("ghost2", tb + s * step, 0.24)
        for s in range(16):
            ht("hat", tb + s * step, 0.36 if s % 4 == 0 else (0.25 if s % 2 == 0 else 0.14),
               pan=0.26 if s % 2 == 0 else -0.26)
        for s in (2, 6, 10, 14):
            ht("ohat", tb + s * step, 0.25, pan=-0.22 if s % 4 == 2 else 0.22)
            pr("tamb", tb + s * step, 0.20, pan=0.2)
            if hard:
                pr("clap", tb + s * step, 0.24, pan=0.24 if s in (2, 10) else -0.24)
        if k % 4 == 3 or (hard and k % 2 == 1):
            for i, (s, tom) in enumerate(((12, "ctomH"), (13, "ctomM"), (14, "ctomL"), (15, "ctomL"))):
                pr(tom, tb + s * step, 0.46 + 0.10 * i, pan=0.3 if i < 2 else -0.3, note_=41 + i, dur=0.2)
        if k == 0 or k == 4:
            fxp("ccrash", tb, 0.55)
            fxp("impact", tb, 0.55)
        if k == 0:
            fxp("sirenU", tb, 0.22)
        if k == 7:
            for s in range(8):
                pr("ghost2", tb + s * step, 0.20 + 0.03 * s)
            fxp("riser", tb + 8 * step, 0.36)
        if not hard:
            bassline("drive", name, bar, P3, g=0.72, subg=0.64)
        else:
            bassline("comet", name, bar, P4, g=0.72, subg=0.64)
        arp(name, bar, 0.30 if not hard else 0.34, duty=0.25, double=0.18 if hard else 0.0)
        for s in (2, 6, 10, 14):
            m.add("stab", tb + s * step, n_stab("power", name, 0.22), 0.36 if not hard else 0.42,
                  pan=0.26 if s in (2, 10) else -0.26)
            m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 96, 2)
        m.add("pad", tb, n_pad("chip", name, bar_s), 0.20)
        if hard:
            for s in (0, 8):
                m.add("stab", tb + s * step, n_stab("brass", name, 0.30), 0.26, pan=0.16 if s == 0 else -0.16)
    play(HOOK, 28, "chip", 0.52, layer=0.36)
    play(HOOK, 32, "chip", 0.54, layer=0.42, octave=True)
    play(HOOK, 32, "fm", 0.30, layer=0.0)
    bells(HOOK, 32, 0.20)

    # ============================================================ DNB (bars 36-43) JUNGLE FURY + IRON ENGINE
    for k in range(8):
        bar = 36 + k
        name = PROG[bar]
        c = CH[name]
        tb = bar * bar_s
        iron = k >= 4
        for s, g in ((0, 0.95), (10, 0.72)):
            kd("ckick", tb + s * step, g)
        if iron:
            kd("dkick", tb + 6 * step, 0.50)
        for s in (4, 12):
            pr("osn", tb + s * step, 0.84, note_=38, vel=114)
            pr("gsn", tb + s * step, 0.62 if iron else 0.40)
        for s in (7, 9, 14, 15):
            pr("ghost", tb + s * step, 0.24)
        for s in range(16):
            ht("phat", tb + s * step, 0.26 if s % 4 == 0 else (0.16 if s % 2 == 0 else 0.09),
               pan=0.26 if s % 2 == 0 else -0.26)
        for s in (2, 6, 10, 14):
            ht("ohat2" if iron else "ohat", tb + s * step, 0.20, pan=-0.2 if s % 4 == 2 else 0.2)
        pr("tbig", tb, 0.55)
        pr("tmid", tb + 6 * step, 0.40)
        if iron:
            for s in (0, 8):
                pr("anvlo", tb + s * step, 0.34, pan=-0.2)
            if k in (5, 7):
                fxp("lazer", tb + 14 * step, 0.24, pan=0.3)
        if k == 0 or k == 4:
            fxp("ccrash", tb, 0.52)
            fxp("impact", tb, 0.50)
        if k == 7:
            fxp("riser", tb + 8 * step, 0.36)
            fxp("sirenH", tb + 8 * step, 0.24)
        bassline("reese", name, bar, DNB_B, g=0.66, subg=0.58, sub_kind="subnote")
        if iron:
            rb = c["root"] + 12
            for s in (0, 2, 3, 4, 6, 7, 8, 10, 11, 12, 14, 15):
                m.add("bass", tb + s * step, note(cache, ("mp", rb), lambda q=rb: dos_fm.metal_power(q, step * 1.5)), 0.30)
            reg("bass", "metal_power")
            arp(name, bar, 0.20, duty=0.125)
            for s in (0, 8):
                m.add("stab", tb + s * step, n_stab("brass", name, 0.28), 0.26, pan=0.18 if s == 0 else -0.18)
        m.add("pad", tb, n_pad("saw", name, bar_s), 0.22 if iron else 0.18)
    play(DNB, 36, "chip", 0.46, duty=0.125)
    play(DNB, 40, "chip", 0.48, duty=0.125, layer=0.34)
    play(DNB, 40, "fm", 0.26)

    # ============================================================ TRACKER (bars 44-51) PULSE PHOBIA SKY
    for k in range(8):
        bar = 44 + k
        name = PROG[bar]
        c = CH[name]
        tb = bar * bar_s
        second = k >= 4
        for s in (0, 4, 8, 12):
            kd("okick", tb + s * step, 0.92)
        for s in (4, 12):
            pr("csn2", tb + s * step, 0.82, note_=38, vel=112)
            pr("gsn", tb + s * step, 0.42 if second else 0.30)
        for s in (7, 15):
            pr("ghost", tb + s * step, 0.22)
        for s in range(16):
            ht("hat2", tb + s * step, 0.34 if s % 4 == 0 else (0.24 if s % 2 == 0 else 0.13),
               pan=0.26 if s % 2 == 0 else -0.26)
        for s in (2, 6, 10, 14):
            ht("fohat", tb + s * step, 0.22, pan=-0.2 if s % 4 == 2 else 0.2)
        if k % 4 == 3:
            for i, (s, tom) in enumerate(((12, "otomH"), (13, "otomM"), (14, "otomL"), (15, "otomL"))):
                pr(tom, tb + s * step, 0.48 + 0.10 * i, pan=0.3 if i < 2 else -0.3, note_=41 + i, dur=0.2)
        if k == 0:
            fxp("ocrash", tb, 0.54)
            fxp("impact", tb, 0.45)
        if k == 4:
            fxp("oboom", tb, 0.70)
            fxp("ocrash", tb, 0.50)
        if k == 7:
            fxp("riser", tb + 8 * step, 0.36)
            fxp("sirenH", tb + 8 * step, 0.24)
        if not second:
            bassline("fmphob", name, bar, P1, g=0.72, subg=0.58)
        else:
            bassline("roll", name, bar, P2, g=0.72, subg=0.58, octv=0.22)
        arp(name, bar, 0.26 if not second else 0.30, duty=0.125, double=0.12 if second else 0.0)
        ep(name, bar, 0.20 if not second else 0.24)
        for s in (2, 6, 10, 14):
            m.add("stab", tb + s * step, n_stab("brass", name, 0.22), 0.32 if not second else 0.36,
                  pan=0.24 if s in (2, 10) else -0.24)
        m.add("pad", tb, n_pad("choirp", name, bar_s), 0.26 if not second else 0.30)
        m.add("pad", tb, n_pad("soft", name, bar_s), 0.16)
    play(TRK, 44, "fmlead", 0.50)
    play(TRK, 48, "fmlead", 0.52, layer=1.0)
    play(TRK, 48, "chip", 0.26, duty=0.25)

    # ============================================================ DUB (bars 52-55) BASS REACTOR half-time
    for k in range(4):
        bar = 52 + k
        name = PROG[bar]
        c = CH[name]
        tb = bar * bar_s
        kd("dkick", tb, 0.95)
        kd("ckick2", tb, 0.55)
        if k in (1, 3):
            kd("pkick", tb + 10 * step, 0.55)
        pr("gsn", tb + 8 * step, 0.85, note_=38, vel=116)
        pr("osn", tb + 8 * step, 0.70)
        pr("tbig", tb, 0.55)
        pr("tmid", tb + 8 * step, 0.45)
        for s in range(0, 16, 2):
            ht("phat", tb + s * step, 0.24 if s % 4 == 0 else 0.12, pan=0.24 if s % 4 == 0 else -0.24)
        for s in (3, 11, 14):
            pr("ghost", tb + s * step, 0.22)
        if k == 0:
            fxp("pcrash", tb, 0.50)
            fxp("impact", tb, 0.60)
            fxp("lazer", tb, 0.30)
        if k == 3:
            fxp("riser", tb, 0.36)
            fxp("sirenH", tb + 8 * step, 0.24)
        rb = c["root"] + 12
        for b, dur, rate, off, ph in (GROWL_A if k % 2 == 0 else GROWL_B):
            nn = rb + (3 if off == "third" else off)
            y = note(cache, ("wob", nn, round(dur * spb, 3), rate, ph),
                     lambda q=nn, dd=dur * spb, r=rate, p=ph: heroes.wobble_bass(q, dd, rate=r, phase=p))
            m.add("bass", tb + b * spb, y, 0.66)
            m.midi(bar * 4 + b, dur, nn - 12, 108, 1)
        reg("bass", "wobble")
        m.add("bass", tb, n_bass("subnote", c["root"], 3.6 * spb), 0.62)
        m.add("pad", tb, n_pad("saw", name, bar_s), 0.28)
        for s in (2, 6, 10, 14):
            m.add("stab", tb + s * step, n_stab("pluck", name, 0.25), 0.28, pan=0.2 if s in (2, 10) else -0.2)
    play(DUBH, 52, "fm", 0.48, layer=0.30)
    play(DUBH, 52, "chip", 0.28, duty=0.25)

    # ============================================================ SOUL (bars 56-63) AFTERGLOW + MIDNIGHT MODEM
    for k in range(8):
        bar = 56 + k
        name = PROG[bar]
        c = CH[name]
        tb = bar * bar_s
        late = k >= 4
        kd("skick", tb, 0.66)
        kd("skick", tb + 8 * step, 0.60)
        if late:
            kd("skick", tb + 11 * step, 0.36)
        pr("bsn", tb + 4 * step, 0.48, note_=38, vel=96)
        pr("bsn", tb + 12 * step, 0.50, note_=38, vel=98)
        for s in (2, 7, 10, 15):
            pr("rimS", tb + s * step, 0.26, pan=-0.25 if s in (2, 10) else 0.25, note_=37, vel=88, dur=0.1)
        for s in range(0, 16, 2):
            ht("shat", tb + s * step, 0.22 if s % 4 == 0 else 0.12, pan=0.2 if s % 4 == 0 else -0.2)
        for s in range(16):
            ht("shaker", tb + s * step, 0.11, pan=-0.3 if s % 4 < 2 else 0.3)
        for s in (2, 6, 10, 14):
            ht("tamb", tb + s * step, 0.15, pan=0.25 if s % 4 == 2 else -0.25)
        if late:
            for s in (6, 14):
                ht("sohat", tb + s * step, 0.17, pan=0.2)
        if k == 0 or k == 4:
            fxp("scrash", tb, 0.32)
        rb = c["root"] + 12
        nx = CH[PROG[bar + 1] if bar + 1 < BARS else name]["root"] + 12
        for b, off, dur in ((0.0, 0, 0.9), (1.5, 0, 0.45), (2.0, 7, 0.45), (2.5, 0, 0.9), (3.0, 12, 0.45), (3.5, "nxt", 0.45)):
            nn = nx if off == "nxt" else rb + off
            y = n_bass("soul", nn, dur * spb)
            m.add("bass", tb + b * spb, y, 0.62)
            m.midi(bar * 4 + b, dur, nn - 12, 100, 1)
        m.add("bass", tb, n_bass("sub", c["root"], 1.9 * spb), 0.38)
        m.add("bass", tb + 8 * step, n_bass("sub", c["root"], 1.5 * spb), 0.34)
        tn = c["arp"] + [c["arp"][0] + 12]
        for s in range(0, 16, 2):
            idx = ARP[s]
            m.add("stab", tb + s * step, n_lead("ep", tn[idx], step * 1.9), 0.21 if s % 4 == 0 else 0.16,
                  pan=0.2 if s % 4 == 0 else -0.2)
        m.add("pad", tb, n_pad("soft", name, bar_s), 0.26)
        if k >= 2:
            m.add("pad", tb, n_pad("ooh", name, bar_s), 0.18 if late else 0.22)
        if late:
            m.add("pad", tb, n_pad("choir", name, bar_s), 0.20)
    play(SOUL, 56, "ep", 0.44)
    play(SOUL, 60, "ep", 0.46)
    play(SOUL, 60, "organ", 0.24)

    # ============================================================ ROUGH 8 (bars 64-71) WTF + SCRATCH + BANGERS
    for k in range(8):
        bar = 64 + k
        name = PROG[bar]
        c = CH[name]
        tb = bar * bar_s
        second = k >= 4
        for s, g in ((0, 0.95), (2, 0.58), (8, 0.90), (10, 0.55)):
            kd("ckick2", tb + s * step, g)
        if second:
            for s, g in ((3, 0.45), (6, 0.50), (11, 0.46), (14, 0.52)):
                kd("ckick", tb + s * step, g)
        for s in (4, 12):
            pr("csn", tb + s * step, 0.80, note_=38, vel=110)
            pr("clap", tb + s * step, 0.36, pan=0.1)
        for s in (3, 6, 11, 14):
            pr("tick", tb + s * step, 0.34, pan=0.25 if s in (3, 11) else -0.25, note_=37, vel=84, dur=0.08)
        for s in range(16):
            ht("hat2", tb + s * step, 0.34 if s % 4 == 0 else (0.22 if s % 2 == 0 else 0.12),
               pan=0.26 if s % 2 == 0 else -0.26)
        for s in (2, 6, 10, 14):
            ht("ohat2", tb + s * step, 0.22, pan=-0.2 if s % 4 == 2 else 0.2)
        if k % 4 == 3:
            for i, (s, tom) in enumerate(((12, "ctomH"), (13, "ctomM"), (14, "ctomL"), (15, "ctomL"))):
                pr(tom, tb + s * step, 0.44 + 0.10 * i, pan=0.3 if i < 2 else -0.3, note_=41 + i, dur=0.2)
        if k == 0 or k == 4:
            fxp("ccrash", tb, 0.50)
            fxp("boing", tb, 0.42)
        if k in (3, 7):
            fxp("coin", tb + 14 * step, 0.28, pan=0.3)
        if k == 7:
            fxp("chirp", tb + 8 * step, 0.26, pan=-0.2)
            fxp("riser", tb + 8 * step, 0.36)
        if not second:
            bassline("screech", name, bar, SCREECH_B, g=0.68, subg=0.58)
        else:
            bassline("scratch", name, bar, P4, g=0.70, subg=0.56)
        arp(name, bar, 0.24 if not second else 0.28, duty=0.125, double=0.12 if second else 0.0)
        for s in (2, 6, 10, 14):
            m.add("stab", tb + s * step, n_stab("power", name, 0.20), 0.32, pan=0.25 if s in (2, 10) else -0.25)
        m.add("pad", tb, n_pad("chip", name, bar_s), 0.18)
    play(ROUGH, 64, "drunk", 0.48)
    play(ROUGH, 68, "scratch", 0.48, layer=0.30)
    play(ROUGH, 68, "chip", 0.24, duty=0.25)

    # ============================================================ HOOK 2 (bars 72-79)
    for k in range(8):
        bar = 72 + k
        name = PROG[bar]
        c = CH[name]
        tb = bar * bar_s
        hard = k >= 4
        for s in (0, 4, 8, 12):
            kd("ckick", tb + s * step, 0.96)
            if hard:
                kd("pkick", tb + s * step, 0.50)
        if k % 2 == 1:
            kd("ckick", tb + 14 * step, 0.64)
        for s in (4, 12):
            pr("csn", tb + s * step, 0.85, note_=38, vel=114)
            pr("pclap", tb + s * step, 0.55)
        for s in (7, 15):
            pr("ghost2", tb + s * step, 0.25)
        for s in range(16):
            ht("hat", tb + s * step, 0.36 if s % 4 == 0 else (0.25 if s % 2 == 0 else 0.14),
               pan=0.26 if s % 2 == 0 else -0.26)
            if hard:
                ht("shaker", tb + s * step, 0.12, pan=-0.28 if s % 4 < 2 else 0.28)
        for s in (2, 6, 10, 14):
            ht("ohat", tb + s * step, 0.26, pan=-0.22 if s % 4 == 2 else 0.22)
            pr("tamb", tb + s * step, 0.20, pan=0.2)
            pr("clap", tb + s * step, 0.22, pan=0.24 if s in (2, 10) else -0.24)
        if k % 4 == 3 or hard:
            for i, (s, tom) in enumerate(((12, "ctomH"), (13, "ctomM"), (14, "ctomL"), (15, "ctomL"))):
                pr(tom, tb + s * step, 0.46 + 0.10 * i, pan=0.3 if i < 2 else -0.3, note_=41 + i, dur=0.2)
        if k == 0 or k == 4:
            fxp("ccrash", tb, 0.58)
            fxp("impact", tb, 0.58)
        if not hard:
            bassline("drive", name, bar, P3, g=0.72, subg=0.64)
        else:
            bassline("bounce", name, bar, P4, g=0.72, subg=0.64, octv=0.22)
        arp(name, bar, 0.31 if not hard else 0.36, duty=0.25, double=0.20 if hard else 0.0)
        for s in (2, 6, 10, 14):
            m.add("stab", tb + s * step, n_stab("power", name, 0.22), 0.38 if not hard else 0.44,
                  pan=0.26 if s in (2, 10) else -0.26)
            m.midi(bar * 4 + s / 4, 0.2, c["pad"][0], 96, 2)
        m.add("pad", tb, n_pad("chip", name, bar_s), 0.18)
        m.add("pad", tb, n_pad("saw", name, bar_s), 0.20 if hard else 0.15)
        if hard:
            for s in (0, 8):
                m.add("stab", tb + s * step, n_stab("brass", name, 0.30), 0.26, pan=0.16 if s == 0 else -0.16)
                m.add("stab", tb + s * step, n_stab("techno", name, 0.26), 0.22, pan=-0.16 if s == 0 else 0.16)
    tb = 79 * bar_s
    for s in range(8, 16):
        pr("ghost", tb + s * step, 0.22 + 0.035 * (s - 8))
    fxp("riser", tb + 8 * step, 0.40)
    fxp("sirenH", tb + 8 * step, 0.28)
    play(HOOK, 72, "chip", 0.52, layer=0.40)
    play(HOOK, 72, "fm", 0.28, layer=0.34)
    bells(HOOK, 72, 0.20)
    play(HOOK, 76, "chip", 0.54, layer=0.46, octave=True, low=True)
    play(HOOK, 76, "fm", 0.34, layer=0.40)
    play(HOOK, 76, "pluck", 0.28)
    bells(HOOK, 76, 0.22)

    # ============================================================ DRUM BREAK (bars 80-83)
    # bar 80: chip kit
    name = PROG[80]
    tb = 80 * bar_s
    for s in (0, 4, 8, 12):
        kd("ckick", tb + s * step, 0.95)
    for s in (4, 12):
        pr("csn", tb + s * step, 0.84, note_=38, vel=114)
        pr("clap", tb + s * step, 0.45)
    for s in (7, 15):
        pr("ghost2", tb + s * step, 0.25)
    for s in range(16):
        ht("hat", tb + s * step, 0.36 if s % 4 == 0 else (0.24 if s % 2 == 0 else 0.13),
           pan=0.26 if s % 2 == 0 else -0.26)
    for s in (2, 6, 10, 14):
        ht("ohat", tb + s * step, 0.25)
    for i, (s, tom) in enumerate(((12, "ctomH"), (13, "ctomM"), (14, "ctomL"), (15, "ctomL"))):
        pr(tom, tb + s * step, 0.48 + 0.10 * i, pan=0.3 if i < 2 else -0.3, note_=41 + i, dur=0.2)
    m.add("pad", tb, n_pad("chip", name, bar_s), 0.18)
    arp(name, 80, 0.22, duty=0.25)
    # bar 81: OPL kit
    name = PROG[81]
    tb = 81 * bar_s
    for s in (0, 4, 8, 12):
        kd("okick", tb + s * step, 0.95)
    for s in (4, 12):
        pr("osn", tb + s * step, 0.84, note_=38, vel=114)
        pr("gsn", tb + s * step, 0.45)
    for s in range(16):
        ht("fhat", tb + s * step, 0.34 if s % 4 == 0 else (0.22 if s % 2 == 0 else 0.12),
           pan=0.26 if s % 2 == 0 else -0.26)
    for s in (2, 6, 10, 14):
        ht("fohat", tb + s * step, 0.24)
    for s, nm, g in ((0, "tbig", 0.60), (6, "tmid", 0.50), (10, "tmid", 0.50)):
        pr(nm, tb + s * step, g)
    for i, (s, tom) in enumerate(((12, "otomH"), (13, "otomM"), (14, "otomL"), (15, "otomL"))):
        pr(tom, tb + s * step, 0.48 + 0.10 * i, pan=0.3 if i < 2 else -0.3, note_=41 + i, dur=0.2)
    m.add("pad", tb, n_pad("soft", name, bar_s), 0.22)
    arp(name, 81, 0.20, duty=0.125)
    # bar 82: pop + soul percussion kit, techno + power bass
    name = PROG[82]
    tb = 82 * bar_s
    for s in (0, 4, 8, 12):
        kd("pkick", tb + s * step, 0.95)
    for s in (4, 12):
        pr("pclap", tb + s * step, 0.80)
    for s in (2, 6, 10, 14):
        ht("pohat", tb + s * step, 0.25, pan=-0.2 if s % 4 == 2 else 0.2)
        pr("cowbell", tb + s * step, 0.24, pan=0.2)
        pr("tambH", tb + s * step, 0.26, pan=-0.22)
    for s in range(16):
        ht("shakerH", tb + s * step, 0.14, pan=0.3 if s % 4 < 2 else -0.3)
    for s in (3, 11):
        pr("rimS", tb + s * step, 0.34, pan=0.2 if s == 3 else -0.2, note_=37, vel=92, dur=0.1)
    for s in (5, 13):
        pr("tick", tb + s * step, 0.30, pan=-0.2 if s == 5 else 0.2, note_=37, vel=88, dur=0.08)
    m.add("pad", tb, n_pad("saw", name, bar_s), 0.26)
    arp_t(name, 82, 0.24)
    rb = CH[name]["root"] + 12
    for s in (2, 6, 10, 14):
        m.add("bass", tb + s * step, n_bass("power", rb, step * 1.5), 0.70)
        m.add("bass", tb + s * step, n_bass("techno", rb, step * 1.4), 0.40)
    m.add("bass", tb, n_bass("sub", CH[name]["root"], 1.9 * spb), 0.50)
    m.add("bass", tb + 8 * step, n_bass("sub", CH[name]["root"], 1.5 * spb), 0.46)
    # bar 83: ALL drums fill
    name = PROG[83]
    tb = 83 * bar_s
    kd("dkick", tb, 0.92)
    kd("ckick", tb + 4 * step, 0.92)
    kd("pkick", tb + 8 * step, 0.92)
    kd("okick", tb + 12 * step, 0.92)
    pr("tbig", tb, 0.62)
    pr("tbig", tb + 8 * step, 0.58)
    pr("tmid", tb + 14 * step, 0.50)
    for s in range(16):
        pr("csn2" if s % 4 == 0 else "ghost", tb + s * step, 0.20 + 0.032 * s, pan=0.2 if s % 2 else -0.2)
    for s in (4, 8, 12):
        pr("osn", tb + s * step, 0.50, note_=38, vel=104)
    for i, s in enumerate((12, 13, 14, 15)):
        pr(("ctomH", "ctomM", "ctomL", "otomL")[i], tb + s * step, 0.52 + 0.08 * i,
           pan=0.3 if i < 2 else -0.3, note_=41 + i, dur=0.2)
    for s in range(16):
        ht("hat", tb + s * step, 0.24, pan=0.24 if s % 2 else -0.24)
        ht("shakerH", tb + s * step, 0.10)
    for s in (2, 6, 10, 14):
        ht("pohat", tb + s * step, 0.24)
        pr("tambH", tb + s * step, 0.24, pan=-0.2)
    pr("anvlo", tb, 0.42, pan=-0.25)
    pr("anvhi", tb + 12 * step, 0.34, pan=0.25)
    fxp("boing", tb + 12 * step, 0.36)
    fxp("coin", tb + 15 * step, 0.26, pan=0.3)
    fxp("riser", 82 * bar_s + 8 * step, 0.42)
    fxp("sirenH", tb + 8 * step, 0.30)
    m.add("pad", tb, n_pad("choir", name, bar_s), 0.30)
    m.add("pad", tb, n_pad("saw", name, bar_s), 0.24)
    for s in (0, 4, 8, 12):
        m.add("stab", tb + s * step, n_stab("power", name, 0.20), 0.34, pan=0.22 if s % 8 == 0 else -0.22)
    m.add("bass", tb, n_bass("sub", CH[name]["root"], 3.6 * spb), 0.50)

    # ============================================================ FINAL (bars 84-107) ALL IN
    def all_drums(tb, k, fill=False):
        for s in (0, 4, 8, 12):
            kd("ckick", tb + s * step, 0.95)
            kd("pkick", tb + s * step, 0.50)
            kd("okick", tb + s * step, 0.48)
        if k % 2 == 1:
            kd("ckick", tb + 14 * step, 0.62)
        for s in (4, 12):
            pr("csn", tb + s * step, 0.86, note_=38, vel=116)
            pr("osn", tb + s * step, 0.62)
            pr("pclap", tb + s * step, 0.52)
            pr("clap", tb + s * step, 0.42)
        for s in (7, 15):
            pr("ghost2", tb + s * step, 0.25)
        for s in range(16):
            ht("hat", tb + s * step, 0.36 if s % 4 == 0 else (0.25 if s % 2 == 0 else 0.14),
               pan=0.26 if s % 2 == 0 else -0.26)
            ht("phat", tb + s * step, 0.18 if s % 4 == 0 else 0.10, pan=-0.26 if s % 2 == 0 else 0.26)
            ht("shakerH", tb + s * step, 0.10, pan=0.3 if s % 4 < 2 else -0.3)
        for s in (2, 6, 10, 14):
            ht("ohat", tb + s * step, 0.25, pan=-0.22 if s % 4 == 2 else 0.22)
            ht("pohat", tb + s * step, 0.20, pan=0.22 if s % 4 == 2 else -0.22)
            pr("tamb", tb + s * step, 0.20, pan=0.2)
            pr("tambH", tb + s * step, 0.18, pan=-0.22)
            pr("clap", tb + s * step, 0.22, pan=0.24 if s in (2, 10) else -0.24)
        if k % 4 == 3 or fill:
            for i, (s, tom) in enumerate(((12, "ctomH"), (13, "ctomM"), (14, "ctomL"), (15, "ctomL"))):
                pr(tom, tb + s * step, 0.46 + 0.10 * i, pan=0.3 if i < 2 else -0.3, note_=41 + i, dur=0.2)
                pr(("otomH", "otomM", "otomL", "otomL")[i], tb + s * step, 0.32 + 0.06 * i,
                   pan=-0.3 if i < 2 else 0.3)
        if k % 2 == 0:
            pr("tbig", tb, 0.56)
            pr("tmid", tb + 8 * step, 0.42)
        if k % 4 == 0:
            fxp("ccrash", tb, 0.58)
            fxp("ocrash", tb, 0.44)
        if k % 8 == 0:
            fxp("impact", tb, 0.60)

    for k in range(24):
        bar = 84 + k
        name = PROG[bar]
        c = CH[name]
        tb = bar * bar_s
        all_drums(tb, k, fill=k == 23)
        if k in (0, 8, 16):
            fxp("sirenU", tb, 0.24)
        if k == 20:
            fxp("lazer", tb + 14 * step, 0.26, pan=0.3)
        if k == 23:
            fxp("chirp", tb + 8 * step, 0.24, pan=-0.2)
            fxp("boing", tb + 14 * step, 0.30)
            fxp("riser", tb, 0.42)
            fxp("sirenH", tb + 8 * step, 0.28)
            for s in range(16):
                pr("ghost", tb + s * step, 0.22 + 0.030 * s)
        if k == 8:
            fxp("impact", tb, 0.50)
            pr("anvlo", tb, 0.36, pan=-0.2)
        if k == 16:
            pr("anvhi", tb, 0.34, pan=0.25)
        # bass rotation: every 4 bars a new bass team
        if k < 4:
            bassline("drive", name, bar, P4, g=0.72, subg=0.62)
            bassline("bounce", name, bar, P4, g=0.20, shift=12)
        elif k < 8:
            bassline("bounce", name, bar, P3, g=0.72, subg=0.62)
            bassline("march", name, bar, P3, g=0.20, shift=12)
        elif k < 12:
            bassline("march", name, bar, P4, g=0.72, subg=0.62)
            bassline("comet", name, bar, P4, g=0.20, shift=12)
        elif k < 16:
            bassline("comet", name, bar, P3, g=0.72, subg=0.62)
            bassline("slap", name, bar, P3, g=0.24, shift=12)
        elif k < 20:
            bassline("arcade", name, bar, P4, g=0.70, subg=0.62)
            bassline("roll", name, bar, P4, g=0.22, shift=12)
        elif k < 22:
            bassline("screech", name, bar, P4, g=0.62, subg=0.60)
            bassline("scratch", name, bar, P4, g=0.22, shift=12)
            bassline("techno", name, bar, P2, g=0.26)
        elif k == 22:
            bassline("reese", name, bar, P4, g=0.66, subg=0.58, sub_kind="subnote")
            bassline("pump", name, bar, P4, g=0.28, shift=12)
            bassline("power", name, bar, P4, g=0.22)
            m.add("bass", tb + 14 * step, n_bass("menace", c["root"] + 12 + 1, step * 1.5), 0.42)
        else:
            bassline("fmphob", name, bar, P4, g=0.62, subg=0.58)
            bassline("fmchip", name, bar, P4, g=0.24, shift=12)
            bassline("drunk", name, bar, P4, g=0.22)
        arp(name, bar, 0.30 if k < 16 else 0.34, duty=0.25, double=0.22)
        if k >= 8:
            ep(name, bar, 0.20)
        for s in (2, 6, 10, 14):
            m.add("stab", tb + s * step, n_stab("power", name, 0.22), 0.40, pan=0.26 if s in (2, 10) else -0.26)
            m.add("stab", tb + s * step, n_stab("brass", name, 0.22), 0.22, pan=-0.26 if s in (2, 10) else 0.26)
        for s in (0, 8):
            m.add("stab", tb + s * step, n_stab("techno", name, 0.26), 0.22, pan=0.16 if s == 0 else -0.16)
        m.add("pad", tb, n_pad("chip", name, bar_s), 0.16)
        m.add("pad", tb, n_pad("saw", name, bar_s), 0.18)
        if k >= 8:
            m.add("pad", tb, n_pad("choirp", name, bar_s), 0.18)
            m.add("pad", tb, n_pad("choir", name, bar_s), 0.16)
        if k >= 16:
            arp_t(name, bar, 0.22)
            for s in (2, 6, 10, 14):
                m.add("stab", tb + s * step, n_stab("pluck", name, 0.20), 0.24, pan=0.2 if s in (2, 10) else -0.2)
            for s in (0, 2, 4, 6, 8, 10, 12, 14):
                pr("tick", tb + s * step, 0.20, pan=0.25 if s % 4 == 0 else -0.25, note_=37, vel=84, dur=0.08)
            for s in (2, 10):
                pr("cowbell", tb + s * step, 0.20, pan=0.22)
            for s in (3, 11):
                pr("rimH", tb + s * step, 0.24, pan=-0.22 if s == 3 else 0.22, note_=37, vel=90, dur=0.1)
    # final leads: 84-91 HOOK, 92-99 A theme, 100-107 HOOK with all leads
    play(HOOK, 84, "chip", 0.55, layer=0.42)
    play(HOOK, 84, "fm", 0.32, layer=0.30)
    play(HOOK, 84, "pluck", 0.26)
    bells(HOOK, 84, 0.20)
    play(HOOK, 88, "chip", 0.56, layer=0.46, octave=True)
    play(HOOK, 88, "fm", 0.34, layer=0.38, octave=True)
    play(HOOK, 88, "pluck", 0.28, octave=True)
    play(HOOK, 88, "organ", 0.24)
    bells(HOOK, 88, 0.22)
    play(A_THEME, 92, "chip", 0.56, layer=0.42)
    play(A_THEME, 92, "fm", 0.32, layer=0.30)
    play(A_THEME, 92, "techno", 0.30)
    play(A_THEME, 92, "pluck", 0.28)
    bells(A_THEME, 92, 0.20)
    play(A_THEME, 96, "chip", 0.56, layer=0.46, octave=True)
    play(A_THEME, 96, "fm", 0.34, layer=0.38, octave=True)
    play(A_THEME, 96, "techno", 0.28, octave=True)
    play(A_THEME, 96, "organ", 0.24)
    bells(A_THEME, 96, 0.22)
    play(HOOK, 100, "chip", 0.56, layer=0.46, octave=True, low=True)
    play(HOOK, 100, "fm", 0.34, layer=0.40, octave=True)
    play(HOOK, 100, "organ", 0.26)
    play(HOOK, 100, "pluck", 0.26, octave=True)
    play(HOOK, 100, "scratch", 0.26, layer=0.30)
    bells(HOOK, 100, 0.24)
    play(HOOK, 104, "chip", 0.56, layer=0.46, octave=True, low=True)
    play(HOOK, 104, "fm", 0.34, layer=0.40, octave=True)
    play(HOOK, 104, "organ", 0.26)
    play(HOOK, 104, "drunk", 0.28)
    play(HOOK, 104, "epf", 0.24)
    play(HOOK, 104, "fmlead", 0.26, layer=1.0)
    bells(HOOK, 104, 0.24)

    # ============================================================ OUTRO (bars 108-111)
    tb = 108 * bar_s
    name = "D"
    c = CH[name]
    kd("ckick", tb, 1.0, vel=122)
    kd("pkick", tb, 0.75, vel=118)
    kd("okick", tb, 0.68)
    kd("dkick", tb, 0.60)
    pr("csn", tb, 0.95, note_=38, vel=120)
    pr("osn", tb, 0.85)
    pr("pclap", tb, 0.75)
    pr("gsn", tb, 0.80)
    pr("clap", tb, 0.60)
    pr("tbig", tb, 0.75)
    pr("tmid", tb + 2 * step, 0.55)
    pr("anvlo", tb, 0.50, pan=-0.25)
    pr("anvhi", tb + 4 * step, 0.38, pan=0.25)
    fxp("ccrash", tb, 0.75)
    fxp("pcrash", tb, 0.70)
    fxp("ocrash", tb, 0.50)
    fxp("impact", tb, 0.95)
    fxp("boom", tb, 0.90)
    fxp("oboom", tb, 0.70)
    m.add("bass", tb, n_bass("drive", c["root"] + 12, 3.0 * spb), 0.72)
    m.add("bass", tb, n_bass("sub", c["root"], 4.2 * spb), 0.62)
    m.add("bass", tb, n_bass("subnote", c["root"], 4.0 * spb), 0.50)
    m.add("stab", tb, n_stab("power", name, 0.9), 0.50)
    m.add("stab", tb, n_stab("brass", name, 0.9), 0.42)
    m.add("stab", tb, n_stab("techno", name, 0.9), 0.26)
    m.add("lead", tb, n_lead("chip", 86, 3.0 * spb, 0.25, 0.5), 0.52)
    m.add("lead", tb, n_lead("fm", 86, 3.0 * spb, 0.25, 0.5), 0.40)
    m.add("lead", tb, n_lead("organ", 74, 3.0 * spb), 0.34)
    m.add("bells", tb, n_bell(86, 1.4), 0.30)
    m.add("bells", tb + 2 * step, n_bell(81, 1.2), 0.24, pan=-0.2)
    m.add("pad", tb, n_pad("saw", name, 2.2 * spb), 0.30)
    m.add("pad", tb, n_pad("choir", name, 2.2 * spb), 0.30)
    m.add("pad", tb, n_pad("soft", name, 2.2 * spb), 0.26)
    for s in (0, 4, 8, 12):
        m.midi(108 * 4 + s / 4, 0.5, 36, 120, 10)
    # bar 109: quiet step on A
    tb = 109 * bar_s
    name = "A"
    kd("skick", tb, 0.62)
    m.add("pad", tb, n_pad("soft", name, bar_s), 0.30)
    m.add("bass", tb, n_bass("sub", CH[name]["root"], 2.6 * spb), 0.44)
    for b, d, nn in ((0, 1.0, 85), (1, 1.0, 81), (2, 1.0, 85), (3, 1.0, 88)):
        m.add("lead", tb + b * spb, n_lead("ep", nn, d * spb), 0.42)
    # bar 110: soft D chord + bell
    tb = 110 * bar_s
    name = "D"
    m.add("pad", tb, n_pad("soft", name, bar_s), 0.30)
    m.add("pad", tb, n_pad("ooh", name, bar_s), 0.24)
    m.add("bass", tb, n_bass("sub", CH[name]["root"], 2.6 * spb), 0.42)
    for s, idx in ((0, 0), (4, 1), (8, 2), (12, 3)):
        nn = CH[name]["arp"][idx]
        m.add("lead", tb + s * step, n_lead("ep", nn, step * 3.0), 0.42, pan=-0.15 if idx % 2 else 0.15)
    m.add("bells", tb, n_bell(86, 1.6), 0.26)
    m.add("bells", tb + 8 * step, n_bell(90, 1.6), 0.22, pan=0.2)
    # bar 111: last soft hit
    tb = 111 * bar_s
    name = "D"
    kd("skick", tb, 0.66)
    pr("bsn", tb + 8 * step, 0.40)
    fxp("scrash", tb, 0.30)
    m.add("pad", tb, n_pad("soft", name, 2.0 * spb), 0.34)
    m.add("pad", tb, n_pad("choir", name, 2.0 * spb), 0.28)
    m.add("bass", tb, n_bass("sub", CH[name]["root"], 3.2 * spb), 0.46)
    m.add("bass", tb, n_bass("soul", CH[name]["root"] + 12, 2.6 * spb), 0.44)
    for nn in (62, 66, 69, 74):
        m.add("lead", tb, n_lead("ep", nn, 2.4 * spb), 0.36)
    m.add("lead", tb, n_lead("organ", 74, 2.4 * spb), 0.32)
    m.add("lead", tb, n_lead("organ", 78, 2.4 * spb), 0.26)
    m.add("bells", tb, n_bell(86, 1.8), 0.28)
    m.add("bells", tb + 8 * step, n_bell(90, 1.8), 0.22, pan=-0.2)

    m.roster = {k: sorted(v) for k, v in R.items()}
    return m


# ================================================================ specs

_GAINS = dict(kick=1.00, snare=2.0, hats=4.0, bass=1.24, arp=2.0, stab=1.8, pad=1.15, lead=1.0, bells=1.35, fx=1.4)
_DUCK = dict(bass=0.22, arp=0.12, pad=0.12, stab=0.12, lead=0.05)
_SEND = dict(snare=0.10, arp=0.10, stab=0.12, pad=0.20, lead=0.16, fx=0.14, bells=0.20)

SPECS = {
    "allin": dict(stem="CTRL-V_ALL_IN", title="ALL IN", fn=build_allstars,
                  gains=dict(_GAINS), duck=dict(_DUCK), send=dict(_SEND),
                  rms_db=-13.0, fade_out_s=2.4, tp_db=-0.85),
}


def build_all(out_dir="songs", only=None, verbose=True):
    results = []
    for name, spec in SPECS.items():
        if only and name != only:
            continue
        m = spec["fn"](spec)
        mix, stems, stats = finish(m, spec["gains"], spec["duck"], spec["send"],
                                   rms_db=spec.get("rms_db", -13.0), ceiling_db=spec.get("ceiling_db", -1.5),
                                   tp_db=spec.get("tp_db", -0.85), fade_out_s=spec["fade_out_s"],
                                   ir_kw=spec.get("ir_kw"), verbose=verbose, label=spec["title"])
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        wav = out_dir / f"{spec['stem']}.wav"
        sf.write(str(wav), mix.astype(np.float32), SR, subtype="PCM_24")
        mid = out_dir / f"{spec['stem']}.mid"
        write_midi(mid, m.ev, bpm=m.bpm)
        results.append(dict(name=name, wav=wav, mid=mid, midi=mid, stats=stats, title=spec["title"],
                            bpm=int(m.bpm), bars=m.bars, notes=len(m.ev), duration_s=len(mix) / SR,
                            roster=getattr(m, "roster", {})))
        _ = stems
    return results






