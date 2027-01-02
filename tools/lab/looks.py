"""Different ways to train the second look, all behind the same first net.   python looks.py "hey robin" w64d [pos=4000 ha=3600 share=1 steps=1500]
In the library a moment counts as the word when L + .5 * v is over the limit: L is the best first score of the moment, v the answer of the second look.
plain: v learns alone to tell words from mistakes (as on main). fix: it learns what has to be added to L, so it works on the moments the first net gets wrong.
Saved are L and v of every moment, so any weight can be tried afterwards."""
from run import *
STEPS, AFTER, GAP = LK.STEPS, LK.AFTER, LK.GAP


class Wide(nn.Module):
    """the second look with half as many channels again"""
    def __init__(s, mean, std):
        super().__init__(); s.register_buffer('mean', mean); s.register_buffer('std', std); s.a = nn.Conv2d(80, 48, 1); s.o = nn.Linear(14 * 48, 1)
        s.b = nn.Sequential(nn.Dropout(.3), nn.Conv1d(240, 96, 3), nn.ReLU(), nn.Dropout(.3), nn.Conv1d(96, 96, 3, dilation=2), nn.ReLU(), nn.Dropout(.3), nn.Conv1d(96, 48, 3, dilation=2), nn.ReLU())
    forward = LK.Second.forward


def spans(l, start):
    """[first step, last step that still belongs to it] of every moment, as in LK.judge"""
    out = []; first = [g[0] for g in LK.moments(l, start)]; high = l >= start
    for t in first:
        last = t; e = t
        for u in range(t, len(l)):
            if high[u]: last = u
            elif u - last > GAP: break
            e = u
        out.append((t, e))
    return out


def moments_of(m, H, start, off=0):
    """windows and best first scores of the moments in scenes; at the first and at the best step"""
    X, L = [], []; S = LK.scenes(m, H); off = W - S.shape[1]
    for i in range(len(H)):
        for g in LK.moments(S[i], start):
            for t in dict.fromkeys(g):
                if t + off + AFTER < W: X.append(LK.window(H[i].numpy(), t + off).astype('float16')); L.append(S[i][g[1]])
    return X, L


def train(X1, L1, X0, L0, way, steps=1500, seed=0):
    X1, X0 = np.stack(X1), np.stack(X0); L1, L0 = np.array(L1, 'float32'), np.array(L0, 'float32'); q = np.concatenate([X1[::4], X0[::4]]).astype('float32'); torch.manual_seed(seed); rng = np.random.default_rng(seed)
    net = (Wide if 'wide' in way else LK.Second)(torch.from_numpy(q.mean((0, 1))[None, None]), torch.from_numpy(q.std((0, 1))[None, None] + 1e-3)); del q
    c = nn.Parameter(torch.tensor([float(np.median(L1) + np.median(L0)) / 2, 0.])); opt = torch.optim.AdamW([dict(params=net.parameters()), dict(params=[c], lr=1e-2, weight_decay=0.)], 1e-3, weight_decay=.01); sch = torch.optim.lr_scheduler.CosineAnnealingLR(opt, steps)
    y = torch.cat([torch.ones(64), torch.zeros(64)]); ema = copy.deepcopy(net); bce = TF.binary_cross_entropy_with_logits
    for k in range(steps):
        i, j = rng.integers(0, len(X1), 64), rng.integers(0, len(X0), 64); x = torch.from_numpy(np.concatenate([X1[i], X0[j]])).float(); L = torch.from_numpy(np.concatenate([L1[i], L0[j]])); v = net(x * (1 + .1 * torch.randn(128, 1, 1, 1)))
        loss = bce(v, y) if 'fix' not in way else bce(L - c[0] + LK.WEIGHT * v, y) if 'alone' not in way else .5 * bce(L - c[0] + LK.WEIGHT * v, y) + .5 * bce(LK.WEIGHT * v - c[1], y)
        loss.backward(); opt.step(); opt.zero_grad(); sch.step(); d = min(.995, (1 + k) / (10 + k))
        with torch.no_grad():
            for a, b in zip(ema.parameters(), net.parameters()): a.mul_(d).add_(b, alpha=1 - d)
    return (ema if 'ema' in way else net).eval()


@torch.no_grad()
def answers(net, X): return np.concatenate([net(torch.from_numpy(X[i:i + 500]).float()).numpy() for i in range(0, len(X), 500)]) if len(X) else np.zeros(0, 'float32')


def main2(low, name, pos=4000, ha=3600, share=1., steps=1500):
    set_piece(64); F = Fast2(); d = f'{WORK}words/{tag(low)}/'; S = pickle.load(open(d + 'speech.pkl', 'rb')); ctx = ctx_fn(); gen = generic(); o = dict(OPT, pos=int(pos), ha=int(ha)); p = f'{MAIN}/models/{tag(low)}__{name}__0.pt'
    top = Top(F.enc.bake(low)); top.load_state_dict(torch.load(p if os.path.exists(p) else f'{WORK}results/{tag(low)}__{name}__0.pt', weights_only=False)['top']); m = FT(top).eval()
    def scenes_(seed, far=0., rir=(None, .4)):
        out = []
        for nm, cl, n, sd, isneg in (('p', S['pos'], o['pos'], 1, False), ('a', S['adv'] + gen, o['ha'], 3, True)):
            q = f"{d}scenes_{nm}{n}_{far}_{'d' if rir[0] is None else 'r'}_0.0_0.0_3_{o['over']}_{seed}_w64"
            if not os.path.exists(q + '.pt'): torch.save(make2(cl, n, sd + 100 * seed, isneg, F, ctx, q + '.npy', over=o['over'], far=far, rir=rir), q + '.pt'); say('scenes', nm, seed, far)
            out.append(torch.from_numpy(np.asarray(np.load(q + '.npy', mmap_mode='r'))))
        return out
    negs = [q if float(share) == 1 else Piece(q, 0) for q in train_talk(low)][:None if float(share) == 1 else 6]; EV = evaluation(F, low); dev = dev_talk(low); H = sum(map(len, dev)) * .08 / 3600; say('ready', mem())
    ls = [stream(m, h) for h in negs]; start = limit(np.concatenate(ls), sum(map(len, ls)) * .08 / 3600, 40); say('first scores of all talk, start', round(start, 2))
    N = [(LK.window(h, t + j).astype('float16'), l[g[1]], r) for h, l in zip(negs, ls) for g in LK.moments(l, start) for r in [np.random.default_rng(g[0]).random()] for t in dict.fromkeys(g) for j in (-1, 0, 1)]; say(len(N), 'windows of talk', mem())
    Hp, Ha = scenes_(0); P, A = moments_of(m, Hp, start), moments_of(m, Ha, start); del Hp, Ha; Hp, Ha = scenes_(7); P2, A2 = moments_of(m, Hp, start), moments_of(m, Ha, start); del Hp, Ha
    Hp, Ha = scenes_(8, .6, (.65, .6)); P3, A3 = moments_of(m, Hp, start), moments_of(m, Ha, start); del Hp, Ha; say('words', len(P[0]), len(P2[0]), len(P3[0]), 'sound-alikes', len(A[0]), len(A2[0]), len(A3[0]), mem())
    # the moments of every test, once
    T = {}
    for k, h, n in [('talk', h, None) for h in dev] + [(k, v[0], v[1]) for k, v in EV.items() if k != 'texts']:
        l = stream(m, h); b = l.copy(); sp = spans(l, start); X = np.stack([LK.window(h, t) for t, _ in sp]).astype('float16') if sp else np.zeros((0, STEPS, 80, 5), 'float16'); R = T.setdefault(k, dict(X=[], rows=[], n=0, steps=0, first=[])); base = R['n']
        for t, e in sp: b[t:min(t + AFTER, e + 1)] = -99.; b[t + AFTER:t + AFTER + 1] = l[t:t + AFTER + 1].max() if t + AFTER <= e else -99.
        if n is None: R['rows'] += [(base + q, R['steps'] + t, b[t:e + 1].max()) for q, (t, e) in enumerate(sp)]; R['steps'] += len(l)
        else:                                                                               # which moments reach into which clip, and their best score inside it
            a = np.cumsum(n) - n; R['first'] = np.array([l[x + 12:x + y].max() for x, y in zip(a, n)], 'float32')
            for c, (x, y) in enumerate(zip(a, n)):
                for q, (t, e) in enumerate(sp):
                    i, j = max(t, x + 12), min(e + 1, x + y)
                    if i < j and b[i:j].max() > -50: R['rows'].append((base + q, c, b[i:j].max()))
        R['X'].append(X); R['n'] += len(X)
    for R in T.values(): R['X'] = np.concatenate(R['X'])
    say('tests ready', {k: R['n'] for k, R in T.items()}, mem()); res = dict(look=dict(hours=H, start=start, texts=EV.get('texts'), rows={k: np.array(R['rows'], 'float32').reshape(-1, 3) for k, R in T.items()}, clips={k: R['first'] for k, R in T.items() if k != 'talk'}, v={}), hours=H)
    some = [x for x in N if x[2] < .3]
    for way, ps, as_, ns in (('plain some', P, A, some), ('plain', P, A, N), ('fix', P, A, N), ('fix alone', P, A, N), ('fix alone ema', P2, A2, N), ('fix alone ema far', tuple(a + b for a, b in zip(P2, P3)), tuple(a + b for a, b in zip(A2, A3)), N), ('plain ema far', tuple(a + b for a, b in zip(P2, P3)), tuple(a + b for a, b in zip(A2, A3)), N), ('fix alone ema far wide', tuple(a + b for a, b in zip(P2, P3)), tuple(a + b for a, b in zip(A2, A3)), N)):
        net = train(ps[0], ps[1], [x[0] for x in ns] + as_[0], [x[1] for x in ns] + as_[1], way, int(steps), 1); res['look']['v'][way] = {k: answers(net, R['X']).astype('float16') for k, R in T.items()}; say(way)
    os.makedirs(WORK + 'results', exist_ok=True); pickle.dump(res, open(f'{WORK}results/{tag(low)}__looks__0.pkl', 'wb')); say('saved')


if __name__ == '__main__': main2(sys.argv[1], sys.argv[2], **dict(a.split('=') for a in sys.argv[3:]))
