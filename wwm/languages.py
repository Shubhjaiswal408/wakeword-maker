"""Wake words in other languages: voices, checks and sound-alikes."""
import glob, json, os, re, shutil, sys, unicodedata
import numpy as np
NAME = dict(hi='Hindi', es='Spanish', de='German', fr='French', pt='Portuguese', it='Italian')
ESPEAK = dict(hi='hi', es='es-419', de='de', fr='fr', pt='pt-br', it='it')
FLEURS = dict(hi='hi_in', es='es_419', de='de_de', fr='fr_fr', pt='pt_br', it='it_it')
SCRIPT = dict(hi='\u0901-\u0903\u0905-\u0939\u093c\u093e-\u094d\u0950\u0958-\u095f')         # Devanagari letters and signs
LATIN = "a-zà-öø-ÿœß'"
# voices that speak the language themselves: (pack, model, speakers, share). The rest are the many English speakers, given the sounds of the language.
NATIVE = dict(
    hi=[('vits-piper-hi_IN-pratham-medium', 'hi_IN-pratham-medium', 1, .15), ('vits-piper-hi_IN-priyamvada-medium', 'hi_IN-priyamvada-medium', 1, .15), ('vits-piper-hi_IN-rohan-medium', 'hi_IN-rohan-medium', 1, .15)],
    es=[('vits-piper-es_ES-sharvard-medium', 'es_ES-sharvard-medium', 2, 0.15), ('vits-piper-es_MX-claude-high', 'es_MX-claude-high', 1, 0.1), ('vits-piper-es_MX-ald-medium', 'es_MX-ald-medium', 1, 0.1), ('vits-piper-es_AR-daniela-high', 'es_AR-daniela-high', 1, 0.1)],
    de=[('vits-piper-de_DE-thorsten-medium', 'de_DE-thorsten-medium', 1, 0.15), ('vits-piper-de_DE-thorsten_emotional-medium', 'de_DE-thorsten_emotional-medium', 8, 0.15)],
    fr=[('vits-piper-fr_FR-upmc-medium', 'fr_FR-upmc-medium', 2, 0.2), ('vits-piper-fr_FR-siwis-medium', 'fr_FR-siwis-medium', 1, 0.15)],
)
CLOSE = {'ʈ': 't', 'ɖ': 'd', 'ɳ': 'n', 'ɽ': 'ɾ', 'ʋ': 'v', 'ʰ': 'h', 'ʱ': 'h', '̪': '_', '̃': 'n', 'ɭ': 'l', 'ɦ': 'h', 'ʂ': 'ʃ', 'ɕ': 'ʃ', 'q': 'k', 'x': 'h', 'ç': 'ʃ', 'ɣ': 'ɡ', 'β': 'b', 'ʁ': 'ɹ', 'ʀ': 'ɹ', 'r': 'ɾ', 'ɲ': 'n', 'ʎ': 'l', 'y': 'i', 'ø': 'ɜ', 'œ': 'ɜ', 'a': 'ɑ', 'e': 'ɛ', 'o': 'ɔ', 'ɐ': 'ə', 'ʏ': 'ɪ'}
KNOWN = set("ɑæʌɐəɚɛɜɪiɔʊuɒbdfhjklmnpstvwzɡŋðθʃʒɹɾːˈˌ_^$ .,!?")   # sounds that the English speakers learned


def check(p, lang):
    if lang not in NATIVE: sys.exit('This language is not ready yet.')
    p = unicodedata.normalize('NFC', ' '.join(p.strip().split())).lower()
    if not re.fullmatch(f'[{SCRIPT.get(lang, LATIN)} ]{{3,40}}', p) or len(p.split()) > 3: sys.exit(f'Use at most 3 words, written in {NAME[lang]} letters.')
    return p


def data(lang):
    from .core import BASE
    d = json.load(open(BASE + 'lang.json'))
    assert d['code'] == FLEURS[lang], 'the prepared speech is for another language'
    return d


def retune(src, dst, voice):
    """a copy of an English voice pack that reads text with the sounds of another language"""
    if os.path.exists(dst + '/ready'): return
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(src, dst)
    f, = glob.glob(dst + '/*.onnx')
    b, k = open(f, 'rb').read(), 0
    for old in (b'en-us', b'en-gb-x-rp', b'en-gb', b'en'):              # the setting "voice" at the end of the model file
        a = b'\n\x05voice\x12' + bytes([len(old)]) + old
        n = b'\n\x05voice\x12' + bytes([len(voice)]) + voice.encode()
        k += b.count(bytes([0x72, len(a)]) + a)
        b = b.replace(bytes([0x72, len(a)]) + a, bytes([0x72, len(n)]) + n)
    assert k, 'voice setting not found in ' + src
    open(f, 'wb').write(b)
    t = dict(l.rsplit(' ', 1) for l in open(dst + '/tokens.txt', encoding='utf8').read().split('\n') if l.strip())
    for x, y in CLOSE.items():
        if x not in KNOWN and y in t: t[x] = t[y]                         # a sound English does not have becomes the closest one
    open(dst + '/tokens.txt', 'w', encoding='utf8').write('\n'.join(f'{a} {b}' for a, b in t.items()) + '\n')
    open(dst + '/ready', 'w').close()


MANY = 'sherpa-onnx-supertonic-3-tts-int8-2026-05-11'      # one model, 31 languages, ten voices


def mix(folder):
    """blends its ten voices into many: voices 1 to 8 for training, the last two only for the test"""
    b = open(folder + 'voice.bin', 'rb').read()
    n, k = np.frombuffer(b[:48], '<i8').reshape(2, 3), 48
    parts = []
    for q in n:
        size = int(np.prod(q)) * 4
        parts.append(np.frombuffer(b[k:k + size], '<f4').reshape(q[0], -1))
        k += size
    for name, src, many in (('mix-train', list(range(8)), 96), ('mix-test', [8, 9], 20)):
        rng, w = np.random.default_rng(3), np.zeros((many, 10), 'float32')
        for r in w:
            i, j = rng.choice(src, 2, replace=False)
            r[i] = rng.uniform(-.15, 1.15)
            r[j] = 1 - r[i]
        head = np.array([[many, *q[1:]] for q in n], '<i8')
        with open(folder + name + '.bin', 'wb') as f: f.write(head.tobytes() + b''.join((w @ p).astype('<f4').tobytes() for p in parts))


def many(folder, name):
    import sherpa_onnx as so
    f = lambda x: f'{folder}{x}.int8.onnx'
    return so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(num_threads=1, supertonic=so.OfflineTtsSupertonicModelConfig(duration_predictor=f('duration_predictor'), text_encoder=f('text_encoder'), vector_estimator=f('vector_estimator'), vocoder=f('vocoder'), tts_json=folder + 'tts.json', unicode_indexer=folder + 'unicode_indexer.bin', voice_style=folder + name + '.bin'))))


def say(tts, text, sid, speed, lang):
    import sherpa_onnx as so
    c = so.GenerationConfig()
    c.sid, c.num_steps, c.speed = sid, 5, speed
    c.extra['lang'] = lang
    return tts.generate(text, c)


def packs(lang, folder, english):
    if lang == 'en': return english
    out = list(NATIVE[lang])
    mix(folder + MANY + '/')
    out += [(MANY, 'mix-train', 96, .5), (MANY, 'mix-test', 20, .5)]
    left = .5 - .5 * sum(x[3] for x in NATIVE[lang])
    out = [(d, f, n, p if f.startswith('mix') else p / 2) for d, f, n, p in out]
    many = [x for x in english if x[2] > 100]
    for d, f, n, p in many:
        retune(folder + d, folder + d + '-' + lang, ESPEAK[lang])
        out.append((d + '-' + lang, f, n, left * p / sum(x[3] for x in many)))
    return out


def spellings(low, lang):
    end = '।' if lang == 'hi' else '.'
    w = low if lang in SCRIPT else low.capitalize()
    return [low, w + end, w + '!', w + '?', w + ',']


# --- words that sound close, compared letter by letter
VOWEL = {'hi': set('अआइईउऊएऐओऔऋािीुूेैोौृ')}
ALIKE = {'hi': ['कखगघ', 'चछजझज़', 'टठतथ', 'डढदध', 'पफबभव', 'नणमंँ', 'रलड़ढ़', 'शषसज़', 'यइईिी', 'वउऊुू', 'एऐेै', 'ओऔोौ', 'अआा']}
LAT = ['pbfv', 'tdθ', 'kgcqj', 'szcxßç', 'mnñ', 'lr', 'iyjíìîïeéèêë', 'uúùûüwoóòôöõ', 'aàáâãäåeé']


def tools(lang):
    v = VOWEL.get(lang, set('aeiouyàáâãäåèéêëìíîïòóôõöùúûüœæø'))
    g = [set(x) for x in ALIKE.get(lang, LAT)]
    return lambda a, b: 0 if a == b else .4 if any(a in x and b in x for x in g) else .7 if (a in v and b in v) else 1., v, g


def dist(p, q, cost):
    d = [j * .8 for j in range(len(q) + 1)]
    for i, a in enumerate(p, 1):
        e = [i * .8]
        for j, b in enumerate(q, 1): e.append(min(d[j] + .8, e[j - 1] + .8, d[j - 1] + cost(a, b)))
        d = e
    return d[-1]


def sound_alikes(low, words, lang='hi', n=40):
    """real words of the language that are close, the phrase with one word or one syllable changed, and parts of the phrase"""
    cost, vowel, groups = tools(lang)
    rng = np.random.default_rng(4)
    ws, out = low.split(), []
    letter = re.compile(f'[{SCRIPT.get(lang, LATIN)}]').fullmatch
    plain = lambda w: w.replace('्', '').replace('़', '')
    for i, w in enumerate(ws):
        near = sorted((dist(plain(w), plain(x), cost), x) for x in words if len(x) > 1 and x != w)
        near = [x for d, x in near if d >= .75][:n]
        out += [' '.join(ws[:i] + [x] + ws[i + 1:]) for x in near]
        if len(ws) > 1: out += near[:8]
        cons = sorted({c for x in words[:800] for c in x if letter(c) and c.isalpha() and c not in vowel})
        for _ in range(30):                                              # one clearly different sound
            k = int(rng.integers(len(w)))
            pool = [c for c in (sorted({c for x in words[:800] for c in x if letter(c)} & vowel) if w[k] in vowel else cons) if cost(w[k], c) >= .7 and (w[k] not in vowel or c.isalpha() == w[k].isalpha())]
            if w[k].isalpha() or w[k] in vowel:
                if pool: out.append(' '.join(ws[:i] + [w[:k] + pool[int(rng.integers(len(pool)))] + w[k + 1:]] + ws[i + 1:]))
    parts = [' '.join(ws[:k]) for k in range(1, len(ws))] + [' '.join(ws[k:]) for k in range(1, len(ws))]
    return out + parts * max(1, len(out) // (4 * len(parts) or 1))
