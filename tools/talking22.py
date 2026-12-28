"""More free conversation for the shared data: Earnings-22 by Rev (CC BY-SA 4.0), company calls from 47 countries.
python tools/talking22.py <base folder> <train|dev> <part> <parts>
compare/calls22.json fixes which call is used for what. The 30 "final" calls are only for the last comparison and are refused here."""
import json, os, subprocess, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R)
os.environ['WW_BASE'] = B = os.path.abspath(sys.argv[1]) + '/'
import numpy as np, torch
from wwm.core import FRAME, SR, Aug, Fast, long

kind, part, parts = sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
use = json.load(open(R + '/compare/calls22.json'))
assert kind in ('train', 'dev')
SOUND = 'https://media.githubusercontent.com/media/revdotcom/speech-datasets/main/earnings22/media/'
TEXT = 'https://raw.githubusercontent.com/revdotcom/speech-datasets/main/earnings22/transcripts/nlp_references/'
name = ('tr_c22s' if kind == 'train' else 'dev22s') + f'{part:02d}'
mx, F, said, at, out = np.load(B + 'feat_scale.npy'), Fast(), [], 0, []

for k, c in enumerate(use[kind][part::parts]):
    assert c not in use['final']
    subprocess.check_call(['curl', '-fsSL', '--retry', '4', '-o', '/tmp/a.mp3', f'{SOUND}{c}.mp3'])
    text = subprocess.check_output(['curl', '-fsSL', '--retry', '4', f'{TEXT}{c}.nlp'], text=True)
    raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-ss', '60', '-i', '/tmp/a.mp3', '-ac', '1', '-ar', str(SR), '-f', 's16le', '-'])
    x = np.frombuffer(raw, '<i2')
    x = x[:len(x) // FRAME * FRAME]
    assert np.abs(x[::50].astype('int32')).mean() > 20, 'silent file'
    h = long(F, x, None if kind == 'dev' or k % 2 == 0 else Aug(2200 + part * 50 + k))     # half of the training calls stay as recorded
    q = np.empty(h.shape, 'uint8')
    for a in range(0, len(h), 20000): q[a:a + 20000] = np.round(np.sqrt(np.clip(h[a:a + 20000].astype('float32') / mx, 0, 1)) * 255)
    words = ' '.join(l.split('|')[0].lower().replace("'", '').replace('-', ' ') for l in text.split('\n')[1:] if l)
    said.append([at, at + len(q), words])       # a call is left out when it contains the wake word
    at += len(q)
    out.append(q)
    print(c, round(len(x) / SR / 3600, 2), 'h', flush=True)
q = np.concatenate(out)
for k, a in enumerate(range(0, len(q), 200000)): np.savez_compressed(f'{B}{name}_{k}.npz', q[a:a + 200000])
json.dump({name: said}, open(f'{B}calls_{name}.json', 'w'))
