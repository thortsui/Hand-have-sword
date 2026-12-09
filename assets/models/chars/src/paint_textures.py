# 第 5 步：貼圖（numpy 程式繪製）＋ 材質（只用 Principled BSDF）
# 執行：blender -b work/01-hero_rigged.blend --python paint_textures.py
# 輸出：src/tex/*.png|jpg、src/work/01-hero_mat.blend
import bpy, bmesh, os, sys, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
from mathutils import Vector, kdtree
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform

OUT = os.path.join(SRC, "work", "01-hero_mat.blend")
NAME = "hero01"
RES = 2048
rng = np.random.default_rng(7)
O = lambda n: bpy.data.objects[NAME + "_" + n]

NAVY = np.array([0.040, 0.052, 0.135])
GOLD = np.array([0.72, 0.53, 0.26])
CREAM = np.array([0.60, 0.53, 0.40])


def save_img(arr, name, alpha=False, fmt="PNG"):
    """arr: HxWx3 或 HxWx4，0..1，第 0 列 = v=0（Blender 慣例）。"""
    h, w = arr.shape[:2]
    if arr.shape[2] == 3:
        arr = np.concatenate([arr, np.ones((h, w, 1))], 2)
    im = bpy.data.images.new(name, w, h, alpha=alpha)
    im.pixels.foreach_set(np.clip(arr, 0, 1).astype(np.float32).ravel())
    ext = ".png" if fmt == "PNG" else ".jpg"
    path = os.path.join(TEX, name + ext)
    im.filepath_raw = path; im.file_format = fmt
    if fmt == "JPEG":
        bpy.context.scene.render.image_settings.quality = 90
    im.save()
    im.source = "FILE"; im.filepath = path; im.reload()
    return im


def noise(n, cells, seed=0, octaves=4):
    """可無縫拼接的 value noise。"""
    r = np.random.default_rng(seed)
    out = np.zeros((n, n))
    amp = 1.0; tot = 0
    for o in range(octaves):
        c = cells * 2 ** o
        g = r.random((c, c))
        x = np.arange(n) * c / n
        i0 = np.floor(x).astype(int); f = x - i0; f = f * f * (3 - 2 * f)
        i1 = (i0 + 1) % c
        a = g[i0][:, i0] * (1 - f)[None, :] + g[i0][:, i1] * f[None, :]
        b = g[i1][:, i0] * (1 - f)[None, :] + g[i1][:, i1] * f[None, :]
        out += amp * (a * (1 - f)[:, None] + b * f[:, None]); tot += amp; amp *= 0.5
    return out / tot


def height_to_normal(h, strength):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * strength
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * strength
    n = np.dstack([-dx, -dy, np.ones_like(h)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return n * 0.5 + 0.5


# ---------------- 共用細節貼圖 ----------------
def weave_normal():
    n = 512; t = 16                                   # 16 組經緯線
    y, x = np.mgrid[0:n, 0:n] / n * t * 2 * math.pi
    warp = np.abs(np.sin(x / 2)) * (0.5 + 0.5 * np.sign(np.sin(y / 2)) * np.cos(x / 2) ** 0)
    hx = np.cos(x) ** 2; hy = np.cos(y) ** 2
    over = (np.floor(x / math.pi) + np.floor(y / math.pi)) % 2
    h = np.where(over > 0, hx * 0.7 + 0.3 * hy, hy * 0.7 + 0.3 * hx) + 0.15 * noise(n, 32, 3)
    return save_img(height_to_normal(h, 1.6), "fabric_weave_n")

def leather(name, base, dark, seed, res=1024, extra=None):
    n = res
    m = noise(n, 6, seed, 5); g = noise(n, 64, seed + 1, 3)
    col = base[None, None, :] * (0.75 + 0.5 * m[..., None]) * (0.9 + 0.2 * g[..., None])
    scuff = np.clip((noise(n, 12, seed + 2, 4) - 0.62) * 4, 0, 1)
    col = col * (1 - 0.35 * scuff[..., None])
    nrm = height_to_normal(g * 0.6 + m * 0.4, 3.0)
    rough = np.clip(0.55 + 0.25 * m - 0.2 * scuff, 0.3, 0.9)
    return col, nrm, rough

WEAVE = weave_normal()


# ---------------- 線條繪製 ----------------
def seg_mask(H, W, p0, p1, wpx):
    y, x = np.mgrid[0:H, 0:W]
    p0 = np.array(p0); p1 = np.array(p1); d = p1 - p0
    t = np.clip(((x - p0[0]) * d[0] + (y - p0[1]) * d[1]) / max(1e-9, d @ d), 0, 1)
    dist = np.hypot(x - (p0[0] + t * d[0]), y - (p0[1] + t * d[1]))
    return np.clip(wpx - dist + 0.5, 0, 1)


# ---------------- 布料滾邊（依離布邊距離）烘焙 ----------------
def boundary_samples(ob, outer_mat=0):
    bm = bmesh.new(); bm.from_mesh(ob.data)
    nt = ob.data.attributes.get("notrim")
    skip = {i for i, d in enumerate(nt.data) if d.value} if nt else set()
    edges = []
    for e in bm.edges:
        fs = [f for f in e.link_faces if f.material_index == outer_mat]
        if len(fs) == 1 and not (e.verts[0].index in skip and e.verts[1].index in skip):
            edges.append(e)
    # 依連接順序走，累積弧長
    adj = {}
    for e in edges:
        a, b = e.verts
        adj.setdefault(a.index, []).append((b.index, e)); adj.setdefault(b.index, []).append((a.index, e))
    co = {v.index: v.co.copy() for v in bm.verts}
    used = set(); pts = []; svals = []
    for e in edges:
        if e.index in used: continue
        # 從這條邊往一個方向走
        cur = e.verts[0].index; s = 0.0
        stack = [(cur, e)]
        chain = [cur]
        while True:
            nxt = None
            for vb, ee in adj.get(cur, []):
                if ee.index not in used:
                    nxt = (vb, ee); break
            if not nxt: break
            vb, ee = nxt; used.add(ee.index)
            p0, p1 = co[cur], co[vb]; L = (p1 - p0).length
            k = max(1, int(L / 0.002))
            for i in range(k):
                pts.append(p0.lerp(p1, i / k)); svals.append(s + L * i / k)
            s += L; cur = vb
    bm.free()
    kd = kdtree.KDTree(len(pts))
    for i, p in enumerate(pts):
        kd.insert(p, i)
    kd.balance()
    return kd, svals


def rasterize(ob, res, vattr, mats=(0,)):
    """依 UV 把每個三角形的頂點屬性（vattr: N×k 陣列）內插到貼圖上，回傳 (res,res,k) 與遮罩。"""
    me = ob.data
    me.calc_loop_triangles()
    uv = me.uv_layers.active.data
    k = vattr.shape[1]
    OUTA = np.zeros((res, res, k)); M = np.zeros((res, res), bool)
    for tri in me.loop_triangles:
        if me.polygons[tri.polygon_index].material_index not in mats:
            continue
        P = np.array([uv[l].uv[:] for l in tri.loops]) * res - 0.5
        vals = vattr[list(tri.vertices)]
        x0, y0 = np.floor(P.min(0)).astype(int) - 1; x1, y1 = np.ceil(P.max(0)).astype(int) + 1
        x0, y0 = max(x0, 0), max(y0, 0); x1, y1 = min(x1, res - 1), min(y1, res - 1)
        if x1 < x0 or y1 < y0: continue
        yy, xx = np.mgrid[y0:y1 + 1, x0:x1 + 1]
        a, b, c = P
        den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(den) < 1e-12: continue
        l1 = ((b[1] - c[1]) * (xx - c[0]) + (c[0] - b[0]) * (yy - c[1])) / den
        l2 = ((c[1] - a[1]) * (xx - c[0]) + (a[0] - c[0]) * (yy - c[1])) / den
        l3 = 1 - l1 - l2
        ins = (l1 >= -0.03) & (l2 >= -0.03) & (l3 >= -0.03)
        v = l1[..., None] * vals[0] + l2[..., None] * vals[1] + l3[..., None] * vals[2]
        sub = (slice(y0, y1 + 1), slice(x0, x1 + 1))
        OUTA[sub] = np.where(ins[..., None], v, OUTA[sub]); M[sub] |= ins
    return OUTA, M


def dilate(img, mask, it=6):
    img = img.copy(); m = mask.copy()
    for _ in range(it):
        acc = np.zeros_like(img); cnt = np.zeros(m.shape)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            sm = np.roll(m, (dy, dx), (0, 1)); si = np.roll(img, (dy, dx), (0, 1))
            acc += si * sm[..., None]; cnt += sm
        new = (~m) & (cnt > 0)
        img[new] = acc[new] / cnt[new][:, None]; m |= new
    return img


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
MOLES = [(+0.034, 1.582, 1.0), (+0.022, 1.560, 0.7),   # 角色右頰 2 顆
         (-0.038, 1.578, 0.9),                          # 左頰 1 顆
         (+0.060, 1.545, 1.1)]                          # 右下頰（側臉那顆）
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
SKIN = save_img(sk, "hero01_skin_c", fmt="JPEG")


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

for p in body.data.polygons:
    p.material_index = 0
assign(body, [M["skin"]])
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
    ob = O(key)
    ims = [im for m in ob.data.materials if m for im in images_in_material(m)]
    diff = next((im for im in ims if "norm" not in im.name.lower()), None)
    if key == "hair":
        mats = []
        for slot in ob.material_slots:
            src_m = slot.material
            if src_m.name.startswith("HAIRGEN"):
                mats.append(principled("M_hair_cards", hair_card_texture(), rough=0.42, alpha_from_base=True, alpha_clip=0.3, blend="CLIP"))
                continue
            im = next((x for x in images_in_material(src_m) if "norm" not in x.name.lower()), None)
            im.reload(); hw, hh = im.size
            px = np.array(im.pixels[:], dtype=np.float32).reshape(hh, hw, 4)
            yy = np.linspace(0, 1, hh)[:, None]
            strand = noise(hw, 96, 91, 2)[0][None, :] * 0.6 + noise(hw, 24, 92, 2)[1][None, :] * 0.4   # 只沿 x 變化 = 直髮絲
            band = np.exp(-((yy - 0.62 - 0.05 * (strand - 0.5)) / 0.07) ** 2) * (0.4 + 0.6 * strand)  # 各向異性高光帶
            base = np.array([0.016, 0.015, 0.018])
            colr = base[None, None, :] * (0.6 + 0.9 * strand[..., None]) + band[..., None] * np.array([0.11, 0.105, 0.12])
            colr = np.broadcast_to(colr, (hh, hw, 3))
            if src_m.name.startswith("HAIRBASE"):
                hi = save_img(np.array(colr), "hero01_hair_base_c", fmt="JPEG")
                mats.append(principled("M_hair_base", hi, rough=0.58))
            else:
                hi = save_img(np.dstack([colr, px[..., 3]]), "hero01_" + src_m.name.lower() + "_c", alpha=True)
                mats.append(principled("M_" + src_m.name.lower(), hi, rough=0.36, alpha_from_base=True, alpha_clip=0.3, blend="CLIP"))
        idx = [p.material_index for p in ob.data.polygons]
        assign(ob, mats)
        for p, i in zip(ob.data.polygons, idx):
            p.material_index = i
        continue
    elif key == "eyebrows":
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
        iris_col = np.array([0.075, 0.045, 0.028]) * (0.5 + 1.6 * lum[..., None])
        sclera = np.clip(lum[..., None] * np.array([1.0, 0.985, 0.96]) * 1.05, 0, 0.9)
        out = sclera * (1 - iris[..., None]) + iris_col * iris[..., None]
        eye_im = save_img(out, "hero01_eye_c", fmt="JPEG")
        m = principled("M_eyes", eye_im, rough=0.06, coat=1.0)
    assign(ob, [m])
    for p in ob.data.polygons:
        p.material_index = 0

# 拿掉沒用的舊材質
for m in list(bpy.data.materials):
    if m.users == 0:
        bpy.data.materials.remove(m)
save(OUT)
print("DONE", OUT)
