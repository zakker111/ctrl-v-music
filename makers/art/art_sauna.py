#!/usr/bin/python3
"""Slave sauna-radio art style: the CTRL-V Night Sauna Radio world.

Offline pixel-art renderer with Pillow + numpy only. It draws the same world as
the older CTRL-V Night Sauna Radio covers: a log cabin with a lit window, pine
forest, a big glowing moon (or sun) with a face, chimney smoke, a boombox, a log
pile, the white husky mascot, the round brown owl, the little brown dog pack,
beer bottles, green cans, spills, foam moustaches, party hats, music notes and
comic bubbles like HIC! and BURP!.

Every picture is drawn on a 300 x 300 design grid; 900 px output is an exact
3x nearest-neighbour upscale, 512 px is drawn on a 256 grid and scaled 2x, and
3000 px is an exact 10x upscale. A prompt picks the scene (night sauna or day
sauna with the sun, the sleeping "last call" night, the cat on the roof), the
mood, the drinking level and the caption, and the seed makes everything
deterministic. No network, no model and no image service is used here.
"""
from __future__ import annotations

import argparse
import hashlib
import math
import random
import re
from pathlib import Path

from PIL import Image, ImageDraw
import numpy as np

GRID = 300
SIZES = (512, 900, 3000)
CAP_BAND = 284.0

# ---------------------------------------------------------------------------
# 5 x 7 pixel font (every glyph is 7 rows; space is 3 wide)
# ---------------------------------------------------------------------------

_FONT: dict[str, tuple[str, ...]] = {
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01111", "10000", "10000", "10000", "10000", "10000", "01111"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01111", "10000", "10000", "10011", "10001", "10001", "01111"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("11111", "00100", "00100", "00100", "00100", "00100", "11111"),
    "J": ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00010", "00100", "01000", "11111"),
    "3": ("11111", "00010", "00100", "00010", "00001", "10001", "01110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("00110", "01000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00010", "01100"),
    "-": ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
    "!": ("00100", "00100", "00100", "00100", "00100", "00000", "00100"),
    "?": ("01110", "10001", "00001", "00010", "00100", "00000", "00100"),
    ".": ("00000", "00000", "00000", "00000", "00000", "00000", "00100"),
    ",": ("00000", "00000", "00000", "00000", "00000", "00100", "01000"),
    "'": ("00100", "00100", "00000", "00000", "00000", "00000", "00000"),
    ":": ("00000", "00100", "00000", "00000", "00100", "00000", "00000"),
    "/": ("00001", "00001", "00010", "00100", "01000", "10000", "10000"),
    "&": ("01100", "10010", "10100", "01000", "10101", "10010", "01101"),
    "+": ("00000", "00100", "00100", "11111", "00100", "00100", "00000"),
    "(": ("00010", "00100", "01000", "01000", "01000", "00100", "00010"),
    ")": ("01000", "00100", "00010", "00010", "00010", "00100", "01000"),
    "*": ("00000", "00100", "10101", "01110", "10101", "00100", "00000"),
    " ": ("000", "000", "000", "000", "000", "000", "000"),
}


def _glyph(ch: str) -> tuple[str, ...]:
    return _FONT.get(str(ch).upper(), _FONT["?"])


# ---------------------------------------------------------------------------
# Palettes
# ---------------------------------------------------------------------------

PALETTES: dict[str, dict] = {
    "night": {
        "sky": [(10, 11, 26), (18, 19, 42), (34, 29, 62), (64, 44, 82)],
        "haze": (82, 58, 96),
        "ground": [(24, 44, 42), (18, 36, 36), (13, 27, 30)],
        "grass_hi": (46, 82, 62), "grass_dark": (10, 22, 26),
        "pine_far": (40, 38, 76), "pine_mid": (23, 48, 56),
        "pine_near": (13, 34, 38), "pine_front": (9, 24, 28),
        "pine_hi": (42, 84, 72),
        "moon": (242, 222, 164), "moon_light": (252, 238, 196),
        "moon_shade": (212, 180, 116), "moon_deep": (170, 132, 76),
        "moon_crater": (224, 196, 134), "moon_face": (72, 52, 38),
        "moon_glow": (112, 86, 116), "moon_glow2": (70, 56, 94),
        "cloud": (52, 44, 82), "cloud_hi": (84, 72, 116),
        "stars": [(246, 238, 208), (204, 192, 232), (152, 148, 204),
                  (255, 214, 140), (120, 130, 194)],
        "trunk": (30, 20, 20), "branch": (36, 60, 52),
    },
    "day": {
        "sky": [(62, 132, 208), (100, 170, 232), (164, 208, 240), (244, 224, 172)],
        "haze": (242, 220, 170),
        "ground": [(78, 134, 76), (62, 114, 66), (48, 94, 56)],
        "grass_hi": (128, 190, 96), "grass_dark": (32, 68, 44),
        "pine_far": (86, 132, 138), "pine_mid": (44, 100, 86),
        "pine_near": (28, 78, 64), "pine_front": (20, 62, 52),
        "pine_hi": (74, 150, 100),
        "moon": (255, 208, 84), "moon_light": (255, 242, 164),
        "moon_shade": (240, 160, 52), "moon_deep": (208, 116, 36),
        "moon_crater": (248, 184, 70), "moon_face": (112, 60, 24),
        "moon_glow": (255, 228, 140), "moon_glow2": (250, 204, 110),
        "cloud": (248, 250, 255), "cloud_hi": (214, 230, 246),
        "stars": [(255, 255, 255)],
        "trunk": (62, 44, 30), "branch": (48, 96, 58),
    },
}

# Shared colours for the cabin, characters and props.
C = {
    "wood": (92, 58, 38), "wood_dark": (58, 34, 24), "wood_light": (138, 90, 54),
    "plank": (42, 24, 18), "wood_hi": (166, 112, 66),
    "roof": (46, 44, 64), "roof_light": (76, 72, 100), "roof_dark": (26, 24, 38),
    "moss": (58, 90, 58), "moss_hi": (90, 128, 72),
    "stone": (66, 64, 82), "stone_dark": (42, 40, 56),
    "brick": (88, 66, 60), "brick_dark": (54, 40, 40), "brick_hi": (122, 94, 82),
    "frame": (214, 150, 58), "window": (255, 178, 58), "bright": (255, 224, 138),
    "deep": (222, 120, 34),
    "path": [(112, 78, 50), (88, 58, 38), (64, 42, 30)],
    "pebble": (146, 106, 70), "pebble_dark": (52, 34, 26),
    "log_end": (204, 138, 74), "log_ring": (138, 86, 40),
    "log_hi": (232, 172, 98), "bark": (76, 48, 28), "bark_dark": (44, 26, 16),
    "boombox": (44, 44, 60), "boombox_hi": (76, 76, 100),
    "boombox_dark": (24, 24, 36), "speaker": (18, 18, 28),
    "led_orange": (236, 164, 52), "led_red": (224, 72, 88),
    "led_cyan": (72, 190, 232), "led_green": (80, 200, 120),
    "husky": (244, 242, 234), "husky_hi": (255, 255, 250),
    "husky_shade": (204, 210, 222), "husky_deep": (160, 168, 188),
    "ear_in": (232, 168, 152), "nose": (24, 22, 28),
    "eye": (30, 54, 78), "eye_hi": (236, 244, 255), "tongue": (232, 122, 136),
    "owl": (122, 74, 42), "owl_dark": (74, 44, 26), "owl_belly": (206, 156, 106),
    "owl_face": (238, 206, 158), "owl_beak": (232, 160, 64),
    "pup": (200, 136, 80), "pup_dark": (106, 66, 38), "pup_light": (242, 216, 168),
    "pup_belly": (232, 192, 136), "pup_hi": (222, 164, 104),
    "foam": (242, 246, 228), "foam_shade": (200, 216, 180),
    "spill": (200, 138, 50), "spill_dark": (138, 92, 30), "spill_hi": (240, 190, 96),
    "bottle_brown": (108, 64, 34), "bottle_brown_hi": (184, 124, 68),
    "bottle_brown_dark": (56, 32, 18),
    "bottle_green": (56, 104, 56), "bottle_green_hi": (120, 176, 96),
    "bottle_green_dark": (30, 60, 34),
    "can_green": (62, 152, 76), "can_green_hi": (116, 208, 112),
    "can_green_dark": (30, 92, 48),
    "can_red": (196, 64, 64), "can_red_hi": (236, 112, 104),
    "can_red_dark": (120, 34, 40),
    "can_blue": (64, 112, 176), "can_blue_hi": (118, 164, 224),
    "can_blue_dark": (36, 62, 108),
    "sin": (196, 200, 212), "sin_dark": (128, 134, 150),
    "label": (236, 224, 194), "cap": (206, 164, 76),
    "bubble": (244, 238, 220), "bubble_line": (28, 22, 34),
    "hat_r": (232, 72, 88), "hat_b": (72, 184, 232), "hat_y": (242, 208, 72),
    "hat_g": (104, 208, 120), "hat_p": (184, 112, 232),
    "note": [(244, 238, 220), (242, 196, 92), (112, 206, 232), (236, 128, 156)],
    "spark": [(250, 232, 150), (255, 255, 240), (140, 222, 240)],
    "cat": (138, 138, 158), "cat_dark": (76, 76, 94), "cat_light": (184, 184, 202),
    "cat_eye": (255, 228, 78), "cat_nose": (224, 140, 152),
    "fire_y": (255, 216, 96), "fire_o": (246, 156, 58), "fire_w": (255, 248, 200),
    "cream": (242, 236, 216), "gold": (236, 184, 94), "orange": (236, 152, 58),
    "shadow": (18, 16, 30), "band": (13, 12, 22), "band_line": (40, 34, 54),
}


def _tone(name: str) -> tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]:
    return {
        "brown": (C["bottle_brown"], C["bottle_brown_hi"], C["bottle_brown_dark"]),
        "green": (C["bottle_green"], C["bottle_green_hi"], C["bottle_green_dark"]),
        "red": (C["can_red"], C["can_red_hi"], C["can_red_dark"]),
        "blue": (C["can_blue"], C["can_blue_hi"], C["can_blue_dark"]),
        "can_green": (C["can_green"], C["can_green_hi"], C["can_green_dark"]),
        "can_red": (C["can_red"], C["can_red_hi"], C["can_red_dark"]),
        "can_blue": (C["can_blue"], C["can_blue_hi"], C["can_blue_dark"]),
    }[name]


def _mix(a, b, t: float) -> tuple[int, int, int]:
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


# ---------------------------------------------------------------------------
# Drawing grid: all coordinates are in 300 x 300 design units
# ---------------------------------------------------------------------------

_BAYER = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))


class Grid:
    def __init__(self, logical: int):
        self.L = int(logical)
        self.k = self.L / float(GRID)
        self.img = Image.new("RGB", (self.L, self.L), (0, 0, 0))
        self.d = ImageDraw.Draw(self.img)
        # Layout family: the whole scene is mirrored, panned and tilted by the
        # seed, so two pictures of one scene are not the same picture. Text,
        # bubbles, sign boards and the caption band stay untransformed, so
        # every word stays readable.
        self.flip = False
        self.ox = 0.0
        self.oy = 0.0
        self.sx = 1.0
        self.sy = 1.0
        self.ntext = 0

    def n(self, v) -> int:
        return int(round(float(v) * self.k))

    def t(self, x, y):
        """Design coords for the scene layer, after the layout family."""
        if self.ntext:
            return float(x), float(y)
        # Zoom around the middle of the frame, then mirror, then pan and tilt.
        zx = (float(x) - 150.0) * self.sx + 150.0
        zy = (float(y) - 165.0) * self.sy + 165.0
        fx = (float(GRID) - zx) if self.flip else zx
        return fx + self.ox, zy + self.oy

    def text_layer(self):
        """Keep text and its boxes out of the layout transform."""
        grid = self

        class _Ctx:
            def __enter__(self_inner):
                grid.ntext += 1
                return grid

            def __exit__(self_inner, *exc):
                grid.ntext -= 1
                return False

        return _Ctx()

    def set_array(self, arr: np.ndarray) -> None:
        self.img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
        self.d = ImageDraw.Draw(self.img)

    def array(self) -> np.ndarray:
        return np.asarray(self.img).copy()

    def rect(self, x0, y0, x1, y1, fill) -> None:
        x0, y0 = self.t(x0, y0)
        x1, y1 = self.t(x1, y1)
        a, b, c, e = self.n(x0), self.n(y0), self.n(x1), self.n(y1)
        if c < a:
            a, c = c, a
        if e < b:
            b, e = e, b
        self.d.rectangle((a, b, c, e), fill=fill)

    def rect_o(self, x0, y0, x1, y1, fill, outline) -> None:
        x0, y0 = self.t(x0, y0)
        x1, y1 = self.t(x1, y1)
        a, b, c, e = self.n(x0), self.n(y0), self.n(x1), self.n(y1)
        self.d.rectangle((a, b, c, e), fill=fill, outline=outline)

    def ellipse(self, x0, y0, x1, y1, fill) -> None:
        x0, y0 = self.t(x0, y0)
        x1, y1 = self.t(x1, y1)
        a, c = sorted((self.n(x0), self.n(x1)))
        b, e = sorted((self.n(y0), self.n(y1)))
        if c <= a:
            c = a + 1
        if e <= b:
            e = b + 1
        self.d.ellipse((a, b, c, e), fill=fill)

    def ellipse_o(self, x0, y0, x1, y1, fill, outline, width=1) -> None:
        x0, y0 = self.t(x0, y0)
        x1, y1 = self.t(x1, y1)
        a, c = sorted((self.n(x0), self.n(x1)))
        b, e = sorted((self.n(y0), self.n(y1)))
        if c <= a:
            c = a + 1
        if e <= b:
            e = b + 1
        self.d.ellipse((a, b, c, e), fill=fill, outline=outline, width=max(1, int(width)))

    def disc(self, cx, cy, r, fill) -> None:
        self.ellipse(cx - r, cy - r, cx + r, cy + r, fill)

    def disc_o(self, cx, cy, r, fill, outline, width=1) -> None:
        self.ellipse_o(cx - r, cy - r, cx + r, cy + r, fill, outline, width)

    def poly(self, pts, fill) -> None:
        self.d.polygon([(self.n(tx), self.n(ty)) for tx, ty in (self.t(x, y) for x, y in pts)],
                       fill=fill)

    def line(self, pts, fill, width=1.0) -> None:
        w = max(1, int(round(width * self.k)))
        self.d.line([(self.n(tx), self.n(ty)) for tx, ty in (self.t(x, y) for x, y in pts)],
                    fill=fill, width=w)

    def px(self, x, y, fill) -> None:
        x, y = self.t(x, y)
        self.d.point((self.n(x), self.n(y)), fill=fill)

    def arc(self, x0, y0, x1, y1, start, end, fill, width=1.0) -> None:
        x0, y0 = self.t(x0, y0)
        x1, y1 = self.t(x1, y1)
        self.d.arc((self.n(x0), self.n(y0), self.n(x1), self.n(y1)), start, end,
                   fill=fill, width=max(1, int(round(width * self.k))))


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------

def _cell(G: Grid, design_cell) -> int:
    return max(1, int(round(float(design_cell) * G.k)))


def _text_w(text: str, cl: int, spacing: int = 1) -> int:
    text = str(text).upper()
    if not text:
        return 0
    total = sum(len(_glyph(ch)[0]) * cl for ch in text)
    return total + (len(text) - 1) * spacing * cl


def draw_text(G: Grid, text: str, x, y, cl: int, color, align: str = "center",
              shadow=None, spacing: int = 1) -> int:
    """Draw pixel text. x and y are design units; cl is logical px per cell."""
    text = str(text).upper()
    if not text:
        return 0
    w = _text_w(text, cl, spacing)
    xc, y0 = G.n(x), G.n(y)
    if align == "center":
        xs = xc - w // 2
    elif align == "right":
        xs = xc - w
    else:
        xs = xc

    def blit(ox: int, oy: int, col) -> None:
        cur = xs + ox
        for ch in text:
            rows = _glyph(ch)
            gw = len(rows[0])
            for ry, row in enumerate(rows):
                run = 0
                for rx in range(gw + 1):
                    on = rx < gw and row[rx] == "1"
                    if on:
                        run += 1
                    elif run:
                        xa = cur + (rx - run) * cl
                        G.d.rectangle((xa, y0 + ry * cl + oy,
                                       xa + run * cl - 1, y0 + ry * cl + oy + cl - 1),
                                      fill=col)
                        run = 0
            cur += (gw + spacing) * cl

    if shadow is not None:
        off = max(1, cl // 2)
        blit(off, off, shadow)
    blit(0, 0, color)
    return w


def draw_fitted(G: Grid, text: str, x, y, pref_d, max_w_d, color, shadow,
                spacing: int = 1) -> int:
    maxw = int(round(max_w_d * G.k))
    text = str(text).upper()
    combos = [(pref_d, spacing), (pref_d, 0), (max(1, pref_d - 1), 1), (1, 0)]
    for cd, sp in combos:
        cl = _cell(G, cd)
        if _text_w(text, cl, sp) <= maxw:
            return draw_text(G, text, x, y, cl, color, shadow=shadow, spacing=sp)
    return draw_text(G, text, x, y, _cell(G, 1), color, shadow=shadow, spacing=0)


def _wrap_two(text: str, cl: int, spacing: int, maxw: int) -> list[str]:
    words = text.split()
    if len(words) < 2:
        return [text]
    best = None
    for cut in range(1, len(words)):
        a = " ".join(words[:cut])
        b = " ".join(words[cut:])
        wa, wb = _text_w(a, cl, spacing), _text_w(b, cl, spacing)
        score = max(wa, wb)
        if score <= maxw and (best is None or score < best[0]):
            best = (score, [a, b])
    return best[1] if best else [text]


def draw_caption(G: Grid, caption: str, pal: dict) -> None:
    text = " ".join(str(caption or "SLAVE ART").upper().split())
    band = G.n(CAP_BAND)
    G.rect(0, CAP_BAND, GRID, GRID, C["band"])
    G.rect(0, CAP_BAND, GRID, CAP_BAND + 0.7, C["band_line"])
    # subtle dithered weave in the bottom band, like the original covers
    for x in range(2, 300, 4):
        for y in range(int(CAP_BAND) + 2, 299, 4):
            if (x // 4 + y // 4) % 2 == 0:
                G.rect(x, y, x + 1, y + 1, _mix(C["band"], C["band_line"], 0.45))
    maxw = int(round(282 * G.k))
    chosen = None
    for cd, sp in ((2, 1), (2, 0), (1, 1), (1, 0)):
        cl = _cell(G, cd)
        if _text_w(text, cl, sp) <= maxw:
            chosen = (cl, sp)
            break
    band_h = G.L - band
    if chosen is None:
        cl, sp = _cell(G, 2), 0
        lines = _wrap_two(text, cl, sp, maxw)
        lh = 7 * cl + max(1, cl // 2)
        top = band + max(1, (band_h - lh * len(lines)) // 2)
        for i, line in enumerate(lines):
            draw_text(G, line, 150, (top + i * lh) / G.k, cl, C["cream"],
                      shadow=C["shadow"], spacing=sp)
        return
    cl, sp = chosen
    top = band + max(1, (band_h - 7 * cl) // 2)
    draw_text(G, text, 150, top / G.k, cl, C["cream"], shadow=C["shadow"], spacing=sp)


def draw_title_block(G: Grid, pal: dict, cover: bool, day: bool) -> None:
    """Original cover header: tiny gold tag, big cream CTRL-V, amber radio line."""
    tiny = "SAUNA / SUN / SOUL" if day else "SAUNA / BEER / SOUL"
    draw_text(G, tiny, 150, 3, _cell(G, 1), C["gold"], shadow=C["shadow"], spacing=1)
    draw_text(G, "CTRL-V", 150, 11, _cell(G, 3), C["cream"], shadow=C["shadow"], spacing=1)
    line = "DAY SAUNA RADIO" if day else "NIGHT SAUNA RADIO"
    w = draw_fitted(G, line, 150, 38, 2, 236, C["orange"], C["shadow"])
    # small left and right arrow tags beside the radio line, like the covers
    y = 42
    lx, rx = 150 - w / (2.0 * G.k) - 12, 150 + w / (2.0 * G.k) + 12
    for ax, flip in ((lx, -1), (rx, 1)):
        G.line([(ax - 5 * flip, y), (ax + 5 * flip, y)], C["gold"], width=1.4)
        G.line([(ax + 1 * flip, y - 3), (ax + 5 * flip, y), (ax + 1 * flip, y + 3)],
               C["gold"], width=1.4)


# ---------------------------------------------------------------------------
# Prompt planning: scene, time, mood, drinking level, caption
# ---------------------------------------------------------------------------

_DAY_WORDS = ("day", "daytime", "sunny", "sun", "sunrise", "sunlight", "morning",
              "daylight", "noon", "afternoon")
_SLEEP_WORDS = ("last call", "lastcall", "everyone is out", "all out", "asleep",
                "sleep", "sleepy", "sleeping", "tired", "out cold", "passed out",
                "goodnight", "good night", "snore", "dream", "zzz", "hungover",
                "hangover", "morning after")
_CAT_WORDS = ("cat", "kitten", "kitty", "meow", "feline", "cat-astrophe", "catastrophe")
_WILD_WORDS = ("drunk", "wasted", "hammered", "plastered", "trashed", "raging",
               "wild", "chaos", "crazy", "rave", "party", "mosh", "turbo", "insane",
               "booze", "bender", "howl", "howling", "blackout", "danger", "riot")
_CALM_WORDS = ("calm", "quiet", "peaceful", "soft", "gentle", "sober", "tea",
               "still", "rest", "serene", "cozy", "cozy night", "slow")
_LOVE_WORDS = ("love", "romantic", "heart", "sweet", "valentine", "crush")
_SAD_WORDS = ("sad", "blue", "rain", "rainy", "lonely", "cry", "melancholy", "alone")
_CHEER_WORDS = ("happy", "cheers", "celebrate", "celebration", "dance", "toast",
                "alright", "joy", "fun", "smile", "bright", "music", "sing")
_PACK_WORDS = ("pack", "puppies", "puppy", "pups", "dogs", "dog", "litter", "bunch")
_OWL_WORDS = ("owl", "owls", "hoot", "hoots")
_HUSKY_WORDS = ("husky", "mascot", "wolf", "doggo")

_CAPTIONS = {
    "calm": ["EVERYTHING IS ALRIGHT", "QUIET NIGHT", "GOOD COMPANY", "WARM AND CALM",
             "SLOW NIGHT", "SAUNA AND STARS"],
    "happy": ["EVERYTHING IS ALRIGHT", "ONE MORE ROUND", "HAPPY HOUR", "GOOD VIBES",
              "CHEERS TO THAT", "SAUNA NIGHT", "ALMOST ALRIGHT", "MERRY PACK"],
    "wild": ["DRUNK AS FUCK", "WHAT A NIGHT", "PARTY ANIMALS", "WILD PACK",
             "NEVER AGAIN", "TURBO HOWL", "ALL NIGHT LONG", "LOUD AND LOST"],
    "sleep": ["EVERYONE IS OUT", "LAST CALL", "GOOD NIGHT", "SLEEPY PACK",
              "OUT COLD", "DREAM TIME"],
    "cat": ["CAT-ASTROPHE", "MEOW-HEM", "CAT GOT THE BEER", "ROOFTOP PANIC",
            "KITTY CHAOS", "CLAWS AND CANS"],
    "day": ["SUNNY SAUNA", "DAY DRINKING", "MORNING AFTER", "SUNDAY FUNDAY",
            "BRIGHT SIDE", "WARM DAY"],
    "sad": ["EVERYTHING IS ALRIGHT", "ALMOST ALRIGHT", "LOW TIDE", "QUIET RAIN"],
    "love": ["EVERYTHING IS ALRIGHT", "CHEERS TO THAT", "LOVE AND BEER", "SWEET NIGHT"],
}
_FACES = {
    ("calm", 1): "smug", ("calm", 2): "happy", ("calm", 3): "grin",
    ("happy", 1): "happy", ("happy", 2): "happy", ("happy", 3): "laugh",
    ("wild", 1): "grin", ("wild", 2): "grin", ("wild", 3): "laugh",
    ("sleep", 1): "sleepy", ("sleep", 2): "sleepy", ("sleep", 3): "sleepy",
    ("cat", 1): "grin", ("cat", 2): "laugh", ("cat", 3): "laugh",
    ("day", 1): "happy", ("day", 2): "happy", ("day", 3): "wink",
    ("sad", 1): "sad", ("sad", 2): "sad", ("sad", 3): "sleepy",
    ("love", 1): "wink", ("love", 2): "happy", ("love", 3): "wink",
}


def _has(low: str, words) -> bool:
    return any(re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low) for w in words)


def _has_phrase(low: str, words) -> bool:
    return any(w in low for w in words)


def _hash_seed(seed: int) -> str:
    return hashlib.sha256(str(int(seed)).encode("utf-8")).hexdigest()[:12]


def plan(prompt: str, title: str, seed: int, cover: bool = False) -> dict:
    """Pick scene, time, mood, drinking level, face and caption from the prompt."""
    low = " ".join(str(prompt or "").lower().split())
    low = re.sub(r"\bseed\s*[=:]?\s*\d{1,10}\b", " ", low)
    rng = random.Random(int(seed) * 31 + 7)

    cat_scene = _has(low, _CAT_WORDS)
    sleep_scene = _has_phrase(low, _SLEEP_WORDS)
    day = _has(low, _DAY_WORDS) and not sleep_scene
    if cat_scene and _has(low, _DAY_WORDS):
        day = True

    if cat_scene:
        mood = "cat"
    elif sleep_scene:
        mood = "sleep"
    elif _has(low, _WILD_WORDS):
        mood = "wild"
    elif _has(low, _LOVE_WORDS):
        mood = "love"
    elif _has(low, _SAD_WORDS):
        mood = "sad"
    elif _has(low, _CALM_WORDS):
        mood = "calm"
    elif day:
        mood = "day"
    elif _has(low, _CHEER_WORDS):
        mood = "happy"
    else:
        mood = rng.choice(["happy", "calm", "wild", "happy"])

    if sleep_scene:
        level = 1
    elif _has(low, _WILD_WORDS):
        level = 3
    elif mood == "calm" or _has(low, _CALM_WORDS):
        level = 1
    elif mood in ("sad", "love"):
        level = 1 if rng.random() < 0.5 else 2
    elif cat_scene:
        level = 3 if _has(low, _WILD_WORDS) else 2
    elif mood in ("happy", "day"):
        level = 2
    else:
        level = rng.choice([2, 2, 3])

    face_key = ("day", level) if day and mood == "happy" else (mood, level)
    face = _FACES.get((mood, level)) or _FACES.get(face_key) or "smug"
    if cover:
        face = rng.choice(["smug", "happy", "grin"]) if level < 3 else rng.choice(["grin", "laugh"])

    pack = 2 + (1 if level >= 2 else 0) + (1 if level >= 3 else 0)
    if _has(low, _PACK_WORDS):
        pack += 1
    if "pack" in low or "litter" in low:
        pack += 1
    pack = max(2, min(6, pack))
    owl_big = _has(low, _OWL_WORDS)
    husky_glow = _has(low, _HUSKY_WORDS)

    # Caption: covers carry the song title in the bottom band.
    if cover:
        caption = title
        caption_key = "cover"
    else:
        if sleep_scene:
            key = "sleep"
        elif cat_scene:
            key = "cat"
        elif day and mood in ("day", "happy", "calm"):
            key = "day"
        else:
            key = mood if mood in _CAPTIONS else ("happy" if level >= 2 else "calm")
        pool = list(_CAPTIONS.get(key) or _CAPTIONS["happy"])
        if level >= 3 and key in ("happy", "wild"):
            pool = _CAPTIONS["wild"] + pool[:2]
        caption = pool[rng.randrange(len(pool))]
        caption_key = key
    scene_name = "day" if day else "night"
    if cat_scene:
        scene_name += " cat"
    elif sleep_scene:
        scene_name += " last call"
    elif day:
        scene_name += " sauna"
    else:
        scene_name += " sauna"
    out = {
        "low": low, "cat": cat_scene, "sleep": sleep_scene, "day": day,
        "mood": mood, "level": level, "face": face, "caption": caption,
        "caption_key": caption_key, "pack": pack, "owl_big": owl_big,
        "husky_glow": husky_glow, "cover": bool(cover),
        "scene_name": scene_name,
    }
    import art_variety
    return art_variety.extend_plan(out, prompt, title, seed, cover)


# ---------------------------------------------------------------------------
# Sky, sun, moon, stars, forest and ground
# ---------------------------------------------------------------------------

def _gradient(G: Grid, colors, y0d, y1d) -> None:
    L = G.L
    a, b = max(0, G.n(y0d)), min(L, G.n(y1d))
    if b <= a:
        return
    arr = G.array()
    cols = [np.array(c, float) for c in colors]
    steps = len(cols) - 1
    bayer = np.array(_BAYER, float) / 16.0
    xs = np.arange(L) % 4
    for y in range(a, b):
        t = (y - a) / max(1, b - a - 1)
        seg = min(steps - 1, int(t * steps))
        local = (t * steps) - seg
        c = cols[seg] + (cols[seg + 1] - cols[seg]) * local
        q = c / 12.0
        base = np.floor(q)
        fr = float((q - base).mean())
        thr = bayer[y % 4, xs]
        pick = (fr > thr).astype(float)[:, None]
        rgb = (base[None, :] + pick) * 12.0
        arr[y, :, :] = np.clip(rgb, 0, 255).astype(np.uint8)
    G.set_array(arr)


def _dither_ring(G: Grid, cx, cy, r0, r1, color, step=2.0, density=0.8, rng=None) -> None:
    x = cx - r1
    while x <= cx + r1:
        y = cy - r1
        while y <= cy + r1:
            d2 = (x - cx) ** 2 + (y - cy) ** 2
            if r0 * r0 <= d2 <= r1 * r1:
                checker = (int(x // step) + int(y // step)) % 2 == 0
                if checker and (rng is None or rng.random() < density):
                    G.rect(x, y, x + step - 1, y + step - 1, color)
            y += step
        x += step


def _stars(G: Grid, pal: dict, rng: random.Random, horizon=170, count=90) -> None:
    for _ in range(count):
        x, y = rng.uniform(2, 298), rng.uniform(2, horizon)
        col = rng.choice(pal["stars"])
        G.px(x, y, col)
        if rng.random() < 0.10:
            G.px(x - 1.4, y, col)
            G.px(x + 1.4, y, col)
            G.px(x, y - 1.4, col)
            G.px(x, y + 1.4, col)
        if rng.random() < 0.25:
            G.px(x + 1.2, y + 1.2, _mix(col, pal["sky"][0], 0.45))
    # a little shooting star with an arrow head, like the old covers
    sx, sy = rng.uniform(46, 62), rng.uniform(50, 70)
    for i in range(16):
        f = i / 15.0
        G.rect(sx + f * 36, sy - f * 20, sx + f * 36 + 1.4, sy - f * 20 + 1.4,
               _mix(C["cream"], pal["sky"][2], 0.2 + 0.75 * (1 - f)))
    ax, ay = sx + 38, sy - 21
    G.line([(ax - 9, ay - 1), (ax, ay), (ax - 2, ay - 9)], C["cream"], width=1.8)


def _face(G: Grid, pal: dict, cx, cy, r, face: str) -> None:
    fc = pal["moon_face"]
    light = pal["moon_light"]
    ex1, ex2, ey = cx - 7.5, cx + 7.5, cy - 3.0
    if face == "smug":
        for ex in (ex1, ex2):
            G.rect(ex - 3.2, ey - 1.4, ex + 3.2, ey + 0.6, fc)
            G.rect(ex - 0.8, ey + 0.4, ex + 0.6, ey + 2.0, fc)
            G.rect(ex - 4.0, ey - 3.4, ex + 4.0, ey - 2.4, fc)
        G.line([(cx - 6.5, cy + 6), (cx - 3, cy + 8.6), (cx, cy + 9.4),
                (cx + 3, cy + 8.6), (cx + 6.5, cy + 6)], fc, width=1.8)
        G.rect(cx - 1.6, cy + 9.4, cx + 1.6, cy + 10.6, fc)
    elif face == "happy":
        for ex in (ex1, ex2):
            G.disc(ex, ey + 0.5, 2.6, fc)
            G.rect(ex - 1.6, ey - 1.6, ex - 0.4, ey - 0.4, light)
        G.line([(cx - 6.5, cy + 5), (cx - 3, cy + 8.5), (cx, cy + 9.4),
                (cx + 3, cy + 8.5), (cx + 6.5, cy + 5)], fc, width=1.9)
    elif face == "laugh":
        for ex in (ex1, ex2):
            G.line([(ex - 3.4, ey + 1.4), (ex, ey - 2.2), (ex + 3.4, ey + 1.4)],
                   fc, width=1.9)
        G.ellipse(cx - 6.6, cy + 3.6, cx + 6.6, cy + 13.0, fc)
        G.ellipse(cx - 4.2, cy + 9.0, cx + 4.2, cy + 12.8, pal["moon_shade"])
        G.rect(cx - 4.2, cy + 4.4, cx + 4.2, cy + 6.0, light)
    elif face == "grin":
        for ex in (ex1, ex2):
            G.rect(ex - 3.2, ey - 1.2, ex + 3.2, ey + 1.0, fc)
            G.rect(ex - 0.8, ey - 2.6, ex + 0.8, ey - 1.0, fc)
        G.ellipse(cx - 8.2, cy + 4.0, cx + 8.2, cy + 11.4, fc)
        G.rect(cx - 6.4, cy + 4.6, cx + 6.4, cy + 7.0, light)
        for gx in (-3.2, 0.0, 3.2):
            G.rect(cx + gx - 0.5, cy + 5.0, cx + gx + 0.5, cy + 7.2, fc)
        G.ellipse(cx - 2.6, cy + 9.6, cx + 2.6, cy + 11.6, pal["moon_shade"])
    elif face == "sleepy":
        for ex in (ex1, ex2):
            G.line([(ex - 3.4, ey - 1.2), (ex - 1.6, ey + 1.4), (ex, ey + 2.0),
                    (ex + 1.6, ey + 1.4), (ex + 3.4, ey - 1.2)], fc, width=1.8)
        G.line([(cx - 4.4, cy + 6.4), (cx, cy + 8.0), (cx + 4.4, cy + 6.4)],
               fc, width=1.8)
    elif face == "wink":
        G.line([(ex1 - 3.4, ey + 1.4), (ex1, ey - 2.2), (ex1 + 3.4, ey + 1.4)],
               fc, width=1.9)
        G.disc(ex2, ey + 0.4, 2.6, fc)
        G.rect(ex2 - 1.6, ey - 1.8, ex2 - 0.4, ey - 0.6, light)
        G.line([(cx - 6.0, cy + 5.4), (cx - 2.6, cy + 8.4), (cx, cy + 9.0),
                (cx + 2.6, cy + 8.4), (cx + 6.0, cy + 5.4)], fc, width=1.9)
        G.rect(cx - 1.4, cy + 9.4, cx + 1.4, cy + 11.0, pal["moon_shade"])
    elif face == "sad":
        for ex in (ex1, ex2):
            G.disc(ex, ey + 1.0, 2.4, fc)
            G.rect(ex - 2.4, ey - 2.6, ex + 2.4, ey - 1.6, fc)
        G.line([(cx - 4.4, cy + 9.0), (cx, cy + 6.4), (cx + 4.4, cy + 9.0)],
               fc, width=1.8)
    else:  # love
        for ex in (ex1, ex2):
            G.rect(ex - 2.6, ey - 2.2, ex - 0.6, ey - 0.2, fc)
            G.rect(ex + 0.6, ey - 2.2, ex + 2.6, ey - 0.2, fc)
            G.rect(ex - 2.0, ey + 0.2, ex + 2.0, ey + 1.4, fc)
            G.rect(ex - 0.8, ey + 1.8, ex + 0.8, ey + 2.8, fc)
        G.line([(cx - 5.6, cy + 5.6), (cx - 2.4, cy + 8.4), (cx, cy + 9.0),
                (cx + 2.4, cy + 8.4), (cx + 5.6, cy + 5.6)], fc, width=1.9)
    # small cheek blush marks
    G.rect(cx - 13.0, cy + 3.0, cx - 11.0, cy + 4.6, pal["moon_shade"])
    G.rect(cx + 11.0, cy + 3.0, cx + 13.0, cy + 4.6, pal["moon_shade"])


def _moon(G: Grid, pal: dict, rng: random.Random, face: str, cx=248.0, cy=76.0, r=21.0) -> None:
    _dither_ring(G, cx, cy, r + 1, r + 11, pal["moon_glow2"], step=2.4, density=0.75, rng=rng)
    _dither_ring(G, cx, cy, r + 0.5, r + 5, pal["moon_glow"], step=1.8, density=0.85, rng=rng)
    G.disc(cx, cy, r, pal["moon_shade"])
    G.disc(cx - 1.2, cy - 1.4, r - 1.0, pal["moon"])
    # shaded lower-right crescent
    x = cx - r
    while x <= cx + r:
        y = cy - r
        while y <= cy + r:
            dx, dy = x - cx, y - cy
            if dx * dx + dy * dy <= (r - 0.6) ** 2 and (dx * 0.45 + dy) > r * 0.42:
                G.rect(x, y, x + 1, y + 1, pal["moon_shade"])
            y += 1.5
        x += 1.5
    # craters
    for ox, oy, cr in ((-10, 2, 2.6), (-4, -12, 2.2), (7, 9, 3.0), (10, -6, 2.0),
                       (-12, -7, 1.8), (2, 14, 1.7), (13, 3, 1.6)):
        G.disc(cx + ox * r / 21.0, cy + oy * r / 21.0, cr * r / 21.0, pal["moon_crater"])
    # soft top-left highlight arc
    for a in range(200, 300, 8):
        rad = math.radians(a)
        G.disc(cx + math.cos(rad) * (r - 3.4), cy + math.sin(rad) * (r - 3.4), 1.2,
               pal["moon_light"])
    _face(G, pal, cx, cy + 0.5, r, face)
    # cloud strips across and beside the moon
    cloud, chi = pal["cloud"], pal["cloud_hi"]
    for (x0, x1, y0, h, col, hi) in (
            (cx - 6, 306, cy + 14, 5.2, cloud, chi),
            (cx + 12, 306, cy + 23, 4.2, cloud, chi),
            (cx - 34, cx - 18, cy - 2, 4.4, cloud, chi)):
        G.rect(x0 + 2, y0 + 1, x1, y0 + h, col)
        G.rect(x0 + 6, y0, x1, y0 + h - 2.6, col)
        G.rect(x0 + 4, y0, x1 - 4, y0 + 1.2, hi)
        G.rect(x0, y0 + 2.2, x0 + 6, y0 + h, col)


def _sun(G: Grid, pal: dict, rng: random.Random, face: str, cx=248.0, cy=74.0, r=20.0) -> None:
    _dither_ring(G, cx, cy, r + 1, r + 16, pal["moon_glow2"], step=2.4, density=0.7, rng=rng)
    _dither_ring(G, cx, cy, r + 1, r + 9, pal["moon_glow"], step=1.8, density=0.8, rng=rng)
    # rays
    for i in range(16):
        ang = i * math.pi / 8 + 0.12
        long_ray = i % 2 == 0
        r0 = r + 3
        r1 = r + (12 if long_ray else 7.5)
        x0, y0 = cx + math.cos(ang) * r0, cy + math.sin(ang) * r0
        x1, y1 = cx + math.cos(ang) * r1, cy + math.sin(ang) * r1
        G.line([(x0, y0), (x1, y1)], pal["moon_shade"] if long_ray else pal["moon_deep"],
               width=3.2 if long_ray else 2.4)
        if long_ray:
            G.line([(x0, y0 - 0.6), (x1, y1 - 0.6)], pal["moon"], width=1.4)
    G.disc(cx, cy, r, pal["moon_shade"])
    G.disc(cx - 0.8, cy - 0.8, r - 1.0, pal["moon"])
    G.ellipse(cx - r + 5, cy - r + 4, cx + r - 8, cy + r - 10, pal["moon_light"])
    for ox, oy, cr in ((-9, 5, 2.4), (8, -8, 2.2), (10, 8, 2.0)):
        G.disc(cx + ox, cy + oy, cr, pal["moon_crater"])
    _face(G, pal, cx, cy + 0.5, r, face)
    # puffy day clouds
    for (x0, x1, y0, h) in ((cx - 12, 306, cy + 15, 6.0), (196, 236, 60, 5.2),
                            (14, 62, 62, 5.6), (120, 168, 82, 4.6)):
        col, hi = pal["cloud"], pal["cloud_hi"]
        G.ellipse(x0 + 4, y0 + 1, x1, y0 + h + 2, col)
        G.ellipse(x0, y0 + 2, x0 + 16, y0 + h, col)
        G.ellipse(x1 - 16, y0 + 1, x1, y0 + h - 1, col)
        G.ellipse(x0 + 8, y0 - 1, x1 - 8, y0 + h - 2, col)
        G.rect(x0 + 6, y0 + h + 1, x1 - 4, y0 + h + 2.4, hi)
        G.rect(x0 + 12, y0, x1 - 18, y0 + 1.0, hi)


def _pine(G: Grid, cx, base, h, w, color, hi=None, trunk=None) -> None:
    for i in range(3):
        yt = base - h * (1.0 - 0.28 * i)
        yb = base - h * (0.62 - 0.28 * i)
        half = w * (0.30 + 0.24 * i)
        G.poly([(cx, yt), (cx - half, yb), (cx + half, yb)], fill=color)
        if hi and i == 2:
            for k in range(3):
                t = 0.24 + 0.2 * k
                px = cx - half * t * 0.82
                py = yt + (yb - yt) * t
                G.rect(px, py, px + 1.4, py + 1.8, hi)
        if hi and i == 1:
            G.rect(cx - half * 0.42, yt + (yb - yt) * 0.55,
                   cx - half * 0.42 + 1.4, yt + (yb - yt) * 0.55 + 1.8, hi)
    if trunk:
        G.rect(cx - 1.3, base - h * 0.08, cx + 1.3, base + 1.5, trunk)


def _forest(G: Grid, pal: dict, rng: random.Random, horizon=190) -> None:
    # far layer
    x = -6.0
    while x < 312:
        h = rng.uniform(22, 38)
        _pine(G, x, horizon - 1 + rng.uniform(-2, 2), h, h * 0.62, pal["pine_far"])
        x += rng.uniform(5, 12)
    # mid layer
    x = -8.0
    while x < 312:
        h = rng.uniform(32, 52)
        _pine(G, x, horizon + 8 + rng.uniform(-2, 2), h, h * 0.56, pal["pine_mid"],
              hi=pal["pine_hi"] if rng.random() < 0.3 else None)
        x += rng.uniform(8, 17)
    # near background layer
    x = -10.0
    while x < 314:
        h = rng.uniform(40, 62)
        _pine(G, x, horizon + 20 + rng.uniform(-3, 3), h, h * 0.55, pal["pine_near"],
              hi=pal["pine_hi"] if rng.random() < 0.35 else None)
        x += rng.uniform(13, 25)


def _front_pines(G: Grid, pal: dict, rng: random.Random) -> None:
    col, hi, trunk = pal["pine_front"], pal["pine_hi"], pal["trunk"]
    for cx, h, w, base in ((-4, 156, 92, 288), (12, 112, 68, 280),
                           (306, 148, 88, 290), (292, 104, 62, 274)):
        _pine(G, cx, base, h, w, col, hi=hi, trunk=trunk)
        for k in range(7):
            px = cx - w * 0.33 + rng.uniform(-6, 6)
            py = base - h * rng.uniform(0.16, 0.86)
            G.rect(px, py, px + 2.2, py + 2.2, hi)


def _ground(G: Grid, pal: dict, rng: random.Random) -> None:
    _gradient(G, pal["ground"], 181, GRID)
    # misty dithered seam between forest and grass
    haze = pal["haze"]
    for x in range(0, 300, 3):
        for k in range(3):
            if (x // 3 + k) % 2 == 0:
                G.rect(x + rng.uniform(0, 1.5), 182 + k * 2.2 + rng.uniform(-0.8, 0.8),
                       x + 2.2, 183.2 + k * 2.2, haze if k == 0 else _mix(haze, pal["ground"][0], 0.5))
    # dirt path from the cabin step into the yard
    path = C["path"]
    G.poly([(84, 238), (110, 238), (176, 284), (50, 284)], fill=path[1])
    G.poly([(89, 238), (105, 238), (150, 284), (76, 284)], fill=path[0])
    G.poly([(95, 238), (102, 238), (122, 284), (98, 284)], fill=_mix(path[0], path[1], 0.45))
    for _ in range(26):
        y = rng.uniform(244, 282)
        t = (y - 238) / 46.0
        xa, xb = 88 - 36 * t, 104 + 66 * t
        x = rng.uniform(xa, xb)
        w = rng.uniform(2, 7)
        G.rect(x, y, x + w, y + 1.2, path[0] if rng.random() < 0.5 else path[2])
    for _ in range(10):
        y = rng.uniform(248, 282)
        x = rng.uniform(64 + (y - 248) * 0.8, 150 + (y - 248) * 0.5)
        G.rect(x, y, x + 2.2, y + 1.6, C["pebble"] if rng.random() < 0.6 else C["pebble_dark"])
    # grass tufts and dots
    for _ in range(130):
        x, y = rng.uniform(2, 298), rng.uniform(190, 283)
        if 56 + (y - 238) * 1.3 < x < 168 + (y - 238) * 0.9 and y > 238:
            continue
        c = pal["grass_hi"] if rng.random() < 0.5 else pal["grass_dark"]
        G.rect(x, y, x + 1.4, y + 1.4, c)
        if rng.random() < 0.28:
            G.rect(x - 1.6, y + 1.4, x - 0.4, y + 0.4, c)
            G.rect(x + 1.6, y + 1.4, x + 2.8, y + 0.4, c)
    # soft dark grass under the cabin and pile
    G.ellipse(10, 232, 130, 246, pal["grass_dark"])
    G.ellipse(214, 270, 302, 286, pal["grass_dark"])


# ---------------------------------------------------------------------------
# Props: bottles, cans, puddles, foam, bubbles, notes, hats, sparkles
# ---------------------------------------------------------------------------

def draw_bottle(G: Grid, x, base_y, h=17.0, tone="brown", lie=False) -> None:
    base, hi, dark = _tone(tone)
    if lie:
        w = 5.0
        if rng_flip(x, base_y):
            x = x - h
        G.rect(x + 4, base_y - w, x + h, base_y, base)
        G.rect(x + 4, base_y - w, x + h - 1, base_y - w + 1.2, hi)
        G.rect(x + 4, base_y - 1.6, x + h, base_y, dark)
        G.rect(x + h - 5, base_y - w + 0.4, x + h - 1, base_y - 0.6, C["label"])
        G.rect(x, base_y - w + 1.2, x + 4, base_y - 1.2, base)
        G.rect(x - 2.4, base_y - w + 1.4, x, base_y - 1.4, C["cap"])
        G.rect(x + 6, base_y - w + 2.4, x + 8.4, base_y - 2.4, _mix(hi, C["label"], 0.35))
        return
    w = 5.2
    x0 = x
    top = base_y - h
    G.rect(x0 + 0.8, top + 2.2, x0 + w - 0.8, top + 5.6, base)       # neck
    G.rect(x0 + 0.8, top + 2.2, x0 + 1.8, top + 5.4, hi)
    G.rect(x0 + 0.4, top, x0 + w - 0.4, top + 2.4, C["cap"])           # cap
    G.rect(x0, top + 5.2, x0 + w, base_y, base)                         # body
    G.rect(x0, top + 5.6, x0 + w - 0.4, top + 8.0, base)                # shoulder
    G.rect(x0 + 0.8, top + 5.6, x0 + 1.8, base_y - 0.8, hi)
    G.rect(x0 + w - 1.2, top + 6.2, x0 + w, base_y, dark)
    G.rect(x0 + 0.2, base_y - 6.2, x0 + w - 0.2, base_y - 2.0, C["label"])
    G.rect(x0 + 1.0, base_y - 5.2, x0 + w - 1.0, base_y - 3.8,
           (176, 62, 62) if (int(x0) + int(base_y)) % 2 else (64, 112, 168))
    G.rect(x0, base_y - 0.8, x0 + w, base_y + 0.4, dark)


def rng_flip(x, y) -> bool:
    return (int(x * 7 + y * 13) % 2) == 0


def draw_can(G: Grid, x, base_y, tone="can_green", lie=False, h=9.0) -> None:
    base, hi, dark = _tone(tone)
    w = 5.2
    if lie:
        if rng_flip(x, base_y):
            x = x - h
        G.rect(x + 1, base_y - w, x + h, base_y, base)
        G.rect(x + 1, base_y - w, x + h - 1, base_y - w + 1.2, hi)
        G.rect(x + 1, base_y - 1.6, x + h, base_y, dark)
        G.rect(x + 2.4, base_y - w + 1.4, x + 4.4, base_y - 1.4, C["label"])
        G.rect(x, base_y - w + 0.8, x + 1.2, base_y - 0.8, C["sin"])
        return
    top = base_y - h
    G.rect(x, top, x + w, top + 1.4, C["sin"])
    G.rect(x, top + 1.2, x + w, base_y, base)
    G.rect(x + 0.6, top + 1.4, x + 1.6, base_y - 0.6, hi)
    G.rect(x + w - 1.2, top + 1.6, x + w, base_y, dark)
    G.rect(x + 0.4, top + 3.4, x + w - 0.4, top + 5.8, C["label"])
    G.rect(x + 1.6, top + 4.0, x + 3.4, top + 5.2, base if tone != "can_green" else (44, 122, 62))
    G.rect(x, base_y - 0.8, x + w, base_y + 0.4, dark)


def draw_puddle(G: Grid, cx, cy, rx, ry, rng, foam=True) -> None:
    G.ellipse(cx - rx - 1, cy - ry - 0.6, cx + rx + 1, cy + ry + 0.8, C["spill_dark"])
    G.ellipse(cx - rx, cy - ry, cx + rx, cy + ry, C["spill"])
    G.ellipse(cx - rx * 0.72, cy - ry * 0.7, cx + rx * 0.4, cy + ry * 0.2, C["spill_hi"])
    for _ in range(max(2, int(rx * 0.6))):
        a = rng.uniform(0, math.tau)
        rr = rng.uniform(0.15, 0.8)
        px, py = cx + math.cos(a) * rx * rr, cy + math.sin(a) * ry * rr
        G.rect(px, py, px + 1.6, py + 1.0, C["cream"])
    if foam:
        draw_foam(G, cx - rx * 0.4, cy + ry * 0.2, max(2.2, rx * 0.22), rng)
        draw_foam(G, cx + rx * 0.45, cy - ry * 0.1, max(1.8, rx * 0.16), rng)


def draw_foam(G: Grid, cx, cy, r, rng, spread=1.5) -> None:
    blobs = []
    for i in range(5):
        a = rng.uniform(0, math.tau)
        d = rng.uniform(0, r * spread)
        blobs.append((cx + math.cos(a) * d, cy + math.sin(a) * d * 0.7,
                      r * rng.uniform(0.55, 1.0)))
    for bx, by, br in blobs:
        G.disc(bx, by + br * 0.25, br, C["foam_shade"])
    for bx, by, br in blobs:
        G.disc(bx, by, br * 0.86, C["foam"])
    for bx, by, br in blobs[:3]:
        G.rect(bx - br * 0.35, by - br * 0.45, bx, by - br * 0.1, (255, 255, 250))
    for _ in range(2):
        G.rect(cx + rng.uniform(-r, r) * 1.6, cy - rng.uniform(0.8, 1.8) * r, 
               cx + rng.uniform(-r, r) * 1.6 + 1.5, cy + rng.uniform(-1.2, 1.2) * r, C["foam"])


def draw_sparkle(G: Grid, x, y, size, color) -> None:
    G.rect(x - size, y - 0.7, x + size, y + 0.7, color)
    G.rect(x - 0.7, y - size, x + 0.7, y + size, color)
    G.rect(x - 1.0, y - 1.0, x + 1.0, y + 1.0, color)


def draw_note(G: Grid, x, y, color, scale=1.0) -> None:
    G.ellipse(x, y, x + 6 * scale, y + 4.6 * scale, color)
    G.rect(x + 4.4 * scale, y - 9 * scale, x + 5.8 * scale, y + 1.8 * scale, color)
    G.rect(x + 4.4 * scale, y - 9 * scale, x + 10 * scale, y - 6.4 * scale, color)
    G.rect(x + 8.6 * scale, y - 7.0 * scale, x + 10 * scale, y - 3.0 * scale, color)


def draw_hat(G: Grid, cx, base_y, rng) -> None:
    cols = [C["hat_r"], C["hat_b"], C["hat_g"], C["hat_y"], C["hat_p"]]
    c1, c2 = rng.choice(cols), rng.choice(cols)
    if c1 == c2:
        c2 = C["hat_y"] if c1 != C["hat_y"] else C["hat_b"]
    for i in range(12):
        half = 5.0 * (1 - i / 12.0) + 0.3
        col = c1 if (i // 3) % 2 == 0 else c2
        G.rect(cx - half, base_y - i - 1, cx + half, base_y - i, col)
    G.disc(cx, base_y - 13, 2.2, C["cream"])
    G.rect(cx - 5, base_y - 1, cx + 5, base_y + 0.6, C["bubble_line"])


def draw_bubble(G: Grid, text: str, x, y, target, rng=None, tail=True) -> None:
    """Comic speech bubble: cream box, dark pixel border, dark text and a tail."""
    text = str(text).upper()
    cl = _cell(G, 1)
    tw = _text_w(text, cl, 1)
    pad_x, pad_y = G.n(4.0), G.n(3.4)
    w = tw + pad_x * 2
    h = 7 * cl + pad_y * 2
    cx, cy = G.n(x), G.n(y)
    x0, y0 = cx - w // 2, cy - h // 2
    x1, y1 = x0 + w, y0 + h
    if tail:
        tx, ty = G.n(target[0]), G.n(target[1])
        bx = cx + (w // 4 if tx >= cx else -w // 4)
        by = y1 - 1
        steps = max(2, int(max(abs(tx - bx), abs(ty - by)) / 2))
        for i in range(steps + 1):
            f = i / steps
            px = bx + (tx - bx) * f
            py = by + (ty - by) * f
            G.d.rectangle((int(px) - 1, int(py) - 1, int(px) + 2, int(py) + 2),
                          fill=C["bubble_line"])
            G.d.rectangle((int(px), int(py), int(px) + 1, int(py) + 1), fill=C["bubble"])
    G.d.rectangle((x0, y0, x1, y1), fill=C["bubble_line"])
    G.d.rectangle((x0 + 1, y0 + 1, x1 - 1, y1 - 1), fill=C["bubble"])
    draw_text(G, text, x, (y0 + pad_y) / G.k, cl, C["bubble_line"], align="center",
              spacing=1)


def draw_zzz(G: Grid, x, y, color=C["cream"], n=3) -> None:
    for i in range(n):
        cl = _cell(G, 1 + (i // 2))
        draw_text(G, "Z", x + i * 6.5, y - i * 6.0, cl, color,
                  shadow=C["shadow"], align="center", spacing=1)


# ---------------------------------------------------------------------------
# Scene objects: cabin, boombox, log pile, stump
# ---------------------------------------------------------------------------

def _log_end(G: Grid, cx, cy, r) -> None:
    G.disc(cx, cy, r + 1.0, C["bark_dark"])
    G.disc(cx, cy, r, C["log_end"])
    G.disc_o(cx, cy, r * 0.66, C["log_end"], C["log_ring"], width=1)
    G.rect(cx - r * 0.2, cy - r * 0.25, cx + r * 0.25, cy + r * 0.2, C["log_hi"])
    G.rect(cx - r * 0.55, cy - r * 0.15, cx - r * 0.35, cy + r * 0.1, C["log_hi"])


def _side_log(G: Grid, x0, y0, x1, y1) -> None:
    G.rect(x0, y0, x1, y1, C["bark"])
    G.rect(x0, y0, x1, y0 + 1.6, _mix(C["bark"], C["log_end"], 0.35))
    G.rect(x0, y1 - 1.4, x1, y1, C["bark_dark"])
    for k in range(2):
        px = x0 + (x1 - x0) * (0.3 + 0.35 * k)
        G.rect(px, y0 + 1.8, px + 2.0, y0 + 3.4, C["bark_dark"])


def _cabin(G: Grid, pal: dict, rng: random.Random, cat_scene=False, day=False) -> None:
    # chimney behind the roof
    G.rect(90, 110, 104, 156, C["brick"])
    for k in range(5):
        y = 116 + k * 8
        G.rect(90, y, 104, y + 1.2, C["brick_dark"])
        for bx in (92, 98):
            G.rect(bx + (k % 2) * 2, y + 2, bx + (k % 2) * 2 + 3, y + 5, C["brick_hi"])
    G.rect(87, 107, 107, 112, C["roof_dark"])
    G.rect(88, 107, 106, 109, C["roof_light"])
    # smoke puffs drifting up-left
    for i in range(9):
        f = i / 8.0
        sx = 97 - 36 * f + rng.uniform(-2.5, 2.5)
        sy = 102 - 54 * f
        r = 3.0 + 5.2 * f
        smoke_a, smoke_b = ((228, 234, 242), (158, 172, 190)) if day else ((118, 94, 124), (60, 46, 76))
        col = _mix(smoke_a, smoke_b, f)
        G.disc(sx, sy + r * 0.3, r, _mix(col, C["shadow"], 0.35))
        G.disc(sx, sy, r * 0.9, col)
        G.disc(sx - r * 0.25, sy - r * 0.25, r * 0.45, _mix(col, C["cream"], 0.28))

    # walls
    G.rect(28, 166, 112, 236, C["wood"])
    for y in range(170, 236, 6):
        G.rect(29, y, 111, y + 1.0, C["plank"])
        for k in range(6):
            px = 34 + k * 13 + (y // 6 % 2) * 4
            if px < 108:
                G.rect(px, y + 2.2, px + 6, y + 3.4, C["wood_light"] if rng.random() < 0.6 else C["wood_dark"])
    G.rect(28, 166, 33, 236, C["wood_dark"])
    G.rect(107, 166, 112, 236, C["wood_dark"])
    G.rect(31, 168, 33, 236, C["wood_light"])
    # stone foundation
    G.rect(26, 232, 114, 241, C["stone_dark"])
    for k in range(9):
        sx = 27 + k * 10
        G.rect(sx, 233 + (k % 2), sx + 8, 239, C["stone"])
        G.rect(sx + 1, 233 + (k % 2), sx + 7, 234 + (k % 2), _mix(C["stone"], C["cream"], 0.22))

    # roof: gable with thick slab, shingles and moss
    G.poly([(6, 172), (69, 128), (132, 172), (126, 182), (69, 152), (12, 182)],
           fill=C["roof_dark"])
    G.poly([(8, 170), (69, 129), (131, 171), (126, 176), (69, 147), (13, 176)],
           fill=C["roof"])
    G.poly([(69, 129), (131, 171), (126, 176), (69, 147)], fill=_mix(C["roof"], C["roof_light"], 0.5))
    G.line([(8, 170), (69, 129), (131, 171)], C["roof_light"], width=1.6)
    G.line([(12, 182), (69, 152), (126, 182)], C["roof_dark"], width=1.8)
    # shingle rows
    for row in range(5):
        yl = 170 + row * 3.0
        yr = 171 + row * 3.0
        for k in range(9):
            t = (k + 0.5 + (row % 2) * 0.5) / 9.0
            lx = 13 + (69 - 13) * (1 - t * 0.72)
            ly = 176 + (147 - 176) * (1 - (1 - t) * 0.9)
            G.rect(69 - 56 * (1 - t), 148 + row * 3.4 + (1 - t) * 21,
                   69 - 56 * (1 - t) + 5, 149.4 + row * 3.4 + (1 - t) * 21, C["roof_light"])
    # moss patches on the left slope
    for (mx, my, mw) in ((28, 158, 10), (36, 163, 12), (58, 142, 9), (48, 150, 8)):
        G.ellipse(mx, my, mx + mw, my + 3.4, C["moss"])
        G.ellipse(mx + 1.5, my, mx + mw * 0.6, my + 1.5, C["moss_hi"])
    # shingle texture dots
    for _ in range(30):
        t = rng.random()
        lx = 16 + 52 * t
        rx = 126 - 52 * t
        y = 146 + 28 * (1 - t * 0.4) + rng.uniform(-3, 3)
        if rng.random() < 0.5:
            G.rect(lx, y, lx + 2.2, y + 1.0, C["roof_light"])
        else:
            G.rect(rx - 2.2, y, rx, y + 1.0, C["roof_dark"])
    if cat_scene:
        # broken roof planks and a dark hole under the cat
        G.poly([(54, 142), (72, 136), (92, 144), (86, 154), (66, 150), (56, 152)],
               fill=C["roof_dark"])
        for sx, sy, ex, ey in ((50, 138, 62, 136), (88, 138, 98, 134),
                               (96, 150, 108, 156)):
            G.line([(sx, sy), (ex, ey)], C["wood_light"], width=2.0)

    # glowing window
    G.rect(38, 174, 68, 206, C["frame"])
    G.rect(40, 176, 66, 204, C["deep"])
    G.rect(42, 178, 64, 202, C["window"])
    G.rect(44, 180, 62, 198, C["bright"])
    G.rect(52, 178, 54, 202, C["plank"])
    G.rect(42, 189, 64, 191, C["plank"])
    # tiny bottle silhouette in the window
    G.rect(57, 183, 60, 188, C["wood_dark"])
    G.rect(58, 181, 59, 183, C["wood_dark"])
    # window light spill on the wall and ground
    for i in range(10):
        G.rect(36 - i * 0.6, 176 + i * 2.4, 39 - i * 0.5, 178 + i * 2.4,
               _mix(C["window"], C["wood"], 0.45 + i * 0.05))
    # door with the up arrow sign
    G.rect(82, 172, 106, 236, C["wood_dark"])
    G.rect(84, 174, 104, 234, _mix(C["wood"], C["wood_dark"], 0.5))
    for px in (88, 95, 101):
        G.rect(px, 175, px + 1.0, 234, C["plank"])
    G.rect(86, 176, 102, 180, C["wood_light"])
    # up arrow
    G.rect(92, 190, 95, 208, C["cream"])
    G.poly([(93.5, 182), (87, 193), (100, 193)], fill=C["cream"])
    G.disc(101, 206, 1.6, C["cap"])
    # step / porch
    G.rect(79, 234, 109, 241, C["wood_light"])
    G.rect(79, 238, 109, 241, C["wood_dark"])
    G.rect(82, 234, 106, 236, _mix(C["wood"], C["wood_light"], 0.5))

    # left log stack beside the cabin
    for row in range(3):
        y = 222 + row * 7.0
        for k in range(2):
            cx = 18 + k * 7.0 + (row % 2) * 2.5
            _log_end(G, cx, y, 4.2)


def _boombox(G: Grid, rng: random.Random, level: int) -> None:
    # handle
    G.rect(120, 196, 146, 204, C["boombox_dark"])
    G.rect(122, 194, 144, 197, C["boombox_dark"])
    G.rect(122, 198, 144, 201, C["boombox"])
    # antenna
    G.line([(150, 204), (163, 180)], C["boombox_dark"], width=1.4)
    G.disc(163, 180, 1.6, C["led_cyan"])
    # body
    G.rect(110, 203, 156, 231, C["boombox_dark"])
    G.rect(112, 204, 154, 229, C["boombox"])
    G.rect(113, 204, 153, 207, C["boombox_hi"])
    G.rect(112, 226, 154, 229, C["boombox_dark"])
    # speakers
    for scx in (121, 145):
        G.disc(scx, 217, 8.2, C["boombox_dark"])
        G.disc(scx, 217, 7.0, C["boombox_hi"])
        G.disc(scx, 217, 5.2, C["speaker"])
        G.disc(scx, 217, 2.0, C["boombox_hi"])
    # cassette panel and buttons
    G.rect(130, 210, 137, 219, C["boombox_dark"])
    G.rect(131, 211, 136, 217, C["boombox_hi"])
    G.rect(131.6, 212, 135.4, 216, C["speaker"])
    for i, col in enumerate((C["led_orange"], C["led_cyan"], C["led_red"], C["led_green"])):
        G.rect(130 + i * 2.0, 221, 131.4 + i * 2.0, 224, col)
    # feet
    G.rect(116, 231, 122, 233.4, C["boombox_dark"])
    G.rect(144, 231, 150, 233.4, C["boombox_dark"])
    if level >= 2:
        draw_foam(G, 118, 203, 2.6, rng)
        draw_foam(G, 150, 204, 2.0, rng)
    if level >= 1:
        draw_bottle(G, 157, 232, h=19, tone="brown" if rng.random() < 0.5 else "green")


def _log_pile(G: Grid, rng: random.Random) -> None:
    # dark back mass
    G.rect(246, 248, 302, 283, C["bark_dark"])
    rows = ((277, (252, 262, 272, 282, 292, 301)),
            (267, (257, 267, 277, 287, 297)),
            (257, (262, 272, 282, 292, 301)),
            (249, (268, 278, 288, 298)))
    for y, xs in rows:
        for cx in xs:
            _log_end(G, cx, y, 5.2)
    # side bark strips on top edges
    _side_log(G, 255, 243, 288, 247)
    _side_log(G, 270, 240, 300, 244)
    for cx, y in ((254, 242), (268, 239), (284, 238)):
        _log_end(G, cx, y, 4.6)


def _stump(G: Grid) -> None:
    G.rect(219, 258, 239, 284, C["bark"])
    G.rect(219, 258, 222, 284, C["bark_dark"])
    G.rect(236, 258, 239, 284, C["bark_dark"])
    for k in range(4):
        G.rect(223 + k * 4, 262, 224.4 + k * 4, 280, C["bark_dark"])
    G.ellipse(217, 249, 241, 262, C["bark_dark"])
    G.ellipse(218, 250, 240, 260, C["log_end"])
    G.disc_o(229, 255, 5.5, C["log_end"], C["log_ring"], width=1.2)
    G.disc_o(229, 255, 2.2, C["log_end"], C["log_hi"], width=1.0)
    # roots
    G.rect(214, 280, 222, 284, C["bark"])
    G.rect(236, 280, 244, 284, C["bark"])


# ---------------------------------------------------------------------------
# Characters: husky, owl, puppy, cat
# ---------------------------------------------------------------------------

def _husky_head(G: Grid, hx, hy, level: int, mood_face: str, asleep=False) -> None:
    """Husky head centred near (hx, hy); snout points left."""
    white, hi, shade = C["husky"], C["husky_hi"], C["husky_shade"]
    deep = C["husky_deep"]
    # ears
    G.poly([(hx - 22, hy - 16), (hx - 16, hy - 40), (hx - 5, hy - 22)], fill=shade)
    G.poly([(hx - 20, hy - 18), (hx - 16, hy - 36), (hx - 8, hy - 22)], fill=white)
    G.poly([(hx - 18, hy - 20), (hx - 15, hy - 31), (hx - 11, hy - 22)], fill=C["ear_in"])
    G.poly([(hx + 2, hy - 22), (hx + 12, hy - 42), (hx + 20, hy - 18)], fill=shade)
    G.poly([(hx + 4, hy - 22), (hx + 12, hy - 38), (hx + 17, hy - 20)], fill=white)
    G.poly([(hx + 7, hy - 22), (hx + 12, hy - 32), (hx + 15, hy - 21)], fill=C["ear_in"])
    # skull
    G.ellipse(hx - 22, hy - 24, hx + 18, hy + 16, shade)
    G.ellipse(hx - 22, hy - 26, hx + 16, hy + 12, white)
    G.ellipse(hx - 16, hy - 24, hx + 6, hy - 4, hi)
    # cheek fluff on the right side
    for k in range(4):
        G.poly([(hx + 12 + k * 1.2, hy - 6 + k * 5), (hx + 22 + k * 2.0, hy - 1 + k * 5.6),
                (hx + 12, hy + 2 + k * 5)], fill=shade if k % 2 else white)
    # muzzle / snout pointing left
    G.ellipse(hx - 46, hy - 8, hx - 12, hy + 12, shade)
    G.ellipse(hx - 46, hy - 10, hx - 12, hy + 9, white)
    G.ellipse(hx - 42, hy - 8, hx - 22, hy + 2, hi)
    # nose
    G.ellipse(hx - 48, hy - 7, hx - 38, hy + 1, C["nose"])
    G.rect(hx - 45, hy - 6, hx - 42, hy - 4, (110, 110, 122))
    # mouth and expression
    if asleep:
        G.line([(hx - 38, hy + 4), (hx - 30, hy + 7), (hx - 22, hy + 5)], C["nose"], width=1.6)
    elif mood_face == "laugh":
        G.ellipse(hx - 42, hy + 1, hx - 20, hy + 15, C["nose"])
        G.ellipse(hx - 38, hy + 8, hx - 24, hy + 14, C["tongue"])
        G.rect(hx - 36, hy + 2, hx - 28, hy + 4, C["foam"])
        G.rect(hx - 26, hy + 2, hx - 22, hy + 4, C["foam"])
    elif mood_face == "grin":
        G.line([(hx - 40, hy + 3), (hx - 32, hy + 7), (hx - 24, hy + 6), (hx - 18, hy + 2)],
               C["nose"], width=1.8)
        G.rect(hx - 36, hy + 4, hx - 32, hy + 6, C["foam"])
        G.rect(hx - 29, hy + 6, hx - 25, hy + 7.4, C["foam"])
        G.ellipse(hx - 30, hy + 8, hx - 22, hy + 13, C["tongue"])
    else:
        G.line([(hx - 38, hy + 3), (hx - 31, hy + 6), (hx - 24, hy + 4)], C["nose"], width=1.7)
        G.rect(hx - 37, hy + 4.4, hx - 34, hy + 6.4, C["cream"])
        G.rect(hx - 28, hy + 5.4, hx - 25, hy + 7.0, C["cream"])
    # shaggy cheek and brow fur strokes
    for k in range(3):
        G.line([(hx - 16 + k * 6, hy - 20 - k), (hx - 12 + k * 6, hy - 17 - k)],
               shade, width=1.1)
    G.line([(hx - 24, hy - 8), (hx - 30, hy - 4)], shade, width=1.2)
    G.line([(hx - 22, hy - 2), (hx - 28, hy + 2)], shade, width=1.2)
    # eye
    ex, ey = hx - 18, hy - 12
    if asleep:
        G.line([(ex - 5, ey), (ex - 2, ey + 2.4), (ex + 1, ey + 2.0), (ex + 4, ey - 0.6)],
               C["nose"], width=1.7)
    elif mood_face in ("laugh",):
        G.line([(ex - 5, ey + 2), (ex, ey - 2.4), (ex + 5, ey + 2)], C["nose"], width=1.8)
    elif level >= 3:
        G.rect(ex - 4.4, ey - 3.4, ex + 4.0, ey + 2.6, C["eye"])
        G.rect(ex - 4.4, ey - 3.6, ex + 4.0, ey - 1.6, shade)
        G.rect(ex - 4.4, ey - 1.6, ex - 2.6, ey + 1.0, C["eye_hi"])
        G.rect(ex - 2.0, ey - 0.6, ex + 1.4, ey + 2.2, C["nose"])
    else:
        G.disc(ex, ey, 3.4, C["eye"])
        G.rect(ex - 2.6, ey - 2.6, ex - 1.0, ey - 1.0, C["eye_hi"])
        G.rect(ex - 1.2, ey - 1.0, ex + 1.0, ey + 1.6, C["nose"])
        G.line([(ex - 5, ey - 6), (ex + 4, ey - 7)], shade, width=1.6)


def _husky(G: Grid, cx, base_y, rng: random.Random, level: int, face: str,
           glow=False) -> None:
    white, hi, shade = C["husky"], C["husky_hi"], C["husky_shade"]
    deep = C["husky_deep"]

    def X(dx):
        return cx + dx

    def Y(dy):
        return base_y + dy

    # tail curled up behind
    for dx, dy, r, col in ((34, -58, 9, shade), (41, -66, 9, white), (45, -76, 8.6, white),
                           (45, -86, 8.2, white), (40, -94, 7.6, hi), (33, -97, 6.2, hi),
                           (28, -93, 4.6, shade)):
        G.disc(X(dx), Y(dy), r, col)
    G.disc(X(36), Y(-87), 5.0, shade)
    G.disc(X(30), Y(-94), 3.6, white)
    # far legs
    G.rect(X(-19), Y(-38), X(-8), Y(-4), shade)
    G.rect(X(-21), Y(-6), X(-6), Y(2), deep)
    G.rect(X(-21), Y(-1), X(-6), Y(2), shade)
    G.rect(X(22), Y(-40), X(32), Y(-4), shade)
    G.rect(X(21), Y(-6), X(35), Y(2), deep)
    G.rect(X(21), Y(-1), X(35), Y(2), shade)
    # body
    G.ellipse(X(-38), Y(-78), X(38), Y(-26), shade)
    G.ellipse(X(-38), Y(-81), X(36), Y(-28), white)
    G.ellipse(X(-32), Y(-74), X(6), Y(-44), hi)
    G.ellipse(X(-24), Y(-50), X(30), Y(-28), shade)
    G.ellipse(X(-34), Y(-62), X(-10), Y(-32), white)
    # near legs
    G.rect(X(-36), Y(-40), X(-25), Y(-4), white)
    G.rect(X(-36), Y(-40), X(-32), Y(-6), hi)
    G.rect(X(-38), Y(-6), X(-23), Y(2), white)
    G.rect(X(-38), Y(-1), X(-23), Y(2), shade)
    G.rect(X(-34), Y(-2), X(-33), Y(1), C["nose"])
    G.rect(X(-29), Y(-2), X(-28), Y(1), C["nose"])
    G.rect(X(8), Y(-38), X(19), Y(-4), white)
    G.rect(X(8), Y(-38), X(11), Y(-6), hi)
    G.rect(X(6), Y(-6), X(21), Y(2), white)
    G.rect(X(6), Y(-1), X(21), Y(2), shade)
    G.rect(X(10), Y(-2), X(11), Y(1), C["nose"])
    G.rect(X(15), Y(-2), X(16), Y(1), C["nose"])
    # chest fluff
    for k in range(3):
        G.poly([(X(-34 + k * 5), Y(-42)), (X(-28 + k * 5), Y(-30 + k * 2)),
                (X(-24 + k * 5), Y(-40))], fill=hi if k % 2 == 0 else shade)
    # soft ground shadow under the paws
    G.ellipse(X(-42), Y(-1), X(36), Y(4), _mix(C["husky_deep"], C["shadow"], 0.45))
    # shaggy back and haunch fur tufts
    for dx in (-30, -18, -6, 8, 20, 30):
        dy = -70 + abs(dx) * 0.22
        G.poly([(X(dx), Y(dy)), (X(dx + 4), Y(dy - 6)), (X(dx + 8), Y(dy + 1))],
               fill=shade if dx % 12 else white)
    for dx, dy in ((-28, -50), (-20, -34), (16, -46), (24, -34)):
        G.line([(X(dx), Y(dy)), (X(dx + 4), Y(dy + 5))], shade, width=1.2)
    # head
    hx, hy = X(-22), Y(-86)
    _husky_head(G, hx, hy, level, face, asleep=False)
    # collar / green can tag
    G.rect(hx + 2, hy + 12, hx + 14, hy + 16, shade)
    G.rect(hx + 10, hy + 14, hx + 15, hy + 20, C["can_green"])
    G.rect(hx + 11, hy + 15, hx + 13, hy + 19, C["can_green_hi"])
    # foam moustache and chest foam
    if level >= 2:
        draw_foam(G, hx - 34, hy + 9, 4.2, rng, spread=1.5)
        draw_foam(G, hx - 12, hy + 4, 2.8, rng)
        draw_foam(G, X(-30), Y(-32), 3.4, rng)
        for _ in range(3):
            G.disc(hx - rng.uniform(44, 54), hy + rng.uniform(-4, 8), rng.uniform(1.0, 1.8),
                   C["foam"])
    else:
        draw_foam(G, hx - 34, hy + 7, 2.2, rng, spread=1.0)
    # bottle by the front paw
    if level >= 1:
        draw_bottle(G, X(-52), Y(2), h=22 if level >= 2 else 19,
                    tone="brown" if level < 3 or rng.random() < 0.5 else "green")
    if level >= 3:
        draw_can(G, X(-62), Y(2), tone="can_green", lie=True)
        draw_hat(G, hx + 6, hy - 40, rng)
    if glow:
        for _ in range(4):
            draw_sparkle(G, X(rng.uniform(-58, 48)), Y(rng.uniform(-108, -20)),
                         rng.uniform(1.6, 2.4), rng.choice(C["spark"]))


def _husky_sleep(G: Grid, cx, base_y, rng: random.Random) -> None:
    white, hi, shade = C["husky"], C["husky_hi"], C["husky_shade"]
    G.ellipse(cx - 42, base_y - 30, cx + 36, base_y + 2, shade)
    G.ellipse(cx - 42, base_y - 32, cx + 34, base_y - 1, white)
    G.ellipse(cx - 26, base_y - 28, cx + 14, base_y - 12, hi)
    # tail curling on the ground
    for dx, dy, r in ((34, -14, 7), (42, -10, 6), (46, -2, 5)):
        G.disc(cx + dx, base_y + dy, r, white if dy < -6 else shade)
    # front paws stretched out
    G.rect(cx - 58, base_y - 8, cx - 34, base_y, white)
    G.rect(cx - 58, base_y - 2, cx - 34, base_y + 1, shade)
    G.rect(cx - 34, base_y - 6, cx - 14, base_y + 1, shade)
    # head resting on paws, facing left
    hx, hy = cx - 34, base_y - 20
    G.poly([(hx - 6, hy - 10), (hx - 10, hy - 24), (hx + 2, hy - 12)], fill=shade)
    G.poly([(hx - 4, hy - 11), (hx - 9, hy - 21), (hx, hy - 12)], fill=white)
    G.ellipse(hx - 16, hy - 14, hx + 14, hy + 12, white)
    G.ellipse(hx - 14, hy - 12, hx + 2, hy + 2, hi)
    G.ellipse(hx - 32, hy - 2, hx - 8, hy + 12, shade)
    G.ellipse(hx - 32, hy - 4, hx - 8, hy + 10, white)
    G.ellipse(hx - 34, hy - 2, hx - 26, hy + 4, C["nose"])
    G.line([(hx - 24, hy + 6), (hx - 18, hy + 8), (hx - 12, hy + 6)], C["nose"], width=1.5)
    G.line([(hx - 10, hy - 4), (hx - 6, hy - 2), (hx - 3, hy - 4)], C["nose"], width=1.7)
    G.line([(hx + 0, hy - 6), (hx + 4, hy - 4), (hx + 8, hy - 6)], C["nose"], width=1.7)
    draw_foam(G, hx - 26, hy + 9, 3.6, rng, spread=1.4)
    draw_foam(G, hx - 6, hy + 8, 2.0, rng, spread=1.0)


def _owl(G: Grid, cx, base_y, rng: random.Random, level: int, asleep=False,
         scale=1.0) -> None:
    s = scale

    def X(dx):
        return cx + dx * s

    def Y(dy):
        return base_y + dy * s

    if asleep:
        # small wooden chair behind the sleeping owl
        G.rect(X(-13), Y(-30), X(-10), Y(0), C["wood_dark"])
        G.rect(X(10), Y(-30), X(13), Y(0), C["wood_dark"])
        G.rect(X(-14), Y(-31), X(14), Y(-27), C["wood_light"])
        for k in range(3):
            G.rect(X(-11 + k * 8), Y(-27), X(-8 + k * 8), Y(-8), C["wood"])
        G.rect(X(-15), Y(-9), X(15), Y(-4), C["wood_light"])
        G.rect(X(-14), Y(-5), X(-11), Y(2), C["wood_dark"])
        G.rect(X(11), Y(-5), X(14), Y(2), C["wood_dark"])
    # ear tufts
    G.poly([(X(-13), Y(-29)), (X(-17), Y(-43)), (X(-5), Y(-33))], fill=C["owl_dark"])
    G.poly([(X(13), Y(-29)), (X(17), Y(-43)), (X(5), Y(-33))], fill=C["owl_dark"])
    G.poly([(X(-12), Y(-31)), (X(-14), Y(-39)), (X(-7), Y(-33))], fill=C["owl"])
    G.poly([(X(12), Y(-31)), (X(14), Y(-39)), (X(7), Y(-33))], fill=C["owl"])
    # soft shadow under the owl
    G.ellipse(X(-15), Y(-1), X(15), Y(2), C["shadow"])
    # body
    G.ellipse(X(-16), Y(-33), X(16), Y(0), C["owl_dark"])
    G.ellipse(X(-16), Y(-34), X(16), Y(-2), C["owl"])
    G.ellipse(X(-10), Y(-25), X(10), Y(-3), C["owl_belly"])
    # belly feather chevrons
    for ry in range(3):
        for rx in (-1, 0, 1):
            bx = rx * 5.0
            by = -20 + ry * 5.4
            G.line([(X(bx - 2.6), Y(by)), (X(bx), Y(by + 2.2)), (X(bx + 2.6), Y(by))],
                   C["owl_dark"], width=1.2)
    # wings
    G.ellipse(X(-20), Y(-25), X(-8), Y(-7), C["owl_dark"])
    G.ellipse(X(8), Y(-25), X(20), Y(-7), C["owl_dark"])
    G.ellipse(X(-19), Y(-23), X(-10), Y(-10), C["owl"])
    G.ellipse(X(10), Y(-23), X(19), Y(-10), C["owl"])
    # face discs
    G.disc(X(-6.4), Y(-26), 6.6, C["owl_face"])
    G.disc(X(6.4), Y(-26), 6.6, C["owl_face"])
    G.rect(X(-1), Y(-32), X(1), Y(-20), C["owl_belly"])
    if asleep:
        for ex in (-6.4, 6.4):
            G.line([(X(ex - 3.4), Y(-26)), (X(ex - 1.4), Y(-23.6)), (X(ex), Y(-23.2)),
                    (X(ex + 1.4), Y(-23.6)), (X(ex + 3.4), Y(-26))], C["owl_dark"], width=1.7)
    else:
        for ex in (-6.4, 6.4):
            G.disc(X(ex), Y(-26), 4.0, C["owl_dark"])
            G.disc(X(ex), Y(-26), 3.0, (240, 170, 64))
            G.disc(X(ex), Y(-26), 1.8, C["nose"])
            G.rect(X(ex - 1.9), Y(-28.2), X(ex - 0.6), Y(-26.9), (255, 255, 245))
    # beak
    G.poly([(X(-2.6), Y(-22)), (X(2.6), Y(-22)), (X(0), Y(-16.6))], fill=C["owl_beak"])
    G.rect(X(-1), Y(-21), X(0.4), Y(-19), _mix(C["owl_beak"], C["cream"], 0.4))
    # feet
    for fx in (-7, 3):
        G.rect(X(fx), Y(-2), X(fx + 5), Y(1.4), C["owl_beak"])
        G.rect(X(fx), Y(-1), X(fx + 1.4), Y(1.8), C["owl_dark"])
    # props
    if level >= 2:
        draw_foam(G, X(-1), Y(-13), 3.4 * s, rng, spread=1.3)
        draw_can(G, X(15), Y(4), tone="can_green" if rng.random() < 0.6 else "can_red", h=9.5 * s)
    elif level >= 1 and not asleep:
        draw_bottle(G, X(15), Y(4), h=16 * s, tone="green")
    if asleep:
        draw_can(G, X(10), Y(4), tone="can_green", lie=True, h=9 * s)
        draw_zzz(G, X(8), Y(-46), n=3)
    if level >= 3 and not asleep:
        draw_hat(G, X(0), Y(-40), rng)


def _puppy(G: Grid, cx, base_y, rng: random.Random, level: int, pose="sit",
           tone=0, hat=False, foam=None, scale=1.0) -> None:
    s = scale
    furs = [(200, 136, 80), (184, 120, 64), (210, 152, 92), (168, 108, 62)]
    darks = [(106, 66, 38), (90, 54, 30), (116, 72, 42), (78, 46, 26)]
    fur = furs[tone % len(furs)]
    dark = darks[tone % len(darks)]
    light = C["pup_light"]
    belly = C["pup_belly"]
    if foam is None:
        foam = level >= 2 and (pose != "sleep")

    def X(dx):
        return cx + dx * s

    def Y(dy):
        return base_y + dy * s

    if pose == "sleep":
        G.ellipse(X(-17), Y(-17), X(17), Y(0), dark)
        G.ellipse(X(-17), Y(-18), X(16), Y(-2), fur)
        G.ellipse(X(-10), Y(-12), X(8), Y(-3), belly)
        # head resting at left
        hx, hy = cx - 12 * s, base_y - 13 * s
        G.ellipse(hx - 9 * s, hy - 8 * s, hx + 9 * s, hy + 8 * s, fur)
        G.ellipse(hx - 11 * s, hy - 7 * s, hx - 3 * s, hy + 3 * s, dark)
        G.ellipse(hx - 6 * s, hy - 1 * s, hx + 4 * s, hy + 7 * s, light)
        G.ellipse(hx - 7 * s, hy + 1 * s, hx - 3 * s, hy + 4 * s, C["nose"])
        for ex in (-2.0, 3.0):
            G.line([(hx + (ex - 1.8) * s, hy - 0.6 * s), (hx + ex * s, hy + 0.8 * s),
                    (hx + (ex + 1.8) * s, hy - 0.6 * s)], C["nose"], width=1.5)
        if foam:
            draw_foam(G, hx - 2 * s, hy + 6 * s, 2.2 * s, rng, spread=1.2)
        draw_can(G, X(10), Y(3), tone="can_green", lie=True, h=8 * s)
        return

    cheer = pose in ("cheer", "howl")
    tilt = 2.4 if pose == "cheer" else 0.0
    # tail behind
    G.ellipse(X(11), Y(-17), X(19), Y(-9), dark)
    G.ellipse(X(12), Y(-19), X(18), Y(-12), fur)
    # back leg / haunch
    G.ellipse(X(4), Y(-17), X(16), Y(-2), dark)
    G.ellipse(X(5), Y(-18), X(15), Y(-3), fur)
    # body
    G.ellipse(X(-12), Y(-30), X(12), Y(-2), dark)
    G.ellipse(X(-12), Y(-31), X(11), Y(-3), fur)
    G.ellipse(X(-6), Y(-22), X(7), Y(-4), belly)
    G.ellipse(X(-9), Y(-27), X(0), Y(-14), _mix(fur, light, 0.35))
    # front legs
    G.rect(X(-9), Y(-15), X(-4), Y(0), fur)
    G.rect(X(-10), Y(-3), X(-3), Y(1), light)
    G.rect(X(-1), Y(-15), X(5), Y(0), fur)
    G.rect(X(-2), Y(-3), X(6), Y(1), light)
    G.rect(X(-8), Y(-1), X(-7), Y(1), C["nose"])
    G.rect(X(1), Y(-1), X(2), Y(1), C["nose"])
    # head (slightly tilted on cheer)
    hx, hy = cx + tilt * s, base_y - 37 * s - (3.0 * s if pose == "howl" else 0)
    # floppy ears
    G.ellipse(hx - 19 * s, hy - 11 * s, hx - 7 * s, hy + 6 * s, dark)
    G.ellipse(hx + 7 * s, hy - 11 * s, hx + 19 * s, hy + 6 * s, dark)
    G.ellipse(hx - 17 * s, hy - 9 * s, hx - 9 * s, hy + 2 * s, _mix(dark, fur, 0.35))
    G.ellipse(hx + 9 * s, hy - 9 * s, hx + 17 * s, hy + 2 * s, _mix(dark, fur, 0.35))
    # soft body outline shadow and fur tufts
    G.ellipse(X(-13), Y(-2), X(13), Y(2), _mix(dark, C["shadow"], 0.4))
    G.poly([(X(-13), Y(-27)), (X(-18), Y(-30)), (X(-13), Y(-32))], fill=dark)
    G.poly([(X(12), Y(-26)), (X(17), Y(-29)), (X(12), Y(-31))], fill=dark)
    # face
    G.ellipse(hx - 12 * s, hy - 10 * s, hx + 12 * s, hy + 10 * s, fur)
    G.ellipse(hx - 5 * s, hy - 8 * s, hx + 4 * s, hy + 3 * s, _mix(fur, dark, 0.25))
    G.ellipse(hx - 8 * s, hy - 11 * s, hx + 6 * s, hy - 2 * s, _mix(fur, light, 0.3))
    G.ellipse(hx - 7 * s, hy - 1 * s, hx + 7 * s, hy + 9 * s, light)
    G.ellipse(hx - 2.6 * s, hy + 0.6 * s, hx + 2.6 * s, hy + 4.4 * s, C["nose"])
    # eyes: happy closed arcs when cheering, dots otherwise
    if cheer:
        for ex in (-5.4, 5.4):
            G.line([(hx + (ex - 2.4) * s, hy - 3.2 * s), (hx + ex * s, hy - 5.6 * s),
                    (hx + (ex + 2.4) * s, hy - 3.2 * s)], C["nose"], width=1.6)
    else:
        for ex in (-5.4, 5.4):
            G.disc(hx + ex * s, hy - 4.0 * s, 1.8 * s, C["nose"])
            G.rect(hx + (ex - 0.6) * s, hy - 4.8 * s, hx + (ex + 0.4) * s, hy - 4.0 * s,
                   (255, 255, 240))
    # mouth
    if pose == "howl":
        G.ellipse(hx - 2.6 * s, hy + 4 * s, hx + 2.6 * s, hy + 10 * s, C["nose"])
        G.ellipse(hx - 1.2 * s, hy + 6.6 * s, hx + 1.2 * s, hy + 9.6 * s, C["tongue"])
    elif cheer:
        G.ellipse(hx - 3.4 * s, hy + 4.0 * s, hx + 3.4 * s, hy + 10 * s, C["nose"])
        G.ellipse(hx - 2 * s, hy + 6.6 * s, hx + 2 * s, hy + 9.8 * s, C["tongue"])
    else:
        G.line([(hx - 2.4 * s, hy + 5.2 * s), (hx, hy + 7.0 * s), (hx + 2.4 * s, hy + 5.2 * s)],
               C["nose"], width=1.5)
        if level >= 2:
            G.ellipse(hx - 1.2 * s, hy + 6.2 * s, hx + 1.2 * s, hy + 9.2 * s, C["tongue"])
    # foam moustache
    if foam:
        draw_foam(G, hx, hy + 7.4 * s, 3.0 * s, rng, spread=1.5)
    # props in paw
    if pose == "cheer":
        held = rng.random() < 0.55
        if held:
            G.rect(X(4), Y(-26), X(8), Y(-10), fur)
            if rng.random() < 0.5:
                draw_bottle(G, X(5), Y(-26), h=14 * s, tone="green" if tone % 2 else "brown")
            else:
                draw_can(G, X(4), Y(-26), tone="can_green" if tone % 2 else "can_red", h=8 * s)
    elif level >= 2 and pose == "sit" and rng.random() < 0.55:
        draw_can(G, X(11), Y(2), tone="can_green" if tone % 2 else "can_red", h=8.5 * s)
    if hat:
        draw_hat(G, hx, hy - 11 * s, rng)


def _cat(G: Grid, cx, base_y, rng: random.Random) -> None:
    """Grey striped cat on the roof, arched back, big yellow eyes."""
    grey, dark, light = C["cat"], C["cat_dark"], C["cat_light"]
    body_y = base_y - 8

    def X(dx):
        return cx + dx

    def Y(dy):
        return body_y + dy

    # tail up and curled
    for dx, dy, r in ((22, -6, 5.6), (28, -14, 5.2), (30, -24, 4.8), (28, -34, 4.4),
                      (22, -40, 4.0), (17, -42, 3.4)):
        G.disc(X(dx), Y(dy), r, grey)
    for dx, dy, r in ((30, -20, 2.2), (29, -30, 2.0), (24, -38, 1.8)):
        G.disc(X(dx), Y(dy), r, dark)
    # arched body
    G.ellipse(X(-24), Y(-36), X(24), Y(0), dark)
    G.ellipse(X(-24), Y(-38), X(23), Y(-2), grey)
    G.ellipse(X(-14), Y(-32), X(14), Y(-20), light)
    # stripes across the back
    for dx in (-14, -6, 2, 10):
        G.line([(X(dx), Y(-36)), (X(dx + 2), Y(-25)), (X(dx), Y(-15))], dark, width=2.4)
    # raised back fur spikes
    for dx in (-18, -10, -2, 6):
        G.poly([(X(dx), Y(-33)), (X(dx + 2), Y(-40)), (X(dx + 5), Y(-32))], fill=dark)
    # legs
    for lx, col in ((-24, grey), (-14, light), (12, grey), (20, light)):
        G.rect(X(lx), Y(-12), X(lx + 5.6), Y(4), col)
        G.rect(X(lx - 1.2), Y(1), X(lx + 7), Y(5), col)
        for k in range(3):
            G.rect(X(lx + 0.4 + k * 2.2), Y(3), X(lx + 1.2 + k * 2.2), Y(6), dark)
    # head on the left, facing left-front
    hx, hy = X(-30), Y(-30)
    G.disc(hx, hy, 12.5, dark)
    G.disc(hx, hy, 11.4, grey)
    G.ellipse(hx - 8, hy - 8, hx + 2, hy - 1, light)
    # ears
    G.poly([(hx - 11, hy - 6), (hx - 10, hy - 20), (hx - 1, hy - 10)], fill=dark)
    G.poly([(hx - 9.6, hy - 7), (hx - 9, hy - 17), (hx - 3, hy - 10)], fill=grey)
    G.poly([(hx - 8, hy - 8), (hx - 8.4, hy - 14), (hx - 5, hy - 10)], fill=C["cat_nose"])
    G.poly([(hx + 1, hy - 11), (hx + 9, hy - 22), (hx + 12, hy - 7)], fill=dark)
    G.poly([(hx + 2.6, hy - 11), (hx + 8.6, hy - 19), (hx + 10.4, hy - 8)], fill=grey)
    G.poly([(hx + 4.4, hy - 11), (hx + 8, hy - 16), (hx + 9, hy - 9)], fill=C["cat_nose"])
    # big glowing yellow eyes
    for ex in (-5.6, 4.4):
        G.ellipse(hx + ex - 3.6, hy - 6.4, hx + ex + 3.6, hy + 0.6, C["nose"])
        G.ellipse(hx + ex - 2.8, hy - 5.6, hx + ex + 2.8, hy - 0.2, C["cat_eye"])
        G.rect(hx + ex - 0.7, hy - 5.4, hx + ex + 0.7, hy - 0.4, C["nose"])
        G.rect(hx + ex - 2.0, hy - 5.0, hx + ex - 0.8, hy - 3.6, (255, 255, 240))
    # nose, open mouth, whiskers
    G.poly([(hx - 2.6, hy + 2), (hx + 0.8, hy + 2), (hx - 0.9, hy + 4.4)], fill=C["cat_nose"])
    G.ellipse(hx - 4.0, hy + 4.4, hx + 3.0, hy + 10.4, C["nose"])
    G.rect(hx - 2.6, hy + 4.4, hx - 1.2, hy + 6.6, (255, 255, 245))
    G.rect(hx + 0.2, hy + 4.4, hx + 1.6, hy + 6.6, (255, 255, 245))
    G.ellipse(hx - 1.8, hy + 7.4, hx + 1.2, hy + 9.8, C["tongue"])
    for wy, tilt in ((2.2, -1.4), (5.0, 0.0), (7.8, 1.4)):
        G.line([(hx - 6, hy + wy), (hx - 18, hy + wy + tilt)], (244, 240, 226), width=1.0)
        G.line([(hx + 5, hy + wy), (hx + 16, hy + wy - tilt)], (244, 240, 226), width=1.0)
    # explosion sparks under the cat on the roof
    for i in range(14):
        ang = rng.uniform(-0.2, 2.2)
        r0 = rng.uniform(16, 24)
        r1 = r0 + rng.uniform(6, 14)
        x0, y0 = cx - 12 + math.cos(ang) * r0 * 0.6, base_y + 6 + math.sin(ang) * r0 * 0.4
        x1, y1 = cx - 12 + math.cos(ang) * r1 * 0.8, base_y + 6 + math.sin(ang) * r1 * 0.6
        G.line([(x0, y0), (x1, y1)], C["fire_o"] if i % 2 else C["fire_y"], width=2.0)
    for _ in range(10):
        sx, sy = cx - 14 + rng.uniform(-26, 30), base_y + 4 + rng.uniform(-16, 12)
        G.rect(sx, sy, sx + 2.2, sy + 2.2, rng.choice([C["fire_y"], C["fire_w"], C["fire_o"]]))
    for _ in range(5):
        draw_sparkle(G, cx - 12 + rng.uniform(-34, 38), base_y + rng.uniform(-24, 16),
                     rng.uniform(1.8, 3.4), C["fire_w"] if rng.random() < 0.5 else C["fire_y"])


# ---------------------------------------------------------------------------
# Scatter helpers per drinking level
# ---------------------------------------------------------------------------

def _bottles_and_cans(G: Grid, pal: dict, rng: random.Random, level: int) -> None:
    # standing bottles on the cabin porch edge
    spots = [(48, 240), (57, 240), (66, 240), (39, 240)]
    for i in range(min(len(spots), 1 + level)):
        x, y = spots[i]
        draw_bottle(G, x, y, h=17 + rng.uniform(0, 3),
                    tone="brown" if i % 2 == 0 else "green")
    if level >= 2:
        draw_can(G, 71, 240, tone="can_green")
    # foreground bottom-left cluster
    n_b = 1 + level * 2
    x = 16.0
    for i in range(n_b):
        y = 283.0 + rng.uniform(-1.5, 0.5)
        lie = level >= 3 and i % 3 == 0
        draw_bottle(G, x, y, h=15 + rng.uniform(0, 5),
                    tone="brown" if (i + level) % 2 else "green", lie=lie)
        x += rng.uniform(9.5, 13.5)
        if x > 100:
            break
    n_c = 1 + level * 2
    x = 18.0 + rng.uniform(0, 8)
    for i in range(n_c):
        y = 281.0 + rng.uniform(-1.0, 1.0)
        lie = i % 2 == 1 and level >= 2
        draw_can(G, x, y, tone=("can_green" if i % 3 != 1 else ("can_red" if i % 2 else "can_blue")),
                 lie=lie)
        x += rng.uniform(12.0, 19.0)
        if x > 118:
            break
    # right bottom corner near the pile
    if level >= 2:
        draw_bottle(G, 252, 283, h=18, tone="green")
        draw_can(G, 262, 283, tone="can_red", lie=level >= 3)
        draw_bottle(G, 286, 283, h=16, tone="brown", lie=level >= 3)
        draw_can(G, 294, 281, tone="can_green")
    # puddles and spills
    if level >= 2:
        puddles = [(60, 280, 15, 3.6), (146, 281, 10, 2.8)]
        if level >= 3:
            puddles += [(24, 277, 11, 3.0), (204, 281, 12, 3.0), (272, 279, 9, 2.6)]
        for cx, cy, rx, ry in puddles:
            draw_puddle(G, cx, cy, rx * rng.uniform(0.85, 1.1), ry * rng.uniform(0.85, 1.1), rng)
    # loose foam spots
    if level >= 3:
        for _ in range(5):
            draw_foam(G, rng.uniform(20, 285), rng.uniform(262, 283), rng.uniform(1.6, 2.6), rng)


def _crowd(G: Grid, pal: dict, rng: random.Random, opts: dict) -> None:
    """Husky, owl and the little dog pack, with their props and faces."""
    level = opts["level"]
    face = opts["face"]
    sleep = opts["sleep"]
    pack = opts["pack"]
    hx, hy = 194.0, 274.0
    # owl near the path on the left
    owl_cx, owl_base = (98.0, 274.0)
    if opts.get("owl_big"):
        _owl(G, owl_cx, owl_base, rng, level, asleep=sleep, scale=1.14)
    else:
        _owl(G, owl_cx, owl_base, rng, level, asleep=sleep)
    if sleep:
        _husky_sleep(G, 178.0, 274.0, rng)
        draw_zzz(G, 210, 228, n=4)
        # sleeping puppies piled on and around the log pile
        pile_spots = [(258, 275, 0.0, 0), (282, 277, 0.0, 1), (268, 252, 0.0, 2),
                      (240, 276, 0.0, 3), (288, 262, 0.0, 1), (226, 250, 0.0, 0)]
        for i in range(pack):
            cx, base, _pad, tone = pile_spots[i % len(pile_spots)]
            if i == 0:
                cx, base = 232, 286
            _puppy(G, cx, base, rng, level, pose="sleep", tone=tone, scale=0.95)
        draw_zzz(G, 262, 236, n=3)
        draw_zzz(G, 292, 246, n=2)
        draw_zzz(G, 96, 226, n=3)
        return
    _husky(G, hx, hy, rng, level, face, glow=opts.get("husky_glow"))
    # puppies on the stump and around the log pile
    spots = [
        (229, 251, 0.86, "sit", True),      # on the stump
        (258, 281, 1.0, "cheer" if level >= 3 else "sit", True),
        (283, 282, 0.95, "sit", True),
        (58, 282, 0.86, "cheer" if level >= 3 else "sit", True),
        (130, 282, 0.84, "howl" if level >= 3 else "cheer", True),
        (296, 282, 0.84, "cheer", False),
    ]
    if level == 1:
        spots = [(229, 251, 0.86, "sit", False), (262, 281, 0.98, "sit", False),
                 (284, 282, 0.92, "sit", False), (58, 282, 0.86, "sit", False)]
    for i in range(min(pack, len(spots))):
        cx, base, sc, pose, hat_ok = spots[i]
        hat = bool(hat_ok and level >= 2 and (i == 1 or (level >= 3 and i in (0, 3, 4)) or
                                             (level == 2 and i == 0)))
        _puppy(G, cx, base, rng, level, pose=pose, tone=i, hat=hat, scale=sc)


def _pops(G: Grid, pal: dict, rng: random.Random, opts: dict) -> None:
    """Music notes, speech bubbles, sparkles, confetti."""
    level = opts["level"]
    cover = opts["cover"]
    if opts["sleep"]:
        draw_bubble(G, "ZZZ...", 244, 198, (252, 232))
        draw_bubble(G, "ZZZ", 112, 190, (104, 228))
        return
    if opts["cat"]:
        draw_bubble(G, "MEOW!", 136, 88, (102, 100))
        draw_bubble(G, "HIC!", 176, 126, (184, 160))
    else:
        if level >= 1:
            draw_bubble(G, "HIC!", 228, 128, (190, 162), rng)
        if level >= 2 and (level >= 3 or rng.random() < 0.6):
            draw_bubble(G, "BURP!", 146, 116, (150, 174), rng)
        if level >= 3 and rng.random() < 0.6:
            draw_bubble(G, "HIC!", 104, 132, (120, 168), rng)
    # music notes near the boombox
    note_spots = [(130, 178), (146, 168), (162, 186), (118, 162), (176, 170)]
    n_notes = 1 if level == 1 else (3 if level == 2 else 5)
    cols = C["note"]
    for i in range(n_notes):
        nx, ny = note_spots[i % len(note_spots)]
        nx += rng.uniform(-6, 6)
        ny += rng.uniform(-6, 6)
        draw_note(G, nx, ny, cols[(i + level) % len(cols)], scale=rng.uniform(0.9, 1.25))
    # sparkles
    n_spark = 3 + level * 2
    for _ in range(n_spark):
        sx = rng.uniform(28, 278)
        sy = rng.uniform(58, 232)
        if 150 < sx < 242 and 120 < sy < 276:
            sx = rng.choice([rng.uniform(30, 120), rng.uniform(244, 292)])
        draw_sparkle(G, sx, sy, rng.uniform(1.6, 3.0), rng.choice(C["spark"]))
    if level >= 3:
        for _ in range(26):
            x, y = rng.uniform(20, 284), rng.uniform(60, 250)
            col = rng.choice([C["hat_r"], C["hat_b"], C["hat_y"], C["hat_g"], C["hat_p"]])
            G.rect(x, y, x + rng.uniform(1.6, 2.6), y + rng.uniform(1.6, 2.6), col)
    if cover:
        # a few extra gold sparkles around the tag
        for i in range(4):
            draw_sparkle(G, 44 + i * 70, 42 + (i % 2) * 6, 2.0, C["gold"])


# ---------------------------------------------------------------------------
# Full picture render
# ---------------------------------------------------------------------------

def normalize_size(size) -> int:
    try:
        value = int(size)
    except (TypeError, ValueError):
        return 512
    if value in SIZES:
        return value
    return 900 if value >= 900 else 512


def _render_art_v1(prompt: str, title: str, seed: int, cover: bool = False,
                   size: int = 512) -> dict:
    """Old single-layout renderer kept for reference only."""
    size = normalize_size(size)
    plan_data = plan(prompt, title, seed, cover)
    day = plan_data["day"]
    pal = PALETTES["day" if day else "night"]
    logical = 256 if size == 512 else GRID
    G = Grid(logical)
    rng = random.Random(int(seed))
    # sky + sky objects
    _gradient(G, pal["sky"], 0, 186)
    if not day:
        _stars(G, pal, rng, horizon=172, count=95)
        _moon(G, pal, rng, plan_data["face"])
    else:
        _sun(G, pal, rng, plan_data["face"])
    _forest(G, pal, rng)
    _ground(G, pal, rng)
    _front_pines(G, pal, rng)
    _cabin(G, pal, rng, cat_scene=plan_data["cat"], day=day)
    if plan_data["cat"]:
        _cat(G, 72, 136, rng)
    _boombox(G, rng, plan_data["level"])
    _log_pile(G, rng)
    _stump(G)
    _crowd(G, pal, rng, plan_data)
    _bottles_and_cans(G, pal, rng, plan_data["level"])
    _pops(G, pal, rng, plan_data)
    # title and caption are drawn last so nothing covers them
    draw_title_block(G, pal, cover, day)
    draw_caption(G, plan_data["caption"], pal)
    if size != logical:
        G.img = G.img.resize((size, size), Image.NEAREST)
    # short description
    style = "Day Sauna Radio" if day else "Night Sauna Radio"
    if cover:
        head = f"{style}-style pixel cover art for {title.title()}"
    else:
        head = f"{style}-style pixel art for {title.title()}"
    bits = []
    if plan_data["cat"]:
        bits.append("a grey striped cat crashing on the cabin roof with MEOW! sparks")
    bits.append(plan_data["scene_name"] + " cabin with glowing window, pine forest, "
                "boombox and log pile")
    bits.append("a big sun with a face" if day else "a big glowing moon with a face")
    bits.append("the white husky, the brown owl and little brown puppies")
    level_word = {1: "calm", 2: "tipsy", 3: "wasted"}[plan_data["level"]]
    bits.append(f"{level_word} drinking mood with bottles, cans"
                + (", foam moustaches and HIC! bubbles" if plan_data["level"] >= 2
                   else (" and foam" if plan_data["level"] >= 1 else "")))
    desc = f"{head}: " + "; ".join(bits) + "."
    if len(desc) > 240:
        desc = desc[:237].rstrip() + "..."
    return {
        "image": G.img, "description": desc, "size": size,
        "style": "sauna", "scene": plan_data["scene_name"], "day": day,
        "mood": plan_data["mood"], "face": plan_data["face"],
        "drinking": plan_data["level"], "caption": plan_data["caption"],
        "plan": plan_data,
    }


def render_art(prompt: str, title: str, seed: int, cover: bool = False,
               size: int = 512, with_text: bool = True) -> dict:
    """Draw one variant scene. Returns image, description, scene data and plan."""
    import art_variety
    size = normalize_size(size)
    plan_data = plan(prompt, title, seed, cover)
    # Always draw on the full 300 x 300 design grid; 512 is a clean nearest
    # scale of the same frame, never a cropped 256 grid.
    logical = GRID
    image, anchors, pal = art_variety.build_scene(
        plan_data, prompt, title, seed, cover, with_text=with_text, logical=logical)
    if size != logical:
        image = image.resize((size, size), Image.NEAREST)
    desc = art_variety.description_for(plan_data, title, cover)
    return {
        "image": image, "description": desc, "size": size,
        "style": "sauna", "scene": plan_data["scene_name"],
        "scene_key": plan_data.get("scene_key") or "night_sauna",
        "day": bool(plan_data.get("day")), "mood": plan_data["mood"],
        "face": plan_data["face"], "drinking": plan_data["level"],
        "caption": plan_data["caption"], "funny": plan_data.get("funny") or "",
        "cast": list(plan_data.get("cast") or []), "plan": plan_data,
        "anchors": anchors,
    }


def render_clean(prompt: str, title: str, seed: int, cover: bool = False,
                 L: int = 300) -> dict:
    """Text-free plate on the L x L grid for the seamless animation loop."""
    import art_variety
    plan_data = plan(prompt, title, seed, cover)
    image, anchors, pal = art_variety.build_scene(
        plan_data, prompt, title, seed, cover, with_text=False, logical=int(L))
    return {"image": image, "plan": plan_data, "anchors": anchors, "pal": pal}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Slave sauna-radio pixel art renderer")
    parser.add_argument("--prompt", default="a night sauna")
    parser.add_argument("--title", default="")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--size", type=int, default=512, choices=list(SIZES))
    parser.add_argument("--cover", action="store_true")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    title = args.title.strip() or "SLAVE ART"
    result = render_art(args.prompt, title, args.seed, cover=args.cover, size=args.size)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    result["image"].save(out, format="PNG", optimize=True)
    print(f"Wrote {out} ({result['size']}x{result['size']}) — {result['description']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
