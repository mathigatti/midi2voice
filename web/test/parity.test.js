// Compares with the Python version. VOICES is a folder with the voice files.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { parseDictionary, phonetize as english } from "../dist/english.js";
import { Bank, controls, plan, synthesize } from "../dist/lite.js";
import { melody } from "../dist/melody.js";
import { readNpz } from "../dist/npz.js";
import { phrases, random } from "../dist/song.js";
import { phonetize as spanish } from "../dist/spanish.js";

const voices = process.env.VOICES, plain = { formants: 1, expression: 1, vibrato: 1, breath: 0, bright: 0 };
const load = path => { const b = readFileSync(path); return b.buffer.slice(b.byteOffset, b.byteOffset + b.length); };
const reference = JSON.parse(readFileSync(process.env.REFERENCE ?? new URL("reference.json", import.meta.url)));

for (const [name, want] of Object.entries(reference)) test(name, { skip: !voices && "set VOICES" }, async () => {
  const input = ext => new URL(`../../inputs/${name}.${ext}`, import.meta.url);
  const { notes, seconds } = melody(readFileSync(input("mid"))), lines = readFileSync(input("txt"), "utf8").split("\n");
  assert.ok(Math.abs(seconds - want.seconds) < 1e-6);
  const syls = want.lang === "english" ? english(lines, notes, parseDictionary(readFileSync(`${voices}/cmudict.txt`, "utf8"))) : spanish(lines, notes);
  assert.deepEqual(syls.map(([b, v, a, n]) => [b, v, a, n.length]), want.syllables);
  const bank = new Bank(await readNpz(load(`${voices}/${want.lang}.npz`)));
  let same = 0, all = 0;
  phrases(syls).forEach((phrase, i) => {
    const p = plan(bank, phrase), w = want.phrases[i];
    assert.deepEqual(p.phones, w.phones);
    assert.deepEqual(p.durs, w.durs);
    const { params, f0 } = controls(bank, p, plain);
    w.f0.forEach((hz, j) => assert.ok(Math.abs(f0[j * 25] - hz) < .05, `pitch ${f0[j * 25]} ${hz}`));
    w.params.forEach((row, j) => row.forEach((x, k) => { all++; same += Math.abs(params[j * 40 * 112 + k * 16] - x) < .2; }));
  });
  // Ties between equally good recordings may be solved in another order.
  assert.ok(same / all > .97, `only ${(100 * same / all).toFixed(1)}% of the sound is equal`);
});

test("a steady vowel has the pitch and level that were asked", () => {
  const frames = 60, params = new Float32Array(frames * 112).fill(-110);
  for (let f = 0; f < frames; f++) params.fill(-20, f * 112, f * 112 + 80);
  const x = synthesize(params, new Float64Array(frames).fill(220.5), random(0)), at = 12000, period = 200;
  let error = 0, power = 0;
  for (let i = at; i < at + 4000; i++) { error += (x[i] - x[i + period]) ** 2; power += x[i] ** 2; }
  assert.ok(error / power < 1e-3, String(error / power));
  const harmonics = 22050 / 220.5;   // each one has amplitude .1
  assert.ok(Math.abs(10 * Math.log10(power / 4000 / (harmonics * .1 ** 2 / 2))) < 1.5);
});
