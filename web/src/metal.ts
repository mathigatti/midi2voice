/** Scream by joining raw recordings of Hakaine Maiko, a Japanese UTAU voice, one per syllable. Same as midi2voice/metal.py. */
import type { Arrays, NumberArray } from "./npz.js";
import { SR, phrases, random, sum } from "./song.js";
import type { Sung } from "./spanish.js";

const ROWS: Record<string, string> = {
  "": "あ い う え お", k: "か き く け こ", g: "が ぎ ぐ げ ご", s: "さ - す せ そ", z: "ざ - ず ぜ ぞ", sh: "しゃ し しゅ - しょ", jh: "じゃ じ じゅ - じょ",
  t: "た てぃ とぅ て と", d: "だ でぃ どぅ で ど", ch: "ちゃ ち ちゅ - ちょ", n: "な に ぬ ね の", nJ: "にゃ - にゅ - にょ", x: "は ひ - へ ほ", f: "ふぁ ふぃ ふ ふぇ ふぉ",
  b: "ば び ぶ べ ぼ", p: "ぱ ぴ ぷ ぺ ぽ", m: "ま み む め も", r: "ら り る れ ろ", y: "や - ゆ - よ", w: "わ - - - -", "k y": "きゃ - きゅ - きょ", "g y": "ぎゃ - ぎゅ - ぎょ",
  "b y": "びゃ - びゅ - びょ", "p y": "ぴゃ - ぴゅ - ぴょ", "m y": "みゃ - みゅ - みょ", "r y": "りゃ - りゅ - りょ", "g w": "ぐぁ ぐぃ - ぐぇ ぐぉ",
};
const KANA = new Map(Object.entries(ROWS).flatMap(([c, row]) => row.split(" ").flatMap((k, i) => k === "-" ? [] : [[`${c} ${"aiueo"[i]}`.trim(), k] as const])));
const SAME: Record<string, string> = { l: "r", rr: "r", B: "b", D: "d", G: "g", zh: "jh", v: "b", th: "s", dh: "z", ng: "n", hh: "x" };
const ENGLISH: Record<string, string> = Object.fromEntries(Object.entries({
  aa: "a", ae: "a", ah: "a", ao: "o", ax: "a", aw: "a U", ay: "a I", eh: "e", er: "a", ey: "e I", ih: "i", iy: "i", ow: "o U", oy: "o I", uh: "u", uw: "u", tr: "t r", dr: "d r",
}).map(([k, v]) => ["en/" + k, v]));
const VOWEL_LIKE: Record<string, string> = { I: "い", y: "い", U: "う", w: "う", n: "ん", m: "ん", i: "い", u: "う", e: "え", o: "お", a: "あ" };
const FADE = 530;   // samples, 12 ms

type Item = [audio: Float32Array, longest: number];

class Voice {
  private audio: Float32Array;
  private cuts: Map<string, number[]>;

  constructor(z: Arrays) {
    this.audio = Float32Array.from(z.audio.data as NumberArray, x => x / 32768);
    this.cuts = new Map((z.names.data as string[]).map((k, i) => [k, Array.from((z.cuts.data as NumberArray).subarray(i * 5, i * 5 + 5))]));
  }

  /** Audio, and the samples where the consonant starts, the vowel starts and the vowel ends. */
  get(kana: string) {
    const [first, stop, start, vowel, end] = this.cuts.get(kana)!;
    return { x: this.audio.subarray(first, stop), start, vowel, end };
  }

  /** The recording whose consonant is c, if possible before the vowel v. */
  consonant(c: string, v: string): Float32Array {
    const { x, start, vowel } = this.get([v, ..."ueoai"].map(w => KANA.get(`${c} ${w}`)).find(Boolean)!);
    return x.subarray(start, vowel);
  }

  /** At least n samples from just before the vowel. Long ones keep jumping back to random places of the steady part. */
  held(kana: string, n: number, rand: () => number): Float32Array {
    const { x, vowel, end } = this.get(kana), cross = Math.floor(.07 * SR), first = vowel + Math.floor(.2 * SR), out = new Float32Array(n + end);
    const start = x.subarray(Math.max(vowel - FADE, 0), end);
    out.set(start);
    for (let size = start.length; size < n;) {
      const from = first + Math.floor(rand() * Math.max(end - Math.floor(.35 * SR) - first, 1)), piece = x.subarray(from, end);
      for (let i = 0; i < piece.length; i++) {
        const w = Math.min(i / (cross - 1), 1) * Math.PI / 2;
        out[size - cross + i] = (i < cross ? out[size - cross + i] * Math.cos(w) : 0) + piece[i] * Math.sin(w);
      }
      size += piece.length - cross;
    }
    return out;
  }

  /** A sound that is not followed by its vowel. */
  sound(p: string, v: string): Item[] {
    if (p in VOWEL_LIKE) {
      const { x, vowel } = this.get(VOWEL_LIKE[p]);
      return [[x.subarray(vowel + Math.floor(.08 * SR), vowel + Math.floor(.2 * SR)), .08]];
    }
    if (p === "rr") return [[this.consonant("r", v), .04], [this.consonant("r", v), .04]];
    p = SAME[p] ?? p;
    if ("rbdg".includes(p)) {   // a trace of vowel makes them audible, as in Japanese
      const { x, start, vowel } = this.get(KANA.get(p + " u")!);
      return [[x.subarray(start, vowel + Math.floor(.03 * SR)), .09]];
    }
    return [[this.consonant(p, v), .12]];
  }

  /** The sounds before the beat, the recording to hold, and the sounds after it. */
  syllable([before, vowel, after]: Sung): { lead: Item[]; kana: string; coda: Item[] } {
    const names = (phones: string[]) => phones.flatMap(p => (ENGLISH[p] ?? p.split("/").pop()!).split(" "));
    const [v, ...glide] = names([vowel]);
    let start = names(before), roll: Item[] = [];
    if (start[start.length - 1] === "rr") {
      roll = this.sound("rr", v);
      start = [...start.slice(0, -1), "r"];
    }
    const plain = start.map(p => SAME[p] ?? p), key = (n: number) => [...plain.slice(plain.length - n), v].join(" ");
    const used = [2, 1, 0].find(n => n <= plain.length && KANA.has(key(n)))!, kana = KANA.get(key(used))!;
    const lead = start.slice(0, start.length - used).flatMap(p => this.sound(p, v));
    if (used) {
      const { x, start: from, vowel: on } = this.get(kana);
      lead.push(...roll, [x.subarray(from, on), .16]);
    }
    return { lead, kana, coda: [...glide, ...names(after)].flatMap(p => this.sound(p, "u")) };
  }
}

/** bend is how much of the melody to follow. It also moves the timbre, because the recordings are played faster or slower. */
export function scream(syls: Sung[], seconds: number, bank: Arrays, bend = .5): Float32Array {
  const voice = new Voice(bank), rand = random(0), out = new Float32Array(Math.floor(seconds * SR) + 2 * SR), notes = syls.flatMap(s => s[3]);
  const middle = sum(notes.map(([a, b, k]) => k * (b - a))) / sum(notes.map(([a, b]) => b - a));
  const size = ([x, t]: Item, room = 1) => Math.floor(Math.trunc(Math.min(x.length, t * SR)) * room);
  const total = (items: Item[], room = 1) => sum(items.map(i => size(i, room)));
  /** Write a piece so that its first samples blend with what was there. */
  const join = (piece: Float32Array, at: number) => {
    if (at < 0) { piece = piece.subarray(-at); at = 0; }
    piece = piece.subarray(0, Math.max(out.length - at, 0));
    const n = Math.min(FADE, piece.length >> 1);
    for (let i = 0; i < piece.length; i++) {
      const w = i < n ? i / (n - 1) * Math.PI / 2 : 0;
      out[at + i] = i < n ? out[at + i] * Math.cos(w) + piece[i] * Math.sin(w) : piece[i];
    }
  };
  const place = (items: Item[], at: number, room = 1) => {
    for (const item of items) {
      const n = size(item, room), piece = item[0].subarray(-(n + FADE));
      at += n;
      join(piece, at - piece.length);
    }
    return at;
  };
  for (const phrase of phrases(syls)) {
    const parts = phrase.map(s => voice.syllable(s));
    let end = place(parts[0].lead, Math.floor(phrase[0][3][0][0] * SR) - total(parts[0].lead));
    phrase.forEach(([, , , sung], i) => {
      const from = sung[0][0], length = Math.floor((sung[sung.length - 1][1] - from) * SR);
      // Codas and the next consonants take their time from this vowel, at most 55% of it.
      const rest = [...parts[i].coda, ...(parts[i + 1]?.lead ?? [])], need = total(rest), room = need ? Math.min(1, .55 * length / need) : 1;
      const n = length - total(rest, room), points = sung.flatMap(([a, b, k]) => [[a + .03, k], [b - .03, k]]), on = Math.floor(from * SR);
      const pos = new Float64Array(n + FADE);
      for (let s = 0, p = 0, j = 0; s < pos.length; s++) {
        const t = from + (s - FADE) / SR;
        while (j < points.length && points[j][0] <= t) j++;
        const [a, b] = [points[Math.max(j - 1, 0)], points[Math.min(j, points.length - 1)]];
        const key = a === b || b[0] <= a[0] ? a[1] : a[1] + (b[1] - a[1]) * (t - a[0]) / (b[0] - a[0]);
        pos[s] = p += 2 ** (bend * (key - middle) / 12);
      }
      const source = voice.held(parts[i].kana, Math.floor(pos[pos.length - 1]) + 2, rand);
      join(Float32Array.from(pos, p => { const j = Math.floor(p); return source[j] + (source[j + 1] - source[j]) * (p - j); }), on - FADE);
      end = place(rest, on + n, room);
    });
    const ramp = Math.min(Math.floor(.1 * SR), end);
    for (let i = 0; i < ramp; i++) out[end - ramp + i] *= 1 - i / (ramp - 1);
  }
  return out.slice(0, Math.round(seconds * SR));
}
