# -*- coding: utf-8 -*-
"""《手出法隨》開場主選單配樂 bgm_title —— 主旋律＝使用者 2026-12-20 錄的那段（IMG_1341，聽寫見 RESULT.md），陶笛主奏。
用法：先確定 ../bgm_v1/v3_sampled/samples/ 有取樣（沒有就在那裡跑 fetch_samples.py；全部 CC0），再 python make_title.py
      → bgm_title.wav、score_title.json、title_preview_*.wav（只有陶笛／只有伴奏，方便對照）
聲音沿用 bgm_v1/v3_sampled/make_sampled.py 的取樣播放器（陶笛＝VCSL 陶笛、箏＝VCSL 越南箏 Đàn Tranh，都是 CC0）。
♩＝92、4/4、16 小節＝41.74 秒，可無縫循環（最後的殘響捲回開頭）。"""
import os, sys, json
import numpy as np
from scipy.signal import butter, sosfilt, fftconvolve
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'bgm_v1', 'v3_sampled'))
import make_sampled as S
N = S.N; M = S.M; SR = S.SR

BPM = 92.0; E = 60.0 / BPM / 2; BAR = 8 * E; NBAR = 16; TOTAL = NBAR * BAR
NAMES = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}
def nm(s):
    """'D5'、'F#5'、'C6' → MIDI"""
    p = NAMES[s[0]] + (1 if '#' in s else 0) - (1 if s[1:2] == 'b' else 0); return 12 * (int(s[-1]) + 1) + p

# ---------------- 樂譜 ----------------
# 使用者的旋律（聽寫，原調 D，人聲在 D3 附近 → 陶笛高兩個八度）：兩小節、16 個八分音符
THEME1 = 'D5 E5 A5 E5 C5 E5 G5 D5'.split()
THEME2 = 'C5 D5 A5 D5 C5 D5 F#5 D5'.split()
# 每小節的旋律：(音名, 八分音符數)；'-' 是休止
MEL = {
    3: [(n, 1) for n in THEME1], 4: [(n, 1) for n in THEME2[:7]] + [('D5', 1)],
    5: [(n, 1) for n in THEME1], 6: [('C5', 1), ('D5', 1), ('A5', 1), ('G5', 1), ('E5', 2), ('D5', 2)],
    7: [(n, 1) for n in THEME2], 8: [('D5', 6), ('-', 2)],
    9: [('A5', 2), ('C6', 1), ('A5', 1), ('G5', 2), ('E5', 2)], 10: [('G5', 1), ('A5', 1), ('D6', 3), ('C6', 1), ('A5', 2)],
    11: [('G5', 2), ('E5', 1), ('G5', 1), ('A5', 2), ('G5', 1), ('E5', 1)], 12: [('D5', 6), ('-', 2)],
    13: [(n, 1) for n in THEME1], 14: [(n, 1) for n in THEME2],
    15: [('C5', 2), ('D5', 2), ('E5', 2), ('G5', 1), ('E5', 1)], 16: [('D5', 6), ('-', 2)],
}
# 第二支陶笛（小聲長音；前奏兩小節先吹出空間感、中段在主旋律下面、最後收尾）：(小節, 起拍八分, 音名, 八分數)
HARM = [(1, 1, 'A4', 6), (2, 1, 'G4', 6),
        (9, 0, 'E5', 4), (9, 4, 'C5', 4), (10, 0, 'D5', 4), (10, 4, 'E5', 4), (11, 0, 'C5', 4), (11, 4, 'D5', 4), (12, 0, 'A4', 6),
        (16, 0, 'A4', 6)]
# 和弦（箏的分解和弦）：每小節 1～2 個，(起拍八分, 根音, 型)
CH = {1: [(0, 'D3', 'o')], 2: [(0, 'C3', 'o')], 3: [(0, 'D3', 'o')], 4: [(0, 'C3', 'o'), (6, 'D3', 'o')],
      5: [(0, 'D3', 'o')], 6: [(0, 'C3', 'o'), (4, 'D3', 'o')], 7: [(0, 'C3', 'o')], 8: [(0, 'D3', 'o')],
      9: [(0, 'A2', 'm')], 10: [(0, 'G2', 'o')], 11: [(0, 'C3', 'o')], 12: [(0, 'D3', 'o')],
      13: [(0, 'D3', 'o')], 14: [(0, 'C3', 'o'), (6, 'D3', 'o')], 15: [(0, 'C3', 'o'), (4, 'G2', 'o')], 16: [(0, 'D3', 'o')]}
SHAPE = {'o': [0, 7, 12, 14, 19, 14, 12, 7], 'm': [0, 7, 12, 15, 19, 15, 12, 7]}   # 空五度＋九度（不定大小調，適合五聲音階的旋律）；'m'＝小三和弦

def score(seed=11):
    r = np.random.default_rng(seed); ev = []
    def T(bar, e8): return (bar - 1) * BAR + e8 * E
    for bar, notes in MEL.items():
        k = 0
        for i, (n, d) in enumerate(notes):
            if n != '-':
                strong = k % 4 == 0; vel = (0.95 if strong else 0.82) * r.uniform(0.94, 1.04)
                if d == 1: dur = E * 0.86                 # 八分音符：吐音、稍微斷開（跟錄音一樣一顆一顆的）
                else: dur = d * E * 0.97                  # 長音：吹滿，有顫音
                if (bar, k) in ((3, 2), (5, 2), (13, 2), (7, 2), (14, 2), (4, 2)): vel *= 1.08   # 每句第三個音（跳上去的 A）稍微突出
                ev.append(('oca', T(bar, k) + r.normal(0, 0.006), dur, nm(n), None, '', vel))
            k += d
    for bar, e8, n, d in HARM:
        ev.append(('layer', T(bar, e8), d * E * 0.98, nm(n), None, '', 0.7))
    for bar, chs in CH.items():
        for j, (e8, root, sh) in enumerate(chs):
            end = chs[j + 1][0] if j + 1 < len(chs) else 8; rt = nm(root)
            for q in range(e8, end):
                iv = SHAPE[sh][q % 8]
                vel = (0.62 if q == e8 else 0.40) * r.uniform(0.9, 1.06)
                ev.append(('gz', T(bar, q) + r.normal(0, 0.004), E * 2, rt + iv, None, '', vel))
    # 中段（9～12 小節）：箏的輪指在後面撐住和弦（很小聲）
    for bar in (9, 10, 11, 12):
        rt = nm(CH[bar][0][1])
        for iv in (12, 19): ev.append(('gz_trem', T(bar, 0), BAR, rt + iv, None, '', 0.55))
    # 循環接點：最後一小節第 7、8 個八分音符，箏往上撥兩顆音帶回開頭
    ev.append(('gz', T(16, 6), E * 2, nm('E4'), None, 'v', 0.45)); ev.append(('gz', T(16, 7), E * 2, nm('A4'), None, '', 0.42))
    return dict(name='title', events=ev, total=TOTAL, lufs=-17.0)

PAN = dict(oca=(0.0, 0.42), layer=(-0.35, 0.5), gz=(0.0, 0.3), gz_bass=(-0.1, 0.25), gz_trem=(0.35, 0.35))
TARGET = dict(layer=-9.0, gz=-8.5, gz_trem=-15.0)   # 各聲部發聲時的音量，相對於陶笛（dB）
GAIN = {}
def render(sc, parts=None, dry=False, seed=31):
    S.RNG[0] = np.random.default_rng(seed); S._rr[0] = 0
    L = int(round(sc['total'] * SR)); TAIL = 6 * SR; buf = np.zeros((L + TAIL, 2)); send = np.zeros((L + TAIL, 2))
    for (part, t, d, m0, m1, fl, vel) in sorted(sc['events'], key=lambda e: e[1]):
        if parts and part not in parts: continue
        g = GAIN.get(part, 1.0)
        if part in ('oca', 'layer'): y = S.wind('oca', m0, d, vel=vel, m1=m1, flags=fl); t += S.SHIFT['oca']
        elif part == 'gz_trem': y = S.trem(m0, d, vel)
        else: y = S.zheng(m0, d, vel, fl)
        y = y * g; pan, wet = PAN[part]
        if part == 'gz': pan = float(np.clip((m0 - 62) / 26, -0.5, 0.5))
        k = int(round(t * SR)) % L; y = y[:L + TAIL - k]
        l, r_ = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
        buf[k:k + len(y), 0] += y * l; buf[k:k + len(y), 1] += y * r_
        send[k:k + len(y), 0] += y * l * wet; send[k:k + len(y), 1] += y * r_ * wet
    if not dry:
        ir = N.reverb_ir(secs=3.0)
        for c in range(2): buf[:, c] += 0.26 * fftconvolve(send[:, c], ir[:, c])[:L + TAIL]
    out = buf[:L].copy(); out[:TAIL] += buf[L:]                                   # 尾巴捲回開頭 → 無縫循環
    o3 = np.concatenate([out, out, out])
    o3 = sosfilt(butter(2, 40, 'highpass', fs=SR, output='sos'), o3, axis=0); o3 = sosfilt(butter(2, 10000, 'lowpass', fs=SR, output='sos'), o3, axis=0)
    return o3[L:2 * L]
def calibrate(sc):
    parts = sorted({e[0] for e in sc['events']}); lv = {p: S.act(render(sc, parts=[p], dry=True)) for p in parts}
    for p in parts:
        if p != 'oca': GAIN[p] = 10 ** ((lv['oca'] + TARGET[p] - lv[p]) / 20)
    return lv
def master(sc, parts=None):
    x = render(sc, parts=parts)
    for _ in range(4):
        x *= 10 ** ((sc['lufs'] - M.lufs(np.concatenate([x, x]))) / 20); x = M.limiter(x, ceil=0.78)
    return x
def main():
    sys.stdout.reconfigure(encoding='utf-8'); S.banks(); sc = score()
    lv = calibrate(sc); x = master(sc); N.write_wav(os.path.join(HERE, 'bgm_title.wav'), x)
    print('bgm_title %.3f s  peak %.2f dBFS' % (len(x) / SR, 20 * np.log10(np.abs(x).max())), {k: round(20 * np.log10(v), 1) for k, v in GAIN.items()})
    if '--stems' in sys.argv:
        N.write_wav(os.path.join(HERE, 'title_preview_ocarina_only.wav'), master(sc, parts=['oca']))
    ZH = dict(oca='陶笛（主旋律）', layer='陶笛（第二支，小聲長音）', gz='箏（分解和弦）', gz_bass='箏（低音根音）', gz_trem='箏（輪指，小聲）')
    json.dump(dict(bpm=BPM, eighth=E, bars=NBAR, total=TOTAL, theme=[THEME1, THEME2], melody={b: v for b, v in MEL.items()}, harmony=HARM, chords=CH,
                   events=[dict(part=p, zh=ZH[p], t=round(t, 4), d=round(d, 4), midi=m0, vel=round(v, 3)) for (p, t, d, m0, m1, fl, v) in sorted(sc['events'], key=lambda e: e[1])]),
              open(os.path.join(HERE, 'score_title.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
if __name__ == '__main__':
    main()
