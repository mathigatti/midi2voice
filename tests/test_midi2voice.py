import hashlib
import os
import tempfile
import unittest
import wave
import zipfile
from pathlib import Path
from unittest import mock

import mido
import numpy as np

import midi2voice
from midi2voice import chiaki, english, hanami, metal, voices
from midi2voice.melody import melody
from midi2voice.song import octaves
from midi2voice.spanish import align, phonetize, stresses, syllabify, syllables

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
    def test_invalid_options(self):
        for bad in (dict(lang="mandarin"), dict(voice="metal"), dict(voice="hanami", lang="spanish"), dict(voice="hanami", backend="lite"), dict(voice="x", backend="lite"), dict(backend="sinsy"), dict(tempo=0)):
            with self.assertRaises(ValueError):
                midi2voice.renderize_voice(["la"], INPUTS/"twinkle.mid", out_folder=self.dir, **bad)

    def test_octaves_keep_the_key(self):
        self.assertEqual([octaves([(0, 1, k)], c) for k, c in ((72, 55), (55, 55), (60, 70), (69, None))], [-12, 0, 12, 0])

    def test_resize(self):
        """The spectrum of a bigger voice moves down."""
        peak = np.exp(-(np.arange(128, dtype=np.float32)-80)**2/20)[None, None]
        np.testing.assert_allclose(chiaki.resize(peak, 1), peak, atol=1e-5)
        self.assertLess(chiaki.resize(peak, .8).argmax(), 78)
        self.assertGreater(chiaki.resize(peak, 1.2).argmax(), 82)

    def test_hanami_lands_on_the_notes(self):
        """A model that sings flat is moved up, without listening to the rests nor chasing a big leap."""
        midi, durations, rests = [60, 60, 64, 64], [10, 40, 40, 10], [True, False, False, True]
        sung = np.repeat(np.array(midi, np.float32), durations)
        sung[:10] = 30
        self.assertAlmostEqual(hanami.correction(sung - .2, midi, durations, rests), .2, 4)
        self.assertAlmostEqual(hanami.correction(sung - 5, midi, durations, rests), .6, 4)
        self.assertEqual(hanami.split(["en/tr", "en/s"]), ["en/t", "en/r", "en/s"])

    def test_metal(self):
        """Every sound of both languages has a recording to borrow."""
        names = sorted({*metal.KANA.values(), "ん"})
        rng = np.random.default_rng(0)
        np.savez(self.dir/"bank.npz", names=names, audio=rng.integers(-3000, 3000, 50000, "<i2"), cuts=[[0, 50000, 1000, 6000, 49000]]*len(names))
        voice = metal.Voice(self.dir/"bank.npz")
        note = [(0, .4, 60)]
        for lang, onsets, vowels, codas in (
                ("es/", "b B d D g G f x k l m n p r rr s t ch nJ sh zh jh y w", "a e i o u", "I U n s r l m k d"),
                ("en/", "b ch d dh f g jh k l m n p r s sh t th v w y z zh tr dr", "aa ae ah ao aw ax ay eh er ey ih iy ow oy uh uw", "ng z th v l")):
            syls = [([lang+a], lang+v, [lang+b], [(i*.4, i*.4+.4, 60)]) for i, (a, v, b) in enumerate(
                (a, v, b) for a in onsets.split() for v in vowels.split() for b in codas.split()[:1])]
            syls += [([], lang+"a" if lang == "es/" else "en/aa", [lang+b], note) for b in codas.split()]
            for before, vowel, after, _ in syls + [(["hh"], syls[0][1], [], note)]:
                metal.syllable(voice, before, vowel, after)
            self.assertTrue(np.isfinite(metal.sing(syls[:6], 2.4, bank=self.dir/"bank.npz")).all())

    @unittest.skipUnless(os.environ.get("LITE_BANKS"), "Set LITE_BANKS to download the lite voices and sing")
    def test_lite(self):
        for lang, song in (("spanish", "la_cucaracha"), ("english", "twinkle")):
            for voice in midi2voice.BACKENDS["lite"]:
                midi2voice.renderize_voice(lines(song), INPUTS/f"{song}.mid", lang=lang, voice=voice, backend="lite", out_folder=self.dir)
                with wave.open(str(self.dir/"voice.wav")) as f:
                    self.assertAlmostEqual(f.getnframes()/f.getframerate(), melody(INPUTS/f"{song}.mid")[1], 3)


class VoicebankTest(Folder):
    def test_bank_download(self):
        (self.dir/"metal.npz").write_bytes(b"x")
        with mock.patch.dict(os.environ, MIDI2VOICE_HOME=str(self.dir/"home")), \
             mock.patch.object(voices, "BANKS_URL", self.dir.as_uri()+"/"):
            with self.assertRaises(RuntimeError):
                voices.find_bank("metal")
            with mock.patch.dict(voices.BANKS_SHA256, metal=hashlib.sha256(b"x").hexdigest()):
                self.assertEqual(voices.find_bank("metal").read_bytes(), b"x")

    def test_download(self):
        archive = self.dir/"voice.zip"
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("Chiaki/files/acoustic.onnx", "x")
        sha = hashlib.sha256(archive.read_bytes()).hexdigest()
        with mock.patch.dict(os.environ, MIDI2VOICE_HOME=str(self.dir/"home")), \
             mock.patch.object(voices, "URL", archive.as_uri()):
            with self.assertRaises(RuntimeError):
                voices.find_voicebank()
            self.assertEqual(list((self.dir/"home").iterdir()), [])
            with mock.patch.object(voices, "SHA256", sha):
                folder = voices.find_voicebank()
            self.assertEqual(voices.find_voicebank(), folder)
        with self.assertRaises(FileNotFoundError):
            voices.find_voicebank(self.dir)

    def test_hanami_download(self):
        """The zip has one folder on top, with a name that does not matter."""
        archive = self.dir/"voice.zip"
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("Hoshino Hanami [Beta2]/dsmain/acoustic.onnx", "x")
            z.writestr("Hoshino Hanami [Beta2]/readme.txt", "x")
        sha = hashlib.sha256(archive.read_bytes()).hexdigest()
        with mock.patch.dict(os.environ, MIDI2VOICE_HOME=str(self.dir/"home")), \
             mock.patch.object(voices, "HANAMI_URL", archive.as_uri()), mock.patch.object(voices, "HANAMI_SHA256", sha):
            self.assertTrue((voices.find_hanami()/"readme.txt").is_file())

    @unittest.skipUnless(os.environ.get("HANAMI_VOICEBANK"), "Set HANAMI_VOICEBANK to sing with the real voice")
    def test_sing_hanami(self):
        write_midi(self.dir/"a.mid", [(0, 1, 60), (480, 0, 60), (480, 1, 62), (1440, 0, 62)])
        midi2voice.renderize_voice(["hello"], self.dir/"a.mid", voice="hanami", out_folder=self.dir, steps=(2, 2, 2),
                                   voicebank=os.environ["HANAMI_VOICEBANK"])
        with wave.open(str(self.dir/"voice.wav")) as f:
            self.assertAlmostEqual(f.getnframes()/f.getframerate(), melody(self.dir/"a.mid")[1], 3)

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
