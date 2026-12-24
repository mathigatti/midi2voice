"""Offline singing with the CHiAKi DiffSinger voicebank."""
import json
import os
import wave
from pathlib import Path

import numpy as np
import onnxruntime as ort

from . import english, spanish
from .melody import melody
from .voicebank import find_voicebank

SR, HOP = 44100, 512
FPS = SR / HOP
PAD = 0.5
EDGE = 8  # silent frames kept around each phrase


def frames(seconds):
    edges = np.floor(np.cumsum(seconds) * FPS + .5).astype(np.int64)
    return np.diff(edges, prepend=0)


def providers(device):
    available = ort.get_available_providers()
    gpu = [p for p in ("CUDAExecutionProvider", "DmlExecutionProvider") if p in available]
    if device == "gpu" and not gpu:
        raise RuntimeError("No GPU support found. Install onnxruntime-gpu instead of onnxruntime.")
    return (gpu if device != "cpu" else []) + ["CPUExecutionProvider"]


class Voice:
    def __init__(self, folder, device="auto"):
        self.dir = Path(folder)
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = min(4, os.cpu_count() or 1)
        names = {n: f"files/{n}.onnx" for n in ("linguistic-dur", "dur", "linguistic-pitch", "pitch",
                                                "linguistic-variance", "variance", "acoustic")}
        names["vocoder"] = next((self.dir/"dsvocoder").glob("*.onnx")).relative_to(self.dir)
        self.s = {k: ort.InferenceSession(str(self.dir/v), opts, providers=providers(device))
                  for k, v in names.items()}
        self.ids = json.loads((self.dir/"files/phonemes.json").read_text())
        self.lang = json.loads((self.dir/"files/languages.json").read_text())
        self.emb = {k: np.fromfile(self.dir/p/"embeds/chiaki.emb", "<f4") for k, p in
                    dict(dur="dsdur", pitch="dspitch", variance="dsvariance", acoustic=".").items()}

    def run(self, name, **x):
        return self.s[name].run(None, x)

    def spk(self, name, n):
        return np.tile(self.emb[name], (1, n, 1)).astype(np.float32)

    def phrase(self, syls, steps):
        # Words start on vowels; onset consonants belong to the preceding word.
        words = [["SP"] + syls[0][0]]
        for i, (_, vowel, after, _) in enumerate(syls):
            words.append([vowel] + after + (syls[i+1][0] if i+1 < len(syls) else []))
        words.append(["SP"])
        starts = [s[3][0][0] for s in syls]
        end = syls[-1][3][-1][1]
        origin = starts[0] - PAD
        # A MIDI starting at zero has no room before the beat for the first consonant.
        onset = .03 + .08*len(syls[0][0]) if syls[0][0] else 0
        first = syls[0][3][0]
        starts[0] += min(max(0, onset - starts[0]), .4*(first[1]-first[0]))
        word_dur = frames(np.diff([origin] + starts + [end, end + PAD]))
        phones = [p for w in words for p in w]
        tokens = np.array([[self.ids[p] for p in phones]], np.int64)
        langs = np.array([[self.lang[p.split("/")[0]] if "/" in p else 0 for p in phones]], np.int64)
        tones = [syls[0][3][0][2]] + [s[3][0][2] for s in syls] + [syls[-1][3][-1][2]]
        div = [len(w) for w in words]
        enc, mask = self.run("linguistic-dur", tokens=tokens, languages=langs,
                             word_div=np.array([div]), word_dur=word_dur[None])
        pred = self.run("dur", encoder_out=enc, x_masks=mask, ph_midi=np.repeat(tones, div)[None].astype(np.int64),
                        spk_embed=self.spk("dur", len(phones)))[0][0]
        ph_dur = []
        i = 0
        for k, (n, total) in enumerate(zip(div, word_dur)):
            p = np.maximum(pred[i:i+n], 1)
            if k == 0:
                p[0] = max(1, total - p[1:].sum())
            edges = np.rint(np.cumsum(p) / p.sum() * total).astype(np.int64)
            ph_dur += list(np.diff(edges, prepend=0))
            i += n
        # Durations need a long pause for context; the slower models do not.
        head = max(0, min(ph_dur[0] - EDGE, round(PAD*FPS) - 1))
        tail = max(0, ph_dur[-1] - EDGE)
        ph_dur[0] -= head
        ph_dur[-1] -= tail
        origin += head / FPS
        ph_dur = np.array([ph_dur], np.int64)
        total = int(ph_dur.sum())

        notes = [n for s in syls for n in s[3]]
        secs, midi = [PAD], [notes[0][2]]
        for j, (a, b, key) in enumerate(notes):
            stop = notes[j+1][0] if j+1 < len(notes) else b
            secs.append(stop - a)
            midi.append(key)
        secs.append(PAD)
        midi.append(notes[-1][2])
        enc = self.run("linguistic-pitch", tokens=tokens, languages=langs, ph_dur=ph_dur)[0]
        flat = np.full((1, total), 60, np.float32)
        note_dur = frames(secs)
        note_dur[0] -= head
        note_dur[-1] += total - note_dur.sum()
        pitch = self.run("pitch", encoder_out=enc, ph_dur=ph_dur, note_midi=np.array([midi], np.float32),
                         note_dur=note_dur[None], pitch=flat, expr=np.ones_like(flat),
                         retake=np.ones((1, total), bool), spk_embed=self.spk("pitch", total),
                         steps=np.array(steps[0], np.int64))[0]
        enc = self.run("linguistic-variance", tokens=tokens, languages=langs, ph_dur=ph_dur)[0]
        zero = np.zeros((1, total), np.float32)
        breath, tension = self.run("variance", encoder_out=enc, ph_dur=ph_dur, pitch=pitch, breathiness=zero,
                                   tension=zero, retake=np.ones((1, total, 2), bool),
                                   spk_embed=self.spk("variance", total), steps=np.array(steps[1], np.int64))
        f0 = (440 * 2 ** ((pitch - 69) / 12)).astype(np.float32)
        mel = self.run("acoustic", tokens=tokens, languages=langs, durations=ph_dur, f0=f0, tension=tension,
                       breathiness=breath, gender=zero, velocity=zero + 1, spk_embed=self.spk("acoustic", total),
                       depth=np.array(.3, np.float32), steps=np.array(steps[2], np.int64))[0]
        wav = self.run("vocoder", mel=mel, f0=f0)[0].reshape(-1)
        return origin, wav


def phonetize(lines, notes, lang, yeismo="sh"):
    if lang == "english":
        return english.phonetize(lines, notes)
    if lang != "spanish":
        raise ValueError("Use spanish or english")
    es = lambda phones: ["es/"+p for p in phones]
    return [(es(b), "es/"+v, es(a), ns)
            for b, v, a, ns in spanish.phonetize(spanish.align(lines, notes), yeismo)]


def render(lines, midi, output, folder=None, lang="spanish", bpm=None, shift=0, yeismo="sh", steps=(10, 10, 10), device="auto"):
    notes, duration = melody(midi, bpm)
    notes = [(a, b, key + shift) for a, b, key in notes]
    syls = phonetize(lines, notes, lang, yeismo)
    phrases = [[syls[0]]]
    for s in syls[1:]:
        if s[3][0][0] - phrases[-1][-1][3][-1][1] > .05:
            phrases.append([])
        phrases[-1].append(s)
    voice = Voice(find_voicebank(folder), device)
    audio = np.zeros(round(duration * SR), np.float32)
    for phrase in phrases:
        origin, wav = voice.phrase(phrase, steps)
        at = round(origin * SR)
        wav = wav[max(0, -at):]
        at = max(0, at)
        wav = wav[:len(audio) - at]
        audio[at:at+len(wav)] += wav
    peak = np.abs(audio).max()
    if not np.isfinite(peak) or not peak:
        raise ValueError("No usable audio")
    with wave.open(str(output), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes((audio * (30000 / peak)).astype("<i2").tobytes())
