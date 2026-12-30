"""What every backend shares: sung syllables, phrases and the output file."""
import wave

import numpy as np

from . import english, spanish

SR = 44100


def phonetize(lines, notes, lang, yeismo="sh"):
    """Return [(phonemes before the vowel, vowel, phonemes after it, notes)]."""
    if lang == "english":
        return english.phonetize(lines, notes)
    es = lambda phones: ["es/"+p for p in phones]
    return [(es(b), "es/"+v, es(a), ns)
            for b, v, a, ns in spanish.phonetize(spanish.align(lines, notes), yeismo)]


def phrases(syls):
    """Split where the melody rests."""
    out = [[syls[0]]]
    for s in syls[1:]:
        if s[3][0][0] - out[-1][-1][3][-1][1] > .05:
            out.append([])
        out[-1].append(s)
    return out


def octaves(notes, center):
    """Half tones that bring the melody near the center of a voice without changing its key."""
    middle = np.median([key for *_, key in notes])
    return 12*round((center-middle)/12) if center else 0


def add(audio, wav, origin):
    at = round(origin*SR)
    wav, at = wav[max(0, -at):], max(0, at)
    wav = wav[:len(audio)-at]
    audio[at:at+len(wav)] += wav


def save(path, audio):
    peak = np.abs(audio).max()
    if not np.isfinite(peak) or not peak:
        raise ValueError("No usable audio")
    with wave.open(str(path), "wb") as f:
        f.setparams((1, 2, SR, 0, "NONE", None))
        f.writeframes((audio*(30000/peak)).astype("<i2").tobytes())
