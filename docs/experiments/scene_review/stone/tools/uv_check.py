# glb 石材 UV 檢查：三角形 UV 拉伸、轉角接縫（同一條 3D 邊兩側貼圖座標換算成公尺後的錯位）
import sys, json, numpy as np
from collections import defaultdict
sys.path.insert(0, r'D:/Documents/ThorWorkSpace/MR Sword game/assets/models/src_scene')
from fix_wood import load_glb, acc_view, node_mats
GLB=sys.argv[1] if len(sys.argv)>1 else r'D:/Documents/ThorWorkSpace/MR Sword game/assets/models/street/street.glb'
j,b=load_glb(GLB)
MN=[m['name'] for m in j['materials']]
STONE={'stone','stone_grey','stone_trim','stone_step','curb','pave','cobble','brick','soot','ground','roof_red','roof_slate','roof_brown','roof_orange'}
TILE=dict(cobble=2.4,pave=1.5,curb=1.4,ground=3.0,stone=2.0,stone_grey=2.4,stone_trim=1.2,stone_step=1.0,brick=1.4,soot=2.0,roof_red=1.6,roof_slate=1.6,roof_brown=1.6,roof_orange=1.6)
NM=node_mats(j)
data=defaultdict(lambda: dict(P=[],UV=[],obj=[]))
for mi,mesh in enumerate(j['meshes']):
    for nname,W in NM.get(mi,[]):
        for pr in mesh['primitives']:
            m=MN[pr.get('material',0)]
            if m not in STONE: continue
            P=acc_view(j,b,pr['attributes']['POSITION'])[0].astype(float)
            UV=acc_view(j,b,pr['attributes']['TEXCOORD_0'])[0].astype(float)
            I=acc_view(j,b,pr['indices'])[0].reshape(-1,3).astype(int)
            Pw=(W[:3,:3]@P.T).T+W[:3,3]
            data[m]['P'].append(Pw[I]); data[m]['UV'].append(UV[I]); data[m]['obj']+= [nname]*len(I)
rep={}
for m,d in data.items():
    T=np.concatenate(d['P']); U=np.concatenate(d['UV'])
    a3=0.5*np.linalg.norm(np.cross(T[:,1]-T[:,0],T[:,2]-T[:,0]),axis=1)
    e1=U[:,1]-U[:,0]; e2=U[:,2]-U[:,0]; au=0.5*np.abs(e1[:,0]*e2[:,1]-e1[:,1]*e2[:,0])
    ok=a3>1e-6
    r=au[ok]/a3[ok]; med=np.median(r)
    # 各向異性：UV→3D 的兩個奇異值比
    an=[]
    for t,u in zip(T[ok],U[ok]):
        E=np.stack([t[1]-t[0],t[2]-t[0]],1); F=np.stack([u[1]-u[0],u[2]-u[0]],1)
        try: J=E@np.linalg.inv(F)
        except np.linalg.LinAlgError: an.append(99); continue
        s=np.linalg.svd(J,compute_uv=False); an.append(s[0]/max(s[1],1e-9))
    an=np.array(an)
    n=np.cross(T[:,1]-T[:,0],T[:,2]-T[:,0]); n/=np.linalg.norm(n,axis=1,keepdims=True)+1e-12
    # 邊對照
    E=defaultdict(list)
    for ti in np.where(ok)[0]:
        for k in range(3):
            pa,pb=T[ti,k],T[ti,(k+1)%3]; ua,ub=U[ti,k],U[ti,(k+1)%3]
            ka=tuple(np.round(pa,3)); kb=tuple(np.round(pb,3))
            if ka>kb: ka,kb,ua,ub=kb,ka,ub,ua
            E[(ka,kb)].append((ti,ua,ub))
    corner=0; seam=0; offs=[]; flatseam=0; flat=0; curved=0; curvedseam=0
    tile=TILE[m]
    for k,L in E.items():
        if len(L)!=2: continue
        (t1,u1a,u1b),(t2,u2a,u2b)=L
        dih=np.degrees(np.arccos(np.clip(abs(n[t1]@n[t2]) if False else n[t1]@n[t2],-1,1)))
        dd=np.concatenate([u1a-u2a,u1b-u2b]); dd=(dd+0.5)%1.0-0.5   # 貼圖重複：差整數張圖不算錯位
        off=np.abs(dd).max()*tile
        if dih<1:
            flat+=1; flatseam+= off>0.01
        elif dih<40:
            curved+=1; curvedseam+= off>0.02
        else:
            corner+=1; s=off>0.02; seam+=s
            if s: offs.append(off)
    rep[m]=dict(tris=int(ok.sum()),median_ratio=float(med),m_per_uv=float(1/np.sqrt(med)),stretch_hi=int((r>2*med).sum()),stretch_lo=int((r<0.5*med).sum()),
                aniso_gt1_3=int((an>1.3).sum()),aniso_max=float(an.max()),corner_edges=corner,corner_seams=seam,corner_seam_pct=round(100*seam/max(corner,1),1),
                corner_off_median_m=round(float(np.median(offs)) if offs else 0,3),corner_off_p90=round(float(np.percentile(offs,90)) if offs else 0,3),
                flat_edges=flat,flat_seams=flatseam,curved_edges=curved,curved_seams=curvedseam)
    print(m,rep[m])
json.dump(json.loads(json.dumps(rep,default=float)),open('uv_report.json','w'),ensure_ascii=False,indent=1)
