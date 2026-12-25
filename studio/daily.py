"""CTRL-V song of the day: one new variation from the song engines.

Each date gives one new instrumental song. On six days of the week the style
turns in a fixed order (rave, sky, pulse, funk, modem, neon) from the module-era
engines. Every Sunday (from 2026-12-24 on) the song is the new eight-bit style
from WTF_MACHINE. The date is the seed: the same date always gives the same
song.

What changes per date:
  - key: every chord, bass note, arp, lead and bang chord moves to another
    minor key (the whole song is transposed);
  - tempo: the BPM moves inside the tempo window of the style;
  - lead melody: new phrases (A, B, hook) are written from the chord tones and
    the minor scale of the day, with a seeded rhythm;
  - bass riff (pulse, funk, modem, eight-bit) and the 16th-note arp contour:
    seeded variants.

What stays from the engine (module6 or wtf): the form (intro / ... / bang),
the drum patterns, the voices and the master chain (module6.finish). No copied
melodies, no vocals. Six checks guard every song (length, clips, true peak,
loudness, stereo, MIDI read-back); a song that fails a check is not published.
"""
from __future__ import annotations

from datetime import date as _date
from pathlib import Path

import numpy as np
import soundfile as sf

from . import module6 as m6
from . import wtf as _wtf
from .dsp import SR
from .midi_export import write_midi

STYLES = ["rave", "sky", "pulse", "funk", "modem", "neon"]
BIT_STYLE = "wtf"                                   # eight-bit style from WTF_MACHINE
BIT_WEEKDAY = 6                                     # Sunday (Monday = 0)
BIT_FROM = _date(2026, 12, 24)                      # first day of the weekly eight-bit rule
PC = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
MINOR = (0, 2, 3, 5, 7, 8, 10)

# Base key pitch class, base bass root (lowest chord root), tempo window and the
# melody slots of each engine:
#   (phrase name, first bar, bars, low note, high note, grid, density, max note length)
STYLE = {
    "rave": dict(name="RAVE WING", desc="Happy-hardcore rave", badge="rave", label="RAVE",
                 chords="RAVE_CH", pc=9, root=45, bpm=(174, 194),
                 melodies=[("RAVE_A", 8, 4, 70, 81, 0.5, 0.46, 2.0),
                           ("RAVE_HOOK", 24, 4, 74, 87, 0.5, 0.60, 2.0)]),
    "sky": dict(name="SKY MODULE", desc="Fast tracker module", badge="module", label="MODULE",
                chords="SKY_CH", pc=4, root=40, bpm=(166, 186),
                melodies=[("SKY_A", 8, 4, 66, 79, 0.5, 0.46, 2.0),
                          ("SKY_B", 24, 4, 64, 81, 0.5, 0.46, 2.0),
                          ("SKY_HOOK", 40, 8, 70, 86, 0.5, 0.58, 2.0)]),
    "pulse": dict(name="PULSE RUNNER", desc="Techno + tracker", badge="techno", label="TECHNO",
                  chords="PULSE_CH", pc=5, root=41, bpm=(140, 156),
                  melodies=[("PULSE_LEAD", 16, 8, 65, 80, 0.25, 0.40, 1.5)]),
    "funk": dict(name="FUNK BYTE", desc="Tracker funk / pop", badge="funk", label="FUNK",
                 chords="FUNK_CH", pc=9, root=45, bpm=(115, 129),
                 melodies=[("FUNK_A", 4, 4, 69, 79, 0.25, 0.44, 1.5),
                           ("FUNK_HOOK", 12, 4, 74, 86, 0.25, 0.56, 1.5)]),
    "modem": dict(name="MIDNIGHT MODEM", desc="Slow lo-fi chill", badge="chill", label="CHILL",
                  chords="MODEM_CH", pc=2, root=38, bpm=(86, 98),
                  melodies=[("MODEM_A", 20, 4, 62, 74, 0.5, 0.36, 2.5),
                            ("MODEM_HOOK", 12, 4, 64, 77, 0.5, 0.42, 2.5)]),
    "neon": dict(name="NEON STATIC", desc="Slow dark synthwave", badge="night", label="NIGHT",
                 chords="NEON_CH", pc=7, root=43, bpm=(78, 90),
                 melodies=[("NEON_A", 4, 4, 67, 79, 0.5, 0.40, 2.5),
                           ("NEON_HOOK", 16, 4, 67, 79, 0.5, 0.46, 2.5)]),
    # New eight-bit style from WTF_MACHINE. Hooks are grown in plan().
    "wtf": dict(name="WTF_MACHINE", desc="Rough 8-bit NES-style banger", badge="bit", label="8-BIT",
                chords="WTF_CH", pc=9, root=33, bpm=(140, 158),
                melodies=[]),
}

ARP_BANK = [
    [0, 1, 2, 3, 4, 3, 2, 1, 0, 1, 2, 3, 4, 3, 2, 1],
    [0, 1, 2, 3, 4, 3, 2, 1, 2, 3, 4, 3, 2, 1, 0, 1],
    [0, 2, 4, 2, 1, 3, 4, 3, 0, 2, 4, 2, 1, 3, 4, 3],
    [0, 1, 0, 2, 0, 3, 0, 4, 0, 1, 0, 2, 0, 3, 0, 4],
]
ARP_P = [0.40, 0.25, 0.20, 0.15]


def _prog(style):
    """The chord name of each bar, same as the engine of that style."""
    if style == "rave":
        secs = [("intro", 8), ("A", 16), ("hook1", 16), ("break", 8), ("hook2", 16), ("outro", 8)]
        prog = []
        for sec, nbar in secs:
            if sec == "break":
                prog += ["F", "G", "Am", "Am", "F", "G", "C", "C"]
            elif sec == "outro":
                prog += ["Am", "F", "C", "G", "Am", "Am", "Am", "Am"]
            else:
                prog += ["Am", "F", "C", "G"] * (nbar // 4)
        return prog
    if style == "sky":
        return (["Em", "C", "G", "D"] * 2 + ["Em", "C", "G", "D"] * 4
                + ["Am", "C", "G", "D"] * 4 + ["Em", "C", "G", "D", "Em", "C", "Am", "B7"] * 2
                + ["C", "D", "Em", "G", "C", "D", "B7", "B7"]
                + ["Em", "C", "G", "D", "Em", "C", "Am", "B7"] * 2
                + ["Em", "C", "G", "D", "Em", "Em", "Em", "Em"])
    if style == "pulse":
        return ["Fm", "Db", "Bbm", "Eb"] * 20
    if style == "funk":
        return (["Am7", "Am7", "D7", "D7"] + ["Am7", "D7", "Am7", "D7"] * 2 + ["F", "G", "Am7", "Am7"] * 2
                + ["Am7", "D7", "Am7", "D7"] * 2 + ["F", "F", "G", "G", "Am", "Am", "D7", "D7"]
                + ["F", "G", "Am7", "Am7"] * 2 + ["D7", "D7", "Am7", "Am7"]
                + ["F", "G", "Am7", "Am7"] * 2
                + ["Am7", "D7", "Am7", "D7", "Am7", "Am7", "Am7", "Am7"])
    if style == "modem":
        return (["Dm7", "Dm7", "Gm7", "A7"] + ["Dm7", "Bbmaj7", "Gm7", "A7"] * 2
                + ["Fmaj7", "C", "Dm7", "Bbmaj7"] * 2 + ["Dm7", "Bbmaj7", "Gm7", "A7"] * 2
                + ["Gm7", "Gm7", "Bbmaj7", "Bbmaj7", "Gm7", "Gm7", "A7", "A7"]
                + ["Fmaj7", "C", "Dm7", "Bbmaj7"] * 2 + ["Dm7", "Bbmaj7", "Dm7", "Dm7"])
    if style == "wtf":
        return _wtf._prog()
    return (["Gm", "Gm", "Eb", "D7"] + ["Gm", "Bb", "F", "Eb"] * 2 + ["Cm", "Cm", "D7", "D7"]
            + ["Eb", "Bb", "F", "Gm"] * 2 + ["Cm", "Cm", "Eb", "Eb", "Cm", "Cm", "F", "D7"]
            + ["Eb", "Bb", "F", "Gm"] * 2 + ["Gm", "Eb", "Gm", "Gm", "Gm", "Gm", "Gm", "Gm"])


def _transpose(chords, shift):
    out = {}
    for name, c in chords.items():
        out[name] = {k: (v + shift if isinstance(v, int) else [int(n) + shift for n in v])
                     for k, v in c.items()}
    return out


# ---------------------------------------------------------------- melody writer

def _gen_rhythm(rng, grid, density, max_dur):
    """4 bars (16 beats) of (beat, dur). grid = note unit (0.5 = 8ths, 0.25 = 16ths)."""
    slots = int(round(16.0 / grid))
    on = [False] * slots
    for k in range(slots):
        ib = (k * grid) % 4.0
        if ib == 0.0:
            on[k] = True
        elif ib == 2.0:
            on[k] = bool(rng.random() < 0.75 + 0.15 * density)
        elif ib == 1.0 or ib == 3.0:
            on[k] = bool(rng.random() < density + 0.12)
        else:
            on[k] = bool(rng.random() < density * 0.62)
    idx = [k for k in range(slots) if on[k]]
    cap = 16 if grid >= 1.0 else (20 if grid >= 0.5 else 22)
    while len(idx) > cap:
        weak = [k for k in idx if (k * grid) % 1.0 != 0.0] or idx[1:]
        on[int(rng.choice(weak))] = False
        idx = [k for k in range(slots) if on[k]]
    notes = []
    for i, k in enumerate(idx):
        beat = round(k * grid, 4)
        bar = int(beat // 4.0)
        end = idx[i + 1] * grid if i + 1 < len(idx) else 16.0
        end = min(end, (bar + 1) * 4.0)
        notes.append((beat, round(min(max(end - beat, grid), max_dur), 4)))
    return notes


def _gen_phrase(rng, bars, chords, prog, start_bar, tonic_pc, lo, hi, grid, density, max_dur):
    """A new lead phrase: rhythm from the seed, pitches from chord tones + scale."""
    rhythm = _gen_rhythm(rng, grid, density, max_dur)
    scale = {(tonic_pc + o) % 12 for o in MINOR}
    c0 = chords[prog[start_bar]]
    home = (lo + hi) // 2
    start_pool = [n for n in c0["arp"] if lo <= n <= hi]
    if not start_pool:
        start_pool = [int(np.clip(n, lo, hi)) for n in c0["arp"]]
    prev = int(min(start_pool, key=lambda n: abs(n - home)))
    direction = 1 if rng.random() < 0.5 else -1
    out = []
    total = len(rhythm)
    for i, (beat, dur) in enumerate(rhythm):
        ch = chords[prog[start_bar + int(beat // 4.0)]]
        tones = {n % 12 for n in ch["arp"]}
        strong = (beat % 4.0) in (0.0, 2.0) or dur >= 1.5 or i == total - 1
        if strong:
            pool = [n for n in range(lo, hi + 1) if n % 12 in tones]
            if not pool:
                pool = [n for n in range(lo, hi + 1) if n % 12 in scale]
        else:
            pool = [n for n in range(lo, hi + 1) if n % 12 in (scale | tones)]
        if i == 0:
            nn = min(pool, key=lambda n: abs(n - prev))
        else:
            if rng.random() < 0.30:
                direction = -direction
            prim = [n for n in pool if (n > prev if direction > 0 else n < prev)]
            other = [n for n in pool if (n < prev if direction > 0 else n > prev)]
            if not prim:
                prim, other = other, prim
                direction = -direction
            if not prim:
                nn = prev
            else:
                jump = 1 if rng.random() < 0.74 else 2
                if len(prim) >= jump:
                    nn = prim[jump - 1]
                else:
                    nn = prim[-1]
                    direction = -direction
        prev = int(nn)
        out.append((round(beat, 4), round(dur, 4), int(nn)))
    return out


# ---------------------------------------------------------------- riff variants

def _vary_pulse_bass(rng):
    base = [(0, 0), (1, 0), (2, 12), (4, 0), (5, 0), (6, 12), (8, 0), (9, 0), (10, 12),
            (12, 0), (13, 7), (14, 12)]
    pick = [0, 0, 7, 12, 12, 0, 12, 10]
    return [(s, 0 if s in (0, 4, 8, 12) else int(rng.choice(pick))) for s, _ in base]


def _vary_funk_bass(rng):
    base = [(0, 0, 1), (2, 0, 1), (3, 12, 1), (6, 0, 1), (7, 10, 1), (8, 0, 1),
            (10, 12, 1), (11, 7, 1), (14, 10, 1), (15, 12, 1)]
    pick = [12, 10, 0, 7, 12, 10, 0, 12]
    return [(s, 0 if s in (0, 6, 8) else int(rng.choice(pick)), dl) for s, _, dl in base]


def _vary_modem_bass(rng):
    base = [(0, 0, 6), (6, 12, 2), (8, 7, 3), (11, 10, 1), (12, 0, 3), (14, 12, 2)]
    pick = [12, 7, 10, 0, 12, 7]
    return [(s, 0 if s in (0, 8, 12) else int(rng.choice(pick)), dl) for s, _, dl in base]


def _vary_bit_bass(rng, base):
    """Screech-bass steps: keep (step, screech), vary the weak-step offsets."""
    pick = [0, 0, 7, 12, 12]
    return [(s, 0 if s in (0, 4, 8, 12) else int(rng.choice(pick)), sc) for s, _, sc in base]


def _spec(style):
    """Master chain spec of a style (module6 engines plus the eight-bit one)."""
    return _wtf.SPECS["wtf"] if style == "wtf" else m6.SPECS[style]


# ---------------------------------------------------------------- plan + render

def plan(date=None):
    """All choices for one date. Same date -> same song."""
    if date is None:
        date = _date.today()
    elif isinstance(date, str):
        date = _date.fromisoformat(date)
    if date >= BIT_FROM and date.weekday() == BIT_WEEKDAY:
        style = BIT_STYLE
    else:
        style = STYLES[date.toordinal() % len(STYLES)]
    st = STYLE[style]
    idx = STYLES.index(style) if style in STYLES else len(STYLES)
    rng = np.random.default_rng(int(date.strftime("%Y%m%d")) * 16 + idx)
    shifts = [s for s in range(-6, 7) if s != 0 and 31 <= st["root"] + s <= 48]
    shift = int(rng.choice(shifts))
    key_name = f"{PC[(st['pc'] + shift) % 12]} minor"
    lo, hi = st["bpm"]
    bpm = int(rng.integers(lo, hi + 1))
    mod = _wtf if style == BIT_STYLE else m6
    chords = _transpose(getattr(mod, st["chords"]), shift)
    prog = _prog(style)
    phrases = {}
    if style == BIT_STYLE:
        # Two 8-bar hooks: A = the rough drop hook (bars 4-11), B = the bright
        # uplift hook (bars 12-19). Each hook is two seeded 4-bar phrases.
        tonic = (st["pc"] + shift) % 12
        a1 = _gen_phrase(rng, 4, chords, prog, 4, tonic, 69, 83, 0.25, 0.56, 1.5)
        a2 = _gen_phrase(rng, 4, chords, prog, 8, tonic, 69, 83, 0.25, 0.56, 1.5)
        b1 = _gen_phrase(rng, 4, chords, prog, 12, tonic, 76, 90, 0.5, 0.52, 2.0)
        b2 = _gen_phrase(rng, 4, chords, prog, 16, tonic, 76, 90, 0.5, 0.52, 2.0)
        phrases["WTF_HOOK_A"] = a1 + [(round(b + 16.0, 4), d, n) for b, d, n in a2]
        phrases["WTF_HOOK_B"] = b1 + [(round(b + 16.0, 4), d, n) for b, d, n in b2]
        glob = {"WTF_ARP": ARP_BANK[int(rng.choice(len(ARP_BANK), p=ARP_P))]}
        for nm in ("SB_A", "SB_B", "SB_C"):
            glob[nm] = _vary_bit_bass(rng, getattr(_wtf, nm))
    else:
        for name, start_bar, nb, mlo, mhi, grid, dens, mdur in st["melodies"]:
            phrases[name] = _gen_phrase(rng, nb, chords, prog, start_bar,
                                        (st["pc"] + shift) % 12, mlo, mhi, grid, dens, mdur)
        glob = {"ARP16": ARP_BANK[int(rng.choice(len(ARP_BANK), p=ARP_P))]}
        if style == "pulse":
            glob["PULSE_BASS"] = _vary_pulse_bass(rng)
        elif style == "funk":
            glob["FUNK_BASS"] = _vary_funk_bass(rng)
        elif style == "modem":
            glob["MODEM_BASS"] = _vary_modem_bass(rng)
    spec = _spec(style)
    rms_db = round(spec.get("rms_db", -13.4) + float(rng.uniform(-0.25, 0.25)), 2)
    ymd = date.strftime("%Y%m%d")
    iso = date.isoformat()
    return dict(
        date=date, iso=iso, style=style, name=st["name"], desc=st["desc"],
        badge=st["badge"], label=st["label"], key_name=key_name, shift=shift, bpm=bpm,
        chords=chords, phrases=phrases, globals=glob, rms_db=rms_db,
        title=f"{st['name']} {iso}",
        stem=f"CTRL-V_DAILY_{st['name'].replace(' ', '_')}_{ymd}",
        slug=f"daily-{style}-{ymd}",
    )


def build_daily(cfg, out_dir="songs", verbose=True):
    """Render one day's song into WAV + MIDI. Returns a small result dict."""
    style = cfg["style"]
    spec = _spec(style)
    bpm = cfg["bpm"]
    mod = _wtf if style == BIT_STYLE else m6
    spec_fn = _wtf.build_wtf if style == BIT_STYLE else spec["fn"]
    saved = {}

    def put(name, val):
        saved[name] = getattr(mod, name)
        setattr(mod, name, val)

    RealMix = m6.Mix

    class TempoMix(RealMix):
        def __init__(self, bars, _bpm):
            super().__init__(bars, bpm)

    put("Mix", TempoMix)
    if style == BIT_STYLE:
        put("BPM", bpm)
    put(STYLE[style]["chords"], cfg["chords"])
    for name, phrase in cfg["phrases"].items():
        put(name, phrase)
    for name, val in cfg["globals"].items():
        put(name, val)
    try:
        m = spec_fn(spec)
    finally:
        for k in reversed(list(saved)):
            setattr(mod, k, saved[k])
    # Leave 0.5 dB extra true-peak room: the MP3 encode (320k) can add up to
    # about +0.5 dB of intersample peak, and the daily check runs on the MP3.
    tp_db = spec.get("tp_db", -0.85) - 0.5
    mix, stems, stats = m6.finish(m, spec["gains"], spec["duck"], spec["send"],
                                  rms_db=cfg["rms_db"], ceiling_db=spec.get("ceiling_db", -1.5),
                                  tp_db=tp_db, fade_out_s=spec["fade_out_s"],
                                  ir_kw=spec.get("ir_kw"), verbose=verbose, label=cfg["title"])
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    wav = out_dir / f"{cfg['stem']}.wav"
    sf.write(str(wav), mix.astype(np.float32), SR, subtype="PCM_24")
    mid = out_dir / f"{cfg['stem']}.mid"
    write_midi(mid, m.ev, bpm=m.bpm)
    return dict(wav=wav, mid=mid, stats=stats, bpm=int(m.bpm), bars=m.bars, notes=len(m.ev),
                duration_s=len(mix) / SR)
