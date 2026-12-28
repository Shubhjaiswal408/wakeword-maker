"""Prepares one more language for the wake word maker. Runs once per language.
python tools/language.py <FLEURS code, such as hi_in> <base folder> <out folder>
Speech: FLEURS by Google (CC BY 4.0), read sentences by many people. Three parts that share no recordings:
trlang = training, langlim = setting the limits, langtest = only for the report."""
import csv, io, json, os, re, subprocess, sys, tarfile, urllib.request, zlib
from collections import Counter
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R)
code, B, OUT = sys.argv[1], os.path.abspath(sys.argv[2]) + '/', os.path.abspath(sys.argv[3]) + '/'
assert re.fullmatch('[a-z]{2,3}_[a-z0-9]{2,4}', code)
os.environ['WW_BASE'] = B
import numpy as np, soundfile as sf, torch
from wwm.core import FRAME, SR, Aug, Fast

os.makedirs(OUT, exist_ok=True)
mx, F = np.load(B + 'feat_scale.npy'), Fast()
HOURS = {'trlang': 5.0, 'langlim': 2.0, 'langtest': 2.5}
from wwm.core import long

sound, text = {'train': [], 'dev': [], 'test': []}, {}
with urllib.request.urlopen(f'https://storage.googleapis.com/xtreme_translations/FLEURS102/{code}.tar.gz') as u, tarfile.open(fileobj=u, mode='r|gz') as t:
    for m in t:
        if not m.isfile(): continue
        d = t.extractfile(m).read()                     # read in memory, nothing from the archive is written to disk
        if m.name.endswith('.tsv'):
            for row in csv.reader(io.StringIO(d.decode('utf8')), delimiter='\t', quoting=csv.QUOTE_NONE): text[row[1]] = row[3]
        elif m.name.endswith('.wav'):
            x, r = sf.read(io.BytesIO(d), dtype='float32')      # these files hold decimal numbers, reading them as whole numbers gives silence
            if r == SR and x.ndim == 1: sound[m.name.split('/')[-2]].append((m.name.split('/')[-1], x))
print({k: round(sum(len(x) for _, x in v) / SR / 3600, 2) for k, v in sound.items()}, 'hours', flush=True)
train, other = sorted(sound['train']), sorted(sound['dev'] + sound['test'])
said = lambda f: ' '.join(text.get(f, '').lower().split())
test_text = {said(f) for f, _ in other}                 # FLEURS repeats sentences: a sentence of the test never appears in training
train = [c for c in train if said(c[0]) not in test_text]
side = lambda c: zlib.crc32(said(c[0]).encode()) % 2 == 0   # the same sentence is never in both
parts = {}
for name, pool in (('trlang', train), ('langlim', [c for c in other if side(c)]), ('langtest', [c for c in other if not side(c)])):
    got, n = [], 0
    for c in pool:
        if n > HOURS[name] * 3600 * SR: break
        got.append(c)
        n += len(c[1])
    parts[name] = got
calls, count = {}, Counter(w for f, _ in train + other for w in set(re.findall(r'[^\W\d_](?:[^\W\d_]|[\u0300-\u036f\u0900-\u0dff])*', said(f))))
for name, clips in parts.items():
    x, calls[name], at = [], [], 0
    for f, c in clips:
        c = c[:len(c) // FRAME * FRAME]
        c = np.clip(c / (np.abs(c).max() + 1e-6) * 16000, -32000, 32000).astype('int16')
        calls[name].append([at, at + len(c) // FRAME, said(f)])
        at += len(c) // FRAME
        x.append(c)
    x = np.concatenate(x)
    h = []
    for k, a in enumerate(range(0, len(x), SR * 960)):  # 16 minutes at a time; a third of the training part stays as recorded
        h.append(long(F, x[a:a + SR * 960], None if name != 'trlang' or k % 3 == 0 else Aug(700 + k)))
    h = np.concatenate(h)
    q = np.empty(h.shape, 'uint8')
    for a in range(0, len(h), 20000): q[a:a + 20000] = np.round(np.sqrt(np.clip(h[a:a + 20000].astype('float32') / mx, 0, 1)) * 255)
    for k, a in enumerate(range(0, len(q), 100000)): np.savez_compressed(f'{OUT}{"tr_lang" if name == "trlang" else name}_{k}.npz', q[a:a + 100000])
    assert q[::50].reshape(len(q[::50]), -1).mean(1).std() > 1, 'the sound is silent'
    print(name, round(len(q) * .08 / 3600, 2), 'hours', flush=True)
calls['tr_lang'] = calls.pop('trlang')
json.dump(dict(code=code, calls=calls, words=[w for w, _ in count.most_common(6000)]), open(OUT + 'lang.json', 'w'), ensure_ascii=False)
