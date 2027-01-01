---
name: midi2voice
description: Create a synthetic singing voice from a melody (MIDI) and lyrics (TXT), in English or Spanish, offline. Use to add vocals to a song, make a cover or demo with a synthetic singer, or sing lyrics over an existing melody.
---

Install with `python -m pip install .` from this skill's repository in a virtual environment (Python 3.9+). Then:

```sh
python -m midi2voice -l lyrics.txt -m melody.mid -v hanami -d out
```

It writes `out/voice.wav`. The first run downloads the voice. Tell the person its size and terms first: see the voices and credits in the [README](README.md).

## Choose a voice

- English: `-v hanami`. It scored best in a small blind test (two excerpts, one automatic listener). Treat it as non-commercial and credit Lotte V.
- Spanish, or songs for commercial use: `-v female` with the default backend. Credit CHiAKi. Spanish needs `-lang spanish`.
- Fast drafts: `-b lite`. Screams: `-b lite -v metal`.

Do not imitate the voice of a real singer. Pick the voice that sounds best for the melody.

## Prepare the melody and lyrics

- The MIDI has one note at a time and only the lead vocal. Sing harmonies, ad libs and each backing voice in separate runs, then mix them.
- One verse per line, numbers as words. Count syllables against notes before running. Force a split with hyphens (`ca-mi-nar`) and hold a syllable for one more note with a separate `_`.
- Leave a short rest where a singer would breathe. The voice is made phrase by phrase, and a rest starts a new phrase.
- A note starts on the vowel. The consonants before it sound earlier, so do not delay notes to make room for them.
- Keep the melody in a comfortable range. Moving a part by an octave can sound more natural, but a high shout that gives the song its energy has to stay high.

## When you follow a recording

1. Separate the vocals, for example with Demucs, and take the pitch from that stem. Low backing vocals pull a pitch tracker down an octave: set its floor just below the lead.
2. Put the repetitions of a phrase side by side. What repeats is the melody; what changes is an ad lib, a harmony or an error.
3. List the high cries and ad libs on their own. They are easy to miss because they have no clear words, and people notice when they are gone. Sing them as `ah` or `oh` in a separate MIDI, with short notes for the scoop and the fall.
4. Do not trust word times from a speech recognizer on sung vowels.

## Check the result

Sing one phrase first, then the whole song. Measure, and do not claim that something sounds good if you cannot hear it: ask a person or a model that can.

- **Pitch:** median error per note, measured on the vowel only. Short low notes between two higher ones can come out flat.
- **Timing:** align the new voice with the recorded one phrase by phrase (DTW over MFCCs) and read the lag of each syllable. Move the notes that are more than about 20 ms off and sing again.
- **Accents:** compare the level of each syllable against its phrase in both voices. A synthetic voice can sing weak syllables (`a`, `the`) too loud and strong ones too soft, and this is heard as bad timing. Correct it with a smooth gain per syllable.
- **Mix:** match the loudness of the versions before comparing them. Compare the level of the voice against the instrumental section by section.

Keep the previous version, and tell the person what is still weak.

To build the instrumental as code, use [audio2strudel](https://github.com/mathigatti/audio2strudel).
