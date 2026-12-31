// Build the demo site: node site.mjs VOICES_FOLDER OUTPUT_FOLDER
import { cpSync, mkdirSync } from "node:fs";

const [voices, out] = process.argv.slice(2), here = p => new URL(p, import.meta.url).pathname;
mkdirSync(`${out}/songs`, { recursive: true });
cpSync(here("demo/"), out, { recursive: true });
cpSync(here("dist/"), `${out}/midi2voice`, { recursive: true });
cpSync(voices, `${out}/voices`, { recursive: true });
for (const f of ["la_cucaracha", "twinkle"]) for (const e of ["mid", "txt"]) cpSync(here(`../inputs/${f}.${e}`), `${out}/songs/${f}.${e}`);
