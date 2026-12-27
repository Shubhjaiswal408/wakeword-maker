"""Run the real library in the ESP32-S3 emulator. python run.py build_dir segs.npz out.json parts"""
import sys, json, os, subprocess, numpy as np; os.environ['BD']=sys.argv[1]; sys.path.insert(0,'/home/user/lab/py'); import mkimg
from concurrent.futures import ThreadPoolExecutor
def flash(o):
    f=bytearray(b'\xff'*(16<<20))
    for off,p in((0,'boot.bin'),(0x8000,'part.bin'),(0x10000,'rig.bin')): b=open(sys.argv[1]+'/'+p,'rb').read(); f[off:off+len(b)]=b
    open(o,'wb').write(f)
z=np.load(sys.argv[2]); x,o=z['x'],z['o']; n=len(o)-1; P=int(sys.argv[4]); T=sys.argv[3]; flash(T+'.fl')
def go(k):
    ids=list(range(n))[k::P]; mkimg.sd([x[o[i]:o[i+1]] for i in ids],'A=1',f'{T}.{k}.sd'); subprocess.call(['/home/user/lab/rig/runq.sh',T+'.fl',f'{T}.{k}.sd',f'{T}.{k}.log','1500']); os.remove(f'{T}.{k}.sd'); t=open(f'{T}.{k}.log',errors='ignore').read().replace('\r',''); r={}
    for l in t.split('\n'):
        q=l.split()
        if l.startswith('S '): r[ids[int(q[1])]]=(int(q[2]),float(q[3]))
        if l[:4] in('BEGI','DONE') and k==0: print(l)
    if 'DONE' not in t: print('NOT DONE',t[-900:])
    return r
with ThreadPoolExecutor(P) as e: R={}; [R.update(r) for r in e.map(go,range(P))]
json.dump(R,open(T,'w')); print(sum(v[0] for v in R.values()),'of',n,'heard')
