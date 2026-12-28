"""The second look: a small net that follows the features of the shared half. Its answer only counts when the per-word half has fired,
so it can learn from exactly the mistakes that the first one makes. The C++ engine does the same (follow and judge in ww_engine.cpp)."""
from .train import *
STEPS, AFTER, GAP, WEIGHT = 24, 2, 12, .5            # steps it sees, how many of them after the moment, the pause that ends a moment, how much its answer counts


class Second(nn.Module):
    def __init__(s, mean, std):
        super().__init__()
        s.register_buffer('mean', mean); s.register_buffer('std', std)
        s.a = nn.Conv2d(80, 32, 1)
        s.b = nn.Sequential(nn.Dropout(.3), nn.Conv1d(160, 64, 3), nn.ReLU(), nn.Dropout(.3), nn.Conv1d(64, 64, 3, dilation=2), nn.ReLU(), nn.Dropout(.3), nn.Conv1d(64, 32, 3, dilation=2), nn.ReLU())
        s.o = nn.Linear(14 * 32, 1)
    def forward(s, x):                               # (N, 24, 80, 5)
        x = torch.relu(s.a(((x - s.mean) / s.std).permute(0, 2, 1, 3)))
        return s.o(s.b(x.permute(0, 1, 3, 2).flatten(1, 2)).flatten(1))[:, 0]


def window(h, t):                                    # what it sees for a moment that begins at step t
    a = t + AFTER - STEPS + 1
    w = np.zeros((STEPS, 80, 5), 'float32')
    b = h[max(a, 0):min(len(h), a + STEPS)]
    w[max(0, -a):max(0, -a) + len(b)] = b
    return w


def moments(l, start):                               # [first step, best step] of every group of high scores
    out, last = [], -99
    for t in np.flatnonzero(l >= start):
        if t - last > GAP: out.append([t, t])
        elif l[t] > l[out[-1][1]]: out[-1][1] = t
        last = t
    return out


@torch.no_grad()
def scenes(m, H): return np.concatenate([m(H[i:i + 200].float()).numpy() for i in range(0, len(H), 200)])


def train_second(m, Hp, Ha, negs, steps=1500, seed=0):
    """m: the finished per-word half; Hp, Ha: scenes with the word and with sound-alikes; negs: other talking -> (start, net)"""
    ls = [stream(m, h) for h in negs]
    start = limit(np.concatenate(ls), sum(map(len, ls)) * .08 / 3600, 40)
    X0 = [window(h, t + j) for h, l in zip(negs, ls) for g in moments(l, start) for t in dict.fromkeys(g) for j in (-1, 0, 1)]
    def places(H):
        L = scenes(m, H); off = W - L.shape[1]
        return [window(H[i].numpy(), t + off) for i in range(len(H)) for g in moments(L[i], start) for t in dict.fromkeys(g) if t + off + AFTER < W]
    X1, X0 = [np.stack(x).astype('float16') for x in (places(Hp), X0 + places(Ha))]
    q = np.concatenate([X1[::4], X0[::4]]).astype('float32')
    torch.manual_seed(seed); rng = np.random.default_rng(seed)
    net = Second(torch.from_numpy(q.mean((0, 1))[None, None]), torch.from_numpy(q.std((0, 1))[None, None] + 1e-3))
    opt = torch.optim.AdamW(net.parameters(), 1e-3, weight_decay=.01); sch = torch.optim.lr_scheduler.CosineAnnealingLR(opt, steps)
    y = torch.cat([torch.ones(64), torch.zeros(64)])
    for _ in range(steps):
        x = torch.from_numpy(np.concatenate([X1[rng.integers(0, len(X1), 64)], X0[rng.integers(0, len(X0), 64)]])).float()
        loss = TF.binary_cross_entropy_with_logits(net(x * (1 + .1 * torch.randn(128, 1, 1, 1))), y)
        loss.backward(); opt.step(); opt.zero_grad(); sch.step()
    return start, net.eval()


@torch.no_grad()
def judge(l, h, start, net):
    """first scores l and features h of one recording -> the scores that the library gives"""
    r = l.copy(); first = [g[0] for g in moments(l, start)]
    high = l >= start
    v = net(torch.from_numpy(np.stack([window(h, t) for t in first]))).numpy() if first else []
    for k, t in enumerate(first):
        last = t                                     # the moment goes on until the score was low for more than GAP steps
        for u in range(t, len(l)):
            if high[u]: last = u
            elif u - last > GAP: break
            r[u] = start if u < t + AFTER else (l[t:u + 1].max() if u == t + AFTER else l[u]) + WEIGHT * np.clip(v[k], -15, 15)
    return r
