# 主角臉「更多建模方法」第 13 項：mirror-parallax「鏡像立體像對視差測高」
#   地理對應：立體像對（兩張重疊航照）視差測高：Δh ∝ Δp。DEM 修正的標準做法是「兩張影像都用目前的 DEM 正射校正，
#     剩下的殘餘視差＝高度誤差」（正射影像匹配 DEM 精化）。
#   人臉做法（完全不用學習模型，傳統 OpenCV StereoSGBM）：
#     1) 臉大致左右對稱（對稱面＝模型座標 x＝0）。一張 ±25° 照片：點 (x,z) 和鏡像點 (−x,z) 在同一張照片裡，
#        等於「同一張臉從 +25° 和 −25° 拍的一組立體像對」，而且紋理是同一張圖（AI 照片每張重畫也不影響）。
#     2) 正射校正：用目前的深度格 D（模板）把照片取樣到正面格 (x,z)：O1(x,z)＝照片[投影(x, D, z)]，
#        O2(x,z)＝照片[投影(−x, D(−x), z)]（鏡像點）。D 對的話 O1＝O2；D 錯 δ 毫米，O1、O2 沿 x 錯開 p≈2·tan25°·δ。
#     3) 局部對比正規化（去掉大片明暗）→ StereoSGBM 沿 x 掃描算殘餘視差 p（次像素 1/16 格）→ δ＝p／(每毫米視差)，
#        每毫米視差逐格用相機視線與目前坡度算（不是寫死 2tanθ）。
#     4) 不對稱處遮掉：正面照片的「自己 vs 鏡像」差異大（痣、瀏海、眉毛不對稱）＋SGBM 唯一性／左右檢查失敗＋任一點被擋或太斜。
#     5) q34L、q34R 兩張各算一次；對稱面偏 e 毫米時兩張的偏差正負相反 → 平均就抵消（也順便估出 e）。
#     6) 有效格做中位數去雜點＋正規化高斯補洞＋邊緣淡出 → 加到 D，重新正射校正再匹配（迭代 3 輪，像 DEM 逐次精化）。
#     7) δ 沿 Y 加到模板網格正面頂點 → 跟標準答案比（face_more_gt.evaluate）。
#
# 用法（DGX ~/projects/face-more，compose 服務 fm；外面包 ~/projects/facemethods_run.sh）：
#   docker compose run --rm -T fm python -X utf8 /fm/src/face_more_mirror-parallax.py gt [--heads t01,..] [--tex 0|1] [--tag x] [其他參數]
#   ... sweep / hero / fig
import os, sys, json, math, time, zlib
import numpy as np
from scipy import ndimage as ndi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M      # noqa: E402
F, G = M.F, M.G

KEY = "mirror-parallax"
OUT = os.path.join(M.FM, "out", KEY)
DEF = dict(step=0.25, views="q34L,q34R", iters=4, nd=96, block=7, p1=8, p2=64, uniq=5, lcn=3.0, sm=1.0,
           medk=9, fill=4.0, damp=1.0, clip=8.0, edge=6.0, lim=10.0, asym=0.0, symfix=1, minface=0.2, tex=0, xmax=55.0, pyr="4,2,1,1", gcp=1)


# ---------------------------------------------------------------------------------------------
# 正面格（模型座標 x,z；值＝最前面的 Y）
# ---------------------------------------------------------------------------------------------
class Grid:
    def __init__(self, dm, step, xmax, zlo, zhi):
        self.h = step
        n = int(round(xmax / step))
        self.xs = np.arange(-n, n + 1) * step                      # 對稱：xs[::-1] == -xs
        self.zs = np.arange(zlo, zhi + 1e-9, step)
        self.X, self.Z = np.meshgrid(self.xs, self.zs)
        self.shape = self.X.shape
        self.D0 = np.asarray(dm.at(self.X, self.Z), float)


def mirror(A):
    return A[:, ::-1]


def bilin(img, u, v):
    H, W = img.shape[:2]
    u = np.clip(u - 0.5, 0, W - 1.001); v = np.clip(v - 0.5, 0, H - 1.001)
    u0 = np.floor(u).astype(int); v0 = np.floor(v).astype(int); a = u - u0; b = v - v0
    return ((1 - a) * (1 - b) * img[v0, u0] + a * (1 - b) * img[v0, u0 + 1] + (1 - a) * b * img[v0 + 1, u0] + a * b * img[v0 + 1, u0 + 1])


def gray(img):
    return 0.299 * img[..., 0] + 0.587 * img[..., 1] + 0.114 * img[..., 2]


def roi_of(g, mp, hero=False):
    P = {k: np.array(v["xyz"], float) for k, v in mp["points"].items()}
    zp = float(np.mean([P[k][2] for k in ("eye_in_R", "eye_in_L", "eye_out_R", "eye_out_L")]))
    zme = P["pg"][2] - 8 if "pg" in P else zp - 125
    top = zp + (30 if hero else 45)              # 主角：額頭上半有瀏海 → 只做到眉上
    roi = np.isfinite(g.D0) & (np.abs(g.X) < 52) & (g.Z > zme) & (g.Z < top)
    roi &= mirror(roi)
    return roi, zp


# ---------------------------------------------------------------------------------------------
# 正射校正＋可見性
# ---------------------------------------------------------------------------------------------
def visible(g, D, cam, ok, minface):
    """z-buffer（1.5 px 一格）＋面向相機"""
    P3 = np.stack([g.X, D, g.Z], -1)
    vis = np.zeros(g.shape, bool)
    uv = np.full(g.shape + (2,), np.nan)
    m = ok & np.isfinite(D)
    X = P3[m]
    uvm = F.project(cam, X); uv[m] = uvm
    dep = (X - F.C0) @ cam["R"][2]                 # 相機座標第三軸（符號：看下面）
    # 第三軸方向：臉朝前 (+Y) 的點應該離相機比較近 → 選讓鼻尖較近的符號
    r3 = cam["R"][2]
    near = -dep * (1 if r3[1] < 0 else -1)         # 越大越近
    bu = np.floor(uvm / 1.5).astype(np.int64)
    key = bu[:, 0] * 1000003 + bu[:, 1]
    order = np.lexsort((-near, key))
    ks = key[order]; nr = near[order]
    first = np.r_[True, ks[1:] != ks[:-1]]
    best = np.maximum.accumulate(np.where(first, np.arange(len(ks)), 0))
    vk = np.zeros(len(ks), bool)
    vk[order] = nr >= nr[best] - 1.0
    vis[m] = vk
    # 面向
    Dz, Dx = np.gradient(np.where(np.isfinite(D), D, np.nan), g.h)
    n = np.stack([-Dx, np.ones_like(Dx), -Dz], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True)
    vd = -r3 if r3[1] < 0 else r3                  # 從臉指向相機
    facing = (n @ vd)
    vis &= np.nan_to_num(facing) > minface
    return vis, uv, facing


def ortho(g, D, cam, img_g, roi, minface):
    vis, uv, fac = visible(g, D, cam, roi, minface)
    O = np.full(g.shape, np.nan)
    ok = roi & np.isfinite(uv[..., 0])
    O[ok] = bilin(img_g, uv[ok][:, 0], uv[ok][:, 1])
    return O, vis, fac


def lcn(O, m, sig):
    """局部對比正規化（遮罩內）：(O − 局部平均)／局部標準差 → 去掉大片明暗，留紋理與細起伏"""
    w = ndi.gaussian_filter(m.astype(float), sig) + 1e-6
    mu = ndi.gaussian_filter(np.where(m, O, 0), sig) / w
    var = ndi.gaussian_filter(np.where(m, (O - mu) ** 2, 0), sig) / w
    return np.where(m, (O - mu) / np.sqrt(var + 1e-4), 0)


def to8(A, m):
    v = np.clip(A, -3, 3)
    return np.where(m, (v + 3) / 6 * 254 + 1, 0).astype(np.uint8)


def per_mm(g, D, cam):
    """每毫米深度誤差造成的 x 方向殘餘視差（格數）。見檔頭：p ＝ r3x·(1/(r3y − r3x·gx − r3z·gz) + 1/(r3y + r3x·gx − r3z·gz))·δ"""
    r = cam["R"][2]
    Dz, Dx = np.gradient(D, g.h)
    d1 = r[1] - r[0] * Dx - r[2] * Dz
    d2 = r[1] + r[0] * Dx - r[2] * Dz
    with np.errstate(all="ignore"):
        k = r[0] * (1 / d1 + 1 / d2) / g.h
    bad = (np.abs(d1) < 0.25 * abs(r[1])) | (np.abs(d2) < 0.25 * abs(r[1])) | ~np.isfinite(k)
    return np.where(bad, np.nan, k)


def sgbm(A8, B8, o, f=1):
    """f＞1：先縮小 f 倍做（粗到細，像 DEM 金字塔匹配），視差再乘回 f"""
    import cv2
    if f > 1:
        H, W = A8.shape
        a = cv2.resize(A8, (W // f, H // f), interpolation=cv2.INTER_AREA); b = cv2.resize(B8, (W // f, H // f), interpolation=cv2.INTER_AREA)
        d = sgbm(a, b, o, 1)
        d = cv2.resize(np.nan_to_num(d, nan=-1e4).astype(np.float32), (W, H), interpolation=cv2.INTER_NEAREST)
        return np.where(d > -1e3, d * f, np.nan)
    nd = int(o["nd"]) // 16 * 16
    mind = -nd // 2
    bs = int(o["block"])
    S = cv2.StereoSGBM_create(minDisparity=mind, numDisparities=nd, blockSize=bs, P1=int(o["p1"]) * bs * bs, P2=int(o["p2"]) * bs * bs,
                              disp12MaxDiff=2, uniquenessRatio=int(o["uniq"]), speckleWindowSize=60, speckleRange=2,
                              preFilterCap=31, mode=cv2.STEREO_SGBM_MODE_HH)
    pad = nd                                                   # 左右補邊，免得 SGBM 左側 nd 寬度無效
    A = cv2.copyMakeBorder(A8, 0, 0, pad, pad, cv2.BORDER_CONSTANT, value=0)
    B = cv2.copyMakeBorder(B8, 0, 0, pad, pad, cv2.BORDER_CONSTANT, value=0)
    d = S.compute(A, B).astype(np.float32)[:, pad:-pad] / 16.0
    valid = d > mind - 0.5
    return np.where(valid, d, np.nan)


def asym_mask(g, D, cam_f, img_f, roi, o):
    """正面照片：自己 vs 鏡像（正面幾乎沒有視差）→ 差異大＝不對稱紋理（痣、瀏海）"""
    O, vis, _ = ortho(g, D, cam_f, img_f, roi, 0.2)
    m = roi & vis & mirror(vis) & np.isfinite(O)
    L = lcn(np.nan_to_num(O), m, float(o["lcn"]) / g.h)
    d = np.abs(L - mirror(L))
    d = ndi.gaussian_filter(np.where(m, d, 0), 0.6 / g.h)
    return m & (d > float(o["asym"])), d


# ---------------------------------------------------------------------------------------------
# 控制點（地面控制點 GCP）：照片標點（眼角、嘴角、鼻翼、唇峰）用各張相機前方交會出 3D
# ---------------------------------------------------------------------------------------------
GCP_NAMES = ["eye_out_R", "eye_in_R", "eye_in_L", "eye_out_L", "mouth_R", "mouth_L", "lip_peak_R", "lip_peak_L", "ala_R", "ala_L"]


def gcp_points(lab, cams):
    obs = F.load_obs(lab, types=("fixed",))
    out = {}
    for n in GCP_NAMES:
        A, b = [], []
        for (v, nn, u, vv, su, sv) in obs:
            if nn != n or v not in cams: continue
            c = cams[v]; R = np.asarray(c["R"]); sc = c["s"]; t = np.asarray(c["t"])
            for k, (val, sg) in enumerate(((u, su), (vv, sv))):
                if sg >= 1e4: continue
                A.append(sc * R[k] / sg); b.append((val - t[k] + sc * R[k] @ F.C0) / sg)
        if len(A) >= 4:
            X = np.linalg.lstsq(np.array(A), np.array(b), rcond=None)[0]
            out[n] = X
    return out


# ---------------------------------------------------------------------------------------------
# 主解
# ---------------------------------------------------------------------------------------------
def nsmooth(E, m, sig):
    a = ndi.gaussian_filter(np.where(m, E, 0.0), sig); b = ndi.gaussian_filter(m.astype(float), sig)
    return np.where(b > 1e-3, a / np.maximum(b, 1e-3), 0.0), b


def solve(g, mp, imgs, cams, o, hero=False, keep=None, gcp=None):
    t0 = time.time()
    roi, zp = roi_of(g, mp, hero)
    views = [v for v in o["views"].split(",") if v]
    IG = {v: ndi.gaussian_filter(gray(imgs[v]), float(o["sm"])) if o["sm"] > 0 else gray(imgs[v]) for v in set(views) | {"front"}}
    D = np.where(roi, g.D0, np.nan)
    asym = np.zeros(g.shape, bool)
    if o["asym"] > 0:
        asym, _ = asym_mask(g, D, cams["front"], IG["front"], roi, o)
        asym = ndi.binary_dilation(asym | mirror(asym), iterations=max(int(1.0 / g.h), 1))
    hist = []; total = np.zeros(g.shape)
    pyr = [int(x) for x in str(o["pyr"]).split(",")]
    for it in range(int(o["iters"])):
        fct = pyr[min(it, len(pyr) - 1)]
        ests = {}
        for v in views:
            cam = cams[v]
            O, vis, fac = ortho(g, D, cam, IG[v], roi, float(o["minface"]))
            O1 = O; O2 = mirror(O)                         # O2(x)＝鏡像點 (−x) 的取樣（格對稱）
            m1 = vis & np.isfinite(O1); m2 = mirror(m1)
            m = m1 & m2 & ~asym
            sig = float(o["lcn"]) / g.h
            A8 = to8(lcn(np.nan_to_num(O1), m1, sig), m1); B8 = to8(lcn(np.nan_to_num(O2), m2, sig), m2)
            d = sgbm(A8, B8, o, fct)                            # A(x)＝B(x − d)
            k = per_mm(g, D, cam)                            # 自己算的 p（格/mm）：O1(x)＝O2(x + p)
            # 符號：A(x)=B(x−d) 且 O1(x)=O2(x+p) → p＝−d
            dl = -d / k
            ok = m & np.isfinite(dl) & (np.abs(dl) < float(o["lim"]))
            ests[v] = (np.where(ok, dl, np.nan), ok, np.abs(k))
            if keep is not None and it == 0 and v == views[0]:
                keep.update(dict(O1=O1, O2=O2, A8=A8, B8=B8, d=np.where(m, d, np.nan), dl1=ests[v][0], m1=m))
        # 兩張合併：同時有 → 平均（對稱面偏移抵消）；只有一張 → 用那張
        if len(ests) == 2 and int(o["symfix"]):
            (a, ma, ka), (b, mb, kb) = ests.values()
            both = ma & mb
            e_off = float(np.nanmedian((a - b)[both])) / 2 if both.any() else 0.0
            # 單張的地方先扣掉估出的偏差（a 偏 +e_off、b 偏 −e_off）
            a2 = a - e_off; b2 = b + e_off
            est = np.where(both, (a + b) / 2, np.where(ma, a2, b2))
            mk = ma | mb
        else:
            vs = list(ests.values()); e_off = 0.0
            est = np.nanmean(np.stack([x[0] for x in vs]), 0); mk = np.any(np.stack([x[1] for x in vs]), 0)
        # 對稱：δ(x) 和 δ(−x) 量的是同一對影像 → 取平均
        em = mirror(est); mm_ = mirror(mk)
        est = np.where(mk & mm_, (est + em) / 2, np.where(mk, est, em)); mk = mk | mm_
        # 去雜點（中位數）＋補洞（正規化高斯）＋邊緣淡出
        med = ndi.median_filter(np.where(mk, est, np.nan_to_num(est)), size=int(o["medk"]))
        out = mk & (np.abs(est - med) > 1.5)
        mk2 = mk & ~out
        sm, cov = nsmooth(np.where(mk2, est, 0), mk2, float(o["fill"]) / g.h)
        fade = np.clip(cov / 0.25, 0, 1) * np.clip(ndi.distance_transform_edt(roi) * g.h / float(o["edge"]), 0, 1)
        dd = np.clip(sm * fade * float(o["damp"]), -float(o["clip"]), float(o["clip"]))
        D = D + np.where(roi, dd, 0)
        total = total + np.where(roi, dd, 0)
        hist.append(dict(it=it, valid=round(float(mk2.sum() / max(roi.sum(), 1)), 3), step_rms=round(float(np.sqrt(np.nanmean(dd[roi] ** 2))), 3),
                         bias_mm=round(e_off, 3)))
        if keep is not None and it == 0:
            v0 = views[0]
            _, uv0 = visible(g, np.where(roi, g.D0, np.nan), cams[v0], roi, -1)[:2]
            uu = uv0[..., 0][roi]; vv = uv0[..., 1][roi]
            u0, u1, v0_, v1 = int(np.nanmin(uu)) - 20, int(np.nanmax(uu)) + 20, int(np.nanmin(vv)) - 20, int(np.nanmax(vv)) + 20
            ph = imgs[v0][max(v0_, 0):v1, max(u0, 0):u1]
            keep.update(dict(est0=est, mk0=mk2, view=views[0], photo=ph.astype(np.uint8)))
    total = np.clip(total, -float(o["clip"]), float(o["clip"]))
    # 控制點平差：相機 yaw 誤差會讓「視差→深度」差一個比例（基線／航高比），再加上整體平移 → 用控制點解 a＋b·(D−平均)
    adj = None
    if gcp and int(o["gcp"]):
        Df = np.where(roi, g.D0 + total, np.nan)
        P = np.array([x for x in gcp.values()])
        fx = (P[:, 0] - g.xs[0]) / g.h; fz = (P[:, 2] - g.zs[0]) / g.h
        ok = (fx >= 0) & (fx <= len(g.xs) - 1) & (fz >= 0) & (fz <= len(g.zs) - 1)
        Dv = np.full(len(P), np.nan); Dv[ok] = ndi.map_coordinates(np.nan_to_num(Df, nan=-1e9), [fz[ok], fx[ok]], order=1)
        ok &= Dv > -1e8
        if ok.sum() >= 4:
            Ym = float(np.nanmean(Df))
            r = P[ok, 1] - Dv[ok]; A = np.stack([np.ones(ok.sum()), Dv[ok] - Ym], 1)
            w = np.ones(len(r))
            for _ in range(6):
                cf = np.linalg.lstsq(A * w[:, None], r * w, rcond=None)[0]
                e = np.abs(r - A @ cf); w = np.where(e < 1.5, 1.0, np.sqrt(1.5 / np.maximum(e, 1e-6)))
            cf[1] = float(np.clip(cf[1], -0.3, 0.3))
            fade = np.clip(ndi.distance_transform_edt(roi) * g.h / float(o["edge"]), 0, 1)
            corr = (cf[0] + cf[1] * (np.nan_to_num(Df, nan=Ym) - Ym)) * fade
            total = total + np.where(roi, corr, 0)
            adj = dict(a=round(float(cf[0]), 3), b=round(float(cf[1]), 4), n=int(ok.sum()), resid_before=round(float(np.sqrt(np.mean(r ** 2))), 3),
                       resid_after=round(float(np.sqrt(np.mean((r - A @ cf) ** 2))), 3))
    info = dict(gcp=adj, hist=hist, sec=round(time.time() - t0, 1), asym_frac=round(float((asym & roi).sum() / max(roi.sum(), 1)), 3))
    if keep is not None:
        keep.update(dict(total=total, roi=roi, D0=g.D0, xs=g.xs, zs=g.zs, asym=asym))
    return total, info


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
# 有紋理的合成照片（標準答案算圖是灰黏土、沒紋理 → 另做一組「對稱皮膚紋理＋不對稱痣」來測方法本身）
#   軟體算圖：真值頭 → 每張相機（真相機，跟算圖一樣）→ 深度緩衝 → 3D 點 → 程序紋理（|x| 對稱的多尺度雜訊）×
#   Lambert（燈固定在世界、左前上，不對稱）＋ 12 顆只在右頰的痣（不對稱，測遮罩）。
# ---------------------------------------------------------------------------------------------
def _noise3(P, seed, scale):
    rng = np.random.default_rng(seed)
    k = rng.normal(size=(24, 3)) / scale; ph = rng.uniform(0, 2 * np.pi, 24)
    return np.sin(P @ k.T + ph).sum(1) / np.sqrt(12)


def tex_render(h, case):
    path = os.path.join(OUT, "texr", "%s.npz" % h)
    if os.path.exists(path):
        D = np.load(path); return {v: D[v] for v in F.VIEWS}
    # 紋理定義在「真值頭自己的座標」（真值頭以 x＝0 左右對稱），跟相機模式／對齊無關 → 理想相機和 7.6 px 相機用同一組照片
    Hh = G.load_head(h); Vt0 = Hh["V"]; T = Hh["T"]
    rng = np.random.default_rng(zlib.crc32(h.encode()))
    moles = Vt0[rng.choice(np.flatnonzero((Vt0[:, 0] < -20) & (Vt0[:, 0] > -50) & (np.abs(Vt0[:, 2] - 1560) < 30) & (Vt0[:, 1] > 80)), 12)]
    imgs = {}
    for v in F.VIEWS:
        cam = case["cams_true"][v]
        # 真相機（模型座標的真值頭要先回到真值座標？cams_true 是真值頭座標下的相機）→ 用真值頭原座標算
        Vt = Vt0
        uv = F.project(cam, Vt)
        dep = (Vt - F.C0) @ np.asarray(cam["R"])[2]
        Vc = np.stack([uv[:, 0], -dep, uv[:, 1]], 1)        # 「x＝u、y＝深（大＝近）、z＝v」→ 借 raster_depth
        class DMx: pass
        dmx = DMx(); dmx.xs = np.arange(0, 1408) + 0.5; dmx.zs = np.arange(0, 1408) + 0.5; dmx.Y = np.zeros((1408, 1408))
        # 只畫臉附近（加速）：裁三角形
        Y = F.raster_depth(Vc, T, dmx)
        m = np.isfinite(Y)
        uu, vv = np.meshgrid(dmx.xs, dmx.zs)
        R = np.asarray(cam["R"]); s = cam["s"]
        loc = np.stack([(uu - cam["t"][0]) / s, (vv - cam["t"][1]) / s, -Y], -1)
        Pt = loc @ R + F.C0                                  # 真值頭座標
        Pm = Pt[m]                                           # 真值頭座標（|x| 對稱）
        Ps = np.stack([np.abs(Pm[:, 0]), Pm[:, 1], Pm[:, 2]], 1)
        tx = 0.55 * _noise3(Ps, 1, 1.2) + 0.35 * _noise3(Ps, 2, 3.0) + 0.25 * _noise3(Ps, 3, 8.0)
        alb = 0.62 + 0.09 * np.tanh(tx)
        dmin = np.min(np.linalg.norm(Pm[:, None, :] - moles[None], axis=2), 1)
        alb = alb * np.where(dmin < 1.6, 0.35, 1.0)
        # 法線：深度圖梯度（相機座標）→ 世界
        Yf = np.where(m, Y, np.nan)
        gy, gx = np.gradient(Yf)
        nc = np.stack([-gx * s, -gy * s, np.ones_like(gx)], -1)   # 相機座標（u,v,朝相機）
        nc /= np.linalg.norm(nc, axis=-1, keepdims=True)
        nw = nc[..., 0:1] * R[0] + nc[..., 1:2] * R[1] - nc[..., 2:3] * R[2]
        Lw = np.array([0.45, 0.75, 0.48]); Lw /= np.linalg.norm(Lw)    # 世界固定燈：角色右前上（不對稱）
        sh = 0.25 + 0.75 * np.clip(np.nan_to_num(nw @ Lw), 0, 1)
        img = np.tile(G.BG[None, None, :], (1408, 1408, 1)).astype(float)
        col = np.array([1.0, 0.78, 0.66]) * 255
        I = (alb * sh[m])[:, None] * col[None]
        img[m] = I
        imgs[v] = img
    os.makedirs(os.path.dirname(path), exist_ok=True)
    np.savez_compressed(path, **{v: imgs[v].astype(np.float32) for v in F.VIEWS})
    return imgs


# ---------------------------------------------------------------------------------------------
# 標準答案
# ---------------------------------------------------------------------------------------------
_CASE = {}


def make_grid(dm, mp, o):
    P = {k: np.array(v["xyz"], float) for k, v in mp["points"].items()}
    zp = float(np.mean([P[k][2] for k in ("eye_in_R", "eye_in_L", "eye_out_R", "eye_out_L")]))
    return Grid(dm, float(o["step"]), float(o["xmax"]), P["pg"][2] - 14, zp + 50)


def run_gt(heads, o, verbose=True):
    rows = []
    Vm, Tm = M.model_mesh()
    for h in heads:
        if h not in _CASE: _CASE[h] = M.gt_case(h)
        case = _CASE[h]
        imgs = case["imgs"]
        if int(o["tex"]): imgs = tex_render(h, case)
        g = make_grid(case["dm"], case["mp"], o)
        dD, info = solve(g, case["mp"], imgs, case["cams"], o, gcp=gcp_points(case["lab"], case["cams"]))
        V2 = apply_mesh(Vm, Tm, g, dD)
        r = M.evaluate(V2, Tm, case, KEY)
        r["sec"] = info["sec"]; r["hist"] = info["hist"]; r["gcp"] = info["gcp"]
        rows.append(r)
        if verbose:
            print(M.fmt_row(h, M.summarize([r])), " %ss valid %s gcp %s" % (info["sec"], [x["valid"] for x in info["hist"]], info["gcp"]), flush=True)
    return rows, M.summarize(rows)


def parse(argv):
    a = {}; k = None
    for x in argv:
        if x.startswith("--"): k = x[2:]; a[k] = "1"
        elif k: a[k] = x; k = None
    return a


def opts_from(a):
    o = dict(DEF)
    for k in DEF:
        if k in a: o[k] = type(DEF[k])(a[k]) if not isinstance(DEF[k], str) else a[k]
    return o


def cmd_gt(a):
    o = opts_from(a)
    heads = a.get("heads", ",".join(M.HEADS_TUNE)).split(",")
    rows, s = run_gt(heads, o)
    print(M.fmt_row("平均", s))
    M.jsave(dict(opt=o, heads=heads, summary=s, rows=rows), os.path.join(OUT, "gt_%s.json" % a.get("tag", "gt")))


def cmd_sweep(a):
    """--grid 'k=v1,v2;k2=...'"""
    import itertools
    base = opts_from(a)
    spec = [(kv.split("=")[0], kv.split("=")[1].split(",")) for kv in a.get("grid", "").split(";") if kv]
    heads = a.get("heads", ",".join(M.HEADS_TUNE)).split(",")
    res = []
    for combo in itertools.product(*[v for _, v in spec]):
        o = dict(base)
        for (k, _), v in zip(spec, combo): o[k] = type(DEF[k])(v)
        _, s = run_gt(heads, o, verbose=False)
        lab = " ".join("%s=%s" % (k, v) for (k, _), v in zip(spec, combo))
        print("%-40s" % lab, M.fmt_row("", s), flush=True)
        res.append(dict(opt=o, summary=s))
    M.jsave(res, os.path.join(OUT, "sweep_%s.json" % a.get("tag", "a")))


# ---------------------------------------------------------------------------------------------
# 主角
# ---------------------------------------------------------------------------------------------
def cmd_hero(a):
    o = opts_from(a)
    if "asym" not in a: o["asym"] = 1.2
    case = M.hero_case()
    g = make_grid(case["dm"], case["mp"], o)
    keep = {}
    dD, info = solve(g, case["mp"], case["imgs"], case["cams"], o, hero=True, keep=keep, gcp=gcp_points(case["lab"], case["cams"]))
    V, T = M.hero_head_mesh()
    V2 = apply_mesh(V, T, g, dD)
    nz = dD[keep["roi"]]
    print("主角：δ RMS %.2f mm、範圍 %+.2f～%+.2f；不對稱遮掉 %.1f%%；%s；%ss" % (np.sqrt(np.mean(nz ** 2)), nz.min(), nz.max(), 100 * info["asym_frac"], info["hist"], info["sec"]))
    Mg = M.read_glb(os.path.join(M.HERO, "01-hero.glb"))
    Vs, Ts, TPs, n0 = [V2], [T], [np.array(["face"] * len(T))], len(V2)
    for k, (Ve, Te) in Mg.items():
        kl = k.lower()
        if "eye" in kl and "brow" not in kl and "lash" not in kl:
            Ve = M.gl_to_model(Ve)
            if (Ve[:, 2] > 1500).all():
                Vs.append(Ve); Ts.append(Te + n0); TPs.append(np.array(["eye"] * len(Te))); n0 += len(Ve)
    M.save_mesh(os.path.join(OUT, "hero_mirror.npz"), np.vstack(Vs), np.vstack(Ts), np.concatenate(TPs))
    # 貼膚色算圖用（face_skin_render.py 的 ict 種類：眼睛要標 eyeL、而且它會把 z 加上「主角眼高 − 1597.5」→ 先扣掉）
    eye_v = np.vstack(Vs[1:]) if len(Vs) > 1 else None
    dz = (float(eye_v[:, 2].mean()) - 1597.5) if eye_v is not None else 0.0
    Vr = np.vstack(Vs).copy(); Vr[:, 2] -= dz
    TPr = np.where(np.concatenate(TPs) == "eye", "eyeL", "face")
    M.save_mesh(os.path.join(OUT, "hero_mirror_render.npz"), Vr, np.vstack(Ts), TPr)
    Vb = np.vstack([V] + Vs[1:]).copy(); Vb[:, 2] -= dz             # 對照：沒改的主角頭
    M.save_mesh(os.path.join(OUT, "hero_model_render.npz"), Vb, np.vstack(Ts), TPr)
    print("算圖用 npz：z 先扣 %.2f mm" % dz)
    M.write_obj(os.path.join(OUT, "hero_mirror_head.obj"), V2, T)
    np.savez_compressed(os.path.join(OUT, "hero_keep.npz"), **{k: np.asarray(v) for k, v in keep.items() if k != "view"})
    M.jsave(dict(opt=o, info=info), os.path.join(OUT, "hero_info.json"))
    gt_keeps(a)


def gt_keeps(a):
    """GT 例子 t01（過程圖用；跟驗證一樣不開不對稱遮罩）"""
    case = M.gt_case(a.get("figh", "t01"))
    o2 = opts_from(a); o2["asym"] = 0.0
    for tex in (0, 1):
        o2["tex"] = tex
        imgs = tex_render(case["h"], case) if tex else case["imgs"]
        g2 = make_grid(case["dm"], case["mp"], o2); k2 = {}
        solve(g2, case["mp"], imgs, case["cams"], o2, keep=k2, gcp=gcp_points(case["lab"], case["cams"]))
        Va, H = M.head_aligned(case["h"], case["sim"])
        class DMx: pass
        dmx = DMx(); dmx.xs, dmx.zs, dmx.Y = g2.xs, g2.zs, np.zeros(g2.shape)
        k2["Dt"] = F.raster_depth(Va, H["T"], dmx)
        np.savez_compressed(os.path.join(OUT, "gt_keep_tex%d.npz" % tex), **{k: np.asarray(v) for k, v in k2.items() if k != "view"})


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "gt"
    a = parse(sys.argv[2:])
    if cmd not in ("diag", "fig", "skin"): dict(gt=cmd_gt, sweep=cmd_sweep, hero=cmd_hero, gtkeep=gt_keeps)[cmd](a)


def cmd_diag(a):
    """第一輪估計 vs 真值 δ（Dt − D0）：相關、斜率、RMS，每張照片分開"""
    o = opts_from(a); o["iters"] = 1
    for h in a.get("heads", "t01,t02").split(","):
        case = M.gt_case(h)
        for tex in [int(x) for x in a.get("texs", "0,1").split(",")]:
            imgs = tex_render(h, case) if tex else case["imgs"]
            g = make_grid(case["dm"], case["mp"], o)
            Va, H = M.head_aligned(h, case["sim"])
            class DMx: pass
            dmx = DMx(); dmx.xs, dmx.zs, dmx.Y = g.xs, g.zs, np.zeros(g.shape)
            Dt = F.raster_depth(Va, H["T"], dmx)
            tr = Dt - g.D0
            for v in o["views"].split(",") + [o["views"]]:
                o2 = dict(o, views=v); k = {}
                solve(g, case["mp"], imgs, case["cams"], o2, keep=k)
                e = k["est0"]; m = k["mk0"] & np.isfinite(tr) & (np.abs(tr) < 15)
                if m.sum() < 10: print(h, tex, v, "無有效"); continue
                c = np.corrcoef(e[m], tr[m])[0, 1]; sl = np.polyfit(tr[m], e[m], 1)[0]
                print("%s tex=%d %-10s 有效 %.2f 相關 %+.3f 斜率 %+.2f | 估 RMS %.2f 真 RMS %.2f 殘差 RMS %.2f 中位殘差 %.2f" % (
                    h, tex, v, m.sum() / k["roi"].sum(), c, sl, np.sqrt(np.mean(e[m] ** 2)), np.sqrt(np.mean(tr[m] ** 2)),
                    np.sqrt(np.mean((e - tr)[m] ** 2)), np.median(np.abs(e - tr)[m])), flush=True)


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "diag":
    cmd_diag(parse(sys.argv[2:]))


# ---------------------------------------------------------------------------------------------
# 圖（本機：python face_more_mirror-parallax.py fig <輸出夾(有 *_keep*.npz)> <網頁 img 夾> [gt 結果 json]）
# ---------------------------------------------------------------------------------------------
def _font(n):
    from PIL import ImageFont
    for f in (r"C:\Windows\Fonts\msjhbd.ttc", r"C:\Windows\Fonts\msjh.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"):
        if os.path.exists(f): return ImageFont.truetype(f, n)
    return ImageFont.load_default()


def _crop(K, A):
    m = K["roi"]; ii, jj = np.nonzero(m)
    return A[ii.min():ii.max() + 1, jj.min():jj.max() + 1][::-1, ::-1]        # z 往上、角色右在畫面左（跟照片一樣）


def _gray(A, m):
    v = A[m & np.isfinite(A)]
    lo, hi = np.quantile(v, .02), np.quantile(v, .98)
    G_ = np.clip((np.nan_to_num(A) - lo) / max(hi - lo, 1e-9), 0, 1)
    out = np.stack([G_ * 255] * 3, -1); out[~(m & np.isfinite(A))] = (236, 236, 238); return out


def _div(A, m, lim):
    t = np.clip(np.nan_to_num(A) / lim, -1, 1)
    r = np.where(t > 0, 255, 255 * (1 + t)); b = np.where(t < 0, 255, 255 * (1 - t)); gch = 255 * (1 - np.abs(t))
    out = np.stack([r, gch, b], -1); out[~(m & np.isfinite(A))] = (236, 236, 238); return out


def _ana(K):
    m = K["roi"]
    a = K["A8"].astype(float); b = K["B8"].astype(float)
    out = np.stack([a, b, b], -1)
    if "asym" in K and K["asym"].any():
        out[K["asym"] & m] = (255, 200, 0)
    out[~m] = (236, 236, 238); return out


def cmd_fig(argv):
    from PIL import Image, ImageDraw
    src, dst = argv[0], argv[1]
    gtj = json.load(open(argv[2], encoding="utf-8")) if len(argv) > 2 else None
    rows = []
    for fn, lab in (("gt_keep_tex1.npz", "標準答案 t01（有紋理的合成照片）"), ("gt_keep_tex0.npz", "標準答案 t01（灰黏土算圖，原始驗證組）"), ("hero_keep.npz", "主角（AI 照片 3/4 左）")):
        p = os.path.join(src, fn)
        if os.path.exists(p): rows.append((lab, dict(np.load(p)), fn.startswith("gt")))
    os.makedirs(dst, exist_ok=True)
    S = 238; W = 1500
    f26, f18, f15 = _font(26), _font(18), _font(15)
    H = 150 + len(rows) * (S + 92) + 200
    img = Image.new("RGB", (W, H), (250, 249, 246)); d = ImageDraw.Draw(img)
    d.text((20, 14), "鏡像立體像對視差測高（mirror-parallax）：一張 ±25° 照片＋它的鏡像＝一組立體像對 → SGBM 量殘餘視差 → 深度修正", fill=(20, 20, 20), font=f26)
    d.text((20, 54), "地理對應：航照立體像對「高度差和視差差成正比」；兩張影像先用目前的 DEM 正射校正，剩下的視差就是 DEM 的高度誤差（逐次精化）。", fill=(70, 70, 70), font=f18)
    d.text((20, 80), "臉左右對稱 → 點 (x,z) 和鏡像點 (-x,z) 在同一張照片裡，等於從 +25° 和 -25° 各拍一張；同一張圖，所以紋理一定一致。視差 p 約 2·tan25°·δ，約 0.93 倍深度誤差。", fill=(70, 70, 70), font=f18)
    d.text((20, 106), "不對稱的地方（痣、瀏海、眉毛）用「正面照片 vs 它自己的鏡像」找出來遮掉；q34L 和 q34R 兩張平均，對稱面放偏造成的偏差正負抵消。", fill=(70, 70, 70), font=f18)
    y = 140
    def tile(A, K=None, raw=False):
        if raw:
            im = Image.fromarray(A.astype(np.uint8))
        else:
            im = Image.fromarray(_crop(K, A).astype(np.uint8))
        w, h = im.size; k = S / max(w, h)
        im = im.resize((max(int(w * k), 1), max(int(h * k), 1)), Image.LANCZOS)
        b = Image.new("RGB", (S, S), (236, 236, 238)); b.paste(im, ((S - im.size[0]) // 2, (S - im.size[1]) // 2)); return b
    for lab, K, isgt in rows:
        m = K["roi"]
        d.text((20, y), lab, fill=(110, 50, 20), font=f18); y += 28
        tot = K["total"]; lim = max(float(np.quantile(np.abs(tot[m]), .98)), 0.5)
        dd = K["d"]; dl = max(float(np.nanquantile(np.abs(dd[np.isfinite(dd)]), .95)), 1) if np.isfinite(dd).any() else 1
        P = [(tile(K["photo"], raw=True), "① 一張 3/4 照片", "只用這一張（另一張 3/4 同樣做）"),
             (tile(_gray(K["O1"], m), K), "② 正射：點 (x,z)", "用模板深度取樣到正面格"),
             (tile(_gray(K["O2"], m), K), "③ 正射：鏡像點 (-x,z)", "＝從另一側看同一張臉"),
             (tile(_ana(K), K), "④ 紅青疊圖（對比正規化）", "錯開＝殘餘視差" + ("；黃＝不對稱遮掉" if K.get("asym") is not None and K["asym"].any() else "")),
             (tile(_div(dd, np.isfinite(dd), dl), K), "⑤ SGBM 視差（格）", "±%.0f 格（1 格＝%.2f mm）" % (dl, float(K["xs"][1] - K["xs"][0]))),
             (tile(_div(tot, m, lim), K), "⑥ 深度修正 δ（4 輪粗到細）", "紅＝往前、藍＝往後 ±%.1f mm" % lim)]
        if isgt and "Dt" in K:
            tr = K["Dt"] - K["D0"]; mm = m & np.isfinite(tr) & (np.abs(tr) < 15)
            tr = tr - np.median(tr[mm])
            P[0] = (tile(_div(tr, mm, lim), K), "◎ 標準答案：真值-模板", "跟 ⑥ 比，同色階 ±%.1f mm" % lim)
            P = [P[0]] + P[1:]
        x = 20
        for j, (t, a1, a2) in enumerate(P):
            img.paste(t, (x, y)); d.text((x + 2, y + S + 4), a1, fill=(20, 20, 20), font=f15); d.text((x + 2, y + S + 24), a2, fill=(100, 100, 100), font=f15)
            x += S + 6
        y += S + 62
    txt = []
    if gtj:
        for k_, s in gtj.items():
            txt.append("%s：" % k_)
            txt.append("    固定點 中位數 %.2f／P90 %.2f mm（中性模板 %.2f／%.2f）；中線 RMS %.2f（模板 %.2f）；正面深度 中位數 %.2f／RMS %.2f（模板 %.2f／%.2f）"
                       % (s["fixed_med"], s["fixed_p90"], s["model_fixed_med"], s["model_fixed_p90"], s["mid_rms"], s["model_mid_rms"], s["surf_med"], s["surf_rms"], s["model_surf_med"], s["model_surf_rms"]))
    txt.append("比較：點深度工具 固定點 中位數 1.0／P90 3.0 mm、中線約 2 mm。鼻樑兩側在 25° 時遠側太斜（看不到），鏡像對配不起來 → 鼻子幾乎量不到。")
    for k_, t in enumerate(txt):
        d.text((20, y + k_ * 26), t, fill=(20, 20, 20), font=f18)
    img = img.crop((0, 0, W, y + len(txt) * 26 + 16))
    img.save(os.path.join(dst, "mirror-parallax_proc.jpg"), quality=85)
    print("存", os.path.join(dst, "mirror-parallax_proc.jpg"), img.size)


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "fig":
    cmd_fig(sys.argv[2:])


def cmd_skin(argv):
    """貼膚色算圖拼圖：<算圖夾（mirror-parallax__a|b__front|q34|side.png）> <網頁 img 夾>"""
    from PIL import Image, ImageDraw
    src, dst = argv[0], argv[1]
    S = 500; BGC = (186, 186, 188); top = 56
    rows = [("a", "鏡像視差結果（統一膚色 sRGB 181,132,107）"), ("b", "對照：沒改的主角頭（同材質）")]
    W = Image.new("RGB", (S * 3, top + (S + 34) * len(rows)), BGC); d = ImageDraw.Draw(W)
    f22, f18 = _font(22), _font(18)
    d.text((14, 14), "鏡像立體像對視差測高：主角（正面／3/4／側面，同 face_skin 燈光鏡頭）", fill=(20, 20, 20), font=f22)
    y = top
    for r, lab in rows:
        d.text((14, y + 4), lab, fill=(40, 40, 40), font=f18); y += 34
        for j, v in enumerate(("front", "q34", "side")):
            im = Image.open(os.path.join(src, "%s__%s__%s.png" % (KEY, r, v))).convert("RGBA").resize((S, S), Image.LANCZOS)
            b = Image.new("RGB", (S, S), BGC); b.paste(im, mask=im.split()[3]); W.paste(b, (j * S, y))
        y += S
    W.save(os.path.join(dst, "mirror-parallax_skin.jpg"), quality=85)
    print("存", W.size)


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "skin":
    cmd_skin(sys.argv[2:])
