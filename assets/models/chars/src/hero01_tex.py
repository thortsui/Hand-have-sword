# 第 5 步：貼圖（numpy 程式繪製）＋ 材質（只用 Principled BSDF）
# 執行：python run_all.py 01 tex（主角專用貼圖腳本；共用工具在 texlib.py）
# 輸出：src/tex/*.png|jpg、src/work/01-hero_mat.blend
import bpy, bmesh, os, sys, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
from mathutils import Vector, kdtree
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform
from texlib import *

CFG = load_cfg()
OUT = os.path.join(SRC, "work", "01-hero_mat.blend")
NAME = "hero01"
RES = 2048
rng = np.random.default_rng(7)
O = lambda n: bpy.data.objects[NAME + "_" + n]

NAVY = np.array([0.040, 0.052, 0.135])
GOLD = np.array([0.72, 0.53, 0.26])
CREAM = np.array([0.60, 0.53, 0.40])


# ---------------- 共用細節貼圖 ----------------
WEAVE = weave_normal()


# ---------------- 線條繪製 ----------------
# ---------------- 布料滾邊（依離布邊距離）烘焙 ----------------
# 符文＋藤蔓滾邊條帶：x = 沿布邊長度（週期 STRIP_L 公尺）、y = 離布邊距離（0..STRIP_D 公尺）
STRIP_L, STRIP_D, SPX = 0.24, 0.075, 6000.0

def draw_strip():
    H, W = int(STRIP_D * SPX), int(STRIP_L * SPX)
    g = np.zeros((H, W))
    def seg(p0, p1, w):
        # p 以公尺 (s, d) 表示；局部範圍計算，支援跨週期
        x0, y0 = p0[0] * SPX, p0[1] * SPX; x1, y1 = p1[0] * SPX, p1[1] * SPX; wp = w * SPX
        for off in (-W, 0, W):
            xa, xb = min(x0, x1) + off - wp - 2, max(x0, x1) + off + wp + 2
            if xb < 0 or xa > W: continue
            ya, yb = max(0, int(min(y0, y1) - wp - 2)), min(H, int(max(y0, y1) + wp + 3))
            xa_, xb_ = max(0, int(xa)), min(W, int(xb) + 1)
            if xb_ <= xa_ or yb <= ya: continue
            yy, xx = np.mgrid[ya:yb, xa_:xb_]
            dx, dy = x1 - x0, y1 - y0
            t = np.clip(((xx - x0 - off) * dx + (yy - y0) * dy) / max(1e-9, dx * dx + dy * dy), 0, 1)
            dist = np.hypot(xx - (x0 + off + t * dx), yy - (y0 + t * dy))
            g[ya:yb, xa_:xb_] = np.maximum(g[ya:yb, xa_:xb_], np.clip(wp - dist + 0.5, 0, 1))
    def poly(pts, w):
        for a_, b_ in zip(pts, pts[1:]): seg(a_, b_, w)
    W1 = 0.0007
    seg((0, 0.0125), (STRIP_L, 0.0125), W1 * 0.9)              # 內細線
    seg((0, 0.068), (STRIP_L, 0.068), W1 * 0.5)                # 外細線
    glyphs = [0.06, 0.18]
    # 藤蔓：正弦主莖，靠近符文處斷開；波峰長出捲鬚
    step = 0.002; s_ = 0.0; prev = None
    while s_ <= STRIP_L + 1e-9:
        d = 0.040 + 0.011 * math.sin(2 * math.pi * s_ / 0.12)
        cur = (s_, d)
        near = min(abs(s_ - gc) for gc in glyphs) < 0.016
        if prev and not near: seg(prev, cur, W1)
        prev = cur; s_ += step
    for k in range(4):
        sc = 0.03 + 0.06 * k
        up = k % 2 == 0
        d0 = 0.040 + (0.011 if up else -0.011)
        sgn_ = 1 if up else -1
        pts = []
        for i in range(14):                                     # 小捲鬚（螺旋）
            a = i / 13 * 1.6 * math.pi
            r = 0.0075 * (1 - i / 16)
            pts.append((sc + r * math.sin(a), d0 + sgn_ * (0.003 + r * (1 - math.cos(a)) * 0.8)))
        poly(pts, W1 * 0.8)
        seg((sc - 0.004, d0), (sc - 0.011, d0 - sgn_ * 0.008), W1 * 0.8)   # 小葉
    for k, gc in enumerate(glyphs):                             # 符文
        c = 0.040
        if k == 0:   # ᛉ 形加菱形頂
            seg((gc, c - 0.013), (gc, c + 0.010), W1)
            seg((gc, c + 0.002), (gc - 0.008, c + 0.011), W1); seg((gc, c + 0.002), (gc + 0.008, c + 0.011), W1)
            poly([(gc, c + 0.010), (gc + 0.004, c + 0.014), (gc, c + 0.018), (gc - 0.004, c + 0.014), (gc, c + 0.010)], W1 * 0.8)
            seg((gc - 0.006, c - 0.013), (gc + 0.006, c - 0.013), W1 * 0.8)
        else:        # 閃電折線＋兩側鉤
            poly([(gc - 0.006, c + 0.014), (gc + 0.004, c + 0.004), (gc - 0.004, c - 0.003), (gc + 0.006, c - 0.014)], W1)
            seg((gc - 0.010, c + 0.004), (gc - 0.006, c + 0.010), W1 * 0.8); seg((gc + 0.010, c - 0.004), (gc + 0.006, c - 0.010), W1 * 0.8)
            poly([(gc - 0.012, c), (gc - 0.009, c + 0.003), (gc - 0.006, c), (gc - 0.009, c - 0.003), (gc - 0.012, c)], W1 * 0.7)
            poly([(gc + 0.012, c), (gc + 0.009, c + 0.003), (gc + 0.006, c), (gc + 0.009, c - 0.003), (gc + 0.012, c)], W1 * 0.7)
    return g

STRIP = draw_strip()
save_img(np.dstack([STRIP] * 3), "trim_strip_preview")


def trim_pattern(D, S, M, base_col, pipe=0.006, gold_col=None):
    H, W = D.shape
    gold = np.clip((pipe - D) / 0.0012, 0, 1)                                   # 滾邊
    iy = np.clip((D * SPX).astype(int), 0, STRIP.shape[0] - 1)
    ix = (np.mod(S, STRIP_L) * SPX).astype(int) % STRIP.shape[1]
    sg = STRIP[iy, ix] * (D < STRIP_D)
    gold = np.maximum(gold, sg) * M
    n = noise(H, 40, 11, 3)
    fab = base_col[None, None, :] * (0.85 + 0.3 * n[..., None])
    gc = (GOLD if gold_col is None else gold_col)[None, None, :] * (0.8 + 0.4 * noise(H, 90, 12, 2)[..., None])
    col = fab * (1 - gold[..., None]) + gc * gold[..., None]
    metal = 0.85 * gold
    rough = 0.86 * (1 - gold) + 0.36 * gold
    return col, metal, rough


def bake_cloth(ob, name, res, base_col, outer=0, pipe=0.006, gold_col=None):
    """逐像素：先內插 3D 位置，再找最近布邊（距離、沿邊長度）→ 接縫兩側圖案一致。"""
    kd, svals = boundary_samples(ob, outer)
    me = ob.data
    va = np.array([[*v.co, kd.find(v.co)[2]] for v in me.vertices])
    A, M = rasterize(ob, res, va, mats=(outer,))
    near = M & (A[..., 3] < 0.11)
    idx = np.nonzero(near)
    pts = A[idx][:, :3].tolist()
    find = kd.find
    dl = []; sl = []
    for p in pts:
        co, i, dd = find(p); dl.append(dd); sl.append(svals[i])
    D = np.full(M.shape, 1.0); S = np.zeros(M.shape)
    D[idx] = dl; S[idx] = sl
    col, metal, rough = trim_pattern(D, S, M, base_col, pipe=pipe, gold_col=gold_col)
    mr = np.dstack([np.ones_like(rough), rough, metal])
    col = dilate(col, M, 8); mr = dilate(mr, M, 8)
    print("滾邊烘焙", name, "像素查詢", len(pts))
    return save_img(col, name + "_c", fmt="JPEG"), save_img(mr, name + "_mr", fmt="PNG")


# ================= 1) 皮膚＋痣 =================
body = O("body")
skin_src = next(im for m in body.data.materials if m for im in images_in_material(m))
skin_src.reload()
sw, sh = skin_src.size
sk = np.array(skin_src.pixels[:], dtype=np.float32).reshape(sh, sw, 4)[..., :3]
# 痣：從正面打射線找到臉上的點 → UV
bmb = bmesh.new(); bmb.from_mesh(body.data); bmb.faces.ensure_lookup_table()
uvl = bmb.loops.layers.uv.active
tree = BVHTree.FromBMesh(bmb)
# V0.3.2：臉上的痣改畫在臉部專用貼圖（cfg_01 的 face_moles，只留 1～2 顆小痣），全身貼圖不再畫
MOLES = CFG.get("body_moles", [])
for x, z, size in MOLES:
    hit, nor, fi, d = tree.ray_cast(Vector((x, 0.6, z)), Vector((0, -1, 0)))
    if hit is None:
        print("痣沒打到", x, z); continue
    f = bmb.faces[fi]
    vs = [l.vert.co for l in f.loops]; uvs = [Vector((*l[uvl].uv, 0)) for l in f.loops]
    for k in range(1, len(vs) - 1):
        u = barycentric_transform(hit, vs[0], vs[k], vs[k + 1], uvs[0], uvs[k], uvs[k + 1])
        if True:
            break
    px, py = u.x * sw, u.y * sh
    r = 2.2 * size * sw / 2048
    y0, y1 = int(py - 6), int(py + 7); x0, x1 = int(px - 6), int(px + 7)
    yy, xx = np.mgrid[y0:y1, x0:x1]
    a = np.clip((r - np.hypot(xx - px, yy - py)) / 1.2, 0, 1) * 0.85
    sk[y0:y1, x0:x1] = sk[y0:y1, x0:x1] * (1 - a[..., None]) + np.array([0.22, 0.13, 0.09]) * a[..., None]
bmb.free()
# 輕微膚色不均（瑕疵）
sk = sk * (0.97 + 0.06 * noise(sw, 24, 21, 4)[..., None]).astype(np.float32)
# 偏暖的膚色（模擬次表面散射的紅潤感，暗部更暖）
lum_ = sk.mean(2, keepdims=True)
sk = sk * np.array([1.05, 0.99, 0.93], dtype=np.float32) + (1 - lum_) * np.array([0.025, 0.0, -0.01], dtype=np.float32)
# 臉部循環 r03：膚色整體調暗、降彩度（不要那麼橘）：亮度 ×skin_grade.lum、彩度 ×skin_grade.sat（全身＋臉一起，接縫不會跳）
_sg = CFG.get("skin_grade")
if _sg:
    _m = sk.mean(2, keepdims=True)
    sk = np.clip((_m + (sk - _m) * _sg.get("sat", 1.0)) * _sg.get("lum", 1.0), 0, 1).astype(np.float32)
SKIN = save_img(sk, "hero01_skin_c", fmt="JPEG")
# V0.3.2：頭部拆成獨立 2048 臉部貼圖（facetex.py），頭部面改用材質槽 1
from facetex import make_face_texture
_lipm = {i for i, m in enumerate(body.data.materials) if m and m.name.lower().endswith("lips")}
LIP_POLYS = [p.index for p in body.data.polygons if p.material_index in _lipm]      # V0.3.3：唇形用 MPFB 的嘴唇面
for p in body.data.polygons:
    p.material_index = 0
FACE = make_face_texture(body, sk, CFG, "hero01", res=2048, eyes=O("eyes"), lip_polys=LIP_POLYS, hair=bpy.data.objects.get(NAME + "_hair"))


# ================= 2) 布料滾邊貼圖 =================
ROBE_C, ROBE_MR = bake_cloth(O("robe"), "hero01_robe", RES, NAVY)
CAPE_BASE = np.array([0.030, 0.024, 0.075])
CAPE_C, CAPE_MR = bake_cloth(O("cape"), "hero01_cape", 2048, CAPE_BASE, pipe=0.011, gold_col=GOLD * 1.1)

# ================= 3) 皮革、書、劍 =================
lc, ln, lr = leather("belt", np.array([0.20, 0.11, 0.06]), None, 31)
BELT_C = save_img(lc, "leather_belt_c", fmt="JPEG"); LEATHER_N = save_img(ln, "leather_n")
bc, _, _ = leather("boot", np.array([0.16, 0.10, 0.07]), None, 41)
BOOT_C = save_img(bc, "leather_boot_c", fmt="JPEG")
sc_, _, _ = leather("scab", np.array([0.13, 0.08, 0.05]), None, 51, res=512)
SCAB_C = save_img(sc_, "leather_scab_c", fmt="JPEG")

# 書封面：皮革 + 金色符文徽記
n = 1024
cc, _, crough = leather("book", np.array([0.17, 0.10, 0.06]), None, 61)
g = np.zeros((n, n))
c = np.array([n / 2, n / 2])
def L(a, b, w=5):
    global g; g = np.maximum(g, seg_mask(n, n, a, b, w))
dia = [(c[0], c[1] + 330), (c[0] + 210, c[1]), (c[0], c[1] - 330), (c[0] - 210, c[1])]
for i in range(4):
    L(dia[i], dia[(i + 1) % 4], 7)
dia2 = [(c[0], c[1] + 250), (c[0] + 150, c[1]), (c[0], c[1] - 250), (c[0] - 150, c[1])]
for i in range(4):
    L(dia2[i], dia2[(i + 1) % 4], 4)
L((c[0], c[1] + 380), (c[0], c[1] - 380), 5)
L((c[0] - 150, c[1] + 120), (c[0] + 150, c[1] - 120), 4); L((c[0] - 150, c[1] - 120), (c[0] + 150, c[1] + 120), 4)
L((c[0] - 60, c[1] + 330), (c[0] - 120, c[1] + 400), 4); L((c[0] + 60, c[1] + 330), (c[0] + 120, c[1] + 400), 4)
L((c[0] - 60, c[1] - 330), (c[0] - 120, c[1] - 400), 4); L((c[0] + 60, c[1] - 330), (c[0] + 120, c[1] - 400), 4)
for k in range(3):                     # 邊框
    m_ = 40 + k * 14
    for a, b in (((m_, m_), (n - m_, m_)), ((n - m_, m_), (n - m_, n - m_)), ((n - m_, n - m_), (m_, n - m_)), ((m_, n - m_), (m_, m_))):
        if k != 1: L(a, b, 2.5)
gcol = GOLD * 0.9
cover = cc * (1 - g[..., None]) + gcol[None, None, :] * g[..., None]
BOOK_C = save_img(cover, "book_cover_c", fmt="JPEG")
BOOK_MR = save_img(np.dstack([np.ones((n, n)), crough * (1 - g) + 0.35 * g, 0.85 * g]), "book_cover_mr")
BOOKBACK_C = save_img(cc, "book_back_c", fmt="JPEG")
pg = CREAM[None, None, :] * (0.8 + 0.2 * noise(256, 8, 71, 3)[..., None]) * (0.9 + 0.1 * np.sin(np.arange(256) * 2.4)[:, None, None])
PAGES_C = save_img(pg, "book_pages_c", fmt="JPEG")

# 劍身：金屬 + 淡藍發光符文（u 沿劍身、v 橫跨）
W_, H_ = 1024, 128
blade = np.ones((H_, W_, 3)) * np.array([0.62, 0.64, 0.68]) * (0.9 + 0.1 * noise(W_, 64, 81, 3)[:H_, :, None])
em = np.zeros((H_, W_))
r2 = np.random.default_rng(5)
x = 60
while x < W_ * 0.88:
    cw = 26
    strokes = r2.integers(2, 4)
    for _ in range(strokes):
        a = (x + r2.random() * cw, H_ / 2 + (r2.random() - 0.5) * 22)
        b = (x + r2.random() * cw, H_ / 2 + (r2.random() - 0.5) * 22)
        em = np.maximum(em, seg_mask(H_, W_, a, b, 1.6))
    x += cw + 12
glow = em.copy()
for _ in range(3):
    glow = (glow + np.roll(glow, 1, 0) + np.roll(glow, -1, 0) + np.roll(glow, 1, 1) + np.roll(glow, -1, 1)) / 5
em = np.maximum(em, glow * 1.5)
BLADE_C = save_img(blade * (1 - em[..., None] * 0.5) + np.array([0.5, 0.75, 1.0]) * em[..., None] * 0.5, "blade_c", fmt="JPEG")
BLADE_E = save_img(np.array([0.35, 0.65, 1.0])[None, None, :] * np.clip(em, 0, 1)[..., None], "blade_e", fmt="JPEG")


def hair_card_texture(n=512, seed=17):
    """髮片貼圖：直髮絲、髮尾漸細、透明；黑色帶各向異性高光帶。v=1 髮根、v=0 髮尾。"""
    r = np.random.default_rng(seed)
    alpha = np.zeros((n, n)); shade = np.zeros((n, n))
    yy = np.arange(n)[:, None] / n
    x = np.arange(n)[None, :]
    for _ in range(260):
        cx = r.uniform(0, n); w = r.uniform(0.8, 2.6)
        end = r.uniform(0.0, 0.35)                     # 髮尾在 v=end 結束
        wav = r.uniform(0, 6.28); amp = r.uniform(0, 3)
        xc = cx + amp * np.sin(yy * 9 + wav) + (1 - yy) * r.uniform(-6, 6)
        dist = np.abs(((x - xc + n / 2) % n) - n / 2)
        taper = np.clip((yy - end) / 0.25, 0, 1)        # 越靠髮尾越細
        a_ = np.clip((w * (0.35 + 0.65 * taper) - dist) / 0.8, 0, 1) * (yy > end)
        alpha = np.maximum(alpha, a_)
        shade = np.where(a_ > 0.3, r.uniform(0.5, 1.3), shade)
    alpha[int(n * 0.9):] = np.maximum(alpha[int(n * 0.9):], 0.85)   # 髮根比較密
    band = np.exp(-((yy - 0.66) / 0.07) ** 2) * shade * 0.9
    base = np.array([0.014, 0.013, 0.016])
    col = base[None, None, :] * (0.6 + 0.6 * shade[..., None]) + band[..., None] * np.array([0.10, 0.10, 0.115])
    return save_img(np.dstack([col, alpha]), "hero01_hair_cards_c", alpha=True)


# ================= 4) 套材質 =================
for nm in ("belt", "scabbard"):
    ob = O(nm)
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.01)
    bpy.ops.object.mode_set(mode="OBJECT"); ob.select_set(False)

def assign(ob, mats):
    ob.data.materials.clear()
    for m in mats:
        ob.data.materials.append(m)

SHEEN = dict(sheen=0.35, sheen_tint=(0.25, 0.3, 0.55, 1), sheen_rough=0.5)
M = {}
M["skin"] = principled("M_skin", SKIN, rough=0.5, subsurface=0.15)
M["face"] = principled("M_face", FACE, rough=CFG.get("face_rough", 0.44), subsurface=0.15)
M["robe"] = principled("M_robe", ROBE_C, rough_img=ROBE_MR, metal_img=ROBE_MR, normal=WEAVE, normal_scale=60, normal_strength=0.6, **SHEEN)
M["cape"] = principled("M_cape", CAPE_C, rough_img=CAPE_MR, metal_img=CAPE_MR, normal=WEAVE, normal_scale=40, normal_strength=0.6, **SHEEN)
M["lining"] = principled("M_lining", None, base_color=(*CREAM * 0.85, 1), rough=0.8, normal=WEAVE, normal_scale=50, normal_strength=0.5, sheen=0.25, sheen_rough=0.5)
M["gold"] = principled("M_gold", None, base_color=(*GOLD, 1), rough=0.33, metal=0.95)
M["shirt"] = principled("M_shirt", None, base_color=(*CREAM, 1), rough=0.82, normal=WEAVE, normal_scale=50, normal_strength=0.6, sheen=0.25, sheen_rough=0.5)
M["pants"] = principled("M_pants", None, base_color=(*(NAVY * 0.6), 1), rough=0.88, normal=WEAVE, normal_scale=50, normal_strength=0.7, sheen=0.15, sheen_tint=(0.2, 0.25, 0.45, 1), sheen_rough=0.5)
M["cuff"] = principled("M_cuff", None, base_color=(*NAVY, 1), rough=0.85, normal=WEAVE, normal_scale=30, normal_strength=0.6, **SHEEN)
M["belt"] = principled("M_leather_belt", BELT_C, rough=0.6, normal=LEATHER_N, normal_strength=0.8)
M["boot"] = principled("M_leather_boot", BOOT_C, rough=0.5, normal=LEATHER_N, normal_strength=0.7)
M["scab"] = principled("M_leather_scabbard", SCAB_C, rough=0.55, normal=LEATHER_N, normal_strength=0.6)
M["grip"] = principled("M_sword_grip", None, base_color=(0.12, 0.07, 0.04, 1), rough=0.6)
M["blade"] = principled("M_sword_blade", BLADE_C, rough=0.22, metal=1.0, emission=BLADE_E, emission_strength=4.0)
M["cover"] = principled("M_book_cover", BOOK_C, rough_img=BOOK_MR, metal_img=BOOK_MR, normal=LEATHER_N, normal_strength=0.6)
M["back"] = principled("M_book_back", BOOKBACK_C, rough=0.6, normal=LEATHER_N, normal_strength=0.6)
M["pages"] = principled("M_book_pages", PAGES_C, rough=0.9)

_bidx = [p.material_index for p in body.data.polygons]     # materials.clear() 會把材質槽歸零，先記住
assign(body, [M["skin"], M["face"]])
for p, i in zip(body.data.polygons, _bidx):
    p.material_index = i
assign(O("robe"), [M["robe"], M["lining"], M["gold"]])
assign(O("cape"), [M["cape"], M["lining"], M["gold"]])
assign(O("shirt"), [M["shirt"]])
assign(O("pants"), [M["pants"]])
assign(O("boots"), [M["boot"], M["boot"], M["boot"]])
assign(O("cuffs"), [M["cuff"], M["gold"], M["shirt"]])
assign(O("belt"), [M["belt"], M["gold"]])
assign(O("book"), [M["cover"], M["gold"], M["pages"], M["back"]])
assign(O("sword"), [M["grip"], M["gold"], M["blade"]])
assign(O("scabbard"), [M["scab"], M["gold"]])
assign(O("brooch"), [M["gold"]])
assign(O("boot_metal"), [M["gold"], M["gold"], M["belt"]])

# MPFB 的眼睛、眉毛、睫毛、頭髮 → 換成簡單材質
for key in ("eyes", "eyebrows", "eyelashes", "hair"):
    if bpy.data.objects.get(NAME + "_" + key) is None:
        continue                     # 臉部循環 r02：眉毛改畫在臉部貼圖上，眉毛網格已刪
    ob = O(key)
    ims = [im for m in ob.data.materials if m for im in images_in_material(m)]
    diff = next((im for im in ims if "norm" not in im.name.lower()), None)
    if key == "hair":
        mats = []
        for slot in ob.material_slots:
            src_m = slot.material
            if src_m.name.startswith("HAIRGEN"):
                # V0.3.3：髮片貼圖改成「尖髮束」（texlib.hair_lock_texture：細髮絲、髮尾收尖透明、兩條各向異性高光帶）
                htex = hair_lock_texture("hero01_hair_cards_c", **CFG.get("hair_lock_tex", {})) if CFG.get("hair_cap") else hair_card_texture()
                mats.append(principled("M_hair_cards", htex, rough=CFG.get("hair_card_rough", 0.42), alpha_from_base=True, alpha_clip=0.3, blend="CLIP",
                                      spec=CFG.get("hair_spec"), spec_tint=CFG.get("hair_spec_tint")))
                continue
            im = next((x for x in images_in_material(src_m) if "norm" not in x.name.lower()), None)
            im.reload(); hw, hh = im.size
            px = np.array(im.pixels[:], dtype=np.float32).reshape(hh, hw, 4)
            yy = np.linspace(0, 1, hh)[:, None]
            strand = noise(hw, 96, 91, 2)[0][None, :] * 0.6 + noise(hw, 24, 92, 2)[1][None, :] * 0.4   # 只沿 x 變化 = 直髮絲
            band = np.exp(-((yy - 0.62 - 0.05 * (strand - 0.5)) / 0.07) ** 2) * (0.4 + 0.6 * strand) * CFG.get("hair_base_band", 1.0)  # 各向異性高光帶
            base = np.array(CFG.get("hair_base_col", (0.016, 0.015, 0.018)))
            colr = base[None, None, :] * (0.6 + 0.9 * strand[..., None]) + band[..., None] * np.array(CFG.get("hair_base_hi", (0.11, 0.105, 0.12)))
            colr = np.broadcast_to(colr, (hh, hw, 3))
            if src_m.name.startswith("HAIRBASE"):
                hi = save_img(np.array(colr), "hero01_hair_base_c", fmt="JPEG")
                mats.append(principled("M_hair_base", hi, rough=CFG.get("hair_base_rough", 0.58), spec=CFG.get("hair_spec"), spec_tint=CFG.get("hair_spec_tint")))
            else:
                hi = save_img(np.dstack([colr, px[..., 3]]), "hero01_" + src_m.name.lower() + "_c", alpha=True)
                mats.append(principled("M_" + src_m.name.lower(), hi, rough=0.36, alpha_from_base=True, alpha_clip=0.3, blend="CLIP"))
        idx = [p.material_index for p in ob.data.polygons]
        assign(ob, mats)
        for p, i in zip(ob.data.polygons, idx):
            p.material_index = i
        continue
    elif key == "eyebrows":
        bt = CFG.get("brow_tex")
        if bt:
            # V0.3.2：眉毛加濃（alpha 放大）、顏色改深（近黑），劍眉更清楚
            diff.reload(); bw_, bh_ = diff.size
            bpx = np.array(diff.pixels[:], dtype=np.float32).reshape(bh_, bw_, 4)
            al = np.clip(bpx[..., 3] * bt["alpha"], 0, 1)
            bcol = np.array(bt["color"])[None, None, :] * (0.8 + 0.4 * bpx[..., :3].mean(2, keepdims=True))
            diff = save_img(np.dstack([bcol, al]), "hero01_brow_c", alpha=True)
            m = principled("M_eyebrows", diff, rough=0.7, alpha_from_base=True, blend="BLEND")
        else:
            m = principled("M_eyebrows", diff, rough=0.7, alpha_from_base=True, tint=(0.25, 0.22, 0.2, 1), blend="BLEND")
    elif key == "eyelashes":
        m = principled("M_eyelashes", diff, rough=0.7, alpha_from_base=True, blend="BLEND")
    else:
        # 虹膜改深棕近黑、鞏膜去紅，表面加清漆層做濕潤高光
        diff.reload(); ew, eh = diff.size
        e = np.array(diff.pixels[:], dtype=np.float32).reshape(eh, ew, 4)
        rgb = e[..., :3]; mx = rgb.max(2); mn = rgb.min(2); sat = (mx - mn) / np.maximum(mx, 1e-4)
        lum = rgb.mean(2)
        iris = np.clip((sat - 0.25) / 0.2, 0, 1) * (lum < 0.55)
        iris_col = np.array(CFG.get("eye_iris", (0.075, 0.045, 0.028))) * (0.5 + 1.6 * lum[..., None])
        _it = CFG.get("eye_iris_mean")
        if _it:   # r03：虹膜平均色對準指定的深棕（#3a2418），兩眼共用同一張貼圖
            _pl = CFG.get("eye_pupil_lum", 0.16)
            _mk = (iris > 0.5) & (lum > _pl * 1.2)
            if _mk.any():
                _mean = iris_col[_mk].mean(0)
                iris_col = iris_col * (np.array(_it) / np.maximum(_mean, 1e-4))[None, None, :]
                print("虹膜平均色 %s → %s" % (np.round(_mean, 3), _it))
        sc_ = CFG.get("eye_sclera")
        if sc_:   # V0.3.2：鞏膜乾淨偏白（只留一點亮度變化）
            sclera = np.clip((sc_ * 0.85 + 0.15 * lum[..., None]) * np.array([1.0, 0.985, 0.96]), 0, 0.95)
        else:
            sclera = np.clip(lum[..., None] * np.array([1.0, 0.985, 0.96]) * 1.05, 0, 0.9)
        out = sclera * (1 - iris[..., None]) + iris_col * iris[..., None]
        if sc_:   # 瞳孔（原圖最暗的部分）保持黑色，不能被當成鞏膜
            pl = CFG.get("eye_pupil_lum", 0.16); pup = np.clip((pl - lum) / (pl * 0.375), 0, 1)[..., None]
            out = out * (1 - pup) + np.array([0.008, 0.007, 0.007]) * pup
        cl = CFG.get("eye_catchlight")
        if cl:
            # V0.3.3：眼神光——在 3D 上找瞳孔正前方往上、往側偏的點，換算成 UV 畫一個柔邊亮點（兩眼同方向）
            ome = ob.data; uvd = ome.uv_layers.active.data
            ebm = bmesh.new(); ebm.from_mesh(ome); ebm.transform(ob.matrix_world); ebm.faces.ensure_lookup_table()
            etree = BVHTree.FromBMesh(ebm); euv = ebm.loops.layers.uv.active
            for sg in (1, -1):
                sv = [ob.matrix_world @ v.co for v in ome.vertices if v.co.x * sg > 0]
                cen = sum(sv, Vector()) / len(sv)
                front = max(sv, key=lambda p: p.y)
                rad = max((p - cen).length for p in sv)
                for (dx, dz, rr, a0) in cl:                          # (往角色右 m, 往上 m, 半徑 m, 強度)
                    tgt = front + Vector((dx, 0.0, dz))
                    hit, nor, fi, d = etree.find_nearest(cen + (tgt - cen).normalized() * rad)
                    f = ebm.faces[fi]
                    vs = [l.vert.co for l in f.loops]; uvs = [Vector((*l[euv].uv, 0)) for l in f.loops]
                    u = barycentric_transform(hit, vs[0], vs[1], vs[2], uvs[0], uvs[1], uvs[2])
                    # 公尺 → 像素：用這個面的 3D 邊長／UV 邊長
                    s3 = (vs[1] - vs[0]).length; s2 = (uvs[1] - uvs[0]).length * ew
                    rpx = max(1.5, rr * s2 / max(s3, 1e-6))
                    px, py = u.x * ew, u.y * eh
                    yy_, xx_ = np.mgrid[0:eh, 0:ew]
                    a = np.clip((rpx - np.hypot(xx_ - px, yy_ - py)) / (rpx * 0.45), 0, 1) * a0
                    out = out * (1 - a[..., None]) + np.array([0.97, 0.97, 0.96])[None, None, :] * a[..., None]
                    print("眼神光", sg, "uv", round(u.x, 3), round(u.y, 3), "半徑 px", round(rpx, 1))
            ebm.free()
        eye_im = save_img(out, "hero01_eye_c", fmt="JPEG")
        _ec = CFG.get("eye_gloss", dict(rough=0.06, coat=1.0, coat_rough=0.03))   # r03：反光弱一點（補光在虹膜上反成一大塊灰）
        m = principled("M_eyes", eye_im, rough=_ec["rough"], coat=_ec["coat"], coat_rough=_ec.get("coat_rough", 0.03), spec=_ec.get("spec"))
    assign(ob, [m])
    for p in ob.data.polygons:
        p.material_index = 0

# 拿掉沒用的舊材質
for m in list(bpy.data.materials):
    if m.users == 0:
        bpy.data.materials.remove(m)
save(OUT)
print("DONE", OUT)
