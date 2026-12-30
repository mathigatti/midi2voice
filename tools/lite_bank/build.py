"""Turn the recordings into a bank of units plus timing and pitch tables."""
import json
import pickle
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from midi2voice.lite import FPS, HOP, HZ_H, HZ_N, NH, NN, SR, VOWELS, duration_features, durations, pitch_features
from midi2voice.voices import find_voicebank

FLOOR = -110


def ridge(X, y, penalty):
    return np.linalg.solve(X.T@X + penalty*np.eye(X.shape[1]), X.T@y)


def analyze(wav, f0, offset=HOP//2):
    """With a Hann window of 4 periods the harmonics vanish halfway between them, so the noise can be read there."""
    pad = 2048
    x = np.pad(wav, (pad, pad+HOP))
    out = np.full((len(f0), NH+NN), FLOOR, np.float32)
    for i, f in enumerate(f0):
        n = int(round(2*SR/f))
        t = np.arange(-n, n+1)
        c = pad + i*HOP + offset
        if c+n+1 > len(x):
            break
        w = .5 + .5*np.cos(np.pi*t/n)
        size = 8192
        spec = np.abs(np.fft.rfft(x[c-n:c+n+1]*w, size))**2
        k = np.arange(1, int(17500/f))
        at = lambda hz: np.interp(hz, np.arange(len(spec))*SR/size, spec)
        noise = at((np.arange(len(k)+1)+.5)*f) / (w**2).sum()      # power per sample of white noise
        noise = np.convolve(np.pad(noise, 1, "edge"), [.25, .5, .25], "valid")
        leak = (noise[:-1]+noise[1:])/2*(w**2).sum()/w.sum()**2
        # Harmonics under the noise stay a bit below it. Letting them drop to zero makes them flicker.
        harm = np.maximum(at(k*f)/w.sum()**2 - leak, .15*leak + 1e-12)*4
        out[i, :NH] = np.interp(HZ_H, k*f, 10*np.log10(harm))
        edges = np.interp(HZ_N, (np.arange(len(k)+1)+.5)*f, noise)
        # Pitch movement leaks low harmonics into the gaps between them.
        out[i, NH:] = 10*np.log10(edges+1e-12) - 10*np.clip(1-HZ_N/1500, 0, 1)
    return np.maximum(out, FLOOR)


def load(path):
    z = np.load(path)
    params = analyze(z["wav"]/32768, z["f0"])
    return [str(p) for p in z["phones"]], z["dur"], z["f0"], np.rint((params+110)*2).clip(0, 255).astype(np.uint8)


def aliases(lang):
    """Some phonemes share an id between languages. Use one name for each, preferring the language of the bank."""
    ids = json.loads((find_voicebank()/"files/phonemes.json").read_text())
    names = {}
    for p, i in sorted(ids.items(), key=lambda x: (x[0] not in VOWELS, len(x[0]))):
        if p.startswith(lang+"/") or i not in names:
            if i not in names or not names[i].startswith(lang+"/"):
                names[i] = p
    return {p: names[i] for p, i in ids.items()}


def split_words(phones, dur):
    words = [[[], []]]
    for p, d in zip(phones, dur):
        if p in VOWELS and (len(words) > 1 or words[0][0]):
            words.append([[], []])
        words[-1][0].append(p)
        words[-1][1].append(d)
    return words


def fit_prosody(data, phones, held=.15):
    cut = max(1, int(len(data)*held))
    report = {}
    Xs, ys = [], []
    for d in data[cut:]:
        for word, dur in split_words(d["phones"], d["ph_dur"])[1:]:
            if len(word) > 1 and word[-1] != "SP":
                Xs.append(duration_features(word, sum(dur), phones)[1:])
                ys.append(np.log(np.maximum(dur[1:], .7)))
    dur_table = ridge(np.concatenate(Xs), np.concatenate(ys), 1.5)
    err, naive = [], []
    mean = np.exp(np.concatenate(ys).mean())
    for d in data[:cut]:
        for word, dur in split_words(d["phones"], d["ph_dur"])[1:]:
            if len(word) > 1 and word[-1] != "SP":
                err += list(np.abs(np.array(durations(dur_table, phones, word, int(sum(dur))))-dur)[1:])
                naive += list(np.abs(np.array(dur[1:])-mean))
    report["consonant ms error"], report["with one fixed length"] = np.mean(err)*1000/FPS, np.mean(naive)*1000/FPS

    def example(d):
        total = len(d["pitch"])
        voiced = np.repeat([p in VOWELS for p in d["phones"]], d["ph_dur"]).astype(np.float32)
        edges = np.concatenate([[0], np.cumsum(d["note_dur"])])
        # The first and last entries are the silences around the phrase.
        notes = [[a, b, k] for a, b, k in zip(edges[1:-2], edges[2:-1], d["note_midi"][1:-1])]
        X, base, since, until = pitch_features(notes, total, voiced)
        inside = (np.arange(total) > edges[1]-6) & (np.arange(total) < edges[-2])
        return X[inside], (d["pitch"]-base)[inside], since[inside], until[inside]
    train, test = [example(d) for d in data[cut:]], [example(d) for d in data[:cut]]
    table = ridge(np.concatenate([e[0] for e in train]), np.concatenate([e[1] for e in train]), 3.)
    flat = np.concatenate([e[1] for e in test])
    fit = np.concatenate([e[1]-e[0]@table for e in test])
    report["pitch cents rms, flat notes"], report["pitch cents rms, table"] = 100*np.sqrt((flat**2).mean()), 100*np.sqrt((fit**2).mean())
    # Vibrato: strongest 4-8 Hz component of what the table leaves in long notes.
    grid, power, curves = np.arange(4.8, 7.6, .1), 0, []
    for X, y, since, until in train:
        r = y-X@table
        long = (since+until > 80) & (since > 0)
        for run in np.split(np.arange(len(r)), np.flatnonzero(np.diff(since) < 0)+1):
            run = run[long[run]]
            if len(run) > 70:
                body = r[run[25:-8]]
                body = body-np.convolve(np.pad(body, 10, "edge"), np.ones(21)/21, "valid")  # without slow drift
                tt = np.arange(len(body))/FPS
                e = np.abs((body*np.hanning(len(body)))@np.exp(-2j*np.pi*tt[:, None]*grid))/np.hanning(len(body)).sum()*2
                power = power+e**2
                curves.append(e.max())
    rate = grid[np.argmax(power)] if curves else 5.5
    depth = float(np.median(curves)) if curves else 0
    report["vibrato Hz"], report["vibrato cents"], report["long notes"] = rate, 100*depth, len(curves)
    return dur_table.astype(np.float32), table.astype(np.float32), np.array([rate, depth, 28.], np.float32), report


def main(lang, corpus, prosody_file, output):
    canon = aliases(lang)
    with Pool(4) as pool:
        takes = pool.map(load, [f for folder in corpus.split(",") for f in sorted(Path(folder).glob("*.npz"))], chunksize=4)
    data = pickle.load(open(prosody_file, "rb"))
    takes = [([canon[p] for p in t[0]], *t[1:]) for t in takes]
    for d in data:
        d["phones"] = [canon[p] for p in d["phones"]]
    phones = sorted({p for t in takes for p in t[0]} | {p for d in data for p in d["phones"]})
    index = {p: i for i, p in enumerate(phones)}
    unit, start, dur, key, level, frames, at = [], [], [], [], [], [], 0
    for names, ds, f0, params in takes:
        semis = 69+12*np.log2(f0/440)
        pos = 0
        for p, d in zip(names, ds):
            if d > 0:
                unit.append(index[p])
                start.append(at+pos)
                dur.append(d)
                key.append(np.median(semis[pos:pos+d]))
                level.append(params[pos:pos+d, :80].max())
            pos += d
        frames.append(params)
        at += len(params)
    dur_table, pitch_table, vib, report = fit_prosody(data, phones)
    np.savez_compressed(output, frames=np.concatenate(frames), phones=phones, unit=np.array(unit, np.uint8), start=np.array(start, np.int32),
                        dur=np.array(dur, np.uint16), key=np.array(key, np.float16), level=np.array(level, np.uint8),
                        dur_table=dur_table, pitch_table=pitch_table, vib=vib,
                        alias=json.dumps({p: q for p, q in canon.items() if p != q and q in index and p.startswith(("es/", "en/"))}))
    for k, v in report.items():
        print(f"  {k}: {v:.1f}")
    print(f"  {len(takes)} takes, {len(unit)} units, {at/FPS:.0f} s, {Path(output).stat().st_size/1e6:.1f} MB")


if __name__ == "__main__":
    main(*sys.argv[1:])
