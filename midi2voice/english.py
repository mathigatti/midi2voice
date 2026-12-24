"""English syllables and phonemes from CMUdict."""
from functools import lru_cache
import re
import sys

import cmudict

from .melody import Syllable, fit

UNSTRESSED = set("a an the to of in on at for from by and or but as is are was were be am i you he she it we they "
                 "my your his her its our their me him us them that this so if do does can will".split())
ONSETS = set("""P L|P R|P Y|B L|B R|B Y|T R|T W|D R|D W|K L|K R|K W|K Y|G L|G R|G W|F L|F R|F Y|TH R|TH W|SH R|HH Y|M Y|
V Y|S P|S T|S K|S M|S N|S L|S W|S F|S P L|S P R|S P Y|S T R|S K R|S K W|S K Y""".replace("\n", "").split("|"))


# Rough spelling rules for words missing from the dictionary, longest first.
SPELLING = dict(zip(
    "tch oah igh ch sh th ph wh ck ng qu ee ea oo ou ow oa ai ay ei ey oi oy au aw er ir ur ie ah oh uh".split(),
    ["CH", "OW", "AY", "CH", "SH", "TH", "F", "W", "K", "NG", "K W", "IY", "IY", "UW", "AW", "OW", "OW", "EY", "EY", "EY", "IY",
     "OY", "OY", "AO", "AO", "ER", "ER", "ER", "IY", "AA", "OW", "AH"]))
SPELLING.update(zip("abcdefghijklmnopqrstuvwxyz",
                    "AE,B,K,D,EH,F,G,HH,IH,JH,K,L,M,N,AA,P,K,R,S,T,AH,V,W,K S,IY,Z".split(",")))


@lru_cache(1)
def dictionary():
    return cmudict.dict()


def guess(word):
    letters = re.sub(r"(.)\1{2,}", r"\1\1", word.replace("'", ""))
    silent = re.fullmatch(r"(.*[aeiouy].*[^aeiouy])e", letters)
    letters = silent[1] if silent else letters
    phones = []
    i = 0
    while i < len(letters):
        size = next(n for n in (3, 2, 1) if letters[i:i+n] in SPELLING)
        found = SPELLING[letters[i:i+size]].split()
        if letters[i] == "y" and i == 0:
            found = ["Y"]
        if size == 1 and phones and found == phones[-1:]:
            found = []
        phones += found
        i += size
    vowels = [i for i, p in enumerate(phones) if p[0] in "AEIOU"]
    if not vowels:
        raise ValueError(f"Cannot pronounce '{word}'. Respell it with known words.")
    for i in vowels:
        phones[i] += "1" if i == vowels[0] else "2"
    return phones


def pronounce(word):
    d = dictionary()
    if word in d:
        return d[word][0]
    if word.endswith("in'") and word[:-1]+"g" in d:
        return d[word[:-1]+"g"][0][:-1] + ["N"]
    bare = word.strip("'")
    if bare in d:
        return d[bare][0]
    phones = guess(bare)
    print(f"Warning: '{bare}' is not in the English dictionary, singing it as {' '.join(phones)}", file=sys.stderr)
    return phones


def names(phones):
    out = []
    for p in phones:
        if p == "R" and out and out[-1] in ("en/t", "en/d"):
            out[-1] += "r"
        else:
            out.append("hh" if p == "HH" else "en/ax" if p == "AH0" else "en/"+re.sub(r"\d", "", p).lower())
    return tuple(out)


def row(line):
    if re.search(r"\d", line):
        raise ValueError(f"Write numbers as words: {line.strip()}")
    result = []
    for word in re.findall(r"[a-z']+|_", line.lower().replace("’", "'")):
        if word == "_":
            result.append(Syllable("_"))
            continue
        if not word.strip("'"):
            continue
        phones = pronounce(word)
        nuclei = [i for i, p in enumerate(phones) if p[-1].isdigit()]
        starts = [0]
        for a, b in zip(nuclei, nuclei[1:]):
            cut = b
            while cut > a+1 and (cut == b and phones[cut-1] != "NG" or " ".join(phones[cut-1:b]) in ONSETS):
                cut -= 1
            starts.append(cut)
        for a, v, b in zip(starts, nuclei, starts[1:]+[len(phones)]):
            token = (names(phones[a:v]), names(phones[v:v+1])[0], names(phones[v+1:b]))
            result.append(Syllable(token, phones[v][-1] == "1" and word not in UNSTRESSED))
    return result


def phonetize(lines, notes):
    return [(list(before), vowel, list(after), ns) for (before, vowel, after), ns in fit(map(row, lines), notes)]
