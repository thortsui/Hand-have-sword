# 遊戲視角：依分類量亮度（相對亮度 Y、HSV 的 S/V）、局部對比（亮度標準差/平均）、佔畫面比例
import numpy as np, glob, os, json, colorsys
from PIL import Image
CAT={1:'地面(石板路/人行道/路緣/泥土)',2:'牆面(石/灰泥/磚)',3:'屋頂',4:'重點(門窗/攤位/招牌/遮陽棚/花)',5:'木樑',6:'樹/落葉'}
COL={1:(255,0,0),2:(0,255,0),3:(0,0,255),4:(255,255,0),5:(255,0,255),6:(0,255,255)}
def lin(c): c=c/255.0; return np.where(c<=0.04045,c/12.92,((c+0.055)/1.055)**2.4)
out={}; agg={k:[] for k in CAT}
for f in sorted(glob.glob('shots/g*_mask.png')):
    n=os.path.basename(f).replace('_mask.png','')
    m=np.asarray(Image.open(f).convert('RGB')).astype(int)
    im=np.asarray(Image.open('shots/'+n+'.jpg').convert('RGB')).astype(float)
    L=lin(im); Y=0.2126*L[...,0]+0.7152*L[...,1]+0.0722*L[...,2]
    mx=im.max(-1); mn=im.min(-1); S=np.where(mx>0,(mx-mn)/np.maximum(mx,1),0); V=mx/255
    # L* (CIE)
    Ls=np.where(Y>0.008856,116*np.cbrt(Y)-16,903.3*Y)
    # 局部對比：8x8 區塊內 L* 標準差的平均（紋理的「花」程度）
    r={}
    for k,c in COL.items():
        sel=np.all(m==c,-1)
        if sel.sum()<500: continue
        # 區塊對比
        H,W=sel.shape; bs=16; loc=[]
        for y in range(0,H-bs,bs):
            for x in range(0,W-bs,bs):
                s=sel[y:y+bs,x:x+bs]
                if s.all(): loc.append(Ls[y:y+bs,x:x+bs].std())
        r[CAT[k]]=dict(share=round(sel.mean()*100,1),Lstar=round(float(Ls[sel].mean()),1),Y=round(float(Y[sel].mean()),3),S=round(float(S[sel].mean()),3),V=round(float(V[sel].mean()),3),
                       Lstd=round(float(Ls[sel].std()),1),local_contrast=round(float(np.mean(loc)) if loc else -1,1),hue=round(float(np.degrees(np.arctan2(np.sqrt(3)*(im[sel][:,1]-im[sel][:,2]).mean(),(2*im[sel][:,0]-im[sel][:,1]-im[sel][:,2]).mean()))%360),0))
        agg[k].append(r[CAT[k]])
    out[n]=r
    print(n); [print('  ',k,v) for k,v in r.items()]
summ={}
for k,L in agg.items():
    if not L: continue
    w=np.array([x['share'] for x in L])
    summ[CAT[k]]={q:round(float(np.average([x[q] for x in L],weights=w)),3) for q in ('Lstar','Y','S','V','Lstd','local_contrast','hue')}
    summ[CAT[k]]['share_avg']=round(float(w.mean()),1)
print('加權平均'); [print('  ',k,v) for k,v in summ.items()]
json.dump(dict(per_shot=out,summary=summ),open('lum.json','w'),ensure_ascii=False,indent=1)
