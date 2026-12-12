# 方法 featcurve-rubbersheet：特徵曲線＋橡皮布變換（Laplacian／ARAP）
#   地理對應：橡皮布變換（rubber-sheeting）＝把舊地圖用控制點、控制線拉到正確座標，中間的部分平滑跟著動（地圖接合校正）。
#   人臉：在每張照片描出眼皮（眼裂）、唇線（外唇緣上下、口裂）、鼻底、鼻樑、眉毛等特徵曲線（每條數十～上百點），
#         加上外形剪影（側面中線、正面臉頰下顎、3/4 遠側輪廓）與固定點（眼角、嘴角、唇峰、鼻翼、耳）→
#         多視角「沿線滑動」三角化（曲線點只要求投影落在描線上，不要求一點對一點）→ 得到 3D 特徵曲線 →
#         用「位移的雙調和（Laplacian²）」或 ARAP 變形原本的模板頭網格。只動頂點位置，拓樸、UV、骨架權重都不變。
#   相機：從點深度工具同一套「audit 相機」開始，每輪用目前的網格重新解（＝相機與形狀交替的光束法平差）。
#   全部 numpy／scipy／opencv，不用任何學習模型。
#
# 用法（DGX face-more 容器）：
#   python -X utf8 /fm/src/face_more_featcurve-rubbersheet.py gt   [--set tune|test|all] [--heads t01,..] [--mode lap|arap] [--tag x] [--opts k=v,..]
#   python -X utf8 /fm/src/face_more_featcurve-rubbersheet.py hero [--mode lap|arap]
#   python -X utf8 /fm/src/face_more_featcurve-rubbersheet.py figs
import os, sys, time, json, math, zlib
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl
from scipy.spatial import cKDTree
from scipy.optimize import least_squares
from scipy.sparse.csgraph import dijkstra

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M

KEY = "featcurve-rubbersheet"
OUT = os.path.join(M.FM, "out", KEY)
F, G = M.F, M.G
C0 = F.C0

# ---------------------------------------------------------------------------------------------
# 參數（調整組 t01～t08 上調；驗收組只跑最後設定）
# ---------------------------------------------------------------------------------------------
DEF = dict(
    mode="lap",          # lap＝位移雙調和（橡皮布）；arap＝ARAP（局部剛性）＋少量雙調和
    lam_b=30.0,          # 雙調和權重
    lam_a=3.0,           # ARAP 權重（mode=arap）
    eps=1e-3,            # 位移的微弱錨（mm⁻²），只為了矩陣正定
    sig_curve=2.0,       # 描線（法向）σ px
    sig_sil=1.5,         # 剪影 σ px
    sig_pt=None,         # 固定點 σ px（None＝用標點檔的 σ，兩次平均的 /√2）
    w_sil_n=1.0,         # 剪影整體權重倍率
    iters=12,
    cam_iters=1,         # 每輪解相機的次數（0＝相機不動）
    gate0=25.0, gate1=8.0,   # 對應距離上限 px（前幾輪寬、後面窄）
    # 描線模擬（標準答案用）：整條偏移＋平滑起伏＋抖動（px）
    tr_off=1.5, tr_smooth=1.5, tr_len=20.0, tr_white=0.8,
    curves="eyes,lips,mouth,nose,bridge,brows",
    sil="front,q34L,q34R,side",
    truecam=0,           # 1＝用真相機（只為了拆出相機誤差，不是正式結果）
)


def parse_opts(s):
    o = {}
    for kv in (s or "").split(","):
        if "=" in kv:
            k, v = kv.split("=", 1)
            try: v = float(v) if "." in v or "e" in v else int(v)
            except ValueError: pass
            o[k.strip()] = v
    return o


# ---------------------------------------------------------------------------------------------
# 網格工具：邊、cot Laplacian、質量、測地路徑、邊界環
# ---------------------------------------------------------------------------------------------
def cot_laplacian(V, T):
    N = len(V)
    I, J, W = [], [], []
    area = np.zeros(N)
    for k in range(3):
        i, j, o = T[:, k], T[:, (k + 1) % 3], T[:, (k + 2) % 3]
        a = V[i] - V[o]; b = V[j] - V[o]
        cr = np.linalg.norm(np.cross(a, b), axis=1)
        cot = (a * b).sum(1) / np.maximum(cr, 1e-12)
        I += [i, j]; J += [j, i]; W += [0.5 * cot, 0.5 * cot]
    A2 = np.linalg.norm(np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]), axis=1) / 2
    for k in range(3):
        np.add.at(area, T[:, k], A2 / 3)
    I = np.concatenate(I); J = np.concatenate(J); W = np.concatenate(W)
    W = np.clip(W, 0, 10)                     # 負的 cot 權重截掉（ARAP 穩定）
    Wm = sp.coo_matrix((W, (I, J)), shape=(N, N)).tocsr()
    L = sp.diags(np.asarray(Wm.sum(1)).ravel()) - Wm
    return L.tocsr(), np.maximum(area, 1e-6), Wm


def edge_graph(V, T):
    E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    E = np.unique(np.sort(E, 1), axis=0)
    w = np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1)
    N = len(V)
    return sp.coo_matrix((np.r_[w, w], (np.r_[E[:, 0], E[:, 1]], np.r_[E[:, 1], E[:, 0]])), shape=(N, N)).tocsr()


def geo_path(Gr, a, b):
    d, pr = dijkstra(Gr, indices=a, return_predecessors=True)
    p = [b]
    while p[-1] != a and p[-1] >= 0:
        p.append(pr[p[-1]])
    return p[::-1]


def chain_path(Gr, pts):
    out = [pts[0]]
    for a, b in zip(pts[:-1], pts[1:]):
        out += geo_path(Gr, a, b)[1:]
    return out


def boundary_loops(T):
    from collections import defaultdict
    E = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1)
    u, c = np.unique(E, axis=0, return_counts=True)
    adj = defaultdict(list)
    for a, b in u[c == 1]:
        adj[a].append(b); adj[b].append(a)
    seen, loops = set(), []
    for s in list(adj):
        if s in seen: continue
        lp = [s]; seen.add(s); prev, cur = None, s
        while True:
            nx = [n for n in adj[cur] if n != prev and n not in seen]
            if not nx: break
            prev, cur = cur, nx[0]; seen.add(cur); lp.append(cur)
        loops.append(lp)
    return loops


def split_loop(lp, V, a, b):
    """把閉合環在離 a、b 最近的兩個頂點切成兩段（都從 a 端開始）"""
    lp = list(lp)
    ia = int(np.argmin(np.linalg.norm(V[lp] - V[a], axis=1))); ib = int(np.argmin(np.linalg.norm(V[lp] - V[b], axis=1)))
    lp = lp[ia:] + lp[:ia]; ib = (ib - ia) % len(lp)
    s1 = lp[:ib + 1]; s2 = [lp[0]] + lp[ib:][::-1]
    return s1, s2


# ---------------------------------------------------------------------------------------------
# 特徵曲線（模板上的頂點鏈）
# ---------------------------------------------------------------------------------------------
def ict_curves(V, skinT):
    """ICT 拓樸：眼裂＝臉部網格的眼洞邊界環（上下眼皮各一段）；其餘用 iBUG 68 點的頂點走測地路徑"""
    lm = json.load(open("/gt/ict/FaceXModel/vertex_indices.json"))["idx_to_landmark_verts"]
    Gr = edge_graph(V, skinT)
    C = {}
    loops = boundary_loops(skinT)
    for side, (a, b) in (("R", (36, 39)), ("L", (45, 42))):
        cen = V[[lm[a], lm[b]]].mean(0)
        lp = min((l for l in loops if 30 < len(l) < 60), key=lambda l: np.linalg.norm(V[l].mean(0) - cen))
        s1, s2 = split_loop(lp, V, lm[a], lm[b])
        up, lo = (s1, s2) if V[s1, 2].mean() > V[s2, 2].mean() else (s2, s1)
        C["lid_up_" + side] = dict(idx=up, grp="eyes"); C["lid_lo_" + side] = dict(idx=lo, grp="eyes")
    P = lambda ks: chain_path(Gr, [lm[k] for k in ks])
    C["lip_up"] = dict(idx=P([48, 49, 50, 51, 52, 53, 54]), grp="lips")
    C["lip_lo"] = dict(idx=P([54, 55, 56, 57, 58, 59, 48]), grp="lips")
    C["mouth_line"] = dict(idx=P([48, 60, 61, 62, 63, 64, 54]), grp="mouth")
    C["nose_base"] = dict(idx=P([31, 32, 33, 34, 35]), grp="nose")
    C["bridge"] = dict(idx=P([27, 28, 29, 30]), grp="bridge")
    C["brow_R"] = dict(idx=P([17, 18, 19, 20, 21]), grp="brows")
    C["brow_L"] = dict(idx=P([22, 23, 24, 25, 26]), grp="brows")
    for k in C: C[k]["idx"] = np.array(C[k]["idx"], int)
    return C


# ---------------------------------------------------------------------------------------------
# 描線（2D 折線）→ 加密、查最近點
# ---------------------------------------------------------------------------------------------
def densify(P, step=1.0):
    P = np.asarray(P, float)
    if len(P) < 2: return P
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    if d[-1] < 1e-6: return P[:1]
    s = np.arange(0, d[-1] + 1e-9, step)
    return np.stack([np.interp(s, d, P[:, 0]), np.interp(s, d, P[:, 1])], 1)


def smooth_noise(n, step, rng, sig, ln):
    if n == 0 or sig <= 0: return np.zeros(n)
    w = rng.normal(size=n + 200)
    k = max(int(ln / step), 1)
    g = np.exp(-0.5 * (np.arange(-3 * k, 3 * k + 1) / k) ** 2)
    s = np.convolve(w, g, "same")[100:100 + n]
    return s / max(s.std(), 1e-9) * sig


def perturb_trace(P, rng, o):
    """模擬手描：整條法向偏移＋平滑起伏＋抖動"""
    Q = densify(P, 1.0)
    if len(Q) < 3: return Q
    t = np.gradient(Q, axis=0); t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    n = np.stack([-t[:, 1], t[:, 0]], 1)
    off = rng.normal(0, o["tr_off"]) + smooth_noise(len(Q), 1.0, rng, o["tr_smooth"], o["tr_len"]) + rng.normal(0, o["tr_white"], len(Q))
    return Q + n * off[:, None]


class Trace:
    """一條描線（某張照片、某條曲線）：可能分成好幾段（看不到的地方斷開）"""
    def __init__(self, runs):
        self.runs = [np.asarray(r, float) for r in runs if len(r) >= 4]
        pts, tan, end = [], [], []
        for r in self.runs:
            t = np.gradient(r, axis=0); t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
            e = np.zeros(len(r), bool); e[:3] = True; e[-3:] = True
            pts.append(r); tan.append(t); end.append(e)
        self.ok = len(pts) > 0
        if self.ok:
            self.P = np.vstack(pts); self.T = np.vstack(tan); self.E = np.concatenate(end); self.kd = cKDTree(self.P)

    def query(self, q, gate):
        d, j = self.kd.query(q)
        good = (d < gate) & ~self.E[j]
        n = np.stack([-self.T[j, 1], self.T[j, 0]], 1)
        return good, self.P[j], n


# ---------------------------------------------------------------------------------------------
# 剪影：照片遮罩 vs 目前網格投影遮罩
# ---------------------------------------------------------------------------------------------
def proj_mask(V, T, c, shape):
    import cv2
    uv = M.project(c, V)
    m = np.zeros(shape, np.uint8)
    pts = np.round((uv[T] - 0.5) * 16).astype(np.int32)     # 像素 k 中心在 k+0.5
    for tri in pts:                       # fillPoly 一次塞多個多邊形會用奇偶規則互相抵消 → 一個一個畫
        cv2.fillConvexPoly(m, tri, 1, lineType=cv2.LINE_8, shift=4)
    return m.astype(bool), uv


class SilTarget:
    def __init__(self, mask, roi=None):
        from scipy import ndimage as ndi
        import cv2
        m = mask.astype(np.uint8)
        if roi is not None: self.roi = roi
        else: self.roi = np.ones_like(mask, bool)
        er = cv2.erode(m, np.ones((3, 3), np.uint8))
        B = (m - er).astype(bool)
        self.B = B
        dist, ind = ndi.distance_transform_edt(~B, return_indices=True)
        self.ind = ind
        sm = ndi.gaussian_filter(m.astype(float), 1.5)
        gy, gx = np.gradient(sm)
        self.gx, self.gy = -gx, -gy          # 往外（遮罩外）的方向
        self.shape = mask.shape

    def query(self, uv, gate):
        H, W = self.shape
        ui = np.clip(np.round(uv[:, 0] - 0.5).astype(int), 0, W - 1); vi = np.clip(np.round(uv[:, 1] - 0.5).astype(int), 0, H - 1)
        by, bx = self.ind[0][vi, ui], self.ind[1][vi, ui]
        p = np.stack([bx + 0.5, by + 0.5], 1)
        n = np.stack([self.gx[by, bx], self.gy[by, bx]], 1)
        nn = np.linalg.norm(n, axis=1)
        n = n / np.maximum(nn, 1e-9)[:, None]
        d = np.linalg.norm(p - uv, axis=1)
        good = (d < gate) & (nn > 1e-4) & self.roi[by, bx]
        return good, p, n


def mesh_contour_verts(V, T, c, shape, cand):
    """目前網格在相機 c 下的外輪廓頂點（候選集合 cand 內、投影落在網格投影遮罩邊上 1 px 內）"""
    from scipy import ndimage as ndi
    import cv2
    m, uv = proj_mask(V, T, c, shape)
    er = cv2.erode(m.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    B = m & ~er
    dist = ndi.distance_transform_edt(~B)
    H, W = shape
    q = uv[cand]
    ui = np.clip(np.floor(q[:, 0]).astype(int), 0, W - 1); vi = np.clip(np.floor(q[:, 1]).astype(int), 0, H - 1)
    inside = (q[:, 0] >= 0) & (q[:, 0] < W) & (q[:, 1] >= 0) & (q[:, 1] < H)
    return cand[inside & (dist[vi, ui] <= 1.0)]


# ---------------------------------------------------------------------------------------------
# 相機
# ---------------------------------------------------------------------------------------------
def rodrigues(w):
    th = np.linalg.norm(w)
    if th < 1e-12: return np.eye(3)
    k = w / th; K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(th) * K + (1 - math.cos(th)) * K @ K


def fit_cam(c0, X, rows):
    """rows：idx、n(m×2)、cval(m)、w(m) → 解弱透視相機（旋轉、縮放、平移）"""
    idx, n, cv, w = rows
    if len(idx) < 8: return c0
    P = X[idx] - C0
    def f(p):
        R = rodrigues(p[:3]) @ c0["R"]; s = c0["s"] * math.exp(p[3]); t = c0["t"] + p[4:6]
        uv = s * (P @ R.T)[:, :2] + t
        return w * ((n * uv).sum(1) - cv)
    r = least_squares(f, np.zeros(6), method="lm", max_nfev=200)
    p = r.x
    return dict(c0, R=rodrigues(p[:3]) @ c0["R"], s=c0["s"] * math.exp(p[3]), t=c0["t"] + p[4:6])


# ---------------------------------------------------------------------------------------------
# 求解器：橡皮布（位移雙調和）／ARAP＋投影約束（線性）
# ---------------------------------------------------------------------------------------------
class Solver:
    def __init__(self, V0, T, o):
        self.V0 = V0.copy(); self.T = T; self.N = N = len(V0); self.o = o
        L, area, Wm = cot_laplacian(V0, T)
        self.L, self.area, self.Wm = L, area, Wm
        Minv = sp.diags(1.0 / area)
        Q = (L.T @ Minv @ L).tocsr()
        Q = Q / np.median(np.abs(Q.diagonal()))      # 正規化（讓 lam_b 的大小好調）
        self.Q3 = sp.block_diag([Q, Q, Q]).tocsr()
        Ln = L / np.median(L.diagonal())
        self.Ln = Ln.tocsr(); self.L3 = sp.block_diag([self.Ln] * 3).tocsr()
        Wc = Wm.tocoo(); m = Wc.row < Wc.col
        self.ei, self.ej, self.ew = Wc.row[m], Wc.col[m], Wc.data[m] / np.median(L.diagonal())
        self.Rot = np.tile(np.eye(3), (N, 1, 1))

    def arap_rhs(self, X):
        o = self.V0; i, j, w = self.ei, self.ej, self.ew
        if X is not None:
            e0 = o[i] - o[j]; e1 = X[i] - X[j]
            S = np.zeros((self.N, 3, 3))
            outer = w[:, None, None] * e0[:, :, None] * e1[:, None, :]
            np.add.at(S, i, outer); np.add.at(S, j, outer)
            U, _, Vt = np.linalg.svd(S)
            R = np.einsum("nji,nkj->nik", Vt, U)
            d = np.linalg.det(R)
            Vt2 = Vt.copy(); Vt2[d < 0, 2, :] *= -1
            R = np.einsum("nji,nkj->nik", Vt2, U)
            self.Rot = R
        R = self.Rot
        e0 = o[i] - o[j]
        r = 0.5 * np.einsum("nab,nb->na", R[i] + R[j], e0) * w[:, None]
        b = np.zeros((self.N, 3))
        np.add.at(b, i, r); np.add.at(b, j, -r)
        return b.T.ravel()

    def solve(self, rows_by_view, cams, X):
        N = self.N; o = self.o
        Ar, rr = [], []
        for v, (idx, n, cv, w) in rows_by_view.items():
            if len(idx) == 0: continue
            c = cams[v]; R2 = c["R"][:2]
            coef = c["s"] * (n @ R2) * w[:, None]                     # m×3
            rhs = w * (cv - (n * c["t"]).sum(1) + c["s"] * (n @ R2 @ C0))
            m = len(idx); rows = np.repeat(np.arange(m), 3)
            cols = (np.tile(np.arange(3), m) * N + np.repeat(idx, 3))
            Ar.append(sp.coo_matrix((coef.ravel(), (rows, cols)), shape=(m, 3 * N))); rr.append(rhs)
        A = sp.vstack(Ar).tocsr(); r = np.concatenate(rr)
        x0 = self.V0.T.ravel()
        K = o["lam_b"] * self.Q3 + o["eps"] * sp.identity(3 * N) + A.T @ A
        b = o["lam_b"] * (self.Q3 @ x0) + o["eps"] * x0 + A.T @ r
        if o.get("lam_m", 0) > 0:          # 膜（一次 Laplacian）項：沒約束的地方位移不會線性外插變大
            K = K + o["lam_m"] * self.L3
            b = b + o["lam_m"] * (self.L3 @ x0)
        if o["mode"] == "arap":
            K = K + o["lam_a"] * self.L3
            b = b + o["lam_a"] * self.arap_rhs(X)
        x = spl.spsolve(K.tocsc(), b)
        return x.reshape(3, N).T


# ---------------------------------------------------------------------------------------------
# 一次重建（標準答案或主角共用）
# ---------------------------------------------------------------------------------------------
def gather_rows(X, Tm, cams, traces, curves, sils, sil_cand, pts, o, gate, shape):
    rows = {}
    stat = dict(curve=0, sil=0, pt=0)
    for v in cams:
        c = cams[v]
        I, Nn, Cv, W = [], [], [], []
        uv = M.project(c, X)
        for cname, cu in curves.items():
            tr = traces.get((cname, v))
            if tr is None or not tr.ok: continue
            idx = cu["idx"]
            good, p, n = tr.query(uv[idx], gate)
            if good.sum() == 0: continue
            I.append(idx[good]); Nn.append(n[good]); Cv.append((n[good] * p[good]).sum(1)); W.append(np.full(good.sum(), 1.0 / o["sig_curve"]))
            stat["curve"] += int(good.sum())
        if v in sils:
            cand = mesh_contour_verts(X, Tm, c, shape, sil_cand)
            good, p, n = sils[v].query(uv[cand], gate)
            if good.sum():
                g = cand[good]
                I.append(g); Nn.append(n[good]); Cv.append((n[good] * p[good]).sum(1))
                W.append(np.full(good.sum(), o["w_sil_n"] / o["sig_sil"])); stat["sil"] += int(good.sum())
        for (vi, uvo, sg) in pts.get(v, []):
            sg = o["sig_pt"] or sg
            for nn in ((1.0, 0.0), (0.0, 1.0)):
                I.append(np.array([vi])); Nn.append(np.array([nn])); Cv.append(np.array([nn[0] * uvo[0] + nn[1] * uvo[1]])); W.append(np.array([1.0 / sg]))
            stat["pt"] += 1
        if I:
            rows[v] = (np.concatenate(I), np.vstack(Nn), np.concatenate(Cv), np.concatenate(W))
    return rows, stat


def fit_affine(V0, Tm, cams, traces, curves, sils, sil_cand, pts, o, shape, n_it=5):
    """地圖接合的第一步：整體仿射（12 參數）把模板先拉到大致位置（＝趨勢面），之後才做局部橡皮布"""
    A = np.eye(3); t = np.zeros(3)
    X = V0.copy(); c0 = V0.mean(0)
    for it in range(n_it):
        rows, _ = gather_rows(X, Tm, cams, traces, curves, sils, sil_cand, pts, o, o["gate0"], shape)
        Ar, rr = [], []
        for v, (idx, n, cv, w) in rows.items():
            c = cams[v]; R2 = c["R"][:2]
            coef = c["s"] * (n @ R2) * w[:, None]                                  # m×3（對 x_i）
            rhs = w * (cv - (n * c["t"]).sum(1) + c["s"] * (n @ R2 @ C0)) - coef @ c0
            vh = np.c_[V0[idx] - c0, np.ones(len(idx))]                                 # x_i = A v_i + t → 對 [A|t] 每列
            Ar.append(np.einsum("mk,mj->mkj", coef, vh).reshape(len(idx), 12)); rr.append(rhs)
        Am = np.vstack(Ar); r = np.concatenate(rr)
        reg = float(o.get("aff_reg", 1e4))                                            # 輕微拉回單位仿射（避免少約束時亂剪切）
        p0 = np.c_[np.eye(3), np.zeros(3)].ravel()
        sol = np.linalg.solve(Am.T @ Am + reg * np.diag([1, 1, 1, 0] * 3), Am.T @ r + reg * np.diag([1, 1, 1, 0] * 3) @ p0)
        P = sol.reshape(3, 4); A, t = P[:, :3], P[:, 3]
        X = (V0 - c0) @ A.T + t + c0
        if o.get("cam_iters") and not o.get("truecam") and it >= 1:
            rows, _ = gather_rows(X, Tm, cams, traces, curves, sils, sil_cand, pts, o, o["gate0"], shape)
            for v in rows: cams[v] = fit_cam(cams[v], X, rows[v])
    return X, A, t, cams


def reconstruct(V0, Tm, cams0, traces, curves, sils, sil_cand, pts, o, shape=(1408, 1408), log=None):
    cams = {v: dict(c) for v, c in cams0.items()}
    if o.get("affine"):
        V0, A_, t_, cams = fit_affine(V0, Tm, cams, traces, curves, sils, sil_cand, pts, o, shape)
        if log: log("    整體仿射：縮放 %s，平移 %s mm" % (np.round(np.linalg.svd(A_)[1], 3), np.round(t_ + (A_ - np.eye(3)) @ V0.mean(0) * 0, 1)))
    S = Solver(V0, Tm, o)
    X = V0.copy()
    hist = []
    if o.get("pre_cam") and not o.get("affine"):              # 主角：模板跟舊相機的座標不一致 → 先只用固定點把相機對到模板
        rows, st = gather_rows(X, Tm, cams, {}, {}, {}, sil_cand, pts, o, 1e9, shape)
        for v in rows: cams[v] = fit_cam(cams[v], X, rows[v])
    for it in range(o["iters"]):
        gate = o["gate0"] if it < 3 else o["gate1"]
        rows, st = gather_rows(X, Tm, cams, traces, curves, sils, sil_cand, pts, o, gate, shape)
        if o["cam_iters"] and it >= 1 and not o.get("truecam"):
            for v in rows:
                cams[v] = fit_cam(cams[v], X, rows[v])
            rows, st = gather_rows(X, Tm, cams, traces, curves, sils, sil_cand, pts, o, gate, shape)
        if o.get("huber", 0) > 0 and it >= 3:          # 穩健權重（Huber）：殘差超過 k 個 σ 的約束降權，壓住描錯／剪影對錯
            for v in list(rows):
                idx, n, cv, w = rows[v]
                r = np.abs((n * M.project(cams[v], X[idx])).sum(1) - cv) * w          # 以 σ 為單位
                rows[v] = (idx, n, cv, w * np.sqrt(np.minimum(1.0, o["huber"] / np.maximum(r, 1e-9))))
        Xn = S.solve(rows, cams, X)
        dx = float(np.sqrt(((Xn - X) ** 2).sum(1)).max()); X = Xn
        # 殘差（px）
        res = []
        for v, (idx, n, cv, w) in rows.items():
            c = cams[v]; uv = M.project(c, X[idx]); res.append(np.abs((n * uv).sum(1) - cv))
        res = np.concatenate(res)
        hist.append(dict(it=it, gate=gate, dx=round(dx, 3), res_med=round(float(np.median(res)), 3), **st))
        if log: log("    輪 %2d：門檻 %4.1f px，最大移動 %.2f mm，殘差中位數 %.2f px，曲線 %d／剪影 %d／點 %d 條約束" % (it, gate, dx, np.median(res), st["curve"], st["sil"], st["pt"]))
    return X, cams, hist, V0


def gauge_align(X, gidx, gpts):
    """把重建網格用 gauge 點（眼角、鼻翼、嘴角、鼻下點）相似對齊到模型座標（跟標準答案同一套規則；只用重建＋模型）"""
    s, R, t = F.umeyama(X[gidx], gpts)
    return (s * (R @ X.T)).T + t



# ---------------------------------------------------------------------------------------------
# 簡易軟體算圖（正交、z-buffer、蘭伯特＋一點環境光），畫示意圖用
# ---------------------------------------------------------------------------------------------
def view_R(yaw):
    """yaw 度：0＝正面（看 −Y 方向往回看臉），90＝從角色右側看。回傳 3×3：列 0＝畫面右、列 1＝畫面下、列 2＝朝相機外"""
    return F.R_FRONT @ F.rot_z(math.radians(yaw))


def render(V, T, yaw=0.0, center=None, mmpp=0.25, size=(600, 600), col=None, light=(-0.4, -0.5, 0.75), bg=(186, 186, 188)):
    R = view_R(yaw)
    c = V.mean(0) if center is None else np.asarray(center, float)
    P = (V - c) @ R.T
    W, H = size
    u = P[:, 0] / mmpp + W / 2; v = P[:, 1] / mmpp + H / 2; z = -P[:, 2]      # z 大＝靠近相機
    zb = np.full((H, W), -np.inf); img = np.zeros((H, W, 3)); img[:] = bg
    vn = M.vert_normals(P, T)
    if np.mean(vn[:, 2]) > 0: vn = -vn                     # 讓朝相機的法線 z<0
    L = np.array(light, float); L[2] = -abs(L[2]); L /= np.linalg.norm(L)
    vsh = np.clip(vn @ L, 0, 1) * 0.75 + 0.25
    if col is None: col = np.tile([205.0, 200.0, 192.0], (len(V), 1))
    col = np.asarray(col, float) * vsh[:, None]
    for k, t in enumerate(T):
        uu, vv = u[t], v[t]
        x0, x1 = int(max(np.floor(uu.min()), 0)), int(min(np.ceil(uu.max()), W - 1))
        y0, y1 = int(max(np.floor(vv.min()), 0)), int(min(np.ceil(vv.max()), H - 1))
        if x1 < x0 or y1 < y0: continue
        X, Y = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        den = (vv[1] - vv[2]) * (uu[0] - uu[2]) + (uu[2] - uu[1]) * (vv[0] - vv[2])
        if abs(den) < 1e-9: continue
        w1 = ((vv[1] - vv[2]) * (X - uu[2]) + (uu[2] - uu[1]) * (Y - vv[2])) / den
        w2 = ((vv[2] - vv[0]) * (X - uu[2]) + (uu[0] - uu[2]) * (Y - vv[2])) / den
        w3 = 1 - w1 - w2
        m = (w1 >= 0) & (w2 >= 0) & (w3 >= 0)
        if not m.any(): continue
        zz = w1 * z[t[0]] + w2 * z[t[1]] + w3 * z[t[2]]
        sub = zb[y0:y1 + 1, x0:x1 + 1]
        upd = m & (zz > sub)
        if not upd.any(): continue
        sub[upd] = zz[upd]
        cc = (w1[..., None] * col[t[0]] + w2[..., None] * col[t[1]] + w3[..., None] * col[t[2]])
        img[y0:y1 + 1, x0:x1 + 1][upd] = cc[upd]
    to_px = lambda X: np.stack([((X - c) @ R.T)[:, 0] / mmpp + W / 2, ((X - c) @ R.T)[:, 1] / mmpp + H / 2], 1)
    return np.clip(img, 0, 255).astype(np.uint8), zb, to_px

# ---------------------------------------------------------------------------------------------
# 標準答案
# ---------------------------------------------------------------------------------------------
_TM = {}


def template_ict():
    if not _TM:
        D = np.load(os.path.join(G.GTW, "heads", "m00.npz"))
        V = D["V"].astype(float); T = D["T"]; TP = D["TP"]; skinT = D["skinT"]
        ns = int(skinT.max()) + 1
        curves = ict_curves(V[:ns], skinT)
        lm = json.load(open("/gt/ict/FaceXModel/vertex_indices.json"))["idx_to_landmark_verts"]
        # 剪影候選：臉部區（face part 0..9408），排除眼洞邊界附近
        face_v = np.unique(T[TP == "face"])
        pz = V[[lm[36], lm[39], lm[42], lm[45]], 2].mean()
        cand = face_v[(V[face_v, 2] > V[lm[8], 2] - 25) & (V[face_v, 2] < pz + 45)]
        evl = np.unique(np.concatenate([curves[k]["idx"] for k in curves if k.startswith("lid")]))
        _TM.update(V=V, T=T, TP=TP, skinT=skinT, ns=ns, curves=curves, cand=cand, lm=lm, evl=evl)
    return _TM


def point_vertex_map(Vs, mp, names):
    out = {}
    for n in names:
        if n in mp["points"]:
            x = np.array(mp["points"][n]["xyz"], float)
            out[n] = int(np.argmin(np.linalg.norm(Vs - x, axis=1)))
    return out


def make_traces_gt(h, case, curves, o, rng):
    H = G.load_head(h)
    Vt = H["V"]
    tr = {}
    vis_count = {}
    for v in F.VIEWS:
        c = case["cams_true"][v]
        fwd = -c["R"][2]
        Nt = M.vert_normals(Vt, H["skinT"])
        for cname, cu in curves.items():
            idx = cu["idx"]
            X = Vt[idx]
            vis = G.ray_visible(Vt, H["skinT"], X, c) & ((Nt[idx] @ fwd) > 0.05)
            if cu["grp"] == "eyes":       # 眼洞邊界：法線不可靠，只看遮擋＋整條朝向
                vis = G.ray_visible(Vt, H["skinT"], X, c)
            uv = G.proj(c, X)
            runs, cur = [], []
            for k in range(len(idx)):
                if vis[k]: cur.append(uv[k])
                elif cur: runs.append(cur); cur = []
            if cur: runs.append(cur)
            runs = [perturb_trace(np.array(r), rng, o) for r in runs if len(r) >= 3]
            t = Trace(runs)
            if t.ok:
                tr[(cname, v)] = t; vis_count[(cname, v)] = int(vis.sum())
    return tr, vis_count


def label_points(lab, vmap, views=F.VIEWS):
    pts = {v: [] for v in views}
    for n, p in lab["points"].items():
        if p["type"] != "fixed" or n not in vmap: continue
        for v in views:
            ob = p["obs"].get(v)
            if ob is None: continue
            sg = float(ob[2]) if len(ob) > 2 and ob[2] else 7.6
            pts[v].append((vmap[n], (float(ob[0]), float(ob[1])), sg / math.sqrt(2) if False else sg))
    return pts


def curve_err(X, curves, Vtrue_aligned):
    """曲線上的誤差：重建曲線頂點 → 真值 3D 曲線（折線）的距離 mm"""
    out = {}
    allv = []
    for k, cu in curves.items():
        idx = cu["idx"]
        P = Vtrue_aligned[idx]
        Pd = []
        for a, b in zip(P[:-1], P[1:]):
            for t in np.linspace(0, 1, 12, endpoint=False): Pd.append(a + (b - a) * t)
        Pd.append(P[-1]); kd = cKDTree(np.array(Pd))
        d, _ = kd.query(X[idx])
        out[k] = round(float(np.median(d)), 3); allv.append(d)
    a = np.concatenate(allv)
    return dict(med=round(float(np.median(a)), 3), p90=round(float(np.quantile(a, 0.9)), 3), per=out)


def run_gt_head(args):
    h, o = args
    t0 = time.time()
    TM = template_ict()
    V, T, ns = TM["V"], TM["T"], TM["ns"]
    case = M.gt_case(h)
    rng = np.random.default_rng(zlib.crc32(("featcurve|%s" % h).encode()))
    curves = {k: c for k, c in TM["curves"].items() if c["grp"] in o["curves"].split(",")}
    traces, viscount = make_traces_gt(h, case, curves, o, rng)
    sils = {}
    for v in o["sil"].split(","):
        if v: sils[v] = SilTarget(M.silhouette_mask(case["imgs"][v], case["bg"]))
    vmap = point_vertex_map(V[:ns], case["mp"], M.FIXED)
    pts = label_points(case["lab"], vmap)
    cams0 = case["cams"]
    if case.get("cam_mode") == "true" and not o.get("refit_true"):
        o = dict(o, cam_iters=0)                      # 真相機（FM_CAM=true）：相機已知，不重解
    if o.get("truecam"):
        # 真相機換到模型座標：X_truth = sim⁻¹(X_model)
        s_, R_, t_ = case["sim"]
        cams0 = {}
        for v, c in case["cams_true"].items():
            R = c["R"] @ R_.T / 1.0
            # u = s (R_true (Xt - C0)) + t，Xt = R_ᵀ (Xm - t_)/s_  →  u = (s/s_) R_true R_ᵀ (Xm - t_ - s_ R_ C0) + t
            cs = c["s"] / s_
            shift = t_ + s_ * (R_ @ C0) - C0          # Xm - t_ - s_ R_ C0 = (Xm - C0) - shift
            cams0[v] = dict(R=R, s=cs, t=c["t"] - cs * (R @ shift)[:2])
    Tm = T[np.isin(np.arange(len(T)), np.flatnonzero(np.isin(TM["TP"], ["face", "head"])))]
    Xs, cams, hist, _ = reconstruct(V[:ns], TM["skinT"], cams0, traces, curves, sils, TM["cand"], pts, o, log=(lambda m: print(h, m, flush=True)) if o.get("verbose") else None)
    # gauge 對齊（只用重建＋模型）
    if case.get("cam_mode", "audit") != "true":      # 相機是估的 → 結果用 gauge 點對齊到模型座標（跟真值同一套規則）；真相機時座標本來就對
        gn = [n for n in F.GAUGE if n in vmap]
        Xs = gauge_align(Xs, [vmap[n] for n in gn], np.array([case["mp"]["points"][n]["xyz"] for n in gn]))
    Vr = full_from_skin(V, TM, Xs)
    Tr = T[np.isin(TM["TP"], ["face", "head", "eyeL", "eyeR"])]
    ev = M.evaluate(Vr, Tr, case, label=o["mode"])
    Va, _ = M.head_aligned(h, case["sim"])
    ce = curve_err(Xs, curves, Va[:ns])
    ce0 = curve_err(V[:ns], curves, Va[:ns])
    fv = np.arange(min(9409, ns)); zp_ = case["dm"].zp
    fv = fv[(Va[fv, 2] > zp_ - 120) & (Va[fv, 2] < zp_ + 50) & (np.abs(Va[fv, 0]) < 60) & (Va[fv, 1] > Va[fv, 1].max() - 60)]
    dv1 = np.linalg.norm(Xs[fv] - Va[fv], axis=1); dv0 = np.linalg.norm(V[fv] - Va[fv], axis=1)
    ev.update(vert_med=round(float(np.median(dv1)), 3), vert_p90=round(float(np.quantile(dv1, .9)), 3),
              model_vert_med=round(float(np.median(dv0)), 3), model_vert_p90=round(float(np.quantile(dv0, .9)), 3))
    ev.update(curve_med=ce["med"], curve_p90=ce["p90"], curve_per=ce["per"], model_curve_med=ce0["med"], model_curve_p90=ce0["p90"],
              hist=hist[-1], secs=round(time.time() - t0, 1), nvis=len(viscount))
    if o.get("_want"):
        return dict(h=h, ev=ev, case=case, traces=traces, curves=curves, Xs=Xs, Vr=Vr, Va=Va, pts=pts, cams=cams, sils=sils, TM=TM)
    return h, ev, (Vr if h in ("t01", "v01") else None)


def full_from_skin(V, TM, Xs):
    Vr = V.copy(); ns = TM["ns"]
    D = Xs - V[:ns]
    Vr[:ns] = Xs
    # 眼球：跟著眼皮環平均位移平移；其他（牙齒、口腔）：跟著唇線平均位移
    for part, side in (("eyeL", "L"), ("eyeR", "R")):
        vi = np.unique(TM["T"][TM["TP"] == part])
        ring = np.concatenate([TM["curves"]["lid_up_" + side]["idx"], TM["curves"]["lid_lo_" + side]["idx"]]) if ("lid_up_" + side) in TM["curves"] else None
        if ring is None: continue
        # ICT 的 L／R 命名：eyeL = 本人左 = 英雄座標 −X；眼皮環用 X 正負判斷
        cen = V[vi].mean(0)
        best = min(("R", "L"), key=lambda s: np.linalg.norm(V[np.concatenate([TM["curves"]["lid_up_" + s]["idx"]])].mean(0) - cen))
        ring = np.concatenate([TM["curves"]["lid_up_" + best]["idx"], TM["curves"]["lid_lo_" + best]["idx"]])
        Vr[vi] = V[vi] + D[ring].mean(0)
    rest = np.setdiff1d(np.arange(ns, len(V)), np.unique(TM["T"][np.isin(TM["TP"], ["eyeL", "eyeR"])]))
    if len(rest):
        Vr[rest] = V[rest] + D[TM["curves"]["mouth_line"]["idx"]].mean(0)
    return Vr


def cmd_gt(a):
    import multiprocessing as mp_
    o = dict(DEF); o.update(parse_opts(a.get("opts", ""))); o["mode"] = a.get("mode", o["mode"])
    st = a.get("set", "tune")
    heads = a["heads"].split(",") if a.get("heads") else (M.HEADS_TUNE if st == "tune" else M.HEADS_TEST if st == "test" else M.HEADS_TUNE + M.HEADS_TEST)
    tag = a.get("tag", o["mode"])
    od = os.path.join(OUT, "gt"); os.makedirs(od, exist_ok=True)
    print("相機模式 FM_CAM=%s" % os.environ.get("FM_CAM", "true"))
    print("featcurve gt：%s，頭 %s，參數 %s" % (tag, ",".join(heads), json.dumps({k: o[k] for k in o}, ensure_ascii=False)), flush=True)
    t0 = time.time()
    with mp_.Pool(min(len(heads), int(a.get("procs", 6)))) as pool:
        res = pool.map(run_gt_head, [(h, o) for h in heads])
    rows = []
    for h, ev, Vr in res:
        rows.append(ev)
        print("  %s 固定 %.2f/%.2f 中線 %.2f 面 %.2f/%.2f/%.2f 曲線 %.2f/%.2f（模型 %.2f/%.2f）[%ss]" % (
            h, ev["fixed_med"], ev["fixed_p90"], ev["mid_rms"], ev["surf_med"], ev["surf_p90"], ev["surf_rms"],
            ev["curve_med"], ev["curve_p90"], ev["model_curve_med"], ev["model_curve_p90"], ev["secs"]), flush=True)
        if Vr is not None:
            np.savez_compressed(os.path.join(od, "mesh_%s_%s.npz" % (tag, h)), V=Vr.astype(np.float32))
    s = M.summarize(rows)
    s["curve_med"] = round(float(np.mean([r["curve_med"] for r in rows])), 3); s["curve_p90"] = round(float(np.mean([r["curve_p90"] for r in rows])), 3)
    s["model_curve_med"] = round(float(np.mean([r["model_curve_med"] for r in rows])), 3); s["model_curve_p90"] = round(float(np.mean([r["model_curve_p90"] for r in rows])), 3)
    for k in ("vert_med", "vert_p90", "model_vert_med", "model_vert_p90"):
        s[k] = round(float(np.mean([r[k] for r in rows])), 3)
    line = M.fmt_row(tag, s) + "  | 曲線 %.2f／P90 %.2f（模型 %.2f／%.2f）| 臉頂點 %.2f／P90 %.2f（模型 %.2f／%.2f）" % (
        s["curve_med"], s["curve_p90"], s["model_curve_med"], s["model_curve_p90"], s["vert_med"], s["vert_p90"], s["model_vert_med"], s["model_vert_p90"])
    print(line, flush=True)
    with open(os.path.join(od, "summary.txt"), "a", encoding="utf-8") as f:
        f.write("%s [%s][cam=%s] %s 參數 %s\n" % (time.strftime("%m-%d %H:%M"), st, os.environ.get("FM_CAM", "true"), line, json.dumps(parse_opts(a.get("opts", "")), ensure_ascii=False)))
    M.jsave(dict(tag=tag, set=st, opts=o, summary=s, rows=rows), os.path.join(od, "%s_%s.json" % (tag, st)))
    print("完成 %.0f 秒" % (time.time() - t0))


# ---------------------------------------------------------------------------------------------
# 主角：MPFB 頭（01-hero.glb 的 body，焊接 UV 縫）＋照片半自動描線（投影模板曲線 → 沿法向找邊緣＋動態規劃）
# ---------------------------------------------------------------------------------------------
HERO_DZ = -12.4      # 舊 model_points（相機座標系）→ 現在 01-hero.glb 的臉：眼、鼻翼、嘴角平均低 12.4 mm（只用來找對應頂點）


def hero_template():
    Mg = M.read_glb(os.path.join(M.HERO, "01-hero.glb"))
    name = next((k for k in Mg if k.lower().endswith("body")), "base")
    V, T = Mg[name]; V = M.gl_to_model(V)
    keep = V[:, 2] > 1597.5 - 260; T = T[keep[T].all(1)]
    P = np.round(V, 2); uq, inv = np.unique(P, axis=0, return_inverse=True); inv = inv.ravel()
    Tw = inv[T]; Tw = Tw[(Tw[:, 0] != Tw[:, 1]) & (Tw[:, 1] != Tw[:, 2]) & (Tw[:, 0] != Tw[:, 2])]
    u = np.unique(Tw); remap = -np.ones(len(uq), int); remap[u] = np.arange(len(u))
    Vw = uq[u]; Tw = remap[Tw]
    mp = json.load(open(os.path.join(M.HERO, "model_points.json"), encoding="utf-8"))
    sh = np.array([0, 0, HERO_DZ])
    near = lambda x: int(np.argmin(np.linalg.norm(Vw - (np.asarray(x, float) + sh), axis=1)))
    vmap = {n: near(p["xyz"]) for n, p in mp["points"].items()}
    # 眼角：用 eyeocc（貼在眼裂上的遮擋片）的邊界環，環上 x 最大／最小＝內外眼角
    Vo, To = Mg["hero01_eyeocc"]; Vo = M.gl_to_model(Vo)
    Po = np.round(Vo, 2); uo, io = np.unique(Po, axis=0, return_inverse=True); To = io.ravel()[To]
    Gr = edge_graph(Vw, Tw)
    curves = {}
    for lp in boundary_loops(To):
        if len(lp) < 15: continue
        L = uo[lp]; side = "R" if L[:, 0].mean() > 0 else "L"
        sg = 1 if side == "R" else -1
        ring = []
        for x in L:
            j = int(np.argmin(np.linalg.norm(Vw - x, axis=1)))
            if not ring or ring[-1] != j: ring.append(j)
        if ring[0] == ring[-1]: ring = ring[:-1]
        xo = Vw[ring, 0] * sg
        a, b = ring[int(np.argmax(xo))], ring[int(np.argmin(xo))]          # 外、內眼角
        vmap["eye_out_" + side], vmap["eye_in_" + side] = a, b
        # 環上相鄰頂點不一定相連 → 用測地路徑補成連續鏈
        full = chain_path(Gr, ring + [ring[0]])[:-1]
        s1, s2 = split_loop(full, Vw, a, b)
        up, lo = (s1, s2) if Vw[s1, 2].mean() > Vw[s2, 2].mean() else (s2, s1)
        curves["lid_up_" + side] = dict(idx=np.array(up), grp="eyes"); curves["lid_lo_" + side] = dict(idx=np.array(lo), grp="eyes")
    P_ = lambda ks: np.array(chain_path(Gr, [vmap[k] for k in ks]), int)
    curves["lip_up"] = dict(idx=P_(["mouth_R", "ls", "mouth_L"]), grp="lips")
    curves["lip_lo"] = dict(idx=P_(["mouth_R", "li", "mouth_L"]), grp="lips")
    curves["mouth_line"] = dict(idx=P_(["mouth_R", "sto", "mouth_L"]), grp="mouth")
    curves["nose_base"] = dict(idx=P_(["ala_R", "sn", "ala_L"]), grp="nose")
    curves["bridge"] = dict(idx=P_(["nasion", "prn"]), grp="bridge")
    return dict(V=Vw, T=Tw, vmap=vmap, curves=curves, mp=mp, glbV=V)


def snap_trace(img_gray, uv, R=10, lam=0.6, step=2.0):
    """沿法向 ±R px 找最強邊緣（方向導數），動態規劃讓偏移平滑 → 描線折線"""
    from scipy import ndimage as ndi
    Q = densify(uv, step)
    if len(Q) < 4: return Q, np.zeros(len(Q))
    t = np.gradient(Q, axis=0); t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    n = np.stack([-t[:, 1], t[:, 0]], 1)
    offs = np.arange(-R, R + 0.01, 0.5)
    S = np.zeros((len(Q), len(offs)))
    for k, d in enumerate(offs):
        p1 = Q + n * (d + 0.75); p0 = Q + n * (d - 0.75)
        g1 = ndi.map_coordinates(img_gray, [p1[:, 1] - 0.5, p1[:, 0] - 0.5], order=1, mode="nearest")
        g0 = ndi.map_coordinates(img_gray, [p0[:, 1] - 0.5, p0[:, 0] - 0.5], order=1, mode="nearest")
        S[:, k] = np.abs(g1 - g0)
    S = S / max(np.quantile(S, 0.95), 1e-6)
    # DP（最大化邊緣強度 − lam·|偏移變化|）
    D = np.abs(offs[:, None] - offs[None, :]) * lam
    acc = S[0].copy(); back = np.zeros((len(Q), len(offs)), int)
    for i in range(1, len(Q)):
        c = acc[None, :] - D
        back[i] = np.argmax(c, 1); acc = S[i] + c[np.arange(len(offs)), back[i]]
    k = int(np.argmax(acc)); path = [k]
    for i in range(len(Q) - 1, 0, -1):
        k = back[i, k]; path.append(k)
    path = path[::-1]
    off = offs[path]
    return Q + n * off[:, None], off


def hero_inputs(o, TMh, cams, Xcur=None, R=10):
    from PIL import Image
    from scipy import ndimage as ndi
    case = M.hero_case()
    V, T = TMh["V"], TMh["T"]
    traces, info = {}, {}
    grps = o["curves"].split(",")
    for v in F.VIEWS:
        c = dict(cams[v], persp=False)
        g = ndi.gaussian_filter(case["imgs"][v].mean(2), 1.2)
        Nv = M.vert_normals(V, T); fwd = -c["R"][2]
        for cname, cu in TMh["curves"].items():
            if cu["grp"] not in grps: continue
            idx = cu["idx"]
            if cu["grp"] == "eyes":       # 眼皮邊緣頂點在眼窩邊上，法線／遮擋不可靠 → 只看是不是近側眼
                sx = 1 if cname.endswith("_R") else -1
                vis = np.full(len(idx), fwd[0] * sx > -0.6)
            else:
                vis = G.ray_visible(V, T, V[idx], c, tol=1.5) & ((Nv[idx] @ fwd) > 0.1)
            uv = M.project(c, V[idx]) if Xcur is None else M.project(c, Xcur[idx])
            runs, cur = [], []
            for k in range(len(idx)):
                if vis[k]: cur.append(uv[k])
                elif cur: runs.append(cur); cur = []
            if cur: runs.append(cur)
            out = []
            for r in runs:
                if len(r) < 3: continue
                q, off = snap_trace(g, np.array(r), R=R)
                out.append(q); info[(cname, v)] = round(float(np.median(np.abs(off))), 2)
            t = Trace(out)
            if t.ok: traces[(cname, v)] = t
    return case, traces, info


def hero_mask(img):
    """主角照片前景：背景是淺灰漸層 → 每列用左右邊 40 px 的中位色當背景，色差 > 28 → 最大塊＋補洞"""
    import cv2
    bgL = np.median(img[:, :40], 1); bgR = np.median(img[:, -40:], 1)
    W = img.shape[1]; a = (np.arange(W) / (W - 1))[None, :, None]
    bg = bgL[:, None, :] * (1 - a) + bgR[:, None, :] * a
    m = (np.abs(img - bg).sum(2) > 28).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    if n > 1: m = (lab == 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))).astype(np.uint8)
    nb, lb = cv2.connectedComponents((1 - m).astype(np.uint8), connectivity=4)      # 背景塊：碰到畫面邊的才是真背景，其他是洞
    edge = np.unique(np.concatenate([lb[0], lb[-1], lb[:, 0], lb[:, -1]]))
    bgm = np.isin(lb, edge[edge > 0]) & (m == 0)
    return ~bgm


def hero_sil_roi(case, cams, TMh, v):
    """主角照片剪影只用臉的部分：側面＝鼻根到下巴下 4 mm、耳屏前面；正面／3/4＝耳垂到下巴（頭髮、衣服、耳朵不用）"""
    V = TMh["V"]; vm = TMh["vmap"]
    c = cams[v]; H = W = 1408
    pr = lambda n: M.project(c, V[vm[n]])[0]
    roi = np.zeros((H, W), bool)
    if v == "side":
        v0, v1 = int(pr("nasion")[1]) - 10, int(pr("me")[1]) + 20
        ut = pr("tragus_R")[0]; up = pr("prn")[0]
        sg = 1 if up > ut else -1
        cols = np.arange(W); good = (cols - ut) * sg > 0.55 * abs(up - ut)
        roi[max(v0, 0):v1, :] = good[None, :]
    else:
        v0 = int(min(pr("ear_bot_R")[1], pr("ear_bot_L")[1])); v1 = int(pr("me")[1]) + 25
        roi[max(v0, 0):v1, :] = True
    return roi


def cmd_hero(a):
    o = dict(DEF); o.update(dict(pre_cam=1, curves="eyes,lips,mouth,nose", sil="side")); o.update(parse_opts(a.get("opts", ""))); o["mode"] = a.get("mode", o["mode"])
    od = os.path.join(OUT, "hero"); os.makedirs(od, exist_ok=True)
    TMh = hero_template()
    V, T, vm = TMh["V"], TMh["T"], TMh["vmap"]
    print("主角模板：%d 頂點、%d 三角形；曲線 %s" % (len(V), len(T), {k: len(c["idx"]) for k, c in TMh["curves"].items()}), flush=True)
    case0 = M.hero_case()
    lab = case0["lab"]
    pts = {v: [] for v in F.VIEWS}
    for n, p in lab["points"].items():
        if p["type"] != "fixed" or n not in vm: continue
        for v in F.VIEWS:
            ob = p["obs"].get(v)
            if ob: pts[v].append((vm[n], (float(ob[0]), float(ob[1])), float(ob[2]) if len(ob) > 2 and ob[2] else 7.6))
    # 先只用固定點把相機對到模板（模板臉比舊相機座標低 ~12 mm）
    cams = {v: dict(c) for v, c in case0["cams"].items()}
    rows, _ = gather_rows(V, T, cams, {}, {}, {}, np.arange(len(V)), pts, o, 1e9, (1408, 1408))
    for v in rows: cams[v] = fit_cam(cams[v], V, rows[v])
    case, traces, info = hero_inputs(o, TMh, cams)
    print("描線（沿法向找邊緣，偏移中位數 px）：", info, flush=True)
    sils = {}
    for v in o["sil"].split(","):
        if v: sils[v] = SilTarget(hero_mask(case["imgs"][v]), roi=hero_sil_roi(case, cams, TMh, v))
    # 剪影候選：臉＋頸前（下巴下 40 mm 到眉上 30 mm，y 在耳屏前）
    zc = V[vm["eye_in_R"], 2]
    cand = np.flatnonzero((V[:, 2] > zc - 150) & (V[:, 2] < zc + 30) & (V[:, 1] > V[vm["tragus_R"], 1] + 5))
    o2 = dict(o, pre_cam=0)
    X, cams2, hist, _ = reconstruct(V, T, cams, traces, TMh["curves"], sils, cand, pts, o2, log=print)
    for ps in range(int(o.get("passes", 2)) - 1):       # 第二遍：用變形後的曲線重新描（搜尋範圍縮小）
        case, traces, info = hero_inputs(o, TMh, cams2, Xcur=X, R=6)
        print("第 %d 遍重描：" % (ps + 2), info, flush=True)
        X, cams2, hist, _ = reconstruct(V, T, cams2, traces, TMh["curves"], sils, cand, pts, dict(o2, gate0=o2["gate1"], affine=0), log=print)
    # 放回身體上：用沒被約束的後腦／頸後頂點做相似對齊（臉以外的部分原地不動）
    back = np.flatnonzero((V[:, 1] < V[vm["tragus_R"], 1] - 20))
    s_, R_, t_ = F.umeyama(X[back], V[back])
    X = (s_ * (R_ @ X.T)).T + t_
    D = X - V
    face = (V[:, 1] > 60) & (V[:, 2] > zc - 120)
    print("位移：臉部頂點 中位數 %.2f、P90 %.2f、最大 %.2f mm；後腦對齊 s=%.4f" % (
        np.median(np.linalg.norm(D[face], axis=1)), np.quantile(np.linalg.norm(D[face], axis=1), .9), np.linalg.norm(D, axis=1).max(), s_))
    np.savez_compressed(os.path.join(od, "hero_%s.npz" % o["mode"]), V=X.astype(np.float32), V0=V.astype(np.float32), T=T.astype(np.int32),
                        TP=np.array(["face"] * len(T)))
    M.jsave(dict(opts=o, hist=hist, snap={"%s|%s" % k: v for k, v in info.items()}, cams={v: F.cam_json(c) for v, c in cams2.items()}), os.path.join(od, "hero_%s.json" % o["mode"]))
    # 描線疊圖（檢查用）
    from PIL import Image, ImageDraw
    tiles = []
    for v in F.VIEWS:
        im = Image.fromarray(case["imgs"][v].astype(np.uint8)); d = ImageDraw.Draw(im)
        for (cn, vv), tr in traces.items():
            if vv != v: continue
            for r in tr.runs: d.line([tuple(p) for p in r], fill=(0, 255, 0), width=2)
        uv = M.project(cams2[v], X)
        for cn, cu in TMh["curves"].items():
            d.line([tuple(p) for p in uv[cu["idx"]]], fill=(255, 0, 255), width=1)
        if v in sils:
            ys, xs = np.nonzero(sils[v].B & sils[v].roi); d.point(list(zip(xs.tolist(), ys.tolist())), fill=(255, 255, 0))
        tiles.append(im.resize((704, 704)))
    W = Image.new("RGB", (704 * 4, 704)); [W.paste(t, (704 * k, 0)) for k, t in enumerate(tiles)]
    W.save(os.path.join(od, "hero_traces_%s.jpg" % o["mode"]), quality=85)
    import pickle
    pickle.dump(dict(traces={k: t.runs for k, t in traces.items()}, cams=cams2, pts=pts, curves=TMh["curves"], vmap=vm,
                     sil_side=(sils["side"].B & sils["side"].roi) if "side" in sils else None, hist=hist),
                open(os.path.join(od, "hero_%s.pkl" % o["mode"]), "wb"))
    print("輸出 →", od)


# ---------------------------------------------------------------------------------------------
# 圖：過程示意（主角＋標準答案）
# ---------------------------------------------------------------------------------------------
def _font(n):
    from PIL import ImageFont
    for f in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
              r"C:\Windows\Fonts\msjhbd.ttc"):
        if os.path.exists(f): return ImageFont.truetype(f, n)
    return ImageFont.load_default()


def cmap(t):
    """0→藍、0.5→黃、1→紅"""
    t = np.clip(t, 0, 1)[:, None]
    a = np.array([40, 90, 200.0]); b = np.array([245, 215, 70.0]); c = np.array([215, 40, 40.0])
    return np.where(t < 0.5, a + (b - a) * (t / 0.5), b + (c - b) * ((t - 0.5) / 0.5))


CURVE_COL = dict(eyes=(40, 200, 90), lips=(230, 60, 160), mouth=(250, 120, 30), nose=(60, 150, 255), bridge=(140, 90, 255), brows=(120, 80, 40))


def photo_panel(img, uvbox, traces, view, pts=None, sil=None, size=375, curves=None):
    from PIL import Image, ImageDraw
    u0, v0, u1, v1 = uvbox
    H_, W_ = img.shape[:2]
    du = max(0, -u0) - max(0, u1 - W_); dv = max(0, -v0) - max(0, v1 - H_)
    u0, u1, v0, v1 = u0 + du, u1 + du, v0 + dv, v1 + dv
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).crop((u0, v0, u1, v1)).resize((size, size), Image.LANCZOS)
    d = ImageDraw.Draw(im); k = size / (u1 - u0)
    if sil is not None:
        ys, xs = np.nonzero(sil)
        for x, y in zip(xs[::2], ys[::2]):
            X, Y = (x - u0) * k, (y - v0) * k
            if 0 <= X < size and 0 <= Y < size: d.point((X, Y), fill=(255, 235, 0))
    for (cn, vv), runs in traces.items():
        if vv != view: continue
        grp = curves[cn]["grp"] if curves else "eyes"
        for r in runs:
            d.line([((p[0] - u0) * k, (p[1] - v0) * k) for p in r], fill=CURVE_COL.get(grp, (0, 255, 0)), width=2)
    for (vi, uv, sg) in (pts or {}).get(view, []):
        X, Y = (uv[0] - u0) * k, (uv[1] - v0) * k
        d.ellipse((X - 3, Y - 3, X + 3, Y + 3), outline=(255, 30, 30), width=2)
    return im


def mesh_panel(V, T, yaw, center, col=None, lines=None, size=375, mmpp=0.42):
    from PIL import Image, ImageDraw
    img, zb, tp = render(V, T, yaw, center=center, mmpp=mmpp, size=(size, size), col=col)
    im = Image.fromarray(img); d = ImageDraw.Draw(im)
    for (P, rgb, w) in (lines or []):
        q = tp(P)
        d.line([tuple(x) for x in q], fill=rgb, width=w)
    return im


def titled(im, title, sub=None, f=None, fs=None):
    from PIL import Image, ImageDraw
    W, H = im.size
    out = Image.new("RGB", (W, H + 58), (250, 250, 248)); out.paste(im, (0, 58))
    d = ImageDraw.Draw(out)
    d.text((8, 4), title, fill=(20, 20, 20), font=f)
    if sub: d.text((8, 32), sub, fill=(90, 90, 90), font=fs)
    return out


def legend(im, vmax, label, f):
    from PIL import ImageDraw
    d = ImageDraw.Draw(im); W, H = im.size
    for i in range(160):
        c = cmap(np.array([i / 159]))[0].astype(int)
        d.line([(W - 175 + i, H - 26), (W - 175 + i, H - 12)], fill=tuple(c))
    d.text((W - 178, H - 46), "0", fill=(20, 20, 20), font=f); d.text((W - 60, H - 46), "%g mm" % vmax, fill=(20, 20, 20), font=f)
    d.text((8, H - 30), label, fill=(20, 20, 20), font=f)
    return im


def cmd_figs(a):
    import pickle
    from PIL import Image, ImageDraw
    f22, f16, f14 = _font(22), _font(16), _font(14)
    os.makedirs(os.path.join(OUT, "figs"), exist_ok=True)
    mode = a.get("mode", "lap")
    o = dict(DEF); o.update(BEST); o.update(parse_opts(a.get("opts", ""))); o["mode"] = mode; o["_want"] = 1
    # --- 主角 ---
    hd = os.path.join(OUT, "hero")
    Z = np.load(os.path.join(hd, "hero_%s.npz" % mode)); X, V0, T = Z["V"].astype(float), Z["V0"].astype(float), Z["T"]
    P = pickle.load(open(os.path.join(hd, "hero_%s.pkl" % mode), "rb"))
    case = M.hero_case()
    cams = P["cams"]; vm = P["vmap"]
    def box(v, half=400):
        c = M.project(cams[v], np.array([[0, 140, 1555.0]]))[0]
        return (int(c[0] - half), int(c[1] - half), int(c[0] + half), int(c[1] + half))
    a1 = titled(photo_panel(case["imgs"]["front"], box("front"), P["traces"], "front", P["pts"], curves=P["curves"]),
                "① 照片上描特徵曲線", "眼皮、唇線、口裂、鼻底（彩色）＋固定點（紅）", f22, f14)
    sv = P["sil_side"]
    a2 = titled(photo_panel(case["imgs"]["side"], box("side"), P["traces"], "side", P["pts"], sil=sv, curves=P["curves"]),
                "② 四個角度都描", "側面再加臉的外形剪影（黃）", f22, f14)
    cen = V0[vm["sn"]] + np.array([0, -40, 25])
    lines0 = [(V0[c["idx"]], (150, 150, 150), 2) for c in P["curves"].values()]
    lines1 = [(X[c["idx"]], CURVE_COL.get(c["grp"], (0, 200, 0)), 3) for c in P["curves"].values()]
    a3 = titled(mesh_panel(X, T, 30, cen, lines=lines0 + lines1), "③ 三角化成 3D 曲線", "灰＝模板原本的線；彩色＝照片量出來的線", f22, f14)
    dd = np.linalg.norm(X - V0, axis=1); vmax = 6.0
    a4 = titled(legend(mesh_panel(X, T, 0, cen, col=cmap(dd / vmax)), vmax, "位移量", f14),
                "④ 橡皮布變形整顆頭", "線拉到位，周圍平滑跟著動；拓樸／UV／骨架不變", f22, f14)
    # --- 標準答案 t01 ---
    R = run_gt_head(("t01", o))
    TM = R["TM"]; ns = TM["ns"]; Tsk = TM["skinT"]
    Va = R["Va"][:ns]; Xs = R["Xs"]; V00 = TM["V"][:ns]
    gcase = R["case"]
    cen2 = V00[TM["lm"][33]] + np.array([0, -40, 25])
    def gbox(v, half=400):
        c = M.project(gcase["cams"][v], np.array([[0, 140, 1555.0]]))[0]
        return (int(c[0] - half), int(c[1] - half), int(c[0] + half), int(c[1] + half))
    trr = {k: t.runs for k, t in R["traces"].items()}
    b1 = titled(photo_panel(gcase["imgs"]["q34R"], gbox("q34R"), trr, "q34R", R["pts"], curves=R["curves"]),
                "⑤ 標準答案頭的截圖", "ICT 頭算圖；描線＝真值投影＋手描雜訊", f22, f14)
    e0 = np.linalg.norm(V00 - Va, axis=1); e1 = np.linalg.norm(Xs - Va, axis=1); vm2 = 8.0
    b2 = titled(legend(mesh_panel(Va, Tsk, 0, cen2, col=cmap(e0 / vm2)), vm2, "誤差", f14), "⑥ 變形前：模板 vs 真值", "顏色＝每個頂點離真值多遠", f22, f14)
    b3 = titled(legend(mesh_panel(Va, Tsk, 0, cen2, col=cmap(e1 / vm2)), vm2, "誤差", f14), "⑦ 變形後：結果 vs 真值", "臉中央變準；額頭頭頂沒描線→外插變差（缺點）", f22, f14)
    # 數字表
    S = {}
    for nm in ("test_ba", "test_true"):
        pth = os.path.join(OUT, "gt", "final_%s_test.json" % nm.split("_")[1])
        if os.path.exists(pth): S[nm] = json.load(open(pth, encoding="utf-8"))["summary"]
    tb = Image.new("RGB", (375, 375), (250, 250, 248)); d = ImageDraw.Draw(tb)
    y = 8
    d.text((8, y), "驗收組 4 顆頭（mm）", fill=(20, 20, 20), font=f16); y += 30
    rows = [("", "固定點 中/P90", "中線RMS", "曲線中位", "臉頂點中位")]
    lab = {"test_true": "本方法（理想相機，只當參考）", "test_ba": "本方法（7.6 px 標點相機）★"}
    for k, s_ in S.items():
        rows.append((lab[k], "%.2f / %.2f" % (s_["fixed_med"], s_["fixed_p90"]), "%.2f" % s_["mid_rms"], "%.2f" % s_.get("curve_med", float("nan")), "%.2f" % s_.get("vert_med", float("nan"))))
    if S:
        s_ = S.get("test_ba", list(S.values())[0])
        rows.append(("模板不變形（MPFB／ICT 中性）", "%.2f / %.2f" % (s_["model_fixed_med"], s_["model_fixed_p90"]), "%.2f" % s_["model_mid_rms"],
                     "%.2f" % s_.get("model_curve_med", float("nan")), "%.2f" % s_.get("model_vert_med", float("nan"))))
    rows.append(("點深度工具 h03（固定點是 |ΔY|）", "1.02 / 3.03", "1.96", "—", "—"))
    xs_ = (10, 120, 200, 270)
    for i, r in enumerate(rows):
        if i == 0:
            for x, t in zip(xs_, r[1:]): d.text((x, y), t, fill=(90, 90, 90), font=f14)
            y += 24; continue
        d.text((8, y), r[0], fill=(20, 20, 20), font=f14); y += 20
        for x, t in zip(xs_, r[1:]): d.text((x + 4, y), t, fill=(20, 20, 20), font=f16)
        y += 30
    y += 10
    for ln in a.get("note", "").split("|"):
        d.text((8, y), ln, fill=(60, 60, 60), font=f14); y += 22
    b4 = titled(tb, "⑧ 誤差比較", "固定點＝沿法線距離；曲線＝重建線到真值線", f22, f14)
    W = Image.new("RGB", (1500, 2 * 433 + 50), (250, 250, 248)); d = ImageDraw.Draw(W)
    d.text((10, 8), "特徵曲線＋橡皮布變換（rubber-sheeting）：描線 → 多視角三角化成 3D 曲線 → Laplacian 變形 MPFB 頭", fill=(10, 10, 10), font=f22)
    for k, im in enumerate((a1, a2, a3, a4)): W.paste(im, (k * 375, 50))
    for k, im in enumerate((b1, b2, b3, b4)): W.paste(im, (k * 375, 50 + 433))
    W.save(os.path.join(OUT, "figs", "%s_proc.jpg" % KEY), quality=85)
    print("圖 →", os.path.join(OUT, "figs", "%s_proc.jpg" % KEY))


BEST = {}

if __name__ == "__main__":
    a = {}
    argv = sys.argv[1:]
    cmd = argv[0] if argv else "gt"
    k = 1
    while k < len(argv):
        if argv[k].startswith("--"):
            a[argv[k][2:]] = argv[k + 1] if k + 1 < len(argv) else "1"; k += 2
        else: k += 1
    if cmd == "gt": cmd_gt(a)
    elif cmd == "hero": cmd_hero(a)
    elif cmd == "figs": cmd_figs(a)
