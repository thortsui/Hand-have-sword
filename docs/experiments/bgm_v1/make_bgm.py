# -*- coding: utf-8 -*-
"""《手出法隨》配樂試聽版 bgm_v1 —— 純 numpy/scipy 合成（不用任何外部音色）。
用法：python make_bgm.py        （輸出 bgm_A_xiao.wav、bgm_B_dizi.wav、score_*.json、score_*.mid）
節奏來源：使用者兩段錄音（見 ANALYSIS.md）。
  A 版：八分音符 = 0.351 s（片段一的平均起音間隔），6 個一循環 = 2.106 s
  B 版：一小節 = 1.311 s（片段二滑音的循環週期），八分音符 = 0.2185 s
調式：G 宮五聲（G A B D E），以 D（徵）為中心。動機 = D G A D' G E（上上上、頂、下下）。
"""
import json, struct, sys, os
import numpy as np
from scipy.signal import butter, sosfilt, fftconvolve

SR = 44100
HERE = os.path.dirname(os.path.abspath(__file__))
NAMES = {'C':0,'D':2,'E':4,'F':5,'G':7,'A':9,'B':11}
SCALE_PC = [7, 9, 11, 2, 4]          # G A B D E
rng = np.random.default_rng(20261218)

def midi(n):
    pc = NAMES[n[0]]; i = 1
    if n[i] == '#': pc += 1; i += 1
    return 12 * (int(n[i:]) + 1) + pc
def hz(m): return 440.0 * 2 ** ((np.asarray(m, float) - 69) / 12)
def upper(m):
    m += 1
    while m % 12 not in SCALE_PC: m += 1
    return m
def bp(x, lo, hi, order=2):
    return sosfilt(butter(order, [lo, min(hi, SR * 0.45)], 'bandpass', fs=SR, output='sos'), x)
def env_adsr(n, a, r, sus=1.0, d=0.0, peak=1.0):
    e = np.full(n, sus); na = max(2, int(a * SR)); nr = max(2, int(r * SR))
    na = min(na, n // 2); nr = min(nr, n - na)
    e[:na] = peak * 0.5 * (1 - np.cos(np.pi * np.arange(na) / na))
    if d > 0:
        nd = min(int(d * SR), n - na - nr)
        if nd > 0: e[na:na + nd] = sus + (peak - sus) * np.exp(-4 * np.arange(nd) / nd)
    e[n - nr:] *= 0.5 * (1 + np.cos(np.pi * np.arange(nr) / nr))
    return e

# ---------------- 吹管：笛、簫 ----------------
def wind(kind, m0, dur, vel=1.0, m1=None, flags='', att_override=None, chiff_mul=1.0):
    """kind='dizi'|'xiao'；m0 起始音（MIDI）、m1 滑到的音；flags：s 斷奏 g 打音 t 顫音（上方音）"""
    stac = 's' in flags
    tail = 0.05 if kind == 'dizi' else 0.12
    hold = dur * (0.62 if stac else 1.0)
    n = int((hold + tail) * SR); t = np.arange(n) / SR
    pitch = np.full(n, float(m0))
    if m1 is not None:                               # 滑音：前 72% 滑上去，之後停在目標音
        p = np.clip(t / (dur * 0.72), 0, 1) ** 1.25
        pitch = m0 + (m1 - m0) * p
    if 'g' in flags:                                 # 打音：開頭 45 ms 先碰上方音
        g = upper(m0) - m0
        pitch += g * np.clip(1 - (t - 0.035) / 0.012, 0, 1)
    if 't' in flags:                                 # 顫音（與上方音交替），0.25 s 後開始
        g = upper(int(m1 if m1 is not None else m0)) - (m1 if m1 is not None else m0)
        tr = 0.5 * (1 + np.tanh(4 * np.sin(2 * np.pi * 7.5 * (t - 0.25))))
        pitch += g * tr * np.clip((t - 0.25) / 0.05, 0, 1) * np.clip((hold - 0.12 - t) / 0.05, 0, 1)
    if kind == 'dizi':
        vr, vd, vdel, att, rel = 5.6, 0.22, 0.22, 0.022, 0.05
        harm = [1.0, 0.62, 0.42, 0.20, 0.13, 0.08, 0.05, 0.035, 0.02, 0.012]
        noise_lv, chiff_lv = 0.035, 0.22
    else:
        vr, vd, vdel, att, rel = 4.7, 0.20, 0.35, 0.085, 0.14
        harm = [1.0, 0.34, 0.16, 0.055, 0.025]
        noise_lv, chiff_lv = 0.085, 0.10
        pitch -= 0.35 * np.exp(-t / 0.05)            # 簫：起音由低滑進
    if att_override: att = att_override               # v2 戰鬥曲用：較用力、較快的起音（預設不變）
    chiff_lv *= chiff_mul
    vib_on = np.clip((t - vdel) / 0.3, 0, 1) * (0 if (stac or 't' in flags) else 1)
    vph = rng.uniform(0, 6.28)
    pitch += vd * vib_on * np.sin(2 * np.pi * vr * t + vph)
    pitch += 0.012 * np.cumsum(rng.standard_normal(n)) / np.sqrt(SR) * 4      # 微小飄移
    f = hz(pitch); ph = 2 * np.pi * np.cumsum(f) / SR
    e = env_adsr(n, att, rel + tail * 0.6, sus=0.82, d=0.12, peak=1.0)
    e *= 1 + 0.07 * vib_on * np.sin(2 * np.pi * vr * t + vph + 1.2)           # 氣息強弱
    if kind == 'xiao': e *= 1 + 0.10 * np.sin(2 * np.pi * 0.6 * t + vph)      # 簫：音量慢起伏
    y = np.zeros(n)
    for k, a in enumerate(harm, 1):
        if f.max() * k > SR * 0.42: break
        y += a * e ** (1 + 0.35 * (k - 1)) * np.sin(k * ph + 0.3 * k)
    if kind == 'dizi':                               # 笛膜的沙沙亮音
        buzz = np.tanh(3.0 * y * e) - y * e * 0.9
        y += 0.25 * sosfilt(butter(2, 2500, 'highpass', fs=SR, output='sos'), buzz)
    nz = rng.standard_normal(n)
    fc = float(np.median(f))
    y += noise_lv * e * bp(nz, max(300, fc * 1.5), max(3000, fc * 6)) * 3
    y += chiff_lv * np.exp(-t / 0.018) * bp(nz, fc * 1.5, fc * 5) * 3          # 起音的氣衝
    return y * e * vel * 0.30

# ---------------- 撥弦（古箏／琵琶感）：加法合成 ----------------
def pluck(m, dur, vel=1.0, bright=1.0, decay=1.0):
    n = int(min(dur, 3.0) * SR + 0.3 * SR); t = np.arange(n) / SR
    f0 = hz(m) * (1 + 0.006 * np.exp(-t / 0.03))     # 撥弦瞬間音高略高
    ph = 2 * np.pi * np.cumsum(f0) / SR; y = np.zeros(n)
    for k in range(1, 15):
        fk = hz(m) * k * np.sqrt(1 + 0.00012 * k * k)
        if fk > SR * 0.42: break
        a = abs(np.sin(k * np.pi * 0.17)) / k ** (1.25 / bright)
        T = decay * 2.2 / (1 + 0.45 * k) * (220 / hz(m)) ** 0.35
        y += a * np.exp(-t / T) * np.sin(k * ph * np.sqrt(1 + 0.00012 * k * k))
    y[:int(0.004 * SR)] *= np.linspace(0, 1, int(0.004 * SR))
    y += 0.25 * np.exp(-t / 0.004) * rng.standard_normal(n)
    nr = int(0.25 * SR); y[-nr:] *= np.linspace(1, 0, nr)
    return y * vel * 0.22

def drum(vel=1.0, f=62.0, dec=0.32):
    n = int(0.9 * SR); t = np.arange(n) / SR
    fr = f * (1 + 1.3 * np.exp(-t / 0.022)); ph = 2 * np.pi * np.cumsum(fr) / SR
    y = np.sin(ph) * np.exp(-t / dec) + 0.35 * np.sin(2.4 * ph) * np.exp(-t / (dec * 0.35))
    y += 0.5 * np.exp(-t / 0.012) * bp(rng.standard_normal(n), 200, 2500)
    y[-2000:] *= np.linspace(1, 0, 2000)
    return y * vel * 0.55
def woodblock(vel=1.0, f=820.0):
    n = int(0.18 * SR); t = np.arange(n) / SR
    y = np.sin(2 * np.pi * f * t) * np.exp(-t / 0.028) + 0.5 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t / 0.012)
    y[:40] *= np.linspace(0, 1, 40)
    return y * vel * 0.16
def pad(ms, dur, vel=1.0):
    n = int((dur + 1.2) * SR); t = np.arange(n) / SR; y = np.zeros(n)
    for m in ms:
        for det in (-0.06, 0.05):
            f = hz(m + det)
            y += np.sin(2 * np.pi * f * t + rng.uniform(0, 6)) + 0.25 * np.sin(4 * np.pi * f * t) + 0.08 * np.sin(6 * np.pi * f * t)
    e = env_adsr(n, min(0.9, dur * 0.4), 1.2)
    return y * e * vel * 0.02

# ---------------- 樂譜 ----------------
CH = {'D': 'D3 G3 A3 D4 G3 E3', 'G': 'G2 D3 G3 B3 G3 D3', 'Em': 'E2 B2 E3 G3 E3 B2', 'A': 'A2 E3 A3 B3 A3 E3'}
PADN = {'D': 'D3 A3', 'G': 'G2 D3', 'Em': 'E3 B3', 'A': 'A2 E3'}
ACC = [1.0, 0.55, 0.65, 0.85, 0.55, 0.6]

def parse(bars):
    """每小節一個字串，音符 '音名:八分音符數[旗標]'，'D5>D6:4' 是滑音，'r:2' 休止。回傳 (開始八分, 長度, m0, m1, 旗標)"""
    out = []
    for b, s in bars:
        pos = (b - 1) * 6; used = 0
        for tok in s.split():
            nm, rest = tok.split(':'); d = ''.join(c for c in rest if c.isdigit() or c == '.'); fl = rest[len(d):]; d = float(d)
            if nm != 'r':
                a, _, z = nm.partition('>')
                out.append((pos + used, d, midi(a), midi(z) if z else None, fl))
            used += d
        assert abs(used - 6) < 1e-6, (b, s, used)
    return out

MOTIF_X = 'D4:1 G4:1 A4:1 D5:1 G4:1 E4:1'
MOTIF_D = 'D5:1s G5:1s A5:1s D6:1s G5:1s E5:1s'

def score_A():
    E = 0.351; nb = 32
    chords = ['D'] * 4 + ['D', 'G', 'Em', 'G', 'D', 'G', 'Em', 'D'] + ['D', 'D', 'Em', 'Em', 'G', 'Em', 'G', 'D'] \
        + ['D', 'G', 'Em', 'G', 'D', 'G', 'Em', 'D'] + ['D', 'G', 'D', 'D']
    themeX = [MOTIF_X, 'D4:6', 'E4:1 A4:1 B4:1 E5:1 B4:1 A4:1', 'G4:6', MOTIF_X, 'D5:3 B4:3', 'A4:1 G4:1 E4:1 G4:3', 'D4:6']
    xiao = [(3, 'r:3 D4:3'), (4, 'D4>A4:6')]
    xiao += [(5 + i, s) for i, s in enumerate(themeX)]
    xiao += [(13, 'D4>D5:4 G4:2'), (14, 'D4:6'), (15, 'E4>E5:4 B4:2'), (16, 'A4:6'),
             (17, 'G4:2 A4:1 B4:2 D5:1'), (18, 'E5:3 D5:2 B4:1'), (19, 'A4:2 G4:1 E4:2 G4:1'), (20, 'D4:6')]
    xiao += [(21 + i, s) for i, s in enumerate(themeX)]
    xiao += [(29, MOTIF_X), (30, 'D4:6')]
    dizi = [(14, MOTIF_D), (16, 'E5:1s A5:1s B5:1s E6:1s B5:1s A5:1s'), (18, 'r:3 G5:3'), (20, 'D5:1s G5:1s A5:1s D6:3'),
            (22, 'r:2 A5:1g B5:1 D6:2'), (24, 'r:3 B5:1g D6:2'), (26, 'r:1 G5:1g A5:1 B5:3t'), (28, 'r:2 A5:1g G5:1 D5:2'),
            (30, 'r:1 D5:1s G5:1s A5:1s D6:2')]
    lvl = [0.55] * 4 + [0.6] * 8 + [0.75] * 8 + [0.8] * 8 + [0.6, 0.55, 0.5, 0.5]
    drums = [((b - 1) * 6, 'd', 0.55) for b in range(13, 29)] + [((b - 1) * 6 + 3, 'd', 0.3) for b in range(21, 29)]
    return dict(name='A', E=E, nb=nb, chords=chords, xiao=parse(xiao), dizi=parse(dizi), lvl=lvl, drums=drums,
                mix=dict(xiao=1.25, dizi=0.7, pluck=0.8, pad=1.3, drum=0.8, bright=0.9, decay=1.2))

def score_B():
    E = 1.311 / 6; nb = 52
    A8 = ['D', 'D', 'G', 'D', 'D', 'G', 'Em', 'D']
    chords = ['D', 'D'] + A8 * 2 + ['Em', 'Em', 'G', 'G', 'Em', 'D', 'G', 'A', 'Em', 'D', 'G', 'Em', 'G', 'D', 'Em', 'A'] + A8 * 2 + ['D', 'D']
    th1 = [MOTIF_D, 'D5:2 E5:1g G5:3', 'A5:1s B5:1s D6:1s E6:1s D6:1s B5:1s', 'A5:6t',
           MOTIF_D, 'G5:2 A5:1g B5:2 D6:1', 'E6:2 D6:1 B5:1s A5:1s G5:1s', 'A5:3 D5:3']
    th2 = ['D5>D6:4 G5:1s E5:1s', 'D5:2 E5:1g G5:3', 'A5:1s B5:1s D6:1s E6:1s D6:1s B5:1s', 'A5>D6:6',
           'D5>D6:4 G5:1s E5:1s', 'G5:2 A5:1g B5:2 D6:1', 'E6:2 D6:1 B5:1s A5:1s G5:1s', 'D5:6']
    dizi = [(3 + i, s) for i, s in enumerate(th1 + th2)]
    dizi += [(20, 'E5>E6:4 B5:1s A5:1s'), (22, 'D5>D6:4 A5:1s G5:1s'), (24, 'E5:1s A5:1s B5:1s E6:1s B5:1s A5:1s'), (26, 'A5:1s B5:1s D6:1s E6:3'),
             (28, 'A5:1s B5:1s D6:1s E6:1s D6:1s B5:1s'), (30, 'E5>E6:4 D6:1s B5:1s'), (32, 'A5:1s G5:1s E5:1s G5:3'), (34, 'A5:1s B5:1s D6:1s E6:3t')]
    dizi += [(35 + i, s) for i, s in enumerate(th1 + th2)]
    dizi += [(51, 'D6:6'), ]
    xb = ['E4:6', 'G4:3 A4:3', 'B4:6', 'A4:3 G4:3', 'E4:6', 'D4:3 E4:3', 'G4:6', 'A4:6',
          'E4:3 B4:3', 'A4:6', 'G4:3 A4:3', 'B4:6', 'D5:3 B4:3', 'A4:3 G4:3', 'E4:3 G4:3', 'A4:6']
    xiao = [(19 + i, s) for i, s in enumerate(xb)]
    xiao += [(b, s) for b, s in [(38, 'D4:6'), (40, 'r:3 A4:3'), (42, 'G4:6'), (46, 'D4:6'), (48, 'r:3 E4:3'), (50, 'D4:6')]]
    lvl = [0.7, 0.75] + [0.9] * 16 + [0.75] * 16 + [1.0] * 16 + [0.8, 0.7]
    drums = []
    for b in range(1, nb + 1):
        p = (b - 1) * 6; soft = 19 <= b <= 34
        drums += [(p, 'd', 1.0 if not soft else 0.7), (p + 3, 'd', 0.6 if not soft else 0.35)]
        if b % 2 == 0 and not soft: drums.append((p + 5, 'd', 0.4))
        if b in (10, 18, 34, 42, 50): drums += [(p + 4, 'd', 0.55), (p + 5, 'd', 0.7)]
        if b > 2:
            for k, v in ((1, 0.5), (2, 0.8), (4, 0.5), (5, 0.8)):
                drums.append((p + k, 'w', v * (0.6 if soft else 1.0)))
    return dict(name='B', E=E, nb=nb, chords=chords, xiao=parse(xiao), dizi=parse(dizi), lvl=lvl, drums=drums,
                mix=dict(xiao=1.05, dizi=1.15, pluck=0.75, pad=1.0, drum=0.62, bright=1.25, decay=0.6))

# ---------------- 混音 ----------------
def reverb_ir(secs=2.2, seed=7):
    r = np.random.default_rng(seed); n = int(secs * SR); t = np.arange(n) / SR
    ir = r.standard_normal((n, 2)) * np.exp(-t / (secs / 6.5))[:, None]
    ir[:, 0] = sosfilt(butter(2, [200, 6000], 'bandpass', fs=SR, output='sos'), ir[:, 0])
    ir[:, 1] = sosfilt(butter(2, [200, 6000], 'bandpass', fs=SR, output='sos'), ir[:, 1])
    ir[:int(0.012 * SR)] = 0
    return ir / np.sqrt((ir ** 2).sum(0)).max()

def render(sc, only=None, dry=False):
    E = sc['E']; L = int(round(sc['nb'] * 6 * E * SR)); TAIL = 5 * SR
    buf = np.zeros((L + TAIL, 2)); send = np.zeros((L + TAIL, 2)); mx = sc['mix']
    def add(y, t, pan, wet):
        i = int(round(t * SR)); y = y[:L + TAIL - i]
        l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
        buf[i:i + len(y), 0] += y * l; buf[i:i + len(y), 1] += y * r
        send[i:i + len(y), 0] += y * l * wet; send[i:i + len(y), 1] += y * r * wet
    for kind, pan, wet in (('xiao', -0.25, 0.55), ('dizi', 0.25, 0.42)):
        if only and kind not in only: continue
        for (p, d, m0, m1, fl) in sc[kind]:
            lv = sc['lvl'][int(p // 6)]
            add(wind(kind, m0, d * E, vel=mx[kind] * (0.75 + 0.3 * lv), m1=m1, flags=fl), p * E - (0.03 if kind == 'xiao' else 0.0), pan, wet)   # 簫起音慢，提早 30 ms 吹才會落在拍點上
    if not only or 'acc' in only:
        for b, c in enumerate(sc['chords']):
            lv = sc['lvl'][b]
            for k, nm in enumerate(CH[c].split()):
                add(pluck(midi(nm), 4 * E + 0.8, vel=mx['pluck'] * ACC[k] * lv, bright=mx['bright'], decay=mx['decay']),
                    (b * 6 + k) * E, (-0.5, 0.5, -0.3, 0.3, 0.5, -0.5)[k], 0.3)
            add(pad([midi(x) for x in PADN[c].split()] + [midi(PADN[c].split()[0]) + 12], 6 * E, vel=mx['pad'] * lv), b * 6 * E, 0, 0.5)
        for (p, k, v) in sc['drums']:
            add(drum(v * mx['drum']) if k == 'd' else woodblock(v * mx['drum']), p * E, 0 if k == 'd' else 0.35, 0.25 if k == 'd' else 0.35)
    if not dry:
        ir = reverb_ir()
        for c in range(2):
            w = fftconvolve(send[:, c], ir[:, c])[:L + TAIL]
            buf[:, c] += 0.22 * w
    out = buf[:L].copy(); out[:TAIL] += buf[L:]       # 尾巴疊回開頭 → 循環無縫
    out = sosfilt(butter(2, 30, 'highpass', fs=SR, output='sos'), np.concatenate([out, out, out]), axis=0)[L:2 * L]
    return out

def limiter(x, ceil=0.84):
    """簡單預視限幅：算出平滑的增益曲線（循環處理，不破壞接點）"""
    pk = np.abs(x).max(1); L = len(pk); w = int(0.005 * SR)
    p3 = np.concatenate([pk[-w * 4:], pk, pk[:w * 4]])
    from scipy.ndimage import maximum_filter1d, uniform_filter1d
    m = uniform_filter1d(maximum_filter1d(p3, 2 * w + 1), w)[w * 4:w * 4 + L]
    g = np.minimum(1.0, ceil / np.maximum(m, 1e-9))
    return x * g[:, None]

def lufs(x):
    """ITU-R BS.1770 整體響度（K 加權＋閘門），自己算"""
    from scipy.signal import lfilter
    b1 = [1.53512485958697, -2.69169618940638, 1.19839281085285]; a1 = [1.0, -1.69065929318241, 0.73248077421585]
    b2 = [1.0, -2.0, 1.0]; a2 = [1.0, -1.99004745483398, 0.99007225036621]
    # 以上係數是 48 kHz 的；44.1 kHz 下誤差約 0.1 dB，最後再用 ffmpeg 複核
    y = lfilter(b2, a2, lfilter(b1, a1, x, axis=0), axis=0)
    bl = int(0.4 * SR); st = int(0.1 * SR)
    z = np.array([(y[i:i + bl] ** 2).mean(0).sum() for i in range(0, len(y) - bl, st)])
    l = -0.691 + 10 * np.log10(z + 1e-12); z1 = z[l > -70]
    rel = -0.691 + 10 * np.log10(z1.mean()) - 10
    return -0.691 + 10 * np.log10(z[l > max(rel, -70)].mean())

def write_wav(path, x):
    import wave
    d = (np.clip(x, -1, 1) * 32767).astype('<i2')
    with wave.open(path, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(d.tobytes())

def write_midi(path, sc):
    TPQ = 480; ev_tracks = []
    def vlq(v):
        b = [v & 0x7F]; v >>= 7
        while v: b.append((v & 0x7F) | 0x80); v >>= 7
        return bytes(reversed(b))
    def track(events, name, prog=None, ch=0):
        events = sorted(events, key=lambda e: (e[0], e[1][0] & 0xF0 != 0x80))
        d = b'\x00\xff\x03' + vlq(len(name)) + name.encode()
        if prog is not None: d += b'\x00' + bytes([0xC0 | ch, prog])
        t0 = 0
        for t, msg in events: d += vlq(t - t0) + bytes(msg); t0 = t
        d += b'\x00\xff\x2f\x00'
        return b'MTrk' + struct.pack('>I', len(d)) + d
    us = int(round(sc['E'] * 2 * 1e6)); e8 = TPQ // 2
    meta = b'\x00\xff\x51\x03' + struct.pack('>I', us)[1:] + b'\x00\xff\x58\x04\x06\x03\x24\x08' + b'\x00\xff\x2f\x00'
    trks = [b'MTrk' + struct.pack('>I', len(meta)) + meta]
    for ch, (kind, prog) in enumerate((('dizi', 77), ('xiao', 77))):     # GM 78 Shakuhachi（最接近）
        ev = []
        for (p, d, m0, m1, fl) in sc[kind]:
            m = m1 if (m1 is not None and False) else m0
            ev += [(int(p * e8), (0x90 | ch, m, 90)), (int((p + d) * e8) - 10, (0x80 | ch, m, 0))]
        trks.append(track(ev, kind, prog, ch))
    ev = []
    for b, c in enumerate(sc['chords']):
        for k, nm in enumerate(CH[c].split()):
            ev += [((b * 6 + k) * e8, (0x92, midi(nm), int(40 + 60 * ACC[k]))), ((b * 6 + k + 1) * e8 - 10, (0x82, midi(nm), 0))]
    trks.append(track(ev, 'guzheng', 107, 2))                             # GM 108 Koto
    ev = []
    for (p, k, v) in sc['drums']:
        n = 41 if k == 'd' else 76
        ev += [(int(p * e8), (0x99, n, int(40 + 80 * min(v, 1)))), (int(p * e8) + 60, (0x89, n, 0))]
    trks.append(track(ev, 'drums', None, 9))
    with open(path, 'wb') as f:
        f.write(b'MThd' + struct.pack('>IHHH', 6, 1, len(trks), TPQ) + b''.join(trks))

def main():
    for sc, fn in ((score_A(), 'bgm_A_xiao'), (score_B(), 'bgm_B_dizi')):
        x = render(sc)
        for _ in range(4):                                # 調到 −16 LUFS，峰值壓在 −1.5 dBFS 以下
            x *= 10 ** ((-16.0 - lufs(np.concatenate([x, x]))) / 20)
            x = limiter(x)
        write_wav(os.path.join(HERE, fn + '.wav'), x)
        js = dict(version=sc['name'], eighth_sec=sc['E'], bars=sc['nb'], meter='6/8', scale='G 宮五聲 G A B D E（中心音 D）',
                  loop_sec=len(x) / SR, chords=sc['chords'],
                  notes={k: [dict(start_eighth=p, dur_eighth=d, midi=m0, slide_to=m1, flags=fl) for (p, d, m0, m1, fl) in sc[k]] for k in ('xiao', 'dizi')},
                  accompaniment={c: CH[c] for c in CH}, drums=[dict(start_eighth=p, kind='drum' if k == 'd' else 'woodblock', vel=v) for p, k, v in sc['drums']])
        json.dump(js, open(os.path.join(HERE, 'score_%s.json' % sc['name']), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        write_midi(os.path.join(HERE, 'score_%s.mid' % sc['name']), sc)
        print(fn, '%.2f s' % (len(x) / SR), 'peak %.2f dBFS' % (20 * np.log10(np.abs(x).max())), 'LUFS %.2f' % lufs(np.concatenate([x, x])))

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); main()
