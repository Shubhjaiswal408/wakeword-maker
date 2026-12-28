"""Compare ways of training on one word. python tools/lab.py <word> [plan,plan,...]   Writes scores and a library per plan into out/."""
import glob, json, os, sys, time
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [R, R + '/tools']
import numpy as np, torch
from wwm import voices
import export_c, pack
from wwm.train import *
from wwm.core import Packed

t0 = time.time()
say = lambda *a: print(f'[{time.time()-t0:4.0f} s]', *a, flush=True)
low = sys.argv[1]
name = ''.join(w.capitalize() for w in low.split())
N = os.cpu_count()
torch.set_num_threads(N)

PLANS = {'old': dict(big=False), 'big': dict(big=True, scan=10**9), 'long': dict(big=True, scan=10**9, steps=1600, keep=2000)}
plans = (sys.argv[2] if len(sys.argv) > 2 else 'old,big,long').split(',')

alike, sp = voices.sound_alikes(low), voices.spellings(low)
pos, adv, test = voices.speak([(sp, 1800, 1, 'train'), (alike, 900, 2, 'train'), (sp, 600, 5, 'test')], N, 'en')
ix = json.load(open(BASE + 'index.json'))
calls = {}
for f in glob.glob(BASE + 'calls*.json'): calls.update(json.load(open(f)))


def neg(n):
    h = Packed(n)
    for a, b in ix.get(n, {}).get(low, []): h[max(0, a - 2):b + 8] = 0
    for a, b, said in calls.get(n, []):
        if f' {low} ' in f' {said} ': h[a:b] = 0
    return h


F = Fast()
fl = opus('ctx')
ctx = lambda rng, L: (lambda a: fl[a:a + L].astype('float32') / 32767)(int(rng.integers(0, len(fl) - L)))
gen, go = opus('generic'), np.load(BASE + 'generic_off.npy')
generic = [gen[go[i]:go[i + 1]] for i in range(len(go) - 1)]
Hp, Ep = make(pos, 4000, 1, False, F, ctx)
Ha, _ = make(adv + generic, 2400, 3, True, F, ctx)
say('training scenes ready')
names = sorted({os.path.basename(f).rsplit('_', 1)[0] for f in glob.glob(BASE + 'tr_*.npz')})
negs = {n: neg(n) for n in names}
say('data loaded', round(sum(map(len, negs.values())) * .08 / 3600, 1), 'h')
talks = {n: neg(n) for n in ['test', 'convtest'] + sorted({os.path.basename(f).rsplit('_', 1)[0] for f in glob.glob(BASE + 'dev22*.npz')})}

scenes = {}
for room, au in (('quiet', None), ('noisy', 77)):
    rng, au, X = np.random.default_rng(9), Aug(au) if au else None, []
    for c in test:
        x = np.zeros(SR * 5, 'float32')
        s = SR * 2 + int(rng.integers(0, FRAME))
        x[s:s + len(c)] = c.astype('float32') / 32767 * .4
        X.append(x + rng.normal(0, 2e-4, len(x)).astype('float32'))
    with torch.no_grad(): scenes[room] = [F.lower(au(b) if au else b) for b in (torch.from_numpy(np.stack(X[i:i + 50])) for i in range(0, len(X), 50))]


@torch.no_grad()
def scores(m):
    d = {'talk_' + n: stream(m, h) for n, h in talks.items()}
    d.update({'pos_' + k: np.concatenate([m(b).max(1).values.numpy() for b in v]) for k, v in scenes.items()})
    return d


for p in plans:
    kw = dict(PLANS[p])
    big, steps = kw.pop('big'), kw.pop('steps', 800)
    use = [n for n in names if big or 'c22' not in n]
    ns = [negs[n] for n in use]
    real = [(k, b) for k, n in enumerate(use) for w in voices.real_alikes(low) for a, b in ix.get(n, {}).get(w, []) if b - a < 60]
    tries = [fit(FT(Top(F.enc.bake(low))), Hp, Ep, Ha, ns, steps, seed=k, real=real, **kw) for k in range(2)]
    say(p, 'trained')
    for k, m in enumerate(tries + [average(tries)]):
        d = scores(m)
        talk = np.concatenate([v for q, v in d.items() if q.startswith('talk')])
        hrs = len(talk) * .08 / 3600
        t = [limit(talk, hrs, r) for r in (.05, .1, .3, .6)]
        say(p, 'try' if k < 2 else 'average', round(hrs, 1), 'h; heard at 0.05/0.1/0.3/0.6 wrong per hour:',
            {r: [round(float((d['pos_' + r] >= x).mean() * 100), 1) for x in t] for r in scenes})
        np.savez_compressed(f'out/{name}_{p}_{k}.npz', **d)
    best = m.export(Top(F.enc.bake(low))).eval()
    torch.save(best.state_dict(), f'out/{name}_{p}.pt')
    os.makedirs('out/' + p, exist_ok=True)
    f = f'out/{p}/ww_model.h'
    export_c.export(F, best, f, dict(note=f'Wake word: {low}'))
    pack.pack(low, f, t[:3], 'experiment', 'out/' + p, low)
    os.remove(f)
    say(p, 'done')
