# 髮絲貼圖：4 種髮片並排（u 橫向、v 0＝髮根 1＝髮尾；濃 → 中 → 疏 → 細毛）。python hair_tex.py <輸出 png>
# 過渡：每根長短不一（尾端越來越少根）、每根尾端變細又變淡；髮根暗、髮尾稍亮偏棕
import sys,numpy as np;from PIL import Image
W,H,K=512,1024,4;rng=np.random.default_rng(5);A=np.zeros((H,W*K));C=np.full((H,W*K),.5);v=np.linspace(0,1,H);X=np.arange(W)
for k in range(K):
    al=np.zeros((H,W));co=np.full((H,W),.45);n=[260,170,90,26][k]
    for s in range(n):
        u=rng.beta(1.5,1.5);edge=abs(u-.5)*2;end=1-rng.random()**1.25*(.50+.25*edge);st=0 if k<3 else rng.random()*.12;wob=rng.normal(0,.010);ph=rng.random()*6;tip=.5+(u-.5)*rng.uniform(.30,1.0)
        c=(u+(tip-u)*v**1.5+wob*np.sin(v*5+ph))*(W-30)+15;t=np.clip((end-v)/(.42*end),0,1);w=rng.uniform(1.4,3.0)*(.35+.65*t**.8)*(v<end);fade=np.clip((end-v)/.20,0,1)**.7*(np.clip((v-st)/.10,0,1) if k==3 else 1)
        a=np.clip(w[:,None]-np.abs(X-c[:,None])+.6,0,1)*fade[:,None];b=rng.uniform(.25,1);co=np.where(a>.3,b*(1-.22*np.abs(X-c[:,None])/3),co);al=np.maximum(al,a)
    A[:,k*W:(k+1)*W]=al;C[:,k*W:(k+1)*W]=co*(.72+.42*v[:,None])
A*=np.clip((.955-v)/.03,0,1)[:,None]      # 髮尾留一段全透明，縮小貼圖（mipmap）時不會混到對面的髮根變成橫線
g=(np.clip(C,0,1)*255).astype(np.uint8);Image.fromarray(np.dstack([g,g,g,(A*255).astype(np.uint8)])[::-1]).save(sys.argv[1])
