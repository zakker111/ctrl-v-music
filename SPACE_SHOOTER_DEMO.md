# SPACE SHOOTER DEMO SONGS_FOR_GAME_1..4 — four seamless game loops (Slave set, 31 Dec 2026)

One set of four looping tracks for Master's fast space-shooter roguelike. All four use
the same four-chord loop (i – VI – III – VII: minor, major, major, major) in their own key
and the same "signal" motif shape, so they sound like one game soundtrack at four speeds.
Instrumental, no vocals. Every track is a seamless loop: the reverb and release tail of
the last bars is folded onto the start (tail-wrap), exactly a whole number of bars, no
fade-in, no fade-out.

| # | Title | Role in the game | Key | BPM | Bars | Length |
|---|-------|------------------|-----|-----|------|--------|
| 1 | SPACE SHOOTER DEMO SONGS_FOR_GAME_1 | Main fast loop (normal waves) | D minor | 184 | 32 | 41.74 s |
| 2 | SPACE SHOOTER DEMO SONGS_FOR_GAME_2 | Faster chase loop (pace rises) | F# minor | 200 | 32 | 38.40 s |
| 3 | SPACE SHOOTER DEMO SONGS_FOR_GAME_3 | Boss / intense loop | C minor | 196 | 32 | 39.18 s |
| 4 | SPACE SHOOTER DEMO SONGS_FOR_GAME_4 | Calm ambient loop (breath / menu / after wave) | D minor | 90 | 16 | 42.67 s |

Main fast loop → faster chase loop → boss loop → calm ambient loop. Each fast loop has
an 8-bar energy plan (A light, B full, C light+, D biggest) so the loop breathes while
it repeats. The ambient loop stays a steady bed with a small lift in the second half.

## Links

- Card: https://zakker111.github.io/ctrl-v-music/#song-slave-space-shooter-demo-songs-for-game-1-20261231-141501 (and -2-, -3-, -4- with the same tail)
- MP3: https://zakker111.github.io/ctrl-v-music/audio/slave-space-shooter-demo-songs-for-game-1-20261231-141501.mp3
- Cover: https://zakker111.github.io/ctrl-v-music/art/space-shooter-demo-1.png

## Exact prompt used (word for word)

```
Make 4 new Slave songs for Master's space shooter roguelike game: four fast, driving arcade-game bangers that loop seamlessly and work as one set for one game.

Use the CTRL-V studio code (not a cloud music service). Free model only. Do not touch the sauna list, other songs or the dashboard.

Names (exact, unique naming rule: no title on CTRL-C is reused, keep these exact):
1. SPACE SHOOTER DEMO SONGS_FOR_GAME_1
2. SPACE SHOOTER DEMO SONGS_FOR_GAME_2
3. SPACE SHOOTER DEMO SONGS_FOR_GAME_3
4. SPACE SHOOTER DEMO SONGS_FOR_GAME_4

Set: space shooter arcade game music for a fast paced roguelike. One game, one soundtrack set, so the set must be coherent: the same four-chord loop (i - VI - III - VII: minor, major, major, major) and the same "signal" motif shape in every song, in its own key and at its own speed. Each song has a role:
- ..._1: MAIN FAST LOOP. Classic arcade chip energy: four-on-the-floor tight kick, off-beat rolling bass, bright pulse lead, orbit/stars theme. D minor, 184 BPM, 32 bars (41.74 s).
- ..._2: FASTER CHASE LOOP. The engine switches here when the pace gets faster: higher speed and brighter drive, low octave bass gallop, staccato lead. F# minor, 200 BPM, 32 bars (38.40 s).
- ..._3: BOSS / INTENSE LOOP. The biggest and heaviest: more drive in the bass, power stabs on the off-beats, tom fills, darker colour. C minor, 196 BPM, 32 bars (39.18 s).
- ..._4: CALM AMBIENT LOOP. The breath loop the engine drops to when the action calms: soft pads, gentle bell-and-sine lead, soft low pulse, no snare, no stabs, ambient arps. D minor, 90 BPM, 16 bars (42.67 s).

Game feel: fast BPM, driving fat bass on the off-beats, tight drums, bright chiptune or arcade leads, big energy, clean mix, no vocals, instrumental. Master's taste: fast, off beat, fat bass, tight loops, big energy, clean mix, loud enough and punchy. Make each one a banger that Master would rate 4 or 5 ("make master liking at least 60%").

Looping: every song must loop seamlessly so the game engine can repeat it with no click and no odd gap. Render the loop with the tail wrapped onto the head (the reverb and release tail of the last bars folded onto the start), exactly a whole number of bars, no fade-in and no fade-out, and check the seam: no click (seam sample jump <= 6x the median sample step and <= the loop's p99.9 step), continuous slope, no gap (seam RMS within 3 dB of the audio around the seam), tail and head loudness fit, low band and high band fit across the seam, last second is alive. Also measure the decoded MP3 loop. State the loop numbers for each song.

Mixing: master each loop as a real CTRL-V song: 0 clipped samples, MP3 true peak <= -0.3 dBFS, loudness -12.5 .. -10.0 LUFS, stereo correlation >= 0.5, big bass 20-250 Hz >= -2.5 dB rel, highs present >= -20 dB rel, crest 8..15 dB, no DC. Keep each loop 24..60 s, whole bars.

Judge: run the real loop judge (judge_loop.py: melody, harmony, rhythm measured from the audio, arrangement/loop, mix, musicality, originality against the CTRL-V/Slave library) and report the real numbers for each song: overall, melody, harmony, rhythm, arrangement, loop, mix, musicality, originality, clipped samples, true peak, loudness. Say plainly which songs scored well and which fell short.

Publish on CTRL-C like a normal new Slave song: card in index.html, MP3 in audio/, cover art in art/, player working, guard_push.py passes, push to main as Slave. Give Master the direct MP3 links, cover links and card links. The site is read by the sauna site, so the MP3 must keep CORS.

Covers: draw a 512x512 pixel art cover for each song (one style, space shooter scenes, title "SPACE SHOOTER", line "DEMO SONGS_FOR_GAME_n", role tag and BPM/key).

Report: name, role, BPM, key, length, judge scores, loop check (tail and head fit), MP3 link, cover link, what each track is for in the set. Report the exact prompt used word for word.
```

Command form used (Slave laptop is not reachable from the cloud, so the job ran here with the
cloned CTRL-V studio code and this free agent):

```
python make_space_shooter_demo.py --out songs --json checks.json   # render 4 loops + 16 checks each
python judge_loop.py --songs songs --audio audio --json judge.json # real loop judge
python make_art_space_shooter_demo.py N art/space-shooter-demo-N.png  # covers, N = 1..4
```
Site copy: `audio/slave-space-shooter-demo-songs-for-game-<N>-20261231-14150<N>.mp3`,
`art/space-shooter-demo-<N>.png`, one card and one art figure per song in `index.html`.

## Studio checks (16/16 pass for each song: 8 song checks + 8 loop-seam checks)

| Check | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| Length (whole bars, 24..60 s) | 41.739 s | 38.400 s | 39.184 s | 42.667 s |
| Clipped samples | 0 | 0 | 0 | 0 |
| MP3 true peak (<= -0.3 dBFS) | -0.8 | -1.1 | -0.6 | -1.7 |
| Loudness (-12.5..-10.0 LUFS) | -11.1 | -11.3 | -11.0 | -12.1 |
| Stereo correlation (>= 0.5) | 0.985 | 0.990 | 0.981 | 0.950 |
| MIDI notes (>= 150) | 1,405 | 1,429 | 1,382 | 462 |
| Big bass 20–250 Hz (>= -2.5 dB rel) | -2.20 | -1.19 | -2.18 | -2.42 |
| Highs >= 5 kHz (>= -20 dB rel) | -14.31 | -14.48 | -14.79 | -19.16 |

Loop seam (WAV, 24-bit; and the decoded MP3):

| Measure | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| Seam jump / median step | 0.080 / 0.029 | 0.024 / 0.029 | 0.091 / 0.028 | 0.015 / 0.014 |
| Loop p99.9 step | 0.478 | 0.464 | 0.452 | 0.442 |
| Seam RMS / loop RMS (dBFS) | -11.43 / -13.42 | -12.46 / -13.40 | -9.95 / -13.20 | -13.48 / -14.10 |
| Start / end 250 ms RMS (dBFS) | -12.50 / -11.69 | -12.75 / -11.74 | -12.29 / -11.49 | -12.95 / -14.18 |
| Low band start / end (dB) | -28.87 / -29.50 | -28.37 / -28.77 | -28.60 / -29.30 | -28.49 / -33.06 |
| High band start / end (dB) | -36.58 / -35.44 | -38.58 / -37.31 | -39.16 / -37.12 | -43.94 / -46.83 |
| MP3 decoded samples / extra | 1,840,696 / 0 | 1,693,440 / 0 | 1,728,000 / 0 | 1,881,600 / 0 |
| MP3 lead / tail quiet | 0.0 / 0.0 ms | 0.0 / 0.0 ms | 0.0 / 0.0 ms | 0.0 / 0.0 ms |
| MP3 seam jump ok | yes | yes | yes | yes |

## Judge numbers (`judge_loop.py`, measured on the rendered WAV/MP3/MIDI)

| Part | 1 main | 2 chase | 3 boss | 4 ambient |
|---|---|---|---|---|
| Overall | **93.4** | **93.4** | **94.4** | **94.4** |
| Melody | 84.4 | 84.6 | 87.3 | 83.6 |
| Harmony | 85.7 | 85.9 | 88.3 | 91.5 |
| Rhythm | 100.0 | 100.0 | 100.0 | 100.0 |
| Arrangement | 100.0 | 100.0 | 100.0 | 100.0 |
| Loop | 100.0 | 100.0 | 100.0 | 100.0 |
| Mix | 100.0 | 100.0 | 100.0 | 100.0 |
| Musicality | 83.5 | 83.5 | 85.0 | 86.0 |
| Originality | 75.8 | 70.6 | 86.9 | 98.7 |
| Clipped samples | 0 | 0 | 0 | 0 |
| True peak (MP3) | -0.8 dBFS | -1.1 dBFS | -0.6 dBFS | -1.7 dBFS |
| Loudness | -11.1 LUFS | -11.3 LUFS | -11.0 LUFS | -12.1 LUFS |

- Rhythm (from audio): beat hits on grid 100% (median 0.42 / 0.41 / 0.45 / 1.81 ms); off-beat bass
  on grid 100% (median 3.98 / 0.69 / 3.08 / 3.97 ms); hats on grid 100% (16ths / 16ths / 16ths / 8ths);
  tempo estimate 183.75 / 199.73 / 195.94 / 89.6 BPM.
- Melody: in key 100%, 0 clashing notes; chord tones 54.8 / 60.0 / 59.0 / 66.7%; hook phrase repeats 6 / 6 / 7 / 4;
  pitch span 18 / 16 / 17 / 14; 217 / 225 / 178 / 63 lead notes.
- Harmony: chord fit 81.7 / 82.0 / 85.1 / 89.1%; bass or chord in 100% of bars.
- Arrangement: block RMS spread 0.7 / 0.6 / 0.6 / 0.2 dB; lead in 100% of bars; 6.8 / 7.0 / 5.6 / 3.9 lead notes per bar.
- Originality: 1 "Original: clearly different from its nearest neighbour", nearest turbo-heart 85.5% alike;
  2 "Original…", nearest sunshine-sprite 87.1%; 3 "Very original", nearest titans-gate 81.5%;
  4 "Very original", nearest turbo-heart 68.2%. Library median nearest-neighbour 92.3% alike (153 songs).
- Weakest parts: originality for 1 (75.8) and 2 (70.6); melody (83.6–87.3) is the next lowest everywhere.
  Rhythm, arrangement, loop and mix are top tier on all four.

For an exact gapless loop in a game engine use the WAV master (`songs/CTRL-V_…wav`), or trim the MP3
decoder delay with the player; the measured MP3 loop here already decodes to the exact loop length
with no extra samples and no quiet lead/tail.

## Files

- `audio/slave-space-shooter-demo-songs-for-game-<N>-20261231-14150<N>.mp3` — site MP3 (320 kbps).
- `art/space-shooter-demo-<N>.png` — 512x512 pixel cover.
- `songs/CTRL-V_SPACE_SHOOTER_DEMO_SONGS_FOR_GAME_<N>.mid` — MIDI.
- `studio/space_shooter_demo.py` — engine (4 loops); `make_space_shooter_demo.py` — render + checks;
  `judge_loop.py` — loop judge; `make_art_space_shooter_demo.py` — covers; `bin/ctrlv-space-shooter-demo` — CLI.
- `space-shooter-demo-judge.json`, `space-shooter-demo-checks.json` — full judge and check output.
