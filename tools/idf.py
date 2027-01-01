"""Does the library build in ESP-IDF, as its README says? python tools/idf.py <version>/<chip>, for example v5.1.6/esp32s3. Needs docker."""
import os, subprocess, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [R + '/tools']
import pack
version, chip = sys.argv[1].split('/')
z, c = pack.pack('jarvis', R + '/candidate/ww_model.h', (1., 0., -1.), 'compile test', 'lib')
p = subprocess.run(['docker', 'run', '--rm', '-v', f'{os.path.abspath("lib")}:/w', '-w', f'/w/{c}/extras/esp-idf-example', 'espressif/idf:' + version,
                    'bash', '-c', f'idf.py set-target {chip} && idf.py build'], capture_output=True, text=True)
text = p.stdout + p.stderr
os.makedirs('out', exist_ok=True)
with open(f'out/idf_{version}_{chip}.txt', 'w') as f:
    f.write(f'{version} {chip} {"OK" if not p.returncode else "FAILED"}\n' + '\n'.join(l for l in text.split('\n') if 'binary size' in l or 'warning:' in l) + '\n' + (text[-4000:] if p.returncode else ''))
print(text[-1500:])
sys.exit(p.returncode)
