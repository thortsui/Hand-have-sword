# 主角臉「更多建模方法」第 11 項：hachure-gradient「暈滃線／結構線 → 坡向場積分」
#   地理對應：暈滃線（hachure）是沿「最大坡度方向」畫的短線，線的方向＝坡向（aspect），線越密越粗＝越陡（坡度 slope）；
#             Lehmann 暈滃線規則：光從正上方照，越陡越暗。坡度坡向圖（slope／aspect map）是同一份資訊的數字版。
#             從一張暈滃線圖重建地形＝把「坡向＋坡度」當梯度場，做 Poisson 積分（最小平方），再用高程點（spot height）定絕對高度。
#   人臉做法（相對模板，不從零解；不用任何學習模型）：
#     1) 正射化：模板頭（GT 用 ICT 中性 m00、主角用目前 MPFB 頭）的正面高度格（1 mm）每格投影到照片取亮度 → 「正射照片」I(x,z)；
#     2) 結構線：在 I 上算結構張量（影像梯度外積，高斯平均）→ 每格主方向 θ_I、一致度 coherence、能量；
#        同樣在「模板在擬合光下的暈渲」S0 上算 θ_S（2 階球諧光，Huber 穩健擬合，跟照片同光）；
#     3) 暈滃線（坡向）：模板坡向旋轉 Δθ＝θ_I−θ_S（照片結構線跟模板結構線差多少，坡向就轉多少；線沒有正負，正負號用模板的「上坡」定）；
#        坡度（線密度）：沿新坡向，解「擬合光下的暈渲＝照片亮度」的一維方程（Lehmann 的「越陡越暗」推廣到斜光）；
#     4) Poisson 積分：最小平方解 δD 使 ∇(D0+δD) ≈ 暈滃線場（權重＝一致度×亮度靈敏度×非陰影），加薄板彎曲正則＋拉回模板，ROI 外圈固定 0；
#     5) 高程點：點深度工具的 BA 量測點（固定點＋中線點，跟主角流程同一套）當軟約束，定絕對深度；
#     6) δD 沿 Y 加到模板網格正面頂點 → 跟標準答案比（M.evaluate）。
#   只用 numpy／scipy／Pillow。
#
# 用法（DGX ~/projects/face-more，compose 服務 fm）：
#   python -X utf8 /fm/src/face_more_hachure-gradient.py gt [--set tune|test] [--dir strel] [--mag tone] [--anch 1] [--tag x]
#   python -X utf8 /fm/src/face_more_hachure-gradient.py sweep [--set tune]
#   python -X utf8 /fm/src/face_more_hachure-gradient.py hero [...]
#   python face_more_hachure-gradient.py fig <輸出夾> <網頁 img 夾>          （本機也可）
#   python face_more_hachure-gradient.py skin <算圖夾> <網頁 img 夾>         （拼三視角膚色圖）
import os, sys, json, math, time
import numpy as np
from scipy import ndimage as ndi

KEY = "hachure-gradient"
STEP = 1.0
DEF = dict(dir="st", mag="tone", views="front", lam=100.0, mu=0.0003, iters=2, edge=6.0, clip=8.0, gamma=2.2, sm=1.0,
           sig_i=3.0, maxrot=45.0, wmin=0.0, anch=1, kap=40.0, asig=6.0, hw=1.0, cohp=1.0)

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] in ("fig", "skin"):
    M = F = G = None
else:
    import scipy.sparse as sp
    import scipy.sparse.linalg as spl
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import face_more_gt as M      # noqa: E402
    F, G = M.F, M.G
    OUT = os.path.join(M.FM, "out", KEY)


# ---------------------------------------------------------------------------------------------
# 高度格、梯度、光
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
    Dz, Dx = np.gradient(D, h)
    return Dx, Dz


def normals(p, q):
    n = np.stack([-p, np.ones_like(p), -q], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True)


def sh9(n):
    x, y, z = n[..., 0], n[..., 1], n[..., 2]
    return np.stack([np.ones_like(x), x, y, z, x * y, x * z, y * z, x * x - y * y, 3 * z * z - 1], -1)


def bilinear(img, u, v):
    H, W = img.shape[:2]
    u = np.clip(u - 0.5, 0, W - 1.001); v = np.clip(v - 0.5, 0, H - 1.001)
    u0 = np.floor(u).astype(int); v0 = np.floor(v).astype(int); a = u - u0; b = v - v0
    return ((1 - a) * (1 - b) * img[v0, u0] + a * (1 - b) * img[v0, u0 + 1] + (1 - a) * b * img[v0 + 1, u0] + a * b * img[v0 + 1, u0 + 1])


def lum(img, gamma):
    L = (0.299 * img[..., 0] + 0.587 * img[..., 1] + 0.114 * img[..., 2]) / 255.0
    return np.clip(L, 1e-3, 1) ** gamma


def fit_light(n, I, m):
    """S(n)＝SH9(n)·c，Huber IRLS；大殘差（投射陰影、痣）權重 0"""
    A = sh9(n[m]); y = I[m]; w = np.ones(len(y))
    for _ in range(8):
        c = np.linalg.lstsq(A * w[:, None], y * w, rcond=None)[0]
        r = y - A @ c
        s = 1.4826 * np.median(np.abs(r)) + 1e-6
        a = np.abs(r) / (1.5 * s)
        w = np.sqrt(np.where(a <= 1, 1.0, 1.0 / a))
        w = np.where(np.abs(r) > 4 * s, 0.0, w)
    W = np.zeros(m.shape); W[m] = w
    return c, W


def shade(c, n):
    return sh9(n) @ c


def nsmooth(E, m, sig):
    a = ndi.gaussian_filter(np.where(m, E, 0.0), sig); b = ndi.gaussian_filter(m.astype(float), sig)
    return np.where(b > 1e-3, a / np.maximum(b, 1e-3), 0.0)


# ---------------------------------------------------------------------------------------------
# 遮罩（臉部 ROI；排除眼、眉、唇、鼻孔）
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
        if hero:
            ex |= (np.abs(X - c[0]) < w + 6) & (Z > c[2] + 7) & (Z < c[2] + 24)
    if hero:
        m0, m1 = P["mouth_R"], P["mouth_L"]
        cz = (P["ls"][2] + P["li"][2]) / 2 if "li" in P else (m0[2] + m1[2]) / 2
        ex |= ((X / (abs(m0[0] - m1[0]) / 2 + 3)) ** 2 + ((Z - cz) / 10.0) ** 2) < 1
    if "sn" in P and "ala_R" in P:
        sn = P["sn"]; ax = abs(P["ala_R"][0] - P["ala_L"][0]) / 2
        ex |= (np.abs(X) < ax) & (Z > sn[2] - 2) & (Z < sn[2] + 6)
    return roi, roi & ~ex


# ---------------------------------------------------------------------------------------------
# 正射化：格點 → 照片（z-buffer 遮擋）
# ---------------------------------------------------------------------------------------------
def sample_view(g, D, cam, img_lum, valid):
    P3 = np.stack([g.X, D, g.Z], -1)
    ok = valid & np.isfinite(D)
    Xp = P3[ok]
    uv = F.project(cam, Xp)
    d = (Xp - F.C0) @ cam["R"][2]
    bu = np.floor(uv / 2.0).astype(np.int64)
    key = bu[:, 0] * 100000 + bu[:, 1]
    order = np.lexsort((d, key))
    ks, ds = key[order], d[order]
    first = np.r_[True, ks[1:] != ks[:-1]]
    grp = np.cumsum(first) - 1
    dmin = ds[first][grp]
    vk = np.empty(len(d), bool); vk[order] = ds <= dmin + 1.5
    vis = ok.copy(); vis[ok] = vk
    I = np.full(g.shape, np.nan)
    I[vis] = bilinear(img_lum, uv[vk][:, 0], uv[vk][:, 1])
    return I, vis


def view_dir(cam):
    return -cam["R"][2]


# ---------------------------------------------------------------------------------------------
# 結構張量（結構線）
# ---------------------------------------------------------------------------------------------
def struct_tensor(A, m, h, sig_i):
    Af = nsmooth(A, m, 1.0)
    gz, gx = np.gradient(Af, h)
    mm = m & ndi.binary_erosion(m, iterations=1)
    Jxx = nsmooth(gx * gx, mm, sig_i / h); Jzz = nsmooth(gz * gz, mm, sig_i / h); Jxz = nsmooth(gx * gz, mm, sig_i / h)
    th = 0.5 * np.arctan2(2 * Jxz, Jxx - Jzz)           # 主方向（跨過等亮線的方向）
    tr = Jxx + Jzz; df = np.sqrt((Jxx - Jzz) ** 2 + 4 * Jxz ** 2)
    l1, l2 = (tr + df) / 2, (tr - df) / 2
    coh = np.where(tr > 1e-12, (l1 - l2) / np.maximum(l1 + l2, 1e-12), 0.0)
    return th, coh, np.sqrt(np.maximum(l1, 0))


def wrap_half(a):
    """軸角差包到 (−π/2, π/2]（線沒有正負）"""
    return (a + np.pi / 2) % np.pi - np.pi / 2


# ---------------------------------------------------------------------------------------------
# 暈滃線場：坡向 a（單位向量）＋坡度 t（tan）＋權重 w
# ---------------------------------------------------------------------------------------------
def hachure_field(g, D, I, c, use_w, opt):
    p0, q0 = grad(D, g.h)
    s0 = np.hypot(p0, q0)
    ang0 = np.arctan2(q0, p0)                            # 模板坡向（往上坡＝往前長的方向）
    m = use_w > 0
    S = shade(c, normals(p0, q0))
    thI, cohI, eI = struct_tensor(I, m, g.h, opt["sig_i"])
    thS, cohS, eS = struct_tensor(S, m, g.h, opt["sig_i"])
    dth = np.zeros(g.shape)
    if opt["dir"] == "tmpl":
        ang = ang0
    elif opt["dir"] == "st":
        ax = thI
        flip = np.cos(ax - ang0) < 0
        ang = np.where(flip, ax + np.pi, ax)
        dth = wrap_half(ang - ang0)
    else:                                                # strel：模板坡向轉 Δθ＝照片結構線−模板暈渲結构線
        dth = np.clip(wrap_half(thI - thS), -math.radians(opt["maxrot"]), math.radians(opt["maxrot"]))
        ang = ang0 + dth
    a = np.stack([np.cos(ang), np.sin(ang)], -1)
    t = s0.copy(); sens = np.ones(g.shape)
    if opt["mag"] == "tone":
        # 沿坡向 a 解 S(n(t·a)) = I（一維牛頓，從模板坡度出發）
        eps = 1e-3
        for _ in range(6):
            f = shade(c, normals(t * a[..., 0], t * a[..., 1])) - I
            fp = (shade(c, normals((t + eps) * a[..., 0], (t + eps) * a[..., 1])) - shade(c, normals((t - eps) * a[..., 0], (t - eps) * a[..., 1]))) / (2 * eps)
            ok = np.abs(fp) > 1e-3
            t = np.where(ok & m, t - np.clip(f / np.where(ok, fp, 1), -0.3, 0.3), t)
            t = np.clip(t, 0, 3 * s0 + 0.5)
        sens = np.abs(fp)
        sens = sens / max(np.quantile(sens[m], 0.9), 1e-6) if m.any() else sens
        sens = np.clip(sens, 0, 1)
        # 解不出來（亮度在這個方向沒有單調解）的格：殘差大 → 不信
        res = np.abs(shade(c, normals(t * a[..., 0], t * a[..., 1])) - I)
        sc = np.quantile(res[m], 0.5) + 1e-4 if m.any() else 1
        sens = sens * np.exp(-(res / (4 * sc)) ** 2)
    elif opt["mag"] == "energy":
        r = np.clip(eI / np.maximum(eS, 1e-6), 0.5, 2.0)
        t = s0 * r
    w = use_w * np.where(np.isfinite(I), 1.0, 0.0) * (np.clip(cohI, 0, 1) ** opt["cohp"]) * sens
    w = np.where(w >= opt["wmin"], w, 0.0)
    hx, hz = t * a[..., 0], t * a[..., 1]
    return dict(hx=np.nan_to_num(hx), hz=np.nan_to_num(hz), w=np.nan_to_num(w), t=t, a=a, dth=dth, coh=cohI, S=S, s0=s0, ang0=ang0)


# ---------------------------------------------------------------------------------------------
# 差分算子
# ---------------------------------------------------------------------------------------------
def build_ops(sol, h):
    H, W = sol.shape
    idx = -np.ones(sol.shape, int); idx[sol] = np.arange(sol.sum())
    N = int(sol.sum())
    ii, jj = np.nonzero(sol)
    def op(stencil):
        R, Cc, Vv = [], [], []
        for (di, dj, wv) in stencil:
            i2, j2 = ii + di, jj + dj
            okk = (i2 >= 0) & (i2 < H) & (j2 >= 0) & (j2 < W)
            k2 = np.full(len(ii), -1); k2[okk] = idx[i2[okk], j2[okk]]
            sel = k2 >= 0
            R.append(idx[ii[sel], jj[sel]]); Cc.append(k2[sel]); Vv.append(np.full(sel.sum(), wv))
        return sp.csr_matrix((np.concatenate(Vv), (np.concatenate(R), np.concatenate(Cc))), shape=(N, N))
    # 前向差分（Poisson 用）＋拉普拉斯（薄板）
    Gx = op([(0, 1, 1 / h), (0, 0, -1 / h)])
    Gz = op([(1, 0, 1 / h), (0, 0, -1 / h)])
    L = op([(1, 0, 1 / h ** 2), (-1, 0, 1 / h ** 2), (0, 1, 1 / h ** 2), (0, -1, 1 / h ** 2), (0, 0, -4 / h ** 2)])
    return idx, Gx, Gz, L


def anchor_rows(g, idx, pts, D0):
    """高程點：每點 (x, y, z, σ) → 雙線性內插列（對 δD），目標 y − D0(x,z)"""
    rows, cols, vals, rhs, wts = [], [], [], [], []
    k = 0
    for (x, y, z, s) in pts:
        fx = (x - g.xs[0]) / g.h; fz = (z - g.zs[0]) / g.h
        j0, i0 = int(np.floor(fx)), int(np.floor(fz))
        if i0 < 0 or j0 < 0 or i0 + 1 >= g.shape[0] or j0 + 1 >= g.shape[1]: continue
        ax, az = fx - j0, fz - i0
        cs = [(i0, j0, (1 - ax) * (1 - az)), (i0, j0 + 1, ax * (1 - az)), (i0 + 1, j0, (1 - ax) * az), (i0 + 1, j0 + 1, ax * az)]
        if any(idx[i, j] < 0 for i, j, _ in cs): continue
        d0 = sum(wv * D0[i, j] for i, j, wv in cs)
        if not np.isfinite(d0) or abs(y - d0) > 15: continue
        for i, j, wv in cs:
            rows.append(k); cols.append(idx[i, j]); vals.append(wv)
        rhs.append(y - d0); wts.append(1.0 / s ** 2); k += 1
    if k == 0: return None
    A = sp.csr_matrix((vals, (rows, cols)), shape=(k, int((idx >= 0).sum())))
    return A, np.array(rhs), np.array(wts)


# ---------------------------------------------------------------------------------------------
# 主解
# ---------------------------------------------------------------------------------------------
def solve(g, mp, imgs, cams, opt, anchors=None, hero=False, keep=None):
    t0 = time.time()
    roi, use = masks(g, mp, hero)
    views = [v for v in opt["views"].split(",") if v]
    Lm = {}
    for v in views:
        L = lum(imgs[v], opt["gamma"])
        if opt["sm"] > 0: L = ndi.gaussian_filter(L, opt["sm"])
        Lm[v] = L
    inner = ndi.binary_erosion(roi, iterations=max(int(opt["edge"] / g.h), 1))
    sol = ndi.binary_dilation(inner, iterations=2) & roi
    idx, Gx, Gz, Lop = build_ops(sol, g.h)
    N = int(sol.sum())
    D0 = g.D0
    # 前向差分只在「右／上鄰也在解區內」的格有效
    okx = np.zeros(g.shape, bool); okx[:, :-1] = sol[:, :-1] & sol[:, 1:]
    okz = np.zeros(g.shape, bool); okz[:-1] = sol[:-1] & sol[1:]
    D0f = np.nan_to_num(D0)
    g0x = np.zeros(g.shape); g0x[:, :-1] = (D0f[:, 1:] - D0f[:, :-1]) / g.h
    g0z = np.zeros(g.shape); g0z[:-1] = (D0f[1:] - D0f[:-1]) / g.h
    AR = anchor_rows(g, idx, anchors, D0) if (anchors is not None and len(anchors)) else None
    dD = np.zeros(N)
    lights, hist, HF = {}, [], {}
    lam, mu = float(opt["lam"]), float(opt["mu"])
    for it in range(int(opt["iters"])):
        D = D0.copy(); D[sol] += dD
        p, q = grad(D, g.h); n = normals(p, q)
        A = lam * 1e-3 * (Lop.T @ Lop) + mu * sp.identity(N)
        b = np.zeros(N)
        for v in views:
            I, vis = sample_view(g, D, cams[v], Lm[v], roi)
            fac = (n @ view_dir(cams[v])) > 0.35
            m = use & vis & fac & np.isfinite(I)
            if it == 0 or v not in lights:
                c, Wr = fit_light(n, I, m)
                lights[v] = (c, Wr)
            c, Wr = lights[v]
            I = I / max(np.median(shade(c, n)[m]), 1e-3); c = c / max(np.median(shade(c, n)[m]), 1e-3)
            H = hachure_field(g, D, np.where(m, I, np.nan), c, np.where(m, Wr, 0.0), opt)
            HF[v] = H
            # 目標梯度（中心格的暈滃線向量），δ 目標＝h − ∇D0；在前向差分位置取兩格平均
            hx = H["hx"]; hz = H["hz"]; w = H["w"] * float(opt["hw"])
            tx = np.zeros(g.shape); tx[:, :-1] = 0.5 * (hx[:, :-1] + hx[:, 1:]) - g0x[:, :-1]
            tz = np.zeros(g.shape); tz[:-1] = 0.5 * (hz[:-1] + hz[1:]) - g0z[:-1]
            wx = np.zeros(g.shape); wx[:, :-1] = np.minimum(w[:, :-1], w[:, 1:]); wx *= okx
            wz = np.zeros(g.shape); wz[:-1] = np.minimum(w[:-1], w[1:]); wz *= okz
            WX = sp.diags(wx[sol]); WZ = sp.diags(wz[sol])
            A = A + Gx.T @ WX @ Gx + Gz.T @ WZ @ Gz
            b = b + Gx.T @ (wx[sol] * tx[sol]) + Gz.T @ (wz[sol] * tz[sol])
        if AR is not None:
            Aa, ra, wa = AR
            kap = float(opt["kap"])
            A = A + kap * (Aa.T @ sp.diags(wa) @ Aa); b = b + kap * (Aa.T @ (wa * ra))
        dD_new = spl.spsolve(A.tocsc(), b)
        hist.append(dict(it=it, step_rms=float(np.sqrt(np.mean((dD_new - dD) ** 2)))))
        dD = np.clip(dD_new, -opt["clip"], opt["clip"])
    dDg = np.zeros(g.shape); dDg[sol] = dD
    dist = ndi.distance_transform_edt(roi) * g.h
    dDg = dDg * np.clip(dist / max(opt["edge"], 1e-3), 0, 1)
    info = dict(n_unknown=N, hist=hist, sec=round(time.time() - t0, 1),
                n_anchor=0 if AR is None else int(len(AR[1])), lights={v: lights[v][0].tolist() for v in lights})
    if keep is not None:
        v = views[0]; H = HF[v]
        I, _ = sample_view(g, D0, cams[v], Lm[v], roi)
        keep.update(dict(I=I, S=H["S"], t=H["t"], a=H["a"], dth=H["dth"], coh=H["coh"], w=H["w"], s0=H["s0"], ang0=H["ang0"],
                         dD=dDg, roi=roi, use=use, D0=D0, xs=g.xs, zs=g.zs))
    return dDg, info


def apply_mesh(V, T, g, dDg):
    N = M.vert_normals(V, T)
    fx = (V[:, 0] - g.xs[0]) / g.h; fz = (V[:, 2] - g.zs[0]) / g.h
    inside = (fx >= 0) & (fx <= len(g.xs) - 1) & (fz >= 0) & (fz <= len(g.zs) - 1)
    d = np.zeros(len(V))
    d[inside] = ndi.map_coordinates(dDg, [fz[inside], fx[inside]], order=1)
    Dg = np.nan_to_num(g.D0, nan=-1e9)
    front = np.zeros(len(V), bool)
    front[inside] = V[inside, 1] > ndi.map_coordinates(Dg, [fz[inside], fx[inside]], order=1) - 3.0
    wgt = np.clip((N[:, 1] - 0.1) / 0.3, 0, 1) * front
    V2 = V.copy(); V2[:, 1] += d * wgt
    return V2


# ---------------------------------------------------------------------------------------------
# 高程點（點深度工具 BA）
# ---------------------------------------------------------------------------------------------
def ba_points(lab, mp, dm, cams0, asig):
    opts = G.ba_opts(dict(avg2="1"), dm)
    full = F.ba(lab, mp, list(F.VIEWS), cams0, opts)
    pts = []
    for i, n in enumerate(full["names"]):
        ty = lab["points"][n]["type"]
        if ty not in ("fixed", "midline") or n.startswith(("tragus", "ear_")): continue
        X = full["X"][i]; sy = math.sqrt(max(full["cov"][i][1][1], 0))
        pts.append((float(X[0]), float(X[1]), float(X[2]), max(sy, 0.5) * asig / 6.0 + 0.5))
    return pts, full


# ---------------------------------------------------------------------------------------------
# 標準答案
# ---------------------------------------------------------------------------------------------
_CASE = {}


def get_case(h):
    if h not in _CASE:
        c = M.gt_case(h)
        g = Grid(c["dm"])
        F._SIL["side"] = G.silhouette_from_render(h, G.SCEN["base"]["img"]["side"]); F.PERSP_F = None
        pts, full = ba_points(c["lab"], c["mp"], c["dm"], c["cams"], 6.0)
        Va, H = M.head_aligned(h, c["sim"])
        Dt = F.raster_depth(Va, H["T"], c["dm"])
        k = int(round(STEP / (c["dm"].xs[1] - c["dm"].xs[0])))
        _CASE[h] = (c, g, pts, full, Dt[::k, ::k])
    return _CASE[h]


def run_gt(heads, opt, verbose=True):
    rows = []
    Vm, Tm = M.model_mesh()
    for h in heads:
        case, g, pts, full, Dt = get_case(h)
        cams = full["cams"] if int(opt.get("bacam", 1)) else case["cams"]
        anch = pts if int(opt["anch"]) else None
        if float(opt["hw"]) == 0 and anch is None:
            dDg = np.zeros(g.shape); info = dict(sec=0)
        else:
            dDg, info = solve(g, case["mp"], case["imgs"], cams, opt, anchors=anch)
        V2 = apply_mesh(Vm, Tm, g, dDg)
        r = M.evaluate(V2, Tm, case, KEY)
        r["dD_rms"] = float(np.sqrt(np.mean(dDg[dDg != 0] ** 2))) if (dDg != 0).any() else 0.0
        # 坡向／坡度本身準不準（只看權重 > 0 的格）：暈滃線 vs 真值梯度
        rows.append(r)
        if verbose:
            print(M.fmt_row(h, M.summarize([r])), " δD %.2f  %ss" % (r["dD_rms"], info.get("sec")), flush=True)
    s = M.summarize(rows)
    s["dD_rms"] = round(float(np.mean([r["dD_rms"] for r in rows])), 2)
    return rows, s


def field_check(h, opt):
    """暈滃線場本身的準度：照片推的坡向／坡度 vs 真值，對比模板"""
    case, g, pts, full, Dt = get_case(h)
    keep = {}
    o = dict(opt); o["iters"] = 1
    solve(g, case["mp"], case["imgs"], full["cams"], o, anchors=None, keep=keep)
    pt, qt = grad(Dt, g.h)
    m = keep["use"] & (keep["w"] > 0.05) & np.isfinite(pt) & np.isfinite(qt) & (np.abs(Dt - g.D0) < 25)
    angt = np.arctan2(qt, pt); st = np.hypot(pt, qt)
    ang_h = np.arctan2(keep["a"][..., 1], keep["a"][..., 0])
    e_t = np.abs(wrap_half(keep["ang0"] - angt))[m]; e_h = np.abs(wrap_half(ang_h - angt))[m]
    wt = (st > 0.15)[m]
    vt = np.stack([pt, qt], -1)[m]; v0 = np.stack(grad(g.D0, g.h), -1)[m]; vh = (keep["a"] * keep["t"][..., None])[m]
    return dict(head=h, n=int(m.sum()),
                ang_tmpl_deg=float(np.degrees(np.median(e_t[wt]))), ang_hach_deg=float(np.degrees(np.median(e_h[wt]))),
                slope_err_tmpl=float(np.median(np.abs(keep["s0"][m] - st[m]))), slope_err_hach=float(np.median(np.abs(keep["t"][m] - st[m]))),
                vec_err_tmpl=float(np.median(np.linalg.norm(v0 - vt, axis=1))), vec_err_hach=float(np.median(np.linalg.norm(vh - vt, axis=1))))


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
    if "bacam" in a: o["bacam"] = int(a["bacam"])
    return o


def heads_of(a):
    s = a.get("set", "tune")
    if "heads" in a: return a["heads"].split(",")
    return list(M.HEADS_TUNE) if s == "tune" else list(M.HEADS_TEST) if s == "test" else list(M.HEADS_TUNE) + list(M.HEADS_TEST)


def cmd_gt(a):
    opt = opts_from(a); heads = heads_of(a)
    rows, s = run_gt(heads, opt)
    print(M.fmt_row("平均", s), " δD %.2f" % s["dD_rms"])
    M.jsave(dict(opt=opt, heads=heads, summary=s, rows=rows), os.path.join(OUT, "gt_%s.json" % a.get("tag", "gt")))


def cmd_field(a):
    opt = opts_from(a); out = []
    for h in heads_of(a):
        r = field_check(h, opt); out.append(r); print(r, flush=True)
    keys = [k for k in out[0] if k not in ("head",)]
    print("平均", {k: round(float(np.mean([r[k] for r in out])), 3) for k in keys})
    M.jsave(out, os.path.join(OUT, "field_%s.json" % a.get("tag", "a")))


def cmd_sweep(a):
    heads = heads_of(a); res = []
    base = opts_from(a)
    grid = [dict(hw=0, anch=0, label="模板（不動）"), dict(hw=0, anch=1, label="只有高程點")]
    for (d, mg, extra) in (("tmpl", "tone", {}), ("strel", "tmpl", dict(maxrot=15.0)), ("strel", "tone", dict(maxrot=15.0)), ("st", "tone", {})):
        for an in (0, 1):
            gg = dict(dir=d, mag=mg, anch=an, label="%s/%s/錨%d" % (d, mg, an)); gg.update(extra); grid.append(gg)
    for gg in grid:
        o = dict(base); o.update({k: v for k, v in gg.items() if k != "label"})
        _, s = run_gt(heads, o, verbose=False)
        print("%-18s " % gg["label"] + M.fmt_row("", s), " δD %.2f" % s["dD_rms"], flush=True)
        res.append(dict(opt=o, label=gg["label"], summary=s))
    M.jsave(res, os.path.join(OUT, "sweep_%s.json" % a.get("tag", "a")))


def cmd_sweep2(a):
    """參數掃描：lam、hw、sig_i、views"""
    heads = heads_of(a); res = []
    base = opts_from(a)
    spec = a.get("grid", "lam=10,30,100;hw=0.5,1,2;sig_i=2,3,5")
    for part in spec.split(";"):
        k, vs = part.split("=")
        for v in vs.split(","):
            o = dict(base); o[k] = type(DEF[k])(v) if not isinstance(DEF[k], str) else v
            _, s = run_gt(heads, o, verbose=False)
            print("%-14s " % ("%s=%s" % (k, v)) + M.fmt_row("", s), " δD %.2f" % s["dD_rms"], flush=True)
            res.append(dict(opt=o, summary=s))
    M.jsave(res, os.path.join(OUT, "sweep2_%s.json" % a.get("tag", "a")))


# ---------------------------------------------------------------------------------------------
# 主角
# ---------------------------------------------------------------------------------------------
def cmd_hero(a):
    opt = opts_from(a)
    case = M.hero_case()
    g = Grid(case["dm"])
    F._SIL.pop("side", None); F.PH = M.HERO; F.PERSP_F = None
    pts, full = ba_points(case["lab"], case["mp"], case["dm"], case["cams"], 6.0)
    print("主角高程點 %d 個" % len(pts))
    keep = {}
    cams = full["cams"] if int(opt.get("bacam", 1)) else case["cams"]
    dDg, info = solve(g, case["mp"], case["imgs"], cams, opt, anchors=pts if int(opt["anch"]) else None, hero=True, keep=keep)
    V, T = M.hero_head_mesh()
    V2 = apply_mesh(V, T, g, dDg)
    nz = dDg[dDg != 0]
    print("主角：δD RMS %.2f mm、範圍 %+.2f／%+.2f；高程點 %d；%ss" % (np.sqrt(np.mean(nz ** 2)), nz.min(), nz.max(), info["n_anchor"], info["sec"]))
    os.makedirs(OUT, exist_ok=True)
    Mg = M.read_glb(os.path.join(M.HERO, "01-hero.glb"))
    Vs, Ts, TPs, n0 = [V2], [T], [np.array(["face"] * len(T))], len(V2)
    for k, (Ve, Te) in Mg.items():
        kl = k.lower()
        if "eye" in kl and "brow" not in kl and "lash" not in kl:
            Ve = M.gl_to_model(Ve)
            if (Ve[:, 2] > 1500).all():
                Vs.append(Ve); Ts.append(Te + n0); TPs.append(np.array(["eyeL"] * len(Te))); n0 += len(Ve)
    Vall = np.vstack(Vs)
    # face_skin_render 的 kind=ict 會加 dz＝(主角 GLB 眼睛高 − 1597.5)；這份網格已經是主角 GLB 座標 → 先扣回去
    ez = float(a.get("eyez", 1585.442))
    Vall = Vall - np.array([0, 0, ez - 1597.5])
    M.save_mesh(os.path.join(OUT, "hero_%s.npz" % KEY), Vall, np.vstack(Ts), np.concatenate(TPs))
    M.write_obj(os.path.join(OUT, "hero_%s_head.obj" % KEY), V2, T)
    np.savez_compressed(os.path.join(OUT, "hero_keep.npz"), **{k: np.asarray(v) for k, v in keep.items()})
    M.jsave(dict(opt=opt, info=info, anchors=pts), os.path.join(OUT, "hero_info.json"))
    # GT 示範頭的過程資料（圖用）
    h = a.get("figh", "t01")
    F._SIL.pop("side", None)
    c2, g2, pts2, full2, Dt = get_case(h)
    keep2 = {}
    dD2, _ = solve(g2, c2["mp"], c2["imgs"], full2["cams"], opt, anchors=pts2 if int(opt["anch"]) else None, keep=keep2)
    keep2["Dt"] = Dt
    # 最後誤差圖
    Vm, Tm = M.model_mesh()
    V3 = apply_mesh(Vm, Tm, g2, dD2)
    tmp = type("D", (), {})(); tmp.xs, tmp.zs, tmp.Y = g2.xs, g2.zs, np.zeros(g2.shape)
    keep2["Dp"] = F.raster_depth(V3, Tm, tmp)
    np.savez_compressed(os.path.join(OUT, "gt_keep.npz"), **{k: np.asarray(v) for k, v in keep2.items()})
    print("存", OUT)


# ---------------------------------------------------------------------------------------------
# 圖（本機）
# ---------------------------------------------------------------------------------------------
def _font(n):
    from PIL import ImageFont
    for f in (r"C:\Windows\Fonts\msjhbd.ttc", r"C:\Windows\Fonts\msjh.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"):
        if os.path.exists(f): return ImageFont.truetype(f, n)
    return ImageFont.load_default()


def _bbox(m):
    ii, jj = np.nonzero(m)
    return ii.min(), ii.max() + 1, jj.min(), jj.max() + 1


def _orient(A, bb):
    i0, i1, j0, j1 = bb
    return A[i0:i1, j0:j1][::-1, ::-1]       # z 往上、角色右在畫面左


BGc = (236, 236, 238)


def _gray(A, m):
    v = A[m & np.isfinite(A)]
    lo, hi = np.quantile(v, .02), np.quantile(v, .98)
    G_ = np.clip((np.nan_to_num(A) - lo) / max(hi - lo, 1e-9), 0, 1)
    out = np.stack([G_ * 255] * 3, -1); out[~(m & np.isfinite(A))] = BGc
    return out


def _div(A, m, lim):
    t = np.clip(np.nan_to_num(A) / lim, -1, 1)
    r = np.where(t > 0, 255, 255 * (1 + t)); b = np.where(t < 0, 255, 255 * (1 - t)); gch = 255 * (1 - np.abs(t))
    out = np.stack([r, gch, b], -1); out[~m] = BGc
    return out


def _hachures(K, slope, ang, w, m, S, base=None, col=(70, 40, 20), seed=1):
    """畫暈滃線：沿坡向的短線，越陡越密越粗（Lehmann）。回傳 PIL 圖（S×S）"""
    from PIL import Image, ImageDraw
    bb = _bbox(m); i0, i1, j0, j1 = bb
    H_, W_ = i1 - i0, j1 - j0
    k = S / max(H_, W_)
    im = Image.new("RGB", (S, S), (250, 247, 238)) if base is None else base.copy()
    d = ImageDraw.Draw(im)
    ox, oy = (S - W_ * k) / 2, (S - H_ * k) / 2
    rng = np.random.default_rng(seed)
    smax = np.quantile(slope[m], 0.95)
    sp_ = 2.2
    for zi in np.arange(i0 + 1, i1 - 1, sp_):
        for xj in np.arange(j0 + 1, j1 - 1, sp_):
            zz = zi + rng.uniform(-.8, .8); xx = xj + rng.uniform(-.8, .8)
            ii, jj = int(round(zz)), int(round(xx))
            if not m[ii, jj] or not np.isfinite(slope[ii, jj]): continue
            s = min(slope[ii, jj] / smax, 1.0)
            if rng.uniform() > 0.12 + 0.88 * s: continue            # 線密度＝坡度
            a = ang[ii, jj]; L = 1.6
            dx, dz = math.cos(a) * L, math.sin(a) * L
            # 畫面座標：x 反向、z 反向（z 往上）
            def P(x, z): return (ox + (j1 - 1 - x) * k, oy + (i1 - 1 - z) * k)
            alpha = (w[ii, jj] if w is not None else 1.0)
            c = tuple(int(255 - (255 - cc) * (0.35 + 0.65 * min(alpha * 1.5, 1))) for cc in col)
            d.line([P(xx - dx, zz - dz), P(xx + dx, zz + dz)], fill=c, width=max(1, int(round(0.6 + 2.4 * s))))
    return im


def _tile(K, A, m, S):
    from PIL import Image
    im = Image.fromarray(_orient(A, _bbox(m)).astype(np.uint8)); w, h = im.size; k = S / max(w, h)
    im = im.resize((max(int(w * k), 1), max(int(h * k), 1)), Image.LANCZOS)
    b = Image.new("RGB", (S, S), BGc); b.paste(im, ((S - im.size[0]) // 2, (S - im.size[1]) // 2)); return b


def cmd_fig(argv):
    from PIL import Image, ImageDraw
    src, dst = argv[0], argv[1]
    K = dict(np.load(os.path.join(src, "gt_keep.npz")))
    Hk = dict(np.load(os.path.join(src, "hero_keep.npz")))
    nums = json.load(open(os.path.join(src, "numbers.json"), encoding="utf-8")) if os.path.exists(os.path.join(src, "numbers.json")) else None
    S = 238; GAP = 6
    f26, f18, f15 = _font(26), _font(18), _font(15)
    def row(KK, gt):
        m = KK["roi"]; u = KK["use"] & np.isfinite(KK["I"])
        angh = np.arctan2(KK["a"][..., 1], KK["a"][..., 0])
        P = []
        P.append((_tile(KK, _gray(KK["I"], m), m, S), "① 正射照片", "模板格點投影到照片取亮度"))
        st = _hachures(KK, KK["t"], angh, np.clip(KK["w"] / max(np.quantile(KK["w"][u], .9), 1e-6), 0, 1), u, S, seed=2)
        P.append((st, "② 照片推出的暈滃線", "結構張量→線方向；亮度→線密度"))
        P.append((_hachures(KK, KK["s0"], KK["ang0"], None, m, S, col=(40, 60, 110), seed=2), "③ 模板的暈滃線", "模板頭本來的坡向／坡度"))
        lim = math.radians(30)
        P.append((_tile(KK, _div(np.where(u, KK["dth"], 0), m, lim), m, S), "④ 坡向轉角 Δθ", "照片結構線－模板結構線（±30°）"))
        dD = KK["dD"]; ld = max(np.quantile(np.abs(dD[m]), .99), 0.5)
        P.append((_tile(KK, _div(dD, m, ld), m, S), "⑤ Poisson 積分 δD", "紅＝往前、藍＝往後（±%.1f mm）" % ld))
        if gt:
            Dt = KK["Dt"]; mt = m & np.isfinite(Dt) & (np.abs(Dt - KK["D0"]) < 25)
            lt = max(np.quantile(np.abs((Dt - KK["D0"])[mt]), .95), 1)
            P.append((_tile(KK, _div(np.where(mt, Dt - KK["D0"], 0), mt, lt), mt, S), "⑥ 標準答案 真值－模板", "同色系（±%.1f mm）" % lt))
        else:
            P.append((_tile(KK, _div(np.where(u, KK["t"] - KK["s0"], 0), m, 0.4), m, S), "⑥ 坡度差（照片－模板）", "紅＝更陡、藍＝更緩（tan ±0.4）"))
        return P
    rows = [("標準答案頭 t01（ICT 算圖當照片）", row(K, True)), ("主角（AI 正面照片）", row(Hk, False))]
    Wd = 1500; Ht = 150 + len(rows) * (S + 92) + 130
    img = Image.new("RGB", (Wd, Ht), (250, 249, 246)); d = ImageDraw.Draw(img)
    d.text((20, 14), "暈滃線／結構線 → 坡向場積分（hachure-gradient）", fill=(20, 20, 20), font=f26)
    d.text((20, 52), "地理對應：暈滃線沿最大坡度方向畫，線的方向＝坡向、線越密越粗＝越陡。把它讀回「坡度坡向場」，再用 Poisson 積分成高程，高程點定絕對高度。", fill=(60, 60, 60), font=f18)
    d.text((20, 80), "人臉：照片正射到模板格 → 結構張量量出結構線方向，模板坡向依「照片結構線－模板結構線」轉角 → 沿坡向用亮度反解坡度（越陡越暗）", fill=(60, 60, 60), font=f18)
    d.text((20, 106), "→ 最小平方 Poisson 積分成深度修正 δD（薄板正則、外圈固定）→ 點深度工具量到的點當高程點 → 加到模板頭。全部 numpy／scipy，沒有 AI 模型。", fill=(60, 60, 60), font=f18)
    y = 146
    for lab, P in rows:
        d.text((20, y), lab, fill=(110, 50, 20), font=f18); y += 28
        for j, (tile, t1, t2) in enumerate(P):
            x = 20 + j * (S + GAP)
            img.paste(tile, (x, y))
            d.text((x + 2, y + S + 4), t1, fill=(20, 20, 20), font=f15)
            d.text((x + 2, y + S + 24), t2, fill=(100, 100, 100), font=f15)
        y += S + 64
    if nums:
        for k, t in enumerate(nums.get("lines", [])):
            d.text((20, y + k * 26), t, fill=(20, 20, 20), font=f18)
    img.save(os.path.join(dst, "%s_proc.jpg" % KEY), quality=85)
    print("存", os.path.join(dst, "%s_proc.jpg" % KEY), img.size)


def cmd_skin(argv):
    from PIL import Image, ImageDraw
    src, dst = argv[0], argv[1]
    S = 500; W = Image.new("RGB", (S * 3, S), (186, 186, 188)); d = ImageDraw.Draw(W); f = _font(18)
    for j, (v, lab) in enumerate((("front", "正面"), ("q34", "3/4"), ("side", "側面"))):
        im = Image.open(os.path.join(src, "%s__a__%s.png" % (KEY, v))).convert("RGBA").resize((S, S), Image.LANCZOS)
        b = Image.new("RGB", (S, S), (186, 186, 188)); b.paste(im, mask=im.split()[3]); W.paste(b, (j * S, 0))
        d.text((j * S + 12, 10), lab, fill=(40, 40, 40), font=f)
    d.text((12, S - 34), "暈滃線／結構線 → 坡向場積分（統一膚色）", fill=(20, 20, 20), font=_font(22))
    W.save(os.path.join(dst, "%s_skin.jpg" % KEY), quality=85)
    print("存", os.path.join(dst, "%s_skin.jpg" % KEY), W.size)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "gt"
    if cmd == "fig": cmd_fig(sys.argv[2:]); sys.exit()
    if cmd == "skin": cmd_skin(sys.argv[2:]); sys.exit()
    a = parse(sys.argv[2:])
    dict(gt=cmd_gt, sweep=cmd_sweep, sweep2=cmd_sweep2, hero=cmd_hero, field=cmd_field)[cmd](a)
