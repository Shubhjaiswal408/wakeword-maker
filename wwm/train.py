"""Training of the per-word half on ready-made features."""
import time
from .ft import *
import torch.nn.functional as TF
W=40; TAIL=.6
def scene(rng,c,ctx,neg=False,over=0.):
    L=W*FRAME; x=np.zeros(L,'float32'); c=c.astype('float32')/32767
    if rng.random()<.6: f=rng.uniform(.82,1.22); c=np.interp(np.arange(int(len(c)/f))*f,np.arange(len(c)),c).astype('float32')
    c=c/(np.abs(c).max()+1e-6)*.5; m=80; c[:m]*=np.linspace(0,1,m); c[-m:]*=np.linspace(1,0,m)
    e=L-int(rng.uniform(0,TAIL)*SR) if not neg else L-int(rng.uniform(-.2,1.2)*SR); s=e-len(c); a,b=max(0,s),min(L,e)
    if b>a: x[a:b]=c[a-s:b-s]
    if rng.random()<.5:                                  # someone was already talking just before
        p=ctx(rng,L); g=int(rng.uniform(.02,.35)*SR); q=max(0,s-g); 
        if q>800: x[:q]+=p[:q]*rng.uniform(.3,1.2)
    if rng.random()<.12: p=ctx(rng,L); x[min(L,e+800):]+=p[min(L,e+800):]*rng.uniform(.3,1.)
    if over and rng.random()<over:                       # a TV or other people talk at the same time
        p=ctx(rng,L); v=np.sqrt((c**2).mean()); x+=p*v/(np.sqrt((p**2).mean())+1e-6)*10**(-rng.uniform(3.,20.)/20)
    return x,e
def make(cl,n,seed,neg,F,ctx,bs=64,over=0.):
    rng=np.random.default_rng(seed); aus=[Aug(seed),Aug(seed+500,p_noise=.65,p_rir=.4,snr_db=(-3.,35.))]; H=np.zeros((n,W,80,5),'float16'); E=np.zeros(n,'int64')
    for k in range(0,n,bs):                              # every second batch has cleaner rooms
        b=[scene(rng,cl[int(rng.integers(len(cl)))],ctx,neg,over) for _ in range(min(bs,n-k))]; H[k:k+len(b)]=squeeze(F.lower(aus[k//bs%2](torch.from_numpy(np.stack([q[0] for q in b])))).numpy()); E[k:k+len(b)]=[q[1] for q in b]
    return torch.from_numpy(H),torch.from_numpy(E)
def fit(ft,Hp,Ep,Ha,negs,steps=800,seed=0,lr=1e-3,log=100,np_=40,na=28,nn_=60,nh=36,K=24,ch=32,real=(),nr=14,scan=30000,keep=900,dev='cpu',mine=0.):
    """train the per-word half; np_ wake words, na sound-alikes, nn_ other speech per step (nh of them hard ones after mining); real: places (stream, last step) where real people say sound-alikes; mine: this share of the sound-alikes in every step are the ones that fool it most"""
    rng=np.random.default_rng(seed); torch.manual_seed(seed); ft.to(dev).train(); opt=torch.optim.AdamW(ft.parameters(),lr=lr,weight_decay=.001)
    sch=torch.optim.lr_scheduler.LambdaLR(opt,lambda s:min(1,(s+1)/50)*.5*(1+np.cos(np.pi*min(1,s/steps)))); ema=copy.deepcopy(ft); ends=(torch.arange(W-K,W)+1)*FRAME; sz=np.array([len(x) for x in negs],float); hard=None; worst=None; t0=time.time(); cut=lambda q,a:negs[q][a:a+W]
    for s in range(steps):
        if s in (int(steps*.3),int(steps*.6)):            # look for sounds that still fool it, and train on those
            ema.eval(); hs=[]
            for qi,q in enumerate(negs):
                m=min(len(q),scan); a=int(rng.integers(0,max(1,len(q)-m))); l=stream(ema,q[a:a+m]); used=[]
                for z in np.argsort(-l)[:3000]:
                    if all(abs(z-u)>12 for u in used[-80:]): used.append(z); hs.append((l[z],qi,a+z))
                    if len(used)>=500: break
            if mine:
                with torch.no_grad(): a=torch.cat([ema(Ha[i:i+64].float(),last=K).amax(1) for i in range(0,len(Ha),64)]).numpy()
                worst=np.argsort(-a)[:len(a)//8]; print(f'  sound-alikes, worst {a[worst[0]]:.1f} {a[worst[-1]]:.1f}',flush=True)
            hs.sort(reverse=True); hard=[(q,z) for _,q,z in hs[:keep]]; print(f'  mined, worst {hs[0][0]:.1f} {hs[300][0]:.1f} {hs[-1][0]:.1f} {time.time()-t0:.0f}s',flush=True)
        n2=nh if hard else 0; n3=min(nr,len(real)); ip=torch.from_numpy(rng.integers(0,len(Hp),np_)); ia=rng.integers(0,len(Ha),na)
        if worst is not None: k=int(na*mine); ia[:k]=worst[rng.integers(0,len(worst),k)]
        ia=torch.from_numpy(ia); r=[cut(q,int(rng.integers(0,len(negs[q])-W))) for q in rng.choice(len(negs),nn_-n2-n3,p=sz/sz.sum())]
        for _ in range(n3): q,z=real[int(rng.integers(len(real)))]; r.append(cut(q,int(np.clip(z-W+1+int(rng.integers(-2,8)),0,len(negs[q])-W))))
        for _ in range(n2): q,z=hard[int(rng.integers(len(hard)))]; r.append(cut(q,int(np.clip(z-W+1+int(rng.integers(0,8)),0,len(negs[q])-W))))
        x=torch.cat([Hp[ip],Ha[ia],torch.from_numpy(np.stack(r))]).float(); y=torch.zeros(len(x),K); v=torch.ones(len(x),K); e=Ep[ip][:,None]; t=ends[None]
        y[:np_]=((t>=e)&(t<=e+.5*SR)).float(); v[:np_]=((y[:np_]>0)|(t<e-.25*SR)).float(); ps=(y*v).sum(); ns=((1-y)*v).sum(); w=4+12*s/steps; tot=0.; x,y,v,ps,ns=[q.to(dev) for q in (x,y,v,ps,ns)]
        for q in range(0,len(x),ch):
            l=ft(x[q:q+ch],last=K); b=TF.binary_cross_entropy_with_logits(l,y[q:q+ch],reduction='none')*v[q:q+ch]; loss=((b*y[q:q+ch]).sum()/ps+w*2*(b*(1-y[q:q+ch])).sum()/ns)/(1+w); loss.backward(); tot+=loss.item()
        torch.nn.utils.clip_grad_norm_(ft.parameters(),5.); opt.step(); sch.step(); opt.zero_grad(); d=min(.995,(1+s)/(10+s))
        with torch.no_grad():
            for a_,b_ in zip(ema.parameters(),ft.parameters()): a_.mul_(d).add_(b_,alpha=1-d)
        if (s+1)%log==0: print(f'  step {s+1} loss {tot:.4f} {time.time()-t0:.0f}s',flush=True)
    return ema.cpu().eval()
def average(models):
    """one model from several that started from the same weights: the mistakes that only one of them makes mostly cancel out"""
    m=copy.deepcopy(models[0]); S=[x.state_dict() for x in models]; m.load_state_dict({k:(sum(s[k] for s in S)/len(S) if v.is_floating_point() else v) for k,v in S[0].items()}); return m.eval()
