"""CTRL-V - "FEDORA SIENI" mix: FEDORA REIVI + VIIMEINEN SIENI in one track.

A real edit of the two DOS FM instrumentals, made from the released masters:

  * one intro            FEDORA REIVI intro, verse 1, pre 1
  * drop 1               FEDORA REIVI hook 1, riff, hook 2
  * bridge               FEDORA REIVI outro groove + snare roll, then
                         VIIMEINEN SIENI verse 1  (tempo 140 -> 150 BPM,
                         key E minor -> D minor; new riser, boom and impact
                         make the join a lift, not a cut)
  * drop 2               VIIMEINEN SIENI chorus 1, riff, bridge
  * final lift + ending  VIIMEINEN SIENI chorus 3, outro bang, ring-out

Splices sit on bar lines with a short (8 ms) crossfade. New synthesized
sweeteners (risers and impacts from studio/dsp.py) cover the four joins that
are not natural neighbours in the source songs. All 13 source sections are
the same 24-bit masters, so the sound stays DOS FM: no vocals, no lyrics.

The MIDI file is built from the two source MIDI files with the same bar map
and a tempo change at the join (140 -> 150 BPM).

Second pass (_badass): new DOS FM layers on top of the edit - crisp 16th-note
"tch tch tch" hats, new 16th-note FM lead shred riffs (E minor in the FEDORA
riff, D minor in the SIENI riff), a doubled metal riff in the last chorus, and
the BANG, BANG, BANG, BAAAAANG ending. No vocals. No other song is changed.
"""
from __future__ import annotations

from pathlib import Path

import mido
import numpy as np
import soundfile as sf

from . import dsp, pop
from .chip_song import _fade_in, _fade_out, _sample
from .dsp import SR

TITLE = "FEDORA SIENI (FEDORA REIVI + VIIMEINEN SIENI)"
STEM = "CTRL-V_FEDORA_SIENI_MIX"

FED = "CTRL-V_FEDORA_REIVI"
SIE = "CTRL-V_VIIMEINEN_SIENI"
BPM = {FED: 140, SIE: 150}
BAR = {FED: 4.0 * 60.0 / 140.0, SIE: 4.0 * 60.0 / 150.0}          # 1.714286 s, 1.6 s

# (source, bar_from, bar_to, dest_bar_start, label)
SEGMENTS = [
    (FED, 0, 4, 0, "intro"),
    (FED, 4, 12, 4, "verse1"),
    (FED, 12, 16, 12, "pre1"),
    (FED, 16, 24, 16, "hook1"),
    (FED, 24, 28, 24, "riff"),
    (FED, 36, 44, 28, "hook2"),
    (FED, 44, 47, 36, "bridge (groove + roll)"),
    (SIE, 4, 12, 39, "verse1"),
    (SIE, 12, 20, 47, "chorus1"),
    (SIE, 20, 24, 55, "riff"),
    (SIE, 32, 36, 59, "bridge"),
    (SIE, 48, 52, 63, "chorus3"),
    (SIE, 52, 54, 67, "outro (bang + ring-out)"),
]
BARS_TOTAL = 69                      # 39 FEDORA bars (140 BPM) + 30 SIENI bars (150 BPM)
JOIN_BAR = 39                        # dest bar where SIENI starts (150 BPM, tempo change)
BAR_DUR = 4.0 * 60.0 / 140.0         # dest bar length on the FEDORA part
SIE_BAR_DUR = 4.0 * 60.0 / 150.0

# Master targets
RMS_DB = -11.95           # pre-limit RMS (keeps about -11.3 LUFS after the bright layers) (matches the two source masters, about -13.6 dBFS)
CEILING_DB = -2.0         # soft-limit ceiling
TP_DB = -0.5              # true-peak ceiling (4x oversampled check)
XFADE_IN_MS = 6.0
XFADE_OUT_MS = 10.0


def timeline():
    """Return [(src, b0, b1, d0, src_t0, src_t1, t0, t1, label), ...] and total seconds.

    src_t0/src_t1 are the times in the source master; t0/t1 are the times in the mix.
    """
    out = []
    for src, b0, b1, d0, label in SEGMENTS:
        srct0 = b0 * BAR[src]
        srct1 = b1 * BAR[src]
        if src == FED:
            t0 = d0 * BAR_DUR
            t1 = t0 + (b1 - b0) * BAR_DUR
        else:
            t0 = JOIN_BAR * BAR_DUR + (d0 - JOIN_BAR) * SIE_BAR_DUR
            t1 = t0 + (b1 - b0) * SIE_BAR_DUR
        out.append((src, b0, b1, d0, srct0, srct1, t0, t1, label))
    return out, out[-1][7]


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


def _sweeteners(n, tl):
    """New risers, impacts and a sub boom for the four joins (stereo buffer)."""
    buf = np.zeros((n, 2), dtype=np.float64)
    t = {seg[8]: (seg[6], seg[7]) for seg in tl}

    def put(sig, t0, gain, pan=0.0):
        y = dsp.to_stereo(dsp.normalize(sig, 1.0), pan) * gain
        i = _sample(t0)
        j = min(n, i + len(y))
        if i < 0:
            y = y[-i:]
            i = 0
        if j > i:
            buf[i:j] += y[: j - i]

    # 0) pre1 -> hook1 (FEDORA): short riser and impact so drop 1 hits harder
    t_hook1 = t["hook1"][0]
    put(dsp.riser(1.714, seed=47), t_hook1 - 1.714, 0.24)
    put(dsp.impact(dur=1.5, seed=49), t_hook1, 0.28)
    # 1) riff -> hook2 (FEDORA): riser over the last bars of the riff + impact
    t_hook2 = t["hook2"][0]
    put(dsp.riser(2.571), t_hook2 - 2.571, 0.26)
    put(dsp.impact(dur=1.6, seed=51), t_hook2, 0.30)
    # 2) FEDORA roll -> SIENI verse1: riser, sub boom and impact on the join
    t_join = t["verse1"][0]
    put(dsp.riser(1.2, seed=43), t_join - 1.2, 0.20)
    put(pop.boom(), t_join, 0.50)
    put(dsp.impact(dur=1.6, seed=53), t_join, 0.34)
    # 3) SIENI riff -> SIENI bridge: small impact on the lift
    t_br = t["bridge"][0]
    put(dsp.impact(dur=1.4, seed=55), t_br, 0.20)
    # 4) SIENI bridge -> chorus 3: riser over the last bridge bar + impact
    t_ch = t["chorus3"][0]
    put(dsp.riser(1.6, seed=45), t_ch - 1.6, 0.26)
    put(dsp.impact(dur=1.6, seed=57), t_ch, 0.32)
    return buf


# ------------------------------------------------------------------ bad-ass layer
# New "tch tch tch" 16th hats, new FM shred riffs and the big BANG BANG BANG ending.

def dest_bar_t(b):
    """Start time (s) of destination bar b (FEDORA part at 140, SIENI part at 150 BPM)."""
    if b < JOIN_BAR:
        return b * BAR_DUR
    return JOIN_BAR * BAR_DUR + (b - JOIN_BAR) * SIE_BAR_DUR


def dest_spb(b):
    """Seconds per beat in destination bar b."""
    return (BAR_DUR if b < JOIN_BAR else SIE_BAR_DUR) / 4.0


# 16th-note FM lead shred riffs. FEDORA part is in E minor, SIENI riff in D minor.
E_RIFF = [
    [76, 76, 79, 76, 83, 81, 79, 76, 78, 79, 81, 83, 84, 83, 81, 79],
    [76, 79, 83, 86, 83, 79, 83, 86, 88, 86, 83, 79, 81, 83, 86, 88],
    [72, 76, 79, 84, 79, 76, 79, 84, 86, 84, 79, 76, 77, 79, 84, 86],
    [74, 78, 81, 86, 81, 78, 81, 86, 88, 86, 81, 78, 76, 78, 81, 86],
]
E_PICK = [
    [76, None, 76, 79, 83, None, 83, 81, 79, None, 76, 79, 83, 81, 79, 76],
    [76, None, 76, 79, 83, None, 83, 86, 88, 86, 83, 79, 81, 83, 86, 88],
    [88, 86, 83, 81, 79, 81, 83, 86, 88, 86, 83, 81, 79, 78, 76, 76],
]
A_RUN = [81, 85, 88, 85, 81, 85, 88, 85, 93, 88, 85, 81, 76, 81, 85, 88]


def _badass(n, tl, verbose=True):
    """Return (stereo buffer, midi extra events) for the new catch / riff / bang layers.

    tch tch tch : new crisp FM hats on 16ths (with 32nd rolls before the drops)
    riffs       : new 16th-note FM lead shred riffs in E minor (FEDORA) and
                  D minor (SIENI), plus a doubled metal riff in the last chorus
    ending      : BANG, BANG, BANG, BAAAAANG on D minor with kick, snare, crash,
                  metal chord, brass and sub boom
    """
    from . import dos_fm
    from .dos_songs import T2_SOLO

    buf = np.zeros((n, 2), dtype=np.float64)
    extra = []                                  # (t_s, dur_s, note, vel, chn 1-based)

    def put(sig, t0, gain, pan=0.0, midi=None):
        y = dsp.to_stereo(sig, pan) * gain
        i = _sample(t0)
        if i >= n:
            return
        if i < 0:
            y = y[-i:]
            i = 0
        j = min(n, i + len(y))
        if j > i:
            buf[i:j] += y[: j - i]
        if midi is not None:
            extra.append(midi)

    # crisp "tch": OPL closed hat + a slightly longer noise tick so it carries
    TCH = []
    for s in (29, 31, 33):
        op = dos_fm.opl_hat(False, seed=s)
        tk = 0.9 * dsp.hat(duration=0.10, decay=0.030, cutoff=6000.0, seed=s + 5)
        tch = np.zeros(max(len(op), len(tk)))
        tch[: len(op)] += op
        tch[: len(tk)] += tk
        TCH.append(dsp.normalize(tch, 1.0))
    HAT = TCH
    OHAT = dos_fm.opl_hat(True, seed=37)
    lead_cache = {}

    def lead_note(m, dur, gain, t, vel=100, chn=4, vib=False, drive=1.8):
        key = (m, round(dur, 3), vib, drive)
        if key not in lead_cache:
            lead_cache[key] = dos_fm.lead(m, dur, vibrato=vib, drive=drive)
        put(lead_cache[key], t, gain, pan=0.16 if (m % 2) else -0.16,
            midi=(t, dur, m, vel, chn))

    # ---------------- tch tch tch: 16th hats on every bar
    HAT_ENV = {0: 0.0, 1: 0.75, 2: 0.75, 3: 0.80,
               4: 0.88, 5: 0.88, 6: 0.88, 7: 0.88,
               8: 0.88, 9: 0.88, 10: 0.88, 11: 0.88,
               12: 0.85, 13: 0.90, 14: 0.95, 15: 1.00,
               16: 0.95, 17: 0.95, 18: 0.95, 19: 0.95, 20: 0.95, 21: 0.95, 22: 0.95, 23: 0.95,
               24: 0.95, 25: 0.95, 26: 0.95, 27: 0.95,
               28: 1.00, 29: 1.00, 30: 1.00, 31: 1.00, 32: 1.00, 33: 1.00, 34: 1.00, 35: 1.00,
               36: 0.85, 37: 0.85, 38: 0.90,
               39: 0.88, 40: 0.88, 41: 0.88, 42: 0.88, 43: 0.88, 44: 0.88, 45: 0.88, 46: 0.88,
               47: 1.00, 48: 1.00, 49: 1.00, 50: 1.00, 51: 1.00, 52: 1.00, 53: 1.00, 54: 1.00,
               55: 0.95, 56: 0.95, 57: 0.95, 58: 0.95,
               59: 0.80, 60: 0.80, 61: 0.80, 62: 0.90,
               63: 1.00, 64: 1.00, 65: 1.00, 66: 1.00}
    HAT_G = 0.95
    for b in range(1, 67):
        lvl = HAT_ENV.get(b, 0.0)
        if lvl <= 0.0:
            continue
        t_bar, spb = dest_bar_t(b), dest_spb(b)
        accent = (b >= 16)                           # hooks / choruses / riffs: full tch
        for s in range(16):
            if s % 4 == 2:
                vel = 1.00
            elif s % 4 == 0:
                vel = 0.62
            else:
                vel = 0.50 if accent else 0.34
            t = t_bar + s * spb / 4.0
            put(HAT[(b + s) % 3], t, HAT_G * lvl * vel, pan=0.30 if s % 2 == 0 else -0.30,
                midi=(t, 0.05, 42, int(45 + 75 * lvl * vel), 10))
            if accent and s % 4 == 2:
                put(OHAT, t, HAT_G * lvl * 0.45, pan=-0.12)
    # 32nd-note tch rolls on the last beat before the drops and the join
    for b in (15, 38, 62):
        t_bar, spb = dest_bar_t(b), dest_spb(b)
        for k in range(8):
            t = t_bar + 3.0 * spb + k * spb / 8.0
            put(HAT[k % 3], t, HAT_G * (0.35 + 0.09 * k), pan=0.3 if k % 2 == 0 else -0.3,
                midi=(t, 0.03, 42, int(40 + 9 * k), 10))

    # ---------------- new FM shred riffs
    RIFF_G = 0.42
    # FEDORA riff (dest bars 24-27, E minor: Em Em C D)
    for k, bar in enumerate(range(24, 28)):
        t_bar, spb, d16 = dest_bar_t(bar), dest_spb(bar), dest_spb(bar) / 4.0
        for s, m in enumerate(E_RIFF[k]):
            v = 1.0 if s % 4 == 0 else (0.9 if s % 2 == 0 else 0.8)
            lead_note(m, d16 * 0.9, RIFF_G * v, t_bar + s * d16, vel=int(80 + 20 * v))
    # FEDORA bridge pick-up into the roll (dest bars 36-38)
    for k, bar in enumerate(range(36, 39)):
        t_bar, spb, d16 = dest_bar_t(bar), dest_spb(bar), dest_spb(bar) / 4.0
        for s, m in enumerate(E_PICK[k]):
            if m is None:
                continue
            v = 1.0 + 0.08 * k if s % 4 == 0 else 0.85
            lead_note(m, d16 * 0.88, RIFF_G * 0.9 * v, t_bar + s * d16, vel=int(80 + 15 * min(v, 1.2)))
    # SIENI riff (dest bars 55-58, D minor: Dm Dm Bb A): the 16th shred patterns
    for k, bar in enumerate(range(55, 59)):
        t_bar, spb, d16 = dest_bar_t(bar), dest_spb(bar), dest_spb(bar) / 4.0
        pat = [T2_SOLO["Dm"], T2_SOLO["Dm"], T2_SOLO["Bb"], T2_SOLO["A"]][k]
        for s, m in enumerate(pat):
            v = 1.0 if s % 4 == 0 else 0.86
            lead_note(m, d16 * 0.9, RIFF_G * v, t_bar + s * d16, vel=int(80 + 20 * v), drive=1.9)
    # SIENI last chorus: doubled metal power-chord riff (octave up) on 8ths
    for bar in range(63, 67):
        root = [34, 36, 38, 45][bar - 63] + 12           # Bb, C, D, A (octave up)
        t_bar, spb, d8 = dest_bar_t(bar), dest_spb(bar), dest_spb(bar) / 2.0
        for s in range(8):
            m = root + (7 if s in (6, 7) else 0)
            key = ("m", m, round(d8 * 0.85, 4))
            if key not in lead_cache:
                lead_cache[key] = dos_fm.metal_power(m, d8 * 0.85, drive=3.0)
            put(lead_cache[key], t_bar + s * d8, 0.26 * (1.0 if s % 4 == 0 else 0.85),
                pan=-0.2 if s % 2 else 0.2, midi=(t_bar + s * d8, d8 * 0.8, m, 95, 4))
    # pick-up run on A into the ending (dest bar 66, last beat)
    t_bar, spb, d16 = dest_bar_t(66), dest_spb(66), dest_spb(66) / 4.0
    for s in range(4):
        lead_note(A_RUN[12 + s], d16 * 0.9, RIFF_G * 0.95, t_bar + 3.0 * spb + s * d16,
                  vel=98, drive=1.9)

    # ---------------- ending: BANG, BANG, BANG, BAAAAANG
    rng = np.random.default_rng(99)
    kick = dos_fm.opl_kick()
    snare = dos_fm.opl_snare()
    crash = dos_fm.opl_crash(dur=1.4, decay=0.35, seed=37)
    boom_long = dos_fm.opl_boom(2.6)
    boom_short = dos_fm.opl_boom(0.6, decay=0.22)
    metal = dos_fm.metal_power(38, 0.55, drive=3.4)          # D2
    metal_long = dos_fm.metal_power(38, 1.8, drive=3.4)
    brass = dos_fm.brass([50, 62, 65, 69], 0.5, index=1.9)   # D3 D4 F4 A4
    t_end = dest_bar_t(67)
    beat = dest_spb(67)
    bangs = [(t_end, 1.10, False), (t_end + 2 * beat, 1.00, False),
             (t_end + 3 * beat, 1.05, False), (t_end + 4 * beat, 1.30, True)]
    BANG_G = 1.0
    for j, (t, g, full) in enumerate(bangs):
        put(kick, t, 0.95 * g * BANG_G, midi=(t, 0.2, 36, 127, 10))
        put(snare, t, 0.70 * g * BANG_G, midi=(t, 0.15, 38, 125, 10))
        put(crash, t, (0.55 if full else 0.34) * g * BANG_G, midi=(t, 0.4, 49, 118, 10))
        put(metal_long if full else metal, t, (0.62 if full else 0.50) * g * BANG_G,
            midi=(t, 0.6 if not full else 1.8, 38, 120, 4))
        put(boom_long if full else boom_short, t, (0.80 if full else 0.42) * g * BANG_G)
        put(dos_fm.lead(86, 1.9 if full else 0.42, vibrato=full, drive=1.9),
            t, (0.50 if full else 0.40) * g * BANG_G, midi=(t, 0.9 if full else 0.4, 86, 120, 4))
        if full:
            put(brass, t, 0.55 * g * BANG_G)
            for m in (50, 62, 65, 69):
                extra.append((t, 0.5, m, 105, 2))
        else:
            put(brass, t, 0.30 * g * BANG_G)
    if verbose:
        print(f"  bad-ass layer: 16th tch hats (bars 1-66), riffs bars 24-27 / 36-38 / 55-58,"
              f" metal 63-66, 4 ending bangs at {t_end:.3f} s")
    return buf, extra


def _source_master(out_dir, stem):
    x, sr = sf.read(str(Path(out_dir) / f"{stem}.wav"))
    if sr != SR:
        raise RuntimeError(f"unexpected sample rate {sr} in {stem}.wav")
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    return x.astype(np.float64)


def _cut(x, src_t0, src_t1, dst_t0, n_total):
    """Cut [src_t0, src_t1] out of the source master and place it at dst_t0."""
    a = _sample(src_t0)
    b = min(len(x), _sample(src_t1))
    seg = x[a:b].copy()
    seg = dsp.fade_edges(seg, XFADE_IN_MS if a > 0 else 0.0,
                         XFADE_OUT_MS if b < len(x) - 1 else 0.0)
    out = np.zeros((n_total, 2), dtype=np.float64)
    i = _sample(dst_t0)
    j = min(n_total, i + len(seg))
    out[i:j] = seg[: j - i]
    return out


def build_fs_mix(out_dir="songs", verbose=True):
    """Render the merged instrumental. Returns a dict with file paths and stats."""
    out_dir = Path(out_dir)
    tl, total_s = timeline()
    n = _sample(total_s)
    src = {FED: _source_master(out_dir, FED), SIE: _source_master(out_dir, SIE)}
    fid = {FED: 0, SIE: 1}

    mix = np.zeros((n, 2), dtype=np.float64)
    for s, b0, b1, d0, st0, st1, t0, t1, label in tl:
        mix += _cut(src[s], st0, st1, t0, n)
        if verbose:
            print(f"  {'SIE' if s == SIE else 'FED'} bars {b0:2d}-{b1 - 1:2d} -> {t0:7.3f}..{t1:7.3f} s  {label}")
    mix += _sweeteners(n, tl)
    bad, extra = _badass(n, tl, verbose=verbose)
    mix += bad

    # ---- master
    mix = dsp.hp(mix, 28.0, 2)
    _fade_in(mix, 0.02)
    _fade_out(mix, 0.45)
    rms = float(np.sqrt(np.mean(mix ** 2)))
    mix *= dsp.db(RMS_DB) / max(rms, 1e-12)
    mix = dsp.soft_limit(mix, ceiling=dsp.db(CEILING_DB), knee=0.75)
    mix, tp = _true_peak_trim(mix, TP_DB)

    wav_path = out_dir / f"{STEM}.wav"
    sf.write(str(wav_path), mix.astype(np.float32), SR, subtype="PCM_24")

    mid_path = out_dir / f"{STEM}.mid"
    write_merged_midi(mid_path, extra=extra)

    stats = {"duration_s": len(mix) / SR, "bars": BARS_TOTAL,
             "peak": float(np.max(np.abs(mix))), "true_peak": tp,
             "rms": float(np.sqrt(np.mean(mix ** 2)))}
    if verbose:
        print(f"[CTRL-V] '{TITLE}' - {BARS_TOTAL} bars, {stats['duration_s']:.2f} s, "
              f"peak {stats['peak']:.3f}, rms {stats['rms']:.3f}")
    return {"wav": wav_path, "midi": mid_path, "stats": stats}


# ---------------------------------------------------------------------- MIDI

def _read_midi(path):
    """Return (events, programs) from a CTRL-V MIDI file.

    events: list of (tick_on, tick_off, note, velocity, channel 0-9/10)
    programs: dict channel -> program
    """
    mid = mido.MidiFile(str(path))
    events, programs = [], {}
    for tr in mid.tracks:
        tick, on = 0, {}
        for msg in tr:
            tick += msg.time
            if msg.type == "program_change":
                programs.setdefault(msg.channel, msg.program)
            elif msg.type == "note_on" and msg.velocity > 0:
                on.setdefault((msg.channel, msg.note), []).append((tick, msg.velocity))
            elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
                lst = on.get((msg.channel, msg.note))
                if lst:
                    t_on, vel = lst.pop(0)
                    events.append((t_on, tick, msg.note, vel, msg.channel))
    return events, programs


def write_merged_midi(path, ticks_per_beat=480, extra=None):
    """Merge the two source MIDIs with the same bar map and a tempo change at the join.

    extra: new events (t_s, dur_s, note, vel, chn 1-based) from the bad-ass layer.
    """
    out_dir = Path(path).parent
    src = {FED: _read_midi(out_dir / f"{FED}.mid"), SIE: _read_midi(out_dir / f"{SIE}.mid")}
    tpb = ticks_per_beat
    beat_ticks = 4 * tpb

    # per channel: list of (tick, kind, note, vel) with kind 1=on, 0=off
    per_ch = {}
    for s, b0, b1, d0, _label in SEGMENTS:
        events, _programs = src[s]
        lo, hi = b0 * beat_ticks, b1 * beat_ticks
        off = d0 * beat_ticks - lo
        for on, of, note, vel, ch in events:
            if not (lo <= on < hi):
                continue
            chn = ch + 1
            per_ch.setdefault(chn, []).append((on + off, 1, note, vel))
            per_ch.setdefault(chn, []).append((min(of, hi) + off, 0, note, 0))
    programs = {}
    for s in (FED, SIE):
        for ch, prog in src[s][1].items():
            programs.setdefault(ch + 1, prog)

    if extra:
        def to_tick(t_s):
            b = t_s / BAR_DUR if t_s < JOIN_BAR * BAR_DUR else \
                JOIN_BAR + (t_s - JOIN_BAR * BAR_DUR) / SIE_BAR_DUR
            return int(round(b * beat_ticks))

        for t_s, dur_s, note, vel, chn in extra:
            on = to_tick(t_s)
            off = max(on + 1, to_tick(t_s + dur_s))
            per_ch.setdefault(chn, []).append((on, 1, note, vel))
            per_ch.setdefault(chn, []).append((off, 0, note, 0))

    mid = mido.MidiFile(type=1, ticks_per_beat=tpb)
    meta = mido.MidiTrack()
    mid.tracks.append(meta)
    meta.append(mido.MetaMessage("track_name", name="CTRL-V FEDORA SIENI MIX", time=0))
    meta.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(140), time=0))
    meta.append(mido.MetaMessage("time_signature", numerator=4, denominator=4, time=0))
    meta.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(150), time=JOIN_BAR * beat_ticks))
    meta.append(mido.MetaMessage("end_of_track", time=0))

    names = {10: "Drums", 1: "Bass", 2: "Chords", 3: "Arp", 4: "Lead", 5: "Bells"}
    for chn in sorted(per_ch):
        tr = mido.MidiTrack()
        mid.tracks.append(tr)
        tr.append(mido.MetaMessage("track_name", name=names.get(chn, f"Ch {chn}"), time=0))
        ch0 = chn - 1
        if chn != 10:
            tr.append(mido.Message("program_change", channel=ch0, program=programs.get(chn, 0), time=0))
        msgs = sorted(per_ch[chn], key=lambda m: (m[0], m[1]))
        last = 0
        for tick, kind, note, vel in msgs:
            tr.append(mido.Message("note_on" if kind else "note_off", channel=ch0,
                                   note=int(note), velocity=int(max(1, min(127, vel))),
                                   time=tick - last))
            last = tick
        tr.append(mido.MetaMessage("end_of_track", time=0))
    mid.save(str(path))
    return path
