#!/usr/bin/python3
"""Find and remove too-similar art and animation loops.

Every artwork on the sauna site must be clearly different. This module compares
scene, cast, title and image structure (difference hash). Too-similar art is
copied to dashboard/.backups first, then removed from the gallery index and the
live art folder. New art and new loops run the same check before they are kept.
"""
from __future__ import annotations

import datetime as dt
import json
import random
import re
import shutil
from pathlib import Path

from PIL import Image

_HERE = Path(__file__).resolve().parent


def _project_base(start: Path) -> Path:
    for p in (start, *start.parents):
        if (p / "hardcoded-music").is_dir():
            return p
    return start.parents[1] if len(start.parents) > 1 else start


PROJECT = _project_base(_HERE)
DASH = (PROJECT / "dashboard") if (PROJECT / "dashboard").is_dir() else _HERE
REPO_DIR = _HERE.parents[1] if len(_HERE.parents) > 1 else _HERE
GALLERY = PROJECT / "hardcoded-music" / "gallery"
CLONE_ART = PROJECT / "slave-workspace" / "ctrl-v-music-site" / "art"
if not CLONE_ART.is_dir():
    CLONE_ART = REPO_DIR / "art"
BACKUPS = DASH / ".backups"

# Keep one of each look: these stay when a duplicate group is cleaned.
KEEP_PRIORITY = (
    "NIGHT SAUNA", "WASTED", "LATIN CHIP", "NERVOUS PACK", "CAT-ASTROPHE",
    "DRUNK PACK PARTY", "KEEP 5 BEST", "FUNK CHIP", "METAL CHIP",
    "REGGAE CHIP", "SEA SHANTY CHIP",
)


def _norm(text) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).split())


def _cast_set(item: dict) -> set[str]:
    cast = item.get("cast") or []
    if isinstance(cast, str):
        cast = [cast]
    return {_norm(x) for x in cast if _norm(x)}


def _words(text) -> set[str]:
    return {w for w in _norm(text).split() if len(w) > 2}


def _title_overlap(a: dict, b: dict) -> float:
    wa, wb = _words(a.get("title")), _words(b.get("title"))
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / len(wa | wb)


def dhash(path: Path) -> int | None:
    """64-bit difference hash of an image, or None when unreadable."""
    try:
        img = Image.open(path).convert("L").resize((9, 8))
        px = list(img.getdata())
    except Exception:  # noqa: BLE001
        return None
    value = 0
    for y in range(8):
        for x in range(8):
            left = px[y * 9 + x]
            right = px[y * 9 + x + 1]
            value = (value << 1) | (1 if left > right else 0)
    return value


def _image_path(item: dict, folder: Path | None = None) -> Path | None:
    # Gallery entries keep "source" as the giver (for example "master") and the
    # picture name in "file"; loop items keep the picture name in "source".
    names = [str(v) for v in (item.get("source"), item.get("file")) if v]
    for base in [p for p in (folder, GALLERY, CLONE_ART / "anim", CLONE_ART) if p]:
        for name in names:
            p = Path(base) / name
            if p.is_file():
                return p
    return None


def compare(a: dict, b: dict, folder: Path | None = None) -> dict:
    """Return {similar, score, reasons} for two art items."""
    ca, cb = _cast_set(a), _cast_set(b)
    union = ca | cb
    cast_j = len(ca & cb) / len(union) if union else 0.0
    same_cast = bool(ca) and ca == cb
    scene_a, scene_b = _norm(a.get("scene_key")), _norm(b.get("scene_key"))
    same_scene = bool(scene_a) and scene_a == scene_b
    title_same = bool(_norm(a.get("title"))) and _norm(a.get("title")) == _norm(b.get("title"))
    title_overlap = _title_overlap(a, b)
    pa, pb = _image_path(a, folder), _image_path(b, folder)
    ha = dhash(pa) if pa else None
    hb = dhash(pb) if pb else None
    ham = bin(ha ^ hb).count("1") if ha is not None and hb is not None else None
    reasons = []
    # The same scene with a shared animal is only the same art when the
    # composition is close too. The maker now picks a layout family from the
    # seed (mirror, camera pan, horizon height, zoom), so two pieces of one
    # scene at a far distance are different pictures, not a repeat.
    close_layout = ham is None or ham <= 10
    if same_scene and cast_j >= 0.5 and close_layout:
        reasons.append(f"same scene ({scene_a}) and cast ({round(cast_j, 2)} overlap)")
    if same_scene and title_overlap >= 0.5 and close_layout:
        reasons.append(f"same scene ({scene_a}) and title")
    if same_cast and ham is not None and ham <= 14:
        reasons.append(f"same cast and close composition (dhash {ham}/64)")
    if same_scene and ham is not None and ham <= 10:
        reasons.append(f"same scene and close composition (dhash {ham}/64)")
    if title_same:
        reasons.append("same title")
    score = 0.0
    if same_scene:
        score += 0.4
    score += 0.4 * cast_j
    if ham is not None:
        score += max(0.0, (32 - ham) / 32.0) * 0.4
    if title_same:
        score = 1.0
    return {"similar": bool(reasons), "score": round(min(1.0, score), 3),
            "reasons": reasons, "dhash_hamming": ham, "cast_jaccard": round(cast_j, 2)}


def too_similar_to_existing(entry: dict, existing: list[dict], folder: Path | None = None) -> dict | None:
    """Best too-similar existing item for a new entry, or None when clearly different."""
    best = None
    for other in existing:
        if _norm(other.get("title")) == _norm(entry.get("title")) and other.get("kind") != "cover":
            continue
        if entry.get("kind") == "cover" and other.get("kind") == "cover" \
                and _norm(other.get("title")) == _norm(entry.get("title")):
            continue  # a cover remake replaces the old cover of the same song
        info = compare(entry, other, folder)
        if info["similar"] and (best is None or info["score"] > best["score"]):
            best = dict(info, other_title=other.get("title"), other_slug=other.get("slug"))
    return best


def find_groups(items: list[dict], folder: Path | None = None) -> list[list[dict]]:
    """Group items that are too similar to each other."""
    parent = list(range(len(items)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if compare(items[i], items[j], folder)["similar"]:
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[rj] = ri
    groups: dict[int, list[dict]] = {}
    for i, item in enumerate(items):
        groups.setdefault(find(i), []).append(item)
    return [g for g in groups.values() if len(g) > 1]


def choose_removals(items: list[dict], folder: Path | None = None,
                    priority: tuple[str, ...] = KEEP_PRIORITY) -> list[dict]:
    """Return the too-similar items to delete; one look per group is kept."""
    rank = {_norm(title): i for i, title in enumerate(priority)}
    ordered = sorted(items, key=lambda it: (
        rank.get(_norm(it.get("title")), len(rank) + 1),
        str(it.get("made_at") or it.get("created") or ""),
        _norm(it.get("title")),
    ))
    kept = []
    removed = []
    for it in ordered:
        if any(compare(it, other, folder)["similar"] for other in kept):
            removed.append(it)
        else:
            kept.append(it)
    return removed


def backup_files(paths: list[Path], record: dict, label: str = "art-similar") -> Path:
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = BACKUPS / f"{label}-{stamp}"
    n = 1
    while dest.exists():
        n += 1
        dest = BACKUPS / f"{label}-{stamp}-{n}"
    dest.mkdir(parents=True, exist_ok=True)
    copied = []
    for path in paths:
        path = Path(path)
        if not path.is_file():
            continue
        target = dest / path.name
        k = 2
        while target.exists():
            target = dest / f"{path.stem}-{k}{path.suffix}"
            k += 1
        shutil.copy2(path, target)
        copied.append(str(target))
    meta = dict(record)
    meta["backup_dir"] = str(dest)
    meta["files"] = copied
    meta["at"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    (dest / "removed.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False) + "\n",
                                       encoding="utf-8")
    return dest


def backup_new_art(entry: dict, file_path: Path, info: dict) -> Path:
    return backup_files([file_path], {
        "reason": info.get("reasons") or [], "title": entry.get("title"),
        "slug": entry.get("slug"), "entry": entry, "kind": "new-art-too-similar",
    }, label="art-similar-auto")


def different_prompt(original: str = "", used_titles: list[str] | None = None,
                     now: dt.datetime | None = None) -> str:
    """A randomized different prompt: new scene, cast, season, time, mood, funny line."""
    try:
        import art_variety as av
        scenes = list(av.SCENE_KEYS)
        labels = av.SCENE_LABELS
        funny = list(av._ALL_FUNNY)
    except Exception:  # noqa: BLE001
        scenes = ["night_sauna", "day_lake", "cat_roof", "campfire", "snow_fight",
                  "ice_fishing", "aurora_sky", "bus_stop_snow"]
        labels = {k: k.replace("_", " ") for k in scenes}
        funny = ["ONE MORE SAUNA ROUND", "THE DOCK IS A BAR NOW", "CATS ON THE ROOF AGAIN"]
    rng = random.Random()
    used = " ".join(str(t or "").lower() for t in (used_titles or []))
    picks = [s for s in scenes if labels.get(s, s).lower().split()[0] not in used] or scenes
    scene = rng.choice(picks)
    casts = (("white husky", "brown owl"), ("brown owl", "grey cat"), ("dog pack", "puppies"),
             ("white husky", "grey cat"), ("dog pack", "grey cat"), ("white husky", "puppies"))
    cast = ", ".join(rng.choice(casts))
    season = rng.choice(("winter", "spring", "summer", "autumn"))
    when = rng.choice(("sunrise", "noon", "dusk", "midnight", "golden hour"))
    mood = rng.choice(("happy", "calm", "wild", "silly", "cozy"))
    line = rng.choice(funny)
    return (f"{labels.get(scene, scene)} scene, {cast}, {season} {when}, {mood} mood, "
            f"pixel art, funny: \"{line}\"")


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def _loop_files(anim_dir: Path, item: dict) -> list[Path]:
    out = []
    for meta in (item.get("files") or {}).values():
        name = meta.get("name") if isinstance(meta, dict) else ""
        if name:
            out.append(anim_dir / name)
    return out


def cleanup_sauna_art(apply: bool = False, clone_art: Path | None = None,
                      gallery: Path | None = None, backup_root: Path | None = None) -> dict:
    """Find too-similar art on the sauna site, back it up and remove it."""
    clone_art = Path(clone_art or CLONE_ART)
    gallery = Path(gallery or GALLERY)
    anim_dir = clone_art / "anim"
    index_path = anim_dir / "index.json"
    data = _read_json(index_path, {})
    items = [dict(v, slug=k) for k, v in (data.get("items") or {}).items() if isinstance(v, dict)]
    removed = choose_removals(items, anim_dir)
    report = {
        "checked": len(items),
        "kept": [it.get("title") for it in items if it not in removed],
        "removed": [{"title": it.get("title"), "slug": it.get("slug"),
                     "scene_key": it.get("scene_key")} for it in removed],
        "backup_dir": None,
    }
    pairs = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            info = compare(items[i], items[j], anim_dir)
            if info["similar"]:
                pairs.append({"a": items[i].get("title"), "b": items[j].get("title"),
                              "reasons": info["reasons"]})
    report["similar_pairs"] = pairs
    if not removed or not apply:
        return report
    backup_paths = [index_path]
    gallery_index = gallery / "anim" / "index.json"
    if gallery_index.is_file():
        backup_paths.append(gallery_index)
    gallery_plain = gallery / "index.json"
    if gallery_plain.is_file():
        backup_paths.append(gallery_plain)
    for it in removed:
        backup_paths.extend(_loop_files(anim_dir, it))
        backup_paths.extend(_loop_files(gallery / "anim", it))
        for base in (gallery, clone_art / "anim", clone_art):
            src = base / str(it.get("source") or "")
            if str(it.get("source") or "") and src.is_file():
                backup_paths.append(src)
    removed_slugs = {it.get("slug") for it in removed}
    removed_titles = {_norm(it.get("title")) for it in removed}
    dest = backup_files(backup_paths, {"reason": "too similar art on sauna site",
                                       "removed": report["removed"],
                                       "similar_pairs": pairs}, label="art-similar")
    # Remove from live anim index.
    data["items"] = {k: v for k, v in (data.get("items") or {}).items() if k not in removed_slugs}
    data["updated"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    _write_json(index_path, data)
    # Remove from local gallery anim index.
    if gallery_index.is_file():
        gdata = _read_json(gallery_index, {})
        gdata["items"] = {k: v for k, v in (gdata.get("items") or {}).items()
                          if k not in removed_slugs}
        gdata["updated"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        _write_json(gallery_index, gdata)
    # Remove from the local gallery index (arts list) and delete site files.
    if gallery_plain.is_file():
        plain = _read_json(gallery_plain, {})
        arts = plain.get("arts") if isinstance(plain.get("arts"), list) else []
        plain["arts"] = [a for a in arts if _norm(a.get("title")) not in removed_titles
                         and _norm(a.get("title")) not in {_norm(t) for t in removed_titles}]
        plain["updated"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        _write_json(gallery_plain, plain)
    for it in removed:
        for p in _loop_files(anim_dir, it) + _loop_files(gallery / "anim", it):
            try:
                if p.is_file():
                    p.unlink()
            except OSError:
                pass
        for base in (gallery, clone_art / "anim", clone_art):
            src = base / str(it.get("source") or "")
            if str(it.get("source") or "") and src.is_file():
                try:
                    src.unlink()
                except OSError:
                    pass
    report["backup_dir"] = str(dest)
    return report


def main() -> int:
    report = cleanup_sauna_art(apply="--apply" in __import__("sys").argv)
    print(json.dumps(report, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
