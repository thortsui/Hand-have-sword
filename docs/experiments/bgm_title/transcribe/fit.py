import numpy as np
P=np.array([50.32,52.57,57.81,52.04,49.04,51.59,55.10,50.18,48.27,50.66,57.88,51.15,48.93,51.25,54.18,50.68])
N=['C','C#','D','Eb','E','F','F#','G','Ab','A','Bb','B']
scales={'maj':[0,2,4,5,7,9,11],'penta':[0,2,4,7,9],'hm':[0,2,3,5,7,8,11]}
res=[]
for nm,sc in scales.items():
  for root in range(12):
    tones=np.array([root+s+12*o for o in range(3,6) for s in sc])
    for c in np.arange(-0.5,0.5,0.02):
      d=P-c; idx=np.abs(d[:,None]-tones[None,:]).argmin(1); err=np.sqrt(((d-tones[idx])**2).mean())
      # also penalize distinct notes collapsing: interval fidelity
      res.append((err,nm,N[root%12],round(c,2),[N[int(x)%12]+str(int(x)//12-1) for x in tones[idx]]))
res.sort(key=lambda r:r[0])
seen=set()
for r in res:
  k=(r[1],r[2])
  if k in seen: continue
  seen.add(k); print('%.3f %s %s off%+.2f %s'%(r[0],r[2],r[1],r[3],' '.join(r[4])))
  if len(seen)>12: break
