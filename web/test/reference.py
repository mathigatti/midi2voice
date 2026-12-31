"""Write what the Python version does, to compare: python reference.py VOICES_FOLDER > reference.json"""
import json
import sys
from pathlib import Path

import numpy as np

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
from midi2voice import lite, song
from midi2voice.melody import melody

out = {}
for name, lang in (("la_cucaracha", "spanish"), ("twinkle", "english"), ("shallow", "english")):
    notes, seconds = melody(root/f"inputs/{name}.mid")
    syls = song.phonetize((root/f"inputs/{name}.txt").read_text().splitlines(), notes, lang)
    bank = lite.Bank(f"{sys.argv[1]}/{lang}.npz")
    parts = []
    for phrase in song.phrases(syls):
        origin, phones, durs, ns = lite.plan(bank, phrase)
        params, f0 = lite.controls(bank, phones, durs, ns)
        parts.append(dict(origin=origin, phones=phones, durs=list(map(int, durs)), f0=np.round(f0[::25], 2).tolist(), params=np.round(params[::40, ::16], 1).tolist()))
    out[name] = dict(lang=lang, seconds=seconds, syllables=[[b, v, a, len(n)] for b, v, a, n in syls], phrases=parts)
print(json.dumps(out))
