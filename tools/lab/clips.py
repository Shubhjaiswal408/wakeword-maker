"""Test voices for a list of words, saved once.   python clips.py kokoro|piper|super|world "hey marvin,hi joy" """
from common import *
import numpy as np, time
def path(kind, w): return WORK + f'clips/{kind}_{w.replace(" ", "_")}.npz'
def save(kind, w, clips, text=None):
    os.makedirs(WORK + 'clips', exist_ok=True); off = np.cumsum([0] + [len(c) for c in clips])
    np.savez(path(kind, w), x=np.concatenate(clips).astype('int16'), off=off, text=np.array(text if text is not None else [''] * len(clips)))
def load(kind, w):
    z = np.load(path(kind, w)); return [z['x'][a:b] for a, b in zip(z['off'][:-1], z['off'][1:])], z['text']
WORLD = [(s, 'gb', v) for s in range(20, 28) for v in (.9, 1.05)] + [(s, 'us', v) for s in range(28, 53) for v in (.88, 1.)]      # Kokoro's British voices with the British dictionary; Spanish, French, Hindi, Italian, Japanese, Portuguese and Chinese speakers


def world(a):
    """like exam.work, but the dictionary fits the voice"""
    jobs, lex = a; import sherpa_onnx as so, scipy.signal as ss; from wwm import voices, exam
    k = voices.T + exam.PACK + '/'; t = so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(num_threads=1, kokoro=so.OfflineTtsKokoroModelConfig(model=k + 'model.int8.onnx', voices=k + 'voices.bin', tokens=k + 'tokens.txt', data_dir=k + 'espeak-ng-data', dict_dir=k + 'dict', lexicon=k + f'lexicon-{lex}-en.txt,' + k + 'lexicon-zh.txt')))); out = []
    for x, sid, v in jobs:
        g = t.generate(x[0].upper() + x[1:], sid=sid, speed=v); y = ss.resample_poly(np.asarray(g.samples, 'float32'), 2, 3); e = np.convolve(y ** 2, np.ones(160) / 160, 'same'); q = np.flatnonzero(e > e.max() * 1e-4); out.append(y[max(0, q[0] - 160):q[-1] + 240].astype('float32'))
    return out


if __name__ == '__main__':
    kind, words = sys.argv[1], [w.strip() for w in sys.argv[2].split(',')]; t0 = time.time(); n = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    todo = [w for w in words if not os.path.exists(path(kind, w))]
    from wwm import voices, exam
    if kind == 'kokoro' and todo:
        jobs = [(exam.text(w) + e, s, v) for w in todo for s in range(28) for e, v in exam.WAYS]; out = exam.speak(jobs, n)
        for i, w in enumerate(todo): save(kind, w, [(x / np.abs(x).max() * .7 * 32767) for x in out[i * 112:(i + 1) * 112]], [f'{s}' for s in range(28) for _ in range(4)])
    if kind == 'piper' and todo:
        for w, c in zip(todo, voices.speak([(voices.spellings(w), 120, 505, 'test') for w in todo], n)): save(kind, w, c[:112])
    if kind == 'super' and todo:
        from wwm import languages
        voices.M_EN = [('sherpa-onnx-supertonic-3-tts-int8-2026-05-11', 'mix-train', 96, .5), ('sherpa-onnx-supertonic-3-tts-int8-2026-05-11', 'mix-test', 20, .5)]
        for w, c in zip(todo, voices.speak([(voices.spellings(w), 64, 505, 'test') for w in todo], n)): save(kind, w, c[:60])
    if kind == 'world' and todo:
        from multiprocessing import get_context
        for w in todo:
            P = []; m = max(1, n // 2)
            for lex in ('gb', 'us'): J = [(exam.text(w) + '.', s, v) for s, l, v in WORLD if l == lex]; P += [(J[i::m], lex) for i in range(m)]
            with get_context('spawn').Pool(n) as p: r = p.map(world, P, chunksize=1)
            out = []
            for q, lex in enumerate(('gb', 'us')):
                c = [None] * sum(l == lex for _, l, _ in WORLD)
                for i in range(m): c[i::m] = r[q * m + i]
                out += c
            save(kind, w, [(x / np.abs(x).max() * .7 * 32767) for x in out], [f'{s}' for s, _, _ in WORLD])
    print(kind, len(todo), 'words', round(time.time() - t0), 's')
