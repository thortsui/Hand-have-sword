import pickle,json,numpy as np,collections
d=pickle.load(open('tri.pkl','rb'));TP,TUV,TM,TN,root=d['TP'],d['TUV'],d['TM'],d['TN'],d['root']
D=json.load(open('doors.json',encoding='utf-8'))['parts']
A0,E1,E2=TP[:,0],TP[:,1]-TP[:,0],TP[:,2]-TP[:,0]
def ray(o,dr,maxd=20):
    h=np.cross(dr,E2); a=(E1*h).sum(1); ok=np.abs(a)>1e-12; f=np.where(ok,1/np.where(ok,a,1),0)
    s=o-A0; u=f*(s*h).sum(1); q=np.cross(s,E1); v=f*(q@dr); t=f*(E2*q).sum(1)
    hit=ok&(u>=0)&(v>=0)&(u+v<=1)&(t>1e-4)&(t<maxd)
    if not hit.any(): return None
    i=np.where(hit)[0][np.argmin(t[hit])]; return round(float(t[i]),3),TM[i]
doors=[r for r in D if r['cls']=='door_leaf' and r['ext'][2]>2]
print('full doors',len(doors))
out=[]
for r in doors:
    lo,hi=np.array(r['lo']),np.array(r['hi']); c=np.array(r['center'])
    # 正面朝向：最薄軸
    thin=np.argmin(hi-lo)
    if thin==1: continue
    # 門洞：門板左右緣外 1 cm 處，往房子內外打光線
    ax=0 if thin==2 else 2
    res=[]
    for side,xx in (('L',lo[ax]-0.01),('R',hi[ax]+0.01)):
        o=c.copy(); o[ax]=xx; o[1]=1.2
        for sg in (1,-1):
            dr=np.zeros(3); dr[thin]=sg
            res.append((side,sg,ray(o,dr)))
    # 上緣
    o=c.copy(); o[1]=hi[1]+0.01
    out.append((r['node'],np.round(c,2).tolist(),res, 'top:',[ray(o,np.array(v,float)) for v in ([0,0,1],[0,0,-1])]))
for x in out[:26]: print(x)
