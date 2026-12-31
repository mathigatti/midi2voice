/** What every voice shares. Same as midi2voice/song.py. */
import type { Note } from "./melody.js";
import type { Sung } from "./spanish.js";

export const SR = 44100;

export interface Preset {
  /** Move the melody by octaves to be near this MIDI key. */
  center?: number;
  /** Size of the voice, below 1 is bigger. */
  formants: number;
  /** How much the pitch leaves the written notes. */
  expression: number;
  vibrato: number;
  /** dB of noise. */
  breath: number;
  /** dB per octave above 1 kHz. */
  bright: number;
}

/** Round halves to even, as Python does. */
export const rint = (x: number) => {
  const r = Math.round(x);
  return Math.abs(x % 1) === .5 && r % 2 ? r - 1 : r;
};
export const clamp = (x: number, lo: number, hi: number) => x < lo ? lo : x > hi ? hi : x;
export const sum = (x: ArrayLike<number>) => { let s = 0; for (let i = 0; i < x.length; i++) s += x[i]; return s; };

/** Split where the melody rests. */
export function phrases(syls: Sung[]): Sung[][] {
  const out: Sung[][] = [];
  let end = -Infinity;
  for (const s of syls) {
    if (s[3][0][0] - end > .05) out.push([]);
    out[out.length - 1].push(s);
    end = s[3][s[3].length - 1][1];
  }
  return out;
}

/** Half tones that bring the melody near the center of a voice without changing its key. */
export function octaves(notes: Note[], center?: number): number {
  const keys = notes.map(n => n[2]).sort((a, b) => a - b), n = keys.length;
  return center ? 12 * rint((center - (keys[n - 1 >> 1] + keys[n >> 1]) / 2) / 12) : 0;
}

/** Small seeded generator, so that a song always sounds the same. */
export function random(seed: number): () => number {
  return () => {
    seed = seed + 0x6d2b79f5 | 0;
    let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
}
