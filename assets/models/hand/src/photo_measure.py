# -*- coding: utf-8 -*-
"""V0.3.17c：從使用者手部照片量比例（本機，照片不出 ref_private/）
1. 關節點：photo_landmarks.py（MediaPipe）的像素座標，手心照、手背照兩張平均。
2. 皮膚遮罩：背景是藍色褲子 → 皮膚＝R > B＋20 且 R > 80（再只留跟關節點連在一起的最大一塊）。
3. 量法（像素，最後用「食指 MCP～小指 MCP 距離」換成模型的 60.7 mm，VRH_PALM 不動）：
   各節長＝關節點距離；指尖長＝DIP 往指尖方向走到遮罩外（皮膚真正的指尖，MediaPipe 的 tip 點在指腹裡面一點）；
   指寬＝在 PIP、DIP、指腹（DIP～指尖 45%）垂直骨軸往兩邊走到遮罩外；掌寬＝MCP 高度垂直中指軸的皮膚寬。
透視：手平放、相機由上往下，兩張照片的同一段差 ±5～8%（手心照與手背照的點分別在掌紋／指節上）→ 取平均；比例用同一張照片內的比值，所以相機距離不影響。
輸出：ref_private/photo_measure.json"""
import os, json
import numpy as np
from PIL import Image, ImageOps
HERE = os.path.dirname(os.path.abspath(__file__)); REF = os.path.join(HERE, '../ref_private')
CH = {'thumb': [1, 2, 3, 4], 'index': [5, 6, 7, 8], 'middle': [9, 10, 11, 12], 'ring': [13, 14, 15, 16], 'pinky': [17, 18, 19, 20]}
d = json.load(open(os.path.join(REF, 'landmarks.json')))
MODEL_W = 60.7


def mask_of(im):
    a = np.asarray(im).astype(int); R, G, B = a[..., 0], a[..., 1], a[..., 2]
    return (R > B + 20) & (R > 80) & (R > G)


def walk(M, p, u, step=1.0, maxn=4000):
    """從 p 沿 u 走到遮罩外，回傳走了幾像素"""
    H, W = M.shape
    for k in range(maxn):
        q = p + u * k * step; x, y = int(round(q[0])), int(round(q[1]))
        if x < 0 or y < 0 or x >= W or y >= H or not M[y, x]: return k * step
    return maxn * step


def width(M, p, u):
    n = np.array([-u[1], u[0]]); return walk(M, p, n) + walk(M, p, -n)


out = {}
for nm, v in d.items():
    im = ImageOps.exif_transpose(Image.open(os.path.join(REF, nm + '.jpg'))).convert('RGB'); M = mask_of(im)
    P = np.array(v['px'])[:, :2]; s = MODEL_W / np.linalg.norm(P[5] - P[17]); r = {'scale_mm_per_px': round(float(s), 4)}
    for f, c in CH.items():
        segs = [np.linalg.norm(P[c[k + 1]] - P[c[k]]) for k in range(2)]
        u = (P[c[3]] - P[c[2]]) / np.linalg.norm(P[c[3]] - P[c[2]])
        tip = walk(M, P[c[2]], u)                       # DIP（拇指 IP）到皮膚指尖
        u1 = (P[c[1]] - P[c[0]]) / np.linalg.norm(P[c[1]] - P[c[0]]); u2 = (P[c[2]] - P[c[1]]) / np.linalg.norm(P[c[2]] - P[c[1]])
        wd = {'J1': width(M, P[c[1]], (u1 + u2) / 2), 'J2': width(M, P[c[2]], (u2 + u) / 2), 'pad': width(M, P[c[2]] + u * 0.45 * tip, u), 'mid1': width(M, (P[c[0]] + P[c[1]]) / 2, u1) if f == 'thumb' else width(M, (P[c[1]] + P[c[2]]) / 2, u2)}
        r[f] = {'segs_mm': [round(float(x * s), 1) for x in segs + [tip]], 'tipLM_mm': round(float(np.linalg.norm(P[c[3]] - P[c[2]]) * s), 1),
                'width_mm': {k: round(float(x * s), 1) for k, x in wd.items()}}
    um = (P[9] - P[0]) / np.linalg.norm(P[9] - P[0])
    r['palm_len_mm'] = round(float(np.linalg.norm(P[9] - P[0]) * s), 1)
    r['palm_breadth_MCP_mm'] = round(float(width(M, (P[5] + P[17]) / 2, um) * s), 1)
    r['wrist_CMC_mm'] = round(float(np.linalg.norm(P[1] - P[0]) * s), 1)
    # 拇指 CMC 在手掌座標的位置（L＝小指→食指、V＝手腕→中指 MCP；以掌寬、掌長正規化）
    Lx = (P[5] - P[17]); Lx = Lx / np.linalg.norm(Lx); Vy = um
    q = P[1] - P[0]; r['thumb_CMC_LV_mm'] = [round(float(q @ Lx * s), 1), round(float(q @ Vy * s), 1)]
    out[nm] = r
avg = {}
for f in CH:
    avg[f] = {'segs_mm': [round(float(np.mean([out[n][f]['segs_mm'][k] for n in out])), 1) for k in range(3)],
              'width_mm': {k: round(float(np.mean([out[n][f]['width_mm'][k] for n in out])), 1) for k in out['user_palm'][f]['width_mm']}}
for k in ('palm_len_mm', 'palm_breadth_MCP_mm', 'wrist_CMC_mm'): avg[k] = round(float(np.mean([out[n][k] for n in out])), 1)
avg['thumb_CMC_LV_mm'] = [round(float(np.mean([out[n]['thumb_CMC_LV_mm'][i] for n in out])), 1) for i in range(2)]
out['avg'] = avg
json.dump(out, open(os.path.join(REF, 'photo_measure.json'), 'w', encoding='utf8'), ensure_ascii=False, indent=1)
for k in ('user_palm', 'user_back', 'avg'): print(k, json.dumps(out[k], ensure_ascii=False))


# ---- 手掌外形：各高度 V（離手腕關節 mm）手掌的左右範圍 L（含大魚際），用 photo_prep 的遮罩 ----
def palm_outline():
    res = {}
    for nm in ('user_palm', 'user_back'):
        z = np.load(os.path.join(REF, f'photo_{nm}.npz')); m = z['mask']; mmpx = float(z['mm_px']); P = z['P']
        eV = (P[9] - P[0]) / np.linalg.norm(P[9] - P[0]); eL = P[5] - P[17]; eL = eL - eV * (eL @ eV); eL /= np.linalg.norm(eL)
        ys, xs = np.nonzero(m); Q = np.stack([xs, ys], 1) - P[0]; Lmm = Q @ eL * mmpx; Vmm = Q @ eV * mmpx
        o = {}
        for V in (0, 10, 20, 30, 40, 50, 60, 70):
            s = np.abs(Vmm - V) < 0.6
            if s.sum(): o[V] = [round(float(np.percentile(Lmm[s], 0.5)), 1), round(float(np.percentile(Lmm[s], 99.5)), 1)]
        # 拇指根（第一個指蹼最低點）：拇指與食指之間遮罩的凹口——用 L>0、V 由上往下第一個「中間沒皮膚」的高度
        res[nm] = o
    return res


if os.path.exists(os.path.join(REF, 'photo_user_palm.npz')):
    po = palm_outline(); out['palm_outline_LV'] = po
    json.dump(out, open(os.path.join(REF, 'photo_measure.json'), 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    print('palm_outline', json.dumps(po))


# ---- V0.3.17e：指蹼（指縫最低點）在照片上的位置 ----
def web_photo():
    """手心照＝手心面指蹼前緣、手背照＝手背面指蹼。兩根相鄰手指的骨軸（MCP→PIP）取中線，從兩指 PIP 的中點沿中線往手腕走，
    第一個碰到皮膚遮罩的點＝指縫最低點。距離＝那一點到兩個 MCP 連線（沿手指方向）的 mm；比例＝÷兩指近節平均長。
    虎口：拇指 MCP 與食指 MCP 之間，從拇指 IP 與食指 PIP 中點往兩個 MCP 中點走。"""
    res = {}
    for nm in ('user_palm', 'user_back'):
        z = np.load(os.path.join(REF, f'photo_{nm}.npz')); m = z['mask'] > 0; mmpx = float(z['mm_px']); P = z['P']
        r = {}
        for (a, b, A, B) in (('index', 'middle', [5, 6], [9, 10]), ('middle', 'ring', [9, 10], [13, 14]), ('ring', 'pinky', [13, 14], [17, 18]), ('thumb', 'index', [2, 3], [5, 6])):
            top = (P[A[1]] + P[B[1]]) / 2; base = (P[A[0]] + P[B[0]]) / 2
            u = base - top; L = np.linalg.norm(u); u /= L
            hit = None
            for k in range(int(L * 1.5)):
                q = top + u * k; x, y = int(round(q[0])), int(round(q[1]))
                if 0 <= x < m.shape[1] and 0 <= y < m.shape[0] and m[y, x]:
                    hit = q; break
            if hit is None: continue
            fdir = -u   # 指向指尖
            d = float((hit - base) @ fdir) * mmpx
            p1 = (np.linalg.norm(P[A[1]] - P[A[0]]) + np.linalg.norm(P[B[1]] - P[B[0]])) / 2 * mmpx
            r[f'{a}-{b}'] = {'web_from_MCP_mm': round(d, 1), 'ratio_to_P1': round(d / p1, 2), 'P1_mm': round(p1, 1)}
        res[nm] = r
    return res


if os.path.exists(os.path.join(REF, 'photo_user_palm.npz')):
    wp = web_photo(); out['web'] = wp
    json.dump(out, open(os.path.join(REF, 'photo_measure.json'), 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    print('web', json.dumps(wp, ensure_ascii=False))
