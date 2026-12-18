# 第二階段：逐音音高（片段一）、滑音週期（片段二）
import numpy as np
from scipy.io import wavfile
names='C C# D D# E F F# G G# A A# B'.split()
def nm(m): r=int(round(m)); return '%s%d%+d'%(names[r%12],r//12-1,round((m-r)*100))
def track(p,h=256,w=2048):
    sr,x=wavfile.read(p); x=x.astype(float)/32768; out=[]
    for i in range(0,len(x)-w,h):
        s=x[i:i+w]*np.hanning(w); en=np.sqrt((s**2).mean())
        a=np.fft.irfft(np.abs(np.fft.rfft(s,2*w))**2)[:w]; d=a[0]*2-2*a
        cm=d[1:]/(np.cumsum(d[1:])/np.arange(1,w)+1e-12); lo,hi=int(sr/600),int(sr/90)
        seg=cm[lo:hi]; j=np.argmin(seg); k=j+lo+1
        # 拋物線內插
        if 1<k<w-2:
            y0,y1,y2=d[k-1],d[k],d[k+1]; k=k+0.5*(y0-y2)/(y0-2*y1+y2+1e-12)
        out.append(((i+w/2)/sr,69+12*np.log2(sr/k/440),seg[j],20*np.log10(en+1e-9)))
    return np.array(out)
t1=track('tmp/IMG_1329.wav')
on=[0.0,0.284,0.639,0.998,1.370,1.660,1.985,2.380,2.728,3.077,3.442,3.767,4.087,4.470,4.812,5.184,5.550,5.95]
print('片段一 逐音：開始 長度(有聲) 中位音高 起→止 音量dB')
ms=[]
for a,b in zip(on[:-1],on[1:]):
    s=t1[(t1[:,0]>=a+0.02)&(t1[:,0]<b)&(t1[:,2]<0.3)&(t1[:,3]>-45)]
    if len(s)<3: print(a,'無聲'); continue
    med=np.median(s[:,1]); ms.append(med)
    print('%.3f %.2fs %s (%.2f) %s→%s %.0f'%(a,s[-1,0]-s[0,0],nm(med),med,nm(s[0,1]),nm(s[-1,1]),s[:,3].max()))
ms=np.array(ms); print('相對最低音半音：',' '.join('%.1f'%v for v in ms-ms.min()))
# 6 音週期檢查
for L in range(2,9):
    d=ms[L:]-ms[:-L]; print('週期 %d 音：平均絕對差 %.2f 半音'%(L,np.abs(d).mean()))
t2=track('tmp/IMG_1330.wav'); v=t2[(t2[:,2]<0.3)&(t2[:,3]>-48)]
print('片段二 每 0.05 s 音高(MIDI)：')
g=np.arange(0.3,5.55,0.05); mi=np.interp(g,v[:,0],v[:,1]); print(' '.join('%.1f'%x for x in mi))
m0=mi-mi.mean(); ac=np.correlate(m0,m0,'full')[len(m0)-1:]; ac/=ac[0]
print('音高曲線自相關：',' '.join('%.2fs:%.2f'%(i*0.05,ac[i]) for i in range(10,60,2)))
from scipy.signal import find_peaks
pk,_=find_peaks(mi,prominence=3); tr,_=find_peaks(-mi,prominence=3)
print('高點',[(round(g[i],2),nm(mi[i])) for i in pk]); print('低點',[(round(g[i],2),nm(mi[i])) for i in tr])
