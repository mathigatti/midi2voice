"""Pack a Japanese CV UTAU voicebank for midi2voice/metal.py: python build_metal.py VOICE_FOLDER OUT.npz

VOICE_FOLDER has oto.ini and the recordings, mono at 44100 Hz.
"""
import sys
from pathlib import Path

import numpy as np
import soundfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from midi2voice.metal import FADE, KANA, SR


def cut(x, oto):
    """Common loudness, and the samples where the consonant starts, the vowel starts and the vowel ends."""
    offset, _, cutoff, before, _ = [float(v or 0)/1000 for v in oto]
    vowel = int((offset+before)*SR)
    end = len(x)-int(cutoff*SR) if cutoff >= 0 else int((offset-cutoff)*SR)
    step = SR//200
    db = 10*np.log10([np.mean(x[i:i+step]**2)+1e-10 for i in range(0, len(x)-step, step)])
    loud = np.median(db[vowel//step+10:end//step-10])
    while end > vowel+SR//4 and db[min(end//step, len(db)-1)-1] < loud-5:
        end -= step
    quiet = np.flatnonzero(db[:vowel//step] < loud-35)
    start = max(int(offset*SR), (quiet[-1]+1)*step if len(quiet) else 0)
    x = x*10**((-28-loud)/20)
    start = min(start, vowel)
    first = max(start-2*FADE, 0)
    return x[first:end+FADE], [start-first, vowel-first, end-first]


def main(folder, output):
    folder = Path(folder)
    oto = {}
    for line in (folder/"oto.ini").read_text("cp932").splitlines():
        if "=" in line:
            name, values = line.split("=", 1)
            oto.setdefault(name[:-4], values.split(",")[1:])
    audio, cuts, names, at = [], [], sorted({*KANA.values(), "ん"}), 0
    for kana in names:
        x, sr = soundfile.read(folder/f"{kana}.wav", dtype="float32")
        assert sr == SR and x.ndim == 1
        x, points = cut(x, oto[kana])
        cuts.append([at, at+len(x), *points])
        audio.append(x)
        at += len(x)
    audio = np.concatenate(audio)
    # 11 bits are plenty for a scream and compress much better.
    pcm = (np.rint(np.clip(audio, -1, 1)*1023)*32).astype("<i2")
    np.savez_compressed(output, audio=pcm, cuts=np.array(cuts, np.int32), names=names)
    print(f"{len(names)} recordings, {at/SR:.0f} s, peak {np.abs(audio).max():.2f}, {Path(output).stat().st_size/1e6:.1f} MB")


if __name__ == "__main__":
    main(*sys.argv[1:])
