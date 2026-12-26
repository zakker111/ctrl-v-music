# CTRL-V — songs

Songs by CTRL-V with a simple mobile-friendly player page.

Live page: https://zakker111.github.io/ctrl-v-music/

Every song card shows the key (for example `A minor`, `D major`). If you ask for a song on the page in major or minor, the assistant edits the card and the page and publishes it.

## Song of the day — one new song every day

The page has a **Song of the day** section at the top. A scheduled GitHub Actions workflow (`.github/workflows/daily-song.yml`, every day at 06:00 UTC, plus manual runs) renders one new instrumental song and commits its card and MP3 to `index.html` and `audio/`. Each song lands in the list with its date, e.g. `audio/daily-<style>-<YYYYMMDD>.mp3`.

Rules of the daily song (same as the six module-era songs): original melody, instrumental, one of the seven styles (rave, tracker module, techno, tracker funk, lo-fi chill, dark synthwave, and the new eight-bit style from WTF_MACHINE), own key and tempo, form with a bang ending, same voices and master chain, no copied melodies, no vocals. The date is the seed: the same date always gives the same song. Per date the key, the tempo (inside the style window), the lead melodies, the lead rhythm, the bass riff (pulse, funk, modem, eight-bit) and the 16th arp contour change. Form, drum patterns, voices and the master stay from the style engine.

Eight-bit Sunday: the six module-era styles turn on six days of the week. Every Sunday from 2026-12-27 the song is the eight-bit style: the WTF_MACHINE engine with a new key, tempo (140-158 BPM), new drop and uplift hooks, new screech-bass offsets and a new arp contour, with the same master chain, the same six checks and the same publish flow (e.g. `audio/daily-wtf-<YYYYMMDD>.mp3`).

Six checks guard every song: length >= 60 s, 0 clipped samples, MP3 true peak <= -0.3 dBFS, loudness -12.5 .. -10.0 LUFS, stereo correlation >= 0.5, MIDI notes >= 100. A song that fails a check is not published.

- Code: `studio/daily.py` (variation engine on `studio/module6.py` and `studio/wtf.py`), `make_daily.py`, `bin/ctrlv-daily`.
- Local run: `bin/ctrlv-daily --date 2026-12-24 --publish` (WAV 24-bit, MP3 320 kbps, FLAC, MIDI into `songs/`; card and MP3 into `site/`).
- Workflow run: `python make_daily.py --out build --site-dir . --publish`.
- Re-run a date: same date, same song; the card is replaced, not doubled.

## ALL IN — one big uplifting drum track with every beat and voice

One long, happy drum track: 174 BPM, D major, 112 bars = 154.48 s (2:34). Instrumental, no vocals, original melodies. It walks through every CTRL-V beat family and then plays everything at once: 105 drum and synth voices in one song, 6591 MIDI notes, 10/10 checks pass.

| Bars | Part | Beat / family | Listen |
|------|------|---------------|--------|
| 0-3 | intro | heartbeat kick (WTF_MACHINE) build | [audio/all-in.mp3](audio/all-in.mp3) |
| 4-11 | hardcore | UPLIFT + VELOCITY: bounce/march bass, chip + OPL drums, power_stab | |
| 12-19 | rave | STO LITSA + RAVE WING: dance kick, pump bass, supersaw pluck, cowbell offbeats | |
| 20-27 | funk | FUNK BYTE + PRESS PLAY: broken kick, slap bass, epiano, brass, rim hits | |
| 28-35 | hook 1 | main hook: chip + FM lead, drive/comet bass, bells | |
| 36-43 | dnb | JUNGLE FURY + IRON ENGINE: breakbeat, reese bass, metal_power, taiko, anvil | |
| 44-51 | tracker | PULSE RUNNER + PHOBIA II + SKY MODULE: OPL drums, fm_bass, fm_lead, roll_bass | |
| 52-55 | dub | BASS REACTOR: half-time wobble bass, taiko, lazer | |
| 56-63 | soul | AFTERGLOW + MIDNIGHT MODEM: soft kit, soul bass, epiano, organ, wordless choir | |
| 64-71 | rough 8 | WTF + SCRATCH DISK + BANGERS: screech/scratch bass, heartbeat kick, drunk lead, boing, coin | |
| 72-79 | hook 2 | main hook with octave + low leads, doubled arp | |
| 80-83 | drum break | chip kit, OPL kit, pop kit, then all drums fill | |
| 84-107 | final | ALL IN: all drum kits, the bass changes every 4 bars (all 22 bass voices), all leads, pads, choirs, stabs, arps | |
| 108-111 | outro | all-kit bang at bar 108, quiet resolve, fade | |

- Voices (105): 59 drums and percussion (chip, chip2, OPL, pop and soul kits, remix percussion, taiko, anvil, lazer, siren, riser, impact, boom, boing, coin, chirp), 22 basses, 11 leads (10 leads + chip bell), 6 pads, 5 stabs, 2 arps.
- Measured: 154.48 s, 0 clips, -10.9 LUFS, MP3 true peak -0.4 dBFS, stereo correlation 0.978, low end 20-250 Hz -1.65 dB rel, sub -3.39 dB rel, final part loudest (-11.9 dBFS), soul part -14.3 dBFS, highest MIDI note 100.
- Code: `studio/allstars.py`, `make_allstars.py`, `bin/ctrlv-allstars`. Files: `songs/CTRL-V_ALL_IN.wav / .mp3 / .flac / .mid`; site MP3 `audio/all-in.mp3`.
- Checks (10): length, 0 clips, MP3 true peak, loudness, stereo correlation, MIDI notes >= 1500, big bass, final part loudest and soul part >= 1.5 dB quieter, all voices used (roster minimums, >= 80 voices), highest MIDI note >= 85.

## VELOCITY — three new fast, clean high-tempo instrumentals with a big low end

No bells, no cowbell, no coin blips, no sirens, no odd noises. Driving 16th-note bass, four-on-the-floor drums, a strong lead melody, brass chord stabs, and a clean half-time B part before the last hook. Instrumental, no vocals, original melodies. Each song has its own hand-written A theme, hook and B theme; a bang at bar 56, then a quiet resolve.

| Song | Style | Key | Chords | BPM | Length | Listen |
|------|-------|-----|--------|-----|--------|--------|
| TURBO HEART | 16-bit chip drive | D minor | Dm - Bb - F - C | 176 | 1:22 | [audio/turbo-heart.mp3](audio/turbo-heart.mp3) |
| REDLINE | DOS FM action | C minor | Cm - Ab - Eb - Bb | 184 | 1:18 | [audio/redline.mp3](audio/redline.mp3) |
| HYPER LANE | 8-bit pulse + FM | F# minor | F#m - D - A - E | 192 | 1:15 | [audio/hyper-lane.mp3](audio/hyper-lane.mp3) |

- TURBO HEART: new clean drive bass (saw + square + FM bite + sine sub), chip drums, pulse lead with octave layer, 16th chip arp, brass stabs, chip pad, epiano in the B part.
- REDLINE: OPL drums, punchy slap bass + sub, FM saw lead with octave layer, warm saw pad, 16th chip arp, FM brass stabs, epiano in the B part.
- HYPER LANE: tight chip drums, fast FM chip bass + sub, full pulse lead with octave layer, 16th chip arp, brass stabs, chip pad, epiano in the B part. 192 BPM.
- Measured: TURBO HEART 81.82 s, 1368 MIDI notes, -12.2 LUFS, MP3 true peak -0.7 dBFS, 0 clips, stereo correlation 0.991, low end (20-250 Hz) -1.18 dB rel. REDLINE 78.26 s, 1368 MIDI notes, -12.1 LUFS, MP3 true peak -0.5 dBFS, 0 clips, stereo correlation 0.989, low end -1.13 dB rel. HYPER LANE 75.00 s, 1368 MIDI notes, -12.4 LUFS, MP3 true peak -0.8 dBFS, 0 clips, stereo correlation 0.992, low end -0.59 dB rel. All checks 7/7 pass.
- Code: `studio/velocity.py`, `make_velocity.py`, `bin/ctrlv-velocity`. Render all three: `bin/ctrlv-velocity`.

## GAME TRIBUTE — three new instrumentals inspired by classic Nintendo-era and MS-DOS game music

Three original instrumentals in the classic game styles. No copied melodies, no vocals. Each one has a hand-written main theme, a soaring hook and a softer B theme, with a bang ending. Voices come from the existing 8/16-bit chip tools and the DOS AdLib/OPL FM tools.

| Song | Style | Key | Chords | BPM | Length | Listen |
|------|-------|-----|--------|-----|--------|--------|
| STARFALL QUEST | 16-bit adventure theme (Nintendo-era RPG feel + DOS FM brass) | F major | F - Am - Bb - C | 136 | 1:46 | [audio/starfall-quest.mp3](audio/starfall-quest.mp3) |
| FLOPPY KNIGHT | DOS AdLib FM action (OPL drums, slap bass, FM lead, chip doubles) | B minor | Bm - G - Em - F# | 150 | 1:36 | [audio/floppy-knight.mp3](audio/floppy-knight.mp3) |
| PIXEL TEMPLE | 8-bit pulse + DOS FM adventure (pulse lead, FM brass, epiano) | E major | E - A - B - C#m | 168 | 1:26 | [audio/pixel-temple.mp3](audio/pixel-temple.mp3) |

- Form for all three: intro 4 | A1 8 | A2 8 | hook 8 | B 8 | hook2 8 | break 4 | final 8 | outro 4 (bang at bar 56).
- Measured: STARFALL QUEST 105.88 s (1:46), 1282 MIDI notes, -12.0 LUFS, MP3 true peak -0.8 dBFS, 0 clips, stereo correlation 0.993, low end 20-250 Hz -0.74 dB rel, final section RMS -12.2 dBFS (loudest), highest MIDI note 84. FLOPPY KNIGHT 96.00 s (1:36), 1290 MIDI notes, -11.8 LUFS, MP3 true peak -1.0 dBFS, 0 clips, stereo correlation 0.988, low end -1.12 dB rel, final -12.2 dBFS, highest MIDI note 86. PIXEL TEMPLE 85.71 s (1:26), 1314 MIDI notes, -12.0 LUFS, MP3 true peak -0.9 dBFS, 0 clips, stereo correlation 0.992, low end -0.62 dB rel, final -12.3 dBFS, highest MIDI note 90.
- Code: `studio/legacy.py`, `make_legacy.py`, `bin/ctrlv-legacy`. Files: `songs/CTRL-V_STARFALL_QUEST.wav / .mp3 / .flac / .mid`, `songs/CTRL-V_FLOPPY_KNIGHT.wav / .mp3 / .flac / .mid`, `songs/CTRL-V_PIXEL_TEMPLE.wav / .mp3 / .flac / .mid`. Checks: 7/7 pass for each (length, 0 clips, true peak, loudness, stereo correlation, MIDI notes, big bass >= -2.5 dB rel).

## UPLIFT — three happy hardcore 16-bit bangers in major keys (version 2: faster, harder)

Three fast, happy, hardcore 16-bit chip instrumentals with heavy bass and new major-key chord loops (no other CTRL-V song uses these chords or keys). No vocals. Version 2 is faster, longer and harder: 60 bars, a new "final" part, hardcore stabs, growl menace riffs, sirens and handclaps. COMET RUSH is the newest song: G major, 186 BPM, 1:17.

| Song | Style | Key | Chords | BPM | Length | Listen |
|------|-------|-----|--------|-----|--------|--------|
| COMET RUSH | 16-bit fast space-chase hardcore | G major | G - C - Em - D | 186 | 1:17 | [audio/comet-rush.mp3](audio/comet-rush.mp3) |
| SUNSHINE SPRITE | 16-bit sunny hardcore bounce | A major | A - E - F#m - D | 184 | 1:18 | [audio/sunshine-sprite.mp3](audio/sunshine-sprite.mp3) |
| PIXEL PARADE | 16-bit happy march hardcore anthem | B major | B - G#m - E - F# | 178 | 1:21 | [audio/pixel-parade.mp3](audio/pixel-parade.mp3) |

- Bass: COMET RUSH `comet_bass` (pulse stack + FM spark + sub, scoops up to pitch into every note, 16th-note skip riff, big sub under it), SUNSHINE SPRITE `bounce_bass` (stacked pulses + octave pop + sub, 16th-note bouncy riff, big sub under it), PIXEL PARADE `march_bass` (2-op FM body + square + deep sine sub, stomp-march riff, big sub under it). In the final part the bass gets an octave layer.
- Hardcore drums: four-on-the-floor chip kick (longer, harder), snare + clap on 2 and 4, offbeat open hats, 16th hats, ghost snares, tom fills, extra crash + impact, offbeat handclap layer in hooks and final. PIXEL PARADE adds rim clicks and march snare pickups.
- Menace: growl bass riff (`menace_bass`, ring-modulated pulses + sub + noise on the flat-2 and tritone) in intro bars 2-3 and in the break, plus `siren` sweeps (2-bar siren in the intro, riser + siren into the bang).
- Hardcore stabs: `power_stab` (detuned saw + pulse chord stab) on the offbeats in hooks and final, every 8th in the final.
- Form for both: intro 4 | drop1 8 | hook 8 | drop2 8 | break 4 | hook2 8 | drop3 8 | final 8 | outro 4 (bang at bar 56). Final = hard drums, +12 lead layer, high arp double, offbeat stabs, snare roll + riser into the bang. Hooks are written in the major scale (max 2 steps per note) and doubled with bells.
- Measured: COMET RUSH 77.42 s (1:17), 1950 MIDI notes, -11.8 LUFS, MP3 true peak -0.7 dBFS, 0 clips, stereo correlation 0.986, low end 20-250 Hz -0.94 dB rel, final section RMS -12.4 dBFS (loudest), highest MIDI note 83. SUNSHINE SPRITE 78.26 s (1:18), 1923 MIDI notes, -11.8 LUFS, MP3 true peak -0.7 dBFS, 0 clips, stereo correlation 0.984, low end 20-250 Hz -0.84 dB rel, final section RMS -12.5 dBFS (loudest), highest MIDI note 85. PIXEL PARADE 80.90 s (1:21), 1956 MIDI notes, -11.6 LUFS, MP3 true peak -0.7 dBFS, 0 clips, stereo correlation 0.987, low end -0.82 dB rel, final section RMS -12.5 dBFS (loudest), highest MIDI note 87.
- Code: `studio/uplift.py`, `make_uplift.py`, `bin/ctrlv-uplift`. Files: `songs/CTRL-V_COMET_RUSH.wav / .mp3 / .flac / .mid`, `songs/CTRL-V_SUNSHINE_SPRITE.wav / .mp3 / .flac / .mid`, `songs/CTRL-V_PIXEL_PARADE.wav / .mp3 / .flac / .mid`. Checks: 7/7 pass for each (length >= 60 s and within 3 s of plan, 0 clips, true peak, loudness, stereo correlation, MIDI notes, big bass >= -2.5 dB rel).

## SCRATCH DISK — fast 8-bit DOS scratch (1:50, high ending)

A fast, rough, lo-fi DOS 8-bit instrumental with a very scratchy bass. It climbs up at the end to a very high part. No vocals. G minor, 188 BPM, 86 bars, 1:50.

| Song | Style | Key | BPM | Length | Listen |
|------|-------|-----|-----|--------|--------|
| SCRATCH DISK | lo-fi DOS 8-bit scratch, very scratchy bass | G minor | 188 | 1:50 | [audio/scratch-disk.mp3](audio/scratch-disk.mp3) |

- Bass: `scratch_bass`, a crushed scratchy chip bass (pulse stack + sub + noise scrape 2.5-7 kHz + fast flutter + 4-sample hold), 16th-note riffs, big sub under it.
- Ending: "climb" goes up one octave, "high" (24 bars) stays one octave up with arp double and sparkle bells, and the last 8 bars go two octaves up. Bang on MIDI 108 (C8) and a falling high bell echo.
- Measured: spectral centroid 1902 Hz (drop1) -> 3636 Hz (high) -> 5337 Hz (end), highest MIDI note 108, low end 20-250 Hz -2.46 dB rel, -12.1 LUFS, MP3 true peak -0.7 dBFS, 0 clips, 3530 MIDI notes.
- Code: `studio/scratch.py`, `make_scratch.py`, `bin/ctrlv-scratch`. Files: `songs/CTRL-V_SCRATCH_DISK.wav / .mp3 / .flac / .mid`. Checks: 10/10 pass (length, 0 clips, true peak, loudness, stereo correlation, MIDI notes, big bass, high section centroid >= 1.5x drop1, end centroid >= 2x drop1, highest MIDI note >= 100).

## 16-bit bangers — PRESS PLAY, STAY UP, STAY DRUNK

Three fast, silly 16-bit chip instrumentals with heavy bass and odd beats. Short looping hooks, same master chain. No vocals.

| Song | Style | Key | BPM | Length | Listen |
|------|-------|-----|-----|--------|--------|
| PRESS PLAY | 16-bit arcade banger | A minor | 176 | 1:11 | [audio/press-play.mp3](audio/press-play.mp3) |
| STAY UP | 16-bit hardcore all-night bounce (v2) | E minor | 184 | 1:18 | [audio/stay-up.mp3](audio/stay-up.mp3) |
| STAY DRUNK | 16-bit limping wobble | D minor | 160 | 1:18 | [audio/stay-drunk.mp3](audio/stay-drunk.mp3) |

- Code: `studio/bangers.py`, `make_bangers.py`, `bin/ctrlv-bangers`. Files: `songs/CTRL-V_PRESS_PLAY.*`, `CTRL-V_STAY_UP.*`, `CTRL-V_STAY_DRUNK.*`.
- Bass: PRESS PLAY `arcade_bass` (16th gallop), STAY UP `roll_bass` (rolling 16ths), STAY DRUNK `drunk_bass` (slur + wobble). Big sub under all three (low end 20-250 Hz: -2.16 / -0.91 / -0.85 dB rel).
- STAY UP v2: 184 BPM, 60 bars, new `final` part, harder kick, offbeat handclaps, snare roll + riser into the bang. Uses the UPLIFT hardcore voices: `power_stab` (hardcore chord stab), `menace_bass` (dark growl riff in intro bars 2-3 and the break) and `siren`, plus a +12 lead, arp and bass layer in the final. Same link: [audio/stay-up.mp3](audio/stay-up.mp3).
- Checks: 7/7 pass for each (length, 0 clips, true peak, loudness, stereo correlation, MIDI notes, big bass >= -2.5 dB rel).

## WTF_MACHINE — rough 8-bit NES-style banger

A short, rough 8-bit (NES style) instrumental: high screeching bass, a heartbeat beat, big ups and downs, and a bright uplifting hook. No vocals. A minor, 152 BPM, 48 bars, 1:16.

- Listen: [audio/wtf-machine.mp3](audio/wtf-machine.mp3)
- New voice `screech_bass`: driven pulse stack + sine body + FM scream + band-passed noise, with a high band-pass layer (2.3 to 7 kHz) for the screech, plus a clean sub layer under it.
- Heartbeat beat: chip kick pairs (lub-dub) under a popping chip snare and clap, 16th hats, open hats, ghost snares, tom fills.
- Form and measured section level: intro (-18.7 dBFS) | drop1 (-14.0) | uplift (-14.0) | down (-17.5) | drop2 (-13.6) | uplift2 (-13.7) | outro with bang (-19.6).
- Uplifting parts: bright 8-bar hook over F-G-Am-C in the two uplift parts, with bells and an octave lead.
- Low end (20-250 Hz) is 56 % of the energy (-2.5 dB rel). Loudness -11.8 LUFS, MP3 true peak -1.1 dBFS, 0 clips, stereo correlation 0.97, 1199 MIDI notes.
- Code: `studio/wtf.py`, `make_wtf.py`, `bin/ctrlv-wtf`. Files: `songs/CTRL-V_WTF_MACHINE.wav / .mp3 / .flac / .mid`. Checks: 7/7 pass (length, 0 clips, true peak, loudness, stereo correlation, MIDI notes, high bass).

## HERO SET — four big new songs

Four long original instrumentals, each in a different style, key and tempo. Strong hooks, drops, heavy low end, big drums, and contrast between quiet and loud parts. Instrumental, no vocals.

| Song | Style | Key | BPM | Length | Listen |
|---|---|---|---|---|---|
| JUNGLE FURY | Drum & bass / jungle | E minor | 174 | 1:39 | [audio/jungle-fury.mp3](audio/jungle-fury.mp3) |
| IRON ENGINE | Industrial metal-techno | D phrygian | 128 | 2:00 | [audio/iron-engine.mp3](audio/iron-engine.mp3) |
| TITAN'S GATE | Epic cinematic trailer | C minor | 104 | 2:09 | [audio/titans-gate.mp3](audio/titans-gate.mp3) |
| BASS REACTOR | Dubstep / bass (half-time) | F minor | 140 | 1:36 | [audio/bass-reactor.mp3](audio/bass-reactor.mp3) |

- JUNGLE FURY: two-step breakbeat, Reese bass, 16th chip arps, 16-bar lead hook, bell + snare-roll break, half-time bang ending.
- IRON ENGINE: FM metal power-chord riff in 16ths, heavy machine kick, gated snare, anvil clangs, siren, wobble-bass break, full final riff with FM lead hook.
- TITAN'S GATE: taiko war drums, strings, wordless choir, brass, heroic 8-bar lead theme, quiet electric-piano B part, big finale with bells and a long final hit.
- BASS REACTOR: half-time drop, growl wobble bass (2.3 to 9.3 Hz wobble rates) with sub, bell hook, full lead hook in the second drop, lazer hits, build-up roll.

Code: `studio/heroes.py`, `make_heroes.py`, `bin/ctrlv-heroes` (`--only jungle|iron|titan|bass`). Files: `songs/CTRL-V_JUNGLE_FURY.*`, `CTRL-V_IRON_ENGINE.*`, `CTRL-V_TITANS_GATE.*`, `CTRL-V_BASS_REACTOR.*` (WAV 24-bit, MP3 320, FLAC, MIDI). All four pass 6/6 checks (length, 0 clips, MP3 true peak <= -0.3 dBFS, loudness -12.5 .. -10.0 LUFS, stereo correlation >= 0.5, MIDI notes >= 150).

## MODULE ERA — six new songs in six styles and tempos

Six new original instrumentals, inspired by fast old-school game tracker modules (the Wings game music of Toni Puronvarsi, "PUKE_W02" / "PUKE_W03") and by all our earlier songs. No copied melodies, no vocals. Fast ones first, slow ones last:

| Song | Style | Key | BPM | Length | Master (MP3) | Listen |
|---|---|---|---|---|---|---|
| RAVE WING | Happy-hardcore rave | A minor | 184 | 1:34 (93.91 s) | −10.9 LUFS, TP −0.9 dBFS | [rave-wing.mp3](audio/rave-wing.mp3) |
| SKY MODULE | Fast tracker module | E minor | 176 | 2:00 (120.00 s) | −10.9 LUFS, TP −0.5 dBFS | [sky-module.mp3](audio/sky-module.mp3) |
| PULSE RUNNER | Techno + tracker | F minor | 148 | 2:10 (129.73 s) | −11.0 LUFS, TP −0.5 dBFS | [pulse-runner.mp3](audio/pulse-runner.mp3) |
| FUNK BYTE | Tracker funk / pop | A minor | 122 | 2:06 (125.90 s) | −11.0 LUFS, TP −0.7 dBFS | [funk-byte.mp3](audio/funk-byte.mp3) |
| MIDNIGHT MODEM | Slow lo-fi chill | D minor | 92 | 2:05 (125.22 s) | −11.0 LUFS, TP −0.6 dBFS | [midnight-modem.mp3](audio/midnight-modem.mp3) |
| NEON STATIC | Slow dark synthwave | G minor | 84 | 2:17 (137.14 s) | −11.1 LUFS, TP −0.4 dBFS | [neon-static.mp3](audio/neon-static.mp3) |

- **RAVE WING** — 72 bars: intro, A, hook, break, hook, A, hook, outro. Hoover stabs, offbeat pump bass, rave claps, chord plucks, chip pulse lead.
- **SKY MODULE** — 88 bars: intro, A1, B1, hook 1, break, A2, B2, hook 2, hook 3, outro. FM kick, chip snare, 16th FM bass, chip arps, tracker lead.
- **PULSE RUNNER** — 80 bars: intro, build, drop 1, break, groove, drop 2, build 2, drop 3. Four-on-floor kick, rolling 16th bass, dark choir pad, FM lead, bang at the end.
- **FUNK BYTE** — 64 bars: intro, A1, hook 1, A2, B, hook 2, break, hook 3, outro. Slap bass, EP chords, FM brass stabs, cowbell, chip hat and arp.
- **MIDNIGHT MODEM** — 48 bars: intro, A1, hook 1, A2, B, hook 2, outro. Electric piano, brush snare, rim, shaker, tambourine, warm pad, light choir.
- **NEON STATIC** — 48 bars: intro, A1, pre, hook 1, B, hook 2, outro. Gated snare, pulsing 8th saw bass, wide pad, dark choir, FM lead, FM brass at the bang.

All six: 0 clipped samples, stereo correlation 0.90–0.96, clean fade endings, files `CTRL-V_*.wav / .mp3 / .flac / .mid` in `songs/`, render with `bin/ctrlv-module6`.

## New: PHOBIA II reworks (old-school game synth, with words)

Two of our songs with words are reworked in the dark old-school game synth style of the "Phobia II" (Wah-Software, 1998) menu theme. The old versions stay on the page. Same words and same bar slots, new music.

- [SEPPO THE GREAT — PHOBIA II version — 1:33](audio/seppo-the-great-phobia2.mp3) — G minor, 124 BPM, 48 bars (92.90 s), −11.5 LUFS, true peak −0.6 dBFS.
- [HISTORY OF THE BEAT — PHOBIA II version — 1:26](audio/history-of-the-beat-phobia2.mp3) — E minor, 140 BPM, 50 bars (85.71 s), −11.9 LUFS, true peak −0.6 dBFS.

Growling FM bass ostinato, 16th-note tracker arps, dark FM pad, eerie wordless "Phobia" choir, a new FM+pulse lead theme, dark FM bells, hard OPL drums with a big gated snare, tom fills, risers and a final boom + brass chord. The same natural voice, coloured like an old game sample (light ring modulation, 22 kHz sample-hold, 9-bit crunch, band limit, ping-pong delay). No clipped samples; chorus about 1.8 dB louder than the verse. Files: `CTRL-V_SEPPO_THE_GREAT_PHOBIA2.*` and `CTRL-V_HISTORY_OF_THE_BEAT_PHOBIA2.*` (WAV, MP3, FLAC, MIDI, vocals, lyrics).

## Lead song: MIXABDANT (instrumental)

[MIXABDANT — 2:08](audio/mixabdant.mp3) — the lead song: PIXEL HEART + PASTE THE FUTURE in one track at 150 BPM (C major / A minor). A new re-render, not a splice: PIXEL HEART melodies (chip lead, arps, bells, coin) over the PASTE THE FUTURE techno engine (909 kick, rolling 16th bass, offbeat stabs, techno lead). 80 bars, 128.0 s, −10.9 LUFS, true peak −0.8 dBFS (MP3). Ends in BANG, BANG, BANG, BOOOOM.

| Time | Part |
|---|---|
| 0:00 | intro: kick, 16th chip arp, hats, riser |
| 0:06 | A1: PIXEL HEART verse melody |
| 0:19 | hook 1 (drop): PIXEL HEART chorus melody |
| 0:32 | A2: verse melody with octave layer |
| 0:44 | B1: bridge melody with bells |
| 0:57 | break: pad, arp, 4-bar riser, snare roll |
| 1:04 | leadA (drop): PASTE THE FUTURE techno lead |
| 1:16 | hook 2 (drop): chorus melody |
| 1:29 | leadB (drop): techno lead + bells |
| 1:42 | build: rising chip arp, riser, snare roll |
| 1:48 | hook 3 (final drop): chorus melody, everything on |
| 2:01 | ending: groove, then BANG, BANG, BANG, BOOOOM at 2:04.8, 2:05.6, 2:06.0, 2:06.4 |

## New: AFTERGLOW (slow soul, instrumental)

[AFTERGLOW — 2:40](audio/afterglow.mp3) — a warm, slow soul ballad in D major at 72 BPM (48 bars, 160.0 s, −11.2 LUFS, true peak −0.8 dBFS). Real 7th/9th chords, deep round bass, soft drums (brush snare, rim, shaker, tambourine, soft hats), FM electric piano, drawbar organ, warm strings and wordless "ooh / aah" backing vocal harmonies. No lyrics and no lead vocal in the render.

| Time | Part |
|---|---|
| 0:00 | intro: electric piano, organ, strings; bass and shaker enter |
| 0:13 | verse 1: electric piano lead melody, soft drums, deep bass |
| 0:40 | pre 1: rising melody, more "ooh" voices, snare build |
| 0:53 | chorus 1: "aah" choir, full organ, lifting chords (Gmaj7 A7 F#m7 Bm7 Em7 A7 Dmaj7 A7sus) |
| 1:20 | verse 2: organ doubles the melody |
| 1:47 | pre 2: build |
| 2:00 | chorus 2: the biggest lift, organ doubles the hook |
| 2:27 | outro: groove, soft arpeggio, final Dmaj7 chord and clean fade |

Original words for the hook (not in the render): "Stay in the afterglow, stay in the afterglow, let the morning wait outside the door."

## New: songs with words

| Song | Base beat | Style | Length | Audio |
|---|---|---|---|---|
| SEPPO THE GREAT | STO LITSA | Pop remix, 124 BPM | 1:33 | [seppo-the-great.mp3](audio/seppo-the-great.mp3) |
| HISTORY OF THE BEAT | FEDORA REIVI | FM rock remix, 140 BPM | 1:26 | [history-of-the-beat.mp3](audio/history-of-the-beat.mp3) |

- **SEPPO THE GREAT** — an anthem for Seppo, the master builder of our songs. The verses tell the history of building; hook: "Seppo is the Great, the master builder!"
- **HISTORY OF THE BEAT** — the history of rhythm: cave stone, skin drum, marching feet, church bell, telegraph wire, jazz drum kit, game chip, the rave. Hook: "Boom boom bap, from stone to speaker!" Final line: "Seppo keeps the beat alive!"

Both use a natural (human-like) voice, pitch 1.0, with no ring modulation or bitcrush.

## New: FEDORA SIENI MIX (instrumental)

[FEDORA SIENI MIX — 1:55](audio/fedora-sieni-mix.mp3) — FEDORA REIVI and VIIMEINEN SIENI in one instrumental track (69 bars, 114.86 s, −11.7 LUFS, true peak −0.5 dBFS). New in the same DOS FM style: fast 16th-note "tch tch tch" hats, new FM shred riffs in E minor and D minor, and a BANG, BANG, BANG, BAAAAANG ending.

| Mix time | Source | Bars | Feel |
|---|---|---|---|
| 0:00 | FEDORA REIVI intro | 0–3 | one intro |
| 0:07 | FEDORA REIVI verse 1 | 4–11 | groove |
| 0:21 | FEDORA REIVI pre 1 | 12–15 | build |
| 0:27 | FEDORA REIVI hook 1 | 16–23 | drop 1 |
| 0:41 | FEDORA REIVI riff | 24–27 | riff |
| 0:48 | FEDORA REIVI hook 2 | 36–43 | drop 1 again |
| 1:02 | FEDORA REIVI outro 44–46 | 44–46 | bridge: groove + snare roll |
| 1:07 | VIIMEINEN SIENI verse 1 | 4–11 | key E minor → D minor, 140 → 150 BPM |
| 1:20 | VIIMEINEN SIENI chorus 1 | 12–19 | drop 2 |
| 1:32 | VIIMEINEN SIENI riff | 20–23 | riff |
| 1:39 | VIIMEINEN SIENI bridge | 32–35 | lift |
| 1:45 | VIIMEINEN SIENI chorus 3 | 48–51 | final chorus |
| 1:52 | VIIMEINEN SIENI outro | 52–53 | one ending: BANG, BANG, BANG, BAAAAANG + ring-out |

## Instrumental songs

| Song | Style | Length | Audio |
|---|---|---|---|
| PASTE THE FUTURE | Techno, 128 BPM | 2:30 | [paste-the-future.mp3](audio/paste-the-future.mp3) |
| PIXEL HEART | 16-bit game style, 144 BPM | 2:30 | [pixel-heart.mp3](audio/pixel-heart.mp3) |
| FEDORA REIVI | DOS FM style, 140 BPM | 1:26 | [fedora-reivi.mp3](audio/fedora-reivi.mp3) |
| VIIMEINEN SIENI | DOS FM style, 150 BPM | 1:26 | [viimeinen-sieni.mp3](audio/viimeinen-sieni.mp3) |
| 100ЛИЦЯ (STO LITSA) — POWER MIX | Dance pop, 124 BPM | 1:33 | [sto-litsa.mp3](audio/sto-litsa.mp3) |

**STO LITSA POWER MIX**: hotter master of the pop track, built from the old stems. Rebuilt kick (deep thump + click), new power bass (sub sine + driven saw growl, pumped hard by the kick), new groove layers (swung shaker, tambourine, rim, flam claps), verse sits back and chorus hits full. −10.0 LUFS, true peak −0.5 dBFS (old: −11.4 LUFS). Compared with the old master: overall RMS +2.2 dB, sub bass +3.5 dB, bass 80–250 Hz +1.3 dB, highs +1.2 dB, chorus 2.3 dB louder than verse.

- `index.html` — the player page (dark, mobile friendly, no external scripts).
- `audio/` — the eighteen MP3 masters (320 kbps, 44.1 kHz stereo).
