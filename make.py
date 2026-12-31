"""Type a word, get an Arduino library.   python make.py "hey nova"   ->   out/HeyNova_WakeWord.zip"""
import sys, os, re, json, time, argparse, subprocess
R=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[R,R+'/tools']
def check(p):
    p=' '.join(p.strip().split())
    if not re.fullmatch(r"[A-Za-z][A-Za-z' ]{2,29}",p): sys.exit('Use 3 to 30 letters, English spelling, no numbers or signs.')
    if len(p.split())>3: sys.exit('Use at most 3 words.')
    return p.replace("'",'')
def check_name(p):
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9 ]{2,69}",p): sys.exit('The library name needs at least 3 English letters.')
    return p
def main():
    a=argparse.ArgumentParser(); a.add_argument('phrase'); a.add_argument('--steps',type=int,default=800); a.add_argument('--voices',type=int,default=1800); a.add_argument('--lang',default='en',help='language of the word: en, hi, es, ...'); a.add_argument('--name',help='library name in English letters, needed when the word is written in another script'); a.add_argument('--out',default=R+'/out'); a.add_argument('--tries',type=int,default=2); a.add_argument('--scenes',type=int,default=4000); a.add_argument('--packs',default='3',help='voice packs for the training, for experiments'); a.add_argument('--seed',type=int,default=0,help='another number gives another model'); a.add_argument('--detail',action='store_true',help='also save all scores, for experiments'); a.add_argument('--mine',type=float,default=0.); a.add_argument('--more',type=int,default=1); a.add_argument('--workers',type=int,default=os.cpu_count()); o=a.parse_args(); os.environ['WW_PACKS']=o.packs; os.environ['WW_MORE']=str(o.more); from wwm import languages; other=o.lang!='en'; phrase=languages.check(o.phrase,o.lang) if other else check(o.phrase); libname=check_name(o.name or (languages.scripts.library(o.lang,phrase) if other else phrase)); low=phrase.lower(); t0=time.time(); say=lambda *x:print(f'[{time.time()-t0:5.0f}s]',*x,flush=True); os.makedirs(o.out,exist_ok=True)
    from wwm import voices
    lx=languages.data(o.lang) if other else None; alike=languages.sound_alikes(low,lx['words']) if other else voices.sound_alikes(low); say('sounds similar:',', '.join(dict.fromkeys(alike[:12]))); sp=languages.spellings(low,o.lang) if other else voices.spellings(low)
    daily=[] if other else voices.neighbours(low); gauge=[] if other else voices.neighbours(low,gauge=True)
    if not other and not daily: gauge=[x for x in dict.fromkeys(alike) if voices.gauged(x)]; alike=[x for x in alike if not voices.gauged(x)]      # a single word: some of its sound-alikes set the limits
    pos,adv,day,test,near=voices.speak([(sp,o.voices,1,'train'),(alike,900 if daily or other else 1800,2,'train'),(daily or alike,1200*o.more if daily else 1,3,'train'),(sp,600,5,'test'),(gauge or alike,300 if gauge else 1,7,'test')],o.workers,o.lang); adv+=day; say(len(pos),'wake word clips,',len(adv),'sound-alikes,',len(test),'test clips')
    import numpy as np, torch, glob, export_c, pack; from wwm.train import BASE, SR, FRAME, Aug, FT, Fast, Top, average, events, fit, limit, make, opus, stream; from wwm.core import Packed; from wwm.look import WEIGHT, judge, train_second
    torch.set_num_threads(o.workers); ix=json.load(open(BASE+'index.json')); calls={}; [calls.update(json.load(open(f))) for f in glob.glob(BASE+'calls*.json')]; calls.update(lx['calls'] if other else {}); ws=set(low.split()); one=len(ws)==1
    def neg(name):                                                          # leave out places where people really say this word
        h=Packed(name); k=0; g=ix.get(name,{})
        for a,b in g.get(low,[]): h[max(0,a-2):b+8]=0; k+=1
        for a,b,said in calls.get(name,[]):                                 # calls have no word times, so the whole call goes
            if f' {low} ' in f' {said} ': h[a:b]=0; k+=1
        if k: say('left out',k,'places that contain the word in',name)
        return h
    F=Fast(); fl=opus('ctx'); fl,tv=fl[:-SR*1200],fl[-SR*1200:]; ctx=lambda rng,L:(lambda a:fl[a:a+L].astype('float32')/32767)(int(rng.integers(0,len(fl)-L)))
    gen=opus('generic'); go=np.load(BASE+'generic_off.npy'); generic=[gen[go[i]:go[i+1]] for i in range(len(go)-1)]
    Hp,Ep=make(pos,o.scenes if o.voices>=1000 else 500,1+100*o.seed,False,F,ctx,over=.4); Ha,_=make(adv+generic,(3600+1200*(o.more-1) if daily else 2400) if o.voices>=1000 else 300,3+100*o.seed,True,F,ctx,over=.4); say('training scenes ready')
    names=sorted({os.path.basename(f).rsplit('_',1)[0] for f in glob.glob(BASE+'tr_*.npz')}); negs=[neg(n) for n in names]; real=[(k,b) for k,n in enumerate(names) for w in ([] if other else voices.real_alikes(low)) for a,b in ix.get(n,{}).get(w,[]) if b-a<60]; say(len(real),'places where real people say sound-alikes'); say('shared data loaded:',round(sum(map(len,negs))*.08/3600,1),'hours of other sounds')
    # talking that only sets the limits; for other languages also two hours of that language
    dev=['test','convtest']+sorted({os.path.basename(f).rsplit('_',1)[0] for f in glob.glob(BASE+'dev22*.npz')}); groups=[([neg(n) for n in dev],(.05,.3,1))]+([([neg('langlim')],(.5,1,2))] if other else [])
    fresh=neg('langtest') if other else None; hours=lambda T:sum(map(len,T))*.08/3600; H=sum(hours(T) for T,_ in groups); rooms=(('quiet room',None),('noise, echo or other voices',77)); scenes={}
    for name,au in rooms:                                                   # the test: voices that training never used, in two kinds of rooms
        rng=np.random.default_rng(9); au=Aug(au) if au else None; X=[]
        for c in test: x=np.zeros(SR*5,'float32'); c=c.astype('float32')/32767*.4; s=SR*2+int(rng.integers(0,FRAME)); x[s:s+len(c)]=c; X.append(x+rng.normal(0,2e-4,len(x)).astype('float32'))
        with torch.no_grad(): scenes[name]=[F.lower(au(b) if au else b) for b in (torch.from_numpy(np.stack(X[i:i+50])) for i in range(0,len(X),50))]
    def scores(m,h,look): l=stream(m,h); return judge(l,h,*look) if look else l
    def clips(m,b,look):                                                    # the best score of every test clip
        l=m(b).numpy()
        if not look: return l.max(1)
        full=np.full(b.shape[:2],-20.,'float32'); full[:,b.shape[1]-l.shape[1]:]=l; return np.array([judge(x,h.numpy(),*look).max() for x,h in zip(full,b)])
    def exam(m,look=None):                                                  # limits, and the best score of every test clip
        S=[[scores(m,h,look) for h in T] for T,_ in groups]; lim=[max(limit(np.concatenate(l),hours(T),q[i]) for l,(T,q) in zip(S,groups)) for i in range(3)]      # no kind of talking may go over its rate
        with torch.no_grad(): return np.concatenate([x for l in S for x in l]),lim,{k:np.concatenate([clips(m,b,look) for b in v]) for k,v in scenes.items()}
    # train more than once and keep the best one or their average; the choice uses every second clip, the report only the others
    tries=[fit(FT(Top(F.enc.bake(low))),Hp,Ep,Ha,negs,o.steps,seed=k+100*o.seed,real=real,scan=10**9,mine=o.mine) for k in range(o.tries)]; tries+=[average(tries)] if len(tries)>1 else []; seen=[]
    for k,t in enumerate(tries):
        r=exam(t); q=float(np.mean([(s[::2]>=th).mean() for s in r[2].values() for th in r[1][1:]])); seen.append((q,k)); say('try',k+1 if k<o.tries else 'average',f'{q*100:.1f}%',[round(x,2) for x in r[1]])
    q,k=max(seen); m=tries[k]; best=m.export(Top(F.enc.bake(low))).eval(); torch.save(best.state_dict(),f'{o.out}/{libname.lower().replace(" ","_")}.pt'); say('trained')
    look=train_second(m,Hp,Ha,negs); del negs; ln,lim,S=exam(m,look); say('second look ready, it starts at',round(look[0],2),'limits',[round(x,2) for x in lim])
    lim=[max(x,look[0]+.1) for x in lim]                                    # below its start the second look never spoke
    first=list(lim); g=np.zeros(0)
    if gauge:                                                               # "hey guys" is not "hey jarvis": 15 of 100 of these very similar phrases may pass NORMAL, 7 STRICT, 30 SENSITIVE, or more when the word itself would then be missed. Measured on 11 words x 3 models: a harder rule loses far more real calls than it stops mistakes
        rng=np.random.default_rng(11); X=[]
        for c in near: x=np.zeros(SR*5,'float32'); c=c.astype('float32')/32767*.4; s=SR*2+int(rng.integers(0,FRAME)); x[s:s+len(c)]=c; X.append(x+rng.normal(0,2e-4,len(x)).astype('float32'))
        with torch.no_grad(): g=np.concatenate([clips(m,F.lower(torch.from_numpy(np.stack(X[i:i+50]))),look) for i in range(0,len(X),50)])
        top=S['quiet room'][::2]; old,lim=lim,[max(a,min(float(np.quantile(g,q))+.01,float(np.quantile(top,h)))) for a,q,h in zip(lim,(.93,.85,.7),(.03,.02,.005))]; say('limits after',len(g),'everyday phrases',[round(x,2) for x in lim],'before',[round(x,2) for x in old])
    res={n:[round(float((s[1::2]>=t).mean()*100),1) for t in lim] for n,s in S.items()}
    f=f'{o.out}/ww_model.h'; size=export_c.export(F,best,f,dict(note=f'Wake word: {libname}'),export_c.calibration(test,fl),look=(look[1],look[0],WEIGHT))
    # the C++ in the library must give nearly the same scores as the trained model (it rounds to whole numbers); the pauses let every word start a new moment
    b=f'{o.out}/check'; subprocess.check_call(['g++','-O2','-I',R+'/engine','-I',o.out,R+'/engine/ww_engine.cpp',R+'/tools/score.cpp','-o',b]); x=np.concatenate([np.concatenate([np.zeros(28000,'int16'),c]) for c in test[:60]]+[fl[:SR*60]]); x=x[:len(x)//FRAME*FRAME]; x.tofile(b+'.pcm'); subprocess.check_call([b,b+'.pcm',b+'.f32']); c=np.fromfile(b+'.f32','float32')
    with torch.no_grad(): h=F.lower(torch.from_numpy(x.astype('float32')/32767)[None])[0].numpy()
    d=judge(stream(best,h),h,*look); d=d[-len(c):]; c=c[-len(d):]
    # the median: where the first half is close to its start, one of the two may ask for the second look and the other not. A small difference is fine: the exam below listens with this C++ engine, so its mistakes count there
    e=np.abs(c[75:]-d[75:]); diff=float(np.median(e)); agree=float(((c>=lim[1])==(d>=lim[1])).mean()); [os.remove(b+e) for e in('.pcm','.f32')]; assert diff<1 and agree>.96,f'C++ engine differs by {diff}, {agree}'; say('C++ engine matches, usual difference',round(diff,3),'same answer in',round(agree*100,2),'%')
    fa=[events(ln,t) for t in lim]; more=''; local=None; ex=None; fail=[]
    if not other:                                                           # the exam: voices of another maker, their numbers are the ones people see
        from wwm import exam; ex=exam.take(low,b,lim,tv,o.workers); ex.pop('voices'); o.detail and np.savez_compressed(o.out+'/detail.npz',talk=ln.astype('float16'),hours=H,first=first,limits=lim,start=look[0],gauge=g,**{'dev '+k:v for k,v in S.items()},**{'exam '+k:v for k,v in ex['scores'].items()}); ex,lim,moved=exam.settle(ex,lim); [ex.pop(k) for k in ('scores','texts')]; say('exam:',ex['heard'],'similar phrases',ex['similar']['wrong'],'of',ex['similar']['phrases'],ex['similar']['which']); mine={n:[round(float((s[1::2]>=t).mean()*100),1) for t in lim] for n,s in S.items()}; res=ex['heard']; moved and say('too eager, so every setting is one step stricter:',[round(x,2) for x in lim]); fa=[events(ln,t) for t in lim]; say('voices like those in the training:',mine)
        fail=exam.verdict(ex); say('PASSED' if not fail else 'NOT PASSED: '+' '.join(fail))
    os.remove(b)
    if other: l=scores(m,fresh,look); fb=[events(l,t) for t in lim]; local=dict(hours=round(len(fresh)*.08/3600,2),wrong=fb); more=f'\n| Wrong triggers in {len(fresh)*.08/3600:.1f} hours of {languages.NAME[o.lang]} talking, not used for anything else | '+' | '.join(map(str,fb))+' |'
    rows='\n'.join(f'| {n} | '+' | '.join(f'{v}%' for v in r)+' |' for n,r in res.items()); rep=f'Heard, out of {ex["clips"] if ex else len(test)//2} recordings of computer-made voices that training never used. Real people and real rooms can score lower.\n\n| | STRICT | NORMAL | SENSITIVE |\n|---|---|---|---|\n{rows}\n| Wrong triggers in {H:.1f} hours of talking (the limits were set on it) | '+' | '.join(map(str,fa))+' |'+more
    if ex: more+=f'\n| Woken up by {ex["similar"]["phrases"]} similar phrases | '+' | '.join(map(str,ex['similar']['wrong']))+' |'; rep+=more
    z,c=pack.pack(libname,f,lim,rep,o.out,phrase); os.remove(f); warn=[]
    if res['quiet room'][1]<85: warn.append('This word is hard to hear reliably. Try a longer one, or put "hey" in front.')
    if not other and len(re.sub('[^aeiouy]+',' ',low).split())<3: warn.append('Short words cause more mistakes. Three or more syllables work best.')
    json.dump(dict(passed=not fail,why=fail,exam=ex and dict(ex,trained_like=mine),phrase=phrase,name=libname,lang=o.lang,zip=os.path.basename(z),limits=lim,heard=res,wrong=fa,hours=H,local=local,bytes=size,seconds=round(time.time()-t0),warnings=warn),open(f'{o.out}/report.json','w'),indent=1)
    open(f'{o.out}/report.md','w').write(f'# {phrase}\n\n{rep}\n\n'+''.join(f'**Note:** {w}\n\n' for w in warn)); say('done:',z); print(rep); [print('NOTE:',w) for w in warn]
if __name__=='__main__': main()
