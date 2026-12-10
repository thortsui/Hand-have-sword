# 03 她（主角的未婚妻）：20 多歲東亞女性、深棕長捲髮、紅色平民洋裝（米白內襯長袖＋紅色馬甲上身＋長裙）＋紅棕針織流蘇披肩、皮帶＋小皮包、短靴、項鍊
# 概念圖：assets/concept/characters-v5/03-fiancee-turnaround.jpg、03-fiancee-details.jpg
import math
CFG = dict(
    file="03-fiancee",
    name="fiancee03",
    macro={"gender": 0.0, "age": 0.45, "muscle": 0.42, "weight": 0.42, "proportions": 0.75,
           "height": 0.42, "cupsize": 0.45, "firmness": 0.55,
           "race": {"asian": 0.85, "caucasian": 0.15, "african": 0.0}},
    height_m=1.62,
    proxy="proxymeshes/female1605/female1605.proxy",
    targets={
        "asym/asym-mouth-1-l": 0.08,
        "asym/asym-jaw-1-r": 0.06,
        "head/head-oval": 0.35,
        "head/head-fat-decr": 0.35,
        "cheek/l-cheek-volume-decr": 0.25, "cheek/r-cheek-volume-decr": 0.25,
        "chin/chin-width-decr": 0.2,
        "eyes/l-eye-scale-incr": 0.35, "eyes/r-eye-scale-incr": 0.35,
        "eyes/l-eye-corner2-up": 0.15, "eyes/r-eye-corner2-up": 0.15,
        "nose/nose-point-width-decr": 0.3,
        "nose/nose-flaring-decr": 0.3,
        "nose/nose-scale-horiz-decr": 0.15,
        "mouth/mouth-lowerlip-volume-incr": 0.1,
        "mouth/mouth-angles-up": 0.1,
    },
    eye_small=0.965,                       # 右眼小 3.5%
    brow_lift=(0.0012, 0.0006, 0.0005),    # 左眉略高
    skin="skins/young_asian_female/young_asian_female.mhmat",
    eyes="eyes/low-poly/low-poly.mhclo",
    eyebrows="eyebrows/eyebrow010/eyebrow010.mhclo",
    eyelashes="eyelashes/eyelashes02/eyelashes02.mhclo",
    hair="hair/long01/long01.mhclo",
    hair_cards=[],
    hair_card_push=1.015,
    hair_gen=dict(n=520, seed=5, len=(0.16, 0.34), width=(0.018, 0.03), segs=6,
                  min_z={"front": 1.555, "side": 1.18, "back": 1.06}, root_min_z=1.40,
                  tilt=12, jitter=12, layers=(0.003, 0.006, 0.010), lift=0.004, part_x=0.0, taper=0.6,
                  free_dist=0.08, free_front=0.2, side_out=0.35, face_guard=(1.56, 0.072, 0.0), part_side=1.2, part_fwd=-0.2),
    hair_tris=4500,
    rig="game_engine",
    head_z=1.36,
    head_keep_z=1.36,
    face_z=1.50,
    actions=["idle", "walk", "wave", "talk", "lean_out"],
    walk_frames=25,
    preview_views=["front", "q34", "face", "walk"],
)

CFG.update(
    # 臉
    face_moles=[(0.041, -0.045, 0.0010), (-0.028, -0.085, 0.0008)],
    face_clean=0.7, face_even=0.25, face_sharpen=0.6, face_pores=0.025,
    face_tone=(1.03, 1.0, 0.98), lip_tint=(0.62, 0.30, 0.29), face_rough=0.44,
    brow_tex=dict(alpha=1.4, color=(0.05, 0.035, 0.028)),
    eye_iris=(0.20, 0.11, 0.06), eye_sclera=0.9,
    hair_color=(0.065, 0.042, 0.030), hair_spec=(0.12, 0.085, 0.06), hair_wave=2.5, hair_wave_freq=1.6,
    hair_base_rough=0.7, hair_card_rough=0.5, hair_base_band=0.35,
    # 匯出減面：先減靴子、內襯，再減其他
    decimate_tiers=[["boots", "chemise"], ["dress", "shawl", "belt", "pouch"]],
    cover_dist_low=0.35,
    hide_bones=["foot_l", "foot_r", "ball_l", "ball_r"],
    rigid={"belt": "pelvis", "pouch": "pelvis", "necklace": "spine_03"},
    materials={
        "M_skirt": dict(color=(0.30, 0.035, 0.04), rough=0.88, normal="weave", nscale=55, nstr=0.6, sheen=0.3,
                        sheen_tint=(0.6, 0.3, 0.3), paint="paint_skirt", on="dress", res=2048),
        "M_bodice": dict(color=(0.30, 0.035, 0.04), rough=0.85, normal="weave", nscale=45, nstr=0.6, sheen=0.3,
                         sheen_tint=(0.6, 0.3, 0.3), paint="paint_bodice", on="dress", res=1024),
        "M_dress_in": dict(color=(0.20, 0.03, 0.035), rough=0.9, normal="weave", nscale=50, nstr=0.4),
        "M_chemise": dict(color=(0.62, 0.56, 0.45), rough=0.85, normal="weave", nscale=40, nstr=0.7, sheen=0.25, tex="noise", cells=40),
        "M_shawl": dict(color=(0.30, 0.095, 0.065), rough=0.95, normal="knit", nscale=14, nstr=1.0, sheen=0.5,
                        sheen_tint=(0.8, 0.5, 0.4), tex="noise", cells=60, seed=9),
        "M_fringe": dict(color=(0.30, 0.095, 0.065), rough=0.95, alpha="fringe"),
        "M_boot": dict(color=(0.17, 0.095, 0.055), rough=0.55, normal="leather", nstr=0.7, tex="leather", seed=41),
        "M_belt": dict(color=(0.15, 0.085, 0.05), rough=0.6, normal="leather", nstr=0.8, tex="leather", seed=43),
        "M_pouch": dict(color=(0.19, 0.105, 0.06), rough=0.55, normal="leather", nstr=0.8, tex="leather", seed=47),
        "M_brass": dict(color=(0.55, 0.42, 0.24), rough=0.4, metal=0.9),
        "M_silver": dict(color=(0.62, 0.62, 0.64), rough=0.35, metal=1.0),
        "M_gem": dict(color=(0.40, 0.03, 0.03), rough=0.15),
        "M_cord": dict(color=(0.16, 0.10, 0.06), rough=0.8),
    },
)


# ======================= 衣服 =======================
def clothes(G):
    from mathutils import Vector
    zw = G.Z("spine_02")            # 洋裝腰線
    zn = G.Z("neck_01")
    cy = G.H("spine_03").y
    T_ = G.TORSO
    # 1) 米白內襯（上身）＋袖子（上臂、前臂蓬袖、袖口收緊＋荷葉邊）
    def chem_pred(c, ds):
        if not G.majority(ds, T_ | {"upperarm_l", "upperarm_r"}) or c.z < zw - 0.05 or c.z > zn + 0.01:
            return False
        if any(d in ("upperarm_l", "upperarm_r") for d in ds) and not G.majority(ds, T_):
            return False                      # 上臂另外用管子做（蓬袖）
        if c.y > cy and abs(c.x) < 0.085 and c.z > zn - 0.11:   # 前領口（方領）
            return False
        if c.y <= cy and abs(c.x) < 0.07 and c.z > zn - 0.05:
            return False
        return True
    chem = G.shell("fiancee03_chemise", chem_pred, 0.006)
    parts = []
    for s in ("l", "r"):
        up = G.tube("fiancee03_sleeveu_" + s, "upperarm_" + s, -0.08, 1.02, lambda f, rb: rb + 0.012 + 0.006 * math.sin(math.pi * max(0, min(1, f))), n=16, rings=8)
        def lo_r(f, rb):
            if f < 0.80: return rb + 0.012 + 0.012 * math.sin(math.pi * max(0.0, f) / 0.8)
            if f < 0.90: return rb + 0.007
            return rb + 0.008 + 0.022 * (f - 0.9) / 0.1          # 袖口荷葉邊往外開
        lo = G.tube("fiancee03_sleevel_" + s, "lowerarm_" + s, -0.06, 1.0, lo_r, n=16, rings=13)
        parts += [up, lo]
    # 2) 紅色馬甲上身（方領、寬肩帶）
    def bod_pred(c, ds):
        if not G.majority(ds, T_) or c.z < zw - 0.035:
            return False
        ax = abs(c.x)
        if c.y > cy:      # 前
            top = 1.205 if ax < 0.07 else (1.30 if ax < 0.115 else 1.22)
        else:             # 後
            top = 1.24 if ax < 0.07 else (1.30 if ax < 0.115 else 1.22)
        return c.z < top
    bod = G.shell("fiancee03_bodice", bod_pred, 0.013)
    # 3) 長裙（腰線以下，A 字、細褶）
    sk = G.skirt("fiancee03_skirt", zw - 0.01, lambda phi: 0.235 + 0.012 * math.cos(phi), rows=22, cols=48,
                 add_top=0.022, flare=0.20, flare_y=0.15, ruffle=0.03, push_out=0.03)
    G.pin(sk, lambda co: 1.0 if co.z > zw - 0.045 else (0.5 if co.z > zw - 0.08 else 0.0))
    # 4) 針織流蘇披肩（背後三角形垂到腰、前面開口）
    def shawl_len(phi):
        k = (1 - math.cos(phi)) / 2
        return 0.24 + 0.50 * k ** 1.4
    sh = G.cape("fiancee03_shawl", shawl_len, open_deg=78, rings=11, seg=40, collar=0.02, hmax=(0.06, 0.07), push=0.04)
    nx, ny, nz = sh["neck"]
    G.pin_rows(sh, 2, 1)
    # 5) 短靴
    za = G.Z("foot_l")
    boots = G.shell("fiancee03_boots", lambda c, ds: G.majority(ds, G.LEGS | G.FEET) and c.z < za + 0.14, 0.011)
    G.flatten_feet(boots)
    # ---- 模擬 ----
    G.collider(G.S["proxy"], 0.012)
    G.cloth(sk, frames=40, mass=0.3, tension=14, bend=0.5)
    G.collider(chem, 0.006); G.collider(bod, 0.006)
    for o in parts: G.collider(o, 0.006)
    G.cloth(sh, frames=55, mass=0.35, tension=12, bend=0.8, quality=8)
    G.uncollide([G.S["proxy"], chem, bod] + parts)
    G.smooth(sk, 0.3, 2); G.smooth(sh, 0.4, 2)
    fr = G.fringe(sh, 0.075, name="fiancee03_shawlfringe")
    # ---- UV、材質槽、厚度、合併 ----
    for o in (chem, bod, boots):
        G.smart_uv(o)
    G.subsurf(boots, 1); G.smart_uv(boots)
    G.mats(sk, ["M_skirt", "M_dress_in", "M_dress_in"]); G.solidify(sk, 0.004)
    G.mats(bod, ["M_bodice", "M_dress_in", "M_dress_in"]); G.solidify(bod, 0.003)
    G.mats(sh, ["M_shawl", "M_shawl", "M_shawl"]); G.solidify(sh, 0.007)
    G.mats(fr, ["M_fringe"])
    G.join(sh, [fr])
    for o in [chem] + parts:
        G.mats(o, ["M_chemise", "M_chemise", "M_chemise"])
    G.solidify(chem, 0.002, rim=False)
    G.join(chem, parts)
    G.join(bod, [sk]); bod.name = "fiancee03_dress"
    G.mats(boots, ["M_boot"])
    for o in (chem, bod, sh, boots):
        for g in list(o.vertex_groups):
            o.vertex_groups.remove(g)
        for p in o.data.polygons:
            p.use_smooth = True


# ======================= 配件 =======================
def props(G):
    from mathutils import Vector, Matrix
    import bmesh
    zw = G.Z("spine_02")
    import bpy
    dress = bpy.data.objects["fiancee03_dress"]
    E = G.ring_around(dress, zw - 0.02)
    # 腰帶（略斜，右邊低）＋ 扣環（前方偏左）＋ 垂下的帶尾
    bm = bmesh.new()
    G.band(bm, E, zw + 0.005, zw - 0.03, 0, off=0.008, thick=0.005, n=30, tilt=-0.012)
    fx = -0.03; fy = E[1] + E[3] + 0.014
    bk = G.box(0.034, 0.006, 0.04); G.put(bm, bk, 1, Matrix.Translation((fx, fy + 0.002, zw - 0.012)))
    ib = G.box(0.022, 0.008, 0.026); G.put(bm, ib, 0, Matrix.Translation((fx, fy + 0.004, zw - 0.012)))
    tail = [Vector((fx + 0.018, fy + 0.006, zw - 0.02 - 0.05 * k)) for k in range(7)]
    for k, p in enumerate(tail):
        p.y += 0.012 * k * 0.6
    G.put(bm, G.strap(tail, 0.028, 0.004), 0)
    belt = G.link("fiancee03_belt", bm, ["M_belt", "M_brass"])
    # 小皮包（右前腰）
    bm = bmesh.new()
    px, py = E[0] + E[2] * 0.75, E[1] + E[3] * 0.75 + 0.03
    body_ = G.box(0.10, 0.045, 0.09)
    G.put(bm, body_, 0, Matrix.Translation((px, py, zw - 0.085)) @ Matrix.Rotation(math.radians(35), 4, "Z"))
    flap = G.box(0.104, 0.01, 0.06)
    G.put(bm, flap, 0, Matrix.Translation((px + 0.013, py + 0.02, zw - 0.06)) @ Matrix.Rotation(math.radians(35), 4, "Z") @ Matrix.Rotation(math.radians(-8), 4, "X"))
    G.put(bm, G.box(0.012, 0.012, 0.024), 1, Matrix.Translation((px + 0.017, py + 0.03, zw - 0.09)) @ Matrix.Rotation(math.radians(35), 4, "Z"))
    for dx in (-0.03, 0.03):
        G.put(bm, G.box(0.012, 0.006, 0.07), 0, Matrix.Translation((px + dx * 0.8, py - 0.01 + dx * 0.5, zw - 0.01)) @ Matrix.Rotation(math.radians(35), 4, "Z"))
    pouch = G.link("fiancee03_pouch", bm, ["M_pouch", "M_brass"])
    # 項鍊：細繩一圈＋銀色葉形墜子＋紅寶石
    bm = bmesh.new()
    nz = G.Z("neck_01"); c = G.H("neck_01")
    pts = []
    for i in range(33):
        a = 2 * math.pi * i / 32
        r = 0.062; drop = 0.075 * max(0.0, math.cos(a)) ** 2
        pts.append(Vector((c.x + r * math.sin(a), c.y + 0.005 + r * 1.05 * math.cos(a), nz + 0.01 - drop)))
    G.put(bm, G.strap(pts, 0.003, 0.002), 0)
    pend = G.sphere(0.012, 10, 8); bmesh.ops.scale(pend, vec=(0.85, 0.35, 1.35), verts=pend.verts)
    tip = pts[0]
    G.put(bm, pend, 1, Matrix.Translation((tip.x, tip.y + 0.006, tip.z - 0.016)))
    gem = G.sphere(0.004, 8, 6)
    G.put(bm, gem, 2, Matrix.Translation((tip.x, tip.y + 0.011, tip.z - 0.012)))
    neck = G.link("fiancee03_necklace", bm, ["M_cord", "M_silver", "M_gem"])
    # 項鍊貼到身體前面（往外推到衣服或皮膚外）
    for o in (belt, pouch, neck):
        if not o.data.uv_layers:
            o.data.uv_layers.new(name="UVMap")
    G.smart_uv(belt); G.smart_uv(pouch)


# ======================= 布料鏈（依骨頭位置）=======================
def rig_setup(L):
    zw = L["spine_02"].z
    zs = L["upperarm_l"].z
    sk = ["cloth_skirt_front_L", "cloth_skirt_front_R", "cloth_skirt_side_L", "cloth_skirt_side_R", "cloth_skirt_back_L", "cloth_skirt_back_R"]
    degs = [330, 30, 270, 90, 210, 150]
    chains = [dict(name=n, obj="dress", parent="pelvis", deg=d, ztop=zw - 0.07, nseg=4, width=9) for n, d in zip(sk, degs)]
    sh = ["cloth_shawl_C", "cloth_shawl_L", "cloth_shawl_R"]
    chains += [dict(name=n, obj="shawl", parent="spine_03", deg=d, ztop=zs - 0.01, nseg=3, width=12) for n, d in zip(sh, (180, 232, 128))]
    return dict(chains=chains,
                chain_blend=[dict(obj="dress", ztop=zw - 0.04, fade=0.16, chains=sk, width=70),
                             dict(obj="shawl", ztop=zs - 0.01, fade=0.12, chains=sh, width=60, keep_min=0.0)])


# ======================= 布料圖案（依 3D 位置／UV）=======================
def paint_skirt(C):
    np = C.np
    n = C.noise(C.res, 64, 3, 4)
    col = C.base[None, None, :] * (0.82 + 0.3 * n[..., None])
    # 細直條紋（細褶的明暗）
    col *= (0.94 + 0.06 * np.sin(C.U * 2 * math.pi * 96))[..., None]
    # 裙襬刺繡帶：UV v 0.035～0.115（裙子參數化 UV：v=1 腰、0 下擺）
    V = C.V; U = C.U
    band = (V > 0.035) & (V < 0.115)
    lv = (V - 0.035) / 0.08
    lu = (U * 28) % 1.0
    curve = 0.5 + 0.28 * np.sin(lu * 2 * math.pi)
    vine = np.abs(lv - curve) < 0.045
    curl = np.hypot((lu - 0.25) * 1.6, lv - 0.78) < 0.09
    curl2 = np.hypot((lu - 0.75) * 1.6, lv - 0.22) < 0.09
    curl &= ~(np.hypot((lu - 0.25) * 1.6, lv - 0.78) < 0.055)
    curl2 &= ~(np.hypot((lu - 0.75) * 1.6, lv - 0.22) < 0.055)
    dots = (np.hypot((lu - 0.5) * 1.6, lv - 0.5) < 0.05) | (np.hypot((lu - 0.0) * 1.6, lv - 0.5) < 0.04)
    edge = (np.abs(lv - 0.03) < 0.03) | (np.abs(lv - 0.97) < 0.03)
    em = band & (vine | curl | curl2 | dots | edge)
    gold = np.array([0.55, 0.40, 0.22])
    col = np.where(em[..., None], gold * (0.8 + 0.3 * n[..., None]), col)
    col = np.where((band & ~em)[..., None], col * 0.85, col)
    rough = np.where(em, 0.55, 0.88)
    return dict(col=col, rough=rough, metal=np.where(em, 0.2, 0.0))


def paint_bodice(C):
    np = C.np
    n = C.noise(C.res, 64, 4, 4)
    col = C.base[None, None, :] * (0.82 + 0.3 * n[..., None])
    X, Y, Z = C.X, C.Y, C.Z
    zw = C.L["spine_02"].z
    front = Y > C.L["spine_03"].y + 0.04
    ax = np.abs(X)
    gap = front & (ax < 0.009) & (Z > zw) & (Z < 1.2)
    col = np.where(gap[..., None], np.array([0.6, 0.54, 0.43]), col)
    # 鞋帶孔（兩側）與交叉綁帶
    lace = np.zeros(X.shape, bool)
    for k in range(8):
        zz = zw + 0.02 + k * 0.026
        for sx in (-1, 1):
            d = np.hypot(X - sx * 0.016, Z - zz)
            lace |= front & (d < 0.0035) & (d > 0.0018)
    t = (Z - zw - 0.02) / 0.026
    ph = t % 1.0
    xl = (ph - 0.5) * 2 * 0.016
    cross = front & (Z > zw + 0.02) & (Z < zw + 0.02 + 7 * 0.026) & ((np.abs(X - xl) < 0.0016) | (np.abs(X + xl) < 0.0016)) & (ax < 0.018)
    col = np.where(lace[..., None], np.array([0.12, 0.10, 0.08]), col)
    col = np.where(cross[..., None], np.array([0.22, 0.14, 0.08]), col)
    # 腰線縫線
    seam = np.abs(Z - zw + 0.03) < 0.002
    col = np.where(seam[..., None], col * 0.7, col)
    return dict(col=col)
