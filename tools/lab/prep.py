"""One time: the packed features as plain files, so that they can be read from the disk instead of memory."""
from common import *
import numpy as np, time
t0 = time.time(); os.makedirs(WORK + 'feat', exist_ok=True); tot = 0
names = sorted({os.path.basename(f).rsplit('_', 1)[0] for f in glob.glob(D + 'base/*.npz')})
for n in names:
    fs = sorted(glob.glob(f'{D}base/{n}_*.npz'), key=lambda f: int(f.rsplit('_', 1)[1][:-4])); out = f'{WORK}feat/{n}.npy'
    if os.path.exists(out): tot += len(np.load(out, mmap_mode='r')); continue
    parts = []
    with open(out + '.tmp', 'wb') as g:
        L = 0
        for f in fs: a = np.load(f)['arr_0']; assert a.dtype == np.uint8 and a.shape[1:] == (80, 5), (f, a.dtype, a.shape); L += len(a)
        np.lib.format.write_array_header_1_0(g, dict(descr='|u1', fortran_order=False, shape=(L, 80, 5)))
        for f in fs: g.write(np.load(f)['arr_0'].tobytes())
    os.replace(out + '.tmp', out); tot += L; print(n, L, round(L * .08 / 3600, 1), 'h', round(time.time() - t0), 's', flush=True)
print('total', round(tot * .08 / 3600, 1), 'h')
