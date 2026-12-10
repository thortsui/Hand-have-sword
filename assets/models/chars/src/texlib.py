# 共用貼圖工具（numpy 程式繪製）：存圖、雜訊、法線、皮革、線段、UV 光柵化、外擴
# 主角 hero01_tex.py 與共用 paint_textures.py 都用這些
import bpy, bmesh, os, sys, math
import numpy as np
from common import *
from mathutils import Vector, kdtree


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


def seg_mask(H, W, p0, p1, wpx):
    y, x = np.mgrid[0:H, 0:W]
    p0 = np.array(p0); p1 = np.array(p1); d = p1 - p0
    t = np.clip(((x - p0[0]) * d[0] + (y - p0[1]) * d[1]) / max(1e-9, d @ d), 0, 1)
    dist = np.hypot(x - (p0[0] + t * d[0]), y - (p0[1] + t * d[1]))
    return np.clip(wpx - dist + 0.5, 0, 1)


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
