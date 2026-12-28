"""The per-word half rewritten with plain matrix maths, so it trains quickly on a normal processor."""
from .core import *
import torch.nn as nn, torch.nn.functional as TF
class Aff(nn.Module):                                   # frozen-statistics batch norm as scale + shift, trained relative to its start
    def __init__(s,bn,shape=None,perm=False):
        super().__init__(); a=(bn.weight/torch.sqrt(bn.running_var+bn.eps)).detach(); b=(bn.bias-bn.running_mean*a).detach()
        if shape: a,b=a.reshape(shape),b.reshape(shape)
        if perm: a,b=a.t().contiguous(),b.t().contiguous()
        s.register_buffer('a0',a.clone()); s.register_buffer('b0',b.clone()); s.g=nn.Parameter(torch.zeros_like(a)); s.d=nn.Parameter(torch.zeros_like(b)); s.perm=perm
    def ab(s): return s.a0*(1+s.g),s.b0+s.d
    def forward(s,x): a,b=s.ab(); return torch.addcmul(b,x,a) if False else x*a+b
    def back(s,bn): a,b=[(v.t() if s.perm else v).reshape(-1).detach() for v in s.ab()]; bn.weight.data.copy_(a*torch.sqrt(bn.running_var+bn.eps)); bn.bias.data.copy_(b+bn.running_mean*a)
P=lambda t:nn.Parameter(t.detach().clone().contiguous())
class Blk(nn.Module):
    def __init__(s,b):
        super().__init__(); s.pr=not isinstance(b.proj,nn.Identity); s.dil=b.f1[0].dilation[1]; s.trans=b.trans
        if s.pr: s.pw=P(b.proj[0].weight[:,:,0,0].t()); s.pn=Aff(b.proj[1])
        s.fw=P(b.f2[0].weight[:,0,:,0].t()); s.fn=Aff(b.f2[1].bn,(b.f2[0].out_channels,5),True); s.tw=P(b.f1[0].weight[:,0,0,:].t()); s.tn=Aff(b.f1[1]); s.cw=P(b.f1[3].weight[:,:,0,0].t())
    def forward(s,x):                                   # (B,T,5,C)
        if s.pr: x=torch.relu(s.pn(x@s.pw))
        p=TF.pad(x,(0,0,1,1)); x2=s.fn(p[:,:,:5]*s.fw[0]+p[:,:,1:6]*s.fw[1]+p[:,:,2:]*s.fw[2]); m=x2.mean(2); T=m.shape[1]; d=s.dil
        q=TF.pad(m,(0,0,2*d,0)); y=TF.silu(s.tn(q[:,:T]*s.tw[0]+q[:,d:T+d]*s.tw[1]+q[:,2*d:]*s.tw[2]))@s.cw
        if s.training: y=y*(torch.rand(y.shape[0],1,y.shape[2],device=y.device)>.1)/.9
        return torch.relu((x2 if s.trans else x+x2)+y[:,:,None])
    def back(s,b):
        if s.pr: b.proj[0].weight.data[:,:,0,0]=s.pw.detach().t(); s.pn.back(b.proj[1])
        b.f2[0].weight.data[:,0,:,0]=s.fw.detach().t(); s.fn.back(b.f2[1].bn); b.f1[0].weight.data[:,0,0,:]=s.tw.detach().t(); s.tn.back(b.f1[1]); b.f1[3].weight.data[:,:,0,0]=s.cw.detach().t()
class FT(nn.Module):
    def __init__(s,top):
        super().__init__(); s.b=nn.ModuleList([Blk(b) for b in top.b]); s.dw=P(top.eh[0].weight); s.hw=P(top.eh[1].weight[:,:,0,0].t()); s.hn=Aff(top.eh[2]); s.ow=P(top.out.weight.t()); s.ob=P(top.out.bias)
        h=top.head; s.c1=P(h.conv[0].weight); s.c1b=P(h.conv[0].bias); s.c2=P(h.conv[2].weight); s.c2b=P(h.conv[2].bias); s.lw=P(h.out.weight.t()); s.lb=P(h.out.bias)
    def emb(s,h):                                       # (B,T,80,5)
        x=h.permute(0,1,3,2)
        for b in s.b: x=b(x)
        B,T,Fq,Ch=x.shape; y=TF.conv2d(TF.pad(x.permute(0,3,2,1),(4,0,2,2)),s.dw,groups=Ch).permute(0,3,2,1)
        return torch.relu(s.hn(y@s.hw)).mean(2)@s.ow+s.ob
    @staticmethod
    def c3(x,w,b): n,L,c=x.shape; p=TF.pad(x,(0,0,1,1)); return torch.relu(p[:,:L]@w[:,:,0].t()+p[:,1:L+1]@w[:,:,1].t()+p[:,2:]@w[:,:,2].t()+b)
    def hd(s,f):                                        # every 16-frame window; interior convolutions shared between windows
        w=f.unfold(1,N_CTX,1).permute(0,1,3,2); B,k=w.shape[:2]; z=s.c3(s.c3(w.reshape(B*k,N_CTX,-1),s.c1,s.c1b),s.c2,s.c2b).mean(1); return (z@s.lw+s.lb).reshape(B,k)
    def forward(s,h,last=None): f=s.emb(h); return s.hd(f[:,-(last+N_CTX-1):] if last else f)
    def export(s,top):
        t=copy.deepcopy(top); [a.back(b) for a,b in zip(s.b,t.b)]; t.eh[0].weight.data.copy_(s.dw.detach()); t.eh[1].weight.data[:,:,0,0]=s.hw.detach().t(); s.hn.back(t.eh[2]); t.out.weight.data.copy_(s.ow.detach().t()); t.out.bias.data.copy_(s.ob.detach())
        h=t.head
        for a,b in ((h.conv[0].weight,s.c1),(h.conv[0].bias,s.c1b),(h.conv[2].weight,s.c2),(h.conv[2].bias,s.c2b),(h.out.weight,s.lw.t()),(h.out.bias,s.lb)): a.data.copy_(b.detach())
        return t
