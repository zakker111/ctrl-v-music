"""CTRL-V vocal generator: a female robot voice that speaks the text in rhythm.

Chain per phrase:
  1. Piper TTS (local neural TTS, offline):
       - English lines: en_US-hfc_female-medium (female voice)
       - Finnish lines: fi_FI-harri-medium, pitched up and formant-shifted
  2. Rubberband (FFmpeg): tempo fit to the beat-grid slot, pitch/formant shift
  3. Robot-sex chain: ring modulation in F (87.31 Hz), light bitcrush,
       pedalboard EQ + warmth + presence + distortion + compressor + chorus
  4. Placement on the exact bar/beat grid, with ping-pong delay and reverb in song.py
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf
from pedalboard import (Chorus, Compressor, Distortion, HighpassFilter,
                        LowpassFilter, PeakFilter, Pedalboard)

from . import dsp
from .dsp import SR

ROOT = Path(__file__).resolve().parent.parent
VOICES = ROOT / "voices"
CACHE = ROOT / "vocal" / "cache"
FFMPEG = ROOT / "bin" / "ffmpeg"
PIPER = ROOT / ".venv" / "bin" / "piper"

MODELS = {
    "en": VOICES / "en_US-hfc_female-medium" / "en_US-hfc_female-medium.onnx",
    "fi": VOICES / "fi_FI-harri-medium" / "fi_FI-harri-medium.onnx",
}

# Voice treatment: pitch factor and formant handling for rubberband
VOICE_FX = {
    "en": {"pitch": 0.95, "formant": "preserved"},   # same woman, a little lower
    "fi": {"pitch": 1.62, "formant": "shifted"},     # male model -> female-range robot
}

# Phrases: id -> (voice, text)
PHRASES = {
    "E1": ("en", "Based on the provided messages,"),
    "E2": ("en", "it seems that the Master is reflecting"),
    "E3": ("en", "on a recent event or feeling"),
    "E4": ("en", "that has brought back a sense of unease"),
    "E5": ("en", "or a reminder of past experiences."),
    "E6": ("en", "The Master mentions:"),
    "E7": ("en", "Something has happened again."),
    "E8": ("en", "suggesting a contrast between the current state of happiness"),
    "E9": ("en", "and a past event that was not as pleasant."),
    "E10": ("en", "Everything is now a happy wind."),
    "F1": ("fi", "Jotain on tapahtunut taas."),
    "F2": ("fi", "Kaikkea taas onnellisena tuulena."),
}

# Placement: (start_bar, start_beat, slot_beats, phrase_id, gain)
# bar and beat are 0-based; the phrase is time-fitted to the slot so the
# voice lands on the 8th/16th grid with the drums.
ARRANGEMENT = [
    # groove1 (bars 8-15): the setup sentence, one line per bar
    (8, 0.0, 4, "E1", 0.95),
    (9, 0.0, 4, "E2", 0.95),
    (10, 0.0, 4, "E3", 0.95),
    (11, 0.0, 4, "E4", 0.95),
    (12, 0.0, 5, "E5", 0.95),
    (14, 0.0, 3, "E6", 0.98),
    # break1 (bars 16-23): the Finnish hook and its translation
    (16, 0.0, 5, "F1", 1.00),
    (17, 1.0, 4, "E7", 0.92),
    (18, 2.0, 6, "F2", 1.00),
    (20, 2.0, 4, "E10", 0.92),
    # drop1 (bars 24-39): hook calls
    (32, 0.0, 4, "F1", 1.00),
    (34, 0.0, 4, "E7", 1.00),
    # groove2 (bars 40-47): the conclusion
    (40, 0.0, 8, "E8", 0.95),
    (42, 0.0, 5, "E9", 0.95),
    (44, 0.0, 4, "F1", 0.90),
    (45, 0.0, 4, "E7", 0.90),
    # break2 (bars 48-55): hook and translations into the second drop
    (48, 0.0, 6, "F2", 1.00),
    (50, 0.0, 4, "E10", 0.92),
    (52, 0.0, 4, "E7", 0.96),
    (54, 0.0, 4, "F1", 1.00),
    # drop2 (bars 56-71): hook calls
    (56, 0.0, 4, "E7", 1.00),
    (58, 0.0, 4, "F1", 0.96),
    (64, 0.0, 4, "E7", 1.00),
    (66, 0.0, 4, "F1", 0.96),
    # outro (bars 72-79): closing lines
    (72, 0.0, 4, "E7", 0.90),
    (74, 0.0, 4, "F1", 0.85),
    (76, 0.0, 4, "E10", 0.75),
]

GAP_S = 0.06          # silence kept at the end of every slot
RING_FREQ = 87.31     # F2, the key of the track

_BOARD = Pedalboard([
    HighpassFilter(cutoff_frequency_hz=150.0),               # clean lows
    PeakFilter(cutoff_frequency_hz=280.0, gain_db=2.5, q=0.9),    # warm body
    PeakFilter(cutoff_frequency_hz=3200.0, gain_db=1.8, q=1.0),   # presence
    LowpassFilter(cutoff_frequency_hz=8200.0),               # tame TTS hiss
    Distortion(drive_db=5.0),                                # grit
    Compressor(threshold_db=-20.0, ratio=3.0, attack_ms=6.0, release_ms=90.0),
    Chorus(rate_hz=0.9, depth=0.18, centre_delay_ms=7.0, feedback=0.08, mix=0.30),
])


# Natural (human-like) voice chain for the remix tracks: no ring modulation,
# no bitcrush, almost no distortion. The voice stays close to a real singer.
_HUMAN_BOARD = Pedalboard([
    HighpassFilter(cutoff_frequency_hz=110.0),
    PeakFilter(cutoff_frequency_hz=250.0, gain_db=1.5, q=0.9),     # warm body
    PeakFilter(cutoff_frequency_hz=3400.0, gain_db=1.5, q=1.0),   # presence
    LowpassFilter(cutoff_frequency_hz=11500.0),
    Distortion(drive_db=0.8),                                     # a little grit
    Compressor(threshold_db=-18.0, ratio=2.6, attack_ms=6.0, release_ms=110.0),
])


def _apply_board_human(y):
    out = _HUMAN_BOARD(y.astype(np.float32), SR)
    out = np.asarray(out, dtype=np.float64)
    if out.ndim == 2:
        out = out[:, 0] if out.shape[1] == 1 else out.mean(axis=1)
    return out


def _trim(x, sr, thresh_db=-45.0, pad=0.015):
    """Remove leading and trailing silence (keeps a small pad)."""
    k = int(sr * 0.005)
    sm = np.convolve(np.abs(x), np.ones(k) / k, mode="same")
    idx = np.where(sm > 10.0 ** (thresh_db / 20.0))[0]
    if len(idx) == 0:
        return x
    a = max(0, idx[0] - int(pad * sr))
    b = min(len(x), idx[-1] + int(pad * sr))
    return x[a:b]


def synthesize_raw(pid, text, voice, cache_dir=CACHE):
    """Run Piper TTS once per phrase; the WAV is cached in vocal/cache/."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    raw = cache_dir / f"{pid}_tts.wav"
    if not raw.exists():
        model = MODELS[voice]
        if not model.exists():
            raise FileNotFoundError(f"TTS model missing: {model}")
        p = subprocess.run([str(PIPER), "-m", str(model), "-f", str(raw)],
                           input=text, text=True, capture_output=True)
        if p.returncode != 0:
            raise RuntimeError(f"piper failed for {pid}: {p.stderr[-400:]}")
    return raw


def _fit(raw_wav, out_wav, tempo, pitch, formant):
    """Rubberband time-stretch + pitch/formant shift (FFmpeg), output 44.1k mono."""
    af = (f"rubberband=tempo={tempo:.5f}:pitch={pitch:.5f}:formant={formant}"
          f",aresample={SR}")
    cmd = [str(FFMPEG), "-y", "-hide_banner", "-loglevel", "error",
           "-i", str(raw_wav), "-af", af, "-ac", "1", "-ar", str(SR), str(out_wav)]
    subprocess.run(cmd, check=True)
    x, sr = sf.read(str(out_wav))
    if sr != SR:
        raise RuntimeError(f"unexpected sample rate {sr}")
    return x.astype(np.float64)


def robotize(x, sr=SR, ring_freq=None):
    """Robot-sex colour: ring modulation (F by default) plus a light digital bitcrush."""
    n = len(x)
    t = np.arange(n) / sr
    x = dsp.normalize(x, 1.0)
    rf = RING_FREQ if ring_freq is None else float(ring_freq)
    ring = x * np.sin(2.0 * np.pi * rf * t)
    y = 0.66 * x + 0.34 * ring
    # 10-bit quantisation with 3-sample hold (about 14.7 kHz)
    q = np.round(y * 512.0) / 512.0
    hold = np.repeat(q[::3], 3)[:n]
    if len(hold) < n:
        hold = np.concatenate([hold, np.zeros(n - len(hold))])
    return 0.86 * y + 0.14 * hold


def _apply_board(y):
    out = _BOARD(y.astype(np.float32), SR)
    out = np.asarray(out, dtype=np.float64)
    if out.ndim == 2:
        out = out[:, 0] if out.shape[1] == 1 else out.mean(axis=1)
    return out


def render_text(voice, text, target_s, pid, cache_dir=CACHE, pitch=None, formant=None,
                ring_freq=None, human=False):
    """TTS -> time-fit to target_s -> voice chain. Returns (mono 44.1k audio, info).

    pitch / formant / ring_freq override VOICE_FX and RING_FREQ for one phrase.
    human=True uses the natural voice chain (no ring mod, no bitcrush) instead
    of the robot chain.
    """
    raw = synthesize_raw(pid, text, voice, cache_dir)
    x0, sr0 = sf.read(str(raw))
    x0 = _trim(np.asarray(x0, dtype=np.float64), sr0)
    dur = len(x0) / sr0
    trim_wav = cache_dir / f"{pid}_trim.wav"
    sf.write(str(trim_wav), x0.astype(np.float32), sr0)
    tempo = float(np.clip(dur / max(target_s, 0.2), 0.72, 1.45))
    fx = dict(VOICE_FX[voice])
    if pitch is not None:
        fx["pitch"] = pitch
    if formant is not None:
        fx["formant"] = formant
    fit_wav = cache_dir / f"{pid}_fit.wav"
    x = _fit(trim_wav, fit_wav, tempo, fx["pitch"], fx["formant"])
    if human:
        y = _apply_board_human(dsp.normalize(x, 1.0))
    else:
        y = robotize(x, ring_freq=ring_freq)
        y = _apply_board(y)
    y = dsp.fade_edges(dsp.normalize(y, 0.9), 6.0)
    return y, {"tempo": tempo, "orig_s": dur, "target_s": target_s}


def render_phrase(pid, target_s, cache_dir=CACHE):
    """Return (processed mono 44.1k audio, info dict) for one phrase fitted to target_s."""
    voice, text = PHRASES[pid]
    return render_text(voice, text, target_s, pid, cache_dir)


def build_vocal_bus(n, spb, cache_dir=CACHE, verbose=True):
    """Render every placed phrase and mix them into one stereo vocal bus."""
    bus = np.zeros((n, 2), dtype=np.float64)
    events = []
    for bar, beat, slot, pid, gain in ARRANGEMENT:
        t = (bar * 4.0 + beat) * spb
        target = slot * spb - GAP_S
        y, info = render_phrase(pid, target, cache_dir)
        i = int(round(t * SR))
        j = min(n, i + len(y))
        if j > i:
            bus[i:j] += dsp.to_stereo(y) * gain
        events.append({"bar": bar, "beat": beat, "t": t, "slot": slot,
                       "phrase": pid, "text": PHRASES[pid][1], "gain": gain, **info})
        if verbose:
            print(f"  vocal {pid:3s} bar {bar:2d} beat {beat:3.1f} "
                  f"slot {slot} beats: {info['orig_s']:.2f}s -> {info['target_s']:.2f}s "
                  f"(tempo x{info['tempo']:.2f})")
    return bus, events


def lyrics_text(events, spb):
    """Plain-text lyric sheet with bar/time codes."""
    lines = ["CTRL-V - PASTE THE FUTURE / vocal lines (128 BPM, 4/4)", ""]
    for e in sorted(events, key=lambda x: x["t"]):
        bar = e["bar"]
        mm = int(e["t"] // 60)
        ss = e["t"] - mm * 60
        lines.append(f"[bar {bar:02d} | {mm:02d}:{ss:05.2f}] {e['text']}")
    return "\n".join(lines) + "\n"
