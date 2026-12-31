#!/usr/bin/python3
"""CTRL-C page order, page text and the clean log page.

The CTRL-C page always shows: page text first, then new songs (newest first),
then all art pieces (newest first), then the old songs.  ``order_page`` is
idempotent and only changes pages that carry the CTRL-V order marker.  The
same order is also kept by a small inline script, so later song or art adds
keep the order.  ``build_log_page`` writes the clean, short, newest-first log
page that the log link on the page opens.
"""
from __future__ import annotations

import datetime as dt
import html as html_lib
import json
import re
import subprocess
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parent
_HERE = CODE_DIR


def _find_project(start: Path) -> Path | None:
    for p in (start, *start.parents):
        if (p / "hardcoded-music").is_dir() and (p / "slave-workspace" / "ctrl-v-music-site").is_dir():
            return p
    return None


REPO_DIR = _HERE.parents[1] if len(_HERE.parents) > 1 else _HERE
_PROJECT = _find_project(_HERE)
if _PROJECT is not None:
    MUSIC_DIR = _PROJECT / "hardcoded-music"
    CLONE_DIR = _PROJECT / "slave-workspace" / "ctrl-v-music-site"
else:
    MUSIC_DIR = REPO_DIR
    CLONE_DIR = REPO_DIR
LOGS_DIR = MUSIC_DIR / "logs"
STUDIO_DIR = MUSIC_DIR / "studio"
SITE_URL = "https://zakker111.github.io/ctrl-v-music/"

ORDER_MARKER = "<!-- CTRLV-ORDER:1 -->"
ORIG_SLOT = "<!-- ORIGINALITY-SLOT -->"
ART_SLOT = "<!-- ART-SLOT -->"
LOG_PAGE = "log.html"
LOG_LINK = (
    '<p id="log-link" style="margin:8px 0 0;font-size:0.9rem">'
    f'<a href="{LOG_PAGE}" style="color:#9fe3ff;text-decoration:none;font-weight:700">'
    'OPEN LOG PAGE \u2192</a> <span style="color:#9aa6bd">\u00b7 clean log, short lines, newest first</span></p>'
)
VIDEO_NOTE_LINE = (
    '<p style="margin:6px 0 0;color:#9aa6bd;font-size:0.9rem">'
    'Full music video: best bangers play at the bottom of this page.</p>\n'
)
PAGE_TEXT = (
    '  <section id="page-text" style="margin:10px 4px 18px;padding:12px 16px;'
    'background:linear-gradient(180deg,#1b2131,#141824);border:1px solid #262e42;border-radius:16px">\n'
    '    <p style="margin:0;color:#eef1f7;font-size:0.98rem;line-height:1.5">'
    'New songs first. Then all the art. Then the old songs. Newest first.</p>\n'
    f'    {VIDEO_NOTE_LINE}'
    f'    {LOG_LINK}\n'
    '  </section>'
)
VIDEO_SECTION_START = "<!-- CTRLV-VIDEO-START -->"
VIDEO_SECTION_END = "<!-- CTRLV-VIDEO-END -->"
VIDEO_NAME = "ctrl-v-best-bangers.mp4"
VIDEO_MP4 = f"video/{VIDEO_NAME}"
VIDEO_POSTER = "video/ctrl-v-best-bangers-poster.jpg"
VIDEO_MARKER = "<!-- CTRLV-VIDEO:1 -->"
# Exact facts of the render in video/ctrl-v-best-bangers.mp4.  Keep them in
# step with the file so the page never shows stale figures.
VIDEO_DURATION_TEXT = "20:24"
VIDEO_SIZE_TEXT = "103.3 MB (98.52 MiB, 103,302,241 bytes)"
VIDEO_SECTION = (
    f'  {VIDEO_MARKER}\n'
    f'  {VIDEO_SECTION_START}\n'
    '  <section id="video-section" data-ctrlv-section="video-section">\n'
    '  <h2 class="section-title" style="margin-top:22px">CTRL-V \u2014 best bangers (full music video)</h2>\n'
    '  <div style="margin:0 4px;padding:10px;background:linear-gradient(180deg,#1b2131,#141824);'
    'border:1px solid #262e42;border-radius:18px">\n'
    '    <video id="ctrlv-video" controls playsinline preload="metadata" width="1920" height="1080"\n'
    f'      poster="{VIDEO_POSTER}"\n'
    '      style="display:block;width:100%;height:auto;aspect-ratio:16/9;background:#05070c;'
    'border-radius:12px;border:1px solid #2c3650">\n'
    f'      <source src="{VIDEO_MP4}" type="video/mp4">\n'
    f'      <a href="{VIDEO_MP4}" download="{VIDEO_NAME}" style="color:#9fe3ff">'
    'Download the CTRL-V best bangers video (MP4)</a>\n'
    '    </video>\n'
    '  </div>\n'
    '  <div style="display:flex;flex-wrap:wrap;align-items:center;gap:12px;margin:10px 4px 0">\n'
    f'    <a id="ctrlv-video-download" href="{VIDEO_MP4}" download="{VIDEO_NAME}" '
    'style="display:inline-block;padding:12px 18px;background:linear-gradient(180deg,#6ef2a4,#35d98a);'
    'color:#06101a;font-weight:800;font-size:0.95rem;letter-spacing:0.03em;border-radius:12px;'
    'text-decoration:none;box-shadow:0 4px 14px rgba(110,242,164,0.25)">\u2b07 DOWNLOAD VIDEO \u00b7 MP4</a>\n'
    f'    <a href="{VIDEO_MP4}" style="color:#9fe3ff;text-decoration:none;font-weight:700">OPEN MP4 \u2197</a>\n'
    f'    <span style="color:#9aa6bd;font-size:0.86rem">saves {VIDEO_NAME} \u00b7 upload it straight to YouTube</span>\n'
    '  </div>\n'
    '  <p style="margin:8px 4px 0;color:#9aa6bd;font-size:0.9rem">11 master-rated 4\u20135 songs '
    f'back to back \u00b7 {VIDEO_DURATION_TEXT} \u00b7 {VIDEO_SIZE_TEXT} \u00b7 AI ALERT intro \u00b7 '
    '1080p 30 fps \u00b7 AAC 256k \u00b7 audio at \u221214 LUFS</p>\n'
    '  </section>\n'
    f'  {VIDEO_SECTION_END}'
)
ORDER_JS = """<script id="ctrlv-order-js">
/* CTRLV-ORDER-JS: keep new songs newest first, then art, then old songs */
(function () {
  function stamp(el) {
    var s = (el.getAttribute('data-slug') || el.id || '') + ' ' + (el.getAttribute('data-created') || el.getAttribute('data-date') || '');
    var m = s.match(/(\\d{4})-(\\d{2})-(\\d{2})[T ](\\d{2}):(\\d{2})/);
    if (m) return m[1] + m[2] + m[3] + m[4] + m[5];
    m = s.match(/(\\d{4})(\\d{2})(\\d{2})-(\\d{2})(\\d{2})(\\d{2})/);
    if (m) return m[1] + m[2] + m[3] + m[4] + m[5] + m[6];
    m = s.match(/(\\d{4})-(\\d{2})-(\\d{2})/);
    if (m) return m[1] + m[2] + m[3] + '000000';
    return '';
  }
  function sortNewest(box, sel) {
    if (!box) return;
    var items = Array.prototype.slice.call(box.querySelectorAll(sel));
    if (items.length < 2) return;
    items.sort(function (a, b) { return stamp(b).localeCompare(stamp(a)); });
    items.forEach(function (it) { box.appendChild(it); });
  }
  function order() {
    sortNewest(document.getElementById('slave-songs'), 'section.song');
    sortNewest(document.getElementById('slave-art'), 'figure.art-card');
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', order);
  else order();
})();
</script>"""


def _extract_div(html: str, open_idx: int) -> tuple[str, int, int]:
    """Return (div html, start, end) for the balanced div at open_idx."""
    depth = 0
    pos = open_idx
    for m in re.finditer(r"<div\b|</div\s*>", html[open_idx:]):
        token = m.group(0)
        at = open_idx + m.start()
        end = open_idx + m.end()
        if token.startswith("</"):
            depth -= 1
            if depth == 0:
                return html[open_idx:end], open_idx, end
        else:
            depth += 1
        pos = end
    return html[open_idx:], open_idx, len(html)


def _extract_slave_section(main: str) -> tuple[str, str, str]:
    """Pull the Slave songs heading+list out of main. Returns (card-list div, section html, rest)."""
    m = re.search(r'[ \t]*<h2 class="section-title">[^<]*Slave songs[^<]*</h2>\s*'
                  r'<div class="list" id="slave-songs">', main, re.S)
    if not m:
        return "", "", main
    div_open = main.index('<div', m.start())
    _div, d_start, d_end = _extract_div(main, div_open)
    section = main[m.start():d_end]
    rest = main[:m.start()] + main[d_end:]
    return _div, section, rest


def _card_stamp(card: str) -> str:
    source = card[:600]
    m = re.search(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}):(\d{2})", source)
    if m:
        return m.group(1).replace("-", "") + m.group(2) + m.group(3)
    m = re.search(r"(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})", source)
    if m:
        return "".join(m.groups())
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", source)
    if m:
        return "".join(m.groups()) + "000000"
    return ""


def _sort_cards(div_html: str) -> str:
    """Sort the direct section.song cards in a list div, newest first."""
    open_m = re.match(r'\s*<div class="list" id="slave-songs">', div_html)
    if not open_m:
        return div_html
    inner_start = open_m.end()
    inner_end = div_html.rfind("</div>")
    inner = div_html[inner_start:inner_end]
    marker = re.search(r"[ \t]*<!-- SLAVE-CARDS -->\n?", inner)
    cards: list[str] = []
    pos_rest = []
    body = inner
    spans = []
    for m in re.finditer(r'<section class="song\b.*?</section>', body, re.S):
        spans.append((m.start(), m.end()))
        cards.append(m.group(0))
    if not cards:
        return div_html
    leftover = []
    last = 0
    for a, b in spans:
        leftover.append(body[last:a])
        last = b
    leftover.append(body[last:])
    head = '  <div class="list" id="slave-songs">\n    <!-- SLAVE-CARDS -->\n'
    ordered = sorted(cards, key=_card_stamp, reverse=True)
    body = "\n\n".join(c.strip("\n") for c in ordered)
    return head + body + "\n  </div>"


def _sort_art_cards(block: str) -> str:
    """Order figure.art-card items inside the gallery block newest first."""
    spans = [(m.start(), m.end(), m.group(0))
             for m in re.finditer(r'<figure class="art-card\b.*?</figure>', block, re.S)]
    if len(spans) < 2:
        return block

    def key(text):
        text = text[:400]
        m = re.search(r'data-created="([^"]+)"', text)
        if m:
            return m.group(1)
        m = re.search(r"(\d{4}-\d{2}-\d{2})", text)
        return (m.group(1) + "T00:00:00") if m else ""

    ordered = sorted([s[2] for s in spans], key=key, reverse=True)
    out = []
    last = 0
    first = spans[0][0]
    out.append(block[:first])
    out.append("\n    ".join(ordered))
    out.append(block[spans[-1][1]:])
    return "".join(out)


def _unwrap_section(html: str, sid: str) -> str:
    """Remove one <section id="sid"> wrapper, keeping its inner html."""
    m = re.search(r'[ \t]*<section\b[^>]*\bid="%s"[^>]*>' % re.escape(sid), html)
    if not m:
        return html
    depth = 1
    pos = m.end()
    close_start = close_end = len(html)
    for tag in re.finditer(r"<section\b[^>]*>|</section\s*>", html[m.end():]):
        if tag.group(0).startswith("</"):
            depth -= 1
            if depth == 0:
                close_start = m.end() + tag.start()
                close_end = m.end() + tag.end()
                break
        else:
            depth += 1
    return html[:m.start()] + html[m.end():close_start] + html[close_end:]


def order_page(html_text: str) -> str:
    """Put page text first, then new songs, then all art, then old songs."""
    if ORDER_MARKER not in html_text:
        return html_text
    m_main = re.search(r"<main\b[^>]*>", html_text)
    end_main = html_text.rfind("</main>")
    if not m_main or end_main == -1:
        return html_text
    head = html_text[:m_main.end()]
    main = html_text[m_main.end():end_main]
    tail = html_text[end_main:]

    # Pull out the footer and the pieces we place explicitly.
    footer_m = re.search(r"[ \t]*<footer>.*?</footer>", main, re.S)
    footer = footer_m.group(0) if footer_m else ""
    if footer_m:
        main = main[:footer_m.start()] + main[footer_m.end():]

    header_m = re.search(r"[ \t]*<header>.*?</header>", main, re.S)
    header = header_m.group(0) if header_m else ""
    if header_m:
        main = main[:header_m.start()] + main[header_m.end():]

    # Pull out the video section so it always sits at the bottom.  It is
    # rebuilt from VIDEO_SECTION (player, download button, note) so every
    # page keeps the newest version.  Without the video files on disk the
    # block and the page-text note stay out, so a song job cannot publish
    # an empty player.
    video_m = re.search(r"[ \t]*(?:" + re.escape(VIDEO_MARKER) + r"[ \t]*\n?[ \t]*)?"
                        + re.escape(VIDEO_SECTION_START) + r".*?" + re.escape(VIDEO_SECTION_END),
                        main, re.S)
    if video_m:
        main = main[:video_m.start()] + main[video_m.end():]
    video_ready = (CLONE_DIR / VIDEO_MP4).is_file() and (CLONE_DIR / VIDEO_POSTER).is_file()
    video_block = VIDEO_SECTION if video_ready else ""
    page_text = PAGE_TEXT if video_ready else PAGE_TEXT.replace(VIDEO_NOTE_LINE, "")

    # Unwrap our own section wrappers from a previous pass so reordering is idempotent.
    for sid in ("new-songs", "art-gallery", "old-songs"):
        main = _unwrap_section(main, sid)

    # Drop the old page-text block and the old inline order script.
    main = re.sub(r'[ \t]*<section id="page-text".*?</section>\s*', "\n", main, flags=re.S)
    head = re.sub(r'<script id="ctrlv-order-js">.*?</script>\s*', "", head + "", flags=re.S)
    tail = re.sub(r'<script id="ctrlv-order-js">.*?</script>\s*', "", tail, flags=re.S)
    main = re.sub(r'<script id="ctrlv-order-js">.*?</script>\s*', "", main, flags=re.S)

    log_m = re.search(r"[ \t]*" + re.escape(LOG_CARDS_START) + r".*?" + re.escape(LOG_CARDS_END),
                      main, re.S)
    if log_m:
        log_block = log_m.group(0).strip("\n ")
        main = main[:log_m.start()] + main[log_m.end():]
    else:
        log_block = ""

    orig_m = re.search(r"[ \t]*<!-- ORIGINALITY-TOP:START -->.*?<!-- ORIGINALITY-TOP:END -->", main, re.S)
    orig_block = orig_m.group(0).strip() if orig_m else ""
    if orig_m:
        main = main[:orig_m.start()] + main[orig_m.end():]
    main = main.replace(ORIG_SLOT, "").replace(ART_SLOT, "").replace(ORDER_MARKER, "")

    gallery_m = re.search(r"[ \t]*<!-- SLAVE-ART-GALLERY-START -->.*?<!-- SLAVE-ART-GALLERY-END -->", main, re.S)
    if gallery_m:
        gallery = gallery_m.group(0).strip("\n ")
        main = main[:gallery_m.start()] + main[gallery_m.end():]
        gallery = _sort_art_cards(gallery)
    else:
        gallery = ART_SLOT

    slave_div, _slave_section, main = _extract_slave_section(main)
    if slave_div:
        slave_div = _sort_cards(slave_div)
    else:
        slave_div = ('<div class="list" id="slave-songs">\n'
                     '    <!-- SLAVE-CARDS -->\n  </div>')

    old_content = main.strip("\n")
    old_content = re.sub(r'^\s*<h2 class="section-title">Old songs</h2>\s*', "", old_content, count=1)
    old_content = "\n".join(line.strip() for line in old_content.splitlines() if line.strip())
    old_content = re.sub(r"\n{2,}", "\n", old_content).strip("\n")
    # The old songs wrapper gets its own clean heading and the originality slot.
    old_block = (
        '  <section id="old-songs" data-ctrlv-section="old-songs">\n'
        '  <h2 class="section-title">Old songs</h2>\n'
        f'  {ORIG_SLOT}\n'
        + (orig_block + "\n" if orig_block else "")
        + old_content + "\n  </section>"
    )
    new_block = (
        '  <section id="new-songs" data-ctrlv-section="new-songs">\n'
        '  <h2 class="section-title">Slave songs \u2014 new retro songs</h2>\n'
        f'  {slave_div.strip()}\n'
        '  </section>'
    )
    art_block = f'  <section id="art-gallery" data-ctrlv-section="art-gallery">\n{gallery}\n  </section>'
    parts = ["  " + ORDER_MARKER, header.strip("\n")]
    if log_block:
        parts.append(log_block)
    parts += [page_text, new_block, art_block, old_block]
    if video_block:
        parts.append(video_block)
    parts += [footer.strip("\n"), ""]
    rebuilt = "\n".join(parts)
    # Put the order script once, in the closing script area (before </body>).
    if "<!-- CTRLV-ORDER-SCRIPT -->" not in tail:
        if "</body>" in tail:
            tail = tail.replace("</body>", "<!-- CTRLV-ORDER-SCRIPT -->\n" + ORDER_JS + "\n</body>", 1)
        else:
            tail = tail + "\n<!-- CTRLV-ORDER-SCRIPT -->\n" + ORDER_JS + "\n"
    else:
        tail = re.sub(r"<!-- CTRLV-ORDER-SCRIPT -->.*?(?=</body>)",
                      lambda _m: "<!-- CTRLV-ORDER-SCRIPT -->\n" + ORDER_JS + "\n",
                      tail, count=1, flags=re.S)
    return refresh_log_cards(head + rebuilt + tail)


# ---------------------------------------------------------------------------
# Page log cards (Song log and Art log)
# ---------------------------------------------------------------------------

LOG_CARDS_START = "<!-- CTRL-C-LOGS:START -->"
LOG_CARDS_END = "<!-- CTRL-C-LOGS:END -->"
LOG_CARDS_CSS = """/* CTRL-C-LOG-CARDS-CSS */
#log-cards { display: grid; gap: 10px; margin: 10px 4px 18px; }
.log-card { background: linear-gradient(180deg, var(--card-2), var(--card)); border: 1px solid var(--line); border-radius: 14px; padding: 0 14px; }
.log-card summary { cursor: pointer; padding: 12px 2px; font-weight: 800; letter-spacing: 0.04em; color: var(--text); list-style: none; display: flex; align-items: center; gap: 8px; }
.log-card summary::-webkit-details-marker { display: none; }
.log-card summary::before { content: "\\25B8"; color: var(--accent); font-size: 0.9rem; }
.log-card[open] summary::before { content: "\\25BE"; }
.log-count { color: var(--muted); font-weight: 600; font-size: 0.78rem; letter-spacing: 0.02em; }
.log-note { margin: 0 0 8px; color: var(--muted); font-size: 0.8rem; line-height: 1.4; }
.log-list { list-style: none; margin: 0; padding: 0 0 12px; border-top: 1px solid var(--line); max-height: 420px; overflow: auto; }
.log-list li { display: flex; flex-wrap: wrap; gap: 4px 10px; align-items: baseline; padding: 6px 2px; border-bottom: 1px solid #1e2638; font-size: 0.84rem; line-height: 1.35; }
.log-list time { flex: 0 0 150px; color: var(--muted); font-variant-numeric: tabular-nums; white-space: nowrap; }
.log-list .log-name { color: var(--text); overflow-wrap: anywhere; }
.log-list .log-size { color: var(--muted); font-size: 0.78rem; white-space: nowrap; }
@media (max-width: 520px) { .log-list time { flex: 0 0 100%; } }
/* CTRL-C-LOG-CARDS-CSS-END */"""


def _log_ts_name(name: str) -> str:
    m = re.search(r"(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})", str(name or ""))
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)} {m.group(4)}:{m.group(5)}:{m.group(6)}"
    return ""


def _log_ts_iso(value: str) -> str:
    value = str(value or "").strip()
    if not value:
        return ""
    m = re.match(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}):(\d{2})(?::(\d{2}))?", value)
    if m:
        return f"{m.group(1)} {m.group(2)}:{m.group(3)}:{m.group(4) or '00'}"
    return _log_ts_name(value)


def _log_ts_file(path: Path) -> str:
    try:
        return dt.datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    except OSError:
        return ""


def _log_git_dates(clone: Path) -> dict:
    out: dict = {}
    try:
        proc = subprocess.run(["git", "-C", str(clone), "log", "--format=@%cI", "--name-only"],
                              capture_output=True, text=True, timeout=30)
    except Exception:
        return out
    if proc.returncode != 0:
        return out
    current = ""
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("@"):
            current = _log_ts_iso(line[1:])
        elif current and line not in out:
            out[line] = current
    return out


def _log_art_maps(clone: Path) -> tuple[dict, dict, dict]:
    def load(path: Path) -> dict:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}
    stills: dict = {}
    anim: dict = {}
    orig: dict = {}
    for row in load(clone / "art" / "index.json").get("arts", []):
        name = row.get("file") or ""
        ts = _log_ts_iso(row.get("created")) or _log_ts_iso(row.get("date"))
        if name and ts:
            stills[name] = ts
    for slug, row in (load(clone / "art" / "anim" / "index.json").get("items") or {}).items():
        ts = _log_ts_iso(row.get("made_at")) or _log_ts_iso(row.get("created"))
        if ts:
            anim[slug] = ts
    for slug, row in (load(clone / "art" / "original" / "anim" / "index.json").get("items") or {}).items():
        ts = _log_ts_iso(row.get("made_at")) or _log_ts_iso(row.get("created"))
        if ts:
            orig[slug] = ts
    return stills, anim, orig


def _log_art_card_dates(html_text: str) -> dict:
    out: dict = {}
    for m in re.finditer(r'<figure class="art-card\b.*?</figure>', html_text, re.S):
        blk = m.group(0)
        created = re.search(r'data-created="([^"]+)"', blk)
        img = re.search(r'<img[^>]+src="(art/[^"]+)"', blk)
        if created and img:
            ts = _log_ts_iso(created.group(1))
            if ts:
                out[img.group(1)] = ts
    return out


def _log_art_slug(rel: str) -> str:
    stem = rel.rsplit("/", 1)[-1]
    for suffix in ("-900.mp4", "-512.mp4", "-320.webp", ".mp4", ".webp", ".gif",
                   ".png", ".jpg", ".jpeg"):
        if stem.endswith(suffix):
            return stem[: -len(suffix)]
    return stem


def _log_size(size: int) -> str:
    if size >= 1_000_000:
        return f"{size / 1_000_000:.1f} MB ({size:,} bytes)"
    if size >= 1_000:
        return f"{size / 1_000:.1f} kB ({size:,} bytes)"
    return f"{size:,} bytes"


def _log_song_rows(html_text: str, clone: Path) -> list[dict]:
    rows: list[dict] = []
    for m in re.finditer(r'<section class="song\b[^>]*>.*?</section>', html_text, re.S):
        blk = m.group(0)
        head = blk[: blk.find(">") + 1]
        slug_m = re.search(r'data-slug="([^"]*)"', head)
        slug = slug_m.group(1) if slug_m else ""
        src_m = re.search(r'<audio[^>]+src="([^"]+)"', blk)
        src = src_m.group(1) if src_m else ""
        name_m = re.search(r"<h2[^>]*>(.*?)</h2>", blk, re.S)
        name = ""
        if name_m:
            raw_name = re.split(r"<span\b", name_m.group(1), maxsplit=1, flags=re.I)[0]
            name = re.sub(r"<[^>]+>", "", raw_name)
            name = " ".join(html_lib.unescape(name).split())
        name = name or slug or "Song"
        source_m = re.search(r'data-source="([^"]*)"', head)
        source = source_m.group(1) if source_m else ""
        ts = (_log_ts_name(slug) or _log_ts_name(source)
              or _log_ts_name(src.rsplit("/", 1)[-1]))
        if not ts and src and (clone / src).is_file():
            ts = _log_ts_file(clone / src)
        if not ts:
            date_m = re.search(r'data-date="([^"]+)"', head)
            ts = date_m.group(1) if date_m else "unknown"
        rows.append({"ts": ts, "name": name})
    rows.sort(key=lambda r: r["ts"], reverse=True)
    return rows


def _log_art_rows(clone: Path, html_text: str) -> list[dict]:
    art_dir = clone / "art"
    if not art_dir.is_dir():
        return []
    git_dates = _log_git_dates(clone)
    stills, anim, orig = _log_art_maps(clone)
    card_dates = _log_art_card_dates(html_text)
    rows: list[dict] = []
    for path in sorted(art_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(clone).as_posix()
        if rel.lower().endswith(".json"):
            continue
        name_ts = _log_ts_name(path.name)
        slug = _log_art_slug(rel)
        if rel.startswith("art/anim/"):
            ts = anim.get(slug, "") or name_ts
        elif rel.startswith("art/original/anim/"):
            ts = orig.get(slug, "") or name_ts
        elif rel.startswith("art/original/"):
            ts = orig.get(slug, "") or name_ts or card_dates.get(rel, "")
        else:
            ts = stills.get(rel, "") or card_dates.get(rel, "") or name_ts
        if not ts:
            ts = git_dates.get(rel, "") or _log_ts_file(path)
        try:
            size = path.stat().st_size
        except OSError:
            size = 0
        rows.append({"ts": ts or "unknown", "rel": rel, "size": _log_size(size)})
    rows.sort(key=lambda r: r["ts"], reverse=True)
    return rows


def _log_cards_inner(html_text: str, clone: Path) -> tuple[str, int, int]:
    songs = _log_song_rows(html_text, clone)
    arts = _log_art_rows(clone, html_text)
    song_items = "\n".join(
        f'        <li><time>{html_lib.escape(r["ts"])}</time><span>{html_lib.escape(r["name"])}</span></li>'
        for r in songs)
    art_items = "\n".join(
        f'        <li><span class="log-name">{html_lib.escape(r["rel"])}</span>'
        f'<time>{html_lib.escape(r["ts"])}</time>'
        f'<span class="log-size">{html_lib.escape(r["size"])}</span></li>'
        for r in arts)
    section = (
        '  <section id="log-cards" aria-label="Song and art logs">\n'
        '    <details class="log-card" id="song-log-card">\n'
        f'      <summary>Song log <span class="log-count">{len(songs)} songs</span></summary>\n'
        '      <p class="log-note">Every song on this page, newest first. Time stamp source: '
        'the real song card data and audio file names (YYYYMMDD-HHMMSS), then the audio file '
        'date on disk when the name has no time.</p>\n'
        '      <ol class="log-list">\n'
        f'{song_items}\n'
        '      </ol>\n'
        '    </details>\n'
        '    <details class="log-card" id="art-log-card">\n'
        f'      <summary>Art log <span class="log-count">{len(arts)} files</span></summary>\n'
        '      <p class="log-note">Every file in the art/ folder, newest first, with its real size. '
        'Time stamp source: the real art index files (created and made_at), the page card data, '
        'art file names (YYYYMMDD-HHMMSS), then the git file date and the file date on disk.</p>\n'
        '      <ol class="log-list">\n'
        f'{art_items}\n'
        '      </ol>\n'
        '    </details>\n'
        '  </section>')
    return section, len(songs), len(arts)


def _ensure_log_css(html_text: str) -> str:
    if "/* CTRL-C-LOG-CARDS-CSS */" in html_text:
        return html_text
    if "</style>" in html_text:
        return html_text.replace("</style>", LOG_CARDS_CSS + "\n</style>", 1)
    return html_text


def log_cards_section(html_text: str, clone_dir: Path | None = None) -> tuple[str, int, int]:
    """Return the full Song log and Art log block with markers, plus counts."""
    clone = Path(clone_dir or CLONE_DIR)
    section, n_songs, n_arts = _log_cards_inner(html_text, clone)
    block = f"  {LOG_CARDS_START}\n{section}\n  {LOG_CARDS_END}"
    return block, n_songs, n_arts


def refresh_log_cards(html_text: str, clone_dir: Path | None = None) -> str:
    """Rebuild the Song log and Art log cards from real repo files when marked."""
    if LOG_CARDS_START not in html_text or LOG_CARDS_END not in html_text:
        return html_text
    clone = Path(clone_dir or CLONE_DIR)
    start = html_text.index(LOG_CARDS_START)
    end = html_text.index(LOG_CARDS_END, start)
    section, _n_songs, _n_arts = _log_cards_inner(html_text, clone)
    new_text = (html_text[: start + len(LOG_CARDS_START)] + "\n" + section + "\n  "
                + html_text[end:])
    return _ensure_log_css(new_text)


# ---------------------------------------------------------------------------
# Clean log page
# ---------------------------------------------------------------------------

_STAMP_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}):\d{2} \| speaker: Slave \| (.*)$")


def _short(text: str, limit: int = 110) -> str:
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "\u2026"


def _clean_song_line(text: str) -> str:
    if text.startswith("Judge pass"):
        return ""
    m = re.search(r"(?:Idle song made|Song made):\s*(.+?) \(([^,)]+)[^)]*\).*?"
                  r"checks (\d+/\d+) pass", text)
    if m:
        title, style, checks = m.group(1), m.group(2), m.group(3)
        score = re.search(r"music score (\d+(?:\.\d+)?)/100", text)
        bit = f"score {float(score.group(1)):.0f}/100" if score else f"checks {checks}"
        return f"Song: {title} ({style}) \u00b7 {bit} \u00b7 pass"
    m = re.search(r"(?:Idle song|Daily song|Song) failed[^:]*:\s*(.+?) \(([^,)]+)", text)
    if m:
        return f"Song failed: {m.group(1)} ({m.group(2)})"
    if "Site publish failed" in text or "Site publish skipped" in text:
        return _short(re.sub(r"file:.*$", "", text).strip(), 90)
    return _short(text, 100)


def _clean_art_line(text: str) -> str:
    m = re.match(r"(Cover art made|Art made):\s*([^.(]+)", text)
    if m:
        return f"{'Cover art' if m.group(1).startswith('Cover') else 'Art'}: {m.group(2).strip()}"
    if "already up to date" in text:
        return ""
    if text.startswith("Art site publish failed"):
        return "Site publish failed (loops), will retry"
    m = re.match(r"Art site published:\s*(.+?)\s*->", text)
    if m:
        reason = m.group(1)
        anim = re.search(r"(?:Cover|Art) animation made:\s*([^.(]+)", reason)
        if anim:
            return f"Loop live: {anim.group(1).strip()}"
        return f"Art site: {_short(reason, 70)} published"
    return _short(text, 96)


def _clean_publish_line(text: str) -> str:
    m = re.match(r"Site published(?:\s*\(retry\))?:\s*(.+?)\s*->\s*(\S+?)(?:,|$)", text)
    if m:
        return f"Site: {m.group(1)} published"
    if "no SSH deploy key" in text or "no GitHub token" in text:
        return "Site publish waiting for keys"
    return _short(text, 100)


def _clean_anim_line(text: str) -> str:
    m = re.match(r"(?:Cover|Art) animation made:\s*([^.(]+?)\s*\([^)]*\),\s*"
                 r"(\d+) frames,\s*([\d.]+ s) at \d+ fps,\s*([\d.]+ MB)", text)
    if m:
        return f"Loop: {m.group(1).strip()} \u00b7 {m.group(3)} \u00b7 {m.group(4)}"
    m = re.match(r"(?:Animated|Loop made|Animation done):\s*([^.(]+)", text)
    if m:
        return f"Loop: {m.group(1).strip()}"
    if "publish failed" in text:
        return "Site publish failed, will retry"
    return _short(text, 96)


def _clean_line(source: str, text: str) -> str:
    if source == "slave-music.log":
        return _clean_song_line(text)
    if source == "art-maker.log":
        return _clean_art_line(text)
    if source == "site-publish.log":
        return _clean_publish_line(text)
    if source == "art-animator.log":
        return _clean_anim_line(text)
    return _short(text, 100)


def log_entries(logs_dir: Path | None = None) -> list[dict]:
    """Clean log rows from all music/art logs, newest first, noise removed."""
    folder = Path(logs_dir or LOGS_DIR)
    rows: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for source in ("slave-music.log", "site-publish.log", "art-maker.log", "art-animator.log"):
        path = folder / source
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for raw in lines:
            m = _STAMP_RE.match(raw.strip())
            if not m:
                continue
            stamp, text = f"{m.group(1)} {m.group(2)}", m.group(3)
            if "/tmp/" in text:
                continue
            clean = _clean_line(source, text)
            if not clean:
                continue
            key = (stamp, clean)
            if key in seen:
                continue
            seen.add(key)
            rows.append({"stamp": stamp, "text": clean})
    rows.sort(key=lambda r: r["stamp"], reverse=True)
    # Keep one line per event wording (the newest): looped art/rotation retries
    # should not push older song and art history off the short log page.
    out: list[dict] = []
    seen_text: set[str] = set()
    for row in rows:
        if row["text"] in seen_text:
            continue
        seen_text.add(row["text"])
        out.append(row)
    return out[:150]


def build_log_page(logs_dir: Path | None = None, base_href: str = "") -> str:
    rows = log_entries(logs_dir)
    base = f'\n<base href="{base_href}">' if base_href else ""
    items = "\n".join(
        f'    <li><time>{html_lib.escape(r["stamp"])}</time>'
        f'<span>{html_lib.escape(r["text"])}</span></li>'
        for r in rows) or '    <li><span class="empty">No log lines yet.</span></li>'
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">{base}
<title>CTRL-C — Log</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: #0e1320; color: #eef1f7; font-family: -apple-system, "Segoe UI", Roboto, Arial, sans-serif; }}
  main {{ max-width: 820px; margin: 0 auto; padding: 18px 14px 48px; }}
  h1 {{ margin: 0 0 4px; font-size: 1.5rem; letter-spacing: 0.06em; }}
  .sub {{ margin: 0 0 14px; color: #9aa6bd; font-size: 0.9rem; }}
  .back {{ display: inline-block; margin-bottom: 14px; color: #9fe3ff; text-decoration: none; font-weight: 700; font-size: 0.9rem; }}
  ol {{ list-style: none; margin: 0; padding: 0; border-top: 1px solid #262e42; }}
  li {{ display: flex; gap: 10px; padding: 8px 2px; border-bottom: 1px solid #1e2638; font-size: 0.88rem; line-height: 1.35; }}
  time {{ flex: 0 0 118px; color: #9aa6bd; font-variant-numeric: tabular-nums; white-space: nowrap; }}
  span {{ color: #e6ecf7; overflow-wrap: anywhere; }}
  .empty {{ color: #9aa6bd; }}
  @media (max-width: 520px) {{
    li {{ flex-direction: column; gap: 2px; }}
    time {{ flex: none; font-size: 0.78rem; }}
  }}
</style>
</head>
<body>
<main>
  <h1>CTRL-C — LOG</h1>
  <p class="sub">New songs, art and loops. Short lines, newest first.</p>
  <a class="back" href="index.html">\u2190 Back to the songs</a>
  <ol id="log-list">
{items}
  </ol>
</main>
</body>
</html>
"""


def write_log_pages(clone_dir: Path | None = None, logs_dir: Path | None = None) -> list[Path]:
    """Write log.html into the site clone and the local studio folder."""
    written: list[Path] = []
    clone = Path(clone_dir or CLONE_DIR)
    if clone.is_dir():
        target = clone / LOG_PAGE
        target.write_text(build_log_page(logs_dir), encoding="utf-8")
        written.append(target)
    studio = Path(STUDIO_DIR)
    if studio.is_dir():
        target = studio / LOG_PAGE
        target.write_text(build_log_page(logs_dir, base_href=SITE_URL), encoding="utf-8")
        written.append(target)
    return written


def normalize_page_file(path: Path) -> bool:
    """Apply the CTRL-V order to one page file in place. Returns True if changed."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return False
    new = order_page(text)
    if new == text:
        return False
    tmp = Path(path).with_name(Path(path).name + ".tmp")
    tmp.write_text(new, encoding="utf-8")
    tmp.replace(path)
    return True


if __name__ == "__main__":
    import sys
    for p in sys.argv[1:]:
        print(p, "changed" if normalize_page_file(Path(p)) else "unchanged")
