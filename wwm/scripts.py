"""How words are written in each language: which letters are allowed, and the library name in English letters.
docs/app.js holds the same rules for the website."""
import re, unicodedata
NAME = dict(hi='Hindi', es='Spanish', de='German', fr='French')
LETTERS = dict(hi='\u0901-\u0903\u0905-\u0939\u093c\u093e-\u094d\u0950\u0958-\u095f')      # Devanagari
LATIN = "a-zßà-öø-ÿœ'"
CONSONANT = dict(zip('कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहळ', 'k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l v sh sh s h l'.split()))
VOWEL = dict(zip('अआइईउऊऋएऐओऔऑऍ', 'a a i i u u ri e ai o au o e'.split()))
SIGN = dict(zip('ािीुूृेैोौॉॅ', 'a i i u u ri e ai o au o e'.split()))
NUKTA = dict(zip('कखगजडढफ', 'k kh g z r rh f'.split()))


def tidy(p): return unicodedata.normalize('NFC', ' '.join(str(p).replace('\u2019', "'").split())).lower()


def ask(raw):
    """"hi: word" or "word" -> (language, word), or None"""
    m = re.match(r'\s*([a-z]{2})\s*:(.*)', raw, re.S)
    lang, p = (m[1], m[2]) if m else ('en', raw)
    if lang != 'en' and lang not in NAME: return None
    p = tidy(p)
    if not re.fullmatch('[' + ("a-z'" if lang == 'en' else LETTERS.get(lang, LATIN)) + ' ]{2,30}', p) or len(p.split()) > 3: return None
    p = tidy(p.replace("'", ''))
    return (lang, p) if len(re.sub('[^a-z]', '', roman(p))) >= 3 else None


# the same lists as in helper/worker.js; this one also stops requests written directly on GitHub
RUDE = re.compile(r'fuck|bitch|nigger|nigga|faggot|pussy|hitler|chutiy|madarch|bhench|behench|bhosd')
RUDE_WORDS = re.compile(r'\b(shit|cunt|whore|slut|rape|porn|penis|vagina|dick|nazi|gaand|randi|lund|lauda|harami|cock|sex)\b|चूत|चुत|भोसड|मादर|लौड|लौंड|गांड|गाण्ड|गाँड|रंडी|रण्डी|हराम|\b(puta|puto|mierda|joder|scheisse|scheiße|fotze|hure|merde|putain|salope|connard|encule|enculé|nazi|hitler)(?![a-zà-ÿ])')


def rude(p): return bool(RUDE.search(p.replace(' ', '')) or RUDE_WORDS.search(p))


def roman(p):
    """नमस्ते रोबो -> namaste robo, grüezi -> gruezi"""
    out = []
    for w in unicodedata.normalize('NFD', p.replace('ß', 'ss').replace('œ', 'oe').replace('æ', 'ae').replace('ø', 'o')).split():
        s, i = '', 0
        while i < len(w):
            c, i = w[i], i + 1
            if c in CONSONANT:
                t = CONSONANT[c]
                if w[i:i + 1] == '़': t, i = NUKTA.get(c, t), i + 1
                n = w[i:i + 1]
                if n in SIGN and n: t, i = t + SIGN[n], i + 1
                elif n == '्': i += 1
                elif i < len(w): t += 'a'                                # the last silent "a" is not written
                s += t
            elif c in VOWEL: s += VOWEL[c]
            elif c in 'ंँ': s += 'n'
            elif 'a' <= c <= 'z': s += c
        out.append(s)
    return ' '.join(x for x in out if x)


def library(lang, p): return p if lang == 'en' else f'{roman(p)} {NAME[lang].lower()}'
