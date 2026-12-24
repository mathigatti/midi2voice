"""Read a monophonic MIDI and fit lines of syllables to its notes."""
import sys
from typing import Any, NamedTuple, Optional

import mido


class Syllable(NamedTuple):
    token: Any
    stress: bool = False
    # Cost of singing this syllable together with the previous one, None if impossible.
    glue: Optional[float] = None


def melody(path, bpm=None):
    """Return [(start, end, key)] in seconds and the length of the MIDI."""
    midi = mido.MidiFile(path)
    tempo = mido.bpm2tempo(bpm or 120)
    now = 0
    found = []
    active = {}
    for msg in mido.merge_tracks(midi.tracks):
        now += mido.tick2second(msg.time, midi.ticks_per_beat, tempo)
        if msg.type == "set_tempo" and bpm is None:
            tempo = msg.tempo
        if msg.type not in ("note_on", "note_off") or msg.channel == 9:
            continue
        key = (msg.channel, msg.note)
        if key in active:
            found.append((active.pop(key), now, msg.note))
        if msg.type == "note_on" and msg.velocity:
            active[key] = now
    found += [(start, now, key) for (_, key), start in active.items()]
    notes = single_voice(sorted((n for n in found if n[1] > n[0]), key=lambda n: (n[0], -n[2])))
    if not notes:
        raise ValueError("The MIDI has no notes")
    return notes, now


def single_voice(found):
    """Cut overlapping notes and keep the highest note of each chord."""
    notes = []
    overlap = False
    for start, end, key in found:
        if notes and start < notes[-1][1]:
            a, b, last = notes[-1]
            overlap = overlap or b-start > .1
            if start-a < .03:
                notes[-1] = max((a, b, last), (a, end, key), key=lambda n: n[2])
                continue
            notes[-1] = (a, start, last)
        notes.append((start, end, key))
    if overlap:
        print("Warning: the MIDI has overlapping notes. Use one that contains only the vocal melody.", file=sys.stderr)
    return notes


def spread(stress, phrase):
    # Put long notes on stressed syllables; ties extend the end of a stressed word.
    n, m = len(stress), len(phrase)
    best = {(n, m): (0, [])}
    for i in range(n-1, -1, -1):
        for j in range(i, m-(n-i)+1):
            length = phrase[j][1]-phrase[j][0]
            bonus = .03 if i and stress[i-1] else .02 if stress[i] else 0
            options = [(best[i+1, k][0] + bonus*(k-j-1), [k-j]+best[i+1, k][1])
                       for k in range(j+1, m+1) if (i+1, k) in best]
            score, counts = max(options)
            best[i, j] = (score + length*(1 if stress[i] else -.5), counts)
    return best[0, 0][1]


def split_lines(rows, notes):
    """Choose which notes belong to each line, preferring rests and long notes as limits."""
    def limit(j):
        if j == len(notes):
            return 0
        start, end, _ = notes[j-1]
        return -3*(notes[j][0]-end > .12) - min(2, (end-start)*3)

    best = {0: (0, [0])}
    for row in rows:
        most = len(row)
        least = most - sum(s.glue is not None for s in row)
        usual = most - sum(s.glue is not None and s.glue < 1 for s in row)
        step = {}
        for a, (cost, cuts) in best.items():
            for b in range(a+least, len(notes)+1):
                k = b-a
                c = cost + limit(b) + (.5*(k-most) if k > most else .15*abs(k-usual))
                if b not in step or c < step[b][0]:
                    step[b] = (c, cuts+[b])
        best = step
    if len(notes) not in best:
        least = sum(len(r) - sum(s.glue is not None for s in r) for r in rows)
        raise ValueError(f"The lyrics need at least {least} notes and the melody has {len(notes)}")
    return best[len(notes)][1]


def fit(rows, notes, join=None):
    """Return [(token, [notes])] for every sung syllable."""
    rows = [row for row in rows if row]
    if not rows:
        raise ValueError("Empty lyrics")
    cuts = split_lines(rows, notes)
    groups = []
    for row, a, b in zip(rows, cuts, cuts[1:]):
        extra = max(0, len(row)-(b-a))
        glued = set(sorted((i for i, s in enumerate(row) if s.glue is not None),
                           key=lambda i: row[i].glue)[:extra])
        line = []
        for i, s in enumerate(row):
            if i in glued:
                line[-1] = Syllable(join(line[-1].token, s.token), line[-1].stress or s.stress)
            else:
                line.append(s)
        if line[0].token == "_":
            raise ValueError("A line cannot start with '_'")
        at = a
        for s, count in zip(line, spread([s.stress for s in line], notes[a:b])):
            if s.token == "_":
                groups[-1][1].extend(notes[at:at+count])
            else:
                groups.append((s.token, notes[at:at+count]))
            at += count
    return groups
