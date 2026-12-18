# -*- coding: utf-8 -*-
"""v2 自我檢查。用法：python check_v2.py → checks_v2.json"""
import sys, os, json, subprocess, wave
import numpy as np
import make_bgm_v2 as V
M = V.M; SR = V.SR; HERE = V.HERE; sys.stdout.reconfigure(encoding='utf-8'); R = {}
def rd(p):
    w = wave.open(p); return np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, 2) / 32768.0
def f0track(x, h=220, w=2048, lo_hz=200, hi_hz=1500):
    out = []
    for i in range(0, len(x) - w, h):
        s = x[i:i + w] * np.hanning(w); a = np.fft.irfft(np.abs(np.fft.rfft(s, 2 * w)) ** 2)[:w]; d = a[0] * 2 - 2 * a
        cm = d[1:] / (np.cumsum(d[1:]) / np.arange(1, w) + 1e-12); lo, hi = int(SR / hi_hz), int(SR / lo_hz); seg = cm[lo:hi]
        below = np.where(seg < 0.15)[0]
        if len(below):
            j = below[0]
            while j + 1 < len(seg) and seg[j + 1] < seg[j]: j += 1
        else: j = int(np.argmin(seg))
        k = j + lo + 1; y0, y1, y2 = d[k - 1], d[k], d[k + 1]; k = k + 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2 + 1e-12)
        out.append(((i + w / 2) / SR, 69 + 12 * np.log2(SR / k / 440), seg[j]))
    return np.array(out)
def act_rms(x):                                   # 只算有在發聲的時間（每 50 ms 一格，比該聲部最大格低 30 dB 以內）
    m = x.mean(1); n = len(m) // 2205; e = (m[:n * 2205].reshape(n, 2205) ** 2).mean(1)
    if e.max() <= 0: return None, 0.0
    a = e > e.max() * 1e-3; return round(float(10 * np.log10(e[a].mean())), 1), round(float(a.mean() * 100), 0)
for which in 'ab':
    M.rng = np.random.default_rng(2026121800 + ord(which)); V._ks_n[0] = 0
    sc = V.build(which); fn = 'bgm_' + sc['name']; x = rd(os.path.join(HERE, fn + '.wav')); L = len(x); r = {}
    r['長度_秒'] = round(L / SR, 3); r['峰值_dBFS'] = round(float(20 * np.log10(np.abs(x).max())), 2)
    o = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', os.path.join(HERE, fn + '.wav'), '-af', 'loudnorm=print_format=json', '-f', 'null', '-'],
                       capture_output=True, text=True, encoding='utf-8', errors='ignore').stderr
    j = json.loads(o[o.rindex('{'):o.rindex('}') + 1]); r['ffmpeg_整體響度_LUFS'] = float(j['input_i']); r['ffmpeg_真峰值_dBTP'] = float(j['input_tp']); r['響度範圍_LU'] = float(j['input_lra'])
    d = np.abs(np.diff(x, axis=0)).max(1)
    r['接點樣本差'] = round(float(np.abs(x[0] - x[-1]).max()), 5); r['全曲相鄰樣本差_99百分位'] = round(float(np.percentile(d, 99)), 5); r['全曲相鄰樣本差_最大'] = round(float(d.max()), 5)
    pcs = sorted({m % 12 for e in sc['events'] for m in ([e[3]] + ([e[4]] if e[4] else []))}); r['用到的音級'] = pcs; r['全部在GABDE內'] = set(pcs) <= set(M.SCALE_PC)
    parts = sorted({e[0] for e in sc['events']}); st = {p: V.render(sc, parts=[p], dry=True) for p in parts}
    zh = dict(xiao='簫', oca='陶笛對答', layer='陶笛_第二段滑音層', gz='古箏', gz_layer='古箏_第二段陪襯')
    rr = {}
    for p in parts:
        a, pct = act_rms(st[p]); rr[zh[p]] = dict(發聲時RMS_dB=a, 發聲時間佔比_pct=pct, 全曲RMS_dB=round(float(10 * np.log10((st[p].mean(1) ** 2).mean() + 1e-12)), 1))
    for k in rr: rr[k]['比簫小_dB（發聲時）'] = round(rr['簫']['發聲時RMS_dB'] - rr[k]['發聲時RMS_dB'], 1)
    r['各聲部音量（乾聲、未正規化，只看相對）'] = rr; r['簫最大'] = all(v['比簫小_dB（發聲時）'] >= 0 for v in rr.values())
    # 簫動機（第 3 小節）換音時刻與音高
    E = V.E1; a0 = int(12 * E * SR); lead = st['xiao'].mean(1); want = [62, 67, 69, 74, 67, 64]
    tr = f0track(lead[a0:a0 + int(6.2 * E * SR)], h=110); errs = []; got = []
    for k in range(1, 6):
        mid = (want[k - 1] + want[k]) / 2; sg = np.sign(want[k] - want[k - 1]); w_ = tr[(tr[:, 0] > (k - .5) * E) & (tr[:, 0] < (k + .5) * E) & (tr[:, 2] < .3)]
        c = w_[sg * (w_[:, 1] - mid) > 0]; errs.append(round(float((c[0, 0] - k * E) * 1000), 1) if len(c) else None)
    for k in range(6):
        s = lead[a0 + int((k + .2) * E * SR):a0 + int((k + .6) * E * SR)]; S = np.abs(np.fft.rfft(s * np.hanning(len(s)), 1 << 18)); f = np.fft.rfftfreq(1 << 18, 1 / SR); S[(f < 200) | (f > 2000)] = 0
        got.append(round(float(69 + 12 * np.log2(f[np.argmax(S)] / 440)), 2))
    r['簫動機_換音時刻誤差ms'] = errs; r['簫動機_實測MIDI'] = got; r['簫動機_音高誤差_音分_最大'] = round(float(np.abs(np.array(got) - want).max() * 100), 1)
    r['八分音符_ms'] = 351.0; r['使用者片段一平均_ms'] = 351.1
    # 第二段滑音層：量循環週期與到頂時間
    ly = st['layer'].mean(1); ts = sorted(e[1] for e in sc['events'] if e[0] == 'layer' and e[4]); t0 = ts[0]
    seg = ly[int(t0 * SR):int((t0 + 6.0) * SR)]; tr = f0track(seg, h=220, lo_hz=300, hi_hz=1200); v = tr[tr[:, 2] < 0.3]
    up = v[1:][(v[1:, 1] > 80.5) & (v[:-1, 1] <= 80.5), 0]            # 每次滑過 A4～A5 一半以上（MIDI 80.5）的時刻
    up = up[np.concatenate([[True], np.diff(up) > 0.5])]
    r['滑音層_量到的循環週期_秒'] = [round(float(q), 3) for q in np.diff(up)]
    top = v[(v[:, 1] > 80.7) & (v[:, 0] < 1.3)]; r['滑音層_到頂時間_秒'] = round(float(top[0, 0]), 2) if len(top) else None
    cyc = float(np.diff(ts).mean()); r['滑音層_樂譜循環_秒'] = round(cyc, 4); r['使用者片段二循環_秒'] = 1.31
    r['滑音層_相對使用者伸縮_pct'] = round((cyc / 1.31 - 1) * 100, 1)
    if which == 'a': r['對拍方式'] = '主旋律 2 小節（12 個八分音符＝4.212 s）＝ 滑音層 3 個循環（每循環 4 個八分音符＝1.404 s），3:2'
    else:
        T0 = sc['bars'] * 6 * V.E1; a = int(T0 * SR)
        def lu(z): return round(float(M.lufs(z)), 1)
        r['第一段_秒'] = round(T0, 3); r['第二段_秒'] = round(sc['total'] - T0, 3)
        r['第一段_響度_LUFS'] = lu(x[:a]); r['第二段_響度_LUFS'] = lu(x[a + int(1.0 * SR):]); r['第二段比第一段小_dB'] = round(r['第一段_響度_LUFS'] - r['第二段_響度_LUFS'], 1)
    R[fn] = r
print(json.dumps(R, ensure_ascii=False, indent=1))
json.dump(R, open(os.path.join(HERE, 'checks_v2.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
