#!/usr/bin/env python3
"""Rebuild the Song log and Art log cards in index.html from real repo files.

The Song log lists every song card on the page, newest first. The Art log lists
every file in art/ (stills, loops and original art), newest first, with its real
size. Time stamps come from real data: song card data and audio file names, the
art index files (created and made_at), the page card data, art file names, then
git file dates and the file date on disk.

Run from the repo root:
  python3 makers/page/build_logs.py
  python3 makers/page/build_logs.py --index index.html --site-dir .
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import ctrlv_page as cp  # noqa: E402

REPO_DIR = HERE.parents[1] if len(HERE.parents) > 1 else HERE


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Rebuild the Song log and Art log cards")
    ap.add_argument("--index", default=str(REPO_DIR / "index.html"))
    ap.add_argument("--site-dir", default=str(REPO_DIR))
    args = ap.parse_args(argv)
    index = Path(args.index)
    site = Path(args.site_dir)
    html_text = index.read_text(encoding="utf-8")
    _section, n_songs, n_arts = cp._log_cards_inner(html_text, site)
    if cp.LOG_CARDS_START in html_text and cp.LOG_CARDS_END in html_text:
        new_text = cp.refresh_log_cards(html_text, site)
    else:
        block, _n_songs, _n_arts = cp.log_cards_section(html_text, site)
        html_text = cp._ensure_log_css(html_text)
        anchor = "</header>"
        pos = html_text.find(anchor)
        if pos == -1:
            raise SystemExit("build_logs: no </header> in index.html")
        pos += len(anchor)
        new_text = html_text[:pos] + "\n" + block + html_text[pos:]
    if new_text == html_text:
        print(f"logs unchanged: {n_songs} songs, {n_arts} art files -> {index}")
        return 0
    index.write_text(new_text, encoding="utf-8")
    print(f"logs updated: {n_songs} songs, {n_arts} art files -> {index}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
