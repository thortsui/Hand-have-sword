# -*- coding: utf-8 -*-
"""戰鬥曲 bgm_battle —— 動機來自使用者第三段錄音（每 1.70 s 循環的鋸齒狀下行 8 顆，細拍約 216 ms）。
用法：python make_battle.py → bgm_battle.wav、score_battle.json、score_battle.mid、checks_battle.json
編制：簫（主角，用力吹：快起音、氣衝、喉音、大滑音）、陶笛（配角）、古箏（低音弦頑固音型、輪指、掃弦）、低鼓＋堂鼓。
調：E 羽五聲（E G A B D）——跟平常那首的 G 宮五聲是同一組五個音，只是中心音從 D 換成 E，交叉淡化時不會撞音。"""
import os, sys, json, struct, subprocess
import numpy as np
from scipy.signal import butter, sosfilt, fftconvolve
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import make_bgm_v2 as V
M = V.M; SR = V.SR; midi = V.midi
U = 0.2125                  # 細拍：1.70 s ÷ 8（使用者後半段起音間隔平均 216 ms）
NB = 40; TARGET_LUFS = -15.0
MOT = 'D5:1a A4:1s B4:1s G4:1s A4:1s G4:1s G4:1s E4:1s'          # 鋸齒下行：高低、高低……每組低一階
MOT2 = 'E5:1a B4:1s D5:1s A4:1s B4:1s G4:1s A4:1s E4:1s'         # 同輪廓，從高八度的 E 開始
MOT3 = 'B4:1a G4:1s A4:1s E4:1s G4:1s E4:1s E4:1s D4:1s'         # 同輪廓，低一階
OST = {'Em': 'E2 E3 B2 E3 D3 E3 B2 E3', 'G': 'G2 G3 D3 G3 B3 G3 D3 G3', 'D': 'D3 D4 A3 D4 E4 D4 A3 D4', 'A': 'A2 A3 E3 A3 B3 A3 E3 A3'}
ACC = [1.0, 0.5, 0.5, 0.9, 0.5, 0.5, 0.85, 0.55]                 # 3+3+2 的重音
def parse8(bars):
    out = []
    for b, s in bars:
        pos = (b - 1) * 8; used = 0
        for tok in s.split():
            nm, rest = tok.split(':'); d = ''.join(c for c in rest if c.isdigit()); fl = rest[len(d):]; d = float(d)
            if nm != 'r':
                a, _, z = nm.partition('>'); out.append((pos + used, d, midi(a), midi(z) if z else None, fl))
            used += d
        assert used == 8, (b, s, used)
    return out

def build():
    A = [MOT, 'E4:2a G4:2 A4:4', MOT, 'B4:2a A4:2 E4:4r', MOT2, 'G4:2a A4:2 B4:4', MOT, 'E4:8r']
    B = ['E4>E5:4 D5:2 B4:2', 'A4:8', 'D4>D5:4 B4:2 A4:2', 'B4:8', 'E4:1s G4:1s A4:1s B4:1s D5:2a B4:2', 'A4:8', 'G4:2a A4:2 B4:2 D5:2', 'E5:8r']
    C = [MOT, MOT3, MOT, 'E4:8r', 'E5:2a D5:2a B4:2a A4:2a', 'D5:2 B4:2 A4:4', MOT, 'E4:8r']
    xi = [(5 + i, s) for i, s in enumerate(A)] + [(13 + i, s) for i, s in enumerate(B)] + [(21 + i, s) for i, s in enumerate(A)] \
        + [(29 + i, s) for i, s in enumerate(C)] + [(37, 'E4:8'), (38, 'E4:8')]
    oc = [(b, MOT.replace('a', 's')) for b in (14, 16, 18, 20)] + [(22, 'r:4 B4:4'), (24, 'r:4 B4:2 D5:2'), (26, 'r:4 D5:4'), (28, 'r:2 B4:2 E5:4')] \
        + [(32, MOT.replace('a', 's')), (36, MOT.replace('a', 's'))]
    chords = ['Em'] * 4 + ['Em', 'Em', 'G', 'Em', 'Em', 'G', 'D', 'Em'] + ['G', 'D', 'Em', 'Em', 'G', 'A', 'G', 'Em'] \
        + ['Em', 'Em', 'G', 'Em', 'Em', 'G', 'D', 'Em'] + ['Em', 'D', 'Em', 'Em', 'G', 'D', 'Em', 'Em'] + ['Em'] * 4
    lv = [0.7, 0.75, 0.8, 0.85] + [0.9] * 8 + [0.8] * 8 + [1.0] * 16 + [0.85, 0.8, 0.75, 0.7]     # 頭尾較輕 → 從循環點淡入不突兀
    ev = []                                                    # (聲部, 開始格, 長度格, m0, m1, 旗標, 力度)
    for (p, d, m0, m1, fl) in parse8(xi): ev.append(('xiao', p, d, m0, m1, fl, 0.8 + 0.25 * lv[int(p // 8)]))
    for (p, d, m0, m1, fl) in parse8(oc): ev.append(('oca', p, d, m0, m1, fl, 0.42))
    for b, c in enumerate(chords):
        for k, nm in enumerate(OST[c].split()): ev.append(('gz', b * 8 + k, 3, midi(nm), None, '', 0.75 * ACC[k] * lv[b]))
    for b in (5, 13, 21, 25, 29, 33):                          # 掃弦：樂段開頭由低到高快速掃過一排弦
        ms = [s for s in V.SCALE if midi('E3') <= s <= midi('E5')]
        for i, m in enumerate(ms): ev.append(('gz', (b - 1) * 8 + i * 0.045, 6, m, None, '', 0.55 * lv[b - 1]))
    trem = [(8, 'B4'), (12, 'E5'), (24, 'B4'), (28, 'E5'), (32, 'E5'), (36, 'E5')] + [(b, 'E5') for b in (21, 23, 27, 29, 31, 35)]
    for b, nm in trem:                                         # 輪指：同一顆音快速連撥（每格 2 下）
        for i in range(16): ev.append(('gz_trem', (b - 1) * 8 + i * 0.5, 1, midi(nm), None, '', 0.30 + 0.012 * i))
    for b in range(1, NB + 1):
        p = (b - 1) * 8; l = lv[b - 1]
        ev.append(('drum_lo', p, 1, 0, None, '', 0.75 * l))
        if b > 2: ev.append(('drum_lo', p + 4, 1, 0, None, '', 0.5 * l))
        if b > 3: ev += [('drum_tang', p + 3, 1, 0, None, '', 0.5 * l), ('drum_tang', p + 6, 1, 0, None, '', 0.55 * l)]
        if b in (4, 12, 20, 28, 36): ev += [('drum_tang', p + 6 + i * 0.5, 1, 0, None, '', 0.35 + 0.1 * i) for i in range(1, 4)]
    return dict(events=ev, chords=chords, total=NB * 8 * U)

PAN = dict(xiao=(-0.1, 0.5), oca=(0.3, 0.5), gz=(0, 0.25), gz_trem=(0.35, 0.3), drum_lo=(0, 0.2), drum_tang=(-0.25, 0.3))
def render(sc, parts=None, dry=False):
    L = int(round(sc['total'] * SR)); TAIL = 6 * SR; buf = np.zeros((L + TAIL, 2)); send = np.zeros((L + TAIL, 2))
    for (part, p, d, m0, m1, fl, vel) in sc['events']:
        if parts and part not in parts: continue
        t = p * U; ds = d * U
        if part == 'xiao':
            hard = ('a' in fl) or ('s' in fl) or (m1 is not None)
            y = M.wind('xiao', m0, ds, vel=1.3 * vel * (1.12 if 'a' in fl else 1.0), m1=m1, flags=fl,
                       att_override=0.03 if hard else 0.06, chiff_mul=2.5 if 'a' in fl else 1.5)
            if 'r' in fl:                                      # 喉音：約 27 Hz 的粗糙顫動，慢慢加深
                tt = np.arange(len(y)) / SR; y = y * (1 + 0.30 * np.clip(tt / 0.4, 0, 1) * np.sin(2 * np.pi * 27 * tt))
            t -= 0.012 if hard else 0.02
        elif part == 'oca': y = V.ocarina(m0, ds, vel=vel, m1=m1, flags=fl); t -= 0.012
        elif part == 'gz': y = V.guzheng(m0, ds, vel=vel, bright=1.4)
        elif part == 'gz_trem': y = V.guzheng(m0, 0.5, vel=vel, bright=1.6)
        elif part == 'drum_lo': y = M.drum(vel, f=58, dec=0.30)
        else: y = M.drum(vel * 0.8, f=118, dec=0.13)
        pan, wet = PAN[part]
        if part == 'gz': pan = float(np.clip((m0 - 55) / 30, -0.5, 0.5))
        k = int(round(t * SR)) % L; y = y[:L + TAIL - k]
        l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
        buf[k:k + len(y), 0] += y * l; buf[k:k + len(y), 1] += y * r
        send[k:k + len(y), 0] += y * l * wet; send[k:k + len(y), 1] += y * r * wet
    if not dry:
        ir = M.reverb_ir()
        for c in range(2): buf[:, c] += 0.22 * fftconvolve(send[:, c], ir[:, c])[:L + TAIL]
    out = buf[:L].copy(); out[:TAIL] += buf[L:]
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
        return b'MTrk' + struct.pack('>I', len(d) + 4) + d + b'\x00\xff\x2f\x00'
    trks = [trk([(0, b'\xff\x51\x03' + struct.pack('>I', int(round(U * 2e6)))[1:]), (0, b'\xff\x58\x04\x04\x02\x18\x08')])]
    for ch, (parts, prog, nm) in enumerate(((('xiao',), 77, 'xiao'), (('oca',), 79, 'ocarina'), (('gz', 'gz_trem'), 107, 'guzheng'), (('drum_lo', 'drum_tang'), None, 'drums'))):
        evs = []; c = 9 if prog is None else ch
        for (part, p, d, m0, m1, fl, vel) in sc['events']:
            if part in parts:
                m = m0 if prog is not None else (41 if part == 'drum_lo' else 47)
                a = int(round(p * e8)); z = a + max(40, int(round(min(d, 8) * e8)) - 10) if prog is not None else a + 60
                evs += [(a, (0x90 | c, m, int(np.clip(40 + 80 * vel, 20, 127)))), (z, (0x80 | c, m, 0))]
        trks.append(trk(evs, nm, prog, c))
    open(path, 'wb').write(b'MThd' + struct.pack('>IHHH', 6, 1, len(trks), TPQ) + b''.join(trks))

def main():
    M.rng = np.random.default_rng(20261219); V._ks_n[0] = 5000
    sc = build(); x = render(sc)
    for _ in range(4):
        x *= 10 ** ((TARGET_LUFS - M.lufs(np.concatenate([x, x]))) / 20); x = M.limiter(x, ceil=0.78)
    M.write_wav(os.path.join(HERE, 'bgm_battle.wav'), x); L = len(x)
    zh = dict(xiao='簫', oca='陶笛', gz='古箏（頑固音型、掃弦）', gz_trem='古箏（輪指）', drum_lo='低鼓', drum_tang='堂鼓')
    json.dump(dict(version='battle', scale='E 羽五聲 E G A B D（與平常曲同一組音）', unit_sec=U, bar_units=8, bars=NB, loop_sec=L / SR, chords=sc['chords'],
                   notes=[dict(part=zh[pt], start_unit=p, dur_unit=d, midi=m0 or None, slide_to=m1, flags=fl, vel=round(float(v), 3)) for (pt, p, d, m0, m1, fl, v) in sorted(sc['events'], key=lambda e: e[1])]),
              open(os.path.join(HERE, 'score_battle.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    write_midi(os.path.join(HERE, 'score_battle.mid'), sc)
    # ---- 自我檢查 ----
    r = {'長度_秒': round(L / SR, 3), '峰值_dBFS': round(float(20 * np.log10(np.abs(x).max())), 2)}
    o = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', os.path.join(HERE, 'bgm_battle.wav'), '-af', 'loudnorm=print_format=json', '-f', 'null', '-'],
                       capture_output=True, text=True, encoding='utf-8', errors='ignore').stderr
    j = json.loads(o[o.rindex('{'):o.rindex('}') + 1]); r['ffmpeg_整體響度_LUFS'] = float(j['input_i']); r['ffmpeg_真峰值_dBTP'] = float(j['input_tp']); r['響度範圍_LU'] = float(j['input_lra'])
    d = np.abs(np.diff(x, axis=0)).max(1)
    r['接點樣本差'] = round(float(np.abs(x[0] - x[-1]).max()), 5); r['全曲相鄰樣本差_99百分位'] = round(float(np.percentile(d, 99)), 5); r['全曲相鄰樣本差_最大'] = round(float(d.max()), 5)
    r['開頭2秒_響度_LUFS'] = round(float(M.lufs(x[:2 * SR])), 1); r['結尾2秒_響度_LUFS'] = round(float(M.lufs(x[-2 * SR:])), 1)
    pcs = sorted({m % 12 for e in sc['events'] if e[3] for m in ([e[3]] + ([e[4]] if e[4] else []))}); r['用到的音級'] = pcs; r['全部在GABDE內'] = set(pcs) <= set(M.SCALE_PC)
    def act(z):
        m = z.mean(1); n = len(m) // 2205; e = (m[:n * 2205].reshape(n, 2205) ** 2).mean(1); a = e > e.max() * 1e-3
        return round(float(10 * np.log10(e[a].mean())), 1)
    M.rng = np.random.default_rng(20261219); V._ks_n[0] = 5000
    st = {p: render(sc, parts=[p], dry=True) for p in zh}; rr = {zh[p]: act(st[p]) for p in zh}
    r['各聲部發聲時RMS_dB（乾聲，只看相對）'] = rr; r['各聲部比簫小_dB'] = {k: round(rr['簫'] - v, 1) for k, v in rr.items()}; r['簫最大'] = all(v <= rr['簫'] for v in rr.values())
    # 動機小節（第 5 小節）：8 顆的音高與換音時刻
    lead = st['xiao'].mean(1); a0 = int(32 * U * SR); want = [74, 69, 71, 67, 69, 67, 67, 64]; got = []
    for k in range(8):
        s = lead[a0 + int((k + .25) * U * SR):a0 + int((k + .6) * U * SR)]; S = np.abs(np.fft.rfft(s * np.hanning(len(s)), 1 << 18)); f = np.fft.rfftfreq(1 << 18, 1 / SR); S[(f < 200) | (f > 2000)] = 0
        got.append(round(float(69 + 12 * np.log2(f[np.argmax(S)] / 440)), 2))
    r['動機_預定MIDI'] = want; r['動機_實測MIDI'] = got; r['動機_音高誤差_音分_最大'] = round(float(np.abs(np.array(got) - want).max() * 100), 1)
    # 換音時刻：用短窗頻譜比較「新音基頻」與「舊音基頻」的能量，新音超過舊音的那一刻（同音連續的那一顆略過）
    errs = []
    for k in range(1, 8):
        if want[k] == want[k - 1]: errs.append(None); continue
        f_new, f_old = M.hz(want[k]), M.hz(want[k - 1]); c0 = a0 + int((k - 0.45) * U * SR); n = 1024; tt = np.arange(n) / SR; w = np.hanning(n); hit = None
        for i in range(0, int(0.9 * U * SR), 32):
            sg = lead[c0 + i:c0 + i + n] * w
            en, eo = abs((sg * np.exp(-2j * np.pi * f_new * tt)).sum()), abs((sg * np.exp(-2j * np.pi * f_old * tt)).sum())
            if en > eo: hit = (c0 + i + n / 2 - a0) / SR; break
        errs.append(None if hit is None else round((hit - k * U) * 1000, 1))
    r['動機_換音時刻對格線_誤差ms（第7顆與前一顆同音，略過）'] = errs
    r['細拍_ms'] = U * 1000; r['使用者片段三_細拍平均_ms'] = 216; r['一小節_秒'] = 8 * U; r['使用者片段三_循環_秒'] = 1.70
    json.dump(r, open(os.path.join(HERE, 'checks_battle.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps(r, ensure_ascii=False, indent=1))

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); main()
