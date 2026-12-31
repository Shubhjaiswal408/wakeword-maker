"""The exam before a word may be downloaded: voices by another maker, rooms, noises and phrases that training never used.
The finished library's own C++ engine listens, the same code that runs on the board."""
import os, subprocess, tempfile, numpy as np
from multiprocessing import get_context
from scipy.signal import fftconvolve
from . import letters, voices
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACK = 'kokoro-int8-multi-lang-v1_0'                                  # 28 English speakers. Never use them for training
WAYS = ('.', .85), ('.', 1.), ('!', 1.15), ('?', 1.)                  # slow, normal, quick, asking
SR, FRAME, BEFORE, AFTER = 16000, 1280, 1.0, 1.5
ROOMS = 'quiet room', 'TV on', '3 m away'


def text(phrase):
    """Kokoro knows the letters by themselves, only a single "a" would be read as in "a dog" """
    return ' '.join(('eh' if u == 'a' else u.upper()) if letter else u for u, letter in letters.units(phrase))


def work(jobs):
    import sherpa_onnx as so, scipy.signal as ss
    k = voices.T + PACK + '/'
    tts = so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(num_threads=1, kokoro=so.OfflineTtsKokoroModelConfig(
        model=k + 'model.int8.onnx', voices=k + 'voices.bin', tokens=k + 'tokens.txt', data_dir=k + 'espeak-ng-data', dict_dir=k + 'dict', lexicon=k + 'lexicon-us-en.txt,' + k + 'lexicon-zh.txt'))))
    out = []
    for t, sid, speed in jobs:
        g = tts.generate(t[0].upper() + t[1:], sid=sid, speed=speed)
        x = ss.resample_poly(np.asarray(g.samples, 'float32'), 2, 3)          # 24000 -> 16000 in a second
        e = np.convolve(x ** 2, np.ones(160) / 160, 'same')
        q = np.flatnonzero(e > e.max() * 1e-4)
        out.append(x[max(0, q[0] - 160):q[-1] + 240].astype('float32'))
    return out


def speak(jobs, workers):
    n = max(1, min(workers, len(jobs)))
    with get_context('spawn').Pool(n) as p: r = p.map(work, [jobs[i::n] for i in range(n)])
    out = [None] * len(jobs)
    for i in range(n): out[i::n] = r[i]
    return out


def level(x):                                                         # loudness of the louder half
    r = np.sort(np.sqrt((x[:len(x) // 320 * 320].reshape(-1, 320) ** 2).mean(1) + 1e-12))
    r = r[len(r) // 2:]
    return np.sqrt((r ** 2).mean())


def rooms(clips, talk, seed=11):
    """every clip in a quiet room, with a TV 10 dB below the voice, and from 3 metres with some noise"""
    import soundfile as sf
    rng = np.random.default_rng(seed)
    room = np.load(R + '/base_small/exam_rooms.npy').astype('float32')
    noise = sf.read(R + '/base_small/exam_noise.opus', dtype='float32')[0].reshape(4, -1)
    noise = [h / np.sqrt((h ** 2).mean()) for h in noise]
    f = np.fft.rfft(rng.normal(size=SR * 60)); f[1:] /= np.sqrt(np.arange(1, len(f))); pink = np.fft.irfft(f); pink /= np.sqrt((pink ** 2).mean())
    out = {r: [] for r in ROOMS}
    cut = lambda h, n: (lambda q: h[q:q + n])(int(rng.integers(0, len(h) - n)))
    away = lambda x: fftconvolve(x, room[rng.integers(len(room))])[:len(x)]
    for x in clips:
        x = x - x.mean(); x = x * .063 / max(level(x), 1e-5); x *= min(1, .95 / np.abs(x).max())
        y = np.concatenate([np.zeros(int(BEFORE * SR)), x, np.zeros(int(AFTER * SR))])
        y = np.pad(y, (0, -len(y) % FRAME)); n, lv = len(y), level(x)
        out[ROOMS[0]].append(y + cut(pink, n) * lv * 10 ** (-30 / 20))
        for _ in range(20):                                           # a piece where somebody talks
            t = cut(talk, n).astype('float32') / 32767
            if level(t) > .01: break
        t = away(t)
        out[ROOMS[1]].append(y + t / level(t) * lv * 10 ** (-10 / 20) + cut(noise[rng.integers(4)], n) * lv * 10 ** (-20 / 20))
        z = away(y); a = int(BEFORE * SR)
        out[ROOMS[2]].append(z * lv / level(z[a:a + len(x)]) + cut(noise[rng.integers(4)], n) * lv * 10 ** (-15 / 20))
    return {r: [(np.clip(y, -1, 1) * 32767).astype('int16') for y in v] for r, v in out.items()}


def listen(engine, clips, workers):
    """the best score of every clip"""
    n, best = max(1, min(workers, len(clips))), [None] * len(clips)
    with tempfile.TemporaryDirectory() as d:
        run = []
        for i in range(n):
            np.concatenate(clips[i::n]).tofile(f'{d}/{i}.pcm')
            run.append(subprocess.Popen([engine, f'{d}/{i}.pcm', f'{d}/{i}.f32']))
        for i, p in enumerate(run):
            assert p.wait() == 0, 'the engine stopped'
            s, k, b = np.fromfile(f'{d}/{i}.f32', 'float32'), 0, []
            for c in clips[i::n]:
                m = len(c) // FRAME
                b.append(float(s[k + int(BEFORE * SR) // FRAME:k + m].max())); k += m      # the first second still belongs to the clip before
            best[i::n] = b
    return np.array(best)


def phrases(phrase, n=60):
    """things people say that are not the word, but begin, end or sound a bit like it"""
    q = voices.neighbours(phrase, exam=True) or voices.sound_alikes(phrase, exam=True)
    return [str(x) for x in np.random.default_rng(5).permutation(sorted(set(q)))[:n]]


def take(phrase, engine, limits, talk, workers, near=90):
    a = [(text(phrase) + e, s, v) for s in range(28) for e, v in WAYS]
    P = phrases(phrase, near)
    b = [(t + '.', (i * 11 + j * 13) % 28, 1.) for i, t in enumerate(P) for j in range(2)]
    c = speak(a + b, workers)
    best = {r: listen(engine, v, workers) for r, v in rooms(c[:len(a)], talk).items()}
    o = listen(engine, rooms(c[len(a):], talk)[ROOMS[0]], workers) if b else np.zeros(0)
    return dict(clips=len(a), heard={r: [round(float((s >= t).mean() * 100), 1) for t in limits] for r, s in best.items()},
                similar=dict(phrases=len(b), wrong=[int((o >= t).sum()) for t in limits], which=sorted({b[i][0][:-1] for i in np.flatnonzero(o >= limits[1])})),
                scores={**{r: s.round(2).tolist() for r, s in best.items()}, 'similar': o.round(2).tolist()}, voices=c[:len(a)], texts=[x[0] for x in b])


def verdict(x):
    """why a word may not be downloaded; empty: it passed. All numbers are for the setting NORMAL"""
    h = [v[1] for v in x['heard'].values()]
    s = x['similar']; wrong = s['wrong'][1] / max(1, s['phrases'])
    out = []
    if h[0] < 85: out.append(f'In a quiet room it heard only {h[0]:.0f} of 100 tries. It needs 85.')
    if sum(h) / 3 < 75: out.append(f'Over the three rooms (quiet, TV on, 3 m away) it heard only {sum(h) / 3:.0f} of 100 tries. It needs 75.')
    if wrong > .08: out.append(f'Similar phrases woke it up {s["wrong"][1]} of {s["phrases"]} times.')
    return out


def count(x, limits):
    """the same exam, counted again for other limits"""
    s = x['scores']; o = np.array(s['similar']); b = x['texts']
    return dict(x, heard={r: [round(float((np.array(s[r]) >= t).mean() * 100), 1) for t in limits] for r in x['heard']},
                similar=dict(phrases=len(o), wrong=[int((o >= t).sum()) for t in limits], which=sorted({b[i][:-1] for i in np.flatnonzero(o >= limits[1])})))


def settle(x, limits):
    """A word that hears well but is too eager gets its own STRICT limit as NORMAL, when that passes the whole exam. Never the other way round."""
    if verdict(x):
        one = [limits[0] + (limits[0] - limits[1]) / 2, limits[0], limits[1]]; y = count(x, one)
        if not verdict(y): return y, one, True
    return x, limits, False
