"""CTRL-V DOS-style tracks: "FEDORA REIVI" and "VIIMEINEN SIENI".

DOS game music similarities: OPL2/AdLib-style FM voices (slap bass, distorted
FM 'metal' power-chord riffs, FM brass, FM electric piano, FM bells), OPL noise
drums and syncopated 16th-note riffs (DOOM / Sound Blaster feel).
Modern tools: band-limited 44.1 kHz rendering, sidechain, stereo delays,
convolution reverb, soft limiter, FFmpeg encoding, and the Finnish robot voice.

Both songs use the given Finnish lyric phrases (FINNISH below) placed on the
bar/beat grid and time-fitted to their slots.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from . import chip, dos_fm, dsp, vocal
from .chip_song import Bus, _fade_in, _fade_out, _sample
from .dsp import SR
from .midi_export import write_midi

FINNISH = {
    "L1": "Työn teosta ja reiveistä,",
    "L2": "siististä menosta",
    "L3": "ja hatuista, jotka kiiltävät kaduilla",
    "L4": "reivien jälkeen",
    "L5": "Fedora!",
    "L6": "Työn teosta ja reiveistä, siististä menosta ja hatuista,",
    "L7": "jotka kiiltävät kaduilla reivien jälkeen.",
    "L8": "Fedora, fedora!",
}

EP_IDX = [0, 1, 2, 1, 0, 1, 2, 3]
BELL_IDX = [0, 1, 2, 3, 2, 1, 2, 1]
RIFF_BAR1 = [0, 0, 0, None, 0, 0, "T", None, 0, None, 0, 0, None, 0, 7, 7]
RIFF_BAR2 = [0, 0, 0, None, 0, 0, "T", None, 5, None, 5, 5, None, 7, 7, 10]

# ================================================================ shared helpers


def _vocal_track(n, spb, placement, tag, verbose=True):
    """Render the Finnish robot voice phrases and mix them into a stereo bus."""
    bus = np.zeros((n, 2), dtype=np.float64)
    events = []
    for bar, beat, slot, pid, gain in placement:
        t = (bar * 4.0 + beat) * spb
        target = slot * spb - 0.06
        y, info = vocal.render_text("fi", FINNISH[pid], target, f"{tag}_{pid}")
        i = _sample(t)
        j = min(n, i + len(y))
        if j > i:
            bus[i:j] += dsp.to_stereo(y) * gain
        events.append({"bar": bar, "beat": beat, "t": t, "slot": slot, "phrase": pid,
                       "text": FINNISH[pid], "gain": gain, **info})
        if verbose:
            print(f"  vocal {pid} bar {bar:2d} beat {beat:3.1f} slot {slot:2d}: "
                  f"{info['orig_s']:.2f}s -> {info['target_s']:.2f}s (tempo x{info['tempo']:.2f})")
    return bus, events


def _lyrics_text(title, events):
    lines = [f"CTRL-V - {title} / vocal lines (Finnish)", ""]
    for e in sorted(events, key=lambda x: x["t"]):
        mm = int(e["t"] // 60)
        ss = e["t"] - mm * 60
        lines.append(f"[bar {e['bar']:02d} | {mm:02d}:{ss:05.2f}] {e['text']}")
    return "\n".join(lines) + "\n"


def _master(mix, fade_out_s, rms_db=-13.0, ceiling_db=-1.5):
    mix = dsp.hp(mix, 26.0, 2)
    _fade_in(mix, 0.03)
    _fade_out(mix, fade_out_s)
    rms = float(np.sqrt(np.mean(mix ** 2)))
    mix *= dsp.db(rms_db) / max(rms, 1e-12)
    mix = dsp.soft_limit(mix, ceiling=dsp.db(ceiling_db), knee=0.70)
    return mix


def _write_song(out_dir, file_stem, title, bpm, mix, stems, midi_events,
                vocal_bus, v_events, write_stems=True, verbose=True, with_vocals=True):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    wav_path = out_dir / f"{file_stem}.wav"
    sf.write(str(wav_path), mix.astype(np.float32), SR, subtype="PCM_24")

    mid_path = out_dir / f"{file_stem}.mid"
    write_midi(mid_path, midi_events, bpm=bpm)

    vocals_path = lyrics_path = None
    if with_vocals:
        vocals_path = out_dir / f"{file_stem}_vocals.wav"
        vpk = float(np.max(np.abs(vocal_bus)))
        sf.write(str(vocals_path), (vocal_bus / vpk * 0.9 if vpk > 0.9 else vocal_bus).astype(np.float32),
                 SR, subtype="PCM_24")
        lyrics_path = out_dir / f"{file_stem}_lyrics.txt"
        lyrics_path.write_text(_lyrics_text(title, v_events), encoding="utf-8")

    stem_dir = None
    if write_stems:
        stem_dir = out_dir / f"{file_stem}_stems"
        stem_dir.mkdir(exist_ok=True)
        for name, buf in stems.items():
            peak = float(np.max(np.abs(buf)))
            data = buf / peak * 0.98 if peak > 0.99 else buf
            sf.write(str(stem_dir / f"{name}.wav"), data.astype(np.float32), SR, subtype="PCM_24")

    stats = {"bpm": bpm, "duration_s": len(mix) / SR,
             "peak": float(np.max(np.abs(mix))),
             "rms": float(np.sqrt(np.mean(mix ** 2))),
             "stems": {k: float(np.sqrt(np.mean(v ** 2))) for k, v in stems.items()}}
    if verbose:
        print(f"[CTRL-V] rendered '{title}' - {stats['duration_s']:.2f} s, peak {stats['peak']:.3f}")
    return {"wav": wav_path, "midi": mid_path, "stems_dir": stem_dir,
            "vocals": vocals_path, "lyrics": lyrics_path, "stats": stats}


# ================================================================ TRACK 1: FEDORA REIVI

T1_NAME = "FEDORA REIVI"
T1_STEM = "CTRL-V_FEDORA_REIVI"
T1_BPM = 140
T1_SPB = 60.0 / T1_BPM
T1_BAR = 4.0 * T1_SPB
T1_SECTIONS = [("intro", 4), ("verse1", 8), ("pre1", 4), ("hook1", 8),
               ("riff", 4), ("verse2", 8), ("hook2", 8), ("outro", 6)]
T1_BARS = sum(l for _, l in T1_SECTIONS)          # 50 bars = 85.71 s

T1_AT = {}
T1_START = {}
_b = 0
for _n, _l in T1_SECTIONS:
    T1_START[_n] = _b
    for _i in range(_l):
        T1_AT[_b + _i] = (_n, _i, _l)
    _b += _l
assert _b == T1_BARS

# E minor. root = bass root (E2 = 40), third = 3 or 4, tri = chord tones
T1_CHORDS = {
    "Em": {"root": 40, "third": 3, "tri": [64, 67, 71]},   # E4 G4 B4
    "C":  {"root": 36, "third": 4, "tri": [60, 64, 67]},   # C4 E4 G4
    "D":  {"root": 38, "third": 4, "tri": [62, 66, 69]},   # D4 F#4 A4
    "B":  {"root": 35, "third": 4, "tri": [63, 66, 71]},   # D#4 F#4 B4  (V)
}
T1_PROG = {
    "intro":  ["Em", "Em", "Em", "Em"],
    "verse":  ["Em", "Em", "C", "D", "Em", "Em", "C", "D"],
    "pre1":   ["C", "D", "Em", "B"],
    "hook":   ["Em", "C", "D", "B", "Em", "C", "D", "B"],
    "riff":   ["Em", "Em", "C", "D"],
    "outro":  ["Em", "Em", "D", "Em", "Em", "Em"],
}


def _t1_prog(sec):
    if sec.startswith("verse"):
        return T1_PROG["verse"]
    if sec.startswith("hook"):
        return T1_PROG["hook"]
    return T1_PROG[sec]


T1_HOOK_MELODY = [
    (0.0, 0.5, 83), (0.5, 0.5, 83), (1.0, 0.5, 81), (1.5, 0.5, 83), (2.0, 1.0, 88), (3.0, 0.5, 86), (3.5, 0.5, 83),
    (4.0, 0.5, 84), (4.5, 0.5, 84), (5.0, 0.5, 83), (5.5, 0.5, 84), (6.0, 1.0, 88), (7.0, 1.0, 86),
    (8.0, 0.5, 86), (8.5, 0.5, 86), (9.0, 0.5, 84), (9.5, 0.5, 86), (10.0, 1.0, 81), (11.0, 0.5, 84), (11.5, 0.5, 86),
    (12.0, 2.0, 83), (14.0, 0.5, 78), (14.5, 0.5, 79), (15.0, 0.5, 81), (15.5, 0.5, 83),
    (16.0, 0.5, 83), (16.5, 0.5, 83), (17.0, 0.5, 81), (17.5, 0.5, 83), (18.0, 1.0, 88), (19.0, 0.5, 86), (19.5, 0.5, 83),
    (20.0, 0.5, 84), (20.5, 0.5, 84), (21.0, 0.5, 83), (21.5, 0.5, 84), (22.0, 1.0, 88), (23.0, 1.0, 86),
    (24.0, 0.5, 86), (24.5, 0.5, 86), (25.0, 0.5, 88), (25.5, 0.5, 86), (26.0, 1.0, 84), (27.0, 0.5, 83), (27.5, 0.5, 81),
    (28.0, 3.0, 83),
]

T1_PRE_MELODY = [
    (0.0, 1.0, 76), (1.0, 0.5, 79), (1.5, 0.5, 84), (2.0, 1.0, 83), (3.0, 1.0, 79),
    (4.0, 1.0, 81), (5.0, 0.5, 86), (5.5, 0.5, 81), (6.0, 1.0, 78), (7.0, 1.0, 81),
    (8.0, 1.0, 83), (9.0, 1.0, 88), (10.0, 0.5, 86), (10.5, 0.5, 83), (11.0, 1.0, 79),
    (12.0, 1.0, 78), (13.0, 1.0, 83), (14.0, 1.0, 87), (15.0, 1.0, 83),
]

T1_BASS_GALLOP = [(0, 0, 2), (2, 0, 2), (4, 0, 1), (5, 0, 1), (6, 0, 2),
                  (8, 0, 2), (10, 0, 2), (12, 0, 1), (13, 0, 1), (14, 12, 2)]
T1_BASS_DRIVE = [(0, 0, 2), (2, 0, 2), (4, 0, 1), (5, 0, 1), (6, 12, 1), (7, 0, 1),
                 (8, 0, 2), (10, 0, 2), (12, 0, 1), (13, 0, 1), (14, 12, 1), (15, 7, 1)]

# (bar, beat, slot_beats, phrase, gain)
T1_VOCALS = [
    # verse 1: the setup
    (4, 0, 5, "L1", 1.0), (6, 0, 4, "L2", 1.0), (8, 0, 8, "L3", 1.0), (10, 0, 4, "L4", 1.0),
    # pre-chorus
    (12, 0, 8, "L7", 1.0), (14, 2, 2, "L5", 1.0),
    # hook 1: Fedora shouts
    (20, 0, 3, "L8", 1.0), (22, 0, 2, "L5", 1.0), (22, 2, 2, "L5", 1.0),
    # verse 2
    (28, 0, 10, "L6", 1.0), (32, 0, 8, "L7", 1.0),
    (34, 0, 2, "L5", 1.0), (34, 2, 2, "L5", 1.0),
    # hook 2
    (40, 0, 3, "L8", 1.0), (42, 0, 2, "L5", 1.0), (42, 2, 2, "L5", 1.0),
    # outro and the final bang
    (44, 0, 6, "L7", 1.0), (46, 0, 4, "L4", 1.0),
    (47, 0, 3, "L8", 1.0), (47, 3, 2, "L5", 1.0),
]

T1_GAINS = dict(kick=0.85, snare=1.05, hat=0.55, open=0.40, toms=0.65, crash=0.55,
                metal=0.85, bass=0.66, lead=0.46, brass=0.38, ep=0.32, bell=0.26,
                fx=0.24, vocal=1.30)


def build_fedora_reivi(out_dir="songs", write_stems=True, verbose=True, with_vocals=True):
    G = T1_GAINS
    spb, bar_s = T1_SPB, T1_BAR
    n = _sample(T1_BARS * bar_s)
    names = ["metal", "bass", "kick", "snare", "hats", "toms", "crash",
             "lead", "brass", "epiano", "bells", "fx"]
    buses = {k: Bus(n) for k in names}
    kick_hits, midi_events = [], []

    KICK = dos_fm.opl_kick()
    SNARE = dos_fm.opl_snare()
    HAT = dos_fm.opl_hat(False)
    OHAT = dos_fm.opl_hat(True)
    CRASH = dos_fm.opl_crash()
    TOM = {"hi": dos_fm.opl_tom(150.0), "mid": dos_fm.opl_tom(110.0), "lo": dos_fm.opl_tom(80.0)}
    metal_cache, bass_cache, lead_cache, brass_cache, ep_cache, bell_cache = {}, {}, {}, {}, {}, {}

    for bar in range(T1_BARS):
        sec, kbar, slen = T1_AT[bar]
        t_bar = bar * bar_s
        cname = _t1_prog(sec)[kbar]
        ch = T1_CHORDS[cname]
        root, tri, third = ch["root"], ch["tri"], ch["third"]
        bang = (sec == "outro" and kbar == 3)

        # ---------- kick
        if sec == "intro":
            ks = [0, 2, 4, 6, 8, 10, 12, 14]
        elif sec in ("verse1", "verse2", "riff"):
            ks = [0, 2, 4, 6, 8, 10, 12, 14]
        elif sec in ("pre1", "hook1", "hook2"):
            ks = [0, 4, 8, 12]
        else:  # outro
            ks = [0, 2, 4, 6, 8, 10, 12, 14] if kbar < 2 else ([0, 4, 8, 12] if kbar == 2 else ([0] if kbar == 3 else []))
        for s in ks:
            t = t_bar + s * spb / 4.0
            g = 1.0 if s in (0, 8, 12) else 0.82
            if bang:
                g = 1.15
            buses["kick"].add(t, KICK, gain=G["kick"] * g)
            kick_hits.append(_sample(t))
            midi_events.append((t / spb, 0.2, 36, int(100 * g + 6), 10))

        # ---------- snare
        sh = []
        if sec in ("intro", "verse1", "verse2", "riff", "hook1", "hook2"):
            sh = [(4, 1.0), (12, 1.0)]
        elif sec == "pre1":
            sh = [(4, 1.0), (12, 1.0)] if kbar < 3 else \
                 [(4, 1.0), (8, 0.6), (10, 0.68), (12, 0.78), (13, 0.85), (14, 0.92), (15, 1.0)]
        elif sec == "outro":
            if kbar < 2:
                sh = [(4, 1.0), (12, 1.0)]
            elif kbar == 2:
                sh = [(4, 1.0), (8, 0.6), (10, 0.68), (12, 0.78), (13, 0.85), (14, 0.92), (15, 1.0)]
        for s, g in sh:
            t = t_bar + s * spb / 4.0
            buses["snare"].add(t, SNARE, gain=G["snare"] * g)
            midi_events.append((t / spb, 0.15, 38, int(90 + 30 * g), 10))

        # ---------- hats
        hat_lvl, hat_mode, open_lvl = None, "8", 0.0
        if sec == "intro":
            hat_lvl, hat_mode = (0.9, "8") if kbar == 0 else (1.0, "16")
        elif sec in ("verse1", "verse2", "riff"):
            hat_lvl, hat_mode = 0.85, "8"
        elif sec == "pre1":
            hat_lvl, hat_mode, open_lvl = 1.0, "16", 0.9
        elif sec in ("hook1", "hook2"):
            hat_lvl, hat_mode, open_lvl = 1.0, "16", 1.0
        elif sec == "outro":
            if kbar < 2:
                hat_lvl, hat_mode = 0.85, "8"
            elif kbar == 2:
                hat_lvl, hat_mode, open_lvl = 1.0, "16", 0.8
        if hat_lvl:
            steps = range(0, 16, 2) if hat_mode == "8" else range(16)
            for s in steps:
                t = t_bar + s * spb / 4.0
                if open_lvl and s % 4 == 2:
                    continue
                if hat_mode == "8":
                    vel = 0.7 if s % 4 == 0 else 0.45
                else:
                    vel = 0.80 if s % 4 == 2 else (0.42 if s % 2 == 0 else 0.24)
                pan = 0.28 if s % 2 == 0 else -0.28
                buses["hats"].add(t, HAT, gain=G["hat"] * hat_lvl * vel, pan=pan)
                midi_events.append((t / spb, 0.1, 42, int(55 + 80 * vel * hat_lvl), 10))
        if open_lvl:
            for b in range(4):
                t = t_bar + (b + 0.5) * spb
                buses["hats"].add(t, OHAT, gain=G["open"] * open_lvl, pan=-0.1)
                midi_events.append((t / spb, 0.2, 46, 95, 10))

        # ---------- bass
        if not (sec == "outro" and kbar >= 4):
            if bang:
                steps = [(0, 0, 8)]
            elif sec in ("pre1", "hook1", "hook2"):
                steps = T1_BASS_DRIVE
            else:
                steps = T1_BASS_GALLOP
            for s, off, length in steps:
                t = t_bar + s * spb / 4.0
                dur = max(0.06, length * spb / 4.0 * 0.88)
                note = root + off
                key = (note, round(dur, 4))
                if key not in bass_cache:
                    bass_cache[key] = dos_fm.slap_bass(note, dur)
                g = 1.0 if s in (0, 8, 12) else 0.85
                buses["bass"].add(t, bass_cache[key], gain=G["bass"] * g)
                midi_events.append((t / spb, length * 0.22, note, 100, 1))

        # ---------- FM metal power-chord riff
        metal_lvl = 0.0
        if sec == "intro":
            metal_lvl = 1.0
        elif sec in ("verse1", "verse2"):
            metal_lvl = 0.92
        elif sec == "pre1":
            metal_lvl = 0.85
        elif sec in ("hook1", "hook2"):
            metal_lvl = 0.8
        elif sec == "riff":
            metal_lvl = 1.05
        elif sec == "outro":
            if kbar < 2:
                metal_lvl = 0.9
            elif kbar == 2:
                metal_lvl = 0.85
        if metal_lvl and not (sec == "outro" and kbar >= 3):
            offs = RIFF_BAR1 if kbar % 2 == 0 else RIFF_BAR2
            for s, off in enumerate(offs):
                if off is None:
                    continue
                t = t_bar + s * spb / 4.0
                if off == "T":
                    off = third
                dur = 0.85 * spb / 4.0
                note = root + int(off)
                key = (note, round(dur, 4))
                if key not in metal_cache:
                    metal_cache[key] = dos_fm.metal_power(note, dur)
                accent = 1.0 if s % 8 in (0, 6) else 0.86
                buses["metal"].add(t, metal_cache[key], gain=G["metal"] * metal_lvl * accent)
                midi_events.append((t / spb, 0.2, note, 100, 2))
        elif bang:
            dur = 0.9
            key = (root, round(dur, 4))
            if key not in metal_cache:
                metal_cache[key] = dos_fm.metal_power(root, dur, drive=3.2)
            buses["metal"].add(t_bar, metal_cache[key], gain=G["metal"] * 1.3)
            midi_events.append((t_bar / spb, 2.0, root, 110, 2))

        # ---------- FM brass
        if bang:
            key = ("final", cname)
            if key not in brass_cache:
                brass_cache[key] = dos_fm.brass([root + 12] + tri, 1.8, index=1.8)
            buses["brass"].add(t_bar, brass_cache[key], gain=G["brass"] * 1.2)
            for m in [root + 12] + tri:
                midi_events.append((t_bar / spb, 4.0, m, 95, 2))
        else:
            brass_lvl, brass_mode = 0.0, "sus"
            if sec == "pre1":
                brass_lvl, brass_mode = 0.9, "stab"
            elif sec in ("hook1", "hook2"):
                brass_lvl, brass_mode = 0.55, "sus"
            elif sec == "outro" and kbar < 2:
                brass_lvl, brass_mode = 0.6, "sus"
            if brass_lvl:
                if brass_mode == "stab":
                    key = (cname, "stab")
                    if key not in brass_cache:
                        brass_cache[key] = dos_fm.brass(tri, 0.28)
                    for beat in (0.0, 1.5):
                        t = t_bar + beat * spb
                        buses["brass"].add(t, brass_cache[key],
                                           gain=G["brass"] * brass_lvl * (1.0 if beat == 0 else 0.85),
                                           pan=0.15 if beat == 0 else -0.15)
                        for m in tri:
                            midi_events.append((t / spb, 0.5, m, 85, 2))
                else:
                    key = (cname, "sus")
                    if key not in brass_cache:
                        brass_cache[key] = dos_fm.brass(tri, 4.0 * spb)
                    buses["brass"].add(t_bar, brass_cache[key], gain=G["brass"] * brass_lvl,
                                       pan=0.1 if bar % 2 == 0 else -0.1)
                    for m in tri:
                        midi_events.append((t_bar / spb, 3.8, m, 80, 2))

        # ---------- FM electric piano arps
        ep_lvl = 0.0
        if sec == "intro" and kbar >= 1:
            ep_lvl = 0.55
        elif sec in ("verse1", "verse2", "riff"):
            ep_lvl = 0.5
        elif sec == "pre1":
            ep_lvl = 0.65
        elif sec in ("hook1", "hook2"):
            ep_lvl = 0.55
        elif sec == "outro" and kbar < 3:
            ep_lvl = 0.6
        if ep_lvl:
            tones = tri + [tri[0] + 12]
            for k in range(8):
                s = k * 2
                m = tones[EP_IDX[k]]
                t = t_bar + s * spb / 4.0
                if m not in ep_cache:
                    ep_cache[m] = dos_fm.epiano(m, 0.45)
                vel = 0.85 if k in (0, 4) else 0.62
                pan = 0.4 if k % 2 == 0 else -0.4
                buses["epiano"].add(t, ep_cache[m], gain=G["ep"] * ep_lvl * vel, pan=pan)
                midi_events.append((t / spb, 0.4, m, 85, 3))

        # ---------- FM bells
        bell_lvl = 0.0
        if sec == "intro" and kbar >= 2:
            bell_lvl = 0.5
        elif sec == "hook2":
            bell_lvl = 0.55
        elif sec == "outro" and kbar < 3:
            bell_lvl = 0.5
        if bell_lvl:
            tones = [tri[0] + 12, tri[1] + 12, tri[2] + 12, tri[0] + 24]
            for k, s in enumerate(range(0, 16, 2)):
                m = tones[BELL_IDX[k]]
                t = t_bar + s * spb / 4.0
                if m not in bell_cache:
                    bell_cache[m] = chip.bell_note(m, 0.6)
                vel = 0.85 if k in (0, 4) else 0.6
                pan = 0.45 if k % 2 == 0 else -0.45
                buses["bells"].add(t, bell_cache[m], gain=G["bell"] * bell_lvl * vel, pan=pan)
                midi_events.append((t / spb, 0.5, m, 90, 5))
        if bang:
            for k, m in enumerate([76, 79, 83, 88, 91, 88, 83, 79]):
                t = t_bar + k * spb / 2.0
                if m not in bell_cache:
                    bell_cache[m] = chip.bell_note(m, 0.8)
                buses["bells"].add(t, bell_cache[m], gain=G["bell"] * 0.7, pan=0.5 if k % 2 == 0 else -0.5)
                midi_events.append((t / spb, 0.5, m, 90, 5))

        # ---------- FM lead melody
        mel, mel_lvl, oct_layer = None, 1.0, 0.0
        if kbar == 0:
            if sec == "pre1":
                mel, mel_lvl = T1_PRE_MELODY, 0.8
            elif sec == "hook1":
                mel, mel_lvl = T1_HOOK_MELODY, 0.95
            elif sec == "hook2":
                mel, mel_lvl, oct_layer = T1_HOOK_MELODY, 1.0, 0.5
        if mel is not None:
            for (b0, d, m) in mel:
                t = t_bar + b0 * spb
                dur = max(0.07, d * spb * 0.88)
                vib = d >= 0.75
                key = (m, round(dur, 3), vib, round(oct_layer, 2))
                if key not in lead_cache:
                    lead_cache[key] = dos_fm.lead(m, dur, vibrato=vib, octave_layer=oct_layer)
                buses["lead"].add(t, lead_cache[key], gain=G["lead"] * mel_lvl)
                midi_events.append((t / spb, d * 0.85, m, 100, 4))
        if bang:
            dur = 2.2 * spb * 0.88
            key = (88, round(dur, 3), True, 0.0)
            if key not in lead_cache:
                lead_cache[key] = dos_fm.lead(88, dur, vibrato=True)
            buses["lead"].add(t_bar, lead_cache[key], gain=G["lead"] * 1.05)
            midi_events.append((t_bar / spb, 2.2, 88, 108, 4))

    # ---------- tom fills
    fills = [
        (T1_START["pre1"] + 3, [(10, "hi", 0.8), (12, "mid", 0.9), (14, "lo", 1.0)]),
        (T1_START["hook1"] + 7, [(10, "hi", 0.8), (12, "mid", 0.9), (14, "lo", 1.0)]),
        (T1_START["riff"] + 3, [(8, "hi", 0.7), (10, "mid", 0.8), (12, "hi", 0.85), (13, "mid", 0.9), (14, "lo", 0.95), (15, "lo", 1.0)]),
        (T1_START["verse2"] + 7, [(10, "hi", 0.8), (12, "mid", 0.9), (14, "lo", 1.0)]),
        (T1_START["hook2"] + 7, [(8, "hi", 0.7), (10, "mid", 0.8), (12, "hi", 0.85), (13, "mid", 0.9), (14, "lo", 0.95), (15, "lo", 1.0)]),
        (T1_START["outro"] + 2, [(8, "hi", 0.7), (10, "mid", 0.8), (12, "hi", 0.85), (13, "mid", 0.9), (14, "lo", 0.95), (15, "lo", 1.0)]),
    ]
    for bar_idx, hits in fills:
        for s, key, g in hits:
            t = bar_idx * bar_s + s * spb / 4.0
            buses["toms"].add(t, TOM[key], gain=G["toms"] * g)
            midi_events.append((t / spb, 0.2, {"hi": 50, "mid": 47, "lo": 45}[key], int(85 + 15 * g), 10))

    # ---------- crashes
    for sec_name, g in (("intro", 0.7), ("verse1", 0.85), ("pre1", 0.7), ("hook1", 1.0),
                        ("riff", 1.0), ("verse2", 0.85), ("hook2", 1.0), ("outro", 0.8)):
        t = T1_START[sec_name] * bar_s
        buses["crash"].add(t, CRASH, gain=G["crash"] * g)
        midi_events.append((t / spb, 0.5, 49, 95, 10))
    bang_t = (T1_START["outro"] + 3) * bar_s
    buses["crash"].add(bang_t, CRASH, gain=G["crash"] * 1.25)

    # ---------- risers and the final bang
    for start_bar, bars, g in ((T1_START["pre1"] + 2, 2, 0.24), (T1_START["verse2"] + 6, 2, 0.24),
                               (T1_START["outro"] + 2, 1, 0.26)):
        buses["fx"].add(start_bar * bar_s, dsp.riser(bars * bar_s), gain=g * G["fx"] / 0.24)
    BOOM = dos_fm.opl_boom(2.4)
    buses["fx"].add(bang_t, BOOM, gain=G["fx"] * 3.4)
    for t, g in ((T1_START["hook1"] * bar_s, 1.2), (T1_START["hook2"] * bar_s, 1.2)):
        buses["fx"].add(t, BOOM[: int(1.2 * SR)], gain=G["fx"] * g)

    # ================================================================ mixdown
    if with_vocals:
        vraw, v_events = _vocal_track(n, spb, T1_VOCALS, "T1", verbose)
    else:
        vraw, v_events = np.zeros((n, 2), dtype=np.float64), []
    sc_hard = dsp.sidechain_curve(n, kick_hits, depth=0.6, release=0.10)
    sc_soft = dsp.sidechain_curve(n, kick_hits, depth=0.35, release=0.12)

    kick_bus = dsp.soft_limit(buses["kick"].buf, ceiling=0.98, knee=0.9)
    snare_bus = dsp.hp(buses["snare"].buf, 140.0, 2)
    hats_bus = dsp.hp(buses["hats"].buf, 320.0, 2)
    toms_bus = dsp.hp(buses["toms"].buf, 60.0, 2)
    crash_bus = dsp.hp(buses["crash"].buf, 320.0, 2)

    metal_bus = dsp.hp(dsp.lp(buses["metal"].buf, 4800.0, 2), 70.0, 2) * (0.72 + 0.28 * sc_soft[:, None])
    metal_bus = dsp.with_delay(metal_bus, 0.75 * spb, feedback=0.25, mix=0.12, taps=4, damp=4500.0)
    bass_bus = dsp.lp(dsp.hp(buses["bass"].buf, 32.0, 2), 1600.0, 2) * sc_hard[:, None]
    lead_bus = dsp.hp(buses["lead"].buf, 160.0, 2) * (0.62 + 0.38 * sc_soft[:, None])
    lead_bus = dsp.with_delay(lead_bus, 0.75 * spb, feedback=0.32, mix=0.20, taps=5, damp=5500.0)
    brass_bus = dsp.hp(dsp.lp(buses["brass"].buf, 6500.0, 2), 150.0, 2) * (0.6 + 0.4 * sc_soft[:, None])
    ep_bus = dsp.hp(buses["epiano"].buf, 260.0, 2) * (0.68 + 0.32 * sc_soft[:, None])
    ep_bus = dsp.with_delay(ep_bus, 0.5 * spb, feedback=0.30, mix=0.16, taps=4, damp=6000.0)
    bell_bus = dsp.hp(buses["bells"].buf, 280.0, 2) * (0.72 + 0.28 * sc_soft[:, None])
    bell_bus = dsp.with_delay(bell_bus, 0.75 * spb, feedback=0.38, mix=0.24, taps=5, damp=6500.0)
    fx_bus = buses["fx"].buf.copy()
    vocal_bus = vraw * G["vocal"] * (0.55 + 0.45 * sc_soft[:, None])
    vocal_bus = dsp.with_delay(vocal_bus, 0.75 * spb, feedback=0.34, mix=0.18, taps=5, damp=5000.0)

    ir = dsp.make_ir(duration=2.0, decay=0.45, damp=6000.0)
    send = (0.12 * snare_bus + 0.10 * metal_bus + 0.14 * lead_bus + 0.18 * brass_bus
            + 0.10 * ep_bus + 0.28 * bell_bus + 0.10 * fx_bus + 0.16 * vocal_bus)
    reverb_bus = dsp.with_reverb(send, ir, mix=1.0) - send

    stems = {"metal": metal_bus, "bass": bass_bus, "kick": kick_bus, "snare": snare_bus,
             "hats": hats_bus, "toms": toms_bus, "crash": crash_bus, "lead": lead_bus,
             "brass": brass_bus, "epiano": ep_bus, "bells": bell_bus, "fx": fx_bus,
             "reverb": reverb_bus}
    if with_vocals:
        stems["vocal"] = vocal_bus
    mix = sum(stems.values())
    mix = _master(mix, fade_out_s=1.4 * bar_s, rms_db=-13.5, ceiling_db=-2.5)

    return _write_song(out_dir, T1_STEM, T1_NAME, T1_BPM, mix, stems, midi_events,
                       vocal_bus, v_events, write_stems, verbose, with_vocals)


# ================================================================ TRACK 2: VIIMEINEN SIENI

T2_NAME = "VIIMEINEN SIENI"
T2_STEM = "CTRL-V_VIIMEINEN_SIENI"
T2_BPM = 150
T2_SPB = 60.0 / T2_BPM
T2_BAR = 4.0 * T2_SPB
T2_SECTIONS = [("intro", 4), ("verse1", 8), ("chorus1", 8), ("riff", 4), ("verse2", 8),
               ("bridge", 4), ("chorus2", 8), ("solo", 4), ("chorus3", 4), ("outro", 2)]
T2_BARS = sum(l for _, l in T2_SECTIONS)          # 54 bars = 86.4 s

T2_AT = {}
T2_START = {}
_b = 0
for _n, _l in T2_SECTIONS:
    T2_START[_n] = _b
    for _i in range(_l):
        T2_AT[_b + _i] = (_n, _i, _l)
    _b += _l
assert _b == T2_BARS

# D minor. D2 = 38
T2_CHORDS = {
    "Dm": {"root": 38, "third": 3, "tri": [62, 65, 69]},   # D4 F4 A4
    "Bb": {"root": 34, "third": 4, "tri": [58, 62, 65]},   # Bb3 D4 F4
    "C":  {"root": 36, "third": 4, "tri": [60, 64, 67]},   # C4 E4 G4
    "A":  {"root": 45, "third": 4, "tri": [57, 61, 64]},   # A3 C#4 E4  (V)
    "Gm": {"root": 43, "third": 3, "tri": [58, 62, 67]},   # Bb3 D4 G4
}
T2_PROG = {
    "intro":   ["Dm", "Dm", "Dm", "Dm"],
    "verse":   ["Dm", "Dm", "Bb", "C", "Dm", "Dm", "Bb", "A"],
    "chorus":  ["Bb", "C", "Dm", "Dm", "Bb", "C", "A", "A"],
    "riff":    ["Dm", "Dm", "Bb", "A"],
    "bridge":  ["Gm", "Bb", "C", "A"],
    "solo":    ["Dm", "Bb", "C", "A"],
    "final":   ["Bb", "C", "Dm", "A"],
    "outro":   ["Dm", "Dm"],
}


def _t2_prog(sec):
    if sec.startswith("verse"):
        return T2_PROG["verse"]
    if sec.startswith("chorus") and sec != "chorus3":
        return T2_PROG["chorus"]
    if sec == "chorus3":
        return T2_PROG["final"]
    return T2_PROG[sec]


T2_VERSE_MELODY = [
    (0.0, 1.0, 74), (1.0, 0.5, 77), (1.5, 0.5, 81), (2.0, 1.0, 86), (3.0, 1.0, 81),
    (4.0, 0.5, 81), (4.5, 0.5, 79), (5.0, 1.0, 77), (6.0, 2.0, 74),
    (8.0, 1.0, 82), (9.0, 1.0, 86), (10.0, 0.5, 84), (10.5, 0.5, 82), (11.0, 1.0, 81),
    (12.0, 1.0, 79), (13.0, 0.5, 84), (13.5, 0.5, 86), (14.0, 1.0, 88), (15.0, 0.5, 84), (15.5, 0.5, 79),
    (16.0, 1.0, 74), (17.0, 0.5, 77), (17.5, 0.5, 81), (18.0, 1.0, 86), (19.0, 1.0, 81),
    (20.0, 0.5, 77), (20.5, 0.5, 79), (21.0, 1.0, 81), (22.0, 2.0, 77),
    (24.0, 0.5, 82), (24.5, 0.5, 82), (25.0, 0.5, 81), (25.5, 0.5, 79), (26.0, 1.0, 77), (27.0, 0.5, 79), (27.5, 0.5, 81),
    (28.0, 2.0, 81), (30.0, 1.0, 76), (31.0, 1.0, 81),
]

T2_CHORUS_MELODY = [
    (0.0, 0.5, 86), (0.5, 0.5, 84), (1.0, 0.5, 82), (1.5, 0.5, 86), (2.0, 1.0, 89), (3.0, 0.5, 88), (3.5, 0.5, 86),
    (4.0, 0.5, 88), (4.5, 0.5, 86), (5.0, 0.5, 84), (5.5, 0.5, 88), (6.0, 1.0, 79), (7.0, 0.5, 84), (7.5, 0.5, 88),
    (8.0, 1.0, 89), (9.0, 0.5, 88), (9.5, 0.5, 86), (10.0, 1.0, 81), (11.0, 0.5, 86), (11.5, 0.5, 89),
    (12.0, 0.5, 88), (12.5, 0.5, 86), (13.0, 1.0, 81), (14.0, 2.0, 86),
    (16.0, 0.5, 86), (16.5, 0.5, 84), (17.0, 0.5, 82), (17.5, 0.5, 86), (18.0, 1.0, 89), (19.0, 0.5, 88), (19.5, 0.5, 86),
    (20.0, 0.5, 88), (20.5, 0.5, 86), (21.0, 0.5, 84), (21.5, 0.5, 88), (22.0, 1.0, 79), (23.0, 0.5, 84), (23.5, 0.5, 88),
    (24.0, 1.0, 88), (25.0, 0.5, 85), (25.5, 0.5, 81), (26.0, 1.0, 88), (27.0, 0.5, 85), (27.5, 0.5, 81),
    (28.0, 1.0, 85), (29.0, 0.5, 85), (29.5, 0.5, 81), (30.0, 2.0, 76),
]

T2_FINAL_MELODY = [
    (0.0, 0.5, 86), (0.5, 0.5, 84), (1.0, 0.5, 82), (1.5, 0.5, 86), (2.0, 1.0, 89), (3.0, 0.5, 88), (3.5, 0.5, 86),
    (4.0, 0.5, 88), (4.5, 0.5, 86), (5.0, 0.5, 84), (5.5, 0.5, 88), (6.0, 1.0, 79), (7.0, 0.5, 84), (7.5, 0.5, 88),
    (8.0, 1.0, 89), (9.0, 0.5, 88), (9.5, 0.5, 86), (10.0, 1.0, 81), (11.0, 0.5, 86), (11.5, 0.5, 89),
    (12.0, 1.0, 88), (13.0, 0.5, 85), (13.5, 0.5, 81), (14.0, 1.0, 88), (15.0, 0.5, 85), (15.5, 0.5, 88),
]

# 16th-note shred patterns for the 4-bar solo (Dm, Bb, C, A)
T2_SOLO = {
    "Dm": [74, 77, 81, 86, 81, 77, 81, 86, 88, 86, 81, 77, 79, 81, 86, 89],
    "Bb": [82, 86, 89, 86, 82, 86, 89, 86, 84, 86, 82, 77, 82, 86, 84, 82],
    "C":  [84, 88, 84, 79, 84, 88, 84, 79, 86, 84, 79, 84, 88, 86, 84, 79],
    "A":  [81, 85, 88, 85, 81, 85, 88, 85, 85, 88, 85, 81, 76, 81, 85, 88],
}

T2_BASS_VERSE = [(0, 0, 2), (2, 0, 2), (4, 0, 1), (5, 0, 1), (6, 0, 2),
                 (8, 0, 2), (10, 0, 2), (12, 0, 1), (13, 0, 1), (14, 12, 2)]
T2_BASS_CHORUS = [(0, 0, 2), (2, 0, 1), (3, 0, 1), (4, 12, 2), (6, 0, 2), (8, 0, 2),
                  (10, 12, 1), (11, 0, 1), (12, 0, 2), (14, 7, 1), (15, 12, 1)]
T2_BASS_RIFF = [(0, 0, 2), (2, 0, 1), (3, 0, 1), (4, 0, 2), (6, 12, 2),
                (8, 0, 2), (10, 0, 1), (11, 0, 1), (12, 0, 2), (14, 12, 2)]

# (bar, beat, slot_beats, phrase, gain)
T2_VOCALS = [
    # verse 1
    (4, 0, 5, "L1", 1.0), (6, 0, 4, "L2", 1.0), (8, 0, 8, "L3", 1.0), (10, 0, 5, "L4", 1.0),
    # chorus 1
    (16, 0, 3, "L8", 1.0), (18, 0, 2, "L5", 1.0), (18, 2, 2, "L5", 1.0),
    # pickup + verse 2
    (23, 2, 2, "L5", 0.9),
    (24, 0, 11, "L6", 1.0), (27, 0, 8, "L7", 1.0), (29, 0, 5, "L4", 1.0), (30, 2, 2, "L5", 1.0),
    # bridge
    (32, 0, 8, "L3", 1.0), (34, 0, 4, "L4", 1.0), (35, 0, 2, "L5", 1.0),
    # chorus 2
    (40, 0, 3, "L8", 1.0), (42, 0, 2, "L5", 1.0), (42, 2, 2, "L5", 1.0),
    # pickup + final chorus
    (47, 2, 2, "L5", 0.9),
    (48, 0, 3, "L8", 1.0), (50, 2, 2, "L5", 1.0),
    # the final bang
    (52, 0, 3, "L8", 1.0), (52, 3, 2, "L5", 1.0),
]

T2_GAINS = dict(kick=0.85, snare=1.05, hat=0.55, open=0.40, toms=0.65, crash=0.55,
                metal=0.85, bass=0.66, lead=0.46, brass=0.38, ep=0.32, bell=0.26,
                fx=0.24, vocal=1.30)


def build_viimeinen_sieni(out_dir="songs", write_stems=True, verbose=True, with_vocals=True):
    G = T2_GAINS
    spb, bar_s = T2_SPB, T2_BAR
    n = _sample(T2_BARS * bar_s)
    names = ["metal", "bass", "kick", "snare", "hats", "toms", "crash",
             "lead", "brass", "epiano", "bells", "fx"]
    buses = {k: Bus(n) for k in names}
    kick_hits, midi_events = [], []

    KICK = dos_fm.opl_kick()
    SNARE = dos_fm.opl_snare()
    HAT = dos_fm.opl_hat(False)
    OHAT = dos_fm.opl_hat(True)
    CRASH = dos_fm.opl_crash()
    TOM = {"hi": dos_fm.opl_tom(150.0), "mid": dos_fm.opl_tom(110.0), "lo": dos_fm.opl_tom(80.0)}
    metal_cache, bass_cache, lead_cache, brass_cache, ep_cache, bell_cache = {}, {}, {}, {}, {}, {}

    for bar in range(T2_BARS):
        sec, kbar, slen = T2_AT[bar]
        t_bar = bar * bar_s
        cname = _t2_prog(sec)[kbar]
        ch = T2_CHORDS[cname]
        root, tri, third = ch["root"], ch["tri"], ch["third"]
        bang = (sec == "outro" and kbar == 0)

        # ---------- kick
        if sec == "intro":
            ks = [0, 8] if kbar == 0 else [0, 4, 8, 12]
        elif sec in ("verse1", "verse2"):
            ks = [0, 4, 6, 8, 12, 14]
        elif sec in ("chorus1", "chorus2", "chorus3", "solo"):
            ks = [0, 4, 8, 12]
        elif sec == "riff":
            ks = [0, 2, 4, 6, 8, 10, 12, 14]
        elif sec == "bridge":
            ks = [0, 10]
        else:  # outro
            ks = [0] if kbar == 0 else []
        for s in ks:
            t = t_bar + s * spb / 4.0
            g = 1.0 if s in (0, 8, 12) else 0.82
            if bang:
                g = 1.2
            buses["kick"].add(t, KICK, gain=G["kick"] * g)
            kick_hits.append(_sample(t))
            midi_events.append((t / spb, 0.2, 36, int(100 * g + 6), 10))

        # ---------- snare
        sh = []
        if sec == "intro":
            if kbar >= 2:
                sh = [(4, 1.0), (12, 1.0)]
        elif sec in ("verse1", "verse2", "chorus1", "chorus2", "chorus3", "riff", "solo"):
            sh = [(4, 1.0), (12, 1.0)]
        elif sec == "bridge":
            sh = [(8, 1.0)] if kbar < 3 else \
                 [(8, 0.7), (10, 0.74), (11, 0.8), (12, 0.86), (13, 0.91), (14, 0.95), (15, 1.0)]
        for s, g in sh:
            t = t_bar + s * spb / 4.0
            buses["snare"].add(t, SNARE, gain=G["snare"] * g)
            midi_events.append((t / spb, 0.15, 38, int(90 + 30 * g), 10))

        # ---------- hats
        hat_lvl, hat_mode, open_lvl = None, "8", 0.0
        if sec == "intro":
            hat_lvl, hat_mode = (0.9, "8") if kbar < 2 else (1.0, "16")
        elif sec in ("verse1", "verse2"):
            hat_lvl, hat_mode = 0.85, "8"
        elif sec in ("chorus1", "chorus2", "chorus3", "solo"):
            hat_lvl, hat_mode, open_lvl = 1.0, "16", 1.0
        elif sec == "riff":
            hat_lvl, hat_mode = 0.9, "16"
        elif sec == "bridge":
            hat_lvl, hat_mode = 0.7, "8"
        elif sec == "outro":
            hat_lvl, hat_mode, open_lvl = 0.9, "16", 0.9
        if hat_lvl:
            steps = range(0, 16, 2) if hat_mode == "8" else range(16)
            for s in steps:
                t = t_bar + s * spb / 4.0
                if open_lvl and s % 4 == 2:
                    continue
                if hat_mode == "8":
                    vel = 0.7 if s % 4 == 0 else 0.45
                else:
                    vel = 0.80 if s % 4 == 2 else (0.42 if s % 2 == 0 else 0.24)
                pan = 0.28 if s % 2 == 0 else -0.28
                buses["hats"].add(t, HAT, gain=G["hat"] * hat_lvl * vel, pan=pan)
                midi_events.append((t / spb, 0.1, 42, int(55 + 80 * vel * hat_lvl), 10))
        if open_lvl:
            for b in range(4):
                t = t_bar + (b + 0.5) * spb
                buses["hats"].add(t, OHAT, gain=G["open"] * open_lvl, pan=-0.1)
                midi_events.append((t / spb, 0.2, 46, 95, 10))

        # ---------- bass
        if not (sec == "outro" and kbar >= 1):
            if bang:
                steps = [(0, 0, 8)]
            elif sec == "bridge":
                steps = [(0, 0, 4), (8, 0, 4)]
            elif sec.startswith("chorus") or sec == "outro":
                steps = T2_BASS_CHORUS
            elif sec in ("riff", "solo"):
                steps = T2_BASS_RIFF
            else:
                steps = T2_BASS_VERSE
            for s, off, length in steps:
                t = t_bar + s * spb / 4.0
                dur = max(0.06, length * spb / 4.0 * 0.88)
                note = root + off
                key = (note, round(dur, 4))
                if key not in bass_cache:
                    bass_cache[key] = dos_fm.slap_bass(note, dur)
                g = 1.0 if s in (0, 8, 12) else 0.85
                buses["bass"].add(t, bass_cache[key], gain=G["bass"] * g)
                midi_events.append((t / spb, length * 0.22, note, 100, 1))

        # ---------- FM metal power-chord riff
        metal_lvl = 0.0
        if sec == "intro":
            metal_lvl = 0.8 if kbar == 0 else 1.0
        elif sec in ("verse1", "verse2"):
            metal_lvl = 0.85
        elif sec.startswith("chorus"):
            metal_lvl = 0.82
        elif sec == "riff":
            metal_lvl = 1.05
        elif sec == "solo":
            metal_lvl = 0.92
        if metal_lvl and not (sec == "outro"):
            offs = RIFF_BAR1 if kbar % 2 == 0 else RIFF_BAR2
            for s, off in enumerate(offs):
                if off is None:
                    continue
                t = t_bar + s * spb / 4.0
                if off == "T":
                    off = third
                dur = 0.85 * spb / 4.0
                note = root + int(off)
                key = (note, round(dur, 4))
                if key not in metal_cache:
                    metal_cache[key] = dos_fm.metal_power(note, dur)
                accent = 1.0 if s % 8 in (0, 6) else 0.86
                buses["metal"].add(t, metal_cache[key], gain=G["metal"] * metal_lvl * accent)
                midi_events.append((t / spb, 0.2, note, 100, 2))
        if bang:
            dur = 1.0
            key = (root, round(dur, 4))
            if key not in metal_cache:
                metal_cache[key] = dos_fm.metal_power(root, dur, drive=3.2)
            buses["metal"].add(t_bar, metal_cache[key], gain=G["metal"] * 1.35)
            midi_events.append((t_bar / spb, 2.4, root, 110, 2))

        # ---------- FM brass
        if bang:
            key = ("final", cname)
            if key not in brass_cache:
                brass_cache[key] = dos_fm.brass([root + 12] + tri, 2.0, index=1.8)
            buses["brass"].add(t_bar, brass_cache[key], gain=G["brass"] * 1.25)
            for m in [root + 12] + tri:
                midi_events.append((t_bar / spb, 4.0, m, 95, 2))
        elif sec == "bridge":
            key = (cname, "sus")
            if key not in brass_cache:
                brass_cache[key] = dos_fm.brass(tri, 4.0 * spb)
            buses["brass"].add(t_bar, brass_cache[key], gain=G["brass"] * 0.9,
                               pan=0.1 if bar % 2 == 0 else -0.1)
            for m in tri:
                midi_events.append((t_bar / spb, 3.8, m, 85, 2))
        elif sec.startswith("chorus"):
            key = (cname, "stab")
            if key not in brass_cache:
                brass_cache[key] = dos_fm.brass(tri, 0.26)
            for beat in (0.0, 1.5):
                t = t_bar + beat * spb
                buses["brass"].add(t, brass_cache[key],
                                   gain=G["brass"] * 0.8 * (1.0 if beat == 0 else 0.85),
                                   pan=0.15 if beat == 0 else -0.15)
                for m in tri:
                    midi_events.append((t / spb, 0.45, m, 85, 2))

        # ---------- FM electric piano arps
        ep_lvl = 0.0
        if sec == "intro":
            ep_lvl = 0.6
        elif sec in ("verse1", "verse2", "riff"):
            ep_lvl = 0.5
        elif sec.startswith("chorus"):
            ep_lvl = 0.5
        elif sec == "solo":
            ep_lvl = 0.55
        if ep_lvl:
            tones = tri + [tri[0] + 12]
            for k in range(8):
                s = k * 2
                m = tones[EP_IDX[k]]
                t = t_bar + s * spb / 4.0
                if m not in ep_cache:
                    ep_cache[m] = dos_fm.epiano(m, 0.45)
                vel = 0.85 if k in (0, 4) else 0.62
                pan = 0.4 if k % 2 == 0 else -0.4
                buses["epiano"].add(t, ep_cache[m], gain=G["ep"] * ep_lvl * vel, pan=pan)
                midi_events.append((t / spb, 0.4, m, 85, 3))

        # ---------- FM bells
        bell_lvl = 0.0
        if sec == "intro" and kbar >= 1:
            bell_lvl = 0.55
        elif sec == "bridge":
            bell_lvl = 0.85
        elif sec in ("chorus2", "chorus3"):
            bell_lvl = 0.5
        if bell_lvl:
            tones = [tri[0] + 12, tri[1] + 12, tri[2] + 12, tri[0] + 24]
            for k, s in enumerate(range(0, 16, 2)):
                m = tones[BELL_IDX[k]]
                t = t_bar + s * spb / 4.0
                if m not in bell_cache:
                    bell_cache[m] = chip.bell_note(m, 0.6)
                vel = 0.85 if k in (0, 4) else 0.6
                pan = 0.45 if k % 2 == 0 else -0.45
                buses["bells"].add(t, bell_cache[m], gain=G["bell"] * bell_lvl * vel, pan=pan)
                midi_events.append((t / spb, 0.5, m, 90, 5))
        if bang:
            for k, m in enumerate([74, 77, 81, 86, 89, 86, 81, 77]):
                t = t_bar + k * spb / 2.0
                if m not in bell_cache:
                    bell_cache[m] = chip.bell_note(m, 0.8)
                buses["bells"].add(t, bell_cache[m], gain=G["bell"] * 0.75, pan=0.5 if k % 2 == 0 else -0.5)
                midi_events.append((t / spb, 0.5, m, 90, 5))

        # ---------- FM lead melody
        mel, mel_lvl, oct_layer = None, 1.0, 0.0
        if kbar == 0:
            if sec in ("verse1", "verse2"):
                mel, mel_lvl = T2_VERSE_MELODY, 0.9
            elif sec in ("chorus1", "chorus2"):
                mel, mel_lvl = T2_CHORUS_MELODY, 0.95
            elif sec == "chorus3":
                mel, mel_lvl, oct_layer = T2_FINAL_MELODY, 1.0, 0.5
        if mel is not None:
            for (b0, d, m) in mel:
                t = t_bar + b0 * spb
                dur = max(0.07, d * spb * 0.88)
                vib = d >= 0.75
                key = (m, round(dur, 3), vib, round(oct_layer, 2))
                if key not in lead_cache:
                    lead_cache[key] = dos_fm.lead(m, dur, vibrato=vib, octave_layer=oct_layer)
                buses["lead"].add(t, lead_cache[key], gain=G["lead"] * mel_lvl)
                midi_events.append((t / spb, d * 0.85, m, 100, 4))
        if sec == "solo":
            for k, m in enumerate(T2_SOLO[cname]):
                t = t_bar + k * spb / 4.0
                dur = 0.9 * spb / 4.0
                key = (m, round(dur, 3), False, 0.0)
                if key not in lead_cache:
                    lead_cache[key] = dos_fm.lead(m, dur, vibrato=False, drive=1.9)
                vel = 1.0 if k % 4 == 0 else 0.84
                buses["lead"].add(t, lead_cache[key], gain=G["lead"] * 0.95 * vel, pan=0.2 if k % 2 == 0 else -0.2)
                midi_events.append((t / spb, 0.2, m, int(85 + 15 * vel), 4))
        if bang:
            dur = 2.4 * spb * 0.88
            key = (86, round(dur, 3), True, 0.0)
            if key not in lead_cache:
                lead_cache[key] = dos_fm.lead(86, dur, vibrato=True)
            buses["lead"].add(t_bar, lead_cache[key], gain=G["lead"] * 1.05)
            midi_events.append((t_bar / spb, 2.4, 86, 108, 4))

    # ---------- tom fills
    fills = [
        (T2_START["chorus1"] + 7, [(10, "hi", 0.8), (12, "mid", 0.9), (14, "lo", 1.0)]),
        (T2_START["riff"] + 3, [(8, "hi", 0.7), (10, "mid", 0.8), (12, "hi", 0.85), (13, "mid", 0.9), (14, "lo", 0.95), (15, "lo", 1.0)]),
        (T2_START["chorus2"] + 7, [(8, "hi", 0.7), (10, "mid", 0.8), (12, "hi", 0.85), (13, "mid", 0.9), (14, "lo", 0.95), (15, "lo", 1.0)]),
        (T2_START["solo"] + 3, [(10, "hi", 0.8), (12, "mid", 0.9), (14, "lo", 1.0)]),
        (T2_START["chorus3"] + 3, [(8, "hi", 0.75), (10, "mid", 0.85), (12, "hi", 0.9), (13, "mid", 0.95), (14, "lo", 1.0), (15, "lo", 1.0)]),
    ]
    for bar_idx, hits in fills:
        for s, key, g in hits:
            t = bar_idx * bar_s + s * spb / 4.0
            buses["toms"].add(t, TOM[key], gain=G["toms"] * g)
            midi_events.append((t / spb, 0.2, {"hi": 50, "mid": 47, "lo": 45}[key], int(85 + 15 * g), 10))

    # ---------- crashes
    for sec_name, g in (("intro", 0.7), ("verse1", 0.85), ("chorus1", 1.0), ("riff", 1.0),
                        ("verse2", 0.85), ("bridge", 0.7), ("chorus2", 1.0), ("solo", 1.0),
                        ("chorus3", 1.0), ("outro", 0.9)):
        t = T2_START[sec_name] * bar_s
        buses["crash"].add(t, CRASH, gain=G["crash"] * g)
        midi_events.append((t / spb, 0.5, 49, 95, 10))
    bang_t = T2_START["outro"] * bar_s
    buses["crash"].add(bang_t, CRASH, gain=G["crash"] * 1.25)

    # ---------- risers and impacts
    for start_bar, bars, g in ((T2_START["verse1"] + 6, 2, 0.24), (T2_START["bridge"] + 2, 2, 0.24),
                               (T2_START["solo"] + 2, 2, 0.24), (T2_START["chorus3"] + 3, 1, 0.26)):
        buses["fx"].add(start_bar * bar_s, dsp.riser(bars * bar_s), gain=g * G["fx"] / 0.24)
    BOOM = dos_fm.opl_boom(2.4)
    buses["fx"].add(bang_t, BOOM, gain=G["fx"] * 3.5)
    for sec_name, g in (("chorus1", 1.2), ("chorus2", 1.4), ("chorus3", 1.6)):
        buses["fx"].add(T2_START[sec_name] * bar_s, BOOM[: int(1.2 * SR)], gain=G["fx"] * g)

    # ================================================================ mixdown
    if with_vocals:
        vraw, v_events = _vocal_track(n, spb, T2_VOCALS, "T2", verbose)
    else:
        vraw, v_events = np.zeros((n, 2), dtype=np.float64), []
    sc_hard = dsp.sidechain_curve(n, kick_hits, depth=0.6, release=0.10)
    sc_soft = dsp.sidechain_curve(n, kick_hits, depth=0.35, release=0.12)

    kick_bus = dsp.soft_limit(buses["kick"].buf, ceiling=0.98, knee=0.9)
    snare_bus = dsp.hp(buses["snare"].buf, 140.0, 2)
    hats_bus = dsp.hp(buses["hats"].buf, 320.0, 2)
    toms_bus = dsp.hp(buses["toms"].buf, 60.0, 2)
    crash_bus = dsp.hp(buses["crash"].buf, 320.0, 2)

    metal_bus = dsp.hp(dsp.lp(buses["metal"].buf, 4800.0, 2), 70.0, 2) * (0.72 + 0.28 * sc_soft[:, None])
    metal_bus = dsp.with_delay(metal_bus, 0.75 * spb, feedback=0.25, mix=0.12, taps=4, damp=4500.0)
    bass_bus = dsp.lp(dsp.hp(buses["bass"].buf, 32.0, 2), 1600.0, 2) * sc_hard[:, None]
    lead_bus = dsp.hp(buses["lead"].buf, 160.0, 2) * (0.62 + 0.38 * sc_soft[:, None])
    lead_bus = dsp.with_delay(lead_bus, 0.75 * spb, feedback=0.32, mix=0.20, taps=5, damp=5500.0)
    brass_bus = dsp.hp(dsp.lp(buses["brass"].buf, 6500.0, 2), 150.0, 2) * (0.6 + 0.4 * sc_soft[:, None])
    ep_bus = dsp.hp(buses["epiano"].buf, 260.0, 2) * (0.68 + 0.32 * sc_soft[:, None])
    ep_bus = dsp.with_delay(ep_bus, 0.5 * spb, feedback=0.30, mix=0.16, taps=4, damp=6000.0)
    bell_bus = dsp.hp(buses["bells"].buf, 280.0, 2) * (0.72 + 0.28 * sc_soft[:, None])
    bell_bus = dsp.with_delay(bell_bus, 0.75 * spb, feedback=0.38, mix=0.24, taps=5, damp=6500.0)
    fx_bus = buses["fx"].buf.copy()
    vocal_bus = vraw * G["vocal"] * (0.55 + 0.45 * sc_soft[:, None])
    vocal_bus = dsp.with_delay(vocal_bus, 0.75 * spb, feedback=0.34, mix=0.18, taps=5, damp=5000.0)

    ir = dsp.make_ir(duration=2.0, decay=0.45, damp=6000.0)
    send = (0.12 * snare_bus + 0.10 * metal_bus + 0.14 * lead_bus + 0.18 * brass_bus
            + 0.10 * ep_bus + 0.28 * bell_bus + 0.10 * fx_bus + 0.16 * vocal_bus)
    reverb_bus = dsp.with_reverb(send, ir, mix=1.0) - send

    stems = {"metal": metal_bus, "bass": bass_bus, "kick": kick_bus, "snare": snare_bus,
             "hats": hats_bus, "toms": toms_bus, "crash": crash_bus, "lead": lead_bus,
             "brass": brass_bus, "epiano": ep_bus, "bells": bell_bus, "fx": fx_bus,
             "reverb": reverb_bus}
    if with_vocals:
        stems["vocal"] = vocal_bus
    mix = sum(stems.values())
    mix = _master(mix, fade_out_s=0.75 * bar_s, rms_db=-13.5, ceiling_db=-2.5)

    return _write_song(out_dir, T2_STEM, T2_NAME, T2_BPM, mix, stems, midi_events,
                       vocal_bus, v_events, write_stems, verbose, with_vocals)


# ================================================================ 2 samples cut from the songs


def cut_dos_samples(out_dir, songs_dir="songs"):
    """Cut one 8-bar sample loop from each of the two songs."""
    out_dir = Path(out_dir)
    songs_dir = Path(songs_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    made = []
    jobs = [
        (T1_STEM, T1_START["hook2"], T1_START["hook2"] + 8, T1_BAR, "sample_1_fedora_reivi_hook.wav",
         "FEDORA REIVI - hook 2 (bars 36-43)"),
        (T2_STEM, T2_START["chorus2"], T2_START["chorus2"] + 8, T2_BAR, "sample_2_viimeinen_sieni_hook.wav",
         "VIIMEINEN SIENI - chorus 2 (bars 36-43)"),
    ]
    lines = ["CTRL-V - DOS-style tracks: 2 samples cut from the masters (24-bit / 44.1 kHz stereo WAV)", ""]
    for stem, b0, b1, bar_s, fname, desc in jobs:
        wav = songs_dir / f"{stem}.wav"
        data, sr = sf.read(str(wav), always_2d=True)
        a = int(round(b0 * bar_s * sr))
        b = int(round(b1 * bar_s * sr))
        seg = dsp.fade_edges(data[a:b].copy(), 10.0, sr)
        seg = dsp.normalize(seg, dsp.db(-1.5))
        dst = out_dir / fname
        sf.write(str(dst), seg.astype(np.float32), sr, subtype="PCM_24")
        made.append(dst)
        lines.append(f"{fname:40s} {desc:42s} {len(seg) / sr:5.2f} s")
    (out_dir / "README.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return made
