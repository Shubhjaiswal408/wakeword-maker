"""The exam's similar phrases, spoken by Kokoro like in exam.take.   python alike.py "hey robin,robot" [workers]"""
from common import *
import time, numpy as np
from clips import save, path
if __name__ == '__main__':
    from wwm import exam
    for w in sys.argv[1].split(','):
        w = w.strip(); t = time.time()
        if os.path.exists(path('similar', w)): continue
        b = [(x + '.', (i * 11 + j * 13) % 28, 1.) for i, x in enumerate(exam.phrases(w, 90)) for j in range(2)]
        out = exam.speak(b, int(sys.argv[2]) if len(sys.argv) > 2 else 1); save('similar', w, [x / np.abs(x).max() * .7 * 32767 for x in out], [x[0][:-1] for x in b]); print(w, len(out), 'similar phrases', round(time.time() - t), 's', flush=True)
