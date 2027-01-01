"""Runs on GitHub: turns a "Wake word: ..." request (an issue) into a library, and reports progress in one comment.
python request.py check | build | publish | failed | index"""
import json, os, re, subprocess, sys, datetime
from urllib.parse import quote
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [R, R + '/tools']
from wwm import scripts
REPO = os.environ.get('GITHUB_REPOSITORY', ''); NUM = os.environ.get('ISSUE', ''); AUTHOR = os.environ.get('AUTHOR', '')
OWNER = REPO.split('/')[0]; SITE = f"https://{OWNER.lower()}.github.io/{REPO.split('/')[-1]}/"
PER_DAY = 4; ALL_DAY = 60                 # new words in 24 hours: one person, everybody together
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
    if os.path.exists(STATE) or os.environ.get('COMMENT'): api('issues/comments/' + (os.environ.get('COMMENT') or open(STATE).read()), 'PATCH', body=b)
    else: open(STATE, 'w').write(str(api(f'issues/{NUM}/comments', 'POST', body=b)['id']))

def close(done): 
    if NUM: api(f'issues/{NUM}', 'PATCH', state='closed', state_reason='completed' if done else 'not_planned')

def clean(raw): return scripts.ask(re.sub(r'^\s*wake word\s*:', '', raw, flags=re.I))      # (language, word) or None

def done_text(name):
    raw = f'https://raw.githubusercontent.com/{REPO}/main/libraries/{name}'
    return f'**[Download {name}.zip]({raw}.zip)**\n\nIn the Arduino IDE: Sketch > Include Library > Add .ZIP Library, then open File > Examples > {name} > Listen.\n\nIn ESP-IDF: unzip it into the components folder of your project.\n\n'

def check():
    from pack import cls
    w = clean(os.environ.get('RAW', ''))
    if not w:
        say('refused', 'This word cannot be used. Please use 3 to 30 letters of the chosen language and at most 3 words, for example "hey nova".'); close(False); return output('go', 'no')
    if scripts.rude(w[1]):
        say('refused', 'Please choose a friendlier word.'); close(False); return output('go', 'no')
    lang, w = w; name = cls(scripts.library(lang, w))
    if NUM and os.path.exists(f'{R}/libraries/{name}.zip'):
        say('done', f'"{w}" is already made.\n\n' + done_text(name)); close(True); return output('go', 'no')
    if NUM and AUTHOR != OWNER:
        since = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
        if sum('pull_request' not in i and i['created_at'] >= since and i['title'].lower().startswith('wake word:') for i in api(f'issues?state=all&since={since}&per_page=100')) > ALL_DAY:
            say('refused', 'Many people made words today, so the free computers are fully booked. Please try again tomorrow.'); close(False); return output('go', 'no')
        mine = [i for i in api(f'issues?creator={AUTHOR}&state=all&since={since}&per_page=100') if 'pull_request' not in i and i['created_at'] >= since]
        if len(mine) > PER_DAY:
            say('refused', f'You can make {PER_DAY} new words a day. Please try again tomorrow.'); close(False); return output('go', 'no')
    say('start', f'Making **{w}**. This takes {"25 to 35" if lang == "en" else "30 to 40"} minutes. You can close this page, the link will appear here.'); output('go', 'yes'); output('word', w); output('name', name); output('lang', lang)

def build():
    if os.path.exists(STATE): output('comment', open(STATE).read())        # the second job goes on in the same comment
    w = os.environ['WORD']; p = subprocess.Popen([sys.executable, '-u', R + '/make.py', w, '--lang', os.environ.get('WLANG') or 'en'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env={k: v for k, v in os.environ.items() if k != 'GH_TOKEN'})
    marks = [('sounds similar', 'voices', 'Computer voices are saying the word.'), ('wake word clips', 'mix', 'Mixing the voices with rooms, noise and other people talking.'), ('shared data loaded', 'train', 'Training twice on the voices and 100 hours of other sounds.'), ('trained', 'test', 'Training the second look on the mistakes of the first, then testing with voices it has never heard.')]
    def update(*a):
        try: say(*a)
        except subprocess.CalledProcessError as e: print('progress comment failed:', e.stderr)   # never stop the work for this
    done = 0
    for l in p.stdout:
        print(l, end='', flush=True); m = re.search(r'step (\d+) loss', l)
        if m: done += 100                                                     # two tries of 800 steps
        if m and done % 200 == 0: update('train', 'Training twice on the voices and 100 hours of other sounds.', min(99, done // 16))
        for k, s, t in marks:
            if k in l and l.startswith('['): update(s, f'**{w}**: {t}')
    if p.wait(): sys.exit('make.py failed')
    r = json.load(open(R + '/out/report.json')); output('passed', 'yes' if r['passed'] else 'no')
    if not r['passed']:                                                   # a word that fails the exam is never handed out
        say('weak', f'"{w}" did not pass our test, so there is no download.\n\n' + '\n'.join('- ' + x for x in r['why']) + '\n\nA longer or rarer word usually works, for example with "hey" in front.'); close(False)

def index():
    """the list of finished words that the website reads"""
    d = f'{R}/libraries'; have = set(os.listdir(d))
    json.dump([f for f in sorted(have) if f.endswith(('.zip', '.wasm'))], open(d + '/index.json', 'w'), indent=0)

def publish():
    n = os.environ['NAME']; d = f'{R}/libraries'; git = lambda *a: subprocess.run(['git', '-C', R, *a], check=True)
    git('config', 'user.name', 'github-actions[bot]'); git('config', 'user.email', '41898282+github-actions[bot]@users.noreply.github.com')
    for i in range(5):                                    # other words may be saved at the same moment, so start from the newest list each time
        git('fetch', 'origin', 'main'); git('reset', '--hard', 'origin/main'); os.makedirs(d, exist_ok=True)
        for s, t in ((f'{n}.zip', f'{n}.zip'), ('report.md', f'{n}.md'), ('report.json', f'{n}.json')): subprocess.run(['cp', f'{R}/out/{s}', f'{d}/{t}'], check=True)
        if os.path.exists(f'{R}/out/{n}.wasm'): subprocess.run(['cp', f'{R}/out/{n}.wasm', d], check=True)
        index(); git('add', 'libraries')
        if not subprocess.run(['git', '-C', R, 'diff', '--cached', '--quiet']).returncode: break
        git('commit', '-m', f'Library for {n}')
        if not subprocess.run(['git', '-C', R, 'push', 'origin', 'HEAD:main']).returncode: break
        if i == 4: sys.exit('could not save the library')
    say('done', f'"{os.environ["WORD"]}" is ready.\n\n' + done_text(n) + open(f'{d}/{n}.md').read() + f'\n\n[Open it on the website]({SITE}?word={quote(os.environ["WORD"])}{"&lang=" + os.environ["WLANG"] if os.environ.get("WLANG", "en") != "en" else ""})'); close(True)

def failed(): say('failed', 'Something went wrong while making this word. It is not your fault. Please ask for it again.'); close(False)      # an open request would block a new one for the same word
if __name__ == '__main__': {'check': check, 'build': build, 'publish': publish, 'failed': failed, 'index': index}[sys.argv[1]]()
