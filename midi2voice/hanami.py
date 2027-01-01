"""Offline singing with Hoshino Hanami, the English DiffSinger voicebank of Lotte V."""
from collections import defaultdict
from pathlib import Path

import numpy as np

from .chiaki import Voice, load, render
from .voices import find_hanami

TIMBRE = "Nectar"  # Root and Fragrance also exist. Best of the three in blind listening
LOG10 = np.float32(1/np.log(10))  # the acoustic model speaks natural log, the vocoder log 10
SPLIT = {"en/tr": ("en/t", "en/r"), "en/dr": ("en/d", "en/r")}


def split(phones):
    return [q for p in phones for q in SPLIT.get(p, (p,))]


def correction(pitch, midi, durations, rests):
    """Half tones from what was sung to what was written. The pitch model of this voice sings about .2 flat."""
    ends = np.cumsum(durations)
    off = [key - np.median(pitch[b-n+n//4:b-n//8]) for key, n, b, rest in zip(midi, durations, ends, rests) if n > 7 and not rest]
    return np.float32(np.clip(np.median(off), -.6, .6) if off else 0)


class Hanami(Voice):
    def __init__(self, folder, device="auto", timbre=TIMBRE):
        self.formants = self.expression = 1
        self.dir = Path(folder)
        self.s = load(self.dir, {
            "linguistic-dur": "dsmain/linguistic.onnx", "dur": "dsdur/dur.onnx",
            "linguistic-pitch": "dspitch/linguistic.onnx", "pitch": "dspitch/pitch.onnx",
            "acoustic": "dsmain/acoustic.onnx", "vocoder": "dsvocoder/titaniagan.onnx"}, device)
        self.inputs = {k: {i.name for i in s.get_inputs()} for k, s in self.s.items()}
        names = (self.dir/"dsmain/phonemes.txt").read_text().split()
        self.ids = {name: i for i, p in enumerate(names) for name in (p, "en/"+p)}
        self.ids["en/ax"] = self.ids["ah"]
        self.lang = defaultdict(int)
        sound, prosody = (np.fromfile(self.dir/f"dsmain/embeds/{k}/{timbre}.emb", "<f4") for k in ("acoustic", "variance"))
        self.emb = dict(dur=prosody, pitch=prosody, variance=prosody, acoustic=sound)

    def phrase(self, syls, steps):
        return super().phrase([(split(before), vowel, split(after), ns) for before, vowel, after, ns in syls], steps)

    def run(self, name, **x):
        # This voicebank has no variance model: breathiness and tension are part of the acoustic one.
        if name == "linguistic-variance":
            return [None]
        if name == "variance":
            return x["breathiness"], x["tension"]
        if name == "pitch":
            x["note_rest"] = np.zeros(x["note_midi"].shape, bool)
            x["note_rest"][0, [0, -1]] = True
        elif name == "acoustic":
            x["depth"] = np.array(.6, np.float32)
        elif name == "vocoder":
            x["mel"] = x["mel"]*LOG10
        out = super().run(name, **{k: v for k, v in x.items() if k in self.inputs[name]})
        if name == "pitch":
            out[0] = out[0] + correction(out[0][0], x["note_midi"][0], x["note_dur"][0], x["note_rest"][0])
        return out


def sing(syls, seconds, folder=None, steps=(10, 10, 10), device="auto"):
    return render(Hanami(find_hanami(folder), device), syls, seconds, steps)
