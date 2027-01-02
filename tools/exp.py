"""Many recipes for one word on one of GitHub's computers, compared on the same test sounds.   python tools/exp.py "hey robin|a"
Writes the scores of every recipe into out/. Nothing here is used by the website."""
import gzip, os, pickle, shutil, subprocess, sys, time
import numpy as np
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); L = R + '/labwork/'; t0 = time.time()
os.environ.update(WW_LAB=L, WW_MAIN=R, WW_BASE=R + '/base/', WW_VOICES=R + '/voices')
# every group starts with its own reference, because each computer makes its own voices. The second look is always on, as in the finished library
PLANS = {'a': ["name=base", "name=w64 w=64", "name=slow w=64 packs=slow", "name=uk w=64 packs=uk", "name=se w=64 packs=slow far=.6 rir=.65,.6", "name=base seed=1", "name=w64 w=64 seed=1"],
         'b': ["name=w64b w=64", "name=all w=64 packs=all far=.6 rir=.65,.6", "name=six w=64 packs=six", "name=sewm w=64 packs=slow far=.6 rir=.65,.6 warp=.12 mask=.3", "name=echo w=64 far=.6 rir=.65,.6"],
         'c': ["name=w64c w=64", "name=best w=64 loss=best", "name=full w=64 share=1", "name=long w=64 steps=1600", "name=two w=64 tries=2"],
         'd': ["name=w64d w=64", "looks w64d", "name=more w=64 pos=8000 ha=7200", "name=soft w=64 fa=.5", "name=hard w=64 fa=2"],
         'test': ["name=base steps=12 pos=128 ha=128 share=.02 blend=0.5", "name=slow w=64 packs=slow steps=12 pos=128 ha=128 share=.02 blend=0.5", "name=all w=64 packs=all far=.6 rir=.65,.6 steps=12 pos=128 ha=128 share=.02 blend=0.5", "name=best w=64 loss=best warp=.12 mask=.3 steps=12 pos=128 ha=128 share=.02 blend=0.5"],
         'test2': ["name=w64 w=64 steps=40 pos=400 ha=400 share=.05"],
         'test3': ["name=w64 w=64 steps=40 pos=400 ha=400 share=.05", "looks w64 pos=400 ha=400 share=.05 steps=60"]}
def step(*a):                                                   # every step in its own process, so that the memory is free again
    t = time.time(); r = subprocess.run([sys.executable, *a], cwd=R + '/tools/lab'); print(f'[{time.time() - t0:5.0f} s] {" ".join(a)[:110]}: {time.time() - t:.0f} s', flush=True); return r.returncode
def small(a, b):
    """a result without the quiet part of the talk: only its loudest moments can decide about the limits. 8 MB become about .1 MB"""
    r = pickle.load(open(a, 'rb'))
    for k, v in r.items():
        if isinstance(v, dict) and 'talk' in v: t = v['talk']; v['talk'] = np.where(t >= np.quantile(t[::7].astype("float32"), .99), t, np.float16(-20)).astype('float16')
    with gzip.open(b + '.gz', 'wb', 6) as f: pickle.dump(r, f, protocol=5)


if __name__ == '__main__':
    word, _, plan = sys.argv[1].partition('|'); todo = PLANS[plan]; os.makedirs(L + 'work', exist_ok=True); os.path.exists(L + 'base') or os.symlink(R + '/base', L + 'base'); n = str(os.cpu_count())
    bad = step('prep.py') + step('makewords.py', ','.join(['old'] + [k for k in ('slow', 'uk', 'six', 'all') if 'packs=' + k in ' '.join(todo)]), word, n) + step('clips.py', 'kokoro', word, n) + step('clips.py', 'super', word, n) + step('clips.py', 'piper', word, n) + step('clips.py', 'world', word, n) + step('alike.py', word, n)
    if bad: sys.exit('the sounds could not be made')
    for o in todo:
        if time.time() - t0 > 105 * 60: print('no time left for', o); continue
        bad += step('looks.py', word, *o.split()[1:]) if o.startswith('looks') else step('run.py', word, *o.split(), *([] if plan == 'test' else ['second=1', 'blend=0.5,0.75']))
        for f in os.listdir(L + 'work/results') if os.path.exists(L + 'work/results') else []:
            a = L + 'work/results/' + f
            if f.endswith('.pkl'): small(a, R + '/out/' + f); os.remove(a)
            elif f.endswith('.pt'): os.makedirs(R + '/models', exist_ok=True); shutil.move(a, R + '/models/' + f)        # the trained nets do not go into the repository
        for f in os.listdir(L + 'work/words/' + word.replace(' ', '_')):
            if f.startswith('scenes_') and ('slow' in f or 'uk' in f or 'six' in f or 'all' in f or '0.6' in f): os.remove(L + 'work/words/' + word.replace(' ', '_') + '/' + f)
    shutil.rmtree(R + '/voices/vits-piper-en_US-libritts_r-medium-uk', ignore_errors=True)                        # the store of voices stays as the website needs it
    sys.exit(bool(bad))
