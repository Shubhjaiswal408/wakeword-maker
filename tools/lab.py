"""Compare ways of training on one word. python tools/lab.py <word> [plan,plan,...]   Writes scores and a library per plan into out/."""
import glob, json, os, sys, time
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [R, R + '/tools']
import numpy as np, torch
from wwm import voices
import export_c, pack
from wwm.train import *
from wwm.core import Packed


if __name__ == '__main__':             # the voices run in separate processes, which load this file again
    t0 = time.time()
    say = lambda *a: print(f'[{time.time()-t0:4.0f} s]', *a, flush=True)
    low = sys.argv[1].split('/')[0]
    name = ''.join(w.capitalize() for w in low.split())
    os.makedirs('out', exist_ok=True)
    N = os.cpu_count()
    torch.set_num_threads(N)
    DEV = 'cuda' if torch.cuda.is_available() else 'cpu'      # a graphics card only trains, everything else is the same

    PLANS = {'old': dict(big=False), 'big': dict(big=True, scan=10**9), 'long': dict(big=True, scan=10**9, steps=1600, keep=2000),
             'hard': dict(big=True, scan=10**9, keep=3000, nn_=90, nh=56), 'longhard': dict(big=True, scan=10**9, steps=1600, keep=4000, nn_=90, nh=56),
             'tv': dict(big=True, scan=10**9, over=.4), 'more': dict(big=True, scan=10**9, over=.4, scenes=10000, voices=2, steps=1200, np_=56),
             'gpu': dict(big=True, scan=10**9, over=.4, scenes=12000, voices=3, steps=4000, np_=80, na=56, nn_=200, nh=110, nr=30, keep=4000),
             'gpulong': dict(big=True, scan=10**9, over=.5, scenes=16000, voices=4, steps=10000, np_=80, na=56, nn_=200, nh=110, nr=30, keep=8000)}
    item = sys.argv[1].split('/')                       # "jarvis/big/0": word, plan, number of the try
    low, plans, seeds = item[0], [item[1]], [int(k) for k in item[2].split('+')]

    assert len(plans) == 1
    kw = dict(PLANS[plans[0]]); big, steps, over, scenes_n, mult = kw.pop('big'), kw.pop('steps', 800), kw.pop('over', 0.), kw.pop('scenes', 4000), kw.pop('voices', 1)
    alike, sp = voices.sound_alikes(low), voices.spellings(low)
    pos, adv, test = voices.speak([(sp, 1800 * mult, 1, 'train'), (alike, 900, 2, 'train'), (sp, 600, 5, 'test')], N, 'en')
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
    Hp, Ep = make(pos, scenes_n, 1, False, F, ctx, over=over)
    Ha, _ = make(adv + generic, 2400, 3, True, F, ctx, over=over)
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


    class Second(torch.nn.Module):
        """a second look, only at the moments when the first model fires: a small net over the last 24 steps of the shared half, 2 of them after the moment"""
        def __init__(s, mean, std):
            super().__init__()
            nn = torch.nn
            s.register_buffer('mean', mean); s.register_buffer('std', std)
            s.a = nn.Conv2d(80, 32, 1)
            s.b = nn.Sequential(nn.Dropout(.3), nn.Conv1d(160, 64, 3), nn.ReLU(), nn.Dropout(.3), nn.Conv1d(64, 64, 3, dilation=2), nn.ReLU(), nn.Dropout(.3), nn.Conv1d(64, 32, 3, dilation=2), nn.ReLU())
            s.o = nn.Linear(14 * 32, 1)
        def forward(s, x):          # (N, 24, 80, 5)
            x = torch.relu(s.a(((x - s.mean) / s.std).permute(0, 2, 1, 3)))
            return s.o(s.b(x.permute(0, 1, 3, 2).flatten(1, 2)).flatten(1))[:, 0]


    L2, AFTER = 24, 2
    def look(h, t):
        a = t + AFTER - L2 + 1
        w = np.zeros((L2, 80, 5), 'float32')
        b = h[max(a, 0):min(len(h), a + L2)]
        w[max(0, -a):max(0, -a) + len(b)] = b
        return w


    def moments(lg, thr, gap=12):   # first crossing and the best step of every group
        out, last = [], -99
        for t in np.flatnonzero(lg >= thr):
            if t - last > gap: out.append([t, t])
            elif lg[t] > lg[out[-1][1]]: out[-1][1] = t
            last = t
        return out


    def second(m, ns, seed=0, steps=1500):
        with torch.no_grad(): ps = torch.cat([m(Hp[i:i + 200].float()) for i in range(0, len(Hp), 200)]).numpy()      # last steps of every scene
        off = W - ps.shape[1]
        ls = [stream(m, h) for h in ns]
        hrs = sum(map(len, ls)) * .08 / 3600
        thr = limit(np.concatenate(ls), hrs, 40)
        N = [(q, t) for q, l in enumerate(ls) for g in moments(l, thr) for t in dict.fromkeys(g)]
        X0 = np.stack([look(ns[q], t + j) for q, t in N for j in (-1, 0, 1)]).astype('float16')
        P = [(i, t + off) for i in range(len(Hp)) for g in moments(ps[i], thr) for t in dict.fromkeys(g) if t + off + AFTER < W]
        X1 = np.stack([look(Hp[i].numpy(), t) for i, t in P]).astype('float16')
        with torch.no_grad(): as_ = torch.cat([m(Ha[i:i + 200].float()) for i in range(0, len(Ha), 200)]).numpy()
        Xa = [look(Ha[i].numpy(), t + off) for i in range(len(Ha)) for g in moments(as_[i], thr) for t in dict.fromkeys(g) if t + off + AFTER < W]
        if Xa: X0 = np.concatenate([X0, np.stack(Xa).astype('float16')])
        say('second look: threshold', round(thr, 2), len(X1), 'wake words', len(X0), 'mistakes', len(Xa), 'of them sound-alikes')
        A = np.concatenate([X1, X0]).astype('float32')
        mean = torch.from_numpy(A.mean((0, 1))[None, None]); std = torch.from_numpy(A.std((0, 1))[None, None] + 1e-3)
        nets = []
        for k in range(3):
            torch.manual_seed(k); rng = np.random.default_rng(k)
            net = Second(mean, std); opt = torch.optim.AdamW(net.parameters(), 1e-3, weight_decay=.01)
            sch = torch.optim.lr_scheduler.CosineAnnealingLR(opt, steps)
            for s in range(steps):
                x = torch.from_numpy(np.concatenate([X1[rng.integers(0, len(X1), 64)], X0[rng.integers(0, len(X0), 64)]])).float()
                x = x * (1 + .1 * torch.randn(128, 1, 1, 1)); y = torch.cat([torch.ones(64), torch.zeros(64)])
                loss = torch.nn.functional.binary_cross_entropy_with_logits(net(x), y); loss.backward(); opt.step(); opt.zero_grad(); sch.step()
            nets.append(net.eval())
        say('second look trained, loss', round(loss.item(), 3))
        return thr, nets


    @torch.no_grad()
    def judged(m, sec):
        """[first score, second score] of every moment, for talking and for the test clips"""
        thr, nets = sec
        vote = lambda X: np.stack([n(torch.from_numpy(X)).numpy() for n in nets]).mean(0) if len(X) else np.zeros(0)
        d = {}
        for n, h in talks.items():
            l = stream(m, h); g = moments(l, thr)
            d['mom_' + n] = np.array([[t, l[t], l[b], v] for (t, b), v in zip(g, vote(np.stack([look(h, t) for t, _ in g])) if g else [])], 'float32').reshape(-1, 4)
        for r, v in scenes.items():
            o = []
            for b in v:
                l = m(b).numpy(); off = b.shape[1] - l.shape[1]; h = b.numpy()
                for i in range(len(l)):
                    g = moments(l[i], thr)
                    o.append(max(([l[i][b2], float(vote(look(h[i], t + off)[None])[0])] for t, b2 in g), key=lambda z: z[0]) if g else [-20, -20])
            d['mompos_' + r] = np.array(o, 'float32')
        return d


    for p in plans:
        use = [n for n in names if big or 'c22' not in n]
        ns = [negs[n] for n in use]
        real = [(k, b) for k, n in enumerate(use) for w in voices.real_alikes(low) for a, b in ix.get(n, {}).get(w, []) if b - a < 60]
        tries = [fit(FT(Top(F.enc.bake(low))), Hp, Ep, Ha, ns, steps, seed=k, real=real, dev=DEV, ch=256 if DEV == 'cuda' else 32, **kw) for k in seeds]
        say(p, 'trained')
        for k, m in zip(seeds + ['avg'], tries + [average(tries)]):
            d = scores(m)
            talk = np.concatenate([v for q, v in d.items() if q.startswith('talk')])
            hrs = len(talk) * .08 / 3600
            t = [limit(talk, hrs, r) for r in (.05, .1, .3, .6)]
            say(p, k, round(hrs, 1), 'h; heard at 0.05/0.1/0.3/0.6 wrong per hour:',
                {r: [round(float((d['pos_' + r] >= x).mean() * 100), 1) for x in t] for r in scenes})
            np.savez_compressed(f'out/{name}_{p}_{k}.npz', **d)
        best = m.export(Top(F.enc.bake(low))).eval()
        torch.save(best.state_dict(), f'out/{name}_{p}.pt')
        os.makedirs('out/' + p, exist_ok=True)
        f = f'out/{p}/ww_model.h'
        export_c.export(F, best, f, dict(note=f'Wake word: {low}'), export_c.calibration(test, fl))
        pack.pack(low, f, t[:3], 'experiment', 'out/' + p, low)
        os.remove(f)
        say(p, 'done')
        sec = second(m, ns)
        d = judged(m, sec)
        np.savez_compressed(f'out/{name}_{p}_second.npz', thr=sec[0], **d)
        torch.save([n.state_dict() for n in sec[1]], f'out/{name}_{p}_second.pt')
        say(p, 'second look done')
