# -*- coding: utf-8 -*-
"""自我檢查（用數字，不是用耳朵）。用法：python check.py  → 印出並寫 checks.json"""
import sys, os, json, subprocess, re, wave
import numpy as np
from scipy.signal import stft, find_peaks
import make_bgm as M
sys.stdout.reconfigure(encoding='utf-8')
HERE = M.HERE; SR = M.SR; R = {}
def rd(p):
    w = wave.open(p); x = np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, 2) / 32768.0; return x
def onsets(x):
    hop = 128; f, t, Z = stft(x, SR, nperseg=1024, noverlap=1024 - hop); L = np.log1p(100 * np.abs(Z))
    fl = np.maximum(0, np.diff(L, axis=1)).sum(0); fl /= fl.max()
    pk, _ = find_peaks(fl, height=0.15, distance=int(0.08 * SR / hop)); return t[1:][pk]
def f0track(x, h=441, w=2048):
    out = []
    for i in range(0, len(x) - w, h):
        s = x[i:i + w] * np.hanning(w); a = np.fft.irfft(np.abs(np.fft.rfft(s, 2 * w)) ** 2)[:w]; d = a[0] * 2 - 2 * a
        cm = d[1:] / (np.cumsum(d[1:]) / np.arange(1, w) + 1e-12); lo, hi = int(SR / 1500), int(SR / 200)
        seg = cm[lo:hi]; below = np.where(seg < 0.15)[0]
        if len(below):                                   # 取第一個夠深的谷（避免低八度誤判）
            j = below[0]
            while j + 1 < len(seg) and seg[j + 1] < seg[j]: j += 1
        else: j = np.argmin(seg)
        k = j + lo + 1
        y0, y1, y2 = d[k - 1], d[k], d[k + 1]; k = k + 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2 + 1e-12)
        out.append(((i + w / 2) / SR, 69 + 12 * np.log2(SR / k / 440), cm[lo:hi][j]))
    return np.array(out)
USER1 = np.array([0.284,0.639,0.998,1.370,1.660,1.985,2.380,2.728,3.077,3.442,3.767,4.087,4.470,4.812,5.184,5.550])
USER2_PEAKS = np.array([1.05, 2.35, 3.60, 5.00]); USER2_LOWS = np.array([1.70, 2.95, 4.30])
for sc, fn in ((M.score_A(), 'bgm_A_xiao'), (M.score_B(), 'bgm_B_dizi')):
    r = {}; x = rd(os.path.join(HERE, fn + '.wav')); L = len(x)
    r['長度_秒'] = round(L / SR, 3); r['峰值_dBFS'] = round(20 * np.log10(np.abs(x).max()), 2)
    o = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', os.path.join(HERE, fn + '.wav'), '-af', 'loudnorm=print_format=json', '-f', 'null', '-'],
                       capture_output=True, text=True, encoding='utf-8', errors='ignore').stderr
    j = json.loads(o[o.rindex('{'):o.rindex('}') + 1]); r['ffmpeg_整體響度_LUFS'] = float(j['input_i']); r['ffmpeg_真峰值_dBTP'] = float(j['input_tp']); r['響度範圍_LU'] = float(j['input_lra'])
    # 循環接點：尾接頭的那一格樣本差，跟全曲相鄰樣本差的分布比
    d = np.abs(np.diff(x, axis=0)).max(1); seam = np.abs(x[0] - x[-1]).max()
    r['接點樣本差'] = round(float(seam), 5); r['全曲相鄰樣本差_99百分位'] = round(float(np.percentile(d, 99)), 5); r['全曲相鄰樣本差_最大'] = round(float(d.max()), 5)
    w = int(0.05 * SR); r['接點前後50ms_RMS_dB'] = [round(20 * np.log10(np.sqrt((x[-w:] ** 2).mean())), 1), round(20 * np.log10(np.sqrt((x[:w] ** 2).mean())), 1)]
    # 各聲部比重（乾聲 RMS）
    st = {k: M.render(sc, only=[k], dry=True) for k in ('xiao', 'dizi', 'acc')}
    r['聲部RMS_dB（未正規化，只看相對）'] = {k: round(20 * np.log10(np.sqrt((v ** 2).mean()) + 1e-9), 1) for k, v in st.items()}
    # 音階檢查
    pcs = sorted({m % 12 for k in ('xiao', 'dizi') for (p, d_, m0, m1, fl) in sc[k] for m in ([m0] + ([m1] if m1 else []))}
                 | {M.midi(n) % 12 for c in sc['chords'] for n in M.CH[c].split()})
    r['用到的音級'] = pcs; r['全部在GABDE內'] = set(pcs) <= set(M.SCALE_PC)
    # 動機小節的起音對齊：A 用簫（第 5 小節），B 用笛（第 3 小節）
    kind, bar = ('xiao', 5) if sc['name'] == 'A' else ('dizi', 3)
    lead = st[kind].mean(1); E = sc['E']; a = int((bar - 1) * 6 * E * SR)
    want = [m0 for (p, d_, m0, m1, fl) in sc[kind] if (bar - 1) * 6 <= p < bar * 6]
    # 起音時間 = 音高換到下一個音的時刻（音高軌跡越過兩音中點；每 2.5 ms 量一次）
    tr = f0track(lead[a:a + int(6.2 * E * SR)], h=110); tr[:, 0] -= 0; errs = []
    for k in range(1, 6):
        mid = (want[k - 1] + want[k]) / 2; sgn = np.sign(want[k] - want[k - 1])
        w_ = tr[(tr[:, 0] > (k - 0.5) * E) & (tr[:, 0] < (k + 0.5) * E) & (tr[:, 2] < 0.3)]
        c = w_[sgn * (w_[:, 1] - mid) > 0]
        errs.append(round(float((c[0, 0] - k * E) * 1000), 1) if len(c) else None)
    r['動機第2～6音_換音時刻對理想格線_誤差ms'] = errs
    if sc['name'] == 'A':
        ioi_u = np.diff(USER1); r['使用者起音間隔_平均ms'] = round(float(ioi_u.mean() * 1000), 1); r['使用者起音間隔_標準差ms'] = round(float(ioi_u.std() * 1000), 1)
        r['樂譜八分音符_ms'] = round(E * 1000, 1)
        grid = USER1[0] + np.arange(16) * E; e = USER1 - grid; e -= e.mean()
        r['使用者16個起音對樂譜格線_誤差ms'] = dict(平均絕對=round(float(np.abs(e).mean() * 1000), 1), 最大=round(float(np.abs(e).max() * 1000), 1))
    else:
        r['使用者滑音循環_秒'] = dict(高點間隔=[round(float(v), 2) for v in np.diff(USER2_PEAKS)], 低點間隔=[round(float(v), 2) for v in np.diff(USER2_LOWS)],
                               平均=round(float(np.concatenate([np.diff(USER2_PEAKS), np.diff(USER2_LOWS)]).mean()), 3))
        r['樂譜一小節_秒'] = round(6 * E, 3)
        # 滑音小節（第 11 小節 D5>D6）音高曲線：量到幾秒到頂
        a2 = int(10 * 6 * E * SR); tr = f0track(lead[a2:a2 + int(6 * E * SR)]); v = tr[tr[:, 2] < 0.3]
        top = v[v[:, 1] > 85.5][0, 0] if (v[:, 1] > 85.5).any() else None
        r['滑音小節_量到的音高'] = dict(開頭=round(float(v[1, 1]), 2), 最高=round(float(v[:, 1].max()), 2), 到頂時間_秒=None if top is None else round(float(top), 2), 使用者到頂_約='0.65～0.75（循環 1.31 的一半多一點）')
    # 動機音高實測
    got = []
    for k in range(6):
        s = lead[a + int((k + 0.2) * E * SR):a + int((k + 0.6) * E * SR)]       # 頻譜最高峰（200～2000 Hz，補零到 2^18 點）
        S = np.abs(np.fft.rfft(s * np.hanning(len(s)), 1 << 18)); f = np.fft.rfftfreq(1 << 18, 1 / SR); S[(f < 200) | (f > 2000)] = 0
        got.append(round(float(69 + 12 * np.log2(f[np.argmax(S)] / 440)), 2))
    r['動機_預定MIDI'] = want; r['動機_實測MIDI'] = got; r['動機_音高誤差_音分_最大'] = round(float(np.abs(np.array(got) - np.array(want)).max() * 100), 1)
    R[fn] = r
print(json.dumps(R, ensure_ascii=False, indent=1))
json.dump(R, open(os.path.join(HERE, 'checks.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
