# -*- coding: utf-8 -*-
# 天際線剖面配置（skyline-layout）：在參考視角下，把場景物件依「遠／中／近三層天際線剖面」的差異做移動、縮放、複製，
# 讓模型的三層剪影接近概念圖（概念圖的三層來自 bench 的 Depth Anything 視差 ref/<id>_disp.npy）。
# 類比臉部的 profile-network（剖面網）：臉是用多條剖面曲線拉網格，這裡是用每一欄的「各層最高點」剖面拉物件配置。
#
# 用法（DGX 容器內，工作目錄＝專案副本根目錄）：
#   blender -b --factory-startup --python assets/models/bench/methods/skyline-layout/src/skyline_opt.py -- <job.json>
# job.json：{"ids": [...場景 id（同一個模型的多個視角，例如商店街 5 個）], "model": 模型路徑, "out": 輸出 glb,
#            "log": 輸出 json, "noop": false, "iters": 40, "max_disp": 4.0, "dup": true, "road_band": [ymin, ymax] 或 null}
import bpy, bmesh, sys, os, json, math, time, re
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
BENCH = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, BENCH)
import bench_score as B

FW, FH = 96, 54                     # 最佳化用的深度圖解析度（跟 bench 的視角搜尋一樣）
FIXED_RE = re.compile(r"^(ground|floor|curb|puddle|water|step|stairs|road|street_|walls?$|walls?_|room|mirror_room|door|gate_door|log_|log$|crate|oven|flame|"
                      r"flower_stall|flower_bed|musicbox|lid|keeper|mirror_frame|ice_|glow_window_morning|glow_hearth|glow_window_fire|bottle|counter|bread|table)", re.I)


PROP_RE = re.compile(r"lamp|lantern|candle|barrel|crate|bench|sign", re.I)
BLD_RE = re.compile(r"house|bg_|building|cottage|tower|spire|shop|bakery|wall", re.I)


def log(*a):
    print("[skyline]", *a, flush=True)


# ---------------------------------------------------------------- 幾何收集
def world_tris(ob, faces=None):
    me = ob.data; me.calc_loop_triangles()
    M = np.array(ob.matrix_world, np.float64)
    co = np.empty(len(me.vertices) * 3, np.float64); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
    n = len(me.loop_triangles)
    tv = np.empty(n * 3, np.int32); me.loop_triangles.foreach_get("vertices", tv); tv = tv.reshape(-1, 3)
    tp = np.empty(n, np.int32); me.loop_triangles.foreach_get("polygon_index", tp)
    if faces is not None:
        keep = np.isin(tp, faces); tv = tv[keep]
    return co, tv


def components(ob):
    """網格的連通區塊（頂點位置量化合併，避免 UV 接縫把一個方塊拆成六片）。回傳 [(polys, verts, mn, mx)]（世界座標）"""
    me = ob.data; M = np.array(ob.matrix_world, np.float64)
    co = np.empty(len(me.vertices) * 3, np.float64); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
    _, key = np.unique(np.round(co / 2e-3).astype(np.int64), axis=0, return_inverse=True); key = key.ravel()
    par = list(range(key.max() + 1 if len(key) else 0))

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]; a = par[a]
        return a
    pv = []
    for p in me.polygons:
        vs = list(p.vertices); pv.append(vs); r0 = find(key[vs[0]])
        for v in vs[1:]:
            r = find(key[v])
            if r != r0: par[r] = r0
    lab_poly = np.array([find(key[vs[0]]) for vs in pv], np.int64) if pv else np.zeros(0, np.int64)
    out = []
    for lab in np.unique(lab_poly):
        polys = np.nonzero(lab_poly == lab)[0]
        verts = np.unique(np.concatenate([pv[i] for i in polys]))
        P = co[verts]; out.append((polys, verts, P.min(0), P.max(0)))
    return out


def aabb_overlap(a0, a1, b0, b1, pad=0.0):
    return bool(np.all(a0[:2] - pad <= b1[:2]) and np.all(b0[:2] - pad <= a1[:2]))


def cluster(boxes, pad):
    n = len(boxes); par = list(range(n))

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]; a = par[a]
        return a
    if n:
        mn = np.array([b[0] for b in boxes]); mx = np.array([b[1] for b in boxes])
        for i in range(n):
            ov = np.nonzero(np.all(mn[i] - pad <= mx, 1) & np.all(mn - pad <= mx[i], 1))[0]
            for j in ov:
                ri, rj = find(i), find(int(j))
                if ri != rj: par[rj] = ri
    groups = {}
    for i in range(n): groups.setdefault(find(i), []).append(i)
    return list(groups.values())


# ---------------------------------------------------------------- 單元（可以移動的一組幾何）
class Unit:
    def __init__(self, name):
        self.name = name; self.objs = []; self.parts = []   # objs：整個物件（含子物件）；parts：[(obj, polys, verts)]
        self.tris = None; self.mn = None; self.mx = None; self.bvh = None
        self.t = np.zeros(3); self.s = 1.0; self.dup_of = None; self.alive = True; self.ntri = 0

    def build(self):
        T = []
        for o in self.objs:
            for ob in [o] + list(o.children_recursive):
                if ob.type == "MESH":
                    co, tv = world_tris(ob); T.append(co[tv])
        for ob, polys, verts in self.parts:
            co, tv = world_tris(ob, polys); T.append(co[tv])
        T = np.concatenate(T) if T else np.zeros((0, 3, 3))
        self.tris = T; self.ntri = len(T)
        P = T.reshape(-1, 3); self.mn, self.mx = P.min(0), P.max(0)
        self.piv = np.array([(self.mn[0] + self.mx[0]) / 2, (self.mn[1] + self.mx[1]) / 2, self.mn[2]])
        low = P[P[:, 2] < self.mn[2] + 0.8]   # 底部 0.8 m 的範圍＝真的會擋路的地方（樹幹、牆腳），樹冠不算
        self.bmn, self.bmx = (low.min(0), low.max(0)) if len(low) >= 3 else (self.mn, self.mx)
        vs = [Vector(p) for p in P]; fs = [(3 * i, 3 * i + 1, 3 * i + 2) for i in range(len(T))]
        self.bvh = BVHTree.FromPolygons(vs, fs, all_triangles=True)

    def clone(self, name):
        u = Unit(name); u.objs, u.parts = self.objs, self.parts; u.tris, u.ntri, u.mn, u.mx, u.piv, u.bvh, u.bmn, u.bmx = self.tris, self.ntri, self.mn, self.mx, self.piv, self.bvh, self.bmn, self.bmx
        u.dup_of = self.name; u.flat0 = 0.3; u.prot0 = 0.0; u.gz0 = None; return u

    def box(self, t=None, s=None):   # 變換後的世界 AABB
        t = self.t if t is None else t; s = self.s if s is None else s
        return self.piv + s * (self.mn - self.piv) + t, self.piv + s * (self.mx - self.piv) + t

    def core(self, t=None, s=None, k=0.1):
        t = self.t if t is None else t; s = self.s if s is None else s
        a, b = self.piv + s * (self.bmn - self.piv) + t, self.piv + s * (self.bmx - self.piv) + t
        c = (a + b) / 2; h = (b - a) / 2 * (1 - k); return c - h, c + h


# ---------------------------------------------------------------- 視角、深度
class View:
    def __init__(self, sid, view):
        self.id = sid; e = dict(id=sid)
        self.loc, self.tgt, self.lens = B.scene_cam(view)
        f, r, u = B.look_basis(self.loc, self.tgt); self.f = f
        t = 18.0 / self.lens; th = t * FH / FW
        xs = ((np.arange(FW) + 0.5) / FW * 2 - 1) * t; ys = (1 - (np.arange(FH) + 0.5) / FH * 2) * th
        d = f[None, None, :] + r[None, None, :] * xs[None, :, None] + u[None, None, :] * ys[:, None, None]
        self.dn = d / np.linalg.norm(d, axis=2, keepdims=True); self.cosf = self.dn @ f
        self.dc = B.concept_depth(e, FW, FH)
        self.lc = B.terciles(self.dc)
        self.prof_c = profiles(self.lc)

    def cast(self, bvh, inv=None, rows=None, cols=None):
        """對一個 BVH 打光線；inv＝(t, s, piv) 把光線轉到單元原始座標。回傳 (H,W) 深度（沒打到＝inf）"""
        D = np.full((FH, FW), np.inf, np.float32)
        r0, r1 = rows if rows else (0, FH); c0, c1 = cols if cols else (0, FW)
        if inv is not None:
            t, s, piv = inv; o = Vector(piv + (self.loc - piv - t) / s); sc = s
        else:
            o = Vector(self.loc); sc = 1.0
        for j in range(r0, r1):
            for i in range(c0, c1):
                hit = bvh.ray_cast(o, Vector(self.dn[j, i]), 3000.0)
                if hit[0] is not None: D[j, i] = hit[3] * sc * self.cosf[j, i]
        return D

    def proj_rect(self, a, b):
        C = np.array([[x, y, z] for x in (a[0], b[0]) for y in (a[1], b[1]) for z in (a[2], b[2])])
        px, py, z = B.project(C, self.loc, self.tgt, self.lens, FW, FH)
        if (z <= 0.05).any():
            if (z <= 0.05).all(): return None
            return (0, FH), (0, FW)
        c0, c1 = int(max(0, math.floor(px.min()) - 1)), int(min(FW, math.ceil(px.max()) + 1))
        r0, r1 = int(max(0, math.floor(py.min()) - 1)), int(min(FH, math.ceil(py.max()) + 1))
        if c0 >= c1 or r0 >= r1: return None
        return (r0, r1), (c0, c1)


def profiles(L):
    """天際線剖面：對 k＝0（近景）與 k＝1（近＋中景），每一欄最上面一個屬於 ≤k 層的像素列（0＝最上；沒有＝1）"""
    H, W = L.shape; out = []
    for k in (0, 1):
        m = L <= k; has = m.any(0); top = np.argmax(m, 0) / H
        out.append(np.where(has, top, 1.0))
    return np.array(out)


def objective(v, D):
    lm, _, lr = B.layer_miou(v.dc, D); rho = B.spearman(v.dc, D)
    sky = float(np.abs(profiles(lr) - v.prof_c).mean())
    return 0.4 * lm + 0.4 * max(0.0, rho) + 0.2 * (1 - 2 * sky), dict(lm=lm, rho=rho, sky=sky)


# ---------------------------------------------------------------- 主程式
def main(job):
    ids = job["ids"]; views_all = json.load(open(os.path.join(BENCH, "views.json"), encoding="utf8"))
    path = os.path.join(B.ROOT, job["model"])
    bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=path)
    for o in list(bpy.context.scene.objects):
        if o.type in ("CAMERA", "LIGHT"): bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.view_layer.update()
    rep = dict(job=job, ops=[], units=[], fixed=[])
    if job.get("noop"):
        export(job["out"]); json.dump(rep, open(job["log"], "w", encoding="utf8"), ensure_ascii=False, indent=1); return
    V = [View(i, views_all[i]) for i in ids]
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    allP = np.concatenate([np.array([o.matrix_world @ Vector(c) for c in o.bound_box]) for o in meshes])
    ext = float(max(allP[:, 0].max() - allP[:, 0].min(), allP[:, 1].max() - allP[:, 1].min()))
    roots = [o for o in bpy.context.scene.objects if o.parent is None]
    units, fixed_geo = [], []      # fixed_geo：[(obj, polys 或 None)]
    merged_parts = []               # 大物件拆出來的小群：(obj, polys, verts, mn, mx)
    whole_cand = []
    for R in roots:
        mem = [ob for ob in [R] + list(R.children_recursive) if ob.type == "MESH"]
        if not mem: continue
        if FIXED_RE.match(R.name):
            fixed_geo += [(ob, None) for ob in mem]; rep["fixed"].append(R.name + "（名稱固定）"); continue
        comps = [(ob, c) for ob in mem for c in components(ob)]
        flat_big = [(ob, c) for ob, c in comps if c[3][2] - c[2][2] < 0.3 and max(c[3][:2] - c[2][:2]) > max(4.0, 0.3 * ext)]
        rest = [(ob, c) for ob, c in comps if not any(c is fc for _, fc in flat_big)]
        cl = cluster([(c[2], c[3]) for _, c in rest], 0.3); cl_w = cluster([(c[2], c[3]) for _, c in rest], 1.0)
        Pm = np.array([c[2] for _, c in comps] + [c[3] for _, c in comps])
        foot = max(Pm[:, 0].max() - Pm[:, 0].min(), Pm[:, 1].max() - Pm[:, 1].min())
        if not flat_big and len(cl_w) <= 1:
            if foot <= 0.45 * ext: whole_cand.append(R)
            else: fixed_geo += [(ob, None) for ob in mem]; rep["fixed"].append(R.name + "（太大）")
            continue
        # 合併過的大物件：大塊（地面、房子）固定，小群拿出來
        for ob, c in flat_big: fixed_geo.append((ob, c[0]))
        for g in cl:
            items = [rest[i] for i in g]
            for ob in set(o for o, _ in items):
                cs = [c for o, c in items if o is ob]
                merged_parts.append((ob, np.concatenate([c[0] for c in cs]), np.concatenate([c[1] for c in cs]),
                                     np.min([c[2] for c in cs], 0), np.max([c[3] for c in cs], 0)))
    # 整個物件的單元；小物件放在別的單元上面 → 跟著那個單元
    boxes = {}
    for R in whole_cand:
        P = np.concatenate([np.array([ob.matrix_world @ Vector(c) for c in ob.bound_box]) for ob in [R] + list(R.children_recursive) if ob.type == "MESH"])
        boxes[R.name] = (P.min(0), P.max(0))
    vol = lambda b: float(np.prod(np.maximum(b[1] - b[0], 0.05)))
    host = {}; U0 = {}
    for R in whole_cand:
        U0[R.name] = Unit(R.name); U0[R.name].objs.append(R); U0[R.name].build()
    def rests_on(hb, mn, mx):
        """小東西是不是放在／嵌在 hb 這個單元上：中心離它的幾何 < 0.3 m，或從底部往下 0.25 m 內打到它"""
        c = Vector(((mn + mx) / 2).tolist()); nn = hb.find_nearest(c)
        if nn[0] is not None and nn[3] < 0.3: return True
        h = hb.ray_cast(Vector((float(c.x), float(c.y), float(mn[2]) + 0.05)), Vector((0, 0, -1)), 0.3)
        return h[0] is not None
    for R in whole_cand:
        b = boxes[R.name]; c = (b[0] + b[1]) / 2
        hs = [H for H in whole_cand if H is not R and vol(boxes[H.name]) > 3 * vol(b) and np.all(c >= boxes[H.name][0] - 0.2) and np.all(c <= boxes[H.name][1] + 0.2)
              and rests_on(U0[H.name].bvh, *b)]
        if hs: host[R.name] = min(hs, key=lambda H: vol(boxes[H.name]))
    umap = {}
    for R in whole_cand:
        if R.name in host: continue
        u = Unit(R.name); u.objs.append(R); units.append(u); umap[R.name] = u
    for R in whole_cand:
        if R.name in host:
            H = host[R.name]
            while H.name in host: H = host[H.name]
            umap[H.name].objs.append(R)
    # 拆出來的小群：在某個單元裡面 → 跟著；夠小、站在地上 → 自己一個單元；其他固定
    for u in units: u.build()
    fixed_now = []
    for ob, polys, verts, mn, mx in merged_parts:
        c = (mn + mx) / 2; bv = (mn, mx)
        hs = [u for u in units if np.all(c >= u.mn - 0.3) and np.all(c <= u.mx + 0.3) and vol((u.mn, u.mx)) > 2 * vol(bv) and rests_on(u.bvh, mn, mx)]
        if hs:
            min(hs, key=lambda u: vol((u.mn, u.mx))).parts.append((ob, polys, verts)); continue
        fp = max(mx[:2] - mn[:2]); h = mx[2] - mn[2]
        if fp < 3.5 and h > 0.3 and len(polys) >= 6:
            fixed_now.append((ob, polys, verts, mn, mx, True))
        else:
            fixed_geo.append((ob, polys))
    # 小群要判斷是不是黏在固定的大結構上（≤5 cm）→ 固定
    big_struct = []
    for ob, polys in fixed_geo:
        if polys is None: continue
    cand_parts = [p for p in fixed_now]
    for i, (ob, polys, verts, mn, mx, _) in enumerate(cand_parts):
        u = Unit("%s#%d" % (ob.name, i)); u.parts.append((ob, polys, verts)); units.append(u)
    for u in units:
        u.build()
    # 固定幾何的 BVH
    FT = []
    for ob, polys in fixed_geo:
        co, tv = world_tris(ob, polys); FT.append(co[tv])
    FT = np.concatenate(FT) if FT else np.zeros((0, 3, 3))
    fbvh = BVHTree.FromPolygons([Vector(p) for p in FT.reshape(-1, 3)], [(3 * i, 3 * i + 1, 3 * i + 2) for i in range(len(FT))], all_triangles=True) if len(FT) else None
    # 跟固定結構相鄰（核心往外 5 cm 內有固定幾何、而且不是地面）的小群 → 固定
    def touches_struct(u):
        if fbvh is None: return False
        a, b = u.mn, u.mx; c = Vector(((a + b) / 2).tolist()); r = float(np.linalg.norm(b - a) / 2) + 0.05
        for (loc, nor, idx, dist) in fbvh.find_nearest_range(c, r)[:200]:
            if loc.z > max(a[2] + 0.35, 0.35) and a[0] - 0.05 <= loc.x <= b[0] + 0.05 and a[1] - 0.05 <= loc.y <= b[1] + 0.05: return True
        return False
    keep = []
    for u in units:
        gz_ = None
        if fbvh is not None:
            h_ = fbvh.ray_cast(Vector((float(u.piv[0]), float(u.piv[1]), -50.0)), Vector((0, 0, 1)), 100.0)   # 從地底往上打：第一個打到的＝地面（不是爐子頂、桌面）
            gz_ = None if h_[0] is None else h_[0].z
        floating = u.mn[2] > (gz_ if gz_ is not None else 0.0) + 0.3   # 沒站在地上（掛在牆上的雨棚、窗台上的蠟燭）→ 不能自己動
        if (u.parts and not u.objs and touches_struct(u)) or floating:
            rep["fixed"].append(u.name + ("（懸空：掛在別的東西上）" if floating else "（黏在固定結構上）"))
            for o in u.objs:
                for ob in [o] + list(o.children_recursive):
                    if ob.type == "MESH": co, tv = world_tris(ob); FT = np.concatenate([FT, co[tv]])
            for ob, polys, verts in u.parts:
                co, tv = world_tris(ob, polys); FT = np.concatenate([FT, co[tv]])
        else: keep.append(u)
    units = keep
    fbvh = BVHTree.FromPolygons([Vector(p) for p in FT.reshape(-1, 3)], [(3 * i, 3 * i + 1, 3 * i + 2) for i in range(len(FT))], all_triangles=True) if len(FT) else None
    tri0 = int(len(FT) + sum(u.ntri for u in units)); budget = int(tri0 * job.get("tri_cap", 1.4))
    log("單元 %d 個，固定三角形 %d，總三角形 %d，上限 %d" % (len(units), len(FT), tri0, budget))
    rep["units"] = [dict(name=u.name, objs=[o.name for o in u.objs], parts=len(u.parts), tris=u.ntri, mn=u.mn.round(2).tolist(), mx=u.mx.round(2).tolist()) for u in units]

    # ---------- 限制：保護區（鏡頭附近、鏡頭前的走道、路面帶）、地面平整、不跟其他單元核心重疊
    def ground_z(x, y, top=60.0):
        if fbvh is None: return None
        h = fbvh.ray_cast(Vector((x, y, top)), Vector((0, 0, -1)), 200.0)
        return None if h[0] is None else h[0].z
    for u in units:
        u.gz0 = ground_z(u.piv[0], u.piv[1], u.mx[2] + 0.5)
        u.flat0 = flat_dev(u, u.t, u.s, ground_z)
    prot = []   # ("disk", cx, cy, r) / ("rect", 原點, 方向, 長, 半寬)
    for v in V:
        prot.append(("disk", v.loc[0], v.loc[1], job.get("cam_r", 2.5)))
        fh = np.array([v.f[0], v.f[1]]); n = np.linalg.norm(fh)
        if n > 0.2 and job.get("corridor", True):
            Dm = v.cast(fbvh) if fbvh else np.full((FH, FW), 30.0)
            far = float(np.median(np.where(np.isfinite(Dm), Dm, 60.0)))
            prot.append(("rect", v.loc[:2].copy(), fh / n, min(12.0, 0.6 * far), job.get("corridor_w", 1.5)))
    if job.get("road_band"): prot.append(("band", *job["road_band"]))
    for nm in job.get("protect_objs", []):
        o = bpy.data.objects.get(nm)
        if o:
            P = np.array([o.matrix_world @ Vector(c) for c in o.bound_box]); prot.append(("box", P.min(0)[:2], P.max(0)[:2]))

    def in_prot(a, b):
        for p in prot:
            if p[0] == "disk":
                cx, cy = min(max(p[1], a[0]), b[0]), min(max(p[2], a[1]), b[1])
                if math.hypot(cx - p[1], cy - p[2]) < p[3]: return True
            elif p[0] == "band":
                if a[1] < p[2] and b[1] > p[1]: return True
            elif p[0] == "box":
                if a[0] < p[2][0] and b[0] > p[1][0] and a[1] < p[2][1] and b[1] > p[1][1]: return True
            else:
                o, d, L, w = p[1], p[2], p[3], p[4]; nrm_ = np.array([-d[1], d[0]])
                pts = np.array([[x, y] for x in (a[0], b[0]) for y in (a[1], b[1])]) - o
                al, ac = pts @ d, pts @ nrm_
                if al.max() > 0 and al.min() < L and ac.max() > -w and ac.min() < w: return True
        return False
    def prot_frac(a, b, n=6):
        xs = np.linspace(a[0], b[0], n); ys = np.linspace(a[1], b[1], n)
        return sum(in_prot(np.array([x, y]), np.array([x, y])) for x in xs for y in ys) / float(n * n)
    for u in units: u.prot0 = prot_frac(*u.core())
    pairs0 = set()
    for i, a in enumerate(units):
        for j, b in enumerate(units):
            if i < j and aabb_overlap(*a.core(), *b.core()): pairs0.add((a.name, b.name)); pairs0.add((b.name, a.name))

    REJ = {}
    def rej(u, k):
        k = ("複製:" if u.dup_of else "") + k; REJ[k] = REJ.get(k, 0) + 1; return False
    def legal(u, t, s):
        bld = BLD_RE.search(u.dup_of or u.name) is not None   # 房子：門窗大小要跟人對得上 → 縮放範圍小、位移小
        prop = PROP_RE.search(u.dup_of or u.name) is not None  # 路燈、燈籠這類人造物：尺寸是固定規格 → 只准 ±10%
        smin, smax = (0.9, 1.15) if bld else (0.9, 1.1) if prop else (job.get("s_min", 0.75), job.get("s_max", 1.35))
        if s < smin - 1e-6 or s > smax + 1e-6: return rej(u, "縮放範圍")
        if np.linalg.norm(t[:2]) > (min(2.5, job.get("max_disp", 4.0)) if bld else job.get("max_disp", 4.0)) + 1e-6 and u.dup_of is None: return rej(u, "位移上限")
        a, b = u.core(t, s)
        po = prot_frac(a, b)
        if po > 0 and po > u.prot0 + 1e-6: return rej(u, "保護區")   # 本來就壓到保護區的：只准越壓越少
        for w in units:
            if w is u or not w.alive: continue
            if aabb_overlap(a, b, *w.core()) and (u.name, w.name) not in pairs0: return rej(u, "撞到其他物件")
        if flat_dev(u, t, s, ground_z) > max(0.35, (u.flat0 or 0) + 0.05): return rej(u, "地面不平／在屋簷下")
        return True

    # ---------- 深度緩衝
    Dfix = [v.cast(fbvh) if fbvh else np.full((FH, FW), np.inf, np.float32) for v in V]
    def udepth(u, v, t, s):
        a, b = u.box(t, s); rc = v.proj_rect(a, b)
        if rc is None: return np.full((FH, FW), np.inf, np.float32)
        return v.cast(u.bvh, (t, s, u.piv), rc[0], rc[1])
    UD = {u.name: [udepth(u, v, u.t, u.s) for v in V] for u in units}
    def total(override=None):
        sc, det = 0.0, []
        for k, v in enumerate(V):
            D = Dfix[k].copy()
            for u in units:
                if not u.alive and not (override and u.name in override): continue
                d = override[u.name][k] if override and u.name in override else UD[u.name][k]
                if d is not None: np.minimum(D, d, out=D)
            j, dd = objective(v, D); sc += j; det.append(dd)
        return sc / len(V), det
    lam = job.get("lam", 0.002)
    def reg():
        return lam * sum(np.linalg.norm(u.t[:2]) + 4 * abs(math.log(u.s)) for u in units if u.alive and u.dup_of is None) + lam * 3 * sum(1 for u in units if u.alive and u.dup_of)
    J0, det0 = total(); cur = J0 - reg(); D0s = [depth_now(k, Dfix, units, UD) for k in range(len(V))]
    log("起始目標 %.4f %s" % (J0, det0))
    rep["start"] = dict(J=J0, det=det0)
    vis = [u for u in units if u.ntri >= 20 and any(np.isfinite(UD[u.name][k]).any() for k in range(len(V))) or near_view(u, V)]
    log("看得到／在視野附近的單元 %d 個" % len(vis))
    ntri = tri0; dup_n = 0; t0 = time.time()
    for it in range(job.get("iters", 40)):
        cands = []
        for u in vis:
            if not u.alive: continue
            dist = min(float(np.linalg.norm(u.piv[:2] + u.t[:2] - v.loc[:2])) for v in V)
            fh = np.array([V[0].f[0], V[0].f[1], 0.0]); fh /= max(1e-6, np.linalg.norm(fh)); rh = np.array([fh[1], -fh[0], 0.0])
            if len(V) > 1:   # 多視角：用最近的那個視角的方向
                vk = min(V, key=lambda v: np.linalg.norm(u.piv[:2] + u.t[:2] - v.loc[:2])); fh = np.array([vk.f[0], vk.f[1], 0.0]); fh /= max(1e-6, np.linalg.norm(fh)); rh = np.array([fh[1], -fh[0], 0.0])
            for st in (max(0.2, 0.03 * dist), max(0.4, 0.07 * dist), max(0.8, 0.18 * dist)):
                for dv in (fh, -fh, rh, -rh):
                    cands.append(("move", u, u.t + dv * st, u.s))
            for f in (1.05, 1 / 1.05, 1.12, 1 / 1.12):
                cands.append(("scale", u, u.t.copy(), u.s * f))
            if u.dup_of: cands.append(("remove", u, None, None))
        if job.get("dup", True):
            cands += dup_candidates(units, vis, V, Dfix, UD, ground_z, ntri, budget, dup_n)
        best = None
        for op, u, t, s in cands:
            if op == "remove":
                u.alive = False; j, _ = total(); u.alive = True; g = j - (reg() - lam * 3) - cur
                if best is None or g > best[0]: best = (g, op, u, None, None, None)
                continue
            if op == "dup":
                if not legal_dup(u, t, s, legal, units): continue
                ov = {u.name: [udepth(u, v, t, s) for v in V]}; units.append(u); u.alive = True
                j, _ = total(ov); units.pop()
                g = j - (reg() + lam * 3) - cur
                if best is None or g > best[0]: best = (g, op, u, t, s, ov[u.name])
                continue
            t = np.array(t, float)
            gz = ground_z(u.piv[0] + t[0], u.piv[1] + t[1], u.mx[2] + t[2] + 0.5) if u.gz0 is not None else None
            if gz is not None: t[2] = gz - u.gz0
            if not legal(u, t, s): continue
            ov = {u.name: [udepth(u, v, t, s) for v in V]}
            ot, os_ = u.t, u.s; u.t, u.s = t, s; r = reg(); u.t, u.s = ot, os_
            j, _ = total(ov); g = j - r - cur
            if best is None or g > best[0]: best = (g, op, u, t, s, ov[u.name])
        log("  候選 %d 個，不合法：%s" % (len(cands), REJ)); rep["rej_%d" % it] = dict(REJ); REJ.clear()
        if best is None or best[0] < job.get("min_gain", 5e-4):
            log("第 %d 輪：沒有更好的動作，停止" % it); break
        g, op, u, t, s, ud = best
        if op == "remove":
            u.alive = False; units.remove(u); vis.remove(u); ntri -= u.ntri; UD.pop(u.name, None)
        elif op == "dup":
            units.append(u); vis.append(u); UD[u.name] = ud; ntri += u.ntri; dup_n += 1
            u.gz0 = ground_z(u.piv[0] + t[0], u.piv[1] + t[1], u.mx[2] + 0.5); u.gz0 = None if u.gz0 is None else u.gz0 - t[2]; u.flat0 = 0.35; u.prot0 = 0.0
            u.t, u.s = t, s
        else:
            u.t, u.s = t, s; UD[u.name] = ud
        Jn, det = total(); cur = Jn - reg()
        rep["ops"].append(dict(it=it, op=op, unit=u.name, src=u.dup_of, t=None if t is None else np.round(t, 3).tolist(), s=None if s is None else round(float(s), 3), gain=round(float(g), 5), J=round(float(Jn), 4), det=det))
        log("第 %d 輪 %s %s%s 增益 %.4f → J %.4f（%.0f 秒）" % (it, op, u.name, "（複製自 %s）" % u.dup_of if u.dup_of else "", g, Jn, time.time() - t0))
    J1, det1 = total(); rep["end"] = dict(J=J1, det=det1); rep["tri0"] = tri0; rep["tri1"] = ntri
    # 偵錯資料（流程圖用）
    os.makedirs(os.path.dirname(job["log"]), exist_ok=True)
    np.savez_compressed(job["log"].replace(".json", "_dbg.npz"), dc=np.array([v.dc for v in V]), d0=np.array(D0s),
                        d1=np.array([depth_now(k, Dfix, units, UD) for k in range(len(V))]))
    apply_to_blender(units, rep)
    export(job["out"])
    json.dump(rep, open(job["log"], "w", encoding="utf8"), ensure_ascii=False, indent=1, default=float)
    log("完成：J %.4f → %.4f，動作 %d 個，三角形 %d → %d" % (J0, J1, len(rep["ops"]), tri0, ntri))


def depth_now(k, Dfix, units, UD):
    D = Dfix[k].copy()
    for u in units:
        if u.alive: np.minimum(D, UD[u.name][k], out=D)
    return D


def near_view(u, V):
    return False


def flat_dev(u, t, s, ground_z):
    """核心底下的地面高低差（放在斜坡、牆上、屋頂下 → 大）"""
    a, b = u.core(t, s); top = u.piv[2] + t[2] + s * (u.mx[2] - u.piv[2]) + 0.5
    zs = [ground_z(x, y, top) for x in (a[0], (a[0] + b[0]) / 2, b[0]) for y in (a[1], (a[1] + b[1]) / 2, b[1])]
    zs = [z for z in zs if z is not None]
    if not zs: return 0.0
    base = u.piv[2] + t[2]
    return float(max(abs(z - base) for z in zs))


def legal_dup(u, t, s, legal, units):
    units.append(u); ok = legal(u, t, s); units.pop(); return ok


def dup_candidates(units, vis, V, Dfix, UD, ground_z, ntri, budget, dup_n):
    """天際線缺口 → 複製：概念圖某一層的剖面比模型高（缺東西）的地方，從同類單元複製一個放到那一層的距離上"""
    out = []
    if dup_n >= 12: return out
    for k, v in enumerate(V):
        D = depth_now(k, Dfix, units, UD); lr = B.terciles(D); pr = profiles(lr)
        Dv = np.where(np.isfinite(D), D, np.nan)
        for lay in (0, 1):
            gap = pr[lay] - v.prof_c[lay]                 # >0：概念圖這一欄有更高的近／中景
            g = np.convolve(np.clip(gap, 0, None), np.ones(7) / 7, "same")
            if g.max() < 0.03: continue
            xc = int(np.argmax(g))
            sel = lr == lay
            if not sel.any(): continue
            for q in (0.25, 0.5, 0.75):
              for lat in (0.0, -1.5, 1.5):
                dist = float(np.nanquantile(np.where(sel, Dv, np.nan), q))
                out += dup_at(units, v, xc, lay, dist, lat, ground_z, ntri, budget, dup_n)
    return out


def dup_at(units, v, xc, lay, dist, lat, ground_z, ntri, budget, dup_n):
    out = []
    dirx = v.dn[FH // 2, xc]; dh = np.array([dirx[0], dirx[1], 0.0]); dh /= max(1e-6, np.linalg.norm(dh))
    P = v.loc + dh * dist / max(0.2, float(np.dot(dh, v.f))) + np.array([dh[1], -dh[0], 0.0]) * lat
    gz = ground_z(P[0], P[1])
    gz = 0.0 if gz is None else gz
    # 要多高：概念圖剖面那一列的仰角
    row = v.prof_c[lay, xc] * FH; dr = v.dn[min(FH - 1, int(row)), xc]
    ang = math.atan2(dr[2], math.hypot(dr[0], dr[1]))
    hreq = v.loc[2] + math.tan(ang) * float(np.linalg.norm(P[:2] - v.loc[:2])) - gz
    if hreq < 0.4: return out
    src = [u for u in units if u.alive and u.dup_of is None and u.objs and (u.mx[2] - u.mn[2]) > 0.3]
    src = sorted(src, key=lambda u: abs(math.log(max(0.1, (u.mx[2] - u.mn[2])) / hreq)))[:3]
    for u in src:
        if ntri + u.ntri > budget: continue
        lo, hi = (0.9, 1.15) if BLD_RE.search(u.name) else (0.9, 1.1) if PROP_RE.search(u.name) else (0.75, 1.35)
        s = min(hi, max(lo, hreq / (u.mx[2] - u.mn[2])))
        d = u.clone("%s_sl%d" % (u.name, dup_n + 1))
        t = np.array([P[0] - u.piv[0], P[1] - u.piv[1], gz - u.piv[2]])
        out.append(("dup", d, t, s))
    return out


def apply_to_blender(units, rep):
    """把結果寫回 Blender：整個物件改矩陣、拆出來的小群改頂點；複製的單元複製物件（共用網格資料＝glTF 實例）"""
    def Tm(u):
        S = Matrix.Diagonal((u.s, u.s, u.s, 1.0)); P = Matrix.Translation(Vector(u.piv.tolist())); Pi = Matrix.Translation(Vector((-u.piv).tolist()))
        return Matrix.Translation(Vector(u.t.tolist())) @ P @ S @ Pi
    done_mesh = set()
    for u in units:
        if not u.alive: continue
        if np.allclose(u.t, 0) and abs(u.s - 1) < 1e-9: continue
        T = Tm(u)
        if u.dup_of is None:
            for o in u.objs: o.matrix_world = T @ o.matrix_world
            for ob, polys, verts in u.parts:
                xform_verts(ob, verts, T, done_mesh)
        else:
            for o in u.objs:
                copy_tree(o, None, T, u.name)
            for ob, polys, verts in u.parts:
                dup_faces(ob, polys, T)
    bpy.context.view_layer.update()


def xform_verts(ob, verts, T, done_mesh):
    if ob.data.users > 1 and ob.data.name not in done_mesh: ob.data = ob.data.copy()
    done_mesh.add(ob.data.name)
    M = ob.matrix_world; Mi = M.inverted(); A = Mi @ T @ M
    for i in verts: ob.data.vertices[int(i)].co = A @ ob.data.vertices[int(i)].co
    ob.data.update()


def dup_faces(ob, polys, T):
    bm = bmesh.new(); bm.from_mesh(ob.data); bm.faces.ensure_lookup_table()
    fs = [bm.faces[int(i)] for i in polys]
    r = bmesh.ops.duplicate(bm, geom=fs)
    M = ob.matrix_world; A = M.inverted() @ T @ M
    for v in [g for g in r["geom"] if isinstance(g, bmesh.types.BMVert)]: v.co = A @ v.co
    bm.to_mesh(ob.data); bm.free(); ob.data.update()


def copy_tree(o, parent, T, name):
    c = o.copy()   # 共用網格資料
    c.name = name if parent is None else o.name + "_" + name
    bpy.context.scene.collection.objects.link(c)
    if parent is None: c.parent = None; c.matrix_world = T @ o.matrix_world
    else: c.parent = parent; c.matrix_parent_inverse = o.matrix_parent_inverse.copy()
    for ch in o.children: copy_tree(ch, c, T, name)
    return c


def export(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", export_yup=True, export_apply=False, export_extras=True)


if __name__ == "__main__":
    job = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf8"))
    main(job)
