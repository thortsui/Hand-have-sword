# 五人衣服貼圖：從概念圖特寫裁布料，去掉大範圍明暗後隨機拼貼成 4×4 格的圖集（顏色、ORM、法線）
# python outfit_tex.py <概念圖資料夾> <暫存根> 03 04 …　→ pXX/of_col.png、of_orm.png、of_nrm.png
import sys,os,numpy as np,cv2
D,T='details','turnaround'
# 名稱: (圖, 裁切框, 目標色 RGB 或 None＝照片中位色, 粗糙, 金屬, 放大倍率, 凹凸)
CELL={
'03':dict(dress=(D,(130,440,225,600),(114,37,41),.88,0,1.3,1),skirt=(D,(130,440,225,600),(110,35,39),.88,0,1.3,1),chemise=(D,(20,420,85,620),(208,196,172),.9,0,1.5,1),shawl=(D,(790,480,920,570),(112,44,33),.95,0,1.6,2),leather=('06-crafter-details',(100,815,310,900),(62,42,33),.5,0,1.6,1.2),boot=('06-crafter-details',(100,815,310,900),(80,52,38),.5,0,1.6,1.2),fringe=(D,(790,480,920,570),(106,42,31),.95,0,1.6,2)),
'04':dict(vest=(D,(484,645,591,932),(58,46,38),.92,0,1.2,1.2),shirt=('05-flower-girl-details',(1340,570,1400,670),(206,194,172),.9,0,1.5,1),apron=('05-flower-girl-details',(1340,570,1400,670),(196,184,162),.92,0,1.2,1),pants=(D,(484,645,591,932),(50,40,33),.92,0,1.2,1.2),socks=(D,(1040,740,1130,930),(62,82,48),.95,0,1.6,.6),kerchief=(D,(484,645,591,932),(140,36,34),.85,0,1.5,1),cap=(D,(1398,36,1720,180),(216,208,192),.92,0,1.2,1),leather=('06-crafter-details',(100,815,310,900),(88,54,38),.5,0,1.5,1.2)),
'05':dict(dress=(D,(1340,570,1400,670),(112,122,104),.88,0,1.8,1),apron=(D,(430,376,560,470),(200,186,166),.9,0,1.6,1),blouse=(D,(430,376,560,470),(214,202,180),.9,0,1.5,1),sash=(D,(150,900,195,1000),(98,56,40),.6,0,1.8,1),boot=('06-crafter-details',(100,815,310,900),(98,62,42),.5,0,1.5,1.2),wicker=(D,(1320,955,1680,1006),None,.8,0,1.6,3)),
'06':dict(apron=(D,(100,815,310,900),(84,54,38),.55,0,1.5,1.4),vest=(D,(1100,590,1290,680),(33,38,54),.92,0,1.3,1.2),shirt=('05-flower-girl-details',(1340,570,1400,670),(208,198,178),.9,0,1.5,1),pants=('04-baker-details',(484,645,591,932),(62,48,40),.92,0,1.2,1),boot=(D,(100,815,310,900),(74,46,33),.5,0,1.5,1.3),leather=(D,(100,815,310,900),(68,42,29),.5,0,1.2,1.2)),
'13':dict(steel=(D,(1267,690,1360,745),(132,131,128),.38,.4,1.7,1),wool=('06-crafter-details',(1100,590,1290,680),(37,42,58),.95,0,1.3,1.5),quilt=('06-crafter-details',(1100,590,1290,680),(41,47,64),.88,0,1.1,1),mail=(D,(466,484,806,627),(70,70,73),.5,.4,1.0,3),glove=('06-crafter-details',(100,815,310,900),(72,46,36),.5,0,1.5,1.2),boot=('06-crafter-details',(100,815,310,900),(84,54,40),.5,0,1.5,1.3),leather=('06-crafter-details',(100,815,310,900),(64,40,28),.5,0,1.3,1.2))}
F={'03':'03-fiancee','04':'04-baker','05':'05-flower-girl','06':'06-crafter','13':'13-guard'}
def main():
    R,S=sys.argv[1:3];C=512
    for k in sys.argv[3:]:
        I={D:cv2.imdecode(np.fromfile(f'{R}/{F[k]}-details.jpg',np.uint8),1),T:cv2.imdecode(np.fromfile(f'{R}/{F[k]}-turnaround.jpg',np.uint8),1)};rng=np.random.default_rng(int(k))
        col=np.full((2048,2048,3),90,np.float32);orm=np.zeros((2048,2048,3),np.float32);orm[...,0]=1;orm[...,1]=.8;H=np.zeros((2048,2048),np.float32)
        def quilt(a,flat=True,sg=9):
            a=a.astype(np.float32);h,w=a.shape[:2]
            if flat:
                m=np.median(a.reshape(-1,3),0);lo=cv2.GaussianBlur(a,(0,0),sg);a=np.clip((a/np.maximum(lo,8))**.85*m,0,255)      # 只留織紋，皺摺和明暗全去掉
            p=int(min(h,w)*.92);p=min(p,300);O=np.zeros((C,C,3),np.float32);Wt=np.zeros((C,C,1),np.float32);x=np.linspace(-1,1,p);f=np.clip((1-np.abs(x))/.35,0,1)**2+1e-4;q=(f[:,None]*f[None])[...,None];st=max(8,int(p*.62))
            for y in range(-p//3,C,st):
                for X in range(-p//3,C,st):
                    sy,sx=rng.integers(0,h-p+1),rng.integers(0,w-p+1);b=a[sy:sy+p,sx:sx+p];b=b[:,::-1] if rng.random()<.5 else b;y0,x0=max(y,0),max(X,0);y1,x1=min(y+p,C),min(X+p,C)
                    if y1<=y0 or x1<=x0:continue
                    r=q[y0-y:y1-y,x0-X:x1-X]**2;O[y0:y1,x0:x1]+=b[y0-y:y1-y,x0-X:x1-X]*r;Wt[y0:y1,x0:x1]+=r
            return O/np.maximum(Wt,1e-9)
        for i,(n,(src,(x0,y0,x1,y1),tg,ro,me,sc,bp)) in enumerate(CELL[k].items()):
            J=I[src] if src in I else cv2.imdecode(np.fromfile(f'{R}/{src}.jpg',np.uint8),1);a=J[y0:y1,x0:x1];a=cv2.resize(a,None,fx=sc,fy=sc,interpolation=cv2.INTER_CUBIC);t=quilt(a,n not in('wicker','mail'),26 if ro<.6 else 9)
            if tg:m=np.median(t.reshape(-1,3),0);t=np.clip(t/np.maximum(m,5),.45,1.7)**(.45 if n=='steel' else 1)*np.array(tg[::-1],np.float32)
            g=cv2.cvtColor(np.clip(t,0,255).astype(np.uint8),6).astype(np.float32);h=(g-cv2.GaussianBlur(g,(0,0),6))/40*bp;low=cv2.GaussianBlur(cv2.resize(rng.normal(0,1,(9,9)).astype(np.float32),(C,C),interpolation=cv2.INTER_CUBIC),(0,0),9);t*=1+.05*low[...,None]
            Y,X=np.mgrid[:C,:C].astype(np.float32)
            if k=='05' and n in('dress','apron'):      # 碎花：從概念圖剪下花朵，散貼在布上
                SP=[(818,440,925,585),(1382,425,1456,585)] if n=='dress' else [(818,440,925,585),(1382,425,1456,585)];base=np.median(I[D][570:670,1340:1400].reshape(-1,3),0);pts=[]
                for _ in range(400):
                    p=rng.uniform(30,C-30,2)
                    if all(np.hypot(*(p-q))>(112 if n=='dress' else 86) for q in pts):pts.append(p)
                for a_,p in enumerate(pts):
                    x0_,y0_,x1_,y1_=SP[a_%2];s_=I[D][y0_:y1_,x0_:x1_].astype(np.float32);dl=cv2.cvtColor(s_.astype(np.uint8),44).astype(np.float32);bl=cv2.cvtColor(base[None,None].astype(np.uint8),44).astype(np.float32);cd=np.abs(dl[...,1:]-bl[...,1:]).sum(2)+.45*np.abs(dl[...,0]-bl[...,0]);yy,xx=np.mgrid[-1:1:s_.shape[0]*1j,-1:1:s_.shape[1]*1j];al=np.clip((cv2.GaussianBlur(cd,(0,0),1.1)-17)/14,0,1)*np.clip((1-np.hypot(xx,yy))/.22,0,1)
                    M=cv2.getRotationMatrix2D((s_.shape[1]/2,s_.shape[0]/2),rng.uniform(-50,50),(.86 if n=='dress' else .5)*rng.uniform(.6,1.1));M[:,2]+=p-np.array([s_.shape[1]/2,s_.shape[0]/2]);w_=cv2.warpAffine(al,M,(C,C))[...,None];t=t*(1-w_)+cv2.warpAffine(s_,M,(C,C))*w_
            if n=='quilt':      # 菱格縫線
                u=(X+Y*.8)/64;v=(X-Y*.8)/64;dd=np.minimum(np.abs(u-np.round(u)),np.abs(v-np.round(v)));t*=(.55+.45*np.clip(dd/.10,0,1))[...,None];h=h*.5+np.sqrt(np.clip(dd,0,.5))*7
            if n=='socks':h+=np.sin(X/C*2*np.pi*44)*1.2;t*=(1+.10*np.sin(X/C*2*np.pi*44))[...,None]
            if n=='steel':
                r=np.full((C,C),ro);r+=.10*low
                for _ in range(70):cv2.line(h,*[tuple(int(v) for v in rng.integers(0,C,2)) for _ in(0,1)],-.5,1)
            else:r=np.full((C,C),ro)-.02*h
            s=(slice(i//4*C,i//4*C+C),slice(i%4*C,i%4*C+C));col[s]=t;orm[s]=np.dstack([np.ones((C,C)),np.clip(r,.2,1),np.full((C,C),me)]);H[s]=h
        if k=='03':      # 裙襬刺繡帶：概念圖特寫橫向拼成一整格寬，放在 skirt 格下緣（下擺上方一點）
            b=I[D][852:938,75:500].astype(np.float32);b=b/np.maximum(cv2.GaussianBlur(b,(0,0),40),8)*np.median(b.reshape(-1,3),0);b=cv2.resize(b,(256,74),interpolation=cv2.INTER_AREA);b=np.hstack([b,b[:,::-1]]);i=list(CELL[k]).index('skirt');x,y=i%4*C,i//4*C;w=np.clip(np.minimum(np.arange(74),73-np.arange(74))/6,0,1)[:,None,None];col[y+424:y+498,x:x+C]=col[y+424:y+498,x:x+C]*(1-w)+b*w;g=b.mean(2);H[y+424:y+498,x:x+C]+=(g-g.mean())/22
        gx=cv2.Sobel(H,cv2.CV_32F,1,0,ksize=3)/4;gy=cv2.Sobel(H,cv2.CV_32F,0,1,ksize=3)/4;n=np.dstack([-gx,gy,np.full_like(gx,1.6)]);n/=np.linalg.norm(n,axis=2,keepdims=True)
        o=f'{S}/p{k}';cv2.imwrite(o+'/of_col.png',np.clip(col,0,255).astype(np.uint8));cv2.imwrite(o+'/of_orm.png',(orm[...,::-1]*255).astype(np.uint8));cv2.imwrite(o+'/of_nrm.png',((n[...,::-1]*.5+.5)*255).astype(np.uint8));print(k,list(CELL[k]))
if __name__=='__main__':main()
