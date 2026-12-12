# 主角臉「更多建模方法」第 6 項：hillshade-ratio「暈渲比值反推起伏」
#   地理對應：暈渲（hillshade）＝用太陽方位角／高度角把 DEM 畫成明暗；反過來，明暗可以反推坡度（photoclinometry，
#   行星地形用單張影像測坡度；遙測的地形校正也是同一個式子）。
#   人臉做法（相對於模板，不直接解 shape-from-shading）：
#     1) 模板頭（GT 用 ICT 中性 m00；主角用目前的 MPFB 頭）在正面高度格（1 mm）上算法線；
#     2) 每張照片：模板格點投影到照片取亮度（線性化），排除眼、眉、唇、鼻孔、被擋住的格點；
#     3) 「擬合太陽」：用 2 階球諧（9 個係數）＋凹度項，讓模板暈渲最像照片（Huber 穩健迴歸）→ 模板暈渲 S0；
#     4) 比值圖 Q＝照片／S0：>1 代表照片這裡比模板更朝光，<1 更背光；
#     5) 坡度修正：把暈渲對坡度 (p,q) 線性化，δS ≈ Sp·δp＋Sq·δq；比值只告訴我們「沿光方向」的坡度差（光度測斜的單分量）；
#        多張照片（各自光照方向不同）一起解，兩個分量都約束得到；
#     6) 積分成深度修正 δD：直接在深度上做 Gauss-Newton 最小平方（＝Poisson 積分＋彎曲能量正則＋拉回模板＋邊界固定 0），
#        每輪用新深度重新取樣、重新算暈渲；
#     7) δD 沿 Y 加到模板網格正面頂點（羽化）→ 跟標準答案比。
#   只用 numpy／scipy／Pillow；不用任何學習模型。
#
# 用法（DGX ~/projects/face-more，compose 服務 fm）：
#   docker compose run --rm -T fm python -X utf8 /fm/src/face_more_hillshade.py gt [--heads t01,..] [--lam 30] [--mu 0.02] [--views front,q34L,q34R] [--tag x]
#   docker compose run --rm -T fm python -X utf8 /fm/src/face_more_hillshade.py sweep
#   docker compose run --rm -T fm python -X utf8 /fm/src/face_more_hillshade.py hero [...]
#   docker compose run --rm -T fm python -X utf8 /fm/src/face_more_hillshade.py fig
import os, sys, json, math, time
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl
from scipy import ndimage as ndi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M      # noqa: E402
F, G = M.F, M.G

OUT = os.path.join(M.FM, "out", "hillshade")
STEP = 1.0                    # 高度格 mm
DEF = dict(lam=30.0, mu=0.02, views="front,q34L,q34R", iters=4, curv=1, clip=6.0, edge=6.0, huber=0.04, gamma=2.2, sm=1.0, lim=8.0,
           base="m00", lowsig=10.0, relight=0, shl=2, nsm=0.0)


# ---------------------------------------------------------------------------------------------
# 高度格
# ---------------------------------------------------------------------------------------------
class Grid:
    def __init__(self, dm, step=STEP):
        k = int(round(step / (dm.xs[1] - dm.xs[0])))
        self.xs, self.zs = dm.xs[::k], dm.zs[::k]
        self.D0 = dm.Y[::k, ::k].astype(float).copy()
        self.h = step
        self.X, self.Z = np.meshgrid(self.xs, self.zs)
        self.shape = self.D0.shape


def grad(D, h):
    """中央差分（邊界／nan 旁用單邊）"""
    Dz, Dx = np.gradient(D, h)
    return Dx, Dz


def normals(p, q):
    n = np.stack([-p, np.ones_like(p), -q], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True)


def sh9(n):
    x, y, z = n[..., 0], n[..., 1], n[..., 2]
    return np.stack([np.ones_like(x), x, y, z, x * y, x * z, y * z, x * x - y * y, 3 * z * z - 1], -1)


def lap(D, h):
    Dp = np.where(np.isfinite(D), D, 0)
    return (np.roll(Dp, 1, 0) + np.roll(Dp, -1, 0) + np.roll(Dp, 1, 1) + np.roll(Dp, -1, 1) - 4 * Dp) / (h * h)


def bilinear(img, u, v):
    H, W = img.shape[:2]
    u = np.clip(u - 0.5, 0, W - 1.001); v = np.clip(v - 0.5, 0, H - 1.001)
    u0 = np.floor(u).astype(int); v0 = np.floor(v).astype(int); a = u - u0; b = v - v0
    return ((1 - a) * (1 - b) * img[v0, u0] + a * (1 - b) * img[v0, u0 + 1] + (1 - a) * b * img[v0 + 1, u0] + a * b * img[v0 + 1, u0 + 1])


def lum(img, gamma):
    L = (0.299 * img[..., 0] + 0.587 * img[..., 1] + 0.114 * img[..., 2]) / 255.0
    return np.clip(L, 1e-3, 1) ** gamma


# ---------------------------------------------------------------------------------------------
# 遮罩：臉部 ROI、眼／眉／唇／鼻孔排除
# ---------------------------------------------------------------------------------------------
def masks(g, mp, hero=False):
    P = {k: np.array(v["xyz"], float) for k, v in mp["points"].items()}
    X, Z = g.X, g.Z
    zp = float(np.mean([P[k][2] for k in ("eye_in_R", "eye_in_L", "eye_out_R", "eye_out_L")]))
    zme = P["pg"][2] - 8 if "pg" in P else zp - 125
    roi = np.isfinite(g.D0) & (np.abs(X) < 62) & (Z > zme) & (Z < zp + 48)
    p, q = grad(g.D0, g.h); n = normals(p, q)
    roi &= np.isfinite(n[..., 1]) & (n[..., 1] > 0.25)
    ex = np.zeros_like(roi)
    for s in ("R", "L"):
        a, b = P["eye_in_" + s], P["eye_out_" + s]
        c = (a + b) / 2; w = abs(a[0] - b[0]) / 2 + 5.0
        ex |= ((X - c[0]) / w) ** 2 + ((Z - c[2]) / 8.5) ** 2 < 1
        if hero:   # 眉毛：眼上 8～22 mm 的帶
            ex |= (np.abs(X - c[0]) < w + 6) & (Z > c[2] + 7) & (Z < c[2] + 24)
    if hero:       # 唇（顏色不同）、鼻孔
        m0, m1 = P["mouth_R"], P["mouth_L"]
        cz = (P["ls"][2] + P["li"][2]) / 2 if "li" in P else (m0[2] + m1[2]) / 2
        ex |= ((X / (abs(m0[0] - m1[0]) / 2 + 3)) ** 2 + ((Z - cz) / 10.0) ** 2) < 1
    if "sn" in P and "ala_R" in P:
        sn = P["sn"]; ax = abs(P["ala_R"][0] - P["ala_L"][0]) / 2
        ex |= (np.abs(X) < ax) & (Z > sn[2] - 2) & (Z < sn[2] + 6)
    # 耳朵、髮際不用
    return roi, roi & ~ex, zp


# ---------------------------------------------------------------------------------------------
# 取樣：模板格點 → 照片亮度（含背面／遮擋剔除）
# ---------------------------------------------------------------------------------------------
def sample_view(g, D, cam, img_lum, valid):
    P3 = np.stack([g.X, D, g.Z], -1)
    ok = valid & np.isfinite(D)
    uv = np.full(g.shape + (2,), np.nan)
    Xp = P3[ok]
    uv_ok = F.project(cam, Xp)
    uv[ok] = uv_ok
    # 遮擋：相機深度 z-buffer（2 px 一格）
    dep = np.full(g.shape, np.nan)
    dep[ok] = (Xp - F.C0) @ cam["R"][2]
    vis = ok.copy()
    bu = np.floor(uv_ok / 2.0).astype(int)
    key = bu[:, 0] * 100000 + bu[:, 1]
    d = dep[ok]
    order = np.argsort(d)
    first = {}
    vk = np.ones(len(d), bool)
    mins = {}
    for i in order:
        k = key[i]
        if k in mins:
            if d[i] > mins[k] + 1.5: vk[i] = False
        else:
            mins[k] = d[i]
    vis[ok] = vk
    I = np.full(g.shape, np.nan)
    I[vis] = bilinear(img_lum, uv[vis][:, 0], uv[vis][:, 1])
    return I, vis


def view_dir(cam):
    return -cam["R"][2]          # 從臉指向相機


# ---------------------------------------------------------------------------------------------
# 擬合「太陽」：S(n) = SH9(n)·c ＋ k·凹度（Huber IRLS）
# ---------------------------------------------------------------------------------------------
SHL = [2]


def fit_light(n, curv, I, m, huber, use_curv=True):
    A = sh9(n[m])[:, :(4 if SHL[0] == 1 else 9)]
    if use_curv: A = np.concatenate([A, curv[m][:, None]], 1)
    y = I[m]; w = np.ones(len(y))
    for _ in range(8):
        c = np.linalg.lstsq(A * w[:, None], y * w, rcond=None)[0]
        r = y - A @ c
        s = 1.4826 * np.median(np.abs(r)) + 1e-6
        a = np.abs(r) / (huber if huber > 0 else s)
        w = np.sqrt(np.where(a <= 1, 1.0, 1.0 / a))
        w = np.where(np.abs(r) > 4 * s, 0.0, w)   # 痣、雜點直接丟
    return c, w


def shade(c, n, curv, use_curv=True):
    k = 4 if SHL[0] == 1 else 9
    S = sh9(n)[..., :k] @ c[:k]
    if use_curv: S = S + c[k] * curv
    return S


def light_dir(c):
    """一階係數 → 等效太陽方向（模型座標）→ 方位角（從正前方往角色右為正）、高度角"""
    l = np.array([c[1], c[2], c[3]]); l /= np.linalg.norm(l) + 1e-12
    az = math.degrees(math.atan2(l[0], l[1])); el = math.degrees(math.asin(np.clip(l[2], -1, 1)))
    return az, el


# ---------------------------------------------------------------------------------------------
# 差分算子（只對未知格）
# ---------------------------------------------------------------------------------------------
def build_ops(sol, h):
    """sol：要解的格（bool）。回傳 idx、Gx、Gz、L（對未知 δD 的線性算子；格外 δD＝0 → 邊界條件）"""
    H, W = sol.shape
    idx = -np.ones(sol.shape, int); idx[sol] = np.arange(sol.sum())
    N = int(sol.sum())
    ii, jj = np.nonzero(sol)
    rows, cols, vals = [], [], []
    def op(stencil):
        R, Cc, Vv = [], [], []
        for (di, dj, wv) in stencil:
            i2, j2 = ii + di, jj + dj
            okk = (i2 >= 0) & (i2 < H) & (j2 >= 0) & (j2 < W)
            k2 = np.full(len(ii), -1); k2[okk] = idx[i2[okk], j2[okk]]
            sel = k2 >= 0
            R.append(idx[ii[sel], jj[sel]]); Cc.append(k2[sel]); Vv.append(np.full(sel.sum(), wv))
        return sp.csr_matrix((np.concatenate(Vv), (np.concatenate(R), np.concatenate(Cc))), shape=(N, N))
    Gx = op([(0, 1, 0.5 / h), (0, -1, -0.5 / h)])
    Gz = op([(1, 0, 0.5 / h), (-1, 0, -0.5 / h)])
    L = op([(1, 0, 1 / h ** 2), (-1, 0, 1 / h ** 2), (0, 1, 1 / h ** 2), (0, -1, 1 / h ** 2), (0, 0, -4 / h ** 2)])
    return idx, Gx, Gz, L


# ---------------------------------------------------------------------------------------------
# 主解：照片組 → δD
# ---------------------------------------------------------------------------------------------
def solve(g, mp, imgs, cams, opt, hero=False, keep=None):
    t0 = time.time()
    SHL[0] = int(opt["shl"])
    roi, use, zp = masks(g, mp, hero)
    views = [v for v in opt["views"].split(",") if v]
    gam = float(opt["gamma"])
    Lm = {}
    for v in views:
        L = lum(imgs[v], gam)
        if opt["sm"] > 0: L = ndi.gaussian_filter(L, opt["sm"])
        Lm[v] = L
    # 未知格：ROI 往內縮 edge mm（外圈固定 0＝邊界條件，像 DEM 接合時周圍控制）
    inner = ndi.binary_erosion(roi, iterations=max(int(opt["edge"] / g.h), 1))
    sol = ndi.binary_dilation(inner, iterations=2) & roi
    idx, Gx, Gz, Lop = build_ops(sol, g.h)
    N = int(sol.sum())
    dD = np.zeros(N)
    D0 = g.D0
    if float(opt["nsm"]) > 0:      # 模板是平面三角形拼的 → 暈渲有刻面；先把模板高度輕微平滑再算法線（只影響暈渲，不改網格）
        fin = np.isfinite(D0)
        D0 = np.where(fin, nsmooth(np.where(fin, D0, 0), fin, float(opt["nsm"]) / g.h), np.nan)
    use_curv = bool(int(opt["curv"]))
    curv0 = ndi.gaussian_filter(np.where(np.isfinite(D0), lap(D0, g.h), 0), 1.0)
    p0, q0 = grad(D0, g.h); n0 = normals(p0, q0)
    lights = {}; S0s = {}; Is = {}; Ws = {}
    for v in views:
        I, vis = sample_view(g, D0, cams[v], Lm[v], roi)
        fac = (n0 @ view_dir(cams[v])) > 0.35
        m = use & vis & fac & np.isfinite(I)
        c, w = fit_light(n0, curv0, I, m, opt["huber"] if not hero else 0, use_curv)
        W = np.zeros(g.shape); W[m] = w
        lights[v] = c; Is[v] = I; Ws[v] = W
        S0s[v] = shade(c, n0, curv0, use_curv)
    hist = []
    lam, mu = float(opt["lam"]), float(opt["mu"])
    eps = 1e-3
    for it in range(int(opt["iters"])):
        D = D0.copy(); D[sol] += dD
        p, q = grad(D, g.h)
        curv = ndi.gaussian_filter(np.where(np.isfinite(D), lap(D, g.h), 0), 1.0)
        rows_J, rhs = [], []
        tot = 0.0; cnt = 0
        for v in views:
            I, vis = sample_view(g, D, cams[v], Lm[v], roi)
            n = normals(p, q)
            if int(opt["relight"]) and it > 0:      # 光跟形狀交替估（像 photoclinometry 反覆修正太陽角）
                mm = Ws[v] > 0
                lights[v], _ = fit_light(n, curv, I, mm & np.isfinite(I) & np.isfinite(n[..., 1]), opt["huber"] if not hero else 0, use_curv)
            c = lights[v]
            S = shade(c, n, curv, use_curv)
            Sp = (shade(c, normals(p + eps, q), curv, use_curv) - shade(c, normals(p - eps, q), curv, use_curv)) / (2 * eps)
            Sq = (shade(c, normals(p, q + eps), curv, use_curv) - shade(c, normals(p, q - eps), curv, use_curv)) / (2 * eps)
            w = Ws[v] * (vis & np.isfinite(I))
            sel = sol & (w > 0)
            wv = w[sol] * sel[sol]
            r = np.where(sel, I - S, 0)[sol]
            # 正規化：除以 S0 的尺度（比值空間）
            sc = 1.0 / max(np.median(S0s[v][sol & (w > 0)]), 1e-3)
            J = sp.diags(Sp[sol] * wv * sc) @ Gx + sp.diags(Sq[sol] * wv * sc) @ Gz
            if use_curv: J = J + sp.diags(c[-1] * wv * sc) @ Lop
            rows_J.append(J); rhs.append(r * wv * sc)
            tot += float(np.sum((r * wv * sc) ** 2)); cnt += int(sel.sum())
        A = sum(J.T @ J for J in rows_J)
        b = sum(J.T @ r for J, r in zip(rows_J, rhs))
        # 彎曲能量（薄板）＋拉回模板
        A = A + lam * 1e-3 * (Lop.T @ Lop) + mu * sp.identity(N)
        b = b - lam * 1e-3 * (Lop.T @ (Lop @ dD)) - mu * dD
        step = spl.spsolve(A.tocsc(), b)
        dD = np.clip(dD + step, -opt["lim"], opt["lim"])
        hist.append(dict(it=it, rms_ratio=math.sqrt(tot / max(cnt, 1)), step_rms=float(np.sqrt(np.mean(step ** 2)))))
    dDg = np.zeros(g.shape); dDg[sol] = dD
    # 羽化：邊界 edge 帶裡淡出
    dist = ndi.distance_transform_edt(roi) * g.h
    fe = np.clip(dist / max(opt["edge"], 1e-3), 0, 1)
    dDg = np.clip(dDg * fe, -opt["clip"], opt["clip"])
    info = dict(lights={v: dict(coef=lights[v].tolist(), az_el=light_dir(lights[v])) for v in views}, hist=hist, n_unknown=N,
                sec=round(time.time() - t0, 1))
    if keep is not None:
        p0, q0 = grad(D0, g.h)
        # 圖用：比值、坡度修正（沿光方向的分量）
        v = views[0]; c = lights[v]
        Sp = (shade(c, normals(p0 + eps, q0), curv0, use_curv) - shade(c, normals(p0 - eps, q0), curv0, use_curv)) / (2 * eps)
        Sq = (shade(c, normals(p0, q0 + eps), curv0, use_curv) - shade(c, normals(p0, q0 - eps), curv0, use_curv)) / (2 * eps)
        Q = Is[v] / S0s[v]
        gm = np.sqrt(Sp ** 2 + Sq ** 2) + 1e-6
        slope = (Is[v] - S0s[v]) / gm         # 沿 ∇S 方向的坡度差（無單位，tan）
        keep.update(dict(I=Is[v], S0=S0s[v], Q=Q, slope=slope, gdir=np.stack([Sp / gm, Sq / gm], -1), W=Ws[v], dD=dDg, roi=roi, use=use,
                         D0=D0, xs=g.xs, zs=g.zs, view=v))
    return dDg, info


# ---------------------------------------------------------------------------------------------
# δD → 網格
# ---------------------------------------------------------------------------------------------
def apply_mesh(V, T, g, dDg):
    N = M.vert_normals(V, T)
    fx = (V[:, 0] - g.xs[0]) / g.h; fz = (V[:, 2] - g.zs[0]) / g.h
    inside = (fx >= 0) & (fx <= len(g.xs) - 1) & (fz >= 0) & (fz <= len(g.zs) - 1)
    d = np.zeros(len(V))
    d[inside] = ndi.map_coordinates(dDg, [fz[inside], fx[inside]], order=1)
    # 只動「這格最前面那層」的頂點（後面、耳後不動）
    Dg = np.nan_to_num(g.D0, nan=-1e9)
    front = np.zeros(len(V), bool)
    front[inside] = V[inside, 1] > ndi.map_coordinates(Dg, [fz[inside], fx[inside]], order=1) - 3.0
    wgt = np.clip((N[:, 1] - 0.1) / 0.3, 0, 1) * front
    V2 = V.copy(); V2[:, 1] += d * wgt
    return V2


# ---------------------------------------------------------------------------------------------
# 標準答案
# ---------------------------------------------------------------------------------------------
_G = {}


def gt_grid(case):
    if "g" not in _G: _G["g"] = Grid(case["dm"])
    return _G["g"]


def nsmooth(E, m, sig):
    """遮罩內的正規化高斯平滑（只用 m 內的值；m 外也給出平滑延伸）"""
    a = ndi.gaussian_filter(np.where(m, E, 0.0), sig); b = ndi.gaussian_filter(m.astype(float), sig)
    return np.where(b > 1e-3, a / np.maximum(b, 1e-3), 0.0)


def truth_grid(case, g):
    Va, H = M.head_aligned(case["h"], case["sim"])
    return F.raster_depth(Va, H["T"], case["dm"])[::2, ::2]


def hp_err(V, T, case, g, Dt, roi, sig=8.0):
    """細節誤差：(重建−真值) 減掉 σ=8 mm 平滑後的 RMS（只看 0.5～1 mm 級的起伏，大形狀不算）"""
    tmp = type("D", (), {})(); tmp.xs, tmp.zs, tmp.Y = g.xs, g.zs, np.zeros(g.shape)
    Dp = F.raster_depth(V, T, tmp)
    m = roi & np.isfinite(Dp) & np.isfinite(Dt) & (np.abs(Dp - Dt) < 25)
    E = np.where(m, Dp - Dt, 0.0)
    hp = E - nsmooth(E, m, sig / g.h)
    return float(np.sqrt(np.mean(hp[m] ** 2))), float(np.sqrt(np.mean(E[m] ** 2)))


_CASE = {}


def run_gt(heads, opt, tag="", verbose=True):
    rows = []
    Vm0, Tm = M.model_mesh()
    for h in heads:
        if h not in _CASE:
            c_ = M.gt_case(h); g_ = gt_grid(c_); _CASE[h] = (c_, truth_grid(c_, g_))
        case, Dt = _CASE[h]
        g0 = gt_grid(case)
        roi0, _, _ = masks(g0, case["mp"])
        Vm, g = Vm0, g0
        if opt.get("base", "m00") == "lowtruth":
            # 模擬「大形狀已經由別的方法（點深度／克利金）做好」：模板＋（真值−模板）的 σ 平滑（只給低頻）
            m = roi0 & np.isfinite(Dt) & (np.abs(Dt - g0.D0) < 25)
            low = nsmooth(Dt - g0.D0, m, float(opt.get("lowsig", 10.0)) / g0.h)
            low *= np.clip(ndi.distance_transform_edt(roi0) * g0.h / 6.0, 0, 1)
            Vm = apply_mesh(Vm0, Tm, g0, low)
            g = Grid.__new__(Grid); g.__dict__.update(g0.__dict__); g.D0 = g0.D0 + low
        dDg, info = solve(g, case["mp"], case["imgs"], case["cams"], opt)
        V2 = apply_mesh(Vm, Tm, g, dDg)
        r = M.evaluate(V2, Tm, case, "hillshade")
        r["hp_rms"], r["all_rms"] = hp_err(V2, Tm, case, g0, Dt, roi0)
        r["base_hp_rms"], r["base_all_rms"] = hp_err(Vm, Tm, case, g0, Dt, roi0)
        r["dD_rms"] = float(np.sqrt(np.mean(dDg[dDg != 0] ** 2))) if (dDg != 0).any() else 0.0
        r["light_front"] = info["lights"].get("front", {}).get("az_el")
        r["sec"] = info["sec"]
        rows.append(r)
        if verbose:
            print(fmt2(h, dict(M.summarize([r]), **{k: r[k] for k in ("hp_rms", "base_hp_rms", "all_rms", "base_all_rms", "dD_rms")})), " %ss" % info["sec"], flush=True)
    s = M.summarize(rows)
    for k in ("hp_rms", "base_hp_rms", "all_rms", "base_all_rms", "dD_rms"):
        s[k] = round(float(np.mean([r[k] for r in rows])), 3)
    return rows, s


def fmt2(name, s):
    return M.fmt_row(name, s) + "  ‖ 細節 RMS %.3f（基底 %.3f）全 %.2f（基底 %.2f）δD %.2f" % (s["hp_rms"], s["base_hp_rms"], s["all_rms"], s["base_all_rms"], s["dD_rms"])


def parse(argv):
    a = {}; k = None
    for x in argv:
        if x.startswith("--"): k = x[2:]; a[k] = "1"
        elif k: a[k] = x; k = None
    return a


def opts_from(a):
    o = dict(DEF)
    for k in DEF:
        if k in a:
            o[k] = type(DEF[k])(a[k]) if not isinstance(DEF[k], str) else a[k]
    return o


def cmd_gt(a):
    opt = opts_from(a)
    heads = a.get("heads", ",".join(M.HEADS_TUNE)).split(",")
    rows, s = run_gt(heads, opt)
    print(fmt2("平均", s))
    tag = a.get("tag", "gt")
    M.jsave(dict(opt=opt, heads=heads, summary=s, rows=rows), os.path.join(OUT, "gt_%s.json" % tag))


def cmd_sweep(a):
    grid = []
    vs = a.get("vlist", "front;front,q34L,q34R").split(";")
    for views in vs:
        for lam in [float(x) for x in a.get("lams", "10,30,100").split(",")]:
            for mu in [float(x) for x in a.get("mus", "0.005,0.02").split(",")]:
                for curv in [int(x) for x in a.get("curvs", "1").split(",")]:
                    opt = dict(opts_from(a), views=views, lam=lam, mu=mu, curv=curv)
                    _, s = run_gt(a.get("heads", ",".join(M.HEADS_TUNE)).split(","), opt, verbose=False)
                    print("views=%-16s lam=%-5g mu=%-6g curv=%d | " % (views, lam, mu, curv) + fmt2("", s), flush=True)
                    grid.append(dict(opt=opt, summary=s))
    M.jsave(grid, os.path.join(OUT, "sweep_%s.json" % a.get("tag", "a")))


# ---------------------------------------------------------------------------------------------
# 主角
# ---------------------------------------------------------------------------------------------
def cmd_hero(a):
    opt = opts_from(a)
    if "views" not in a: opt["views"] = "front"
    case = M.hero_case()
    g = Grid(case["dm"])
    keep = {}
    dDg, info = solve(g, case["mp"], case["imgs"], case["cams"], opt, hero=True, keep=keep)
    V, T = M.hero_head_mesh()
    V2 = apply_mesh(V, T, g, dDg)
    print("主角：δD RMS %.2f mm、最大 %+.2f／%+.2f；光：%s；%ss" % (np.sqrt(np.mean(dDg[dDg != 0] ** 2)), dDg.min(), dDg.max(),
          {k: [round(x, 1) for x in v["az_el"]] for k, v in info["lights"].items()}, info["sec"]))
    for hrow in info["hist"]: print("  GN", hrow)
    os.makedirs(OUT, exist_ok=True)
    # 眼球等其他網格一起存（算圖用）
    Mg = M.read_glb(os.path.join(M.HERO, "01-hero.glb"))
    for tagname, VV in (("hero_hillshade", V2), ("hero_orig", V)):
        Vs, Ts, TPs, n0 = [VV], [T], [np.array(["face"] * len(T))], len(VV)
        for k, (Ve, Te) in Mg.items():
            if k == "low-poly":                     # MPFB 眼球
                Ve = M.gl_to_model(Ve)
                if (Ve[:, 2] > 1500).all():
                    Vs.append(Ve); Ts.append(Te + n0); TPs.append(np.array(["eyeL"] * len(Te))); n0 += len(Ve)
        M.save_mesh(os.path.join(OUT, tagname + ".npz"), np.vstack(Vs), np.vstack(Ts), np.concatenate(TPs))
    print("  網格名：", list(Mg.keys()))
    M.write_obj(os.path.join(OUT, "hero_hillshade_head.obj"), V2, T)
    np.savez_compressed(os.path.join(OUT, "hero_keep.npz"), **{k: np.asarray(v) for k, v in keep.items() if k != "view"})
    M.jsave(dict(opt=opt, info=info), os.path.join(OUT, "hero_info.json"))
    # 也存一份 GT 例子（t01）的過程圖資料
    case = M.gt_case(a.get("figh", "t01"))
    g2 = gt_grid(case); keep2 = {}
    o2 = opts_from(a); o2["views"] = a.get("gtviews", DEF["views"])
    dD2, info2 = solve(g2, case["mp"], case["imgs"], case["cams"], o2, keep=keep2)
    Va, H = M.head_aligned(case["h"], case["sim"])
    Dt = F.raster_depth(Va, H["T"], case["dm"])[::2, ::2]
    keep2["Dt"] = Dt
    np.savez_compressed(os.path.join(OUT, "gt_keep.npz"), **{k: np.asarray(v) for k, v in keep2.items() if k != "view"})


# ---------------------------------------------------------------------------------------------
# 圖（本機或 DGX 都可：python face_more_hillshade.py fig <hillshade 輸出夾> <網頁 img 夾> [gt 結果 json]）
# ---------------------------------------------------------------------------------------------
def _font(n):
    from PIL import ImageFont
    for f in (r"C:\Windows\Fonts\msjhbd.ttc", r"C:\Windows\Fonts\msjh.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"):
        if os.path.exists(f): return ImageFont.truetype(f, n)
    from PIL import ImageFont as IF
    return IF.load_default()


def _crop(K, A):
    m = K["roi"]
    ii, jj = np.nonzero(m)
    return A[ii.min():ii.max() + 1, jj.min():jj.max() + 1][::-1, ::-1]      # z 往上、角色右在畫面左


def _gray(A, m, lo=None, hi=None):
    v = A[m & np.isfinite(A)]
    lo = np.quantile(v, .02) if lo is None else lo; hi = np.quantile(v, .98) if hi is None else hi
    G_ = np.clip((A - lo) / max(hi - lo, 1e-9), 0, 1)
    out = np.stack([G_ * 255] * 3, -1)
    out[~(m & np.isfinite(A))] = (236, 236, 238)
    return out


def _div(A, m, lim):
    t = np.clip(np.nan_to_num(A) / lim, -1, 1)
    r = np.where(t > 0, 255, 255 * (1 + t)); b = np.where(t < 0, 255, 255 * (1 - t)); gch = 255 * (1 - np.abs(t))
    out = np.stack([r, gch, b], -1)
    out[~m] = (236, 236, 238)
    return out


def cmd_fig(argv):
    from PIL import Image, ImageDraw
    src, dst = argv[0], argv[1]
    gtj = json.load(open(argv[2], encoding="utf-8")) if len(argv) > 2 else None
    K = dict(np.load(os.path.join(src, "gt_keep.npz")))
    Hk = dict(np.load(os.path.join(src, "hero_keep.npz")))
    os.makedirs(dst, exist_ok=True)
    S = 290
    f24, f17, f15 = _font(24), _font(17), _font(15)
    def tile(K, A):
        im = Image.fromarray(_crop(K, A).astype(np.uint8)); w, h = im.size; k = S / max(w, h)
        im = im.resize((max(int(w * k), 1), max(int(h * k), 1)), Image.LANCZOS)
        b = Image.new("RGB", (S, S), (236, 236, 238)); b.paste(im, ((S - im.size[0]) // 2, (S - im.size[1]) // 2)); return b
    def panels(K, hero):
        m = K["roi"]; u = K["use"] & (K["W"] > 0)
        lim_s = np.quantile(np.abs(K["slope"][u]), .95) if u.any() else 1
        dD = K["dD"]; lim_d = max(np.quantile(np.abs(dD[m]), .99), 0.3)
        P = [(_gray(K["I"], m), "① 照片亮度（取到模板格上）", "灰＝排除（眼、眉、唇、鼻孔、被擋）"),
             (_gray(K["S0"], m), "② 模板暈渲（擬合的光）", "像地圖用太陽方位／高度角畫明暗"),
             (_div(np.where(u, K["Q"] - 1, 0), m, 0.25), "③ 比值圖＝照片÷暈渲", "紅＞1 更朝光、藍＜1 更背光（±25%）"),
             (_div(np.where(u, K["slope"], 0), m, lim_s), "④ 坡度修正（沿光方向）", "光度測斜：只知道沿光那一分量"),
             (_div(dD, m, lim_d), "⑤ 積分成深度修正 δD", "紅＝往前長、藍＝往後退（±%.1f mm）" % lim_d)]
        if not hero and "Dt" in K:
            Dt = K["Dt"]; tr = np.where(m & np.isfinite(Dt), Dt - K["D0"], 0)
            tr = tr - ndi.gaussian_filter(tr, 8) * 0  # 原樣
            P.append((_div(tr, m & np.isfinite(Dt), max(lim_d * 3, 2)), "⑥ 標準答案：真值−模板", "同色系（±%.1f mm）；大形狀交給別的方法" % max(lim_d * 3, 2)))
        return P
    PG = panels(K, False); PH = panels(Hk, True)
    LW = 0; W = S * 5 + 40; Hh = 120 + (S + 70) * 2 + 150
    Wd = max(W, 1500)
    img = Image.new("RGB", (Wd, Hh), (250, 249, 246)); d = ImageDraw.Draw(img)
    d.text((20, 14), "暈渲比值反推起伏（hillshade-ratio／photoclinometry）：照片明暗 ÷ 模板在擬合光下的暈渲 → 坡度修正 → 積分成深度修正", fill=(20, 20, 20), font=f24)
    d.text((20, 52), "地理對應：地圖暈渲用太陽方位角／高度角把 DEM 畫成明暗；行星地形反過來用單張影像的明暗量坡度（光度測斜）。這裡只解「相對模板」的修正，不從零解形狀。", fill=(70, 70, 70), font=f17)
    d.text((20, 78), "上排：標準答案頭 t01（ICT 算圖當照片）；下排：主角 AI 照片。兩排都是正面＋±25° 三張一起解，圖只畫正面那張。", fill=(70, 70, 70), font=f17)
    y = 112
    for row, (lab, P, KK) in enumerate((("標準答案 t01", PG, K), ("主角", PH, Hk))):
        d.text((20, y), lab, fill=(110, 50, 20), font=f24)
        y += 34
        P = P[:5] if row == 1 else P[:5] + []
        for j, (A, t1, t2) in enumerate(P[:5]):
            x = 20 + j * (S + 4)
            img.paste(tile(KK, A), (x, y))
            d.text((x + 4, y + S + 4), t1, fill=(20, 20, 20), font=f17)
            d.text((x + 4, y + S + 26), t2, fill=(90, 90, 90), font=f15)
        y += S + 56
    # 數字
    txt = []
    if gtj:
        s = gtj["summary"]
        txt.append("標準答案驗收組（%s）：固定點 中位數 %.2f／P90 %.2f mm（中性模板 %.2f／%.2f）；中線 RMS %.2f（模板 %.2f）；正面深度 RMS %.2f（模板 %.2f）；細節 RMS %.3f（模板 %.3f）"
                   % (",".join(gtj["heads"]), s["fixed_med"], s["fixed_p90"], s["model_fixed_med"], s["model_fixed_p90"], s["mid_rms"], s["model_mid_rms"],
                      s["surf_rms"], s["model_surf_rms"], s["hp_rms"], s["base_hp_rms"]))
    txt.append("比較：點深度工具 固定點 1.0／P90 3.0 mm、中線約 2 mm。暈渲比值只補 0.5～1 mm 的細部起伏（頰、法令紋），大形狀要先交給點深度／剪影類方法。")
    for k, t in enumerate(txt):
        d.text((20, y + 6 + k * 26), t, fill=(20, 20, 20), font=f17)
    img.save(os.path.join(dst, "hillshade_proc.jpg"), quality=85)
    print("存", os.path.join(dst, "hillshade_proc.jpg"), img.size)


def cmd_fast(a):
    """快速掃參數：只在高度格上量（D0＋δD vs 真值），不做網格指標"""
    heads = a.get("heads", ",".join(M.HEADS_TUNE)).split(",")
    combos = [dict(zip([kv.split("=")[0] for kv in c.split(":")], [kv.split("=")[1] for kv in c.split(":")])) for c in a["grid"].split(";")]
    for cb in combos:
        opt = opts_from(dict(a, **cb))
        A_, H_, B_, HB_ = [], [], [], []
        for h in heads:
            if h not in _CASE:
                c_ = M.gt_case(h); g_ = gt_grid(c_); _CASE[h] = (c_, truth_grid(c_, g_))
            case, Dt = _CASE[h]; g0 = gt_grid(case)
            roi0, _, _ = masks(g0, case["mp"])
            g = g0
            if opt["base"] == "lowtruth":
                m = roi0 & np.isfinite(Dt) & (np.abs(Dt - g0.D0) < 25)
                low = nsmooth(Dt - g0.D0, m, float(opt["lowsig"]) / g0.h) * np.clip(ndi.distance_transform_edt(roi0) * g0.h / 6.0, 0, 1)
                g = Grid.__new__(Grid); g.__dict__.update(g0.__dict__); g.D0 = g0.D0 + low
            cams = case["cams"]
            if int(dict(a, **cb).get("truecam", 0)):     # 診斷：真相機（真值→模型座標）
                s_, R_, t_ = case["sim"]
                cams = {}
                for v, ct in case["cams_true"].items():
                    # 真相機投影真值座標 X；模型座標 Y = s R X + t → X = R^T (Y − t)/s
                    cams[v] = dict(R=ct["R"] @ R_.T, s=ct["s"] / s_, t=None, _ct=ct, _sim=(s_, R_, t_))
                    Xc = (F.C0 - t_) @ R_ / s_
                    uv0 = G.proj(ct, Xc[None])[0]
                    cams[v]["t"] = uv0
            dDg, info = solve(g, case["mp"], case["imgs"], cams, opt)
            m = roi0 & np.isfinite(Dt) & np.isfinite(g.D0) & (np.abs(Dt - g.D0) < 25)
            _, use0, _ = masks(g0, case["mp"])
            mu_ = m & ndi.binary_erosion(use0, iterations=2)
            for D, LA, LH in ((g.D0 + dDg, A_, H_), (g.D0, B_, HB_)):
                E = np.where(m, D - Dt, 0.0); hp = E - nsmooth(E, m, 8.0 / g.h)
                LA.append(np.sqrt(np.mean(E[m] ** 2))); LH.append((np.sqrt(np.mean(hp[m] ** 2)), np.sqrt(np.mean(hp[mu_] ** 2))))
        H_ = np.array(H_); HB_ = np.array(HB_)
        print("%-60s 全 RMS %.3f（基底 %.3f）細節 RMS %.3f（基底 %.3f）皮膚區細節 %.3f（基底 %.3f）" % (str(cb), np.mean(A_), np.mean(B_), H_[:, 0].mean(), HB_[:, 0].mean(), H_[:, 1].mean(), HB_[:, 1].mean()), flush=True)


def cmd_diag(a):
    """訊號檢查：照片亮度能不能被「真值法線」解釋？比值殘差跟真的暈渲差相關多少？"""
    opt = opts_from(a)
    for h in a.get("heads", "t01,t02").split(","):
        case = M.gt_case(h); g = gt_grid(case); Dt = truth_grid(case, g)
        roi, use, zp = masks(g, case["mp"])
        for v in opt["views"].split(","):
            L = lum(case["imgs"][v], opt["gamma"])
            if opt["sm"] > 0: L = ndi.gaussian_filter(L, opt["sm"])
            for nm, D in (("模板", g.D0), ("真值", np.where(np.isfinite(Dt), Dt, g.D0))):
                I, vis = sample_view(g, D, case["cams"][v], L, roi)
                p, q = grad(D, g.h); n = normals(p, q)
                cv = ndi.gaussian_filter(np.where(np.isfinite(D), lap(D, g.h), 0), 1.0)
                m = use & vis & np.isfinite(I) & np.isfinite(n[..., 1]) & ((n @ view_dir(case["cams"][v])) > 0.35)
                for uc in (0, 1):
                    c, w = fit_light(n, cv, I, m, opt["huber"], bool(uc))
                    S = shade(c, n, cv, bool(uc))
                    r = (I - S)[m]
                    print(h, v, nm, "凹度項" if uc else "無凹度", "殘差 RMS/亮度中位 = %.4f / %.4f  R2=%.3f  光=%s" % (np.sqrt(np.mean(r ** 2)), np.median(I[m]), 1 - np.var(r) / np.var(I[m]), [round(x, 1) for x in light_dir(c)]))
            # 模板光照下：真值暈渲差 vs 照片殘差
            I, vis = sample_view(g, g.D0, case["cams"][v], L, roi)
            p0, q0 = grad(g.D0, g.h); n0 = normals(p0, q0); cv0 = ndi.gaussian_filter(np.where(np.isfinite(g.D0), lap(g.D0, g.h), 0), 1.0)
            m = use & vis & np.isfinite(I) & ((n0 @ view_dir(case["cams"][v])) > 0.35)
            c, w = fit_light(n0, cv0, I, m, opt["huber"], True)
            Dtt = np.where(np.isfinite(Dt), Dt, g.D0); pt, qt = grad(Dtt, g.h); nt = normals(pt, qt)
            cvt = ndi.gaussian_filter(lap(Dtt, g.h), 1.0)
            dS_true = shade(c, nt, cvt, True) - shade(c, n0, cv0, True)
            dS_obs = I - shade(c, n0, cv0, True)
            mm = m & np.isfinite(dS_true)
            print("   相關(照片殘差, 真值暈渲差) = %.3f ; RMS 真 %.4f 觀 %.4f" % (np.corrcoef(dS_true[mm], dS_obs[mm])[0, 1], np.std(dS_true[mm]), np.std(dS_obs[mm])))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "gt"
    if cmd == "fig":
        cmd_fig(sys.argv[2:]); sys.exit()
    a = parse(sys.argv[2:])
    dict(gt=cmd_gt, sweep=cmd_sweep, hero=cmd_hero, diag=cmd_diag, fast=cmd_fast)[cmd](a)
