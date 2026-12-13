# -*- coding: utf-8 -*-
"""門窗類物件量測（street.glb）：零件切分、分類、尺寸、懸空、UV 拉伸／轉角連續、彎曲、板縫
用法：python doors_audit.py <street.glb> <out.json>"""
import json, struct, sys, math
import numpy as np
from collections import defaultdict
from scipy.spatial import cKDTree

P = sys.argv[1]
b = open(P, 'rb').read()
jl = struct.unpack('<I', b[12:16])[0]
J = json.loads(b[20:20 + jl]); o = 20 + jl
BIN = b[o + 8:o + 8 + struct.unpack('<I', b[o:o + 4])[0]]
CT = {5126: np.float32, 5123: np.uint16, 5125: np.uint32, 5121: np.uint8}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}


def acc(i):
    a = J['accessors'][i]; bv = J['bufferViews'][a['bufferView']]
    off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    n = NC[a['type']]; dt = CT[a['componentType']]
    st = bv.get('byteStride', 0)
    if st and st != n * np.dtype(dt).itemsize:
        raw = np.frombuffer(BIN, np.uint8, a['count'] * st, off).reshape(a['count'], st)
        return raw[:, :n * np.dtype(dt).itemsize].copy().view(dt).reshape(a['count'], n)
    return np.frombuffer(BIN, dt, a['count'] * n, off).reshape(a['count'], n).astype(np.float64 if dt == np.float32 else np.int64)


def qmat(t, r, s):
    M = np.eye(4)
    if r:
        x, y, z, w = r
        M[:3, :3] = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    if s:
        M[:3, :3] = M[:3, :3] * np.array(s)
    if t:
        M[:3, 3] = t
    return M


MATN = [m['name'] for m in J['materials']]
TILE = {}
# 收集三角形：每個三角形 → 節點、材質、3 頂點、3 UV
TRI_P, TRI_UV, TRI_M, TRI_N = [], [], [], []
for nd in J['nodes']:
    if 'mesh' not in nd:
        continue
    M = qmat(nd.get('translation'), nd.get('rotation'), nd.get('scale'))
    for pr in J['meshes'][nd['mesh']]['primitives']:
        pos = acc(pr['attributes']['POSITION'])
        pos = pos @ M[:3, :3].T + M[:3, 3]
        uv = acc(pr['attributes']['TEXCOORD_0']) if 'TEXCOORD_0' in pr['attributes'] else np.zeros((len(pos), 2))
        idx = acc(pr['indices']).reshape(-1, 3)
        TRI_P.append(pos[idx]); TRI_UV.append(uv[idx])
        TRI_M += [MATN[pr['material']]] * len(idx); TRI_N += [nd['name']] * len(idx)
TP = np.concatenate(TRI_P); TUV = np.concatenate(TRI_UV); TM = np.array(TRI_M); TN = np.array(TRI_N)
NT = len(TP)
fam = np.array([m[:-4] if m.endswith('_end') else m for m in TM])

# ── 零件：同節點、同材質族、頂點位置焊接（1e-4）相連 ──
parent = np.arange(NT)


def find(i):
    while parent[i] != i:
        parent[i] = parent[parent[i]]; i = parent[i]
    return i


key2tri = {}
for t in range(NT):
    for v in TP[t]:
        k = (TN[t], fam[t], round(v[0] * 1e4), round(v[1] * 1e4), round(v[2] * 1e4))
        if k in key2tri:
            a, c = find(t), find(key2tri[k])
            if a != c:
                parent[a] = c
        else:
            key2tri[k] = t
root = np.array([find(i) for i in range(NT)])
comps = defaultdict(list)
for i, r in enumerate(root):
    comps[r].append(i)
print('triangles', NT, 'parts', len(comps))

def obb(pts):
    c = pts.mean(0); u, s, vt = np.linalg.svd(pts - c, full_matrices=False)
    pr = (pts - c) @ vt.T
    ext = pr.max(0) - pr.min(0)
    return c, vt, ext

PARTS = []
for r, tris in comps.items():
    tris = np.array(tris)
    pts = TP[tris].reshape(-1, 3)
    c, ax, ext = obb(np.unique(pts.round(5), axis=0))
    PARTS.append(dict(id=len(PARTS), tris=tris, node=TN[tris[0]], mat=fam[tris[0]], c=c, ax=ax, ext=ext,
                      lo=pts.min(0), hi=pts.max(0)))

# ── 分類 ──
def classify(p):
    m, e = p['mat'], sorted(p['ext'])
    t, w, h = e  # 最薄、中、最長
    y0, y1 = p['lo'][1], p['hi'][1]
    if p['node'].startswith('gate_door') and m == 'wood':
        return 'gate_leaf'
    if p['node'].startswith('gate_door') and m == 'iron':
        return 'gate_iron'
    if m.startswith('shut_') or (m == 'beam' and 0.03 < t < 0.08 and 0.95 < w < 1.25 and 1.8 < h < 2.4):
        if 0.03 < t < 0.08 and 0.9 < w < 1.25 and 1.0 < h < 2.4:
            return 'door_leaf'
        if 0.03 < t < 0.055 and 0.35 < w < 0.8 and 1.0 < h < 1.3:
            return 'shutter'
        if 0.03 < t < 0.06 and 0.5 < w < 0.7 and 2.6 < h < 2.8:
            return 'fold_panel'
        if 0.2 < t < 0.26 and 0.2 < w < 0.26 and 0.8 < h < 1.6:
            return 'flowerbox'
        if 0.03 < t < 0.07 and 1.0 < w < 1.25 and h < 1.3:
            return 'door_leaf_half'
        return 'shut_other'
    if m == 'win':
        return 'glass'
    if m.startswith('linen_') and p['node'].startswith('street') and y0 > 1.8:
        return 'awning'
    if m == 'beam' and 0.04 < t < 0.06 and 0.68 < w < 0.72 and 0.74 < h < 0.78:
        return 'sign_board'
    return None

for p in PARTS:
    p['cls'] = classify(p)
cnt = defaultdict(int)
for p in PARTS:
    if p['cls']:
        cnt[p['cls']] += 1
print(dict(cnt))

# 招牌鐵件、窗框、門框：用位置找（離分類零件 0.3 m 內的 beam/iron/stone_trim）
cent = np.array([p['c'] for p in PARTS])
kd = cKDTree(cent)

# ── 點到三角形距離（向量化） ──
def pt_tri_dist(pts, tri):
    # pts (n,3), tri (m,3,3) → (n,) 最小距離
    best = np.full(len(pts), np.inf)
    A, B, C = tri[:, 0], tri[:, 1], tri[:, 2]
    for s in range(0, len(pts), 256):
        p = pts[s:s + 256][:, None, :]
        ab, ac, ap = B - A, C - A, p - A
        d1 = (ab * ap).sum(-1); d2 = (ac * ap).sum(-1)
        bp = p - B; d3 = (ab * bp).sum(-1); d4 = (ac * bp).sum(-1)
        cp = p - C; d5 = (ab * cp).sum(-1); d6 = (ac * cp).sum(-1)
        va = d3 * d6 - d5 * d4; vb = d5 * d2 - d1 * d6; vc = d1 * d4 - d3 * d2
        den = va + vb + vc; den = np.where(np.abs(den) < 1e-18, 1e-18, den)
        v = vb / den; w = vc / den
        q = A + ab * v[..., None] + ac * w[..., None]
        # 邊界情況：直接取到三邊線段的最近點
        def seg(P0, P1):
            d = P1 - P0; L = (d * d).sum(-1); L = np.where(L < 1e-18, 1e-18, L)
            t = np.clip(((p - P0) * d).sum(-1) / L, 0, 1)
            return P0 + d * t[..., None]
        inside = (va >= 0) & (vb >= 0) & (vc >= 0)
        cands = [np.where(inside[..., None], q, np.inf), seg(A, B), seg(B, C), seg(A, C)]
        dd = np.min([np.linalg.norm(p - cc, axis=-1) for cc in cands], axis=0)
        best[s:s + 256] = dd.min(1)
    return best


def seg_tri_hit(P0, P1, tri):
    """任一線段穿過任一三角形 → True"""
    if len(P0) == 0 or len(tri) == 0:
        return False
    A, B, C = tri[:, 0], tri[:, 1], tri[:, 2]
    e1, e2 = B - A, C - A
    for s in range(0, len(P0), 512):
        o = P0[s:s + 512][:, None]; d = (P1 - P0)[s:s + 512][:, None]
        h = np.cross(d, e2); a = (e1 * h).sum(-1)
        ok = np.abs(a) > 1e-12; f = np.where(ok, 1 / np.where(ok, a, 1), 0)
        sv = o - A; u = f * (sv * h).sum(-1)
        q = np.cross(sv, e1); v = f * (d * q).sum(-1); t = f * (e2 * q).sum(-1)
        hit = ok & (u > 1e-6) & (v > 1e-6) & (u + v < 1 - 1e-6) & (t > 1e-6) & (t < 1 - 1e-6)
        if hit.any():
            return True
    return False


def samples(tris):
    T = TP[tris]
    pts = [T.reshape(-1, 3), T.mean(1), (T[:, 0] + T[:, 1]) / 2, (T[:, 1] + T[:, 2]) / 2, (T[:, 0] + T[:, 2]) / 2]
    # 細分大三角形
    for a, bb, c in ((0.25, 0.25, 0.5), (0.5, 0.25, 0.25), (0.25, 0.5, 0.25)):
        pts.append(T[:, 0] * a + T[:, 1] * bb + T[:, 2] * c)
    return np.concatenate(pts)


def edges(tris):
    T = TP[tris]
    return np.concatenate([T[:, 0], T[:, 1], T[:, 2]]), np.concatenate([T[:, 1], T[:, 2], T[:, 0]])


TLO = TP.min(1); THI = TP.max(1)


def gap(p, margin=0.6):
    """零件 p 到其他零件的最小距離＋有沒有互相穿插；回傳 (gap, 最近零件材質, overlap)"""
    lo, hi = p['lo'] - margin, p['hi'] + margin
    sel = np.where((THI >= lo).all(1) & (TLO <= hi).all(1) & (root != root[p['tris'][0]]))[0]
    if len(sel) == 0:
        return np.inf, None, False
    my = p['tris']
    sp = samples(my)
    d1 = pt_tri_dist(sp, TP[sel])
    # 反向：鄰居的點到我
    sp2 = samples(sel)
    d2 = pt_tri_dist(sp2, TP[my])
    g = min(d1.min(), d2.min())
    # 最近的是誰
    k = d1.argmin()
    # 逐鄰居三角形找最近材質
    dd = pt_tri_dist(sp[k:k + 1].repeat(1, 0), TP[sel][:, :, :])
    near = None
    # 找最近材質（取 d2 最小點的三角形）
    j = sel[np.argmin(np.array([np.min(np.linalg.norm(TP[t] - sp[k], axis=1)) for t in sel]))]
    near = f"{TM[j]}@{TN[j]}"
    a0, a1 = edges(my); b0, b1 = edges(sel)
    ov = seg_tri_hit(a0, a1, TP[sel]) or seg_tri_hit(b0, b1, TP[my])
    return float(g), near, bool(ov)


# ── UV：拉伸（面積比、各向異性）、轉角連續 ──
def uv_stats(tris, tile):
    T = TP[tris]; U = TUV[tris]
    e1, e2 = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
    n = np.cross(e1, e2); A3 = np.linalg.norm(n, axis=1) / 2
    f1, f2 = U[:, 1] - U[:, 0], U[:, 2] - U[:, 0]
    A2 = np.abs(f1[:, 0] * f2[:, 1] - f1[:, 1] * f2[:, 0]) / 2
    ok = A3 > 1e-8
    ratio = np.where(ok, A2 / np.maximum(A3, 1e-12), np.nan) * tile * tile     # 1 = 正常
    # 各向異性：3D 面內正交基 → UV 的 2x2 雅可比的奇異值比
    an = np.full(len(tris), np.nan)
    for i in np.where(ok)[0]:
        x = e1[i] / np.linalg.norm(e1[i]); nn = n[i] / np.linalg.norm(n[i]); y = np.cross(nn, x)
        Pm = np.array([[e1[i] @ x, e2[i] @ x], [e1[i] @ y, e2[i] @ y]])
        Um = np.array([f1[i], f2[i]]).T
        try:
            Jm = Um @ np.linalg.inv(Pm)
            s = np.linalg.svd(Jm, compute_uv=False)
            an[i] = s[0] / max(s[1], 1e-12)
        except np.linalg.LinAlgError:
            pass
    return ratio, an, A3


def corner_seams(tris, tile):
    """同零件中，兩個不共平面的面共用的邊：兩邊 UV 在共用頂點的差（換成公尺，考慮貼圖週期 1）"""
    T = TP[tris]; U = TUV[tris]
    nrm = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); nl = np.linalg.norm(nrm, axis=1, keepdims=True)
    nrm = nrm / np.maximum(nl, 1e-12)
    vmap = defaultdict(list)
    for i in range(len(T)):
        for k in range(3):
            vmap[tuple((T[i, k] * 1e4).round().astype(int))].append((i, k))
    bad = tot = 0; worst = 0
    for key, lst in vmap.items():
        for a in range(len(lst)):
            for c in range(a + 1, len(lst)):
                i, k = lst[a]; j, l = lst[c]
                if abs(nrm[i] @ nrm[j]) > 0.95:
                    continue
                d = U[i, k] - U[j, l]; d = d - np.round(d)
                m = np.linalg.norm(d) * tile
                tot += 1
                if m > 0.02:
                    bad += 1
                worst = max(worst, m)
    return tot, bad, worst


TILES = dict(wood=1.6, floor=1.6, logwood=1.3, woodend=0.6, beam=1.2, iron=1.0, gilt=0.6, win=1.0, stone_trim=1.2,
             stone_step=1.0, stone=2.0)
def tile_of(m):
    if m.startswith('shut_'):
        return 1.6
    if m.startswith('linen_'):
        return 1.2
    return TILES.get(m, 2.0)

# 板縫：plank 貼圖板縫在 u ≡ 0.1445 (mod 0.1768)；shut_*/wood 用 plank
SEAM0, SEAMP = 148 / 1024, 181 / 1024


def board_edges(p):
    """最大面（正面）上：兩側邊緣離最近板縫的距離（公尺）＝邊緣那片「碎板」寬"""
    tris = p['tris']; T = TP[tris]; U = TUV[tris]
    nrm = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); A = np.linalg.norm(nrm, axis=1)
    nrm = nrm / np.maximum(A[:, None], 1e-12)
    thin = p['ax'][np.argmin(p['ext'])]
    front = np.abs(nrm @ thin) > 0.95
    if not front.any():
        return None
    u = U[front][:, :, 0].ravel()
    umin, umax = u.min(), u.max()
    w_m = (umax - umin) * 1.6
    nb = (umax - umin) / SEAMP
    ph0 = ((umin - SEAM0) % SEAMP) * 1.6; ph1 = ((SEAM0 - umax) % SEAMP) * 1.6
    return dict(width=round(w_m, 3), boards=round(nb, 2), left_sliver=round(ph0 if ph0 > 0.005 else 0.283, 3),
                right_sliver=round(ph1 if ph1 > 0.005 else 0.283, 3))


OUT = []
for p in PARTS:
    if not p['cls']:
        continue
    tile = tile_of(p['mat'])
    ratio, an, A3 = uv_stats(p['tris'], tile)
    w = A3 / A3.sum()
    stretched = float(w[(ratio > 2) | (ratio < 0.5)].sum())
    aniso = float(w[an > 1.5].sum())
    g, near, ov = gap(p)
    ct, cb, cw = corner_seams(p['tris'], tile)
    # 彎曲：最薄方向上的頂點分佈是否只有兩個平面
    thin = p['ax'][np.argmin(p['ext'])]
    d = (np.unique(TP[p['tris']].reshape(-1, 3).round(5), axis=0) - p['c']) @ thin
    levels = np.unique(np.abs(d).round(3))
    bend = float(np.abs(np.abs(d) - np.abs(d).max()).max()) if len(levels) > 1 else 0.0
    # 法線方向統計（面數）
    rec = dict(id=p['id'], cls=p['cls'], node=p['node'], mat=p['mat'], center=p['c'].round(3).tolist(),
               ext=sorted(p['ext'].round(3).tolist()), lo=p['lo'].round(3).tolist(), hi=p['hi'].round(3).tolist(),
               tris=len(p['tris']), uv_stretch_area_frac=round(stretched, 3), uv_aniso_frac=round(aniso, 3),
               uv_ratio_med=round(float(np.nanmedian(ratio)), 3), gap=round(g, 4), near=near, overlap=ov,
               corner_edges=ct, corner_uv_breaks=cb, corner_worst_m=round(cw, 3), thin_levels=len(levels))
    if p['mat'].startswith('shut_') or p['mat'] in ('wood', 'beam'):
        rec['boards'] = board_edges(p)
    OUT.append(rec)
json.dump(dict(counts=cnt, parts=OUT), open(sys.argv[2], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('written', len(OUT))
