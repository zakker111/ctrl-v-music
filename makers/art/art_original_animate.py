#!/usr/bin/python3
"""Gentle loops for Master's 7 original Night Sauna covers.

The 7 original covers in hardcoded-music/originals/ stay byte for byte as they
are. This module reads each one, keeps the cover itself as the base of every
frame and adds only small local motion on top of it: breathing sauna fire,
drifting chimney smoke, moon glow and one blink, twinkling stars, light falling
snow, a slight pine tree breeze and a bobbing speech bubble. No new characters,
no warping of faces or text and no style change. The loops use the same loop
format as the gallery arts (8 s, 15 fps, 120 frames, seamless, MP4 900/512,
WebP 320, GIF 280) and are written to hardcoded-music/original-anim/.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import os
import random
from pathlib import Path

import numpy as np
from PIL import Image

import art_animate as aa

_HERE = Path(__file__).resolve().parent


def _project_base(start: Path) -> Path:
    for p in (start, *start.parents):
        if (p / "hardcoded-music").is_dir():
            return p
    return start.parents[1] if len(start.parents) > 1 else start


BASE = _project_base(_HERE)
DASH = (BASE / "dashboard") if (BASE / "dashboard").is_dir() else _HERE
REPO_DIR = _HERE.parents[1] if len(_HERE.parents) > 1 else _HERE
ORIGINALS_DIR = BASE / "hardcoded-music" / "originals"
ANIM_DIR = BASE / "hardcoded-music" / "original-anim"
INDEX_NAME = "index.json"
SITE_ART_DIR = BASE / "slave-workspace" / "ctrl-v-music-site" / "art"
if not SITE_ART_DIR.is_dir():
    SITE_ART_DIR = REPO_DIR / "art"
OUT_SIZE = 900
LOGICAL = 300          # the covers are drawn on a 300 pixel grid, x10 at 3000 px
LOOP_S = aa.LOOP_S     # 8.0
FPS = aa.FPS           # 15

# Per cover motion recipe. Boxes are fractions of the picture (x0, x1, y0, y1).
ORIGINAL_MOTION = {
    "cover-front.png": {
        "title": "HOPE[A] NUOLI STANDS HIS GROUND",
        "fire": (0.11, 0.24, 0.56, 0.68),
        "chimney": (0.270, 0.425), "smoke_dir": (-0.130, -0.195),
        "moon": (0.797, 0.237, 0.078), "blink": True,
        "bubbles": [(0.548, 0.632, 0.474, 0.533)],
        "trees": (0.0, 1.0, 0.31, 0.59),
    },
    "cover-back.png": {
        "title": "THE NERVOUS PACK",
        "fire": (0.09, 0.24, 0.56, 0.69),
        "chimney": (0.266, 0.428), "smoke_dir": (-0.128, -0.195),
        "moon": (0.186, 0.209, 0.072), "blink": True,
        "bubbles": [(0.423, 0.507, 0.624, 0.676)],
        "trees": (0.0, 0.56, 0.31, 0.59),
    },
    "cover-wasted.png": {
        "title": "EVERYTHING IS ALRIGHT",
        "fire": (0.10, 0.24, 0.56, 0.68),
        "chimney": (0.270, 0.425), "smoke_dir": (-0.130, -0.195),
        "moon": (0.800, 0.221, 0.072), "blink": False,
        "bubbles": [(0.644, 0.728, 0.424, 0.483)],
        "trees": (0.0, 1.0, 0.31, 0.59),
    },
    "cover-pack.png": {
        "title": "DRUNK AS FUCK",
        "fire": (0.10, 0.24, 0.56, 0.68),
        "chimney": (0.270, 0.425), "smoke_dir": (-0.130, -0.195),
        "moon": (0.800, 0.214, 0.074), "blink": True,
        "bubbles": [(0.398, 0.494, 0.309, 0.369), (0.773, 0.857, 0.338, 0.394)],
        "trees": (0.0, 1.0, 0.31, 0.59),
    },
    "cover-passed.png": {
        "title": "EVERYONE IS OUT",
        "fire": (0.10, 0.24, 0.56, 0.69),
        "chimney": (0.270, 0.425), "smoke_dir": (-0.130, -0.195),
        "moon": (0.809, 0.226, 0.069), "blink": False,
        "bubbles": [],
        "trees": (0.0, 1.0, 0.31, 0.59),
    },
    "cover-lastcall.png": {
        "title": "ONE MORE ROUND",
        "fire": (0.10, 0.24, 0.56, 0.69),
        "chimney": (0.270, 0.425), "smoke_dir": (-0.130, -0.195),
        "moon": (0.803, 0.217, 0.071), "blink": False,
        "bubbles": [],
        "trees": (0.0, 1.0, 0.31, 0.59),
    },
    "cover-cat.png": {
        "title": "CAT-ASTROPHE",
        "fire": (0.11, 0.25, 0.55, 0.68),
        "chimney": (0.460, 0.630), "smoke_dir": (0.200, -0.160),
        "moon": (0.807, 0.221, 0.071), "blink": False,
        "bubbles": [],
        "trees": (0.0, 1.0, 0.31, 0.59),
    },
}

_ROMAN = ("moon glow and blink", "breathing sauna fire", "drifting chimney smoke",
          "twinkling stars", "light falling snow", "gentle pine breeze",
          "bobbing speech bubble")


def _now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _raw_sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def slug_for(file: str) -> str:
    return Path(str(file)).stem or "cover"


def load_original(file: str) -> Image.Image:
    path = ORIGINALS_DIR / Path(str(file)).name
    return Image.open(path).convert("RGB")


def _lum(a: np.ndarray) -> np.ndarray:
    return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]


def _disc_mask(L: int, cx: float, cy: float, r: float) -> np.ndarray:
    yy, xx = np.mgrid[0:L, 0:L].astype(np.float32)
    return ((xx - cx) ** 2 + (yy - cy) ** 2) <= r * r


def _components(mask: np.ndarray, min_area: int = 1, max_area: int = 10 ** 9):
    """Small 4-connected components of a boolean mask (coords lists)."""
    h, w = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    out = []
    ys, xs = np.nonzero(mask)
    for y0, x0 in zip(ys.tolist(), xs.tolist()):
        if seen[y0, x0]:
            continue
        stack = [(x0, y0)]
        seen[y0, x0] = True
        comp = []
        while stack:
            x, y = stack.pop()
            comp.append((x, y))
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= nx < w and 0 <= ny < h and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    stack.append((nx, ny))
        if min_area <= len(comp) <= max_area:
            out.append(comp)
    return out


def build_context(file: str, cfg: dict, size: int = OUT_SIZE) -> dict:
    """Read the original cover and prepare its motion masks (read only)."""
    src = ORIGINALS_DIR / Path(str(file)).name
    img = Image.open(src).convert("RGB")
    if img.size != (size, size):
        img = img.resize((size, size), Image.LANCZOS)
    base = np.asarray(img, dtype=np.float32).copy()
    L = size
    rng = random.Random(f"{slug_for(file)}|orig|3")
    lum = _lum(base)

    def box(name):
        x0, x1, y0, y1 = cfg[name]
        return (int(x0 * L), int(x1 * L), int(y0 * L), int(y1 * L))

    # --- sauna fire: warm window pixels -----------------------------------
    fx0, fx1, fy0, fy1 = box("fire")
    r, g, b = base[..., 0], base[..., 1], base[..., 2]
    fire_mask = np.zeros((L, L), dtype=bool)
    fire_mask[fy0:fy1, fx0:fx1] = ((r[fy0:fy1, fx0:fx1] > 150)
                                   & (r[fy0:fy1, fx0:fx1] > b[fy0:fy1, fx0:fx1] + 45)
                                   & (g[fy0:fy1, fx0:fx1] > 55))
    fire_box = (fx0, fx1, fy0, fy1)

    # --- moon: center, radius, disc mask, eye mask ------------------------
    mcx, mcy, mr = cfg["moon"]
    mcx, mcy, mr = mcx * L, mcy * L, mr * L
    r0 = int(mr * 1.35)
    yy, xx = np.mgrid[0:L, 0:L].astype(np.float32)
    near = ((xx - mcx) ** 2 + (yy - mcy) ** 2) <= r0 * r0
    warm = near & (r > 185) & (g > 150) & (r >= g - 5) & (b < 205)
    if warm.sum() > 40:
        ys, xs = np.nonzero(warm)
        mcx, mcy = float(xs.mean()), float(ys.mean())
        mr = float(max(np.hypot(xs - mcx, ys - mcy).max(), mr * 0.6))
    disc = _disc_mask(L, mcx, mcy, mr * 1.03)
    skin_px = base[disc & (lum > 140)]
    skin = tuple(int(v) for v in np.median(skin_px, axis=0)) if len(skin_px) else (232, 214, 150)
    # the eyes sit in the upper part of the moon face
    eye_band = _disc_mask(L, mcx, mcy, mr * 0.92) & ~_disc_mask(L, mcx, mcy, mr * 0.0)
    eye_band &= (yy >= mcy - mr * 0.42) & (yy <= mcy + mr * 0.08)
    eye_mask = eye_band & (lum < 120)
    eyes = []
    if cfg.get("blink") and eye_mask.sum() > 3:
        for comp in _components(eye_mask, min_area=3, max_area=int(mr * mr * 0.9)):
            xs = [p[0] for p in comp]
            ys = [p[1] for p in comp]
            eyes.append((min(xs), min(ys), max(xs), max(ys)))

    # --- smoke: origin, direction, color sampled from the cover plume ------
    chx, chy = cfg["chimney"][0] * L, cfg["chimney"][1] * L
    sdx, sdy = cfg["smoke_dir"][0] * L, cfg["smoke_dir"][1] * L
    sxx, syy = int(max(0, min(L - 1, chx + sdx * 0.45))), int(max(0, min(L - 1, chy + sdy * 0.45)))
    patch = base[max(0, syy - 10):syy + 11, max(0, sxx - 10):sxx + 11].reshape(-1, 3)
    if len(patch):
        pl = _lum(patch)
        sel = patch[(pl > 55) & (pl < 170)]
        smoke_col = np.median(sel, axis=0) if len(sel) >= 5 else np.array([104.0, 90.0, 118.0])
    else:
        smoke_col = np.array([104.0, 90.0, 118.0])

    # --- stars: tiny bright points in the open sky -------------------------
    sky = np.zeros((L, L), dtype=bool)
    sky[int(0.02 * L):int(0.58 * L), :] = True
    # keep away from the title block and the moon
    sky[int(0.0 * L):int(0.235 * L), int(0.14 * L):int(0.86 * L)] = False
    sky &= ~_disc_mask(L, mcx, mcy, mr * 1.45)
    star_mask = sky & (lum > 165)
    stars = []
    for comp in _components(star_mask, min_area=1, max_area=26):
        xs = [p[0] for p in comp]
        ys = [p[1] for p in comp]
        stars.append((sum(xs) / len(xs), sum(ys) / len(ys),
                      rng.uniform(0.9, 1.9), rng.uniform(0, 1)))
    rng.shuffle(stars)
    stars = stars[:34]

    # --- snow flake seed ---------------------------------------------------
    snow = []
    for i in range(30):
        snow.append({
            "x": rng.uniform(0.03, 0.97) * L,
            "y": rng.uniform(0.0, 1.0),
            "cycles": rng.choice((1, 1, 2)),
            "size": rng.choice((2, 2, 3)),
            "amp": rng.uniform(3.0, 8.0),
            "phase": rng.uniform(0, 1),
            "drift": rng.uniform(0, 1),
        })
    snow_band = (int(0.15 * L), int(0.88 * L))

    # --- pine trees: green needle pixels in the tree band ------------------
    tx0, tx1, ty0, ty1 = box("trees")
    tree_mask = np.zeros((L, L), dtype=bool)
    sub_r, sub_g, sub_b = r[ty0:ty1, tx0:tx1], g[ty0:ty1, tx0:tx1], b[ty0:ty1, tx0:tx1]
    sub_l = lum[ty0:ty1, tx0:tx1]
    tree_mask[ty0:ty1, tx0:tx1] = ((sub_g > sub_r + 6) & (sub_g >= sub_b - 4)
                                   & (sub_l > 16) & (sub_l < 125))

    # --- speech bubble cut-outs (small hiccup hop in place) ----------------
    bubbles = []
    for (bx0, bx1, by0, by1) in cfg.get("bubbles") or []:
        x0, x1 = int(bx0 * L), int(bx1 * L)
        y0, y1 = int(by0 * L), int(by1 * L)
        sub = base[y0:y1, x0:x1]
        bm = _lum(sub) > 150
        comps = _components(bm, min_area=10)
        if not comps:
            continue
        comp = max(comps, key=len)
        # include the dark outline and text inside the bubble, rounded corners
        xs = [p[0] for p in comp]
        ys = [p[1] for p in comp]
        grow = 3 * max(1, L // LOGICAL) // 3 + 2
        X0 = max(0, x0 + min(xs) - grow)
        Y0 = max(0, y0 + min(ys) - grow)
        X1 = min(L, x0 + max(xs) + grow + 1)
        Y1 = min(L, y0 + max(ys) + grow + 1)
        if X1 - X0 < 8 or Y1 - Y0 < 8:
            continue
        mask = np.zeros((L, L), dtype=bool)
        mask[Y0:Y1, X0:X1] = True
        cut = 2 * max(1, L // LOGICAL)
        for (cx0, cy0) in ((X0, Y0), (X1 - cut, Y0), (X0, Y1 - cut), (X1 - cut, Y1 - cut)):
            mask[cy0:cy0 + cut, cx0:cx0 + cut] = False
        outside = ~mask[Y0:Y1, X0:X1] & (lum[Y0:Y1, X0:X1] < 120)
        patch = base[Y0:Y1, X0:X1]
        bg = np.median(patch[outside], axis=0) if outside.any() else np.array([22.0, 26.0, 34.0])
        # phase 0.25 keeps the hop at its top at the loop seam (frame 0 = end)
        bubbles.append({"mask": mask, "bg": bg, "phase": 0.25,
                        "step": max(1, L // LOGICAL)})

    return {
        "file": Path(str(file)).name, "slug": slug_for(file), "L": L,
        "base": base, "rng": rng, "cfg": cfg, "title": cfg.get("title") or "",
        "fire_mask": fire_mask, "fire_box": fire_box,
        "moon": (mcx, mcy, mr), "moon_disc": disc, "moon_skin": skin,
        "eyes": eyes, "smoke": (chx, chy, sdx, sdy, smoke_col),
        "stars": stars, "snow": snow, "snow_band": snow_band,
        "tree_mask": tree_mask, "tree_band": (tx0, tx1, ty0, ty1),
        "bubbles": bubbles,
        "motion": list(motion_words(cfg)),
    }


def motion_words(cfg: dict) -> tuple:
    words = []
    if cfg.get("blink"):
        words.append("moon glow and blink")
    else:
        words.append("moon glow")
    if cfg.get("fire"):
        words.append("breathing sauna fire")
    if cfg.get("chimney"):
        words.append("drifting chimney smoke")
    if cfg.get("moon"):
        words.append("twinkling stars")
    words.append("light falling snow")
    if cfg.get("trees"):
        words.append("gentle pine breeze")
    if cfg.get("bubbles"):
        words.append("bobbing speech bubble")
    return tuple(words)


def _smooth_snow_alpha(p: float) -> float:
    return max(0.0, math.sin(math.pi * max(0.0, min(1.0, p)))) ** 0.6


def _blit_soft(arr: np.ndarray, cx: float, cy: float, radius: float,
               color, alpha: float) -> None:
    """Soft radial puff (smoke, glow) composited inside a small ROI."""
    if alpha <= 0.004:
        return
    L = arr.shape[0]
    r = max(2.0, radius * 2.2)
    x0, x1 = int(max(0, cx - r)), int(min(L, cx + r + 1))
    y0, y1 = int(max(0, cy - r)), int(min(L, cy + r + 1))
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    d2 = (xx - cx) ** 2 + (yy - cy) ** 2
    a = alpha * np.exp(-d2 / max(1.0, radius * radius))
    a = np.clip(a, 0.0, 0.9)[..., None]
    roi = arr[y0:y1, x0:x1]
    arr[y0:y1, x0:x1] = roi * (1.0 - a) + np.asarray(color, dtype=np.float32) * a


def render_frame(ctx: dict, t: float) -> Image.Image:
    """One frame of the gentle loop. Frame at t=0 and t=LOOP_S match exactly."""
    L = ctx["L"]
    base = ctx["base"]
    ph = (t / LOOP_S) % 1.0
    th = 2.0 * math.pi * ph
    arr = base.copy()

    # 1. Breathing sauna fire: warm pixels pulse, soft ember glow, tiny sparks.
    fx0, fx1, fy0, fy1 = ctx["fire_box"]
    fm = ctx["fire_mask"]
    if fm.any():
        pulse = 1.0 + 0.11 * math.sin(2.0 * th + 0.4) + 0.045 * math.sin(5.0 * th + 1.1)
        arr[fm] = np.clip(arr[fm] * pulse, 0, 255)
        glow = 0.030 + 0.026 * (0.5 + 0.5 * math.sin(2.0 * th - 0.6))
        _blit_soft(arr, (fx0 + fx1) / 2.0, (fy0 + fy1) / 2.0,
                   max(fx1 - fx0, fy1 - fy0) * 0.62, (255, 150, 60), glow)
        rng = random.Random("embers|" + ctx["slug"])
        for i in range(7):
            px0 = rng.uniform(fx0 + 6, fx1 - 6)
            p0 = rng.random()
            cyc = 1 if i % 2 == 0 else 2
            p = (p0 + ph * cyc) % 1.0
            a = (math.sin(math.pi * p) ** 1.2) * 0.85
            ex = px0 + 4.0 * math.sin(2.0 * math.pi * p + i)
            ey = fy1 - 4.0 - p * (fy1 - fy0) * 0.85
            x, y = int(ex), int(ey)
            if 0 <= x < L - 2 and 0 <= y < L - 2:
                roi = arr[y:y + 2, x:x + 2]
                arr[y:y + 2, x:x + 2] = roi * (1 - a) + np.array([255, 196, 96], dtype=np.float32) * a

    # 2. Moon glow breathing; one small blink on the open-eyed moons.
    mcx, mcy, mr = ctx["moon"]
    halo = 0.038 + 0.030 * math.sin(2.0 * th + 0.2)
    _blit_soft(arr, mcx, mcy, mr * 1.75, (255, 228, 156), halo)
    disc = ctx["moon_disc"]
    m_pulse = 1.0 + 0.035 * math.sin(2.0 * th + 0.9)
    arr[disc] = np.clip(arr[disc] * m_pulse, 0, 255)
    if ctx["eyes"] and 0.40 <= ph < 0.435:
        skin = np.asarray(ctx["moon_skin"], dtype=np.float32)
        for (ex0, ey0, ex1, ey1) in ctx["eyes"]:
            pad = 2
            arr[max(0, ey0 - pad):min(L, ey1 + pad + 1),
                max(0, ex0 - pad):min(L, ex1 + pad + 1)] = skin
            # a short closed-eye lid line in the middle of each eye
            ymid = (ey0 + ey1) // 2
            for x in range(ex0, ex1 + 1):
                yy = ymid + (1 if (x <= ex0 + 2 or x >= ex1 - 2) else 0)
                if 0 <= yy < L:
                    arr[yy, x] = arr[yy, x] * 0.22

    # 3. Twinkling stars in the open sky (brightness only, no movement).
    for (sx, sy, speed, phase) in ctx["stars"]:
        f = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(th * speed + phase * 2.0 * math.pi))
        x, y = int(sx), int(sy)
        x0, x1 = max(0, x - 3), min(L, x + 4)
        y0, y1 = max(0, y - 3), min(L, y + 4)
        roi = arr[y0:y1, x0:x1]
        mask = _lum(roi) > 105
        if mask.any():
            arr[y0:y1, x0:x1][mask] = np.clip(roi[mask] * (0.5 + 0.75 * f), 0, 255)

    # 4. Drifting chimney smoke: soft puffs that rise and fade in a loop.
    chx, chy, sdx, sdy, smoke_col = ctx["smoke"]
    for i in range(5):
        p = (ph + i / 5.0) % 1.0
        a = 0.26 * (math.sin(math.pi * p) ** 0.8) * (1.0 - 0.25 * p)
        cx = chx + sdx * p * 1.05 + 0.010 * L * math.sin(2.0 * math.pi * p + i * 1.3)
        cy = chy + sdy * p * 1.05
        rad = (0.011 + 0.020 * p) * L
        _blit_soft(arr, cx, cy, rad, smoke_col, a)

    # 5. Light falling snow in the upper and middle picture.
    band_y0, band_y1 = ctx["snow_band"]
    band_h = float(band_y1 - band_y0)
    for fl in ctx["snow"]:
        y_rel = (fl["y"] + fl["cycles"] * ph) % 1.0
        y = band_y0 + y_rel * band_h
        a = 0.78 * _smooth_snow_alpha(y_rel) * (0.55 + 0.45 * math.sin(fl["phase"] * 6.283 + th))
        if a <= 0.03:
            continue
        x = fl["x"] + fl["amp"] * math.sin(th + fl["drift"] * 6.283)
        s = fl["size"]
        xi, yi = int(round(x)), int(round(y))
        x0, x1 = max(0, xi - s // 2), min(L, xi + s // 2 + 1)
        y0, y1 = max(0, yi - s // 2), min(L, yi + s // 2 + 1)
        if x1 <= x0 or y1 <= y0:
            continue
        roi = arr[y0:y1, x0:x1]
        arr[y0:y1, x0:x1] = roi * (1.0 - a) + np.array([238, 242, 255], dtype=np.float32) * a

    # 6. Gentle pine breeze: one logical pixel of horizontal sway on tree pixels.
    tx0, tx1, ty0, ty1 = ctx["tree_band"]
    tm = ctx["tree_mask"]
    step = L // LOGICAL
    dx = int(round(step * math.sin(th)))
    if dx != 0 and tm.any():
        y0, y1 = ty0, ty1
        src_mask = np.zeros_like(tm)
        if dx > 0:
            src_mask[y0:y1, tx0 + dx:tx1] = tm[y0:y1, tx0:tx1 - dx] & tm[y0:y1, tx0 + dx:tx1]
            arr[y0:y1, tx0 + dx:tx1][src_mask[y0:y1, tx0 + dx:tx1]] = \
                base[y0:y1, tx0:tx1 - dx][src_mask[y0:y1, tx0 + dx:tx1]]
        else:
            sh = -dx
            src_mask[y0:y1, tx0:tx1 - sh] = tm[y0:y1, tx0 + sh:tx1] & tm[y0:y1, tx0:tx1 - sh]
            arr[y0:y1, tx0:tx1 - sh][src_mask[y0:y1, tx0:tx1 - sh]] = \
                base[y0:y1, tx0 + sh:tx1][src_mask[y0:y1, tx0:tx1 - sh]]

    # 7. Bobbing speech bubble: a small happy hiccup hop, text stays as it is.
    for bub in ctx["bubbles"]:
        mask = bub["mask"]
        step = bub["step"]
        dy = int(round(step * 2.0 * math.sin(th + bub["phase"] * 2.0 * math.pi)))
        # cover the old place with the local dark background, then paste the bubble
        arr[mask] = bub["bg"]
        if dy != 0:
            ys, xs = np.nonzero(mask)
            ty = ys + dy
            ok = (ty >= 0) & (ty < L)
            arr[ty[ok], xs[ok]] = base[ys[ok], xs[ok]]

    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def render_frames(ctx: dict) -> list[bytes]:
    n = aa.frames_count()
    out = []
    for i in range(n):
        out.append(render_frame(ctx, i * LOOP_S / float(n)).tobytes())
    return out


def seam_check(frames: list[bytes], L: int) -> dict:
    """Frame 0 = end frame, seam step much smaller than a normal frame step."""
    n = len(frames)
    if n < 3:
        return {"frames": n, "frame0_equals_end": False, "seam_diff": 0.0,
                "step_diff": 0.0, "seam_to_step_ratio": 9.99, "seamless": False}
    a = np.frombuffer(frames[0], dtype=np.uint8).astype(np.float32)
    b = np.frombuffer(frames[-1], dtype=np.uint8).astype(np.float32)
    seam = float(np.abs(a - b).mean())
    steps = []
    for i in range(1, min(n, 12)):
        c = np.frombuffer(frames[i], dtype=np.uint8).astype(np.float32)
        d = np.frombuffer(frames[i - 1], dtype=np.uint8).astype(np.float32)
        steps.append(float(np.abs(c - d).mean()))
    step = float(sum(steps) / len(steps)) if steps else 0.0
    ratio = seam / max(step, 1e-6)
    return {"frames": n, "frame0_equals_end": bool(seam <= 0.35),
            "seam_diff": round(seam, 4), "step_diff": round(step, 4),
            "seam_to_step_ratio": round(ratio, 3),
            "seamless": bool(seam <= max(0.35, step * 0.55))}


def read_index(anim_dir: Path | None = None) -> dict:
    path = Path(anim_dir or ANIM_DIR) / INDEX_NAME
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"format": aa.FORMAT, "items": {}}
    if not isinstance(data, dict) or not isinstance(data.get("items"), dict):
        return {"format": aa.FORMAT, "items": {}}
    return data


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def animate_original(file: str, *, force: bool = False) -> dict:
    """Build the gentle loop for one original cover (the original is never written)."""
    name = Path(str(file)).name
    cfg = ORIGINAL_MOTION.get(name)
    if not cfg:
        return {"ok": False, "error": f"no motion recipe for {name}"}
    src = ORIGINALS_DIR / name
    if not src.is_file():
        return {"ok": False, "error": f"missing original {name}"}
    slug = slug_for(name)
    sha = _raw_sha(src)
    idx = read_index()
    items = dict(idx.get("items") or {})
    old = items.get(slug)
    if old and not force and old.get("source_sha256") == sha \
            and all((ANIM_DIR / (m.get("name") or "")).is_file()
                    for m in (old.get("files") or {}).values()):
        return {"ok": True, "skipped": True, "slug": slug, "item": old}
    ctx = build_context(name, cfg)
    frames = render_frames(ctx)
    seam = seam_check(frames, ctx["L"])
    files, err = aa._encode_all(frames, ctx["L"], slug, ANIM_DIR)
    if err:
        return {"ok": False, "error": err, "slug": slug}
    total = sum(int(m["bytes"]) for m in files.values())
    item = {
        "slug": slug, "title": cfg.get("title") or slug, "kind": "original-cover",
        "style": "original", "source": name, "source_width": 3000,
        "source_sha16": sha[:16], "source_sha256": sha,
        "engine": aa.ANIM_VERSION, "recipe": 1, "render_rev": 1,
        "loop_s": LOOP_S, "fps": FPS, "frames": aa.frames_count(),
        "made_at": _now_iso(), "seamless": bool(seam["seamless"]),
        "frame0_equals_end": bool(seam["frame0_equals_end"]),
        "seam_to_step_ratio": seam["seam_to_step_ratio"], "seam": seam,
        "motion": list(ctx["motion"]), "files": files, "bytes": total,
        "source_untouched": True,
    }
    items[slug] = item
    _write_json(ANIM_DIR / INDEX_NAME, {
        "format": aa.FORMAT, "version": aa.ANIM_VERSION, "updated": _now_iso(),
        "loop_s": LOOP_S, "fps": FPS, "frames": aa.frames_count(),
        "sizes": {"mp4": [900, 512], "webp": [aa.WEBP_SIZE], "gif": [aa.GIF_SIZE]},
        "items": items,
    })
    return {"ok": True, "skipped": False, "slug": slug, "item": item}


def animate_all(files: list[str], *, force: bool = False) -> dict:
    results = {}
    for file in files:
        try:
            results[Path(file).name] = animate_original(file, force=force)
        except Exception as exc:  # noqa: BLE001
            results[Path(file).name] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    ok = all(r.get("ok") for r in results.values())
    return {"ok": ok, "results": results}


def mirror_for_site(site_art_dir: Path | None = None) -> dict:
    """Copy the 7 loops and their list to the site art/original/anim/ folder."""
    dst_dir = Path(site_art_dir or SITE_ART_DIR) / "original" / "anim"
    idx = read_index()
    items = {}
    try:
        dst_dir.mkdir(parents=True, exist_ok=True)
        keep = set()
        for slug, item in (idx.get("items") or {}).items():
            files = {}
            for key, meta in (item.get("files") or {}).items():
                name = str((meta or {}).get("name") or "")
                src = ANIM_DIR / name
                if not name or not src.is_file():
                    continue
                dst = dst_dir / name
                if not dst.is_file() or dst.stat().st_size != src.stat().st_size:
                    tmp = dst.with_name(dst.name + ".tmp")
                    tmp.write_bytes(src.read_bytes())
                    os.replace(tmp, dst)
                keep.add(name)
                files[key] = meta
            if files:
                new_item = dict(item, files=files)
                new_item.pop("source_sha256", None)
                items[slug] = new_item
        for old in dst_dir.iterdir():
            if old.is_file() and old.name != INDEX_NAME and old.name not in keep:
                try:
                    old.unlink()
                except OSError:
                    pass
        _write_json(dst_dir / INDEX_NAME, {
            "format": aa.FORMAT, "version": aa.ANIM_VERSION, "updated": idx.get("updated") or _now_iso(),
            "loop_s": LOOP_S, "fps": FPS, "frames": aa.frames_count(),
            "sizes": {"mp4": [900, 512], "webp": [aa.WEBP_SIZE], "gif": [aa.GIF_SIZE]},
            "items": items,
        })
    except OSError:
        pass
    return items


def main(argv=None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description="Animate the 7 original Night Sauna covers")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--only", default="")
    args = parser.parse_args(argv)
    files = [n for n in ORIGINAL_MOTION if not args.only or args.only in n]
    out = animate_all(files, force=args.force)
    for name, res in out["results"].items():
        it = res.get("item") or {}
        print(name, "ok" if res.get("ok") else "FAIL", res.get("error") or "",
              it.get("seam") or "", it.get("bytes") or "")
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
