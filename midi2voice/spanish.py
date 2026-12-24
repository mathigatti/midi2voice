"""Spanish syllables with synalepha, stress, phonemes and a katakana approximation."""
import re

from .melody import Syllable, fit

UNSTRESSED = set("el la los las lo un una de del al a en con por para sin y e o u que porque si como cuando "
                 "mi tu su mis tus sus me te se le les nos ni pero".split())
PLAIN = str.maketrans("áéíóú", "aeiou")
STRONG = "aeoáéó"
VOWELS = "aeiouáéíóúü"
CLUSTERS = {a+b for a in "pbcgfkt" for b in "rl"} | {"dr", "ch", "ll", "rr"}


def syllabify(word):
    if "-" in word:
        return [p for p in word.split("-") if p]
    if word == "y":
        return ["y"]
    n = len(word)
    vowel = []
    for i, c in enumerate(word):
        silent = c == "u" and i and (word[i-1] == "q" or word[i-1] == "g" and i+1 < n and word[i+1] in "eiéí")
        final_y = c == "y" and i == n-1 and i and word[i-1] in VOWELS
        vowel.append(c in VOWELS and not silent or final_y)
    nuclei = []
    for i in range(n):
        if not vowel[i]:
            continue
        if nuclei and nuclei[-1][1] == i:
            a, b = word[i-1], word[i]
            hiatus = (a in STRONG and b in STRONG or a == b or
                      a in "íú" and b in STRONG or b in "íú" and a in STRONG)
            if not hiatus:
                nuclei[-1][1] = i+1
                continue
        nuclei.append([i, i+1])
    if not nuclei:
        raise ValueError(f"Cannot split '{word}' into syllables. Write it as it sounds.")
    cuts = [0]
    for (_, end), (start, _) in zip(nuclei, nuclei[1:]):
        middle = word[end:start]
        bare = re.sub("(?<=[qg])u$", "", middle)
        onset = 0 if not bare else 2 if bare[-2:] in CLUSTERS else 1
        cuts.append(start - (len(middle)-len(bare)) - onset)
    return [word[a:b] for a, b in zip(cuts, cuts[1:]+[n])]


def plain(part, initial):
    part = re.sub("gü(?=[eiéí])", "gw", part).replace("ü", "u").translate(PLAIN)
    return "r"+part if initial and re.match("r[aeiou]", part) else part


def row(line):
    if re.search(r"\d", line):
        raise ValueError(f"Write numbers as words: {line.strip()}")
    result = []
    open_end = False
    for word in re.findall(r"[a-záéíóúüñ-]+|_", line.lower()):
        if word == "_":
            result.append(Syllable("_"))
            open_end = False
            continue
        parts = syllabify(word) if word.strip("-") else []
        if not parts:
            continue
        letters = word.replace("-", "")
        marked = [i for i, p in enumerate(parts) if re.search("[áéíóú]", p)]
        n = len(parts)
        k = marked[0] if marked else n-1 if n == 1 or letters[-1] not in "aeiouns" else n-2
        for i, part in enumerate(parts):
            stress = i == k and letters not in UNSTRESSED
            starts = re.match(f"h?[{VOWELS}]|y$", part)
            glue = None
            if starts and i == 0 and open_end:
                same = part.lstrip("h")[0].translate(PLAIN) == result[-1].token[-1]
                glue = .4*(stress and result[-1].stress) + .2*stress - .1*same
            elif starts and i and parts[i-1][-1] in VOWELS:
                glue = 2
            result.append(Syllable(plain(part, i == 0), stress, glue))
        open_end = word[-1] in VOWELS+"y"
    return result


def syllables(line):
    return [s.token for s in row(line)]


def stresses(line):
    return [s.stress for s in row(line)]


def join(a, b):
    vowel = lambda s: "i" if s == "y" else re.sub("y$", "i", s)
    return vowel(a) + vowel(b).lstrip("h")


def align(lines, notes):
    return fit(map(row, lines), notes, join)


DIGRAPHS = [("ch", ["ch"]), ("ll", ["LL"]), ("rr", ["rr"]), ("qu", ["k"]), ("gu", ["g"]), ("ñ", ["nJ"]), ("x", ["k", "s"])]
SINGLE = dict(b="b", v="b", d="d", f="f", g="g", j="x", k="k", l="l", m="m", n="n", p="p",
              r="r", s="s", t="t", z="s", w="w", y="LL")


def consonants(text, vowel):
    out = []
    i = 0
    while i < len(text):
        for g, p in DIGRAPHS:
            if text.startswith(g, i):
                out += p
                i += len(g)
                break
        else:
            c = text[i]
            following = text[i+1] if i+1 < len(text) else vowel
            soft = following and following in "ei"
            if c == "c":
                out.append("s" if soft else "k")
            elif c == "g" and soft:
                out.append("x")
            elif c != "h":
                out.append(SINGLE[c])
            i += 1
    return out


def split(syl):
    """Return the phonemes before the main vowel, the vowel, and the phonemes after it."""
    syl = "i" if syl == "y" else syl
    m = re.fullmatch(r"((?:qu|gu(?=[ei])|[^aeiou])*)([aeiou]+)([^aeiou]*)", syl)
    if not m:
        raise ValueError(f"Cannot pronounce syllable '{syl}'")
    onset, nucleus, coda = m.groups()
    if coda == "y":
        nucleus, coda = nucleus + "i", ""
    nucleus = re.sub(r"(.)\1+", r"\1", nucleus)
    openness = dict(a=2, e=1, o=1, i=0, u=0)
    top = max(openness[v] for v in nucleus)
    k = next(i for i, v in enumerate(nucleus) if openness[v] == top)
    if top == 0:
        k = len(nucleus)-1
    glide = dict(i="y", e="y", u="w", o="w")
    off = dict(i="I", u="U")
    return (consonants(onset, nucleus[0]) + [glide[v] for v in nucleus[:k]], nucleus[k],
            [off.get(v, v) for v in nucleus[k+1:]] + consonants(coda, ""))


def phonetize(groups, yeismo="sh"):
    result = []
    last, end = None, None
    for syl, notes in groups:
        before, vowel, after = split(syl)
        if end is None or notes[0][0]-end > .05:
            last = None
        if before:
            c = before[0]
            if c == "r" and last in (None, "n", "l", "s"):
                before[0] = "rr"
            if c in "bdg" and last not in (None, "m", "n") and not (c == "d" and last == "l"):
                before[0] = c.upper()
            before = [yeismo if p == "LL" else p for p in before]
        result.append((before, vowel, after, notes))
        last, end = (after or [vowel])[-1], notes[-1][1]
    return result


KANA = {"": "ア イ ウ エ オ", "k": "カ キ ク ケ コ", "s": "サ スィ ス セ ソ", "t": "タ ティ トゥ テ ト",
        "n": "ナ ニ ヌ ネ ノ", "m": "マ ミ ム メ モ", "r": "ラ リ ル レ ロ", "g": "ガ ギ グ ゲ ゴ",
        "d": "ダ ディ ドゥ デ ド", "b": "バ ビ ブ ベ ボ", "p": "パ ピ プ ペ ポ", "x": "ハ ヒ フ ヘ ホ",
        "f": "ファ フィ フ フェ フォ", "ch": "チャ チ チュ チェ チョ", "sh": "シャ シ シュ シェ ショ",
        "nJ": "ニャ ニ ニュ ニェ ニョ", "y": "ヤ イ ユ イェ ヨ", "w": "ワ ウィ ウ ウェ ウォ"}
KANA = {c: dict(zip("aiueo", row.split())) for c, row in KANA.items()}


def kana(before, vowel, after):
    """Approximate a Spanish syllable for the Japanese Sinsy voices."""
    same = dict(l="r", rr="r", B="b", D="d", G="g")
    before = [same.get(p, p) for p in before]
    out = ""
    while before:
        c, *before = before
        if not before:
            return out + KANA[c][vowel] + "".join(map(coda, after))
        if before[0] in "yw" and len(before) == 1 and c not in "yw":
            return out + KANA[c]["i" if before[0] == "y" else "u"] + KANA[""][vowel] + "".join(map(coda, after))
        out += KANA[c]["o" if c in "td" else "u"]
    return out + KANA[""][vowel] + "".join(map(coda, after))


def coda(p):
    if p in "nm":
        return "ン"
    if p.lower() in "aiueo":
        return KANA[""][p.lower()]
    p = dict(l="r", rr="r").get(p, p)
    return KANA[p]["o" if p in "td" else "u"]
