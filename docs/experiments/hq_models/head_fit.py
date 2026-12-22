# 主角臉：把 MPFB 中性頭對到概念圖（正面 478 點＋側臉輪廓），再投影膚色。用法：python head_fit.py <暫存資料夾>
import sys,json,numpy as np,cv2
from scipy.interpolate import RBFInterpolator
from scipy.ndimage import gaussian_filter1d,gaussian_filter,grey_closing
import os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));from people import cfg
S=sys.argv[1];CF=cfg(S);R2=len(sys.argv)>2;d=np.load(S+'/head0.npz');P1=dict(np.load(S+'/head1.npz')) if R2 else d  # 第二個參數＝第二輪（接著 head1 收殘差）
V=P1['V'].copy();F=d['F'];cz=float(d['cz']);PX=.32/1024
mp=np.array(json.load(open(S+('/hh_front.png.lm.json' if R2 else '/gg_front.png.lm.json'))));rp=np.array(json.load(open(S+'/ref_front.png.lm.json')))
if CF['id'] in('04','06'):      # 有鬍子：正面抓到的下巴是鬍子底，縮回估計的骨頭下巴，臉側也扣掉鬍子厚度
    ly=(rp[13,1]+rp[14,1])/2;tg=174+(CF['rows'][3]-169)*1.114;q_=np.clip((tg-ly)/(rp[152,1]-ly),.7,1);lo=np.clip((rp[:,1]-ly)/40,0,1);rp[:,1]=np.where(rp[:,1]>ly,ly+(rp[:,1]-ly)*(1+(q_-1)*lo),rp[:,1]);rp[:,0]=247+(rp[:,0]-247)*(1-.035*lo);print('鬍子下巴縮放',round(float(q_),3))
if R2:cz=1.588
M=np.c_[-(mp[:,0]-512)*PX,cz-(mp[:,1]-512)*PX,-mp[:,2]*PX]          # 模型：x, z, 深度（往前為正）
e0,e1=rp[468,:2],rp[473,:2];mid=(e0+e1)/2;ipd=np.linalg.norm(M[468,:2]-M[473,:2]);s=ipd/np.linalg.norm(e1-e0);a=np.arctan2(*(e1-e0)[::-1]);c,q=np.cos(-a),np.sin(-a)
r=(rp[:,:2]-mid)@np.array([[c,q],[-q,c]]);zE=(M[468,1]+M[473,1])/2;R=np.c_[-r[:,0]*s,zE-r[:,1]*s,-rp[:,2]*s]
print('瞳距 mm',ipd*1e3,'比例 mm/px',s*1e3)
# 左右配對取平均（對稱）
mir=np.array([np.argmin(((M[:,:2]-[-m[0],m[1]])**2).sum(1)) for m in M]);mir[468],mir[473]=473,468
sym=lambda A:np.c_[(A[:,0]-A[mir,0])/2,(A[:,1]+A[mir,1])/2,(A[:,2]+A[mir,2])/2]
Ms,Rs=sym(M),sym(R)
# 模型上每個點的真正 3D 位置：正面射線取最前面
T=V[F];tn=np.cross(T[:,1]-T[:,0],T[:,2]-T[:,0])
def hit(x,z):
    p=T[:,:,[0,2]];v0,v1=p[:,1]-p[:,0],p[:,2]-p[:,0];w=np.array([x,z])-p[:,0];D=v0[:,0]*v1[:,1]-v1[:,0]*v0[:,1];D=np.where(abs(D)<1e-14,1,D);b=(w[:,0]*v1[:,1]-v1[:,0]*w[:,1])/D;g=(v0[:,0]*w[:,1]-w[:,0]*v0[:,1])/D;k=(b>=-1e-6)&(g>=-1e-6)&(b+g<=1+1e-6)
    return (T[k,0,1]*(1-b[k]-g[k])+T[k,1,1]*b[k]+T[k,2,1]*g[k]).max() if k.any() else np.nan
Y=np.array([hit(*m[:2]) for m in Ms]);ok=np.isfinite(Y);ok[468:]=False
P=np.c_[Ms[:,0],Y,Ms[:,1]];dd=(Rs[:,2]-Rs[[468,473],2].mean())-(Ms[:,2]-Ms[[468,473],2].mean());dd=np.clip(dd*.6,-.008,.008)
eye=[33,7,163,144,145,153,154,155,133,173,157,158,159,160,161,246,362,382,381,380,374,373,390,249,263,466,388,387,386,385,384,398];dd[eye]=0
lip=[61,185,40,39,37,0,267,269,270,409,291,146,91,181,84,17,314,405,321,375,78,191,80,81,82,13,312,311,310,415,308,95,88,178,87,14,317,402,318,324];dd[lip]=0
if R2:dd[:]=0
D=np.c_[Rs[:,0]-Ms[:,0],dd,Rs[:,1]-Ms[:,1]]
oval=[10,338,297,332,284,251,389,356,454,323,361,288,397,365,379,378,400,377,152,148,176,149,150,136,172,58,132,93,234,127,162,21,54,103,67,109]
D[oval,1]*=.4
print('五官平均差 mm',round(np.linalg.norm((Rs-Ms)[ok][:,:2],axis=1).mean()*1e3,2));print('最大位移 mm',np.abs(D[ok]).max(0)*1e3)
# 固定點：後腦、頭頂、脖子
bk=V[(V[:,1]<-.02)&(V[:,2]>1.52)|(V[:,2]<1.455)|(V[:,2]>1.70)];bk=bk[::max(1,len(bk)//160)]
src=np.r_[P[ok],bk];dst=np.r_[D[ok],np.zeros_like(bk)]
_,ui=np.unique(src.round(5),axis=0,return_index=True);rb=RBFInterpolator(src[ui],dst[ui],kernel='linear',smoothing=2e-4)
mv=lambda A:A+rb(A);V1=mv(V)
# 側臉輪廓：只用鼻根以下（上面被瀏海蓋住，不能當額頭）；高度用 鼻尖／嘴縫／下巴 分段對齊正面
im=cv2.imread(S+'/ref_side.png').astype(float);bg=np.median(im[60:440,:12].reshape(-1,3),0);df=np.abs(im-bg).sum(2);k=1.114*s;ve=169
row=np.arange(*CF['crow']);cx=np.array([np.argmax(gaussian_filter1d(df[v],1)>42) for v in row],float);cx=gaussian_filter1d(cx,1.2)
zk=[zE,Rs[1,1],(Rs[13,1]+Rs[14,1])/2,Rs[152,1]];pz=np.interp(row,CF['rows'],zk);print('對齊高度 mm',[round((q-zE)*1e3,1) for q in zk])
def prof(A):
    global T
    T=A[F];y=np.array([hit(1e-5,q) for q in pz]);y=np.where(np.isfinite(y)&(y>.05),y,-1);return grey_closing(y,13)   # 補平唇縫
for it in range(4):
    my=prof(V1);ty=grey_closing(-cx*k,13);g=np.isfinite(my);off=np.median((my-ty)[g]) if it==0 else off;g&=np.abs(ty+off-my)<.015;ix=np.arange(len(pz));e=np.interp(ix,ix[g],(ty+off-my)[g])
    print('側臉差 mm 平均/最大',round(np.abs(e[g]).mean()*1e3,2),round(np.abs(e[g]).max()*1e3,2))
    if it==3:break
    e=np.clip(gaussian_filter1d(e,3.0),-.008,.008);o=np.argsort(pz)
    z=V1[:,2];lo=gaussian_filter1d(e,14.0);fd=np.where(z>pz.max(),np.exp(-((z-pz.max())/.012)**2),1)*np.where(z<pz.min(),np.exp(-((pz.min()-z)/.008)**2),1)
    dl=np.interp(z,pz[o],lo[o])*fd;dh=np.interp(z,pz[o],(e-lo)[o])*fd   # 大弧度往兩側帶寬、細節只在中央
    sg=np.interp(z,[zk[3],zk[2],zk[1],zk[0]],[.026,.026,.015,.011]);w=np.exp(-(V1[:,0]/sg)**2)*np.clip((V1[:,1]-.055)/.04,0,1)
    V1[:,1]+=w*dl+dh*np.exp(-(V1[:,0]/np.minimum(sg,.013))**2)*np.clip((V1[:,1]-.055)/.04,0,1)
sideY=off
# 眼睛、睫毛：整顆平移＋睫毛跟著眼皮
E=P1['eyes'].copy();sh=[]
for sx,i in((1,468),(-1,473)):
    m=np.sign(E[:,0])==sx;j=i if np.sign(Ms[i,0])==sx else (941-i);t=np.array([Rs[j,0]-Ms[j,0],0,Rs[j,1]-Ms[j,1]]);E[m]+=t;sh.append((t*1e3).round(2).tolist())
print('眼球平移',sh);LA=mv(P1['lash'] if R2 else d['eyelashes'])
np.savez(S+'/head1.npz',V=V1,eyes=E,lash=LA)
json.dump(dict(s=s,mid=mid.tolist(),a=float(a),zE=float(zE),k=k,ve=ve,off=float(sideY),zk=[float(q) for q in zk]),open(S+'/head_cam.json','w'))
