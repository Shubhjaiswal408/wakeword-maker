"""make.py for several words at once in the workflow "Experiment": every word keeps its own report.   python tools/again.py "hey nova" [arguments of make.py]"""
import glob, os, subprocess, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
subprocess.check_call([sys.executable, '-u', R + '/make.py', *sys.argv[1:]])
z, = glob.glob(R + '/out/*.zip')
for e in 'json', 'md': os.rename(f'{R}/out/report.{e}', z[:-3] + e)
