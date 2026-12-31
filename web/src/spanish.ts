/** Spanish syllables with synalepha, stress and phonemes. Same as midi2voice/spanish.py. */
import { fit, type Note, type Syllable } from "./melody.js";

/** Phonemes before the vowel, the vowel, phonemes after it, and the notes. */
export type Sung = [before: string[], vowel: string, after: string[], notes: Note[]];
export type Yeismo = "sh" | "zh" | "y" | "jh";

const UNSTRESSED = new Set(("el la los las lo un una de del al a en con por para sin y e o u que porque si como cuando " +
  "mi tu su mis tus sus me te se le les nos ni pero").split(" "));
const plainVowels = (s: string) => s.replace(/[áéíóú]/g, c => "aeiou"["áéíóú".indexOf(c)]);
const STRONG = "aeoáéó", VOWELS = "aeiouáéíóúü";
const CLUSTERS = new Set([..."pbcgfkt"].flatMap(a => [a + "r", a + "l"]).concat("dr", "ch", "ll", "rr"));

function syllabify(word: string): string[] {
  if (word.includes("-")) return word.split("-").filter(Boolean);
  if (word === "y") return ["y"];
  const n = word.length;
  const vowel = [...word].map((c, i) => {
    const silent = c === "u" && i > 0 && (word[i - 1] === "q" || word[i - 1] === "g" && i + 1 < n && "eiéí".includes(word[i + 1]));
    return VOWELS.includes(c) && !silent || c === "y" && i === n - 1 && i > 0 && VOWELS.includes(word[i - 1]);
  });
  const nuclei: [number, number][] = [];
  for (let i = 0; i < n; i++) {
    if (!vowel[i]) continue;
    const last = nuclei[nuclei.length - 1];
    if (last && last[1] === i) {
      const a = word[i - 1], b = word[i];
      const hiatus = STRONG.includes(a) && STRONG.includes(b) || a === b || "íú".includes(a) && STRONG.includes(b) || "íú".includes(b) && STRONG.includes(a);
      if (!hiatus) { last[1] = i + 1; continue; }
    }
    nuclei.push([i, i + 1]);
  }
  if (!nuclei.length) throw new Error(`Cannot split '${word}' into syllables. Write it as it sounds.`);
  const cuts = [0];
  for (let i = 0; i + 1 < nuclei.length; i++) {
    const start = nuclei[i + 1][0], middle = word.slice(nuclei[i][1], start), bare = middle.replace(/([qg])u$/, "$1");
    cuts.push(start - (middle.length - bare.length) - (!bare ? 0 : CLUSTERS.has(bare.slice(-2)) ? 2 : 1));
  }
  return cuts.map((a, i) => word.slice(a, cuts[i + 1] ?? n));
}

function plain(part: string, initial: boolean): string {
  part = plainVowels(part.replace(/gü(?=[eiéí])/g, "gw").replace(/ü/g, "u"));
  return initial && /^r[aeiou]/.test(part) ? "r" + part : part;
}

function row(line: string): Syllable<string>[] {
  if (/\d/.test(line)) throw new Error(`Write numbers as words: ${line.trim()}`);
  const result: Syllable<string>[] = [];
  let openEnd = false;
  for (const word of line.toLowerCase().match(/[a-záéíóúüñ-]+|_/g) ?? []) {
    if (word === "_") {
      result.push({ token: "_", stress: false, glue: null });
      openEnd = false;
      continue;
    }
    const parts = word.replace(/-/g, "") ? syllabify(word) : [];
    if (!parts.length) continue;
    const letters = word.replace(/-/g, ""), n = parts.length, marked = parts.findIndex(p => /[áéíóú]/.test(p));
    const k = marked >= 0 ? marked : n === 1 || !"aeiouns".includes(letters[letters.length - 1]) ? n - 1 : n - 2;
    parts.forEach((part, i) => {
      const stress = i === k && !UNSTRESSED.has(letters), starts = /^(h?[aeiouáéíóúü]|y$)/.test(part);
      let glue: number | null = null;
      if (starts && i === 0 && openEnd) {
        const last = result[result.length - 1], same = plainVowels(part.replace(/^h+/, "")[0]) === last.token[last.token.length - 1];
        glue = .4 * +(stress && last.stress) + .2 * +stress - .1 * +same;
      } else if (starts && i && VOWELS.includes(parts[i - 1][parts[i - 1].length - 1])) glue = 2;
      result.push({ token: plain(part, i === 0), stress, glue });
    });
    openEnd = (VOWELS + "y").includes(word[word.length - 1]);
  }
  return result;
}

function join(a: string, b: string): string {
  const vowel = (s: string) => s === "y" ? "i" : s.replace(/y$/, "i");
  return vowel(a) + vowel(b).replace(/^h+/, "");
}

const DIGRAPHS: [string, string[]][] = [["ch", ["ch"]], ["ll", ["LL"]], ["rr", ["rr"]], ["qu", ["k"]], ["gu", ["g"]], ["ñ", ["nJ"]], ["x", ["k", "s"]]];
const SINGLE: Record<string, string> = { b: "b", v: "b", d: "d", f: "f", g: "g", j: "x", k: "k", l: "l", m: "m", n: "n", p: "p", r: "r", s: "s", t: "t", z: "s", w: "w", y: "LL", q: "k" };

function consonants(text: string, vowel: string): string[] {
  const out: string[] = [];
  for (let i = 0; i < text.length;) {
    const pair = DIGRAPHS.find(([g]) => text.startsWith(g, i));
    if (pair) {
      out.push(...pair[1]);
      i += pair[0].length;
      continue;
    }
    const c = text[i], following = text[i + 1] ?? vowel, soft = following === "e" || following === "i";
    if (c === "c") out.push(soft ? "s" : "k");
    else if (c === "g" && soft) out.push("x");
    else if (c !== "h") out.push(SINGLE[c]);
    i++;
  }
  return out;
}

function split(syl: string): [string[], string, string[]] {
  if (syl === "y") syl = "i";
  const m = /^((?:qu|gu(?=[ei])|[^aeiou])*)([aeiou]+)([^aeiou]*)$/.exec(syl);
  if (!m) throw new Error(`Cannot pronounce syllable '${syl}'`);
  let [, onset, nucleus, coda] = m;
  if (coda === "y") { nucleus += "i"; coda = ""; }
  nucleus = nucleus.replace(/(.)\1+/g, "$1");
  const openness = [...nucleus].map(v => ({ a: 2, e: 1, o: 1 } as Record<string, number>)[v] ?? 0), top = Math.max(...openness);
  const k = top ? openness.indexOf(top) : nucleus.length - 1;
  const glide: Record<string, string> = { i: "y", e: "y", u: "w", o: "w" }, off: Record<string, string> = { i: "I", u: "U" };
  return [[...consonants(onset, nucleus[0]), ...[...nucleus.slice(0, k)].map(v => glide[v])], nucleus[k],
    [...[...nucleus.slice(k + 1)].map(v => off[v] ?? v), ...consonants(coda, "")]];
}

export function phonetize(lines: string[], notes: Note[], yeismo: Yeismo = "sh"): Sung[] {
  let last: string | null = null, end: number | null = null;
  const es = (p: string) => "es/" + p;
  return fit(lines.map(row), notes, join).map(({ token, notes }) => {
    let [before, vowel, after] = split(token);
    if (end === null || notes[0][0] - end > .05) last = null;
    if (before.length) {
      const c = before[0];
      if (c === "r" && (last === null || "nls".includes(last))) before[0] = "rr";
      if ("bdg".includes(c) && last !== null && last !== "m" && last !== "n" && !(c === "d" && last === "l")) before[0] = c.toUpperCase();
      before = before.map(p => p === "LL" ? yeismo : p);
    }
    last = after[after.length - 1] ?? vowel;
    end = notes[notes.length - 1][1];
    return [before.map(es), es(vowel), after.map(es), notes];
  });
}
