# How the lite backend was made

Can the CHiAKi neural voice used by midi2voice be replaced by something much cheaper, in the spirit of
[Beating Neural Nets with Code](https://trinkle23897.github.io/beating-neural-nets/)?

**Short answer:** yes for speed, size and intelligibility, not yet for naturalness. It sings whole songs in Spanish and English about
50 times faster than real time on one CPU thread, but it still sounds more synthetic than CHiAKi.

## Goals

- Sing the same MIDI and lyrics as `-b chiaki` using only numpy when it runs.
- Stay as close as possible to CHiAKi in timbre, timing and pitch.
- Learn which parts of audio synthesis suit this approach and which do not.

It is not a goal to beat CHiAKi. The sounds come from it, so it is the ceiling.

## How CHiAKi works here

Eight ONNX networks, about 500 MB: three text encoders, phoneme durations, pitch, breath and tension, spectrum (diffusion), and a
vocoder. On an i7-8650U it takes about as long as the song lasts, with 4 threads. The vocoder is close to half of that, so
`--steps 1 1 1` alone cannot make it fast.

## How the replacement works

| Step | CHiAKi | Lite | File |
|---|---|---|---|
| Phoneme timing | network | ridge regression on tables (phoneme, previous phoneme, note length) | `lite.py` |
| Pitch curve | diffusion network | ridge regression on the time to the nearby note changes, plus fixed vibrato | `lite.py` |
| Spectrum | diffusion network | recorded pieces chosen with Viterbi over half phonemes, like UTAU or early Vocaloid | `lite.py` |
| Waveform | network | harmonics (minimum phase pulses) plus filtered noise | `lite.py` |

The recordings are nonsense syllables sung by CHiAKi that cover every phoneme transition at several pitches (`record.py`), plus real
sentences on random melodies (`record_lines.py`). The networks are only used to prepare the bank.

This replaces what *runs*, not what was *learned*: a bank needs a voice to record. It could also be a person or a UTAU bank.

## Results

Measured on an i7-8650U. "Pieces" uses CHiAKi's own timing and pitch, so it isolates the sound.

| Song | Length | CHiAKi, 4 threads | Lite, 1 thread | Spectral distance of the pieces | Whisper word errors, CHiAKi / Lite |
|---|---|---|---|---|---|
| la cucaracha | 15.5 s | 14.5 s | 0.4 s | 4.9 dB | 35% / 6% |
| estrellita | 28.8 s | 29.2 s | 1.1 s | 4.8 dB | 12% / 16% |
| mejor | 45.7 s | 47.6 s | 0.9 s | 4.4 dB | 27% / 43% |

- Two takes of la cucaracha by CHiAKi itself differ by 4.9 dB. The vocoder alone accounts for 2.2 to 2.7 dB.
- The Spanish bank is 13 MB and the English one 7 MB. CHiAKi is about 500 MB.
- Adding 80 real sentences to the syllables lowered the distance a little (mejor 4.7 to 4.4 dB, la cucaracha 4.95 to 4.93) and did not
  change the word errors clearly (mejor 38% to 43%, the other two the same).
- Whisper "small" is a rough judge of singing: it does worse with CHiAKi than with Lite on la cucaracha. None of the test lyrics are in the bank.

Blind listening by GPT-6.3 Astra, 8 scores per version from 0 to 100, **before** adding the sentences:

| Version | Natural | Clean | Clear |
|---|---|---|---|
| CHiAKi | 67 | 77 | 85 |
| Lite vocoder on CHiAKi's audio | 63 | 71 | 83 |
| Pieces with CHiAKi's timing and pitch | 48 | 54 | 81 |
| Lite | 43 | 51 | 81 |

Scores move between runs (Lite got 43 to 56, CHiAKi 67 to 78), so only large differences mean something.

## What worked and what did not

- **Listening beats the metric.** Two ideas improved the spectral distance and ruined the sound (naturalness 56 to 31, and 45 to 27):
  pulling the pieces towards an expected spectrum, and choosing them by it. The table was 5 to 8 dB too low in long notes, which the short
  test takes did not show. An earlier automatic search also cheated by blurring the voice.
- **Check the analyzer before tuning the synthesizer.** Harmonics under the noise were read as silence and flickered. Fixing that took the
  distance from 5.8 to 5.0 dB, more than any tuning of the singer.
- **Low frequency noise was overestimated,** because pitch movement leaks harmonics into the gaps between them. That caused buzz.
- **The vocoder is not the bottleneck.** Swapping parts between both engines showed the loss is spread over all the pieces.
- **No clear effect:** held vowels in long notes, frame smoothing, rougher high harmonics, pitch drift, longer crossfades. They were removed.

## Voices

`male` and `idol` use the same banks. The vocoder keeps timbre and pitch apart, so stretching the envelopes changes the size of the voice
(`shape` in `lite.py`, presets in `voices.py`). In `chiaki` the network sings at another pitch and the spectrogram is stretched
back (`resize` in `chiaki.py`). Its own gender input was tried first and barely moved the formants: 5% where a man needs about 20%.

## Rebuild the banks

It takes about 5 s per take, plus `soundfile` for the metal one.

```bash
B=~/.cache/midi2voice/build
python record.py spanish $B/a 58,67                # syllables, seed 1
python record.py spanish $B/b 63,73 2              # other pitches, seed 2
python record_lines.py spanish lines_es.txt $B/c 61,69
python record_prosody.py spanish $B/spanish.pkl 70
python build.py es $B/a/spanish,$B/b/spanish,$B/c/spanish $B/spanish.pkl spanish.npz

python record.py english $B/a 58,67
python record_prosody.py english $B/english.pkl 70
python build.py en $B/a/english $B/english.pkl english.npz

python build_metal.py MAIKO_FOLDER metal.npz
```

## Metal

Hakaine Maiko is a Japanese UTAU voice by Maiko of DAZZLE VISION. It uses nothing from CHiAKi.

- It is a scream: mostly noise at 1-2 kHz with a faint pitch. The harmonic vocoder does not fit it, so the raw recordings are joined
  directly. Consonants go before the beat and long vowels jump between random places of the steady part.
- It has one recording per Japanese syllable. `l` is sung as `r`, `rr` as repeated taps, clusters like `pl` as `p`+`r`.
- It follows half of the melody, because playing the recordings faster or slower also moves the timbre.
- Whisper cannot judge it: it recognized only 7 of 20 original syllables, played alone.
- `MAIKO_FOLDER` is the content of the `.uar` file of the bank (a zip with Shift-JIS names).

## Next steps

- [ ] Sentences in English, and other speeds.
- [ ] Listening tests with people. The panel above is one model's opinion.

## Terms of the voice

[CHiAKi's terms](https://chiaki.ch/en/character/chiaki#chiaki-terms) allow building new models from its *generated audio* if they are free, and
only for research and non-commercial use. They forbid extracting its weights, which this does not do. If a bank is published, say that it is
derived from CHiAKi, do not name it CHiAKi, and pass on the same conditions. Songs need the credit `Vocal: CHiAKi (DiffSinger)`.

## References

- Jiayi Weng, [Beating Neural Nets with Code](https://trinkle23897.github.io/beating-neural-nets/) (2026). The inspiration: features, closed
  form regression and an agent that edits code from feedback. It has no audio examples.
- [tiny-c-tts](https://github.com/phamtrung0633/tiny-c-tts) (2026). English speech in 181 KB of C with no recordings: averages per sound plus
  corrections. The closest relative, for speech.

Read only as abstracts or search summaries:

- Bonada and Serra, [Synthesis of the singing voice by performance sampling and spectral models](https://repositori.upf.edu/items/e5fd582d-da51-4b24-a376-44289967d116) (2007). Part of the basis of Vocaloid.
- Blaauw and Bonada, [A Neural Parametric Singing Synthesizer](https://arxiv.org/pdf/1704.03809) (2017). Compares with the concatenative system that
  was rated highest in the Interspeech 2016 singing challenge.
- Merritt et al., [Deep neural network-guided unit selection synthesis](https://www.cstr.ed.ac.uk/downloads/publications/2016/Merritt_ICASSP2016.pdf) (2016). The hybrid idea tried here with tables, without success.
- Henter et al., [Analysing Shortcomings of Statistical Parametric Speech Synthesis](https://arxiv.org/pdf/1807.10941) (2018).
