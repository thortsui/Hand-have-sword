import pickle,json,numpy as np,collections
d=pickle.load(open('tri.pkl','rb'));TP,TUV,TM,TN,root=d['TP'],d['TUV'],d['TM'],d['TN'],d['root']
D=json.load(open('doors.json',encoding='utf-8'))['parts']
N=np.cross(TP[:,1]-TP[:,0],TP[:,2]-TP[:,0]);A=np.linalg.norm(N,axis=1)/2;N=N/np.maximum(2*A[:,None],1e-12)
SEAMS=np.array([0.0,0.143,0.320,0.498,0.675,0.852,1.0])
# 每個零件三角形：用 root 對應
r2t=collections.defaultdict(list)
for i,r in enumerate(root): r2t[r].append(i)
# 依中心找零件
cen={}
for r,ts in r2t.items(): cen[r]=TP[ts].reshape(-1,3).mean(0)
keys=np.array(list(cen.keys())); C=np.array([cen[k] for k in keys])
def tris_of(rec):
    k=keys[np.argmin(np.linalg.norm(C-np.array(rec['center']),axis=1))]; return np.array(r2t[k])
def front(ts):
    a=A[ts]; n=N[ts]
    # 最大面積的法線方向
    best=None
    for t in ts:
        m=np.abs(n@N[t])>0.99
        s=(a*m).sum()
        if best is None or s>best[0]: best=(s,N[t])
    m=(n@best[1])>0.99
    return ts[m]
def sliver(u0,u1):
    a=u0%1; b=a+(u1-u0)
    s=np.concatenate([SEAMS+k for k in range(int(np.floor(a))-1,int(np.ceil(b))+2)])
    inside=s[(s>a+1e-4)&(s<b-1e-4)]
    if len(inside)==0: return (b-a)*1.6,(b-a)*1.6,0
    return (inside.min()-a)*1.6,(b-inside.max())*1.6,len(inside)
res=collections.defaultdict(list)
for rec in D:
    if rec['cls'] not in('door_leaf','sign_board','fold_panel','gate_leaf','flowerbox','shutter','shut_other','door_leaf_half'): continue
    ts=tris_of(rec); f=front(ts); U=TUV[f]
    # 哪個 UV 軸是跨紋（板縫方向）：fix_wood 後 v=順紋
    u0,u1=U[:,:,0].min(),U[:,:,0].max(); v0,v1=U[:,:,1].min(),U[:,:,1].max()
    tile=1.2 if rec['mat']=='beam' else 1.6
    L,R,ns=sliver(u0,u1)
    vw=int(np.floor(v1-1e-6)-np.floor(v0+1e-6))
    res[rec['cls']].append(dict(node=rec['node'],c=rec['center'],w=round((u1-u0)*tile,3),h=round((v1-v0)*tile,3),left=round(L*tile/1.6,3),right=round(R*tile/1.6,3),seams=ns,vwrap=vw))
for k,L in res.items():
    sl=np.array([min(r['left'],r['right']) for r in L])
    print(k,len(L),'w med',np.median([r['w'] for r in L]),'h med',np.median([r['h'] for r in L]),'min-edge-board <0.07m:',(sl<0.07).sum(),'median',np.median(sl).round(3),'vwrap counts',collections.Counter(r['vwrap'] for r in L))
    print('  ex',L[:2])
json.dump(res,open('boards.json','w'),ensure_ascii=False,indent=0)
