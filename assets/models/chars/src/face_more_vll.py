# 主角臉「更多建模方法」12：vll-objectmatch 垂直線軌跡法（物方逐格找深度）
#   地理對應：航測 DEM 自動化的 VLL（Vertical Line Locus）物方匹配——對地面每一格 (X,Y) 沿「鉛垂線」試很多個高程 Z，
#   把每個 Z 投影到所有航照，看哪個 Z 讓各照片最一致，就是那一格的高程；最後做 DEM 平滑／補洞。
#   套到人臉：頭＝地球，用球面柵格（經度 θ × 緯度 φ → 半徑 r，radial DEM），鉛垂線＝從頭中心往外的「半徑線」。
#     1) 趨勢面＝中性模型（GT 用 ICT m00、主角用正式 01-hero.glb 的頭）→ 每格的模型半徑 r0、法線、各照片能不能看到（z-buffer）
#     2) 每格沿半徑試 Δ（−14～+14 mm，每 0.5 mm），在「物方」切線平面放 7×7 小格（0.8 mm 間距），投影到 4 張照片取灰階，
#        算「物方梯度場」（梯度在臉皮切平面上的方向與大小，不是顏色）→ 照片兩兩比梯度方向一致度（cosine）→ 投票
#     3) 側面剪影距離場：輪廓格（側面相機看過去剛好擦邊的格）要落在剪影邊上
#     4) 代價體 → 半全域匹配 SGM（4 方向動態規劃，相鄰格深度跳動有罰分）→ 每格最佳 Δ（拋物線次格）→ 信心
#     5) 信心加權平滑（膜＋拉回趨勢面）＝DEM 補洞／平滑 → Δ 場 → 模型頂點沿半徑移動 → 重建頭
#   不用任何學習模型；只用 numpy／scipy／OpenCV。相機沿用點深度工具（GT：真值點＋7.6 px 雜訊→audit_cams；主角：cameras.json）。
#
# 用法（DGX：cd ~/projects/face-more && docker compose run --rm -T fm python -X utf8 /fm/src/face_more_vll.py <指令> ...）
#   gt   --set tune|test|all --run r01 [--opts k=v,...]     標準答案頭重建＋量 mm
#   hero [--opts ...]                                         主角照片重建 → out/vll/hero/（mesh npz、DEM、除錯資料）
#   figs                                                      過程示意圖 vll_proc.jpg（要先跑 gt 的 t01 除錯與 hero）
import os, sys, json, math, time
import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M      # noqa: E402  （共用：標準答案、相機、評估；唯讀使用）
F, G = M.F, M.G
import cv2                    # noqa: E402

OUTV = os.path.join(M.FM, "out", "vll")
DEF = dict(feat="mag", dstep=0.8, dlo=-14.0, dhi=14.0, dd=0.5, patch=7, h=0.8, blur=1.5, eps=1.5,
           sil=1.0, silsig=0.6, silviews="side", prior=0.002, P1=0.03, P2=0.30, mu=4.0, nu=0.02, conf0=0.3,
           th0=-100.0, th1=100.0, ph0=-68.0, ph1=62.0, back=95.0, down=15.0, thlim=75.0, chunk=700, mindv=2, hairz=25.0)


def opts_parse(s):
    o = dict(DEF)
    if s:
        for kv in s.split(","):
            k, v = kv.split("=")
            o[k] = v if k in ("silviews", "feat") else float(v)
    return o


# ---------------------------------------------------------------------------------------------
# 1. 球面柵格（頭＝地球）
# ---------------------------------------------------------------------------------------------
def sph_dir(th, ph):
    t, p = np.radians(th), np.radians(ph)
    return np.stack([np.cos(p) * np.sin(t), np.cos(p) * np.cos(t), np.sin(p)], -1)


def to_sph(V, C):
    d = V - C; r = np.linalg.norm(d, axis=1)
    th = np.degrees(np.arctan2(d[:, 0], d[:, 1])); ph = np.degrees(np.arcsin(np.clip(d[:, 2] / np.maximum(r, 1e-9), -1, 1)))
    return th, ph, r


class Grid:
    def __init__(self, C, o):
        st = o["dstep"]
        self.C = np.asarray(C, float)
        self.th = np.arange(o["th0"], o["th1"] + 1e-6, st); self.ph = np.arange(o["ph0"], o["ph1"] + 1e-6, st)
        TH, PH = np.meshgrid(self.th, self.ph)
        self.dir = sph_dir(TH, PH)          # (nφ, nθ, 3)
        self.shape = TH.shape


def radial_raster(V, T, g):
    """網格 → 每格最外面的半徑（借用點深度工具的 raster_depth：把 (θ, r, φ) 當 (x, y, z)）"""
    th, ph, r = to_sph(V, g.C)
    keep = (np.abs(th[T]) < 150).all(1) & ((th[T].max(1) - th[T].min(1)) < 40)
    W = np.stack([th, r, ph], 1)
    dm = type("D", (), {})(); dm.xs, dm.zs = g.th, g.ph; dm.Y = np.zeros(g.shape)
    return F.raster_depth(W, T[keep], dm)


def fill_nan(A, it=200):
    A = A.copy(); m = np.isfinite(A)
    if m.all(): return A
    from scipy import ndimage
    idx = ndimage.distance_transform_edt(~m, return_distances=False, return_indices=True)
    return A[tuple(idx)]


def surf_normals(P):
    """P (nφ, nθ, 3) 網格表面點 → 朝外法線"""
    dth = np.gradient(P, axis=1); dph = np.gradient(P, axis=0)
    n = np.cross(dth, dph)
    n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9)
    return n


# ---------------------------------------------------------------------------------------------
# 2. 照片：灰階＋模糊；剪影距離場；可見度
# ---------------------------------------------------------------------------------------------
def prep_img(rgb, blur):
    g = (0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]).astype(np.float32)
    return cv2.GaussianBlur(g, (0, 0), blur) if blur > 0 else g


def sdf_of(rgb, bg):
    m = M.silhouette_mask(rgb, bg).astype(np.uint8)
    din = cv2.distanceTransform(m, cv2.DIST_L2, 5); dout = cv2.distanceTransform(1 - m, cv2.DIST_L2, 5)
    return (din - dout).astype(np.float32), m


def sample(img, uv):
    u = uv[..., 0].astype(np.float32).ravel(); v = uv[..., 1].astype(np.float32).ravel()
    n = len(u); W = 4096; m = -(-n // W); pad = m * W - n
    u = np.concatenate([u, np.full(pad, -10, np.float32)]).reshape(m, W); v = np.concatenate([v, np.full(pad, -10, np.float32)]).reshape(m, W)
    out = np.concatenate([cv2.remap(img, u[i:i + 30000], v[i:i + 30000], cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=np.nan)
                          for i in range(0, m, 30000)], 0)
    return out.ravel()[:n].reshape(uv.shape[:-1])


def visibility(P, N, valid, cam, shape_img, binpx=8.0, tol=3.0):
    """模型表面格在這台相機：面向權重 × z-buffer 沒被擋"""
    uv = F.project(cam, P.reshape(-1, 3)).reshape(P.shape[:-1] + (2,))
    zc = ((P - F.C0) @ cam["R"][2])
    tv = -cam["R"][2]
    face = (N @ tv)
    H, W = shape_img
    inb = valid & (uv[..., 0] > 5) & (uv[..., 0] < W - 5) & (uv[..., 1] > 5) & (uv[..., 1] < H - 5) & (face > 0)
    bi = np.floor(uv / binpx).astype(int)
    nb = int(W / binpx) + 2
    key = np.where(inb, bi[..., 1] * nb + bi[..., 0], -1)
    zmin = np.full(nb * nb, np.inf)
    np.minimum.at(zmin, key[inb], zc[inb])
    vis = inb & (zc <= zmin[np.clip(key, 0, None)] + tol)
    w = np.clip((face - 0.1) / 0.4, 0, 1) * vis
    return w, uv, face


# ---------------------------------------------------------------------------------------------
# 3. VLL 代價體
# ---------------------------------------------------------------------------------------------
def vll(case, Vm, Tm, pupil, o, debug_cells=None, log=print):
    t0 = time.time()
    C = np.array([0.0, pupil[1] - o["back"], pupil[2] - o["down"]])
    g = Grid(C, o)
    R0 = radial_raster(Vm, Tm, g)
    valid0 = np.isfinite(R0)
    R0f = fill_nan(R0)
    P0 = C + R0f[..., None] * g.dir
    N0 = surf_normals(P0)
    N0 *= np.sign((N0 * g.dir).sum(-1, keepdims=True) + 1e-9)
    views = list(F.VIEWS)
    imgs = {v: prep_img(case["imgs"][v], o["blur"]) for v in views}
    Wv, faces = {}, {}
    for v in views:
        Wv[v], _, faces[v] = visibility(P0, N0, valid0, case["cams"][v], imgs[v].shape)
    nvis = sum((Wv[v] > 0.05).astype(int) for v in views)
    act = valid0 & (nvis >= o["mindv"])
    D = np.arange(o["dlo"], o["dhi"] + 1e-6, o["dd"]); nD = len(D)
    # 物方小格
    k = int(o["patch"]); a = (np.arange(k) - (k - 1) / 2) * o["h"]
    AA, BB = np.meshgrid(a, a)                           # BB：沿 e2（上）、AA：沿 e1（橫）
    e1 = np.cross(np.array([0, 0, 1.0]), N0); e1 /= np.maximum(np.linalg.norm(e1, axis=-1, keepdims=True), 1e-9)
    e2 = np.cross(N0, e1)
    cost = np.full(g.shape + (nD,), np.nan, np.float32)
    texw = np.zeros(g.shape, np.float32)
    eps = o["eps"] * math.sqrt(2 * (k - 2) ** 2)
    ii, jj = np.nonzero(act)
    pairs = [(a_, b_) for i_, a_ in enumerate(views) for b_ in views[i_ + 1:]]
    dbg = {}
    for c0 in range(0, len(ii), int(o["chunk"])):
        I, J = ii[c0:c0 + int(o["chunk"])], jj[c0:c0 + int(o["chunk"])]
        n = len(I)
        base = C + (R0f[I, J][:, None, None, None, None] + D[None, :, None, None, None]) * g.dir[I, J][:, None, None, None, :]
        off = AA[None, None, :, :, None] * e1[I, J][:, None, None, None, :] + BB[None, None, :, :, None] * e2[I, J][:, None, None, None, :]
        X = (base + off).astype(np.float64)                                 # (n, nD, k, k, 3)
        Gd = {}
        for v in views:
            w = Wv[v][I, J]
            if not (w > 0.05).any(): continue
            uv = F.project(case["cams"][v], X.reshape(-1, 3)).reshape(X.shape[:-1] + (2,))
            S = sample(imgs[v], uv)
            gx = (S[..., 1:-1, 2:] - S[..., 1:-1, :-2]) * 0.5
            gy = (S[..., 2:, 1:-1] - S[..., :-2, 1:-1]) * 0.5
            gx = np.where(np.isfinite(gx), gx, 0).reshape(n, nD, -1); gy = np.where(np.isfinite(gy), gy, 0).reshape(n, nD, -1)
            feats = []
            mode = o["feat"]
            if mode == "ncc":                                     # 對照：傳統灰階 NCC（比顏色）
                Sv = np.where(np.isfinite(S), S, 0).reshape(n, nD, -1); feats.append(Sv - Sv.mean(-1, keepdims=True))
            if mode in ("grad",):                                 # 梯度向量（含正負號）
                feats.append(np.concatenate([gx, gy], -1))
            if mode in ("ori2", "mo"):                            # 梯度方向（倍角，不分亮暗方向）
                mg = np.sqrt(gx ** 2 + gy ** 2) + 1e-6
                feats.append(np.concatenate([(gx ** 2 - gy ** 2) / mg, 2 * gx * gy / mg], -1))
            if mode in ("mag", "mo"):                             # 邊緣強度圖（去平均）
                mg = np.sqrt(gx ** 2 + gy ** 2)
                feats.append(mg - mg.mean(-1, keepdims=True))
            gg = np.concatenate(feats, -1).astype(np.float32)
            nm = np.linalg.norm(gg, axis=-1)
            Gd[v] = (gg, nm, w)
            if debug_cells is not None:
                for (di, dj) in debug_cells:
                    hit = np.flatnonzero((I == di) & (J == dj))
                    if len(hit): dbg.setdefault((di, dj), {})[v] = dict(S=S[hit[0]], uv=uv[hit[0], :, (k - 1) // 2, (k - 1) // 2])
        num = np.zeros((n, nD), np.float32); den = np.zeros((n, 1), np.float32); tx = np.zeros(n, np.float32)
        for (va, vb) in pairs:
            if va not in Gd or vb not in Gd: continue
            ga, na, wa = Gd[va]; gb, nb, wb = Gd[vb]
            ww = (wa * wb)[:, None].astype(np.float32)
            cs = (ga * gb).sum(-1) / ((na + eps) * (nb + eps))
            num += ww * cs; den += ww
            tx += (wa * wb) * np.sqrt(np.median(na, 1) * np.median(nb, 1))
        sc = np.where(den > 0.02, num / np.maximum(den, 1e-6), 0.0)
        cost[I, J] = 1.0 - sc
        texw[I, J] = tx / np.maximum(den[:, 0], 1e-6)
    log("  資料項 %.1f s（%d 格 × %d 深度 × %d 小格點 × 4 張）" % (time.time() - t0, len(ii), nD, k * k))
    data = np.where(np.isfinite(cost), cost, 1.0).astype(np.float32)
    # 剪影距離場（輪廓格）
    silc = np.zeros_like(data)
    sdfs = {}
    for v in [s for s in str(o["silviews"]).split("+") if s]:
        if v not in views: continue
        sdf, _ = sdf_of(case["imgs"][v], case.get("bg"))
        sdfs[v] = sdf
        cam = case["cams"][v]
        cont = np.exp(-(faces[v] / 0.2) ** 2 / 2) * valid0
        uv0 = F.project(cam, P0.reshape(-1, 3)).reshape(P0.shape[:-1] + (2,))
        d0 = sample(sdf, uv0)
        near = np.isfinite(d0) & (np.abs(d0) < 5.0 * cam["s"])
        if case["h"] == "hero":
            near &= P0[..., 2] < pupil[2] + o["hairz"]
        cont = cont * near
        I, J = np.nonzero(cont > 0.05)
        X = C + (R0f[I, J][:, None] + D[None, :])[..., None] * g.dir[I, J][:, None, :]
        uv = F.project(cam, X.reshape(-1, 3)).reshape(X.shape[:-1] + (2,))
        dd = sample(sdf, uv) / cam["s"]
        cc = np.minimum((np.where(np.isfinite(dd), dd, 10.0) / o["silsig"]) ** 2, 9.0)
        silc[I, J] += (o["sil"] * cont[I, J])[:, None] * cc
    prior = o["prior"] * (D / 8.0) ** 2
    vol = data + silc + prior[None, None, :]
    # SGM（4 方向）
    S = sgm(vol, o["P1"], o["P2"], act | (silc.max(-1) > 0))
    best = np.argmin(S, -1)
    b0 = np.clip(best, 1, nD - 2)
    c_m, c_0, c_p = [np.take_along_axis(S, (b0 + q)[..., None], -1)[..., 0] for q in (-1, 0, 1)]
    den = c_m - 2 * c_0 + c_p
    sub = np.where(den > 1e-6, 0.5 * (c_m - c_p) / np.maximum(den, 1e-6), 0.0)
    draw = D[b0] + np.clip(sub, -0.5, 0.5) * o["dd"]
    # 信心：資料曲線的「最低點有多突出」× 紋理 × 看得到的照片數
    dsel = np.take_along_axis(data, best[..., None], -1)[..., 0]
    dmed = np.median(data, -1)
    sharp = np.clip((dmed - dsel) / 0.3, 0, 1)
    tex = np.clip(texw / (3 * o["eps"] * math.sqrt(2 * (k - 2) ** 2)), 0, 1)
    conf = np.where(act, sharp * tex, 0.0)
    silconf = np.clip(silc.max(-1) / max(o["sil"], 1e-6), 0, 1) * (silc.max(-1) > 0)
    conf = np.maximum(conf, silconf)
    conf = np.where(conf > o["conf0"], conf, 0.0)
    # 平滑（DEM 補洞）
    dfin = smooth(draw, conf, o["mu"], o["nu"])
    log("  全部 %.1f s；有效格 %d，信心>0 %d（%.0f%%）" % (time.time() - t0, act.sum(), (conf > 0).sum(), 100 * (conf > 0).sum() / max(act.sum(), 1)))
    return dict(g=g, R0=R0, R0f=R0f, valid=valid0, act=act, D=D, data=data, silc=silc, S=S, draw=draw, conf=conf, dfin=dfin,
                Wv=Wv, nvis=nvis, dbg=dbg, imgs=imgs, sdfs=sdfs, C=C, wta=D[np.argmin(data + prior[None, None, :], -1)])


def sgm(vol, P1, P2, mask):
    """半全域匹配：4 方向（左右上下）動態規劃；mask 外的格當平的代價"""
    v = np.where(mask[..., None], vol, np.float32(0)).astype(np.float32)
    tot = np.zeros_like(v)
    for axis, rev in ((1, False), (1, True), (0, False), (0, True)):
        a = np.moveaxis(v, axis, 0)
        if rev: a = a[::-1]
        L = np.empty_like(a); L[0] = a[0]
        for i in range(1, a.shape[0]):
            p = L[i - 1]; mn = p.min(-1, keepdims=True)
            sh_m = np.concatenate([p[..., :1] + 1e9, p[..., :-1]], -1); sh_p = np.concatenate([p[..., 1:], p[..., -1:] + 1e9], -1)
            L[i] = a[i] + np.minimum(np.minimum(p, np.minimum(sh_m, sh_p) + P1), mn + P2) - mn
        if rev: L = L[::-1]
        tot += np.moveaxis(L, 0, axis)
    return tot


def smooth(d, w, mu, nu):
    """min Σ w(Δ−d)² + μ|∇Δ|² + ν Δ²（信心加權膜，沒信心的地方慢慢回到趨勢面）"""
    from scipy import sparse
    from scipy.sparse.linalg import spsolve
    H, W = d.shape; n = H * W
    idx = np.arange(n).reshape(H, W)
    rows, cols, vals = [], [], []
    for (a, b) in ((idx[:, :-1], idx[:, 1:]), (idx[:-1, :], idx[1:, :])):
        a = a.ravel(); b = b.ravel()
        rows += [a, b, a, b]; cols += [a, b, b, a]; vals += [np.full(len(a), mu)] * 2 + [np.full(len(a), -mu)] * 2
    Lp = sparse.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n))
    wv = w.ravel()
    A = Lp + sparse.diags(wv + nu)
    x = spsolve(A.tocsc(), wv * np.where(np.isfinite(d.ravel()), d.ravel(), 0))
    return x.reshape(H, W)


def deform(Vm, res, taper=8.0, thlim=999.0):
    """Δ 場 → 模型頂點沿半徑移動（柵格邊緣 taper 度內漸變到 0）"""
    from scipy.interpolate import RegularGridInterpolator
    g = res["g"]
    th, ph, r = to_sph(Vm, g.C)
    f = RegularGridInterpolator((g.ph, g.th), res["dfin"], bounds_error=False, fill_value=0.0)
    d = f(np.stack([ph, th], 1))
    w = np.clip(np.minimum.reduce([th - g.th[0], g.th[-1] - th, ph - g.ph[0], g.ph[-1] - ph]) / taper, 0, 1)
    w *= np.clip((thlim - np.abs(th)) / 10.0, 0, 1)          # 耳朵一帶（半徑線會穿過耳殼，一條線多個面）不動
    u = (Vm - g.C) / np.maximum(r[:, None], 1e-9)
    return Vm + (d * w)[:, None] * u


def truth_radial(case, g):
    Va, H = M.head_aligned(case["h"], case["sim"])
    return radial_raster(Va, H["T"], g)


# ---------------------------------------------------------------------------------------------
# 指令
# ---------------------------------------------------------------------------------------------
def run_gt(h, o, save_dbg=False):
    case = M.gt_case(h)
    H0 = G.load_head("m00")
    Vm, Tm = H0["V"], H0["T"]
    pup = np.array(case["mp"]["points"]["pupil_R"]["xyz"]) * 0 + [0, case["mp"]["meta"]["pupil_y"], case["mp"]["meta"]["pupil_z"]]
    dbgc = None
    if o.get("truecam", 0) == 1: case["cams"] = case["cams_true"]
    if o.get("truthmodel", 0) == 1:          # 診斷：拿真值頭（算圖座標）當趨勢面＋真相機 → 最佳 Δ 應該全是 0
        case["cams"] = case["cams_true"]; HT = G.load_head(h); Vm = HT["V"]; Tm = HT["T"]
        case["sim"] = (1.0, np.eye(3), np.zeros(3))
    res = vll(case, Vm, Tm, pup, o, debug_cells=dbgc)
    Vr = deform(Vm, res, thlim=o["thlim"])
    ev = M.evaluate(Vr, Tm, case, "vll")
    # 也量「不平滑的 WTA」與「SGM 不平滑」版當對照
    Rt = truth_radial(case, res["g"])
    roi = res["act"] & np.isfinite(Rt) & np.isfinite(res["R0"])
    err_m = (res["R0"] - Rt)[roi]; err_v = (res["R0"] + res["dfin"] - Rt)[roi]
    ev["dem_model_med"] = float(np.median(np.abs(err_m))); ev["dem_vll_med"] = float(np.median(np.abs(err_v)))
    ev["dem_conf_frac"] = float((res["conf"] > 0).sum() / max(res["act"].sum(), 1))
    tr = (Rt - res["R0"])
    for nm, A in (("wta", res["wta"]), ("sgm", res["draw"]), ("fin", res["dfin"])):
        for lab, msk in (("信心格", roi & (res["conf"] > 0)), ("全部", roi)):
            e = np.abs(A - tr)[msk]; e0 = np.abs(tr)[msk]
            if len(e): print("    %s %s：|誤差| 中 %.2f P90 %.2f（模型 %.2f／%.2f）n=%d  有號中位 %+.2f  ≤1mm %.0f%%" % (nm, lab, np.median(e), np.quantile(e, .9), np.median(e0), np.quantile(e0, .9), len(e), np.median((A - tr)[msk]), 100 * np.mean(e <= 1)))
    if o.get("truthmodel", 0) == 1:
        cm = roi & (res["conf"] > 0)
        hh, _ = np.histogram(res["wta"][cm], bins=np.arange(-14.25, 14.3, 1.0)); print("    wta 直方圖", hh.tolist())
        for v in F.VIEWS: print("    可見權重>0.05 %s：%d" % (v, (res["Wv"][v] > 0.05).sum()))
    if save_dbg:
        os.makedirs(os.path.join(OUTV, "dbg"), exist_ok=True)
        np.savez_compressed(os.path.join(OUTV, "dbg", h + ".npz"), R0=res["R0"], Rt=Rt, draw=res["draw"], dfin=res["dfin"], conf=res["conf"],
                            wta=res["wta"], data=res["data"].astype(np.float16), silc=res["silc"].astype(np.float16), act=res["act"],
                            th=res["g"].th, ph=res["g"].ph, C=res["g"].C, D=res["D"], nvis=res["nvis"])
        M.save_mesh(os.path.join(OUTV, "dbg", h + "_mesh.npz"), Vr, Tm)
    return ev


def cmd_gt(args):
    st = args.get("set", "tune"); run = args.get("run", "r01"); o = opts_parse(args.get("opts", ""))
    heads = {"tune": M.HEADS_TUNE, "test": M.HEADS_TEST, "all": M.HEADS_TUNE + M.HEADS_TEST}[st]
    if args.get("heads"): heads = args["heads"].split(",")
    rows = []
    for h in heads:
        t = time.time()
        ev = run_gt(h, o, save_dbg=args.get("dbg") == "1")
        rows.append(ev)
        print("%s  固定 %.2f/%.2f 中線 %.2f 面 %.2f/%.2f  (模型 %.2f/%.2f %.2f 面 %.2f/%.2f)  DEM %.2f→%.2f 信心格 %.0f%%  %.0fs" % (
            h, ev["fixed_med"], ev["fixed_p90"], ev["mid_rms"], ev["surf_med"], ev["surf_p90"], ev["model_fixed_med"], ev["model_fixed_p90"],
            ev["model_mid_rms"], ev["model_surf_med"], ev["model_surf_p90"], ev["dem_model_med"], ev["dem_vll_med"], 100 * ev["dem_conf_frac"], time.time() - t), flush=True)
    s = M.summarize(rows)
    s["dem_model_med"] = round(float(np.mean([r["dem_model_med"] for r in rows])), 2)
    s["dem_vll_med"] = round(float(np.mean([r["dem_vll_med"] for r in rows])), 2)
    line = M.fmt_row("%s/%s" % (run, st), s)
    print(line)
    os.makedirs(OUTV, exist_ok=True)
    M.jsave(dict(run=run, set=st, opts=o, summary=s, rows=rows), os.path.join(OUTV, "gt_%s_%s.json" % (run, st)))
    with open(os.path.join(OUTV, "gt_rounds.txt"), "a", encoding="utf-8") as f:
        f.write("%s  opts=%s  DEM %.2f→%.2f\n" % (line, args.get("opts", ""), s["dem_model_med"], s["dem_vll_med"]))


def hero_model():
    Mg = M.read_glb(os.path.join(M.HERO, "01-hero.glb"))
    V, T = Mg["base"]; V = M.gl_to_model(V)
    Ve, Te = Mg["low-poly"]; Ve = M.gl_to_model(Ve)
    keep = V[:, 2] > 1597.5 - 260
    tk = keep[T].all(1); T = T[tk]
    used = np.unique(T); remap = -np.ones(len(V), int); remap[used] = np.arange(len(used))
    V = V[used]; T = remap[T]
    TP = np.array(["face"] * len(T) + ["eyeL"] * len(Te))
    return np.vstack([V, Ve]), np.vstack([T, Te + len(V)]), TP, len(T)


def cmd_hero(args):
    o = opts_parse(args.get("opts", ""))
    case = M.hero_case()
    Vm, Tm, TP, nskin = hero_model()
    pup = np.array([0.0, case["mp"]["meta"]["pupil_y"], case["mp"]["meta"]["pupil_z"]])
    res = vll(case, Vm, Tm, pup, o)
    Vr = deform(Vm, res, thlim=o["thlim"])
    od = os.path.join(OUTV, "hero"); os.makedirs(od, exist_ok=True)
    M.save_mesh(os.path.join(od, "hero_vll.npz"), Vr, Tm, TP)
    M.save_mesh(os.path.join(od, "hero_model.npz"), Vm, Tm, TP)
    np.savez_compressed(os.path.join(od, "hero_dem.npz"), R0=res["R0"], draw=res["draw"], dfin=res["dfin"], conf=res["conf"], wta=res["wta"],
                        act=res["act"], th=res["g"].th, ph=res["g"].ph, C=res["g"].C, D=res["D"], data=res["data"].astype(np.float16), nvis=res["nvis"])
    a = res["act"]; d = res["dfin"][a]; c = res["conf"][a] > 0
    st = dict(opts=o, cells=int(a.sum()), conf_frac=float(c.mean()), d_abs_med=float(np.median(np.abs(d))), d_p90=float(np.quantile(np.abs(d), .9)),
              d_conf_med=float(np.median(np.abs(res["draw"][a][c]))) if c.any() else None,
              vert_move_med=float(np.median(np.linalg.norm(Vr - Vm, axis=1)[:nskin])), vert_move_max=float(np.linalg.norm(Vr - Vm, axis=1).max()))
    # 中線剖面變化（θ=0）
    j0 = int(np.argmin(np.abs(res["g"].th)))
    st["mid_profile"] = [[round(float(p), 1), round(float(res["dfin"][i, j0]), 2), round(float(res["conf"][i, j0]), 2)] for i, p in enumerate(res["g"].ph) if res["act"][i, j0]][::5]
    M.jsave(st, os.path.join(od, "hero_stats.json"))
    print(json.dumps({k: v for k, v in st.items() if k != "mid_profile"}, ensure_ascii=False))


# ---------------------------------------------------------------------------------------------
# 過程示意圖
# ---------------------------------------------------------------------------------------------
def _font(n):
    from PIL import ImageFont
    for f in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", r"C:\Windows\Fonts\msjh.ttc"):
        if os.path.exists(f): return ImageFont.truetype(f, n)
    return ImageFont.load_default()


def _div(A, lim, mask=None):
    """有號值 → 藍白紅（|A|≥lim 飽和）；mask 外灰"""
    t = np.clip(np.nan_to_num(A) / lim, -1, 1)
    im = np.zeros(t.shape + (3,))
    im[..., 0] = np.where(t > 0, 230 - 10 * t, 230 - 190 * (-t)); im[..., 2] = np.where(t < 0, 230 - 10 * (-t), 230 - 190 * t)
    im[..., 1] = 230 - 170 * np.abs(t)
    if mask is not None: im[~mask] = (205, 205, 205)
    return im.astype(np.uint8)


def _seq(A, lo, hi, mask=None):
    t = np.clip((np.nan_to_num(A) - lo) / max(hi - lo, 1e-9), 0, 1)
    im = np.stack([255 - 200 * t, 250 - 120 * t, 210 - 160 * t * (1 - t) * 2 - 60 * t], -1)
    if mask is not None: im[~mask] = (205, 205, 205)
    return np.clip(im, 0, 255).astype(np.uint8)


def _mapimg(arr, W, H):
    from PIL import Image
    return Image.fromarray(np.ascontiguousarray(arr[::-1, ::-1])).resize((W, H), Image.NEAREST)        # φ 大的在上；θ 左右翻成跟正面照片一樣（畫面左＝角色右臉）


def cmd_figs(args):
    from PIL import Image, ImageDraw
    o = opts_parse(args.get("opts", ""))
    out = args.get("out", os.path.join(OUTV, "vll_proc.jpg"))
    case = M.hero_case()
    Vm, Tm, TP, nskin = hero_model()
    pup = np.array([0.0, case["mp"]["meta"]["pupil_y"], case["mp"]["meta"]["pupil_z"]])
    res = vll(case, Vm, Tm, pup, o)
    g = res["g"]; C = g.C
    # 示範格：右外眼角附近
    X0 = np.array(case["mp"]["points"]["eye_out_R"]["xyz"])
    th0, ph0, _ = to_sph(X0[None], C)
    i0 = int(np.argmin(np.abs(g.ph - ph0[0]))); j0 = int(np.argmin(np.abs(g.th - th0[0])))
    # 鄰近 3 格內挑信心最高的
    best = (-1, i0, j0)
    for di in range(-3, 4):
        for dj in range(-3, 4):
            c = res["conf"][i0 + di, j0 + dj]
            if c > best[0]: best = (c, i0 + di, j0 + dj)
    _, i0, j0 = best
    D = res["D"]; r0 = res["R0f"][i0, j0]; dr = g.dir[i0, j0]
    P0 = C + res["R0f"][..., None] * g.dir; N0 = surf_normals(P0); N0 *= np.sign((N0 * g.dir).sum(-1, keepdims=True) + 1e-9)
    n0 = N0[i0, j0]; e1 = np.cross([0, 0, 1.0], n0); e1 /= np.linalg.norm(e1); e2 = np.cross(n0, e1)
    Wd = 1500; f30, f22, f17 = _font(30), _font(21), _font(16)
    rows = []
    # ── 第 1 排：四張照片＋球面柵格＋這一格的「垂直線」（半徑線）投影
    tw = Wd // 4; th_ = int(tw * 1.0)
    R1 = Image.new("RGB", (Wd, th_ + 64), (250, 250, 248)); d1 = ImageDraw.Draw(R1)
    d1.text((14, 8), "① 頭＝地球：球面柵格（經度×緯度→半徑）。每一格沿「半徑線」試不同深度（藍＝往內 14 mm … 紅＝往外 14 mm），投影到 4 張照片", font=f22, fill=(20, 20, 20))
    vlab = dict(front="正面", q34L="3/4 左", q34R="3/4 右", side="側面")
    for k, v in enumerate(F.VIEWS):
        cam = case["cams"][v]
        img = Image.fromarray(np.clip(case["imgs"][v], 0, 255).astype(np.uint8))
        cuv = F.project(cam, (C + (r0) * dr)[None])[0]
        half = 260
        box = (int(cuv[0] - half), int(cuv[1] - half * 0.9), int(cuv[0] + half), int(cuv[1] + half * 1.1))
        crop = img.crop(box).resize((tw - 8, th_ - 8), Image.LANCZOS)
        sc = (tw - 8) / (box[2] - box[0])
        dd = ImageDraw.Draw(crop)
        # 柵格線（每 10°）
        for tv in np.arange(-90, 91, 10):
            jj = int(np.argmin(np.abs(g.th - tv)))
            pts = P0[:, jj][res["valid"][:, jj] & (res["Wv"][v][:, jj] > 0.05)]
            if len(pts) > 1:
                uv = (F.project(cam, pts) - box[:2]) * sc
                dd.line([tuple(p) for p in uv], fill=(255, 255, 255), width=1)
        for pv in np.arange(-60, 61, 10):
            ii = int(np.argmin(np.abs(g.ph - pv)))
            pts = P0[ii][res["valid"][ii] & (res["Wv"][v][ii] > 0.05)]
            if len(pts) > 1:
                uv = (F.project(cam, pts) - box[:2]) * sc
                dd.line([tuple(p) for p in uv], fill=(255, 255, 255), width=1)
        for q, dv in enumerate(D):
            t = q / (len(D) - 1)
            uv = (F.project(cam, (C + (r0 + dv) * dr)[None])[0] - box[:2]) * sc
            col = (int(255 * t), 40, int(255 * (1 - t)))
            dd.ellipse([uv[0] - 2.5, uv[1] - 2.5, uv[0] + 2.5, uv[1] + 2.5], fill=col)
        R1.paste(crop, (k * tw + 4, 52))
        d1.text((k * tw + 12, 56), vlab[v] + ("（看得到）" if res["Wv"][v][i0, j0] > 0.05 else "（看不到，不投票）"), font=f17, fill=(255, 255, 0))
    rows.append(R1)
    # ── 第 2 排：物方小格（在臉皮切平面上取樣）在 3 個深度時，4 張照片取到的「邊緣強度」＋代價曲線
    R2 = Image.new("RGB", (Wd, 330), (250, 250, 248)); d2 = ImageDraw.Draw(R2)
    d2.text((14, 6), "② 在臉皮的切平面放一塊小方格，投影到每張照片取「邊緣強度」（不比顏色）。深度對了，4 張的邊緣會疊在一起", font=f22, fill=(20, 20, 20))
    kb = int(np.argmin(res["data"][i0, j0]))
    picks = [("往內 −6 mm", int(np.argmin(np.abs(D - (D[kb] - 6))))), ("最一致 %+.1f mm" % D[kb], kb), ("往外 +6 mm", int(np.argmin(np.abs(D - (D[kb] + 6)))))]
    a = (np.arange(41) - 20) * 0.25
    AA, BB = np.meshgrid(a, -a)
    pw = 72
    for c_, (lab, q) in enumerate(picks):
        x0 = 14 + c_ * (4 * (pw + 6) + 30)
        d2.text((x0, 42), lab, font=f17, fill=(20, 20, 20))
        for k, v in enumerate(F.VIEWS):
            cam = case["cams"][v]
            X = C + (r0 + D[q]) * dr + AA[..., None] * e1 + BB[..., None] * e2
            uv = F.project(cam, X.reshape(-1, 3)).reshape(41, 41, 2)
            S = sample(res["imgs"][v], uv)
            gy_, gx_ = np.gradient(np.nan_to_num(S))
            mg = np.sqrt(gx_ ** 2 + gy_ ** 2)
            mg = np.clip(mg / max(np.quantile(mg, 0.98), 1e-6), 0, 1)
            im = Image.fromarray((255 - 230 * mg).astype(np.uint8)).resize((pw, pw), Image.BILINEAR).convert("RGB")
            if res["Wv"][v][i0, j0] <= 0.05:
                im = Image.new("RGB", (pw, pw), (215, 215, 215))
            R2.paste(im, (x0 + k * (pw + 6), 70))
            d2.text((x0 + k * (pw + 6), 70 + pw + 2), vlab[v], font=f17, fill=(90, 90, 90))
    # 代價曲線
    gx0, gy0, gw, gh = 1010, 52, 460, 240
    d2.rectangle([gx0, gy0, gx0 + gw, gy0 + gh], outline=(120, 120, 120))
    cdat = res["data"][i0, j0]; cs = res["S"][i0, j0]
    def curve(cv, col, wdt):
        lo, hi = float(np.min(cv)), float(np.max(cv))
        pts = [(gx0 + gw * q / (len(D) - 1), gy0 + gh - 10 - (gh - 20) * (cv[q] - lo) / max(hi - lo, 1e-9)) for q in range(len(D))]
        d2.line(pts, fill=col, width=wdt)
    curve(cdat, (60, 60, 200), 2); curve(cs, (200, 60, 40), 2)
    xb = gx0 + gw * kb / (len(D) - 1); d2.line([xb, gy0, xb, gy0 + gh], fill=(60, 60, 200), width=1)
    d2.text((gx0 + 4, gy0 + gh + 4), "−14 mm      ← 試的深度（沿半徑）→      +14 mm", font=f17, fill=(60, 60, 60))
    d2.text((gx0 + 6, gy0 + 4), "藍：這一格的不一致度（越低越好）", font=f17, fill=(60, 60, 200))
    d2.text((gx0 + 6, gy0 + 24), "紅：加上鄰格（SGM 聚合）之後", font=f17, fill=(200, 60, 40))
    rows.append(R2)
    # ── 第 3 排：主角的 DEM 處理
    R3 = Image.new("RGB", (Wd, 400), (250, 250, 248)); d3 = ImageDraw.Draw(R3)
    d3.text((14, 6), "③ 主角：每格挑最一致的深度 → 鄰格一起考慮（SGM）→ 信心 → 信心加權平滑（像 DEM 補洞）。藍＝比模型往內、紅＝往外（±6 mm）", font=f22, fill=(20, 20, 20))
    act = res["act"]
    sel = (g.th >= -95) & (g.th <= 95)
    mw, mh = 360, 300
    panels = [("單格最佳（雜訊多）", _div(res["wta"], 6, act)), ("SGM 聚合後", _div(res["draw"], 6, act)),
              ("信心（深＝可信）", _seq(res["conf"], 0, 1, act)), ("平滑後＝最後結果", _div(res["dfin"], 6, act))]
    for k, (lab, arr) in enumerate(panels):
        R3.paste(_mapimg(arr[:, sel], mw, mh), (14 + k * (mw + 12), 70))
        d3.text((14 + k * (mw + 12), 42), lab, font=f17, fill=(20, 20, 20))
    d3.text((14, 374), "橫軸＝經度（跟正面照片同方向：畫面左＝角色右臉 95°、中＝鼻子 0°、畫面右＝角色左臉）；縱軸＝緯度（上＝額頭、下＝下巴）；灰＝沒有兩張以上照片看得到", font=f17, fill=(80, 80, 80))
    rows.append(R3)
    # ── 第 4 排：標準答案 t01
    dp = os.path.join(OUTV, "dbg", "t01.npz")
    if os.path.exists(dp):
        Z = np.load(dp)
        R4 = Image.new("RGB", (Wd, 420), (250, 250, 248)); d4 = ImageDraw.Draw(R4)
        js = json.load(open(os.path.join(OUTV, "gt_final_test.json"), encoding="utf-8"))["summary"] if os.path.exists(os.path.join(OUTV, "gt_final_test.json")) else None
        d4.text((14, 6), "④ 標準答案驗證（ICT 頭 t01，用算圖當照片）：誤差圖越白越好（±6 mm）", font=f22, fill=(20, 20, 20))
        tr = Z["Rt"] - Z["R0"]; ac = Z["act"] & np.isfinite(tr)
        s2 = (Z["th"] >= -95) & (Z["th"] <= 95)
        pn = [("真的差（真值−模型）", _div(tr, 6, ac)), ("VLL 量到的 Δ", _div(Z["dfin"], 6, ac)),
              ("直接用模型的誤差", _div(-tr, 6, ac)), ("VLL 的誤差", _div(Z["dfin"] - tr, 6, ac))]
        for k, (lab, arr) in enumerate(pn):
            R4.paste(_mapimg(arr[:, s2], mw, mh), (14 + k * (mw + 12), 70))
            d4.text((14 + k * (mw + 12), 42), lab, font=f17, fill=(20, 20, 20))
        if js:
            d4.text((14, 380), "驗收組 v01～v04：固定點 %.2f／P90 %.2f mm（模型 %.2f／%.2f）；中線 RMS %.2f（模型 %.2f）；正面深度 中位 %.2f／P90 %.2f（模型 %.2f／%.2f）" % (
                js["fixed_med"], js["fixed_p90"], js["model_fixed_med"], js["model_fixed_p90"], js["mid_rms"], js["model_mid_rms"],
                js["surf_med"], js["surf_p90"], js["model_surf_med"], js["model_surf_p90"]), font=f17, fill=(20, 20, 20))
        rows.append(R4)
    Ht = sum(r.height for r in rows) + 60
    Wimg = Image.new("RGB", (Wd, Ht), (250, 250, 248)); dw = ImageDraw.Draw(Wimg)
    dw.text((14, 10), "方法 12　垂直線軌跡法（VLL 物方匹配）：航測 DEM 每格沿鉛垂線試高程 → 人臉每格沿半徑試深度", font=f30, fill=(10, 10, 10))
    y = 60
    for r in rows:
        Wimg.paste(r, (0, y)); y += r.height
    os.makedirs(os.path.dirname(out), exist_ok=True)
    Wimg.save(out, quality=85)
    print("存：", out, Wimg.size)


if __name__ == "__main__":
    cmd = sys.argv[1]
    a = {}
    it = iter(sys.argv[2:])
    for k in it:
        a[k.lstrip("-")] = next(it)
    {"gt": cmd_gt, "hero": cmd_hero, "figs": cmd_figs}[cmd](a)
