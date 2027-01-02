"""What I want to try, each as a switch. Everything off is the recipe on main today."""
from kit import *
from wwm.lkt import augment as A
from wwm import core


def far_rooms(r, rng, lo=-13., hi=2.):
    """Real room echoes, moved further from the microphone: the direct sound gets weaker than its echo, and the echo a bit longer or shorter.
    (the two changes of N. Bryan, 'Impulse response data augmentation', 2020)"""
    r = r.copy(); n = r.shape[1]; t = np.arange(n) / SR
    for h in r:
        k = int(np.argmax(np.abs(h))); a, b = max(0, k - 16), min(n, k + 40)
        h[b:] *= np.exp(-np.maximum(0, t[b:] - t[b]) * rng.uniform(-3., 6.))                 # the echo dies later or sooner
        d, e = (h[a:b] ** 2).sum(), (h[b:] ** 2).sum() + 1e-12; now = 10 * np.log10(d / e + 1e-12); want = rng.uniform(lo, hi)
        if want < now: w = np.hanning(b - a + 2)[1:-1]; g = 10 ** ((want - now) / 20); h[a:b] *= 1 - w * (1 - g) if g > .02 else 1 - w
        h /= np.abs(h).max() + 1e-9
    return r


class Aug2:
    """core.Aug, with rooms further away, and more often a room at all"""
    def __init__(s, seed=0, far=0., p_rir=None, **kw):
        if core._noise is None: core._noise = np.load(noise_file(), mmap_mode='r')
        s.noise = Noise(core._noise); rng = np.random.default_rng(seed + 77); r = np.load(BASE + 'rir.npy').astype('float32')
        if far: r = np.concatenate([r] + [far_rooms(r, rng) for _ in range(3)]); w = np.r_[np.full(201, (1 - far) / 201), np.full(603, far / 603)]; r = r[rng.choice(len(r), 4000, p=w / w.sum())]
        s.r = torch.from_numpy(r); c = {**dict(snr_db=(-3., 28.), p_quiet=.12), **kw}
        if p_rir is not None: c['p_rir'] = p_rir
        s.cfg = A.robust_aug(**c); s.g = torch.Generator().manual_seed(seed); torch.manual_seed(seed)
    def __call__(s, b): return A.augment(b, s.cfg, s.noise, s.r, babble=torch.roll(b, 1, 0) if len(b) > 1 else None, gen=s.g, noise_only=None)[0]


def noise_file():
    p = WORK + 'noise.npy'
    if not os.path.exists(p): np.save(p, (opus('noise').astype('float32') / 32767).astype('float16'))
    return p
class Noise:
    """like augment.GpuNoise, read from the disk"""
    def __init__(s, x): s.x = x
    def sample(s, n, L, gen=None):
        st = torch.randint(0, len(s.x) - L, (n,), generator=gen).tolist(); return torch.from_numpy(np.stack([np.asarray(s.x[a:a + L], 'float32') for a in st]))


_fb = {}
def mel_warp(F, wav, rng, width):
    """the same voice with a longer or shorter throat: the frequency axis is stretched by a few percent for every scene"""
    if not _fb:
        fb = F.fb.numpy(); f = np.arange(len(fb))
        for i, a in enumerate(np.linspace(1 - width, 1 + width, 13)): _fb[i] = torch.from_numpy(np.stack([np.interp(f * a, f, fb[:, m]) for m in range(fb.shape[1])], 1).astype('float32') * a)
    x = TF.pad(wav, (352, 0)).unfold(1, 512, 160) * F.win; p = torch.fft.rfft(x); p = p.real ** 2 + p.imag ** 2
    return F.fe.compress(torch.stack([p[i] @ _fb[int(rng.integers(13))] for i in range(len(p))]))


@torch.no_grad()
def lower2(F, wav, rng, warp=0., mask=0.):
    n = wav.shape[1] // FRAME; m = (mel_warp(F, wav, rng, warp) if warp else F.mel(wav))[:, :n * 8]
    if mask:                                              # small holes in pitch and time (SpecAugment), so that no single detail decides
        lowv = m.amin((1, 2))
        for i in range(len(m)):
            if rng.random() < mask:
                for _ in range(int(rng.integers(1, 3))): a = int(rng.integers(0, 34)); m[i, :, a:a + int(rng.integers(2, 7))] = lowv[i]
                for _ in range(int(rng.integers(0, 3))): a = int(rng.integers(0, n * 8 - 12)); m[i, a:a + int(rng.integers(3, 9))] = lowv[i]
    return F.low(F.stem(m.transpose(1, 2)[:, None])).permute(0, 3, 1, 2)[:, :n]


def make2(cl, n, seed, neg, F, ctx, out, bs=64, over=0., far=0., rir=(None, .4), warp=0., mask=0., weights=None):
    """train.make with the switches; the scenes go to a file"""
    rng = np.random.default_rng(seed); r2 = np.random.default_rng(seed + 9)
    aus = [Aug2(seed, far, rir[0]), Aug2(seed + 500, far, rir[1], p_noise=.65, snr_db=(-3., 35.))]
    H = np.lib.format.open_memmap(out, 'w+', 'float16', (n, W, 80, 5)); E = np.zeros(n, 'int64'); cum = None if weights is None else np.cumsum(weights) / np.sum(weights)
    for k in range(0, n, bs):
        pick = lambda: int(rng.integers(len(cl))) if cum is None else int(np.searchsorted(cum, rng.random()))
        b = [scene(rng, cl[pick()], ctx, neg, over) for _ in range(min(bs, n - k))]
        x = aus[k // bs % 2](torch.from_numpy(np.stack([q[0] for q in b]))); H[k:k + len(b)] = squeeze((lower2(F, x, r2, warp, mask) if warp or mask else F.lower(x)).numpy()); E[k:k + len(b)] = [q[1] for q in b]
    H.flush(); return torch.from_numpy(E)
