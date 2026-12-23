"""CTRL-V HERO SET: four big, very different instrumentals.

  1. JUNGLE FURY    drum & bass / jungle           E minor, 174 BPM, 72 bars
  2. IRON ENGINE    industrial metal-techno         D minor, 128 BPM, 64 bars
  3. TITAN'S GATE   epic cinematic trailer          C minor, 104 BPM, 56 bars
  4. BASS REACTOR   dubstep / bass (half-time)      F minor, 140 BPM, 56 bars

Original melodies, instrumental only, no vocals. New synth voices (Reese bass,
wobble bass, taiko, anvil, siren, lazer) live in this file; the mix and the
master chain come from module6 (`Mix`, `finish`).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from . import chip, dos_fm, dsp, phobia_song, pop, soul_song
from .dsp import SR
from .midi_export import write_midi
from .module6 import ARP16, Mix, finish, note, secmap

BUSES = ["kick", "snare", "hats", "bass", "arp", "stab", "pad", "lead", "bells", "fx"]


# ================================================================ new voices

def sub_note(midi, dur, attack=0.01, release=0.06, drive=1.0):
    """Clean sine sub / bass body note."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * float(dsp.midi_to_hz(midi)) * t)
    x = x * dsp.adsr(n, a=attack, d=0.15, s=0.85, r=min(release, dur * 0.4))
    if drive != 1.0:
        x = np.tanh(drive * x) / np.tanh(drive)
    return dsp.normalize(dsp.fade_edges(x, 4.0), 0.95)


def reese_bass(midi, dur, cutoff=540.0, detune=16.0, drive=1.9, sub=0.9, sweep=0.0):
    """Drum & bass Reese: detuned saw stack + square + sine sub, driven and filtered."""
    f = float(dsp.midi_to_hz(midi))
    n = int(dur * SR)
    t = np.arange(n) / SR
    raw = (dsp.osc("saw", f, n, detune_cents=detune) + dsp.osc("saw", f, n, detune_cents=-detune)
           + 0.55 * dsp.osc("saw", f, n, phase=0.31) + 0.35 * dsp.osc("square", f, n, detune_cents=6.0))
    if sweep:
        y = dsp.lp_sweep(raw, cutoff * (1.0 + sweep), cutoff * (1.0 - 0.55 * sweep), 2)
    else:
        y = dsp.lp(raw, cutoff, 2)
    env = dsp.adsr(n, a=0.004, d=0.12, s=0.86, r=min(0.05, dur * 0.25))
    y = np.tanh(drive * y * env) / np.tanh(drive)
    x = y + sub * np.sin(2 * np.pi * f * t) * env
    x = dsp.hp(x, 28.0, 2)
    return dsp.normalize(dsp.fade_edges(x, 4.0), 0.9)


def wobble_bass(midi, dur, rate=4.67, cutoff=1500.0, drive=2.7, shape=1.6, phase=0.0,
                sub=0.85, detune=14.0, formant=0.0):
    """Dubstep growl: saw/square stack through a rhythmic low-pass 'wub' + sine sub."""
    f = float(dsp.midi_to_hz(midi))
    n = int(dur * SR)
    t = np.arange(n) / SR
    raw = (dsp.osc("saw", f, n, detune_cents=detune) + dsp.osc("saw", f, n, detune_cents=-detune)
           + 0.70 * dsp.osc("square", f, n, detune_cents=5.0)
           + 0.45 * dsp.osc("saw", f * 2.0, n, detune_cents=-7.0))
    low = dsp.lp(raw, 140.0, 2)
    mid = dsp.lp(raw, cutoff, 2)
    hi = dsp.hp(dsp.lp(raw, cutoff * 2.4, 2), 900.0, 2)
    w = np.clip(0.5 + 0.5 * np.sin(2 * np.pi * rate * t + phase - np.pi / 2.0), 0.0, 1.0) ** shape
    y = 0.30 * low + w * (0.95 * (mid - low) + 0.45 * hi)
    if formant:
        y = y + formant * w * dsp.bp(raw, 700.0, 1700.0, 2)
    env = dsp.adsr(n, a=0.005, d=0.08, s=0.9, r=min(0.04, dur * 0.3))
    y = np.tanh(drive * y * env) / np.tanh(drive)
    x = y + sub * np.sin(2 * np.pi * f * t) * env
    x = dsp.hp(x, 26.0, 2)
    return dsp.normalize(dsp.fade_edges(x, 4.0), 0.9)


def anvil(freq=220.0, dur=0.6, decay=0.16, drive=1.4, seed=61, bright=1.0):
    """Industrial metal clang: inharmonic partials + noise click."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = np.zeros(n)
    for i, (ratio, amp, dk) in enumerate(((1.0, 1.0, 1.0), (2.76, 0.75, 0.65), (5.40, 0.5, 0.45),
                                          (8.93, 0.32, 0.32), (13.3, 0.2, 0.22))):
        fr = freq * ratio
        if fr < SR * 0.45:
            x += amp * np.sin(2 * np.pi * fr * t + 0.7 * i) * np.exp(-t / (decay * dk))
    click = dsp.hp(dsp.noise(n, seed), 2500.0, 2) * np.exp(-t / 0.006) * 0.6
    y = x + click
    y = np.tanh(drive * 2.2 * y / max(float(np.max(np.abs(y))), 1e-9))
    y = dsp.lp(y, 8000.0 * bright, 2)
    return dsp.normalize(dsp.fade_edges(y, 3.0), 0.9)


def taiko(midi=36, dur=0.9, drive=1.9, skin=0.25, seed=67):
    """Big skin drum: pitch-swept body + short skin noise."""
    f = float(dsp.midi_to_hz(midi))
    n = int(dur * SR)
    t = np.arange(n) / SR
    pitch = f * (1.0 + 1.3 * np.exp(-t / 0.028))
    ph = np.cumsum(2 * np.pi * pitch) / SR
    body = np.sin(ph) * np.exp(-t / (dur * 0.33)) + 0.35 * (2.0 / np.pi) * np.arcsin(np.sin(ph)) * np.exp(-t / (dur * 0.2))
    sk = dsp.lp(dsp.noise(n, seed), 900.0, 2) * np.exp(-t / 0.035) * skin
    y = np.tanh(drive * (body + sk)) / np.tanh(drive)
    y = dsp.hp(y, 30.0, 2)
    return dsp.normalize(dsp.fade_edges(y, 6.0), 0.95)


def siren(dur=1.6, f_start=320.0, f_end=880.0, wobble=0.0):
    """Rising saw siren / sweep for builds and drops."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = f_start * (f_end / f_start) ** (t / dur)
    if wobble:
        f = f * (2.0 ** (wobble / 12.0 * np.sin(2 * np.pi * 2.4 * t)))
    ph = np.cumsum(2 * np.pi * f) / SR
    x = 2.0 * (ph / (2 * np.pi) % 1.0) - 1.0
    x = dsp.lp(x, 3600.0, 2) * np.sin(np.linspace(0.0, np.pi, n)) ** 0.7
    return dsp.normalize(dsp.fade_edges(x, 6.0), 0.85)


def lazer(dur=0.45, f0=2600.0, f1=160.0):
    """Falling 'pew' zap for bass drops."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = f0 * (f1 / f0) ** (t / dur)
    ph = np.cumsum(2 * np.pi * f) / SR
    x = 0.7 * np.sin(ph) + 0.4 * (2.0 * (ph / (2 * np.pi) % 1.0) - 1.0)
    env = np.exp(-t / (dur * 0.55))
    env[:max(1, int(0.002 * SR))] *= np.linspace(0.0, 1.0, max(1, int(0.002 * SR)))
    x = dsp.lp(x, 5000.0, 2) * env
    return dsp.normalize(dsp.fade_edges(x, 4.0), 0.9)


# ================================================================ 1. JUNGLE FURY
# Drum & bass / jungle. E minor, 174 BPM, 72 bars = 99.3 s.

JUNGLE_CH = {
    "Em": dict(root=28, arp=[64, 67, 71, 76], pad=[52, 59, 64, 67]),
    "C":  dict(root=36, arp=[60, 64, 67, 72], pad=[48, 55, 60, 64]),
    "G":  dict(root=31, arp=[62, 67, 71, 74], pad=[43, 50, 55, 59]),
    "D":  dict(root=38, arp=[62, 66, 69, 74], pad=[50, 54, 57, 62]),
}
JUNGLE_A = [(0, .5, 71), (.5, .5, 74), (1, .75, 76), (1.75, .25, 74), (2, .5, 71), (2.5, .5, 74), (3, 1, 76),
            (4, .5, 74), (4.5, .5, 76), (5, .75, 79), (5.75, .25, 76), (6, .5, 74), (6.5, .5, 71), (7, 1, 72),
            (8, .5, 76), (8.5, .5, 79), (9, .75, 81), (9.75, .25, 79), (10, .5, 76), (10.5, .5, 79), (11, 1, 81),
            (12, .5, 79), (12.5, .5, 78), (13, .5, 76), (13.5, .5, 74), (14, 1, 71), (15, 1, 74)]
JUNGLE_HOOK = [(0, .75, 76), (.75, .25, 79), (1, .5, 83), (1.5, .5, 81), (2, 1, 79), (3, .5, 76), (3.5, .5, 78),
               (4, .5, 79), (4.5, .5, 83), (5, 1, 86), (6, .5, 83), (6.5, .5, 81), (7, 1, 79),
               (8, .5, 81), (8.5, .5, 83), (9, .5, 84), (9.5, .5, 83), (10, 1, 81), (11, .5, 79), (11.5, .5, 76),
               (12, .5, 74), (12.5, .5, 76), (13, .5, 78), (13.5, .5, 79), (14, 1, 76), (15, 1, 71)]


def build_jungle(spec):
    secs = [("intro", 8), ("A", 16), ("hook1", 16), ("break", 8), ("hook2", 16), ("outro", 8)]
    at, bars = secmap(secs)
    m = Mix(bars, 174)
    spb, step = m.spb, m.step
    prog = []
    for sec, nb in secs:
        if sec == "break":
            prog += ["Em", "C", "G", "D"] * 2
        elif sec == "outro":
            prog += ["Em", "C", "G", "D", "Em", "Em", "Em", "Em"]
        else:
            prog += ["Em", "C", "G", "D"] * (nb // 4)
    KICK = dsp.kick(duration=0.30, f_start=170.0, f_end=52.0, pitch_decay=0.026, amp_decay=0.10, drive=2.2, click=0.40)
    SN = pop.clap_snare()
    GHOST = chip.snare(0.16, seed=9)
    HAT, OHAT = dsp.hat(), dsp.open_hat()
    CRASH, BOOM = pop.crash(), pop.boom()
    RISER4 = dsp.riser(4 * m.bar)
    cache = {}
    bang = 68
    for bar in range(bars):
        sec, kbar, slen = at[bar]
        ch = prog[bar]
        c = JUNGLE_CH[ch]
        tb = bar * m.bar
        tn = c["arp"] + [c["arp"][0] + 12]
        # pad + choir
        if sec in ("intro", "break") or (sec == "hook1" and kbar < 4) or (sec == "outro" and kbar < 4):
            lv = {"intro": 0.85, "break": 1.0, "hook1": 0.55, "outro": 0.6}[sec]
            pv = note(cache, ("pad", ch), lambda c=c: pop.pad_saw(c["pad"] + [c["pad"][0] + 12], m.bar, cutoff=1900, attack=0.05, release=0.4))
            m.add("pad", tb, pv, 0.34 * lv)
        if sec == "break" or (sec in ("hook1", "intro") and kbar >= 4):
            cv = note(cache, ("choir", ch), lambda c=c: dsp.lp(phobia_song.dark_choir(c["pad"] + [c["pad"][-1] + 12], m.bar), 2800.0, 2))
            m.add("pad", tb, cv, 0.34 if sec == "break" else 0.22)
        if bar == bang:
            m.kick(tb, KICK, 0.95)
            m.add("fx", tb, CRASH, 0.55)
            m.add("fx", tb, BOOM, 0.9)
            c0 = JUNGLE_CH["Em"]
            m.add("lead", tb, note(cache, ("end",), lambda q=c0["arp"][3]: dsp.lead_note(q, 2.6, cutoff=4200)), 0.55)
            m.add("stab", tb, note(cache, ("endst",), lambda p=c0["pad"]: dsp.stab(p, dur=1.3, cutoff=3200, detune=14)), 0.45)
            m.add("bass", tb, note(cache, ("endsub",), lambda: sub_note(28, 2.4, 0.01, 0.8)), 0.6)
            m.midi(bar * 4, 0.5, 36, 127, 10)
            continue
        if bar > bang:
            continue
        drums_on = not (sec == "intro" and kbar < 4) and sec != "break"
        full = sec in ("hook1", "hook2", "outro")
        half = False
        # ---- drums: two-step breakbeat; the break drops out, then rolls back in
        if sec == "break":
            if 4 <= kbar < 6:
                m.kick(tb, KICK, 0.86)
                m.midi(bar * 4, 0.25, 36, 116, 10)
                m.add("snare", tb + 8 * step, SN, 0.72)
                m.midi(bar * 4 + 2, 0.25, 38, 108, 10)
                for s in range(0, 16, 2):
                    m.add("hats", tb + s * step, HAT, 0.26, pan=0.2 if s % 4 == 0 else -0.2)
            elif kbar >= 6:
                rng = range(8, 16) if kbar == 6 else range(0, 16)
                base = 0.0 if kbar == 6 else 0.30
                for i, s in enumerate(rng):
                    m.add("snare", tb + s * step, GHOST, base + 0.24 + 0.035 * i)
                    m.midi(bar * 4 + s / 4, 0.2, 38, 96, 10)
        elif drums_on:
            if True:
                ks = [0, 10]
                if bar % 4 == 2:
                    ks = [0, 3, 10]
                elif bar % 4 == 3:
                    ks = [0, 10, 13]
                for s in ks:
                    m.kick(tb + s * step, KICK, 0.92 if s == 0 else 0.82)
                    m.midi(bar * 4 + s / 4, 0.25, 36, 118, 10)
                for s in (4, 12):
                    m.add("snare", tb + s * step, SN, 0.86 if full else 0.72)
                    m.midi(bar * 4 + s / 4, 0.25, 38, 114, 10)
                if full:
                    m.add("snare", tb + 7 * step, GHOST, 0.24)
                    m.add("snare", tb + 15 * step, GHOST, 0.26)
                    if bar % 4 == 1:
                        m.add("snare", tb + 14 * step, SN, 0.36)
                    if kbar % 8 == 7:
                        for i, s in enumerate(range(8, 16)):
                            m.add("snare", tb + s * step, GHOST, 0.24 + 0.07 * i)
            hg = 0.45 if sec == "intro" else 1.0
            for s in range(16):
                g = 0.40 if s % 4 == 0 else (0.30 if s % 2 == 0 else 0.17)
                m.add("hats", tb + s * step, HAT, g * hg, pan=0.2 if s % 2 == 0 else -0.2)
            for s in (2, 6, 10, 14):
                m.add("hats", tb + s * step, OHAT, 0.28 * hg, pan=-0.25)
        if kbar == 0 and sec in ("A", "hook1", "hook2"):
            m.add("fx", tb, CRASH, 0.44)
            m.midi(bar * 4, 0.5, 49, 105, 10)
        # ---- reese bass + sub
        if drums_on:
            rb = c["root"] + 12
            if half:
                y = note(cache, ("rb", rb, "long"), lambda q=rb: reese_bass(q, 2.1 * spb * 2, cutoff=420, sweep=0.35))
                m.add("bass", tb, y, 0.60)
                m.add("bass", tb, note(cache, ("sub", c["root"], 2.6), lambda q=c["root"]: sub_note(q, 2.6 * spb, 0.02, 0.2)), 0.52)
            else:
                if bar % 2 == 0:
                    pat = [(0.0, 1.4, 0, 0.15), (1.75, 0.45, 0, 0.55), (2.5, 0.7, 0, 0.85), (3.5, 0.42, 12, 0.45)]
                else:
                    pat = [(0.0, 0.9, 0, 0.1), (1.0, 0.45, 0, 0.45), (1.75, 0.45, 7, 0.65), (2.5, 0.45, 0, 0.75),
                           (3.0, 0.42, 12, 0.95), (3.5, 0.42, 7, 0.5)]
                for bt, dl, off, sw in pat:
                    nn = rb + off
                    y = note(cache, ("rb", nn, round(dl * spb, 3), sw),
                             lambda q=nn, dd=dl, s=sw: reese_bass(q, dd * spb, cutoff=560, sweep=s))
                    m.add("bass", tb + bt * spb, y, 0.58)
                    m.midi(bar * 4 + bt, dl, nn - 12, 104, 1)
                m.add("bass", tb, note(cache, ("sub", c["root"], 1.5), lambda q=c["root"]: sub_note(q, 1.5 * spb, 0.01, 0.15)), 0.5)
        elif sec == "break" and kbar >= 4:
            rb = c["root"] + 12
            y = note(cache, ("rb", rb, "long"), lambda q=rb: reese_bass(q, 2.1 * spb * 2, cutoff=420, sweep=0.35))
            m.add("bass", tb, y, 0.42)
            m.add("bass", tb, note(cache, ("sub", c["root"], 2.6), lambda q=c["root"]: sub_note(q, 2.6 * spb, 0.02, 0.2)), 0.40)
        # ---- arp 16ths
        if sec != "break" or kbar >= 6:
            g = {"intro": 0.40, "A": 0.42, "hook1": 0.40, "hook2": 0.44, "outro": 0.42, "break": 0.36}[sec]
            if sec == "intro" and kbar < 2:
                g = 0.34
            for s, idx in enumerate(ARP16):
                y = note(cache, ("arp", tn[idx]), lambda q=tn[idx]: chip.arp_note(q, step * 0.9, duty=0.125))
                v = 1.0 if s % 4 == 0 else (0.8 if s % 2 == 0 else 0.62)
                m.add("arp", tb + s * step, y, g * v, pan=0.3 if s % 2 == 0 else -0.3)
        # ---- stabs + chord plucks
        if sec in ("A", "hook1", "hook2") or (sec == "outro" and kbar < 4):
            for s in (2, 6, 10, 14):
                st = note(cache, ("stab", ch), lambda c=c: dsp.stab([n + 12 for n in c["pad"][:3]], dur=0.16, cutoff=3300, detune=14))
                m.add("stab", tb + s * step, st, 0.30)
                if sec in ("hook1", "hook2"):
                    cp = note(cache, ("cp", ch), lambda c=c: pop.chord_pluck([c["arp"][0] + 12, c["arp"][1] + 12], dur=0.14, cutoff=4200))
                    m.add("stab", tb + s * step, cp, 0.26, pan=0.2 if s in (2, 10) else -0.2)
        # ---- bells
        if sec == "break":
            for bt, idx in ((0, 3), (1.5, 2), (2.5, 3), (3.0, 1)):
                m.add("bells", tb + bt * spb, note(cache, ("bell", tn[idx]), lambda q=tn[idx]: chip.bell_note(q + 12, 0.9, ratio=3.5, index=2.3, decay=0.32)), 0.28)
        elif sec in ("hook1", "hook2") and kbar % 4 == 0:
            m.add("bells", tb, note(cache, ("bellh", ch), lambda c=c: chip.bell_note(c["arp"][3] + 12, 0.8, ratio=3.5, index=2.2, decay=0.3)), 0.24)
        elif sec == "intro" and kbar in (0, 4):
            for bt, idx in ((0, 3), (1.5, 2), (2.5, 3)):
                m.add("bells", tb + bt * spb, note(cache, ("bell", tn[idx]), lambda q=tn[idx]: chip.bell_note(q + 12, 0.9, ratio=3.5, index=2.3, decay=0.32)), 0.26)
        # ---- risers into the hooks
        if (sec == "A" and kbar == 12) or (sec == "break" and kbar == 4):
            m.add("fx", tb, RISER4, 0.46)
    # ---- lead
    lead_plan = []
    for b0 in (8, 12, 16, 20):
        lead_plan.append((b0, JUNGLE_A, False, 0.42))
    for b0 in (24, 28, 32, 36):
        lead_plan.append((b0, JUNGLE_HOOK, False, 0.50))
    for b0 in (48, 52, 56, 60):
        lead_plan.append((b0, JUNGLE_HOOK, True, 0.52))
    lead_plan.append((64, JUNGLE_HOOK, True, 0.48))
    for b0, phr, layer, g in lead_plan:
        for b, d, nn in phr:
            y = note(cache, ("lead", nn, round(d * spb, 4)), lambda q=nn, dd=d: dsp.lead_note(q, dd * spb, cutoff=4600))
            m.add("lead", (b0 * 4 + b) * spb, y, g)
            m.midi(b0 * 4 + b, d, nn, 100, 4)
            if layer:
                y2 = note(cache, ("lead", nn + 12, round(d * spb, 4)), lambda q=nn, dd=d: dsp.lead_note(q, dd * spb, cutoff=5200))
                m.add("lead", (b0 * 4 + b) * spb, y2, 0.32)
    return m


# ================================================================ 2. IRON ENGINE
# Industrial metal-techno. D minor (D phrygian), 128 BPM, 64 bars = 120.0 s.

IRON_CH = {
    "Dm": dict(root=38, pad=[50, 57, 62, 65]),   # D2 root; D3 A3 D4 F4
    "Bb": dict(root=34, pad=[46, 53, 58, 62]),
    "C":  dict(root=36, pad=[48, 55, 60, 64]),
}
# 16th-step chug patterns: (step, semitone offset above the chord root)
IRON_RIFF_A = [(0, 0), (2, 0), (3, 0), (4, 0), (6, 0), (7, 0), (8, 0), (10, 0), (11, 0), (12, 0), (14, 0), (15, 0)]
IRON_RIFF_B = [(0, 0), (2, 0), (3, 0), (4, 0), (6, 0), (8, 0), (9, 3), (10, 3), (12, 1), (12.75, 1), (14, 0), (15, 0)]
IRON_HOOK = [
    (0, 1, 74), (1, .5, 74), (1.5, .5, 77), (2, .5, 75), (2.5, .5, 74), (3, 1, 72),
    (4, 1, 69), (5, .5, 72), (5.5, .5, 74), (6, 1.5, 75), (7.5, .5, 74),
    (8, .5, 77), (8.5, .5, 77), (9, 1, 82), (10, .5, 81), (10.5, .5, 79), (11, 1, 77),
    (12, .5, 76), (12.5, .5, 76), (13, .5, 79), (13.5, .5, 82), (14, 1, 79), (15, .5, 76), (15.5, .5, 72),
]


def build_iron(spec):
    secs = [("intro", 8), ("riff1", 16), ("groove", 8), ("hook", 16), ("break", 8), ("final", 8)]
    at, bars = secmap(secs)
    m = Mix(bars, 128)
    spb, step = m.spb, m.step
    prog = (["Dm"] * 8 + ["Dm"] * 16 + ["Dm", "Dm", "Bb", "C"] * 2 + ["Dm", "Dm", "Bb", "C"] * 4
            + ["Dm", "Dm", "Bb", "C"] * 2 + ["Dm", "Dm", "Bb", "C"] * 2)
    assert len(prog) == bars, len(prog)
    KICK = dsp.kick(duration=0.42, f_start=140.0, f_end=44.0, pitch_decay=0.040, amp_decay=0.17, drive=3.0, click=0.50)
    GSN = phobia_song.gated_snare(seed=19, gate=0.22)
    CLAP = dsp.clap(duration=0.24, seed=23, tail=0.06)
    HAT, OHAT = dsp.hat(), dsp.open_hat()
    CRASH, BOOM = pop.crash(), pop.boom()
    T_BIG = taiko(33, dur=0.85, drive=2.2, skin=0.25, seed=67)
    ANVIL_LO = anvil(freq=186.0, dur=0.7, decay=0.20, drive=1.5, seed=61)
    ANVIL_HI = anvil(freq=415.0, dur=0.45, decay=0.12, drive=1.3, seed=62, bright=1.15)
    SIREN = siren(dur=1.6, f_start=280.0, f_end=820.0, wobble=0.6)
    cache = {}
    bang = 60
    for bar in range(bars):
        sec, kbar, slen = at[bar]
        ch = prog[bar]
        c = IRON_CH[ch]
        tb = bar * m.bar
        cache["bar"] = bar
        if bar == bang:
            m.kick(tb, KICK, 0.96)
            m.add("snare", tb, GSN, 0.55)
            m.add("fx", tb, CRASH, 0.55)
            m.add("fx", tb, BOOM, 0.9)
            d0 = IRON_CH["Dm"]
            m.add("stab", tb, note(cache, ("endriff",), lambda: dos_fm.metal_power(38, 2.2, drive=3.0)), 0.55)
            m.add("stab", tb, note(cache, ("endbrass",), lambda p=d0["pad"]: dos_fm.brass([p[0] - 12] + p, dur=5.0, index=1.3)), 0.50)
            m.add("pad", tb, note(cache, ("endchoir",), lambda p=d0["pad"]: dsp.lp(phobia_song.dark_choir(p + [p[-1] + 12], 2.6), 3000.0, 2)), 0.42)
            m.add("lead", tb, note(cache, ("endlead",), lambda: phobia_song.fm_lead(74, 2.4, layer=True)), 0.52)
            m.midi(bar * 4, 0.5, 36, 127, 10)
            continue
        if bar > bang:
            continue
        # ---- metal riff (intro: muffled, riff1 / hook / final: full)
        riff_on = sec in ("intro", "riff1", "hook", "final")
        stop = (sec == "riff1" and kbar % 4 == 3)
        if riff_on and not stop:
            pat = IRON_RIFF_B if (bar % 2 == 1 and ch == "Dm") else IRON_RIFF_A
            lo = sec == "intro"
            for s, off in pat:
                nn = c["root"] + off
                if lo:
                    y = note(cache, ("rifflo", nn), lambda q=nn: dsp.lp(dos_fm.metal_power(q, step * 1.7, drive=2.6), 1300.0, 2))
                    g = 0.40
                else:
                    y = note(cache, ("riff", nn), lambda q=nn: dos_fm.metal_power(q, step * 1.6, drive=3.0))
                    g = 0.46
                m.add("stab", tb + s * step, y, g, pan=0.18 if s % 2 == 0 else -0.18)
                m.midi(bar * 4 + s / 4, 0.22, nn, 112, 2)
        elif sec == "break" and kbar < 4:
            for s, off in IRON_RIFF_A:
                nn = c["root"] + off
                y = note(cache, ("rifflo", nn), lambda q=nn: dsp.lp(dos_fm.metal_power(q, step * 1.7, drive=2.6), 1300.0, 2))
                m.add("stab", tb + s * step, y, 0.30, pan=0.2 if s % 2 == 0 else -0.2)
                m.midi(bar * 4 + s / 4, 0.22, nn, 100, 2)
        # ---- pad / choir
        if sec in ("hook", "final", "break"):
            cv = note(cache, ("choir", ch), lambda c=c: dsp.lp(phobia_song.dark_choir(c["pad"] + [c["pad"][-1] + 12], m.bar), 3000.0, 2))
            gl = (0.28 if sec == "break" else 0.30) * 0.72
            m.add("pad", tb, cv, gl, pan=-0.42)
            m.add("pad", tb, cv, gl, pan=0.42)
        if sec == "groove" and kbar % 4 == 0:
            cv = note(cache, ("choir", ch), lambda c=c: dsp.lp(phobia_song.dark_choir(c["pad"] + [c["pad"][-1] + 12], m.bar), 2800.0, 2))
            m.add("pad", tb, cv, 0.17, pan=-0.4)
            m.add("pad", tb, cv, 0.17, pan=0.4)
        # ---- drums
        if sec == "intro":
            # machine intro: anvil + piston, no kick yet
            for s in ((0, 8) if bar >= 4 else (0,)):
                m.add("snare", tb + s * step, ANVIL_LO, 0.62)
                m.midi(bar * 4 + s / 4, 0.25, 38, 100, 10)
            if bar >= 2:
                for s in (4, 12):
                    m.add("snare", tb + s * step, ANVIL_HI, 0.30, pan=0.2)
                    m.midi(bar * 4 + s / 4, 0.2, 39, 95, 10)
            if bar >= 4:
                for s in range(0, 16, 2):
                    m.add("hats", tb + s * step, HAT, 0.24, pan=0.2)
        elif sec == "break":
            if kbar < 4:
                m.add("snare", tb, ANVIL_LO, 0.46)
                m.add("snare", tb + 8 * step, ANVIL_HI, 0.32, pan=0.25)
                m.midi(bar * 4, 0.25, 38, 100, 10)
                m.midi(bar * 4 + 2, 0.2, 39, 92, 10)
                for s in (4, 12):
                    m.add("snare", tb + s * step, CLAP, 0.26)
                for s in (0, 8):
                    m.add("kick", tb + s * step, T_BIG, 0.36)
                    m.midi(bar * 4 + s / 4, 0.3, 36, 96, 10)
            elif kbar < 6:
                for s in (0, 6, 10):
                    m.kick(tb + s * step, KICK, 0.86 if s == 0 else 0.74)
                    m.midi(bar * 4 + s / 4, 0.3, 36, 116, 10)
                for s in (4, 12):
                    m.add("snare", tb + s * step, GSN, 0.74)
                    m.midi(bar * 4 + s / 4, 0.25, 38, 108, 10)
                m.add("snare", tb, ANVIL_LO, 0.54)
                for s in (0, 8):
                    m.add("kick", tb + s * step, T_BIG, 0.56)
            else:
                for s in ((range(8, 16)) if kbar == 6 else range(0, 16)):
                    m.add("snare", tb + s * step, GSN, 0.30 + 0.035 * ((s + (8 if kbar == 7 else 0)) % 16) + 0.10 * (kbar - 6))
                m.kick(tb, KICK, 0.84)
                m.midi(bar * 4, 0.3, 36, 116, 10)
        else:
            for s in (0, 4, 8, 12):
                m.kick(tb + s * step, KICK, 0.94 if s in (0, 8) else 0.86)
                m.midi(bar * 4 + s / 4, 0.25, 36, 120, 10)
            if sec == "groove" and bar % 2 == 1:
                m.kick(tb + 14 * step, KICK, 0.72)
                m.midi(bar * 4 + 3.5, 0.25, 36, 110, 10)
            if sec in ("hook", "final") or (sec == "riff1" and kbar >= 8):
                for s in (4, 12):
                    m.add("snare", tb + s * step, GSN, 0.90 if sec != "final" else 0.96)
                    m.add("snare", tb + s * step, CLAP, 0.42)
                    m.midi(bar * 4 + s / 4, 0.25, 38, 112, 10)
            elif sec == "groove":
                for s in (4, 12):
                    m.add("snare", tb + s * step, CLAP, 0.62)
                    m.midi(bar * 4 + s / 4, 0.25, 39, 110, 10)
            elif sec == "riff1":
                for s in (4, 12):
                    m.add("snare", tb + s * step, CLAP, 0.56)
                    m.midi(bar * 4 + s / 4, 0.25, 39, 108, 10)
            if kbar % 4 == 3 and sec in ("riff1", "hook", "final"):
                for i, s in enumerate((13, 14, 15)):
                    m.add("snare", tb + s * step, GSN, 0.34 + 0.12 * i)
            for s in range(16):
                v = 0.36 if s % 4 == 0 else (0.26 if s % 2 == 0 else 0.15)
                m.add("hats", tb + s * step, HAT, v, pan=0.18 if s % 2 == 0 else -0.18)
            for s in (2, 6, 10, 14):
                m.add("hats", tb + s * step, OHAT, 0.28, pan=-0.22)
        if kbar == 0 and sec in ("riff1", "hook", "final"):
            m.add("fx", tb, CRASH, 0.46)
            m.midi(bar * 4, 0.5, 49, 105, 10)
        if kbar == 0 and sec == "final":
            m.add("fx", tb, BOOM, 0.80)
            m.add("fx", tb, SIREN, 0.40)
        # ---- bass
        if sec == "groove" or sec == "riff1" or sec == "final":
            rb = c["root"] + 12
            for s, off in ((0, 0), (2, 0), (4, 0), (6, 12), (7, 0), (8, 0), (10, 12), (11, 7), (12, 0), (14, 12), (15, 7)):
                nn = rb + off
                y = note(cache, ("b", nn), lambda q=nn: dsp.bass_note(q, step * 1.7, cutoff=620, drive=2.1, sub=0.6))
                m.add("bass", tb + s * step, y, 0.52)
                m.midi(bar * 4 + s / 4, 0.2, nn - 12, 104, 1)
            m.add("bass", tb, note(cache, ("sub", c["root"]), lambda q=c["root"]: sub_note(q, 0.95 * m.bar, 0.008, 0.08)), 0.46)
        elif sec == "break":
            if kbar >= 4:
                rb = c["root"] + 12
                y = note(cache, ("wob", rb), lambda q=rb: wobble_bass(q, 1.1 * m.bar, rate=2.33, cutoff=1300.0, drive=2.6))
                m.add("bass", tb, y, 0.46)
                m.add("bass", tb + 2 * spb, note(cache, ("wob2", rb), lambda q=rb: wobble_bass(q, 0.8 * m.bar, rate=4.67, cutoff=1500.0, drive=2.6, phase=1.0)), 0.42)
                m.add("bass", tb, note(cache, ("sub", c["root"]), lambda q=c["root"]: sub_note(q, 0.95 * m.bar, 0.008, 0.08)), 0.42)
        elif sec == "hook":
            rb = c["root"] + 12
            for s in (0, 3, 6, 8, 11, 14):
                off = 12 if s in (6, 14) else (7 if s == 11 else 0)
                nn = rb + off
                y = note(cache, ("b", nn), lambda q=nn: dsp.bass_note(q, step * 1.7, cutoff=620, drive=2.1, sub=0.6))
                m.add("bass", tb + s * step, y, 0.50)
                m.midi(bar * 4 + s / 4, 0.2, nn - 12, 104, 1)
            m.add("bass", tb, note(cache, ("sub", c["root"]), lambda q=c["root"]: sub_note(q, 0.95 * m.bar, 0.008, 0.08)), 0.46)
        # ---- brass stabs in groove
        if sec == "groove":
            for s in (2, 10):
                y = note(cache, ("bstab", ch), lambda c=c: dos_fm.brass(c["pad"], dur=0.22, index=1.6))
                m.add("stab", tb + s * step, y, 0.32)
                m.midi(bar * 4 + s / 4, 0.3, c["pad"][0], 95, 2)
        # ---- fx
        if (sec == "riff1" and kbar == 12) or (sec == "break" and kbar == 6):
            m.add("fx", tb, dsp.riser(4 * m.bar), 0.48)
        if sec == "hook" and kbar in (0, 8):
            m.add("fx", tb, SIREN, 0.36)
    # ---- lead (hook + final)
    lead_plan = [(32, IRON_HOOK, False, 0.48), (36, IRON_HOOK, False, 0.48), (40, IRON_HOOK, False, 0.50),
                 (44, IRON_HOOK, True, 0.50), (56, IRON_HOOK, True, 0.50)]
    for b0, phr, layer, g in lead_plan:
        for b, d, nn in phr:
            y = note(cache, ("lead", nn, round(d * spb, 4)), lambda q=nn, dd=d: phobia_song.fm_lead(q, dd * spb, layer=layer))
            m.add("lead", (b0 * 4 + b) * spb, y, g)
            m.midi(b0 * 4 + b, d, nn, 100, 4)
    return m


# ================================================================ 3. TITAN'S GATE
# Epic cinematic trailer music. C minor, 104 BPM, 56 bars = 129.2 s.

TITAN_CH = {
    "Cm": dict(root=36, pad=[48, 55, 60, 63], high=[72, 75, 79, 84]),
    "Ab": dict(root=32, pad=[44, 51, 56, 60], high=[68, 72, 75, 80]),
    "Eb": dict(root=39, pad=[51, 55, 58, 63], high=[67, 70, 75, 79]),
    "Bb": dict(root=34, pad=[46, 53, 58, 62], high=[70, 74, 77, 82]),
    "G":  dict(root=43, pad=[43, 50, 55, 59], high=[67, 71, 74, 79]),
}
# 8-bar heroic theme (32 beats): bars 1-4 then bars 5-8 (higher).
TITAN_THEME = [
    (0, 1.5, 72), (1.5, .5, 75), (2, 1, 79), (3, 1, 79),
    (4, 1, 80), (5, .5, 79), (5.5, .5, 77), (6, 2, 75),
    (8, 1, 77), (9, .5, 79), (9.5, .5, 82), (10, 1, 79), (11, 1, 77),
    (12, 1.5, 74), (13.5, .5, 77), (14, 2, 74),
    (16, 1.5, 79), (17.5, .5, 82), (18, 1, 84), (19, 1, 84),
    (20, 1, 80), (21, .5, 82), (21.5, .5, 84), (22, 2, 80),
    (24, 1, 79), (25, .5, 77), (25.5, .5, 79), (26, 1, 82), (27, 1, 79),
    (28, 2, 74), (30, 1, 77), (31, 1, 74),
]
# 8-bar quiet B theme (32 beats) over Ab Bb Cm Cm Ab Bb G G.
TITAN_B = [
    (0, 2, 68), (2, 1, 72), (3, 1, 75),
    (4, 2, 70), (6, 1, 74), (7, 1, 77),
    (8, 2, 72), (10, 1, 75), (11, 1, 79),
    (12, 3, 72), (15, 1, 75),
    (16, 2, 80), (18, 1, 79), (19, 1, 75),
    (20, 2, 77), (22, 1, 82), (23, 1, 79),
    (24, 1, 79), (25, 1, 83), (26, 2, 79),
    (28, 1, 80), (29, 1, 79), (30, 2, 74),
]


def build_titan(spec):
    secs = [("intro", 8), ("build", 8), ("theme1", 16), ("B", 8), ("finale", 12), ("outro", 4)]
    at, bars = secmap(secs)
    m = Mix(bars, 104)
    spb, step = m.spb, m.step
    prog = (["Cm", "Cm", "Ab", "Ab", "Eb", "Eb", "Bb", "Bb"] + ["Cm", "Ab", "Eb", "Bb"] * 2
            + ["Cm", "Ab", "Eb", "Bb"] * 4 + ["Ab", "Bb", "Cm", "Cm", "Ab", "Bb", "G", "G"]
            + ["Cm", "Ab", "Eb", "Bb"] * 3 + ["Cm"] * 4)
    assert len(prog) == bars, len(prog)
    KICK = dsp.kick(duration=0.50, f_start=115.0, f_end=40.0, pitch_decay=0.055, amp_decay=0.22, drive=1.6, click=0.12)
    T_BIG = taiko(33, dur=1.0, drive=2.0, skin=0.22, seed=67)
    T_MID = taiko(38, dur=0.7, drive=1.8, skin=0.20, seed=68)
    T_HI = taiko(45, dur=0.45, drive=1.6, skin=0.18, seed=69)
    SN = phobia_song.gated_snare(seed=19, gate=0.24)
    HAT = dsp.hat()
    CRASH, BOOM = pop.crash(2.4, 0.6), pop.boom()
    RISER4 = dsp.riser(4 * m.bar)
    cache = {}
    bang = 52
    for bar in range(bars):
        sec, kbar, slen = at[bar]
        ch = prog[bar]
        c = TITAN_CH[ch]
        tb = bar * m.bar
        tn = c["high"]
        big = sec in ("theme1", "finale") or (sec == "build" and kbar >= 4)
        # ---- strings + choir
        slv = {"intro": 0.9, "build": 0.95, "theme1": 0.9, "B": 0.62, "finale": 1.0, "outro": 0.9}[sec]
        pv = note(cache, ("str", ch), lambda c=c: dsp.pad_chord(c["pad"] + c["high"][:2], m.bar, cutoff=2100, attack=0.10, release=0.45))
        m.add("pad", tb, pv, 0.36 * slv)
        vowel = "ooh" if (sec == "B" or (sec == "intro" and kbar < 4)) else "aah"
        clv = {"intro": 0.55, "build": 0.9, "theme1": 0.85, "B": 0.55, "finale": 1.0, "outro": 0.75}[sec]
        if bar <= bang or sec == "outro":
            cv = note(cache, ("vox", ch, vowel), lambda c=c: soul_song.vox_chord([c["pad"][1], c["pad"][2], c["pad"][3]], m.bar, vowel))
            m.add("pad", tb, cv, 0.34 * clv)
        if bar == bang:
            m.kick(tb, KICK, 0.95)
            m.add("kick", tb, T_BIG, 0.85)
            m.add("fx", tb, CRASH, 0.60)
            m.add("fx", tb, BOOM, 0.9)
            c0 = TITAN_CH["Cm"]
            m.add("stab", tb, note(cache, ("endbrass",), lambda p=c0["pad"]: dos_fm.brass([p[0] - 12] + p + [p[0]], dur=7.5, index=1.25)), 0.50)
            m.add("lead", tb, note(cache, ("endlead",), lambda: dsp.lead_note(84, 3.4, cutoff=4200)), 0.48)
            m.add("lead", tb, note(cache, ("endbell",), lambda: chip.bell_note(96, 1.6, ratio=3.5, index=2.2, decay=0.5)), 0.30)
            m.midi(bar * 4, 0.5, 36, 127, 10)
            continue
        if bar > bang:
            for bt, idx in ((0, 3), (1.5, 2), (2.5, 3)):
                m.add("bells", tb + bt * spb, note(cache, ("bell", tn[idx]), lambda q=tn[idx]: chip.bell_note(q + 12, 1.0, ratio=3.5, index=2.2, decay=0.38)), 0.28)
            continue
        # ---- EP arpeggio figuration (intro and B)
        if sec == "intro" or sec == "B":
            g = 0.24 if sec == "intro" else 0.30
            if sec == "intro" and kbar < 2:
                g = 0.20
            fig = [0, 1, 2, 3, 2, 1, 2, 3]
            for i, s in enumerate(range(0, 16, 2)):
                nn = tn[fig[i]]
                y = note(cache, ("ep", nn), lambda q=nn: soul_song.ep_note(q, 1.5 * spb, bright=1.05))
                m.add("arp", tb + s * step, y, g * (1.0 if i % 4 == 0 else 0.82))
                m.midi(bar * 4 + s / 4, 0.4, nn, 84, 3)
        # ---- high string arp (theme second pass + finale)
        if (sec == "theme1" and kbar >= 8) or sec == "finale":
            tnx = tn + [tn[0] + 12]
            for s, idx in enumerate(ARP16):
                y = note(cache, ("sarp", tnx[idx]), lambda q=tnx[idx]: dsp.arp_note(q, step * 0.9, cutoff=2600.0, wave="saw"))
                v = 1.0 if s % 4 == 0 else (0.8 if s % 2 == 0 else 0.62)
                m.add("arp", tb + s * step, y, 0.30 * v, pan=0.28 if s % 2 == 0 else -0.28)
        # ---- brass chords
        if sec in ("build", "theme1", "finale") or sec == "B":
            bg = {"build": 0.30, "theme1": 0.32, "finale": 0.38, "B": 0.17}[sec]
            if sec == "theme1" and kbar < 8:
                bg = 0.28
            y = note(cache, ("brass", ch), lambda c=c: dos_fm.brass([c["pad"][0] - 12] + c["pad"], dur=0.92 * m.bar, index=1.3))
            m.add("stab", tb, y, bg)
            m.midi(bar * 4, 2.0, c["pad"][0], 92, 2)
        # ---- drums
        if sec == "intro":
            if bar in (0, 4):
                m.kick(tb, KICK, 0.80)
                m.add("fx", tb, BOOM, 0.6)
                m.midi(bar * 4, 0.5, 36, 110, 10)
            if kbar >= 4:
                for s in (0, 8):
                    m.add("kick", tb + s * step, T_BIG, 0.48)
                    m.midi(bar * 4 + s / 4, 0.3, 36, 100, 10)
        elif sec == "build":
            for s in (0, 8):
                m.add("kick", tb + s * step, T_BIG, 0.78)
                m.kick(tb + s * step, KICK, 0.72)
                m.midi(bar * 4 + s / 4, 0.3, 36, 110, 10)
            for s in (6, 14):
                m.add("kick", tb + s * step, T_MID, 0.55)
                m.midi(bar * 4 + s / 4, 0.25, 41, 96, 10)
            for s in (4, 12):
                m.add("snare", tb + s * step, SN, 0.58 if kbar < 4 else 0.72)
                m.midi(bar * 4 + s / 4, 0.25, 38, 104, 10)
            if kbar >= 6:
                for s in (range(0, 16, 2) if kbar == 6 else range(0, 16)):
                    m.add("snare", tb + s * step, SN, 0.30 + 0.030 * ((s + (16 if kbar == 7 else 0)) % 32))
        elif sec in ("theme1", "finale"):
            second = (sec == "theme1" and kbar >= 8) or sec == "finale"
            if not second:
                for s in (0, 8):
                    m.add("kick", tb + s * step, T_BIG, 0.80)
                    m.midi(bar * 4 + s / 4, 0.3, 36, 112, 10)
                m.kick(tb, KICK, 0.78)
                m.add("kick", tb + 14 * step, T_MID, 0.52)
                m.midi(bar * 4 + 3.5, 0.25, 41, 96, 10)
            else:
                for s in (0, 3, 5, 8, 11, 13):
                    m.add("kick", tb + s * step, T_BIG, 0.86 if s in (0, 8) else 0.72)
                    m.midi(bar * 4 + s / 4, 0.3, 36, 118, 10)
                for s in (0, 8):
                    m.kick(tb + s * step, KICK, 0.86)
                for s in (6, 14):
                    m.add("kick", tb + s * step, T_MID, 0.62)
                    m.midi(bar * 4 + s / 4, 0.25, 41, 100, 10)
                for i, s in enumerate(range(0, 16, 2)):
                    if s in (0, 6, 8, 14):
                        continue
                    m.add("kick", tb + s * step, T_HI, 0.44, pan=0.2 if i % 2 else -0.2)
            for s in (4, 12):
                m.add("snare", tb + s * step, SN, 0.82 if not second else 0.88)
                m.midi(bar * 4 + s / 4, 0.25, 38, 108 if not second else 112, 10)
            for s in range(0, 16, 2):
                m.add("hats", tb + s * step, HAT, 0.30 if s % 4 == 0 else 0.20, pan=0.2)
        elif sec == "B":
            if kbar < 6:
                m.add("kick", tb, T_BIG, 0.38)
                m.add("kick", tb + 8 * step, T_MID, 0.26)
                m.midi(bar * 4, 0.3, 36, 96, 10)
            else:
                for s in ((range(8, 16)) if kbar == 6 else range(0, 16)):
                    m.add("snare", tb + s * step, SN, 0.30 + 0.032 * ((s + (8 if kbar == 7 else 0)) % 16) + 0.10 * (kbar - 6))
        if kbar == 0 and sec in ("theme1", "finale"):
            m.add("fx", tb, CRASH, 0.44)
            m.midi(bar * 4, 0.5, 49, 105, 10)
        if kbar == 0 and sec == "finale":
            m.add("fx", tb, BOOM, 0.85)
        if sec == "finale" and kbar % 2 == 0:
            m.add("bells", tb, note(cache, ("bell", tn[3]), lambda q=tn[3]: chip.bell_note(q + 12, 1.0, ratio=3.5, index=2.2, decay=0.38)), 0.30)
        # ---- bass (sub + low body)
        if sec in ("build", "theme1", "finale"):
            m.add("bass", tb, note(cache, ("sub", c["root"]), lambda q=c["root"]: sub_note(q, 0.95 * m.bar, 0.02, 0.10)), 0.50)
            m.add("bass", tb, note(cache, ("bb", c["root"] + 12), lambda q=c["root"] + 12: dsp.bass_note(q, 0.92 * m.bar, cutoff=270, drive=1.25, sub=0.8)), 0.50)
            m.midi(bar * 4, 3.5, c["root"], 100, 1)
        # ---- bells in intro
        if sec == "intro" and kbar % 2 == 0:
            for bt, idx in ((0, 3), (1.5, 2), (2.5, 3)):
                m.add("bells", tb + bt * spb, note(cache, ("bell", tn[idx]), lambda q=tn[idx]: chip.bell_note(q + 12, 1.0, ratio=3.5, index=2.2, decay=0.38)), 0.28)
        # ---- risers
        if (sec == "build" and kbar == 4) or (sec == "B" and kbar == 6) or (sec == "finale" and kbar == 8):
            m.add("fx", tb, RISER4, 0.44)
    # ---- lead: theme 1 (two passes) and finale
    lead_plan = [(16, TITAN_THEME, False, 0.42), (24, TITAN_THEME, True, 0.48), (40, TITAN_THEME, True, 0.50),
                 (48, [n for n in TITAN_THEME if n[0] < 16], True, 0.50)]
    for b0, phr, layer, g in lead_plan:
        for b, d, nn in phr:
            y = note(cache, ("lead", nn, round(d * spb, 4)), lambda q=nn, dd=d: dsp.lead_note(q, dd * spb, cutoff=4000))
            m.add("lead", (b0 * 4 + b) * spb, y, g)
            m.midi(b0 * 4 + b, d, nn, 100, 4)
            if layer:
                y2 = note(cache, ("lead", nn + 12, round(d * spb, 4)), lambda q=nn, dd=d: dsp.lead_note(q, dd * spb, cutoff=4600))
                m.add("lead", (b0 * 4 + b) * spb, y2, 0.24)
    # ---- horn line: theme octave below (brass) on the full passes + B melody on EP
    horn_plan = [(24, TITAN_THEME, 0.34), (40, TITAN_THEME, 0.36), (48, [n for n in TITAN_THEME if n[0] < 16], 0.36)]
    for b0, phr, g in horn_plan:
        for b, d, nn in phr:
            y = note(cache, ("horn", nn, round(d * spb, 4)), lambda q=nn, dd=d: dos_fm.brass([q - 12, q], dur=dd * spb * 0.95, index=1.25))
            m.add("stab", (b0 * 4 + b) * spb, y, g)
            m.midi(b0 * 4 + b, d, nn - 12, 100, 2)
    for b, d, nn in TITAN_B:
        y = note(cache, ("eplead", nn, round(d * spb, 4)), lambda q=nn, dd=d: soul_song.ep_note(q, dd * spb * 0.98, bright=1.15))
        m.add("lead", (32 * 4 + b) * spb, y, 0.38)
        m.midi(32 * 4 + b, d, nn, 96, 4)
    return m


# ================================================================ 4. BASS REACTOR
# Dubstep / bass, half-time. F minor, 140 BPM, 56 bars = 96.0 s.

BASS_CH = {
    "Fm": dict(root=29, arp=[65, 68, 72, 77], pad=[53, 56, 60, 65]),   # F1 root; F3 Ab3 C4 F4
    "Db": dict(root=37, arp=[61, 65, 68, 73], pad=[49, 53, 56, 61]),
    "Ab": dict(root=32, arp=[63, 68, 72, 75], pad=[44, 51, 56, 60]),
    "Eb": dict(root=39, arp=[63, 67, 70, 75], pad=[51, 55, 58, 63]),
}
BASS_HOOK = [(0, .5, 77), (.5, .5, 80), (1, 1, 84), (2, .5, 82), (2.5, .5, 80), (3, 1, 77),
             (4, 1, 77), (5, .5, 80), (5.5, .5, 77), (6, 2, 73),
             (8, .5, 75), (8.5, .5, 80), (9, 1, 84), (10, .5, 80), (10.5, .5, 84), (11, 1, 87),
             (12, 1, 82), (13, .5, 79), (13.5, .5, 82), (14, 2, 75)]
# growl patterns: (beat, dur, wobble rate Hz, semitone offset, phase)
BASS_GROWL_A = [(0.0, 0.9, 2.33, 0, 0.0), (1.5, 0.5, 4.67, 0, 0.5), (2.0, 0.75, 3.5, "third", 1.0),
                (2.75, 0.25, 7.0, 0, 0.2), (3.25, 0.75, 4.67, 0, 0.8)]
BASS_GROWL_B = [(0.0, 1.4, 2.33, 0, 0.0), (1.5, 0.5, 6.0, 12, 0.4), (2.0, 0.5, 4.67, 0, 0.6),
                (2.5, 0.5, 7.0, 7, 0.9), (3.0, 0.5, 4.67, 0, 0.1), (3.5, 0.5, 9.33, 0, 0.5)]


def build_bass(spec):
    secs = [("intro", 8), ("drop1", 16), ("break", 8), ("drop2", 16), ("outro", 8)]
    at, bars = secmap(secs)
    m = Mix(bars, 140)
    spb, step = m.spb, m.step
    prog = ["Fm", "Db", "Ab", "Eb"] * 13 + ["Fm", "Fm", "Fm", "Fm"]
    assert len(prog) == bars, len(prog)
    KICK = dsp.kick(duration=0.38, f_start=150.0, f_end=46.0, pitch_decay=0.035, amp_decay=0.14, drive=2.6, click=0.35)
    SN = pop.clap_snare()
    SNB = phobia_song.gated_snare(seed=19, gate=0.20)
    HAT, OHAT = dsp.hat(), dsp.open_hat()
    CRASH, BOOM = pop.crash(), pop.boom()
    RISER4 = dsp.riser(4 * m.bar)
    LAZER = lazer(0.45, 2600.0, 160.0)
    T_SOFT = taiko(36, dur=0.9, drive=1.4, skin=0.14, seed=70)
    cache = {}
    bang = 52
    for bar in range(bars):
        sec, kbar, slen = at[bar]
        ch = prog[bar]
        c = BASS_CH[ch]
        tb = bar * m.bar
        tn = c["arp"] + [c["arp"][0] + 12]
        drop = sec in ("drop1", "drop2")
        # ---- pad
        if not drop or (sec == "drop1" and kbar < 4):
            lv = {"intro": 0.9, "break": 1.0, "drop1": 0.7, "outro": 0.85}[sec]
            pv = note(cache, ("pad", ch), lambda c=c: pop.pad_saw(c["pad"] + [c["pad"][0] + 12], m.bar, cutoff=1800, attack=0.06, release=0.45))
            m.add("pad", tb, pv, 0.34 * lv)
        if sec == "break" or (sec == "intro" and kbar >= 4):
            cv = note(cache, ("choir", ch), lambda c=c: dsp.lp(phobia_song.dark_choir(c["pad"] + [c["pad"][-1] + 12], m.bar), 2600.0, 2))
            m.add("pad", tb, cv, 0.26)
        if bar == bang:
            m.kick(tb, KICK, 0.95)
            m.add("fx", tb, CRASH, 0.55)
            m.add("fx", tb, BOOM, 0.9)
            c0 = BASS_CH["Fm"]
            m.add("bass", tb, note(cache, ("endgrowl",), lambda: wobble_bass(41, 3.0, rate=2.33, cutoff=1400.0, drive=2.8)), 0.55)
            m.add("bass", tb, note(cache, ("endsub",), lambda: sub_note(29, 2.6, 0.01, 0.8)), 0.6)
            m.add("lead", tb, note(cache, ("endlead",), lambda p=c0["arp"]: dsp.lead_note(p[3] + 12, 2.6, cutoff=4200)), 0.50)
            m.add("stab", tb, note(cache, ("endst",), lambda p=c0["pad"]: dsp.stab([p[0] + 12, p[1] + 12, p[2] + 12], dur=1.3, cutoff=2800, detune=12)), 0.42)
            m.midi(bar * 4, 0.5, 36, 127, 10)
            continue
        if bar > bang:
            continue
        # ---- drums: half-time
        if drop or sec == "outro":
            ks = [0]
            if bar % 4 == 2:
                ks = [0, 6]
            elif bar % 4 == 3:
                ks = [0, 10]
            for s in ks:
                m.kick(tb + s * step, KICK, 0.92 if s == 0 else 0.82)
                m.midi(bar * 4 + s / 4, 0.3, 36, 118, 10)
            m.add("snare", tb + 8 * step, SN, 0.92)
            m.add("snare", tb + 8 * step, SNB, 0.40)
            m.midi(bar * 4 + 2, 0.3, 38, 116, 10)
            if kbar % 8 == 7:
                for i, s in enumerate((12, 13, 14, 15)):
                    m.add("snare", tb + s * step, SN, 0.34 + 0.10 * i)
                    m.midi(bar * 4 + s / 4, 0.2, 38, 100 + 5 * i, 10)
            for s in range(16):
                v = 0.40 if s % 4 == 0 else (0.28 if s % 2 == 0 else 0.16)
                m.add("hats", tb + s * step, HAT, v, pan=0.2 if s % 2 == 0 else -0.2)
            if sec == "drop2":
                for s in range(1, 16, 2):
                    m.add("hats", tb + s * step, HAT, 0.16, pan=-0.22)
            for s in (6, 14):
                m.add("hats", tb + s * step, OHAT, 0.28, pan=-0.25)
        elif sec == "break" or sec == "intro":
            if not (sec == "intro" and kbar < 4):
                for s in range(0, 16, 2):
                    m.add("hats", tb + s * step, HAT, 0.24 if s % 4 == 0 else 0.16, pan=0.2)
            if sec == "break" and 4 <= kbar < 6:
                m.add("kick", tb, T_SOFT, 0.62)
                m.midi(bar * 4, 0.3, 36, 104, 10)
            if kbar >= 6:
                for s in ((range(8, 16)) if kbar == 6 else range(0, 16)):
                    m.add("snare", tb + s * step, SN, 0.30 + 0.032 * ((s + (8 if kbar == 7 else 0)) % 16))
                    m.midi(bar * 4 + s / 4, 0.2, 38, 96, 10)
        if kbar == 0 and sec in ("drop1", "drop2"):
            m.add("fx", tb, CRASH, 0.46)
            m.midi(bar * 4, 0.5, 49, 105, 10)
        # ---- growl bass + sub
        if drop or sec == "outro":
            rb = c["root"] + 12
            third = 3 if ch == "Fm" else 4
            pat = BASS_GROWL_B if (bar % 4 == 3) else BASS_GROWL_A
            for bt, dl, rate, off, ph in pat:
                o = third if off == "third" else off
                nn = rb + o
                key = ("gr", nn, round(dl * spb, 3), rate, ph)
                y = note(cache, key, lambda q=nn, dd=dl, r=rate, p=ph: wobble_bass(q, dd * spb, rate=r, cutoff=1500.0, drive=2.7, phase=p, formant=0.35))
                m.add("bass", tb + bt * spb, y, 0.58)
                m.midi(bar * 4 + bt, dl, nn - 12, 106, 1)
            m.add("bass", tb, note(cache, ("sub", c["root"]), lambda q=c["root"]: sub_note(q, 0.95 * m.bar, 0.01, 0.10)), 0.50)
        elif sec == "break" and kbar >= 4:
            rb = c["root"] + 12
            y = note(cache, ("halfgr", ch), lambda q=rb, c=c: wobble_bass(q, 1.6 * spb, rate=2.33, cutoff=900.0, drive=2.2, sub=0.6))
            m.add("bass", tb, y, 0.40)
            m.add("bass", tb, note(cache, ("sub", c["root"]), lambda q=c["root"]: sub_note(q, 0.95 * m.bar, 0.01, 0.10)), 0.40)
        # ---- filter arp (intro, break, drops light)
        if sec in ("intro", "break") or (sec == "drop1" and kbar < 4):
            g = {"intro": 0.36, "break": 0.28, "drop1": 0.34}[sec]
            if sec == "intro" and kbar < 4:
                g = 0.30
            for s, idx in enumerate(ARP16):
                y = note(cache, ("arp", tn[idx]), lambda q=tn[idx]: pop.pluck(q, step * 1.5, cutoff=1500.0, detune=9.0))
                v = 1.0 if s % 4 == 0 else (0.8 if s % 2 == 0 else 0.62)
                m.add("arp", tb + s * step, y, g * v, pan=0.26 if s % 2 == 0 else -0.26)
        # ---- stabs in drop2
        if sec == "drop2":
            for s in (4, 12):
                st = note(cache, ("stab", ch), lambda c=c: dsp.stab([n + 12 for n in c["pad"][:3]], dur=0.20, cutoff=2600, detune=10))
                m.add("stab", tb + s * step, st, 0.32)
        # ---- bells (hook motif as chimes) in intro and break
        if (sec == "intro" and kbar < 4) or (sec == "break" and kbar < 6):
            for bt, idx in ((0, 3), (1.5, 2), (2.5, 3), (3.0, 1)):
                m.add("bells", tb + bt * spb, note(cache, ("bell", tn[idx]), lambda q=tn[idx]: chip.bell_note(q + 12, 1.0, ratio=3.5, index=2.2, decay=0.36)), 0.30)
        elif drop and kbar % 4 == 0:
            m.add("bells", tb, note(cache, ("bellh", ch), lambda c=c: chip.bell_note(c["arp"][3] + 12, 0.9, ratio=3.5, index=2.2, decay=0.32)), 0.26)
        # ---- fx
        if (sec == "intro" and kbar == 4) or (sec == "break" and kbar == 4):
            m.add("fx", tb, RISER4, 0.46)
        if (sec == "drop1" and kbar == 0) or (sec == "drop2" and kbar == 0) or (sec == "drop2" and kbar == 8):
            m.add("fx", tb, LAZER, 0.42)
    # ---- hook: bells in the first half of drop 1, full lead in drop 2 + outro
    lead_plan = [(8, [(b, d, n) for b, d, n in BASS_HOOK if b < 8], "bell", 0.44),
                 (12, [(b, d, n) for b, d, n in BASS_HOOK if b >= 8], "bell", 0.44),
                 (32, BASS_HOOK, "lead", 0.46), (36, BASS_HOOK, "lead", 0.48),
                 (40, BASS_HOOK, "lead", 0.48), (44, BASS_HOOK, "lead", 0.50),
                 (48, BASS_HOOK, "lead", 0.48)]
    for b0, phr, kind, g in lead_plan:
        for b, d, nn in phr:
            if kind == "bell":
                y = note(cache, ("lbell", nn, round(d * spb, 4)), lambda q=nn, dd=d: chip.bell_note(q + 12, dd * spb + 0.3, ratio=3.5, index=2.3, decay=0.36))
                m.add("bells", (b0 * 4 + b) * spb, y, g)
            else:
                y = note(cache, ("lead", nn, round(d * spb, 4)), lambda q=nn, dd=d: dsp.lead_note(q, dd * spb, cutoff=4400))
                m.add("lead", (b0 * 4 + b) * spb, y, g)
                if b0 >= 40:
                    y2 = note(cache, ("lead", nn + 12, round(d * spb, 4)), lambda q=nn, dd=d: dsp.lead_note(q, dd * spb, cutoff=5000))
                    m.add("lead", (b0 * 4 + b) * spb, y2, 0.22)
            m.midi(b0 * 4 + b, d, nn, 100, 4)
    # ---- EP hook in the break (bars 26..31: first 6 bars worth)
    if True:
        for b, d, nn in BASS_HOOK:
            if b >= 16:
                continue
            y = note(cache, ("ep", nn, round(d * spb, 4)), lambda q=nn, dd=d: soul_song.ep_note(q, dd * spb * 0.98, bright=1.15))
            m.add("lead", (26 * 4 + b) * spb, y, 0.36)
            m.midi(26 * 4 + b, d, nn, 96, 4)
    return m


SPECS = {
    "jungle": dict(stem="CTRL-V_JUNGLE_FURY", title="JUNGLE FURY", fn=build_jungle,
                   gains=dict(kick=0.64, snare=1.85, hats=1.15, bass=1.65, arp=1.75, stab=0.8, pad=1.0, lead=0.84, bells=1.25, fx=0.9),
                   duck=dict(bass=0.28, arp=0.14, pad=0.22, stab=0.12, lead=0.08),
                   send=dict(snare=0.12, arp=0.10, stab=0.10, pad=0.22, lead=0.20, bells=0.30, fx=0.14),
                   rms_db=-14.1, fade_out_s=2.0),
    "iron": dict(stem="CTRL-V_IRON_ENGINE", title="IRON ENGINE", fn=build_iron,
                 gains=dict(kick=0.40, snare=1.9, hats=1.8, bass=1.0, arp=1.0, stab=1.25, pad=1.5, lead=1.6, bells=1.0, fx=0.85),
                 duck=dict(bass=0.25, pad=0.15, stab=0.10, lead=0.06),
                 send=dict(snare=0.12, stab=0.12, pad=0.24, lead=0.20, fx=0.14),
                 rms_db=-13.4, fade_out_s=2.6),
    "titan": dict(stem="CTRL-V_TITANS_GATE", title="TITAN'S GATE", fn=build_titan,
                  gains=dict(kick=0.42, snare=2.6, hats=2.4, bass=1.25, arp=1.40, stab=1.05, pad=0.80, lead=0.90, bells=2.0, fx=0.75),
                  duck=dict(bass=0.15, pad=0.10, stab=0.08, lead=0.05, arp=0.08),
                  send=dict(snare=0.18, arp=0.12, stab=0.16, pad=0.30, lead=0.24, bells=0.32, fx=0.16),
                  rms_db=-13.8, fade_out_s=3.0, tp_db=-1.25),
    "bass": dict(stem="CTRL-V_BASS_REACTOR", title="BASS REACTOR", fn=build_bass,
                 gains=dict(kick=0.95, snare=2.0, hats=1.35, bass=1.35, arp=1.55, stab=2.0, pad=1.0, lead=1.05, bells=1.1, fx=0.9),
                 duck=dict(bass=0.22, arp=0.12, pad=0.15, stab=0.10, lead=0.08),
                 send=dict(snare=0.14, arp=0.10, stab=0.12, pad=0.26, lead=0.22, bells=0.34, fx=0.16),
                 rms_db=-13.9, fade_out_s=2.6),
}


def build_all(out_dir="songs", only=None, verbose=True):
    results = []
    for name, spec in SPECS.items():
        if only and name != only:
            continue
        m = spec["fn"](spec)
        mix, stems, stats = finish(m, spec["gains"], spec["duck"], spec["send"],
                                   rms_db=spec.get("rms_db", -13.4), ceiling_db=spec.get("ceiling_db", -1.5),
                                   tp_db=spec.get("tp_db", -0.85), fade_out_s=spec["fade_out_s"],
                                   ir_kw=spec.get("ir_kw"), verbose=verbose, label=spec["title"])
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        wav = out_dir / f"{spec['stem']}.wav"
        sf.write(str(wav), mix.astype(np.float32), SR, subtype="PCM_24")
        mid = out_dir / f"{spec['stem']}.mid"
        write_midi(mid, m.ev, bpm=m.bpm)
        results.append(dict(name=name, wav=wav, mid=mid, midi=mid, stats=stats, title=spec["title"],
                            bpm=int(m.bpm), bars=m.bars, notes=len(m.ev), duration_s=len(mix) / SR))
        _ = stems
    return results
