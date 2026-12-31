#!/usr/bin/env python3
"""CTRL-V song of the day: render, check, encode and publish one new song.

  ./bin/ctrlv-daily                       # today (UTC), render into songs/
  ./bin/ctrlv-daily --date 2026-12-24     # another day (same date = same song)
  ./bin/ctrlv-daily --publish             # also add the card and copy the MP3
  ./bin/ctrlv-daily --out build --site-dir . --publish   # what the workflow runs

Files per day in --out: WAV 24-bit, MP3 320 kbps, FLAC, MIDI.
Six checks guard the song; if one fails, the song is not published.
Every Sunday (from 2026-12-27) the song is the eight-bit WTF style.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import subprocess
import sys
import time
from datetime import date as _date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from analyze import analyze_wav, ffmpeg_bin, measure_loudness, report   # noqa: E402
from studio import daily                                                # noqa: E402

MARKER = "<!-- DAILY-CARDS -->"
CARD = """    <section class="song daily" data-date="{iso}">
      <h2>{name}<span class="badge {badge}">{label}</span><span class="badge daily">DAILY</span></h2>
      <p class="meta">Song of the day <span class="dot">·</span> {long} <span class="dot">·</span> {desc} <span class="dot">·</span> {bpm} BPM <span class="dot">·</span> {key_name} <span class="dot">·</span> {mmss} <span class="dot">·</span> instrumental</p>
      <audio controls preload="metadata" src="audio/{slug}.mp3"></audio>
      <div class="row">
        <button class="btn play" type="button" onclick="toggle(this, '{slug}.mp3')">▶ Play</button>
        <a class="btn dl" href="audio/{slug}.mp3" download="{stem}.mp3">Download MP3</a>
      </div>
    </section>"""


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def encode(wav, ext, codec_args, title):
    ff = ffmpeg_bin()
    if ff is None:
        raise RuntimeError("ffmpeg not found (bin/ffmpeg or PATH)")
    dst = wav.with_suffix(ext)
    meta = ["-metadata", f"title={title}", "-metadata", "artist=CTRL-V",
            "-metadata", "album=CTRL-V Song of the Day"]
    cmd = [ff, "-y", "-hide_banner", "-loglevel", "error", "-i", str(wav)]
    cmd += codec_args + meta + [str(dst)]
    subprocess.run(cmd, check=True)
    return dst


def midi_notes(path):
    import mido
    mf = mido.MidiFile(str(path))
    return sum(1 for t in mf.tracks for msg in t if msg.type == "note_on" and msg.velocity > 0)


def run_checks(wav, mp3, mid):
    info = analyze_wav(wav)
    loud = measure_loudness(mp3) or {}
    notes = midi_notes(mid)
    tp = loud.get("true_peak_dbfs")
    lufs = loud.get("integrated_lufs")
    checks = [
        ("length >= 60 s", info["duration_s"] >= 60.0, f"{info['duration_s']:.2f} s"),
        ("no clipped samples", info["clipped_samples"] == 0, str(info["clipped_samples"])),
        ("MP3 true peak <= -0.3 dBFS", tp is not None and tp <= -0.3, f"{tp} dBFS"),
        ("loudness -12.5 .. -10.0 LUFS", lufs is not None and -12.5 <= lufs <= -10.0, f"{lufs} LUFS"),
        ("stereo correlation >= 0.5", info["stereo_correlation"] >= 0.5, f"{info['stereo_correlation']:.3f}"),
        ("MIDI notes >= 100", notes >= 100, str(notes)),
    ]
    return info, loud, checks


def mmss(seconds):
    s = int(round(seconds))
    return f"{s // 60}:{s % 60:02d}"


def publish(site_dir, cfg, mp3, duration_s):
    """Copy the MP3 into site/audio and add (or replace) the card for that date."""
    site_dir = Path(site_dir)
    audio_dir = site_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    dst = audio_dir / f"{cfg['slug']}.mp3"
    shutil.copyfile(mp3, dst)
    index = site_dir / "index.html"
    html = index.read_text(encoding="utf-8")
    if MARKER not in html:
        raise RuntimeError(f"marker {MARKER} is not in {index}")
    iso = cfg["iso"]
    html = re.sub(r'\n?[ \t]*<section class="song daily" data-date="%s">.*?</section>' % re.escape(iso),
                  "", html, flags=re.S)
    card = CARD.format(iso=iso, name=cfg["name"], badge=cfg["badge"], label=cfg["label"],
                       long=cfg["date"].strftime("%a %d %b %Y"), desc=cfg["desc"], bpm=cfg["bpm"],
                       key_name=cfg["key_name"], mmss=mmss(duration_s), slug=cfg["slug"],
                       stem=cfg["stem"])
    html = html.replace(MARKER, MARKER + "\n" + card, 1)
    try:
        page_tools = ROOT / "makers" / "page"
        if str(page_tools) not in sys.path:
            sys.path.insert(0, str(page_tools))
        import ctrlv_page as _ctrlv_page
        html = _ctrlv_page.refresh_log_cards(html, site_dir)
    except Exception:  # noqa: BLE001 - the song card still publishes without logs
        pass
    index.write_text(html, encoding="utf-8")
    return dst, index


def main():
    ap = argparse.ArgumentParser(description="CTRL-V song of the day")
    ap.add_argument("--date", help="date YYYY-MM-DD (default: today, UTC)")
    ap.add_argument("--out", default=str(ROOT / "songs"), help="folder for WAV/MP3/FLAC/MIDI")
    ap.add_argument("--site-dir", default=str(ROOT / "site"), help="site folder with index.html and audio/")
    ap.add_argument("--publish", action="store_true", help="add the card and copy the MP3")
    ap.add_argument("--no-encode", action="store_true", help="skip MP3/FLAC encoding (no publish)")
    args = ap.parse_args()

    if args.date:
        day = _date.fromisoformat(args.date)
    else:
        day = datetime.now(timezone.utc).date()
    cfg = daily.plan(day)
    print(f"== Song of the day {cfg['iso']}: {cfg['title']}")
    print(f"   style {cfg['style']} | key {cfg['key_name']} (shift {cfg['shift']:+d}) | {cfg['bpm']} BPM")
    for name, phrase in cfg["phrases"].items():
        print(f"   melody {name}: {len(phrase)} notes, range {min(n for _, _, n in phrase)}..{max(n for _, _, n in phrase)}")
    t0 = time.time()
    res = daily.build_daily(cfg, out_dir=args.out)
    wav = Path(res["wav"])
    print(f"   render time: {time.time() - t0:.1f} s, {res['bars']} bars, {res['duration_s']:.2f} s, MIDI {res['notes']} notes")

    if args.no_encode:
        report(wav)
        return 0

    mp3 = encode(wav, ".mp3", ["-c:a", "libmp3lame", "-b:a", "320k", "-id3v2_version", "3"], cfg["title"])
    flac = encode(wav, ".flac", ["-c:a", "flac", "-compression_level", "8"], cfg["title"])
    print(f"   encoded: {mp3.name} ({mp3.stat().st_size} bytes), {flac.name} ({flac.stat().st_size} bytes)")
    info, loud, checks = run_checks(wav, mp3, Path(res["mid"]))
    report(wav)
    print(f"   MP3 md5: {md5(mp3)}")
    for label, ok, value in checks:
        print(f"   [{'PASS' if ok else 'FAIL'}] {label}: {value}")
    failed = [c[0] for c in checks if not c[1]]
    if failed:
        print(f"   CHECKS FAILED: {', '.join(failed)}. The song is not published.")
        return 1
    print(f"   checks: {len(checks)}/{len(checks)} PASS")
    if args.publish:
        dst, index = publish(args.site_dir, cfg, mp3, info["duration_s"])
        print(f"   published: {dst} ({md5(dst)}), card in {index}")
        print(f"   listen: audio/{cfg['slug']}.mp3")
    return 0


if __name__ == "__main__":
    sys.exit(main())
