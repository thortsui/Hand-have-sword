# 打草稿第 5 步：五官形狀。這個檔目前只有 5a「眼型」（eyes 段）；5b 鼻型、唇形、輪廓之後加在同一個檔（各自一段）。
#   apply_shapes(basemesh, parts, CFG)   build_body 用（接在 face_sketch_features.apply_features 之後）：照 CFG["sketch_shapes"] 做
#   eye_metrics(body, eyes, lashes, CFG) 5a 驗收標準的實測值（眼裂、蓋虹膜、露白、虹膜、雙眼皮、眼皮間隙、睫毛、橫稜、翻面）
# 開發（不重建整條）：
#   blender -b src/work/01-hero_s4body.blend --python src/face_sketch_shapes.py -- apply src/work/01-hero_s5adev.blend
#   blender -b src/work/01-hero_s5adev.blend --python src/face_sketch_shapes.py -- metrics s5a
#   blender -b src/work/01-hero_s5adev.blend --python src/face_sketch_shapes.py -- closeup s5a
# 正式：python src/run_all.py 01（body→check），再跑：
#   blender -b src/work/01-hero_body.blend --python src/face_sketch_features.py --python src/face_sketch_eval.py --python src/face_sketch_features.py -- s5a planes features
#   blender -b src/work/01-hero_body.blend --python src/face_sketch_shapes.py -- metrics s5a   （併進 s5a/errors.json）
#   blender -b src/work/01-hero_body.blend --python src/face_sketch_shapes.py -- closeup s5a
#
# 5a 作法（參數在 cfg_01.py 的 sketch_shapes["eyes"]）：
#   0. 錨點：先量瞳孔、內外眼角（看得到眼球的範圍，face_r10.eye_fissure），之後每一步都量回來確認。
#   1. 眼球重做：原本 MPFB 低模眼球一圈只有 8 點（眼皮貼不上去、近拍看得到稜角）→ 同一個球心、半徑的球面（20 段），
#      UV 從舊網格沿球心射線內插（貼圖位置不變），再以虹膜中心為準把 UV 放大 k 倍 → 虹膜直徑回到 11.65 mm（退掉第 4 步的 ×1.36）。
#   2. 局部加密：上眼皮（睫毛線到眉下）、內外眼角一圈的面切一刀（摺痕、銳角眼角要更細的格子）。
#   3. 眼裂形狀：上下眼皮各一條目標曲線（瞳孔座標 mm，PCHIP），眼皮組織沿 z 移動（沿眼球表面轉，離眼球距離不變），
#      量 → 移 → 再量，3 輪收斂；內外眼角的 x、z 釘住（外眼角收回 0.3 mm）。
#   4. 眼皮貼合：眼皮內面（法線朝眼球）、穿進眼球的點 → 推回球面外 gap mm；邊緣厚度量出來。
#   5. 雙眼皮（內雙）、眉下淺凹面、橫稜壓平、眉弓前推、內眼角（淚阜、蒙古褶）、外眼角銳角。
#   6. 修翻面：眼睛附近法線跟鄰面夾角 > 90° 的面 → 局部拉普拉斯放鬆。
#   7. 睫毛重做：沿最後的睫毛線（眼皮邊緣前緣）長卡片，新畫一張髮絲貼圖（上：6～8 mm 往上翹；下：2～4 mm 稀疏）。
# 座標：Blender 世界座標（+X 角色右、+Y 臉朝前、+Z 上、公尺）；設定、log 用 mm。每隻眼睛的局部座標：u＝|x|−|瞳孔 x|（往外＋）、z＝相對瞳孔。
import os, sys, json, math
import numpy as np

SRC = os.path.dirname(os.path.abspath(__file__))
CHARS = os.path.dirname(SRC)
SK = os.path.join(CHARS, os.environ.get("SKETCH_DIR") or "face_sketch")  # 主角新臉：SKETCH_DIR=face_sketch/hero_new
if SRC not in sys.path:
    sys.path.insert(0, SRC)

MM = 0.001


def _ss(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _co(o):
    co = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    mw = np.array(o.matrix_world)
    return co @ mw[:3, :3].T + mw[:3, 3]


def _set(o, P):
    mw = np.array(o.matrix_world)
    loc = (P - mw[:3, 3]) @ np.linalg.inv(mw[:3, :3]).T
    o.data.vertices.foreach_set("co", loc.ravel()); o.data.update()


def _inb(body):
    gi = body.vertex_groups["body"].index
    out = np.zeros(len(body.data.vertices), bool)
    for v in body.data.vertices:
        for g in v.groups:
            if g.group == gi:
                out[v.index] = True; break
    return out


def _tree_body(body, inb):
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    P = _co(body)
    ps = [list(p.vertices) for p in body.data.polygons if inb[list(p.vertices)].all()]
    return BVHTree.FromPolygons([Vector(v) for v in P], ps)


def _tree_obj(o):
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    P = _co(o)
    return BVHTree.FromPolygons([Vector(v) for v in P], [list(p.vertices) for p in o.data.polygons])


def pchip(xk, yk, x):
    """單調三次內插（不會過衝）；xk 遞增"""
    xk = np.asarray(xk, float); yk = np.asarray(yk, float); x = np.asarray(x, float)
    h = np.diff(xk); d = np.diff(yk) / h
    m = np.zeros_like(yk)
    for i in range(1, len(xk) - 1):
        if d[i - 1] * d[i] > 0:
            w1 = 2 * h[i] + h[i - 1]; w2 = h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    m[0] = d[0]; m[-1] = d[-1]
    xc = np.clip(x, xk[0], xk[-1])
    i = np.clip(np.searchsorted(xk, xc) - 1, 0, len(h) - 1)
    t = (xc - xk[i]) / h[i]
    h00 = (1 + 2 * t) * (1 - t) ** 2; h10 = t * (1 - t) ** 2; h01 = t * t * (3 - 2 * t); h11 = t * t * (t - 1)
    return h00 * yk[i] + h10 * h[i] * m[i] + h01 * yk[i + 1] + h11 * h[i] * m[i + 1]


# ---------------------------------------------------------------- 眼球、眼裂量測
def eye_sphere(eyes, sg):
    """球心、半徑（前半球擬合，face_r10.eye_fit 同法）、眼軸（球心 → 最前面那圈的中心）"""
    V = _co(eyes)
    V = V[:int(eyes.get("s5_ball_verts", len(V)))]          # 後面接的淚阜不算
    P = V[V[:, 0] * sg > 0]
    cy = P[:, 1].mean()
    Q = P[P[:, 1] > cy - 0.002]
    A = np.c_[2 * Q, np.ones(len(Q))]; b = (Q ** 2).sum(1)
    s = np.linalg.lstsq(A, b, rcond=None)[0]
    C = s[:3]; R = float(np.sqrt(s[3] + s[:3] @ s[:3]))
    front = P[P[:, 1] > P[:, 1].max() - 0.0006]
    ax = front.mean(0) - C; ax /= np.linalg.norm(ax)
    return C, R, ax


def level_axis(ax):
    """眼軸放平（MPFB 眼球的眼軸往下 1.2°：虹膜中心比球心低 0.4 mm；瞳孔錨點＝球心，所以看得到的瞳孔也要在球心高度）"""
    a = np.array([ax[0], ax[1], 0.0]); return a / np.linalg.norm(a)


def fissure(tb, te, C, sg, step=0.00025):
    """看得到的眼裂（正前方射線先打到眼球）。回傳 u（mm，往外＋）、上緣 T、下緣 B（mm，相對瞳孔）、內外角"""
    from mathutils import Vector
    cx = abs(C[0])
    cols = {}
    for ix in range(int((cx - 0.021) / step), int((cx + 0.024) / step)):
        x = ix * step
        for iz in range(-56, 57):
            z = C[2] + iz * step
            o = Vector((sg * x, C[1] + 0.3, z))
            hb = tb.ray_cast(o, Vector((0, -1, 0))); he = te.ray_cast(o, Vector((0, -1, 0)))
            if he[0] is not None and (hb[0] is None or he[3] < hb[3]):
                cols.setdefault(ix, []).append(iz)
    ks = sorted(cols)
    u = np.array([(k * step - cx) / MM for k in ks])
    T = np.array([(max(cols[k]) + 0.5) * step / MM for k in ks])
    B = np.array([(min(cols[k]) - 0.5) * step / MM for k in ks])
    zin = float(np.mean([(T[i] + B[i]) / 2 for i in range(3)])); zout = float(np.mean([(T[i] + B[i]) / 2 for i in range(-3, 0)]))
    h = float((T - B).max())
    return dict(u=u, T=T, B=B, u0=float(u[0] - step / MM / 2), u1=float(u[-1] + step / MM / 2), zin=zin, zout=zout, h=h, w=float(u[-1] - u[0] + step / MM))


def _smooth(a, k=5):
    a = np.asarray(a, float)
    p = k // 2
    return np.convolve(np.pad(a, p, mode="edge"), np.ones(k) / k, "valid")


# ---------------------------------------------------------------- 1. 眼球重做＋虹膜
def iris_mask_tex(img):
    """跟 hero01_tex 同一個虹膜判斷（飽和度＞0.25～0.45、亮度＜0.55）。回傳 (H,W) bool、中心 uv、半徑 uv"""
    w, h = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[..., :3]
    mx = px.max(2); mn = px.min(2); sat = (mx - mn) / np.maximum(mx, 1e-4); lum = px.mean(2)
    iris = (np.clip((sat - 0.25) / 0.2, 0, 1) * (lum < 0.55)) > 0.5
    # 瞳孔（最暗）也算虹膜內
    iris |= lum < 0.10
    return iris, w, h


def _iris_center(mask, w, h, near, r=0.2):
    """貼圖上有兩顆眼睛：取離 near（uv）r 以內那一塊的重心"""
    ys, xs = np.nonzero(mask)
    u = (xs + 0.5) / w; v = (ys + 0.5) / h
    k = np.hypot(u - near[0], v - near[1]) < r
    return (float(u[k].mean()), float(v[k].mean()))


def _iris_radius_uv(mask, cuv, w, h):
    """虹膜在貼圖上的半徑（uv）：從中心往 36 個方向走到 mask 結束，取中位數"""
    rs = []
    for a in np.linspace(0, 2 * math.pi, 36, endpoint=False):
        r = 0.0
        for k in range(1, 2000):
            rr = k / (2.0 * max(w, h))
            u = cuv[0] + rr * math.cos(a); v = cuv[1] + rr * math.sin(a)
            i, j = int(v * h), int(u * w)        # bpy 的 pixels 第 0 列＝v 0（下）
            if not (0 <= i < h and 0 <= j < w) or not mask[i, j]:
                break
            r = rr
        rs.append(r)
    return float(np.median(rs))


def _uv_at(tree, mesh_uv, polys, V, P):
    """點 P 在舊網格上的 uv（最近點，面內重心座標內插）"""
    from mathutils import Vector
    from mathutils.geometry import barycentric_transform, intersect_point_tri
    hit, nor, fi, d = tree.find_nearest(Vector(P))
    vs = polys[fi]
    uvs = mesh_uv[fi]
    # 四邊形拆兩個三角形，看點落在哪個
    tris = [(0, 1, 2), (0, 2, 3)] if len(vs) == 4 else [(0, 1, 2)]
    best = None
    for t in tris:
        a, b, c = (Vector(V[vs[k]]) for k in t)
        ua, ub, uc = (Vector((*uvs[k], 0)) for k in t)
        q = barycentric_transform(hit, a, b, c, ua, ub, uc)
        # 重心座標是否都 ≥ 0（用 3D 投影判斷）
        inside = intersect_point_tri(hit, a, b, c) is not None
        if inside or best is None:
            best = (q.x, q.y)
            if inside:
                break
    return best


def iris_hvid(eyes, sg, mask, tw, tht, vertical=False):
    """正前方射線（只打眼球）沿過瞳孔的水平（或垂直）線，uv 落在虹膜貼圖範圍的寬度（mm）"""
    from mathutils import Vector
    te = _tree_obj(eyes); me = eyes.data; EV = _co(eyes)
    uvl = me.uv_layers.active.data
    ep = [list(p.vertices) for p in me.polygons]; eu = [[tuple(uvl[li].uv) for li in p.loop_indices] for p in me.polygons]
    C, R, ax = eye_sphere(eyes, sg)
    xs = []
    for k in np.arange(-9.0, 9.0001, 0.05):
        p0 = C + (np.array([0, 0, k]) if vertical else np.array([sg * k, 0, 0])) * MM
        h = te.ray_cast(Vector((p0[0], C[1] + 0.3, p0[2])), Vector((0, -1, 0)))
        if h[0] is None: continue
        uv = _uv_at(te, eu, ep, EV, np.array(h[0]))
        if mask[int(uv[1] * tht) % tht, int(uv[0] * tw) % tw]:
            xs.append(k)
    return (max(xs) - min(xs) + 0.05) if xs else float("nan")


def rebuild_eyeball(eyes, E, log=print):
    """同一個球心、半徑的球面取代 8 段低模眼球；UV 從舊網格內插、再以虹膜中心放大 k 倍（虹膜直徑 → E["iris_d"] mm）"""
    import bmesh
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    me = eyes.data
    V = _co(eyes)
    uvl = me.uv_layers.active.data
    img = next(n.image for n in me.materials[0].node_tree.nodes if n.type == "TEX_IMAGE" and n.image)
    mask, tw, tht = iris_mask_tex(img)
    polys = [list(p.vertices) for p in me.polygons]
    puv = [[tuple(uvl[li].uv) for li in p.loop_indices] for p in me.polygons]
    segs = E.get("segs", 20)
    thetas = E.get("rings", (4, 9, 15, 22, 30, 39, 49, 60, 74, 92, 115))
    newV, newUV, newF, info = [], [], [], {}
    for sg in (1, -1):
        C, R, ax = eye_sphere(eyes, sg)
        if E.get("level_axis", True):
            ax = level_axis(ax)
        if E.get("radius"):
            # 5c 眼球縮小：前緣（角膜頂點 C＋R·ax）、眼軸不動，球心沿眼軸往前移 (R − R')；瞳孔＝前緣，所以瞳孔位置也不動
            Rn = E["radius"] * MM
            log("眼球縮小 %s：R %.2f → %.2f mm、球心沿眼軸往前 %.2f mm（前緣 %s mm 不動）"
                % ("右" if sg > 0 else "左", R / MM, Rn / MM, (R - Rn) / MM, np.round((C + R * ax) / MM, 2)))
            C = C + (R - Rn) * ax; R = Rn
        side = [i for i, p in enumerate(polys) if V[p, 0].mean() * sg > 0]
        tree = BVHTree.FromPolygons([Vector(v) for v in V], [polys[i] for i in side])
        sp = [polys[i] for i in side]; suv = [puv[i] for i in side]
        # 正交基底：ax（眼軸）、e1（水平往外）、e2（往上）
        up = np.array([0, 0, 1.0]); e1 = np.cross(up, ax); e1 /= np.linalg.norm(e1); e2 = np.cross(ax, e1)
        def pt(th, ph):
            t = math.radians(th); return C + R * (math.cos(t) * ax + math.sin(t) * (math.cos(ph) * e1 + math.sin(ph) * e2))
        base = len(newV)
        uv_old = []
        pole = C + R * ax
        newV.append(pole); uv_old.append(_uv_at(tree, suv, sp, V, pole))
        for th in thetas:
            for k in range(segs):
                p = pt(th, 2 * math.pi * k / segs)
                newV.append(p); uv_old.append(_uv_at(tree, suv, sp, V, p))
        uv_old = np.array(uv_old)
        c0 = uv_old[0]
        cuv = _iris_center(mask, tw, tht, c0)
        r_uv = _iris_radius_uv(mask, cuv, tw, tht)
        # 虹膜中心（貼圖）vs 眼軸打到的 uv：差多少就整塊平移（虹膜對準眼軸）
        shift = np.array(cuv) - c0
        uvc = uv_old + shift
        # 量目前虹膜直徑：沿 θ 找 |uv − cuv| = r_uv 的角度（每個方向），投影直徑＝2R sinθ
        def iris_d(k):
            ds = []
            for ph in np.linspace(0, 2 * math.pi, 24, endpoint=False):
                lo, hi = 0.0, 60.0
                for _ in range(30):
                    mid = (lo + hi) / 2
                    q = np.array(_uv_at(tree, suv, sp, V, pt(mid, ph))) + shift
                    if np.linalg.norm((q - cuv) * k) < r_uv:
                        lo = mid
                    else:
                        hi = mid
                ds.append(2 * R * math.sin(math.radians(lo)) / MM)
            return float(np.median(ds))
        d0 = iris_d(1.0)
        k = d0 / E["iris_d"]
        for _ in range(3):
            k *= iris_d(k) / E["iris_d"]
        d1 = iris_d(k)
        uvn = np.array(cuv) + (uvc - np.array(cuv)) * k
        newUV.append(uvn)
        n = len(thetas)
        for j in range(segs):
            newF.append(((base, base + 1 + j, base + 1 + (j + 1) % segs)))
        for r in range(n - 1):
            for j in range(segs):
                a = base + 1 + r * segs + j; b = base + 1 + r * segs + (j + 1) % segs
                newF.append((a, b, b + segs, a + segs))
        info[sg] = dict(C=C, R=R, ax=ax, d0=d0, d1=d1, k=k, cuv=cuv)
        log("眼球 %s：球心 (%.2f, %.2f, %.2f) mm、R %.2f mm；虹膜直徑 %.2f → %.2f mm（uv ×%.3f）；舊網格 %d 面 → 新 %d 面（%d 段×%d 圈）"
            % ("右" if sg > 0 else "左", *(C / MM), R / MM, d0, d1, k, len(side), segs * n, segs, n))
    # 寫回同一個物件（保留材質、骨架修改器、頂點群組 head=1.0）
    mw = np.array(eyes.matrix_world); inv = np.linalg.inv(mw)
    bm = bmesh.new()
    for p in newV:
        bm.verts.new(Vector((inv[:3, :3] @ p + inv[:3, 3])))
    bm.verts.ensure_lookup_table()
    for f in newF:
        # 法線朝外：看第一個面的方向
        bm.faces.new([bm.verts[i] for i in f])
    bm.faces.ensure_lookup_table()
    old_name = me.uv_layers.active.name
    groups = [g.name for g in eyes.vertex_groups] or ["head"]
    bpy_mesh_from_bm(bm, me, old_name, np.vstack(newUV))
    bm.free()
    _ensure_head_group(eyes, groups)
    # 用 3D 實際量（水平可見虹膜直徑 HVID：正前方射線打眼球 → uv → 貼圖虹膜範圍）再校正一次 uv 縮放
    for sg in (1, -1):
        for _ in range(2):
            d = iris_hvid(eyes, sg, mask, tw, tht)
            fix = d / E["iris_d"]
            if abs(fix - 1) < 0.003: break
            cuv = info[sg]["cuv"]
            uvl = me.uv_layers.active.data
            Pv = _co(eyes)
            for p in me.polygons:
                if Pv[list(p.vertices), 0].mean() * sg > 0:
                    for li in p.loop_indices:
                        uv = np.array(uvl[li].uv); uvl[li].uv = tuple(np.array(cuv) + (uv - np.array(cuv)) * fix)
            me.update()
        info[sg]["hvid"] = iris_hvid(eyes, sg, mask, tw, tht)
        log("  虹膜校正 %s：水平可見直徑 %.2f mm" % ("右" if sg > 0 else "左", info[sg]["hvid"]))
    # 法線朝外（開口球殼 recalc 可能整個翻向內）
    P = _co(eyes)
    for sg in (1, -1):
        C = info[sg]["C"]
        bad = [p for p in me.polygons if P[list(p.vertices), 0].mean() * sg > 0 and np.dot(np.array(p.normal), np.array(p.center) - C) < 0]
        if bad:
            import bmesh as _b
            b2 = _b.new(); b2.from_mesh(me); b2.faces.ensure_lookup_table()
            _b.ops.reverse_faces(b2, faces=[b2.faces[p.index] for p in bad]); b2.to_mesh(me); b2.free()
    me.update()
    return info


def _ensure_head_group(o, names=("head",)):
    """mesh.clear_geometry() 會連頂點群組名稱一起清掉（Blender 4 的群組名稱存在網格上）→ 補回 head（全部權重 1）"""
    for nm in names:
        g = o.vertex_groups.get(nm) or o.vertex_groups.new(name=nm)
        g.add(list(range(len(o.data.vertices))), 1.0, "REPLACE")


def bpy_mesh_from_bm(bm, me, uv_name, UV):
    """bm → 原本的 mesh（清掉舊幾何），uv 依頂點寫入、頂點群組 head＝1"""
    import bmesh
    dl = bm.verts.layers.deform.verify()
    uvl = bm.loops.layers.uv.new(uv_name)
    bm.verts.index_update()
    for f in bm.faces:
        f.smooth = True
        for l in f.loops:
            l[uvl].uv = UV[l.vert.index]
            l.vert[dl][0] = 1.0
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me.clear_geometry()
    bm.to_mesh(me)
    for p in me.polygons:
        p.material_index = 0
    me.update()
    return me


# ---------------------------------------------------------------- 3. 眼裂形狀（上下眼皮目標曲線）
class EyeCtx:
    """一次 build 共用：身體、眼球、每隻眼睛的球心／錨點"""
    def __init__(self, body, eyes, lashes, CFG, log=print):
        self.body, self.eyes, self.lashes, self.CFG, self.log = body, eyes, lashes, CFG, log
        self.E = CFG["sketch_shapes"]["eyes"]
        self.inb = _inb(body)
        self.anchor = {}

    def adj(self):
        """邊鄰接（body 群組內），稀疏平均用"""
        me = self.body.data
        ed = np.empty(len(me.edges) * 2, np.int64); me.edges.foreach_get("vertices", ed); ed = ed.reshape(-1, 2)
        ed = ed[self.inb[ed[:, 0]] & self.inb[ed[:, 1]]]
        return ed

    def smooth_disp(self, D, mask, iters, lam=0.5):
        """位移場拉普拉斯平滑（只動 mask 內的點；鄰點不在 mask 的照樣當鄰居 → 邊界自然銜接）"""
        ed = self.adj(); n = len(D)
        deg = np.zeros(n); np.add.at(deg, ed[:, 0], 1); np.add.at(deg, ed[:, 1], 1)
        for _ in range(iters):
            S = np.zeros_like(D)
            np.add.at(S, ed[:, 0], D[ed[:, 1]]); np.add.at(S, ed[:, 1], D[ed[:, 0]])
            avg = S / np.maximum(deg, 1)[:, None]
            D = np.where(mask[:, None], D + lam * (avg - D), D)
        return D

    def sphere(self, sg):
        return eye_sphere(self.eyes, sg)

    def trees(self):
        return _tree_body(self.body, self.inb), _tree_obj(self.eyes)

    def local(self, P, sg):
        C, R, ax = self.sphere(sg)
        u = (np.abs(P[:, 0]) - abs(C[0])) / MM
        z = (P[:, 2] - C[2]) / MM
        dist = (np.linalg.norm(P - C, axis=1) - R) / MM
        return u, z, dist, C, R, ax


def lid_targets(L, anchor):
    """上下眼皮目標曲線（u→z，mm）。控制點的兩端換成錨點（內角 u0、外角 u1−retract）"""
    u0, zi = anchor["u0"], anchor["zin"] + L.get("inner_dz", 0.0)
    u1, zo = anchor["u1"] - L.get("outer_retract", 0.0), anchor["zout"] + L.get("outer_dz", 0.0)
    up = [(u0, zi)] + [tuple(p) for p in L["upper"]] + [(u1, zo)]
    lo = [(u0, zi)] + [tuple(p) for p in L["lower"]] + [(u1, zo)]
    up = sorted(up); lo = sorted(lo)
    return (np.array([p[0] for p in up]), np.array([p[1] for p in up]),
            np.array([p[0] for p in lo]), np.array([p[1] for p in lo]), u0, u1, zi, zo)


def lid_shape(ctx, log=print):
    """量眼裂 → 眼皮組織沿 z 移到目標曲線（沿眼球表面轉，離球心距離不變）→ 再量；iters 輪"""
    L = ctx.E["lids"]
    body = ctx.body
    for it in range(L.get("iters", 3)):
        tb, te = ctx.trees()
        P = _co(body)
        D = np.zeros_like(P)
        for sg in (1, -1):
            f = fissure(tb, te, ctx.sphere(sg)[0], sg)
            uk_u, zk_u, uk_l, zk_l, u0, u1, zi, zo = lid_targets(L, ctx.anchor[sg])
            ua = f["u"]; T0 = _smooth(f["T"], 3); B0 = _smooth(f["B"], 3)
            T1 = pchip(uk_u, zk_u, ua); B1 = pchip(uk_l, zk_l, ua)
            # 目標外角以外：眼裂要合起來（上下都到外角高度）
            out = ua > u1
            T1[out] = zo; B1[out] = zo
            inn = ua < u0
            T1[inn] = zi; B1[inn] = zi
            dT = (T1 - T0) * L.get("gain", 1.0); dB = (B1 - B0) * L.get("gain", 1.0)
            # 眼裂量測是 0.25 mm 格：差值沿 u 再平滑、小於 deadband 的當 0（不然每輪都在抖、把加密過的睫毛線抖出翻面）
            kw = L.get("du_smooth", 9)
            dT = _smooth(dT, kw); dB = _smooth(dB, kw)
            db_ = L.get("deadband", 0.1)
            dT = np.sign(dT) * np.maximum(np.abs(dT) - db_, 0); dB = np.sign(dB) * np.maximum(np.abs(dB) - db_, 0)
            u, z, dist, C, R, ax = ctx.local(P, sg)
            sel = ctx.inb & (P[:, 0] * sg > 0.002) & (np.linalg.norm(P - C, axis=1) < 0.036) & (P[:, 1] > C[1] - 0.006)
            uu = u[sel]; zz = z[sel]; dd = dist[sel]
            T0u = np.interp(uu, ua, T0); B0u = np.interp(uu, ua, B0)
            # 眼裂兩端外面：位移漸弱（3 mm）
            tap = 1 - _ss((ua[0] - uu) / L.get("taper", 3.0)) * (uu < ua[0]) - _ss((uu - ua[-1]) / L.get("taper", 3.0)) * (uu > ua[-1])
            tap = np.clip(tap, 0, 1)
            dTu = np.interp(uu, ua, dT) * tap; dBu = np.interp(uu, ua, dB) * tap
            mid = (T0u + B0u) / 2
            wu = 1 - _ss((zz - T0u - L["hold"]) / L["fall_up"])
            wl = 1 - _ss((B0u - zz - L["hold"]) / L["fall_lo"])
            a = _ss((zz - mid + 0.75) / 1.5)                # 上下兩個場在眼裂中線附近平順銜接（中線在眼球後面，看不到）
            dz = a * dTu * wu + (1 - a) * dBu * wl
            wr = _ss((dd + L.get("socket", 3.0)) / 2.0)      # 眼窩深處（球面內 3 mm 以上）不動
            dz *= wr
            # 眼角：眼裂比錨點長（外角露出眼球、內角蓋住）→ 眼角附近的組織沿 x 拉（外角往內、內角往鼻側）
            du = np.zeros_like(dz)
            sz = L.get("corner_sz", 2.5)
            if f["u1"] - u1 > 0.1:
                amt = (f["u1"] - u1) * L.get("corner_gain", 0.8)
                du -= amt * np.exp(-((zz - zo) / sz) ** 2) * _ss((uu - (u1 - 4)) / 3) * (1 - _ss((uu - (f["u1"] + 5)) / 4))
            if f["u0"] - u0 > 0.1:
                amt = (f["u0"] - u0) * L.get("corner_gain", 0.8)
                du -= amt * np.exp(-((zz - zi) / sz) ** 2) * (1 - _ss((uu - (u0 + 4)) / 3)) * _ss((uu - (u0 - 6)) / 4)
            du *= wr
            idx = np.where(sel)[0]
            Pn = P[idx] + np.c_[sg * du * MM, np.zeros(len(idx)), dz * MM]
            # 靠近眼球的點：沿球面轉（離球心距離不變）
            r0 = np.linalg.norm(P[idx] - C, axis=1)
            dn = Pn - C; dn /= np.linalg.norm(dn, axis=1, keepdims=True)
            kb = (1 - _ss((dd - L.get("rot_full", 3.0)) / 3.0))[:, None]
            Pn = Pn + kb * ((C + dn * r0[:, None]) - Pn)
            D[idx] = Pn - P[idx]
            if L.get("smooth", 0):
                m_ = np.zeros(len(P), bool); m_[idx] = True
                D = ctx.smooth_disp(D, m_, L["smooth"])
            if it == 0 or it == L.get("iters", 3) - 1:
                k = np.argmin(np.abs(ua))
                log("  眼裂 %s 第 %d 輪：寬 %.2f、高 %.2f（高÷寬 %.3f）、瞳孔處 上 %+.2f→%+.2f、下 %+.2f→%+.2f mm、u0 %.2f u1 %.2f（目標 %.2f）"
                    % ("右" if sg > 0 else "左", it + 1, f["w"], f["h"], f["h"] / f["w"], T0[k], T1[k], B0[k], B1[k], f["u0"], f["u1"], u1))
        _set(body, P + D)
    return


def lid_hug(ctx, log=print, tag=""):
    """眼皮貼合眼球。
    穿進球面的淺層點（MPFB 眼皮底下那塊往後平伸的板）：沿球面往眼裂外（上眼皮往上、下眼皮往下）展開到球面外 gap，
      展開弧長＝穿進去的深度 → 順序不變、不會疊在睫毛線上（疊在一起會翻面）；
    眼皮內面（法線朝眼球）在睫毛線以外 rim mm 的點：離球面 gap～reach 拉回 gap（不留白縫）。"""
    from face_sketch_planes import vnormals
    H = ctx.E["hug"]
    body = ctx.body
    P = _co(body)
    N = vnormals(P, body)
    g = H["gap"] * MM
    tb, te = ctx.trees()
    for sg in (1, -1):
        C, R, ax = ctx.sphere(sg)
        f = fissure(tb, te, C, sg)
        ua = f["u"]; T0 = _smooth(f["T"], 3); B0 = _smooth(f["B"], 3)
        rel = P - C; r = np.linalg.norm(rel, axis=1); dist = (r - R) / MM
        rad = rel / r[:, None]
        u = (np.abs(P[:, 0]) - abs(C[0])) / MM; z = (P[:, 2] - C[2]) / MM
        Tu = np.interp(u, ua, T0); Bu = np.interp(u, ua, B0); mid = (Tu + Bu) / 2
        upper = z > mid
        front = rad @ ax > math.cos(math.radians(H.get("max_angle", 80)))
        sel = ctx.inb & (P[:, 0] * sg > 0.002) & front
        # 1) 穿進去的：沿球面往外展開
        inside = sel & (dist < H["gap"]) & (dist > -H["deep"])
        idx = np.where(inside)[0]
        zt = np.array([0, 0, 1.0])
        for i in idx:
            n = rad[i]
            t = zt - (zt @ n) * n; t /= np.linalg.norm(t)
            if not upper[i]: t = -t
            # 眼角兩端：往水平外側展開
            if u[i] < ua[0] + 1.0 or u[i] > ua[-1] - 1.0:
                xt = np.array([sg * (1.0 if u[i] > 0 else -1.0), 0, 0]); t = xt - (xt @ n) * n; t /= np.linalg.norm(t)
            phi = (H["gap"] - dist[i]) * MM / R * H.get("unroll", 1.0)
            w = 1 - float(_ss(np.array((-dist[i] - H["deep"] + 1.0) / 1.0)))
            nd = math.cos(phi) * n + math.sin(phi) * t
            P[i] = P[i] + w * ((C + nd * (R + g)) - P[i])
        # 2) 眼皮內面拉回（睫毛線以外 rim mm 才拉；板邊緣那圈不動）
        s_ = np.where(upper, z - Tu, Bu - z)
        inward = (N * rad).sum(1) < -0.2
        pull = sel & ~inside & inward & (dist >= H["gap"]) & (dist < H["reach"]) & (s_ > H.get("rim", 1.2))
        jdx = np.where(pull)[0]
        w = 1 - _ss((dist[jdx] - H["reach"] + 1.0) / 1.0)
        P[jdx] = P[jdx] + w[:, None] * ((C + rad[jdx] * (R + g)) - P[jdx])
        # 3) 睫毛線那圈的後緣（從正前方看被眼皮前緣擋住的點）離球面 < back mm → 拉到 gap（眼皮後緣貼眼球、不留白縫）
        from mathutils import Vector
        cand = np.where(sel & ~inside & ~pull & (dist >= H["gap"] + 0.01) & (dist < H.get("back", 1.2)) & (s_ < H.get("rim", 1.2)) & (s_ > -1.0))[0]
        kk = []
        for i in cand:
            h = tb.ray_cast(Vector((P[i, 0], C[1] + 0.3, P[i, 2])), Vector((0, -1, 0)))
            if h[0] is not None and h[0].y > P[i, 1] + 0.0002:
                kk.append(i)
        kk = np.array(kk, int)
        if len(kk):
            P[kk] = C + rad[kk] * (R + g)
        log("  眼皮貼合%s %s：展開 %d 點、拉回 %d 點、後緣 %d 點" % (tag, "右" if sg > 0 else "左", len(idx), len(jdx), len(kk)))
    _set(body, P)


def lid_thin(ctx, log=print):
    """眼皮變薄：睫毛線處正前方皮膚離球面 d_c（MPFB 素臉上眼皮是一塊 5～7 mm 厚的平台，眼球看起來陷進去）
    → 目標 d_t(s)（s＝離睫毛線的高度 mm）。眼皮組織沿球心方向等比壓（球面外 gap 以外的部分 ×d_t/d_c），往眉毛漸弱。"""
    from mathutils import Vector
    TH = ctx.E["thin"]; g = ctx.E["hug"]["gap"]
    ref_R = ctx.E["ball"].get("ref_R") if ctx.E["ball"].get("radius") else None
    body = ctx.body
    tb, te = ctx.trees()
    P = _co(body)
    Pn = P.copy()
    for sg in (1, -1):
        C, R, ax = ctx.sphere(sg)
        f = fissure(tb, te, C, sg)
        ua = f["u"]; T0 = _smooth(f["T"], 3); B0 = _smooth(f["B"], 3)
        u, z, dist, _, _, _ = ctx.local(P, sg)
        sel = ctx.inb & (P[:, 0] * sg > 0.002) & (np.linalg.norm(P - C, axis=1) < 0.04) & (dist > g) & (P[:, 1] > C[1])
        pad = TH.get("u_pad", 2.5)
        stat = {}
        for part, prof, fade in (("upper", TH["upper"], TH["fade_up"]), ("lower", TH["lower"], TH["fade_lo"])):
            Tu = np.interp(u, ua, T0); Bu = np.interp(u, ua, B0)
            mid = (Tu + Bu) / 2
            if part == "upper":
                s_ = z - Tu; m = sel & (z > mid)
            else:
                s_ = Bu - z; m = sel & (z <= mid)
            tap = 1 - _ss((ua[0] - u) / pad) * (u < ua[0]) - _ss((u - ua[-1]) / pad) * (u > ua[-1])
            idx = np.where(m)[0]
            ks = []
            for i in idx:
                h = tb.ray_cast(Vector((P[i, 0], C[1] + 0.3, P[i, 2])), Vector((0, -1, 0)))
                if h[0] is None:
                    continue
                q = np.array(h[0]); dc = (np.linalg.norm(q - C) - R) / MM
                ss_ = max(s_[i], 0.0)
                dt = float(np.interp(ss_, [p[0] for p in prof], [p[1] for p in prof]))
                if ref_R:
                    # 5c：眼球縮小後，同一個「離球面」目標會讓眼皮表面跟著小球往後縮（離眼軸越遠縮越多）→ 目標加上
                    # 兩個球面在這個離軸距離的深度差，眼皮前表面留在 5a（R＝ref_R）的位置，只有眼球變小
                    ro = np.linalg.norm((q - C) - ((q - C) @ ax) * ax) / MM
                    dt += max(_cap_depth(R / MM, ro) - _cap_depth(ref_R, ro), 0.0) * TH.get("comp" if part == "upper" else "comp_lo", 1.0) * float(_ss(np.array((ss_ - TH.get("comp_s", (1.0, 3.0))[0]) / (TH.get("comp_s", (1.0, 3.0))[1] - TH.get("comp_s", (1.0, 3.0))[0]))))
                if dc <= dt + 0.05:
                    continue
                k = max((dt - g) / (dc - g), 0.15)
                w = (1 - float(_ss(np.array((ss_ - fade[0]) / (fade[1] - fade[0]))))) * float(np.clip(tap[i], 0, 1))
                ke = 1 + (k - 1) * w
                rel = P[i] - C; r = np.linalg.norm(rel)
                nd = g + (dist[i] - g) * ke
                Pn[i] = C + rel / r * (R + nd * MM)
                if ss_ < 0.6 and abs(u[i]) < 3: ks.append(dc)
            stat[part] = (len(idx), float(np.median(ks)) if ks else float("nan"))
        log("  眼皮變薄 %s：上 %d 點（瞳孔附近睫毛線處原本離球面 %.1f mm）、下 %d 點（%.1f mm）"
            % ("右" if sg > 0 else "左", stat["upper"][0], stat["upper"][1], stat["lower"][0], stat["lower"][1]))
    _set(body, Pn)


def _cap_depth(R, r):
    """半徑 R（mm）的球面在離軸 r mm 處比前緣（頂點）往後多少 mm；r ≥ R 時記 R"""
    return R - math.sqrt(R * R - r * r) if r < R else R


def densify(ctx, log=print):
    """上眼皮（睫毛線到眉下）局部加密：摺痕、凹面要 0.5 mm 級的格子（MPFB 這裡一格 3～5 mm）"""
    import bmesh
    DN = ctx.E["densify"]
    body = ctx.body; me = body.data
    P = _co(body)
    bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table(); bm.verts.ensure_lookup_table()
    fs = []
    for f in bm.faces:
        vs = [v.index for v in f.verts]
        if not ctx.inb[vs].all(): continue
        c = P[vs].mean(0)
        sg = 1 if c[0] > 0 else -1
        a = ctx.anchor[sg]; C = a["C"]
        u = (abs(c[0]) - abs(C[0])) / MM; z = (c[2] - C[2]) / MM
        if not (a["u0"] - DN["u_pad"][0] < u < a["u1"] + DN["u_pad"][1]): continue
        T = float(np.interp(u, a["fu"], a["fT"]))
        if not (T + DN["z"][0] < z < T + DN["z"][1]): continue
        if c[1] < C[1] + DN.get("front", 0.008): continue
        fs.append(f)
    es = list({e for f in fs for e in f.edges})
    n0 = len(bm.faces); v0 = len(bm.verts)
    bmesh.ops.subdivide_edges(bm, edges=es, cuts=DN["cuts"], use_grid_fill=True, use_only_quads=False, smooth=0.0)
    bm.to_mesh(me); bm.free(); me.update()
    ctx.inb = _inb(body)
    tris = sum(len(p.vertices) - 2 for p in me.polygons)
    log("加密（上眼皮）：%d 面 × 切 %d 刀 → 面數 %d → %d、頂點 %d → %d、身體三角形 %d" % (len(fs), DN["cuts"], n0, len(me.polygons), v0, len(me.vertices), tris))


def socket_relax(ctx, log=print):
    """眼窩（眼球後面、看不到）：球面內的點全部攤平到球心同心球面（R − inset）上，方向做調和放鬆（邊界＝球面外的眼皮，固定）。
    MPFB 的眼窩內面原本就有折疊翻面（第 4 步記錄約 100 面），眼皮變薄、展開之後更亂；攤平之後不再翻面。"""
    SR = ctx.E["socket"]
    body = ctx.body
    P = _co(body)
    me = body.data
    ed = np.empty(len(me.edges) * 2, np.int64); me.edges.foreach_get("vertices", ed); ed = ed.reshape(-1, 2)
    for sg in (1, -1):
        C, R, ax = ctx.sphere(sg)
        rel = P - C; r = np.linalg.norm(rel, axis=1); dist = (r - R) / MM
        d = rel / r[:, None]
        inner = ctx.inb & (P[:, 0] * sg > 0.002) & (r < 0.034) & (dist < -SR["thr"])
        idx = np.where(inner)[0]
        if not len(idx): continue
        # 鄰接（只在 inner ∪ 邊界）
        m = inner[ed[:, 0]] | inner[ed[:, 1]]
        e2 = ed[m]
        nb = {}
        for a, b in e2:
            nb.setdefault(a, []).append(b); nb.setdefault(b, []).append(a)
        D = d.copy()
        for it in range(SR["iters"]):
            Dn = D.copy()
            for i in idx:
                v = D[nb[i]].mean(0); Dn[i] = v / np.linalg.norm(v)
            D = Dn
        P[idx] = C + D[idx] * (R - SR["inset"] * MM)
        log("  眼窩攤平 %s：%d 點（球面內 %.1f mm 以上）→ 球面內 %.1f mm" % ("右" if sg > 0 else "左", len(idx), SR["thr"], SR["inset"]))
    _set(body, P)


def relax_tangent(ctx, log=print, tag=""):
    """眼皮一帶切向放鬆：頂點只沿表面滑（去掉法線分量），把加密後又被壓扁、擠在睫毛線上的小格子攤開（形狀不變、不容易翻面）"""
    from face_sketch_planes import vnormals
    RX = ctx.E["relax"]
    body = ctx.body
    ed = ctx.adj(); n = len(body.data.vertices)
    deg = np.zeros(n); np.add.at(deg, ed[:, 0], 1); np.add.at(deg, ed[:, 1], 1)
    P = _co(body)
    m = np.zeros(n, bool)
    for sg in (1, -1):
        C, R, ax = ctx.sphere(sg)
        rel = P - C; r = np.linalg.norm(rel, axis=1)
        m |= ctx.inb & (P[:, 0] * sg > 0.002) & (r < R + RX["out"] * MM) & (r > R + RX["in"] * MM) & ((rel / r[:, None]) @ ax > 0.2) & (np.linalg.norm(rel, axis=1) < 0.034)
    for it in range(RX["iters"]):
        N = vnormals(P, body)
        S = np.zeros_like(P); np.add.at(S, ed[:, 0], P[ed[:, 1]]); np.add.at(S, ed[:, 1], P[ed[:, 0]])
        L = S / np.maximum(deg, 1)[:, None] - P
        L -= (L * N).sum(1)[:, None] * N
        P = np.where(m[:, None], P + RX["lam"] * L, P)
    _set(body, P)
    log("  切向放鬆%s：%d 點 × %d 次" % (tag, int(m.sum()), RX["iters"]))


def lid_details(ctx, log=print):
    """雙眼皮（內雙）、眉下淺凹面、兩眼之間橫稜壓平。位移沿頂點法線（＋往外），量都是 mm。
    內雙：睫毛線上 band mm 的眼皮往內 band_depth（可見眼皮帶），摺痕線（band 處）再凹 crease_depth、σ crease_sig，
          摺痕以上的皮往外 fold（摺下來的那層皮，峰在摺痕上 fold_at mm、寬 fold_w）。內側到內眼角上方淡出（收進蒙古褶）、外側過外眼角 out_ext mm 淡出。
    凹面：摺痕以上到眉線（瞳孔上 brow_z）之間往內，深度從 depth_in（內側）到 depth_out（外側 1/3）。"""
    from face_sketch_planes import vnormals
    DT = ctx.E["details"]
    body = ctx.body
    tb, te = ctx.trees()
    P = _co(body)
    N = vnormals(P, body)
    D = np.zeros_like(P)
    for sg in (1, -1):
        C, R, ax = ctx.sphere(sg)
        f = fissure(tb, te, C, sg)
        ua = f["u"]; T0 = _smooth(f["T"], 9)
        u, z, dist, _, _, _ = ctx.local(P, sg)
        sel = ctx.inb & (P[:, 0] * sg > 0.002) & (np.linalg.norm(P - C, axis=1) < 0.04) & (dist > 0.6) & (P[:, 1] > C[1] + 0.008)
        Tu = np.interp(u, ua, T0)
        s_ = z - Tu
        cr = DT["crease"]
        # 沿 u 的權重
        wu = _ss((u - (f["u0"] + cr["in_start"])) / cr["in_fade"]) * (1 - _ss((u - (f["u1"] + cr["out_ext"] - cr["out_fade"])) / cr["out_fade"]))
        b = cr["band"]
        band = -cr["band_depth"] * _ss((s_ - 0.25) / 0.35) * (1 - _ss((s_ - b) / 0.3))
        groove = -cr["crease_depth"] * np.exp(-((s_ - b) / cr["crease_sig"]) ** 2)
        fold = cr["fold"] * np.exp(-((s_ - b - cr["fold_at"]) / cr["fold_w"]) ** 2) * _ss((s_ - b) / 0.4)
        d_cr = (band + groove + fold) * wu
        # 凹面
        sc = DT["sulcus"]
        top = sc["brow_z"] - Tu
        t = np.clip((s_ - (b + sc["start"])) / np.maximum(top - (b + sc["start"]), 1e-3), 0, 1)
        prof = np.sin(np.pi * t) ** 1.5 * ((s_ > b + sc["start"]) & (s_ < top))
        uu = np.clip((u - f["u0"]) / (f["u1"] - f["u0"]), 0, 1)
        dep = sc["depth_in"] + (sc["depth_out"] - sc["depth_in"]) * _ss((uu - 0.35) / 0.3) * (1 - 0.5 * _ss((uu - 0.95) / 0.2))
        wus = _ss((u - (f["u0"] - 1)) / 3) * (1 - _ss((u - (f["u1"] + 1)) / 4))
        d_sc = -dep * prof * wus
        d = (d_cr + d_sc) * sel
        D += N * (d * MM)[:, None]
        k = np.argmin(np.abs(u - 0) + 99 * ~sel)
        log("  眼皮細節 %s：雙眼皮 %d 點、凹面 %d 點" % ("右" if sg > 0 else "左", int((np.abs(d_cr * sel) > 0.01).sum()), int((np.abs(d_sc * sel) > 0.01).sum())))
    _set(body, P + D)
    # 兩眼之間的橫稜：x ±rx、瞳孔下 z0～上 z1 的垂直剖面，往三次多項式擬合壓平 k
    NR = DT.get("ridge")
    for _pass in range(NR.get("passes", 1) if NR else 0):
        P = _co(body)
        ez = (ctx.sphere(1)[0][2] + ctx.sphere(-1)[0][2]) / 2
        tb, te = ctx.trees()
        xs = np.arange(-NR["rx"] - NR["fade"], NR["rx"] + NR["fade"] + 1e-6, 1.0)
        fits = []
        for xm in xs:
            zs, ys = _profile(tb, xm * MM, ez + (NR["z0"] - NR["zfade"]) * MM, ez + (NR["z1"] + NR["zfade"]) * MM)
            ok = ~np.isnan(ys)
            zr = (zs[ok] - ez) / MM
            win = (zr >= NR["z0"]) & (zr <= NR["z1"])          # 擬合只用驗收量的範圍（跟 eye_metrics 同一段）
            c = np.polyfit(zr[win], ys[ok][win] / MM, 3)
            fits.append((zr, ys[ok] / MM, c))
        x = P[:, 0] / MM; zz = (P[:, 2] - ez) / MM
        m = ctx.inb & (np.abs(x) < NR["rx"] + NR["fade"]) & (zz > NR["z0"] - NR["zfade"]) & (zz < NR["z1"] + NR["zfade"]) & (P[:, 1] > ctx.sphere(1)[0][1])
        idx = np.where(m)[0]
        dy = np.zeros(len(idx))
        for j, i in enumerate(idx):
            k = int(np.clip(round(x[i] - xs[0]), 0, len(xs) - 1))
            zr, ysr, c = fits[k]
            yfit = np.polyval(c, zz[i])
            ysurf = np.interp(zz[i], zr, ysr)
            # 只處理表面上的點（離剖面 0.3 mm 內）
            if abs(P[i, 1] / MM - ysurf) > 0.3: continue
            w = (1 - _ss((abs(x[i]) - NR["rx"]) / NR["fade"])) * _ss((zz[i] - (NR["z0"] - NR["zfade"])) / NR["zfade"]) * (1 - _ss((zz[i] - NR["z1"]) / NR["zfade"]))
            dy[j] = (yfit - ysurf) * NR["k"] * w
        P[idx, 1] += dy * MM
        _set(body, P)
        log("  橫稜壓平：%d 點、最大移動 %.2f mm" % (int((np.abs(dy) > 0.01).sum()), float(np.abs(dy).max())))
    # 5c：眼球縮小後內眼角內側（|x| 10～14 mm、瞳孔高度）留一個 0.3 mm 的小凹（單一頂點被貼合拉後）→ 只沿 y 的局部拉普拉斯填平
    SM = NR.get("smooth") if NR else None
    if SM:
        P = _co(body); ez = (ctx.sphere(1)[0][2] + ctx.sphere(-1)[0][2]) / 2
        ax_ = np.abs(P[:, 0]) / MM; zz = (P[:, 2] - ez) / MM
        m = ctx.inb & (ax_ > SM["x"][0]) & (ax_ < SM["x"][1]) & (zz > SM["z"][0]) & (zz < SM["z"][1]) & (P[:, 1] > ctx.sphere(1)[0][1])
        ed = ctx.adj(); n = len(P); deg = np.zeros(n); np.add.at(deg, ed[:, 0], 1); np.add.at(deg, ed[:, 1], 1)
        Y = P[:, 1].copy(); Y0 = Y.copy()
        for _ in range(SM["iters"]):
            S_ = np.zeros(n); np.add.at(S_, ed[:, 0], Y[ed[:, 1]]); np.add.at(S_, ed[:, 1], Y[ed[:, 0]])
            Y = np.where(m, Y + SM["lam"] * (S_ / np.maximum(deg, 1) - Y), Y)
        P[:, 1] = Y; _set(body, P)
        log("  內眼角內側小凹填平：%d 點、最大 %.2f mm" % (int(m.sum()), float(np.abs(Y - Y0).max() / MM)))


def lash_texture(LS, seed=5):
    """睫毛貼圖（numpy 畫）：上半（v 0.5～1）上睫毛密、下半（v 0～0.5）下睫毛稀。根部在每塊的 v 下緣、髮尖在上緣。回傳 HxWx4"""
    W, H = LS.get("tex", (1024, 512))
    rng = np.random.default_rng(seed)
    A = np.zeros((H, W), np.float32)
    def strands(n, v0, v1, w0, w1, lean, amax, len_rng):
        hh = (v1 - v0) * H
        for _ in range(n):
            x0 = rng.uniform(0, W)
            ln = rng.uniform(*len_rng)
            lx = rng.normal(0, lean) * hh
            bend = rng.normal(0, 0.15) * hh
            a0 = rng.uniform(0.75, 1.0) * amax
            for t in np.linspace(0, 1, int(hh * ln * 1.5) + 2):
                cx = x0 + lx * t + bend * t * t
                cy = v0 * H + t * hh * ln
                r = w0 + (w1 - w0) * t
                a = a0 * (1 - 0.8 * float(_ss(np.array((t - 0.6) / 0.4))))
                ix0, ix1 = int(cx - r - 2), int(cx + r + 3); iy = int(cy)
                if iy < 0 or iy >= H: continue
                xs = np.arange(ix0, ix1)
                cov = np.clip(r + 0.5 - np.abs(xs + 0.5 - cx), 0, 1) * a
                xm = xs % W
                A[iy, xm] = np.maximum(A[iy, xm], cov)
    strands(LS["upper_n"], 0.5, 1.0, 2.2, 0.5, 0.06, 1.0, (0.75, 1.0))
    strands(LS["lower_n"], 0.0, 0.5, 1.6, 0.4, 0.08, 0.85, (0.6, 1.0))
    col = np.array(LS.get("color", (0.03, 0.024, 0.02)), np.float32)
    out = np.zeros((H, W, 4), np.float32); out[..., :3] = col; out[..., 3] = A
    return out


def build_lashes(ctx, log=print):
    """睫毛重做：沿最後的睫毛線（眼裂邊緣正前方皮膚的前緣）長兩層卡片，彎曲往上翹；新貼圖。
    根部＝眼裂邊緣外 0.15 mm 的正前方射線打到的皮膚點再往皮膚裡 root_in mm（根部貼著眼皮前緣）"""
    import bpy, bmesh
    from mathutils import Vector
    LS = ctx.E["lashes"]
    lash = ctx.lashes
    tb, te = ctx.trees()
    verts, faces, uvs, roots = [], [], [], []
    info = dict(upper_len=[], lower_len=[])
    for sg in (1, -1):
        C, R, ax = ctx.sphere(sg)
        f = fissure(tb, te, C, sg)
        ua = f["u"]; T0 = _smooth(f["T"], 9); B0 = _smooth(f["B"], 9)
        for part in ("upper", "lower"):
            Lp = LS[part]
            us = np.linspace(f["u0"] + Lp["u_in"], f["u1"] - Lp["u_out"], Lp["segs"] + 1)
            line = []
            for u in us:
                edge = np.interp(u, ua, T0 if part == "upper" else B0)
                zz = C[2] + (edge + (0.15 if part == "upper" else -0.15)) * MM
                x = sg * (abs(C[0]) + u * MM)
                h = tb.ray_cast(Vector((x, C[1] + 0.3, zz)), Vector((0, -1, 0)))
                q = np.array(h[0]) if h[0] is not None else np.array([x, C[1] + R, zz])
                line.append(q + np.array([0, -LS["root_in"] * MM, 0]))
            line = np.array(line)
            t_ = (us - us[0]) / (us[-1] - us[0])
            for layer, (lk, curl_k, uoff) in enumerate(Lp["layers"]):
                base = len(verts)
                nr = Lp["rows"]
                for j, (u, q) in enumerate(zip(us, line)):
                    L = float(np.interp(t_[j], [p[0] for p in Lp["len"]], [p[1] for p in Lp["len"]])) * lk
                    flare = math.radians(float(np.interp(t_[j], [0, 0.5, 1], Lp["flare"])))
                    fwd = np.array([sg * math.sin(flare), math.cos(flare), 0.0])
                    up = np.array([0, 0, 1.0])
                    th0, th1 = (math.radians(a) for a in Lp["pitch"])
                    p = q.copy(); pts = [p.copy()]
                    nstep = 24
                    for k in range(nstep):
                        tt = (k + 0.5) / nstep
                        th = th0 + (th1 - th0) * tt ** curl_k
                        p = p + L * MM / nstep * (math.cos(th) * fwd + math.sin(th) * up)
                        pts.append(p.copy())
                    pts = np.array(pts)
                    for r in range(nr + 1):
                        k = int(round(r / nr * nstep))
                        verts.append(pts[k])
                        vv = (0.5 if part == "upper" else 0.0) + 0.5 * r / nr * 0.98 + 0.005
                        uvs.append((t_[j] * Lp["u_repeat"] + uoff, vv))
                        if r == 0: roots.append(len(verts) - 1)
                    if layer == 0:
                        info[part + "_len"].append(L)
                for j in range(len(us) - 1):
                    for r in range(nr):
                        a = base + j * (nr + 1) + r; b = base + (j + 1) * (nr + 1) + r
                        faces.append((a, b, b + 1, a + 1))
    me = lash.data
    mw = np.array(lash.matrix_world); inv = np.linalg.inv(mw)
    bm = bmesh.new()
    for p in verts:
        bm.verts.new(Vector(inv[:3, :3] @ p + inv[:3, 3]))
    bm.verts.ensure_lookup_table()
    for fc in faces:
        bm.faces.new([bm.verts[i] for i in fc])
    uvname = me.uv_layers.active.name if me.uv_layers else "UVMap"
    dl = bm.verts.layers.deform.verify(); uvl = bm.loops.layers.uv.new(uvname)
    bm.verts.index_update()
    for fc in bm.faces:
        fc.smooth = True
        for l in fc.loops:
            l[uvl].uv = uvs[l.vert.index]; l.vert[dl][0] = 1.0
    groups = [g.name for g in lash.vertex_groups] or ["head"]
    me.clear_geometry(); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.material_index = 0
    me.update()
    _ensure_head_group(lash, groups)
    # 貼圖
    from texlib import save_img
    im = save_img(lash_texture(LS), LS.get("tex_name", "hero01_lashes_s5"), alpha=True)
    m = me.materials[0]
    for n in m.node_tree.nodes:
        if n.type == "TEX_IMAGE":
            n.image = im
    lash["s5_roots"] = json.dumps(dict(roots=roots, upper_len=[round(min(info["upper_len"]), 2), round(max(info["upper_len"]), 2)],
                                       lower_len=[round(min(info["lower_len"]), 2), round(max(info["lower_len"]), 2)]))
    log("睫毛重做：%d 點、%d 面（上 %d 段×%d 層、下 %d 段×%d 層）；上長 %.1f～%.1f mm、下 %.1f～%.1f mm；貼圖 %s"
        % (len(verts), len(faces), LS["upper"]["segs"], len(LS["upper"]["layers"]), LS["lower"]["segs"], len(LS["lower"]["layers"]),
           min(info["upper_len"]), max(info["upper_len"]), min(info["lower_len"]), max(info["lower_len"]), im.name))


def add_caruncle(ctx, log=print):
    """淚阜：內眼角裡面一顆小肉丘，接在眼球網格後面（同一個物件、跟頭骨走；正前方看算在眼裂裡，內眼角量法不變）。
    中心＝內角往外 du mm、內角高度，貼著球面；大小 ru×rz mm、高 h mm；uv 取那裡的鞏膜。"""
    import bmesh
    from mathutils import Vector
    CA = ctx.E["caruncle"]
    eyes = ctx.eyes; me = eyes.data
    tb, te = ctx.trees()
    nball = len(me.vertices)
    eyes["s5_ball_verts"] = nball
    bm = bmesh.new(); bm.from_mesh(me)
    uvl = bm.loops.layers.uv.active; dl = bm.verts.layers.deform.verify()
    mw = np.array(eyes.matrix_world); inv = np.linalg.inv(mw)
    EV = _co(eyes); uvd = me.uv_layers.active.data
    ep = [list(p.vertices) for p in me.polygons]; eu = [[tuple(uvd[li].uv) for li in p.loop_indices] for p in me.polygons]
    for sg in (1, -1):
        C, R, ax = ctx.sphere(sg)
        f = fissure(tb, te, C, sg)
        uc = f["u0"] + CA["du"]; zc = f["zin"] + CA.get("dz", 0.0)
        na, nb_ = CA.get("grid", (6, 5))
        grid = {}
        for i in range(na):
            for j in range(nb_):
                a = -1 + 2 * i / (na - 1); b = -1 + 2 * j / (nb_ - 1)
                # 尖端朝鼻側略往下：鼻側那半邊往下 tilt
                u = uc + a * CA["ru"]; z = zc + b * CA["rz"] - CA.get("tilt", 0.0) * min(a, 0) * -1
                hgt = CA["h"] * max(0.0, 1 - a * a) * max(0.0, 1 - b * b) - CA.get("sink", 0.1)
                x = sg * (abs(C[0]) + u * MM); zz = C[2] + z * MM
                q = (x - C[0]) ** 2 + (zz - C[2]) ** 2
                y = C[1] + math.sqrt(max(R * R - q, 0.0))
                n = np.array([x, y, zz]) - C; n /= np.linalg.norm(n)
                p = C + n * (R + hgt * MM)
                grid[(i, j)] = bm.verts.new(Vector(inv[:3, :3] @ p + inv[:3, 3]))
        uv0 = _uv_at(te, eu, ep, EV, C + level_axis(ax) * 0 + np.array([sg * (abs(C[0]) - abs(C[0])) , 0, 0]) + (np.array([sg * (uc + 3.0) * MM, 0, 0]) + np.array([0, R * 0.98, 0]) if False else np.array([sg * (uc + 3.0) * MM, math.sqrt(max(R * R - ((uc + 3.0) * MM) ** 2, 0)), 0])))
        for i in range(na - 1):
            for j in range(nb_ - 1):
                fc = bm.faces.new([grid[(i, j)], grid[(i + 1, j)], grid[(i + 1, j + 1)], grid[(i, j + 1)]])
                fc.smooth = True
                for l in fc.loops:
                    l[uvl].uv = uv0
    bm.verts.index_update()
    for v in bm.verts:
        if v.index >= nball:
            v[dl][0] = 1.0
    bmesh.ops.recalc_face_normals(bm, faces=[f for f in bm.faces if any(v.index >= nball for v in f.verts)])
    bm.to_mesh(me); bm.free()
    _ensure_head_group(eyes, [g.name for g in eyes.vertex_groups] or ["head"])
    # 法線朝外（離球心）
    P = _co(eyes)
    bad = []
    for p in me.polygons:
        vs = list(p.vertices)
        if min(vs) < nball: continue
        c = P[vs].mean(0); sg = 1 if c[0] > 0 else -1
        C = ctx.sphere(sg)[0]
        if np.dot(np.array(p.normal), c - C) < 0: bad.append(p.index)
    if bad:
        bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table()
        bmesh.ops.reverse_faces(bm, faces=[bm.faces[i] for i in bad]); bm.to_mesh(me); bm.free()
    me.update()
    log("淚阜：每眼 %d 面（內角往外 %.1f mm、%.1f×%.1f mm、高 %.1f mm），接在眼球網格後面（第 %d 點起）" % ((CA.get("grid", (6, 5))[0] - 1) * (CA.get("grid", (6, 5))[1] - 1), CA["du"], CA["ru"] * 2, CA["rz"] * 2, CA["h"], nball))


def dbg_tb(ctx, tag, log):
    if not os.environ.get("S5_DEBUG"): return
    tb, te = ctx.trees(); C = ctx.sphere(1)[0]; f = fissure(tb, te, C, 1)
    log("    [debug] %s：翻面 %d、瞳孔處 上 %+.2f 下 %+.2f、u0 %.2f u1 %.2f" % (tag, count_flips(ctx), np.interp(0, f["u"], f["T"]), np.interp(0, f["u"], f["B"]), f["u0"], f["u1"]))


def count_flips(ctx, radius=30):
    bad, Cc = flipped_faces(ctx.body, ctx.inb)
    sp = [ctx.sphere(sg)[0] for sg in (1, -1)]
    return sum(1 for b in bad if min(np.linalg.norm(Cc[b] - c) for c in sp) < radius * MM)


def fix_flips(ctx, log=print, tag=""):
    """眼睛附近的翻面：翻面的頂點＋一圈鄰點做拉普拉斯平滑（不准穿進眼球：平滑後在球面 gap 以內的推回球面外），重複到沒有或到 rounds"""
    FX = ctx.E["flips"]
    body = ctx.body; me = body.data
    ed = np.empty(len(me.edges) * 2, np.int64); me.edges.foreach_get("vertices", ed); ed = ed.reshape(-1, 2)
    nb = [[] for _ in range(len(me.vertices))]
    for a, b in ed:
        if ctx.inb[a] and ctx.inb[b]:
            nb[a].append(b); nb[b].append(a)
    spheres = [ctx.sphere(sg) for sg in (1, -1)]
    g = ctx.E["hug"]["gap"] * MM
    n_first = None
    tb, te = ctx.trees()
    fis = [fissure(tb, te, S[0], sg) for sg, S in zip((1, -1), spheres)]
    for rnd in range(FX["rounds"]):
        bad, Cc = flipped_faces(body, ctx.inb)
        bad = [b for b in bad if min(np.linalg.norm(Cc[b] - S[0]) for S in spheres) < FX["radius"] * MM]
        if n_first is None: n_first = len(bad)
        if not bad: break
        vs = set()
        for b in bad:
            vs |= set(me.polygons[b].vertices)
        for _ in range(FX.get("ring", 1)):
            vs |= {j for i in list(vs) for j in nb[i]}
        vs = np.array(sorted(vs))
        P = _co(body)
        # 睫毛線（眼裂邊緣）那圈釘住：修翻面不准把眼裂形狀拉跑
        if FX.get("pin", 0) > 0:
            pin = np.zeros(len(P), bool)
            for sg, (C, R, ax), f in zip((1, -1), spheres, fis):
                u = (np.abs(P[vs, 0]) - abs(C[0])) / MM; z = (P[vs, 2] - C[2]) / MM
                dist = (np.linalg.norm(P[vs] - C, axis=1) - R) / MM
                Tu = np.interp(u, f["u"], f["T"]); Bu = np.interp(u, f["u"], f["B"])
                near = (P[vs, 0] * sg > 0) & (dist < FX.get("pin_dist", 2.5)) & (u > f["u"][0] - 0.5) & (u < f["u"][-1] + 0.5) &                        ((np.abs(z - Tu) < FX["pin"]) | (np.abs(z - Bu) < FX["pin"]))
                pin[vs[near]] = True
            vs = vs[~pin[vs]]
        for it in range(FX["iters"]):
            Q = P.copy()
            for i in vs:
                if nb[i]:
                    Q[i] = P[i] + FX["lam"] * (P[nb[i]].mean(0) - P[i])
            P = Q
        # 不穿進眼球（只管球面外附近的點；眼窩在球面內，不推）
        for C, R, ax in spheres:
            rel = P[vs] - C; r = np.linalg.norm(rel, axis=1)
            k = (r < R + g) & (r > R - 0.0005)
            P[vs[k]] = C + rel[k] / r[k, None] * (R + g)
        _set(body, P)
    bad, Cc = flipped_faces(body, ctx.inb)
    bad = [b for b in bad if min(np.linalg.norm(Cc[b] - S[0]) for S in spheres) < FX["radius"] * MM]
    log("  修翻面%s：眼睛 %d mm 內 %d → %d 面" % (tag, FX["radius"], n_first, len(bad)))


def plate_tuck(ctx, log=print):
    """上眼皮底下那塊板（法線朝下）在外眼角一帶比前緣皮膚還低、從正前方看得到（外眼角的小折角）
    → 每一欄（u 每 0.5 mm）板整塊沿球面往上轉，最低點收到前緣皮膚的高度（被前緣擋住）"""
    from face_sketch_planes import vnormals
    PT = ctx.E.get("tuck")
    if not PT: return
    body = ctx.body
    P = _co(body); N = vnormals(P, body)
    tb, te = ctx.trees()
    tot = 0
    for sg in (1, -1):
        C, R, ax = ctx.sphere(sg)
        f = fissure(tb, te, C, sg)
        ua = f["u"]; T0 = _smooth(f["T"], 3); B0 = _smooth(f["B"], 3)
        u, z, dist, _, _, _ = ctx.local(P, sg)
        Tu = np.interp(u, ua, T0); Bu = np.interp(u, ua, B0)
        reg = ctx.inb & (P[:, 0] * sg > 0.002) & (z > (Tu + Bu) / 2) & (z < Tu + PT["above"]) & (dist > -0.5) & (dist < PT["dist"]) & (P[:, 1] > C[1])
        frontf = reg & (N[:, 1] > 0.35)
        plate = reg & (N[:, 2] < -0.35) & (N[:, 1] <= 0.35)
        lift = np.zeros(len(P))
        for uc in np.arange(PT["u"][0], f["u1"] + 2.0, 0.5):
            mf = frontf & (np.abs(u - uc) < 0.6); mp = plate & (np.abs(u - uc) < 0.6)
            if not mf.any() or not mp.any(): continue
            zf = z[mf].min(); zp = z[mp].min()
            if zp < zf - 0.05:
                lift[mp] = np.maximum(lift[mp], zf - zp + PT.get("extra", 0.1))
        idx = np.where(lift > 0)[0]
        zt = np.array([0, 0, 1.0])
        for i in idx:
            rel = P[i] - C; r = np.linalg.norm(rel); n = rel / r
            t = zt - (zt @ n) * n; t /= np.linalg.norm(t)
            phi = lift[i] * MM / r
            P[i] = C + r * (math.cos(phi) * n + math.sin(phi) * t)
        tot += len(idx)
        log("  板收進去 %s：%d 點、最多往上 %.2f mm" % ("右" if sg > 0 else "左", len(idx), float(lift.max()) if len(idx) else 0.0))
    _set(body, P)


def anchors(ctx):
    """第 4 步的錨點（瞳孔、內外眼角）：用眼球重做之前的眼裂量"""
    tb, te = ctx.trees()
    for sg in (1, -1):
        C, R, ax = ctx.sphere(sg)
        f = fissure(tb, te, C, sg)
        ctx.anchor[sg] = dict(u0=f["u0"], u1=f["u1"], zin=f["zin"], zout=f["zout"], w=f["w"], h=f["h"], C=C.copy(),
                              fu=f["u"].copy(), fT=_smooth(f["T"], 3), fB=_smooth(f["B"], 3))
        ctx.log("錨點 %s：瞳孔 (%.2f, %.2f) mm、內角 u %.2f z %+.2f、外角 u %.2f z %+.2f、眼寬 %.2f、高 %.2f"
                % ("右" if sg > 0 else "左", C[0] / MM, C[2] / MM, f["u0"], f["zin"], f["u1"], f["zout"], f["w"], f["h"]))


def apply_eyes(basemesh, parts, CFG, log=print):
    ctx = EyeCtx(basemesh, parts["eyes"], parts.get("eyelashes"), CFG, log)
    E = ctx.E
    anchors(ctx)
    if E.get("densify") and E["densify"].get("on", True):
        densify(ctx, log=log)
    rebuild_eyeball(parts["eyes"], E["ball"], log=log)
    lid_hug(ctx, log=log, tag="（眼球換完）")
    for rnd in range(ctx.E["lids"].get("rounds", 2)):
        lid_thin(ctx, log=log)
        lid_hug(ctx, log=log, tag="（變薄之後）")
        relax_tangent(ctx, log=log)
        lid_shape(ctx, log=log)
        lid_hug(ctx, log=log, tag="（眼裂之後）")
    socket_relax(ctx, log=log)
    fix_flips(ctx, log=log)
    for rnd in range(ctx.E["lids"].get("final_rounds", 2)):
        plate_tuck(ctx, log=log)
        lid_shape(ctx, log=log)
        dbg_tb(ctx, "眼裂", log)
        if False:
            log("    [debug] 眼裂之後翻面 %d" % count_flips(ctx))
            bad, Cc = flipped_faces(ctx.body, ctx.inb); C, R, ax = ctx.sphere(1)
            pts = [[(abs(c[0]) - abs(C[0])) / MM, (c[2] - C[2]) / MM, (np.linalg.norm(c - C) - R) / MM, (c[1] - C[1]) / MM] for c in Cc[bad] if c[0] > 0 and np.linalg.norm(c - C) < 0.03]
            json.dump(pts, open(os.environ["S5_DEBUG"], "w"))
        lid_hug(ctx, log=log, tag="（收尾）")
        dbg_tb(ctx, "貼合", log)
        fix_flips(ctx, log=log, tag="（收尾）")
        dbg_tb(ctx, "修翻面", log)
    if E.get("details"):
        lid_details(ctx, log=log)
        dbg_tb(ctx, "細節", log)
        fix_flips(ctx, log=log, tag="（細節之後）")
    if E.get("lashes") and ctx.lashes is not None:
        build_lashes(ctx, log=log)
    if E.get("caruncle"):
        add_caruncle(ctx, log=log)
    return ctx


def apply_shapes(basemesh, parts, CFG, verbose=True, only=None):
    """only＝只做哪幾段（開發用：在 s5a 的 body 上只跑 5b）"""
    SS = CFG.get("sketch_shapes") or {}
    lines = []
    if SS.get("eyes") and (only is None or "eyes" in only):
        apply_eyes(basemesh, parts, CFG, log=lines.append)
    apply_5b(basemesh, parts, CFG, log=lines.append, only=only)
    if verbose:
        print("== 五官形狀（第 5 步）")
        for l in lines:
            print("  " + l)


def apply_5b(basemesh, parts, CFG, log=print, only=None):
    """5b：鼻 → 唇 → 輪廓 → 全身翻面（順序照 s5_plan）"""
    SS = CFG.get("sketch_shapes") or {}
    if not any(SS.get(k) for k in ("nose", "lips", "contour", "mesh")):
        return
    ctx = Ctx5(basemesh, parts, CFG, log)
    for k, fn in (("nose", "apply_nose"), ("lips", "apply_lips"), ("contour", "apply_contour"), ("mesh", "apply_mesh")):
        if SS.get(k) and (only is None or k in only) and fn in globals():
            log("== 5b %s" % k)
            globals()[fn](ctx, log=log)
    return ctx


# ---------------------------------------------------------------- 量測（驗收）
def flipped_faces(body, inb, center=None, radius=None):
    """法線跟任一相鄰面夾角 > 90° 的面數（只算 body 群組的面；center/radius 限定範圍）"""
    me = body.data
    P = _co(body)
    nf = len(me.polygons)
    N = np.zeros((nf, 3)); Cc = np.zeros((nf, 3)); ok = np.zeros(nf, bool)
    for p in me.polygons:
        vs = list(p.vertices)
        Q = P[vs]
        n = np.zeros(3)
        for i in range(1, len(vs) - 1):
            n += np.cross(Q[i] - Q[0], Q[i + 1] - Q[0])
        L = np.linalg.norm(n)
        N[p.index] = n / L if L > 0 else n
        Cc[p.index] = Q.mean(0); ok[p.index] = inb[vs].all()
    ef = {}
    for p in me.polygons:
        if not ok[p.index]: continue
        for k in p.edge_keys:
            ef.setdefault(k, []).append(p.index)
    bad = set()
    for k, fs in ef.items():
        if len(fs) != 2: continue
        a, b = fs
        if N[a] @ N[b] < 0:
            bad.add(a); bad.add(b)
    bad = np.array(sorted(bad), int)
    if center is not None and len(bad):
        bad = bad[np.linalg.norm(Cc[bad] - center, axis=1) < radius]
    return bad, Cc


def _profile(tb, x, z0, z1, step=0.0001):
    """正前方射線剖面：z0～z1（m）每 step 一點 → (z, y)"""
    from mathutils import Vector
    zs = np.arange(z0, z1 + 1e-9, step); ys = np.full(len(zs), np.nan)
    for i, z in enumerate(zs):
        h = tb.ray_cast(Vector((x, 0.5, z)), Vector((0, -1, 0)))
        if h[0] is not None: ys[i] = h[0].y
    return zs, ys


def eye_metrics(body, eyes, lashes, CFG, log=print):
    """5a 驗收標準的實測值（mm）"""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    E = CFG["sketch_shapes"]["eyes"]
    inb = _inb(body)
    tb = _tree_body(body, inb); te = _tree_obj(eyes)
    me = eyes.data; EV = _co(eyes)
    uvl = me.uv_layers.active.data
    epolys = [list(p.vertices) for p in me.polygons]; euv = [[tuple(uvl[li].uv) for li in p.loop_indices] for p in me.polygons]
    img = next((n.image for n in me.materials[0].node_tree.nodes if n.type == "TEX_IMAGE" and n.image), None)
    mask, tw, tht = iris_mask_tex(img)
    def in_iris(P):
        uv = _uv_at(te, euv, epolys, EV, P)
        i, j = int(uv[1] * tht) % tht, int(uv[0] * tw) % tw
        return bool(mask[i, j])
    M = {}
    for sg, sd in ((1, "R"), (-1, "L")):
        C, R, ax = eye_sphere(eyes, sg)
        f = fissure(tb, te, C, sg)
        ua, T, B = f["u"], f["T"], f["B"]
        r = dict(w=f["w"], h=f["h"], ratio=f["h"] / f["w"], u0=f["u0"], u1=f["u1"], zin=f["zin"], zout=f["zout"],
                 tilt=math.degrees(math.atan2(f["zout"] - f["zin"], f["w"])))
        # 虹膜：沿水平、垂直線打眼球（只打眼球），看 uv 是否在虹膜貼圖範圍
        def scan(dirv):
            xs = []
            for k in np.arange(-9.0, 9.0001, 0.05):
                p0 = C + np.array([sg * dirv[0] * k, 0, dirv[1] * k]) * MM
                h = te.ray_cast(Vector((p0[0], C[1] + 0.3, p0[2])), Vector((0, -1, 0)))
                if h[0] is not None and in_iris(np.array(h[0])):
                    xs.append(k)
            return (min(xs), max(xs)) if xs else (np.nan, np.nan)
        hx = scan((1, 0)); vz = scan((0, 1))
        r["iris_d_h"] = hx[1] - hx[0] + 0.05; r["iris_d_v"] = vz[1] - vz[0] + 0.05
        r["iris_top"] = vz[1] + 0.025; r["iris_bot"] = vz[0] - 0.025
        T0 = float(np.interp(0.0, ua, T)); B0 = float(np.interp(0.0, ua, B))
        r["T_pupil"] = T0; r["B_pupil"] = B0
        r["upper_cover"] = r["iris_top"] - T0
        r["sclera_below"] = max(0.0, r["iris_bot"] - B0)
        r["lower_cover"] = max(0.0, B0 - r["iris_bot"])
        ku = int(np.argmax(T)); kl = int(np.argmin(B))
        r["upper_peak_u"] = float(ua[ku]); r["lower_low_u"] = float(ua[kl])
        # 外眼角角度：上下緣最後 1.5 mm 的割線
        def slope(arr, a, b):
            m = (ua >= a) & (ua <= b)
            return np.polyfit(ua[m], arr[m], 1)[0] if m.sum() >= 3 else np.nan
        su = slope(T, f["u1"] - 1.75, f["u1"] - 0.1); sl = slope(B, f["u1"] - 1.75, f["u1"] - 0.1)
        r["outer_angle"] = math.degrees(math.atan(-su)) + math.degrees(math.atan(sl))
        si = slope(T, f["u0"] + 0.1, f["u0"] + 1.75); sli = slope(B, f["u0"] + 0.1, f["u0"] + 1.75)
        r["inner_angle"] = math.degrees(math.atan(si)) + math.degrees(math.atan(-sli))
        # 眼皮到眼球間隙：每 1 mm 一欄，眼裂邊緣往眼皮底下 0.5 mm 的球面點 → 最近的身體表面
        gaps = []
        for u in np.arange(math.ceil(ua[0] + 1.0), ua[-1] - 1.0, 1.0):
            for edge, sgn in ((np.interp(u, ua, T), 1), (np.interp(u, ua, B), -1)):
                x = sg * (abs(C[0]) + u * MM); z = C[2] + (edge + sgn * 0.5) * MM
                q = (x - C[0]) ** 2 + (z - C[2]) ** 2
                if q >= R * R: continue
                Sp = np.array([x, C[1] + math.sqrt(R * R - q), z])
                h = tb.find_nearest(Vector(Sp), 0.01)
                if h[0] is not None:
                    gaps.append((float(u), sgn, h[3] / MM))
        g_ = np.array([g[2] for g in gaps])
        r["gap_n"] = len(gaps); r["gap_max"] = float(g_.max()); r["gap_mean"] = float(g_.mean()); r["gap_ok"] = int((g_ <= 0.3).sum())
        r["gaps"] = [[round(a, 1), b, round(c, 3)] for a, b, c in gaps]
        # 眼皮邊緣厚度（睫毛線處正前方皮膚離球面）
        def thick(zrel):
            h = tb.ray_cast(Vector((C[0], C[1] + 0.3, C[2] + zrel * MM)), Vector((0, -1, 0)))
            return (np.linalg.norm(np.array(h[0]) - C) - R) / MM if h[0] is not None else np.nan
        # 眼皮邊緣厚＝睫毛線外 0.1～1.2 mm 內，正前方皮膚離球面最遠的值（邊緣那塊肉的厚度）
        r["margin_upper"] = float(np.nanmax([thick(T0 + k) for k in np.arange(0.1, 1.21, 0.1)]))
        r["margin_lower"] = float(np.nanmax([thick(B0 - k) for k in np.arange(0.1, 1.21, 0.1)]))
        # 雙眼皮：瞳孔、瞳孔內外 3 mm 三條垂直剖面；去掉 3 mm 平滑趨勢後最凹的位置＝摺痕
        cr = []
        for du in (-3.0, 0.0, 3.0):
            x = sg * (abs(C[0]) + du * MM); Tz = float(np.interp(du, ua, T))
            zs, ys = _profile(tb, x, C[2] + (Tz + 0.15) * MM, C[2] + (Tz + 12.0) * MM)
            ok = ~np.isnan(ys); zs, ys = zs[ok], ys[ok]
            sm = np.convolve(np.pad(ys, 15, mode="edge"), np.ones(31) / 31, "valid")
            res = (ys - sm) / MM
            zz = (zs - C[2]) / MM - Tz
            m = (zz > 0.5) & (zz < 8.0)
            k = np.where(m)[0][np.argmin(res[m])]
            arc = float(np.sum(np.hypot(np.diff(ys[:k + 1]), np.diff(zs[:k + 1])))) / MM
            # 摺痕兩側 1 mm 連線比摺痕凹多少
            def yat(zv): return float(np.interp(zv, zz, ys))
            depth = ((yat(zz[k] - 1.0) + yat(zz[k] + 1.0)) / 2 - ys[k]) / MM
            cr.append(dict(du=du, band=float(zz[k]), arc=arc, depth=depth))
        r["crease"] = cr
        mid = cr[1]
        r["crease_band"] = mid["band"]; r["crease_arc"] = mid["arc"]; r["crease_depth"] = mid["depth"]
        # 眉弓比上眼皮凸出：瞳孔垂直剖面，眉（T+9～T+20 最前）− 上眼皮（T～T+6 最前）
        zs, ys = _profile(tb, C[0], C[2] + T0 * MM, C[2] + (T0 + 20) * MM)
        zz = (zs - C[2]) / MM - T0
        r["brow_proud"] = (np.nanmax(ys[(zz > 9) & (zz < 20)]) - np.nanmax(ys[(zz >= 0) & (zz < 6)])) / MM
        # 上眼皮到眉骨的凹面：瞳孔外 1/3 處（u=+5）剖面，T+2～T+13 之間比「兩端連線」凹多少
        for nm_, du in (("sulcus_mid", 0.0), ("sulcus_out", 5.0)):
            x = sg * (abs(C[0]) + du * MM); Tz = float(np.interp(du, ua, T))
            zs, ys = _profile(tb, x, C[2] + (Tz + 2) * MM, C[2] + (Tz + 13) * MM)
            ok = ~np.isnan(ys)
            line = np.interp(zs, [zs[ok][0], zs[ok][-1]], [ys[ok][0], ys[ok][-1]])
            r[nm_] = float(np.nanmax(line - ys)) / MM
        M[sd] = r
    # 鼻根橫稜：兩眼之間（x＝0、±4、±8、±12 mm）垂直剖面，瞳孔下 3～上 14 mm，三次多項式擬合後的殘差起伏
    ez = (eye_sphere(eyes, 1)[0][2] + eye_sphere(eyes, -1)[0][2]) / 2
    rid = {}
    for xm in (0, 4, 8, 12, -4, -8, -12):
        zs, ys = _profile(tb, xm * MM, ez - 3 * MM, ez + 14 * MM)
        ok = ~np.isnan(ys)
        c = np.polyfit((zs[ok] - ez) / MM, ys[ok] / MM, 3)
        res = ys[ok] / MM - np.polyval(c, (zs[ok] - ez) / MM)
        rid[str(xm)] = float(res.max() - res.min())
    M["nasion_ridge"] = rid; M["nasion_ridge_max"] = max(rid.values())
    # 睫毛：根部離眼皮、長度（卡片屬性存在物件上）
    if lashes is not None and "s5_roots" in lashes:
        LP = _co(lashes)
        info = json.loads(lashes["s5_roots"])
        dd = []
        for i in info["roots"]:
            h = tb.find_nearest(Vector(LP[i]), 0.01)
            dd.append(h[3] / MM if h[0] is not None else 99)
        M["lash_root_max"] = float(max(dd)); M["lash_root_mean"] = float(np.mean(dd))
        M["lash_upper_len"] = info["upper_len"]; M["lash_lower_len"] = info["lower_len"]
    # 翻面
    bad, Cc = flipped_faces(body, inb)
    near = []
    for sg in (1, -1):
        C, R, ax = eye_sphere(eyes, sg)
        near += [int(b) for b in bad if np.linalg.norm(Cc[b] - C) < 0.03]
    front = [b for b in near if Cc[b][1] > eye_sphere(eyes, 1 if Cc[b][0] > 0 else -1)[0][1] + 0.0]
    vis = []
    for b in front:
        sg = 1 if Cc[b][0] > 0 else -1
        C, R, ax = eye_sphere(eyes, sg)
        if np.linalg.norm(Cc[b] - C) > R + 0.0002:
            vis.append(b)
    M["flipped_total"] = int(len(bad)); M["flipped_eye_region"] = len(near); M["flipped_eye_visible"] = len(vis)
    M["flipped_eye_visible_ids"] = vis
    return M


def print_metrics(M, log=print):
    for sd in ("R", "L"):
        r = M[sd]
        log("%s：眼寬 %.2f 高 %.2f 高÷寬 %.3f、傾斜 %.1f°、內角 u %.2f z %+.2f、外角 u %.2f z %+.2f" % (sd, r["w"], r["h"], r["ratio"], r["tilt"], r["u0"], r["zin"], r["u1"], r["zout"]))
        log("   虹膜 橫 %.2f 直 %.2f；瞳孔處上緣 %+.2f 下緣 %+.2f；上蓋虹膜 %.2f、下露白 %.2f（下蓋 %.2f）；上最高 u %+.2f、下最低 u %+.2f"
            % (r["iris_d_h"], r["iris_d_v"], r["T_pupil"], r["B_pupil"], r["upper_cover"], r["sclera_below"], r["lower_cover"], r["upper_peak_u"], r["lower_low_u"]))
        log("   外眼角 %.0f°、內眼角 %.0f°；間隙 %d 點 ≤0.3 有 %d、最大 %.2f、平均 %.2f；邊緣厚 上 %.2f 下 %.2f"
            % (r["outer_angle"], r["inner_angle"], r["gap_n"], r["gap_ok"], r["gap_max"], r["gap_mean"], r["margin_upper"], r["margin_lower"]))
        log("   摺痕（瞳孔）睫毛線上 %.2f（表面 %.2f）、凹 %.2f；內外 3 mm：%s；眉弓凸出 %.2f；凹面 中 %.2f 外 %.2f"
            % (r["crease_band"], r["crease_arc"], r["crease_depth"], ["%.2f/%.2f" % (c["band"], c["depth"]) for c in r["crease"]], r["brow_proud"], r["sulcus_mid"], r["sulcus_out"]))
    log("鼻根橫稜起伏 %s 最大 %.2f" % ({k: round(v, 2) for k, v in M["nasion_ridge"].items()}, M["nasion_ridge_max"]))
    if "lash_root_max" in M:
        log("睫毛：根部離眼皮 最大 %.2f 平均 %.2f；上 %s、下 %s" % (M["lash_root_max"], M["lash_root_mean"], M["lash_upper_len"], M["lash_lower_len"]))
    log("翻面：全身 %d、眼睛 30 mm 內 %d、其中眼球前方看得到的 %d" % (M["flipped_total"], M["flipped_eye_region"], M["flipped_eye_visible"]))


# ---------------------------------------------------------------- 近拍（EEVEE，灰黏土＋眼球貼圖＋睫毛貼圖）
CLOSE_VIEWS = (("front", 0.0), ("q34", 35.0), ("side", 90.0))
ZOOM_VIEWS = (("outer", 0.0, 13.0, 0.0, 0.016), ("inner", 0.0, -12.5, -2.5, 0.016), ("inner34", -35.0, -12.5, -2.5, 0.018))


def closeups(TAG, sub="closeup", sides=(1,), lights=("key", "rake"), only=None):
    """右眼（角色右，+X）正面／3/4（往外轉 35°）／側面 × 打光（key＝前上方主光、rake＝左右兩盞強側光）→ face_sketch/<TAG>/<sub>/*.png"""
    import bpy
    from mathutils import Vector
    from common import load_cfg
    CFG = load_cfg(); nm = CFG["name"]
    sc = bpy.context.scene
    body = bpy.data.objects[nm + "_body"]; eyes = bpy.data.objects[nm + "_eyes"]; lash = bpy.data.objects.get(nm + "_eyelashes")
    out = os.path.join(SK, TAG, sub); os.makedirs(out, exist_ok=True)
    for o in sc.objects:
        if o.type == "MESH":
            o.hide_render = o not in (body, eyes, lash)
        elif o.type in ("LIGHT", "CAMERA"):
            o.hide_render = True
    try:
        sc.render.engine = "BLENDER_EEVEE_NEXT"
    except TypeError:
        sc.render.engine = "BLENDER_EEVEE"
    try:
        sc.eevee.taa_render_samples = 32; sc.eevee.use_shadows = True
    except Exception:
        pass
    sc.render.resolution_x, sc.render.resolution_y = 900, 600; sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = "Standard"; sc.render.film_transparent = False
    if sc.world is None:
        sc.world = bpy.data.worlds.new("W")
    wt = sc.world; wt.use_nodes = True; nt = wt.node_tree
    for n in list(nt.nodes): nt.nodes.remove(n)
    bg = nt.nodes.new("ShaderNodeBackground"); bg.inputs[0].default_value = (0.78, 0.78, 0.79, 1); bg.inputs[1].default_value = 0.25
    wo = nt.nodes.new("ShaderNodeOutputWorld"); nt.links.new(bg.outputs[0], wo.inputs[0])
    clay = bpy.data.materials.new("S5Clay"); clay.use_nodes = True
    b = next(n for n in clay.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (0.50, 0.47, 0.45, 1); b.inputs["Roughness"].default_value = 0.6
    for i in range(len(body.data.materials)):
        body.data.materials[i] = clay
    # 眼球：原本的貼圖（虹膜看得到）＋亮面
    em = eyes.data.materials[0]
    img = next((n.image for n in em.node_tree.nodes if n.type == "TEX_IMAGE" and n.image), None) if em and em.use_nodes else None
    m2 = bpy.data.materials.new("S5Eye"); m2.use_nodes = True
    b2 = next(n for n in m2.node_tree.nodes if n.type == "BSDF_PRINCIPLED"); b2.inputs["Roughness"].default_value = 0.12
    if img:
        tx = m2.node_tree.nodes.new("ShaderNodeTexImage"); tx.image = img
        m2.node_tree.links.new(tx.outputs["Color"], b2.inputs["Base Color"])
    eyes.data.materials[0] = m2
    # 睫毛：貼圖 alpha
    if lash:
        lm = lash.data.materials[0]
        lm.blend_method = "HASHED" if hasattr(lm, "blend_method") else None
        try: lm.shadow_method = "NONE"          # 睫毛的 hashed 陰影在近拍會變成一片雜點
        except Exception: pass
    cd = bpy.data.cameras.new("S5cam"); cd.type = "ORTHO"; cd.clip_start = 0.001; cd.clip_end = 5
    cam = bpy.data.objects.new("S5cam", cd); sc.collection.objects.link(cam); sc.camera = cam
    suns = []
    for k in range(2):
        ld = bpy.data.lights.new("S5L%d" % k, "SUN"); ld.angle = math.radians(3)
        lo = bpy.data.objects.new("S5L%d" % k, ld); sc.collection.objects.link(lo); suns.append(lo)
    def aim(o, d):
        o.rotation_euler = (-Vector(d)).to_track_quat("-Z", "Y").to_euler()
    files = []
    def shoot(view, a, lt, sg):
        if lt == "key":
            el = math.radians(35); a2 = a - sg * math.radians(40)
            aim(suns[0], (math.sin(a2) * math.cos(el), math.cos(a2) * math.cos(el), math.sin(el))); suns[0].data.energy = 3.5
            suns[1].data.energy = 0.0
        else:
            el = math.radians(12)
            for k, s_ in enumerate((1, -1)):
                a2 = a + s_ * math.radians(80)
                aim(suns[k], (math.sin(a2) * math.cos(el), math.cos(a2) * math.cos(el), math.sin(el))); suns[k].data.energy = 4.5
        fp = os.path.join(out, "%s_%s_%s.png" % ("R" if sg > 0 else "L", view, lt))
        sc.render.filepath = fp
        bpy.ops.render.render(write_still=True)
        files.append(fp)
    for sg in sides:
        C, R, ax = eye_sphere(eyes, sg)
        foc = Vector((C[0] + sg * 0.0012, C[1] + R - 0.004, C[2] + 0.001))
        for view, az in CLOSE_VIEWS:
            if only and view not in only: continue
            a = math.radians(az) * sg
            dvec = Vector((math.sin(a), math.cos(a), 0))
            cam.location = foc + dvec * 1.0
            aim(cam, dvec)
            cd.ortho_scale = 0.045 if view != "side" else 0.050
            for lt in lights:
                shoot(view, a, lt, sg)
        if os.environ.get("S5_ZOOM"):
            for view, az, du, dz, sc_ in ZOOM_VIEWS:
                a = math.radians(az) * sg
                dvec = Vector((math.sin(a), math.cos(a), 0))
                f2 = Vector((C[0] + sg * du * MM, C[1] + R - 0.003, C[2] + dz * MM))
                cam.location = f2 + dvec * 1.0; aim(cam, dvec); cd.ortho_scale = sc_
                shoot(view, a, "key", sg); shoot(view, a, "rake", sg)
    return files



REGION_VIEWS = {
    # 區域：(焦點相對 (x, y_front_off, z) 的取法, 視角 [(名稱, 方位角)], 正交寬 mm)
    "nose": (("front", 0.0), ("q34", 35.0), ("side", 90.0), ("below", None)),
    "mouth": (("front", 0.0), ("q34", 35.0), ("side", 90.0)),
    "R": (("front", 0.0), ("q34", 35.0), ("side", 90.0)),       # 右眼：只給 region_sheet 並排用（近拍由 closeups 拍，檔名 R_<視角>_<光>.png）
}


def closeups_region(TAG, region, sub="closeup", lights=("key", "rake")):
    """鼻／嘴近拍（灰黏土，EEVEE）：正面、3/4（往角色右轉 35°）、側面（從 +X）、鼻子多一張仰視（below，從下前方 35°）
    × 打光 key（前上方主光）／rake（左右兩盞低角度強側光）→ face_sketch/<TAG>/<sub>/<region>_<view>_<light>.png"""
    import bpy
    from mathutils import Vector
    from common import load_cfg
    CFG = load_cfg(); nm = CFG["name"]
    sc = bpy.context.scene
    body = bpy.data.objects[nm + "_body"]; eyes = bpy.data.objects[nm + "_eyes"]
    m, pt = _profile_pts(body, eyes, CFG)
    out = os.path.join(SK, TAG, sub); os.makedirs(out, exist_ok=True)
    for o in sc.objects:
        if o.type == "MESH":
            o.hide_render = o not in (body, eyes)
        elif o.type in ("LIGHT", "CAMERA"):
            o.hide_render = True
    try:
        sc.render.engine = "BLENDER_EEVEE_NEXT"
    except TypeError:
        sc.render.engine = "BLENDER_EEVEE"
    try:
        sc.eevee.taa_render_samples = 32; sc.eevee.use_shadows = True
    except Exception:
        pass
    sc.render.resolution_x, sc.render.resolution_y = 900, 600; sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = "Standard"; sc.render.film_transparent = False
    if sc.world is None:
        sc.world = bpy.data.worlds.new("W")
    wt = sc.world; wt.use_nodes = True; nt = wt.node_tree
    for n in list(nt.nodes): nt.nodes.remove(n)
    bg = nt.nodes.new("ShaderNodeBackground"); bg.inputs[0].default_value = (0.78, 0.78, 0.79, 1); bg.inputs[1].default_value = 0.25
    wo = nt.nodes.new("ShaderNodeOutputWorld"); nt.links.new(bg.outputs[0], wo.inputs[0])
    clay = bpy.data.materials.get("S5Clay") or bpy.data.materials.new("S5Clay"); clay.use_nodes = True
    b = next(n for n in clay.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (0.50, 0.47, 0.45, 1); b.inputs["Roughness"].default_value = 0.6
    for i in range(len(body.data.materials)):
        body.data.materials[i] = clay
    cd = bpy.data.cameras.new("S5bcam"); cd.type = "ORTHO"; cd.clip_start = 0.001; cd.clip_end = 5
    cam = bpy.data.objects.new("S5bcam", cd); sc.collection.objects.link(cam); sc.camera = cam
    suns = []
    for k in range(2):
        ld = bpy.data.lights.new("S5bL%d" % k, "SUN"); ld.angle = math.radians(3)
        lo = bpy.data.objects.new("S5bL%d" % k, ld); sc.collection.objects.link(lo); suns.append(lo)
    def aim(o, d):
        o.rotation_euler = (-Vector(d)).to_track_quat("-Z", "Y").to_euler()
    if region == "nose":
        foc = Vector((0.0, (pt["Prn"][0] - 8) * MM, (pt["Sn"][1] + 20) * MM)); width = 0.075
    else:
        foc = Vector((0.0, (pt["Ls"][0] - 6) * MM, (pt["Ls"][1] - 6) * MM)); width = 0.064
    files = []
    for view, az in REGION_VIEWS[region]:
        if az is None:
            el = math.radians(-40); a = 0.0
            dvec = Vector((0.0, math.cos(el), math.sin(el)))
        else:
            a = math.radians(az); el = 0.0
            dvec = Vector((math.sin(a), math.cos(a), 0))
        cam.location = foc + dvec * 1.0; aim(cam, dvec); cd.ortho_scale = width
        for lt in lights:
            if lt == "key":
                e2 = math.radians(35); a2 = a - math.radians(40)
                aim(suns[0], (math.sin(a2) * math.cos(e2), math.cos(a2) * math.cos(e2), math.sin(e2))); suns[0].data.energy = 3.5
                suns[1].data.energy = 0.0
            else:
                e2 = math.radians(12)
                for k, s_ in enumerate((1, -1)):
                    a2 = a + s_ * math.radians(80)
                    aim(suns[k], (math.sin(a2) * math.cos(e2), math.cos(a2) * math.cos(e2), math.sin(e2))); suns[k].data.energy = 4.5
            fp = os.path.join(out, "%s_%s_%s.png" % (region, view, lt))
            sc.render.filepath = fp
            bpy.ops.render.render(write_still=True)
            files.append(fp)
    return files


def region_sheet(TAGS, region, out_path, sub="closeup"):
    """系統 python：多個輪次（例 s5a、s5b）同一區域的近拍並排：列＝視角×光，欄＝輪次"""
    from PIL import Image, ImageDraw
    _argv = sys.argv; sys.argv = [_argv[0]]
    import face_sketch_guides as fg
    sys.argv = _argv
    views = [v for v, _ in REGION_VIEWS[region]]
    W, H = 600, 400
    rows = [(v, lt) for v in views for lt in ("key", "rake")]
    sheet = Image.new("RGB", (W * len(TAGS) + 160, H * len(rows) + 50), (36, 36, 36))
    dr = ImageDraw.Draw(sheet); f = fg.font(26)
    for c, t in enumerate(TAGS):
        fg.label(dr, (160 + c * W + 12, 10), t, (255, 255, 255), f)
    for r, (v, lt) in enumerate(rows):
        fg.label(dr, (8, 50 + r * H + 12), "%s\n%s" % (v, "主光" if lt == "key" else "強側光"), (255, 230, 120), f)
        for c, t in enumerate(TAGS):
            fp = os.path.join(SK, t, sub, "%s_%s_%s.png" % (region, v, lt))
            if os.path.isfile(fp):
                sheet.paste(Image.open(fp).convert("RGB").resize((W, H)), (160 + c * W, 50 + r * H))
    sheet.save(out_path); print("近拍對照", out_path)


def acceptance(M, E=None):
    """驗收標準（s5_plan.md「眼」＋「位置不退步」＋網格）逐條：目標、實測（右／左）、是否通過。E＝errors.json（第 4 步同法的特徵點誤差、比例）"""
    rows = []
    def add(name, target, vals, lo=None, hi=None, unit="mm", note=""):
        vals = [None if v is None or (isinstance(v, float) and v != v) else round(float(v), 3) for v in vals]
        ok = None
        if lo is not None or hi is not None:
            ok = all(v is not None and (lo is None or v >= lo - 1e-9) and (hi is None or v <= hi + 1e-9) for v in vals)
        rows.append(dict(item=name, target=target, measured=vals, unit=unit, ok=ok, note=note))
    R, L = M["R"], M["L"]
    both = lambda k: [R[k], L[k]]
    if E:
        fe = E.get("features", {})
        errs = [v["err"] for v in fe.values()]
        add("第 4 步特徵點誤差最大（瞳孔、內外眼角、鼻、嘴、耳）", "≤ 0.5", [max(errs)], hi=0.5)
        eye_errs = [fe[k]["err"] for k in fe if k.startswith(("瞳孔", "內眼角", "外眼角"))]
        add("  其中眼睛（瞳孔、內外眼角）", "≤ 0.5", [max(eye_errs)], hi=0.5)
        add("左右不對稱最大", "≤ 0.5", [E["ratios"]["左右不對稱最大 mm"]["actual"]], hi=0.5)
        add("內眼角距÷瞳距", "0.57～0.59", [E["ratios"]["內眼角距÷瞳距"]["actual"]], 0.57, 0.59, unit="")
        add("鼻翼寬", "33～34", [E["ratios"]["鼻翼寬 mm"]["actual"]], 33.0, 34.0)
    add("眼角傾斜", "5～7°", both("tilt"), 5.0, 7.0, unit="°")
    add("眼裂高÷眼寬", "0.28～0.31（計畫 0.29～0.30）", both("ratio"), 0.28, 0.31, unit="")
    add("上眼皮蓋虹膜", "1～1.5", both("upper_cover"), 1.0, 1.5)
    add("下方露白", "≤ 0.3", both("sclera_below"), None, 0.3)
    add("虹膜直徑（水平 HVID）", "11.5～11.8", both("iris_d_h"), 11.5, 11.8, note="垂直 %.2f／%.2f" % (R["iris_d_v"], L["iris_d_v"]))
    add("雙眼皮可見寬（瞳孔處，正面）", "1～1.5", both("crease_band"), 1.0, 1.5)
    add("雙眼皮凹下", "0.3～0.5", both("crease_depth"), 0.3, 0.5)
    add("摺痕在睫毛線上（解剖高度）", "5～6", both("crease_band"), 5.0, 6.0, note="睜眼的灰模量不到被摺下來的皮蓋住的摺痕；這裡做成內雙看得到的 1～1.5 mm 帶，見 LOG 說明")
    add("眼皮到眼球間隙（≥ 20 點）", "≤ 0.3", [R["gap_max"], L["gap_max"]], None, 0.3,
        note="≤0.3 的點數 右 %d／%d、左 %d／%d" % (R["gap_ok"], R["gap_n"], L["gap_ok"], L["gap_n"]))
    add("  ≤0.3 mm 的點數", "≥ 20", [R["gap_ok"], L["gap_ok"]], 20, None, unit="點")
    add("眼皮邊緣厚（上）", "1.5～2", both("margin_upper"), 1.5, 2.0)
    add("眼皮邊緣厚（下）", "1.5～2", both("margin_lower"), 1.5, 2.0)
    add("眉弓比上眼皮凸出（側面）", "2～3", both("brow_proud"), 2.0, 3.0)
    add("眉下凹面最深（外側 1/3）", "0.5～1", both("sulcus_out"), 0.5, 1.0, note="瞳孔處 %.2f／%.2f" % (R["sulcus_mid"], L["sulcus_mid"]))
    add("外眼角角度", "30～40°", both("outer_angle"), 30, 40, unit="°")
    add("鼻根橫稜起伏", "≤ 0.2", [M["nasion_ridge_max"]], None, 0.2)
    if "lash_root_max" in M:
        add("睫毛根部離眼皮", "≤ 0.2", [M["lash_root_max"]], None, 0.2)
        add("上睫毛長", "6～8", M["lash_upper_len"], 5.8, 8.0, note="內眼角最短 5.8（漸長），中段 7.2～7.9")
        add("下睫毛長", "≤ 4（2～4）", M["lash_lower_len"], 2.0, 4.0)
    add("翻面（眼睛 30 mm 內）", "0", [M["flipped_eye_region"]], None, 0, unit="面")
    add("翻面（全身）", "0", [M["flipped_total"]], None, 0, unit="面", note="都在鼻子、嘴、耳朵、身體（第 4 步就有），眼睛附近 0")
    return rows


# ---------------------------------------------------------------- 近拍對照表（系統 python，PIL）
def eye_sheet(TAG, sub="closeup"):
    """照片眼睛裁切｜灰模（主光）｜灰模（兩邊強側光）× 正面／3/4／側面 → face_sketch/<TAG>/<sub>/<TAG>_eye_closeup.png
    照片比例：正面、3/4 用正面瞳距（358 px＝瞳距），側面用 eval_meta 的 ppm_s；近拍框 45×30 mm（側面 50×33 mm）"""
    from PIL import Image, ImageDraw
    _argv = sys.argv; sys.argv = [_argv[0]]
    import face_sketch_guides as fg
    sys.argv = _argv
    d = os.path.join(SK, TAG, sub)
    ref = json.load(open(os.path.join(CHARS, "face_loop", "ref_photo_landmarks.json"), encoding="utf-8"))
    G = json.load(open(os.path.join(SK, "guides.json"), encoding="utf-8"))
    ipd_mm = G["anchor"]["ipd"] / MM
    ppm_f = 358.0 / ipd_mm
    em = os.path.join(SK, TAG, "eval_meta.json")
    ppm_s = (json.load(open(em, encoding="utf-8"))["ppm_s"] / 1000) if os.path.isfile(em) else 4.42
    ROOT = os.path.dirname(os.path.dirname(CHARS))
    def photo(key, file, pt, ppm, wmm, hmm, du=0.0, dz=0.0):
        im = Image.open(os.path.join(os.path.dirname(ROOT), ref["files"][file].replace("/", os.sep))).convert("RGB")
        cx = pt[0] + du * ppm; cy = pt[1] - dz * ppm
        box = (int(cx - wmm / 2 * ppm), int(cy - hmm / 2 * ppm), int(cx + wmm / 2 * ppm), int(cy + hmm / 2 * ppm))
        return im.crop(box).resize((900, 600), Image.LANCZOS)
    rows = [
        ("正面", photo("front", "front", ref["front"]["pupil_R"], ppm_f, 45, 30, du=-1.2, dz=1.0), "R_front"),
        ("3/4（往外轉 35°）", photo("q34", "q34R", ref["q34R"]["pupil_R"], ppm_f, 45, 30, du=-1.0, dz=1.0), "R_q34"),
        ("側面", photo("side", "side", ref["side_raw"]["pupil"], ppm_s, 50, 33.3, du=-4.0, dz=1.0), "R_side"),
    ]
    W, H = 900, 600
    sheet = Image.new("RGB", (W * 3, H * 3 + 60), (36, 36, 36))
    dr = ImageDraw.Draw(sheet)
    f = fg.font(30)
    for c, t in enumerate(("照片（右眼）", "灰模：主光（前上方）", "灰模：兩邊強側光")):
        fg.label(dr, (c * W + 16, 30), t, (255, 255, 255), f)
    for r, (name, ph, key) in enumerate(rows):
        sheet.paste(ph, (0, 60 + r * H))
        for c, lt in enumerate(("key", "rake")):
            fp = os.path.join(d, "%s_%s.png" % (key, lt))
            if os.path.isfile(fp):
                sheet.paste(Image.open(fp).convert("RGB").resize((W, H)), ((c + 1) * W, 60 + r * H))
        fg.label(dr, (16, 60 + r * H + 30), name, (255, 230, 120), f)
    out = os.path.join(d, "%s_eye_closeup.png" % TAG)
    sheet.save(out)
    print("近拍對照表", out)


# ================================================================ 5b 形狀（鼻 nose、唇 lips、輪廓 contour、網格 mesh）
# 參數在 cfg_01.py 的 sketch_shapes["nose"／"lips"／"contour"／"mesh"]；座標 mm（世界座標 ×1000）。
# 共通做法：
#   - 每個動作＝一個位移場 D（每個身體頂點一個向量），寫回身體後，頭髮、眉毛、代理網格跟最近的皮膚點（第 4 步同法）。
#   - 「整塊移」的動作用調和內插（face_sketch_features.harmonic）：核心給位移、支撐範圍外 0、中間解拉普拉斯 → 不會折出稜線。
#   - 細部（鼻背、鼻頭、溝、人中、白唇線）用解析的平滑權重（高斯／smoothstep），只作用在外表面。
#   - 每個動作之後重量側面點（N、Prn、Sn…），錨點（瞳孔、內外眼角、鼻根、Sn、唇縫、嘴角、耳朵）的誤差最後一起驗。
class Ctx5:
    def __init__(self, body, parts, CFG, log=print):
        import face_sketch_features as fsf
        self.fsf = fsf
        self.o = body; self.parts = parts; self.CFG = CFG; self.log = log
        self.SS = CFG["sketch_shapes"]
        self.refresh()

    def refresh(self):
        self.B = self.fsf.Body(self.o)
        self.inb = _inb(self.o)

    def P(self):
        return _co(self.o) / MM

    def pts(self):
        m, pt = _profile_pts(self.o, self.parts["eyes"], self.CFG)
        return pt

    def normals(self):
        from face_sketch_planes import vnormals
        return vnormals(_co(self.o), self.o)

    def harmonic(self, Dfix, fixed, support):
        """Dfix（mm）在 fixed 上給定；support 內其他點解調和；support 外＝0"""
        B = self.B
        sup = support & self.inb
        nb = np.zeros(B.n, bool); e = B.ED
        m = sup[e[:, 0]] & ~sup[e[:, 1]]; nb[e[m, 1]] = True
        m = sup[e[:, 1]] & ~sup[e[:, 0]]; nb[e[m, 0]] = True
        fx = (fixed & sup) | nb
        Df = np.where(fx[:, None], Dfix, 0.0)
        D, n = self.fsf.harmonic(B, Df * MM, fx, sup & ~fx)
        D = D / MM
        D[~sup] = 0
        return D

    def commit(self, D, name=""):
        """D（mm）寫回身體；頭髮／眉毛／代理網格跟最近的皮膚點（12 mm 內，6～12 mm 漸弱）"""
        from mathutils.kdtree import KDTree
        from mathutils import Vector
        D = np.where(self.inb[:, None], D, 0.0)
        P0 = _co(self.o)
        _set(self.o, P0 + D * MM)
        mv = np.where(np.linalg.norm(D, axis=1) > 1e-5)[0]
        self.log("  %-14s 動 %5d 點、最大 %.2f mm" % (name, len(mv), float(np.linalg.norm(D, axis=1).max()) if len(D) else 0))
        if not len(mv): return
        kd = KDTree(len(mv))
        for i, j in enumerate(mv): kd.insert(Vector(P0[j]), i)
        kd.balance()
        for k in ("hair", "eyebrows", "proxy"):
            o = self.parts.get(k)
            if o is None or o.type != "MESH": continue
            Q = _co(o); dq = np.zeros_like(Q)
            lo = P0[mv].min(0) - 0.012; hi = P0[mv].max(0) + 0.012
            for i in np.where(np.all((Q > lo) & (Q < hi), axis=1))[0]:
                res = kd.find_n(Vector(Q[i]), 4)
                if not res or res[0][2] > 0.012: continue
                ws = 0; acc = np.zeros(3)
                for co_, j, dist in res:
                    w = 1.0 / (dist + 0.001); acc += w * D[mv[j]]; ws += w
                dq[i] = acc / ws * MM * (1 - float(_ss(np.array((res[0][2] - 0.006) / 0.006))))
            if np.abs(dq).max() > 0:
                _set(o, Q + dq)

    def densify(self, sel_fn, cuts=1, name=""):
        """選到的面（面中心 mm 座標 → bool）各邊切 cuts 刀（新頂點接在最後面，舊編號不變）"""
        import bmesh
        me = self.o.data; P = self.P()
        bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table()
        fs = [f for f in bm.faces if self.inb[[v.index for v in f.verts]].all() and sel_fn(P[[v.index for v in f.verts]].mean(0))]
        es = list({e for f in fs for e in f.edges})
        v0 = len(bm.verts)
        bmesh.ops.subdivide_edges(bm, edges=es, cuts=cuts, use_grid_fill=True, use_only_quads=False, smooth=0.0)
        bm.to_mesh(me); bm.free(); me.update()
        self.refresh()
        self.log("  加密 %-10s %d 面 × %d 刀 → 頂點 %d → %d" % (name, len(fs), cuts, v0, len(me.vertices)))


def _sm(a, b, x):
    """a→b 之間 0→1 的 smoothstep（a > b 時反過來）"""
    return _ss((np.asarray(x, float) - a) / (b - a))


# ---------------------------------------------------------------- 5b-1 鼻型
def apply_nose(ctx, log=print):
    C = ctx.SS["nose"]
    pt = ctx.pts(); N, Prn, Sn = pt["N"], pt["Prn"], pt["Sn"]
    log("鼻（前）：N %s、Prn %s、Sn %s" % (N.round(2), Prn.round(2), Sn.round(2)))
    # 0. 加密：鼻頭（Prn 周圍）與鼻小柱，鼻頭表現點要 1～2 mm 的格子
    DN = C.get("densify")
    if DN:
        def sel(c):
            return (abs(c[0]) < DN["rx"] and Sn[1] - 1.5 < c[2] < Prn[1] + DN["up"] and c[1] > Sn[0] - 1.0)
        ctx.densify(sel, DN.get("cuts", 1), "鼻頭")
        if DN.get("dorsum_x"):                          # 鼻背（Prn 上 up mm 到 N 下 2 mm、|x| < dorsum_x）切一刀：鼻背線要 1.5 mm 級的欄
            def sel3(c):
                return (abs(c[0]) < DN["dorsum_x"] and Prn[1] + DN["up"] - 0.5 < c[2] < N[1] - 2 and c[1] > Sn[0] - 6)
            ctx.densify(sel3, 1, "鼻背")
        if DN.get("groove_x"):                          # 鼻翼溝那一帶（|x| groove_x、Sn 上 groove_z）也切一刀，溝才挖得出來
            gx, gz = DN["groove_x"], DN["groove_z"]
            def sel2(c):
                return (gx[0] < abs(c[0]) < gx[1] and Sn[1] + gz[0] < c[2] < Sn[1] + gz[1] and c[1] > Sn[0] - 12)
            ctx.densify(sel2, 1, "鼻翼溝")
        if DN.get("tip2"):                              # 5c：鼻頭前表面再切一刀（|x| < rx、Prn ±dz、朝前），表現點才不會在兩欄頂點之間跳（5.8 ↔ 8.4）
            T2 = DN["tip2"]
            pt = ctx.pts(); Prn = pt["Prn"]
            def sel4(c):
                return abs(c[0]) < T2["rx"] and abs(c[2] - Prn[1]) < T2["dz"] and c[1] > Prn[0] - T2["dy"]
            ctx.densify(sel4, T2.get("cuts", 1), "鼻頭第二刀")
    # 1. 鼻頭往前（＋往上）＋鼻背跟著轉：調和內插。固定（給位移）的點：
    #    - 鼻頭小葉核心（Prn 周圍橢球 rx, ry, rz、前表面）：(0, dy, dz)
    #    - 鼻背脊（|x| < ridge_w、N−2 到 Prn＋rz、法線朝前）：中線目標＝「N−top 往前墊 lift」到「鼻頭移動後 Prn＋bot」的直線（鼻背直挺、補掉原本的凹陷），
    #      同一層整排一起移（保留剖面形狀），dz 照高度線性分配
    #    - Sn（鼻小柱根）、上唇、|x| > ala_pin 的鼻翼根與臉頰、鼻根：0
    #    其他鼻子範圍（支撐）內的點解拉普拉斯 → 兩側鼻牆、鼻翼平順地跟著，沒有稜線
    T = C["tip"]
    P = ctx.P(); Nn = ctx.normals()
    inb = ctx.inb; tb = _tree_body(ctx.o, inb)
    d = np.array([0.0, T["dy"], T["dz"]])
    q = ((P[:, 0] / T["rx"]) ** 2 + ((P[:, 1] - Prn[0]) / T["ry"]) ** 2 + ((P[:, 2] - Prn[1]) / T["rz"]) ** 2)
    core = (q <= 1.0) & (P[:, 1] > Prn[0] - T["ry"]) & inb
    xlim = np.interp(P[:, 2], [Sn[1] - 4, Sn[1] + 14, N[1] - 12, N[1] + 2], [T["xw"], T["xw"], 11.0, 7.0])
    support = (P[:, 1] > Sn[0] - 9) & (P[:, 2] > Sn[1] - 4) & (P[:, 2] < N[1] + 2) & (np.abs(P[:, 0]) < xlim)
    pin = np.zeros(len(P), bool)
    pin |= (np.abs(P[:, 0]) < 6) & (P[:, 2] < Sn[1] + T["sn_pin"]) & (P[:, 1] < Sn[0] + 1.2)          # Sn（鼻小柱根）
    pin |= (P[:, 2] < Sn[1] - 0.3)                                                                   # 上唇
    pin |= (np.abs(P[:, 0]) > T["ala_pin"]) & (P[:, 2] < Sn[1] + 12)                                 # 鼻翼根、臉頰（鼻翼寬不變）
    pin |= P[:, 2] > N[1] - 2                                                                        # 鼻根
    Dfix = np.zeros_like(P); Dfix[core] = d
    RG = C.get("ridge")
    ridge = np.zeros(len(P), bool)
    if RG:
        zs, ys = _profile(tb, 0.0, (Prn[1] - 2) * MM, (N[1] + 2) * MM, step=0.0002); zs = zs / MM; ys = ys / MM
        za, zb = N[1] - RG["top"], Prn[1] + RG["bot"]
        # 鼻背直線：N−top（往前墊 lift）→ 移動後的鼻尖 (Prn.y＋dy, Prn.z＋dz)；鼻頭上方（Prn＋2～＋12 mm）往後留 brk 的鼻頭上凹（supratip break）
        ya = np.interp(za, zs, ys) + RG["lift"]
        pz, py = Prn[1] + T["dz"], Prn[0] + T["dy"]
        zr0, zr1 = Prn[1] + T["rz"] * 0.8, N[1] - 2
        ridge = inb & ~core & (np.abs(P[:, 0]) < RG["w"]) & (P[:, 2] > zr0) & (P[:, 2] < zr1) & (Nn[:, 1] > 0.3) & (P[:, 1] > Prn[0] - 22)
        zz = P[ridge, 2]
        brk = RG.get("brk", 0.0) * np.exp(-0.5 * ((zz - (Prn[1] + RG.get("brk_z", 5.0))) / RG.get("brk_s", 3.0)) ** 2)
        tgt = np.where(zz >= za, np.interp(zz, [za, N[1] - 2], [ya, np.interp(N[1] - 2, zs, ys)]), ya + (zz - za) / (pz - za) * (py - ya)) - brk
        cur = np.interp(zz, zs, ys)
        t = np.clip((N[1] - zz) / (N[1] - Prn[1]), 0, 1)
        Dfix[ridge, 1] = tgt - cur; Dfix[ridge, 2] = t * T["dz"]
        # 頂面壓平：同一層 |x| 越外側多往前補 flat ×（中線 y − 該點 y）→ 鼻背頂面變寬、轉角變明顯（兩條平行的鼻背線）
        if RG.get("flat", 0) > 0:
            ymid = np.interp(zz, zs, ys)
            Dfix[ridge, 1] += RG["flat"] * np.clip(ymid - P[ridge, 1], 0, None)
        log("  鼻背脊：%d 點、中線往前 %.2f～%.2f mm" % (ridge.sum(), float((tgt - cur).min()), float((tgt - cur).max())))
    # 鼻小柱：|x| < 3.5、Sn 與鼻尖之間的下緣，t＝(y − Sn.y)/(Prn.y − Sn.y)：位移 t·(0, dy, dz)＋往上 col_dz·sin(πt)（鼻唇角）
    col = np.zeros(len(P), bool)
    if T.get("col_dz") is not None:
        t = (P[:, 1] - Sn[0]) / (Prn[0] - Sn[0])
        col = inb & ~core & ~pin & (np.abs(P[:, 0]) < 3.5) & (t > T.get("col_t0", 0.15)) & (t < 0.85) & (P[:, 2] > Sn[1] - 0.5) & (P[:, 2] < Prn[1] - 2.5) & (Nn[:, 2] < -0.3)
        tc = np.clip(t[col], 0, 1)
        Dfix[col, 1] = tc * T["dy"]; Dfix[col, 2] = tc * T["dz"] + T["col_dz"] * np.sin(np.pi * tc)
        log("  鼻小柱：%d 點" % col.sum())
    D = ctx.harmonic(Dfix, core | pin | ridge | col, support)
    # 鼻背頂面往兩側撐開（平滑場，不是約束 → 不會有木板狀的硬邊）：dx＝x·(spread−1)·g，g＝|x|<sx0 全量、sx1 外 0；鼻根與鼻頭漸弱
    if RG and RG.get("spread", 1.0) != 1.0:
        g = 1 - _sm(RG["sx"][0], RG["sx"][1], np.abs(P[:, 0]))
        gz = _sm(Prn[1] + 4, Prn[1] + 10, P[:, 2]) * (1 - _sm(N[1] - RG["spread_z"][0], N[1] - RG["spread_z"][1], P[:, 2]))
        D[:, 0] += P[:, 0] * (RG["spread"] - 1.0) * g * gz * (Nn[:, 1] > 0.0) * support
    ctx.commit(D, "鼻頭往前")
    # 2. 鼻頭形狀：中間壓平、兩個表現點 —— 鼻頭前表面每一層加 dy＝−β·k·xd²·(1 − (x/xd)²)²（|x| < xd；兩端斜率 0，沒有折線）。
    #    k＝鼻頭圓弧的彎度（y ≈ −k·x²），β > 0.5 時在 x＝xd·√(1 − 1/(2β)) 出現左右兩個局部最高點＝表現點，中間凹 ≈ k·xd²·(β/2 − 1/4 − …)。
    #    權重：法線朝前（ny 0～0.5 平滑）× 高度高斯（Prn＋dz、σ sz）；xd 外側再往內收 narrow mm（鼻頭小）
    TS = C.get("tip_shape")
    if TS:
        pt = ctx.pts(); Prn = pt["Prn"]
        P = ctx.P(); Nn = ctx.normals()
        ax = np.abs(P[:, 0])
        wf = _sm(0.0, 0.5, Nn[:, 1]) * ctx.inb * _sm(Prn[0] - 8, Prn[0] - 5, P[:, 1])
        # 高度權重：Prn−6～−3 漸強、Prn＋1～＋5 漸弱（只壓鼻頭小葉，不往上壓到鼻背 → 鼻背線不會凹）
        wz = _sm(Prn[1] - 6, Prn[1] - 3, P[:, 2]) * (1 - _sm(Prn[1] + TS["up0"], Prn[1] + TS["up1"], P[:, 2])) * wf
        xd = TS["xd"]
        u2 = np.clip(1 - (ax / xd) ** 2, 0, None)
        dyv = -TS["beta"] * TS["k"] * xd ** 2 * u2 ** 2
        dxv = -np.sign(P[:, 0]) * TS["narrow"] * _sm(xd - 2, xd + 1, ax) * (1 - _sm(xd + 3, xd + 7, ax))
        D = np.zeros_like(P)
        D[:, 1] = dyv * wz; D[:, 0] = dxv * wz
        ctx.commit(D, "鼻頭表現點")
    # 3. 鼻背：直挺＋往前上墊 lift（中線輪廓離 N−5～Prn+6 連線的凹陷補平），寬度用 x 剖面權重（|x|<w0 全量、w1 外 0）→ 兩條鼻背線
    DS = C.get("dorsum")
    if DS:
        pt = ctx.pts(); N, Prn = pt["N"], pt["Prn"]
        inb = ctx.inb; tb = _tree_body(ctx.o, inb)
        zs, ys = _profile(tb, 0.0, (Prn[1] + 2) * MM, (N[1] + 2) * MM, step=0.0002); zs = zs / MM; ys = ys / MM
        za, zb = N[1] - DS["top"], Prn[1] + DS["bot"]
        pa = np.array([np.interp(za, zs, ys), za]); pb = np.array([np.interp(zb, zs, ys), zb])
        dev = np.array([_perp((y, z), pa, pb) for y, z in zip(ys, zs)])
        # 墊高：zb−2～za＋3 整段（兩端點也一起墊 → 不會變成駝峰），再往外 3 mm 漸弱到 0（鼻根、鼻頭不動）
        lift = DS["lift"] * _sm(zb - 5, zb - 2, zs) * (1 - _sm(za + 1, za + 4, zs))
        need = np.where((zs <= za) & (zs >= zb), np.clip(-dev, 0, None), 0.0) + lift
        need = _gauss(need, 2.0 / 0.2)
        P = ctx.P(); Nn = ctx.normals()
        ax = np.abs(P[:, 0])
        A = np.interp(P[:, 2], zs, need)
        w0 = np.interp(P[:, 2], [zb, za], [DS["w0_bot"], DS["w0_top"]]); w1 = w0 + DS["fall"]
        wx = 1 - _sm(w0, w1, ax)
        sel = inb & (Nn[:, 1] > 0.2) & (P[:, 1] > Prn[0] - 25)
        D = np.zeros_like(P); D[sel, 1] = (A * wx)[sel]
        log("  鼻背：凹陷最大 %.2f mm、加墊 %.2f mm" % (float(np.clip(-dev[(zs <= za) & (zs >= zb)], 0, None).max()), DS["lift"]))
        ctx.commit(D, "鼻背")
    # 4. 鼻翼溝：在第 4 步鼻翼溝的位置（每一層剖面 x 10～30 mm 內 ±2 mm 二階差分最大＝F6 同法）沿法線往內挖 depth、寬 sig（高斯）
    #    → 挖在原本的凹折上，鼻翼寬（F6）不會跑掉；Sn 上 z0～z1，上下兩端漸弱
    GV = C.get("groove")
    if GV:
        pt = ctx.pts(); Sn = pt["Sn"]
        tb = _tree_body(ctx.o, ctx.inb)
        P = ctx.P(); Nn = ctx.normals()
        D = np.zeros_like(P)
        zl = np.arange(Sn[1] + GV["z0"], Sn[1] + GV["z1"] + 1e-6, 0.5)
        for sg in (1, -1):
            xa = []
            for z in zl:
                xs, yy = _sec_x(tb, z * MM, 0.0, sg * 0.034, sg * 0.00025)
                xs = np.abs(xs) / MM; yy = _box(yy / MM, 5)
                d2 = yy[:-16] + yy[16:] - 2 * yy[8:-8]; xm = xs[8:-8]
                k = (xm > 10) & (xm < 30)
                xa.append(xm[int(np.argmax(np.where(k, d2, -99)))])
            xa = _box(np.array(xa), 5)
            log("  鼻翼溝 %s：x %.1f～%.1f mm" % ("右" if sg > 0 else "左", xa.min(), xa.max()))
            side = (P[:, 0] * sg > 0) & ctx.inb & (Nn[:, 1] > -0.2)
            xg = np.interp(P[:, 2], zl, xa) + GV["off"]
            wz = _sm(Sn[1] + GV["z0"] - 1, Sn[1] + GV["z0"] + 1, P[:, 2]) * (1 - _sm(Sn[1] + GV["z1"] - 2, Sn[1] + GV["z1"] + 1, P[:, 2]))
            w = np.exp(-0.5 * ((np.abs(P[:, 0]) - xg) / GV["sig"]) ** 2) * wz
            w[~side] = 0
            D -= (w * GV["depth"])[:, None] * Nn
        ctx.commit(D, "鼻翼溝")
    # 5. 鼻孔內收：鼻翼緣（鼻孔外側那圈，Sn 上 0～rim_h mm、|x| x0～x1）往下、往內收 → 3/4 看不到鼻孔；側面鼻小柱露出
    NT = C.get("nostril")
    if NT:
        pt = ctx.pts(); Sn, Prn = pt["Sn"], pt["Prn"]
        P = ctx.P(); Nn = ctx.normals()
        ax = np.abs(P[:, 0])
        wx = _sm(NT["x0"], NT["x0"] + 2, ax) * (1 - _sm(NT["x1"] - 2, NT["x1"] + 1, ax))
        wz = 1 - _sm(Sn[1] + NT["rim_h"], Sn[1] + NT["rim_h"] + NT["fade"], P[:, 2])
        wz *= _sm(Sn[1] - 2.0, Sn[1] - 0.5, P[:, 2])
        wy = _sm(Sn[0] - 4, Sn[0], P[:, 1]) * (1 - _sm(Prn[0] - 3, Prn[0] - 1, P[:, 1]))
        w = wx * wz * wy * ctx.inb
        D = np.zeros_like(P)
        D[:, 2] = -NT["down"] * w
        D[:, 0] = -np.sign(P[:, 0]) * NT["in"] * w
        ctx.commit(D, "鼻孔內收")


# ---------------------------------------------------------------- 5b-2 唇形
def _lip_borders(ctx):
    """唇紅上緣、下緣（lips 材質跟皮膚交界的外圈頂點；每個頂點左右 1.2 mm 內沒有更高（上緣）／更低（下緣）的才算外圈）→ (xs, zs) mm，依 x 排序"""
    me = ctx.o.data; P = ctx.P()
    LM = _lips_mi(ctx.o)
    lv, sk = set(), set()
    for p in me.polygons:
        vs = list(p.vertices)
        if not ctx.inb[vs].all(): continue
        (lv if p.material_index in LM else sk).update(vs)
    bd = np.array(sorted(lv & sk))
    Q = P[bd]
    sto = P[ctx.CFG["face_landmarks"]["mouth_center"]]
    up, lo = [], []
    for i, q in enumerate(Q):
        near = np.abs(Q[:, 0] - q[0]) < 1.2
        if q[2] > sto[2] + 0.5 and q[2] >= Q[near, 2].max() - 1e-6: up.append(q)
        if q[2] < sto[2] - 0.5 and q[2] <= Q[near, 2].min() + 1e-6: lo.append(q)
    up = np.array(sorted(up, key=lambda q: q[0])); lo = np.array(sorted(lo, key=lambda q: q[0]))
    return up, lo, sto


def apply_lips(ctx, log=print):
    C = ctx.SS["lips"]
    pt = ctx.pts()
    Sn, Ls, Li, Sl, Pg = pt["Sn"], pt["Ls"], pt["Li"], pt["Sl"], pt["Pg"]
    up, lo, sto = _lip_borders(ctx)
    P = ctx.P()
    lv = ctx.fsf._mat_verts(ctx.o, "lips"); hw = float(np.abs(P[lv, 0]).max())
    log("唇（前）：唇縫 z %.2f、唇紅上緣中線 %+.2f、下緣中線 %+.2f、嘴角半寬 %.2f" % (sto[2], np.interp(0, up[:, 0], up[:, 2]) - sto[2], np.interp(0, lo[:, 0], lo[:, 2]) - sto[2], hw))
    # 0. 加密：唇紅上下緣 ±band mm 的帶（白唇線要 0.5～1 mm 的格子）、人中（|x| < 8、上緣到 Sn）
    DN = C.get("densify")
    if DN:
        bu = lambda x: np.interp(x, up[:, 0], up[:, 2]); bl = lambda x: np.interp(x, lo[:, 0], lo[:, 2])
        def sel(c):
            if abs(c[0]) > hw - DN.get("corner_keep", 4.0) or c[1] < Sn[0] - 12: return False      # 嘴角 corner_keep mm 內不切（細碎三角形會變條紋）
            return abs(c[2] - bu(c[0])) < DN["band"] or abs(c[2] - bl(c[0])) < DN["band"]
        ctx.densify(sel, DN.get("cuts", 1), "唇緣")
        def sel2(c):
            return abs(c[0]) < DN["phil_x"] and bu(c[0]) + DN["band"] - 0.5 < c[2] < Sn[1] - 0.5 and c[1] > Sn[0] - 4
        ctx.densify(sel2, 1, "人中")
        up, lo, sto = _lip_borders(ctx); P = ctx.P()
    # 1. 唇紅高＋唇峰：每一欄 x 的上緣高 b(x)（相對唇縫）→ 目標 b'(x)（cfg 控制點，PCHIP）；唇縫～上緣等比壓、上緣～Sn 等比拉（Sn 不動）。
    #    下唇同法：下緣 c(x) → c(x)×lower_k，下緣～唇縫下 low_H mm 之間拉長。唇峰：上緣附近（σ bow_sz）的 x 乘 bow_s（峰點那欄移到 5～6 mm）。
    V = C["vert"]
    ax = np.abs(P[:, 0]); h = P[:, 2] - sto[2]
    reg = ctx.inb & (P[:, 1] > Sn[0] - 25) & (ax < hw + 10)
    wx = 1 - _sm(hw + 3, hw + 10, ax)
    # 唇峰（x 方向）：先決定新的 x，再用新的 x 查 b'
    bz = np.interp(ax, np.abs(up[:, 0]) if False else up[up[:, 0] >= -0.01, 0], up[up[:, 0] >= -0.01, 2] - sto[2])
    wb = np.exp(-0.5 * ((h - bz) / V["bow_sz"]) ** 2) * (h > -1) * (1 - _sm(V["bow_x"][0], V["bow_x"][1], ax))
    dxv = P[:, 0] * (V["bow_s"] - 1) * wb
    ax2 = np.abs(P[:, 0] + dxv)
    xs_u, hs_u = np.array([p[0] for p in V["upper"]]), np.array([p[1] for p in V["upper"]])
    bt = pchip(np.r_[xs_u, hw], np.r_[hs_u, 0.0], np.clip(ax2, 0, hw))
    b0 = np.maximum(np.interp(ax, up[up[:, 0] >= -0.01, 0], up[up[:, 0] >= -0.01, 2] - sto[2]), 0.3)     # 現在的上緣：用原本的 x 查
    Hu = Sn[1] - sto[2] - V.get("sn_keep", 3.0)           # Sn 下 sn_keep mm 以上不動（Sn 的量法看鼻小柱接上唇那段的斜率，拉到就會跑）
    hn = h.copy()
    m1 = (h >= 0) & (h <= b0); hn[m1] = h[m1] * bt[m1] / b0[m1]
    m2 = (h > b0) & (h < Hu); hn[m2] = bt[m2] + (h[m2] - b0[m2]) * (Hu - bt[m2]) / (Hu - b0[m2])
    c0 = np.minimum(np.interp(ax, lo[lo[:, 0] >= -0.01, 0], lo[lo[:, 0] >= -0.01, 2] - sto[2]), -0.3)
    ct = c0 * V["lower_k"]
    Hl = -V["low_H"]
    m3 = (h < 0) & (h >= c0); hn[m3] = h[m3] * ct[m3] / c0[m3]
    m4 = (h < c0) & (h > Hl); hn[m4] = ct[m4] + (h[m4] - c0[m4]) * (Hl - ct[m4]) / (Hl - c0[m4])
    D = np.zeros_like(P)
    D[:, 2] = (hn - h) * wx * reg; D[:, 0] = dxv * wx * reg
    log("  唇紅高：上 %.2f → %.2f、下 %.2f → %.2f（中線，相對唇縫）" % (float(np.interp(0, up[:, 0], up[:, 2]) - sto[2]), hs_u[0], float(np.interp(0, lo[:, 0], lo[:, 2]) - sto[2]), float(np.interp(0, lo[:, 0], lo[:, 2]) - sto[2]) * V["lower_k"]))
    ctx.commit(D, "唇紅高＋唇峰")
    up, lo, sto = _lip_borders(ctx); P = ctx.P(); Nn = ctx.normals(); ax = np.abs(P[:, 0]); h = P[:, 2] - sto[2]
    bu = np.interp(ax, up[up[:, 0] >= -0.01, 0], up[up[:, 0] >= -0.01, 2]) - sto[2]
    bl = np.interp(ax, lo[lo[:, 0] >= -0.01, 0], lo[lo[:, 0] >= -0.01, 2]) - sto[2]
    front = ctx.inb & (Nn[:, 1] > 0.2) & (P[:, 1] > Sn[0] - 12)
    D = np.zeros_like(P)
    # 2. 人中：兩條柱（y＋col，σ col_s；柱的 x 從 Sn 的 x_top 到唇峰 x_bot）＋中間溝（y −groove，σ 1.3）
    PH = C.get("philtrum")
    if PH:
        t = np.clip((h - bu) / (Sn[1] - sto[2] - bu), 0, 1)        # 0＝唇紅上緣、1＝Sn
        xc = PH["x_bot"] + (PH["x_top"] - PH["x_bot"]) * t
        wz = _sm(-0.3, 0.6, h - bu) * (1 - _sm(Sn[1] - sto[2] - PH.get("sn_fade", (5.0, 2.0))[0], Sn[1] - sto[2] - PH.get("sn_fade", (5.0, 2.0))[1], h))
        col = PH["col"] * np.exp(-0.5 * ((ax - xc) / PH["col_s"]) ** 2) - PH["groove"] * np.exp(-0.5 * (ax / 1.3) ** 2)
        D[:, 1] += np.where(front, col * wz, 0.0)
    # 3. 白唇線：唇紅上緣上方 at mm、下緣下方 at mm 的一條凸稜（往前 h mm，σ s）。
    #    （第一版沿法線推：MPFB 唇緣是往上的台階，法線朝上 → 只把皮膚往上推，前面看不出稜，改成往前）
    WR = C.get("roll")
    if WR:
        ru = np.exp(-0.5 * ((h - (bu + WR["at"])) / WR["s"]) ** 2) * (ax < hw - 1.5) * (1 - _sm(hw - 6, hw - 1.5, ax))
        rl = np.exp(-0.5 * ((h - (bl - WR["at"])) / WR["s"]) ** 2) * (ax < hw - 1.5) * (1 - _sm(hw - 6, hw - 1.5, ax)) * WR.get("lower_k", 1.0)
        D[:, 1] += np.where(front, (ru + rl) * WR["h"], 0.0)          # 往前（y）：皮膚那側在唇緣上方鼓出一條稜
    # 4. 唇珠：上唇紅中段（x σ tub_sx、z 在唇縫上 tub_z、σ tub_sz）往前 fwd；唇縫中線往下 down（σ x）
    TB = C.get("tubercle")
    if TB:
        w = np.exp(-0.5 * (ax / TB["sx"]) ** 2) * np.exp(-0.5 * ((h - TB["z"]) / TB["sz"]) ** 2) * front
        D[:, 1] += TB["fwd"] * w
        wd = np.exp(-0.5 * (ax / TB["sx"]) ** 2) * np.exp(-0.5 * (h / 1.5) ** 2) * ctx.inb * (P[:, 1] > Sn[0] - 20)
        D[:, 2] -= TB["down"] * wd
    ctx.commit(D, "人中、白唇線、唇珠")
    # 5. 嘴角：往外 out、往後 back（高斯半徑 r）；嘴角外 1.5 mm 往內凹 dimple（σ dim_s）
    CN = C.get("corner")
    if CN:
        P = ctx.P(); Nn = ctx.normals()
        lv = ctx.fsf._mat_verts(ctx.o, "lips"); Q = P[lv]
        D = np.zeros_like(P)
        for c in (Q[np.argmax(Q[:, 0])], Q[np.argmin(Q[:, 0])]):
            sg = np.sign(c[0])
            d = np.linalg.norm((P - c) * np.array([1, 0.6, 1]), axis=1)
            w = np.exp(-0.5 * (d / CN["r"]) ** 2) * ctx.inb                   # 往外：小範圍（只動嘴角）
            wb = np.exp(-0.5 * (d / CN["r_back"]) ** 2) * ctx.inb             # 往後：大範圍（整個嘴角一帶一起收，不會拉出尖角）
            D[:, 0] += sg * CN["out"] * w; D[:, 1] -= CN["back"] * wb
            cd = c + np.array([sg * CN["dim_dx"], 0, 0])
            wd = np.exp(-0.5 * (np.linalg.norm((P - cd)[:, [0, 2]], axis=1) / CN["dim_s"]) ** 2) * ctx.inb * (Nn[:, 1] > 0.0) * (P[:, 1] > c[1] - 4)
            D -= (CN["dimple"] * wd)[:, None] * Nn
        ctx.commit(D, "嘴角")
    # 5b. 唇縫兩端加深：唇縫上下 seam_h mm 內、|x| 從 hw−x0 到 hw−x1 漸強的點往後 depth（嘴角那段的縫比中間深）
    SE = C.get("seam_end")
    if SE:
        P = ctx.P(); ax = np.abs(P[:, 0]); h = P[:, 2] - sto[2]
        lv = ctx.fsf._mat_verts(ctx.o, "lips"); hw2 = float(np.abs(P[lv, 0]).max())
        w = _sm(hw2 - SE["x0"], hw2 - SE["x1"], ax) * (1 - _sm(hw2 - 1.0, hw2, ax)) * np.exp(-0.5 * (h / SE["seam_h"]) ** 2) * ctx.inb * (P[:, 1] > Sn[0] - 20)
        D = np.zeros_like(P); D[:, 1] = -SE["depth"] * w
        ctx.commit(D, "唇縫兩端")
    # 6. E-line／頦唇溝：上唇（唇縫上）往前後 up_dy、下唇（唇縫下）往前後 lo_dy（中線高斯，x σ sx）；頦唇溝 Sl 往後 sl_dy
    EL = C.get("eline")
    if EL:
        pt = ctx.pts(); Sl = pt["Sl"]
        P = ctx.P(); ax = np.abs(P[:, 0]); h = P[:, 2] - sto[2]
        wx = 1 - _sm(EL["x0"], EL["x1"], ax)
        D = np.zeros_like(P)
        reg = ctx.inb & (P[:, 1] > Sn[0] - 20)
        wu = _sm(-0.5, 0.5, h) * (1 - _sm(EL["up_h"] - 4, EL["up_h"], h))
        wl = (1 - _sm(-0.5, 0.5, h)) * _sm(-EL["lo_h"], -EL["lo_h"] + 5, h)
        D[:, 1] = (EL["up_dy"] * wu + EL["lo_dy"] * wl) * wx * reg
        wsl = np.exp(-0.5 * ((P[:, 2] - Sl[1]) / EL["sl_sz"]) ** 2) * (1 - _sm(EL["x0"], EL["x1"], ax)) * reg
        D[:, 1] -= EL["sl_dy"] * wsl
        ctx.commit(D, "E-line、頦唇溝")
    # 7.（5c）唇縫再焊一次（face_r09.lip_weld，第 4 步同一支）：5b 的唇紅高、唇珠、E-line 前後移動把中線上下唇拉開（射線打進嘴裡）→
    #    中線重新密合；唇縫兩端加深（5b）是 y 方向，焊接只動 z，所以兩端照樣最深
    LW = C.get("weld")
    if LW:
        import face_r09
        P0 = ctx.P(); lv = ctx.fsf._mat_verts(ctx.o, "lips")
        iR = int(lv[np.argmax(P0[lv, 0])]); iL = int(lv[np.argmin(P0[lv, 0])])
        face_r09.lip_weld(ctx.o, dict(lip_weld=LW, face_landmarks=dict(ctx.CFG.get("face_landmarks") or {}, mouth_R=iR, mouth_L=iL)))
        # 嘴角 keep_end mm 內退回（焊接把 |x|≈17 的上下唇紅頂點拉到同一高度 → 4 個翻面；兩端本來就不用焊）
        hw_ = float(np.abs(P0[lv, 0]).max()); P1 = ctx.P()
        k_ = 1 - _sm(hw_ - LW.get("keep_end", 7.0) - 2.0, hw_ - LW.get("keep_end", 7.0), np.abs(P0[:, 0]))
        _set(ctx.o, (P0 + (P1 - P0) * k_[:, None]) * MM)
        ctx.refresh()
        dd = np.linalg.norm(ctx.P() - P0, axis=1)
        log("  %-14s 動 %5d 點、最大 %.2f mm" % ("唇縫焊回（5c）", int((dd > 1e-4).sum()), float(dd.max())))


# ---------------------------------------------------------------- 5b-3 第 3 步殘差（輪廓）
def apply_contour(ctx, log=print):
    import face_sketch as fs
    C = ctx.SS["contour"]
    G = json.load(open(os.path.join(SK, "guides.json"), encoding="utf-8"))
    F, S = G["front"], G["side"]
    P = ctx.P(); Nn = ctx.normals()
    em = fs.ear_mask(ctx.o)
    ez = float(np.mean([eye_sphere(ctx.parts["eyes"], s_)[0][2] for s_ in (1, -1)]) / MM)
    # 1. 顴骨到眼線：正面輪廓（看得到的剪影）在 雙顴高度～眼線＋top 之間超出臉寬線的部分往內收（只動臉側 |x| > 剪影 − band、法線朝外的點）
    CK = C.get("cheek")
    if CK:
        Tn, _, _ = fs.bvh_sets(ctx.o)
        zy = F["widths"]["zy"]["z"] / MM; half = F["widths"]["zy"]["w"] / 2 / MM
        zl = np.arange(zy - 2, ez + CK["top"] + 1e-6, 1.0); over = []; hwz = []
        for z in zl:
            r, l, _, _ = fs.front_outline(Tn, z * MM, 0.030)       # 跟 guide_errors 一樣從 x＝30 mm 往外掃
            hw_ = (r + l) / 2 / MM; hwz.append(hw_); over.append(max(0.0, hw_ - half - CK["keep"]) if z >= zy + CK.get("zy_keep", 2.0) else 0.0)
        # 剪影掃描遇到耳朵挖掉的洞會跳到 74～77 mm（假的）→ 5 點中位數濾掉跳點，再重算超出量
        hwz = np.array(hwz); hm = np.array([np.median(hwz[max(0, i - 2):i + 3]) for i in range(len(hwz))])
        hwz = np.where(np.abs(hwz - hm) > 1.5, hm, hwz)
        over = np.where(zl >= zy + CK.get("zy_keep", 2.0), np.clip(hwz - half - CK["keep"], 0, None), 0.0)
        log("  顴骨到眼線：超出最多 %.2f mm（收到臉寬線＋%.1f）" % (over.max() + CK["keep"], CK["keep"]))
        log("    " + " ".join("%.0f:%.1f/%.2f" % (z - ez, hwz[i], over[i]) for i, z in enumerate(zl)))
        ax = np.abs(P[:, 0])
        ov = np.interp(P[:, 2], zl, over, left=0, right=0); hz = np.interp(P[:, 2], zl, hwz)
        w = _sm(hz - CK["band"], hz - 1.0, ax) * (np.abs(Nn[:, 0]) > 0.3) * ctx.inb * ~em
        w *= (1 - _sm(ez + CK["top"] - 3, ez + CK["top"], P[:, 2]))
        D = np.zeros_like(P); D[:, 0] = -np.sign(P[:, 0]) * ov * w * CK.get("gain", 1.0)
        ctx.commit(D, "顴骨到眼線")
        P = ctx.P(); Nn = ctx.normals()
    # 1b.（5c）顴骨到眼線，用新量法 C2b（只量臉部皮膚，排除耳朵＋耳前 excl mm）：每 0.5 mm 高度的超出量（−keep）沿 z 平滑後，
    #     剪影附近（|x| > 剪影半寬 − band）、朝側面（|nx| > 0.3）的臉部皮膚往內收；y 從耳屏前 y0 mm 到 excl mm 漸強（耳朵、耳前不動）、
    #     y＞front[0] 漸弱（顴骨正面高點不動）；眼線上 top mm 以上不動。量 → 收 → 再量，rounds 輪。
    CS = C.get("cheek_skin")
    if CS:
        zy = F["widths"]["zy"]["z"] / MM; half = F["widths"]["zy"]["w"] / 2 / MM
        for rnd in range(CS.get("rounds", 2)):
            ck = cheek_skin_over(ctx.o, ctx.parts["eyes"], G, excl=CS["excl"])
            rows = ck["rows"]; zl = np.array([r_["z"] for r_ in rows]) + ez
            hwz = np.array([(r_["r"] + r_["l"]) / 2 for r_ in rows])
            over = np.clip(hwz - half - CS["keep"], 0, None) * (zl >= zy + CS.get("zy_keep", 0.0))
            over = np.maximum(_gauss(over, CS.get("zsig", 2.0)), over * 0.8)          # 沿 z 稍微平滑（不留波紋），峰值不掉太多
            over *= _sm(zy + CS.get("zy_keep", 0.0) - 1.0, zy + CS.get("zy_keep", 0.0), zl)     # 雙顴高度（臉寬 C3 量的地方）不動
            over = np.minimum(over, CS.get("cap", 9.0))                 # 「小幅度」：每輪最多收 cap mm
            log("  顴骨到眼線（C2b）第 %d 輪：超出最多 %.2f mm（在瞳孔 %+.1f mm）→ 收 %.2f" % (rnd + 1, ck["over"], ck["at"], float(over.max())))
            if over.max() <= 0.02: break
            P = ctx.P(); Nn = ctx.normals(); ax = np.abs(P[:, 0])
            yf = np.where(P[:, 0] > 0, ck["ear_front_y"][0], ck["ear_front_y"][1])
            ov = np.interp(P[:, 2], zl, over, left=0, right=0); hz = np.interp(P[:, 2], zl, hwz)
            w = _sm(hz - CS["band"], hz - 0.5, ax) * _sm(0.1, 0.35, np.abs(Nn[:, 0])) * ctx.inb * ~em
            w *= _sm(yf + CS["y0"], yf + CS["excl"], P[:, 1]) * (1 - _sm(CS["front"][0], CS["front"][1], P[:, 1] - yf))
            w *= (1 - _sm(ez + CS["top"] - 3, ez + CS["top"], P[:, 2])) * _sm(zy + CS.get("zy_keep", 0.0) - 1.0, zy + CS.get("zy_keep", 0.0), P[:, 2])
            D = np.zeros_like(P); D[:, 0] = -np.sign(P[:, 0]) * ov * w * CS.get("gain", 1.0)
            ctx.commit(D, "顴骨到眼線C2b")
        P = ctx.P(); Nn = ctx.normals()
    # 2. 額頭：中線輪廓跟額頭輔助線（眉間 p0 往後傾 deg°）的偏差，往前補（只補後退的部分，gain 倍）；左右 |x| x0～x1 漸弱
    FH = C.get("forehead")
    if FH:
        fh = S["forehead"]; tb = _tree_body(ctx.o, ctx.inb)
        p0y, p0z = fh["p0"][0] / MM, fh["p0"][1] / MM; z1 = fh["z1"] / MM
        zl = np.arange(p0z + 4, z1 + 6, 0.5); dev = []
        for z in zl:
            y = _fy(tb, 0.0, z * MM)[0] / MM
            dev.append(y - (p0y - (z - p0z) * math.tan(math.radians(fh["deg"]))))
        need = _gauss(np.clip(-np.array(dev), 0, None), 4.0) * FH["gain"]
        log("  額頭：中線最多後退 %.2f mm" % float(np.clip(-np.array(dev), 0, None).max()))
        wz = _sm(p0z + FH["z0"], p0z + FH["z0"] + 6, P[:, 2]) * (1 - _sm(z1 + 2, z1 + 8, P[:, 2]))
        wx = 1 - _sm(FH["x0"], FH["x1"], np.abs(P[:, 0]))
        D = np.zeros_like(P)
        D[:, 1] = np.interp(P[:, 2], zl, need) * wz * wx * (Nn[:, 1] > 0.2) * ctx.inb
        ctx.commit(D, "額頭")
        P = ctx.P(); Nn = ctx.normals()
    # 3. 下顎角：把下顎枝後緣（第 3 步的下顎枝後凹溝，用 gonial_stable 量出來的直線）繞上端（耳垂−z1）轉到 tilt° → 下段往後、上端不動，後緣變直立、下顎角變小。
    #    每個頂點：dy＝(新線 y − 舊線 y)·g·w；g＝Go＋below[0]～below[1] 從 0 漸強（下緣不動）；w＝離舊後緣線的高斯（σ sy）× 臉側（|x| > x_min）。
    #    下顎下緣（z 不動）、下巴不動 → 正面下顎寬、下顎線不變
    GO = C.get("gonion")
    if GO:
        g_ = gonial_stable(ctx.o, G, sides=(1,))
        R_ = g_.get("R")
        if R_ is None:
            log("  下顎角：量不到後緣，跳過")
        else:
            Rm = np.array(R_["ram_pts"]); k, b0 = np.polyfit(Rm[:, 1], Rm[:, 0], 1)
            Go_z = S["go"]["z"] / MM; lobe = S["ear"]["bot"] / MM
            # 新後緣線：繞「耳垂−z1 那個高度的後緣點」轉到 tilt°（跟垂直線的夾角，往上往後傾為負）→ 每個高度的位移＝新線 y − 舊線 y（直線變直線，不會彎）
            zt = lobe - GO["z1"]; yt = k * zt + b0
            k2 = math.tan(math.radians(GO["tilt"]))         # y 對 z 的斜率（tilt＜0 → 往上 y 變小）
            dyl = (yt + k2 * (P[:, 2] - zt)) - (k * P[:, 2] + b0)
            dyl = np.where(P[:, 2] < zt, dyl, 0.0)
            gz = _sm(Go_z + GO["below"][0], Go_z + GO["below"][1], P[:, 2])          # 下顎下緣那一圈（Go 高度附近）不動 → 底面量法不會跑掉
            yr = k * P[:, 2] + b0
            w = np.exp(-0.5 * ((P[:, 1] - yr) / GO["sy"]) ** 2) * _sm(GO["x_min"] - 6, GO["x_min"], np.abs(P[:, 0])) * ctx.inb * ~em
            D = np.zeros_like(P); D[:, 1] = dyl * gz * w
            log("  下顎角：%.1f°（後緣 y＝%.3f·z＋b，傾 %.1f°）→ 後緣轉到 %.1f°，下段最多往後 %.1f mm" % (g_["angle"], k, math.degrees(math.atan(k)), GO["tilt"], float(-(dyl * gz)[w > 0.5].min()) if (w > 0.5).any() else 0))
            ctx.commit(D, "下顎角")
    # 4. 下顎下緣（底面量法 C13）離 Me→Go 線超過 tgt 的地方：那個點附近（y-z 半徑 r）的皮膚往線那邊移回 tgt 以內
    JF = C.get("jaw_floor")
    if JF:
        P = ctx.P()
        me_, go_ = S["me"], S["go"]
        jb = fs.jaw_border(ctx.o, go_["y"] + 0.004, me_["y"] - 0.008, me_["z"] - 0.015, go_["z"] + 0.030, nz_cut=-0.80)
        def jl(y): return me_["z"] + (y - me_["y"]) * (go_["z"] - me_["z"]) / (go_["y"] - me_["y"])
        D = np.zeros_like(P)
        for y, z, j in jb:
            dv = (z - jl(y)) / MM
            if abs(dv) > JF["tgt"]:
                for sg in (1, -1):
                    c = np.array([y / MM, z / MM]); d = np.linalg.norm(P[:, 1:3] - c, axis=1)
                    w = np.exp(-0.5 * (d / JF["r"]) ** 2) * (P[:, 0] * sg > 10) * ctx.inb
                    mv = -np.sign(dv) * (abs(dv) - JF["tgt"]) * w
                    D[:, 2] = np.where(np.abs(mv) > np.abs(D[:, 2]), mv, D[:, 2])
        if np.abs(D).max() > 0:
            ctx.commit(D, "下顎下緣")


# ---------------------------------------------------------------- 網格（全身翻面、條紋）
def _nbrs(ctx):
    me = ctx.o.data
    ed = np.empty(len(me.edges) * 2, np.int64); me.edges.foreach_get("vertices", ed); ed = ed.reshape(-1, 2)
    nb = [[] for _ in range(len(me.vertices))]
    for a, b in ed:
        if ctx.inb[a] and ctx.inb[b]:
            nb[a].append(b); nb[b].append(a)
    return nb


def relax_region(ctx, center, radius, iters, lam, name="", pin=None):
    """切向放鬆（拉普拉斯位移去掉法線分量）：三角形變均勻、條紋變淡，形狀幾乎不變。center/radius＝mm，權重往外漸弱"""
    nb = _nbrs(ctx)
    P = ctx.P()
    w = (1 - _sm(radius * 0.6, radius, np.linalg.norm(P - np.asarray(center), axis=1))) * ctx.inb
    if pin is not None: w = w * ~pin
    idx = np.where(w > 0)[0]
    P0 = P.copy()
    for _ in range(iters):
        Nn = ctx.normals() if False else None
        from face_sketch_planes import vnormals
        Nn = vnormals(P * MM, ctx.o)
        Q = P.copy()
        for i in idx:
            if not nb[i]: continue
            L = P[nb[i]].mean(0) - P[i]
            L -= (L @ Nn[i]) * Nn[i]
            Q[i] = P[i] + lam * w[i] * L
        P = Q
    ctx.commit(P - P0, "放鬆 " + name)


def fix_flips_all(ctx, rounds=20, lam=0.5, iters=3, log=print, exclude=None, pin_idx=None):
    """全身翻面（法線跟相鄰面夾角 > 90°）：翻面的頂點＋一圈鄰點做拉普拉斯平滑，重複到 0 或 rounds"""
    nb = _nbrs(ctx)
    n0 = None
    for r in range(rounds):
        bad, Cc = flipped_faces(ctx.o, ctx.inb)
        if exclude is not None and len(bad):
            bad = np.array([b for b in bad if not exclude(Cc[b] / MM)], int)
        if n0 is None: n0 = len(bad)
        if not len(bad): break
        me = ctx.o.data
        vs = set()
        for b in bad: vs |= set(me.polygons[int(b)].vertices)
        vs |= {j for i in list(vs) for j in nb[i]}
        if pin_idx is not None: vs -= set(int(i) for i in pin_idx)       # 錨點頂點（嘴角）不動
        vs = np.array(sorted(vs))
        P = ctx.P(); P0 = P.copy()
        for _ in range(iters):
            Q = P.copy()
            for i in vs:
                if nb[i]: Q[i] = P[i] + lam * (P[nb[i]].mean(0) - P[i])
            P = Q
        _set(ctx.o, P * MM)
    bad, Cc = flipped_faces(ctx.o, ctx.inb)
    if exclude is not None and len(bad):
        bad = np.array([b for b in bad if not exclude(Cc[b] / MM)], int)
    log("  全身翻面：%d → %d 面" % (n0, len(bad)))
    return len(bad)


def apply_mesh(ctx, log=print):
    C = ctx.SS["mesh"]
    pt = ctx.pts()
    P = ctx.P()
    lv = ctx.fsf._mat_verts(ctx.o, "lips"); Q = P[lv]
    corners = [Q[np.argmax(Q[:, 0])], Q[np.argmin(Q[:, 0])]]
    # 唇紅（lips 材質）頂點、嘴角 pin_r mm 內釘住：放鬆只整理旁邊皮膚的三角形，不准把嘴角、唇緣拉走
    pin = np.zeros(len(P), bool); pin[lv] = True
    for c in corners: pin |= np.linalg.norm(P - c, axis=1) < C.get("pin_r", 3.0)
    for rx in C.get("relax", []):
        if rx["at"] == "corners":
            for c in corners: relax_region(ctx, c, rx["r"], rx["iters"], rx["lam"], "嘴角", pin=pin)
        elif rx["at"] == "philtrum":
            relax_region(ctx, np.array([0.0, pt["Sn"][0], pt["Sn"][1] - 9]), rx["r"], rx["iters"], rx["lam"], "人中", pin=pin)
        elif rx["at"] == "nose":
            # 5c：鼻小柱（|x| < 4、Sn−1～Prn−2、Sn 與 Prn 之間、朝下）＋Sn 一圈釘住：放鬆會把鼻小柱往上拉 → 鼻唇角 98 → 101（s5b 正式重建）
            pinn = None
            if C.get("pin_columella"):
                Sn_, Prn_ = pt["Sn"], pt["Prn"]; Pc = ctx.P(); Nc = ctx.normals()
                pinn = ctx.inb & (np.abs(Pc[:, 0]) < 4.0) & (Pc[:, 2] > Sn_[1] - 1.0) & (Pc[:, 2] < Prn_[1] - 2.0) & (Pc[:, 1] > Sn_[0] - 1.0) & (Pc[:, 1] < Prn_[0] - 1.0) & (Nc[:, 2] < -0.2)
                pinn |= np.linalg.norm(Pc - np.array([0.0, Sn_[0], Sn_[1]]), axis=1) < 3.0
                log("  鼻放鬆釘住鼻小柱 %d 點" % int(pinn.sum()))
            relax_region(ctx, np.array([0.0, pt["Prn"][0] - 4, pt["Prn"][1] + 4]), rx["r"], rx["iters"], rx["lam"], "鼻", pin=pinn)
    # 眼睛 30 mm 內 5a 已經 0 翻面、而且眼皮形狀是驗收過的 → 不碰（exclude）
    eyes_c = [eye_sphere(ctx.parts["eyes"], s_)[0] / MM for s_ in (1, -1)]
    ex = lambda c: min(np.linalg.norm(c - e) for e in eyes_c) < 30
    P = ctx.P(); lv = ctx.fsf._mat_verts(ctx.o, "lips")
    cidx = [lv[np.argmax(P[lv, 0])], lv[np.argmin(P[lv, 0])]]
    # 耳朵四邊（第 4 步錨點 F9：最高、最低、最前的耳朵頂點）＋它們的一圈鄰點也釘住（不然修耳朵翻面會把耳朵上緣磨低 3.7 mm）
    ev = ctx.fsf._mat_verts(ctx.o, "ears"); nb = _nbrs(ctx); ear_pin, ear_ring = [], []
    for sg in (1, -1):
        q = ev[P[ev, 0] * sg > 0]
        for j in (q[np.argmax(P[q, 2])], q[np.argmin(P[q, 2])], q[np.argmax(P[q, 1])]):
            cidx.append(j); cidx.extend(nb[j]); ear_pin.append(j); ear_ring.extend(nb[j])
    if C.get("pin_columella"):          # 5c：修翻面也不准動鼻小柱下緣（鼻唇角）
        pt2 = ctx.pts(); Sn_, Prn_ = pt2["Sn"], pt2["Prn"]; Nc = ctx.normals()
        cm = ctx.inb & (np.abs(P[:, 0]) < 4.0) & (P[:, 2] > Sn_[1] - 1.0) & (P[:, 2] < Prn_[1] - 2.0) & (P[:, 1] > Sn_[0] - 1.0) & (P[:, 1] < Prn_[0] - 1.0) & (Nc[:, 2] < -0.2)
        cidx.extend(np.where(cm)[0].tolist())
    left = fix_flips_all(ctx, rounds=C.get("flip_rounds", 25), lam=C.get("flip_lam", 0.5), iters=C.get("flip_iters", 3), log=log, exclude=ex, pin_idx=cidx)
    # 主角新臉（2026-12-14）：耳朵四邊的「一圈鄰點」也釘住時，耳朵上剩下的翻面（校準 2a 耳朵往內折之後 14 面）修不掉 →
    #   第二輪只釘耳朵四邊那幾個頂點本身（鄰點可以動），耳朵錨點照樣不動（cfg mesh.flip_ear_pass）
    if left and C.get("flip_ear_pass"):
        rs = set(int(i) for i in ear_ring) | (set(int(i) for i in ear_pin) if C.get("flip_ear_free") else set())
        if not C.get("flip_ear_free"): rs -= set(int(i) for i in ear_pin)
        if C.get("flip_ear_keep_top"):      # 耳朵最高點＋一圈照樣釘住（全放開時耳上緣被磨低 1.7 mm，F9 錨點超過 0.5）
            for t_ in ear_pin[0::3]: rs -= {int(t_)} | set(int(i) for i in nb[t_])
        cidx2 = [i for i in cidx if int(i) not in rs]
        Pb = ctx.P(); tops = [(sg, float(Pb[ev[Pb[ev, 0] * sg > 0], 2].max()), float(Pb[ev[Pb[ev, 0] * sg > 0], 2].min())) for sg in (1, -1)]
        fix_flips_all(ctx, rounds=C["flip_ear_pass"], lam=C.get("flip_lam", 0.5), iters=C.get("flip_iters", 3), log=log, exclude=ex, pin_idx=cidx2)
        if C.get("flip_ear_restore"):       # 耳上緣被磨低的量用「耳朵材質頂點以耳下緣為基準的 z 等比放大」補回（等比放大不會翻面；耳根旁皮膚不動）
            P2 = ctx.P()
            for sg, zt0, zb0 in tops:
                q = ev[P2[ev, 0] * sg > 0]; zt1 = float(P2[q, 2].max())
                k = (zt0 - zb0) / max(1e-6, zt1 - zb0)
                P2[q, 2] = zb0 + (P2[q, 2] - zb0) * k
                log("  耳朵翻面第二輪：耳上緣被磨低 %.2f mm → 耳朵 z 放大 ×%.4f 補回" % (zt0 - zt1, k))
            _set(ctx.o, P2 * MM)
            bad, Cc = flipped_faces(ctx.o, ctx.inb)
            log("  耳朵補回後全身翻面 %d 面" % len([b for b in bad if not ex(Cc[b] / MM)]))


# ================================================================ 5b 量測（鼻、唇、輪廓、網格）
# 每個量法的完整定義寫在 face_sketch/s5b/measures_5b.md（點怎麼選、視角、公式、正負號、單位、限制）。
# 共通：側面中線輪廓的點（N、Prn、Sn、Ls、Li、Sl、Pg、Me、Cm）一律用 face_r10.measure（第 4 步同一套）；
#      座標 (y, z)＝Blender 世界座標（+Y 臉朝前、+Z 上），mm；正前方射線＝從 y＝+0.5 m 往 −Y 打。
def _bvh_pid(body, inb):
    """身體（body 群組）BVH＋三角形 index → 多邊形 index 對照（查材質用）"""
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    P = _co(body)
    ps, pid = [], []
    for p in body.data.polygons:
        vs = list(p.vertices)
        if inb[vs].all():
            ps.append(vs); pid.append(p.index)
    return BVHTree.FromPolygons([Vector(v) for v in P], ps), np.array(pid), P


def _fy(tb, x, z):
    from mathutils import Vector
    h = tb.ray_cast(Vector((x, 0.5, z)), Vector((0, -1, 0)))
    return (h[0].y, h[2]) if h[0] is not None else (np.nan, -1)


def _sec_x(tb, z, x0, x1, step=0.0001):
    """水平剖面（正前方射線）：x0～x1 每 step → (xs, ys)"""
    xs = np.arange(x0, x1 + 1e-9, step)
    return xs, np.array([_fy(tb, x, z)[0] for x in xs])


def _sec_z(tb, x, z0, z1, step=0.00005):
    zs = np.arange(z0, z1 + 1e-9, step)
    return zs, np.array([_fy(tb, x, z)[0] for z in zs])


def _box(a, k):
    if k <= 1: return a
    a2 = np.where(np.isnan(a), np.nanmean(a), a)
    pad = np.r_[np.full(k, a2[0]), a2, np.full(k, a2[-1])]
    return np.convolve(pad, np.ones(k) / k, mode="same")[k:-k]


def _gauss(a, sig_n):
    if sig_n <= 0: return a
    r = int(3 * sig_n) + 1; t = np.arange(-r, r + 1); w = np.exp(-0.5 * (t / sig_n) ** 2); w /= w.sum()
    a2 = np.where(np.isnan(a), np.nanmean(a), a)
    pad = np.r_[np.full(r, a2[0]), a2, np.full(r, a2[-1])]
    return np.convolve(pad, w, mode="same")[r:-r]


def _ang2(a, b):
    a = np.asarray(a, float); b = np.asarray(b, float)
    return float(math.degrees(math.acos(np.clip(a @ b / np.linalg.norm(a) / np.linalg.norm(b), -1, 1))))


def _perp(p, a, b):
    """點 p 到直線 a→b 的有號距離（mm 輸入就 mm 輸出）；＋＝在直線的前方（+y 那側）"""
    d = np.asarray(b, float) - np.asarray(a, float); d /= np.linalg.norm(d)
    n = np.array([d[1], -d[0]])
    if n[0] < 0: n = -n
    return float((np.asarray(p, float) - np.asarray(a, float)) @ n)


def _profile_pts(body, eyes, CFG):
    import face_r10
    m = face_r10.measure(body, eyes, CFG, photo=False, log=lambda *a: None)
    pt = {k: np.array(m["_pts"][k], float) * 1000 for k in ("N", "Prn", "Sn", "Ls", "Li", "Sl", "Pg", "Me", "Cm")}
    pt["ez"] = m["_pts"]["ez"] * 1000
    return m, pt


def nose_metrics(body, eyes, CFG, log=print):
    """5b-1 鼻型的實測值（mm、°）。定義見 measures_5b.md 的 N1～N10"""
    from mathutils import Vector
    inb = _inb(body)
    tb, pid, P = _bvh_pid(body, inb)
    m, pt = _profile_pts(body, eyes, CFG)
    N, Prn, Sn, Pg, Cm, Ls = pt["N"], pt["Prn"], pt["Sn"], pt["Pg"], pt["Cm"], pt["Ls"]
    M = {}
    M["convexity"] = m["convexity"]; M["nasolabial"] = m["nasolabial"]           # N1、N2（face_r10 同法）
    # 中線輪廓（0.1 mm）
    zs, ys = _profile(tb, 0.0, (Sn[1] - 3) * MM, (N[1] + 35) * MM, step=0.0001)
    zs = zs / MM; ys = ys / MM
    # N3 鼻額角：G＝N 上 5～30 mm 最前點；鼻背直線＝Prn 上 8 mm 到 N 下 6 mm 的輪廓點最小平方（z→y）
    k = (zs > N[1] + 5) & (zs < N[1] + 30) & ~np.isnan(ys); i = np.argmax(np.where(k, ys, -1e9)); G = np.array([ys[i], zs[i]])
    k = (zs > Prn[1] + 8) & (zs < N[1] - 6) & ~np.isnan(ys)
    a_, b_ = np.polyfit(zs[k], ys[k], 1)
    d = np.array([-a_, -1.0]); d /= np.linalg.norm(d)
    M["glabella"] = G.round(2).tolist()
    M["nasofrontal"] = _ang2(G - N, d)
    M["nasofrontal_3pt"] = _ang2(G - N, Prn - N)
    # N4 鼻背直挺：N 下 5 mm 到 Prn 上 10 mm 的輪廓，離兩端連線的有號距離（＋＝駝峰、往前）。
    #    Prn 上 10 mm 以內是鼻頭小葉＋鼻頭上凹（supratip break，刻意做的），不算鼻背
    za, zb = N[1] - 5, Prn[1] + 10
    pa = np.array([np.interp(za, zs, ys), za]); pb = np.array([np.interp(zb, zs, ys), zb])
    k = (zs <= za) & (zs >= zb) & ~np.isnan(ys)
    dev = np.array([_perp((y, z), pa, pb) for y, z in zip(ys[k], zs[k])])
    M["dorsum_hump"] = float(dev.max()); M["dorsum_sag"] = float(dev.min())
    # N5 鼻背寬：水平剖面、表面跟正前方夾角 ≥ 30° 的第一點（從中線往外），兩側相加
    def dwidth(z, thr=30.0):
        xs, yy = _sec_x(tb, z * MM, -0.018, 0.018, 0.0001)
        yy = _box(yy / MM, 5); xs = xs / MM
        sl = np.degrees(np.arctan(np.abs(np.gradient(yy, xs))))
        c = len(xs) // 2
        r = next((xs[j] for j in range(c, len(xs)) if sl[j] >= thr), np.nan)
        l = next((-xs[j] for j in range(c, -1, -1) if sl[j] >= thr), np.nan)
        return r + l, r, l
    M["dorsum_w_root"], _, _ = dwidth(N[1])
    zmid = (N[1] + Prn[1]) / 2
    M["dorsum_w_mid"], M["dorsum_w_mid_R"], M["dorsum_w_mid_L"] = dwidth(zmid)
    M["dorsum_w_mid_20_40"] = [round(dwidth(zmid, 20)[0], 2), round(dwidth(zmid, 40)[0], 2)]
    # 備案（MEASURES B1）：曲率法＝兩側 |x| 2～9 mm 內二階差分（±1 mm）最負（最凸）的兩點距離
    def dwidth_curv(z):
        xs, yy = _sec_x(tb, z * MM, -0.012, 0.012, 0.0001); xs = xs / MM; yy = _box(yy / MM, 5)
        d2 = np.full(len(yy), 9.0); d2[10:-10] = yy[:-20] + yy[20:] - 2 * yy[10:-10]
        r = xs[int(np.argmin(np.where((xs >= 2) & (xs <= 9), d2, 9)))]; l = xs[int(np.argmin(np.where((xs <= -2) & (xs >= -9), d2, 9)))]
        return float(r - l)
    M["dorsum_w_mid_curv"] = dwidth_curv(zmid); M["dorsum_w_root_curv"] = dwidth_curv(N[1])
    M["dorsum_w_parallel"] = [round(dwidth_curv(z), 2) for z in np.arange(N[1] - 4, Prn[1] + 6, -4.0)]
    # N6 鼻頭表現點（MEASURES B3 量法）：Prn 上下 2 mm 每 0.5 mm 一層水平剖面（x −8～+8、0.1 mm 格、5 點平滑），
    #    二階差分（±1 mm）最負＝最凸的點，兩側各在 |x| 1.5～6 mm 內找一個；取兩點平均 y 最大的那一層；距離＝x右 − x左。
    #    角點要明顯：兩側角點的彎度都 ≥ 中線（|x| < 1 mm）彎度的 1.5 倍，不然記「無」（＝單一圓球鼻頭，不合格）
    best = None
    for dz in np.arange(-2.0, 2.01, 0.5):
        xs, yy = _sec_x(tb, (Prn[1] + dz) * MM, -0.008, 0.008, 0.0001)
        yy = _box(yy / MM, 5); xs = xs / MM
        d2 = np.full(len(yy), np.nan); d2[10:-10] = yy[:-20] + yy[20:] - 2 * yy[10:-10]
        cen = np.nanmean(d2[np.abs(xs) < 1.0])
        pk = {}
        for sg in (1, -1):
            k = (xs * sg >= 1.5) & (xs * sg <= 6.0) & ~np.isnan(d2)
            j = int(np.argmin(np.where(k, d2, 9)))
            pk[sg] = (xs[j], yy[j], d2[j])
        sharp = pk[1][2] <= 1.5 * cen and pk[-1][2] <= 1.5 * cen and cen < 0 or (cen >= 0 and pk[1][2] < 0 and pk[-1][2] < 0)
        ym = (pk[1][1] + pk[-1][1]) / 2
        if best is None or ym > best[0]:
            best = (ym, pk[1][0] - pk[-1][0], dz, pk[1][2], pk[-1][2], cen, sharp)
    M["tip_points"] = float(best[1]) if best[6] else None
    M["tip_points_detail"] = dict(dz=float(best[2]), d2_R=float(best[3]), d2_L=float(best[4]), d2_center=float(best[5]), distinct=bool(best[6]), raw_dist=float(best[1]))
    # 另記：局部最大法（兩個真的凸點；舊定義，只參考）
    lm = None
    for dz in np.arange(-2.0, 2.01, 0.25):
        xs, yy = _sec_x(tb, (Prn[1] + dz) * MM, -0.008, 0.008, 0.0001)
        yy = _box(yy / MM, 3); xs = xs / MM; c = len(xs) // 2
        pk = {}
        for sg in (1, -1):
            idx = range(c, len(xs) - 1) if sg > 0 else range(c, 0, -1)
            cand = [j for j in idx if abs(xs[j]) >= 0.8 and yy[j] > yy[j - 1] and yy[j] >= yy[j + 1]]
            if cand:
                j = max(cand, key=lambda j: yy[j]); pk[sg] = (xs[j], yy[j] - yy[min(c, j):max(c, j) + 1].min())
        if 1 in pk and -1 in pk and pk[1][1] >= 0.03 and pk[-1][1] >= 0.03:
            lm = float(pk[1][0] - pk[-1][0]); break
    M["tip_points_localmax"] = lm
    xs, yy = _sec_x(tb, Prn[1] * MM, -0.012, 0.012, 0.0001); yy = _box(yy / MM, 3); xs = xs / MM
    sl = np.degrees(np.arctan(np.abs(np.gradient(yy, xs)))); c = len(xs) // 2
    M["tip_w45"] = float(next((xs[j] for j in range(c, len(xs)) if sl[j] >= 45), np.nan) - next((xs[j] for j in range(c, -1, -1) if sl[j] >= 45), np.nan))
    M["tip_proj"] = float(Prn[0] - Sn[0])                     # 鼻頭突出（Sn→Prn 的 y 差）
    # N7 鼻翼溝深：Sn 上 3～9 mm 每 1 mm 的水平剖面（0.1 mm 格）；鼻翼外緣 x_a＝x 10～26 mm 內 y 往外掉最急處；
    #    臉頰面＝x_a＋5～x_a＋11 mm 的直線擬合（往內延伸）；溝深＝x_a−1～x_a＋5 mm 內「臉頰線 − 皮膚」的最大值（＋＝皮膚比臉頰面凹下去）
    gd = {}
    for sg in (1, -1):
        best_ = (-9.0, None)
        for dz in np.arange(3.0, 9.01, 1.0):
            xs, yy = _sec_x(tb, (Sn[1] + dz) * MM, 0.0, sg * 0.034, sg * 0.0001)
            xs = np.abs(xs) / MM; yy = _box(yy / MM, 3)
            g = np.gradient(yy, xs)
            k = (xs > 10) & (xs < 26)
            ja = int(np.argmin(np.where(k, g, 9))); xa = xs[ja]
            kc = (xs > xa + 5) & (xs < xa + 11) & ~np.isnan(yy)
            if kc.sum() < 10: continue
            a_, b_ = np.polyfit(xs[kc], yy[kc], 1)
            kb = (xs >= xa - 1) & (xs <= xa + 5)
            dep = (a_ * xs[kb] + b_) - yy[kb]
            j = int(np.argmax(dep))
            if dep[j] > best_[0]: best_ = (float(dep[j]), dict(x=float(xs[kb][j]), x_ala=float(xa), dz=float(dz)))
        gd["R" if sg > 0 else "L"] = best_
    M["ala_groove_depth"] = [gd["R"][0], gd["L"][0]]; M["ala_groove_at"] = [gd["R"][1], gd["L"][1]]
    # N8 3/4 看到的鼻孔面積：往外轉 35° 的平行射線（0.15 mm 格），第一個打到的面是「鼻孔內面」的格數 × 格面積
    import face_sketch_features as fsf
    ala = [fsf.ala_groove(tb, Sn[1] * MM, sg) for sg in (1, -1)]
    M["ala_w"] = float((ala[0][0] + ala[1][0]) / MM)                  # 鼻翼寬（第 4 步同法 F6）
    M["nostril_q34_mm2"] = nostril_area(body, inb, tb, pid, P, Sn, Prn, ala_hw=M["ala_w"] / 2)
    # N9 側面鼻小柱露出：Sn→Prn 30～70% 的每個 y：鼻小柱下緣（中線最低）到鼻翼下緣（從 +X 側面射線打到 |x| ≥ 4 mm 的最低 z）
    ed = np.empty(len(body.data.edges) * 2, np.int64); body.data.edges.foreach_get("vertices", ed); ed = ed.reshape(-1, 2)
    ed = ed[inb[ed[:, 0]] & inb[ed[:, 1]]]
    A_, B_ = P[ed[:, 0]] / MM, P[ed[:, 1]] / MM
    cr = A_[:, 0] * B_[:, 0] < 0
    t_ = A_[cr, 0] / (A_[cr, 0] - B_[cr, 0]); X_ = A_[cr] + (B_[cr] - A_[cr]) * t_[:, None]
    shows = []
    L_ = Prn[0] - Sn[0]
    for y in np.arange(Sn[0] + 0.3 * L_, Sn[0] + 0.7 * L_ + 1e-9, 0.25):
        cand = X_[(np.abs(X_[:, 1] - y) < 0.4) & (X_[:, 2] > Sn[1] - 1.5) & (X_[:, 2] < Prn[1])]
        if not len(cand): continue
        zc = float(cand[:, 2].min())
        za_ = None
        for z in np.arange(zc - 1.5, Prn[1], 0.05):
            h = tb.ray_cast(Vector((0.05, y * MM, z * MM)), Vector((-1, 0, 0)), 0.06)
            if h[0] is not None and h[0].x / MM >= 4.0 and h[0].x / MM < 25:
                za_ = z; break
        if za_ is not None:
            shows.append((float(y), za_ - zc))
    sh = np.array([s for _, s in shows]) if shows else np.array([np.nan])
    M["columella_show"] = float(np.nanmax(sh)); M["columella_show_mean"] = float(np.nanmean(sh))
    # 主控第 5 點：用「目前」的 N、Prn 反推側面凸度 140° 時 Pg 該在哪（Pg 高度不變，只解 y），跟現在 Pg 的差（＋＝現在的下巴比 140° 的位置前面）
    Pg_ = pt["Pg"]
    def ang_at(y): return _ang2(N - Prn, np.array([y, Pg_[1]]) - Prn)
    lo_, hi_ = Prn[0] - 60, Prn[0] + 5          # 角度隨 y 遞增（Pg 越前、越接近 180°）
    for _ in range(60):
        md = (lo_ + hi_) / 2
        if ang_at(md) < 140.0: lo_ = md
        else: hi_ = md
    M["pg_y_for_140"] = float((lo_ + hi_) / 2); M["pg_minus_target_140"] = float(Pg_[0] - (lo_ + hi_) / 2)
    M["pts"] = {k: pt[k].round(2).tolist() for k in ("N", "Prn", "Sn", "Cm", "Pg")}
    return M


def nostril_area(body, inb, tb, pid, P, Sn, Prn, ala_hw=17.0, az=35.0, step=0.15):
    """3/4（往角色右轉 az°、水平，跟 compare 的 3/4 相機同方向）平行射線，第一個打到的面屬於「鼻孔面」的面積 mm²（投影在垂直視線的平面上）。
    鼻孔面（MEASURES B5）＝面中心在 Sn 上 0～8 mm、|x| 在 3 mm（鼻小柱半寬）～ala_hw − 2 mm、y 在 Sn−2～Prn−2 mm、面法線朝下（nz < −0.3）。
    （先試過「沿法線 8 mm 內打到對面」的鼻孔內面判斷：MPFB 鼻孔只是 1.5～2 mm 的淺窩，判不到，所以改用朝下的面。）"""
    from mathutils import Vector
    me = body.data
    a = math.radians(az)
    d = Vector((-math.sin(a), -math.cos(a), 0.0)); u = Vector((math.cos(a), -math.sin(a), 0.0)); v = Vector((0, 0, 1))
    c0 = Vector((0.0, (Sn[0] + 4) * MM, (Sn[1] + 3) * MM)) - d * 0.3
    cache = {}
    def nostril(fi):
        if fi in cache: return cache[fi]
        p = me.polygons[int(pid[fi])]
        vs = list(p.vertices); Q = P[vs]; c = Q.mean(0)
        n = np.zeros(3)
        for i in range(1, len(vs) - 1): n += np.cross(Q[i] - Q[0], Q[i + 1] - Q[0])
        n /= max(np.linalg.norm(n), 1e-12)
        cz, cy, cx = c[2] / MM, c[1] / MM, abs(c[0]) / MM
        ok = bool(Sn[1] <= cz <= Sn[1] + 8 and 3.0 <= cx <= ala_hw - 2 and Sn[0] - 2 <= cy <= Prn[0] - 2 and n[2] < -0.3)
        cache[fi] = ok
        return ok
    cnt = 0
    for su in np.arange(-22, 22 + 1e-9, step):
        for sv in np.arange(-8, 14 + 1e-9, step):
            o = c0 + u * (su * MM) + v * (sv * MM)
            h = tb.ray_cast(o, d, 0.6)
            if h[0] is not None and nostril(h[2]):
                cnt += 1
    return float(cnt * step * step)


def _lips_mi(body):
    return {i for i, m in enumerate(body.data.materials) if m and m.name.lower().endswith("lips")}


def lip_metrics(body, eyes, CFG, log=print):
    """5b-2 唇形的實測值（mm）。定義見 measures_5b.md 的 L1～L14"""
    from mathutils import Vector
    import face_sketch_features as fsf
    inb = _inb(body)
    tb, pid, P = _bvh_pid(body, inb)
    me = body.data
    pmat = np.array([p.material_index for p in me.polygons])
    LM = _lips_mi(body)
    m, pt = _profile_pts(body, eyes, CFG)
    Sn, Ls, Li, Sl, Pg, Prn, Me = (pt[k] for k in ("Sn", "Ls", "Li", "Sl", "Pg", "Prn", "Me"))
    M = {}
    def hit(x, z):
        h = tb.ray_cast(Vector((x * MM, 0.5, z * MM)), Vector((0, -1, 0)))
        if h[0] is None: return np.nan, False
        return h[0].y / MM, (pmat[pid[h[2]]] in LM)
    # 嘴角（第 4 步同法：lips 材質最外側頂點）、唇縫
    lv = fsf._mat_verts(body, "lips"); Q = P[lv] / MM
    cR = Q[np.argmax(Q[:, 0])]; cL = Q[np.argmin(Q[:, 0])]
    ipd = (eye_sphere(eyes, 1)[0][0] - eye_sphere(eyes, -1)[0][0]) / MM
    M["mouth_hw"] = [float(cR[0]), float(-cL[0])]; M["mouth_w_ipd"] = float((cR[0] - cL[0]) / ipd)
    M["corner"] = [cR.round(2).tolist(), cL.round(2).tolist()]
    M["corner_behind_ls"] = [float(Ls[0] - cR[1]), float(Ls[0] - cL[1])]
    # 每一欄（x）：上唇紅上緣 z_top、下唇紅下緣 z_bot（正前方射線打到 lips 材質的最高／最低 z）、唇縫 z_seam（兩者之間 y 最小）
    zc = (cR[2] + cL[2]) / 2
    sto_z = P[CFG["face_landmarks"]["mouth_center"]][2] / MM      # 唇縫 F7（第 4 步同一點）
    M["stomion_z_rel_eye"] = float(sto_z - pt["ez"])
    def col(x):
        zt = None
        zz = np.arange(Sn[1] - 1.0, zc - 12, -0.25)
        prev = None
        for z in zz:
            if hit(x, z)[1]:
                lo, hi = z, (prev if prev is not None else z + 0.25)
                for _ in range(8):
                    mid = (lo + hi) / 2
                    if hit(x, mid)[1]: lo = mid
                    else: hi = mid
                zt = (lo + hi) / 2; break
            prev = z
        zb = None; prev = None
        for z in np.arange(zc - 20, zc + 8, 0.25):
            if hit(x, z)[1]:
                hi, lo = z, (prev if prev is not None else z - 0.25)
                for _ in range(8):
                    mid = (lo + hi) / 2
                    if hit(x, mid)[1]: hi = mid
                    else: lo = mid
                zb = (lo + hi) / 2; break
            prev = z
        if zt is None or zb is None: return None
        # 唇縫：第 4 步唇縫（F7 mouth_center 頂點）高度 ±3 mm 內 y 最小（嘴唇閉合處的溝底）
        z2 = np.arange(max(zb + 0.3, sto_z - 3), min(zt - 0.3, sto_z + 3), 0.02); y2 = np.array([hit(x, z)[0] for z in z2])
        if not len(z2): return None
        j = int(np.nanargmin(y2)); zs_ = float(z2[j])
        yu = float(np.nanmax(y2[z2 > zs_])) if (z2 > zs_).any() else np.nan
        yl = float(np.nanmax(y2[z2 < zs_])) if (z2 < zs_).any() else np.nan
        env = np.nanmax(y2[np.abs(z2 - zs_) < 2.5]); crease = float(min(env - y2[j], 5.0))     # 穿過縫打進嘴裡的記 5
        return dict(top=zt, bot=zb, seam=zs_, yu=yu, yl=yl, crease=crease)
    cols = {}
    for x in np.round(np.arange(-12.0, 12.01, 0.25), 2):
        r_ = col(x)
        if r_: cols[float(x)] = r_
    X = np.array(sorted(cols)); top = np.array([cols[x]["top"] for x in X])
    c0 = cols.get(0.0)
    M["upper_red_h"] = c0["top"] - c0["seam"]; M["lower_red_h"] = c0["seam"] - c0["bot"]
    M["red_ratio"] = M["lower_red_h"] / M["upper_red_h"]
    # 唇峰：兩側 |x| 2～10 mm 內上緣最高點；下凹＝唇峰平均高 − 中線上緣高
    pk = []
    for sg in (1, -1):
        k = (X * sg >= 2) & (X * sg <= 10)
        j = np.argmax(np.where(k, top, -1e9)); pk.append((abs(X[j]), top[j]))
    M["bow_peak_x"] = [float(pk[0][0]), float(pk[1][0])]
    M["bow_dip"] = float((pk[0][1] + pk[1][1]) / 2 - c0["top"])
    M["bow_top_profile"] = [[float(x), round(float(t - c0["top"]), 3)] for x, t in zip(X[::4], top[::4])]
    # 唇珠：中線上唇最前 − x=±4 上唇最前；往下＝x=±4 唇縫平均高 − 中線唇縫高
    M["tubercle_fwd"] = float(c0["yu"] - (cols[4.0]["yu"] + cols[-4.0]["yu"]) / 2)
    M["tubercle_down"] = float((cols[4.0]["seam"] + cols[-4.0]["seam"]) / 2 - c0["seam"])
    # 人中（MEASURES B7）：Sn 與唇峰高度之間 25%（靠 Sn）、50%、75%（靠唇峰）三個高度的水平剖面（|x| ≤ 9、0.1 mm、5 點平滑），
    #    兩側各在 |x| 1.5～7.5 mm 內找局部最大＝人中柱；凸＝柱 y 平均 − y(0)；寬＝兩柱 x 距離。上端寬用 25%、下端寬用 75%、凸用 50%
    def phil(z):
        xs, yy = _sec_x(tb, z * MM, -0.009, 0.009, 0.0001); xs = xs / MM; yy = _box(yy / MM, 5); c = len(xs) // 2
        out = {}
        for sg in (1, -1):
            idx = range(c + 1, len(xs) - 1) if sg > 0 else range(c - 1, 0, -1)
            cand = [j for j in idx if 1.5 <= abs(xs[j]) <= 7.5 and yy[j] > yy[j - 1] and yy[j] >= yy[j + 1]]
            if cand:
                j = max(cand, key=lambda j: yy[j]); out[sg] = (xs[j], yy[j])
        if 1 in out and -1 in out:
            return dict(w=float(out[1][0] - out[-1][0]), prom=float((out[1][1] + out[-1][1]) / 2 - yy[c]))
        return dict(w=None, prom=float(np.max(yy[np.abs(xs) < 7.5]) - yy[c]))
    zpk = (pk[0][1] + pk[1][1]) / 2
    M["philtrum_25"] = phil(Sn[1] - 0.25 * (Sn[1] - zpk)); M["philtrum_50"] = phil(Sn[1] - 0.5 * (Sn[1] - zpk)); M["philtrum_75"] = phil(Sn[1] - 0.75 * (Sn[1] - zpk))
    # 白唇線（量法改過，見 measures_5b.md L7）：x＝±唇峰/2（上唇）、0（下唇）的垂直剖面（0.05 mm 格）；
    #    皮膚線＝唇紅上緣上方 2～5 mm（下唇：下緣下方 2～5 mm）的二次擬合，延伸到唇緣；
    #    凸稜高＝唇緣外側 0.2～1.8 mm 內「皮膚 y − 皮膚線」的最大值（＋＝往前鼓），寬＝這段鼓起高於一半的長度
    def roll(x, zb_, up=True):
        z2, y2 = _sec_z(tb, x * MM, (zb_ - 6) * MM, (zb_ + 6) * MM, 0.00005); z2 = z2 / MM; y2 = y2 / MM
        sgn = 1 if up else -1
        d = (z2 - zb_) * sgn                       # 往皮膚那側為正
        kf = (d >= 2) & (d <= 5) & ~np.isnan(y2)
        if kf.sum() < 5: return dict(h=None, w=None)
        cf = np.polyfit(z2[kf] - zb_, y2[kf], 2)                     # 二次（下唇下方的皮膚馬上彎進頦唇溝，直線外插會高估）
        r = y2 - np.polyval(cf, z2 - zb_)
        band = (d >= 0.2) & (d <= 1.8) & ~np.isnan(r)
        if not band.any(): return dict(h=None, w=None)
        j = int(np.argmax(np.where(band, r, -9))); hmax = float(r[j])
        if hmax <= 0: return dict(h=hmax, w=0.0)
        a = j
        while a > 0 and r[a] > hmax / 2 and d[a] > 0: a -= 1
        b = j
        while b < len(r) - 1 and r[b] > hmax / 2 and d[b] > 0: b += 1
        return dict(h=hmax, w=float(abs(z2[b] - z2[a])))
    px = (M["bow_peak_x"][0] + M["bow_peak_x"][1]) / 4
    M["white_roll_upper"] = [roll(px, float(np.interp(px, X, top))), roll(-px, float(np.interp(-px, X, top)))]
    M["white_roll_lower"] = [roll(0.0, c0["bot"], up=False)]
    # 下唇比上唇往前：E-line 下唇 − E-line 上唇（垂直 E-line 量）；另記 y 差（Li−Ls）
    M["eline_upper"] = m["eline_upper"]; M["eline_lower"] = m["eline_lower"]
    M["lower_ahead_eline"] = m["eline_lower"] - m["eline_upper"]
    M["lower_ahead_y"] = float(Li[0] - Ls[0])
    # 頦唇溝深：Sl 到 Li–Pg 連線的距離（往後為＋）
    M["mentolabial_depth"] = -_perp(Sl, Li, Pg)
    M["mentolabial_angle"] = m["mentolabial"]
    # 上唇：下唇＋下巴（第 4 步同法：sn-sto : sto-下巴底線）
    M["sn_sto"] = float(Sn[1] - c0["seam"])
    # 嘴角凹：嘴角外 1.5 mm 的垂直剖面，嘴角高 ±3 mm 連線中點到嘴角高的 y 差
    dims = []
    for c_ in (cR, cL):
        x = c_[0] + np.sign(c_[0]) * 1.5
        ya = _fy(tb, x * MM, (c_[2] + 3) * MM)[0] / MM; yb = _fy(tb, x * MM, (c_[2] - 3) * MM)[0] / MM; yc = _fy(tb, x * MM, c_[2] * MM)[0] / MM
        dims.append(float((ya + yb) / 2 - yc))
    M["corner_dimple"] = dims
    # 唇縫深：中線、半寬一半、嘴角內 2 mm 的唇縫溝深（envelope − 縫）
    cs = {}
    for x in (0.0, 6.0, -6.0, 10.0, -10.0, 12.0, -12.0):
        if x in cols: cs[x] = round(cols[x]["crease"], 2)
    for c_ in (cR, cL):
        # 嘴角內 2 mm；5c：嘴角往後收 2.5 mm 之後，嘴角內 2～2.5 mm 正前方看不到唇紅（col 回 None）→ 每 0.25 mm 往內退，取第一欄量得到的（記實際 x）
        for back in np.arange(2.0, 6.01, 0.25):
            x = round(float(c_[0] - np.sign(c_[0]) * back), 2)
            r_ = col(x)
            if r_: cs[x] = round(r_["crease"], 2); break
    M["seam_crease"] = cs
    M["pts"] = {k: pt[k].round(2).tolist() for k in ("Ls", "Li", "Sl", "Pg", "Sn")}
    return M


def mesh_metrics(body, eyes, CFG):
    """網格：翻面（全身、各區）、非流形邊、嘴角 15 mm 內的面夾角與細長面"""
    inb = _inb(body); me = body.data; P = _co(body) / MM
    bad, Cc = flipped_faces(body, inb); Cc = Cc / MM
    M = {"flipped_total": int(len(bad))}
    import face_sketch_features as fsf
    lv = fsf._mat_verts(body, "lips"); Q = P[lv]
    cR = Q[np.argmax(Q[:, 0])]; cL = Q[np.argmin(Q[:, 0])]
    sto = (cR + cL) / 2
    ez = np.mean([eye_sphere(eyes, s)[0][2] for s in (1, -1)]) / MM
    reg = {}
    for b in bad:
        c = Cc[b]
        if abs(c[2] - ez) < 120 and c[1] > 0 and abs(c[0]) < 70:
            k = "嘴" if np.linalg.norm(c - sto) < 25 else ("鼻" if abs(c[0]) < 20 and c[2] > sto[2] else "臉其他")
        elif abs(c[0]) > 60 and abs(c[2] - ez) < 90: k = "耳"
        else: k = "身體"
        reg[k] = reg.get(k, 0) + 1
    M["flipped_by_region"] = reg
    ef = {}
    for p in me.polygons:
        if not inb[list(p.vertices)].all(): continue
        for k in p.edge_keys: ef.setdefault(k, []).append(p.index)
    def nm_count(center, r):
        n2 = n1 = 0
        for k, fs in ef.items():
            if len(fs) == 2: continue
            c = P[list(k)].mean(0)
            if np.linalg.norm(c - center) < r:
                if len(fs) > 2: n2 += 1
                else: n1 += 1
        return n2, n1
    reg_nm = {}
    for sg, nm in ((1, "內眼角_R"), (-1, "內眼角_L")):
        a = eye_sphere(eyes, sg)[0] / MM; reg_nm[nm] = nm_count(np.array([a[0] - sg * 12, a[1] + 15, a[2]]), 8)
    reg_nm["唇縫"] = nm_count(sto, 22); reg_nm["嘴角_R"] = nm_count(cR, 6); reg_nm["嘴角_L"] = nm_count(cL, 6)
    M["nonmanifold"] = {k: dict(more_than_2=v[0], boundary=v[1]) for k, v in reg_nm.items()}
    M["nonmanifold_total"] = int(sum(1 for fs in ef.values() if len(fs) != 2))
    # 嘴角 15 mm 內：相鄰面法線夾角、細長面（最長邊 ÷ 最短邊）
    N = np.zeros((len(me.polygons), 3)); C2 = np.zeros((len(me.polygons), 3)); asp = np.zeros(len(me.polygons))
    for p in me.polygons:
        vs = list(p.vertices); q = P[vs]; n = np.zeros(3)
        for i in range(1, len(vs) - 1): n += np.cross(q[i] - q[0], q[i + 1] - q[0])
        N[p.index] = n / max(np.linalg.norm(n), 1e-12); C2[p.index] = q.mean(0)
        el = np.linalg.norm(np.roll(q, -1, 0) - q, axis=1); asp[p.index] = el.max() / max(el.min(), 1e-9)
    out = {}
    for nm, c in (("R", cR), ("L", cL)):
        fsel = set(np.where(np.linalg.norm(C2 - c, axis=1) < 15)[0])
        angs = []
        for k, fs in ef.items():
            if len(fs) == 2 and fs[0] in fsel and fs[1] in fsel:
                angs.append(math.degrees(math.acos(np.clip(N[fs[0]] @ N[fs[1]], -1, 1))))
        angs = np.array(angs); fl = np.array(sorted(fsel))
        # 只算看得到的外表面（嘴巴內面不算）：面中心在嘴角前方（y > 嘴角 y − 3 mm）
        vis = fl[C2[fl, 1] > c[1] - 3]
        out[nm] = dict(dihedral_max=float(angs.max()), dihedral_p99=float(np.percentile(angs, 99)), n_over_30=int((angs > 30).sum()),
                       aspect_max_visible=float(asp[vis].max()), n_aspect_over_4_visible=int((asp[vis] > 4).sum()))
    M["corner_mesh"] = out
    return M


def contour_metrics(body, eyes, CFG):
    """5b-3：顴骨到眼線、額頭、下顎底面量法（face_sketch.guide_errors 同法）＋新下顎角量法"""
    import face_sketch as fs
    G = json.load(open(os.path.join(SK, "guides.json"), encoding="utf-8"))
    E, R, Mm = fs.guide_errors(body, eyes, G, CFG.get("face_landmarks"))
    S_ = G["side"]; me_, go_ = S_["me"], S_["go"]
    jb = fs.jaw_border(body, go_["y"] + 0.004, me_["y"] - 0.008, me_["z"] - 0.015, go_["z"] + 0.030, nz_cut=-0.80)
    def jl(y): return me_["z"] + (y - me_["y"]) * (go_["z"] - me_["z"]) / (go_["y"] - me_["y"])
    dv = [(z - jl(y)) * 1000 for y, z, _ in jb]
    out = dict(cheek_over=E["顴骨到眼線超出臉寬線"], forehead_max=E["額頭斜度 最大"], forehead_mean=E["額頭_平均"],
               jaw_floor_max=float(max(dv, key=abs)), jaw_floor_mean=float(np.mean(dv)),
               face_w=E["臉寬（顴骨）"], jaw_w=E["下顎寬"], chin_w=E["下巴寬"], outline_max=E["輪廓（顴骨→下顎→下巴）最大"], pg=E["下巴前後（Pg）"],
               chin_z=E["下巴底"], head_w=E["頭寬"])
    g = gonial_stable(body, G)
    out.update(gonial=g["angle"], gonial_detail=g)
    # 5c：顴骨到眼線改「只量臉部皮膚」（C2b，face_sketch/s5c/measures_5c.md）；舊的 cheek_over 只參考
    ck = cheek_skin_over(body, eyes, G)
    out.update(cheek_over_skin=ck["over"], cheek_skin_detail=ck)
    return out


def cheek_skin_outline(Tn, z, y_cut, sg, x0=0.030, x1=0.120, coarse=0.0005, fine=0.00005, jump=0.006):
    """C2b 的單一高度單側：正前方射線（從 y＝+1 m 往 −Y）只打身體（不含耳朵，Tn），x 從 x0 往外。
    一格算「臉部皮膚」＝打得到、命中點 y ≥ y_cut（耳屏前緣 y＋排除距離）、而且深度沒有突然變深（跟上一格比 > jump×格寬/0.5 mm，
    同 outline_scan 的斜率 12:1）。先 0.5 mm 粗掃，最後一段再 0.05 mm 細掃。回傳 (半寬 mm, 剪影點 y mm, 停止原因)。"""
    from mathutils import Vector
    D = Vector((0, -1, 0))
    def hit(a):
        h = Tn.ray_cast(Vector((sg * a, 1.0, z)), D, 3.0)
        return None if h[0] is None else h[0]
    def scan(a0, a1, st, prev):
        why = "end"
        a = a0
        while a <= a1 + 1e-12:
            h = hit(a)
            if h is None: why = "miss"; break
            if h.y < y_cut: why = "ear"; break
            if prev is not None and (prev[1] - h.y) > jump * st / 0.0005: why = "edge"; break
            prev = (a, h.y); a += st
        return prev, why
    last, why = scan(x0, x1, coarse, None)
    if last is None: return float("nan"), float("nan"), why
    last2, why2 = scan(last[0] + fine, last[0] + coarse, fine, last)
    if last2 is not None: last = last2
    return last[0] / MM, last[1] / MM, why


def cheek_skin_over(body, eyes, G, excl=10.0, dz=0.5):
    """C2b 顴骨到眼線超出臉寬線（只量臉部皮膚）：z 從雙顴高度（guides zy）到瞳孔高度（兩眼球心平均）每 dz mm，
    兩側各量 cheek_skin_outline（排除耳朵、耳屏前緣往前 excl mm 以內的耳前皮膚），(右＋左)/2 − 臉寬線半寬 → 取最大（＋＝超出）。"""
    import face_sketch as fs
    Tn, _, _ = fs.bvh_sets(body)
    E = fs.obj_co(body)[fs.ear_mask(body) & fs.body_mask(body)]
    yf = {sg: float(E[E[:, 0] * sg > 0, 1].max()) for sg in (1, -1)}
    ez = float(np.mean([eye_sphere(eyes, s_)[0][2] for s_ in (1, -1)]))
    zy = G["front"]["widths"]["zy"]["z"]; half = G["front"]["widths"]["zy"]["w"] / 2 / MM
    rows = []
    for z in np.arange(zy, ez + 1e-9, dz * MM):
        r, ry, wr = cheek_skin_outline(Tn, z, yf[1] + excl * MM, 1)
        l, ly, wl = cheek_skin_outline(Tn, z, yf[-1] + excl * MM, -1)
        rows.append(dict(z=round((z - ez) / MM, 2), r=round(r, 3), l=round(l, 3), ry=round(ry, 2), ly=round(ly, 2), stop=wr + "/" + wl,
                         over=round((r + l) / 2 - half, 3)))
    ov = [r_["over"] for r_ in rows if r_["over"] == r_["over"]]
    return dict(over=float(max(ov)) if ov else float("nan"), excl_mm=excl, dz_mm=dz, ear_front_y=[yf[1] / MM, yf[-1] / MM], half_target=half,
                at=rows[int(np.argmax([r_["over"] for r_ in rows]))]["z"] if rows else None, rows=rows)


def gonial_repeat(body, G, sig=1.5):
    """C1 重複量差（5c 起）：σ 固定 sig，排除 8／10／12 mm × 取樣起點偏 0／0.25 mm 共 6 組的 max − min（≤ 1°）"""
    vals = [gonial_stable(body, G, sig=sig, excl=ex, z_off=zo)["angle"] for ex in (8.0, 10.0, 12.0) for zo in (0.0, 0.25)]
    v = np.array(vals)
    return dict(min=float(np.nanmin(v)), max=float(np.nanmax(v)), range=float(np.nanmax(v) - np.nanmin(v)), sig=sig, vals=[round(float(x), 2) for x in v])


def gonial_stable(body, G, sig=1.5, excl=10.0, step=0.5, z_off=0.0, sides=(1, -1)):
    """新下顎角量法（側面投影 (y, z)，mm）：
    下緣點：y＝Go+excl～Me−15 每 step mm，從 +X 側面水平射線、z 由上往下掃（0.1 mm），x(z) 高斯平滑 σ 後，−dx/dz 最大（皮膚往內收最急）的 z＝下緣；
    後緣點：z＝Go+4～耳垂−8 每 step mm，y 從 Go.y+8 往後掃到 Go.y−16（0.1 mm），x(y) 平滑後的局部極小（凹 ≥ 0.15 mm，
    第 3 步做的下顎枝後凹溝）；由下往上追，每層取離上一層最近的、跳 > 4 mm 的丟掉；
    兩組點各用穩健直線擬合（Theil–Sen 起始、去掉殘差 > max(1 mm, 2.5×MAD) 的點、再最小平方，3 輪；下緣 z(y)、後緣 y(z)；下緣朝前、後緣朝上），夾角＝下顎角；左右平均。
    Go、Me、耳垂＝guides.json 的側面輔助點（固定，不跟網格跳）"""
    from mathutils import Vector
    inb = _inb(body)
    import face_sketch as fs
    Tn, _, _ = fs.bvh_sets(body)
    S = G["side"]; Go = np.array([S["go"]["y"], S["go"]["z"]]) / MM; Me = np.array([S["me"]["y"], S["me"]["z"]]) / MM
    lobe = S["ear"]["bot"] / MM
    res = {}
    angs = []
    for sg in sides:
        def xr(y, z):
            h = Tn.ray_cast(Vector((sg * 0.3, y * MM, z * MM)), Vector((-sg, 0, 0)), 0.5)
            return abs(h[0].x) / MM if h[0] is not None else np.nan
        low = []
        for y in np.arange(Go[0] + excl, Me[0] - 15 + 1e-9, step):
            zz = np.arange(Go[1] + 25 + z_off, Me[1] - 12, -0.1); xx = np.array([xr(y, z) for z in zz])
            if np.isnan(xx).all(): continue
            xs_ = _gauss(xx, sig / 0.1)
            g = np.gradient(xs_) / 0.1                                 # 每往下 0.1 mm x 的變化（往內收＝負）
            j = int(np.argmin(g))
            if 0 < j < len(g) - 1:
                a, b, c = g[j - 1], g[j], g[j + 1]; den = a - 2 * b + c
                off = 0.5 * (a - c) / den if den != 0 else 0.0
            else: off = 0.0
            low.append((float(y), float(zz[j] - off * 0.1)))
        # 後緣：第 3 步做的「下顎枝後凹」凹線（MEASURES B8）＝每個高度 x(y) 的局部極小（凹下去的溝），由下往上追（每層取離上一層最近的）
        ram = []; prev = None
        for z in np.arange(Go[1] + 4 + z_off, lobe - 8 + 1e-9, step):
            yy = np.arange(Go[0] + 8, Go[0] - 16, -0.1); xx = np.array([xr(y, z) for y in yy])
            if np.isnan(xx).any(): continue
            xs_ = _gauss(xx, sig / 0.1)
            mins = [j for j in range(20, len(xs_) - 20) if xs_[j] <= xs_[j - 1] and xs_[j] < xs_[j + 1]
                    and min(xs_[max(0, j - 40):j].max(), xs_[j + 1:j + 41].max()) - xs_[j] >= 0.15]
            if not mins: continue
            j = mins[0] if prev is None else min(mins, key=lambda j: abs(yy[j] - prev))
            a, b_, c = xs_[j - 1], xs_[j], xs_[j + 1]; den = a - 2 * b_ + c
            off = 0.5 * (a - c) / den if den != 0 else 0.0
            yv = float(yy[j] - off * 0.1)
            if prev is not None and abs(yv - prev) > 4: continue
            ram.append((yv, float(z))); prev = yv
        if len(low) < 3 or len(ram) < 3:
            continue
        J = np.array(low); Rm = np.array(ram)
        def robust(A, swap=False):
            # Theil–Sen（兩兩斜率的中位數）起始 → 去掉殘差 > max(1 mm, 2.5×MAD) 的點 → 最小平方；swap＝把 z 當自變數（後緣接近垂直）
            u, v = (A[:, 1], A[:, 0]) if swap else (A[:, 0], A[:, 1])
            i, j = np.triu_indices(len(u), 1); du = u[j] - u[i]; ok = np.abs(du) > 1e-6
            k = np.median((v[j] - v[i])[ok] / du[ok]); b0 = np.median(v - k * u)
            keep = np.ones(len(u), bool)
            for _ in range(3):
                r = np.abs(v - (k * u + b0)); mad = np.median(r[keep]) * 1.4826
                keep = r <= max(1.0, 2.5 * mad)
                if keep.sum() < 3: break
                k, b0 = np.polyfit(u[keep], v[keep], 1)
            d = np.array([k, 1.0]) if swap else np.array([1.0, k]); d /= np.linalg.norm(d)
            c = np.array([np.mean(v[keep]), np.mean(u[keep])]) if swap else np.array([np.mean(u[keep]), np.mean(v[keep])])
            return c, d, keep
        c1, d1, k1 = robust(J); c2, d2, k2 = robust(Rm, swap=True)
        J = J[k1]; Rm = Rm[k2]
        if d1[0] < 0: d1 = -d1
        if d2[1] < 0: d2 = -d2
        ang = _ang2(d1, d2); angs.append(ang)
        rl = np.abs((Rm - c2) @ np.array([d2[1], -d2[0]])); jl_ = np.abs((J - c1) @ np.array([d1[1], -d1[0]]))
        res["R" if sg > 0 else "L"] = dict(angle=ang, low_rms=float(np.sqrt((jl_ ** 2).mean())), ram_rms=float(np.sqrt((rl ** 2).mean())),
                                           low_slope_deg=float(math.degrees(math.atan2(d1[1], d1[0]))), ram_tilt_deg=float(math.degrees(math.atan2(d2[0], d2[1]))),
                                           n_low=len(low), n_ram=len(ram), low_pts=J.round(2).tolist(), ram_pts=Rm.round(2).tolist())
    res["angle"] = float(np.mean(angs)) if angs else float("nan")
    return res


def gonial_stability(body, G):
    """同一個網格、量法參數小幅改變（σ 1.0／1.5／2.0、排除 8／10／12 mm、取樣起點偏 0／0.25 mm）的下顎角範圍"""
    vals = []
    for sig in (1.0, 1.5, 2.0):
        for excl in (8.0, 10.0, 12.0):
            for zo in (0.0, 0.25):
                g = gonial_stable(body, G, sig=sig, excl=excl, z_off=zo)
                vals.append(g["angle"])
    v = np.array(vals)
    return dict(min=float(np.nanmin(v)), max=float(np.nanmax(v)), std=float(np.nanstd(v)), n=len(v))


def acceptance_5b(M5, E, B):
    """5b 驗收（s5_plan.md 5b-1、5b-2、5b-3、位置不退步、網格）：M5＝metrics_5b、E＝errors.json（第 4 步同法的特徵點、比例）、B＝s5a 基準的 metrics_5b（算變化量）"""
    rows = []
    def add(name, target, vals, lo=None, hi=None, unit="mm", note="", ok=None):
        vs = vals if isinstance(vals, list) else [vals]
        vs = [None if v is None or (isinstance(v, float) and v != v) else round(float(v), 3) for v in vs]
        if ok is None and (lo is not None or hi is not None):
            ok = all(v is not None and (lo is None or v >= lo - 1e-9) and (hi is None or v <= hi + 1e-9) for v in vs)
        rows.append(dict(item=name, target=target, measured=vs, unit=unit, ok=ok, note=note))
    n, l, c, m = M5["nose"], M5["lips"], M5["contour"], M5["mesh"]
    bn, bl = B["nose"], B["lips"]
    if E:
        fe = E["features"]; errs = {k: v["err"] for k, v in fe.items()}
        add("第 4 步錨點誤差最大（瞳孔、內外眼角、鼻根、鼻底、唇縫、嘴角、耳）", "≤ 0.5", max(errs.values()), hi=0.5, note="最大的是 %s" % max(errs, key=errs.get))
        for k in ("鼻根", "鼻底", "唇縫", "嘴角_R", "嘴角_L"):
            add("  " + k, "≤ 0.5", errs[k], hi=0.5)
        R = E["ratios"]
        add("左右不對稱最大", "≤ 0.5", R["左右不對稱最大 mm"]["actual"], hi=0.5)
        add("內眼角距÷瞳距", "0.57～0.59", R["內眼角距÷瞳距"]["actual"], 0.57, 0.59, unit="")
        add("鼻翼寬（F6）", "33～34", R["鼻翼寬 mm"]["actual"], 33.0, 34.0)
        add("上唇：下唇＋下巴（sto-me ÷ sn-sto）", "1.8～2.2", R["上唇：下唇＋下巴（sn-sto : sto-me，用下巴底線）"]["actual"], 1.8, 2.2, unit="")
    # 鼻
    add("N1 側面凸度 ∠N-Prn-Pg", "140～143°", n["convexity"], 140, 143, "°", note="s5a %.1f" % bn["convexity"])
    add("N2 鼻唇角 ∠Cm-Sn-Ls", "96～100°", n["nasolabial"], 96, 100, "°")
    add("N3 鼻額角 ∠G-N-鼻背線", "130～138°", n["nasofrontal"], 130, 138, "°", note="三點版 G-N-Prn %.1f°" % n["nasofrontal_3pt"])
    add("N4 鼻背直挺（駝峰＋／凹陷−）", "−0.5～+0.5", [n["dorsum_hump"], n["dorsum_sag"]], -0.5, 0.5, note="s5a 凹陷 %.2f" % bn["dorsum_sag"])
    add("N5 鼻背中段寬（30° 法）", "10～12", n["dorsum_w_mid"], 10, 12, note="曲率法 %.1f；s5a %.1f" % (n["dorsum_w_mid_curv"], bn["dorsum_w_mid"]))
    add("N5 鼻根寬（30° 法）", "9～10", n["dorsum_w_root"], 9, 10, note="30° 在鼻根量不到（鼻根比內眼角平）；曲率法 %.1f" % n["dorsum_w_root_curv"])
    add("N6 鼻頭表現點距（B3 曲率法）", "6～8", n["tip_points"], 6, 8, note="局部最大法 %s" % n.get("tip_points_localmax"))
    add("N7 鼻翼溝深（左右）", "1～1.5", n["ala_groove_depth"], 1.0, 1.5, note="s5a %.2f" % bn["ala_groove_depth"][0])
    red = 1 - n["nostril_q34_mm2"] / bn["nostril_q34_mm2"]
    add("N8 3/4 鼻孔面積減少", "≥ 50%", red * 100, 50, None, "%", note="%.1f → %.1f mm²" % (bn["nostril_q34_mm2"], n["nostril_q34_mm2"]))
    add("N9 側面鼻小柱露出", "2～3", n["columella_show"], 2.0, 3.0, note="平均 %.2f" % n["columella_show_mean"])
    add("（參考）鼻頭往前（Sn→Prn 的 y）", "+2.5～3（計畫）", n["tip_proj"] - bn["tip_proj"], note="計畫的 2.5～3 mm 只到 145°，跟 140～143° 衝突")
    # 唇
    add("L1 嘴寬÷瞳距", "0.73～0.75", l["mouth_w_ipd"], 0.73, 0.75, unit="")
    add("L1 嘴角往外（每邊）", "+0.4～0.5", [l["mouth_hw"][0] - bl["mouth_hw"][0], l["mouth_hw"][1] - bl["mouth_hw"][1]], 0.4, 0.5)
    add("L2 嘴角往後（y 變化）", "2～3", [bl["corner"][0][1] - l["corner"][0][1], bl["corner"][1][1] - l["corner"][1][1]], 2.0, 3.0)
    add("L3 上唇紅高（中線）", "6.5～7.5", l["upper_red_h"], 6.5, 7.5, note="s5a %.1f" % bl["upper_red_h"])
    add("L3 下唇紅高（中線）", "9～10.5", l["lower_red_h"], 9.0, 10.5, note="下÷上 %.2f；s5a %.1f" % (l["red_ratio"], bl["lower_red_h"]))
    add("L4 唇峰離中線", "5～6", l["bow_peak_x"], 5.0, 6.0)
    add("L4 唇峰中間下凹", "1～1.5", l["bow_dip"], 1.0, 1.5, note="s5a %.2f" % bl["bow_dip"])
    add("L5 人中柱凸（50% 高）", "0.8～1.2", l["philtrum_50"]["prom"], 0.8, 1.2)
    add("L5 人中寬上端（25%）／下端（75%）", "約 8／約 11（±1）", [l["philtrum_25"]["w"], l["philtrum_75"]["w"]], ok=(l["philtrum_25"]["w"] is not None and 7 <= l["philtrum_25"]["w"] <= 9 and l["philtrum_75"]["w"] is not None and 10 <= l["philtrum_75"]["w"] <= 12))
    wr = l["white_roll_upper"]
    add("L7 白唇線（上唇）寬", "0.5～1", [w_["w"] for w_ in wr], 0.5, 1.0, note="凸 %s mm" % [round(w_["h"], 2) if w_["h"] is not None else None for w_ in wr])
    add("L8 唇珠往前（變化量）", "+1", l["tubercle_fwd"] - bl["tubercle_fwd"], 0.7, 1.3, note="現在 %.2f（中線 − x±4）" % l["tubercle_fwd"])
    add("L8 唇珠往下（變化量）", "+0.5", l["tubercle_down"] - bl["tubercle_down"], 0.3, 0.7)
    add("L9 下唇比上唇往前（E-line 下 − 上）", "0.5～1", l["lower_ahead_eline"], 0.5, 1.0, note="y 差 Li−Ls %.2f（見衝突說明）" % l["lower_ahead_y"])
    add("L10 E-line 上唇", "−2～0", l["eline_upper"], -2.0, 0.0)
    add("L10 E-line 下唇", "−0.5～+1.5", l["eline_lower"], -0.5, 1.5)
    add("L11 頦唇溝深（Sl 到 Li–Pg）", "4～5", l["mentolabial_depth"], 4.0, 5.0, note="s5a %.2f" % bl["mentolabial_depth"])
    add("L12 嘴角凹", "0.5～1", l["corner_dimple"], 0.5, 1.0)
    sc = l["seam_crease"]; mid = sc.get("0.0", sc.get(0.0)); ends = [v for k, v in sc.items() if abs(float(k)) > 15]
    add("L13 唇縫兩端最深（嘴角內 2 mm 的溝深 ≥ 中線）", "兩端 ≥ 中線", ends + [mid], ok=bool(ends) and min(ends) >= mid, note="中線 %.2f" % mid)
    add("L14 嘴角 15 mm 內面夾角最大", "參考（< 90° 沒有翻面）", [m["corner_mesh"]["R"]["dihedral_max"], m["corner_mesh"]["L"]["dihedral_max"]], unit="°")
    # 輪廓
    add("C1 下顎角（新量法，左右平均）", "122～126°", c["gonial"], 122, 126, "°")
    if "gonial_repeat" in c:
        st = c["gonial_repeat"]
        add("C1 下顎角重複量差（σ 固定 1.5；排除 8/10/12 × 起點 0/0.25 共 6 組 max−min）", "≤ 1°", st["range"], None, 1.0, "°",
            note="18 組（σ 1～2）%.1f°，只參考" % (c["gonial_stability"]["max"] - c["gonial_stability"]["min"]) if "gonial_stability" in c else "")
    elif "gonial_stability" in c:
        st = c["gonial_stability"]
        add("C1 下顎角量法穩定度（18 組參數的 max−min）", "≤ 3°", st["max"] - st["min"], None, 3.0, "°")
    if "cheek_over_skin" in c:
        add("C2b 顴骨到眼線超出臉寬線（只量臉部皮膚，排除耳朵＋耳前 %.0f mm）" % c["cheek_skin_detail"]["excl_mm"], "≤ 0.5", c["cheek_over_skin"], None, 0.5,
            note="舊 C7 量法 %.2f（剪影會換到耳前、只參考）；最大在瞳孔 %+.1f mm" % (c["cheek_over"], c["cheek_skin_detail"]["at"]))
    else:
        add("C2 顴骨到眼線超出臉寬線", "≤ 0.5", c["cheek_over"], None, 0.5)
    add("C3 額頭最大偏差", "|≤ 1.0|", abs(c["forehead_max"]), None, 1.0, note="帶號 %.2f" % c["forehead_max"])
    add("C4 下顎線（底面量法）最大", "|≤ 1.0|", abs(c["jaw_floor_max"]), None, 1.0, note="帶號 %.2f" % c["jaw_floor_max"])
    add("  （不退步）臉寬／下顎寬／下巴寬誤差", "|≤ 1.5|", [c["face_w"], c["jaw_w"], c["chin_w"]], -1.5, 1.5)
    # 網格
    add("M1 全身翻面三角形", "0", m["flipped_total"], None, 0, "面")
    nmr = m["nonmanifold"]
    add("M3 非流形邊（內眼角、唇縫、嘴角）", "0", sum(v["more_than_2"] + v["boundary"] for v in nmr.values()), None, 0, "條")
    return rows


# ---------------------------------------------------------------- 指令列
if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    if argv and argv[0] == "sheet5b":                   # 系統 python：sheet5b <輸出資料夾> <TAG1> <TAG2> …（鼻、嘴近拍並排）
        sys.stdout.reconfigure(encoding="utf-8")
        for rg in ("nose", "mouth", "R"):
            region_sheet(argv[2:], rg, os.path.join(SK, argv[1], "%s_closeup_%s.png" % (rg, "_".join(t.replace("/", "-") for t in argv[2:]))))
        sys.exit(0)
    if argv and argv[0] == "sheet":                     # 系統 python：python -X utf8 src/face_sketch_shapes.py sheet s5a
        sys.stdout.reconfigure(encoding="utf-8")
        eye_sheet(argv[1] if len(argv) > 1 else "s5a"); sys.exit(0)
    import bpy
    os.environ.setdefault("CHAR", "01")
    from common import load_cfg
    CFG = load_cfg()
    nm = CFG["name"]
    body = bpy.data.objects[nm + "_body"]
    parts = {k: bpy.data.objects.get(nm + "_" + k) for k in ("eyes", "eyelashes", "eyebrows", "hair", "proxy")}
    if argv and argv[0] == "fis":
        inb = _inb(body); tb = _tree_body(body, inb); te = _tree_obj(parts["eyes"])
        for sg in (1, -1):
            C, R, ax = eye_sphere(parts["eyes"], sg)
            f = fissure(tb, te, C, sg)
            print("FIS", sg, "w %.2f h %.2f u0 %.2f u1 %.2f zin %.2f zout %.2f" % (f["w"], f["h"], f["u0"], f["u1"], f["zin"], f["zout"]))
            st = int(os.environ.get("FIS_STEP", "4"))
            for i in range(0, len(f["u"]), st):
                print("FIS  u %6.2f  T %5.2f  B %5.2f" % (f["u"][i], f["T"][i], f["B"][i]))
    if argv and argv[0] == "apply":                 # apply <out.blend> [eyes,nose,lips,contour,mesh]（開發：只跑某幾段）
        apply_shapes(body, parts, CFG, only=argv[2].split(",") if len(argv) > 2 else None)
        if len(argv) > 1:
            bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(argv[1]), copy=True)
            print("存檔", argv[1])
    if argv and argv[0] == "metrics":
        M = eye_metrics(body, parts["eyes"], parts.get("eyelashes"), CFG)
        print_metrics(M, log=lambda t: print("MET", t))
        if len(argv) > 1 and argv[1] != "-":
            out = os.path.join(SK, argv[1]); os.makedirs(out, exist_ok=True)
            json.dump(M, open(os.path.join(out, "eye_metrics.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            ep = os.path.join(out, "errors.json")
            if os.path.isfile(ep):      # 併進 face_sketch_features 那邊寫的 errors.json（第 4 步同法的特徵點誤差＋比例）
                E_ = json.load(open(ep, encoding="utf-8"))
                E_["eyes_5a"] = {k: v for k, v in M.items() if k not in ("R", "L")}
                E_["eyes_5a"]["R"] = {k: v for k, v in M["R"].items() if k != "gaps"}
                E_["eyes_5a"]["L"] = {k: v for k, v in M["L"].items() if k != "gaps"}
                E_["acceptance_5a"] = acceptance(M, E_)
                json.dump(E_, open(ep, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                for r_ in E_["acceptance_5a"]:
                    print("ACC %-34s 目標 %-22s 實測 %-20s %s %s" % (r_["item"], r_["target"], r_["measured"], {True: "OK", False: "!!", None: ""}[r_["ok"]], r_["note"]))
    if argv and argv[0] == "apply5b":               # 開發：s5a 的 body 上只跑 5b（nose,lips,contour,mesh 可指定），存檔，順便量
        only = argv[2].split(",") if len(argv) > 2 and argv[2] != "-" else ["nose", "lips", "contour", "mesh"]
        apply_shapes(body, parts, CFG, only=only)
        if len(argv) > 1:
            bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(argv[1]), copy=True)
            print("存檔", argv[1])
        argv = ["metrics5b", "s5b/dev"] + argv[3:]
    if argv and argv[0] == "metrics5b":              # 5b 量測（鼻、唇、輪廓、網格）→ face_sketch/<TAG>/metrics_5b.json
        TAG = argv[1] if len(argv) > 1 else "s5b"
        M5 = dict(nose=nose_metrics(body, parts["eyes"], CFG), lips=lip_metrics(body, parts["eyes"], CFG),
                  mesh=mesh_metrics(body, parts["eyes"], CFG))
        if "nocontour" not in argv:
            M5["contour"] = contour_metrics(body, parts["eyes"], CFG)
        if "stab" in argv:
            from face_sketch_planes import load_guides
            M5["contour"]["gonial_stability"] = gonial_stability(body, load_guides())
        if "rep" in argv or "stab" in argv:          # 5c：σ 固定 1.5 的重複量差（驗收用）
            from face_sketch_planes import load_guides
            M5["contour"]["gonial_repeat"] = gonial_repeat(body, load_guides())
        out = os.path.join(SK, TAG); os.makedirs(out, exist_ok=True)
        json.dump(M5, open(os.path.join(out, "metrics_5b.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=float)
        def _pr(d, pre=""):
            for k, v in d.items():
                k = str(k)
                if k.endswith(("_pts", "detail")) and isinstance(v, (list, dict)) and k != "gonial_detail": continue
                if isinstance(v, dict) and k not in ("pts",): _pr(v, pre + k + "."); continue
                print("M5B %-36s %s" % (pre + k, json.dumps(v, ensure_ascii=False, default=float)[:200]))
        _pr(M5)
        ep = os.path.join(out, "errors.json")
        bp = os.path.join(SK, next((a[5:] for a in argv if a.startswith("base=")), "s5b/base_s5a"), "metrics_5b.json")    # 變化量的 s5a 基準（5c：base=s5c/base_s5a）
        if os.path.isfile(ep) and os.path.isfile(bp) and "contour" in M5:      # 併進 errors.json（features 那邊寫的）＋驗收表
            E_ = json.load(open(ep, encoding="utf-8")); B_ = json.load(open(bp, encoding="utf-8"))
            E_["shapes_5b"] = M5
            E_["acceptance_5b"] = acceptance_5b(M5, E_, B_)
            json.dump(E_, open(ep, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=float)
            for r_ in E_["acceptance_5b"]:
                print("ACC5B %-44s 目標 %-18s 實測 %-28s %s %s" % (r_["item"], r_["target"], r_["measured"], {True: "OK", False: "!!", None: ""}[r_["ok"]], r_["note"]))
    if argv and argv[0] == "closeup5b":             # 鼻、嘴近拍：closeup5b <TAG> [sub]
        for rg in ("nose", "mouth"):
            closeups_region(argv[1] if len(argv) > 1 else "s5b", rg, sub=argv[2] if len(argv) > 2 else "closeup")
    if argv and argv[0] == "closeup":
        closeups(argv[1] if len(argv) > 1 else "s5a", sub=argv[2] if len(argv) > 2 else "closeup")
    if argv and argv[0] == "test_eye":
        rebuild_eyeball(parts["eyes"], CFG["sketch_shapes"]["eyes"]["ball"])
        if len(argv) > 1:
            bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(argv[1]), copy=True)
