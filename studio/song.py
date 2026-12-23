"""CTRL-V - PASTE THE FUTURE. A full techno track, rendered headless.

128 BPM, F minor, 80 bars (150 s). Section map:
  intro 0-7 | groove1 8-15 | break1 16-23 | drop1 24-39
  groove2 40-47 | break2 48-55 | drop2 56-71 | outro 72-79
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from . import dsp, vocal
from .dsp import SR
from .midi_export import write_midi

TRACK_NAME = "PASTE THE FUTURE"
ARTIST = "CTRL-V"
FILE_STEM = "CTRL-V_PASTE_THE_FUTURE"

BPM = 128
SPB = 60.0 / BPM            # seconds per beat
BAR = 4.0 * SPB             # seconds per bar

SECTIONS = [
    ("intro", 8), ("groove1", 8), ("break1", 8), ("drop1", 16),
    ("groove2", 8), ("break2", 8), ("drop2", 16), ("outro", 8),
]
TOTAL_BARS = sum(b for _, b in SECTIONS)   # 80

SECTION_AT = {}
SEC_START = {}
_bar = 0
for _name, _len in SECTIONS:
    SEC_START[_name] = _bar
    for _i in range(_len):
        SECTION_AT[_bar + _i] = (_name, _i, _len)
    _bar += _len

CHORDS = {
    "Fm": {"bass": 41, "notes": [53, 56, 60]},   # F3 Ab3 C4
    "Db": {"bass": 37, "notes": [49, 53, 56]},   # Db3 F3 Ab3
    "Ab": {"bass": 44, "notes": [56, 60, 63]},   # Ab3 C4 Eb4
    "Eb": {"bass": 39, "notes": [51, 55, 58]},   # Eb3 G3 Bb3
}
PROG = ["Fm", "Db", "Ab", "Eb"]

# Rolling bass on a 16th grid: (step, semitone offset from the chord root)
BASS_STEPS = [(0, 0), (1, 0), (2, 12), (4, 0), (5, 0), (6, 12),
              (8, 0), (9, 0), (10, 12), (12, 0), (13, 7), (14, 12)]

# Arp walks through [tone0, tone1, tone2, tone0+12]
ARP_IDX = [0, 1, 2, 3, 2, 1, 2, 1, 0, 1, 2, 3, 2, 1, 2, 1]

# Lead phrase: 8 bars (32 beats), F minor. (beat, dur_beats, midi, velocity)
LEAD_A = [
    (0.0, 0.75, 72, 0.9), (0.75, 0.75, 70, 0.8), (1.5, 0.5, 68, 0.8), (2.0, 1.0, 72, 0.9), (3.0, 0.5, 75, 0.85), (3.5, 0.5, 72, 0.8),
    (4.0, 1.0, 73, 0.9), (5.0, 0.5, 72, 0.8), (5.5, 0.5, 68, 0.8), (6.0, 1.5, 65, 0.85), (7.5, 0.5, 68, 0.8),
    (8.0, 0.75, 72, 0.9), (8.75, 0.75, 75, 0.85), (9.5, 0.5, 72, 0.8), (10.0, 1.0, 77, 0.9), (11.0, 0.5, 75, 0.85), (11.5, 0.5, 72, 0.8),
    (12.0, 1.0, 70, 0.9), (13.0, 0.5, 72, 0.8), (13.5, 0.5, 70, 0.8), (14.0, 1.5, 67, 0.85), (15.5, 0.5, 70, 0.8),
    (16.0, 0.75, 72, 0.9), (16.75, 0.75, 70, 0.8), (17.5, 0.5, 68, 0.8), (18.0, 0.5, 72, 0.9), (18.5, 0.5, 75, 0.85), (19.0, 1.0, 77, 0.9),
    (20.0, 1.0, 73, 0.9), (21.0, 0.5, 72, 0.8), (21.5, 0.5, 73, 0.85), (22.0, 1.5, 70, 0.85), (23.5, 0.5, 68, 0.8),
    (24.0, 1.0, 75, 0.9), (25.0, 0.5, 72, 0.85), (25.5, 0.5, 75, 0.85), (26.0, 1.0, 77, 0.9), (27.0, 0.5, 79, 0.9), (27.5, 0.5, 77, 0.85),
    (28.0, 1.0, 75, 0.9), (29.0, 0.5, 72, 0.8), (29.5, 0.5, 70, 0.8), (30.0, 1.5, 67, 0.85), (31.5, 0.5, 70, 0.8),
]

# Stem gains (linear, before master bus)
KICK_GAIN = 0.85
HAT_GAIN = 0.42
OPEN_GAIN = 0.30
CLAP_GAIN = 0.60
TICK_GAIN = 0.31
BASS_GAIN = 1.07
STAB_GAIN = 0.63
ARP_GAIN = 0.34
LEAD_GAIN = 0.38
PAD_GAIN = 0.26
VOCAL_GAIN = 1.20

# Master: scale the whole mix to this RMS, then catch peaks with the soft limiter
MASTER_RMS_DB = -13.0
CEILING = dsp.db(-1.0)     # -1 dBFS


def _sample(t):
    return int(round(t * SR))


class Bus:
    """Stereo stem buffer. add() mixes a mono or stereo clip at time t."""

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


def build_song(out_dir="songs", write_stems=True, verbose=True, with_vocals=True):
    """Render the full track. Returns a dict with file paths and stats."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    n = _sample(TOTAL_BARS * BAR)          # 6_615_000 samples = 150.0 s
    buses = {k: Bus(n) for k in
             ["kick", "hats", "clap", "perc", "bass", "stab", "arp", "lead", "pad", "fx"]}
    kick_hits = []
    midi_events = []                       # (time_beats, dur_beats, note, velocity, channel)

    # ---- one-shot sounds (rendered once)
    KICK = dsp.kick()
    HAT = dsp.hat()
    OHAT = dsp.open_hat()
    CLAP = dsp.clap()
    TICK = dsp.tick()
    bass_cache, stab_cache, arp_cache, lead_cache, pad_cache = {}, {}, {}, {}, {}

    # ================================================================ arrangement
    for bar in range(TOTAL_BARS):
        sec, kbar, slen = SECTION_AT[bar]
        t_bar = bar * BAR
        chord = CHORDS[PROG[bar % 4]]

        # ---- kick
        kick_on = sec in ("intro", "groove1", "drop1", "groove2", "drop2", "outro")
        if sec in ("break1", "break2") and kbar == slen - 1:
            kick_on = True
        if kick_on:
            for b in range(4):
                t = t_bar + b * SPB
                buses["kick"].add(t, KICK, gain=KICK_GAIN)
                kick_hits.append(_sample(t))
                midi_events.append((t / SPB, 0.25, 36, 100, 10))

        # ---- hats
        hat16 = None
        open_lvl = 0.0
        if sec == "intro":
            if kbar >= 2:
                hat16 = 0.5 + 0.5 * (kbar - 2) / 5.0
            if kbar >= 4:
                open_lvl = 0.7
        elif sec in ("groove1", "drop1", "groove2", "drop2"):
            hat16, open_lvl = 1.0, 1.0
        elif sec == "outro":
            hat16 = 1.0 if kbar < 6 else 0.55
            open_lvl = 1.0 if kbar < 6 else 0.5
        elif sec in ("break1", "break2") and kbar < 4:
            hat16 = 0.45

        if hat16:
            for s in range(16):
                t = t_bar + s * SPB / 4.0
                if open_lvl and s % 4 == 2:
                    continue                       # open hat takes the offbeat
                vel = 0.75 if s % 4 == 2 else (0.32 if s % 2 == 0 else 0.2)
                pan = 0.25 if s % 2 == 0 else -0.25
                buses["hats"].add(t, HAT, gain=HAT_GAIN * hat16 * vel, pan=pan)
                midi_events.append((t / SPB, 0.1, 42, int(60 + 80 * vel * hat16), 10))
        if open_lvl:
            for b in range(4):
                t = t_bar + (b + 0.5) * SPB
                buses["hats"].add(t, OHAT, gain=OPEN_GAIN * open_lvl, pan=-0.1)
                midi_events.append((t / SPB, 0.25, 46, 90, 10))

        # ---- clap on beats 2 and 4
        clap_on = sec in ("groove1", "drop1", "groove2", "drop2") or (sec == "outro" and kbar < 4)
        if clap_on:
            for b in (1, 3):
                t = t_bar + b * SPB
                buses["clap"].add(t, CLAP, gain=CLAP_GAIN, pan=0.05)
                midi_events.append((t / SPB, 0.25, 38, 100, 10))

        # ---- offbeat tick
        tick_on = sec in ("groove2", "drop2") or (sec == "drop1" and kbar >= 8) \
            or (sec == "outro" and kbar < 4)
        if tick_on:
            for b in range(4):
                t = t_bar + (b + 0.5) * SPB
                buses["perc"].add(t, TICK, gain=TICK_GAIN, pan=-0.3)
                midi_events.append((t / SPB, 0.1, 37, 80, 10))

        # ---- bass
        bass_on = sec in ("groove1", "drop1", "groove2", "drop2") or (sec == "outro" and kbar < 4)
        if bass_on:
            root = chord["bass"]
            dur = 0.9 * SPB / 4.0
            for step, off in BASS_STEPS:
                t = t_bar + step * SPB / 4.0
                note = root + off
                key = (note, round(dur, 4))
                if key not in bass_cache:
                    bass_cache[key] = dsp.bass_note(note, dur)
                gain = BASS_GAIN * (1.0 if step % 4 == 0 else 0.9)
                buses["bass"].add(t, bass_cache[key], gain=gain)
                midi_events.append((t / SPB, 0.2, note, 95, 1))

        # ---- offbeat chord stab
        stab_on = sec in ("groove1", "drop1", "groove2", "drop2")
        if stab_on:
            if sec == "groove2":
                hits = [(0.5, 0.8), (2.5, 0.8)]
            else:
                hits = [(0.5, 1.0), (1.5, 0.85), (2.5, 1.0), (3.5, 0.9)]
            lvl = 1.0 if sec in ("drop1", "drop2") else 0.85
            key = tuple(chord["notes"])
            if key not in stab_cache:
                stab_cache[key] = dsp.stab(chord["notes"])
            for beat, vel in hits:
                t = t_bar + beat * SPB
                pan = 0.2 if int(beat) % 2 == 0 else -0.2
                buses["stab"].add(t, stab_cache[key], gain=STAB_GAIN * lvl * vel, pan=pan)
                for m in chord["notes"]:
                    midi_events.append((t / SPB, 0.4, m, int(85 * vel), 2))

        # ---- 16th-note arp
        arp_lvl = {"groove1": 0.75, "break1": 1.0, "drop1": 0.9,
                   "groove2": 0.8, "break2": 1.0, "drop2": 1.0}.get(sec, 0.0)
        if arp_lvl:
            tones = chord["notes"] + [chord["notes"][0] + 12]
            for s in range(16):
                m = tones[ARP_IDX[s]]
                t = t_bar + s * SPB / 4.0
                if m not in arp_cache:
                    arp_cache[m] = dsp.arp_note(m, 0.16)
                vel = 0.85 if s % 4 == 0 else 0.55
                pan = 0.35 if s % 2 == 0 else -0.35
                buses["arp"].add(t, arp_cache[m], gain=ARP_GAIN * arp_lvl * vel, pan=pan)
                midi_events.append((t / SPB, 0.15, m, int(70 + 25 * vel), 3))

        # ---- lead (drops only, 8-bar phrase)
        if sec in ("drop1", "drop2") and kbar % 8 == 0:
            for (b0, d, m, vel) in LEAD_A:
                t = t_bar + b0 * SPB
                dur = max(0.07, d * SPB * 0.9)
                key = (m, round(dur, 3))
                if key not in lead_cache:
                    lead_cache[key] = dsp.lead_note(m, dur)
                buses["lead"].add(t, lead_cache[key], gain=LEAD_GAIN * vel)
                midi_events.append((t / SPB, d * 0.9, m, int(80 + 20 * vel), 4))

        # ---- pad
        pad_lvl = 0.0
        if sec == "intro" and kbar >= 4:
            pad_lvl = 0.45 + 0.55 * (kbar - 4) / 3.0
        elif sec in ("groove1", "drop1", "groove2", "drop2"):
            pad_lvl = 0.8
        elif sec in ("break1", "break2"):
            pad_lvl = 1.0
        elif sec == "outro":
            pad_lvl = 0.9 if kbar < 4 else 0.6
        if pad_lvl > 0:
            key = tuple(chord["notes"])
            if key not in pad_cache:
                pad_cache[key] = dsp.pad_chord(chord["notes"], 4.0 * SPB)
            buses["pad"].add(t_bar, pad_cache[key], gain=PAD_GAIN * pad_lvl)

    # ---- risers and impacts
    def add_riser(start_bar, bars, gain):
        buses["fx"].add(start_bar * BAR, dsp.riser(bars * BAR), gain=gain)

    add_riser(SEC_START["intro"] + 6, 2, 0.20)
    add_riser(SEC_START["break1"] + 4, 4, 0.40)
    add_riser(SEC_START["break2"] + 4, 4, 0.45)

    IMPACT = dsp.impact()
    for b, g in ((SEC_START["drop1"], 0.40), (SEC_START["groove2"], 0.28),
                 (SEC_START["drop2"], 0.42), (SEC_START["outro"], 0.25)):
        buses["fx"].add(b * BAR, IMPACT, gain=g)

    # ---- vocal: female robot voice, fitted to the beat grid (optional)
    if with_vocals:
        vocal_raw, vocal_events = vocal.build_vocal_bus(n, SPB, verbose=verbose)
    else:
        vocal_raw, vocal_events = np.zeros((n, 2), dtype=np.float64), []

    # ================================================================ mixdown
    sc_hard = dsp.sidechain_curve(n, kick_hits, depth=0.78, release=0.13)
    sc_soft = dsp.sidechain_curve(n, kick_hits, depth=0.45, release=0.16)

    kick_bus = dsp.soft_limit(buses["kick"].buf, ceiling=0.98, knee=0.9)

    bass_bus = dsp.lp(dsp.hp(buses["bass"].buf, 30.0, 2), 900.0, 2) * sc_hard[:, None]

    stab_bus = dsp.hp(buses["stab"].buf, 180.0, 2) * (0.35 + 0.65 * sc_soft[:, None])
    stab_bus = dsp.with_delay(stab_bus, 0.75 * SPB, feedback=0.34, mix=0.22, taps=5)

    arp_bus = dsp.hp(buses["arp"].buf, 220.0, 2) * (0.55 + 0.45 * sc_soft[:, None])
    arp_bus = dsp.with_delay(arp_bus, 0.75 * SPB, feedback=0.40, mix=0.30, taps=6, damp=5000.0)

    lead_bus = dsp.hp(buses["lead"].buf, 250.0, 2) * (0.60 + 0.40 * sc_soft[:, None])
    lead_bus = dsp.with_delay(lead_bus, 0.5 * SPB, feedback=0.42, mix=0.28, taps=6, damp=4500.0)

    pad_bus = dsp.hp(buses["pad"].buf, 170.0, 2) * (0.50 + 0.50 * sc_soft[:, None])

    vocal_bus = vocal_raw * VOCAL_GAIN * (0.50 + 0.50 * sc_soft[:, None])
    vocal_bus = dsp.with_delay(vocal_bus, 0.75 * SPB, feedback=0.36, mix=0.20, taps=5, damp=5000.0)

    hats_bus = dsp.hp(buses["hats"].buf, 300.0, 2)
    clap_bus = dsp.hp(buses["clap"].buf, 200.0, 2)
    perc_bus = dsp.hp(buses["perc"].buf, 300.0, 2)
    fx_bus = buses["fx"].buf.copy()

    # Reverb send bus (clap, stab, arp, lead, pad, fx)
    ir = dsp.make_ir()
    send = (0.22 * clap_bus + 0.16 * stab_bus + 0.18 * arp_bus
            + 0.28 * lead_bus + 0.38 * pad_bus + 0.15 * fx_bus + 0.20 * vocal_bus)
    reverb_bus = dsp.with_reverb(send, ir, mix=1.0) - send

    stems = {
        "kick": kick_bus, "hats": hats_bus, "clap": clap_bus, "perc": perc_bus,
        "bass": bass_bus, "stab": stab_bus, "arp": arp_bus, "lead": lead_bus,
        "pad": pad_bus, "fx": fx_bus, "reverb": reverb_bus,
    }
    if with_vocals:
        stems["vocal"] = vocal_bus

    mix = (kick_bus + bass_bus + stab_bus + arp_bus + lead_bus + pad_bus
           + hats_bus + clap_bus + perc_bus + fx_bus + vocal_bus + reverb_bus)
    mix = dsp.hp(mix, 24.0, 2)
    _fade_in(mix, 0.06)
    _fade_out(mix, 3.0 * BAR)
    rms = float(np.sqrt(np.mean(mix ** 2)))
    mix *= dsp.db(MASTER_RMS_DB) / max(rms, 1e-12)
    mix = dsp.soft_limit(mix, ceiling=CEILING, knee=0.70)

    # ================================================================ write files
    wav_path = out_dir / f"{FILE_STEM}.wav"
    sf.write(str(wav_path), mix.astype(np.float32), SR, subtype="PCM_24")

    mid_path = out_dir / f"{FILE_STEM}.mid"
    write_midi(mid_path, midi_events, bpm=BPM)

    # vocal-only mix (a cappella) and lyric sheet: only when the song has vocals
    vocals_path = lyrics_path = None
    if with_vocals:
        vocals_path = out_dir / f"{FILE_STEM}_vocals.wav"
        vpk = float(np.max(np.abs(vocal_bus)))
        sf.write(str(vocals_path), (vocal_bus / vpk * 0.9 if vpk > 0.9 else vocal_bus).astype(np.float32),
                 SR, subtype="PCM_24")
        lyrics_path = out_dir / f"{FILE_STEM}_lyrics.txt"
        lyrics_path.write_text(vocal.lyrics_text(vocal_events, SPB), encoding="utf-8")

    stem_dir = None
    if write_stems:
        stem_dir = out_dir / f"{FILE_STEM}_stems"
        stem_dir.mkdir(exist_ok=True)
        for name, buf in stems.items():
            peak = float(np.max(np.abs(buf)))
            data = buf / peak * 0.98 if peak > 0.99 else buf
            sf.write(str(stem_dir / f"{name}.wav"), data.astype(np.float32), SR, subtype="PCM_24")

    stats = {
        "bpm": BPM, "bars": TOTAL_BARS,
        "duration_s": len(mix) / SR,
        "peak": float(np.max(np.abs(mix))),
        "rms": float(np.sqrt(np.mean(mix ** 2))),
        "stems": {k: float(np.sqrt(np.mean(v ** 2))) for k, v in stems.items()},
    }
    if verbose:
        print(f"[CTRL-V] rendered '{TRACK_NAME}' - {TOTAL_BARS} bars, "
              f"{stats['duration_s']:.2f} s, peak {stats['peak']:.3f}")
    return {"wav": wav_path, "midi": mid_path, "stems_dir": stem_dir,
            "vocals": vocals_path, "lyrics": lyrics_path, "stats": stats}
