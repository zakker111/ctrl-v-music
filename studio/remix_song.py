"""CTRL-V remix tracks: new vocal songs built on our existing instrumental masters.

The base is the sum of the pre-master stems of an existing instrumental track
(songs/<BASE>_stems/*.wav, the same audio that is in the song masters).
On top of it this module adds:

  * new groove layers: a swung 16th shaker, tambourine, rim / cowbell and
    layered claps (the "more rhythm, more catchy" part),
  * a new natural (human-like) lead voice with new English lyrics,
  * vocal chops cut from the hook words,
  * a gentle glue compressor and a fresh master (WAV 24-bit in the caller).

Two tracks:
  * SEPPO THE GREAT      on the STO LITSA pop beat (124 BPM, G minor, 48 bars)
  * HISTORY OF THE BEAT  on the FEDORA REIVI FM-rock beat (140 BPM, E minor, 50 bars)
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf
from pedalboard import Compressor, Pedalboard

try:
    from scipy.signal import resample_poly
except Exception:                                     # pragma: no cover
    resample_poly = None

from . import dsp, pop, vocal
from .chip_song import Bus, _fade_in, _fade_out, _sample
from .dsp import SR
from .midi_export import write_midi

# ---------------------------------------------------------------- percussion

def shaker_hit(dur=0.06, seed=91):
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = dsp.bp(dsp.noise(n, seed), 5200.0, 12000.0, 2)
    env = np.exp(-t / 0.014)
    a = int(0.003 * SR)
    env[:a] *= np.linspace(0.0, 1.0, a) ** 1.4
    return dsp.normalize(dsp.fade_edges(x * env, 3.0), 0.9)


def tambourine_hit(dur=0.17, seed=93):
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = dsp.hp(dsp.noise(n, seed), 5500.0, 2)
    jingle = 0.55 + 0.45 * np.sin(2.0 * np.pi * 41.0 * t + 0.6) ** 2
    env = np.exp(-t / 0.045) * jingle
    a = int(0.002 * SR)
    env[:a] *= np.linspace(0.0, 1.0, a)
    return dsp.normalize(dsp.fade_edges(x * env, 4.0), 0.9)


def rim_hit(freq=1720.0, dur=0.07, seed=95):
    n = int(dur * SR)
    t = np.arange(n) / SR
    body = (np.sin(2.0 * np.pi * freq * t) * np.exp(-t / 0.011)
            + 0.55 * np.sin(2.0 * np.pi * freq * 1.47 * t) * np.exp(-t / 0.007))
    ns = dsp.bp(dsp.noise(n, seed), 1400.0, 6500.0, 2) * np.exp(-t / 0.009) * 0.7
    return dsp.normalize(dsp.fade_edges(body + ns, 2.0), 0.9)


def cowbell_hit(freq=545.0, dur=0.20, seed=97):
    n = int(dur * SR)
    t = np.arange(n) / SR
    body = (np.sign(np.sin(2.0 * np.pi * freq * t))
            + 0.8 * np.sign(np.sin(2.0 * np.pi * freq * 1.48 * t)))
    body = dsp.bp(body, 420.0, 5200.0, 2)
    env = np.exp(-t / 0.05)
    a = int(0.002 * SR)
    env[:a] *= np.linspace(0.0, 1.0, a)
    return dsp.normalize(dsp.fade_edges(body * env, 3.0), 0.8)


# ------------------------------------------------------------------- lyrics

LINES_SEPPO = {
    "S_H1": "Seppo is the Great, the master builder!",
    "S_H2": "Raise the wall and raise it higher!",
    "S_H3": "Every brick and every beat,",
    "S_H4": "Seppo built the sound, feel the heat!",
    "S_H5": "Seppo is the Great!",
    "S_V1": "First a stone and then a wall,",
    "S_V2": "first a spark and then a flame,",
    "S_V3": "first a wheel and then a road,",
    "S_V4": "first a drum and then a name.",
    "S_V5": "First a roof and then a town,",
    "S_V6": "first a wire, then a light,",
    "S_V7": "then a chip inside a box,",
    "S_V8": "then a thousand hands at night.",
    "S_V9": "Seppo drew it in the sand,",
    "S_V10": "Seppo built it hand by hand,",
    "S_V11": "now the whole world knows the plan:",
    "S_Q1": "Who built the wall?",
    "S_Q2": "Who built the beat?",
    "S_R1": "Seppo!",
    "S_G1": "One, two, three, go!",
}

LINES_HISTORY = {
    "H_A1": "In a cave, a hand on a stone,",
    "T1": "boom boom the first sound.",
    "H_A3": "Then a skin stretched on a log,",
    "H_A4": "drums across the ancient ground.",
    "H_A5": "Egypt marched, and Rome did too,",
    "H_A6": "every step a steady pound.",
    "H_A7": "Then a bell up in a tower,",
    "H_A8": "ringing out across the town.",
    "H_B1": "Then a wire and then a spark,",
    "H_B2": "dots and dashes flying down.",
    "H_B3": "Then a drum kit in a hall,",
    "H_B4": "swing and jazz and getting down.",
    "H_B5": "Then a chip inside a box,",
    "H_B6": "beep beep beep, a tiny sound.",
    "H_B7": "Then a rave out in the field,",
    "H_B8": "a hundred thousand on the ground.",
    "T7": "Boom boom bap, from stone to speaker!",
    "H_H2": "Turn it up, the beat gets louder!",
    "H_H3": "Every heart keeps the same old rhythm,",
    "H_H4": "From the cave to the crowd, feel the power!",
    "H_I1": "Boom, boom, bap!",
    "H_O1": "Seppo keeps the beat alive!",
    "H_P1": "Can you hear it?",
    "H_P2": "Can you feel it?",
    "H_G": "Here we go!",
}

# Chop patterns for one 16th-note bar (None = rest)
PAT2 = [0, 1, None, 0, None, 1, None, None, 0, 1, None, 0, None, 1, None, None]
PAT3 = [0, None, 1, 2, None, None, 0, None, None, 1, 2, None, 0, None, 1, None]


def _hook4(h1, h2, h3, h4):
    return [h1, h2, h3, h4, h1, h2, h3, h4]


SEPPO = dict(
    stem="CTRL-V_SEPPO_THE_GREAT",
    title="SEPPO THE GREAT",
    subtitle="Remix of the STO LITSA beat. Natural voice, new words.",
    base="CTRL-V_STO_LITSA",
    bpm=124,
    groove="pop",
    swing=0.045,
    sections=[("intro", 4), ("verse1", 8), ("pre", 4), ("chorus1", 8),
              ("post", 4), ("verse2", 8), ("chorus2", 8), ("outro", 4)],
    bang_bar=46,
    fade_bars=0.9,
    voice_pitch=1.0,
    gains=dict(vocal=1.12, chop=1.75, shaker=4.0, tamb=3.4, rim=4.2, clap=4.2),
    chop=dict(pid="S_R1", text="Seppo!", k=2, target=0.45, pattern=PAT2,
              bars={24: (1.0, None), 25: (1.0, None), 26: (1.0, None), 27: (1.0, None),
                    47: (0.78, range(0, 8))}),
    rms_db=-12.0,
    ceiling_db=-2.3,
    tp_db=-0.8,
    lines=LINES_SEPPO,
    placements=(
        [(3, 0, 3, "S_H5", 1.0)]
        + [(bar, 0, 3.5, pid, 1.0) for bar, pid in zip(range(4, 12),
           ["S_V1", "S_V2", "S_V3", "S_V4", "S_V5", "S_V6", "S_V7", "S_V8"])]
        + [(12, 0, 2, "S_Q1", 1.0), (12, 2, 1.5, "S_R1", 1.05),
           (13, 0, 2, "S_Q2", 1.0), (13, 2, 1.5, "S_R1", 1.05),
           (14, 0, 2, "S_Q1", 1.0), (14, 2, 1.5, "S_R1", 1.05),
           (15, 0, 4, "S_G1", 1.05)]
        + [(bar, 0, 4, pid, 1.0) for bar, pid in
           zip(range(16, 24), _hook4("S_H1", "S_H2", "S_H3", "S_H4"))]
        + [(bar, 0, 3.5, pid, 1.0) for bar, pid in zip(range(28, 36),
           ["S_V5", "S_V6", "S_V7", "S_V8", "S_V9", "S_V10", "S_V11", "S_H5"])]
        + [(bar, 0, 4, pid, 1.05) for bar, pid in
           zip(range(36, 44), _hook4("S_H1", "S_H2", "S_H3", "S_H4"))]
        + [(44, 0, 4, "S_H1", 1.0), (45, 0, 4, "S_H4", 1.0),
           (46, 0, 3, "S_H5", 1.15), (46, 3, 1.5, "S_R1", 1.1)]
    ),
)

HISTORY = dict(
    stem="CTRL-V_HISTORY_OF_THE_BEAT",
    title="HISTORY OF THE BEAT",
    subtitle="Remix of the FEDORA REIVI beat. Natural voice, new words.",
    base="CTRL-V_FEDORA_REIVI",
    bpm=140,
    groove="rock",
    swing=0.038,
    sections=[("intro", 4), ("verse1", 8), ("pre1", 4), ("hook1", 8),
              ("riff", 4), ("verse2", 8), ("hook2", 8), ("outro", 6)],
    bang_bar=47,
    fade_bars=1.4,
    voice_pitch=1.0,
    gains=dict(vocal=1.14, chop=1.75, shaker=4.0, tamb=3.4, rim=4.3, clap=4.3),
    chop=dict(pid="H_I1", text="Boom, boom, bap!", k=3, target=0.75, pattern=PAT3,
              bars={25: (1.0, None), 27: (1.0, None), 48: (0.78, range(0, 8))}),
    rms_db=-12.0,
    ceiling_db=-2.3,
    tp_db=-0.8,
    lines=LINES_HISTORY,
    placements=(
        [(3, 0, 2.5, "H_I1", 1.05)]
        + [(bar, 0, 4, pid, 1.0) for bar, pid in zip(range(4, 12),
           ["H_A1", "T1", "H_A3", "H_A4", "H_A5", "H_A6", "H_A7", "H_A8"])]
        + [(12, 0, 3, "H_P1", 1.0), (13, 0, 3, "H_P2", 1.0), (15, 0, 4, "H_G", 1.1)]
        + [(bar, 0, 4, pid, 1.0) for bar, pid in
           zip(range(16, 24), _hook4("T7", "H_H2", "H_H3", "H_H4"))]
        + [(bar, 0, 4, pid, 1.0) for bar, pid in
           zip(range(28, 36), ["H_B1", "H_B2", "H_B3", "H_B4", "H_B5", "H_B6", "H_B7", "H_B8"])]
        + [(bar, 0, 4, pid, 1.05) for bar, pid in
           zip(range(36, 44), _hook4("T7", "H_H2", "H_H3", "H_H4"))]
        + [(44, 0, 4, "T7", 1.0), (45, 0, 4, "H_H2", 1.0), (46, 0, 4, "H_H4", 1.0),
           (47, 0, 4, "H_O1", 1.15), (48, 0, 2.5, "H_I1", 1.0)]
    ),
)

SPECS = [SEPPO, HISTORY]


# ------------------------------------------------------------------ helpers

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


def _kick_hits(stem_dir, n):
    """Find the kick onsets in the base kick stem (used for gentle ducking)."""
    x, sr = sf.read(str(stem_dir / "kick.wav"))
    if x.ndim == 2:
        x = x.mean(axis=1)
    hop = int(0.01 * SR)
    m = min(n, len(x)) // hop
    env = np.sqrt(np.mean(x[: m * hop].reshape(m, hop) ** 2, axis=1))
    thr = 0.25 * float(env.max())
    hits, i, gap = [], 0, int(0.15 / 0.01)
    while i < m:
        if env[i] > thr:
            hits.append(i * hop)
            i += gap
        else:
            i += 1
    return hits


def _groove_layers(spec, n, spb, at):
    """Add the new percussion layers. Returns (buses, midi events)."""
    G = spec["gains"]
    swing, groove = spec["swing"], spec["groove"]
    lay = {k: Bus(n) for k in ("shaker", "tamb", "rim", "clap")}
    midi = []
    SH, TA = shaker_hit(), tambourine_hit()
    RI = rim_hit() if groove == "pop" else cowbell_hit()
    CL = dsp.clap(seed=27, tail=0.10)
    sh_vel = [0.95, 0.45, 0.62, 0.52, 0.82, 0.45, 0.62, 0.55,
              0.90, 0.45, 0.62, 0.52, 0.84, 0.48, 0.66, 0.58]
    bang = spec["bang_bar"]
    for bar in range(bang + 1):
        sec, kbar, _slen = at[bar]
        t_bar = bar * 4.0 * spb
        if groove == "pop":
            if sec == "intro":
                lv = dict(sh=0.42 if kbar >= 2 else 0.0, ta=0.0, ri=0.0, cl=0.0)
            elif sec in ("verse1", "verse2"):
                lv = dict(sh=0.55, ta=0.32, ri=0.44, cl=0.0)
            elif sec == "pre":
                lv = dict(sh=0.60 + 0.08 * kbar, ta=0.0, ri=0.42, cl=0.0)
            elif sec in ("chorus1", "post", "chorus2"):
                lv = dict(sh=0.78, ta=0.60, ri=0.44, cl=0.34)
            else:  # outro
                lv = dict(sh=0.72, ta=0.58, ri=0.38, cl=0.34)
        else:  # rock
            if sec == "intro":
                lv = dict(sh=0.42 if kbar >= 2 else 0.0, ta=0.0, ri=0.0, cl=0.0)
            elif sec in ("verse1", "verse2"):
                lv = dict(sh=0.52, ta=0.30, ri=0.0, cl=0.0)
            elif sec == "pre1":
                lv = dict(sh=0.60 + 0.06 * kbar, ta=0.36 if kbar >= 2 else 0.0, ri=0.0, cl=0.0)
            elif sec in ("hook1", "hook2"):
                lv = dict(sh=0.74, ta=0.58, ri=0.40, cl=0.30)
            elif sec == "riff":
                lv = dict(sh=0.72, ta=0.56, ri=0.46, cl=0.30)
            else:  # outro
                lv = dict(sh=0.68, ta=0.56, ri=0.30, cl=0.30)
        if bar == bang:
            lv = dict(sh=0.75, ta=0.55, ri=0.0, cl=0.32)

        # ---- shaker: swung 16ths
        if lv["sh"]:
            for s in range(16):
                t = t_bar + s * spb / 4.0 + (swing * spb if s % 2 else 0.0)
                v = sh_vel[s] * lv["sh"]
                lay["shaker"].add(t, SH, gain=G["shaker"] * v, pan=0.22 if s % 2 == 0 else -0.18)
                midi.append((t / spb, 0.08, 70, int(55 + 55 * v), 10))

        # ---- tambourine
        if lv["ta"]:
            steps = (2, 6, 10, 14) if groove == "pop" else (0, 2, 4, 6, 8, 10, 12, 14)
            for s in steps:
                v = lv["ta"] * (0.62 if (groove == "rock" and s % 4) else 1.0)
                t = t_bar + s * spb / 4.0
                lay["tamb"].add(t, TA, gain=G["tamb"] * v, pan=-0.26)
                midi.append((t / spb, 0.12, 54, int(60 + 45 * v), 10))

        # ---- rim (pop) / cowbell (rock)
        if lv["ri"]:
            if groove == "pop":
                steps = (3, 6, 11, 14) if sec in ("chorus1", "post", "chorus2", "outro") else (3, 11)
                g = 0.72
                note = 37
            else:
                steps = (2, 6, 10, 14)
                g = 0.85
                note = 56
            for s in steps:
                t = t_bar + s * spb / 4.0 + (swing * spb if s % 2 else 0.0)
                lay["rim"].add(t, RI, gain=G["rim"] * lv["ri"] * g, pan=0.30 if groove == "pop" else -0.22)
                midi.append((t / spb, 0.1, note, int(65 + 45 * lv["ri"] * g), 10))

        # ---- layered clap with a small flam (beats 2 and 4)
        if lv["cl"]:
            for s in (4, 12):
                t = t_bar + s * spb / 4.0
                lay["clap"].add(t, CL, gain=G["clap"] * lv["cl"] * 0.9, pan=0.0)
                lay["clap"].add(t + 0.014, CL, gain=G["clap"] * lv["cl"] * 0.42, pan=0.12)
                midi.append((t / spb, 0.15, 39, int(85 + 30 * lv["cl"]), 10))
    return lay, midi


def _vocal_track(spec, n, spb, verbose=True):
    """Render the new natural voice lines into one stereo bus (pre voice gain)."""
    bus = np.zeros((n, 2), dtype=np.float64)
    events = []
    lines = spec["lines"]
    for bar, beat, slot, pid, gain in spec["placements"]:
        t = (bar * 4.0 + beat) * spb
        target = slot * spb - 0.06
        y, info = vocal.render_text("en", lines[pid], target, pid,
                                    pitch=spec["voice_pitch"], human=True)
        i = _sample(t)
        j = min(n, i + len(y))
        if j > i:
            bus[i:j] += dsp.to_stereo(y) * gain
        events.append({"bar": bar, "beat": beat, "t": t, "slot": slot, "phrase": pid,
                       "text": lines[pid], "gain": gain, **info})
        if verbose:
            print(f"  vocal {pid:6s} bar {bar:2d} beat {beat:3.1f} slot {slot:4.2f}: "
                  f"{info['orig_s']:.2f}s -> {info['target_s']:.2f}s (tempo x{info['tempo']:.2f}) | {lines[pid]}")
    return bus, events


def _chop_bank(spec, spb):
    """Cut the hook word(s) into k short slices, one 16th note each."""
    c = spec["chop"]
    y, _info = vocal.render_text("en", c["text"], c["target"], c["pid"] + "_CHOP",
                                 pitch=spec["voice_pitch"], human=True)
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
             "Vocal lines (natural voice, 1.0 pitch):", ""]
    for e in sorted(events, key=lambda x: x["t"]):
        mm = int(e["t"] // 60)
        ss = e["t"] - mm * 60
        lines.append(f"[bar {e['bar']:02d} | {mm:02d}:{ss:05.2f}] {e['text']}")
    return "\n".join(lines) + "\n"


_GLUE = Pedalboard([Compressor(threshold_db=-14.0, ratio=2.0, attack_ms=20.0, release_ms=160.0)])


def _glue(mix):
    out = _GLUE(mix.astype(np.float32), SR)
    out = np.asarray(out, dtype=np.float64)
    if out.ndim == 1:
        out = np.stack([out, out], axis=1)
    return out


def _rms_db(x):
    return 20.0 * np.log10(max(float(np.sqrt(np.mean(x ** 2))), 1e-12))


def _true_peak_trim(x, target_db=-1.0):
    """Scale the mix down if its 4x-oversampled (inter-sample) peak is too hot."""
    tp = float(np.max(np.abs(x)))
    if resample_poly is not None:
        tp = max(tp, float(np.max(np.abs(resample_poly(x, 4, 1, axis=0)))))
    lim = dsp.db(target_db)
    if tp > lim:
        x = x * (lim / tp)
        tp = lim
    return x, tp


# -------------------------------------------------------------------- build

def build_remix(spec, out_dir="songs", write_stems=True, verbose=True):
    """Render one remix track. Returns a dict with file paths and stats."""
    G = spec["gains"]
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    spb = 60.0 / spec["bpm"]
    bar_s = 4.0 * spb
    bars = sum(l for _, l in spec["sections"])
    spec["bars"] = bars
    at = _section_map(spec)
    n = _sample(bars * bar_s)
    stem_dir_base = out_dir / f"{spec['base']}_stems"
    stem_files = sorted(stem_dir_base.glob("*.wav"))
    if not stem_files:
        raise FileNotFoundError(f"base stems not found: {stem_dir_base}")

    # ---- base: the existing instrumental master = sum of its pre-master stems
    base = np.zeros((n, 2), dtype=np.float64)
    for f in stem_files:
        x, sr = sf.read(str(f))
        if sr != SR:
            raise RuntimeError(f"unexpected sample rate {sr} in {f}")
        if x.ndim == 1:
            x = np.stack([x, x], axis=1)
        m = min(n, len(x))
        base[:m] += x[:m]
    kick_hits = _kick_hits(stem_dir_base, n)
    sc_soft = dsp.sidechain_curve(n, kick_hits, depth=0.40, release=0.15)

    # ---- new groove layers
    lay, midi = _groove_layers(spec, n, spb, at)
    shaker_bus = dsp.hp(lay["shaker"].buf, 3200.0, 2)
    tamb_bus = dsp.hp(lay["tamb"].buf, 2600.0, 2)
    rim_bus = dsp.hp(lay["rim"].buf, 420.0, 2)
    clap_bus = dsp.hp(lay["clap"].buf, 350.0, 2)

    # ---- new voice + chops
    vocal_raw, v_events = _vocal_track(spec, n, spb, verbose=verbose)
    chops = _chop_bank(spec, spb)
    c = spec["chop"]
    chop_raw = np.zeros((n, 2), dtype=np.float64)
    for bar, (lvl, steps) in c["bars"].items():
        for s in (range(16) if steps is None else steps):
            idx = c["pattern"][s]
            if idx is None:
                continue
            t = bar * bar_s + s * spb / 4.0
            g = 1.0 if s % 4 == 0 else 0.84
            chop_raw[_sample(t): _sample(t) + len(chops[idx])] += (
                dsp.to_stereo(chops[idx], 0.32 if s % 2 == 0 else -0.32) * G["chop"] * lvl * g)

    vocal_bus = vocal_raw * G["vocal"] * (0.62 + 0.38 * sc_soft[:, None])
    vocal_bus = dsp.with_delay(vocal_bus, 0.75 * spb, feedback=0.30, mix=0.17, taps=5, damp=5200.0)
    chop_bus = chop_raw * (0.60 + 0.40 * sc_soft[:, None])
    chop_bus = dsp.with_delay(chop_bus, 0.5 * spb, feedback=0.28, mix=0.18, taps=5, damp=5200.0)

    # ---- reverb send for the new parts only
    ir = dsp.make_ir(duration=2.0, decay=0.45, damp=6000.0)
    send = (0.06 * shaker_bus + 0.14 * tamb_bus + 0.10 * clap_bus + 0.10 * rim_bus
            + 0.20 * vocal_bus + 0.12 * chop_bus)
    reverb_bus = dsp.with_reverb(send, ir, mix=1.0) - send

    mix = (base + shaker_bus + tamb_bus + rim_bus + clap_bus
           + vocal_bus + chop_bus + reverb_bus)
    mix = _glue(mix)
    mix = dsp.hp(mix, 30.0, 2)
    _fade_in(mix, 0.03)
    _fade_out(mix, spec["fade_bars"] * bar_s)
    mix *= dsp.db(spec["rms_db"]) / max(float(np.sqrt(np.mean(mix ** 2))), 1e-12)
    mix = dsp.soft_limit(mix, ceiling=dsp.db(spec["ceiling_db"]), knee=0.70)
    mix, tp = _true_peak_trim(mix, spec.get("tp_db", -1.0))

    # ---- write files
    out_dir = Path(out_dir)
    wav_path = out_dir / f"{spec['stem']}.wav"
    sf.write(str(wav_path), mix.astype(np.float32), SR, subtype="PCM_24")

    mid_path = out_dir / f"{spec['stem']}.mid"
    write_midi(mid_path, midi, bpm=spec["bpm"])

    acap = vocal_raw * G["vocal"] + chop_raw
    vpk = float(np.max(np.abs(acap)))
    vocals_path = out_dir / f"{spec['stem']}_vocals.wav"
    sf.write(str(vocals_path), (acap / vpk * 0.9 if vpk > 0.9 else acap).astype(np.float32),
             SR, subtype="PCM_24")
    lyrics_path = out_dir / f"{spec['stem']}_lyrics.txt"
    lyrics_path.write_text(_lyrics_text(spec, v_events), encoding="utf-8")

    stems = {"base": base, "shaker": shaker_bus, "tambourine": tamb_bus, "rim": rim_bus,
             "clap": clap_bus, "vocal": vocal_bus, "chop": chop_bus, "reverb": reverb_bus}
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
             "stems": {k: _rms_db(v) for k, v in stems.items()}}
    if verbose:
        print(f"[CTRL-V] remix '{spec['title']}' - {bars} bars, {stats['duration_s']:.2f} s, "
              f"peak {stats['peak']:.3f}, rms {_rms_db(mix):.1f} dBFS")
        for k, v in stats["stems"].items():
            print(f"    {k:11s} {v:6.1f} dBFS RMS")
    return {"wav": wav_path, "midi": mid_path, "stems_dir": stem_dir,
            "vocals": vocals_path, "lyrics": lyrics_path, "stats": stats}


def build_seppo(out_dir="songs", write_stems=True, verbose=True):
    return build_remix(SEPPO, out_dir=out_dir, write_stems=write_stems, verbose=verbose)


def build_history(out_dir="songs", write_stems=True, verbose=True):
    return build_remix(HISTORY, out_dir=out_dir, write_stems=write_stems, verbose=verbose)
