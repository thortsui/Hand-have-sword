# 打草稿第 6 步：細節質感（幾何不動）。設定在 cfg_01.py 的 sketch_detail（＋照 s5c 改過參數的 photo_r10／skin_r09／eye_r10）。
#   store_face_info(basemesh, parts, CFG)   build_body 最後呼叫：把 s5c 特徵點（face_sketch_features.measure 的 F 點）、眉毛目標的 3D 點、
#                                           眼裂上下緣存成 body 自訂屬性 r09_lm／r09_eye_*／r09_top_*／r09_bot_*（舊的頂點編號版在 sketch 幾何上不準）
#   paint_iris(out, iris, lum, CFG)          hero01_tex 的眼睛貼圖：虹膜範圍內畫程序化虹膜（瞳孔、皺褶環、放射纖維、角膜緣暗環）
#   caruncle_pink(eyes, out, CFG)            淚阜（眼球網格後面接的肉丘）uv 移到貼圖一角畫的粉紅
#   指令（在 assets/models/chars 底下）：
#     blender -b src/work/01-hero_body.blend --python src/face_sketch_detail.py -- hair <輸出.json>    頭髮檢查（髮際線、鬢角、耳上、透膚）
#     blender -b src/work/01-hero_mat.blend  --python src/face_sketch_detail.py -- tex  <輸出.json>    貼圖檢查（粗糙度分區、法線、眼睛附件露出）
# 座標：Blender 世界座標，+X 角色右、+Y 臉朝前、+Z 上、公尺。
import os, sys, json, math
import numpy as np

SRC = os.path.dirname(os.path.abspath(__file__))
CHARS = os.path.dirname(SRC)
MM = 0.001


def _S(t):
    t = np.clip(t, 0.0, 1.0); return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- 特徵點
def store_face_info(ob, parts, CFG, log=print):
    import bpy
    from mathutils import Vector
    import face_sketch_features as fsf
    import face_r09, face_r10
    eyes = parts["eyes"]
    F = fsf.measure(ob, eyes, CFG, None)
    V = np.array([v.co[:] for v in ob.data.vertices])
    LMI = CFG["face_landmarks"]
    lm = {
        "nose_tip": F["prn"], "nasion": F["nasion"], "lower_lip": F["li"], "chin_front": F["pg"], "chin_bottom": F["me"],
        "mouth_R": F["mouth_R"], "mouth_L": F["mouth_L"], "mouth_center": F["stomion"],
        "ala_R": F["ala_R"], "ala_L": F["ala_L"],
        "ear_top_R": F["ear_top_R"], "ear_bot_R": F["ear_bot_R"], "ear_top_L": F["ear_top_L"], "ear_bot_L": F["ear_bot_L"],
    }
    # 沒有 F 點的：唇峰、下顎角用 MPFB 頂點（第 5 步之前的拓撲沒變，頂點跟著幾何走）
    for k in ("lip_peak_R", "lip_peak_L", "gonion_R", "gonion_L"):
        lm[k] = V[LMI[k]].tolist()
    # 眉毛目標（brow_targets：x、相對瞳孔的 z）→ 正前方射線打到皮膚的 3D 點
    bt = json.load(open(os.path.join(CHARS, CFG["photo_r10"]["brow_targets"]), encoding="utf-8"))
    inb = face_r10._inbody(ob); tb = face_r10._tree(ob.data, inb)
    for sd in ("R", "L"):
        pz = F["pupil_" + sd][2]
        for k in ("head", "peak"):
            t = bt["brow_%s_%s" % (k, sd)]
            x, z = t["x_mm"] * MM, pz + t["z_rel_pupil_mm"] * MM
            h = tb.ray_cast(Vector((x, 0.6, z)), Vector((0, -1, 0)))
            lm["brow_%s_%s" % (k, sd)] = [x, float(h[0].y) if h[0] is not None else F["pupil_" + sd][1], z]
    ob["r09_lm"] = {k: [float(a) for a in v] for k, v in lm.items()}
    for sg, sfx in ((1, "r"), (-1, "l")):
        C, R, yf = face_r10.eye_fit(eyes, sg)
        a0, a1, top, bot = face_r09.eye_open(ob.data, inb, eyes, sg, C)
        ob["r09_eye_" + sfx] = [C.x, C.y, C.z, R, yf, a0, a1]
        ob["r09_top_" + sfx] = [v for p in top for v in p]
        ob["r09_bot_" + sfx] = [v for p in bot for v in p]
    ob["s6_F"] = json.dumps({k: v for k, v in F.items() if isinstance(v, (list, float, int))}, default=float)
    log("s6 特徵點已存（s5c F 點）：%d 個＋眉毛目標 4 點＋眼裂上下緣；眼球半徑 右 %.2f mm" % (len(lm), ob["r09_eye_r"][3] * 1000))


# ---------------------------------------------------------------- 虹膜
def _vnoise2(u, v, cell, seed):
    """2D 值雜訊（格點 hash＋smoothstep 內插）"""
    iu = np.floor(u / cell).astype(np.int64); iv = np.floor(v / cell).astype(np.int64)
    fu = u / cell - iu; fv = v / cell - iv
    def h(a, b):
        x = (a * 374761393 + b * 668265263 + seed * 2147483647) & 0xFFFFFFFF
        x = ((x ^ (x >> 13)) * 1274126177) & 0xFFFFFFFF
        return (x & 0xFFFF) / 65535.0
    su = fu * fu * (3 - 2 * fu); sv = fv * fv * (3 - 2 * fv)
    return (h(iu, iv) * (1 - su) * (1 - sv) + h(iu + 1, iv) * su * (1 - sv) + h(iu, iv + 1) * (1 - su) * sv + h(iu + 1, iv + 1) * su * sv)


def paint_iris(out, iris, lum, CFG, log=print):
    """out (H,W,3) 眼睛貼圖（第 0 列＝v 0）；iris (H,W) 原本的虹膜遮罩（0～1）。每塊虹膜（貼圖上兩眼共用時可能 1～2 塊）
    找中心、半徑（36 個方向走到遮罩邊的中位數），在 r ≤ 1.04R 畫：瞳孔（pupil·R，柔邊）、內圈暖棕→外圈深棕、放射纖維、
    皺褶環（collar·R 稍亮）、隱窩（暗斑）、角膜緣暗環（最外 limbus_w·R 暗 limbus_k）。平均色再對準 eye_iris_mean。"""
    IR = CFG["sketch_detail"]["iris"]
    h, w = iris.shape
    m = (iris > 0.5) | (lum < 0.10)          # 瞳孔（原圖最暗）也算在虹膜裡（同 face_sketch_shapes.iris_mask_tex）
    # 連通塊（粗略：用 x 方向分群，貼圖上兩眼虹膜不會重疊）
    ys, xs = np.nonzero(m)
    if len(xs) < 50:
        log("s6 虹膜：找不到遮罩"); return out, []
    blobs = []
    order = np.argsort(xs); xs_s = xs[order]
    gaps = np.where(np.diff(xs_s) > w * 0.05)[0]
    cuts = [0] + list(gaps + 1) + [len(xs_s)]
    for a, b in zip(cuts[:-1], cuts[1:]):
        sel = order[a:b]
        if len(sel) > 50: blobs.append((ys[sel], xs[sel]))
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    info = []
    for by, bx in blobs:
        cy, cx = float(by.mean()), float(bx.mean())
        rs = []
        for a in np.linspace(0, 2 * math.pi, 36, endpoint=False):
            r = 0
            for k in range(1, int(w / 4)):
                i, j = int(round(cy + k * math.sin(a))), int(round(cx + k * math.cos(a)))
                if not (0 <= i < h and 0 <= j < w) or not m[i, j]: break
                r = k
            rs.append(r)
        R = float(np.median(rs)) + 0.5
        r = np.hypot(yy - cy, xx - cx) / R
        ang = np.arctan2(yy - cy, xx - cx)
        reg = r < 1.06
        # 放射纖維：角度方向的高頻雜訊（沿半徑拉長）
        nf, kf = IR["fibers"]
        fib = _vnoise2(ang * nf / (2 * math.pi) * 8.0, r * 3.0, 1.0, IR["seed"]) * 0.6 + _vnoise2(ang * nf / (2 * math.pi) * 20.0, r * 6.0, 1.0, IR["seed"] + 1) * 0.4
        crypt = _S((_vnoise2(ang * 9.0, r * 5.0, 1.0, IR["seed"] + 2) - 0.72) / 0.12) * _S((r - IR["pupil"] - 0.05) / 0.05) * _S((0.9 - r) / 0.1)
        t = np.clip((r - IR["pupil"]) / (1 - IR["pupil"]), 0, 1)
        base = np.array(IR["inner"])[None, None, :] * (1 - t[..., None]) + np.array(IR["outer"])[None, None, :] * t[..., None]
        col = base * (1 + kf * (fib[..., None] - 0.5) * 2)
        col = col * (1 + IR["collar_k"] * np.exp(-((r - IR["collar"]) / 0.05) ** 2))[..., None]
        col = col * (1 - IR["crypt"] * crypt * 3)[..., None]
        limb = _S((r - (1 - IR["limbus_w"])) / IR["limbus_w"])
        col = col * (1 - IR["limbus_k"] * limb)[..., None]
        # 平均色對準 eye_iris_mean（瞳孔外、角膜緣內）
        mk = reg & (r > IR["pupil"] + 0.05) & (r < 0.92)
        tgt = CFG.get("eye_iris_mean")
        if tgt is not None and mk.any():
            col = col * (np.array(tgt) / np.maximum(col[mk].mean(0), 1e-4))[None, None, :]
        pup = 1 - _S((r - IR["pupil"]) / IR["pupil_soft"])
        col = col * (1 - pup[..., None]) + np.array([0.008, 0.007, 0.007])[None, None, :] * pup[..., None]
        # 邊緣：r 1.0～1.06 跟眼白柔邊混合
        a = 1 - _S((r - 0.99) / 0.07)
        out = np.where(reg[..., None], out * (1 - a[..., None]) + col * a[..., None], out)
        info.append(dict(center_px=(round(cx, 1), round(cy, 1)), R_px=round(R, 1), pupil_ratio=IR["pupil"],
                         mean_rgb=[round(float(v), 3) for v in col[mk].mean(0)] if mk.any() else None))
    log("s6 虹膜：%d 塊、半徑 %s px（瞳孔 %.2f R、角膜緣暗環寬 %.2f R 暗 %.0f%%、纖維 %d 條）"
        % (len(info), [i["R_px"] for i in info], IR["pupil"], IR["limbus_w"], IR["limbus_k"] * 100, IR["fibers"][0]))
    return out, info


def caruncle_pink(eyes, out, CFG, log=print):
    """淚阜：眼球網格 s5_ball_verts 以後的頂點（第 5a 步接上的肉丘）uv 移到貼圖左下角一塊沒用到的地方，那塊畫粉紅（中間亮一點）"""
    CA = CFG["sketch_detail"]["caruncle"]
    me = eyes.data
    nb = int(eyes.get("s5_ball_verts", len(me.vertices)))
    h, w = out.shape[:2]
    uvl = me.uv_layers.active.data
    used = np.zeros((64, 64), bool)
    for p in me.polygons:
        if min(p.vertices) >= nb: continue
        for li in p.loop_indices:
            u, v = uvl[li].uv
            used[min(63, max(0, int(v * 64))), min(63, max(0, int(u * 64)))] = True
    # 找一塊 4×4 格（1/16 貼圖寬）都沒用到的地方（從左下角開始找）
    spot = None
    for i in range(0, 60):
        for j in range(0, 60):
            if not used[max(0, i - 1):i + 5, max(0, j - 1):j + 5].any():
                spot = (i, j); break
        if spot: break
    if spot is None:
        log("s6 淚阜：貼圖找不到空位，沒改"); return out, None
    v0, u0 = (spot[0] + 0.5) / 64, (spot[1] + 0.5) / 64; sz = 3.0 / 64
    # 淚阜每個 loop：依頂點在淚阜裡的相對位置（球面上的 u、z 範圍）給 uv，中間亮、邊緣接近眼白邊的粉
    P = np.array([v.co[:] for v in me.vertices])
    n = 0
    for sg in (1, -1):
        idx = [i for i in range(nb, len(P)) if P[i, 0] * sg > 0]
        if not idx: continue
        Q = P[idx]; lo = Q.min(0); hi = Q.max(0)
        rel = {i: ((abs(P[i, 0]) - abs(lo[0] if sg > 0 else hi[0])) / max(1e-6, abs(hi[0] - lo[0])), (P[i, 2] - lo[2]) / max(1e-6, hi[2] - lo[2])) for i in idx}
        for p in me.polygons:
            if min(p.vertices) < nb or P[p.vertices[0], 0] * sg <= 0: continue
            for li, vi in zip(p.loop_indices, p.vertices):
                a, b = rel[vi]
                uvl[li].uv = (u0 + min(max(a, 0), 1) * sz, v0 + min(max(b, 0), 1) * sz); n += 1
    yy, xx = np.mgrid[0:h, 0:w]
    uu = (xx + 0.5) / w; vv = (yy + 0.5) / h
    box = (uu > u0 - 0.004) & (uu < u0 + sz + 0.004) & (vv > v0 - 0.004) & (vv < v0 + sz + 0.004)
    rr = np.hypot((uu - u0 - sz / 2) / (sz / 2), (vv - v0 - sz / 2) / (sz / 2))
    k = np.clip(1 - rr, 0, 1)[..., None]
    col = np.array(CA["edge"])[None, None, :] * (1 - k) + np.array(CA["col"])[None, None, :] * k
    out = np.where(box[..., None], col, out)
    log("s6 淚阜：%d 個 uv 移到貼圖 (%.3f, %.3f) 起 %.3f 寬的粉紅塊（中心 %s、邊 %s）" % (n, u0, v0, sz, CA["col"], CA["edge"]))
    return out, dict(uv0=(u0, v0), size=sz, loops=n)


# ---------------------------------------------------------------- 檢查：頭髮
def hair_check(CFG, out_path, log=print):
    """頭髮（髮帽＋髮片＋瀏海）跟新頭形的關係：
    H1 三角形；H2 透膚：頭皮區（髮際線以上、耳上、後腦）從外往頭中心打射線，先打到皮膚（沒先打到頭髮）的比例；
    H3 穿模：髮片頂點在皮膚裡面（從頂點往外打射線打到皮膚＝在皮膚內）的數量；
    H4 耳朵上方：耳上緣上方 0～15 mm、耳前後 ±15 mm 範圍內，頭髮離耳朵（ears 材質）最近距離（< 0.5 mm 算穿）；
    H5 髮際線：中線額頭從上往下打，第一個「頭髮不再蓋住皮膚」的高度（相對瞳孔）；鬢角：|x| 最外側頭髮下緣高度（相對耳上緣）"""
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    import face_sketch as fs
    NAME = CFG["name"]
    body = bpy.data.objects[NAME + "_body"]; hair = bpy.data.objects[NAME + "_hair"]; eyes = bpy.data.objects[NAME + "_eyes"]
    dg = bpy.context.evaluated_depsgraph_get()
    def tree_of(o, pred=None):
        me = o.evaluated_get(dg).to_mesh(); mw = o.matrix_world
        V = [mw @ v.co for v in me.vertices]
        F = [list(p.vertices) for p in me.polygons if pred is None or pred(p)]
        t = BVHTree.FromPolygons(V, F); n = len(F)
        o.evaluated_get(dg).to_mesh_clear()
        return t, V, n
    em = {i for i, m in enumerate(body.data.materials) if m and m.name.lower().endswith("ears")}
    tb, BV, _ = tree_of(body, lambda p: p.center.z > 1.40)
    te, _, _ = tree_of(body, lambda p: p.material_index in em)
    th, HV, nh = tree_of(hair)
    tris = sum(len(p.vertices) - 2 for p in hair.data.polygons)
    import face_r10
    C, R, yf = face_r10.eye_fit(eyes, 1); ez = C.z
    E = np.array([BV[i][:] for p in body.data.polygons if p.material_index in em for i in p.vertices])
    ear_top = float(E[:, 2].max()); ear_front = float(E[:, 1].max()); ear_back = float(E[:, 1].min())
    hc = Vector((0.0, 0.035, ez + 0.035))          # 頭中心（大約）
    res = dict(tris=tris, max_tris=CFG["sketch_detail"]["hair_check"]["max_tris"])
    # H2 透膚：球面方向取樣（只取頭皮區：z > 耳上緣 − 5 mm，且不在臉正面：y < 額頭前 或 z > 髮際線）
    bare = []; tot = 0; reg_cnt = {}
    for el in np.radians(np.arange(-10, 89, 3)):
        for az in np.radians(np.arange(0, 360, 3)):
            d = Vector((math.cos(el) * math.sin(az), math.cos(el) * math.cos(az), math.sin(el)))
            o = hc + d * 0.30
            hs = tb.ray_cast(o, -d, 0.35); hh = th.ray_cast(o, -d, 0.35)
            if hs[0] is None: continue
            p = hs[0]
            if p.z < ear_top - 0.005: continue
            front = d.y > 0.55 and p.z < ez + 0.060            # 臉／額頭（髮際線以下）不算
            if front: continue
            reg = "top" if el > math.radians(55) else ("back" if d.y < -0.3 else ("front" if d.y > 0.3 else "side"))
            tot += 1; reg_cnt.setdefault(reg, [0, 0]); reg_cnt[reg][1] += 1
            if hh[0] is None or hh[3] > hs[3] - 0.0002:
                bare.append([round(p.x * 1000, 1), round(p.y * 1000, 1), round((p.z - ez) * 1000, 1)]); reg_cnt[reg][0] += 1
    res["bare_frac"] = len(bare) / max(1, tot); res["bare_n"] = len(bare); res["rays"] = tot
    res["bare_by_region"] = {k: dict(bare=v[0], rays=v[1], frac=round(v[0] / max(1, v[1]), 4)) for k, v in reg_cnt.items()}
    res["bare_pts_mm_rel_pupil"] = bare[:40]
    # H3 穿模：髮片頂點在皮膚內（往外（離頭中心）打射線，先打到的皮膚面的法線跟射線同向 → 在皮膚內）
    inside = 0; inside_pts = []
    Hn = np.array([v[:] for v in HV])
    step = max(1, len(Hn) // 6000)
    for q in Hn[::step]:
        qv = Vector(q); d = (qv - hc)
        if d.length < 1e-6: continue
        d.normalize()
        h = tb.ray_cast(qv + d * 0.00005, d, 0.05)
        if h[0] is not None and h[1].dot(d) > 0:
            inside += 1
            if len(inside_pts) < 30: inside_pts.append([round(q[0] * 1000, 1), round(q[1] * 1000, 1), round((q[2] - ez) * 1000, 1)])
    res["inside_skin"] = inside; res["inside_checked"] = len(Hn[::step]); res["inside_pts_mm_rel_pupil"] = inside_pts
    # H4 耳朵上方：耳上緣到 +15 mm、耳前後 ±15 mm 的頭髮頂點離耳朵（ears 面）最近距離
    near = []
    for q in Hn:
        if abs(q[0]) < 0.055 or not (ear_top - 0.004 < q[2] < ear_top + 0.015) or not (ear_back - 0.015 < q[1] < ear_front + 0.015): continue
        n = te.find_nearest(Vector(q))
        if n[0] is not None: near.append(n[3])
    res["ear_clear_min_mm"] = round(min(near) * 1000, 2) if near else None
    res["ear_clear_lt0p5"] = int(sum(1 for d in near if d < 0.0005))
    # H5 髮際線（中線）：額頭前方從瞳孔上 30 mm 往上，每 0.5 mm 正前方射線；第一個先打到頭髮的高度
    hl = None
    for dz in np.arange(0.030, 0.110, 0.0005):
        o = Vector((0.0, 0.6, ez + dz))
        hs = tb.ray_cast(o, Vector((0, -1, 0))); hh = th.ray_cast(o, Vector((0, -1, 0)))
        if hh[0] is not None and (hs[0] is None or hh[3] < hs[3] + 0.0005):
            hl = dz; break
    res["hairline_mid_mm_rel_pupil"] = None if hl is None else round(hl * 1000, 1)
    # 鬢角：側面（從 +x 往 -x）每 0.5 mm 往下，耳前 5～20 mm 的 y 範圍內，最低一個先打到頭髮的高度（相對耳上緣）
    sb = {}
    for sg, sd in ((1, "R"), (-1, "L")):
        low = None
        for y in np.arange(ear_front + 0.003, ear_front + 0.020, 0.002):
            for dz in np.arange(0.030, -0.040, -0.0005):
                o = Vector((sg * 0.3, y, ear_top + dz))
                hs = tb.ray_cast(o, Vector((-sg, 0, 0))); hh = th.ray_cast(o, Vector((-sg, 0, 0)))
                if hh[0] is not None and (hs[0] is None or hh[3] < hs[3] + 0.0005):
                    low = dz if low is None else min(low, dz)
        sb[sd] = None if low is None else round(low * 1000, 1)
    res["sideburn_low_mm_rel_ear_top"] = sb
    res["ear_top_mm_rel_pupil"] = round((ear_top - ez) * 1000, 1)
    json.dump(res, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log("s6 頭髮：三角形 %d（≤ %d）、透膚 %.2f%%（%d/%d）%s、穿模頂點 %d/%d、耳上最近 %s mm（<0.5 有 %d）、髮際線中線 瞳孔上 %s mm、鬢角最低 耳上緣 %s mm"
        % (tris, res["max_tris"], 100 * res["bare_frac"], len(bare), tot, {k: v["frac"] for k, v in res["bare_by_region"].items()}, inside, res["inside_checked"],
           res["ear_clear_min_mm"], res["ear_clear_lt0p5"], res["hairline_mid_mm_rel_pupil"], sb))
    return res


# ---------------------------------------------------------------- 檢查：貼圖（粗糙度分區、法線、附件露出）
def tex_check(CFG, out_path, log=print):
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    NAME = CFG["name"]
    body = bpy.data.objects[NAME + "_body"]; eyes = bpy.data.objects[NAME + "_eyes"]
    me = body.data
    res = {}
    def img(nm):
        im = bpy.data.images.get(nm)
        if im is None: return None
        w, h = im.size
        return np.array(im.pixels[:], dtype=np.float32).reshape(h, w, im.channels)
    orm = img(NAME + "_face_orm"); nrm = img(NAME + "_face_n"); col = img(NAME + "_face_c")
    # 每個頭部面中心 → uv → 讀粗糙度／法線；分區：T 字（額頭中央、鼻樑）、臉頰、嘴唇
    lm = {k: np.array(v) for k, v in body["r09_lm"].items()}
    e = list(body["r09_eye_r"]); ez = e[2]
    uvl = me.uv_layers.active.data
    zones = {"T_forehead": [], "T_nose": [], "cheek": [], "lips": [], "chin": []}
    lipm = {i for i, m in enumerate(me.materials) if m and "face" in m.name.lower()}
    for p in me.polygons:
        c = p.center
        if c.z < 1.40 or c.y < 0.05: continue
        u = sum(uvl[li].uv[0] for li in p.loop_indices) / p.loop_total; v = sum(uvl[li].uv[1] for li in p.loop_indices) / p.loop_total
        ax = abs(c.x); dz = c.z - ez
        z = None
        if ax < 0.012 and 0.022 < dz < 0.050: z = "T_forehead"
        elif ax < 0.006 and -0.035 < dz < -0.005 and c.y > lm["nasion"][1]: z = "T_nose"
        elif 0.030 < ax < 0.050 and -0.045 < dz < -0.020: z = "cheek"
        elif ax < 0.015 and abs(c.z - lm["mouth_center"][2]) < 0.006 and c.y > lm["mouth_center"][1] - 0.004: z = "lips"
        elif ax < 0.012 and lm["chin_bottom"][2] + 0.004 < c.z < lm["lower_lip"][2] - 0.008: z = "chin"
        if z is None: continue
        if orm is not None:
            hh, ww = orm.shape[:2]
            zones[z].append(float(orm[min(hh - 1, int(v * hh)), min(ww - 1, int(u * ww)), 1]))
    res["rough_median"] = {k: (round(float(np.median(v)), 3) if v else None) for k, v in zones.items()}
    res["rough_n"] = {k: len(v) for k, v in zones.items()}
    if nrm is not None:
        n = nrm[..., :3] * 2 - 1
        tilt = np.degrees(np.arccos(np.clip(n[..., 2], -1, 1)))
        res["normal_tilt_mean_deg"] = round(float(tilt[tilt > 0.01].mean()), 2) if (tilt > 0.01).any() else 0.0
    # 附件露出：eye occlusion／tearline 每個頂點，正前方射線（只打皮膚）有沒有先打到皮膚 → 被擋住＝藏在眼皮後（好）；
    # 在眼裂外（眼皮範圍）卻沒被擋＝穿出眼皮（壞）
    import face_r10
    inb = face_r10._inbody(body) if "body" in body.vertex_groups else [True] * len(me.vertices)   # 綁骨之後沒有 body 群組
    tb = face_r10._tree(me, inb)
    for nm in ("eyeocc", "tearline"):
        o = bpy.data.objects.get(NAME + "_" + nm)
        if o is None: continue
        P = [o.matrix_world @ v.co for v in o.data.vertices]
        poke = 0; vis = 0; outside = 0
        for sx, sg in (("r", 1), ("l", -1)):
            ee = list(body["r09_eye_" + sx]); a0, a1 = ee[5], ee[6]
            top = np.array(body["r09_top_" + sx]).reshape(-1, 2); bot = np.array(body["r09_bot_" + sx]).reshape(-1, 2)
            for q in P:
                if q.x * sg <= 0: continue
                ax = abs(q.x)
                inside_fis = a0 <= ax <= a1 and np.interp(ax, bot[:, 0], bot[:, 1]) <= q.z <= np.interp(ax, top[:, 0], top[:, 1])
                h = tb.ray_cast(Vector((q.x, q.y + 0.3, q.z)), Vector((0, -1, 0)))
                hidden = h[0] is not None and h[0].y > q.y + 0.00002
                if not inside_fis:
                    outside += 1
                    if not hidden: poke += 1
                elif not hidden: vis += 1
        res[nm] = dict(verts=len(P), outside_fissure=outside, poke_through=poke, visible_in_fissure=vis,
                       tris=sum(len(p.vertices) - 2 for p in o.data.polygons))
    json.dump(res, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log("s6 貼圖檢查：粗糙度中位 %s（面數 %s）、法線平均傾角 %s°；%s" % (res["rough_median"], res["rough_n"], res.get("normal_tilt_mean_deg"),
        {k: res[k] for k in ("eyeocc", "tearline") if k in res}))
    return res


if __name__ == "__main__":
    sys.path.insert(0, SRC)
    sys.stdout.reconfigure(encoding="utf-8")
    os.environ.setdefault("CHAR", "01")
    from common import load_cfg
    CFG = load_cfg()
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    cmd = argv[0] if argv else "hair"
    outp = argv[1] if len(argv) > 1 else os.path.join(CHARS, "face_sketch", "s6", cmd + "_check.json")
    if not os.path.isabs(outp): outp = os.path.join(CHARS, outp)
    os.makedirs(os.path.dirname(outp), exist_ok=True)
    if cmd == "hair": hair_check(CFG, outp)
    elif cmd == "tex": tex_check(CFG, outp)
    print("DONE", outp)
