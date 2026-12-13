# 懸空檢查：每個零件（一次 add()）的底部取樣點，是否落在其他零件裡或表面上（容差 5 mm）
import pickle, numpy as np, json
D=pickle.load(open('parts.pkl','rb')); parts=D['parts']
STONE=lambda m: m in ('stone','stone_grey','stone_trim','stone_step','curb','pave','cobble','brick','soot') or m.startswith('roof_') or m.startswith('plaster_')
TOL=0.005
pl=[]
for i,p in enumerate(parts):
    P=np.array(p['P']); 
    if len(P)==0 or not p['F']: pl.append(None); continue
    N=[];C=[]
    for f in p['F']:
        a,b,c=P[f[0]],P[f[1]],P[f[2]]
        n=np.cross(b-a,c-a)
        if np.linalg.norm(n)<1e-12 and len(f)>3: n=np.cross(P[f[2]]-a,P[f[3]]-a)
        L=np.linalg.norm(n)
        if L<1e-12: continue
        N.append(n/L); C.append(P[list(f)].mean(0))
    pl.append((np.array(N),np.array(C),P.min(0),P.max(0)))
lo=np.array([x[2] if x else [1e9]*3 for x in pl]); hi=np.array([x[3] if x else [-1e9]*3 for x in pl])
def inside(pts, j, tol=TOL):
    N,C,_,_=pl[j]
    d=np.einsum('fk,pk->pf',N,pts)-np.einsum('fk,fk->f',N,C)[None,:]
    ok=d.max(1)<=tol
    ok&=np.all(pts>=lo[j]-tol,1)&np.all(pts<=hi[j]+tol,1)
    return ok
def samples(P,F):
    S=[P]
    for f in F:
        for k in range(len(f)): S.append(((P[f[k]]+P[f[(k+1)%len(f)]])/2)[None])
        S.append(P[list(f)].mean(0)[None])
    return np.vstack(S)
out=[]
for i,p in enumerate(parts):
    if pl[i] is None or not STONE(p['mat']) or p['mat'] in ('ground',): continue
    P=np.array(p['P']); S=samples(P,p['F'])
    cand=np.where(np.all(lo<=hi[i]+0.01,1)&np.all(hi>=lo[i]-0.01,1))[0]; cand=cand[cand!=i]
    touch=False
    for j in cand:
        if pl[j] is None: continue
        if inside(S,j).any() or inside(np.array(parts[j]['P']),i).any(): touch=True;break
    # 底部：y 在最低 1 cm 內的取樣點
    miny=P[:,1].min(); B=S[S[:,1]<miny+0.01]
    sup=np.zeros(len(B),bool)
    for j in cand:
        if pl[j] is None: continue
        sup|=inside(B,j)
    gap=None
    if not sup.all():
        # 底下最近的朝上表面：用其他零件的頂點 y（在 xz 範圍內）估
        ub=[]
        for j in cand:
            Pj=np.array(parts[j]['P'])
            ub.append(Pj[:,1][Pj[:,1]<=miny+TOL].max() if (Pj[:,1]<=miny+TOL).any() else -9)
        # 全場地面
        gap=None
    out.append(dict(i=i,mat=p['mat'],tgt=p['tgt'],where=p['where'],touch=touch,miny=round(float(miny),4),
        bot_unsup=round(float(1-sup.mean()),3) if len(B) else None, nb=len(B),
        bb=[np.round(lo[i],3).tolist(),np.round(hi[i],3).tolist()]))
json.dump(out,open('float.json','w'),ensure_ascii=False)
fl=[o for o in out if not o['touch']]
print('stone parts',len(out),'no-contact',len(fl))
for o in fl[:40]: print(o['mat'],o['tgt'],o['where'][:2],o['bb'])
gr=[o for o in out if o['touch'] and o['miny']<0.25 and o['bot_unsup'] and o['bot_unsup']>0.5]
print('grounded with unsupported bottom',len(gr))
from collections import Counter
print(Counter((o['mat'],o['where'][0][0] if o['where'] else '') for o in gr).most_common(30))
