# 05 賣花少女：十幾歲東亞少女（約 155 cm）、深棕長辮（一條垂在背後）、髮側小花、雀斑；
#    米白泡泡短袖上衣（袖口蕾絲）、灰綠碎花吊帶連身裙（及小腿）、米白碎花圍裙（蕾絲邊）、棕色腰帶前後打蝴蝶結、
#    愛心金項鍊、棕色短靴（扣帶）、左手提花籃
# 概念圖：assets/concept/characters-v5/05-flower-girl-turnaround.jpg、05-flower-girl-details.jpg
import math
CFG = dict(
    file="05-flower-girl",
    name="flower05",
    macro={"gender": 0.0, "age": 0.30, "muscle": 0.4, "weight": 0.40, "proportions": 0.6,
           "height": 0.3, "cupsize": 0.3, "firmness": 0.6,
           "race": {"asian": 0.85, "caucasian": 0.15, "african": 0.0}},
    height_m=1.55,
    proxy="proxymeshes/female1605/female1605.proxy",
    targets={
        "asym/asym-mouth-1-r": 0.06, "asym/asym-brown-1-l": 0.2,
        "head/head-round": 0.25, "head/head-age-decr": 0.2,
        "eyes/l-eye-scale-incr": 0.45, "eyes/r-eye-scale-incr": 0.45,
        "nose/nose-scale-horiz-decr": 0.15, "nose/nose-point-up": 0.15,
        "mouth/mouth-lowerlip-volume-incr": 0.15, "mouth/mouth-scale-horiz-decr": 0.1,
        "chin/chin-width-decr": 0.15,
    },
    eye_small=0.965, brow_lift=(0.0012, 0.0006, 0.0004),
    skin="skins/young_asian_female/young_asian_female.mhmat",
    eyes="eyes/low-poly/low-poly.mhclo",
    eyebrows="eyebrows/eyebrow011/eyebrow011.mhclo",
    eyelashes="eyelashes/eyelashes02/eyelashes02.mhclo",
    hair="hair/elvs_french_braid_variation/elvs_french_braid_variation.mhclo",
    hair_cards=[],
    hair_card_push=1.015,
    hair_gen=dict(n=320, seed=6, len=(0.035, 0.07), width=(0.014, 0.024), segs=3,
                  min_z={"front": 1.49, "side": 1.47, "back": 1.38}, root_min_z=1.38,
                  tilt=10, jitter=10, layers=(0.002, 0.004, 0.006), lift=0.002, part_x=0.0, taper=0.7,
                  free_dist=0.2, free_front=0.2, part_side=0.6, part_fwd=-0.9, flow_back=2.0, face_guard=(1.47, 0.06, 0.0)),
    hair_tris=5000,
    rig="game_engine",
    head_z=1.30, head_keep_z=1.30,
    face_z=1.44,
    actions=["idle", "walk", "wave", "talk", "lean_out"],
    walk_frames=24, walk_speed=1.3, gait_front=0.20,
    arm_amp_l=0.35, grip_l=55,
    hand_props=[dict(obj="basket", bone="hand_l", along=0.075, palm=-0.01)],
    preview_pose="idle",
    preview_views=["front", "q34", "face", "walk"],
    face_moles=[(-0.03, -0.05, 0.0007)],
    face_freckles=(70, 5),
    face_clean=0.6, face_even=0.2, face_sharpen=0.6, face_pores=0.02,
    face_tone=(1.03, 1.0, 0.98), lip_tint=(0.66, 0.36, 0.34), face_rough=0.45,
    brow_tex=dict(alpha=1.3, color=(0.07, 0.05, 0.035)),
    eye_iris=(0.24, 0.14, 0.07), eye_sclera=0.9,
    hair_color=(0.055, 0.036, 0.026), hair_spec=(0.11, 0.08, 0.055), hair_base_rough=0.68, hair_card_rough=0.5, hair_base_band=0.4,
    cover_dist_low=0.30,
    cover_skip=["basket"],
    hide_bones=["foot_l", "foot_r", "ball_l", "ball_r"],
    rigid={"sash": "pelvis", "necklace": "spine_03", "flowers_hair": "head", "basket": "hand_l"},
    decimate_tiers=[["boots", "blouse"], ["dress", "apron", "sash", "basket"]],
    materials={
        "M_dress": dict(color=(0.30, 0.37, 0.27), rough=0.88, normal="weave", nscale=50, nstr=0.6, sheen=0.25, paint="paint_floral", on="dress", res=2048),
        "M_dress_top": dict(color=(0.30, 0.37, 0.27), rough=0.88, normal="weave", nscale=40, nstr=0.6, sheen=0.25, paint="paint_floral", on="dress", res=1024),
        "M_dress_in": dict(color=(0.22, 0.27, 0.20), rough=0.9),
        "M_apron": dict(color=(0.70, 0.64, 0.54), rough=0.88, normal="weave", nscale=40, nstr=0.6, sheen=0.2, paint="paint_floral_small", on="apron", res=1024),
        "M_lace": dict(color=(0.82, 0.77, 0.66), rough=0.9, alpha="lace"),
        "M_blouse": dict(color=(0.70, 0.65, 0.55), rough=0.85, normal="weave", nscale=40, nstr=0.8, sheen=0.3, tex="noise", cells=40),
        "M_sash": dict(color=(0.30, 0.16, 0.08), rough=0.75, normal="leather", nstr=0.5, tex="leather", seed=61),
        "M_boot": dict(color=(0.29, 0.155, 0.08), rough=0.5, normal="leather", nstr=0.7, tex="leather", seed=63),
        "M_gold": dict(color=(0.75, 0.55, 0.28), rough=0.3, metal=1.0),
        "M_gem": dict(color=(0.45, 0.25, 0.55), rough=0.15),
        "M_basket": dict(color=(0.45, 0.30, 0.15), rough=0.8, normal="weave", nscale=6, nstr=1.2, tex="noise", cells=50, seed=71),
        "M_petal_pink": dict(color=(0.78, 0.30, 0.45), rough=0.6, sheen=0.3),
        "M_petal_purple": dict(color=(0.45, 0.30, 0.65), rough=0.6, sheen=0.3),
        "M_petal_white": dict(color=(0.86, 0.85, 0.80), rough=0.6),
        "M_flower_c": dict(color=(0.85, 0.62, 0.12), rough=0.6),
        "M_leaf": dict(color=(0.14, 0.30, 0.10), rough=0.6),
    },
)


def clothes(G):
    from mathutils import Vector
    zw = G.Z("spine_02"); zn = G.Z("neck_01"); cy = G.H("spine_03").y
    zk = G.Z("calf_l"); za = G.Z("foot_l")
    T_ = G.TORSO
    # 1) 上衣（方領）＋泡泡短袖（到手肘）＋袖口蕾絲
    def bl_pred(c, ds):
        if not G.majority(ds, T_) or c.z < zw - 0.04 or c.z > zn + 0.01:
            return False
        if c.y > cy and abs(c.x) < 0.075 and c.z > zn - 0.085:
            return False
        if c.y <= cy and abs(c.x) < 0.065 and c.z > zn - 0.05:
            return False
        return True
    blouse = G.shell("flower05_blouse", bl_pred, 0.006)
    parts = []; laces = []
    for s in ("l", "r"):
        def up_r(f, rb):
            if f < 0.78: return rb + 0.010 + 0.014 * math.sin(math.pi * max(0.0, f) / 0.78)
            return rb + 0.008
        up = G.tube("flower05_puff_" + s, "upperarm_" + s, -0.08, 0.92, up_r, n=16, rings=10)
        parts.append(up)
        lc = G.tube("flower05_lace_" + s, "upperarm_" + s, 0.90, 1.02, lambda f, rb: rb + 0.010 + 0.10 * (f - 0.9), n=16, rings=2)
        for i, l in enumerate(lc.data.uv_layers[0].data):
            pass
        laces.append(lc)
    # 2) 吊帶裙上身（方領、肩帶）
    def bod_pred(c, ds):
        if not G.majority(ds, T_) or c.z < zw - 0.03:
            return False
        ax = abs(c.x)
        top = (1.12 if c.y > cy else 1.15) if ax < 0.07 else (1.24 if ax < 0.10 else 1.13)
        return c.z < top
    bod = G.shell("flower05_bodice", bod_pred, 0.012)
    # 3) 裙子（及小腿）
    sk = G.skirt("flower05_skirt", zw - 0.01, lambda phi: zk - 0.10 + 0.01 * math.cos(phi), rows=18, cols=44,
                 add_top=0.02, flare=0.17, flare_y=0.13, ruffle=0.02, push_out=0.03)
    G.pin_rows(sk, 2, 1)
    # 4) 圍裙（前片，到裙長 3/4）＋下緣蕾絲
    ap = G.skirt("flower05_apron", zw - 0.015, lambda phi: zk + 0.02, rows=12, cols=16, arc=(math.radians(-62), math.radians(62)),
                 add_top=0.034, flare=0.10, flare_y=0.10, ruffle=0.015, push_out=0.045)
    G.pin_rows(ap, 2, 1)
    # 5) 短靴
    boots = G.shell("flower05_boots", lambda c, ds: G.majority(ds, G.LEGS | G.FEET) and c.z < za + 0.12, 0.011)
    G.flatten_feet(boots)
    # ---- 模擬 ----
    G.collider(G.S["proxy"], 0.012)
    G.cloth(sk, frames=40, mass=0.28, tension=14, bend=0.5)
    G.collider(sk, 0.006); G.collider(bod, 0.006)
    G.cloth(ap, frames=40, mass=0.22, tension=14, bend=0.5)
    G.uncollide([G.S["proxy"], sk, bod])
    G.smooth(sk, 0.3, 2); G.smooth(ap, 0.3, 2)
    apl = G.fringe(ap, 0.035, name="flower05_apronlace")
    for o in (blouse, bod, boots):
        G.smart_uv(o)
    G.subsurf(boots, 1); G.smart_uv(boots)
    G.mats(sk, ["M_dress", "M_dress_in", "M_dress_in"]); G.solidify(sk, 0.004)
    G.mats(bod, ["M_dress_top", "M_dress_in", "M_dress_in"]); G.solidify(bod, 0.003)
    G.mats(ap, ["M_apron", "M_apron", "M_apron"]); G.solidify(ap, 0.003)
    G.mats(apl, ["M_lace"]); G.join(ap, [apl])
    for o in [blouse] + parts:
        G.mats(o, ["M_blouse", "M_blouse", "M_blouse"])
    for o in laces:
        G.mats(o, ["M_lace"])
    G.solidify(blouse, 0.002, rim=False)
    G.join(blouse, parts + laces)
    G.join(bod, [sk]); bod.name = "flower05_dress"
    G.mats(boots, ["M_boot"])
    for o in (blouse, bod, ap, boots):
        for g in list(o.vertex_groups):
            o.vertex_groups.remove(g)
        for p in o.data.polygons:
            p.use_smooth = True


def flower(G, bm, center, normal, r, petal_mat, n=5):
    """小花：n 片花瓣（扁球）＋花心。"""
    from mathutils import Vector, Matrix
    import bmesh
    q = normal.to_track_quat("Z", "Y").to_matrix().to_4x4()
    for k in range(n):
        a = 2 * math.pi * k / n
        pt = G.sphere(r * 0.55, 5, 3); bmesh.ops.scale(pt, vec=(1.0, 0.6, 0.25), verts=pt.verts)
        G.put(bm, pt, petal_mat, Matrix.Translation(center) @ q @ Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((r * 0.6, 0, 0)))
    G.put(bm, G.sphere(r * 0.3, 4, 3), 3, Matrix.Translation(center + normal * r * 0.1))


def props(G):
    import bpy, bmesh, random
    from mathutils import Vector, Matrix
    zw = G.Z("spine_02"); zn = G.Z("neck_01")
    dress = bpy.data.objects["flower05_dress"]
    E = G.ring_around(dress, zw - 0.005)
    MATS = ["M_petal_pink", "M_petal_purple", "M_petal_white", "M_flower_c", "M_leaf", "M_basket"]
    # 腰帶：一圈＋前右蝴蝶結＋後面蝴蝶結（長帶尾）
    bm = bmesh.new()
    G.band(bm, E, zw + 0.02, zw - 0.02, 0, off=0.01, thick=0.004, n=32)
    for (px, back, tail) in ((0.07, False, 0.16), (0.0, True, 0.30)):
        yy = (E[1] - E[3] - 0.018) if back else (E[1] + E[3] * math.sqrt(max(0.0, 1 - (px / (E[2] + 0.01)) ** 2)) + 0.016)
        bp = Vector((px, yy, zw))
        sgn = -1 if back else 1
        for sx in (-1, 1):
            loop = G.torus(0.03, 0.009, 12, 6); bmesh.ops.scale(loop, vec=(1.0, 0.35, 0.65), verts=loop.verts)
            G.put(bm, loop, 0, Matrix.Translation(bp + Vector((0.032 * sx, 0.006 * sgn, 0.004))) @ Matrix.Rotation(math.radians(90), 4, "X"))
            pts = [bp + Vector((0.008 * sx + 0.012 * sx * k / 5, 0.01 * sgn * (1 + k * 0.4), -tail * k / 5)) for k in range(6)]
            G.put(bm, G.strap(pts, 0.035, 0.003, lambda p, sgn=sgn: Vector((0, sgn, 0))), 0)
        G.put(bm, G.sphere(0.014, 8, 6), 0, Matrix.Translation(bp + Vector((0, 0.006 * sgn, 0))))
    sash = G.link("flower05_sash", bm, ["M_sash"])
    G.smart_uv(sash)
    # 愛心金項鍊
    bm = bmesh.new()
    c = G.H("neck_01")
    pts = []
    for i in range(33):
        a = 2 * math.pi * i / 32
        r = 0.056; drop = 0.06 * max(0.0, math.cos(a)) ** 2
        pts.append(Vector((c.x + r * math.sin(a), c.y + 0.004 + r * 1.05 * math.cos(a), zn + 0.008 - drop)))
    G.put(bm, G.strap(pts, 0.002, 0.0015), 0)
    tip = pts[0]
    for sx in (-1, 1):
        lobe = G.sphere(0.0055, 8, 6)
        G.put(bm, lobe, 0, Matrix.Translation((tip.x + 0.0045 * sx, tip.y + 0.004, tip.z - 0.008)))
    tri = G.cyl(0.0085, 0.004, 3); G.put(bm, tri, 0, Matrix.Translation((tip.x, tip.y + 0.004, tip.z - 0.013)) @ Matrix.Rotation(math.radians(90), 4, "X") @ Matrix.Rotation(math.radians(-90), 4, "Z"))
    G.put(bm, G.sphere(0.004, 6, 4), 1, Matrix.Translation((tip.x, tip.y + 0.008, tip.z - 0.01)))
    neck = G.link("flower05_necklace", bm, ["M_gold", "M_gem"])
    # 髮側小花（兩側太陽穴上方）
    hair = bpy.data.objects["flower05_hair"]; ht = G.bvh_of(hair)
    hb = G.S["rig"].data.bones["head"]; hc = hb.head_local.lerp(hb.tail_local, 0.5)
    bm = bmesh.new(); rr = random.Random(3)
    for sx in (-1, 1):
        base = Vector((sx * 0.075, hc.y + 0.02, hc.z + 0.03))
        for k in range(6):
            p0 = base + Vector((rr.uniform(-0.01, 0.01), rr.uniform(-0.03, 0.02), rr.uniform(-0.025, 0.025)))
            p, n = G.on_surface(ht, p0, 0.006)
            flower(G, bm, p, n, rr.uniform(0.009, 0.014), rr.choice((0, 1, 2)))
    fh = G.link("flower05_flowers_hair", bm, MATS)
    # 靴子扣帶
    boots = bpy.data.objects["flower05_boots"]
    za = G.Z("foot_l")
    bm = bmesh.new()
    for sx in (-1, 1):
        cx, cy_, rx, ry = G.ring_around(boots, za + 0.05, xsign=sx)
        t = G.torus(1.0, 0.009, 16, 4); bmesh.ops.scale(t, vec=(rx + 0.004, ry + 0.004, 0.5), verts=t.verts)
        G.put(bm, t, 0, Matrix.Translation((cx, cy_, za + 0.05)) @ Matrix.Rotation(math.radians(-12), 4, "X"))
        G.put(bm, G.box(0.006, 0.02, 0.02), 1, Matrix.Translation((cx + sx * (rx + 0.008), cy_, za + 0.05)))
    bs = G.link("flower05_bootstrap", bm, ["M_sash", "M_gold"])
    # 花籃（之後在 animate 步驟擺到左手；這裡以握把頂端為原點、直立）
    bm = bmesh.new()
    prof = [(0.075, -0.30), (0.088, -0.29), (0.105, -0.24), (0.118, -0.18), (0.122, -0.155)]
    body_ = G.lathe(prof, seg=20, cap_bottom=True)
    bmesh.ops.solidify(body_, geom=body_.faces[:], thickness=0.006)
    G.put(bm, body_, 5)
    G.put(bm, G.torus(0.124, 0.007, 20, 5), 5, Matrix.Translation((0, 0, -0.155)))
    hd = G.torus(0.115, 0.008, 18, 5)
    bmesh.ops.delete(hd, geom=[v for v in hd.verts if v.co.y < -0.01], context="VERTS")
    G.put(bm, hd, 5, Matrix.Translation((0, 0, -0.155 + 0.0)) @ Matrix.Rotation(math.radians(90), 4, "Y") @ Matrix.Rotation(math.radians(90), 4, "X"))
    # 花：上面一團
    for k in range(20):
        a = rr.uniform(0, 2 * math.pi); r = rr.uniform(0, 0.09)
        p = Vector((r * math.cos(a), r * math.sin(a), -0.17 + rr.uniform(0.0, 0.07) * (1 - r / 0.12)))
        flower(G, bm, p, Vector((0.25 * math.cos(a) * r / 0.09, 0.25 * math.sin(a) * r / 0.09, 1)).normalized(), rr.uniform(0.012, 0.022), rr.choice((0, 0, 1, 1, 2)))
    for k in range(14):
        a = rr.uniform(0, 2 * math.pi); r = rr.uniform(0.02, 0.1)
        lf = G.sphere(0.012, 6, 4); bmesh.ops.scale(lf, vec=(1.0, 0.35, 0.12), verts=lf.verts)
        G.put(bm, lf, 4, Matrix.Translation((r * math.cos(a), r * math.sin(a), -0.165)) @ Matrix.Rotation(a, 4, "Z") @ Matrix.Rotation(math.radians(30), 4, "Y"))
    basket = G.link("flower05_basket", bm, MATS)
    G.smart_uv(basket); G.smart_uv(sash)


def rig_setup(L):
    zw = L["spine_02"].z; zn = L["neck_01"].z
    sk = ["cloth_skirt_front_L", "cloth_skirt_front_R", "cloth_skirt_side_L", "cloth_skirt_side_R", "cloth_skirt_back_L", "cloth_skirt_back_R"]
    chains = [dict(name=n, obj="dress", parent="pelvis", deg=d, ztop=zw - 0.07, nseg=4, width=9) for n, d in zip(sk, (330, 30, 270, 90, 210, 150))]
    ap = ["cloth_apron_front_L", "cloth_apron_front_R"]
    chains += [dict(name=n, obj="apron", parent="pelvis", deg=d, ztop=zw - 0.06, nseg=3, width=12) for n, d in zip(ap, (338, 22))]
    chains += [dict(name="cloth_braid", obj="hair", parent="head", deg=180, ztop=zn + 0.02, nseg=4, width=25)]
    return dict(chains=chains,
                chain_blend=[dict(obj="dress", ztop=zw - 0.04, fade=0.14, chains=sk, width=70),
                             dict(obj="apron", ztop=zw - 0.04, fade=0.12, chains=ap, width=60),
                             dict(obj="hair", ztop=zn + 0.03, fade=0.06, chains=["cloth_braid"], width=60)])


def _flowers(C, scale, dens, seed, pal):
    np = C.np
    X, Z = C.X, C.Z
    col = C.base[None, None, :] * (0.85 + 0.25 * C.noise(C.res, 48, seed, 4)[..., None])
    rng = np.random.default_rng(seed)
    # 依 3D 位置撒花：用 (phi, z) 的格子，每格一朵、隨機偏移
    phi = C.phi
    rr_ = np.hypot(X, C.Y - C.L["pelvis"].y)
    s = phi * np.maximum(rr_, 0.12)           # 沿圓周的弧長（公尺）
    gx = np.floor(s / dens).astype(int); gz = np.floor(Z / dens).astype(int)
    h = (gx * 73856093 ^ gz * 19349663) & 0xffff
    ox = ((h % 97) / 97.0 - 0.5) * dens * 0.6; oz = (((h // 97) % 89) / 89.0 - 0.5) * dens * 0.6
    sz = scale * (0.6 + 0.8 * ((h // 13) % 31) / 31.0)
    cx = (gx + 0.5) * dens + ox; cz = (gz + 0.5) * dens + oz
    dx = s - cx; dz = Z - cz
    r = np.hypot(dx, dz); a = np.arctan2(dz, dx)
    petal = r < sz * (0.55 + 0.45 * np.abs(np.cos(a * 2.5 + (h % 7))))
    center = r < sz * 0.22
    keep = ((h // 7) % 3) != 0
    pc = np.array(pal)[(h // 3) % len(pal)]
    col = np.where((petal & keep)[..., None], pc * (0.8 + 0.4 * (1 - r / np.maximum(sz, 1e-4)))[..., None], col)
    col = np.where((center & keep)[..., None], np.array([0.78, 0.62, 0.25]), col)
    # 葉子：花旁邊的小橢圓
    lx = dx - sz * 1.3; lz = dz + sz * 0.4
    leaf = (np.hypot(lx / 1.8, lz) < sz * 0.3) & keep & ~petal
    col = np.where(leaf[..., None], np.array([0.20, 0.30, 0.16]), col)
    return col


def paint_floral(C):
    return dict(col=_flowers(C, 0.026, 0.085, 5, [(0.55, 0.36, 0.62), (0.72, 0.42, 0.58), (0.62, 0.50, 0.70)]))


def paint_floral_small(C):
    return dict(col=_flowers(C, 0.016, 0.05, 9, [(0.60, 0.40, 0.62), (0.74, 0.46, 0.58)]))
