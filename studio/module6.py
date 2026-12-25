"""CTRL-V module-era songs: six new instrumentals in six different styles.

Inspiration: the fast tracker/module game music of the Finnish game "Wings"
(Toni Puronvarsi: PUKE_W02, PUKE_W03), plus all CTRL-V styles we already use:
16-bit chip (PIXEL HEART), DOS FM / OPL (FEDORA REIVI), dance pop (STO LITSA),
techno (PASTE THE FUTURE), soul (AFTERGLOW) and the dark Phobia II game synth.

Six new original songs, each with its own key, tempo and sound:
  1. RAVE WING       A minor, 184 BPM, 72 bars  (1:34)  happy-hardcore rave
  2. SKY MODULE      E minor, 176 BPM, 88 bars  (2:00)  fast tracker module tune
  3. PULSE RUNNER    F minor, 148 BPM, 80 bars  (2:10)  techno + tracker hybrid
  4. FUNK BYTE       A minor, 122 BPM, 64 bars  (2:06)  tracker funk / pop
  5. MIDNIGHT MODEM  D minor,  92 BPM, 48 bars  (2:05)  slow lo-fi chill
  6. NEON STATIC     G minor,  84 BPM, 48 bars  (2:17)  slow dark synthwave

Every builder returns a Mix; render_all() writes WAV + MIDI and the caller
encodes MP3/FLAC. Instrumental only, no vocals.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy.signal import resample_poly
import soundfile as sf

from . import chip, dos_fm, dsp, phobia_song, pop, soul_song
from .chip_song import Bus, _fade_in, _fade_out, _sample
from .dsp import SR
from .midi_export import write_midi
from .phobia_song import _GLUE, _rms_db, _true_peak_trim
from .remix_song import cowbell_hit

BUSES = ["kick", "snare", "hats", "bass", "arp", "stab", "pad", "lead", "bells", "fx"]
ARP16 = [0, 1, 2, 3, 4, 3, 2, 1, 0, 1, 2, 3, 4, 3, 2, 1]
BASS16 = [0, 0, 12, 0, 0, 7, 0, 12, 0, 0, 12, 0, 7, 0, 10, 12]


class Mix:
    """Bar grid, stem buses and MIDI event list for one song."""

    def __init__(self, bars, bpm):
        self.bars = bars
        self.bpm = bpm
        self.spb = 60.0 / bpm
        self.bar = 4.0 * self.spb
        self.step = self.spb / 4.0
        self.n = _sample(bars * self.bar)
        self.b = {k: Bus(self.n) for k in BUSES}
        self.ev = []
        self.hits = []

    def add(self, bus, t, sig, gain=1.0, pan=0.0):
        self.b[bus].add(t, sig, gain, pan)

    def kick(self, t, sig, gain=1.0):
        self.b["kick"].add(t, sig, gain)
        self.hits.append(_sample(t))

    def midi(self, tb, db, note, vel, ch):
        self.ev.append((float(tb), float(db), int(note), int(vel), int(ch)))


def secmap(sections):
    at, b = {}, 0
    for name, length in sections:
        for i in range(length):
            at[b + i] = (name, i, length)
        b += length
    return at, b


def note(cache, key, fn):
    if key not in cache:
        cache[key] = fn()
    return cache[key]


def finish(m, gains, duck, send, rms_db=-12.3, ceiling_db=-2.2, tp_db=-0.7,
           fade_out_s=0.6, fade_in_s=0.02, glue=True, ir_kw=None, verbose=True, label=""):
    """Sidechain, reverb send, sum, glue, master. Returns (mix, stems)."""
    n = m.n
    sc = dsp.sidechain_curve(n, m.hits, depth=0.36, release=0.11) if m.hits else np.ones(n)
    stems, mix = {}, np.zeros((n, 2))
    for k in BUSES:
        buf = m.b[k].buf
        d = duck.get(k, 0.0)
        if d:
            buf = buf * (1.0 - d + d * sc[:, None])
        stems[k] = buf
        g = gains.get(k, 1.0)
        if g:
            mix += buf * g
    if send:
        ir = dsp.make_ir(**(ir_kw or dict(duration=2.2, decay=0.5, damp=5200.0)))
        sd = np.zeros((n, 2))
        for k, a in send.items():
            sd += stems[k] * a
        rev = dsp.with_reverb(sd, ir, mix=1.0) - sd
        stems["reverb"] = rev
        mix += rev
    if glue:
        out = np.asarray(_GLUE(mix.astype(np.float32), SR), dtype=np.float64)
        if out.ndim == 1:
            out = np.stack([out, out], axis=1)
        mix = out
    mix = dsp.hp(mix, 28.0, 2)
    _fade_in(mix, fade_in_s)
    _fade_out(mix, fade_out_s)
    ceil, limtp = dsp.db(ceiling_db), dsp.db(tp_db)
    tp = 0.0
    for _ in range(3):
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
    # The oversampled limiter can leave new intersample peaks after the last
    # downsample (nonlinear limiting above Nyquist). Trim the gain once more so
    # the written file really stays under the true-peak target.
    up = resample_poly(mix, 4, 1, axis=0)
    tp = float(np.max(np.abs(up)))
    if tp > limtp:
        mix = mix * (limtp / tp)
        tp = float(np.max(np.abs(resample_poly(mix, 4, 1, axis=0))))
    mix = np.ascontiguousarray(mix)
    stats = {"bpm": m.bpm, "bars": m.bars, "duration_s": len(mix) / SR,
             "peak": float(np.max(np.abs(mix))), "true_peak": tp,
             "rms": float(np.sqrt(np.mean(mix ** 2))),
             "stems": {k: _rms_db(v) for k, v in stems.items()}}
    if verbose:
        print(f"[CTRL-V] {label}: {m.bars} bars, {stats['duration_s']:.2f} s, "
              f"peak {stats['peak']:.3f}, rms {_rms_db(mix):.1f} dBFS")
        print("    " + " ".join(f"{k} {v:.1f}" for k, v in stats["stems"].items()))
    return mix, stems, stats


# ================================================================ 1. RAVE WING
# A minor / C major, 184 BPM, 72 bars = 93.9 s. Happy-hardcore rave.

RAVE_CH = {
    "Am": dict(root=45, arp=[69, 72, 76, 81], pad=[57, 60, 64, 69]),
    "F":  dict(root=41, arp=[69, 72, 77, 81], pad=[53, 57, 60, 65]),
    "C":  dict(root=36, arp=[72, 76, 79, 84], pad=[48, 55, 60, 64]),
    "G":  dict(root=43, arp=[71, 74, 79, 83], pad=[43, 50, 55, 59]),
}
RAVE_A = [(0, .5, 76), (.5, .5, 76), (1, .5, 81), (1.5, .5, 76), (2, .5, 74), (2.5, .5, 72), (3, .5, 74), (3.5, .5, 76),
          (4, .5, 77), (4.5, .5, 77), (5, .5, 81), (5.5, .5, 77), (6, .5, 76), (6.5, .5, 74), (7, 1, 72),
          (8, .5, 79), (8.5, .5, 79), (9, .5, 84), (9.5, .5, 79), (10, .5, 76), (10.5, .5, 79), (11, 1, 84),
          (12, .5, 83), (12.5, .5, 81), (13, .5, 79), (13.5, .5, 74), (14, .5, 79), (14.5, .5, 81), (15, 1, 83)]
RAVE_HOOK = [(0, .5, 81), (.5, .5, 84), (1, .5, 81), (1.5, .5, 76), (2, 1, 81), (3, .5, 84), (3.5, .5, 83),
             (4, 1, 81), (5, .5, 79), (5.5, .5, 77), (6, .5, 81), (6.5, .5, 84), (7, 1, 81),
             (8, .5, 79), (8.5, .5, 84), (9, .5, 79), (9.5, .5, 76), (10, 1, 79), (11, .5, 84), (11.5, .5, 86),
             (12, 1, 86), (13, .5, 83), (13.5, .5, 79), (14, 1, 74), (15, .5, 79), (15.5, .5, 83)]


def build_rave(spec):
    secs = [("intro", 8), ("A", 16), ("hook1", 16), ("break", 8), ("hook2", 16), ("outro", 8)]
    at, bars = secmap(secs)
    m = Mix(bars, 184)
    spb, step = m.spb, m.step
    prog = []
    for sec, nbar in secs:
        if sec == "break":
            prog += ["F", "G", "Am", "Am", "F", "G", "C", "C"]
        elif sec == "outro":
            prog += ["Am", "F", "C", "G", "Am", "Am", "Am", "Am"]
        else:
            prog += ["Am", "F", "C", "G"] * (nbar // 4)
    KICK, CLAP, HAT, OHAT = pop.dance_kick(), pop.clap_snare(), dsp.hat(), dsp.open_hat()
    SN = dsp.clap(duration=0.22, seed=27, tail=0.04)
    CRASH, BOOM = pop.crash(), pop.boom()
    cache = {}
    bang = 68
    for bar in range(bars):
        sec, kbar, slen = at[bar]
        ch = prog[bar]
        c = RAVE_CH[ch]
        tb = bar * m.bar
        tn = c["arp"] + [c["arp"][0] + 12]
        # pad
        if sec in ("intro", "break") or (sec == "hook1" and kbar < 4) or sec in ("hook2", "A"):
            lv = {"intro": 0.9, "A": 0.5, "break": 1.0, "hook1": 0.65, "hook2": 0.8}[sec]
            pv = note(cache, ("pad", ch), lambda c=c: pop.pad_saw(c["pad"], m.bar, cutoff=1700, attack=0.03, release=0.3))
            m.add("pad", tb, pv, gain=0.36 * lv)
        if sec == "outro" and kbar >= 4:
            if kbar == 4:
                m.kick(tb, KICK, 0.9)
                m.add("fx", tb, CRASH, 0.5)
                m.add("fx", tb, BOOM, 0.8)
                m.add("lead", tb, note(cache, ("end",), lambda q=c["arp"][3]: chip.lead_note(q, 2.4, octave_layer=0.35)), 0.55)
                m.add("stab", tb, note(cache, ("endst",), lambda q=c["arp"][:3]: dsp.stab(q, dur=1.2, cutoff=3400, detune=16)), 0.4)
                m.midi(bar * 4, 0.5, 36, 127, 10)
            continue
        play_kick = not (sec == "intro" and kbar < 4) and not (sec == "break" and kbar < 4)
        # drums
        if play_kick:
            for s in (0, 4, 8, 12):
                m.kick(tb + s * step, KICK, 0.88 if s in (0, 8) else 0.82)
                m.midi(bar * 4 + s / 4, 0.25, 36, 118, 10)
        if sec in ("A", "hook1", "hook2") or (sec in ("intro", "outro") and kbar >= 4):
            for s in (4, 12):
                m.add("snare", tb + s * step, CLAP, 0.78)
                m.midi(bar * 4 + s / 4, 0.25, 39, 112, 10)
            if kbar % 4 == 3:
                for i, s in enumerate((13, 14, 15)):
                    m.add("snare", tb + s * step, SN, 0.30 + 0.12 * i)
        if sec == "break" and kbar >= 7:
            for s in range(0, 16):
                m.add("snare", tb + s * step, SN, 0.34 + 0.035 * s)
        if sec == "intro" and kbar >= 2:
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.30 if s % 4 == 0 else 0.20, pan=0.15)
        elif play_kick:
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.42 if s % 4 == 0 else 0.30, pan=0.15)
            if sec != "intro":
                for s in (2, 6, 10, 14):
                    m.add("hats", tb + s * step, OHAT, 0.40, pan=-0.2)
        if sec == "break" and 4 <= kbar < 7:
            for s in (4, 12):
                m.add("snare", tb + s * step, CLAP, 0.62)
        if kbar == 0 and sec in ("A", "hook1", "hook2"):
            m.add("fx", tb, CRASH, 0.42)
            m.midi(bar * 4, 0.5, 49, 105, 10)
        # bass: offbeat pump + sub on quarters
        if play_kick and not (sec == "intro" and kbar < 4):
            for s in (2, 6, 10, 14):
                y = note(cache, ("pb", ch), lambda c=c: pop.pump_bass(c["root"] + 12, step * 1.85, cutoff=680, drive=2.0))
                m.add("bass", tb + s * step, y, 0.60)
                m.midi(bar * 4 + s / 4, 0.4, c["root"] + 12, 105, 1)
            if sec != "A" or kbar >= 4:
                for s in (0, 4, 8, 12):
                    y = note(cache, ("sub", ch), lambda c=c: dsp.bass_note(c["root"], step * 3.4, cutoff=220, drive=1.2, sub=1.0))
                    m.add("bass", tb + s * step, y, 0.36)
        # arp
        if sec in ("A", "hook1", "hook2", "break", "intro") or (sec == "outro" and kbar < 4):
            g = {"intro": 0.40, "A": 0.40, "hook1": 0.44, "break": 0.50, "hook2": 0.48, "outro": 0.42}[sec]
            for s, idx in enumerate(ARP16):
                y = note(cache, ("arp", tn[idx]), lambda n=tn[idx]: chip.arp_note(n, step * 0.9, duty=0.125))
                v = 1.0 if s % 4 == 0 else (0.8 if s % 2 == 0 else 0.64)
                m.add("arp", tb + s * step, y, g * v, pan=0.3 if s % 2 == 0 else -0.3)
        # stabs + rave chord plucks on the offbeats
        if sec in ("A", "hook1", "hook2") or (sec == "outro" and kbar < 4):
            for s in (2, 6, 10, 14):
                st = note(cache, ("stab", ch), lambda c=c: dsp.stab([n + 12 for n in c["pad"][:3]], dur=0.18, cutoff=3400, detune=15))
                m.add("stab", tb + s * step, st, 0.30)
                if sec in ("hook1", "hook2"):
                    cp = note(cache, ("cp", ch), lambda c=c: pop.chord_pluck([c["arp"][0] + 12, c["arp"][1] + 12, c["arp"][2] + 12], dur=0.16, cutoff=4200))
                    m.add("stab", tb + s * step, cp, 0.30, pan=0.2 if s in (2, 10) else -0.2)
        # hook bells accent
        if sec in ("hook1", "hook2") and kbar % 4 == 0:
            m.add("bells", tb, note(cache, ("bell", ch), lambda c=c: chip.bell_note(c["arp"][3] + 12, 0.8, ratio=3.5, index=2.2, decay=0.3)), 0.30)
    # leads
    lead_plan = []
    for b0 in (8, 12, 16, 20):
        lead_plan.append((b0, RAVE_A, False, 0.46))
    for b0 in (24, 28, 32, 36):
        lead_plan.append((b0, RAVE_HOOK, False, 0.50))
    for b0 in (48, 52, 56, 60):
        lead_plan.append((b0, RAVE_HOOK, True, 0.50))
    lead_plan.append((64, RAVE_HOOK, True, 0.48))
    for b0, phr, layer, g in lead_plan:
        for b, d, nn in phr:
            y = note(cache, ("lead", nn, round(d * spb, 4), layer),
                     lambda mm=nn, dd=d, l=layer: chip.lead_note(mm, dd * spb, duty=0.25, octave_layer=0.35 if l else 0.0))
            m.add("lead", (b0 * 4 + b) * spb, y, g)
            m.midi(b0 * 4 + b, d, nn, 100, 4)
    return m


# ================================================================ 2. SKY MODULE
# E minor, 176 BPM, 88 bars = 120.0 s. Fast tracker/module game tune.

SKY_CH = {
    "Em": dict(root=40, arp=[64, 67, 71, 76], pad=[52, 59, 64, 67]),
    "C":  dict(root=36, arp=[60, 64, 67, 72], pad=[48, 55, 60, 64]),
    "G":  dict(root=43, arp=[62, 67, 71, 74], pad=[43, 50, 55, 59]),
    "D":  dict(root=38, arp=[62, 66, 69, 74], pad=[38, 50, 54, 57]),
    "Am": dict(root=45, arp=[64, 69, 72, 76], pad=[45, 52, 57, 60]),
    "B7": dict(root=35, arp=[66, 71, 75, 78], pad=[47, 51, 54, 57]),
}
SKY_A = [(0, .5, 71), (.5, .5, 71), (1, .5, 74), (1.5, .5, 71), (2, 1, 67), (3, .5, 69), (3.5, .5, 71),
         (4, .5, 72), (4.5, .5, 72), (5, .5, 76), (5.5, .5, 72), (6, 1, 67), (7, .5, 69), (7.5, .5, 72),
         (8, .5, 74), (8.5, .5, 74), (9, .5, 79), (9.5, .5, 74), (10, 1, 71), (11, .5, 72), (11.5, .5, 74),
         (12, 1, 74), (13, .5, 78), (13.5, .5, 81), (14, 1, 78), (15, .5, 74), (15.5, .5, 76)]
SKY_B = [(0, .5, 76), (.5, .5, 76), (1, .5, 72), (1.5, .5, 76), (2, 1, 69), (3, .5, 71), (3.5, .5, 72),
         (4, .5, 76), (4.5, .5, 74), (5, .5, 72), (5.5, .5, 67), (6, 1, 64), (7, .5, 67), (7.5, .5, 72),
         (8, .5, 74), (8.5, .5, 74), (9, .5, 71), (9.5, .5, 74), (10, 1, 79), (11, .5, 78), (11.5, .5, 74),
         (12, .5, 69), (12.5, .5, 74), (13, .5, 78), (13.5, .5, 81), (14, 1, 78), (15, .5, 74), (15.5, .5, 69)]
SKY_HOOK = [(0, .5, 79), (.5, .5, 78), (1, .5, 76), (1.5, .5, 71), (2, 1, 76), (3, .5, 78), (3.5, .5, 79),
            (4, .5, 81), (4.5, .5, 79), (5, .5, 76), (5.5, .5, 72), (6, 1, 76), (7, .5, 79), (7.5, .5, 76),
            (8, .5, 79), (8.5, .5, 78), (9, .5, 74), (9.5, .5, 71), (10, 1, 74), (11, .5, 79), (11.5, .5, 81),
            (12, 1, 78), (13, .5, 81), (13.5, .5, 78), (14, 1, 74), (15, .5, 76), (15.5, .5, 78),
            (16, .5, 79), (.5 + 16, .5, 78), (17, .5, 76), (17.5, .5, 71), (18, 1, 76), (19, .5, 78), (19.5, .5, 79),
            (20, .5, 81), (20.5, .5, 79), (21, .5, 76), (21.5, .5, 72), (22, 1, 76), (23, .5, 81), (23.5, .5, 79),
            (24, .5, 81), (24.5, .5, 79), (25, .5, 76), (25.5, .5, 72), (26, 1, 69), (27, .5, 72), (27.5, .5, 76),
            (28, 1, 75), (29, .5, 78), (29.5, .5, 83), (30, 1, 78), (31, .5, 75), (31.5, .5, 71)]


def build_sky(spec):
    secs = [("intro", 8), ("A1", 16), ("B1", 16), ("hook1", 16), ("break", 8), ("hook2", 16), ("outro", 8)]
    at, bars = secmap(secs)
    m = Mix(bars, 176)
    spb, step = m.spb, m.step
    prog = (_prog(["Em", "C", "G", "D"] * 2) + _prog(["Em", "C", "G", "D"] * 4)
            + _prog(["Am", "C", "G", "D"] * 4) + _prog(["Em", "C", "G", "D", "Em", "C", "Am", "B7"] * 2)
            + ["C", "D", "Em", "G", "C", "D", "B7", "B7"] + _prog(["Em", "C", "G", "D", "Em", "C", "Am", "B7"] * 2)
            + ["Em", "C", "G", "D", "Em", "Em", "Em", "Em"])
    assert len(prog) == bars, len(prog)
    KICK = dsp.kick(duration=0.30, f_start=165.0, f_end=50.0, pitch_decay=0.028, amp_decay=0.12, drive=2.1, click=0.36)
    SN, HAT, OHAT = chip.snare(0.20), chip.hat(False), chip.hat(True)
    CRASH, BOOM = pop.crash(), pop.boom()
    cache = {}
    bang = 84
    for bar in range(bars):
        sec, kbar, slen = at[bar]
        ch = prog[bar]
        c = SKY_CH[ch]
        tb = bar * m.bar
        tn = c["arp"] + [c["arp"][0] + 12]
        # pad
        if sec in ("intro", "break") or sec in ("hook1", "hook2") or (sec == "outro" and kbar < 4):
            lv = {"intro": 0.65, "break": 0.95, "hook1": 0.6, "hook2": 0.7, "outro": 0.7}[sec]
            pv = note(cache, ("pad", ch), lambda c=c: pop.pad_saw(c["pad"], m.bar, cutoff=2000, attack=0.02, release=0.25))
            m.add("pad", tb, pv, gain=0.30 * lv)
        if bar == bang:
            m.kick(tb, KICK, 0.95)
            m.add("fx", tb, CRASH, 0.5)
            m.add("fx", tb, BOOM, 0.8)
            m.add("lead", tb, note(cache, ("end",), lambda q=c["arp"][3]: dsp.lead_note(q, 2.2, cutoff=5000)), 0.52)
            m.add("lead", tb, note(cache, ("end2",), lambda q=c["arp"][3]: dsp.lead_note(q, 2.2, cutoff=5000)), 0.30)
            m.add("stab", tb, note(cache, ("endst",), lambda q=c["arp"]: dsp.stab(q, dur=1.1, cutoff=3200)), 0.36)
            m.midi(bar * 4, 0.5, 36, 127, 10)
            continue
        if bar > bang:
            continue
        # drums
        full = sec in ("A1", "B1", "hook1", "hook2")
        if full or (sec == "intro" and kbar >= 4) or (sec == "outro" and kbar < 4):
            ks = [0, 8] if (sec == "intro") else ([0, 3, 10] if (bar % 2 == 0) else [0, 10])
            for s in ks:
                m.kick(tb + s * step, KICK, 0.88 if s == 0 else 0.80)
                m.midi(bar * 4 + s / 4, 0.25, 36, 115, 10)
        if full or (sec == "outro" and kbar < 4):
            sg = 0.66 if sec in ("A1", "B1") else 0.76
            for s in (4, 12):
                m.add("snare", tb + s * step, SN, sg)
                m.midi(bar * 4 + s / 4, 0.25, 38, 110, 10)
            if bar % 2 == 1:
                m.add("snare", tb + 15 * step, SN, 0.26)
            if kbar % 8 == 7:
                for i, s in enumerate(range(8, 16)):
                    m.add("snare", tb + s * step, SN, 0.30 + 0.06 * i)
        if sec == "break" and kbar >= 6:
            for s in range(8 if kbar == 6 else 0, 16):
                m.add("snare", tb + s * step, SN, 0.30 + 0.035 * (s + (8 if kbar == 7 else 0)))
        # hats
        if sec != "break" and not (sec == "intro" and kbar < 2):
            g = 0.78 if sec == "intro" else 1.0
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, (0.34 if s % 4 == 0 else 0.24) * g, pan=0.18)
            if sec in ("A1", "B1", "hook1", "hook2", "outro"):
                for s in range(1, 16, 2):
                    m.add("hats", tb + s * step, HAT, 0.16, pan=-0.16)
                for s in (6, 14):
                    m.add("hats", tb + s * step, OHAT, 0.26, pan=-0.2)
        if kbar == 0 and sec in ("A1", "B1", "hook1", "hook2"):
            m.add("fx", tb, CRASH, 0.42)
            m.midi(bar * 4, 0.5, 49, 105, 10)
        # bass
        if (full or (sec == "intro" and kbar >= 4) or (sec == "outro" and kbar < 4)):
            if sec == "intro" and kbar < 8:
                for s in range(0, 16, 2):
                    nn = c["root"] + (12 if s in (6, 14) else 0)
                    y = note(cache, ("b8", nn), lambda q=nn: dsp.bass_note(q, step * 1.8, cutoff=520, drive=1.6, sub=0.55))
                    m.add("bass", tb + s * step, y, 0.58 * (1.0 if s % 4 == 0 else 0.8))
            else:
                for s, off in enumerate(BASS16):
                    nn = c["root"] + off
                    y = note(cache, ("b16", nn), lambda q=nn: dsp.bass_note(q, step * 0.85, cutoff=560, drive=1.7, sub=0.55))
                    v = 1.0 if s % 4 == 0 else 0.82
                    m.add("bass", tb + s * step, y, 0.58 * v)
                    m.midi(bar * 4 + s / 4, 0.2, nn, int(55 + 45 * v), 1)
        if sec == "break" and kbar >= 2:
            for s in range(0, 16, 2):
                y = note(cache, ("b8", c["root"]), lambda q=c["root"]: dsp.bass_note(q, step * 1.8, cutoff=520, drive=1.6, sub=0.55))
                m.add("bass", tb + s * step, y, 0.30 * (1.0 if s % 4 == 0 else 0.8))
        # arp
        if sec != "break" or kbar >= 2:
            g = {"intro": 0.42, "A1": 0.40, "B1": 0.42, "hook1": 0.46, "break": 0.46, "hook2": 0.48, "outro": 0.44}[sec]
            if sec == "intro" and kbar < 2:
                g = 0.40
            for s, idx in enumerate(ARP16):
                y = note(cache, ("arp", tn[idx]), lambda q=tn[idx]: chip.arp_note(q, step * 0.9, duty=0.125))
                v = 1.0 if s % 4 == 0 else (0.8 if s % 2 == 0 else 0.64)
                m.add("arp", tb + s * step, y, g * v, pan=0.3 if s % 2 == 0 else -0.3)
        # chord plucks in hooks
        if sec in ("hook1", "hook2") or (sec == "outro" and kbar < 4):
            for s in (2, 6, 10, 14):
                cp = note(cache, ("cp", ch), lambda c=c: pop.chord_pluck([c["arp"][0], c["arp"][1], c["arp"][2]], dur=0.15, cutoff=3600))
                m.add("stab", tb + s * step, cp, 0.28, pan=0.22 if s in (2, 10) else -0.22)
        # bells
        if sec == "break":
            for bt, idx in ((0, 3), (1.5, 2), (2.5, 3), (3.0, 1)):
                m.add("bells", tb + bt * spb, note(cache, ("bell", tn[idx]), lambda q=tn[idx]: chip.bell_note(q + 12, 0.9, ratio=3.5, index=2.3, decay=0.32)), 0.34)
        elif sec in ("hook1", "hook2") and kbar % 4 == 0:
            m.add("bells", tb, note(cache, ("bellh", ch), lambda c=c: chip.bell_note(c["arp"][3], 0.8, ratio=3.5, index=2.2, decay=0.3)), 0.26)
    # leads
    lead_plan = []
    for b0 in (8, 12, 16, 20):
        lead_plan.append((b0, SKY_A, None))
    for b0 in (24, 28, 32, 36):
        lead_plan.append((b0, SKY_B, None))
    for b0 in (40, 48, 56, 64, 72):
        lead_plan.append((b0, SKY_HOOK, 12 if b0 in (72,) else None))
    lead_plan.append((80, [n for n in SKY_HOOK if n[0] < 16], None))
    for b0, phr, octv in lead_plan:
        for b, d, nn in phr:
            y = note(cache, ("lead", nn, round(d * spb, 4)), lambda q=nn, dd=d: dsp.lead_note(q, dd * spb, cutoff=5000))
            m.add("lead", (b0 * 4 + b) * spb, y, 0.50)
            m.midi(b0 * 4 + b, d, nn, 98, 4)
            if octv:
                y2 = note(cache, ("lead", nn + octv, round(d * spb, 4)), lambda q=nn + octv, dd=d: dsp.lead_note(q, dd * spb, cutoff=5000))
                m.add("lead", (b0 * 4 + b) * spb, y2, 0.26)
    return m


def _prog(parts):
    out = []
    for p in parts:
        out += p if isinstance(p, list) else [p]
    return out


# ================================================================ 3. PULSE RUNNER
# F minor, 148 BPM, 80 bars = 129.7 s. Techno + tracker hybrid.

PULSE_CH = {
    "Fm":  dict(root=41, arp=[65, 68, 72, 77], pad=[41, 53, 56, 60]),
    "Db":  dict(root=37, arp=[65, 68, 73, 77], pad=[37, 49, 53, 56]),
    "Bbm": dict(root=34, arp=[65, 70, 73, 77], pad=[46, 49, 53, 58]),
    "Eb":  dict(root=39, arp=[67, 70, 75, 79], pad=[39, 51, 55, 58]),
}
PULSE_LEAD = [(0, .75, 72), (.75, .75, 70), (1.5, .5, 68), (2, 1, 72), (3, .5, 75), (3.5, .5, 72),
              (4, 1, 73), (5, .5, 72), (5.5, .5, 68), (6, 1.5, 65), (7.5, .5, 68),
              (8, .75, 70), (8.75, .75, 73), (9.5, .5, 70), (10, 1, 75), (11, .5, 73), (11.5, .5, 70),
              (12, 1, 70), (13, .5, 72), (13.5, .5, 70), (14, 1.5, 67), (15.5, .5, 70),
              (16, .75, 72), (16.75, .75, 70), (17.5, .5, 68), (18, 1, 72), (19, .5, 75), (19.5, .5, 77),
              (20, 1, 75), (21, .5, 72), (21.5, .5, 75), (22, 1.5, 73), (23.5, .5, 72),
              (24, 1, 70), (25, .5, 73), (25.5, .5, 77), (26, 1, 80), (27, .5, 77), (27.5, .5, 75),
              (28, 1, 75), (29, .5, 72), (29.5, .5, 70), (30, 1.5, 67), (31.5, .5, 70)]
PULSE_BASS = [(0, 0), (1, 0), (2, 12), (4, 0), (5, 0), (6, 12), (8, 0), (9, 0), (10, 12), (12, 0), (13, 7), (14, 12)]


def build_pulse(spec):
    secs = [("intro", 8), ("build", 8), ("drop1", 16), ("break", 8), ("groove", 8),
            ("drop2", 16), ("build2", 8), ("drop3", 8)]
    at, bars = secmap(secs)
    m = Mix(bars, 148)
    spb, step = m.spb, m.step
    prog = ["Fm", "Db", "Bbm", "Eb"] * (bars // 4)
    KICK = dsp.kick()
    CLAP, HAT, OHAT = pop.clap_snare(), dsp.hat(), dsp.open_hat()
    SN = dsp.clap(duration=0.22, seed=27, tail=0.04)
    CRASH, BOOM = pop.crash(), pop.boom()
    cache = {}
    bang = 78
    for bar in range(bars):
        sec, kbar, slen = at[bar]
        ch = prog[bar]
        c = PULSE_CH[ch]
        tb = bar * m.bar
        tn = c["arp"] + [c["arp"][0] + 12]
        drop = sec in ("drop1", "drop2", "drop3")
        # choir pad
        if drop or sec in ("break", "build2") or (sec == "groove" and kbar >= 4):
            lv = {"drop1": 0.55, "drop2": 0.62, "drop3": 0.66, "break": 0.95, "build2": 0.55, "groove": 0.44}[sec]
            cv = note(cache, ("choir", ch), lambda c=c: dsp.lp(phobia_song.dark_choir(c["pad"] + [c["pad"][-1] + 12], m.bar), 3000.0, 2))
            m.add("pad", tb, cv, gain=0.44 * lv)
        if bar == bang:
            m.kick(tb, KICK, 0.92)
            m.add("fx", tb, CRASH, 0.5)
            m.add("fx", tb, BOOM, 0.8)
            tc = PULSE_CH["Fm"]
            m.add("lead", tb, note(cache, ("end",), lambda q=tc["arp"][3]: phobia_song.fm_lead(q, 2.2, layer=True)), 0.50)
            m.add("stab", tb, note(cache, ("endst",), lambda p=tc["pad"]: dsp.stab([p[1], p[2], p[3], p[1] + 12], dur=1.0, cutoff=3000)), 0.36)
            m.midi(bar * 4, 0.5, 36, 127, 10)
            continue
        if bar > bang:
            continue
        # drums
        if sec == "break":
            if kbar >= 6:
                for s in (range(8, 16) if kbar == 6 else range(0, 16)):
                    m.add("snare", tb + s * step, SN, 0.30 + 0.035 * (s + (8 if kbar == 7 else 0)))
        else:
            for s in (0, 4, 8, 12):
                m.kick(tb + s * step, KICK, 0.90 if s in (0, 8) else 0.84)
                m.midi(bar * 4 + s / 4, 0.25, 36, 118, 10)
            if drop or sec == "groove":
                cg = 0.78 if drop else 0.58
                for s in (4, 12):
                    m.add("snare", tb + s * step, CLAP, cg)
                    m.midi(bar * 4 + s / 4, 0.25, 39, 110, 10)
            if sec in ("build", "build2") and kbar >= 4:
                for s in (range(0, 16, 2) if kbar < 6 else range(0, 16)):
                    m.add("snare", tb + s * step, SN, 0.26 + 0.012 * s + 0.08 * (kbar - 4))
            for s in (2, 6, 10, 14):
                m.add("hats", tb + s * step, OHAT, 0.30, pan=-0.2)
            if sec not in ("intro",) or kbar >= 2:
                for s in range(0, 16):
                    v = 0.34 if s % 4 == 0 else 0.20
                    m.add("hats", tb + s * step, HAT, v, pan=0.18 if s % 2 == 0 else -0.18)
        if kbar == 0 and drop:
            m.add("fx", tb, CRASH, 0.44)
            m.midi(bar * 4, 0.5, 49, 105, 10)
        # bass
        if sec != "break":
            if sec == "intro" and kbar < 4:
                for s in range(0, 16, 2):
                    nn = c["root"] + (12 if s in (6, 14) else 0)
                    y = note(cache, ("b8", nn), lambda q=nn: dsp.bass_note(q, step * 1.8, cutoff=520, drive=1.7, sub=0.65))
                    m.add("bass", tb + s * step, y, 0.56 * (1.0 if s % 4 == 0 else 0.8))
            elif sec == "intro" and kbar < 6:
                for s, off in enumerate(BASS16):
                    nn = c["root"] + off
                    y = note(cache, ("b16", nn), lambda q=nn: dsp.bass_note(q, step * 0.85, cutoff=560, drive=1.8, sub=0.65))
                    m.add("bass", tb + s * step, y, 0.56 * (1.0 if s % 4 == 0 else 0.82))
            else:
                for s, off in PULSE_BASS:
                    nn = c["root"] + off
                    y = note(cache, ("b16", nn), lambda q=nn: dsp.bass_note(q, step * 0.85, cutoff=580, drive=1.85, sub=0.65))
                    v = 1.0 if s % 4 == 0 else 0.84
                    m.add("bass", tb + s * step, y, 0.58 * v)
                    m.midi(bar * 4 + s / 4, 0.2, nn, int(55 + 45 * v), 1)
        # arp
        if sec != "break" and not (sec == "intro" and kbar < 4):
            g = {"intro": 0.48, "build": 0.55, "drop1": 0.56, "groove": 0.52, "drop2": 0.60, "build2": 0.62, "drop3": 0.62}[sec]
            for s, idx in enumerate(ARP16):
                y = note(cache, ("arp", tn[idx]), lambda q=tn[idx]: chip.arp_note(q, step * 0.9, duty=0.125))
                v = 1.0 if s % 4 == 0 else (0.8 if s % 2 == 0 else 0.64)
                m.add("arp", tb + s * step, y, g * v, pan=0.3 if s % 2 == 0 else -0.3)
        elif sec == "break" and kbar >= 2:
            for s, idx in enumerate(ARP16):
                y = note(cache, ("arp", tn[idx]), lambda q=tn[idx]: chip.arp_note(q, step * 0.9, duty=0.125))
                m.add("arp", tb + s * step, y, 0.44 * (1.0 if s % 4 == 0 else 0.7), pan=0.3 if s % 2 == 0 else -0.3)
        # stabs
        if drop or sec == "groove" or (sec in ("build", "build2") and kbar >= 4):
            sg = 0.40 if drop else 0.30
            for s in (2, 6, 10, 14):
                st = note(cache, ("stab", ch), lambda c=c: dsp.stab([n + 12 for n in c["pad"][:3]], dur=0.16, cutoff=2900, detune=11))
                m.add("stab", tb + s * step, st, sg)
        # bells
        if sec == "break":
            for bt, idx in ((0, 3), (1.5, 2), (2.5, 3), (3.0, 1)):
                m.add("bells", tb + bt * spb, note(cache, ("bell", tn[idx]), lambda q=tn[idx]: chip.bell_note(q + 12, 0.9, ratio=3.5, index=2.3, decay=0.32)), 0.30)
        if drop and kbar % 4 == 0:
            m.add("bells", tb, note(cache, ("bellh", ch), lambda c=c: chip.bell_note(c["arp"][3], 0.8, ratio=3.5, index=2.2, decay=0.3)), 0.26)
    # lead
    lead_plan = [(16, None), (24, None), (48, None), (56, 12), (72, 12)]
    for b0, octv in lead_plan:
        for b, d, nn in PULSE_LEAD:
            y = note(cache, ("lead", nn, round(d * spb, 4), octv is not None),
                     lambda q=nn, dd=d, l=octv is not None: phobia_song.fm_lead(q, dd * spb, layer=l))
            m.add("lead", (b0 * 4 + b) * spb, y, 0.44)
            m.midi(b0 * 4 + b, d, nn, 98, 4)
            if octv:
                y2 = note(cache, ("lead", nn + octv, round(d * spb, 4), False),
                          lambda q=nn + octv, dd=d: phobia_song.fm_lead(q, dd * spb, layer=False))
                m.add("lead", (b0 * 4 + b) * spb, y2, 0.24)
    return m


# ================================================================ 4. FUNK BYTE
# A minor (Dorian vamp), 122 BPM, 64 bars = 125.9 s. Tracker funk / pop.

FUNK_CH = {
    "Am7": dict(root=45, arp=[69, 72, 76, 79], ep=[57, 60, 64, 67]),
    "D7":  dict(root=38, arp=[62, 66, 69, 72], ep=[50, 54, 57, 60]),
    "F":   dict(root=41, arp=[65, 69, 72, 77], ep=[53, 57, 60, 65]),
    "G":   dict(root=43, arp=[67, 71, 74, 79], ep=[55, 59, 62, 67]),
    "Am":  dict(root=45, arp=[69, 72, 76, 81], ep=[57, 60, 64, 69]),
}
FUNK_A = [(0, .5, 72), (.5, .5, 72), (1, .25, 74), (1.5, .5, 76), (2, 1, 69), (3, .5, 72), (3.5, .5, 74),
          (4, .5, 74), (4.5, .5, 74), (5, .25, 76), (5.5, .5, 78), (6, 1, 74), (7, .5, 72), (7.5, .5, 69),
          (8, .5, 72), (8.5, .5, 72), (9, .25, 74), (9.5, .5, 76), (10, 1, 79), (11, .5, 76), (11.5, .5, 74),
          (12, 1, 74), (13, .5, 72), (13.5, .5, 74), (14, 1.5, 69), (15.5, .5, 72)]
FUNK_HOOK = [(0, 1, 81), (1, .5, 79), (1.5, .5, 77), (2, .5, 79), (2.5, .5, 81), (3, 1, 84),
             (4, 1, 83), (5, .5, 81), (5.5, .5, 79), (6, .5, 81), (6.5, .5, 83), (7, 1, 86),
             (8, 1.5, 84), (9.5, .5, 81), (10, 1, 79), (11, .5, 76), (11.5, .5, 79),
             (12, 1, 81), (13, .5, 79), (13.5, .5, 76), (14, 2, 76)]
FUNK_BASS = [(0, 0, 1), (2, 0, 1), (3, 12, 1), (6, 0, 1), (7, 10, 1), (8, 0, 1),
             (10, 12, 1), (11, 7, 1), (14, 10, 1), (15, 12, 1)]


def build_funk(spec):
    secs = [("intro", 4), ("A1", 8), ("hook1", 8), ("A2", 8), ("B", 8), ("hook2", 8),
            ("break", 4), ("hook3", 8), ("outro", 8)]
    at, bars = secmap(secs)
    m = Mix(bars, 122)
    spb, step = m.spb, m.step
    prog = (["Am7", "Am7", "D7", "D7"] + ["Am7", "D7", "Am7", "D7"] * 2 + ["F", "G", "Am7", "Am7"] * 2
            + ["Am7", "D7", "Am7", "D7"] * 2 + ["F", "F", "G", "G", "Am", "Am", "D7", "D7"]
            + ["F", "G", "Am7", "Am7"] * 2 + ["D7", "D7", "Am7", "Am7"]
            + ["F", "G", "Am7", "Am7"] * 2
            + ["Am7", "D7", "Am7", "D7", "Am7", "Am7", "Am7", "Am7"])
    assert len(prog) == bars, len(prog)
    KICK = dsp.kick(duration=0.32, f_start=160.0, f_end=50.0, pitch_decay=0.03, amp_decay=0.13, drive=2.0, click=0.35)
    SN, CLAP = chip.snare(0.20, seed=9), dsp.clap(duration=0.24, seed=23, tail=0.06)
    HAT, OHAT = chip.hat(False), chip.hat(True)
    COW = cowbell_hit(freq=545.0)
    CRASH, BOOM = pop.crash(), pop.boom()
    cache = {}
    bang = 60
    for bar in range(bars):
        sec, kbar, slen = at[bar]
        ch = prog[bar]
        c = FUNK_CH[ch]
        tb = bar * m.bar
        tn = c["arp"] + [c["arp"][0] + 12]
        groove = sec in ("A1", "A2", "B", "hook1", "hook2", "hook3") or (sec == "outro" and kbar < 4)
        if bar == bang:
            m.kick(tb, KICK, 0.92)
            m.add("fx", tb, CRASH, 0.5)
            m.add("fx", tb, BOOM, 0.8)
            tc = FUNK_CH["Am7"]
            m.add("lead", tb, note(cache, ("end",), lambda q=tc["arp"][0] + 12: chip.lead_note(q, 3.4, octave_layer=0.3)), 0.52)
            m.add("stab", tb, note(cache, ("endst",), lambda c0=tc: dos_fm.brass([c0["root"], c0["ep"][0], c0["ep"][1], c0["ep"][2], c0["ep"][0] + 12, c0["ep"][2] + 12], dur=6.0, index=1.25)), 0.56)
            m.add("stab", tb, note(cache, ("endep",), lambda q=tc["ep"][0] + 12: soul_song.ep_note(q, 5.5, bright=1.0)), 0.40)
            m.add("bass", tb, note(cache, ("endb",), lambda q=tc["root"] - 12: dos_fm.slap_bass(q, 3.0, drive=1.7)), 0.62)
            m.add("arp", tb + 8 * step, note(cache, ("enda",), lambda q=tc["arp"][0] + 12: chip.arp_note(q, step * 6, duty=0.25)), 0.30)
            m.midi(bar * 4, 0.5, 36, 127, 10)
            continue
        if bar > bang:
            continue
        # drums
        if groove or (sec == "intro" and kbar >= 2):
            ks = [0, 8] if (sec == "intro") else ([0, 6, 10] if bar % 2 == 0 else [0, 3, 10])
            for s in ks:
                m.kick(tb + s * step, KICK, 0.88 if s == 0 else 0.80)
                m.midi(bar * 4 + s / 4, 0.25, 36, 115, 10)
            if groove:
                sg = 0.58 if sec in ("A1", "A2") else 0.70
                for s in (4, 12):
                    m.add("snare", tb + s * step, CLAP, sg)
                    m.add("snare", tb + s * step, SN, sg * 0.72)
                    m.midi(bar * 4 + s / 4, 0.25, 38, 110, 10)
                if bar % 2 == 1:
                    m.add("snare", tb + 15 * step, SN, 0.24)
                if kbar % 8 == 7:
                    for i, s in enumerate((13, 14, 15)):
                        m.add("snare", tb + s * step, SN, 0.30 + 0.12 * i)
            if sec != "intro" or kbar >= 2:
                for s in range(0, 16, 2):
                    m.add("hats", tb + s * step, HAT, 0.34 if s % 4 == 0 else 0.22, pan=0.18)
            if sec not in ("intro",):
                for s in range(1, 16, 2):
                    m.add("hats", tb + s * step, HAT, 0.15, pan=-0.16)
                m.add("hats", tb + 14 * step, OHAT, 0.26, pan=-0.2)
            if sec in ("hook1", "hook2", "hook3", "B", "break") or (sec == "outro" and kbar < 4):
                for s in (2, 10):
                    m.add("hats", tb + s * step, COW, 0.30 if s == 2 else 0.24, pan=0.3)
        if sec == "break":
            for s in (0, 6, 10):
                m.kick(tb + s * step, KICK, 0.86)
                m.midi(bar * 4 + s / 4, 0.25, 36, 112, 10)
            for s in (4, 12):
                m.add("snare", tb + s * step, CLAP, 0.66)
        if kbar == 0 and sec in ("A1", "hook1", "A2", "B", "hook2", "hook3"):
            m.add("fx", tb, CRASH, 0.40)
            m.midi(bar * 4, 0.5, 49, 102, 10)
        # slap bass
        if groove or sec == "break" or sec == "intro":
            steps = [(0, 0, 1), (8, 0, 2), (14, 12, 1)] if (sec == "intro" and kbar == 0) else FUNK_BASS
            for s, off, dl in steps:
                nn = c["root"] + off
                y = note(cache, ("slap", nn, dl), lambda q=nn, d=dl: dos_fm.slap_bass(q, step * d * 0.95, drive=1.9))
                v = 1.0 if s in (0, 6, 8, 10) else 0.84
                m.add("bass", tb + s * step, y, 0.60 * v)
                m.midi(bar * 4 + s / 4, 0.22 * dl, nn, int(55 + 45 * v), 1)
        # EP comping
        if True:
            eg = 0.44 if groove or sec == "break" else 0.40
            for s, dl in ((0, 6.0), (10, 4.5)):
                if sec == "B" and s == 10:
                    continue
                for i, nn in enumerate(c["ep"]):
                    y = note(cache, ("ep", nn), lambda q=nn: soul_song.ep_note(q, 1.4 * spb, bright=1.05))
                    m.add("stab", tb + s * step + i * 0.012, y, eg)
                m.midi(bar * 4 + s / 4, 1.2, c["ep"][0], 80, 2)
        # brass stabs
        if sec in ("hook1", "hook2", "hook3", "B") or sec == "break" or (sec == "outro" and kbar < 4):
            for s in ((6, 14) if sec != "break" else (4, 12)):
                y = note(cache, ("br", ch), lambda c=c: dos_fm.brass(c["ep"], dur=0.18, index=1.6))
                m.add("stab", tb + s * step, y, 0.34)
        # arp
        if groove or (sec == "intro" and kbar >= 1) or sec == "break":
            g = {"intro": 0.30, "A1": 0.34, "A2": 0.36, "B": 0.40, "hook1": 0.40, "hook2": 0.42, "hook3": 0.42, "break": 0.44, "outro": 0.40}[sec]
            for s, idx in enumerate(ARP16):
                y = note(cache, ("arp", tn[idx]), lambda q=tn[idx]: chip.arp_note(q, step * 0.9, duty=0.125))
                v = 1.0 if s % 4 == 0 else (0.8 if s % 2 == 0 else 0.64)
                m.add("arp", tb + s * step, y, g * v, pan=0.3 if s % 2 == 0 else -0.3)
        # bells
        if sec == "intro" or (sec == "B" and kbar % 2 == 0):
            for bt, idx in ((0, 3), (1.5, 2), (2.5, 3)):
                m.add("bells", tb + bt * spb, note(cache, ("bell", tn[idx]), lambda q=tn[idx]: chip.bell_note(q + 12, 0.8, ratio=3.5, index=2.2, decay=0.3)), 0.28)
    # lead
    lead_plan = [(4, FUNK_A, False), (8, FUNK_A, False), (12, FUNK_HOOK, False), (16, FUNK_HOOK, False),
                 (20, FUNK_A, False), (24, FUNK_A, False), (36, FUNK_HOOK, False), (40, FUNK_HOOK, True),
                 (48, FUNK_HOOK, False), (52, FUNK_HOOK, True),
                 (56, [n for n in FUNK_HOOK if n[0] < 8], False), (58, [n for n in FUNK_HOOK if n[0] < 8], True)]
    for b0, phr, layer in lead_plan:
        for b, d, nn in phr:
            y = note(cache, ("lead", nn, round(d * spb, 4), layer),
                     lambda q=nn, dd=d, l=layer: chip.lead_note(q, dd * spb, duty=0.25, octave_layer=0.3 if l else 0.0))
            m.add("lead", (b0 * 4 + b) * spb, y, 0.46)
            m.midi(b0 * 4 + b, d, nn, 100, 4)
    return m


# ================================================================ 5. MIDNIGHT MODEM
# D minor, 92 BPM, 48 bars = 125.2 s. Slow lo-fi tracker chill.

MODEM_CH = {
    "Dm7":    dict(root=38, arp=[62, 65, 69, 72], ep=[50, 57, 60, 65]),
    "Bbmaj7": dict(root=34, arp=[58, 62, 65, 69], ep=[46, 53, 57, 62]),
    "Gm7":    dict(root=43, arp=[55, 58, 62, 65], ep=[43, 50, 55, 58]),
    "A7":     dict(root=33, arp=[64, 67, 69, 73], ep=[45, 52, 55, 61]),
    "Fmaj7":  dict(root=41, arp=[65, 69, 72, 76], ep=[53, 57, 60, 64]),
    "C":      dict(root=36, arp=[64, 67, 72, 76], ep=[48, 55, 60, 64]),
}
MODEM_A = [(0, 1.5, 74), (1.5, .5, 72), (2, 1, 69), (3, 1, 74),
           (4, 1, 65), (5, 1, 69), (6, 1.5, 74), (7.5, .5, 72),
           (8, 1.5, 70), (9.5, .5, 69), (10, 1, 67), (11, 1, 70),
           (12, 1, 69), (13, 1, 73), (14, .5, 76), (14.5, .5, 73), (15, 1, 69)]
MODEM_HOOK = [(0, 1, 69), (1, .5, 72), (1.5, .5, 69), (2, 1, 67), (3, 1, 69),
              (4, 1, 67), (5, .5, 72), (5.5, .5, 76), (6, 1, 74), (7, 1, 72),
              (8, 1, 74), (9, .5, 77), (9.5, .5, 76), (10, 1, 74), (11, 1, 69),
              (12, 1, 70), (13, .5, 74), (13.5, .5, 77), (14, 1, 76), (15, 1, 72)]
MODEM_BASS = [(0, 0, 6), (6, 12, 2), (8, 7, 3), (11, 10, 1), (12, 0, 3), (14, 12, 2)]


def build_modem(spec):
    secs = [("intro", 4), ("A1", 8), ("hook1", 8), ("A2", 8), ("B", 8), ("hook2", 8), ("outro", 4)]
    at, bars = secmap(secs)
    m = Mix(bars, 92)
    spb, step = m.spb, m.step
    prog = (["Dm7", "Dm7", "Gm7", "A7"] + ["Dm7", "Bbmaj7", "Gm7", "A7"] * 2
            + ["Fmaj7", "C", "Dm7", "Bbmaj7"] * 2 + ["Dm7", "Bbmaj7", "Gm7", "A7"] * 2
            + ["Gm7", "Gm7", "Bbmaj7", "Bbmaj7", "Gm7", "Gm7", "A7", "A7"]
            + ["Fmaj7", "C", "Dm7", "Bbmaj7"] * 2 + ["Dm7", "Bbmaj7", "Dm7", "Dm7"])
    assert len(prog) == bars, len(prog)
    KICK, BRUSH, RIM = soul_song.soul_kick(), soul_song.brush_snare(), soul_song.rim()
    HAT, SHAK, TAMB, SCRASH = soul_song.soft_hat(), soul_song.shaker(), soul_song.tamb(), soul_song.soft_crash()
    BOOM = pop.boom()
    cache = {}
    bang = 46
    for bar in range(bars):
        sec, kbar, slen = at[bar]
        ch = prog[bar]
        c = MODEM_CH[ch]
        tb = bar * m.bar
        tn = c["arp"] + [c["arp"][0] + 12]
        hook = sec in ("hook1", "hook2")
        # pad
        pv = note(cache, ("pad", ch), lambda c=c: dsp.pad_chord(c["ep"], m.bar, cutoff=900.0, attack=0.3, release=0.6))
        m.add("pad", tb, pv, 0.34 * (0.95 if sec in ("intro", "B", "outro") else 0.7))
        if sec == "B":
            cv = note(cache, ("choir", ch), lambda c=c: dsp.lp(phobia_song.dark_choir(c["ep"] + [c["ep"][-1] + 12], m.bar), 2400.0, 2))
            m.add("pad", tb, cv, 0.26)
        if bar == bang:
            m.kick(tb, KICK, 0.85)
            m.add("fx", tb, SCRASH, 0.42)
            m.add("fx", tb, BOOM, 0.55)
            for i, nn in enumerate(c["ep"] + [c["ep"][0] + 12]):
                y = note(cache, ("ep", nn), lambda q=nn: soul_song.ep_note(q, 2.6 * spb, bright=1.1))
                m.add("lead", tb + i * 0.05, y, 0.44)
            m.add("bells", tb, note(cache, ("bell", c["arp"][3] + 12), lambda: chip.bell_note(c["arp"][3] + 12, 1.2, ratio=3.5, index=2.2, decay=0.4)), 0.30)
            m.midi(bar * 4, 0.5, 36, 110, 10)
            continue
        if bar > bang:
            continue
        # drums
        drums_on = not (sec == "intro" and kbar < 2)
        if drums_on:
            ks = [0, 10]
            if hook and bar % 2 == 1:
                ks = [0, 7, 10]
            if sec == "B":
                ks = [0, 8]
            for s in ks:
                m.kick(tb + s * step, KICK, 0.80 if s == 0 else 0.68)
                m.midi(bar * 4 + s / 4, 0.25, 36, 105, 10)
            if sec == "B":
                for s in (4, 12):
                    m.add("snare", tb + s * step, RIM, 0.52)
            else:
                bg = 0.80 if hook else 0.66
                for s in (4, 12):
                    m.add("snare", tb + s * step, BRUSH, bg)
                    m.add("snare", tb + s * step, RIM, bg * 0.36)
                    m.midi(bar * 4 + s / 4, 0.25, 40, 100, 10)
                if bar % 2 == 1:
                    m.add("snare", tb + 15 * step, RIM, 0.22)
            if not (sec == "intro" and kbar < 1):
                for s in range(0, 16, 2):
                    m.add("hats", tb + s * step, HAT, 0.44 if s % 4 == 0 else 0.30, pan=0.18)
        if hook or sec in ("A2", "B", "outro"):
            for s in range(16):
                m.add("hats", tb + s * step, SHAK, 0.22 if s % 2 == 0 else 0.14, pan=-0.22)
        if hook:
            for s in (2, 6, 10, 14):
                m.add("hats", tb + s * step, TAMB, 0.24, pan=0.28)
        if kbar == 0 and sec in ("A1", "hook1", "A2", "hook2"):
            m.add("fx", tb, SCRASH, 0.26)
        # warm bass
        if sec == "intro" and kbar < 2:
            y = note(cache, ("b", c["root"], 12), lambda c=c: soul_song.bass_note(c["root"], 3.4 * spb))
            m.add("bass", tb, y, 0.56)
        else:
            for s, off, dl in MODEM_BASS:
                nn = c["root"] + off
                y = note(cache, ("b", nn, dl), lambda q=nn, d=dl: soul_song.bass_note(q, step * d * 0.95))
                v = 1.0 if s in (0, 8) else 0.84
                m.add("bass", tb + s * step, y, 0.58 * v)
                m.midi(bar * 4 + s / 4, 0.22 * dl, nn, int(55 + 45 * v), 1)
        # EP comping
        if sec != "intro" or kbar >= 1:
            eg = 0.44 if hook else 0.38
            for s in (0, 10):
                for i, nn in enumerate(c["ep"]):
                    y = note(cache, ("ep", nn), lambda q=nn: soul_song.ep_note(q, 1.4 * spb, bright=1.0))
                    m.add("stab", tb + s * step + i * 0.014, y, eg)
                m.midi(bar * 4 + s / 4, 1.2, c["ep"][0], 80, 2)
        # gentle arp
        if hook or sec == "A2" or sec == "break" or (sec == "intro" and kbar >= 2):
            g = 0.36 if hook else 0.30
            for s, idx in enumerate(ARP16):
                y = note(cache, ("arp", tn[idx]), lambda q=tn[idx]: pop.pluck(q, step * 1.6, cutoff=1400.0, detune=8.0))
                v = 1.0 if s % 4 == 0 else (0.8 if s % 2 == 0 else 0.62)
                m.add("arp", tb + s * step, y, g * v, pan=0.26 if s % 2 == 0 else -0.26)
        # bells
        if sec == "B" or (sec == "intro" and kbar < 2) or (hook and kbar % 4 == 0):
            for bt, idx in ((0, 3), (1.5, 2), (2.5, 3)):
                m.add("bells", tb + bt * spb, note(cache, ("bell", tn[idx]), lambda q=tn[idx]: chip.bell_note(q + 12, 1.0, ratio=3.5, index=2.2, decay=0.36)), 0.30)
    # EP lead
    lead_plan = [(20, MODEM_A), (24, MODEM_A), (12, MODEM_HOOK), (16, MODEM_HOOK), (36, MODEM_HOOK), (40, MODEM_HOOK),
                 (44, [(b - 8, d, n) for b, d, n in MODEM_HOOK if b >= 8])]
    for b0, phr in lead_plan:
        for b, d, nn in phr:
            y = note(cache, ("lead", nn, round(d * spb, 4)), lambda q=nn, dd=d: soul_song.ep_note(q, dd * spb * 0.98, bright=1.15))
            m.add("lead", (b0 * 4 + b) * spb, y, 0.50)
            m.midi(b0 * 4 + b, d, nn, 96, 4)
    return m


# ================================================================ 6. NEON STATIC
# G minor, 84 BPM, 48 bars = 137.1 s. Slow dark synthwave.

NEON_CH = {
    "Gm": dict(root=43, arp=[62, 67, 70, 74], pad=[43, 50, 55, 58]),
    "Bb": dict(root=34, arp=[62, 65, 70, 74], pad=[46, 53, 58, 62]),
    "F":  dict(root=41, arp=[60, 65, 69, 72], pad=[41, 53, 57, 60]),
    "Eb": dict(root=39, arp=[63, 67, 70, 75], pad=[39, 51, 55, 58]),
    "Cm": dict(root=36, arp=[60, 63, 67, 72], pad=[36, 48, 55, 60]),
    "D7": dict(root=38, arp=[62, 66, 69, 72], pad=[38, 50, 54, 57]),
}
NEON_A = [(0, 2, 74), (2, 1, 70), (3, 1, 67), (4, 2, 74), (6, 1, 77), (7, 1, 74),
          (8, 2, 72), (10, 1, 69), (11, 1, 72), (12, 2, 75), (14, 1, 74), (15, 1, 70)]
NEON_HOOK = [(0, 1.5, 70), (1.5, .5, 75), (2, 1.5, 74), (3.5, .5, 72),
             (4, 1, 74), (5, .5, 72), (5.5, .5, 70), (6, 1.5, 74), (7.5, .5, 77),
             (8, 1.5, 77), (9.5, .5, 74), (10, 1, 72), (11, 1, 69),
             (12, 1, 70), (13, .5, 69), (13.5, .5, 70), (14, 1.5, 74), (15.5, .5, 67)]


def build_neon(spec):
    secs = [("intro", 4), ("A1", 8), ("pre", 4), ("hook1", 8), ("B", 8), ("hook2", 8), ("outro", 8)]
    at, bars = secmap(secs)
    m = Mix(bars, 84)
    spb, step = m.spb, m.step
    prog = (["Gm", "Gm", "Eb", "D7"] + ["Gm", "Bb", "F", "Eb"] * 2 + ["Cm", "Cm", "D7", "D7"]
            + ["Eb", "Bb", "F", "Gm"] * 2 + ["Cm", "Cm", "Eb", "Eb", "Cm", "Cm", "F", "D7"]
            + ["Eb", "Bb", "F", "Gm"] * 2 + ["Gm", "Eb", "Gm", "Gm", "Gm", "Gm", "Gm", "Gm"])
    assert len(prog) == bars, len(prog)
    KICK = dsp.kick(duration=0.36, f_start=150.0, f_end=46.0, pitch_decay=0.034, amp_decay=0.15, drive=2.0, click=0.28)
    GSN = phobia_song.gated_snare(seed=19, gate=0.22)
    HAT, OHAT = dsp.hat(), dsp.open_hat()
    CRASH, BOOM = pop.crash(1.8, 0.5), pop.boom()
    _ng = NEON_CH["Gm"]["pad"]
    BRASS = dos_fm.brass([_ng[2], _ng[3], _ng[1] + 12, _ng[2] + 12], dur=1.3, index=1.6)
    cache = {}
    bang = 44
    for bar in range(bars):
        sec, kbar, slen = at[bar]
        ch = prog[bar]
        c = NEON_CH[ch]
        tb = bar * m.bar
        tn = c["arp"] + [c["arp"][0] + 12]
        hook = sec in ("hook1", "hook2")
        # pad + choir
        pv = note(cache, ("pad", ch), lambda c=c: dsp.pad_chord(c["pad"], m.bar, cutoff=1000.0, attack=0.2, release=0.5))
        lv = {"intro": 0.9, "A1": 0.62, "pre": 0.7, "hook1": 0.82, "B": 0.9, "hook2": 0.86, "outro": 0.84}[sec]
        m.add("pad", tb, pv, 0.40 * lv)
        if sec in ("B", "hook1", "hook2"):
            cv = note(cache, ("choir", ch), lambda c=c: dsp.lp(phobia_song.dark_choir(c["pad"] + [c["pad"][-1] + 12], m.bar), 2800.0, 2))
            m.add("pad", tb, cv, 0.30 * (0.9 if sec == "B" else 0.75))
        if bar == bang:
            m.kick(tb, KICK, 0.88)
            m.add("snare", tb, GSN, 0.48)
            m.add("fx", tb, CRASH, 0.45)
            m.add("fx", tb, BOOM, 0.52)
            m.add("fx", tb, BRASS, 0.34)
            _nc = NEON_CH["Gm"]["arp"]
            m.add("lead", tb, note(cache, ("end",), lambda q=_nc[3]: dsp.lead_note(q, 2.4 * spb, cutoff=3400)), 0.50)
            m.add("lead", tb, note(cache, ("end2",), lambda q=_nc[1] + 12: dsp.lead_note(q, 2.4 * spb, cutoff=3400)), 0.34)
            m.midi(bar * 4, 0.5, 36, 125, 10)
            continue
        if bar > bang:
            continue
        # drums
        if bar >= 2:
            ks = [0, 8]
            if sec == "pre":
                ks = [0, 4, 8, 12]
            elif hook and bar % 2 == 1:
                ks = [0, 8, 10]
            for s in ks:
                m.kick(tb + s * step, KICK, 0.86 if s == 0 else 0.78)
                m.midi(bar * 4 + s / 4, 0.25, 36, 115, 10)
            if sec not in ("intro",):
                sg = 0.86 if hook else (0.80 if sec == "pre" else 0.72)
                for s in (4, 12):
                    m.add("snare", tb + s * step, GSN, sg)
                    m.midi(bar * 4 + s / 4, 0.25, 38, 112, 10)
            if sec == "pre" and kbar >= 2:
                for s in (range(8, 16) if kbar == 2 else range(0, 16)):
                    m.add("snare", tb + s * step, GSN, 0.24 + 0.030 * (s + (8 if kbar == 3 else 0)))
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, (0.34 if s % 4 == 0 else 0.24) * (0.8 if bar < 4 else 1.0), pan=0.18)
            if hook or sec == "pre":
                for s in range(1, 16, 2):
                    m.add("hats", tb + s * step, HAT, 0.14, pan=-0.16)
            if hook:
                for s in (2, 6, 10, 14):
                    m.add("hats", tb + s * step, OHAT, 0.26, pan=-0.2)
        if kbar == 0 and sec in ("hook1", "hook2"):
            m.add("fx", tb, CRASH, 0.42)
            m.midi(bar * 4, 0.5, 49, 105, 10)
        # pulsing 8th bass
        if bar >= 2:
            for s in range(0, 16, 2):
                nn = c["root"] + (12 if (hook and s in (6, 14)) else 0)
                y = note(cache, ("b", nn), lambda q=nn: dsp.bass_note(q, step * 1.8, cutoff=430.0, drive=1.9, sub=0.7))
                v = 1.0 if s in (0, 8) else 0.80
                m.add("bass", tb + s * step, y, 0.58 * v)
                m.midi(bar * 4 + s / 4, 0.45, nn, int(55 + 45 * v), 1)
        # slow arp
        if bar >= 2:
            if hook or sec == "pre":
                for s, idx in enumerate(ARP16):
                    y = note(cache, ("arp", tn[idx]), lambda q=tn[idx]: dsp.arp_note(q, step * 0.9, cutoff=2600.0, wave="saw"))
                    v = 1.0 if s % 4 == 0 else (0.8 if s % 2 == 0 else 0.62)
                    m.add("arp", tb + s * step, y, 0.34 * v, pan=0.28 if s % 2 == 0 else -0.28)
            else:
                for i, s in enumerate(range(0, 16, 2)):
                    idx = [0, 1, 2, 3, 2, 1, 2, 1][i]
                    y = note(cache, ("arp", tn[idx]), lambda q=tn[idx]: dsp.arp_note(q, step * 1.7, cutoff=2200.0, wave="saw"))
                    m.add("arp", tb + s * step, y, 0.36 * (1.0 if i % 4 == 0 else 0.8), pan=0.26 if i % 2 == 0 else -0.26)
        # bells
        if sec == "intro" or sec == "B" or (hook and kbar % 4 == 0):
            for bt, idx in ((0, 3), (1.5, 2), (2.5, 3)):
                m.add("bells", tb + bt * spb, note(cache, ("bell", tn[idx]), lambda q=tn[idx]: chip.bell_note(q + 12, 1.1, ratio=3.5, index=2.3, decay=0.38)), 0.30)
    # lead
    lead_plan = [(4, NEON_A, None), (8, NEON_A, None), (16, NEON_HOOK, None), (20, NEON_HOOK, None),
                 (32, NEON_HOOK, None), (36, NEON_HOOK, 12),
                 (40, [n for n in NEON_HOOK if n[0] < 8], None), (42, [(b - 8, d, n) for b, d, n in NEON_HOOK if b >= 8], None)]
    for b0, phr, octv in lead_plan:
        for b, d, nn in phr:
            y = note(cache, ("lead", nn, round(d * spb, 4)), lambda q=nn, dd=d: dsp.lead_note(q, dd * spb, cutoff=3300.0))
            m.add("lead", (b0 * 4 + b) * spb, y, 0.46)
            m.midi(b0 * 4 + b, d, nn, 96, 4)
            if octv:
                y2 = note(cache, ("lead", nn + octv, round(d * spb, 4)), lambda q=nn + octv, dd=d: dsp.lead_note(q, dd * spb, cutoff=3300.0))
                m.add("lead", (b0 * 4 + b) * spb, y2, 0.26)
    return m


# >>> MORE SONGS HERE

SPECS = {
    "rave": dict(stem="CTRL-V_RAVE_WING", title="RAVE WING", fn=build_rave,
                 gains=dict(kick=0.63, snare=1.45, hats=0.79, bass=0.86, arp=1.84, stab=0.65, pad=0.80, lead=1.02, bells=1.50, fx=0.92),
                 duck=dict(bass=0.35, arp=0.18, pad=0.25, stab=0.15, lead=0.10),
                 send=dict(snare=0.10, arp=0.10, stab=0.10, pad=0.22, lead=0.20, bells=0.28, fx=0.14),
                 rms_db=-13.6, fade_out_s=2.4),
    "sky": dict(stem="CTRL-V_SKY_MODULE", title="SKY MODULE", fn=build_sky,
                gains=dict(kick=0.82, snare=1.90, hats=1.15, bass=1.32, arp=1.74, stab=1.06, pad=1.08, lead=0.79, bells=0.74, fx=1.00),
                duck=dict(bass=0.34, arp=0.16, pad=0.22, stab=0.12, lead=0.10),
                send=dict(snare=0.12, arp=0.10, stab=0.10, pad=0.22, lead=0.22, bells=0.30, fx=0.14),
                rms_db=-13.5, fade_out_s=1.2, tp_db=-1.15),
    "pulse": dict(stem="CTRL-V_PULSE_RUNNER", title="PULSE RUNNER", fn=build_pulse,
                  gains=dict(kick=0.65, snare=1.66, hats=1.02, bass=1.30, arp=1.58, stab=0.82, pad=1.05, lead=1.17, bells=0.80, fx=1.02),
                  duck=dict(bass=0.35, arp=0.16, pad=0.20, stab=0.12, lead=0.10),
                  send=dict(snare=0.10, arp=0.10, stab=0.10, pad=0.24, lead=0.20, bells=0.28, fx=0.14),
                  rms_db=-13.2, fade_out_s=1.2),
    "funk": dict(stem="CTRL-V_FUNK_BYTE", title="FUNK BYTE", fn=build_funk,
                 gains=dict(kick=0.84, snare=1.82, hats=1.51, bass=1.05, arp=2.00, stab=0.44, pad=0.0, lead=1.10, bells=1.07, fx=0.99),
                 duck=dict(bass=0.30, arp=0.14, stab=0.10, lead=0.08),
                 send=dict(snare=0.12, arp=0.10, stab=0.14, lead=0.20, bells=0.28, fx=0.14),
                 rms_db=-13.8, fade_out_s=2.0),
    "modem": dict(stem="CTRL-V_MIDNIGHT_MODEM", title="MIDNIGHT MODEM", fn=build_modem,
                  gains=dict(kick=0.93, snare=2.30, hats=1.10, bass=0.89, arp=0.83, stab=0.42, pad=0.74, lead=0.94, bells=0.75, fx=1.17),
                  duck=dict(bass=0.20, arp=0.08, pad=0.12, stab=0.10),
                  send=dict(snare=0.14, arp=0.12, stab=0.14, pad=0.26, lead=0.26, bells=0.34, fx=0.16),
                  rms_db=-13.2, fade_out_s=2.6),
    "neon": dict(stem="CTRL-V_NEON_STATIC", title="NEON STATIC", fn=build_neon,
                 gains=dict(kick=0.95, snare=1.30, hats=1.05, bass=1.15, arp=0.86, stab=0.0, pad=0.86, lead=1.06, bells=0.80, fx=1.05),
                 duck=dict(bass=0.32, arp=0.14, pad=0.20, lead=0.08),
                 send=dict(snare=0.14, arp=0.12, pad=0.26, lead=0.24, bells=0.34, fx=0.16),
                 rms_db=-13.2, fade_out_s=4.0),
}


def build_all(out_dir="songs", only=None, verbose=True):
    results = []
    for name, spec in SPECS.items():
        if only and name != only:
            continue
        m = spec["fn"](spec)
        mix, stems, stats = finish(m, spec["gains"], spec["duck"], spec["send"],
                                   rms_db=spec.get("rms_db", -12.3), ceiling_db=spec.get("ceiling_db", -1.5),
                                   tp_db=spec.get("tp_db", -0.85), fade_out_s=spec["fade_out_s"],
                                   ir_kw=spec.get("ir_kw"), verbose=verbose, label=spec["title"])
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        wav = out_dir / f"{spec['stem']}.wav"
        sf.write(str(wav), mix.astype(np.float32), SR, subtype="PCM_24")
        mid = out_dir / f"{spec['stem']}.mid"
        write_midi(mid, m.ev, bpm=m.bpm)
        results.append(dict(name=name, wav=wav, mid=mid, midi=mid, stats=stats, title=spec["title"]))
    return results
