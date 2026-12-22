# 把任何人的概念圖臉部擺成跟主角一樣的標準位置（正面瞳距 166 px、兩眼中點 (247,174)；側面 眼→下巴 263 px、眼高 169、鼻尖 u 39）
# python head_ref.py <概念圖資料夾> <暫存根> crop 03 04 …；跑完 fl.js 後 → python head_ref.py … norm 03 04 …
import sys,json,os,numpy as np,cv2
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));from people import P,SIDE
R,S,mode=sys.argv[1:4]
for i in sys.argv[4:]:
    D=f'{S}/p{i}';os.makedirs(D,exist_ok=True);f,a,b=P[i]
    if mode=='crop':
        I=cv2.imdecode(np.fromfile(f'{R}/{f}',np.uint8),1)
        for k,q in(('front',a),('side',b)):cv2.imwrite(f'{D}/raw_{k}.png',cv2.resize(I[q[1]:q[3],q[0]:q[2]],None,fx=1.6,fy=1.6,interpolation=cv2.INTER_CUBIC))
    else:
        for k in('front','side'):
            if k=='side' and i in SIDE:      # 手標：比例由「眼→嘴縫」對正面換算（正面像素 ÷ 1.114）
                I=cv2.imread(f'{D}/raw_side.png');ey,nx,ny,ly,cy=SIDE[i];F=np.array(json.load(open(f'{D}/ref_front.png.lm.json')));s=((F[13,1]+F[14,1])/2-174)/1.114/(ly-ey);M=np.array([[s,0,39-nx*s],[0,s,169-ey*s]])
                cv2.imwrite(f'{D}/ref_side.png',cv2.warpAffine(I,M,(512,512),flags=cv2.INTER_CUBIC if s>1 else cv2.INTER_AREA,borderMode=cv2.BORDER_REPLICATE));rows=[169]+[169+(v-ey)*s for v in(ny,ly,cy)];json.dump(rows,open(f'{D}/rows.json','w'));continue
            I=cv2.imread(f'{D}/raw_{k}.png');L=np.array(json.load(open(f'{D}/raw_{k}.png.lm.json')))
            if k=='front':e=(L[468,:2]+L[473,:2])/2;s=166/np.linalg.norm(L[468,:2]-L[473,:2]);t=np.array([247,174])
            else:
                ey=L[468,:2] if L[468,2]<L[473,2] else L[473,:2];bg=np.median(I[:,:8].reshape(-1,3),0)
                s=263/(L[152,1]-ey[1]);r0,r1=int(L[1,1]-14/s),int(L[1,1]+10/s);df=np.abs(I[r0:r1].astype(float)-bg).sum(2);tip=min(int(np.argmax(cv2.GaussianBlur(d.reshape(1,-1),(0,0),1)[0]>42)) for d in df);e=np.array([tip,ey[1]]);t=np.array([39,169])
            M=np.array([[s,0,t[0]-e[0]*s],[0,s,t[1]-e[1]*s]]);O=cv2.warpAffine(I,M,(512,512),flags=cv2.INTER_CUBIC if s>1 else cv2.INTER_AREA,borderMode=cv2.BORDER_REPLICATE);cv2.imwrite(f'{D}/ref_{k}.png',O);L[:,:2]=L[:,:2]*s+M[:,2];L[:,2]*=s;json.dump(L.tolist(),open(f'{D}/ref_{k}.png.lm.json','w'))
            if k=='side':
                rows=[169,float(L[1,1]),float((L[13,1]+L[14,1])/2),float(L[152,1])]
                # 鼻尖列：輪廓最凸的那一列
                bg=np.median(O[:,:8].reshape(-1,3).astype(float),0);c=[np.argmax(np.abs(O[v].astype(float)-bg).sum(1)>42) for v in range(200,300)];rows[1]=200+float(np.mean(np.nonzero(np.array(c)<=min(c)+1)[0]));json.dump(rows,open(f'{D}/rows.json','w'))
        print(i,'側面列',[round(x) for x in rows])
