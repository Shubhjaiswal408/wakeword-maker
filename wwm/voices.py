"""Computer-made voices: the wake word, sound-alikes, and a test set with voices that training never hears."""
import os, re, json, zlib, difflib, functools, numpy as np, scipy.signal as ss
from multiprocessing import get_context
from . import letters
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); T=os.environ.get('WW_VOICES',R+'/voices').rstrip('/')+'/'
M_EN=[('vits-piper-en_US-libritts_r-medium','en_US-libritts_r-medium',904,.62),('vits-piper-en_GB-vctk-medium','en_GB-vctk-medium',109,.2),('vits-piper-en_US-l2arctic-medium','en_US-l2arctic-medium',24,.18)]
if os.environ.get('WW_PACKS') in('5','6'): M_EN=[(*M_EN[0][:3],.48),(*M_EN[1][:3],.17),(*M_EN[2][:3],.14),('vits-piper-en_US-arctic-medium','en_US-arctic-medium',18,.13),('vits-piper-en_GB-aru-medium','en_GB-aru-medium',12,.08)]
if os.environ.get('WW_PACKS')=='6': M_EN=[(*x[:3],x[3]*.8) for x in M_EN]+[('sherpa-onnx-supertonic-3-tts-int8-2026-05-11','mix-train',96,.2),('sherpa-onnx-supertonic-3-tts-int8-2026-05-11','mix-test',20,.2)]
def work(a):
    jobs,M,lang=a; import sherpa_onnx as so; from . import languages
    eng={}; out=[None]*len(jobs)
    for i in sorted(range(len(jobs)),key=lambda i:(jobs[i][1],jobs[i][2])):
        text,m,ns,sid,sp=jobs[i]; key=(m,ns)
        if key not in eng:
            eng.clear(); d,f,_,_=M[m]; eng[key]=languages.many(T+d+'/',f) if f.startswith('mix') else so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(vits=so.OfflineTtsVitsModelConfig(model=T+d+'/'+f+'.onnx',tokens=T+d+'/tokens.txt',data_dir=T+d+'/espeak-ng-data',noise_scale=ns[0],noise_scale_w=ns[1]),num_threads=1)))
        g=languages.say(eng[key],letters.caps(text) if lang=='en' else text,sid,sp,lang) if M[m][1].startswith('mix') else eng[key].generate(text,sid=sid,speed=sp); x=np.asarray(g.samples,'float32')
        if len(x)<800 or np.abs(x).max()<1e-3: continue
        x=ss.resample_poly(x,160*(44100//g.sample_rate),441).astype('float32') if g.sample_rate in(22050,44100) else x
        e=np.convolve(x**2,np.ones(160)/160,'same'); k=np.flatnonzero(e>e.max()*1e-4); x=x[max(0,k[0]-160):k[-1]+240]; out[i]=(x/np.abs(x).max()*.7*32767).astype('int16')
    return out
def speak(sets,workers,lang='en'):
    """sets: list of (texts, count, seed, 'train'|'test'); every fifth voice is kept for the test, packs with one speaker are for training only"""
    from .languages import packs
    M=packs(lang,T,M_EN); J=[]; own=[]; NS=[(.5,.6),(.667,.8),(.9,1.0)]
    for q,(tx,n,seed,part) in enumerate(sets):
        rng=np.random.default_rng(seed); w=np.array([x[3]*(x[1]!='mix-train' and x[2]>=20 if part=='test' else x[1]!='mix-test') for x in M]); w=w/w.sum()
        for _ in range(n):
            m=int(rng.choice(len(M),p=w)); s=int(rng.integers(max(1,M[m][2]//5)))*5 if M[m][2]>=20 and M[m][1][:3]!='mix' else int(rng.integers(M[m][2])); s+=0 if part=='test' or M[m][2]<20 or M[m][1][:3]=='mix' else int(rng.integers(1,5)); J.append((tx[int(rng.integers(len(tx)))],m,NS[int(rng.integers(3))],min(s,M[m][2]-1),float(rng.uniform(.75,1.35)))); own.append(q)
    od=sorted(range(len(J)),key=lambda i:J[i][1:3]); sp=[od[i::workers] for i in range(workers)]
    with get_context('spawn').Pool(workers) as p: r=p.map(work,[([J[i] for i in s],M,lang) for s in sp])
    out=[[] for _ in sets]
    for s,q in zip(sp,r):
        for i,x in zip(s,q):
            if x is not None and 2400<len(x)<40000: out[own[i]].append(x)
    return out
V=set('AA AE AH AO AW AY EH ER EY IH IY OW OY UH UW'.split()); G=[{'P','B'},{'T','D'},{'K','G'},{'F','V'},{'S','Z'},{'SH','ZH','CH','JH'},{'TH','DH'},{'M','N','NG'},{'L','R'},{'W','UW'},{'Y','IY'}]
def sub(a,b): return 0 if a==b else .5 if (a in V and b in V) or any(a in g and b in g for g in G) else 1.
def dist(p,q):
    d=[j*.9 for j in range(len(q)+1)]
    for i,a in enumerate(p,1):
        e=[i*.9]
        for j,b in enumerate(q,1): e.append(min(d[j]+.9,e[j-1]+.9,d[j-1]+sub(a,b)))
        d=e
    return d[-1]
@functools.lru_cache(None)
def near(word,n=60,least=.6):
    """words that sound close to it; a made-up word is compared through its closest spelling in the dictionary"""
    import cmudict
    D=cmudict.dict(); common=set(json.load(open(R+'/base_small/common_words.json'))); st=lambda p:[re.sub(r'\d','',x) for x in p]
    if word not in D:
        out=[w for w in difflib.get_close_matches(word,[w for w in common if w in D],n=n,cutoff=.45) if dist(w,word)>1]; return out
    t=[st(p) for p in D[word]]; out=[]
    for w in common:
        if w not in D or len(w)<3 or w==word or w.startswith(word) or (word.startswith(w) and len(w)>=len(word)-1): continue
        d=min(dist(a,st(q)) for a in t for q in D[w])
        if d>=least: out.append((round(d,2),w))
    return [w for _,w in sorted(out)[:n]]
def kept(x): return zlib.crc32(x.encode())%3==2          # every third phrase is kept for the exam, training never hears it
def gauged(x): return zlib.crc32(x.encode())//3%5==0     # of the rest, every fifth phrase only sets the limits
def spoken(us):
    """units -> how the voices have to see them"""
    return ' '.join(letters.NAME[u] if letter else SAY.get(u,u) for u,letter in us)
def sound_alikes(phrase,exam=False):
    """the phrase with one word (or one letter of a short form) swapped, and parts of it. Every third swap is kept for the exam"""
    U=letters.units(phrase); one=len(U)==1; pick=lambda L:[x for x in L if kept(x)==exam]
    N=[[(x,True) for x in pick(letters.others(u))] if letter else [(x,False) for x in pick(near(u,least=(1.5 if exam else .6) if one else .95)[:60 if one else 40])] for u,letter in U]   # in a phrase, one tiny change is not a fair mistake
    if one: q=[x for x,_ in N[0]]; return q if exam else q[:27]*2+q
    out=[spoken(U[:i]+[x]+U[i+1:]) for i in range(len(U)) for x in N[i]]
    parts=[spoken(U[:k]) for k in range(1,len(U))]+[spoken(U[k:]) for k in range(1,len(U))]
    return out if exam else out+parts*max(1,len(out)//(4*len(parts)))      # only half of the phrase
# what people really say after "hi" or "hey", and before a name
AFTER='''there|everyone|guys|mom|man|sir|doctor|everybody|folks|my friend|buddy|honey|darling|dude|girls|boys|coach|boss|team|world|google|siri|alexa|computer|robot|baby|grandma|teacher|peter|david|sarah|maria|john|alex|emma
thomas|lisa|kevin|anna|michael|how are you|what is up|can you help me|it is me|nice to meet you|good morning|who is this|come here|look at this|stop it|wait a minute|listen to me|that is great|thank you|see you later|is anyone there|please sit down
i am here|this is mike|let us go|jessica|daniel|laura|chris|nancy|brother|sister|neighbor|captain|professor|again|you two|ladies|kids|tom|jenny|i am back|did you see that|where are you|what time is it|we are home|turn it off'''.replace('\n','|').split('|')
# other people's names: "hey robin" must not wake "hey marvin"
NAMES='''aaron abby adam aditya ajay alan alice amanda amit amy andrea andy angela anita anjali ankit ann anthony arjun arthur ashley austin barbara barry ben betty bill billy bob bobby brandon brenda brian bruce bruno carl
carlos carol caroline charlie chloe cindy claire connor craig crystal cynthia danny dave deepak dennis derek diana divya donna dorothy doug dylan eddie edward elena elizabeth ella ellen emily eric ethan eva evan faith
felix fiona frank fred gary george gina gloria grace greg hannah harry harvey heather helen henry holly howard ian irene isaac ivan ivy jack jackie jacob jake james jamie jane janet jason jay jean jeff jennifer jeremy
jerry jill jim jimmy joe joel jordan jose joseph josh joy joyce juan judy julia julie justin karan karen karl kate kathy katie kavita keith kelly ken kiran kyle larry lauren lena leo leon lewis liam lily linda logan lola
louis lucas lucy luke lynn maggie manish marcus margaret mark marlon martha martin marvin mary mason matt max maya megan meera melissa mia mike mila miles mitchell mohan molly monica morgan nate neha neil nick nicole
nikhil nina noah nora oliver olivia oscar owen pam pamela patrick paul paula penny phil pooja priya rachel rahul raj ralph ravi raymond rebecca richard ricky riya rob robert robin roger rohan rohit ron rosa rose roy ruby
russell ruth ryan sally sam samantha sandra sandy sanjay sara scott sean seth shane sharon shaun shreya simon sita sonia sophie stan stella stephen steve sunil suresh susan tara ted teresa terry tiffany tim tina todd
tony tracy travis trevor tyler vanessa victor vijay vikram vincent wanda warren wayne wendy will willy zach zoe'''.split()
GREET='hi','hey','hello','ok','okay','yo'
BEFORE='the|my|this|your|a new|our|that|his|with|and|some|about the|another|her|no'.split('|')
def neighbours(phrase,exam=False,gauge=False):
    """everyday phrases that begin or end like it: "hi there", "my esp". The exam and the limits have their own ones"""
    U=letters.units(phrase); w=phrase.lower().split()
    if len(w)<2: return []
    import cmudict
    D=cmudict.dict(); st=lambda t:[re.sub(r'\d','',x) for y in t.split() for x in D.get(y,[['?']])[0]]; first=letters.units(w[0]); rest=' '.join(w[1:]); rng=np.random.default_rng(sum(map(ord,phrase))); common=[x for x in json.load(open(R+'/base_small/common_words.json')) if x in D and len(x)>3]
    pick=lambda L:[x for x in L if kept(x)==exam and (exam or gauged(x)==gauge)]; far=lambda x: dist(st(x),st(rest))>=1.5 if rest in D or ' ' in rest else x!=rest
    A=pick(AFTER)+pick([common[i] for i in rng.integers(0,len(common),(60 if w[0] in GREET else 180)*(1 if exam or gauge else 3**(int(os.environ.get('WW_MORE','1'))-1)))])+pick([x for x in NAMES if w[0] in GREET])
    return [y for y in [spoken(first)+' '+x for x in A if far(x)]+[x+' '+spoken(U[len(first):]) for x in pick(BEFORE)]*2 if y!=spoken(U)]   # "the the the" is not like itself
SAY={'mycroft':'my croft'}                                # words that the voices read wrongly, written the way they sound
def spellings(phrase):
    U=letters.units(phrase)
    if any(l for _,l in U):                               # "Hi ee ess pee." flows like real speech; the commas give a slower way
        a=spoken(U); W=a[0].upper()+a[1:]; slow=' '.join(' '.join(spoken([(c,True)])+',' for c in w)[:-1] if letters.short(w) else SAY.get(w,w) for w in phrase.lower().split()); out=[a,W+'.',W+'!',W+'?',W+',',W+'.',slow[0].upper()+slow[1:]+'.']
        return out+[x.replace('zee','zed') for x in out] if 'zee' in a else out
    a=spoken(U); W=' '.join(w.capitalize() for w in a.split()); return [phrase.lower() if a==phrase.lower() else a,W+'.',W+'!',W+'?',W+',']
def real_alikes(phrase):
    """single words to look up in the shared speech: sounds close to a word of the phrase, and for a phrase its own words said alone"""
    ws=[u for u,letter in letters.units(phrase) if not letter]; one=len(phrase.split())==1; return sorted({x for w in ws for x in near(w,least=.6 if one else .95)}|(set() if one else set(ws)))
