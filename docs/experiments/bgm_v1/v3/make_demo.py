# -*- coding: utf-8 -*-
"""切換示範：平常曲 15 秒 → 戰鬥曲 20 秒 → 平常曲 15 秒（等功率交叉淡化）。會試幾個進場點與曲線，挑切換中間音量下凹最小的。
用法：python make_demo.py → demo_crossfade.wav、checks_demo.json"""
import os, sys, json
import numpy as np
import make_v3 as N
SR = N.SR; HERE = N.HERE; sys.stdout.reconfigure(encoding='utf-8')
calm, bat = N.read_wav(os.path.join(HERE, 'bgm_calm.wav')), N.read_wav(os.path.join(HERE, 'bgm_battle.wav'))
def lvl(y, a, b, step=0.5): return [round(float(10 * np.log10((y[int(q * SR):int((q + step) * SR)] ** 2).mean())), 1) for q in np.arange(a, b, step)]
THEME = 4 * 8 * N.B.U                    # 戰鬥曲的簫動機在第 5 小節開頭（6.8 s）進來；第 4 小節是戰鼓由慢漸快的滾奏
best = None; tried = []
for tb in (1.5, 2.0):
    for bin_ in (THEME - tb, THEME - tb - 0.5, THEME - 8 * N.B.U):
        for curve in (1.0, 1.5, 2.0):
            y = N.make_demo(calm, bat, to_battle=tb, battle_in=bin_, curve=curve)
            l = lvl(y, 14.0, 15 + tb + 1.0); ref = np.mean(lvl(y, 10, 15)); dip = round(float(ref - min(l)), 1); bump = round(float(max(l) - ref), 1)
            tried.append(dict(淡入秒=tb, 進場點=round(bin_, 2), 曲線=curve, 最大下凹_dB=dip, 最大凸起_dB=bump))
            if best is None or dip + max(0, bump - 3) < best[0]: best = (dip + max(0, bump - 3), tb, bin_, curve, y)
_, tb, bin_, curve, y = best
N.write_wav(os.path.join(HERE, 'demo_crossfade.wav'), y)
r = {'長度_秒': 50.0, '峰值_dBFS': round(float(20 * np.log10(np.abs(y).max())), 2), '平常→戰鬥_秒': tb, '戰鬥→平常_秒': 3.5, '戰鬥曲進場點_秒': round(bin_, 2), '舊曲淡出曲線指數': curve,
     '每0.5秒RMS_dB_切換一（13～19 s）': lvl(y, 13, 19), '每0.5秒RMS_dB_切換二（33～40 s）': lvl(y, 33, 40), '切換前5秒平均_dB': round(float(np.mean(lvl(y, 10, 15))), 1), '試過的組合': tried}
json.dump(r, open(os.path.join(HERE, 'checks_demo.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps({k: v for k, v in r.items() if k != '試過的組合'}, ensure_ascii=False)); print(sorted(tried, key=lambda d: d['最大下凹_dB'])[:4])
