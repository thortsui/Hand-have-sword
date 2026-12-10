# 06 老工匠：約 70 歲東亞男性、微駝、白色蓬鬆頭髮＋白色短鬍、黃銅圓框眼鏡（右眼前多一支放大鏡筒）、
#    米白襯衫（捲袖）、深藍背心（鈕扣）、皮革吊帶圍裙（背後交叉背帶）、工具腰帶（口袋、起子、鑰匙）、棕色長褲、翻邊皮靴
# 概念圖：assets/concept/characters-v5/06-crafter-turnaround.jpg、06-crafter-details-b.jpg
import math
CFG = dict(
    file="06-crafter",
    name="crafter06",
    macro={"gender": 1.0, "age": 0.85, "muscle": 0.35, "weight": 0.42, "proportions": 0.5,
           "height": 0.3, "cupsize": 0.5, "firmness": 0.5,
           "race": {"asian": 0.9, "caucasian": 0.1, "african": 0.0}},
    height_m=1.64,
    targets={
        "asym/asym-mouth-1-r": 0.1, "asym/asym-brown-1-l": 0.25, "asym/asym-eye-3-l": 0.1,
        "head/head-age-incr": 0.4, "head/head-oval": 0.2,
        "cheek/l-cheek-volume-decr": 0.4, "cheek/r-cheek-volume-decr": 0.4,
        "cheek/l-cheek-bones-incr": 0.3, "cheek/r-cheek-bones-incr": 0.3,
        "eyes/l-eye-bag-incr": 0.4, "eyes/r-eye-bag-incr": 0.4,
        "nose/nose-scale-depth-incr": 0.15,
        "mouth/mouth-upperlip-volume-decr": 0.3,
    },
    eye_small=0.955, brow_lift=(0.0018, 0.0010, 0.0006),
    brow_thick=1.4,
    skin="skins/old_asian_male/old_asian_male.mhmat",
    eyes="eyes/low-poly/low-poly.mhclo",
    eyebrows="eyebrows/eyebrow009/eyebrow009.mhclo",
    eyelashes="eyelashes/eyelashes01/eyelashes01.mhclo",
    hair="hair/short02/short02.mhclo",
    hair_cards=[],
    hair_card_push=1.02,
    hair_gen=dict(n=480, seed=12, len=(0.05, 0.10), width=(0.016, 0.028), segs=3,
                  min_z={"front": 1.615, "side": 1.47, "back": 1.42}, root_min_z=1.45,
                  tilt=22, jitter=28, layers=(0.006, 0.010, 0.016), lift=0.010, taper=0.6, free_dist=0.025, side_out=0.4, part_x=0.0, part_side=0.5, part_fwd=-1.2, free_front=0.2),
    hair_tris=3500,
    hair_clip=(1.60, 0.03),
    beard=dict(n=560, seed=9, len=(0.010, 0.026), width=(0.004, 0.008), segs=2, out=0.25,
               zones=[(0.07, -0.058, -0.13), (0.03, -0.052, -0.07)], skip_mouth=(0.022, 0.007), mouth_dz=-0.074, back=0.02),
    rig="game_engine",
    head_z=1.40, head_keep_z=1.40,
    face_z=1.50,
    actions=["idle", "walk", "wave", "talk", "lean_out"],
    walk_speed=1.0, walk_frames=30, gait_front=0.19,
    posture=dict(spine=16, neck=7, head=6),
    preview_views=["front", "q34", "face", "walk"],
    preview_pose="idle",
    face_moles=[(0.05, -0.02, 0.0012), (-0.04, -0.06, 0.0009)],
    face_freckles=(40, 21),
    face_clean=0.2, face_even=0.1, face_sharpen=0.7, face_pores=0.05,
    skin_warm=(0.98, 0.96, 0.95),
    face_tone=(0.99, 0.97, 0.96), lip_tint=(0.52, 0.34, 0.31), face_rough=0.55,
    face_beard=dict(strength=0.35, color=(0.55, 0.53, 0.50), top=0.02, bottom=0.14, back=0.10),
    brow_tex=dict(alpha=1.6, color=(0.62, 0.60, 0.57)),
    eye_iris=(0.15, 0.10, 0.065), eye_sclera=0.82,
    hair_color=(0.60, 0.58, 0.55), hair_spec=(0.16, 0.16, 0.16), hair_base_rough=0.75, hair_card_rough=0.6, hair_base_band=0.3,
    hair_wave=1.6,
    hide_bones=["foot_l", "foot_r", "ball_l", "ball_r", "calf_l", "calf_r", "thigh_l", "thigh_r", "pelvis", "spine_01", "spine_02", "spine_03", "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r"],
    rigid={"glasses": "head", "buttons": "spine_03", "toolbelt": "pelvis", "straps": "spine_03"},
    cover_skip=["glasses"],
    decimate_tiers=[["boots", "pants", "shirt", "vest"], ["apron", "toolbelt", "straps"]],
    materials={
        "M_shirt": dict(color=(0.66, 0.61, 0.52), rough=0.85, normal="weave", nscale=40, nstr=0.7, sheen=0.25, tex="noise", cells=40),
        "M_vest": dict(color=(0.05, 0.065, 0.13), rough=0.92, normal="knit", nscale=30, nstr=0.6, sheen=0.4, sheen_tint=(0.4, 0.45, 0.7), tex="noise", cells=80, seed=14),
        "M_vest_in": dict(color=(0.20, 0.18, 0.15), rough=0.8),
        "M_apron": dict(color=(0.24, 0.13, 0.065), rough=0.6, normal="leather", nstr=0.9, paint="paint_leather_apron", on="apron", res=1024),
        "M_apron_in": dict(color=(0.30, 0.20, 0.12), rough=0.85),
        "M_pants": dict(color=(0.16, 0.10, 0.065), rough=0.92, normal="weave", nscale=40, nstr=0.8, sheen=0.3, tex="noise", cells=60),
        "M_boot": dict(color=(0.22, 0.12, 0.065), rough=0.55, normal="leather", nstr=0.8, tex="leather", seed=73),
        "M_strap": dict(color=(0.20, 0.11, 0.06), rough=0.6, normal="leather", nstr=0.8, tex="leather", seed=75),
        "M_brass": dict(color=(0.60, 0.45, 0.22), rough=0.35, metal=1.0),
        "M_steel": dict(color=(0.55, 0.56, 0.58), rough=0.35, metal=1.0),
        "M_wood": dict(color=(0.35, 0.20, 0.10), rough=0.6),
        "M_glass": dict(color=(0.85, 0.88, 0.90), rough=0.05, alpha_const=0.18),
        "M_button": dict(color=(0.20, 0.12, 0.07), rough=0.4),
    },
)


def clothes(G):
    from mathutils import Vector
    zw = G.Z("spine_01"); zn = G.Z("neck_01"); cy = G.H("spine_03").y
    zk = G.Z("calf_l"); za = G.Z("foot_l")
    T_ = G.TORSO
    def shirt_pred(c, ds):
        if not G.majority(ds, T_ | {"upperarm_l", "upperarm_r"}) or c.z < zw - 0.12 or c.z > zn + 0.035:
            return False
        if c.y > cy and abs(c.x) < 0.03 and c.z > zn - 0.02:
            return False
        return True
    shirt = G.shell("crafter06_shirt", shirt_pred, 0.008)
    parts = []
    for s in ("l", "r"):
        def lo_r(f, rb):
            if f < 0.30: return rb + 0.014
            if f < 0.44: return rb + 0.024
            return rb + 0.016
        parts.append(G.tube("crafter06_sleeve_" + s, "lowerarm_" + s, -0.12, 0.44, lo_r, n=14, rings=7))
    # 背心：前面扣起來、小 V 領
    def vest_pred(c, ds):
        if not G.majority(ds, T_) or c.z < zw - 0.09 or c.z > zn + 0.0:
            return False
        if c.y > cy and abs(c.x) < 0.012 + 0.06 * max(0.0, (c.z - (zn - 0.17)) / 0.17) and c.z > zn - 0.17:
            return False
        if abs(c.x) > 0.15 and c.z > zn - 0.10:
            return False
        return True
    vest = G.shell("crafter06_vest", vest_pred, 0.018)
    pants = G.shell("crafter06_pants", lambda c, ds: all(d in {"pelvis", "spine_01", "thigh_l", "thigh_r", "calf_l", "calf_r"} for d in ds) and za + 0.12 < c.z < zw + 0.02, lambda co: 0.012 + 0.01 * max(0.0, 1 - abs(co.z - zk) / 0.25))
    boots = G.shell("crafter06_boots", lambda c, ds: G.majority(ds, G.LEGS | G.FEET) and c.z < za + 0.22, 0.014)
    G.flatten_feet(boots)
    # 翻邊
    import bmesh
    bmb = bmesh.new(); bmb.from_mesh(boots.data)
    top = [e for e in bmb.edges if e.is_boundary and min(v.co.z for v in e.verts) > za + 0.16]
    ext = bmesh.ops.extrude_edge_only(bmb, edges=top)
    for v in [g for g in ext["geom"] if isinstance(g, bmesh.types.BMVert)]:
        side = -1 if v.co.x < 0 else 1
        c = Vector((G.H("calf_" + ("l" if side < 0 else "r")).x, G.H("calf_l").y, v.co.z))
        d = v.co - c; d.z = 0
        v.co += d.normalized() * 0.01; v.co.z -= 0.045
    bmb.to_mesh(boots.data); bmb.free()
    # 皮革吊帶圍裙：胸口到膝下，比較硬
    ap = G.skirt("crafter06_apron", zn - 0.16, lambda phi: zk - 0.08, rows=18, cols=16, arc=(math.radians(-58), math.radians(58)),
                 add_top=0.05, flare=0.04, flare_y=0.06, push_out=0.045)
    G.pin_rows(ap, 7, 2)
    G.collider(G.S["proxy"], 0.016); G.collider(pants, 0.006); G.collider(vest, 0.008)
    G.cloth(ap, frames=30, mass=0.5, tension=30, bend=4.0)
    G.uncollide([G.S["proxy"], pants, vest])
    G.smooth(ap, 0.25, 2)
    for o in (shirt, vest, pants, boots):
        G.smart_uv(o)
    G.subsurf(boots, 1); G.smart_uv(boots)
    G.mats(ap, ["M_apron", "M_apron_in", "M_apron_in"]); G.solidify(ap, 0.006)
    G.mats(vest, ["M_vest", "M_vest_in", "M_vest_in"]); G.solidify(vest, 0.004)
    for o in [shirt] + parts:
        G.mats(o, ["M_shirt", "M_shirt", "M_shirt"])
    G.join(shirt, parts)
    G.mats(pants, ["M_pants"]); G.mats(boots, ["M_boot"])
    for o in (shirt, vest, pants, boots, ap):
        for g in list(o.vertex_groups):
            o.vertex_groups.remove(g)
        for p in o.data.polygons:
            p.use_smooth = True


def props(G):
    import bpy, bmesh, random
    from mathutils import Vector, Matrix
    zw = G.Z("spine_01"); zn = G.Z("neck_01")
    rr = random.Random(5)
    # ---- 眼鏡：兩個黃銅圓框＋鼻樑＋鏡腳＋右眼前放大鏡筒 ----
    eyes = bpy.data.objects["crafter06_eyes"]
    ev = [eyes.matrix_world @ v.co for v in eyes.data.vertices]
    bm = bmesh.new()
    cs = {}
    for sx in (-1, 1):
        pts = [v for v in ev if v.x * sx > 0]
        c = sum(pts, Vector()) / len(pts); c.y = max(v.y for v in pts) + 0.012
        cs[sx] = c
        rim = G.torus(0.021, 0.0016, 24, 5)
        G.put(bm, rim, 0, Matrix.Translation(c) @ Matrix.Rotation(math.radians(90), 4, "X"))
        lens = G.cyl(0.0205, 0.0012, 24)
        G.put(bm, lens, 1, Matrix.Translation(c) @ Matrix.Rotation(math.radians(90), 4, "X"))
        # 鏡腳到耳朵
        ear = Vector((c.x + sx * 0.055, c.y - 0.10, c.z + 0.005))
        a = c + Vector((sx * 0.021, 0, 0))
        G.put(bm, G.strap([a, a + Vector((sx * 0.02, -0.01, 0)), ear, ear + Vector((0, -0.015, -0.02))], 0.0028, 0.0022, lambda p: Vector((1, 0, 0))), 0)
    br = [cs[-1] + Vector((0.021, 0, 0.004)), Vector((0, cs[1].y + 0.003, cs[1].z + 0.008)), cs[1] + Vector((-0.021, 0, 0.004))]
    G.put(bm, G.strap(br, 0.0025, 0.002, lambda p: Vector((0, 1, 0))), 0)
    c = cs[1]
    tube = G.cyl(0.011, 0.024, 16, 0.009, caps=False); G.put(bm, tube, 0, Matrix.Translation(c + Vector((0.004, 0.014, -0.004))) @ Matrix.Rotation(math.radians(90), 4, "X"))
    G.put(bm, G.cyl(0.0095, 0.0012, 16), 1, Matrix.Translation(c + Vector((0.004, 0.026, -0.004))) @ Matrix.Rotation(math.radians(90), 4, "X"))
    hinge = [c + Vector((0.021, 0.0, 0.006)), c + Vector((0.026, 0.012, 0.004)), c + Vector((0.016, 0.02, -0.002))]
    G.put(bm, G.strap(hinge, 0.003, 0.002, lambda p: Vector((1, 0, 0))), 0)
    glasses = G.link("crafter06_glasses", bm, ["M_brass", "M_glass"])
    # ---- 背心鈕扣 ----
    vest = bpy.data.objects["crafter06_vest"]; vt = G.bvh_of(vest)
    bm = bmesh.new()
    for k in range(4):
        z = zw - 0.04 + k * 0.06
        p, n = G.on_surface(vt, Vector((0.0, 0.3, z)), 0.003)
        G.put(bm, G.cyl(0.007, 0.004, 10), 0, Matrix.Translation(p) @ n.to_track_quat("Z", "Y").to_matrix().to_4x4())
    G.link("crafter06_buttons", bm, ["M_button"])
    # ---- 圍裙背帶：圍裙上緣兩角 → 過肩 → 背後交叉 → 腰後兩側 ----
    ap = bpy.data.objects["crafter06_apron"]
    top = max((ap.matrix_world @ v.co).z for v in ap.data.vertices)
    corners = sorted([ap.matrix_world @ v.co for v in ap.data.vertices if (ap.matrix_world @ v.co).z > top - 0.01], key=lambda p: p.x)
    bm = bmesh.new()
    zs = G.Z("clavicle_l")
    for sx, cpt in ((-1, corners[0]), (1, corners[-1])):
        sh = Vector((sx * 0.085, G.H("clavicle_l").y + 0.005, zs + 0.075))
        back_mid = Vector((0, -0.13, zs - 0.12))
        waist = Vector((-sx * 0.14, -0.10, zw + 0.02))
        pts = [cpt + Vector((-sx * 0.01, 0.004, -0.01)), cpt.lerp(sh, 0.5) + Vector((0, 0.02, 0.02)), sh, sh + Vector((0, -0.08, -0.01)), back_mid, waist]
        sm = []
        for i in range(len(pts) - 1):
            for t in range(4):
                sm.append(pts[i].lerp(pts[i + 1], t / 4))
        sm.append(pts[-1])
        def nh(p):
            n = Vector((p.x, p.y - 0.0, 0)); n.z = 0.3 if p.z > zs else 0.0
            return n.normalized()
        G.put(bm, G.strap(sm, 0.026, 0.004, nh), 0)
        G.put(bm, G.cyl(0.006, 0.004, 8), 1, Matrix.Translation(cpt + Vector((-sx * 0.012, 0.008, -0.012))) @ Matrix.Rotation(math.radians(90), 4, "X"))
    G.put(bm, G.box(0.03, 0.006, 0.03), 1, Matrix.Translation((0, -0.135, zs - 0.12)))
    straps = G.link("crafter06_straps", bm, ["M_strap", "M_brass"])
    # ---- 工具腰帶：皮帶一圈＋口袋＋起子＋鑰匙 ----
    E = G.ring_around(ap, zw - 0.02) if False else G.section(zw - 0.02, G.TORSO)
    E = (E[0], E[1], E[2] + 0.05, E[3] + 0.06)
    bm = bmesh.new()
    G.band(bm, E, zw + 0.0, zw - 0.04, 0, off=0.006, thick=0.006, n=32)
    G.put(bm, G.box(0.04, 0.008, 0.035), 1, Matrix.Translation((0.0, E[1] + E[3] + 0.012, zw - 0.02)))
    def on_ring(phi, dz=0.0, out=0.02):
        return Vector((E[0] + (E[2] + out) * math.sin(phi), E[1] + (E[3] + out) * math.cos(phi), zw - 0.06 + dz))
    for phi, w, h in ((math.radians(-50), 0.07, 0.09), (math.radians(-30), 0.05, 0.08), (math.radians(40), 0.08, 0.09), (math.radians(110), 0.07, 0.08), (math.radians(-110), 0.07, 0.08)):
        p = on_ring(phi)
        pk = G.box(w, 0.035, h)
        G.put(bm, pk, 2, Matrix.Translation(p) @ Matrix.Rotation(-phi, 4, "Z"))
        G.put(bm, G.box(w + 0.006, 0.01, 0.03), 2, Matrix.Translation(p + Vector((0, 0, h / 2 - 0.01))) @ Matrix.Rotation(-phi, 4, "Z") @ Matrix.Translation((0, 0.02, 0)))
    for k in range(5):           # 起子、銼刀（插在右前口袋）
        phi = math.radians(32 + k * 5)
        p = on_ring(phi, 0.06, 0.03)
        L = rr.uniform(0.09, 0.13)
        G.put(bm, G.cyl(0.006, 0.05, 8), 3 if k % 2 else 4, Matrix.Translation(p + Vector((0, 0, 0.0))))
        G.put(bm, G.cyl(0.0025, L, 6, 0.0008), 5, Matrix.Translation(p + Vector((0, 0, -L / 2 - 0.02))))
    for k in range(3):           # 鑰匙（左前）
        p = on_ring(math.radians(-15 - k * 5), -0.01, 0.03)
        G.put(bm, G.torus(0.009, 0.0018, 10, 4), 4, Matrix.Translation(p) @ Matrix.Rotation(math.radians(90), 4, "X"))
        G.put(bm, G.box(0.004, 0.002, 0.045), 4, Matrix.Translation(p + Vector((0, 0, -0.03))))
    belt = G.link("crafter06_toolbelt", bm, ["M_strap", "M_brass", "M_apron", "M_wood", "M_brass", "M_steel"])
    for o in (glasses, straps, belt):
        G.smart_uv(o)


def rig_setup(L):
    zw = L["spine_01"].z
    ap = ["cloth_apron_front_L", "cloth_apron_front_C", "cloth_apron_front_R"]
    chains = [dict(name=n, obj="apron", parent="pelvis", deg=d, ztop=zw - 0.08, nseg=3, width=10) for n, d in zip(ap, (330, 0, 30))]
    return dict(chains=chains, chain_blend=[dict(obj="apron", ztop=zw - 0.06, fade=0.14, chains=ap, width=45)])


def paint_leather_apron(C):
    np = C.np
    m = C.noise(C.res, 6, 31, 5); g = C.noise(C.res, 64, 32, 3)
    col = C.base[None, None, :] * (0.7 + 0.55 * m[..., None]) * (0.9 + 0.2 * g[..., None])
    scuff = np.clip((C.noise(C.res, 14, 33, 4) - 0.6) * 4, 0, 1)
    col = col * (1 - 0.3 * scuff[..., None]) + np.array([0.35, 0.25, 0.18]) * 0.3 * scuff[..., None]
    # 胸前口袋（縫線＋鉚釘）
    X, Z = C.X, C.Z
    zn = C.L["neck_01"].z
    z0, z1 = zn - 0.30, zn - 0.20; x0, x1 = -0.065, 0.065
    edge = (((np.abs(X - x0) < 0.0025) | (np.abs(X - x1) < 0.0025)) & (Z > z0) & (Z < z1)) | ((np.abs(Z - z0) < 0.0025) & (X > x0) & (X < x1)) | ((np.abs(Z - z1) < 0.003) & (X > x0) & (X < x1))
    col = np.where(edge[..., None], col * 0.55, col)
    inside = (X > x0) & (X < x1) & (Z > z0) & (Z < z1)
    col = np.where(inside[..., None], col * 1.08, col)
    rough = np.clip(0.55 + 0.25 * m - 0.15 * scuff, 0.3, 0.9)
    return dict(col=col, rough=rough)
