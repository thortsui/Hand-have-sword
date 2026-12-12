# 第 1 批「剪影的微分幾何」三種方法（rim-poisson／frontier-points／inner-contours）共用小模組（2026-12-12，Claude）
#   只 import 唯讀共用模組（face_more_gt、face_pointdepth），不改它們。
#   相機是弱透視（正交＋縮放）：[u,v] = s·(R·(X − C0))[:2] + t；視線方向 d＝R[2]（從相機指向場景）。
#   所以：
#     ・剪影上一點 p 的「射線」＝C0 + Rᵀ[(u−t0)/s, (v−t1)/s, λ]；
#     ・rim（輪廓生成線）上的曲面法線 ⊥ d 且 ⊥ 剪影切線 → 3D 法線＝Rᵀ[n2x, n2y, 0]（n2＝剪影 2D 外法線）；
#     ・兩個視角的極平面全部平行，法線 n＝normalize(d1 × d2)；前沿點＝曲面法線 ∥ n 的點＝兩張剪影上「n·X」的區域極值。
#   Poisson：自己寫（scipy DST 解 Dirichlet 邊界的 Poisson），網格化不用 marching cubes，
#     而用「差分 Poisson」：同一組樣本、rim 點放在模板位置 vs 放在量測位置各解一次，每個模板頂點沿法線找兩個等值面的距離差 → 位移。
#     這樣 Poisson 本身的平滑偏差兩邊抵消，輸出保留模板拓樸（主角 MPFB 網格可直接回遊戲流程）。
import os, sys, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M          # noqa: E402
import face_pointdepth as F       # noqa: E402

C0 = np.asarray(F.C0, float)


# ---------------------------------------------------------------------------------------------
# 相機
# ---------------------------------------------------------------------------------------------
def R_(c):
    return np.asarray(c["R"], float)


def view_dir(c):
    return R_(c)[2] / np.linalg.norm(R_(c)[2])


def ray(c, uv, lam=0.0):
    """像素 uv（n,2）→ 射線上 λ 處的 3D 點（λ 沿 d，mm）"""
    uv = np.atleast_2d(uv); R = R_(c)
    a = (uv[:, 0] - c["t"][0]) / c["s"]; b = (uv[:, 1] - c["t"][1]) / c["s"]
    lam = np.broadcast_to(np.asarray(lam, float), a.shape)
    return C0 + np.stack([a, b, lam], 1) @ R


def depth_of(c, X):
    return (np.atleast_2d(X) - C0) @ R_(c)[2]


def lift_normal(c, n2):
    """2D 外法線（影像座標）→ 3D 法線（⊥ d）"""
    n2 = np.atleast_2d(n2)
    N = np.concatenate([n2, np.zeros((len(n2), 1))], 1) @ R_(c)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


def perturb_cam(c, rng, rot_deg=0.4, t_px=1.5, s_rel=0.004):
    """相機誤差傳播用：小旋轉＋平移＋尺度擾動"""
    w = rng.normal(0, math.radians(rot_deg), 3)
    th = np.linalg.norm(w)
    K = np.array([[0, -w[2], w[1]], [w[2], 0, -w[0]], [-w[1], w[0], 0]])
    dR = np.eye(3) + (math.sin(th) / max(th, 1e-12)) * K + ((1 - math.cos(th)) / max(th, 1e-12) ** 2) * K @ K
    return dict(R=dR @ R_(c), s=c["s"] * (1 + rng.normal(0, s_rel)), t=np.asarray(c["t"], float) + rng.normal(0, t_px, 2))


# ---------------------------------------------------------------------------------------------
# 剪影輪廓取樣
# ---------------------------------------------------------------------------------------------
def contour(mask, step_px=2.0, smooth=2.0):
    """遮罩 → 最長外輪廓（次像素、等弧長取樣、平滑）。回傳 P（n,2 像素 uv）、T（單位切線）、N（單位外法線）、closed"""
    from skimage.measure import find_contours
    from scipy.ndimage import gaussian_filter, gaussian_filter1d, map_coordinates
    f = gaussian_filter(mask.astype(float), 0.8)
    cs = find_contours(np.pad(f, 1), 0.5)
    c = max(cs, key=len) - 1.0
    P = np.stack([c[:, 1] + 0.5, c[:, 0] + 0.5], 1)           # (col,row) → (u,v)，像素中心 +0.5
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1); s = np.concatenate([[0], np.cumsum(seg)])
    L = s[-1]; ss = np.arange(0, L, step_px)
    P = np.stack([np.interp(ss, s, P[:, 0]), np.interp(ss, s, P[:, 1])], 1)
    sg = smooth / step_px * 2.0
    P = np.stack([gaussian_filter1d(P[:, 0], sg, mode="wrap"), gaussian_filter1d(P[:, 1], sg, mode="wrap")], 1)
    Tg = np.roll(P, -1, 0) - np.roll(P, 1, 0); Tg /= np.maximum(np.linalg.norm(Tg, axis=1, keepdims=True), 1e-12)
    N = np.stack([Tg[:, 1], -Tg[:, 0]], 1)
    # 方向：往外 3 px 應該是背景
    q = P + 3 * N
    inside = map_coordinates(f, [q[:, 1] - 0.5, q[:, 0] - 0.5], order=1, mode="nearest") > 0.5
    if inside.mean() > 0.5: N = -N
    return P, Tg, N


# ---------------------------------------------------------------------------------------------
# 網格的 rim（輪廓生成線）
# ---------------------------------------------------------------------------------------------
def area_normals(V, T):
    n = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    A = 0.5 * np.linalg.norm(n, axis=1)
    N = np.zeros_like(V); W = np.zeros(len(V))
    for k in range(3):
        np.add.at(N, T[:, k], n); np.add.at(W, T[:, k], A / 3)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12), W


def mesh_rim(V, T, c, N=None):
    """回傳 rim 交點：X（n,3）、Nr（n,3，曲面法線，已投影成 ⊥ d）、uv（n,2）、λ（深度）、edge（ia, ib, lam）"""
    if N is None: N = M.vert_normals(V, T)
    d = view_dir(c)
    g = N @ d
    E = M.mesh_edges(T)
    ga, gb = g[E[:, 0]], g[E[:, 1]]
    m = ga * gb < 0
    E = E[m]; ga = ga[m]; gb = gb[m]
    lam = ga / (ga - gb)
    X = (1 - lam)[:, None] * V[E[:, 0]] + lam[:, None] * V[E[:, 1]]
    Nr = (1 - lam)[:, None] * N[E[:, 0]] + lam[:, None] * N[E[:, 1]]
    Nr = Nr - (Nr @ d)[:, None] * d
    Nr /= np.maximum(np.linalg.norm(Nr, axis=1, keepdims=True), 1e-12)
    return dict(X=X, N=Nr, uv=M.project(c, X), lam=depth_of(c, X), E=E, el=lam)


def visible(V, T, X, d, eps=0.4, nrm=None):
    """X 從相機看得到嗎（往相機方向 −d 射線沒打到網格）。nrm：先沿曲面法線推出 eps，避開自己"""
    O = X - eps * d[None] + (0 if nrm is None else eps * nrm)
    hits = M.ray_hits(V, T, O, np.repeat(-d[None], len(O), 0))
    return np.array([not np.any(t > 1e-3) for t in hits])


def match_rim(Pc, Nc, rim, tol_t=2.0, max_n=60.0, min_dot=0.5, outer=True, cam=None):
    """照片輪廓點（Pc 像素、Nc 2D 外法線）→ 對應的模板 rim 點。
    候選：沿切線方向距離 < tol_t px、沿法線距離 < max_n px、3D 法線跟照片法線同向（點積 > min_dot）。
    outer=True 取「最外面」的候選（外剪影＝最外 rim）；否則取沿法線最近的。回傳 idx（−1＝沒有）、Δn（px，照片 − 模板，沿外法線）"""
    from scipy.spatial import cKDTree
    q = rim["uv"]; tree = cKDTree(q)
    N3 = lift_normal(cam, Nc)
    idx = -np.ones(len(Pc), int); dn = np.full(len(Pc), np.nan)
    cand = tree.query_ball_point(Pc, max_n)
    for i, cl in enumerate(cand):
        if not cl: continue
        cl = np.asarray(cl)
        r = q[cl] - Pc[i]
        tdist = np.abs(r[:, 0] * Nc[i, 1] - r[:, 1] * Nc[i, 0])
        ndist = r @ Nc[i]
        ok = (tdist < tol_t) & (rim["N"][cl] @ N3[i] > min_dot)
        if not ok.any(): continue
        cl, ndist = cl[ok], ndist[ok]
        k = int(np.argmax(ndist)) if outer else int(np.argmin(np.abs(ndist)))
        idx[i] = cl[k]; dn[i] = -ndist[k]
    return idx, dn


# ---------------------------------------------------------------------------------------------
# Poisson（自己寫：DST-I，Dirichlet 邊界）
# ---------------------------------------------------------------------------------------------
class Grid:
    def __init__(self, lo, hi, h):
        self.lo = np.asarray(lo, float); self.h = float(h)
        self.n = np.ceil((np.asarray(hi, float) - self.lo) / h).astype(int) + 1

    def idx(self, X):
        return (np.atleast_2d(X) - self.lo) / self.h


def poisson_chi(G, P, Nn, W, sigma_vox=1.0):
    """有向點（P、法線 Nn、權重 W＝代表面積 mm²）→ 指示函數 χ（三維陣列，順序 x,y,z）"""
    from scipy.ndimage import gaussian_filter
    from scipy.fft import dstn, idstn
    nx, ny, nz = G.n
    Vf = np.zeros((3, nx, ny, nz))
    g = G.idx(P); i0 = np.floor(g).astype(int); f = g - i0
    ok = (i0 >= 0).all(1) & (i0 < G.n - 1).all(1)
    i0, f, Nw = i0[ok], f[ok], (Nn * W[:, None])[ok]
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                for k in range(3):
                    np.add.at(Vf[k], (i0[:, 0] + dx, i0[:, 1] + dy, i0[:, 2] + dz), w * Nw[:, k])
    Vf /= G.h ** 3
    for k in range(3):
        Vf[k] = gaussian_filter(Vf[k], sigma_vox)
    div = np.gradient(Vf[0], G.h, axis=0) + np.gradient(Vf[1], G.h, axis=1) + np.gradient(Vf[2], G.h, axis=2)
    b = div[1:-1, 1:-1, 1:-1]
    B = dstn(b, type=1)
    lam = [(2 * np.cos(np.pi * np.arange(1, m - 1) / (m - 1)) - 2) / G.h ** 2 for m in (nx, ny, nz)]
    den = lam[0][:, None, None] + lam[1][None, :, None] + lam[2][None, None, :]
    chi = np.zeros((nx, ny, nz))
    chi[1:-1, 1:-1, 1:-1] = idstn(B / den, type=1)
    return chi


def sample(G, chi, X):
    from scipy.ndimage import map_coordinates
    g = G.idx(X).T
    return map_coordinates(chi, g, order=1, mode="nearest")


def iso_offsets(G, chi, iso, V, Nv, tmax=12.0, dt=0.25):
    """每個頂點沿法線找 χ=iso 的交點（離 0 最近的），回傳 t（沒有＝nan）"""
    ts = np.arange(-tmax, tmax + 1e-9, dt)
    out = np.full(len(V), np.nan)
    for a in range(0, len(V), 4000):
        Vb, Nb = V[a:a + 4000], Nv[a:a + 4000]
        Q = Vb[:, None, :] + ts[None, :, None] * Nb[:, None, :]
        f = sample(G, chi, Q.reshape(-1, 3)).reshape(len(Vb), len(ts)) - iso
        s = np.sign(f); cr = (s[:, :-1] * s[:, 1:]) <= 0
        tc = ts[:-1] + dt * f[:, :-1] / np.where(f[:, :-1] - f[:, 1:] == 0, 1, f[:, :-1] - f[:, 1:])
        tc = np.where(cr, tc, np.inf)
        k = np.argmin(np.abs(tc), 1)
        best = tc[np.arange(len(Vb)), k]
        out[a:a + 4000] = np.where(np.isfinite(best), best, np.nan)
    return out


def diff_poisson(V, T, movable, cons, G, rad=8.0, wr=4.0, sigma_vox=1.0, smooth_it=10):
    """差分 Poisson：cons＝list of dict(X0 模板位置, N0 模板法線, X 量測位置, N 量測法線, w 權重倍數)。
    模板樣本＝皮膚頂點（面積權重），在任何約束點 rad 內的權重漸弱（1−exp(−d²/2rad²)）。
    回傳新頂點 V'（只動 movable）、位移 Δ（沿法線）"""
    from scipy.spatial import cKDTree
    Nv, Av = area_normals(V, T)
    used = np.zeros(len(V), bool); used[np.unique(T)] = True
    X0 = np.concatenate([c["X0"] for c in cons]); N0 = np.concatenate([c["N0"] for c in cons])
    X1 = np.concatenate([c["X"] for c in cons]); N1 = np.concatenate([c["N"] for c in cons])
    Wc = np.concatenate([np.full(len(c["X"]), c.get("w", 1.0)) for c in cons]) * wr
    dd, _ = cKDTree(X0).query(V, k=1)
    wt = Av * (1 - np.exp(-0.5 * (dd / rad) ** 2)) * used
    P_base, N_base, W_base = V[used], Nv[used], wt[used]
    chi0 = poisson_chi(G, np.vstack([P_base, X0]), np.vstack([N_base, N0]), np.concatenate([W_base, Wc]), sigma_vox)
    chi1 = poisson_chi(G, np.vstack([P_base, X1]), np.vstack([N_base, N1]), np.concatenate([W_base, Wc]), sigma_vox)
    Wall = np.concatenate([W_base, Wc])
    iso0 = float(np.sum(sample(G, chi0, np.vstack([P_base, X0])) * Wall) / Wall.sum())
    iso1 = float(np.sum(sample(G, chi1, np.vstack([P_base, X1])) * Wall) / Wall.sum())
    mv = np.flatnonzero(movable & used)
    t0 = iso_offsets(G, chi0, iso0, V[mv], Nv[mv]); t1 = iso_offsets(G, chi1, iso1, V[mv], Nv[mv])
    D = np.zeros(len(V)); dv = t1 - t0
    dv = np.where(np.isfinite(dv) & (np.abs(dv) < 15), dv, 0.0)
    D[mv] = dv
    # 一點點網格平滑（Poisson 在格點上有 0.1～0.3 mm 的鋸齒）
    if smooth_it:
        E = M.mesh_edges(T)
        for _ in range(smooth_it):
            S = np.zeros(len(V)); C = np.zeros(len(V))
            np.add.at(S, E[:, 0], D[E[:, 1]]); np.add.at(S, E[:, 1], D[E[:, 0]])
            np.add.at(C, E[:, 0], 1); np.add.at(C, E[:, 1], 1)
            Dn = 0.5 * D + 0.5 * S / np.maximum(C, 1)
            D = np.where(movable, Dn, 0.0)
    return V + D[:, None] * Nv, D, dict(chi0=chi0, chi1=chi1, iso0=iso0, iso1=iso1)


FACE_BOX = ((-118.0, -5.0, 1415.0), (118.0, 200.0, 1725.0))


def face_grid(h=1.25, box=FACE_BOX):
    return Grid(box[0], box[1], h)


# ---------------------------------------------------------------------------------------------
# 約束產生器
# ---------------------------------------------------------------------------------------------
def face_z(case):
    mp = case["mp"]["points"]; zp = case["dm"].zp
    zme = mp["me"]["xyz"][2] if "me" in mp else zp - 120
    return zme, zp


def get_masks(case):
    if "_masks" not in case:
        case["_masks"] = {v: M.silhouette_mask(case["imgs"][v], case["bg"]) for v in F.VIEWS}
    return case["_masks"]


def outer_cons(case, V, Ts, views=("front", "q34L", "q34R", "side"), dmax=12.0, ztop=55.0, nymin=-0.35, step_mm=1.0, tol_t=2.0):
    """外剪影 rim 約束（rim-poisson ①②③）。回傳 list of dict（每個視角一組）"""
    zme, zp = face_z(case); masks = get_masks(case); out = []
    Nv = M.vert_normals(V, Ts)
    for v in views:
        c = case["cams"][v]
        P, Tg, N2 = contour(masks[v], step_px=step_mm * c["s"])
        rim = mesh_rim(V, Ts, c, Nv)
        idx, dn = match_rim(P, N2, rim, tol_t=tol_t * c["s"] / 5.0 + 1.0, max_n=dmax * c["s"] * 1.3, outer=True, cam=c)
        ok = idx >= 0
        ok[ok] &= np.abs(dn[ok]) / c["s"] < dmax
        X0 = rim["X"][np.maximum(idx, 0)]; N0 = rim["N"][np.maximum(idx, 0)]
        ok &= (X0[:, 2] > zme - 3) & (X0[:, 2] < zp + ztop) & (N0[:, 1] > nymin)
        P, N2, X0, N0, dn = P[ok], N2[ok], X0[ok], N0[ok], dn[ok]
        q = rim["uv"][idx[ok]]
        X = X0 + np.concatenate([(P - q) / c["s"], np.zeros((len(P), 1))], 1) @ R_(c)
        out.append(dict(view=v, kind="outer", X0=X0, N0=N0, X=X, N=lift_normal(c, N2), dmm=dn / c["s"], uv=P, w=1.0))
    return out


def inner_regions(case, X):
    """鼻樑側面／鼻翼、顴骨線（模型座標，用模型具名點界定）"""
    mp = case["mp"]["points"]
    g = lambda n: np.asarray(mp[n]["xyz"], float)
    z_sn, z_na, z_pu = g("sn")[2], g("nasion")[2], 0.5 * (g("pupil_R")[2] + g("pupil_L")[2])
    ax = np.abs(X[:, 0])
    nose = (ax < 24) & (X[:, 2] > z_sn - 3) & (X[:, 2] < z_na + 2)
    cheek = (ax > 28) & (ax < 70) & (X[:, 2] > z_pu - 45) & (X[:, 2] < z_pu - 8)
    return nose, cheek


def inner_cons(case, V, Ts, views=("q34L", "q34R"), search=12.0, prior=8.0, rel=2.0, blur=1.2, step_mm=1.5, use_cheek=True):
    """內部遮擋輪廓約束（inner-contours ①②③）"""
    from scipy.ndimage import gaussian_filter, map_coordinates
    Nv = M.vert_normals(V, Ts); masks = get_masks(case); out = []
    for v in views:
        c = case["cams"][v]; d = view_dir(c)
        rim = mesh_rim(V, Ts, c, Nv)
        nose, cheek = inner_regions(case, rim["X"])
        sel = nose | (cheek if use_cheek else False)
        sel &= rim["N"][:, 1] > -0.2
        ii = np.flatnonzero(sel)
        if len(ii) == 0: continue
        # 間隔取樣（rim 交點很密）
        keep, last = [], None
        order = ii[np.argsort(rim["X"][ii, 2])]
        for i in order:
            if last is None or np.min(np.linalg.norm(rim["X"][keep] - rim["X"][i], axis=1)) > step_mm:
                keep.append(i); last = i
        ii = np.array(keep)
        vis = visible(V, Ts, rim["X"][ii], d, eps=0.4, nrm=rim["N"][ii])
        ii = ii[vis]
        if len(ii) == 0: continue
        # 外剪影上的 rim 不算「內部」：沿外法線 3 px 必須還在遮罩內
        q = rim["uv"][ii]; n2 = (rim["N"][ii] @ R_(c).T)[:, :2]; n2 /= np.maximum(np.linalg.norm(n2, axis=1, keepdims=True), 1e-9)
        mk = masks[v]
        pin = q + 4 * n2
        inside = mk[np.clip(pin[:, 1].astype(int), 0, mk.shape[0] - 1), np.clip(pin[:, 0].astype(int), 0, mk.shape[1] - 1)]
        ii, q, n2 = ii[inside], q[inside], n2[inside]
        I = gaussian_filter(case["imgs"][v].mean(2), blur)
        gy, gx = np.gradient(I)
        ks = np.arange(-search, search + 1e-9, 0.5)
        Q = q[:, None, :] + ks[None, :, None] * n2[:, None, :]
        co = [Q[..., 1].ravel() - 0.5, Q[..., 0].ravel() - 0.5]
        gpr = (map_coordinates(gx, co, order=1).reshape(Q.shape[:2]) * n2[:, 0:1] + map_coordinates(gy, co, order=1).reshape(Q.shape[:2]) * n2[:, 1:2])
        a = np.abs(gpr)
        sc = a * np.exp(-0.5 * (ks / prior) ** 2)[None]
        k = np.argmax(sc, 1)
        peak = a[np.arange(len(a)), k]
        good = (peak > rel * np.median(a, 1)) & (peak > 0.5) & (np.abs(ks[k]) < search - 0.5)
        dpx = ks[k]
        ii, q, n2, dpx = ii[good], q[good], n2[good], dpx[good]
        X0 = rim["X"][ii]; N0 = rim["N"][ii]
        X = X0 + np.concatenate([dpx[:, None] * n2 / c["s"], np.zeros((len(ii), 1))], 1) @ R_(c)
        out.append(dict(view=v, kind="inner", X0=X0, N0=N0, X=X, N=lift_normal(c, n2), dmm=dpx / c["s"], uv=q + dpx[:, None] * n2, uv0=q,
                        w=1.0, region=np.where(nose[ii], "nose", "cheek")))
    return out


def contour_extrema(P, N2, cval, prom=1.0, win=6):
    """沿閉合輪廓找 cval 的區域極值（突出度 ≥ prom，窗口 ±win 個樣本）"""
    n = len(cval); out = []
    for i in range(n):
        idx = (np.arange(i - win, i + win + 1)) % n
        w = cval[idx]
        if cval[i] >= w.max() and cval[i] - min(w[0], w[-1]) >= prom:
            out.append((i, +1))
        elif cval[i] <= w.min() and max(w[0], w[-1]) - cval[i] >= prom:
            out.append((i, -1))
    return out


def frontier_points(case, V, Ts, views=("front", "q34L", "q34R", "side"), tol_c=1.5, prom=0.8, step_mm=0.5, max_tpl=20.0, n_mc=40, seed=0):
    """前沿點（Cipolla & Giblin）：6 對視角，每對的極平面法線 n＝normalize(d1×d2)，兩張剪影上 n·X 的區域極值且外法線同號 → 三角測量。
    回傳 list of dict（X、n、pair、σ（3 軸）、極值種類、像素）"""
    from scipy.spatial import cKDTree
    masks = get_masks(case); cams = case["cams"]
    cont = {}
    for v in views:
        c = cams[v]; cont[v] = contour(masks[v], step_px=step_mm * c["s"], smooth=3.0)
    tree = cKDTree(V[np.unique(Ts)])
    rng = np.random.default_rng(seed)
    res = []
    for a in range(len(views)):
        for b in range(a + 1, len(views)):
            va, vb = views[a], views[b]; ca, cb = cams[va], cams[vb]
            n = np.cross(view_dir(ca), view_dir(cb)); sn = np.linalg.norm(n); n /= sn
            ext = {}
            for v, c in ((va, ca), (vb, cb)):
                P, Tg, N2 = cont[v]
                cv = ray(c, P) @ n
                an = (R_(c) @ n)[:2]
                E = contour_extrema(P, N2, cv, prom=prom, win=int(round(4.0 / step_mm)))
                lst = []
                Hh, Ww = masks[v].shape
                for i, typ in E:
                    if P[i, 0] < 4 or P[i, 1] < 4 or P[i, 0] > Ww - 4 or P[i, 1] > Hh - 4: continue   # 照片邊框（頭頂、脖子被裁掉）不是曲面
                    al = N2[i] @ an
                    if abs(al) < 0.85: continue                   # 外法線要跟 n 的投影平行（真的相切）
                    lst.append((cv[i], int(np.sign(al)), P[i], typ))
                ext[v] = lst
            for (c1, s1, p1, t1) in ext[va]:
                best = None
                for (c2, s2, p2, t2) in ext[vb]:
                    if s1 != s2 or abs(c1 - c2) > tol_c: continue
                    if best is None or abs(c1 - c2) < abs(best[0] - c1): best = (c2, s2, p2, t2)
                if best is None: continue
                X = tri2(ca, p1, cb, best[2])
                dtpl = tree.query(X)[0]
                if dtpl > max_tpl: continue
                # 其他視角也要落在剪影內（或邊上）
                okv = True
                for v in views:
                    if v in (va, vb): continue
                    u = M.project(cams[v], X[None])[0]; mk = masks[v]
                    from scipy.ndimage import binary_dilation
                    r_, c_ = int(u[1]), int(u[0])
                    if not (0 <= r_ < mk.shape[0] and 0 <= c_ < mk.shape[1]) or not mk[max(r_ - 3, 0):r_ + 4, max(c_ - 3, 0):c_ + 4].any():
                        okv = False
                if not okv: continue
                # σ：相機誤差蒙地卡羅＋1 px 量測
                S = []
                for _ in range(n_mc):
                    pa, pb = perturb_cam(ca, rng), perturb_cam(cb, rng)
                    S.append(tri2(pa, p1 + rng.normal(0, 1.0, 2), pb, best[2] + rng.normal(0, 1.0, 2)))
                sig = np.std(np.array(S), 0)
                res.append(dict(X=X, n=n * s1, pair=(va, vb), sig=sig, dc=abs(c1 - best[0]), uv=(p1, best[2]), sin=sn, dtpl=dtpl))
    return res


def tri2(ca, pa, cb, pb):
    """兩條正交射線的中點三角測量"""
    A = ray(ca, pa[None])[0]; B = ray(cb, pb[None])[0]
    da, db = view_dir(ca), view_dir(cb)
    M2 = np.array([[da @ da, -da @ db], [da @ db, -db @ db]])
    r = B - A
    l = np.linalg.solve(M2, np.array([da @ r, db @ r]))
    return 0.5 * ((A + l[0] * da) + (B + l[1] * db))
