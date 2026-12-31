#!/usr/bin/python3
"""Slave's offline video engine: make a CTRL-V style music video from two lists.

Master or Slave writes one small list file (plain text or JSON):

  title: CTRL-V BEST BANGERS
  target_mb: 99.5
  intro: on

  songs:
  MIXABDANT
  TURBO HEART | start=0:00 | end=0:40
  PASTE THE FUTURE | art=NIGHT SAUNA

  art:
  NIGHT SAUNA
  SLED FAST

The engine checks every song and art on disk, gives one plain line per
missing item, and then builds the same kind of video as the shipped
CTRL-V best bangers video, only better:

  * optional AI ALERT intro in the Night Sauna Radio look;
  * each song with its art loop (gentle drifting zoom, no distortion),
    big animated title card (title, genre, BPM, key, rating when known),
    animated CTRL-V logo top left, "ART PROJECT OF ZAK AND 4€ SHOES" top
    right, tracklist, scrolling ticker, audio visualizer and a progress bar;
  * clean cross-fade transitions between songs (video xfade + audio
    acrossfade, so sound and picture stay in sync);
  * balanced audio: every song two-pass loudnorm to the target (-14 LUFS,
    -1 dBTP by default), mix check with AAC pre-check, final measured levels;
  * one MP4 (1920x1080, 30 fps, H.264 yuv420p, AAC 256k, faststart) with a
    size target (for GitHub Pages under 100 MB, or bigger when asked), a
    poster JPG, a plain report JSON, optional preview MP4, optional frame
    check sheet, and optional audio-only export (.m4a).

CLI:
  python3 hardcoded-music/code/slave_video.py check <list file>
  python3 hardcoded-music/code/slave_video.py plan  <list file>
  python3 hardcoded-music/code/slave_video.py make  <list file> [--out FILE]
  python3 hardcoded-music/code/slave_video.py status
  python3 hardcoded-music/code/slave_video.py example

Chat command (Master only, through slave_music):
  !slave make video <list file>     (runs offline in the background)
  !slave video status

The engine needs only local files and ffmpeg. It never touches the network,
sound, live music, the sauna site or published art/video files.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))
_HERE = CODE_DIR


def _find_project(start: Path) -> Path:
    for p in (start, *start.parents):
        if (p / "hardcoded-music").is_dir():
            return p
    return start.parents[1] if len(start.parents) > 1 else start


REPO_DIR = _HERE.parents[1] if len(_HERE.parents) > 1 else _HERE
_PROJECT = _find_project(_HERE)
MUSIC_DIR = _PROJECT / "hardcoded-music"
if not MUSIC_DIR.is_dir():
    MUSIC_DIR = REPO_DIR
ROOT = _PROJECT if ((_PROJECT / "hardcoded-music").is_dir() or (_PROJECT / "sauna-site").is_dir()) else REPO_DIR
SITE_DIR = ROOT / "slave-workspace" / "ctrl-v-music-site"
if not SITE_DIR.is_dir():
    SITE_DIR = REPO_DIR
AUDIO_DIR = SITE_DIR / "audio"
ART_DIR = SITE_DIR / "art"
ANIM_DIR = ART_DIR / "anim"
GALLERY_DIR = MUSIC_DIR / "gallery"
SONGS_DIR = MUSIC_DIR / "songs"
FONT_DIR = cv_font_dir = ROOT / "sauna-site" / "public" / "assets" / "fonts"
RATINGS_FILE = MUSIC_DIR / "master-ratings.json"
GALLERY_INDEX = GALLERY_DIR / "index.json"
SITE_PAGE = SITE_DIR / "index.html"
VIDEO_LISTS_DIR = MUSIC_DIR / "video-lists"
if not VIDEO_LISTS_DIR.is_dir():
    VIDEO_LISTS_DIR = _HERE
VIDEOS_DIR = ROOT / "slave-workspace" / "videos"
if not (ROOT / "slave-workspace").is_dir():
    VIDEOS_DIR = REPO_DIR / "video"
LOG_FILE = MUSIC_DIR / "logs" / "slave-video.log"
STATE_FILE = ROOT / "dashboard" / ".state" / "video-jobs.json"

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter  # noqa: E402
import ctrlv_video as cv  # noqa: E402

def _find_tool(name: str) -> str | None:
    """ffmpeg/ffprobe: PATH first, then the Freebuff runtime, studio bin and
    the usual bin folders (the dashboard service has a small PATH)."""
    found = shutil.which(name)
    if found:
        return found
    home = Path.home()
    cands: list[Path] = []
    rt = home / ".config" / "freebuff-desktop" / "runtimes" / "ffmpeg"
    try:
        if rt.is_dir():
            cands += sorted(rt.glob(f"*/linux-x64/{name}"), reverse=True)
    except OSError:
        pass
    cands += [MUSIC_DIR / "studio" / "bin" / name, home / "bin" / name,
              Path("/usr/local/bin") / name, Path("/usr/bin") / name]
    for c in cands:
        try:
            if c.is_file() and os.access(str(c), os.X_OK):
                return str(c)
        except OSError:
            continue
    return None


_FFMPEG_FOUND = _find_tool("ffmpeg")
_FFPROBE_FOUND = _find_tool("ffprobe")
FFMPEG = _FFMPEG_FOUND or "ffmpeg"
FFPROBE = _FFPROBE_FOUND or "ffprobe"
FFMPEG_OK = _FFMPEG_FOUND is not None
FFPROBE_OK = _FFPROBE_FOUND is not None
if _FFMPEG_FOUND:
    cv.FFMPEG = _FFMPEG_FOUND
if _FFPROBE_FOUND:
    cv.FFPROBE = _FFPROBE_FOUND
W, H, FPS = 1920, 1080, 30
ART_SIZE = 960
ART_X, ART_Y = (W - ART_SIZE) // 2, 12
PANEL_Y = 976
VIS_Y = 978
VIS_H = 46
TICKER_Y = 1030
TICKER_H = 46
PROGRESS_Y = H - 4

GOLD, GREEN, CYAN, CREAM, WHITE, MUTED = cv.GOLD, cv.GREEN, cv.CYAN, cv.CREAM, cv.WHITE, cv.MUTED
DARK, INK = cv.DARK, cv.INK
PS_FONT, SB_FONT, SR_FONT = cv.PS_FONT, cv.SB_FONT, cv.SR_FONT

TITLE_S = 5.9
TICKER_SPEED = 125

ACCENTS = [
    ((255, 176, 32), (245, 213, 71)),
    ((127, 231, 255), (255, 122, 60)),
    ((110, 242, 164), (167, 139, 250)),
    ((212, 255, 77), (110, 242, 164)),
    ((125, 255, 92), (245, 213, 71)),
    ((255, 110, 60), (255, 211, 77)),
    ((255, 122, 224), (127, 231, 255)),
    ((53, 232, 255), (110, 242, 164)),
    ((255, 120, 184), (255, 211, 77)),
    ((255, 79, 163), (245, 213, 71)),
    ((255, 211, 77), (110, 242, 164)),
]

# Art used by the shipped CTRL-V best bangers video, then every other live
# gallery art with a loop. Used as the fitting fallback when the list names
# no art for a song.
FALLBACK_ART = [
    "NIGHT SAUNA", "SLED FAST", "KEEP 5 BEST", "TUB TIME", "DRUNK PACK PARTY",
    "TRAIL ONE", "RINK NIGHT", "TRAM THREE", "MOON CANOE", "MIDNIGHT SWING",
    "SAUNA FERRY",
]

DEFAULTS = {
    "title": "CTRL-V BEST BANGERS",
    "brand": "CTRL-V",
    "tagline": "BEST BANGERS",
    "subtitle": "MASTER RATED 4-5 / 5",
    "credit": "ART PROJECT OF ZAK AND 4\u20ac SHOES",
    "intro_credit": "AI PROJECT FROM ZAK AND 4\u20ac SHOES",
    "art_credit": "SAUNA CABIN ART",
    "tracks_word": "BANGERS",
    "output": "",
    "poster": "",
    "report": "",
    "target_mb": 99.5,
    "loudness": -14.0,
    "true_peak": -1.0,
    "lra": 11.0,
    "intro": True,
    "intro_seconds": 5.5,
    "transition_s": 0.5,
    "audio_bitrate": 256,
    "preview": False,
    "frame_sheet": False,
    "audio_only": False,
    "instrumental": True,
    "work": "",
    "keep_work": False,
    "jobs": 2,
    "raw_crf": 16,
    "raw_preset": "veryfast",
    "final_preset": "fast",
}

_BOOL_KEYS = {"intro", "preview", "frame_sheet", "audio_only", "instrumental", "keep_work"}
_FLOAT_KEYS = {"target_mb", "loudness", "true_peak", "lra", "intro_seconds", "transition_s"}
_INT_KEYS = {"audio_bitrate", "jobs", "raw_crf"}
_TEXT_KEYS = {"title", "brand", "tagline", "subtitle", "credit", "intro_credit", "art_credit",
              "tracks_word", "output", "poster", "report", "work", "raw_preset", "final_preset"}


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------

def norm(text: str) -> str:
    """Fold a title for matching: upper case, letters and digits only."""
    return re.sub(r"[^0-9A-Z]+", " ", str(text or "").upper()).strip()


def slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")
    return s or "video"


def parse_time(value) -> float | None:
    """'90', '1:30', '0:01:05' -> seconds (float). None when empty."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    txt = str(value).strip().replace(",", ".")
    if not txt:
        return None
    if re.fullmatch(r"\d+(\.\d+)?", txt):
        return float(txt)
    m = re.fullmatch(r"(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)", txt)
    if not m:
        raise ValueError(f"bad time {value!r} (use seconds, m:ss or h:mm:ss)")
    h = int(m.group(1) or 0)
    return h * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def mmss(seconds: float) -> str:
    total = int(round(float(seconds)))
    return f"{total // 60}:{total % 60:02d}"


def rel(path: Path | str) -> str:
    p = Path(path)
    try:
        return str(p.resolve().relative_to(ROOT))
    except Exception:
        try:
            return str(p.relative_to(ROOT))
        except Exception:
            return str(p)


def _hex_rgb(value) -> tuple[int, int, int] | None:
    if isinstance(value, str) and re.fullmatch(r"#?[0-9a-fA-F]{6}", value.strip()):
        v = value.strip().lstrip("#")
        return (int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16))
    return None


def _as_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    low = str(value).strip().lower()
    if low in {"1", "true", "yes", "on", "y"}:
        return True
    if low in {"0", "false", "no", "off", "n", ""}:
        return False
    raise ValueError(f"bad on/off value {value!r}")


def _initials_title(title: str) -> str:
    """Short list title for the tracklist column (fits 11 rows)."""
    t = str(title or "").strip()
    if len(t) <= 15:
        return t
    m = re.search(r"\(([^)]+)\)", t)
    if m and re.fullmatch(r"[ -~]+", m.group(1)) and len(m.group(1)) <= 15:
        return m.group(1).strip()
    return t[:14].rstrip() + "."


def _fit_text(txt: str, name: str, size: int, max_w: int) -> str:
    t = str(txt or "")
    if cv.text_size(t, name, size)[0] <= max_w:
        return t
    while len(t) > 2 and cv.text_size(t + "..", name, size)[0] > max_w:
        t = t[:-1]
    return t.rstrip() + ".."


def _is_file_entry(text: str) -> bool:
    low = str(text or "").strip().lower()
    if low.endswith((".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aiff")):
        return True
    if low.endswith((".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov", ".gif")):
        return True
    if "/" in low or low.startswith("~"):
        return True
    return False


def resolve_file(value: str, list_dir: Path | None = None) -> Path | None:
    """Find a file the user named: absolute, project, site, music or list dir."""
    raw = str(value or "").strip().strip('"\'')
    if not raw:
        return None
    p = Path(os.path.expanduser(raw))
    cands = []
    if p.is_absolute():
        cands.append(p)
    else:
        cands.append(ROOT / p)
        if list_dir is not None:
            cands.append(Path(list_dir) / p)
        cands.append(SITE_DIR / p)
        cands.append(MUSIC_DIR / p)
        cands.append(ANIM_DIR / p)
        cands.append(AUDIO_DIR / p)
        cands.append(Path.cwd() / p)
    for c in cands:
        try:
            if c.is_file():
                return c.resolve()
        except OSError:
            continue
    return None


# ---------------------------------------------------------------------------
# catalog: real songs and real art on disk
# ---------------------------------------------------------------------------

_TAG_RE = re.compile(r"<[^>]+>")
_DOT_RE = re.compile(r'<span[^>]*class="dot"[^>]*>\s*·\s*</span>')


def _strip_tags(text: str) -> str:
    s = _DOT_RE.sub(" · ", text)
    s = _TAG_RE.sub(" ", s)
    return " ".join(html.unescape(s).split())


def _parse_meta(text: str) -> dict:
    """Pull BPM, key, genre and a short note out of a song card meta line."""
    bpm = None
    m = re.search(r"(\d{2,3})\s*BPM", text)
    if m:
        bpm = int(m.group(1))
    parts = [p.strip() for p in text.split("·") if p.strip()]
    key_re = re.compile(r"^([A-G][#b]?\s+(?:major|minor|phrygian|dorian|lydian|mixolydian|locrian|"
                        r"aeolian|ionian))\b", re.I)
    key = ""
    key_idx = -1
    for i, p in enumerate(parts):
        km = key_re.match(p.strip())
        if km:
            key = km.group(1).upper()
            key_idx = i
            break
    style = ""
    for i, p in enumerate(parts):
        if "BPM" in p and i > 0:
            j = i - 1
            if j == key_idx or key_re.match(parts[j]):
                j -= 1
            if j >= 0:
                style = parts[j].strip()
            break
    note = ""
    after = ""
    for i, p in enumerate(parts):
        if p.lower().startswith("instrumental"):
            after = " ".join(parts[i + 1:]).strip()
            break
    genre = style.upper()
    if style.lower().startswith("genre "):
        rest = style[6:].strip()
        if "(" in rest:
            genre = rest.split("(", 1)[0].strip().upper()
            inside = rest.split("(", 1)[1]
            left, _, right = inside.partition(")")
            note = (left.strip() + " " + right.strip()).strip()
        else:
            genre = rest.upper()
            note = after
    else:
        note = after
    note = note.replace("\u2019", "'")
    if re.match(r"^[\d.]+ MB\b", note):
        note = ""
    if len(note) > 76:
        note = note[:73].rsplit(" ", 1)[0].rstrip(",;") + "..."
    if not genre:
        genre = "SONG"
    return {"bpm": bpm, "key": key, "genre": genre, "note": note}


def _title_from_audio_name(name: str) -> str:
    stem = Path(name).stem
    s = re.sub(r"^CTRL-V_SLAVE_", "", stem, flags=re.I)
    s = re.sub(r"_\d{8}-\d{6}(?:_[0-9a-f]{4})?$", "", s, flags=re.I)
    s = re.sub(r"_[0-9a-f]{4}$", "", s, flags=re.I)
    s = re.sub(r"^\d{4}-\d{2}-\d{2}[-_]", "", s)
    words = [w for w in re.split(r"[_\-]+", s) if w and not w.isdigit()]
    title = " ".join(words).strip()
    return title.upper() if title else stem.upper()


def _aliases_for(title: str, *extra: str) -> list[str]:
    out = []
    for t in (title, *extra):
        if not t:
            continue
        n = norm(t)
        if n and n not in out:
            out.append(n)
        m = re.search(r"\(([^)]+)\)", str(t))
        if m:
            n2 = norm(m.group(1))
            if n2 and n2 not in out:
                out.append(n2)
        n3 = norm(re.sub(r"\([^)]*\)", " ", str(t)))
        if n3 and n3 not in out:
            out.append(n3)
    return out


_CATALOG_CACHE: dict | None = None


def build_catalog(force: bool = False) -> dict:
    """Read the real song cards, song sidecars and gallery index from disk."""
    global _CATALOG_CACHE
    if _CATALOG_CACHE is not None and not force:
        return _CATALOG_CACHE
    songs: list[dict] = []
    song_alias: dict[str, dict] = {}
    arts: list[dict] = []
    art_alias: dict[str, dict] = {}

    ratings = {}
    try:
        rdata = json.loads(RATINGS_FILE.read_text(encoding="utf-8"))
        ratings = rdata.get("by_title") or {}
    except (OSError, ValueError):
        ratings = {}

    # 1) Song cards on the CTRL-C page clone (old songs + Slave songs).
    try:
        page = SITE_PAGE.read_text(encoding="utf-8")
    except OSError:
        page = ""
    for m in re.finditer(r'<section class="song[^"]*"[^>]*>.*?</section>', page, re.S):
        block = m.group(0)
        head = re.match(r"<section[^>]*>", block).group(0)
        tm = re.search(r"<h2>(.*?)(?:<span|</h2>)", block, re.S)
        if not tm:
            continue
        title = _strip_tags(tm.group(1)).strip()
        if not title:
            continue
        mm = re.search(r'<p class="meta">(.*?)</p>', block, re.S)
        meta = _parse_meta(_strip_tags(mm.group(1))) if mm else {"bpm": None, "key": "",
                                                                 "genre": "SONG", "note": ""}
        am = re.search(r'(?:src|href)="(audio/[^"]+\.mp3)"', block)
        audio_file = am.group(1)[6:] if am else ""
        audio_path = AUDIO_DIR / audio_file if audio_file else None
        rating = None
        rm = re.search(r'data-master-score="(\d+)"', head)
        if rm and 'data-master-rated="1"' in head:
            rating = int(rm.group(1))
        if rating is None:
            rt = ratings.get(title) or {}
            if rt.get("master_rated"):
                rating = int(rt.get("master_score") or rt.get("score") or 0) or None
        entry = {
            "title": title, "list_title": _initials_title(title),
            "genre": meta["genre"], "note": meta["note"],
            "bpm": meta["bpm"], "key": meta["key"], "rating": rating,
            "audio": audio_path, "audio_name": audio_file,
            "source": "site",
        }
        songs.append(entry)
        for alias in _aliases_for(title, Path(audio_file).stem if audio_file else ""):
            song_alias.setdefault(alias, entry)

    # 2) Slave songs in hardcoded-music/songs (sidecar JSON next to MP3).
    if SONGS_DIR.is_dir():
        for jp in sorted(SONGS_DIR.glob("*.json")):
            if jp.name.endswith(".score.json"):
                continue
            mp3 = jp.with_suffix(".mp3")
            if not mp3.is_file():
                continue
            try:
                data = json.loads(jp.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = {}
            derived = _title_from_audio_name(mp3.name)
            title = str(data.get("name") or derived).strip()
            style = str(data.get("style") or data.get("genre") or "").strip()
            rating = None
            if data.get("master_rated") and data.get("master_score"):
                rating = int(data["master_score"])
            if rating is None:
                rt = ratings.get(title) or ratings.get(derived) or {}
                if rt.get("master_rated"):
                    rating = int(rt.get("master_score") or rt.get("score") or 0) or None
            entry = {
                "title": title, "list_title": _initials_title(title),
                "genre": (style or "SLAVE SONG").replace("_", " ").upper(), "note": "",
                "bpm": data.get("bpm"), "key": str(data.get("key") or "").upper() or "",
                "rating": rating, "audio": mp3.resolve(), "audio_name": mp3.name,
                "source": "repo",
            }
            songs.append(entry)
            for alias in _aliases_for(title, derived, mp3.stem):
                song_alias.setdefault(alias, entry)

    # 3) Gallery index (live art titles, stills and loops).
    try:
        gdata = json.loads(GALLERY_INDEX.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        gdata = {}
    for a in gdata.get("arts") or []:
        title = str(a.get("title") or "").strip()
        if not title:
            continue
        file = str(a.get("file") or "")
        stem = Path(file).stem if file else slug(title)
        loop = ANIM_DIR / f"{stem}-900.mp4"
        still = GALLERY_DIR / file if file else None
        if still is not None and not still.is_file():
            alt = ART_DIR / file
            still = alt if alt.is_file() else None
        desc = str(a.get("description") or "")
        fm = re.search(r'funny line "([^"]+)"', desc)
        funny = fm.group(1).strip() if fm else str(a.get("caption") or "").strip()
        entry = {"title": title, "loop": loop if loop.is_file() else None,
                 "still": still, "funny": funny.upper(),
                 "kind": a.get("kind") or "", "file": file, "stem": stem}
        arts.append(entry)
        for alias in _aliases_for(title, stem, file):
            art_alias.setdefault(alias, entry)

    # 4) ORIGINAL ART covers (stills without their own loops; the engine
    # builds a real loop from the PNG when one is used).
    try:
        dash = str(ROOT / "dashboard")
        if dash not in sys.path:
            sys.path.insert(0, dash)
        import art_maker as _am
        for item in getattr(_am, "ORIGINAL_ART", ()) or ():
            title = str(item.get("title") or "").strip()
            file = str(item.get("file") or "").strip()
            if not title or not file:
                continue
            still = MUSIC_DIR / "originals" / file
            if not still.is_file():
                alt = ART_DIR / "original" / file
                still = alt if alt.is_file() else None
            if still is None:
                continue
            entry = {"title": title, "loop": None, "still": still.resolve(), "funny": "",
                     "kind": "original cover", "file": file, "stem": Path(file).stem}
            for alias in _aliases_for(title, Path(file).stem, file):
                art_alias.setdefault(alias, entry)
    except Exception:  # noqa: BLE001
        pass

    _CATALOG_CACHE = {"songs": songs, "song_alias": song_alias,
                      "arts": arts, "art_alias": art_alias}
    return _CATALOG_CACHE


def find_song(name: str, list_dir: Path | None = None) -> dict | None:
    """Find one song by title or by audio file path. None when not on disk."""
    cat = build_catalog()
    raw = str(name or "").strip()
    if not raw:
        return None
    path = resolve_file(raw, list_dir) if _is_file_entry(raw) else None
    if path is not None and path.suffix.lower() in {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aiff"}:
        entry = cat["song_alias"].get(norm(path.stem)) or cat["song_alias"].get(norm(_title_from_audio_name(path.name)))
        out = dict(entry) if entry else {
            "title": _title_from_audio_name(path.name), "list_title": "",
            "genre": "SONG", "note": "", "bpm": None, "key": "", "rating": None,
            "audio": None, "audio_name": path.name, "source": "file",
        }
        out["audio"] = path
        out["audio_name"] = path.name
        out.setdefault("list_title", _initials_title(out["title"]))
        return out
    if path is not None and path.suffix.lower() not in {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aiff"}:
        return None
    entry = cat["song_alias"].get(norm(raw))
    if entry is not None:
        out = dict(entry)
        if out.get("audio") is None or not Path(out["audio"]).is_file():
            return None
        return out
    return None


def find_art(name: str, list_dir: Path | None = None) -> dict | None:
    """Find one art piece by title, slug or loop/still file path."""
    cat = build_catalog()
    raw = str(name or "").strip()
    if not raw:
        return None
    path = resolve_file(raw, list_dir) if _is_file_entry(raw) else None
    if path is not None:
        suffix = path.suffix.lower()
        stem = path.stem
        if stem.endswith("-900"):
            stem = stem[:-4]
        entry = cat["art_alias"].get(norm(stem))
        out = dict(entry) if entry else {"title": Path(stem).name.replace("-", " ").upper(),
                                         "loop": None, "still": None, "funny": "",
                                         "kind": "", "file": "", "stem": stem}
        if suffix in {".mp4", ".mov"}:
            out["loop"] = path
        elif suffix in {".png", ".jpg", ".jpeg", ".webp"}:
            out["still"] = path
            out["loop"] = None
            expected = ANIM_DIR / f"{stem}-900.mp4"
            if expected.is_file():
                out["loop"] = expected
        else:
            return None
        return out
    entry = cat["art_alias"].get(norm(raw))
    if entry is not None:
        out = dict(entry)
        if out.get("loop") is None and out.get("still") is not None:
            expected = ANIM_DIR / f"{out['stem']}-900.mp4"
            if expected.is_file():
                out["loop"] = expected
        if out.get("loop") is None and out.get("still") is None:
            return None
        return out
    return None


def _fallback_art(used: set[str]) -> dict | None:
    """First good gallery art not used yet in this video."""
    cat = build_catalog()
    by_title = {a["title"]: a for a in cat["arts"]}
    ordered = [by_title[t] for t in FALLBACK_ART if t in by_title]
    ordered += [a for a in cat["arts"] if a["title"] not in FALLBACK_ART]
    with_loop = [a for a in ordered if a.get("loop") or a.get("still")]
    for a in with_loop:
        if a["title"] not in used:
            return dict(a)
    if with_loop:
        return dict(with_loop[0])
    return None


def _auto_art(song: dict, used: set[str]) -> dict | None:
    """Pick art for a song when the list gives none: title match, then fallback."""
    cat = build_catalog()
    st = norm(song.get("title") or "")
    if st:
        for alias in _aliases_for(song.get("title") or ""):
            a = cat["art_alias"].get(alias)
            if a is not None and (a.get("loop") or a.get("still")):
                return dict(a)
        for a in cat["arts"]:
            at = norm(a["title"])
            if at and (a.get("loop") or a.get("still")) and (at in st or st in at):
                return dict(a)
    return _fallback_art(used)


# ---------------------------------------------------------------------------
# input list: plain text or JSON
# ---------------------------------------------------------------------------

def _split_pipe(line: str) -> tuple[str, dict]:
    """'TITLE | start=0:10 | end=0:40 | art=NIGHT SAUNA' -> (main, options)."""
    bits = [b.strip() for b in line.split("|")]
    main = bits[0]
    opts: dict = {}
    for b in bits[1:]:
        if not b:
            continue
        if "=" in b:
            k, v = b.split("=", 1)
            opts[k.strip().lower()] = v.strip()
        else:
            raise ValueError(f"bad option {b!r} (use key=value, for example start=0:30)")
    return main, opts


def _song_item(text: str, opts: dict | None = None) -> dict:
    item = {"title": text}
    for k, v in (opts or {}).items():
        if k in {"start", "end"}:
            item[k] = parse_time(v)
        elif k in {"art", "artwork", "loop"}:
            item["art"] = v
        elif k in {"title", "genre", "note", "bpm", "key", "rating", "accent", "accent2"}:
            item[k] = int(v) if k in {"bpm", "rating"} and str(v).strip().lstrip("-").isdigit() else v
        else:
            raise ValueError(f"unknown song option {k!r}")
    return item


def parse_list_file(path: str | Path) -> dict:
    """Read a text or JSON video list. Returns cfg, songs, art, problems."""
    p = Path(path)
    problems: list[str] = []
    cfg = dict(DEFAULTS)
    raw_songs: list = []
    raw_art: list = []
    try:
        text = p.read_text(encoding="utf-8")
    except OSError as exc:
        return {"config": cfg, "songs": [], "art": [], "problems": [f"List file not readable: {p} ({exc})"]}
    if p.suffix.lower() == ".json" or text.lstrip().startswith("{"):
        try:
            data = json.loads(text)
        except ValueError as exc:
            return {"config": cfg, "songs": [], "art": [],
                    "problems": [f"List file is not valid JSON: {exc}"]}
        if not isinstance(data, dict):
            return {"config": cfg, "songs": [], "art": [],
                    "problems": ["List file JSON must be an object with songs and art."]}
        for k, v in data.items():
            lk = str(k).lower()
            if lk in {"songs", "song_list", "tracks"}:
                if isinstance(v, list):
                    raw_songs = list(v or [])
                else:
                    problems.append(f"Setting {k!r} must be a list of songs")
            elif lk in {"art", "arts", "artwork", "artworks", "art_list", "artwork_pool"}:
                if isinstance(v, list):
                    raw_art = list(v or [])
                else:
                    problems.append(f"Setting {k!r} must be a list of art names")
            elif lk in _BOOL_KEYS:
                try:
                    cfg[lk] = _as_bool(v)
                except (TypeError, ValueError) as exc:
                    problems.append(f"Setting {k!r}: {exc}")
            elif lk in _FLOAT_KEYS:
                try:
                    cfg[lk] = float(v)
                except (TypeError, ValueError):
                    problems.append(f"Setting {k!r} must be a number, got {v!r}")
            elif lk in _INT_KEYS:
                try:
                    cfg[lk] = int(v)
                except (TypeError, ValueError):
                    problems.append(f"Setting {k!r} must be a whole number, got {v!r}")
            elif lk in _TEXT_KEYS:
                cfg[lk] = str(v)
            elif lk in {"name", "output_name"}:
                cfg["title"] = str(v)
            else:
                problems.append(f"Unknown setting in list: {k}")
    else:
        section = ""
        for ln, line in enumerate(text.splitlines(), 1):
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            low = s.lower()
            if low in {"songs:", "songs", "song list:"}:
                section = "songs"
                continue
            if low in {"art:", "art", "arts:", "artwork:", "artworks:", "art list:", "artwork pool:"}:
                section = "art"
                continue
            try:
                if section == "":
                    if ":" not in s:
                        raise ValueError("expected 'key: value', a 'songs:' or an 'art:' section")
                    k, v = s.split(":", 1)
                    k = k.strip().lower().replace(" ", "_")
                    v = v.strip()
                    if k in {"name", "output_name"}:
                        k = "title"
                    if k in _BOOL_KEYS:
                        cfg[k] = _as_bool(v)
                    elif k in _FLOAT_KEYS:
                        cfg[k] = float(v)
                    elif k in _INT_KEYS:
                        cfg[k] = int(v)
                    elif k in _TEXT_KEYS:
                        cfg[k] = v
                    else:
                        problems.append(f"Line {ln}: unknown setting {k!r}")
                elif section == "songs":
                    main, opts = _split_pipe(s)
                    if main:
                        raw_songs.append(_song_item(main, opts))
                elif section == "art":
                    main, opts = _split_pipe(s)
                    if opts:
                        problems.append(f"Line {ln}: art lines take only a name or file")
                    if main:
                        raw_art.append(main)
            except ValueError as exc:
                problems.append(f"Line {ln}: {exc}")
    return {"config": cfg, "songs": raw_songs, "art": raw_art, "problems": problems}


def _raw_song(item, list_dir: Path) -> tuple[str, dict]:
    """Normalise one raw song entry (str or dict) into (name, options)."""
    if isinstance(item, dict):
        name = item.get("title") or item.get("song") or item.get("name") or item.get("file") \
            or item.get("mp3") or item.get("audio") or ""
        opts = dict(item)
        opts.pop("title", None)
        return str(name), opts
    text = str(item).strip()
    if "|" in text:
        main, opts = _split_pipe(text)
        return main, opts
    return text, {}


def total_duration(plan: list[dict], cfg: dict) -> float:
    parts = [s["seconds"] for s in plan]
    if cfg.get("intro") and parts:
        parts = [float(cfg.get("intro_seconds") or 5.5)] + parts
    if len(parts) <= 1:
        return sum(parts)
    trans = max(0.0, min(float(cfg.get("transition_s") or 0.0), min(parts) - 0.2))
    return sum(parts) - trans * (len(parts) - 1)


def prepare(list_path: str | Path, overrides: dict | None = None) -> dict:
    """Check the list on disk and build the render plan. Never raises on bad items."""
    p = Path(list_path)
    if not p.is_file():
        alt = resolve_file(str(list_path))
        if alt is None:
            for suffix in (".txt", ".json"):
                cand = VIDEO_LISTS_DIR / (str(list_path) + suffix)
                if cand.is_file():
                    alt = cand.resolve()
                    break
        if alt is None:
            return {"config": dict(DEFAULTS), "plan": [], "list_path": str(list_path),
                    "problems": [f"List file not found: {list_path}"],
                    "config_path": None}
        p = alt
    data = parse_list_file(p)
    cfg = data["config"]
    cfg["list_file"] = str(p)
    cfg["list_dir"] = str(p.parent)
    for k, v in (overrides or {}).items():
        if v is not None and k in cfg:
            cfg[k] = v
    list_dir = p.parent
    problems = list(data["problems"])
    if not (FFMPEG_OK and FFPROBE_OK):
        lacking = [n for n, ok in (("ffmpeg", FFMPEG_OK), ("ffprobe", FFPROBE_OK)) if not ok]
        problems.append("Video tools missing: " + " and ".join(lacking)
                        + " not found on jaska (install ffmpeg or run from a shell that has it).")
        return {"config": cfg, "plan": [], "list_path": str(p), "problems": problems,
                "config_path": None}
    plan: list[dict] = []

    # resolve the art list first so bad art gives one plain line each
    art_list: list[dict] = []
    for entry in data["art"]:
        name = str(entry).strip()
        if not name:
            continue
        art = find_art(name, list_dir)
        if art is None:
            problems.append(f"Art missing: {name} (no such art title or loop file on disk)")
        else:
            art_list.append(art)

    if not data["songs"]:
        problems.append("No songs in the list (add a songs: section with one song title or MP3 path per line)")

    used_arts: set[str] = set()
    art_cursor = 0
    for i, raw in enumerate(data["songs"]):
        try:
            name, opts = _raw_song(raw, list_dir)
        except ValueError as exc:
            problems.append(f"Song entry {i + 1}: {exc}")
            continue
        if not name:
            problems.append(f"Song entry {i + 1}: empty song name")
            continue
        song = find_song(name, list_dir)
        if song is None:
            problems.append(f"Song missing: {name} (no such song title or audio file on disk)")
            continue
        audio = Path(song["audio"])
        if not audio.is_file():
            problems.append(f"Song missing: {name} (audio file gone: {audio})")
            continue
        # option overrides (title, genre, bpm, key, rating, note, start, end, art)
        for k in ("title", "genre", "note", "bpm", "key", "rating"):
            if k in opts and opts[k] not in (None, ""):
                song[k] = int(opts[k]) if k in {"bpm", "rating"} else str(opts[k])
        if opts.get("genre"):
            song["genre"] = str(opts["genre"]).upper()
        if opts.get("key"):
            song["key"] = str(opts["key"]).upper()
        try:
            full_dur = cv.media_duration(audio)
        except Exception as exc:  # noqa: BLE001
            problems.append(f"Song {song['title']}: audio file cannot be read ({type(exc).__name__})")
            continue
        start = opts.get("start")
        end = opts.get("end")
        try:
            start_f = 0.0 if start in (None, "") else float(parse_time(start))
            end_f = full_dur if end in (None, "") else float(parse_time(end))
        except ValueError as exc:
            problems.append(f"Song {song['title']}: {exc}")
            continue
        eps = 0.05
        if start_f < 0:
            problems.append(f"Song {song['title']}: start {start_f:.2f} s is before the song start")
            continue
        if end_f <= start_f + 0.5:
            problems.append(f"Song {song['title']}: end {end_f:.2f} s must be after start {start_f:.2f} s")
            continue
        if start_f > full_dur - 0.5:
            problems.append(f"Song {song['title']}: start {start_f:.2f} s is past the song end ({full_dur:.1f} s)")
            continue
        if end_f > full_dur + eps:
            end_f = round(full_dur, 3)
        # art: per-song option, else the art list by position, else auto
        art = None
        if opts.get("art") or opts.get("artwork") or opts.get("loop"):
            aname = str(opts.get("art") or opts.get("artwork") or opts.get("loop"))
            art = find_art(aname, list_dir)
            if art is None:
                problems.append(f"Art missing: {aname} (for song {song['title']})")
                continue
        elif art_list:
            # the art list is used in order for the songs that name no art
            art = dict(art_list[art_cursor % len(art_list)])
            art_cursor += 1
        else:
            art = _auto_art(song, used_arts)
            if art is None:
                problems.append(f"Art missing: no art for song {song['title']} and no gallery art on disk")
                continue
        if art is None:
            problems.append(f"Art missing: no art for song {song['title']}")
            continue
        used_arts.add(art["title"])
        accent, accent2 = ACCENTS[(len(plan)) % len(ACCENTS)]
        if _hex_rgb(opts.get("accent")):
            accent = _hex_rgb(opts.get("accent"))
        if _hex_rgb(opts.get("accent2")):
            accent2 = _hex_rgb(opts.get("accent2"))
        row = {
            "index": len(plan) + 1,
            "title": str(song["title"]),
            "list_title": _fit_text(song.get("list_title") or _initials_title(song["title"]),
                                    SB_FONT, 22, 290),
            "genre": str(song.get("genre") or "SONG").upper(),
            "note": str(song.get("note") or ""),
            "bpm": song.get("bpm"),
            "key": str(song.get("key") or ""),
            "rating": song.get("rating"),
            "audio_path": str(audio),
            "audio_name": audio.name,
            "full_seconds": round(full_dur, 3),
            "start": round(start_f, 3),
            "end": round(end_f, 3),
            "seconds": round(end_f - start_f, 3),
            "art_title": art["title"],
            "art_funny": art.get("funny") or "",
            "art_loop": str(art["loop"]) if art.get("loop") else "",
            "art_loop_src": str(art["loop"]) if art.get("loop") else str(art.get("still") or ""),
            "art_still": str(art["still"]) if art.get("still") else "",
            "accent": list(accent),
            "accent2": list(accent2),
            "audio_source": song.get("audio_name") or audio.name,
        }
        plan.append(row)

    # output paths
    title_slug = slug(cfg.get("title") or "video")
    if not cfg.get("output"):
        ext = ".m4a" if cfg.get("audio_only") else ".mp4"
        cfg["output"] = str(VIDEOS_DIR / f"{title_slug}{ext}")
    out = Path(os.path.expanduser(str(cfg["output"])))
    if not out.is_absolute():
        out = ROOT / out
    if cfg.get("audio_only") and out.suffix.lower() not in {".m4a", ".mp4", ".aac"}:
        out = out.with_suffix(".m4a")
    if not cfg.get("audio_only") and out.suffix.lower() != ".mp4":
        out = out.with_suffix(".mp4")
    cfg["output"] = str(out)
    poster = cfg.get("poster") or str(out.with_name(out.stem + "-poster.jpg"))
    poster_p = Path(os.path.expanduser(str(poster)))
    if not poster_p.is_absolute():
        poster_p = ROOT / poster_p
    cfg["poster"] = str(poster_p)
    report = cfg.get("report") or str(out.with_name(out.stem + "-report.json"))
    report_p = Path(os.path.expanduser(str(report)))
    if not report_p.is_absolute():
        report_p = ROOT / report_p
    cfg["report"] = str(report_p)
    return {"config": cfg, "plan": plan, "list_path": str(p), "problems": problems}


def summary_text(prep: dict) -> str:
    """Plain lines: the plan with songs and art, or the problems."""
    if prep["problems"]:
        return "\n".join(prep["problems"])
    cfg = prep["config"]
    plan = prep["plan"]
    total = total_duration(plan, cfg)
    lines = [f"Video plan: {cfg['title']} — {len(plan)} songs, {mmss(total)} "
             f"({'with' if cfg['intro'] else 'no'} {cfg['intro_seconds']} s intro, "
             f"{cfg['transition_s']} s cross-fade), target {cfg['target_mb']} MB, "
             f"{cfg['loudness']} LUFS / {cfg['true_peak']} dBTP"]
    for s in plan:
        rng = ""
        if s["start"] > 0.01 or s["end"] < s["full_seconds"] - 0.05:
            rng = f" [{mmss(s['start'])}–{mmss(s['end'])}]"
        rating = f"{s['rating']}/5" if s.get("rating") else "-"
        lines.append(f" {s['index']:02d} {s['title']} — {s['genre']} — {rating} — "
                     f"{s['seconds']:.1f} s{rng} — audio: {s['audio_name']} — art: {s['art_title']}")
    lines.append(f"Output: {rel(cfg['output'])} · poster: {rel(cfg['poster'])} · "
                 f"report: {rel(cfg['report'])}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# audio: per song normalize, mix master
# ---------------------------------------------------------------------------

def normalize_song(audio_path: str, out_wav: Path, start: float = 0.0, end: float | None = None,
                   target_i: float = -14.0, target_tp: float = -1.0, target_lra: float = 11.0) -> dict:
    """Two-pass EBU R128 loudnorm for one song or song part."""
    dur = (float(end) - float(start)) if end is not None else None
    clip_args = ["-ss", f"{max(0.0, float(start)):.3f}"]
    if dur is not None:
        clip_args += ["-t", f"{dur:.3f}"]
    base = f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}"
    p1 = cv.run([FFMPEG, "-hide_banner", "-nostats", *clip_args, "-i", audio_path,
                 "-af", base + ":print_format=json", "-f", "null", "-"])
    txt = p1.stderr
    j0, j1 = txt.rfind("{"), txt.rfind("}")
    meas = json.loads(txt[j0:j1 + 1])
    before = {"i": float(meas["input_i"]), "tp": float(meas["input_tp"]), "lra": float(meas["input_lra"])}
    af = (f"{base}:measured_I={meas['input_i']}:measured_TP={meas['input_tp']}:"
          f"measured_LRA={meas['input_lra']}:measured_thresh={meas['input_thresh']}:"
          f"offset={meas['target_offset']}:linear=true:print_format=json")
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run([str(FFMPEG), "-y", "-hide_banner", "-nostats", *clip_args, "-i", str(audio_path),
                           "-af", af, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)],
                          capture_output=True, text=True)
    if proc.returncode != 0 or not out_wav.is_file():
        cv.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", *clip_args, "-i", audio_path,
                "-af", base, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)])
    info = {}
    try:
        j0, j1 = proc.stderr.rfind("{"), proc.stderr.rfind("}")
        info = json.loads(proc.stderr[j0:j1 + 1])
    except Exception:  # noqa: BLE001
        pass
    after = cv.measure_levels(out_wav)
    # Fallback passes for short or odd clips: keep loudness on target and
    # true peak under the target line.
    if after["i"] is None or abs(after["i"] - target_i) > 0.7 or (after["tp"] or 0) > target_tp + 0.05:
        cv.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", *clip_args, "-i", audio_path,
                "-af", f"loudnorm=I={target_i}:TP={target_tp - 0.6}:LRA={target_lra}",
                "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)])
        after = cv.measure_levels(out_wav)
    if after["i"] is not None and after["tp"] is not None and after["tp"] > target_tp + 0.05:
        tmp = out_wav.with_name(out_wav.stem + "_lim.wav")
        cv.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(out_wav),
                "-af", f"alimiter=limit={10 ** ((target_tp - 0.2) / 20):.4f}:level=false",
                "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(tmp)])
        os.replace(tmp, out_wav)
        after = cv.measure_levels(out_wav)
    return {"before": before, "after": after,
            "normalization_type": info.get("normalization_type"),
            "target_offset": info.get("target_offset")}


def _normalize_intro(wav: Path, target_i: float, target_tp: float) -> None:
    """Bring the intro sting to the same loudness as the songs (peak-safe)."""
    try:
        lv = cv.measure_levels(wav)
        if lv["i"] is None:
            return
        delta = target_i - lv["i"]
        delta = max(-30.0, min(30.0, delta))
        tmp = wav.with_name(wav.stem + "_n.wav")
        cv.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(wav),
                "-af", f"volume={delta:.2f}dB", "-ar", "48000", "-ac", "2",
                "-c:a", "pcm_s16le", str(tmp)])
        lv2 = cv.measure_levels(tmp)
        if lv2["tp"] is not None and lv2["tp"] > target_tp - 0.5:
            cv.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(wav),
                    "-af", f"volume={delta:.2f}dB,alimiter=limit={10 ** ((target_tp - 1.0) / 20):.4f}:level=false",
                    "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(tmp)])
        os.replace(tmp, wav)
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------------------
# intro: AI ALERT in the sauna look, parameterized from the list
# ---------------------------------------------------------------------------

def build_intro(work: Path, total_songs: int, cfg: dict, intro_s: float = 5.5) -> tuple[Path, Path]:
    seq = work / "intro"
    if seq.exists():
        shutil.rmtree(seq)
    seq.mkdir(parents=True, exist_ok=True)
    total = int(round(intro_s * FPS))
    k = max(0.35, min(1.0, intro_s / 5.5))

    grad = np.zeros((H, W, 3), dtype=np.float32)
    top = np.array([22, 18, 9], dtype=np.float32)
    bot = np.array([6, 7, 11], dtype=np.float32)
    yk = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    grad[:] = top * (1 - yk) + bot * yk
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    glow = np.exp(-(((xx - W / 2) / 760) ** 2 + ((yy - 430) / 430) ** 2))
    grad += glow[:, :, None] * np.array([44, 34, 8], dtype=np.float32)
    bg = Image.fromarray(np.clip(grad, 0, 255).astype(np.uint8), "RGB").convert("RGBA")

    strip = cv._hazard_strip(W + 96, 28)
    tri = cv._make_triangle(520)
    scan = cv._scanlines(26)

    def text_layer(builder, w=W, h=200) -> Image.Image:
        lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        builder(lay)
        return lay

    def b_alert(lay):
        cv.draw_text(lay, W // 2, 26, "AI ALERT", PS_FONT, 104, cv.rgba(GOLD), align="c",
                     stroke=10, stroke_fill=cv.rgba((10, 9, 3)), shadow=(0, 0, 0, 230), shadow_off=(7, 8))

    def b_made(lay):
        cv.draw_segments(lay, W // 2, 26, [("IT IS ALL ", CREAM), ("AI", GREEN), (" MADE", CREAM)],
                         PS_FONT, 76, align="c", stroke=9, stroke_fill=cv.rgba((10, 9, 3)),
                         shadow=(0, 0, 0, 230), shadow_off=(6, 7))

    def b_all(lay):
        cv.draw_segments(lay, W // 2, 22, [("ALL OF THIS IS MADE BY ", CREAM), ("AI", GREEN),
                                           (" WITH ", CREAM), ("HUMAN INPUTS", GREEN)],
                         SB_FONT, 56, align="c", shadow=(0, 0, 0, 230), shadow_off=(4, 5))

    def b_credit(lay):
        text = str(cfg.get("intro_credit") or DEFAULTS["intro_credit"])
        size = 48
        while size > 24 and cv.text_size(text, SB_FONT, size)[0] > W - 120:
            size -= 2
        cv.draw_segments(lay, W // 2, 22, [(text, GREEN)], SB_FONT, size, align="c",
                         shadow=(0, 0, 0, 230), shadow_off=(4, 5))

    def b_bottom(lay):
        segs = [(str(cfg.get("brand") or "CTRL-V"), GOLD), ("  ///  ", MUTED),
                (str(cfg.get("tagline") or ""), CREAM), ("  ///  ", MUTED),
                (str(cfg.get("subtitle") or ""), GREEN), ("  ///  ", MUTED),
                (f"{total_songs} TRACKS", CREAM)]
        segs = [s for s in segs if s[0].strip() or s[0].strip("/ ")]
        size = 32
        while size > 18 and sum(cv.text_size(t, SB_FONT, size)[0] for t, _ in segs) > W - 80:
            size -= 2
        cv.draw_segments(lay, W // 2, 22, segs, SB_FONT, size, align="c",
                         shadow=(0, 0, 0, 230), shadow_off=(3, 3))

    l_alert = text_layer(b_alert, W, 170)
    l_made = text_layer(b_made, W, 120)
    l_all = text_layer(b_all, W, 84)
    l_credit = text_layer(b_credit, W, 80)
    l_bottom = text_layer(b_bottom, W, 70)

    wav = work / "intro.wav"
    cv.build_intro_audio(wav, seconds=intro_s)
    _normalize_intro(wav, float(cfg["loudness"]), float(cfg["true_peak"]))
    mp4 = work / "intro_raw.mp4"

    def paste_layer(frame, layer, y, alpha, scale=1.0, slide=0.0, x=None):
        if alpha <= 0.003:
            return
        img = cv.with_alpha(layer, alpha)
        if abs(scale - 1.0) > 0.002:
            img = cv.scale_img(img, scale)
        px = (W - img.width) // 2 if x is None else x
        frame.alpha_composite(img, (int(px), int(y + slide + (layer.height - img.height) / 2)))

    t_alert, t_made, t_all, t_credit, t_bottom = 0.12 * k, 0.55 * k, 0.98 * k, 1.38 * k, 1.78 * k
    for i in range(total):
        t = i / FPS
        frame = bg.copy()
        off = int(t * 70) % 48
        frame.alpha_composite(strip.crop((off, 0, off + W, 28)), (0, 0))
        frame.alpha_composite(strip.crop((off, 0, off + W, 28)), (0, H - 28))
        d = ImageDraw.Draw(frame)
        d.rectangle([0, 28, W, 31], fill=cv.rgba(GOLD))
        d.rectangle([0, H - 32, W, H - 29], fill=cv.rgba(GOLD))

        tk = cv.ease_out(min(1.0, t / (0.35 * k)))
        tri_s = 0.78 + 0.22 * tk
        if t > 1.8 * k:
            tri_s *= 1.0 + 0.035 * math.sin(2 * math.pi * (t - 1.8 * k) / (0.72 * k))
        ang = 0.0 if t < 1.8 * k else 2.4 * math.sin(2 * math.pi * (t - 1.8 * k) / (1.44 * k))
        ti = cv.scale_img(tri, tri_s)
        if abs(ang) > 0.05:
            ti = ti.rotate(ang, resample=Image.BICUBIC, expand=True)
        ti = cv.with_alpha(ti, min(1.0, t / (0.3 * k)))
        bob = 0 if t < 1.8 * k else 7 * math.sin(2 * math.pi * (t - 1.8 * k) / (1.44 * k))
        base_cy = 44 + tri.height * 0.78 / 2
        frame.alpha_composite(ti, (int((W - ti.width) // 2), int(base_cy - ti.height / 2 + bob)))

        if t >= t_alert:
            kk = min(1.0, (t - t_alert) / (0.30 * k))
            s = 1.45 + (1.0 - 1.45) * cv.ease_out(kk)
            if kk >= 1.0:
                s = 1.0 + 0.022 * math.sin(2 * math.pi * (t - 0.42 * k) / (0.72 * k))
            paste_layer(frame, l_alert, 386, min(1.0, kk * 2.4), scale=s)
        if t >= t_made:
            kk = min(1.0, (t - t_made) / (0.32 * k))
            s = 0.70 + 0.30 * cv.ease_out(kk) + 0.05 * math.sin(min(1.0, kk) * math.pi)
            paste_layer(frame, l_made, 566, min(1.0, kk * 2.4), scale=s)
        if t >= t_all:
            kk = min(1.0, (t - t_all) / (0.32 * k))
            paste_layer(frame, l_all, 690, min(1.0, kk * 2.4), slide=(1.0 - cv.ease_out(kk)) * 46)
        if t >= t_credit:
            kk = min(1.0, (t - t_credit) / (0.32 * k))
            paste_layer(frame, l_credit, 782, min(1.0, kk * 2.4), slide=(1.0 - cv.ease_out(kk)) * 46)
        if t >= t_bottom:
            kk = min(1.0, (t - t_bottom) / (0.32 * k))
            paste_layer(frame, l_bottom, 926, min(1.0, kk * 2.4), slide=(1.0 - cv.ease_out(kk)) * 24)

        frame.alpha_composite(scan, (0, 0))
        if t > 1.8 * k:
            bar_y = int(((t - 1.8 * k) * 260) % (H + 120)) - 60
            frame.alpha_composite(Image.new("RGBA", (W, 70), (110, 242, 164, 16)), (0, bar_y))
        if (i % max(1, int(27 * k))) in (8, 9):
            frame = Image.blend(frame, Image.new("RGBA", (W, H), (0, 0, 0, 255)), 0.06)
        if t >= intro_s - 0.32 * k:
            kk = min(1.0, (t - (intro_s - 0.32 * k)) / (0.28 * k))
            frame = Image.blend(frame, Image.new("RGBA", (W, H), (255, 255, 255, 255)), kk * kk)
        frame.convert("RGB").save(seq / f"f_{i:04d}.png")
    cv.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-framerate", str(FPS),
            "-i", str(seq / "f_%04d.png"), "-c:v", "libx264", "-preset", "veryfast", "-crf", "14",
            "-pix_fmt", "yuv420p", "-r", str(FPS), "-g", "60", str(mp4)])
    shutil.rmtree(seq, ignore_errors=True)
    return mp4, wav


# ---------------------------------------------------------------------------
# per-song overlays: side panel, title card, ticker, base
# ---------------------------------------------------------------------------

def _credit_lines(cfg: dict) -> list[str]:
    text = str(cfg.get("credit") or DEFAULTS["credit"])
    if len(text) <= 20:
        return [text]
    parts = text.split()
    if len(parts) >= 4:
        mid = len(parts) // 2
        if parts[mid - 1].upper() in {"OF", "AND"} or parts[mid].upper() in {"AND"}:
            mid = min(len(parts) - 1, mid)
        return [" ".join(parts[:mid]), " ".join(parts[mid:])]
    return [text]


def draw_side_overlay(song: dict, idx: int, total: int, songs: list[dict], cfg: dict) -> Image.Image:
    """RGBA layer: art frame, side info, tracklist, bottom panel, credit pill."""
    acc, acc2 = tuple(song["accent"]), tuple(song["accent2"])
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    # art glow + frame
    x0, y0, x1, y1 = ART_X, ART_Y, ART_X + ART_SIZE, ART_Y + ART_SIZE
    for grow, a in ((22, 26), (14, 44), (8, 80)):
        d.rounded_rectangle([x0 - grow, y0 - grow, x1 + grow, y1 + grow], radius=18 + grow,
                            outline=cv.rgba(acc, a), width=10)
    d.rounded_rectangle([x0 - 5, y0 - 5, x1 + 5, y1 + 5], radius=16, outline=cv.rgba((0, 0, 0), 220), width=12)
    d.rounded_rectangle([x0 - 2, y0 - 2, x1 + 2, y1 + 2], radius=14, outline=cv.rgba(acc), width=6)
    d.rounded_rectangle([x0 + 6, y0 + 6, x1 - 6, y1 - 6], radius=10, outline=cv.rgba(acc2, 90), width=2)

    # bottom panel
    d.rectangle([0, PANEL_Y, W, H], fill=cv.rgba((6, 8, 14), 244))
    d.rectangle([0, PANEL_Y, W, PANEL_Y + 4], fill=cv.rgba(acc))
    d.rectangle([0, PANEL_Y + 4, W, PANEL_Y + 6], fill=cv.rgba(acc2, 170))
    d.rectangle([0, TICKER_Y - 3, W, TICKER_Y - 2], fill=cv.rgba(acc, 90))
    d.rectangle([0, PROGRESS_Y, W, H], fill=cv.rgba((18, 24, 38), 255))

    # --- left column ---
    lx = 26
    cv.draw_text(im, lx, 150, "TRACK", SB_FONT, 22, cv.rgba(MUTED))
    cv.draw_text(im, lx, 178, f"{idx:02d} / {total:02d}", PS_FONT, 50, cv.rgba(acc),
                 shadow=(0, 0, 0, 220), shadow_off=(4, 5))
    rating = song.get("rating")
    cv.draw_text(im, lx, 268, "MASTER RATED" if rating else "RATING", SB_FONT, 22, cv.rgba(MUTED))
    cv.draw_text(im, lx, 296, f"{rating} / 5" if rating else "\u2014", PS_FONT, 66,
                 cv.rgba(GOLD if rating else MUTED), shadow=(0, 0, 0, 220), shadow_off=(5, 6))
    d.rectangle([lx, 396, 452, 398], fill=cv.rgba(acc, 150))

    cv.draw_text(im, lx, 414, "GENRE", SB_FONT, 22, cv.rgba(MUTED))
    gy = 446
    for line in cv.wrap_lines(str(song.get("genre") or "SONG"), SB_FONT, 30, 420)[:2]:
        cv.draw_text(im, lx, gy, line, SB_FONT, 30, cv.rgba(WHITE), shadow=(0, 0, 0, 200), shadow_off=(2, 3))
        gy += 34
    if song.get("note"):
        gy += 8
        for line in cv.wrap_lines(str(song["note"]), SR_FONT, 22, 420)[:2]:
            cv.draw_text(im, lx, gy, line, SR_FONT, 22, cv.rgba(acc2))
            gy += 27

    by = 650
    d.rounded_rectangle([lx, by, lx + 200, by + 104], radius=14, fill=cv.rgba((16, 20, 32), 230),
                        outline=cv.rgba(acc, 140), width=2)
    cv.draw_text(im, lx + 16, by + 14, "BPM", SB_FONT, 20, cv.rgba(MUTED))
    bpm_txt = str(song.get("bpm")) if song.get("bpm") else "\u2014"
    cv.draw_text(im, lx + 16, by + 44, bpm_txt, PS_FONT, 34, cv.rgba(WHITE))
    bx2 = lx + 220
    d.rounded_rectangle([bx2, by, bx2 + 206, by + 104], radius=14, fill=cv.rgba((16, 20, 32), 230),
                        outline=cv.rgba(acc2, 140), width=2)
    cv.draw_text(im, bx2 + 14, by + 14, "KEY", SB_FONT, 20, cv.rgba(MUTED))
    key_txt = str(song.get("key") or "\u2014")
    ksize = 26
    while ksize > 13 and cv.text_size(key_txt, PS_FONT, ksize)[0] > 176:
        ksize -= 1
    cv.draw_text(im, bx2 + 14, by + 52 + (26 - ksize) // 2, key_txt, PS_FONT, ksize, cv.rgba(WHITE))

    cv.draw_text(im, lx, 800, "ART LOOP", SB_FONT, 22, cv.rgba(MUTED))
    art_title = _fit_text(str(song["art_title"]), SB_FONT, 32, 420)
    cv.draw_text(im, lx, 830, art_title, SB_FONT, 32, cv.rgba(acc),
                 shadow=(0, 0, 0, 220), shadow_off=(3, 3))
    if song.get("art_funny"):
        cv.draw_text(im, lx, 874, _fit_text(f'"{song["art_funny"]}"', SR_FONT, 22, 420),
                     SR_FONT, 22, cv.rgba(CREAM))
    cv.draw_text(im, lx, 922, str(cfg.get("art_credit") or DEFAULTS["art_credit"]), SB_FONT, 20,
                 cv.rgba(MUTED, 190))

    # --- right column ---
    rx = 1452
    pill = [rx - 4, 24, 1908, 76]
    d.rounded_rectangle(pill, radius=12, fill=cv.rgba((6, 8, 14), 225), outline=cv.rgba(acc, 160), width=2)
    credit = str(cfg.get("credit") or DEFAULTS["credit"])
    csize = 19
    while csize > 11 and cv.text_size(credit, SB_FONT, csize)[0] > 420:
        csize -= 1
    cw, ch, cx0, cy0 = cv.text_size(credit, SB_FONT, csize)
    cv.draw_text(im, (pill[0] + pill[2]) // 2, pill[1] + (pill[3] - pill[1] - ch) // 2,
                 credit, SB_FONT, csize, cv.rgba(CREAM), align="c")

    cv.draw_text(im, rx, 112, "TRACKLIST", SB_FONT, 22, cv.rgba(MUTED))
    d.rectangle([rx, 142, 1906, 144], fill=cv.rgba(acc, 150))
    n = max(1, len(songs))
    # keep the list inside the right column for any song count
    row_h = min(36, max(20, 560 // n))
    fsize = 22 if row_h >= 32 else (20 if row_h >= 26 else 17)
    ry = 156
    for i, s in enumerate(songs, 1):
        active = (i == idx)
        title_i = _fit_text(str(s.get("list_title") or s.get("title") or ""), SB_FONT if active else SR_FONT,
                            fsize, 286 if s.get("rating") else 350)
        srating = s.get("rating")
        if active:
            d.rounded_rectangle([rx - 6, ry - 3, 1908, ry + row_h - 5], radius=9,
                                fill=cv.rgba(acc, 52), outline=cv.rgba(acc, 210), width=2)
            d.rectangle([rx - 6, ry - 3, rx - 1, ry + row_h - 5], fill=cv.rgba(acc))
            cv.draw_text(im, rx + 6, ry + max(1, (row_h - fsize - 5) // 2), f"{i:02d}", SB_FONT, fsize, cv.rgba(acc))
            cv.draw_text(im, rx + 48, ry + max(1, (row_h - fsize - 5) // 2), title_i, SB_FONT, fsize, cv.rgba(WHITE))
            if srating:
                cv.draw_text(im, 1896, ry + max(2, (row_h - fsize - 3) // 2), f"{srating}/5", SB_FONT, fsize - 2,
                             cv.rgba(GOLD), align="r")
        else:
            cv.draw_text(im, rx + 6, ry + max(1, (row_h - fsize - 5) // 2), f"{i:02d}", SB_FONT, fsize, cv.rgba(MUTED, 170))
            cv.draw_text(im, rx + 48, ry + max(1, (row_h - fsize - 5) // 2), title_i, SR_FONT, fsize, cv.rgba(MUTED, 205))
            if srating:
                cv.draw_text(im, 1896, ry + max(2, (row_h - fsize - 3) // 2), f"{srating}/5", SR_FONT, fsize - 2,
                             cv.rgba(MUTED, 150), align="r")
        ry += row_h

    ry = min(ry + 10, 790)
    d.rectangle([rx, ry, 1906, ry + 2], fill=cv.rgba(acc, 130))
    ry += 14
    words = str(cfg.get("tracks_word") or DEFAULTS["tracks_word"])
    cv.draw_text(im, rx, ry, f"{total} {words} BACK TO BACK", SB_FONT, 21, cv.rgba(CREAM))
    ry += 28
    if cfg.get("instrumental", True):
        cv.draw_text(im, rx, ry, "ALL INSTRUMENTAL", SB_FONT, 21, cv.rgba(MUTED))
        ry += 26
        cv.draw_text(im, rx, ry, "NO VOCALS", SB_FONT, 21, cv.rgba(MUTED))
        ry += 30
    cv.draw_text(im, rx, ry, "IT IS ALL AI MADE", SB_FONT, 21, cv.rgba(GREEN))
    ry += 26
    cv.draw_text(im, rx, ry, "WITH HUMAN INPUTS", SB_FONT, 21, cv.rgba(GREEN))
    ry += 38
    box_h = 68
    if ry + box_h > 972:
        ry = 972 - box_h
    d.rounded_rectangle([rx - 4, ry, 1908, ry + box_h], radius=12, fill=cv.rgba((16, 20, 32), 225),
                        outline=cv.rgba(acc2, 140), width=2)
    clines = _credit_lines(cfg)
    if len(clines) == 2:
        cv.draw_text(im, (rx + 1906) // 2, ry + 12, clines[0], SB_FONT, 20, cv.rgba(MUTED), align="c")
        cv.draw_text(im, (rx + 1906) // 2, ry + 38, clines[1], SB_FONT, 24, cv.rgba(acc2), align="c")
    else:
        cv.draw_text(im, (rx + 1906) // 2, ry + 24, clines[0], SB_FONT, 22, cv.rgba(acc2), align="c")
    return im


def build_static_base(song: dict, idx: int, total: int, songs: list[dict], cfg: dict, work: Path) -> Path:
    """One RGBA PNG: blurred dark still of the art loop + side panels/frame/bottom bar."""
    sdir = work / "songs"
    sdir.mkdir(parents=True, exist_ok=True)
    base_path = sdir / f"base_{idx:02d}.png"
    frame_png = sdir / f"loopframe_{idx:02d}.png"
    cv.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-ss", "0.4",
            "-i", song["art_loop"], "-frames:v", "1", str(frame_png)])
    art = Image.open(frame_png).convert("RGB")
    big = art.resize((W, W), Image.LANCZOS)
    top = (big.height - H) // 2
    big = big.crop((0, top, W, top + H))
    small = big.resize((480, 270), Image.BILINEAR).filter(ImageFilter.GaussianBlur(11))
    bg = small.resize((W, H), Image.BICUBIC)
    bg = ImageEnhance.Brightness(bg).enhance(0.44)
    bg = ImageEnhance.Color(bg).enhance(0.72)
    base = bg.convert("RGBA")
    d = ImageDraw.Draw(base)
    d.rectangle([ART_X, ART_Y, ART_X + ART_SIZE - 1, ART_Y + ART_SIZE - 1], fill=(0, 0, 0, 0))
    side = draw_side_overlay(song, idx, total, songs, cfg)
    base.alpha_composite(side, (0, 0))
    base.save(base_path)
    frame_png.unlink(missing_ok=True)
    return base_path


def draw_title_card(song: dict, idx: int, total: int, cfg: dict) -> Image.Image:
    """Big title card v2: title, genre, rating when known, BPM, key, art name."""
    acc, acc2 = tuple(song["accent"]), tuple(song["accent2"])
    title = str(song["title"])
    tsize = 92
    while tsize > 40 and cv.text_size(title, PS_FONT, tsize, 8)[0] > 1280:
        tsize -= 4
    tw, th, _, _ = cv.text_size(title, PS_FONT, tsize, 8)
    band_w = max(1180, min(1580, tw + 160))
    band_w = min(band_w, W - 80)
    band_h = 330
    im = Image.new("RGBA", (band_w, band_h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for grow, a in ((18, 28), (10, 60)):
        d.rounded_rectangle([-grow + 4, -grow + 4, band_w + grow - 4, band_h + grow - 4],
                            radius=34 + grow, outline=cv.rgba(acc, a), width=12)
    d.rounded_rectangle([4, 4, band_w - 4, band_h - 4], radius=30, fill=cv.rgba((8, 11, 20), 242),
                        outline=cv.rgba(acc), width=6)
    d.rounded_rectangle([14, 14, band_w - 14, band_h - 14], radius=22, outline=cv.rgba(acc2, 110), width=2)
    # accent top strip and corner squares
    d.rounded_rectangle([30, 4, band_w - 30, 12], radius=4, fill=cv.rgba(acc, 235))
    d.rounded_rectangle([30, band_h - 12, band_w - 30, band_h - 4], radius=4, fill=cv.rgba(acc2, 170))
    for cx, cy in ((28, 28), (band_w - 28, 28), (28, band_h - 28), (band_w - 28, band_h - 28)):
        d.rectangle([cx - 8, cy - 8, cx + 8, cy + 8], fill=cv.rgba(acc))
        d.rectangle([cx - 3, cy - 3, cx + 3, cy + 3], fill=cv.rgba(INK))

    cx = band_w // 2
    rating = song.get("rating")
    kicker = [("NOW PLAYING", acc), ("  ///  ", MUTED), (f"{idx:02d} / {total:02d}", CREAM),
              ("  ///  ", MUTED), (f"MASTER RATED {rating}/5" if rating else "CTRL-V ORIGINAL", GOLD)]
    cv.draw_segments(im, cx, 32, kicker, SB_FONT, 28, align="c")
    cv.draw_text(im, cx, 84, title, PS_FONT, tsize, cv.rgba(WHITE), align="c", stroke=8,
                 stroke_fill=cv.rgba(INK), shadow=cv.rgba(acc2, 230), shadow_off=(6, 7))
    gy = 84 + th + 24
    cv.draw_text(im, cx, gy, _fit_text(str(song["genre"]), SB_FONT, 38, band_w - 120), SB_FONT, 38,
                 cv.rgba(acc), align="c", shadow=(0, 0, 0, 220), shadow_off=(3, 4))
    # underline bars
    uy = gy + 52
    d.rectangle([cx - 190, uy, cx - 10, uy + 5], fill=cv.rgba(acc))
    d.rectangle([cx + 10, uy, cx + 190, uy + 5], fill=cv.rgba(acc2))
    d.rectangle([cx - 6, uy - 3, cx + 6, uy + 8], fill=cv.rgba(GOLD))
    bits = []
    if song.get("bpm"):
        bits.append(f"{song['bpm']} BPM")
    if song.get("key"):
        bits.append(str(song["key"]))
    bits.append(f"ART: {song['art_title']}")
    line4 = "  \u00b7  ".join(bits)
    cv.draw_text(im, cx, band_h - 56, _fit_text(line4, SR_FONT, 26, band_w - 90), SR_FONT, 26,
                 cv.rgba(CREAM), align="c")
    return im


def _brighten_band(card: Image.Image, sx: int, bw: int = 210, factor: float = 1.85) -> Image.Image:
    out = card.copy()
    x0 = max(0, sx)
    x1 = min(card.width, sx + bw)
    if x1 <= x0:
        return out
    band = card.crop((x0, 0, x1, card.height))
    rgb = ImageEnhance.Brightness(band.convert("RGB")).enhance(factor)
    band = Image.merge("RGBA", (*rgb.split(), band.getchannel("A")))
    out.alpha_composite(band, (x0, 0))
    return out


def build_title_anim(song: dict, idx: int, total: int, cfg: dict, work: Path) -> Path:
    """Animated title card v2: pop-in slide, light sweep, breathing hold, slide-up fade."""
    tdir = work / "titles"
    tdir.mkdir(parents=True, exist_ok=True)
    mov = tdir / f"title_{idx:02d}.mov"
    card = draw_title_card(song, idx, total, cfg)
    frames = int(round(TITLE_S * FPS))
    top_pad = 20
    canvas_h = card.height + top_pad * 2 + 48
    base_x = (W - card.width) // 2
    base_y = top_pad + 24
    buf = tdir / f"seq_{idx:02d}"
    if buf.exists():
        shutil.rmtree(buf)
    buf.mkdir(parents=True)
    for i in range(frames):
        t = i / FPS
        frame = Image.new("RGBA", (W, canvas_h), (0, 0, 0, 0))
        # entrance: slide in from the left with a small pop
        e = cv.ease_out(min(1.0, t / 0.62))
        slide = 460.0 * (1.0 - e)
        scale = 1.0 - 0.14 * (1.0 - e)
        alpha = min(1.0, max(0.0, t / 0.24))
        # hold: gentle breathing
        if t > 0.62:
            scale *= 1.0 + 0.010 * math.sin(2 * math.pi * (t - 0.62) / 1.9)
        # exit: slide up and fade
        exit_k = min(1.0, max(0.0, (TITLE_S - t) / 0.85))
        lift = (1.0 - exit_k) * 44.0
        alpha *= exit_k
        if alpha <= 0.004:
            frame.save(buf / f"f_{i:03d}.png")
            continue
        img = card
        # light sweep across the card during the first second
        if 0.26 <= t <= 0.90:
            k = (t - 0.26) / 0.64
            sx = int(-240 + (card.width + 480) * k)
            img = _brighten_band(img, sx)
        if abs(scale - 1.0) > 0.003:
            img = cv.scale_img(img, scale)
        img = cv.with_alpha(img, alpha)
        x = base_x - int(round(slide)) + (card.width - img.width) // 2
        y = base_y + (card.height - img.height) // 2 - int(round(lift))
        # clip when sliding in or out of the frame
        if x < 0:
            img = img.crop((-x, 0, img.width, img.height))
            x = 0
        if x + img.width > W:
            img = img.crop((0, 0, W - x, img.height))
        if img.width > 0 and img.height > 0:
            frame.alpha_composite(img, (int(x), max(0, int(y))))
        frame.save(buf / f"f_{i:03d}.png")
    cv.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-framerate", str(FPS),
            "-i", str(buf / "f_%03d.png"), "-c:v", "qtrle", "-pix_fmt", "argb", str(mov)])
    shutil.rmtree(buf, ignore_errors=True)
    return mov


def build_ticker(song: dict, idx: int, total: int, cfg: dict, path: Path) -> int:
    """Scrolling ticker strip PNG (two copies side by side). Returns tile width."""
    acc, acc2 = tuple(song["accent"]), tuple(song["accent2"])
    size = 26
    sep = "  ///  "
    credit = str(cfg.get("credit") or DEFAULTS["credit"])
    items: list[tuple[str, tuple]] = [
        (f"NOW PLAYING: {song['title']}", CREAM), (sep, acc),
        (str(song["genre"]), acc2), (sep, acc),
    ]
    if song.get("rating"):
        items += [(f"MASTER RATED {song['rating']}/5", GOLD), (sep, acc)]
    items += [
        (f"TRACK {idx:02d}/{total:02d}", CREAM), (sep, acc),
    ]
    if song.get("art_funny"):
        items += [(f"ART LOOP: {song['art_title']} - {song['art_funny']}", acc2), (sep, acc)]
    else:
        items += [(f"ART LOOP: {song['art_title']}", acc2), (sep, acc)]
    items += [(str(cfg.get("brand") or "CTRL-V"), GOLD), (sep, acc), (credit, CREAM), (sep, acc)]
    if cfg.get("instrumental", True):
        items += [("IT IS ALL AI MADE - ALL INSTRUMENTAL - NO VOCALS", GREEN), (sep, acc)]
    else:
        items += [("IT IS ALL AI MADE - WITH HUMAN INPUTS", GREEN), (sep, acc)]

    def cycle_width(seq):
        return sum(cv.text_size(t, PS_FONT, size)[0] for t, _ in seq)

    cycle = list(items)
    while cycle_width(cycle) < 2100:
        cycle = cycle + list(items)
    tile = max(2100, cycle_width(cycle))
    tile_im = Image.new("RGBA", (tile, TICKER_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile_im)
    x = 0
    f = cv.font(PS_FONT, size)
    for txt, col in cycle:
        _, h, xo, yo = cv.text_size(txt, PS_FONT, size, 3)
        d.text((x - xo + 2, 9 - yo + 2), txt, font=f, fill=(0, 0, 0, 210), stroke_width=3,
               stroke_fill=(0, 0, 0, 210))
        d.text((x - xo, 9 - yo), txt, font=f, fill=cv.rgba(col), stroke_width=3, stroke_fill=cv.rgba(INK))
        x += cv.text_size(txt, PS_FONT, size)[0]
    strip = Image.new("RGBA", (tile * 2, TICKER_H), (0, 0, 0, 0))
    strip.alpha_composite(tile_im, (0, 0))
    strip.alpha_composite(tile_im, (tile, 0))
    strip.save(path)
    return tile


def build_progress_bar(song: dict, path: Path) -> None:
    acc, acc2 = tuple(song["accent"]), tuple(song["accent2"])
    im = Image.new("RGBA", (W, 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 4], fill=cv.rgba(acc, 255))
    d.rectangle([W - 90, 0, W, 4], fill=cv.rgba(acc2, 255))
    im.save(path)


# ---------------------------------------------------------------------------
# per-song video render
# ---------------------------------------------------------------------------

def render_song_video(song: dict, songs: list[dict], cfg: dict, work: Path,
                      total_video: float, threads: int = 4) -> Path:
    """Render one song segment (video only) to a high-quality intermediate."""
    crf = int(cfg.get("raw_crf") or 16)
    preset = str(cfg.get("raw_preset") or "veryfast")
    idx = song["index"]
    total = len(songs)
    sdir = work / "songs"
    sdir.mkdir(parents=True, exist_ok=True)
    tag = f"{idx:02d}"
    base_png = sdir / f"base_{tag}.png"
    if not base_png.exists():
        build_static_base(song, idx, total, songs, cfg, work)
    title_mov = work / "titles" / f"title_{tag}.mov"
    if not title_mov.exists():
        build_title_anim(song, idx, total, cfg, work)
    ticker_png = sdir / f"ticker_{tag}.png"
    tile_w = build_ticker(song, idx, total, cfg, ticker_png)
    progress_png = sdir / f"progress_{tag}.png"
    build_progress_bar(song, progress_png)
    out = sdir / f"song_{tag}.mp4"
    dur = song["seconds"]
    acc, acc2 = tuple(song["accent"]), tuple(song["accent2"])
    col1 = "0x%02x%02x%02x" % acc
    col2 = "0x%02x%02x%02x" % acc2
    ctrlv = work / "ctrlv_loop.mov"
    tl = float(song.get("tl_start") or 0.0)
    tot = max(1.0, float(total_video))

    fc = (
        "color=c=black:s=1920x1080:r=30[canvas];"
        # gentle drifting zoom inside the art square: 5% larger source, slow
        # sine roam, no distortion (always 1:1 and inside the frame)
        "[1:v]fps=30,scale=1008:1008:flags=lanczos,"
        "crop=960:960:x='(iw-960)/2+sin(t*0.55)*18':y='(ih-960)/2+cos(t*0.41)*14',"
        "scale=960:960:flags=lanczos[fg];"
        "[canvas][fg]overlay=480:12[c1];"
        "[c1][0:v]overlay=0:0:format=auto[c2];"
        f"[4:a]showfreqs=s=1920x{VIS_H}:mode=bar:ascale=sqrt:fscale=log:win_size=2048:"
        f"colors={col1}|{col2}:rate=30,format=rgba,colorkey=0x000000:similarity=0.12:blend=0.06[vis];"
        f"[c2][vis]overlay=0:{VIS_Y}[b2];"
        f"[b2][3:v]overlay=x='-mod(t*{TICKER_SPEED},{tile_w})':y={TICKER_Y}[b3];"
        f"[b3][2:v]overlay=0:336:enable='lt(t,{TITLE_S})':eof_action=pass[t1];"
        "[t1][5:v]overlay=8:12:format=auto[t2];"
        f"[t2][6:v]overlay=x='W*((t+{tl:.3f})/{tot:.3f})-W':y={PROGRESS_Y}:format=auto,"
        "fps=30[outv]"
    )
    cmd = [
        FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(base_png),
        "-stream_loop", "-1", "-i", song["art_loop"],
        "-i", str(title_mov),
        "-i", str(ticker_png),
        "-i", str(song["norm_wav"]),
        "-stream_loop", "-1", "-i", str(ctrlv),
        "-i", str(progress_png),
        "-filter_complex", fc, "-map", "[outv]",
        "-t", f"{dur:.3f}", "-an",
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-r", str(FPS), "-g", "60", "-threads", str(threads),
        "-movflags", "+faststart", str(out),
    ]
    cv.run(cmd)
    return out


# ---------------------------------------------------------------------------
# transitions: xfade chain (video) and acrossfade chain (audio)
# ---------------------------------------------------------------------------

def _chain_filter(n: int, kind: str, durs: list[float], dur: float) -> tuple[str, list[float]]:
    """Build a linear xfade / acrossfade chain over n inputs. Returns (graph, offsets)."""
    if kind == "video":
        if n == 1:
            return "[0:v]fps=30,format=yuv420p[vout]", []
        parts = []
        offsets = []
        prev = "0:v"
        acc = 0.0
        for i in range(1, n):
            acc += durs[i - 1]
            off = acc - dur * i
            offsets.append(round(off, 4))
            label = "vout" if i == n - 1 else f"vx{i}"
            parts.append(f"[{prev}][{i}:v]xfade=transition=fade:duration={dur:.3f}:offset={off:.4f}"
                         + (",fps=30,format=yuv420p" if i == n - 1 else "") + f"[{label}]")
            prev = label
        return ";".join(parts), offsets
    parts = []
    prev = "0:a"
    for i in range(1, n):
        label = "aout" if i == n - 1 else f"ax{i}"
        parts.append(f"[{prev}][{i}:a]acrossfade=d={dur:.3f}:c1=tri:c2=tri[{label}]")
        prev = label
    return ";".join(parts), []


def build_video_all(parts: list[Path], durs: list[float], trans: float, work: Path) -> Path:
    out = work / "video_all.mp4"
    if len(parts) == 1:
        shutil.copyfile(parts[0], out)
        return out
    graph, _ = _chain_filter(len(parts), "video", durs, trans)
    cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error"]
    for p in parts:
        cmd += ["-i", str(p)]
    cmd += ["-filter_complex", graph, "-map", "[vout]", "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "12", "-pix_fmt", "yuv420p",
            "-r", str(FPS), "-g", "60", str(out)]
    cv.run(cmd)
    return out


def build_audio_all(parts: list[Path], trans: float, work: Path) -> Path:
    out = work / "audio_all.wav"
    if len(parts) == 1:
        shutil.copyfile(parts[0], out)
        return out
    graph, _ = _chain_filter(len(parts), "audio", [], trans)
    cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error"]
    for p in parts:
        cmd += ["-i", str(p)]
    cmd += ["-filter_complex", graph, "-map", "[aout]", "-ar", "48000", "-ac", "2",
            "-c:a", "pcm_s16le", str(out)]
    cv.run(cmd)
    return out


# ---------------------------------------------------------------------------
# checks: faststart, silence, format
# ---------------------------------------------------------------------------

def faststart_ok(path: Path) -> bool:
    """True when the moov atom sits before mdat (streams start at once)."""
    try:
        with open(path, "rb") as fh:
            size_file = path.stat().st_size
            pos = 0
            moov = mdat = None
            while pos + 8 <= size_file:
                fh.seek(pos)
                head = fh.read(16)
                if len(head) < 8:
                    break
                box_size = int.from_bytes(head[0:4], "big")
                box_type = head[4:8]
                header = 8
                if box_size == 1:
                    if len(head) < 16:
                        break
                    box_size = int.from_bytes(head[8:16], "big")
                    header = 16
                elif box_size == 0:
                    box_size = size_file - pos
                if box_size < header:
                    break
                if box_type == b"moov" and moov is None:
                    moov = pos
                if box_type == b"mdat" and mdat is None:
                    mdat = pos
                pos += box_size
            return moov is not None and mdat is not None and moov < mdat
    except OSError:
        return False


def long_silences(path: Path, noise: str = "-50dB", d: float = 2.0) -> list[dict]:
    """Real silence gaps over d seconds under -50 dB, from ffmpeg silencedetect."""
    proc = subprocess.run([str(FFMPEG), "-hide_banner", "-nostats", "-i", str(path),
                           "-af", f"silencedetect=noise={noise}:d={d}", "-f", "null", "-"],
                          capture_output=True, text=True)
    gaps = []
    start = None
    for line in proc.stderr.splitlines():
        m = re.search(r"silence_start:\s*(-?[\d.]+)", line)
        if m:
            start = float(m.group(1))
        m = re.search(r"silence_end:\s*(-?[\d.]+)\s*\|\s*silence_duration:\s*([\d.]+)", line)
        if m and start is not None:
            gaps.append({"start": round(max(0.0, start), 2), "end": round(float(m.group(1)), 2),
                         "seconds": round(float(m.group(2)), 2)})
            start = None
    if start is not None:
        gaps.append({"start": round(max(0.0, start), 2), "end": None, "seconds": None})
    return gaps


def probe_media(path: Path) -> dict:
    return json.loads(cv.run([FFPROBE, "-v", "error", "-show_entries",
                              "format=duration,size,bit_rate,format_name:stream=codec_name,codec_type,width,height,"
                              "r_frame_rate,pix_fmt,sample_rate,channels,bit_rate,profile",
                              "-of", "json", str(path)]).stdout)


# ---------------------------------------------------------------------------
# frame sheet, preview, poster
# ---------------------------------------------------------------------------

def make_frame_sheet(video: Path, times: list[tuple[str, float]], out_jpg: Path,
                     cols: int = 4, thumb_w: int = 480) -> Path:
    """Contact sheet: one labelled thumbnail per (label, time) for a quick look."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="slave-video-sheet-", dir="/tmp"))
    thumbs: list[tuple[str, Image.Image]] = []
    try:
        for i, (label, when) in enumerate(times):
            png = tmp_dir / f"f_{i:02d}.png"
            cv.extract_frame(video, when, png)
            if not png.is_file():
                continue
            im = Image.open(png).convert("RGB")
            im = im.resize((thumb_w, int(round(thumb_w * im.height / im.width))), Image.LANCZOS)
            thumbs.append((label, im))
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    if not thumbs:
        return out_jpg
    th = thumbs[0][1].height
    label_h = 26
    rows = math.ceil(len(thumbs) / cols)
    pad = 8
    sheet = Image.new("RGB", (cols * thumb_w + (cols + 1) * pad,
                              rows * (th + label_h) + (rows + 1) * pad), (8, 11, 20))
    d = ImageDraw.Draw(sheet)
    f = cv.font(SB_FONT, 14)
    for i, (label, im) in enumerate(thumbs):
        r, c = divmod(i, cols)
        x = pad + c * (thumb_w + pad)
        y = pad + r * (th + label_h + pad)
        sheet.paste(im, (x, y))
        d.text((x + 2, y + th + 6), label[:52], font=f, fill=(238, 241, 247))
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_jpg, quality=88, optimize=True)
    return out_jpg


def make_preview(video: Path, out: Path, width: int = 640) -> Path:
    cv.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(video),
            "-vf", f"scale={width}:-2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "33",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart", str(out)])
    return out


# ---------------------------------------------------------------------------
# the main build
# ---------------------------------------------------------------------------

def build_checks(out: Path, probe: dict, final_levels: dict, plan_s: float, target_mb: float,
                 audio_only: bool, levels: list[dict], target_i: float, target_tp: float) -> dict:
    """All output checks from measured facts. target_mb is MB like the GitHub
    file limit (MiB = 1,048,576 bytes)."""
    streams = probe.get("streams") or []
    vstream = next((s for s in streams if s.get("codec_type") == "video"), None)
    astream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    dur_real = float((probe.get("format") or {}).get("duration") or 0.0)
    size_bytes = out.stat().st_size
    checks: dict[str, dict] = {}
    if audio_only:
        fmt_ok = bool(astream and astream.get("codec_name") == "aac"
                      and int(astream.get("sample_rate") or 0) == 48000
                      and int(astream.get("channels") or 0) == 2 and vstream is None)
        checks["format"] = {"ok": fmt_ok, "value": "aac 48000 Hz stereo, no video" if fmt_ok
                            else f"streams: {streams}"}
    else:
        fmt_ok = bool(vstream and vstream.get("codec_name") == "h264"
                      and int(vstream.get("width") or 0) == 1920 and int(vstream.get("height") or 0) == 1080
                      and str(vstream.get("r_frame_rate") or "") == "30/1"
                      and vstream.get("pix_fmt") == "yuv420p"
                      and astream and astream.get("codec_name") == "aac"
                      and int(astream.get("sample_rate") or 0) == 48000
                      and int(astream.get("channels") or 0) == 2)
        checks["format"] = {"ok": fmt_ok, "value": "h264 1920x1080 30 fps yuv420p + aac 48000 Hz stereo"
                            if fmt_ok else f"streams: {[(s.get('codec_type'), s.get('codec_name')) for s in streams]}"}
        fs_ok = faststart_ok(out)
        checks["faststart"] = {"ok": fs_ok, "value": "moov before mdat" if fs_ok else "moov atom is not first"}
    dur_ok = abs(dur_real - plan_s) <= 0.6
    checks["duration"] = {"ok": dur_ok, "value": f"{dur_real:.2f} s (plan {plan_s:.2f} s)"}
    if target_mb > 0:
        size_ok = size_bytes <= target_mb * 1048576
        checks["size"] = {"ok": size_ok,
                          "value": f"{size_bytes / 1048576:.2f} MB ({size_bytes / 1e6:.1f} MB decimal, "
                                   f"target {target_mb} MB)"}
    loud_ok = final_levels.get("i") is not None and abs(final_levels["i"] - target_i) <= 1.0
    checks["loudness"] = {"ok": loud_ok, "value": f"{final_levels.get('i')} LUFS (target {target_i})"}
    tp_ok = final_levels.get("tp") is not None and final_levels["tp"] <= target_tp + 0.05
    checks["true_peak"] = {"ok": tp_ok, "value": f"{final_levels.get('tp')} dBTP (max {target_tp})"}
    gaps = long_silences(out)
    checks["silence"] = {"ok": not gaps, "value": f"{len(gaps)} gaps over 2.0 s under -50 dB"}
    song_levels_ok = True
    worst = []
    for info in levels:
        after = info.get("after") or info.get("levels_after") or {}
        ai = after.get("i")
        atp = after.get("tp")
        if ai is None or abs(ai - target_i) > 1.2 or (atp is not None and atp > 0.0):
            song_levels_ok = False
            worst.append(f"{info.get('title')} {ai} LUFS/{atp} dBTP")
    checks["song_levels"] = {"ok": song_levels_ok,
                             "value": "all songs near target, true peak under 0 dBTP" if song_levels_ok
                             else "off: " + ", ".join(worst[:3])}
    return checks


def verify_output(report_path: str | Path, log=None) -> dict:
    """Re-measure an existing output and refresh the checks in its report."""
    if log is None:
        log = _log_line
    p = Path(report_path)
    if not p.is_file():
        raise FileNotFoundError(f"report not found: {p}")
    report = json.loads(p.read_text(encoding="utf-8"))
    out = Path(report["output"])
    if not out.is_file():
        raise FileNotFoundError(f"output video not found: {out}")
    settings = report.get("settings") or {}
    levels_rep = report.get("levels") or {}
    target_i = levels_rep.get("loudness_target")
    if target_i is None:
        target_i = settings.get("loudness_target")
    target_tp = levels_rep.get("true_peak_target")
    if target_tp is None:
        target_tp = settings.get("true_peak_target")
    target_i = float(-14.0 if target_i is None else target_i)
    target_tp = float(-1.0 if target_tp is None else target_tp)
    target_mb = float(report.get("target_mb") or 0)
    plan_s = report.get("plan_seconds")
    if plan_s is None:
        parts = [float(s.get("seconds") or 0.0) for s in (report.get("songs") or [])]
        if settings.get("intro"):
            parts.insert(0, float(settings.get("intro_seconds") or 5.5))
        trans = float(settings.get("transition_s") or 0.0)
        if len(parts) > 1:
            trans = min(trans, max(0.0, min(parts) - 0.2))
        else:
            trans = 0.0
        plan_s = sum(parts) - trans * max(0, len(parts) - 1)
    plan_s = float(plan_s)
    audio_only = bool(report.get("audio_only"))
    log(f"Verify {out.name}: measuring...")
    final_levels = cv.measure_levels(out)
    probe = probe_media(out)
    checks = build_checks(out, probe, final_levels, plan_s, target_mb, audio_only,
                          report.get("songs") or [], target_i, target_tp)
    report["size_bytes"] = out.stat().st_size
    report["size_mb"] = round(report["size_bytes"] / 1e6, 2)
    report["size_mib"] = round(report["size_bytes"] / 1048576, 2)
    report["duration_s"] = round(float((probe.get("format") or {}).get("duration") or 0.0), 3)
    report["probe"] = probe
    levels = report.get("levels")
    if not isinstance(levels, dict):
        levels = {}
        report["levels"] = levels
    levels["final"] = final_levels
    report["checks"] = checks
    report["checks_passed"] = sum(1 for c in checks.values() if c["ok"])
    report["checks_total"] = len(checks)
    report["ok"] = report["checks_passed"] == report["checks_total"]
    report["verified_at"] = dt.datetime.now().isoformat(timespec="seconds")
    p.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def _log_line(msg: str) -> None:
    print(msg, flush=True)


def make_movie_file(list_path: str | Path, overrides: dict | None = None, log=_log_line) -> dict:
    """Build the video from a list file. Returns the report (always a dict)."""
    t0 = time.time()
    prep = prepare(list_path, overrides)
    cfg = prep["config"]
    if prep["problems"]:
        return {"ok": False, "problems": list(prep["problems"]), "error": "; ".join(prep["problems"])[:400]}
    plan = prep["plan"]
    total = len(plan)
    out = Path(cfg["output"])
    out.parent.mkdir(parents=True, exist_ok=True)
    target_mb = float(cfg.get("target_mb") or 0)
    audio_only = bool(cfg.get("audio_only"))
    target_i, target_tp, target_lra = float(cfg["loudness"]), float(cfg["true_peak"]), float(cfg["lra"])

    explicit_work = str(cfg.get("work") or "").strip()
    if explicit_work:
        work = Path(os.path.expanduser(explicit_work))
        if not work.is_absolute():
            work = ROOT / work
    else:
        work = Path(tempfile.mkdtemp(prefix=f"slave-video-{slug(cfg['title'])}-", dir="/tmp"))
    work.mkdir(parents=True, exist_ok=True)
    keep_work = bool(cfg.get("keep_work")) or bool(explicit_work)
    log(f"Video build started: {cfg['title']} — {total} songs, list {prep['list_path']}, work {work}")

    try:
        # 1) art loops on disk (still art gets a real loop made from the PNG)
        for s in plan:
            loop = Path(s["art_loop"]) if s["art_loop"] else None
            if loop is None or not loop.is_file():
                still = Path(s["art_still"]) if s["art_still"] else None
                if still is None or not still.is_file():
                    raise FileNotFoundError(f"art loop and still missing for {s['art_title']}")
                lo_dir = work / "loops"
                lo_dir.mkdir(parents=True, exist_ok=True)
                loop = lo_dir / f"{slug(s['art_title'])}.mp4"
                cv.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-loop", "1",
                        "-framerate", "30", "-t", "8", "-i", str(still), "-vf",
                        "scale=900:900:flags=lanczos,format=yuv420p", "-c:v", "libx264",
                        "-preset", "veryfast", "-crf", "16", "-r", "30", "-g", "30", str(loop)])
            s["art_loop"] = str(loop)

        # 2) audio: per-song two-pass loudnorm to the one loudness setting
        log("Audio normalization (two-pass loudnorm per song)...")
        adir = work / "audio"
        adir.mkdir(parents=True, exist_ok=True)
        levels = []
        for s in plan:
            wav = adir / f"{s['index']:02d}.wav"
            info = normalize_song(s["audio_path"], wav, s["start"], s["end"],
                                  target_i, target_tp, target_lra)
            s["norm_wav"] = str(wav)
            s["seconds"] = round(cv.media_duration(wav), 3)
            info.update({"index": s["index"], "title": s["title"], "seconds": s["seconds"],
                         "start_s": s["start"], "end_s": s["end"], "file": s["audio_name"]})
            levels.append(info)
            log(f"  audio {s['index']:02d} {s['title']}: {info['before']['i']:.1f} -> "
                f"{info['after']['i']:.1f} LUFS, TP {info['before']['tp']:.1f} -> {info['after']['tp']:.1f} dBTP")

        # 3) intro
        intro_on = bool(cfg.get("intro"))
        intro_s = float(cfg.get("intro_seconds") or 5.5)
        parts_dur: list[float] = []
        audio_parts: list[Path] = []
        video_parts: list[Path] = []
        if intro_on:
            if not (work / "ctrlv_loop.mov").exists():
                log("Building CTRL-V logo animation...")
                cv.build_ctrlv_loop(work)
            log(f"Building AI ALERT intro ({intro_s:.1f} s)...")
            intro_mp4, intro_wav = build_intro(work, total, cfg, intro_s)
            parts_dur.append(intro_s)
            audio_parts.append(intro_wav)
            video_parts.append(intro_mp4)
        audio_parts += [Path(s["norm_wav"]) for s in plan]
        parts_dur += [s["seconds"] for s in plan]

        n_parts = len(parts_dur)
        trans = max(0.0, float(cfg.get("transition_s") or 0.0))
        if n_parts > 1:
            trans = min(trans, max(0.0, min(parts_dur) - 0.2))
        else:
            trans = 0.0
        # timeline: with cross-fades each song starts overlapping the previous
        # tail by `trans` seconds (song 1 overlaps the intro tail the same way)
        tl = (intro_s - trans) if intro_on else 0.0
        for s in plan:
            s["tl_start"] = round(max(0.0, tl), 3)
            tl += s["seconds"] - trans
        total_est = sum(parts_dur) - trans * max(0, n_parts - 1)

        # 4) per-song video segments (or audio only)
        if not audio_only:
            if not (work / "ctrlv_loop.mov").exists():
                log("Building CTRL-V logo animation...")
                cv.build_ctrlv_loop(work)
            jobs = max(1, int(cfg.get("jobs") or 2))
            log(f"Rendering {total} song segments (raw crf {cfg['raw_crf']}, preset {cfg['raw_preset']}, {jobs} jobs)...")
            with ThreadPoolExecutor(max_workers=jobs) as pool:
                futs = {}
                threads = max(2, 8 // jobs)
                for s in plan:
                    futs[pool.submit(render_song_video, s, plan, cfg, work, total_est, threads)] = s
                for fut in futs:
                    seg = fut.result()
                    log(f"  done {seg.name}: {seg.stat().st_size / 1e6:.1f} MB  ({time.time() - t0:.0f}s)")
            video_parts += [work / "songs" / f"song_{s['index']:02d}.mp4" for s in plan]

        # 5) join with clean cross-fade transitions (video xfade + audio acrossfade)
        if trans > 0 and n_parts > 1:
            log(f"Joining {n_parts} parts with {trans:.2f} s cross-fade transitions...")
        audio_all = build_audio_all(audio_parts, trans, work)
        if not audio_only:
            video_all = build_video_all(video_parts, parts_dur, trans, work)
        total_dur = cv.media_duration(audio_all)
        log(f"Total length {total_dur:.2f} s ({mmss(total_dur)}); plan {total_est:.2f} s ({time.time() - t0:.0f}s)")

        # 6) mix master: one dynamic loudnorm pass + AAC true-peak pre-check
        mix_before = cv.measure_levels(audio_all)
        audio_mix = work / "audio_mix.wav"
        precheck = work / "audio_precheck.m4a"
        tp_target = None
        mix_limited: dict = {}
        enc_check: dict = {}
        # coarse steps: each candidate costs two full-length audio passes, and
        # any stop under the true-peak target is fine (around -2 dBTP)
        cands = (target_tp - 1.5, target_tp - 2.5, target_tp - 3.5, target_tp - 4.5, target_tp - 5.0)
        for cand in cands:
            cv.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(audio_all),
                    "-af", f"loudnorm=I={target_i}:TP={cand}:LRA={target_lra}",
                    "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(audio_mix)])
            cv.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(audio_mix),
                    "-c:a", "aac", "-b:a", f"{int(cfg['audio_bitrate'])}k", "-ar", "48000", "-ac", "2",
                    str(precheck)])
            mix_limited = cv.measure_levels(audio_mix)
            enc_check = cv.measure_levels(precheck)
            tp_target = cand
            log(f"  audio pre-check (loudnorm TP {cand}): wav I {mix_limited['i']} TP {mix_limited['tp']} "
                f"-> AAC I {enc_check['i']} TP {enc_check['tp']}")
            if enc_check["tp"] <= target_tp + 0.0 and abs(enc_check["i"] - target_i) <= 0.7:
                break

        abr = int(cfg["audio_bitrate"])
        aac = ["-c:a", "aac", "-b:a", f"{abr}k", "-ar", "48000", "-ac", "2",
               "-movflags", "+faststart", "-shortest", "-t", f"{total_dur:.3f}"]
        video_kbps = None
        if audio_only:
            log("Audio-only export (AAC)...")
            cv.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(audio_mix)]
                   + aac + [str(out)])
        else:
            # target is in MB like GitHub's 100 MB file limit (MiB = 1,048,576
            # bytes); a 3% safety margin keeps the 2-pass VBR result under it
            budget_bytes = target_mb * 1048576 * 0.97 if target_mb > 0 else 0
            common_v = ["-c:v", "libx264", "-preset", str(cfg["final_preset"]), "-pix_fmt", "yuv420p",
                        "-r", str(FPS), "-g", "150", "-profile:v", "high", "-level", "4.1"]
            if budget_bytes <= 0:
                crf_final = int(cfg["raw_crf"]) + 8
                log(f"Final single-pass encode (crf {crf_final}, preset {cfg['final_preset']})...")
                cv.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(video_all),
                        "-i", str(audio_mix), "-map", "0:v:0", "-map", "1:a:0"] + common_v +
                       ["-crf", str(crf_final)] + aac + [str(out)])
            else:
                audio_bytes = abr * 1000 / 8 * total_dur + 60000
                video_kbps = int(max(120, (budget_bytes - audio_bytes) * 8 / total_dur / 1000))
                passlog = work / "x264_2pass"
                rate = ["-b:v", f"{video_kbps}k", "-maxrate", f"{int(video_kbps * 1.6)}k",
                        "-bufsize", f"{int(video_kbps * 3.0)}k"]
                log(f"Final two-pass encode: {video_kbps} kbps video + {abr} kbps AAC, "
                    f"{total_dur:.1f} s, target {target_mb} MB")
                cv.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(video_all)] + common_v +
                       rate + ["-pass", "1", "-passlogfile", str(passlog), "-an", "-f", "null", "/dev/null"])
                log(f"  pass 1 done ({time.time() - t0:.0f}s)")
                cv.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(video_all),
                        "-i", str(audio_mix), "-map", "0:v:0", "-map", "1:a:0"] + common_v + rate +
                       ["-pass", "2", "-passlogfile", str(passlog)] + aac + [str(out)])
                log(f"  pass 2 done ({time.time() - t0:.0f}s)")

        # 7) measure, checks, poster, preview, frame sheet, report
        final_levels = cv.measure_levels(out)
        probe = probe_media(out)
        dur_real = float((probe.get("format") or {}).get("duration") or 0.0)
        size_bytes = out.stat().st_size
        checks = build_checks(out, probe, final_levels, total_dur, target_mb, audio_only,
                              levels, target_i, target_tp)
        checks_passed = sum(1 for c in checks.values() if c["ok"])
        report_path = Path(cfg["report"])
        report_path.parent.mkdir(parents=True, exist_ok=True)
        poster_out = None
        preview_out = None
        sheet_out = None
        if not audio_only:
            poster_path = Path(cfg["poster"])
            # poster: the first title card when it exists, else a real frame
            # from inside a very short video
            desired = (intro_s + 2.9) if intro_on else 2.9
            poster_when = desired if dur_real > desired + 0.4 else max(0.05, dur_real * 0.45)
            cv.build_poster(out, min(poster_when, max(0.05, dur_real - 0.2)), poster_path)
            poster_out = str(poster_path)
            if cfg.get("preview"):
                preview_path = out.with_name(out.stem + "-preview.mp4")
                log("Making small preview MP4...")
                make_preview(out, preview_path)
                preview_out = str(preview_path)
            if cfg.get("frame_sheet"):
                sheet_path = out.with_name(out.stem + "-frames.jpg")
                times: list[tuple[str, float]] = []
                if intro_on:
                    times.append(("INTRO", min(2.4, intro_s * 0.6)))
                for s in plan:
                    st = s["tl_start"]
                    times.append((f"{s['index']:02d} {s['title']} - title", st + min(2.8, s["seconds"] * 0.45)))
                    times.append((f"{s['index']:02d} {s['title']} - mid", st + s["seconds"] * 0.65))
                make_frame_sheet(out, times, sheet_path)
                sheet_out = str(sheet_path)
        report = {
            "format": "slave-video-report-1",
            "created": dt.datetime.now().isoformat(timespec="seconds"),
            "name": cfg["title"],
            "list_file": prep["list_path"],
            "output": str(out),
            "file_name": out.name,
            "audio_only": audio_only,
            "poster": poster_out,
            "preview": preview_out,
            "frame_sheet": sheet_out,
            "report_file": str(report_path),
            "size_bytes": size_bytes,
            "size_mb": round(size_bytes / 1e6, 2),
            "size_mib": round(size_bytes / 1048576, 2),
            "duration_s": round(dur_real, 3),
            "plan_seconds": round(total_est, 3),
            "duration_text": mmss(dur_real),
            "target_mb": target_mb if target_mb > 0 else None,
            "video_kbps": video_kbps,
            "settings": {
                "title": cfg["title"], "brand": cfg["brand"], "tagline": cfg["tagline"],
                "subtitle": cfg["subtitle"], "credit": cfg["credit"],
                "intro": intro_on, "intro_seconds": intro_s if intro_on else 0,
                "transition_s": trans, "loudness_target": target_i, "true_peak_target": target_tp,
                "lra_target": target_lra, "fps": FPS, "size": f"{W}x{H}",
                "audio_bitrate": abr, "instrumental": bool(cfg.get("instrumental", True)),
                "preview": bool(cfg.get("preview")), "frame_sheet": bool(cfg.get("frame_sheet")),
            },
            "songs": [{
                "index": s["index"], "title": s["title"], "genre": s["genre"], "bpm": s["bpm"],
                "key": s["key"], "rating": s["rating"], "note": s["note"],
                "start_s": s["start"], "end_s": s["end"], "seconds": s["seconds"],
                "timeline_start_s": s.get("tl_start"),
                "audio": s["audio_name"], "audio_path": s["audio_path"],
                "art": s["art_title"], "art_funny": s["art_funny"],
                "art_loop": s.get("art_loop_src") or s["art_loop"],
                "levels_before": next((l["before"] for l in levels if l["index"] == s["index"]), None),
                "levels_after": next((l["after"] for l in levels if l["index"] == s["index"]), None),
            } for s in plan],
            "levels": {
                "loudness_target": target_i, "true_peak_target": target_tp,
                "songs": levels, "mix_before": mix_before, "mix_limited": mix_limited,
                "loudnorm_tp_target": tp_target, "audio_precheck": enc_check, "final": final_levels,
            },
            "probe": probe,
            "checks": checks,
            "checks_passed": checks_passed,
            "checks_total": len(checks),
            "ok": checks_passed == len(checks),
            "elapsed_s": round(time.time() - t0, 1),
        }
        report["song_order"] = [s["title"] for s in plan]
        report["art_order"] = [s["art_title"] for s in plan]
        report_path.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
        log(f"Final: {out}  {report['size_mb']} MB  {mmss(dur_real)}  "
            f"LUFS {final_levels['i']}  TP {final_levels['tp']} dBTP  "
            f"checks {checks_passed}/{len(checks)}  ({time.time() - t0:.0f}s)")
        return report
    finally:
        if not keep_work:
            shutil.rmtree(work, ignore_errors=True)


# ---------------------------------------------------------------------------
# chat command: !slave make video <list file>
# ---------------------------------------------------------------------------

RUN_SYNC = False  # tests set True to run the job inline
_USAGE_TAIL = "Lists live in hardcoded-music/video-lists/ (text or JSON: songs, art)."
_VIDEO_MAKE_RE = re.compile(
    r"^!?\s*(?:slave\s+)?make\s+(?:a\s+|me\s+a\s+|the\s+|new\s+)?video"
    r"(?:\s+(?:from|using|with|of|for))?(?:\s+(.*))?$", re.I)
_VIDEO_STATUS_RE = re.compile(r"^!?\s*(?:slave\s+)?video\s+status\s*[.!]?$", re.I)


def usage_text() -> str:
    return ("Say !slave make video <list file> or !slave video status, Master. " + _USAGE_TAIL)


def parse_request(text: str) -> dict | None:
    """Return a video request dict, or None when the text is not a video command."""
    raw = " ".join(str(text or "").split()).strip()
    if not raw:
        return None
    if _VIDEO_STATUS_RE.match(raw):
        return {"action": "status", "command": "slave_video"}
    m = _VIDEO_MAKE_RE.match(raw)
    if not m:
        return None
    arg = (m.group(1) or "").strip().strip("\"'").strip()
    if not arg:
        return {"action": "usage", "command": "slave_video"}
    return {"action": "make", "list": arg, "command": "slave_video"}


def resolve_list(arg: str) -> Path | None:
    raw = str(arg or "").strip().strip("\"'")
    if not raw:
        return None
    p = Path(os.path.expanduser(raw))
    cands = []
    if p.is_absolute():
        cands.append(p)
    else:
        cands += [Path.cwd() / p, ROOT / p, VIDEO_LISTS_DIR / p]
    if not p.suffix:
        cands += [c.with_suffix(s) for c in list(cands) for s in (".txt", ".json")]
        if "/" not in raw:
            cands += [VIDEO_LISTS_DIR / (raw + ".txt"), VIDEO_LISTS_DIR / (raw + ".json")]
    for c in cands:
        try:
            if c.is_file():
                return c.resolve()
        except OSError:
            continue
    return None


def _load_state() -> dict:
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_state(**updates) -> dict:
    data = _load_state()
    data.update(updates)
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = STATE_FILE.with_name(STATE_FILE.name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        os.replace(tmp, STATE_FILE)
    except OSError:
        pass
    return data


def _append_log(line: str) -> None:
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
        with LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(f"- {stamp} | speaker: Slave | {line}\n")
    except OSError:
        pass


def _push_line(text: str) -> None:
    try:
        import slave_day
        slave_day.push_line("video", text)
    except Exception:  # noqa: BLE001
        pass


def _record_activity(action: str, what: str, result: str) -> None:
    try:
        import master_activity
        master_activity.record("music", action, what, result)
    except Exception:  # noqa: BLE001
        pass


def _short_line(text: str, limit: int = 250) -> str:
    t = " ".join(str(text or "").split())
    if len(t) <= limit:
        return t
    return t[:limit - 3].rstrip() + "..."


def done_line(report: dict) -> str:
    """One plain line for the chat when the video is ready."""
    lv = report.get("levels", {}).get("final", {})
    name = str(report.get("name") or "Video")
    extra = ""
    if report.get("audio_only"):
        extra = "audio only"
    elif report.get("target_mb"):
        extra = f"target {report['target_mb']} MB"
    line = (f"Video ready, Master: {name}, {report.get('duration_text')}, "
            f"{report.get('size_mb')} MB, {len(report.get('songs') or [])} songs, "
            f"{lv.get('i')} LUFS, TP {lv.get('tp')} dBTP, "
            f"checks {report.get('checks_passed')}/{report.get('checks_total')} pass"
            + (f", {extra}" if extra else "")
            + f". File: {rel(report.get('output', ''))} (report: {rel(report.get('report_file', ''))})")
    return _short_line(line, 258)


def failure_line(exc: BaseException) -> str:
    """One plain line that says what broke. Never a bare Error."""
    if isinstance(exc, ModuleNotFoundError):
        name = str(getattr(exc, "name", "") or "").strip() or "unknown"
        return f"I could not make the video, Master: missing Python module {name}."
    if isinstance(exc, FileNotFoundError):
        name = str(getattr(exc, "filename", "") or "").strip()
        return ("I could not make the video, Master: missing file"
                + (f" {name}" if name else "") + ". Check the list and the files on disk, then run it again.")
    detail = " ".join(str(exc).split()).strip(" .")
    if not detail or detail.lower() in {"error", "exception"}:
        detail = type(exc).__name__
    if len(detail) > 180:
        detail = detail[:177].rstrip() + "..."
    return f"I could not make the video, Master: {detail}. Check the list and the files on disk, then run it again."


def _total_estimate(cfg: dict, plan: list[dict]) -> float:
    parts = [s["seconds"] for s in plan]
    if cfg.get("intro") and parts:
        parts = [float(cfg.get("intro_seconds") or 5.5)] + parts
    if len(parts) <= 1:
        return sum(parts)
    trans = max(0.0, min(float(cfg.get("transition_s") or 0.0), min(parts) - 0.2))
    return sum(parts) - trans * (len(parts) - 1)


def _run_job(list_path: Path) -> None:
    """Background worker: build the video and say one plain line when done."""
    def fail(line: str, log_text: str) -> None:
        _append_log(log_text)
        _save_state(running=False, last=line,
                    last_at=dt.datetime.now().isoformat(timespec="seconds"), ok=False)
        _push_line(line)
        _record_activity("video failed", Path(list_path).name, "failed")

    try:
        try:
            report = make_movie_file(list_path, log=lambda *a, **k: None)
        except Exception as exc:  # noqa: BLE001
            line = failure_line(exc)
            fail(line, f"Video failed: {Path(list_path).name}: {type(exc).__name__}: "
                       f"{' '.join(str(exc).split())[:160]}")
            return
        try:
            if not report.get("ok") and report.get("problems") and not report.get("output"):
                line = _short_line("I could not start the video, Master: "
                                   + "; ".join(report["problems"][:4]), 258)
                fail(line, f"Video failed: {Path(list_path).name}: {line}")
                return
            line = done_line(report)
            _append_log(line)
            _save_state(running=False, last=line,
                        last_at=dt.datetime.now().isoformat(timespec="seconds"),
                        ok=bool(report.get("ok")), output=rel(report.get("output", "")),
                        report=rel(report.get("report_file", "")))
            _push_line(line)
            _record_activity("video made", Path(report.get("output", "")).name,
                             "ok" if report.get("ok") else "checks")
        except Exception as exc:  # noqa: BLE001
            line = failure_line(exc)
            fail(line, f"Video failed: {Path(list_path).name}: {type(exc).__name__}: "
                       f"{' '.join(str(exc).split())[:160]}")
    finally:
        # The busy state must never stay on after the job thread is gone.
        try:
            if _load_state().get("running"):
                _save_state(running=False)
        except Exception:  # noqa: BLE001
            pass


def start_make(arg: str) -> tuple[str, bool]:
    """Start one video job in the background. Returns (plain line, ok)."""
    path = resolve_list(arg)
    if path is None:
        avail = sorted(p.name for p in VIDEO_LISTS_DIR.glob("*")
                       if p.suffix.lower() in {".txt", ".json"}) if VIDEO_LISTS_DIR.is_dir() else []
        hint = ("Available lists: " + ", ".join(avail[:8]) + ".") if avail else _USAGE_TAIL
        return (f"I could not start the video, Master: list file not found: {arg}. {hint}", False)
    try:
        prep = prepare(path)
    except Exception as exc:  # noqa: BLE001
        return failure_line(exc), False
    if prep["problems"]:
        lines = list(prep["problems"])
        lines.append("Fix the list and say the command again, Master.")
        return "\n".join(lines[:20]), False
    state = _load_state()
    if _job_alive(state):
        return (f"A video is already being made, Master: {state.get('name')} "
                f"(started {state.get('started_text', '?')}). Say !slave video status to check it."), True
    cfg = prep["config"]
    plan = prep["plan"]
    total_s = _total_estimate(cfg, plan)
    line = _short_line(
        f"Video started, Master: {cfg['title']}, {len(plan)} songs, {mmss(total_s)} long. "
        f"I will write one line here when the MP4 is ready: {rel(cfg['output'])}", 256)
    _save_state(running=True, pid=os.getpid(), name=cfg["title"], list_file=rel(path),
                started_at=dt.datetime.now().isoformat(timespec="seconds"),
                started_text=dt.datetime.now().strftime("%H:%M"),
                songs=len(plan), output=rel(cfg["output"]))
    _append_log(f"Video started: {cfg['title']} ({len(plan)} songs), list {path.name}, out {rel(cfg['output'])}")
    if RUN_SYNC:
        _run_job(path)
    else:
        threading.Thread(target=_run_job, args=(path,), daemon=True, name="slave-video").start()
    return line, True


def _job_alive(state: dict) -> bool:
    """True when the state says a video job runs and its process still lives."""
    if not state.get("running"):
        return False
    pid = state.get("pid")
    if not pid:
        return True
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError):
        return False


def status_text() -> str:
    state = _load_state()
    if _job_alive(state):
        elapsed = ""
        try:
            started = dt.datetime.fromisoformat(str(state.get("started_at")))
            mins = int((dt.datetime.now() - started).total_seconds() // 60)
            elapsed = f", {mins} min in"
        except Exception:  # noqa: BLE001
            pass
        return (f"Video making, Master: {state.get('name')}, {state.get('songs')} songs, "
                f"started {state.get('started_text', '?')}{elapsed}. Output: {state.get('output', '?')}.")
    if state.get("last"):
        return f"No video running, Master. {state['last']}"
    return ("No video has been made yet, Master. Put a list in hardcoded-music/video-lists/ "
            "and say !slave make video <list file>.")


def handle_command(text: str) -> tuple[str, bool]:
    """Run one Master video command. Returns (plain reply, ok)."""
    try:
        import master_level
    except Exception:  # noqa: BLE001
        return "I could not check who is asking, Master.", False
    if not master_level.is_master():
        return master_level.REFUSAL, True
    try:
        import guest
        if guest.current():
            return master_level.REFUSAL, True
    except Exception:  # noqa: BLE001
        pass
    req = parse_request(text)
    if req is None:
        return usage_text(), True
    if req["action"] == "usage":
        return usage_text(), True
    if req["action"] == "status":
        return status_text(), True
    return start_make(req.get("list", ""))


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

EXAMPLE_TEXT = """# CTRL-V style music video list. Songs by title or MP3 path; art by name or loop file.
# Per song: TITLE | start=0:30 | end=1:00 | art=NIGHT SAUNA   (start and end are optional)
title: CTRL-V BEST BANGERS
target_mb: 99.5
intro: on
poster: slave-workspace/videos/ctrl-v-best-bangers-poster.jpg
preview: off
frame_sheet: on

songs:
MIXABDANT
TURBO HEART
COMET RUSH

art:
NIGHT SAUNA
SLED FAST
KEEP 5 BEST
"""

EXAMPLE_JSON = {
    "title": "SHORT DEMO VIDEO",
    "target_mb": 20,
    "intro": True,
    "transition_s": 0.5,
    "songs": [
        {"title": "MIXABDANT", "start": "0:00", "end": "0:20", "art": "NIGHT SAUNA"},
        {"title": "TURBO HEART", "start": "0:00", "end": "0:15"},
    ],
    "art": ["SLED FAST"],
}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Slave's offline music video engine")
    ap.add_argument("cmd", choices=["make", "plan", "check", "verify", "status", "example", "lists"])
    ap.add_argument("list_file", nargs="?")
    ap.add_argument("--out", default=None)
    ap.add_argument("--poster", default=None)
    ap.add_argument("--work", default=None)
    ap.add_argument("--target-mb", type=float, default=None)
    ap.add_argument("--no-intro", action="store_true")
    ap.add_argument("--intro-seconds", type=float, default=None)
    ap.add_argument("--audio-only", action="store_true")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--frame-sheet", action="store_true")
    ap.add_argument("--jobs", type=int, default=None)
    ap.add_argument("--final-preset", default=None)
    ap.add_argument("--raw-crf", type=int, default=None)
    ap.add_argument("--raw-preset", default=None)
    ap.add_argument("--keep-work", action="store_true")
    args = ap.parse_args(argv)

    if args.cmd == "status":
        print(status_text())
        return 0
    if args.cmd == "verify":
        if not args.list_file:
            ap.error("verify needs the report file, for example slave-workspace/videos/ctrl-v-best-bangers-report.json")
        try:
            rep = verify_output(args.list_file, log=lambda m: print(m, flush=True))
        except Exception as exc:  # noqa: BLE001
            print(f"Verify failed: {type(exc).__name__}: {exc}")
            return 1
        print(f"Report: {args.list_file} — checks {rep['checks_passed']}/{rep['checks_total']}")
        for name, c in rep["checks"].items():
            print(f"  {'OK  ' if c['ok'] else 'FAIL'} {name}: {c['value']}")
        return 0 if rep["ok"] else 1
    if args.cmd == "lists":
        if VIDEO_LISTS_DIR.is_dir():
            for p in sorted(VIDEO_LISTS_DIR.iterdir()):
                if p.suffix.lower() in {".txt", ".json"}:
                    print(p.name)
        return 0
    if args.cmd == "example":
        VIDEO_LISTS_DIR.mkdir(parents=True, exist_ok=True)
        txt = VIDEO_LISTS_DIR / "example-video.txt"
        js = VIDEO_LISTS_DIR / "example-video.json"
        txt.write_text(EXAMPLE_TEXT, encoding="utf-8")
        js.write_text(json.dumps(EXAMPLE_JSON, indent=1) + "\n", encoding="utf-8")
        print(f"Example lists written: {txt} and {js}")
        return 0
    if not args.list_file:
        ap.error("give a list file, for example hardcoded-music/video-lists/best-bangers.txt")

    overrides = {}
    if args.out:
        overrides["output"] = args.out
    if args.poster:
        overrides["poster"] = args.poster
    if args.work:
        overrides["work"] = args.work
    if args.target_mb is not None:
        overrides["target_mb"] = args.target_mb
    if args.no_intro:
        overrides["intro"] = False
    if args.intro_seconds is not None:
        overrides["intro_seconds"] = args.intro_seconds
    if args.audio_only:
        overrides["audio_only"] = True
    if args.preview:
        overrides["preview"] = True
    if args.frame_sheet:
        overrides["frame_sheet"] = True
    if args.jobs is not None:
        overrides["jobs"] = args.jobs
    if args.final_preset:
        overrides["final_preset"] = args.final_preset
    if args.raw_crf is not None:
        overrides["raw_crf"] = args.raw_crf
    if args.raw_preset:
        overrides["raw_preset"] = args.raw_preset
    if args.keep_work:
        overrides["keep_work"] = True

    prep = prepare(args.list_file, overrides)
    if args.cmd in {"plan", "check"}:
        print(summary_text(prep))
        return 0 if not prep["problems"] else 1
    if prep["problems"]:
        for line in prep["problems"]:
            print(line)
        print("Nothing was made. Fix the list and run it again.")
        return 1
    print(summary_text(prep))
    report = make_movie_file(args.list_file, overrides)
    if report.get("problems") and not report.get("output"):
        for line in report["problems"]:
            print(line)
        return 1
    print(json.dumps({**{k: report.get(k) for k in ("output", "size_mb", "duration_s", "checks_passed",
                                                    "checks_total", "ok")},
                      "final": (report.get("levels") or {}).get("final")}, indent=1, default=str))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
