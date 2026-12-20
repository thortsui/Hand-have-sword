import sys, numpy as np, librosa, itertools
y, sr = librosa.load(sys.argv[1], sr=22050, mono=True)
hop=128
f0, vf, vp = librosa.pyin(y, fmin=90, fmax=600, sr=sr, frame_length=2048, hop_length=hop)
rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=hop)[0]
t = librosa.times_like(f0, sr=sr, hop_length=hop)
m = librosa.hz_to_midi(f0)
on = librosa.onset.onset_detect(y=y, sr=sr, hop_length=hop, units='time', backtrack=True)
print('onsets', np.round(on,3))
# segments by voicing
segs=[];cur=[]
for i in range(len(t)):
    if vf[i] and rms[i]>0.006: cur.append(i)
    elif cur: segs.append(cur); cur=[]
if cur: segs.append(cur)
notes=[]
for s in segs:
    if len(s)<5: continue
    a,b=s[0],s[-1]; mid=s[len(s)//4: 3*len(s)//4+1]
    w=rms[mid]; med=float(np.sum(m[mid]*w)/np.sum(w))
    notes.append((t[a],t[b],med,float(m[s[0]+2]),float(m[s[-1]-2]),float(rms[s].max())))
for n in notes: print('%.3f-%.3f dur %.3f  pitch %.2f  start %.2f end %.2f  peak %.3f'%(n[0],n[1],n[1]-n[0],n[2],n[3],n[4],n[5]))
P=np.array([n[2] for n in notes])
for c in np.arange(-0.5,0.5,0.05):
    d=P-c; e=np.abs(d-np.round(d)).mean()
    print('off %.2f err %.3f  %s'%(c,e,' '.join(librosa.midi_to_note(int(round(x)),unicode=False) for x in d)))
