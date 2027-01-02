"""Training voices for a word, five recipes: 'old' = as on main, 'slow' = the same voices and phrases, also spoken slowly, 'uk' = slow and more British, 'six' = slow and more voices, 'all' = all of it.   python makewords.py old,slow "hey robin,robot" [workers]"""
from common import *
import numpy as np, pickle, time, zlib


def jobs(low):
    """the five sets of clips that make.py asks for"""
    from wwm import voices
    alike, sp = voices.sound_alikes(low), voices.spellings(low); daily, gauge = voices.neighbours(low), voices.neighbours(low, gauge=True)
    if not daily: gauge = [x for x in dict.fromkeys(alike) if voices.gauged(x)]; alike = [x for x in alike if not voices.gauged(x)]
    return bool(daily), bool(gauge), [(sp, 1800, 1, 'train'), (alike, 900 if daily else 1800, 2, 'train'), (daily or alike, 1200 if daily else 1, 3, 'train'), (sp, 600, 5, 'test'), (gauge or alike, 300 if gauge else 1, 7, 'test')]


class Slow:
    """numpy's random numbers, but where voices.speak asks for a speed (.75 to 1.35) it gets .5 to 1.3, every tempo equally often"""
    def __init__(s, r): s.r = r
    def __getattr__(s, k): return getattr(s.r, k)
    def uniform(s, a, b):
        u = s.r.uniform(a, b); return .5 * (1.3 / .5) ** ((u - a) / (b - a)) if (a, b) == (.75, 1.35) else u


def more_voices():
    """two more packs of Piper (Indian, Scottish and British speakers) and 96 blended voices of another maker"""
    from wwm import voices
    a = [(voices.M_EN[0][:3], .38), (voices.M_EN[1][:3], .14), (voices.M_EN[2][:3], .11), (('vits-piper-en_US-arctic-medium', 'en_US-arctic-medium', 18), .11), (('vits-piper-en_GB-aru-medium', 'en_GB-aru-medium', 12), .06)]; s = 'sherpa-onnx-supertonic-3-tts-int8-2026-05-11'
    return [(*x, p) for x, p in a] + [(s, 'mix-train', 96, .2), (s, 'mix-test', 20, .2)]


def uk_voices():
    """the 904 American speakers also read with British sounds. Their pack never learned the short o of "robot", it gets the closest one it knows"""
    from wwm import voices, languages
    d, f, n, p = voices.M_EN[0]; u = d + '-uk'; t = voices.T + u + '/tokens.txt'
    if not os.path.exists(voices.T + u + '/ready-uk'):
        languages.retune(voices.T + d, voices.T + u, 'en-gb-x-rp'); q = dict(l.rsplit(' ', 1) for l in open(t, encoding='utf8').read().split('\n') if l.strip()); q['\u0252'] = q['\u0254']
        open(t, 'w', encoding='utf8', newline='\n').write('\n'.join(f'{a} {b}' for a, b in q.items()) + '\n'); open(voices.T + u + '/ready-uk', 'w').close()
    return [(d, f, n, p - .22), (u, f, n, .22)] + voices.M_EN[1:]


def all_voices():
    """both: more British sounds and more makers"""
    return [(*x[:3], p) for x, p in zip(uk_voices(), (.24, .16, .14, .10))] + more_voices()[3:]


def make(low, kind, workers):
    from wwm import voices
    p = f'{WORK}words/{low.replace(" ", "_")}/speech{"" if kind == "old" else "_" + kind}.pkl'
    if os.path.exists(p): return
    os.makedirs(os.path.dirname(p), exist_ok=True); t = time.time(); daily, hasg, sets = jobs(low); real = np.random.default_rng
    if kind != 'old': np.random.default_rng = lambda seed=None: Slow(real(seed))
    few = voices.M_EN
    if kind == 'six': voices.M_EN = more_voices()
    if kind == 'uk': voices.M_EN = uk_voices()
    if kind == 'all': voices.M_EN = all_voices()
    try: pos, adv, day, test, near = voices.speak(sets, workers)
    finally: np.random.default_rng = real; voices.M_EN = few
    pickle.dump(dict(pos=pos, adv=adv + day, test=test, near=near if hasg else [], daily=daily), open(p + '.tmp', 'wb'), protocol=5); os.replace(p + '.tmp', p)
    print(kind, low, len(pos), len(adv), len(day), len(test), len(near), f'mean length {np.mean([len(x) for x in pos]) / 16000:.2f} s, 5% {np.quantile([len(x) for x in pos], .05) / 16000:.2f} 95% {np.quantile([len(x) for x in pos], .95) / 16000:.2f}', round(time.time() - t), 's', flush=True)


if __name__ == '__main__':
    for w in sys.argv[2].split(','):
        for k in sys.argv[1].split(','): make(w.strip(), k, int(sys.argv[3]) if len(sys.argv) > 3 else 4)
