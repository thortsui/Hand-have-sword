# 分析使用者錄音：起音、BPM、音高。用法：python analyze.py tmp/IMG_1329.wav
import sys, numpy as np
from scipy.io import wavfile
from scipy.signal import stft, find_peaks, butter, sosfiltfilt
def load(p):
    sr,x=wavfile.read(p); x=x.astype(np.float64)
    if x.ndim>1: x=x.mean(1)
    return sr,x/32768.0
def analyze(p):
    sr,x=load(p); n=len(x); print('==',p,'dur %.2fs'%(n/sr),'rms %.1f dBFS peak %.1f dBFS'%(20*np.log10(np.sqrt((x**2).mean())+1e-12),20*np.log10(abs(x).max()+1e-12)))
    hop=256; f,t,Z=stft(x,sr,nperseg=1024,noverlap=1024-hop); M=np.abs(Z)
    # 能量包絡（每 0.25 秒）
    e=np.sqrt((x[:n//(sr//4)*(sr//4)].reshape(-1,sr//4)**2).mean(1)); print('rms/0.25s dB:',' '.join('%.0f'%(20*np.log10(v+1e-9)) for v in e))
    # 頻帶能量
    for lo,hi in [(0,150),(150,500),(500,1500),(1500,4000),(4000,10000)]:
        b=(f>=lo)&(f<hi); print('band %5d-%5d Hz: %.1f dB'%(lo,hi,10*np.log10((M[b]**2).sum()/ (M**2).sum()+1e-12)))
    L=np.log1p(100*M); flux=np.maximum(0,np.diff(L,axis=1)).sum(0); flux=flux/flux.max(); ft=t[1:]
    thr=np.median(flux)+1.5*np.std(flux)
    pk,_=find_peaks(flux,height=max(thr,0.12),distance=int(0.07*sr/hop))
    on=ft[pk]; print('onsets(s):',' '.join('%.3f'%v for v in on)); print('strength:',' '.join('%.2f'%flux[i] for i in pk))
    print('IOI(ms):',' '.join('%d'%(v*1000) for v in np.diff(on)))
    # 節拍：起音強度自相關
    fl=flux-flux.mean(); ac=np.correlate(fl,fl,'full')[len(fl)-1:]; ac/=ac[0]; fr=sr/hop
    lags=np.arange(int(fr*60/240),int(fr*60/40)); best=sorted(lags,key=lambda l:-ac[l])[:1]
    pk2,_=find_peaks(ac[:int(fr*2)],height=0.05); print('autocorr peaks: '+' '.join('%.0fms(%.0fBPM,%.2f)'%(l/fr*1000,60*fr/l,ac[l]) for l in pk2[:12]))
    # 音高（自相關 YIN 簡化版），80~1200 Hz
    w=2048; h=512; ps=[]
    for i in range(0,n-w,h):
        s=x[i:i+w]*np.hanning(w); en=np.sqrt((s**2).mean())
        a=np.fft.irfft(np.abs(np.fft.rfft(s,2*w))**2)[:w]; d=a[0]*2-2*a  # 差值函數近似
        cm=d[1:]/(np.cumsum(d[1:])/np.arange(1,w)+1e-12); lo,hi=int(sr/1200),int(sr/80)
        seg=cm[lo:hi]; j=np.argmin(seg); ps.append((i/sr,sr/(j+lo+1),seg[j],20*np.log10(en+1e-9)))
    ps=np.array(ps); v=(ps[:,2]<0.25)&(ps[:,3]>np.median(ps[:,3])-6)
    print('voiced frames: %d/%d'%(v.sum(),len(ps)))
    names='C C# D D# E F F# G G# A A# B'.split()
    out=[]
    for tt,f0,c,db in ps[v]:
        m=69+12*np.log2(f0/440); out.append('%.2f:%s%d%+d'%(tt,names[int(round(m))%12],int(round(m))//12-1,round((m-round(m))*100)))
    print(' '.join(out))
    return sr,x,ft,flux,on
if __name__=='__main__':
    for p in sys.argv[1:]: analyze(p)
