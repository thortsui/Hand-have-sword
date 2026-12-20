import sys, numpy as np, librosa
E=60/92/2; t0=2*8*E
y, sr = librosa.load(sys.argv[1], sr=44100, mono=True, offset=t0, duration=16*E)
f0, vf, vp = librosa.pyin(y, fmin=400, fmax=1300, sr=sr, frame_length=4096, hop_length=256)
t=librosa.times_like(f0,sr=sr,hop_length=256); m=librosa.hz_to_midi(f0)
want='D5 E5 A5 E5 C5 E5 G5 D5 C5 D5 A5 D5 C5 D5 F#5 D5'.split()
for k,w in enumerate(want):
    sel=(t>k*E+0.08)&(t<k*E+0.24)&vf
    med=np.nanmedian(m[sel]) if sel.any() else np.nan
    print(w, '%.2f'%med, '%+.0f c'%((med-librosa.note_to_midi(w))*100))
