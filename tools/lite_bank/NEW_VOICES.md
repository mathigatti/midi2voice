# Making a new voice bank

Working notes on the best way to get a new voice for the `lite` backend. Updated as things are tried.
**Status (2026-12-30): in progress.** Only the route through CHiAKi has produced finished banks people liked.

## What a bank needs

The engine joins recorded pieces, so a bank can only be as good as its recordings:

1. **One singer**, always with the same timbre. A change of voice is heard at every join.
2. **A dry, solo voice.** Reverb, backing vocals and leftover instruments get cut and pasted too.
3. **Known sounds at known times.** Every phoneme needs a start and an end. Bad boundaries sound like bad pronunciation.
4. **Every transition between sounds**, several times, at a few pitches. About 10 minutes per language.
5. **A licence that covers the audio**, not just the code of the model.

## Current recommendation

1. **Judge the raw voice by ear first.** The bank always sounds somewhat worse than its source, so if the source is not liked, stop there.
2. **Prefer a source that follows a score.** It gives the notes and the lyrics for free, and any missing sound can be requested.
3. **If the source is a song generator**, take many whole verses, keep only the lead voice, convert everything to one voice, and discard
   whatever a speech recognizer does not understand. Being tested now, see below.
4. **Choose among several takes.** Random mistakes go away by discarding. Systematic ones (a sound the model always gets wrong) do not:
   they need another source.
5. **Decide by listening.** Recognizers measure words, not beauty, and spectral distance rewards blurred sound.

## Sources tried

| Source | Licence | Follows a score | Verdict |
|---|---|---|---|
| CHiAKi (DiffSinger) | non-commercial, with credit | yes | Best banks so far. Used by `female`, `male`, `idol` |
| Hakaine Maiko (UTAU) | free use | it is already a bank | Works for screams (`metal`). Japanese syllables only |
| Kokoro (speech model) | Apache 2.0 | no, sung by forcing the pitch | Rejected by ear. A model for talking does not sing |
| SoulX-Singer | Apache 2.0, training data origin not stated | yes | English is acceptable. Spanish only by approximation, `r` sounds like `d` |
| ACE-Step 1.5 | MIT | no | Best raw Spanish by ear. Adds instruments and choirs, changes singer every time |
| A person | whatever they agree to | yes | Not tried. The cleanest option for rights: 20 to 30 minutes per language |

Commercial services (ElevenLabs, Suno) forbid this use of their audio in their terms.
Converting an existing bank to another timbre does not remove the conditions of the original.

## Route in test: ACE-Step to one fixed voice

`lyrics -> ACE-Step -> lead vocal separation -> dereverb -> SoulX-SVC (one timbre) -> recognizer filter -> alignment -> bank`

- The conversion keeps the lyrics almost intact and was approved by ear.
- Verses of about 30 s work better than short phrases: of 16 phrases of 12 s, only 4 or 5 were understandable.
- Asking for "a cappella" or "no backing vocals" is mostly ignored. The separation has to do that work.
- No reliable automatic choir detector yet. A homemade one marked 15 to 44% of solo clips as duets.
- ACE-Step gives NaN in fp16 on a T4. It needs fp32, about 13 GB and 25 s per verse.
- **Yield:** in the first 16 verses, 45% of the singing time matched the lyrics (about 14 s per verse of 32 s). Passing the liked clip as reference
  audio made little difference (14.6 s against 12.9 s without it). One verse takes about 42 s to generate on a T4.
- **Alignment in two steps.** A phoneme recognizer (wav2vec2 espeak, Apache 2.0) finds which half verses were really sung and roughly where each
  sound is, allowing skipped or invented words. Then one small Gaussian HMM per phoneme, trained on this same voice, places the boundaries.
  Tested on 45 CHiAKi sentences with known timing and simulated rough times: 9 ms of median error once the fixed offset of each sound is removed.
- **First trial bank** (3.8 minutes of singing, 1.5 MB): sings a whole song, and a recognizer understood nearly all of it.
- **Held notes expose odd vowels.** The last "a" of "principal" sounded English: 1.7 s stretched from one "a" next to an "r", among the 6% farthest
  from the usual "a" of the bank. The 15% oddest takes of each vowel are now left out.
- **Timing and pitch can come from the same singing**, taking each vowel as a note at its median pitch. With only 20 takes the gain is small
  (consonants 52 ms of error against 61 with a fixed length), so it needs the whole batch. The song is still understood.
- Open question: the weights of the lead vocal separator have no stated licence at their original source.

### Full male bank (64 verses)

- 14.4 of 34 minutes matched the lyrics, and gave a 5.9 MB bank with about 3500 usable sounds. With a reference clip: 12.5 s per verse;
  without: 14.4 s. The reference is not worth using for yield (the first 16 verses hinted at the opposite, by chance).
- Tables fitted from the same singing (89 takes): consonant length error 53 ms, against 66 ms for one fixed length per sound; pitch error
  125 cents, against 127.5 for flat notes, so the pitch table adds almost nothing. Whisper hears about the same words as with the CHiAKi
  tables, so those are no longer needed.
- What still comes from CHiAKi: the fixed offsets of the aligner (`bias.json`), measured against its timings, and the overall loudness.

### Male against female (same recipe and lyrics, 64 verses each)

| | male | female |
|---|---|---|
| usable singing | 14.4 min | 4.7 min |
| words recognised after conversion | 70% | 45% |
| accompaniment left out by the separator, against the lead (median) | -1.2 dB | +4.5 dB |

The likely reason is the accompaniment, not the voice: ACE-Step puts much more of it under the female singing, despite the "a cappella"
prompt. Among verses with little of it (below -1 dB) both are alike: 77% female (8 verses), 79% male (32). So check that level right after
separating, and do not spend conversion time on verses above about 5 dB (22% of words right in the female batch). The timing tables fitted
from the short female batch came out wrong (284 ms error), so the female bank borrows the male ones.

### DiffSinger voices reviewed (2026-12-30)

A DiffSinger voice is the best kind of source: exact score, one singer, no accompaniment, known timings. The limit is each voice's terms.

| Voice | Spanish | Terms, as they affect a bank |
|---|---|---|
| [Hoshino Hanami](https://github.com/lottev1991/LotteV-Voicebank-Update-Repo) (female) | 7 min recorded, 2 h of English | commercial use and ports to other engines allowed with credit; distributing a port needs permission, selling it is not allowed. Best candidate |
| [CHiAKi](https://huggingface.co/chiakic/chiaki-diffsinger) (female) | trained | songs commercial, derived models only non-commercial; other conditions by asking the author |
| [Aurelian Silva](https://github.com/AlexFloareaVT/Aurelian_DS) (male) | trained | no terms in the repo, would have to ask |
| [Kyoumishii](https://www.teambrapa.com.br/kyoumishii) (male, beta) | listed | terms page did not load |
| [TIGER](https://github.com/spicytigermeat/tiger_diffsinger) | supported | CC BY-NC-ND plus Commons Clause: no |
| [Nishiren Gard](https://github.com/Gardanana/Nishiren-AI-Diffsinger) | cross-lingual | bans porting, use as training data, and any use by AI agents: no |
| [Hinase Toki](https://huggingface.co/HinaseToki/toki-1.6) | no, Japanese | CC BY-NC-SA: no |

Hanami was tried in Spanish: understood almost completely, judged fine by ear but not a favourite. Kept as plan B.

None is MIT or public domain with Spanish. The DiffSinger wiki could not be read (bot check).

## Still to find out

- [ ] Sounds that end up with too few takes. With the full male batch: hard `g` 10, `ñ` 13, `x` 24, stop `b` 25, `ch` 28, `rr` 36; every
      other consonant has more than 45. Lyrics aimed at the short ones should fix it.
- [ ] Whether converting the male singing to the female voice (8 semitones up) gives a better female bank. Being tested.
- [ ] How the bank compares by ear with its source and with the current voices.
