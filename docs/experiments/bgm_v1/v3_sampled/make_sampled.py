# -*- coding: utf-8 -*-
"""《手出法隨》配樂 v3 取樣版 —— 樂譜跟 ../v3 完全一樣，聲音改用真樂器取樣（全部 CC0，見 README 的來源表）。
用法：先 python fetch_samples.py（下載取樣到 samples/），再 python make_sampled.py
      → bgm_calm.wav、bgm_battle.wav、demo_crossfade.wav、checks_sampled.json
純 Python 取樣播放器（numpy＋scipy）：依音高重新取樣（滑音、顫音、按音都是改讀取速度）、力度分層、包絡、共同殘響。
音色（都是替代品或近親，詳見 README）：簫＝長笛低音區（戰鬥曲再降一個八度讀取）、陶笛＝陶笛、古箏＝越南箏 Đàn Tranh、戰鼓＝大鼓＋筒鼓、鼓邊＝筒鼓鼓框。"""
import os, sys, json, glob, re, subprocess
import numpy as np
from scipy.io import wavfile
from scipy.signal import stft, istft, resample_poly, butter, sosfilt, fftconvolve
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'v3'))
import make_v3 as N
M = N.M; B = N.B; SR = N.SR; hz = M.hz; SMP = os.path.join(HERE, 'samples')
PC = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}
RNG = [np.random.default_rng(1)]
def name2midi(s):
    m = re.search(r'(?<![A-Za-z])([A-Ga-g])(#?)(\d)(?!\d)', s); return 12 * (int(m.group(3)) + 1) + PC[m.group(1).upper()] + (1 if m.group(2) else 0)
def measure_f0(x, nominal):
    n = min(len(x), 16384 if len(x) > 30000 else 6000); s = x[:n] * np.hanning(n); a = np.fft.irfft(np.abs(np.fft.rfft(s, 2 * n)) ** 2)[:n]
    k0 = SR / hz(nominal); lo, hi = int(k0 * 0.955), int(k0 * 1.045) + 2; k = lo + int(np.argmax(a[lo:hi]))      # 只在標稱音高 ±80 音分內找
    y0, y1, y2 = a[k - 1], a[k], a[k + 1]; k += 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2 + 1e-12)
    c = 1200 * np.log2((SR / k) / hz(nominal)); return nominal + (c / 100 if abs(c) < 70 else 0.0)
def denoise(x, tail, strength=1.6):
    """頻譜閘：用錄音最後（音已經收掉）的那一小段當底噪樣本，每個頻率扣掉底噪。只處理錄音的環境底噪，吹氣聲是樂器本身的聲音，不會被拿掉。"""
    f, t, Z = stft(x, SR, nperseg=2048, noverlap=1536); mag = np.abs(Z)
    prof = np.median(np.abs(stft(tail, SR, nperseg=2048, noverlap=1536)[2]), axis=1, keepdims=True)
    g = np.clip(1 - strength * prof / (mag + 1e-12), 0.1, 1.0)
    return istft(Z * g, SR, nperseg=2048, noverlap=1536)[1][:len(x)]
NOISE_LOG = {}
def load(sub, pattern='*.wav', octave_fix=12, pitched=True, maxlen=5.0, dn=False, norm='rms', skip=(), lowpass=None, f0_at=0.12, highpass=60, nominal=False):
    out = []
    for p in sorted(glob.glob(os.path.join(SMP, sub, pattern))):
        b = os.path.basename(p)
        if any(s in b for s in skip): continue
        sr, x = wavfile.read(p); assert sr == SR; x = x.astype(float) / 32768
        pk = np.abs(x).max(); st = max(0, int(np.argmax(np.abs(x) > pk * 0.03)) - int(0.004 * SR))
        tail = x[-int(0.2 * SR):]; tdb = 20 * np.log10(np.sqrt((tail ** 2).mean()) / pk + 1e-9)
        if dn:
            if tdb < -45: x = denoise(x, tail); NOISE_LOG.setdefault(sub, []).append([b, round(float(tdb), 1), '已降噪'])
            else: NOISE_LOG.setdefault(sub, []).append([b, round(float(tdb), 1), '尾端不夠安靜，沒有底噪樣本，未降噪'])
        x = x[st:st + int(maxlen * SR)]
        if lowpass: x = sosfilt(butter(4, lowpass, 'lowpass', fs=SR, output='sos'), x)
        x = sosfilt(butter(2, highpass, 'highpass', fs=SR, output='sos'), x) if pitched else x
        k = int(0.002 * SR); x[:k] *= np.linspace(0, 1, k)
        m = None
        if pitched:
            nom = name2midi(b) + octave_fix; m = float(nom) if nominal else measure_f0(x[int(f0_at * SR):], nom)
        ref = np.sqrt((x[int(0.15 * SR):int(1.0 * SR)] ** 2).mean()) if norm == 'rms' else np.abs(x).max()
        lay = re.search(r'_(pp|mp|mf|ff|f)\d?[_.]|_(v\d)', b); lay = (lay.group(1) or lay.group(2)) if lay else ''
        ev = np.sqrt(np.convolve(x[:int(0.6 * SR)] ** 2, np.ones(441) / 441, 'same')); att = float(np.argmax(ev > 0.5 * np.percentile(ev, 90)) / SR)   # 這顆取樣吹到一半音量要多久
        out.append(dict(att=att, m=m, x=x / (ref + 1e-9), x2=resample_poly(x / (ref + 1e-9), 2, 1) if pitched else None, layer=lay, name=b))
    return out
BANK = {}
def banks():
    if BANK: return BANK
    BANK['flute'] = load('flute_sus', '*_v3_1.wav', dn=True, skip=('C3_v3', 'E3_v3'), lowpass=6000) + load('flute_sus', '*C5_v2_1.wav', dn=True, lowpass=6000) + load('flute_sus', '*E5_v2_1.wav', dn=True, lowpass=6000)   # C4、E4 兩顆錄音尾端沒收乾淨（沒有底噪樣本可降噪）且起音慢，不用；低音由 A4 那顆往下讀
    BANK['flute_stac'] = load('flute_stac', '*_v3_rr1.wav', maxlen=1.0, dn=True, norm='peak', lowpass=6000, nominal=True)
    BANK['oca'] = load('ocarina', lowpass=3000, highpass=330)      # 陶笛幾乎只有基音與二、三次泛音；3 kHz 以上是吹氣聲，濾掉
    BANK['zheng'] = load('dantranh', norm='peak', maxlen=4.5)
    BANK['trem'] = load('dantranh_trem', maxlen=6.0)
    BANK['bd'] = load('bassdrum', pitched=False, norm='peak', maxlen=1.6)
    BANK['tom'] = load('tom', 'TomH_HitS_v[34]*.wav', pitched=False, norm='peak', maxlen=1.2)
    BANK['rim'] = load('tom', 'TomH_rimS_v4*.wav', pitched=False, norm='peak', maxlen=0.5)
    return BANK
def pick(bank, m, layer=None):
    c = [s for s in bank if (layer is None or s['layer'] == layer)] or bank
    return min(c, key=lambda s: abs(s['m'] - m))
def read(s, pitch, start=0.0):
    """用時變的讀取速度播放（在 2 倍取樣率的來源上做線性內插）"""
    ratio = hz(pitch) / hz(s['m']); idx = (start * SR + np.cumsum(ratio)) * 2; src = s['x2']
    return np.interp(np.minimum(idx, len(src) - 1), np.arange(len(src)), src) * (idx < len(src) - 1)

def wind(kind, m0, dur, vel=1.0, m1=None, flags='', src_up=0, legato=False, battle=False):
    bk = banks(); r = RNG[0]; stac = 's' in flags
    hold = dur * (0.66 if stac else 1.0); rel = 0.07 if stac else (0.10 if battle else 0.14); n = int((hold + rel) * SR); t = np.arange(n) / SR
    pitch = np.full(n, float(m0))
    if m1 is not None: pitch = m0 + (m1 - m0) * np.clip(t / (dur * 0.72), 0, 1) ** 1.25
    vd, vr, vdel = (0.16, 4.7, 0.35) if kind == 'xiao' else (0.06, 5.0, 0.3)
    vib = np.clip((t - vdel) / 0.3, 0, 1) * (0 if stac else 1); ph0 = r.uniform(0, 6.28)
    pitch = pitch + vd * vib * np.sin(2 * np.pi * vr * t + ph0)                                   # 顫音延遲進入
    g = np.arange(0, n / SR + 0.5, 0.25); pitch += np.interp(t, g, r.standard_normal(len(g)) * 0.02)
    if kind == 'xiao':
        bank = bk['flute_stac'] if (stac and dur < 0.3) else bk['flute']; s = pick(bank, (m0 if m1 is None else (m0 + m1) / 2) + src_up)       # 戰鬥曲：挑高八度的那顆取樣，用半速讀 → 低八度
        y = read(dict(s, m=s['m'] - 0.0), pitch, start=(s['att'] + 0.02) if legato else max(0.0, s['att'] - 0.03))
    else:
        s = pick(bk['oca'], m0 if m1 is None else (m0 + m1) / 2 + 2); y = read(s, pitch, start=(s['att'] + 0.02) if legato else max(0.0, s['att'] - 0.03))
    fi = int((0.035 if legato else 0.010) * SR); y[:fi] *= 0.5 * (1 - np.cos(np.pi * np.arange(fi) / fi))
    nr = int(rel * SR); y[-nr:] *= 0.5 * (1 + np.cos(np.pi * np.arange(nr) / nr))
    y *= (1 + 0.06 * vib * np.sin(2 * np.pi * vr * t + ph0 + 1.2)) * (1 + 0.08 * np.sin(2 * np.pi * 0.6 * t + ph0))   # 長音的音量起伏
    return y * vel * 0.1

def zheng(m, dur, vel=1.0, flags=''):
    bk = banks(); layer = 'mf' if vel < 0.5 else ('f' if vel < 0.85 else 'ff'); s = pick(bk['zheng'], m, layer)
    n = int((min(dur + 1.0, 4.0)) * SR); t = np.arange(n) / SR; pitch = np.full(n, float(m))
    if 'b' in flags: pitch -= (m - N.V.lower(m)) * (1 - np.clip((t - 0.04) / 0.11, 0, 1) ** 0.8)     # 上滑音
    if 'v' in flags: pitch += 0.22 * np.clip((t - 0.15) / 0.2, 0, 1) * np.sin(2 * np.pi * 5.5 * t)   # 吟
    y = read(s, pitch); nr = int(0.25 * SR); y[-nr:] *= np.linspace(1, 0, nr)
    return y * vel * 0.3
def trem(m, dur, vel=1.0):
    s = pick(banks()['trem'], m); n = int((dur + 0.15) * SR); y = read(s, np.full(n, float(m)), start=0.15)
    fi = int(0.04 * SR); y[:fi] *= np.linspace(0, 1, fi); nr = int(0.15 * SR); y[-nr:] *= np.linspace(1, 0, nr)
    return y * vel * 0.1 * np.linspace(0.8, 1.1, n)
_rr = [0]
def wardrum(vel=1.0, short=False):
    """大鼓取樣（依力度選 pp～ff）壓短餘音＋筒鼓取樣降 7 個半音當皮面的敲擊聲"""
    bk = banks(); lay = ['pp', 'mp', 'mf', 'f', 'ff'][int(np.clip(vel * 4.4, 0, 4))]; c = [s for s in bk['bd'] if s['layer'] == lay] or bk['bd']
    _rr[0] += 1; a = c[_rr[0] % len(c)]['x']; tm = bk['tom'][_rr[0] % len(bk['tom'])]['x']
    n = int((0.7 if short else 1.4) * SR); t = np.arange(n) / SR; y = np.zeros(n)
    y[:min(n, len(a))] += a[:n] * np.exp(-t[:min(n, len(a))] / (0.22 if short else 0.45))
    ratio = 2 ** (-7 / 12); src = np.interp(np.arange(0, len(tm) - 1, ratio), np.arange(len(tm)), tm)[:n]
    y[:len(src)] += 0.6 * src * np.exp(-t[:len(src)] / 0.25)
    y[-2000:] *= np.linspace(1, 0, 2000); return y * vel * 0.3
def rim(vel=1.0):
    bk = banks(); _rr[0] += 1; a = bk['rim'][_rr[0] % len(bk['rim'])]['x']; n = min(len(a), int(0.35 * SR)); y = a[:n].copy(); y[-800:] *= np.linspace(1, 0, 800)
    return y * vel * 0.2

GAIN = {}
PAN = N.PAN
def render(sc, parts=None, dry=False, seed=31):
    RNG[0] = np.random.default_rng(seed); _rr[0] = 0; battle = sc['name'] == 'battle'
    L = int(round(sc['total'] * SR)); TAIL = 6 * SR; buf = np.zeros((L + TAIL, 2)); send = np.zeros((L + TAIL, 2))
    ends = {}
    for (part, t, d, m0, m1, fl, vel) in sorted(sc['events'], key=lambda e: e[1]):
        key = 'w' + part; legato = part in ('xiao', 'oca', 'layer') and abs(ends.get(key, -9) - t) < 0.04 and 's' not in fl and 'a' not in fl
        if part in ('xiao', 'oca', 'layer'): ends[key] = t + d * (0.66 if 's' in fl else 1.0)
        if parts and part not in parts: continue
        g = GAIN.get((sc['name'], part), 1.0)
        if part == 'xiao':
            y = wind('xiao', m0, d, vel=vel * (1.12 if 'a' in fl else 1.0), m1=m1, flags=fl, src_up=12 if battle else 0, legato=legato, battle=battle)
            if battle: y = y + 1.2 * sosfilt(butter(2, 350, 'highpass', fs=SR, output='sos'), y)      # 低八度後補亮 350 Hz 以上（約 +7 dB），手機小喇叭才聽得到旋律
            if 'r' in fl:
                tt = np.arange(len(y)) / SR; y = y * (1 + 0.15 * np.clip(tt / 0.4, 0, 1) * np.sin(2 * np.pi * 27 * tt))
            t += SHIFT['xiao_b' if battle else 'xiao']
        elif part in ('oca', 'layer'): y = wind('oca', m0, d, vel=vel, m1=m1, flags=fl, legato=legato); t += SHIFT['oca']
        elif part == 'gz_trem': y = trem(m0, 0.5 * 1.0, vel) if False else trem(m0, 0.6, vel)
        elif part in ('gz', 'gz_layer'): y = zheng(m0, d, vel, fl)
        elif part == 'wardrum': y = wardrum(min(vel, 1.0))
        elif part == 'roll': y = wardrum(min(vel, 1.0) * 0.8, short=True)
        else: y = rim(vel)
        y = y * g; pan, wet = PAN[part]
        if part in ('gz', 'gz_layer'): pan = float(np.clip((m0 - 60) / 30, -0.55, 0.55))
        k = int(round(t * SR)) % L; y = y[:L + TAIL - k]
        l, r_ = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
        buf[k:k + len(y), 0] += y * l; buf[k:k + len(y), 1] += y * r_
        send[k:k + len(y), 0] += y * l * wet; send[k:k + len(y), 1] += y * r_ * wet
    if not dry:
        ir = N.reverb_ir()                                             # 共同的一顆殘響，把各聲部放進同一個空間
        for c in range(2): buf[:, c] += 0.22 * fftconvolve(send[:, c], ir[:, c])[:L + TAIL]
    out = buf[:L].copy(); out[:TAIL] += buf[L:]
    o3 = np.concatenate([out, out, out])
    o3 = sosfilt(butter(2, 35, 'highpass', fs=SR, output='sos'), o3, axis=0); o3 = sosfilt(butter(2, 11000, 'lowpass', fs=SR, output='sos'), o3, axis=0)
    return o3[L:2 * L]
SHIFT = dict(xiao=-0.02, xiao_b=-0.06, oca=-0.02)
# 各聲部相對於簫的目標音量（dB，發聲時 RMS）——跟合成版 v3 量到的一樣
TARGET = {'calm': dict(gz=-11.0, layer=-12.3), 'battle': dict(gz=-12.3, gz_trem=-12.6, oca=-10.4, rim=-13.6, roll=-8.5, wardrum=-5.4)}
def act(z):
    m = z.mean(1); n = len(m) // 2205; e = (m[:n * 2205].reshape(n, 2205) ** 2).mean(1); a = e > e.max() * 1e-3
    return float(10 * np.log10(e[a].mean()))
def calibrate(sc):
    parts = sorted({e[0] for e in sc['events']}); lv = {p: act(render(sc, parts=[p], dry=True)) for p in parts}
    for p in parts:
        if p != 'xiao': GAIN[(sc['name'], p)] = 10 ** ((lv['xiao'] + TARGET[sc['name']][p] - lv[p]) / 20)
    return lv
def master(sc):
    x = render(sc)
    for _ in range(4):
        x *= 10 ** ((sc['lufs'] - M.lufs(np.concatenate([x, x]))) / 20); x = M.limiter(x, ceil=0.78)
    return x
def main():
    banks()
    for sc in (N.score_calm(), N.score_battle()):
        calibrate(sc); x = master(sc); N.write_wav(os.path.join(HERE, 'bgm_%s.wav' % sc['name']), x)
        print('bgm_' + sc['name'], '%.3f s' % (len(x) / SR), 'peak %.2f dBFS' % (20 * np.log10(np.abs(x).max())), {k[1]: round(20 * np.log10(v), 1) for k, v in GAIN.items() if k[0] == sc['name']})
    json.dump({k: v for k, v in NOISE_LOG.items()}, open(os.path.join(HERE, 'sample_denoise_log.json'), 'w'), indent=0)
if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); main()
