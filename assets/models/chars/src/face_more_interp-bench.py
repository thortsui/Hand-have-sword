# 方法 interp-bench：內插法大比較（地理製圖／海圖測深常用的 6 類內插，套到人臉正面深度圖）
#   測站（station）＝點深度工具量到的 3D 點（光束法平差解出、附 σ）＋側面剪影的中線剖面（每 2 mm 一個測站，像海圖的測線）。
#   每種內插法用同一組測站補出整張臉的正面深度 Y(x,z)，在 ICT 標準答案頭上比誰最準：
#     IDW（反距離加權）、自然鄰點（Sibson，離散版 Park 2006）、最小曲率（Briggs 1974＝薄板能量）、
#     張力樣條（Smith & Wessel 1990，GMT surface 的做法，海圖測深常用）、RBF（薄板樣條核／多二次核）、普通克利金（Ordinary Kriging）。
#   兩種用法：raw＝直接內插深度；res＝先扣掉中性模型深度（趨勢面），內插殘差再加回（＝迴歸克利金的骨架，krig 那個 agent 做的是這條的深入版）。
#   全部自己用 numpy／scipy 寫，不用 AI 模型、不用外部內插套件。
# 用法（DGX face-more 容器，外面包 ~/projects/facemethods_run.sh）：
#   python -X utf8 /fm/src/face_more_interp-bench.py tune  [--procs 6]   # 調整組 t01～t08 × 3 次雜訊：每法掃參數（快速格點指標）
#   python -X utf8 /fm/src/face_more_interp-bench.py final [--procs 6]   # 每法最佳參數 → 全部頭用共用 evaluate（跟其他方法同一把尺）
#   python -X utf8 /fm/src/face_more_interp-bench.py hero                # 主角：用最準的方法算殘差場（給 Blender 變形）
#   python -X utf8 /fm/src/face_more_interp-bench.py figs                # 過程示意圖
import os, sys, json, math, time, zlib, itertools
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M
import face_pointdepth as F
import face_pointdepth_gt as G
from scipy.spatial import cKDTree
from scipy.interpolate import RBFInterpolator
import scipy.sparse as sp
import scipy.sparse.linalg as spla

OUT = os.path.join(M.FM, "out", "interp-bench")
REPS = 3
STEP = 1.0                      # 內插格 1 mm
SIG_PROF = 1.0                  # 側面剪影測站 σ（mm）
OPTS = dict(avg2="1")           # 點深度工具 h03＝主角能用的設定


# ---------------------------------------------------------------------------------------------
# 1. 測站
# ---------------------------------------------------------------------------------------------
def grid_of(dm):
    gx = np.arange(-66.0, 66.01, STEP); gz = np.arange(dm.zp - 150.0, dm.zp + 60.01, STEP)
    return gx, gz


def fill_nan(A):
    from scipy.ndimage import distance_transform_edt
    bad = ~np.isfinite(A)
    if not bad.any(): return A
    _, (i, j) = distance_transform_edt(bad, return_indices=True)
    return A[i, j]


def model_grid(dm, gx, gz, Ymodel=None):
    """中性模型（趨勢面）的正面深度，取到內插格上（洞用最近值補）"""
    Y = dm.Y if Ymodel is None else Ymodel
    X, Z = np.meshgrid(gx, gz)
    return fill_nan(M.sample_grid(fill_nan(Y), dm, X, Z))


def ba_points(full):
    """光束法平差的點 → 測站（x, z, Y, σY, 種類 0＝點）。耳朵、耳屏不在正面深度圖上 → 不用"""
    S = []
    for i, n in enumerate(full["names"]):
        if n.startswith(("ear_", "tragus", "mole", "pupil", "lid_")): continue
        X = full["X"][i]
        if abs(X[0]) > 60: continue
        sy = math.sqrt(max(full["cov"][i][1][1], 0.0))
        S.append((X[0], X[2], X[1], max(sy, 0.5), 0))
    return S


def profile_stations(cs, z0, z1, step=2.0):
    """側面剪影（F._SIL 已設好）→ 中線 x＝0 的 (z, Y)：弱透視相機兩條方程式解 (Y, z)"""
    R, s, t = cs["R"], cs["s"], cs["t"]
    A2 = np.array([[R[0][1], R[0][2]], [R[1][1], R[1][2]]])
    # z 範圍對應的照片列
    va = F.project(cs, np.array([[0, 140.0, z0], [0, 140.0, z1]]))[:, 1]
    S = []
    for v in np.arange(min(va), max(va), step * s):
        u = float(F.sil_u(np.array([v]))[0])
        if not np.isfinite(u): continue
        b = np.array([(u - t[0]) / s, (v - t[1]) / s])        # = R[:2]·(X − C0)，X＝(0, Y, z)
        b = b - np.array([R[0][0], R[1][0]]) * (0 - F.C0[0])
        yz = np.linalg.solve(A2, b) + F.C0[1:]
        if z0 <= yz[1] <= z1:
            S.append((0.0, yz[1], yz[0], SIG_PROF, 1))
    return S


def gt_solve(h, rep):
    """標準答案一次：照點深度工具 eval 的做法產生標點（同一組雜訊種子）→ 光束法平差 → 測站"""
    C = M.ctx(); mp, dm = C["mp"], C["dm"]
    rng = np.random.default_rng(zlib.crc32(("%s|%s|%d" % (h, "base", rep)).encode()))
    lab, cams_true, Tt = G.make_labels(h, C["truth"], "base", rng, OPTS, C["pat"], C["L0"])
    F._SIL.clear(); F._SIL["side"] = G.silhouette_from_render(h, G.SCEN["base"]["img"]["side"])
    F.PERSP_F = None
    cams0 = F.audit_cams(lab, mp)
    full = F.ba(lab, mp, list(F.VIEWS), cams0, G.ba_opts(OPTS, dm))
    gn = [n for n in F.GAUGE if n in Tt and n in mp["points"]]
    sim = F.umeyama(np.array([Tt[n] for n in gn]), np.array([mp["points"][n]["xyz"] for n in gn]))
    zme = mp["points"]["me"]["xyz"][2]
    S = ba_points(full) + profile_stations(full["cams"]["side"], zme + 2, dm.zp + 25)
    case = dict(h=h, rep=rep, cams=full["cams"], lab=lab, sim=sim, mp=mp, dm=dm, bg=M.BG)
    return case, np.array(S, float)


# ---------------------------------------------------------------------------------------------
# 2. 內插法（輸入：測站座標 P(n,2)=(x,z)、值 y、σ；輸出格 gx×gz 上的值）
# ---------------------------------------------------------------------------------------------
def m_idw(P, y, s, gx, gz, p=2.0):
    X, Z = np.meshgrid(gx, gz); Q = np.stack([X.ravel(), Z.ravel()], 1)
    d = np.sqrt(((Q[:, None, :] - P[None, :, :]) ** 2).sum(2))
    w = 1.0 / (np.maximum(d, 0.3) ** p) / s[None, :] ** 2
    return ((w * y[None, :]).sum(1) / w.sum(1)).reshape(X.shape)


def m_sibson(P, y, s, gx, gz, cell=2.0):
    """離散自然鄰點（Park et al. 2006）：每格 p 找最近測站（距離 d_p、值 v_p），
    把 v_p 撒到以 p 為圓心、半徑 d_p 的圓內所有格；每格的值＝收到的值平均。等於 Sibson 的面積權重。"""
    cx = np.arange(gx[0], gx[-1] + cell, cell); cz = np.arange(gz[0], gz[-1] + cell, cell)
    X, Z = np.meshgrid(cx, cz)
    d, j = cKDTree(P).query(np.stack([X.ravel(), Z.ravel()], 1))
    d = d.reshape(X.shape) / cell; v = y[j].reshape(X.shape)
    nz, nx = X.shape
    acc = np.zeros((nz, nx)); cnt = np.zeros((nz, nx))
    r = np.ceil(d).astype(int)
    for rr in np.unique(r):
        ii, jj = np.nonzero(r == rr)
        dd = d[ii, jj]; vv = v[ii, jj]
        for oi in range(-rr, rr + 1):
            for oj in range(-rr, rr + 1):
                q = oi * oi + oj * oj
                m = q <= dd ** 2 + 1e-9
                if not m.any(): continue
                ti, tj = ii[m] + oi, jj[m] + oj
                ok = (ti >= 0) & (ti < nz) & (tj >= 0) & (tj < nx)
                np.add.at(acc, (ti[ok], tj[ok]), vv[m][ok]); np.add.at(cnt, (ti[ok], tj[ok]), 1)
    out = acc / np.maximum(cnt, 1)
    from scipy.interpolate import RegularGridInterpolator
    f = RegularGridInterpolator((cz, cx), out, bounds_error=False, fill_value=None)
    GX, GZ = np.meshgrid(gx, gz)
    return f(np.stack([GZ.ravel(), GX.ravel()], 1)).reshape(GX.shape)


_OPS = {}


def _ops(nz, nx):
    """格點上的差分算子：一階 Dx、Dz；二階 Dxx、Dzz、Dxz（薄板能量 uxx²＋2uxz²＋uzz²）"""
    key = (nz, nx)
    if key in _OPS: return _OPS[key]
    N = nz * nx; idx = np.arange(N).reshape(nz, nx)
    def op(terms, mask):
        rows, cols, vals = [], [], []
        base = idx[mask]
        for k, (di, dj, c) in enumerate(terms):
            ii, jj = np.nonzero(mask)
            rows.append(np.arange(len(base))); cols.append(idx[ii + di, jj + dj]); vals.append(np.full(len(base), c))
        return sp.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(len(base), N))
    m = np.zeros((nz, nx), bool)
    mx = m.copy(); mx[:, :-1] = True; Dx = op([(0, 0, -1), (0, 1, 1)], mx)
    mz = m.copy(); mz[:-1, :] = True; Dz = op([(0, 0, -1), (1, 0, 1)], mz)
    mxx = m.copy(); mxx[:, 1:-1] = True; Dxx = op([(0, -1, 1), (0, 0, -2), (0, 1, 1)], mxx)
    mzz = m.copy(); mzz[1:-1, :] = True; Dzz = op([(-1, 0, 1), (0, 0, -2), (1, 0, 1)], mzz)
    mxz = m.copy(); mxz[:-1, :-1] = True; Dxz = op([(0, 0, 1), (0, 1, -1), (1, 0, -1), (1, 1, 1)], mxz)
    curv = (Dxx.T @ Dxx + 2 * Dxz.T @ Dxz + Dzz.T @ Dzz).tocsr()
    grad = (Dx.T @ Dx + Dz.T @ Dz).tocsr()
    _OPS[key] = (curv, grad)
    return _OPS[key]


def sample_op(P, gx, gz):
    nx, nz = len(gx), len(gz)
    fx = (P[:, 0] - gx[0]) / STEP; fz = (P[:, 1] - gz[0]) / STEP
    j0 = np.clip(np.floor(fx).astype(int), 0, nx - 2); i0 = np.clip(np.floor(fz).astype(int), 0, nz - 2)
    ax = np.clip(fx - j0, 0, 1); az = np.clip(fz - i0, 0, 1)
    rows = np.repeat(np.arange(len(P)), 4)
    cols = np.stack([i0 * nx + j0, i0 * nx + j0 + 1, (i0 + 1) * nx + j0, (i0 + 1) * nx + j0 + 1], 1).ravel()
    vals = np.stack([(1 - ax) * (1 - az), ax * (1 - az), (1 - ax) * az, ax * az], 1).ravel()
    return sp.csr_matrix((vals, (rows, cols)), shape=(len(P), nx * nz))


def m_spline(P, y, s, gx, gz, T=0.0, lam=1.0):
    """張力樣條（T＞0）／最小曲率（T＝0）：min Σ((Su−y)/σ)² ＋ λ[(1−T)·曲率能量 ＋ T·坡度能量]（格距 1 mm）"""
    nz, nx = len(gz), len(gx)
    curv, grad = _ops(nz, nx)
    S = sample_op(P, gx, gz); W = sp.diags(1.0 / s ** 2)
    A = (S.T @ W @ S + lam * ((1 - T) * curv + T * grad) + 1e-9 * sp.eye(nz * nx)).tocsc()
    b = S.T @ (W @ y)
    u = spla.spsolve(A, b)
    return u.reshape(nz, nx)


def m_rbf(P, y, s, gx, gz, kernel="thin_plate_spline", eps=1.0, smooth=1.0):
    X, Z = np.meshgrid(gx, gz)
    f = RBFInterpolator(P, y, kernel=kernel, epsilon=eps, smoothing=smooth * s ** 2, degree=1)
    return f(np.stack([X.ravel(), Z.ravel()], 1)).reshape(X.shape)


def vario(h, model, rng):
    r = h / rng
    if model == "gau": return 1 - np.exp(-3 * r ** 2)
    if model == "exp": return 1 - np.exp(-3 * r)
    return np.where(r < 1, 1.5 * r - 0.5 * r ** 3, 1.0)     # sph


def m_okrig(P, y, s, gx, gz, model="gau", rng=30.0, sill=16.0, ret_sd=False):
    """普通克利金：共變異數 C(h)＝sill·(1−γ(h))；每個測站自己的 nugget＝σ²（量測誤差，預測的是無雜訊曲面）"""
    n = len(P)
    D = np.sqrt(((P[:, None] - P[None]) ** 2).sum(2))
    K = np.zeros((n + 1, n + 1))
    K[:n, :n] = sill * (1 - vario(D, model, rng)) + np.diag(s ** 2) + 1e-6 * sill * np.eye(n)
    K[:n, n] = 1; K[n, :n] = 1
    X, Z = np.meshgrid(gx, gz); Q = np.stack([X.ravel(), Z.ravel()], 1)
    out = np.empty(len(Q)); sd = np.empty(len(Q))
    Ki = np.linalg.inv(K)
    for i in range(0, len(Q), 8000):
        dq = np.sqrt(((Q[i:i + 8000, None] - P[None]) ** 2).sum(2))
        k = np.ones((len(dq), n + 1)); k[:, :n] = sill * (1 - vario(dq, model, rng))
        lamb = k @ Ki
        out[i:i + 8000] = lamb[:, :n] @ y
        if ret_sd: sd[i:i + 8000] = np.sqrt(np.maximum(sill - (lamb * k).sum(1), 0))
    return (out.reshape(X.shape), sd.reshape(X.shape)) if ret_sd else out.reshape(X.shape)


METHODS = [
    ("idw", "IDW 反距離加權", m_idw, [dict(p=p) for p in (1, 2, 3, 4, 6)]),
    ("nn", "自然鄰點 Sibson", m_sibson, [dict()]),
    ("mc", "最小曲率", m_spline, [dict(T=0.0, lam=l) for l in (0.001, 0.01, 0.1, 1, 10, 100, 1000)]),
    ("ts", "張力樣條", m_spline, [dict(T=T, lam=l) for T in (0.1, 0.25, 0.5, 0.75) for l in (0.01, 0.1, 1, 10, 100)]),
    ("tps", "RBF 薄板樣條核", m_rbf, [dict(kernel="thin_plate_spline", smooth=k) for k in (0.0, 0.1, 1, 10, 100, 1000)]),
    ("mq", "RBF 多二次核", m_rbf, [dict(kernel="multiquadric", eps=e, smooth=k) for e in (0.02, 0.05, 0.1) for k in (0.1, 1, 10)]),
    ("ok", "普通克利金", m_okrig, [dict(model=md, rng=r, sill=sl) for md in ("gau", "exp", "sph") for r in (15, 30, 60, 120, 240) for sl in (4, 16, 64, 400, 1600)]),
]
MNAME = {k: n for k, n, _, _ in METHODS}


def run_method(key, prm, S, mode, gx, gz, Ym):
    fn = next(f for k, _, f, _ in METHODS if k == key)
    P = S[:, :2]; s = S[:, 3]
    if mode == "res":
        base = M.sample_grid(Ym, _GD(gx, gz), S[:, 0], S[:, 1])
        y = S[:, 2] - base
    else:
        y = S[:, 2]
    U = fn(P, y, s, gx, gz, **prm)
    return U + Ym if mode == "res" else U


def _GD(gx, gz):
    return type("G", (), dict(xs=gx, zs=gz))


# ---------------------------------------------------------------------------------------------
# 3. 快速格點指標（調參數用）：方法深度 vs 真值深度（臉部 ROI；同 evaluate 的範圍）
# ---------------------------------------------------------------------------------------------
_TRUTH = {}


def truth_ctx(case):
    C = M.ctx(); dm = case["dm"]; h = case["h"]
    Va, H = M.head_aligned(h, case["sim"])
    Dt = F.raster_depth(Va, H["T"], dm)
    if "Dm" not in _TRUTH:
        Vm, Tm = M.model_mesh(); _TRUTH["Dm"] = F.raster_depth(Vm, Tm, dm)
    Dm = _TRUTH["Dm"]
    X, Z = np.meshgrid(dm.xs, dm.zs)
    pg = np.array(C["truth"]["heads"][h]["points"]["pg"])
    mez = G.sim_apply(*case["sim"], pg)[0][2] - 9
    roi = (np.abs(X) < 45) & (Z > mez + 4) & (Z < dm.zp + 22) & np.isfinite(Dt) & np.isfinite(Dm) & (Dt > Dm - 25)
    return dict(Dt=Dt, Dm=Dm, roi=roi, X=X[roi], Z=Z[roi], Va=Va)


def fast_metric(U, gx, gz, tc):
    Dp = M.sample_grid(U, _GD(gx, gz), tc["X"], tc["Z"])
    d = Dp - tc["Dt"][tc["roi"]]
    d = d[np.isfinite(d)]
    a = np.abs(d)
    return dict(med=float(np.median(a)), p90=float(np.quantile(a, .9)), rms=float(np.sqrt(np.mean(d ** 2))))


def _tune_worker(args):
    h, rep = args
    t0 = time.time()
    case, S = gt_solve(h, rep)
    tc = truth_ctx(case); dm = case["dm"]
    gx, gz = grid_of(dm); Ym = model_grid(dm, gx, gz, tc["Dm"])
    res = {}
    for st in ("pts", "pts+prof"):
        SS = S if st == "pts+prof" else S[S[:, 4] == 0]
        for mode in ("raw", "res"):
            for key, _, _, grid in METHODS:
                for gi, prm in enumerate(grid):
                    try:
                        U = run_method(key, prm, SS, mode, gx, gz, Ym)
                        res["%s|%s|%s|%d" % (st, mode, key, gi)] = fast_metric(U, gx, gz, tc)
                    except Exception as ex:
                        res["%s|%s|%s|%d" % (st, mode, key, gi)] = dict(med=np.nan, p90=np.nan, rms=np.nan, err=str(ex)[:80])
    mdl = fast_metric(Ym, gx, gz, tc)
    print("  %s#%d 測站 點 %d 剖面 %d  %.0f s" % (h, rep, int((S[:, 4] == 0).sum()), int((S[:, 4] == 1).sum()), time.time() - t0), flush=True)
    return dict(h=h, rep=rep, res=res, model=mdl, nst=[int((S[:, 4] == k).sum()) for k in (0, 1)])


def pool_map(fn, jobs, procs):
    if procs <= 1: return [fn(j) for j in jobs]
    import multiprocessing as mpc
    M.ctx()
    with mpc.get_context("fork").Pool(procs) as pool:
        return pool.map(fn, jobs, chunksize=1)


def cmd_tune(a):
    os.makedirs(OUT, exist_ok=True)
    jobs = [(h, r) for h in M.HEADS_TUNE for r in range(REPS)]
    t0 = time.time()
    rows = pool_map(_tune_worker, jobs, int(a.get("procs", 6)))
    best = {}
    L = ["interp-bench 調參數（調整組 %d 顆頭 × %d 次雜訊；快速格點指標＝臉部正面深度 |ΔY| mm）%.0f 秒" % (len(M.HEADS_TUNE), REPS, time.time() - t0)]
    mdl = {k: np.mean([r["model"][k] for r in rows]) for k in ("med", "p90", "rms")}
    L.append("中性模型（不量）：中 %.2f／P90 %.2f／RMS %.2f" % (mdl["med"], mdl["p90"], mdl["rms"]))
    for st in ("pts", "pts+prof"):
        for mode in ("raw", "res"):
            for key, name, _, grid in METHODS:
                sc = []
                for gi, prm in enumerate(grid):
                    k = "%s|%s|%s|%d" % (st, mode, key, gi)
                    v = {m: float(np.nanmean([r["res"][k][m] for r in rows])) for m in ("med", "p90", "rms")}
                    sc.append((v["p90"], gi, v))
                    L.append("  %-8s %-3s %-4s %-40s 中 %6.2f P90 %6.2f RMS %6.2f" % (st, mode, key, json.dumps(prm), v["med"], v["p90"], v["rms"]))
                sc = [x for x in sc if np.isfinite(x[0])]
                b = min(sc)
                best["%s|%s|%s" % (st, mode, key)] = dict(prm=grid[b[1]], fast=b[2])
    L.append("")
    L.append("每法最佳參數（以 P90 選：RMS 被少數大誤差格主導，P90 比較穩）：")
    for k, v in best.items():
        L.append("  %-22s %-50s 中 %.2f P90 %.2f RMS %.2f" % (k, json.dumps(v["prm"]), v["fast"]["med"], v["fast"]["p90"], v["fast"]["rms"]))
    open(os.path.join(OUT, "tune.txt"), "w", encoding="utf-8").write("\n".join(L))
    M.jsave(dict(best=best, model=mdl, nst=[r["nst"] for r in rows]), os.path.join(OUT, "tune.json"))
    print("\n".join(L[-len(best) - 2:]))


# ---------------------------------------------------------------------------------------------
# 4. final：每法最佳參數 → 共用 evaluate（固定點沿法線、中線剖面、正面深度）
# ---------------------------------------------------------------------------------------------
def heightfield_mesh(U, gx, gz):
    X, Z = np.meshgrid(gx, gz)
    V = np.stack([X.ravel(), U.ravel(), Z.ravel()], 1)
    nz, nx = U.shape; idx = np.arange(nz * nx).reshape(nz, nx)
    a, b, c, d = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, :-1].ravel(), idx[1:, 1:].ravel()
    T = np.concatenate([np.stack([a, c, b], 1), np.stack([b, c, d], 1)])
    ok = np.isfinite(V[T]).all((1, 2))
    return V, T[ok]


def displaced_model(R, gx, gz, Vm, Tm):
    """殘差場 R（格）加到中性模型朝前的頂點（側面漸弱，跟 krig 同一種套法）"""
    N = M.vert_normals(Vm, Tm)
    w = np.clip((N[:, 1] - 0.05) / 0.3, 0, 1); w = w * w * (3 - 2 * w)
    d = M.sample_grid(R, _GD(gx, gz), Vm[:, 0], Vm[:, 2])
    V = Vm.copy(); V[:, 1] += w * np.nan_to_num(d)
    return V


def _final_worker(args):
    h, rep, cfgs = args
    case, S = gt_solve(h, rep)
    dm = case["dm"]; gx, gz = grid_of(dm)
    if "Dm" not in _TRUTH:
        Vm, Tm = M.model_mesh(); _TRUTH["Dm"] = F.raster_depth(Vm, Tm, dm)
    Ym = model_grid(dm, gx, gz, _TRUTH["Dm"])
    Vm, Tm = M.model_mesh()
    out = {}
    save = (h == "v01" and rep == 0)
    fields = {}
    for name, (st, mode, key, prm) in cfgs.items():
        SS = S if st == "pts+prof" else S[S[:, 4] == 0]
        U = run_method(key, prm, SS, mode, gx, gz, Ym)
        if mode == "res":
            V = displaced_model(U - Ym, gx, gz, Vm, Tm); T = Tm
        else:
            V, T = heightfield_mesh(U, gx, gz)
        r = M.evaluate(V, T, case, name)
        out[name] = r
        if save: fields[name] = U
    if save:
        np.savez_compressed(os.path.join(OUT, "fields_v01.npz"), gx=gx, gz=gz, Ym=Ym, S=S, names=np.array(list(fields)), **{"U_" + k.replace("|", "__").replace("+", "P"): v for k, v in fields.items()})
    print("  final %s#%d" % (h, rep), flush=True)
    return dict(h=h, rep=rep, r=out)


def cmd_final(a):
    tj = json.load(open(os.path.join(OUT, "tune.json"), encoding="utf-8"))
    cfgs = {}
    for k, v in tj["best"].items():
        st, mode, key = k.split("|")
        cfgs[k] = (st, mode, key, v["prm"])
    heads = M.HEADS_TUNE + M.HEADS_TEST
    jobs = [(h, r, cfgs) for h in heads for r in range(REPS)]
    t0 = time.time()
    rows = pool_map(_final_worker, jobs, int(a.get("procs", 6)))
    L = ["interp-bench 最終比較（共用 evaluate；每法用調整組選的參數；%.0f 秒）" % (time.time() - t0),
         "指標：固定點＝真值點沿法線到重建面的距離；中線＝|x|≤3 mm 剖面 RMS；正面深度＝臉部 |ΔY|（|x|<45、下巴～眼上 22 mm）。全部 mm。", ""]
    summ = {}
    for setn, hs in (("調整組 t01～t08", M.HEADS_TUNE), ("驗收組 v01～v04", M.HEADS_TEST)):
        L.append("== %s（× %d 次雜訊）==" % (setn, REPS))
        rr0 = [r for r in rows if r["h"] in hs]
        for name in cfgs:
            s = M.summarize([r["r"][name] for r in rr0])
            summ.setdefault(setn, {})[name] = s
        order = sorted(cfgs, key=lambda n: summ[setn][n]["surf_p90"])
        for name in order:
            L.append(M.fmt_row(name.replace("pts+prof", "點+剖").replace("pts", "點"), summ[setn][name]) + "  " + json.dumps(cfgs[name][3]))
        L.append("")
    open(os.path.join(OUT, "final.txt"), "w", encoding="utf-8").write("\n".join(L))
    M.jsave(dict(cfgs=cfgs, summ=summ, rows=rows), os.path.join(OUT, "final.json"))
    print("\n".join(L))


# ---------------------------------------------------------------------------------------------
# 5. 主角：點深度工具 r02 的點＋側面照片剪影 → 最準的方法 → 殘差場（給 Blender 變形正式主角頭）
# ---------------------------------------------------------------------------------------------
def cmd_hero(a):
    IN = os.path.join(OUT, "in")
    pts = json.load(open(os.path.join(IN, "points.json"), encoding="utf-8"))
    cj = json.load(open(os.path.join(IN, "cameras.json"), encoding="utf-8"))
    cj = cj.get("cameras", cj)
    cams = {v: F.cam_from_json(cj[v]) for v in F.VIEWS}
    dm = F.DepthMap(os.path.join(M.HERO, "probe_base.npz"))
    mp = json.load(open(os.path.join(M.HERO, "model_points.json"), encoding="utf-8"))
    F.PH = M.HERO; F._SIL.clear()                      # 側面剪影：主角原圖（工具同一套皮膚邊緣＋眉毛判斷）
    S = []
    for p in pts["points"]:
        n = p["name"]
        if n.startswith(("ear_", "tragus", "mole", "pupil", "lid_")) or p["type"] not in ("fixed", "midline", "soft"): continue
        X = p.get("final_xyz_mm") or p["xyz_mm"]
        if abs(X[0]) > 60: continue
        S.append((X[0], X[2], X[1], max(float(p.get("final_sigma_y_mm") or p["sigma_mm"][1]), 0.5), 0))
    zme = mp["points"]["me"]["xyz"][2] if "me" in mp["points"] else dm.zp - 120
    S += profile_stations(cams["side"], zme + 2, dm.zp + 25)
    S = np.array(S, float)
    tj = json.load(open(os.path.join(OUT, "final.json"), encoding="utf-8"))
    setn = "調整組 t01～t08"          # 選法用調整組（驗收組只報告）
    best = a.get("cfg") or min(tj["summ"][setn], key=lambda n: tj["summ"][setn][n]["surf_p90"])
    st, mode, key, prm = tj["cfgs"][best]
    gx, gz = grid_of(dm); Ym = model_grid(dm, gx, gz)
    SS = S if st == "pts+prof" else S[S[:, 4] == 0]
    U = run_method(key, prm, SS, mode, gx, gz, Ym)
    R = U - Ym
    # 每種方法都算一次（過程圖用）
    allU = {}
    for name, (st2, mode2, key2, prm2) in tj["cfgs"].items():
        S2 = S if st2 == "pts+prof" else S[S[:, 4] == 0]
        allU[name] = run_method(key2, prm2, S2, mode2, gx, gz, Ym)
    np.savez_compressed(os.path.join(OUT, "hero_field.npz"), gx=gx, gz=gz, R=R, U=U, Ym=Ym, S=S, zp=dm.zp, best=best)
    np.savez_compressed(os.path.join(OUT, "hero_all.npz"), gx=gx, gz=gz, Ym=Ym, S=S, names=np.array(list(allU)),
                        **{"U_" + k.replace("|", "__").replace("+", "P"): v for k, v in allU.items()})
    X, Z = np.meshgrid(gx, gz)
    roi = (np.abs(X) < 45) & (Z > zme) & (Z < dm.zp + 22)
    print("主角：測站 點 %d 剖面 %d；方法 %s %s；殘差場（臉部）中位 %+.2f、|·| P90 %.2f、範圍 %.1f～%.1f mm" % (
        (S[:, 4] == 0).sum(), (S[:, 4] == 1).sum(), best, json.dumps(prm), np.median(R[roi]), np.quantile(np.abs(R[roi]), .9), R[roi].min(), R[roi].max()))


# ---------------------------------------------------------------------------------------------
# 6. 過程示意圖（PIL；容器有 Noto CJK）
# ---------------------------------------------------------------------------------------------
def cmd_figs(a):
    from PIL import Image, ImageDraw, ImageFont
    def font(n):
        for f in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"):
            if os.path.exists(f): return ImageFont.truetype(f, n)
        return ImageFont.load_default()
    f30, f22, f18, f15 = font(30), font(22), font(18), font(15)
    D = np.load(os.path.join(OUT, "fields_v01.npz"), allow_pickle=True)
    gx, gz, Ym, S = D["gx"], D["gz"], D["Ym"], D["S"]
    tj = json.load(open(os.path.join(OUT, "final.json"), encoding="utf-8"))
    summ_t = tj["summ"]["驗收組 v01～v04"]
    # 真值（v01 rep0）
    case, _ = gt_solve("v01", 0)
    tc = truth_ctx(case); dm = case["dm"]
    GXm, GZm = np.meshgrid(gx, gz)
    Dt = M.sample_grid(tc["Dt"], dm, GXm, GZm)
    roi = (np.abs(GXm) < 45) & (GZm > tc["Z"].min()) & (GZm < dm.zp + 22) & np.isfinite(Dt)

    def heat(A, lim, cmap="div", mask=None):
        A = np.flipud(A); mk = None if mask is None else np.flipud(mask)
        t = np.clip(A / lim, -1, 1)
        if cmap == "div":
            rgb = np.stack([np.where(t > 0, 0.85 + 0.15 * (1 - t), 1 + t * 0.75),
                            1 - np.abs(t) * 0.7, np.where(t < 0, 0.85 + 0.15 * (1 + t), 1 - t * 0.75)], -1)
        else:
            t = np.clip(A / lim, 0, 1)
            rgb = np.stack([0.15 + 0.8 * t, 0.2 + 0.6 * np.sin(t * np.pi * 0.9), 0.55 - 0.45 * t], -1)
        rgb = np.nan_to_num(rgb, nan=0.8)
        if mk is not None: rgb[~mk] = rgb[~mk] * 0.35 + 0.6
        return Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8))

    def shade(U, mask=None):
        """深度圖 → 暈渲圖（地形圖 hillshade，光從左上）"""
        gzz, gxx = np.gradient(np.nan_to_num(U, nan=np.nanmin(U)), STEP)
        L = np.array([-0.5, 0.6, 0.62]); L /= np.linalg.norm(L)
        n = np.stack([-gxx, np.ones_like(U), -gzz], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True)
        sh = np.clip((n * np.array([L[0], L[1], L[2]])).sum(-1), 0, 1)
        im = np.flipud(0.15 + 0.85 * sh)
        rgb = np.stack([im * 0.95, im * 0.85, im * 0.78], -1)
        if mask is not None:
            mk = np.flipud(mask); rgb[~mk] = rgb[~mk] * 0.4 + 0.55
        return Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8))

    W = 1500
    pw = 170; ph = int(pw * len(gz) / len(gx))
    names = [str(n) for n in D["names"]]
    key = lambda n: "U_" + n.replace("|", "__").replace("+", "P")
    cfg = tj["cfgs"]
    meths = [k for k, _, _, _ in METHODS]
    rows_draw = [("pts+prof", "raw"), ("pts+prof", "res")]
    Hh = 140 + ph + 60 + len(rows_draw) * (2 * ph + 80) + 420
    img = Image.new("RGB", (W, Hh), (247, 246, 243)); d = ImageDraw.Draw(img)
    d.text((24, 16), "內插法大比較（interp-bench）：用量到的點當「測站」，6 類地理內插補出整張臉，在標準答案頭上比準度", fill=(20, 20, 20), font=f30)
    d.text((24, 62), "① 測站：點深度工具解出的 3D 點（黑點，含 σ）＋側面剪影中線剖面（每 2 mm 一個，藍點，像海圖測線）。② 每種內插法補滿正面深度圖。"
                     "③ 跟真值比（紅＝太前、藍＝太後）。", fill=(60, 60, 60), font=f18)
    d.text((24, 90), "raw＝直接內插深度；res＝先扣掉中性模型（趨勢面）只內插殘差再加回。示例頭：驗收組 v01（調整過程沒看過）。", fill=(60, 60, 60), font=f18)
    y0 = 130
    # 面板 1：真值暈渲＋測站；面板 2：中性模型與真值差
    p1 = shade(Dt, roi).resize((pw * 2, ph * 2))
    dd = ImageDraw.Draw(p1)
    for x, z, yv, s, k in S:
        px = (x - gx[0]) / (gx[-1] - gx[0]) * pw * 2; pz = (gz[-1] - z) / (gz[-1] - gz[0]) * ph * 2
        c = (20, 20, 20) if k == 0 else (30, 90, 220)
        rr = 4 if k == 0 else 2
        dd.ellipse([px - rr, pz - rr, px + rr, pz + rr], fill=c)
    img.paste(p1, (24, y0)); d.text((24, y0 + ph * 2 + 4), "真值頭（暈渲）＋測站 %d 點＋剖面 %d" % ((S[:, 4] == 0).sum(), (S[:, 4] == 1).sum()), fill=(20, 20, 20), font=f18)
    p2 = heat(Ym - Dt, 6, mask=roi).resize((pw * 2, ph * 2))
    img.paste(p2, (24 + pw * 2 + 20, y0)); d.text((24 + pw * 2 + 20, y0 + ph * 2 + 4), "中性模型 − 真值（不量）", fill=(20, 20, 20), font=f18)
    # 圖例
    lx0 = 24 + pw * 4 + 50
    d.text((lx0, y0), "色標（誤差 mm）", fill=(20, 20, 20), font=f22)
    for i in range(200):
        t = (i / 199) * 2 - 1
        c = heat(np.array([[t * 6]]), 6).getpixel((0, 0))
        d.line([lx0 + i, y0 + 36, lx0 + i, y0 + 60], fill=c)
    d.text((lx0 - 8, y0 + 64), "−6 太後", fill=(40, 40, 40), font=f15); d.text((lx0 + 170, y0 + 64), "+6 太前", fill=(40, 40, 40), font=f15)
    d.text((lx0, y0 + 100), "每個方法一欄：上排＝補出來的臉（暈渲），下排＝跟真值的差。", fill=(40, 40, 40), font=f18)
    d.text((lx0, y0 + 128), "地理對應：測站＝量到的點；海圖測深＝側面剖面測線；", fill=(40, 40, 40), font=f18)
    d.text((lx0, y0 + 154), "趨勢面＝中性臉；殘差＝量測 − 趨勢。", fill=(40, 40, 40), font=f18)
    y = y0 + ph * 2 + 50
    for st, mode in rows_draw:
        d.text((24, y), "%s：%s" % ("直接內插深度 raw" if mode == "raw" else "殘差內插 res（趨勢面＋殘差）", "點＋側面剖面測站"), fill=(120, 40, 20), font=f22)
        y += 34
        for j, mk in enumerate(meths):
            nm = "%s|%s|%s" % (st, mode, mk)
            if key(nm) not in D.files: continue
            U = D[key(nm)]
            x = 24 + j * (pw + 40)
            img.paste(shade(U, roi).resize((pw, ph)), (x, y))
            img.paste(heat(U - Dt, 6, mask=roi).resize((pw, ph)), (x, y + ph + 4))
            s = summ_t[nm]
            d.text((x, y + 2 * ph + 8), MNAME[mk], fill=(20, 20, 20), font=f15)
            d.text((x, y + 2 * ph + 26), "面 RMS %.2f／P90 %.2f" % (s["surf_rms"], s["surf_p90"]), fill=(60, 60, 60), font=f15)
        y += 2 * ph + 56
    # 長條圖：驗收組正面深度 RMS（全部 28 組）
    d.text((24, y), "驗收組 v01～v04（× 3 次雜訊）正面深度 RMS（mm，越短越準；虛線＝中性模型不量）", fill=(20, 20, 20), font=f22)
    y += 36
    items = sorted(summ_t.items(), key=lambda kv: kv[1]["surf_rms"])
    mdl = np.mean([v["model_surf_rms"] for v in summ_t.values()])
    bw = (W - 48) // 2; per = 360 // ((len(items) + 1) // 2)
    vmax = max(8.0, mdl * 1.2)
    for i, (nm, s) in enumerate(items):
        cx = 24 + (i // ((len(items) + 1) // 2)) * bw; cy = y + (i % ((len(items) + 1) // 2)) * per
        st, mode, mk = nm.split("|")
        lab = "%s %s %s" % (MNAME[mk], "res" if mode == "res" else "raw", "點+剖" if st == "pts+prof" else "點")
        d.text((cx, cy - 2), lab, fill=(20, 20, 20), font=f15)
        bl = int((bw - 300) * min(s["surf_rms"], vmax) / vmax)
        col = (200, 110, 60) if mode == "res" else (90, 130, 190)
        d.rectangle([cx + 230, cy + 2, cx + 230 + bl, cy + per - 6], fill=col)
        d.text((cx + 236 + bl, cy - 2), "%.2f" % s["surf_rms"], fill=(20, 20, 20), font=f15)
        mx = cx + 230 + int((bw - 300) * mdl / vmax)
        for k in range(cy, cy + per, 4): d.point((mx, k), fill=(0, 0, 0))
    img = img.crop((0, 0, W, min(Hh, y + 380)))
    img.save(os.path.join(OUT, "interp-bench_proc.jpg"), quality=85)
    print("存 interp-bench_proc.jpg", img.size)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    a = {}
    it = iter(sys.argv[2:])
    for k in it:
        if k.startswith("--"): a[k[2:]] = next(it)
    dict(tune=cmd_tune, final=cmd_final, hero=cmd_hero, figs=cmd_figs)[cmd](a)
