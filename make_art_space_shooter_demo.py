#!/usr/bin/env python3
"""Draw the four CTRL-V SPACE SHOOTER DEMO SONGS_FOR_GAME pixel covers (512x512).

  python3 make_art_space_shooter_demo.py 1 art/space-shooter-demo-1.png
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W = 128
OUT = 512
FONT = Path(__file__).resolve().parent.parent / "assets" / "fonts" / "Silkscreen-Bold.ttf"

PAL = {
    "ink": (12, 12, 24), "white": (244, 246, 255), "cream": (255, 236, 190),
    "yellow": (255, 210, 84), "orange": (255, 140, 52), "red": (232, 62, 72), "pink": (246, 98, 168),
    "mint": (98, 232, 168), "cyan": (86, 208, 242), "blue": (62, 118, 226), "navy": (24, 40, 96),
    "purple": (126, 72, 210), "violet": (74, 44, 128), "steel": (150, 168, 200), "gray": (96, 108, 140),
    "brown": (120, 82, 54), "green": (74, 190, 96),
}

# per-song colour set: (sky0, sky1, sky2, star, accent, tag line, role)
LOOKS = {
    1: dict(sky=(8, 12, 40), mid=(16, 28, 76), hi=(28, 52, 118), star=(244, 246, 255), accent=(255, 140, 52),
            sub="DEMO SONGS_FOR_GAME_1", tag="MAIN FAST LOOP", note="184 BPM  D MINOR"),
    2: dict(sky=(18, 8, 44), mid=(44, 16, 86), hi=(88, 30, 130), star=(255, 236, 190), accent=(246, 98, 168),
            sub="DEMO SONGS_FOR_GAME_2", tag="FASTER CHASE LOOP", note="200 BPM  F# MINOR"),
    3: dict(sky=(26, 6, 10), mid=(70, 14, 26), hi=(128, 28, 40), star=(255, 226, 180), accent=(232, 62, 72),
            sub="DEMO SONGS_FOR_GAME_3", tag="BOSS / INTENSE LOOP", note="196 BPM  C MINOR"),
    4: dict(sky=(4, 14, 30), mid=(10, 34, 58), hi=(18, 62, 92), star=(200, 236, 246), accent=(98, 232, 168),
            sub="DEMO SONGS_FOR_GAME_4", tag="CALM AMBIENT LOOP", note="90 BPM  D MINOR"),
}


def draw_stars(d, pal, seed=1):
    rng = seed * 7919
    for i in range(70):
        rng = (rng * 1103515245 + 12345) & 0x7FFFFFFF
        x = (rng >> 8) % W
        rng = (rng * 1103515245 + 12345) & 0x7FFFFFFF
        y = 26 + ((rng >> 8) % 84)
        c = pal["star"] if i % 5 else pal["accent"]
        d.point((x, y), fill=c)
        if i % 9 == 0:
            d.point((x - 1, y), fill=c); d.point((x + 1, y), fill=c)
            d.point((x, y - 1), fill=c); d.point((x, y + 1), fill=c)


def ship(d, x, y, c_body, c_wing, c_cockpit, c_flame=None, scale=1):
    """Small player fighter pointing up, centred at (x, y)."""
    s = scale
    d.polygon([(x, y - 7 * s), (x + 3 * s, y - 1 * s), (x + 3 * s, y + 4 * s), (x - 3 * s, y + 4 * s), (x - 3 * s, y - 1 * s)], fill=c_body)
    d.polygon([(x - 11 * s, y + 2 * s), (x - 3 * s, y), (x - 3 * s, y + 4 * s), (x - 8 * s, y + 6 * s)], fill=c_wing)
    d.polygon([(x + 11 * s, y + 2 * s), (x + 3 * s, y), (x + 3 * s, y + 4 * s), (x + 8 * s, y + 6 * s)], fill=c_wing)
    d.rectangle([x - 1 * s, y - 3 * s, x + 1 * s, y + 1 * s], fill=c_cockpit)
    if c_flame:
        d.polygon([(x - 2 * s, y + 5 * s), (x, y + 10 * s), (x + 2 * s, y + 5 * s)], fill=c_flame)
        d.point((x, y + 11 * s), fill=c_flame)


def enemy(d, x, y, c_body, c_eye, c_wing, big=False):
    """Alien fighter pointing down, centred at (x, y)."""
    if big:
        d.polygon([(x, y + 12), (x + 16, y - 2), (x + 20, y - 9), (x + 8, y - 7), (x + 5, y - 12),
                   (x - 5, y - 12), (x - 8, y - 7), (x - 20, y - 9), (x - 16, y - 2)], fill=c_body)
        d.rectangle([x - 12, y - 6, x + 12, y - 1], fill=c_wing)
        d.ellipse([x - 4, y - 2, x + 4, y + 6], fill=c_eye)
        d.point((x, y + 2), fill=PAL["ink"])
        return
    d.polygon([(x, y + 6), (x + 6, y - 1), (x + 2, y - 1), (x + 2, y - 4), (x - 2, y - 4), (x - 2, y - 1), (x - 6, y - 1)], fill=c_body)
    d.rectangle([x - 1, y - 1, x + 1, y + 1], fill=c_eye)
    d.point((x - 6, y), fill=c_wing); d.point((x + 6, y), fill=c_wing)


def asteroid(d, x, y, r, c=(120, 108, 110), hi=(170, 156, 150), dk=(80, 70, 76)):
    d.ellipse([x - r, y - r, x + r, y + r], fill=c)
    d.ellipse([x - r + 2, y - r + 1, x + r - 4, y + r - 5], fill=hi)
    d.ellipse([x - r, y - r, x + r, y + r], outline=dk)
    if r >= 6:
        d.ellipse([x + r // 4, y - r // 3, x + r // 2, y], fill=dk)
        d.ellipse([x - r + 3, y + 2, x - r // 2, y + r - 3], fill=dk)


def burst(d, x, y, r, c1, c2):
    pts = []
    for i in range(16):
        ang = i * 3.14159 / 8
        rr = r if i % 2 == 0 else r * 0.45
        import math
        pts.append((x + rr * math.cos(ang), y + rr * math.sin(ang)))
    d.polygon(pts, fill=c1)
    d.ellipse([x - r * 0.35, y - r * 0.35, x + r * 0.35, y + r * 0.35], fill=c2)


def scene(n):
    look = LOOKS[n]
    img = Image.new("RGB", (W, W), look["sky"])
    d = ImageDraw.Draw(img)
    # sky bands with ordered dither
    d.rectangle([0, 28, W, 46], fill=look["mid"])
    d.rectangle([0, 46, W, 60], fill=look["hi"])
    for y in range(28, 60):
        for x in range(W):
            if (x + y) % 2 == 0 and y % 5 == 4:
                d.point((x, y), fill=look["sky"] if y < 46 else look["mid"])
    draw_stars(d, look, seed=n)

    if n == 1:
        # main loop: planet, orange fighter firing, alien wing of three, asteroid
        d.ellipse([92, 34, 132, 76], fill=PAL["blue"])
        d.ellipse([96, 37, 122, 67], fill=PAL["cyan"])
        d.ellipse([88, 46, 132, 52], fill=PAL["yellow"])
        d.ellipse([98, 40, 110, 48], fill=PAL["mint"])
        for y in (64, 55, 46):
            d.line([(64, y + 2), (64, y + 6)], fill=PAL["cream"])
        enemy(d, 42, 56, PAL["red"], PAL["yellow"], PAL["purple"])
        enemy(d, 66, 50, PAL["red"], PAL["yellow"], PAL["purple"])
        enemy(d, 54, 74, PAL["pink"], PAL["cream"], PAL["purple"])
        burst(d, 55, 72, 7, PAL["yellow"], PAL["white"])
        asteroid(d, 20, 82, 7)
        asteroid(d, 104, 86, 5)
        ship(d, 32, 96, PAL["orange"], PAL["yellow"], PAL["cyan"], PAL["red"])
        for yy in range(76, 90, 3):
            d.point((40 + (yy % 2), yy), fill=PAL["cream"])
        d.line([(40, 84), (48, 64)], fill=PAL["cream"])
    elif n == 2:
        # chase: speed streaks, magenta fighter, comet, many enemies, bullets
        for i in range(22):
            x = (i * 29 + 7) % 120 + 4
            y = 34 + (i * 13) % 64
            d.line([(x, y), (x + 1, y + 10 + (i % 3) * 4)], fill=look["hi"] if i % 2 else PAL["violet"])
        d.ellipse([16, 34, 34, 52], fill=PAL["pink"])
        d.line([(34, 44), (60, 34)], fill=PAL["cream"])
        d.line([(30, 46), (56, 38)], fill=PAL["yellow"])
        enemy(d, 28, 60, PAL["purple"], PAL["cyan"], PAL["violet"])
        enemy(d, 58, 54, PAL["purple"], PAL["cyan"], PAL["violet"])
        enemy(d, 86, 64, PAL["red"], PAL["yellow"], PAL["violet"])
        enemy(d, 46, 72, PAL["red"], PAL["yellow"], PAL["violet"])
        burst(d, 46, 72, 8, PAL["pink"], PAL["cream"])
        asteroid(d, 106, 80, 6)
        asteroid(d, 76, 84, 4)
        ship(d, 36, 98, PAL["pink"], PAL["cream"], PAL["cyan"], PAL["yellow"])
        for (dx, dy) in ((34, 82), (38, 78), (40, 70), (44, 62), (60, 78)):
            d.point((dx, dy), fill=PAL["cream"])
        d.line([(38, 88), (38, 74)], fill=PAL["cream"])
        d.line([(44, 90), (44, 80)], fill=PAL["yellow"])
    elif n == 3:
        # boss: huge mothership top, red lasers, small fighter below
        d.rectangle([0, 30, W, 40], fill=PAL["ink"])
        enemy(d, 64, 44, PAL["red"], PAL["yellow"], PAL["gray"], big=True)
        d.rectangle([40, 30, 88, 36], fill=PAL["gray"])
        d.rectangle([48, 27, 80, 31], fill=PAL["steel"])
        d.point((52, 33), fill=PAL["yellow"]); d.point((76, 33), fill=PAL["yellow"])
        for x in (34, 46, 82, 94):
            d.line([(x, 56), (x, 66)], fill=PAL["red"])
            d.line([(x, 72), (x, 80)], fill=PAL["pink"])
        for (x, y) in ((28, 84), (52, 72), (72, 82)):
            enemy(d, x, y, PAL["purple"], PAL["yellow"], PAL["violet"])
        burst(d, 72, 80, 7, PAL["orange"], PAL["cream"])
        asteroid(d, 104, 64, 6)
        ship(d, 56, 98, PAL["cyan"], PAL["blue"], PAL["white"], PAL["orange"])
        for yy in (90, 84, 78, 72):
            d.line([(60, yy), (60, yy - 2)], fill=PAL["cream"])
        d.line([(60, 78), (56, 62)], fill=PAL["cream"]); d.line([(64, 76), (70, 60)], fill=PAL["cream"])
    else:
        # ambient: calm teal space, big ringed planet, sleeping nebula, drifting ship, no bullets
        d.ellipse([86, 62, 124, 100], fill=PAL["cyan"])
        d.ellipse([92, 66, 116, 92], fill=PAL["mint"])
        d.arc([74, 74, 134, 92], 200, 340, fill=PAL["white"])
        d.arc([74, 74, 134, 92], 20, 160, fill=PAL["white"])
        for cy in (40, 44, 48):
            d.ellipse([8, cy, 40, cy + 8], fill=look["hi"])
            d.ellipse([24, cy - 4, 62, cy + 6], fill=look["mid"])
        d.ellipse([14, 42, 38, 50], fill=look["hi"])
        for i in range(12):
            d.point((12 + i * 5, 78 + (i % 3) * 4), fill=PAL["cyan"] if i % 2 else PAL["white"])
        d.ellipse([94, 38, 104, 48], fill=PAL["cream"])
        d.ellipse([97, 38, 106, 46], fill=look["mid"])
        ship(d, 40, 92, PAL["steel"], PAL["gray"], PAL["cyan"])
        d.line([(46, 90), (52, 88)], fill=look["star"])
        d.line([(26, 100), (34, 98)], fill=look["hi"])
    return img


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    out_path = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(f"space-shooter-demo-{n}.png")
    look = LOOKS[n]
    img = scene(n)
    big = img.resize((OUT, OUT), Image.NEAREST)
    bd = ImageDraw.Draw(big)
    # top band for the title
    bd.rectangle([0, 0, OUT, 96], fill=look["sky"])
    bd.rectangle([0, 96, OUT, 100], fill=look["accent"])
    f_big = ImageFont.truetype(str(FONT), 44)
    f_mid = ImageFont.truetype(str(FONT), 17)
    f_small = ImageFont.truetype(str(FONT), 13)
    title = "SPACE SHOOTER"
    tw = bd.textlength(title, font=f_big)
    tx, ty = (OUT - tw) // 2, 8
    for dx, dy in ((-3, 0), (3, 0), (0, -3), (0, 3), (-2, -2), (2, 2), (-2, 2), (2, -2)):
        bd.text((tx + dx, ty + dy), title, font=f_big, fill=PAL["ink"])
    bd.text((tx, ty), title, font=f_big, fill=PAL["white"] if n != 3 else PAL["cream"])
    sw = bd.textlength(look["sub"], font=f_mid)
    sx, sy = (OUT - sw) // 2, 62
    for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2)):
        bd.text((sx + dx, sy + dy), look["sub"], font=f_mid, fill=PAL["ink"])
    bd.text((sx, sy), look["sub"], font=f_mid, fill=look["accent"])
    # bottom tag
    bd.rectangle([0, OUT - 60, OUT, OUT], fill=PAL["ink"])
    bd.rectangle([0, OUT - 64, OUT, OUT - 60], fill=look["accent"])
    tag = look["tag"]
    tw2 = bd.textlength(tag, font=f_mid)
    bd.text(((OUT - tw2) // 2, OUT - 54), tag, font=f_mid, fill=look["accent"])
    nw = bd.textlength(look["note"], font=f_small)
    bd.text(((OUT - nw) // 2, OUT - 26), look["note"], font=f_small, fill=PAL["steel"])
    big.save(out_path, "PNG")
    print("art written", out_path, big.size, out_path.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
