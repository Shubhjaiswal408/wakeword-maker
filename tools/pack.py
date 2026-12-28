"""Fill the Arduino library template and zip it."""
import os, re, shutil, zipfile
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def cls(phrase): return ''.join(w[:1].upper()+w[1:].lower() for w in re.findall('[A-Za-z0-9]+',phrase))+'_WakeWord'
def pack(name,model_h,limits,report,out,phrase=None):
    phrase=phrase or name; c=cls(name); d=os.path.join(out,c); shutil.rmtree(d,ignore_errors=True); T=R+'/template'; fill=lambda s:s.replace('@CLASS@',c).replace('@PHRASE@',phrase).replace('@REPORT@',report)
    for root,_,fs in os.walk(T):
        for f in fs:
            q=os.path.join(d,os.path.relpath(root,T)); os.makedirs(q,exist_ok=True); g=f[:-3] if f.endswith('.in') else f
            if g in('WakeWord.h','WakeWord.cpp'): g=c+g[8:]
            open(os.path.join(q,g),'w').write(fill(open(os.path.join(root,f)).read()))
    ns='ww_'+c.split('_')[0].lower()
    for f in('ww_engine.h','ww_engine.cpp'): open(f'{d}/src/{f}','w').write(open(f'{R}/engine/{f}').read().replace('#ifndef WW_NS\n#define WW_NS wwengine\n#endif',f'#undef WW_NS\n#define WW_NS {ns}'))
    shutil.copy(model_h,d+'/src/ww_model.h'); open(d+'/src/ww_limits.h','w').write('// score limits: strict, normal, sensitive\n#pragma once\nstatic const float ww_limits[3] = {%s};\n'%', '.join('%.4ff'%v for v in limits))
    z=os.path.join(out,c+'.zip')
    with zipfile.ZipFile(z,'w',zipfile.ZIP_DEFLATED) as Z:
        for root,_,fs in os.walk(d):
            for f in sorted(fs): p=os.path.join(root,f); Z.write(p,os.path.relpath(p,out))
    return z,c
