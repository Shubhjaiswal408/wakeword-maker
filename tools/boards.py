"""Does the library compile for every board? python tools/boards.py <libraries/X_WakeWord.zip | item>   Needs arduino-cli (fetched here) and the internet."""
import os, re, subprocess, sys, zipfile, glob
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [R + '/tools']
import pack

FAMILY = {
    'esp': ('esp32:esp32', ['esp32:esp32:' + b for b in ('esp32', 'esp32s2', 'esp32s3', 'esp32c3', 'esp32c5', 'esp32c6', 'esp32p4')] + ['esp32:esp32:esp32s3:PSRAM=opi'], 'Listen'),
    'pico': ('rp2040:rp2040', ['rp2040:rp2040:rpipico2', 'rp2040:rp2040:rpipico'], 'Listen'),
    'stm': ('STMicroelectronics:stm32', ['STMicroelectronics:stm32:Nucleo_64:pnum=NUCLEO_F446RE', 'STMicroelectronics:stm32:Nucleo_144:pnum=NUCLEO_H743ZI2'], 'OwnAudio')}
URLS = ('https://espressif.github.io/arduino-esp32/package_esp32_index.json,https://github.com/earlephilhower/arduino-pico/releases/download/global/package_rp2040_index.json,'
        'https://github.com/stm32duino/BoardManagerFiles/raw/main/package_stmicroelectronics_index.json')


def run(*a):
    p = subprocess.run(a, capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


family = sys.argv[1]
core, boards, example = FAMILY[family]
os.makedirs('out', exist_ok=True)
os.makedirs('cli', exist_ok=True)
subprocess.check_call('curl -sfL https://github.com/arduino/arduino-cli/releases/download/v1.3.1/arduino-cli_1.3.1_Linux_64bit.tar.gz | tar xz -C cli arduino-cli', shell=True)
z, c = pack.pack('jarvis', R + '/candidate/ww_model.h', (1., 0., -1.), 'compile test', 'lib')
cli = ['cli/arduino-cli', '--additional-urls', URLS]
log = open(f'out/boards_{family}.txt', 'w')
for step in (['core', 'update-index'], ['core', 'install', core]):
    code, text = run(*cli, *step)
    print(step, code, text[-400:] if code else '', flush=True)
for b in boards:
    code, text = run(*cli, 'compile', '-b', b, '--library', 'lib/' + c, '--warnings', 'default', f'lib/{c}/examples/{example}')
    size = ' '.join(re.findall(r'(?:Sketch|Global variables) uses? \d+ bytes[^.]*', text))
    line = f'{b}: {"OK " + size if not code else "FAILED"}'
    print(line, flush=True)
    log.write(line + '\n' + ('' if not code else text[-3000:]) + '\n')
    for w in sorted({l for l in text.split('\n') if 'warning:' in l and c in l}): log.write('  ' + w + '\n')
log.close()
