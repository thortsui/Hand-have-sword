# -*- coding: utf-8 -*-
"""雜音檢查（v2 對 v3，前後數字）＋ v3 自我檢查。用法：python noise_report.py → noise_report.json、checks_v3.json"""
import os, sys, json, subprocess
import numpy as np
import make_v3 as N
V = N.V; B = N.B; M = N.M; SR = N.SR; HERE = N.HERE; V2 = os.path.join(os.path.dirname(HERE), 'v2')
sys.stdout.reconfigure(encoding='utf-8'); R = {}
def db(v): return round(float(10 * np.log10(v + 1e-20)), 1)
def spec(x):
    m = x.mean(1) if x.ndim > 1 else x; S = np.abs(np.fft.rfft(m)) ** 2; return np.fft.rfftfreq(len(m), 1 / SR), S
def mix_metrics(x):
    f, S = spec(x); tot = S.sum(); d = np.abs(np.diff(x, axis=0)).max(1)
    return {'2kHz以上能量佔比_dB': db(S[f > 2000].sum() / tot), '4kHz以上_dB': db(S[f > 4000].sum() / tot), '8kHz以上_dB': db(S[f > 8000].sum() / tot),
            '100～300Hz佔比_pct': round(float(S[(f >= 100) & (f < 300)].sum() / tot * 100), 1), '60Hz以下佔比_pct': round(float(S[f < 60].sum() / tot * 100), 2),
            '直流偏移': round(float(np.abs(x.mean(0)).max()), 6), '相鄰樣本差_最大': round(float(d.max()), 4), '相鄰樣本差_99.9百分位': round(float(np.percentile(d, 99.9)), 4),
            '峰值_dBFS': round(float(20 * np.log10(np.abs(x).max())), 2), '達到滿幅的樣本數': int((np.abs(x) > 0.999).sum())}
def tone_noise(y, f0, a=0.4, b=1.4):
    s = y[int(a * SR):int(b * SR)]; s = s * np.hanning(len(s)); f = np.fft.rfftfreq(len(s), 1 / SR); S = np.abs(np.fft.rfft(s)) ** 2
    tone = np.zeros(len(f), bool)
    for k in range(1, 16): tone |= np.abs(f - k * f0) < 0.03 * k * f0 + 8
    return {'雜訊比樂音小_dB': round(db(S[tone].sum()) - db(S[~tone].sum()), 1), '2kHz以上佔比_dB': db(S[f > 2000].sum() / S.sum())}
# ---- A. 單音測試：v2 與 v3 的樂器各吹／撥一顆音 ----
A = {}
M.rng = np.random.default_rng(1); N.RNG[0] = np.random.default_rng(1)
A['簫 D4 1.6秒'] = {'v2': tone_noise(M.wind('xiao', 62, 1.6), M.hz(62)), 'v3': tone_noise(N.xiao(62, 1.6), M.hz(62))}
A['陶笛 A4 1.6秒'] = {'v2': tone_noise(V.ocarina(69, 1.6), M.hz(69)), 'v3': tone_noise(N.ocarina(69, 1.6), M.hz(69))}
def first80(y, f0): return tone_noise(y, f0, 0.0, 0.08)['雜訊比樂音小_dB']
A['陶笛起音前80ms_雜訊比樂音小_dB'] = {'v2': first80(V.ocarina(69, 1.0), M.hz(69)), 'v3': first80(N.ocarina(69, 1.0), M.hz(69))}
A['簫起音前80ms_雜訊比樂音小_dB'] = {'v2': first80(M.wind('xiao', 62, 1.0), M.hz(62)), 'v3': first80(N.xiao(62, 1.0), M.hz(62))}
def gz_test(fn):
    out = {}; cents = []
    for m in (50, 57, 62, 69, 76):
        y = fn(m, 1.5, 1.0); s = y[int(0.1 * SR):int(1.1 * SR)]; S = np.abs(np.fft.rfft(s * np.hanning(len(s)), 1 << 19)); f = np.fft.rfftfreq(1 << 19, 1 / SR)
        f0 = M.hz(m); w = (f > f0 * 0.94) & (f < f0 * 1.06); cents.append(round(float(1200 * np.log2(f[w][np.argmax(S[w])] / f0)), 1))
    y = fn(62, 1.5, 1.0); f, S = spec(y[:int(0.05 * SR)])
    out['音準誤差_音分（D3 A3 D4 A4 E5）'] = cents; out['撥弦前50ms_4kHz以上佔比_dB'] = db(S[f > 4000].sum() / S.sum())
    out['第一個樣本的跳動（滿幅=1）'] = round(float(abs(y[0]) / np.abs(y).max()), 3); out['最大相鄰樣本差（滿幅=1）'] = round(float(np.abs(np.diff(y)).max() / np.abs(y).max()), 3)
    yb = fn(64, 1.5, 1.0, 'b'); f, S = spec(yb[int(0.05 * SR):int(0.5 * SR)]); out['上滑音_8kHz以上佔比_dB'] = db(S[f > 8000].sum() / S.sum())
    return out
V._ks_n[0] = 0; A['古箏'] = {'v2': gz_test(V.guzheng), 'v3': gz_test(N.guzheng)}
ir2, ir3 = M.reverb_ir(), N.reverb_ir()
def irm(ir): f, S = spec(ir); return {'4kHz以上佔比_dB': db(S[f > 4000].sum() / S.sum()), '最後一個樣本（相對峰值）_dB': round(float(20 * np.log10(np.abs(ir[-1]).max() / np.abs(ir).max() + 1e-12)), 1)}
A['殘響脈衝響應'] = {'v2': irm(ir2), 'v3': irm(ir3)}
R['單音與零件'] = A
# ---- B. 整首混音 ----
x2a = N.read_wav(os.path.join(V2, 'bgm_v2a.wav')); x2b = N.read_wav(os.path.join(V2, 'bgm_battle.wav'))
x3a = N.read_wav(os.path.join(HERE, 'bgm_calm.wav')); x3b = N.read_wav(os.path.join(HERE, 'bgm_battle.wav'))
R['整首'] = {'平常曲 v2a': mix_metrics(x2a), '平常曲 v3': mix_metrics(x3a), '戰鬥曲 v2': mix_metrics(x2b), '戰鬥曲 v3': mix_metrics(x3b)}
def top_diffs(x, events, shift):
    d = np.abs(np.diff(x, axis=0)).max(1); out = []; dd = d.copy()
    on = np.array([(t + shift.get(p, 0)) % (len(x) / SR) for (p, t, *_r) in events]); nm = [N.ZH.get(p, p) for (p, *_r) in events]
    for _ in range(5):
        i = int(np.argmax(dd)); tt = i / SR; j = int(np.argmin(np.abs(on - tt)))
        out.append({'時間_秒': round(tt, 3), '樣本差': round(float(d[i]), 3), '最近的起音': nm[j], '距離起音_ms': round(float((tt - on[j]) * 1000), 1)}); dd[max(0, i - 2205):i + 2205] = 0
    return out
sc2 = V.build('a'); ev2 = [(p, t) for (p, t, *_r) in sc2['events']]
R['最大的 5 個相鄰樣本差在哪裡'] = {'平常曲 v2a': top_diffs(x2a, ev2, V.SHIFT), '平常曲 v3': top_diffs(x3a, ev2, {'xiao': -0.03, 'layer': -0.015})}
# ---- C. 編碼殘差 ----
def codec(wavpath, x, br, keep=None):
    tmp = os.path.join(HERE, '_t.m4a'); out = keep or tmp
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', wavpath, '-c:a', 'aac', '-b:a', br, '-movflags', '+faststart', out], check=True)
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', out, '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-'], capture_output=True).stdout
    y = np.frombuffer(raw, '<f4').reshape(-1, 2).astype(float); size = os.path.getsize(out)
    a = x[SR * 5:SR * 5 + (1 << 16)].mean(1); best = (0, -1)
    for lag in range(-3000, 3001):
        b = y[SR * 5 + lag:SR * 5 + lag + (1 << 16)].mean(1)
        if len(b) == len(a):
            c = float((a * b).sum())
            if c > best[1]: best = (lag, c)
    lag = best[0]; n = min(len(x), len(y) - max(lag, 0)) - 4096; xs = x[4096:n]; ys = y[4096 + lag:n + lag]; res = xs - ys
    f, S = spec(res); f_, Sx = spec(xs)
    if not keep and os.path.exists(tmp): os.remove(tmp)
    return {'殘差比原音小_dB': round(db((xs ** 2).mean()) - db((res ** 2).mean()), 1), '2kHz以上殘差比原音同頻段小_dB': round(db(Sx[f_ > 2000].sum()) - db(S[f > 2000].sum()), 1), '檔案_MB': round(size / 1e6, 2), '對齊位移_樣本': lag}
C = {'平常曲 v2a 128k': codec(os.path.join(V2, 'bgm_v2a.wav'), x2a, '128k')}
for br in ('128k', '160k', '192k'): C['平常曲 v3 ' + br] = codec(os.path.join(HERE, 'bgm_calm.wav'), x3a, br)
for br in ('128k', '160k'): C['戰鬥曲 v3 ' + br] = codec(os.path.join(HERE, 'bgm_battle.wav'), x3b, br)
R['AAC 編碼殘差'] = C
json.dump(R, open(os.path.join(HERE, 'noise_report.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
# ---- D. v3 自我檢查 ----
K = {}
def act(z):
    m = z.mean(1); n = len(m) // 2205; e = (m[:n * 2205].reshape(n, 2205) ** 2).mean(1); a = e > e.max() * 1e-3
    return round(float(10 * np.log10(e[a].mean())), 1)
for sc, x in ((N.score_calm(), x3a), (N.score_battle(), x3b)):
    r = {'長度_秒': round(len(x) / SR, 3), '峰值_dBFS': round(float(20 * np.log10(np.abs(x).max())), 2)}
    o = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', os.path.join(HERE, 'bgm_%s.wav' % sc['name']), '-af', 'loudnorm=print_format=json', '-f', 'null', '-'], capture_output=True, text=True, encoding='utf-8', errors='ignore').stderr
    j = json.loads(o[o.rindex('{'):o.rindex('}') + 1]); r['整體響度_LUFS'] = float(j['input_i']); r['真峰值_dBTP'] = float(j['input_tp']); r['響度範圍_LU'] = float(j['input_lra'])
    d = np.abs(np.diff(x, axis=0)).max(1); r['接點樣本差'] = round(float(np.abs(x[0] - x[-1]).max()), 4); r['相鄰樣本差_99百分位'] = round(float(np.percentile(d, 99)), 4)
    r['開頭2秒_LUFS'] = round(float(M.lufs(x[:2 * SR])), 1)
    pcs = sorted({m % 12 for e in sc['events'] if e[3] for m in ([e[3]] + ([e[4]] if e[4] else []))}); r['全部在GABDE內'] = set(pcs) <= set(M.SCALE_PC)
    parts = sorted({e[0] for e in sc['events']}); st = {p: N.render(sc, parts=[p], dry=True) for p in parts}
    lv = {N.ZH[p]: act(st[p]) for p in parts}; r['各聲部比簫小_dB（乾聲、發聲時）'] = {k: round(lv['簫'] - v, 1) for k, v in lv.items()}; r['簫最大'] = all(v <= lv['簫'] for v in lv.values())
    f, S = spec(st['xiao']); r['簫聲部_200Hz以上能量佔比_pct'] = round(float(S[f > 200].sum() / S.sum() * 100), 1); r['簫聲部_300Hz以上_pct'] = round(float(S[f > 300].sum() / S.sum() * 100), 1)
    ms = [e[3] for e in sc['events'] if e[0] == 'xiao']; r['簫音域'] = '%d～%d（MIDI）' % (min(ms), max(ms + [e[4] for e in sc['events'] if e[0] == 'xiao' and e[4]]))
    lead = st['xiao'].mean(1)
    if sc['name'] == 'calm': a0, U, want = int(12 * 0.351 * SR), 0.351, [62, 67, 69, 74, 67, 64]
    else: a0, U, want = int(32 * B.U * SR), B.U, [62, 57, 59, 55, 57, 55, 55, 52]
    got = []; errs = []
    for k in range(len(want)):
        s = lead[a0 + int((k + .25) * U * SR):a0 + int((k + .6) * U * SR)]; Sg = np.abs(np.fft.rfft(s * np.hanning(len(s)), 1 << 18)); ff = np.fft.rfftfreq(1 << 18, 1 / SR)
        w = (ff > M.hz(want[k]) * 0.8) & (ff < M.hz(want[k]) * 1.25); got.append(round(float(69 + 12 * np.log2(ff[w][np.argmax(Sg[w])] / 440)), 2))
        if k and want[k] != want[k - 1]:
            fn_, fo = M.hz(want[k]), M.hz(want[k - 1]); c0 = a0 + int((k - 0.45) * U * SR); n = 2048; tt = np.arange(n) / SR; w_ = np.hanning(n); hit = None
            for i in range(0, int(0.9 * U * SR), 32):
                sg = lead[c0 + i:c0 + i + n] * w_
                if abs((sg * np.exp(-2j * np.pi * fn_ * tt)).sum()) > abs((sg * np.exp(-2j * np.pi * fo * tt)).sum()): hit = (c0 + i + n / 2 - a0) / SR; break
            errs.append(None if hit is None else round((hit - k * U) * 1000, 1))
    r['動機_實測MIDI'] = got; r['動機_音高誤差_音分_最大'] = round(float(np.abs(np.array(got) - want).max() * 100), 1); r['動機_換音時刻誤差_ms'] = errs
    K[sc['name']] = r
json.dump(K, open(os.path.join(HERE, 'checks_v3.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps(R, ensure_ascii=False, indent=None)); print(json.dumps(K, ensure_ascii=False, indent=None))
