# 打草稿（FACE_MODE=sketch）共用模組：包覆晶格＋頭部外輪廓量測
#   apply_lattice(basemesh, parts, CFG)  build_body 用：照 face_sketch/lattice_s2.json 建晶格、套到身體／眼睛／眉毛／睫毛／頭髮／代理網格後刪掉晶格
#   make_lattice(box, res, offsets)      建晶格物件（offsets：每個控制點的位移，公尺，世界座標）
#   measure(V, ...)                      從身體頂點量頭部外輪廓（face_sketch_fit.py、face_sketch_eval.py 共用）
# 座標：Blender 世界座標，+X 角色右、+Y 臉朝前、+Z 上、公尺。
import bpy, os, json, math
import numpy as np

SRC = os.path.dirname(os.path.abspath(__file__))
CHARS = os.path.dirname(SRC)
SK = os.path.join(CHARS, os.environ.get("SKETCH_DIR") or "face_sketch")  # 主角新臉：SKETCH_DIR=face_sketch/hero_new


def lattice_index(u, v, w, res):
    return u + v * res[0] + w * res[0] * res[1]


def make_lattice(box, res, offsets=None, name="SketchLattice"):
    """box＝(中心 xyz, 尺寸 xyz)；res＝(U, V, W) 控制點數；offsets＝[(dx,dy,dz)…] 世界座標公尺"""
    c, s = box
    ld = bpy.data.lattices.new(name)
    ld.points_u, ld.points_v, ld.points_w = res
    for a in ("interpolation_type_u", "interpolation_type_v", "interpolation_type_w"):
        setattr(ld, a, "KEY_BSPLINE")
    ld.use_outside = False
    ob = bpy.data.objects.new(name, ld)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = c
    ob.scale = s
    if offsets is not None:
        set_offsets(ob, offsets)
    return ob


def set_offsets(ob, offsets):
    s = ob.scale
    for p, d in zip(ob.data.points, offsets):
        p.co_deform = (p.co[0] + d[0] / s[0], p.co[1] + d[1] / s[1], p.co[2] + d[2] / s[2])
    ob.data.update_tag(); ob.update_tag()


def fade_group(obj, chin_z, fade):
    """下巴以下淡出（脖子、肩膀不動）：z < chin−fade[0] 權重 0，z > chin−fade[1] 權重 1"""
    g = obj.vertex_groups.get("sketch_fade") or obj.vertex_groups.new(name="sketch_fade")
    z0, z1 = chin_z - fade[0], chin_z - fade[1]
    for v in obj.data.vertices:
        t = min(1.0, max(0.0, (v.co.z - z0) / (z1 - z0)))
        g.add([v.index], t * t * (3 - 2 * t), "REPLACE")
    return g.name


def deform_with(obj, lat, group=None):
    """只用晶格變形（暫時關掉其他修改器），把結果寫回網格（形狀鍵已烘掉）"""
    saved = [(m, m.show_viewport) for m in obj.modifiers]
    for m, _ in saved:
        m.show_viewport = False
    md = obj.modifiers.new("SketchLat", "LATTICE")
    md.object = lat
    if group:
        md.vertex_group = group
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    ev.to_mesh_clear()
    obj.modifiers.remove(md)
    for m, sv in saved:
        m.show_viewport = sv
    if len(co) == len(obj.data.vertices) * 3:
        obj.data.vertices.foreach_set("co", co)
        obj.data.update()
    else:
        print("!! 晶格變形頂點數不合", obj.name)


def eval_lattice(obj, lat, group=None):
    """只用晶格變形後的頂點座標（不寫回）"""
    saved = [(m, m.show_viewport) for m in obj.modifiers]
    for m, _ in saved:
        m.show_viewport = False
    md = obj.modifiers.new("SketchLat", "LATTICE"); md.object = lat
    if group: md.vertex_group = group
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg); me = ev.to_mesh()
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co); ev.to_mesh_clear()
    obj.modifiers.remove(md)
    for m, sv in saved:
        m.show_viewport = sv
    return co.reshape(-1, 3)


def load_fit(cfg):
    p = os.path.join(CHARS, cfg["sketch_lattice"]["file"])
    if not os.path.isfile(p):
        return None
    return json.load(open(p, encoding="utf-8"))


def apply_lattice(basemesh, parts, cfg):
    fit = load_fit(cfg)
    if not fit:
        print("晶格：沒有 lattice_s2.json → 中性素臉（不變形）")
        return
    if fit.get("type") == "cage":
        apply_cage(basemesh, parts, fit)
        if cfg["sketch_lattice"].get("ears"):
            apply_ears(basemesh, parts, cfg)
        return
    lat = make_lattice((fit["box_center"], fit["box_size"]), fit["res"], fit["offsets"])
    bpy.context.view_layer.update()
    n = 0
    for o in [basemesh] + [p for p in parts.values() if p]:
        g = fade_group(o, fit["chin_z"], fit["neck_fade"]) if o is basemesh or o.name.endswith("_proxy") else None
        deform_with(o, lat, g)
        n += 1
    mx = max(math.sqrt(dx * dx + dy * dy + dz * dz) for dx, dy, dz in fit["offsets"])
    bpy.data.objects.remove(lat)
    print("晶格：%d×%d×%d＝%d 個控制點，套用 %d 個物件，最大位移 %.1f mm" % (*fit["res"], len(fit["offsets"]), n, mx * 1000))


# ---------------- 控制網格（cage）＋ Mesh Deform ----------------
# 晶格（規則格子）在 60 點以內太粗：下巴、下顎角、顴骨跟眼睛在 x、z 方向都擠在同一格裡，收下顎會把眼睛一起拉 → 改用控制網格：
# 7 圈 × 8 點（環繞頭部，圈的高度放在需要控制的位置：脖子、下巴、下顎角、顴骨、眉、額頭、頭頂）＋ 頂、底各 1 點 ＝ 58 點。
CAGE_ANG = [0, 40, 90, 140, 180, -140, -90, -40]       # 從臉正前方（+Y）往角色右（+X）轉的角度


def build_cage(rings, pts_list, off, cap_top, cap_bot):
    """rings：[(z, 中心 y)…]；pts_list：用來算包覆半徑的點 (N,3)；off：外推距離。回傳 verts、faces（四邊形＋頂底三角扇）"""
    P = pts_list
    verts = []
    n = len(CAGE_ANG)
    for i, (z, yc) in enumerate(rings):
        zlo = rings[i - 1][0] if i > 0 else z - 0.03
        zhi = rings[i + 1][0] if i + 1 < len(rings) else z + 0.03
        band = P[(P[:, 2] > zlo) & (P[:, 2] < zhi)]
        for a in CAGE_ANG:
            best = 0.0
            for da in (-22.5, -11, 0, 11, 22.5):
                t = math.radians(a + da)
                d = np.array([math.sin(t), math.cos(t)])
                best = max(best, float(((band[:, 0:2] - np.array([0.0, yc])) @ d).max()))
            r = best / math.cos(math.radians(22.5)) + off
            t = math.radians(a)
            verts.append([r * math.sin(t), yc + r * math.cos(t), z])
    faces = []
    for i in range(len(rings) - 1):
        for j in range(n):
            a, b = i * n + j, i * n + (j + 1) % n
            faces.append([a, b, b + n, a + n])
    top = len(verts); verts.append(list(cap_top))
    bot = len(verts); verts.append(list(cap_bot))
    last = (len(rings) - 1) * n
    for j in range(n):
        faces.append([last + j, last + (j + 1) % n, top])
        faces.append([(j + 1) % n, j, bot])
    return verts, faces


def cage_object(verts, faces, name="SketchCage"):
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(v) for v in verts], [], faces); me.update()
    me.validate()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    # 法線朝外
    import bmesh
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free()
    return ob


def bind_cage(obj, cage, group=None, precision=5):
    """Mesh Deform 綁定（其他修改器暫時關掉）。回傳修改器"""
    for m in obj.modifiers:
        if m.type != "MESH_DEFORM":
            m.show_viewport = False
    md = obj.modifiers.new("SketchMD", "MESH_DEFORM"); md.object = cage; md.precision = precision
    if group: md.vertex_group = group
    with bpy.context.temp_override(object=obj, active_object=obj):
        bpy.ops.object.meshdeform_bind(modifier=md.name)
    bpy.context.evaluated_depsgraph_get().update()
    return md


def eval_obj(obj):
    dg = bpy.context.evaluated_depsgraph_get(); dg.update()
    ev = obj.evaluated_get(dg); me = ev.to_mesh()
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co); ev.to_mesh_clear()
    return co.reshape(-1, 3)


def set_cage(cage, rest, offsets):
    co = (np.array(rest) + np.array(offsets)).ravel()
    cage.data.vertices.foreach_set("co", co); cage.data.update()


def unbind(obj, md, write=True):
    co = eval_obj(obj) if write else None
    obj.modifiers.remove(md)
    for m in obj.modifiers:
        m.show_viewport = True
    if write:
        obj.data.vertices.foreach_set("co", co.ravel()); obj.data.update()


def apply_cage(basemesh, parts, fit):
    cage = cage_object(fit["cage_rest"], fit["cage_faces"])
    objs = [basemesh] + [p for p in parts.values() if p]
    mds = []
    for o in objs:
        g = fade_group(o, fit["chin_z"], fit["neck_fade"]) if o is basemesh or o.name.endswith("_proxy") else None
        mds.append((o, bind_cage(o, cage, g, fit.get("precision", 5))))
    set_cage(cage, fit["cage_rest"], fit["offsets"])
    for o, md in mds:
        unbind(o, md)
    mx = max(math.sqrt(dx * dx + dy * dy + dz * dz) for dx, dy, dz in fit["offsets"])
    bpy.data.objects.remove(cage)
    print("控制網格：%d 個控制點（%d 圈 × %d ＋ 頂底），套用 %d 個物件，最大位移 %.1f mm"
          % (len(fit["offsets"]), fit["rings"], len(CAGE_ANG), len(objs), mx * 1000))


# ---------------- 校準 2a：耳朵（第 2 步外形的一部分；控制網格之後）----------------
# 耳長照輔助線（63）、往後貼頭（外突 → 目標，H4）、耳輪上緣修圓（H10）、位置（上下緣、前緣）照輔助線。
# 耳朵本身整塊照下面的變換，周圍皮膚 fall mm 內調和內插、只沿頭皮滑（同第 4 步耳朵，face_sketch_features.apply_group）。
def _rz(a):
    c, s = math.cos(a), math.sin(a); return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def _ry(a):
    c, s = math.cos(a), math.sin(a); return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def ear_xf(P, ev, sg, EA, Se, yaw_deg, fold_deg):
    """回傳 X → X' 的函式（只對耳朵 ev 有意義）。sg＝+1 角色右耳。
    1) 以耳根前下角為樞紐等比縮放到耳長；2) 繞耳根前緣的垂直軸往後貼（yaw）；3) 上半部繞耳根水平軸往內折（fold，越上越多）；
    4) 側面上緣修圓：上緣 round_h 比例以上的點，壓到圓弧以下（軟上限）；5) 再等比縮放回耳長、平移到上下緣、前緣"""
    Q = P[ev]
    top, bot, front, root = Q[:, 2].max(), Q[:, 2].min(), Q[:, 1].max(), np.abs(Q[:, 0]).min()
    c = np.array([sg * root, front, bot])
    s1 = Se["len"] / (top - bot)
    Ryaw = _rz(-sg * math.radians(yaw_deg))
    fold = math.radians(fold_deg)
    rh = EA.get("round_h", 0.35); soft = EA.get("round_soft", 2.0) / 1000

    def stage(X):
        X = np.asarray(X, float)
        Y = c + s1 * (X - c) @ Ryaw.T
        # 上半部往內折：繞 (x=耳根, z=耳中間) 的 y 軸
        zm = bot + 0.5 * Se["len"]
        t = np.clip((Y[:, 2] - zm) / (0.5 * Se["len"]), 0, 1); a = -sg * fold * t * t * (3 - 2 * t)
        dx, dz = Y[:, 0] - c[0], Y[:, 2] - zm
        Y[:, 0] = c[0] + np.cos(a) * dx + np.sin(a) * dz
        Y[:, 2] = zm - np.sin(a) * dx + np.cos(a) * dz
        return Y

    Y = stage(Q)
    # 側面圓弧（耳輪上緣）：上緣 rh×耳長 的帶，y 範圍的中點為圓心 y，半徑＝帶寬一半，頂點＝目前最高點
    zt = Y[:, 2].max(); band = Y[:, 2] > zt - rh * Se["len"]
    yb, yf = Y[band, 1].min(), Y[band, 1].max(); yc = (yb + yf) / 2; r = max((yf - yb) / 2, 0.004)
    zc = zt - r * EA.get("round_k", 1.0)

    def clamp(Y):
        Y = Y.copy()
        za = zc + np.sqrt(np.clip(r * r - (Y[:, 1] - yc) ** 2, 0, None)) * EA.get("round_k", 1.0)
        lim = za - soft
        m = Y[:, 2] > lim
        Y[m, 2] = lim[m] + soft * np.tanh((Y[m, 2] - lim[m]) / soft)
        return Y

    Yc = clamp(Y)
    s2 = Se["len"] / (Yc[:, 2].max() - Yc[:, 2].min())
    piv = np.array([Yc[:, 0][np.argmax(Yc[:, 1])], Yc[:, 1].max(), Yc[:, 2].min()])
    Yf = piv + s2 * (Yc - piv)
    shift = np.array([0.0, Se["front"] - Yf[:, 1].max(), Se["bot"] - Yf[:, 2].min()])

    def f(X):
        X = np.asarray(X, float)
        return piv + s2 * (clamp(stage(X)) - piv) + shift
    info = dict(s1=s1, s2=s2, r=r, yc=yc, top0=top, bot0=bot, len0=top - bot)
    return f, info


def ear_protrusion(P, ev, skin_idx, sg):
    """H4 同法（頂點近似）：每 2 mm 高度 耳朵最外 − 同高度頭側皮膚最外（耳朵 y 平均 ±30 mm）"""
    Q = P[ev]; S = P[skin_idx]; ym = Q[:, 1].mean(); out = []
    S = S[(np.abs(S[:, 1] - ym) < 0.030) & (S[:, 0] * sg > 0)]
    for z in np.arange(Q[:, 2].min() + 0.002, Q[:, 2].max() - 0.001, 0.002):
        q = Q[np.abs(Q[:, 2] - z) < 0.002]; k = S[np.abs(S[:, 2] - z) < 0.002]
        if len(q) and len(k): out.append((sg * q[:, 0]).max() - (sg * k[:, 0]).max())
    return max(out) if out else float("nan")


def apply_ears(basemesh, parts, cfg):
    import face_sketch_features as ff
    from face_sketch_planes import load_guides
    G = load_guides(); Se = G["side"]["ear"]
    EA = cfg["sketch_lattice"]["ears"]
    ctx = dict(body=ff.Body(basemesh), objs=ff._objs(basemesh, parts), slide=True)
    bm = body_mask(basemesh); em = ear_mask(basemesh)
    skin_idx = np.where(bm & ~em)[0]
    lines = []
    for sg, sd in ((1, "R"), (-1, "L")):
        P = ctx["body"].co()
        ev = ff._mat_verts(basemesh, "ears"); ev = ev[P[ev, 0] * sg > 0]
        p0 = ear_protrusion(P, ev, skin_idx, sg)
        tgt = EA.get("protrusion", Se.get("protrusion_target", 9.0)) / 1000
        fold = EA.get("fold", 0.0)
        yaw = EA.get("yaw")
        if yaw is None:          # 自動：最小的 yaw 讓外突 ≤ 目標（0.5° 一格，最多 yaw_max）
            for yaw in np.arange(0.0, EA.get("yaw_max", 25.0) + 1e-9, 0.5):
                f, info = ear_xf(P, ev, sg, EA, Se, yaw, fold)
                P2 = P.copy(); P2[ev] = f(P[ev])
                if ear_protrusion(P2, ev, skin_idx, sg) <= tgt: break
        f, info = ear_xf(P, ev, sg, EA, Se, yaw, fold)
        sup = ff.ear_support(P, ev, EA.get("fall", 12.0) / 1000)
        core = np.zeros(len(P), bool); core[ev] = True
        ff.apply_group(ctx, f, "耳" + sd, sup, core, slide="force", log=lines.append)
        P = ctx["body"].co(); p1 = ear_protrusion(P, ev, skin_idx, sg)
        Q = P[ev]
        lines.append("耳 %s：長 %.1f → %.1f mm（×%.3f、修圓後 ×%.3f）、往後貼 %.1f°、上半部往內折 %.1f°、外突（頂點近似）%.1f → %.1f mm、上緣圓弧半徑 %.1f mm；上 %.1f 下 %.1f 前 %.1f"
                     % (sd, info["len0"] * 1000, np.ptp(Q[:, 2]) * 1000, info["s1"], info["s2"], yaw, fold, p0 * 1000, p1 * 1000, info["r"] * 1000,
                        Q[:, 2].max() * 1000, Q[:, 2].min() * 1000, Q[:, 1].max() * 1000))
    print("== 耳朵（第 2 步，校準 2a）")
    for l in lines:
        print("  " + l)


# ---------------- 量測 ----------------
def body_verts(basemesh):
    """身體群組（不含眼睛輔助、牙齒、舌頭等 MPFB helper）的頂點座標 (N,3)"""
    me = basemesh.data
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    gi = basemesh.vertex_groups["body"].index if "body" in basemesh.vertex_groups else None
    if gi is None:
        return co
    mask = np.array([any(g.group == gi and g.weight > 0.5 for g in v.groups) for v in me.vertices])
    return co[mask]


def obj_co(o):
    co = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)


def ear_mask(basemesh):
    me = basemesh.data
    em = {i for i, m in enumerate(me.materials) if m and m.name.lower().endswith("ears")}
    m = np.zeros(len(me.vertices), bool)
    for p in me.polygons:
        if p.material_index in em:
            m[list(p.vertices)] = True
    return m


def body_mask(basemesh):
    me = basemesh.data
    if "body" not in basemesh.vertex_groups:
        return np.ones(len(me.vertices), bool)
    gi = basemesh.vertex_groups["body"].index
    return np.array([any(g.group == gi and g.weight > 0.5 for g in v.groups) for v in me.vertices])


def bvh_sets(basemesh):
    """BVH：身體（不含耳朵）、耳朵、全部（含耳朵）"""
    from mathutils.bvhtree import BVHTree
    me = basemesh.data
    bm = body_mask(basemesh)
    em = {i for i, m in enumerate(me.materials) if m and m.name.lower().endswith("ears")}
    V = [v.co.copy() for v in me.vertices]
    fa, fe = [], []
    for p in me.polygons:
        vs = list(p.vertices)
        if not all(bm[i] for i in vs): continue
        (fe if p.material_index in em else fa).append(vs)
    return BVHTree.FromPolygons(V, fa), BVHTree.FromPolygons(V, fe), BVHTree.FromPolygons(V, fa + fe)


def ray_max(T, origin, d, far=2.0):
    from mathutils import Vector
    h = T.ray_cast(Vector(origin), Vector(d), far)
    return None if h[0] is None else h[0]


def prof(T, z, side="front", x=0.0):
    """中線側面輪廓：x 平面上、高度 z，最前（front）／最後（back）的 y"""
    if side == "front":
        h = ray_max(T, (x, 1.0, z), (0, -1, 0))
    else:
        h = ray_max(T, (x, -1.0, z), (0, 1, 0))
    return float("nan") if h is None else float(h.y)


def half_w(T, z, y0, y1, step=0.001):
    """正面剪影半寬：y 在 [y0,y1] 每 step 從兩側射線，最外面的 x（角色右 +X、角色左）"""
    r = l = float("nan")
    for y in np.arange(y0, y1 + 1e-9, step):
        h = ray_max(T, (1.0, y, z), (-1, 0, 0))
        if h is not None and h.x > 0: r = h.x if r != r else max(r, h.x)
        h = ray_max(T, (-1.0, y, z), (1, 0, 0))
        if h is not None and h.x < 0: l = -h.x if l != l else max(l, -h.x)
    return r, l


def low_z(T, x, y, z_top):
    """往下打：(x,y) 從 z_top 往下第一個面的 z"""
    h = ray_max(T, (x, y, z_top), (0, 0, -1))
    return float("nan") if h is None else float(h.z)


def measure(basemesh, eyes, hair=None, lm=None):
    """頭部外輪廓與基準點（公尺，Blender 世界座標）。lm＝cfg 的 face_landmarks（頂點編號）"""
    C_all = obj_co(basemesh)
    em = ear_mask(basemesh); bm = body_mask(basemesh)
    E = C_all[em & bm]
    Tn, Te, Ta = bvh_sets(basemesh)
    # 瞳孔：眼球前半球擬合球心的 x、z＋眼球最前 y（face_r10.eye_fit，第 4 步特徵點同法）。
    # 5b 以前用「眼球所有頂點平均」：5a 重做球面、接上淚阜之後偏內偏下（瞳距 59.86、實際 62.05），已改（MEASURES X1）。
    import face_r10
    CR, _, yR = face_r10.eye_fit(eyes, 1); CL, _, yL = face_r10.eye_fit(eyes, -1)
    pr = np.array([CR.x, yR, CR.z]); pl = np.array([CL.x, yL, CL.z])
    out = {"pupil_R": pr.tolist(), "pupil_L": pl.tolist()}
    ez = float((pr[2] + pl[2]) / 2); out["eye_z"] = ez; out["ipd"] = float(pr[0] - pl[0])
    out["vertex_z"] = low_z(Tn, 0.0, (pr[1] + 0.0) - 0.09, 2.5)
    # 頭頂：中線往下打，找最高
    best = -9
    for y in np.arange(-0.12, 0.10, 0.002):
        z = low_z(Tn, 0.0, y, 2.5)
        if z == z and z > best: best = z; by = y
    out["vertex_z"] = float(best); out["vertex_y"] = float(by)
    zs = np.arange(ez - 0.17, best + 0.0002, 0.0005)
    fr = np.array([prof(Tn, z, "front") for z in zs]); bk = np.array([prof(Tn, z, "back") for z in zs])
    out["_prof"] = dict(z=zs.tolist(), front=fr.tolist(), back=bk.tolist())
    def pick(z0, z1, arr, fn):
        k = (zs >= z0) & (zs <= z1) & ~np.isnan(arr)
        idx = np.where(k)[0]
        i = idx[fn(arr[idx])]
        return [0.0, float(arr[i]), float(zs[i])]
    out["prn"] = pick(ez - 0.050, ez - 0.012, fr, np.argmax)
    out["n"] = pick(ez - 0.006, ez + 0.014, fr, np.argmin)
    out["g"] = pick(out["n"][2] + 0.004, out["n"][2] + 0.030, fr, np.argmax)
    out["sn"] = pick(out["prn"][2] - 0.025, out["prn"][2] - 0.006, fr, np.argmin)
    out["ls"] = pick(out["sn"][2] - 0.022, out["sn"][2] - 0.004, fr, np.argmax)
    out["li"] = pick(out["sn"][2] - 0.040, out["ls"][2] - 0.006, fr, np.argmax)
    # 下巴底（Me）：中線前輪廓從下唇往下，第一個比下唇往後退 28 mm 以上的高度（下巴底轉進脖子）
    li_y = out["li"][1]
    k = np.where((zs < out["li"][2] - 0.010) & (zs > out["li"][2] - 0.090) & ~np.isnan(fr))[0][::-1]
    me_i = next((i for i in k if fr[i] < li_y - 0.028), k[-1])
    out["me"] = [0.0, float(fr[me_i]), float(zs[me_i])]
    # 下巴最前（Pg）：下巴底上 10 mm 的中線前輪廓；頦唇溝（sl）：Pg 到下唇之間最凹
    pz = out["me"][2] + 0.010
    out["pg"] = [0.0, float(np.interp(pz, zs, np.nan_to_num(fr))), float(pz)]
    out["sl"] = pick(pz + 0.002, out["li"][2] - 0.003, fr, np.argmin)
    out["op"] = pick(ez - 0.03, out["vertex_z"] - 0.01, bk, np.argmin)
    out["head_len"] = out["g"][1] - out["op"][1]
    out["ear"] = dict(top=float(E[:, 2].max()), bot=float(E[:, 2].min()), front=float(E[:, 1].max()), back=float(E[:, 1].min()),
                      out=float(np.abs(E[:, 0]).max()))
    # 頭寬（耳朵以上，不含耳朵，所有 y）
    yb, yf = out["op"][1] - 0.01, out["g"][1] + 0.01
    best = (0, 0)
    for z in np.arange(out["ear"]["top"] + 0.008, out["vertex_z"] - 0.02, 0.002):
        r, l = half_w(Tn, z, yb, yf, 0.002)
        if (r + l) / 2 > best[1]: best = (z, (r + l) / 2)
    out["eu"] = dict(z=float(best[0]), w=float(2 * best[1]))
    # 臉的正面剪影半寬（耳朵前面的部分；不含耳朵）：下巴底到眼上 30 mm，每 1 mm
    zz = np.arange(out["me"][2] + 0.0005, ez + 0.030, 0.001)
    fw = []
    for z in zz:
        r, l, _, _ = front_outline(Tn, z, 0.0 if z < out["sl"][2] else 0.030)
        fw.append((r, l))
    fw = np.array(fw)
    out["_front_half"] = dict(z=zz.tolist(), r=fw[:, 0].tolist(), l=fw[:, 1].tolist())
    fm = fw.mean(1)
    k = (zz > ez - 0.045) & (zz < ez + 0.005)
    i = int(np.nanargmax(np.where(k, fm, -9))); out["zy"] = dict(z=float(zz[i]), w=float(2 * fm[i]))
    if lm:
        go = [C_all[lm["gonion_R"]], C_all[lm["gonion_L"]]]
        out["go_lm"] = [g.tolist() for g in go]
        out["go"] = dict(z=float((go[0][2] + go[1][2]) / 2), y=float((go[0][1] + go[1][1]) / 2), w=float(go[0][0] - go[1][0]))
        out["stomion_z"] = float(C_all[lm["mouth_center"]][2])
        out["mouth_w"] = float(C_all[lm["mouth_R"]][0] - C_all[lm["mouth_L"]][0])
        out["ear_bot_lm"] = [C_all[lm["ear_bot_R"]].tolist(), C_all[lm["ear_bot_L"]].tolist()]
    if hair is not None:
        H = obj_co(hair)
        hm = H[(np.abs(H[:, 0]) < 0.006) & (H[:, 1] > out["n"][1] - 0.04)]
        out["tr"] = float(hm[:, 2].min()) if len(hm) else float("nan")
    return out


def outline_scan(T, fixed, a0, a1, axis, step=0.0005, jump=0.006):
    """看得到的輪廓（剪影＋遮擋邊）：沿 axis 方向從 a0 往 a1 掃，射線方向固定（fixed＝(起點函式, 方向)），
    深度突然變淺超過 jump（或打不到）的前一點就是輪廓。回傳 (位置 a, 命中點, 三角形 index)"""
    orig_fn, d = fixed
    prev = None
    for a in np.arange(a0, a1 + (step if a1 > a0 else -step) * 0.5, step if a1 > a0 else -step):
        h = T.ray_cast(orig_fn(a), d, 3.0)
        if h[0] is None:
            return prev
        depth = (h[0] - orig_fn(a)).length
        if prev is not None and depth - prev[3] > jump:
            return prev
        prev = (float(a), h[0].copy(), h[2], depth)
    return prev


def front_outline(T, z, x_start=0.0):
    """正面看到的臉輪廓半寬（角色右、左）：從 x_start 往外掃，正前方射線"""
    from mathutils import Vector
    D = Vector((0, -1, 0))
    r = outline_scan(T, (lambda a: Vector((a, 1.0, z)), D), x_start, 0.12, "x")
    l = outline_scan(T, (lambda a: Vector((-a, 1.0, z)), D), x_start, 0.12, "x")
    return (r[0] if r else float("nan")), (l[0] if l else float("nan")), r, l


def side_jaw(T, y, z_start, z_end, x_side=1):
    """側面（角色右，從 +X 看）下顎下緣：在 y 這條直線上從 z_start 往下掃到 z_end，遮擋邊"""
    from mathutils import Vector
    D = Vector((-x_side, 0, 0))
    h = outline_scan(T, (lambda a: Vector((x_side * 1.0, y, a)), D), z_start, z_end, "z")
    return h


# ---------------- 輔助線誤差（face_sketch_fit／face_sketch_eval 共用） ----------------
def vert_normals(basemesh):
    me = basemesh.data
    n = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("normal", n)
    return n.reshape(-1, 3)


def jaw_border(basemesh, y0, y1, z0, z1, step=0.002, nz_cut=-0.55):
    """側面下顎下緣（灰模上看到的明暗轉折）：每個 y 切片（±1.5 mm）角色右邊的皮膚，從上往下第一個「朝下」（法線 z < nz_cut）的頂點。
    回傳 [(y, z, 頂點編號)]"""
    C = obj_co(basemesh); N = vert_normals(basemesh)
    bm = body_mask(basemesh) & ~ear_mask(basemesh)
    idx = np.where(bm & (C[:, 0] > 0.010) & (C[:, 2] > z0) & (C[:, 2] < z1))[0]
    out = []
    for y in np.arange(y0, y1 + 1e-9, step):
        s = idx[np.abs(C[idx, 1] - y) < 0.0015]
        if len(s) == 0: continue
        s = s[np.argsort(-C[s, 2])]
        for j in s:
            if N[j, 2] < nz_cut:
                out.append((float(y), float(C[j, 2]), int(j))); break
    # 單一頂點的法線很雜（網格 4～5 mm 一格）→ 相鄰 5 個切片取中位數，離中位數 > 4 mm 的點丟掉
    if len(out) >= 5:
        zz = np.array([o[1] for o in out]); keep = []
        for i in range(len(out)):
            med = np.median(zz[max(0, i - 2):i + 3])
            if abs(zz[i] - med) <= 0.004: keep.append(out[i])
        out = keep
    return out


def head_bone_mask(basemesh):
    """頂點的最大骨頭權重是 head（＝臉、頭，不含脖子）。沒有骨架時回傳 None"""
    rig = basemesh.find_armature() or next((m.object for m in basemesh.modifiers if m.type == "ARMATURE" and m.object), None)
    if rig is None:
        return None
    bones = {b.name for b in rig.data.bones if b.use_deform}
    gname = {g.index: g.name for g in basemesh.vertex_groups}
    out = np.zeros(len(basemesh.data.vertices), bool)
    for v in basemesh.data.vertices:
        best = (0.0, None)
        for g in v.groups:
            n = gname[g.group]
            if n in bones and g.weight > best[0]: best = (g.weight, n)
        out[v.index] = best[1] == "head"
    return out


def anthro_points(basemesh, m, C=None, hb=None):
    """人體測量定義的耳珠點、顴弓點（A7）、下顎角點（A8 皮膚剪影轉角）；跟 body_measure.py 同法（公尺）。
    回傳 dict(tragion_R/L, zygion_R/L（座標＋頂點編號）, gonion_R/L, zy_w, go_w)；m＝measure() 的結果（eye_z、pupil_R、me）"""
    C = obj_co(basemesh) if C is None else C
    em = ear_mask(basemesh); bm = body_mask(basemesh)
    em &= bm
    skin = bm & ~em
    ez = m["eye_z"]; me_z = m["me"][2]
    out = {}
    for sg, sd in ((1, "R"), (-1, "L")):
        ei = np.where(em & (C[:, 0] * sg > 0))[0]; E = C[ei]
        z0, z1 = E[:, 2].min(), E[:, 2].max()
        k = (E[:, 2] > z0 + 0.35 * (z1 - z0)) & (E[:, 2] < z0 + 0.65 * (z1 - z0))
        t = E[k][np.argmax(E[k][:, 1])]; out["tragion_" + sd] = t.tolist()
        orb_z = ez - 0.012
        zlo, zhi = min(t[2], orb_z) - 0.008, max(t[2], orb_z) + 0.008
        kk = np.where(skin & (C[:, 0] * sg > 0.03) & (C[:, 2] > zlo) & (C[:, 2] < zhi) & (C[:, 1] > t[1] + 0.010) & (C[:, 1] < m["pupil_R"][1] - 0.005))[0]
        j = kk[np.argmax(C[kk, 0] * sg)]; out["zygion_" + sd] = C[j].tolist(); out["zygion_i_" + sd] = int(j)
        if hb is None:
            hb = head_bone_mask(basemesh)
        headv = (hb if hb is not None else (C[:, 2] > me_z)) & skin
        eb = z0; pts = []
        for z in np.arange(me_z + 0.002, eb, 0.001):
            kk = np.where(headv & (np.abs(C[:, 2] - z) < 0.003) & (C[:, 1] > t[1] - 0.005) & (C[:, 0] * sg > 0))[0]
            if len(kk): j = kk[np.argmax(C[kk, 0] * sg)]; pts.append(j)
        if len(pts) > 3:
            P2 = C[pts]; ax_ = np.abs(P2[:, 0]); zz_ = P2[:, 2]
            chord = ax_[0] + (ax_[-1] - ax_[0]) * (zz_ - zz_[0]) / (zz_[-1] - zz_[0])
            i = int(np.argmax(ax_ - chord)); out["gonion_" + sd] = P2[i].tolist(); out["gonion_i_" + sd] = int(pts[i])
    out["zy_w"] = out["zygion_R"][0] - out["zygion_L"][0]
    if "gonion_R" in out and "gonion_L" in out:
        out["go_w"] = out["gonion_R"][0] - out["gonion_L"][0]
    return out


def crown_profile(basemesh, vertex_z, d_list, y0=-0.2, y1=0.25):
    """頭頂往下 d（m）的正面剪影全寬（不含耳朵；z 平面 × 網格邊的精確剖面，跟 head_check 同法）。回傳 {d_mm: 寬 m}"""
    me = basemesh.data
    C = obj_co(basemesh); em = ear_mask(basemesh); bm = body_mask(basemesh)
    ed = np.empty(len(me.edges) * 2, np.int64); me.edges.foreach_get("vertices", ed); ed = ed.reshape(-1, 2)
    ok = bm[ed[:, 0]] & bm[ed[:, 1]] & ~(em[ed[:, 0]] | em[ed[:, 1]])
    A, B = C[ed[ok, 0]], C[ed[ok, 1]]
    out = {}
    for d in d_list:
        z = vertex_z - d
        k = ((A[:, 2] - z) * (B[:, 2] - z) <= 0) & (A[:, 2] != B[:, 2])
        t = (z - A[k, 2]) / (B[k, 2] - A[k, 2]); q = A[k] + (B[k] - A[k]) * t[:, None]
        q = q[(np.abs(q[:, 0]) < 0.11) & (q[:, 1] > y0) & (q[:, 1] < y1)]
        out[int(round(d * 1000))] = float(q[:, 0].max() - q[:, 0].min()) if len(q) > 2 else float("nan")
    return out


def contour_targets(G):
    """正面輪廓目標（半寬）：z → 目標半寬，顴骨到下巴的折線"""
    pts = G["front"].get("contour_full") or G["front"]["contour"]     # contour_full：校準 2a 加中間點（下顎線外凸，H11）
    def f(z):
        for (za, wa), (zb, wb) in zip(pts[:-1], pts[1:]):
            if zb <= z <= za:
                t = (z - za) / (zb - za); return wa + (wb - wa) * t
        return None
    return f


def guide_errors(basemesh, eyes, G, lm=None):
    """每條輔助線：模型 − 目標（mm）。外輪廓（要 ≤ 1.5 mm）跟五官參考線分開"""
    m = measure(basemesh, eyes, None, lm)
    Tn, Te, Ta = bvh_sets(basemesh)
    F, S = G["front"], G["side"]
    yf0, yf1 = m["ear"]["front"] - 0.004, m["prn"][1]
    E = {}
    E["頭頂"] = (m["vertex_z"] - F["lines"]["vertex"]["z"]) * 1000
    E["下巴底"] = (m["me"][2] - F["lines"]["chin"]["z"]) * 1000
    st = F["lines"]["mouth"]["z"] - 0.015
    def hw(z):
        r, l, _, _ = front_outline(Tn, z, 0.0 if z < st else 0.030); return r, l
    for k, nm in (("zy", "臉寬（顴骨）"), ("go", "下顎寬"), ("chin", "下巴寬")):
        r, l = hw(F["widths"][k]["z"])
        E[nm] = ((r + l) - F["widths"][k]["w"]) * 1000
        E[nm + "_左右差"] = (r - l) * 1000
    # 輪廓：顴骨 → 下顎角 → 下巴，每 3 mm
    ft = contour_targets(G)
    pts = F["contour"]; dev = []
    OL = []
    for z in np.arange(pts[2][0], pts[0][0] + 1e-9, 0.003):
        r, l = hw(z); t = ft(z)
        dev.append(((r + l) / 2 - t) * 1000); OL.append((float(z), float(r), float(l)))
    E["輪廓（顴骨→下顎→下巴）最大"] = float(max(dev, key=abs)); E["輪廓_平均絕對"] = float(np.mean(np.abs(dev)))
    # 顴骨以上到眼上 10 mm 不超出臉寬線
    over = []
    for z in np.arange(pts[0][0], m["eye_z"] + 1e-9, 0.003):
        r, l = hw(z); over.append(((r + l) / 2 - F["widths"]["zy"]["w"] / 2) * 1000)
    E["顴骨到眼線超出臉寬線"] = float(max(over))
    E["頭寬"] = (m["eu"]["w"] - F["widths"]["head"]["w"]) * 1000
    # 側面
    E["後腦"] = (m["op"][1] - S["back"]["y"]) * 1000
    fh = S["forehead"]; dev = []
    for z in np.arange(fh["p0"][1] + 0.008, fh["z1"] + 1e-9, 0.003):
        y = prof(Tn, z, "front")
        dev.append((y - (fh["p0"][0] - (z - fh["p0"][1]) * math.tan(math.radians(fh["deg"])))) * 1000)
    E["額頭斜度 最大"] = float(max(dev, key=abs)); E["額頭_平均"] = float(np.mean(dev))
    E["下巴前後（Pg）"] = (m["pg"][1] - S["pg"]["y"]) * 1000
    me, go = S["me"], S["go"]
    jb = jaw_border(basemesh, go["y"] + 0.004, me["y"] - 0.008, me["z"] - 0.015, go["z"] + 0.030)
    def jl(y): return me["z"] + (y - me["y"]) * (go["z"] - me["z"]) / (go["y"] - me["y"])
    dev = [(z - jl(y)) * 1000 for y, z, _ in jb]
    E["下顎線 最大"] = float(max(dev, key=abs)) if dev else float("nan"); E["下顎線_平均"] = float(np.mean(dev)) if dev else float("nan")
    E["_jaw"] = jb
    E["_outline"] = OL
    # 校準 2a：人體測量定義（顴弓點、下顎角點）與頭型（輔助線有 widths.*.w_anthro、head 才量）
    if "w_anthro" in F["widths"].get("zy", {}):
        ap = anthro_points(basemesh, m)
        E["雙顴寬 zy（人體測量 A7）"] = (ap["zy_w"] - F["widths"]["zy"]["w_anthro"]) * 1000
        if "go_w" in ap:
            E["下顎寬 go（皮膚剪影 A8）"] = (ap["go_w"] - F["widths"]["go"]["w_anthro"]) * 1000
        E["_anthro"] = ap
    if "head" in G:
        H = G["head"]
        E["頭長（g→op）"] = (m["head_len"] - H["length"]) * 1000
        cm = dict((int(d), w / 1000) for d, w in H["crown_mm"])
        ds = [d for d in cm if d >= 10 and d % 10 == 0]
        cp_ = crown_profile(basemesh, m["vertex_z"], [d / 1000 for d in ds])
        dev = {d: (cp_[d] - cm[d]) * 1000 for d in ds if cp_[d] == cp_[d]}
        E["頭頂剪影 最大"] = float(max(dev.values(), key=abs)) if dev else float("nan")
        E["_crown"] = {d: round(cp_[d] * 1000, 2) for d in ds}
    # 五官參考（這一步不動五官，只量）
    R = {}
    R["眼線"] = (m["eye_z"] - F["lines"]["eye"]["z"]) * 1000
    R["鼻底線"] = (m["sn"][2] - F["lines"]["sn"]["z"]) * 1000
    R["嘴線"] = (m["stomion_z"] - F["lines"]["mouth"]["z"]) * 1000 if "stomion_z" in m else float("nan")
    R["鼻根（目標瞳孔上 2.5）"] = (m["n"][2] - F["lines"]["nasion"]["z"]) * 1000
    R["耳上緣（眉線）"] = (m["ear"]["top"] - S["ear"]["top"]) * 1000
    R["耳下緣（鼻底線）"] = (m["ear"]["bot"] - S["ear"]["bot"]) * 1000
    R["耳朵前緣"] = (m["ear"]["front"] - S["ear"]["front"]) * 1000
    prn = m["prn"]; pg = m["pg"]
    d = np.array([pg[1] - prn[1], pg[2] - prn[2]]); d /= np.linalg.norm(d); nrm = np.array([d[1], -d[0]])
    if nrm[0] < 0: nrm = -nrm
    R["E-line 上唇（目標 −1）"] = float(np.dot(np.array(m["ls"][1:]) - np.array(prn[1:]), nrm) * 1000)
    R["E-line 下唇（目標 +1）"] = float(np.dot(np.array(m["li"][1:]) - np.array(prn[1:]), nrm) * 1000)
    a = np.array(m["n"][1:]) - np.array(prn[1:]); b = np.array(pg[1:]) - np.array(prn[1:])
    R["側面凸度 n-prn-pg（目標 140°）"] = float(math.degrees(math.acos(np.dot(a, b) / np.linalg.norm(a) / np.linalg.norm(b))))
    R["眼到下巴÷瞳距"] = (m["eye_z"] - m["me"][2]) / m["ipd"]
    R["瞳距 mm"] = m["ipd"] * 1000
    return E, R, m
