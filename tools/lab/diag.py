"""Is it the voices or the rooms? Existing libraries hear three makers of voices in the same rooms.   python diag.py"""
from common import *
import numpy as np, soundfile as sf
from wwm import exam
from clips import load, path
from scipy.signal import fftconvolve
SR = 16000
def talk():
    return np.concatenate([sf.read(f'{D}base/ctx_{i}.opus', dtype='int16')[0] for i in (20, 21, 22)])[-SR * 1200:]
def more_rooms(clips, seed=11):
    """the parts of '3 m away' on their own: only the echo, only the noise; and the echo of the rooms used in training"""
    rng = np.random.default_rng(seed); A = np.load(MAIN + '/base_small/exam_rooms.npy').astype('float32'); B = np.load(D + 'base/rir.npy').astype('float32')
    noise = sf.read(MAIN + '/base_small/exam_noise.opus', dtype='float32')[0].reshape(4, -1); noise = [h / np.sqrt((h ** 2).mean()) for h in noise]
    out = {'echo only': [], 'noise only': [], 'training echo': []}
    for x in clips:
        x = x.astype('float32') / 32767; x = x - x.mean(); x = x * .063 / max(exam.level(x), 1e-5); x *= min(1, .95 / np.abs(x).max())
        y = np.concatenate([np.zeros(SR), x, np.zeros(int(1.5 * SR))]); y = np.pad(y, (0, -len(y) % 1280)); n, lv = len(y), exam.level(x)
        h = noise[rng.integers(4)]; q = int(rng.integers(0, len(h) - n)); nz = h[q:q + n] * lv * 10 ** (-15 / 20); quiet = rng.normal(0, lv * 10 ** (-30 / 20), n)
        for name, R_ in (('echo only', A), ('training echo', B)):
            z = fftconvolve(y, R_[rng.integers(len(R_))])[:n]; out[name].append(z * lv / exam.level(z[SR:SR + len(x)]) + quiet)
        out['noise only'].append(y + nz)
    return {r: [(np.clip(y, -1, 1) * 32767).astype('int16') for y in v] for r, v in out.items()}
if __name__ == '__main__':
    tv = talk(); tot = {}
    L = sorted(glob.glob(WORK + 'eng/*'))
    for d in L:
        run, w = os.path.basename(d).split('_', 1); w = w.replace('_', ' ')
        kinds = [k for k in (sys.argv[1].split(',') if len(sys.argv) > 1 else ('piper', 'kokoro', 'super')) if os.path.exists(path(k, w))]
        if not kinds: continue
        lim = [float(x) for x in re.findall(r'(-?[\d.]+)f', open(d + '/ww_limits.h').read())][1]
        for k in kinds:
            c, _ = load(k, w); r = exam.rooms([x.astype('float32') / 32767 for x in c], tv); r.update(more_rooms(c))
            res = {n: float((exam.listen(d + '/score.exe', v, 4) >= lim).mean() * 100) for n, v in r.items()}
            print(f'{run:9s}{w:13s}{k:7s}', '  '.join(f'{n} {v:3.0f}' for n, v in res.items()), flush=True)
            for n, v in res.items(): tot.setdefault((k, n), []).append(v)
    print('\nAVERAGE at NORMAL')
    for k in dict.fromkeys(kk for kk, _ in tot): print(f'{k:8s}', '  '.join(f'{n} {np.mean(v):.1f}' for (kk, n), v in tot.items() if kk == k))
