# CALM STORM — new Slave song (happy hardcore), 31 Dec 2026

Slave song · happy hardcore · 175 BPM · A minor · 2:39 (159.09 s) · instrumental · 4/4 · 116 bars.
Card: https://zakker111.github.io/ctrl-v-music/#song-slave-calm-storm-20261231-014330
Audio: https://zakker111.github.io/ctrl-v-music/audio/slave-calm-storm-20261231-014330.mp3
Cover art: art/calm-storm.png

## The prompt that started it (word for word)

> Make a new happy hardcore banger called CALM STORM. It is a Master-pleasing dance track at 175 BPM in A minor, about 2:40 long. The lead is calm and sweet: a soft bell and sine melody that moves slowly, long notes, gentle bend, no screaming saws. The bass is very tight: a punchy rolling off-beat bass with clean short notes, locked hard to the kick so each hit lands on the beat. The kick is tight and fast and the drums are crisp, with a clean snare roll into each drop and tight closed hats. Happy hardcore energy: fast, bright and uplifting, with big rave stabs and a happy major lift in the second drop. Keep every layer tight to the grid, no sloppy timing, no muddy low end, no clipping. Build it with real structure: calm intro, build, drop with the calm lead over the tight bass, short break with the lead alone, bigger second drop, and a clean outro. Make the melody and chords new and unlike our older songs, and score high on originality.

Nothing was changed in the prompt.

## How it was made (CTRL-V studio code)

- Engine: `studio/calm_storm.py` (new), render: `make_calm_storm.py`, CLI: `bin/ctrlv-calm-storm`.
- Mix and master: `studio/module6.py` (`Mix`, `finish`); rave stabs: `studio/uplift.py` `power_stab`; drums and arp: `studio/chip.py`; pads: `studio/pop.py`; DSP: `studio/dsp.py`; MIDI: `studio/midi_export.py`.
- New voices: `calm_lead` (sine + soft harmonics, 0.55 semitone gentle bend, light 4.6 Hz vibrato, no saw), `soft_bell` (soft two-operator FM bell), `tight_bass` (clean short sine sub + filtered saw body, fast attack, tight release), `tight_kick` (short 250->52 Hz sweep), `sub_tone`.
- Form: calm intro 12 | build1 8 | drop1 32 | break 8 (lead alone) | build2 8 | lift 16 (C major) | final 24 (A major) | outro 8.
- Chords (new loops): A minor Amin-Dm-G-Em (i-iv-VII-v); break Dm-Am-Em-G; lift C-Em-F-G (C major); final A-D-E-A (A major); outro Am-Dm-Em-Am.
- Bass: off-beat rolling 8ths with a 16th roll into each beat, plus clean sine sub on the downbeats; sidechain ducked to the kick.
- Renders: WAV 24-bit, MP3 320 kbps, FLAC, MIDI (`songs/CTRL-V_CALM_STORM.*`; site copy `audio/slave-calm-storm-20261231-014330.mp3`). 2,330 MIDI notes.

## Studio checks (7/7 pass)

| Check | Result | Limit |
|---|---|---|
| Length | 159.09 s (2:39) | >= 60 s and within 3 s of plan |
| Clipped samples | 0 | 0 allowed |
| MP3 true peak | -0.6 dBFS | <= -0.3 dBFS |
| Loudness | -11.0 LUFS | -12.5 .. -10.0 LUFS |
| Stereo correlation | 0.955 | >= 0.5 |
| MIDI notes | 2,330 | >= 150 |
| Big bass 20-250 Hz | -2.25 dB rel | >= -2.5 dB rel |

## Judge numbers (real measurements with `judge_song.py` on the rendered WAV/MP3/MIDI)

| Part | Score |
|---|---|
| Overall | **94.6 / 100** |
| Melody | 92.1 |
| Harmony | 89.1 |
| Rhythm | 99.5 |
| Arrangement | 100.0 |
| Mix | 100.0 |
| Musicality | 86.7 |
| Originality | **78.1** (weakest part) |

- Clipped samples: 0. MP3 true peak: -0.6 dBFS. Loudness: -11.0 LUFS (LRA 5.3 LU).
- Melody: 100% in key, 0 clashes, 70% of notes 1 beat or longer, 58% stepwise motion, 290 lead notes.
- Harmony: 90.4% chord fit (78.7% chord tones, 21.3% scale tones, 0 clashes); bass or chord in 84.5% of bars.
- Rhythm (measured from audio): beat hits on grid 98.3% (288/288, median 0.73 ms); off-beat bass on grid 100% (288/288, median 1.43 ms); closed hats on 16th grid 100% (median 0.91 ms); tempo 175.19 BPM; snare roll onsets before drop 1: 53 vs 21 plain, before drop 2: 61 vs 23 plain.
- Arrangement: 9/9 checks (intro and break quieter than drop 1, second drop biggest, lead silent in builds, outro resolves, final has most melody notes per bar).
- Mix: 8/8 checks (0 clips, true peak, loudness, stereo, big bass, highs, crest 11.5 dB, DC).
- Originality: 78.1 / 100 — original, not top tier. Nearest library song TURBO SKANK (84.6% alike); library median nearest-neighbour 92.3% alike; 78% of library songs have a closer neighbour than CALM STORM. Method: chroma low/melody, chord-move matrix and spectral-shape correlation against all 151 library MP3s.
- This judge runs in the CTRL-V studio repo (`judge_song.py`); Slave's own laptop judge did not run for this song.

## Files

- `audio/slave-calm-storm-20261231-014330.mp3` — site master (6,365,625 bytes).
- `art/calm-storm.png` — 512x512 pixel cover.
- `studio/calm_storm.py`, `make_calm_storm.py`, `bin/ctrlv-calm-storm`, `judge_song.py` — code.
- `calm-storm-judge.json` — full judge output.
