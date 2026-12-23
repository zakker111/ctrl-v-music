"""Minimal Standard MIDI File (type 1) writer for CTRL-V arrangements."""
from __future__ import annotations

import mido

TRACK_NAMES = {10: "Drums", 1: "Bass", 2: "Chords", 3: "Arp", 4: "Lead", 5: "Bells"}
PROGRAMS = {1: 38, 2: 81, 3: 80, 4: 81, 5: 10}


def write_midi(path, events, bpm=128, ticks_per_beat=480):
    """Write (time_beats, duration_beats, note, velocity, channel) events to a MIDI file.

    channel is 1-based (10 = drum channel, General MIDI).
    """
    mid = mido.MidiFile(type=1, ticks_per_beat=ticks_per_beat)
    meta = mido.MidiTrack()
    mid.tracks.append(meta)
    meta.append(mido.MetaMessage("track_name", name="CTRL-V", time=0))
    meta.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm), time=0))
    meta.append(mido.MetaMessage("time_signature", numerator=4, denominator=4, time=0))

    for ch in sorted({e[4] for e in events}):
        tr = mido.MidiTrack()
        mid.tracks.append(tr)
        tr.append(mido.MetaMessage("track_name", name=TRACK_NAMES.get(ch, f"Ch {ch}"), time=0))
        if ch != 10:
            tr.append(mido.Message("program_change", channel=ch - 1,
                                   program=PROGRAMS.get(ch, 0), time=0))
        msgs = []
        for tbeats, dur, note, vel, _ch in events:
            if _ch != ch:
                continue
            on = int(round(tbeats * ticks_per_beat))
            off = max(on + 1, int(round((tbeats + dur) * ticks_per_beat)))
            v = int(max(1, min(127, vel)))
            msgs.append((on, 1, int(note), v))
            msgs.append((off, 0, int(note), 0))
        msgs.sort(key=lambda m: (m[0], m[1]))
        last = 0
        for tick, kind, note, vel in msgs:
            tr.append(mido.Message("note_on" if kind else "note_off", channel=ch - 1,
                                   note=note, velocity=vel, time=tick - last))
            last = tick
    mid.save(str(path))
    return path
