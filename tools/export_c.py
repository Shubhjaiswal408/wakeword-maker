"""Trained word -> ww_model.h for the C++ engine (weights as int16, one scale per row)."""
import numpy as np
class Packer:
    def __init__(s): s.w=[];s.nw=0;s.f=[];s.nf=0;s.d=[]
    def fl(s,a): a=np.asarray(a,'float32').reshape(-1); o=s.nf; s.f.append(a); s.nf+=len(a); return o
    def mat(s,m):
        m=np.asarray(m,'float32'); m=m.reshape(len(m),-1); sc=np.abs(m).max(1)/32767+1e-20; o=s.nw; s.w.append(np.round(m/sc[:,None]).astype('int16').reshape(-1)); s.nw+=m.size
        return '{%d, %d, %d, %d}'%(o,s.fl(sc),*m.shape)
def bn(b):
    a=(b.weight/(b.running_var+b.eps).sqrt()); return a.detach().numpy(),(b.bias-b.running_mean*a).detach().numpy()
def export(fast,top,path,meta):
    """fast: shared half (feat.Fast), top: per-word half (feat.Top)"""
    P=Packer(); n=lambda t:t.detach().numpy(); D=[]; c=lambda name,v:D.append(f'static const uint32_t {name} = {v};'); L=lambda name,v:D.append(f'static const Layer {name} = {v};')
    st=fast.stem; L('ww_stem',P.mat(n(st[0].weight))); c('ww_stem_bn',P.fl(np.concatenate(bn(st[1])))); B=[]
    for b in list(fast.low)+list(top.b):
        pr=hasattr(b.proj,'__getitem__'); a=P.mat(n(b.proj[0].weight)) if pr else '{0, 0, 0, 0}'; pb=P.fl(np.concatenate(bn(b.proj[1]))) if pr else 0
        ch=b.f2[0].out_channels; fw=P.fl(n(b.f2[0].weight)[:,0,:,0].T); u,v=bn(b.f2[1].bn); fb=P.fl(np.concatenate([u.reshape(ch,5).T.reshape(-1),v.reshape(ch,5).T.reshape(-1)]))
        tw=P.fl(n(b.f1[0].weight)[:,0,0,:].T); tb=P.fl(np.concatenate(bn(b.f1[1]))); B.append(f'  {{{a}, {pb}, {fw}, {fb}, {tw}, {tb}, {P.mat(n(b.f1[3].weight))}}}')
    D.append('static const ModelBlock ww_blocks[12] = {\n'+',\n'.join(B)+'};')
    h=top.eh; c('ww_head_dw',P.fl(n(h[0].weight)[:,0].transpose(1,2,0))); L('ww_head_pw',P.mat(n(h[1].weight))); c('ww_head_bn',P.fl(np.concatenate(bn(h[2])))); L('ww_out',P.mat(n(top.out.weight))); c('ww_out_bias',P.fl(n(top.out.bias)))
    k=top.head; L('ww_c1',P.mat(n(k.conv[0].weight).transpose(0,2,1))); c('ww_c1_bias',P.fl(n(k.conv[0].bias))); L('ww_c2',P.mat(n(k.conv[2].weight).transpose(0,2,1))); c('ww_c2_bias',P.fl(n(k.conv[2].bias))); c('ww_lin',P.fl(np.concatenate([n(k.out.weight)[0],n(k.out.bias)])))
    fb=n(fast.fb); S=[];N=[];M=[]
    for j in range(40): q=np.flatnonzero(fb[:,j]); S.append(int(q[0])); N.append(int(q[-1]-q[0]+1)); M+=list(fb[q[0]:q[-1]+1,j])
    fl=lambda a:', '.join('%.9gf'%v if '.' in '%.9g'%v or 'e' in '%.9g'%v else '%.1ff'%v for v in a); wr=lambda a,w=400:',\n'.join(a[i:i+w] if isinstance(a,str) else ','.join(map(str,a[i:i+w])) for i in range(0,len(a),w))
    f=np.concatenate(P.f); fe=fast.fe; out=['// Made by the wake word maker. '+meta['note'],'#pragma once','#include "ww_engine.h"','namespace WW_NS {','struct ModelBlock { Layer proj; uint32_t projBn, fw, fBn, tw, tBn; Layer tp; };',*D,
      f'static const float ww_mel_floor = {float(fe.mel_floor):.9e}f, ww_mel_offset = {float(fe.mel_offset):.9e}f, ww_mel_scale = {float(fe.mel_scale):.9e}f;',
      'static const uint16_t ww_mel_start[40] = {'+','.join(map(str,S))+'}, ww_mel_len[40] = {'+','.join(map(str,N))+'};',f'static const float ww_mel[{len(M)}] = {{{fl(M)}}};',
      f'alignas(16) static const float ww_floats[{len(f)}] = {{\n'+',\n'.join(fl(f[i:i+16]) for i in range(0,len(f),16))+'};',f'alignas(16) static const int16_t ww_weights[{P.nw}] = {{\n'+wr(np.concatenate(P.w).tolist(),60)+'};','}  // namespace','']
    open(path,'w').write('\n'.join(out)); return P.nw*2+len(f)*4
