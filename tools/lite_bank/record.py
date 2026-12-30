"""Make CHiAKi sing nonsense syllables that cover every phoneme transition, UTAU style."""
import json
import os
import random
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from midi2voice.chiaki import Voice
from midi2voice.english import ONSETS, names
from midi2voice.voices import find_voicebank


class Recorder(Voice):
    """Keeps the timing and pitch the voice used for the last phrase."""
    def run(self, name, **x):
        if name == "acoustic":
            back = {v: k for k, v in self.ids.items()}
            self.last = dict(phones=[back[i] for i in x["tokens"][0]], dur=x["durations"][0], f0=x["f0"][0])
        return super().run(name, **x)


def spanish_inventory():
    es = lambda s: ["es/"+p for p in s.split()]
    onsets = [[]] + [[c] for c in es("b B d D g G f x k l m n p r rr s t ch nJ sh y w zh jh")]
    onsets += [es(a+" "+b) for a in "b B p f k g G".split() for b in "lr"] + [es(a+" r") for a in "tdD"]
    onsets += [es(a+" "+b) for a in "b B d D g G f x k l m n p r s t".split() for b in "yw"] + [es("s p"), es("s t"), es("k s")]
    vowels = es("a e i o u")
    codas = [[], [], []] + [es(c) for c in "I U n s r l m k d a e o".split()] + [es("I s"), es("U n"), es("k s"), es("n s")]
    return onsets, vowels, codas


def english_inventory():
    single = "B CH D DH F G HH JH K L M N P R S SH T TH V W Y Z ZH".split()
    onsets = [[]] + [list(names([c])) for c in single] + [list(names(o.split())) for o in sorted(ONSETS)]
    vowels = [names([v])[0] for v in "AA AE AH AH0 AO AW AY EH ER EY IH IY OW OY UH UW".split()]
    codas = [[], [], []] + [list(names([c])) for c in "B CH D DH F G JH K L M N NG P R S SH T TH V Z ZH".split()]
    codas += [list(names(c.split())) for c in ("N D|N T|N Z|N S|N K|NG K|NG Z|L D|L Z|L T|L F|L V|R D|R T|R Z|R N|R M|R L|R K|S T|K S|K T|T S|"
                                              "D Z|P S|P T|F T|V Z|V D|M Z|M P|Z D|TH S|N TH|R S|R TH|S K|S P|N CH|N JH|R CH|L K|L M|G Z").split("|")]
    return onsets, vowels, codas


def pairs(syls):
    seq = ["SP"] + [p for a, v, b in syls for p in [*a, v, *b]] + ["SP"]
    return set(zip(seq, seq[1:]))


def scripts(inventory, rng, per_phrase=8):
    """Greedy phrases until all the transitions reachable from the inventory are covered."""
    onsets, vowels, codas = inventory
    syl = lambda: (rng.choice(onsets), rng.choice(vowels), rng.choice(codas))
    goal = set()
    for _ in range(60000):
        goal |= pairs([syl(), syl()])
    missing = set(goal)
    everything = [(a, v, b) for a in onsets for v in vowels for b in codas]
    phrases = []
    while missing:
        phrase = []
        for _ in range(per_phrase):
            last = ([phrase[-1][1], *phrase[-1][2]] if phrase else ["SP"])[-1]
            left = missing - pairs(phrase)
            opens = {a for a, _ in left}  # ending on one of these lets the next syllable cover it
            def gain(s):
                seq = [last, *s[0], s[1], *s[2]]
                return len(left.intersection(zip(seq, seq[1:]))) + .7*(seq[-1] in opens) - .1*len(seq)
            phrase.append(max(rng.sample(everything, min(1500, len(everything))), key=gain))
        missing -= pairs(phrase)
        phrases.append(phrase)
        if len(phrases) > 600:
            break
    return phrases, goal


def main(lang, folder, centers, seed=1):
    rng = random.Random(seed)
    out = Path(folder)/lang
    out.mkdir(parents=True, exist_ok=True)
    inventory = spanish_inventory() if lang == "spanish" else english_inventory()
    phrases, goal = scripts(inventory, rng)
    jobs = [(c, p) for c in centers for p in phrases]
    vowels = inventory[1]
    jobs += [(c, [([], v, [])]) for c in range(52, 80, 5) for v in vowels if seed == 1]
    print(len(goal), "transitions", len(phrases), "phrases", len(jobs), "takes", flush=True)
    voice = Recorder(find_voicebank(), "cpu")
    name, state = os.environ.get("JOB"), Path.home()/".claude/progress"
    for i, (center, phrase) in enumerate(jobs):
        path = out/f"{i:04d}.npz"
        if not path.exists():
            t, syls = 0, []
            for a, v, b in phrase:
                length = 2.2 if len(phrase) == 1 else rng.uniform(.34, .55) + .06*len(b)
                key = center if len(phrase) == 1 else center + rng.choice([-2, -1, 0, 0, 1, 2])
                syls.append((a, v, b, [(t, t+length, key)]))
                t += length
            _, wav = voice.phrase(syls, (6, 6, 6))
            np.savez(path, wav=(np.clip(wav, -1, 1)*32767).astype("<i2"), center=center, **voice.last)
        if name and i % 5 == 0:
            tmp = state/f".{name}.tmp"
            tmp.write_text(json.dumps(dict(name=name, done=i+1, total=len(jobs), ts=time.time())))
            os.replace(tmp, state/f"{name}.json")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], [int(c) for c in sys.argv[3].split(",")], *map(int, sys.argv[4:]))
