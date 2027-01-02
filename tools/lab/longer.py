"""Pieces as long as the net's memory. The first steps only fill the memory (no gradient), so it costs little more than before."""
from ideas import *
import wwm.train as TR, wwm.ft as FTM, ideas as ID, ctypes
if os.name == 'nt': import ctypes.wintypes as wt


class Fast2(Fast):
    """the same features, in smaller bites: a quarter of the memory"""
    def lower(s, wav): return torch.cat([super(Fast2, s).lower(wav[i:i + 16]) for i in range(0, len(wav), 16)])


def set_piece(w):
    """scene(), make2() and the training all take the length from their own module"""
    for m in (TR, ID, FTM, LK, sys.modules['__main__']):
        if hasattr(m, 'W'): m.W = w


def _half(s, x, past, drop):
    if s.pr: x = torch.relu(s.pn(x @ s.pw))
    p = TF.pad(x, (0, 0, 1, 1)); x2 = s.fn(p[:, :, :5] * s.fw[0] + p[:, :, 1:6] * s.fw[1] + p[:, :, 2:] * s.fw[2]); m = x2.mean(2); T = m.shape[1]; d = s.dil
    q = TF.pad(m, (0, 0, 2 * d, 0)) if past is None else torch.cat([past, m], 1)
    y = TF.silu(s.tn(q[:, :T] * s.tw[0] + q[:, d:T + d] * s.tw[1] + q[:, 2 * d:] * s.tw[2])) @ s.cw
    if drop is not None: y = y * drop
    return torch.relu((x2 if s.trans else x + x2) + y[:, :, None]), m


def with_memory(ft, h, K, cut):
    """ft(h, last=K); the first `cut` steps only fill the memory"""
    x = h.permute(0, 1, 3, 2); a, b = x[:, :cut], x[:, cut:]
    for s in ft.b:
        drop = (torch.rand(len(h), 1, s.cw.shape[1]) > .1) / .9 if ft.training else None
        with torch.no_grad(): a, ma = _half(s, a, None, drop)
        b, _ = _half(s, b, ma[:, -2 * s.dil:], drop)
    y = torch.cat([a[:, -4:], b], 1); y = TF.conv2d(TF.pad(y.permute(0, 3, 2, 1), (0, 0, 2, 2)), ft.dw, groups=y.shape[3]).permute(0, 3, 2, 1)
    f = torch.relu(ft.hn(y @ ft.hw)).mean(2) @ ft.ow + ft.ob; return ft.hd(f[:, -(K + N_CTX - 1):])


if os.name == 'nt':
  class PMC(ctypes.Structure): _fields_ = [('cb', wt.DWORD), ('PageFaultCount', wt.DWORD)] + [(n, ctypes.c_size_t) for n in ('a', 'b', 'c', 'd', 'e', 'f', 'now', 'top')]
def mem():
    if os.name != 'nt': import resource; return f'(highest memory {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e3:.0f} MB)'
    p = PMC(); p.cb = ctypes.sizeof(p); g = ctypes.windll.psapi.GetProcessMemoryInfo; g.argtypes = [wt.HANDLE, ctypes.c_void_p, wt.DWORD]; k = ctypes.windll.kernel32.GetCurrentProcess; k.restype = wt.HANDLE; g(k(), ctypes.byref(p), p.cb); return f'(memory {p.now / 1e6:.0f} MB, highest {p.top / 1e6:.0f})'


if __name__ == '__main__':
    F, F2 = Fast(), Fast2(); m = FT(Top(F.enc.bake('hey robin'))).eval(); x = torch.randn(40, FRAME * 64) * .05; h = F.lower(x); print('smaller bites, largest difference', float((F2.lower(x) - h).abs().max()))
    with torch.no_grad(): print('memory trick, largest difference', float((with_memory(m, h, 24, 24) - m(h, last=24)).abs().max()))
    m.train(); h = h[:32]; t = lambda f: (f(), time.perf_counter(), [f() for _ in range(4)], time.perf_counter())
    for nm, f in (('40 steps', lambda: m(h[:, -40:], last=24).sum().backward()), ('64 steps', lambda: m(h, last=24).sum().backward()), ('64 steps, 24 only memory', lambda: with_memory(m, h, 24, 24).sum().backward())): r = t(f); print(f'{nm}: {(r[3] - r[1]) / 4 * 1000:.0f} ms')
    a = [p.grad.clone() for p in m.parameters()]; m.eval(); g = []
    for f in (lambda: m(h, last=24), lambda: with_memory(m, h, 24, 24)): m.zero_grad(); TF.softplus(f()).mean().backward(); g.append(torch.cat([p.grad.flatten() for p in m.parameters()]))
    print('direction of the learning step against the full one (1 = same):', round(float(TF.cosine_similarity(g[0], g[1], 0)), 4), mem())
