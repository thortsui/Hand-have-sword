# 04 麵包店老闆：中年壯碩東亞男性、黑色短亂髮＋落腮短鬍、米白麻布帽（報童帽）、紅色領巾、深棕背心、米白襯衫（袖子捲到前臂）、
#    沾麵粉的米白圍裙（前面口袋、後面綁結）、深棕燈籠褲（膝下收口）、綠色長襪、棕色皮鞋
# 概念圖：assets/concept/characters-v5/04-baker-turnaround.jpg、04-baker-details.jpg
import math
CFG = dict(
    file="04-baker",
    name="baker04",
    macro={"gender": 1.0, "age": 0.66, "muscle": 0.5, "weight": 0.88, "proportions": 0.45,
           "height": 0.35, "cupsize": 0.5, "firmness": 0.5,
           "race": {"asian": 0.9, "caucasian": 0.1, "african": 0.0}},
    height_m=1.68,
    targets={
        "asym/asym-mouth-1-r": 0.1, "asym/asym-brown-1-l": 0.2,
        "stomach/stomach-pregnant-incr": 0.55, "torso/measure-waist-circ-incr": 0.5,
        "torso/torso-scale-depth-incr": 0.25, "torso/torso-vshape-decr": 0.4,
        "head/head-round": 0.4, "head/head-fat-incr": 0.35,
        "cheek/l-cheek-volume-incr": 0.3, "cheek/r-cheek-volume-incr": 0.3,
        "nose/nose-scale-horiz-incr": 0.25, "nose/nose-point-width-incr": 0.2,
        "mouth/mouth-angles-up": 0.45,
        "eyes/l-eye-height2-decr": 0.15, "eyes/r-eye-height2-decr": 0.15,
        "eyebrows/eyebrows-angle-down": 0.2,
    },
    eye_small=0.96, brow_lift=(0.0015, 0.0008, 0.0006),
    skin="skins/middleage_asian_male/middleage_asian_male.mhmat",
    eyes="eyes/low-poly/low-poly.mhclo",
    eyebrows="eyebrows/eyebrow009/eyebrow009.mhclo",
    eyelashes="eyelashes/eyelashes01/eyelashes01.mhclo",
    hair="hair/short02/short02.mhclo",
    hair_cards=[],
    hair_card_push=1.015,
    hair_gen=dict(n=420, seed=8, len=(0.05, 0.09), width=(0.016, 0.026), segs=3,
                  min_z={"front": 1.605, "side": 1.47, "back": 1.43}, root_min_z=1.44, root_max_z=1.64,
                  tilt=18, jitter=20, layers=(0.004, 0.008, 0.012), lift=0.004, taper=0.6, free_dist=0.03),
    hair_tris=4000,
    beard=dict(n=650, seed=4, len=(0.008, 0.022), width=(0.004, 0.007), segs=2, out=0.2,
               zones=[(0.075, -0.058, -0.125), (0.032, -0.052, -0.07)], skip_mouth=(0.024, 0.008), mouth_dz=-0.075, back=0.02),
    rig="game_engine",
    head_z=1.40, head_keep_z=1.40,
    face_z=1.555,
    actions=["idle", "walk", "wave", "talk", "lean_out"],
    walk_frames=27,
    preview_views=["front", "q34", "face", "walk"],
    # 臉
    face_moles=[(0.045, -0.03, 0.0012)],
    face_clean=0.3, face_even=0.15, face_sharpen=0.6, face_pores=0.04,
    face_tone=(1.03, 1.0, 0.97), lip_tint=(0.55, 0.33, 0.30), face_rough=0.5,
    face_beard=dict(strength=0.75, color=(0.06, 0.05, 0.045), top=0.02, bottom=0.135, back=0.11),
    brow_tex=dict(alpha=1.5, color=(0.035, 0.03, 0.028)),
    eye_iris=(0.16, 0.10, 0.06), eye_sclera=0.88,
    hair_color=(0.022, 0.020, 0.022), hair_spec=(0.10, 0.10, 0.10), hair_base_rough=0.72, hair_card_rough=0.55, hair_base_band=0.3,
    hide_bones=["foot_l", "foot_r", "ball_l", "ball_r", "calf_l", "calf_r", "thigh_l", "thigh_r", "pelvis", "spine_01", "spine_02", "spine_03", "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r"],
    rigid={"cap": "head", "buttons": "spine_03", "kerchief": "spine_03", "apron_tie": "pelvis"},
    decimate_tiers=[["shoes", "socks", "pants", "shirt"], ["vest", "apron", "cap", "kerchief", "apron_tie"]],
    materials={
        "M_shirt": dict(color=(0.64, 0.59, 0.50), rough=0.85, normal="weave", nscale=40, nstr=0.7, sheen=0.25, tex="noise", cells=40),
        "M_vest": dict(color=(0.13, 0.08, 0.05), rough=0.92, normal="knit", nscale=30, nstr=0.6, sheen=0.4, sheen_tint=(0.6, 0.5, 0.4), tex="noise", cells=80, seed=12),
        "M_vest_in": dict(color=(0.30, 0.22, 0.15), rough=0.8),
        "M_apron": dict(color=(0.62, 0.57, 0.48), rough=0.9, normal="weave", nscale=35, nstr=0.7, sheen=0.2, paint="paint_apron", on="apron", res=1024),
        "M_kerchief": dict(color=(0.42, 0.08, 0.06), rough=0.9, normal="weave", nscale=30, nstr=0.6, sheen=0.3, tex="noise", cells=30),
        "M_pants": dict(color=(0.14, 0.085, 0.055), rough=0.92, normal="weave", nscale=40, nstr=0.8, sheen=0.3, tex="noise", cells=60),
        "M_socks": dict(color=(0.17, 0.24, 0.11), rough=0.95, normal="knit", nscale=12, nstr=1.0, sheen=0.4, tex="noise", cells=40),
        "M_shoe": dict(color=(0.26, 0.14, 0.075), rough=0.5, normal="leather", nstr=0.7, tex="leather", seed=53),
        "M_cap": dict(color=(0.74, 0.70, 0.60), rough=0.9, normal="weave", nscale=25, nstr=0.8, sheen=0.3, tex="noise", cells=30),
        "M_button": dict(color=(0.20, 0.12, 0.07), rough=0.4),
    },
)


def clothes(G):
    from mathutils import Vector
    zw = G.Z("spine_01"); zn = G.Z("neck_01"); cy = G.H("spine_03").y
    T_ = G.TORSO
    # 1) 襯衫：上身＋上臂（貼身殼）＋前臂（捲到一半，捲邊較厚）
    def shirt_pred(c, ds):
        if not G.majority(ds, T_ | {"upperarm_l", "upperarm_r"}) or c.z < zw - 0.12 or c.z > zn + 0.03:
            return False
        if c.y > cy and abs(c.x) < 0.04 and c.z > zn - 0.03:
            return False
        return True
    shirt = G.shell("baker04_shirt", shirt_pred, 0.008)
    parts = []
    for s in ("l", "r"):
        def lo_r(f, rb):
            if f < 0.30: return rb + 0.014
            if f < 0.42: return rb + 0.024        # 捲起來的袖口
            return rb + 0.016
        parts.append(G.tube("baker04_sleeve_" + s, "lowerarm_" + s, -0.12, 0.42, lo_r, n=14, rings=7))
    # 2) 背心：無袖、前開 V、下緣到腰下
    def vest_pred(c, ds):
        if not G.majority(ds, T_) or c.z < zw - 0.10 or c.z > zn + 0.0:
            return False
        if c.y > cy:
            half = 0.028 + 0.045 * max(0.0, (c.z - (zw - 0.10)) / 0.45)
            if abs(c.x) < half and c.z > zw - 0.11:
                return False
        if abs(c.x) > 0.16 and c.z > zn - 0.10:       # 袖口
            return False
        return True
    vest = G.shell("baker04_vest", vest_pred, 0.02)
    # 3) 燈籠褲（膝下收口）
    zk = G.Z("calf_l")
    def pants_off(co):
        k = max(0.0, 1 - abs(co.z - (zk + 0.03)) / 0.18)
        return 0.014 + 0.028 * k
    pants = G.shell("baker04_pants", lambda c, ds: all(d in {"pelvis", "spine_01", "thigh_l", "thigh_r", "calf_l", "calf_r"} for d in ds) and zk - 0.10 < c.z < zw + 0.02, pants_off)
    # 4) 襪子、鞋
    za = G.Z("foot_l")
    socks = G.shell("baker04_socks", lambda c, ds: G.majority(ds, {"calf_l", "calf_r"}) and za + 0.02 < c.z < zk - 0.06, 0.009)
    shoes = G.shell("baker04_shoes", lambda c, ds: G.majority(ds, G.FEET | {"calf_l", "calf_r"}) and c.z < za + 0.05, 0.012)
    G.flatten_feet(shoes)
    # 5) 圍裙：前面一片，腰到膝下
    ap = G.skirt("baker04_apron", zw - 0.03, lambda phi: zk - 0.06, rows=14, cols=18, arc=(math.radians(-78), math.radians(78)),
                 add_top=0.04, flare=0.07, flare_y=0.09, push_out=0.05)
    G.pin_rows(ap, 2, 1)
    G.collider(G.S["proxy"], 0.014); G.collider(pants, 0.006); G.collider(vest, 0.006)
    G.cloth(ap, frames=40, mass=0.3, tension=14, bend=0.7)
    G.uncollide([G.S["proxy"], pants, vest])
    G.smooth(ap, 0.3, 2)
    for o in (shirt, vest, pants, socks, shoes):
        G.smart_uv(o)
    G.subsurf(shoes, 1); G.smart_uv(shoes)
    G.mats(ap, ["M_apron", "M_apron", "M_apron"]); G.solidify(ap, 0.004)
    G.mats(vest, ["M_vest", "M_vest_in", "M_vest_in"]); G.solidify(vest, 0.005)
    for o in [shirt] + parts:
        G.mats(o, ["M_shirt", "M_shirt", "M_shirt"])
    G.join(shirt, parts)
    G.mats(pants, ["M_pants"]); G.mats(socks, ["M_socks"]); G.mats(shoes, ["M_shoe"])
    for o in (shirt, vest, pants, socks, shoes, ap):
        for g in list(o.vertex_groups):
            o.vertex_groups.remove(g)
        for p in o.data.polygons:
            p.use_smooth = True


def props(G):
    import bpy, bmesh
    from mathutils import Vector, Matrix
    zw = G.Z("spine_01"); zn = G.Z("neck_01")
    hb = G.S["rig"].data.bones["head"]
    hair = bpy.data.objects["baker04_hair"]
    top = max((hair.matrix_world @ v.co).z for v in hair.data.vertices)
    hc = hb.head_local.lerp(hb.tail_local, 0.5)
    # 報童帽：蓬鬆的帽身（壓扁的球）＋前帽簷
    bm = bmesh.new()
    crown = G.lathe([(0.105, 0.0), (0.118, 0.018), (0.122, 0.035), (0.112, 0.055), (0.085, 0.072), (0.045, 0.082), (0.0, 0.085)], seg=24, cap_bottom=False)
    G.put(bm, crown, 0, Matrix.Translation((hc.x, hc.y - 0.012, top - 0.055)) @ Matrix.Rotation(math.radians(-8), 4, "X") @ Matrix.Diagonal((1.0, 1.08, 1.0, 1.0)))
    brim = bmesh.new(); uvl = brim.loops.layers.uv.new("UVMap")
    rows = []
    for j, (r, dz) in enumerate(((0.100, 0.0), (0.150, -0.012))):
        row = []
        for i in range(11):
            a = math.radians(-60 + 120 * i / 10)
            row.append(brim.verts.new((r * math.sin(a), r * math.cos(a) * (1.0 if j == 0 else 0.95), dz)))
        rows.append(row)
    for i in range(10):
        brim.faces.new((rows[0][i], rows[0][i + 1], rows[1][i + 1], rows[1][i]))
    bmesh.ops.solidify(brim, geom=brim.faces[:], thickness=0.004)
    G.put(bm, brim, 0, Matrix.Translation((hc.x, hc.y - 0.012, top - 0.052)) @ Matrix.Rotation(math.radians(-8), 4, "X"))
    G.put(bm, G.cyl(0.012, 0.008, 10), 0, Matrix.Translation((hc.x, hc.y - 0.03, top + 0.03)))
    cap = G.link("baker04_cap", bm, ["M_cap"])
    G.smart_uv(cap)
    # 背心鈕扣
    vest = bpy.data.objects["baker04_vest"]
    vt = G.bvh_of(vest)
    bm = bmesh.new()
    for k in range(4):
        z = zw - 0.05 + k * 0.07
        x = -(0.028 + 0.045 * max(0.0, (z - (zw - 0.10)) / 0.45)) - 0.012
        p, n = G.on_surface(vt, Vector((x, 0.25, z)), 0.003)
        G.put(bm, G.cyl(0.008, 0.004, 10), 0, Matrix.Translation(p) @ n.to_track_quat("Z", "Y").to_matrix().to_4x4())
    btn = G.link("baker04_buttons", bm, ["M_button"])
    # 紅色領巾：繞脖子一圈＋前面打結＋兩片三角垂下
    shirt = bpy.data.objects["baker04_shirt"]
    nc = G.H("neck_01")
    bm = bmesh.new()
    ring = G.tube("tmp_ring", "neck_01", 0.05, 0.35, lambda f, rb: rb + 0.02, n=18, rings=3)
    bm.from_mesh(ring.data); bpy.data.objects.remove(ring)
    for p in bm.faces: p.material_index = 0
    kp = Vector((nc.x + 0.01, nc.y + 0.085, zn - 0.03))
    knot = G.sphere(0.022, 10, 8); bmesh.ops.scale(knot, vec=(1.0, 0.7, 0.9), verts=knot.verts)
    G.put(bm, knot, 0, Matrix.Translation(kp))
    for sx, ang in ((-1, 14), (1, -10)):
        tri = bmesh.new(); uvl = tri.loops.layers.uv.new("UVMap")
        a = tri.verts.new((-0.022, 0, 0)); b = tri.verts.new((0.022, 0, 0)); c = tri.verts.new((0.004 * sx, 0.0, -0.15))
        tri.faces.new((a, b, c))
        bmesh.ops.solidify(tri, geom=tri.faces[:], thickness=0.004)
        G.put(tri if False else bm, tri, 0, Matrix.Translation(kp + Vector((0.012 * sx, 0.004, -0.01))) @ Matrix.Rotation(math.radians(ang), 4, "Y") @ Matrix.Rotation(math.radians(-12), 4, "X"))
    ker = G.link("baker04_kerchief", bm, ["M_kerchief"])
    G.smart_uv(ker)
    # 圍裙綁帶：繞腰一圈＋後面蝴蝶結
    ap = bpy.data.objects["baker04_apron"]
    E = G.ring_around(vest, zw - 0.03) if False else G.section(zw - 0.03, G.TORSO)
    bm = bmesh.new()
    G.band(bm, (E[0], E[1], E[2] + 0.03, E[3] + 0.035), zw - 0.015, zw - 0.045, 0, off=0.004, thick=0.003, n=30)
    bp = Vector((0, E[1] - E[3] - 0.045, zw - 0.03))
    for sx in (-1, 1):
        loop = G.torus(0.028, 0.008, 12, 6); bmesh.ops.scale(loop, vec=(1.0, 0.4, 0.6), verts=loop.verts)
        G.put(bm, loop, 0, Matrix.Translation(bp + Vector((0.03 * sx, -0.005, 0.005))) @ Matrix.Rotation(math.radians(90), 4, "X"))
        tail = [bp + Vector((0.008 * sx + 0.01 * sx * k, -0.01, -0.03 * k)) for k in range(6)]
        G.put(bm, G.strap(tail, 0.03, 0.003, lambda p: Vector((0, -1, 0))), 0)
    G.put(bm, G.sphere(0.012, 8, 6), 0, Matrix.Translation(bp + Vector((0, -0.008, 0))))
    tie = G.link("baker04_apron_tie", bm, ["M_apron"])
    G.smart_uv(tie)


def rig_setup(L):
    zw = L["spine_01"].z
    ap = ["cloth_apron_front_L", "cloth_apron_front_C", "cloth_apron_front_R"]
    chains = [dict(name=n, obj="apron", parent="pelvis", deg=d, ztop=zw - 0.08, nseg=3, width=10) for n, d in zip(ap, (325, 0, 35))]
    return dict(chains=chains, chain_blend=[dict(obj="apron", ztop=zw - 0.05, fade=0.14, chains=ap, width=50)])


def paint_apron(C):
    np = C.np
    n = C.noise(C.res, 48, 21, 4)
    col = C.base[None, None, :] * (0.85 + 0.25 * n[..., None])
    # 麵粉：大片白色不規則斑塊＋細粉
    fl = np.clip((C.noise(C.res, 10, 22, 5) - 0.45) * 3.0, 0, 1)
    fine = np.clip((C.noise(C.res, 120, 23, 2) - 0.5) * 4, 0, 1)
    k = np.clip(fl * 0.7 + fine * 0.25, 0, 0.85)
    col = col * (1 - k[..., None]) + np.array([0.88, 0.86, 0.82])[None, None, :] * k[..., None]
    # 灰褐污漬
    st = np.clip((C.noise(C.res, 16, 24, 4) - 0.62) * 4, 0, 1) * 0.35
    col = col * (1 - st[..., None] * 0.5)
    # 前面口袋（縫線矩形）
    X, Z = C.X, C.Z
    zk = C.L["calf_l"].z
    z0, z1 = zk + 0.17, zk + 0.33
    x0, x1 = -0.05, 0.09
    edge = (((np.abs(X - x0) < 0.003) | (np.abs(X - x1) < 0.003)) & (Z > z0) & (Z < z1)) | ((np.abs(Z - z0) < 0.003) & (X > x0) & (X < x1)) | ((np.abs(Z - z1) < 0.004) & (X > x0) & (X < x1))
    col = np.where(edge[..., None], col * 0.72, col)
    return dict(col=col, rough=np.clip(0.9 - 0.0 * k, 0, 1))
