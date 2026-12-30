"""Sing with recorded pieces instead of neural networks, using only numpy.

Pieces are chosen with Viterbi over half phonemes, timing and pitch come from regression tables,
and a harmonic plus noise vocoder makes the sound. tools/lite_bank has the code that builds the banks.
"""
import json

import numpy as np

from .song import SR, add, phrases
from .voices import Preset, find_bank

HOP, NFFT = 512, 1024
FPS = SR/HOP
NH, NN = 80, 32  # bands of the harmonic and the noise envelopes, in dB
mel = lambda f: np.log1p(np.asarray(f) / 700)
HZ_H = 700*np.expm1(np.linspace(mel(60), mel(17000), NH))
HZ_N = 700*np.expm1(np.linspace(mel(60), mel(17000), NN))
VOWELS = {"es/"+v for v in "aeiou"} | {"en/"+v for v in "aa ae ah ao ax aw ay eh er ey ih iy ow oy uh uw".split()}
SINCE = np.array([0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 18, 22, 27, 33, 40, 50, 65, 90])  # frames, piecewise linear knots
NK = len(SINCE)


def knots(x):
    """Weights of the two nearest knots for each distance."""
    x = np.clip(x, 0, SINCE[-1]-1e-3)
    j = np.searchsorted(SINCE, x, side="right")-1
    a = (x-SINCE[j])/(SINCE[j+1]-SINCE[j])
    out = np.zeros((len(x), NK), np.float32)
    r = np.arange(len(x))
    out[r, j], out[r, j+1] = 1-a, a
    return out


# Timing. Same words as chiaki.py: a vowel plus the consonants up to the next vowel.
def duration_features(word, total, phones):
    index = {p: i for i, p in enumerate(phones)}
    n = len(phones)
    X = np.zeros((len(word), 3*n+3), np.float32)
    for i, p in enumerate(word):
        X[i, index[p]] = 1
        X[i, n+index[p]] = np.log(max(total, 4)/40)
        if i:
            X[i, 2*n+index[word[i-1]]] = 1
        X[i, 3*n:] = i == len(word)-1, len(word)/4, 1
    return X


def durations(table, phones, word, total):
    """Frames of each phoneme of a word. The vowel takes what the consonants leave."""
    if len(word) == 1:
        return [total]
    d = np.exp(duration_features(word, total, phones)@table)
    room = total*(.6 if len(word) < 4 else .7)
    d[0] = 0
    d *= min(1, room/d.sum())
    edges = np.rint(total - np.cumsum(d[::-1])[::-1]).astype(int)
    edges = np.concatenate([[0], edges[1:], [total]])
    return list(np.maximum(np.diff(edges), 0))


# Pitch. Semitones away from the written note, linear in tables of the time to the nearby note changes.
def pitch_features(notes, total, voiced):
    """notes: [(start, end, key)] in frames. voiced: 0 on consonants, 1 on vowels."""
    t = np.arange(total)+.5
    starts = np.array([n[0] for n in notes])
    keys = np.array([n[2] for n in notes], float)
    i = np.clip(np.searchsorted(starts, t, side="right")-1, 0, len(notes)-1)
    since, until = t-starts[i], np.append(starts[1:], notes[-1][1])[i]-t
    back = np.where(i > 0, keys[i]-keys[np.maximum(i-1, 0)], 0)
    ahead = np.where(i < len(keys)-1, keys[np.minimum(i+1, len(keys)-1)]-keys[i], 0)
    S, U = knots(since), knots(until)
    first, last = (i == 0)[:, None], (i == len(keys)-1)[:, None]
    up, down = np.clip(back, 0, 12)[:, None], np.clip(back, -12, 0)[:, None]
    nup, ndown = np.clip(ahead, 0, 12)[:, None], np.clip(ahead, -12, 0)[:, None]
    parts = [S, U, S*up, S*down, U*nup, U*ndown, S*first, U*last, np.minimum(abs(back), 1)[:, None]*S,
             np.minimum(abs(ahead), 1)[:, None]*U, (1-voiced)[:, None], np.ones((total, 1))]
    return np.concatenate(parts, 1), keys[i], since, until


def vibrato(since, until, length, rate, depth, delay):
    grow = np.clip((since-delay)/25, 0, 1)*np.clip(until/8, 0, 1)*(length > delay+15)
    return depth*grow*np.sin(2*np.pi*rate*(since-delay)/FPS)


def pitch(bank, notes, total, voiced, expression=1, vib=1):
    X, base, since, until = pitch_features(notes, total, voiced)
    rate, depth, delay = bank.vib
    return base + expression*(X@bank.pitch_table) + vibrato(since, until, since+until, rate, depth*vib, delay)


def _resample(rows, src, bins):
    hz = np.arange(bins)*SR/(2*(bins-1))
    j = np.clip(np.searchsorted(src, hz), 1, len(src)-1)
    a = np.clip((hz-src[j-1])/(src[j]-src[j-1]), 0, 1).astype(np.float32)
    return rows[:, j-1]*(1-a) + rows[:, j]*a


def synthesize(params, f0, seed=0):
    rng = np.random.default_rng(seed)
    total = len(f0)*HOP
    out = np.zeros(total+4*NFFT, np.float32)
    bins = NFFT//2+1
    # Minimum phase response of every frame, through the real cepstrum.
    logmag = _resample(params[:, :NH], HZ_H, bins)*np.float32(np.log(10)/20)
    cep = np.fft.irfft(logmag, axis=1)
    cep[:, 1:NFFT//2] *= 2
    cep[:, NFFT//2+1:] = 0
    logspec = np.fft.rfft(cep, axis=1).astype(np.complex64)
    centers = np.arange(len(f0))*HOP + HOP/2
    # Pulses fall where the phase crosses an integer. A grid of 32 samples is enough to place them.
    grid = np.arange(0, total+32, 32)
    phase = np.cumsum(np.interp(grid, centers, f0))*32/SR
    pos = np.interp(np.arange(np.ceil(phase[0]), phase[-1]), phase, grid)
    if len(pos):
        u = np.clip((pos-HOP/2)/HOP, 0, len(f0)-1.001)
        j = u.astype(int)
        a = (u-j)[:, None].astype(np.float32)
        whole = np.floor(pos).astype(int)
        shift = -2j*np.pi*np.arange(bins)/NFFT
        period = SR/np.interp(pos, centers, f0)
        for s in range(0, len(pos), 256):
            q = slice(s, s+256)
            spec = np.exp(logspec[j[q]]*(1-a[q]) + logspec[j[q]+1]*a[q] + ((pos-whole)[q, None]*shift).astype(np.complex64))
            pulses = np.fft.irfft(spec, axis=1)*(period[q, None]/2)
            pulses[:, -128:] *= np.linspace(1, 0, 128)
            for p, wave in zip(whole[q]+NFFT, pulses):
                out[p:p+NFFT] += wave
    amp = np.exp(_resample(params[:, NH:], HZ_N, 513)*np.float32(np.log(10)/20))
    noise = rng.standard_normal((len(f0), 1024)).astype(np.float32)
    win = np.sqrt(.5-.5*np.cos(2*np.pi*(np.arange(1024)+.5)/1024)).astype(np.float32)
    grains = np.fft.irfft(np.fft.rfft(noise, axis=1)*amp, axis=1)*win
    for i, g in enumerate(grains):
        p = NFFT + i*HOP + HOP//2 - 512
        out[p:p+1024] += g
    return out[NFFT:NFFT+total]


PAD = .25
K = 14
# Selection costs and joins.
W = dict(key=1., dur=1.7, vowel_dur=.36, context=5., mid=.5, spectral=.1, cut=6., safe=.5, span=.2, speed=1.,
         mix_vowel=3., mix_cons=1., anchor=.5, reach=1.)
STOPS = {a+p for a in ("es/", "en/") for p in "p t k b d g ch jh tr dr".split()}


class Bank:
    def __init__(self, path):
        z = np.load(path)
        self.frames = z["frames"]          # uint8, half dB steps
        self.phones = [str(p) for p in z["phones"]]
        self.index = {p: i for i, p in enumerate(self.phones)}
        self.alias = json.loads(str(z["alias"]))
        self.unit = z["unit"].astype(int)  # phoneme of every recorded segment, in recording order
        self.start = z["start"].astype(int)
        self.dur = z["dur"].astype(int)
        self.key = z["key"].astype(np.float32)
        self.level = z["level"].astype(np.float32)
        self.dur_table, self.pitch_table, self.vib = z["dur_table"], z["pitch_table"], z["vib"]
        self.prev = np.append(-1, self.unit[:-1])
        self.next = np.append(self.unit[1:], -1)
        self.of = {i: np.flatnonzero(self.unit == i) for i in range(len(self.phones))}

    def get(self, rows):
        return self.frames[rows].astype(np.float32)/2 - 110

    def pick(self, seq, durs, keys):
        """Viterbi over half phonemes. Staying in the same recording across a boundary is free."""
        layers = []
        for i, p in enumerate(seq):
            u = self.of[p]
            base = W["key"]*np.abs(self.key[u]-keys[i]) + W["vowel_dur" if self.phones[p] in VOWELS else "dur"]*np.abs(np.log((self.dur[u]+2)/(durs[i]+2)))
            for side, near, other in ((0, self.prev, seq[i-1] if i else -1), (1, self.next, seq[i+1] if i+1 < len(seq) else -1)):
                cost = base + W["context"]*(near[u] != other)*(other >= 0)
                top = np.argsort(cost)[:K]
                layers.append((side, u[top], cost[top]))
        cost, back = layers[0][2], []
        for (_, a, _), (side, b, local) in zip(layers, layers[1:]):
            if side:   # both halves of one phoneme, joined in its middle
                va, vb = self.get(self.start[a]+self.dur[a]//2), self.get(self.start[b]+self.dur[b]//2)
                join = np.where(a[:, None] == b, 0, W["mid"] + W["spectral"]*np.abs(va[:, None, :NH]-vb[None, :, :NH]).mean(2))
            else:
                join = np.where(a[:, None]+1 == b, 0, W["cut"])
            total = cost[:, None]+join
            back.append(total.argmin(0))
            cost = total.min(0)+local
        path = [int(cost.argmin())]
        for b in reversed(back):
            path.append(int(b[path[-1]]))
        path = [layer[1][j] for layer, j in zip(layers, reversed(path))]
        return list(zip(path[::2], path[1::2]))

    def fill(self, left, right, n, vowel, stop=False):
        """n frames of a phoneme that starts like recording left and ends like recording right."""
        t = np.arange(n)+.5
        def side(u, x):  # x: distance from the edge in source frames
            return x.clip(0, max(self.dur[u]-1, 0))
        if vowel:
            # Transitions keep their speed. The held part walks slowly back and forth over the recorded one.
            la, lb = self.dur[left], self.dur[right]
            def walk(x, d):
                safe = max(d*W["safe"], 1)
                over = np.maximum(x-safe, 0)
                span = max(d*W["span"], 1)
                return np.where(x < safe, x, safe - span + np.abs((over*W["speed"]) % (2*span) - span))
            a, b = side(left, walk(t, la)), side(right, walk(n-t, lb))
        else:
            a, b = side(left, t*self.dur[left]/n), side(right, (n-t)*self.dur[right]/n)
            if stop:   # the burst keeps its speed, the closure stretches
                b = side(right, (1-W["anchor"])*b + W["anchor"]*(n-t))
        # Whole frames: averaging neighbours removes the texture of the voice.
        whole = lambda pos: np.floor(pos).astype(int)
        A = self.get(self.start[left]+whole(a))
        if left == right and not stop and not (vowel and n > self.dur[left]):
            return self.get(self.start[left]+whole((t*self.dur[left]/n).clip(0, self.dur[left]-1)))
        B = self.get(self.start[right]+self.dur[right]-1-whole(b))
        # Cut in the middle and spread the mismatch over both sides. Long crossfades blur the voice.
        c = n//2
        if 0 < c < n:
            r = min(3, c, n-c)
            gap = (B[c:c+r].mean(0)-A[c-r:c].mean(0))/2
            reach = max(W["reach"]*n/2, 1)
            A = A + gap*np.clip(1-(c-t)/reach, 0, 1)[:, None].astype(np.float32)
            B = B - gap*np.clip(1-(t-c)/reach, 0, 1)[:, None].astype(np.float32)
        half = max(W["mix_vowel" if vowel else "mix_cons"], .5)
        w = np.clip((t-c)/(2*half)+.5, 0, 1)[:, None].astype(np.float32)
        return A*(1-w)+B*w


def plan(bank, syls):
    """Phonemes, frames and notes of a phrase. Vowels fall on the beat, as in chiaki.py."""
    words = [["SP"]+syls[0][0]]
    for i, (_, v, after, _) in enumerate(syls):
        words.append([v]+after+(syls[i+1][0] if i+1 < len(syls) else []))
    words.append(["SP"])
    words = [[bank.alias.get(p, p) for p in w] for w in words]
    onset = .05+.09*len(syls[0][0])
    origin = syls[0][3][0][0]-PAD-onset
    times = [origin]+[s[3][0][0] for s in syls]+[syls[-1][3][-1][1], syls[-1][3][-1][1]+PAD]
    edges = np.rint((np.array(times)-origin)*FPS).astype(int)
    phones, durs = [], []
    for word, total in zip(words, np.diff(edges)):
        phones += word
        durs += durations(bank.dur_table, bank.phones, word, int(total))
    notes = [[(a-origin)*FPS, (b-origin)*FPS, k] for s in syls for a, b, k in s[3]]
    return origin, phones, durs, notes


def controls(bank, phones, durs, notes, preset=Preset(), f0=None):
    keep = [i for i, d in enumerate(durs) if d > 0]
    phones, durs = [phones[i] for i in keep], [durs[i] for i in keep]
    total = sum(durs)
    voiced = np.repeat([p in VOWELS for p in phones], durs).astype(np.float32)
    if f0 is None:
        f0 = 440*2**((pitch(bank, notes, total, voiced, preset.expression, preset.vibrato)-69)/12)
    mids = np.cumsum(durs)-np.array(durs)/2
    keys = 69+12*np.log2(f0[mids.astype(int)]/440)
    seq = [bank.index[p] for p in phones]
    units = bank.pick(seq, durs, keys)
    params = np.concatenate([bank.fill(a, b, n, p in VOWELS, p in STOPS) for (a, b), n, p in zip(units, durs, phones)])
    return shape(params, preset), f0


def shape(params, preset):
    """Change the size and color of the voice without touching its pitch."""
    out = []
    for hz, bands in ((HZ_H, params[:, :NH]), (HZ_N, params[:, NH:])):
        x = np.interp(mel(hz/preset.formants), mel(hz), np.arange(len(hz)))
        i = np.minimum(x.astype(int), len(hz)-2)
        a = (x-i).astype(np.float32)
        out.append(bands[:, i]*(1-a) + bands[:, i+1]*a + preset.bright*np.log2(np.maximum(hz/1000, 1)).astype(np.float32))
    out[1] += preset.breath
    return np.concatenate(out, 1)


def sing(syls, seconds, preset, lang, bank=None):
    bank = Bank(bank or find_bank(lang))
    audio = np.zeros(round(seconds*SR), np.float32)
    for i, phrase in enumerate(phrases(syls)):
        origin, phones, durs, notes = plan(bank, phrase)
        add(audio, synthesize(*controls(bank, phones, durs, notes, preset), seed=i), origin)
    return audio
