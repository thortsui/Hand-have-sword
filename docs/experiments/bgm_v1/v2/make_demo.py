# -*- coding: utf-8 -*-
"""切換示範：平常曲（v2a）15 秒 → 交叉淡化到戰鬥曲 20 秒 → 淡回平常曲 15 秒。等功率（cos／sin）交叉淡化。
用法：python make_demo.py → demo_crossfade.wav（再用 ffmpeg 轉 m4a）"""
import os, wave, json, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); SR = 44100
TO_BATTLE = 2.0; TO_CALM = 3.5; START = 4.0          # 平常曲從 4.0 s（簫主題進來前一點）開始放
BATTLE_IN = 6.8 - TO_BATTLE                          # 戰鬥曲進場點：簫的動機在 6.8 s 進來，提早一個淡入長度起播 → 淡入結束時動機剛好出現
def rd(p):
    w = wave.open(os.path.join(HERE, p)); return np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, 2) / 32768.0
calm, bat = rd('bgm_v2a.wav'), rd('bgm_battle.wav'); N = 50 * SR; t = np.arange(N) / SR
def loop(x, start, n): return x[(int(start * SR) + np.arange(n)) % len(x)]
# 平常曲的增益：0～15 全開，15～17 淡出，35～38.5 淡入；戰鬥曲相反。平常曲在背後繼續走（回來時接在它本來該到的位置）
p1 = np.clip((t - 15) / TO_BATTLE, 0, 1); p2 = np.clip((t - 35) / TO_CALM, 0, 1)
g_calm = np.where(t < 35, np.cos(p1 * np.pi / 2), np.sin(p2 * np.pi / 2)); g_bat = np.where(t < 35, np.sin(p1 * np.pi / 2), np.cos(p2 * np.pi / 2))
edge = np.clip(t / 0.5, 0, 1) * np.clip((50 - t) / 1.5, 0, 1)
y = (loop(calm, START, N) * g_calm[:, None] + loop(bat, (BATTLE_IN - 15.0) % (len(bat) / SR), N) * g_bat[:, None]) * edge[:, None]   # 戰鬥曲在 15 s 那一刻從 BATTLE_IN 起播
pk = float(np.abs(y).max()); 
if pk > 0.89: y *= 0.89 / pk
w = wave.open(os.path.join(HERE, 'demo_crossfade.wav'), 'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((y * 32767).astype('<i2').tobytes()); w.close()
def db(a, b): s = y[int(a * SR):int(b * SR)]; return round(float(10 * np.log10((s ** 2).mean())), 1)
r = {'長度_秒': 50.0, '峰值_dBFS': round(20 * np.log10(np.abs(y).max()), 2), '平常→戰鬥_秒': TO_BATTLE, '戰鬥→平常_秒': TO_CALM, '戰鬥曲進場點_秒': BATTLE_IN,
     '每秒RMS_dB_切換一（13～19 s）': [db(a, a + 1) for a in range(13, 19)], '每秒RMS_dB_切換二（33～40 s）': [db(a, a + 1) for a in range(33, 40)],
     '增益平方和（等功率應恆為 1）': [round(float((g_calm ** 2 + g_bat ** 2).min()), 4), round(float((g_calm ** 2 + g_bat ** 2).max()), 4)]}
sys.stdout.reconfigure(encoding='utf-8'); print(json.dumps(r, ensure_ascii=False)); json.dump(r, open(os.path.join(HERE, 'checks_demo.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
