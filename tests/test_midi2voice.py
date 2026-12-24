import hashlib
import os
import sys
import tempfile
import unittest
import wave
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from unittest import mock

import mido

import midi2voice
from midi2voice import english, sinsy, voicebank
from midi2voice.melody import melody
from midi2voice.midi2xml import mandarin_pinyin, midi2xml
from midi2voice.spanish import align, kana, phonetize, split, stresses, syllabify, syllables

INPUTS = Path(__file__).resolve().parents[1]/"inputs"


def lines(name):
    return (INPUTS/f"{name}.txt").read_text(encoding="utf-8").splitlines()


def write_midi(path, events, ppq=480, meter=(4, 4)):
    """events: (tick, on, key)"""
    midi = mido.MidiFile(ticks_per_beat=ppq)
    track = mido.MidiTrack([mido.MetaMessage("time_signature", numerator=meter[0], denominator=meter[1])])
    midi.tracks.append(track)
    now = 0
    for tick, on, key in events:
        track.append(mido.Message("note_on", note=key, velocity=80 if on else 0, time=tick-now))
        now = tick
    midi.save(path)


class Folder(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)


class MelodyTest(Folder):
    def test_overlaps_and_chords(self):
        path = self.dir/"a.mid"
        write_midi(path, [(0, 1, 60), (0, 1, 64), (480, 1, 65), (500, 0, 64), (500, 0, 60), (960, 0, 65)])
        self.assertEqual(melody(path, 60)[0], [(0, 1, 64), (1, 2, 65)])

    def test_empty(self):
        write_midi(self.dir/"a.mid", [])
        with self.assertRaises(ValueError):
            melody(self.dir/"a.mid")


class ScoreTest(Folder):
    def read(self, text, midi, lang="english"):
        midi2xml(text, midi, self.dir/"voice.xml", 100, lang)
        return ET.parse(self.dir/"voice.xml").getroot()

    def test_ties_rests_and_escaping(self):
        path = self.dir/"a.mid"
        write_midi(path, [(480, 1, 61), (1430, 0, 61), (1440, 1, 62), (1920, 0, 62)], meter=(3, 4))
        root = self.read(["rock & roll"], path)
        measures = root.findall(".//measure")
        self.assertEqual([sum(int(d.text) for d in m.iter("duration")) for m in measures], [36, 36])
        self.assertIsNotNone(root.find(".//note/rest"))
        self.assertEqual([t.text for t in root.iter("text")][0], "rock")
        path = self.dir/"b.mid"
        write_midi(path, [(960, 1, 60), (2880, 0, 60)])
        root = self.read(["la<"], path)
        self.assertEqual([t.get("type") for t in root.iter("tie")], ["start", "stop"])
        self.assertEqual([t.text for t in root.iter("text")], ["la<"])

    def test_every_note_has_a_lyric(self):
        for name, lang in (("shallow", "english"), ("twinkle", "english"), ("la_cucaracha", "spanish"), ("la_cucaracha", "japanese")):
            root = self.read(lines(name), INPUTS/f"{name}.mid", lang)
            self.assertEqual(len(root.findall(".//lyric")), len(melody(INPUTS/f"{name}.mid")[0]))


class MandarinTest(unittest.TestCase):
    def test_pinyin(self):
        self.assertEqual(mandarin_pinyin(["一闪，一闪\n", "liang jing 晶!\n"]), ["yi", "shan", "yi", "shan", "liang", "jing", "jing"])


class SpanishTest(unittest.TestCase):
    def test_hold(self):
        notes = [(0, 1, 60), (1, 2, 62)]
        self.assertEqual(align(["la _"], notes), [("la", notes)])
        with self.assertRaises(ValueError):
            align(["la la la"], notes)

    def test_stress_gets_long_note(self):
        notes = [(0, .2, 67), (.2, .4, 67), (.4, .6, 67), (.6, 1.3, 72), (1.3, 1.5, 76), (1.5, 1.7, 76)]
        self.assertEqual([len(g) for _, g in align(["la cucaracha"], notes)], [1, 1, 1, 1, 2])
        self.assertEqual(stresses("canción porque caminar tiene _"),
                         [False, True, False, False, False, False, True, True, False, False])

    def test_whole_song(self):
        notes, _ = melody(INPUTS/"la_cucaracha.mid")
        manual = ["la cu-ca-ra-cha _ la cu-ca-ra-cha _", "ya no pue-de ca-mi-nar",
                  "por-que no tie-ne _ por-que le fal-ta _", "la pa-ti-ta prin-ci-pal"]
        self.assertEqual(align(lines("la_cucaracha"), notes), align(manual, notes))

    def test_phonemes(self):
        def phones(text):
            groups = [(s, [(i, i+1, 60)]) for i, s in enumerate(syllables(text))]
            return " ".join(" ".join(b+[v]+a) for b, v, a, _ in phonetize(groups, "sh"))
        self.assertEqual(phones("ya no llu-via"), "sh a n o sh u B y a")
        self.assertEqual(phones("ni-ño y quie-ro gui-ta-rra"), "n i nJ o i k y e r o G i t a rr a")

    def test_syllabify(self):
        for word in ("má-qui-na rí-o va-cí-o po-e-ma cons-truc-ción a-ho-ra ciu-dad pin-güi-no gui-ta-rra ca-lle "
                     "a-le-grí-a trans-por-te ex-tra-ño hue-vo rey").split():
            self.assertEqual("-".join(syllabify(word.replace("-", ""))), word)

    def test_synalepha(self):
        def sung(text, n):
            return "-".join(s for s, _ in align([text], [(i, i+1, 60) for i in range(n)]))
        self.assertEqual(sung("Tengo una máquina loca", 8), "ten-gou-na-ma-qui-na-lo-ca")
        self.assertEqual(sung("Tengo una máquina loca", 9), "ten-go-u-na-ma-qui-na-lo-ca")

    def test_kana(self):
        self.assertEqual([kana(*split(s)) for s in ("tie", "prin", "cha", "pue", "nar")],
                         ["ティエ", "プリン", "チャ", "プエ", "ナル"])


class EnglishTest(unittest.TestCase):
    def test_syllables(self):
        self.assertEqual(["".join(p.split("/")[-1] for p in (*b, v, *a)) for b, v, a in
                          (s.token for s in english.row("Little diamond, singin'"))],
                         ["lih", "taxl", "day", "maxnd", "sihng", "ihn"])

    def test_unknown_words(self):
        self.assertEqual(english.pronounce("whoah"), ["W", "OW1"])
        self.assertEqual(english.pronounce("xylotrom"), ["K", "S", "IY1", "L", "AA2", "T", "R", "AA2", "M"])
        with self.assertRaises(ValueError):
            english.pronounce("grrr")

    def test_readme_example(self):
        notes, _ = melody(INPUTS/"shallow.mid")
        self.assertEqual([n for *_, ns in english.phonetize(lines("shallow"), notes) for n in ns], notes)


class BackendTest(Folder):
    def test_missing_sinsy_dependencies(self):
        for package in ("requests", "pyphen", "pypinyin"):
            loaded = {k: v for k, v in sys.modules.items() if k not in ("midi2voice.sinsy", "midi2voice.midi2xml", "midi2voice.lyrics_tokenizer")}
            loaded[package] = None
            hidden = {k: v for k, v in vars(midi2voice).items() if k not in ("sinsy", "midi2xml", "lyrics_tokenizer")}
            with mock.patch.dict(sys.modules, loaded, clear=True), mock.patch.dict(vars(midi2voice), hidden, clear=True):
                with self.assertRaisesRegex(RuntimeError, f"'{package}'.*pip install"):
                    midi2voice.renderize_voice(["la"], INPUTS/"twinkle.mid", backend="sinsy", out_folder=self.dir)

    def test_invalid_options(self):
        for bad in (dict(lang="mandarin"), dict(gender="male"), dict(backend="x"),
                    dict(backend="sinsy", lang="mandarin", gender="male"), dict(tempo=0)):
            with self.assertRaises(ValueError):
                midi2voice.renderize_voice(["la"], INPUTS/"twinkle.mid", out_folder=self.dir, **bad)

    def test_sinsy_request(self):
        post = mock.Mock(ok=True, json=lambda: {"links": {"wav": "/files/a.wav"}})
        with mock.patch.object(sinsy.requests, "post", return_value=post) as sent, \
             mock.patch.object(sinsy.requests, "get", return_value=mock.Mock(content=b"RIFF")) as got:
            midi2voice.renderize_voice(lines("twinkle"), INPUTS/"twinkle.mid", 96, "english", "male", 0, self.dir, 1.5, 2, .4, "sinsy")
        self.assertEqual(sent.call_args.kwargs["params"], {"voice_name": "m00003e_beta", "alpha": .4, "vibpow": 1.5, "f0shift": 2})
        self.assertEqual(got.call_args.args[0], "https://sinsy.sp.nitech.ac.jp/files/a.wav")
        self.assertEqual((self.dir/"voice.wav").read_bytes(), b"RIFF")
        self.assertIn('tempo="96"', (self.dir/"voice.xml").read_text(encoding="utf-8"))


class VoicebankTest(Folder):
    def test_download(self):
        archive = self.dir/"voice.zip"
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("Chiaki/files/acoustic.onnx", "x")
        sha = hashlib.sha256(archive.read_bytes()).hexdigest()
        with mock.patch.dict(os.environ, MIDI2VOICE_HOME=str(self.dir/"home")), \
             mock.patch.object(voicebank, "URL", archive.as_uri()):
            with self.assertRaises(RuntimeError):
                voicebank.find_voicebank()
            self.assertEqual(list((self.dir/"home").iterdir()), [])
            with mock.patch.object(voicebank, "SHA256", sha):
                folder = voicebank.find_voicebank()
            self.assertEqual(voicebank.find_voicebank(), folder)
        with self.assertRaises(FileNotFoundError):
            voicebank.find_voicebank(self.dir)

    @unittest.skipUnless(os.environ.get("CHIAKI_VOICEBANK"), "Set CHIAKI_VOICEBANK to sing with the real voice")
    def test_sing(self):
        write_midi(self.dir/"a.mid", [(0, 1, 60), (480, 0, 60), (480, 1, 62), (1440, 0, 62)])
        for lang, text in (("spanish", "hola"), ("english", "hello")):
            midi2voice.renderize_voice([text], self.dir/"a.mid", lang=lang, out_folder=self.dir, steps=(2, 2, 2),
                                       voicebank=os.environ["CHIAKI_VOICEBANK"])
            with wave.open(str(self.dir/"voice.wav")) as f:
                self.assertEqual((f.getframerate(), f.getnframes()), (44100, 66150))


if __name__ == "__main__":
    unittest.main()
