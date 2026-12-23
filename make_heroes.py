#!/usr/bin/env python3
"""Render the four CTRL-V HERO SET songs (WAV + MP3 + FLAC + MIDI + checks).

  jungle  JUNGLE FURY    drum & bass / jungle           E minor, 174 BPM, 72 bars
  iron    IRON ENGINE    industrial metal-techno         D minor, 128 BPM, 64 bars
  titan   TITAN'S GATE   epic cinematic trailer          C minor, 104 BPM, 56 bars
  bass    BASS REACTOR   dubstep / bass (half-time)      F minor, 140 BPM, 56 bars
"""
from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from analyze import analyze_wav, ffmpeg_bin, measure_loudness, report   # noqa: E402
from studio import heroes                                              # noqa: E402

ORDER = ["jungle", "iron", "titan", "bass"]


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def encode(wav, ext, codec_args, title):
    ff = ffmpeg_bin()
    dst = wav.with_suffix(ext)
    meta = ["-metadata", f"title={title}", "-metadata", "artist=CTRL-V", "-metadata", "album=CTRL-V HERO SET"]
    subprocess.run([ff, "-y", "-hide_banner", "-loglevel", "error", "-i", str(wav)] + codec_args + meta + [str(dst)], check=True)
    return dst


def midi_notes(path):
    import mido
    mf = mido.MidiFile(str(path))
    return sum(1 for t in mf.tracks for msg in t if msg.type == "note_on" and msg.velocity > 0)


def checks_for(wav, mp3, mid, target_len):
    info = analyze_wav(wav)
    loud = measure_loudness(mp3) or {}
    notes = midi_notes(mid)
    tp = loud.get("true_peak_dbfs")
    lufs = loud.get("integrated_lufs")
    out = [
        ("length within 8 s of plan", abs(info["duration_s"] - target_len) <= 8.0, f"{info['duration_s']:.2f} s (plan {target_len:.1f} s)"),
        ("no clipped samples", info["clipped_samples"] == 0, str(info["clipped_samples"])),
        ("MP3 true peak <= -0.3 dBFS", tp is not None and tp <= -0.3, f"{tp} dBFS"),
        ("loudness -12.5 .. -10.0 LUFS", lufs is not None and -12.5 <= lufs <= -10.0, f"{lufs} LUFS"),
        ("stereo correlation >= 0.5", info["stereo_correlation"] >= 0.5, f"{info['stereo_correlation']:.3f}"),
        ("MIDI notes >= 150", notes >= 150, str(notes)),
    ]
    return info, loud, notes, out


def main():
    ap = argparse.ArgumentParser(description="Render the CTRL-V HERO SET songs")
    ap.add_argument("--out", default=str(ROOT / "songs"), help="output folder")
    ap.add_argument("--only", choices=ORDER, help="render one song only")
    ap.add_argument("--no-encode", action="store_true", help="skip MP3/FLAC encoding")
    args = ap.parse_args()

    names = [args.only] if args.only else ORDER
    failed_all = []
    for name in names:
        spec = heroes.SPECS[name]
        t0 = time.time()
        print(f"== {spec['title']} ({name})")
        res = heroes.build_all(out_dir=Path(args.out), only=name)[0]
        wav = Path(res["wav"])
        print(f"   render time: {time.time() - t0:.1f} s | {res['bars']} bars | {res['duration_s']:.2f} s | "
              f"bpm {res['bpm']} | MIDI {res['notes']} notes")
        if args.no_encode:
            report(wav)
            continue
        mp3 = encode(wav, ".mp3", ["-c:a", "libmp3lame", "-b:a", "320k", "-id3v2_version", "3"], spec["title"])
        flac = encode(wav, ".flac", ["-c:a", "flac", "-compression_level", "8"], spec["title"])
        print(f"   encoded: {mp3.name} ({mp3.stat().st_size} bytes, md5 {md5(mp3)}), {flac.name}")
        info, loud, notes, checks = checks_for(wav, mp3, Path(res["mid"]), res["duration_s"])
        report(wav)
        for label, ok, value in checks:
            print(f"   [{'PASS' if ok else 'FAIL'}] {label}: {value}")
        failed = [c[0] for c in checks if not c[1]]
        if failed:
            failed_all.append((name, failed))
            print(f"   CHECKS FAILED: {', '.join(failed)}")
        else:
            print(f"   checks: {len(checks)}/{len(checks)} PASS")
    if failed_all:
        print(f"\nFAILED: {failed_all}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
