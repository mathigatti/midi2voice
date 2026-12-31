/** In place complex FFT of a power of two. */
export class FFT {
  private cos: Float64Array;
  private sin: Float64Array;
  private order: Uint32Array;

  constructor(readonly size: number) {
    this.cos = Float64Array.from({ length: size / 2 }, (_, i) => Math.cos(2 * Math.PI * i / size));
    this.sin = Float64Array.from({ length: size / 2 }, (_, i) => -Math.sin(2 * Math.PI * i / size));
    this.order = new Uint32Array(size);
    for (let i = 1; i < size; i++) this.order[i] = this.order[i >> 1] >> 1 | (i & 1 ? size >> 1 : 0);
  }

  run(re: Float64Array, im: Float64Array): void {
    const { size, cos, sin, order } = this;
    for (let i = 0; i < size; i++) {
      const j = order[i];
      if (j > i) {
        let t = re[i]; re[i] = re[j]; re[j] = t;
        t = im[i]; im[i] = im[j]; im[j] = t;
      }
    }
    for (let half = 1, step = size >> 1; half < size; half *= 2, step >>= 1) {
      for (let a = 0; a < size; a += 2 * half) for (let k = 0; k < half; k++) {
        const c = cos[k * step], s = sin[k * step], i = a + k, j = i + half;
        const x = re[j] * c - im[j] * s, y = re[j] * s + im[j] * c;
        re[j] = re[i] - x; im[j] = im[i] - y;
        re[i] += x; im[i] += y;
      }
    }
  }

  /** Real signal from its size/2+1 first bins, which stay in re and im. The result is left in re. */
  inverseReal(re: Float64Array, im: Float64Array): void {
    const n = this.size;
    im[0] = im[n / 2] = 0;
    for (let i = 1; i < n / 2; i++) { re[n - i] = re[i]; im[n - i] = im[i]; im[i] = -im[i]; }
    this.run(re, im);
    for (let i = 0; i < n; i++) re[i] /= n;
  }
}
