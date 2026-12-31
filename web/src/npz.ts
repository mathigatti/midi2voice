/** Read the .npz files that numpy writes: a zip of arrays. */
export type NumberArray = Uint8Array | Uint16Array | Int16Array | Int32Array | Float32Array;
export type Arrays = Record<string, { data: NumberArray | string[]; shape: number[] }>;

export async function inflate(data: Uint8Array, format: "gzip" | "deflate-raw"): Promise<Uint8Array> {
  const stream = new Blob([data as BlobPart]).stream().pipeThrough(new DecompressionStream(format as CompressionFormat));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

const half = (h: number) => {
  const sign = h & 0x8000 ? -1 : 1, e = h >> 10 & 31, m = h & 1023;
  return sign * (e ? e === 31 ? NaN : 2 ** (e - 15) * (1 + m / 1024) : 2 ** -14 * m / 1024);
};

function parse(file: Uint8Array): Arrays[string] {
  const view = new DataView(file.buffer, file.byteOffset, file.byteLength), long = file[6] > 1;
  const size = long ? view.getUint32(8, true) : view.getUint16(8, true), at = (long ? 12 : 10) + size;
  const header = new TextDecoder("latin1").decode(file.subarray(at - size, at));
  const type = /'descr': '[<|]?(\w+)'/.exec(header)![1], shape = (/'shape': \(([^)]*)\)/.exec(header)![1].match(/\d+/g) ?? []).map(Number);
  const count = shape.reduce((a, b) => a * b, 1), body = file.slice(at);
  if (type[0] === "U") {
    const width = Number(type.slice(1)), codes = new Uint32Array(body.buffer);
    return { shape, data: Array.from({ length: count }, (_, i) => String.fromCodePoint(...Array.from(codes.subarray(i * width, (i + 1) * width)).filter(Boolean))) };
  }
  if (type === "f2") return { shape, data: Float32Array.from(new Uint16Array(body.buffer), half) };
  const kinds = { u1: Uint8Array, u2: Uint16Array, i2: Int16Array, i4: Int32Array, f4: Float32Array };
  return { shape, data: new kinds[type as keyof typeof kinds](body.buffer) };
}

export async function readNpz(buffer: ArrayBuffer): Promise<Arrays> {
  const bytes = new Uint8Array(buffer), view = new DataView(buffer), arrays: Arrays = {};
  let end = bytes.length - 22;
  while (end >= 0 && view.getUint32(end, true) !== 0x06054b50) end--;
  if (end < 0) throw new Error("The voice file is corrupt or incomplete");
  let at = view.getUint32(end + 16, true);
  for (let n = view.getUint16(end + 10, true); n; n--) {
    const method = view.getUint16(at + 10, true), packed = view.getUint32(at + 20, true), name = view.getUint16(at + 28, true);
    const local = view.getUint32(at + 42, true), start = local + 30 + view.getUint16(local + 26, true) + view.getUint16(local + 28, true);
    const key = new TextDecoder().decode(bytes.subarray(at + 46, at + 46 + name)).replace(/\.npy$/, ""), data = bytes.subarray(start, start + packed);
    arrays[key] = parse(method ? await inflate(data, "deflate-raw") : data);
    at += 46 + name + view.getUint16(at + 30, true) + view.getUint16(at + 32, true);
  }
  return arrays;
}
