"""Count false triggers of Espressif's WakeNet and of our libraries on the same recorded talking.

python compare/run.py <call number 0..29> <esp-sr folder> <qemu binary> <out.json>

Audio: minutes 5 to 21 of one company call from Earnings-21 (Rev, CC BY-SA 4.0). Every call whose
transcript holds one of the tested words is left out; that list (calls.txt) was fixed before any scoring.
WakeNet runs as Espressif ships it, on an emulated ESP32-S3, with its default mode and limit.
Ours is the exact ZIP from the website at the Normal setting. Hits less than 2 s apart count once, for both.
"""
import glob, json, os, re, struct, subprocess, sys, time, zipfile
from concurrent.futures import ThreadPoolExecutor
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
CORPUS = 'https://raw.githubusercontent.com/revdotcom/speech-datasets/c05ab6fd8b4b627d123c922a22a39e993dd37635/earnings21/media/'
WN9 = '''alexa jarvis_tts computer_tts sophia_tts heywillow_tts heywanda_tts hijason_tts2 hijoy_tts heyivy_tts2
heyprinter_tts astrolabe_tts bluechip_tts2 hifairy_tts2 heykira_tts3 hiandy_tts2 hijolly_tts2 hitelly_tts mycroft_tts'''.split()
WN10 = 'alexa heynova en_heybuddy sophia'.split()
RATE = 16000


def pack(sr, models, out):
    """Same layout as Espressif's pack_model.py. WakeNet 10 ships one build per chip; p1 is the ESP32-S3 one."""
    d = {}
    for m in models:
        p = f'{sr}/model/wakenet_model/{m}'
        d[m] = {}
        for f in sorted(os.listdir(p)):
            if m.startswith('wn10'):
                if f.endswith(('_p0', '_p2')): continue
                name = ('_MODEL_INFO_' if 'INFO' in f else f[:-3]) if f.endswith('_p1') else f
            else:
                name = f
            d[m][name] = open(f'{p}/{f}', 'rb').read()
    head_len = 4 + len(d) * 36 + sum(map(len, d.values())) * 40
    head, data = struct.pack('I', len(d)), b''
    for m, files in d.items():
        head += m.encode().ljust(32, b'\0') + struct.pack('I', len(files))
        for f, b in files.items():
            head += f.encode().ljust(32, b'\0') + struct.pack('II', head_len + len(data), len(b))
            data += b
    image = bytearray(b'\xff' * (16 << 20))
    rig = f'{HERE}/rig/' + ('wn10' if models[0].startswith('wn10') else 'wn9')
    for off, b in ((0, open(rig + '/boot.bin', 'rb').read()), (0x8000, open(rig + '/part.bin', 'rb').read()),
                   (0x10000, open(rig + '/rig.bin', 'rb').read()), (0x210000, head + data)):
        image[off:off + len(b)] = b
    assert len(image) == 16 << 20
    open(out, 'wb').write(image)


def card(segments, config, out):
    """SD card image the test program reads the sound from."""
    blocks = (len(segments) * 8 + 511) // 512
    at, table, body = 1 + blocks, b'', b''
    for s in segments:
        table += struct.pack('II', at, len(s))
        b = s.astype('<i2').tobytes()
        b = b.ljust((len(b) + 511) // 512 * 512, b'\0')
        body += b
        at += len(b) // 512
    data = (config + f'\nNSEG={len(segments)}\n').encode().ljust(512, b'\0') + table.ljust(blocks * 512, b'\0') + body
    size = 64 << 20
    while size < len(data) + (1 << 20): size *= 2
    open(out, 'wb').write(data.ljust(size, b'\0'))


def wakenet(job):
    models, segments, sr, qemu, tag = job
    flash, sd, log = f'/tmp/{tag}.flash', f'/tmp/{tag}.sd', f'/tmp/{tag}.log'
    pack(sr, models, flash)
    card(segments, 'MODE=wn\nENG=' + ','.join(m + ':0:0' for m in models), sd)
    if os.path.exists(log): os.remove(log)
    p = subprocess.Popen([qemu, '-nographic', '-machine', 'esp32s3', '-m', '8M', '-drive', f'file={flash},if=mtd,format=raw',
                          '-drive', f'file={sd},if=sd,format=raw', '-serial', f'file:{log}', '-monitor', 'none', '-no-reboot'],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    text, start = '', time.time()
    while time.time() - start < 6000 and p.poll() is None:
        time.sleep(1)
        text = open(log, errors='ignore').read() if os.path.exists(log) else ''
        if re.search(r'^(DONE|ERR)|Guru|Rebooting|abort\(\)', text, re.M): break
    time.sleep(.5)
    p.kill()
    p.wait()
    text = open(log, errors='ignore').read().replace('\r', '')
    os.remove(flash)
    os.remove(sd)
    assert 'DONE' in text, (tag, text[-600:])
    hits = {m: [] for m in models}
    for l in text.split('\n'):
        if l.startswith('D '):
            _, e, s, at = l.split()
            hits[models[int(e)]].append((int(s), int(at) / RATE))
    return hits, round(time.time() - start)


def ours(path, segments):
    lib = os.path.basename(path)[:-len('_WakeWord.zip')]
    d = f'/tmp/ours_{lib}'
    zipfile.ZipFile(path).extractall(d)
    src = os.path.dirname(glob.glob(d + '/*/src/ww_engine.cpp')[0])
    ns = re.search(r'namespace\s+(\w+)', open(src + '/ww_engine.h').read()).group(1)
    normal = float(re.search(r'\{(.*?)\}', open(src + '/ww_limits.h').read()).group(1).split(',')[1].strip(' f'))
    subprocess.check_call(['g++', '-O3', '-ffast-math', '-I' + src, '-DWW_NS=' + ns, f'{HERE}/../tools/score.cpp',
                           src + '/ww_engine.cpp', '-o', d + '/score'])
    hits = []
    for i, s in enumerate(segments):
        s.astype('<i2').tofile(d + '/a.pcm')
        subprocess.check_call([d + '/score', d + '/a.pcm', d + '/a.f'])
        hits += [(i, (k + 1) * .08) for k in np.flatnonzero(np.fromfile(d + '/a.f', 'f4') >= normal)]
    return lib, hits


def once(hits):
    out, last = [], None
    for s, t in sorted(hits):
        if last is None or s != last[0] or t - last[1] > 2: out.append([s, round(float(t), 2)])
        last = (s, t)
    return out


if __name__ == '__main__':
    n, sr, qemu, out = int(sys.argv[1]), *sys.argv[2:5]
    fresh = os.environ.get('SET') == '22'                       # the 30 untouched calls of Earnings-22, from minute 5 to the end, scored only once at the end
    call = json.load(open(HERE + '/calls22.json'))['final'][n] if fresh else open(HERE + '/calls.txt').read().split()[n]
    corpus = 'https://media.githubusercontent.com/media/revdotcom/speech-datasets/main/earnings22/media/' if fresh else CORPUS
    words = [w for w in os.environ.get('WORDS', '').split(',') if w]     # e.g. "jarvis": only these words
    raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-ss', '300', '-t', os.environ.get('SECONDS_OF_CALL', '7200' if fresh else '960'), '-i',
                                   os.environ.get('CORPUS', corpus) + call + '.mp3', '-ac', '1', '-ar', str(RATE), '-f', 's16le', '-'])
    x = np.frombuffer(raw, '<i2')
    segments = [x[i:i + 480 * RATE] for i in range(0, len(x), 480 * RATE)]
    nine, ten = ['wn9_' + m for m in WN9 if not words or m.split('_')[0] in words], ['wn10_' + m for m in WN10 if not words or m.split('_')[-1] in words]
    groups = [[m] for m in ten] + [nine[i:i + 6] for i in range(0, len(nine), 6)]
    res = {'call': call, 'seconds': len(x) / RATE, 'wakenet': {}, 'ours': {}}
    if os.environ.get('ONLY') == 'ours': groups = []           # new libraries, same WakeNet: its results stay
    with ThreadPoolExecutor(os.cpu_count()) as ex:
        w = ex.map(wakenet, [(g, segments, sr, qemu, f'cmp{n}_{i}') for i, g in enumerate(groups)])
        o = ex.map(lambda p: ours(p, segments), sorted(glob.glob(os.environ.get('LIBS', HERE + '/../libraries') + '/*_WakeWord.zip')))
        for hits, took in w:
            print(took, 's', {m: len(once(h)) for m, h in hits.items()}, flush=True)
            res['wakenet'].update({m: once(h) for m, h in hits.items()})
        res['ours'] = {lib: once(h) for lib, h in o}
    print({k: len(v) for k, v in res['ours'].items()})
    json.dump(res, open(out, 'w'))
