/** The whole path from a MIDI and its lyrics to audio. Runs in the worker, or anywhere. */
import { parseDictionary, phonetize as english, type Dictionary } from "./english.js";
import { Bank, sing as lite } from "./lite.js";
import { melody } from "./melody.js";
import { scream } from "./metal.js";
import { readNpz, type Arrays } from "./npz.js";
import { SR, octaves, type Preset } from "./song.js";
import { phonetize as spanish, type Yeismo } from "./spanish.js";

export type Language = "english" | "spanish";
export type VoiceName = "female" | "male" | "idol" | "metal";

export interface Options {
  /** The file, with only the vocal melody. */
  midi: ArrayBuffer | Uint8Array;
  /** One verse per line. */
  lyrics: string;
  lang?: Language;
  voice?: VoiceName;
  /** BPM. By default, the tempo of the MIDI. */
  tempo?: number;
  /** Half tones. */
  pitch?: number;
  /** How to sing the Spanish y and ll: sh is rioplatense, y is neutral. */
  yeismo?: Yeismo;
  /** Folder with the voice files and cmudict.txt. By default, the ones of this package on jsDelivr. */
  voices?: string;
}

export interface Song { audio: Float32Array; sampleRate: number }
export type Progress = (stage: "download" | "sing", part: number) => void;

const VOICES: Record<VoiceName, Preset> = {
  female: { formants: 1, expression: 1, vibrato: 1, breath: 0, bright: 0 },
  male: { center: 55, formants: .78, expression: 1, vibrato: 1, breath: 0, bright: 2.5 },
  idol: { center: 70, formants: 1.14, expression: .5, vibrato: .6, breath: -2, bright: 1.5 },
  metal: { formants: 1, expression: 1, vibrato: 1, breath: 0, bright: 0 },
};

const cache = new Map<string, Promise<unknown>>();

async function download(url: string, progress?: Progress): Promise<ArrayBuffer> {
  const response = await fetch(url);
  if (!response.ok || !response.body) throw new Error(`Could not download ${url} (${response.status})`);
  const total = Number(response.headers.get("content-length")), chunks: Uint8Array[] = [];
  let done = 0;
  for (const reader = response.body.getReader(); ;) {
    const { value } = await reader.read();
    if (!value) break;
    chunks.push(value);
    done += value.length;
    if (total) progress?.("download", Math.min(done / total, 1));
  }
  return new Blob(chunks as BlobPart[]).arrayBuffer();
}

function once<T>(url: string, use: (data: ArrayBuffer) => T | Promise<T>, progress?: Progress): Promise<T> {
  let found = cache.get(url) as Promise<T> | undefined;
  if (!found) {
    found = download(url, progress).then(use);
    found.catch(() => cache.delete(url));
    cache.set(url, found);
  }
  return found;
}

export async function render(options: Options, progress?: Progress): Promise<Song> {
  const { midi, lyrics, lang = "english", voice = "female", tempo, pitch = 0, yeismo, voices = "./" } = options;
  const preset = VOICES[voice], folder = voices.replace(/\/?$/, "/");
  if (!preset) throw new Error(`Unknown voice '${voice}'`);
  if (lang !== "english" && lang !== "spanish") throw new Error(`Cannot sing in ${lang}`);
  if (tempo !== undefined && !(tempo > 0)) throw new Error("Tempo must be positive");
  const { notes, seconds } = melody(new Uint8Array(midi as ArrayBuffer), tempo), shift = pitch + octaves(notes, preset.center);
  const moved = notes.map(([a, b, k]) => [a, b, k + shift] as [number, number, number]), lines = lyrics.split(/\r?\n/);
  const words: Dictionary | null = lang === "english" ? await once(folder + "cmudict.txt", b => parseDictionary(new TextDecoder().decode(b))) : null;
  const syls = words ? english(lines, moved, words) : spanish(lines, moved, yeismo);
  let audio: Float32Array;
  if (voice === "metal") audio = scream(syls, seconds, await once<Arrays>(folder + "metal.npz", readNpz, progress));
  else {
    const bank = await once(`${folder}${lang}.npz`, async b => new Bank(await readNpz(b)), progress);
    audio = lite(syls, seconds, preset, bank, part => progress?.("sing", part));
  }
  let peak = 0;
  for (const x of audio) peak = Math.max(peak, Math.abs(x));
  if (!(peak > 0 && peak < Infinity)) throw new Error("No usable audio");
  return { audio: audio.map(x => x * .92 / peak), sampleRate: SR };
}
