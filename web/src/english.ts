/** English syllables and phonemes from CMUdict. Same as midi2voice/english.py. */
import { fit, type Note, type Syllable } from "./melody.js";
import type { Sung } from "./spanish.js";

const UNSTRESSED = new Set(("a an the to of in on at for from by and or but as is are was were be am i you he she it we they " +
  "my your his her its our their me him us them that this so if do does can will").split(" "));
const ONSETS = new Set(("P L|P R|P Y|B L|B R|B Y|T R|T W|D R|D W|K L|K R|K W|K Y|G L|G R|G W|F L|F R|F Y|TH R|TH W|SH R|HH Y|M Y|" +
  "V Y|S P|S T|S K|S M|S N|S L|S W|S F|S P L|S P R|S P Y|S T R|S K R|S K W|S K Y").split("|"));

// Rough spelling rules for words missing from the dictionary, longest first.
const SPELLING = new Map<string, string>();
const rules = (letters: string[], sounds: string) => sounds.split(",").forEach((s, i) => SPELLING.set(letters[i], s));
rules("tch oah igh ch sh th ph wh ck ng qu ee ea oo ou ow oa ai ay ei ey oi oy au aw er ir ur ie ah oh uh".split(" "),
  "CH,OW,AY,CH,SH,TH,F,W,K,NG,K W,IY,IY,UW,AW,OW,OW,EY,EY,EY,IY,OY,OY,AO,AO,ER,ER,ER,IY,AA,OW,AH");
rules([..."abcdefghijklmnopqrstuvwxyz"], "AE,B,K,D,EH,F,G,HH,IH,JH,K,L,M,N,AA,P,K,R,S,T,AH,V,W,K S,IY,Z");

export type Dictionary = Map<string, string>;

/** Lines like "hello HH AH0 L OW1". */
export function parseDictionary(text: string): Dictionary {
  const words: Dictionary = new Map();
  for (const line of text.split("\n")) {
    const cut = line.indexOf(" ");
    if (cut > 0) words.set(line.slice(0, cut), line.slice(cut + 1));
  }
  return words;
}

function guess(word: string): string[] {
  let letters = word.replace(/'/g, "").replace(/(.)\1{2,}/g, "$1$1");
  letters = /^(.*[aeiouy].*[^aeiouy])e$/.exec(letters)?.[1] ?? letters;
  const phones: string[] = [];
  for (let i = 0; i < letters.length;) {
    const size = [3, 2, 1].find(n => i + n <= letters.length && SPELLING.has(letters.slice(i, i + n)))!;
    let found = SPELLING.get(letters.slice(i, i + size))!.split(" ");
    if (letters[i] === "y" && i === 0) found = ["Y"];
    if (size === 1 && found.length === 1 && found[0] === phones[phones.length - 1]) found = [];
    phones.push(...found);
    i += size;
  }
  const first = phones.findIndex(p => "AEIOU".includes(p[0]));
  if (first < 0) throw new Error(`Cannot pronounce '${word}'. Respell it with known words.`);
  return phones.map((p, i) => "AEIOU".includes(p[0]) ? p + (i === first ? "1" : "2") : p);
}

function pronounce(word: string, words: Dictionary): string[] {
  const get = (w: string) => words.get(w)?.split(" ");
  const found = get(word);
  if (found) return found;
  const full = word.endsWith("in'") ? get(word.slice(0, -1) + "g") : undefined;
  if (full) return [...full.slice(0, -1), "N"];
  const bare = word.replace(/^'+|'+$/g, ""), known = get(bare);
  if (known) return known;
  const phones = guess(bare);
  console.warn(`'${bare}' is not in the English dictionary, singing it as ${phones.join(" ")}`);
  return phones;
}

function names(phones: string[]): string[] {
  const out: string[] = [];
  for (const p of phones) {
    const last = out[out.length - 1];
    if (p === "R" && (last === "en/t" || last === "en/d")) out[out.length - 1] += "r";
    else out.push(p === "HH" ? "hh" : p === "AH0" ? "en/ax" : "en/" + p.replace(/\d/g, "").toLowerCase());
  }
  return out;
}

type Token = [string[], string, string[]];

function row(line: string, words: Dictionary): Syllable<Token>[] {
  if (/\d/.test(line)) throw new Error(`Write numbers as words: ${line.trim()}`);
  const result: Syllable<Token>[] = [];
  for (const word of line.toLowerCase().replace(/’/g, "'").match(/[a-z']+|_/g) ?? []) {
    if (word === "_") result.push({ token: "_", stress: false, glue: null });
    if (!/[a-z]/.test(word)) continue;
    const phones = pronounce(word, words), nuclei = phones.flatMap((p, i) => /\d$/.test(p) ? [i] : []), starts = [0];
    for (let i = 0; i + 1 < nuclei.length; i++) {
      const a = nuclei[i], b = nuclei[i + 1];
      let cut = b;
      while (cut > a + 1 && (cut === b && phones[cut - 1] !== "NG" || ONSETS.has(phones.slice(cut - 1, b).join(" ")))) cut--;
      starts.push(cut);
    }
    nuclei.forEach((v, i) => result.push({
      token: [names(phones.slice(starts[i], v)), names([phones[v]])[0], names(phones.slice(v + 1, starts[i + 1] ?? phones.length))],
      stress: phones[v].endsWith("1") && !UNSTRESSED.has(word), glue: null,
    }));
  }
  return result;
}

export function phonetize(lines: string[], notes: Note[], words: Dictionary): Sung[] {
  return fit(lines.map(l => row(l, words)), notes).map(({ token: [before, vowel, after], notes }) => [before, vowel, after, notes]);
}
