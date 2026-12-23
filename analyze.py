#!/usr/bin/env python3
"""Analyze rendered CTRL-V audio: levels, loudness, clipping, stereo."""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent
FFMPEG = ROOT / "bin" / "ffmpeg"


def ffmpeg_bin():
    """The local static ffmpeg if it is there, else the ffmpeg on PATH."""
    if FFMPEG.exists():
        return str(FFMPEG)
    return shutil.which("ffmpeg")


def _db(v):
    return 20.0 * np.log10(max(float(v), 1e-12))


def measure_loudness(path):
    """Integrated loudness and true peak with ffmpeg's ebur128 filter."""
    ff = ffmpeg_bin()
    if ff is None:
        return None
    cmd = [ff, "-hide_banner", "-nostats", "-i", str(path),
           "-af", "ebur128=peak=true", "-f", "null", "-"]
    p = subprocess.run(cmd, capture_output=True, text=True)
    text = p.stderr
    i = re.findall(r"I:\s+(-?[\d.]+)\s+LUFS", text)
    lra = re.findall(r"LRA:\s+(-?[\d.]+)\s+LU", text)
    peak = re.findall(r"Peak:\s+(-?[\d.]+)\s+dBFS", text)
    return {
        "integrated_lufs": float(i[-1]) if i else None,
        "lra_lu": float(lra[-1]) if lra else None,
        "true_peak_dbfs": float(peak[-1]) if peak else None,
    }


def analyze_wav(path):
    data, sr = sf.read(str(path), always_2d=True)
    mono = data.mean(axis=1)
    peak = float(np.max(np.abs(data)))
    rms = float(np.sqrt(np.mean(data ** 2)))
    clipped = int(np.sum(np.abs(data) >= 0.999))
    dc = float(np.max(np.abs(mono.mean())))
    corr = float(np.corrcoef(data[:, 0], data[:, 1])[0, 1]) if data.shape[1] == 2 else 1.0
    quiet = float(np.mean(np.abs(mono) < 1e-3))
    win = sr * 5
    frames = len(mono) // win
    if frames:
        env = np.array([np.sqrt(np.mean(mono[k * win:(k + 1) * win] ** 2)) for k in range(frames)])
        env_db = 20.0 * np.log10(np.maximum(env, 1e-12))
        min5, max5 = float(env_db.min()), float(env_db.max())
    else:
        min5 = max5 = _db(rms)
    return {
        "file": str(path), "sr": sr, "channels": int(data.shape[1]),
        "duration_s": len(mono) / sr,
        "peak_dbfs": _db(peak), "rms_dbfs": _db(rms),
        "crest_db": _db(peak) - _db(rms),
        "clipped_samples": clipped, "dc_offset": dc,
        "stereo_correlation": corr,
        "silence_ratio": quiet,
        "rms_5s_min_dbfs": min5, "rms_5s_max_dbfs": max5,
    }


def report(path):
    path = Path(path)
    info = analyze_wav(path)
    loud = measure_loudness(path)
    print(f"\n== {path.name} ==")
    print(f"  format        : {info['sr']} Hz, {info['channels']} ch, {info['duration_s']:.2f} s")
    print(f"  peak / RMS    : {info['peak_dbfs']:.2f} dBFS / {info['rms_dbfs']:.2f} dBFS "
          f"(crest {info['crest_db']:.1f} dB)")
    print(f"  clipped       : {info['clipped_samples']} samples at/above 0.999")
    print(f"  DC offset     : {info['dc_offset']:.6f}")
    print(f"  stereo corr   : {info['stereo_correlation']:.3f}")
    print(f"  near-silence  : {info['silence_ratio'] * 100:.1f} % of samples")
    print(f"  5 s RMS range : {info['rms_5s_min_dbfs']:.1f} .. {info['rms_5s_max_dbfs']:.1f} dBFS")
    if loud:
        print(f"  loudness      : {loud['integrated_lufs']} LUFS, LRA {loud['lra_lu']} LU, "
              f"true peak {loud['true_peak_dbfs']} dBFS")
    info["loudness"] = loud
    return info


if __name__ == "__main__":
    targets = sys.argv[1:] or [str(p) for p in sorted((ROOT / "songs").glob("*.wav"))]
    if not targets:
        print("No audio files found. Render the song first: bin/ctrlv-render")
        sys.exit(1)
    for t in targets:
        report(t)
