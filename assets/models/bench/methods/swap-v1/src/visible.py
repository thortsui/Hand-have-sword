# -*- coding: utf-8 -*-
# 「部位被埋掉」檢查（破面檢查抓不到的那種壞法）：
#   原模型、新模型用同一台相機（原模型外框），從 6 個方向（yaw 0/60/…/300、仰 10°）用 z-buffer 畫「每個像素是哪個節點」，
#   每個節點取原模型最看得清楚的那個方向（≥ 12 px），新模型在同一方向只剩 < 45% → 標記（例：bat 眼睛埋進頭、jiangshi 補子被袍子蓋住）。
#   （第一版用畫家演算法＋6 方向合計：貼在表面的小零件排序錯、只在正面看得到的補子被平均掉，抓不到 jiangshi → 改 z-buffer＋逐方向）
# 用法：python visible.py <id,...> <候選資料夾...>   → 印出每個候選被標記的節點
import os, sys, json
import numpy as np
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'sil-deform', 'src'))
from sil_deform import Model, B
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..', '..', '..', '..'))
S = 256


def counts(m, bb):
    """每個方向一張 z-buffer（逐三角形重心插值深度），回傳 [{節點: 像素數}, ...]（6 個方向）。"""
    nid = np.zeros(len(m.T), int)
    for i in m.inst: nid[(m.T[:, 0] >= i['off']) & (m.T[:, 0] < i['off'] + i['n'])] = i['node']
    out = []
    for yaw in range(0, 360, 60):
        loc, tgt, lens = B.creature_cam(dict(yaw=yaw, elev=10, lens=50), *bb)
        px, py, z = B.project(m.V, loc, tgt, lens, S, S)
        zb = np.full((S, S), np.inf); ib = np.full((S, S), -1)
        for t in range(len(m.T)):
            a, b, c = m.T[t]; xs = np.array([px[a], px[b], px[c]]); ys = np.array([py[a], py[b], py[c]]); zs = np.array([z[a], z[b], z[c]])
            x0, x1 = max(0, int(np.floor(xs.min()))), min(S - 1, int(np.ceil(xs.max()))); y0, y1 = max(0, int(np.floor(ys.min()))), min(S - 1, int(np.ceil(ys.max())))
            if x1 < x0 or y1 < y0: continue
            den = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
            if abs(den) < 1e-9: continue
            X, Y = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            l0 = ((ys[1] - ys[2]) * (X - xs[2]) + (xs[2] - xs[1]) * (Y - ys[2])) / den; l1 = ((ys[2] - ys[0]) * (X - xs[2]) + (xs[0] - xs[2]) * (Y - ys[2])) / den; l2 = 1 - l0 - l1
            ins = (l0 >= 0) & (l1 >= 0) & (l2 >= 0)
            if not ins.any(): continue
            zz = l0 * zs[0] + l1 * zs[1] + l2 * zs[2]; sub = zb[y0:y1 + 1, x0:x1 + 1]; upd = ins & (zz < sub)
            sub[upd] = zz[upd]; ib[y0:y1 + 1, x0:x1 + 1][upd] = nid[t]
        u, cnt = np.unique(ib[ib >= 0], return_counts=True); out.append(dict(zip(u.tolist(), cnt.tolist())))
    return out


def check(eid, cand):
    m0 = Model(os.path.join(ROOT, 'old', 'V0.3.6', 'assets', 'models', eid + '.glb')); m1 = Model(cand)
    bb = (m0.V[m0.T.ravel()].min(0), m0.V[m0.T.ravel()].max(0))
    c0, c1 = counts(m0, bb), counts(m1, bb); names = [n.get('name', '') for n in m0.g.j['nodes']]
    flag = []
    for k in set().union(*c0):
        vi = max(range(len(c0)), key=lambda q: c0[q].get(k, 0)); v = c0[vi].get(k, 0)   # 原模型最看得清楚的那個方向
        if v >= 12 and c1[vi].get(k, 0) < 0.45 * v: flag.append(f'{names[k]} {c1[vi].get(k, 0)}/{v}（yaw {vi * 60}）')
    return flag


if __name__ == '__main__':
    ids = sys.argv[1].split(','); res = {}
    for d in sys.argv[2:]:
        for i in ids:
            f = os.path.join(d, i + '.glb')
            if not os.path.exists(f): continue
            fl = check(i, f); res[f'{os.path.basename(os.path.normpath(d))}/{i}'] = fl
            print(f'{os.path.basename(os.path.normpath(d))}/{i}：', '、'.join(fl) or '沒有部位被埋', flush=True)
    json.dump(res, open(os.path.join(HERE, '..', 'visible.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
