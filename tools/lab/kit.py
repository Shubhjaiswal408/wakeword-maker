"""The project's training pipeline cut into steps whose results are saved, so that one thing can be changed at a time."""
from common import *
import numpy as np, torch, json, time, copy, zlib, pickle
from wwm import voices, exam
from wwm.train import *
from wwm import look as LK
from wwm.core import opus
torch.set_num_threads(CORES)
SHARE = json.load(open(BASE + 'index.json')) if os.path.exists(BASE + 'index.json') else {}
MX = np.load(BASE + 'feat_scale.npy')


class Disk:
    """like core.Packed, but the 8 bit numbers stay on the disk. Places that are left out are remembered, not written: a writable map would
    make Windows reserve swap space for the whole file"""
    def __init__(s, name): s.q = np.load(f'{WORK}feat/{name}.npy', mmap_mode='r'); s.out = []
    def __len__(s): return len(s.q)
    def __getitem__(s, k):
        assert isinstance(k, slice) and k.step in (None, 1); a, b, _ = k.indices(len(s.q)); x = np.square(s.q[a:b].astype('float32') * (1 / 255)) * MX
        for i, j in s.out:
            if i < b and j > a: x[max(0, i - a):j - a] = 0
        return x
    def __setitem__(s, k, v): assert v == 0; a, b, _ = k.indices(len(s.q)); s.out.append((a, b))


_calls = None
def neg(name, low):
    """leave out places where people really say this word"""
    global _calls
    if _calls is None:
        _calls = {}
        for f in glob.glob(BASE + 'calls*.json'): _calls.update(json.load(open(f)))
    h = Disk(name)
    for a, b in SHARE.get(name, {}).get(low, []): h[max(0, a - 2):b + 8] = 0
    for a, b, said in _calls.get(name, []):
        if f' {low} ' in f' {said} ': h[a:b] = 0
    return h
def names(prefix): return sorted({os.path.basename(f)[:-4] for f in glob.glob(WORK + f'feat/{prefix}*.npy')})
def train_talk(low): return [neg(n, low) for n in names('tr_')]
def dev_talk(low): return [neg(n, low) for n in ['test', 'convtest'] + names('dev22')]
def real_places(low):
    return [(k, b) for k, n in enumerate(names('tr_')) for w in voices.real_alikes(low) for a, b in SHARE.get(n, {}).get(w, []) if b - a < 60]


def cached(path, make_):
    p = WORK + path
    if os.path.exists(p): return pickle.load(open(p, 'rb'))
    os.makedirs(os.path.dirname(p), exist_ok=True); r = make_(); pickle.dump(r, open(p + '.tmp', 'wb'), protocol=5); os.replace(p + '.tmp', p); return r
def tag(w): return w.replace(' ', '_')


def speech(low, workers=4):
    """the same five sets of clips as make.py"""
    def f():
        alike, sp = voices.sound_alikes(low), voices.spellings(low); daily, gauge = voices.neighbours(low), voices.neighbours(low, gauge=True)
        if not daily: gauge = [x for x in dict.fromkeys(alike) if voices.gauged(x)]; alike = [x for x in alike if not voices.gauged(x)]
        pos, adv, day, test, near = voices.speak([(sp, 1800, 1, 'train'), (alike, 900 if daily else 1800, 2, 'train'), (daily or alike, 1200 if daily else 1, 3, 'train'), (sp, 600, 5, 'test'), (gauge or alike, 300 if gauge else 1, 7, 'test')], workers)
        return dict(pos=pos, adv=adv + day, test=test, near=near if gauge else [], daily=bool(daily))
    return cached(f'words/{tag(low)}/speech.pkl', f)


_ctx = None
def context():
    """talking that is mixed in, and the last 20 minutes that only the exam uses"""
    global _ctx
    if _ctx is None:
        p = WORK + 'ctx.npy'
        if not os.path.exists(p): np.save(p, opus('ctx'))
        _ctx = np.load(p, mmap_mode='r')
    return _ctx[:-SR * 1200], _ctx[-SR * 1200:]
def ctx_fn():
    fl, _ = context(); return lambda rng, L: (lambda a: fl[a:a + L].astype('float32') / 32767)(int(rng.integers(0, len(fl) - L)))
def generic():
    gen, go = opus('generic'), np.load(BASE + 'generic_off.npy'); return [gen[go[i]:go[i + 1]] for i in range(len(go) - 1)]


def features(F, clips, kind, seed=0):
    """exam clips (1 s before, 1.5 s after) -> features, padded to one length"""
    n = max(len(c) for c in clips); X = np.zeros((len(clips), n), 'float32')
    for i, c in enumerate(clips): X[i, :len(c)] = c.astype('float32') / 32767
    with torch.no_grad(): return [F.lower(torch.from_numpy(X[i:i + 50])) for i in range(0, len(X), 50)], np.array([len(c) // FRAME for c in clips])
