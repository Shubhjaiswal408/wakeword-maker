"""Old or new? Gives the library on main and the one from "Trial builds" the same exam, at each setting.   python tools/reexam.py HeyMarvin_WakeWord [trial branch]"""
import io, json, os, re, subprocess, sys, urllib.error, urllib.request, zipfile
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [R, R + '/tools']
RAW = f"https://raw.githubusercontent.com/{os.environ.get('GITHUB_REPOSITORY', 'Shubhjaiswal408/wakeword-maker')}/"


def main():
    from wwm import exam
    from wwm.train import SR, opus
    name, talk, out = sys.argv[1], opus('ctx')[-SR * 1200:], {}
    for which, path in ('old', f'main/libraries/{name}'), ('new', f'{sys.argv[2] if len(sys.argv) > 2 else "trial-main-en"}/got/{name}'):
        get = lambda e: urllib.request.urlopen(RAW + path + e).read()
        try: get('.json')
        except urllib.error.HTTPError as e:
            if e.code == 404 and which == 'new': continue               # not remade: only the old one
            raise
        phrase, z, d = json.loads(get('.json'))['phrase'], zipfile.ZipFile(io.BytesIO(get('.zip'))), f'{R}/out/{which}'
        os.makedirs(d)
        for f in 'ww_engine.h', 'ww_engine.cpp', 'ww_model.h', 'ww_limits.h': open(f'{d}/{f}', 'wb').write(z.read(f'{name}/src/{f}'))
        limits = [float(x) for x in re.findall(r'(-?[\d.]+)f', open(d + '/ww_limits.h').read())]; assert len(limits) == 3
        subprocess.check_call(['g++', '-O2', '-I', d, d + '/ww_engine.cpp', R + '/tools/score.cpp', '-o', d + '/check'])
        x = exam.take(phrase.lower(), d + '/check', limits, talk, os.cpu_count()); why = exam.verdict(x)
        out[which] = dict(limits=limits, heard=x['heard'], similar=x['similar'], why=why)
        print(f'exam: {which} {name}', x['heard'], x['similar']['wrong'], 'of', x['similar']['phrases'], x['similar']['which'], 'NOT PASSED' if why else 'PASSED', flush=True)
        for f in os.listdir(d): os.remove(f'{d}/{f}')
        os.rmdir(d)
    json.dump(out, open(f'{R}/out/{name}.json', 'w'), indent=1)


if __name__ == '__main__': main()
