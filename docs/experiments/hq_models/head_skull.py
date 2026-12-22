# 頭骨與脖子比例（臉不動）：讀 head1_face.npz → 寫 head1.npz。python head_skull.py <暫存資料夾>
import sys,numpy as np
import os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));from people import cfg
S=sys.argv[1];CF=cfg(S);d=dict(np.load(S+'/head1_face.npz'));V=d['V'];ZE=1.5859
sm=lambda x,a,b:(lambda t:t*t*(3-2*t))(np.clip((x-a)/(b-a),0,1))
x,y,z=V.T.copy();up=sm(z,ZE+.012,ZE+.05)
Lb=lambda Y,X,Z:(lambda m:np.ptp(Y[m]))((np.abs(X)<.01)&(Z>ZE+.02));Wd=lambda X,Z:2*np.abs(X[(Z>ZE+.02)]).max()
print('前 頭長/頭寬 mm',Lb(y,x,z)*1e3,Wd(x,z)*1e3)
f=1-(Lb(y,x,z)-CF['hl'])/(.070-y[(z>ZE+.02)].min());back=np.clip(.070-y,0,None);y+=back*(1-f)*sm(z,1.44,1.52)*sm(back,0,.05)      # 後腦往前收
tw=CF['hw']/Wd(x,z);x*=1+(tw-1)*up*sm(.125-y,0,.05)                                         # 頂結節高度加寬
# 頭蓋：上半用橢球拉圓
c=np.array([0,.045 if 0 else (y[z>ZE+.02].max()+y[z>ZE+.02].min())/2,ZE+.030]);R=np.array([.0825,np.ptp(y[z>ZE+.02])/2,z.max()-c[2]+.002]);p=np.c_[x,y,z]-c;r=(np.abs(p/R)**2.25).sum(1)**(1/2.25);w=.75*sm(z,ZE+.045,ZE+.085)*(1-.7*sm(y,.09,.125))
q=p/np.maximum(r,1e-6)[:,None]+c;x,y,z=[a+(b-a)*w for a,b in zip((x,y,z),q.T)]
# 脖子：以頸軸往內收（下顎與臉不動）
nk=np.maximum(1-sm(z,1.445,1.468),(1-sm(z,1.49,1.535))*(1-sm(y,.015,.05)));cy=.030;k=1-CF['nk']*nk*sm(z,1.405,1.43);x*=k;y=cy+(y-cy)*k
print('後 頭長/頭寬 mm',Lb(y,x,z)*1e3,Wd(x,z)*1e3,'頭頂高',(z.max()-ZE)*1e3)
d['V']=np.c_[x,y,z];np.savez(S+'/head1.npz',**d)
