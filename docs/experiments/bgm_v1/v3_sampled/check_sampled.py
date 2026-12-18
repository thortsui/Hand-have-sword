# -*- coding: utf-8 -*-
"""取樣版自我檢查＋切換示範。用法：python check_sampled.py → checks_sampled.json、demo_crossfade.wav"""
import os, sys, json, subprocess
import numpy as np
import make_sampled as S
N = S.N; M = S.M; B = S.B; SR = S.SR; HERE = S.HERE; sys.stdout.reconfigure(encoding='utf-8')
V3 = os.path.join(os.path.dirname(HERE), 'v3')
def db(v): return round(float(10 * np.log10(v + 1e-20)), 1)
def spec(x):
    m = x.mean(1) if x.ndim > 1 else x; P = np.abs(np.fft.rfft(m)) ** 2; return np.fft.rfftfreq(len(m), 1 / SR), P
def mix_metrics(x):
    f, P = spec(x); tot = P.sum(); d = np.abs(np.diff(x, axis=0)).max(1)
    return {'2kHz以上能量佔比_dB': db(P[f > 2000].sum() / tot), '4kHz以上_dB': db(P[f > 4000].sum() / tot), '8kHz以上_dB': db(P[f > 8000].sum() / tot),
            '100～300Hz佔比_pct': round(float(P[(f >= 100) & (f < 300)].sum() / tot * 100), 1), '直流偏移': round(float(np.abs(x.mean(0)).max()), 6),
            '相鄰樣本差_最大': round(float(d.max()), 4), '相鄰樣本差_99.9百分位': round(float(np.percentile(d, 99.9)), 4), '達到滿幅的樣本數': int((np.abs(x) > 0.999).sum())}
def tone_noise(y, f0, a=0.4, b=1.4):
    s = y[int(a * SR):int(b * SR)]; s = s * np.hanning(len(s)); f = np.fft.rfftfreq(len(s), 1 / SR); P = np.abs(np.fft.rfft(s)) ** 2; tone = np.zeros(len(f), bool)
    for k in range(1, 16): tone |= np.abs(f - k * f0) < 0.03 * k * f0 + 8
    return round(db(P[tone].sum()) - db(P[~tone].sum()), 1)
S.banks(); R = {}
S.RNG[0] = np.random.default_rng(1); N.RNG[0] = np.random.default_rng(1)
R['單音：雜訊比樂音小_dB'] = {'簫 D4（取樣）': tone_noise(S.wind('xiao', 62, 1.6), M.hz(62)), '簫 D4（合成 v3）': tone_noise(N.xiao(62, 1.6), M.hz(62)),
                        '簫 D3 戰鬥曲（取樣降八度）': tone_noise(S.wind('xiao', 50, 1.6, src_up=12), M.hz(50)), '陶笛 A4（取樣）': tone_noise(S.wind('oca', 69, 1.6), M.hz(69)), '陶笛 A4（合成 v3）': tone_noise(N.ocarina(69, 1.6), M.hz(69))}
R['取樣降噪（底噪相對峰值 dB：前→後，各檔）'] = json.load(open(os.path.join(HERE, 'sample_denoise_log.json'))) if os.path.exists(os.path.join(HERE, 'sample_denoise_log.json')) else {}
R['取樣音準修正（各取樣量到的音高偏差，音分）'] = {k: [round((s['m'] - round(s['m'])) * 100) for s in S.BANK[k]] for k in ('flute', 'oca', 'zheng', 'trem')}
W = {}
for sc in (N.score_calm(), N.score_battle()):
    nm = sc['name']; x = N.read_wav(os.path.join(HERE, 'bgm_%s.wav' % nm)); W[nm] = x; S.calibrate(sc)
    r = {'長度_秒': round(len(x) / SR, 3), '峰值_dBFS': round(float(20 * np.log10(np.abs(x).max())), 2)}
    o = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', os.path.join(HERE, 'bgm_%s.wav' % nm), '-af', 'loudnorm=print_format=json', '-f', 'null', '-'], capture_output=True, text=True, encoding='utf-8', errors='ignore').stderr
    j = json.loads(o[o.rindex('{'):o.rindex('}') + 1]); r['整體響度_LUFS'] = float(j['input_i']); r['真峰值_dBTP'] = float(j['input_tp']); r['響度範圍_LU'] = float(j['input_lra'])
    d = np.abs(np.diff(x, axis=0)).max(1); r['接點樣本差'] = round(float(np.abs(x[0] - x[-1]).max()), 4); r['相鄰樣本差_99百分位'] = round(float(np.percentile(d, 99)), 4)
    r['開頭2秒_LUFS'] = round(float(M.lufs(x[:2 * SR])), 1); r.update(mix_metrics(x))
    x3 = N.read_wav(os.path.join(V3, 'bgm_%s.wav' % nm)); r['對照_合成v3'] = {k: v for k, v in mix_metrics(x3).items() if 'kHz' in k or '100' in k or '最大' in k}
    parts = sorted({e[0] for e in sc['events']}); st = {p: S.render(sc, parts=[p], dry=True) for p in parts}
    lv = {N.ZH[p]: S.act(st[p]) for p in parts}; r['各聲部比簫小_dB（乾聲、發聲時）'] = {k: round(lv['簫'] - v, 1) for k, v in lv.items()}; r['簫最大'] = all(v <= lv['簫'] + 1e-6 for v in lv.values())
    f, P = spec(st['xiao']); r['簫聲部_200Hz以上能量佔比_pct'] = round(float(P[f > 200].sum() / P.sum() * 100), 1); r['簫聲部_300Hz以上_pct'] = round(float(P[f > 300].sum() / P.sum() * 100), 1)
    lead = st['xiao'].mean(1)
    if nm == 'calm': a0, U, want = int(12 * 0.351 * SR), 0.351, [62, 67, 69, 74, 67, 64]
    else: a0, U, want = int(32 * B.U * SR), B.U, [62, 57, 59, 55, 57, 55, 55, 52]
    got = []; errs = []
    for k in range(len(want)):
        s = lead[a0 + int((k + .3) * U * SR):a0 + int((k + .62) * U * SR)]; Sg = np.abs(np.fft.rfft(s * np.hanning(len(s)), 1 << 18)); ff = np.fft.rfftfreq(1 << 18, 1 / SR)
        w = (ff > M.hz(want[k]) * 0.92) & (ff < M.hz(want[k]) * 1.08); got.append(round(float(69 + 12 * np.log2(ff[w][np.argmax(Sg[w])] / 440)), 2))
        if nm == 'battle':                      # 斷奏：音與音之間有空隙，用音量包絡升到一半的時刻當起音
            env = np.sqrt(np.convolve(lead[a0 + int((k - 0.4) * U * SR):a0 + int((k + 0.6) * U * SR)] ** 2, np.ones(221) / 221, 'same'))
            i0 = int(np.argmin(env[:int(0.45 * U * SR)])); seg = env[i0:]; hit = i0 + int(np.argmax(seg > env[i0] + 0.5 * (seg.max() - env[i0])))
            errs.append(round((hit / SR - 0.4 * U) * 1000, 1))
        elif k and want[k] != want[k - 1]:
            fn_, fo = M.hz(want[k]), M.hz(want[k - 1]); c0 = a0 + int((k - 0.45) * U * SR); n = 2048; tt = np.arange(n) / SR; w_ = np.hanning(n); hit = None
            for i in range(0, int(0.9 * U * SR), 32):
                sg = lead[c0 + i:c0 + i + n] * w_
                if abs((sg * np.exp(-2j * np.pi * fn_ * tt)).sum()) > abs((sg * np.exp(-2j * np.pi * fo * tt)).sum()): hit = (c0 + i + n / 2 - a0) / SR; break
            errs.append(None if hit is None else round((hit - k * U) * 1000, 1))
    r['動機_實測MIDI'] = got; r['動機_音高誤差_音分_最大'] = round(float(np.abs(np.array(got) - want).max() * 100), 1); r['動機_換音時刻誤差_ms'] = errs
    R[nm] = r
# 切換示範
def lvl(y, a, b, step=0.5): return [round(float(10 * np.log10((y[int(q * SR):int((q + step) * SR)] ** 2).mean())), 1) for q in np.arange(a, b, step)]
THEME = 4 * 8 * B.U; best = None
for tb in (1.5, 2.0):
    for bin_ in (THEME - tb, THEME - tb - 0.5, THEME - 8 * B.U):
        for curve in (1.0, 1.5, 2.0):
            y = N.make_demo(W['calm'], W['battle'], to_battle=tb, battle_in=bin_, curve=curve); l = lvl(y, 14.0, 15 + tb + 1.0); ref = np.mean(lvl(y, 10, 15))
            dip = float(ref - min(l)); bump = float(max(l) - ref)
            if best is None or dip + max(0, bump - 3) < best[0]: best = (dip + max(0, bump - 3), tb, bin_, curve, y, dip, bump)
_, tb, bin_, curve, y, dip, bump = best; N.write_wav(os.path.join(HERE, 'demo_crossfade.wav'), y)
R['示範檔'] = {'長度_秒': 50.0, '峰值_dBFS': round(float(20 * np.log10(np.abs(y).max())), 2), '平常→戰鬥_秒': tb, '戰鬥→平常_秒': 3.5, '戰鬥曲進場點_秒': round(bin_, 2), '舊曲淡出曲線指數': curve,
            '切換一最大下凹_dB': round(dip, 1), '切換一最大凸起_dB': round(bump, 1), '每0.5秒RMS_dB（13～19 s）': lvl(y, 13, 19), '每0.5秒RMS_dB（33～40 s）': lvl(y, 33, 40)}
json.dump(R, open(os.path.join(HERE, 'checks_sampled.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps(R, ensure_ascii=False))
