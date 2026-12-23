"""CTRL-V Phobia II reworks: old-school game synth versions of the two vocal songs.

Inspiration: the dark old-school game synth of the "Phobia II" (Alien Phobia II,
Wah-Software 1998) menu theme - tense minor key, growling FM bass ostinato,
16th-note tracker arps, dark pads and an eerie wordless choir, an FM+pulse
lead theme, hard OPL drums with a big gated snare, toms and a final boom.

Two reworks (the old versions stay as they are):
  * SEPPO THE GREAT - PHOBIA II version      (G minor, 124 BPM, 48 bars, 1:32.9)
  * HISTORY OF THE BEAT - PHOBIA II version  (E minor, 140 BPM, 50 bars, 1:25.7)

The same words sit on the same bar/beat slots as in the original remix tracks
(studio/remix_song.py). The voice gets a retro game sample colour (light ring
modulation, 22 kHz sample-hold, 9-bit crunch, band limit) and the music is new.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf
from pedalboard import (Compressor, HighpassFilter, LowpassFilter, PeakFilter,
                        Pedalboard)
from scipy.signal import resample_poly

from . import chip, dos_fm, dsp, pop, vocal
from .chip_song import Bus, _fade_in, _fade_out, _sample
from .dsp import SR
from .midi_export import write_midi
from .remix_song import (HISTORY as REMIX_HISTORY, LINES_HISTORY, LINES_SEPPO,
                         PAT2, PAT3, SEPPO as REMIX_SEPPO)

# ---------------------------------------------------------------- new voices


def fm_bass(midi, dur, sr=SR):
    """Growling FM game bass: 3-block FM body plus a clean sub sine."""
    f = float(dsp.midi_to_hz(midi))
    n = int((dur + 0.02) * sr)
    t = np.arange(n) / sr
    idx = 2.4 * np.exp(-t / 0.05) + 0.55
    body = np.sin(2.0 * np.pi * f * t
                  + idx * np.sin(2.0 * np.pi * f * t + 0.6 * np.sin(2.0 * np.pi * 2.0 * f * t)))
    raw = 0.72 * body + 0.60 * np.sin(2.0 * np.pi * f * t)
    env = dsp.pluck_env(n, attack=0.002, decay=max(dur * 0.9, 0.05), sr=sr)
    x = np.tanh(2.0 * raw * env) / np.tanh(2.0)
    x = dsp.hp(dsp.lp(x, 1150.0, 2, sr), 30.0, 2, sr)
    return dsp.normalize(dsp.fade_edges(x, 3.0, sr), 0.9)


def fm_lead(midi, dur, layer=False, sr=SR):
    """Dark retro-game lead: FM plus pulse, delayed vibrato, short release."""
    f = float(dsp.midi_to_hz(midi))
    rel = 0.10
    n = int((dur + rel) * sr)
    t = np.arange(n) / sr
    vib = np.clip((t - 0.12) / 0.10, 0.0, 1.0)
    ph = 2.0 * np.pi * np.cumsum(f * (1.0 + 0.006 * vib * np.sin(2.0 * np.pi * 5.6 * t))) / sr
    idx = 1.25 + 1.35 * np.exp(-t / 0.09)
    body = np.sin(ph + idx * np.sin(ph))
    pul = chip.pulse_vibrato(f, n, duty=0.25, sr=sr)
    x = 0.62 * body + 0.42 * pul
    if layer:
        x = x + 0.40 * chip.pulse_vibrato(f * 2.0, n, duty=0.5, sr=sr)
    env = dsp.adsr(n, a=0.006, d=0.12, s=0.76, r=rel, sr=sr)
    x = np.tanh(1.5 * x * env) / np.tanh(1.5)
    x = dsp.lp(x, 4800.0, 2, sr)
    return dsp.normalize(dsp.fade_edges(x, 4.0, sr), 0.9)


def dark_choir(notes, dur, sr=SR):
    """Eerie wordless 'Phobia' choir: formant-band saws with a slow swell."""
    rel = 0.40
    n = int((dur + rel) * sr)
    t = np.arange(n) / sr
    out = np.zeros(n)
    for i, m in enumerate(notes):
        f = float(dsp.midi_to_hz(m))
        for c in (-9.0, 0.0, 8.0):
            out += dsp.osc("saw", f, n, phase=((m * 7 + i * 13) % 100) / 100.0,
                           detune_cents=c, sr=sr)
    out /= (len(notes) * 3)
    y = 0.55 * dsp.bp(out, 380.0, 900.0, 2, sr) + 0.45 * dsp.bp(out, 900.0, 2400.0, 2, sr) \
        + 0.22 * dsp.lp(out, 500.0, 2, sr)
    env = dsp.adsr(n, a=0.10, d=0.28, s=0.78, r=rel, sr=sr)
    trem = 0.86 + 0.14 * np.sin(2.0 * np.pi * 4.4 * t)
    x = dsp.lp(y * env * trem, 3200.0, 2, sr)
    return dsp.normalize(dsp.fade_edges(x, 8.0, sr), 0.9)


def gated_snare(seed=19, gate=0.20, sr=SR):
    """OPL snare with a retro gated reverb tail (big old drum sound)."""
    body = dos_fm.opl_snare(0.20, seed=seed)
    n = int(gate * sr)
    nz = dsp.bp(dsp.noise(n, seed + 11), 500.0, 6000.0, 2, sr)
    env = np.ones(n)
    k = int(0.004 * sr)
    env[:k] = np.linspace(0.0, 1.0, k)
    g = int(0.025 * sr)
    env[-g:] *= np.linspace(1.0, 0.0, g)
    tail = dsp.normalize(dsp.fade_edges(nz * env, 4.0, sr), 0.9) * 0.44
    off = int(0.012 * sr)
    out = np.zeros(max(len(body), off + n) + 8)
    out[:len(body)] += body
    out[off:off + n] += tail
    return dsp.normalize(out, 1.0)


# ---------------------------------------------------------------- retro voice

_RETRO_VOICE_BOARD = Pedalboard([
    HighpassFilter(cutoff_frequency_hz=180.0),
    PeakFilter(cutoff_frequency_hz=750.0, gain_db=2.5, q=1.0),
    PeakFilter(cutoff_frequency_hz=2600.0, gain_db=2.0, q=1.0),
    LowpassFilter(cutoff_frequency_hz=6200.0),
    Compressor(threshold_db=-18.0, ratio=2.6, attack_ms=6.0, release_ms=100.0),
])


def retro_voice(y, ring_hz=82.4):
    """Old-game sample colour: 22 kHz sample-hold, 9-bit crunch, light ring mod."""
    n = len(y)
    t = np.arange(n) / SR
    hold = np.repeat(y[::2], 2)[:n]
    if len(hold) < n:
        hold = np.concatenate([hold, np.zeros(n - len(hold))])
    q = np.round(hold * 256.0) / 256.0
    ring = q * np.sin(2.0 * np.pi * ring_hz * t)
    x = 0.88 * q + 0.12 * ring
    out = np.asarray(_RETRO_VOICE_BOARD(x.astype(np.float32), SR), dtype=np.float64)
    if out.ndim == 2:
        out = out.mean(axis=1)
    return dsp.fade_edges(dsp.normalize(out, 0.9), 6.0)


# ---------------------------------------------------------------- music data

SEPPO_CHORDS = {
    "Gm":     dict(root=43, arp=[55, 58, 62, 67], pad=[43, 50, 55, 58]),   # G  Bb D  G  | G2 D3 G3 Bb3
    "Ebmaj7": dict(root=39, arp=[55, 58, 62, 63], pad=[39, 51, 58, 62]),   # G  Bb D  Eb | Eb2 Eb3 Bb3 D4
    "Cm":     dict(root=36, arp=[55, 58, 60, 63], pad=[48, 51, 55, 58]),   # G  Bb C  Eb | C3 Eb3 G3 Bb3
    "D7":     dict(root=38, arp=[54, 57, 60, 62], pad=[50, 54, 57, 60]),   # F# A  C  D  | D3 F#3 A3 C4
}
HISTORY_CHORDS = {
    "Em":     dict(root=40, arp=[59, 64, 67, 71], pad=[40, 52, 59, 67]),   # B  E  G  B  | E2 E3 B3 G4
    "Cmaj7":  dict(root=36, arp=[55, 59, 60, 64], pad=[48, 52, 55, 59]),   # G  B  C  E  | C3 E3 G3 B3
    "Am":     dict(root=33, arp=[57, 60, 64, 69], pad=[45, 52, 57, 60]),   # A  C  E  A  | A2 E3 A3 C4
    "B7":     dict(root=35, arp=[57, 63, 66, 69], pad=[47, 51, 54, 57]),   # A  D# F# A  | B2 D#3 F#3 A3
}

ARP_IDX = [0, 1, 2, 3, 4, 3, 2, 1, 0, 1, 2, 3, 4, 3, 2, 1]
BASS_STEPS = [0, 0, 12, 0, 0, 7, 0, 12, 0, 0, 12, 0, 7, 0, 10, 12]

# New original lead themes (beat in phrase, beats, midi note)
SEPPO_P1 = [(0, 1, 74), (1, .5, 75), (1.5, .5, 74), (2, 1.5, 70), (3.5, .5, 69),
            (4, 1, 72), (5, .5, 74), (5.5, .5, 72), (6, 1.5, 67), (7.5, .5, 69),
            (8, 1, 72), (9, .5, 75), (9.5, .5, 74), (10, 1, 72), (11, 1, 67),
            (12, 1, 78), (13, .5, 75), (13.5, .5, 74), (14, 1, 69), (15, 1, 72)]
SEPPO_P2 = [(0, .5, 74), (.5, .5, 74), (1, 1, 75), (2, 1, 74), (3, 1, 70),
            (4, 1, 69), (5, 1, 70), (6, 1, 72), (7, 1, 74),
            (8, 1, 75), (9, .5, 74), (9.5, .5, 72), (10, 1, 70), (11, 1, 67),
            (12, 1, 69), (13, 1, 72), (14, 1.5, 78), (15.5, .5, 74)]
SEPPO_TAG = [(0, 1, 74), (1, .5, 75), (1.5, .5, 74), (2, 1.5, 70), (3.5, .5, 69),
             (4, 1, 72), (5, .5, 74), (5.5, .5, 72), (6, 1.5, 67), (7.5, .5, 69)]

HISTORY_P1 = [(0, 1, 71), (1, .5, 72), (1.5, .5, 71), (2, 1.5, 67), (3.5, .5, 66),
              (4, 1, 64), (5, .5, 67), (5.5, .5, 69), (6, 1.5, 71), (7.5, .5, 67),
              (8, 1, 69), (9, .5, 72), (9.5, .5, 71), (10, 1, 69), (11, 1, 64),
              (12, 1, 75), (13, .5, 72), (13.5, .5, 71), (14, 1, 66), (15, 1, 69)]
HISTORY_P2 = [(0, .5, 71), (.5, .5, 71), (1, 1, 72), (2, 1, 71), (3, 1, 67),
              (4, 1, 66), (5, 1, 67), (6, 1, 69), (7, 1, 71),
              (8, 1, 72), (9, .5, 71), (9.5, .5, 69), (10, 1, 67), (11, 1, 64),
              (12, 1, 66), (13, 1, 69), (14, 1.5, 75), (15.5, .5, 71)]
HISTORY_TAG = [(0, 1, 71), (1, .5, 72), (1.5, .5, 71), (2, 1.5, 67), (3.5, .5, 66),
               (4, 1, 64), (5, .5, 67), (5.5, .5, 69), (6, 1.5, 71), (7.5, .5, 67),
               (8, 1, 69), (9, .5, 72), (9.5, .5, 71), (10, 1, 69), (11, 1, 64)]

# Per-section gains: kick / snare / hats / bass / arp / pad / choir are linear
KIND_LV = {
    "verse":  dict(kick=[0, 8], snare=[12], snare_g=0.80, hat=0.55, ohat=0.18,
                   bass=0.84, arp=0.48, pad=0.62, choir=0.24),
    "pre":    dict(kick=[0, 4, 8, 12], snare=[4, 12], snare_g=0.90, hat=0.62, ohat=0.22,
                   bass=0.92, arp=0.64, pad=0.70, choir=0.40),
    "chorus": dict(kick=[0, 3, 8, 11], snare=[4, 12], snare_g=1.00, hat=0.72, ohat=0.30,
                   bass=1.00, arp=0.74, pad=0.86, choir=0.62),
    "break":  dict(kick=[0, 3, 8, 11], snare=[4, 12], snare_g=0.95, hat=0.68, ohat=0.28,
                   bass=1.00, arp=0.70, pad=0.66, choir=0.42),
    "outro":  dict(kick=[0, 3, 8, 11], snare=[4, 12], snare_g=0.95, hat=0.70, ohat=0.28,
                   bass=0.96, arp=0.68, pad=0.80, choir=0.56),
}

# Mix gains (linear, on the per-hit normalised buffers)
GAINS = dict(kick=0.82, snare=1.50, hat=0.60, ohat=0.40, tom=0.75, crash=0.55,
             bass=0.60, arp=0.88, pad=0.42, choir=0.95, lead=0.62, bells=0.42,
             fx=0.46, boom=0.95, vocal=0.80, chop=1.45, brass=0.50)


def _prog(patterns):
    out = []
    for names in patterns:
        out += names
    return out


REWORK_SEPPO = dict(
    stem="CTRL-V_SEPPO_THE_GREAT_PHOBIA2",
    title="SEPPO THE GREAT - PHOBIA II version",
    subtitle="Old-school game synth rework of SEPPO THE GREAT. Same words, new music.",
    bpm=124,
    ring_hz=98.0,                      # G2
    voice_pitch=1.05,
    sections=[("intro", 4), ("verse1", 8), ("pre", 4), ("chorus1", 8),
              ("post", 4), ("verse2", 8), ("chorus2", 8), ("outro", 4)],
    kinds={"intro": "intro", "verse1": "verse", "pre": "pre", "chorus1": "chorus",
           "post": "break", "verse2": "verse", "chorus2": "chorus", "outro": "outro"},
    chords=SEPPO_CHORDS,
    chord_list=_prog([
        ["Gm", "Gm", "Gm", "D7"],
        ["Gm", "Gm", "Ebmaj7", "D7"] * 2,
        ["Cm", "Cm", "D7", "D7"],
        ["Gm", "Ebmaj7", "Cm", "D7"] * 2,
        ["Gm", "Gm", "Ebmaj7", "D7"],
        ["Gm", "Gm", "Ebmaj7", "D7"] * 2,
        ["Gm", "Ebmaj7", "Cm", "D7"] * 2,
        ["Gm", "Ebmaj7", "Gm", "Gm"],
    ]),
    bang_bar=46,
    bang_lead=[(74, 2.6, True)],
    fade_bars=1.0,
    leads=[(16, "P1", False), (20, "P1", False), (24, "P2", False),
           (36, "P1", False), (40, "P1", True), (44, "TAG", False)],
    phrases={"P1": SEPPO_P1, "P2": SEPPO_P2, "TAG": SEPPO_TAG},
    bells=[(0, 0, 74), (0, 1, 75), (0, 2, 74), (0, 3, 70), (1, 0, 69), (1, 2, 74),
           (2, 0, 74), (2, 1, 75), (2, 2, 74), (2, 3, 70), (3, 0, 78), (3, 1.5, 74), (3, 3, 72),
           (16, 0, 79), (24, 0, 79), (36, 0, 79), (46, 0, 79), (46, .5, 74)],
    lines=LINES_SEPPO,
    placements=REMIX_SEPPO["placements"],
    chop=REMIX_SEPPO["chop"],
    rms_db=-12.5,
    ceiling_db=-2.2,
    tp_db=-0.7,
)

REWORK_HISTORY = dict(
    stem="CTRL-V_HISTORY_OF_THE_BEAT_PHOBIA2",
    title="HISTORY OF THE BEAT - PHOBIA II version",
    subtitle="Old-school game synth rework of HISTORY OF THE BEAT. Same words, new music.",
    bpm=140,
    ring_hz=82.4,                      # E2
    voice_pitch=1.05,
    sections=[("intro", 4), ("verse1", 8), ("pre1", 4), ("hook1", 8),
              ("riff", 4), ("verse2", 8), ("hook2", 8), ("outro", 6)],
    kinds={"intro": "intro", "verse1": "verse", "pre1": "pre", "hook1": "chorus",
           "riff": "break", "verse2": "verse", "hook2": "chorus", "outro": "outro"},
    chords=HISTORY_CHORDS,
    chord_list=_prog([
        ["Em", "Em", "Em", "B7"],
        ["Em", "Em", "Cmaj7", "B7"] * 2,
        ["Am", "Am", "B7", "B7"],
        ["Em", "Cmaj7", "Am", "B7"] * 2,
        ["Em", "Em", "Cmaj7", "B7"],
        ["Em", "Em", "Cmaj7", "B7"] * 2,
        ["Em", "Cmaj7", "Am", "B7"] * 2,
        ["Em", "Cmaj7", "Am", "Em", "Em", "Em"],
    ]),
    bang_bar=47,
    bang_lead=[(76, 2.6, True), (71, 2.6, False)],
    fade_bars=1.0,
    leads=[(16, "P1", False), (20, "P1", False), (24, "P2", False),
           (36, "P1", False), (40, "P1", True), (44, "TAG", False)],
    phrases={"P1": HISTORY_P1, "P2": HISTORY_P2, "TAG": HISTORY_TAG},
    bells=[(0, 0, 71), (0, 1, 72), (0, 2, 71), (0, 3, 67), (1, 0, 66), (1, 2, 71),
           (2, 0, 71), (2, 1, 72), (2, 2, 71), (2, 3, 67), (3, 0, 75), (3, 1.5, 71), (3, 3, 69),
           (16, 0, 76), (24, 0, 76), (36, 0, 76), (47, 0, 76), (47, .5, 71)],
    lines=LINES_HISTORY,
    placements=REMIX_HISTORY["placements"],
    chop=REMIX_HISTORY["chop"],
    rms_db=-12.5,
    ceiling_db=-2.2,
    tp_db=-0.7,
)

SPECS = [REWORK_SEPPO, REWORK_HISTORY]


# ---------------------------------------------------------------- helpers

def _section_map(spec):
    at = {}
    b = 0
    for name, length in spec["sections"]:
        for i in range(length):
            at[b + i] = (name, i, length)
        b += length
    if b != spec["bars"]:
        raise ValueError(f"{spec['stem']}: sections give {b} bars, expected {spec['bars']}")
    return at


def _rms_db(x):
    return 20.0 * np.log10(max(float(np.sqrt(np.mean(x ** 2))), 1e-12))


def _true_peak_trim(x, target_db=-1.0):
    tp = float(np.max(np.abs(x)))
    tp = max(tp, float(np.max(np.abs(resample_poly(x, 4, 1, axis=0)))))
    lim = dsp.db(target_db)
    if tp > lim:
        x = x * (lim / tp)
        tp = lim
    return x, tp


def _vocal_track(spec, n, spb, verbose=True):
    """Same lines and slots as the remix, with the retro game voice colour."""
    bus = np.zeros((n, 2), dtype=np.float64)
    events = []
    lines = spec["lines"]
    for bar, beat, slot, pid, gain in spec["placements"]:
        t = (bar * 4.0 + beat) * spb
        target = slot * spb - 0.06
        y, info = vocal.render_text("en", lines[pid], target, pid,
                                    pitch=spec["voice_pitch"], human=True)
        y = retro_voice(y, spec["ring_hz"])
        i = _sample(t)
        j = min(n, i + len(y))
        if j > i:
            bus[i:j] += dsp.to_stereo(y) * gain
        events.append({"bar": bar, "beat": beat, "t": t, "slot": slot, "phrase": pid,
                       "text": lines[pid], "gain": gain, **info})
        if verbose:
            print(f"  vocal {pid:6s} bar {bar:2d} beat {beat:3.1f} slot {slot:4.2f}: "
                  f"{info['orig_s']:.2f}s -> {info['target_s']:.2f}s | {lines[pid]}")
    return bus, events


def _chop_bank(spec, spb):
    c = spec["chop"]
    y, _info = vocal.render_text("en", c["text"], c["target"], c["pid"] + "_CHOP",
                                 pitch=spec["voice_pitch"], human=True)
    y = retro_voice(y, spec["ring_hz"])
    slices = pop.chop(y, c["k"])
    step_s = spb / 4.0 * 1.02
    out = []
    for s in slices:
        m = max(128, int(step_s * SR))
        z = np.interp(np.linspace(0, len(s) - 1, m), np.arange(len(s)), s)
        out.append(dsp.fade_edges(dsp.normalize(z, 0.9), 4.0))
    return out


def _lyrics_text(spec, events):
    lines = [f"CTRL-V - {spec['title']}", spec["subtitle"], "",
             "Vocal lines (retro game voice):", ""]
    for e in sorted(events, key=lambda x: x["t"]):
        mm = int(e["t"] // 60)
        ss = e["t"] - mm * 60
        lines.append(f"[bar {e['bar']:02d} | {mm:02d}:{ss:05.2f}] {e['text']}")
    return "\n".join(lines) + "\n"


_GLUE = Pedalboard([Compressor(threshold_db=-14.0, ratio=2.0, attack_ms=20.0, release_ms=150.0)])


def _glue(mix):
    out = _GLUE(mix.astype(np.float32), SR)
    out = np.asarray(out, dtype=np.float64)
    if out.ndim == 1:
        out = np.stack([out, out], axis=1)
    return out


# ---------------------------------------------------------------- build

def build_rework(spec, out_dir="songs", write_stems=False, verbose=True):
    """Render one Phobia II rework. Returns paths and stats."""
    G = GAINS
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    spb = 60.0 / spec["bpm"]
    bar_s = 4.0 * spb
    step_s = spb / 4.0
    bars = sum(l for _, l in spec["sections"])
    spec["bars"] = bars
    chord_list = spec["chord_list"]
    if len(chord_list) != bars:
        raise ValueError(f"{spec['stem']}: {len(chord_list)} chords for {bars} bars")
    at = _section_map(spec)
    n = _sample(bars * bar_s)
    bang = spec["bang_bar"]
    kinds = spec["kinds"]
    CH = spec["chords"]

    H, T, S, C = 1, 2, 3, 4                 # MIDI channels
    events = []                              # (time_beats, dur_beats, note, velocity, channel)
    kick_hits = []

    # ---- drum one-shots
    KICK = dos_fm.opl_kick(dur=0.26, f_start=185.0, f_end=52.0, drive=2.0, click=0.5)
    SNARE = gated_snare(seed=19, gate=0.20)
    HAT = dos_fm.opl_hat(open_=False)
    OHAT = dos_fm.opl_hat(open_=True)
    CRASH = dos_fm.opl_crash(dur=1.1, decay=0.28)
    TOM = [dos_fm.opl_tom(freq=f) for f in (150.0, 132.0, 116.0, 102.0, 90.0, 80.0, 70.0, 62.0)]
    BOOM = dos_fm.opl_boom(dur=2.8, f_start=82.0, f_end=25.0, decay=0.62, drive=2.4)
    nz_roll = dos_fm.opl_snare(0.16, seed=23)

    buses = {k: Bus(n) for k in ("kick", "snare", "hats", "toms", "crash", "bass", "arp",
                                 "pad", "choir", "lead", "bells", "fx")}

    # ---- per-chord pad / choir renders (cached: each chord repeats many times)
    pad = {}
    choir = {}
    for name, c in CH.items():
        p = dsp.pad_chord(c["pad"], bar_s, cutoff=900.0, attack=0.10, release=0.45)
        pad[name] = dsp.lp(p, 1650.0, 2)
        choir[name] = dark_choir(c["pad"] + [c["pad"][-1] + 12], bar_s)
    # final long chord for the bang (pad + choir ring out)
    tail_s = (bars - bang) * bar_s + 0.6
    final_chord = chord_list[bang]
    final_pad = dsp.lp(dsp.pad_chord(CH[final_chord]["pad"] + [CH[final_chord]["pad"][0] + 12],
                                     tail_s, cutoff=900.0, attack=0.02, release=1.4), 1650.0, 2)
    final_choir = dark_choir(CH[final_chord]["pad"] + [CH[final_chord]["pad"][-1] + 12, 79 if spec["ring_hz"] > 90 else 76], tail_s)
    final_brass = dos_fm.brass(CH[final_chord]["pad"] + [CH[final_chord]["pad"][-1] + 12], dur=1.5, index=1.7)

    # ---- note renders are cached by (midi, dur)
    note_cache = {}

    def cached(key, fn):
        if key not in note_cache:
            note_cache[key] = fn()
        return note_cache[key]

    sn_roll_g = 0.0

    # ---- main bar loop
    for bar in range(bars):
        sec, kbar, slen = at[bar]
        kind = kinds[sec]
        ch = chord_list[bar]
        c = CH[ch]
        t_bar = bar * 4.0 * spb

        # ---------- pad / choir / final chord
        if bar < bang:
            lv_pad = {"intro": 0.0, "verse": 0.62, "pre": 0.70, "chorus": 0.86,
                      "break": 0.66, "outro": 0.80}[kind]
            lv_choir = {"intro": 0.22, "verse": 0.22, "pre": 0.40, "chorus": 0.62,
                        "break": 0.42, "outro": 0.56}[kind]
            if kind == "intro":
                lv_choir = (0.0, 0.14, 0.20, 0.26)[min(kbar, 3)]
            buses["pad"].add(t_bar, pad[ch], gain=G["pad"] * lv_pad)
            if lv_choir:
                buses["choir"].add(t_bar, choir[ch], gain=G["choir"] * lv_choir)
                for nn in c["pad"]:
                    events.append((bar * 4.0, 4.0, nn, 44, C))
        elif bar == bang:
            buses["pad"].add(t_bar, final_pad, gain=G["pad"] * 0.95)
            buses["choir"].add(t_bar, final_choir, gain=G["choir"] * 0.72)
            buses["fx"].add(t_bar, final_brass, gain=G["brass"])
            for nn in c["pad"]:
                events.append((bar * 4.0, 4.0, nn, 75, C))

        # ---------- bang bar: boom, crash, kick, bells, leads; then ring out
        if bar > bang:
            continue
        if bar == bang:
            buses["kick"].add(t_bar, KICK, gain=G["kick"] * 1.05)
            buses["crash"].add(t_bar, CRASH, gain=G["crash"] * 1.1)
            buses["fx"].add(t_bar, BOOM, gain=G["boom"])
            kick_hits.append(_sample(t_bar))
            events += [(bar * 4.0, 0.5, 36, 127, 10), (bar * 4.0, 0.5, 49, 120, 10)]
            events += [(bar * 4.0, 0.5, 36, 120, 10), (bar * 4.0, 2.0, c["root"], 110, H)]
            for midi, dur_b, layer in spec["bang_lead"]:
                y = cached(("lead", midi, round(dur_b * spb, 4), layer),
                           lambda m=midi, d=dur_b, l=layer: fm_lead(m, d * spb, layer=l))
                buses["lead"].add(t_bar, y, gain=G["lead"] * 1.05)
                events.append((bar * 4.0, dur_b, midi, 108, S))
            continue

        # ---------- config for this bar
        cfg = dict(KIND_LV[kind]) if kind in KIND_LV else None
        if kind == "intro":
            # bars 0..3 of the intro: from dark pad and bell to a full ostinato
            if kbar == 0:
                cfg = dict(kick=[], snare=[], snare_g=0.0, hat=0.0, ohat=0.0,
                           bass=0.0, arp=0.0)
            elif kbar == 1:
                cfg = dict(kick=[0, 8], snare=[], snare_g=0.0, hat=0.45, ohat=0.0,
                           bass=0.72, arp=0.0)
            elif kbar == 2:
                cfg = dict(kick=[0, 8], snare=[], snare_g=0.0, hat=0.50, ohat=0.15,
                           bass=0.82, arp=0.52)
            else:
                cfg = dict(kick=[0, 8, 12], snare=[], snare_g=0.0, hat=0.52, ohat=0.15,
                           bass=0.88, arp=0.56)
        elif kind == "pre":
            if kbar < 2:
                cfg["snare"] = [12]
                cfg["snare_g"] = 0.72
            elif kbar == 2:
                cfg["snare_g"] = 0.85

        fill_bar = kind in ("chorus", "break") and kbar == slen - 1
        roll_bar = kind == "pre" and kbar == slen - 1

        # ---------- kick
        for s in cfg["kick"]:
            v = 0.97 if s in (0, 8) else 0.82
            t = t_bar + s * step_s
            buses["kick"].add(t, KICK, gain=G["kick"] * v)
            kick_hits.append(_sample(t))
            events.append((bar * 4.0 + s / 4.0, 0.25, 36, int(70 + 55 * v), 10))

        # ---------- snare
        for s in cfg["snare"]:
            if fill_bar and s == 12:
                continue
            t = t_bar + s * step_s
            v = cfg["snare_g"] * (1.0 if s in (4, 12) else 0.8)
            buses["snare"].add(t, SNARE, gain=G["snare"] * v)
            events.append((bar * 4.0 + s / 4.0, 0.25, 38, int(70 + 55 * v), 10))
        if kind == "intro" and kbar == 3:
            for s, v in ((8, 0.40), (10, 0.48), (12, 0.58), (14, 0.70)):
                buses["snare"].add(t_bar + s * step_s, SNARE, gain=G["snare"] * v)
                events.append((bar * 4.0 + s / 4.0, 0.25, 38, int(70 + 55 * v), 10))
        if roll_bar:
            for i, s in enumerate(range(8, 16)):
                v = 0.42 + 0.055 * i
                buses["snare"].add(t_bar + s * step_s, SNARE, gain=G["snare"] * v)
                events.append((bar * 4.0 + s / 4.0, 0.2, 38, int(60 + 60 * v), 10))
        if fill_bar:
            for i, s in enumerate(range(8, 16)):
                v = 0.42 + 0.055 * i
                t = t_bar + s * step_s
                buses["toms"].add(t, TOM[i], gain=G["tom"] * v, pan=0.35 - 0.1 * i)
                events.append((bar * 4.0 + s / 4.0, 0.25, 50 - (i // 2), int(60 + 60 * v), 10))

        # ---------- hats
        if cfg["hat"]:
            for s in range(0, 16, 2):
                v = cfg["hat"] * (0.9 if s % 4 == 0 else 0.62)
                t = t_bar + s * step_s
                buses["hats"].add(t, HAT, gain=G["hat"] * v, pan=0.18)
                events.append((bar * 4.0 + s / 4.0, 0.1, 42, int(55 + 55 * v), 10))
            if kind in ("chorus", "break", "pre") and not fill_bar:
                for s in range(1, 16, 2):
                    v = cfg["hat"] * 0.34
                    buses["hats"].add(t_bar + s * step_s, HAT, gain=G["hat"] * v, pan=-0.16)
            if cfg["ohat"]:
                for s in (6, 14):
                    t = t_bar + s * step_s
                    buses["hats"].add(t, OHAT, gain=G["ohat"] * 0.95, pan=-0.2)
                    events.append((bar * 4.0 + s / 4.0, 0.2, 46, int(55 + 55 * cfg["ohat"]), 10))

        # ---------- crash on section starts
        if kbar == 0 and kind in ("chorus", "break"):
            buses["crash"].add(t_bar, CRASH, gain=G["crash"] * (0.9 if kind == "break" else 1.0))
            events.append((bar * 4.0, 0.5, 49, 105, 10))
        elif kbar == 0 and kind == "verse" and sec == "verse2":
            buses["crash"].add(t_bar, CRASH, gain=G["crash"] * 0.6)
            events.append((bar * 4.0, 0.5, 49, 85, 10))

        # ---------- bass ostinato
        if cfg["bass"]:
            root = c["root"]
            if kind == "intro" and kbar == 1:
                for s in range(0, 16, 2):
                    nn = root + (12 if s in (6, 14) else 0)
                    y = cached(("bass", nn, round(step_s * 1.7, 4)),
                               lambda m=nn, d=step_s * 1.7: fm_bass(m, d))
                    v = 0.9 if s % 4 == 0 else 0.74
                    buses["bass"].add(t_bar + s * step_s, y, gain=G["bass"] * cfg["bass"] * v)
                    events.append((bar * 4.0 + s / 4.0, 0.45, nn, int(55 + 50 * v), H))
            else:
                for s, off in enumerate(BASS_STEPS):
                    if off is None:
                        continue
                    nn = root + off
                    y = cached(("bass", nn, round(step_s * 0.92, 4)),
                               lambda m=nn, d=step_s * 0.92: fm_bass(m, d))
                    base_v = 1.0 if s % 4 == 0 else 0.84
                    v = cfg["bass"] * base_v
                    buses["bass"].add(t_bar + s * step_s, y, gain=G["bass"] * v)
                    events.append((bar * 4.0 + s / 4.0, 0.22, nn, int(50 + 55 * base_v), H))

        # ---------- arp
        if cfg["arp"]:
            tones = c["arp"] + [c["arp"][0] + 12]
            for s, idx in enumerate(ARP_IDX):
                nn = tones[idx]
                y = cached(("arp", nn, round(step_s * 0.9, 4)),
                           lambda m=nn, d=step_s * 0.9: chip.arp_note(m, d, duty=0.25))
                v = cfg["arp"] * (1.0 if s % 4 == 0 else 0.78 if s % 2 == 0 else 0.64)
                buses["arp"].add(t_bar + s * step_s, y, gain=G["arp"] * v,
                                 pan=0.28 if s % 2 == 0 else -0.28)
                events.append((bar * 4.0 + s / 4.0, 0.2, nn, int(45 + 55 * v), T))

        # ---------- bells
        for b, bt, midi in spec["bells"]:
            if b == bar:
                y = cached(("bell", midi), lambda m=midi: chip.bell_note(m, 0.9, ratio=3.5, index=2.4, decay=0.35))
                buses["bells"].add(t_bar + bt * spb, y, gain=G["bells"] * 0.85)
                events.append((bar * 4.0 + bt, 0.9, midi, 80, 5))

    # ---- lead themes
    for start_bar, pname, layer in spec["leads"]:
        for b, d, midi in spec["phrases"][pname]:
            t = (start_bar * 4.0 + b) * spb
            y = cached(("lead", midi, round(d * spb, 4), layer),
                       lambda m=midi, dd=d, l=layer: fm_lead(m, dd * spb, layer=l))
            buses["lead"].add(t, y, gain=G["lead"] * (1.0 if layer else 0.92))
            events.append((start_bar * 4.0 + b, d, midi, 100 if layer else 92, S))

    # ---- fx risers into the big sections
    riser_s = 2.0 * bar_s
    for target_bar, seed in ((16, 61), (24, 62), (36, 63), (bang, 64)):
        dur = riser_s if target_bar != bang else 1.5 * bar_s
        rz = dsp.riser(dur, f_start=220.0, f_end=7500.0, seed=seed)
        buses["fx"].add(target_bar * bar_s - dur, rz, gain=G["fx"] * 0.75)

    # ---- voice + chops
    vocal_raw, v_events = _vocal_track(spec, n, spb, verbose=verbose)
    chops = _chop_bank(spec, spb)
    csp = spec["chop"]
    chop_raw = np.zeros((n, 2), dtype=np.float64)
    for b, (lvl, steps) in csp["bars"].items():
        for s in (range(16) if steps is None else steps):
            idx = csp["pattern"][s]
            if idx is None:
                continue
            t = b * bar_s + s * step_s
            g = 1.0 if s % 4 == 0 else 0.84
            chop_raw[_sample(t): _sample(t) + len(chops[idx])] += (
                dsp.to_stereo(chops[idx], 0.32 if s % 2 == 0 else -0.32) * G["chop"] * lvl * g)

    # ---- sidechain from the kick
    sc = dsp.sidechain_curve(n, kick_hits, depth=0.34, release=0.12)
    bass_bus = buses["bass"].buf * (0.25 + 0.75 * sc[:, None])
    bass_bus = bass_bus + 0.6 * dsp.lp(bass_bus, 80.0, 2)     # sub shelf for the low end
    arp_bus = buses["arp"].buf * (0.45 + 0.55 * sc[:, None])
    pad_bus = buses["pad"].buf * (0.62 + 0.38 * sc[:, None])
    choir_bus = buses["choir"].buf * (0.70 + 0.30 * sc[:, None])
    lead_bus = buses["lead"].buf * (0.78 + 0.22 * sc[:, None])
    vocal_bus = vocal_raw * G["vocal"] * (0.82 + 0.18 * sc[:, None])
    vocal_bus = dsp.with_delay(vocal_bus, 0.75 * spb, feedback=0.27, mix=0.15, taps=5, damp=4500.0)
    chop_bus = chop_raw * (0.65 + 0.35 * sc[:, None])
    chop_bus = dsp.with_delay(chop_bus, 0.5 * spb, feedback=0.26, mix=0.16, taps=5, damp=4500.0)

    # ---- reverb send for the new parts
    ir = dsp.make_ir(duration=2.4, decay=0.55, damp=4800.0, seed=77)
    send = (0.07 * buses["hats"].buf + 0.10 * buses["toms"].buf + 0.08 * buses["snare"].buf
            + 0.16 * arp_bus + 0.26 * pad_bus + 0.36 * choir_bus + 0.24 * lead_bus
            + 0.32 * buses["bells"].buf + 0.16 * vocal_bus + 0.10 * chop_bus
            + 0.14 * buses["fx"].buf)
    reverb_bus = dsp.with_reverb(send, ir, mix=1.0) - send

    mix = (buses["kick"].buf + buses["snare"].buf + buses["hats"].buf + buses["toms"].buf
           + buses["crash"].buf + bass_bus + arp_bus + pad_bus + choir_bus + lead_bus
           + buses["bells"].buf + buses["fx"].buf + vocal_bus + chop_bus + reverb_bus)
    mix = _glue(mix)
    mix = dsp.hp(mix, 28.0, 2)
    _fade_in(mix, 0.02)
    _fade_out(mix, spec["fade_bars"] * bar_s)
    mix *= dsp.db(spec["rms_db"]) / max(float(np.sqrt(np.mean(mix ** 2))), 1e-12)
    mix = dsp.soft_limit(mix, ceiling=dsp.db(spec["ceiling_db"]), knee=0.70)
    mix, tp = _true_peak_trim(mix, spec.get("tp_db", -1.0))

    # ---- write files
    wav_path = out_dir / f"{spec['stem']}.wav"
    sf.write(str(wav_path), mix.astype(np.float32), SR, subtype="PCM_24")

    mid_path = out_dir / f"{spec['stem']}.mid"
    write_midi(mid_path, events, bpm=spec["bpm"])

    acap = vocal_raw * G["vocal"] + chop_raw
    vpk = float(np.max(np.abs(acap)))
    vocals_path = out_dir / f"{spec['stem']}_vocals.wav"
    sf.write(str(vocals_path), (acap / vpk * 0.9 if vpk > 0.9 else acap).astype(np.float32),
             SR, subtype="PCM_24")
    lyrics_path = out_dir / f"{spec['stem']}_lyrics.txt"
    lyrics_path.write_text(_lyrics_text(spec, v_events), encoding="utf-8")

    stems = {"kick": buses["kick"].buf, "snare": buses["snare"].buf, "hats": buses["hats"].buf,
             "toms": buses["toms"].buf, "crash": buses["crash"].buf, "bass": bass_bus,
             "arp": arp_bus, "pad": pad_bus, "choir": choir_bus, "lead": lead_bus,
             "bells": buses["bells"].buf, "fx": buses["fx"].buf, "vocal": vocal_bus,
             "chop": chop_bus, "reverb": reverb_bus}
    stem_dir = None
    if write_stems:
        stem_dir = out_dir / f"{spec['stem']}_stems"
        stem_dir.mkdir(exist_ok=True)
        for name, buf in stems.items():
            peak = float(np.max(np.abs(buf)))
            data = buf / peak * 0.98 if peak > 0.99 else buf
            sf.write(str(stem_dir / f"{name}.wav"), data.astype(np.float32), SR, subtype="PCM_24")

    stats = {"bpm": spec["bpm"], "bars": bars, "duration_s": len(mix) / SR,
             "peak": float(np.max(np.abs(mix))), "true_peak": tp,
             "rms": float(np.sqrt(np.mean(mix ** 2))),
             "stems": {k: _rms_db(v) for k, v in stems.items()},
             "events": len(events)}
    if verbose:
        print(f"[CTRL-V] rework '{spec['title']}' - {bars} bars, {stats['duration_s']:.2f} s, "
              f"peak {stats['peak']:.3f}, rms {_rms_db(mix):.1f} dBFS")
        for k, v in stats["stems"].items():
            print(f"    {k:8s} {v:6.1f} dBFS RMS")
    return {"wav": wav_path, "midi": mid_path, "stems_dir": stem_dir,
            "vocals": vocals_path, "lyrics": lyrics_path, "stats": stats}


def build_seppo(out_dir="songs", write_stems=False, verbose=True):
    return build_rework(REWORK_SEPPO, out_dir=out_dir, write_stems=write_stems, verbose=verbose)


def build_history(out_dir="songs", write_stems=False, verbose=True):
    return build_rework(REWORK_HISTORY, out_dir=out_dir, write_stems=write_stems, verbose=verbose)
