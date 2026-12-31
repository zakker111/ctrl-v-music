"""Style reference pack and checks for the Night Sauna Radio original art.

The 7 first covers in hardcoded-music/originals/ are the original style.
This module reads their pixels once, stores a small reference (palette, ink,
bubble, cabin and moon colours) and lets the art maker score and check new art
against that style. It never changes the originals.
"""
from __future__ import annotations

import json
from pathlib import Path
from collections import Counter

from PIL import Image

_HERE = Path(__file__).resolve().parent


def _project_base(start: Path) -> Path:
    for p in (start, *start.parents):
        if (p / "hardcoded-music").is_dir():
            return p
    return start.parents[1] if len(start.parents) > 1 else start


ROOT = _project_base(_HERE)
BASE = (ROOT / "dashboard") if (ROOT / "dashboard").is_dir() else _HERE
ORIGINALS_DIR = ROOT / "hardcoded-music" / "originals"
REFERENCE_NAMES = (
    "cover-front.png", "cover-pack.png", "cover-cat.png", "cover-back.png",
    "cover-passed.png", "cover-wasted.png", "cover-lastcall.png",
)
REFERENCE_PATH = BASE / ".state" / "art-style-reference.json"

STYLE_THRESHOLD = 0.55
BUBBLE_LIGHT = 200  # luminance floor for a bubble pixel

# Real style rules read from the 7 originals (300 x 300 grid, 10x upscale):
# 1. Framing: tiny gold "SAUNA / BEER / SOUL" tag, big cream CTRL-V, amber
#    NIGHT SAUNA RADIO line at the top; cream caption on a dark bottom band.
# 2. Sky: deep navy to mauve dithered gradient, dense small stars, a few
#    four-point sparkles, one big cream moon (or sun) top-right with crater
#    marks, a dark face, a dithered glow halo and a purple cloud wisp.
# 3. Ground: dark teal green lake-shore grass with dithered flecks, tufts,
#    a dirt path, snowy yard in winter scenes, dark pines in three layers.
# 4. Cabin: log cabin on the left, shingle roof with moss, glowing amber
#    four-pane window with warm glow, door with white up arrow, brick chimney
#    and a diagonal chain of purple smoke puffs, boombox, log pile, stump.
# 5. Props: brown and green bottles with cream labels, green/red/blue cans,
#    amber spills with foam, party cone hats, foam moustaches, music notes,
#    scattered bottles and cans across the foreground.
# 6. Characters: bold shaded white husky, round brown owl, grey striped cat,
#    brown-and-white puppies; 1-2 friends per scene, not always the pack.
# 7. Text: chunky 5x7 pixel font with dark drop shadow; comic bubbles are
#    cream with a dark border and a tail pointing at the animal speaker.
STYLE_RULES = (
    "framing: gold tag, cream CTRL-V, amber radio line, cream bottom caption",
    "sky: navy to mauve dither, dense stars, big moon/sun with halo and wisp",
    "cabin: log walls, mossy shingle roof, amber window glow, purple smoke",
    "ground: dithered grass, tufts, dirt path, three pine layers",
    "props: bottles, cans, spills, foam, hats, notes, sparkles",
    "cast: 1-2 animal friends from husky, owl, cat, puppies",
    "text: chunky pixel font with shadow; cream bubbles with speaker tails",
)


def _quantize(c, step=32):
    return tuple((v // step) * step for v in c[:3])


def _dominant_colors(img: Image.Image, n=12, step=32) -> list[list[int]]:
    small = img.convert("RGB").resize((64, 64), Image.NEAREST)
    counts = Counter()
    for px in small.getdata():
        counts[_quantize(px, step)] += 1
    out = []
    for color, cnt in counts.most_common(n):
        out.append([int(color[0]), int(color[1]), int(color[2]), int(cnt)])
    return out


def _darkest(colors):
    return min(colors, key=lambda c: (c[0] + c[1] + c[2]))[:3]


def _lightest(colors):
    return max(colors, key=lambda c: (c[0] + c[1] + c[2]))[:3]


def build_reference() -> dict:
    """Read the 7 originals and store their style numbers."""
    palettes = []
    all_colors = Counter()
    for name in REFERENCE_NAMES:
        path = ORIGINALS_DIR / name
        if not path.is_file():
            continue
        img = Image.open(path).convert("RGB")
        dom = _dominant_colors(img, n=16, step=16)
        palettes.append({"file": name, "size": list(img.size),
                        "dominant": dom})
        for c in dom:
            all_colors[tuple(c[:3])] += c[3]
    top = all_colors.most_common(16)
    top_colors = [[c[0], c[1], c[2], int(n)] for c, n in top]
    ink = _darkest(top_colors)
    bubble = _lightest(top_colors)
    # moon face color: a warm yellow among top colors
    moon = None
    for c, n in top:
        if c[0] > 180 and c[1] > 140 and c[2] < 120:
            moon = [c[0], c[1], c[2]]
            break
    if moon is None:
        moon = [220, 180, 90]
    ref = {
        "files": [p["file"] for p in palettes],
        "size": [3000, 3000],
        "palette": top_colors,
        "ink": list(ink),
        "bubble": list(bubble),
        "moon": moon,
        "threshold": STYLE_THRESHOLD,
    }
    REFERENCE_PATH.parent.mkdir(parents=True, exist_ok=True)
    REFERENCE_PATH.write_text(json.dumps(ref, indent=2), encoding="utf-8")
    return ref


def load_reference() -> dict:
    if not REFERENCE_PATH.is_file():
        return build_reference()
    try:
        return json.loads(REFERENCE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return build_reference()


def _color_distance(a, b):
    return ((a[0]-b[0])**2 + (a[1]-b[1])**2 + (a[2]-b[2])**2) ** 0.5


def style_score(image: Image.Image) -> float:
    """Return 0..1 closeness of image to the original style palette."""
    ref = load_reference()
    pal = ref["palette"]
    ref_colors = [c[:3] for c in pal]
    if not ref_colors:
        return 0.0
    small = image.convert("RGB").resize((64, 64), Image.NEAREST)
    total = 0
    dist_sum = 0.0
    for px in small.getdata():
        total += 1
        nearest = min(_color_distance(px, rc) for rc in ref_colors)
        # normalize by max possible distance ~441
        dist_sum += min(nearest / 441.0, 1.0)
    if total == 0:
        return 0.0
    mean_dist = dist_sum / total
    return max(0.0, min(1.0, 1.0 - mean_dist))


def _is_light(px):
    return (px[0] + px[1] + px[2]) / 3.0 >= BUBBLE_LIGHT


def _is_bubble_cream(px):
    """True for the warm cream of a comic bubble, not white/blue snow or cloud."""
    r, g, b = px[0], px[1], px[2]
    return 226 <= r <= 252 and 220 <= g <= 248 and 200 <= b <= 236 and (r - b) >= 8


def _cream_fraction(small, comp) -> float:
    if not comp:
        return 0.0
    n = sum(1 for (x, y) in comp if _is_bubble_cream(small.getpixel((x, y))))
    return n / float(len(comp))


def _near_dark(small, comp, radius=8):
    """True if any pixel of comp is within radius of a dark pixel."""
    w, h = small.size
    for (bx, by) in comp:
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                nx, ny = bx + dx, by + dy
                if 0 <= nx < w and 0 <= ny < h:
                    px = small.getpixel((nx, ny))
                    if (px[0] + px[1] + px[2]) / 3.0 < 90:
                        return True
    return False


def bubble_check(image: Image.Image) -> dict:
    """Check that every cream bubble region is near a dark sprite.

    Returns dict: ok (bool), count (int), issues (list[str]).
    """
    small = image.convert("RGB").resize((128, 128), Image.NEAREST)
    w, h = small.size
    seen = [[False] * w for _ in range(h)]
    components = []
    for y in range(h):
        for x in range(w):
            if seen[y][x] or not _is_light(small.getpixel((x, y))):
                seen[y][x] = True
                continue
            stack = [(x, y)]
            comp = []
            seen[y][x] = True
            while stack:
                cx, cy = stack.pop()
                comp.append((cx, cy))
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if (0 <= nx < w and 0 <= ny < h and not seen[ny][nx]
                            and _is_light(small.getpixel((nx, ny)))):
                        seen[ny][nx] = True
                        stack.append((nx, ny))
            if len(comp) >= 20 and _cream_fraction(small, comp) >= 0.5:
                components.append(comp)
    issues = []
    for i, comp in enumerate(components):
        cx = sum(p[0] for p in comp) // len(comp)
        cy = sum(p[1] for p in comp) // len(comp)
        if not _near_dark(small, comp):
            issues.append(f"bubble {i + 1} at ({cx},{cy}) has no nearby animal sprite")
    return {"ok": not issues, "count": len(components), "issues": issues}
