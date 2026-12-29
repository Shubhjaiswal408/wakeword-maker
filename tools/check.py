"""The exam on a finished library.   python tools/check.py HeyNova_WakeWord [folder]   ->   out/HeyNova_WakeWord.json"""
import json, os, re, subprocess, sys, zipfile, glob
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [R]


def main(name, folder=R + '/libraries'):
    from wwm import exam
    from wwm.core import opus, SR
    w = f'{R}/out/{name}'
    os.makedirs(w, exist_ok=True)
    zipfile.ZipFile(f'{folder}/{name}.zip').extractall(w)
    s = glob.glob(w + '/*/src')[0]
    ns = re.search(r'WW_NS (ww_\w+)|namespace\s+(ww_\w+)', open(s + '/ww_engine.h').read())
    subprocess.check_call(['g++', '-O2', '-I' + s, f'-DWW_NS={ns[1] or ns[2]}', R + '/tools/score.cpp', s + '/ww_engine.cpp', '-o', w + '/score'])
    lim = [float(x) for x in re.findall(r'([-\d.]+)f', open(s + '/ww_limits.h').read())]
    phrase = json.load(open(f'{folder}/{name}.json'))['phrase']
    r = exam.take(phrase.lower(), w + '/score', lim, opus('ctx')[-SR * 1200:], os.cpu_count())
    r.pop('voices')
    subprocess.check_call(['rm', '-r', w])
    json.dump(dict(r, phrase=phrase, limits=lim), open(f'{R}/out/{name}.json', 'w'))
    print(phrase, r['heard'], 'similar', r['similar'])


if __name__ == '__main__': main(*sys.argv[1:])
