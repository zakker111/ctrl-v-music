"""CTRL-V pop / dance track: "100ЛИЦЯ (STO LITSA)".

A short, catchy, danceable TikTok-style pop song: 124 BPM, G minor,
four-on-the-floor kick, offbeat open hats, pumping offbeat bass, supersaw pluck
stabs and lead hook, pad, chip bells (the CTRL-V signature), vocal chops and
the female robot voice singing new English lyrics on the hook "Sto litsa!"
(100лиця = "a hundred faces" / everyone).

Lyric ideas (free rewrite of the given text): one own ambition picked from
your own head, not from the hype; "100лиця = everyone"; compare two things
slow and clean, learn one small real way, one real choice.
Ends in a big final bang: bar 46 (89.03 s), then a ring-out fade.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from . import chip, dsp, pop, vocal
from .chip_song import Bus, _fade_in, _fade_out, _sample
from .dsp import SR
from .midi_export import write_midi

TITLE = "100ЛИЦЯ (STO LITSA)"
STEM = "CTRL-V_STO_LITSA"
BPM = 124
SPB = 60.0 / BPM
BAR = 4.0 * SPB
SECTIONS = [("intro", 4), ("verse1", 8), ("pre", 4), ("chorus1", 8), ("post", 4),
            ("verse2", 8), ("chorus2", 8), ("outro", 4)]
BARS = sum(l for _, l in SECTIONS)                # 48 bars = 92.90 s
START, AT = {}, {}
_b = 0
for _n, _l in SECTIONS:
    START[_n] = _b
    for _i in range(_l):
        AT[_b + _i] = (_n, _i, _l)
    _b += _l
assert _b == BARS

# G minor: i - VI - III - VII (Gm - Eb - Bb - F), D major as the V lift in the pre
CHORDS = {
    "Gm": {"root": 43, "third": 3, "tri": [67, 70, 74]},   # G2  | G4 Bb4 D5
    "Eb": {"root": 39, "third": 4, "tri": [63, 67, 70]},   # Eb2 | Eb4 G4 Bb4
    "Bb": {"root": 34, "third": 4, "tri": [70, 74, 77]},   # Bb1 | Bb4 D5 F5
    "F":  {"root": 41, "third": 4, "tri": [65, 69, 72]},   # F2  | F4 A4 C5
    "D":  {"root": 38, "third": 4, "tri": [66, 69, 74]},   # D2  | F#4 A4 D5 (V)
}
PROG = {
    "intro":   ["Gm", "Gm", "Eb", "F"],
    "verse":   ["Gm", "Eb", "Bb", "F", "Gm", "Eb", "Bb", "F"],
    "pre":     ["Eb", "F", "D", "D"],
    "chorus":  ["Gm", "Eb", "Bb", "F", "Gm", "Eb", "Bb", "F"],
    "post":    ["Gm", "Eb", "Bb", "F"],
    "outro":   ["Gm", "Eb", "Gm", "Gm"],
}


def _prog(sec):
    return PROG[sec[:-1]] if sec[-1].isdigit() and sec[:-1] in PROG else PROG[sec]


# Lead hook motif: one bar per chord
HOOK = {
    "Gm": [(0, 0.5, 74), (0.5, 0.5, 74), (1, 0.5, 70), (1.5, 0.5, 74), (2, 1, 79), (3, 0.5, 77), (3.5, 0.5, 74)],
    "Eb": [(0, 0.5, 75), (0.5, 0.5, 75), (1, 0.5, 70), (1.5, 0.5, 75), (2, 1, 79), (3, 1, 75)],
    "Bb": [(0, 0.5, 77), (0.5, 0.5, 77), (1, 0.5, 74), (1.5, 0.5, 77), (2, 1, 82), (3, 0.5, 81), (3.5, 0.5, 77)],
    "F":  [(0, 1, 72), (1, 0.5, 74), (1.5, 0.5, 77), (2, 1, 81), (3, 1, 77)],
}
BELL_IDX = [0, 1, 2, 3, 2, 1, 2, 1]

# Bass steps in 16ths: (step, semitone offset, length in 16ths)
BASS_MAIN = [(0, 0, 1.2), (2, 0, 2.4), (4, 0, 1.2), (6, 0, 2.4),
             (8, 0, 1.2), (10, 0, 2.4), (12, 0, 1.2), (14, 12, 2.4)]
BASS_VERSE = [(0, 0, 1.6), (2, 0, 1.9), (4, 0, 1.6), (6, 0, 1.9),
              (8, 0, 1.6), (10, 0, 1.9), (12, 0, 1.6), (14, 0, 1.9), (15, 12, 1.0)]
PLUCK_RHYTHM = [(2, 1.0), (3, 0.62), (6, 1.0), (10, 1.0), (11, 0.62), (14, 1.0)]

# Lyrics: id -> (text for the TTS voice, text shown in the lyric sheet)
LINES = {
    "S1": ("I had one ambition,", "I had one ambition,"),
    "S2": ("I picked it myself", "I picked it myself"),
    "S3": ("Not from the hype, not from the crowd,", "Not from the hype, not from the crowd,"),
    "S4": ("I picked it from my own head", "I picked it from my own head"),
    "S5": ("Sto litsa!", "100лиця!"),
    "S6": ("Everyone!", "Everyone!"),
    "S7": ("Sto litsa! Everyone!", "100лиця! Everyone!"),
    "S8": ("One hundred faces in the sun!", "One hundred faces in the sun!"),
    "S9": ("Hands up, everyone!", "Hands up, everyone!"),
    "S10": ("Look at me now, we've just begun!", "Look at me now, we've just begun!"),
    "S11": ("Two things on the table,", "Two things on the table,"),
    "S12": ("Don't trust the hype,", "Don't trust the hype,"),
    "S13": ("Compare them slow, compare them clean,", "Compare them slow, compare them clean,"),
    "S14": ("Learn one small, real way", "Learn one small, real way"),
    "S15": ("One real choice", "One real choice"),
    "S16": ("One, two, three, go!", "One, two, three, go!"),
}
VOICE_PITCH = 1.10       # brighter pop voice than the techno track (0.95)
RING_HZ = 98.0           # G2, the key of this track
CHOP_HZ = 98.0

# (bar, beat, slot_beats, phrase_id, gain)
VOCALS = [
    # intro call
    (3, 0, 4, "S7", 0.95),
    # verse 1: the ambition
    (4, 0, 3.5, "S1", 1.0), (5, 0, 3.25, "S2", 1.0), (6, 0, 4, "S3", 1.0), (7, 0, 3.5, "S4", 1.0),
    (8, 0, 3.5, "S1", 1.0), (9, 0, 3.25, "S2", 1.0), (10, 0, 4, "S3", 1.0), (11, 0, 3.5, "S4", 1.0),
    # pre: call-and-answer build
    (12, 0, 2, "S5", 1.0), (12, 2, 2, "S6", 1.0),
    (13, 0, 2, "S5", 1.0), (13, 2, 2, "S6", 1.0),
    (15, 0, 4, "S16", 1.0),
    # chorus 1
    (16, 0, 4, "S7", 1.0), (17, 0, 4, "S8", 1.0), (18, 0, 3.5, "S9", 1.0), (19, 0, 4, "S10", 1.0),
    (20, 0, 4, "S7", 1.0), (21, 0, 4, "S8", 1.0), (22, 0, 3.5, "S9", 1.0), (23, 0, 4, "S10", 1.0),
    # verse 2: compare two things, do not trust the hype
    (28, 0, 3.5, "S11", 1.0), (29, 0, 3.5, "S12", 1.0), (30, 0, 4, "S13", 1.0), (31, 0, 4, "S14", 1.0),
    (32, 0, 3.5, "S11", 1.0), (33, 0, 3.5, "S12", 1.0), (34, 0, 4, "S13", 1.0),
    (35, 0, 2, "S15", 1.0), (35, 2, 2, "S6", 1.0),
    # chorus 2
    (36, 0, 4, "S7", 1.0), (37, 0, 4, "S8", 1.0), (38, 0, 3.5, "S9", 1.0), (39, 0, 4, "S10", 1.0),
    (40, 0, 4, "S7", 1.0), (41, 0, 4, "S8", 1.0), (42, 0, 3.5, "S9", 1.0), (43, 0, 4, "S10", 1.0),
    # outro and the final bang
    (44, 0, 4, "S7", 1.0), (45, 0, 4, "S8", 1.0), (46, 0, 4, "S7", 1.15),
]

# Vocal chops: bar -> (level, steps or None for all 16 steps)
CHOP_PATTERN = [0, None, 1, 2, None, None, 0, None, None, 1, 2, None, 0, None, 1, None]
CHOP_BARS = {1: (1.0, None), 14: (0.62, None),
             24: (1.0, None), 25: (1.0, None), 26: (1.0, None), 27: (1.0, None),
             46: (0.85, range(12, 16)), 47: (0.75, range(0, 8))}

GAINS = dict(kick=0.88, clap=0.95, hat=0.85, open=0.62, toms=0.72, crash=0.62, boom=1.05,
             bass=0.64, pluck=0.72, hook=0.72, pad=0.42, bell=0.32, fx=0.30,
             vocal=1.05, chop=0.95)


def _vocal_track(n, spb, verbose=True):
    """Render the English robot voice lines into one stereo bus (pre voice gain)."""
    bus = np.zeros((n, 2), dtype=np.float64)
    events = []
    for bar, beat, slot, pid, gain in VOCALS:
        t = (bar * 4.0 + beat) * spb
        target = slot * spb - 0.06
        y, info = vocal.render_text("en", LINES[pid][0], target, f"TPOP_{pid}",
                                    pitch=VOICE_PITCH, ring_freq=RING_HZ)
        i = _sample(t)
        j = min(n, i + len(y))
        if j > i:
            bus[i:j] += dsp.to_stereo(y) * gain
        events.append({"bar": bar, "beat": beat, "t": t, "slot": slot, "phrase": pid,
                       "text": LINES[pid][1], "gain": gain, **info})
        if verbose:
            print(f"  vocal {pid:3s} bar {bar:2d} beat {beat:3.1f} slot {slot:4.2f}: "
                  f"{info['orig_s']:.2f}s -> {info['target_s']:.2f}s (tempo x{info['tempo']:.2f}) | {LINES[pid][1]}")
    return bus, events


def _chop_bank(spb):
    """Chop the phrase 'Sto litsa!' into 3 short, brighter slices (one 16th each)."""
    y, _info = vocal.render_text("en", LINES["S5"][0], 0.60, "TPOP_S5_CHOP",
                                 pitch=VOICE_PITCH, ring_freq=CHOP_HZ)
    slices = pop.chop(y, 3)
    step_s = spb / 4.0 * 1.06
    out = []
    for s in slices:
        m = max(256, int(step_s * SR))
        z = np.interp(np.linspace(0, len(s) - 1, m), np.arange(len(s)), s)
        out.append(dsp.fade_edges(dsp.normalize(z, 0.9), 4.0))
    return out


def _lyrics_text(title, events):
    lines = [f"CTRL-V - {title} / vocal lines (English robot voice; "
             f"\"Sto litsa\" = 100лиця)", ""]
    for e in sorted(events, key=lambda x: x["t"]):
        mm = int(e["t"] // 60)
        ss = e["t"] - mm * 60
        lines.append(f"[bar {e['bar']:02d} | {mm:02d}:{ss:05.2f}] {e['text']}")
    return "\n".join(lines) + "\n"


def build_sto_litsa(out_dir="songs", write_stems=True, verbose=True, with_vocals=True):
    """Render the full track. Returns a dict with file paths and stats."""
    G = GAINS
    spb, bar_s = SPB, BAR
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    n = _sample(BARS * bar_s)
    names = ["kick", "clap", "hats", "toms", "crash", "bass", "pluck", "hook",
             "pad", "bells", "fx", "vocal", "chop"]
    buses = {k: Bus(n) for k in names}
    kick_hits = []
    midi = []

    KICK = pop.dance_kick()
    CLAP = pop.clap_snare()
    SNARE = chip.snare()
    HAT = dsp.hat()
    OHAT = dsp.open_hat()
    CRASH = pop.crash()
    BOOM = pop.boom()
    IMPACT = dsp.impact()
    TOM = {"hi": chip.tom(165.0), "mid": chip.tom(125.0), "lo": chip.tom(92.0)}
    bass_cache, pluck_cache, hook_cache, pad_cache, bell_cache = {}, {}, {}, {}, {}

    for bar in range(BARS):
        sec, kbar, slen = AT[bar]
        t_bar = bar * bar_s
        cname = _prog(sec)[kbar]
        ch = CHORDS[cname]
        root, tri, third = ch["root"], ch["tri"], ch["third"]
        bang = (sec == "outro" and kbar == 2)
        tail = (sec == "outro" and kbar == 3)

        # ---------- kick: four on the floor
        if sec == "outro":
            steps = [0, 4, 8, 12] if kbar < 2 else ([0, 8] if bang else [])
        elif tail:
            steps = []
        else:
            steps = [0, 4, 8, 12]
        for s in steps:
            t = t_bar + s * spb / 4.0
            buses["kick"].add(t, KICK, gain=G["kick"])
            kick_hits.append(_sample(t))
            midi.append((t / spb, 0.2, 36, 112, 10))

        # ---------- clap on 2 and 4 (+ snare roll into the chorus)
        claps = []
        if sec == "outro":
            claps = [(4, 1.0), (12, 1.0)] if kbar < 2 else ([(0, 1.10)] if bang else [])
        elif not tail:
            claps = [(4, 1.0), (12, 1.0)]
            if sec == "intro" and kbar < 2:
                claps = [(4, 0.85), (12, 0.85)]
        for s, g in claps:
            t = t_bar + s * spb / 4.0
            buses["clap"].add(t, CLAP, gain=G["clap"] * g)
            midi.append((t / spb, 0.15, 39, 108, 10))
        if sec == "pre" and kbar == 3:
            # 16th snare roll from beat 3 to the drop
            for k, s in enumerate(range(8, 16)):
                g = 0.40 + 0.55 * k / 7.0
                t = t_bar + s * spb / 4.0
                buses["clap"].add(t, SNARE, gain=G["clap"] * g * 0.8)
                midi.append((t / spb, 0.1, 38, int(70 + 45 * k / 7.0), 10))

        # ---------- hats: 16th closed hats + offbeat open hats
        if not (tail or bang):
            closed, open_lvl = None, 0.0
            if sec == "intro":
                closed, open_lvl = (0.80, 0.55) if kbar < 2 else (1.0, 0.8)
            elif sec in ("verse1", "verse2"):
                closed, open_lvl = 0.95, 0.82
            elif sec == "pre":
                closed, open_lvl = 0.9, (0.8 if kbar < 3 else 0.0)
            elif sec in ("chorus1", "post", "chorus2"):
                closed, open_lvl = 1.0, 1.0
            elif sec == "outro":
                closed, open_lvl = 1.0, 1.0
            if closed:
                for s in range(16):
                    if open_lvl and s % 4 == 2:
                        continue
                    if s % 4 == 2:
                        vel = 0.85
                    elif s % 2 == 0:
                        vel = 0.50
                    else:
                        vel = 0.34
                    t = t_bar + s * spb / 4.0
                    buses["hats"].add(t, HAT, gain=G["hat"] * closed * vel,
                                      pan=0.3 if s % 2 == 0 else -0.3)
                    midi.append((t / spb, 0.1, 42, int(55 + 60 * vel * closed), 10))
            if open_lvl:
                for b in range(4):
                    t = t_bar + (b + 0.5) * spb
                    buses["hats"].add(t, OHAT, gain=G["open"] * open_lvl, pan=-0.12)
                    midi.append((t / spb, 0.2, 46, 100, 10))

        # ---------- bass
        if bang:
            bsteps = [(0, 0, 14)]
        elif tail or (sec == "intro" and kbar < 2) or (sec == "pre" and kbar == 3):
            bsteps = []
        elif sec in ("verse1", "verse2"):
            bsteps = BASS_VERSE
        else:
            bsteps = BASS_MAIN
        for s, off, length in bsteps:
            t = t_bar + s * spb / 4.0
            dur = max(0.07, length * spb / 4.0 * 0.9)
            note = root + off
            key = (note, round(dur, 4))
            if key not in bass_cache:
                bass_cache[key] = pop.pump_bass(note, dur)
            g = 1.1 if bang else (1.0 if s in (0, 8) else 0.88)
            buses["bass"].add(t, bass_cache[key], gain=G["bass"] * g)
            midi.append((t / spb, length * 0.22, note, 104, 1))

        # ---------- pluck chords (offbeat stabs)
        pdur = 0.42 * spb
        plucks = []
        if bang:
            plucks, pdur = [(0, 1.30), (8, 0.95)], 3.6 * spb
        elif tail:
            plucks = []
        elif sec == "intro":
            if kbar < 2:
                plucks, pdur = [(0, 0.85), (8, 0.85)], 0.8 * spb
            else:
                plucks = [(s, g * 0.9) for s, g in PLUCK_RHYTHM]
        elif sec in ("verse1", "verse2"):
            plucks = [(s, 0.82) for s in (2, 6, 10, 14)]
        elif sec == "pre":
            if kbar < 2:
                plucks = [(s, 0.72) for s in (2, 6, 10, 14)]
            else:
                plucks = [(s, 0.82 if kbar == 2 else 0.88) for s in range(0, 16, 2)]
        elif sec in ("chorus1", "post", "chorus2", "outro"):
            plucks = PLUCK_RHYTHM
        for s, g in plucks:
            t = t_bar + s * spb / 4.0
            key = (cname, int(round(pdur * 1000)))
            if key not in pluck_cache:
                pluck_cache[key] = pop.chord_pluck(tri, pdur)
            buses["pluck"].add(t, pluck_cache[key], gain=G["pluck"] * g,
                               pan=0.12 if s % 4 == 2 else -0.12)
            for m in tri:
                midi.append((t / spb, 0.4, m, 88, 2))

        # ---------- supersaw pad
        pad_lvl = 0.0
        if sec == "intro" and kbar >= 2:
            pad_lvl = 0.6
        elif sec in ("verse1", "verse2"):
            pad_lvl = 0.68
        elif sec == "pre":
            pad_lvl = 0.65 if kbar < 2 else 0.85
        elif sec in ("chorus1", "post", "chorus2"):
            pad_lvl = 0.88
        elif sec == "outro" and kbar < 2:
            pad_lvl = 0.9
        if bang:
            pad_lvl = 1.1
        if tail:
            pad_lvl = 0.0
        if pad_lvl:
            key = ("bang", cname) if bang else cname
            if key not in pad_cache:
                pad_cache[key] = (pop.pad_saw(tri, 4.0 * spb, release=1.8) if bang
                                  else pop.pad_saw(tri, 4.0 * spb))
            buses["pad"].add(t_bar, pad_cache[key], gain=G["pad"] * pad_lvl)
            for m in tri:
                midi.append((t_bar / spb, 3.8, m, 78, 2))

        # ---------- chip bells arp (the CTRL-V signature)
        bell_lvl = 0.0
        if sec == "intro":
            bell_lvl = 0.8
        elif sec in ("verse1", "verse2"):
            bell_lvl = 0.35
        elif sec == "pre" and kbar >= 2:
            bell_lvl = 0.55
        elif sec in ("chorus1", "chorus2"):
            bell_lvl = 0.45
        elif sec == "post":
            bell_lvl = 0.8
        elif sec == "outro" and kbar < 2:
            bell_lvl = 0.7
        tones = [tri[0] + 12, tri[1] + 12, tri[2] + 12, tri[0] + 24]
        if bang:
            tones = [79, 82, 86, 91]            # G5 Bb5 D6 G6
            bell_lvl = 0.95
        if tail:
            bell_lvl = 0.0
        if bell_lvl:
            for k, s in enumerate(range(0, 16, 2)):
                m = tones[BELL_IDX[k]]
                t = t_bar + s * spb / 4.0
                if m not in bell_cache:
                    bell_cache[m] = chip.bell_note(m, 0.6)
                vel = 0.85 if k in (0, 4) else 0.6
                buses["bells"].add(t, bell_cache[m], gain=G["bell"] * bell_lvl * vel,
                                   pan=0.45 if k % 2 == 0 else -0.45)
                midi.append((t / spb, 0.5, m, 90, 3))

        # ---------- lead hook (supersaw pluck)
        hook_lvl, oct_layer = 0.0, 0.0
        if sec == "intro":
            hook_lvl = 0.9
        elif sec == "chorus1":
            hook_lvl = 0.95
        elif sec in ("post", "chorus2"):
            hook_lvl, oct_layer = 1.0, 0.5
        elif sec == "outro" and kbar < 2:
            hook_lvl, oct_layer = 0.95, 0.5
        if bang:
            for m, gg in ((79, 1.15), (91, 0.55)):
                dur = 3.6 * spb
                key = (m, round(dur, 3))
                if key not in hook_cache:
                    hook_cache[key] = pop.pluck(m, dur, cutoff=4300.0)
                buses["hook"].add(t_bar, hook_cache[key], gain=G["hook"] * gg)
            midi.append((t_bar / spb, 3.6, 79, 110, 4))
            midi.append((t_bar / spb, 3.6, 91, 96, 4))
            midi.append((t_bar / spb, 0.2, 49, 112, 10))
        elif hook_lvl and not tail:
            for (b0, d, m) in HOOK[cname]:
                t = t_bar + b0 * spb
                dur = max(0.09, d * spb * 0.86)
                key = (m, round(dur, 3))
                if key not in hook_cache:
                    hook_cache[key] = pop.pluck(m, dur, cutoff=4300.0)
                buses["hook"].add(t, hook_cache[key], gain=G["hook"] * hook_lvl, pan=0.08)
                midi.append((t / spb, d * 0.85, m, 106, 4))
                if oct_layer:
                    key2 = (m + 12, round(dur, 3))
                    if key2 not in hook_cache:
                        hook_cache[key2] = pop.pluck(m + 12, dur, cutoff=4300.0)
                    buses["hook"].add(t, hook_cache[key2],
                                      gain=G["hook"] * hook_lvl * oct_layer, pan=-0.08)

    # ---------- tom fills
    fills = [
        (23, [(12, "mid", 0.85), (14, "hi", 0.9), (15, "lo", 0.95)]),
        (35, [(10, "hi", 0.8), (12, "mid", 0.9), (14, "lo", 1.0)]),
        (43, [(12, "hi", 0.8), (13, "hi", 0.85), (14, "mid", 0.9), (15, "lo", 1.0)]),
        (45, [(10, "hi", 0.8), (12, "hi", 0.85), (13, "mid", 0.9), (14, "mid", 0.95), (15, "lo", 1.0)]),
    ]
    for bar_idx, hits in fills:
        for s, key, g in hits:
            t = bar_idx * bar_s + s * spb / 4.0
            buses["toms"].add(t, TOM[key], gain=G["toms"] * g)
            midi.append((t / spb, 0.2, {"hi": 50, "mid": 47, "lo": 45}[key], int(85 + 15 * g), 10))

    # ---------- crashes
    for b_idx, g in ((0, 0.5), (2, 0.7), (4, 0.85), (16, 1.0), (24, 0.88), (28, 0.85),
                     (36, 1.0), (44, 0.9), (46, 1.35)):
        t = b_idx * bar_s
        buses["crash"].add(t, CRASH, gain=G["crash"] * g)
        if b_idx != 46:
            midi.append((t / spb, 0.5, 49, 96, 10))

    # ---------- risers, impacts, boom
    for b0, nb, g in ((2, 2, 0.20), (14, 2, 0.42), (34, 2, 0.40), (44, 2, 0.42)):
        buses["fx"].add(b0 * bar_s, dsp.riser(nb * bar_s), gain=g)
    for b0, g in ((16, 0.36), (24, 0.26), (36, 0.40), (44, 0.26), (46, 0.45)):
        buses["fx"].add(b0 * bar_s, IMPACT, gain=g)
    bang_t = 46 * bar_s
    buses["fx"].add(bang_t, BOOM, gain=G["boom"])
    midi.append((bang_t / spb, 2.0, 36, 120, 10))

    # ---------- vocal chops ("sto - li - tsa") and the robot voice (optional)
    if with_vocals:
        chops = _chop_bank(spb)
        for bar, (lvl, steps) in CHOP_BARS.items():
            for s in (range(16) if steps is None else steps):
                idx = CHOP_PATTERN[s]
                if idx is None:
                    continue
                t = bar * bar_s + s * spb / 4.0
                g = 1.0 if s % 4 == 0 else 0.84
                buses["chop"].add(t, chops[idx], gain=G["chop"] * lvl * g,
                                  pan=0.32 if s % 2 == 0 else -0.32)
        vocal_raw, v_events = _vocal_track(n, spb, verbose=verbose)
    else:
        vocal_raw, v_events = np.zeros((n, 2), dtype=np.float64), []

    # ================================================================ mixdown
    sc_hard = dsp.sidechain_curve(n, kick_hits, depth=0.80, release=0.12)
    sc_soft = dsp.sidechain_curve(n, kick_hits, depth=0.42, release=0.15)

    kick_bus = dsp.soft_limit(buses["kick"].buf, ceiling=0.98, knee=0.9)
    clap_bus = dsp.hp(buses["clap"].buf, 150.0, 2)
    hats_bus = dsp.hp(buses["hats"].buf, 350.0, 2)
    toms_bus = dsp.hp(buses["toms"].buf, 70.0, 2)
    crash_bus = dsp.hp(buses["crash"].buf, 300.0, 2)

    bass_bus = dsp.hp(buses["bass"].buf, 32.0, 2) * sc_hard[:, None]

    pluck_bus = dsp.hp(buses["pluck"].buf, 200.0, 2) * (0.35 + 0.65 * sc_soft[:, None])
    pluck_bus = dsp.with_delay(pluck_bus, 0.5 * spb, feedback=0.30, mix=0.16, taps=5, damp=5000.0)

    hook_bus = dsp.hp(buses["hook"].buf, 260.0, 2) * (0.62 + 0.38 * sc_soft[:, None])
    hook_bus = dsp.with_delay(hook_bus, 0.75 * spb, feedback=0.36, mix=0.24, taps=6, damp=5000.0)

    pad_bus = dsp.hp(buses["pad"].buf, 180.0, 2) * (0.50 + 0.50 * sc_soft[:, None])

    bell_bus = dsp.hp(buses["bells"].buf, 520.0, 2) * (0.6 + 0.4 * sc_soft[:, None])
    bell_bus = dsp.with_delay(bell_bus, 0.5 * spb, feedback=0.32, mix=0.22, taps=5)

    vocal_bus = vocal_raw * G["vocal"] * (0.62 + 0.38 * sc_soft[:, None])
    vocal_bus = dsp.with_delay(vocal_bus, 0.75 * spb, feedback=0.32, mix=0.20, taps=5, damp=5200.0)

    chop_bus = dsp.hp(buses["chop"].buf, 300.0, 2) * (0.60 + 0.40 * sc_soft[:, None])
    chop_bus = dsp.with_delay(chop_bus, 0.5 * spb, feedback=0.30, mix=0.22, taps=5, damp=5200.0)

    fx_bus = buses["fx"].buf.copy()

    # Reverb send bus
    ir = dsp.make_ir()
    send = (0.20 * clap_bus + 0.18 * pluck_bus + 0.20 * hook_bus + 0.38 * pad_bus
            + 0.22 * bell_bus + 0.20 * vocal_bus + 0.14 * chop_bus + 0.12 * fx_bus)
    reverb_bus = dsp.with_reverb(send, ir, mix=1.0) - send

    stems = {
        "kick": kick_bus, "clap": clap_bus, "hats": hats_bus, "toms": toms_bus,
        "crash": crash_bus, "bass": bass_bus, "pluck": pluck_bus, "hook": hook_bus,
        "pad": pad_bus, "bells": bell_bus, "fx": fx_bus, "reverb": reverb_bus,
    }
    if with_vocals:
        stems["vocal"] = vocal_bus
        stems["chop"] = chop_bus
    mix = (kick_bus + clap_bus + hats_bus + toms_bus + crash_bus + bass_bus
           + pluck_bus + hook_bus + pad_bus + bell_bus + fx_bus
           + vocal_bus + chop_bus + reverb_bus)

    mix = dsp.hp(mix, 28.0, 2)
    _fade_in(mix, 0.03)
    _fade_out(mix, 0.9 * bar_s)
    rms = float(np.sqrt(np.mean(mix ** 2)))
    mix *= dsp.db(-13.3) / max(rms, 1e-12)
    mix = dsp.soft_limit(mix, ceiling=dsp.db(-2.5), knee=0.70)

    # ================================================================ write files
    wav_path = out_dir / f"{STEM}.wav"
    sf.write(str(wav_path), mix.astype(np.float32), SR, subtype="PCM_24")

    mid_path = out_dir / f"{STEM}.mid"
    write_midi(mid_path, midi, bpm=BPM)

    vocals_path = lyrics_path = None
    if with_vocals:
        acap = vocal_raw * G["vocal"] + buses["chop"].buf
        vocals_path = out_dir / f"{STEM}_vocals.wav"
        vpk = float(np.max(np.abs(acap)))
        sf.write(str(vocals_path), (acap / vpk * 0.9 if vpk > 0.9 else acap).astype(np.float32),
                 SR, subtype="PCM_24")
        lyrics_path = out_dir / f"{STEM}_lyrics.txt"
        lyrics_path.write_text(_lyrics_text(TITLE, v_events), encoding="utf-8")

    stem_dir = None
    if write_stems:
        stem_dir = out_dir / f"{STEM}_stems"
        stem_dir.mkdir(exist_ok=True)
        for name, buf in stems.items():
            peak = float(np.max(np.abs(buf)))
            data = buf / peak * 0.98 if peak > 0.99 else buf
            sf.write(str(stem_dir / f"{name}.wav"), data.astype(np.float32), SR, subtype="PCM_24")

    stats = {"bpm": BPM, "bars": BARS, "duration_s": len(mix) / SR,
             "peak": float(np.max(np.abs(mix))),
             "rms": float(np.sqrt(np.mean(mix ** 2))),
             "stems": {k: float(np.sqrt(np.mean(v ** 2))) for k, v in stems.items()}}
    if verbose:
        print(f"[CTRL-V] rendered '{TITLE}' - {BARS} bars, {stats['duration_s']:.2f} s, "
              f"peak {stats['peak']:.3f}")
    return {"wav": wav_path, "midi": mid_path, "stems_dir": stem_dir,
            "vocals": vocals_path, "lyrics": lyrics_path, "stats": stats}
