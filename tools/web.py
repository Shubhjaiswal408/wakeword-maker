"""python web.py <library folder> <out.wasm>: compile a finished library for the "try it" part of the website"""
import os, subprocess, sys
T = os.path.dirname(os.path.abspath(__file__))

def build(lib, out):
    flags = ['-target', 'wasm32-wasi', '-mcpu=generic+simd128', '-O3', '-ffast-math', '-fno-exceptions', '-mexec-model=reactor', '-s']
    subprocess.check_call([sys.executable, '-m', 'ziglang', 'c++', *flags, '-I', f'{lib}/src', f'{lib}/src/ww_engine.cpp', f'{T}/web.cpp', '-o', out])
    os.chmod(out, 0o644)

if __name__ == '__main__': build(*sys.argv[1:3])
