# 臉部專用貼圖（V0.3.2）：把頭部的面從全身皮膚貼圖拆出來，重新排 UV、取樣成獨立的 2048 貼圖，
# 再在高解析度上做：銳化、細毛孔、清掉 MPFB 皮膚的鬍渣色塊、唇色、少量小痣。
# 用法（在貼圖步驟裡）：
#   img = make_face_texture(body, skin_arr, cfg, name)   → 頭部面改用 body 的第 2 個材質槽（M_face）
# skin_arr：全身皮膚貼圖（H×W×3，0..1，第 0 列 = v=0）
import bpy, bmesh, math
import numpy as np
from mathutils import Vector
from texlib import save_img, noise, dilate


def box_blur(a, r):
    """可分離的盒狀模糊（跑 3 次 ≈ 高斯），r：像素半徑。"""
    if r < 1:
        return a
    out = a.astype(np.float32)
    for _ in range(3):
        for ax in (0, 1):
            c = np.cumsum(np.pad(out, [(r + 1, r) if k == ax else (0, 0) for k in range(out.ndim)], mode="edge"), axis=ax)
            hi = np.take(c, np.arange(2 * r + 1, c.shape[ax]), axis=ax)
            lo = np.take(c, np.arange(0, c.shape[ax] - 2 * r - 1), axis=ax)
            out = (hi - lo) / (2 * r + 1)
    return out


def bilinear(img, u, v):
    H, W = img.shape[:2]
    x = np.clip(u * W - 0.5, 0, W - 1.001); y = np.clip(v * H - 0.5, 0, H - 1.001)
    x0 = np.floor(x).astype(int); y0 = np.floor(y).astype(int); fx = (x - x0)[..., None]; fy = (y - y0)[..., None]
    a = img[y0, x0]; b = img[y0, x0 + 1]; c = img[y0 + 1, x0]; d = img[y0 + 1, x0 + 1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def uv_islands(me, polys, uv):
    """依 UV 連通性把面分成島（共用邊且兩端 UV 相同才算相連）。"""
    parent = {p.index: p.index for p in polys}
    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    edge_owner = {}
    for p in polys:
        li = list(p.loop_indices); vs = list(p.vertices)
        for k in range(len(vs)):
            a, b = vs[k], vs[(k + 1) % len(vs)]
            ua = tuple(np.round(uv[li[k]], 5)); ub = tuple(np.round(uv[li[(k + 1) % len(vs)]], 5))
            key = (min(a, b), max(a, b))
            val = (ua, ub) if a < b else (ub, ua)
            if key in edge_owner:
                q, qv = edge_owner[key]
                if qv == val:
                    ra, rb = find(p.index), find(q)
                    if ra != rb: parent[ra] = rb
            else:
                edge_owner[key] = (p.index, val)
    groups = {}
    for p in polys:
        groups.setdefault(find(p.index), []).append(p)
    return list(groups.values())


def pack(islands, uv, margin=0.006, region=(0.0, 0.0, 1.0, 1.0)):
    """簡單的貨架式排列：島照高度排序，等比例縮放到塞滿 0..1。回傳 {loop: 新 uv}。"""
    boxes = []
    for isl in islands:
        li = [l for p in isl for l in p.loop_indices]
        pts = uv[li]; lo = pts.min(0); hi = pts.max(0)
        boxes.append((li, lo, hi - lo))
    boxes.sort(key=lambda b: -b[2][1])
    RX, RY, RW, RH = region

    def place(s):
        x = y = margin; row_h = 0; out = []
        for li, lo, sz in boxes:
            w, h = sz * s
            if x + w + margin > RW:
                x = margin; y += row_h + margin; row_h = 0
            out.append((li, lo, x, y)); x += w + margin; row_h = max(row_h, h)
        return out, y + row_h + margin
    lo_s, hi_s = 0.1, 20.0
    for _ in range(40):
        s = (lo_s + hi_s) / 2
        _, top = place(s)
        if top <= RH: lo_s = s
        else: hi_s = s
    out, _ = place(lo_s)
    new = {}
    for li, lo, x, y in out:
        for l in li:
            new[l] = (uv[l] - lo) * lo_s + np.array([x + RX, y + RY])
    print("臉部 UV 島數", len(boxes), "放大倍率 %.2f" % lo_s)
    return new, lo_s


def cylinder_uv(me, polys, warp=0.65, v0=0.12):
    """頭部主島改成圓柱投影：u＝繞頭的角度（正面 u=0.5，用次方讓正面佔比較多）、v＝高度。
    後腦接縫靠貼圖 REPEAT 自然接上（u=0 與 u=1 是同一個角度）。"""
    co = me.vertices
    vids = {v for p in polys for v in p.vertices}
    cy = sum(co[i].co.y for i in vids) / len(vids)
    zs = [co[i].co.z for i in vids]; z0, z1 = min(zs), max(zs)
    new = {}
    for p in polys:
        us = []
        for l, vi in zip(p.loop_indices, p.vertices):
            c = co[vi].co
            th = math.atan2(c.x, c.y - cy)
            u = 0.5 + 0.5 * math.copysign(abs(th / math.pi) ** warp, th)
            v = v0 + (1 - v0 - 0.004) * (c.z - z0) / (z1 - z0)
            us.append([l, u, v])
        if max(x[1] for x in us) - min(x[1] for x in us) > 0.5:
            for x in us:
                if x[1] < 0.5: x[1] += 1.0
        for l, u, v in us:
            new[l] = np.array([u, v])
    return new


def raster_tri(P, vals, A, M, res, D=None, cy=0.0):
    x0, y0 = np.floor(P.min(0)).astype(int) - 1; x1, y1 = np.ceil(P.max(0)).astype(int) + 1
    x0, y0 = max(x0, 0), max(y0, 0); x1, y1 = min(x1, res - 1), min(y1, res - 1)
    if x1 < x0 or y1 < y0: return
    yy, xx = np.mgrid[y0:y1 + 1, x0:x1 + 1]
    a, b, c = P
    den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
    if abs(den) < 1e-12: return
    l1 = ((b[1] - c[1]) * (xx - c[0]) + (c[0] - b[0]) * (yy - c[1])) / den
    l2 = ((c[1] - a[1]) * (xx - c[0]) + (a[0] - c[0]) * (yy - c[1])) / den
    l3 = 1 - l1 - l2
    ins = (l1 >= -0.02) & (l2 >= -0.02) & (l3 >= -0.02)
    v = l1[..., None] * vals[0] + l2[..., None] * vals[1] + l3[..., None] * vals[2]
    sub = (slice(y0, y1 + 1), slice(x0, x1 + 1))
    if D is not None:
        # 深度測試：同一個像素保留離頭部中心軸最遠（最外層）的面，眼窩、鼻孔內側不會蓋掉外表面
        r = np.hypot(v[..., 2], v[..., 3] - cy)
        ins = ins & (r > D[sub])
        D[sub] = np.where(ins, r, D[sub])
    A[sub] = np.where(ins[..., None], v, A[sub]); M[sub] |= ins


def paint_scalp(col, M, X, Y, Z, hair, sd, res):
    """髮帽（HAIRBASE 面）附近 d0 內的頭皮 → 深色 sd["color"]，d0～d1 漸淡。用半解析度查 BVH 再放大。"""
    from mathutils.bvhtree import BVHTree
    hm = hair.data; mw = hair.matrix_world
    bi = {i for i, m in enumerate(hm.materials) if m and m.name.startswith("HAIRBASE")}
    vs = [mw @ v.co for v in hm.vertices]
    ps = [list(p.vertices) for p in hm.polygons if p.material_index in bi]
    tree = BVHTree.FromPolygons(vs, ps)
    d0, d1 = sd.get("d", (0.004, 0.009))
    step = 2
    sub = (slice(0, res, step), slice(0, res, step))
    Ms, Xs, Ys, Zs = M[sub], X[sub], Y[sub], Z[sub]
    zmin = sd.get("zmin", 1.50)
    k = np.zeros(Ms.shape, np.float32)
    ok = Ms & (Zs > zmin)
    sb = sd.get("skip_box")
    if sb:                                                           # 耳朵：不畫
        ok &= ~((np.abs(Xs) > sb[0][0]) & (np.abs(Xs) < sb[0][1]) & (Ys > sb[1][0]) & (Ys < sb[1][1]) & (Zs > sb[2][0]) & (Zs < sb[2][1]))
    iy, ix = np.nonzero(ok)
    for a, b in zip(iy, ix):
        h = tree.find_nearest(Vector((float(Xs[a, b]), float(Ys[a, b]), float(Zs[a, b]))), d1)
        if h[0] is not None:
            k[a, b] = np.clip((d1 - h[3]) / (d1 - d0), 0, 1)
    k = np.repeat(np.repeat(k, step, 0), step, 1)[:res, :res]
    k = box_blur(k, 2) * M * sd.get("k", 1.0)
    c = np.array(sd["color"])
    col = col * (1 - k[..., None]) + c[None, None, :] * (0.9 + 0.2 * (col.mean(2, keepdims=True) / max(1e-3, float(col[M].mean())))) * k[..., None]
    print("頭皮打底像素 %d" % int((k > 0.5).sum()))
    return col


def paint_brows(col, M, X, Y, Z, eye_z, eye_y, bp, res):
    """r02：眉毛畫在臉部貼圖上：形狀由 common.brow_shape 決定，多層細毛筆觸（不畫實心線）。
    在 (|x|, z) 平面上畫：每根毛＝一小段線（長 len、寬 w、透明度 a，往毛尖漸細漸淡）。
    毛的方向：眉頭往上、眉身下半往外上、上半往外略下（往中線收）、眉尾順著眉形。"""
    from common import brow_shape, brow_x1, brow_x0
    rr = np.random.default_rng(bp.get("seed", 11))
    SD = lambda sg: "R" if sg > 0 else "L"                         # r06：左右眉形不同（arch）
    rows = np.arange(res)[:, None] >= int(0.118 * res)               # 只畫主島（下面的小島不畫）
    base = M & rows & (Z > eye_z + 0.003) & (Z < eye_z + 0.03) & (np.abs(X) > min(brow_x0(bp, "R"), brow_x0(bp, "L")) - 0.004) & (np.abs(X) < bp["x1"] + 0.004) & (Y > eye_y - 0.05)
    iy, ix = np.nonzero(base)
    ax = np.abs(X[iy, ix]); zz = Z[iy, ix] - eye_z; sgn = np.sign(X[iy, ix])
    A = np.zeros(len(iy), np.float32)                                # 1 - Π(1 - a)
    keep = np.ones(len(iy), np.float32)
    shade = np.zeros(len(iy), np.float32)
    px = bp.get("px", 0.00014)                                       # 大約一個像素的大小（反鋸齒用）
    # 底色：很淡的一層（讓毛之間不會露太白），不畫成實心線
    zc_ = np.zeros(len(iy)); hw_ = np.zeros(len(iy)); s_ = np.zeros(len(iy))
    for i in range(len(iy)):
        zc_[i], hw_[i], s_[i] = brow_shape(bp, ax[i], SD(sgn[i]))
    inside = np.clip((hw_ - np.abs(zz - zc_)) / bp.get("feather", 0.0012) + 0.3, 0, 1) * np.clip(s_ / 0.05 + 0.4, 0, 1) * np.clip((1 - s_) / 0.04 + 0.3, 0, 1)
    under = inside * bp.get("under", 0.15)
    for layer in bp["layers"]:
        n, (l0, l1), (w0, w1), (a0, a1), cvar = layer
        for _ in range(n):
            sd = 1 if rr.random() < 0.5 else -1
            s = rr.uniform(-0.02, 1.0) ** 1.0
            axr = brow_x0(bp, SD(sd)) + s * (brow_x1(bp, SD(sd)) - brow_x0(bp, SD(sd)))
            zc, hw, _s = brow_shape(bp, axr, SD(sd))
            # r06：毛的方向加上眉形斜率（微弧形：眉峰後往下彎，毛順著往下）
            slope = math.atan((brow_shape(bp, axr + 0.0005, SD(sd))[0] - brow_shape(bp, axr - 0.0005, SD(sd))[0]) / 0.001) if bp.get("arch") else 0.0
            # 眉頭圓一點、眉尾收：在形狀內撒點（偏中間）
            v = rr.uniform(-1, 1) * bp.get("v_span", 0.97)          # r03：v_span > 1 → 毛超出邊緣一點（髮絲狀羽化邊）
            hcur = hw * (min(1.0, 0.55 + 0.45 * max(0.0, _s) / 0.08) if _s < 0.08 else 1.0)
            z0 = zc + v * hcur
            if s < 0.10:                                             # 眉頭：往上、略往外
                ang = math.radians(rr.uniform(62, 88))
            elif s > 0.75:                                           # 眉尾：順著眉形
                ang = math.radians(rr.uniform(-6, 12)) + slope
            else:                                                    # 眉身：下半往外上、上半往外略上（上緣不要一條直線）
                ang = math.radians((30 - 22 * (v + 1) / 2) + rr.uniform(-8, 8)) + slope * 0.8
            L = rr.uniform(l0, l1) * (0.8 if s < 0.10 else 1.0)
            w = rr.uniform(w0, w1); a = rr.uniform(a0, a1)
            dx, dz = math.cos(ang), math.sin(ang)
            # 從髮根往毛尖畫（毛尖往外 = |x| 增加）
            rx = axr - dx * L * 0.3; rz = z0 - dz * L * 0.3
            sel = (sgn == sd) & (np.abs(ax - (rx + dx * L / 2)) < L) & (np.abs(zz - (rz + dz * L / 2)) < L)
            if not sel.any(): continue
            qx = ax[sel] - rx; qz = zz[sel] - rz
            t = np.clip((qx * dx + qz * dz) / L, 0, 1)
            # 毛身略彎（往下垂一點）
            cx = rx + dx * L * t; cz = rz + dz * L * t - 0.12 * L * t * t * (1 if s > 0.1 else 0.3)
            d = np.hypot(ax[sel] - cx, zz[sel] - cz)
            ww = w * (1 - 0.6 * t)
            # 反鋸齒：比一個像素細的毛 → 用覆蓋比例當透明度
            al = np.clip((ww / 2 + px / 2 - d) / px, 0, 1) * np.minimum(1.0, ww / px) * a * (1 - 0.55 * t)
            A[sel] = 1 - (1 - A[sel]) * (1 - al)
            shade[sel] = np.where(al > 0.05, cvar, shade[sel])
    A = np.clip(1 - (1 - A) * (1 - under), 0, bp.get("amax", 0.95))
    c = np.array(bp["color"])
    tone = (1 + shade)[:, None]
    cur = col[iy, ix]
    col[iy, ix] = cur * (1 - A[:, None]) + (c[None, :] * tone) * A[:, None]
    print("眉毛筆觸：像素 %d、平均濃度 %.2f" % (int((A > 0.3).sum()), float(A[A > 0.05].mean()) if (A > 0.05).any() else 0))
    return col


def bake_eye_ao(col, M, X, Y, Z, body, eyes, eye_z, eye_y, ao, res):
    """r02：眼周小範圍環境光遮蔽（用 BVH 射線，不用 Cycles）：半解析度、每點 ao["rays"] 條、最遠 ao["dist"]。
    只算 |x| 在眼周、z 在眼睛上下的範圍，乘進膚色（眼窩、眉骨下方變暗）。"""
    from mathutils.bvhtree import BVHTree
    me = body.data
    vs = [v.co.copy() for v in me.vertices]
    ps = [list(p.vertices) for p in me.polygons if p.center.z > eye_z - 0.08 and p.center.y > eye_y - 0.08]
    ev = [eyes.matrix_world @ v.co for v in eyes.data.vertices]
    off = len(vs); vs += ev
    ps += [[off + i for i in p.vertices] for p in eyes.data.polygons]
    tree = BVHTree.FromPolygons(vs, ps)
    step = ao.get("step", 2)
    sub = (slice(0, res, step), slice(0, res, step))
    Ms, Xs, Ys, Zs = M[sub], X[sub], Y[sub], Z[sub]
    rows = (np.arange(Ms.shape[0])[:, None] * step) >= int(0.118 * res)
    x0, x1 = ao.get("x", (0.006, 0.066)); z0, z1 = ao.get("z", (-0.022, 0.030))
    sel = Ms & rows & (np.abs(Xs) > x0) & (np.abs(Xs) < x1) & (Zs > eye_z + z0) & (Zs < eye_z + z1) & (Ys > eye_y - 0.03)
    iy, ix = np.nonzero(sel)
    nr = ao.get("rays", 12); dist = ao.get("dist", 0.015)
    # 固定的半球方向（餘弦分布），每點隨機轉一個角度
    rr = np.random.default_rng(3)
    dirs = []
    for k in range(nr):
        u1 = (k + 0.5) / nr; u2 = (k * 0.618034) % 1.0
        r_ = math.sqrt(u1); th = 2 * math.pi * u2
        dirs.append((r_ * math.cos(th), r_ * math.sin(th), math.sqrt(max(0.0, 1 - u1))))
    occ = np.ones(Ms.shape, np.float32)
    for a, b in zip(iy, ix):
        p = Vector((float(Xs[a, b]), float(Ys[a, b]), float(Zs[a, b])))
        loc, n, _, d = tree.find_nearest(p, 0.003)
        if loc is None: continue
        t1 = n.orthogonal().normalized(); t2 = n.cross(t1)
        rot = rr.uniform(0, 2 * math.pi); cr, sr = math.cos(rot), math.sin(rot)
        o = loc + n * 0.0003; hit = 0.0
        for dx, dy, dz in dirs:
            ux = dx * cr - dy * sr; uy = dx * sr + dy * cr
            dv = t1 * ux + t2 * uy + n * dz
            h = tree.ray_cast(o, dv, dist)
            if h[0] is not None:
                hit += 1.0 - h[3] / dist * 0.5                       # 越近遮得越多
        occ[a, b] = 1 - hit / nr
    occ = box_blur(occ, 1)
    occ = np.repeat(np.repeat(occ, step, 0), step, 1)[:res, :res]
    occ = box_blur(occ, 2)
    k = ao.get("k", 0.5)
    col = col * (1 - k * (1 - occ))[..., None]
    print("眼周 AO：%d 點、平均遮蔽 %.3f" % (len(iy), float(1 - occ[(occ < 0.999)].mean()) if (occ < 0.999).any() else 0))
    return col


def paint_lid_crease(col, M, X, Y, Z, body, eyes, cr, res):
    """r02：雙眼皮折線：在睫毛根（上眼皮下緣，從身體網格的開口邊界量）上方 cr["h"] 畫一條摺線陰影，
    濃度從內眼角 cr["k"][0] 漸深到外眼角 cr["k"][1]；線下方（摺下來的眼皮）陰影往下淡出 cr["fall"]。"""
    import bmesh as _bm
    bm = _bm.new(); bm.from_mesh(body.data)
    ev = [eyes.matrix_world @ v.co for v in eyes.data.vertices]
    rows = np.arange(res)[:, None] >= int(0.118 * res)
    for sg in (1, -1):
        pts = [v for v in ev if v.x * sg > 0]; c = sum(pts, Vector()) / len(pts)
        ll_ = body.get("lash_" + ("r" if sg > 0 else "l"))          # build_body 量好的睫毛根（|x|, z）
        if not ll_:
            print("!! 沒有睫毛根資料，雙眼皮折線略過"); continue
        ll_ = list(ll_); bx = np.array(ll_[0::2]); bz = np.array(ll_[1::2])
        a0, a1 = float(bx[0]), float(bx[-1])
        ax = np.abs(X); t = np.clip((ax - a0) / (a1 - a0), 0, 1)
        # 量到的邊界在外眼角會跳到前緣那圈（鋸齒）→ 用平滑的弧：兩端眼角連線＋中間拱起（拱高取量到的中間值）
        zi, zo = float(bz[0]), float(bz[-1]); zm = float(np.interp(0.5 * (a0 + a1), bx, bz))
        lash = zi + (zo - zi) * t + (zm - 0.5 * (zi + zo)) * np.clip(np.sin(np.pi * t), 0, 1) ** 0.7
        h = cr.get("h", 0.0035) * np.clip(t / 0.25, 0.35, 1.0)            # 內眼角那端折線低一點（往內收）
        zc = lash + h
        d = Z - zc
        line = np.exp(-(d / cr.get("w", 0.00045)) ** 2)
        below = np.clip(1 + d / cr.get("fall", 0.0014), 0, 1) * (d < 0) * np.clip((Z - lash - 0.0008) / 0.0008, 0, 1)
        prof = np.maximum(line, below * 0.6)
        ends = np.clip((t - 0.12) / 0.2, 0, 1) * np.clip((1.12 - t) / 0.12, 0, 1)   # 內眼角那端淡出（鼻樑側面不畫，避免鋸齒線）
        on = M & rows & (X * sg > 0) & (ax > a0 - 0.001) & (ax < a1 + 0.004) & (Y > c.y) & (np.abs(Z - c.z) < 0.02)
        kk = (cr["k"][0] + (cr["k"][1] - cr["k"][0]) * t) * prof * ends * on
        ab = cr.get("above")
        if ab:                                                          # r07：摺線上方一條淡陰影（0.3 mm 起、往上 ab["h"] 淡出）
            ka = ab["k"] * np.clip((d - 0.0003) / 0.0004, 0, 1) * np.clip(1 - (d - 0.0007) / ab["h"], 0, 1) * ends * on
            kk = np.maximum(kk, ka)
        kk = box_blur(kk.astype(np.float32), 1)
        col = col * (1 - kk[..., None]) + col * np.array(cr.get("tint", (0.52, 0.40, 0.36)))[None, None, :] * kk[..., None]
        print("雙眼皮折線 %s：睫毛根 z=%.4f（中間）、折線 +%.1f mm" % ("右" if sg > 0 else "左", float(np.interp(abs(c.x), bx, bz)), cr.get("h", 0.0035) * 1000))
    bm.free()
    return col


def paint_orbit_shade(col, M, X, Y, Z, body, eyes, os_, res):
    """r03：眼窩陰影（畫的 AO）：眉骨下方到上眼皮折線（睫毛根上方 z0～z1，約 6 mm 高）亮度降 k；
    內眼角靠鼻樑那側加一團柔和陰影（inner）。睫毛根位置用 build_body 存的 lash_r／lash_l。"""
    ev = [eyes.matrix_world @ v.co for v in eyes.data.vertices]
    rows = np.arange(res)[:, None] >= int(0.118 * res)
    tot = np.zeros((res, res), np.float32)
    for sg in (1, -1):
        pts = [v for v in ev if v.x * sg > 0]; c = sum(pts, Vector()) / len(pts)
        ll_ = body.get("lash_" + ("r" if sg > 0 else "l"))
        if not ll_:
            continue
        ll_ = list(ll_); bx = np.array(ll_[0::2]); bz = np.array(ll_[1::2])
        a0, a1 = float(bx[0]), float(bx[-1])
        ax = np.abs(X)
        lash = np.interp(np.clip(ax, a0, a1), bx, bz)
        hz = Z - lash
        z0, z1 = os_.get("z", (0.0035, 0.0095)); sf = os_.get("soft", 0.0015)
        band = np.clip((hz - (z0 - sf)) / sf, 0, 1) * np.clip(((z1 + sf) - hz) / sf, 0, 1)
        xw = np.clip((ax - (a0 - 0.003)) / 0.004, 0, 1) * np.clip(((a1 + 0.006) - ax) / 0.005, 0, 1)
        on = M & rows & (X * sg > 0) & (Y > c.y) & (np.abs(Z - c.z) < 0.025)
        k = os_.get("k", 0.18) * band * xw * on
        inn = os_.get("inner")
        if inn:
            zi = float(bz[0])
            d = np.sqrt((ax - (a0 - inn.get("dx", 0.002))) ** 2 + (Z - (zi + inn.get("dz", 0.001))) ** 2)
            k = np.maximum(k, inn.get("k", 0.15) * np.clip(1 - d / inn.get("r", 0.004), 0, 1) ** 1.5 * on)
        tot = np.maximum(tot, k)
    tot = box_blur(tot.astype(np.float32), 2)
    col = col * (1 - tot[..., None]) + col * np.array(os_.get("tint", (0.80, 0.72, 0.70)))[None, None, :] * tot[..., None]
    print("眼窩陰影：最大 %.2f、像素 %d" % (float(tot.max()), int((tot > 0.05).sum())))
    return col


def paint_jaw_shade(col, M, X, Y, Z, body, eye_z, js, res):
    """r04：下顎線陰影（從網格法線烘的方向遮蔽，不用 Cycles）：耳下到下巴，皮膚表面朝下的部分（下顎底面、下顎邊緣）
    依「朝下程度」暗 0～k；範圍＝嘴角下方 6 mm 以下、耳垂前方、下巴底下 15 mm 以上。build_body 存了 jaw_line＝(嘴角 z, 下巴底 z)。"""
    from mathutils.bvhtree import BVHTree
    jl = body.get("jaw_line")
    zm, zc = (float(jl[0]), float(jl[1])) if jl else (eye_z - 0.070, eye_z - 0.112)
    me = body.data
    vs = [v.co.copy() for v in me.vertices]
    ps = [list(p.vertices) for p in me.polygons if zc - 0.03 < p.center.z < eye_z - 0.02]
    tree = BVHTree.FromPolygons(vs, ps)
    step = js.get("step", 2)
    sub = (slice(0, res, step), slice(0, res, step))
    Ms, Xs, Ys, Zs = M[sub], X[sub], Y[sub], Z[sub]
    rows = (np.arange(Ms.shape[0])[:, None] * step) >= int(0.118 * res)
    sel = Ms & rows & (np.abs(Xs) < 0.075) & (Zs < zm - 0.006) & (Zs > zc - 0.015) & (Ys > 0.045)
    iy, ix = np.nonzero(sel)
    nz0, nz1 = js.get("nz", (0.05, 0.55))
    sh = np.zeros(Ms.shape, np.float32)
    for a, b in zip(iy, ix):
        p = Vector((float(Xs[a, b]), float(Ys[a, b]), float(Zs[a, b])))
        loc, n, _, d = tree.find_nearest(p, 0.004)
        if loc is None: continue
        sh[a, b] = min(1.0, max(0.0, (-n.z - nz0) / (nz1 - nz0)))
    # 下顎邊緣往上（側面／正面朝外的皮膚）淡淡延伸 up：用垂直方向模糊後取最大值
    sh = np.maximum(sh, np.clip(box_blur(sh, max(1, int(js.get("up", 0.004) / 0.0005 / step))) * js.get("up_k", 0.8) * 1.6, 0, 1) if js.get("up_k") else box_blur(sh, max(1, int(js.get("up", 0.004) / 0.0005 / step))) * 0.8)
    sh = box_blur(sh, 1)
    sh = np.repeat(np.repeat(sh, step, 0), step, 1)[:res, :res]
    sh = box_blur(sh, 2) * M
    k = js.get("k", 0.15) * sh
    col = col * (1 - k[..., None]) + col * np.array(js.get("tint", (0.85, 0.75, 0.72)))[None, None, :] * k[..., None]
    print("下顎線陰影：%d 點、最大 %.2f、像素(>3%%) %d" % (len(iy), float(k.max()), int((k > 0.03).sum())))
    return col


def make_face_texture(body, skin_arr, cfg, name, res=2048, eyes=None, lip_polys=None, hair=None):
    me = body.data
    head_z = cfg.get("head_z", 1.43)
    polys = [p for p in me.polygons if p.center.z > head_z]
    uvl = me.uv_layers.active
    nl = len(me.loops)
    uv = np.zeros(nl * 2); uvl.data.foreach_get("uv", uv); uv = uv.reshape(nl, 2)
    islands = uv_islands(me, polys, uv)
    # 大島（臉、頭皮、耳朵…）一起做圓柱投影；小島（嘴內、眼窩內側等）另外排在下方
    big = [i for i in islands if len(i) > 0.03 * len(polys)]
    main = [p for i in big for p in i]
    new = cylinder_uv(me, main, cfg.get("face_warp", 0.65), v0=0.12)
    others = [i for i in islands if len(i) <= 0.03 * len(polys)]
    print("臉部 UV：大島", len(big), "小島", len(others))
    if others:
        n2, _ = pack(others, uv, region=(0.0, 0.0, 1.0, 0.115))
        new.update(n2)
    # ---- 逐像素：新 UV 空間裡內插「舊 UV」和「3D 位置」----
    co = np.array([v.co[:] for v in me.vertices])
    me.calc_loop_triangles()
    headset = {p.index for p in polys}
    A = np.zeros((res, res, 5), np.float32); M = np.zeros((res, res), bool)
    cyh = co[[v for p in polys for v in p.vertices]][:, 1].mean()
    def outward(tri):
        c = Vector(tri.center); r = Vector((c.x, c.y - cyh, 0))
        return Vector(tri.normal).dot(r.normalized()) if r.length > 1e-6 else 0
    tris = sorted([t for t in me.loop_triangles if t.polygon_index in headset], key=outward)
    D = np.full((res, res), -1.0, np.float32)
    mainset = {p.index for p in main}
    for tri in tris:
        P = np.array([new[l] for l in tri.loops]) * res - 0.5
        vals = np.array([[*uv[l], *co[v]] for l, v in zip(tri.loops, tri.vertices)])
        for shift in ((0,) if P[:, 0].max() < res else (0, -res)):
            raster_tri(P + np.array([shift, 0]), vals, A, M, res, D if tri.polygon_index in mainset else None, cyh)
    col = bilinear(skin_arr, A[..., 0], A[..., 1]).astype(np.float32)
    X, Y, Z = A[..., 2], A[..., 3], A[..., 4]

    # ---- 臉部錨點（世界座標：+X 角色右、+Y 前）----
    if eyes is not None:
        ev = [eyes.matrix_world @ v.co for v in eyes.data.vertices]
        eye_z = sum(v.z for v in ev) / len(ev)
        eye_y = max(v.y for v in ev)
    else:
        eye_z, eye_y = 1.578, 0.08
    def soft(d, r0, r1):          # d < r0 → 1，d > r1 → 0
        return np.clip((r1 - d) / max(1e-6, r1 - r0), 0, 1)

    # 1) 銳化（放大取樣後補細節）＋細毛孔
    lum0 = col.mean(2)
    blur = box_blur(col, 2)
    col = col + cfg.get("face_sharpen", 0.6) * (col - blur)
    pores = noise(res, 256, 301, 2) - 0.5
    col = col * (1 + cfg.get("face_pores", 0.035) * pores[..., None])

    # 2) 清掉鬍渣／色塊：人中、下巴、兩頰下方 → 用臉頰的平均膚色取代低頻，保留高頻
    front = np.clip((Y - (eye_y - 0.075)) / 0.03, 0, 1)
    zt = np.clip(((eye_z - cfg.get("clean_top", 0.050)) - Z) / 0.010, 0, 1) * np.clip((Z - (eye_z - 0.150)) / 0.015, 0, 1)
    zone = front * soft(np.abs(X), 0.045, 0.07) * zt
    cheek = M & (np.abs(Z - (eye_z - 0.03)) < 0.01) & (np.abs(np.abs(X) - 0.04) < 0.01) & (Y > eye_y - 0.06)
    ref = np.median(col[cheek], 0) if cheek.sum() > 50 else np.median(col[M], 0)
    lowf = box_blur(col, 10)
    r_g = col[..., 0] / np.maximum(col[..., 1], 1e-3)
    base_rg = ref[0] / max(ref[1], 1e-3)
    red0 = np.clip((r_g - base_rg - 0.025) / 0.06, 0, 1) * front
    wide = red0 * soft(np.abs(X), 0.026, 0.034) * soft(np.abs(Z - (eye_z - 0.080)), 0.018, 0.028)
    mz = float((Z * wide).sum() / max(1e-6, wide.sum()))          # 嘴唇中心高度（紅色加權）
    lips = red0 * soft(np.abs(X), 0.021, 0.027) * soft(np.abs(Z - mz), 0.010, 0.015)
    print("嘴唇中心 z=%.4f（眼睛 %.4f）" % (mz, eye_z))
    lips = box_blur(lips, 2)
    k = zone * (1 - lips) * cfg.get("face_clean", 0.85)
    col = np.clip(col, 1e-4, 1.5)
    cleaned = ref[None, None, :] * np.clip(col / np.maximum(lowf, 1e-3), 0.2, 3.0) ** 0.6
    col = col * (1 - k[..., None]) + cleaned * k[..., None]
    # 全臉輕微勻膚（低頻往平均拉一點）
    even = cfg.get("face_even", 0.25)
    col = col + even * (ref[None, None, :] - box_blur(col, 24)) * (front * soft(np.abs(X), 0.05, 0.075))[..., None]

    # 2b) 紅斑：臉正面（嘴唇以外）偏紅的色塊拉回膚色
    r_g = col[..., 0] / np.maximum(col[..., 1], 1e-3)
    red = np.clip((r_g - base_rg - 0.04) / 0.08, 0, 1) * (1 - lips) * np.clip((Y - (eye_y - 0.16)) / 0.03, 0, 1)
    red = box_blur(red, 3) * cfg.get("face_unred", 0.8)
    col = col * (1 - red[..., None]) + (ref[None, None, :] * (col.mean(2, keepdims=True) / max(1e-3, ref.mean()))) * red[..., None]
    # 2c) 下方小島（眼窩內側等）靠近眼睛的部分 → 膚色（避免眼皮周圍出現紅色）
    if eyes is not None:
        rows = np.arange(res)[:, None] < int(0.118 * res)
        for sg in (1, -1):
            ec = [v for v in ev if v.x * sg > 0]
            c3 = sum(ec, Vector()) / len(ec)
            d = np.sqrt((X - c3.x) ** 2 + (Y - c3.y) ** 2 + (Z - c3.z) ** 2)
            k2 = (rows & M & (d < 0.035)).astype(np.float32)
            ring = (~rows) & M & (d > 0.018) & (d < 0.03)
            near = np.median(col[ring], 0) if ring.sum() > 30 else ref
            col = col * (1 - k2[..., None]) + near[None, None, :] * k2[..., None]

    # 3) 唇色：自然玫瑰色、上唇稍淡
    if lip_polys and cfg.get("lip_geo"):
        # V0.3.3：唇形改用 MPFB 嘴唇面（上下唇都有、邊界清楚）：附近像素到嘴唇面的距離 < 0.6 mm 就算嘴唇
        from mathutils.bvhtree import BVHTree as _BVH
        lv = [v.co.copy() for v in me.vertices]
        lp = [list(me.polygons[i].vertices) for i in lip_polys]
        lt_ = _BVH.FromPolygons(lv, lp)
        zs = [lv[v].z for f in lp for v in f]; xs = [abs(lv[v].x) for f in lp for v in f]
        sel = M & (np.abs(X) < max(xs) + 0.003) & (Z > min(zs) - 0.003) & (Z < max(zs) + 0.003) & (Y > eye_y - 0.06)
        iy, ix = np.nonzero(sel)
        lm = np.zeros((res, res), np.float32); ms = np.zeros((res, res), np.float32)
        for a_, b_ in zip(iy, ix):
            hit = lt_.find_nearest(Vector((float(X[a_, b_]), float(Y[a_, b_]), float(Z[a_, b_]))), 0.0012)
            if hit[0] is not None:
                lm[a_, b_] = np.clip((0.0012 - hit[3]) / 0.0006, 0, 1)
        lm = box_blur(lm, cfg["lip_geo"].get("blur", 2))         # r01：blur 大一點 → 唇色和膚色的邊界柔和
        # 嘴唇中線（閉合的縫）：嘴唇區域內 Y 最凹的地方 → 畫一條細的深玫瑰色線
        g = cfg["lip_geo"]
        lz = Z[lm > 0.5]; mzl = float(np.median(lz)) if lz.size else mz
        up = np.clip((Z - (mzl + g.get("seam_dz", 0.0))) / 0.0015, 0, 1)
        lips = lm
        print("嘴唇面像素", int((lm > 0.5).sum()), "上唇", int(((lm > 0.5) & (up > 0.5)).sum()), "中線 z=%.4f" % mzl)
        lt = np.array(cfg.get("lip_tint", (0.60, 0.33, 0.30)))
        lum = col.mean(2, keepdims=True)
        # r05：嘴角往外 corner_fade 內唇色慢慢淡進膚色（唇縫高度 ±1.5 mm 的窄帶）
        cf_ = g.get("corner_fade")
        if cf_:
            hwl = max(xs); _cv = max((lv[v] for f in lp for v in f), key=lambda c: abs(c.x)); zcn = _cv.z
            ext = np.clip(1 - (np.abs(X) - hwl) / cf_, 0, 1) ** 1.5 * (np.abs(X) > hwl) * np.clip(1 - np.abs(Z - zcn) / 0.0015, 0, 1)                 * M * (Y > eye_y - 0.06) * 0.85
            lm = np.maximum(lm, box_blur(ext.astype(np.float32), 1))
        if g.get("abs_tint"):
            # r05：唇色直接對準 lip_tint（#b87a72），只保留膚色貼圖的明暗起伏（相對臉頰平均亮度）
            lt = lt / np.array(cfg.get("face_tone", (1.0, 1.0, 1.0)))          # 之後整臉會乘 face_tone，先除掉
            lipcol = lt[None, None, :] * np.clip(lum / max(1e-3, float(ref.mean())), 0.6, 1.3) * g.get("lum", 1.0)                 * (1 - (1 - g.get("upper_lum", 1.0)) * up[..., None])
        else:
          lipcol = lt[None, None, :] * (lum / max(1e-3, lt.mean())) * g.get("lum", 1.0)             * (1 - (1 - g.get("upper_lum", 1.0)) * up[..., None])   # r01：lum < 1 → 唇比膚色略深；上唇（朝下、在陰影裡）再深一點
        kk = (g.get("lower", 0.55) * (1 - up) + g.get("upper", 0.45) * up) * lm
        col = col * (1 - kk[..., None]) + lipcol * kk[..., None]
        # 唇縫（嘴唇閉合的那條線）原本取樣到偏灰綠的內側顏色 → 改成深玫瑰色（只改色相、保留明暗）
        hz = np.clip(box_blur(lm, 3) * 3, 0, 1)
        rg = col[..., 0] / np.maximum(col[..., 1], 1e-3)
        dull = np.clip((g.get("seam_rg", 1.35) - rg) / 0.15, 0, 1) * hz
        lum2 = col.mean(2, keepdims=True)
        seamcol = lt[None, None, :] * (lum2 / max(1e-3, lt.mean())) * g.get("seam_dark", 0.85)
        col = col * (1 - dull[..., None]) + seamcol * dull[..., None]
        # 唇縫上取樣到的亮點／斷續白線（深度測試、銳化造成）→ 用周圍顏色壓暗成唇縫色
        l3 = col.mean(2); bl3 = box_blur(l3, 3)
        bright = np.clip((l3 - bl3 - 0.02) / 0.04, 0, 1) * hz
        bright = np.clip(box_blur(bright, 1) * 2, 0, 1) * hz
        col = col * (1 - bright[..., None]) + (box_blur(col, 3) * g.get("seam_dark", 0.85) * np.array([1.0, 0.92, 0.92]))[...] * bright[..., None]
        # 嘴唇內側的小 UV 島（排在貼圖最下方）→ 也改成深玫瑰色（閉嘴時唇縫看到的就是它們）
        rows_ = np.arange(res)[:, None] < int(0.118 * res)
        inner = rows_ & M & (np.abs(X) < max(xs) + 0.004) & (np.abs(Z - mzl) < 0.012)
        dk = lt[None, None, :] * g.get("inner_dark", 0.55)
        col = np.where(inner[..., None], dk * (0.8 + 0.4 * col.mean(2, keepdims=True) / max(1e-3, float(col[inner].mean()) if inner.any() else 1)), col)
        print("唇內側小島像素", int(inner.sum()))
        # 上唇緣（唇線）淡淡的高光，唇形更清楚
        edge = np.clip(lm, 0, 1) * (1 - np.clip(lm * 1.6 - 0.6, 0, 1))
        col = col * (1 + g.get("edge", 0.05) * edge[..., None] * up[..., None])
        # r05：唇縫線改成 seam_col（#6e3f3a）、寬 seam_w：每 1 mm 一格，嘴唇面頂點裡前方 6 mm 內 y 最凹的點＝唇縫
        if g.get("seam_col") is not None:
            sc_ = np.array(g["seam_col"]) / np.array(cfg.get("face_tone", (1.0, 1.0, 1.0))); sw = g.get("seam_w", 0.0005)
            bins = {}
            for f in lp:
                for vi in f:
                    c = lv[vi]
                    if abs(c.z - mzl) < 0.004:
                        bins.setdefault(int(round(c.x / 0.001)), []).append(c)
            xb = []; zb_ = []; yb_ = []
            for b in sorted(bins):
                cs = bins[b]; ym = max(c.y for c in cs)
                fr = [c for c in cs if c.y > ym - 0.006]
                k_ = min(fr, key=lambda c: c.y)
                xb.append(b * 0.001); zb_.append(k_.z); yb_.append(ym)
            _ns = g.get("seam_smooth", 3); xb = np.array(xb); zb_ = np.convolve(np.pad(zb_, _ns // 2, mode="edge"), np.ones(_ns) / _ns, "valid")   # r08：可調平滑寬度（唇縫中間不折）; yb_ = np.array(yb_)
            zs_ = np.interp(X, xb, zb_); ys_ = np.interp(X, xb, yb_)
            on = M & (np.abs(X) < xb.max() + 0.0005) & (Y > ys_ - 0.006) & (Y < ys_ + 0.003)
            ln_ = np.clip((sw * 0.5 + 0.00025 - np.abs(Z - zs_)) / 0.0005, 0, 1) * on
            ln_ = ln_ * np.clip((xb.max() + 0.0005 - np.abs(X)) / 0.002, 0, 1)
            col = col * (1 - ln_[..., None]) + sc_[None, None, :] * ln_[..., None]
            # 嘴唇內側（唇縫往裡面，閉嘴時從縫看到的）也用同一個顏色，不要灰紫
            deep = M & (np.abs(X) < xb.max()) & (np.abs(Z - zs_) < 0.003) & (Y <= ys_ - 0.006) & (Y > ys_ - 0.02)
            col = np.where((deep | inner)[..., None], sc_[None, None, :] * 0.9, col)
            print("唇縫線：%d 格、z %.4f～%.4f、像素 %d、內側 %d" % (len(xb), float(zb_.min()), float(zb_.max()), int((ln_ > 0.5).sum()), int(deep.sum())))
        # r05：唇下陰影：下唇緣（每 1 mm 一格嘴唇面最低點）往下 w 寬、亮度 -k，嘴角 4 mm 淡出
        us = g.get("under_shade")
        if us:
            lo = {}
            for f in lp:
                for vi in f:
                    c = lv[vi]
                    if c.z < mzl:
                        b = int(round(c.x / 0.001))
                        if b not in lo or c.z < lo[b][0]: lo[b] = (c.z, c.y)
            bx = np.array(sorted(lo)) * 0.001; bz = np.array([lo[b][0] for b in sorted(lo)]); by = np.array([lo[b][1] for b in sorted(lo)])
            bz = np.convolve(np.pad(bz, 2, mode="edge"), np.ones(5) / 5, "valid")      # 下唇緣每格的最低點會跳 → 平滑，不然陰影上緣變鋸齒
            zl_ = np.interp(X, bx, bz); yl_ = np.interp(X, bx, by)
            d_ = zl_ - Z
            band = np.clip(d_ / 0.0005, 0, 1) * np.clip((us["w"] - d_) / 0.001 + 0.5, 0, 1)
            k5 = band * us["k"] * np.clip((bx.max() - 0.001 - np.abs(X)) / 0.004, 0, 1) * M * (Y > yl_ - 0.008) * (1 - np.clip(lm, 0, 1))
            k5 = box_blur(k5.astype(np.float32), 2)
            col = col * (1 - k5[..., None])
            print("唇下陰影：寬 %.1f mm、最多暗 %.0f%%、像素 %d" % (us["w"] * 1000, float(k5.max()) * 100, int((k5 > 0.05).sum())))
        # r08：下唇中間的高光（亮點）：下唇中線高度（唇縫到下唇緣的 frac 處）、橢圓高斯 (rx, rz)、亮度 ×(1+k)、稍微偏白
        hl = g.get("lower_hi")
        if hl:
            zlo = min(lv[vi].z for f in lp for vi in f if abs(lv[vi].x) < 0.002)
            zc_ = mzl + (zlo - mzl) * hl.get("frac", 0.4)
            gk = np.exp(-((X / hl["rx"]) ** 2 + ((Z - zc_) / hl["rz"]) ** 2)) * np.clip(lm, 0, 1) * (1 - up) * M
            gk = box_blur(gk.astype(np.float32), 1)
            tint = np.array(hl.get("tint", (1.0, 0.97, 0.97)))
            col = col * (1 + hl["k"] * gk[..., None] * tint[None, None, :])
            print("下唇高光：z %.4f（唇縫 %.4f、下唇緣 %.4f）、最多亮 %.0f%%、像素 %d" % (zc_, mzl, zlo, float(gk.max()) * hl["k"] * 100, int((gk > 0.2).sum())))
    else:
        lt = np.array(cfg.get("lip_tint", (0.60, 0.33, 0.30)))
        lum = col.mean(2, keepdims=True)
        lipcol = lt[None, None, :] * (lum / max(1e-3, lt.mean())) * 0.98
        col = col * (1 - 0.45 * lips[..., None]) + lipcol * 0.45 * lips[..., None]

    # 3b) V0.3.3：額頭（瀏海縫隙會露出來）清掉 MPFB 皮膚的髮際線碎點
    fc = cfg.get("face_forehead_clean", 0.0)
    if fc:
        zf = np.clip((Z - (eye_z + cfg.get("forehead_z0", 0.022))) / 0.012, 0, 1) * front * soft(np.abs(X), 0.055, 0.075)
        lowf2 = box_blur(col, 10)
        cleaned2 = ref[None, None, :] * np.clip(col / np.maximum(lowf2, 1e-3), 0.85, 1.15) ** 0.5
        col = col * (1 - fc * zf[..., None]) + cleaned2 * (fc * zf[..., None])
    # 3c) V0.3.3：雙眼皮摺線（上眼皮上方一條細的暗線＋線下淡淡的陰影）、淡淡的臉頰血色
    cr = cfg.get("face_crease")
    if cr and eyes is not None:
        for sg in (1, -1):
            ec = [v for v in ev if v.x * sg > 0]
            c3 = sum(ec, Vector()) / len(ec)
            xo = (X - c3.x) * sg                                     # 往外眼角為正
            a = cr.get("a", 0.016)
            t = np.clip(np.abs(xo) / a, 0, 1)
            zc = c3.z + cr.get("h", 0.0085) * np.sqrt(np.clip(1 - t ** 2, 0, 1)) + cr.get("tilt", 0.0015) * np.clip(xo / a, -1, 1) + cr.get("dz", 0.0)
            d = np.abs(Z - zc)
            on = M & (np.abs(xo) < a * 0.98) & (Y > c3.y - cr.get("back", 0.012)) & (Z > c3.z)
            fade = np.clip((1 - t) / 0.25, 0, 1)                       # 兩端淡出
            line = np.clip((cr.get("w", 0.00035) - d) / cr.get("w", 0.00035) + 0.5, 0, 1) * on * fade
            shade = np.clip((zc - Z) / 0.0025, 0, 1) * np.clip((Z - (zc - 0.004)) / 0.001, 0, 1) * on * fade
            k3 = np.clip(line * cr.get("k", 0.35) + shade * cr.get("shade", 0.08), 0, 0.6)
            col = col * (1 - k3[..., None]) + col * np.array([0.55, 0.42, 0.38])[None, None, :] * k3[..., None]
    # 3d) 臉部循環 r02：眼周烘焙 AO（小範圍、低取樣）＋雙眼皮折線陰影（照網格量到的睫毛根位置）
    if cfg.get("eye_ao") and eyes is not None:
        col = bake_eye_ao(col, M, X, Y, Z, body, eyes, eye_z, eye_y, cfg["eye_ao"], res)
    if cfg.get("lid_crease") and eyes is not None:
        col = paint_lid_crease(col, M, X, Y, Z, body, eyes, cfg["lid_crease"], res)
    if cfg.get("orbit_shade") and eyes is not None:
        col = paint_orbit_shade(col, M, X, Y, Z, body, eyes, cfg["orbit_shade"], res)
    if cfg.get("jaw_shade"):                                         # r04：下顎線陰影
        col = paint_jaw_shade(col, M, X, Y, Z, body, eye_z, cfg["jaw_shade"], res)
    bl = cfg.get("face_blush", 0.0)
    if bl:
        for sg in (1, -1):
            d = np.sqrt((X - sg * 0.040) ** 2 + (Z - (eye_z - 0.034)) ** 2)
            k4 = np.clip(1 - d / 0.022, 0, 1) ** 2 * front * bl
            col = col * (1 - k4[..., None]) + col * np.array([1.08, 0.90, 0.88])[None, None, :] * k4[..., None]
    nb = cfg.get("nose_blush")                # r03：鼻翼旁淡淡紅潤
    if nb:
        for sg in (1, -1):
            d = np.sqrt((X - sg * nb[0]) ** 2 + (Z - (eye_z + nb[1])) ** 2)
            k4 = np.clip(1 - d / nb[2], 0, 1) ** 2 * front * nb[3]
            col = col * (1 - k4[..., None]) + col * np.array([1.08, 0.90, 0.88])[None, None, :] * k4[..., None]

    # 4) 膚色：偏暖白皙
    tone = np.array(cfg.get("face_tone", (1.04, 1.02, 0.99)))
    col = col * tone[None, None, :]

    # 4b) 鬍渣／鬍子陰影（下巴、人中、下顎）
    bd = cfg.get("face_beard")
    if bd:
        mzz = mz
        zb = np.clip((mzz + bd.get("top", 0.018) - Z) / 0.006, 0, 1) * np.clip((Z - (eye_z - bd.get("bottom", 0.16))) / 0.01, 0, 1)
        side = np.clip((Y - (eye_y - bd.get("back", 0.09))) / 0.02, 0, 1)
        sp = np.clip((noise(res, 400, 77, 1) - 0.35) * 3, 0, 1)
        k = zb * side * (1 - lips) * bd.get("strength", 0.5) * (0.6 + 0.4 * sp)
        col = col * (1 - k[..., None]) + np.array(bd.get("color", (0.08, 0.06, 0.05)))[None, None, :] * k[..., None]
    # 4c) 雀斑（臉頰、鼻樑）
    fr = cfg.get("face_freckles")
    if fr:
        rr = np.random.default_rng(fr[1])
        for _ in range(fr[0]):
            x = rr.uniform(-0.055, 0.055); dz = rr.uniform(-0.05, -0.012)
            if abs(x) < 0.012 and dz < -0.03: continue
            sel = M & (np.abs(X - x) < 0.003) & (np.abs(Z - (eye_z + dz)) < 0.003)
            if not sel.any(): continue
            yy = Y[sel].max(); size = rr.uniform(0.0005, 0.0010)
            d = np.sqrt((X - x) ** 2 + (Z - (eye_z + dz)) ** 2 + (Y - yy) ** 2)
            a = np.clip((size - d) / (size * 0.5), 0, 1) * rr.uniform(0.25, 0.5)
            col = col * (1 - a[..., None]) + np.array([0.45, 0.26, 0.17])[None, None, :] * a[..., None]

    # 5) 小痣（世界座標，相對眼睛高度）
    mcol = np.array(cfg.get("mole_col", (0.24, 0.15, 0.11)))
    for x, dz, size in cfg.get("face_moles", []):
        # 找最接近的臉表面點：用前方最外層
        sel = M & (np.abs(X - x) < 0.003) & (np.abs(Z - (eye_z + dz)) < 0.003)
        if not sel.any():
            print("痣沒找到", x, dz); continue
        # r02：表面點＝(x, z) 最近、且在最外層的像素（原本取視窗內最大 Y，臉頰斜面上會差好幾 mm → 痣畫不出來）
        fr_ = sel & (Y > Y[sel].max() - 0.008)
        iy_, ix_ = np.nonzero(fr_)
        j = np.argmin((X[iy_, ix_] - x) ** 2 + (Z[iy_, ix_] - (eye_z + dz)) ** 2)
        yy = Y[iy_[j], ix_[j]]
        d = np.sqrt((X - x) ** 2 + (Z - (eye_z + dz)) ** 2 + (Y - yy) ** 2)
        a = np.clip((size - d) / (size * 0.35), 0, 1) * cfg.get("mole_a", 0.8)
        col = col * (1 - a[..., None]) + mcol[None, None, :] * a[..., None]

    # 6) 臉部循環 r02：頭皮打底（髮帽附近的頭皮畫成深色，髮片縫隙看到的是暗色不是膚色）
    sd = cfg.get("scalp_dark")
    if sd and hair is not None:
        col = paint_scalp(col, M, X, Y, Z, hair, sd, res)
    # 7) 臉部循環 r02：眉毛改畫在貼圖上（多層細毛筆觸）
    bp = cfg.get("brow_paint")
    if bp:
        col = paint_brows(col, M, X, Y, Z, eye_z, eye_y, bp, res)

    col = np.clip(np.nan_to_num(col, nan=0.5), 0, 1)
    col = dilate(col, M, 10)
    img = save_img(col, name + "_face_c", fmt="JPEG")
    # ---- 寫回新 UV、指定材質槽 1 ----
    for l, val in new.items():
        uvl.data[l].uv = val
    for p in polys:
        p.material_index = 1
    print("臉部貼圖", name, res, "頭部面數", len(polys))
    return img
