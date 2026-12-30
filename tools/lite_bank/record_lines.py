"""Make CHiAKi sing real sentences on random melodies, so the bank has longer natural stretches."""
import json
import os
import random
import sys
import time
from pathlib import Path

import numpy as np

from record import Recorder, find_voicebank
from midi2voice import english, spanish
from midi2voice.song import phonetize


def main(lang, lines_file, folder, centers):
    out = Path(folder)/lang
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(5)
    rows = (spanish if lang == "spanish" else english).row
    jobs = [(c, line) for c in centers for line in Path(lines_file).read_text().splitlines()]
    voice = Recorder(find_voicebank(), "cpu")
    name, state = os.environ.get("JOB"), Path.home()/".claude/progress"
    for i, (center, line) in enumerate(jobs):
        beat, key, t, notes = rng.choice([.3, .4, .5]), center, 0, []
        for _ in rows(line):
            length = beat*rng.choice([.5, 1, 1, 1, 1, 2, 3])
            key += rng.choice([-4, -2, -2, -1, 0, 0, 1, 2, 2, 4])
            key = min(max(key, center-5), center+5)
            notes.append((t, t+length, key))
            t += length
        _, wav = voice.phrase(phonetize([line], notes, lang), (10, 10, 10))
        np.savez(out/f"{i:04d}.npz", wav=(np.clip(wav, -1, 1)*32767).astype("<i2"), center=center, **voice.last)
        if name:
            tmp = state/f".{name}.tmp"
            tmp.write_text(json.dumps(dict(name=name, done=i+1, total=len(jobs), ts=time.time())))
            os.replace(tmp, state/f"{name}.json")


if __name__ == "__main__":
    main(*sys.argv[1:4], [int(c) for c in sys.argv[4].split(",")])
