"""Trained word -> ww_model.h for the C++ engine, which calculates with whole numbers. The net passes through as a dict of plain float arrays,
taken from the trained model (from_torch) or from the ww_model.h of a library made before 29 December 2026 (from_header)."""
import re, sys, numpy as np
CFG=((80,40,20,1,1,1),(40,40,20,1,1,1),(40,60,20,2,2,1),(60,60,10,1,1,1),(60,80,10,2,2,1),(80,80,5,1,1,2),(80,80,5,1,1,4),(80,80,5,1,1,8),(80,100,5,1,1,1),(100,100,5,1,1,2),(100,100,5,1,1,4),(100,100,5,1,1,8))
FLOOR=2.
pad=lambda n:(n+15)//16*16; relu=lambda v:np.maximum(v,0)
def from_header(src):
    """reads the older ww_model.h (float engine, 16 bit weights)"""
    arr=lambda n,t:np.array([v.strip().rstrip('f') for v in re.search(n+r'\[\d+\] = \{([^}]*)\}[;,]',src,re.S)[1].replace('\n','').rstrip(',').split(',')],dtype=t)
    w=arr('ww_weights','float32'); f=arr('ww_floats','float32'); c=lambda n:int(re.search(rf'{n} = (\d+);',src)[1]); num=lambda n:float(re.search(rf'{n} = ([-+.\de]+)f',src)[1])
    def lay(t): a,s,r,k=map(int,re.findall(r'\d+',t)); return w[a:a+r*k].reshape(r,k)*f[s:s+r,None]
    L=lambda n:lay(re.search(rf'{n} = \{{(.*?)\}};',src)[1]); P=dict(stem=L('ww_stem')); a=c('ww_stem_bn'); P['stemA'],P['stemB']=f[a:a+80],f[a+80:a+160]; P['b']=[]
    body=re.search(r'ww_blocks\[12\] = \{\n(.*?)\};',src,re.S)[1].split('\n')
    for l,C in zip(body,CFG):
        l=re.search(r'\{\{(.*?)\}, (\d+), (\d+), (\d+), (\d+), (\d+), \{(.*?)\}\}',l); o=C[1]; pb,fw,fb,tw,tb=map(int,l.groups()[1:6]); b=dict(fw=f[fw:fw+3*o].reshape(3,o),fA=f[fb:fb+5*o].reshape(5,o),fB=f[fb+5*o:fb+10*o].reshape(5,o),tw=f[tw:tw+3*o].reshape(3,o),tA=f[tb:tb+o],tB=f[tb+o:tb+2*o],tp=lay(l[7]))
        if C[0]!=o: b.update(proj=lay(l[1]),pA=f[pb:pb+o],pB=f[pb+o:pb+2*o])
        P['b'].append(b)
    a=c('ww_head_dw'); P['dw']=f[a:a+2500].reshape(25,100); P['pw']=L('ww_head_pw'); a=c('ww_head_bn'); P['hA'],P['hB']=f[a:a+200],f[a+200:a+400]; P['out']=L('ww_out'); a=c('ww_out_bias'); P['outB']=f[a:a+64]
    P['c1']=L('ww_c1'); a=c('ww_c1_bias'); P['c1B']=f[a:a+32]; P['c2']=L('ww_c2'); a=c('ww_c2_bias'); P['c2B']=f[a:a+32]; a=c('ww_lin'); P['lin']=f[a:a+33]
    P['mel']=dict(floor=num('ww_mel_floor'),off=num('ww_mel_offset'),scale=num('ww_mel_scale'),start=arr('ww_mel_start','int32'),len=arr('ww_mel_len','int32'),w=arr(r'ww_mel','float32')); return P
def bn(b): a=b.weight/(b.running_var+b.eps).sqrt(); return a.detach().numpy(),(b.bias-b.running_mean*a).detach().numpy()
def from_torch(fast,top):
    """fast: shared half (core.Fast), top: per-word half (core.Top)"""
    n=lambda t:t.detach().numpy(); st=fast.stem; P=dict(stem=n(st[0].weight).reshape(80,25)); P['stemA'],P['stemB']=bn(st[1]); P['b']=[]
    for b in list(fast.low)+list(top.b):
        o=b.f2[0].out_channels; A,B=bn(b.f2[1].bn); tA,tB=bn(b.f1[1]); q=dict(fw=n(b.f2[0].weight)[:,0,:,0].T,fA=A.reshape(o,5).T,fB=B.reshape(o,5).T,tw=n(b.f1[0].weight)[:,0,0,:].T,tA=tA,tB=tB,tp=n(b.f1[3].weight)[:,:,0,0])
        if hasattr(b.proj,'__getitem__'): q['proj']=n(b.proj[0].weight)[:,:,0,0]; q['pA'],q['pB']=bn(b.proj[1])
        P['b'].append(q)
    h=top.eh; P['dw']=n(h[0].weight)[:,0].reshape(100,25).T; P['pw']=n(h[1].weight)[:,:,0,0]; P['hA'],P['hB']=bn(h[2]); P['out']=n(top.out.weight); P['outB']=n(top.out.bias); k=top.head
    P['c1']=n(k.conv[0].weight).transpose(0,2,1).reshape(32,-1); P['c1B']=n(k.conv[0].bias); P['c2']=n(k.conv[2].weight).transpose(0,2,1).reshape(32,-1); P['c2B']=n(k.conv[2].bias); P['lin']=np.concatenate([n(k.out.weight)[0],n(k.out.bias)])
    fe=fast.fe; fb=n(fast.fb); q=[np.flatnonzero(fb[:,j]) for j in range(40)]; P['mel']=dict(floor=float(fe.mel_floor),off=float(fe.mel_offset),scale=float(fe.mel_scale),start=np.array([i[0] for i in q]),len=np.array([i[-1]-i[0]+1 for i in q]),w=np.concatenate([fb[i[0]:i[-1]+1,j] for j,i in enumerate(q)])); return P
def second(net,start,weight):
    """the second look (one net of tools/lab.py) as a dict of float arrays; start: first score from which it is asked, weight: how much its answer counts"""
    n=lambda t:t.detach().numpy(); m,s=n(net.mean)[0,0],n(net.std)[0,0]; a,b=n(net.a.weight)[:,:,0,0],n(net.a.bias); g=np.where(s<.03*np.median(s),0,1/s); L=[(a*g[:,f],b-a@(m[:,f]*g[:,f])) for f in range(5)]     # places that (almost) never change are left out
    k=[c for c in net.b if hasattr(c,'weight')]; order=np.array([c*5+f for f in range(5) for c in range(32)]); w=n(k[0].weight)[:,order]         # the net mixes places as channel, frequency; the engine keeps them as frequency, channel
    for i,c in enumerate(k): L.append(((w if i==0 else n(c.weight)).transpose(0,2,1).reshape(c.out_channels,-1),n(c.bias)))
    return dict(L=L,lin=n(net.o.weight)[0].reshape(32,14).T.reshape(-1),bias=float(n(net.o.bias)[0]),start=float(start),weight=float(weight))
def look_ranges(S,h):
    R=[]; T=len(h); past=lambda v,d:np.concatenate([np.pad(v,((q*d,0),(0,0)))[:T] for q in (2,1,0)],1); top=lambda v:v.max(0)
    a=[relu(h[:,f]@w.T+b) for f,(w,b) in enumerate(S['L'][:5])]; R+=map(top,a); v=np.concatenate(a,1)
    for (w,b),d in zip(S['L'][5:],(1,2,2)): v=relu(past(v,d)@w.T+b); R.append(top(v))
    return R
def ranges(P,x,frames=750):
    """largest value at every place inside the net on some sound (int16), worked out with floats; the sound is cut into independent pieces"""
    x=x[:len(x)//1280*1280].astype('float32')/32767; n=len(x)//160; y=np.concatenate([np.zeros(352,'float32'),x]); w=np.zeros(512,'float32'); w[112:]=.5-.5*np.cos(2*np.pi*(np.arange(400)+1)/401); M=P['mel']; e=np.zeros((n,40),'float32')
    for a in range(0,n,4000):
        p=np.abs(np.fft.rfft(np.stack([y[i*160:i*160+512] for i in range(a,min(n,a+4000))])*w))**2; k=0
        for b in range(40): e[a:a+4000,b]=p[:,M['start'][b]:M['start'][b]+M['len'][b]]@M['w'][k:k+M['len'][b]]; k+=M['len'][b]
    m=(np.log(e+M['floor'])+M['off'])/M['scale']; T=n//2; R=dict(mel=np.abs(m).max()); mp=np.pad(m,((4,1),(2,3))); top=lambda v:np.abs(v).reshape(-1,v.shape[-1]).max(0)
    t=np.arange(T)*2+1; X=np.stack([mp[t+j][:,np.arange(20)*2+i] for i in range(5) for j in range(5)],-1); h=relu(X@P['stem'].T*P['stemA']+P['stemB']); R['stem']=top(h); R['b']=[]
    for b,C in zip(P['b'],CFG):
        ci,o,F,fs,ts,d=C; r={}
        if ci!=o: h=relu(h@b['proj'].T*b['pA']+b['pB']); r['proj']=top(h)
        q=np.pad(h,((0,0),(1,1),(0,0))); y2=(q[:,:-2]*b['fw'][0]+q[:,1:-1]*b['fw'][1]+q[:,2:]*b['fw'][2])[:,::fs]; Fo=F//fs; sub=np.arange(Fo)//(Fo//5); y2=y2*b['fA'][sub]+b['fB'][sub]; r['y2']=top(y2)
        s=np.pad(y2.mean(1),((2*d,0),(0,0))); N=len(y2); v=(s[:N]*b['tw'][0]+s[d:N+d]*b['tw'][1]+s[2*d:]*b['tw'][2])*b['tA']+b['tB']; r['v']=top(v); u=v/(1+np.exp(-np.clip(v,-60,60))); yy=u@b['tp'].T; r['y']=top(yy)
        z=y2+yy[:,None]+(h if ci==o else 0); h=relu(z)[ts-1::ts]; r['out']=top(h); R['b'].append(r)
        if len(R['b'])==8 and 'second' in P: R['second']=look_ranges(P['second'],h)
    q=np.pad(h,((4,0),(2,2),(0,0))); N=len(h); X=sum(q[j:N+j,i:i+5]*P['dw'][i*5+j] for i in range(5) for j in range(5)); R['dw']=top(X); z=relu(X@P['pw'].T*P['hA']+P['hB']); R['pw']=top(z); e=z.mean(1)@P['out'].T+P['outB']; R['emb']=top(e)
    q=np.pad(e,((1,1),(0,0))); z=relu(np.concatenate([q[:-2],q[1:-1],q[2:]],1)@P['c1'].T+P['c1B']); R['c1']=top(z); q=np.pad(z,((1,1),(0,0))); R['c2']=top(relu(np.concatenate([q[:-2],q[1:-1],q[2:]],1)@P['c2'].T+P['c2B'])); return R
def write(P,R,path,note,room=3):
    """room: how much louder than on the calibration sound a value may get before it is cut"""
    W8=[];I32=[];I16=[]; size=lambda A:sum(map(len,A)); unit=lambda m:np.maximum(m,np.max(m)/FLOOR+1e-6)*room/32767
    def layer(w,sin,sout,A=1.,B=0.):                    # sin, sout: size of one unit of every input and output channel; 8 bit rows with the best cut per row, then the step to the next scale
        w=w*sin; r,c=w.shape; m=np.abs(w).max(1)/127+1e-12; best=None
        for g in (1.,.95,.9,.85,.8,.75,.7):
            q=np.clip(np.round(w/(m*g)[:,None]),-127,127); e=((q*(m*g)[:,None]-w)**2).sum(1)
            if best is None: best=[e,q,m*g]
            else: k=e<best[0]; best[1][k]=q[k]; best[2]=np.where(k,m*g,best[2]); best[0]=np.minimum(e,best[0])
        y=np.zeros((r,pad(c)),'int8'); y[:,:c]=best[1]; o='{%d, %d, %d, %d}'%(size(W8),size(I32),r,c); M=np.round(best[2]*A/sout*2.**32); assert np.abs(M).max()<2**31,(path,M.max()); b=np.round(np.broadcast_to(np.asarray(B,'float64')/sout,(r,))+.5); W8.append(y.reshape(-1)); I32.append(np.stack([M,np.clip(b,-2**30,2**30)],1).astype('int32').reshape(-1)); return o
    def total(rows,c,plus=()):                          # 16 bit weights that share one shift; the rows in plus are only added at the end
        a=np.zeros((len(rows),pad(c))); a[:,:c]=rows; f=np.array([k not in plus for k in range(len(a))]); s=int(np.floor(np.log2(32767/np.abs(a[f]).max()))); s=min(s,20); assert s>=4; a[~f]/=2.**s; o='{%d, %d}'%(size(I16),s); I16.append(np.round(a*2.**s).clip(-32767,32767).astype('int16').reshape(-1)); return o
    D=[]; s=unit(R['mel']); up=1/(P['mel']['scale']*s); n=unit(R['stem']); D.append('static const Layer ww_stem = '+layer(P['stem'],s,n,P['stemA'],P['stemB'])+';'); s=n; B=[]
    for b,C,r in zip(P['b'],CFG,R['b']):
        ci,o,F,fs,ts,d=C; pr='{0, 0, 0, 0}'
        if ci!=o: n=unit(r['proj']); pr=layer(b['proj'],s,n,b['pA'],b['pB']); s=n
        y2=unit(r['y2']); f=total(np.concatenate([np.stack([b['fB'][k]/y2]+[b['fw'][j]*b['fA'][k]*s/y2 for j in range(3)]) for k in range(5)]),o,(0,4,8,12,16))
        wide=int(r['v'].max()*1.5>16); v=1/256 if wide else 1/2048; t=total(np.stack([b['tB']/v]+[b['tw'][j]*b['tA']*y2/v for j in range(3)]),o,(0,)); y=unit(r['y']); tp=layer(b['tp'],v,y); out=unit(r['out']); k=total(np.stack([y2/out,y/out]+([s/out] if ci==o and fs==1 else [])),o)
        B.append('  {%s, %s, %s, %s, %s, %d}'%(pr,f,t,tp,k,wide)); s=out
        if len(B)==8: low=out
    D.append('static const ModelBlock ww_blocks[12] = {\n'+',\n'.join(B)+'};'); n=unit(R['dw']); D.append('static const Sum ww_head_dw = '+total(P['dw']*s/n,100)+';'); s=n; n=unit(R['pw']); D.append('static const Layer ww_head_pw = '+layer(P['pw'],s,n,P['hA'],P['hB'])+';'); s=n*(1/5)/(32768//5/32768)
    n=unit(R['emb']); D.append('static const Layer ww_out = '+layer(P['out'],s,n,1.,P['outB'])+';'); s=n; n=unit(R['c1']); D.append('static const Layer ww_c1 = '+layer(P['c1'],np.tile(s,3),n,1.,P['c1B'])+';'); s=n; n=unit(R['c2']); D.append('static const Layer ww_c2 = '+layer(P['c2'],np.tile(s,3),n,1.,P['c2B'])+';')
    lin=np.concatenate([P['lin'][:32]*n,P['lin'][32:]]); look=[]
    if 'second' in P:
        S=P['second']; U=[unit(r) for r in R['second']]; A=[low]*5+[np.tile(np.concatenate(U[:5]),3),np.tile(U[5],3),np.tile(U[6],3)]; rows=[layer(w,q,u,1.,b) for (w,b),q,u in zip(S['L'],A,U)]
        look=['#define WW_SECOND 1','static const Layer ww_look[8] = {'+', '.join(rows)+'};',f'static const float ww_look_from = {S["start"]:.6e}f, ww_look_weight = {S["weight"]:.6e}f;','static const float ww_look_lin[449] = {'+', '.join('%.6ef'%v for v in [*(S['lin']*np.tile(U[7],14)),S['bias']])+'};']
    fl=lambda a:', '.join('%.9gf'%v if '.' in '%.9g'%v or 'e' in '%.9g'%v else '%.1ff'%v for v in a); wr=lambda a,k:',\n'.join(','.join(map(str,a[i:i+k])) for i in range(0,len(a),k)); M=P['mel']; w8,i16,i32=[np.concatenate(q).tolist() for q in (W8,I16,I32)]
    open(path,'w').write('\n'.join(['// Made by the wake word maker. '+note,'#pragma once','#include "ww_engine.h"','namespace WW_NS {','struct ModelBlock { Layer proj; Sum f, t; Layer tp; Sum k; uint8_t wide; };',*D,*look,f'static const float ww_mel_floor = {M["floor"]:.9e}f, ww_mel_offset = {M["off"]:.9e}f, ww_mel_up = {up:.9e}f;',
      'static const uint16_t ww_mel_start[40] = {'+','.join(map(str,M['start']))+'}, ww_mel_len[40] = {'+','.join(map(str,M['len']))+'};',f'static const float ww_mel[{len(M["w"])}] = {{{fl(M["w"])}}};',f'static const float ww_lin[33] = {{{fl(lin)}}};',
      f'alignas(16) static const int32_t ww_i32[{len(i32)}] = {{\n{wr(i32,24)}}};',f'alignas(16) static const int16_t ww_i16[{len(i16)}] = {{\n{wr(i16,40)}}};',f'alignas(16) static const int8_t ww_w8[{len(w8)}] = {{\n{wr(w8,60)}}};','}  // namespace',''])); return len(w8)+2*len(i16)+4*len(i32)+4*len(M['w'])
def calibration(clips,talk,seconds=60):
    """some sound with the word and with talking, at normal level and very loud"""
    a=np.concatenate([np.concatenate([np.zeros(6000,'int16'),c]) for c in clips[:40]]+[talk[:16000*seconds]]).astype('float32'); return np.concatenate([a,np.clip(a/np.abs(a).max()*49000,-32767,32767)]).astype('int16')
def export(fast,top,path,meta,sound,look=None):
    """look: (net, start, weight) of the second look"""
    P=from_torch(fast,top)
    if look: P['second']=second(*look)
    return write(P,ranges(P,sound),path,meta['note'])
