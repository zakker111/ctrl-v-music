#!/usr/bin/env python3
"""Push guard for ctrl-v-music.

Every push to ctrl-v-music must go through this script. It refuses the push
when the new index.html is unsafe:
  - smaller than 50 KB
  - contains the word PLACEHOLDER
  - has fewer class="scorecard" cards than origin/main minus the exact cards
    the push intends to remove.

Usage:
  python3 guard_push.py [--index PATH] [--removed a,b,...] [--removed-file FILE]
                       [--baseline-ref REF] [--baseline-file PATH]
Exit 0 = safe to push. Exit 1 = refused (reason printed).
"""
import argparse
import os
import subprocess
import sys

MIN_BYTES = 50000
CARD_TOKEN = 'class="scorecard"'


def count_cards(text):
    return text.count(CARD_TOKEN)


def load_text(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def baseline_html(ref, baseline_file):
    if baseline_file:
        return load_text(baseline_file)
    # read from git
    proc = subprocess.run(
        ["git", "show", f"{ref}:index.html"],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        # try from the repo root / current dir
        raise SystemExit(f"guard: cannot read baseline {ref}:index.html: {proc.stderr.strip()}")
    return proc.stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", default="index.html")
    ap.add_argument("--removed", default="", help="comma-separated card ids being removed")
    ap.add_argument("--removed-file", default="", help="file with one card id per line")
    ap.add_argument("--baseline-ref", default="origin/main")
    ap.add_argument("--baseline-file", default="")
    args = ap.parse_args()

    removed = [x.strip() for x in args.removed.split(",") if x.strip()]
    if args.removed_file:
        with open(args.removed_file, encoding="utf-8") as f:
            removed += [line.strip() for line in f if line.strip()]
    removed = list(dict.fromkeys(removed))

    new_text = load_text(args.index)
    new_size = os.path.getsize(args.index)

    try:
        base_text = baseline_html(args.baseline_ref, args.baseline_file)
    except SystemExit as e:
        print(e)
        return 1

    base_cards = count_cards(base_text)
    new_cards = count_cards(new_text)

    # how many of the intended removals actually exist on baseline
    actually_removed = 0
    for rid in removed:
        if rid and rid in base_text:
            actually_removed += 1
    minimum = base_cards - actually_removed
    if minimum < 0:
        minimum = 0

    problems = []
    if new_size < MIN_BYTES:
        problems.append(f"index.html is too small ({new_size} bytes < {MIN_BYTES})")
    if "placeholder" in new_text.lower():
        problems.append("index.html contains PLACEHOLDER")
    if new_cards < minimum:
        problems.append(
            f"too few cards: {new_cards} < {minimum} "
            f"(baseline {base_cards} minus {actually_removed} removed)"
        )

    if problems:
        for p in problems:
            print("GUARD REFUSED:", p)
        return 1
    print(f"GUARD OK: size={new_size} cards={new_cards} (min {minimum})")
    return 0


if __name__ == "__main__":
    sys.exit(main())