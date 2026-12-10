# 共用流程第 5 步：貼圖（numpy 程式繪製）＋材質（只用 Principled BSDF，glTF 可匯出）
# 執行：python run_all.py <角色> tex      輸出：src/tex/<name>_*.png|jpg、work/<檔>_mat.blend
# 設定（cfg_<角色>.py）：
#   materials = {材質名: dict(color, rough, metal, normal="weave"|"leather"|"knit"|None, nscale, nstr,
#                sheen, alpha="fringe"|"lace"|None, paint=函式名, on=物件後綴, res=1024)}
#     paint：cfg 模組裡的函式 paint_xxx(C) → dict(col=H×W×3, rough=H×W 或 None, metal=H×W 或 None, alpha=…)
#       C：像素對應的 3D 位置 X/Y/Z、UV（U/V）、遮罩 M、landmarks L（骨頭頭端座標）、工具函式
#   skin, face_*（facetex.py）, hair_color, eye_iris, brow_tex …
import bpy, bmesh, os, sys, math, importlib
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
from texlib import *
from facetex import make_face_texture, box_blur

CFG = load_cfg()
MOD = importlib.import_module("cfg_" + char_id())
NAME = CFG["name"]
OUT = work(CFG, "mat")
O = lambda n: bpy.data.objects.get(NAME + "_" + n)
rig = O("rig")
L = {b.name: b.head_local.copy() for b in rig.data.bones}

WEAVE = weave_normal()
_lc, LEATHER_N, _lr = leather("n", np.array([0.2, 0.12, 0.07]), None, 31)
LEATHER_N = save_img(LEATHER_N, "leather_n")


def knit_normal(n=512):
    y, x = np.mgrid[0:n, 0:n] / n
    cols, rows = 24, 32
    u = (x * cols) % 1.0; v = (y * rows) % 1.0
    vv = np.abs(u - 0.5) * 2
    h = np.clip(1 - np.abs((v + vv * 0.5) % 1.0 - 0.5) * 3, 0, 1) * (1 - 0.6 * np.abs(u - 0.5)) + 0.1 * noise(n, 64, 5, 2)
    return save_img(height_to_normal(h, 2.0), "knit_n")
KNIT = knit_normal()
def mail_normal(n=512, rings=16):
    """鎖子甲：交錯排列的小圓環高度圖。"""
    y, x = np.mgrid[0:n, 0:n] / n * rings
    h = np.zeros((n, n))
    for ox, oy in ((0, 0), (0.5, 0.5)):
        fx = (x + ox) % 1.0 - 0.5; fy = (y + oy) % 1.0 - 0.5
        r = np.hypot(fx, fy * 1.15)
        h = np.maximum(h, np.clip(1 - np.abs(r - 0.33) / 0.11, 0, 1))
    return save_img(height_to_normal(h, 3.0), "mail_n")
MAIL = mail_normal()
NORMALS = {"weave": WEAVE, "leather": LEATHER_N, "knit": KNIT, "mail": MAIL}


def fringe_alpha(n=256, seed=3, color=(0.3, 0.1, 0.08)):
    """流蘇：一束一束的毛線（u 方向重複，v=1 根部、0 末端）。"""
    r = np.random.default_rng(seed)
    a = np.zeros((n, n)); yy = np.arange(n)[:, None] / n; x = np.arange(n)[None, :]
    for _ in range(26):
        cx = r.uniform(0, n); w = r.uniform(2.5, 4.5); end = r.uniform(0.0, 0.25)
        xc = cx + (1 - yy) * r.uniform(-5, 5)
        d = np.abs(((x - xc + n / 2) % n) - n / 2)
        a = np.maximum(a, np.clip(w - d, 0, 1) * (yy > end))
    a[int(n * 0.85):] = 1.0
    col = np.array(color)[None, None, :] * (0.75 + 0.35 * noise(n, 32, seed, 2)[..., None])
    return np.dstack([col, a])


def lace_alpha(n=256, color=(0.85, 0.8, 0.7)):
    """蕾絲：扇形邊＋小洞（v=1 根部、0 外緣）。"""
    y, x = np.mgrid[0:n, 0:n] / n
    sc = 0.5 + 0.5 * np.cos(x * 2 * math.pi * 4)
    edge = y > 0.25 * sc
    holes = (np.hypot(((x * 16) % 1) - 0.5, ((y * 6) % 1) - 0.5) < 0.22) & (y < 0.75)
    a = (edge & ~holes).astype(float)
    col = np.ones((n, n, 3)) * np.array(color)[None, None, :]
    return np.dstack([col, a])


# ---------------- 依 3D 位置畫布料 ----------------
class Ctx:
    pass


def raster_obj(ob, res, slot_names):
    """把物件中材質名在 slot_names 的面光柵化：回傳 X,Y,Z,M（rest pose 世界座標）。"""
    idx = tuple(i for i, s in enumerate(ob.material_slots) if s.material and s.material.name in slot_names)
    va = np.array([v.co[:] for v in ob.data.vertices])
    A, M = rasterize(ob, res, va, mats=idx)
    return A[..., 0], A[..., 1], A[..., 2], M


def build_ctx(res, X, Y, Z, M):
    C = Ctx()
    C.res = res; C.X, C.Y, C.Z, C.M = X, Y, Z, M
    C.V, C.U = np.mgrid[0:res, 0:res] / res
    C.L = L; C.np = np; C.noise = noise; C.blur = box_blur; C.cfg = CFG
    C.phi = np.arctan2(X, Y - L["pelvis"].y) % (2 * math.pi)
    C.rng = np.random.default_rng(11)
    return C


def make_material(mname, spec):
    res = spec.get("res", 1024)
    col_img = rough_img = metal_img = None
    base_color = (*spec.get("color", (0.5, 0.5, 0.5)), 1)
    alpha = False
    if spec.get("paint"):
        ob = O(spec["on"])
        X, Y, Z, M = raster_obj(ob, res, {mname})
        C = build_ctx(res, X, Y, Z, M)
        C.base = np.array(spec.get("color", (0.5, 0.5, 0.5)))
        r = getattr(MOD, spec["paint"])(C)
        col = dilate(np.clip(r["col"], 0, 1), M, 8)
        if r.get("alpha") is not None:
            col_img = save_img(np.dstack([col, dilate(r["alpha"][..., None], M, 8)[..., 0]]), NAME + "_" + mname[2:].lower() + "_c", alpha=True)
            alpha = True
        else:
            col_img = save_img(col, NAME + "_" + mname[2:].lower() + "_c", fmt="JPEG")
        if r.get("rough") is not None or r.get("metal") is not None:
            ro = r.get("rough"); me_ = r.get("metal")
            ro = np.full(M.shape, spec.get("rough", 0.8)) if ro is None else ro
            me_ = np.full(M.shape, spec.get("metal", 0.0)) if me_ is None else me_
            mr = dilate(np.dstack([np.ones_like(ro), ro, me_]), M, 8)
            rough_img = metal_img = save_img(mr, NAME + "_" + mname[2:].lower() + "_mr")
        print("畫布料", mname, "on", spec["on"], "像素", int(M.sum()))
    elif spec.get("alpha_const") is not None:
        a_ = np.full((8, 8, 4), 1.0); a_[..., :3] = np.array(spec.get("color", (0.8, 0.8, 0.8))); a_[..., 3] = spec["alpha_const"]
        col_img = save_img(a_, NAME + "_" + mname[2:].lower() + "_c", alpha=True)
        alpha = "blend"
    elif spec.get("alpha") == "fringe":
        col_img = save_img(fringe_alpha(color=spec.get("color", (0.3, 0.1, 0.08))), NAME + "_" + mname[2:].lower() + "_c", alpha=True)
        alpha = True
    elif spec.get("alpha") == "lace":
        col_img = save_img(lace_alpha(color=spec.get("color", (0.85, 0.8, 0.7))), NAME + "_" + mname[2:].lower() + "_c", alpha=True)
        alpha = True
    elif spec.get("tex") == "leather":
        c, n_, r_ = leather(mname, np.array(spec["color"]), None, spec.get("seed", 41), res=spec.get("res", 1024))
        col_img = save_img(c, NAME + "_" + mname[2:].lower() + "_c", fmt="JPEG")
    elif spec.get("tex") == "noise":
        n = spec.get("res", 512)
        c = np.array(spec["color"])[None, None, :] * (0.85 + 0.3 * noise(n, spec.get("cells", 24), spec.get("seed", 5), 4)[..., None])
        col_img = save_img(c, NAME + "_" + mname[2:].lower() + "_c", fmt="JPEG")
    nrm = NORMALS.get(spec.get("normal"))
    m = principled(mname, col_img, base_color=base_color, rough=spec.get("rough", 0.8), metal=spec.get("metal", 0.0),
                   rough_img=rough_img, metal_img=metal_img, normal=nrm, normal_scale=spec.get("nscale"),
                   normal_strength=spec.get("nstr", 0.6), sheen=spec.get("sheen", 0.0),
                   sheen_tint=(*spec.get("sheen_tint", (1, 1, 1)), 1), sheen_rough=0.5,
                   alpha_from_base=bool(alpha), alpha_clip=(0.4 if alpha is True else False),
                   blend=("BLEND" if alpha == "blend" else ("CLIP" if alpha else "OPAQUE")))
    if alpha:
        m.use_backface_culling = False
    return m


def replace_slots(mat_by_name):
    for ob in rig.children:
        if ob.type != "MESH": continue
        for s in ob.material_slots:
            if s.material and s.material.name in mat_by_name:
                s.material = mat_by_name[s.material.name]


# ================= 1) 皮膚＋臉 =================
body = O("body")
skin_src = next(im for m in body.data.materials if m for im in images_in_material(m))
skin_src.reload()
sw, sh = skin_src.size
sk = np.array(skin_src.pixels[:], dtype=np.float32).reshape(sh, sw, 4)[..., :3]
sk = sk * (0.97 + 0.06 * noise(sw, 24, 21, 4)[..., None]).astype(np.float32)
lum_ = sk.mean(2, keepdims=True)
warm = np.array(CFG.get("skin_warm", (1.05, 0.99, 0.93)), dtype=np.float32)
sk = sk * warm + (1 - lum_) * np.array([0.025, 0.0, -0.01], dtype=np.float32)
sk = sk * CFG.get("skin_gain", 1.0)
SKIN = save_img(sk, NAME + "_skin_c", fmt="JPEG")
for p in body.data.polygons:
    p.material_index = 0
FACE = make_face_texture(body, sk, CFG, NAME, res=2048, eyes=O("eyes"))
M_skin = principled("M_skin", SKIN, rough=0.5, subsurface=0.15)
M_face = principled("M_face", FACE, rough=CFG.get("face_rough", 0.45), subsurface=0.15)
idx = [p.material_index for p in body.data.polygons]
body.data.materials.clear(); body.data.materials.append(M_skin); body.data.materials.append(M_face)
for p, i in zip(body.data.polygons, idx):
    p.material_index = i

# ================= 2) 衣服材質 =================
MATS = {}
for mname, spec in CFG.get("materials", {}).items():
    MATS[mname] = make_material(mname, spec)
replace_slots(MATS)
missing = {s.material.name for ob in rig.children if ob.type == "MESH" for s in ob.material_slots
           if s.material and not s.material.node_tree and not s.material.name.startswith(("HAIR", "M_hair"))}
if missing:
    print("!! 沒有設定的材質", missing)


# ================= 3) 頭髮、眼睛、眉毛、睫毛 =================
HC = np.array(CFG.get("hair_color", (0.016, 0.015, 0.018)))
HS = np.array(CFG.get("hair_spec", (0.11, 0.105, 0.12)))


def hair_card_texture(n=512, seed=17):
    r = np.random.default_rng(seed)
    alpha = np.zeros((n, n)); shade = np.zeros((n, n))
    yy = np.arange(n)[:, None] / n
    x = np.arange(n)[None, :]
    for _ in range(CFG.get("hair_strands", 260)):
        cx = r.uniform(0, n); w = r.uniform(0.8, 2.6)
        end = r.uniform(0.0, 0.35)
        wav = r.uniform(0, 6.28); amp = r.uniform(0, 3) * CFG.get("hair_wave", 1.0)
        xc = cx + amp * np.sin(yy * 9 * CFG.get("hair_wave_freq", 1.0) + wav) + (1 - yy) * r.uniform(-6, 6)
        dist = np.abs(((x - xc + n / 2) % n) - n / 2)
        taper = np.clip((yy - end) / 0.25, 0, 1)
        a_ = np.clip((w * (0.35 + 0.65 * taper) - dist) / 0.8, 0, 1) * (yy > end)
        alpha = np.maximum(alpha, a_)
        shade = np.where(a_ > 0.3, r.uniform(0.5, 1.3), shade)
    alpha[int(n * 0.9):] = np.maximum(alpha[int(n * 0.9):], 0.85)
    band = np.exp(-((yy - 0.66) / 0.07) ** 2) * shade * 0.9
    col = HC[None, None, :] * (0.6 + 0.6 * shade[..., None]) + band[..., None] * HS * 0.9
    return save_img(np.dstack([col, alpha]), NAME + "_hair_cards_c", alpha=True)


def assign_keep(ob, mats_):
    idx = [p.material_index for p in ob.data.polygons]
    ob.data.materials.clear()
    for m in mats_:
        ob.data.materials.append(m)
    for p, i in zip(ob.data.polygons, idx):
        p.material_index = min(i, len(mats_) - 1)


for key in ("eyes", "eyebrows", "eyelashes", "hair"):
    ob = O(key)
    if ob is None: continue
    ims = [im for m in ob.data.materials if m for im in images_in_material(m)]
    diff = next((im for im in ims if "norm" not in im.name.lower()), None)
    if key == "hair":
        mats_ = []
        for slot in ob.material_slots:
            src_m = slot.material
            if src_m.name.startswith("HAIRGEN"):
                mats_.append(principled("M_hair_cards", hair_card_texture(), rough=CFG.get("hair_card_rough", 0.45), alpha_from_base=True, alpha_clip=0.3, blend="CLIP"))
                continue
            im = next((x for x in images_in_material(src_m) if "norm" not in x.name.lower()), None)
            im.reload(); hw, hh = im.size
            px = np.array(im.pixels[:], dtype=np.float32).reshape(hh, hw, 4)
            yy = np.linspace(0, 1, hh)[:, None]
            strand = noise(hw, 96, 91, 2)[0][None, :] * 0.6 + noise(hw, 24, 92, 2)[1][None, :] * 0.4
            band = np.exp(-((yy - 0.62 - 0.05 * (strand - 0.5)) / 0.07) ** 2) * (0.4 + 0.6 * strand) * CFG.get("hair_base_band", 0.4)
            colr = HC[None, None, :] * (0.6 + 0.9 * strand[..., None]) + band[..., None] * HS
            colr = np.broadcast_to(colr, (hh, hw, 3))
            if src_m.name.startswith("HAIRBASE"):
                hi = save_img(np.array(colr), NAME + "_hair_base_c", fmt="JPEG")
                mats_.append(principled("M_hair_base", hi, rough=CFG.get("hair_base_rough", 0.7)))
            else:
                hi = save_img(np.dstack([colr, px[..., 3]]), NAME + "_" + src_m.name.lower() + "_c", alpha=True)
                mats_.append(principled("M_" + src_m.name.lower(), hi, rough=0.45, alpha_from_base=True, alpha_clip=0.3, blend="CLIP"))
        assign_keep(ob, mats_)
        continue
    elif key == "eyebrows":
        bt = CFG.get("brow_tex", dict(alpha=1.3, color=(0.06, 0.045, 0.035)))
        diff.reload(); bw_, bh_ = diff.size
        bpx = np.array(diff.pixels[:], dtype=np.float32).reshape(bh_, bw_, 4)
        al = np.clip(bpx[..., 3] * bt["alpha"], 0, 1)
        bcol = np.array(bt["color"])[None, None, :] * (0.8 + 0.4 * bpx[..., :3].mean(2, keepdims=True))
        diff = save_img(np.dstack([bcol, al]), NAME + "_brow_c", alpha=True)
        m = principled("M_eyebrows", diff, rough=0.7, alpha_from_base=True, blend="BLEND")
    elif key == "eyelashes":
        m = principled("M_eyelashes", diff, rough=0.7, alpha_from_base=True, blend="BLEND")
    else:
        diff.reload(); ew, eh = diff.size
        e = np.array(diff.pixels[:], dtype=np.float32).reshape(eh, ew, 4)
        rgb = e[..., :3]; mx = rgb.max(2); mn = rgb.min(2); sat = (mx - mn) / np.maximum(mx, 1e-4)
        lum = rgb.mean(2)
        iris = np.clip((sat - 0.25) / 0.2, 0, 1) * (lum < 0.55)
        iris_col = np.array(CFG.get("eye_iris", (0.16, 0.095, 0.055))) * (0.5 + 1.6 * lum[..., None])
        sc_ = CFG.get("eye_sclera", 0.9)
        sclera = np.clip((sc_ * 0.85 + 0.15 * lum[..., None]) * np.array([1.0, 0.985, 0.96]), 0, 0.95)
        out = sclera * (1 - iris[..., None]) + iris_col * iris[..., None]
        pup = np.clip((0.16 - lum) / 0.06, 0, 1)[..., None]
        out = out * (1 - pup) + np.array([0.008, 0.007, 0.007]) * pup
        eye_im = save_img(out, NAME + "_eye_c", fmt="JPEG")
        m = principled("M_eyes", eye_im, rough=0.06, coat=1.0)
    ob.data.materials.clear(); ob.data.materials.append(m)
    for p in ob.data.polygons:
        p.material_index = 0

for m in list(bpy.data.materials):
    if m.users == 0:
        bpy.data.materials.remove(m)
save(OUT)
print("DONE", OUT)
