"""One word, one recipe, one seed -> one line of results.   python run.py "hey marvin" name=echo far=.6 rir=.75,.6 seed=0"""
from ideas import *
import clips as CL
from longer import Fast2, set_piece, with_memory, mem
from diag import talk
T0 = time.time(); say = lambda *a: print(f'[{time.time() - T0:4.0f}s]', *a, flush=True)
OPT = dict(name='base', seed=0, steps=800, tries=1, far=0., rir='', warp=0., mask=0., pos=4000, ha=3600, share=.3, loss='bce', lr=1e-3, packs='3', over=.4, second=0, extra='', keep=900, na=28, np=40, nn=60, nh=36, w=40, fa=1., blend='0,0.5,0.75')


def evaluation(F, low):
    """test sounds of a word as features, made once: the word by two makers of voices in three rooms, and similar phrases. The clips follow each
    other in one long recording, as in the exam and on a board: cut apart, the net starts with an empty memory and hears nothing"""
    def f():
        tv = talk(); out = {}
        def one(v): x = np.concatenate(v); assert x.dtype == np.int16; return long(F, x), np.array([len(c) // FRAME for c in v])
        for k in ('kokoro', 'super', 'piper', 'world'):
            if not os.path.exists(CL.path(k, low)): continue
            c, _ = CL.load(k, low)
            for r, v in exam.rooms([x.astype('float32') / 32767 for x in c], tv).items(): out[k + ' ' + r] = one(v)
        if os.path.exists(CL.path('similar', low)):
            c, t = CL.load('similar', low); R_ = exam.rooms([x.astype('float32') / 32767 for x in c], tv); out['similar'] = one(R_['quiet room']); out['similar 3 m'] = one(R_['3 m away']); out['texts'] = list(t)
        return out
    return cached(f'words/{tag(low)}/eval2.pkl', f)


@torch.no_grad()
def best(m, H, n, look):
    """the best score of every clip after its first second, like exam.listen"""
    l = stream(m, H); l = LK.judge(l, H.astype('float32'), *look) if look else l; k = np.cumsum(n) - n
    return np.array([l[a + 12:a + b].max() for a, b in zip(k, n)])


def fit2(ft, Hp, Ep, Ha, negs, o, real=(), K=24, ch=32, nr=14, hard=None, log=200):
    """train.fit with switches: how much of the recordings is searched for mistakes, and a loss that only looks at the best moment"""
    steps, seed = o['steps'], o['seed']; np_, na, nn_, nh = o['np'], o['na'], o['nn'], o['nh']
    rng = np.random.default_rng(seed); torch.manual_seed(seed); ft.train(); opt = torch.optim.AdamW(ft.parameters(), lr=o['lr'], weight_decay=.001)
    sch = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1, (s + 1) / 50) * .5 * (1 + np.cos(np.pi * min(1, s / steps)))); ema = copy.deepcopy(ft); ends = (torch.arange(W - K, W) + 1) * FRAME; sz = np.array([len(x) for x in negs], float); cut = lambda q, a: negs[q][a:a + W]
    for s in range(steps):
        if s in (int(steps * .3), int(steps * .6)):
            ema.eval(); hs = []
            for qi, q in enumerate(negs):
                B = 7500; parts = range(0, len(q), B); used = []; l = np.full(len(q), -20., 'float32')
                for a in parts:
                    if rng.random() < o['share']: l[a:a + B] = stream(ema, q[a:a + B])
                for z in np.argsort(-l)[:3000]:
                    if l[z] <= -19: break
                    if all(abs(z - u) > 12 for u in used[-80:]): used.append(z); hs.append((l[z], qi, z))
                    if len(used) >= 500: break
            hs.sort(reverse=True); hard = [(q, z) for _, q, z in hs[:o['keep']]]; say(f'  searched, worst {hs[0][0]:.1f} {hs[min(300, len(hs) - 1)][0]:.1f}')
        n2 = nh if hard else 0; n3 = min(nr, len(real)); ip = np.sort(rng.integers(0, len(Hp), np_)); ia = np.sort(rng.integers(0, len(Ha), na)); r = [cut(q, int(rng.integers(0, len(negs[q]) - W))) for q in rng.choice(len(negs), nn_ - n2 - n3, p=sz / sz.sum())]
        for _ in range(n3): q, z = real[int(rng.integers(len(real)))]; r.append(cut(q, int(np.clip(z - W + 1 + int(rng.integers(-2, 8)), 0, len(negs[q]) - W))))
        for _ in range(n2): q, z = hard[int(rng.integers(len(hard)))]; r.append(cut(q, int(np.clip(z - W + 1 + int(rng.integers(0, 8)), 0, len(negs[q]) - W))))
        x = torch.cat([torch.from_numpy(np.asarray(Hp[ip])), torch.from_numpy(np.asarray(Ha[ia])), torch.from_numpy(np.stack(r))]).float(); y = torch.zeros(len(x), K); v = torch.ones(len(x), K); e = Ep[torch.from_numpy(ip)][:, None]; t = ends[None]
        y[:np_] = ((t >= e) & (t <= e + .5 * SR)).float(); v[:np_] = ((y[:np_] > 0) | (t < e - .25 * SR)).float(); ps = (y * v).sum(); ns = ((1 - y) * v).sum(); w = (4 + 12 * s / steps) * o['fa']; tot = 0.
        for q in range(0, len(x), ch):
            l = with_memory(ft, x[q:q + ch], K, W - 40) if W > 40 else ft(x[q:q + ch], last=K); yy, vv = y[q:q + ch], v[q:q + ch]; b = TF.binary_cross_entropy_with_logits(l, yy, reduction='none') * vv
            if o['loss'] == 'bce': loss = ((b * yy).sum() / ps + w * 2 * (b * (1 - yy)).sum() / ns) / (1 + w)
            else:                                         # the word counts at its best moment, other sounds at their two worst
                hi = (l - 50 * (yy * vv < .5)).amax(1); lo = (l - 50 * ((1 - yy) * vv < .5)).topk(2, 1).values; isw = yy.sum(1) > 0
                loss = (TF.softplus(-hi[isw]).sum() / np_ + .3 * (b * yy).sum() / ps + w * .25 * TF.softplus(lo).mean(1).sum() / len(x) + w * (b * (1 - yy)).sum() / ns) / (1 + w)
            loss.backward(); tot += loss.item()
        torch.nn.utils.clip_grad_norm_(ft.parameters(), 5.); opt.step(); sch.step(); opt.zero_grad(); d = min(.995, (1 + s) / (10 + s))
        with torch.no_grad():
            for a_, b_ in zip(ema.parameters(), ft.parameters()): a_.mul_(d).add_(b_, alpha=1 - d)
        if (s + 1) % log == 0: say(f'  step {s + 1} loss {tot:.4f}')
    return ema.eval()


def mixed(m, start, a):
    """weights between the untrained start (0) and the trained net (1)"""
    m = copy.deepcopy(m)
    with torch.no_grad():
        for p, q in zip(m.parameters(), start.parameters()): p.mul_(a).add_(q, alpha=1 - a)
    return m.eval()


class Piece:
    """ten minutes of a recording that stay on the disk"""
    def __init__(s, q, a): s.q, s.a, s.n = q, a, min(7500, len(q) - a)
    def __len__(s): return s.n
    def __getitem__(s, k): i, j, _ = k.indices(s.n); return s.q[s.a + i:s.a + j]


def part(negs, share, rng):
    """a share of every recording in pieces of ten minutes, for the second look"""
    return [Piece(q, a) for q in negs for a in range(0, len(q), 7500) if rng.random() < share and len(q) - a > 200]


def operating(words, similar, talk_, hours, far_rate=.3, near_rate=.03):
    """the limit that keeps both promises: at most .3 wrong wake-ups per hour of talk and 3 of 100 similar phrases"""
    return max(limit(talk_, hours, far_rate), float(np.quantile(similar, 1 - near_rate)) + 1e-3)


def main(low, o):
    set_piece(o['w']); F = Fast2(); d = f'{WORK}words/{tag(low)}/'; os.makedirs(d, exist_ok=True)
    S = pickle.load(open(d + ('speech.pkl' if o['packs'] == '3' else f"speech_{o['packs']}.pkl"), 'rb')); ctx = ctx_fn(); gen = generic(); rir = tuple(float(x) for x in o['rir'].split(',')) if o['rir'] else (None, .4)
    key = f"{o['far']}_{o['rir'] or 'd'}_{o['warp']}_{o['mask']}_{o['packs']}_{o['over']}_{o['seed']}" + (f"_w{o['w']}" if o['w'] != 40 else ''); neg_ = S['adv'] + gen
    if o['extra']: E_ = pickle.load(open(d + f"extra_{o['extra']}.pkl", 'rb')); neg_ = S['adv'] + E_ + gen
    out = []
    for nm, cl, n, sd, isneg in (('p', S['pos'], o['pos'], 1, False), ('a' + str(o['extra']), neg_, o['ha'], 3, True)):
        p = f"{d}scenes_{nm}{n}_{key}"
        if not os.path.exists(p + '.pt'): e = make2(cl, n, sd + 100 * o['seed'], isneg, F, ctx, p + '.npy', over=o['over'], far=o['far'], rir=rir, warp=o['warp'], mask=o['mask']); torch.save(e, p + '.pt'); say('scenes', nm)
        out.append((np.load(p + '.npy', mmap_mode='r'), torch.load(p + '.pt')))
    (Hp, Ep), (Ha, _) = out; negs, real = train_talk(low), real_places(low); EV = evaluation(F, low); dev = dev_talk(low); H = sum(map(len, dev)) * .08 / 3600; say('ready, pieces of', Hp.shape[1], 'steps', mem())
    ms = [fit2(FT(Top(F.enc.bake(low))), Hp, Ep, Ha, negs, dict(o, seed=o['seed'] * 10 + k), real) for k in range(o['tries'])]; m = average(ms) if len(ms) > 1 else ms[0]; res = {}
    for L_, look in (('first', None), ('both', 1)):
        if look and not o['second']: break
        if look:
            rng = np.random.default_rng(5); look = LK.train_second(m, torch.from_numpy(np.asarray(Hp)), torch.from_numpy(np.asarray(Ha)), part(negs, o['share'], rng)); say('second look')
        ln = np.concatenate([(lambda l: LK.judge(l, h, *look) if look else l)(stream(m, h)) for h in dev]); sc = {k: best(m, *v, look) for k, v in EV.items() if k != 'texts'}
        res[L_] = dict(talk=ln.astype('float16'), **sc)
    for a in [float(x) for x in o['blend'].split(',') if x]:
        q = mixed(m, FT(Top(F.enc.bake(low))), a); res[f'mix{a:g}'] = dict(talk=np.concatenate([stream(q, h) for h in dev]).astype('float16'), **{k: best(q, *v, None) for k, v in EV.items() if k != 'texts'})
    res['texts'] = EV.get('texts'); res['hours'] = H; r = f"{WORK}results/{tag(low)}__{o['name']}__{o['seed']}"; os.makedirs(WORK + 'results', exist_ok=True)
    pickle.dump(dict(res, opt=o, seconds=time.time() - T0), open(r + '.pkl', 'wb')); torch.save(dict(top=m.export(Top(F.enc.bake(low))).state_dict(), look=None if isinstance(look, int) else look), r + '.pt'); say('saved', mem()); line(r + '.pkl')


def line(p):
    r = pickle.load(open(p, 'rb')); w, n, s = os.path.basename(p)[:-4].split('__'); H = r['hours']
    for L_ in ('first', 'both'):
        if L_ not in r: continue
        x = r[L_]; ln = x['talk'].astype('float32'); sim = x.get('similar', np.zeros(1) - 20); t1 = limit(ln, H, .3); t2 = operating(None, sim, ln, H); g = lambda t, k: '/'.join(f"{(x[k + ' ' + q] >= t).mean() * 100:3.0f}" for q in exam.ROOMS)
        print(f"{w:12s} {n:12s} {s} {L_:5s} | talk limit {t1:5.2f}: kokoro {g(t1, 'kokoro')} super {g(t1, 'super')} similar {int((sim >= t1).sum())}/{len(sim)} | both promises {t2:5.2f}: kokoro {g(t2, 'kokoro')} super {g(t2, 'super')}  {r['seconds']:.0f}s", flush=True)


if __name__ == '__main__':
    o = dict(OPT)
    for a in sys.argv[2:]: k, v = a.split('='); o[k] = type(OPT[k])(v)
    say(sys.argv[1], {k: v for k, v in o.items() if v != OPT[k]}); main(sys.argv[1], o)
