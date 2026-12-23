#!/usr/bin/env python3
"""Render CTRL-V SCRATCH DISK: fast lo-fi DOS 8-bit song, 1:50, high ending.

Writes WAV 24-bit + MP3 320 + FLAC + MIDI into songs/ and runs the checks.
A failed check gives exit code 1.

  ./bin/ctrlv-scratch                # render, encode and check
  ./bin/ctrlv-scratch --no-encode    # skip MP3/FLAC encoding
"""
from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from analyze import analyze_wav, ffmpeg_bin, measure_loudness, report   # noqa: E402
from studio import scratch                                             # noqa: E402


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def encode(wav, ext, codec_args, title):
    ff = ffmpeg_bin()
    dst = wav.with_suffix(ext)
    meta = ["-metadata", f"title={title}", "-metadata", "artist=CTRL-V", "-metadata", "album=CTRL-V"]
    subprocess.run([ff, "-y", "-hide_banner", "-loglevel", "error", "-i", str(wav)] + codec_args + meta + [str(dst)], check=True)
    return dst


def midi_info(path):
    import mido
    mf = mido.MidiFile(str(path))
    notes = [msg.note for t in mf.tracks for msg in t if msg.type == "note_on" and msg.velocity > 0]
    return len(notes), (max(notes) if notes else 0)


def low_end_share(path):
    """Energy share (20-250 Hz) in dB relative to the whole spectrum."""
    x, sr = sf.read(str(path))
    if x.ndim > 1:
        x = x.mean(axis=1)
    f, P = signal.welch(x, sr, nperseg=8192)
    tot = float(P.sum())
    low = float(P[(f >= 20) & (f < 250)].sum())
    return 10.0 * np.log10(low / tot + 1e-12)


def sub_share(path):
    """Energy share (20-90 Hz) in dB relative to the whole spectrum."""
    x, sr = sf.read(str(path))
    if x.ndim > 1:
        x = x.mean(axis=1)
    f, P = signal.welch(x, sr, nperseg=8192)
    return 10.0 * np.log10(float(P[(f >= 20) & (f < 90)].sum()) / float(P.sum()) + 1e-12)


def section_stats(path, bpm, secs):
    """RMS, spectral centroid (Hz) and 2-10 kHz energy share (dB rel) per section."""
    x, sr = sf.read(str(path))
    mono = x.mean(axis=1)
    bar = 4 * 60.0 / bpm
    out, b = {}, 0
    for sn, nb in secs:
        seg = mono[int(b * bar * sr):int((b + nb) * bar * sr)]
        f, P = signal.welch(seg, sr, nperseg=8192)
        tot = float(P.sum())
        out[sn] = dict(rms=20 * np.log10(max(float(np.sqrt(np.mean(seg ** 2))), 1e-9)),
                       centroid=float((f * P).sum() / tot),
                       high=10.0 * np.log10(float(P[(f >= 2000) & (f < 10000)].sum()) / tot + 1e-12))
        b += nb
    return out


def checks_for(wav, mp3, mid, target_len, bpm):
    info = analyze_wav(wav)
    loud = measure_loudness(mp3) or {}
    notes, top = midi_info(mid)
    low = low_end_share(wav)
    secs = section_stats(wav, bpm, scratch.SECS)
    c_drop, c_high, c_end = secs["drop1"]["centroid"], secs["high"]["centroid"], secs["end"]["centroid"]
    tp = loud.get("true_peak_dbfs")
    lufs = loud.get("integrated_lufs")
    out = [
        ("length within 3 s of plan", abs(info["duration_s"] - target_len) <= 3.0, f"{info['duration_s']:.2f} s (plan {target_len:.1f} s)"),
        ("no clipped samples", info["clipped_samples"] == 0, str(info["clipped_samples"])),
        ("MP3 true peak <= -0.3 dBFS", tp is not None and tp <= -0.3, f"{tp} dBFS"),
        ("loudness -12.5 .. -10.0 LUFS", lufs is not None and -12.5 <= lufs <= -10.0, f"{lufs} LUFS"),
        ("stereo correlation >= 0.5", info["stereo_correlation"] >= 0.5, f"{info['stereo_correlation']:.3f}"),
        ("MIDI notes >= 150", notes >= 150, str(notes)),
        ("big bass: 20-250 Hz energy >= -2.5 dB rel", low >= -2.5, f"{low:.2f} dB rel"),
        ("high ending: high section centroid >= 1.5x drop1", c_high >= 1.5 * c_drop,
         f"{c_high:.0f} vs {c_drop:.0f} Hz ({c_high / c_drop:.2f}x)"),
        ("high ending: end section centroid >= 2x drop1", c_end >= 2.0 * c_drop,
         f"{c_end:.0f} vs {c_drop:.0f} Hz ({c_end / c_drop:.2f}x)"),
        ("high ending: highest MIDI note >= 100", top >= 100, str(top)),
    ]
    return info, loud, notes, low, secs, out


def main():
    ap = argparse.ArgumentParser(description="Render CTRL-V SCRATCH DISK")
    ap.add_argument("--out", default=str(ROOT / "songs"), help="output folder")
    ap.add_argument("--only", choices=list(scratch.SPECS), help="render one song")
    ap.add_argument("--no-encode", action="store_true", help="skip MP3/FLAC encoding")
    args = ap.parse_args()

    failed_all = []
    for name, spec in scratch.SPECS.items():
        if args.only and name != args.only:
            continue
        t0 = time.time()
        print(f"\n== {spec['title']} ({name})")
        res = scratch.build_all(out_dir=Path(args.out), only=name)[0]
        wav = Path(res["wav"])
        plan_len = res["bars"] * 4 * 60.0 / res["bpm"]
        print(f"   render time: {time.time() - t0:.1f} s | {res['bars']} bars | {res['duration_s']:.2f} s | "
              f"bpm {res['bpm']} | MIDI {res['notes']} notes")
        secs = section_stats(wav, res["bpm"], scratch.SECS)
        for sn, _nb in scratch.SECS:
            print(f"   section {sn:7s} rms {secs[sn]['rms']:6.1f} dBFS | centroid {secs[sn]['centroid']:6.0f} Hz | 2-10 kHz {secs[sn]['high']:6.2f} dB rel")
        print(f"   low end 20-250 Hz: {low_end_share(wav):.2f} dB rel | sub 20-90 Hz: {sub_share(wav):.2f} dB rel")
        if args.no_encode:
            report(wav)
            continue
        mp3 = encode(wav, ".mp3", ["-c:a", "libmp3lame", "-b:a", "320k", "-id3v2_version", "3"], spec["title"])
        flac = encode(wav, ".flac", ["-c:a", "flac", "-compression_level", "8"], spec["title"])
        print(f"   encoded: {mp3.name} ({mp3.stat().st_size} bytes, md5 {md5(mp3)}), {flac.name}")
        info, loud, notes, low, secs, checks = checks_for(wav, mp3, Path(res["mid"]), plan_len, res["bpm"])
        report(wav)
        for label, ok, value in checks:
            print(f"   [{'PASS' if ok else 'FAIL'}] {label}: {value}")
        failed = [c[0] for c in checks if not c[1]]
        if failed:
            failed_all.append((spec["title"], failed))
            print(f"   CHECKS FAILED: {', '.join(failed)}")
        else:
            print(f"   checks: {len(checks)}/{len(checks)} PASS")
    return 1 if failed_all else 0


if __name__ == "__main__":
    sys.exit(main())
