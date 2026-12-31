"""make.py for several words at once in the workflow "Experiment": every word keeps its own folder.   python tools/again.py "hey nova|2" [arguments of make.py]
The number after | is the seed: another number gives another model of the same word."""
import glob, os, shutil, subprocess, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
word, _, seed = sys.argv[1].partition('|')
subprocess.check_call([sys.executable, '-u', R + '/make.py', word, '--seed', seed or '0', *sys.argv[2:]])
z, = glob.glob(R + '/out/*.zip')
d = f"{R}/out/{os.path.basename(z)[:-4]}-{seed or 0}"
os.makedirs(d); shutil.move(z, d)
for f in 'report.json', 'report.md', 'detail.npz':
    if os.path.exists(f'{R}/out/{f}'): shutil.move(f'{R}/out/{f}', d)
for f in glob.glob(R + '/out/*'):                          # the rest has the same name for every seed
    if f != d: shutil.rmtree(f) if os.path.isdir(f) else os.remove(f)
