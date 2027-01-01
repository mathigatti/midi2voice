# midi2voice

Turn a melody (MIDI) and its lyrics (TXT) into a singing voice, in English and Spanish. It runs on your computer, offline.

## Demo

[![Watch the demo](docs/demo.png)](https://youtu.be/S2Z0xi2kEjw)

Watch it in [English](https://youtu.be/S2Z0xi2kEjw) or [Spanish](https://youtu.be/3NmOJz2tX78).

The Spanish lyrics were made with [poesia-skill](https://github.com/mathigatti/poesia-skill), a Claude Code skill that checks meter and rhyme. It is handy to write verses that fit a melody.

### A full song: Sweet Dreams

[<img src="docs/sweet-dreams.jpg" width="240" alt="Listen to Sweet Dreams with a synthetic voice">](https://soundcloud.com/mathias-gatti/sweet-dreams-rebuilt-as-code)

[Listen on SoundCloud](https://soundcloud.com/mathias-gatti/sweet-dreams-rebuilt-as-code): a cover of "Sweet Dreams (Are Made of This)" by Eurythmics with no human singer and no samples.

- **Voice:** sung by midi2voice with `-v hanami` (Hoshino Hanami, by Lotte V). Extra scripts then tuned the notes, timing and accents, and added the backing vocals and effects, so the plain command sounds a bit rougher.
- **Music:** every instrument is [Strudel](https://strudel.cc) code, made with [audio2strudel](https://github.com/mathigatti/audio2strudel), a companion project that helps rebuild a recording as code. You can read [the code of this song](https://github.com/mathigatti/audio2strudel/blob/main/examples/songs/sweet-dreams.strudel).

## Hello world

With Python 3.9+:

```sh
git clone https://github.com/mathigatti/midi2voice.git
cd midi2voice
python -m pip install .
python -m midi2voice -l inputs/twinkle.txt -m inputs/twinkle.mid
```

It writes `voice.wav`. The first run downloads the voice, and by downloading it you accept [its terms](https://chiaki.ch/en/character/chiaki#chiaki-terms).

In Spanish, with the light backend and the male voice:

```sh
python -m midi2voice -l inputs/la_cucaracha.txt -m inputs/la_cucaracha.mid -lang spanish -b lite -v male
```

No Python? [![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/mathigatti/midi2voice/blob/master/midi2voice.ipynb)

In a web page, the light backend is also an [npm package](web), `midi2voice`. It sings in the browser, with no server.

## Voices

| Backend | Sound | Time for a 46 s song | Download |
| --- | --- | --- | --- |
| `chiaki` (default) | More natural, uses [neural networks](https://huggingface.co/chiakic/chiaki-diffsinger) | About 48 s on a laptop CPU | About 450 MB |
| `lite` | More synthetic, [no neural networks](tools/lite_bank) | About 1 s | 5 to 13 MB per voice file |

Choose a voice with `-v`: `hanami` (English only, a separate 540 MB download), `female`, `male`, `idol` (bright, vocaloid style) or `metal` (screams, only in `lite`, hard to understand).

## Tips

- The MIDI must contain only the vocal melody. Write one verse per line in the lyrics, and numbers as words.
- Syllables are matched to the notes automatically. Use hyphens to force a split (`ca-mi-nar`) and a separate `_` to hold a syllable for one more note.
- Change the pitch with `-p` and the tempo with `-t`. See every option with `python -m midi2voice --help`.
- From Python: `from midi2voice import renderize_voice`.

## Credits

Made by [Mathias Gatti](https://mathigatti.com). To cite it: [![DOI](https://zenodo.org/badge/140364503.svg)](https://zenodo.org/badge/latestdoi/140364503)

The code is MIT. The voices have their own terms:

- **`chiaki`:** credit `Vocal: CHiAKi (DiffSinger)`. Songs can be commercial.
- **`hanami`:** [Hoshino Hanami -LoveSong-](https://github.com/lottev1991/LotteV-Voicebank-Update-Repo/releases/tag/v0.0.2b), a beta voice by [Lotte V](https://lottev.moe). Credit Lotte V and do not upload the voicebank again. The voice allows commercial use (CC BY 4.0), but the vocoder in the same download is CC BY-NC-SA 4.0, **so treat it as non-commercial**.
- **`lite` (`female`, `male`, `idol`):** derived from CHiAKi audio, not an official release. **Only for research and non-commercial use**, and [these conditions](tools/lite_bank#terms-of-the-voice) apply to anything derived from them.
- **`metal`:** Hakaine Maiko, by Maiko of DAZZLE VISION. Free to use, also commercially. Tell them first if you use the character itself commercially.

Older versions used the [Sinsy](https://sinsy.sp.nitech.ac.jp/) server, which also sings in Japanese and Mandarin. The last one is [`f50b20c`](https://github.com/mathigatti/midi2voice/tree/f50b20c): `pip install "midi2voice[sinsy] @ git+https://github.com/mathigatti/midi2voice.git@f50b20c"`.

If you like this project, you can buy me a [ko-fi](https://ko-fi.com/mathigatti).
