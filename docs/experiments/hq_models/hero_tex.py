# 主角衣服貼圖：每塊布一格（公尺比例），深藍羊毛布＋沿邊的金色符文刺繡。輸出 顏色、金屬粗糙（ORM）、法線
import sys,math,numpy as np
from PIL import Image,ImageDraw,ImageFilter
OUT=sys.argv[1];N=2048;G=4;C=N//G;SS=2;R=np.random.default_rng(3)
# 格子：名稱 → (欄,列,寬m,高m,要刺繡的邊)
CELLS=dict(front=(0,0,.30,.50,'LRB'),tail=(1,0,.62,.62,'LRB'),torso=(2,0,.36,.50,'F'),sleeve=(3,0,.40,.55,''),cape=(0,1,1.2,.34,'B'),ctail=(1,1,.22,.75,'LRB'),collar=(2,1,.45,.07,'LRB'),cuff=(3,1,.32,.11,'TB'),shirt=(0,2,.3,.55,'S'),pants=(1,2,.5,.6,''),boot=(2,2,.4,.45,'L'),lining=(3,2,.5,.5,'I'))
col=np.zeros((N,N,3),np.float32);met=np.zeros((N,N),np.float32);rough=np.full((N,N),.85,np.float32);hgt=np.zeros((N,N),np.float32)
def noise(s,b): return np.asarray(Image.fromarray((R.random((s,s))*255).astype('uint8')).resize((C,C),Image.BICUBIC).filter(ImageFilter.GaussianBlur(b)),np.float32)/255-.5
for n,(cx,cy,w,h,ed) in CELLS.items():
    y,x=np.mgrid[0:C,0:C].astype(np.float32);X,Y=x/C*w*1000,y/C*h*1000
    big=noise(12,8);fine=noise(C,0)
    if n=='shirt': b=np.array([205,196,176.]);wv=np.sin(X*2.1)*np.sin(Y*2.1)*.3
    elif n=='boot': b=np.array([62,42,30.]);wv=noise(90,1)*1.4
    elif n=='lining': b=np.array([150,138,116.]);wv=np.sin(X*2.4)*np.sin(Y*2.4)*.3
    elif n=='pants': b=np.array([17,22,40.]);wv=np.sin((X+Y)*2.2)*.35
    else: b=np.array([19,28,56.]);wv=np.sin((X+Y)*2.2)*.35
    c=b*(1+.35*big[...,None]+.10*fine[...,None]+.05*wv[...,None]);g=Image.new('L',(C*SS,C*SS),0);d=ImageDraw.Draw(g);px=lambda u,v:(u/w*C*SS,v/h*C*SS)
    def line(p,t): d.line([px(*q) for q in p],fill=255,width=max(2,int(t/w*C*SS)),joint='curve')
    def motif(p0,dr,nr,L):   # 沿邊的符文：內外兩條線＋尖角回紋
        KO=.62 if w<.25 or n=='cape' else .85;q=lambda s,o:(p0[0]+dr[0]*s+nr[0]*o*KO,p0[1]+dr[1]*s+nr[1]*o*KO);T=.0013
        line([q(0,.013),q(L,.013)],T);k=max(1,int(L/.062));st=L/k
        for i in range(k):
            s=i*st;line([q(s,.018),q(s+st*.30,.046),q(s+st*.42,.030),q(s+st*.5,.058),q(s+st*.58,.030),q(s+st*.70,.046),q(s+st,.018)],T);line([q(s+st*.22,.018),q(s+st*.5,.024),q(s+st*.78,.018)],T)
            line([q(s+st*.5,.064),q(s+st*.46,.070),q(s+st*.5,.076),q(s+st*.54,.070),q(s+st*.5,.064)],T)
    if 'L' in ed and n not in('collar','boot'): motif((0,0),(0,1),(1,0),h)
    if 'R' in ed and n!='collar': motif((w,0),(0,1),(-1,0),h)
    if 'B' in ed and n not in('collar','cuff'): motif((0,h),(1,0),(0,-1),w)
    if n=='torso': motif((0,0),(0,1),(1,0),h)
    if n=='collar':
        for i in range(6): a=(i+.5)*w/6;line([(a-.03,.035),(a,.015),(a+.03,.035),(a,.055),(a-.03,.035)],.0014)
    if n=='cuff':
        for i in range(8): a=(i+.5)*w/8;line([(a-.02,.06),(a-.008,.03),(a,.05),(a+.008,.03),(a+.02,.06),(a,.085),(a-.02,.06)],.0014)
    if n=='shirt':
        dk=np.exp(-((X-w*500)/2.2)**2);c*=1-.35*dk[...,None]
        for i in range(12): u,v=px(w/2+.008,.03+i*.042);r=.0045/w*C*SS;d.ellipse([u-r,v-r*w/h,u+r,v+r*w/h],fill=120)
    g=np.asarray(g.resize((C,C),Image.LANCZOS),np.float32)/255
    au=np.array([176,134,66.])*(1+.3*fine[...,None]);c=c*(1-g[...,None])+au*g[...,None]
    s=(slice(cy*C,cy*C+C),slice(cx*C,cx*C+C));col[s]=c;met[s]=g*.85;rough[s]=(.42 if n=='boot' else .88)*(1-g)+.38*g;hgt[s]=wv*.35+g*1.6+big*(3 if n=='boot' else 1)
gx=np.roll(hgt,-1,1)-np.roll(hgt,1,1);gy=np.roll(hgt,-1,0)-np.roll(hgt,1,0);nn=np.dstack([-gx,gy,np.full_like(gx,2.2)]);nn/=np.linalg.norm(nn,axis=2,keepdims=True)
Image.fromarray(col.clip(0,255).astype('uint8')).save(OUT+'/hero_col.png');Image.fromarray((np.dstack([np.ones_like(met),rough,met])*255).clip(0,255).astype('uint8')).save(OUT+'/hero_orm.png');Image.fromarray((nn*127.5+127.5).astype('uint8')).save(OUT+'/hero_nrm.png')
