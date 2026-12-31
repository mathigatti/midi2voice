import type { Options, Progress, Song } from "./core.js";

export { render } from "./core.js";
export type { Language, Options, Progress, Song, VoiceName } from "./core.js";
export type { Yeismo } from "./spanish.js";

const VOICES = "https://cdn.jsdelivr.net/npm/midi2voice@0.1/voices/";
let worker: Worker | undefined, last = 0;

function start(): Worker {
  const url = new URL("./worker.js", import.meta.url);
  if (url.origin === location.origin) return new Worker(new URL("./worker.js", import.meta.url), { type: "module" });
  // Browsers refuse workers from another site, such as a CDN, but let a local one import them.
  return new Worker(URL.createObjectURL(new Blob([`import ${JSON.stringify(url.href)};`], { type: "text/javascript" })), { type: "module" });
}

/** Sing in a Web Worker, so that the page stays responsive. */
export function sing(options: Options, progress?: Progress): Promise<Song> {
  worker ??= start();
  const id = ++last, target = worker, voices = new URL(options.voices ?? VOICES, document.baseURI).href;
  return new Promise((resolve, reject) => {
    const listen = ({ data }: MessageEvent) => {
      if (data.id !== id) return;
      if (data.stage) return progress?.(data.stage, data.part);
      target.removeEventListener("message", listen);
      if (data.song) resolve(data.song);
      else reject(new Error(data.error));
    };
    target.addEventListener("message", listen);
    target.addEventListener("error", e => reject(new Error(e.message || "The worker could not start")), { once: true });
    target.postMessage({ id, options: { ...options, voices } });
  });
}

/** A 16 bit WAV file. */
export function toWav({ audio, sampleRate }: Song): Blob {
  const view = new DataView(new ArrayBuffer(44 + audio.length * 2));
  const text = (at: number, s: string) => [...s].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
  text(0, "RIFF"); view.setUint32(4, 36 + audio.length * 2, true); text(8, "WAVEfmt "); view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); view.setUint16(22, 1, true); view.setUint32(24, sampleRate, true); view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true); view.setUint16(34, 16, true); text(36, "data"); view.setUint32(40, audio.length * 2, true);
  audio.forEach((x, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, x)) * 32767, true));
  return new Blob([view.buffer], { type: "audio/wav" });
}
