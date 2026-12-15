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

import collections as _co
PDBG = _co.Counter()   # V0.3.13 落水管路徑失敗原因（除錯用）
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
    # V0.3.13 窗扇（STREET_TRIM_V0313.md）：右半邊做好再跟窗框一起鏡像
    P += sash_parts_new(c, U, V, N, hw - fb, hh - fb, mt, W)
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
        # V0.3.13 收邊（R16）：花台正面上下兩條 0.7 m 稜線包深色木封邊條（包住稜角、各面凸出 6～8 mm、兩端多 6 mm；花在 n 0.17～0.27 不碰到）
        for sv in (1, -1):
            P.append((box_tris(bc + V * sv * 0.074 + N * 0.0, U, V, N, hw + 0.006, 0.014, 0.276, 0.308), W.get('rim_mat', 'wood_dark'), True))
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
    W = dict(W, sash=lv_get(W.get('sash'), lv))       # V0.3.13 窗扇樣式依畫質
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


# ───────────────────────── 5. V0.3.13 商店街造型細節：窗扇、收邊（R16）、雨水槽 ─────────────────────────
# 紀錄：docs/experiments/STREET_TRIM_V0313.md。全部零件都插進支撐面（不懸空），面與面錯開 3～8 mm（不共面），左右對稱的只做一半再鏡像。
# 回傳一律是 [(世界座標三角形 (k,3,3), 材質名, 擁有者網格名 或 None)]；anime 用 merge_parts 併進網格，寫實高清版另外收集。
def orient_to(T, nrm):
    """三角形繞序改成法線跟 nrm（(3,) 或 (k,3)）同向"""
    T = np.array(T, float).reshape(-1, 3, 3)
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    nrm = np.broadcast_to(np.asarray(nrm, float), n.shape)
    flip = np.einsum('ij,ij->i', n, nrm) < 0
    T[flip] = T[flip][:, [0, 2, 1]]
    return T


def quad(a, b, c, d, nrm):
    return orient_to([(a, b, c), (a, c, d)], nrm)


def prism(sec, A, B):
    """凸多邊形截面 sec（相對向量，垂直 A→B）沿 A→B 擠出 → 封閉，法線朝外（凸的 → 用中心判斷）"""
    k = len(sec)
    S0 = [A + s for s in sec]; S1 = [B + s for s in sec]
    cen = (A + B) / 2 + np.mean(sec, 0)
    out = []
    for i in range(k):
        j = (i + 1) % k
        out += [(S0[i], S0[j], S1[j]), (S0[i], S1[j], S1[i])]
    for i in range(1, k - 1):
        out += [(S0[0], S0[i], S0[i + 1]), (S1[0], S1[i + 1], S1[i])]
    T = np.array(out)
    return orient_to(T, T.mean(1) - cen)


def ring_tris(c, U, V, N, u0, u1, v0, v1, bar, n0, n1):
    """長方形框（窗扇）：外框 u0～u1、v0～v1，框條寬 bar，厚度 n0～n1（沿 N）。32 個三角形，封閉，內側面法線朝洞口"""
    P = lambda u, v, n: c + U * u + V * v + N * n
    O = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
    I = [(u0 + bar, v0 + bar), (u1 - bar, v0 + bar), (u1 - bar, v1 - bar), (u0 + bar, v1 - bar)]
    cu, cv = (u0 + u1) / 2, (v0 + v1) / 2
    out = []
    for k in range(4):
        k2 = (k + 1) % 4
        out.append(quad(P(*O[k], n1), P(*O[k2], n1), P(*I[k2], n1), P(*I[k], n1), N))
        out.append(quad(P(*O[k], n0), P(*O[k2], n0), P(*I[k2], n0), P(*I[k], n0), -N))
        mu, mv = (O[k][0] + O[k2][0]) / 2 - cu, (O[k][1] + O[k2][1]) / 2 - cv
        so = U * mu + V * mv; so = so / np.linalg.norm(so)
        out.append(quad(P(*O[k], n0), P(*O[k2], n0), P(*O[k2], n1), P(*O[k], n1), so))
        out.append(quad(P(*I[k], n0), P(*I[k2], n0), P(*I[k2], n1), P(*I[k], n1), -so))
    return np.concatenate(out)


# ── 5a. 窗扇 ──
def sash_parts_new(c, U, V, N, iu, iv, mt, W):
    """新加的窗（window_parts）的窗扇，只回右半邊（u ≥ 0）。iu／iv＝窗框內緣半寬／半高；玻璃前面 n＝0.015，窗格到 0.037～0.040，窗框到 0.057～0.06。
    sash：'bars'＝每半邊中間再加一根直窗格（低畫質，24 面）、'leaf2'＝左右兩扇（每扇一個框，跨過橫窗格）、'pane4'＝四格各一個扇框。
    扇框背面插進玻璃 3 mm（n 0.012）、正面 0.028（比窗格前面退 9 mm）；外緣插進窗框／窗格 3 mm。"""
    mode = W.get('sash')
    if not mode:
        return []
    b = W.get('sash_bar', 0.03)
    if mode == 'bars':
        return [(box_tris(c + U * (iu / 2 + mt / 4), U, V, N, 0.009, iv + 0.003, 0.012, 0.030), W['frame_mat'], False)]
    if mode == 'leaf2':
        return [(ring_tris(c, U, V, N, 0.004, iu + 0.003, -iv - 0.003, iv + 0.003, b, 0.012, 0.028), W['frame_mat'], False)]
    hm = mt / 2 - 0.002
    return [(ring_tris(c, U, V, N, mt / 2 - 0.003, iu + 0.003, -iv - 0.003, -hm + 0.003, b * 0.9, 0.012, 0.028), W['frame_mat'], False),
            (ring_tris(c, U, V, N, mt / 2 - 0.003, iu + 0.003, hm - 0.003, iv + 0.003, b * 0.9, 0.012, 0.028), W['frame_mat'], False)]


def world_bvh(meshes, extra=()):
    allP, allMat, owner = [], [], []
    for name, d in meshes.items():
        for Wm in d['Ws']:
            allP.append(d['P'] @ Wm[:3, :3].T + Wm[:3, 3]); allMat += [d['mats'][i] for i in d['M']]; owner += [name] * len(d['P'])
    for T, m, *_ in extra:
        T = np.asarray(T).reshape(-1, 3, 3)
        allP.append(T); allMat += [m] * len(T); owner += [None] * len(T)
    AP = np.concatenate(allP)
    return AP, np.array(allMat), np.array(owner, dtype=object), to_bvh(AP)


def sashes_existing(meshes, R, lv):
    """原本街上的窗（build_street.window：窗框 7 cm、十字木框 8 cm（橫的在 64% 高）、玻璃 win 在窗框裡）加窗扇。
    找法：win 材質、法線朝街、0.6～0.9 m 寬、0.9～1.25 m 高的玻璃片（前後兩片取靠街那片）；射線確認十字木框在預期位置才加。"""
    S = R.get('sash_existing')
    if not S or not lv_get(S.get('on', True), lv):
        return [], 0
    mode = lv_get(S['mode'], lv)
    AP, AM, AO, bvh = world_bvh(meshes)
    N_, A_ = tri_normals(AP)
    sel = np.where((AM == 'win') & (np.abs(N_[:, 2]) > 0.95))[0]
    cz = (R['corridor_z'][0] + R['corridor_z'][1]) / 2
    panes = {}
    # 同一平面、外框相接的三角形併成一片（玻璃片＝2 個三角形）
    for t in sel:
        T = AP[t]
        key = (round(float(T[:, 2].mean()), 3), int(np.sign(N_[t, 2])))
        panes.setdefault(key, []).append(t)
    found = {}
    for (z, sg), ts in panes.items():
        Tz = AP[ts]
        # 同平面上可能有好幾片（同一排窗）：依 x 分群
        order = np.argsort(Tz[:, :, 0].min(1))
        groups, cur, xmax = [], [], -1e9
        for k in order:
            lo, hi = Tz[k, :, 0].min(), Tz[k, :, 0].max()
            if cur and lo > xmax + 0.01:
                groups.append(cur); cur = []; xmax = -1e9
            cur.append(k); xmax = max(xmax, hi)
        if cur:
            groups.append(cur)
        for g in groups:
            # 同一個 x 範圍裡還要依 y 分（上下兩層樓的窗）
            gy = sorted(g, key=lambda k: Tz[k, :, 1].min())
            sub, cur, ymax = [], [], -1e9
            for k in gy:
                lo, hi = Tz[k, :, 1].min(), Tz[k, :, 1].max()
                if cur and lo > ymax + 0.01:
                    sub.append(cur); cur = []; ymax = -1e9
                cur.append(k); ymax = max(ymax, hi)
            if cur:
                sub.append(cur)
            for s_ in sub:
                pts = Tz[s_].reshape(-1, 3)
                lo, hi = pts.min(0), pts.max(0)
                w, h = hi[0] - lo[0], hi[1] - lo[1]
                if not (0.6 < w < 0.9 and 0.9 < h < 1.25):
                    continue
                out_sg = 1 if cz > z else -1
                k2 = (round(float(lo[0] + hi[0]) / 2, 2), round(float(lo[1] + hi[1]) / 2, 2))
                prev = found.get(k2)
                score = z * out_sg
                if prev is None or score > prev[0]:
                    found[k2] = (score, lo, hi, z, out_sg, AO[ts[s_[0]]])
    out = []
    n = 0
    for k2, (score, lo, hi, z, sg, own) in found.items():
        N = np.array([0, 0, float(sg)]); Vv = np.array([0, 1.0, 0]); U = np.cross(Vv, N)
        cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
        c = np.array([cx, cy, z])
        iu = (hi[0] - lo[0]) / 2
        vb, vt = lo[1] - cy, hi[1] - cy
        y0 = lo[1] - 0.08; wh = hi[1] + 0.07 - y0
        ym = y0 + wh * 0.64 - cy
        # 十字木框在不在：直的打 (0, vb/2)、橫的打 (iu/2, ym)，前面 30 cm 往回打，要打到木框（beam）且在玻璃前面 2～5 cm
        ok = True
        for (pu, pv) in ((0.0, vb / 2), (iu / 2, ym)):
            o = c + U * pu + Vv * pv + N * 0.3
            hit, dd = ray_hits(bvh, o[None], -N[None], 0.6)
            if hit[0] < 0 or AM[hit[0]] not in ('beam', 'beam_end') or not (0.24 < dd[0] < 0.29):
                ok = False
        if not ok:
            continue
        P = []
        if mode == 'bars':
            vm = (vb + ym - 0.04) / 2
            P.append((box_tris(c + U * (0.04 + iu) / 2 + Vv * vm, U, Vv, N, (iu - 0.04) / 2 + 0.003, 0.01, -0.003, 0.02), S['mat'], False))
        elif mode == 'leaf2':
            P.append((ring_tris(c, U, Vv, N, 0.004, iu + 0.003, vb - 0.003, vt + 0.003, S['bar'], -0.003, 0.022), S['mat'], False))
        else:
            P.append((ring_tris(c, U, Vv, N, 0.037, iu + 0.003, vb - 0.003, ym - 0.04 + 0.003, S['bar'], -0.003, 0.022), S['mat'], False))
            P.append((ring_tris(c, U, Vv, N, 0.037, iu + 0.003, ym + 0.04 - 0.003, vt + 0.003, S['bar'], -0.003, 0.022), S['mat'], False))
        for T, m, _ in mirror_half(P, c, U):
            out.append((T, m, own))
        n += 1
    return out, n


def merge_parts(meshes, parts):
    """[(世界三角形, 材質, 擁有者網格)] → 換回擁有者網格的父空間、加在網格尾巴（anime 流程）"""
    for T, m, own in parts:
        d = meshes[own]
        Winv = np.linalg.inv(d['Ws'][0])
        append_tris(d, np.asarray(T) @ Winv[:3, :3].T + Winv[:3, 3], m)


# ── 5b. 收邊（R16）──
def untrimmed_edges(meshes, same_ok=True):
    """用 scene_realism.py 的 R16 演算法（同一份規則表）找沒收邊的外凸稜線；回傳 (稜線 list, 零件 list, 統計)。
    same_ok＝False：同材質 4 mm 內的別的零件不算收邊（相鄰房子的灰泥牆、柵欄木條貼著別的木條：coplanar_fix 推開 3 mm 後就變成沒收邊）"""
    import json as _json
    import scene_realism as SR
    tup = []
    for name, d in meshes.items():
        if len(d['Ws']) != 1 or not len(d['P']):
            continue
        Wm = d['Ws'][0]
        Pw = d['P'] @ Wm[:3, :3].T + Wm[:3, 3]
        for mi in np.unique(d['M']):
            T = Pw[d['M'] == mi]
            tup.append((name, d['mats'][mi], T.reshape(-1, 3), np.arange(len(T) * 3).reshape(-1, 3), None))
    parts = SR.parts_from_meshes(tup)
    C = SR.Ctx(parts, _json.load(open(SR.RULES_PATH, encoding='utf-8')))
    C.r16_same_ok = same_ok
    SR.r16_trim(C)
    return C.r16_edges, parts, C.stats['R16']


def face_width(V, A, e, L, n, f):
    """零件頂點 V 中，落在「過 A、法線 n」平面上（±2 mm）而且在稜線範圍內的點，沿 f 最遠多遠（＝這個面從稜線往裡有多寬）"""
    d = V - A
    on = (np.abs(d @ n) < 0.002) & (d @ e > -0.01) & (d @ e < L + 0.01)
    return float((d[on] @ f).max()) if on.any() else 0.0


def pent_sec(n1, n2, f1, f2, a, b, t, d):
    """稜線截面五邊形：面 1 上蓋 b 寬、面 2 上蓋 a 寬，兩面各凸出 t，往裡插 d（截面在垂直稜線的平面上；凸的）"""
    c = float(n1 @ n2)
    return [f1 * b - n1 * d, f1 * b + n1 * t, (n1 + n2) * t / (1 + c), f2 * a + n2 * t, f2 * a - n2 * d]


def trim_parts(meshes, R, lv):
    """沒收邊的稜線依材質加收邊：石牆直角＝角石（一長一短交錯）、其他石頭／台階＝石條（每塊 ≤ max_len）、灰泥＝木角柱、
    木板＝深色木封邊條；同一排直立木條（柵欄）＝背面加橫撐。參數 R['trim']。"""
    TR = R.get('trim')
    if not TR or not lv_get(TR.get('on', True), lv):
        return [], {}
    import fnmatch
    edges, parts, st0 = untrimmed_edges(meshes)
    if TR.get('strict_mats'):
        # 第二輪（V0.3.13 第 2 次）：同材質貼著也不算收邊，只補 strict_mats（灰泥、石牆、柵欄木條）。第一次只用一般判斷 →
        #   共面修正把相鄰零件推開 3 mm 後，R16 還剩 72 條（柵欄 60、灰泥 10）
        e2, p2, _ = untrimmed_edges(meshes, same_ok=False)
        assert len(p2) == len(parts)
        have = {(tuple(np.round(E['A'], 3)), tuple(np.round(E['B'], 3))) for E in edges}
        extra = [dict(E, strict=True) for E in e2 if (tuple(np.round(E['A'], 3)), tuple(np.round(E['B'], 3))) not in have
                 and any(fnmatch.fnmatchcase(E['mat'], p) for p in TR['strict_mats'])]
        edges = edges + extra
    out = []
    stat = dict(edges=len(edges), strict_extra=sum(1 for E in edges if E.get('strict')), len_m=round(sum(float(np.linalg.norm(E['B'] - E['A'])) for E in edges), 1), blocks=0, battens=0, skipped=0)
    cz = (R['corridor_z'][0] + R['corridor_z'][1]) / 2
    used = set()
    # 柵欄：同一排直立木條的稜線（≥ min_n 條、同高度、同深度）→ 背面加橫撐
    BT = TR.get('battens')
    if BT:
        rows = {}
        for k, E in enumerate(edges):
            ev = E['B'] - E['A']; L = float(np.linalg.norm(ev))
            if not fnmatch.fnmatchcase(E['mat'], BT['mats'][0]) or abs(ev[1]) / L < 0.9:
                continue
            ylo, yhi = sorted((float(E['A'][1]), float(E['B'][1])))
            rows.setdefault((round(ylo / 0.03), round(yhi / 0.03)), []).append(k)
        for _, ks in rows.items():
            # 同高度的稜線在水平面上單連結分群（0.4 m 內算同一排）；排的方向＝分布比較長的水平軸
            #   （第一次用側面法線判斷方向：木條的稜線兩個面一個朝 x、一個朝 z，判不出來 → 橫撐變成 2.5 cm 長的小塊）
            xz = np.array([[float(edges[k]['A'][0]), float(edges[k]['A'][2])] for k in ks])
            lab = np.arange(len(ks))
            for _ in range(len(ks)):
                ch = False
                for a_ in range(len(ks)):
                    nb = np.where(np.linalg.norm(xz - xz[a_], axis=1) < 0.4)[0]
                    m_ = lab[nb].min()
                    if (lab[nb] != m_).any() or lab[a_] != m_:
                        lab[np.isin(lab, lab[nb])] = m_; ch = True
                if not ch:
                    break
            for L_ in np.unique(lab):
                run = [ks[i] for i in np.where(lab == L_)[0]]
                if len(run) < BT['min_n']:
                    continue
                sub = xz[lab == L_]
                axis = 0 if np.ptp(sub[:, 0]) >= np.ptp(sub[:, 1]) else 2
                across = 2 - axis
                vals = [float(edges[k]['A'][across]) for k in run]
                zmid = float(np.mean(vals))
                sg = 1.0 if (zmid > cz if across == 2 else False) else -1.0     # 背面＝離街道中線遠的那一側
                if across == 0:
                    sg = 1.0
                plane = max(vals) if sg > 0 else min(vals)
                lo = min(float(edges[k]['A'][axis]) for k in run) - 0.02; hi = max(float(edges[k]['A'][axis]) for k in run) + 0.02
                ylo = min(min(float(edges[k]['A'][1]), float(edges[k]['B'][1])) for k in run)
                yhi = max(max(float(edges[k]['A'][1]), float(edges[k]['B'][1])) for k in run)
                L = yhi - ylo
                ax = np.zeros(3); ax[axis] = 1.0
                Nn = np.zeros(3); Nn[across] = sg
                hh = BT['h'] / 2
                for fy in BT['at']:
                    yc = min(max(ylo + L * fy, ylo + hh + 0.01), yhi - hh - 0.01)
                    cc = np.zeros(3); cc[axis] = (lo + hi) / 2; cc[1] = yc; cc[across] = plane
                    T = box_tris(cc, ax, np.array([0, 1.0, 0]), Nn, (hi - lo) / 2, hh, -0.003, BT['t'])
                    out.append((T, BT['mat'], parts[edges[run[0]]['part']]['node']))
                    stat['battens'] += 1
                used.update(run)
    for k, E in enumerate(edges):
        if k in used:
            continue
        if E.get('strict') and E['mat'] == 'wood':      # 木板之間的縫（同材質貼著）不加封邊條，只有整排柵欄加橫撐
            continue
        rule = next((r for r in TR['rules'] if any(fnmatch.fnmatchcase(E['mat'], p) for p in r['mats'])
                     and (r.get('vertical') is None or (abs((E['B'] - E['A'])[1]) / np.linalg.norm(E['B'] - E['A']) > 0.9) == r['vertical'])), None)
        if rule is None:
            stat['skipped'] += 1
            continue
        A, B = E['A'].astype(float), E['B'].astype(float)
        L = float(np.linalg.norm(B - A)); e = (B - A) / L
        n1, n2 = E['n1'].astype(float), E['n2'].astype(float)
        f1 = np.cross(n1, e); f1 /= np.linalg.norm(f1)
        f2 = np.cross(n2, e); f2 /= np.linalg.norm(f2)
        # f 要指向面的裡面（從稜線往面 1／面 2 裡走）：凸稜線＝往另一個面法線的反方向
        if f1 @ n2 > 0:
            f1 = -f1
        if f2 @ n1 > 0:
            f2 = -f2
        V = parts[E['part']]['tris'].reshape(-1, 3)
        W1 = face_width(V, A, e, L, n1, f1); W2 = face_width(V, A, e, L, n2, f2)
        if W1 < 0.006 or W2 < 0.006:
            stat['skipped'] += 1
            continue
        t, d = rule['t'], min(rule['d'], 0.45 * min(W1, W2))
        own = parts[E['part']]['node']
        kind = lv_get(rule['kind'], lv)
        e0, e1 = 0.003, L - 0.003
        if kind == 'quoin':
            cs = lv_get(rule['course'], lv); g = rule.get('gap', 0.005)
            nb = max(1, int(round((e1 - e0) / cs))); cs = (e1 - e0) / nb
            for i in range(nb):
                lg, sh = (rule['long'], rule['short']) if i % 2 == 0 else (rule['short'], rule['long'])
                a = min(lg, W2 - 0.003); b = min(sh, W1 - 0.003)
                sec = pent_sec(n1, n2, f1, f2, a, b, t, d)
                out.append((prism(sec, A + e * (e0 + i * cs + g / 2), A + e * (e0 + (i + 1) * cs - g / 2)), rule['mat'], own))
                stat['blocks'] += 1
        else:
            w = rule['w']
            sec = pent_sec(n1, n2, f1, f2, min(w, W2 - 0.003), min(w, W1 - 0.003), t, d)
            ml = rule.get('max_len') or 0
            nb = max(1, int(math.ceil((e1 - e0) / ml))) if ml else 1
            cs = (e1 - e0) / nb; g = 0.005 if nb > 1 else 0.0
            for i in range(nb):
                out.append((prism(sec, A + e * (e0 + i * cs + g / 2), A + e * (e0 + (i + 1) * cs - g / 2)), rule['mat'], own))
                stat['blocks'] += 1
    return out, stat


# ── 5c. 雨水槽（簷溝＋落水管）──
def extrude2d(poly, caps, Q0, Q1, H, Yv):
    """2D 截面 poly（(h,y) 逆時針）沿 Q0→Q1 擠出；caps＝端面三角形（poly 的索引）；側面法線用 2D 外法線"""
    P0 = [Q0 + H * a + Yv * b for a, b in poly]; P1 = [Q1 + H * a + Yv * b for a, b in poly]
    e = (Q1 - Q0) / np.linalg.norm(Q1 - Q0)
    out = []
    k = len(poly)
    for i in range(k):
        j = (i + 1) % k
        dh, dy = poly[j][0] - poly[i][0], poly[j][1] - poly[i][1]
        nrm = H * dy - Yv * dh
        out.append(quad(P0[i], P0[j], P1[j], P1[i], nrm))
    for tri in caps:
        out.append(orient_to([[P0[i] for i in tri]], -e)); out.append(orient_to([[P1[i] for i in tri]], e))
    return np.concatenate(out)


def gutter_tris(Q0, Q1, H, Yv, G, lv):
    """簷溝截面（中心在 Q 線上、上緣＝中心高度）：box 實心方槽（低）、u 方 U 槽、round 半圓槽＋兩端堵頭（高、極高）"""
    r, th = G['r'], G['th']
    prof = lv_get(G['profile'], lv)
    if prof == 'box':
        return [extrude2d([(-r, -r), (r, -r), (r, 0), (-r, 0)], [(0, 1, 2), (0, 2, 3)], Q0, Q1, H, Yv)]
    if prof == 'u':
        poly = [(-r, 0), (-r, -r), (r, -r), (r, 0), (r - th, 0), (r - th, -r + th), (-r + th, -r + th), (-r + th, 0)]
        caps = [(0, 1, 6), (0, 6, 7), (1, 2, 5), (1, 5, 6), (2, 3, 4), (2, 4, 5)]
        return [extrude2d(poly, caps, Q0, Q1, H, Yv)]
    k = lv_get(G['arc'], lv)
    ang = np.linspace(math.pi, 2 * math.pi, k + 1)
    outer = [(r * math.cos(a), r * math.sin(a)) for a in ang]
    inner = [((r - th) * math.cos(a), (r - th) * math.sin(a)) for a in ang[::-1]]
    poly = outer + inner                      # 外弧（左→下→右）＋內弧（右→下→左）：逆時針
    m = k + 1
    caps = []
    for i in range(k):
        a0, a1, b1, b0 = i, i + 1, 2 * m - 2 - i, 2 * m - 1 - i
        caps += [(a0, a1, b1), (a0, b1, b0)]
    out = [extrude2d(poly, caps, Q0, Q1, H, Yv)]
    e = (Q1 - Q0) / np.linalg.norm(Q1 - Q0)
    disc = [(0.0, 0.0)] + [((r - th + 0.002) * math.cos(a), (r - th + 0.002) * math.sin(a)) for a in ang]
    for Qe, sg in ((Q0, 1), (Q1, -1)):        # 堵頭：半圓板插進槽壁 2 mm、離端口 4 mm
        sec = [H * a + Yv * b for a, b in disc[1:]]
        out.append(prism(sec, Qe + e * sg * 0.004, Qe + e * sg * 0.009))
    return out


def tube(pts, e, r, n):
    """落水管：折線 pts（世界座標，都在垂直 e 的平面上）掃 n 邊形圓管；轉角斜接（不會有內部端面），兩端封口"""
    pts = [np.asarray(p, float) for p in pts]
    ds = [(pts[i + 1] - pts[i]) / np.linalg.norm(pts[i + 1] - pts[i]) for i in range(len(pts) - 1)]
    qs = [np.cross(d, e) for d in ds]
    rings = []
    th = np.linspace(0, 2 * math.pi, n, endpoint=False) + math.pi / n
    for i, p in enumerate(pts):
        if i == 0:
            q, s = qs[0], 1.0
        elif i == len(pts) - 1:
            q, s = qs[-1], 1.0
        else:
            q = qs[i - 1] + qs[i]; q /= np.linalg.norm(q); s = 1.0 / max(0.3, float(q @ qs[i]))
        rings.append([p + r * math.cos(a) * e + r * math.sin(a) * q * s for a in th])
    out = []
    for i in range(len(pts) - 1):
        mid = (pts[i] + pts[i + 1]) / 2
        for j in range(n):
            j2 = (j + 1) % n
            qd = [rings[i][j], rings[i][j2], rings[i + 1][j2], rings[i + 1][j]]
            c = np.mean(qd, 0); ax = c - mid; ax = ax - (ax @ ds[i]) * ds[i]
            out.append(quad(*qd, ax))
    for i, sg in ((0, -1), (len(pts) - 1, 1)):
        d = ds[0] if i == 0 else ds[-1]
        rg = rings[i]
        out.append(orient_to([(rg[0], rg[j], rg[j + 1]) for j in range(1, n - 1)], d * sg))
    return np.concatenate(out)


def eaves(AP, AM, AO, R):
    """屋頂面（roof_* 斜面上面）最低的水平邊＝簷口；朝街背面的簷不做（看不到）"""
    import fnmatch
    N_, A_ = tri_normals(AP)
    isr = np.array([fnmatch.fnmatchcase(m, 'roof_*') for m in AM])
    sel = np.where(isr & (A_ > 0.3) & (N_[:, 1] > 0.3) & (N_[:, 1] < 0.95))[0]
    groups = {}
    for t in sel:
        key = (AO[t], tuple(np.round(N_[t] * 50).astype(int)), round(float(N_[t] @ AP[t, 0]) / 0.01))
        groups.setdefault(key, []).append(t)
    cz = (R['corridor_z'][0] + R['corridor_z'][1]) / 2
    out = []
    for (own, nk, _), ts in groups.items():
        V = AP[ts].reshape(-1, 3)
        n = N_[ts[0]]
        h = np.array([n[0], 0, n[2]]); h /= np.linalg.norm(h)
        e = np.cross(np.array([0, 1.0, 0]), h)
        ymin = V[:, 1].min()
        low = V[V[:, 1] < ymin + 0.01]
        s = low @ e
        A, B = low[np.argmin(s)], low[np.argmax(s)]
        if s.max() - s.min() < R['gutters']['min_len']:
            continue
        zc = V[:, 2].mean()
        if h[2] * np.sign(cz - zc) < -0.5:          # 背街的簷
            continue
        out.append(dict(A=A, B=B, e=e, h=h, own=own, toward=float(h[2] * np.sign(cz - zc))))
    return out


def gutters(meshes, R, lv, extra=()):
    """每個朝街（或朝側面）的簷口：簷溝（掛鉤插進封簷板）＋一根落水管（從簷溝底往下、斜接繞過出挑樓層、管夾插進牆、底部插進地上的排水石）。
    落水管位置從簷溝兩端往中間試（每 10 cm），路徑：每 4 cm 高度往牆打 3 條水平射線量「最前面的面」→ 管中心＝之後再往外留 r＋12 mm，
    斜率最多 45°（max-plus 膨脹）；整條路徑沿管打 5 條射線不能撞到東西、每個高度的牆面要是牆材質、底下要是地面，才採用。"""
    G = R.get('gutters')
    if not G or not lv_get(G.get('on', True), lv):
        return [], {}
    import fnmatch
    AP, AM, AO, bvh = world_bvh(meshes, extra)
    Y = np.array([0, 1.0, 0])
    wall_ok = lambda m: m is not None and any(fnmatch.fnmatchcase(m, p) for p in G['wall_mats'])
    ground_ok = lambda m: m is not None and any(fnmatch.fnmatchcase(m, p) for p in G['ground_mats'])
    r, pr, gap = G['r'], G['pipe_r'], G['gap']
    out = []
    stat = dict(eaves=0, gutters=0, no_pipe=0, no_hanger=0, segs=0)
    for ev in eaves(AP, AM, AO, R):
        stat['eaves'] += 1
        A, B, e, h, own = ev['A'], ev['B'], ev['e'], ev['h'], ev['own']
        L = float(np.linalg.norm(B - A))
        Ey = float(A[1])
        yc = -G['drop']                               # 簷溝中心（上緣）在簷口下 drop
        C0 = A + e * 0.08 + Y * yc; C1 = B - e * 0.08 + Y * yc
        # 掛鉤：每 hanger_step，從簷溝中心往牆（-h）打，打到封簷板／屋面端面（r＋12 cm 內）才掛
        hang = []
        for s in np.arange(0.2, L - 0.16, G['hanger_step']):
            o = A + e * s + Y * (yc - r * 0.35)
            hit, dd = ray_hits(bvh, o[None], -h[None], r + 0.12)
            if hit[0] >= 0:
                hang.append((o, float(dd[0])))
        if len(hang) < 2:
            stat['no_hanger'] += 1
            continue
        # 落水管
        tries = [s for s in np.arange(0.45, min(L / 2, G['pipe_search']), 0.1)]      # 0.45：簷口比牆多出 0.32 m（山牆封簷），從牆角裡面開始試
        ends = [(lambda s: s), (lambda s: L - s)]
        if ev['toward'] < 0.5:                          # 山牆屋頂的側簷：先試靠街那端
            zA, zB = float(A[2]), float(B[2])
            cz = (R['corridor_z'][0] + R['corridor_z'][1]) / 2
            if abs(zB - cz) < abs(zA - cz):
                ends = ends[::-1]
        best = None
        for s in [f(s_) for s_ in tries for f in ends]:
            best = pipe_path(bvh, AM, A + e * s, e, h, Ey, yc, G, wall_ok, ground_ok)
            if best:
                break
        if not best:
            stat['no_pipe'] += 1
            continue
        pts, clips, drain = best
        stat['gutters'] += 1; stat['segs'] += len(pts) - 1
        for T in gutter_tris(C0, C1, h, Y, G, lv):
            out.append((T, G['mat'], own))
        for o, dd in hang:
            out.append((box_tris(o, e, Y, -h, 0.012, 0.004, -r * 0.3, dd + 0.01), G['mat'], own))
        out.append((tube(pts, e, pr, lv_get(G['pipe_sides'], lv)), G['mat'], own))
        for c, ln in clips:
            out.append((box_tris(c, e, Y, -h, 0.022, 0.012, 0.0, ln), G['mat'], own))
        out.append(drain + (own,))
    return out, stat


def pipe_path(bvh, AM, Q, e, h, Ey, yc, G, wall_ok, ground_ok):
    """Q＝簷口上的點（落水管的 x）。回傳 (折線點, 管夾 [(中心, 長度)], (排水石三角形, 材質)) 或 None"""
    Y = np.array([0, 1.0, 0])
    r, pr, gap = G['r'], G['pipe_r'], G['gap']
    y_top = yc - r * 0.5                              # 管頂插進簷溝底
    ys = np.arange(y_top, -Ey - 0.5, -0.04)           # 相對 Ey
    env = np.full(len(ys), -np.inf); envc = np.full(len(ys), np.inf); mat = [None] * len(ys)
    for k, y in enumerate(ys):
        best = np.inf; bm = None
        for du in (-pr, 0.0, pr):
            o = Q + e * du + Y * y + h * 0.35
            hit, dd = ray_hits(bvh, o[None], -h[None], 2.5)
            if hit[0] >= 0:
                if dd[0] < best:
                    best = dd[0]; bm = AM[hit[0]]
                if du == 0.0:
                    envc[k] = 0.35 - dd[0]
        env[k] = 0.35 - best; mat[k] = bm
    # 地面：從牆前（低處的最前面＋管半徑）往下打
    low = (ys + Ey > 0.4) & (ys + Ey < 1.6)
    if not low.any() or not np.isfinite(env[low]).all():
        return PDBG.update(['low_env', 'low_env_t%.1f' % float(Q @ h)]) or None
    p_low = float(env[low].max()) + pr + gap
    o = Q + Y * (1.0 - Ey) + h * p_low
    hit, dd = ray_hits(bvh, o[None], -Y[None], 3.0)
    if hit[0] < 0 or not ground_ok(AM[hit[0]]):
        return PDBG.update(['ground']) or None
    yg = 1.0 - Ey - float(dd[0])                      # 地面（相對 Ey）
    keep = ys > yg + 0.03
    ys, env, envc = ys[keep], env[keep], envc[keep]; mat = [m for m, k_ in zip(mat, keep) if k_]
    if not np.isfinite(env).all():
        return PDBG.update(['env_inf']) or None
    under = ys < -0.2                                 # 簷口下 20 cm 以下才要求是牆（上面是屋面、封簷板）
    if not all(wall_ok(m) for m, u in zip(mat, under) if u):
        return PDBG.update(['wallmat']) or None
    need = env + (pr + gap) * 1.45      # ×1.45：45° 斜段的垂直間隙＝水平間隙／√2（第一次 ×1：斜段擦到椽尾、樑頭）
    top = ys > y_top - 0.12                           # 先直落 12 cm 再斜
    need[top] = np.maximum(need[top], 0.0)
    p = np.max(need[None, :] - np.abs(ys[:, None] - ys[None, :]), axis=1)
    # 整平：每 ±plateau 公尺取最大、往外取整到 2 cm，再膨脹一次（斜率 ≤ 45°）→ 一層樓一段直管，只在出挑處斜接
    #   （第一次直接用 p：木構凸 2 cm 的地方也拐，8 根管 142 段）
    w = int(round(G.get('plateau', 0.6) / 0.04))
    q = np.array([p[max(0, k - w):k + w + 1].max() for k in range(len(p))])
    q = np.ceil(q / 0.02) * 0.02
    q[top] = np.maximum(q[top], 0.0)
    if p[0] <= 0.02:
        q[top] = np.minimum(q[top], max(p[0], 0.0))
    p = np.max(q[None, :] - np.abs(ys[:, None] - ys[None, :]), axis=1)
    # 再走一次：往下看 0.8 m 內最凸的需求，差不到 tol 就維持直管（不為 2 cm 的木構拐彎），要變才以 45° 斜接（第二次還是每根 13 段）
    look, tol = int(0.8 / 0.04), 0.06
    c = p[0]; pp = np.empty_like(p); moving = False
    for k in range(len(p)):
        tgt = p[k:k + look + 1].max()
        if tgt > c:
            c = min(tgt, c + 0.04); moving = False
        elif moving or tgt < c - tol:                  # 開始往牆靠就一路斜到底（不然會變階梯）
            c = max(tgt, c - 0.04); moving = c > tgt + 1e-9
        pp[k] = c
    p = pp
    if p[0] > 0.02 or p.max() - p[-1] > 1.2:          # 簷下就有東西比簷溝還凸、或要繞太遠
        return PDBG.update(['top_protrude']) or None
    if (p - env).max() > 0.9:
        return PDBG.update(['too_far']) or None
    # 折線（只留轉折點）
    pts2 = [(p[0], ys[0])]
    for k in range(1, len(ys) - 1):
        if abs((p[k + 1] - p[k]) - (p[k] - p[k - 1])) > 1e-4:
            pts2.append((p[k], ys[k]))
    pts2.append((p[-1], yg - 0.02))
    simp = [pts2[0]]
    for k in range(1, len(pts2) - 1):
        a, b, c = np.array(simp[-1]), np.array(pts2[k]), np.array(pts2[k + 1])
        dvec = c - a
        if abs(dvec[0] * (b - a)[1] - dvec[1] * (b - a)[0]) / max(np.linalg.norm(dvec), 1e-9) > 0.004:
            simp.append(pts2[k])
    simp.append(pts2[-1])
    W = [Q + h * a + Y * b for a, b in simp]
    # 碰撞：沿每段打 5 條射線（中心＋上下左右 0.9 r）
    for i in range(len(W) - 1):
        d = W[i + 1] - W[i]; ln = float(np.linalg.norm(d)); d /= ln
        q = np.cross(d, e)
        stop = ln - (0.03 if i == len(W) - 2 else 0.0)
        for off in (np.zeros(3), e * pr * 0.9, -e * pr * 0.9, q * pr * 0.9, -q * pr * 0.9):
            hit, dd = ray_hits(bvh, (W[i] + off)[None], d[None], stop)
            if hit[0] >= 0:
                return PDBG.update(['collide', 'collide_seg%d_%s' % (min(i, 3), AM[hit[0]])]) or None
    # 管夾：直的段每 clip_step 一個（中心射線打到牆、離管 ≤ 8 cm）
    clips = []
    for i in range(len(simp) - 1):
        (pa, ya), (pb, yb) = simp[i], simp[i + 1]
        if abs(pa - pb) > 1e-3 or ya - yb < 0.6:
            continue
        for yy in np.arange(ya - 0.3, yb + 0.25, -G['clip_step']):
            k = int(np.argmin(np.abs(ys - yy)))
            if not np.isfinite(envc[k]) or pa - envc[k] - pr > 0.08 or not wall_ok(mat[k]):
                continue
            clips.append((Q + h * pa + Y * ys[k], float(pa - envc[k] + 0.012)))
    if not clips:
        return PDBG.update(['noclip']) or None
    pb = simp[-1][0]
    e_low = float(env[-1])
    h0 = max(pb - 0.13, e_low + 0.004)
    dc = Q + h * ((h0 + pb + 0.14) / 2) + Y * yg
    drain = (box_tris(dc, e, h, Y, 0.13, (pb + 0.14 - h0) / 2, -0.03, 0.025), G['drain_mat'])
    return W, clips, drain
