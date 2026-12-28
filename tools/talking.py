"""Adds free conversation (company calls, Earnings-21 by Rev, CC BY-SA 4.0) to the shared data. Runs once.
python tools/talking.py <base folder>
Uses only the 14 calls that the comparison with WakeNet never touches (compare/calls.txt): 10 for training, 4 for setting the limits."""
import json, os, subprocess, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R)
os.environ['WW_BASE'] = B = os.path.abspath(sys.argv[1]) + '/'
import numpy as np, torch
from wwm.core import FRAME, SR, Aug, Fast

SRC = 'https://raw.githubusercontent.com/revdotcom/speech-datasets/c05ab6fd8b4b627d123c922a22a39e993dd37635/earnings21/'
SETS = {'convtest': '4346818 4366429 4384198 4394084', 'tr_conv': '4359732 4363614 4365024 4374910 4375653 4382825 4384683 4385939 4387865 4397829'}
mx = np.load(B + 'feat_scale.npy')
used = open(R + '/compare/calls.txt').read().split()
F, words = Fast(), {}


def long(x, aug=None, win=375, ctx=75, bs=8):
    """one long recording -> features; the windows overlap so that the encoder has heard what came before"""
    n, out = len(x) // FRAME, np.zeros((len(x) // FRAME, 80, 5), 'float16')
    starts = list(range(0, n, win))
    for k in range(0, len(starts), bs):
        b = np.zeros((len(starts[k:k + bs]), (win + ctx) * FRAME), 'float32')
        for j, q in enumerate(starts[k:k + bs]):
            y = x[max(0, q - ctx) * FRAME:min(n, q + win) * FRAME].astype('float32') / 32767
            s = (ctx - (q - max(0, q - ctx))) * FRAME
            b[j, s:s + len(y)] = y
        t = torch.from_numpy(b)
        h = F.lower(aug(t) if aug else t).numpy()
        for j, q in enumerate(starts[k:k + bs]):
            m = min(win, n - q)
            out[q:q + m] = h[j, ctx:ctx + m]
    return out


for name, calls in SETS.items():
    parts, words[name], at = [], [], 0
    for c in calls.split():
        assert c not in used
        subprocess.check_call(['curl', '-fsSL', '--retry', '4', '-o', '/tmp/a.mp3', f'{SRC}media/{c}.mp3'])
        text = subprocess.check_output(['curl', '-fsSL', '--retry', '4', f'{SRC}transcripts/nlp_references/{c}.nlp'], text=True)
        x = np.frombuffer(subprocess.check_output(['ffmpeg', '-v', 'error', '-ss', '60', '-i', '/tmp/a.mp3', '-ac', '1', '-ar', str(SR), '-f', 's16le', '-']), '<i2')
        x = x[:len(x) // FRAME * FRAME]
        said = ' '.join(l.split('|')[0].lower().replace("'", '') for l in text.split('\n')[1:] if l)
        words[name].append([at, at + len(x) // FRAME, said])         # so that a call is left out when it contains the wake word
        at += len(x) // FRAME
        parts.append(long(x, None if name == 'convtest' or len(parts) % 3 == 0 else Aug(300 + len(parts))))     # a third of the training calls stays as recorded
        print(name, c, round(len(x) / SR / 3600, 2), 'h', flush=True)
    h = np.concatenate(parts)
    q = np.empty(h.shape, 'uint8')
    for a in range(0, len(h), 20000): q[a:a + 20000] = np.round(np.sqrt(np.clip(h[a:a + 20000].astype('float32') / mx, 0, 1)) * 255)
    for k, a in enumerate(range(0, len(q), 100000)): np.savez_compressed(f'{B}{name}_{k}.npz', q[a:a + 100000])
json.dump(words, open(B + 'calls.json', 'w'))
