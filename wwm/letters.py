"""Short forms such as ESP or TV are said letter by letter. docs/app.js holds the same rule for the website."""
import re
KNOWN = set('''abc ac ai api ar asmr atm atv ble cctv ceo cfo cia cio cto cpu cv diy dna ecg eeg emg esp ev faq fbi fpga gpio gps gpu
hdmi hq hr hvac ibm id iit imu ios ip iq isp iss kfc led lcd mcu nba nyc obs os pov rfid sos suv ufo ui uk upi url usa usb uv ux vip vr xyz'''.split())
WORDS = set('mr mrs ms dr st mt ft jr sr vs nth hm hmm mm mmm sh shh shhh brr brrr psst pst tsk pfft'.split())     # no vowel, but not said as letters
# how the voices have to see a letter so that they say its name ("ay" and a single "a" come out wrong, "eh" is right)
NAME = dict(zip('abcdefghijklmnopqrstuvwxyz', 'eh,bee,see,dee,ee,ef,gee,aitch,eye,jay,kay,ell,em,en,oh,pee,cue,ar,ess,tee,you,vee,double you,ex,why,zee'.split(',')))
RHYMES = 'ahjk', 'bcdegptvz', 'flmnsx', 'iy', 'quw', 'o', 'r'


def short(w): return w in KNOWN or (1 < len(w) < 6 and not re.search('[aeiouy]', w) and w not in WORDS)


def units(phrase):
    """"hi esp" -> [('hi', False), ('e', True), ('s', True), ('p', True)]; True: a letter said by its name"""
    return [u for w in phrase.lower().split() for u in ([(c, True) for c in w] if short(w) else [(w, False)])]


def others(c): return [x for g in RHYMES if c not in g for x in g]      # letters that nobody mixes up with it: B, D and P rhyme and are left out


BACK = {v: k.upper() for k, v in NAME.items() if v not in ('eye', 'you', 'why', 'oh', 'see', 'bee', 'jay')}
def caps(text):
    """"Hi ee ess pee." -> "Hi E S P.", for voices that read letters by themselves"""
    out = re.sub(r'\b(double you|[a-z]+)\b', lambda m: BACK.get(m[1].lower(), m[1]), text, flags=re.I)
    if out == text: return text                                                 # no letters in it, so "see" and "you" are words
    return re.sub(r'\b(eye|you|why|oh|see|bee|jay)\b', lambda m: {v: k.upper() for k, v in NAME.items()}[m[1].lower()], out, flags=re.I)
