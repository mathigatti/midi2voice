# Singing Synthesis from MIDI file

Give it a melody (MIDI) and its lyrics (TXT) and it writes `voice.wav`. There are two backends:

| | `chiaki` (default) | `sinsy` (legacy) |
|---|---|---|
| Runs | Offline, on CPU or GPU | On the [sinsy.jp](https://sinsy.sp.nitech.ac.jp/) server |
| Voice | [CHiAKi](https://huggingface.co/chiakic/chiaki-diffsinger), a neural DiffSinger voice | HMM and DNN voices from the Nagoya Institute of Technology |
| Languages | English, Spanish | English, Japanese, Mandarin, Spanish (approximated with a Japanese voice) |
| Gender | Female | Female, male |

Japanese, Mandarin and male voices are only available in Sinsy, so they need `-b sinsy`.

You can find a sample merged with the instrumental audio [here](https://soundcloud.com/mathias-gatti/shallow-midi2voice).

## Installation

You need Python 3.9 or newer. MuseScore is no longer required.

```bash
pip install git+https://github.com/mathigatti/midi2voice.git
```

The first time you use `chiaki` it downloads the voice (about 450 MB) to `~/.cache/midi2voice`. Set `MIDI2VOICE_HOME` to use another folder, or `--voicebank` if you already have it. By downloading it you accept [its terms](https://chiaki.ch/en/character/chiaki#chiaki-terms).

The legacy Sinsy backend needs a few more packages:

```bash
pip install "midi2voice[sinsy] @ git+https://github.com/mathigatti/midi2voice.git"
```

To use an NVIDIA GPU, replace `onnxruntime` with `onnxruntime-gpu`. This has not been tested on a real GPU yet.

## Usage

You can use it running the installed module using `python -m midi2voice`. It has serveral parameters, most are optional and you need to use them only if you want to specify something different than the default

```
python -m midi2voice
  -h, --help # show this help message and exit
  -l LYRICS, --lyrics LYRICS # Path to txt file containing the lyrics
  -m MIDI, --midi MIDI # Path to midi file
  -lang {english,spanish,japanese,mandarin} # Language of the voice, japanese and mandarin need -b sinsy (OPTIONAL / DEFAULT: english)
  -b {chiaki,sinsy} # Backend (OPTIONAL / DEFAULT: chiaki)
  -g {female,male} # Gender voice, male needs -b sinsy (OPTIONAL / DEFAULT: female)
  -t TEMPO # Song tempo in BPMs (OPTIONAL / DEFAULT: the MIDI tempo with chiaki, 80 with sinsy)
  -p F0SHIFT # Pitch shift [in half tones, between -24 and 24, default: 0]
  -d DESTINATION_FOLDER # Destination folder

Only for sinsy:
  -i VOICEINDEX # Each language has different voices, see the list below (OPTIONAL / DEFAULT: 0)
  -s SYNALPHA # Gender parameter [between -0.8 and 0.8, default: 0.55]
  -v VIBPOWER # Vibrato intensity [between 0 and 2, default: 1]

Only for chiaki:
  --voicebank FOLDER # Use a CHiAKi voicebank that you already have
  --yeismo {sh,zh,y,jh} # How to sing the Spanish y/ll. sh is rioplatense, y is neutral [default: sh]
  --steps PITCH VARIANCE ACOUSTIC # Fewer is faster [default: 10 10 10, the voice's author suggests 10 40 20]
  --device {auto,cpu,gpu} # [default: auto]
```

### Usage example

Check the midi and text samples [here](https://github.com/mathigatti/midi2voice/tree/master/inputs).

```bash
# Print help
python3 -m midi2voice -h

# Basic example
python -m midi2voice -l shallow.txt -m shallow.mid

# Generate the voice given a midi file and a text file with the lyrics
python -m midi2voice -l shallow.txt -m shallow.mid -lang english -t 96

# Sing in Spanish
python -m midi2voice -l la_cucaracha.txt -m la_cucaracha.mid -lang spanish

# Use Sinsy. The score is uploaded to their server
python -m midi2voice -l shallow.txt -m shallow.mid -b sinsy -g male -t 96
```

### Lyrics and MIDI tips

- Use a MIDI that contains only the vocal melody, and write one verse per line in the lyrics.
- Syllables are split and matched to the notes automatically. Hyphens force a division (`ca-mi-nar`), and with `chiaki` or in Spanish a `_` separated by spaces holds the previous syllable for one more note.
- Write numbers as words.
- Mandarin lyrics can be Chinese characters or pinyin with a space between syllables.
- English words that are not in the dictionary are sung by their spelling, with a warning.

### Try it on Colab

If you don't have python installed or you just want to check it quickly you can try it online [here](https://colab.research.google.com/drive/1_lZiwQfuHIVaEFmAibPKUMprZ_0yU35L?usp=sharing).

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/drive/1_lZiwQfuHIVaEFmAibPKUMprZ_0yU35L?usp=sharing)

## Sinsy voices

At the moment [sinsy.jp](https://sinsy.sp.nitech.ac.jp/) provides these voices. Spanish uses the Japanese ones. You can use the VOICEINDEX parameter to choose them.

- Japanese

    - Female

        * 0 - f00001j_dnn_beta5 : Yoko : Japanese
        * 1 - f00002j_dnn_beta5 : Xiang-Ling : Japanese
        * 2 - f01018j_dnn_beta5 : undefined : Japanese
        * 3 - f00001j : Yoko : Japanese
        * 4 - f00002j : Xiang-Ling : Japanese
        * 5 - f00004j_beta : Namine Ritsu S : Japanese
        * 6 - f00005j : undefined : Japanese
        * 7 - f01027j_dnn_beta5 : undefined : Japanese

    - Male

        * 0 - m01083j_dnn_beta5 : undefined : Japanese
        * 1 - m01083j : undefined : Japanese

- English

    - Female

        * 0 - f00002e_dnn_beta5 : Xiang-Ling : English
        * 1 - f00002e : Xiang-Ling : English

    - Male

        * 0 - m00003e_beta : Matsuo-P : English

- Mandarin
    - Female

        * 0 - f00002m : Xiang-Ling : Chinese (Mandarin)

    - Male

        * None at the moment

## Credits
This source code was developed by Mathias Gatti ([@mathigatti](https://mathigatti.com)) if you use it please remember to cite me. For scientific publications you can use this DOI.

`Gatti, M. (2020). mathigatti/midi2voice v1.0.0 (v1.0.0) [Computer software]. Zenodo. https://doi.org/10.5281/ZENODO.3969003`

[![DOI](https://zenodo.org/badge/140364503.svg)](https://zenodo.org/badge/latestdoi/140364503)

If you publish something sung with the `chiaki` backend, credit the voice: `Vocal: CHiAKi (DiffSinger)`. If you used `sinsy`, mention Sinsy.

## Support my work

If you want to help me to keep going developing and maintaining open-source projects you can contribute buying me some [ko-fi](https://ko-fi.com/mathigatti).

## License
MIT
