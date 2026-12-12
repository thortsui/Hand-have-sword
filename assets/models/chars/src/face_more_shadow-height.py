# 主角臉「更多建模方法」第 16 項：shadow-height「陰影測高（鼻影、眉影、下巴影）」
#   地理對應：衛星影像量建物／山的陰影長度 L，配合太陽高度角 E 求高度：h = L·tan(E)。
#     更一般的寫法＝「地平線角」：地面點朝太陽方向看出去的地平線仰角 > 太陽高度角 → 在陰影裡；
#     陰影邊界上地平線角剛好等於太陽高度角（GIS 的 r.sun／hillshade 投影陰影就是這樣算）。
#   人臉做法（「地面」＝正面高度格的影像平面，「高度」＝往前的深度 Y）：
#     1) 模板頭（GT＝ICT 中性 m00；主角＝目前 MPFB 頭）正面 1 mm 高度格 D(x,z)；
#     2) 每張照片：格點投影到照片取亮度（含遮擋），用模板法線擬合平滑打光（SH9，穩健），比值 照片÷打光 < 門檻＝陰影遮罩；
#     3) 估太陽：在模板上用「地平線角」算投影陰影（＋背光面），掃方位角／高度角，讓模板陰影最像照片陰影（校正光源；
#        地理上太陽角是已知的，這裡只能從照片估，等於用模板的平均高度當「已知高度的建物」校正）；
#     4) 測高：在鼻、眉、下巴三個窗，沿光方向一條條量「照片的暗段長度」跟「模板的暗段長度」，
#        差 ΔL × tan(E) ＝ 遮擋物（鼻、眉骨、下巴）比模板高出／低多少 mm（每條線一個觀測，取穩健中位數）；
#     5) 三個高度修正當獨立觀測量：用平滑窗加到模板高度格（再算一次陰影→再量，迭代 2 輪），最後沿 Y 加到網格；
#     6) 誠實度：在標準答案上量「估出的高度修正 vs 真值高度差」與「不改（模板）」誰比較準。
#   只用 numpy／scipy／Pillow；不用學習模型。
#
# 用法（DGX ~/projects/face-more，compose 服務 fm；重一點的用 ~/projects/facemethods_run.sh 包）：
#   docker compose run --rm -T fm python -X utf8 /fm/src/face_more_shadow-height.py gt  [--heads t01,..] [--views front,q34L,q34R] [--tag x]
#   docker compose run --rm -T fm python -X utf8 /fm/src/face_more_shadow-height.py hero
#   python face_more_shadow-height.py fig <輸出夾> <網頁 img 夾>       （本機）
import os, sys, json, math, time
import numpy as np
from scipy import ndimage as ndi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "fig":
    M = F = G = HS = None
else:
    import face_more_gt as M          # noqa: E402
    import face_more_hillshade as HS  # noqa: E402  （只借用 Grid／取樣／SH9 唯讀函式）
    F, G = M.F, M.G

OUT = os.path.join(M.FM if M else ".", "out", "shadow-height")
DEF = dict(views="front,q34L,q34R", thr=0.80, gamma=2.2, sm=0.8, iters=2, smax=70.0, ds=0.5, prior=4.0,
           feats="nose,brow", clip=10.0, minray=6, em=1, otsu=1, imgset="base", oracle=0,
           pen=0.004, gainmin=0.001, cone=0.0, fmin=0.1, astep=1.0, eyepad=1.0, eyeh=5.0)
FEATS = ("nose", "brow", "chin")
BROWZ = [float(x) for x in os.environ.get("SH_BROWZ", "14,7").split(",")]     # 眉骨窗：眼角上方中心高度、寬（mm）
FLAB = dict(nose="鼻（鼻尖高出臉頰）", brow="眉骨（高出眼窩）", chin="下巴（高出頸部）")


# ---------------------------------------------------------------------------------------------
# 地平線角陰影（heightfield cast shadow）
# ---------------------------------------------------------------------------------------------
def light_vec(phi, th, cam):
    """相機座標的光方向（φ＝畫面上光從哪個方向來：0＝畫面右、90＝畫面上；θ＝光跟視線夾角）→ 模型座標（指向光）"""
    R = cam["R"]                                    # 列：畫面右、畫面下、視線（往場景）
    p, t = math.radians(phi), math.radians(th)
    right, down, fwd = R[0], R[1], R[2]
    l = math.sin(t) * (math.cos(p) * right - math.sin(p) * down) - math.cos(t) * fwd
    return l / np.linalg.norm(l)


def horizon(D, h, l, smax, ds):
    """沿光方向（影像平面 x-z 分量）的地平線正切 Hmax(p)=max_s (D(p+s·a)−D(p))/s，與 tanE、步數"""
    lxz = math.hypot(l[0], l[2])
    if lxz < 1e-6:
        return np.full(D.shape, -np.inf), np.inf
    ax, az = l[0] / lxz, l[2] / lxz; tanE = l[1] / lxz
    Dn = np.where(np.isfinite(D), D, -1e6)
    ii, jj = np.mgrid[0:D.shape[0], 0:D.shape[1]].astype(float)
    Hm = np.full(D.shape, -np.inf)
    for s in np.arange(ds, smax + 1e-9, ds):
        Ds = ndi.map_coordinates(Dn, [ii + s * az / h, jj + s * ax / h], order=1, mode="constant", cval=-1e6)
        Hm = np.maximum(Hm, (Ds - Dn) / s)
    return Hm, tanE


def cast_shadow(D, h, l, smax=70.0, ds=0.5):
    """陰影＝地平線仰角 > 太陽高度角（投影陰影）或背光（n·l<0）"""
    Hm, tanE = horizon(D, h, l, smax, ds)
    return (Hm > tanE + 1e-3), Hm, tanE


def facing(D, h, l, mn=0.1):
    """面向光（n·l > mn）的格：只有這裡的「暗」是被擋出來的投影陰影；背光面的暗在照片比值裡已被打光模型吃掉，兩邊都不比"""
    p, q = HS.grad(D, h); n = HS.normals(p, q)
    return np.nan_to_num(n @ l, nan=-1) > mn


# ---------------------------------------------------------------------------------------------
# 照片陰影遮罩
# ---------------------------------------------------------------------------------------------
def otsu(x, lo, hi):
    hs, e = np.histogram(x, 64, (lo, hi)); c = (e[:-1] + e[1:]) / 2
    w0 = np.cumsum(hs); w1 = w0[-1] - w0; m0 = np.cumsum(hs * c) / np.maximum(w0, 1); m1 = (np.sum(hs * c) - np.cumsum(hs * c)) / np.maximum(w1, 1)
    return float(c[np.argmax(w0 * w1 * (m0 - m1) ** 2)])


def obs_shadow(g, D0, cam, img, roi, use, opt, excl=None):
    """照片陰影遮罩：先用平滑打光模型（SH）擬合「亮面」，比值＝照片÷打光，比值低＝陰影。
       excl＝已知（模板＋目前光源預測）的陰影，第二輪擬合打光時排除（EM：光源↔陰影輪流估）。門檻用 Otsu（兩群：亮／影）。"""
    L = HS.lum(img, opt["gamma"])
    if opt["sm"] > 0: L = ndi.gaussian_filter(L, opt["sm"])
    I, vis = HS.sample_view(g, D0, cam, L, roi)
    p, q = HS.grad(D0, g.h); n = HS.normals(p, q)
    face = (n @ HS.view_dir(cam)) > 0.3
    ok = use & vis & face & np.isfinite(I)
    nt = 4 if excl is None else 9
    lit = ok.copy() if excl is None else ok & ~ndi.binary_dilation(excl, iterations=3)
    thr = opt["thr"]
    for _ in range(6):
        A = HS.sh9(n[lit])[:, :nt]
        c = np.linalg.lstsq(A, I[lit], rcond=None)[0]
        S = np.where(np.isfinite(n[..., 0]), HS.sh9(np.nan_to_num(n))[..., :nt] @ c, np.nan)
        R = I / np.maximum(S, 1e-4)
        lr = np.log(np.clip(R[ok], 0.05, 3))
        if opt.get("otsu", 1): thr = float(np.exp(np.clip(otsu(lr, -1.5, 0.5), math.log(0.5), math.log(0.92))))
        lit = ok & (R > thr) & (True if excl is None else ~ndi.binary_dilation(excl, iterations=3))
        if lit.sum() < 200: lit = ok & (R > thr)
    sh = ok & (R < thr)
    sh = ndi.binary_opening(sh, iterations=1) & ok
    return sh, ok, R


# ---------------------------------------------------------------------------------------------
# 特徵窗（鼻、眉、下巴）＝影響範圍（平滑窗，峰值 1）
# ---------------------------------------------------------------------------------------------
def feat_windows(g, mp):
    P = {k: np.array(v["xyz"], float) for k, v in mp["points"].items()}
    X, Z = g.X, g.Z
    zp = float(np.mean([P[k][2] for k in ("eye_in_R", "eye_in_L", "eye_out_R", "eye_out_L")]))
    W = {}
    # 鼻：模板鼻子相對於「大尺度臉」的突出量（鼻子形狀本身），nasion～sn、兩鼻翼之間
    D0 = np.where(np.isfinite(g.D0), g.D0, np.nan)
    big = HS.nsmooth(np.nan_to_num(D0), np.isfinite(D0), 12.0 / g.h) if hasattr(HS, "nsmooth") else ndi.gaussian_filter(np.nan_to_num(D0), 12)
    prot = np.clip(np.nan_to_num(D0 - big), 0, None)
    ax = abs(P["ala_R"][0] - P["ala_L"][0]) / 2 * 0.6 + 2      # 只要鼻樑＋鼻尖，不含鼻翼（鼻翼是固定點，另外量）
    zn = P["nasion"][2] if "nasion" in P else zp
    nb = (np.abs(X) < ax) & (Z > P["sn"][2] - 3) & (Z < zn + 3)
    wn = ndi.gaussian_filter(np.where(nb, prot, 0), 1.5)
    W["nose"] = wn / max(wn.max(), 1e-6)
    # 眉骨：眼上 6～24 mm 的帶（兩邊），往前平移
    wb = np.zeros(g.shape)
    for s in ("R", "L"):
        a, b = P["eye_in_" + s], P["eye_out_" + s]; c = (a + b) / 2; w = abs(a[0] - b[0]) / 2 + 8
        wb = np.maximum(wb, np.exp(-((X - c[0]) / w) ** 4 - ((Z - (c[2] + BROWZ[0])) / BROWZ[1]) ** 2))
    W["brow"] = wb
    # 下巴：pg 附近（頦突）往前平移
    pg = P["pg"]
    W["chin"] = np.exp(-((X - pg[0]) / 16.0) ** 2 - ((Z - (pg[2] + 6)) / 10.0) ** 2)
    for k in W: W[k] = np.where(np.isfinite(g.D0), W[k], 0)
    return W, zp


def feat_true_delta(g, Dt, W):
    """真值（對齊到模型座標）相對模板，在各窗的「加權突出差」：Σw(Dt−D0)/Σw，只取 w>0.5"""
    out = {}
    for k, w in W.items():
        m = (w > 0.5) & np.isfinite(Dt) & np.isfinite(g.D0) & (np.abs(Dt - g.D0) < 25)
        out[k] = float(np.sum((w * (Dt - g.D0))[m]) / max(np.sum(w[m]), 1e-6)) if m.any() else float("nan")
    return out


# ---------------------------------------------------------------------------------------------
# 量陰影長度：沿光方向的暗段
# ---------------------------------------------------------------------------------------------
def run_lengths(mask, valid, l, g, step=0.5, smax=70.0):
    """陰影尾端 Q＝在陰影裡、往背光方向下一格是亮的有效格；從 Q 往光的方向走，暗段長度 L（走到變亮；走出有效區＝作廢）。向量化。"""
    lxz = math.hypot(l[0], l[2]); ax, az = l[0] / lxz, l[2] / lxz
    m = mask.astype(float); v = valid.astype(float)
    I, J = np.mgrid[0:mask.shape[0], 0:mask.shape[1]].astype(float)
    nb_v = ndi.map_coordinates(v, [I - az / g.h, J - ax / g.h], order=0)
    nb_m = ndi.map_coordinates(m, [I - az / g.h, J - ax / g.h], order=0)
    tail = mask & valid & (nb_v > 0.5) & (nb_m < 0.5)
    ii, jj = np.nonzero(tail)
    L = np.full(len(ii), np.nan); alive = np.ones(len(ii), bool)
    for s in np.arange(step, smax + 1e-9, step):
        if not alive.any(): break
        a_, b_ = ii + s * az / g.h, jj + s * ax / g.h
        vv = ndi.map_coordinates(v, [a_, b_], order=0); mm = ndi.map_coordinates(m, [a_, b_], order=0)
        dead = alive & (vv < 0.5); alive &= ~dead
        hit = alive & (mm < 0.5); L[hit] = s; alive &= ~hit
    return ii, jj, L


def measure_feat(g, D, l, rays, wnd, opt):
    """觀測：照片陰影尾端 Q，往光走到變亮的長度 L；P＝Q＋L·a＝投影邊（遮擋物上最後一個擋光點）。
       地平線條件：Q 看向光的地平線剛好＝太陽高度 → 遮擋物在 P 的高度應為 D(Q)+L·tanE（＝建物高＝影長×tan 太陽角）；
       修正 δ＝D(Q)+L·tanE − D(P)。只收 P 落在特徵窗裡的線。"""
    lxz = math.hypot(l[0], l[2]); ax, az = l[0] / lxz, l[2] / lxz; tanE = l[1] / lxz
    ii, jj, L = rays
    good = np.isfinite(L) & (L >= 1.0)
    ii, jj, L = ii[good], jj[good], L[good]
    if len(L) < opt["minray"]:
        return np.nan, 0, None
    Dn = np.nan_to_num(np.where(np.isfinite(D), D, np.nan), nan=-1e6)
    DQ = Dn[ii, jj]
    DP = np.full(len(L), -np.inf)
    for off in (-1.0, -0.5, 0.0, 0.5):
        DP = np.maximum(DP, ndi.map_coordinates(Dn, [ii + (L + off) * az / g.h, jj + (L + off) * ax / g.h], order=1))
    d = DQ + L * tanE - DP
    wv = ndi.map_coordinates(wnd, [ii + L * az / g.h, jj + L * ax / g.h], order=1)
    # Q 要是「投影陰影」的尾端（Q 本身面向光，暗是因為被擋），不是背光面的明暗交界（那裡沒有高度資訊）
    p_, q_ = HS.grad(np.where(np.isfinite(D), D, np.nan), g.h); nQ = HS.normals(p_, q_)[ii, jj]
    facing = (nQ @ l) > opt.get("nqmin", 0.12)
    keep = np.isfinite(d) & (wv > 0.4) & (np.abs(d) < 15) & (DQ > -1e5) & (DP > -1e5) & facing
    if keep.sum() < opt["minray"]:
        return np.nan, int(keep.sum()), None
    dk = d[keep]
    med = float(np.median(dk)); mad = float(1.4826 * np.median(np.abs(dk - med)))
    return med, int(keep.sum()), dict(Q=np.stack([ii[keep], jj[keep]], 1), L=L[keep], d=dk, tanE=tanE, mad=mad)


# ---------------------------------------------------------------------------------------------
# 光源校正（掃 φ、θ）
# ---------------------------------------------------------------------------------------------
def score(pred, obs, ok):
    a = pred[ok]; b = obs[ok]
    tp = np.sum(a & b); fp = np.sum(a & ~b); fn = np.sum(~a & b); tn = np.sum(~a & ~b)
    return 0.5 * (tp / max(tp + fn, 1) + tn / max(tn + fp, 1))     # 平衡準確率


def cam_angles(l, cam):
    """模型座標光方向 → 相機角（φ、θ），light_vec 的反函數"""
    R = cam["R"]; r = float(l @ R[0]); u = -float(l @ R[1]); c = -float(l @ R[2])
    return math.degrees(math.atan2(u, r)) % 360, math.degrees(math.acos(np.clip(c, -1, 1)))


def shade_light(g, D0, cam, img, roi, use, sh, opt):
    """「太陽方向的第一個估計」＝明暗（暈渲）：亮面（不在陰影）擬合 I≈c0＋c·n，c 的方向＝光方向（第 6 項 hillshade 同一招）。
    地理上太陽角來自日期時間；照片沒有，就先從明暗估。"""
    L = HS.lum(img, opt["gamma"])
    I, vis = HS.sample_view(g, D0, cam, L, roi)
    p, q = HS.grad(D0, g.h); n = HS.normals(p, q)
    m = use & vis & np.isfinite(I) & ~sh & np.isfinite(n[..., 0]) & ((n @ HS.view_dir(cam)) > 0.3)
    A = np.concatenate([np.ones((m.sum(), 1)), n[m]], 1)
    c = np.linalg.lstsq(A, I[m], rcond=None)[0]
    l = c[1:4] / (np.linalg.norm(c[1:4]) + 1e-12)
    return l


def calib_light(g, D, cam, obs, ok, opt, center, span, step):
    """在 center（φ,θ）附近掃，評分只用固定一組格（ok 且面向「明暗光」），避免掠射光把可比格數縮小而作弊"""
    best = (-1, None)
    gs = Grid2(g, 2)
    D2 = D[::2, ::2]; obs2 = obs[::2, ::2]
    E = ok[::2, ::2] & facing(D2, gs.h, light_vec(*center, cam), opt.get("fmin", 0.1))
    for ph in np.arange(center[0] - span[0], center[0] + span[0] + 1e-9, step[0]):
        for th in np.arange(max(center[1] - span[1], 2), min(center[1] + span[1], 89) + 1e-9, step[1]):
            l = light_vec(ph, th, cam)
            pr, _, _ = cast_shadow(D2, gs.h, l, opt["smax"], 1.0)
            sc = score(pr, obs2, E)
            if sc > best[0]: best = (sc, (float(ph % 360), float(th)))
    return best


class Grid2:
    def __init__(self, g, k):
        self.h = g.h * k


def fit_light(g, D, cam, obs, ok, opt, l0=None):
    """先用明暗給中心，再用「模板陰影 vs 照片陰影」在 ±cone 內細調（＝已知高度的建物校正太陽角）"""
    c0 = cam_angles(l0, cam) if l0 is not None else (180.0, 45.0)
    cone = float(opt.get("cone", 0))
    if cone <= 0:      # 預設：太陽角只用明暗估（跟陰影無關的獨立資料），陰影只拿來測高 → 高度不會被「拿來校正太陽」吃掉
        return c0, float("nan"), c0
    s1, c1 = calib_light(g, D, cam, obs, ok, opt, c0, (cone * 1.5, cone), (6, 4))
    s2, c2 = calib_light(g, D, cam, obs, ok, opt, c1, (6, 4), (1.5, 1))
    return c2, s2, c0


# ---------------------------------------------------------------------------------------------
# 主解
# ---------------------------------------------------------------------------------------------
def sh_masks(g, mp, hero, eyepad=5.0, eyeh=8.5):
    """跟 hillshade 同一個臉部 ROI；排除眼睛（GT 眼球顏色不同）；主角另排除眉、唇、鼻孔（顏色不是陰影）。
    GT 不排除鼻下：頂光時鼻子的影子正好落在鼻下／上唇，是最主要的訊號。"""
    roi, use, zp = HS.masks(g, mp, hero)
    if hero:
        return roi, use, zp
    P = {k: np.array(v["xyz"], float) for k, v in mp["points"].items()}
    ex = np.zeros_like(roi)
    for s_ in ("R", "L"):
        a_, b_ = P["eye_in_" + s_], P["eye_out_" + s_]; c = (a_ + b_) / 2; w = abs(a_[0] - b_[0]) / 2 + eyepad
        ex |= ((g.X - c[0]) / w) ** 2 + ((g.Z - c[2]) / eyeh) ** 2 < 1
    return roi, roi & ~ex, zp


def solve(g, mp, imgs, cams, opt, hero=False, keep=None, lights=None):
    t0 = time.time()
    roi, use, zp = sh_masks(g, mp, hero, opt.get("eyepad", 5.0), opt.get("eyeh", 8.5))
    W, _ = feat_windows(g, mp)
    views = [v for v in opt["views"].split(",") if v]
    feats = [f for f in opt["feats"].split(",") if f]
    obs = {}
    for v in views:
        obs[v] = obs_shadow(g, g.D0, cams[v], imgs[v], roi, use if not hero else use, opt)
    # 1) 光源校正（模板）
    L = {}
    for v in views:
        sh, ok, R = obs[v]
        if lights and v in lights:
            L[v] = (tuple(lights[v]), float("nan"), tuple(lights[v]))
        else:
            l0 = shade_light(g, g.D0, cams[v], imgs[v], roi, use, sh, opt)
            L[v] = fit_light(g, g.D0, cams[v], sh, ok, opt, l0)
            for _em in range(int(opt.get("em", 1))):
                pr, _, _ = cast_shadow(g.D0, g.h, light_vec(*L[v][0], cams[v]), opt["smax"], 1.0)
                obs[v] = obs_shadow(g, g.D0, cams[v], imgs[v], roi, use, opt, excl=pr)
                l0 = shade_light(g, g.D0, cams[v], imgs[v], roi, use, obs[v][0], opt)
                L[v] = fit_light(g, g.D0, cams[v], obs[v][0], obs[v][1], opt, l0)
    a = {f: 0.0 for f in feats}
    hist = []
    # 2) 測高：每個特徵的高度修正 a_f（mm，窗峰值）→ 重算「地平線角陰影」→ 跟照片陰影比，
    #    只看「受這個特徵影響的區域」（窗往背光方向拖 smax 的影區），找讓吻合格數最多的 a_f（座標下降，2 輪）。
    #    原理同 h＝L·tanE：特徵高 δ → 影子尾端往外移 δ/tanE；這裡不挑單條線，而是整片影區一起比（對雜訊較穩）。
    k2 = 2 if opt.get("coarse", 1) else 1
    gh = g.h * k2
    sub = lambda A: A[::k2, ::k2]
    zones = {}
    for v in views:
        l = light_vec(*L[v][0], cams[v]); lxz = math.hypot(l[0], l[2]); ax, az = l[0] / lxz, l[2] / lxz
        for f in feats:
            z = sub(W[f]) > 0.25; zz = z.copy()
            for s_ in np.arange(1, opt["smax"] / gh):
                zz |= ndi.shift(z, (-s_ * az, -s_ * ax), order=0, mode="constant", cval=0)
            zones[(v, f)] = ndi.binary_dilation(zz, iterations=2)
    facs = {v: facing(sub(g.D0), gh, light_vec(*L[v][0], cams[v]), opt.get("fmin", 0.1)) for v in views}
    grid_a = np.arange(-opt["clip"], opt["clip"] + 1e-9, opt.get("astep", 1.0))
    def agree(v, f, Dd):
        sh, ok, R = obs[v]; l = light_vec(*L[v][0], cams[v])
        pr, _, _ = cast_shadow(Dd, gh, l, opt["smax"], 1.0)
        m = sub(ok) & zones[(v, f)] & facs[v]
        return float(np.sum(pr[m] == sub(sh)[m])), int(m.sum())
    curves = {}
    for it in range(int(opt["iters"])):
        for f in feats:
            base = g.D0 + sum(a[o] * W[o] for o in feats if o != f)
            sc = np.zeros(len(grid_a)); nz = 0
            for v in views:
                for i, av in enumerate(grid_a):
                    c, n = agree(v, f, sub(base + av * W[f])); sc[i] += c
                nz += n
            # 雜訊門檻：最佳比 a＝0 多出的吻合格數要 > 門檻（格數的 0.5% 或 3 格），不然當作「量不到」→ 留模板
            # 先驗（人的個體差：鼻 6、眉骨 3、下巴 5 mm）：吻合格數扣 pen·nz·(a/σ)²，避免沒訊號時跑到邊界
            sig_f = dict(nose=6.0, brow=3.0, chin=5.0).get(f, 4.0)
            sc = sc - opt.get("pen", 0.004) * nz * (grid_a / sig_f) ** 2
            i0 = int(np.argmin(np.abs(grid_a))); ib = int(np.argmax(sc))
            gain = sc[ib] - sc[i0]
            # 次格精度：拋物線
            ab = grid_a[ib]
            if 0 < ib < len(grid_a) - 1:
                y0, y1, y2 = sc[ib - 1], sc[ib], sc[ib + 1]; den = y0 - 2 * y1 + y2
                if den < 0: ab = ab + 0.5 * (y0 - y2) / den * (grid_a[1] - grid_a[0])
            # 曲線寬度（分數掉 1% 內的 a 範圍）當可信度
            good = grid_a[sc >= sc[ib] - max(0.01 * nz, 2)]
            width = float(good.max() - good.min()) if len(good) else float("nan")
            thr = max(opt.get("gainmin", 0.005) * nz, 3)
            a[f] = float(ab) if gain > thr else 0.0
            curves[f] = dict(a=grid_a.tolist(), score=(sc / max(nz, 1)).tolist(), n=nz, gain=float(gain), width=width, used=bool(gain > thr))
        hist.append(dict(it=it, a=dict(a), curves={f: dict(gain=curves[f]["gain"], width=curves[f]["width"], n=curves[f]["n"]) for f in feats}))
    recs = {}
    for v in views:
        sh, ok, R = obs[v]; l = light_vec(*L[v][0], cams[v])
        rays = run_lengths(sh, ok, l, g, smax=opt["smax"])
        for f in feats:
            med, n, rec = measure_feat(g, g.D0 + sum(a[o] * W[o] for o in feats), l, rays, W[f], opt)
            if rec is not None: recs[(v, f)] = rec
    D = g.D0 + sum(a[f] * W[f] for f in feats)
    dDg = np.nan_to_num(D - g.D0, nan=0.0)
    info = dict(lights={v: dict(phi_th=L[v][0], score=L[v][1], shade=L[v][2]) for v in views}, a=a, hist=hist, curves=curves, sec=round(time.time() - t0, 1))
    if keep is not None:
        v = views[0]; sh, ok, R = obs[v]; l = light_vec(*L[v][0], cams[v])
        pr0, Hm, tanE = cast_shadow(g.D0, g.h, l, opt["smax"], opt["ds"])
        pr1, _, _ = cast_shadow(D, g.h, l, opt["smax"], opt["ds"])
        keep.update(dict(R=R, obs=sh, ok=ok, pred0=pr0, pred1=pr1, Hm=Hm, tanE=tanE, roi=roi, dD=dDg, D0=g.D0, xs=g.xs, zs=g.zs,
                         l=l, Wn=W["nose"], Wb=W["brow"], Wc=W["chin"]))
        for f in feats:
            if (v, f) in recs:
                keep["Q_" + f] = recs[(v, f)]["Q"]; keep["L_" + f] = recs[(v, f)]["L"]; keep["d_" + f] = recs[(v, f)]["d"]
    return dDg, info


# ---------------------------------------------------------------------------------------------
# 標準答案
# ---------------------------------------------------------------------------------------------
def truth_light(g, Dt, cam, obs, ok, opt):
    """診斷用：用真值高度格校正光（＝如果形狀完全正確，光源估到哪）"""
    Dtt = np.where(np.isfinite(Dt), Dt, g.D0)
    return fit_light(g, Dtt, cam, obs, ok, opt, light_vec(180, 60, cam))[:2]


SUN_DIR = os.environ.get("SH_SUN", os.path.join(OUT, "sun"))


def sun_imgs(h, views):
    """硬光（Cycles 太陽燈）標準答案算圖 → 疊灰背景當照片"""
    from PIL import Image
    out = {}
    for v in views:
        im = np.asarray(Image.open(os.path.join(SUN_DIR, h, v + ".png")).convert("RGBA")).astype(float)
        a = im[..., 3:4] / 255.0
        out[v] = im[..., :3] * a + np.asarray(G.BG, float) * (1 - a)
    return out


def sun_light_err(info, cams):
    """估出的光方向跟真的太陽（sun.json）差幾度"""
    sj = json.load(open(os.path.join(SUN_DIR, "sun.json")))
    lt = np.array(sj["l"]); res = {}
    for v, L in info["lights"].items():
        le = light_vec(*L["phi_th"], cams[v])
        res[v] = round(math.degrees(math.acos(np.clip(le @ lt, -1, 1))), 1)
    return res


_CASE = {}


def run_gt(heads, opt, verbose=True, diag=False):
    rows = []
    Vm, Tm = M.model_mesh()
    for h in heads:
        if h not in _CASE:
            c_ = M.gt_case(h); g_ = HS.gt_grid(c_); _CASE[h] = (c_, HS.truth_grid(c_, g_))
        case, Dt = _CASE[h]
        g = HS.gt_grid(case)
        imgs = case["imgs"]
        if opt.get("imgset", "base") == "sun":
            imgs = sun_imgs(h, opt["views"].split(","))
        lights = None
        if opt.get("imgset", "base") == "sun" and int(opt.get("oracle", 0)):
            # 參考用：太陽方向直接給真值（＝地理上已知太陽角）→ 只看「測高」本身的誤差
            lt = np.array(json.load(open(os.path.join(SUN_DIR, "sun.json")))["l"])
            lights = {v: cam_angles(lt, case["cams"][v]) for v in opt["views"].split(",")}
        dDg, info = solve(g, case["mp"], imgs, case["cams"], opt, lights=lights)
        if opt.get("imgset", "base") == "sun":
            info["light_err"] = sun_light_err(info, case["cams"])
        V2 = HS.apply_mesh(Vm, Tm, g, dDg)
        r = M.evaluate(V2, Tm, case, "shadow-height")
        W, _ = feat_windows(g, case["mp"])
        tru = feat_true_delta(g, Dt, W)
        r["feat_true"] = tru; r["feat_est"] = info["a"]
        r["lights"] = info["lights"]; r["sec"] = info["sec"]; r["hist"] = info["hist"]; r["light_err"] = info.get("light_err")
        if diag:
            roi, use, _ = HS.masks(g, case["mp"])
            r["truth_lights"] = {}
            for v in opt["views"].split(","):
                sh, ok, R = obs_shadow(g, g.D0, case["cams"][v], case["imgs"][v], roi, use, opt)
                r["truth_lights"][v] = truth_light(g, Dt, case["cams"][v], sh, ok, opt)
        rows.append(r)
        if verbose:
            print(M.fmt_row(h, M.summarize([r])), flush=True)
            print("    特徵 估／真（mm）：" + "  ".join("%s %+.2f／%+.2f" % (f, info["a"].get(f, 0), tru[f]) for f in FEATS if f in info["a"]),
                  " 光：" + " ".join("%s φ%.0f θ%.1f (%.3f)" % (v, *L["phi_th"], L["score"]) for v, L in info["lights"].items()),
                  (" 真值形狀下的光：" + str(r.get("truth_lights"))) if diag else "", (" 光誤差°：%s" % r["light_err"]) if r.get("light_err") else "", " %ss" % info["sec"], flush=True)
    s = M.summarize(rows)
    fe = {}
    for f in [x for x in opt["feats"].split(",") if x]:
        e = np.array([r["feat_est"][f] - r["feat_true"][f] for r in rows]); t = np.array([r["feat_true"][f] for r in rows])
        es = np.array([r["feat_est"][f] for r in rows])
        cc = float(np.corrcoef(es, t)[0, 1]) if np.std(es) > 1e-6 and np.std(t) > 1e-6 else float("nan")
        fe[f] = dict(rms=round(float(np.sqrt(np.mean(e ** 2))), 2), mae=round(float(np.mean(np.abs(e))), 2),
                     tmpl_rms=round(float(np.sqrt(np.mean(t ** 2))), 2), corr=round(cc, 2),
                     win=int(np.sum(np.abs(e) < np.abs(t))), n=len(rows))
    s["feat"] = fe
    return rows, s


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


def print_feat(s):
    for f, e in s["feat"].items():
        print("  %-5s 估計誤差 RMS %.2f（MAE %.2f）｜不改（模板）RMS %.2f｜相關 %.2f｜比模板準 %d/%d 顆" % (f, e["rms"], e["mae"], e["tmpl_rms"], e["corr"], e["win"], e["n"]))


def cmd_gt(a):
    opt = opts_from(a)
    heads = a.get("heads", ",".join(M.HEADS_TUNE)).split(",")
    rows, s = run_gt(heads, opt, diag="diag" in a)
    print(M.fmt_row("平均", s)); print_feat(s)
    M.jsave(dict(opt=opt, heads=heads, summary=s, rows=rows), os.path.join(OUT, "gt_%s.json" % a.get("tag", "gt")))


def cmd_hero(a):
    opt = opts_from(a)
    if "views" not in a: opt["views"] = "front,q34L,q34R"
    case = M.hero_case()
    g = HS.Grid(case["dm"])
    keep = {}
    dDg, info = solve(g, case["mp"], case["imgs"], case["cams"], opt, hero=True, keep=keep)
    print("主角：特徵修正 %s；光 %s；%ss" % ({k: round(v, 2) for k, v in info["a"].items()},
          {k: (v["phi_th"], round(v["score"], 3)) for k, v in info["lights"].items()}, info["sec"]))
    for hr in info["hist"]: print("  輪", hr)
    V, T = M.hero_head_mesh()
    V2 = HS.apply_mesh(V, T, g, dDg)
    os.makedirs(OUT, exist_ok=True)
    Mg = M.read_glb(os.path.join(M.HERO, "01-hero.glb"))
    Vs, Ts, TPs, n0 = [V2], [T], [np.array(["face"] * len(T))], len(V2)
    for k, (Ve, Te) in Mg.items():
        kl = k.lower()
        if "eye" in kl and "brow" not in kl and "lash" not in kl:
            Ve = M.gl_to_model(Ve)
            if (Ve[:, 2] > 1500).all():
                Vs.append(Ve); Ts.append(Te + n0); TPs.append(np.array([("eyeR" if Ve[:, 0].mean() > 0 else "eyeL")] * len(Te))); n0 += len(Ve)
    M.save_mesh(os.path.join(OUT, "hero_shadow-height.npz"), np.vstack(Vs), np.vstack(Ts), np.concatenate(TPs))
    M.write_obj(os.path.join(OUT, "hero_shadow-height_head.obj"), V2, T)
    np.savez_compressed(os.path.join(OUT, "hero_keep.npz"), **{k: np.asarray(v) for k, v in keep.items()})
    M.jsave(dict(opt=opt, info=info), os.path.join(OUT, "hero_info.json"))
    # GT 例子（過程圖用）
    caseg = M.gt_case(a.get("figh", "t01")); gg = HS.gt_grid(caseg); k2 = {}
    o2 = opts_from(a); o2["views"] = DEF["views"]
    figset = a.get("figset", "sun")
    gimgs = sun_imgs(caseg["h"], o2["views"].split(",")) if figset == "sun" else caseg["imgs"]
    caseg = dict(caseg, imgs=dict(caseg["imgs"], **gimgs))
    solve(gg, caseg["mp"], gimgs, caseg["cams"], o2, keep=k2)
    k2["Dt"] = HS.truth_grid(caseg, gg)
    from PIL import Image
    np.savez_compressed(os.path.join(OUT, "gt_keep.npz"), **{k: np.asarray(v) for k, v in k2.items()})
    # 照片裁切（過程圖用）
    for nm, cs in (("gt", caseg), ("hero", case)):
        Image.fromarray(np.clip(cs["imgs"]["front"], 0, 255).astype(np.uint8)).save(os.path.join(OUT, "photo_%s_front.jpg" % nm), quality=90)
        c = cs["cams"]["front"]
        P = np.stack([gg.X if nm == "gt" else g.X, (gg if nm == "gt" else g).D0, gg.Z if nm == "gt" else g.Z], -1)
        gr = gg if nm == "gt" else g
        ok = np.isfinite(gr.D0)
        uv = np.full(gr.shape + (2,), np.nan); uv[ok] = F.project(c, P[ok])
        np.save(os.path.join(OUT, "uv_%s_front.npy" % nm), uv)



# ---------------------------------------------------------------------------------------------
# 圖（本機）：python face_more_shadow-height.py fig <shadow-height 輸出夾> <網頁 img 夾> [gt 結果 json]
# ---------------------------------------------------------------------------------------------
def _font(n):
    from PIL import ImageFont
    for f in (r"C:\Windows\Fonts\msjhbd.ttc", r"C:\Windows\Fonts\msjh.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"):
        if os.path.exists(f): return ImageFont.truetype(f, n)
    return ImageFont.load_default()


def cmd_fig(argv):
    from PIL import Image, ImageDraw
    src, dst = argv[0], argv[1]
    gtj = json.load(open(argv[2], encoding="utf-8")) if len(argv) > 2 else None
    os.makedirs(dst, exist_ok=True)
    S = 232
    f26, f18, f15 = _font(26), _font(18), _font(15)
    BGc = (236, 236, 238)

    def crop_box(K):
        ii, jj = np.nonzero(K["roi"]); return ii.min(), ii.max() + 1, jj.min(), jj.max() + 1

    def to_img(K, A):
        i0, i1, j0, j1 = crop_box(K)
        return A[i0:i1, j0:j1][::-1, ::-1]

    def tile(arr):
        im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)); w, h = im.size; k = S / max(w, h)
        im = im.resize((max(int(w * k), 1), max(int(h * k), 1)), Image.LANCZOS)
        b = Image.new("RGB", (S, S), BGc); b.paste(im, ((S - im.size[0]) // 2, (S - im.size[1]) // 2)); return b, k, (S - im.size[0]) // 2, (S - im.size[1]) // 2

    def photo_tile(nm, K):
        ph = np.asarray(Image.open(os.path.join(src, "photo_%s_front.jpg" % nm)).convert("RGB")).astype(float)
        uv = np.load(os.path.join(src, "uv_%s_front.npy" % nm))
        i0, i1, j0, j1 = crop_box(K)
        u = uv[i0:i1, j0:j1]
        ok = np.isfinite(u[..., 0])
        umin, umax = np.nanmin(u[..., 0]), np.nanmax(u[..., 0]); vmin, vmax = np.nanmin(u[..., 1]), np.nanmax(u[..., 1])
        cr = Image.fromarray(ph.astype(np.uint8)).crop((int(umin), int(vmin), int(umax), int(vmax)))
        return tile(np.asarray(cr))[0]

    def gray(K, A, m):
        v = A[m & np.isfinite(A)]
        lo, hi = (np.quantile(v, .02), np.quantile(v, .98)) if len(v) else (0, 1)
        G_ = np.clip((np.nan_to_num(A) - lo) / max(hi - lo, 1e-9), 0, 1)
        out = np.stack([G_ * 255] * 3, -1); out[~m] = BGc; return out

    def masks_rgb(K, A, Bm=None):
        roi = K["roi"]; out = np.zeros(A.shape + (3,)); out[...] = BGc; out[roi] = (205, 205, 200)
        if Bm is None:
            out[A & roi] = (60, 60, 150)
        else:  # 比對：兩者都是＝深藍；只有照片＝橘；只有模板預測＝淺藍
            out[A & Bm & roi] = (60, 60, 150); out[A & ~Bm & roi] = (230, 140, 40); out[~A & Bm & roi] = (150, 190, 235)
        return out

    def note_tile(nm):
        im = Image.new("RGB", (S, S), (250, 249, 246)); dd = ImageDraw.Draw(im)
        for k, t in enumerate(notes.get(nm, [])):
            dd.text((6, 8 + k * 24), t, fill=(30, 30, 30), font=f15)
        return im

    def rays_tile(K, base):
        base = base.copy()
        im, k, ox, oy = tile(to_img(K, base))
        d = ImageDraw.Draw(im)
        i0, i1, j0, j1 = crop_box(K); H_, W_ = i1 - i0, j1 - j0
        l = K["l"]; lxz = math.hypot(l[0], l[2]); ax, az = l[0] / lxz, l[2] / lxz
        col = dict(nose=(200, 30, 30), brow=(30, 140, 40), chin=(140, 40, 170))
        for f in FEATS:
            if "Q_" + f not in K: continue
            Q = K["Q_" + f]; L = K["L_" + f]
            sel = np.arange(len(L))[::max(len(L) // 14, 1)]
            for t in sel:
                qi, qj = Q[t]; pi, pj = qi + L[t] * az, qj + L[t] * ax
                def P(i, j): return (ox + (W_ - 1 - (j - j0)) * k, oy + (H_ - 1 - (i - i0)) * k)
                a_, b_ = P(qi, qj), P(pi, pj)
                d.line([a_, b_], fill=col[f], width=2); d.ellipse([a_[0] - 2, a_[1] - 2, a_[0] + 2, a_[1] + 2], fill=(0, 0, 0))
        return im

    def schematic():
        im = Image.new("RGB", (S, S), (250, 249, 246)); d = ImageDraw.Draw(im)
        d.line([(10, 190), (222, 190)], fill=(90, 90, 90), width=3)                 # 地面＝臉頰
        d.polygon([(40, 190), (70, 190), (70, 80), (40, 80)], fill=(170, 160, 150))  # 建物＝鼻
        d.polygon([(70, 190), (190, 190), (70, 80)], fill=(120, 120, 150))          # 影
        d.line([(215, 30), (70, 80)], fill=(220, 170, 0), width=2); d.line([(190, 190), (70, 80)], fill=(220, 170, 0), width=2)
        d.text((150, 12), "太陽", fill=(180, 120, 0), font=f15)
        d.text((76, 120), "h", fill=(20, 20, 20), font=f18); d.text((110, 194), "影長 L", fill=(20, 20, 20), font=f15)
        d.text((158, 160), "E", fill=(180, 120, 0), font=f18)
        d.text((10, 208), "h = L × tan E（建物／鼻高）", fill=(20, 20, 20), font=f15)
        return im

    KG = dict(np.load(os.path.join(src, "gt_keep.npz"))); KH = dict(np.load(os.path.join(src, "hero_keep.npz")))
    hi = json.load(open(os.path.join(src, "hero_info.json"), encoding="utf-8"))["info"]
    notes = {"hero": ["主角結果（只當參考）："] + ["%s %+.1f mm（%s）" % (FLAB[f][:2], hi["a"][f], "有用" if c["used"] else "量不到→不改")
                                               for f, c in hi["curves"].items()] +
                     ["光：明暗估在右上前方", "柔光＋AI 照片：影子邊界糊、", "鼻子曲線很平（可信度低）"]}
    W = 1500; Hh = 1080
    img = Image.new("RGB", (W, Hh), (250, 249, 246)); d = ImageDraw.Draw(img)
    d.text((20, 12), "陰影測高：找照片陰影 → 估太陽方向 → 影長 × tan(太陽高度角) ＝ 鼻子／眉骨比模板高多少", fill=(20, 20, 20), font=f26)
    d.text((20, 50), "地理對應：衛星影像量建物的影長 L，乘上太陽高度角 E 的正切就是高度（h＝L·tanE）；GIS 用「地平線角 > 太陽高度角」畫投影陰影。這裡地面＝臉頰／上唇／眼窩，高度＝往前的深度。", fill=(70, 70, 70), font=f15)
    d.text((20, 74), "太陽方向沒有日期時間可查 → 先從照片亮面的明暗估（跟陰影無關的資料）；再把模板頭的鼻子、眉骨調高調低，重算陰影，看哪個高度的陰影最像照片。結果只是幾個點的高度修正。", fill=(70, 70, 70), font=f15)
    y = 108
    cap = [("① 照片（正面）", "影子＝光被鼻子、眉骨擋住"), ("② 照片 ÷ 平滑打光", "暗的地方＝陰影"),
           ("③ 修正前：照片影 vs 模板影", "橘＝只有照片有、淺藍＝只有模板有"), ("④ 修正後（鼻／眉骨調過高度）", "深藍＝兩邊一致"),
           ("⑤ 地平線角＋影長線", "亮＝地平線比太陽高；線＝影長 L"), ("⑥ 原理（地理）", "h ＝ L × tan E")]
    for lab, K, nm in (("標準答案 t01（ICT 頭＋物理太陽光 Cycles 算圖，正面；另有 ±25° 兩張一起解）", KG, "gt"), ("主角（AI 正面照：柔光、陰影很淡）", KH, "hero")):
        d.text((20, y), lab, fill=(110, 50, 20), font=f18); y += 28
        R = K["R"]; ok = K["ok"]
        Hm = K["Hm"]; tanE = float(K["tanE"])
        hm = np.clip(np.nan_to_num(np.arctan(np.clip(Hm, -5, 5)) - math.atan(tanE), nan=-1), -0.3, 0.3)
        hm_rgb = np.stack([128 + hm * 420] * 3, -1); hm_rgb[~K["roi"]] = BGc
        tiles = [photo_tile(nm, K), tile(to_img(K, gray(K, np.log(np.clip(np.nan_to_num(R, nan=1), 0.05, 3)), ok)))[0],
                 tile(to_img(K, masks_rgb(K, K["obs"], K["pred0"])))[0], tile(to_img(K, masks_rgb(K, K["obs"], K["pred1"])))[0],
                 rays_tile(K, hm_rgb), schematic() if nm == "gt" else note_tile(nm)]
        for j, t in enumerate(tiles):
            x = 20 + j * (S + 10)
            img.paste(t, (x, y))
            c1, c2 = cap[j] if not (nm == "hero" and j == 5) else ("⑥ 主角量到的數字", "柔光＋AI 照片，只當參考")
            d.text((x + 2, y + S + 4), c1, fill=(20, 20, 20), font=f15)
            d.text((x + 2, y + S + 24), c2, fill=(100, 100, 100), font=f15)
        y += S + 56
    lines = []
    if gtj:
        s = gtj["summary"]
        lines.append("標準答案（%s，%d 顆頭）網格指標：固定點 中位數 %.2f／P90 %.2f mm（模板 %.2f／%.2f）｜中線 RMS %.2f（模板 %.2f）｜正面深度 RMS %.2f（模板 %.2f）"
                     % (gtj.get("set", ""), len(gtj["heads"]), s["fixed_med"], s["fixed_p90"], s["model_fixed_med"], s["model_fixed_p90"], s["mid_rms"], s["model_mid_rms"], s["surf_rms"], s["model_surf_rms"]))
        lines.append("高度觀測（估計減真值）RMS：" + "；".join("%s %.2f mm（不改 %.2f；相關 %.2f；%d/%d 顆比模板準）" % (FLAB[f], e["rms"], e["tmpl_rms"], e["corr"], e["win"], e["n"]) for f, e in s["feat"].items()))
    lines.append("比較：點深度工具 固定點 1.0／P90 3.0 mm、中線約 2 mm。")
    if len(argv) > 3: lines.append(argv[3])
    for k, t in enumerate(lines):
        d.text((20, y + k * 26), t, fill=(20, 20, 20), font=f15 if len(t) > 95 else f18)
    img = img.crop((0, 0, W, min(Hh, y + len(lines) * 26 + 12)))
    img.save(os.path.join(dst, "shadow-height_proc.jpg"), quality=85)
    print("存", os.path.join(dst, "shadow-height_proc.jpg"), img.size)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "gt"
    if cmd == "fig":
        cmd_fig(sys.argv[2:]); sys.exit()
    a = parse(sys.argv[2:])
    dict(gt=cmd_gt, hero=cmd_hero)[cmd](a)
