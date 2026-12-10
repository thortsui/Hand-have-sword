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


def make_face_texture(body, skin_arr, cfg, name, res=2048, eyes=None):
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
    zt = np.clip(((eye_z - 0.050) - Z) / 0.010, 0, 1) * np.clip((Z - (eye_z - 0.150)) / 0.015, 0, 1)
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
    lt = np.array(cfg.get("lip_tint", (0.60, 0.33, 0.30)))
    lum = col.mean(2, keepdims=True)
    lipcol = lt[None, None, :] * (lum / max(1e-3, lt.mean())) * 0.98
    col = col * (1 - 0.45 * lips[..., None]) + lipcol * 0.45 * lips[..., None]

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
    for x, dz, size in cfg.get("face_moles", []):
        # 找最接近的臉表面點：用前方最外層
        sel = M & (np.abs(X - x) < 0.003) & (np.abs(Z - (eye_z + dz)) < 0.003)
        if not sel.any():
            print("痣沒找到", x, dz); continue
        yy = Y[sel].max()
        d = np.sqrt((X - x) ** 2 + (Z - (eye_z + dz)) ** 2 + (Y - yy) ** 2)
        a = np.clip((size - d) / (size * 0.35), 0, 1) * 0.8
        col = col * (1 - a[..., None]) + np.array([0.24, 0.15, 0.11])[None, None, :] * a[..., None]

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
