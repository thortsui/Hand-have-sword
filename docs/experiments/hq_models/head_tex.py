# 臉部貼圖：概念圖正面＋側面投影到 UV。用法：python head_tex.py <暫存資料夾> → face_col.png
import sys,json,numpy as np,cv2
from scipy.interpolate import RBFInterpolator
import os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));from people import cfg
S=sys.argv[1];CF=cfg(S);N=2048;d0=np.load(S+'/head0.npz');V=np.load(S+'/head1.npz')['V'];F=d0['F'];L=d0['L'];uv=d0['uv'];C=json.load(open(S+'/head_cam.json'))
PX=.32/1024;mp=np.array(json.load(open(S+'/hh_front.png.lm.json')));rp=np.array(json.load(open(S+'/ref_front.png.lm.json')))
n=np.zeros_like(V);fn=np.cross(V[F[:,1]]-V[F[:,0]],V[F[:,2]]-V[F[:,0]]);[np.add.at(n,F[:,i],fn) for i in range(3)];n/=np.linalg.norm(n,axis=1,keepdims=True)+1e-12
if (n[:,1]*(V[:,1]-.04)).sum()<0:n=-n
# UV 光柵化：位置與法線
pos=np.zeros((N,N,3),np.float32);nr=np.zeros((N,N,3),np.float32);cov=np.zeros((N,N),bool)
for f,l in zip(F,L):
    t=uv[l]*[N,-N]+[0,N];x0,y0=np.floor(t.min(0)-1).astype(int);x1,y1=np.ceil(t.max(0)+1).astype(int);x0,y0=max(x0,0),max(y0,0);x1,y1=min(x1,N-1),min(y1,N-1)
    a,b,c=t;D=(b[0]-a[0])*(c[1]-a[1])-(c[0]-a[0])*(b[1]-a[1])
    if abs(D)<1e-9 or x1<x0 or y1<y0:continue
    X,Y=np.meshgrid(np.arange(x0,x1+1)+.5,np.arange(y0,y1+1)+.5);w1=((X-a[0])*(c[1]-a[1])-(c[0]-a[0])*(Y-a[1]))/D;w2=((b[0]-a[0])*(Y-a[1])-(X-a[0])*(b[1]-a[1]))/D;w0=1-w1-w2;k=(w0>=-.02)&(w1>=-.02)&(w2>=-.02);yy,xx=(Y[k]-.5).astype(int),(X[k]-.5).astype(int);W=np.stack([w0[k],w1[k],w2[k]],1)
    pos[yy,xx]=W@V[f];nr[yy,xx]=W@n[f];cov[yy,xx]=True
P=pos[cov];Q=nr[cov];Q/=np.linalg.norm(Q,axis=1,keepdims=True)
# 正面：模型特徵點 → 照片像素（薄板樣條）
M=np.c_[-(mp[:,0]-512)*PX,1.588-(mp[:,1]-512)*PX];_,u=np.unique(M[:468].round(5),axis=0,return_index=True);cen=M[:468].mean(0);sc=.05
A=np.c_[(M[u]-cen)/sc,np.ones(len(u))];aff=np.linalg.lstsq(A,rp[u,:2],rcond=None)[0];res=rp[u,:2]-A@aff
rb=RBFInterpolator((M[u]-cen)/sc,res,kernel='gaussian',epsilon=2.5,neighbors=40,smoothing=.05)
PX_=P[:,[0,2]].copy()
if CF['mir']:PX_[:,0]=np.where(P[:,0]*CF['mir']>0,-P[:,0],P[:,0])
g=(PX_-cen)/sc;fu=np.c_[g,np.ones(len(g))]@aff;near=(np.abs(P[:,0])<.075)&(P[:,2]<1.66)&(P[:,2]>1.46)&(Q[:,1]>0);r=np.zeros_like(fu);r[near]=rb(g[near]);fu+=r
F0=cv2.imread(S+'/ref_front.png').astype(np.float32);S0=cv2.imread(S+'/ref_side.png').astype(np.float32)
def demole(I):   # 去掉生圖留下的黑點
    u8=I.astype(np.uint8);bh=cv2.morphologyEx(cv2.cvtColor(u8,cv2.COLOR_BGR2GRAY),cv2.MORPH_BLACKHAT,cv2.getStructuringElement(2,(13,13)));return bh
def skinmask(I):
    b,g_,r_=[I[...,i] for i in range(3)];lum=I.mean(2);return ((r_>95)&(r_-b>18)&(lum>85)).astype(np.uint8)
mf=skinmask(F0);ms=skinmask(S0);el=cv2.getStructuringElement(2,(5,5))
keep=np.zeros((512,512),np.uint8)
for ids in([70,63,105,66,107,55,65,52,53,46],[300,293,334,296,336,285,295,282,283,276],[33,246,161,160,159,158,157,173,133,155,154,153,145,144,163,7],[263,466,388,387,386,385,384,398,362,382,381,380,374,373,390,249],[61,185,40,39,37,0,267,269,270,409,291,375,321,405,314,17,84,181,91,146],[48,115,220,45,4,275,440,344,278,294,327,326,2,97,98,64]):
    h=cv2.convexHull(rp[ids,:2].astype(np.int32));cv2.fillConvexPoly(keep,h,1)
kb=cv2.dilate(keep,cv2.getStructuringElement(2,(17,17)))
F1=F0.copy();spots=((demole(F0)>22)&(kb==0)&(cv2.erode(cv2.morphologyEx(mf,cv2.MORPH_CLOSE,cv2.getStructuringElement(2,(15,15))),el)>0)).astype(np.uint8);F1=cv2.inpaint(F0.astype(np.uint8),cv2.dilate(spots,el),5,cv2.INPAINT_TELEA).astype(np.float32)
ko=np.zeros((512,512),np.uint8);cv2.fillConvexPoly(ko,cv2.convexHull(rp[[10,338,297,332,284,251,389,356,454,323,361,288,397,365,379,378,400,377,152,148,176,149,150,136,172,58,132,93,234,127,162,21,54,103,67,109],:2].astype(np.int32)),1)
ey=int(rp[[468,473],1].mean());mf=ko.copy();br=int(rp[[52,282],1].mean())
top=np.zeros_like(keep)
for ids in([70,63,105,66,107,55,65,52,53,46],[300,293,334,296,336,285,295,282,283,276]):cv2.fillConvexPoly(top,cv2.convexHull(rp[ids,:2].astype(np.int32)),1)
for ids in([70,63,105,66,107,55,33,133,159,145],[300,293,334,296,336,285,263,362,386,374]):cv2.fillConvexPoly(top,cv2.convexHull(rp[ids,:2].astype(np.int32)),1)   # 眼皮到眉毛之間
top=cv2.dilate(top,cv2.getStructuringElement(2,(9,9)));sk0=cv2.erode(cv2.morphologyEx(skinmask(F0),cv2.MORPH_OPEN,el),cv2.getStructuringElement(2,(9,9)))*ko;mf[:ey-16]=np.maximum(top,sk0)[:ey-16] if CF['fore'] else top[:ey-16]   # 眉毛以上只留眉毛（其餘是瀏海）
spots=((demole(S0)>22)).astype(np.uint8);spots[:, :110]=0;spots[:200]=0;S1=cv2.inpaint(S0.astype(np.uint8),cv2.dilate(spots,el),5,cv2.INPAINT_TELEA).astype(np.float32)
ms=cv2.erode(cv2.morphologyEx(ms,cv2.MORPH_CLOSE,el),cv2.getStructuringElement(2,(11,11)));ms[405:]=0;ms[:ey-6]=0;ms[:,285:]=0
sf=lambda m,s:cv2.GaussianBlur(m.astype(np.float32),(0,0),s)
dt=lambda m:cv2.distanceTransform(m,cv2.DIST_L2,5);wf=np.where(np.arange(512)[:,None]<ey-14,np.clip(dt(mf)/(14 if CF['fore'] else 7),0,1),np.clip(dt(mf)/34,0,1)).astype(np.float32);ws=np.clip(dt(ms)/40,0,1).astype(np.float32)
def sam(I,q):
    n=len(q);w=4096;h=-(-n//w);m=np.full((h*w,2),-9,np.float32);m[:n]=np.clip(q,-9,9999);m=m.reshape(h,w,2)
    return cv2.remap(I,m,None,cv2.INTER_CUBIC if I.ndim==3 else cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT,borderValue=0).reshape(h*w,-1)[:n]
zk=C['zk'];sv=np.interp(-P[:,2],-np.array(zk),CF['rows']);sv=np.where(P[:,2]>zk[0],C['ve']-(P[:,2]-zk[0])/C['k'],sv);sv=np.where(P[:,2]<zk[3],CF['rows'][3]+(zk[3]-P[:,2])/C['k'],sv);su=np.c_[(C['off']-P[:,1])/C['k'],sv]
def rj(q):return np.where(((q>=1)&(q<=510)).all(1),1,0)
# 去掉照片的大範圍明暗（側面幾乎全去、正面去一半），避免臉頰暗斑
def flat(I,m,s):          # 回傳「細節比例」：照片 ÷ 周圍純皮膚的大範圍顏色
    m=m.astype(np.float32);n=lambda q:(cv2.GaussianBlur(I*m[...,None],(0,0),q),cv2.GaussianBlur(m,(0,0),q)[...,None]);(a1,w1),(a2,w2)=n(s),n(s*3.5);a2=a2/np.maximum(w2,1e-4);k=np.clip(w1/.25,0,1);bl=a1/np.maximum(w1,1e-4)*k+a2*(1-k);return I/np.maximum(bl,25)
F1=flat(F1,(mf>0)&(kb==0)&(F1.mean(2)>95),13)*128;S1=flat(S1,(ms>0)&(S1.mean(2)>90),11)*128
cf=sam(F1,fu);cs=sam(S1,su);sm=lambda x,a,b:(lambda t:t*t*(3-2*t))(np.clip((x-a)/(b-a),0,1))
Wf=sam(wf,fu)[:,0]*sm(Q[:,1],.12,.62)*rj(fu);Ws=sam(ws,su)[:,0]*sm(np.abs(Q[:,0]),.35,.8)*rj(su)*sm(P[:,1],-.02,.02)*CF['side']
ov=(Wf>.35)&(Ws>.2)
W=Wf+Ws*(1-Wf);raw=(cf*Wf[:,None]+cs*(Ws*(1-Wf))[:,None])/np.maximum(W,1e-3)[:,None]
# 全臉統一底色（BGR）＋解剖上的微紅，照片只乘細節
sk=np.array(CF['skin'],float);g3=lambda x,z,sx,sz,ax=P[:,0],az=P[:,2]-C['zE']:np.exp(-((np.abs(ax)-x)/sx)**2-((az-z)/sz)**2)*(P[:,1]>.03)
red=0*g3(.038,-.036,.020,.018);cool=.6*g3(.03,-.095,.04,.016);base=sk*(1-red[:,None]*np.array([.075,.075,.0]))*(1-cool[:,None]*np.array([.0,.02,.045]))
rng=np.random.default_rng(2);nz=cv2.GaussianBlur(rng.normal(0,1,(N,N)).astype(np.float32),(0,0),.9)[cov];nz/=nz.std();base*=1+.010*nz[:,None]
ear=np.exp(-(((np.abs(P[:,0])-.082)/.010)**2))*sm(P[:,2],1.52,1.54)*(P[:,2]<1.60);base*=1-ear[:,None]*np.array([.16,.13,.03])
# 壓低照片自己的明暗（大範圍），保留五官
W=W[:,None];dtl=np.clip(raw/128,0,1.35);dtl=np.where(dtl>1,1+(dtl-1)*.7,dtl);col=base*(dtl*W+(1-W))
# 兩層皮膚（使用者的點子）：裡層暗紅血色、外層半透明膚色；薄的地方（耳、鼻翼、眼皮、唇）與血色區透出較多
from scipy.ndimage import map_coordinates,gaussian_filter
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
E=np.r_[F[:,[0,1]],F[:,[1,2]],F[:,[2,0]]];m=len(V);Ad=coo_matrix((np.ones(len(E)*2),(np.r_[E[:,0],E[:,1]],np.r_[E[:,1],E[:,0]])),(m,m)).tocsr();Ad.data[:]=1;_q,j=cKDTree(V).query(P,k=4);dw=1/(_q+1e-4)
th=np.load(S+'/thick.npy');At=Ad.multiply(1/np.maximum(np.asarray(Ad.sum(1)),1)).tocsr()
for _ in range(6):th=.5*th+.5*(At@th)
tt=(th[j]*dw).sum(1)/dw.sum(1);thin=np.exp(-tt/.009)
def cloud(mm,seed):
    q=((P-P.min(0))/(mm*1e-3)).T+2;g_=np.random.default_rng(seed).normal(0,1,tuple(np.ceil(q.max(1)).astype(int)+4));return map_coordinates(g_,q,order=2)
mot=.6*cloud(9,1)+.4*cloud(3.5,2);eyez=C['zE'];lid=np.exp(-((np.abs(P[:,0])-.031)/.017)**2-((P[:,2]-eyez+.004)/.011)**2)*(P[:,1]>.06)
blood=.8*g3(.040,-.036,.020,.017)+.9*g3(0,-.041,.016,.011)+.45*g3(0,-.105,.018,.011)+.20*lid+.5*ear
op=np.clip(.16+.38*thin+.30*blood+.050*mot,.02,1.0);lin=lambda c:(np.clip(c,0,255)/255)**2.2;o0=np.median(op)
# 血層吸掉綠、藍光（BGR 吸收係數），紅光大多回得來；以中位數校正，整體膚色維持使用者看過的那個
ab=np.array([1.25,1.05,.16]);col=np.clip(lin(col)*np.exp(-(op-o0)[:,None]*ab),0,1)**(1/2.2)*255
print('裡層透出 中位/最大',round(o0,3),round(op.max(),3));tm=np.zeros((N,N),np.uint8);tm[cov]=np.clip(op*255,0,255);cv2.imwrite(S+'/face_blood.png',cv2.dilate(tm,np.ones((5,5),np.uint8)))
# 嘴縫裡面塗暗，不露白
xb=np.clip(((P[:,0]+.03)/.06*30).astype(int),0,29);mz=(np.abs(P[:,2]-zk[2])<.007)&(np.abs(P[:,0])<.03)&(P[:,1]>.06);fr=np.array([P[mz&(xb==i),1].max() if (mz&(xb==i)).any() else 9 for i in range(30)]);inn=np.where(mz,sm(fr[xb]-P[:,1],CF['gap'],CF['gap']+.003),0)[:,None];col=col*(1-inn)+np.array([38,34,70])*inn
# 鬍子底色：立體鬍子下面先鋪一層淡淡的鬍渣色，髮片縫隙才不會透膚
if CF['id'] in('04','06'):
    ze=C['zE'];az_=np.abs(P[:,0]);nq=.003*cloud(2.2,5);up_=np.interp(P[:,1],[.02,.045,.085,.12],[ze-.012,ze-.050,zk[2]-.004,zk[2]-.004]);dn_=np.interp(P[:,1],[.02,.05,.085,.115],[ze-.078,ze-.092,zk[3]+.002,zk[3]-.006])
    bm_=sm(up_-P[:,2]+nq,-.003,.006)*sm(P[:,2]-dn_+nq,-.004,.006)*sm(P[:,1],.022,.040)*sm((az_/.029)**2+((P[:,2]-zk[2]+.001)/.0118)**2,.85,1.25);mu_=sm(P[:,2]+nq*.5,zk[2]+.004,zk[2]+.007)*(1-sm(P[:,2]+nq*.5,zk[1]-.018,zk[1]-.013))*(1-sm(az_,.030,.036))*(P[:,1]>.05)
    k_=np.clip(np.maximum(bm_,mu_),0,1)[:,None]*(.72 if CF['id']=='04' else .60);col=col*(1-k_)+(np.array([34,32,36.]) if CF['id']=='04' else np.array([158,168,176.]))*k_
# 頭皮塗成髮色，髮片縫隙才不會透膚
f=np.degrees(np.arctan2(np.abs(P[:,0]),P[:,1]-.045));hl=C['zE']+CF['hup']+np.interp(f,[0,35,55,66,74,82,96,112,140,180],([.064,.058,.036,.006,-.012] if CF['id'] in('03','05') else [.068,.066,.05,.02,-.012])+[.012,.026,-.012,-.05,-.06]);st_=map_coordinates(np.random.default_rng(9).normal(0,1,(260,260,60)),np.stack([(P[:,0]+.12)/.0011,(P[:,1]+.12)/.0011,(P[:,2]-1.38)/.007]),order=1,mode='wrap');s_=sm(P[:,2]-hl+(.0065 if CF['id']=='03' else .0045)*st_,-.010 if CF['id']=='03' else -.006,.018)*(1-ear);s_=np.clip(s_*.96,0,1)[:,None]      # 髮根一絲一絲淡出
col=col*(1-s_)+np.array(CF['scalp'],float)*s_
im=np.zeros((N,N,3),np.float32);im[cov]=np.clip(col,0,255);u8=im.astype(np.uint8);hole=(~cov).astype(np.uint8);dl=u8.copy();cm=cov.astype(np.uint8)
for _ in range(12):
    k=cv2.dilate(dl,np.ones((3,3),np.uint8));nc=cv2.dilate(cm,np.ones((3,3),np.uint8));dl[(nc>0)&(cm==0)]=k[(nc>0)&(cm==0)];cm=nc
dl[cm==0]=sk;cv2.imwrite(S+'/face_col.png',dl)
