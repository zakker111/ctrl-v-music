"""CTRL-V - AFTERGLOW: a slow soul ballad (instrumental, wordless backing voices).

Real chords in D major (maj7 / m7 / 9 colours), deep round bass, soft drums
(kick, brush snare, rim, shaker, tambourine, soft hats), FM electric piano,
drawbar organ, warm strings and wordless "ooh / aah" backing vocal harmonies.
No lyrics and no lead vocal in the render: the lead melody is played by the
electric piano. Original words and hook ideas live in the README.

72 BPM, 4/4, 48 bars = 160.0 s (2:40).
  intro 0-3 | verse 1 4-11 | pre 1 12-15 | chorus 1 16-23
  verse 2 24-31 | pre 2 32-35 | chorus 2 36-43 | outro 44-47
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from . import dsp
from .chip_song import _fade_in, _fade_out, _sample
from .dsp import SR
from .midi_export import write_midi

TRACK_NAME = "AFTERGLOW"
ARTIST = "CTRL-V"
FILE_STEM = "CTRL-V_SOUL_AFTERGLOW"

BPM = 72
SPB = 60.0 / BPM            # 0.8333 s per beat
BAR = 4.0 * SPB             # 3.3333 s per bar
TOTAL_BARS = 48             # 160.0 s = 2:40

SECTIONS = [("intro", 4, "intro"), ("verse1", 8, "verse"), ("pre1", 4, "pre"),
            ("chorus1", 8, "chorus1"), ("verse2", 8, "verse"), ("pre2", 4, "pre"),
            ("chorus2", 8, "chorus2"), ("outro", 4, "outro")]
SECTION_AT = {}
SEC_START = {}
_b = 0
for _name, _len, _prog in SECTIONS:
    SEC_START[_name] = _b
    for _i in range(_len):
        SECTION_AT[_b + _i] = (_name, _i)
    _b += _len
assert _b == TOTAL_BARS

# ---------------------------------------------------------------- harmony (D major)
CHORDS = {
    "Dmaj7": {"root": 38, "notes": [62, 66, 69, 73]},   # D2 | D4 F#4 A4 C#5
    "Bm7":   {"root": 35, "notes": [59, 62, 66, 69]},   # B1 | B3 D4 F#4 A4
    "Em7":   {"root": 40, "notes": [55, 59, 62, 64]},   # E2 | G3 B3 D4 E4
    "A7":    {"root": 33, "notes": [57, 61, 64, 67]},   # A1 | A3 C#4 E4 G4
    "Gmaj7": {"root": 31, "notes": [55, 59, 62, 66]},   # G1 | G3 B3 D4 F#4
    "F#m7":  {"root": 42, "notes": [54, 57, 61, 64]},   # F#2 | F#3 A3 C#4 E4
    "A7sus": {"root": 33, "notes": [57, 62, 64, 67]},   # A1 | A3 D4 E4 G4
}
PROGS = {
    "intro":   ["Dmaj7", "Dmaj7", "Gmaj7", "A7sus"],
    "verse":   ["Dmaj7", "Bm7", "Em7", "A7", "Dmaj7", "Bm7", "Gmaj7", "A7"],
    "pre":     ["Em7", "F#m7", "Gmaj7", "A7sus"],
    "chorus1": ["Gmaj7", "A7", "F#m7", "Bm7", "Em7", "A7", "Dmaj7", "A7sus"],
    "chorus2": ["Gmaj7", "A7", "F#m7", "Bm7", "Em7", "A7", "Dmaj7", "A7"],
    "outro":   ["Dmaj7", "Gmaj7", "Dmaj7", "Dmaj7"],
}

# ---------------------------------------------------------------- melodies (original)
# (beat in phrase, duration in beats, MIDI note)
VERSE_MEL = [
    (0.0, 1.5, 69), (1.5, 0.5, 74), (2.0, 1.5, 78), (3.5, 0.5, 74),
    (4.0, 1.0, 74), (5.0, 0.5, 73), (5.5, 1.5, 71), (7.0, 1.0, 69),
    (8.0, 1.0, 71), (9.0, 0.5, 74), (9.5, 1.5, 76), (11.0, 0.5, 74), (11.5, 0.5, 71),
    (12.0, 1.5, 76), (13.5, 0.5, 73), (14.0, 2.0, 69),
    (16.0, 1.5, 69), (17.5, 0.5, 74), (18.0, 1.5, 78), (19.5, 0.5, 81),
    (20.0, 1.0, 78), (21.0, 0.5, 76), (21.5, 1.5, 74), (23.0, 1.0, 71),
    (24.0, 1.0, 71), (25.0, 0.5, 74), (25.5, 1.5, 78), (27.0, 0.5, 79), (27.5, 0.5, 78),
    (28.0, 1.5, 76), (29.5, 0.5, 73), (30.0, 2.0, 69),
]
PRE_MEL = [
    (0.0, 1.0, 71), (1.0, 0.5, 74), (1.5, 1.0, 76), (2.5, 0.5, 79), (3.0, 1.0, 76),
    (4.0, 1.0, 73), (5.0, 0.5, 76), (5.5, 1.0, 78), (6.5, 0.5, 81), (7.0, 1.0, 78),
    (8.0, 1.0, 74), (9.0, 0.5, 71), (9.5, 0.5, 74), (10.0, 1.0, 78), (11.0, 0.5, 79), (11.5, 0.5, 81),
    (12.0, 2.5, 81), (14.5, 0.5, 79), (15.0, 1.0, 81),
]
CHORUS_MEL = [
    (0.0, 1.0, 74), (1.0, 0.5, 78), (1.5, 1.5, 81), (3.0, 0.5, 78), (3.5, 0.5, 74),
    (4.0, 1.0, 76), (5.0, 0.5, 79), (5.5, 1.5, 81), (7.0, 0.5, 79), (7.5, 0.5, 76),
    (8.0, 0.75, 78), (8.75, 0.75, 81), (9.5, 0.5, 85), (10.0, 1.5, 81), (11.5, 0.5, 78),
    (12.0, 1.5, 83), (13.5, 0.5, 81), (14.0, 1.5, 78), (15.5, 0.5, 74),
    (16.0, 1.0, 76), (17.0, 0.5, 79), (17.5, 0.5, 83), (18.0, 1.5, 86), (19.5, 0.5, 83),
    (20.0, 1.0, 81), (21.0, 0.5, 79), (21.5, 0.5, 76), (22.0, 1.5, 79), (23.5, 0.5, 76),
    (24.0, 0.5, 81), (24.5, 0.5, 78), (25.0, 1.5, 74), (26.5, 0.5, 78), (27.0, 1.0, 74),
    (28.0, 1.5, 76), (29.5, 0.5, 74), (30.0, 1.5, 76), (31.5, 0.5, 74),
]
OUTRO_MEL = [
    (0.0, 1.0, 78), (1.0, 0.5, 81), (1.5, 1.5, 86), (3.0, 1.0, 81),
    (4.0, 1.0, 83), (5.0, 0.5, 81), (5.5, 1.0, 78), (6.5, 1.5, 76),
]
FINAL_NOTE = (0.0, 3.0, 74)                              # D5, last chord

# ---------------------------------------------------------------- levels (linear, pre-master)
MASTER_RMS_DB = -12.5
CEILING_DB = -1.5
TP_DB = -0.85

KICK_G = 0.80
SNARE_G = 1.50
RIM_G = 1.20
HAT_G = 0.95
OPEN_G = 0.55
SHAKER_G = 0.75
TAMB_G = 0.90
CRASH_G = 0.90
BASS_G = 0.88
EP_G = 0.44
ORGAN_G = 0.48
LEAD_G = 0.52
PAD_G = 0.34
VOX_G = 0.82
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


# ---------------------------------------------------------------- instruments
def ep_note(midi, dur, bright=1.0, sr=SR):
    """Warm Rhodes-style FM electric piano."""
    f = float(dsp.midi_to_hz(midi))
    rel = 0.30
    n = int((dur + rel) * sr)
    t = np.arange(n) / sr
    i1 = (1.3 + 0.5 * bright) * np.exp(-t / 0.70) + 0.16
    i2 = (0.9 + 0.4 * bright) * np.exp(-t / 0.05)
    x = np.sin(2.0 * np.pi * f * t + i1 * np.sin(2.0 * np.pi * f * t)
               + i2 * np.sin(2.0 * np.pi * f * 14.0 * t))
    env = np.exp(-t / (0.9 + 0.5 * dur))
    a = int(0.006 * sr)
    env[:a] *= np.linspace(0.0, 1.0, a) ** 1.5
    r = min(int(rel * sr), n)
    env[n - r:] *= np.cos(np.linspace(0.0, np.pi / 2.0, r)) ** 2
    y = dsp.lp(x * env, 3000.0 + 1500.0 * bright, 2, sr)
    return dsp.normalize(dsp.fade_edges(y, 4.0, sr), 0.9)


def organ_note(midi, dur, sr=SR):
    """Drawbar organ tone: harmonics 16'-8'-4'-2 2/3'-2'-1 1/3'-1', Leslie wobble."""
    f = float(dsp.midi_to_hz(midi))
    rel = 0.10
    n = int((dur + rel) * sr)
    t = np.arange(n) / sr
    vib = 0.0032 * np.sin(2.0 * np.pi * 6.1 * t + 0.4 * midi)
    ph = np.cumsum(2.0 * np.pi * f * (1.0 + vib)) / sr
    x = np.zeros(n)
    for mult, w in ((0.5, 0.30), (1.0, 1.0), (2.0, 0.52), (3.0, 0.30), (4.0, 0.20),
                    (6.0, 0.11), (8.0, 0.07)):
        if f * mult < sr * 0.45:
            x += w * np.sin(mult * ph + 0.9 * mult)
    env = dsp.adsr(n, a=0.022, d=0.15, s=0.86, r=rel, sr=sr)
    y = dsp.lp(x * env, 4200.0, 2, sr) * (0.86 + 0.14 * np.sin(2.0 * np.pi * 6.1 * t + 0.7))
    return dsp.normalize(dsp.fade_edges(y, 5.0, sr), 0.9)


def bass_note(midi, dur, sr=SR):
    """Deep round finger bass: sine sub + soft saw through a low-pass."""
    f = float(dsp.midi_to_hz(midi))
    n = int(dur * sr)
    t = np.arange(n) / sr
    raw = 0.85 * np.sin(2.0 * np.pi * f * t) + 0.30 * dsp.osc("saw", f, n, sr=sr)
    env = dsp.adsr(n, a=0.010, d=0.28, s=0.62, r=min(0.14, dur * 0.35), sr=sr)
    x = np.tanh(1.35 * raw * env) / np.tanh(1.35)
    x = dsp.lp(dsp.hp(x, 30.0, 2, sr), 480.0, 2, sr)
    return dsp.normalize(dsp.fade_edges(x, 6.0, sr), 0.9)


def soul_kick(sr=SR):
    return dsp.kick(duration=0.55, f_start=100.0, f_end=42.0, pitch_decay=0.060,
                    amp_decay=0.24, drive=1.2, click=0.05, seed=7, sr=sr)


def brush_snare(dur=0.24, seed=21, sr=SR):
    n = int(dur * sr)
    t = np.arange(n) / sr
    nz = dsp.bp(dsp.noise(n, seed), 180.0, 5200.0, 2, sr) * np.exp(-t / 0.085) * (1.0 - np.exp(-t / 0.002))
    tone = np.sin(2.0 * np.pi * 185.0 * t) * np.exp(-t / 0.05) * 0.35
    snap = dsp.hp(dsp.noise(n, seed + 3), 4000.0, 2, sr) * np.exp(-t / 0.03) * 0.18
    x = dsp.hp(nz + tone + snap, 120.0, 2, sr)
    return dsp.normalize(dsp.fade_edges(x, 4.0, sr), 1.0)


def rim(seed=31, sr=SR):
    n = int(0.06 * sr)
    t = np.arange(n) / sr
    x = dsp.bp(dsp.noise(n, seed), 900.0, 3200.0, 2, sr) * np.exp(-t / 0.008) \
        + 0.6 * np.sin(2.0 * np.pi * 330.0 * t) * np.exp(-t / 0.012)
    return dsp.normalize(dsp.fade_edges(x, 3.0, sr), 1.0)


def soft_hat(open_=False, seed=17, sr=SR):
    return dsp.hat(duration=0.16 if open_ else 0.06, decay=0.06 if open_ else 0.018,
                   cutoff=6500.0, seed=seed, sr=sr)


def shaker(seed=41, sr=SR):
    n = int(0.11 * sr)
    t = np.arange(n) / sr
    x = dsp.bp(dsp.noise(n, seed), 3800.0, 9500.0, 2, sr)
    env = (1.0 - np.exp(-t / 0.010)) * np.exp(-t / 0.038)
    return dsp.normalize(dsp.fade_edges(x * env, 5.0, sr), 1.0)


def tamb(seed=45, sr=SR):
    n = int(0.22 * sr)
    t = np.arange(n) / sr
    x = dsp.hp(dsp.noise(n, seed), 6000.0, 2, sr)
    ring = 0.5 * np.sin(2.0 * np.pi * 7800.0 * t) + 0.4 * np.sin(2.0 * np.pi * 9100.0 * t) \
        + 0.3 * np.sin(2.0 * np.pi * 10400.0 * t)
    env = np.exp(-t / 0.07) + 0.5 * np.exp(-t / 0.16) * (1.0 - np.exp(-t / 0.02))
    return dsp.normalize(dsp.fade_edges((0.7 * x + 0.3 * ring) * env, 4.0, sr), 1.0)


def soft_crash(dur=2.4, decay=0.7, seed=53, sr=SR):
    n = int(dur * sr)
    t = np.arange(n) / sr
    x = dsp.lp(dsp.hp(dsp.noise(n, seed), 3500.0, 2, sr) * np.exp(-t / decay), 9000.0, 2, sr)
    a = int(0.01 * sr)
    x[:a] *= np.linspace(0.0, 1.0, a)
    return dsp.normalize(dsp.fade_edges(x, 8.0, sr), 1.0)


# wordless backing vocal harmonies: formant-filtered "ooh / aah / oh"
FORMANTS = {"aah": ((700.0, 1.0), (1220.0, 0.62), (2600.0, 0.34)),
            "ooh": ((320.0, 1.0), (800.0, 0.55), (2300.0, 0.22)),
            "oh":  ((450.0, 1.0), (900.0, 0.60), (2500.0, 0.28))}


def _formant(x, vowel, sr=SR):
    out = 0.15 * x
    for f0, w in FORMANTS[vowel]:
        out += w * dsp.bp(x, f0 * 0.72, min(f0 * 1.38, sr * 0.45), 2, sr)
    return out


def vox_chord(notes, dur, vowel="aah", sr=SR):
    """Stereo wordless choir chord: 3 'singers' per note, vibrato, formants."""
    rel = 0.40
    att = 0.16 if vowel == "aah" else 0.11
    n = int((dur + rel) * sr)
    t = np.arange(n) / sr
    out = np.zeros((n, 2))
    env = np.ones(n)
    a = int(att * sr)
    env[:a] = np.sin(np.linspace(0.0, np.pi / 2.0, a)) ** 2
    r = min(int(rel * sr), n)
    env[n - r:] *= np.cos(np.linspace(0.0, np.pi / 2.0, r)) ** 2
    env *= 0.86 + 0.14 * np.sin(np.linspace(0.0, np.pi, n))
    for m in notes:
        f = float(dsp.midi_to_hz(m))
        for j, (cents, pan) in enumerate(((-8.0, -0.62), (1.0, 0.04), (9.0, 0.66))):
            fj = f * 2.0 ** (cents / 1200.0)
            depth = 0.0045 * np.clip((t - 0.28) / 0.40, 0.0, 1.0)
            f_t = fj * (1.0 + depth * np.sin(2.0 * np.pi * (5.0 + 0.35 * j) * t + 1.3 * j + 0.6 * m))
            ph = np.cumsum(2.0 * np.pi * f_t) / sr
            v = np.zeros(n)
            for hm, amp in ((1, 1.0), (2, 0.50), (3, 0.28), (4, 0.14), (5, 0.08)):
                v += amp * np.sin(hm * ph + 0.7 * hm * j + 0.25 * m)
            v = _formant(v, vowel) * env
            ang = (pan + 1.0) * np.pi / 4.0
            out[:, 0] += v * np.cos(ang)
            out[:, 1] += v * np.sin(ang)
    pk = float(np.max(np.abs(out)))
    return out * (0.9 / pk) if pk > 1e-12 else out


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


def _bass_steps(kind, nxt, root):
    """(beat, note, dur_beats) bass line for one bar."""
    if kind == "half":
        return [(0.0, root, 2.0), (2.0, root, 2.0)]
    if kind == "long":
        return [(0.0, root, 3.7)]
    if kind == "pre":
        return [(0.0, root, 1.9), (2.0, root, 0.9), (3.0, root + 7, 0.5), (3.5, nxt, 0.45)]
    if kind == "chorus":
        return [(0.0, root, 0.9), (1.5, root, 0.45), (2.0, root + 7, 0.45),
                (2.5, root, 0.9), (3.0, root + 12, 0.45), (3.5, nxt, 0.45)]
    return [(0.0, root, 1.4), (1.5, root, 0.45), (2.5, root, 0.9), (3.5, nxt, 0.45)]


def build_soul(out_dir="songs", write_stems=False, verbose=True):
    """Render AFTERGLOW. Returns a dict with file paths and stats."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    n = _sample(TOTAL_BARS * BAR)                       # 7 056 000 samples = 160.0 s
    names = ["kick", "snare", "rim", "hats", "shaker", "tamb", "crash",
             "bass", "ep", "organ", "lead", "pad", "vox", "fx"]
    buses = {k: Bus(n) for k in names}
    kick_hits = []
    midi_events = []                                    # (beats, dur_beats, note, vel, channel)

    KICK = soul_kick()
    SNARE = brush_snare()
    RIM = rim()
    HAT = soft_hat(False)
    OHAT = soft_hat(True)
    SHK = shaker()
    TMB = tamb()
    CRASH = soft_crash()
    caches = {k: {} for k in ("bass", "ep", "organ", "lead", "pad", "vox")}

    def cached(kind, key, fn):
        c = caches[kind]
        if key not in c:
            c[key] = fn()
        return c[key]

    # ================================================================ arrangement
    for bar in range(TOTAL_BARS):
        sec, kbar = SECTION_AT[bar]
        skey = {"pre1": "pre", "pre2": "pre"}.get(sec, sec)
        t_bar = bar * BAR
        prog = PROGS[dict((s[0], s[2]) for s in SECTIONS)[sec]]
        chord_name = prog[kbar]
        chord = CHORDS[chord_name]
        root, notes = chord["root"], chord["notes"]
        sec_i = [s[0] for s in SECTIONS].index(sec)
        next_name = prog[kbar + 1] if kbar + 1 < len(prog) else (
            PROGS[SECTIONS[sec_i + 1][2]][0] if sec_i + 1 < len(SECTIONS) else "Dmaj7")
        next_root = CHORDS[next_name]["root"]
        app = next_root - 2 if next_root > root else next_root + 2

        # ---------------- soft kick
        if sec == "intro":
            kicks = []
        elif sec == "outro":
            kicks = [0.0, 2.0] if kbar < 2 else []
        elif skey == "pre":
            kicks = [0.0, 2.0] if kbar < 3 else [0.0]
        elif sec.startswith("chorus"):
            kicks = [0.0, 1.5, 2.5]
        else:
            kicks = [0.0, 2.0] if kbar % 2 == 0 else [0.0, 1.5, 2.5]
        for b in kicks:
            t = t_bar + b * SPB
            g = 1.0 if b == 0.0 else 0.82
            buses["kick"].add(t, KICK, gain=KICK_G * g)
            kick_hits.append(_sample(t))
            midi_events.append((t / SPB, 0.3, 36, int(85 + 10 * g), 10))

        # ---------------- brush snare / rim on 2 and 4
        if sec in ("intro", "outro") and not (sec == "outro" and kbar < 2):
            sn_lvl = 0.0
        elif skey == "pre":
            sn_lvl = 0.55 if kbar < 3 else 0.60
        elif sec.startswith("chorus"):
            sn_lvl = 0.88
        elif sec == "outro":
            sn_lvl = 0.80
        else:
            sn_lvl = 0.55 if sec == "verse1" else 0.62
        if sn_lvl:
            for b in (1.0, 3.0):
                t = t_bar + b * SPB
                buses["snare"].add(t, SNARE, gain=SNARE_G * sn_lvl)
                midi_events.append((t / SPB, 0.15, 38, int(80 + 20 * sn_lvl), 10))
            if sec.startswith("chorus"):
                for b in (0.75, 2.25):
                    t = t_bar + b * SPB
                    buses["rim"].add(t, RIM, gain=RIM_G * 0.7, pan=0.18)
                    midi_events.append((t / SPB, 0.1, 37, 70, 10))
        if skey == "pre" and kbar == 3:
            for k in range(8):
                t = t_bar + 2.0 * SPB + k * SPB / 4.0
                buses["snare"].add(t, SNARE, gain=SNARE_G * (0.40 + 0.065 * k))
                midi_events.append((t / SPB, 0.1, 38, int(70 + 7 * k), 10))

        # ---------------- soft hats, shaker, tambourine
        if sec == "intro":
            hat_lvl = 0.0 if kbar < 2 else 0.45
            shk_lvl = 0.0 if kbar < 1 else (0.35 if kbar == 1 else 0.45)
            tamb_lvl = 0.0
            open_lvl = 0.0
        elif skey == "pre":
            hat_lvl, shk_lvl, tamb_lvl, open_lvl = 0.50, 0.42, 0.30, 0.0
        elif sec.startswith("chorus"):
            hat_lvl, shk_lvl, tamb_lvl, open_lvl = 0.72, 0.58, 0.55, 0.55
        elif sec == "outro":
            hat_lvl, shk_lvl, tamb_lvl, open_lvl = (0.65, 0.50, 0.45, 0.40) if kbar < 2 else (0.0, 0.0, 0.0, 0.0)
        else:
            hat_lvl, shk_lvl, tamb_lvl, open_lvl = 0.52, 0.42, 0.32, 0.0
        if hat_lvl:
            for b in range(8):
                t = t_bar + b * SPB / 2.0
                vel = 0.62 if b % 2 == 0 else 0.40
                buses["hats"].add(t, HAT, gain=HAT_G * hat_lvl * vel, pan=0.28 if b % 2 == 0 else -0.28)
                midi_events.append((t / SPB, 0.1, 42, int(45 + 45 * vel * hat_lvl), 10))
            if open_lvl:
                for b in range(4):
                    t = t_bar + (b + 0.5) * SPB
                    buses["hats"].add(t, OHAT, gain=OPEN_G * open_lvl, pan=-0.12)
                    midi_events.append((t / SPB, 0.2, 46, 78, 10))
        if shk_lvl:
            for s in range(16):
                t = t_bar + s * SPB / 4.0
                vel = 0.85 if s % 4 == 2 else (0.55 if s % 2 == 0 else 0.38)
                buses["shaker"].add(t, SHK, gain=SHAKER_G * shk_lvl * vel, pan=0.35 if s % 2 == 0 else -0.35)
                midi_events.append((t / SPB, 0.08, 70, int(40 + 50 * vel * shk_lvl), 10))
        if tamb_lvl:
            for b in (1.0, 3.0):
                t = t_bar + b * SPB
                buses["tamb"].add(t, TMB, gain=TAMB_G * tamb_lvl, pan=-0.30)
                midi_events.append((t / SPB, 0.15, 54, int(60 + 25 * tamb_lvl), 10))

        # ---------------- deep bass
        if sec == "intro":
            bkind = None if kbar == 0 else ("half" if kbar == 1 else "verse")
            blvl = 0.80 if kbar == 1 else 0.90
        elif skey == "pre":
            bkind, blvl = "pre", 0.95
        elif sec.startswith("chorus"):
            bkind, blvl = "chorus", 1.0
        elif sec == "outro":
            bkind, blvl = ("chorus" if kbar < 2 else "long"), (1.0 if kbar < 2 else 0.88)
        else:
            bkind, blvl = "verse", 0.92
        if bkind:
            for beat, note, dbeat in _bass_steps(bkind, app, root):
                t = t_bar + beat * SPB
                dur = max(0.10, dbeat * SPB * 0.92)
                sig = cached("bass", (note, round(dur, 3)), lambda: bass_note(note, dur))
                g = 1.0 if beat == 0.0 else 0.88
                buses["bass"].add(t, sig, gain=BASS_G * blvl * g)
                midi_events.append((t / SPB, dbeat * 0.85, note, 96, 1))

        # ---------------- electric piano comping (strummed)
        ep_lvl = {"intro": (0.55, 0.78, 0.88, 0.90), "verse1": (0.86,), "verse2": (0.90,),
                  "pre": (0.90,), "chorus1": (1.0,), "chorus2": (1.0,),
                  "outro": (0.95, 0.92, 0.80, 0.95)}[skey]
        if len(ep_lvl) > 1:
            ep_lvl = ep_lvl[kbar]
        else:
            ep_lvl = ep_lvl[0]
        if sec == "outro" and kbar == 3:
            hits = [(0.0, 3.6, 1.0)]
        elif sec.startswith("chorus"):
            hits = [(0.0, 1.15, 1.0), (1.5, 0.45, 0.76), (2.5, 0.90, 0.90), (3.5, 0.45, 0.70)]
        else:
            hits = [(0.0, 1.45, 1.0), (1.5, 0.45, 0.72), (2.5, 1.25, 0.88)]
        for beat, dbeat, vel in hits:
            for i, m in enumerate(notes):
                t = t_bar + beat * SPB + 0.012 * i
                dur = max(0.12, dbeat * SPB * 0.95)
                bright = 0.80 + 0.35 * vel
                sig = cached("ep", (m, round(dur, 3), round(bright, 2)), lambda: ep_note(m, dur, bright))
                pan = -0.22 + 0.15 * i
                buses["ep"].add(t, sig, gain=EP_G * ep_lvl * vel * 0.62, pan=pan)
                midi_events.append((t / SPB, dbeat * 0.9, m, int(70 + 25 * vel), 3))
        # intro EP motif and outro EP arpeggio
        if sec == "intro" and kbar == 1:
            for (b0, d, m) in [(0.0, 0.5, 78), (0.5, 0.5, 81), (1.0, 0.5, 86), (1.5, 1.0, 85), (2.5, 0.5, 81), (3.0, 1.0, 78)]:
                t = t_bar + b0 * SPB
                dur = d * SPB * 0.95
                sig = cached("lead", (m, round(dur, 3)), lambda: ep_note(m, dur, bright=1.25))
                buses["lead"].add(t, sig, gain=LEAD_G * 0.55)
                midi_events.append((t / SPB, d * 0.9, m, 74, 4))
        if sec == "outro" and kbar == 2:
            for k, m in enumerate([62, 66, 69, 73, 78, 81, 86, 81]):
                t = t_bar + k * SPB / 2.0
                dur = 0.6 * SPB
                sig = cached("lead", (m, round(dur, 3)), lambda: ep_note(m, dur, bright=1.2))
                buses["lead"].add(t, sig, gain=LEAD_G * 0.55, pan=0.25 if k % 2 == 0 else -0.25)
                midi_events.append((t / SPB, 0.5, m, 78, 4))

        # ---------------- drawbar organ (sustained chords)
        org_lvl = {"intro": 0.30, "verse1": 0.42, "verse2": 0.50, "pre": 0.52,
                   "chorus1": 0.62, "chorus2": 0.66, "outro": (0.58, 0.58, 0.55, 0.62)}[skey]
        if sec == "outro":
            org_lvl = org_lvl[kbar]
        dur = 4.0 * SPB * 0.98
        for i, m in enumerate(notes):
            sig = cached("organ", (m, round(dur, 3)), lambda: organ_note(m, dur))
            buses["organ"].add(t_bar, sig, gain=ORGAN_G * org_lvl * 0.55,
                               pan=-0.18 + 0.12 * i)
            midi_events.append((t_bar / SPB, 3.8, m, 72, 2))

        # ---------------- warm strings pad
        pad_lvl = {"intro": (0.55, 0.6, 0.65, 0.7), "verse1": (0.34,), "verse2": (0.42,),
                   "pre": (0.62, 0.68, 0.74, 0.82), "chorus1": (0.60,), "chorus2": (0.66,),
                   "outro": (0.62, 0.64, 0.58, 0.66)}[skey]
        pad_lvl = pad_lvl[kbar] if len(pad_lvl) > 1 else pad_lvl[0]
        high = [m + 12 for m in notes[:3]]
        key = (chord_name, "pad")
        sig = cached("pad", key, lambda: dsp.pad_chord(high, 4.0 * SPB, cutoff=2000.0))
        buses["pad"].add(t_bar, sig, gain=PAD_G * pad_lvl)

        # ---------------- electric piano lead melody
        mel = None
        mel_lvl = 0.0
        org_double = 0.0
        if sec == "verse1" and kbar == 0:
            mel, mel_lvl = VERSE_MEL, 0.66
        elif sec == "verse2" and kbar == 0:
            mel, mel_lvl, org_double = VERSE_MEL, 0.74, 0.30
        elif sec in ("pre1", "pre2") and kbar == 0:
            mel, mel_lvl = PRE_MEL, 0.72 if sec == "pre1" else 0.78
        elif sec == "chorus1" and kbar == 0:
            mel, mel_lvl = CHORUS_MEL, 0.86
        elif sec == "chorus2" and kbar == 0:
            mel, mel_lvl, org_double = CHORUS_MEL, 0.92, 0.34
        elif sec == "outro" and kbar == 0:
            mel, mel_lvl = OUTRO_MEL, 0.80
        elif sec == "outro" and kbar == 3:
            mel, mel_lvl, org_double = [FINAL_NOTE], 0.78, 0.28
        if mel is not None:
            for (b0, d, m) in mel:
                t = t_bar + b0 * SPB
                dur = max(0.15, d * SPB * 0.95)
                sig = cached("lead", (m, round(dur, 3)), lambda: ep_note(m, dur, bright=1.22))
                buses["lead"].add(t, sig, gain=LEAD_G * mel_lvl)
                midi_events.append((t / SPB, d * 0.9, m, 92, 4))
                if org_double > 0.0:
                    osig = cached("organ", (m, round(dur, 3)), lambda: organ_note(m, dur))
                    buses["organ"].add(t, osig, gain=ORGAN_G * org_double * 0.6, pan=0.12)
                    midi_events.append((t / SPB, d * 0.9, m, 78, 2))

        # ---------------- wordless backing vocal harmonies
        vox_job = None
        if sec == "verse1" and kbar >= 4:
            vox_job = ([notes[2], notes[3]], 4.0 * SPB * 0.98, "ooh", 0.30)
        elif sec == "verse2":
            vox_job = ([notes[1], notes[2], notes[3]], 4.0 * SPB * 0.98, "ooh", 0.38)
        elif skey == "pre":
            vox_job = ([notes[1], notes[2], notes[3]], 4.0 * SPB * 0.98, "ooh",
                       0.42 + 0.06 * kbar)
        elif sec == "chorus1":
            vox_job = ([notes[0], notes[1], notes[2], notes[3]], 4.0 * SPB * 0.98, "aah", 0.68)
        elif sec == "chorus2":
            vox_job = ([notes[0], notes[1], notes[2], notes[3]], 4.0 * SPB * 0.98, "aah", 0.78)
        elif sec == "outro":
            if kbar < 2:
                vox_job = ([notes[0], notes[1], notes[2], notes[3]], 4.0 * SPB * 0.98, "aah", 0.62)
            elif kbar == 2:
                vox_job = ([notes[0], notes[1], notes[2]], 4.0 * SPB * 1.10, "ooh", 0.55)
            else:
                vox_job = ([notes[0], notes[1], notes[2], notes[3]], 4.0 * SPB * 1.05, "aah", 0.66)
        if vox_job is not None:
            vnotes, vdur, vowel, vlvl = vox_job
            key = (chord_name, vowel, round(vdur, 3), len(vnotes))
            sig = cached("vox", key, lambda: vox_chord(vnotes, vdur, vowel))
            buses["vox"].add(t_bar, sig, gain=VOX_G * vlvl)
            for m in vnotes:
                midi_events.append((t_bar / SPB, vdur / SPB * 0.9, m, int(55 + 40 * vlvl), 5))

    # ---------------- soft cymbals / swells
    for sec_name, g in (("chorus1", 1.0), ("chorus2", 1.05), ("outro", 0.6)):
        buses["crash"].add(SEC_START[sec_name] * BAR, CRASH, gain=CRASH_G * g, pan=0.15)
        midi_events.append((SEC_START[sec_name] * 4.0, 0.5, 49, 80, 10))
    # soft swell into both choruses and the outro
    for start_bar, bars, g in ((SEC_START["chorus1"] - 1, 1, 0.10),
                               (SEC_START["chorus2"] - 1, 1, 0.12),
                               (SEC_START["outro"] - 1, 1, 0.08)):
        buses["fx"].add(start_bar * BAR, dsp.riser(bars * BAR, f_start=200.0, f_end=3200.0, seed=61), gain=g)

    # ================================================================ mixdown
    sc_soft = dsp.sidechain_curve(n, kick_hits, depth=0.28, release=0.20)
    sc_med = dsp.sidechain_curve(n, kick_hits, depth=0.42, release=0.16)

    kick_bus = dsp.soft_limit(buses["kick"].buf, ceiling=0.98, knee=0.9)
    snare_bus = dsp.hp(buses["snare"].buf, 110.0, 2)
    rim_bus = dsp.hp(buses["rim"].buf, 200.0, 2)
    hats_bus = dsp.hp(buses["hats"].buf, 350.0, 2)
    shaker_bus = dsp.hp(buses["shaker"].buf, 450.0, 2)
    tamb_bus = dsp.hp(buses["tamb"].buf, 500.0, 2)
    crash_bus = dsp.hp(buses["crash"].buf, 400.0, 2)

    bass_bus = dsp.lp(dsp.hp(buses["bass"].buf, 28.0, 2), 520.0, 2) * (0.62 + 0.38 * sc_med[:, None])

    # Rhodes tremolo / auto-pan (4.6 Hz) for warm movement
    trem = 4.6
    tt = np.arange(n) / SR
    lfo = 0.90 + 0.10 * np.sin(2.0 * np.pi * trem * tt)
    ep_bus = dsp.hp(buses["ep"].buf, 120.0, 2) * (0.76 + 0.24 * sc_soft[:, None])
    ep_bus[:, 0] *= lfo
    ep_bus[:, 1] *= 2.0 - lfo

    organ_bus = dsp.hp(buses["organ"].buf, 150.0, 2) * (0.80 + 0.20 * sc_soft[:, None])
    organ_bus = dsp.lp(organ_bus, 5200.0, 2)

    lead_bus = dsp.hp(buses["lead"].buf, 160.0, 2) * (0.82 + 0.18 * sc_soft[:, None])
    lead_bus = dsp.with_delay(lead_bus, 0.75 * SPB, feedback=0.22, mix=0.11, taps=4, damp=4500.0)

    pad_bus = dsp.hp(buses["pad"].buf, 150.0, 2) * (0.70 + 0.30 * sc_soft[:, None])

    vox_bus = dsp.hp(buses["vox"].buf, 170.0, 2) * (0.78 + 0.22 * sc_soft[:, None])
    vox_bus = dsp.lp(vox_bus, 6000.0, 2)

    fx_bus = buses["fx"].buf.copy()

    # warm hall reverb
    ir = dsp.make_ir(duration=2.8, decay=0.80, predelay=0.03, damp=4800.0)
    send = (0.30 * vox_bus + 0.18 * ep_bus + 0.12 * organ_bus + 0.20 * lead_bus
            + 0.16 * pad_bus + 0.12 * snare_bus + 0.08 * rim_bus + 0.16 * crash_bus
            + 0.07 * tamb_bus + 0.06 * fx_bus)
    reverb_bus = dsp.with_reverb(send, ir, mix=1.0) - send

    stems = {
        "kick": kick_bus, "snare": snare_bus, "rim": rim_bus, "hats": hats_bus,
        "shaker": shaker_bus, "tamb": tamb_bus, "crash": crash_bus, "bass": bass_bus,
        "ep": ep_bus, "organ": organ_bus, "lead": lead_bus, "pad": pad_bus,
        "vox": vox_bus, "fx": fx_bus, "reverb": reverb_bus,
    }
    mix = sum(stems.values())

    # ================================================================ master
    mix = dsp.hp(mix, 24.0, 2)
    _fade_in(mix, 0.02)
    _fade_out(mix, 1.8)
    rms = float(np.sqrt(np.mean(mix ** 2)))
    mix *= dsp.db(MASTER_RMS_DB) / max(rms, 1e-12)
    mix = dsp.soft_limit(mix, ceiling=dsp.db(CEILING_DB), knee=0.72)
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
        print(f"[CTRL-V] '{TRACK_NAME}' (slow soul) - {TOTAL_BARS} bars, "
              f"{stats['duration_s']:.2f} s, peak {stats['peak']:.3f}, rms {stats['rms']:.3f}")
    return {"wav": wav_path, "midi": mid_path, "stems_dir": stem_dir, "stats": stats}
