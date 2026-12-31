# midi2voice

Turn a melody (MIDI) and its lyrics into a singing voice, in the browser. English and Spanish, no server and no neural network.

> **The `female`, `male` and `idol` voices are only for research and non-commercial use**, with the credit `Vocal: CHiAKi (DiffSinger)`.
> `metal` can be used commercially. See [VOICES.md](https://github.com/mathigatti/midi2voice/blob/master/web/VOICES.md).

## Hello world

```html
<input type="file" id="midi" accept=".mid">
<script type="module">
  import { sing, toWav } from "https://cdn.jsdelivr.net/npm/midi2voice@0.1/dist/index.js";

  document.getElementById("midi").onchange = async e => {
    const midi = await e.target.files[0].arrayBuffer();
    const song = await sing({ midi, lyrics: "Hello world", lang: "english", voice: "female" });
    new Audio(URL.createObjectURL(toWav(song))).play();
  };
</script>
```

Or `npm install midi2voice` and `import { sing, toWav } from "midi2voice"`.

## Options

| | |
|---|---|
| `midi` | the file, with only the vocal melody |
| `lyrics` | one verse per line, about one syllable per note |
| `lang` | `english` (default) or `spanish` |
| `voice` | `female` (default), `male`, `idol` or `metal` |
| `tempo` | BPM, by default the one of the MIDI |
| `pitch` | half tones to move the melody |
| `yeismo` | Spanish *y* and *ll*: `sh` is rioplatense, `y` is neutral |
| `voices` | your own copy of the `voices/` folder, by default jsDelivr |

`sing(options, progress)` works in a Web Worker and returns `{ audio, sampleRate }`. `progress(stage, part)` is called while it downloads the voice
(5 to 13 MB, once per page) and while it sings.

The Python version, with a heavier and better sounding engine, is in [the main repo](https://github.com/mathigatti/midi2voice).
