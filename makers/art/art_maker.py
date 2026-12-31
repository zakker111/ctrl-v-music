#!/usr/bin/python3
"""Slave art maker: offline pixel-art pictures from a prompt or from Slave itself.

Every picture is drawn on jaska with Pillow and numpy only, in the CTRL-V
Night Sauna Radio cover style from art_sauna.py: log cabin, pine forest, a big
moon or sun with a face, the white husky mascot, the brown owl, the little dog
pack, beer bottles, green cans, spills, foam moustaches and HIC!/BURP! comic
bubbles. Default output is a 512 x 512 PNG; 900 px and 3000 px are also
available. Pixel title text and the caption sit on the art, prompts pick the
scene, mood, drinking level and caption, and a seed makes everything
deterministic when the prompt names one. Each art is saved in the protected
gallery folder with its prompt, date, title, seed and a short description, and
mirrored into the CTRL-V site folder with a small gallery next to the songs.

When Master gives no prompt, Slave writes one with the usual local Ollama
model ladder from its goal, memory and taste. If the model is busy or offline,
a built-in prompt from the last song or diary line is used, so an art job
never fails with a bare Error. Automatic art runs at most one daily art plus
idle extras under the usual idle gates, and Master's own requests always work.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html as html_mod
import json
import math
import os
import random
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont
import numpy as np

import art_sauna
import master_level
try:
    import model_usage
except Exception:  # standalone repo copy has no dashboard model_usage helper
    model_usage = None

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
LIVE_GALLERY_DIR = BASE / "hardcoded-music" / "gallery"
ORIGINALS_DIR = BASE / "hardcoded-music" / "originals"
ORIGINAL_ANIM_DIR = BASE / "hardcoded-music" / "original-anim"
# The first artworks we made: the original Night Sauna Radio covers (FIRST
# ROUND, seven covers). They live in their own section and never mix with the
# live Night Sauna gallery index. The six old off-style early Art Maker pieces
# were taken out of the section on 2026-12-27 and backed up in
# dashboard/.backups/original-art-early-20261227-071211/.
ORIGINAL_ART = (
    {"title": "HOPE[A] NUOLI STANDS HIS GROUND", "tag": "FRONT \u00b7 original Night Sauna Radio cover", "file": "cover-front.png", "size": 3000},
    {"title": "THE NERVOUS PACK", "tag": "BACK \u00b7 original Night Sauna Radio cover", "file": "cover-back.png", "size": 3000},
    {"title": "EVERYTHING IS ALRIGHT", "tag": "WASTED \u00b7 original Night Sauna Radio cover", "file": "cover-wasted.png", "size": 3000},
    {"title": "DRUNK AS FUCK", "tag": "DRUNK PACK \u00b7 original Night Sauna Radio cover", "file": "cover-pack.png", "size": 3000},
    {"title": "EVERYONE IS OUT", "tag": "PASSED OUT \u00b7 original Night Sauna Radio cover", "file": "cover-passed.png", "size": 3000},
    {"title": "ONE MORE ROUND", "tag": "LAST CALL \u00b7 original Night Sauna Radio cover", "file": "cover-lastcall.png", "size": 3000},
    {"title": "CAT-ASTROPHE", "tag": "CAT MENACE \u00b7 original Night Sauna Radio cover", "file": "cover-cat.png", "size": 3000},
)
INDEX_NAME = "index.json"
PUBLISH_STATE_FILE = DASH / ".state" / "art-publish.json"
_PUBLISH_LOCK = threading.Lock()
SITE_DIR = BASE / "slave-workspace" / "ctrl-v-music-site"
if not SITE_DIR.is_dir():
    SITE_DIR = REPO_DIR
SITE_ART_DIR = SITE_DIR / "art"
SITE_PAGE = SITE_DIR / "index.html"
LOCAL_PAGE = BASE / "hardcoded-music" / "studio" / "index.html"
AUTO_STATE_FILE = DASH / ".state" / "art-auto.json"
LOG_FILE = BASE / "hardcoded-music" / "logs" / "art-maker.log"
SONGS_DIR = BASE / "hardcoded-music" / "songs"
TASTE_FILE = BASE / "hardcoded-music" / "taste.json"
DIARY_DIRS = (
    DASH / ".state" / "logs" / "diary",
    DASH / ".state" / "diary",
    Path.home() / ".local" / "state" / "diary",
)
GOAL_FILE = DASH / ".state" / "memory" / "master-goal.md"
INTERESTS_FILE = BASE / "hardcoded-music" / "interests.md"
COMMANDS_FILE = DASH / ".state" / "commands.yaml"

ART_SIZE = 512
LOGICAL_SIZE = 128
SCALE = ART_SIZE // LOGICAL_SIZE
MAX_TITLE_CHARS = 22
MAX_LIST_ROWS = 5
SELF_PROMPT_MAX_CHARS = 150
AUTO_DAILY_MAX = 1
AUTO_IDLE_MAX = 1
AUTO_IDLE_GAP_SECONDS = 20 * 60
AUTO_CHECK_SECONDS = 300
AUTO_FIRST_DELAY = 45
MODEL_READY_TIMEOUT = 1.5
# The usual small-model ladder. The heavy 7b model is never loaded for a short
# art prompt, so qwen2.5:0.5b stays warm and is never unloaded by art work.
MODEL_LADDER = (
    ("qwen2.5:0.5b", 6.0),
    ("qwen2.5:1.5b", 8.0),
    ("qwen2.5:3b", 10.0),
)
SELF_PROMPT_SYSTEM = (
    "You are Slave, Master's own AI on jaska. You make original offline pixel-art "
    "pictures in the CTRL-V Night Sauna Radio world: night sauna, day sauna by the lake, "
    "inside the sauna, last call at the bar, cat on the roof, ice fishing, campfire, "
    "bus stop in snow, aurora sky, sauna stove and snow fight. The moon drinks beer and "
    "the sun smiles. Pick one or two characters from a grey cat, a white husky, a brown "
    "owl and the little dog pack. Pick a mood: calm, tipsy or drunk. Every art needs its "
    "own funny line. Write ONE short art prompt, 8 to 18 words, with the scene, the "
    "characters, the mood and a funny line like funny: \"ONE MORE ROUND\". Reply with "
    "only the prompt, no quotes around the whole prompt, no list, no explanation, no markdown."
)
_REFUSAL_WORDS = (
    "i cannot", "i can't", "as an ai", "my model", "error", "sorry,", "unable to",
)
STOP_WORDS = {
    "a", "an", "the", "of", "for", "with", "and", "or", "in", "on", "at", "to",
    "under", "over", "near", "by", "from", "into", "very", "some", "make", "art",
    "picture", "image", "draw", "drawing", "painting", "create", "cover", "new",
    "please", "master", "slave", "me", "my", "about",
}
_FONT_CACHE: dict[int, ImageFont.ImageFont] = {}

# ---------------------------------------------------------------------------
# Palette and prompts
# ---------------------------------------------------------------------------

THEMES = {
    "night": {
        "name": "neon night",
        "sky": [(6, 6, 22), (14, 10, 40), (30, 14, 68), (62, 22, 104)],
        "far": (34, 22, 74), "mid": (20, 14, 46), "near": (10, 8, 26),
        "accent": (255, 72, 176), "accent2": (70, 230, 255),
        "glow": (255, 214, 96), "text": (248, 246, 255),
        "banner": (8, 6, 22), "ground": (14, 10, 34),
    },
    "warm": {
        "name": "warm ember",
        "sky": [(36, 8, 16), (88, 20, 22), (170, 54, 28), (244, 128, 42)],
        "far": (128, 38, 30), "mid": (80, 22, 24), "near": (34, 10, 14),
        "accent": (255, 164, 48), "accent2": (255, 86, 48),
        "glow": (255, 228, 130), "text": (255, 246, 226),
        "banner": (24, 6, 10), "ground": (46, 14, 18),
    },
    "forest": {
        "name": "deep forest",
        "sky": [(6, 18, 22), (10, 34, 34), (18, 58, 48), (38, 92, 66)],
        "far": (24, 68, 50), "mid": (14, 46, 38), "near": (6, 24, 22),
        "accent": (150, 240, 96), "accent2": (84, 220, 180),
        "glow": (255, 236, 140), "text": (238, 255, 242),
        "banner": (4, 16, 14), "ground": (8, 28, 24),
    },
    "ocean": {
        "name": "cold ocean",
        "sky": [(6, 14, 34), (10, 30, 64), (20, 58, 104), (48, 108, 152)],
        "far": (24, 72, 112), "mid": (14, 44, 78), "near": (6, 22, 44),
        "accent": (90, 224, 255), "accent2": (64, 140, 255),
        "glow": (238, 250, 255), "text": (236, 250, 255),
        "banner": (4, 12, 28), "ground": (8, 28, 54),
    },
    "day": {
        "name": "bright day",
        "sky": [(40, 100, 180), (70, 140, 220), (130, 190, 245), (250, 226, 166)],
        "far": (96, 148, 110), "mid": (60, 116, 86), "near": (28, 68, 52),
        "accent": (255, 214, 64), "accent2": (255, 110, 120),
        "glow": (255, 244, 176), "text": (255, 252, 238),
        "banner": (20, 44, 82), "ground": (44, 92, 66),
    },
    "candy": {
        "name": "candy pop",
        "sky": [(44, 14, 52), (92, 26, 92), (168, 52, 144), (250, 132, 190)],
        "far": (150, 54, 128), "mid": (88, 28, 86), "near": (40, 12, 46),
        "accent": (255, 120, 190), "accent2": (110, 230, 255),
        "glow": (255, 236, 160), "text": (255, 240, 250),
        "banner": (28, 8, 34), "ground": (52, 16, 58),
    },
    "purple": {
        "name": "dream purple",
        "sky": [(12, 8, 34), (30, 16, 72), (64, 28, 120), (120, 66, 184)],
        "far": (70, 40, 130), "mid": (42, 22, 86), "near": (18, 10, 42),
        "accent": (190, 120, 255), "accent2": (90, 230, 255),
        "glow": (255, 224, 140), "text": (246, 240, 255),
        "banner": (10, 6, 28), "ground": (24, 12, 54),
    },
    "metal": {
        "name": "iron metal",
        "sky": [(10, 12, 18), (24, 28, 38), (44, 52, 64), (78, 90, 104)],
        "far": (58, 68, 82), "mid": (34, 42, 54), "near": (14, 18, 26),
        "accent": (255, 92, 64), "accent2": (130, 210, 240),
        "glow": (255, 210, 120), "text": (240, 244, 250),
        "banner": (8, 10, 16), "ground": (18, 22, 30),
    },
}

COLOR_WORDS = {
    "red": (255, 64, 64), "crimson": (220, 30, 60), "blue": (64, 140, 255),
    "cyan": (64, 230, 255), "teal": (32, 210, 180), "green": (80, 220, 110),
    "emerald": (30, 190, 120), "lime": (180, 255, 80), "yellow": (255, 230, 80),
    "gold": (255, 200, 60), "golden": (255, 200, 60), "orange": (255, 140, 50),
    "amber": (255, 180, 70), "purple": (170, 100, 255), "violet": (150, 90, 240),
    "magenta": (255, 70, 220), "pink": (255, 120, 180), "white": (245, 245, 255),
    "black": (12, 12, 18), "brown": (140, 90, 60),
}

THEME_WORDS = (
    ("warm", ("sauna", "fire", "ember", "flame", "sunset", "warm", "desert",
              "heat", "autumn", "western", "saloon", "dusty", "gold")),
    ("ocean", ("ocean", "sea", "water", "lake", "wave", "beach", "island",
               "rain", "ice", "winter", "snow", "cold", "river", "harbor", "ballad")),
    ("forest", ("forest", "tree", "woods", "jungle", "green", "nature", "leaf")),
    ("candy", ("heart", "love", "pink", "valentine", "candy", "waltz")),
    ("purple", ("purple", "magic", "dream", "violet", "galaxy", "voice")),
    ("metal", ("robot", "metal", "iron", "steel", "gray", "grey", "industrial",
               "machine", "core")),
    ("day", ("day", "sunny", "sun", "spring", "flower", "sky", "cloud", "happy",
             "bright", "puzzle", "calm")),
    ("night", ("night", "neon", "cyber", "synthwave", "rave", "dark", "city",
               "street", "arcade", "game", "chip", "synth", "radio", "music",
               "song", "dance", "party", "space", "star", "moon", "midnight",
               "rocket", "comet", "planet", "eurodance")),
)


def _font(size: int) -> ImageFont.ImageFont:
    key = int(size)
    if key not in _FONT_CACHE:
        try:
            _FONT_CACHE[key] = ImageFont.load_default(size=key)
        except TypeError:  # old Pillow without scalable default
            _FONT_CACHE[key] = ImageFont.load_default()
    return _FONT_CACHE[key]


def _text_size(text: str, size: int) -> tuple[int, int]:
    box = _font(size).getbbox(text)
    return max(0, box[2] - box[0]), max(0, box[3] - box[1])


def _paste_text(img: Image.Image, text: str, x: int, y: int, size: int,
                fill, align: str = "left", outline=None) -> int:
    """Draw crisp pixel text on the small logical canvas (upscaled later)."""
    w, h = _text_size(text, size)
    box = _font(size).getbbox(text)
    if align == "center":
        x = x - w // 2
    elif align == "right":
        x = x - w
    px, py = int(round(x - box[0])), int(round(y - box[1]))
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).text((px, py), text, font=_font(size), fill=255)
    mask = mask.point(lambda v: 255 if v >= 120 else 0)
    if outline is not None:
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            img.paste(outline, (0, 0), ImageChops.offset(mask, dx, dy))
    img.paste(fill, (0, 0), mask)
    return w


def _fit_title(title: str) -> tuple[list[str], int]:
    """Wrap the title into at most two lines in the largest readable size."""
    clean = " ".join(str(title or "SLAVE ART").upper().split())[:MAX_TITLE_CHARS + 6]
    for size in (11, 10, 9, 8, 7, 6, 5):
        words = clean.split()
        lines: list[str] = []
        cur = ""
        for word in words:
            cand = (cur + " " + word).strip()
            if not cur or _text_size(cand, size)[0] <= 112:
                cur = cand
            else:
                lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
        if len(lines) <= 2 and all(_text_size(line, size)[0] <= 114 for line in lines):
            return lines, size
    return [clean[:16]], 5


def _parse_seed(prompt: str) -> int | None:
    match = re.search(r"(?i)\bseed\s*[=:]?\s*(\d{1,10})\b", str(prompt or ""))
    if not match:
        return None
    try:
        value = int(match.group(1))
    except ValueError:
        return None
    return value if value > 0 else None


def _theme_for(low: str, rng: random.Random) -> tuple[str, dict]:
    for key, words in THEME_WORDS:
        if any(re.search(r"(?<![a-z])" + re.escape(word) + r"(?![a-z])", low) for word in words):
            return key, dict(THEMES[key])
    keys = ["night", "warm", "forest", "ocean", "purple", "candy", "day", "metal"]
    key = keys[rng.randrange(len(keys))]
    return key, dict(THEMES[key])


def _explicit_colors(low: str) -> list[str]:
    found: list[tuple[int, str]] = []
    for word in COLOR_WORDS:
        match = re.search(r"(?<![a-z])" + re.escape(word) + r"(?![a-z])", low)
        if match:
            found.append((match.start(), word))
    found.sort()
    out: list[str] = []
    for _pos, word in found:
        if word not in out:
            out.append(word)
    return out


def _clean_prompt_for_words(prompt: str) -> str:
    text = re.sub(r"(?i)\bseed\s*[=:]?\s*\d{1,10}\b", " ", str(prompt or ""))
    return " ".join(text.lower().split())


def _title_from_prompt(prompt: str, explicit: str | None = None) -> str:
    if explicit and str(explicit).strip():
        title = " ".join(str(explicit).upper().split())
        title = re.sub(r"^(?:COVER ART (?:FOR )?|ART OF |THE )", "", title).strip()
        return (title or "SLAVE ART")[:MAX_TITLE_CHARS]
    low = _clean_prompt_for_words(prompt)
    low = re.sub(r"^cover\s+art\s+(?:for\s+)?", "", low).strip()
    low = re.sub(r"^(?:make|create|draw|paint)\s+(?:me\s+)?(?:an?\s+)?(?:new\s+)?"
                 r"(?:cover\s+)?(?:art|picture|image|drawing|painting)\s*(?:of|for|about|with)?\s*",
                 "", low).strip()
    words = [re.sub(r"[^a-z0-9]", "", w) for w in re.split(r"\s+", low)]
    picked: list[str] = []
    for word in words:
        if not word or word in STOP_WORDS or word.upper() in picked:
            continue
        picked.append(word.upper())
        if len(picked) >= 3:
            break
    if not picked:
        return "SLAVE ART"
    return " ".join(picked)[:MAX_TITLE_CHARS]


# ---------------------------------------------------------------------------
# Offline pixel-art renderer
# ---------------------------------------------------------------------------

def _disc(d: ImageDraw.ImageDraw, cx: int, cy: int, r: int, fill) -> None:
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill)


def _sky(d: ImageDraw.ImageDraw, pal: dict, W: int, H: int) -> None:
    sky = pal["sky"]
    steps = len(sky) - 1
    for y in range(H):
        t = y / max(1, H - 1)
        pos = t * steps
        i = min(steps - 1, int(pos))
        f = pos - i
        c = tuple(int(sky[i][k] + (sky[i + 1][k] - sky[i][k]) * f) for k in range(3))
        # small quantize for a 16-bit feel
        c = tuple((v // 8) * 8 for v in c)
        d.line((0, y, W, y), fill=c)


def _stars(d: ImageDraw.ImageDraw, rng: random.Random, pal: dict, W: int,
           count: int = 42, max_y: int = 78) -> None:
    for _ in range(count):
        x, y = rng.randrange(2, W - 2), rng.randrange(3, max_y)
        color = rng.choice([pal["text"], pal["glow"], pal["accent2"]])
        d.point((x, y), fill=color)
        if rng.random() < 0.16:
            d.line((x - 1, y, x + 1, y), fill=color)
            d.line((x, y - 1, x, y + 1), fill=color)


def _sun_moon(d: ImageDraw.ImageDraw, rng: random.Random, pal: dict, W: int,
              moon: bool = False) -> None:
    cx = rng.choice([26, 34, W - 36, W - 28])
    cy = rng.randint(20, 36)
    r = rng.randint(12, 17)
    if moon:
        _disc(d, cx, cy, r + 4, pal["mid"])
        _disc(d, cx, cy, r, pal["glow"])
        _disc(d, cx + 5, cy - 3, r - 3, pal["sky"][2])
    else:
        _disc(d, cx, cy, r + 6, pal["far"])
        _disc(d, cx, cy, r + 3, pal["accent2"])
        _disc(d, cx, cy, r, pal["glow"])


def _ground(d: ImageDraw.ImageDraw, pal: dict, W: int, H: int, y: int) -> None:
    d.rectangle((0, y, W, H), fill=pal["ground"])
    d.line((0, y, W, y), fill=pal["mid"])


def _mountains(d: ImageDraw.ImageDraw, rng: random.Random, pal: dict, W: int,
               snow: bool = False) -> None:
    for layer, colour in enumerate((pal["far"], pal["mid"])):
        base = 82 - layer * 8
        x = -rng.randint(0, 12)
        while x < W:
            w = rng.randint(24, 42)
            h = rng.randint(18, 36 - layer * 8)
            peak = (x + w // 2, base - h)
            d.polygon([(x, base), peak, (x + w, base)], fill=colour)
            if snow and layer == 0:
                d.polygon([peak, (peak[0] - 6, peak[1] + 9),
                           (peak[0] + 6, peak[1] + 9)], fill=pal["text"])
            x += rng.randint(15, 26)
        d.rectangle((0, base, W, 92), fill=colour)


def _scene_mountains(img, d, rng, pal, W, H, low, cover):
    snow = any(w in low for w in ("snow", "winter", "ice", "cold", "frost"))
    _sun_moon(d, rng, pal, W, moon=not snow and rng.random() < 0.5)
    _mountains(d, rng, pal, W, snow=snow)
    _ground(d, pal, W, H, 86)


def _scene_city(img, d, rng, pal, W, H, low, cover):
    _stars(d, rng, pal, W, 30, 70)
    _sun_moon(d, rng, pal, W, moon=True)
    base = 86
    for _ in range(15):
        bw = rng.randint(8, 16)
        bh = rng.randint(22, 58)
        x = rng.randint(-4, W - bw + 2)
        colour = rng.choice([pal["far"], pal["mid"], pal["near"]])
        d.rectangle((x, base - bh, x + bw, base), fill=colour)
        if rng.random() < 0.35:
            d.line((x + bw // 2, base - bh - 6, x + bw // 2, base - bh), fill=pal["far"])
        for wy in range(base - bh + 4, base - 4, 5):
            for wx in range(x + 2, x + bw - 2, 4):
                if rng.random() < 0.42:
                    d.rectangle((wx, wy, wx + 1, wy + 1),
                                fill=rng.choice([pal["glow"], pal["accent"], pal["accent2"]]))
    _ground(d, pal, W, H, base)
    d.rectangle((0, base, W, H), fill=pal["near"])
    for y in range(base + 4, 90, 5):
        d.line((0, y, W, y), fill=pal["mid"])


def _scene_sea(img, d, rng, pal, W, H, low, cover):
    _sun_moon(d, rng, pal, W, moon=("night" in low or "moon" in low))
    horizon = 68
    d.rectangle((0, horizon, W, H), fill=pal["far"])
    for y in range(horizon + 3, H, 3):
        x = rng.randint(-6, 10)
        while x < W:
            seg = rng.randint(8, 22)
            d.line((x, y, x + seg, y), fill=rng.choice([pal["mid"], pal["accent2"], pal["far"]]))
            x += seg + rng.randint(4, 12)
    # reflection of the sun/moon column
    for y in range(horizon + 2, 88, 3):
        w = rng.randint(3, 12)
        x = rng.randint(36, W - 40)
        d.line((x - w, y, x + w, y), fill=pal["glow"])
    if any(w in low for w in ("boat", "ship", "sail")):
        d.polygon([(52, 70), (76, 70), (70, 78), (58, 78)], fill=pal["near"])
        d.line((64, 46, 64, 70), fill=pal["text"])
        d.polygon([(66, 48), (82, 66), (66, 66)], fill=pal["text"])
    _ground(d, pal, W, H, 88)


def _scene_forest(img, d, rng, pal, W, H, low, cover):
    _stars(d, rng, pal, W, 24, 55)
    _sun_moon(d, rng, pal, W, moon=True)
    base = 86
    for x in range(-6, W + 4, 11):
        h = rng.randint(26, 54)
        w = rng.randint(8, 12)
        d.rectangle((x + w // 2 - 1, base - 8, x + w // 2 + 1, base), fill=pal["near"])
        for level in range(3):
            top = base - h + level * (h // 4)
            half = w // 2 + level * 2
            d.polygon([(x + w // 2, top), (x + w // 2 - half, top + h // 2 + 4),
                       (x + w // 2 + half, top + h // 2 + 4)],
                      fill=rng.choice([pal["mid"], pal["far"], pal["near"]]))
    _ground(d, pal, W, H, base)


def _scene_sauna(img, d, rng, pal, W, H, low, cover):
    """A night sauna: wooden cabin, glowing window, stove embers and steam."""
    _stars(d, rng, pal, W, 34, 54)
    _sun_moon(d, rng, pal, W, moon=True)
    lake_y = 84
    d.rectangle((0, lake_y, W, H), fill=pal["ground"])
    for y in range(lake_y + 2, H, 3):
        x = rng.randint(0, 18)
        while x < W:
            seg = rng.randint(6, 18)
            d.line((x, y, x + seg, y), fill=pal["mid"])
            x += seg + rng.randint(5, 12)
    wood = (112, 58, 32)
    dark_wood = (72, 34, 22)
    # cabin body and roof
    d.rectangle((30, 48, 98, 86), fill=wood)
    for y in range(52, 86, 5):
        d.line((31, y, 97, y), fill=dark_wood)
    d.polygon([(24, 50), (64, 24), (104, 50)], fill=pal["mid"])
    d.line(((24, 50), (64, 24)), fill=pal["accent"])
    d.line(((64, 24), (104, 50)), fill=pal["accent"])
    # chimney
    d.rectangle((80, 20, 88, 38), fill=dark_wood)
    d.rectangle((78, 18, 90, 22), fill=pal["near"])
    # door and glowing sauna window
    d.rectangle((57, 62, 72, 86), fill=pal["near"])
    d.rectangle((60, 66, 68, 70), fill=dark_wood)
    d.rectangle((37, 57, 51, 70), fill=pal["glow"])
    d.line((44, 57, 44, 70), fill=dark_wood)
    d.line((37, 63, 51, 63), fill=dark_wood)
    # faint glow around the window
    for gx, gy in ((35, 55), (53, 55), (35, 72), (53, 72)):
        d.point((gx, gy), fill=pal["accent"])
    # sauna stove with embers
    d.rectangle((82, 70, 94, 86), fill=pal["near"])
    d.rectangle((84, 66, 92, 70), fill=dark_wood)
    for _ in range(24):
        ex = rng.randint(75, 103)
        ey = rng.randint(56, 82)
        d.point((ex, ey), fill=rng.choice([pal["accent"], pal["glow"], pal["accent2"]]))
    # steam curls from the chimney and roof
    for curl in range(5):
        sx = 84 + rng.randint(-4, 4)
        sy = 16 - curl * 4
        _disc(d, sx + rng.randint(-2, 2), sy, max(2, 4 - curl // 2),
              rng.choice([pal["text"], pal["far"], pal["mid"]]))
    for _ in range(14):
        sx = rng.randint(34, 98)
        sy = rng.randint(30, 58)
        d.point((sx, sy), fill=pal["text"])
    _ground(d, pal, W, H, 88)
    # foreground bench silhouette
    d.rectangle((8, 88, 34, 92), fill=dark_wood)


def _scene_space(img, d, rng, pal, W, H, low, cover):
    _stars(d, rng, pal, W, 70, 88)
    cx, cy = rng.randint(82, 100), rng.randint(28, 42)
    r = rng.randint(16, 22)
    _disc(d, cx, cy, r, pal["accent2"])
    _disc(d, cx - 5, cy - 5, r - 5, pal["far"])
    for band in range(3):
        y = cy - r + 6 + band * 8
        d.line((cx - r, y, cx + r, y - 2), fill=pal["mid"])
    d.ellipse((cx - r - 12, cy - 5, cx + r + 12, cy + 5), outline=pal["accent"], width=2)
    if any(w in low for w in ("rocket", "ship", "astronaut")):
        d.polygon([(38, 28), (48, 54), (28, 54)], fill=pal["text"])
        d.rectangle((28, 54, 48, 60), fill=pal["mid"])
        d.polygon([(28, 60), (48, 60), (38, 74)], fill=pal["glow"])
        d.polygon([(38, 38), (31, 54), (24, 58)], fill=pal["accent"])
        d.polygon([(38, 38), (45, 54), (52, 58)], fill=pal["accent"])
    for _ in range(3):
        x = rng.randint(6, 40)
        y = rng.randint(10, 34)
        d.line((x, y, x + rng.randint(10, 20), y + rng.randint(6, 12)), fill=pal["text"])
    _ground(d, pal, W, H, 88)
    for _ in range(8):
        d.point((rng.randint(0, W), rng.randint(88, H)), fill=pal["far"])


def _scene_desert(img, d, rng, pal, W, H, low, cover):
    _stars(d, rng, pal, W, 18, 45)
    sun_x, sun_y = 64 + rng.randint(-8, 8), 40
    _disc(d, sun_x, sun_y, 24, pal["accent"])
    _disc(d, sun_x, sun_y, 18, pal["glow"])
    for ridge in range(3):
        y = 66 + ridge * 8
        d.ellipse((-30, y, 80 + ridge * 20, y + 40), fill=pal["far"])
        d.ellipse((40, y - 4, 170, y + 42), fill=pal["mid"] if ridge else pal["far"])
        d.rectangle((0, y + 12, W, H), fill=pal["far"] if ridge < 2 else pal["ground"])
    if "cactus" in low:
        d.rectangle((92, 58, 97, 86), fill=(40, 120, 60))
        d.rectangle((86, 68, 92, 72), fill=(40, 120, 60))
        d.rectangle((86, 60, 89, 70), fill=(40, 120, 60))
        d.rectangle((97, 64, 103, 68), fill=(40, 120, 60))
        d.rectangle((101, 56, 104, 66), fill=(40, 120, 60))
    _ground(d, pal, W, H, 88)


def _scene_castle(img, d, rng, pal, W, H, low, cover):
    _stars(d, rng, pal, W, 32, 60)
    _sun_moon(d, rng, pal, W, moon=rng.random() < 0.7)
    base = 86
    d.polygon([(0, base), (34, 60), (62, 78), (94, 54), (W, base)], fill=pal["far"])
    d.rectangle((44, 48, 84, base), fill=pal["mid"])
    d.rectangle((34, 34, 48, base), fill=pal["far"])
    d.rectangle((80, 28, 94, base), fill=pal["far"])
    for x in range(44, 84, 6):
        d.rectangle((x, 44, x + 3, 48), fill=pal["mid"])
    for x in (34, 80):
        for y in (30, 36):
            d.rectangle((x + 2, y, x + 4, y + 2), fill=pal["mid"])
    d.rectangle((56, 64, 72, base), fill=pal["near"])
    d.ellipse((56, 58, 72, 74), fill=pal["near"])
    d.rectangle((40, 48, 44, 52), fill=pal["glow"])
    d.rectangle((84, 42, 88, 46), fill=pal["glow"])
    d.line((90, 28, 90, 18), fill=pal["text"])
    d.polygon([(90, 18), (102, 22), (90, 26)], fill=pal["accent"])
    _ground(d, pal, W, H, base)


def _scene_road(img, d, rng, pal, W, H, low, cover):
    _sun_moon(d, rng, pal, W, moon=True)
    _mountains(d, rng, pal, W, snow=False)
    horizon = 54
    d.rectangle((0, horizon, W, H), fill=pal["ground"])
    d.polygon([(42, horizon), (86, horizon), (122, H), (6, H)], fill=(26, 28, 40))
    for i in range(6):
        t = i / 6.0
        y = int(horizon + (H - horizon) * (t ** 1.4))
        half = int(3 + 10 * t)
        d.rectangle((64 - half // 2, y, 64 + half // 2, y + max(2, int(2 + 4 * t))),
                    fill=pal["glow"])
    # pixel car from behind
    d.rectangle((42, 70, 86, 90), fill=pal["accent2"])
    d.polygon([(48, 62), (80, 62), (86, 70), (42, 70)], fill=pal["mid"])
    d.rectangle((50, 64, 78, 69), fill=pal["sky"][2])
    d.rectangle((40, 86, 50, 94), fill=pal["near"])
    d.rectangle((78, 86, 88, 94), fill=pal["near"])
    d.rectangle((43, 76, 48, 80), fill=pal["accent"])
    d.rectangle((80, 76, 85, 80), fill=pal["accent"])
    for i in range(9):
        y = rng.randint(12, 86)
        x = rng.randint(0, 30)
        d.line((x, y, x + rng.randint(8, 22), y), fill=pal["accent"])


def _scene_robot(img, d, rng, pal, W, H, low, cover):
    # circuit background
    for _ in range(10):
        x = rng.randint(4, W - 4)
        d.line((x, 0, x, rng.randint(20, 50)), fill=pal["far"])
        y = rng.randint(10, 50)
        d.line((x, y, x + rng.randint(-18, 18), y), fill=pal["far"])
        d.point((x, y), fill=pal["accent2"])
    # shoulders
    d.rectangle((28, 86, 100, 104), fill=pal["mid"])
    d.rectangle((54, 76, 74, 88), fill=pal["far"])
    # head
    d.rectangle((34, 30, 94, 78), fill=pal["far"])
    d.rectangle((38, 34, 90, 74), fill=pal["mid"])
    # antenna
    d.line((64, 30, 64, 18), fill=pal["accent2"])
    _disc(d, 64, 16, 3, pal["accent"])
    # eyes
    d.rectangle((46, 44, 58, 56), fill=pal["glow"])
    d.rectangle((70, 44, 82, 56), fill=pal["glow"])
    d.rectangle((51, 48, 55, 54), fill=pal["near"])
    d.rectangle((75, 48, 79, 54), fill=pal["near"])
    # mouth grid
    for x in range(50, 80, 6):
        d.rectangle((x, 62, x + 3, 68), fill=pal["accent2"])
    # ears
    d.rectangle((28, 46, 34, 60), fill=pal["far"])
    d.rectangle((94, 46, 100, 60), fill=pal["far"])
    if any(w in low for w in ("voice", "sound", "song", "music")):
        for r in (6, 11, 16):
            d.arc((16 - r, 42 - r, 16 + r, 42 + r), -50, 50, fill=pal["accent"])
            d.arc((112 - r, 42 - r, 112 + r, 42 + r), 130, 230, fill=pal["accent"])
    _ground(d, pal, W, H, 88)


def _scene_heart(img, d, rng, pal, W, H, low, cover):
    for r in (46, 34):
        d.ellipse((64 - r, 54 - r // 2, 64 + r, 54 + r // 2 + 18), outline=pal["mid"], width=1)
    rows = [
        "011000110",
        "111101111",
        "111111111",
        "111111111",
        "011111110",
        "001111100",
        "000111000",
        "000010000",
    ]
    cell = 8
    ox, oy = 64 - 4 * cell, 28
    for ry, row in enumerate(rows):
        for rx, ch in enumerate(row):
            if ch != "1":
                continue
            color = pal["accent"]
            if rx in (1, 2) and ry in (0, 1, 2):
                color = pal["text"]
            elif ry >= 4 and rx >= 4:
                color = pal["accent2"]
            d.rectangle((ox + rx * cell, oy + ry * cell,
                         ox + rx * cell + cell - 2, oy + ry * cell + cell - 2), fill=color)
    for _ in range(16):
        x, y = rng.randint(6, W - 6), rng.randint(10, 78)
        d.point((x, y), fill=rng.choice([pal["glow"], pal["accent2"], pal["text"]]))
    _ground(d, pal, W, H, 86)


def _scene_music(img, d, rng, pal, W, H, low, cover):
    _stars(d, rng, pal, W, 26, 50)
    if any(w in low for w in ("rave", "dance", "party", "disco")):
        for x1, x2 in ((10, 50), (118, 78), (38, 64), (90, 64)):
            d.polygon([(x1, 0), (x2 - 6, 70), (x2 + 6, 70)], fill=pal["far"])
    # waveform line
    pts = []
    for x in range(6, W - 5, 3):
        amp = int(10 + 14 * abs(math.sin(x * 0.22 + rng.random() * 0.5)))
        pts.append((x, 46 + rng.randint(-amp, amp) // 2))
    d.line(pts, fill=pal["accent2"], width=2)
    # equalizer bars
    base = 86
    for i, x in enumerate(range(8, W - 12, 7)):
        h = rng.randint(10, 34)
        color = pal["accent"] if i % 2 == 0 else pal["accent2"]
        d.rectangle((x, base - h, x + 4, base), fill=color)
        d.rectangle((x, base - h, x + 4, base - h + 2), fill=pal["glow"])
    # pixel notes
    for _ in range(5):
        nx, ny = rng.randint(10, W - 16), rng.randint(12, 34)
        d.rectangle((nx, ny, nx + 5, ny + 4), fill=pal["text"])
        d.line((nx + 5, ny, nx + 5, ny - 8), fill=pal["text"])
        d.line((nx + 5, ny - 8, nx + 10, ny - 6), fill=pal["text"])
    _ground(d, pal, W, H, base)


def _scene_arcade(img, d, rng, pal, W, H, low, cover):
    _stars(d, rng, pal, W, 20, 60)
    # pixel grid floor
    for y in range(62, 88, 6):
        d.line((0, y, W, y), fill=pal["mid"])
    # gamepad body
    d.rectangle((26, 38, 102, 66), fill=pal["mid"])
    d.rectangle((30, 34, 98, 62), fill=pal["far"])
    d.rectangle((20, 46, 34, 70), fill=pal["far"])
    d.rectangle((94, 46, 108, 70), fill=pal["far"])
    # d-pad
    for box in ((38, 48, 46, 52), (42, 44, 44, 56)):
        d.rectangle(box, fill=pal["accent2"])
    # buttons
    _disc(d, 82, 46, 4, pal["accent"])
    _disc(d, 92, 54, 4, pal["glow"])
    _disc(d, 74, 56, 3, pal["accent2"])
    for _ in range(18):
        x, y = rng.randint(6, W - 8), rng.randint(8, 80)
        s = rng.choice([2, 3, 4])
        d.rectangle((x, y, x + s, y + s),
                    fill=rng.choice([pal["accent"], pal["accent2"], pal["glow"]]))
    _ground(d, pal, W, H, 86)


def _scene_cat(img, d, rng, pal, W, H, low, cover):
    _sun_moon(d, rng, pal, W, moon=True)
    body = pal["accent"]
    # ears and head
    d.polygon([(36, 46), (44, 22), (58, 42)], fill=body)
    d.polygon([(92, 46), (84, 22), (70, 42)], fill=body)
    d.ellipse((34, 36, 94, 82), fill=body)
    d.ellipse((44, 44, 84, 78), fill=pal["mid"])
    # eyes
    _disc(d, 52, 54, 5, pal["glow"])
    _disc(d, 76, 54, 5, pal["glow"])
    d.rectangle((51, 51, 53, 57), fill=pal["near"])
    d.rectangle((75, 51, 77, 57), fill=pal["near"])
    # nose and whiskers
    d.polygon([(61, 64), (67, 64), (64, 68)], fill=pal["text"])
    for wy in (62, 68):
        d.line((30, wy, 46, wy - 2), fill=pal["text"])
        d.line((82, wy - 2, 98, wy), fill=pal["text"])
    _ground(d, pal, W, H, 86)


def _scene_dog(img, d, rng, pal, W, H, low, cover):
    _sun_moon(d, rng, pal, W, moon=False)
    body = pal["accent"]
    d.ellipse((38, 26, 90, 82), fill=body)
    d.ellipse((20, 34, 44, 72), fill=pal["mid"])
    d.ellipse((84, 34, 108, 72), fill=pal["mid"])
    d.ellipse((46, 46, 82, 74), fill=pal["mid"])
    _disc(d, 54, 48, 4, pal["glow"])
    _disc(d, 74, 48, 4, pal["glow"])
    d.rectangle((51, 46, 53, 50), fill=pal["near"])
    d.rectangle((71, 46, 73, 50), fill=pal["near"])
    d.ellipse((59, 56, 71, 64), fill=pal["near"])
    d.rectangle((62, 64, 68, 74), fill=pal["accent2"])
    _ground(d, pal, W, H, 86)


def _scene_flower(img, d, rng, pal, W, H, low, cover):
    _sky(d, pal, W, H)
    _sun_moon(d, rng, pal, W, moon=False)
    _ground(d, pal, W, H, 84)
    cx, cy = 64, 48
    d.line((64, 54, 64, 88), fill=(50, 160, 80), width=2)
    d.polygon([(64, 70), (44, 60), (60, 78)], fill=(60, 190, 96))
    d.polygon([(64, 76), (86, 66), (68, 84)], fill=(44, 160, 84))
    for i in range(8):
        ang = i * math.pi / 4
        px = int(cx + math.cos(ang) * 14)
        py = int(cy + math.sin(ang) * 14)
        _disc(d, px, py, 7, pal["accent"])
        _disc(d, px, py, 4, pal["accent2"])
    _disc(d, cx, cy, 7, pal["glow"])


def _scene_abstract(img, d, rng, pal, W, H, low, cover):
    _stars(d, rng, pal, W, 34, 70)
    _sun_moon(d, rng, pal, W, moon=rng.random() < 0.5)
    _mountains(d, rng, pal, W, snow=False)
    _ground(d, pal, W, H, 86)
    # seed-driven geometric shapes so different prompts/seeds look different
    for _ in range(rng.randint(3, 6)):
        x, y = rng.randint(8, W - 20), rng.randint(14, 70)
        size = rng.randint(5, 14)
        color = rng.choice([pal["accent"], pal["accent2"], pal["glow"]])
        if rng.random() < 0.5:
            d.rectangle((x, y, x + size, y + size), outline=color, width=1)
        else:
            d.polygon([(x, y + size), (x + size // 2, y), (x + size, y + size)], fill=color)


def _pick_scene(low: str):
    checks = [
        (("sauna", "banya", "steam"), _scene_sauna,
         "a night sauna with a glowing cabin, embers and rising steam"),
        (("western", "saloon", "dusty", "desert", "dune", "sand", "cactus"),
         _scene_desert, "a warm desert with a big low sun"),
        (("cat", "kitten", "meow"), _scene_cat, "a pixel cat face under the stars"),
        (("dog", "puppy", "hound"), _scene_dog, "a happy pixel dog in the sun"),
        (("flower", "bloom", "rose", "daisy", "garden"), _scene_flower,
         "a bright pixel flower in the sun"),
        (("heart", "love", "valentine", "romance"), _scene_heart,
         "a big glowing pixel heart"),
        (("castle", "tower", "temple", "gate", "quest", "adventure", "ruins", "knight"),
         _scene_castle, "a pixel castle with towers and a glowing gate"),
        (("race", "car", "turbo", "redline", "speed", "lane", "road", "drive", "hyper"),
         _scene_road, "a fast road with a pixel car and speed lines"),
        (("robot", "android", "machine", "circuit", "core", "voice"),
         _scene_robot, "a friendly pixel robot with glowing eyes"),
        (("music", "song", "sound", "waveform", "synth", "radio", "rave", "dance",
          "party", "disco", "beat"), _scene_music,
         "glowing equalizer bars, notes and a sound wave"),
        (("arcade", "game", "gamer", "console", "gaming", "chip"), _scene_arcade,
         "a retro pixel gamepad and arcade blocks"),
        (("city", "skyline", "neon", "cyber", "street", "urban", "synthwave", "downtown"),
         _scene_city, "a neon city skyline with lit windows"),
        (("forest", "tree", "woods", "jungle", "grove"), _scene_forest,
         "a dark forest of pixel pine trees"),
        (("mountain", "peak", "snow", "summit", "alps"), _scene_mountains,
         "mountain peaks under a bright moon"),
        (("sea", "ocean", "lake", "beach", "island", "wave", "water", "river", "harbor"),
         _scene_sea, "a wide sea with glowing waves"),
        (("space", "galaxy", "planet", "rocket", "astronaut", "comet", "moon", "star"),
         _scene_space, "outer space with stars, a ringed planet and a comet"),
    ]
    for words, fn, label in checks:
        if any(re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low) for w in words):
            return fn, label
    return _scene_abstract, "a layered pixel landscape with stars and geometric shapes"


def _overlays(d, rng, pal, W, H, low):
    if any(w in low for w in ("rain", "storm", "thunder")):
        for _ in range(70):
            x, y = rng.randint(2, W + 4), rng.randint(2, 80)
            d.line((x, y, x - 3, y + 8), fill=pal["accent2"])
    if any(w in low for w in ("snow", "winter", "ice", "frost", "cold")):
        for _ in range(55):
            d.point((rng.randint(2, W - 2), rng.randint(2, 84)), fill=pal["text"])
            if rng.random() < 0.25:
                d.point((rng.randint(2, W - 2), rng.randint(2, 84)), fill=pal["glow"])
    if any(w in low for w in ("party", "rave", "dance", "celebrate", "festival", "confetti")):
        for _ in range(45):
            x, y = rng.randint(2, W - 4), rng.randint(4, 82)
            d.rectangle((x, y, x + 2, y + 2),
                        fill=rng.choice([pal["accent"], pal["accent2"], pal["glow"]]))
    if any(w in low for w in ("speed", "fast", "race", "turbo", "hyper")):
        for _ in range(14):
            y = rng.randint(6, 84)
            x = rng.randint(2, W - 20)
            d.line((x, y, x + rng.randint(8, 18), y), fill=pal["text"])


def _render_art(prompt: str, title: str, seed: int, cover: bool = False,
                size: int = ART_SIZE) -> tuple[Image.Image, str]:
    """Draw one sauna-radio pixel-art PNG from the prompt. Deterministic for a seed."""
    result = art_sauna.render_art(prompt, title, seed, cover=cover, size=size)
    return result["image"], result["description"]


# ---------------------------------------------------------------------------
# Gallery, site mirror and logging
# ---------------------------------------------------------------------------

def _now_iso(now: dt.datetime | None = None) -> str:
    return (now or dt.datetime.now()).isoformat(timespec="seconds")


def _read_index(gallery_dir: Path | None = None) -> list[dict]:
    folder = Path(gallery_dir or GALLERY_DIR)
    try:
        data = json.loads((folder / INDEX_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = data.get("arts") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        return []
    out = []
    for row in rows:
        if isinstance(row, dict) and row.get("file"):
            out.append(dict(row))
    return out


def _write_index(entries: list[dict], gallery_dir: Path | None = None) -> Path:
    folder = Path(gallery_dir or GALLERY_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    payload = {"format": "slave-art-gallery-1", "updated": _now_iso(), "arts": entries}
    path = folder / INDEX_NAME
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)
    return path


def gallery_entries() -> list[dict]:
    """Real gallery rows, oldest first, from the gallery index file."""
    return _read_index()


def _append_log(text: str, now: dt.datetime | None = None) -> None:
    moment = now or dt.datetime.now()
    stamp = moment.strftime("%Y-%m-%d %H:%M:%S")
    line = f"{stamp} | speaker: Slave | {text}\n"
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as handle:
            handle.write(line)
    except OSError:
        pass


def _gallery_css() -> str:
    return """
/* SLAVE-ART-GALLERY-CSS */
.art-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 12px; margin: 10px 4px 22px; }
.art-card { margin: 0; background: #121827; border: 1px solid #2d3650; border-radius: 14px; overflow: hidden; box-shadow: 0 2px 10px rgba(4, 8, 20, 0.35); transition: transform 0.25s ease, border-color 0.25s ease, box-shadow 0.25s ease; }
.art-card:hover { border-color: #4b5f8f; box-shadow: 0 8px 22px rgba(56, 189, 248, 0.16); transform: translateY(-2px) rotate(-0.35deg); }
.art-media { position: relative; aspect-ratio: 1 / 1; overflow: hidden; background: #0b1020; }
.art-card img, .art-media img.art-still { display: block; width: 100%; height: auto; aspect-ratio: 1 / 1; image-rendering: pixelated; }
.art-media video.art-loop { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; image-rendering: pixelated; opacity: 0; transition: opacity 0.4s ease; pointer-events: none; background: #0b1020; }
.art-media.is-live video.art-loop { opacity: 1; }
.art-media.no-anim video.art-loop { display: none; }
.art-card figcaption { padding: 8px 10px 10px; font-size: 0.78rem; color: #c7d2e8; line-height: 1.35; }
.art-card b { display: block; color: #ffffff; font-size: 0.86rem; letter-spacing: 0.04em; margin-bottom: 2px; }
.art-card span { color: #9aa6bd; }
.art-card em.art-loop-tag { display: inline-block; margin-top: 4px; padding: 1px 6px; border-radius: 999px; font-style: normal; font-size: 0.66rem; letter-spacing: 0.08em; text-transform: uppercase; color: #9fe3ff; background: rgba(56, 189, 248, 0.12); border: 1px solid rgba(56, 189, 248, 0.25); }
@media (prefers-reduced-motion: reduce) { .art-card { transition: none; } .art-card:hover { transform: none; } }
.art-card { cursor: zoom-in; }
.art-card:focus-visible { outline: 2px solid #38bdf8; outline-offset: 2px; }
.art-originals { margin: 26px 0 6px; padding-top: 4px; border-top: 1px solid #2d3650; }
.art-orig-note { margin: 4px 4px 10px; color: #9aa6bd; font-size: 0.82rem; line-height: 1.4; }
.art-orig-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 12px; margin: 10px 4px 22px; }
.art-orig-card { margin: 0; background: #121827; border: 1px solid #2d3650; border-radius: 14px; overflow: hidden; box-shadow: 0 2px 10px rgba(4, 8, 20, 0.35); cursor: zoom-in; transition: transform 0.25s ease, border-color 0.25s ease, box-shadow 0.25s ease; }
.art-orig-card:hover { border-color: #4b5f8f; box-shadow: 0 8px 22px rgba(56, 189, 248, 0.16); transform: translateY(-2px) rotate(-0.35deg); }
.art-orig-card:focus-visible { outline: 2px solid #38bdf8; outline-offset: 2px; }
.art-orig-card .art-media img { display: block; width: 100%; height: auto; aspect-ratio: 1 / 1; image-rendering: pixelated; }
.art-orig-card .art-media video.art-loop { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; image-rendering: pixelated; opacity: 0; transition: opacity 0.35s ease; pointer-events: none; background: #0b1020; }
.art-orig-card .art-media.is-live video.art-loop { opacity: 1; }
.art-orig-card .art-media.no-anim video.art-loop { display: none; }
.art-orig-card figcaption { padding: 8px 10px 10px; font-size: 0.78rem; color: #c7d2e8; line-height: 1.35; }
.art-orig-card b { display: block; color: #ffffff; font-size: 0.86rem; letter-spacing: 0.04em; margin-bottom: 2px; }
.art-orig-card span { color: #9aa6bd; }
@media (prefers-reduced-motion: reduce) { .art-orig-card { transition: none; } .art-orig-card:hover { transform: none; } }
html.art-lightbox-open, body.art-lightbox-open { overflow: hidden; }
.art-lightbox { position: fixed; inset: 0; z-index: 9999; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px; padding: max(10px, env(safe-area-inset-top)) max(10px, env(safe-area-inset-right)) max(10px, env(safe-area-inset-bottom)) max(10px, env(safe-area-inset-left)); background: rgba(4, 8, 20, 0.94); overscroll-behavior: contain; }
.art-lightbox[hidden] { display: none; }
.art-lightbox-bar { width: 100%; max-width: min(94vw, 1100px); display: flex; align-items: center; gap: 10px; }
.art-lightbox-title { flex: 1 1 auto; min-width: 0; color: #ffffff; font-size: 1rem; letter-spacing: 0.06em; line-height: 1.25; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.art-lightbox-close { flex: 0 0 auto; width: 44px; height: 44px; border-radius: 50%; border: 1px solid #4b5f8f; background: #1c2740; color: #ffffff; font-size: 1.8rem; line-height: 1; cursor: pointer; display: flex; align-items: center; justify-content: center; padding: 0; touch-action: manipulation; }
.art-lightbox-close:hover, .art-lightbox-close:focus-visible { background: #2d3f66; border-color: #9fe3ff; outline: none; }
.art-lightbox-stage { position: relative; width: min(92vw, 1100px, calc(100vh - 150px)); width: min(92vw, 1100px, calc(100dvh - 150px)); aspect-ratio: 1 / 1; background: #0b1020; border: 1px solid #2d3650; border-radius: 12px; overflow: hidden; box-shadow: 0 12px 40px rgba(0, 0, 0, 0.55); }
.art-lightbox-stage img.art-lightbox-img { display: block; width: 100%; height: 100%; object-fit: contain; image-rendering: pixelated; }
.art-lightbox-stage video.art-lightbox-loop { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; image-rendering: pixelated; background: #0b1020; opacity: 0; transition: opacity 0.25s ease; pointer-events: none; }
.art-lightbox-stage video.art-lightbox-loop.is-live { opacity: 1; }
.art-lightbox-meta { width: 100%; max-width: min(94vw, 1100px); margin: 0; color: #9aa6bd; font-size: 0.8rem; line-height: 1.35; text-align: center; max-height: 4.2em; overflow: auto; }
@media (max-width: 600px) { .art-lightbox { gap: 6px; padding-left: 8px; padding-right: 8px; } .art-lightbox-title { font-size: 0.92rem; } .art-lightbox-stage { width: min(96vw, calc(100vh - 140px)); width: min(96vw, calc(100dvh - 140px)); border-radius: 8px; } .art-lightbox-meta { font-size: 0.74rem; } }
@media (prefers-reduced-motion: reduce) { .art-lightbox-stage video.art-lightbox-loop { transition: none; } }
/* SLAVE-ART-GALLERY-CSS-END */
"""


def _shown_entries(entries: list[dict]) -> list[dict]:
    """New sauna-radio style arts only; old abstract arts stay out of the page."""
    return [row for row in entries if row.get("style") == "sauna"]


def _anim_items() -> dict:
    """Fresh animation items for the current gallery (read-only, never raises)."""
    try:
        import art_animate
        return art_animate.anim_index_for(Path(GALLERY_DIR))
    except Exception:  # noqa: BLE001
        return {}


def _original_anim_items() -> dict:
    """Loop items for the 7 original covers (read-only, never raises)."""
    try:
        import art_original_animate
        return dict(art_original_animate.read_index().get("items") or {})
    except Exception:  # noqa: BLE001
        return {}


def _gallery_js() -> str:
    return """
  <script>
  /* SLAVE-ART-GALLERY-JS */
  (function () {
    var box = document.getElementById('slave-art');
    var origBox = document.getElementById('slave-art-original');
    if (!box && !origBox) return;
    var boxes = [box, origBox].filter(Boolean);
    var lb = null, lbImg, lbVid, lbTitle, lbMeta, lbClose, savedY = 0, lastCard = null;
    function makeLightbox() {
      if (lb) return;
      lb = document.createElement('div');
      lb.className = 'art-lightbox';
      lb.id = 'artLightbox';
      lb.hidden = true;
      lb.setAttribute('role', 'dialog');
      lb.setAttribute('aria-modal', 'true');
      lb.setAttribute('aria-label', 'Big art');
      lb.innerHTML = '<div class="art-lightbox-bar"><b class="art-lightbox-title"></b><button type="button" class="art-lightbox-close" aria-label="Close big art" title="Close">&times;</button></div>' +
        '<div class="art-lightbox-stage"><img class="art-lightbox-img" alt=""><video class="art-lightbox-loop" muted loop playsinline preload="auto" aria-hidden="true" tabindex="-1"></video></div>' +
        '<p class="art-lightbox-meta"></p>';
      document.body.appendChild(lb);
      lbImg = lb.querySelector('.art-lightbox-img');
      lbVid = lb.querySelector('.art-lightbox-loop');
      lbTitle = lb.querySelector('.art-lightbox-title');
      lbMeta = lb.querySelector('.art-lightbox-meta');
      lbClose = lb.querySelector('.art-lightbox-close');
      lbClose.addEventListener('click', closeLightbox);
      lb.addEventListener('click', function (e) {
        if (e.target === lb || e.target === lbImg) closeLightbox();
      });
      lbVid.addEventListener('canplay', function () {
        if (lb.hidden || !lbVid.getAttribute('src')) return;
        lbVid.classList.add('is-live');
        var p = lbVid.play(); if (p && p.catch) p.catch(function () {});
      });
      lbVid.addEventListener('error', function () { lbVid.classList.remove('is-live'); });
      document.addEventListener('keydown', function (e) {
        if (lb.hidden) return;
        if (e.key === 'Escape' || e.key === 'Esc') { e.preventDefault(); closeLightbox(); }
      });
    }
    function openLightbox(card) {
      makeLightbox();
      lastCard = card;
      savedY = window.pageYOffset || document.documentElement.scrollTop || 0;
      var img = card.querySelector('.art-still') || card.querySelector('img');
      var vid = card.querySelector('video.art-loop');
      var titleEl = card.querySelector('figcaption b');
      var metaEl = card.querySelector('figcaption span');
      var title = titleEl ? titleEl.textContent : 'SLAVE ART';
      lbTitle.textContent = title;
      lbMeta.textContent = metaEl ? metaEl.textContent : '';
      lbVid.classList.remove('is-live');
      try { lbVid.pause(); } catch (e) {}
      lbVid.removeAttribute('src');
      while (lbVid.firstChild) lbVid.removeChild(lbVid.firstChild);
      try { lbVid.load(); } catch (e) {}
      if (img && img.getAttribute('src')) {
        lbImg.src = img.getAttribute('src');
        lbImg.alt = img.alt || (title + ' pixel art');
        lbImg.hidden = false;
      } else {
        lbImg.removeAttribute('src');
        lbImg.alt = title;
        lbImg.hidden = true;
      }
      lb.hidden = false;
      document.documentElement.classList.add('art-lightbox-open');
      document.body.classList.add('art-lightbox-open');
      window.scrollTo(0, savedY);
      if (vid) {
        var src = vid.getAttribute('data-src-900') || vid.getAttribute('data-src-512');
        if (src) {
          lbVid.poster = vid.getAttribute('poster') || (img ? img.getAttribute('src') : '') || '';
          lbVid.src = src;
          try { lbVid.load(); } catch (e) {}
          var p = lbVid.play(); if (p && p.catch) p.catch(function () {});
        }
      }
      try { lbClose.focus({ preventScroll: true }); } catch (e) { try { lbClose.focus(); } catch (e2) {} }
    }
    function closeLightbox() {
      if (!lb || lb.hidden) return;
      lb.hidden = true;
      try { lbVid.pause(); } catch (e) {}
      lbVid.classList.remove('is-live');
      lbVid.removeAttribute('src');
      while (lbVid.firstChild) lbVid.removeChild(lbVid.firstChild);
      try { lbVid.load(); } catch (e) {}
      document.documentElement.classList.remove('art-lightbox-open');
      document.body.classList.remove('art-lightbox-open');
      window.scrollTo(0, savedY);
      if (lastCard && lastCard.focus) { try { lastCard.focus({ preventScroll: true }); } catch (e) {} }
    }
    function cardOf(el) { return el && el.closest ? el.closest('figure.art-card, figure.art-orig-card') : null; }
    boxes.forEach(function (b) {
      b.addEventListener('click', function (e) {
        var card = cardOf(e.target);
        if (!card) return;
        e.preventDefault();
        openLightbox(card);
      });
      b.addEventListener('keydown', function (e) {
        if (e.key !== 'Enter' && e.key !== ' ' && e.key !== 'Spacebar') return;
        var card = cardOf(e.target);
        if (!card) return;
        e.preventDefault();
        openLightbox(card);
      });
      Array.prototype.slice.call(b.querySelectorAll('figure.art-card, figure.art-orig-card')).forEach(function (card) {
        var bb = card.querySelector('figcaption b');
        card.setAttribute('role', 'button');
        card.setAttribute('tabindex', '0');
        card.setAttribute('aria-label', 'Open big art: ' + ((bb && bb.textContent) || 'SLAVE ART'));
      });
    });
    var vids = box ? Array.prototype.slice.call(box.querySelectorAll('video.art-loop')) : [];
    if (!vids.length) return;
    function still(wrap) {
      if (!wrap) return;
      wrap.classList.add('no-anim');
      wrap.classList.remove('is-live');
      var v = wrap.querySelector('video.art-loop');
      if (v) { try { v.pause(); v.removeAttribute('src'); while (v.firstChild) v.removeChild(v.firstChild); v.load(); } catch (e) {} }
    }
    function wantsStill() {
      try {
        if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return true;
        var c = navigator.connection || navigator.mozConnection || navigator.webkitConnection || {};
        if (c.saveData) return true;
        if (/(^|-)2g$/.test(String(c.effectiveType || ''))) return true;
      } catch (e) {}
      return false;
    }
    if (!vids.length) { vids = []; } else if (wantsStill()) { vids.forEach(function (v) { still(v.closest('.art-media')); }); vids = []; }
    vids.forEach(function (v) {
      var wrap = v.closest('.art-media');
      function load() {
        if (v.getAttribute('data-loaded') === '1') return;
        v.setAttribute('data-loaded', '1');
        var small = (window.innerWidth || 1024) < 720;
        v.src = (small ? v.getAttribute('data-src-512') : v.getAttribute('data-src-900')) || v.getAttribute('data-src-900');
        v.addEventListener('loadeddata', function () {
          if (wrap) wrap.classList.add('is-live');
          var p = v.play(); if (p && p.catch) p.catch(function () {});
        });
        v.addEventListener('error', function () { still(wrap); });
        try { v.load(); } catch (e) {}
      }
      function wake() {
        if (v.getAttribute('data-loaded') === '1') { var p = v.play(); if (p && p.catch) p.catch(function () {}); } else { load(); }
      }
      function rest() { if (v.getAttribute('data-loaded') === '1') { try { v.pause(); } catch (e) {} } }
      if ('IntersectionObserver' in window) {
        var io = new IntersectionObserver(function (entries) {
          entries.forEach(function (en) { if (en.isIntersecting) wake(); else rest(); });
        }, { rootMargin: '160px 0px' });
        io.observe(v);
      } else { load(); }
      document.addEventListener('visibilitychange', function () { if (document.hidden) rest(); else wake(); });
    });
    // ORIGINAL ART covers: play the gentle loop on hover, focus or touch tap.
    if (origBox) {
      Array.prototype.slice.call(origBox.querySelectorAll('figure.art-orig-card')).forEach(function (card) {
        var v = card.querySelector('video.art-loop');
        if (!v) return;
        var wrap = v.closest('.art-media');
        function start() {
          if (wantsStill()) return;
          if (v.getAttribute('data-loaded') !== '1') {
            v.setAttribute('data-loaded', '1');
            var narrow = (window.innerWidth || 1024) < 720;
            v.src = (narrow ? v.getAttribute('data-src-512') : v.getAttribute('data-src-900')) || v.getAttribute('data-src-900');
            v.addEventListener('loadeddata', function () {
              if (wrap) wrap.classList.add('is-live');
              var p = v.play(); if (p && p.catch) p.catch(function () {});
            });
            v.addEventListener('error', function () { if (wrap) wrap.classList.add('no-anim'); });
            try { v.load(); } catch (e) {}
          } else {
            if (wrap) wrap.classList.add('is-live');
            var p = v.play(); if (p && p.catch) p.catch(function () {});
          }
        }
        function stop() {
          try { v.pause(); } catch (e) {}
          if (wrap) wrap.classList.remove('is-live');
        }
        card.addEventListener('mouseenter', start);
        card.addEventListener('mouseleave', stop);
        card.addEventListener('focusin', start);
        card.addEventListener('focusout', stop);
        card.addEventListener('pointerdown', function (e) { if (e.pointerType && e.pointerType !== 'mouse') start(); });
        card.addEventListener('pointercancel', stop);
      });
    }
  })();
  </script>"""


def _gallery_block(entries: list[dict]) -> str:
    shown = _shown_entries(entries)
    rows = sorted(shown, key=lambda r: (str(r.get("created") or r.get("date") or ""),
                                        str(r.get("file") or "")), reverse=True)
    anims = _anim_items()
    cards = []
    for row in rows:
        title = html_mod.escape(str(row.get("title") or "SLAVE ART"))
        desc = html_mod.escape(str(row.get("description") or row.get("prompt") or ""))
        date = html_mod.escape(str(row.get("date") or ""))
        kind = html_mod.escape("cover" if row.get("kind") == "cover" else "art")
        file_name = html_mod.escape(str(row.get("file") or ""))
        width = int(row.get("width") or ART_SIZE)
        height = int(row.get("height") or ART_SIZE)
        raw_file = str(row.get("file") or "")
        slug = Path(raw_file).stem
        item = anims.get(slug)
        files = (item or {}).get("files") or {}
        mp4_900 = (files.get("mp4_900") or {}).get("name")
        mp4_512 = (files.get("mp4_512") or {}).get("name")
        if item and mp4_900:
            src_900 = html_mod.escape(f"art/anim/{mp4_900}")
            src_512 = html_mod.escape(f"art/anim/{mp4_512 or mp4_900}")
            loop_s = float(item.get("loop_s") or 6.0)
            created = html_mod.escape(str(row.get("created") or row.get("date") or ""))
            cards.append(
                f'    <figure class="art-card art-card-anim" data-created="{created}">\n'
                '      <div class="art-media">\n'
                f'        <img class="art-still" src="art/{file_name}" alt="{title} pixel art" loading="lazy" width="{width}" height="{height}">\n'
                f'        <video class="art-loop" muted loop playsinline preload="none" poster="art/{file_name}" width="{width}" height="{height}" aria-hidden="true" tabindex="-1" data-src-900="{src_900}" data-src-512="{src_512}"></video>\n'
                '      </div>\n'
                f'      <figcaption><b>{title}</b><span>{kind} · {date} · {desc}</span>'
                f'<em class="art-loop-tag">animated loop {loop_s:g}s</em></figcaption>\n'
                '    </figure>')
        else:
            created = html_mod.escape(str(row.get("created") or row.get("date") or ""))
            cards.append(
                f'    <figure class="art-card" data-created="{created}">\n'
                f'      <img src="art/{file_name}" alt="{title} pixel art" loading="lazy" width="{width}" height="{height}">\n'
                f'      <figcaption><b>{title}</b><span>{kind} · {date} · {desc}</span></figcaption>\n'
                '    </figure>')
    body = "\n".join(cards) if cards else '    <p class="art-empty">No art yet.</p>'
    orig_cards = []
    orig_anims = _original_anim_items()
    for item in ORIGINAL_ART:
        o_title = html_mod.escape(item["title"])
        o_tag = html_mod.escape(item["tag"])
        o_file = html_mod.escape(item["file"])
        o_size = int(item.get("size") or ART_SIZE)
        o_item = orig_anims.get(Path(str(item["file"])).stem) or {}
        o_files = o_item.get("files") or {}
        o_900 = (o_files.get("mp4_900") or {}).get("name")
        o_512 = (o_files.get("mp4_512") or {}).get("name")
        if o_item and o_900:
            o_src900 = html_mod.escape(f"art/original/anim/{o_900}")
            o_src512 = html_mod.escape(f"art/original/anim/{o_512 or o_900}")
            o_video = (f'          <video class="art-loop art-orig-loop" muted loop playsinline preload="none" '
                       f'poster="art/original/{o_file}" width="{o_size}" height="{o_size}" aria-hidden="true" '
                       f'tabindex="-1" data-src-900="{o_src900}" data-src-512="{o_src512}"></video>\n')
        else:
            o_video = ""
        orig_cards.append(
            f'      <figure class="art-orig-card">\n'
            '        <div class="art-media">\n'
            f'          <img class="art-still" src="art/original/{o_file}" alt="{o_title} original pixel art" loading="lazy" width="{o_size}" height="{o_size}">\n'
            + o_video +
            '        </div>\n'
            f'        <figcaption><b>{o_title}</b><span>{o_tag}</span></figcaption>\n'
            '      </figure>')
    originals = (
        '\n  <div class="art-originals" id="slave-art-original">\n'
        '    <h2 class="section-title">ORIGINAL ART</h2>\n'
        '    <p class="art-orig-note">The first artworks we made: the original Night Sauna Radio covers '
        '(FIRST ROUND). They stay in their own place, apart from the live Night Sauna gallery above. '
        'Move the pointer over a cover or tap it to see it move.</p>\n'
        '    <div class="art-orig-grid">\n' + "\n".join(orig_cards) + '\n    </div>\n'
        '  </div>') if orig_cards else ''
    return (
        '  <!-- SLAVE-ART-GALLERY-START -->\n'
        '  <h2 class="section-title">Slave art — Night Sauna Radio</h2>\n'
        '  <div class="art-grid" id="slave-art">\n'
        f'{body}\n'
        '  </div>\n' + originals + '\n' + (_gallery_js() if (cards or orig_cards) else '') + '\n'
        '  <!-- SLAVE-ART-GALLERY-END -->')


def _update_page(page: Path, entries: list[dict]) -> bool:
    """Add the small art gallery next to the songs without touching song markup."""
    try:
        html_text = page.read_text(encoding="utf-8")
    except OSError:
        return False
    changed = False
    css_marker = "/* SLAVE-ART-GALLERY-CSS */"
    css_end = "/* SLAVE-ART-GALLERY-CSS-END */"
    css_block = _gallery_css().strip("\n")
    if css_marker in html_text and css_end in html_text:
        new_css = re.sub(r"\n?/\* SLAVE-ART-GALLERY-CSS \*/.*?/\* SLAVE-ART-GALLERY-CSS-END \*/\n?",
                         lambda _m: "\n" + css_block + "\n", html_text, count=1, flags=re.S)
        if new_css != html_text:
            html_text = new_css
            changed = True
    elif css_marker in html_text:
        # Upgrade the older CSS block that ended at the style close.
        start = html_text.find(css_marker)
        end = html_text.find("</style>", start)
        if end != -1:
            if html_text[:start].endswith("\n\n"):
                start -= 1
            html_text = html_text[:start] + "\n" + css_block + "\n" + html_text[end:]
            changed = True
    elif "</style>" in html_text:
        html_text = html_text.replace("</style>", "\n" + css_block + "\n</style>", 1)
        changed = True
    block = _gallery_block(entries)
    pattern = re.compile(r"[ \t]*<!-- SLAVE-ART-GALLERY-START -->.*?<!-- SLAVE-ART-GALLERY-END -->",
                         re.S)
    if pattern.search(html_text):
        new_text = pattern.sub(lambda _m: block, html_text, count=1)
    elif "<!-- ART-SLOT -->" in html_text:
        new_text = html_text.replace("<!-- ART-SLOT -->", block, 1)
    else:
        anchors = ("Slave songs", "<footer", "</main>")
        insert_at = -1
        for anchor in anchors:
            if anchor == "Slave songs":
                match = re.search(r'[ \t]*<h2 class="section-title">[^<]*Slave songs', html_text)
                if match:
                    insert_at = match.start()
                    break
            else:
                idx = html_text.find(anchor)
                if idx != -1:
                    insert_at = idx
                    break
        if insert_at == -1:
            return False
        new_text = html_text[:insert_at] + block + "\n\n" + html_text[insert_at:]
    if "<!-- CTRLV-ORDER:1 -->" in new_text:
        try:
            code_dir = str(BASE / "hardcoded-music" / "code")
            if code_dir not in sys.path:
                sys.path.insert(0, code_dir)
            import ctrlv_page
            new_text = ctrlv_page.order_page(new_text)
        except Exception:  # noqa: BLE001
            pass
    if new_text != html_text or changed:
        tmp = page.with_name(page.name + ".tmp")
        tmp.write_text(new_text, encoding="utf-8")
        os.replace(tmp, page)
        return True
    return False


def sync_gallery(site_dir: Path | None = None, site_page: Path | None = None,
                 local_page: Path | None = None) -> bool:
    """Mirror the protected gallery into the site art/ folder and update pages."""
    entries = gallery_entries()
    if not entries:
        return False
    gallery = Path(GALLERY_DIR)
    site = Path(site_dir or SITE_DIR)
    art_dir = Path(site_dir) / "art" if site_dir is not None else Path(SITE_ART_DIR)
    shown = _shown_entries(entries)
    old_names = {str(row.get("file") or "") for row in entries
                 if row.get("style") != "sauna"}
    try:
        art_dir.mkdir(parents=True, exist_ok=True)
        for row in shown:
            name = str(row.get("file") or "")
            src = gallery / name
            dst = art_dir / name
            if name and src.is_file() and (not dst.is_file() or src.stat().st_mtime != dst.stat().st_mtime
                                           or src.stat().st_size != dst.stat().st_size):
                dst.write_bytes(src.read_bytes())
        # Old abstract arts stay in the protected gallery, never on the site.
        for name in old_names:
            if name.endswith(".png"):
                stale = art_dir / name
                if stale.is_file():
                    try:
                        stale.unlink()
                    except OSError:
                        pass
        # Original cover loops live in art/original/anim/ next to the 7 stills.
        try:
            import art_original_animate
            art_original_animate.mirror_for_site(art_dir)
        except Exception:  # noqa: BLE001
            pass
        # Original artworks live in their own site folder (art/original/), apart
        # from the live gallery stills and loops. Copies only; nothing removed.
        if ORIGINALS_DIR.is_dir() and ORIGINAL_ART:
            orig_dst = art_dir / "original"
            orig_dst.mkdir(parents=True, exist_ok=True)
            for item in ORIGINAL_ART:
                src = ORIGINALS_DIR / str(item.get("file") or "")
                dst = orig_dst / src.name
                if src.is_file() and (not dst.is_file()
                                      or dst.stat().st_size != src.stat().st_size
                                      or dst.read_bytes() != src.read_bytes()):
                    dst.write_bytes(src.read_bytes())
        index_src = gallery / INDEX_NAME
        if index_src.is_file():
            (art_dir / INDEX_NAME).write_bytes(index_src.read_bytes())
        # Mirror fresh animation loops into art/anim/ for the animated cards.
        try:
            import art_animate
            art_animate.mirror_for_site(entries, gallery, art_dir)
        except Exception:  # noqa: BLE001
            pass
    except OSError:
        pass
    updated = False
    page1 = Path(site_page) if site_page is not None else (SITE_PAGE if site_dir is None
                                                           else Path(site_dir) / "index.html")
    page2 = Path(local_page) if local_page is not None else (LOCAL_PAGE if site_dir is None else None)
    for page in (page1, page2):
        if page is not None and Path(page).is_file():
            updated = _update_page(Path(page), entries) or updated
    return updated


def _write_publish_state(data: dict, now: dt.datetime | None = None) -> None:
    try:
        row = dict(data)
        row["at"] = _now_iso(now)
        PUBLISH_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = PUBLISH_STATE_FILE.with_name(PUBLISH_STATE_FILE.name + ".tmp")
        tmp.write_text(json.dumps(row, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, PUBLISH_STATE_FILE)
    except OSError:
        pass


def auto_publish_art(reason: str = "Art gallery", *, now: dt.datetime | None = None,
                     clone: Path | None = None, dry_run: bool = False,
                     force: bool = False) -> dict:
    """Sync art and loop files into the site clone, commit and push to Pages.

    Never raises. Only the live gallery publishes unless force is true. The
    deploy key and token come from publish_song; secrets are never logged.
    """
    moment = now or dt.datetime.now()
    if os.environ.get("ART_AUTOPUBLISH", "1") == "0":
        return {"ok": True, "skipped": True, "reason": "auto publish is off", "line": ""}
    if not force and Path(GALLERY_DIR).resolve() != Path(LIVE_GALLERY_DIR).resolve():
        return {"ok": True, "skipped": True, "reason": "not the live gallery", "line": ""}
    try:
        code_dir = str(BASE / "hardcoded-music" / "code")
        if code_dir not in sys.path:
            sys.path.insert(0, code_dir)
        import publish_song as ps
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "published": False, "reason": f"publish module: {type(exc).__name__}"}
    clone_path = Path(clone or ps.CLONE_DIR)
    with _PUBLISH_LOCK:
        workers, cred_error = ps._credentials()
        if not workers:
            line = f"Art site publish skipped, Master: {cred_error}."
            _append_log(line, moment)
            _write_publish_state({"ok": False, "reason": cred_error, "reason_text": reason}, moment)
            return {"ok": False, "published": False, "line": line, "reason": cred_error}
        last_error = ""
        for attempt in range(2):
            # Retry once. When a second credential exists (for example the
            # token after a broken SSH key), the retry uses it just like the
            # song publisher does.
            worker = workers[min(attempt, len(workers) - 1)]
            env = dict(os.environ)
            env.update(worker.get("env") or {})
            env["GIT_TERMINAL_PROMPT"] = "0"
            try:
                ps.ensure_clone(clone_path, remote=worker.get("remote"), env=env)
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
                break
            try:
                sync_gallery(site_dir=clone_path, site_page=clone_path / "index.html",
                             local_page=None)
            except Exception as exc:  # noqa: BLE001
                last_error = f"sync failed ({type(exc).__name__})"
                break
            try:
                code_dir = str(BASE / "hardcoded-music" / "code")
                if code_dir not in sys.path:
                    sys.path.insert(0, code_dir)
                import ctrlv_page
                ctrlv_page.write_log_pages(clone_dir=clone_path)
            except Exception:  # noqa: BLE001
                pass
            added = ps._git(["-C", str(clone_path), "add", "-A", "art", "index.html", "log.html"], env=env)
            if added.returncode != 0:
                last_error = "git add failed in the site clone"
                break
            staged = ps._git(["-C", str(clone_path), "diff", "--cached", "--quiet"], env=env)
            if staged.returncode == 0:
                line = "Art site is already up to date."
                _write_publish_state({"ok": True, "already": True, "reason_text": reason}, moment)
                return {"ok": True, "published": True, "already": True, "commit": "",
                        "line": line}
            message = f"{reason} (auto publish)"
            committed = ps._git(["-C", str(clone_path), "-c", "user.name=Slave",
                                 "-c", "user.email=slave@localhost", "commit", "-m", message,
                                 "--quiet"], env=env)
            if committed.returncode != 0:
                detail = ps._safe_text((committed.stderr or committed.stdout or "").strip())
                last_error = f"git commit failed: {detail[:140] or 'unknown reason'}"
                break
            sha_proc = ps._git(["-C", str(clone_path), "rev-parse", "--short", "HEAD"], env=env)
            sha = (sha_proc.stdout or "").strip()
            if dry_run:
                return {"ok": True, "published": False, "dry_run": True, "commit": sha,
                        "line": f"Art site commit ready ({sha}), not pushed."}
            pushed = ps._push_to(clone_path, worker)
            if pushed.returncode == 0:
                line = (f"Art site published: {reason} -> art files, loops and index.html, "
                        f"commit {sha}.")
                _append_log(line, moment)
                _write_publish_state({"ok": True, "published": True, "commit": sha,
                                      "reason_text": reason}, moment)
                return {"ok": True, "published": True, "commit": sha, "line": line}
            detail = ps._safe_text((pushed.stderr or pushed.stdout or "").strip())
            last_error = detail.splitlines()[-1][:180] if detail else "git push failed"
            # retry once: the next pass refetches origin and re-applies our files
        line = f"Art site publish failed, Master: {last_error or 'unknown error'}."
        _append_log(line, moment)
        _write_publish_state({"ok": False, "reason": last_error, "reason_text": reason}, moment)
        return {"ok": False, "published": False, "line": line, "reason": last_error}


def _log_gallery_line(entry: dict, now: dt.datetime) -> None:
    label = "Cover art made" if entry.get("kind") == "cover" else "Art made"
    source = entry.get("source") or "master"
    text = (f"{label}: {entry.get('title')} ({entry.get('kind')}, {source}), "
            f"seed {entry.get('seed')}, file: {entry.get('path') or (Path(GALLERY_DIR) / entry['file'])}")
    _append_log(text, now=now)


def _normal_prompt(prompt: str) -> str:
    return " ".join(str(prompt or "").lower().split()).strip(" .!?")


ART_NIGHT_WORDS = ("night", "midnight", "evening", "dark", "polar night",
                   "aurora", "stars", "moon")
ART_DAY_WORDS = ("day", "daytime", "sunny", "sun", "sunrise", "sunlight",
                 "morning", "noon", "afternoon")


def _night_prompt(prompt: str) -> str:
    """Master's prompt, unchanged, unless it asks for a day scene.

    A retry after a too-similar art must stay a night scene in the Night Sauna
    style, so a day-only prompt gets "at night" added at the end.
    """
    low = " " + _normal_prompt(prompt) + " "
    has_night = any(re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low)
                    for w in ART_NIGHT_WORDS)
    has_day = any(re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low)
                  for w in ART_DAY_WORDS)
    text = " ".join(str(prompt or "").split()).strip()
    if has_day and not has_night:
        text = text + ", at night"
    return text


def prompt_used(prompt: str, entries: list[dict] | None = None) -> bool:
    needle = _normal_prompt(prompt)
    if not needle:
        return False
    rows = gallery_entries() if entries is None else entries
    return any(_normal_prompt(row.get("prompt", "")) == needle for row in rows)


# ---------------------------------------------------------------------------
# Making one art
# ---------------------------------------------------------------------------

def make_art(prompt: str, *, title: str | None = None, cover: bool = False,
             seed: int | None = None, source: str = "master", auto: bool = False,
             now: dt.datetime | None = None, gallery_dir: Path | None = None,
             update_site: bool = True, site_dir: Path | None = None,
             site_page: Path | None = None, local_page: Path | None = None,
             size: int | None = None, _retry: bool = False,
             style_retries: int = 2, replace_file: str | None = None) -> dict:
    """Render and save one real PNG plus gallery index entry. Never raises."""
    moment = now or dt.datetime.now()
    try:
        publish_note = ""
        raw_prompt = " ".join(str(prompt or "").split()).strip()
        if not raw_prompt:
            raw_prompt = "night sauna, husky and dog pack, beer and HIC! bubbles"
        explicit_seed = _parse_seed(raw_prompt)
        use_seed = int(seed) if seed is not None else (explicit_seed if explicit_seed is not None
                                                       else random.SystemRandom().randrange(1, 2_147_483_647))
        art_title = _title_from_prompt(raw_prompt, title)
        use_size = art_sauna.normalize_size(ART_SIZE if size is None else size)
        # Fixed style: render in the Night Sauna Radio original style, check the
        # style score and the speech-bubble check, and auto-retry on failure.
        import art_style
        _attempts = 0
        _max_attempts = max(1, int(style_retries) + 1)
        while True:
            scene = art_sauna.render_art(raw_prompt, art_title, use_seed, cover=cover, size=use_size)
            image, description = scene["image"], scene["description"]
            _attempts += 1
            try:
                _score = art_style.style_score(image)
            except Exception:  # noqa: BLE001
                _score = 1.0
            try:
                _bcheck = art_style.bubble_check(image)
            except Exception:  # noqa: BLE001
                _bcheck = {"ok": True, "count": 0, "issues": []}
            try:
                import art_variety
                _ocheck = art_variety.bubble_owner_check(scene.get("plan") or {},
                                                         scene.get("anchors") or {})
            except Exception:  # noqa: BLE001
                _ocheck = {"ok": True, "count": 0, "issues": [], "owners": []}
            _ok = ((_score >= art_style.STYLE_THRESHOLD) and bool(_bcheck.get("ok", True))
                   and bool(_ocheck.get("ok", True)))
            if _ok or _attempts >= _max_attempts:
                scene["style_score"] = _score
                scene["bubble_check"] = _bcheck
                scene["bubble_owner_check"] = _ocheck
                break
            # auto-fix: new seed, keep title
            use_seed = random.SystemRandom().randrange(1, 2_147_483_647)
            raw_prompt = raw_prompt  # keep prompt; seed change alters layout
        folder = Path(gallery_dir or GALLERY_DIR)
        folder.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[^a-z0-9]+", "-", art_title.lower()).strip("-") or "art"
        stamp = moment.strftime("%Y%m%d-%H%M%S")
        if replace_file:
            file_name = replace_file
        elif cover:
            file_name = f"{slug}.png"
        else:
            file_name = f"{slug}-{stamp}-{use_seed % 10000:04d}.png"
            counter = 2
            while (folder / file_name).exists():
                file_name = f"{slug}-{stamp}-{use_seed % 10000:04d}-{counter}.png"
                counter += 1
        file_path = folder / file_name
        old_bytes = None
        if replace_file and file_path.is_file():
            try:
                old_bytes = file_path.read_bytes()
            except OSError:
                old_bytes = None
        tmp = file_path.with_name(file_path.name + ".tmp")
        image.save(tmp, format="PNG", optimize=True)
        os.replace(tmp, file_path)
        entry = {
            "title": art_title,
            "prompt": raw_prompt,
            "date": moment.date().isoformat(),
            "created": _now_iso(moment),
            "seed": use_seed,
            "description": description,
            "kind": "cover" if cover else "art",
            "source": source,
            "auto": bool(auto),
            "file": file_name,
            "width": image.size[0],
            "height": image.size[1],
            "style": scene["style"],
            "style_score": round(float(scene.get("style_score", 1.0)), 4),
            "bubble_check": scene.get("bubble_check", {"ok": True, "count": 0, "issues": []}),
            "bubble_owner_check": scene.get("bubble_owner_check", {"ok": True, "count": 0, "issues": [], "owners": []}),
            "bubbles": [{"text": b.get("text"), "owner": b.get("owner")}
                        for b in ((scene.get("plan") or {}).get("bubbles") or [])],
            "scene": scene["scene"],
            "scene_key": scene.get("scene_key") or "",
            "layout": (scene.get("plan") or {}).get("layout") or "",
            "cast": list(scene.get("cast") or []),
            "funny": scene.get("funny") or "",
            "recipe": scene.get("plan", {}).get("recipe") or "",
            "mood": scene["mood"],
            "face": scene["face"],
            "drinking": scene["drinking"],
            "caption": scene["caption"],
            "path": str(file_path),
        }
        entries = _read_index(folder)
        # Similarity check: every new art piece is compared with the existing arts.
        # Too similar = backup, delete, and automatically make a different one.
        try:
            import art_similarity
            existing = [row for row in entries if row.get("file") != file_name and not (
                cover and row.get("kind") == "cover"
                and _normal_prompt(row.get("title", "")) == _normal_prompt(art_title))]
            sim = art_similarity.too_similar_to_existing(entry, existing, folder)
            if sim:
                backup = art_similarity.backup_new_art(entry, file_path, sim)
                if replace_file:
                    # In-place rerender: keep the original art instead of deleting it.
                    if old_bytes is not None:
                        try:
                            file_path.write_bytes(old_bytes)
                        except OSError:
                            pass
                    else:
                        try:
                            file_path.unlink()
                        except OSError:
                            pass
                    return {"ok": False,
                            "line": (f"Art not replaced, Master: {art_title} was too similar "
                                     f"({'; '.join(sim.get('reasons') or [])}). The original is kept. Backup {backup}."),
                            "error": "too similar", "similarity_backup": str(backup),
                            "similar": sim}
                try:
                    file_path.unlink()
                except OSError:
                    pass
                if not _retry:
                    # The retry keeps Master's own prompt and the Night Sauna
                    # style. Only the seed changes, so the layout is new; the
                    # maker never swaps in a prompt of its own.
                    retry_prompt = _night_prompt(raw_prompt)
                    retry_seed = (use_seed * 7919 + 104729) % 2_147_483_647 or 1
                    out = make_art(retry_prompt, title=(art_title if cover else None),
                                   cover=cover, seed=retry_seed, source=source, auto=True,
                                   now=moment, gallery_dir=folder, update_site=update_site,
                                   site_dir=site_dir, site_page=site_page,
                                   local_page=local_page, size=use_size, _retry=True)
                    close = sim.get("other_title") or "an older art"
                    note = (f"I deleted {art_title} (backup {backup}) and made one "
                            f"retry with your same prompt and style" + (
                                "" if retry_prompt == " ".join(raw_prompt.split())
                                else ", kept as a night scene"
                            ) + ".")
                    if out.get("ok"):
                        out["line"] = (str(out.get("line") or "").rstrip() + " "
                                       f"The first try was too similar to {close}. "
                                       + note).strip()
                    else:
                        out["line"] = (note + " " +
                                       str(out.get("line") or "").rstrip()).strip()
                    out["similarity_backup"] = str(backup)
                    return out
                close = sim.get("other_title") or "an older art"
                return {"ok": False,
                        "line": (f"Art not made, Master: {art_title} was too similar again, "
                                 f"this time to {close} "
                                 f"({'; '.join(sim.get('reasons') or [])}). I kept your prompt "
                                 f"and made one retry only. Next step: say !master make art "
                                 f"<your prompt> and name a different scene or a different "
                                 f"cast."),
                        "error": "too similar", "similarity_backup": str(backup),
                        "similar": sim}
        except Exception:  # noqa: BLE001
            pass
        if replace_file:
            # Re-render in place: same file name, same place in the gallery.
            if any(row.get("file") == replace_file for row in entries):
                entries = [entry if row.get("file") == replace_file else row for row in entries]
            else:
                entries.append(entry)
        elif cover:
            # One cover per song title, named after the song title.
            old = [row for row in entries
                   if not (row.get("kind") == "cover" and _normal_prompt(row.get("title", "")) == _normal_prompt(art_title))]
            entries = old + [entry]
        else:
            entries.append(entry)
        _write_index(entries, folder)
        _log_gallery_line(entry, moment)
        if update_site and folder.resolve() == Path(GALLERY_DIR).resolve():
            sync_gallery(site_dir=site_dir, site_page=site_page, local_page=local_page)
            # New art/cover: queue its animation (same run or next idle pass).
            try:
                import art_animate
                if folder.resolve() == Path(art_animate.LIVE_GALLERY_DIR).resolve():
                    art_animate.queue_entry(entry, gallery_dir=folder, now=moment)
            except Exception:  # noqa: BLE001
                pass
            if folder.resolve() == Path(LIVE_GALLERY_DIR).resolve() and site_dir is None:
                pub = auto_publish_art(f"{'Cover art made' if cover else 'Art made'}: {art_title}",
                                       now=moment)
                if pub.get("published") and not pub.get("already") and pub.get("commit"):
                    publish_note = f" Published to the site (commit {pub.get('commit')})."
        elif update_site:
            # A test or alternate gallery still updates the pages it was given.
            for page in (site_page, local_page):
                if page is not None and Path(page).is_file():
                    _update_page(Path(page), entries)
        site_file = Path(site_page).parent / "art" / file_name if site_page is not None else (
            Path(site_dir) / "art" / file_name if site_dir is not None else Path(SITE_ART_DIR) / file_name)
        label = "Cover art made" if cover else "Art made"
        line = f"{label}: {art_title}. Saved to {file_path}" + publish_note
        return {"ok": True, "line": line, "entry": entry, "path": str(file_path),
                "site_path": str(site_file), "title": art_title, "seed": use_seed,
                "description": description, "file": file_name, "size": use_size,
                "style": scene["style"], "scene": scene["scene"],
                "scene_key": scene.get("scene_key") or "", "cast": list(scene.get("cast") or []),
                "funny": scene.get("funny") or "", "caption": scene["caption"]}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False,
                "line": f"I could not make the art, Master: {type(exc).__name__}: {exc}.",
                "error": f"{type(exc).__name__}: {exc}"}


# ---------------------------------------------------------------------------
# Self-prompting: local model ladder + built-in offline fallback
# ---------------------------------------------------------------------------

def rerender_art(target: str, *, seed: int | None = None, cover: bool = False,
                 gallery_dir: Path | None = None, size: int | None = None,
                 update_site: bool = True, site_dir: Path | None = None,
                 site_page: Path | None = None, local_page: Path | None = None) -> dict:
    """Re-render an existing art in the fixed Night Sauna Radio style.

    Keeps the same title (and seed unless a new one is given). Returns make_art result.
    """
    folder = Path(gallery_dir or GALLERY_DIR)
    entries = _read_index(folder)
    entry = None
    for row in entries:
        if str(row.get("file")) == str(target) or _normal_prompt(row.get("title", "")) == _normal_prompt(target):
            entry = row
            break
    if entry is None:
        return {"ok": False, "line": f"Art not found: {target}", "error": "not found"}
    use_seed = int(seed) if seed is not None else int(entry.get("seed") or 0) or None
    use_title = entry.get("title")
    use_prompt = entry.get("prompt") or use_title or "night sauna"
    use_size = size if size is not None else (int(entry.get("width") or 0) or None)
    out = make_art(use_prompt, title=use_title, cover=cover or entry.get("kind") == "cover",
                   seed=use_seed, source=entry.get("source", "master"), auto=True,
                   gallery_dir=folder, update_site=update_site, site_dir=site_dir,
                   site_page=site_page, local_page=local_page, size=use_size,
                   replace_file=str(entry.get("file") or "") or None)
    if out.get("ok"):
        out["rerendered"] = str(entry.get("file") or "")
        # Keep the original gallery place (created/date) for an in-place re-render.
        rows = _read_index(folder)
        for row in rows:
            if row.get("file") == entry.get("file"):
                for key in ("created", "date"):
                    if entry.get(key):
                        row[key] = entry[key]
                row["rerendered"] = _now_iso()
                break
        _write_index(rows, folder)
    return out


def animate_art(target: str, *, gallery_dir: Path | None = None, force: bool = False) -> dict:
    """Animate an existing art in the same loop engine."""
    try:
        import art_animate
        entry = art_animate.find_entry(target, gallery_dir=gallery_dir)
        if entry is None:
            return {"ok": False, "line": f"Art not found: {target}", "error": "not found"}
        return art_animate.animate_entry(entry, force=force, gallery_dir=gallery_dir)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "line": f"Could not animate: {exc}", "error": str(exc)}


def _ollama_host() -> str:
    return os.environ.get("ART_MAKER_OLLAMA", "http://localhost:11434").rstrip("/")


def _ollama_ready(host: str | None = None) -> bool:
    url = (host or _ollama_host()).rstrip("/") + "/api/tags"
    try:
        with urllib.request.urlopen(url, timeout=MODEL_READY_TIMEOUT) as response:
            return response.status == 200
    except Exception:  # noqa: BLE001
        return False


def _last_song() -> dict:
    try:
        paths = [p for p in SONGS_DIR.glob("*.json") if not p.name.endswith(".score.json")]
    except OSError:
        paths = []
    if not paths:
        return {}
    best = max(paths, key=lambda p: p.stat().st_mtime if p.exists() else 0)
    try:
        data = json.loads(best.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    title = str(data.get("name") or data.get("genre_name") or data.get("title") or "").strip()
    if not title:
        match = re.search(r"CTRL-V_SLAVE_(.+?)_\d{8}-\d{6}", best.stem)
        title = match.group(1).replace("_", " ") if match else ""
    return {
        "title": title.upper() or "SLAVE SONG",
        "genre": str(data.get("genre_name") or data.get("genre") or data.get("style") or "retro"),
        "mood": str(data.get("mood") or "retro"),
        "date": str(data.get("date") or ""),
        "path": str(best),
    }


def _diary_line() -> str:
    for folder in DIARY_DIRS:
        try:
            files = sorted(p for p in Path(folder).glob("*.md") if p.is_file())
        except OSError:
            continue
        for path in reversed(files):
            try:
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for line in reversed(lines):
                clean = " ".join(re.sub(r"^[#*\-\s>]+", "", line).split())
                if len(clean.split()) >= 3 and not clean.lower().startswith(("week", "diary")):
                    return clean[:140]
    return ""


def _goal_line() -> str:
    try:
        lines = GOAL_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    for line in lines:
        clean = " ".join(line.lstrip("# ").split())
        if clean and clean.lower() != "master goal":
            return clean[:120]
    return ""


def _taste_line() -> str:
    try:
        data = json.loads(TASTE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if not isinstance(data, dict):
        return ""
    last = str(data.get("last_genre") or "").strip()
    return f"{last} music" if last else ""


def _interests_line() -> str:
    try:
        lines = INTERESTS_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    for line in lines:
        if line.strip().startswith("- ") and "interest" in line.lower():
            parts = line.split("|")
            if len(parts) >= 3:
                return parts[2].strip()[:80]
    return ""


def _clean_model_prompt(text: str) -> str:
    clean = str(text or "").strip().splitlines()[0].strip() if str(text or "").strip() else ""
    clean = re.sub(r"(?i)^(?:prompt|art prompt|answer)\s*[:\-]\s*", "", clean)
    clean = clean.strip(" \t\"'`*-•0123456789.)")
    clean = " ".join(clean.split())
    low = clean.lower()
    if len(low) < 6 or any(word in low for word in _REFUSAL_WORDS):
        return ""
    words = clean.split()
    if len(words) > 18:
        clean = " ".join(words[:18])
    return clean[:SELF_PROMPT_MAX_CHARS]


def _ask_model_prompt(context: str, host: str | None, emit) -> tuple[str, str, list[str]]:
    """Usual local model ladder. Returns (prompt, model, errors)."""
    errors: list[str] = []
    use_host = host or _ollama_host()
    if not _ollama_ready(use_host):
        return "", "", ["Ollama is not answering"]
    for model, timeout in MODEL_LADDER:
        try:
            text, err = model_usage.generate(
                model, context, system=SELF_PROMPT_SYSTEM, timeout=timeout,
                role="img", num_predict=48, host=use_host, save=True)
        except Exception as exc:  # noqa: BLE001
            text, err = "", f"{type(exc).__name__}"
        if err:
            errors.append(f"{model}: {err}")
            emit(f"[art-maker] model {model} failed: {err}")
            continue
        prompt = _clean_model_prompt(text)
        if prompt:
            return prompt, model, errors
        errors.append(f"{model}: empty answer")
    return "", "", errors


def _fallback_prompts(last_song: dict | None = None) -> list[str]:
    song = last_song if last_song is not None else _last_song()
    diary = _diary_line()
    goal = _goal_line()
    taste = _taste_line()
    prompts: list[str] = []
    if song:
        title = str(song.get("title") or "").strip().lower()
        genre = str(song.get("genre") or "retro").strip().lower()
        mood = str(song.get("mood") or "retro").strip().lower()
        prompts.append(f"cover art for {title}, {genre} style, {mood} mood, retro pixel art")
        prompts.append(f"{mood} {genre} night landscape with neon lights")
    if diary:
        prompts.append(f"pixel art of {diary[:70]}")
    if taste:
        prompts.append(f"neon {taste} stage with equalizer bars and a pixel crowd")
    if goal:
        prompts.append(f"retro pixel art about {goal[:70]}")
    prompts.extend([
        'night sauna, white husky, brown owl and dog pack, funny: "ONE MORE SAUNA ROUND"',
        'day sauna by the lake, sunny sun face, husky and owl on the dock, funny: "SUN\'S OUT, BUNS OUT"',
        'inside the sauna, husky and cat on the bench, steam, funny: "TOO HOT TO LEAVE"',
        'last call at the bar, sleepy owl and dog pack, moon in the window, funny: "LAST CALL, FIRST REGRET"',
        'grey cat on the roof, full moon, broken planks, funny: "CATS ON THE ROOF AGAIN"',
        'ice fishing on a frozen lake, brown owl and white husky, funny: "THE FISH ARE DRINKING TOO"',
        'campfire in the pine forest, husky and owl toasting cans, funny: "CAMPFIRE, EXTRA TOASTY"',
        'bus stop in snow, nervous dog pack waiting, lamp post, funny: "NEXT BUS: MAYBE"',
        'aurora sky over the snow hill, owl and husky looking up, funny: "THE SKY IS DRUNK TOO"',
        'sauna stove with hot stones, puppies and cat, steam, funny: "THE STOVE IS ANGRY AGAIN"',
        'snow fight with the dog pack and husky, flying snowballs, funny: "SNOWBALLS AND BEER"',
        'log cabin in a dark pine forest, chimney smoke, big glowing moon face, funny: "NO WIFI, GOOD NIGHT"',
        'drunk dog pack party by the cabin, BURP! and HIC! bubbles, funny: "NEVER AGAIN"',
        'quiet night sauna, white husky and owl, stars and warm window light, funny: "WARM AND CALM"',
    ])
    return prompts


def self_prompt(now: dt.datetime | None = None, last_song: dict | None = None,
                used_prompts: list[str] | None = None, host: str | None = None,
                allow_model: bool = True, emit=None) -> dict:
    """Write one art prompt. Local model ladder first, built-in fallback always."""
    emit = emit or (lambda _line: None)
    moment = now or dt.datetime.now()
    song = last_song if last_song is not None else _last_song()
    used = {_normal_prompt(p) for p in (used_prompts or []) if str(p or "").strip()}
    if not used_prompts:
        used |= {_normal_prompt(row.get("prompt", "")) for row in gallery_entries()}
    context_bits = []
    if song:
        context_bits.append(
            f"Last CTRL-V song: {song.get('title')} ({song.get('genre')}, {song.get('mood')} mood).")
    goal = _goal_line()
    if goal:
        context_bits.append(f"Slave's goal: {goal}.")
    taste = _taste_line()
    if taste:
        context_bits.append(f"Slave's taste: {taste}.")
    interests = _interests_line()
    if interests:
        context_bits.append(f"Slave's interest: {interests}.")
    diary = _diary_line()
    if diary:
        context_bits.append(f"Diary line: {diary}.")
    context_bits.append(f"Date: {moment.date().isoformat()}.")
    context_bits.append("Write one art prompt for today, different from earlier art.")
    context = " ".join(context_bits)
    model_error = ""
    if allow_model:
        prompt, model, errors = _ask_model_prompt(context, host, emit)
        if model_error == "" and not model:
            model_error = "; ".join(errors[-2:]) if errors else "model did not answer"
        if prompt and _normal_prompt(prompt) not in used:
            return {"prompt": prompt, "source": f"model:{model}", "model": model,
                    "note": "", "model_error": "", "context": context}
        if prompt:
            model_error = f"{model} gave an already used prompt"
        note = "My model is not answering, Master. I used my own built-in prompt."
    else:
        model_error = "model disabled for this job"
        note = "My model is not answering, Master. I used my own built-in prompt."
    candidates = _fallback_prompts(song)
    # Always have a fresh built-in candidate: add date/mood variants if needed.
    extras = ("at blue hour", "in warm rain", "under a big moon", "with cyan stars",
              "in gold and red", "with green fire", "on a cold night", "in pink neon")
    base_candidates = list(candidates)
    for idx, extra in enumerate(extras):
        candidates.append(f"{base_candidates[idx % len(base_candidates)]} {extra}")
    for candidate in candidates:
        if _normal_prompt(candidate) not in used:
            return {"prompt": candidate, "source": "built-in", "model": "",
                    "note": note, "model_error": model_error, "context": context}
    prompt = f"original pixel art study {moment.strftime('%Y-%m-%d')} {moment.strftime('%H%M%S')}"
    return {"prompt": prompt, "source": "built-in", "model": "", "note": note,
            "model_error": model_error, "context": context}


# ---------------------------------------------------------------------------
# Auto switch and automatic art
# ---------------------------------------------------------------------------

def auto_on(state_file: Path | None = None) -> bool:
    path = Path(state_file or AUTO_STATE_FILE)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return True  # default on
    if not isinstance(data, dict):
        return True
    return bool(data.get("enabled", True))


def set_auto(on: bool, by: str = "Master", state_file: Path | None = None,
             now: dt.datetime | None = None) -> dict:
    path = Path(state_file or AUTO_STATE_FILE)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {"enabled": bool(on), "by": str(by), "updated": _now_iso(now)}
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, path)
        return {"ok": True, **data}
    except OSError as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def auto_status_text() -> str:
    return ("Automatic art is on, Master. I make at most one daily art and idle extras "
            "when the laptop is idle and not in quiet hours."
            if auto_on() else
            "Automatic art is off, Master. No daily or idle art will be made. "
            "Your own make art commands still work.")


def _entry_moment(row: dict) -> dt.datetime | None:
    text = str(row.get("created") or row.get("date") or "")
    try:
        return dt.datetime.fromisoformat(text)
    except ValueError:
        return None


def auto_count(day, entries: list[dict] | None = None) -> int:
    rows = gallery_entries() if entries is None else entries
    target = day.isoformat() if isinstance(day, dt.date) else str(day)[:10]
    return sum(1 for row in rows if row.get("auto") and str(row.get("date") or "") == target)


def auto_gate(now: dt.datetime | None = None) -> tuple[bool, str]:
    """The same idle gates as autonomous music, plus art quiet hours."""
    moment = now or dt.datetime.now()
    try:
        import watchdog
        if watchdog.quiet_hours(moment):
            return False, "quiet hours"
    except Exception:  # noqa: BLE001
        if moment.hour < 9 or moment.hour >= 22:
            import slave_master_mode as _smm
            if not _smm.mode_active():
                return False, "quiet hours"
    try:
        import slave_music
        gate = slave_music.idle_gate(moment)
        if not gate.get("ok"):
            return False, "not idle: " + ", ".join(gate.get("reasons") or ["gate closed"])
    except Exception as exc:  # noqa: BLE001
        return False, f"idle gate check failed ({type(exc).__name__})"
    return True, "ok"


def run_auto(now: dt.datetime | None = None, *, prompt_gen=None, host: str | None = None,
             allow_model: bool = True, gallery_dir: Path | None = None,
             update_site: bool = True, site_dir: Path | None = None,
             site_page: Path | None = None, local_page: Path | None = None,
             emit=None) -> dict:
    """Make one automatic art when the switch, gates, limits and no-repeat allow."""
    emit = emit or (lambda _line: None)
    moment = now or dt.datetime.now()
    if not auto_on():
        return {"ok": True, "skipped": True, "reason": "automatic art is off", "line": ""}
    gate_ok, gate_reason = auto_gate(moment)
    if not gate_ok:
        return {"ok": True, "skipped": True, "reason": gate_reason, "line": ""}
    entries = _read_index(gallery_dir)
    day = moment.date()
    count = auto_count(day, entries)
    total_cap = AUTO_DAILY_MAX + AUTO_IDLE_MAX
    if count >= total_cap:
        return {"ok": True, "skipped": True,
                "reason": f"auto art limit reached for {day.isoformat()} ({count}/{total_cap})",
                "line": ""}
    kind = "daily" if count < AUTO_DAILY_MAX else "idle"
    if kind == "idle":
        last_auto = None
        for row in entries:
            if row.get("auto") and str(row.get("date") or "") == day.isoformat():
                last_auto = row
        last_moment = _entry_moment(last_auto) if last_auto else None
        if last_moment is not None:
            try:
                elapsed = (moment - last_moment).total_seconds()
            except TypeError:
                elapsed = AUTO_IDLE_GAP_SECONDS
            if 0 <= elapsed < AUTO_IDLE_GAP_SECONDS:
                return {"ok": True, "skipped": True,
                        "reason": "auto art gap has not passed yet", "line": ""}
    song = _last_song()
    used = [_normal_prompt(row.get("prompt", "")) for row in entries]
    used = [p for p in used if p]
    # Prefer making the cover for the newest Slave song when it has none yet.
    cover = False
    cover_title = None
    if kind == "daily" and song.get("title"):
        has_cover = any(row.get("kind") == "cover"
                        and _normal_prompt(row.get("title", "")) == _normal_prompt(song["title"])
                        for row in entries)
        if not has_cover:
            cover = True
            cover_title = song["title"]
    if prompt_gen is not None:
        try:
            made_prompt = prompt_gen({"used": used, "song": song, "cover": cover,
                                      "title": cover_title, "now": moment})
        except TypeError:
            made_prompt = prompt_gen(used, song)
        if isinstance(made_prompt, dict):
            picked = made_prompt
        else:
            picked = {"prompt": str(made_prompt or ""), "source": "built-in", "note": "",
                      "model_error": ""}
    else:
        picked = self_prompt(now=moment, last_song=song, used_prompts=used, host=host,
                             allow_model=allow_model, emit=emit)
    prompt = str(picked.get("prompt") or "").strip()
    if not prompt or _normal_prompt(prompt) in set(used):
        # No repeat: find a fresh built-in prompt.
        fresh = None
        for cand in _fallback_prompts(song):
            if _normal_prompt(cand) not in set(used):
                fresh = cand
                break
        if fresh is None:
            fresh = f"{prompt or 'pixel art'} variation {len(entries) + 1} {day.isoformat()}"
        prompt = fresh
        picked = dict(picked, prompt=prompt, source="built-in")
    if cover and prompt.lower().startswith("cover art for") is False:
        prompt = f"cover art for {cover_title}, {song.get('genre', 'retro')} style, {song.get('mood', 'retro')} mood, {prompt}"
    source = "auto" if kind == "daily" else "idle-auto"
    result = make_art(prompt, title=cover_title, cover=cover, source=source, auto=True,
                      now=moment, gallery_dir=gallery_dir, update_site=update_site,
                      site_dir=site_dir, site_page=site_page, local_page=local_page)
    if not result.get("ok"):
        emit(f"[art-maker] auto art failed: {result.get('error')}")
        return {"ok": False, "skipped": False, "reason": result.get("error", ""),
                "line": result.get("line", "I could not make the art, Master."), "kind": kind}
    result["skipped"] = False
    result["kind"] = kind
    result["prompt_source"] = picked.get("source", "")
    result["note"] = picked.get("note", "")
    _append_log(f"Auto art made ({kind}, {result.get('title')}), prompt from "
                f"{result.get('prompt_source') or 'built-in'}", now=moment)
    return result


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
    """Background loop: automatic daily art plus idle extras under the gates."""
    print("[art-maker] auto loop started", flush=True)
    try:
        if gallery_entries():
            sync_gallery()
    except Exception as exc:  # noqa: BLE001
        print(f"[art-maker] gallery sync failed: {type(exc).__name__}", flush=True)
    if not _wait(AUTO_FIRST_DELAY if first_delay is None else first_delay, stop_event):
        return
    gap = AUTO_CHECK_SECONDS if interval is None else interval
    while True:
        try:
            result = run_auto(emit=lambda line: print(line, flush=True))
            if result.get("line"):
                print(f"[art-maker] {result['line']}", flush=True)
            elif result.get("skipped") and result.get("reason"):
                print(f"[art-maker] auto skipped: {result['reason']}", flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f"[art-maker] auto loop error: {type(exc).__name__}", flush=True)
        if not _wait(gap, stop_event):
            return


# ---------------------------------------------------------------------------
# Master commands
# ---------------------------------------------------------------------------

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
    """Parse Master's art commands and natural phrases. None if not art."""
    raw = " ".join(str(text or "").split()).strip()
    if not raw:
        return None
    low = raw.lower().strip(" .!?")
    body = _strip_master(raw)
    body_low = body.lower().strip(" .!?")
    # --- art auto switch ---
    auto_words = (
        r"(?:art\s+auto|automatic\s+art|art\s+maker(?:\s+auto)?)"
    )
    if re.fullmatch(rf"(?:!?\s*master\s+)?{auto_words}(?:\s+(?:on|off|status))?", low) or \
            re.fullmatch(rf"(?:turn\s+)?{auto_words}\s+(?:on|off)", low) or \
            re.fullmatch(rf"(?:turn\s+)?(?:the\s+)?{auto_words}\s+(?:on|off)", low) or \
            re.fullmatch(rf"(?:is\s+)?{auto_words}\s+(?:on|off)(?:\s*\?)?", low) or \
            re.fullmatch(r"(?:what is|show|check)\s+(?:the\s+)?(?:art auto|automatic art)(?:\s+status)?", low):
        if low.startswith(("is ", "what is", "show ", "check ")) or body_low.endswith("status"):
            mode = "status"
        elif re.search(r"\boff\b", body_low):
            mode = "off"
        elif re.search(r"\bon\b", body_low):
            mode = "on"
        else:
            mode = "status"
        return {"command": "art_auto", "action": "auto", "mode": mode}
    # --- art list ---
    list_phrases = {
        "art list", "art gallery", "my art", "my art gallery", "list art",
        "list my art", "show art", "show my art", "show my art gallery",
        "show art gallery", "show the art", "show the art gallery",
    }
    if body_low in list_phrases or low in list_phrases:
        return {"command": "art_list", "action": "list"}
    # --- cover art for a song ---
    match = re.match(r"^(?:make|create|draw)\s+(?:me\s+)?(?:a\s+)?(?:new\s+)?cover\s+art"
                     r"(?:\s+(?:for|of|about))?\s*[:\-]?\s*(.*)$", body, re.I)
    if not match:
        match = re.match(r"^(?:make|create|draw)\s+(?:me\s+)?(?:a\s+)?cover\s+(?:for\s+)?(.+)$",
                         body, re.I)
    if not match:
        match = re.match(r"^cover\s+art\s+(?:for|of)\s+(.+)$", body, re.I)
    if match:
        rest = " ".join(match.group(1).split()).strip()
        return {"command": "art_make", "action": "make", "prompt": rest,
                "cover": True, "title": rest or None}
    # --- make art ---
    match = re.match(r"^(?:!?\s*)?(?:make|create|draw|paint)\s+(?:me\s+)?(?:an?\s+)?(?:new\s+)?"
                     r"(?:art|picture|image|drawing|painting)\b"
                     r"(?:\s+(?:of|for|about|with|showing))?\s*[:\-]?\s*(.*)$", body, re.I)
    if not match:
        match = re.match(r"^(?:art|draw)\s*[:\-]\s*(.+)$", body, re.I)
    if match:
        rest = " ".join(match.group(1).split()).strip()
        return {"command": "art_make", "action": "make", "prompt": rest,
                "cover": False, "title": None}
    # --- rerender an existing art in the fixed style ---
    match = re.match(r"^(?:re-?render)\s+(?:the\s+)?art\b\s*[:\-]?\s*(.+)$", body, re.I)
    if match:
        rest = " ".join(match.group(1).split()).strip()
        if rest:
            return {"command": "art_rerender", "action": "rerender", "target": rest}
    # --- animate an existing art ---
    match = re.match(r"^animate\s+(?:the\s+)?art\b\s*[:\-]?\s*(.+)$", body, re.I)
    if match:
        rest = " ".join(match.group(1).split()).strip()
        if rest:
            return {"command": "art_animate", "action": "animate", "target": rest}
    return None


def _list_text() -> str:
    entries = gallery_entries()
    if not entries:
        return "No art has been made yet, Master. Say !master make art <prompt>."
    total = len(entries)
    rows = list(reversed(entries[-MAX_LIST_ROWS:]))
    lines = [f"Art gallery: {total} art{'s' if total != 1 else ''} saved in {GALLERY_DIR}."]
    for row in rows:
        kind = "cover" if row.get("kind") == "cover" else "art"
        lines.append(
            f"- {row.get('title') or 'SLAVE ART'} ({kind}, {row.get('date') or 'unknown'}, "
            f"seed {row.get('seed')}): {row.get('prompt') or ''} — {row.get('file')}")
    return "\n".join(lines)


def handle_command(text: str) -> tuple[str, bool]:
    """Master-only art command handler. Always returns one plain reply line."""
    try:
        try:
            import guest
            if guest.current():
                return master_level.REFUSAL, True
        except Exception:  # noqa: BLE001
            pass
        if not master_level.is_master():
            return master_level.REFUSAL, True
        req = parse_request(text)
        if req is None:
            return ("Say !master make art <prompt>, !master art list or !master art auto on/off.",
                    True)
        action = req.get("action")
        if action == "auto":
            mode = req.get("mode", "status")
            if mode == "on":
                res = set_auto(True, by="Master")
                if not res.get("ok"):
                    return f"I could not save the art auto switch, Master: {res.get('error')}.", True
                return ("Automatic art is on, Master. I make at most one daily art and idle "
                        "extras when the laptop is idle and not in quiet hours."), True
            if mode == "off":
                res = set_auto(False, by="Master")
                if not res.get("ok"):
                    return f"I could not save the art auto switch, Master: {res.get('error')}.", True
                return ("Automatic art is off, Master. No daily or idle art will be made. "
                        "Your own make art commands still work."), True
            return auto_status_text(), True
        if action == "list":
            return _list_text(), True
        if action == "make":
            prompt = str(req.get("prompt") or "").strip()
            cover = bool(req.get("cover"))
            title = req.get("title") if cover else None
            if cover and not prompt:
                prompt = "pixel art cover, neon lights"
            if not prompt:
                picked = self_prompt(emit=lambda line: print(line, flush=True))
                prompt = picked["prompt"]
                result = make_art(prompt, source="self", auto=False)
                if not result.get("ok"):
                    return result.get("line", "I could not make the art, Master."), False
                line = f"{result['line']} Prompt from {picked['source']}."
                if picked.get("note"):
                    line = picked["note"] + " " + line
                return line, True
            result = make_art(prompt, title=title, cover=cover, source="master", auto=False)
            if not result.get("ok"):
                return result.get("line", "I could not make the art, Master."), False
            return result["line"], True
        if action == "rerender":
            target = str(req.get("target") or "").strip()
            if not target:
                return ("Say !master rerender art <title>, Master.", True)
            result = rerender_art(target)
            if not result.get("ok"):
                return result.get("line", "I could not rerender the art, Master."), False
            return result.get("line", "Art rerendered, Master."), True
        if action == "animate":
            target = str(req.get("target") or "").strip()
            if not target:
                return ("Say !master animate art <title>, Master.", True)
            result = animate_art(target)
            if not result.get("ok"):
                return result.get("line", "I could not animate the art, Master."), False
            return result.get("line", "Art animated, Master."), True
        return "Art command not understood, Master. Say !master make art <prompt>.", True
    except Exception as exc:  # noqa: BLE001
        return f"I could not make the art, Master: {type(exc).__name__}.", True


def failure_line(exc: Exception) -> str:
    return f"I could not make the art, Master: {type(exc).__name__}."


# ---------------------------------------------------------------------------
# Command line for timers, tests and live checks
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Slave art maker (offline pixel art)")
    parser.add_argument("--make-art", nargs="?", const="", default=None,
                        help="Make one art from a prompt (empty = Slave self-prompt)")
    parser.add_argument("--cover", default="", help="Make a cover art with this song title")
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--size", type=int, default=ART_SIZE,
                        choices=list(art_sauna.SIZES), help="PNG size (512, 900 or 3000)")
    parser.add_argument("--list", action="store_true", help="List the gallery")
    parser.add_argument("--auto", action="store_true", help="Run one automatic art check now")
    parser.add_argument("--auto-on", action="store_true")
    parser.add_argument("--auto-off", action="store_true")
    parser.add_argument("--status", action="store_true")
    args = parser.parse_args(argv)
    if args.auto_on:
        set_auto(True, by="Master (CLI)")
        print(auto_status_text())
        return 0
    if args.auto_off:
        set_auto(False, by="Master (CLI)")
        print(auto_status_text())
        return 0
    if args.status:
        print(auto_status_text())
        return 0
    if args.list:
        print(_list_text())
        return 0
    if args.auto:
        result = run_auto(emit=lambda line: print(line, flush=True))
        print(result.get("line") or f"Automatic art skipped: {result.get('reason')}")
        return 0 if result.get("ok") else 1
    if args.cover:
        result = make_art(args.cover, title=args.cover, cover=True, source="master",
                          seed=args.seed, size=args.size)
        print(result.get("line", "I could not make the cover art, Master."))
        return 0 if result.get("ok") else 1
    if args.make_art is not None:
        prompt = args.make_art.strip()
        if not prompt:
            picked = self_prompt(emit=lambda line: print(line, flush=True))
            result = make_art(picked["prompt"], source="self", auto=False, size=args.size)
            line = result.get("line", "I could not make the art, Master.")
            if result.get("ok"):
                line = f"{line} Prompt from {picked['source']}."
                if picked.get("note"):
                    line = picked["note"] + " " + line
            print(line)
            return 0 if result.get("ok") else 1
        result = make_art(prompt, source="master", seed=args.seed, size=args.size)
        print(result.get("line", "I could not make the art, Master."))
        return 0 if result.get("ok") else 1
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
