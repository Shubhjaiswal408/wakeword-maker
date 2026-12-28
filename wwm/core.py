"""Shared parts: paths, the frozen lower half of LiveKit's micro encoder, sound mixing, streaming scores."""
import os, sys, copy, json, glob, numpy as np, torch
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); BASE=os.environ.get('WW_BASE',R+'/base/'); BASE=BASE.rstrip('/')+'/'
os.environ['LIVEKIT_WAKEWORD_ENCODERS']=R+'/base_small/encoders'
from .lkt.encoders import load_pretrained
from .lkt.nn import FRAME, N_CTX
from .lkt import augment as A
SR=16000
def opus(name):
    import soundfile as sf
    fs=sorted(glob.glob(f'{BASE}{name}_*.opus'),key=lambda f:int(f.rsplit('_',1)[1][:-5])); assert fs,f'{name} is missing in {BASE}'
    return np.concatenate([sf.read(f,dtype='int16')[0] for f in fs])
def feats(name):
    mx=np.load(BASE+'feat_scale.npy'); fs=sorted(glob.glob(f'{BASE}{name}_*.npz'),key=lambda f:int(f.rsplit('_',1)[1][:-4])); assert fs,f'{name} is missing in {BASE}'
    out=[]
    for f in fs: q=np.load(f)['arr_0']; h=np.empty(q.shape,'float16'); [h.__setitem__(slice(a,a+20000),np.square(q[a:a+20000].astype('float32')/255)*mx) for a in range(0,len(q),20000)]; out.append(h)
    return np.concatenate(out)
class Packed:
    """the same features kept as 8 bit numbers in memory (half the size); slices come out as floats"""
    def __init__(s,name):
        s.mx=np.load(BASE+'feat_scale.npy'); fs=sorted(glob.glob(f'{BASE}{name}_*.npz'),key=lambda f:int(f.rsplit('_',1)[1][:-4])); assert fs,f'{name} is missing in {BASE}'
        s.q=np.concatenate([np.load(f)['arr_0'] for f in fs]) if len(fs)>1 else np.load(fs[0])['arr_0']
    def __len__(s): return len(s.q)
    def __getitem__(s,k): return np.square(s.q[k].astype('float32')*(1/255))*s.mx
    def __setitem__(s,k,v): assert v==0; s.q[k]=0
def _mulaw(x):                                          # telephone quality
    T=x.shape[1]; X=torch.fft.rfft(x); X[:,X.shape[1]//2:]=0; y=torch.fft.irfft(X,T); mu=255.; q=torch.sign(y)*torch.log1p(mu*y.abs().clamp(max=1))/np.log1p(mu); q=torch.round((q+1)/2*mu)/mu*2-1; return torch.sign(q)*((1+mu)**q.abs()-1)/mu
A.mulaw_8k=_mulaw
_noise=None
class Aug:                                              # rooms, noise, other talkers, loudness, phone codecs
    def __init__(s,seed=0,**kw):
        global _noise
        if _noise is None: _noise=opus('noise').astype('float32')/32767
        s.noise=A.GpuNoise(_noise,'cpu'); s.r=torch.from_numpy(np.load(BASE+'rir.npy').astype('float32')); s.cfg=A.robust_aug(**{**dict(snr_db=(-3.,28.),p_quiet=.12),**kw}); s.g=torch.Generator().manual_seed(seed); torch.manual_seed(seed)
    def __call__(s,b): return A.augment(b,s.cfg,s.noise,s.r,babble=torch.roll(b,1,0) if len(b)>1 else None,gen=s.g,noise_only=None)[0]
def squeeze(h):                                         # the same rounding as the packed data, so training cannot tell them apart
    mx=np.load(BASE+'feat_scale.npy'); o=np.empty(h.shape,'float16')
    for a in range(0,len(h),4000): o[a:a+4000]=np.square(np.round(np.sqrt(np.clip(np.asarray(h[a:a+4000],'float32')/mx,0,1))*255)/255)*mx
    return o
class Fast:
    """Sound -> features of the shared lower half, (time in 80 ms steps, 80, 5)"""
    def __init__(s):
        s.enc=load_pretrained('micro'); s.det=s.enc.det; fe=s.det.encoder.frontend; s.fe=fe; w=np.zeros(512,'float32'); w[112:]=np.hanning(402)[1:-1]; s.win=torch.from_numpy(w); s.fb=fe.fb
        s.low=copy.deepcopy(s.det.encoder.blocks[:-4]).eval(); s.stem=copy.deepcopy(s.det.encoder.stem).eval()
    @torch.no_grad()
    def mel(s,wav): x=torch.nn.functional.pad(wav,(352,0)); f=x.unfold(1,512,160)*s.win; p=torch.fft.rfft(f); return s.fe.compress((p.real**2+p.imag**2)@s.fb)
    @torch.no_grad()
    def lower(s,wav): n=wav.shape[1]//FRAME; m=s.mel(wav)[:,:n*8]; return s.low(s.stem(m.transpose(1,2)[:,None])).permute(0,3,1,2)[:,:n]
class Top(torch.nn.Module):
    """The part that changes per word: last 4 blocks + head"""
    def __init__(s,det): super().__init__(); e=det.encoder; s.b=copy.deepcopy(e.blocks[-4:]); s.eh=copy.deepcopy(e.head); s.out=copy.deepcopy(e.out); s.norm=copy.deepcopy(det.norm); s.head=copy.deepcopy(det.head)
    def emb(s,h): return s.out(s.eh(s.b(h.permute(0,2,3,1))).mean(2).transpose(1,2))
    def forward(s,h): f=s.norm(s.emb(h)); w=f.unfold(1,N_CTX,1).permute(0,1,3,2); B,k=w.shape[:2]; return s.head(w.reshape(B*k,N_CTX,-1)).reshape(B,k)
@torch.no_grad()
def stream(top,h,win=750,ctx=60,bs=8):
    dev=next(top.parameters()).device; n=len(h); out=np.full(n,-20.,'float32'); st=list(range(0,n,win))
    for k in range(0,len(st),bs):
        b=np.zeros((len(st[k:k+bs]),win+ctx,80,5),'float32')
        for j,q in enumerate(st[k:k+bs]): a=max(0,q-ctx); e=min(n,q+win); b[j,ctx-(q-a):ctx+e-q]=h[a:e]
        l=top(torch.from_numpy(b).to(dev)).cpu().numpy()
        for j,q in enumerate(st[k:k+bs]): m=min(win,n-q); out[q:q+m]=l[j,ctx-(N_CTX-1):ctx-(N_CTX-1)+m]
    return out
def events(lg,thr):                                     # wrong triggers, at most one per 2 seconds like the library
    e=0; last=-99
    for t in np.flatnonzero(lg>=thr):
        if t-last>25: e+=1; last=t
    return e
def limit(lg,hours,rate):
    lo,hi=-20.,30.
    for _ in range(40):
        m=(lo+hi)/2
        if events(lg,m)/hours>rate: lo=m
        else: hi=m
    return hi
def long(F, x, aug=None, win=375, ctx=75, bs=8):
    """one long recording -> features; the windows overlap so that the encoder has heard what came before"""
    n, out = len(x) // FRAME, np.zeros((len(x) // FRAME, 80, 5), 'float16')
    starts = list(range(0, n, win))
    for k in range(0, len(starts), bs):
        b = np.zeros((len(starts[k:k + bs]), (win + ctx) * FRAME), 'float32')
        for j, q in enumerate(starts[k:k + bs]):
            y = x[max(0, q - ctx) * FRAME:min(n, q + win) * FRAME].astype('float32') / 32767
            s = (ctx - (q - max(0, q - ctx))) * FRAME
            b[j, s:s + len(y)] = y
        t = torch.from_numpy(b)
        h = F.lower(aug(t) if aug else t).numpy()
        for j, q in enumerate(starts[k:k + bs]):
            m = min(win, n - q)
            out[q:q + m] = h[j, ctx:ctx + m]
    return out
