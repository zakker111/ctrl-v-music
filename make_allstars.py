#!/usr/bin/env python3
"""Render CTRL-V ALL IN: one big uplifting drum track with every beat.

Uses every CTRL-V beat family and every drum and synth voice in the studio.
Instrumental, no vocals, original melodies. Writes WAV 24-bit + MP3 320 +
FLAC + MIDI into songs/ and runs the checks. A failed check gives exit code 1.

  ./bin/ctrlv-allstars              # render, encode and check
  ./bin/ctrlv-allstars --no-encode  # WAV + MIDI only (no checks)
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

from analyze import analyze_wav, ffmpeg_bin, measure_loudness, report  # noqa: E402
from studio import allstars                                             # noqa: E402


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


def band_share(path, lo, hi):
    x, sr = sf.read(str(path))
    if x.ndim > 1:
        x = x.mean(axis=1)
    f, P = signal.welch(x, sr, nperseg=8192)
    return 10.0 * np.log10(float(P[(f >= lo) & (f < hi)].sum()) / float(P.sum()) + 1e-12)


def section_rms(path, bpm):
    x, sr = sf.read(str(path))
    mono = x.mean(axis=1)
    bar = 4 * 60.0 / bpm
    out, b = {}, 0
    for sn, nb in allstars.SECS:
        seg = mono[int(b * bar * sr):int((b + nb) * bar * sr)]
        out[sn] = 20 * np.log10(max(float(np.sqrt(np.mean(seg ** 2))), 1e-9))
        b += nb
    return out


ROSTER_MIN = dict(drum=45, bass=18, lead=9, pad=5, stab=4, arp=2)


def checks_for(wav, mp3, mid, target_len, bpm, roster):
    info = analyze_wav(wav)
    loud = measure_loudness(mp3) or {}
    notes, top = midi_info(mid)
    low = band_share(wav, 20, 250)
    secs = section_rms(wav, bpm)
    final = secs["final"]
    loudest = max(secs, key=secs.get)
    total_voices = sum(len(v) for v in roster.values())
    rcount = {g: len(roster.get(g, [])) for g in ROSTER_MIN}
    tp = loud.get("true_peak_dbfs")
    lufs = loud.get("integrated_lufs")
    out = [
        ("length >= 60 s and within 3 s of plan", info["duration_s"] >= 60.0 and abs(info["duration_s"] - target_len) <= 3.0,
         f"{info['duration_s']:.2f} s (plan {target_len:.1f} s)"),
        ("no clipped samples", info["clipped_samples"] == 0, str(info["clipped_samples"])),
        ("MP3 true peak <= -0.3 dBFS", tp is not None and tp <= -0.3, f"{tp} dBFS"),
        ("loudness -12.5 .. -10.0 LUFS", lufs is not None and -12.5 <= lufs <= -10.0, f"{lufs} LUFS"),
        ("stereo correlation >= 0.5", info["stereo_correlation"] >= 0.5, f"{info['stereo_correlation']:.3f}"),
        ("MIDI notes >= 1500", notes >= 1500, str(notes)),
        ("big bass: 20-250 Hz energy >= -2.5 dB rel", low >= -2.5, f"{low:.2f} dB rel"),
        ("final part is the loudest, soul part >= 1.5 dB quieter",
         loudest == "final" and secs["soul"] <= final - 1.5,
         f"loudest {loudest} {max(secs.values()):.1f} dBFS, final {final:.1f}, soul {secs['soul']:.1f}"),
        ("all voices used: roster minimums met",
         all(rcount[g] >= n for g, n in ROSTER_MIN.items()) and total_voices >= 80,
         ", ".join(f"{g} {rcount[g]}/{n}" for g, n in ROSTER_MIN.items()) + f", total {total_voices}"),
        ("highest MIDI note >= 85", top >= 85, str(top)),
    ]
    return info, loud, notes, low, top, secs, out


def main():
    ap = argparse.ArgumentParser(description="Render CTRL-V ALL IN")
    ap.add_argument("--out", default=str(ROOT / "songs"), help="output folder")
    ap.add_argument("--no-encode", action="store_true", help="skip MP3/FLAC encoding")
    args = ap.parse_args()

    spec = allstars.SPECS["allin"]
    t0 = time.time()
    print(f"\n== {spec['title']} (allin)")
    res = allstars.build_all(out_dir=Path(args.out), only="allin")[0]
    wav = Path(res["wav"])
    plan_len = res["bars"] * 4 * 60.0 / res["bpm"]
    print(f"   render time: {time.time() - t0:.1f} s | {res['bars']} bars | {res['duration_s']:.2f} s | "
          f"bpm {res['bpm']} | MIDI {res['notes']} notes")
    secs = section_rms(wav, res["bpm"])
    print("   section rms: " + " | ".join(f"{k} {v:.1f}" for k, v in secs.items()))
    print(f"   low end 20-250 Hz: {band_share(wav, 20, 250):.2f} dB rel | sub 20-90 Hz: {band_share(wav, 20, 90):.2f} dB rel")
    roster = res["roster"]
    print(f"   voices used: {sum(len(v) for v in roster.values())}")
    for g in ("drum", "bass", "lead", "pad", "stab", "arp"):
        print(f"     {g} ({len(roster.get(g, []))}): {', '.join(roster.get(g, []))}")
    if args.no_encode:
        report(wav)
        return 0
    mp3 = encode(wav, ".mp3", ["-c:a", "libmp3lame", "-b:a", "320k", "-id3v2_version", "3"], spec["title"])
    flac = encode(wav, ".flac", ["-c:a", "flac", "-compression_level", "8"], spec["title"])
    print(f"   encoded: {mp3.name} ({mp3.stat().st_size} bytes, md5 {md5(mp3)}), {flac.name}")
    info, loud, notes, low, top, secs, checks = checks_for(wav, mp3, Path(res["mid"]), plan_len, res["bpm"], roster)
    report(wav)
    print(f"   highest MIDI note: {top}")
    for label, ok, value in checks:
        print(f"   [{'PASS' if ok else 'FAIL'}] {label}: {value}")
    failed = [c[0] for c in checks if not c[1]]
    if failed:
        print(f"   CHECKS FAILED: {', '.join(failed)}")
        return 1
    print(f"   checks: {len(checks)}/{len(checks)} PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
