"""python repack.py <library.zip> <out folder>: rebuild a finished library with the newest template and engine, same model"""
import os, re, sys, tempfile, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pack import pack, cls
from wwm import scripts

def repack(path, out):
    c = os.path.basename(path)[:-4]
    with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory() as t:
        text = lambda n: z.read(f'{c}/{n}').decode()
        m = os.path.join(t, 'ww_model.h'); open(m, 'wb').write(z.read(f'{c}/src/ww_model.h'))
        limits = [float(x) for x in re.search(r'\{(.*?)\}', text('src/ww_limits.h'))[1].replace('f', '').split(',')]
        phrase = re.search(r'return "(.*?)"; \}', text(f'src/{c}.h'))[1]
        report = text('README.md').split('## Test report\n\n')[1].split('\n\nThe model is built from')[0]
        title = next(x for x in [phrase] + [scripts.library(l, phrase) for l in scripts.NAME] if cls(x) == c)      # other languages: the name in English letters
        new, name = pack(title, m, limits, report, out, phrase)
        assert name == c, (name, c)
        return new

if __name__ == '__main__': print(repack(*sys.argv[1:3]))
