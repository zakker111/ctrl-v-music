#!/usr/bin/python3
"""CTRL-V best bangers music video builder.

Makes one long 1080p 30 fps H.264/AAC video from Master's 4-5 rated CTRL-V
songs: an AI ALERT intro in the Night Sauna Radio style, then each song with
its own art loop, big animated title card, genre, rating, tracklist, scrolling
ticker and a real audio visualizer.  Every song's audio is measured and
normalized to -14 LUFS / -1 dBTP before the mix.

Run:
  python3 hardcoded-music/code/ctrlv_video.py audio        # measure + normalize
  python3 hardcoded-music/code/ctrlv_video.py test         # 14 s test of song 1
  python3 hardcoded-music/code/ctrlv_video.py all --target-mb 97
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

CODE_DIR = Path(__file__).resolve().parent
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
ROOT = _PROJECT if ((_PROJECT / "sauna-site").is_dir() or (_PROJECT / "hardcoded-music").is_dir()) else REPO_DIR
SITE_DIR = ROOT / "slave-workspace" / "ctrl-v-music-site"
if not SITE_DIR.is_dir():
    SITE_DIR = REPO_DIR
AUDIO_DIR = SITE_DIR / "audio"
ART_DIR = SITE_DIR / "art"
ANIM_DIR = ART_DIR / "anim"
GALLERY_DIR = MUSIC_DIR / "gallery"
FONT_DIR = ROOT / "sauna-site" / "public" / "assets" / "fonts"
if not FONT_DIR.is_dir():
    FONT_DIR = REPO_DIR / "assets" / "fonts"
RATINGS_FILE = MUSIC_DIR / "master-ratings.json"
WORK_DEFAULT = Path("/tmp/ctrlv-video-work")
OUT_REL = Path("video/ctrl-v-best-bangers.mp4")
POSTER_REL = Path("video/ctrl-v-best-bangers-poster.jpg")

FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"

W, H, FPS = 1920, 1080, 30
ART_SIZE = 960
ART_X, ART_Y = (W - ART_SIZE) // 2, 12
PANEL_Y = 976
VIS_Y = 978
VIS_H = 46
TICKER_Y = 1030
TICKER_H = 46

PS_FONT = "PressStart2P-Regular.ttf"
SB_FONT = "Silkscreen-Bold.ttf"
SR_FONT = "Silkscreen-Regular.ttf"

GOLD = (245, 213, 71)
GREEN = (110, 242, 164)
CYAN = (159, 227, 255)
CREAM = (255, 246, 207)
WHITE = (244, 247, 255)
MUTED = (154, 166, 189)
DARK = (8, 11, 20)
INK = (5, 7, 12)

TARGET_I = -14.0
TARGET_TP = -1.0
TARGET_LRA = 11.0
AUDIO_BITRATE = 256
INTRO_S = 5.5
TITLE_S = 5.9
TICKER_SPEED = 125
FLASH_LEN = 0.26

# Master rated 4-5 only (11 songs, checked 2026-12-27: PIXEL PARADISE 3,
# JALKA KYLBY 2 and SPACE SHOOTER 3 are out).  Audio is the site MP3; the art
# loop is a top sauna cabin art loop (never a low-rated cover loop).
SONGS = [
    {
        "title": "MIXABDANT", "list_title": "MIXABDANT",
        "genre": "LEAD SONG", "note": "PIXEL HEART + PASTE THE FUTURE",
        "bpm": 150, "key": "C MAJOR", "rating": 5,
        "audio": "mixabdant.mp3",
        "art": "night-sauna-20261226-172554-0101", "art_title": "NIGHT SAUNA",
        "art_funny": "HOT STEAM, COLD BEER",
        "accent": (255, 176, 32), "accent2": (245, 213, 71),
    },
    {
        "title": "TURBO HEART", "list_title": "TURBO HEART",
        "genre": "16-BIT CHIP DRIVE", "note": "FAST 16TH BASS, HARD OCTAVE FINAL",
        "bpm": 176, "key": "D MINOR", "rating": 4,
        "audio": "turbo-heart.mp3",
        "art": "sled-fast-20261227-011856-9003", "art_title": "SLED FAST",
        "art_funny": "SLED FAST, FLY SLOW",
        "accent": (127, 231, 255), "accent2": (255, 122, 60),
    },
    {
        "title": "COMET RUSH", "list_title": "COMET RUSH",
        "genre": "16-BIT SPACE-CHASE HARDCORE", "note": "HAPPY HARDCORE IN G MAJOR",
        "bpm": 186, "key": "G MAJOR", "rating": 4,
        "audio": "comet-rush.mp3",
        "art": "keep-5-best-20261226-173042-3646", "art_title": "KEEP 5 BEST",
        "art_funny": "THE SKY IS DRUNK TOO",
        "accent": (110, 242, 164), "accent2": (167, 139, 250),
    },
    {
        "title": "WTF_MACHINE", "list_title": "WTF_MACHINE",
        "genre": "ROUGH 8-BIT NES BANGER", "note": "HEARTBEAT KICK, SCREECH BASS",
        "bpm": 152, "key": "A MINOR", "rating": 5,
        "audio": "wtf-machine.mp3",
        "art": "tub-time-20261227-011857-9004", "art_title": "TUB TIME",
        "art_funny": "HOT TUB, COLD BEER",
        "accent": (212, 255, 77), "accent2": (110, 242, 164),
    },
    {
        "title": "JUNGLE FURY", "list_title": "JUNGLE FURY",
        "genre": "DRUM & BASS / JUNGLE", "note": "TWO-STEP BREAKBEAT, REESE BASS",
        "bpm": 174, "key": "E MINOR", "rating": 4,
        "audio": "jungle-fury.mp3",
        "art": "drunk-pack-party-20261226-172554-0303", "art_title": "DRUNK PACK PARTY",
        "art_funny": "SNOWBALLS AND BEER",
        "accent": (125, 255, 92), "accent2": (245, 213, 71),
    },
    {
        "title": "IRON ENGINE", "list_title": "IRON ENGINE",
        "genre": "INDUSTRIAL METAL-TECHNO", "note": "POWER-CHORD RIFF, ANVIL HITS",
        "bpm": 128, "key": "D PHRYGIAN", "rating": 5,
        "audio": "iron-engine.mp3",
        "art": "trail-one-20261227-021307-9107", "art_title": "TRAIL ONE",
        "art_funny": "TWO WHEELS, ONE MOON",
        "accent": (255, 110, 60), "accent2": (255, 211, 77),
    },
    {
        "title": "RAVE WING", "list_title": "RAVE WING",
        "genre": "HAPPY-HARDCORE RAVE", "note": "HOOVER STABS, OFFBEAT PUMP BASS",
        "bpm": 184, "key": "A MINOR", "rating": 4,
        "audio": "slave-rave-wing-20261224-161320.mp3",
        "art": "rink-night-20261227-021307-9102", "art_title": "RINK NIGHT",
        "art_funny": "SKATE NOW, FALL LATER",
        "accent": (255, 122, 224), "accent2": (127, 231, 255),
    },
    {
        "title": "PASTE THE FUTURE", "list_title": "PASTE THE FUTURE",
        "genre": "TECHNO", "note": "128 BPM CLUB TECHNO IN F MINOR",
        "bpm": 128, "key": "F MINOR", "rating": 4,
        "audio": "paste-the-future.mp3",
        "art": "tram-three-20261227-021307-9109", "art_title": "TRAM THREE",
        "art_funny": "NEXT STOP: SAUNA",
        "accent": (53, 232, 255), "accent2": (110, 242, 164),
    },
    {
        "title": "PIXEL HEART", "list_title": "PIXEL HEART",
        "genre": "16-BIT GAME STYLE", "note": "144 BPM C MAJOR GAME THEME",
        "bpm": 144, "key": "C MAJOR", "rating": 4,
        "audio": "pixel-heart.mp3",
        "art": "moon-canoe-20261227-011856-9001", "art_title": "MOON CANOE",
        "art_funny": "ROW ROW ONE MORE ROUND",
        "accent": (255, 120, 184), "accent2": (255, 211, 77),
    },
    {
        "title": "100\u041b\u0418\u0426\u042f (STO LITSA)", "list_title": "STO LITSA",
        "genre": "DANCE POP POWER MIX", "note": "MORE BASS, MORE PUNCH",
        "bpm": 124, "key": "G MINOR", "rating": 5,
        "audio": "sto-litsa.mp3",
        "art": "midnight-swing-20261227-021308-9110", "art_title": "MIDNIGHT SWING",
        "art_funny": "SWING HIGH, SIP LOW",
        "accent": (255, 79, 163), "accent2": (245, 213, 71),
    },
    {
        "title": "ALL IN", "list_title": "ALL IN",
        "genre": "ALL CTRL-V BEATS IN ONE", "note": "105 VOICES, 4-BAR DRUM SOLO, BIG FINALE",
        "bpm": 174, "key": "D MAJOR", "rating": 5,
        "audio": "all-in.mp3",
        "art": "sauna-ferry-20261227-021307-9103", "art_title": "SAUNA FERRY",
        "art_funny": "FERRY FULL, COOLER FULL",
        "accent": (255, 211, 77), "accent2": (110, 242, 164),
    },
]

CREDIT_TEXT = "ART PROJECT OF ZAK AND 4\u20ac SHOES"


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------

def run(cmd: list, timeout: int | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-8:]
        raise RuntimeError(f"command failed ({proc.returncode}): {' '.join(str(c) for c in cmd[:4])}...\n" + "\n".join(tail))
    return proc


_font_cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    key = (name, int(size))
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(str(FONT_DIR / name), int(size))
    return _font_cache[key]


def text_size(txt: str, name: str, size: int, stroke: int = 0) -> tuple[int, int, int, int]:
    """Return (width, height, xoff, yoff) of txt drawn at (0, 0)."""
    f = font(name, size)
    probe = ImageDraw.Draw(Image.new("L", (4, 4)))
    bb = probe.textbbox((0, 0), txt, font=f, stroke_width=stroke)
    return bb[2] - bb[0], bb[3] - bb[1], bb[0], bb[1]


def draw_text(img: Image.Image, x: int, y: int, txt: str, name: str, size: int,
              fill: tuple, align: str = "l", stroke: int = 0,
              stroke_fill: tuple | None = None, shadow: tuple | None = None,
              shadow_off: tuple[int, int] = (5, 5)) -> tuple[int, int]:
    """Draw text with its visual top-left at (x, y) (or top-center when align=center)."""
    d = ImageDraw.Draw(img)
    f = font(name, size)
    w, h, xo, yo = text_size(txt, name, size, stroke)
    if align == "c":
        x = x - w // 2
    elif align == "r":
        x = x - w
    px, py = x - xo, y - yo
    if shadow:
        d.text((px + shadow_off[0], py + shadow_off[1]), txt, font=f, fill=shadow,
               stroke_width=stroke, stroke_fill=shadow)
    d.text((px, py), txt, font=f, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
    return w, h


def draw_segments(img: Image.Image, cx: int, y: int, segments: list[tuple[str, tuple]],
                  name: str, size: int, align: str = "c", stroke: int = 0,
                  stroke_fill: tuple | None = None, shadow: tuple | None = None,
                  shadow_off: tuple[int, int] = (4, 4)) -> tuple[int, int]:
    """Draw several colored text runs on one line. Returns (width, height)."""
    parts = [(t, c, *text_size(t, name, size, stroke)) for t, c in segments]
    total = sum(p[2] for p in parts)
    x = cx - total // 2 if align == "c" else cx
    top = min(p[4] for p in parts)
    d = ImageDraw.Draw(img)
    f = font(name, size)
    height = 0
    for txt, col, w, h, xo, yo in parts:
        px, py = x - xo, y - top - yo
        if shadow:
            d.text((px + shadow_off[0], py + shadow_off[1]), txt, font=f, fill=shadow,
                   stroke_width=stroke, stroke_fill=shadow)
        d.text((px, py), txt, font=f, fill=col, stroke_width=stroke, stroke_fill=stroke_fill)
        x += w
        height = max(height, h)
    return total, height


def wrap_lines(txt: str, name: str, size: int, max_w: int) -> list[str]:
    words = txt.split()
    lines: list[str] = []
    cur = ""
    for word in words:
        test = (cur + " " + word).strip()
        if text_size(test, name, size)[0] <= max_w or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def lerp(a: float, b: float, k: float) -> float:
    return a + (b - a) * k


def lerp_rgb(c1: tuple, c2: tuple, k: float) -> tuple[int, int, int]:
    k = max(0.0, min(1.0, k))
    return tuple(int(round(lerp(c1[i], c2[i], k))) for i in range(3))


def rgba(c: tuple, a: int = 255) -> tuple[int, int, int, int]:
    return (c[0], c[1], c[2], a)


def with_alpha(img: Image.Image, alpha: float) -> Image.Image:
    """Return a copy of an RGBA image with its alpha multiplied by alpha (0..1)."""
    if alpha >= 0.999:
        return img
    out = img.copy()
    a = out.getchannel("A").point(lambda v: int(v * max(0.0, alpha)))
    out.putalpha(a)
    return out


def scale_img(img: Image.Image, s: float) -> Image.Image:
    if abs(s - 1.0) < 0.002:
        return img
    w, h = max(1, int(round(img.width * s))), max(1, int(round(img.height * s)))
    return img.resize((w, h), Image.LANCZOS)


def ease_out(k: float) -> float:
    k = max(0.0, min(1.0, k))
    return 1.0 - (1.0 - k) ** 3


def song_paths(song: dict) -> tuple[Path, Path]:
    audio = AUDIO_DIR / song["audio"]
    loop = ANIM_DIR / f"{song['art']}-900.mp4"
    return audio, loop


def song_plan() -> list[dict]:
    """The song list with real file paths and lengths, checked on disk."""
    plan = []
    for i, song in enumerate(SONGS, 1):
        audio, loop = song_paths(song)
        if not audio.is_file():
            raise FileNotFoundError(f"song audio missing: {audio}")
        if not loop.is_file():
            raise FileNotFoundError(f"art loop missing: {loop}")
        dur = float(run([FFPROBE, "-v", "error", "-show_entries", "format=duration",
                         "-of", "csv=p=0", audio]).stdout.strip())
        row = dict(song)
        row["index"] = i
        row["audio_path"] = str(audio)
        row["loop_path"] = str(loop)
        row["seconds"] = round(dur, 3)
        plan.append(row)
    return plan


# ---------------------------------------------------------------------------
# animations: CTRL-V corner logo, the AI ALERT intro, title card, ticker
# ---------------------------------------------------------------------------

def build_ctrlv_loop(work: Path) -> Path:
    """Animated CTRL-V wordmark (left corner) as a looping RGBA qtrle .mov."""
    seq = work / "ctrlv_seq"
    seq.mkdir(parents=True, exist_ok=True)
    mov = work / "ctrlv_loop.mov"
    bw, bh = 560, 176
    frames = 72
    size = 80
    txt = "CTRL-V"
    tw, th, xo, yo = text_size(txt, PS_FONT, size, 8)
    for i in range(frames):
        t = i / FPS
        frame = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        k = 0.5 + 0.5 * math.sin(2 * math.pi * t / 2.4)
        col = lerp_rgb((245, 213, 71), (110, 242, 164), k)
        col = lerp_rgb(col, (159, 227, 255), 0.35 * (0.5 + 0.5 * math.sin(2 * math.pi * t / 1.2 + 1.0)))
        # little beat bounce every 0.6 s
        beat = (t * 1.6667) % 1.0
        scale = 1.0 + 0.045 * math.sin(2 * math.pi * t / 1.2) + 0.035 * math.exp(-beat * 5.0)
        bob = 3 * math.sin(2 * math.pi * t / 1.8)
        layer = Image.new("RGBA", (tw + 40, th + 40), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        px, py = 20 - xo, 20 - yo
        d.text((px + 7, py + 8), txt, font=font(PS_FONT, size), fill=(0, 0, 0, 230),
               stroke_width=8, stroke_fill=(0, 0, 0, 230))
        d.text((px, py), txt, font=font(PS_FONT, size), fill=rgba(col), stroke_width=7,
               stroke_fill=rgba(INK))
        # glitch slice: shift one band sideways for 3 frames every 1.2 s
        phase = i % 36
        if phase in (20, 21, 22):
            band_y = 20 + (phase - 20) * 18
            band = layer.crop((0, band_y, layer.width, band_y + 16))
            layer.paste((0, 0, 0, 0), (0, band_y, layer.width, band_y + 16))
            layer.alpha_composite(band, (10 if phase == 20 else 16, band_y))
        layer = scale_img(layer, scale)
        frame.alpha_composite(layer, ((bw - layer.width) // 2, int((bh - layer.height) // 2 + bob)))
        frame.save(seq / f"f_{i:03d}.png")
    run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-framerate", str(FPS),
         "-i", str(seq / "f_%03d.png"), "-c:v", "qtrle", "-pix_fmt", "argb", str(mov)])
    return mov


def _hazard_strip(width: int, height: int, period: int = 48, band: int = 24) -> Image.Image:
    """Yellow/black diagonal hazard strip (RGBA)."""
    im = Image.new("RGBA", (width, height), (10, 9, 3, 255))
    d = ImageDraw.Draw(im)
    for x in range(-height, width + period, period):
        d.polygon([(x, height), (x + band, height), (x + band + height, 0), (x + height, 0)],
                  fill=(245, 213, 71, 255))
    return im


def _make_triangle(size: int = 520) -> Image.Image:
    """Warning triangle with AI letters, yellow, like the sauna site alert."""
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = size / 560.0

    def P(pts):
        return [(int(x * s), int(y * s)) for x, y in pts]

    outer = P([(280, 18), (540, 478), (20, 478)])
    inner = P([(280, 150), (446, 432), (114, 432)])
    d.polygon([(x + int(14 * s), y + int(16 * s)) for x, y in outer], fill=(0, 0, 0, 210))
    d.polygon(outer, fill=rgba(GOLD), outline=rgba((10, 9, 3)), width=max(3, int(18 * s)))
    d.line(inner + [inner[0]], fill=rgba((10, 9, 3)), width=max(3, int(16 * s)), joint="curve")
    draw_text(im, int(280 * s), int(286 * s), "AI", PS_FONT, int(124 * s),
              rgba((10, 9, 3)), align="c")
    return im


def _scanlines(strength: int = 26) -> Image.Image:
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for y in range(0, H, 4):
        d.line([(0, y), (W, y)], fill=(0, 0, 0, strength), width=1)
    return im


def build_intro_audio(path: Path, seconds: float = INTRO_S) -> None:
    """Small original alert sting: three AI ALERT beeps, low hum, riser into song 1."""
    sr = 48000
    n = int(round(seconds * sr))
    t = np.arange(n) / sr
    out = np.zeros(n, dtype=np.float64)

    def beep(start: float, dur: float, freq: float, amp: float = 0.2):
        i0 = int(start * sr)
        i1 = min(n, int((start + dur) * sr))
        if i1 <= i0:
            return
        tt = np.arange(i1 - i0) / sr
        env = np.minimum(1.0, tt / 0.006) * np.exp(-tt * 9.0)
        wave_ = (np.sin(2 * np.pi * freq * tt) + 0.28 * np.sin(2 * np.pi * freq * 3 * tt)
                 + 0.12 * np.sin(2 * np.pi * freq * 5 * tt))
        out[i0:i1] += amp * env * wave_

    beep(0.16, 0.24, 880.0, 0.22)
    beep(0.74, 0.24, 660.0, 0.22)
    beep(1.32, 0.30, 880.0, 0.24)
    hum = 0.06 * np.sin(2 * np.pi * 55.0 * t) * (0.75 + 0.25 * np.sin(2 * np.pi * 1.6 * t))
    hum *= np.clip((seconds - t) / 0.6, 0, 1)
    r0 = 3.7
    rt = np.clip(t - r0, 0, None)
    ramp = np.where(t >= r0, np.clip(rt / (seconds - r0), 0, 1) ** 1.8, 0.0)
    sweep_f = 180.0 * (2.0 ** (2.4 * ramp))
    sweep_phase = 2 * np.pi * np.cumsum(sweep_f) / sr
    riser = 0.15 * ramp * np.sin(sweep_phase)
    rng = np.random.default_rng(7)
    noise = rng.standard_normal(n) * 0.05 * ramp
    noise = np.concatenate([[0.0], np.diff(noise)])
    out = out + hum + riser + noise
    fade = np.clip((seconds - t) / 0.035, 0, 1)
    out *= fade
    out = np.tanh(out * 1.1) / 1.1
    left = (out * 32767 * 0.85).astype(np.int16)
    right = (np.roll(out, 24) * 32767 * 0.85).astype(np.int16)
    stereo = np.stack([left, right], axis=1).reshape(-1)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())


def build_intro(work: Path) -> tuple[Path, Path]:
    """Render the AI ALERT intro as 165 frames -> intro.mp4 + intro.wav."""
    seq = work / "intro"
    if seq.exists():
        shutil.rmtree(seq)
    seq.mkdir(parents=True, exist_ok=True)
    total = int(round(INTRO_S * FPS))

    grad = np.zeros((H, W, 3), dtype=np.float32)
    top = np.array([22, 18, 9], dtype=np.float32)
    bot = np.array([6, 7, 11], dtype=np.float32)
    yk = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    grad[:] = top * (1 - yk) + bot * yk
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    glow = np.exp(-(((xx - W / 2) / 760) ** 2 + ((yy - 430) / 430) ** 2))
    grad += glow[:, :, None] * np.array([44, 34, 8], dtype=np.float32)
    bg = Image.fromarray(np.clip(grad, 0, 255).astype(np.uint8), "RGB").convert("RGBA")

    strip = _hazard_strip(W + 96, 28)
    tri = _make_triangle(520)
    scan = _scanlines(26)

    def text_layer(builder, w=W, h=200) -> Image.Image:
        lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        builder(lay)
        return lay

    def b_alert(lay):
        draw_text(lay, W // 2, 26, "AI ALERT", PS_FONT, 104, rgba(GOLD), align="c",
                  stroke=10, stroke_fill=rgba((10, 9, 3)), shadow=(0, 0, 0, 230), shadow_off=(7, 8))

    def b_made(lay):
        draw_segments(lay, W // 2, 26, [("IT IS ALL ", CREAM), ("AI", GREEN), (" MADE", CREAM)],
                      PS_FONT, 76, align="c", stroke=9, stroke_fill=rgba((10, 9, 3)),
                      shadow=(0, 0, 0, 230), shadow_off=(6, 7))

    def b_all(lay):
        draw_segments(lay, W // 2, 22, [("ALL OF THIS IS MADE BY ", CREAM), ("AI", GREEN),
                                        (" WITH ", CREAM), ("HUMAN INPUTS", GREEN)],
                      SB_FONT, 56, align="c", shadow=(0, 0, 0, 230), shadow_off=(4, 5))

    def b_credit(lay):
        draw_segments(lay, W // 2, 22, [("AI PROJECT FROM ", GOLD), ("ZAK", GREEN),
                                        (" AND ", GOLD), ("4\u20ac SHOES", GREEN)],
                      SB_FONT, 48, align="c", shadow=(0, 0, 0, 230), shadow_off=(4, 5))

    def b_bottom(lay):
        draw_segments(lay, W // 2, 22, [("CTRL-V", GOLD), ("  ///  ", MUTED),
                                        ("BEST BANGERS", CREAM), ("  ///  ", MUTED),
                                        ("MASTER RATED 4-5 / 5", GREEN), ("  ///  ", MUTED),
                                        (f"{len(SONGS)} TRACKS", CREAM)],
                      SB_FONT, 32, align="c", shadow=(0, 0, 0, 230), shadow_off=(3, 3))

    l_alert = text_layer(b_alert, W, 170)
    l_made = text_layer(b_made, W, 120)
    l_all = text_layer(b_all, W, 84)
    l_credit = text_layer(b_credit, W, 80)
    l_bottom = text_layer(b_bottom, W, 70)

    wav = work / "intro.wav"
    build_intro_audio(wav)
    mp4 = work / "intro_raw.mp4"

    def paste_layer(frame, layer, y, alpha, scale=1.0, slide=0.0, x=None):
        if alpha <= 0.003:
            return
        img = with_alpha(layer, alpha)
        if abs(scale - 1.0) > 0.002:
            img = scale_img(img, scale)
        px = (W - img.width) // 2 if x is None else x
        frame.alpha_composite(img, (int(px), int(y + slide + (layer.height - img.height) / 2)))

    for i in range(total):
        t = i / FPS
        frame = bg.copy()
        off = int(t * 70) % 48
        frame.alpha_composite(strip.crop((off, 0, off + W, 28)), (0, 0))
        frame.alpha_composite(strip.crop((off, 0, off + W, 28)), (0, H - 28))
        d = ImageDraw.Draw(frame)
        d.rectangle([0, 28, W, 31], fill=rgba(GOLD))
        d.rectangle([0, H - 32, W, H - 29], fill=rgba(GOLD))

        # triangle: pop in, then bob, wobble and pulse
        tk = ease_out(min(1.0, t / 0.35))
        tri_s = 0.78 + 0.22 * tk
        if t > 1.8:
            tri_s *= 1.0 + 0.035 * math.sin(2 * math.pi * (t - 1.8) / 0.72)
        ang = 0.0 if t < 1.8 else 2.4 * math.sin(2 * math.pi * (t - 1.8) / 1.44)
        ti = scale_img(tri, tri_s)
        if abs(ang) > 0.05:
            ti = ti.rotate(ang, resample=Image.BICUBIC, expand=True)
        ti = with_alpha(ti, min(1.0, t / 0.3))
        bob = 0 if t < 1.8 else 7 * math.sin(2 * math.pi * (t - 1.8) / 1.44)
        base_cy = 44 + tri.height * 0.78 / 2
        frame.alpha_composite(ti, (int((W - ti.width) // 2), int(base_cy - ti.height / 2 + bob)))

        # AI ALERT slam-in
        if t >= 0.12:
            k = min(1.0, (t - 0.12) / 0.30)
            s = 1.45 + (1.0 - 1.45) * ease_out(k)
            if k >= 1.0:
                s = 1.0 + 0.022 * math.sin(2 * math.pi * (t - 0.42) / 0.72)
            paste_layer(frame, l_alert, 386, min(1.0, k * 2.4), scale=s)
        # IT IS ALL AI MADE pop
        if t >= 0.55:
            k = min(1.0, (t - 0.55) / 0.32)
            s = 0.70 + 0.30 * ease_out(k) + 0.05 * math.sin(min(1.0, k) * math.pi)
            paste_layer(frame, l_made, 566, min(1.0, k * 2.4), scale=s)
        # ALL OF THIS IS MADE BY AI WITH HUMAN INPUTS
        if t >= 0.98:
            k = min(1.0, (t - 0.98) / 0.32)
            paste_layer(frame, l_all, 690, min(1.0, k * 2.4), slide=(1.0 - ease_out(k)) * 46)
        # AI PROJECT FROM ZAK AND 4€ SHOES
        if t >= 1.38:
            k = min(1.0, (t - 1.38) / 0.32)
            paste_layer(frame, l_credit, 782, min(1.0, k * 2.4), slide=(1.0 - ease_out(k)) * 46)
        # bottom line
        if t >= 1.78:
            k = min(1.0, (t - 1.78) / 0.32)
            paste_layer(frame, l_bottom, 926, min(1.0, k * 2.4), slide=(1.0 - ease_out(k)) * 24)

        frame.alpha_composite(scan, (0, 0))
        if t > 1.8:
            bar_y = int(((t - 1.8) * 260) % (H + 120)) - 60
            frame.alpha_composite(Image.new("RGBA", (W, 70), (110, 242, 164, 16)), (0, bar_y))
        if (i % 27) in (8, 9):
            frame = Image.blend(frame, Image.new("RGBA", (W, H), (0, 0, 0, 255)), 0.06)
        if t >= INTRO_S - 0.32:
            k = min(1.0, (t - (INTRO_S - 0.32)) / 0.28)
            frame = Image.blend(frame, Image.new("RGBA", (W, H), (255, 255, 255, 255)), k * k)
        frame.convert("RGB").save(seq / f"f_{i:04d}.png")
    run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-framerate", str(FPS),
         "-i", str(seq / "f_%04d.png"), "-c:v", "libx264", "-preset", "veryfast", "-crf", "14",
         "-pix_fmt", "yuv420p", "-r", str(FPS), "-g", "60", str(mp4)])
    return mp4, wav


# ---------------------------------------------------------------------------
# per-song overlays: static base, title card animation, ticker
# ---------------------------------------------------------------------------

def draw_side_overlay(song: dict, idx: int, total: int) -> Image.Image:
    """RGBA layer: art frame, side info, tracklist, bottom panel, credit pill."""
    acc, acc2 = song["accent"], song["accent2"]
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    # art glow + frame
    x0, y0, x1, y1 = ART_X, ART_Y, ART_X + ART_SIZE, ART_Y + ART_SIZE
    for grow, a in ((22, 26), (14, 44), (8, 80)):
        d.rounded_rectangle([x0 - grow, y0 - grow, x1 + grow, y1 + grow], radius=18 + grow,
                            outline=rgba(acc, a), width=10)
    d.rounded_rectangle([x0 - 5, y0 - 5, x1 + 5, y1 + 5], radius=16, outline=rgba((0, 0, 0), 220), width=12)
    d.rounded_rectangle([x0 - 2, y0 - 2, x1 + 2, y1 + 2], radius=14, outline=rgba(acc), width=6)
    d.rounded_rectangle([x0 + 6, y0 + 6, x1 - 6, y1 - 6], radius=10, outline=rgba(acc2, 90), width=2)

    # bottom panel
    d.rectangle([0, PANEL_Y, W, H], fill=rgba((6, 8, 14), 244))
    d.rectangle([0, PANEL_Y, W, PANEL_Y + 4], fill=rgba(acc))
    d.rectangle([0, PANEL_Y + 4, W, PANEL_Y + 6], fill=rgba(acc2, 170))
    d.rectangle([0, TICKER_Y - 3, W, TICKER_Y - 2], fill=rgba(acc, 90))

    # --- left column ---
    lx = 26
    draw_text(im, lx, 150, "TRACK", SB_FONT, 22, rgba(MUTED))
    draw_text(im, lx, 178, f"{idx:02d} / {total:02d}", PS_FONT, 50, rgba(acc),
              shadow=(0, 0, 0, 220), shadow_off=(4, 5))
    draw_text(im, lx, 268, "MASTER RATED", SB_FONT, 22, rgba(MUTED))
    draw_text(im, lx, 296, f"{song['rating']} / 5", PS_FONT, 66, rgba(GOLD),
              shadow=(0, 0, 0, 220), shadow_off=(5, 6))
    d.rectangle([lx, 396, 452, 398], fill=rgba(acc, 150))

    draw_text(im, lx, 414, "GENRE", SB_FONT, 22, rgba(MUTED))
    gy = 446
    for line in wrap_lines(song["genre"], SB_FONT, 30, 420):
        draw_text(im, lx, gy, line, SB_FONT, 30, rgba(WHITE), shadow=(0, 0, 0, 200), shadow_off=(2, 3))
        gy += 34
    gy += 10
    for line in wrap_lines(song["note"], SR_FONT, 22, 420):
        draw_text(im, lx, gy, line, SR_FONT, 22, rgba(acc2))
        gy += 27

    by = 650
    d.rounded_rectangle([lx, by, lx + 200, by + 104], radius=14, fill=rgba((16, 20, 32), 230),
                        outline=rgba(acc, 140), width=2)
    draw_text(im, lx + 16, by + 14, "BPM", SB_FONT, 20, rgba(MUTED))
    draw_text(im, lx + 16, by + 44, str(song["bpm"]), PS_FONT, 34, rgba(WHITE))
    bx2 = lx + 220
    d.rounded_rectangle([bx2, by, bx2 + 206, by + 104], radius=14, fill=rgba((16, 20, 32), 230),
                        outline=rgba(acc2, 140), width=2)
    draw_text(im, bx2 + 14, by + 14, "KEY", SB_FONT, 20, rgba(MUTED))
    ksize = 26
    while ksize > 13 and text_size(song["key"], PS_FONT, ksize)[0] > 176:
        ksize -= 1
    draw_text(im, bx2 + 14, by + 52 + (26 - ksize) // 2, song["key"], PS_FONT, ksize, rgba(WHITE))

    draw_text(im, lx, 800, "ART LOOP", SB_FONT, 22, rgba(MUTED))
    draw_text(im, lx, 830, song["art_title"], SB_FONT, 32, rgba(acc),
              shadow=(0, 0, 0, 220), shadow_off=(3, 3))
    draw_text(im, lx, 874, f'"{song["art_funny"]}"', SR_FONT, 22, rgba(CREAM))
    draw_text(im, lx, 922, "SAUNA CABIN ART", SB_FONT, 20, rgba(MUTED, 190))

    # --- right column ---
    rx = 1452
    pill = [rx - 4, 24, 1908, 76]
    d.rounded_rectangle(pill, radius=12, fill=rgba((6, 8, 14), 225), outline=rgba(acc, 160), width=2)
    cw, ch, cx0, cy0 = text_size(CREDIT_TEXT, SB_FONT, 19)
    draw_text(im, (pill[0] + pill[2]) // 2, pill[1] + (pill[3] - pill[1] - ch) // 2,
              CREDIT_TEXT, SB_FONT, 19, rgba(CREAM), align="c")

    draw_text(im, rx, 112, "THE BANGERS", SB_FONT, 22, rgba(MUTED))
    d.rectangle([rx, 142, 1906, 144], fill=rgba(acc, 150))
    ry = 158
    for i, s in enumerate(SONGS, 1):
        active = (i == idx)
        row_h = 36
        if active:
            d.rounded_rectangle([rx - 6, ry - 3, 1908, ry + row_h - 5], radius=9,
                                fill=rgba(acc, 52), outline=rgba(acc, 210), width=2)
            d.rectangle([rx - 6, ry - 3, rx - 1, ry + row_h - 5], fill=rgba(acc))
            draw_text(im, rx + 6, ry + 4, f"{i:02d}", SB_FONT, 22, rgba(acc))
            draw_text(im, rx + 48, ry + 4, s["list_title"], SB_FONT, 22, rgba(WHITE))
            draw_text(im, 1896, ry + 6, f"{s['rating']}/5", SB_FONT, 20, rgba(GOLD), align="r")
        else:
            draw_text(im, rx + 6, ry + 4, f"{i:02d}", SB_FONT, 22, rgba(MUTED, 170))
            draw_text(im, rx + 48, ry + 4, s["list_title"], SR_FONT, 22, rgba(MUTED, 205))
            draw_text(im, 1896, ry + 6, f"{s['rating']}/5", SR_FONT, 20, rgba(MUTED, 150), align="r")
        ry += row_h

    ry += 10
    d.rectangle([rx, ry, 1906, ry + 2], fill=rgba(acc, 130))
    ry += 16
    draw_text(im, rx, ry, f"{total} BANGERS BACK TO BACK", SB_FONT, 21, rgba(CREAM))
    ry += 30
    draw_text(im, rx, ry, "ALL INSTRUMENTAL", SB_FONT, 21, rgba(MUTED))
    ry += 28
    draw_text(im, rx, ry, "NO VOCALS", SB_FONT, 21, rgba(MUTED))
    ry += 34
    draw_text(im, rx, ry, "IT IS ALL AI MADE", SB_FONT, 21, rgba(GREEN))
    ry += 28
    draw_text(im, rx, ry, "WITH HUMAN INPUTS", SB_FONT, 21, rgba(GREEN))
    ry += 44
    d.rounded_rectangle([rx - 4, ry, 1908, ry + 74], radius=12, fill=rgba((16, 20, 32), 225),
                        outline=rgba(acc2, 140), width=2)
    draw_text(im, (rx + 1906) // 2, ry + 12, "ART PROJECT OF", SB_FONT, 20, rgba(MUTED), align="c")
    draw_text(im, (rx + 1906) // 2, ry + 38, "ZAK AND 4\u20ac SHOES", SB_FONT, 24, rgba(acc2), align="c")
    return im


def build_static_base(song: dict, idx: int, total: int, work: Path) -> Path:
    """One RGBA PNG: blurred dark still of the art loop + side panels/frame/bottom bar.

    The middle art square stays transparent, so the moving art loop shows there.
    """
    sdir = work / "songs"
    sdir.mkdir(parents=True, exist_ok=True)
    base_path = sdir / f"base_{idx:02d}.png"
    frame_png = sdir / f"loopframe_{idx:02d}.png"
    run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-ss", "0.4",
         "-i", song["loop_path"], "-frames:v", "1", str(frame_png)])
    art = Image.open(frame_png).convert("RGB")
    big = art.resize((W, W), Image.LANCZOS)
    top = (big.height - H) // 2
    big = big.crop((0, top, W, top + H))
    small = big.resize((480, 270), Image.BILINEAR).filter(ImageFilter.GaussianBlur(11))
    bg = small.resize((W, H), Image.BICUBIC)
    bg = ImageEnhance.Brightness(bg).enhance(0.44)
    bg = ImageEnhance.Color(bg).enhance(0.72)
    base = bg.convert("RGBA")
    # keep the art square see-through so the moving art loop shows there
    d = ImageDraw.Draw(base)
    d.rectangle([ART_X, ART_Y, ART_X + ART_SIZE - 1, ART_Y + ART_SIZE - 1], fill=(0, 0, 0, 0))
    side = draw_side_overlay(song, idx, total)
    base.alpha_composite(side, (0, 0))
    base.save(base_path)
    frame_png.unlink(missing_ok=True)
    return base_path


def draw_title_card(song: dict, idx: int, total: int) -> Image.Image:
    """Big title card: song title, genre, rating, BPM, art name."""
    acc, acc2 = song["accent"], song["accent2"]
    title = song["title"]
    tsize = 88
    while tsize > 40 and text_size(title, PS_FONT, tsize, 8)[0] > 1240:
        tsize -= 4
    tw, th, _, _ = text_size(title, PS_FONT, tsize, 8)
    band_w = max(1180, min(1560, tw + 140))
    band_w = min(band_w, W - 80)
    band_h = 312
    im = Image.new("RGBA", (band_w, band_h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for grow, a in ((16, 30), (9, 60)):
        d.rounded_rectangle([-grow + 4, -grow + 4, band_w + grow - 4, band_h + grow - 4],
                            radius=34 + grow, outline=rgba(acc, a), width=12)
    d.rounded_rectangle([4, 4, band_w - 4, band_h - 4], radius=30, fill=rgba((8, 11, 20), 240),
                        outline=rgba(acc), width=6)
    d.rounded_rectangle([14, 14, band_w - 14, band_h - 14], radius=22, outline=rgba(acc2, 110), width=2)
    for cx, cy in ((26, 26), (band_w - 26, 26), (26, band_h - 26), (band_w - 26, band_h - 26)):
        d.rectangle([cx - 8, cy - 8, cx + 8, cy + 8], fill=rgba(acc))

    cx = band_w // 2
    draw_segments(im, cx, 34, [("NOW PLAYING", acc), ("  ///  ", MUTED),
                               (f"{idx:02d} / {total:02d}", CREAM), ("  ///  ", MUTED),
                               (f"MASTER RATED {song['rating']}/5", GOLD)],
                  SB_FONT, 28, align="c")
    draw_text(im, cx, 84, title, PS_FONT, tsize, rgba(WHITE), align="c", stroke=8,
              stroke_fill=rgba(INK), shadow=rgba(acc2, 230), shadow_off=(6, 7))
    draw_text(im, cx, 84 + th + 30, song["genre"], SB_FONT, 38, rgba(acc), align="c",
              shadow=(0, 0, 0, 220), shadow_off=(3, 4))
    line4 = f"{song['bpm']} BPM  \u00b7  {song['key']}  \u00b7  ART: {song['art_title']}"
    draw_text(im, cx, band_h - 58, line4, SR_FONT, 26, rgba(CREAM), align="c")
    return im


def build_title_anim(song: dict, idx: int, total: int, work: Path) -> Path:
    """Animated title card as a short RGBA qtrle .mov (slide in, hold, fade out)."""
    seq = work / "titles" / f"t_{idx:02d}"
    if seq.exists():
        shutil.rmtree(seq)
    seq.mkdir(parents=True, exist_ok=True)
    mov = work / "titles" / f"title_{idx:02d}.mov"
    card = draw_title_card(song, idx, total)
    total_frames = int(round(TITLE_S * FPS))
    top_pad = 20
    canvas_h = card.height + top_pad * 2
    base_x = (W - card.width) // 2
    for i in range(total_frames):
        t = i / FPS
        frame = Image.new("RGBA", (W, canvas_h), (0, 0, 0, 0))
        e = ease_out(min(1.0, t / 0.55))
        x = base_x - int(round(340 * (1.0 - e)))
        fade_in = min(1.0, max(0.0, (t - 0.05) / 0.35))
        fade_out = min(1.0, max(0.0, (TITLE_S - t) / 0.9))
        alpha = min(fade_in, fade_out)
        if alpha > 0.004:
            visible_w = W - x  # clip when sliding in from the left
            if visible_w <= 0:
                continue
            piece = card if x >= 0 else card.crop((-x, 0, card.width, card.height))
            if x < 0:
                pass
            px = max(0, x)
            frame.alpha_composite(with_alpha(piece, alpha), (px, top_pad))
        frame.save(seq / f"f_{i:03d}.png")
    run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-framerate", str(FPS),
         "-i", str(seq / "f_%03d.png"), "-c:v", "qtrle", "-pix_fmt", "argb", str(mov)])
    shutil.rmtree(seq, ignore_errors=True)
    return mov


def build_ticker(song: dict, idx: int, total: int, path: Path) -> int:
    """Scrolling ticker strip PNG (two copies side by side). Returns tile width."""
    acc, acc2 = song["accent"], song["accent2"]
    size = 26
    sep = "  ///  "
    items: list[tuple[str, tuple]] = [
        (f"NOW PLAYING: {song['title']}", CREAM),
        (sep, acc),
        (song["genre"], acc2),
        (sep, acc),
        (f"MASTER RATED {song['rating']}/5", GOLD),
        (sep, acc),
        (f"TRACK {idx:02d}/{total:02d}", CREAM),
        (sep, acc),
        (f"ART LOOP: {song['art_title']} - {song['art_funny']}", acc2),
        (sep, acc),
        ("CTRL-V", GOLD),
        (sep, acc),
        (CREDIT_TEXT, CREAM),
        (sep, acc),
        ("IT IS ALL AI MADE - ALL INSTRUMENTAL - NO VOCALS", GREEN),
        (sep, acc),
    ]

    def cycle_width(seq):
        return sum(text_size(t, PS_FONT, size)[0] for t, _ in seq)

    cycle = list(items)
    while cycle_width(cycle) < 2100:
        cycle = cycle + list(items)
    tile = max(2100, cycle_width(cycle))
    tile_im = Image.new("RGBA", (tile, TICKER_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(tile_im)
    x = 0
    f = font(PS_FONT, size)
    for txt, col in cycle:
        _, h, xo, yo = text_size(txt, PS_FONT, size, 3)
        d.text((x - xo + 2, 9 - yo + 2), txt, font=f, fill=(0, 0, 0, 210), stroke_width=3,
               stroke_fill=(0, 0, 0, 210))
        d.text((x - xo, 9 - yo), txt, font=f, fill=rgba(col), stroke_width=3, stroke_fill=rgba(INK))
        x += text_size(txt, PS_FONT, size)[0]
    strip = Image.new("RGBA", (tile * 2, TICKER_H), (0, 0, 0, 0))
    strip.alpha_composite(tile_im, (0, 0))
    strip.alpha_composite(tile_im, (tile, 0))
    strip.save(path)
    return tile


# ---------------------------------------------------------------------------
# audio: measure + two-pass loudnorm
# ---------------------------------------------------------------------------

def measure_levels(path: str | Path) -> dict:
    proc = subprocess.run([FFMPEG, "-hide_banner", "-nostats", "-i", str(path),
                           "-af", "ebur128=peak=true", "-f", "null", "-"],
                          capture_output=True, text=True)
    txt = proc.stderr
    i = txt.rfind("Summary:")
    seg = txt[i:] if i >= 0 else txt

    def grab(pat, cast=float):
        m = re.search(pat, seg)
        return cast(m.group(1)) if m else None

    return {
        "i": grab(r"I:\s+(-?[\d.]+) LUFS"),
        "lra": grab(r"LRA:\s+(-?[\d.]+) LU"),
        "tp": grab(r"Peak:\s+(-?[\d.]+) dBFS"),
    }


def media_duration(path: str | Path) -> float:
    return float(run([FFPROBE, "-v", "error", "-show_entries", "format=duration",
                      "-of", "csv=p=0", str(path)]).stdout.strip())


def normalize_song(audio_path: str, out_wav: Path) -> dict:
    """Two-pass EBU R128 loudnorm to -14 LUFS / -1 dBTP / linear."""
    base = f"loudnorm=I={TARGET_I}:TP={TARGET_TP}:LRA={TARGET_LRA}"
    p1 = run([FFMPEG, "-hide_banner", "-nostats", "-i", audio_path, "-af",
              base + ":print_format=json", "-f", "null", "-"])
    txt = p1.stderr
    j0, j1 = txt.rfind("{"), txt.rfind("}")
    meas = json.loads(txt[j0:j1 + 1])
    af = (f"{base}:measured_I={meas['input_i']}:measured_TP={meas['input_tp']}:"
          f"measured_LRA={meas['input_lra']}:measured_thresh={meas['input_thresh']}:"
          f"offset={meas['target_offset']}:linear=true:print_format=json")
    p2 = run([FFMPEG, "-y", "-hide_banner", "-nostats", "-i", audio_path, "-af", af,
              "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)])
    j0, j1 = p2.stderr.rfind("{"), p2.stderr.rfind("}")
    info = {}
    try:
        info = json.loads(p2.stderr[j0:j1 + 1])
    except Exception:
        pass
    before = {"i": float(meas["input_i"]), "tp": float(meas["input_tp"]), "lra": float(meas["input_lra"])}
    after = measure_levels(out_wav)
    return {"before": before, "after": after,
            "normalization_type": info.get("normalization_type"),
            "target_offset": info.get("target_offset")}


def concat_wavs(parts: list[Path], out: Path) -> None:
    """Concatenate PCM s16le 48 kHz stereo WAVs into one WAV."""
    params = None
    frames: list[bytes] = []
    for p in parts:
        with wave.open(str(p), "rb") as wf:
            cur = (wf.getnchannels(), wf.getsampwidth(), wf.getframerate())
            if params is None:
                params = cur
            elif cur != params:
                raise RuntimeError(f"wav format mismatch in {p}: {cur} != {params}")
            frames.append(wf.readframes(wf.getnframes()))
    with wave.open(str(out), "wb") as wf:
        wf.setnchannels(params[0])
        wf.setsampwidth(params[1])
        wf.setframerate(params[2])
        wf.writeframes(b"".join(frames))


# ---------------------------------------------------------------------------
# per-song video render (high-quality intermediate, fast filter graph)
# ---------------------------------------------------------------------------

def render_song_video(song: dict, idx: int, total: int, work: Path,
                      crf: int | None = None, preset: str | None = None,
                      threads: int = 8) -> Path:
    """Render one song segment (video only) to a high-quality intermediate."""
    crf = int(crf if crf is not None else os.environ.get("CTRLV_RAW_CRF", "14"))
    preset = preset or os.environ.get("CTRLV_RAW_PRESET", "veryfast")
    sdir = work / "songs"
    sdir.mkdir(parents=True, exist_ok=True)
    tag = f"{idx:02d}"
    base_png = sdir / f"base_{tag}.png"
    if not base_png.exists():
        build_static_base(song, idx, total, work)
    title_mov = work / "titles" / f"title_{tag}.mov"
    if not title_mov.exists():
        build_title_anim(song, idx, total, work)
    ticker_png = sdir / f"ticker_{tag}.png"
    tile_w = build_ticker(song, idx, total, ticker_png)
    out = sdir / f"song_{tag}.mp4"
    dur = song["seconds"]
    acc, acc2 = song["accent"], song["accent2"]
    col1 = "0x%02x%02x%02x" % acc
    col2 = "0x%02x%02x%02x" % acc2
    ctrlv = work / "ctrlv_loop.mov"

    fc = (
        "color=c=black:s=1920x1080:r=30[canvas];"
        "[1:v]fps=30,scale=960:960:flags=lanczos[fg];"
        "[canvas][fg]overlay=480:12[c1];"
        "[c1][0:v]overlay=0:0:format=auto[c2];"
        f"[4:a]showfreqs=s=1920x{VIS_H}:mode=bar:ascale=sqrt:fscale=log:win_size=2048:"
        f"colors={col1}|{col2}:rate=30,format=rgba,colorkey=0x000000:similarity=0.12:blend=0.06[vis];"
        f"[c2][vis]overlay=0:{VIS_Y}[b2];"
        f"[b2][3:v]overlay=x='-mod(t*{TICKER_SPEED},{tile_w})':y={TICKER_Y}[b3];"
        f"[b3][2:v]overlay=0:326:enable='lt(t,{TITLE_S})':eof_action=pass[t1];"
        "[t1][5:v]overlay=8:12:format=auto,fps=30[outv]"
    )
    cmd = [
        FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(base_png),
        "-stream_loop", "-1", "-i", song["loop_path"],
        "-i", str(title_mov),
        "-i", str(ticker_png),
        "-i", str(song["norm_wav"]),
        "-stream_loop", "-1", "-i", str(ctrlv),
        "-filter_complex", fc, "-map", "[outv]",
        "-t", f"{dur:.3f}", "-an",
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-r", str(FPS), "-g", "60", "-threads", str(threads),
        "-movflags", "+faststart", str(out),
    ]
    run(cmd)
    return out


# ---------------------------------------------------------------------------
# final assembly
# ---------------------------------------------------------------------------

def extract_frame(video: Path, when: float, out_png: Path) -> None:
    run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{max(0.0, when):.3f}",
         "-i", str(video), "-frames:v", "1", str(out_png)])


def build_poster(video: Path, when: float, out_jpg: Path, width: int = 1280) -> None:
    tmp = out_jpg.with_suffix(".tmp.png")
    extract_frame(video, when, tmp)
    im = Image.open(tmp).convert("RGB")
    im = im.resize((width, int(width * im.height / im.width)), Image.LANCZOS)
    im.save(out_jpg, quality=86, optimize=True, progressive=True)
    tmp.unlink(missing_ok=True)


def do_audio(plan: list[dict], work: Path) -> list[dict]:
    (work / "audio").mkdir(parents=True, exist_ok=True)
    levels = []
    for song in plan:
        tag = f"{song['index']:02d}"
        wav = work / "audio" / f"{tag}.wav"
        info = normalize_song(song["audio_path"], wav)
        song["norm_wav"] = str(wav)
        song["seconds"] = round(media_duration(wav), 3)
        info["title"] = song["title"]
        info["seconds"] = song["seconds"]
        info["file"] = song["audio"]
        levels.append(info)
        print(f"  audio {tag} {song['title']}: {info['before']['i']:.1f} -> "
              f"{info['after']['i']:.1f} LUFS, TP {info['before']['tp']:.1f} -> {info['after']['tp']:.1f} dBTP",
              flush=True)
    return levels


def build_final(plan: list[dict], work: Path, out_path: Path, poster_path: Path | None,
                target_mb: float, crf: int, preset: str, jobs: int,
                final_preset: str = "fast") -> dict:
    t0 = time.time()
    (work / "songs").mkdir(parents=True, exist_ok=True)
    levels_path = work / "levels.json"
    if levels_path.exists():
        levels = json.loads(levels_path.read_text())
    else:
        print("Audio normalization (two-pass loudnorm)...", flush=True)
        levels = do_audio(plan, work)
        levels_path.write_text(json.dumps(levels, indent=1))
    for song in plan:
        wav = work / "audio" / f"{song['index']:02d}.wav"
        song["norm_wav"] = str(wav)
        song["seconds"] = round(media_duration(wav), 3)

    if not (work / "ctrlv_loop.mov").exists():
        print("Building CTRL-V logo animation...", flush=True)
        build_ctrlv_loop(work)
    intro_mp4 = work / "intro_raw.mp4"
    intro_wav = work / "intro.wav"
    if not intro_mp4.exists() or not intro_wav.exists():
        print("Building AI ALERT intro...", flush=True)
        build_intro(work)

    total = len(plan)
    print(f"Rendering {total} song segments (raw crf {crf}, preset {preset}, {jobs} jobs)...", flush=True)
    todo = []
    for song in plan:
        seg = work / "songs" / f"song_{song['index']:02d}.mp4"
        if os.environ.get("CTRLV_REUSE") == "1" and seg.exists() and seg.stat().st_size > 10000:
            continue
        todo.append(song)
    if todo:
        with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
            futs = {}
            threads = max(2, 8 // max(1, jobs))
            for song in todo:
                futs[pool.submit(render_song_video, song, song["index"], total, work,
                                 crf, preset, threads)] = song
            for fut in futs:
                seg = fut.result()
                print(f"  done {seg.name}: {seg.stat().st_size / 1e6:.1f} MB  ({time.time() - t0:.0f}s)", flush=True)
    seg_paths = [work / "songs" / f"song_{song['index']:02d}.mp4" for song in plan]

    concat_list = work / "concat.txt"
    all_segs = [intro_mp4] + seg_paths
    concat_list.write_text("".join(f"file '{p}'\n" for p in all_segs))
    video_all = work / "video_all.mp4"
    run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", str(concat_list), "-c", "copy", str(video_all)])
    audio_parts = [intro_wav] + [Path(song["norm_wav"]) for song in plan]
    audio_all = work / "audio_all.wav"
    concat_wavs(audio_parts, audio_all)
    total_dur = media_duration(audio_all)
    print(f"Total length {total_dur:.2f} s ({int(total_dur // 60)}:{int(total_dur % 60):02d}); "
          f"video_all {video_all.stat().st_size / 1e6:.1f} MB ({time.time() - t0:.0f}s)", flush=True)

    mix_before = measure_levels(audio_all)
    # The ffmpeg AAC encoder overshoots true peaks (measured +0.4 dBTP from a
    # -2.5 dBTP mix), so the mix gets one dynamic loudnorm pass with a lower
    # true-peak target.  A quick audio-only AAC pre-check proves the encoded
    # true peak and loudness before the long video pass 2 runs.
    audio_mix = work / "audio_mix.wav"
    precheck = work / "audio_precheck.m4a"
    tp_target = None
    mix_limited = {}
    enc_check = {}
    for cand in (-2.5, -3.0, -3.5, -4.0, -4.5, -5.0):
        run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(audio_all),
             "-af", f"loudnorm=I={TARGET_I}:TP={cand}:LRA={TARGET_LRA}",
             "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(audio_mix)])
        run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(audio_mix),
             "-c:a", "aac", "-b:a", f"{AUDIO_BITRATE}k", "-ar", "48000", "-ac", "2", str(precheck)])
        mix_limited = measure_levels(audio_mix)
        enc_check = measure_levels(precheck)
        tp_target = cand
        print(f"  audio pre-check (loudnorm TP {cand}): wav I {mix_limited['i']} TP {mix_limited['tp']} "
              f"-> AAC I {enc_check['i']} TP {enc_check['tp']}", flush=True)
        if enc_check["tp"] <= -1.0 and abs(enc_check["i"] - TARGET_I) <= 0.7:
            break
    out_path.parent.mkdir(parents=True, exist_ok=True)
    audio_bytes = AUDIO_BITRATE * 1000 / 8 * total_dur + 60000
    no_budget = (not target_mb) or target_mb <= 0
    common_v = ["-c:v", "libx264", "-preset", final_preset, "-pix_fmt", "yuv420p",
                "-r", str(FPS), "-g", "150", "-profile:v", "high", "-level", "4.1"]
    aac = ["-c:a", "aac", "-b:a", f"{AUDIO_BITRATE}k", "-ar", "48000", "-ac", "2",
           "-movflags", "+faststart", "-shortest", "-t", f"{total_dur:.3f}"]
    if no_budget:
        print(f"Final single-pass encode (crf {crf + 8}, preset {final_preset})...", flush=True)
        run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(video_all),
             "-i", str(audio_mix), "-map", "0:v:0", "-map", "1:a:0"] + common_v +
            ["-crf", str(crf + 8)] + aac + [str(out_path)])
    else:
        budget_bytes = target_mb * 1_000_000
        video_kbps = int(max(120, (budget_bytes - audio_bytes) * 8 / total_dur / 1000))
        passlog = work / "x264_2pass"
        rate = ["-b:v", f"{video_kbps}k", "-maxrate", f"{int(video_kbps * 1.6)}k",
                "-bufsize", f"{int(video_kbps * 3.0)}k"]
        print(f"Final two-pass encode: {video_kbps} kbps video + {AUDIO_BITRATE} kbps AAC, "
              f"{total_dur:.1f} s, target {target_mb} MB", flush=True)
        run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(video_all)] + common_v +
            rate + ["-pass", "1", "-passlogfile", str(passlog), "-an", "-f", "null", "/dev/null"])
        print(f"  pass 1 done ({time.time() - t0:.0f}s)", flush=True)
        run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(video_all),
             "-i", str(audio_mix), "-map", "0:v:0", "-map", "1:a:0"] + common_v + rate +
            ["-pass", "2", "-passlogfile", str(passlog)] + aac + [str(out_path)])
        final_levels = measure_levels(out_path)
        print(f"  pass 2 done: I {final_levels['i']} LUFS, TP {final_levels['tp']} dBTP "
              f"({time.time() - t0:.0f}s)", flush=True)

    final_levels = measure_levels(out_path)
    probe = json.loads(run([FFPROBE, "-v", "error", "-show_entries",
                            "format=duration,size,bit_rate:stream=codec_name,codec_type,width,height,"
                            "r_frame_rate,pix_fmt,sample_rate,channels,bit_rate,profile",
                            "-of", "json", str(out_path)]).stdout)
    starts = {}
    acc = INTRO_S
    for song in plan:
        starts[song["title"]] = round(acc, 3)
        acc += song["seconds"]
    report = {
        "output": str(out_path),
        "size_bytes": out_path.stat().st_size,
        "size_mb": round(out_path.stat().st_size / 1e6, 2),
        "duration_s": round(total_dur, 2),
        "intro_s": INTRO_S,
        "levels": levels,
        "mix_before": mix_before,
        "mix_limited": mix_limited,
        "loudnorm_tp_target": tp_target,
        "audio_precheck": enc_check,
        "final": final_levels,
        "probe": probe,
        "songs": [{k: s[k] for k in ("index", "title", "genre", "bpm", "key", "rating", "seconds",
                                      "audio", "art", "art_title", "art_funny", "accent", "accent2")}
                  for s in plan],
        "song_starts": starts,
    }
    if poster_path:
        build_poster(out_path, INTRO_S + 2.9, poster_path)
        report["poster"] = str(poster_path)
    (work / "report.json").write_text(json.dumps(report, indent=1))
    print(f"Final: {out_path}  {report['size_mb']} MB  {total_dur:.1f} s  "
          f"LUFS {final_levels['i']}  TP {final_levels['tp']} dBTP  ({time.time() - t0:.0f}s)", flush=True)
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["audio", "test", "all", "plan", "frames"], nargs="?", default="all")
    ap.add_argument("--work", default=str(WORK_DEFAULT))
    ap.add_argument("--out", default=str(SITE_DIR / OUT_REL))
    ap.add_argument("--poster", default=str(SITE_DIR / POSTER_REL))
    ap.add_argument("--target-mb", type=float, default=0)
    ap.add_argument("--crf", type=int, default=14)
    ap.add_argument("--preset", default="veryfast")
    ap.add_argument("--final-preset", default="fast")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--test-seconds", type=float, default=14.0)
    args = ap.parse_args(argv)
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    plan = song_plan()

    if args.cmd == "plan":
        total = sum(s["seconds"] for s in plan) + INTRO_S
        print(f"{len(plan)} songs, {total / 60:.1f} min total (with {INTRO_S}s intro)")
        for s in plan:
            print(f" {s['index']:02d} {s['rating']}/5 {s['title']} {s['seconds']:.1f}s  "
                  f"{s['audio']}  art={s['art_title']}")
        return 0

    if args.cmd == "audio":
        levels = do_audio(plan, work)
        (work / "levels.json").write_text(json.dumps(levels, indent=1))
        for row in levels:
            print(f"{row['title']}: before I={row['before']['i']} TP={row['before']['tp']} "
                  f"-> after I={row['after']['i']} TP={row['after']['tp']} ({row['normalization_type']})")
        return 0

    if args.cmd == "test":
        levels_path = work / "levels.json"
        if not levels_path.exists():
            levels = do_audio(plan[:1], work)
            levels_path.write_text(json.dumps(levels, indent=1))
        song = dict(plan[0])
        song["norm_wav"] = str(work / "audio" / "01.wav")
        if not (work / "ctrlv_loop.mov").exists():
            build_ctrlv_loop(work)
        test_wav = work / "audio" / "test_01.wav"
        run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", song["norm_wav"],
             "-t", str(args.test_seconds), "-c:a", "pcm_s16le", str(test_wav)])
        song["norm_wav"] = str(test_wav)
        song["seconds"] = args.test_seconds
        for f in (work / "songs" / "base_01.png", work / "songs" / "ticker_01.png",
                  work / "titles" / "title_01.mov"):
            f.unlink(missing_ok=True)
        t0 = time.time()
        seg = render_song_video(song, 1, len(plan), work, crf=args.crf, preset=args.preset, threads=8)
        dt = time.time() - t0
        out = work / f"test_raw.mp4"
        shutil.move(str(seg), str(out))
        sz = out.stat().st_size
        print(f"test raw: {out} {sz / 1e6:.2f} MB for {args.test_seconds}s -> "
              f"{sz * 8 / args.test_seconds / 1e6:.2f} Mbps, {dt:.1f}s")
        return 0

    if args.cmd == "frames":
        report = json.loads((work / "report.json").read_text())
        video = Path(report["output"])
        fdir = work / "check"
        fdir.mkdir(exist_ok=True)
        extract_frame(video, 2.4, fdir / "intro_2.png")
        for s in report["songs"]:
            t = report["song_starts"][s["title"]]
            extract_frame(video, t + 2.6, fdir / f"song_{s['index']:02d}_title.png")
            extract_frame(video, t + s["seconds"] * 0.6, fdir / f"song_{s['index']:02d}_mid.png")
        print("frames in", fdir)
        return 0

    report = build_final(plan, work, Path(args.out), Path(args.poster) if args.poster else None,
                         args.target_mb, args.crf, args.preset, args.jobs, args.final_preset)
    print(json.dumps({k: report[k] for k in ("output", "size_mb", "duration_s", "final")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
