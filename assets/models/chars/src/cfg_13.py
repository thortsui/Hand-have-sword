# 13 城門守衛：約 175 cm 年輕東亞男性、黑色短髮；深藍絎縫棉甲（前後開衩到大腿中段）、鎖子甲領與前襬、
#    鋼胸甲＋交叉皮帶、肩甲、護臂、皮手套、護膝、長靴、深藍流蘇披風（兩顆黃銅圓扣）、皮帶＋右腰小包、
#    劍掛左腰（劍鞘）、手是空的、長槍斜背在背上
# 概念圖：assets/concept/characters-v5/13-guard-turnaround.jpg、13-guard-turnaround-b.jpg、13-guard-details.jpg
import math
CFG = dict(
    file="13-guard",
    name="guard13",
    macro={"gender": 1.0, "age": 0.5, "muscle": 0.7, "weight": 0.5, "proportions": 0.75,
           "height": 0.55, "cupsize": 0.5, "firmness": 0.5,
           "race": {"asian": 0.85, "caucasian": 0.15, "african": 0.0}},
    height_m=1.75,
    targets={
        "asym/asym-mouth-1-l": 0.08, "asym/asym-jaw-1-r": 0.08,
        "head/head-rectangular": 0.3, "head/head-fat-decr": 0.4,
        "chin/chin-bones-incr": 0.35, "chin/chin-prominent-incr": 0.15,
        "cheek/l-cheek-bones-incr": 0.3, "cheek/r-cheek-bones-incr": 0.3,
        "cheek/l-cheek-volume-decr": 0.35, "cheek/r-cheek-volume-decr": 0.35,
        "eyebrows/eyebrows-angle-down": 0.3, "eyebrows/eyebrows-trans-down": 0.3,
        "nose/nose-scale-depth-incr": 0.2, "nose/nose-hump-incr": 0.1,
        "mouth/mouth-upperlip-volume-decr": 0.2,
    },
    eye_small=0.965, brow_lift=(0.0013, 0.0006, 0.0005),
    brow_thick=1.25,
    skin="skins/young_asian_male/young_asian_male.mhmat",
    eyes="eyes/low-poly/low-poly.mhclo",
    eyebrows="eyebrows/eyebrow004/eyebrow004.mhclo",
    eyelashes="eyelashes/eyelashes01/eyelashes01.mhclo",
    hair="hair/short02/short02.mhclo",
    hair_cards=[],
    hair_card_push=1.015,
    hair_gen=dict(n=520, seed=13, len=(0.045, 0.085), width=(0.014, 0.022), segs=3,
                  min_z={"front": 1.665, "side": 1.60, "back": 1.55}, root_min_z=1.56,
                  tilt=14, jitter=14, layers=(0.002, 0.004, 0.007), lift=0.003, taper=0.75, free_dist=0.04,
                  part_x=-0.02, part_side=0.4, part_fwd=0.2, free_front=0.03),
    hair_tris=4000,
    rig="game_engine",
    head_z=1.50, head_keep_z=1.53,
    face_z=1.62,
    actions=["idle", "walk", "wave", "talk", "lean_out"],
    walk_frames=26,
    preview_views=["front", "q34", "face", "walk"],
    face_moles=[(0.038, -0.05, 0.0010), (-0.02, -0.105, 0.0008)],
    face_clean=0.4, face_even=0.2, face_sharpen=0.65, face_pores=0.04,
    face_tone=(1.02, 1.0, 0.97), lip_tint=(0.56, 0.33, 0.30), face_rough=0.48,
    face_beard=dict(strength=0.25, color=(0.10, 0.08, 0.07), top=0.02, bottom=0.14, back=0.09),
    brow_tex=dict(alpha=1.6, color=(0.03, 0.026, 0.024)),
    eye_iris=(0.15, 0.09, 0.055), eye_sclera=0.88,
    hair_color=(0.018, 0.017, 0.019), hair_spec=(0.10, 0.10, 0.11), hair_base_rough=0.72, hair_card_rough=0.5, hair_base_band=0.3,
    hide_bones=["foot_l", "foot_r", "ball_l", "ball_r", "calf_l", "calf_r", "thigh_l", "thigh_r", "pelvis", "spine_01", "spine_02", "spine_03",
                "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "hand_l", "hand_r"]
               + ["%s_%02d_%s" % (f, k, s) for f in ("index", "middle", "ring", "pinky", "thumb") for k in (1, 2, 3) for s in "lr"],
    rigid={"breastplate": "spine_03", "pauldron_l": "upperarm_l", "pauldron_r": "upperarm_r", "vambrace_l": "lowerarm_l", "vambrace_r": "lowerarm_r",
           "knee_l": "calf_l", "knee_r": "calf_r", "belt": "pelvis", "sword": "pelvis", "spear": "spine_03", "baldric": "spine_03", "clasps": "spine_03"},
    rigid_cover=True,
    cover_skip=["spear", "sword"],
    decimate_tiers=[["boots", "trousers", "gloves", "mail"], ["gambeson", "cloak", "breastplate", "belt", "baldric", "pauldron_l", "pauldron_r"]],
    materials={
        "M_gambeson": dict(color=(0.065, 0.075, 0.15), rough=0.9, normal="weave", nscale=40, nstr=0.6, sheen=0.4, sheen_tint=(0.4, 0.45, 0.7), paint="paint_quilt", on="gambeson", res=2048),
        "M_gambeson_in": dict(color=(0.05, 0.055, 0.10), rough=0.9),
        "M_mail": dict(color=(0.32, 0.33, 0.35), rough=0.45, metal=0.85, normal="mail", nscale=40, nstr=1.0),
        "M_steel": dict(color=(0.52, 0.53, 0.55), rough=0.32, metal=1.0, tex="noise", cells=40, seed=81),
        "M_leather": dict(color=(0.17, 0.095, 0.055), rough=0.6, normal="leather", nstr=0.8, tex="leather", seed=83),
        "M_glove": dict(color=(0.16, 0.10, 0.07), rough=0.55, normal="leather", nstr=0.6, tex="leather", seed=85),
        "M_boot": dict(color=(0.20, 0.12, 0.07), rough=0.55, normal="leather", nstr=0.8, tex="leather", seed=87),
        "M_trousers": dict(color=(0.05, 0.055, 0.10), rough=0.9, normal="weave", nscale=40, nstr=0.7, tex="noise", cells=60),
        "M_cloak": dict(color=(0.050, 0.060, 0.125), rough=0.95, normal="knit", nscale=16, nstr=0.9, sheen=0.5, sheen_tint=(0.4, 0.45, 0.7), tex="noise", cells=60, seed=89),
        "M_fringe": dict(color=(0.050, 0.060, 0.125), rough=0.95, alpha="fringe"),
        "M_brass": dict(color=(0.58, 0.44, 0.22), rough=0.35, metal=1.0),
        "M_wood": dict(color=(0.26, 0.15, 0.08), rough=0.6, tex="noise", cells=12, seed=91),
        "M_grip": dict(color=(0.14, 0.08, 0.05), rough=0.6),
        "M_blade": dict(color=(0.62, 0.63, 0.66), rough=0.25, metal=1.0),
        "M_pouch": dict(color=(0.22, 0.12, 0.07), rough=0.55, normal="leather", nstr=0.8, tex="leather", seed=93),
    },
)


def clothes(G):
    from mathutils import Vector
    zw = G.Z("spine_01"); zn = G.Z("neck_01"); cy = G.H("spine_03").y
    zk = G.Z("calf_l"); za = G.Z("foot_l"); zh = G.Z("thigh_l")
    T_ = G.TORSO
    # 1) 絎縫棉甲：上身＋長袖（上臂、前臂）＋開衩下襬
    gb = G.shell("guard13_gambeson", lambda c, ds: G.majority(ds, T_ | {"upperarm_l", "upperarm_r"}) and zw - 0.10 < c.z < zn + 0.04 and not (c.y > cy and abs(c.x) < 0.035 and c.z > zn - 0.01), 0.016)
    sleeves = []
    for s in ("l", "r"):
        sleeves.append(G.tube("guard13_slv_" + s, "lowerarm_" + s, -0.10, 0.93, lambda f, rb: rb + 0.016 + 0.004 * math.sin(math.pi * max(0, f)), n=14, rings=8))
    skirt = G.skirt("guard13_gskirt", zw - 0.06, lambda phi: zk + 0.17, rows=10, cols=40, gap_deg=7, add_top=0.03, flare=0.07, flare_y=0.05, push_out=0.035)
    G.pin_rows(skirt, 2, 1)
    # 2) 鎖子甲：前襬（棉甲開衩裡露出）＋高領
    mail = G.skirt("guard13_mail", zw - 0.04, lambda phi: zh - 0.17, rows=6, cols=12, arc=(math.radians(-30), math.radians(30)), add_top=0.022, flare=0.03, push_out=0.025)
    coif = G.tube("guard13_coif", "neck_01", -0.05, 0.75, lambda f, rb: rb + 0.022 - 0.006 * f, n=18, rings=5)
    # 3) 褲子、長靴、手套
    trousers = G.shell("guard13_trousers", lambda c, ds: all(d in {"pelvis", "spine_01", "thigh_l", "thigh_r", "calf_l", "calf_r"} for d in ds) and zk - 0.12 < c.z < zw + 0.02, 0.012)
    boots = G.shell("guard13_boots", lambda c, ds: G.majority(ds, G.LEGS | G.FEET) and c.z < zk - 0.04, 0.015)
    G.flatten_feet(boots)
    hand_b = {b for b in G.S["bones"] if b.startswith(("hand_", "index", "middle", "ring_", "pinky", "thumb"))}
    gloves = G.shell("guard13_gloves", lambda c, ds: G.majority(ds, hand_b | {"lowerarm_l", "lowerarm_r"}) and (any(d in hand_b for d in ds) or G.frac(c, "lowerarm_l" if c.x < 0 else "lowerarm_r") > 0.82), 0.004, src=G.S["body"])
    # 4) 披風（兩肩披下，背後到小腿、流蘇）
    def cloak_len(phi):
        k = (1 - math.cos(phi)) / 2
        return 0.42 + 0.86 * k ** 0.8
    ck = G.cape("guard13_cloak", cloak_len, open_deg=110, rings=14, seg=40, collar=0.06, hmax=(0.11, 0.10), push=0.06)
    G.pin_rows(ck, 3, 1)
    # ---- 模擬 ----
    G.collider(G.S["proxy"], 0.02)
    G.cloth(skirt, frames=30, mass=0.35, tension=20, bend=1.5)
    G.uncollide([G.S["proxy"]]); G.collider(G.S["proxy"], 0.045)   # 披風只跟身體代理網格碰撞（厚一點＝蓋過棉甲），比較穩定
    G.cloth(ck, frames=60, mass=0.45, tension=20, bend=1.2, quality=10, kill_stretch=2.6)
    G.clamp_radius(ck, 0.62, (0.0, G.H("spine_03").y))
    G.uncollide([G.S["proxy"], gb, skirt] + sleeves)
    G.smooth(skirt, 0.25, 2); G.smooth(ck, 0.35, 2)
    fr = G.fringe(ck, 0.05, name="guard13_cloakfringe")
    for o in (gb, trousers, boots, gloves):
        G.smart_uv(o)
    G.subsurf(boots, 1); G.smart_uv(boots)
    G.mats(skirt, ["M_gambeson", "M_gambeson_in", "M_gambeson_in"]); G.solidify(skirt, 0.008)
    for o in [gb] + sleeves:
        G.mats(o, ["M_gambeson", "M_gambeson_in", "M_gambeson_in"])
    G.join(gb, sleeves)
    G.smart_uv(gb)
    G.join(gb, [skirt])
    G.mats(mail, ["M_mail", "M_mail", "M_mail"]); G.mats(coif, ["M_mail"])
    G.join(mail, [coif])
    G.mats(ck, ["M_cloak", "M_cloak", "M_cloak"]); G.solidify(ck, 0.008, clean=True)
    G.mats(fr, ["M_fringe"]); G.join(ck, [fr])
    G.mats(trousers, ["M_trousers"]); G.mats(boots, ["M_boot"]); G.mats(gloves, ["M_glove"])
    for o in (gb, mail, ck, trousers, boots, gloves):
        for g in list(o.vertex_groups):
            o.vertex_groups.remove(g)
        for p in o.data.polygons:
            p.use_smooth = True


def props(G):
    import bpy, bmesh
    from mathutils import Vector, Matrix
    zw = G.Z("spine_01"); zn = G.Z("neck_01"); cy = G.H("spine_03").y
    zk = G.Z("calf_l")
    gb = bpy.data.objects["guard13_gambeson"]
    # ---- 胸甲：從棉甲外推（前後兩片，腰到胸上）----
    T_ = G.TORSO
    bp = G.shell("guard13_breastplate", lambda c, ds: G.majority(ds, T_) and zw - 0.02 < c.z < zn - 0.045 - (0.0 if abs(c.x) < 0.11 else 0.05) and not (abs(c.x) > 0.17), 0.045)
    G.subsurf(bp, 1)
    G.solidify(bp, 0.004, 0, 0)
    G.mats(bp, ["M_steel"]); G.smart_uv(bp)
    for p in bp.data.polygons: p.use_smooth = True
    # ---- 肩甲（三片疊起來）、護臂、護膝 ----
    for s in ("l", "r"):
        sx = -1 if s == "l" else 1
        h = G.H("upperarm_" + s); t = G.T("upperarm_" + s)
        bm = bmesh.new()
        for k in range(3):
            cap = G.sphere(0.085 - k * 0.008, 16, 8)
            bmesh.ops.delete(cap, geom=[v for v in cap.verts if v.co.z < 0.015], context="VERTS")
            bmesh.ops.scale(cap, vec=(1.0, 1.15, 0.9), verts=cap.verts)
            c = h.lerp(t, 0.05 + 0.13 * k) + Vector((0, 0, 0.035 - 0.02 * k))
            ax = (t - h).normalized()
            q = Vector((sx * 0.6, 0, 1)).normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
            G.put(bm, cap, 0, Matrix.Translation(c) @ q)
        G.put(bm, G.sphere(0.011, 8, 6), 1, Matrix.Translation(h + Vector((sx * 0.01, 0.06, 0.07))))
        o = G.link("guard13_pauldron_" + s, bm, ["M_steel", "M_brass"]); G.smart_uv(o)
        h = G.H("lowerarm_" + s)
        v = G.tube("guard13_vambrace_" + s, "lowerarm_" + s, 0.28, 0.86, lambda f, rb: rb + 0.032 + 0.008 * (0.86 - f), n=16, rings=4)
        G.mats(v, ["M_steel"]); G.smart_uv(v)
        kc = G.H("calf_" + s)
        bm = bmesh.new()
        cap = G.sphere(0.065, 14, 8); bmesh.ops.delete(cap, geom=[v_ for v_ in cap.verts if v_.co.y < -0.01], context="VERTS")
        bmesh.ops.scale(cap, vec=(0.9, 0.75, 1.15), verts=cap.verts)
        G.put(bm, cap, 0, Matrix.Translation(kc + Vector((0, 0.01, 0.0))))
        t2 = G.torus(1.0, 0.007, 16, 4); bmesh.ops.scale(t2, vec=(0.07, 0.065, 0.5), verts=t2.verts)
        G.put(bm, t2, 1, Matrix.Translation(kc + Vector((0, -0.01, 0.06))))
        G.put(bm, t2.copy() if False else G.torus(1.0, 0.007, 16, 4), 1, Matrix.Translation(kc + Vector((0, -0.01, -0.07))) @ Matrix.Diagonal((0.065, 0.06, 0.5, 1.0)))
        o = G.link("guard13_knee_" + s, bm, ["M_steel", "M_leather"]); G.smart_uv(o)
    # ---- 胸前交叉皮帶（斜背）＋ 披風兩顆圓扣 ----
    bpt = G.bvh_of(bp)
    bm = bmesh.new()
    for a, b in (((-0.14, zn - 0.06), (0.13, zw + 0.03)), ((0.14, zn - 0.06), (-0.10, zw + 0.10))):
        pts = []
        for k in range(14):
            x = a[0] + (b[0] - a[0]) * k / 13; z = a[1] + (b[1] - a[1]) * k / 13
            p, n = G.on_surface(bpt, Vector((x, 0.35, z)), 0.004)
            pts.append(p)
        G.put(bm, G.strap(pts, 0.032, 0.004, lambda p: Vector((0, 1, 0))), 0)
    p, n = G.on_surface(bpt, Vector((0.0, 0.35, zw + 0.16)), 0.009)
    G.put(bm, G.box(0.03, 0.006, 0.03), 1, Matrix.Translation(p) @ Matrix.Rotation(math.radians(45), 4, "Y"))
    bal = G.link("guard13_baldric", bm, ["M_leather", "M_brass"]); G.smart_uv(bal)
    bm = bmesh.new()
    for sx in (-1, 1):
        c = Vector((sx * 0.12, cy + 0.11, zn - 0.035))
        G.put(bm, G.cyl(0.024, 0.008, 18), 0, Matrix.Translation(c) @ Matrix.Rotation(math.radians(80), 4, "X"))
        G.put(bm, G.torus(0.018, 0.003, 18, 4), 0, Matrix.Translation(c + Vector((0, 0.005, 0))) @ Matrix.Rotation(math.radians(80), 4, "X"))
    G.link("guard13_clasps", bm, ["M_brass"])
    # ---- 皮帶＋右腰小包 ----
    E = G.ring_around(gb, zw - 0.03)
    bm = bmesh.new()
    G.band(bm, E, zw - 0.01, zw - 0.05, 0, off=0.012, thick=0.006, n=32)
    G.put(bm, G.box(0.05, 0.01, 0.048), 1, Matrix.Translation((E[0] - 0.02, E[1] + E[3] + 0.018, zw - 0.03)))
    px, py = E[0] + E[2] * 0.8, E[1] + E[3] * 0.6 + 0.03
    G.put(bm, G.box(0.10, 0.05, 0.10), 2, Matrix.Translation((px, py, zw - 0.11)) @ Matrix.Rotation(math.radians(40), 4, "Z"))
    G.put(bm, G.box(0.104, 0.012, 0.06), 2, Matrix.Translation((px + 0.014, py + 0.022, zw - 0.085)) @ Matrix.Rotation(math.radians(40), 4, "Z"))
    G.put(bm, G.torus(0.01, 0.003, 10, 4), 1, Matrix.Translation((px + 0.02, py + 0.035, zw - 0.105)) @ Matrix.Rotation(math.radians(40), 4, "Z") @ Matrix.Rotation(math.radians(90), 4, "X"))
    belt = G.link("guard13_belt", bm, ["M_leather", "M_brass", "M_pouch"]); G.smart_uv(belt)
    # ---- 劍＋劍鞘（左腰，劍柄朝前上）----
    hilt_top = Vector((-0.19, 0.17, zw + 0.06))
    tip = Vector((-0.27, -0.12, zk - 0.02))
    axis = (tip - hilt_top).normalized()
    rot = axis.to_track_quat("-Z", "Y").to_matrix().to_4x4()
    GRIP, BLADE = 0.16, 0.78
    bm = bmesh.new()
    G.put(bm, G.sphere(0.02, 10, 8), 1, Matrix.Translation((0, 0, -0.01)))
    G.put(bm, G.cyl(0.014, GRIP, 10, 0.013), 2, Matrix.Translation((0, 0, -0.02 - GRIP / 2)))
    G.put(bm, G.box(0.19, 0.024, 0.02), 1, Matrix.Translation((0, 0, -0.02 - GRIP - 0.01)))
    z0 = -0.02 - GRIP - 0.02
    L = BLADE + 0.02
    sb = G.cyl(0.028, L, 12, 0.017); bmesh.ops.scale(sb, vec=(1.0, 0.45, 1.0), verts=sb.verts)
    G.put(bm, sb, 0, Matrix.Translation((0, 0, z0 - L / 2)))
    for zz, hh in ((z0 - 0.03, 0.05), (z0 - L + 0.05, 0.09)):
        m = G.cyl(0.031 if zz > z0 - 0.5 else 0.021, hh, 12); bmesh.ops.scale(m, vec=(1.0, 0.5, 1.0), verts=m.verts)
        G.put(bm, m, 1, Matrix.Translation((0, 0, zz)))
    sword = G.link("guard13_sword", bm, ["M_leather", "M_steel", "M_grip"])
    sword.matrix_world = Matrix.Translation(hilt_top) @ rot
    G.smart_uv(sword)
    # 劍鞘吊帶（從皮帶左側）
    # ---- 長槍：斜背在背上（槍頭在右肩上方、槍尾在左小腿後）----
    ckl = bpy.data.objects["guard13_cloak"]
    ys = sorted((ckl.matrix_world @ v.co).y for v in ckl.data.vertices if abs((ckl.matrix_world @ v.co).x) < 0.10 and zw < (ckl.matrix_world @ v.co).z < zn)
    yb = ys[max(0, len(ys) // 20)]          # 背後最外面（取 5% 分位，避開雜點）
    top = Vector((0.24, yb - 0.035, zn + 0.55))
    bot = Vector((-0.22, yb - 0.035, zk - 0.10))
    ax = (top - bot); Ls = ax.length; axn = ax.normalized()
    rot = axn.to_track_quat("Z", "Y").to_matrix().to_4x4()
    bm = bmesh.new()
    G.put(bm, G.cyl(0.016, Ls - 0.30, 10, 0.015), 0, Matrix.Translation((0, 0, (Ls - 0.30) / 2)))
    G.put(bm, G.cyl(0.018, 0.05, 10, 0.008), 1, Matrix.Translation((0, 0, -0.02)))
    G.put(bm, G.cyl(0.018, 0.04, 10), 1, Matrix.Translation((0, 0, Ls - 0.30)))
    G.put(bm, G.box(0.11, 0.018, 0.018), 1, Matrix.Translation((0, 0, Ls - 0.27)))
    for sx in (-1, 1):
        G.put(bm, G.sphere(0.013, 8, 6), 1, Matrix.Translation((sx * 0.058, 0, Ls - 0.27)))
    head = bmesh.new()
    vs = [head.verts.new(p) for p in ((0, 0, 0), (0.028, 0, 0.06), (0, 0.006, 0.06), (-0.028, 0, 0.06), (0, -0.006, 0.06), (0, 0, 0.27))]
    for a, b, c_ in ((0, 1, 2), (0, 2, 3), (0, 3, 4), (0, 4, 1), (5, 2, 1), (5, 3, 2), (5, 4, 3), (5, 1, 4)):
        head.faces.new((vs[a], vs[b], vs[c_]))
    G.put(bm, head, 2, Matrix.Translation((0, 0, Ls - 0.25)))
    spear = G.link("guard13_spear", bm, ["M_wood", "M_steel", "M_blade"])
    spear.matrix_world = Matrix.Translation(bot) @ rot
    G.smart_uv(spear)
    # 背槍的扣環（掛在披風外）
    bm = bmesh.new()
    for f_ in (0.32, 0.55):
        p = bot.lerp(top, f_)
        G.put(bm, G.torus(0.024, 0.006, 12, 4), 0, Matrix.Translation(p) @ axn.to_track_quat("Z", "Y").to_matrix().to_4x4())
    o = G.link("guard13_spearring", bm, ["M_leather"])
    G.join(spear, [o])


def rig_setup(L):
    zw = L["spine_01"].z; zs = L["upperarm_l"].z
    gs = ["cloth_tunic_front_L", "cloth_tunic_front_R", "cloth_tunic_back_L", "cloth_tunic_back_R"]
    chains = [dict(name=n, obj="gambeson", parent="pelvis", deg=d, ztop=zw - 0.10, nseg=3, width=12) for n, d in zip(gs, (335, 25, 205, 155))]
    cl = ["cloth_cloak_L", "cloth_cloak_C", "cloth_cloak_R"]
    chains += [dict(name=n, obj="cloak", parent="spine_03", deg=d, ztop=zs - 0.04, nseg=4, width=12) for n, d in zip(cl, (220, 180, 140))]
    return dict(chains=chains,
                chain_blend=[dict(obj="gambeson", ztop=zw - 0.07, fade=0.12, chains=gs, width=70),
                             dict(obj="mail", ztop=zw - 0.07, fade=0.12, chains=gs[:2], width=60),
                             dict(obj="cloak", ztop=zs - 0.02, fade=0.15, chains=cl, width=75)])


def paint_quilt(C):
    """絎縫：斜向菱格縫線（依 3D 位置），格子中間微亮。"""
    np = C.np
    n = C.noise(C.res, 64, 41, 4)
    col = C.base[None, None, :] * (0.85 + 0.25 * n[..., None])
    s = C.phi * np.maximum(np.hypot(C.X, C.Y - C.L["pelvis"].y), 0.1)
    Z = C.Z
    d = 0.05
    a = ((s + Z) / d) % 1.0; b = ((s - Z) / d) % 1.0
    line = (np.minimum(a, 1 - a) < 0.05) | (np.minimum(b, 1 - b) < 0.05)
    puff = (1 - np.abs(a - 0.5) * 2) * (1 - np.abs(b - 0.5) * 2)
    col = col * (0.85 + 0.3 * puff[..., None])
    col = np.where(line[..., None], col * 0.55, col)
    return dict(col=col)
