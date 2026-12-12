# 方法 contour-topogrid：等高線轉 DEM（水文強化內插）——把地理界「等高線 → 數值高程模型」的做法套到人臉
#   地理對應：
#     GRASS r.surf.contour  → 每一格找「上、下兩條相鄰等高線」沿地表（測地）距離，用距離比例內插（不會有 TIN 的平台／階梯）；
#     ANUDEM／ArcGIS TOPOGRID → 薄板＋張力樣條，同時吃：等高線、高程點（spot height）、河流線（stream），
#                               並「排水強化」：河流線上高程沿流向單調下降、在橫斷面上是最低（谷底），最後去掉假窪地（sink）。
#   人臉對應：高程＝正面深度 Y（往前為高，鼻尖＝山頂）；等高線＝Gemini 彩色等深線（只信「順序」，數值用量測點校正）；
#             高程點＝點深度工具量到的固定點／中線點＋側面剪影中線；河流線＝唇縫、頦唇溝、鼻唇溝（谷線）。
#   跟舊等高線法（src/face_contour.py）的差別：舊法＝色相做拉普拉斯（調和）填補 → 用「模型像素＋側面點」校正 → 低通 σ4、上限 ±4 mm 雕刻；
#             新法＝r.surf.contour 內插 → 只用量測點做單調校正 → TOPOGRID 式薄板張力樣條＋谷線排水強化＋去假窪地 → 直接套到模板。
# 用法：
#   本機（cv2/PIL）：python -X utf8 src/face_more_contour-topogrid.py prep-hero     Gemini 等高線圖 → 模型格上的線（face_more/contour-topogrid/hero_lines.npz）
#   DGX face-more 容器：python -X utf8 /fm/src/face_more_contour-topogrid.py gt [--set tune|test] [--scen g,gb,ideal] [--a 1] [--kap 0.3] ...
#                       python -X utf8 /fm/src/face_more_contour-topogrid.py hero
#   本機拼圖：python -X utf8 src/face_more_contour-topogrid.py figs <拉回來的 out 夾> <網頁 img 夾>
import os, sys, json, time, math, zlib
import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
KEY = "contour-topogrid"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

DEF = dict(a=0.3, tens=0.1, s0=8.0, sline=0.5, spos=1.1, sspot_min=1.0, sside=1.0, kap=0.3, sdrain=0.7, r_cross=3.0,
           drain_it=3, sink_tol=1.0, nk=8, lam=0.3, fade=4.0, sline_auto=0, sline_k=1.0, s0_follow=0)


# =============================================================================================
# 一、地理演算法（只用 numpy／scipy／scikit-image）
# =============================================================================================
def surf_contour(Lines, dom):
    """GRASS r.surf.contour 的做法：等高線外的每一格，找相鄰（上、下）兩條等高線的測地距離 da、db，
       值＝(a·db + b·da)／(da+db)。只碰到一條線的區（山頂／窪地／邊緣）：從旁邊區的高低判斷是山頂還是窪地，往外推半格。"""
    from scipy import ndimage
    from skimage.graph import MCP_Geometric
    line = np.isfinite(Lines) & dom
    free = dom & ~line
    lab, n = ndimage.label(free)
    out = np.where(line, Lines, np.nan)
    st8 = np.ones((3, 3), bool)
    sl = ndimage.find_objects(lab)
    info = {}
    for c in range(1, n + 1):
        s = sl[c - 1]
        s2 = tuple(slice(max(a.start - 3, 0), a.stop + 3) for a in s)
        mc = lab[s2] == c
        ring = ndimage.binary_dilation(mc, st8) & line[s2]
        lv = Lines[s2][ring]
        if len(lv) == 0:
            info[c] = (s2, mc, ring, []); continue
        u, cnt = np.unique(lv, return_counts=True)
        keep = u[cnt >= 3] if (cnt >= 3).sum() >= 1 else u[[np.argmax(cnt)]]
        info[c] = (s2, mc, ring, list(keep))
    for c, (s2, mc, ring, levs) in info.items():
        if not levs: continue
        LL = Lines[s2]
        if len(levs) == 1:
            a = levs[0]
            # 山頂或窪地：看隔壁區（隔著這條線）的其他高度
            dil = ndimage.binary_dilation(mc, st8, iterations=4)
            others = set(np.unique(lab[s2][dil])) - {0, c}
            ol = [l for o in others for l in info.get(o, (0, 0, 0, []))[3] if l != a]
            sgn = 0.0 if not ol else (-1.0 if np.mean(ol) > a else 1.0)
            st = ring & (LL == a)
            cost = np.where(mc | st, 1.0, np.inf)
            d, _ = MCP_Geometric(cost).find_costs(list(zip(*np.nonzero(st))))
            d = np.where(mc, d, np.nan)
            t = d / max(np.nanmax(d), 1e-6)
            v = a + sgn * 0.5 * (1 - (1 - t) ** 2)
            out[s2][mc] = v[mc]
            continue
        D = []
        for a in levs:
            st = ring & (LL == a)
            cost = np.where(mc | st, 1.0, np.inf)
            d, _ = MCP_Geometric(cost).find_costs(list(zip(*np.nonzero(st))))
            D.append(np.where(mc, d, np.inf))
        D = np.array(D); A = np.array(levs, float)
        o = np.argsort(D, 0)
        i0, i1 = o[0], o[1]
        d0 = np.take_along_axis(D, i0[None], 0)[0]; d1 = np.take_along_axis(D, i1[None], 0)[0]
        a0, a1 = A[i0], A[i1]
        v = (a0 * d1 + a1 * d0) / np.maximum(d0 + d1, 1e-9)
        v = np.where(np.isfinite(d1), v, a0)
        out[s2][mc] = v[mc]
    # 還沒值的格：最近值
    bad = dom & ~np.isfinite(out)
    if bad.any() and np.isfinite(out).any():
        idx = ndimage.distance_transform_edt(~np.isfinite(out), return_distances=False, return_indices=True)
        out[bad] = out[tuple(i[bad] for i in idx)]
    out[~dom] = np.nan
    return out


def harmonic(Lines, dom):
    """舊等高線法的內插：等高線格固定，其餘做拉普拉斯（調和）填補（Neumann 邊界）"""
    import scipy.sparse as sp, scipy.sparse.linalg as sla
    H, W = dom.shape
    known = np.isfinite(Lines) & dom
    unk = dom & ~known
    idx = -np.ones(dom.shape, int); idx[unk] = np.arange(unk.sum())
    rows, cols, vals = [], [], []; b = np.zeros(unk.sum())
    ii, jj = np.nonzero(unk)
    for di, dj in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        i2, j2 = ii + di, jj + dj
        ok = (i2 >= 0) & (i2 < H) & (j2 >= 0) & (j2 < W)
        ok[ok] &= dom[i2[ok], j2[ok]]
        k = idx[ii[ok], jj[ok]]
        rows += [k]; cols += [k]; vals += [np.ones(ok.sum())]
        kn = known[i2[ok], j2[ok]]
        ku = ~kn
        rows += [k[ku]]; cols += [idx[i2[ok][ku], j2[ok][ku]]]; vals += [-np.ones(ku.sum())]
        np.add.at(b, k[kn], Lines[i2[ok][kn], j2[ok][kn]])
    A = sp.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(unk.sum(),) * 2)
    A = A + sp.eye(A.shape[0]) * 1e-6
    x = sla.spsolve(A.tocsc(), b)
    out = np.where(known, Lines, np.nan); out[unk] = x
    return out


def pava_inc(y, w):
    y = list(map(float, y)); w = list(map(float, w)); B = [[y[i], w[i], 1] for i in range(len(y))]
    i = 0
    while i < len(B) - 1:
        if B[i][0] > B[i + 1][0]:
            a, b = B[i], B[i + 1]; ww = a[1] + b[1]
            B[i] = [(a[0] * a[1] + b[0] * b[1]) / ww, ww, a[2] + b[2]]; del B[i + 1]; i = max(i - 1, 0)
        else: i += 1
    out = []
    for v, _, c in B: out += [v] * c
    return np.array(out)


def calib(ell, y, w, lo, hi, nk=8, lam=0.3, huber=2.0, extra=None):
    """高程點校正：等高線值 ℓ → 深度 Y，單調遞減分段線性（係數非負，nnls），Huber IRLS 抗離群。
       extra＝(ℓ, y, w) 另外加的資料（舊法用模型像素）。回傳函式 f(ℓ)。"""
    from scipy.optimize import nnls
    K = np.linspace(lo, hi, nk)
    def basis(l):
        l = np.asarray(l, float)
        cols = [np.ones_like(l), -np.ones_like(l), np.clip(K[0] - l, 0, None)]
        for j in range(nk - 1):
            cols.append(-np.clip(l - K[j], 0, K[j + 1] - K[j]))
        cols.append(-np.clip(l - K[-1], 0, None))
        return np.stack(cols, 1)
    L = np.asarray(ell, float); Yv = np.asarray(y, float); Wv = np.asarray(w, float)
    if extra is not None:
        L = np.r_[L, extra[0]]; Yv = np.r_[Yv, extra[1]]; Wv = np.r_[Wv, extra[2]]
    ok = np.isfinite(L) & np.isfinite(Yv)
    L, Yv, Wv = L[ok], Yv[ok], Wv[ok]
    B = basis(L); rw = np.ones(len(L))
    nb = B.shape[1]
    # 斜率平滑：相鄰段斜率差
    R = np.zeros((nk - 2, nb))
    for j in range(nk - 2):
        R[j, 3 + j] = 1; R[j, 4 + j] = -1
    sc = math.sqrt(lam * Wv.sum())
    for _ in range(4):
        ww = np.sqrt(Wv * rw)
        Aa = np.vstack([B * ww[:, None], R * sc]); bb = np.r_[Yv * ww, np.zeros(nk - 2)]
        c, _ = nnls(Aa, bb, maxiter=2000)
        r = B @ c - Yv
        rw = np.where(np.abs(r) <= huber, 1.0, huber / np.maximum(np.abs(r), 1e-9))
    f = lambda l: basis(np.asarray(l, float).ravel()).reshape(-1, nb) @ c
    f.c = c; f.K = K; f.resid = (B @ c - Yv); f.w = Wv
    return f


def ops(dom):
    """網格算子（只在 dom 內、Neumann）：二階 xx、zz、xz，一階 x、z"""
    import scipy.sparse as sp
    H, W = dom.shape
    idx = -np.ones(dom.shape, int); idx[dom] = np.arange(dom.sum()); n = int(dom.sum())
    def build(offs, coef):
        ii, jj = np.nonzero(dom)
        ok = np.ones(len(ii), bool); ks = []
        for (di, dj) in offs:
            i2, j2 = ii + di, jj + dj
            o = (i2 >= 0) & (i2 < H) & (j2 >= 0) & (j2 < W)
            o[o] &= dom[i2[o], j2[o]]
            ok &= o; ks.append((i2, j2))
        m = int(ok.sum()); r = np.arange(m)
        rows = np.concatenate([r] * len(offs)); cols = np.concatenate([idx[i2[ok], j2[ok]] for (i2, j2) in ks])
        vals = np.concatenate([np.full(m, c, float) for c in coef])
        return sp.csr_matrix((vals, (rows, cols)), shape=(m, n))
    Dxx = build([(0, -1), (0, 0), (0, 1)], [1, -2, 1]); Dzz = build([(-1, 0), (0, 0), (1, 0)], [1, -2, 1])
    Dxz = build([(0, 0), (0, 1), (1, 0), (1, 1)], [1, -1, -1, 1])
    Dx = build([(0, 0), (0, 1)], [-1, 1]); Dz = build([(0, 0), (1, 0)], [-1, 1])
    TP = (Dxx.T @ Dxx + 2 * Dxz.T @ Dxz + Dzz.T @ Dzz).tocsr()
    GG = (Dx.T @ Dx + Dz.T @ Dz).tocsr()
    return idx, TP, GG


def bilin(Z, x, z):
    """格（列＝z、行＝x，單位格）雙線性，nan 傳染"""
    H, W = Z.shape
    x = np.asarray(x, float); z = np.asarray(z, float)
    j0 = np.clip(np.floor(x).astype(int), 0, W - 2); i0 = np.clip(np.floor(z).astype(int), 0, H - 2)
    fx = np.clip(x - j0, 0, 1); fz = np.clip(z - i0, 0, 1)
    return (Z[i0, j0] * (1 - fx) * (1 - fz) + Z[i0, j0 + 1] * fx * (1 - fz) + Z[i0 + 1, j0] * (1 - fx) * fz + Z[i0 + 1, j0 + 1] * fx * fz)


def stream_targets(Z, streams, P):
    """ANUDEM 排水強化：河流線上 (1) 橫斷面要是谷底（不高於兩側平均＋κ）；(2) 沿流向單調下降（方向由兩端決定，PAVA）。"""
    out = []
    for S in streams:      # S：(n,2) 格座標 (col x, row z)，每格一點
        if len(S) < 3: continue
        t = np.gradient(S, axis=0); t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
        nrm = np.stack([-t[:, 1], t[:, 0]], 1)
        zc = bilin(Z, S[:, 0], S[:, 1])
        r = P["r_cross"]
        za = bilin(Z, S[:, 0] + r * nrm[:, 0], S[:, 1] + r * nrm[:, 1]); zb = bilin(Z, S[:, 0] - r * nrm[:, 0], S[:, 1] - r * nrm[:, 1])
        side = np.nanmean(np.stack([za, zb]), 0)
        tg = zc.copy()
        if P["kap"] is not None and P["kap"] >= 0:
            tg = np.where(np.isfinite(side), np.minimum(zc, side + P["kap"]), zc)
        ok = np.isfinite(tg)
        if ok.sum() < 3: continue
        # 單調：兩端平均決定流向（高 → 低）
        m = max(2, len(tg) // 5)
        down = np.nanmean(tg[:m]) >= np.nanmean(tg[-m:])
        # 要「沿流向遞減」＝ -tg 沿流向遞增
        inc = -tg[ok] if down else tg[ok]
        inc = pava_inc(inc, np.ones(len(inc)))
        tgo = -inc if down else inc
        tg2 = tg.copy(); tg2[ok] = tgo
        out.append((S[ok], tg2[ok]))
    return out


def priority_flood(Z, dom):
    """去窪地（Planchon／Barnes priority-flood）：從 dom 邊界灌水，回傳填平後的面"""
    import heapq
    from scipy import ndimage
    H, W = Z.shape
    F = np.where(dom, Z, np.nan).copy()
    edge = dom & ~ndimage.binary_erosion(dom, np.ones((3, 3), bool))
    done = ~dom.copy()
    pq = []
    for i, j in zip(*np.nonzero(edge)):
        heapq.heappush(pq, (F[i, j], i, j)); done[i, j] = True
    while pq:
        h, i, j = heapq.heappop(pq)
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                i2, j2 = i + di, j + dj
                if 0 <= i2 < H and 0 <= j2 < W and not done[i2, j2]:
                    done[i2, j2] = True
                    if F[i2, j2] < h: F[i2, j2] = h
                    heapq.heappush(pq, (F[i2, j2], i2, j2))
    return F


def count_pits(Z, dom, excl=None, thr=0.05):
    from scipy import ndimage
    F = priority_flood(Z, dom)
    d = np.where(dom, F - Z, 0)
    m = d > thr
    if excl is not None: m &= ~excl
    lab, n = ndimage.label(m, np.ones((3, 3), bool))
    return n, d


def topogrid(Lines, dom, DEM0, f, spots, streams, P, excl_sink=None, log=None):
    """TOPOGRID／ANUDEM 式：薄板＋張力樣條，資料＝等高線格（f(值)）、高程點、DEM0 弱先驗；排水強化迭代；最後去小窪地"""
    import scipy.sparse as sp, scipy.sparse.linalg as sla
    idx, TP, GG = ops(dom)
    n = int(dom.sum())
    gz, gx = np.gradient(np.where(dom, DEM0, np.nan))
    slope = np.nan_to_num(np.hypot(gx, gz), nan=1.0)
    wv = np.zeros(n); wt = np.zeros(n)
    def add(i, j, t, s):
        k = idx[i, j]; ok = (k >= 0) & np.isfinite(t)
        np.add.at(wv, k[ok], 1 / s[ok] ** 2); np.add.at(wt, k[ok], t[ok] / s[ok] ** 2)
    # 1 等高線格
    li, lj = np.nonzero(np.isfinite(Lines) & dom)
    s_line = P["sline"]
    if P.get("sline_auto", 1) and hasattr(f, "resid"):
        # 等高線本身的誤差＝校正後量測點對不上等高線的程度（地理：等高線的「圖解精度」由檢核點量出來）
        s_line = max(s_line, float(np.sqrt(np.average(f.resid[:len(f.w)] ** 2, weights=f.w))) * P.get("sline_k", 1.0))
    if log is not None: log["sline_used"] = round(s_line, 3)
    sl_ = np.sqrt(s_line ** 2 + (P["spos"] * slope[li, lj]) ** 2)
    add(li, lj, f(Lines[li, lj]), sl_)
    # 2 高程點（x 格, z 格, Y, σ）
    if len(spots):
        si = np.clip(np.round(spots[:, 1]).astype(int), 0, dom.shape[0] - 1); sj = np.clip(np.round(spots[:, 0]).astype(int), 0, dom.shape[1] - 1)
        add(si, sj, spots[:, 2], spots[:, 3])
    # 3 弱先驗
    di, dj = np.nonzero(dom)
    # DEM0 也是從等高線來的，不確定度不會比等高線小
    add(di, dj, DEM0[di, dj], np.full(len(di), max(P["s0"], s_line if P.get("s0_follow", 1) else 0)))
    base_w, base_t = wv.copy(), wt.copy()
    A0 = P["a"] * TP + P["a"] * P["tens"] * GG
    def solve(w, t):
        A = (A0 + sp.diags(w)).tocsc()
        return sla.spsolve(A, t)
    z = solve(base_w, base_t)
    Z = np.full(dom.shape, np.nan); Z[dom] = z
    hist = []
    for it in range(P["drain_it"] if streams else 0):
        tg = stream_targets(Z, streams, P)
        w2, t2 = base_w.copy(), base_t.copy()
        for S, tv in tg:
            i = np.clip(np.round(S[:, 1]).astype(int), 0, dom.shape[0] - 1); j = np.clip(np.round(S[:, 0]).astype(int), 0, dom.shape[1] - 1)
            k = idx[i, j]; ok = k >= 0
            np.add.at(w2, k[ok], 1 / P["sdrain"] ** 2); np.add.at(t2, k[ok], tv[ok] / P["sdrain"] ** 2)
        z = solve(w2, t2)
        Zn = np.full(dom.shape, np.nan); Zn[dom] = z
        hist.append(float(np.nanmax(np.abs(Zn - Z)))); Z = Zn
    # 4 去假窪地（容許深度 sink_tol 以內、不在河流線／眼睛附近）
    npit0, dep = count_pits(Z, dom, excl_sink)
    fill = (dep > 0) & (dep <= P["sink_tol"])
    if excl_sink is not None: fill &= ~excl_sink
    Zf = np.where(fill, Z + dep, Z)
    npit1, _ = count_pits(Zf, dom, excl_sink)
    if log is not None: log.update(drain_change=hist, pits_before=npit0, pits_after=npit1, filled_cells=int(fill.sum()))
    return Zf, Z


# =============================================================================================
# 二、共用：量測點、河流線、合成 Gemini 式等高線（標準答案用）
# =============================================================================================
def grid1(dm):
    """0.5 mm 的 probe 格 → 1 mm 工作格"""
    return dm.xs[::2], dm.zs[::2]


def to_cell(xs, zs, x, z):
    return (np.asarray(x) - xs[0]) / (xs[1] - xs[0]), (np.asarray(z) - zs[0]) / (zs[1] - zs[0])


def make_streams(pts, xs, zs):
    """河流線（谷線）：唇縫（嘴中 → 兩嘴角）、頦唇溝（sl 往兩側）、鼻唇溝（鼻翼外上 → 嘴角外 → 往下）"""
    def poly(P_, step=1.0):
        P_ = np.asarray(P_, float); out = []
        for a, b in zip(P_[:-1], P_[1:]):
            n = max(int(np.linalg.norm(b - a) / step), 1)
            out += [a + (b - a) * t for t in np.arange(n) / n]
        out.append(P_[-1]); return np.array(out)
    S = {}
    g = lambda n: np.array(pts[n][:2]) if n in pts else None   # (x, z)
    if g("sto") is not None:
        for side in ("R", "L"):
            if g("mouth_" + side) is not None: S["唇縫" + side] = poly([g("sto"), g("mouth_" + side)])
    if g("sl") is not None:
        for sgn, side in ((1, "R"), (-1, "L")):
            S["頦唇溝" + side] = poly([g("sl"), g("sl") + [sgn * 14, 1.0]])
    for side in ("R", "L"):
        a, m = g("ala_" + side), g("mouth_" + side)
        if a is None or m is None: continue
        s = np.sign(a[0]) or 1.0
        S["鼻唇溝" + side] = poly([a + [s * 5, 2], m + [s * 6, 3], m + [s * 9, -10]])
    return {k: np.stack(to_cell(xs, zs, v[:, 0], v[:, 1]), 1) for k, v in S.items()}


def smooth_noise(shape, rng, sig_cells, rms):
    from scipy import ndimage
    a = ndimage.gaussian_filter(rng.standard_normal(shape), sig_cells)
    return a * rms / max(a.std(), 1e-9)


def synth_lines(Yt, dom, rng, scen, y_tip, eyes_xz=None, xs=None, zs=None):
    """把標準答案深度畫成「Gemini 式」等深線：
         ideal＝每 2 mm 一條、位置準；
         g＝線距不等（越靠鼻尖越密，冪次 p 隨機 1.3～1.8，鼻尖到 115 mm 共 27 條）、每條線 ±0.15 條間距抖動、
            線的位置平滑偏移（每軸 RMS 1.1 mm ≈ 舊報告量到的對齊誤差 1.6 mm）、只給順序（第幾條），不給 mm；
         gb＝g 再加上 Gemini 的大錯：眉骨畫成凹坑（兩眉 +8 mm 假深）。"""
    d = np.clip(y_tip - Yt, 0, None)
    X, Zg = np.meshgrid(xs, zs)
    info = {}
    if scen == "ideal":
        Lc = d / 2.0; info["spacing"] = "2 mm"
    else:
        if scen in ("gb",) and eyes_xz is not None:
            for (ex, ez) in eyes_xz:
                d = d + 8.0 * np.exp(-((X - ex) ** 2 / (2 * 8 ** 2) + (Zg - (ez + 13)) ** 2 / (2 * 5 ** 2)))
        p = rng.uniform(1.3, 1.8); D, K = 115.0, 27
        if scen == "gr":
            # 區域不一致：線距規則在臉上各處不同（冪次 p 隨位置平滑變化 ±0.35）→ 同一條線在不同地方代表不同深度（舊報告：鼻上 1.5 mm、臉側 8 mm 一條，且全域換算差 RMS 7 mm）
            p = p + smooth_noise(Yt.shape, rng, 20, 0.35)
            p = np.clip(p, 1.0, 2.4)
        Lc = K * (d / D) ** (1 / p)
        jit = rng.uniform(-0.15, 0.15, K + 3)
        Lc = Lc + np.interp(Lc, np.arange(K + 3), jit)
        info.update(p=round(float(np.mean(p)), 3))
    fl = np.floor(Lc)
    Lines = np.full(Yt.shape, np.nan)
    for (di, dj) in ((0, 1), (1, 0)):
        A = fl[: fl.shape[0] - di, : fl.shape[1] - dj]; B = fl[di:, dj:]
        okd = dom[: fl.shape[0] - di, : fl.shape[1] - dj] & dom[di:, dj:]
        m = okd & (A != B) & np.isfinite(A) & np.isfinite(B)
        k = np.maximum(A, B)
        La = Lc[: fl.shape[0] - di, : fl.shape[1] - dj]; Lb = Lc[di:, dj:]
        pick_a = m & (np.abs(La - k) <= np.abs(Lb - k)); pick_b = m & ~pick_a      # 線畫在離等值較近的那一格
        Lines[: fl.shape[0] - di, : fl.shape[1] - dj][pick_a] = k[pick_a]
        Lines[di:, dj:][pick_b] = k[pick_b]
    if scen != "ideal":
        dx = smooth_noise(Yt.shape, rng, 8, 1.1); dz = smooth_noise(Yt.shape, rng, 8, 1.1)
        L2 = np.full(Yt.shape, np.nan)
        ii, jj = np.nonzero(np.isfinite(Lines))
        i2 = np.clip(np.round(ii + dz[ii, jj]).astype(int), 0, Yt.shape[0] - 1); j2 = np.clip(np.round(jj + dx[ii, jj]).astype(int), 0, Yt.shape[1] - 1)
        L2[i2, j2] = Lines[ii, jj]
        Lines = np.where(dom, L2, np.nan)
    info["n_lines"] = int(len(np.unique(Lines[np.isfinite(Lines)])))
    return Lines, info


# =============================================================================================
# 三、完整流程（一顆頭／主角共用）
# =============================================================================================
def run_methods(Lines, dom, spots, side_st, Dtemp, streams, P, excl_sink, methods=("old", "harm", "topoA", "topo", "topoT")):
    """回傳 {方法: DEM(1 mm 格, Y)}＋診斷"""
    res, diag = {}, {}
    lo, hi = np.nanpercentile(Lines[np.isfinite(Lines)], [0.5, 99.5])
    allspot = np.vstack([s for s in (spots, side_st) if len(s)])
    # 新法 a：r.surf.contour
    t0 = time.time()
    ellA = surf_contour(Lines, dom)
    lA = bilin(np.nan_to_num(ellA, nan=np.nan), allspot[:, 0], allspot[:, 1])
    wsp = np.r_[1 / spots[:, 3] ** 2, (1 / side_st[:, 3] ** 2) * (len(spots) / max(len(side_st), 1))] if len(side_st) else 1 / spots[:, 3] ** 2
    fN = calib(lA, allspot[:, 2], wsp, lo, hi, nk=P["nk"], lam=P["lam"])
    DEM0 = np.where(dom, fN(np.nan_to_num(ellA, nan=lo)).reshape(dom.shape), np.nan)
    diag["calib_new_resid_rms"] = float(np.sqrt(np.average(fN.resid ** 2, weights=fN.w)))
    diag["t_surf"] = round(time.time() - t0, 1)
    if "topoA" in methods: res["topoA"] = DEM0
    if "topoT" in methods:
        # 模板輔助校正（跟舊法一樣把模板像素當弱資料，總權重＝量測點總權重）＋新內插＋TOPOGRID 精修：給「等高線各區不一致」的時候用
        ok = dom & np.isfinite(Dtemp) & np.isfinite(ellA)
        fT = calib(lA, allspot[:, 2], wsp, lo, hi, nk=P["nk"], lam=P["lam"], extra=(ellA[ok], Dtemp[ok], np.full(ok.sum(), wsp.sum() / ok.sum())))
        DEM0T = np.where(dom, fT(np.nan_to_num(ellA, nan=lo)).reshape(dom.shape), np.nan)
        lgT = {}
        res["topoT"], _ = topogrid(Lines, dom, DEM0T, fT, allspot, streams, P, excl_sink, lgT)
        diag["topoT"] = lgT; diag["calib_T_resid_spots"] = float(np.sqrt(np.average(fT.resid[:len(allspot)] ** 2, weights=wsp)))
    if "topo" in methods:
        lg = {}
        res["topo"], res["topo_nofill"] = topogrid(Lines, dom, DEM0, fN, allspot, streams, P, excl_sink, lg)
        diag["topo"] = lg
        res["ellA"] = ellA
    # 舊法內插（調和）
    if "old" in methods or "harm" in methods:
        ellH = harmonic(Lines, dom)
        res["ellH"] = ellH
        lH = bilin(ellH, allspot[:, 0], allspot[:, 1])
        if "harm" in methods:
            fH = calib(lH, allspot[:, 2], wsp, lo, hi, nk=P["nk"], lam=P["lam"])
            res["harm"] = np.where(dom, fH(np.nan_to_num(ellH, nan=lo)).reshape(dom.shape), np.nan)
        if "old" in methods:
            # 舊法校正：高程點＋模板像素（各佔一半權重，＝face_contour.py 的 cJ），再低通 σ4、上限 ±4 mm 雕刻
            ok = dom & np.isfinite(Dtemp) & np.isfinite(ellH)
            ex = (ellH[ok], Dtemp[ok], np.full(ok.sum(), wsp.sum() / ok.sum()))
            fO = calib(lH, allspot[:, 2], wsp, lo, hi, nk=12, lam=0.01, huber=1e9, extra=ex)
            dc = np.where(dom, fO(np.nan_to_num(ellH, nan=lo)).reshape(dom.shape), np.nan)
            res["old_raw"] = dc
            raw = dc - Dtemp
            valid = ok & (np.abs(np.nan_to_num(raw)) < 15)
            num, den = gnorm(np.where(valid, raw, 0), valid, 4.0)
            big, _ = gnorm(np.where(valid, raw, 0), valid, 12.0)
            dl = np.clip(np.where(den > 0.3, num, big), -4, 4)
            res["old"] = Dtemp + dl * dom
    return res, diag


def gnorm(V, M, sig):
    from scipy import ndimage
    num = ndimage.gaussian_filter(np.where(M, V, 0).astype(float), sig)
    den = ndimage.gaussian_filter(M.astype(float), sig)
    return np.where(den > 1e-3, num / np.maximum(den, 1e-6), 0), den


def dem_to_mesh(DEM1, dom1, Vt, Tt, dm, Dtemp05, P, M):
    """1 mm DEM → 0.5 mm probe 格 → 跟模板深度差 ΔY → 朝前頂點移動（同 krig 的套法；域邊緣 fade）"""
    from scipy import ndimage
    H5, W5 = Dtemp05.shape
    ii, jj = np.mgrid[0:H5, 0:W5]
    D5 = ndimage.map_coordinates(np.nan_to_num(DEM1, nan=0.0), [ii / 2.0, jj / 2.0], order=1, mode="nearest")
    m5 = ndimage.map_coordinates(dom1.astype(float), [ii / 2.0, jj / 2.0], order=1, mode="nearest") > 0.99
    raw = D5 - Dtemp05
    valid = m5 & np.isfinite(Dtemp05) & (np.abs(np.nan_to_num(raw, nan=99)) < 15)
    dist = ndimage.distance_transform_edt(valid) * 0.5
    wfade = np.clip(dist / P["fade"], 0, 1); wfade = wfade * wfade * (3 - 2 * wfade)
    num, den = gnorm(np.where(valid, raw * wfade, 0), np.ones_like(valid), 2.0)   # σ 1 mm
    d = num
    N = M.vert_normals(Vt, Tt)
    w = np.clip((N[:, 1] - 0.05) / 0.3, 0, 1); w = w * w * (3 - 2 * w)
    dv = np.nan_to_num(M.sample_grid(d, dm, Vt[:, 0], Vt[:, 2]), nan=0.0)
    V = Vt.copy(); V[:, 1] += w * dv
    return V, d


def dem_metrics(DEM1, Dt1, roi1, xs, zs, truth_xz):
    """DEM 直接跟真值深度比（1 mm 格）：全臉、鼻翼、嘴角、鼻頭區；假平台比例；誤差的二階粗糙度（階梯感）"""
    e = DEM1 - Dt1
    out = {}
    m = roi1 & np.isfinite(e)
    q = lambda a, p: float(np.nanquantile(np.abs(a), p)) if len(a) else float("nan")
    out["med"] = q(e[m], .5); out["p90"] = q(e[m], .9); out["rms"] = float(np.sqrt(np.nanmean(e[m] ** 2)))
    X, Z = np.meshgrid(xs, zs)
    for nm, keys, r in (("鼻翼", ("ala_R", "ala_L"), 7.0), ("嘴角", ("mouth_R", "mouth_L"), 7.0), ("鼻頭", ("prn",), 8.0)):
        rr = np.zeros_like(m)
        for k in keys:
            if k in truth_xz: rr |= np.hypot(X - truth_xz[k][0], Z - truth_xz[k][1]) < r
        v = e[rr & m]
        out[nm] = q(v, .5) if len(v) else float("nan"); out[nm + "_rms"] = float(np.sqrt(np.mean(v ** 2))) if len(v) else float("nan")
    gz, gx = np.gradient(DEM1); tz, tx = np.gradient(Dt1)
    sp = np.hypot(gx, gz); st = np.hypot(tx, tz)
    mm = m & np.isfinite(sp) & np.isfinite(st)
    out["flat_frac"] = float(((sp < 0.08) & (st > 0.3))[mm].mean()) if mm.any() else float("nan")
    lap = np.zeros_like(e)
    lap[1:-1, 1:-1] = e[2:, 1:-1] + e[:-2, 1:-1] + e[1:-1, 2:] + e[1:-1, :-2] - 4 * e[1:-1, 1:-1]
    mm2 = mm & np.isfinite(lap)
    out["err_lap_rms"] = float(np.sqrt(np.mean(lap[mm2] ** 2))) if mm2.any() else float("nan")
    return out


# =============================================================================================
# 四、標準答案
# =============================================================================================
def gt_points(h, rows_by_head, case, M):
    """點深度工具（h03＝主角能用的版本）在這顆頭 base 情境量到的點＝真值（對齊後）＋工具誤差 e"""
    C = M.ctx(); TPt = C["truth"]["heads"][h]["points"]; G = M.G
    rows = rows_by_head[h]
    out = {}
    for n, r in rows.items():
        if TPt.get(n) is None: continue
        X = G.sim_apply(*case["sim"], np.array(TPt[n]))[0]
        e = np.array(r["e"], float)
        sy = max(float(r["sig"][1]), 1.0) if r.get("sig") else 2.0
        out[n] = (X[0] + e[0], X[2] + e[2], X[1] + e[1], sy, X)
    out = {n: v for n, v in out.items() if not n.startswith(("tragus", "ear_"))} | {"_all": out}
    return out


def side_stations(case, Vt, Tt, D05, M):
    import face_more_krig as KR
    S = KR.stations(case, Vt, Tt, D05)
    S = S[S[:, 4] == 0]
    dm = case["dm"]; band = np.abs(dm.xs) <= 3.0
    with np.errstate(all="ignore"):
        prof = np.nanmax(D05[:, band], 1)
    yabs = S[:, 2] + np.interp(S[:, 1], dm.zs, prof)
    return np.stack([S[:, 0], S[:, 1], yabs], 1)


def load_rows():
    import face_more_gt as M
    rows_by_head = {}
    for nm in ("h03_tune.json", "h03_test.json"):
        p = os.path.join("/work/face_pointdepth/gt/eval", nm)
        if not os.path.exists(p): p = os.path.join(M.FM, KEY, nm)
        J = json.load(open(p, encoding="utf-8"))
        for c in J["cases"]:
            if c["scen"] == "base" and c["rep"] == 0: rows_by_head[c["head"]] = c["rows"]
    return rows_by_head


def prep_head(h, P, rows_by_head):
    """一顆標準答案頭的共用輸入：真值深度、模板深度、量測點（點深度工具 h03）、側面剪影中線、河流線、評估區"""
    import face_more_gt as M
    import face_pointdepth as F
    Vm, Tm = M.model_mesh()
    case = M.gt_case(h); dm = case["dm"]
    xs1, zs1 = grid1(dm)
    Va, H = M.head_aligned(h, case["sim"])
    Dt05 = F.raster_depth(Va, H["T"], dm)
    Dm05 = M._DM.get("m") if "m" in M._DM else M._DM.setdefault("m", F.raster_depth(Vm, Tm, dm))
    Dt1, Dm1 = Dt05[::2, ::2], Dm05[::2, ::2]
    pts = gt_points(h, rows_by_head, case, M)
    allp = pts.pop("_all")
    truth_xz = {n: (v[4][0], v[4][2]) for n, v in allp.items()}
    X1, Z1 = np.meshgrid(xs1, zs1)
    ytip = pts["prn"][4][1]
    pgz = pts["pg"][4][2]
    zp = dm.zp
    dom = np.isfinite(Dt1) & (ytip - np.nan_to_num(Dt1, nan=-1e9) < 110) & (np.abs(X1) < 72) & (Z1 > pgz - 25) & (Z1 < zp + 50)
    from scipy import ndimage
    dom = ndimage.binary_opening(dom, np.ones((3, 3), bool))
    lab, n = ndimage.label(dom); dom = lab == (1 + np.argmax(ndimage.sum(dom, lab, range(1, n + 1))))
    spots = []
    for nm_, v in pts.items():
        cx, cz = to_cell(xs1, zs1, v[0], v[1])
        if 0 <= cz < dom.shape[0] and 0 <= cx < dom.shape[1] and dom[int(cz), int(cx)]:
            spots.append((cx, cz, v[2], max(v[3], P["sspot_min"])))
    spots = np.array(spots)
    ss = side_stations(case, Vm, Tm, Dm05, M)
    cx, cz = to_cell(xs1, zs1, ss[:, 0], ss[:, 1])
    side_st = np.stack([cx, cz, ss[:, 2], np.full(len(ss), P["sside"])], 1)
    side_st = side_st[(cz >= 0) & (cz < dom.shape[0] - 1)]
    meas_xz = {n: (v[0], v[1]) for n, v in pts.items()}
    streams = list(make_streams(meas_xz, xs1, zs1).values())
    eyes = [truth_xz[k] for k in ("eye_in_R", "eye_out_R", "eye_in_L", "eye_out_L") if k in truth_xz]
    excl = np.zeros_like(dom)
    for (ex, ez) in eyes: excl |= np.hypot(X1 - ex, Z1 - ez) < 10
    for S in streams:
        for (sx, sz) in S:
            excl[max(int(sz) - 2, 0):int(sz) + 3, max(int(sx) - 2, 0):int(sx) + 3] = True
    eye_c = []
    for sd in ("R", "L"):
        if "eye_in_" + sd in truth_xz and "eye_out_" + sd in truth_xz:
            a, b = truth_xz["eye_in_" + sd], truth_xz["eye_out_" + sd]; eye_c.append(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
    # 評估區（跟 M.evaluate 同：|x|<45、下巴到眼上 22 mm）
    roi1 = (np.abs(X1) < 45) & (Z1 > pgz - 9 + 4) & (Z1 < zp + 22) & np.isfinite(Dt1) & np.isfinite(Dm1) & dom
    return dict(case=case, dm=dm, xs1=xs1, zs1=zs1, Dt1=Dt1, Dm1=Dm1, Dm05=Dm05, spots=spots, side_st=side_st, streams=streams,
                excl=excl, eye_c=eye_c, roi1=roi1, truth_xz=truth_xz, ytip=ytip, dom=dom, Vm=Vm, Tm=Tm)


def run_gt(heads, P, scens, tag, save_heads=("t01", "v01")):
    import face_more_gt as M
    import face_pointdepth as F
    OUT = os.path.join(M.FM, "out", KEY); os.makedirs(OUT, exist_ok=True)
    Vm, Tm = M.model_mesh()
    rows_by_head = load_rows()
    allrows = {s: {m: [] for m in ("model", "old", "harm", "topoA", "topo", "topoT")} for s in scens}
    t0 = time.time()
    for h in heads:
        Q = prep_head(h, P, rows_by_head)
        case, dm, xs1, zs1, Dt1, Dm1, Dm05, spots, side_st, streams, excl, eye_c, roi1, truth_xz, ytip, dom = (Q[k] for k in (
            "case", "dm", "xs1", "zs1", "Dt1", "Dm1", "Dm05", "spots", "side_st", "streams", "excl", "eye_c", "roi1", "truth_xz", "ytip", "dom"))
        for sc in scens:
            rng = np.random.default_rng(zlib.crc32(("%s|%s|topogrid" % (h, sc)).encode()))
            Lines, linf = synth_lines(Dt1, dom, rng, sc, ytip, eye_c, xs1, zs1)
            res, diag = run_methods(Lines, dom, spots, side_st, Dm1, streams, P, excl)
            res["model"] = np.where(dom, Dm1, np.nan)
            for mth in ("model", "old", "harm", "topoA", "topo", "topoT"):
                if mth == "model":
                    V = Vm
                elif mth == "old":
                    V, _ = dem_to_mesh(np.where(dom, res["old"], np.nan), dom, Vm, Tm, dm, Dm05, dict(P, fade=4.0), M)
                else:
                    V, _ = dem_to_mesh(res[mth], dom, Vm, Tm, dm, Dm05, P, M)
                r = M.evaluate(V, Tm, case, mth)
                r["dem"] = dem_metrics(res[mth], Dt1, roi1, xs1, zs1, truth_xz)
                if mth == "topo":
                    r["diag"] = diag; r["lines"] = linf
                allrows[sc][mth].append(r)
            if h in save_heads:
                np.savez_compressed(os.path.join(OUT, "gt_%s_%s%s.npz" % (h, sc, tag)), Lines=Lines, dom=dom, Dt=Dt1, Dm=Dm1, xs=xs1, zs=zs1,
                                    spots=spots, side=side_st, streams=np.array(streams, dtype=object),
                                    **{k: v for k, v in res.items() if isinstance(v, np.ndarray)})
            rt = allrows[sc]["topo"][-1]; ro = allrows[sc]["old"][-1]
            print("  %s %-5s 線 %2d｜舊 面中 %.2f P90 %.2f 中線 %.2f 固定 %.2f/%.2f｜新 面中 %.2f P90 %.2f 中線 %.2f 固定 %.2f/%.2f｜DEM 鼻翼 %.2f→%.2f 嘴角 %.2f→%.2f 平台 %.3f→%.3f 窪地 %s→%s (%.0f s)" % (
                h, sc, linf["n_lines"], ro["surf_med"], ro["surf_p90"], ro["mid_rms"], ro["fixed_med"], ro["fixed_p90"],
                rt["surf_med"], rt["surf_p90"], rt["mid_rms"], rt["fixed_med"], rt["fixed_p90"],
                ro["dem"]["鼻翼"], rt["dem"]["鼻翼"], ro["dem"]["嘴角"], rt["dem"]["嘴角"], ro["dem"]["flat_frac"], rt["dem"]["flat_frac"],
                rt["diag"]["topo"]["pits_before"], rt["diag"]["topo"]["pits_after"], time.time() - t0), flush=True)
    summ = {}
    lines_out = []
    for sc in scens:
        summ[sc] = {}
        for mth, rows in allrows[sc].items():
            s = M.summarize(rows)
            dk = ["med", "p90", "rms", "鼻翼", "嘴角", "鼻頭", "flat_frac", "err_lap_rms"]
            s["dem"] = {k: round(float(np.nanmean([r["dem"][k] for r in rows])), 3) for k in dk}
            summ[sc][mth] = s
            lines_out.append(M.fmt_row("%s/%s" % (sc, mth), s) + "  ‖ DEM 中 %.2f P90 %.2f RMS %.2f 鼻翼 %.2f 嘴角 %.2f 鼻頭 %.2f 假平台 %.3f 誤差粗糙 %.3f" % tuple(s["dem"][k] for k in dk))
    txt = "\n".join(lines_out)
    print(txt)
    M.jsave(dict(params=P, heads=heads, summary=summ, rows=allrows), os.path.join(OUT, "gt%s.json" % tag))
    open(os.path.join(OUT, "gt%s.txt" % tag), "w", encoding="utf-8").write(txt + "\n")
    return summ


# ---------------------------------------------------------------------------------------------
# 調參（只在調整組 t01～t08；只看 DEM 指標，不做網格）：各設定共用同一份 ℓ、校正
# ---------------------------------------------------------------------------------------------
def _tune_head(args):
    h, P, scens, cfgs = args
    rows_by_head = load_rows()
    Q = prep_head(h, P, rows_by_head)
    out = []
    for sc in scens:
        rng = np.random.default_rng(zlib.crc32(("%s|%s|topogrid" % (h, sc)).encode()))
        Lines, linf = synth_lines(Q["Dt1"], Q["dom"], rng, sc, Q["ytip"], Q["eye_c"], Q["xs1"], Q["zs1"])
        res, diag = run_methods(Lines, Q["dom"], Q["spots"], Q["side_st"], Q["Dm1"], [], P, Q["excl"], methods=("harm", "topoA"))
        base = dict(harm=dem_metrics(res["harm"], Q["Dt1"], Q["roi1"], Q["xs1"], Q["zs1"], Q["truth_xz"]),
                    topoA=dem_metrics(res["topoA"], Q["Dt1"], Q["roi1"], Q["xs1"], Q["zs1"], Q["truth_xz"]))
        ellA = res["ellA"] if "ellA" in res else surf_contour(Lines, Q["dom"])
        lo, hi = np.nanpercentile(Lines[np.isfinite(Lines)], [0.5, 99.5])
        allspot = np.vstack([Q["spots"], Q["side_st"]])
        wsp = np.r_[1 / Q["spots"][:, 3] ** 2, (1 / Q["side_st"][:, 3] ** 2) * (len(Q["spots"]) / max(len(Q["side_st"]), 1))]
        fN = calib(bilin(ellA, allspot[:, 0], allspot[:, 1]), allspot[:, 2], wsp, lo, hi, nk=P["nk"], lam=P["lam"])
        DEM0 = np.where(Q["dom"], fN(np.nan_to_num(ellA, nan=lo)).reshape(Q["dom"].shape), np.nan)
        for ci, c in enumerate(cfgs):
            PP = dict(P, **c)
            lg = {}
            Z, Zn = topogrid(Lines, Q["dom"], DEM0, fN, allspot, Q["streams"] if PP["kap"] > -5 else [], PP, Q["excl"], lg)
            out.append(dict(h=h, sc=sc, ci=ci, cfg=c, m=dem_metrics(Z, Q["Dt1"], Q["roi1"], Q["xs1"], Q["zs1"], Q["truth_xz"]), base=base, lg=lg))
    print("  %s 完成" % h, flush=True)
    return out


def run_tune(heads, P, scens, cfgs, tag):
    from multiprocessing import Pool
    import face_more_gt as M
    OUT = os.path.join(M.FM, "out", KEY); os.makedirs(OUT, exist_ok=True)
    with Pool(min(len(heads), int(os.environ.get("NPROC", "8")))) as pool:
        R = sum(pool.map(_tune_head, [(h, P, scens, cfgs) for h in heads]), [])
    keys = ["med", "p90", "rms", "鼻翼", "嘴角", "鼻頭", "flat_frac", "err_lap_rms"]
    lines = []
    for sc in scens:
        for b in ("harm", "topoA"):
            v = [np.nanmean([r["base"][b][k] for r in R if r["sc"] == sc and r["ci"] == 0]) for k in keys]
            lines.append("%-5s %-40s " % (sc, b) + " ".join("%s %.3f" % (k, x) for k, x in zip(keys, v)))
        for ci, c in enumerate(cfgs):
            rr = [r for r in R if r["sc"] == sc and r["ci"] == ci]
            v = [np.nanmean([r["m"][k] for r in rr]) for k in keys]
            pits = np.mean([r["lg"]["pits_after"] for r in rr])
            lines.append("%-5s %-40s " % (sc, json.dumps(c)) + " ".join("%s %.3f" % (k, x) for k, x in zip(keys, v)) + " 窪地 %.1f" % pits)
    txt = "\n".join(lines); print(txt)
    open(os.path.join(OUT, "tune%s.txt" % tag), "w", encoding="utf-8").write(txt + "\n")


# =============================================================================================
# 五、主角
# =============================================================================================
def run_hero(P):
    import face_more_gt as M
    import face_pointdepth as F
    from scipy import ndimage
    OUT = os.path.join(M.FM, "out", KEY); os.makedirs(OUT, exist_ok=True)
    IN = os.path.join(M.FM, KEY)
    case = M.hero_case(); dm = case["dm"]
    xs1, zs1 = grid1(dm)
    Vt, Tt = M.hero_head_mesh()
    D05 = F.raster_depth(Vt, Tt, dm); D1 = D05[::2, ::2]
    HL = np.load(os.path.join(IN, "hero_lines.npz"))
    assert np.allclose(HL["xs"], xs1) and np.allclose(HL["zs"], zs1), "hero_lines 格不一致"
    X1, Z1 = np.meshgrid(xs1, zs1)
    # 臉的正面區（跟標準答案一樣 |x|<72、下巴下 25 mm～眼上 50 mm），等高線圖的頭髮／耳後不算
    dom = HL["dom"].astype(bool) & np.isfinite(D1) & (np.abs(X1) < 72) & (Z1 > dm.zp - 145) & (Z1 < dm.zp + 50)
    dom &= (np.nanmax(D1) - np.nan_to_num(D1, nan=-1e9)) < 110
    from scipy import ndimage as _nd
    _lab, _n = _nd.label(dom); dom = _lab == (1 + np.argmax(_nd.sum(dom, _lab, range(1, _n + 1))))
    Lines = HL["L"].astype(float)
    Lines[~dom] = np.nan
    PJ = json.load(open(os.path.join(IN, "points_r02.json"), encoding="utf-8"))
    pts = {}
    for p in PJ["points"]:
        if p.get("xyz_mm") is None or p["type"] not in ("fixed", "midline") or p["name"].startswith(("tragus", "ear_")): continue   # 耳朵不在正面高度場上
        x, y, z = p["xyz_mm"]; sy = (p.get("sigma_mm") or [2, 2, 2])[1]
        pts[p["name"]] = (x, z, y, max(float(sy), P["sspot_min"]))
    spots = []
    for n, v in pts.items():
        cx, cz = to_cell(xs1, zs1, v[0], v[1])
        if 0 <= cz < dom.shape[0] and 0 <= cx < dom.shape[1] and dom[int(cz), int(cx)]:
            spots.append((cx, cz, v[2], v[3]))
    spots = np.array(spots)
    ss = side_stations(case, Vt, Tt, D05, M)
    cx, cz = to_cell(xs1, zs1, ss[:, 0], ss[:, 1])
    side_st = np.stack([cx, cz, ss[:, 2], np.full(len(ss), P["sside"])], 1)
    side_st = side_st[(cz >= 0) & (cz < dom.shape[0] - 1)]
    streams_d = make_streams({n: (v[0], v[1]) for n, v in pts.items()}, xs1, zs1)
    streams = list(streams_d.values())
    X1, Z1 = np.meshgrid(xs1, zs1)
    excl = np.zeros_like(dom)
    for sd in ("R", "L"):
        for k in ("eye_in_", "eye_out_"):
            if k + sd in pts: excl |= np.hypot(X1 - pts[k + sd][0], Z1 - pts[k + sd][1]) < 10
    for S in streams:
        for (sx, sz) in S: excl[max(int(sz) - 2, 0):int(sz) + 3, max(int(sx) - 2, 0):int(sx) + 3] = True
    # Gemini 色相：越大越深 → 值直接用色相（只信順序）
    res, diag = run_methods(Lines, dom, spots, side_st, D1, streams, P, excl)
    out = dict(diag=diag, n_spots=len(spots), n_side=len(side_st), streams=list(streams_d.keys()))
    for mth in ("old", "topo", "topoA", "harm", "topoT"):
        dem = np.where(dom, res["old"], np.nan) if mth == "old" else res[mth]
        V, d05 = dem_to_mesh(dem, dom, Vt, Tt, dm, D05, P, M)
        M.save_mesh(os.path.join(OUT, "hero_%s.npz" % mth), V, Tt)
        dd = d05[np.abs(d05) > 0.05]
        out[mth] = dict(dY_min=float(d05.min()), dY_max=float(d05.max()), dY_mean_abs=float(np.mean(np.abs(dd))) if len(dd) else 0.0)
        # 量測點殘差（DEM 在點上 − 量到的 Y）
        r = [float(bilin(dem, s[0], s[1]) - s[2]) for s in spots]
        out[mth]["spot_resid_med"] = float(np.nanmedian(np.abs(r))); out[mth]["spot_resid_p90"] = float(np.nanquantile(np.abs(r), .9))
        out[mth]["spots"] = {n: round(float(bilin(dem, *to_cell(xs1, zs1, v[0], v[1])) - v[2]), 2) for n, v in pts.items()
                             if 0 <= to_cell(xs1, zs1, v[0], v[1])[1] < dom.shape[0] - 1}
    M.save_mesh(os.path.join(OUT, "hero_base.npz"), Vt, Tt)
    np.savez_compressed(os.path.join(OUT, "hero_maps.npz"), Lines=Lines, dom=dom, Dm=D1, xs=xs1, zs=zs1, spots=spots, side=side_st,
                        streams=np.array(streams, dtype=object), **{k: v for k, v in res.items() if isinstance(v, np.ndarray)})
    M.jsave(out, os.path.join(OUT, "hero.json"))
    print(json.dumps({k: (v if k != "diag" else v) for k, v in out.items() if k not in ("old", "topo", "topoA", "harm", "topoT")}, ensure_ascii=False, default=str)[:1500])
    for mth in ("old", "harm", "topoA", "topo", "topoT"):
        o = out[mth]; print("%-6s ΔY %.1f～%.1f（平均 |ΔY| %.2f）量測點殘差 中 %.2f P90 %.2f" % (mth, o["dY_min"], o["dY_max"], o["dY_mean_abs"], o["spot_resid_med"], o["spot_resid_p90"]))


# =============================================================================================
# 六、本機：Gemini 等高線圖 → 模型格上的等高線（不需要 scipy）
# =============================================================================================
def prep_hero():
    import cv2
    import face_contour as FC
    CH = os.path.dirname(HERE)
    OUTD = os.path.join(CH, "face_more", KEY); os.makedirs(OUTD, exist_ok=True)
    P = FC.params()
    im, h, col, gray = FC.read_contour(P)
    N = im.shape[0]
    # 每條彩色線＝一個連通塊，值＝塊的色相中位數（JPEG 色雜訊不會讓同一條線有不同值）
    n, lab, st, _ = cv2.connectedComponentsWithStats(col.astype(np.uint8), connectivity=8)
    med = np.full(n, np.nan)
    flat_lab = lab.ravel(); flat_h = h.ravel()
    order = np.argsort(flat_lab, kind="stable"); sl = flat_lab[order]; hh = flat_h[order]
    starts = np.searchsorted(sl, np.arange(n + 1))
    spread = np.zeros(n)
    for c in range(1, n):
        a, b = starts[c], starts[c + 1]
        if b - a < 40: continue
        v = hh[a:b]; med[c] = np.median(v); spread[c] = np.percentile(v, 90) - np.percentile(v, 10)
    Hc = np.where(lab > 0, med[lab], np.nan)
    # 一個塊色相差太大（兩條線黏在一起）→ 用像素自己的色相
    big = (lab > 0) & (spread[lab] > 12)
    Hc[big] = h[big]
    # 頭外區（同舊法）
    lines = cv2.dilate((col | gray).astype(np.uint8), np.ones((5, 5), np.uint8))
    ff = lines.copy() * 255; msk = np.zeros((N + 2, N + 2), np.uint8)
    for seed in ((2, 2), (N - 3, 2), (2, 600), (N - 3, 600)):
        if ff[seed[1], seed[0]] == 0: cv2.floodFill(ff, msk, seed, 128)
    dom_img = ff != 128
    # 對齊：舊法同一組特徵點（模型 → 等高線圖）
    D, LM = FC.load_probe("probe_base.npz")
    keys = P["align_keys"]; g = P["g_lm"]
    sim_mg = FC.similarity([[-LM[k][0], -LM[k][2]] for k in keys], [g[k] for k in keys])
    xs1, zs1 = D["xs"][::2], D["zs"][::2]
    s = sim_mg[0]; half = s * 0.3          # 取樣窗半寬（像素）：線寬約 4 px，窗太大會把相鄰格都算成線
    L = np.full((len(zs1), len(xs1)), np.nan); dom = np.zeros(L.shape, bool)
    for i, z in enumerate(zs1):
        for j, x in enumerate(xs1):
            u, v = FC.apply_sim(sim_mg, [[-x, -z]])[0]
            if not (0 <= u < N and 0 <= v < N): continue
            dom[i, j] = dom_img[int(v), int(u)]
            u0, u1 = int(max(u - half, 0)), int(min(u + half + 1, N)); v0, v1 = int(max(v - half, 0)), int(min(v + half + 1, N))
            blk = Hc[v0:v1, u0:u1]; okb = np.isfinite(blk)
            if okb.sum() >= 2: L[i, j] = float(np.median(blk[okb]))
    np.savez_compressed(os.path.join(OUTD, "hero_lines.npz"), L=L, dom=dom, xs=xs1, zs=zs1, px_per_mm=s)
    print("線格 %d、域 %d 格、色相 %.0f～%.0f、px/mm %.2f、連通塊 %d" % (np.isfinite(L).sum(), dom.sum(), np.nanmin(L), np.nanmax(L), s, n))



def skin_prep(dst, names):
    """主角網格 npz → face_skin_render.py 的 ict 格式（V 英雄座標 mm＋眼球；預先補掉它的眼睛高度位移）"""
    import face_more_gt as M
    OUT = os.path.join(M.FM, "out", KEY)
    G = M.read_glb(os.path.join(M.HERO, "01-hero.glb"))
    ek = next((k for k in G if k.lower().endswith("eyes")), "low-poly")     # MPFB 眼球網格名稱是 low-poly
    Ve = M.gl_to_model(G[ek][0]); Te = G[ek][1]
    eye_z = Ve[:, 2].mean() / 1000.0
    dz = (eye_z - 1.5975) * 1000.0                    # face_skin_render 的 ict 會加 (eye_z − 1.5975)，這裡先扣掉
    os.makedirs(dst, exist_ok=True)
    for n in names:
        D = np.load(os.path.join(OUT, "hero_%s.npz" % n))
        V = np.vstack([D["V"], Ve]); T = np.vstack([D["T"], Te + len(D["V"])])
        TP = np.array(["face"] * len(D["T"]) + ["eyeL"] * len(Te))
        V = V - np.array([0, 0, dz])
        np.savez_compressed(os.path.join(dst, "hero_%s.npz" % n), V=V.astype(np.float32), T=T.astype(np.int32), TP=TP)
    print("eye_z %.4f dz %.2f mm → %s" % (eye_z, dz, dst))


# =============================================================================================
# 七、本機拼圖：過程示意（<key>_proc.jpg）
# =============================================================================================
def figs(src, dst, gt_npz, summ_json=None, hero_json=None):
    import cv2
    from PIL import Image, ImageDraw, ImageFont
    def font(n, bold=False):
        for f in ((r"C:\Windows\Fonts\msjhbd.ttc",) if bold else ()) + (r"C:\Windows\Fonts\msjh.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"):
            if os.path.exists(f): return ImageFont.truetype(f, n)
        return ImageFont.load_default()
    BG = (246, 246, 244)
    def flip(a): return a[::-1, ::-1]
    def shade(Z, dom):
        gz, gx = np.gradient(np.nan_to_num(Z, nan=np.nanmin(Z)))
        gx = -gx                                       # 影像左右翻（畫面左＝人物右）
        nx, ny, nz = -gx, gz, np.ones_like(gx)         # 影像座標（列往下）：z 往上 → 影像往上
        n = np.sqrt(nx ** 2 + ny ** 2 + nz ** 2)
        L = np.array([-0.55, -0.55, 0.63]); L /= np.linalg.norm(L)
        v = (nx * L[0] + ny * L[1] + nz * L[2]) / n
        g = np.clip(70 + 185 * v, 0, 255)
        g = np.where(dom, g, np.nan)
        return g
    def gray_rgb(g):
        a = np.nan_to_num(g, nan=-1)
        rgb = np.stack([a] * 3, -1)
        rgb[a < 0] = BG
        return np.clip(rgb, 0, 255).astype(np.uint8)
    def lines_rgb(Lines, dom, base=None, alpha=1.0):
        rgb = np.full(Lines.shape + (3,), 255, np.uint8) if base is None else base.copy()
        rgb[~dom] = BG
        m = np.isfinite(Lines)
        if m.any():
            lo, hi = np.nanmin(Lines), np.nanmax(Lines)
            t = np.clip((Lines - lo) / max(hi - lo, 1e-6), 0, 1)
            # 紅（前）→ 紫（後）
            hue = (t * 135).astype(np.uint8)
            hsv = np.stack([hue, np.full_like(hue, 230), np.full_like(hue, 225)], -1)
            col = cv2.cvtColor(hsv.reshape(-1, 1, 3), cv2.COLOR_HSV2RGB).reshape(Lines.shape + (3,))
            rgb[m] = (alpha * col[m] + (1 - alpha) * rgb[m]).astype(np.uint8)
        return rgb
    def div_rgb(E, dom, lim=4.0):
        t = np.clip(np.nan_to_num(E) / lim, -1, 1)
        r = np.where(t > 0, 255, 255 * (1 + t)); g = 255 * (1 - np.abs(t)); b = np.where(t < 0, 255, 255 * (1 - t))
        rgb = np.stack([r, g, b], -1).astype(np.uint8)
        rgb[~dom | ~np.isfinite(E)] = BG
        return rgb
    def img(rgb, sc):
        im = Image.fromarray(np.ascontiguousarray(flip(rgb)))
        return im.resize((int(im.width * sc), int(im.height * sc)), Image.LANCZOS)
    def overlay_pts(im, sc, H, W, spots=None, side=None, streams=None):
        d = ImageDraw.Draw(im)
        tf = lambda cx, cz: ((W - 1 - cx) * sc, (H - 1 - cz) * sc)
        if streams is not None:
            for S in streams:
                pts = [tf(x, z) for x, z in S]
                d.line(pts, fill=(20, 90, 230), width=3)
        if side is not None:
            for s in side[::3]:
                x, y = tf(s[0], s[1]); d.ellipse((x - 1.5, y - 1.5, x + 1.5, y + 1.5), fill=(40, 40, 40))
        if spots is not None:
            for s in spots:
                x, y = tf(s[0], s[1]); d.ellipse((x - 4, y - 4, x + 4, y + 4), fill=(0, 0, 0), outline=(255, 255, 255))
        return im
    G = np.load(gt_npz, allow_pickle=True)
    Hh = np.load(os.path.join(src, "hero_maps.npz"), allow_pickle=True)
    Wd = 1500; pad = 14; ncol = 6
    pw = (Wd - pad * (ncol + 1)) // ncol
    rows = []
    f_t, f_s, f_c = font(30, True), font(19, True), font(16)
    def panel_row(title, panels):
        hmax = max(p[1].height for p in panels)
        R = Image.new("RGB", (Wd, hmax + 92), (255, 255, 255)); d = ImageDraw.Draw(R)
        d.text((pad, 6), title, fill=(25, 25, 25), font=f_s)
        for i, (cap, im, sub) in enumerate(panels):
            x = pad + i * (pw + pad)
            R.paste(im, (x + (pw - im.width) // 2, 36))
            d.text((x, 40 + hmax), cap, fill=(20, 20, 20), font=f_c)
            if sub: d.text((x, 62 + hmax), sub, fill=(110, 110, 110), font=font(13))
        return R
    # ---- 第 1 排：標準答案頭（合成 Gemini 式等高線）
    dom = G["dom"]; H, W = dom.shape; sc = pw / W
    Dt = G["Dt"]
    hs = lambda Z: gray_rgb(shade(Z, dom))
    st = list(G["streams"])
    p1 = img(lines_rgb(G["Lines"], dom), sc)
    p2 = overlay_pts(img(lines_rgb(G["Lines"], dom, base=hs(G["topoA"]), alpha=0.55), sc), sc, H, W, G["spots"], G["side"], st)
    ell = G["ellA"]; ell_rgb = lines_rgb(np.where(dom, ell, np.nan), dom)
    p3 = img((0.55 * ell_rgb + 0.45 * hs(G["topoA"])).astype(np.uint8), sc)
    p4 = img(hs(G["topo"]), sc)
    p5 = img(div_rgb(G["harm"] - Dt, dom), sc)
    p6 = img(div_rgb(G["topo"] - Dt, dom), sc)
    rows.append(panel_row("A　標準答案頭驗證（ICT 頭，合成「Gemini 式」等高線：線距不等、位置偏移 1.6 mm、只知道第幾條）",
                          [("① 輸入等高線", p1, "紅＝前（鼻尖）→ 紫＝後"), ("② 加量測點＋谷線", p2, "黑點＝點深度工具、灰＝側面剪影、藍＝谷線"),
                           ("③ r.surf.contour 內插", p3, "上下兩條線的測地距離比例"), ("④ TOPOGRID 精修＋排水", p4, "薄板張力樣條＋谷線單調＋去窪地"),
                           ("⑤ 舊法誤差（調和填補）", p5, "藍＝太後、紅＝太前，±4 mm"), ("⑥ 新法誤差", p6, "同色階")]))
    # ---- 第 2 排：主角（Gemini 等高線圖）
    domh = Hh["dom"]; Hh_, Wh_ = domh.shape; sch = pw / Wh_
    hsh = lambda Z: gray_rgb(shade(Z, domh))
    gem = os.path.join(os.path.dirname(HERE), "face_contour", "gemini_front_v1.jpg")
    q1 = Image.open(gem).convert("RGB").crop((330, 300, 1730, 1900)); q1 = q1.resize((pw, int(pw * 1600 / 1400)), Image.LANCZOS)
    sth = list(Hh["streams"])
    q2 = overlay_pts(img(lines_rgb(Hh["Lines"], domh), sch), sch, Hh_, Wh_, Hh["spots"], Hh["side"], sth)
    q3 = img(hsh(Hh["harm"]), sch)
    q4 = img(hsh(Hh["topoT"]), sch)
    q5 = img(div_rgb(Hh["topoT"] - Hh["Dm"], domh, 8.0), sch)
    # 校正圖：量測點 Y vs ℓ ＋ 擬合曲線（重新算一次，本機只要 numpy）
    q6 = Image.new("RGB", (pw, q4.height), (255, 255, 255)); d6 = ImageDraw.Draw(q6)
    sp = np.vstack([Hh["spots"], Hh["side"]]); ellh = Hh["ellA"]
    lv = bilin(ellh, sp[:, 0], sp[:, 1]); yy = sp[:, 2]; ok = np.isfinite(lv)
    lv, yy, kind = lv[ok], yy[ok], np.r_[np.zeros(len(Hh["spots"])), np.ones(len(Hh["side"]))][ok]
    x0, x1 = np.nanmin(lv), np.nanmax(lv); y0, y1 = np.nanmin(yy) - 3, np.nanmax(yy) + 3
    mx = lambda v: 30 + (v - x0) / (x1 - x0 + 1e-9) * (pw - 45); my = lambda v: q6.height - 40 - (v - y0) / (y1 - y0) * (q6.height - 70)
    d6.line([(30, q6.height - 40), (pw - 10, q6.height - 40)], fill=(0, 0, 0)); d6.line([(30, 20), (30, q6.height - 40)], fill=(0, 0, 0))
    for l, y, k in zip(lv, yy, kind):
        r = 2 if k else 4
        d6.ellipse((mx(l) - r, my(y) - r, mx(l) + r, my(y) + r), fill=(120, 120, 120) if k else (0, 0, 0))
    # 用 DEM0（topoA）在線上的值畫曲線
    Lf = Hh["Lines"]; A0 = Hh["topoA"]; mm_ = np.isfinite(Lf) & np.isfinite(A0)
    u = np.unique(np.round(Lf[mm_]))
    cur = [(mx(v), my(np.median(A0[mm_ & (np.round(Lf) == v)]))) for v in u]
    if len(cur) > 1: d6.line(cur, fill=(220, 60, 40), width=3)
    d6.text((34, 2), "量測點 Y（mm）", fill=(0, 0, 0), font=font(13)); d6.text((pw - 120, q6.height - 34), "等高線值（色相）", fill=(0, 0, 0), font=font(13))
    rows.append(panel_row("B　主角（Gemini 等高線圖＋點深度工具 r02 量測點＋側面剪影）",
                          [("① Gemini 等高線圖", q1, "只信順序，不信 mm"), ("② 對到模型格＋點＋谷線", q2, "1 mm 格"),
                           ("③ 舊法內插（調和）", q3, "線與線之間拉平"), ("④ 新法（模板輔助校正版）", q4, "r.surf.contour＋TOPOGRID"),
                           ("⑤ 新法減正式主角", q5, "紅＝往前、藍＝往後，±8 mm"), ("⑥ 單調校正", q6, "黑＝量測點、灰＝側面、紅＝校正曲線")]))
    # ---- 第 3 排：鼻翼、嘴角放大（標準答案頭）
    X = G["xs"]; Z = G["zs"]
    zi = np.nonzero((Z > Z[0]) & True)[0]
    # 放大範圍：鼻尖下 0～60 mm、|x|<30
    tip_i = np.unravel_index(np.nanargmax(np.where(dom, Dt, -1e9)), Dt.shape)
    i0, i1 = max(tip_i[0] - 58, 0), min(tip_i[0] + 8, H); jc = W // 2; j0, j1 = jc - 30, jc + 31
    def zoom(Zd):
        g = shade(Zd, dom)[i0:i1, j0:j1]
        return img(gray_rgb(g), pw / (j1 - j0))
    zs_ = [("真值", zoom(Dt), ""), ("舊法：調和填補", zoom(G["harm"]), "等高線之間有平台／折線"),
           ("舊法管線（模板＋低通 ±4）", zoom(G["old"]), "大多還是模板"), ("新法 ③ r.surf.contour", zoom(G["topoA"]), ""),
           ("新法 ④ TOPOGRID＋排水", zoom(G["topo"]), "平台少了，但細節變糊"), ("中性模板（不量）", zoom(G["Dm"]), "")]
    rows.append(panel_row("C　放大：鼻翼～嘴角（標準答案頭，光影＝表面起伏）", zs_))
    # ---- 數字
    txt = []
    if summ_json and os.path.exists(summ_json):
        S = json.load(open(summ_json, encoding="utf-8"))["summary"]
        nm = dict(model="中性模板", old="舊法管線", harm="舊法內插", topoA="新③", topo="新④ TOPOGRID", topoT="新④＋模板校正")
        for sc in S:
            t = "　".join("%s %.2f／%.2f" % (nm[m], S[sc][m]["dem"]["med"], S[sc][m]["dem"]["p90"]) for m in ("model", "old", "harm", "topoA", "topo", "topoT") if m in S[sc])
            pass
        txt.append("驗收組 v01～v04、相機＝7.6 px 標點 BA 解（同點深度工具）。數字＝臉部正面深度 |誤差| 中位數／P90（mm）；點深度工具：固定點 1.02／3.03、中線 RMS 1.96")
        for sc in S:
            t = "　".join("%s %.2f／%.2f" % (nm[m], S[sc][m]["dem"]["med"], S[sc][m]["dem"]["p90"]) for m in ("model", "old", "harm", "topo", "topoT") if m in S[sc])
            t += "　｜中線 RMS 舊 %.2f 新 %.2f｜假平台 舊內插 %.3f 新 %.3f" % (S[sc]["old"]["mid_rms"], S[sc]["topo"]["mid_rms"], S[sc]["harm"]["dem"]["flat_frac"], S[sc]["topo"]["dem"]["flat_frac"])
            txt.append("%s：%s" % ({"g": "Gemini 式", "gb": "Gemini 式＋眉骨大錯", "gr": "Gemini 式＋各區線距不一致", "ideal": "理想等高線"}.get(sc, sc), t))
    ft = font(14); dd = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    wr = []
    for t in txt:
        parts = t.split("｜"); cur = ""
        for k, pt in enumerate(parts):
            cand = pt if not cur else cur + "｜" + pt
            if dd.textlength(cand, font=ft) > Wd - 2 * pad and cur:
                wr.append(cur); cur = "　　" + pt
            else: cur = cand
        wr.append(cur)
    txt = wr
    R = Image.new("RGB", (Wd, 30 + 24 * max(len(txt), 1)), (255, 255, 255)); d = ImageDraw.Draw(R)
    for k, t in enumerate(txt): d.text((pad, 8 + 24 * k), t, fill=(30, 30, 30), font=ft)
    rows.append(R)
    head = Image.new("RGB", (Wd, 52), (255, 255, 255)); ImageDraw.Draw(head).text((pad, 8), "等高線轉 DEM（水文強化內插）：ANUDEM／TOPOGRID、GRASS r.surf.contour 套到人臉", fill=(0, 0, 0), font=f_t)
    rows = [head] + rows
    out = Image.new("RGB", (Wd, sum(r.height for r in rows)), (255, 255, 255))
    y = 0
    for r in rows: out.paste(r, (0, y)); y += r.height
    os.makedirs(dst, exist_ok=True)
    out.save(os.path.join(dst, KEY + "_proc.jpg"), quality=85)
    print("寫出", os.path.join(dst, KEY + "_proc.jpg"), out.size)



if __name__ == "__main__":
    a = sys.argv[1:]; mode = a[0]
    A = {a[i][2:]: a[i + 1] for i in range(1, len(a) - 1, 2) if a[i].startswith("--")}
    P = dict(DEF)
    for k, v in A.items():
        if k in P: P[k] = float(v) if k not in ("drain_it", "nk", "sline_auto", "s0_follow") else int(v)
    if mode == "prep-hero":
        prep_hero()
    elif mode == "gt":
        import face_more_gt as M
        st = A.get("set", "tune")
        heads = A["heads"].split(",") if "heads" in A else (M.HEADS_TUNE if st == "tune" else M.HEADS_TEST if st == "test" else M.HEADS_TUNE + M.HEADS_TEST)
        run_gt(heads, P, A.get("scen", "g,gb,ideal").split(","), A.get("tag", "_" + st))
    elif mode == "tune":
        import face_more_gt as M
        cfgs = json.loads(A["cfgs"]) if "cfgs" in A else json.load(open(A["cfgfile"], encoding="utf-8"))
        run_tune(A["heads"].split(",") if "heads" in A else M.HEADS_TUNE, P, A.get("scen", "g,gb").split(","), cfgs, A.get("tag", ""))
    elif mode == "hero":
        run_hero(P)
    elif mode == "skin-prep":
        skin_prep(a[1], a[2].split(","))
    elif mode == "figs":
        figs(a[1], a[2], a[3], a[4] if len(a) > 4 else None)
