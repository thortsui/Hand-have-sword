# 底部離地量：對每個貼近地面（miny<0.6）的石材／牆零件，底部取樣點往下打射線，量到下面最近表面的距離
import pickle, numpy as np, json
from collections import defaultdict
D=pickle.load(open('parts.pkl','rb')); parts=D['parts']
exec(open('float_check.py',encoding='utf8').read().split('out=[]')[0])
def tris(j):
    P=np.array(parts[j]['P']); T=[]
    for f in parts[j]['F']:
        for k in range(1,len(f)-1): T.append((P[f[0]],P[f[k]],P[f[k+1]]))
    return T
def down_hit(p, T):
    best=-1e9
    for a,b,c in T:
        # 投影到 xz 做重心座標
        v0=np.array([c[0]-a[0],c[2]-a[2]]);v1=np.array([b[0]-a[0],b[2]-a[2]]);v2=np.array([p[0]-a[0],p[2]-a[2]])
        d00=v0@v0;d01=v0@v1;d11=v1@v1;d20=v2@v0;d21=v2@v1;den=d00*d11-d01*d01
        if abs(den)<1e-14: continue
        u=(d11*d20-d01*d21)/den; v=(d00*d21-d01*d20)/den
        if u>=-1e-6 and v>=-1e-6 and u+v<=1+1e-6:
            y=a[1]+u*(c[1]-a[1])+v*(b[1]-a[1])
            if y<=p[1]+TOL and y>best: best=y
    return best
res=[]
for i,p in enumerate(parts):
    if pl[i] is None or not STONE(p['mat']) or p['mat'] in ('cobble','pave','curb'): continue
    P=np.array(p['P']); miny=P[:,1].min()
    if miny>0.6: continue
    S=samples(P,p['F']); B=S[S[:,1]<miny+0.01]
    cand=np.where(np.all(lo[:,[0,2]]<=hi[i,[0,2]]+0.01,1)&np.all(hi[:,[0,2]]>=lo[i,[0,2]]-0.01,1)&(lo[:,1]<=miny+0.01))[0]; cand=cand[cand!=i]
    T=[t for j in cand if pl[j] is not None for t in tris(j)]
    sup=np.zeros(len(B),bool)
    for j in cand:
        if pl[j] is not None: sup|=inside(B,j)
    gaps=[]
    for q,s in zip(B,sup):
        if s: gaps.append(0.0); continue
        h=down_hit(q,T); gaps.append(float(q[1]-h) if h>-1e8 else 99.0)
    g=np.array(gaps)
    res.append(dict(i=i,mat=p['mat'],tgt=p['tgt'],where=p['where'][:2],miny=round(float(miny),3),gmax=round(float(g.max()),4),frac=round(float((g>TOL).mean()),3),bb=[np.round(lo[i],2).tolist(),np.round(hi[i],2).tolist()]))
json.dump(res,open('float2.json','w'),ensure_ascii=False)
bad=[r for r in res if r['gmax']>TOL]
print('checked',len(res),'bottom gap>5mm',len(bad))
agg=defaultdict(list)
for r in bad: agg[(r['mat'],r['where'][0][0] if r['where'] else r['tgt'],r['where'][0][1] if r['where'] else 0)].append(r)
for k,v in sorted(agg.items(),key=lambda kv:-len(kv[1])):
    gm=[x['gmax'] for x in v]; print(k,len(v),'gap',round(min(gm),3),'~',round(max(gm),3),'frac',round(np.mean([x['frac'] for x in v]),2),'eg',v[0]['bb'])
