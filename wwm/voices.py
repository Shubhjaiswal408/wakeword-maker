"""Computer-made voices: the wake word, sound-alikes, and a test set with voices that training never hears."""
import os, re, json, difflib, numpy as np, scipy.signal as ss
from multiprocessing import get_context
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); T=os.environ.get('WW_VOICES',R+'/voices').rstrip('/')+'/'
M_EN=[('vits-piper-en_US-libritts_r-medium','en_US-libritts_r-medium',904,.62),('vits-piper-en_GB-vctk-medium','en_GB-vctk-medium',109,.2),('vits-piper-en_US-l2arctic-medium','en_US-l2arctic-medium',24,.18)]
def work(a):
    jobs,M,lang=a; import sherpa_onnx as so; from . import languages
    eng={}; out=[None]*len(jobs)
    for i in sorted(range(len(jobs)),key=lambda i:(jobs[i][1],jobs[i][2])):
        text,m,ns,sid,sp=jobs[i]; key=(m,ns)
        if key not in eng:
            eng.clear(); d,f,_,_=M[m]; eng[key]=languages.many(T+d+'/',f) if f.startswith('mix') else so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(vits=so.OfflineTtsVitsModelConfig(model=T+d+'/'+f+'.onnx',tokens=T+d+'/tokens.txt',data_dir=T+d+'/espeak-ng-data',noise_scale=ns[0],noise_scale_w=ns[1]),num_threads=1)))
        g=languages.say(eng[key],text,sid,sp,lang) if M[m][1].startswith('mix') else eng[key].generate(text,sid=sid,speed=sp); x=np.asarray(g.samples,'float32')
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
def sound_alikes(phrase):
    ws=phrase.lower().split(); N=[near(w,least=.6 if len(ws)==1 else .95) for w in ws]   # in a phrase, one tiny change is not a fair mistake
    if len(ws)==1: return N[0][:40]*2+N[0]
    out=[]
    for i,w in enumerate(ws):
        out+=[' '.join(ws[:i]+[x]+ws[i+1:]) for x in N[i][:40]]          # one word swapped
    parts=[' '.join(ws[:k]) for k in range(1,len(ws))]+[' '.join(ws[k:]) for k in range(1,len(ws))]
    return out+parts*max(1,len(out)//(4*len(parts)))                       # only half of the phrase
SAY={'mycroft':'my croft'}                                # words that the voices read wrongly, written the way they sound
def spellings(phrase): phrase=' '.join(SAY.get(w,w) for w in phrase.lower().split()); W=' '.join(w.capitalize() for w in phrase.split()); return [phrase.lower(),W+'.',W+'!',W+'?',W+',']
def real_alikes(phrase):
    """single words to look up in the shared speech: sounds close to a word of the phrase, and for a phrase its own words said alone"""
    ws=phrase.lower().split(); return sorted({x for w in ws for x in near(w,least=.6 if len(ws)==1 else .95)}|(set(ws) if len(ws)>1 else set()))
