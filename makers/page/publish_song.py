#!/usr/bin/python3
"""Publish a finished Slave song to the CTRL-V songs site.

The song MP3 goes to audio/ in a clone of zakker111/ctrl-v-music (branch main)
with a clean name like slave-neon-static-20261224-131326.mp3. A card with real
values (title, style, date, BPM, key, length, file size) goes into index.html.
The script commits and pushes. The local song list page hardcoded-music/studio/
index.html gets the same list with a base link to the live site.

Auth: the push uses an SSH deploy key for the one repo ctrl-v-music. The
private key is ~/.config/slave-music/deploy_key (mode 600) and SSH uses
~/.config/slave-music/known_hosts for github.com, so it never prompts. Git
gets it through GIT_SSH_COMMAND with IdentitiesOnly=yes and the key file.
If that key fails and the old token file ~/.config/slave-music/github-token
exists (mode 600, Contents: Read and write on zakker111/ctrl-v-music), the
push falls back to the token. The token is passed to git only in the process
environment, never on the command line and never in a log. Without working
credentials the song stays safe in hardcoded-music/songs/, one plain line
goes to logs/site-publish.log, and the song goes to
logs/publish-pending.json for one retry on the next day's run.

Run by hand:
  python3 hardcoded-music/code/publish_song.py --mp3 PATH --name NAME \\
      --style STYLE --date YYYY-MM-DD --bpm N --key "A minor" --dry-run
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import fcntl
import html as html_lib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import time
import urllib.request
import wave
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
    PROJECT = _PROJECT
    MUSIC_DIR = PROJECT / "hardcoded-music"
    CLONE_DIR = PROJECT / "slave-workspace" / "ctrl-v-music-site"
else:
    PROJECT = REPO_DIR
    MUSIC_DIR = REPO_DIR
    CLONE_DIR = REPO_DIR
STUDIO_DIR = MUSIC_DIR / "studio"
SONGS_DIR = MUSIC_DIR / "songs"
LOGS_DIR = MUSIC_DIR / "logs"
SSH_REMOTE_URL = "git@github.com:zakker111/ctrl-v-music.git"
HTTPS_REMOTE_URL = "https://github.com/zakker111/ctrl-v-music.git"
REMOTE_URL = SSH_REMOTE_URL
SITE_URL = "https://zakker111.github.io/ctrl-v-music/"
BRANCH = "main"
DEPLOY_KEY = Path.home() / ".config" / "slave-music" / "deploy_key"
KNOWN_HOSTS = Path.home() / ".config" / "slave-music" / "known_hosts"
TOKEN_FILE = Path.home() / ".config" / "slave-music" / "github-token"
PUBLISH_LOG = LOGS_DIR / "site-publish.log"
DEFAULT_PUBLISH_LOG = PUBLISH_LOG
PENDING_FILE = LOGS_DIR / "publish-pending.json"
# One lock for every push, so two song jobs can never race on the same clone.
LOCK_FILE = LOGS_DIR / "publish.lock"
LOCK_WAIT_SECONDS = 300.0
# A copy of index.html goes here before each change, newest 20 kept.
INDEX_BACKUP_DIR = LOGS_DIR / "index-backups"
INDEX_BACKUPS_KEPT = 20
# After a real GitHub push, the new audio link must answer 200 on the live page.
# GitHub Pages takes about a minute to show a new file; ask briefly, then say so.
LIVE_CHECK_TRIES = 3
LIVE_CHECK_DELAY = 4.0
LIVE_CHECK_TIMEOUT = 15.0
PLACEHOLDER_WORDS = ("placeholder", "lorem ipsum", "todo:", "tbd")
CARD_PLACEHOLDERS = ("undefined", "{{slug}}", "{{ name }}", "none bytes", "nan bpm")
JUNK_WORDS = {"test", "tests", "junk", "dummy", "sample", "samples", "asdf", "foo", "tmp"}
# Auto-push jobs must show their checks; an older song may have none.
REQUIRE_CHECKS_KINDS = {"tool"}
LOCAL_PAGE = STUDIO_DIR / "index.html"
ASKPASS = CODE_DIR / "git_askpass.sh"
MARKER = "<!-- SLAVE-CARDS -->"
ALL_SONGS_HEADING = '<h2 class="section-title">All songs</h2>'
SLAVE_SECTION = (
    "  <h2 class=\"section-title\">Slave songs \u2014 new retro songs</h2>\n"
    "  <div class=\"list\" id=\"slave-songs\">\n"
    "    <!-- SLAVE-CARDS -->\n"
    "  </div>\n\n"
)

STYLE_META = {
    "rave": {"badge": "rave", "label": "RAVE", "desc": "Happy-hardcore rave"},
    "sky": {"badge": "module", "label": "MODULE", "desc": "Fast tracker module"},
    "pulse": {"badge": "techno", "label": "TECHNO", "desc": "Techno + tracker"},
    "funk": {"badge": "funk", "label": "FUNK", "desc": "Tracker funk / pop"},
    "modem": {"badge": "chill", "label": "CHILL", "desc": "Slow lo-fi chill"},
    "neon": {"badge": "night", "label": "NIGHT", "desc": "Slow dark synthwave"},
    "arcade": {"badge": "bit", "label": "16-BIT", "desc": "Old-school 16-bit arcade game"},
    "voice": {"badge": "phobia", "label": "VOICE", "desc": "Formant robot voice and choir"},
    "ska-punk": {"badge": "bit", "label": "SKA-PUNK", "desc": "Fast ska-punk"},
    "surf rock": {"badge": "bit", "label": "SURF", "desc": "Instrumental surf rock"},
    "psychobilly": {"badge": "bit", "label": "PSYCHOBILLY", "desc": "Psychobilly rockabilly"},
}

# Add every chip genre from the studio genre engine so new Slave songs can
# publish with a real badge, label and description.
try:
    if str(STUDIO_DIR) not in sys.path:
        sys.path.insert(0, str(STUDIO_DIR))
    from studio import genre_song as _genre_song
    for _gid, _spec in _genre_song.GENRES.items():
        STYLE_META[_gid] = {"badge": "bit", "label": "CHIP",
                            "desc": _spec["desc"]}
except Exception:  # noqa: BLE001
    pass
SOURCE_RE = re.compile(
    r"^CTRL-V_SLAVE_(?P<name>.+?)_(?P<date>\d{8})-(?P<time>\d{6})_(?P<token>[0-9a-fA-F]+)$")
TOKEN_ACTION = (
    "Master can add a GitHub token with Contents: Read and write on "
    "zakker111/ctrl-v-music at {path} with mode 600 (chmod 600 {path}).")
DEPLOY_ACTION = (
    "Master can add the public deploy key as a write deploy key on "
    "zakker111/ctrl-v-music ({key}.pub), or add a GitHub token with "
    "Contents: Read and write on zakker111/ctrl-v-music at {path} "
    "(chmod 600 {path}).")


class PublishError(RuntimeError):
    """A plain publish failure. The text never carries a secret."""


@contextlib.contextmanager
def _publish_lock(timeout: float | None = None, path: Path | None = None):
    """Hold the one publish lock. A second push waits, then gives up plainly."""
    target = Path(path or LOCK_FILE)
    target.parent.mkdir(parents=True, exist_ok=True)
    handle = target.open("a+", encoding="utf-8")
    end = time.time() + float(LOCK_WAIT_SECONDS if timeout is None else timeout)
    try:
        while True:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.time() >= end:
                    raise PublishError(
                        "another site publish is still running, so this one waited "
                        f"{int(float(LOCK_WAIT_SECONDS))} s and stopped") from None
                time.sleep(0.5)
        handle.seek(0)
        handle.truncate()
        handle.write(f"{os.getpid()} {dt.datetime.now().isoformat(timespec='seconds')}\n")
        handle.flush()
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    finally:
        handle.close()


def _gate_problems(result: dict, kind: str = "daily") -> list[str]:
    """Reasons a song must not go to the site. Empty means it may go."""
    result = result or {}
    problems: list[str] = []
    mp3 = Path(str(result.get("mp3") or ""))
    if not str(result.get("mp3") or ""):
        problems.append("the song file is missing")
    name = " ".join(str(result.get("name") or "").split())
    words = set(re.findall(r"[a-z0-9]+", name.lower()))
    if not name:
        problems.append("the song has no name")
    elif words & JUNK_WORDS:
        problems.append(f"the name \"{name}\" looks like test junk")
    checks = result.get("checks")
    if isinstance(checks, list) and checks:
        failed = [str((row or {}).get("label") or "a check")
                  for row in checks if not (row or {}).get("ok")]
        if failed:
            passed = sum(1 for row in checks if (row or {}).get("ok"))
            problems.append(
                f"the song did not pass its checks ({passed}/{len(checks)} pass; "
                f"failed: {', '.join(failed)})")
    elif kind in REQUIRE_CHECKS_KINDS:
        problems.append("the song has no checks recorded")
    return problems


def _backup_index(index: Path, moment: dt.datetime,
                  backup_dir: Path | None = None) -> Path | None:
    """Keep a copy of the site page before every change."""
    if not index.is_file():
        return None
    target_dir = Path(backup_dir or INDEX_BACKUP_DIR)
    target_dir.mkdir(parents=True, exist_ok=True)
    copy = target_dir / f"index-{moment.strftime('%Y%m%d-%H%M%S')}.html"
    shutil.copyfile(index, copy)
    old = sorted(target_dir.glob("index-*.html"))
    for extra in old[:-INDEX_BACKUPS_KEPT]:
        extra.unlink(missing_ok=True)
    return copy


def page_problems(html_text: str, slug: str, card: str = "",
                  audio: Path | None = None, old_html: str = "") -> list[str]:
    """Plain reasons a built page is not safe to push."""
    problems: list[str] = []
    text = str(html_text or "")
    low = text.lower()
    if not text.strip():
        return ["index.html would be empty"]
    if "</html>" not in low:
        problems.append("index.html is not whole (no closing html tag)")
    if "<body" not in low:
        problems.append("index.html is not whole (no body tag)")
    if MARKER not in text:
        problems.append("index.html lost its Slave card marker")
    if slug and text.count(f'data-slug="{slug}"') != 1:
        problems.append(f"the new card for {slug} is missing or doubled")
    slugs = re.findall(r'data-slug="([^"]+)"', text)
    dupes = sorted({s for s in slugs if slugs.count(s) > 1})
    if dupes:
        problems.append("duplicate card slug: " + ", ".join(dupes[:3]))
    for word in PLACEHOLDER_WORDS:
        if word in low:
            problems.append(f"placeholder text in index.html: {word}")
    card_low = str(card or "").lower()
    for word in CARD_PLACEHOLDERS:
        if word in card_low:
            problems.append(f"placeholder text in the new card: {word}")
    if old_html and len(text) <= len(old_html):
        problems.append("index.html did not grow, so the card may be missing")
    if audio is not None and not Path(audio).is_file():
        problems.append("the new audio file is not in the site clone")
    return problems


def _recording_on_page(mp3: Path, clone: Path, html_text: str) -> str | None:
    """Name of a page audio file that is the same recording as mp3, or None."""
    import hashlib
    try:
        size = Path(mp3).stat().st_size
    except OSError:
        return None
    refs = set(re.findall(r'audio/([^"\']+\.mp3)', html_text or ""))
    for name in sorted(refs):
        other = Path(clone) / "audio" / name
        try:
            if not other.is_file() or other.stat().st_size != size:
                continue
            if hashlib.sha256(other.read_bytes()).digest() == hashlib.sha256(
                    Path(mp3).read_bytes()).digest():
                return name
        except OSError:
            continue
    return None


def _live_audio_status(audio_rel: str, tries: int | None = None,
                       delay: float | None = None):
    """Ask the live page for the new audio link. Returns (ok, url, note)."""
    url = SITE_URL + audio_rel
    rounds = int(LIVE_CHECK_TRIES if tries is None else tries)
    pause = float(LIVE_CHECK_DELAY if delay is None else delay)
    note = "no answer"
    for attempt in range(max(1, rounds)):
        try:
            with urllib.request.urlopen(url, timeout=LIVE_CHECK_TIMEOUT) as answer:
                if getattr(answer, "status", 200) == 200:
                    return True, url, "200"
                note = f"HTTP {getattr(answer, 'status', '?')}"
        except Exception as exc:  # noqa: BLE001
            note = type(exc).__name__
        if attempt + 1 < rounds:
            time.sleep(pause)
    return False, url, note


def _now(now=None) -> dt.datetime:
    if isinstance(now, dt.datetime):
        return now
    return dt.datetime.now()


def mmss(seconds: float) -> str:
    total = int(round(float(seconds)))
    return f"{total // 60}:{total % 60:02d}"


def _safe_text(text, token: str = "") -> str:
    value = " ".join(str(text or "").split())
    if token:
        value = value.replace(token, "[token]")
    return value


def _parse_source(mp3: Path) -> dict:
    match = SOURCE_RE.match(mp3.stem)
    if not match:
        return {}
    return match.groupdict()


def _song_date(result: dict, mp3: Path) -> str:
    for key in ("date", "iso"):
        value = str((result or {}).get(key) or "").strip()
        if value:
            try:
                return dt.date.fromisoformat(value[:10]).isoformat()
            except ValueError:
                pass
    parsed = _parse_source(mp3)
    if parsed.get("date"):
        try:
            return dt.datetime.strptime(parsed["date"], "%Y%m%d").date().isoformat()
        except ValueError:
            pass
    try:
        return dt.datetime.fromtimestamp(mp3.stat().st_mtime).date().isoformat()
    except OSError:
        return dt.date.today().isoformat()


def _song_stamp(result: dict, mp3: Path, iso: str) -> tuple[str, str]:
    """Return (YYYYMMDD-HHMMSS, token) from the song name or its file."""
    parsed = _parse_source(mp3)
    if parsed.get("date") and parsed.get("time"):
        return f"{parsed['date']}-{parsed['time']}", parsed.get("token", "")
    stamp = str((result or {}).get("stamp") or "").strip()
    if re.fullmatch(r"\d{8}-\d{6}", stamp):
        return stamp, ""
    try:
        stamp = dt.datetime.fromtimestamp(mp3.stat().st_mtime).strftime("%Y%m%d-%H%M%S")
    except OSError:
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    return stamp, ""


def _wav_duration(wav_path: Path) -> float | None:
    try:
        with wave.open(str(wav_path), "rb") as handle:
            rate = handle.getframerate()
            if rate <= 0:
                return None
            return handle.getnframes() / float(rate)
    except (OSError, wave.Error, EOFError):
        return None


def _song_size(mp3: Path) -> int:
    try:
        return mp3.stat().st_size
    except OSError as exc:
        raise PublishError(f"song file is missing: {mp3}") from exc


def make_card(result: dict, mp3: Path, slug: str) -> str:
    """Build one song card in the same shape as the existing site cards."""
    name = html_lib.escape(str(result.get("name") or "SLAVE SONG").strip())
    style = str(result.get("style") or "").strip().lower()
    meta = STYLE_META.get(style)
    if meta is None:
        raise PublishError(f"unknown song style: {style or 'missing'}")
    iso = _song_date(result, mp3)
    try:
        long_date = dt.date.fromisoformat(iso).strftime("%a %d %b %Y")
    except ValueError:
        long_date = iso
    try:
        bpm = int(result.get("bpm"))
    except (TypeError, ValueError) as exc:
        raise PublishError("song BPM is missing") from exc
    key_name = html_lib.escape(str(result.get("key_name") or "").strip() or "unknown key")
    duration = result.get("duration_s")
    try:
        duration = float(duration)
    except (TypeError, ValueError):
        pair = mp3.with_suffix(".wav")
        duration = _wav_duration(pair) if pair.is_file() else None
    if duration is None or duration <= 0:
        raise PublishError("song length is missing")
    size = _song_size(mp3)
    size_mb = f"{size / 1_000_000:.1f} MB"
    stamp, _token = _song_stamp(result, mp3, iso)
    stem = re.sub(r"[^A-Za-z0-9]+", "_", str(result.get("name") or "SLAVE_SONG")).strip("_").upper()
    download = f"CTRL-V_SLAVE_{stem}_{stamp}.mp3"
    badge = meta["badge"]
    label = meta["label"]
    desc = meta["desc"]
    genre_name = str(result.get("genre_name") or "").strip()
    if genre_name:
        mood = str(result.get("mood") or "").strip()
        desc = ("Genre " + html_lib.escape(genre_name)
                + ((" (" + html_lib.escape(mood) + ")") if mood else "")
                + " " + html_lib.escape(desc))
    source = html_lib.escape(mp3.name)
    card_data = (result or {}).get("score_card")
    if not card_data:
        side = mp3.with_suffix(".score.json")
        if side.is_file():
            try:
                card_data = json.loads(side.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                card_data = None
    score_html = ""
    if isinstance(card_data, dict):
        try:
            sys.path.insert(0, str(STUDIO_DIR))
            import music_judge
            if not isinstance(card_data.get("originality"), dict) or card_data["originality"].get("score") is None:
                card_data = music_judge.attach_originality(card_data, key=f"slave:{mp3.stem}")
        except Exception:  # noqa: BLE001
            pass
    if isinstance(card_data, dict) and card_data.get("areas"):
        try:
            sys.path.insert(0, str(STUDIO_DIR))
            import music_judge
            score_html = music_judge.card_html(card_data)
        except Exception:  # noqa: BLE001
            a = card_data.get("areas") or {}
            rows = " &middot; ".join(f"{k} <b>{float(a.get(k, 0)):.0f}</b>" for k in a)
            verdict = html_lib.escape(str(card_data.get("verdict") or ""))
            score_html = (f'      <p class="scorecard" style="margin:10px 0 0;font-size:0.86rem">'
                          f'Music score <b>{float(card_data.get("total", 0)):.0f}/100</b> '
                          f'&middot; {rows}<br><span>{verdict}</span></p>\n')
    orig = card_data.get("originality") if isinstance(card_data, dict) else None
    orig_attr = (f' data-originality="{float(orig.get("score", 0) or 0):.1f}"'
                 if isinstance(orig, dict) and orig.get("score") is not None else "")
    # Master rating flag: a small "Master rated" mark with his score on the card.
    master = None
    try:
        sys.path.insert(0, str(STUDIO_DIR))
        import master_ratings
        master = master_ratings.latest_rating(str(result.get("name") or ""))
    except Exception:  # noqa: BLE001
        master = None
    master_attr = ""
    master_badge = ""
    if master:
        mscore = int(master.get("score") or 0)
        master_attr = f' data-master-rated="1" data-master-score="{mscore}"'
        master_badge = (f'<span class="badge master-rated" title="Master rated {mscore}/5" '
                        f'style="background:#f5d547;color:#1b1600;border-color:#f5d547">'
                        f'MASTER RATED {mscore}/5</span>')
    if not score_html and isinstance(orig, dict) and orig.get("score") is not None:
        try:
            sys.path.insert(0, str(STUDIO_DIR))
            import music_judge
            score_html = music_judge.originality_line_html(orig, tag="origcard")
        except Exception:  # noqa: BLE001
            score_html = ""
    card = (
        f'    <section class="song" data-slug="{html_lib.escape(slug)}" '
        f'data-date="{iso}" data-source="{source}"{orig_attr}{master_attr}>\n'
        f'      <h2>{name}<span class="badge {badge}">{label}</span>'
        f'<span class="badge daily">SLAVE</span>{master_badge}</h2>\n'
        f'      <p class="meta">Slave song <span class="dot">\u00b7</span> {long_date} '
        f'<span class="dot">\u00b7</span> {desc} <span class="dot">\u00b7</span> {bpm} BPM '
        f'<span class="dot">\u00b7</span> {key_name} <span class="dot">\u00b7</span> '
        f'{mmss(duration)} <span class="dot">\u00b7</span> instrumental '
        f'<span class="dot">\u00b7</span> {size_mb} ({size:,} bytes)</p>\n'
        f'{score_html}'
        f'      <audio controls preload="metadata" src="audio/{slug}.mp3"></audio>\n'
        f'      <div class="row">\n'
        f'        <button class="btn play" type="button" '
        f"onclick=\"toggle(this, '{slug}.mp3')\">\u25b6 Play</button>\n"
        f'        <a class="btn dl" href="audio/{slug}.mp3" download="{download}">'
        f'Download MP3</a>\n'
        f'      </div>\n'
        f'    </section>'
    )
    return card


SAUNA_URL = "https://ctrl-v-night-sauna-radio-tu0f22.freebuff.site/"
SAUNA_CSS = """
  .sauna-jump {
    position: fixed; top: 14px; right: 14px; z-index: 30;
    display: inline-flex; align-items: center; gap: 6px;
    padding: 9px 15px; border-radius: 999px;
    background: linear-gradient(180deg, var(--card-2), var(--card));
    border: 1px solid var(--accent); color: var(--accent);
    font-size: 0.8rem; font-weight: 800; letter-spacing: 0.06em;
    text-decoration: none; white-space: nowrap;
    box-shadow: 0 8px 22px rgba(0, 0, 0, 0.5);
  }
  .sauna-jump:hover, .sauna-jump:focus-visible {
    background: var(--accent); color: #06170d; outline: none;
  }
  @media (max-width: 520px) {
    body { padding-top: 68px; }
    .sauna-jump { top: 10px; right: 10px; padding: 8px 12px; font-size: 0.72rem; }
  }
"""
SAUNA_LINK = (f'<a class="sauna-jump" href="{SAUNA_URL}" target="_blank" '
              'rel="noopener">NIGHT SAUNA RADIO →</a>')


def ensure_sauna_link(html_text: str) -> str:
    """Keep the Night Sauna jump pill in the top corner after every publish."""
    if 'class="sauna-jump"' not in html_text:
        if "</style>" in html_text:
            html_text = html_text.replace("</style>", SAUNA_CSS + "</style>", 1)
        for head in ("<body>\n", "<body>"):
            if head in html_text:
                html_text = html_text.replace(head, head + SAUNA_LINK + "\n", 1)
                break
    return html_text


def update_index_html(html_text: str, card: str, marker: str = MARKER) -> str:
    html_text = ensure_sauna_link(html_text)
    if marker not in html_text:
        if ALL_SONGS_HEADING not in html_text:
            raise PublishError("site layout changed: no All songs heading and no Slave marker")
        html_text = html_text.replace(
            ALL_SONGS_HEADING,
            SLAVE_SECTION + ALL_SONGS_HEADING, 1)
    html_text = html_text.replace(marker, marker + "\n" + card, 1)
    if "<!-- ORIGINALITY-TOP:START -->" in html_text:
        try:
            sys.path.insert(0, str(STUDIO_DIR))
            import originality_pages
            html_text, _info = originality_pages.refresh_html(html_text)
        except Exception:  # noqa: BLE001
            pass
    try:
        import ctrlv_page
        html_text = ctrlv_page.order_page(html_text)
    except Exception:  # noqa: BLE001
        pass
    return html_text


def _choose_slug(result: dict, mp3: Path, clone: Path, html_text: str) -> tuple[str, bool]:
    """Pick a clean audio name; return (slug, already_published)."""
    style = str(result.get("style") or "").strip().lower()
    if style not in STYLE_META:
        raise PublishError(f"unknown song style: {style or 'missing'}")
    stamp, token = _song_stamp(result, mp3, _song_date(result, mp3))
    source = html_lib.escape(mp3.name)
    if f'data-source="{source}"' in html_text:
        existing = re.search(
            r'data-slug="([^"]+)"[^>]*data-source="%s"' % re.escape(source), html_text)
        if existing and (clone / "audio" / f"{existing.group(1)}.mp3").is_file():
            return existing.group(1), True
    name_slug = re.sub(r"[^a-z0-9]+", "-", str(result.get("name") or style).lower()).strip("-")
    base = f"slave-{name_slug or style}-{stamp}"
    candidates = [base]
    if token:
        candidates.append(f"{base}-{token[-4:]}")
    for number in range(2, 100):
        candidates.append(f"{base}-{number}")
    for candidate in candidates:
        if not (clone / "audio" / f"{candidate}.mp3").exists() \
                and f'data-slug="{candidate}"' not in html_text:
            return candidate, False
    raise PublishError("could not pick a unique clean file name")


def sync_local_page(html_text: str, local_page: Path | None = None) -> Path:
    """Write the same song list to the local page with a live-site base link."""
    target = Path(local_page or LOCAL_PAGE)
    text = html_text
    if "<base " not in text:
        base = f'<base href="{SITE_URL}">'
        if re.search(r"<head[^>]*>", text, re.I):
            text = re.sub(r"(<head[^>]*>)", lambda m: m.group(1) + "\n" + base,
                          text, count=1, flags=re.I)
        else:
            text = base + "\n" + text
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(target)
    try:
        import ctrlv_page
        log_target = target.parent / ctrlv_page.LOG_PAGE
        log_target.write_text(ctrlv_page.build_log_page(base_href=SITE_URL), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    return target


def _git(args: list[str], timeout: int = 180, env: dict | None = None):
    try:
        return subprocess.run(
            ["git"] + [str(arg) for arg in args], text=True,
            capture_output=True, env=env, timeout=timeout)
    except FileNotFoundError as exc:
        raise PublishError("git is not installed on this laptop") from exc
    except subprocess.TimeoutExpired as exc:
        raise PublishError("git timed out (network is slow or down)") from exc


def _network_failure(action: str) -> PublishError:
    return PublishError(
        f"network is down (could not reach github.com while trying to {action})")


def ensure_clone(clone: Path | None = None, remote: str | None = None,
                 env: dict | None = None) -> Path:
    target = Path(clone or CLONE_DIR)
    remote_url = str(remote or REMOTE_URL)
    base_env = dict(env if env is not None else os.environ)
    base_env["GIT_TERMINAL_PROMPT"] = "0"
    if (target / ".git").is_dir() and (target / "index.html").is_file():
        _git(["-C", str(target), "remote", "set-url", "origin", remote_url],
             env=base_env)
        fetched = _git(["-C", str(target), "fetch", "--depth", "1", "origin", BRANCH],
                       timeout=240, env=base_env)
        if fetched.returncode != 0:
            raise _network_failure("update the site clone")
        reset = _git(["-C", str(target), "reset", "--hard", f"origin/{BRANCH}"],
                     env=base_env)
        if reset.returncode != 0:
            raise PublishError("could not reset the site clone to origin/main")
        _git(["-C", str(target), "clean", "-fd"], env=base_env)
        return target
    if target.exists():
        shutil.rmtree(target, ignore_errors=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    cloned = _git(["clone", "--depth", "1", "--branch", BRANCH, remote_url, str(target)],
                  timeout=300, env=base_env)
    if cloned.returncode != 0:
        detail = _safe_text((cloned.stderr or cloned.stdout or "").splitlines()[-1:])
        low = detail.lower()
        if any(word in low for word in ("could not resolve", "failed to connect",
                                        "timed out", "network", "unable to access")):
            raise _network_failure("clone the site repository")
        raise PublishError(f"could not clone the site repository: {detail[:140]}")
    return target


def load_token(token_file: Path | None = None) -> tuple[str | None, str | None]:
    """Read the push token from a mode-600 file. Never return it in an error."""
    path = Path(token_file or TOKEN_FILE)
    if not path.is_file():
        return None, f"no GitHub token at {path} (mode 600 needed)"
    try:
        mode = stat.S_IMODE(path.stat().st_mode)
    except OSError as exc:
        return None, f"token file {path} could not be read ({type(exc).__name__})"
    if mode != 0o600:
        return None, f"token file {path} has permissions {mode:o}, not 600"
    try:
        token = path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        return None, f"token file {path} could not be read ({type(exc).__name__})"
    if not token:
        return None, f"token file {path} is empty"
    return token, None


def load_deploy_key(deploy_key: Path | None = None,
                    known_hosts: Path | None = None) -> tuple[Path | None, str | None]:
    """Check the SSH key is mode 600 and known_hosts has a github.com entry."""
    key = Path(deploy_key or DEPLOY_KEY)
    if not key.is_file():
        return None, f"no SSH deploy key at {key} (mode 600 needed)"
    try:
        mode = stat.S_IMODE(key.stat().st_mode)
    except OSError as exc:
        return None, f"SSH deploy key {key} could not be read ({type(exc).__name__})"
    if mode != 0o600:
        return None, (f"SSH deploy key {key} has permissions {mode:o}, not 600 "
                      f"(chmod 600 {key})")
    hosts = Path(known_hosts or KNOWN_HOSTS)
    try:
        text = hosts.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None, f"no SSH known_hosts file at {hosts} (needs a github.com entry)"
    host_lines = [line.split() for line in text.splitlines() if line.strip()
                  and not line.lstrip().startswith("#")]
    if not any(parts and parts[0] == "github.com" for parts in host_lines):
        return None, f"no github.com entry in SSH known_hosts file at {hosts}"
    return key, None


def ssh_command(deploy_key: Path | None = None,
                known_hosts: Path | None = None) -> str:
    """One key only, no prompt, the dedicated known_hosts file."""
    key = shlex.quote(str(Path(deploy_key or DEPLOY_KEY)))
    hosts = shlex.quote(str(Path(known_hosts or KNOWN_HOSTS)))
    return (
        f"ssh -i {key} -o IdentitiesOnly=yes -o BatchMode=yes "
        f"-o StrictHostKeyChecking=yes -o UserKnownHostsFile={hosts} -F /dev/null")


def _ssh_env(deploy_key: Path | None = None,
             known_hosts: Path | None = None) -> dict:
    env = os.environ.copy()
    env["GIT_SSH_COMMAND"] = ssh_command(deploy_key, known_hosts)
    env["GIT_TERMINAL_PROMPT"] = "0"
    for name in ("GIT_ASKPASS", "SLAVE_GITHUB_TOKEN", "SLAVE_GITHUB_USERNAME"):
        env.pop(name, None)
    return env


def _token_env(token: str) -> dict:
    env = os.environ.copy()
    env["SLAVE_GITHUB_TOKEN"] = token
    env["SLAVE_GITHUB_USERNAME"] = "zakker111"
    env["GIT_ASKPASS"] = str(Path(ASKPASS).resolve())
    env["GIT_TERMINAL_PROMPT"] = "0"
    env.pop("GIT_SSH_COMMAND", None)
    return env


def _remote_for(kind: str) -> str:
    if kind == "token" and REMOTE_URL == SSH_REMOTE_URL:
        return HTTPS_REMOTE_URL
    return REMOTE_URL


def _credentials(token_file: Path | None = None, deploy_key: Path | None = None,
                 known_hosts: Path | None = None) -> tuple[list[dict], str]:
    """SSH deploy key first; the old token file is a fallback if it exists."""
    workers: list[dict] = []
    key_path = Path(deploy_key or DEPLOY_KEY)
    hosts_path = Path(known_hosts or KNOWN_HOSTS)
    key, key_error = load_deploy_key(key_path, hosts_path)
    if key:
        workers.append({
            "kind": "ssh", "key": key, "known_hosts": hosts_path,
            "remote": _remote_for("ssh"),
            "env": _ssh_env(key, hosts_path),
        })
    token_path = Path(token_file or TOKEN_FILE)
    token, token_error = load_token(token_path)
    if token:
        workers.append({
            "kind": "token", "token": token,
            "remote": _remote_for("token"),
            "env": _token_env(token),
        })
    if token_path.exists() and token_error:
        first_error = token_error
    else:
        first_error = key_error or token_error or "no GitHub credentials for publish"
    return workers, first_error


GUARD_SCRIPT = "guard_push.py"


def run_push_guard(clone: Path, timeout: int = 120) -> str:
    """Run the site's own push guard. Refuse the push when it says no."""
    script = Path(clone) / GUARD_SCRIPT
    if not script.is_file():
        raise PublishError(
            f"the push guard {GUARD_SCRIPT} is missing in the site clone, so the push stopped")
    try:
        done = subprocess.run(
            [sys.executable, GUARD_SCRIPT, "--index", "index.html",
             "--baseline-ref", "origin/main"],
            cwd=str(clone), capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PublishError(f"the push guard could not run ({type(exc).__name__})") from exc
    out = (done.stdout or "") + (done.stderr or "")
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    note = lines[-1] if lines else "no answer"
    if done.returncode != 0:
        raise PublishError(f"push guard refused: {note[:200]}")
    return note


def _push_to(clone: Path, worker: dict):
    remote = str(worker.get("remote") or _remote_for(worker.get("kind", "token")))
    return _git([
        "-C", str(clone), "-c", "credential.helper=",
        "push", remote, f"HEAD:{BRANCH}",
    ], timeout=180, env=worker["env"])


def _push(clone: Path, token: str):
    """Compatibility wrapper for a plain token string."""
    token = str(token or "")
    worker = {"kind": "token", "token": token,
              "remote": _remote_for("token"), "env": _token_env(token)}
    return _push_to(clone, worker)


def _push_reason(proc, token: str) -> str:
    blob = _safe_text((proc.stderr or "") + " " + (proc.stdout or ""), token)
    low = blob.lower()
    if any(word in low for word in ("could not resolve", "failed to connect",
                                    "timed out", "network is unreachable",
                                    "temporary failure in name resolution")):
        return "network is down (could not reach github.com during the push)"
    if any(word in low for word in ("host key verification failed",
                                    "remote host identification has changed",
                                    "no matching host key type", "known_hosts")):
        return "GitHub host key check failed (the SSH known_hosts file does not match github.com)"
    if "publickey" in low or "permission denied (publickey" in low:
        return ("GitHub rejected the SSH deploy key (it needs to be a write deploy key "
                "on zakker111/ctrl-v-music)")
    if any(word in low for word in ("authentication failed", "could not read username",
                                    "permission denied", "403", "401",
                                    "invalid username or password", "access denied")):
        return ("GitHub rejected the token (it needs Contents: Read and write on "
                "zakker111/ctrl-v-music)")
    if any(word in low for word in ("non-fast-forward", "fetch first", "rejected",
                                    "pre-receive hook declined", "protected branch")):
        return "the push was rejected by GitHub (the site changed or the token cannot push)"
    lines = [line.strip() for line in blob.splitlines() if line.strip()]
    detail = lines[-1] if lines else "git push failed"
    if len(detail) > 160:
        detail = detail[:157] + "..."
    return detail


def _failure_line(reason: str, mp3: Path, token_path: Path | None = None,
                  retry: bool = False, deploy_key: Path | None = None) -> str:
    path = Path(token_path or TOKEN_FILE)
    key_path = Path(deploy_key or DEPLOY_KEY)
    low = str(reason).lower()
    if any(word in low for word in ("deploy key", "known_hosts", "ssh")):
        action = DEPLOY_ACTION.format(key=key_path, path=path)
    elif "token" in low:
        action = TOKEN_ACTION.format(path=path)
    else:
        action = (
            f"Master can check the network and the GitHub deploy key at {key_path} "
            f"or token at {path} "
            "(Contents: Read and write on zakker111/ctrl-v-music, mode 600).")
    tail = ("Retry: the next day's run tries once more." if not retry
            else "Retry: the next day's run tries once more.")
    line = (f"Site publish failed: {reason}. The song stays safe at {mp3}. "
            f"{action} {tail}")
    return " ".join(line.split())


def _log_line(text: str, moment: dt.datetime, log_file: Path | None = None) -> str:
    line = (f"{moment.strftime('%Y-%m-%d %H:%M:%S')} | speaker: Slave | "
            + _safe_text(text))
    target = Path(log_file or PUBLISH_LOG)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")
    return line


def _refresh_log_pages(log_file: Path | None = None) -> None:
    """Rebuild the site and studio log pages after a publish log line.

    The live publisher logs its result after the push (it names the commit),
    so the log page is refreshed here to show the newest line at once.
    Temp test logs never touch the real site clone.
    """
    target = Path(log_file or PUBLISH_LOG).resolve()
    if target != Path(DEFAULT_PUBLISH_LOG).resolve():
        return
    try:
        import ctrlv_page
        ctrlv_page.write_log_pages(logs_dir=target.parent)
    except Exception:  # noqa: BLE001
        pass


def _read_pending(pending_file: Path | None = None) -> list[dict]:
    path = Path(pending_file or PENDING_FILE)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    return [row for row in data if isinstance(row, dict)]


def _write_pending(rows: list[dict], pending_file: Path | None = None) -> None:
    path = Path(pending_file or PENDING_FILE)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n",
                         encoding="utf-8")
    temporary.replace(path)


def _add_pending(result: dict, moment: dt.datetime, kind: str) -> None:
    rows = _read_pending()
    mp3 = Path(str(result.get("mp3") or ""))
    entry = {
        "mp3": str(mp3), "source": mp3.name,
        "name": result.get("name"), "style": result.get("style"),
        "date": _song_date(result, mp3), "bpm": result.get("bpm"),
        "key_name": result.get("key_name"), "duration_s": result.get("duration_s"),
        "kind": kind, "failed_date": moment.date().isoformat(),
        "last_try": moment.date().isoformat(),
        "added_at": moment.isoformat(timespec="seconds"),
    }
    rows = [row for row in rows if row.get("source") != entry["source"]]
    rows.append(entry)
    _write_pending(rows)


def _remove_pending(source: str) -> None:
    rows = _read_pending()
    kept = [row for row in rows if row.get("source") != source]
    if len(kept) != len(rows):
        _write_pending(kept)


def _publish_one(result: dict, kind: str, moment: dt.datetime, dry_run: bool,
                 workers: list[dict] | None) -> dict:
    mp3 = Path(str((result or {}).get("mp3") or ""))
    if not mp3.is_file():
        raise PublishError(f"song file is missing: {mp3}")
    name = str(result.get("name") or "SLAVE SONG")
    style = str(result.get("style") or "").strip().lower()
    workers = list(workers or [])
    first = workers[0] if workers else None
    clone = ensure_clone(remote=(first or {}).get("remote"),
                         env=(first or {}).get("env"))
    index = clone / "index.html"
    if not index.is_file():
        raise PublishError("index.html is missing in the site clone")
    html_text = index.read_text(encoding="utf-8")
    # A second card for the same recording is refused; a repeat of the same
    # song file stays idempotent and is handled by _choose_slug below.
    if f'data-source="{mp3.name}"' not in html_text:
        same = _recording_on_page(mp3, clone, html_text)
        if same:
            raise PublishError(
                f"the same recording is already on the page as audio/{same}")
    slug, already = _choose_slug(result, mp3, clone, html_text)
    audio_rel = f"audio/{slug}.mp3"
    iso = _song_date(result, mp3)
    if already:
        return {
            "ok": True, "published": False, "already": True, "dry_run": dry_run,
            "slug": slug, "audio": audio_rel, "date": iso, "name": name,
            "style": style,
            "line": f"Site already has {name} ({style}) at {audio_rel}.",
        }
    card = make_card(result, mp3, slug)
    new_html = update_index_html(html_text, card)
    audio_dir = clone / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    destination = clone / audio_rel
    _backup_index(index, moment)
    shutil.copyfile(mp3, destination)
    index.write_text(new_html, encoding="utf-8")
    problems = page_problems(new_html, slug, card, destination, html_text)
    if problems:
        index.write_text(html_text, encoding="utf-8")
        destination.unlink(missing_ok=True)
        raise PublishError("site check failed before push: " + "; ".join(problems))
    add_paths = [audio_rel, "index.html"]
    try:
        import ctrlv_page
        (clone / ctrlv_page.LOG_PAGE).write_text(ctrlv_page.build_log_page(), encoding="utf-8")
        add_paths.append(ctrlv_page.LOG_PAGE)
    except Exception:  # noqa: BLE001
        pass
    added = _git(["-C", str(clone), "add"] + add_paths)
    if added.returncode != 0:
        raise PublishError("git add failed in the site clone")
    message = f"Add slave song: {name} ({style}) for {iso}"
    committed = _git([
        "-C", str(clone), "-c", "user.name=Slave",
        "-c", "user.email=slave@localhost", "commit", "-m", message, "--quiet",
    ])
    if committed.returncode != 0:
        detail = _safe_text((committed.stderr or committed.stdout or "").strip())
        raise PublishError(f"git commit failed: {detail[:140] or 'unknown reason'}")
    sha_proc = _git(["-C", str(clone), "rev-parse", "--short", "HEAD"])
    sha = (sha_proc.stdout or "").strip() or "unknown"
    outcome = {
        "ok": True, "published": not dry_run, "dry_run": dry_run,
        "slug": slug, "audio": audio_rel, "card": card, "commit": sha,
        "commit_message": message, "date": iso, "name": name, "style": style,
        "size_bytes": _song_size(mp3),
    }
    if dry_run:
        sync_local_page(new_html)
        outcome["local_page"] = str(LOCAL_PAGE)
        outcome["line"] = (
            f"Site publish dry run: {name} ({style}) -> {audio_rel} + card in "
            f"index.html; commit {sha} \"{message}\"; not pushed.")
        return outcome
    if not workers:
        raise PublishError("no GitHub credentials for publish")
    guard_note = run_push_guard(clone)
    outcome["guard"] = guard_note
    pushed = None
    reason = ""
    for worker in workers:
        pushed = _push_to(clone, worker)
        if pushed.returncode == 0:
            break
        reason = _push_reason(pushed, str(worker.get("token") or ""))
        pushed = None
    if pushed is None:
        raise PublishError(reason or "git push failed")
    sync_local_page(new_html)
    live_ok, live_url, live_note = True, SITE_URL + audio_rel, "not checked"
    if REMOTE_URL == SSH_REMOTE_URL:
        live_ok, live_url, live_note = _live_audio_status(audio_rel)
    outcome["live_url"] = live_url
    outcome["live_check"] = live_note
    if not live_ok:
        # The push is real and the commit is live; only the page copy is slow.
        outcome["ok"] = True
        outcome["live_ready"] = False
        outcome["line"] = (
            f"Site pushed: {name} ({style}) -> {audio_rel}, card in index.html, "
            f"commit {sha}. The live page has not shown the new link yet "
            f"({live_note}) at {live_url}; it usually takes about a minute. "
            f"The song stays safe at {mp3}.")
        return outcome
    outcome["line"] = (
        f"Site published: {name} ({style}) -> {audio_rel}, card in index.html, "
        f"commit {sha}, live audio link 200.")
    return outcome


def _retry_pending(moment: dt.datetime, workers: list[dict]) -> list[dict]:
    """Retry each old pending song once on the first run of a new day."""
    today = moment.date().isoformat()
    rows = _read_pending()
    kept: list[dict] = []
    outcomes: list[dict] = []
    changed = False
    for entry in rows:
        failed = str(entry.get("failed_date") or "")
        last_try = str(entry.get("last_try") or "")
        if not (failed and failed < today and last_try != today):
            kept.append(entry)
            continue
        result = {
            "mp3": entry.get("mp3"), "name": entry.get("name"),
            "style": entry.get("style"), "date": entry.get("date"),
            "bpm": entry.get("bpm"), "key_name": entry.get("key_name"),
            "duration_s": entry.get("duration_s"),
        }
        try:
            outcome = _publish_one(result, str(entry.get("kind") or "daily"),
                                   moment, False, workers)
            line = _log_line(outcome["line"].replace(
                "Site published:", "Site published (retry):", 1), moment)
            outcome["line"] = line
            outcomes.append(outcome)
            changed = True
        except Exception as exc:  # noqa: BLE001
            reason = str(exc) if isinstance(exc, PublishError) else (
                f"publish failed ({type(exc).__name__})")
            mp3 = Path(str(entry.get("mp3") or ""))
            message = _failure_line(reason, mp3, retry=True)
            line = _log_line(message, moment)
            outcomes.append({"ok": False, "published": False, "line": line,
                             "retry": True, "source": entry.get("source")})
            entry["last_try"] = today
            kept.append(entry)
            changed = True
    if changed:
        _write_pending(kept)
    return outcomes


def publish_result(result: dict, kind: str = "daily", now=None,
                   dry_run: bool = False, log_file: Path | None = None,
                   token_file: Path | None = None,
                   pending_file: Path | None = None) -> dict:
    """Publish one finished song. Never raises; returns a plain result dict."""
    moment = _now(now)
    mp3 = Path(str((result or {}).get("mp3") or ""))
    global PUBLISH_LOG
    old_log = PUBLISH_LOG
    if log_file is not None:
        PUBLISH_LOG = Path(log_file)
    try:
        workers, credential_error = _credentials(token_file)
        if dry_run:
            try:
                return _publish_one(result, kind, moment, True, workers)
            except Exception as exc:  # noqa: BLE001
                reason = str(exc) if isinstance(exc, PublishError) else (
                    f"publish failed ({type(exc).__name__})")
                return {"ok": False, "published": False, "dry_run": True,
                        "line": _failure_line(reason, mp3)}
        if not mp3.is_file():
            line = _failure_line(f"song file is missing: {mp3}", mp3)
            _log_line(line, moment)
            return {"ok": False, "published": False, "line": line}
        blocked = _gate_problems(result, kind)
        if blocked:
            line = _log_line(
                f"Site publish stopped: {'; '.join(blocked)}. "
                f"The song stays safe at {mp3}.", moment)
            return {"ok": False, "published": False, "stopped": True,
                    "line": line, "reason": "; ".join(blocked)}
        try:
            with _publish_lock():
                return _publish_locked(result, kind, moment, workers, mp3,
                                       token_file, pending_file,
                                       credential_error)
        except PublishError as exc:
            line = _log_line(f"Site publish stopped: {exc}. "
                             f"The song stays safe at {mp3}.", moment)
            return {"ok": False, "published": False, "stopped": True,
                    "line": line, "reason": str(exc)}
    finally:
        PUBLISH_LOG = old_log


def _publish_locked(result: dict, kind: str, moment: dt.datetime,
                    workers: list[dict], mp3: Path,
                    token_file: Path | None, pending_file: Path | None,
                    credential_error: str = "") -> dict:
    """The real push work, under the one publish lock."""
    if not workers:
        line = _failure_line(credential_error, mp3, token_path=token_file)
        logged = _log_line(line, moment)
        _add_pending(result, moment, kind)
        return {"ok": False, "published": False,
                "line": logged, "reason": credential_error}
    retries = _retry_pending(moment, workers)
    try:
        outcome = _publish_one(result, kind, moment, False, workers)
    except Exception as exc:  # noqa: BLE001
        reason = str(exc) if isinstance(exc, PublishError) else (
            f"publish failed ({type(exc).__name__})")
        if reason.startswith(("site check failed", "the same recording",
                               "push guard refused", "the push guard")):
            # A broken page is not a network problem: never queue it for retry.
            line = _log_line(f"Site publish stopped: {reason}. "
                             f"The song stays safe at {mp3}.", moment)
            return {"ok": False, "published": False, "stopped": True,
                    "line": line, "reason": reason, "retries": retries}
        line = _failure_line(reason, mp3, token_path=token_file)
        _log_line(line, moment)
        _refresh_log_pages()
        _add_pending(result, moment, kind)
        outcome = {"ok": False, "published": False, "line": line,
                   "reason": reason}
        outcome["retries"] = retries
        return outcome
    if outcome.get("already"):
        _remove_pending(mp3.name)
        outcome["retries"] = retries
        return outcome
    line = _log_line(outcome["line"], moment)
    outcome["line"] = line
    _remove_pending(mp3.name)
    _refresh_log_pages()
    outcome["retries"] = retries
    return outcome


# ------------------------------------------------------------- catch-up check
# Any finished Slave song that is on disk but not on the live page is pushed
# here.  The check runs after every auto-publish and on the song timers, so
# the newest songs never wait for 06:15, 06:45, 12:00 or Sunday.
SONG_LOG = LOGS_DIR / "song-log.jsonl"
CATCH_UP_LIVE_TRIES = 6
CATCH_UP_LIVE_DELAY = 10.0


def _norm_title(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", str(text or "").lower()))


def _page_cards(html_text: str) -> list[dict]:
    """Every song card on the page: slug, date, source, title, stamp."""
    cards: list[dict] = []
    pattern = re.compile(
        r'<section class="song" data-slug="([^"]+)"[^>]*?data-date="([^"]*)"'
        r'[^>]*?data-source="([^"]*)"[^>]*?>\s*<h2>(.*?)<span', re.S)
    for match in pattern.finditer(html_text or ""):
        slug, date, source, title = match.groups()
        title = html_lib.unescape(re.sub(r"<[^>]+>", "", title)).strip()
        found = re.search(r"(\d{8}-\d{6})", slug)
        stamp = found.group(1) if found else str(date or "").replace("-", "")
        cards.append({"slug": slug, "date": date, "source": source,
                      "title": title, "stamp": stamp})
    return cards


def _file_stamp(mp3: Path) -> str:
    parsed = _parse_source(Path(mp3))
    if parsed.get("date") and parsed.get("time"):
        return f"{parsed['date']}-{parsed['time']}"
    try:
        return dt.datetime.fromtimestamp(Path(mp3).stat().st_mtime).strftime("%Y%m%d-%H%M%S")
    except OSError:
        return ""


def _local_candidates(songs_dir: Path | None = None,
                      song_log: Path | None = None) -> list[dict]:
    """Finished local songs on disk: from the song log, plus any mp3 sidecar."""
    folder = Path(songs_dir or SONGS_DIR)
    log = Path(song_log or SONG_LOG)
    rows: dict[str, dict] = {}
    if log.is_file():
        try:
            lines = log.read_text(encoding="utf-8").splitlines()
        except OSError:
            lines = []
        for line in lines:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and row.get("audio_path"):
                rows[Path(str(row["audio_path"])).name] = row
    if folder.is_dir():
        for mp3 in sorted(folder.glob("*.mp3")):
            rows.setdefault(mp3.name, {"audio_path": str(mp3)})
    results: list[dict] = []
    for source, row in rows.items():
        mp3 = folder / source
        if not mp3.is_file():
            continue
        side = mp3.with_suffix(".json")
        meta: dict = {}
        if side.is_file():
            try:
                data = json.loads(side.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    meta = data
            except (OSError, ValueError):
                meta = {}
        name = str(meta.get("name") or row.get("title") or "").strip()
        style = str(meta.get("style") or meta.get("genre")
                    or row.get("genre") or "").strip().lower()
        duration = meta.get("duration_s") or row.get("length_s")
        try:
            duration = float(duration) if duration else None
        except (TypeError, ValueError):
            duration = None
        if not duration:
            wav = mp3.with_suffix(".wav")
            duration = _wav_duration(wav) if wav.is_file() else None
        result = {
            "mp3": str(mp3), "name": name, "style": style,
            "date": str(meta.get("date") or _song_date(row, mp3)),
            "bpm": meta.get("bpm") or row.get("bpm"),
            "key_name": meta.get("key_name") or row.get("key_name") or "",
            "duration_s": duration,
            "checks": meta.get("checks") or row.get("checks") or [],
            "genre_name": meta.get("genre_name") or "",
            "mood": meta.get("mood") or "",
            "source": source,
        }
        results.append(result)
    results.sort(key=lambda r: (str(r.get("date") or ""), Path(r["mp3"]).name))
    return results


def _catch_up_plan(cards: list[dict], candidates: list[dict], clone: Path) -> tuple[list[dict], list[dict]]:
    """Split local songs into (to publish, skipped with a plain reason)."""
    by_slug = {c["slug"]: c for c in cards}
    sources = {c["source"] for c in cards}
    latest_title: dict[str, str] = {}
    for card in cards:
        key = _norm_title(card["title"])
        stamp = str(card.get("stamp") or "")
        if key and stamp > latest_title.get(key, ""):
            latest_title[key] = stamp
    todo: list[dict] = []
    skipped: list[dict] = []
    for result in candidates:
        mp3 = Path(str(result.get("mp3") or ""))
        source = mp3.name
        name = str(result.get("name") or "").strip()
        if source in sources:
            skipped.append({"source": source, "name": name, "reason": "already on the page"})
            continue
        checks = result.get("checks") if isinstance(result.get("checks"), list) else []
        if not checks:
            skipped.append({"source": source, "name": name, "reason": "no checks recorded"})
            continue
        failed = [str((row or {}).get("label") or "a check")
                  for row in checks if not (row or {}).get("ok")]
        if failed:
            skipped.append({"source": source, "name": name,
                            "reason": "checks failed: " + ", ".join(failed)})
            continue
        style = str(result.get("style") or "").strip().lower()
        if style not in STYLE_META:
            skipped.append({"source": source, "name": name,
                            "reason": f"unknown style {style or 'missing'}"})
            continue
        words = set(re.findall(r"[a-z0-9]+", name.lower()))
        if not name or words & JUNK_WORDS:
            skipped.append({"source": source, "name": name, "reason": "junk name"})
            continue
        if not result.get("duration_s"):
            skipped.append({"source": source, "name": name, "reason": "length is missing"})
            continue
        try:
            same = _recording_on_page(mp3, clone, "\n".join(
                f'audio/{c["slug"]}.mp3' for c in cards))
        except OSError:
            same = None
        if same:
            skipped.append({"source": source, "name": name,
                            "reason": f"same recording already on the page as audio/{same}"})
            continue
        title_key = _norm_title(name)
        stamp = _file_stamp(mp3)
        if title_key in latest_title and stamp <= latest_title[title_key]:
            skipped.append({"source": source, "name": name,
                            "reason": "an equal or newer take of this title is on the page"})
            continue
        todo.append(result)
    return todo, skipped


def _live_page_status(slugs: list[str], tries: int | None = None,
                      delay: float | None = None):
    """Ask the live page for the new cards. Returns (ok, card count, note, url)."""
    url = SITE_URL + "index.html"
    rounds = int(CATCH_UP_LIVE_TRIES if tries is None else tries)
    pause = float(CATCH_UP_LIVE_DELAY if delay is None else delay)
    note = "no answer"
    count = 0
    wanted = [s for s in slugs if s]
    for attempt in range(max(1, rounds)):
        try:
            request = urllib.request.Request(url, headers={"Cache-Control": "no-cache"})
            with urllib.request.urlopen(request, timeout=LIVE_CHECK_TIMEOUT) as answer:
                text = answer.read().decode("utf-8", "replace")
            cards = _page_cards(text)
            count = len(cards)
            have = {c["slug"] for c in cards}
            missing = [s for s in wanted if s not in have]
            if not missing:
                return True, count, "all new cards are on the live page", url
            note = f"{len(missing)} new card(s) not on the live page yet"
        except Exception as exc:  # noqa: BLE001
            note = type(exc).__name__
        if attempt + 1 < rounds:
            time.sleep(pause)
    return False, count, note, url


def catch_up(kind: str = "catch-up", now=None, songs_dir: Path | None = None,
             song_log: Path | None = None, pending_file: Path | None = None,
             log_file: Path | None = None, dry_run: bool = False,
             verify_live: bool = True) -> dict:
    """Push every finished song on disk that is not on the live page. Never raises."""
    moment = _now(now)
    global PUBLISH_LOG
    old_log = PUBLISH_LOG
    if log_file is not None:
        PUBLISH_LOG = Path(log_file)
    try:
        candidates = _local_candidates(songs_dir, song_log)
        workers, credential_error = _credentials()
        try:
            with _publish_lock() as _locked:
                clone = ensure_clone(remote=(workers[0] if workers else {}).get("remote"),
                                     env=(workers[0] if workers else {}).get("env"))
                index = clone / "index.html"
                html_text = index.read_text(encoding="utf-8") if index.is_file() else ""
                cards = _page_cards(html_text)
                todo, skipped = _catch_up_plan(cards, candidates, clone)
                published: list[dict] = []
                failed: list[dict] = []
                if todo and not dry_run and not workers:
                    line = _log_line(f"Catch-up check: {len(todo)} song(s) wait for "
                                     f"GitHub credentials ({credential_error}).", moment)
                    return {"ok": False, "published": [], "skipped": skipped,
                            "failed": [r["name"] for r in todo], "line": line,
                            "live_cards": len(cards), "live_ok": False}
                for result in todo:
                    mp3 = Path(str(result.get("mp3") or ""))
                    try:
                        outcome = _publish_one(result, kind, moment, dry_run, workers)
                        note = str(outcome.get("line") or "")
                        if not dry_run:
                            note = _log_line(note.replace(
                                "Site published:", "Catch-up published:", 1)
                                .replace("Site pushed:", "Catch-up pushed:", 1), moment)
                        published.append({"name": result.get("name"),
                                          "slug": outcome.get("slug"),
                                          "audio": outcome.get("audio"),
                                          "live_ready": outcome.get("live_ready", True),
                                          "line": note})
                        if not dry_run and outcome.get("slug"):
                            cards.append({"slug": outcome.get("slug"),
                                          "title": result.get("name") or "",
                                          "source": mp3.name,
                                          "stamp": _file_stamp(mp3),
                                          "date": result.get("date") or ""})
                            _remove_pending(mp3.name)
                    except Exception as exc:  # noqa: BLE001
                        reason = str(exc) if isinstance(exc, PublishError) else (
                            f"publish failed ({type(exc).__name__})")
                        line = _failure_line(reason, mp3)
                        if not dry_run:
                            _log_line(line, moment)
                            _add_pending(result, moment, kind)
                        failed.append({"name": result.get("name"),
                                       "source": mp3.name, "reason": reason})
                live_ok, live_cards, live_note = True, len(cards), "not checked"
                slugs = [p["slug"] for p in published if p.get("slug")]
                if (verify_live and not dry_run and slugs
                        and REMOTE_URL == SSH_REMOTE_URL):
                    live_ok, live_cards, live_note, _url = _live_page_status(slugs)
                parts = []
                if published:
                    names = ", ".join(str(p["name"]) for p in published)
                    parts.append(f"Catch-up check pushed {len(published)} song(s): {names}")
                else:
                    parts.append("Catch-up check found no song missing from the live page")
                if failed:
                    parts.append(f"{len(failed)} failed: "
                                 + ", ".join(str(f.get("name")) for f in failed))
                parts.append(f"live card count {live_cards}" + (
                    " (confirmed on the live page)" if live_ok and published
                    else (f" ({live_note})" if published else "")))
                line = ", ".join(parts) + "."
                if published and not dry_run:
                    line = _log_line(line, moment)
                    _refresh_log_pages()
                return {"ok": not failed, "published": published,
                        "skipped": skipped, "failed": failed, "line": line,
                        "live_ok": live_ok, "live_cards": live_cards,
                        "live_note": live_note}
        except PublishError as exc:
            line = _log_line(f"Catch-up check stopped: {exc}.", moment)
            return {"ok": False, "published": [], "skipped": [], "failed": [],
                    "line": line, "reason": str(exc)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "published": [], "skipped": [], "failed": [],
                "line": f"Catch-up check failed: {type(exc).__name__}."}
    finally:
        PUBLISH_LOG = old_log


def _log_line_echo(line: str) -> str:
    """Return the exact logged line from the latest publish log entry."""
    try:
        lines = Path(PUBLISH_LOG).read_text(encoding="utf-8").splitlines()
        if lines:
            return lines[-1]
    except OSError:
        pass
    return line


def _duration_from_file(mp3: Path, value: float | None) -> float:
    if value is not None:
        return float(value)
    wav = mp3.with_suffix(".wav")
    if wav.is_file():
        duration = _wav_duration(wav)
        if duration:
            return duration
    raise PublishError("song length is missing (pass --duration or keep the .wav beside the .mp3)")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Publish a finished Slave song to CTRL-V songs")
    parser.add_argument("--mp3", required=True, help="finished MP3 in hardcoded-music/songs/")
    parser.add_argument("--name", default="", help="song title, e.g. NEON STATIC")
    parser.add_argument("--style", default="",
                        help="rave, sky, pulse, funk, modem, neon, arcade or voice")
    parser.add_argument("--date", default="", help="song date YYYY-MM-DD")
    parser.add_argument("--bpm", type=int, default=0, help="real BPM from the render")
    parser.add_argument("--key", default="", help="real key, e.g. A minor")
    parser.add_argument("--duration", type=float, default=None,
                        help="real length in seconds (default: read the .wav beside the .mp3)")
    parser.add_argument("--kind", default="daily", choices=["daily", "idle", "chat", "manual"])
    parser.add_argument("--dry-run", action="store_true",
                        help="make the local commit and card but do not push")
    args = parser.parse_args(argv)
    mp3 = Path(args.mp3).resolve()
    if not mp3.is_file():
        print(f"Site publish failed: song file is missing: {mp3}.")
        return 1
    parsed = _parse_source(mp3)
    name = args.name.strip() or (parsed.get("name", "").replace("_", " ").strip() or "SLAVE SONG")
    style = args.style.strip().lower()
    if not style:
        for candidate in STYLE_META:
            if f"_{candidate.upper()}_" in mp3.name.upper() or f"_{candidate.upper()}" in mp3.name.upper():
                style = candidate
                break
    date = args.date.strip() or _song_date({}, mp3)
    try:
        duration = _duration_from_file(mp3, args.duration)
    except PublishError as exc:
        print(f"Site publish failed: {exc}. The song stays safe at {mp3}.")
        return 1
    result = {
        "mp3": str(mp3), "name": name, "style": style, "date": date,
        "bpm": args.bpm, "key_name": args.key, "duration_s": duration,
    }
    outcome = publish_result(result, kind=args.kind, dry_run=args.dry_run)
    print(outcome.get("line") or "Site publish finished.")
    if args.dry_run and outcome.get("ok"):
        print("Commit:", outcome.get("commit"), "-", outcome.get("commit_message"))
        print("Card:")
        print(outcome.get("card", ""))
        clone = Path(CLONE_DIR)
        shown = _git(["-C", str(clone), "show", "--stat", "--oneline", "--decorate=short", "HEAD"])
        if shown.returncode == 0 and (shown.stdout or "").strip():
            print(shown.stdout.strip())
        print("Local song list:", outcome.get("local_page", str(LOCAL_PAGE)))
    return 0 if outcome.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
