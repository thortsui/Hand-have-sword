# 打草稿第 3 步：大面（像素描的頭部塊面：Loomis／Asaro 頭）
#   apply_planes(basemesh, parts, CFG)    build_body 用（接在 face_sketch.apply_lattice 之後）：照 CFG["sketch_planes"] 做位移場，寫回網格
#   measure_angles(basemesh, G, m)        頸頦角、下顎角（face_sketch_eval 用）
#   plane_lines(basemesh, CFG, G)         大面的分界線（3D 折線，貼在皮膚上；評估圖用）
# 開發：blender -b src/work/01-hero_s2body.blend --python src/face_sketch_planes.py --python src/face_sketch_eval.py -- s3 planes
#       （第一個腳本把位移場套在已經做完第 2 步的身體上，第二個腳本拍圖量誤差；最後要用 run_all 重建一次）
#
# 作法（全部是「區域控制」，參數在 cfg_01.py 的 sketch_planes，可以重跑）：
#   1. 下巴下緣：下半臉往內收成錐形（照正面輪廓輔助線，逐高度算收的比例）＋下顎下緣切面：
#      下巴底 → 下顎角 → 下顎枝（往耳垂下方）這條邊以下、脖子前面的皮膚，移到「下顎底面」或「脖子前面」（取近的那個），
#      做出下顎下緣的轉折和頸頦角（下巴底面跟脖子前面的夾角）。
#   2. 大面：每個面一個橢球區域（核心 100%、外圈平滑衰減），
#      flatten＝往這區的平均平面壓（做出平面和轉折）、offset＝沿法線推進／推出（眉骨隆起、太陽穴凹、臉頰凹）。
#   3. 位移場合起來之後，用網格拉普拉斯平滑一次（共軛梯度解 (W＋λL)d＝W·目標），
#      五官（眼、鼻、嘴、耳）遮罩內的頂點固定不動（位移 0，等於整塊不動）、遮罩邊緣漸進；脖子下段、後腦固定。
# 座標：Blender 世界座標（+X 角色右、+Y 臉朝前、+Z 上、公尺）。設定檔裡用「相對座標 mm」：
#   X＝x、Y＝y − 瞳孔前緣 y、Z＝z − 瞳孔 z（guides.json 的 anchor）。
import os, sys, json, math
import numpy as np

SRC = os.path.dirname(os.path.abspath(__file__))
CHARS = os.path.dirname(SRC)
SK = os.path.join(CHARS, os.environ.get("SKETCH_DIR") or "face_sketch")  # 主角新臉：SKETCH_DIR=face_sketch/hero_new
if SRC not in sys.path:
    sys.path.insert(0, SRC)


def _ss(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def load_guides():
    return json.load(open(os.path.join(SK, "guides.json"), encoding="utf-8"))


class Frame:
    """相對座標（mm）↔ 世界座標（m）"""
    def __init__(self, G):
        a = G["anchor"]
        self.ez, self.py = a["pupil_z"], a["pupil_y"]

    def rel(self, P):
        P = np.asarray(P, float)
        return np.stack([P[..., 0] * 1000, (P[..., 1] - self.py) * 1000, (P[..., 2] - self.ez) * 1000], -1)

    def world(self, R):
        R = np.asarray(R, float)
        return np.stack([R[..., 0] / 1000, R[..., 1] / 1000 + self.py, R[..., 2] / 1000 + self.ez], -1)


# ---------------- 網格工具 ----------------
def mesh_arrays(o):
    me = o.data
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co)
    ed = np.empty(len(me.edges) * 2, np.int64); me.edges.foreach_get("vertices", ed)
    return co.reshape(-1, 3), ed.reshape(-1, 2)


def vnormals(P, o):
    """用目前座標 P 算頂點法線（面積加權）"""
    me = o.data
    nl = np.empty(len(me.polygons), np.int64); me.polygons.foreach_get("loop_total", nl)
    vi = np.empty(len(me.loops), np.int64); me.loops.foreach_get("vertex_index", vi)
    st = np.empty(len(me.polygons), np.int64); me.polygons.foreach_get("loop_start", st)
    N = np.zeros_like(P)
    # 扇形三角化
    for k in range(3, int(nl.max()) + 1):
        sel = np.where(nl >= k)[0]
        a = vi[st[sel]]; b = vi[st[sel] + k - 2]; c = vi[st[sel] + k - 1]
        fn = np.cross(P[b] - P[a], P[c] - P[a])
        for idx in (a, b, c):
            np.add.at(N, idx, fn)
    L = np.linalg.norm(N, axis=1, keepdims=True); L[L == 0] = 1
    return N / L


def ell_w(R, c, r, core=0.55):
    """橢球衰減權重：正規化距離 < core 為 1，到 1 平滑到 0"""
    d = np.sqrt((((R - np.asarray(c, float)) / np.asarray(r, float)) ** 2).sum(-1))
    return 1.0 - _ss((d - core) / (1.0 - core))


def cg_solve(n, edges, W, lam, B, iters=600, tol=1e-9):
    """解 (diag(W) + lam·L) X = B（L＝圖拉普拉斯），B 為 (n,3)；Jacobi 前處理共軛梯度"""
    a, b = edges[:, 0], edges[:, 1]
    deg = np.bincount(a, minlength=n) + np.bincount(b, minlength=n)
    lamv = lam if np.ndim(lam) else np.full(n, float(lam))

    def A(X):
        AX = np.zeros_like(X)
        np.add.at(AX, a, X[b]); np.add.at(AX, b, X[a])
        return W[:, None] * X + lamv[:, None] * (deg[:, None] * X - AX)
    Dg = (W + lamv * deg)[:, None]
    X = B / Dg
    Rr = B - A(X); Z = Rr / Dg; Pp = Z.copy(); rz = (Rr * Z).sum(0)
    b0 = np.linalg.norm(B) + 1e-12
    for it in range(iters):
        AP = A(Pp); al = rz / ((Pp * AP).sum(0) + 1e-30)
        X += Pp * al; Rr -= AP * al
        if np.linalg.norm(Rr) / b0 < tol:
            break
        Z = Rr / Dg; rz2 = (Rr * Z).sum(0); Pp = Z + Pp * (rz2 / (rz + 1e-30)); rz = rz2
    return X, it


# ---------------- 下巴下緣、頸頦角 ----------------
def front_contour_fn(G):
    pts = G["front"].get("contour_full") or G["front"]["contour"]          # [(z, 半寬)]，由上（顴骨）到下（下巴底）；contour_full＝校準 2a 加中間點

    def f(z):
        z = np.asarray(z, float)
        zs = np.array([p[0] for p in pts][::-1]); ws = np.array([p[1] for p in pts][::-1])
        return np.interp(z, zs, ws)
    return f


class Jaw:
    """下顎下緣的目標形狀（世界座標，公尺）"""
    def __init__(self, G, J, neck_prof):
        S = G["side"]
        self.me_y, self.me_z = S["me"]["y"], S["me"]["z"]
        self.go_y, self.go_z = S["go"]["y"], S["go"]["z"]
        self.cd_y, self.cd_z = S["cond"]["y"], S["cond"]["z"]
        self.slope = (self.go_z - self.me_z) / (self.me_y - self.go_y)         # 下顎線：往後每 1 m 升高多少
        self.rslope = (self.cd_z - self.go_z) / max(1e-6, self.go_y - self.cd_y)  # 下顎枝後緣（很陡）
        self.cw = front_contour_fn(G)
        self.chin_z = G["front"]["widths"]["chin"]["z"]; self.chin_hw = G["front"]["widths"]["chin"]["w"] / 2
        self.sub_len = J["sub_len"] / 1000; self.sub_rise = J["sub_rise"] / 1000
        self.c_y = self.me_y - self.sub_len; self.c_z = self.me_z + self.sub_rise
        self.lean = math.tan(math.radians(J["neck_lean"]))
        self.p = J["floor_pow"]
        self.tip_y = J["tip_y"]                   # 下巴底最前緣（世界 y），由量測給
        self.ramus_top = G["anchor"]["pupil_z"] + J["ramus_top"] / 1000
        self.go_hw = float(self.cw(self.go_z)) + J.get("go_hw_add", 0) / 1000
        # 下巴寬那個高度對應的 y（下顎線上）
        self.y_cw = self.me_y - (self.chin_z - self.me_z) / self.slope
        self.neck_prof = neck_prof                 # (x 陣列, 相對中線往後的量)

    def z_b(self, y):
        y = np.asarray(y, float)
        zf = self.me_z + (self.me_y - np.minimum(y, self.me_y)) * self.slope
        zr = self.go_z + (self.go_y - y) * self.rslope
        z = np.where(y >= self.go_y, zf, np.minimum(zr, self.ramus_top))
        return z

    def b(self, y):
        """俯視的下顎 U 形半寬"""
        y = np.asarray(y, float)
        bb = self.cw(self.z_b(np.maximum(y, self.go_y)))
        bb = np.where(y < self.go_y, self.go_hw, bb)
        cap = y > self.y_cw
        t = np.clip((y - self.y_cw) / max(1e-4, self.tip_y - self.y_cw), 0, 1)
        bb = np.where(cap, self.chin_hw * np.sqrt(np.clip(1 - t ** 4, 0, 1)), bb)
        return bb

    def z_sub(self, y):
        y = np.asarray(y, float)
        t = np.clip((self.me_y - y) / self.sub_len, 0, 1)
        return self.me_z + self.sub_rise * t

    def floor(self, x, y):
        x = np.abs(np.asarray(x, float))
        bb = np.maximum(self.b(y), 1e-4)
        t = np.clip(x / bb, 0, 1)
        zb = self.z_b(y); zs = np.minimum(self.z_sub(y), zb)
        return zs + (zb - zs) * t ** self.p

    def neck_y(self, x, z):
        """脖子前面（世界 y）：中線從頸頦點往下、往後傾；左右照目前脖子的橫切面形狀往後"""
        z = np.asarray(z, float)
        y0 = self.c_y - np.maximum(self.c_z - z, 0) * self.lean
        xs, off = self.neck_prof
        return y0 - np.interp(np.abs(x), xs, off)


def neck_profile(T, z_ref, y_hint):
    """目前脖子的橫切面：z_ref 高度、從正前方打射線，每個 x 的最前 y；回傳相對中線往後的量"""
    from mathutils import Vector
    xs = np.arange(0.0, 0.0605, 0.0025); ys = []
    for x in xs:
        h = T.ray_cast(Vector((x, y_hint + 0.3, z_ref)), Vector((0, -1, 0)), 1.0)
        ys.append(h[0].y if h[0] is not None else np.nan)
    ys = np.array(ys)
    ok = ~np.isnan(ys)
    ys = np.interp(xs, xs[ok], ys[ok])
    return xs, ys[0] - ys


# ---------------- 主程式 ----------------
def apply_planes(basemesh, parts, cfg, verbose=True):
    import face_sketch as fs
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    SP = cfg["sketch_planes"]
    G = load_guides(); Fr = Frame(G)
    P0, ED = mesh_arrays(basemesh)
    n = len(P0)
    BM = fs.body_mask(basemesh); EM = fs.ear_mask(basemesh)
    N0 = vnormals(P0, basemesh)
    R0 = Fr.rel(P0)
    me_z = G["side"]["me"]["z"]
    head = BM & (P0[:, 2] > me_z - 0.065)
    Tn, _, _ = fs.bvh_sets(basemesh)
    # ---- 五官遮罩（1＝固定不動）----
    prot = np.zeros(n)
    for k, e in SP["protect"].items():
        for sg in ((1, -1) if e.get("sym") else (1,)):
            c = list(e["c"]); c[0] *= sg
            prot = np.maximum(prot, ell_w(R0, c, e["r"], e.get("core", 0.75)))
    prot[EM] = 1.0
    # 耳朵附近漸進（耳根不撕開、不摺）：離耳朵 ear_fade mm 內從 1 漸到 0
    from mathutils.kdtree import KDTree as _KD
    ev = np.where(EM)[0]
    if len(ev):
        kd_e = _KD(len(ev))
        for i, j in enumerate(ev):
            kd_e.insert(Vector(P0[j]), i)
        kd_e.balance()
        ef = SP.get("ear_fade", 12.0) / 1000
        for i in np.where(head & ~EM)[0]:
            d_ = kd_e.find(Vector(P0[i]))[2]
            if d_ < ef:
                prot[i] = max(prot[i], 1 - _ss(np.array(d_ / ef)))
    # 眼球附近（眼皮）一律保護
    D = np.zeros((n, 3)); Wt = np.ones(n); log = []
    # ===== 1. 下顎下緣切面＋頸頦角 =====
    J = SP["jaw"]
    xs_n, off_n = neck_profile(Tn, me_z - 0.025, G["side"]["me"]["y"])
    from face_sketch import prof
    J = dict(J); J["tip_y"] = prof(Tn, me_z + 0.0015, "front") - J.get("tip_back", 0) / 1000   # 下巴底最前緣
    jw = Jaw(G, J, (xs_n, off_n))
    P1 = P0
    x, y, z = P1[:, 0], P1[:, 1], P1[:, 2]
    F = jw.floor(x, y)
    ny = jw.neck_y(x, z)
    reg = head & ~EM & (y > ny) & (z < F) & (z > me_z - 0.050) & (y > jw.go_y - J["ramus_depth"] / 1000)
    # 兩個候選：往上到底面 A、往後到脖子前面 B；跑進脖子裡（A）或跑到底面上方（B）的改成轉角點；back_bias＞1＝偏好往上（讓頸頦點有頂點）
    nyA = jw.neck_y(x, F)
    Ay = np.maximum(y, nyA); Az = F.copy()
    By = ny.copy(); Bz = np.minimum(z, jw.floor(x, ny))
    dA = np.hypot(Ay - y, Az - z); dB = np.hypot(By - y, Bz - z)
    use_up = dA <= dB * J["back_bias"]
    T2 = P1.copy()
    T2[:, 1] = np.where(use_up, Ay, By); T2[:, 2] = np.where(use_up, Az, Bz)
    T2[~reg] = P1[~reg]
    kr = np.where(y < jw.go_y, J["ramus_k"], 1.0)          # 下顎角往耳垂那段（下顎枝後緣）只做一部分
    D2 = (T2 - P1) * (kr * reg)[:, None]
    D += D2
    Wt[reg] = SP["smooth"]["hard"]
    log.append("下顎下緣切面：%d 點（往上 %d、往後 %d），最大 %.1f mm" % (reg.sum(), (reg & use_up).sum(), (reg & ~use_up).sum(),
                                                       np.linalg.norm(D2, axis=1).max() * 1000))
    # ===== 2. 大面 =====
    def snap(c, mode):
        """中心貼到皮膚上：'y'＝從正前方打（改 Y）、'x'＝從側面打（改 X）"""
        w_ = Fr.world(c)
        if mode == "y":
            h = Tn.ray_cast(Vector((w_[0], w_[1] + 0.3, w_[2])), Vector((0, -1, 0)), 1.0)
            if h[0] is not None: c[1] = (h[0].y - Fr.py) * 1000
        elif mode == "x":
            sx = 1 if c[0] >= 0 else -1
            h = Tn.ray_cast(Vector((sx * 0.3, w_[1], w_[2])), Vector((-sx, 0, 0)), 1.0)
            if h[0] is not None: c[0] = h[0].x * 1000
        return c
    for op in SP["planes"]:
        sides = (1, -1) if op.get("sym") else (1,)
        for sg in sides:
            c = np.array(op["c"], float); c[0] *= sg
            if op.get("snap"):
                c = snap(c, op["snap"]); c[1] += op.get("depth", 0.0)
            w = ell_w(R0, c, op["r"], op.get("core", 0.55)) * head * (1 - prot)
            if w.max() <= 0:
                continue
            Pc = P0 + D
            if op["op"] == "flatten":
                if "n" in op:
                    nn = np.array(op["n"], float); nn[0] *= sg; nn /= np.linalg.norm(nn)
                else:
                    nn = (N0 * w[:, None]).sum(0); nn /= np.linalg.norm(nn)
                if "anchor" in op:        # 平面通過指定點（相對座標 mm），例如額頭照輔助線的斜度
                    pc = Fr.world(np.array(op["anchor"], float) * np.array([sg, 1, 1]))
                else:
                    pc = (Pc * w[:, None]).sum(0) / w.sum()
                pc = pc + nn * op.get("push", 0.0) / 1000
                dist = (Pc - pc) @ nn
                if op.get("only") == "out":
                    dist = np.maximum(dist, 0)
                elif op.get("only") == "in":
                    dist = np.minimum(dist, 0)
                dd = -op["k"] * (w * dist)[:, None] * nn[None, :]
            else:   # offset：沿頂點法線（或給定方向）推 mm
                if "dir" in op:
                    dv = np.array(op["dir"], float); dv[0] *= sg; dv /= np.linalg.norm(dv)
                    dd = (w * op["mm"] / 1000)[:, None] * dv[None, :]
                else:
                    dd = (w * op["mm"] / 1000)[:, None] * N0
            D += dd
            if sg == 1:
                log.append("  %-8s %-7s 中心 (%.0f, %.0f, %.0f) 影響 %4d 點、最大 %.2f mm" % (op["name"], op["op"], *c, (w > 0.05).sum(), np.linalg.norm(dd, axis=1).max() * 1000))
    # ===== 2b. 分界線上的稜線／凹線（lines 裡有 mm 的：＋＝凸稜（眉骨、顳線、顴骨轉角）、−＝凹線（顴骨下、顴弓下、下顎枝後）） =====
    for nm_, poly, L in line_polys(basemesh, SP["lines"], G, Tn, only_sculpt=True):
        Q = np.array(poly)
        a_ = Q[:-1]; b_ = Q[1:]; ab = b_ - a_; l2 = (ab * ab).sum(1) + 1e-12
        dmin = np.full(n, 9.0)
        for k in range(len(a_)):
            t = np.clip(((P0 - a_[k]) @ ab[k]) / l2[k], 0, 1)
            dmin = np.minimum(dmin, np.linalg.norm(P0 - (a_[k] + t[:, None] * ab[k]), axis=1))
        w = (1 - _ss(dmin / (L.get("width", 6.0) / 1000))) * head * (1 - prot)
        dd = (w * L["mm"] / 1000)[:, None] * N0
        D += dd
        if poly is not None and L.get("_first", True):
            log.append("  %-8s %s  影響 %4d 點、%+.1f mm" % (nm_, "稜線" if L["mm"] > 0 else "凹線", (w > 0.05).sum(), L["mm"]))
    # ===== 3. 平滑＋五官固定 =====
    fixed = (prot >= 0.999) | ~head
    free = np.where(~fixed)[0]
    remap = -np.ones(n, np.int64); remap[free] = np.arange(len(free))
    e = ED[(remap[ED[:, 0]] >= 0) & (remap[ED[:, 1]] >= 0)]
    e = remap[e]
    lam = SP["smooth"]["lam"]

    def smooth(Dt, Wv):
        Dt = Dt * (1 - prot)[:, None]
        Wf = Wv[free]
        Xs, it = cg_solve(len(free), e, Wf, lam, Wf[:, None] * Dt[free], iters=SP["smooth"].get("iters", 800))
        out = np.zeros_like(Dt); out[free] = Xs
        return out, it
    Dfin, it = smooth(D, Wt)
    if os.environ.get("SKP_V"):
        vi = int(os.environ["SKP_V"]); print("   V D", D[vi] * 1000, "after smooth", Dfin[vi] * 1000, "prot", prot[vi])
    log.append("平滑：%d 個可動點、CG %d 次" % (len(free), it + 1))
    # ===== 4. 正面輪廓：照輪廓輔助線逐高度收（下巴→下顎角→顴骨），顴骨到眼線不超出臉寬線；量了再收，做 passes 次 =====
    SQ = SP["squeeze"]
    cw = jw.cw
    z_zy = G["front"]["widths"]["zy"]["z"]; zy_hw = G["front"]["widths"]["zy"]["w"] / 2
    z_top = Fr.ez + SQ["top"] / 1000
    zz = np.arange(me_z + 0.0005, z_top + 0.0001, 0.001)
    tgt = np.where(zz <= z_zy, cw(np.minimum(zz, z_zy)), zy_hw)
    ear_front = G["side"]["ear"]["front"]
    for ps in range(SQ["passes"]):
        P = P0 + Dfin
        basemesh.data.vertices.foreach_set("co", P.ravel()); basemesh.data.update()
        Tc, _, _ = fs.bvh_sets(basemesh)
        cur = []
        for zq in zz:
            r, l, _, _ = fs.front_outline(Tc, zq, 0.0 if zq < G["front"]["lines"]["mouth"]["z"] - 0.015 else 0.030)
            cur.append((r + l) / 2)
        cur = np.array(cur)
        fac = tgt / cur
        fac = np.where(zz > z_zy, np.clip(fac, SQ.get("upper_min", 0.97), 1.0), fac)          # 顴骨以上只收不放、最多收 3%
        fac = np.clip(fac, SQ["min"], SQ["max"])
        z_cw = G["front"]["widths"]["chin"]["z"]
        fac = np.where(zz < z_cw, np.interp(z_cw, zz, fac), fac)       # 下巴寬以下（下巴底的圓角）交給下顎切面，不另外收
        fac = 1 - (1 - fac) * SQ["k"]
        kk = np.ones(3) / 3; fac = np.convolve(np.pad(fac, 1, mode="edge"), kk, mode="valid")     # 沿高度 3 mm 平均（不要起伏）
        fz = np.interp(P[:, 2], zz, fac, left=fac[0], right=1.0)
        fz = 1 - (1 - fz) * (1 - _ss((P[:, 2] - z_top) / 0.006))
        infront = _ss((P[:, 1] - jw.neck_y(P[:, 0], P[:, 2])) / (SQ["neck_margin"] / 1000))
        face_y = _ss((P[:, 1] - (ear_front - 0.014)) / 0.010)
        below = _ss((P[:, 2] - (me_z - SQ["below_chin"] / 1000)) / 0.006)
        wsq = np.where(P[:, 2] < jw.go_z + 0.01, infront, face_y) * below * head
        # 顴骨以上（到眼線）：只在第 1 次收、只收臉側（|x| > 52 mm，離外眼角遠一點），不然輪廓卡在收不到的點會一直越收越多
        upper = _ss((P[:, 2] - z_zy) / 0.004)
        side = _ss((np.abs(P[:, 0]) - 0.052) / 0.008)
        wsq = wsq * (1 - upper + upper * side * (1.0 if (ps == 0 or SQ.get("upper_all")) else 0.0))
        dx = np.zeros_like(P); dx[:, 0] = P[:, 0] * (fz - 1) * wsq
        ds = dx * (1 - prot)[:, None]          # 收的比例本身已經是平滑的（只看高度），不再拉普拉斯平滑（會一直削弱、收不到位）
        Dfin = Dfin + ds
        if os.environ.get("SKP_V"):
            vi = int(os.environ["SKP_V"]); print("   V pass", ps, "dx %.2f fz %.3f wsq %.2f cur-top %s" % (ds[vi, 0] * 1000, fz[vi], wsq[vi], (P[vi] - Fr.world([0, 0, 0])) * 1000))
        if os.environ.get("SKP_DEBUG"):
            for zq, c_, t_ in list(zip(zz, cur, tgt))[::4]:
                print("   z %+6.1f cur %5.1f tgt %5.1f" % ((zq - Fr.ez) * 1000, c_ * 1000, t_ * 1000))
        dz_ = (cur - tgt)[zz <= z_zy] * 1000
        log.append("正面輪廓第 %d 次：顴骨以下最大差 %+.1f mm（這次收／放最多 %.1f mm）" % (ps + 1, dz_[np.abs(dz_).argmax()], np.abs(ds[:, 0]).max() * 1000))
    P = P0 + Dfin
    # ===== 5. 下顎下緣的「邊」：下緣上方 rim mm 這一圈的側面收成接近垂直（下顎骨下緣的厚度），轉角才清楚 =====
    if J.get("rim"):
        x, y, z = P[:, 0], P[:, 1], P[:, 2]
        bb = jw.b(y); zb = jw.z_b(y)
        t = (z - zb) / (J["rim"] / 1000)
        sel = head & ~EM & (t > 0) & (t < 1) & (np.abs(x) > bb) & (y > jw.go_y) & (y < jw.y_cw + J.get("rim_front", 0) / 1000) & (y > jw.neck_y(x, z))
        s_ = t ** 2
        nx = np.sign(x) * (bb + (np.abs(x) - bb) * s_)
        dxr = np.where(sel, nx - x, 0.0) * (1 - prot) * J.get("rim_k", 1.0)
        P[:, 0] += dxr; Dfin[:, 0] += dxr
        # 轉角那排頂點（離下緣 2 mm 以內、在 U 形外緣附近）放到下緣線上
        yr = (y > jw.go_y) & (y < jw.y_cw + J.get("rim_front", 0) / 1000)
        sn = head & ~EM & yr & (z > zb) & (z - zb < J.get("snap", 2.0) / 1000) & (np.abs(x) > 0.85 * bb) & (y > jw.neck_y(x, z))
        dzr = np.where(sn, zb - z, 0.0) * (1 - prot)
        P[:, 2] += dzr; Dfin[:, 2] += dzr
        log.append("下顎下緣側邊收直：%d 點、最多 %.1f mm；轉角貼到下緣 %d 點" % (sel.sum(), np.abs(dxr).max() * 1000, sn.sum()))
    basemesh.data.vertices.foreach_set("co", P.ravel()); basemesh.data.update()
    log.append("最終最大位移 %.1f mm" % (np.linalg.norm(Dfin, axis=1).max() * 1000))
    # ===== 5. 其他物件（眼睛、睫毛、眉毛、頭髮、代理網格）跟著最近的皮膚點 =====
    from mathutils.kdtree import KDTree
    hv = np.where(head)[0]
    kd = KDTree(len(hv))
    for i, j in enumerate(hv):
        kd.insert(Vector(P0[j]), i)
    kd.balance()
    for o in [p for p in parts.values() if p]:
        if o is basemesh or o.type != "MESH" or o.name.endswith(("_eyes", "_eyelashes", "_eyebrows")):
            continue          # 眼球、睫毛、眉毛是五官：不動
        Q, _ = mesh_arrays(o)
        dq = np.zeros_like(Q)
        for i, q in enumerate(Q):
            if q[2] < me_z - 0.08:
                continue
            res = kd.find_n(Vector(q), 4)
            ws = 0; acc = np.zeros(3)
            for co, idx, dist in res:
                ww = 1.0 / (dist + 0.002); acc += ww * Dfin[hv[idx]]; ws += ww
            fall = 1 - _ss((res[0][2] - 0.010) / 0.020)
            dq[i] = acc / ws * fall
        if np.abs(dq).max() > 0:
            o.data.vertices.foreach_set("co", (Q + dq).ravel()); o.data.update()
            log.append("  跟著動：%s 最大 %.2f mm" % (o.name, np.linalg.norm(dq, axis=1).max() * 1000))
    if verbose:
        print("== 大面（第 3 步）")
        for l in log:
            print("  " + l)
    return dict(jaw=jw, log=log)


def densify_crown(basemesh, parts, cfg, verbose=True):
    """校準 2a（第 3 步收尾，H6）：頭蓋（耳上緣 + z_above mm 以上、額頭前緣往後 front_skip mm 以後）的皮膚面切 cuts 刀，
    再用 Taubin 平滑（λ/μ，體積大致不變）攤平網格稜角。只動頭蓋（不含耳朵、臉）；頭髮、代理網格跟最近皮膚點。
    新頂點的骨頭權重、UV 由 bmesh 從原本的邊內插。"""
    import bmesh
    import face_sketch as fs
    from mathutils.kdtree import KDTree
    from mathutils import Vector
    CR = cfg["sketch_planes"]["crown"]
    G = load_guides(); Hd = G.get("head", {})
    me = basemesh.data
    P0, _ = mesh_arrays(basemesh)
    BM = fs.body_mask(basemesh); EM = fs.ear_mask(basemesh)
    ear_top = P0[BM & EM, 2].max()
    zc = ear_top + CR.get("z_above", 10.0) / 1000
    yf = P0[BM & ~EM & (P0[:, 2] > zc), 1].max()
    yc = yf - CR.get("front_skip", 8.0) / 1000
    bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table(); bm.verts.ensure_lookup_table()
    sel = [f for f in bm.faces if all(BM[v.index] and not EM[v.index] and P0[v.index, 2] > zc and P0[v.index, 1] < yc for v in f.verts)]
    es = list({e for f in sel for e in f.edges})
    n0, v0 = len(bm.faces), len(bm.verts)
    t0 = sum(len(p.vertices) - 2 for p in me.polygons)
    bmesh.ops.subdivide_edges(bm, edges=es, cuts=CR.get("cuts", 1), use_grid_fill=True, use_only_quads=False, smooth=CR.get("smooth", 1.0))
    bm.to_mesh(me); bm.free(); me.update()
    P, ED = mesh_arrays(basemesh)
    n = len(P)
    # 平滑範圍：新頂點＋原本選到的面的頂點，邊界一圈（跟沒選到的面相連）固定
    BM2 = fs.body_mask(basemesh); EM2 = fs.ear_mask(basemesh)
    reg = np.zeros(n, bool); reg[v0:] = True
    for f in sel: pass
    reg |= (BM2 & ~EM2 & (P[:, 2] > zc) & (P[:, 1] < yc))
    # 邊界：reg 頂點裡，有鄰點不在 reg 的
    nb_out = np.zeros(n, bool)
    a, b = ED[:, 0], ED[:, 1]
    m = reg[a] & ~reg[b]; nb_out[a[m]] = True
    m = reg[b] & ~reg[a]; nb_out[b[m]] = True
    free = reg & ~nb_out
    deg = np.zeros(n); np.add.at(deg, a, 1); np.add.at(deg, b, 1)
    Q = P.copy()
    for it in range(CR.get("iters", 10)):
        for lam in (CR.get("lam", 0.5), CR.get("mu", -0.53)):
            S = np.zeros_like(Q); np.add.at(S, a, Q[b]); np.add.at(S, b, Q[a])
            L = S / np.maximum(deg, 1)[:, None] - Q
            Q[free] += lam * L[free]
    # 局部修稜：Taubin 之後還超過 fix_deg 的邊，兩側面的頂點（非邊界）往鄰點平均拉（只動那幾點，最多 fix_iters 輪）
    polys = [list(pp.vertices) for pp in me.polygons]
    fsel = [i for i, vs in enumerate(polys) if all(reg[v] for v in vs)]
    ek = {}
    for i in fsel:
        vs = polys[i]
        for k_ in range(len(vs)):
            e_ = tuple(sorted((vs[k_], vs[(k_ + 1) % len(vs)]))); ek.setdefault(e_, []).append(i)
    pairs = [fs_ for fs_ in ek.values() if len(fs_) == 2]
    fix_deg = CR.get("fix_deg", 13.0); nfix = 0; worst = 0.0; Q0 = Q.copy()
    for it in range(CR.get("fix_iters", 30)):
        def fn(i):
            v = Q[polys[i]]; n_ = np.cross(v[1] - v[0], v[2] - v[0]) + (np.cross(v[2] - v[0], v[3] - v[0]) if len(v) > 3 else 0)
            return n_ / (np.linalg.norm(n_) + 1e-12)
        bad = set()
        worst = 0.0
        for a_, b_ in pairs:
            ang = math.degrees(math.acos(float(np.clip(fn(a_) @ fn(b_), -1, 1))))
            worst = max(worst, ang)
            if ang > fix_deg: bad |= set(polys[a_]) | set(polys[b_])
        bad = [v for v in bad if free[v]]
        if not bad: break
        S = np.zeros_like(Q); np.add.at(S, a, Q[b]); np.add.at(S, b, Q[a])
        L = S / np.maximum(deg, 1)[:, None] - Q
        bad = np.array(bad)
        step = 0.5 * L[bad]
        cap = CR.get("fix_cap", 1.5) / 1000           # 每點累計移動上限（不讓局部修稜把頭型拉走）
        room = np.clip(cap - np.linalg.norm(Q[bad] + step - Q0[bad], axis=1), 0, None)
        ok_ = np.linalg.norm(Q[bad] + step - Q0[bad], axis=1) <= cap
        Q[bad[ok_]] += step[ok_]; nfix += int(ok_.sum())
        if not ok_.any(): break
    D = Q - P
    basemesh.data.vertices.foreach_set("co", Q.ravel()); basemesh.data.update()
    # 頭髮、代理網格跟著（最近皮膚點）
    mv = np.where(np.linalg.norm(D, axis=1) > 1e-7)[0]
    moved = []
    if len(mv):
        kd = KDTree(len(mv))
        for i, j in enumerate(mv): kd.insert(Vector(P[j]), i)
        kd.balance()
        for o in [p for p in parts.values() if p]:
            if o is basemesh or o.type != "MESH" or o.name.endswith(("_eyes", "_eyelashes", "_eyebrows")):
                continue
            Qo, _ = mesh_arrays(o); dq = np.zeros_like(Qo)
            for i in np.where(Qo[:, 2] > zc - 0.01)[0]:
                c_, j, d_ = kd.find(Vector(Qo[i]))
                if d_ < 0.03: dq[i] = D[mv[j]] * (1 - _ss((d_ - 0.01) / 0.02))
            if np.abs(dq).max() > 0:
                o.data.vertices.foreach_set("co", (Qo + dq).ravel()); o.data.update(); moved.append(o.name)
    t1 = sum(len(p.vertices) - 2 for p in me.polygons)
    msg = ("頭蓋加密（H6）：耳上緣 +%.0f mm 以上、額頭前緣往後 %.0f mm 以後 %d 面 × 切 %d 刀（smooth %.1f）→ 頂點 %d → %d、身體三角形 %d → %d（+%d）；"
           "Taubin 平滑 %d 輪（λ %.2f／μ %.2f）%d 點，局部修稜 %d 點次（最後最大夾角 %.1f°），最大移動 %.2f mm；跟著動：%s"
           % (CR.get("z_above", 10.0), CR.get("front_skip", 8.0), len(sel), CR.get("cuts", 1), CR.get("smooth", 1.0), v0, n, t0, t1, t1 - t0,
              CR.get("iters", 10), CR.get("lam", 0.5), CR.get("mu", -0.53), free.sum(), nfix, worst, np.linalg.norm(D, axis=1).max() * 1000, moved))
    for _ in range(CR.get("adapt_passes", 0)):
        msg += "；" + refine_crown(basemesh, CR, zc, yc)
    if verbose:
        print("== " + msg)
    return msg


def shape_crown(basemesh, parts, cfg, verbose=True):
    """校準 2b（H2b 頭頂弧形）：頭蓋往「分段橢球」徑向投影，修掉 2a 的方盒頭（平頂＋圓角＋直立兩側、俯視方形帶後角）。
    目標面：中心 O＝(0, y0, z_eu)，z_eu＝頭頂下 eu_depth（頂結節＝最寬處）；八個象限各自的半軸：
      x：頭寬/2（輔助線 162）；y：後＝y0−後頭點（輔助線 back）、前＝ay_front；z：上＝頭頂−z_eu、下＝az_low（大，最寬處以下慢慢收）。
    每個頂點 p' = O + (p−O)/√E(p)（E＝橢球方程式值，在每個象限是 (p−O) 的二次齊次式 → 這就是沿 O 射線投影到面上）。
    權重：耳上緣 +z_lo 起往上 fade_z mm 漸進（下面接原本的太陽穴、耳朵）；y0+front0 起往前 front_fade mm 漸退（額頭、眉骨照第 3 步）。
    之後頭蓋 Taubin 平滑 iters 輪（邊界固定）；頭髮、代理網格跟最近皮膚點。"""
    import face_sketch as fs
    from mathutils.kdtree import KDTree
    from mathutils import Vector
    CS = cfg["sketch_planes"]["crown_shape"]
    G = load_guides(); Hd = G["head"]
    P, ED = mesh_arrays(basemesh)
    BM = fs.body_mask(basemesh); EM = fs.ear_mask(basemesh)
    ear_top = P[BM & EM, 2].max()
    vz = Hd["vertex_z"] + CS.get("vertex_dz", 0.0) / 1000
    y_back = G["side"]["back"]["y"]
    y0 = y_back + Hd["length"] / 2 + CS.get("y0_shift", 0.0) / 1000
    z_eu = vz - CS["eu_depth"] / 1000
    ax = Hd["breadth"] / 2; ayb = y0 - y_back; ayf = CS.get("ay_front", Hd["length"] / 2 * 1000) / 1000
    azu = vz - z_eu; azl = CS["az_low"] / 1000
    # 目標面＝每個水平剖面是橢圓（半寬 X(z)、後半長 Yb(z)、前半長 Yf(z)），三條剖面輪廓都是平順的橢圓弧、都在頭頂收成一點：
    #   X(z)：正面輪廓，最寬處（頂結節）在頭頂下 eu_depth，以上＝橢圓弧到頭頂，以下＝半軸 az_low 的橢圓慢慢收
    #   Yb(z)：側面後腦輪廓，最後點（後頭點 op）在頭頂下 op_depth，以上＝橢圓弧到頭頂，以下＝半軸 az_low_back 收
    #   Yf(z)：前面（額頭；權重漸退，主要給前額兩側一個平順的形）
    # 頂點沿中心 O＝(0, y0, 頭頂下 c_depth) 的射線投影到這個面上（二分法解交點）；頭頂附近也是沿射線，不會擠成一團。
    z_op = vz - CS.get("op_depth", 95.0) / 1000; azlb = CS.get("az_low_back", 60.0) / 1000
    def prof_(z, zc, a_, b_up, b_lo):
        u = np.where(z >= zc, (z - zc) / b_up, (zc - z) / b_lo)
        return a_ * np.sqrt(np.clip(1 - u ** 2, 0, 1))
    def F(q):
        z = q[:, 2]
        X = np.maximum(prof_(z, z_eu, ax, vz - z_eu, azl), 1e-6)
        Yb = np.maximum(prof_(z, z_op, ayb, vz - z_op, azlb), 1e-6)
        Yf = np.maximum(prof_(z, z_eu, ayf, vz - z_eu, azl), 1e-6)
        Y = np.where(q[:, 1] > y0, Yf, Yb)
        f = (q[:, 0] / X) ** 2 + ((q[:, 1] - y0) / Y) ** 2
        return np.where(z >= vz, 1e9, f)
    ear_back = P[BM & EM, 1].min()
    z_lo = ear_top + CS.get("z_lo", 4.0) / 1000 - CS.get("back_drop", 20.0) / 1000 * _ss((ear_back - P[:, 1]) / 0.015)
    reg = BM & ~EM & (P[:, 2] > z_lo)
    O = np.array([0.0, y0, vz - CS.get("c_depth", 70.0) / 1000])
    U = P - O; R = np.linalg.norm(U, axis=1); U = U / np.maximum(R, 1e-9)[:, None]
    lo_ = np.zeros(len(P)); hi_ = np.full(len(P), 0.25)
    for _ in range(40):
        mid_ = (lo_ + hi_) / 2; out_ = F(O + U * mid_[:, None]) > 1
        hi_ = np.where(out_, mid_, hi_); lo_ = np.where(out_, lo_, mid_)
    T = O + U * ((lo_ + hi_) / 2)[:, None]
    wz = _ss((P[:, 2] - z_lo) / (CS.get("fade_z", 25.0) / 1000))
    wf = 1 - _ss((P[:, 1] - y0 - CS.get("front0", 25.0) / 1000) / (CS.get("front_fade", 35.0) / 1000))
    # 前額兩側（|x| > side_x、眉線上方 brow_above mm 以上）也要收成橢圓（俯視前角），額頭中間、眉骨照第 3 步
    z_br = G["anchor"]["pupil_z"] + CS.get("brow_above", 35.0) / 1000
    wside = _ss((np.abs(P[:, 0]) - CS.get("side_x", 30.0) / 1000) / 0.02) * _ss((P[:, 2] - z_br) / 0.015)
    wf = np.maximum(wf, wside * CS.get("side_k", 0.0))
    w = np.where(reg, wz * wf * CS.get("k", 1.0), 0.0)
    Q = P + (T - P) * w[:, None]
    # Taubin 平滑（只在頭蓋有權重的範圍；邊界一圈固定）
    n = len(P); a, b = ED[:, 0], ED[:, 1]
    rg = reg & (w > 1e-4)
    nb_out = np.zeros(n, bool); m = rg[a] & ~rg[b]; nb_out[a[m]] = True; m = rg[b] & ~rg[a]; nb_out[b[m]] = True
    free = rg & ~nb_out
    deg = np.zeros(n); np.add.at(deg, a, 1); np.add.at(deg, b, 1)
    for it in range(CS.get("iters", 5)):
        for lam in (0.5, -0.53):  # 頭頂弧形用
            S = np.zeros_like(Q); np.add.at(S, a, Q[b]); np.add.at(S, b, Q[a])
            Q[free] += lam * (S / np.maximum(deg, 1)[:, None] - Q)[free]
    D = Q - P
    basemesh.data.vertices.foreach_set("co", Q.ravel()); basemesh.data.update()
    mv = np.where(np.linalg.norm(D, axis=1) > 1e-7)[0]
    moved = []
    if len(mv):
        kd = KDTree(len(mv))
        for i, j in enumerate(mv): kd.insert(Vector(P[j]), i)
        kd.balance()
        for o in [p for p in parts.values() if p]:
            if o is basemesh or o.type != "MESH" or o.name.endswith(("_eyes", "_eyelashes", "_eyebrows")):
                continue
            Qo, _ = mesh_arrays(o); dq = np.zeros_like(Qo)
            for i in np.where(Qo[:, 2] > z_lo.min() - 0.01)[0]:
                c_, j, d_ = kd.find(Vector(Qo[i]))
                if d_ < 0.03: dq[i] = D[mv[j]] * (1 - _ss((d_ - 0.01) / 0.02))
            if np.abs(dq).max() > 0:
                o.data.vertices.foreach_set("co", (Qo + dq).ravel()); o.data.update(); moved.append(o.name)
    dn = np.linalg.norm(D, axis=1) * 1000
    msg = ("頭頂弧形（H2b）：剖面橢圓面 y0 %.1f、最寬處頭頂下 %.0f mm、後頭點頭頂下 %.0f；半寬 %.1f、後 %.1f／前 %.1f、頭頂高 %.1f、最寬處以下半軸 %.0f mm；%d 點、最大移動 %.2f mm、平均 %.2f；跟著動：%s"
           % (y0 * 1000, CS["eu_depth"], CS.get("op_depth", 95.0), ax * 1000, ayb * 1000, ayf * 1000, azu * 1000, azl * 1000, int((w > 1e-4).sum()), dn.max(), dn[w > 1e-4].mean(), moved))
    if verbose:
        print("== " + msg)
    return msg


def refine_crown(basemesh, CR, zc, yc):
    """頭蓋局部再加密（H6）：相鄰面夾角 > adapt_deg 的邊，兩側面＋一圈鄰面再切一刀，然後頭蓋 Taubin 平滑。
    曲率大的地方（頭頂肩部、MPFB 原本的折角）格子變細，其他地方不加面。"""
    import bmesh
    import face_sketch as fs
    me = basemesh.data
    P, ED = mesh_arrays(basemesh)
    BM = fs.body_mask(basemesh); EM = fs.ear_mask(basemesh)
    regv = BM & ~EM & (P[:, 2] > zc) & (P[:, 1] < yc)
    bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table()
    t0 = sum(len(f.verts) - 2 for f in bm.faces)
    bad = set()
    for e in bm.edges:
        if len(e.link_faces) != 2 or not all(regv[v.index] for v in e.verts): continue
        a, b = e.link_faces
        if math.degrees(a.normal.angle(b.normal, 0.0)) > CR.get("adapt_deg", 12.0):
            bad |= {a, b}
    ring = set(bad)
    for f in bad:
        for v in f.verts:
            ring |= set(v.link_faces)
    sel = [f for f in ring if all(regv[v.index] for v in f.verts)]
    es = list({e for f in sel for e in f.edges})
    if es:
        bmesh.ops.subdivide_edges(bm, edges=es, cuts=1, use_grid_fill=True, use_only_quads=False, smooth=CR.get("smooth", 1.0))
    bm.to_mesh(me); bm.free(); me.update()
    P, ED = mesh_arrays(basemesh); n = len(P)
    BM = fs.body_mask(basemesh); EM = fs.ear_mask(basemesh)
    reg = BM & ~EM & (P[:, 2] > zc) & (P[:, 1] < yc)
    a, b = ED[:, 0], ED[:, 1]
    nb_out = np.zeros(n, bool); m = reg[a] & ~reg[b]; nb_out[a[m]] = True; m = reg[b] & ~reg[a]; nb_out[b[m]] = True
    free = reg & ~nb_out
    deg = np.zeros(n); np.add.at(deg, a, 1); np.add.at(deg, b, 1)
    Q = P.copy()
    for it in range(CR.get("adapt_iters", 10)):
        for lam in (CR.get("lam", 0.5), CR.get("mu", -0.53)):
            S = np.zeros_like(Q); np.add.at(S, a, Q[b]); np.add.at(S, b, Q[a])
            Q[free] += lam * (S / np.maximum(deg, 1)[:, None] - Q)[free]
    me.vertices.foreach_set("co", Q.ravel()); me.update()
    t1 = sum(len(p.vertices) - 2 for p in me.polygons)
    return "局部再加密：夾角 > %.0f° 的邊 %d 面＋一圈＝%d 面切一刀、三角形 +%d、平滑最大移動 %.2f mm" % (
        CR.get("adapt_deg", 12.0), len(bad), len(sel), t1 - t0, np.linalg.norm(Q - P, axis=1).max() * 1000)


# ---------------- 量測：頸頦角、下顎角 ----------------
def measure_angles(basemesh, G, m):
    """頸頦角（中線側面：下巴底 Me → 頸頦點 C → 脖子 N（C 下 30 mm）的夾角）、
    下顎角（側面：下顎下緣直線 vs 下顎枝後緣直線）。回傳 dict（度、點）"""
    import face_sketch as fs
    from mathutils import Vector
    Tn, _, _ = fs.bvh_sets(basemesh)
    me = np.array(m["me"][1:])
    me[0] = fs.prof(Tn, me[1] + 0.0008, "front")       # 下巴底：取下巴底面最前緣（m["me"] 的 y 是下巴底下方射線打到的脖子）
    # 中線輪廓（下巴底往後、往下）：用側面射線從下往上、從前往後都太麻煩 → 取中線頂點
    C, _ = mesh_arrays(basemesh)
    bm = fs.body_mask(basemesh)
    mid = C[bm & (np.abs(C[:, 0]) < 0.0005) & (C[:, 2] < me[1] + 0.004) & (C[:, 2] > me[1] - 0.07) & (C[:, 1] > 0.03)]
    # 只留皮膚外表（同一個 z 附近 y 最大的那串）：用射線從前面打
    zs = np.arange(me[1] - 0.060, me[1] + 0.0005, 0.0005)
    prof = np.array([fs.prof(Tn, z, "front") for z in zs])
    # 下巴底面：從下面往上打（每個 y）
    ys = np.arange(me[0] - 0.042, me[0] + 0.0005, 0.0005)
    under = []
    for y in ys:
        h = Tn.ray_cast(Vector((0.0, y, me[1] - 0.10)), Vector((0, 0, 1)), 0.2)
        under.append(h[0].z if h[0] is not None else np.nan)
    under = np.array(under)
    # 合成中線外輪廓點（y,z）
    pts = [(prof[i], zs[i]) for i in range(len(zs)) if prof[i] == prof[i]] + [(ys[i], under[i]) for i in range(len(ys)) if under[i] == under[i] and under[i] < me[1] + 0.008]
    pts = np.array(pts)
    # C：離 Me—N 連線最遠（往內）的點；N＝脖子前緣在 Me 下 45 mm
    zN = me[1] - 0.045
    yN = float(np.interp(zN, zs, np.nan_to_num(prof, nan=0.0)))
    a = np.array([yN, zN]) - me; an = a / np.linalg.norm(a); nrm = np.array([an[1], -an[0]])   # 往內（後上）
    dist = (pts - me) @ nrm
    k = (pts[:, 1] < me[1] + 0.008) & (pts[:, 1] > zN) & (pts[:, 0] < me[0] - 0.005)
    ci = np.argmax(np.where(k, dist, -9)); Cpt = pts[ci]
    # 兩條線：下巴底面（Me 到 C 之間 20%～80%）、脖子（C 下 5～30 mm）
    def fit(sel):
        Q = pts[sel]; c = Q.mean(0); u, s, vt = np.linalg.svd(Q - c); return c, vt[0]
    sub = (pts[:, 0] < me[0] - 0.2 * (me[0] - Cpt[0])) & (pts[:, 0] > Cpt[0] + 0.2 * (me[0] - Cpt[0])) & (pts[:, 1] < me[1] + 0.008) & (pts[:, 1] > Cpt[1] - 0.004)
    nk = (pts[:, 1] < Cpt[1] - 0.005) & (pts[:, 1] > Cpt[1] - 0.030) & (pts[:, 0] < Cpt[0] + 0.004)
    out = dict(C=Cpt.tolist(), N=[yN, zN])
    v1 = me - Cpt; v2 = np.array([0, 0])
    # 三點法
    Np = np.array([float(np.interp(Cpt[1] - 0.030, zs, np.nan_to_num(prof))), Cpt[1] - 0.030])
    v2 = Np - Cpt
    out["cma_3pt"] = float(math.degrees(math.acos(np.dot(v1, v2) / np.linalg.norm(v1) / np.linalg.norm(v2))))
    if sub.sum() >= 2 and nk.sum() >= 2:
        c1, d1 = fit(sub); c2, d2 = fit(nk)
        if d1[0] < 0: d1 = -d1          # 往前
        if d2[1] > 0: d2 = -d2          # 往下
        out["cma_lines"] = float(math.degrees(math.acos(np.clip(np.dot(d1, d2), -1, 1))))
    out["N30"] = Np.tolist()
    # 下顎角：下顎下緣點（側面看到的底面轉折，法線 z < −0.8）＋下顎枝後緣點：
    #   每個高度從角色右側打射線、沿 y 往後掃，皮膚的 x（離中線多遠）變化最急的地方＝下顎枝後緣
    #   （錐形下顎比後面的脖子窄：往後 x 突然變大＝下顎跟脖子交界；如果後面是凹下去的脖子就是突然變小）
    S = G["side"]
    jb = fs.jaw_border(basemesh, S["go"]["y"] + 0.004, S["me"]["y"] - 0.008, S["me"]["z"] - 0.015, S["go"]["z"] + 0.030, nz_cut=-0.80)
    ram = []
    for zr in np.arange(S["go"]["z"] + 0.004, G["side"]["ear"]["bot"] - 0.004, 0.002):
        yy = np.arange(S["go"]["y"] + 0.012, S["go"]["y"] - 0.026, -0.0005); xh = []
        for yq in yy:
            h = Tn.ray_cast(Vector((0.3, yq, zr)), Vector((-1, 0, 0)), 0.5)
            xh.append(h[0].x if h[0] is not None else np.nan)
        xh = np.array(xh)
        if np.isnan(xh).any():
            continue
        xs_ = np.convolve(xh, np.ones(5) / 5, mode="same")
        g = np.abs(xs_[:-6] - xs_[6:])         # 往後 3 mm 寬度變化多少
        i = int(np.argmax(g[3:-3])) + 3
        if g[i] > 0.0008:
            ram.append((float(yy[i + 3]), float(zr)))
    out["jaw_pts"] = [(a_, b_) for a_, b_, _ in jb]; out["ramus_pts"] = ram
    if len(jb) >= 3 and len(ram) >= 3:
        J = np.array([(a_, b_) for a_, b_, _ in jb]); Rm = np.array(ram)
        c1 = J.mean(0); d1 = np.linalg.svd(J - c1)[2][0]
        c2 = Rm.mean(0); d2 = np.linalg.svd(Rm - c2)[2][0]
        if d1[0] < 0: d1 = -d1           # 往前（下巴）
        if d2[1] < 0: d2 = -d2           # 往上（耳朵）
        # 兩線交點＝下顎角
        A = np.array([d1, -d2]).T
        try:
            t = np.linalg.solve(A, c2 - c1); go = c1 + d1 * t[0]
        except np.linalg.LinAlgError:
            go = c1
        out["gonial"] = float(math.degrees(math.acos(np.clip(np.dot(d1, d2), -1, 1))))
        out["go_pt"] = go.tolist(); out["jaw_dir"] = d1.tolist(); out["ramus_dir"] = d2.tolist()
    return out


# ---------------- 大面分界線（結構線） ----------------
def line_polys(basemesh, lines, G, Tn=None, step=0.002, only_sculpt=False):
    """lines：每條線 proj＝'y'（從正面打，點是 (X,Z)）、'x'（從側面打，點是 (Y,Z)）；sym＝左右各一條。
    回傳 [(名稱, [(x,y,z)…], 設定)]（世界座標，貼在皮膚表面）"""
    import face_sketch as fs
    from mathutils import Vector
    if Tn is None:
        Tn, _, _ = fs.bvh_sets(basemesh)
    Fr = Frame(G)
    out = []
    for L in lines:
        if only_sculpt and not L.get("mm"):
            continue
        for sg in ((1, -1) if L.get("sym") else (1,)):
            pts = np.array(L["pts"], float)
            dense = []
            for a, b in zip(pts[:-1], pts[1:]):
                nseg = max(1, int(np.linalg.norm(b - a) / (step * 1000)))
                for t in np.linspace(0, 1, nseg, endpoint=False):
                    dense.append(a + (b - a) * t)
            dense.append(pts[-1])
            poly = []
            for u, Z in dense:
                z = Fr.ez + Z / 1000
                if L["proj"] == "y":
                    o = Vector((sg * u / 1000, Fr.py + 0.3, z)); d = Vector((0, -1, 0))
                else:
                    o = Vector((sg * 0.3, Fr.py + u / 1000, z)); d = Vector((-sg, 0, 0))
                h = Tn.ray_cast(o, d, 1.0)
                if h[0] is not None:
                    poly.append(tuple(h[0]))
            if len(poly) >= 2:
                L2 = dict(L); L2["_first"] = sg == 1
                out.append((L["name"], poly, L2))
    return out


def plane_lines(basemesh, cfg, G, lift=0.0004):
    """評估圖用：大面分界線，沿表面法線抬 0.4 mm（不要被皮膚蓋住）"""
    import face_sketch as fs
    Tn, _, _ = fs.bvh_sets(basemesh)
    from mathutils import Vector
    out = []
    for nm, poly, L in line_polys(basemesh, cfg["sketch_planes"]["lines"], G, Tn):
        pp = []
        for p in poly:
            loc, nrm, _, _ = Tn.find_nearest(Vector(p))
            pp.append(tuple(Vector(p) + nrm * lift) if loc is not None else p)
        out.append((nm, pp, L))
    return out


if __name__ == "__main__":
    # 開發用：套在已經存好的身體（第 2 步結果）上
    import bpy
    os.environ.setdefault("CHAR", "01")
    from common import load_cfg
    CFG = load_cfg()
    nm = CFG["name"]
    body = bpy.data.objects[nm + "_body"]
    parts = {k: bpy.data.objects.get(nm + "_" + k) for k in ("eyes", "eyelashes", "eyebrows", "hair", "proxy")}
    _a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if _a and _a[0] == "crown_shape":          # 校準 2b 開發：在 s3body（已加密）上只做頭頂弧形 → 存到 _a[1]
        shape_crown(body, parts, CFG)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(_a[1]), copy=True)
    else:
        apply_planes(body, parts, CFG)
