"""Timing and pitch of CHiAKi on random melodies, without rendering audio: python record_prosody.py LANG OUTPUT.pkl SECONDS"""
import pickle
import random
import sys
import time

import onnxruntime

import record


class Stop(Exception):
    pass


class Prosody(record.Voice):
    def __init__(self, folder):
        session = onnxruntime.InferenceSession
        slow = "acoustic", "variance", "vocoder"
        onnxruntime.InferenceSession = lambda path, *a, **k: None if any(s in path for s in slow) else session(path, *a, **k)
        super().__init__(folder, "cpu")
        onnxruntime.InferenceSession = session

    def run(self, name, **x):
        if name == "linguistic-variance":
            raise Stop
        if name == "linguistic-pitch":
            self.tokens = x["tokens"][0]
        out = super().run(name, **x)
        if name == "pitch":
            self.meta = dict(note_midi=x["note_midi"][0], note_dur=x["note_dur"][0], ph_dur=x["ph_dur"][0], pitch=out[0][0])
        return out


def main(lang, output, seconds):
    rng = random.Random(7)
    voice = Prosody(record.find_voicebank())
    back = {i: p for p, i in voice.ids.items()}
    onsets, vowels, codas = getattr(record, lang+"_inventory")()
    data, begin = [], time.time()
    while time.time()-begin < float(seconds):
        key, t, syls, slow = rng.randint(57, 70), 1., [], rng.choice([.7, 1, 1.6])
        for _ in range(rng.randint(4, 9)):
            notes = []
            for _ in range(rng.choice([1]*7+[2])):
                key = min(76, max(53, key+rng.choice([0, 0, 1, -1, 2, -2, 2, -2, 3, -3, 4, -4, 5, -5, 7, -7])))
                length = rng.choice([.18, .25, .3, .4, .5, .7, 1., 1.6])*slow
                notes.append((t, t+length, key))
                t += length
            syls.append((rng.choice(onsets), rng.choice(vowels), rng.choice(codas), notes))
        try:
            voice.phrase(syls, (10, 10, 10))
        except Stop:
            data.append(dict(voice.meta, phones=[back[i] for i in voice.tokens]))
    with open(output, "wb") as f:
        pickle.dump(data, f)
    print(lang, len(data), "phrases")


if __name__ == "__main__":
    main(*sys.argv[1:])
