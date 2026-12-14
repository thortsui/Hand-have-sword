# -*- coding: utf-8 -*-
"""
anime_c_enhance.py — make_anime_c.py 的 Blender 段第二步：加裝飾（窗戶、木箱 X 木條）、切紋路、烘硬邊陰影
（在 Blender MCP 裡跑，只用 numpy＋mathutils.bvhtree；座標一律 glTF（Y 朝上）、每個網格的父節點空間）

使用者看了第一版對照圖（2026-12-14）：「陰影多一點，但是不需要有細微的光影，但是陰影也是需要有呈現出來的 並且避免完全素色的牆面或者地板
它可以上面有一點紋路像是木頭箱上面可以放那個X狀的木頭不同顏色的牆壁上也可以多很多窗戶進行裝飾」。對應：
  1. windows()：牆上自動加窗戶（窗框、十字窗格、玻璃 win、窗台、百葉、中畫質加花台）。窗戶左右對稱 → 只做右半邊再鏡像（mirror_half）。
     位置：面向街道的灰泥／石牆，格點取樣，從牆前 1 m 往牆打 5～9 條射線，全部打到「同一面牆、同一平面（±1.5 cm）」才放
     （= 前面沒有木條、招牌、舊窗戶擋著，而且整扇窗都在牆上）；窗戶所有零件往牆裡插 1 cm（不懸空）。
  2. crate_x()：木箱四面加 X 形斜木條（深色木）。木箱用 realism_lib.crate 的特徵找：4 根 3×3 cm 的立柱（beam）排成矩形；
     斜條貼在板條外面、往裡插 4 mm（不懸空）。
  3. slice_patterns()：照規則把地面切成石板格、石牆切成石塊（錯縫）、木板切成板條、屋頂切成瓦列；每格一個 key（bake 依 key 給色差）。
     只在父節點沒有旋轉的網格做（整條街合併網格、獨立道具都是），用多邊形裁切（Sutherland–Hodgman）沿世界軸切。
  4. shadows()：烘「硬邊」陰影：每個面向太陽的三角形，三個角往太陽打射線（BVH）；三角形一半亮一半暗就切成 4 個再測，
     直到邊長 < min_edge；最後每個三角形只有「亮」或「影」兩種（平面著色、沒有漸層）→ S 旗標，bake 乘陰影色。
     背向太陽的面不用打（執行期 toon 兩階光影自己就會暗）。樹（實例）只當遮擋物、不收陰影。
"""
import math

import numpy as np

STAT = {}      # 每種紋路多出來的三角形（slice_patterns 累計，給紀錄用）


# ───────────────────────── 小工具 ─────────────────────────
def box_tris(c, U, V, N, hu, hv, n0, n1):
    """方盒：中心 c、軸 U（寬）V（高）N（厚，朝外）、半寬 hu、半高 hv、厚度從 n0 到 n1（沿 N）→ (12,3,3)，法線朝外"""
    out = []
    corners = {}
    for su in (-1, 1):
        for sv in (-1, 1):
            for sn, nn in ((0, n0), (1, n1)):
                corners[(su, sv, sn)] = c + U * su * hu + V * sv * hv + N * nn
    faces = [((1, -1, 0), (1, 1, 0), (1, 1, 1), (1, -1, 1)), ((-1, -1, 1), (-1, 1, 1), (-1, 1, 0), (-1, -1, 0)),
             ((-1, 1, 0), (-1, 1, 1), (1, 1, 1), (1, 1, 0)), ((-1, -1, 1), (-1, -1, 0), (1, -1, 0), (1, -1, 1)),
             ((-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)), ((-1, 1, 0), (1, 1, 0), (1, -1, 0), (-1, -1, 0))]
    cen = c + N * (n0 + n1) / 2
    for f in faces:
        q = [corners[k] for k in f]
        for t in ((q[0], q[1], q[2]), (q[0], q[2], q[3])):
            t = np.array(t)
            nrm = np.cross(t[1] - t[0], t[2] - t[0])
            if nrm @ (t.mean(0) - cen) < 0:
                t = t[[0, 2, 1]]
            out.append(t)
    return np.array(out)


def chamfer_box(c, U, V, N, hu, hv, n0, n1, ch=0.008):
    """正面倒角的方盒（寫實高清版的窗框、窗台、百葉用）：背面＋四個側面＋正面四邊各切一條 ch 寬的斜面 → 20 面。法線朝外。"""
    ch = min(ch, hu * 0.45, hv * 0.45, (n1 - n0) * 0.45)
    def pt(su, sv, n, ins=0.0):
        return c + U * su * (hu - ins) + V * sv * (hv - ins) + N * n
    B = [pt(su, sv, n0) for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    F = [pt(su, sv, n1 - ch) for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    I = [pt(su, sv, n1, ch) for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    quads = [(B[3], B[2], B[1], B[0]), (I[0], I[1], I[2], I[3])]
    for k in range(4):
        k2 = (k + 1) % 4
        quads.append((B[k], B[k2], F[k2], F[k]))
        quads.append((F[k], F[k2], I[k2], I[k]))
    cen = c + N * (n0 + n1) / 2
    out = []
    for q in quads:
        for t in ((q[0], q[1], q[2]), (q[0], q[2], q[3])):
            t = np.array(t)
            if np.cross(t[1] - t[0], t[2] - t[0]) @ (t.mean(0) - cen) < 0:
                t = t[[0, 2, 1]]
            out.append(t)
    return np.array(out)


def mirror_half(parts, c, U):
    """左右對稱（對稱面＝過 c、法線 U）：parts＝[(tris, mat), …] 只有右半邊（u ≥ 0），鏡像出左半邊（翻轉繞序）。
    跨在中線上的零件（u 範圍含 0）不鏡像（只做一次）。"""
    out = list(parts)
    for T, m, center in parts:
        if center:
            continue
        u = (T - c) @ U
        Tm = T - 2 * u[..., None] * U
        out.append((Tm[:, [0, 2, 1]], m, False))
    return out


def tri_normals(P):
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    return n / np.maximum(ln, 1e-12), ln[:, 0] / 2


def to_bvh(Pw):
    from mathutils.bvhtree import BVHTree
    V = Pw.reshape(-1, 3)
    return BVHTree.FromPolygons([tuple(v) for v in V.tolist()], [(3 * i, 3 * i + 1, 3 * i + 2) for i in range(len(Pw))], all_triangles=True)


def ray_hits(bvh, O, D, dist=400.0):
    """每條射線：(命中三角形索引 或 -1, 距離)"""
    from mathutils import Vector
    idx = np.full(len(O), -1, np.int64); dd = np.full(len(O), np.inf)
    for i in range(len(O)):
        loc, nrm, k, d = bvh.ray_cast(Vector(O[i]), Vector(D[i]), dist)
        if k is not None:
            idx[i] = k; dd[i] = d
    return idx, dd


# ───────────────────────── 1. 窗戶 ─────────────────────────
def window_parts(c, U, V, N, W, rng, mats_pool, mid):
    """一扇窗（世界座標）：c＝窗中心（牆面上）、U 牆面水平、V 上、N 朝外。只做右半邊＋中線零件，再 mirror_half。"""
    w, h = W['size']
    fb, mt = W['frame'], W['muntin']
    BX = (lambda *a: chamfer_box(*a, ch=W['bevel'])) if W.get('bevel') else box_tris   # 高清（極高）：窗框、窗台、百葉正面倒角
    hw, hh = w / 2, h / 2
    P = []
    frame_m = W['frame_mat']
    # 2026-12-14 使用者規則：「兩個面只能互相插入或者相交 覆蓋 不能在同一個座標位置疊起來」→ 每個零件的前後面、端面都錯開 2～5 mm、
    #   相接的地方插進去（不共面）。牆面在 n＝0，所有零件背面都在牆裡（≤ −4 mm）。
    # 右框（鏡像出左框）：整個高度；上下框（跨中線）：插進左右框 4 mm、上下緣比左右框少 3 mm、前後也錯開
    P.append((BX(c + U * (hw - fb / 2), U, V, N, fb / 2, hh, -0.012, 0.06), frame_m, False))
    for sv in (1, -1):
        P.append((BX(c + V * sv * (hh - fb / 2 - 0.0015), U, V, N, hw - fb + 0.006, fb / 2 - 0.0015, -0.010, 0.057), frame_m, True))   # 插進左右框 6 mm（玻璃 4 mm、窗格 2 mm：端面全部錯開）
    # 玻璃（插進窗框 4 mm；win＝夜裡會亮）＋十字窗格（插進窗框 4 mm；橫的比直的薄 3 mm，交叉處不共面）
    P.append((box_tris(c, U, V, N, hw - fb + 0.004, hh - fb + 0.004, -0.008, 0.015), 'win', True))
    # 窗格只插進窗框 2 mm（玻璃插 4 mm）→ 端面不跟玻璃共面（第一次兩個都 4 mm：玻璃×窗格 728 組共面）
    P.append((box_tris(c, U, V, N, mt / 2, hh - fb + 0.002, -0.005, 0.040), frame_m, True))
    P.append((box_tris(c, U, V, N, hw - fb + 0.002, mt / 2 - 0.002, -0.004, 0.037), frame_m, True))
    # 窗台（插進牆 1.3 cm、往外 14 cm；上緣插進窗框下緣 5 mm）
    sill_c = c - V * (hh + 0.025 - 0.005)
    P.append((BX(sill_c, U, V, N, hw + 0.07, 0.025, -0.013, 0.14), W['sill_mat'], True))
    # 百葉（貼在窗框外側，插進牆 1 cm）
    if rng.random() < W['shutter_p']:
        sm = mats_pool['shutter'][rng.integers(len(mats_pool['shutter']))]
        P.append((BX(c + U * (hw + hw / 2 + 0.005), U, V, N, hw / 2, hh - 0.002, -0.011, 0.03), sm, False))
    # 花台（中畫質）：窗台下面掛一個木盒（上緣插進窗台 5 mm、背面插進牆 1 cm），上面 3 朵低面花（插進盒頂 1 cm）
    if (mid or W.get('flowerbox_all_levels')) and rng.random() < W['flowerbox_p']:
        # 花台往外伸到 30 cm（比窗台的 14 cm 遠）、花長在窗台前面（n 0.17～0.27）→ 花不會插進窗台、前後面也不跟窗台共面（第一次 256 組共面）
        bc = sill_c - V * (0.025 + 0.08 - 0.005)
        P.append((box_tris(bc, U, V, N, hw, 0.08, -0.016, 0.30), 'wood', True))
        top = bc + V * 0.08
        fl = mats_pool['flower']
        for k, du in enumerate((-hw * 0.6, 0.0, hw * 0.6)):
            fm = fl[rng.integers(len(fl))]
            P.append((box_tris(top + U * du + V * 0.04, U, V, N, 0.06, 0.05, 0.17, 0.27), fm, True))
    return mirror_half(P, c, U)


def windows(meshes, R, lv, rng):
    """meshes：{名稱: dict(P (m,3,3) 父空間, W 4×4 父世界矩陣, mats, M, n)}；在符合的牆面加窗戶（直接加進那個網格）"""
    W = R.get('windows')
    if not W or not lv_get(W.get('on', True), lv):
        return 0
    mid = lv == 'm'
    # 遮擋物 BVH（世界座標）＋每個三角形的材質名
    allP, allMat, owner = [], [], []
    for name, d in meshes.items():
        for Wm in d['Ws']:
            Pw = d['P'] @ Wm[:3, :3].T + Wm[:3, 3]
            allP.append(Pw); allMat += [d['mats'][i] for i in d['M']]; owner += [name] * len(Pw)
    AP = np.concatenate(allP)
    bvh = to_bvh(AP)
    import fnmatch
    wallpat = W['wall_mats']
    isw = np.array([any(fnmatch.fnmatchcase(base(m), p) for p in wallpat) for m in allMat])
    N_, A_ = tri_normals(AP)
    cen = AP.mean(1)
    cz = (R['corridor_z'][0] + R['corridor_z'][1]) / 2
    cand = np.where(isw & (np.abs(N_[:, 1]) < 0.05) & (A_ > 0.3) & (cen[:, 1] > W['y_range'][0]) & (cen[:, 1] < W['y_range'][1])
                    & (cen[:, 0] > R['corridor_x'][0]) & (cen[:, 0] < R['corridor_x'][1])
                    & (np.abs(N_[:, 2]) > 0.95) & (np.sign(N_[:, 2]) == np.sign(cz - cen[:, 2])))[0]
    step_u, step_v = lv_get(W['step'], lv)
    w, h = W['size']
    placed = []
    seen = set()
    add = {}
    nwin = 0
    for t in cand:
        T = AP[t]; n = N_[t]
        U = np.array([1.0, 0, 0]) * (1 if n[2] > 0 else -1); V = np.array([0, 1.0, 0])
        lo, hi = T.min(0), T.max(0)
        plane = float(n @ T[0])
        for x in np.arange(math.floor(lo[0] / step_u) * step_u + step_u / 2, hi[0], step_u):
            for y in np.arange(math.floor(lo[1] / step_v) * step_v + step_v / 2, hi[1], step_v):
                key = (round(x, 2), round(y, 2), round(plane, 2), int(np.sign(n[2])))
                if key in seen:
                    continue
                seen.add(key)
                if rng.random() > lv_get(W['prob'], lv):
                    continue
                c = np.array([x, y, (plane - n[0] * x - n[1] * y) / n[2]])
                # 整扇窗＋百葉範圍都要是同一面牆
                ext_u = w * 1.0 + 0.06
                pts = [c + U * su * ext_u + V * sv * (h / 2 + 0.08) for su in (-1, 0, 1) for sv in (-1, 0, 1)]
                O = np.array(pts) + n * 1.0; D = np.tile(-n, (len(pts), 1))
                hi_, dd = ray_hits(bvh, O, D, 2.0)
                if (hi_ < 0).any():
                    continue
                if not all(isw[k] and abs(N_[k] @ n) > 0.99 and abs(float(N_[k] @ AP[k][0]) - plane) < 0.015 for k in hi_):
                    continue
                if any(abs(p[0][0] - x) < w * 2.2 + 0.1 and abs(p[0][1] - y) < h + 0.3 and abs(p[1] - plane) < 0.2 for p in placed):
                    continue
                placed.append(((x, y), plane))
                parts = window_parts(c, U, V, n, W, rng, W['pool'], mid)
                nm = owner[t]
                add.setdefault(nm, []).extend(parts)
                nwin += 1
    if W.get('_collect') is not None:          # 寫實高清版（make_street_hd.py）：零件不併進網格，另外收集（世界座標、材質名）
        for nm, parts in add.items():
            W['_collect'].extend((T, m) for T, m, _ in parts)
        return nwin
    for nm, parts in add.items():
        d = meshes[nm]
        Winv = np.linalg.inv(d['Ws'][0])
        for T, m, _ in parts:
            Tp = T @ Winv[:3, :3].T + Winv[:3, 3]
            append_tris(d, Tp, m)
    return nwin


def append_tris(d, T, mat):
    if mat not in d['mats']:
        d['mats'].append(mat)
    mi = d['mats'].index(mat)
    d['P'] = np.concatenate([d['P'], T]); d['UV'] = np.concatenate([d['UV'], np.zeros((len(T), 3, 2))])
    d['M'] = np.concatenate([d['M'], np.full(len(T), mi)])
    for k, v in (('O', False), ('Q', -1), ('K', 0), ('S', 0)):
        if k in d:
            d[k] = np.concatenate([d[k], np.full(len(T), v, d[k].dtype)])


def base(n):
    return n[:-4] if n and n.endswith('_end') else n


def lv_get(v, lv):
    return v[lv] if isinstance(v, dict) and lv in v else v


# ───────────────────────── 2. 木箱 X 木條 ─────────────────────────
def crate_x(meshes, posts, R, lv):
    """posts：{網格名: [(x0,x1,y0,y1,z0,z1) 立柱外框（父空間）…]} → 找 4 根排成矩形的立柱 → 四面加 X 斜條"""
    C = R.get('crate_x')
    if not C or not lv_get(C.get('on', True), lv):
        return 0
    n = 0
    for nm, ps in posts.items():
        d = meshes[nm]
        groups = {}
        for p in ps:
            groups.setdefault((round(p[2], 2), round(p[3], 2)), []).append(p)
        for (y0, y1), g in groups.items():
            used = set()
            for i, a in enumerate(g):
                if i in used:
                    continue
                # 同一個箱子：另外 3 根在 1.2 m 內、x 兩種值、z 兩種值
                near = [k for k, b in enumerate(g) if k not in used and abs(b[0] - a[0]) < 1.3 and abs(b[4] - a[4]) < 1.3]
                if len(near) < 4:
                    continue
                pts = [g[k] for k in near[:4]]
                x0 = min(p[0] for p in pts); x1 = max(p[1] for p in pts); z0 = min(p[4] for p in pts); z1 = max(p[5] for p in pts)
                if not (0.25 < x1 - x0 < 1.3 and 0.25 < z1 - z0 < 1.3):
                    continue
                # 四面都要有板條（立柱外側 1.2 cm 內有木頭面）才是木箱；只有 4 根腳的桌椅不加（第一次桌腳加了斜條 → 懸空 7.6 mm）
                if not has_slats(d, x0, x1, y0, y1, z0, z1, C['slat_t']):
                    continue
                used.update(near[:4])
                st = C['slat_t']
                yc, hv = (y0 + y1) / 2, (y1 - y0) / 2 - 0.01
                for side in range(4):
                    if side < 2:
                        Nn = np.array([0, 0, -1.0 if side == 0 else 1.0]); pl = (z0 - st) if side == 0 else (z1 + st)
                        c = np.array([(x0 + x1) / 2, yc, pl]); U = np.array([1.0, 0, 0]); hu = (x1 - x0) / 2 - 0.01
                    else:
                        Nn = np.array([-1.0 if side == 2 else 1.0, 0, 0]); pl = (x0 - st) if side == 2 else (x1 + st)
                        c = np.array([pl, yc, (z0 + z1) / 2]); U = np.array([0, 0, 1.0]); hu = (z1 - z0) / 2 - 0.01
                    for di, sgn in enumerate((1, -1)):     # 兩條斜條在中間交叉：第二條前後各錯開 3 mm（不共面）
                        A = np.array([hu * 2, hv * 2 * sgn]); L = float(np.linalg.norm(A))
                        a_dir = (U * A[0] + np.array([0, 1.0, 0]) * A[1]) / L
                        b_dir = np.cross(Nn, a_dir)
                        # 厚度從立柱外面（往裡 st＋4 mm）到板條外 thick：一定碰到立柱（有的箱子板條在立柱裡面，只插 4 mm 會差 7.6 mm 懸空）
                        # 背面插進立柱 8／12 mm（第一次 4／1 mm：跟立柱外面、板條內面在 1 mm 內＝共面）
                        T = box_tris(c, a_dir, b_dir, Nn, L / 2 - 0.02 - di * 0.003, C['width'] / 2, -(st + 0.008 + di * 0.004), C['thick'] + di * 0.003)
                        append_tris(d, T, C['mat'])
                n += 1
    return n


def has_slats(d, x0, x1, y0, y1, z0, z1, st):
    c = d['P'].mean(1)
    inb = (c[:, 1] > y0) & (c[:, 1] < y1)
    sides = [(np.abs(c[:, 2] - (z0 - st / 2)) < 0.01) & (c[:, 0] > x0) & (c[:, 0] < x1),
             (np.abs(c[:, 2] - (z1 + st / 2)) < 0.01) & (c[:, 0] > x0) & (c[:, 0] < x1),
             (np.abs(c[:, 0] - (x0 - st / 2)) < 0.01) & (c[:, 2] > z0) & (c[:, 2] < z1),
             (np.abs(c[:, 0] - (x1 + st / 2)) < 0.01) & (c[:, 2] > z0) & (c[:, 2] < z1)]
    return all((s_ & inb).sum() >= 2 for s_ in sides)


# ───────────────────────── 3. 紋路（切格） ─────────────────────────
def clip_axis(poly, axis, lines):
    """凸多邊形（list of (pos(3), uv(2))）沿 axis 被一組平行線切開 → [(片, 第幾格)]"""
    vals = [p[0][axis] for p in poly]
    lo, hi = min(vals), max(vals)
    out = []
    ls = [l for l in lines if lo < l < hi]
    bounds = [-np.inf] + ls + [np.inf]
    for k in range(len(bounds) - 1):
        a, b = bounds[k], bounds[k + 1]
        piece = clip_half(clip_half(poly, axis, a, True), axis, b, False)
        if len(piece) >= 3:
            out.append((piece, k + (np.searchsorted(lines, lo) if len(lines) else 0)))
    return out


def clip_half(poly, axis, v, keep_ge):
    if not np.isfinite(v) or not poly:
        return poly
    res = []
    n = len(poly)
    for i in range(n):
        P, Q = poly[i], poly[(i + 1) % n]
        pi = (P[0][axis] >= v) if keep_ge else (P[0][axis] <= v)
        qi = (Q[0][axis] >= v) if keep_ge else (Q[0][axis] <= v)
        if pi:
            res.append(P)
        if pi != qi:
            t = (v - P[0][axis]) / (Q[0][axis] - P[0][axis])
            res.append((P[0] + (Q[0] - P[0]) * t, P[1] + (Q[1] - P[1]) * t))
    return res


def slice_patterns(d, R, lv, W):
    """依規則把材質符合的三角形切格；回傳新增的三角形數。d 加上 Q（圖樣編號，-1＝沒有）、K（格子 key）"""
    import fnmatch
    pats = [p for p in R.get('patterns', []) if lv_get(p.get('on', True), lv)]
    m = len(d['P'])
    d.setdefault('Q', np.full(m, -1, np.int32)); d.setdefault('K', np.zeros(m, np.int64))
    if not pats or not np.allclose(W[:3, :3], np.eye(3)):
        return 0
    off = W[:3, 3]
    N_, A_ = tri_normals(d['P'])
    vis = visible_from(d['P'] + off, R.get('view_boxes'))      # 從鏡頭範圍看不到的面（房子背面、室內地板背面）不切
    newP, newUV, newM, newQ, newK, newO, keep = [], [], [], [], [], [], np.ones(m, bool)
    for qi, pat in enumerate(pats):
        mats_ok = [i for i, mn in enumerate(d['mats']) if any(fnmatch.fnmatchcase(base(mn), p) for p in pat['mats'])]
        if not mats_ok:
            continue
        ori = pat['facing']          # 'up'｜'wall'｜'slope'
        if ori == 'up':
            sel = N_[:, 1] > 0.9
        elif ori == 'wall':
            sel = np.abs(N_[:, 1]) < 0.2
        else:
            sel = (N_[:, 1] > 0.2) & (N_[:, 1] < 0.95)
        sel &= np.isin(d['M'], mats_ok) & keep & vis
        rows_sz, cols_sz = lv_get(pat['size'], lv)
        for t in np.where(sel)[0]:
            n = N_[t]
            if ori == 'up':
                ra, ca = 0, 2          # 列沿 x、行沿 z
            else:
                ra = 1                 # 牆／屋頂：列＝高度
                ca = 0 if abs(n[2]) >= abs(n[0]) else 2
            if A_[t] < pat.get('min_area', 0.4):      # 小零件（路緣石、角石）本來就是一塊一塊的，不切
                continue
            poly = [(d['P'][t, k] + off, d['UV'][t, k]) for k in range(3)]
            vr = [p[0][ra] for p in poly]
            rl = list(np.arange(math.floor(min(vr) / rows_sz) * rows_sz, max(vr) + rows_sz, rows_sz)) if rows_sz else []
            pieces = clip_axis(poly, ra, rl) if rows_sz else [(poly, 0)]
            outp = []
            for pc, r in pieces:
                row = int(math.floor(np.mean([p[0][ra] for p in pc]) / rows_sz)) if rows_sz else 0
                if cols_sz:
                    sh = (cols_sz / 2) if (pat.get('stagger') and row % 2) else 0.0
                    vc = [p[0][ca] for p in pc]
                    cl = list(np.arange(math.floor((min(vc) - sh) / cols_sz) * cols_sz + sh, max(vc) + cols_sz, cols_sz))
                    for pc2, _ in clip_axis(pc, ca, cl):
                        col = int(math.floor((np.mean([p[0][ca] for p in pc2]) - sh) / cols_sz))
                        outp.append((pc2, row, col))
                else:
                    outp.append((pc, row, 0))
            if len(outp) <= 1 and pat.get('min_split', True):
                # 沒切開也要給格子 key（同一格一個色）
                pass
            keep[t] = False
            STAT[qi] = STAT.get(qi, 0) + sum(len(pc) - 2 for pc, _, _ in outp) - 1
            for pc, row, col in outp:
                for k in range(1, len(pc) - 1):
                    tri = np.array([pc[0][0], pc[k][0], pc[k + 1][0]]) - off
                    # 切出來的細長碎片（面積 < 1 mm² 或最短高 < 0.5 mm）丟掉：幾乎共線的三角形會讓 scene_realism 的距離算出 NaN，
                    #   整個零件被當成沒接觸（第一次中畫質「懸空」32 群都是這個）
                    ar = np.linalg.norm(np.cross(tri[1] - tri[0], tri[2] - tri[0]))
                    el = max(np.linalg.norm(tri[0] - tri[1]), np.linalg.norm(tri[1] - tri[2]), np.linalg.norm(tri[2] - tri[0]))
                    if ar < 2e-6 or ar / max(el, 1e-9) < 5e-4:
                        continue
                    newP.append(tri); newUV.append(np.array([pc[0][1], pc[k][1], pc[k + 1][1]]))
                    newM.append(d['M'][t]); newQ.append(qi); newK.append(hash((row, col, qi)) & 0x7fffffff); newO.append(d['O'][t] if 'O' in d else False)
    if not newP:
        return 0
    added = len(newP) - int((~keep).sum())
    d['P'] = np.concatenate([d['P'][keep], np.array(newP)]); d['UV'] = np.concatenate([d['UV'][keep], np.array(newUV)])
    d['M'] = np.concatenate([d['M'][keep], np.array(newM)]); d['Q'] = np.concatenate([d['Q'][keep], np.array(newQ, np.int32)])
    d['K'] = np.concatenate([d['K'][keep], np.array(newK, np.int64)])
    if 'O' in d:
        d['O'] = np.concatenate([d['O'][keep], np.array(newO, bool)])
    if 'S' in d:
        d['S'] = np.concatenate([d['S'][keep], np.zeros(len(newP), np.uint8)])
    return added


def visible_from(Pw, boxes):
    """三角形正面朝向任一個鏡頭範圍（軸對齊盒）的任一角 → True（跟 make_anime_c.back_from_all 相反）"""
    if not boxes:
        return np.ones(len(Pw), bool)
    N, _ = tri_normals(Pw)
    nd = (N * Pw.mean(1)).sum(1)
    v = np.zeros(len(Pw), bool)
    for b in boxes:
        lo, hi = np.array(b['lo'], float), np.array(b['hi'], float)
        v |= np.where(N > 0, N * hi, N * lo).sum(1) > nd - 0.01
    return v


# ───────────────────────── 4. 硬邊陰影 ─────────────────────────
def shadows(meshes, R, lv, skip_mat, split_mat=lambda mn: True):
    S = R.get('shadow')
    if not S or not lv_get(S.get('on', True), lv):
        return dict(rays=0)
    L = np.array(S['sun_dir'], float); L /= np.linalg.norm(L)
    min_edge = lv_get(S['min_edge'], lv); max_depth = lv_get(S.get('max_depth', 6), lv)
    allP = []
    for name, d in meshes.items():
        for Wm in d['Ws']:
            allP.append(d['P'] @ Wm[:3, :3].T + Wm[:3, 3])
    bvh = to_bvh(np.concatenate(allP))
    from mathutils import Vector
    nray = [0]

    def lit(pts, nrm):
        O = pts + nrm * 0.012 + L * 0.006
        out = np.ones(len(O), bool)
        for i in range(len(O)):
            loc, _, k, _ = bvh.ray_cast(Vector(O[i]), Vector(L), 300.0)
            out[i] = k is None
        nray[0] += len(O)
        return out
    stats = dict(split=0, shadowed=0, faces=0)
    for name, d in meshes.items():
        m = len(d['P'])
        d['S'] = np.zeros(m, np.uint8)
        if len(d['Ws']) != 1 or m == 0:
            continue
        Wm = d['Ws'][0]
        Pw = d['P'] @ Wm[:3, :3].T + Wm[:3, 3]
        N_, _ = tri_normals(Pw)
        face = (N_ @ L > 0.03) & ~np.array([skip_mat(d['mats'][i]) for i in d['M']])
        can_split = np.array([split_mat(d['mats'][i]) for i in d['M']]) & visible_from(Pw, R.get('view_boxes'))      # 只有看得到的地面、牆面切細（道具小零件用重心一條射線定案）
        idx = np.where(face)[0]
        stats['faces'] += len(idx)
        # 每個三角形：角點可見度 → 一致就定案；不一致且夠大 → 四分再測
        newP, newUV, newSrc, newS = [], [], [], []
        Sres = d['S']
        corner_lit = lit(Pw[idx].reshape(-1, 3), np.repeat(N_[idx], 3, 0)).reshape(-1, 3)
        Winv = np.linalg.inv(Wm)
        stack = [(Pw[t], d['UV'][t], t, corner_lit[i], 0) for i, t in enumerate(idx)]
        split_src = set()
        while stack:
            T, UV, src, cl, depth = stack.pop()
            if cl.all() or (~cl).all():
                res = 0 if cl.all() else 1
                if depth == 0:
                    Sres[src] = res
                else:
                    newP.append(T); newUV.append(UV); newSrc.append(src); newS.append(res)
                continue
            emax = max(np.linalg.norm(T[0] - T[1]), np.linalg.norm(T[1] - T[2]), np.linalg.norm(T[2] - T[0]))
            if emax < min_edge or depth >= max_depth or not can_split[src]:
                c = lit(T.mean(0)[None], N_[src][None])[0]
                res = 0 if c else 1
                if depth == 0:
                    Sres[src] = res
                else:
                    newP.append(T); newUV.append(UV); newSrc.append(src); newS.append(res)
                continue
            split_src.add(src)
            m01, m12, m20 = (T[0] + T[1]) / 2, (T[1] + T[2]) / 2, (T[2] + T[0]) / 2
            u01, u12, u20 = (UV[0] + UV[1]) / 2, (UV[1] + UV[2]) / 2, (UV[2] + UV[0]) / 2
            ml = lit(np.array([m01, m12, m20]), np.tile(N_[src], (3, 1)))
            kids = [((T[0], m01, m20), (UV[0], u01, u20), (cl[0], ml[0], ml[2])),
                    ((m01, T[1], m12), (u01, UV[1], u12), (ml[0], cl[1], ml[1])),
                    ((m20, m12, T[2]), (u20, u12, UV[2]), (ml[2], ml[1], cl[2])),
                    ((m01, m12, m20), (u01, u12, u20), (ml[0], ml[1], ml[2]))]
            for kt, ku, kc in kids:
                stack.append((np.array(kt), np.array(ku), src, np.array(kc), depth + 1))
        stats['split'] += len(split_src)
        if newP:
            keep = np.ones(m, bool); keep[list(split_src)] = False
            src = np.array(newSrc)
            NP = np.array(newP) @ Winv[:3, :3].T + Winv[:3, 3]
            d['P'] = np.concatenate([d['P'][keep], NP]); d['UV'] = np.concatenate([d['UV'][keep], np.array(newUV)])
            for k in ('M', 'O', 'Q', 'K'):
                if k in d:
                    d[k] = np.concatenate([d[k][keep], d[k][src]])
            d['S'] = np.concatenate([Sres[keep], np.array(newS, np.uint8)])
        stats['shadowed'] += int(d['S'].sum())
    stats['rays'] = nray[0]
    return stats
