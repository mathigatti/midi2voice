/** Read a monophonic MIDI and fit lines of syllables to its notes. Same as midi2voice/melody.py. */
export type Note = [start: number, end: number, key: number];

export interface Syllable<T> {
  token: T | "_";
  stress: boolean;
  /** Cost of singing this syllable together with the previous one, null if impossible. */
  glue: number | null;
}

interface Message { time: number; type: "on" | "off" | "tempo" | "end"; channel: number; note: number; velocity: number; tempo: number }

function parseMidi(data: Uint8Array): { ticks: number; messages: Message[] } {
  const view = new DataView(data.buffer, data.byteOffset, data.byteLength);
  if (data.length < 14 || view.getUint32(0) !== 0x4d546864) throw new Error("This is not a MIDI file");
  const ticks = view.getUint16(12);
  if (!ticks || ticks & 0x8000) throw new Error("This MIDI uses an unsupported time format");
  const messages: Message[] = [];
  let at = 8 + view.getUint32(4);
  while (at + 8 <= data.length) {
    const track = view.getUint32(at) === 0x4d54726b, end = Math.min(at + 8 + view.getUint32(at + 4), data.length);
    let p = at + 8, time = 0, status = 0;
    const number = () => {
      let n = 0, b;
      do { b = data[p++]; n = n * 128 + (b & 127); } while (b & 128 && p < end);
      return n;
    };
    while (track && p < end) {
      time += number();
      if (data[p] & 128) status = data[p++];
      const message = { time, type: "end" as Message["type"], channel: status & 15, note: 0, velocity: 0, tempo: 0 };
      if (status === 0xff) {
        const kind = data[p++], size = number();
        if (kind === 0x51) messages.push({ ...message, type: "tempo", tempo: data[p] << 16 | data[p + 1] << 8 | data[p + 2] });
        else if (kind === 0x2f) messages.push(message);
        p += size;
      } else if (status >= 0xf0) p += number();
      else {
        const kind = status >> 4;
        if (kind === 8 || kind === 9) messages.push({ ...message, type: kind === 9 ? "on" : "off", note: data[p], velocity: data[p + 1] });
        p += kind === 12 || kind === 13 ? 1 : 2;
      }
    }
    at = end;
  }
  return { ticks, messages: messages.sort((a, b) => a.time - b.time) };
}

/** Notes in seconds, and the length of the MIDI. */
export function melody(data: Uint8Array, bpm?: number): { notes: Note[]; seconds: number } {
  const { ticks, messages } = parseMidi(data);
  let tempo = 60e6 / (bpm || 120), now = 0, tick = 0;
  const found: Note[] = [], active = new Map<number, number>();
  for (const m of messages) {
    now += (m.time - tick) * tempo * 1e-6 / ticks;
    tick = m.time;
    if (m.type === "tempo" && !bpm) tempo = m.tempo;
    if (m.type !== "on" && m.type !== "off" || m.channel === 9) continue;
    const id = m.channel * 128 + m.note, start = active.get(id);
    if (start !== undefined) {
      active.delete(id);
      found.push([start, now, m.note]);
    }
    if (m.type === "on" && m.velocity) active.set(id, now);
  }
  for (const [id, start] of active) found.push([start, now, id % 128]);
  const notes = singleVoice(found.filter(n => n[1] > n[0]).sort((a, b) => a[0] - b[0] || b[2] - a[2]));
  if (!notes.length) throw new Error("The MIDI has no notes");
  return { notes, seconds: now };
}

/** Cut overlapping notes and keep the highest note of each chord. */
function singleVoice(found: Note[]): Note[] {
  const notes: Note[] = [];
  let overlap = false;
  for (const [start, end, key] of found) {
    if (notes.length && start < notes[notes.length - 1][1]) {
      const [a, b, last] = notes[notes.length - 1];
      overlap ||= b - start > .1;
      if (start - a < .03) {
        if (key > last) notes[notes.length - 1] = [a, end, key];
        continue;
      }
      notes[notes.length - 1] = [a, start, last];
    }
    notes.push([start, end, key]);
  }
  if (overlap) console.warn("The MIDI has overlapping notes. Use one that contains only the vocal melody.");
  return notes;
}

/** How many notes each syllable takes. Long notes go to stressed syllables; ties extend the end of a stressed word. */
function spread(stress: boolean[], phrase: Note[]): number[] {
  const n = stress.length, m = phrase.length;
  type Best = { score: number; counts: number[] };
  const best = new Map<number, Best>([[n * (m + 1) + m, { score: 0, counts: [] }]]);
  const larger = (a: Best, b: Best) => {
    if (a.score !== b.score) return a.score > b.score;
    for (let i = 0; i < a.counts.length; i++) if (a.counts[i] !== b.counts[i]) return a.counts[i] > b.counts[i];
    return false;
  };
  for (let i = n - 1; i >= 0; i--) for (let j = i; j <= m - (n - i); j++) {
    const length = phrase[j][1] - phrase[j][0], bonus = i && stress[i - 1] ? .03 : stress[i] ? .02 : 0;
    let top: Best | undefined;
    for (let k = j + 1; k <= m; k++) {
      const rest = best.get((i + 1) * (m + 1) + k);
      if (!rest) continue;
      const option = { score: rest.score + bonus * (k - j - 1), counts: [k - j, ...rest.counts] };
      if (!top || larger(option, top)) top = option;
    }
    best.set(i * (m + 1) + j, { score: top!.score + length * (stress[i] ? 1 : -.5), counts: top!.counts });
  }
  return best.get(0)!.counts;
}

/** Choose which notes belong to each line, preferring rests and long notes as limits. */
function splitLines(rows: Syllable<unknown>[][], notes: Note[]): number[] {
  const limit = (j: number) => {
    if (j === notes.length) return 0;
    const [start, end] = notes[j - 1];
    return (notes[j][0] - end > .12 ? -3 : 0) - Math.min(2, (end - start) * 3);
  };
  const least = (row: Syllable<unknown>[]) => row.filter(s => s.glue === null).length;
  let best = new Map([[0, { cost: 0, cuts: [0] }]]);
  for (const row of rows) {
    const most = row.length, usual = row.filter(s => s.glue === null || s.glue >= 1).length;
    const step: typeof best = new Map();
    for (const [a, { cost, cuts }] of best) for (let b = a + least(row); b <= notes.length; b++) {
      const k = b - a;
      if (!k) continue;
      const c = cost + limit(b) + (k > most ? .5 * (k - most) : .15 * Math.abs(k - usual));
      const old = step.get(b);
      if (!old || c < old.cost) step.set(b, { cost: c, cuts: [...cuts, b] });
    }
    best = step;
  }
  const end = best.get(notes.length);
  if (!end) throw new Error(`The lyrics need at least ${rows.reduce((n, r) => n + least(r), 0)} notes and the melody has ${notes.length}`);
  return end.cuts;
}

/** The notes of every sung syllable. */
export function fit<T>(lines: Syllable<T>[][], notes: Note[], join?: (a: T, b: T) => T): { token: T; notes: Note[] }[] {
  const rows = lines.filter(r => r.length);
  if (!rows.length) throw new Error("Empty lyrics");
  const cuts = splitLines(rows, notes), groups: { token: T; notes: Note[] }[] = [];
  rows.forEach((row, r) => {
    const a = cuts[r], b = cuts[r + 1], extra = Math.max(0, row.length - (b - a));
    const glued = new Set(row.map((_, i) => i).filter(i => row[i].glue !== null).sort((x, y) => row[x].glue! - row[y].glue!).slice(0, extra));
    const line: Syllable<T>[] = [];
    row.forEach((s, i) => {
      const last = line[line.length - 1];
      if (glued.has(i)) line[line.length - 1] = { token: join!(last.token as T, s.token as T), stress: last.stress || s.stress, glue: null };
      else line.push(s);
    });
    if (line[0].token === "_") throw new Error("A line cannot start with '_'");
    let at = a;
    spread(line.map(s => s.stress), notes.slice(a, b)).forEach((count, i) => {
      const mine = notes.slice(at, at + count);
      if (line[i].token === "_") groups[groups.length - 1].notes.push(...mine);
      else groups.push({ token: line[i].token as T, notes: mine });
      at += count;
    });
  });
  return groups;
}
