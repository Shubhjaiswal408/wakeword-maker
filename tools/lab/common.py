"""Shared setup of the experiments: paths, and finished libraries as programs that score sound."""
import os, sys, glob, re, subprocess, zipfile, ctypes
S = os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace('\\', '/')
MAIN = os.environ.get('WW_MAIN', S + '/main'); D = os.environ.get('WW_LAB', os.path.dirname(S) + '/labwork/'); WORK = D + 'work/'
os.environ.setdefault('WW_BASE', D + 'base/'); os.environ.setdefault('WW_VOICES', D + 'voices')
if os.name == 'nt':
    for k in ('TMP', 'TEMP'): os.environ[k] = D + 'tmp'
sys.path[:0] = [MAIN, MAIN + '/tools']
if os.name == 'nt': ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1), 0x4000)   # below normal: somebody may be using this PC
GPP = os.environ.get('GPP', 'g++')
CORES = 6 if os.name == 'nt' else os.cpu_count()


def engine(zipf, out):
    """a finished library -> a program that scores sound, and its three limits"""
    os.makedirs(out, exist_ok=True); z = zipfile.ZipFile(zipf)
    for f in z.namelist():
        b = os.path.basename(f)
        if f.count('/') == 2 and '/src/' in f and b.startswith('ww_'): open(f'{out}/{b}', 'wb').write(z.read(f))
    h = open(out + '/ww_engine.h', encoding='utf8').read(); ns = re.search(r'WW_NS (ww_\w+)|namespace\s+(ww_\w+)', h)
    exe = out + '/score.exe'
    if not os.path.exists(exe):
        subprocess.check_call([GPP, '-O2', '-static', '-Daligned_alloc(a,s)=malloc(s)', '-I' + out] + ([f'-DWW_NS={ns[1] or ns[2]}'] if ns else []) + [MAIN + '/tools/score.cpp', out + '/ww_engine.cpp', '-o', exe])
    return exe, [float(x) for x in re.findall(r'(-?[\d.]+)f', open(out + '/ww_limits.h').read())][:3]


def low(n):
    n = re.sub(r'_WakeWord(-\d+)?$', '', n); return re.sub(r'([a-z])([A-Z])', r'\1 \2', n).lower()
