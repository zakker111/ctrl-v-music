#!/usr/bin/python3
"""Slave offline animation studio for the cover art gallery.

Turns a real gallery PNG (old Night Sauna Radio art, new art_sauna.py art or a
Slave song cover) into a short, seamless loop in the same family as the
animations on the Night Sauna Radio page: slow pub sway, a hiccup jolt, moon
or sun face blinking and glow breathing, chimney smoke, window lamp flicker,
twinkling stars, drifting notes, husky ear twitch and tail wag, bobbing dog
pack, wobbling bottles and cans, bobbing HIC!/BURP!/MEOW! bubbles that pop,
cat tail flick and fire sparks, fireflies, a scanline sweep and a glitch flash.

Only Pillow, numpy and the local ffmpeg binary are used. No cloud, no image
model, no internet. Outputs per art live in hardcoded-music/gallery/anim/:
  <slug>-900.mp4  <slug>-512.mp4  <slug>-512.webp  <slug>.gif  index.json
The still PNG stays the poster and the fallback on the page.

Every new art or cover is queued by art_maker.make_art and animated in the same
run (background worker thread) or in the next idle pass under the real heat /
RAM / load idle gate. Chat and servers are never blocked: one render at a time
under a non-blocking lock, ffmpeg limited to two threads.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import random
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import art_sauna

_HERE = Path(__file__).resolve().parent


def _project_base(start: Path) -> Path:
    for p in (start, *start.parents):
        if (p / "hardcoded-music").is_dir():
            return p
    return start.parents[1] if len(start.parents) > 1 else start


BASE = _project_base(_HERE)
DASH = (BASE / "dashboard") if (BASE / "dashboard").is_dir() else _HERE
REPO_DIR = _HERE.parents[1] if len(_HERE.parents) > 1 else _HERE
GALLERY_DIR = BASE / "hardcoded-music" / "gallery"
LIVE_GALLERY_DIR = GALLERY_DIR          # tests point this at a temp gallery for hooks
ANIM_DIR_NAME = "anim"
ANIM_INDEX_NAME = "index.json"
SITE_DIR = BASE / "slave-workspace" / "ctrl-v-music-site"
if not SITE_DIR.is_dir():
    SITE_DIR = REPO_DIR
SITE_ART_DIR = SITE_DIR / "art"
SITE_PAGE = SITE_DIR / "index.html"
LOCAL_PAGE = BASE / "hardcoded-music" / "studio" / "index.html"
STATE_FILE = DASH / ".state" / "art-animate.json"
LOG_FILE = BASE / "hardcoded-music" / "logs" / "art-animator.log"
FFMPEG = BASE / "hardcoded-music" / "studio" / "bin" / "ffmpeg"

FORMAT = "slave-art-anim-1"
ANIM_VERSION = 2                        # engine v2: clean plates, text loops, scenes
ANIM_REV = 3                            # loop recipe revision: clean bubbles with tails that point at their speaker
LOOP_S = 8.0
FPS = 15
GIF_SIZE = 280
GIF_COLORS = 32
WEBP_SIZE = 320
WEBP_QUALITY = 28
MP4_CRF = 34
MP4_PRESET = "medium"
SCANLINE_DARK = 0.96
LIVE_INTERVAL_S = 90.0
LIVE_FIRST_DELAY_S = 15.0
RETRY_SECONDS = 1800.0

COMMAND_NAMES = ("art_animate", "art_animate_cover", "art_animate_all",
                 "art_animate_status")

_RENDER_LOCK = threading.Lock()
_WORKER_LOCK = threading.Lock()
_WORKER_RUNNING = False

C = art_sauna.C


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def _now_iso(now: dt.datetime | None = None) -> str:
    return (now or dt.datetime.now()).astimezone().isoformat(timespec="seconds")


def _read_json(path: Path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write_json(path: Path, data) -> None:
    path = Path(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        pass


def _size_text(size: int | float) -> str:
    size = float(size or 0)
    if size >= 1024 * 1024:
        return f"{size / (1024 * 1024):.1f} MB"
    if size >= 1024:
        return f"{size / 1024:.0f} KB"
    return f"{int(size)} B"


def _append_log(text: str, now: dt.datetime | None = None) -> None:
    moment = now or dt.datetime.now()
    stamp = moment.strftime("%Y-%m-%d %H:%M:%S")
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as handle:
            handle.write(f"{stamp} | speaker: Slave | {text}\n")
    except OSError:
        pass


def _ffmpeg() -> str:
    path = Path(FFMPEG)
    return str(path) if path.is_file() else "ffmpeg"


def slug_for(entry: dict) -> str:
    return Path(str(entry.get("file") or "")).stem or "art"


def _norm(text: str) -> str:
    return " ".join(str(text or "").lower().split()).strip(" .!?:")


def frames_count() -> int:
    return max(2, int(round(LOOP_S * FPS)))


def _anim_dir(gallery_dir: Path | None = None) -> Path:
    return Path(gallery_dir or GALLERY_DIR) / ANIM_DIR_NAME


def gallery_entries(gallery_dir: Path | None = None) -> list[dict]:
    folder = Path(gallery_dir or GALLERY_DIR)
    data = _read_json(folder / "index.json")
    rows = data.get("arts") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        return []
    return [dict(row) for row in rows if isinstance(row, dict) and row.get("file")]


def find_entry(target: str, gallery_dir: Path | None = None,
               kind: str | None = None) -> dict | None:
    """Match a gallery entry by title, cover title, slug or file name."""
    needle = _norm(target)
    needle = re.sub(r"^(?:the\s+)?(?:cover\s+art|cover|art)\s+(?:for|of)\s+", "", needle).strip()
    if not needle:
        return None
    rows = gallery_entries(gallery_dir)
    if kind:
        rows = [r for r in rows if (r.get("kind") or "art") == kind]
    best = None
    for row in reversed(rows):
        title = _norm(row.get("title") or "")
        slug = _norm(slug_for(row))
        name = _norm(row.get("file") or "")
        if needle in (title, slug, name):
            return row
        if title and (needle == title + " cover" or title + " cover" == needle
                      or title in needle or needle in title) and len(needle) >= 3:
            best = best or row
    return best


def _source_sig(path: Path) -> dict:
    data = path.read_bytes()
    st = path.stat()
    return {"sha16": hashlib.sha256(data).hexdigest()[:16], "size": st.st_size,
            "mtime": int(st.st_mtime)}


def _file_names(slug: str) -> dict[str, str]:
    return {"mp4_900": f"{slug}-900.mp4", "mp4_512": f"{slug}-512.mp4",
            "webp_512": f"{slug}-{WEBP_SIZE}.webp", "gif": f"{slug}.gif"}


def read_anim_index(anim_dir: Path | None = None) -> dict:
    data = _read_json(Path(anim_dir or _anim_dir()) / ANIM_INDEX_NAME)
    if not isinstance(data, dict) or not isinstance(data.get("items"), dict):
        return {"format": FORMAT, "items": {}}
    return data


def _item_fresh(item: dict | None, entry: dict, gallery_dir: Path | None = None) -> bool:
    """True when the animation matches this exact PNG and our recipe."""
    if not isinstance(item, dict):
        return False
    folder = Path(gallery_dir or GALLERY_DIR)
    png = folder / str(entry.get("file") or "")
    if not png.is_file():
        return False
    try:
        sig = _source_sig(png)
    except OSError:
        return False
    if (item.get("source_sha16") != sig["sha16"] or int(item.get("source_size") or -1) != sig["size"]):
        return False
    if int(item.get("recipe") or 0) != ANIM_VERSION:
        return False
    # Sauna loops must match the current loop revision (clean rising bubbles).
    if str(entry.get("style") or "") == "sauna" and int(item.get("render_rev") or 1) != ANIM_REV:
        return False
    if (abs(float(item.get("loop_s") or 0) - LOOP_S) > 1e-6
            or int(item.get("fps") or 0) != FPS
            or int(item.get("frames") or 0) != frames_count()):
        return False
    files = item.get("files") or {}
    for key in ("mp4_900", "mp4_512", "webp_512", "gif"):
        meta = files.get(key) or {}
        path = folder / ANIM_DIR_NAME / str(meta.get("name") or "")
        if not meta.get("name") or not path.is_file() or path.stat().st_size != int(meta.get("bytes") or -1):
            return False
    return True


def is_fresh(entry: dict, gallery_dir: Path | None = None) -> bool:
    idx = read_anim_index(_anim_dir(gallery_dir))
    return _item_fresh((idx.get("items") or {}).get(slug_for(entry)), entry, gallery_dir)


def anim_index_for(gallery_dir: Path | None = None) -> dict[str, dict]:
    """Fresh animation items only, keyed by slug (read-only, safe for pages)."""
    folder = Path(gallery_dir or GALLERY_DIR)
    idx = read_anim_index(folder / ANIM_DIR_NAME)
    items = idx.get("items") or {}
    out: dict[str, dict] = {}
    for row in gallery_entries(folder):
        slug = slug_for(row)
        item = items.get(slug)
        if item and _item_fresh(item, row, folder):
            out[slug] = item
    return out


# ---------------------------------------------------------------------------
# State file and queue (auto animation)
# ---------------------------------------------------------------------------

def _read_state() -> dict:
    data = _read_json(STATE_FILE)
    if not isinstance(data, dict):
        data = {}
    data.setdefault("pending", [])
    if not isinstance(data["pending"], list):
        data["pending"] = []
    data.setdefault("failed", {})
    if not isinstance(data["failed"], dict):
        data["failed"] = {}
    data.setdefault("last", {})
    data.setdefault("last_error", "")
    data.setdefault("runs", 0)
    return data


def _write_state(state: dict, now: dt.datetime | None = None) -> None:
    state["updated"] = _now_iso(now)
    _write_json(STATE_FILE, state)


def animation_gate(now: dt.datetime | None = None) -> tuple[bool, str]:
    """Real idle gate: cool CPU/heat, free RAM, low load, no chat running."""
    moment = now or dt.datetime.now()
    try:
        import slave_music
        gate = slave_music.idle_gate(moment)
        if not gate.get("ok"):
            return False, "not idle: " + ", ".join(gate.get("reasons") or ["gate closed"])
    except Exception as exc:  # noqa: BLE001
        return False, f"idle gate check failed ({type(exc).__name__})"
    return True, "ok"


def _gallery_entry_by_slug(slug: str, gallery_dir: Path | None = None) -> dict | None:
    for row in gallery_entries(gallery_dir):
        if slug_for(row) == slug:
            return row
    return None


def queue_entry(entry: dict, gallery_dir: Path | None = None,
                now: dt.datetime | None = None) -> bool:
    """Ask for an animation for one new art/cover (same run or next idle pass)."""
    folder = Path(gallery_dir or GALLERY_DIR)
    if not entry or not entry.get("file"):
        return False
    if not (folder / str(entry["file"])).is_file():
        return False
    if is_fresh(entry, folder):
        return False
    slug = slug_for(entry)
    state = _read_state()
    if slug not in state["pending"]:
        state["pending"].append(slug)
    state["failed"].pop(slug, None)
    _write_state(state, now)
    kick_worker()
    return True


def queue_cover_for_song(title: str, gallery_dir: Path | None = None) -> bool:
    """Hook for the song cover path: queue the cover animation when it exists."""
    if not title:
        return False
    folder = Path(gallery_dir or LIVE_GALLERY_DIR)
    entry = find_entry(title, folder, kind="cover")
    if not entry:
        return False
    return queue_entry(entry, folder)


def _pick_missing(gallery_dir: Path | None = None, state: dict | None = None,
                  now: dt.datetime | None = None) -> dict | None:
    folder = Path(gallery_dir or GALLERY_DIR)
    index = read_anim_index(folder / ANIM_DIR_NAME).get("items") or {}
    state = state if state is not None else _read_state()
    failed = state.get("failed") or {}
    moment = now or dt.datetime.now()
    for row in gallery_entries(folder):
        png = folder / str(row.get("file") or "")
        if not png.is_file() or row.get("file") == "index.json":
            continue
        if _item_fresh(index.get(slug_for(row)), row, folder):
            continue
        info = failed.get(slug_for(row))
        if isinstance(info, dict):
            try:
                sig = _source_sig(png)
            except OSError:
                continue
            if info.get("sha16") == sig["sha16"]:
                try:
                    at = dt.datetime.fromisoformat(str(info.get("at") or ""))
                    if (moment.astimezone() - at.astimezone()).total_seconds() < RETRY_SECONDS:
                        continue
                except ValueError:
                    pass
        return row
    return None


def run_pending_pass(now: dt.datetime | None = None, *, ignore_gate: bool = False,
                     gallery_dir: Path | None = None, emit=None) -> dict:
    """Animate one pending (or missing) gallery art under the idle gate."""
    emit = emit or (lambda _line: None)
    folder = Path(gallery_dir or GALLERY_DIR)
    moment = now or dt.datetime.now()
    if not _RENDER_LOCK.acquire(blocking=False):
        return {"ok": True, "skipped": True, "reason": "animation already running", "line": ""}
    try:
        state = _read_state()
        entry = None
        while state["pending"]:
            slug = str(state["pending"].pop(0))
            row = _gallery_entry_by_slug(slug, folder)
            if row is not None and (folder / str(row.get("file") or "")).is_file():
                entry = row
                break
        if entry is None:
            entry = _pick_missing(folder, state, moment)
        if entry is None:
            _write_state(state, moment)
            return {"ok": True, "skipped": True, "reason": "all gallery arts animated", "line": ""}
        if not ignore_gate:
            gate_ok, reason = animation_gate(moment)
            if not gate_ok:
                slug = slug_for(entry)
                if slug not in state["pending"]:
                    state["pending"].insert(0, slug)
                _write_state(state, moment)
                return {"ok": True, "skipped": True, "reason": reason, "line": ""}
        result = _animate_locked(entry, force=False, gallery_dir=folder, now=moment)
        slug = slug_for(entry)
        if result.get("ok"):
            state["failed"].pop(slug, None)
            if not result.get("skipped"):
                state["last"] = {"slug": slug, "title": entry.get("title") or "",
                                 "at": _now_iso(moment),
                                 "bytes": int((result.get("item") or {}).get("bytes") or 0),
                                 "frames": frames_count()}
                state["runs"] = int(state.get("runs") or 0) + 1
                state["last_error"] = ""
        else:
            png = folder / str(entry.get("file") or "")
            try:
                sig = _source_sig(png)
            except OSError:
                sig = {"sha16": ""}
            state["failed"][slug] = {"at": _now_iso(moment), "sha16": sig["sha16"],
                                     "error": str(result.get("error") or "")[:200]}
            state["last_error"] = f"{entry.get('title')}: {result.get('error')}"
        _write_state(state, moment)
        if result.get("line"):
            emit(result["line"])
        return result
    finally:
        _RENDER_LOCK.release()


def _wait(seconds: float, stop_event=None) -> bool:
    deadline = time.monotonic() + max(0.0, float(seconds))
    while True:
        if stop_event is not None and stop_event.is_set():
            return False
        left = deadline - time.monotonic()
        if left <= 0:
            return True
        time.sleep(min(left, 1.0 if seconds < 5 else 5.0))


def live_loop(stop_event=None, interval: float | None = None,
              first_delay: float | None = None) -> None:
    """Background loop: animate one missing/stale art under the idle gate."""
    print("[art-animator] auto loop started", flush=True)
    if not _wait(LIVE_FIRST_DELAY_S if first_delay is None else first_delay, stop_event):
        return
    gap = LIVE_INTERVAL_S if interval is None else interval
    while True:
        try:
            result = run_pending_pass(emit=lambda line: print(f"[art-animator] {line}", flush=True))
            if result.get("skipped") and result.get("reason") and result.get("reason") != "all gallery arts animated":
                print(f"[art-animator] idle skipped: {result['reason']}", flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f"[art-animator] auto loop error: {type(exc).__name__}", flush=True)
        if not _wait(gap, stop_event):
            return


def kick_worker() -> None:
    """Start one background pass for a freshly queued art (never blocks chat)."""
    global _WORKER_RUNNING
    with _WORKER_LOCK:
        if _WORKER_RUNNING:
            return
        _WORKER_RUNNING = True
    def _run():
        global _WORKER_RUNNING
        try:
            run_pending_pass(emit=lambda line: print(f"[art-animator] {line}", flush=True))
        except Exception as exc:  # noqa: BLE001
            print(f"[art-animator] worker error: {type(exc).__name__}", flush=True)
        finally:
            with _WORKER_LOCK:
                _WORKER_RUNNING = False
    try:
        threading.Thread(target=_run, daemon=True, name="art-animate-queue").start()
    except Exception:  # noqa: BLE001
        with _WORKER_LOCK:
            _WORKER_RUNNING = False


# ---------------------------------------------------------------------------
# Frame rendering: base picture helpers
# ---------------------------------------------------------------------------

def _P(v: float, k: float) -> int:
    return int(round(v * k))


def _clamp_box(box, L: int) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = box
    x0, y0 = max(0, min(L, int(x0))), max(0, min(L, int(y0)))
    x1, y1 = max(x0, min(L, int(x1))), max(y0, min(L, int(y1)))
    return x0, y0, x1, y1


def _feather_matrix(h: int, w: int, f: int) -> np.ndarray:
    f = max(1, int(f))
    wx = np.minimum(np.minimum(np.arange(w), w - 1 - np.arange(w)) / float(f), 1.0)
    wy = np.minimum(np.minimum(np.arange(h), h - 1 - np.arange(h)) / float(f), 1.0)
    return np.clip(np.outer(wy, wx), 0.0, 1.0)


def warp_patch(arr: np.ndarray, box_px: tuple[int, int, int, int],
               dx: int, dy: int, feather: int = 2) -> None:
    """Shift one rectangle of the picture by whole pixels with soft edges."""
    if dx == 0 and dy == 0:
        return
    H, W = arr.shape[:2]
    x0, y0, x1, y1 = _clamp_box(box_px, W)
    if x1 - x0 < 2 or y1 - y0 < 2:
        return
    patch = arr[y0:y1, x0:x1].copy()
    ys = np.clip(np.arange(y0, y1) - dy, 0, H - 1)
    xs = np.clip(np.arange(x0, x1) - dx, 0, W - 1)
    moved = arr[np.ix_(ys, xs)]
    w = _feather_matrix(y1 - y0, x1 - x0, max(1, feather))[..., None]
    arr[y0:y1, x0:x1] = patch * (1.0 - w) + moved * w


def shear_patch(arr: np.ndarray, base: np.ndarray, box_px: tuple[int, int, int, int],
                shift_top: float, feather: int = 2) -> None:
    """Rock a patch like a standing bottle: base stays, top shifts sideways."""
    H, W = arr.shape[:2]
    x0, y0, x1, y1 = _clamp_box(box_px, W)
    if x1 - x0 < 3 or y1 - y0 < 3 or abs(shift_top) < 0.5:
        return
    width = x1 - x0
    fx = np.minimum(np.minimum(np.arange(width), width - 1 - np.arange(width))
                    / float(max(1, feather)), 1.0)
    height = y1 - y0
    for j in range(height):
        y = y0 + j
        frac = (height - 1 - j) / float(max(1, height - 1))
        sx = int(round(shift_top * frac))
        if sx == 0:
            continue
        wy = min(1.0, j / float(max(1, feather)))
        xs = np.clip(np.arange(x0, x1) - sx, 0, W - 1)
        moved = base[y, xs]
        w = (fx * wy)[:, None]
        arr[y, x0:x1] = arr[y, x0:x1] * (1.0 - w) + moved * w


def _rect_mask(Y: np.ndarray, X: np.ndarray, k: float, x0: float, y0: float,
               x1: float, y1: float, feather: float = 5.0) -> np.ndarray:
    f = max(0.5, feather)
    wx = np.clip((X - (x0 - f) * k) / (f * k), 0, 1) * np.clip(((x1 + f) * k - X) / (f * k), 0, 1)
    wy = np.clip((Y - (y0 - f) * k) / (f * k), 0, 1) * np.clip(((y1 + f) * k - Y) / (f * k), 0, 1)
    return (wx * wy).astype(np.float32)


def _radial_mask(Y: np.ndarray, X: np.ndarray, k: float, cx: float, cy: float,
                 r_in: float, r_out: float, top_clear: float = 0.0) -> np.ndarray:
    dist = np.sqrt((X - cx * k) ** 2 + (Y - cy * k) ** 2)
    m = np.clip(1.0 - (dist - r_in * k) / max(1e-6, (r_out - r_in) * k), 0.0, 1.0) ** 2
    m = m * (dist >= r_in * k)
    if top_clear > 0:
        m[Y[:, 0] < top_clear * k, :] = 0.0
    return m.astype(np.float32)


def _bubble_present(base: np.ndarray, k: float, cx: float, cy: float) -> bool:
    L = base.shape[0]
    x0, x1 = max(0, _P(cx - 26, k)), min(L, _P(cx + 26, k))
    y0, y1 = max(0, _P(cy - 10, k)), min(L, _P(cy + 10, k))
    if x1 <= x0 or y1 <= y0:
        return False
    region = base[y0:y1, x0:x1]
    mask = (region[..., 0] >= 236) & (region[..., 1] >= 226) & (region[..., 2] >= 200) \
        & (region[..., 0] - region[..., 2] <= 44)
    return int(mask.sum()) >= int(60 * k * k)


def _build_context_v1(entry: dict, gallery_dir: Path | None = None) -> dict:
    """Read the real PNG and precompute every anchor and mask for one art."""
    folder = Path(gallery_dir or GALLERY_DIR)
    png = folder / str(entry.get("file") or "")
    image = Image.open(png).convert("RGB")
    width = image.width
    style = str(entry.get("style") or "")
    sauna = style == "sauna"
    L = 300 if width >= 900 else 256
    if image.size != (L, L):
        image = image.resize((L, L), Image.NEAREST)
    base = np.asarray(image, dtype=np.float32).copy()
    k = L / 300.0
    T = LOOP_S
    low_scene = str(entry.get("scene") or "").lower()
    day = sauna and (low_scene.startswith("day") or "sunny" in low_scene)
    cat = sauna and "cat" in low_scene
    sleep = sauna and ("last call" in low_scene or "sleep" in low_scene)
    level = int(entry.get("drinking") or 1) if sauna else 0
    pal = art_sauna.PALETTES["day" if day else "night"] if sauna else None
    rng = random.Random(f"{slug_for(entry)}|{ANIM_VERSION}")
    Y, X = np.mgrid[0:L, 0:L].astype(np.float32)
    ctx: dict = {
        "entry": entry, "slug": slug_for(entry), "L": L, "k": k, "base": base,
        "sauna": sauna, "day": day, "cat": cat, "sleep": sleep, "level": level,
        "pal": pal, "face": str(entry.get("face") or "happy"),
        "width": width, "effects": [], "rng": rng, "Y": Y, "X": X,
    }
    # vignette (mild dark corners like a screen)
    dxn = (X - L / 2.0) / (L / 2.0)
    dyn = (Y - L / 2.0) / (L / 2.0)
    ctx["vig"] = (1.0 - 0.10 * np.clip((dxn * dxn + dyn * dyn) / 2.0, 0.0, 1.0) ** 1.2)[..., None]

    if not sauna:
        ctx["kind"] = "classic"
        luma = 0.299 * base[..., 0] + 0.587 * base[..., 1] + 0.114 * base[..., 2]
        thr = float(luma.max()) * 0.86
        ys, xs = np.nonzero(luma >= max(1.0, thr))
        if len(xs) == 0:
            cx, cy = 150.0, 150.0
        else:
            cx, cy = float(np.median(xs)) / k, float(np.median(ys)) / k
        ctx["classic_cx"], ctx["classic_cy"] = cx, cy
        ctx["classic_glow"] = _radial_mask(Y, X, k, cx, cy, 0.0, 70.0)
        ctx["sparkles"] = [
            (rng.uniform(24, 276), rng.uniform(70, 250), rng.uniform(1.8, 3.0),
             rng.uniform(0, 6.28), rng.choice([3, 4, 5]),
             rng.choice(list(C["spark"]) + [C["gold"]]))
            for _ in range(6)]
        ctx["notes"] = [(52.0 + i * 78.0, 232.0, i * 0.3 + 0.08, 1.0, C["note"][i % 4])
                        for i in range(3)]
        ctx["effects"] = ["slow sway", "hiccup bounce", "glow pulse", "light sheen",
                          "scanline sweep", "glitch flash", "sparkles", "notes drift"]
        return ctx

    # --- sauna-radio style anchors ------------------------------------------------
    ctx["kind"] = "sauna"
    effects: list[str] = []
    star_sky = []  # twinkling stars and sparkles are seeded in safe sky areas

    # moon (night) or sun (day) face and halo
    face_cx, face_cy, face_r = (248.0, 74.0, 20.0) if day else (248.0, 76.0, 21.0)
    ctx["face_cx"], ctx["face_cy"], ctx["face_r"] = face_cx, face_cy, face_r
    ctx["halo"] = _radial_mask(Y, X, k, face_cx, face_cy, face_r + 1, face_r + 21, top_clear=54)
    ctx["halo_col"] = np.array([255, 236, 170], dtype=np.float32) if day else np.array([214, 190, 150], dtype=np.float32)
    if ctx["face"] in ("laugh", "sleepy"):
        ctx["blink"] = False
    else:
        ctx["blink"] = True
        effects.append("sun face blink" if day else "moon face blink")
    effects.append("sun glow breathing" if day else "moon glow breathing")

    # chimney smoke
    ctx["smoke"] = True
    effects.append("chimney smoke")

    # lamp window flicker
    ctx["window_mask"] = _rect_mask(Y, X, k, 36, 172, 70, 208, feather=6)
    effects.append("window lamp flicker")

    # stars (night only), shooting star, sparkles
    if not day:
        stars = []
        tries = 0
        while len(stars) < 9 and tries < 200:
            tries += 1
            sx, sy = rng.uniform(14, 286), rng.uniform(58, 166)
            if (sx - face_cx) ** 2 + (sy - face_cy) ** 2 < 40 ** 2:
                continue
            if not sauna:  # pragma: no cover
                continue
            stars.append((sx, sy, rng.uniform(0.9, 1.7), rng.uniform(0, 6.28),
                          rng.choice([2, 3, 3, 4]), rng.choice(pal["stars"])))
        ctx["stars"] = stars
        ctx["shoot"] = True
        effects.append("twinkling stars")
        effects.append("shooting star")
    else:
        ctx["stars"] = []
        ctx["shoot"] = False

    sparkles = []
    for _ in range(6):
        for _try in range(30):
            sx, sy = rng.uniform(24, 280), rng.uniform(64, 266)
            if sauna and ((sx - face_cx) ** 2 + (sy - face_cy) ** 2 < 34 ** 2
                          or (34 < sx < 112 and 118 < sy < 244)
                          or (138 < sx < 250 and 150 < sy < 283)):
                continue
            if sy > 276 and 30 < sx < 270:
                continue
            break
        sparkles.append((sx, sy, rng.uniform(1.8, 3.0), rng.uniform(0, 6.28),
                         rng.choice([3, 4, 5]), rng.choice(list(C["spark"]) + [C["gold"]])))
    ctx["sparkles"] = sparkles
    effects.append("sparkles")

    # fireflies near the ground
    flies = []
    for i in range(5):
        flies.append((rng.uniform(30, 282), rng.uniform(188, 268), rng.uniform(3.0, 5.5),
                      rng.uniform(3.0, 6.0), rng.uniform(0, 6.28)))
    ctx["flies"] = flies
    effects.append("fireflies")

    # music notes near the boombox / husky, drifting up
    note_anchor = [(126, 190), (148, 180), (164, 190), (116, 172)]
    ctx["notes"] = [(x, y, i * 0.25 + 0.1, rng.uniform(0.9, 1.15), C["note"][i % 4])
                    for i, (x, y) in enumerate(note_anchor)]
    effects.append("notes drift")

    # bubbles in the base picture (detected from the real bubble cream pixels)
    if sleep:
        candidates = [("ZZZ...", 244.0, 198.0), ("ZZZ", 112.0, 190.0)]
    elif cat:
        candidates = [("MEOW!", 136.0, 88.0), ("HIC!", 176.0, 126.0)]
    else:
        candidates = [("HIC!", 228.0, 128.0), ("BURP!", 146.0, 116.0), ("HIC!", 104.0, 132.0)]
    bubbles = []
    for i, (text, cx, cy) in enumerate(candidates):
        if _bubble_present(base, k, cx, cy):
            bubbles.append({"text": text, "cx": cx, "cy": cy, "phase": i * 1.7,
                            "box": (cx - 24, cy - 10, cx + 24, cy + 10)})
    if sleep:
        ctx["bubbles"] = bubbles
    else:
        pop_times = ((0.19 * T, 0.54 * T) if cat else (0.34 * T, 0.72 * T, 0.875 * T))
        for i, b in enumerate(bubbles):
            b["pop"] = pop_times[i % len(pop_times)]
        ctx["bubbles"] = bubbles
        if bubbles:
            effects.append("bubbles bob and pop")
        if len(bubbles) < len(candidates):
            # the dog pack gets its own little HIC! bubble that pops
            ctx["pack_bubble"] = (262.0, 224.0, 0.358)
            effects.append("dog pack hiccup bubble")
        else:
            ctx["pack_bubble"] = None
    # cat scene: fire sparks and eye glow
    if cat:
        ctx["fire_glow"] = _radial_mask(Y, X, k, 60.0, 136.0, 0.0, 34.0)
        effects.append("cat tail flick and fire sparks")
    if sleep:
        effects.append("sleepy breathing and rising Zzz")

    # husky (awake): body breathing, ear twitch, tail wag
    if not sleep:
        ctx["husky_body"] = (122, 144, 254, 283)
        ctx["husky_tail"] = (211, 164, 254, 230)
        ctx["husky_ear"] = (172, 144, 198, 174)
        effects.extend(["husky breathing", "husky ear twitch", "husky tail wag"])
        ctx["sleep_body"] = None
        ctx["dogs"] = []
        if level <= 1:
            spots = [(229, 251, 0.86), (262, 281, 0.98), (284, 282, 0.92), (58, 282, 0.86)]
        else:
            spots = [(229, 251, 0.86), (258, 281, 1.0), (283, 282, 0.95),
                     (58, 282, 0.86), (130, 282, 0.84), (296, 282, 0.84)]
        for i, (cx, base_y, sc) in enumerate(spots):
            half = 21.0 * sc
            top = base_y - 37.0 * sc
            bottom = min(284.0, base_y + 1.0)
            if cx < 100:
                bottom = min(bottom, 266.0)  # keep the foreground bottles still
            box = (max(0.0, cx - half), max(0.0, top), min(300.0, cx + half), bottom)
            ctx["dogs"].append({"box": box, "phase": i * 1.15, "stump": i == 0})
        effects.append("dog pack bobbing")
    else:
        ctx["husky_body"] = None
        ctx["husky_tail"] = None
        ctx["husky_ear"] = None
        ctx["sleep_body"] = (132, 232, 228, 284)
        ctx["dogs"] = []
        pile = [(232, 286, 0.95), (258, 275, 0.95), (282, 277, 0.95), (268, 252, 0.95),
                (240, 276, 0.95), (288, 262, 0.95), (226, 250, 0.95)]
        for i, (cx, base_y, sc) in enumerate(pile[:max(1, level + 2)]):
            box = (cx - 22.0, base_y - 26.0, min(300.0, cx + 22.0), min(284.0, base_y + 1.0))
            ctx["dogs"].append({"box": box, "phase": i * 1.2, "stump": False})
        ctx["zzz_spots"] = [(96, 222), (210, 224), (262, 232), (292, 242)]

    # cat scene: cat on the roof with tail flick
    if cat:
        ctx["cat_body"] = (22, 80, 100, 164)
        ctx["cat_tail"] = (83, 76, 114, 132)
    else:
        ctx["cat_body"] = None
        ctx["cat_tail"] = None

    # bottles and cans (porch, bottom-left foreground, right by the boombox)
    ctx["bottle_boxes"] = [
        {"box": (10, 256, 120, 284), "phase": 0.0, "amp": 2.6},
        {"box": (30, 214, 84, 242), "phase": 1.5, "amp": 2.0},
    ]
    if not cat:
        ctx["bottle_boxes"].append({"box": (148, 208, 174, 234), "phase": 0.8, "amp": 1.8})
    effects.append("bottles and cans wobble")

    effects.append("pub sway and hiccup")
    effects.append("scanline sweep")
    ctx["effects"] = effects
    return ctx


# ---------------------------------------------------------------------------
# Frame rendering: one frame at time t
# ---------------------------------------------------------------------------

def _draw_pixel_text(d: ImageDraw.ImageDraw, text: str, x_px: int, y_px: int,
                     cell: int, color) -> int:
    cx = x_px
    for ch in str(text).upper():
        glyph = art_sauna._glyph(ch)
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "1":
                    d.rectangle((cx + gx * cell, y_px + gy * cell,
                                 cx + gx * cell + cell - 1, y_px + gy * cell + cell - 1),
                                fill=color)
        cx += len(glyph[0]) * cell + cell
    return cx


def _text_px_width(text: str, cell: int) -> int:
    total = 0
    for ch in str(text).upper():
        total += len(art_sauna._glyph(ch)[0]) * cell + cell
    return total - cell if total else 0


def _draw_mini_bubble(d: ImageDraw.ImageDraw, k: float, cx: float, cy: float,
                      text: str, alpha: int, tail_to: tuple[float, float] | None = None) -> None:
    """Clean cream bubble with a dark pixel border. No tail and no stray lines."""
    cell = max(1, int(round(1.0 * k)))
    tw = _text_px_width(text, cell)
    pad_x = max(2, int(round(3.0 * k)))
    pad_y = max(2, int(round(2.6 * k)))
    w = tw + pad_x * 2
    h = 7 * cell + pad_y * 2
    x0 = int(round(cx * k - w / 2.0))
    y0 = int(round(cy * k - h / 2.0))
    x1, y1 = x0 + w, y0 + h
    if tail_to is not None:
        # Short pixel tail from the bubble down to the animal that says it.
        tx, ty = float(tail_to[0]) * k, float(tail_to[1]) * k
        bx = x0 + w * (0.34 if tx >= cx * k else 0.66)
        by = y1 - 1
        steps = max(2, int(max(abs(tx - bx), abs(ty - by))))
        for i in range(steps + 1):
            f = i / float(steps)
            px = bx + (tx - bx) * f
            py = by + (ty - by) * f
            d.rectangle((int(px) - 1, int(py) - 1, int(px) + 1, int(py) + 1),
                        fill=(28, 22, 34, alpha))
            d.rectangle((int(px), int(py), int(px), int(py)),
                        fill=(244, 238, 220, alpha))
    d.rectangle((x0, y0, x1, y1), fill=(28, 22, 34, alpha))
    d.rectangle((x0 + 1, y0 + 1, x1 - 1, y1 - 1), fill=(244, 238, 220, alpha))
    _draw_pixel_text(d, text, x0 + pad_x, y0 + pad_y, cell, (28, 22, 34, alpha))


def _draw_sparkle(d: ImageDraw.ImageDraw, k: float, x: float, y: float, s: float,
                  color: tuple[int, int, int], alpha: float) -> None:
    if alpha <= 0.02:
        return
    a = max(0, min(255, int(round(255 * alpha))))
    col = (int(color[0]), int(color[1]), int(color[2]), a)
    cx, cy = x * k, y * k
    hs = max(1.0, s * k)
    d.rectangle((cx - hs, cy - 0.7 * k, cx + hs, cy + 0.7 * k), fill=col)
    d.rectangle((cx - 0.7 * k, cy - hs, cx + 0.7 * k, cy + hs), fill=col)
    d.rectangle((cx - 1.0 * k, cy - 1.0 * k, cx + 1.0 * k, cy + 1.0 * k), fill=col)


def _draw_note(d: ImageDraw.ImageDraw, k: float, x: float, y: float, scale: float,
               color: tuple[int, int, int], alpha: float) -> None:
    if alpha <= 0.02:
        return
    a = max(0, min(255, int(round(255 * alpha))))
    col = (int(color[0]), int(color[1]), int(color[2]), a)
    cx, cy = x * k, y * k
    rx, ry = 3.1 * scale * k, 2.3 * scale * k
    d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=col)

    def box(dx0, dy0, dx1, dy1):
        ix0 = int(round(cx + dx0 * scale * k))
        iy0 = int(round(cy + dy0 * scale * k))
        ix1 = int(round(cx + dx1 * scale * k))
        iy1 = int(round(cy + dy1 * scale * k))
        if ix1 <= ix0:
            ix1 = ix0 + 1
        if iy1 <= iy0:
            iy1 = iy0 + 1
        d.rectangle((ix0, iy0, ix1 - 1, iy1 - 1), fill=col)

    box(1.8, -9.0, 3.0, -0.4)
    box(1.8, -9.0, 6.4, -7.2)
    box(5.2, -7.4, 6.4, -4.4)


def _draw_pixel_z(d: ImageDraw.ImageDraw, k: float, x: float, y: float,
                  cell: int, color, alpha: float) -> None:
    if alpha <= 0.03:
        return
    a = max(0, min(255, int(round(255 * alpha))))
    col = (int(color[0]), int(color[1]), int(color[2]), a)
    px = int(round(x * k))
    py = int(round(y * k))
    for gy, row in enumerate(art_sauna._glyph("Z")):
        for gx, bit in enumerate(row):
            if bit == "1":
                d.rectangle((px + gx * cell, py + gy * cell,
                             px + gx * cell + cell - 1, py + gy * cell + cell - 1), fill=col)


def _burst(d: ImageDraw.ImageDraw, k: float, cx: float, cy: float, radius: float,
           alpha: float, colors: list[tuple[int, int, int]]) -> None:
    if alpha <= 0.03:
        return
    a = max(0, min(255, int(255 * alpha)))
    for i in range(10):
        ang = i * (2.0 * math.pi / 10.0) + 0.35
        r = radius * (0.75 + 0.25 * (i % 2))
        px = (cx + math.cos(ang) * r) * k
        py = (cy + math.sin(ang) * r * 0.8) * k
        col = colors[i % len(colors)]
        sz = max(1.0, (1.8 - 0.9 * (radius / 30.0)) * k)
        d.rectangle((px - sz, py - sz, px + sz, py + sz),
                    fill=(col[0], col[1], col[2], a))
    ring = radius * 0.55
    for i in range(6):
        ang = i * (2.0 * math.pi / 6.0)
        px = (cx + math.cos(ang) * ring) * k
        py = (cy + math.sin(ang) * ring * 0.8) * k
        col = colors[(i + 1) % len(colors)]
        d.rectangle((px - 1.2 * k, py - 0.6 * k, px + 1.2 * k, py + 0.6 * k),
                    fill=(col[0], col[1], col[2], int(a * 0.8)))


def _sway_frame(arr: np.ndarray, t: float, T: float, k: float,
                amp: float = 2.0, dxa: float = 0.9, dya: float = 0.8) -> tuple[np.ndarray, float]:
    """Slow pub sway + one hiccup jolt, periodic over T. Returns (image, flash)."""
    th = 2.0 * math.pi * t / T
    H, W = arr.shape[:2]
    # Cosine terms: zero offset and zero speed at frame 0, so the seam is smooth.
    dx0 = dxa * k * (math.cos(th) - 1.0) + 0.35 * k * (math.cos(3.0 * th) - 1.0)
    dy0 = dya * k * (math.cos(2.0 * th) - 1.0)
    shear = amp * k * (math.cos(th) - 1.0)
    flash = 1.0
    t_h = 0.6 * T
    tau = t - t_h
    if 0.0 <= tau < 0.10 * T:
        env = math.exp(-42.0 * tau / T) * (1.0 - tau / (0.10 * T)) ** 0.6
        dx0 += 4.5 * k * env * math.sin(40.0 * tau)
        dy0 -= 2.6 * k * env * abs(math.cos(40.0 * tau))
        shear += 3.4 * k * env * math.sin(32.0 * tau)
        # No brightness flash: even a small full-screen white pop read as a
        # flashing frame, so the hiccup is carried by the jolt motion only.
        flash = 1.0
    yy = np.arange(H)
    sy = np.clip(np.round(yy - dy0).astype(int), 0, H - 1)
    row_shift = np.round(dx0 + shear * (yy - H / 2.0) / (H / 2.0)).astype(int)
    xx = np.arange(W)[None, :]
    sx = np.clip(xx - row_shift[:, None], 0, W - 1)
    out = arr[sy[:, None], sx]
    return out, flash


def _classic_frame(ctx: dict, t: float, T: float) -> np.ndarray:
    """Old abstract covers: same family of motion, no scene anchors."""
    base = ctx["base"]
    L, k = ctx["L"], ctx["k"]
    th = 2.0 * math.pi * t / T
    arr = base.copy()
    # glow pulse on the brightest spot
    pulse = 0.10 + 0.05 * (1.0 - math.cos(2.0 * th))
    arr += ctx["classic_glow"][..., None] * np.array([255, 236, 180], dtype=np.float32) * pulse
    # slow colour breath
    arr *= (1.0 + 0.012 * (1.0 - math.cos(2.0 * th)))

    ov = Image.new("RGBA", (L, L), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    # diagonal light sheen sweeping across once per loop
    cx = ((t / T) % 1.0) * (L + 140 * k) - 70 * k
    yy, xx = np.mgrid[0:L, 0:L].astype(np.float32)
    diag = (xx - cx) + (yy - L * 0.35) * 0.55
    sheen = np.exp(-(diag / (10.0 * k)) ** 2) * 0.10
    arr += sheen[..., None] * np.array([235, 242, 255], dtype=np.float32)
    # sparkles and notes drifting
    for (sx, sy, ss, ph, speed, col) in ctx["sparkles"]:
        tw = max(0.0, math.sin(th * speed + ph)) ** 3
        _draw_sparkle(d, k, sx, sy, ss, col, tw)
    for i, (x, y, ph, sc, col) in enumerate(ctx["notes"]):
        p = (t / T * 2.0 + ph) % 1.0
        a = math.sin(math.pi * p) ** 0.8
        nx = x + 6.0 * math.sin(2.0 * math.pi * (p + i * 0.2))
        ny = 236.0 - 70.0 * p - i * 8.0
        _draw_note(d, k, nx, ny, sc, col, a)
    ov_arr = np.asarray(ov, dtype=np.float32)
    a = ov_arr[..., 3:4] / 255.0
    arr = arr * (1.0 - a) + ov_arr[..., :3] * a
    arr, flash = _sway_frame(arr, t, T, k, amp=2.4, dxa=1.1, dya=1.0)
    arr *= flash
    # glitch flash strips
    ph = (t / T) % 1.0
    if 0.42 <= ph <= 0.47:
        H, W = arr.shape[:2]
        shift = max(1, int(round(3.0 * k)))
        for (ya, yb) in ((0.28, 0.32), (0.60, 0.64)):
            y0, y1 = int(ya * H), int(yb * H)
            arr[y0:y1] = np.roll(arr[y0:y1], shift, axis=1)
    # scanline sweep + soft scanlines + vignette
    yv = np.arange(L, dtype=np.float32)[:, None]
    yc = (((t / T) * 2.0) % 1.0) * (L + 100 * k) - 50 * k
    band = np.exp(-((yv - yc) / (9.0 * k)) ** 2) * 0.06
    arr += band[..., None] * np.array([190, 205, 255], dtype=np.float32)
    arr *= ctx["vig"]
    arr[1::3] *= SCANLINE_DARK
    return np.clip(arr, 0, 255).astype(np.uint8)


def _render_frame_v1(ctx: dict, t: float) -> np.ndarray:
    """Render one real frame (RGB uint8) at time t seconds; t=0 equals t=LOOP_S."""
    if ctx["kind"] == "classic":
        return _classic_frame(ctx, t, LOOP_S)
    base, L, k = ctx["base"], ctx["L"], ctx["k"]
    T = LOOP_S
    th = 2.0 * math.pi * t / T
    arr = base.copy()

    def box(rect, f=3):
        return (_P(rect[0], k), _P(rect[1], k), _P(rect[2], k), _P(rect[3], k)), max(1, _P(f, k))

    # ---- body breathing, tails, ears (sauna) --------------------------------
    if ctx["sleep_body"] is not None:
        b, f = box(ctx["sleep_body"], 4)
        warp_patch(arr, b, 0, _P(0.8 * math.sin(2.0 * th + 0.4), k), f)
    if ctx["husky_body"] is not None:
        b, f = box(ctx["husky_body"], 4)
        warp_patch(arr, b, _P(0.25 * math.sin(th + 0.2), k),
                   _P(0.9 * math.sin(2.0 * th + 0.5), k), f)
    if ctx["husky_ear"] is not None:
        tau = t - 0.225 * T
        if 0.0 <= tau <= 0.07 * T:
            ear_dx = 2.0 * math.sin(tau / (0.07 * T) * 2.0 * math.pi) * math.sin(math.pi * tau / (0.07 * T))
            b, f = box(ctx["husky_ear"], 2)
            warp_patch(arr, b, _P(ear_dx, k), _P(-0.5 * abs(ear_dx), k), f)
    if ctx["husky_tail"] is not None:
        b, f = box(ctx["husky_tail"], 3)
        warp_patch(arr, b, _P(2.8 * math.sin(4.0 * th + 0.5), k),
                   _P(0.9 * math.sin(8.0 * th + 0.2), k), f)
    if ctx["cat_tail"] is not None:
        tau = t - 0.44 * T
        flick = 0.0
        if 0.0 <= tau <= 0.067 * T:
            flick = 3.0 * math.sin(tau / (0.067 * T) * 2.0 * math.pi) * math.sin(math.pi * tau / (0.067 * T))
        b, f = box(ctx["cat_tail"], 2)
        warp_patch(arr, b, _P(1.8 * math.sin(3.0 * th + 0.3) + flick, k),
                   _P(0.6 * math.cos(6.0 * th), k), f)
    if ctx["cat_body"] is not None:
        b, f = box(ctx["cat_body"], 3)
        warp_patch(arr, b, 0, _P(0.6 * math.sin(2.0 * th + 1.3), k), f)

    # dogs: gentle bob + a hiccup jump from the stump puppy
    t_hic = 0.358 * T
    tau_dog = t - t_hic
    hic_env = math.exp(-48.0 * max(0.0, tau_dog) / T) if 0.0 <= tau_dog < 0.092 * T else 0.0
    for i, dog in enumerate(ctx["dogs"]):
        b, f = box(dog["box"], 3)
        dy = 1.2 * math.sin(2.0 * th + dog["phase"])
        dx = 0.4 * math.sin(th + dog["phase"])
        if dog.get("stump") and hic_env > 0:
            dy -= 3.4 * hic_env * abs(math.sin(34.0 * tau_dog))
            dx += 1.2 * hic_env * math.sin(30.0 * tau_dog)
        warp_patch(arr, b, _P(dx, k), _P(dy, k), f)

    # bottles and cans rock on their bases
    for bspec in ctx["bottle_boxes"]:
        b, f = box(bspec["box"], 2)
        shift = bspec["amp"] * math.sin(3.0 * th + bspec["phase"])
        if hic_env > 0:
            shift += 2.4 * hic_env * math.sin(34.0 * tau_dog + 0.4)
        shear_patch(arr, base, b, shift * k, f)

    # bubbles bob in place
    for bub in ctx["bubbles"]:
        b, f = box(bub["box"], 2)
        warp_patch(arr, b, _P(0.6 * math.sin(th + bub["phase"]), k),
                   _P(1.2 * math.sin(2.0 * th + bub["phase"]), k), f)

    # ---- additive light: face halo, window lamp, cat fire, bubbles pop glow --
    halo = 0.07 + 0.07 * math.sin(2.0 * th + 0.7)
    arr += ctx["halo"][..., None] * ctx["halo_col"] * halo
    win = 0.055 + 0.035 * math.sin(7.0 * th + 0.2) + 0.02 * math.sin(11.0 * th + 1.2)
    arr += ctx["window_mask"][..., None] * np.array([255, 150, 40], dtype=np.float32) * win
    if ctx.get("fire_glow") is not None:
        fire = 0.12 + 0.07 * math.sin(5.0 * th + 0.6) + 0.05 * math.sin(9.0 * th)
        arr += ctx["fire_glow"][..., None] * np.array([255, 150, 50], dtype=np.float32) * fire

    # ---- overlays: smoke, eyelids, stars, sparkles, notes, bubbles, bursts --
    ov = Image.new("RGBA", (L, L), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    # chimney smoke: five puffs rise up-left and fade in and out
    smoke_col = (232, 236, 246) if ctx["day"] else (132, 110, 152)
    smoke_hi = (255, 255, 255) if ctx["day"] else (176, 156, 196)
    for i in range(5):
        p = (t / T + i / 5.0) % 1.0
        if p <= 0.02 or p >= 0.96:
            continue
        sx = 97.0 - 36.0 * p + 2.0 * math.sin(2.0 * math.pi * (p * 2.0 + i * 0.23))
        sy = 103.0 - 43.0 * p
        rr = 2.6 + 4.2 * p
        alpha = 0.62 * (math.sin(math.pi * p) ** 0.75) * (1.0 - 0.3 * p)
        a = max(0, min(255, int(255 * alpha)))
        d.ellipse(((sx - rr) * k, (sy - rr) * k, (sx + rr) * k, (sy + rr) * k),
                  fill=(smoke_col[0], smoke_col[1], smoke_col[2], a))
        d.ellipse(((sx - rr * 0.45) * k, (sy - rr * 0.55) * k,
                   (sx + rr * 0.15) * k, (sy - rr * 0.05) * k),
                  fill=(smoke_hi[0], smoke_hi[1], smoke_hi[2], int(a * 0.55)))

    # eyelids: closed on two short blink windows (about 0.24 s each)
    if ctx.get("blink"):
        fc = ctx["pal"]["moon_face"]
        skin = ctx["pal"]["moon"]
        cx, cy = ctx["face_cx"], ctx["face_cy"]
        ex1, ex2, ey = cx - 7.5, cx + 7.5, cy - 3.0
        closed = False
        for (b0, b1) in ((0.17 * T, 0.21 * T), (0.835 * T, 0.875 * T)):
            if b0 <= t <= b1:
                closed = True
        if closed:
            eyes = [ex2] if ctx["face"] == "wink" else [ex1, ex2]
            for ex in eyes:
                d.ellipse(((ex - 4.5) * k, (ey - 4.0) * k, (ex + 4.5) * k, (ey + 3.8) * k),
                          fill=(skin[0], skin[1], skin[2], 255))
                pts = [(ex - 3.8, ey + 0.2), (ex - 2.2, ey + 1.9), (ex, ey + 2.7),
                       (ex + 2.2, ey + 1.9), (ex + 3.8, ey + 0.2)]
                width = max(1, int(round(1.9 * k)))
                d.line([(px * k, py * k) for px, py in pts],
                       fill=(fc[0], fc[1], fc[2], 255), width=width, joint="curve")
                d.rectangle(((ex - 3.8) * k, (ey + 0.9) * k, (ex - 2.8) * k, (ey + 1.6) * k),
                            fill=(fc[0], fc[1], fc[2], 255))
                d.rectangle(((ex + 2.8) * k, (ey + 0.9) * k, (ex + 3.8) * k, (ey + 1.6) * k),
                            fill=(fc[0], fc[1], fc[2], 255))

    # twinkling stars and one shooting star (night only)
    for (sx, sy, ss, ph, speed, col) in ctx["stars"]:
        tw = 0.25 + 0.75 * max(0.0, math.sin(th * speed + ph)) ** 2
        _draw_sparkle(d, k, sx, sy, ss, col, tw * 0.9)
    if ctx.get("shoot"):
        ph = (t / T) % 1.0
        if 0.52 <= ph <= 0.60:
            f = (ph - 0.52) / 0.08
            x0, y0 = 148.0 + 44.0 * f, 62.0 + 26.0 * f
            for j in range(6):
                a = max(0.0, 1.0 - abs(f * 6 - j) / 3.0) * (1.0 - 0.25 * f)
                if a > 0.05:
                    _draw_sparkle(d, k, x0 - j * 2.4, y0 - j * 1.4, 1.8 - j * 0.16,
                                  (250, 244, 214), a)

    # sparkles
    for (sx, sy, ss, ph, speed, col) in ctx["sparkles"]:
        tw = max(0.0, math.sin(th * speed + ph)) ** 3
        _draw_sparkle(d, k, sx, sy, ss, col, tw)

    # music notes drifting up
    for i, (x, y, ph, sc, col) in enumerate(ctx["notes"]):
        p = (t / T * 2.0 + ph) % 1.0
        a = (math.sin(math.pi * p) ** 0.8) * 0.95
        nx = x + 5.0 * math.sin(2.0 * math.pi * (p + i * 0.2))
        ny = y - 36.0 * p
        _draw_note(d, k, nx, ny, sc, col, a)

    # fireflies drifting near the ground
    for i, (fx, fy, ax, ay, ph) in enumerate(ctx["flies"]):
        x = fx + ax * math.sin(th + ph)
        y = fy + ay * math.sin(2.0 * th + ph * 1.3)
        a = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(3.0 * th + ph)) ** 2
        cx, cy = x * k, y * k
        d.ellipse((cx - 3.2 * k, cy - 3.2 * k, cx + 3.2 * k, cy + 3.2 * k),
                  fill=(255, 226, 130, int(70 * a)))
        d.ellipse((cx - 1.2 * k, cy - 1.2 * k, cx + 1.2 * k, cy + 1.2 * k),
                  fill=(255, 244, 190, int(255 * a)))

    # cat fire sparks flicker
    if ctx["cat"]:
        for i in range(6):
            sx = 56.0 + (i * 5.3) % 26.0
            sy = 144.0 - (i * 3.7) % 14.0
            tw = max(0.0, math.sin(4.0 * th + i * 1.3)) ** 2
            _draw_sparkle(d, k, sx, sy, 1.5 + (i % 2) * 0.5,
                          C["fire_y"] if i % 2 else C["fire_w"], tw)

    # rising Zzz for the sleepy scene
    if ctx["sleep"]:
        for ai, (ax, ay) in enumerate(ctx.get("zzz_spots", [])):
            for j in range(3):
                p = (t / T + j / 3.0 + ai * 0.23) % 1.0
                a = math.sin(math.pi * p) ** 0.8 * 0.9
                zx = ax + j * 4.5 + 2.0 * math.sin(2.0 * math.pi * (p + ai * 0.2))
                zy = ay - j * 5.0 - 15.0 * p
                _draw_pixel_z(d, k, zx, zy, max(1, int(round(1.1 * k))), C["cream"], a)

    # bubble pop bursts
    for bub in ctx["bubbles"]:
        pop_t = bub.get("pop")
        if pop_t is None:
            continue
        tau = t - pop_t
        if 0.0 <= tau <= 0.077 * T:
            f = tau / (0.077 * T)
            _burst(d, k, bub["cx"], bub["cy"], 8.0 + 22.0 * f, (1.0 - f) ** 0.8,
                   [(246, 238, 214), (250, 232, 150), (255, 255, 240), (140, 222, 240)])

    # dog pack hiccup bubble: pops up, jiggles and bursts
    pb = ctx.get("pack_bubble")
    if pb is not None:
        bx, by, bf = pb
        tau = t - bf * T
        if 0.0 <= tau <= 0.103 * T:
            if tau < 0.02 * T:
                a = tau / (0.02 * T)
            elif tau > 0.083 * T:
                a = max(0.0, 1.0 - (tau - 0.083 * T) / (0.02 * T))
            else:
                a = 1.0
            hop = -2.0 * math.sin(math.pi * min(1.0, tau / (0.083 * T)))
            _draw_mini_bubble(d, k, bx + 0.8 * math.sin(tau / T * 180.0), by + hop, "HIC!",
                              int(255 * a), tail_to=(238.0, 240.0 + hop))
            if tau > 0.067 * T:
                f = (tau - 0.067 * T) / (0.036 * T)
                _burst(d, k, bx, by, 8.0 + 18.0 * f, (1.0 - f) ** 0.8,
                       [(246, 238, 214), (250, 232, 150), (255, 255, 240)])

    # composite overlay
    ov_arr = np.asarray(ov, dtype=np.float32)
    a = ov_arr[..., 3:4] / 255.0
    arr = arr * (1.0 - a) + ov_arr[..., :3] * a

    # ---- whole-picture motion: sway, hiccup, glitch, scan sweep, screen -----
    arr, flash = _sway_frame(arr, t, T, k, amp=2.0, dxa=0.9, dya=0.8)
    if flash != 1.0:
        arr *= flash
    ph = (t / T) % 1.0
    if 0.42 <= ph <= 0.47:
        H, W = arr.shape[:2]
        shift = max(1, int(round(3.0 * k)))
        for (ya, yb) in ((0.30, 0.34), (0.62, 0.66)):
            y0, y1 = int(ya * H), int(yb * H)
            arr[y0:y1] = np.roll(arr[y0:y1], shift, axis=1)
    yv = np.arange(L, dtype=np.float32)[:, None]
    yc = (((t / T) * 2.0) % 1.0) * (L + 30 * k) - 15 * k
    band = np.exp(-((yv - yc) / (9.0 * k)) ** 2) * 0.055
    arr += band[..., None] * np.array([190, 205, 255], dtype=np.float32)
    arr *= ctx["vig"]
    arr[1::3] *= SCANLINE_DARK
    return np.clip(arr, 0, 255).astype(np.uint8)



# ===========================================================================
# Engine v2: clean plates, every text in a seamless loop, animated sun/moon,
# per-scene motion recipes
# ===========================================================================

_MOTION = {
    "night_sauna": (2.0, 0.9, 0.8, True),
    "day_lake": (1.4, 0.8, 0.6, False),
    "sauna_inside": (1.0, 0.5, 0.5, False),
    "last_call_bar": (1.2, 0.6, 0.5, True),
    "cat_roof": (1.6, 0.8, 0.7, False),
    "ice_fishing": (1.0, 0.6, 0.5, False),
    "campfire": (0.8, 0.4, 0.5, False),
    "bus_stop_snow": (1.2, 0.7, 0.6, False),
    "aurora_sky": (0.7, 0.4, 0.4, False),
    "sauna_stove": (0.9, 0.4, 0.5, False),
    "snow_fight": (2.2, 1.1, 0.9, True),
    "moon_canoe": (1.5, 0.9, 0.7, False),
    "sauna_picnic": (1.8, 1.0, 0.8, True),
    "snow_sled": (2.1, 1.1, 0.9, True),
    "night_hot_tub": (1.0, 0.5, 0.6, False),
    "jalka_kylpy": (1.4, 0.7, 0.7, False),
    "pixel_paradise": (1.8, 1.0, 0.8, True),
    "doom_punk": (1.8, 0.9, 0.8, False),
    "comet_sauna": (1.6, 0.7, 0.6, False),
}

_SCENE_FX = {
    "night_sauna": ["chimney smoke", "window lamp flicker", "twinkling stars", "shooting star",
                    "fireflies", "sparkles", "notes drift", "pub sway and hiccup"],
    "day_lake": ["lake ripples", "dock bob", "sparkles", "notes drift", "soft day sway"],
    "sauna_inside": ["steam puffs", "stove embers", "window light breath", "sparkles", "warm sway"],
    "last_call_bar": ["neon sign pulse", "bar lamp flicker", "sparkles", "notes drift", "tipsy sway"],
    "cat_roof": ["chimney smoke", "lantern glow", "cat and owl bob", "sparkles", "roof sway"],
    "ice_fishing": ["ice glints", "fishing float bob", "sparkles", "cold air sway"],
    "campfire": ["campfire flames and sparks", "fire smoke drift", "fireflies", "sparkles", "soft sway"],
    "bus_stop_snow": ["falling snow", "lamp glow breathing", "sparkles", "cold wind sway"],
    "aurora_sky": ["aurora waves moving", "falling snow", "shooting star", "sparkles", "slow sway"],
    "sauna_stove": ["stove glow and steam", "hot stone embers", "sparkles", "warm sway"],
    "snow_fight": ["flying snowballs", "falling snow", "snow splats", "sparkles", "fast snow sway"],
    "moon_canoe": ["lake ripples", "dock and canoe bob", "fireflies", "shooting star", "sparkles", "notes drift"],
    "sauna_picnic": ["day birds drift", "sparkles", "notes drift", "fireflies", "soft day sway"],
    "snow_sled": ["falling snow", "snow sparkle", "chimney smoke", "sparkles", "cold wind sway"],
    "night_hot_tub": ["hot tub steam", "window lamp flicker", "twinkling stars", "shooting star", "fireflies", "sparkles"],
    "jalka_kylpy": ["steam puffs from hot sauna rocks", "rock embers", "moon puke drip and blink",
                    "tub water ripples", "warm sauna sway"],
    "pixel_paradise": ["disco ball glints", "laser sweep", "dance floor light pulses",
                       "speaker thump", "notes drift", "party hip sway"],
    "doom_punk": ["CRT screen glow and scan sweep", "PC speaker sound waves",
                  "falling snow", "twinkling stars", "chimney smoke",
                  "notes drift", "punk pogo sway"],
    "comet_sauna": ["nebula drift parallax", "drifting ice chunks", "far dust parallax",
                    "spiral galaxy glints", "planet ring glints", "comet tail particles",
                    "lightning strikes", "zero-g floating sauna gear", "glowing hot spring pool",
                    "rising pool bubbles", "chimney smoke", "pool steam", "space motes",
                    "twinkling stars", "shooting star", "notes drift"],
}


def _ptw(text: str, cell: int, spacing: int = 1) -> int:
    text = str(text or "").upper()
    if not text:
        return 0
    total = sum(len(art_sauna._glyph(ch)[0]) * cell for ch in text)
    return total + max(0, len(text) - 1) * spacing * cell


def _fit_px(text: str, maxw: int, pref: int) -> tuple[int, int]:
    text = str(text or "").upper()
    for sp in (1, 0):
        for cell in range(max(1, pref), 0, -1):
            if _ptw(text, cell, sp) <= maxw:
                return cell, sp
    return 1, 0


def _col_a(col, alpha: float):
    a = max(0, min(255, int(round(255 * float(alpha)))))
    return (int(col[0]), int(col[1]), int(col[2]), a)


def _blit_text_px(d: ImageDraw.ImageDraw, text: str, xs: int, y0: int, cell: int,
                  spacing: int, col) -> None:
    cur = xs
    for ch in text:
        rows = art_sauna._glyph(ch)
        gw = len(rows[0])
        for ry, row in enumerate(rows):
            run = 0
            for rx in range(gw + 1):
                on = rx < gw and row[rx] == "1"
                if on:
                    run += 1
                elif run:
                    xa = cur + (rx - run) * cell
                    d.rectangle((xa, y0 + ry * cell, xa + run * cell - 1, y0 + ry * cell + cell - 1),
                                fill=col)
                    run = 0
        cur += (gw + spacing) * cell


def _draw_text_px(d: ImageDraw.ImageDraw, text: str, cx: float, y: float, cell: int,
                  color, alpha: float, spacing: int = 1, shadow: bool = True) -> None:
    if alpha <= 0.015 or not str(text or "").strip():
        return
    text = str(text).upper()
    w = _ptw(text, cell, spacing)
    xs = int(round(cx - w / 2.0))
    yy = int(round(y))
    if shadow:
        off = max(1, cell // 2)
        _blit_text_px(d, text, xs + off, yy + off, cell, spacing,
                      _col_a((18, 16, 30), alpha * 0.9))
    _blit_text_px(d, text, xs, yy, cell, spacing, _col_a(color, alpha))


def _smooth(x: float) -> float:
    x = max(0.0, min(1.0, float(x)))
    return x * x * (3.0 - 2.0 * x)


def _ease_back(x: float) -> float:
    x = max(0.0, min(1.0, float(x)))
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * (x - 1.0) ** 3 + c1 * (x - 1.0) ** 2


def _text_state(spec: dict, ph: float) -> tuple[float, float, float]:
    """Periodic pop/bob/fade state. Frame 0 and frame T return the same state."""
    if spec.get("kind") == "bubble":
        q = (ph * float(spec.get("cycles") or 2) + float(spec.get("phase") or 0.0)) % 1.0
        rise = float(spec.get("rise") or 0.16)
        fall = float(spec.get("fall") or 0.20)
        # All bubbles rest at the seam: smooth zero at frame 0 and frame T.
        gate = _smooth(min(1.0, ph / 0.04)) * _smooth(min(1.0, (1.0 - ph) / 0.04))
        if q < rise:
            return _smooth(q / rise) * gate, 0.55 + 0.45 * _ease_back(q / rise), q
        if q > 1.0 - fall:
            return (1.0 - _smooth((q - (1.0 - fall)) / fall)) * gate, 1.0, q
        return gate, 1.0, q
    start = float(spec.get("start") or 0.02)
    dur = float(spec.get("dur") or 0.90)
    q = (ph - start) / dur
    if q <= 0.0 or q >= 1.0:
        return 0.0, 0.0, q
    rise = float(spec.get("rise") or 0.16)
    fall = float(spec.get("fall") or 0.14)
    if q < rise:
        return _smooth(q / rise), 0.75 + 0.25 * _ease_back(q / rise), q
    if q > 1.0 - fall:
        return 1.0 - _smooth((q - (1.0 - fall)) / fall), 1.0, q
    return 1.0, 1.0, q


def _make_text_specs(ctx: dict) -> list[dict]:
    """Every piece of text on the art, with its loop envelope."""
    C = art_sauna.C
    L, k = ctx["L"], ctx["k"]
    day = bool(ctx.get("day"))
    cover = bool(ctx.get("cover"))
    plan = ctx.get("plan_data") or {}
    specs: list[dict] = []

    def text_spec(text, x, y, cell, color, group, idx=0, shadow=True, spacing=1,
                  start=0.02, dur=0.90, rise=0.16, fall=0.14, bob=1.2):
        specs.append({"kind": "text", "text": str(text or "").upper(), "x": x, "y": y,
                      "cell": max(1, int(cell)), "spacing": int(spacing), "color": color,
                      "group": group, "idx": idx, "shadow": shadow, "start": start,
                      "dur": dur, "rise": rise, "fall": fall, "bob_amp": bob,
                      "bob_cycles": 2, "bob_phase": idx * 0.9 + (0.4 if group == "title" else 0.0)})

    # top title block
    tiny = "SAUNA / SUN / SOUL" if day else "SAUNA / BEER / SOUL"
    text_spec(tiny, L / 2.0, 3 * k, max(1, round(1 * k)), C["gold"], "title", 0, bob=0.9)
    text_spec("CTRL-V", L / 2.0, 12 * k, max(1, round(3 * k)), C["cream"], "title", 1, bob=1.0)
    line = "DAY SAUNA RADIO" if day else "NIGHT SAUNA RADIO"
    cl, sp = _fit_px(line, int(round(264 * k)), max(1, round(2 * k)))
    text_spec(line, L / 2.0, 38 * k, cl, C["orange"], "title", 2, spacing=sp, bob=1.2)

    # cover funny line (the board stays in the clean plate; the text loops)
    if cover and plan.get("funny"):
        cl, sp = _fit_px(plan["funny"], int(round(276 * k)), max(1, round(1 * k)))
        text_spec(plan["funny"], L / 2.0, 262 * k, cl, C["gold"], "funny", 3,
                  spacing=sp, start=0.05, dur=0.86, bob=1.0)

    # signs
    sign_col_map = {"neon": (255, 120, 186), "wood": C["wood_dark"], "board": C["bubble_line"]}
    for i, spec in enumerate(plan.get("signs") or []):
        style = spec.get("style") or "wood"
        cell = max(1, round(int(spec.get("cell") or 1) * k))
        text_spec(spec.get("text") or "", spec["x"] * k, spec["y"] * k, cell,
                  sign_col_map.get(style, C["wood_dark"]), "sign", i, spacing=1,
                  start=0.03, dur=0.89, rise=0.14, fall=0.12, bob=1.0)

    # bottom caption
    caption = plan.get("caption") or ("SLAVE ART" if ctx["kind"] == "classic2" else "")
    if ctx["kind"] == "classic2":
        caption = str(ctx.get("entry", {}).get("title") or "SLAVE ART")
    if caption:
        band_px = int(round(284 * k))
        cl, sp = _fit_px(caption, int(round(282 * k)), max(1, round(2 * k)))
        top = band_px + max(1, (L - band_px - 7 * cl) // 2)
        text_spec(caption, L / 2.0, top, cl, C["cream"], "caption", 4, spacing=sp,
                  start=0.02, dur=0.91, rise=0.16, fall=0.14, bob=1.4)

    # bubbles
    for i, b in enumerate(plan.get("bubbles") or []):
        specs.append({"kind": "bubble", "text": str(b.get("text") or "").upper(),
                      "x": float(b["x"]), "y": float(b["y"]),
                      "tx": float(b.get("tx", b["x"])), "ty": float(b.get("ty", b["y"])),
                      "owner": b.get("owner") or "",
                      "cycles": 2, "phase": i * 0.19 + 0.05,
                      "rise": 0.16, "fall": 0.20, "bob_amp": 2.4,
                      "bob_cycles": 2 if i % 2 == 0 else 3, "bob_phase": i * 1.1})
    return specs


def _shift_mask(mask: np.ndarray, dx: int, dy: int) -> np.ndarray:
    dx, dy = int(round(dx)), int(round(dy))
    if dx == 0 and dy == 0:
        return mask
    h, w = mask.shape[:2]
    out = np.zeros_like(mask)
    sx0, sx1 = max(0, -dx), min(w, w - dx)
    sy0, sy1 = max(0, -dy), min(h, h - dy)
    if sx1 <= sx0 or sy1 <= sy0:
        return out
    out[sy0 + dy:sy1 + dy, sx0 + dx:sx1 + dx] = mask[sy0:sy1, sx0:sx1]
    return out


def _build_text_specs(ctx: dict) -> None:
    ctx["text_specs"] = _make_text_specs(ctx)


def build_context(entry: dict, gallery_dir: Path | None = None) -> dict:
    """Read one gallery art and precompute the clean plate, anchors and text loop."""
    folder = Path(gallery_dir or GALLERY_DIR)
    png = folder / str(entry.get("file") or "")
    style = str(entry.get("style") or "")
    slug = slug_for(entry)
    if style != "sauna":
        image = Image.open(png).convert("RGB")
        width = image.width
        L = 300 if width >= 900 else 256
        if image.size != (L, L):
            image = image.resize((L, L), Image.NEAREST)
        base = np.asarray(image, dtype=np.float32).copy()
        k = L / 300.0
        rng = random.Random(f"{slug}|{ANIM_VERSION}")
        Y, X = np.mgrid[0:L, 0:L].astype(np.float32)
        dxn = (X - L / 2.0) / (L / 2.0)
        dyn = (Y - L / 2.0) / (L / 2.0)
        luma = 0.299 * base[..., 0] + 0.587 * base[..., 1] + 0.114 * base[..., 2]
        thr = float(luma.max()) * 0.86
        ys, xs = np.nonzero(luma >= max(1.0, thr))
        cx, cy = (150.0, 150.0) if len(xs) == 0 else (float(np.median(xs)) / k, float(np.median(ys)) / k)
        ctx = {
            "entry": entry, "slug": slug, "L": L, "k": k, "base": base,
            "sauna": False, "day": False, "kind": "classic2", "cover": False,
            "width": width, "rng": rng, "Y": Y, "X": X,
            "vig": (1.0 - 0.10 * np.clip((dxn * dxn + dyn * dyn) / 2.0, 0.0, 1.0) ** 1.2)[..., None],
            "classic_cx": cx, "classic_cy": cy,
            "classic_glow": _radial_mask(Y, X, k, cx, cy, 0.0, 70.0),
            "sparkles": [(rng.uniform(24, 276), rng.uniform(70, 250), rng.uniform(1.8, 3.0),
                          rng.uniform(0, 6.28), rng.choice([3, 4, 5]),
                          rng.choice(list(art_sauna.C["spark"]) + [art_sauna.C["gold"]]))
                         for _ in range(6)],
            "notes": [(52.0 + i * 78.0, 232.0, i * 0.3 + 0.08, 1.0, art_sauna.C["note"][i % 4])
                      for i in range(3)],
            "effects": ["title text pop bob fade loop", "glow pulse", "hiccup bounce",
                        "light sheen", "scanline sweep", "glitch flash", "sparkles", "notes drift"],
            "recipe": "classic2", "motion": (2.4, 1.1, 1.0, True),
        }
        _build_text_specs(ctx)
        return ctx

    # --- sauna scene v2: clean text-free plate from the real plan -------
    prompt = str(entry.get("prompt") or entry.get("title") or "night sauna")
    title = str(entry.get("title") or slug)
    seed = int(entry.get("seed") or (int(hashlib.sha256(slug.encode()).hexdigest()[:8], 16)))
    cover = entry.get("kind") == "cover"
    clean = art_sauna.render_clean(prompt, title, seed, cover=cover, L=300)
    base = np.asarray(clean["image"], dtype=np.float32).copy()
    plan_data = clean["plan"]
    anchors = clean["anchors"]
    pal = anchors["palette"]
    scene_key = anchors.get("scene_key") or plan_data.get("scene_key") or "night_sauna"
    day = bool(plan_data.get("day"))
    L = 300
    k = 1.0
    Y, X = np.mgrid[0:L, 0:L].astype(np.float32)
    dxn = (X - L / 2.0) / (L / 2.0)
    dyn = (Y - L / 2.0) / (L / 2.0)
    rng = random.Random(f"{slug}|{scene_key}|{ANIM_VERSION}")
    motion = _MOTION.get(scene_key) or (1.2, 0.6, 0.5, False)
    effects = [
        "seamless loop", "text pop, bob and fade loop",
        "sun face blink" if day else "moon face blink",
        "sun glow breathing" if day else "moon glow breathing",
        "sun slow bob" if day else "moon slow bob",
        "sun rays turn" if day else "moon craters drift",
        "sun colour breathes" if day else "moon colour breathes",
        "character bob and breathe", "bottles and cans wobble",
    ]
    if plan_data.get("signs"):
        effects.append("sign text loop")
    if plan_data.get("bubbles"):
        effects.append("bubbles pop bob and fade in a loop")
    if plan_data.get("funny"):
        effects.append("funny line text loop")
    if plan_data.get("sleep"):
        effects.append("sleepy breathing and rising Zzz")
    effects.extend(_SCENE_FX.get(scene_key) or ["sparkles", "notes drift"])
    effects.extend(["scanline sweep", "vignette"])
    ctx: dict = {
        "entry": entry, "slug": slug, "L": L, "k": k, "base": base,
        "sauna": True, "day": day, "kind": "sauna2", "scene_key": scene_key,
        "recipe": plan_data.get("recipe") or ("scene2:" + scene_key),
        "cover": cover, "width": int(entry.get("width") or 300),
        "plan_data": plan_data, "anchors": anchors, "pal": pal,
        "sleep": bool(plan_data.get("sleep")),
        "bubbles": list(plan_data.get("bubbles") or []),
        "texts_loop": True,
        "face": plan_data.get("face") or "happy",
        "level": int(plan_data.get("level") or 2),
        "motion": motion, "effects": effects, "rng": rng, "Y": Y, "X": X,
        "vig": (1.0 - 0.10 * np.clip((dxn * dxn + dyn * dyn) / 2.0, 0.0, 1.0) ** 1.2)[..., None],
        "stars": [], "sparkles": [], "notes": [], "flies": [],
        "snowflakes": [], "snowballs": [],
    }
    face = anchors.get("face") or {"cx": 248.0, "cy": 74.0, "r": 20.0, "day": day}
    ctx["face_anchor"] = face
    ctx["halo"] = _radial_mask(Y, X, k, face["cx"], face["cy"] - 2.0, 0.0, face["r"] + 26.0)
    ctx["halo_col"] = (np.array([255, 212, 110], dtype=np.float32) if day
                       else (np.array([150, 212, 240], dtype=np.float32) if scene_key == "comet_sauna"
                             else np.array([214, 190, 150], dtype=np.float32)))
    if anchors.get("window"):
        x0, y0, x1, y1 = anchors["window"]
        ctx["window_mask"] = _rect_mask(Y, X, k, x0, y0, x1, y1, feather=6)
    else:
        ctx["window_mask"] = None
    if isinstance(anchors.get("fire"), dict):
        fire = anchors["fire"]
        ctx["fire_mask"] = _radial_mask(Y, X, k, fire["cx"], fire["cy"], 0.0, float(fire.get("r") or 40.0))
        ctx["fire_anchor"] = fire
    else:
        ctx["fire_mask"] = None
        ctx["fire_anchor"] = None
    night_star_scenes = ("night_sauna", "cat_roof", "campfire", "aurora_sky",
                         "moon_canoe", "snow_sled", "night_hot_tub", "doom_punk",
                         "comet_sauna")
    if not day and scene_key in night_star_scenes:
        stars = []
        for _ in range(14):
            for _try in range(20):
                sx, sy = rng.uniform(10, 290), rng.uniform(44, 160)
                if (sx - face["cx"]) ** 2 + (sy - face["cy"]) ** 2 < (face["r"] + 28) ** 2:
                    continue
                if scene_key == "night_sauna" and sx < 140 and sy > 100:
                    continue
                break
            stars.append((sx, sy, rng.uniform(0.9, 1.7), rng.uniform(0, 6.28),
                          rng.choice([2, 3, 3, 4]), rng.choice(list(pal["stars"]))))
        ctx["stars"] = stars
    for _ in range(9):
        ctx["sparkles"].append((rng.uniform(24, 280), rng.uniform(72, 258), rng.uniform(1.6, 2.8),
                                rng.uniform(0, 6.28), rng.choice([2, 3, 4]),
                                rng.choice(list(art_sauna.C["spark"]) + [art_sauna.C["gold"]])))
    for i in range(5):
        ctx["notes"].append((rng.uniform(48, 250), rng.uniform(150, 235),
                             i * 0.25 + 0.1, rng.uniform(0.9, 1.2),
                             art_sauna.C["note"][i % 4]))
    if isinstance(anchors.get("pool"), dict):
        pool = anchors["pool"]
        ctx["pool_mask"] = _radial_mask(Y, X, k, float(pool["cx"]), float(pool["cy"]),
                                        0.0, float(pool.get("r") or 40.0))
        ctx["pool_anchor"] = pool
    else:
        ctx["pool_mask"] = None
        ctx["pool_anchor"] = None
    if scene_key in ("night_sauna", "campfire", "day_lake", "aurora_sky",
                     "moon_canoe", "sauna_picnic", "night_hot_tub", "comet_sauna"):
        for i in range(6):
            ctx["flies"].append((rng.uniform(24, 280), rng.uniform(160, 268),
                                 rng.uniform(3.0, 5.5), rng.uniform(3.0, 6.0),
                                 rng.uniform(0, 6.28), rng.uniform(0.5, 1.0)))
    if anchors.get("snow"):
        for i in range(42):
            ctx["snowflakes"].append((rng.uniform(2, 298), rng.uniform(20, 268),
                                      rng.uniform(0.5, 1.2), rng.uniform(0, 1.0),
                                      rng.uniform(1.0, 2.2), rng.uniform(2.0, 6.0)))
    if scene_key == "snow_fight":
        ctx["snowballs"] = [(84.0, 222.0, 210.0, 186.0, 58.0, 0.0),
                            (226.0, 204.0, 120.0, 196.0, 46.0, 0.33),
                            (148.0, 228.0, 238.0, 214.0, 38.0, 0.66)]
    ctx["hiccup"] = bool(motion[3])
    _build_text_specs(ctx)
    return ctx


def _apply_text_overlay(arr: np.ndarray, ctx: dict, t: float) -> np.ndarray:
    """Draw all text with pop, bob and fade. Exact at loop seam."""
    L = ctx["L"]
    k = ctx["k"]
    ph = (t / LOOP_S) % 1.0
    ov = Image.new("RGBA", (L, L), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    drew = False
    for spec in ctx.get("text_specs") or []:
        a, pop, q = _text_state(spec, ph)
        if a <= 0.015:
            continue
        if spec.get("kind") == "bubble":
            # Pop in, drift up and fade away cleanly. No tail, no stray lines.
            bob = float(spec.get("bob_amp") or 2.4) * math.sin(
                2.0 * math.pi * ph * float(spec.get("bob_cycles") or 2) + float(spec.get("bob_phase") or 0.0))
            rise_px = 18.0 * q
            cx = float(spec["x"]) + 1.6 * math.sin(2.0 * math.pi * q * 1.5 + float(spec.get("bob_phase") or 0.0))
            cy = float(spec["y"]) + bob - rise_px - 2.5 * (1.0 - pop)
            _draw_mini_bubble(d, k, cx, cy, spec["text"], int(round(255 * a)),
                              tail_to=(spec.get("tx"), spec.get("ty")))
            if q < float(spec.get("rise") or 0.16) * 1.2:
                f = min(1.0, q / max(1e-6, float(spec.get("rise") or 0.16) * 1.2))
                _burst(d, k, cx, cy + rise_px, 6.0 + 18.0 * f, (1.0 - f) * 0.9 * a,
                       [(246, 238, 214), (250, 232, 150), (255, 255, 240), (140, 222, 240)])
            drew = True
            continue
        bob = float(spec.get("bob_amp") or 1.2) * math.sin(
            2.0 * math.pi * ph * float(spec.get("bob_cycles") or 2) + float(spec.get("bob_phase") or 0.0))
        y = float(spec["y"]) + bob - 6.0 * (1.0 - pop)
        cell = int(spec["cell"])
        spacing = int(spec.get("spacing") or 1)
        _draw_text_px(d, spec["text"], float(spec["x"]), y, cell,
                      spec["color"], a, spacing=spacing,
                      shadow=bool(spec.get("shadow", True)))
        if spec.get("group") == "title" and int(spec.get("idx") or 0) == 2:
            # Small gold arrow tags beside the radio line, same as the still.
            w = _ptw(spec["text"], cell, spacing)
            ay = y + 4.0 * k
            lx = float(spec["x"]) - w / 2.0 - 12.0 * k
            rx = float(spec["x"]) + w / 2.0 + 12.0 * k
            gold = _col_a(art_sauna.C["gold"], a)
            width = max(1, int(round(1.4 * k)))
            for ax, flip in ((lx, -1), (rx, 1)):
                d.line([(ax - 5 * flip * k, ay), (ax + 5 * flip * k, ay)],
                       fill=gold, width=width)
                d.line([(ax + 1 * flip * k, ay - 3 * k), (ax + 5 * flip * k, ay),
                        (ax + 1 * flip * k, ay + 3 * k)], fill=gold, width=width)
        drew = True
    if not drew:
        return arr
    ov_arr = np.asarray(ov, dtype=np.float32)
    alpha = ov_arr[..., 3:4] / 255.0
    return arr * (1.0 - alpha) + ov_arr[..., :3] * alpha


def _draw_scene_fx(d: ImageDraw.ImageDraw, ctx: dict, t: float, ph: float, th: float,
                   bobdx: float, bobdy: float) -> None:
    """All moving light and weather that sits under/over the plate."""
    C = art_sauna.C
    k = ctx["k"]
    L = ctx["L"]
    anchors = ctx.get("anchors") or {}
    scene_key = ctx.get("scene_key") or "night_sauna"
    day = bool(ctx.get("day"))
    face = ctx.get("face_anchor") or {"cx": 248.0, "cy": 74.0, "r": 20.0}
    fx, fy, fr = face["cx"], face["cy"] + bobdy / max(1e-6, k), face["r"]
    # sun rays turning or moon craters drifting
    if day:
        for i in range(12):
            ang = i * math.pi / 6.0 + 2.0 * math.pi * ph
            grow = 1.0 + 0.25 * math.sin(3.0 * th + i * 1.3)
            r0 = fr + 4.0
            r1 = fr + (11.0 if i % 2 == 0 else 7.0) * grow
            x0, y0 = fx + math.cos(ang) * r0, fy + math.sin(ang) * r0
            x1, y1 = fx + math.cos(ang) * r1, fy + math.sin(ang) * r1
            alpha = 0.62 + 0.30 * max(0.0, math.sin(3.0 * th + i))
            d.line([(x0 * k, y0 * k), (x1 * k, y1 * k)],
                   fill=_col_a(C["gold"] if i % 2 == 0 else C["orange"], alpha),
                   width=max(1, int(round(2.0 * k))))
    else:
        for i, (ang0, rad, sz) in enumerate(((0.2, 0.58, 2.2), (2.3, 0.66, 1.8), (4.4, 0.48, 2.0))):
            ang = ang0 + 2.0 * math.pi * ph
            cx = fx + math.cos(ang) * fr * rad
            cy = fy + math.sin(ang) * fr * rad
            d.ellipse(((cx - sz) * k, (cy - sz) * k, (cx + sz) * k, (cy + sz) * k),
                      fill=_col_a(ctx["pal"]["moon_crater"], 0.55))
        # soft cloud wisps drifting across the moon
        for i in range(2):
            p = (ph * 2.0 + i * 0.5) % 1.0
            a = math.sin(math.pi * p) ** 0.8 * 0.55
            if a > 0.04:
                cy = fy + fr * (0.25 + i * 0.42)
                cx = fx - fr + 2.0 * fr * p
                w = fr * 1.25
                d.ellipse(((cx - w * 0.5) * k, (cy - 2.0) * k, (cx + w * 0.5) * k, (cy + 2.4) * k),
                          fill=_col_a(ctx["pal"]["cloud"], a))
    # eyelids: closed on two short blink windows
    if ctx.get("face") not in ("laugh", "sleepy") and not anchors.get("sleep_face"):
        pal = ctx["pal"]
        skin = pal["moon"]
        fc = pal["moon_face"]
        closed = any(b0 <= t <= b1 for b0, b1 in ((0.17 * LOOP_S, 0.21 * LOOP_S),
                                                    (0.835 * LOOP_S, 0.875 * LOOP_S)))
        if closed:
            ex1, ex2, ey = fx - 7.5, fx + 7.5, fy - 3.0
            eyes = [ex2] if ctx.get("face") == "wink" else [ex1, ex2]
            for ex in eyes:
                d.ellipse(((ex - 4.5) * k, (ey - 4.0) * k, (ex + 4.5) * k, (ey + 3.8) * k),
                          fill=_col_a(skin, 1.0))
                pts = [(ex - 3.8, ey + 0.2), (ex - 2.2, ey + 1.9), (ex, ey + 2.7),
                       (ex + 2.2, ey + 1.9), (ex + 3.8, ey + 0.2)]
                d.line([(px * k, py * k) for px, py in pts], fill=_col_a(fc, 1.0),
                       width=max(1, int(round(1.9 * k))), joint="curve")
    # chimney smoke / stove steam
    smoke = anchors.get("smoke")
    if smoke:
        sx0, sy0 = smoke
        for i in range(6):
            p = (ph * 1.0 + i / 6.0) % 1.0
            a = math.sin(math.pi * p) ** 0.8 * 0.62
            if a <= 0.03:
                continue
            sx = sx0 - 30.0 * p + 2.2 * math.sin(2.0 * math.pi * (p * 2.0 + i * 0.23))
            sy = sy0 - 42.0 * p
            rr = 2.4 + 4.4 * p
            col = (232, 236, 246) if (day or scene_key in ("bus_stop_snow", "aurora_sky", "ice_fishing", "snow_fight")) else (132, 110, 152)
            hi = (255, 255, 255) if col[0] > 180 else (176, 156, 196)
            d.ellipse(((sx - rr) * k, (sy - rr) * k, (sx + rr) * k, (sy + rr) * k),
                      fill=_col_a(col, a))
            d.ellipse(((sx - rr * 0.45) * k, (sy - rr * 0.55) * k,
                       (sx + rr * 0.15) * k, (sy - rr * 0.05) * k), fill=_col_a(hi, a * 0.55))
    steam = anchors.get("steam")
    if steam:
        sx0, sy0 = steam
        for i in range(5):
            p = (ph * 2.0 + i / 5.0) % 1.0
            a = math.sin(math.pi * p) ** 0.8 * 0.5
            if a <= 0.03:
                continue
            sx = sx0 + 16.0 * math.sin(2.0 * math.pi * (p + i * 0.3)) + (i - 2) * 6.0
            sy = sy0 - 30.0 * p
            rr = 3.0 + 5.0 * p
            d.ellipse(((sx - rr) * k, (sy - rr) * k, (sx + rr) * k, (sy + rr) * k),
                      fill=_col_a((238, 240, 248), a))
    # stars
    for (sx, sy, ss, sph, speed, col) in ctx.get("stars") or []:
        tw = 0.22 + 0.78 * max(0.0, math.sin(2.0 * math.pi * ph * speed + sph)) ** 2
        _draw_sparkle(d, k, sx, sy + 0.6 * math.sin(2.0 * math.pi * ph * 2 + sph), ss, col, tw * 0.9)
    # day birds drifting across the sky
    if day:
        for i in range(3):
            p = (ph + i * 0.33) % 1.0
            a = (math.sin(math.pi * p) ** 0.7) * 0.8
            if a <= 0.04:
                continue
            bx = 18.0 + 262.0 * p
            by = 54.0 + i * 13.0 + 4.0 * math.sin(4.0 * math.pi * p + i)
            flap = 2.4 * abs(math.sin(6.0 * math.pi * ph + i * 1.7))
            col = _col_a((248, 250, 255), a)
            d.line([((bx - 5.0) * k, (by - flap) * k), (bx * k, by * k),
                    ((bx + 5.0) * k, (by - flap) * k)], fill=col, width=max(1, int(round(1.2 * k))))
    # shooting star on outdoor night scenes
    if not day and scene_key in ("night_sauna", "cat_roof", "campfire", "aurora_sky",
                                 "moon_canoe", "snow_sled", "night_hot_tub", "comet_sauna"):
        if 0.52 <= ph <= 0.60:
            f = (ph - 0.52) / 0.08
            x0, y0 = 136.0 + 54.0 * f, 56.0 + 28.0 * f
            for j in range(6):
                a = max(0.0, 1.0 - abs(f * 6 - j) / 3.0) * (1.0 - 0.25 * f)
                if a > 0.05:
                    _draw_sparkle(d, k, x0 - j * 2.4, y0 - j * 1.4, 1.8 - j * 0.16,
                                  (250, 244, 214), a)
    # sparkles
    for (sx, sy, ss, sph, speed, col) in ctx.get("sparkles") or []:
        tw = max(0.0, math.sin(2.0 * math.pi * ph * speed + sph)) ** 3
        _draw_sparkle(d, k, sx, sy, ss, col, tw)
    # notes drift
    for i, (x, y, phs, sc, col) in enumerate(ctx.get("notes") or []):
        p = (ph * 2.0 + phs) % 1.0
        a = (math.sin(math.pi * p) ** 0.8) * 0.95
        nx = x + 5.0 * math.sin(2.0 * math.pi * (p + i * 0.2))
        ny = y - 34.0 * p
        _draw_note(d, k, nx, ny, sc, col, a)
    # fireflies
    for i, (fx0, fy0, ax, ay, fph, br) in enumerate(ctx.get("flies") or []):
        x = fx0 + ax * math.sin(2.0 * math.pi * ph + fph)
        y = fy0 + ay * math.sin(4.0 * math.pi * ph + fph * 1.3)
        a = (0.35 + 0.65 * (0.5 + 0.5 * math.sin(6.0 * math.pi * ph + fph)) ** 2) * br
        cx, cy = x * k, y * k
        d.ellipse((cx - 3.2 * k, cy - 3.2 * k, cx + 3.2 * k, cy + 3.2 * k),
                  fill=(255, 226, 130, int(70 * a)))
        d.ellipse((cx - 1.2 * k, cy - 1.2 * k, cx + 1.2 * k, cy + 1.2 * k),
                  fill=(255, 244, 190, int(255 * a)))
    # fire sparks and core flicker
    fire = ctx.get("fire_anchor")
    if fire:
        fcx, fcy, fr = fire["cx"], fire["cy"], float(fire.get("r") or 40.0)
        for i in range(7):
            p = (ph * 2.0 + i / 7.0) % 1.0
            a = math.sin(math.pi * p) ** 1.2 * 0.95
            if a <= 0.04:
                continue
            sx = fcx + math.sin(2.0 * math.pi * (p + i * 0.17)) * (fr * 0.35)
            sy = fcy - fr * 0.15 - 32.0 * p
            d.rectangle(((sx - 1.3) * k, (sy - 1.3) * k, (sx + 1.3) * k, (sy + 1.3) * k),
                        fill=_col_a(C["fire_y"] if i % 2 else C["fire_w"], a))
    # water ripples / ice glints
    if anchors.get("water"):
        x0, y0, x1, y1 = anchors["water"]
        for i in range(10):
            px = x0 + ((i * 37 + 20 + 16.0 * math.sin(2.0 * math.pi * ph + i)) % max(1.0, x1 - x0))
            py = y0 + 7 + (i * 9) % max(1.0, y1 - y0 - 12)
            a = 0.25 + 0.55 * (0.5 + 0.5 * math.sin(4.0 * math.pi * ph + i * 1.4))
            d.line([((px - 6) * k, py * k), ((px + 6) * k, py * k)],
                   fill=_col_a((200, 232, 244), a), width=max(1, int(round(1.2 * k))))
    if anchors.get("ice"):
        for i in range(9):
            px = 18 + i * 31 + 6.0 * math.sin(2.0 * math.pi * ph + i)
            py = 206 + (i * 17) % 62
            a = max(0.0, math.sin(2.0 * math.pi * ph * 2 + i * 1.2)) ** 2 * 0.85
            _draw_sparkle(d, k, px, py, 1.6, (250, 252, 255), a)
    # aurora shimmering bands
    if anchors.get("aurora"):
        for band, col in enumerate(((92, 232, 172), (86, 204, 220), (132, 118, 226))):
            for i in range(0, 300, 10):
                y = 50 + band * 20 + 12 * math.sin(i / 38.0 + band * 1.2 + 4.0 * math.pi * ph * 0.5) \
                    + 6 * math.sin(i / 17.0 + band + 2.0 * math.pi * ph)
                a = 0.16 + 0.26 * (0.5 + 0.5 * math.sin(2.0 * math.pi * ph * 2 + i * 0.15 + band))
                d.ellipse(((i - 5) * k, (y - 2.2) * k, (i + 7) * k, (y + 2.2) * k), fill=_col_a(col, a))
    # falling snow
    for (sx, sy, speed, phase, size, drift) in ctx.get("snowflakes") or []:
        p = (ph * speed + phase) % 1.0
        a = (math.sin(math.pi * p) ** 0.5) * 0.95
        if a <= 0.03:
            continue
        x = sx + drift * math.sin(2.0 * math.pi * p + phase * 6.28)
        y = 44 + p * 240.0
        d.ellipse(((x - size * 0.7) * k, (y - size * 0.7) * k, (x + size * 0.7) * k, (y + size * 0.7) * k),
                  fill=_col_a((250, 252, 255), a))
    # flying snowballs (snow fight)
    for (x0, y0, x1, y1, height, phase) in ctx.get("snowballs") or []:
        p = (ph * 2.0 + phase) % 1.0
        a = math.sin(math.pi * p) ** 0.6
        if a <= 0.05:
            continue
        x = x0 + (x1 - x0) * p
        y = y0 + (y1 - y0) * p - height * math.sin(math.pi * p)
        rr = 4.2 * (0.8 + 0.2 * p)
        d.ellipse(((x - rr) * k, (y - rr) * k, (x + rr) * k, (y + rr) * k),
                  fill=_col_a((250, 252, 255), a))
        d.ellipse(((x - rr * 0.5) * k, (y - rr * 0.5) * k, (x + rr * 0.1) * k, (y + rr * 0.1) * k),
                  fill=_col_a((255, 255, 255), a))
    # DOS punk stage: CRT screen glow with a moving scan bar and speaker waves
    if scene_key == "doom_punk":
        crt = anchors.get("crt")
        if crt:
            x0, y0, x1, y1 = crt
            glow_a = 0.10 + 0.12 * (0.5 + 0.5 * math.sin(4.0 * math.pi * ph))
            d.rectangle((x0 * k, y0 * k, x1 * k, y1 * k),
                        fill=(90, 236, 140, int(255 * glow_a * 0.35)))
            bar = (ph * 2.0) % 1.0
            by = y0 + (y1 - y0) * bar
            d.rectangle((x0 * k, by * k, x1 * k, (by + 2.4) * k),
                        fill=(170, 255, 200, int(255 * 0.30)))
            cur = 0.35 + 0.65 * (1.0 if (ph * 6.0) % 1.0 < 0.5 else 0.15)
            d.rectangle((138.0 * k, 171.0 * k, 142.0 * k, 175.0 * k),
                        fill=(255, 208, 110, int(255 * cur)))
        spk = anchors.get("speaker")
        if spk:
            scx, scy, sr = spk
            for i in range(3):
                p = (ph * 2.0 + i / 3.0) % 1.0
                a = (1.0 - p) * 0.85
                if a <= 0.05:
                    continue
                rr = sr + 5.0 + 15.0 * p
                d.arc(((scx - rr) * k, (scy - rr) * k, (scx + rr) * k, (scy + rr) * k),
                      -55.0, 55.0, fill=(255, 196, 110, int(255 * a)),
                      width=max(1, int(round(1.8 * k))))
                d.arc(((scx - rr) * k, (scy - rr) * k, (scx + rr) * k, (scy + rr) * k),
                      125.0, 235.0, fill=(255, 196, 110, int(255 * a * 0.7)),
                      width=max(1, int(round(1.6 * k))))
        pbeep = (ph * 4.0) % 1.0
        if pbeep < 0.22:
            a = 1.0 - pbeep / 0.22
            for wx in (88.0, 84.0, 80.0):
                d.line([(wx * k, 180.0 * k), (wx * k, 190.0 * k)],
                       fill=(255, 214, 120, int(255 * a)), width=max(1, int(round(1.4 * k))))
    # comet sauna: parallax nebula/dust/ice, tail sparks, lightning, ring glints,
    # zero-g floating sauna gear, glowing hot spring and rising bubbles
    if scene_key == "comet_sauna":
        # 1) far layer: soft nebula puffs drifting right, slow
        for i in range(10):
            sp = 0.45 + (i % 3) * 0.22
            px = (i * 37.0 + ph * 300.0 * sp) % 340.0 - 20.0
            py = 56.0 + (i * 29.0) % 96.0
            rx, ry = 16.0 + (i % 4) * 5.0, 7.0 + (i % 3) * 2.5
            col = ((86, 50, 150), (36, 96, 140), (112, 60, 168), (48, 130, 150))[i % 4]
            a = 0.050 + 0.035 * (0.5 + 0.5 * math.sin(4.0 * math.pi * (ph + i * 0.31)))
            d.ellipse(((px - rx) * k, (py - ry) * k, (px + rx) * k, (py + ry) * k), fill=_col_a(col, a))
        # 2) far dust specks drifting, slow parallax
        for i in range(16):
            px = (i * 47.0 + ph * 90.0 * (0.6 + (i % 3) * 0.2)) % 320.0 - 10.0
            py = 46.0 + (i * 41.0) % 120.0
            tw = 0.20 + 0.55 * (0.5 + 0.5 * math.sin(4.0 * math.pi * (ph + i * 0.37)))
            d.rectangle(((px - 0.8) * k, (py - 0.8) * k, (px + 0.8) * k, (py + 0.8) * k),
                        fill=(210, 226, 255, int(255 * tw)))
        # 3) mid layer: drifting ice chunks, faster, right to left
        for i in range(6):
            px = 320.0 - ((i * 63.0 + ph * 300.0 * 0.55) % 340.0)
            py = 84.0 + (i * 53.0) % 92.0 + 3.0 * math.sin(4.0 * math.pi * (ph + i * 0.2))
            r = 3.0 + (i % 3) * 1.6
            d.polygon([((px - r) * k, (py - r * 0.5) * k), ((px - r * 0.2) * k, (py - r) * k),
                       ((px + r) * k, (py - r * 0.4) * k), ((px + r * 0.6) * k, (py + r * 0.8) * k),
                       ((px - r * 0.7) * k, (py + r * 0.6) * k)], fill=(150, 178, 220, 200))
            d.line([((px - r * 0.5) * k, (py - r * 0.2) * k), ((px + r * 0.4) * k, (py - r * 0.1) * k)],
                   fill=(226, 240, 255, 170), width=max(1, int(round(1.0 * k))))
        # 4) planet ring glints circling the ring (front lower arc)
        pcx, pcy, prx, pry = 236.0, 70.0, 47.0, 13.0
        for i in range(5):
            ang = 2.0 * math.pi * (ph + i / 5.0)
            gx = pcx + math.cos(ang) * prx
            gy = pcy + math.sin(ang) * pry
            if gy >= pcy + 2.0:
                a = 0.45 + 0.45 * math.sin(4.0 * math.pi * (ph * 2 + i * 0.2))
                _draw_sparkle(d, k, gx, gy, 2.0, (224, 246, 255), max(0.0, a))
        # 5) spiral galaxy core glint
        ga = 0.35 + 0.35 * math.sin(4.0 * math.pi * ph)
        _draw_sparkle(d, k, 40.0, 66.0, 3.0, (240, 232, 255), max(0.0, ga))
        # 6) two lightning strikes from the storm clouds (short windows, flicker)
        for (lx, ly, llen) in anchors.get("lightning") or ():
            w0 = 0.16 if lx > 150.0 else 0.62
            p = (ph - w0) % 1.0
            if p < 0.055:
                fl = abs(math.sin(p / 0.055 * math.pi * 3.0))
                if fl > 0.15:
                    offs = (-4.0, 5.0, -6.0, 4.0, -3.0, 2.0) if lx > 150.0 else (5.0, -5.0, 4.0, -3.0, 3.0, -2.0)
                    pts = [(lx, ly)]
                    yy = ly
                    for j in range(6):
                        yy += llen / 6.0
                        pts.append((lx + offs[j], yy))
                    pk = [(x * k, y * k) for x, y in pts]
                    d.line(pk, fill=(150, 220, 255, int(150 * fl)),
                           width=max(1, int(round(3.4 * k))))
                    d.line(pk, fill=(255, 255, 255, int(255 * fl)),
                           width=max(1, int(round(1.6 * k))))
                    bx, by = pts[3]
                    d.line([(bx * k, by * k), ((bx + 9.0) * k, (by + 11.0) * k)],
                           fill=(200, 236, 255, int(210 * fl)), width=max(1, int(round(1.2 * k))))
        # 7) comet tail particles streaming up-left (fastest layer)
        for i in range(30):
            p = (ph * 2.0 + i / 30.0) % 1.0
            lane = (i % 5) - 2
            x0, y0 = 40.0 + lane * 3.0, 122.0 + lane * 5.0
            x1, y1 = -8.0 + lane * 4.0, 38.0 + lane * 8.0
            x = x0 + (x1 - x0) * p + 2.0 * math.sin(4.0 * math.pi * (p + i * 0.21))
            y = y0 + (y1 - y0) * p
            a = math.sin(math.pi * p) ** 0.7 * 0.9
            size = 1.0 + 1.3 * (1.0 - p)
            col = ((150, 230, 244), (104, 200, 236), (176, 150, 242),
                   (240, 250, 255), (96, 228, 196))[i % 5]
            d.rectangle(((x - size) * k, (y - size) * k, (x + size) * k, (y + size) * k),
                        fill=_col_a(col, a))
        # 8) zero-g floating sauna gear orbiting on two rings
        for (ocx, ocy, orx, ory, ph0, kind, sc) in (
                (84.0, 98.0, 44.0, 20.0, 0.0, "bucket", 1.0),
                (84.0, 98.0, 44.0, 20.0, 0.28, "can", 1.0),
                (84.0, 98.0, 44.0, 20.0, 0.55, "bottle", 1.0),
                (84.0, 98.0, 44.0, 20.0, 0.80, "whisk", 1.0),
                (154.0, 146.0, 40.0, 17.0, 0.12, "ladle", 1.0),
                (154.0, 146.0, 40.0, 17.0, 0.42, "log", 1.0),
                (154.0, 146.0, 40.0, 17.0, 0.68, "can_red", 0.92),
                (154.0, 146.0, 40.0, 17.0, 0.90, "snowball", 1.0)):
            ang = 2.0 * math.pi * (ph + ph0)
            fx0 = ocx + math.cos(ang) * orx
            fy0 = ocy + math.sin(ang) * ory + 1.6 * math.sin(4.0 * math.pi * (ph + ph0))
            X0, Y0, s = fx0 * k, fy0 * k, sc * k
            if kind in ("can", "can_red"):
                body = (62, 152, 76) if kind == "can" else (196, 64, 64)
                hi = (116, 208, 112) if kind == "can" else (236, 112, 104)
                d.rectangle((X0 - 4.2 * s, Y0 - 7.4 * s, X0 + 4.2 * s, Y0 + 7.4 * s),
                            fill=body, outline=(24, 20, 30))
                d.rectangle((X0 - 4.2 * s, Y0 - 2.2 * s, X0 + 4.2 * s, Y0 + 1.0 * s), fill=hi)
                d.rectangle((X0 - 2.8 * s, Y0 - 7.4 * s, X0 + 2.8 * s, Y0 - 5.6 * s), fill=(214, 218, 230))
                d.rectangle((X0 - 1.0 * s, Y0 - 3.4 * s, X0 + 1.0 * s, Y0 - 0.6 * s), fill=(244, 238, 220))
            elif kind == "bottle":
                d.rectangle((X0 - 2.6 * s, Y0 - 4.6 * s, X0 + 2.6 * s, Y0 + 6.4 * s),
                            fill=(108, 64, 34), outline=(24, 20, 30))
                d.rectangle((X0 - 1.2 * s, Y0 - 8.4 * s, X0 + 1.2 * s, Y0 - 4.4 * s), fill=(108, 64, 34))
                d.rectangle((X0 - 1.4 * s, Y0 - 9.6 * s, X0 + 1.4 * s, Y0 - 8.0 * s), fill=(206, 164, 76))
                d.rectangle((X0 - 1.4 * s, Y0 - 2.6 * s, X0 + 1.4 * s, Y0 + 3.0 * s), fill=(236, 224, 194))
                d.line([(X0 - 1.8 * s, Y0 + 1.0 * s), (X0 - 1.8 * s, Y0 + 5.0 * s)], fill=(184, 124, 68))
            elif kind == "bucket":
                d.polygon([((X0 - 5.4) * s, (Y0 - 4.6) * s), ((X0 + 5.4) * s, (Y0 - 4.6) * s),
                           ((X0 + 4.0) * s, (Y0 + 5.6) * s), ((X0 - 4.0) * s, (Y0 + 5.6) * s)],
                          fill=(138, 90, 54), outline=(40, 24, 18))
                d.rectangle((X0 - 5.6 * s, Y0 - 5.8 * s, X0 + 5.6 * s, Y0 - 3.6 * s), fill=(92, 58, 38))
                d.rectangle((X0 - 4.4 * s, Y0 - 1.4 * s, X0 + 4.4 * s, Y0 - 0.2 * s), fill=(58, 34, 24))
                d.arc(((X0 - 4.6) * s, (Y0 - 10.6) * s, (X0 + 4.6) * s, (Y0 - 1.4) * s),
                      190.0, 350.0, fill=(180, 196, 214), width=max(1, int(round(1.2 * s))))
            elif kind == "ladle":
                d.line([(X0 - 6.4 * s, Y0 - 6.0 * s), (X0 + 1.4 * s, Y0 + 0.6 * s)],
                       fill=(138, 90, 54), width=max(1, int(round(1.8 * s))))
                d.ellipse((X0 + 0.2 * s, Y0 - 0.6 * s, X0 + 6.6 * s, Y0 + 6.0 * s),
                          fill=(196, 200, 212), outline=(60, 62, 80))
                d.ellipse((X0 + 1.8 * s, Y0 + 1.2 * s, X0 + 5.0 * s, Y0 + 4.6 * s), fill=(120, 128, 150))
            elif kind == "log":
                d.rectangle((X0 - 7.0 * s, Y0 - 2.8 * s, X0 + 5.0 * s, Y0 + 2.8 * s),
                            fill=(76, 48, 28), outline=(30, 18, 12))
                d.line([(X0 - 5.0 * s, Y0 - 1.2 * s), (X0 + 3.4 * s, Y0 - 1.2 * s)], fill=(110, 74, 44),
                       width=max(1, int(round(1.0 * s))))
                d.ellipse((X0 + 3.0 * s, Y0 - 2.8 * s, X0 + 8.6 * s, Y0 + 2.8 * s),
                          fill=(204, 138, 74), outline=(60, 36, 22))
                d.ellipse((X0 + 4.8 * s, Y0 - 1.2 * s, X0 + 6.8 * s, Y0 + 1.2 * s), fill=(138, 86, 40))
            elif kind == "whisk":
                d.line([(X0, Y0 + 6.4 * s), (X0, Y0 - 0.6 * s)], fill=(138, 90, 54),
                       width=max(1, int(round(1.6 * s))))
                for (ox, oy) in ((-2.8, -4.4), (0.0, -6.2), (2.8, -4.4)):
                    d.ellipse(((X0 + (ox - 2.2) * s), (Y0 + (oy - 3.2) * s),
                               (X0 + (ox + 2.2) * s), (Y0 + (oy + 2.6) * s)),
                              fill=(72, 150, 84), outline=(26, 70, 42))
                    d.line([(X0 + ox * 0.5 * s, Y0 - 0.4 * s), (X0 + ox * s, Y0 + oy * s)],
                           fill=(110, 190, 110), width=max(1, int(round(0.8 * s))))
            else:  # snowball
                d.ellipse((X0 - 3.6 * s, Y0 - 3.6 * s, X0 + 3.6 * s, Y0 + 3.6 * s),
                          fill=(238, 246, 255), outline=(150, 176, 216))
                d.ellipse((X0 - 2.0 * s, Y0 - 1.6 * s, X0 + 0.6 * s, Y0 + 0.8 * s), fill=(255, 255, 255))
        # 9) glowing hot spring: pulse ring and rising bubbles
        pgl = 0.16 + 0.08 * math.sin(4.0 * math.pi * ph)
        d.ellipse((188.0 * k, 224.0 * k, 264.0 * k, 250.0 * k),
                  fill=(96, 232, 226, int(255 * max(0.0, pgl) * 0.45)))
        for i in range(10):
            p = (ph * 2.0 + i / 10.0) % 1.0
            bx = 226.0 + 30.0 * math.sin(4.184 * i) * (0.35 + 0.5 * p)
            by = 246.0 - 34.0 * p
            rr = 1.0 + 2.0 * p
            a = math.sin(math.pi * p) ** 0.7 * 0.85
            d.ellipse(((bx - rr) * k, (by - rr) * k, (bx + rr) * k, (by + rr) * k),
                      fill=(206, 250, 246, int(255 * a)))
    # campfire/stove extra rising embers
    if fire and scene_key in ("campfire", "sauna_stove", "cat_roof"):
        for i in range(6):
            p = (ph * 3.0 + i / 6.0) % 1.0
            a = math.sin(math.pi * p) ** 1.1 * 0.9
            if a <= 0.04:
                continue
            sx = fcx + math.sin(2.0 * math.pi * (p + i * 0.21)) * 15.0
            sy = fcy + 8.0 - 42.0 * p
            d.rectangle(((sx - 1.4) * k, (sy - 1.4) * k, (sx + 1.4) * k, (sy + 1.4) * k),
                        fill=_col_a(C["fire_o"] if i % 2 else C["fire_y"], a))


def _scene_frame_v2(ctx: dict, t: float) -> np.ndarray:
    base, L, k = ctx["base"], ctx["L"], ctx["k"]
    T = LOOP_S
    th = 2.0 * math.pi * t / T
    ph = (t / T) % 1.0
    arr = base.copy()
    anchors = ctx.get("anchors") or {}
    motion = ctx.get("motion") or (1.2, 0.6, 0.5, False)

    def box_px(box, f=3):
        return (_P(box[0], k), _P(box[1], k), _P(box[2], k), _P(box[3], k)), max(1, _P(f, k))

    # hiccup jolt (only when the scene recipe allows it)
    t_hic = 0.36 * T
    tau = t - t_hic
    hic_env = math.exp(-48.0 * max(0.0, tau) / T) if (motion[3] and 0.0 <= tau < 0.10 * T) else 0.0
    # characters: bob, breathe and small jumps
    for ch in anchors.get("characters") or []:
        b, f = box_px(ch["box"], 3)
        phase = float(ch.get("phase") or 0.0)
        kind = ch.get("kind") or "husky"
        sgn = -1.0 if int(len(anchors.get("characters") or [])) % 2 else 1.0
        hop = max(0.0, math.sin(4.0 * th + phase * 2.0)) ** 3
        if kind == "cat":
            dx = -1.8 * (math.cos(3.0 * th) - 1.0) * sgn
            dy = -1.0 * (math.cos(2.0 * th) - 1.0) - 0.9 * hop
        elif kind == "husky":
            dx = -0.5 * (math.cos(th) - 1.0) * sgn
            dy = -1.5 * (math.cos(2.0 * th) - 1.0) - 0.8 * hop
        elif kind == "owl":
            dx = -0.45 * (math.cos(th) - 1.0) * sgn
            dy = -1.3 * (math.cos(2.0 * th) - 1.0) - 0.6 * hop
        else:
            dx = -0.6 * (math.cos(th) - 1.0) * sgn
            dy = -1.6 * (math.cos(2.0 * th) - 1.0) - 1.4 * hop
            if hic_env > 0:
                dy -= 3.2 * hic_env * abs(math.sin(34.0 * tau))
                dx += 1.2 * hic_env * math.sin(30.0 * tau)
        warp_patch(arr, b, _P(dx, k), _P(dy, k), f)
    # bottles and cans rock
    for bspec in anchors.get("bottles") or []:
        b, f = box_px(bspec["box"], 2)
        shift = -2.4 * (math.cos(3.0 * th) - 1.0) * (1.0 if int(len(anchors.get("bottles") or [])) % 2 else -1.0)
        if hic_env > 0:
            shift += 2.4 * hic_env * math.sin(34.0 * tau + 0.4)
        shear_patch(arr, base, b, shift * k, f)

    # sun / moon slow bob (whole disc and face moves together)
    face = ctx.get("face_anchor") or {"cx": 248.0, "cy": 74.0, "r": 20.0}
    bobdx = -(1.1 * (math.cos(th) - 1.0) + 0.35 * (math.cos(2.0 * th) - 1.0)) * k
    bobdy = -(1.8 * (math.cos(th) - 1.0) + 0.55 * (math.cos(2.0 * th) - 1.0)) * k
    fpad = float(face["r"]) + 16.0
    fb = (max(0.0, face["cx"] - fpad), max(0.0, face["cy"] - fpad),
          min(300.0, face["cx"] + fpad), min(300.0, face["cy"] + fpad))
    b, f = (_P(fb[0], k), _P(fb[1], k), _P(fb[2], k), _P(fb[3], k)), max(1, _P(3, k))
    warp_patch(arr, b, _P(bobdx / max(1e-6, k), k), _P(bobdy / max(1e-6, k), k), f)

    # colour breathes slowly (all channels breathe together, with a tiny tint)
    breath = 1.0 + 0.011 * (math.cos(2.0 * th) - 1.0)
    tint = np.array([1.0 + 0.006 * (math.cos(2.0 * th) - 1.0),
                     1.0 + 0.004 * (math.cos(2.0 * th + 0.0) - 1.0),
                     1.0 + 0.007 * (math.cos(2.0 * th) - 1.0)], dtype=np.float32)
    arr *= breath * tint

    # additive glows: face halo, window lamp, stove/campfire/lantern
    if ctx.get("halo") is not None:
        halo = _shift_mask(ctx["halo"], _P(bobdx, k), _P(bobdy, k))
        hp = 0.075 + 0.032 * (1.0 - math.cos(2.0 * th))
        arr += halo[..., None] * ctx["halo_col"] * hp
    if ctx.get("window_mask") is not None:
        wp = 0.045 + 0.012 * (1.0 - math.cos(7.0 * th)) + 0.007 * (1.0 - math.cos(11.0 * th))
        arr += ctx["window_mask"][..., None] * np.array([255, 150, 40], dtype=np.float32) * wp
    if ctx.get("fire_mask") is not None:
        fp = 0.10 + 0.03 * (1.0 - math.cos(5.0 * th)) + 0.02 * (1.0 - math.cos(9.0 * th))
        arr += ctx["fire_mask"][..., None] * np.array([255, 150, 50], dtype=np.float32) * fp
    if ctx.get("pool_mask") is not None:
        pp = 0.05 + 0.03 * (1.0 - math.cos(4.0 * th)) + 0.015 * (1.0 - math.cos(7.0 * th))
        arr += ctx["pool_mask"][..., None] * np.array([96, 226, 232], dtype=np.float32) * pp

    # moving weather and light overlay (below the text)
    ov = Image.new("RGBA", (L, L), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    _draw_scene_fx(d, ctx, t, ph, th, bobdx, bobdy)
    ov_arr = np.asarray(ov, dtype=np.float32)
    a = ov_arr[..., 3:4] / 255.0
    arr = arr * (1.0 - a) + ov_arr[..., :3] * a

    # whole picture: soft sway, hiccup, glitch, scan sweep, screen and vignette
    arr, flash = _sway_frame(arr, t, T, k, amp=float(motion[0]), dxa=float(motion[1]), dya=float(motion[2]))
    if flash != 1.0:
        arr *= flash
    if motion[3] and 0.42 <= ph <= 0.47 and ph > 0.0:
        H, W = arr.shape[:2]
        shift = max(1, int(round(3.0 * k)))
        for (ya, yb) in ((0.30, 0.34), (0.62, 0.66)):
            y0, y1 = int(ya * H), int(yb * H)
            arr[y0:y1] = np.roll(arr[y0:y1], shift, axis=1)
    yv = np.arange(L, dtype=np.float32)[:, None]
    yc = (ph * 2.0 % 1.0) * (L + 100 * k) - 50 * k
    band = np.exp(-((yv - yc) / (9.0 * k)) ** 2) * 0.05
    arr += band[..., None] * np.array([190, 205, 255], dtype=np.float32)
    arr *= ctx["vig"]
    arr[1::3] *= SCANLINE_DARK
    arr = np.clip(arr, 0, 255)
    arr = _apply_text_overlay(arr, ctx, t)
    return np.clip(arr, 0, 255).astype(np.uint8)


def _classic_frame_v2(ctx: dict, t: float) -> np.ndarray:
    arr = _classic_frame(ctx, t, LOOP_S).astype(np.float32)
    arr = _apply_text_overlay(arr, ctx, t)
    return np.clip(arr, 0, 255).astype(np.uint8)


def render_frame(ctx: dict, t: float) -> np.ndarray:
    """Render one frame at time t; render_frame(ctx, 0) == render_frame(ctx, LOOP_S)."""
    if ctx["kind"] == "classic2":
        return _classic_frame_v2(ctx, t)
    if ctx["kind"] == "sauna2":
        return _scene_frame_v2(ctx, t)
    return _render_frame_v1(ctx, t)


def seam_check(ctx: dict, last_ratio: float = 1.6) -> dict:
    """Check the loop seam on real rendered frames.

    frame0_equals_end must be true. The last frame must sit close to frame 0
    (no bigger than a normal frame-to-frame step times last_ratio).
    """
    n = frames_count()
    f0 = render_frame(ctx, 0.0).astype(np.float32)
    fend = render_frame(ctx, LOOP_S).astype(np.float32)
    flast = render_frame(ctx, (n - 1) * LOOP_S / float(n)).astype(np.float32)
    exact = bool((f0 == fend).all())
    seam = float(np.abs(flast - f0).mean())
    steps: list[float] = []
    for i in sorted({0, n // 4, n // 2, (3 * n) // 4}):
        a = render_frame(ctx, i * LOOP_S / float(n)).astype(np.float32)
        b = render_frame(ctx, (i + 1) * LOOP_S / float(n)).astype(np.float32)
        steps.append(float(np.abs(b - a).mean()))
    steps.sort()
    step = steps[len(steps) // 2] if steps else 0.0
    ratio = seam / max(1e-6, step)
    # Mean difference under 1 colour level is invisible; or no bigger than a normal step.
    seamless = bool(exact and (ratio <= float(last_ratio) or seam <= 0.9))
    return {"frames": n, "frame0_equals_end": exact, "seam_diff": round(seam, 4),
            "step_diff": round(step, 4), "seam_to_step_ratio": round(ratio, 3),
            "seamless": seamless}


def render_frames(ctx: dict) -> list[bytes]:
    """All frames of the seamless loop as raw RGB24 bytes."""
    n = frames_count()
    out = []
    for i in range(n):
        t = i * LOOP_S / float(n)
        out.append(render_frame(ctx, t).tobytes())
    return out


# ---------------------------------------------------------------------------
# Encoding with the local ffmpeg (H.264 MP4 x2, animated WebP, GIF)
# ---------------------------------------------------------------------------

def _run_ff(args: list[str], data: bytes | None = None, timeout: int = 240) -> tuple[bool, str]:
    try:
        done = subprocess.run([_ffmpeg(), "-hide_banner", "-loglevel", "error"] + args,
                              input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"{type(exc).__name__}: {exc}"
    if done.returncode != 0:
        tail = (done.stderr or b"").decode("utf-8", "replace").strip().splitlines()[-3:]
        return False, " | ".join(tail) or f"ffmpeg exit {done.returncode}"
    return True, ""


def _raw_in(L: int) -> list[str]:
    return ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{L}x{L}",
            "-r", str(FPS), "-i", "-"]


def _encode_mp4(raw: bytes, L: int, size: int, out_path: Path) -> tuple[bool, str]:
    args = _raw_in(L) + [
        "-vf", f"scale={size}:{size}:flags=neighbor,format=yuv420p",
        "-an", "-c:v", "libx264", "-preset", MP4_PRESET, "-crf", str(MP4_CRF),
        "-tune", "animation", "-profile:v", "main",
        "-g", str(FPS * 2), "-keyint_min", str(FPS * 2), "-sc_threshold", "0",
        "-movflags", "+faststart", "-threads", "2", "-y", str(out_path)]
    return _run_ff(args, raw)


def _encode_webp(raw: bytes, L: int, out_path: Path) -> tuple[bool, str]:
    args = _raw_in(L) + [
        "-vf", f"scale={WEBP_SIZE}:{WEBP_SIZE}:flags=neighbor",
        "-an", "-c:v", "libwebp_anim", "-lossless", "0", "-q:v", str(WEBP_QUALITY),
        "-compression_level", "2", "-loop", "0", "-threads", "2", "-y", str(out_path)]
    return _run_ff(args, raw)


def _encode_gif(raw: bytes, L: int, out_path: Path, tmp_dir: Path) -> tuple[bool, str]:
    pal = tmp_dir / "palette.png"
    vf_scale = f"scale={GIF_SIZE}:{GIF_SIZE}:flags=neighbor"
    ok, err = _run_ff(_raw_in(L) + [
        "-vf", vf_scale + f",palettegen=max_colors={GIF_COLORS}:stats_mode=full",
        "-frames:v", "1", "-update", "1", "-y", str(pal)], raw)
    if not ok:
        return False, err
    args = _raw_in(L) + [
        "-i", str(pal), "-lavfi",
        f"{vf_scale}[x];[x][1:v]paletteuse=dither=none:diff_mode=rectangle",
        "-loop", "0", "-y", str(out_path)]
    return _run_ff(args, raw)


def probe(path: Path) -> dict:
    """Read real media facts (width, height, codec, fps, duration) with ffmpeg."""
    info: dict = {"width": 0, "height": 0, "codec": "", "fps": 0.0, "duration": 0.0,
                  "ok": False}
    try:
        done = subprocess.run([_ffmpeg(), "-hide_banner", "-i", str(path)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return info
    text = (done.stderr or b"").decode("utf-8", "replace")
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    if m:
        info["duration"] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    m = re.search(r"Video:\s*([a-zA-Z0-9_]+).*?,\s*(\d{2,5})x(\d{2,5})", text)
    if m:
        info["codec"] = m.group(1)
        info["width"], info["height"] = int(m.group(2)), int(m.group(3))
    m = re.search(r"(\d+(?:\.\d+)?)\s*fps", text)
    if m:
        info["fps"] = float(m.group(1))
    info["ok"] = bool(info["width"] and info["height"])
    return info


def _encode_all(frames: list[bytes], L: int, slug: str, anim_dir: Path) -> tuple[dict, str]:
    """Encode all four real loop files next to the anim index."""
    anim_dir.mkdir(parents=True, exist_ok=True)
    names = _file_names(slug)
    raw = b"".join(frames)
    files: dict[str, dict] = {}
    with tempfile.TemporaryDirectory(prefix="art-anim-") as tmp:
        tmp_dir = Path(tmp)
        jobs = [
            ("mp4_900", names["mp4_900"], "video/mp4", 900, 900,
             lambda p: _encode_mp4(raw, L, 900, p)),
            ("mp4_512", names["mp4_512"], "video/mp4", 512, 512,
             lambda p: _encode_mp4(raw, L, 512, p)),
            ("webp_512", names["webp_512"], "image/webp", WEBP_SIZE, WEBP_SIZE,
             lambda p: _encode_webp(raw, L, p)),
            ("gif", names["gif"], "image/gif", GIF_SIZE, GIF_SIZE,
             lambda p: _encode_gif(raw, L, p, tmp_dir)),
        ]
        for key, name, mime, w, h, fn in jobs:
            tmp_out = tmp_dir / name
            ok, err = fn(tmp_out)
            if not ok or not tmp_out.is_file() or tmp_out.stat().st_size == 0:
                return files, f"{key} encode failed: {err or 'empty file'}"
            target = anim_dir / name
            os.replace(tmp_out, target) if tmp_out.stat().st_dev == anim_dir.stat().st_dev else \
                _move_file(tmp_out, target)
            files[key] = {"name": name, "bytes": target.stat().st_size, "mime": mime,
                          "width": w, "height": h}
    return files, ""


def _move_file(src: Path, dst: Path) -> None:
    data = src.read_bytes()
    tmp = dst.with_name(dst.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, dst)


# ---------------------------------------------------------------------------
# Animate one entry (the real job)
# ---------------------------------------------------------------------------

def _animate_locked(entry: dict, force: bool, gallery_dir: Path | None = None,
                    now: dt.datetime | None = None) -> dict:
    """Render + encode one art. Caller holds _RENDER_LOCK."""
    moment = now or dt.datetime.now()
    folder = Path(gallery_dir or GALLERY_DIR)
    png = folder / str(entry.get("file") or "")
    if not png.is_file():
        return {"ok": False, "error": f"missing PNG {png.name}",
                "line": f"I could not animate {entry.get('title')}, Master: the PNG is missing."}
    slug = slug_for(entry)
    anim_dir = folder / ANIM_DIR_NAME
    if not force:
        idx = read_anim_index(anim_dir)
        item = (idx.get("items") or {}).get(slug)
        if item and _item_fresh(item, entry, folder):
            return {"ok": True, "skipped": True, "slug": slug, "item": item,
                    "line": f"{entry.get('title')} already has a fresh animation."}
    try:
        ctx = build_context(entry, folder)
        seam = seam_check(ctx)
        frames = render_frames(ctx)
        files, err = _encode_all(frames, ctx["L"], slug, anim_dir)
        if err:
            raise RuntimeError(err)
        sig = _source_sig(png)
        total = sum(int(meta["bytes"]) for meta in files.values())
        plan_data = ctx.get("plan_data") or {}
        item = {
            "slug": slug, "title": entry.get("title") or slug,
            "kind": "cover" if entry.get("kind") == "cover" else "art",
            "style": entry.get("style") or "classic",
            "scene": entry.get("scene") or ctx.get("scene_key") or "",
            "scene_key": ctx.get("scene_key") or "",
            "face": entry.get("face") or ctx.get("face") or "",
            "cast": list(plan_data.get("cast") or []),
            "funny": plan_data.get("funny") or "",
            "source": str(entry.get("file") or ""),
            "source_width": int(entry.get("width") or ctx["width"]),
            "source_sha16": sig["sha16"], "source_size": sig["size"],
            "engine": ANIM_VERSION, "recipe": ANIM_VERSION, "render_rev": ANIM_REV,
            "recipe_name": ctx.get("recipe") or "classic2",
            "loop_s": LOOP_S, "fps": FPS,
            "frames": frames_count(), "made_at": _now_iso(moment),
            "seamless": bool(seam.get("seamless")),
            "frame0_equals_end": bool(seam.get("frame0_equals_end")),
            "seam_to_step_ratio": seam.get("seam_to_step_ratio"),
            "seam": seam, "text_count": len(ctx.get("text_specs") or []),
            "texts_loop": True, "sun_moon": "sun" if ctx.get("day") else "moon",
            "effects": list(ctx["effects"]), "files": files, "bytes": total,
        }
        idx = read_anim_index(anim_dir)
        items = dict(idx.get("items") or {})
        # Similarity check for every new loop before it is kept.
        try:
            import art_similarity
            existing_items = [dict(v, slug=k) for k, v in items.items() if k != slug
                              and isinstance(v, dict)]
            sim = art_similarity.too_similar_to_existing(item, existing_items, folder)
            if sim:
                loop_paths = [anim_dir / meta.get("name", "")
                              for meta in files.values()
                              if isinstance(meta, dict) and meta.get("name")]
                backup = art_similarity.backup_files(
                    loop_paths, {"reason": sim.get("reasons") or [], "title": item.get("title"),
                                 "slug": slug, "item": item, "kind": "new-loop-too-similar"},
                    label="art-similar-loop")
                for p in loop_paths:
                    try:
                        if p.is_file():
                            p.unlink()
                    except OSError:
                        pass
                line = (f"Loop skipped: {item.get('title')} was too similar "
                        f"({'; '.join(sim.get('reasons') or [])}). Backup {backup}.")
                _append_log(line, now=moment)
                return {"ok": False, "slug": slug, "similar": sim, "line": line,
                        "similarity_backup": str(backup)}
        except Exception:  # noqa: BLE001
            pass
        items[slug] = item
        index_data = {
            "format": FORMAT, "version": ANIM_VERSION, "updated": _now_iso(moment),
            "loop_s": LOOP_S, "fps": FPS, "frames": frames_count(),
            "sizes": {"mp4": [900, 512], "webp": [WEBP_SIZE], "gif": [GIF_SIZE]},
            "items": items,
        }
        _write_json(anim_dir / ANIM_INDEX_NAME, index_data)
        label = "Cover animation made" if item["kind"] == "cover" else "Art animation made"
        line = (f"{label}: {item['title']} — {item['frames']} frames, {LOOP_S:g} s at {FPS} fps, "
                f"loop MP4 900 and 512, WebP {WEBP_SIZE}, GIF {GIF_SIZE}, {_size_text(total)}, "
                f"seam {'OK' if item['seamless'] else 'CHECK'} (frame 0 = end frame: "
                f"{'yes' if item['frame0_equals_end'] else 'no'}) "
                f"(effects: {', '.join(item['effects'])}).")
        _append_log(f"{label}: {item['title']} ({item['kind']}, {item['style']}), "
                    f"{item['frames']} frames, {LOOP_S:g} s at {FPS} fps, {_size_text(total)}, "
                    f"files: {', '.join(m['name'] for m in files.values())}", now=moment)
        if folder.resolve() == Path(LIVE_GALLERY_DIR).resolve():
            try:
                import art_maker
                art_maker.sync_gallery()
                pub = art_maker.auto_publish_art(f"{label}: {item['title']}", now=moment)
                if pub.get("published") and pub.get("commit") and not pub.get("already"):
                    line += f" Published to the site (commit {pub.get('commit')})."
            except Exception as exc:  # noqa: BLE001
                _append_log(f"Art auto publish skipped: {type(exc).__name__}", now=moment)
        return {"ok": True, "skipped": False, "slug": slug, "item": item, "line": line}
    except Exception as exc:  # noqa: BLE001
        err = f"{type(exc).__name__}: {exc}"
        _append_log(f"Art animation failed: {entry.get('title')} ({err})", now=moment)
        return {"ok": False, "slug": slug, "error": err,
                "line": f"I could not animate {entry.get('title')}, Master: {err}."}


def animate_entry(entry: dict, force: bool = False, gallery_dir: Path | None = None,
                  now: dt.datetime | None = None) -> dict:
    """Animate one gallery entry; one render at a time, never waits forever."""
    if not _RENDER_LOCK.acquire(blocking=False):
        return {"ok": False, "busy": True,
                "line": "I am already animating another art, Master. Try again when it is done."}
    try:
        return _animate_locked(entry, force, gallery_dir, now)
    finally:
        _RENDER_LOCK.release()


def ensure_all(force: bool = False, gallery_dir: Path | None = None,
               now: dt.datetime | None = None, emit=None) -> dict:
    """Animate every gallery art that is missing or stale (or all with force)."""
    folder = Path(gallery_dir or GALLERY_DIR)
    emit = emit or (lambda _line: None)
    rows = [r for r in gallery_entries(folder) if (folder / str(r.get("file") or "")).is_file()]
    made, skipped, failed = [], 0, []
    for row in rows:
        res = animate_entry(row, force=force, gallery_dir=folder, now=now)
        if res.get("ok") and res.get("skipped"):
            skipped += 1
        elif res.get("ok"):
            made.append(res)
            emit(res.get("line") or "")
        else:
            failed.append({"title": row.get("title") or row.get("file"),
                           "error": res.get("error") or res.get("line") or "failed"})
    items = anim_index_for(folder)
    bytes_total = sum(int((it.get("bytes") or 0)) for it in items.values())
    return {"ok": not failed, "made": len(made), "skipped": skipped, "failed": failed,
            "animated": len(items), "total": len(rows), "bytes": bytes_total,
            "results": made}


# ---------------------------------------------------------------------------
# Mirror animations into the site art/anim folder
# ---------------------------------------------------------------------------

def mirror_for_site(entries: list[dict], gallery: Path, art_dir: Path) -> dict:
    """Copy fresh loop files for the shown entries into the site art/anim dir."""
    gallery = Path(gallery)
    art_dir = Path(art_dir)
    src_anim = gallery / ANIM_DIR_NAME
    dst_anim = art_dir / ANIM_DIR_NAME
    fresh = anim_index_for(gallery)
    keep: set[str] = set()
    out_items: dict[str, dict] = {}
    try:
        shown = [r for r in entries if r.get("style") == "sauna"]
        for row in shown:
            slug = slug_for(row)
            item = fresh.get(slug)
            if not item:
                continue
            files = {}
            for key, meta in (item.get("files") or {}).items():
                name = str(meta.get("name") or "")
                src = src_anim / name
                if not name or not src.is_file():
                    continue
                dst_anim.mkdir(parents=True, exist_ok=True)
                dst = dst_anim / name
                if (not dst.is_file() or dst.stat().st_size != src.stat().st_size):
                    tmp = dst.with_name(dst.name + ".tmp")
                    tmp.write_bytes(src.read_bytes())
                    os.replace(tmp, dst)
                keep.add(name)
                files[key] = meta
            if files:
                new_item = dict(item)
                new_item["files"] = files
                out_items[slug] = new_item
        if dst_anim.is_dir():
            for old in dst_anim.iterdir():
                if old.is_file() and old.name != ANIM_INDEX_NAME and old.name not in keep:
                    try:
                        old.unlink()
                    except OSError:
                        pass
            if out_items:
                src_index = read_anim_index(src_anim)
                _write_json(dst_anim / ANIM_INDEX_NAME, {
                    "format": FORMAT, "version": ANIM_VERSION,
                    "updated": src_index.get("updated") or _now_iso(),
                    "loop_s": LOOP_S, "fps": FPS, "frames": frames_count(),
                    "items": out_items,
                })
    except OSError:
        pass
    return out_items


# ---------------------------------------------------------------------------
# Status and Master commands
# ---------------------------------------------------------------------------

def status_info(gallery_dir: Path | None = None) -> dict:
    folder = Path(gallery_dir or GALLERY_DIR)
    rows = [r for r in gallery_entries(folder) if (folder / str(r.get("file") or "")).is_file()]
    fresh = anim_index_for(folder)
    loops = sum(len(it.get("files") or {}) for it in fresh.values())
    total_bytes = sum(int(it.get("bytes") or 0) for it in fresh.values())
    last = None
    for it in fresh.values():
        if last is None or str(it.get("made_at") or "") > str(last.get("made_at") or ""):
            last = it
    state = _read_state()
    return {"total": len(rows), "animated": len(fresh), "loops": loops,
            "bytes": total_bytes, "last": last, "pending": list(state.get("pending") or []),
            "failed": dict(state.get("failed") or {}), "last_error": str(state.get("last_error") or ""),
            "runs": int(state.get("runs") or 0), "auto": True,
            "engine": ANIM_VERSION,
            "loop_s": LOOP_S, "fps": FPS, "frames": frames_count()}


def status_text(gallery_dir: Path | None = None) -> str:
    info = status_info(gallery_dir)
    if info["total"] == 0:
        return ("Animation studio: no art in the gallery yet, Master. Make an art first with "
                "!master make art <prompt>.")
    last = info["last"]
    last_text = (f" Last: {last.get('title')} ({str(last.get('made_at') or '')[:19]}, "
                 f"{last.get('frames')} frames, {_size_text(last.get('bytes') or 0)})." if last else "")
    err = f" Last error: {info['last_error']}." if info["last_error"] else ""
    return (f"Animation studio: {info['animated']} of {info['total']} gallery arts animated, "
            f"{info['loops']} loop files ({_size_text(info['bytes'])}), each {LOOP_S:g} s loop, "
            f"{info['frames']} frames at {FPS} fps: MP4 900 and 512, animated WebP {WEBP_SIZE}, "
            f"GIF {GIF_SIZE} with the still PNG as poster and fallback. Engine v{ANIM_VERSION}: "
            f"every text loops (pop, bob, fade), sun and moon blink, glow, move and breathe, "
            f"and every scene has its own motion recipe. Offline with Pillow, "
            f"numpy and local ffmpeg. Automatic animation is on: new arts and covers are queued "
            f"and animated in the same run or the next idle pass under the heat, RAM and load "
            f"gate; {len(info['pending'])} pending."
            + last_text + err)


def command_for_action(action: str) -> str:
    return {"art": "art_animate", "cover": "art_animate_cover", "all": "art_animate_all",
            "status": "art_animate_status"}.get(action, "art_animate_status")


def _strip_master(raw: str) -> str:
    text = " ".join(str(raw or "").split()).strip()
    low = text.lower()
    match = re.match(r"^!?\s*master[\s:,-]+", low)
    if match:
        return text[match.end():].strip()
    if low.startswith("!"):
        return text[1:].strip()
    return text


def parse_request(text: str) -> dict | None:
    """Parse Master's animate/studio commands. None when the text is not one."""
    raw = " ".join(str(text or "").split()).strip()
    if not raw:
        return None
    low = raw.lower().strip(" .!?")
    body = _strip_master(raw)
    body = re.sub(r"\s+please\s*$", "", body, flags=re.I).strip()
    body_low = body.lower().strip(" .!?")
    if not body_low:
        return None
    # status
    if (re.fullmatch(r"(?:!?\s*master\s+)?(?:animate(?:\s+(?:art|studio))?|animation(?:\s+studio)?)\s+status", low)
            or re.fullmatch(r"(?:!?\s*master\s+)?animate", low)
            or re.fullmatch(r"(?:show|check)\s+(?:the\s+)?(?:art\s+)?animations?(?:\s+status)?", low)):
        return {"command": "art_animate_status", "action": "status"}
    # all
    match = re.fullmatch(r"animate\s+all(?:\s+(?:art|arts|artworks?|covers?))?", body_low) or \
        re.fullmatch(r"(?:make|render)\s+animations?\s+for\s+all(?:\s+(?:art|arts|artworks?|covers?))?", body_low)
    if match:
        return {"command": "art_animate_all", "action": "all"}
    # cover
    match = re.fullmatch(r"(?:animate|make\s+(?:an?\s+)?animation\s+(?:for|of))\s+(?:the\s+)?cover"
                         r"(?:\s+art)?(?:\s+(?:for|of))?(?:\s+(.*))?", body, re.I)
    if match:
        target = " ".join((match.group(1) or "").split()).strip(" :-")
        return {"command": "art_animate_cover", "action": "cover", "target": target or None}
    # one art
    match = re.fullmatch(r"(?:animate|make\s+(?:an?\s+)?animation\s+(?:for|of))\s+(?:the\s+|latest\s+|newest\s+)?"
                         r"(?:art|cover|picture)(?:\s+(.*))?", body, re.I)
    if match:
        rest = " ".join((match.group(1) or "").split()).strip(" :-")
        if rest.lower() in ("", "latest", "newest"):
            rest = ""
        return {"command": "art_animate", "action": "art", "target": rest or None}
    return None


def _pick_art(target: str | None, gallery_dir: Path | None = None) -> dict | None:
    if target:
        return find_entry(target, gallery_dir)
    folder = Path(gallery_dir or GALLERY_DIR)
    rows = [r for r in gallery_entries(folder) if (folder / str(r.get("file") or "")).is_file()]
    for row in reversed(rows):
        if not is_fresh(row, folder):
            return row
    return rows[-1] if rows else None


def _pick_cover(target: str | None, gallery_dir: Path | None = None) -> dict | None:
    folder = Path(gallery_dir or GALLERY_DIR)
    if target:
        return find_entry(target, folder, kind="cover") or find_entry(target + " cover", folder, kind="cover")
    rows = [r for r in gallery_entries(folder)
            if r.get("kind") == "cover" and (folder / str(r.get("file") or "")).is_file()]
    for row in reversed(rows):
        if not is_fresh(row, folder):
            return row
    return rows[-1] if rows else None


def handle_command(text: str) -> tuple[str, bool]:
    """Master-only animation studio handler. Always returns one plain reply."""
    try:
        try:
            import guest
            if guest.current():
                return master_level_module().REFUSAL, True
        except Exception:  # noqa: BLE001
            pass
        if not master_level_module().is_master():
            return master_level_module().REFUSAL, True
        req = parse_request(text)
        if req is None:
            return ("Say !master animate art, !master animate cover <TITLE>, "
                    "!master animate all or !master animate status.", True)
        action = req.get("action")
        if action == "status":
            return status_text(), True
        if action == "art":
            target = req.get("target")
            entry = _pick_art(target)
            if entry is None:
                if target:
                    return f"I found no art called {target}, Master. Say !master art list to see the gallery.", True
                return "No art has been made yet, Master. Say !master make art <prompt> first.", True
            res = animate_entry(entry, force=True)
            return str(res.get("line") or "Animation command failed, Master."), True
        if action == "cover":
            target = req.get("target")
            entry = _pick_cover(target)
            if entry is None:
                if target:
                    return (f"I have no cover art for {target}, Master. Make it first with "
                            f"!master make cover art for {target}."), True
                return "No cover art has been made yet, Master.", True
            res = animate_entry(entry, force=True)
            return str(res.get("line") or "Animation command failed, Master."), True
        if action == "all":
            if not _RENDER_LOCK.acquire(blocking=False):
                return "I am already animating another art, Master. Try again when it is done.", True
            try:
                folder = Path(GALLERY_DIR)
                rows = [r for r in gallery_entries(folder)
                        if (folder / str(r.get("file") or "")).is_file()]
                if not rows:
                    return "No art has been made yet, Master. Say !master make art <prompt> first.", True
                made, failed = 0, []
                for row in rows:
                    res = _animate_locked(row, force=True)
                    if res.get("ok"):
                        made += 1
                    else:
                        failed.append(f"{row.get('title')}: {res.get('error') or 'failed'}")
                info = status_info(folder)
                line = (f"Animations made for {made} of {len(rows)} gallery arts, Master. "
                        f"{info['animated']} of {info['total']} arts are animated, "
                        f"{info['loops']} loop files ({_size_text(info['bytes'])}), each "
                        f"{LOOP_S:g} s, {info['frames']} frames at {FPS} fps: MP4 900 and 512, "
                        f"WebP {WEBP_SIZE}, GIF {GIF_SIZE}.")
                if failed:
                    line += " Failed: " + "; ".join(failed[:3]) + "."
                return line, not failed
            finally:
                _RENDER_LOCK.release()
        return "Animation command not understood, Master. Say !master animate status.", True
    except Exception as exc:  # noqa: BLE001
        return f"I could not run the animation command, Master: {type(exc).__name__}: {exc}.", True


def master_level_module():
    import master_level
    return master_level


def failure_line(exc: Exception) -> str:
    return f"I could not run the animation command, Master: {type(exc).__name__}."


# ---------------------------------------------------------------------------
# Command line for timers, tests and live checks
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Slave offline cover art animation studio")
    parser.add_argument("--art", nargs="?", const="", default=None,
                        help="Animate one art by title, slug or file (empty = newest that needs it)")
    parser.add_argument("--cover", default=None,
                        help="Animate the cover art for this song title (empty = newest cover)")
    parser.add_argument("--all", action="store_true", help="Animate every gallery art")
    parser.add_argument("--force", action="store_true", help="Rebuild even when fresh")
    parser.add_argument("--pending", action="store_true", help="Run one pending idle pass now")
    parser.add_argument("--status", action="store_true", help="Show animation studio status")
    parser.add_argument("--json", action="store_true", help="JSON output for --status")
    args = parser.parse_args(argv)
    if args.status:
        if args.json:
            print(json.dumps(status_info(), ensure_ascii=False, indent=1, default=str))
        else:
            print(status_text())
        return 0
    if args.pending:
        res = run_pending_pass(emit=lambda line: print(line, flush=True))
        if res.get("line"):
            print(res["line"])
        elif res.get("skipped"):
            print(f"Pending pass skipped: {res.get('reason')}")
        return 0 if res.get("ok") else 1
    if args.all:
        res = ensure_all(force=args.force, emit=lambda line: print(line, flush=True))
        print(f"Animated {res['animated']} of {res['total']} gallery arts "
              f"(made {res['made']}, already fresh {res['skipped']}, "
              f"failed {len(res['failed'])}, total {_size_text(res['bytes'])}).")
        for bad in res["failed"]:
            print(f"FAILED {bad['title']}: {bad['error']}")
        return 0 if res["ok"] else 1
    if args.cover is not None:
        title = args.cover.strip()
        entry = _pick_cover(title or None)
        if entry is None:
            print(f"No cover art found for {title!r}." if title else "No cover art in the gallery.")
            return 1
        res = animate_entry(entry, force=args.force)
        print(res.get("line") or res.get("error") or "failed")
        return 0 if res.get("ok") else 1
    if args.art is not None:
        target = args.art.strip() or None
        entry = _pick_art(target)
        if entry is None:
            print(f"No art found for {target!r}." if target else "No art in the gallery.")
            return 1
        res = animate_entry(entry, force=args.force)
        print(res.get("line") or res.get("error") or "failed")
        return 0 if res.get("ok") else 1
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
