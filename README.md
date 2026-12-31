# CTRL-C — CTRL-V and Jaska Slave songs

CTRL-C is the song site for CTRL-V and the Jaska Slave songs. It is a static page
(`index.html`) with a small player and a list of songs. All songs are
instrumental and original. The music is written by Python code in this repo, not
recorded from other songs.

Live page: https://zakker111.github.io/ctrl-v-music/

There are two song makers:

- **CTRL-V studio** (`studio/`, `make_*.py`, `bin/ctrlv-*`) — the older fixed
  song engines and the "song of the day" engine, in this repo.
- **Slave songs** — made on the Jaska laptop from a copy of the same studio and
  pushed to this repo. That code lives in `hardcoded-music/` on Jaska, not here.

Both write real audio files (WAV, MP3, FLAC) and a MIDI score, check the audio,
score the music, and publish a card and MP3 to this site.

## What songs are in the repo now

The page has CTRL-V songs (old and daily) and Slave songs. The full list is on
the live page. A few starting points: `audio/all-in.mp3`, `audio/comet-rush.mp3`,
`audio/calm-storm.mp3`, and the daily songs `audio/daily-<style>-<YYYYMMDD>.mp3`.

## How a song is made

### 1. Pick a style

A song starts from a style:

- The CTRL-V fixed engines use styles such as rave, tracker module, techno,
  tracker funk, lo-fi chill, dark synthwave, 8-bit NES (WTF), game tribute,
  hardcore uplift, drum & bass, industrial metal and dubstep.
- The song-of-the-day engine rotates six module-era styles
  (`rave`, `sky`, `pulse`, `funk`, `modem`, `neon`) and uses the 8-bit WTF style
  every Sunday.
- Slave songs use over 30 chip genres in
  `hardcoded-music/studio/studio/genre_song.py` (arcade chase, boss fight,
  platformer, racing, RPG town, dungeon, shooter, jazz chip, blues chip, metal
  chip, hardcore, breakbeat, house, techno, eurodance, dub, reggae, latin,
  waltz, ballad, march, shanty, western, horror, trap, drill and more). Each
  genre has its own BPM range, scales, drum feel, lead sound, chord style, bass
  line and song structure.

### 2. Prompting

In chat on Jaska, Master asks for a song in plain words, for example:

- `!slave make song` or `make a song` — pick a style automatically.
- `!slave make song <style>` — force a style (for example `!slave make song neon`).
- `!slave edit song <name>: <change>` — change tempo, key or instruments.
- `!slave remix song <name> in <style>` — same tune, new style.
- `!slave mashup <song A> + <song B>` — merge two songs.
- `!slave make loop <prompt or style>` — 10 to 30 second seamless loop.
- `!slave analyse song <name>`, `!slave longer song <name>`,
  `!slave publish song <name>`.
- `python3 hardcoded-music/code/cli.py --daily` makes today's song once;
  `--song [style] [--seed N]` makes one song by hand; `--catch-up` pushes any
  finished song that is not on the live page yet.

When no style is named, Slave chooses by its taste model
(`hardcoded-music/taste.json`): it avoids the last genre and yesterday's genre,
boosts genres it has not used yet, and prefers genres that scored well with the
music judge. Master's ratings (`hardcoded-music/master-ratings.json`) also push
high-rated genres up and low-rated genres down.

Every music prompt gets a short style note: fast, off-beat DOS and Nintendo
chiptune with the raw fast-punk drive of P Doom and Oi Polloi's T.H.C. EP.
Slave's own song runs also pick a random "own prompt" from a list of 10 ideas
(for example "bright and bouncy, then a dark fast middle", "odd scale then a
fast run"), so every song tries something a little different.

The song's style or mood name also reaches the song engine, and the song name
and sidecar record the genre, key, BPM and mood so the plan can be rebuilt.

### 3. Tempo, key and structure

- **Seed:** a song is built from a number. The same seed always gives the same
  song. The date (and time and a short token) is the seed, so a re-run of a date
  gives the same daily song. A retry uses a new seed.
- **Key and scale:** picked from the genre's allowed scales (major, minor,
  phrygian, harmonic minor, dorian, lydian, mixolydian, blues, hijaz) and
  transposed to a key root. Slave can add a "dark scale" or "bright scale"
  modifier that switches the scale.
- **Tempo:** picked inside the genre's BPM window; "fast" or "slow" modifiers
  move it by about 7 to 10 %. Meters can be 4/4 or 3/4 (waltz).
- **Structure:** the plan builds sections such as intro, A, hook, B, break,
  final and outro, with a bang ending. Some genres use "two feels" (two grooves
  in one song).
- **Melody and chords:** the lead phrases are written from the chord tones and
  scale of the song, with a seeded rhythm. Chords follow the genre's chord style
  (triads, sevenths, power chords, blues 12-bar). Bass, arps, drums, pads and
  stabs are all code voices in `studio/chip.py`, `studio/dsp.py`,
  `studio/dos_fm.py`, `studio/pop.py` and the style modules.

### 4. Mix and master

`studio/module6.py` (`finish()`) does the mix and master for every song:

- balances all stems with fixed gains per style, sidechain ducking and reverb and
  delay sends;
- sets the loudness target (RMS) per style, a master ceiling, and a true-peak
  target (about -0.85 dBFS, with extra headroom for the daily song so the MP3
  encode stays under -0.3 dBFS);
- runs a limiter and a final fade-out, and keeps the stereo image wide but
  mono-safe.

The render writes WAV 24-bit 44.1 kHz, a MIDI file of the notes, MP3 320 kbps
and FLAC (ffmpeg).

### 5. Checks and score

Every song must pass six audio checks before it can be published:

1. length at least 60 seconds;
2. 0 clipped samples;
3. MP3 true peak at most -0.3 dBFS;
4. loudness between -12.5 and -10.0 LUFS;
5. stereo correlation at least 0.5;
6. MIDI notes at least 100.

The music judge (`hardcoded-music/studio/music_judge.py`) then reads the WAV,
the MP3 loudness and the MIDI score and scores six areas with a total out of
100:

| Area | Weight |
|---|---|
| melody | 25 % |
| harmony | 15 % |
| rhythm | 20 % |
| arrangement | 15 % |
| mix | 15 % |
| musicality | 10 % |

The pass bar is **62**. A song under 62 gets a fix list (melody, harmony,
rhythm, arrangement, mix) and the maker retries with the fix and a new seed,
then keeps the best take that also passes the six audio checks. An originality
score (0 to 100) compares the song with the catalog of earlier songs. Master's
own ratings (1 to 5) are stored in `hardcoded-music/master-ratings.json` and
shown on the card as a "MASTER RATED x/5" badge.

## How a song is published

1. **Song files** go to `songs/` (WAV, MP3, FLAC, MIDI) and for Slave songs
   also the sidecar `.json` and `.score.json` in `hardcoded-music/songs/`.
2. **MP3:** a clean copy goes to `audio/` in this repo, for example
   `audio/daily-rave-20261230.mp3` or `audio/slave-jazz-chip-3-20261231-000811.mp3`.
3. **Page card:** a `<section class="song">` card is added to `index.html` with
   the title, style badge, date, BPM, key, length, file size and the audio
   player. Daily songs go after the `<!-- DAILY-CARDS -->` marker; Slave songs
   go after `<!-- SLAVE-CARDS -->` in the Slave songs section. The page keeps at
   most one card per slug or date.
4. **Cover art:** Slave cover art is made by the art maker in Night Sauna Radio
   pixel style (`makers/art/` in this repo, also `dashboard/art_maker.py` on
   Jaska). Plain covers go to `art/`, animated 8-second loops to `art/anim/`,
   and the gallery list is `art/index.json`. The page shows them in the "Slave
   art — Night Sauna Radio" and "ORIGINAL ART" sections.
5. **Local copy:** `publish_song.py` also writes the same song list to the
   local studio page `hardcoded-music/studio/index.html` with a `<base>` link to
   the live site, and keeps up to 20 backups of `index.html` in
   `hardcoded-music/logs/index-backups/`.
6. **Push to GitHub Pages:** the clone in `slave-workspace/ctrl-v-music-site`
   commits `index.html` and `audio/` and pushes to `main` on
   `git@github.com:zakker111/ctrl-v-music.git`. GitHub Pages serves the site from
   `main`. After a push the publisher asks the live URL for the new MP3 (up to 3
   tries) and notes the result in the log. If a push fails, the song stays safe
   in `hardcoded-music/songs/`, one line goes to the log, and the song goes to
   `hardcoded-music/logs/publish-pending.json` for one catch-up try on the next
   run.

Before every push the site's own guard `guard_push.py` runs. It refuses the
push when `index.html` gets smaller than 50 kB, contains PLACEHOLDER, or loses
cards that were not asked to be removed.

### Automatic timers

- **GitHub Actions, song of the day:** `.github/workflows/daily-song.yml` runs
  every day at 06:00 UTC (and can be started by hand). It installs
  `requirements.txt`, renders one daily song with
  `python make_daily.py --out build --site-dir . --publish`, and commits and
  pushes the new card and MP3 to `main`. The same date always gives the same
  song.
- **Jaska, Slave daily song:** `home-slave-music.timer` runs
  `python3 hardcoded-music/code/cli.py --daily` at 06:15, 06:45 and 12:00 local
  time (the later times are retries). It picks the style from Slave's taste,
  uses the date as seed, retries once on a failure, logs one line, publishes,
  and can also make idle songs when the laptop is idle.

### Log cards on the page

Right under the heading, `index.html` has two collapsible cards. Both are closed
by default and open with one click:

- **Song log** — every song card on the page, newest first, with the song name
  and its time stamp (date and time).
- **Art log** — every file in `art/` (stills, loops and original art), newest
  first, with the file path, time stamp and real size.

Both cards are rebuilt from the real repo files by `makers/page/build_logs.py`
(`python3 makers/page/build_logs.py`). The page builders call the same rebuild
after a song or art change, so the cards stay right when new files land. Time
stamps come from real data only: the song card data and audio file names
(`YYYYMMDD-HHMMSS`), the art index files (`art/index.json` created,
`art/anim/index.json` and `art/original/anim/index.json` made_at), the page card
`data-created`, art file names, then git file dates and the file date on disk.

## Makers in this repo

### Art maker (`makers/art/`)

Draws the Night Sauna Radio pixel covers and the animated loops. No image model
and no network: Pillow and numpy draw every pixel.

- `art_maker.py` takes a prompt or a cover title and draws the still art.
- `art_sauna.py` and `art_variety.py` draw the scenes, cast, bubbles and
  captions. `art_style.py` and `art_similarity.py` check the style and keep new
  art different from old art.
- `art_animate.py` makes the seamless 8 s, 15 fps loops from a still: MP4 900 and
  512, WebP 320, GIF.
- `art_original_animate.py` makes the gentle loops for the 7 original covers.
- `master_level.py` is the small caller check the art command uses.

Commands (run from the repo root):

```bash
python3 makers/art/art_maker.py --make-art "night sauna, husky, beer, moon"
python3 makers/art/art_maker.py --cover "CALM STORM"
python3 makers/art/art_animate.py --art <art-slug>
python3 makers/art/art_animate.py --all
python3 makers/art/art_original_animate.py
```

Inputs: the prompt or cover title, the 7 original covers and the gallery data.
Outputs: a 512 px still in the gallery and in `art/`, loop files in
`art/anim/` (and `art/original/anim/`), the index files, and the gallery cards
in `index.html`. On a fresh clone, the gallery and originals paths come from the
Jaska project folders (`hardcoded-music/gallery`, `hardcoded-music/originals`);
the repo copy finds them when the repo sits inside the project folder.

### Video maker (`makers/video/`)

Builds the 1080p 30 fps MP4 music video. `slave_video.py` made the shipped
`video/ctrl-v-best-bangers.mp4` (20:24, 103.3 MB) from the list file
`makers/video/best-bangers.txt`. `ctrlv_video.py` is the fixed-song builder for
the same song set.

Commands (run from the repo root):

```bash
python3 makers/video/slave_video.py check makers/video/best-bangers.txt
python3 makers/video/slave_video.py plan  makers/video/best-bangers.txt
python3 makers/video/slave_video.py make  makers/video/best-bangers.txt --out video/ctrl-v-best-bangers.mp4
python3 makers/video/ctrlv_video.py plan
python3 makers/video/ctrlv_video.py audio
python3 makers/video/ctrlv_video.py all --target-mb 97
```

The list file is the prompt/command form: title, `target_mb`, intro switch, then
the song names and the art loop names in order. See `makers/video/best-bangers.txt`
(the shipped list) and `makers/video/example-video.txt`. Inputs: MP3s in
`audio/`, art and loops in `art/`, Master's ratings
(`hardcoded-music/master-ratings.json` on Jaska), the fonts in
`sauna-site/public/assets/fonts/` and ffmpeg. Outputs: the MP4, the poster JPG,
a report JSON, and optional preview or frame sheet. On a fresh clone, `audio/`
and `art/` are the main inputs; ratings, gallery and fonts come from the Jaska
project folders.

### Page builder tools (`makers/page/`)

- `publish_song.py` — card builder and publisher for a finished song. It reads
  the MP3 and its sidecar, builds the song card, adds it to `index.html`, copies
  the MP3 to `audio/`, updates the local page, runs `guard_push.py`, commits and
  pushes. Command:
  `python3 makers/page/publish_song.py --mp3 <mp3> --name <title> --style <style> --date YYYY-MM-DD --bpm N --key "A minor"`.
- `ctrlv_page.py` — keeps the page order (page text, new songs, art, old
  songs), writes `log.html`, and builds the Song log and Art log cards from the
  real repo files. Command: `python3 makers/page/ctrlv_page.py index.html`.
- `build_logs.py` — rebuilds only the Song log and Art log cards. Command:
  `python3 makers/page/build_logs.py`.
- `guard_push.py` and `make_daily.py` stay in the repo root. `guard_push.py`
  checks a push: `python3 guard_push.py --index index.html --baseline-ref origin/main`.
  `make_daily.py` is the daily song runner: it renders, checks and publishes one
  song of the day (`./bin/ctrlv-daily --date 2026-12-24 --site-dir . --publish`).

## Setup on a fresh machine

Needs Linux (or macOS), Python 3.12 or newer, git, and ffmpeg.

1. Clone the repo and enter it:

   ```bash
   git clone https://github.com/zakker111/ctrl-v-music.git
   cd ctrl-v-music
   ```

2. Make a virtual environment and install the Python packages:

   ```bash
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```

   Packages: `numpy`, `scipy`, `soundfile`, `pedalboard`, `mido`.

3. Install ffmpeg (needed for MP3/FLAC encode and loudness measure):

   ```bash
   sudo apt-get update && sudo apt-get install -y ffmpeg
   ```

   The code uses `bin/ffmpeg` if it is there, else the `ffmpeg` on `PATH`.

4. Folders used by the site: `index.html`, `audio/`, `art/`, `art/anim/`,
   `studio/`, `bin/`, `songs/` (local render output, not needed by the page).

### Make and publish a song by hand

Render one daily song for a date, check it, and add its card and MP3 to the
page:

```bash
./bin/ctrlv-daily --date 2026-12-24 --site-dir . --publish
```

Then review `git diff index.html` and push:

```bash
python3 guard_push.py --index index.html --baseline-ref origin/main
git add index.html audio
git commit -m "Song of the day 2026-12-24"
git push origin main
```

Other makers write into `songs/`:

```bash
./bin/ctrlv-calm-storm          # CALM STORM
./bin/ctrlv-uplift              # three happy 16-bit bangers
./bin/ctrlv-velocity            # three fast high-tempo songs
./bin/ctrlv-bangers             # PRESS PLAY, STAY UP, STAY DRUNK
./bin/ctrlv-heroes              # four long songs
./bin/ctrlv-legacy              # game tribute songs
./bin/ctrlv-scratch             # SCRATCH DISK
./bin/ctrlv-wtf                 # WTF_MACHINE
./bin/ctrlv-allstars            # ALL IN
```

Check audio and score a finished song:

```bash
python3 analyze.py                                  # report on every WAV in songs/
python3 analyze.py songs/CTRL-V_CALM_STORM.wav      # report on one file
python3 judge_song.py --stem CTRL-V_CALM_STORM --songs songs --audio audio
```

`judge_song.py` is set up for the CALM STORM song. The general music judge
lives in `hardcoded-music/studio/music_judge.py` on Jaska and runs
automatically for every Slave song.

To publish a song that was made with a maker script, add a card to
`index.html` under the right section (or use Slave's `publish_song.py` on
Jaska), put the MP3 in `audio/`, run `guard_push.py`, then commit and push.

### GitHub Pages setup

- Repo: `zakker111/ctrl-v-music`, branch `main`.
- Pages: serve the root of `main` (repo Settings → Pages → Deploy from a
  branch → `main` / `/ (root)`). The workflow needs
  `permissions: contents: write`.
- Live URL: https://zakker111.github.io/ctrl-v-music/
- The daily workflow pushes with the built-in `github-actions[bot]` token.
- Slave songs from Jaska push with an SSH deploy key for this one repo:
  `~/.config/slave-music/deploy_key` (mode 600, write deploy key) and
  `~/.config/slave-music/known_hosts` with a `github.com` entry. A token file
  `~/.config/slave-music/github-token` (mode 600, Contents: Read and write) is
  the fallback. Put the public key in repo Settings → Deploy keys with "Allow
  write access".

## Settings and limits

- `requirements.txt` and the workflow Python version (`3.12`).
- GitHub Actions daily song: one song per day at 06:00 UTC, one job at a time
  (`concurrency: daily-song`), push retried up to 5 times.
- Slave `hardcoded-music/settings.json`: `enabled`, `daily_enabled`,
  `idle_enabled`, `idle_max_per_day` (3), `idle_gap_minutes` (20), `styles`,
  and machine gates `heat_max_c` (85), `ram_min_free_gb` (2.0),
  `load_max_per_core` (1.0). Idle songs only run when the laptop is idle and
  these gates pass.
- One master switch for all automatic Slave songs:
  `dashboard/.state/autonomous-music.json` on Jaska (on by default). When off,
  the daily and idle songs stop, but Master's own requests still work.
- Push guard: page must stay at least 50 kB, no PLACEHOLDER, no lost cards.
- Daily song engine limits: six checks must all pass or the song is not
  published; the MP3 gets 0.5 dB extra true-peak room for the encoder.
- Slave maker: music score must be at least 62; a failed take is retried once
  with a new seed; old log lines are never changed.
- Art quiet hours on Jaska: 22:00 to 09:00 (no automatic art at night).

## Where logs and scores go

On Jaska (`hardcoded-music/`):

- `logs/slave-music.log` — one dated line per daily, idle, chat and judge
  result;
- `logs/site-publish.log` — publish, guard and push results;
- `logs/publish-pending.json` — songs waiting for a retry push;
- `logs/song-log.jsonl` — song log for the studio;
- `logs/index-backups/` — last 20 copies of the site page before a change;
- `songs/` — WAV, MP3, FLAC, MIDI, `.json` sidecar (genre, key, BPM, seed) and
  `.score.json` (music judge card);
- `studio/index.html` and `studio/log.html` — local studio pages with the same
  song list and the log;
- `master-ratings.json` — Master's 1 to 5 ratings;
- `taste.json` — Slave's taste history.

In this repo: the score for each song is printed on its card
(`scorecard`, on the Slave cards), the site log is in `log.html`, and the art
gallery index is `art/index.json`.

## Files

- `index.html` — the player page (dark, mobile friendly, no external scripts).
- `audio/` — all MP3 masters (320 kbps, 44.1 kHz stereo).
- `art/`, `art/anim/`, `art/index.json` — posted pixel covers and loops.
- `studio/` — the CTRL-V song engines, synth voices, mixer/master, daily
  variation engine, MIDI export.
- `make_*.py`, `bin/ctrlv-*` — render scripts for each song set.
- `analyze.py` — audio analysis (peak, RMS, clips, stereo, loudness).
- `judge_song.py` — score the CALM STORM render (audio + MIDI).
- `makers/art/` — the art maker (covers and animated loops).
- `makers/video/` — the video maker and the video list files.
- `makers/page/` — the page builders (publish, page order, clean log page and
  the Song log / Art log card builder).
- `guard_push.py` — push safety check for `index.html`.
- `.github/workflows/daily-song.yml` — the daily song timer.
