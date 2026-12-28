"""Runs on GitHub: turns a "Wake word: ..." request (an issue) into a library, and reports progress in one comment.
python request.py check | build | publish | failed"""
import json, os, re, subprocess, sys, datetime
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [R, R + '/tools']
REPO = os.environ.get('GITHUB_REPOSITORY', ''); NUM = os.environ.get('ISSUE', ''); AUTHOR = os.environ.get('AUTHOR', '')
OWNER = REPO.split('/')[0]; SITE = f"https://{OWNER.lower()}.github.io/{REPO.split('/')[-1]}/"
PER_DAY = 4
STATE = '/tmp/ww_comment'

def api(path, method='GET', **body):
    a = ['gh', 'api', '-X', method, f'repos/{REPO}/{path}']
    if body: a += ['--input', '-']
    return json.loads(subprocess.run(a, input=json.dumps(body) if body else None, text=True, capture_output=True, check=True).stdout or 'null')

def output(k, v):
    with open(os.environ.get('GITHUB_OUTPUT', '/dev/null'), 'a') as f: f.write(f'{k}={v}\n')

def say(stage, text, pct=None):
    """one comment that is edited as the work goes on; the website reads the hidden first line"""
    if not NUM: print(stage, text); return
    b = f'<!-- ww {json.dumps(dict(stage=stage, pct=pct))} -->\n{text}'
    if os.path.exists(STATE): api('issues/comments/' + open(STATE).read(), 'PATCH', body=b)
    else: open(STATE, 'w').write(str(api(f'issues/{NUM}/comments', 'POST', body=b)['id']))

def close(done): 
    if NUM: api(f'issues/{NUM}', 'PATCH', state='closed', state_reason='completed' if done else 'not_planned')

def clean(raw):
    p = ' '.join(re.sub(r'^\s*wake word\s*:', '', raw, flags=re.I).split())
    if not re.fullmatch(r"[A-Za-z][A-Za-z' ]{2,29}", p) or len(p.split()) > 3 or len(re.sub('[^A-Za-z]', '', p)) < 3: return None
    return p.replace("'", '').lower()

def done_text(name):
    raw = f'https://raw.githubusercontent.com/{REPO}/main/libraries/{name}'
    return f'**[Download {name}.zip]({raw}.zip)**\n\nIn the Arduino IDE: Sketch > Include Library > Add .ZIP Library, then open File > Examples > {name} > Listen.\n\n'

def check():
    from pack import cls
    w = clean(os.environ.get('RAW', ''))
    if not w:
        say('refused', 'This word cannot be used. Please use 3 to 30 English letters and at most 3 words, for example "hey nova".'); close(False); return output('go', 'no')
    name = cls(w)
    if NUM and os.path.exists(f'{R}/libraries/{name}.zip'):
        say('done', f'"{w}" is already made.\n\n' + done_text(name)); close(True); return output('go', 'no')
    if NUM and AUTHOR != OWNER:
        since = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
        mine = [i for i in api(f'issues?creator={AUTHOR}&state=all&since={since}&per_page=100') if 'pull_request' not in i and i['created_at'] >= since]
        if len(mine) > PER_DAY:
            say('refused', f'You can make {PER_DAY} new words a day. Please try again tomorrow.'); close(False); return output('go', 'no')
    say('start', f'Making **{w}**. This takes about 15 minutes. You can close this page, the link will appear here.'); output('go', 'yes'); output('word', w); output('name', name)

def build():
    w = os.environ['WORD']; p = subprocess.Popen([sys.executable, '-u', R + '/make.py', w], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env={k: v for k, v in os.environ.items() if k != 'GH_TOKEN'})
    marks = [('sounds similar', 'voices', 'Computer voices are saying the word.'), ('wake word clips', 'mix', 'Mixing the voices with rooms, noise and other people talking.'), ('shared data loaded', 'train', 'Training on the voices and 16 hours of other sounds.'), ('trained', 'test', 'Testing with voices it has never heard.')]
    def update(*a):
        try: say(*a)
        except subprocess.CalledProcessError as e: print('progress comment failed:', e.stderr)   # never stop the work for this
    for l in p.stdout:
        print(l, end='', flush=True); m = re.search(r'step (\d+) loss', l)
        if m and int(m[1]) % 200 == 0: update('train', 'Training on the voices and 16 hours of other sounds.', int(m[1]) // 8)
        for k, s, t in marks:
            if k in l and l.startswith('['): update(s, f'**{w}**: {t}')
    if p.wait(): sys.exit('make.py failed')

def publish():
    n = os.environ['NAME']; d = f'{R}/libraries'; os.makedirs(d, exist_ok=True); git = lambda *a: subprocess.run(['git', '-C', R, *a], check=True)
    for s, t in ((f'{n}.zip', f'{n}.zip'), ('report.md', f'{n}.md'), ('report.json', f'{n}.json')): subprocess.run(['cp', f'{R}/out/{s}', f'{d}/{t}'], check=True)
    if os.path.exists(f'{R}/out/{n}.wasm'): subprocess.run(['cp', f'{R}/out/{n}.wasm', d], check=True)
    git('config', 'user.name', 'github-actions[bot]'); git('config', 'user.email', '41898282+github-actions[bot]@users.noreply.github.com'); git('add', 'libraries')
    if subprocess.run(['git', '-C', R, 'diff', '--cached', '--quiet']).returncode: git('commit', '-m', f'Library for {n}')
    for i in range(5):                                    # other words may be saved at the same moment
        try: git('pull', '--rebase', 'origin', 'main'); git('push', 'origin', 'HEAD:main'); break
        except subprocess.CalledProcessError:
            if i == 4: raise
    say('done', f'"{os.environ["WORD"]}" is ready.\n\n' + done_text(n) + open(f'{d}/{n}.md').read() + f'\n\n[Open it on the website]({SITE}?word={os.environ["WORD"].replace(" ", "+")})'); close(True)

def failed(): say('failed', 'Something went wrong while making this word. It is not your fault, the log is in the Actions tab.')
if __name__ == '__main__': {'check': check, 'build': build, 'publish': publish, 'failed': failed}[sys.argv[1]]()
