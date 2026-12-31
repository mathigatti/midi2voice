/** Sing with recorded pieces, without neural networks. Same as midi2voice/lite.py, which explains the method. */
import { FFT } from "./fft.js";
import type { Arrays, NumberArray } from "./npz.js";
import { SR, clamp, phrases, random, rint, sum, type Preset } from "./song.js";
import type { Sung } from "./spanish.js";

const HOP = 512, NFFT = 1024, BINS = NFFT / 2 + 1, FPS = SR / HOP, NH = 80, NN = 32, ROW = NH + NN;
const mel = (f: number) => Math.log1p(f / 700);
const bands = (n: number) => Float64Array.from({ length: n }, (_, i) => 700 * Math.expm1(mel(60) + (mel(17000) - mel(60)) * i / (n - 1)));
const HZ_H = bands(NH), HZ_N = bands(NN);
const VOWELS = new Set([..."aeiou"].map(v => "es/" + v).concat("aa ae ah ao ax aw ay eh er ey ih iy ow oy uh uw".split(" ").map(v => "en/" + v)));
const STOPS = new Set("p t k b d g ch jh tr dr".split(" ").flatMap(p => ["es/" + p, "en/" + p]));
const SINCE = [0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 18, 22, 27, 33, 40, 50, 65, 90], NK = SINCE.length;
const PAD = .25, K = 14;
// Selection costs and joins.
const W = { key: 1, dur: 1.7, vowelDur: .36, context: 5, mid: .5, spectral: .1, cut: 6, safe: .5, span: .2, speed: 1, mixVowel: 3, mixCons: 1, anchor: .5, reach: 1 };

export class Bank {
  readonly phones: string[];
  readonly index: Map<string, number>;
  readonly alias: Record<string, string>;
  readonly start: NumberArray;
  readonly dur: NumberArray;
  readonly key: NumberArray;
  readonly durTable: NumberArray;
  readonly pitchTable: NumberArray;
  readonly vib: NumberArray;
  private unit: NumberArray;
  private frames: NumberArray;
  private of: number[][];

  constructor(z: Arrays) {
    const numbers = (k: string) => z[k].data as NumberArray;
    this.phones = z.phones.data as string[];
    this.index = new Map(this.phones.map((p, i) => [p, i]));
    this.alias = JSON.parse((z.alias.data as string[])[0]);
    [this.frames, this.unit, this.start, this.dur, this.key] = ["frames", "unit", "start", "dur", "key"].map(numbers);
    [this.durTable, this.pitchTable, this.vib] = ["dur_table", "pitch_table", "vib"].map(numbers);
    this.of = this.phones.map(() => []);
    this.unit.forEach((p, i) => this.of[p].push(i));
  }

  /** Copy a frame in dB to out. */
  private read(frame: number, out: Float32Array, at: number): void {
    for (let i = 0, from = frame * ROW; i < ROW; i++) out[at + i] = this.frames[from + i] / 2 - 110;
  }

  /** Viterbi over half phonemes. Staying in the same recording across a boundary is free. */
  pick(seq: number[], durs: number[], keys: number[]): [number, number][] {
    const layers: { side: number; units: number[]; cost: number[] }[] = [];
    seq.forEach((p, i) => {
      const units = this.of[p], weight = VOWELS.has(this.phones[p]) ? W.vowelDur : W.dur;
      const base = units.map(u => W.key * Math.abs(this.key[u] - keys[i]) + weight * Math.abs(Math.log((this.dur[u] + 2) / (durs[i] + 2))));
      for (const side of [0, 1]) {
        const step = side ? 1 : -1, other = seq[i + step];
        const cost = units.map((u, j) => base[j] + (other !== undefined && this.unit[u + step] !== other ? W.context : 0));
        const top = cost.map((_, j) => j).sort((a, b) => cost[a] - cost[b]).slice(0, K);
        layers.push({ side, units: top.map(j => units[j]), cost: top.map(j => cost[j]) });
      }
    });
    let cost = layers[0].cost;
    const back: number[][] = [];
    for (let l = 1; l < layers.length; l++) {
      const a = layers[l - 1].units, { side, units: b, cost: local } = layers[l], from: number[] = [];
      cost = b.map((v, j) => {
        let best = Infinity;
        a.forEach((u, i) => {
          const join = side ? u === v ? 0 : W.mid + W.spectral * this.distance(u, v) : u + 1 === v ? 0 : W.cut;
          if (cost[i] + join < best) { best = cost[i] + join; from[j] = i; }
        });
        return best + local[j];
      });
      back.push(from);
    }
    const path = [cost.indexOf(Math.min(...cost))];
    for (const from of back.reverse()) path.push(from[path[path.length - 1]]);
    const units = path.reverse().map((j, l) => layers[l].units[j]);
    return seq.map((_, i) => [units[2 * i], units[2 * i + 1]]);
  }

  /** Mean difference in dB between the middles of two recordings. */
  private distance(u: number, v: number): number {
    const a = (this.start[u] + (this.dur[u] >> 1)) * ROW, b = (this.start[v] + (this.dur[v] >> 1)) * ROW;
    let d = 0;
    for (let i = 0; i < NH; i++) d += Math.abs(this.frames[a + i] - this.frames[b + i]);
    return d / 2 / NH;
  }

  /** Write n frames of a phoneme that starts like recording left and ends like recording right. */
  fill(left: number, right: number, n: number, vowel: boolean, stop: boolean, out: Float32Array, at: number): void {
    const la = this.dur[left], lb = this.dur[right];
    if (left === right && !stop && !(vowel && n > la)) {
      for (let i = 0; i < n; i++) this.read(this.start[left] + Math.floor(Math.min((i + .5) * la / n, la - 1)), out, at + i * ROW);
      return;
    }
    // Transitions keep their speed. The held part walks slowly back and forth over the recorded one.
    const walk = (x: number, d: number) => {
      const safe = Math.max(d * W.safe, 1), span = Math.max(d * W.span, 1);
      return x < safe ? x : safe - span + Math.abs((x - safe) * W.speed % (2 * span) - span);
    };
    const A = new Float32Array(n * ROW), B = new Float32Array(n * ROW);
    for (let i = 0; i < n; i++) {
      const t = i + .5;
      const a = clamp(vowel ? walk(t, la) : t * la / n, 0, Math.max(la - 1, 0));
      let b = clamp(vowel ? walk(n - t, lb) : (n - t) * lb / n, 0, Math.max(lb - 1, 0));
      if (stop) b = clamp((1 - W.anchor) * b + W.anchor * (n - t), 0, Math.max(lb - 1, 0));   // the burst keeps its speed, the closure stretches
      this.read(this.start[left] + Math.floor(a), A, i * ROW);
      this.read(this.start[right] + lb - 1 - Math.floor(b), B, i * ROW);
    }
    // Cut in the middle and spread the mismatch over both sides. Long crossfades blur the voice.
    const c = n >> 1, gap = new Float64Array(ROW), reach = Math.max(W.reach * n / 2, 1), half = Math.max(vowel ? W.mixVowel : W.mixCons, .5);
    const r = Math.min(3, c, n - c);
    for (let i = 0; i < ROW; i++) for (let j = 0; j < r; j++) gap[i] += (B[(c + j) * ROW + i] - A[(c - 1 - j) * ROW + i]) / 2 / r;
    for (let i = 0; i < n; i++) {
      const t = i + .5, w = clamp((t - c) / (2 * half) + .5, 0, 1), up = clamp(1 - (c - t) / reach, 0, 1), down = clamp(1 - (t - c) / reach, 0, 1);
      for (let j = 0, k = i * ROW; j < ROW; j++, k++) out[at + k] = (A[k] + gap[j] * up) * (1 - w) + (B[k] - gap[j] * down) * w;
    }
  }
}

/** Frames of each phoneme of a word: a vowel plus the consonants up to the next vowel. The vowel takes what they leave. */
function durations(bank: Bank, word: string[], total: number): number[] {
  if (word.length === 1) return [total];
  const n = bank.phones.length, table = bank.durTable, size = Math.log(Math.max(total, 4) / 40);
  let d = word.map((p, i) => {
    const at = bank.index.get(p)!;
    return i ? Math.exp(table[at] + size * table[n + at] + table[2 * n + bank.index.get(word[i - 1])!] +
      (i === word.length - 1 ? table[3 * n] : 0) + word.length / 4 * table[3 * n + 1] + table[3 * n + 2]) : 0;
  });
  const scale = Math.min(1, total * (word.length < 4 ? .6 : .7) / sum(d));
  d = d.map(x => x * scale);
  const edges = [0];
  for (let i = 1; i < d.length; i++) edges.push(rint(total - sum(d.slice(i))));
  edges.push(total);
  return d.map((_, i) => Math.max(edges[i + 1] - edges[i], 0));
}

interface Plan { origin: number; phones: string[]; durs: number[]; notes: [number, number, number][] }

/** Phonemes, frames and notes of a phrase. Vowels fall on the beat. */
export function plan(bank: Bank, syls: Sung[]): Plan {
  const words = [["SP", ...syls[0][0]], ...syls.map(([, v, after], i) => [v, ...after, ...(syls[i + 1]?.[0] ?? [])]), ["SP"]]
    .map(w => w.map(p => bank.alias[p] ?? p));
  const last = syls[syls.length - 1][3], end = last[last.length - 1][1], origin = syls[0][3][0][0] - PAD - (.05 + .09 * syls[0][0].length);
  const edges = [origin, ...syls.map(s => s[3][0][0]), end, end + PAD].map(t => rint((t - origin) * FPS));
  const durs = words.flatMap((w, i) => durations(bank, w, edges[i + 1] - edges[i]));
  const notes = syls.flatMap(s => s[3].map(([a, b, k]) => [(a - origin) * FPS, (b - origin) * FPS, k] as [number, number, number]));
  return { origin, phones: words.flat(), durs, notes };
}

/** Pitch of every frame, in MIDI keys: the written note plus tables of the time to the nearby note changes, plus vibrato. */
function pitch(bank: Bank, notes: Plan["notes"], voiced: Uint8Array, preset: Preset): Float64Array {
  const T = bank.pitchTable, [rate, depth, delay] = bank.vib;
  const knot = (x: number, table: number) => {
    x = clamp(x, 0, SINCE[NK - 1] - 1e-3);
    let j = 0;
    while (SINCE[j + 1] <= x) j++;
    const a = (x - SINCE[j]) / (SINCE[j + 1] - SINCE[j]);
    return T[table * NK + j] * (1 - a) + T[table * NK + j + 1] * a;
  };
  let i = 0;
  return Float64Array.from(voiced, (v, f) => {
    const t = f + .5;
    while (i + 1 < notes.length && notes[i + 1][0] <= t) i++;
    const key = notes[i][2], since = t - notes[i][0], until = (notes[i + 1]?.[0] ?? notes[i][1]) - t;
    const back = i ? key - notes[i - 1][2] : 0, ahead = i + 1 < notes.length ? notes[i + 1][2] - key : 0;
    const S = (table: number) => knot(since, table), U = (table: number) => knot(until, table);
    const move = S(0) + U(1) + clamp(back, 0, 12) * S(2) + clamp(back, -12, 0) * S(3) + clamp(ahead, 0, 12) * U(4) + clamp(ahead, -12, 0) * U(5) +
      (i ? 0 : S(6)) + (i + 1 < notes.length ? 0 : U(7)) + Math.min(Math.abs(back), 1) * S(8) + Math.min(Math.abs(ahead), 1) * U(9) +
      (1 - v) * T[10 * NK] + T[10 * NK + 1];
    const grow = since + until > delay + 15 ? clamp((since - delay) / 25, 0, 1) * clamp(until / 8, 0, 1) : 0;
    return key + preset.expression * move + depth * preset.vibrato * grow * Math.sin(2 * Math.PI * rate * (since - delay) / FPS);
  });
}

/** Where to read each of the target frequencies in a list of frequencies. */
function lookup(source: ArrayLike<number>, targets: Float64Array): [Uint16Array, Float32Array] {
  const at = new Uint16Array(targets.length), part = new Float32Array(targets.length), n = source.length;
  targets.forEach((x, i) => {
    let j = 1;
    while (j < n - 1 && source[j] < x) j++;
    at[i] = j - 1;
    part[i] = clamp((x - source[j - 1]) / (source[j] - source[j - 1]), 0, 1);
  });
  return [at, part];
}

/** Change the size and color of the voice without touching its pitch. */
function shape(params: Float32Array, preset: Preset): Float32Array {
  const out = new Float32Array(params.length);
  for (const [hz, from, extra] of [[HZ_H, 0, 0], [HZ_N, NH, preset.breath]] as const) {
    const [at, part] = lookup(hz.map(mel), hz.map(f => mel(f / preset.formants)));
    const add = hz.map(f => preset.bright * Math.log2(Math.max(f / 1000, 1)) + extra);
    for (let row = from; row < params.length; row += ROW) for (let i = 0; i < hz.length; i++) {
      const j = row + at[i];
      out[row + i] = params[j] * (1 - part[i]) + params[j + 1] * part[i] + add[i];
    }
  }
  return out;
}

export function controls(bank: Bank, p: Plan, preset: Preset): { params: Float32Array; f0: Float64Array } {
  const keep = p.durs.map((_, i) => i).filter(i => p.durs[i] > 0), phones = keep.map(i => p.phones[i]), durs = keep.map(i => p.durs[i]);
  const total = sum(durs), voiced = new Uint8Array(total), params = new Float32Array(total * ROW);
  const starts: number[] = [];
  let at = 0;
  durs.forEach((d, i) => { starts.push(at); voiced.fill(+VOWELS.has(phones[i]), at, at += d); });
  const semis = pitch(bank, p.notes, voiced, preset);
  const units = bank.pick(phones.map(q => bank.index.get(q)!), durs, durs.map((d, i) => semis[Math.floor(starts[i] + d / 2)]));
  units.forEach(([a, b], i) => bank.fill(a, b, durs[i], VOWELS.has(phones[i]), STOPS.has(phones[i]), params, starts[i] * ROW));
  return { params: shape(params, preset), f0: semis.map(k => 440 * 2 ** ((k - 69) / 12)) };
}

const fft = new FFT(NFFT);

/** Harmonic pulses with minimum phase, plus filtered noise. */
export function synthesize(params: Float32Array, f0: Float64Array, rand: () => number): Float32Array {
  const frames = f0.length, total = frames * HOP, out = new Float32Array(total + 4 * NFFT), re = new Float64Array(NFFT), im = new Float64Array(NFFT);
  const grid = Float64Array.from({ length: BINS }, (_, i) => i * SR / NFFT), [atH, partH] = lookup(HZ_H, grid), [atN, partN] = lookup(HZ_N, grid);
  const LOG = Math.log(10) / 20;
  const level = (row: number, k: number, at: Uint16Array, part: Float32Array) => LOG * (params[row + at[k]] * (1 - part[k]) + params[row + at[k] + 1] * part[k]);
  // Minimum phase response of every frame, through the real cepstrum.
  const logRe = new Float32Array(frames * BINS), logIm = new Float32Array(frames * BINS);
  for (let f = 0; f < frames; f++) {
    im.fill(0);
    for (let k = 0; k < BINS; k++) re[k] = level(f * ROW, k, atH, partH);
    fft.inverseReal(re, im);
    im.fill(0);
    for (let i = 1; i < NFFT / 2; i++) re[i] *= 2;
    re.fill(0, NFFT / 2 + 1);
    fft.run(re, im);
    logRe.set(re.subarray(0, BINS), f * BINS);
    logIm.set(im.subarray(0, BINS), f * BINS);
  }
  // Pulses fall where the phase crosses an integer. A grid of 32 samples is enough to place them.
  const hz = (pos: number) => {
    const x = clamp((pos - HOP / 2) / HOP, 0, frames - 1), j = Math.min(Math.floor(x), frames - 2);
    return f0[j] + (f0[j + 1] - f0[j]) * (x - j);
  };
  let phase = 0;
  for (let g = 0; g < total + 32; g += 32) {
    const step = hz(g) * 32 / SR, next = phase + step;
    for (let n = Math.floor(phase) + 1; g && n <= next && n; n++) {
      const pos = g - 32 + 32 * (n - phase) / step, whole = Math.floor(pos), u = clamp((pos - HOP / 2) / HOP, 0, frames - 1.001);
      const j = Math.floor(u) * BINS, a = u - Math.floor(u), delay = -2 * Math.PI * (pos - whole) / NFFT, gain = SR / hz(pos) / 2;
      for (let k = 0; k < BINS; k++) {
        const size = Math.exp(logRe[j + k] * (1 - a) + logRe[j + BINS + k] * a), angle = logIm[j + k] * (1 - a) + logIm[j + BINS + k] * a + delay * k;
        re[k] = size * Math.cos(angle);
        im[k] = size * Math.sin(angle);
      }
      fft.inverseReal(re, im);
      for (let i = 0; i < NFFT; i++) out[whole + NFFT + i] += re[i] * gain * (i < NFFT - 128 ? 1 : (NFFT - 1 - i) / 127);
    }
    phase = next;
  }
  const window = Float64Array.from({ length: NFFT }, (_, i) => Math.sin(Math.PI * (i + .5) / NFFT));
  for (let f = 0; f < frames; f++) {
    // White noise with a random phase and size in every bin.
    for (let k = 0; k < BINS; k++) {
      const size = Math.exp(level(f * ROW + NH, k, atN, partN)) * Math.sqrt(-NFFT * Math.log(1 - rand())), angle = 2 * Math.PI * rand();
      re[k] = size * Math.cos(angle);
      im[k] = size * Math.sin(angle);
    }
    fft.inverseReal(re, im);
    for (let i = 0, at = NFFT + f * HOP + HOP / 2 - 512; i < NFFT; i++) out[at + i] += re[i] * window[i];
  }
  return out.slice(NFFT, NFFT + total);
}

export function sing(syls: Sung[], seconds: number, preset: Preset, bank: Bank, progress?: (part: number) => void): Float32Array {
  const audio = new Float32Array(Math.round(seconds * SR)), parts = phrases(syls);
  parts.forEach((phrase, i) => {
    const p = plan(bank, phrase), { params, f0 } = controls(bank, p, preset), wav = synthesize(params, f0, random(i)), at = Math.round(p.origin * SR);
    for (let j = Math.max(0, -at); j < wav.length && at + j < audio.length; j++) audio[at + j] += wav[j];
    progress?.((i + 1) / parts.length);
  });
  return audio;
}
