# -*- coding: utf-8 -*-
"""《手出法隨》配樂試聽版 v2 —— 簫為主、陶笛配角、古箏（Karplus-Strong）陪襯；沒有笛、沒有鼓、沒有長音墊底。
用法：python make_bgm_v2.py   （在 v2/ 產生 bgm_v2a.wav、bgm_v2b.wav、score_v2*.json、score_v2*.mid、stems_v2*.npz 的替代：stems 由 check_v2.py 重算）
  v2a：第二段錄音（滑音循環）當成墊在主旋律後方的小聲層（陶笛），全曲同一個拍速，循環伸縮成 3:2。
  v2b：先完整演奏第一段主題（簫），再進入用第二段錄音原速（1.311 s 一循環）寫的小聲段落，再循環。
簫的合成、殘響、限幅、響度計算沿用上一層的 make_bgm.py。"""
import os, sys, json, struct
import numpy as np
from scipy.signal import lfilter, butter, sosfilt, fftconvolve
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import make_bgm as M
SR = M.SR; midi = M.midi; hz = M.hz
E1 = 0.351                 # 第一段錄音：八分音符（量到平均 351.1 ms）
CYC2 = 1.311               # 第二段錄音：滑音一個循環（量到平均 1.31 s）
SCALE = [m for m in range(36, 100) if m % 12 in M.SCALE_PC]
def lower(m): return max(s for s in SCALE if s < m)

# ---------------- 古箏：Karplus-Strong 撥弦 ----------------
_ks_n = [0]
def guzheng(m, dur, vel=1.0, flags='', bright=1.0):
    """延遲線＋迴路低通（Karplus-Strong），再用可變速讀取做按音滑音（b）與吟（v）。"""
    _ks_n[0] += 1; r = np.random.default_rng(1000 + _ks_n[0])
    n = int((min(dur, 4.0) + 0.25) * SR); t = np.arange(n) / SR
    pitch = np.full(n, float(m))
    if 'b' in flags:                                   # 上滑音：撥在低一個弦音上，再按弦滑上來
        d = m - lower(m); pitch -= d * (1 - np.clip((t - 0.04) / 0.11, 0, 1) ** 0.8)
    if 'v' in flags:                                   # 吟（按弦顫音）
        pitch += 0.22 * np.clip((t - 0.15) / 0.2, 0, 1) * np.sin(2 * np.pi * 5.5 * t)
    f = hz(pitch); fmin = f.min() * 0.995
    N = int(SR / fmin - 0.5); floop = SR / (N + 0.5)
    rate = f / floop; idx = np.cumsum(rate); ns = int(idx[-1]) + 4
    x = np.zeros(ns); ex = r.uniform(-1, 1, N)
    ex = lfilter([1 - 0.35 / bright], [1, -0.35 / bright], ex) if bright < 3 else ex   # 撥弦力道／亮度
    pp = max(1, int(N / 7)); ex = ex - np.concatenate([np.zeros(pp), ex[:-pp]]) * 0.9   # 撥弦位置靠近琴碼 → 偏亮、帶鼻音
    x[:N] = ex
    T60 = 3.2 * (196.0 / hz(m)) ** 0.45               # 低音弦響得久、高音弦短
    g = 10 ** (-3.0 / (floop * T60))
    a = np.zeros(N + 2); a[0] = 1; a[N] = -0.5 * g; a[N + 1] = -0.5 * g
    y = lfilter([1.0], a, x)
    out = np.interp(idx, np.arange(ns), y)
    out += 0.5 * np.abs(out).max() * np.exp(-t / 0.0025) * sosfilt(butter(2, 2500, 'highpass', fs=SR, output='sos'), r.standard_normal(n))  # 義甲碰弦
    out = sosfilt(butter(1, 90, 'highpass', fs=SR, output='sos'), out)
    nr = int(0.2 * SR); out[-nr:] *= np.linspace(1, 0, nr)
    return out / (np.abs(out).max() + 1e-9) * vel * 0.70

# ---------------- 陶笛 ----------------
def ocarina(m0, dur, vel=1.0, m1=None, flags=''):
    """接近純音：基音＋很少的二、三次泛音；起音有「噗」的吐音與氣聲；吹氣大小會讓音高微微浮動。"""
    r = M.rng; stac = 's' in flags
    hold = dur * (0.7 if stac else 1.0); n = int((hold + 0.08) * SR); t = np.arange(n) / SR
    pitch = np.full(n, float(m0))
    if m1 is not None:
        pitch = m0 + (m1 - m0) * np.clip(t / (dur * 0.72), 0, 1) ** 1.25
    e = M.env_adsr(n, 0.035, 0.09, sus=0.85, d=0.10)
    vib = np.clip((t - 0.3) / 0.3, 0, 1) * (0 if stac else 1); ph0 = r.uniform(0, 6.28)
    e = e * (1 + 0.08 * vib * np.sin(2 * np.pi * 5.0 * t + ph0))
    pitch += 0.10 * vib * np.sin(2 * np.pi * 5.0 * t + ph0) - 0.25 * np.exp(-t / 0.03) + 0.12 * (e - 0.85)   # 氣壓 → 音高
    f = hz(pitch); ph = 2 * np.pi * np.cumsum(f) / SR
    y = np.sin(ph) + 0.055 * e * np.sin(2 * ph + 0.4) + 0.028 * e * np.sin(3 * ph + 1.0)
    nz = r.standard_normal(n); fc = float(np.median(f))
    y += 0.05 * M.bp(nz, fc * 0.8, fc * 2.5) * 3                              # 氣聲（窄、靠近基音）
    y += 0.30 * np.exp(-t / 0.012) * M.bp(nz, fc * 0.6, fc * 3.0) * 3         # 「噗」
    return y * e * vel * 0.30

# ---------------- 樂譜 ----------------
CH = {'D': 'D3 A3 D4 E4 D4 A3', 'G': 'G2 G3 B3 D4 B3 G3', 'Em': 'E3 B3 E4 G4 E4 B3', 'A': 'A2 A3 B3 E4 B3 A3',
      'M': 'D4 G4 A4 D5 G4 E4'}                                               # M＝直接彈動機
ACC = [1.0, 0.55, 0.65, 0.85, 0.55, 0.6]
MOTIF = 'D4:1 G4:1 A4:1 D5:1 G4:1 E4:1'
THEME = [MOTIF, 'D4:6', 'E4:1 A4:1 B4:1 E5:1 B4:1 A4:1', 'G4:6', MOTIF, 'D5:3 B4:3', 'A4:1 G4:1 E4:1 G4:3', 'D4:6']
THEME_CH = ['D', 'G', 'Em', 'G', 'D', 'G', 'Em', 'D']

def build(which):
    ev = []                                            # (聲部, 開始秒, 長度秒, m0, m1, 旗標, 力度, 開始格, 長度格)
    def put(part, bars, unit=E1, t0=0.0, p0=0, vel=1.0):
        for (p, d, m0, m1, fl) in M.parse(bars):
            ev.append((part, t0 + p * unit, d * unit, m0, m1, fl, vel, p0 + p, d))
    def gz_bar(b, c, lv, unit=E1, t0=0.0, p0=0, part='gz'):
        for k, nm in enumerate(CH[c].split()):
            fl = ''
            if k == 3 and c != 'M' and b % 2 == 0: fl = 'b'            # 每兩小節在最高那顆加上滑音
            if k == 5 and b % 4 == 3: fl = 'v'
            ev.append((part, t0 + ((b - 1) * 6 + k) * unit, 5 * unit, midi(nm), None, fl, ACC[k] * lv, p0 + (b - 1) * 6 + k, 1))
        if c == 'M': ev.append((part, t0 + (b - 1) * 6 * unit, 6 * unit, midi('D3'), None, '', 0.8 * lv, p0 + (b - 1) * 6, 6))
    def gliss(t_end, lo='D3', hi='D5', secs=0.62, vel=0.42, pos=0, part='gz'):   # 刮奏：由低到高掃過一排五聲弦
        ms = [s for s in SCALE if midi(lo) <= s <= midi(hi)]
        for i, m in enumerate(ms):
            ev.append((part, t_end - secs + secs * i / len(ms), 1.5, m, None, '', vel * (0.5 + 0.5 * i / len(ms)), pos, 0))
    if which == 'a':
        nb = 32
        chords = ['M', 'M'] + THEME_CH + ['D', 'D', 'Em', 'Em', 'G', 'Em', 'G', 'D'] + THEME_CH + ['D', 'G', 'D', 'D'] + ['M', 'M']
        mid = ['D4:2 E4:1 G4:3', 'A4:1 G4:1 A4:1 B4:3', 'E4:1 A4:1 B4:1 E5:1 B4:1 A4:1', 'B4:3 A4:3',
               'G4:2 A4:1 B4:2 D5:1', 'E5:3 D5:2 B4:1', 'A4:2 G4:1 E4:2 G4:1', 'D4:6']
        xi = [(3 + i, s) for i, s in enumerate(THEME)] + [(11 + i, s) for i, s in enumerate(mid)] + [(19 + i, s) for i, s in enumerate(THEME)] \
            + [(27, MOTIF), (28, 'D5:3 A4:3'), (29, MOTIF), (30, 'D4:6')]
        put('xiao', xi)
        lv = [0.7, 0.7] + [0.75] * 8 + [0.85] * 8 + [0.9] * 8 + [0.8, 0.75, 0.7, 0.7, 0.65, 0.65]
        for b, c in enumerate(chords, 1): gz_bar(b, c, lv[b - 1])
        for b in (3, 11, 19, 27): gliss((b - 1) * 6 * E1, pos=(b - 1) * 6)
        # 第二段錄音的滑音循環：陶笛、小聲。每 4 個八分音符一循環（1.404 s）→ 兩小節裡剛好 3 個循環（3:2）
        for c in range(36):                                 # 第 7 小節起到第 30 小節尾
            p = 36 + c * 4; v = 0.28 * (0.85 + 0.15 * np.sin(c / 36 * np.pi))
            ev.append(('layer', p * E1, 3 * E1, midi('A4'), midi('A5'), '', v, p, 3))
            ev.append(('layer', (p + 3) * E1, 1 * E1, midi('D5'), None, '', v, p + 3, 1))
        total = nb * 6 * E1; tempo = [(0, E1)]
    else:
        chords = ['M', 'M'] + THEME_CH + ['D', 'G', 'Em', 'G', 'G', 'Em', 'G', 'D'] + THEME_CH
        nb = len(chords)                                    # 26 小節
        xi = [(3 + i, s) for i, s in enumerate(THEME)] + [(19 + i, s) for i, s in enumerate(THEME)] + \
            [(11, 'D4:2 E4:1 G4:3'), (12, 'A4:6'), (13, 'E4:1 A4:1 B4:1 E5:1 B4:1 A4:1'), (14, 'B4:6'),
             (15, 'G4:2 A4:1 B4:2 D5:1'), (16, 'G4:6'), (17, 'A4:2 G4:1 E4:2 G4:1'), (18, 'D4:6')]
        put('xiao', xi)
        oc = [(12, 'r:1 A4:1 B4:1 D5:3'), (14, 'r:1 B4:1 D5:1 E5:3'), (16, 'E5:2 D5:1 B4:3'), (18, 'A4:1s D5:1s E5:1s A5:1s D5:1s B4:1s'),
              (20, 'r:2 A4:1 B4:1 D5:2'), (22, 'r:3 B4:1 D5:2'), (24, 'r:3 E5:3'), (26, 'r:2 A4:4')]
        put('oca', oc, vel=0.40)
        lv = [0.7, 0.7] + [0.75] * 8 + [0.85] * 8 + [0.9] * 8
        for b, c in enumerate(chords, 1): gz_bar(b, c, lv[b - 1])
        for b in (3, 11, 19): gliss((b - 1) * 6 * E1, pos=(b - 1) * 6)
        # 第二段：原速 1.311 s 一循環（6 格，每格 0.2185 s），整段小聲
        T0 = nb * 6 * E1; P0 = nb * 6; U = CYC2 / 6; NC = 10
        sec = [(c + 1, 'A4>A5:4 D5:2') for c in range(8)] + [(9, 'A4:6')]
        put('layer', sec, unit=U, t0=T0, p0=P0, vel=0.27)
        for c in range(NC):
            base = [('D3', 0, 0.5), ('A3', 2, 0.3), ('D4', 4, 0.35)] if c < 8 else [('D3', 0, 0.45), ('A3', 3, 0.3)]
            for nm, k, v in base:
                ev.append(('gz_layer', T0 + (c * 6 + k) * U, 1.2, midi(nm), None, 'v' if k == 4 else '', v, P0 + c * 6 + k, 2))
            if c in (0, 4):                                 # 刮奏跟著滑音一起上去
                gliss(T0 + (c * 6 + 4) * U * 0.72 + c * 6 * U * 0.28, lo='A3', hi='A5', secs=0.6, vel=0.2, pos=P0 + c * 6, part='gz_layer')
        total = T0 + NC * CYC2; tempo = [(0, E1), (P0, U)]
    return dict(name='v2' + which, events=ev, total=total, tempo=tempo, chords=chords, bars=nb)

PAN = dict(xiao=(-0.12, 0.55), oca=(0.3, 0.5), layer=(0.35, 0.6), gz=(0.0, 0.3), gz_layer=(0.0, 0.35))
SHIFT = dict(xiao=-0.03, oca=-0.012, layer=-0.012)         # 起音慢的樂器提早一點吹，換音才會落在拍點
def render(sc, parts=None, dry=False):
    L = int(round(sc['total'] * SR)); TAIL = 6 * SR
    buf = np.zeros((L + TAIL, 2)); send = np.zeros((L + TAIL, 2))
    for i, (part, t, d, m0, m1, fl, vel, p, dp) in enumerate(sc['events']):
        if parts and part not in parts: continue
        if part == 'xiao': y = M.wind('xiao', m0, d, vel=1.3 * vel, m1=m1, flags=fl)
        elif part in ('oca', 'layer'): y = ocarina(m0, d, vel=vel, m1=m1, flags=fl)
        else: y = guzheng(m0, d, vel=vel, flags=fl)
        pan, wet = PAN[part]
        if part.startswith('gz'): pan = float(np.clip((m0 - 62) / 30, -0.6, 0.6))      # 古箏：低音弦在左、高音弦在右
        k = int(round((t + SHIFT.get(part, 0)) * SR)) % L; y = y[:L + TAIL - k]
        l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
        buf[k:k + len(y), 0] += y * l; buf[k:k + len(y), 1] += y * r
        send[k:k + len(y), 0] += y * l * wet; send[k:k + len(y), 1] += y * r * wet
    if not dry:
        ir = M.reverb_ir()
        for c in range(2): buf[:, c] += 0.22 * fftconvolve(send[:, c], ir[:, c])[:L + TAIL]
    out = buf[:L].copy(); out[:TAIL] += buf[L:]            # 尾巴疊回開頭 → 循環無縫
    return sosfilt(butter(2, 30, 'highpass', fs=SR, output='sos'), np.concatenate([out, out, out]), axis=0)[L:2 * L]

def write_midi(path, sc):
    TPQ = 480; e8 = 240
    def vlq(v):
        b = [v & 0x7F]; v >>= 7
        while v: b.append((v & 0x7F) | 0x80); v >>= 7
        return bytes(reversed(b))
    def trk(events, name=None, prog=None, ch=0):
        events = sorted(events, key=lambda e: (e[0], len(e[1]) == 3 and (e[1][0] & 0xF0) != 0x80)); d = b''
        if name: d += b'\x00\xff\x03' + vlq(len(name)) + name.encode()
        if prog is not None: d += b'\x00' + bytes([0xC0 | ch, prog])
        t0 = 0
        for t, msg in events: d += vlq(t - t0) + bytes(msg); t0 = t
        d += b'\x00\xff\x2f\x00'; return b'MTrk' + struct.pack('>I', len(d)) + d
    meta = [(int(p * e8), b'\xff\x51\x03' + struct.pack('>I', int(round(u * 2e6)))[1:]) for p, u in sc['tempo']] + [(0, b'\xff\x58\x04\x06\x03\x24\x08')]
    trks = [trk(meta)]
    for ch, (parts, prog, nm) in enumerate(((('xiao',), 77, 'xiao'), (('oca', 'layer'), 79, 'ocarina'), (('gz', 'gz_layer'), 107, 'guzheng'))):
        evs = []
        for (part, t, d, m0, m1, fl, vel, p, dp) in sc['events']:
            if part in parts:
                v = int(np.clip(40 + 80 * vel, 20, 120)); a = int(round(p * e8)); z = a + max(60, int(round(max(dp, 0.25) * e8)) - 10)
                evs += [(a, (0x90 | ch, m0, v)), (z, (0x80 | ch, m0, 0))]
        trks.append(trk(evs, nm, prog, ch))
    open(path, 'wb').write(b'MThd' + struct.pack('>IHHH', 6, 1, len(trks), TPQ) + b''.join(trks))

def main():
    for which in 'ab':
        M.rng = np.random.default_rng(2026121800 + ord(which)); _ks_n[0] = 0
        sc = build(which); x = render(sc)
        for _ in range(4):
            x *= 10 ** ((-16.0 - M.lufs(np.concatenate([x, x]))) / 20); x = M.limiter(x)
        fn = 'bgm_' + sc['name']; M.write_wav(os.path.join(HERE, fn + '.wav'), x)
        part_zh = dict(xiao='簫', oca='陶笛（對答）', layer='陶笛（第二段錄音的滑音循環，小聲）', gz='古箏', gz_layer='古箏（第二段的小聲陪襯）')
        js = dict(version=sc['name'], scale='G 宮五聲 G A B D E（中心音 D）', loop_sec=len(x) / SR, bars_main=sc['bars'], chords=sc['chords'],
                  tempo=[dict(from_unit=p, unit_sec=u) for p, u in sc['tempo']],
                  notes=[dict(part=part_zh[pt], start_sec=round(t, 4), dur_sec=round(d, 4), start_unit=p, dur_unit=dp, midi=m0, slide_to=m1, flags=fl, vel=round(float(v), 3))
                         for (pt, t, d, m0, m1, fl, v, p, dp) in sorted(sc['events'], key=lambda e: e[1])])
        json.dump(js, open(os.path.join(HERE, 'score_%s.json' % sc['name']), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
        write_midi(os.path.join(HERE, 'score_%s.mid' % sc['name']), sc)
        print(fn, '%.2f s' % (len(x) / SR), 'peak %.2f dBFS' % (20 * np.log10(np.abs(x).max())), 'LUFS %.2f' % M.lufs(np.concatenate([x, x])))

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); main()
