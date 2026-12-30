"""Scream by joining raw recordings of Hakaine Maiko, a Japanese UTAU voice, one per syllable.

A scream is mostly noise, so the vocoder of lite.py would destroy it. Spanish and English sounds use the closest Japanese ones.
"""
import numpy as np

from .song import SR, phrases
from .voices import find_bank

ROWS = {"": "あ い う え お", "k": "か き く け こ", "g": "が ぎ ぐ げ ご", "s": "さ - す せ そ", "z": "ざ - ず ぜ ぞ", "sh": "しゃ し しゅ - しょ",
        "jh": "じゃ じ じゅ - じょ", "t": "た てぃ とぅ て と", "d": "だ でぃ どぅ で ど", "ch": "ちゃ ち ちゅ - ちょ",
        "n": "な に ぬ ね の", "nJ": "にゃ - にゅ - にょ", "x": "は ひ - へ ほ", "f": "ふぁ ふぃ ふ ふぇ ふぉ",
        "b": "ば び ぶ べ ぼ", "p": "ぱ ぴ ぷ ぺ ぽ", "m": "ま み む め も", "r": "ら り る れ ろ", "y": "や - ゆ - よ", "w": "わ - - - -",
        "k y": "きゃ - きゅ - きょ", "g y": "ぎゃ - ぎゅ - ぎょ", "b y": "びゃ - びゅ - びょ", "p y": "ぴゃ - ぴゅ - ぴょ",
        "m y": "みゃ - みゅ - みょ", "r y": "りゃ - りゅ - りょ", "g w": "ぐぁ ぐぃ - ぐぇ ぐぉ"}
KANA = {(*c.split(), v): k for c, row in ROWS.items() for v, k in zip("aiueo", row.split()) if k != "-"}
SAME = {"l": "r", "rr": "r", "B": "b", "D": "d", "G": "g", "zh": "jh", "v": "b", "th": "s", "dh": "z", "ng": "n", "hh": "x"}
ENGLISH = {"en/"+k: v for k, v in dict(
    aa="a", ae="a", ah="a", ao="o", ax="a", aw="a U", ay="a I", eh="e", er="a", ey="e I", ih="i", iy="i", ow="o U", oy="o I", uh="u",
    uw="u", tr="t r", dr="d r").items()}
VOWEL_LIKE = {"I": "い", "y": "い", "U": "う", "w": "う", "n": "ん", "m": "ん", "i": "い", "u": "う", "e": "え", "o": "お", "a": "あ"}
FADE = 530                                 # samples, 12 ms


class Voice:
    def __init__(self, path):
        z = np.load(path)
        self.audio = z["audio"].astype(np.float32)/32768
        self.cuts = {str(k): c for k, c in zip(z["names"], z["cuts"])}

    def get(self, kana):
        """Audio, and the samples where the consonant starts, the vowel starts and the vowel ends."""
        first, stop, start, vowel, end = self.cuts[kana]
        return self.audio[first:stop], start, vowel, end


def consonant(voice, c, v):
    """The recording whose consonant is c, if possible before the vowel v."""
    kana = KANA.get((c, v)) or next(KANA[c, w] for w in "ueoai" if (c, w) in KANA)
    x, start, vowel, _ = voice.get(kana)
    return x[start:vowel]


def held(voice, kana, n, rng):
    """n samples from just before the vowel. Long ones keep jumping back to random places of the steady part."""
    x, _, vowel, end = voice.get(kana)
    out, cross = x[max(vowel-FADE, 0):end], int(.07*SR)
    ramp = np.sin(np.linspace(0, np.pi/2, cross, dtype=np.float32))
    first = vowel+int(.2*SR)
    while len(out) < n:
        a = rng.integers(first, max(end-int(.35*SR), first+1))
        piece = x[a:end]
        out = np.concatenate([out[:-cross], out[-cross:]*ramp[::-1]+piece[:cross]*ramp, piece[cross:]])
    return out[:n]


def steady(voice, kana):
    x, _, vowel, _ = voice.get(kana)
    return x[vowel+int(.08*SR):vowel+int(.2*SR)]


def sound(voice, p, v):
    """A sound that is not followed by its vowel, as [(audio, longest seconds)]."""
    if p in VOWEL_LIKE:
        return [(steady(voice, VOWEL_LIKE[p]), .08)]
    if p == "rr":
        return [(consonant(voice, "r", v), .04)]*2
    p = SAME.get(p, p)
    if p in "rbdg":                               # a trace of vowel makes them audible, as in Japanese
        x, start, vowel, _ = voice.get(KANA[p, "u"])
        return [(x[start:vowel+int(.03*SR)], .09)]
    return [(consonant(voice, p, v), .12)]


def syllable(voice, before, vowel, after):
    """The sounds before the beat, the recording to hold, and the sounds after it."""
    names = lambda phones: [q for p in phones for q in ENGLISH.get(p, p.split("/")[-1]).split()]
    vowel, *glide = names([vowel])
    before, after = names(before), glide+names(after)
    lead = []
    if before and before[-1] == "rr":
        lead, before = sound(voice, "rr", vowel), before[:-1]+["r"]
    plain = [SAME.get(p, p) for p in before]
    used = next(n for n in (2, 1, 0) if n <= len(plain) and (*plain[len(plain)-n:], vowel) in KANA)
    kana = KANA[(*plain[len(plain)-used:], vowel)]
    alone = [s for p in before[:len(before)-used] for s in sound(voice, p, vowel)]
    if used:
        x, start, on, _ = voice.get(kana)
        alone = alone+lead+[(x[start:on], .16)]
    return alone, kana, [s for p in after for s in sound(voice, p, "u")]


def join(out, piece, at):
    """Write piece so that its first FADE samples blend with what was there."""
    if at < 0:
        piece, at = piece[-at:], 0
    piece = piece[:len(out)-at]
    n = min(FADE, len(piece)//2)
    r = np.sin(np.linspace(0, np.pi/2, n, dtype=np.float32))
    piece = np.concatenate([out[at:at+n]*r[::-1]+piece[:n]*r, piece[n:]])
    out[at:at+len(piece)] = piece


def sing(syls, seconds, bend=.5, bank=None):
    """bend is how much of the melody to follow. It also moves the timbre, because the recordings are played faster or slower."""
    voice = Voice(bank or find_bank("metal"))
    rng = np.random.default_rng(0)
    out = np.zeros(int(seconds*SR)+2*SR, np.float32)
    notes = [n for s in syls for n in s[3]]
    middle = np.average([k for *_, k in notes], weights=[b-a for a, b, _ in notes])
    size = lambda items, room=1: [int(min(len(x), t*SR)*room) for x, t in items]

    def place(items, at, room=1):
        for (x, _), n in zip(items, size(items, room)):
            join(out, x[-(n+FADE):], at+n-len(x[-(n+FADE):]))
            at += n
        return at
    for phrase in phrases(syls):
        parts = [syllable(voice, *s[:3]) for s in phrase]
        place(parts[0][0], int(phrase[0][3][0][0]*SR)-sum(size(parts[0][0])))
        for i, ((*_, sung), (_, kana, coda)) in enumerate(zip(phrase, parts)):
            on, length = int(sung[0][0]*SR), int((sung[-1][1]-sung[0][0])*SR)
            # Codas and the next consonants take their time from this vowel, at most 55% of it.
            rest = coda+(parts[i+1][0] if i+1 < len(parts) else [])
            need = sum(size(rest))
            room = min(1, .55*length/need) if need else 1
            n = length-sum(size(rest, room))
            t = sung[0][0]+np.arange(-FADE, n)/SR
            key = np.interp(t, *zip(*[p for a, b, k in sung for p in ((a+.03, k), (b-.03, k))]))
            pos = np.cumsum(2**(bend*(key-middle)/12))
            source = held(voice, kana, int(pos[-1])+2, rng)
            join(out, np.interp(pos, np.arange(len(source)), source).astype(np.float32), on-FADE)
            end = place(rest, on+n, room)
        ramp = min(int(.1*SR), end)
        out[end-ramp:end] *= np.linspace(1, 0, ramp, dtype=np.float32)
    return out[:round(seconds*SR)]
