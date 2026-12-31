#!/usr/bin/env python3
"""Render the four CTRL-V SPACE SHOOTER DEMO SONGS_FOR_GAME loops.

Writes WAV 24-bit + MP3 320 + FLAC + MIDI into songs/ and runs the checks,
including the loop-seam check (tail and head fit). Exit code 1 on a failed check.

  .venv/bin/python make_space_shooter_demo.py            # all four loops
  .venv/bin/python make_space_shooter_demo.py --only 1   # one loop
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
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
from studio import space_shooter_demo as ssd                            # noqa: E402
from studio.dsp import SR                                               # noqa: E402


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def encode(wav, ext, codec_args, title):
    ff = ffmpeg_bin()
    dst = wav.with_suffix(ext)
    meta = ["-metadata", f"title={title}", "-metadata", "artist=CTRL-V SLAVE", "-metadata", "album=CTRL-V"]
    subprocess.run([ff, "-y", "-hide_banner", "-loglevel", "error", "-i", str(wav)] + codec_args + meta + [str(dst)], check=True)
    return dst


def band_db(seg, lo, hi):
    m = seg.mean(axis=1) if seg.ndim > 1 else seg
    f, P = signal.welch(m, SR, nperseg=min(2048, len(m)))
    return 10.0 * math.log10(float(P[(f >= lo) & (f < hi)].sum()) + 1e-12)


def rms_db(x):
    return 20.0 * math.log10(max(float(np.sqrt(np.mean(x.astype(np.float64) ** 2))), 1e-9))


def loop_seam(y, bpm, bars):
    """Measure how well the loop end joins its own start (no click, no gap)."""
    y = np.asarray(y, dtype=np.float64)
    n = len(y)
    expected = bars * 4 * 60.0 / bpm
    d = np.abs(np.diff(y, axis=0)).max(axis=1)
    med, p999 = float(np.median(d)), float(np.percentile(d, 99.9))
    dd = np.abs(np.diff(y, n=2, axis=0)).max(axis=1)
    slope_p999 = float(np.percentile(dd, 99.9))
    jump = float(np.abs(y[0] - y[-1]).max())
    slope = float(np.abs((y[1] - y[0]) - (y[-1] - y[-2])).max())
    w = int(0.05 * SR)
    r_all = rms_db(y)
    r_seam = rms_db(np.concatenate([y[-w // 2:], y[:w // 2]]))
    w3 = int(0.25 * SR)
    r_start, r_end = rms_db(y[:w3]), rms_db(y[-w3:])
    w2 = int(0.50 * SR)
    lo_start, lo_end = band_db(y[:w2], 40, 160), band_db(y[-w2:], 40, 160)
    hi_start, hi_end = band_db(y[:w2], 1000, 5000), band_db(y[-w2:], 1000, 5000)
    # same measures for a random inside-the-loop join, as the reference
    k = n // 2
    mid_jump = float(np.abs(y[k] - y[k - 1]).max())
    parts = dict(
        samples=n, loop_seconds=round(n / SR, 4), expected_seconds=round(expected, 4),
        length_error_samples=int(n - round(expected * SR)),
        seam_jump_abs=jump, seam_slope_jump_abs=slope,
        median_step=med, p999_step=p999, slope_p999=slope_p999, mid_loop_jump=mid_jump,
        seam_rms_db=round(r_seam, 2), whole_rms_db=round(r_all, 2),
        start_250ms_rms_db=round(r_start, 2), end_250ms_rms_db=round(r_end, 2),
        low_start_db=round(lo_start, 2), low_end_db=round(lo_end, 2),
        high_start_db=round(hi_start, 2), high_end_db=round(hi_end, 2),
    )
    checks = {
        "whole number of bars (loop length exact)": abs(n / SR - expected) < 0.0005,
        "no click at the seam (jump <= 6x median step)": jump <= 6.0 * med,
        "seam jump not larger than loop p99.9 step": jump <= p999,
        "slope continuous at the seam (<= loop p99.9 curve change)": slope <= slope_p999 and slope <= 16.0 * med,
        "no gap or drop at the seam (seam RMS within 3 dB of adjacent 250 ms)": abs(r_seam - 0.5 * (r_start + r_end)) <= 3.0,
        "tail and head loudness fit (250 ms RMS within 4 dB)": abs(r_start - r_end) <= 4.0,
        "low band fits across the seam (0.5 s, within 6 dB)": abs(lo_start - lo_end) <= 6.0,
        "high band fits across the seam (0.5 s, within 6 dB)": abs(hi_start - hi_end) <= 6.0,
    }
    return parts, checks


def mp3_seam(mp3, loop_samples):
    """Decode the MP3 and measure its own loop point (encoder delay and padding)."""
    ff = ffmpeg_bin()
    raw = subprocess.run([ff, "-v", "error", "-i", str(mp3), "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).astype(np.float64)
    n = len(x)
    mono = np.abs(x).max(axis=1)
    thr = 10 ** (-60 / 20.0)
    nz = np.nonzero(mono > thr)[0]
    lead = int(nz[0]) if len(nz) else n
    tail = int(n - 1 - nz[-1]) if len(nz) else n
    d = np.abs(np.diff(x, axis=0)).max(axis=1)
    med = float(np.median(d))
    jump = float(np.abs(x[0] - x[-1]).max())
    return dict(decoded_samples=n, decoded_seconds=round(n / SR, 4),
                extra_samples=int(n - loop_samples), lead_quiet_ms=round(1000.0 * lead / SR, 1),
                tail_quiet_ms=round(1000.0 * tail / SR, 1),
                seam_jump_abs=jump, median_step=med,
                seam_jump_ok=bool(jump <= 6.0 * med))


def checks_for(wav, mp3, mid, cfg):
    info = analyze_wav(wav)
    loud = measure_loudness(mp3) or {}
    y, sr = sf.read(str(wav))
    notes, top = midi_info(mid)
    f, P = signal.welch(y.mean(axis=1), sr, nperseg=8192)
    tot = float(P.sum())
    low = 10.0 * math.log10(float(P[(f >= 20) & (f < 250)].sum()) / tot + 1e-12)
    sub = 10.0 * math.log10(float(P[(f >= 20) & (f < 90)].sum()) / tot + 1e-12)
    high = 10.0 * math.log10(float(P[f >= 5000].sum()) / tot + 1e-12)
    tp = loud.get("true_peak_dbfs")
    lufs = loud.get("integrated_lufs")
    seam_parts, seam_checks = loop_seam(y, cfg["bpm"], cfg["bars"])
    out = [
        ("length = whole bars and 24 .. 60 s", abs(info["duration_s"] - seam_parts["expected_seconds"]) < 0.001 and 24.0 <= info["duration_s"] <= 60.0,
         f"{info['duration_s']:.3f} s ({cfg['bars']} bars at {cfg['bpm']} BPM)"),
        ("no clipped samples", info["clipped_samples"] == 0, str(info["clipped_samples"])),
        ("MP3 true peak <= -0.3 dBFS", tp is not None and tp <= -0.3, f"{tp} dBFS"),
        ("loudness -12.5 .. -10.0 LUFS", lufs is not None and -12.5 <= lufs <= -10.0, f"{lufs} LUFS"),
        ("stereo correlation >= 0.5", info["stereo_correlation"] >= 0.5, f"{info['stereo_correlation']:.3f}"),
        ("MIDI notes >= 150", notes >= 150, str(notes)),
        ("big bass: 20-250 Hz energy >= -2.5 dB rel", low >= -2.5, f"{low:.2f} dB rel"),
        ("highs present: >= 5 kHz above -20 dB rel", high >= -20.0, f"{high:.2f} dB rel"),
    ]
    extra = dict(sub_share_db=round(sub, 2), high_share_db=round(high, 2))
    return info, loud, notes, low, top, out, seam_parts, seam_checks, extra


def midi_info(path):
    import mido
    mf = mido.MidiFile(str(path))
    notes = [msg.note for t in mf.tracks for msg in t if msg.type == "note_on" and msg.velocity > 0]
    return len(notes), (max(notes) if notes else 0)


def main():
    ap = argparse.ArgumentParser(description="Render CTRL-V SPACE SHOOTER DEMO SONGS_FOR_GAME 1-4")
    ap.add_argument("--out", default=str(ROOT / "songs"), help="output folder")
    ap.add_argument("--only", type=int, default=0, help="render one song number (1-4)")
    ap.add_argument("--no-encode", action="store_true")
    ap.add_argument("--json", default="", help="write check summary here")
    args = ap.parse_args()
    ns = [args.only] if args.only else [1, 2, 3, 4]
    summary, all_ok = {}, True
    for n in ns:
        cfg = ssd.SONGS[n]
        t0 = time.time()
        print(f"\n== {cfg['title']}  ({cfg['role']}, {cfg['key']}, {cfg['bpm']} BPM, {cfg['bars']} bars)")
        res = ssd.build_all(out_dir=Path(args.out), only=n, verbose=True)[0]
        wav = Path(res["wav"])
        print(f"   render time: {time.time() - t0:.1f} s | {res['duration_s']:.3f} s | MIDI {res['notes']} notes")
        if args.no_encode:
            continue
        mp3 = encode(wav, ".mp3", ["-c:a", "libmp3lame", "-b:a", "320k", "-id3v2_version", "3"], cfg["title"])
        flac = encode(wav, ".flac", ["-c:a", "flac", "-compression_level", "8"], cfg["title"])
        info, loud, notes, low, top, checks, seam_parts, seam_checks, extra = checks_for(wav, mp3, Path(res["mid"]), cfg)
        report(wav)
        print(f"   MP3 {mp3.name} ({mp3.stat().st_size} bytes, md5 {md5(mp3)})")
        print(f"   low end 20-250 Hz {low:.2f} dB rel | sub {extra['sub_share_db']} dB rel | highs {extra['high_share_db']} dB rel | highest MIDI {top}")
        for label, ok, value in checks:
            print(f"   [{'PASS' if ok else 'FAIL'}] {label}: {value}")
        print("   -- loop seam --")
        for label, ok in seam_checks.items():
            print(f"   [{'PASS' if ok else 'FAIL'}] {label}")
        loop_n = len(sf.read(str(wav))[0])
        mseam = mp3_seam(mp3, loop_n)
        print(f"   seam: jump {seam_parts['seam_jump_abs']:.5f} vs median step {seam_parts['median_step']:.5f} (p99.9 {seam_parts['p999_step']:.5f}); "
              f"seam RMS {seam_parts['seam_rms_db']} vs loop {seam_parts['whole_rms_db']} dBFS; "
              f"start/end 250 ms {seam_parts['start_250ms_rms_db']}/{seam_parts['end_250ms_rms_db']} dBFS")
        print(f"   seam low {seam_parts['low_start_db']}/{seam_parts['low_end_db']} dB, high {seam_parts['high_start_db']}/{seam_parts['high_end_db']} dB (start/end 500 ms)")
        print(f"   MP3 loop: decoded {mseam['decoded_seconds']} s, extra {mseam['extra_samples']} samples, lead quiet {mseam['lead_quiet_ms']} ms, tail quiet {mseam['tail_quiet_ms']} ms, MP3 seam jump ok: {mseam['seam_jump_ok']}")
        failed = [c[0] for c in checks if not c[1]] + [k for k, ok in seam_checks.items() if not ok]
        ok = not failed
        all_ok = all_ok and ok
        summary[str(n)] = dict(title=cfg["title"], role=cfg["role"], key=cfg["key"], bpm=cfg["bpm"], bars=cfg["bars"],
                               duration_s=round(info["duration_s"], 3), notes=notes, highest_midi=top,
                               checks=[dict(label=l, ok=bool(o), value=v) for l, o, v in checks],
                               loop={k: bool(v) for k, v in seam_checks.items()},
                               seam=seam_parts, mp3_seam=mseam, loud=loud,
                               clipped=info["clipped_samples"], stereo_corr=round(info["stereo_correlation"], 3),
                               low_rel=round(low, 2), sub_rel=extra["sub_share_db"], high_rel=extra["high_share_db"],
                               passed=("PASS" if ok else "FAIL: " + "; ".join(failed)))
        if failed:
            print(f"   CHECKS FAILED: {', '.join(failed)}")
        else:
            print(f"   checks: {len(checks) + len(seam_checks)}/{len(checks) + len(seam_checks)} PASS")
    if args.json:
        Path(args.json).write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
