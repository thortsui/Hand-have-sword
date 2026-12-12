# face_tex 各方法共用的運算（去光照、校色、多頻段、泊松、克利金、對稱、特徵點對齊、程序紋理）
import math
import numpy as np
import face_tex_lib as L
import face_tex_bench as B

VIEWS = B.VIEWS


def copy_obs(obs):
    return dict(col={v: obs["col"][v].copy() for v in VIEWS}, w=dict(obs["w"]), cos=obs["cos"], vis=obs["vis"], xy=obs["xy"])


# ---------------------------------------------------------------------------------------------
# 球諧（SH）去光照
# ---------------------------------------------------------------------------------------------
def sh9(n):
    x, y, z = n[..., 0], n[..., 1], n[..., 2]
    return np.stack([np.ones_like(x), x, y, z, x * y, x * z, y * z, x * x - y * y, 3 * z * z - 1], -1)


def delight(h, obs, ref="front", irls=4, figs=None):
    """每張照片估 9 係數 SH 光照（每個顏色通道），陰影 S＝SH(n)·L，正規化成臉部中位數 1，albedo＝顏色／S。
    假設：大範圍的膚色近似常數（被 SH 吃掉的只有低頻），用 IRLS 把眉毛、嘴唇、鬍渣這種偏離的點降權。"""
    o = copy_obs(obs)
    face = h.face
    Sall = {}
    for v in VIEWS:
        m = obs["vis"][v] & face & (obs["w"][v] > 0.03)
        n = h.Nn[m]; c = obs["col"][v][m]
        Bm = sh9(n)
        Lc = np.zeros((9, 3)); wt = np.ones(len(c))
        for it in range(irls):
            for ch in range(3):
                sw = np.sqrt(wt)
                Lc[:, ch] = np.linalg.lstsq(Bm * sw[:, None], c[:, ch] * sw, rcond=None)[0]
            r = (c - Bm @ Lc).mean(1)
            s = 1.4826 * np.median(np.abs(r - np.median(r))) + 1e-6
            wt = 1 / (1 + (r / (2.5 * s)) ** 2)
        Sg = sh9(h.Nn) @ Lc
        med = np.median(Bm @ Lc, 0)
        Sg = Sg / med
        Sm = Sg.mean(2)
        Sg = np.clip(Sg, 0.25, None)
        o["col"][v] = np.where(obs["vis"][v][..., None], np.clip(obs["col"][v] / Sg, 0, 1), 0)
        # 陰影很暗的地方（背光、斜面）除完會放大雜訊、高光 → 降權（0.2 以下不用，0.5 以上全權）
        o["w"][v] = obs["w"][v] * np.clip((Sm - 0.2) / 0.3, 0, 1)
        Sall[v] = Sg
    # 各照片通道增益對齊到正面（重疊區中位數比）
    for v in VIEWS:
        if v == ref: continue
        m = obs["vis"][v] & obs["vis"][ref] & face & (obs["w"][v] > 0.05) & (obs["w"][ref] > 0.05)
        if m.sum() < 200: continue
        g = np.median(o["col"][ref][m], 0) / np.maximum(np.median(o["col"][v][m], 0), 1e-6)
        o["col"][v] = o["col"][v] * g
    if figs is not None:
        figs["shading_front"] = np.clip(Sall[ref] * 0.5, 0, 1)
    return o


# ---------------------------------------------------------------------------------------------
# 照片間校色（以正面為準）
# ---------------------------------------------------------------------------------------------
def color_match(h, obs, kind="reinhard", ref="mean", rounds=2):
    """ref="mean"：每張對到「其他照片的加權共識」（重疊區），做 rounds 輪；ref="front"：都對到正面。
    只用兩邊權重都 > 0.1 的格子；標準差比例截在 0.7～1.4（重疊區太小／角度太斜時不爆掉）。"""
    o = copy_obs(obs)
    def to_lab(c): return L.lin2lab(np.clip(c, 1e-6, 1))
    for rd in range(rounds if ref == "mean" else 1):
        for v in VIEWS:
            if ref != "mean" and v == ref: continue
            if ref == "mean":
                others = [u for u in VIEWS if u != v]
                num = sum(o["col"][u] * obs["w"][u][..., None] for u in others); den = sum(obs["w"][u] for u in others)
                R = to_lab(num / np.maximum(den, 1e-9)[..., None]); okr = den > 0.1
            else:
                R = to_lab(o["col"][ref]); okr = obs["w"][ref] > 0.1
            m = obs["vis"][v] & h.cov & (obs["w"][v] > 0.1) & okr
            if m.sum() < 500: continue
            A = to_lab(o["col"][v]); a, r = A[m], R[m]
            if kind == "reinhard":
                mu_a, sd_a = a.mean(0), a.std(0) + 1e-6; mu_r, sd_r = r.mean(0), r.std(0)
                k = np.clip(sd_r / sd_a, 0.7, 1.4)
                N = (A - mu_a) * k + mu_r
            else:   # 直方圖（每個 Lab 通道 CDF 對 CDF；範圍外線性外插）
                N = A.copy()
                for ch in range(3):
                    qs = np.linspace(1, 99, 99)
                    pa = np.percentile(a[:, ch], qs); pr = np.percentile(r[:, ch], qs)
                    pa = np.maximum.accumulate(pa + np.arange(len(pa)) * 1e-6)
                    y = np.interp(A[..., ch], pa, pr)
                    lo, hi = A[..., ch] < pa[0], A[..., ch] > pa[-1]
                    y = np.where(lo, pr[0] + (A[..., ch] - pa[0]), np.where(hi, pr[-1] + (A[..., ch] - pa[-1]), y))
                    N[..., ch] = y
            o["col"][v] = np.where(obs["vis"][v][..., None], np.clip(L.lab2lin(N), 0, 1), 0)
    return o


# ---------------------------------------------------------------------------------------------
# 多頻段（Laplacian pyramid）融合：低頻＝所有照片加權平均，高頻＝只取最佳視角（勝者遮罩逐層模糊）
# ---------------------------------------------------------------------------------------------
def _gpyr(a, n):
    import cv2
    p = [a]
    for _ in range(n - 1): p.append(cv2.pyrDown(p[-1]))
    return p


def _lpyr(a, n):
    import cv2
    g = _gpyr(a, n); out = []
    for i in range(n - 1):
        up = cv2.pyrUp(g[i + 1], dstsize=(g[i].shape[1], g[i].shape[0]))
        out.append(g[i] - up)
    out.append(g[-1]); return out


def pyramid_blend(h, obs, levels=7, split=3, hf_views=None, figs=None):
    """split：第 0..split−1 層（細）用勝者遮罩；之後（粗）用 cos 權重平均"""
    import cv2
    vs = list(VIEWS)
    W = np.stack([obs["w"][v] for v in vs], 0)
    win = np.argmax(W, 0); has = W.max(0) > 0
    cols = []
    for v in vs:
        c = obs["col"][v]; k = obs["vis"][v] & (obs["w"][v] > 0)
        cols.append(L.pushpull(c, k).astype(np.float32))
    lps = [_lpyr(c, levels) for c in cols]
    wav = [_gpyr(obs["w"][v].astype(np.float32), levels) for v in vs]
    wwin = [_gpyr(((win == i) & has).astype(np.float32), levels) for i in range(len(vs))]
    out = []
    for lv in range(levels):
        ws = wwin if lv < split else wav
        num = 0; den = 0
        for i in range(len(vs)):
            wl = ws[i][lv]
            if lv < split:     # 勝者遮罩也乘上「這張在這裡看得到」避免拿到補洞的值
                wl = wl * (wav[i][lv] > 1e-4)
            num = num + lps[i][lv] * wl[..., None]; den = den + wl
        out.append(num / np.maximum(den, 1e-6)[..., None])
    r = out[-1]
    for lv in range(levels - 2, -1, -1):
        r = cv2.pyrUp(r, dstsize=(out[lv].shape[1], out[lv].shape[0])) + out[lv]
    if figs is not None:
        figs["winner"] = np.where(has, win, -1)
    return r, W.sum(0)


# ---------------------------------------------------------------------------------------------
# 泊松（梯度域）：梯度取最佳視角、低頻拉向加權平均（screened Poisson）
# ---------------------------------------------------------------------------------------------
def poisson_blend(h, obs, lam=0.006, iters=500, figs=None):
    import scipy.sparse as sp
    from scipy.sparse.linalg import cg
    vs = list(VIEWS)
    W = np.stack([obs["w"][v] for v in vs], 0)
    win = np.argmax(W, 0); seen = W.max(0) > 0
    base, den = B.blend(obs)
    dom = seen & h.cov & ~h.iborder
    idx = -np.ones(dom.shape, np.int64); idx[dom] = np.arange(dom.sum())
    n = int(dom.sum())
    cols = np.stack([obs["col"][v] for v in vs], 0)
    rows, colsI, vals = [], [], []
    rhs = np.zeros((n, 3))
    diag = np.full(n, lam)
    Hh, Ww = dom.shape
    for dy, dx in ((0, 1), (1, 0)):
        a = dom[:Hh - dy, :Ww - dx] & dom[dy:, dx:]
        ia = idx[:Hh - dy, :Ww - dx][a]; ib = idx[dy:, dx:][a]
        ya, xa = np.nonzero(a); yb, xb = ya + dy, xa + dx
        la = win[ya, xa]; lb = win[yb, xb]
        # 梯度 g＝c(b)−c(a)：兩邊同一張就用那張；不同張就各自那張的差平均（兩張都要看得到）
        ga = cols[la, yb, xb] - cols[la, ya, xa]; gb = cols[lb, yb, xb] - cols[lb, ya, xa]
        va = obs_vis_stack(obs, vs)[la, yb, xb]; vb = obs_vis_stack(obs, vs)[lb, ya, xa]
        g = np.where((la == lb)[:, None], ga, np.where((va & vb)[:, None], (ga + gb) / 2, np.where(va[:, None], ga, gb)))
        rows += [ia, ib]; colsI += [ib, ia]; vals += [-np.ones(len(ia)), -np.ones(len(ia))]
        np.add.at(diag, ia, 1); np.add.at(diag, ib, 1)
        np.add.at(rhs, ia, -g); np.add.at(rhs, ib, g)
    A = sp.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(colsI))), shape=(n, n)) + sp.diags(diag)
    b0 = base[dom]
    rhs = rhs + lam * b0
    Minv = sp.diags(1 / diag)
    out = base.copy()
    x0 = np.take_along_axis(cols, win[None, ..., None], 0)[0][dom]
    for ch in range(3):
        x, info = cg(A, rhs[:, ch], x0=x0[:, ch], M=Minv, maxiter=iters, rtol=1e-6)
        out[..., ch][dom] = x
    if figs is not None:
        figs["winner"] = np.where(seen, win, -1)
    return out, den


_VS = {}


def obs_vis_stack(obs, vs):
    k = id(obs)
    if k not in _VS:
        _VS.clear(); _VS[k] = np.stack([obs["vis"][v] for v in vs], 0)
    return _VS[k]


# ---------------------------------------------------------------------------------------------
# 最佳視角（勝者全拿＋眾數平滑＋羽化）
# ---------------------------------------------------------------------------------------------
def bestview_blend(h, obs, feather=3.0):
    vs = list(VIEWS)
    W = np.stack([obs["w"][v] for v in vs], 0)
    win = np.argmax(W, 0); has = W.max(0) > 0
    oh = np.stack([((win == i) & has).astype(np.float32) for i in range(len(vs))], 0)
    # 眾數平滑（7×7）去掉零碎小塊
    oh = np.stack([L.gblur(o, 2.0) for o in oh], 0)
    win2 = np.argmax(oh * (W > 0), 0)
    oh = np.stack([((win2 == i) & has).astype(np.float32) for i in range(len(vs))], 0)
    oh = np.stack([L.gblur(o, feather) for o in oh], 0) * (W > 0)
    num = sum(obs["col"][v] * oh[i][..., None] for i, v in enumerate(vs))
    return num / np.maximum(oh.sum(0), 1e-9)[..., None], W.sum(0), win2


# ---------------------------------------------------------------------------------------------
# 加權中位數
# ---------------------------------------------------------------------------------------------
def wmedian_blend(h, obs):
    vs = list(VIEWS)
    C = np.stack([obs["col"][v] for v in vs], 0); W = np.stack([obs["w"][v] for v in vs], 0)
    Y = C @ np.array([0.2126, 0.7152, 0.0722])
    Y = np.where(W > 0, Y, np.inf)
    o = np.argsort(Y, 0)
    Ws = np.take_along_axis(W, o, 0); cs = np.cumsum(Ws, 0); tot = cs[-1]
    k = np.argmax(cs >= tot[None] * 0.5, 0)
    pick = np.take_along_axis(o, k[None], 0)[0]
    out = np.take_along_axis(C, pick[None, ..., None].repeat(3, -1), 0)[0]
    # 只有兩張時中位數＝其中一張 → 用跟加權平均的混合減少跳動
    avg, den = B.blend(obs)
    nvis = (W > 0).sum(0)
    out = np.where((nvis >= 3)[..., None], out, avg)
    return out, den


# ---------------------------------------------------------------------------------------------
# 網格圖：焊接頂點、測地距離、克利金
# ---------------------------------------------------------------------------------------------
def weld(h):
    if hasattr(h, "_weld"): return h._weld
    q = np.round(h.V / 0.01).astype(np.int64)
    _, inv = np.unique(q, axis=0, return_inverse=True)
    inv = inv.ravel(); nW = inv.max() + 1
    Vw = np.zeros((nW, 3)); np.add.at(Vw, inv, h.V); Vw /= np.bincount(inv, minlength=nW)[:, None]
    Tw = inv[h.T]
    import scipy.sparse as sp
    e = np.concatenate([Tw[:, [0, 1]], Tw[:, [1, 2]], Tw[:, [2, 0]]]); e = np.sort(e, 1); e = np.unique(e, axis=0)
    d = np.linalg.norm(Vw[e[:, 0]] - Vw[e[:, 1]], axis=1)
    G = sp.csr_matrix((np.concatenate([d, d]), (np.concatenate([e[:, 0], e[:, 1]]), np.concatenate([e[:, 1], e[:, 0]]))), shape=(nW, nW))
    h._weld = (inv, Vw, Tw, G); return h._weld


def vert_sample(h, img, inv, nW):
    """每個焊接頂點的值：在它所有 UV 位置的貼圖格取值平均"""
    R = h.res
    ui = np.clip((h.UV[:, 0] * R).astype(int), 0, R - 1); vi = np.clip((h.UV[:, 1] * R).astype(int), 0, R - 1)
    val = img[vi, ui]
    ok = h.cov[vi, ui]
    sh = (nW,) + val.shape[1:]
    s = np.zeros(sh); c = np.zeros(nW)
    np.add.at(s, inv[ok], val[ok]); np.add.at(c, inv[ok], 1)
    return s / np.maximum(c, 1).reshape((-1,) + (1,) * (len(sh) - 1)), c > 0


def krig_vertices(h, vals, conf, thr=0.15, rng_mm=14.0, nug=0.15, K=24, limit=60.0, figs=None):
    """普通克利金（指數共變異、測地距離）：conf<=thr 的焊接頂點用 conf>thr 的頂點（測站）內插。vals (nW,C)"""
    from scipy.sparse.csgraph import dijkstra
    inv, Vw, Tw, G = weld(h)
    st = np.flatnonzero(conf > thr); tg = np.flatnonzero(conf <= thr)
    out = vals.copy()
    if len(tg) == 0 or len(st) == 0: return out, np.zeros(len(vals))
    D = dijkstra(G, directed=False, indices=tg, limit=limit)       # (ntg, nW)
    Ds = D[:, st]
    order = np.argsort(Ds, 1)[:, :K]
    dk = np.take_along_axis(Ds, order, 1)
    ok = np.isfinite(dk)
    gmean = vals[st].mean(0)
    cov = lambda d: (1 - nug) * np.exp(-d / rng_mm)
    sidx = st[order]
    # 站間距離：用歐氏近似（測地矩陣太大；同一區域內兩者接近）
    P = Vw[sidx]
    Dss = np.linalg.norm(P[:, :, None] - P[:, None, :], axis=3)
    C = cov(Dss) + np.eye(K)[None] * nug
    c0 = cov(np.where(ok, dk, 1e6))
    C = np.where((ok[:, :, None] & ok[:, None, :]) | np.eye(K, dtype=bool)[None], C, 0)
    # 普通克利金：加拉格朗日列
    A = np.zeros((len(tg), K + 1, K + 1)); A[:, :K, :K] = C; A[:, :K, K] = ok; A[:, K, :K] = ok
    A[:, K, K] = 0
    b = np.concatenate([c0, np.ones((len(tg), 1))], 1)
    none = ~ok.any(1)
    A[none] = np.eye(K + 1)
    wts = np.linalg.solve(A, b[..., None])[..., 0][:, :K] * ok
    est = np.einsum("nk,nkc->nc", wts, vals[sidx])
    est[none] = gmean
    out[tg] = est
    dmin = np.where(ok[:, 0], dk[:, 0], limit)
    dist = np.zeros(len(vals)); dist[tg] = dmin
    return out, dist


def raster_vertex_vals(h, valsW):
    inv = weld(h)[0]
    return L.interp(h.tri_uv, h.bary_uv, h.T, valsW[inv])


def krig_fill_raw(h, arr, wsum, thr=0.15):
    """任意通道的陣列（例如 Lab、Lab 差）：信心低的地方用網格克利金補，回傳（補好的陣列, 克利金場）"""
    inv, Vw, Tw, G = weld(h); nW = len(Vw)
    known = wsum > 0
    sm = L.masked_blur(arr, known, 2.0)
    vv, ok = vert_sample(h, sm, inv, nW)
    cw, _ = vert_sample(h, np.minimum(wsum, 1.0)[..., None], inv, nW)
    conf = cw[:, 0] * ok
    est, dist = krig_vertices(h, vv, conf, thr=thr)
    kr = raster_vertex_vals(h, est)
    a = np.clip(wsum / thr, 0, 1)[..., None]
    return arr * a + kr * (1 - a), kr


def krig_fill(h, tex, wsum, thr=0.15, figs=None):
    """看不到／信心低的地方：先把貼圖模糊到頂點（Lab），在網格上克利金（測地距離），再光柵回貼圖格，依信心混合"""
    lab = L.lin2lab(np.clip(tex, 1e-6, 1))
    out, kr = krig_fill_raw(h, lab, wsum, thr)
    if figs is not None:
        figs["krig_fill"] = np.clip(L.lab2lin(kr), 0, 1); figs["conf"] = np.clip(wsum, 0, 1)
    return np.clip(L.lab2lin(out), 0, 1)


def mirror_fill(h, tex, wsum, thr=0.15, figs=None):
    """看不到／信心低的格子：拿左右對稱（x→−x）那一格的顏色（那一格信心要夠高）"""
    from scipy.spatial import cKDTree
    c = h.cov
    P = h.P[c]; tree = cKDTree(P)
    Pm = P * np.array([-1, 1, 1])
    d, j = tree.query(Pm, distance_upper_bound=3.0)
    okm = np.isfinite(d)
    j = np.where(okm, j, 0)
    tf = tex[c]; ws = wsum[c]
    mt = tf[j]; mw = ws[j] * okm
    a = np.clip(ws / thr, 0, 1); b = np.clip(mw / thr, 0, 1) * (1 - a)
    new = (tf * a[:, None] + mt * b[:, None]) / np.maximum(a + b, 1e-6)[:, None]
    out = tex.copy(); out[c] = np.where((a + b > 1e-6)[:, None], new, tf)
    w2 = wsum.copy(); w2[c] = np.maximum(ws, mw * (1 - a))
    if figs is not None:
        m = np.zeros(c.shape, np.float32); m[c] = b; figs["mirror_used"] = m
    return out, w2


# ---------------------------------------------------------------------------------------------
# 特徵點對齊：用標點重解相機，再用薄板樣條（TPS）把剩下的偏移補到投影
# ---------------------------------------------------------------------------------------------
def landmark_warps(cx, smooth=4.0):
    from scipy.interpolate import RBFInterpolator
    cams, warps, info = {}, {}, {}
    for v in VIEWS:
        lab = cx.labels[v]; X3 = cx.lm3_for(v)
        ks = [k for k in lab if k in X3 and not k.startswith(("ear_", "tragus"))]   # 耳朵：主角模型跟照片差 25 mm、又不在臉部範圍 → 不用
        X = np.array([X3[k] for k in ks], float); x = np.array([lab[k] for k in ks], float)
        c, r = B.fit_cam(X, x, cx.cams[v], fix_f=None if cx.h.name == "lee" else cx.cams[v]["f"], prior_w=0.02, robust=6.0)
        q, _ = L.proj(c, X)
        res = x - q
        tps = RBFInterpolator(q, res, kernel="thin_plate_spline", smoothing=smooth)
        cams[v] = c
        # 離標點太遠（額頭上半、太陽穴）的地方，TPS 外插不可靠 → 位移在 1.5～3 倍「標點平均間距」之間淡出到 0.3
        from scipy.spatial import cKDTree
        tq = cKDTree(q); sp_ = np.median(tq.query(q, k=2)[0][:, 1]) * 3
        def wf(xy, t=tps, tq=tq, sp_=sp_):
            dd = tq.query(xy)[0]
            fade = np.clip(1 - 0.7 * (dd - 1.5 * sp_) / (1.5 * sp_), 0.3, 1)
            return xy + t(xy) * fade[:, None]
        warps[v] = wf
        info[v] = dict(n=len(ks), rms_cam=float(np.sqrt((r ** 2).mean())), max_res=float(np.linalg.norm(res, axis=1).max()))
    return cams, warps, info


# ---------------------------------------------------------------------------------------------
# 程序紋理（毛孔、雀斑）
# ---------------------------------------------------------------------------------------------
def band_noise(shape, rng, s1=0.8, s2=3.0):
    n = rng.normal(0, 1, shape).astype(np.float32)
    b = L.gblur(n, s1) - L.gblur(n, s2)
    return b / (b.std() + 1e-9)


def freckles(shape, rng, density, rmin=0.8, rmax=2.2):
    """density：每個貼圖格的斑點機率（可以是圖）；回傳 0..1 深度圖"""
    H, W = shape
    m = rng.random(shape) < density
    ys, xs = np.nonzero(m)
    out = np.zeros(shape, np.float32)
    for y, x in zip(ys, xs):
        r = rng.uniform(rmin, rmax); R = int(math.ceil(r * 2.5))
        y0, y1, x0, x1 = max(0, y - R), min(H, y + R + 1), max(0, x - R), min(W, x + R + 1)
        yy, xx = np.mgrid[y0:y1, x0:x1]
        out[y0:y1, x0:x1] = np.maximum(out[y0:y1, x0:x1], np.exp(-((yy - y) ** 2 + (xx - x) ** 2) / (2 * r * r)) * rng.uniform(0.4, 1))
    return out
