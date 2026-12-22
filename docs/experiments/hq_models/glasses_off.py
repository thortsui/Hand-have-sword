# 工匠：概念圖正面的眼鏡框塗掉，貼圖才不會印著眼鏡（立體眼鏡另做）。python glasses_off.py <人物暫存資料夾>；原圖留在 raw_glass.png
import sys,cv2,numpy as np
D=sys.argv[1]+'/';I=cv2.imread(D+'raw_glass.png');Y,X=np.mgrid[:512,:512];m=np.zeros((512,512),bool);b,g,r=[I[...,i].astype(float) for i in range(3)]
for x,y,q in((157,194,58),(334,195,55)):d=np.hypot(X-x,Y-y);m|=(d>q-9)&(d<q+8)
m|=(np.abs(Y-184)<15)&(X>210)&(X<284);m|=(np.abs(Y-184)<14)&((X<104)|(X>384))&(X>66)&(X<440)
m=cv2.dilate(m.astype(np.uint8),np.ones((3,3)));O=cv2.inpaint(I,m,7,cv2.INPAINT_TELEA);n=np.random.default_rng(1).normal(0,3.5,(512,512,1));k=cv2.GaussianBlur(m.astype(np.float32),(0,0),2)[...,None]
cv2.imwrite(D+'ref_front.png',np.clip(O+n*k,0,255).astype(np.uint8))
