"""Type a word, get an Arduino library.   python make.py "hey nova"   ->   out/HeyNova_WakeWord.zip"""
import sys, os, re, json, time, argparse, subprocess
R=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[R,R+'/tools']
def check(p):
    p=' '.join(p.strip().split())
    if not re.fullmatch(r"[A-Za-z][A-Za-z' ]{2,29}",p): sys.exit('Use 3 to 30 letters, English spelling, no numbers or signs.')
    if len(p.split())>3: sys.exit('Use at most 3 words.')
    return p.replace("'",'')
def main():
    a=argparse.ArgumentParser(); a.add_argument('phrase'); a.add_argument('--steps',type=int,default=1300); a.add_argument('--voices',type=int,default=1800); a.add_argument('--out',default=R+'/out'); a.add_argument('--workers',type=int,default=os.cpu_count()); o=a.parse_args(); phrase=check(o.phrase); low=phrase.lower(); t0=time.time(); say=lambda *x:print(f'[{time.time()-t0:5.0f}s]',*x,flush=True); os.makedirs(o.out,exist_ok=True)
    from wwm import voices
    alike=voices.sound_alikes(low); say('sounds similar:',', '.join(dict.fromkeys(alike[:12]))); sp=voices.spellings(low)
    pos,adv,test=voices.speak([(sp,o.voices,1,'train'),(alike,900,2,'train'),(sp,300,5,'test')],o.workers); say(len(pos),'wake word clips,',len(adv),'sound-alikes,',len(test),'test clips')
    import numpy as np, torch, glob, export_c, pack; from wwm.train import BASE, SR, FRAME, Aug, FT, Fast, Top, events, feats, fit, limit, make, opus, stream
    torch.set_num_threads(o.workers); ix=json.load(open(BASE+'index.json')); calls=json.load(open(BASE+'calls.json')) if os.path.exists(BASE+'calls.json') else {}; ws=set(low.split()); one=len(ws)==1
    def neg(name):                                                          # leave out places where people really say this word
        h=feats(name); k=0; g=ix.get(name,{})
        for a,b in g.get(low,[]): h[max(0,a-2):b+8]=0; k+=1
        for a,b,said in calls.get(name,[]):                                 # calls have no word times, so the whole call goes
            if f' {low} ' in f' {said} ': h[a:b]=0; k+=1
        if k: say('left out',k,'places that contain the word in',name)
        return h
    F=Fast(); fl=opus('ctx'); ctx=lambda rng,L:(lambda a:fl[a:a+L].astype('float32')/32767)(int(rng.integers(0,len(fl)-L)))
    gen=opus('generic'); go=np.load(BASE+'generic_off.npy'); generic=[gen[go[i]:go[i+1]] for i in range(len(go)-1)]
    Hp,Ep=make(pos,4000 if o.voices>=1000 else 500,1,False,F,ctx); Ha,_=make(adv+generic,2400 if o.voices>=1000 else 300,3,True,F,ctx); say('training scenes ready')
    names=sorted({os.path.basename(f).rsplit('_',1)[0] for f in glob.glob(BASE+'tr_*.npz')}); negs=[neg(n) for n in names]; real=[(k,b) for k,n in enumerate(names) for w in voices.real_alikes(low) for a,b in ix.get(n,{}).get(w,[]) if b-a<60]; say(len(real),'places where real people say sound-alikes'); say('shared data loaded:',round(sum(map(len,negs))*.08/3600,1),'hours of other sounds')
    top=Top(F.enc.bake(low)); m=fit(FT(top),Hp,Ep,Ha,negs,o.steps,real=real); best=m.export(top).eval(); del negs; torch.save(best.state_dict(),f'{o.out}/{low.replace(" ","_")}.pt'); say('trained')
    talk=[stream(m,neg(n)) for n in ['test']+['convtest']*('convtest' in calls)]; ln=np.concatenate(talk); H=len(ln)*.08/3600; lim=[max(limit(l,len(l)*.08/3600,r) for l in talk) for r in(.3,.6,1.5)]      # neither read sentences nor free conversation may go over the rate
    res={}; rng=np.random.default_rng(9)
    for name,au in(('quiet room',None),('noise, echo or other voices',Aug(77))):
        X=[]
        for c in test: x=np.zeros(SR*5,'float32'); c=c.astype('float32')/32767*.4; s=SR*2+int(rng.integers(0,FRAME)); x[s:s+len(c)]=c; X.append(x+rng.normal(0,2e-4,len(x)).astype('float32'))
        S=[]
        with torch.no_grad():
            for i in range(0,len(X),50): b=torch.from_numpy(np.stack(X[i:i+50])); S.append(m(F.lower(au(b) if au else b)).max(1).values.numpy())
        S=np.concatenate(S); res[name]=[round(float((S>=t).mean()*100),1) for t in lim]
    f=f'{o.out}/ww_model.h'; size=export_c.export(F,best,f,dict(note=f'Wake word: {phrase}'))
    # the C++ in the library must give the same scores as the trained model
    b=f'{o.out}/check'; subprocess.check_call(['g++','-O2','-I',R+'/engine','-I',o.out,R+'/engine/ww_engine.cpp',R+'/tools/score.cpp','-o',b]); x=np.concatenate([np.concatenate([np.zeros(8000,'int16'),c]) for c in test[:60]]+[fl[:SR*60]]); x=x[:len(x)//FRAME*FRAME]; x.tofile(b+'.pcm'); subprocess.check_call([b,b+'.pcm',b+'.f32']); c=np.fromfile(b+'.f32','float32')
    with torch.no_grad(): d=best(F.lower(torch.from_numpy(x.astype('float32')/32767)[None]))[0].numpy()
    diff=float(np.abs(c[75:]-d[-len(c)+75:]).max()); [os.remove(b+e) for e in('','.pcm','.f32')]; assert diff<.05,f'C++ engine differs by {diff}'; say('C++ engine matches, biggest difference',round(diff,4))
    fa=[events(ln,t) for t in lim]; rows='\n'.join(f'| {n} | '+' | '.join(f'{v}%' for v in r)+' |' for n,r in res.items()); rep=f'Heard, out of {len(test)} clips by computer-made voices that training never used. Real people and real rooms can score lower.\n\n| | STRICT | NORMAL | SENSITIVE |\n|---|---|---|---|\n{rows}\n| Wrong triggers in {H:.1f} hours of English talking | '+' | '.join(map(str,fa))+' |'
    z,c=pack.pack(phrase,f,lim,rep,o.out); os.remove(f); warn=[]
    if res['quiet room'][1]<90: warn.append('This word is hard to hear reliably. Try a longer one, or put "hey" in front.')
    if len(re.sub('[^aeiouy]+',' ',low).split())<3: warn.append('Short words cause more mistakes. Three or more syllables work best.')
    json.dump(dict(phrase=phrase,zip=os.path.basename(z),limits=lim,heard=res,wrong=fa,hours=H,bytes=size,seconds=round(time.time()-t0),warnings=warn),open(f'{o.out}/report.json','w'),indent=1)
    open(f'{o.out}/report.md','w').write(f'# {phrase}\n\n{rep}\n\n'+''.join(f'**Note:** {w}\n\n' for w in warn)); say('done:',z); print(rep); [print('NOTE:',w) for w in warn]
if __name__=='__main__': main()
