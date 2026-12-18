# -*- coding: utf-8 -*-
"""《手出法隨》配樂 v3 —— 平常曲（＝v2a 的音符，重做乾淨的音色）＋戰鬥曲（低八度、戰鼓）＋切換示範。
用法：python make_v3.py   → bgm_calm.wav、bgm_battle.wav、demo_crossfade.wav、score_*.json／.mid、checks_v3.json
純 numpy＋scipy 合成，沒有外部音色。音符沿用 v2/make_bgm_v2.py（平常曲）與 v2/make_battle.py（戰鬥曲）的樂譜函式。
v3 改的是聲音：氣聲降低並限制在 3.5 kHz 以下、古箏改成精確調音的 Karplus-Strong、起音淡入、殘響變暗、總輸出低通。"""
import os, sys, json, subprocess, wave
import numpy as np
from scipy.signal import lfilter, butter, sosfilt, fftconvolve, resample_poly
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'v2'))
import make_bgm_v2 as V
import make_battle as B
M = V.M; SR = M.SR; midi = M.midi; hz = M.hz
RNG = [np.random.default_rng(3)]
def rng(): return RNG[0]
def lp(x, fc, order=2, sr=SR): return sosfilt(butter(order, fc, 'lowpass', fs=sr, output='sos'), x)
def hp(x, fc, order=2, sr=SR): return sosfilt(butter(order, fc, 'highpass', fs=sr, output='sos'), x)
def band(x, lo, hi, order=3): return sosfilt(butter(order, [lo, max(hi, lo * 1.3)], 'bandpass', fs=SR, output='sos'), x)
NOISE_TOP = 3500.0           # 氣聲、吐音雜訊的上限頻率

# ---------------- 簫 ----------------
def xiao(m0, dur, vel=1.0, m1=None, flags='', att=0.085, chiff=1.0, rich=False, breath=1.0):
    r = rng(); stac = 's' in flags; tail = 0.12; hold = dur * (0.62 if stac else 1.0)
    n = int((hold + tail) * SR); t = np.arange(n) / SR; pitch = np.full(n, float(m0))
    if m1 is not None: pitch = m0 + (m1 - m0) * np.clip(t / (dur * 0.72), 0, 1) ** 1.25
    pitch -= 0.20 * np.exp(-t / 0.05)                                  # 起音由低滑進（比 v2 淺）
    vib = np.clip((t - 0.35) / 0.3, 0, 1) * (0 if stac else 1); ph0 = r.uniform(0, 6.28)
    pitch += 0.18 * vib * np.sin(2 * np.pi * 4.7 * t + ph0)
    g = np.arange(0, n / SR + 0.5, 0.25); pitch += np.interp(t, g, r.standard_normal(len(g)) * 0.025)   # 很慢的音高飄移（不再用逐樣本的隨機漫步）
    f = hz(pitch); ph = 2 * np.pi * np.cumsum(f) / SR
    e = M.env_adsr(n, att, 0.14 + tail * 0.6, sus=0.82, d=0.12)
    e = e * (1 + 0.07 * vib * np.sin(2 * np.pi * 4.7 * t + ph0 + 1.2)) * (1 + 0.08 * np.sin(2 * np.pi * 0.6 * t + ph0))
    harm = [1.0, 0.60, 0.42, 0.26, 0.15, 0.08, 0.04] if rich else [1.0, 0.34, 0.16, 0.055, 0.025]   # rich：低八度時多給泛音，小喇叭才聽得到
    y = np.zeros(n)
    for k, a in enumerate(harm, 1): y += a * e ** (1 + 0.35 * (k - 1)) * np.sin(k * ph + 0.3 * k)
    nz = r.standard_normal(n); fc = float(np.median(f)); lo = max(300.0, fc * 1.5)
    y += 0.075 * breath * e * band(nz, lo, NOISE_TOP)                   # 氣聲：v2 是 0.255、上限到 6×基頻
    y += 0.10 * chiff * np.exp(-t / 0.018) * band(nz, lo, NOISE_TOP)    # 起音氣衝：v2 是 0.30
    return y * e * vel * 0.30

# ---------------- 陶笛 ----------------
def ocarina(m0, dur, vel=1.0, m1=None, flags=''):
    r = rng(); stac = 's' in flags; hold = dur * (0.7 if stac else 1.0); n = int((hold + 0.09) * SR); t = np.arange(n) / SR
    pitch = np.full(n, float(m0))
    if m1 is not None: pitch = m0 + (m1 - m0) * np.clip(t / (dur * 0.72), 0, 1) ** 1.25
    e = M.env_adsr(n, 0.045, 0.10, sus=0.85, d=0.10)
    vib = np.clip((t - 0.3) / 0.3, 0, 1) * (0 if stac else 1); ph0 = r.uniform(0, 6.28)
    e = e * (1 + 0.06 * vib * np.sin(2 * np.pi * 5.0 * t + ph0))
    pitch += 0.05 * vib * np.sin(2 * np.pi * 5.0 * t + ph0) - 0.10 * np.exp(-t / 0.03)   # 音高浮動比 v2 小，避免跟簫打架
    f = hz(pitch); ph = 2 * np.pi * np.cumsum(f) / SR
    y = np.sin(ph) + 0.055 * e * np.sin(2 * ph + 0.4) + 0.028 * e * np.sin(3 * ph + 1.0)
    nz = r.standard_normal(n); fc = float(np.median(f))
    y += 0.035 * band(nz, fc * 0.8, min(fc * 2.5, NOISE_TOP))            # 氣聲：v2 是 0.15
    y += 0.10 * np.exp(-t / 0.015) * band(nz, fc * 0.6, min(fc * 3.0, NOISE_TOP))   # 「噗」：v2 是 0.90
    return y * e * vel * 0.30

# ---------------- 古箏：Karplus-Strong，用全通濾波器補小數延遲 → 音準精確，不必重新取樣 ----------------
def _ks(f, n, sr, bright, r, m):
    D = sr / f; N = int(D - 0.7); d = D - 0.5 - N; C = (1 - d) / (1 + d)
    ex = r.uniform(-1, 1, N); ex = lp(ex, min(3200.0 * bright, sr * 0.4), 1, sr)          # 撥弦的雜訊先低通（v2 幾乎是白雜訊）
    pp = max(1, int(N / 7)); ex = ex - np.concatenate([np.zeros(pp), ex[:-pp]]) * 0.9      # 撥弦位置在弦長 1/7
    x = np.zeros(n); x[:N] = ex[:min(N, n)]
    T60 = 3.2 * (196.0 / hz(m)) ** 0.45; g = 10 ** (-3.0 / (f * T60))
    a = np.zeros(N + 3); a[0] = 1; a[1] = C; a[N] -= 0.5 * g * C; a[N + 1] -= 0.5 * g * (1 + C); a[N + 2] -= 0.5 * g
    return lfilter([1.0, C], a, x)
def guzheng(m, dur, vel=1.0, flags='', bright=1.0):
    r = rng(); n = int((min(dur, 4.0) + 0.25) * SR)
    if 'b' in flags or 'v' in flags:              # 上滑音／吟：在 2 倍取樣率做可變速讀取再降回來 → 鏡像雜訊降到聽不到
        n2 = 2 * n; t2 = np.arange(n2) / (2 * SR); pitch = np.full(n2, float(m))
        if 'b' in flags: pitch -= (m - V.lower(m)) * (1 - np.clip((t2 - 0.04) / 0.11, 0, 1) ** 0.8)
        if 'v' in flags: pitch += 0.22 * np.clip((t2 - 0.15) / 0.2, 0, 1) * np.sin(2 * np.pi * 5.5 * t2)
        f = hz(pitch); fmin = f.min() * 0.995; idx = np.cumsum(f / fmin); ns = int(idx[-1]) + 4
        src = lp(_ks(fmin, ns, 2 * SR, bright, r, m), 7000, 4, 2 * SR)
        out = resample_poly(np.interp(idx, np.arange(ns), src), 1, 2)[:n]
    else:
        out = _ks(float(hz(m)), n, SR, bright, r, m)
    t = np.arange(n) / SR
    out += 0.12 * np.abs(out).max() * np.exp(-t / 0.002) * band(r.standard_normal(n), 1500, 5000, 2)   # 義甲碰弦：v2 是 0.5、2.5 kHz 以上全開
    out = lp(hp(out, 90, 1), 8000, 2)
    k = int(0.0015 * SR); out[:k] *= np.linspace(0, 1, k)               # 1.5 ms 淡入（v2 第一個樣本直接跳到滿幅）
    nr = int(0.2 * SR); out[-nr:] *= np.linspace(1, 0, nr)
    return out / (np.abs(out).max() + 1e-9) * vel * 0.42

# ---------------- 戰鼓、鼓邊 ----------------
def wardrum(vel=1.0, short=False):
    """大鼓：基音約 64 Hz（敲下去瞬間較高、之後慢慢下滑）＋不成整數倍的鼓面振動＋皮面拍擊聲＋鼓棒瞬態。"""
    r = rng(); n = int((0.7 if short else 1.3) * SR); t = np.arange(n) / SR; k = 0.55 if short else 1.0; y = np.zeros(n)
    glide = (1 + 0.30 * np.exp(-t / 0.035)) * (1 - 0.035 * np.clip(t / 1.0, 0, 1))
    for ratio, a, tau in ((1.0, 1.0, 0.20), (1.59, 0.70, 0.13), (2.14, 0.50, 0.10), (2.30, 0.34, 0.08), (2.92, 0.24, 0.06), (3.60, 0.16, 0.04)):
        y += a * np.exp(-t / (tau * k)) * np.sin(2 * np.pi * np.cumsum(64.0 * ratio * glide) / SR)
    nz = r.standard_normal(n)
    y += 0.85 * np.exp(-t / 0.030) * band(nz, 140, 420, 2) + 0.35 * np.exp(-t / 0.006) * band(nz, 700, 3000, 2)
    y = np.tanh(1.4 * y) / 1.4
    k2 = int(0.0008 * SR); y[:k2] *= np.linspace(0, 1, k2); y[-2000:] *= np.linspace(1, 0, 2000)
    return y * vel * 0.50
def rim(vel=1.0):
    r = rng(); n = int(0.16 * SR); t = np.arange(n) / SR
    y = np.sin(2 * np.pi * 1050 * t) * np.exp(-t / 0.028) + 0.6 * np.sin(2 * np.pi * 1730 * t) * np.exp(-t / 0.018) + 0.35 * np.sin(2 * np.pi * 2850 * t) * np.exp(-t / 0.010)
    y += 0.35 * np.exp(-t / 0.003) * band(r.standard_normal(n), 1800, 4500, 2)
    k2 = int(0.0005 * SR); y[:k2] *= np.linspace(0, 1, k2); y[-400:] *= np.linspace(1, 0, 400)
    return y * vel * 0.13

def reverb_ir(secs=2.6, seed=7):
    r = np.random.default_rng(seed); n = int(secs * SR); t = np.arange(n) / SR
    ir = r.standard_normal((n, 2)) * np.exp(-t / 0.34)[:, None]
    for c in range(2): ir[:, c] = sosfilt(butter(2, [200, 4500], 'bandpass', fs=SR, output='sos'), ir[:, c])   # v2 到 6 kHz
    ir[:int(0.012 * SR)] = 0; nf = int(0.3 * SR); ir[-nf:] *= np.linspace(1, 0, nf)[:, None]                  # 尾巴淡出到 0（v2 是直接截斷）
    return ir / np.sqrt((ir ** 2).sum(0)).max()

# ---------------- 樂譜 ----------------
def score_calm():
    sc = V.build('a'); ev = [(p, t, d, m0, m1, fl, v) for (p, t, d, m0, m1, fl, v, pos, dp) in sc['events']]
    return dict(name='calm', events=ev, total=sc['total'], v2=sc, lufs=-16.0)
DRUM_GAIN = 1.25
def score_battle():
    b = B.build(); U = B.U; ev = []
    for (part, p, d, m0, m1, fl, vel) in b['events']:
        if part.startswith('drum'): continue                      # v2 的低鼓、堂鼓整個換掉
        low = part in ('xiao', 'oca', 'gz_trem') or (part == 'gz' and d == 6)    # 旋律、陶笛、輪指、掃弦降八度；低音弦頑固音型（d==3）留在原八度
        ev.append((part, p * U, d * U, m0 - 12 if low else m0, (m1 - 12) if (m1 and low) else m1, fl, vel * (0.85 if (part == 'gz' and d == 3) else 1.0)))
    lv = [0.7, 0.75, 0.8, 0.85] + [0.9] * 8 + [0.8] * 8 + [1.0] * 16 + [0.85, 0.8, 0.75, 0.7]
    def roll(t0, t1, v0=0.3, v1=0.95):                              # 滾奏：由慢漸快、由弱漸強
        ts = [t0]; iv = 0.30
        while ts[-1] + iv < t1 - 0.05: ts.append(ts[-1] + iv); iv = max(0.072, iv * 0.86)
        for i, tt in enumerate(ts): ev.append(('roll', tt + (t1 - 0.072 - ts[-1]), 0.3, 0, None, '', v0 + (v1 - v0) * (i / max(1, len(ts) - 1)) ** 1.5))
    for bar in range(1, B.NB + 1):
        t0 = (bar - 1) * 8 * U; l = lv[bar - 1]
        D = lambda u, v: ev.append(('wardrum', t0 + u * U, 1.0, 0, None, '', v * l)); R = lambda u, v: ev.append(('rim', t0 + u * U, 0.1, 0, None, '', v * l))
        if bar in (4,): D(0, 0.8); roll(t0 + 1.5 * U, t0 + 8 * U); continue
        if bar in (20, 28, 36): D(0, 1.0); R(2, 0.6); roll(t0 + 4 * U, t0 + 8 * U, 0.4, 0.95); continue
        if bar <= 2: D(0, 0.7); R(3, 0.5); R(6, 0.5)
        elif bar == 3: D(0, 0.8); D(4, 0.55); R(2, 0.6); R(6, 0.6)
        elif 13 <= bar <= 19: D(0, 0.85); D(4, 0.5); R(2, 0.6); R(6, 0.6); R(7, 0.45)
        elif bar >= 37: D(0, 0.8); R(3, 0.55); R(6, 0.55)
        else:
            D(0, 1.0); D(3, 0.65); D(6, 0.75); R(2, 0.65); R(5, 0.65); R(7, 0.5)
            if bar % 4 == 0: D(7, 0.6)
    return dict(name='battle', events=ev, total=B.NB * 8 * U, v2=b, lufs=-15.0)

PAN = dict(xiao=(-0.12, 0.5), oca=(0.3, 0.45), layer=(0.35, 0.5), gz=(0.0, 0.28), gz_layer=(0.0, 0.3), gz_trem=(0.3, 0.28), wardrum=(0.0, 0.22), roll=(0.0, 0.22), rim=(-0.25, 0.25))
def render(sc, parts=None, dry=False, seed=31):
    RNG[0] = np.random.default_rng(seed); battle = sc['name'] == 'battle'
    L = int(round(sc['total'] * SR)); TAIL = 6 * SR; buf = np.zeros((L + TAIL, 2)); send = np.zeros((L + TAIL, 2))
    for (part, t, d, m0, m1, fl, vel) in sc['events']:
        if parts and part not in parts:
            continue
        if part == 'xiao':
            if battle:
                hard = ('a' in fl) or ('s' in fl) or (m1 is not None)
                y = xiao(m0, d, vel=1.3 * vel * (1.12 if 'a' in fl else 1.0), m1=m1, flags=fl, att=0.03 if hard else 0.06, chiff=1.8 if 'a' in fl else 1.2, rich=True)
                if 'r' in fl:
                    tt = np.arange(len(y)) / SR; y = y * (1 + 0.18 * np.clip(tt / 0.4, 0, 1) * np.sin(2 * np.pi * 27 * tt))   # 喉音（v2 深度 0.30）
                t -= 0.0 if hard else 0.02
            else: y = xiao(m0, d, vel=1.3 * vel, m1=m1, flags=fl); t -= 0.03
        elif part in ('oca', 'layer'): y = ocarina(m0, d, vel=vel, m1=m1, flags=fl); t -= 0.015
        elif part == 'gz_trem': y = guzheng(m0, 0.5, vel=vel, bright=1.3)
        elif part in ('gz', 'gz_layer'): y = guzheng(m0, d, vel=vel, flags=fl, bright=1.2 if battle else 1.0)
        elif part == 'wardrum': y = wardrum(vel * DRUM_GAIN)
        elif part == 'roll': y = wardrum(vel * DRUM_GAIN * 0.8, short=True)
        else: y = rim(vel * DRUM_GAIN * 2.2)
        pan, wet = PAN[part]
        if part in ('gz', 'gz_layer'): pan = float(np.clip((m0 - 60) / 30, -0.55, 0.55))
        k = int(round(t * SR)) % L; y = y[:L + TAIL - k]
        l, r_ = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
        buf[k:k + len(y), 0] += y * l; buf[k:k + len(y), 1] += y * r_
        send[k:k + len(y), 0] += y * l * wet; send[k:k + len(y), 1] += y * r_ * wet
    if not dry:
        ir = reverb_ir()
        for c in range(2): buf[:, c] += 0.20 * fftconvolve(send[:, c], ir[:, c])[:L + TAIL]
    out = buf[:L].copy(); out[:TAIL] += buf[L:]                    # 尾巴疊回開頭 → 循環無縫
    o3 = np.concatenate([out, out, out])
    o3 = sosfilt(butter(2, 35, 'highpass', fs=SR, output='sos'), o3, axis=0)       # 去直流與隆隆聲
    o3 = sosfilt(butter(2, 11000, 'lowpass', fs=SR, output='sos'), o3, axis=0)     # 總輸出低通：11 kHz 以上沒有樂音，只有雜訊
    return o3[L:2 * L]

def write_wav(path, x):
    r = np.random.default_rng(5); d = (r.random(x.shape) - r.random(x.shape)) / 32768.0          # 三角形抖動，避免很小聲的尾音出現量化雜訊
    q = np.round(np.clip(x + d, -1, 1) * 32767).astype('<i2')
    with wave.open(path, 'wb') as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(q.tobytes())
def read_wav(path):
    w = wave.open(path); return np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, w.getnchannels()) / 32768.0

ZH = dict(xiao='簫', oca='陶笛', layer='陶笛（第二段錄音的滑音循環，小聲）', gz='古箏', gz_layer='古箏', gz_trem='古箏（輪指）', wardrum='戰鼓', roll='戰鼓（滾奏）', rim='鼓邊')
def master(sc):
    x = render(sc)
    for _ in range(4):
        x *= 10 ** ((sc['lufs'] - M.lufs(np.concatenate([x, x]))) / 20); x = M.limiter(x, ceil=0.78)
    return x

def make_demo(calm, bat, to_battle=2.0, to_calm=3.5, battle_in=None, curve=1.0, write=True):
    N = 50 * SR; t = np.arange(N) / SR
    loop = lambda x, start: x[(int(round(start * SR)) + np.arange(N)) % len(x)]
    p1 = np.clip((t - 15) / to_battle, 0, 1); p2 = np.clip((t - 35) / to_calm, 0, 1)
    # 等功率；curve>1 時「舊的那首」晚一點才開始退（補平新曲還沒到主題時的下凹）
    g_calm = np.where(t < 35, np.cos(p1 ** curve * np.pi / 2), np.sin(p2 * np.pi / 2)); g_bat = np.where(t < 35, np.sin(p1 * np.pi / 2), np.cos(p2 * np.pi / 2))
    edge = np.clip(t / 0.5, 0, 1) * np.clip((50 - t) / 1.5, 0, 1)
    y = (loop(calm, 4.0) * g_calm[:, None] + loop(bat, (battle_in - 15.0) % (len(bat) / SR)) * g_bat[:, None]) * edge[:, None]
    pk = np.abs(y).max()
    if pk > 0.84: y = y * (0.84 / pk)
    return y

def main():
    R = {}; W = {}
    for sc in (score_calm(), score_battle()):
        x = master(sc); fn = 'bgm_' + sc['name']; write_wav(os.path.join(HERE, fn + '.wav'), x); W[sc['name']] = x
        json.dump(dict(version='v3 ' + sc['name'], loop_sec=len(x) / SR, notes=[dict(part=ZH[p], start_sec=round(float(t), 4), dur_sec=round(float(d), 4), midi=(m0 or None), slide_to=m1, flags=fl, vel=round(float(v), 3))
                  for (p, t, d, m0, m1, fl, v) in sorted(sc['events'], key=lambda e: e[1])]), open(os.path.join(HERE, 'score_%s.json' % sc['name']), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
        print(fn, '%.3f s' % (len(x) / SR), 'peak %.2f dBFS' % (20 * np.log10(np.abs(x).max())))
    V.write_midi(os.path.join(HERE, 'score_calm.mid'), score_calm()['v2'])
    # 戰鬥曲 MIDI：用 v2 的寫法，但音高與鼓換成 v3 的
    U = B.U; sb = score_battle(); evm = []
    for (p, t, d, m0, m1, fl, v) in sb['events']:
        evm.append(({'wardrum': 'drum_lo', 'roll': 'drum_lo', 'rim': 'drum_tang'}.get(p, p), t / U, d / U, m0, m1, fl, v))
    B.write_midi(os.path.join(HERE, 'score_battle.mid'), dict(events=evm))
    return W

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); main()
