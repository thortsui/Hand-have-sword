# 切面法（face_slice）：頭從頭頂到下巴每隔幾 mm 切一層水平面，每層一圈輪廓點，一排一排串成 3D 網格。
#   每層的「量」：正面照（剪影）→ 這層左右邊界 xR、xL；側面照（剪影）→ 這層最前點 yF（臉的側面輪廓）、最後點 yB（後腦）。
#   每層的「形」：人臉標準水平切面（ICT-FaceKit 中性頭 m00，MIT），在對應高度切一刀，取那一圈的正規化形狀
#     （x 除以半寬、y 換成「後→前 0～1」），再用量到的 xR、xL、yF、yB 放大回去 → 鼻子、眼窩、嘴唇在該層的凹凸都留著。
#   高度對應：模板高度 ↔ 目標高度用錨點分段線性（頭頂、兩眼角中點、鼻下點 sn、口裂 sto、下巴最前 pg）。
#   每層點數一樣（射線角度固定 M 條）→ 上下層同一條射線的點連成四邊形（loft）。L1 低多邊形（8 mm、32 點）→ L2 細（2 mm、128 點）。
#
# 子指令（python -X utf8 src/face_slice.py <子指令>）：
#   gt     標準答案驗證：ICT 頭（t01～t08 調整、v01～v04 驗收）的正面／側面算圖當照片 → 切面法重建 → 跟真網格比（mm）
#          需要 GT 工作夾（環境變數 GT_WORK，預設 face_pointdepth/gt_work）：truth.json、heads/*.npz、render/<頭>/{front,side,side_n6}.png
#   hero   主角照片（characters-v5/photo 正面＋側面、點深度工具 r02 的相機與 3D 點）→ 切面頭 → face_slice/ 的 GLB、npz、圖
#   figs   產生網頁用圖（slice_layers.jpg、slice_gt.jpg）＋ face_slice/ 的切面圖
#   skin   拼貼膚色算圖（Blender 算好的 slice__a__{front,q34,side}.png）→ slice_skin.jpg
# 座標：英雄座標 mm（+X 角色右、+Y 前、+Z 上），相機 [u,v] = s·(R·(X − C0))[:2] + t（跟點深度工具一樣）。
import os, sys, json, math, time, struct
import numpy as np
from PIL import Image, ImageDraw, ImageFont

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass
SRC = os.path.dirname(os.path.abspath(__file__))
CHARS = os.path.dirname(SRC)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(CHARS)))
OUT = os.path.join(CHARS, "face_slice")
GTW = os.environ.get("GT_WORK", os.path.join(CHARS, "face_pointdepth", "gt_work"))
WEB = os.environ.get("FS_WEB", "")
C0 = np.array([0.0, 140.0, 1560.0])
BG_GT = np.array([196.0, 194.0, 190.0])
SIG_CLICK = 7.6
HEADS_TUNE = ["t%02d" % k for k in range(1, 9)]
HEADS_TEST = ["v%02d" % k for k in range(1, 5)]
FIXED = ["eye_out_R", "eye_in_R", "eye_in_L", "eye_out_L", "mouth_R", "mouth_L", "lip_peak_R", "lip_peak_L", "ala_R", "ala_L",
         "tragus_R", "tragus_L", "ear_bot_R", "ear_bot_L"]
MIDLINE = ["g", "nasion", "prn", "sn", "ls", "sto", "li", "sl", "pg"]
LEVELS = dict(L1=(8.0, 32), L2=(2.0, 128))       # 層距 mm、每層點數
PAR = dict(z_bot_below_me=12.0, fill_tau=25.0, ymode="eye2", sig_x=18.0, back_from_eye=25.0, zsmooth=0.0, ring_zsmooth=0.0)
HERO_RING_SMOOTH = 1.5   # 主角輸出才開（照片剪影＋頭髮補的層有 ±0.5 mm 抖動會出橫紋）；標準答案驗證用 0（GT 上開 1.5 中線 RMS 多 ~0.2 mm）


def jload(p):
    return json.load(open(p, encoding="utf-8"))


def jsave(o, p):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(o, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def font(n):
    for f in (r"C:\Windows\Fonts\msjhbd.ttc", r"C:\Windows\Fonts\msjh.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"):
        if os.path.exists(f): return ImageFont.truetype(f, n)
    return ImageFont.load_default()


# ---------------------------------------------------------------------------------------------
# 1. 網格切片：水平面 z 跟三角形網格的交線 → 線段；從中心發 M 條射線取最遠交點 → 一圈 M 點（外包絡）
# ---------------------------------------------------------------------------------------------
class Slicer:
    def __init__(self, V, T):
        self.V = np.asarray(V, float); self.T = np.asarray(T, int)
        Z = self.V[self.T][:, :, 2]
        self.zmin, self.zmax = Z.min(1), Z.max(1)

    def segs(self, z):
        m = (self.zmin < z) & (self.zmax > z)
        tri = self.V[self.T[m]]
        out = []
        for a, b in ((0, 1), (1, 2), (2, 0)):
            P, Q = tri[:, a], tri[:, b]
            dP, dQ = P[:, 2] - z, Q[:, 2] - z
            c = (dP * dQ) < 0
            w = np.where(c, dP / np.where(c, dP - dQ, 1), 0)
            X = P + (Q - P) * w[:, None]
            out.append((X[:, :2], c))
        # 每個三角形剛好兩條邊穿過平面 → 一條線段
        pts = np.stack([o[0] for o in out], 1); cs = np.stack([o[1] for o in out], 1)
        ok = cs.sum(1) == 2
        pts, cs = pts[ok], cs[ok]
        idx = np.argsort(~cs, axis=1, kind="stable")[:, :2]
        A = pts[np.arange(len(pts)), idx[:, 0]]; B = pts[np.arange(len(pts)), idx[:, 1]]
        return A, B

    def extent(self, z):
        A, B = self.segs(z)
        if len(A) == 0: return None
        P = np.vstack([A, B])
        return P[:, 0].min(), P[:, 0].max(), P[:, 1].min(), P[:, 1].max()


def ray_ring(A, B, c, M):
    """從中心 c 發 M 條射線（θ＝0 朝 +X，逆時針；θ＝90° 朝 +Y＝臉前），每條取最遠的交點距離。沒交點＝nan"""
    th = 2 * np.pi * np.arange(M) / M
    d = np.stack([np.cos(th), np.sin(th)], 1)                 # (M,2)
    E = B - A                                                   # (S,2)
    AC = A - c                                                  # (S,2)
    # c + t d = A + u E → [d, -E] [t,u]^T = AC
    den = d[:, None, 0] * (-E[None, :, 1]) - d[:, None, 1] * (-E[None, :, 0])
    with np.errstate(all="ignore"):
        t = (AC[None, :, 0] * (-E[None, :, 1]) - AC[None, :, 1] * (-E[None, :, 0])) / den
        u = (d[:, None, 0] * AC[None, :, 1] - d[:, None, 1] * AC[None, :, 0]) / den
    ok = np.isfinite(t) & (t > 0) & (u >= 0) & (u <= 1)
    r = np.where(ok, t, -np.inf).max(1)
    r[~np.isfinite(r)] = np.nan
    return r, d


def ring_of_mesh(sl, z, M, c=None):
    """網格在 z 的外包絡一圈（M 點，英雄座標 x,y）＋這層的範圍。c＝射線中心（不給就用這層範圍的中點）"""
    A, B = sl.segs(z)
    if len(A) < 3: return None
    P = np.vstack([A, B])
    xl, xr, yb, yf = P[:, 0].min(), P[:, 0].max(), P[:, 1].min(), P[:, 1].max()
    c = np.array([(xl + xr) / 2, (yb + yf) / 2]) if c is None else np.asarray(c, float)
    r, d = ray_ring(A, B, c, M)
    if np.isnan(r).any():
        good = ~np.isnan(r)
        if good.sum() < M // 2: return None
        k = np.arange(M); r = np.interp(k, k[good], r[good], period=M)
    R = c + d * r[:, None]
    return dict(R=R, xl=xl, xr=xr, yb=yb, yf=yf, c=c)


# ---------------------------------------------------------------------------------------------
# 2. 相機與剪影：照片的前景（跟背景色差 > thr）每一列的最左／最右 → 反投影到平面（正面：Y＝y0；側面：X＝0）
# ---------------------------------------------------------------------------------------------
def project(c, X):
    X = np.atleast_2d(X)
    return c["s"] * ((X - C0) @ np.asarray(c["R"]).T)[:, :2] + np.asarray(c["t"])


def backproject(c, u, v, k, val):
    """影像 (u,v) → 世界點，第 k 個座標固定為 val（平面），解另外兩個"""
    A = c["s"] * np.asarray(c["R"])[:2]                         # 2x3
    oth = [j for j in range(3) if j != k]
    M2 = A[:, oth]
    rhs = np.stack([np.asarray(u, float), np.asarray(v, float)], 0) - np.asarray(c["t"])[:, None] - (A[:, [k]] * (val - C0[k]))
    rhs = rhs + (A[:, oth] @ C0[oth])[:, None]
    sol = np.linalg.solve(M2, rhs)
    out = np.zeros((3, sol.shape[1])); out[oth] = sol; out[k] = val
    return out.T


def fg_mask(img, bg, thr=40.0):
    import cv2
    d = np.abs(img - bg).sum(2)
    m = (d > thr).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    if n > 1:
        k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA])); m = (lab == k).astype(np.uint8)
    return m.astype(bool), d


def row_edges(mask, img=None, dark=None):
    """每列前景最左、最右像素邊緣（u 值，像素中心 k+0.5）；dark＝邊緣往內 12 px 的平均亮度（判斷頭髮）"""
    H = mask.shape[0]
    L = np.full(H, np.nan); Rr = np.full(H, np.nan); dL = np.full(H, np.nan); dR = np.full(H, np.nan)
    for v in range(H):
        idx = np.flatnonzero(mask[v])
        if len(idx) == 0: continue
        L[v], Rr[v] = idx.min(), idx.max() + 1.0
        if img is not None:
            lum = img[v].mean(1)
            dL[v] = lum[idx.min() + 4: idx.min() + 30].mean(); dR[v] = lum[max(idx.max() - 29, 0): idx.max() - 3].mean()
    return L, Rr, dL, dR


def measure_front(img, bg, cam, y0=100.0, hair_lum=None):
    """正面照 → 每列左右邊緣反投影到 Y＝y0 平面 → 兩條曲線（各自的 z，相機有 roll 時左右邊同一列的 z 不一樣）"""
    m, _ = fg_mask(img, bg)
    L, Rr, dL, dR = row_edges(m, img if hair_lum else None)
    v = np.arange(len(L)) + 0.5
    good = np.isfinite(L)
    PL = backproject(cam, L[good], v[good], 1, y0); PR = backproject(cam, Rr[good], v[good], 1, y0)
    okL = (dL[good] > hair_lum) if hair_lum else np.ones(good.sum(), bool)
    okR = (dR[good] > hair_lum) if hair_lum else np.ones(good.sum(), bool)
    a = (PL[:, 0].mean() > PR[:, 0].mean())          # 畫面左邊緣是不是角色右（+X）
    PRt, PLt, okRt, okLt = (PL, PR, okL, okR) if a else (PR, PL, okR, okL)
    oR = np.argsort(PRt[:, 2]); oL = np.argsort(PLt[:, 2])
    return dict(zR=PRt[oR, 2], xR=PRt[oR, 0], okR=okRt[oR], zL=PLt[oL, 2], xL=PLt[oL, 0], okL=okLt[oL], mask=m,
                z=np.sort(PRt[:, 2]))


def measure_side(img, bg, cam, hair_lum=None, face_right=True):
    """側面照 → 每列前後邊緣反投影到 X＝0 平面（中線）→ 臉前緣 yF(z)、後腦 yB(z)"""
    m, _ = fg_mask(img, bg)
    L, Rr, dL, dR = row_edges(m, img if hair_lum else None)
    v = np.arange(len(L)) + 0.5
    good = np.isfinite(L)
    PL = backproject(cam, L[good], v[good], 0, 0.0); PR = backproject(cam, Rr[good], v[good], 0, 0.0)
    okL = (dL[good] > hair_lum) if hair_lum else np.ones(good.sum(), bool)
    okR = (dR[good] > hair_lum) if hair_lum else np.ones(good.sum(), bool)
    a = (PR[:, 1].mean() > PL[:, 1].mean())          # 畫面右邊緣是臉的前面
    PF, PB, okF, okB = (PR, PL, okR, okL) if a else (PL, PR, okL, okR)
    oF = np.argsort(PF[:, 2]); oB = np.argsort(PB[:, 2])
    return dict(zF=PF[oF, 2], yF=PF[oF, 1], okF=okF[oF], zB=PB[oB, 2], yB=PB[oB, 1], okB=okB[oB], mask=m,
                z=np.sort(np.r_[PF[:, 2], PB[:, 2]]))


def curve_at(zq, z, y, ok):
    """量到的曲線在層高 zq 的值；沒量到（頭髮、出畫面）＝nan。先沿 z 做 σ＝PAR zsmooth mm 的高斯平滑（像素鋸齒）"""
    zz, yy = z[ok], y[ok]
    if PAR.get("zsmooth", 0) > 0 and len(zz) > 5:
        dzm = max(np.median(np.diff(zz)), 1e-3); k = int(max(1, round(2.5 * PAR["zsmooth"] / dzm)))
        g = np.exp(-0.5 * (np.arange(-k, k + 1) * dzm / PAR["zsmooth"]) ** 2); g /= g.sum()
        yy = np.convolve(np.pad(yy, k, mode="edge"), g, "valid")
    if len(zz) < 5: return np.full(len(zq), np.nan)
    out = np.interp(zq, zz, yy, left=np.nan, right=np.nan)
    # 這層附近 1.5 mm 內沒有有效列 → nan
    j = np.searchsorted(zz, zq)
    gap = np.minimum(np.abs(zq - zz[np.clip(j - 1, 0, len(zz) - 1)]), np.abs(zq - zz[np.clip(j, 0, len(zz) - 1)]))
    out[gap > 1.5] = np.nan
    return out


def fill_delta(zq, delta, tau):
    """沒量到的層：差值（量－預設）用最近的有效層外推，往外以 exp(−距離/τ) 衰減回 0（＝回到模板）"""
    good = np.isfinite(delta)
    if not good.any(): return np.zeros(len(zq))
    out = delta.copy()
    o = np.argsort(zq); zo = zq[o]; go = good[o]
    zg = zo[go]; dg = delta[o][go]
    for ii in np.flatnonzero(~go):
        z = zo[ii]
        if zg[0] < z < zg[-1]:                                  # 夾在兩個有效層中間（例：耳朵那一段）→ 線性內插
            out[o[ii]] = np.interp(z, zg, dg)
        else:
            j = int(np.argmin(np.abs(zg - z)))
            out[o[ii]] = dg[j] * math.exp(-abs(zg[j] - z) / tau)
    return out


def ear_band(z, hw, z_eye):
    """寬度曲線上耳朵那一段：耳朵上緣＝眼睛附近往上寬度驟減處，耳垂＝眼下 20 mm 以下寬度驟增處（由下往上）。回傳 (lo, hi)"""
    ok = np.isfinite(hw)
    if ok.sum() < 20: return None
    zz = np.arange(z_eye - 75, z_eye + 35, 1.0)
    o = np.argsort(z[ok])
    w = np.interp(zz, z[ok][o], hw[ok][o])
    w = np.convolve(w, np.ones(3) / 3, "same")
    dw = np.gradient(w)
    up = (zz > z_eye - 12) & (zz < z_eye + 32)
    lo = (zz > z_eye - 72) & (zz < z_eye - 20)
    if dw[up].min() > -0.8 or dw[lo].max() < 0.8: return None
    hi_z = zz[up][np.argmin(dw[up])]; lo_z = zz[lo][np.argmax(dw[lo])]
    return lo_z - 3.0, hi_z + 3.0


# ---------------------------------------------------------------------------------------------
# 3. 切面法本體
# ---------------------------------------------------------------------------------------------
def zmap_fn(anc_t, anc_g):
    """目標高度 z → 模板高度 z_t（分段線性；兩端用最近一段的斜率外推）"""
    o = np.argsort(anc_g); g = np.asarray(anc_g, float)[o]; t = np.asarray(anc_t, float)[o]

    def f(z):
        z = np.asarray(z, float)
        out = np.interp(z, g, t)
        lo = z < g[0]; hi = z > g[-1]
        out[lo] = t[0] + (z[lo] - g[0]) * (t[1] - t[0]) / (g[1] - g[0])
        out[hi] = t[-1] + (z[hi] - g[-1]) * (t[-1] - t[-2]) / (g[-1] - g[-2])
        return out
    return f


def slice_head(tmpl, meas, anchors, z_top, z_bot, dz, M, sym=True, keep=False, ear=True):
    """tmpl：dict(sl=Slicer, anc=dict)；meas：dict(front=..., side=...)；anchors：目標錨點 z dict（名字同 tmpl['anc']）
    回傳 dict(V, F, layers=[...每層資料...])"""
    names = [n for n in ("top", "eye", "sn", "sto", "pg") if n in anchors and n in tmpl["anc"]]
    zm = zmap_fn([tmpl["anc"][n] for n in names], [anchors[n] for n in names])
    zs = np.arange(z_top - dz * 0.5, z_bot, -dz)
    zs = zs[zs > z_bot]
    zt = zm(zs)
    rings, ext = [], []
    # 射線中心：每層範圍中點沿 z 平滑（σ 10 mm）→ 上下層同一條射線指向差不多的位置，不會扭（扭了會出現一圈暗線）
    E = [tmpl["sl"].extent(float(z)) for z in zt]
    cen = np.array([[(e[0] + e[1]) / 2, (e[2] + e[3]) / 2] if e else [np.nan, np.nan] for e in E])
    okc = np.isfinite(cen[:, 0])
    if okc.sum() > 3:
        k = np.arange(len(zt))
        for j in range(2): cen[:, j] = np.interp(k, k[okc], cen[okc, j])
        sg_ = max(1.0, 10.0 / dz); kk = int(3 * sg_); g = np.exp(-0.5 * (np.arange(-kk, kk + 1) / sg_) ** 2); g /= g.sum()
        for j in range(2): cen[:, j] = np.convolve(np.pad(cen[:, j], kk, mode="edge"), g, "valid")
    for z, c in zip(zt, cen):
        rg = ring_of_mesh(tmpl["sl"], float(z), M, c if np.isfinite(c).all() else None)
        rings.append(rg)
    keepi = [i for i, r in enumerate(rings) if r is not None]
    zs, zt = zs[keepi], zt[keepi]; rings = [rings[i] for i in keepi]
    xr_t = np.array([r["xr"] for r in rings]); xl_t = np.array([r["xl"] for r in rings])
    yf_t = np.array([r["yf"] for r in rings]); yb_t = np.array([r["yb"] for r in rings])
    # 模板在目標座標的預設位置：以兩眼角中點為中心，依量到的整體寬度比例 sg 縮放（只拿來補沒量到的層）
    F, S = meas["front"], meas["side"]
    xR = curve_at(zs, F["zR"], F["xR"], F["okR"]); xL = curve_at(zs, F["zL"], F["xL"], F["okL"])
    yF = curve_at(zs, S["zF"], S["yF"], S["okF"]); yB = curve_at(zs, S["zB"], S["yB"], S["okB"])
    if sym:   # 一邊被頭髮擋：用另一邊鏡射（以 x=0 為中線）
        xR = np.where(np.isnan(xR) & np.isfinite(xL), -xL, xR); xL = np.where(np.isnan(xL) & np.isfinite(xR), -xR, xL)
    # 耳朵：正面剪影在耳朵那一段量到的是耳朵寬，不是頭寬 → 那一段不量（目標照片偵測＋模板對應過來的耳朵段都排除），用上下層內插
    bands = []
    if ear:
        bm = ear_band(zs, (xR - xL) / 2, anchors["eye"]); bt = ear_band(zt, (xr_t - xl_t) / 2, tmpl["anc"]["eye"])
        if bm: bands.append(bm)
        if bt:
            zback = np.interp(np.array(bt), zt[::-1], zs[::-1]); bands.append((zback.min(), zback.max()))
        for lo_, hi_ in bands:
            m_ = (zs >= lo_) & (zs <= hi_); xR[m_] = np.nan; xL[m_] = np.nan
    hw_m = (xR - xL) / 2; hw_t = (xr_t - xl_t) / 2
    rr = hw_m / hw_t
    sg = float(np.nanmedian(rr)) if np.isfinite(rr).any() else 1.0
    yc = anchors.get("yc", 140.0); yc_t = tmpl["anc"].get("yc", 140.0)
    d_xR = fill_delta(zs, xR - (xr_t * sg), PAR["fill_tau"]); d_xL = fill_delta(zs, xL - (xl_t * sg), PAR["fill_tau"])
    d_yF = fill_delta(zs, yF - (yc + (yf_t - yc_t) * sg), PAR["fill_tau"]); d_yB = fill_delta(zs, yB - (yc + (yb_t - yc_t) * sg), PAR["fill_tau"])
    XR = xr_t * sg + d_xR; XL = xl_t * sg + d_xL
    YF = yc + (yf_t - yc_t) * sg + d_yF; YB = yc + (yb_t - yc_t) * sg + d_yB
    layers = []
    P = np.zeros((len(zs), M, 3))
    for i, rg in enumerate(rings):
        R = rg["R"]
        xn = (R[:, 0] - (rg["xl"] + rg["xr"]) / 2) / ((rg["xr"] - rg["xl"]) / 2)
        yn = (R[:, 1] - rg["yb"]) / (rg["yf"] - rg["yb"])
        x = (XL[i] + XR[i]) / 2 + xn * (XR[i] - XL[i]) / 2
        if PAR["ymode"] == "aff":       # 整圈一個仿射：後腦 yB → 最前 yF
            y = YB[i] + yn * (YF[i] - YB[i])
        elif PAR["ymode"] == "eye2":    # 「眼睛定深度」平滑版：前後分界固定在眼睛後 40 mm（不隨層跳），後腦差值用平滑權重加上去
            yt = R[:, 1]; xt = R[:, 0] - (rg["xl"] + rg["xr"]) / 2
            base = yc + (yt - yc_t) * sg
            dF = YF[i] - (yc + (rg["yf"] - yc_t) * sg)
            dB = YB[i] - (yc + (rg["yb"] - yc_t) * sg)
            ym = yc_t - PAR["back_from_eye"]
            wb = np.clip((ym - yt) / max(ym - rg["yb"], 1e-6), 0, 1)
            wf = np.exp(-0.5 * (xt / PAR["sig_x"]) ** 2) * np.clip((yt - ym) / max(rg["yf"] - ym, 1e-6), 0, 1) ** 0.5
            y = base + dF * wf + dB * wb
        else:                           # 「眼睛定深度」：臉的側面跟模板一樣（以兩眼角深度 yc 為基準、整體比例 sg），
            #                             中線凸出的差（鼻、唇、下巴）只加在中線附近（高斯寬 σx）；後半圈在 yB 跟臉側之間線性
            yt = R[:, 1]; xt = R[:, 0] - (rg["xl"] + rg["xr"]) / 2
            kmid = int(np.argmax(np.abs(xt)))
            ymid_t = yt[kmid]
            yfront = yc + (yt - yc_t) * sg
            dF = YF[i] - (yc + (rg["yf"] - yc_t) * sg)
            yfront = yfront + dF * np.exp(-0.5 * (xt / PAR["sig_x"]) ** 2)
            Yfm = yc + (ymid_t - yc_t) * sg
            yback = YB[i] + (yt - rg["yb"]) * (Yfm - YB[i]) / max(ymid_t - rg["yb"], 1e-6)
            y = np.where(yt >= ymid_t, yfront, yback)
        P[i, :, 0], P[i, :, 1], P[i, :, 2] = x, y, zs[i]
        layers.append(dict(z=float(zs[i]), z_t=float(zt[i]), meas=dict(xR=fnum(xR[i]), xL=fnum(xL[i]), yF=fnum(yF[i]), yB=fnum(yB[i])),
                           used=dict(xR=float(XR[i]), xL=float(XL[i]), yF=float(YF[i]), yB=float(YB[i])),
                           tmpl_norm=np.stack([xn, yn], 1) if keep else None))
    # 每條射線上的點沿 z 做高斯平滑（σ＝ring_zsmooth mm）：模板網格面片＋照片剪影的 ±0.5 mm 抖動在 2 mm 層距下會變成一條條橫紋
    sgl = PAR["ring_zsmooth"] / dz
    if sgl >= 0.5 and len(P) > 5:
        kk = int(math.ceil(3 * sgl)); g = np.exp(-0.5 * (np.arange(-kk, kk + 1) / sgl) ** 2); g /= g.sum()
        Pp = np.pad(P[:, :, :2], ((kk, kk), (0, 0), (0, 0)), mode="edge")
        P[:, :, :2] = sum(g[j] * Pp[j:j + len(P)] for j in range(2 * kk + 1))
    V, Fc = loft(P)
    return dict(V=V, F=Fc, P=P, zs=zs, layers=layers, sg=sg, ear_bands=bands)


def fnum(x):
    return None if not np.isfinite(x) else float(x)


def loft(P):
    """P：(層 n, 每層 M 點, 3)，由上往下 → 四邊形切成三角形；頂端加一個蓋頂點，底部開口（脖子）"""
    n, M, _ = P.shape
    V = P.reshape(-1, 3)
    F = []
    for i in range(n - 1):
        for k in range(M):
            a = i * M + k; b = i * M + (k + 1) % M; c = (i + 1) * M + (k + 1) % M; d = (i + 1) * M + k
            F += [[a, d, c], [a, c, b]]
    top = P[0].mean(0) + np.array([0, 0, 0.0])
    top[2] = P[0, 0, 2] + 0.6 * (P[0, 0, 2] - P[1, 0, 2]) if n > 1 else P[0, 0, 2]
    V = np.vstack([V, top]); t = len(V) - 1
    for k in range(M):
        F.append([t, k, (k + 1) % M])
    F = np.array(F, int)
    # 繞向：法線朝外（檢查一個前面的面）
    nrm = face_normals(V, F)
    cen = V[F].mean(1)
    ctr = np.array([0.0, V[:, 1].mean(), V[:, 2].mean()])
    out = ((cen - ctr) * nrm).sum(1)
    if (out < 0).mean() > 0.5: F = F[:, ::-1]
    return V, F


def face_normals(V, F):
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


# ---------------------------------------------------------------------------------------------
# 4. 跟真網格比
# ---------------------------------------------------------------------------------------------
def y_hits(V, F, x, z):
    """沿 Y 軸、在 (x,z) 這條線上跟網格所有交點的 y"""
    T = V[F]
    a, b, c = T[:, 0], T[:, 1], T[:, 2]
    sel = (np.minimum(np.minimum(a[:, 0], b[:, 0]), c[:, 0]) <= x) & (np.maximum(np.maximum(a[:, 0], b[:, 0]), c[:, 0]) >= x) & \
          (np.minimum(np.minimum(a[:, 2], b[:, 2]), c[:, 2]) <= z) & (np.maximum(np.maximum(a[:, 2], b[:, 2]), c[:, 2]) >= z)
    a, b, c = a[sel], b[sel], c[sel]
    den = (b[:, 2] - c[:, 2]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 2] - c[:, 2])
    with np.errstate(all="ignore"):
        w1 = ((b[:, 2] - c[:, 2]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (z - c[:, 2])) / den
        w2 = ((c[:, 2] - a[:, 2]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (z - c[:, 2])) / den
    w3 = 1 - w1 - w2
    ok = (w1 >= -1e-9) & (w2 >= -1e-9) & (w3 >= -1e-9) & np.isfinite(w1)
    return (w1 * a[:, 1] + w2 * b[:, 1] + w3 * c[:, 1])[ok]


def raster_front(V, F, xs, zs):
    """正面深度格（每格最前面的 Y）"""
    Y = np.full((len(zs), len(xs)), np.nan)
    dx = xs[1] - xs[0]
    T = V[F]
    gx = (T[:, :, 0] - xs[0]) / dx; gz = (T[:, :, 2] - zs[0]) / dx
    keep = (gx.max(1) >= 0) & (gx.min(1) <= len(xs) - 1) & (gz.max(1) >= 0) & (gz.min(1) <= len(zs) - 1)
    for t, X3, Z3 in zip(T[keep], gx[keep], gz[keep]):
        x0, x1 = int(max(np.floor(X3.min()), 0)), int(min(np.ceil(X3.max()), len(xs) - 1))
        z0, z1 = int(max(np.floor(Z3.min()), 0)), int(min(np.ceil(Z3.max()), len(zs) - 1))
        if x1 < x0 or z1 < z0: continue
        X, Z = np.meshgrid(np.arange(x0, x1 + 1), np.arange(z0, z1 + 1))
        den = (Z3[1] - Z3[2]) * (X3[0] - X3[2]) + (X3[2] - X3[1]) * (Z3[0] - Z3[2])
        if abs(den) < 1e-9: continue
        w1 = ((Z3[1] - Z3[2]) * (X - X3[2]) + (X3[2] - X3[1]) * (Z - Z3[2])) / den
        w2 = ((Z3[2] - Z3[0]) * (X - X3[2]) + (X3[0] - X3[2]) * (Z - Z3[2])) / den
        w3 = 1 - w1 - w2
        m = (w1 >= -1e-6) & (w2 >= -1e-6) & (w3 >= -1e-6)
        y = w1 * t[0, 1] + w2 * t[1, 1] + w3 * t[2, 1]
        sub = Y[z0:z1 + 1, x0:x1 + 1]
        upd = m & ~(sub >= y)
        sub[upd] = y[upd]
    return Y


def radial_err(rec, Vt, zlo, zhi):
    """真網格頂點 → 在同高度的重建圈上沿『圈中心→頂點』方向的半徑差（重建 − 真），mm"""
    P, zs = rec["P"], rec["zs"]
    sel = (Vt[:, 2] < min(zhi, zs.max())) & (Vt[:, 2] > max(zlo, zs.min()))
    Q = Vt[sel]
    out = np.full(len(Q), np.nan)
    zz = zs[::-1]; PP = P[::-1]
    j = np.clip(np.searchsorted(zz, Q[:, 2]) - 1, 0, len(zz) - 2)
    w = (Q[:, 2] - zz[j]) / (zz[j + 1] - zz[j])
    for i in range(len(Q)):
        ring = PP[j[i]] * (1 - w[i]) + PP[j[i] + 1] * w[i]
        c = ring[:, :2].mean(0)
        dv = Q[i, :2] - c; rt = np.linalg.norm(dv)
        A = ring[:, :2]; B = np.roll(A, -1, 0)
        r, _ = ray_ring_dir(A, B, c, dv / max(rt, 1e-9))
        out[i] = r - rt
    return out, Q


def ray_ring_dir(A, B, c, d):
    E = B - A; AC = A - c
    den = d[0] * (-E[:, 1]) - d[1] * (-E[:, 0])
    with np.errstate(all="ignore"):
        t = (AC[:, 0] * (-E[:, 1]) - AC[:, 1] * (-E[:, 0])) / den
        u = (d[0] * AC[:, 1] - d[1] * AC[:, 0]) / den
    ok = np.isfinite(t) & (t > 0) & (u >= 0) & (u <= 1)
    return (float(t[ok].max()) if ok.any() else np.nan), None


# ---------------------------------------------------------------------------------------------
# 5. 標準答案驗證
# ---------------------------------------------------------------------------------------------
_H = {}


def load_head(h):
    if h not in _H:
        D = np.load(os.path.join(GTW, "heads", h + ".npz"))
        TP = D["TP"]; T = D["T"]
        skin = (TP == "face") | (TP == "head")
        _H[h] = dict(V=D["V"].astype(float), T=T, Tskin=T[skin], Tall=T, sl=None)
    return _H[h]


def head_anchors(pts, top):
    eye = np.mean([pts[n][2] for n in ("eye_out_R", "eye_in_R", "eye_in_L", "eye_out_L")])
    yc = np.mean([pts[n][1] for n in ("eye_out_R", "eye_in_R", "eye_in_L", "eye_out_L")])
    return dict(top=top, eye=eye, sn=pts["sn"][2], sto=pts["sto"][2], pg=pts["pg"][2], yc=yc)


def make_template(truth, h="m00"):
    H = load_head(h)
    sl = Slicer(H["V"], H["Tall"])
    pts = truth["heads"][h]["points"]
    top = float(H["V"][np.unique(H["Tskin"])][:, 2].max())
    return dict(sl=sl, anc=head_anchors(pts, top), V=H["V"], T=H["Tall"], h=h)


def photo(h, rname):
    im = np.asarray(Image.open(os.path.join(GTW, "render", h, rname + ".png")).convert("RGBA")).astype(float)
    a = im[..., 3:4] / 255.0
    return im[..., :3] * a + BG_GT * (1 - a)


def gt_case(h, truth, tmpl, scen, rep, M=128, dz=2.0, want=False):
    cams = truth["cams"]
    rng = np.random.default_rng(abs(hash((h, scen, rep))) % (2 ** 31) if False else (zlib_crc("%s|%s|%d" % (h, scen, rep))))
    side_r = "side_n6" if scen == "nod6" else "side"
    cf = dict(cams["front"]); cs = dict(cams["side"])              # 假設「沒點頭」的側面相機（nod6 情境照片其實點頭了 6°）
    noisy = scen in ("real", "nod6")
    if noisy:   # 相機定位誤差：用 ~5 個標點定比例與位置 → 比例 σ 7.6·√2/(s·120 mm)/√2.5、位置 σ 7.6/√5 px
        for c in (cf, cs):
            c["s"] = c["s"] * (1 + rng.normal(0, SIG_CLICK * math.sqrt(2) / (c["s"] * 120.0) / math.sqrt(2.5)))
            c["t"] = list(np.asarray(c["t"]) + rng.normal(0, SIG_CLICK / math.sqrt(5), 2))
    Fm = measure_front(photo(h, "front"), BG_GT, cf)
    Sm = measure_side(photo(h, side_r), BG_GT, cs)
    pts = {k: np.array(v) for k, v in truth["heads"][h]["points"].items()}
    top = float(Sm["z"][-1])                                     # 側面剪影最高點＝頭頂（禿頭的標準答案頭）
    anc = head_anchors(pts, top)
    if noisy:   # 錨點高度是手標的（正面照眼角、sn、sto；側面照 pg）
        for n in ("eye", "sn", "sto", "pg"):
            s = cams["side"]["s"] if n == "pg" else cams["front"]["s"]
            sig = SIG_CLICK / s / (2.0 if n == "eye" else 1.0)
            anc[n] = anc[n] + rng.normal(0, sig)
        anc["yc"] = anc["yc"] + rng.normal(0, SIG_CLICK / cams["side"]["s"] / 2)
    z_bot = pts["me"][2] - PAR["z_bot_below_me"]
    rec = slice_head(tmpl, dict(front=Fm, side=Sm), anc, top, z_bot, dz, M, keep=want)
    return rec, dict(front=Fm, side=Sm, anc=anc)


GAUGE = ["eye_in_R", "eye_in_L", "eye_out_R", "eye_out_L", "ala_R", "ala_L", "mouth_R", "mouth_L", "sn"]


def _mpt(truth, h, n):
    A = np.array([truth["heads"]["m00"]["points"][k] for k in GAUGE]); B = np.array([truth["heads"][h]["points"][k] for k in GAUGE])
    ma, mb = A.mean(0), B.mean(0); A0, B0 = A - ma, B - mb
    U, S_, Vt = np.linalg.svd(B0.T @ A0); D = np.eye(3); D[2, 2] = np.sign(np.linalg.det(U @ Vt))
    R = U @ D @ Vt; s = (S_ * np.diag(D)).sum() / (A0 ** 2).sum()
    return float((s * (R @ (np.array(truth["heads"]["m00"]["points"][n]) - ma)) + mb)[1])


def model_aligned(truth, tmpl, h):
    """模型 m00 用 9 個 gauge 真值點相似對齊到這顆頭（跟點深度工具 GT 比較的『模型』同一做法；用到真值點，偏樂觀）"""
    A = np.array([truth["heads"]["m00"]["points"][n] for n in GAUGE]); B = np.array([truth["heads"][h]["points"][n] for n in GAUGE])
    ma, mb = A.mean(0), B.mean(0); A0, B0 = A - ma, B - mb
    U, S_, Vt = np.linalg.svd(B0.T @ A0)
    D = np.eye(3); D[2, 2] = np.sign(np.linalg.det(U @ Vt))
    R = U @ D @ Vt; s = (S_ * np.diag(D)).sum() / (A0 ** 2).sum()
    return (s * (R @ (tmpl["V"] - ma).T)).T + mb


def zlib_crc(s):
    import zlib
    return zlib.crc32(s.encode())


def metrics(V, F, h, truth, cache):
    """回傳：固定點 |ΔY|、中線 ΔY、正面深度格 ROI、中線剖面、全頭半徑誤差（若 V 是切面重建）"""
    H = load_head(h)
    pts = {k: np.array(v) for k, v in truth["heads"][h]["points"].items()}
    out = {}
    fx = []
    for n in FIXED + MIDLINE:
        p = pts[n]
        ys = y_hits(V, F, p[0], p[2])
        out[n] = float(ys[np.argmin(np.abs(ys - p[1]))] - p[1]) if len(ys) else float("nan")
    # 正面深度格 ROI：|x|<45、pg 下 5 mm ～ 眼上 22 mm（跟點深度工具的點籠比較同一個框）
    if "Dt" not in cache:
        xs = np.arange(-60, 60.01, 0.5); zs = np.arange(1440, 1680.01, 0.5)
        cache["xs"], cache["zs"] = xs, zs
        cache["Dt"] = raster_front(H["V"], H["Tall"], xs, zs)
    xs, zs, Dt = cache["xs"], cache["zs"], cache["Dt"]
    D = raster_front(V, F, xs, zs)
    X, Z = np.meshgrid(xs, zs)
    eye = np.mean([pts[n][2] for n in ("eye_out_R", "eye_in_R", "eye_in_L", "eye_out_L")])
    roi = (np.abs(X) < 45) & (Z > pts["pg"][2] - 5) & (Z < eye + 22) & np.isfinite(Dt) & np.isfinite(D)
    roi &= np.abs(Dt - D) < 25                                   # 任一邊在口裂／眼裂看穿的格子不算
    d = (D - Dt)[roi]
    out["_surf"] = dict(rms=float(np.sqrt(np.mean(d ** 2))), med=float(np.median(np.abs(d))), p90=float(np.percentile(np.abs(d), 90)))
    band = np.abs(xs) <= 3.0
    zr = (zs > pts["pg"][2] - 3) & (zs < eye + 20)
    with np.errstate(all="ignore"):
        pt = np.nanmax(Dt[zr][:, band], 1); pp = np.nanmax(D[zr][:, band], 1)
    ok = np.isfinite(pt) & np.isfinite(pp) & (np.abs(pt - pp) < 25)        # 任一邊在唇縫看穿（差 >25 mm）的列不算
    out["_prof"] = float(np.sqrt(np.mean((pp - pt)[ok] ** 2)))
    out["_D"] = D; out["_roi"] = roi
    return out


def summarize(rows):
    def agg(key):
        fx = np.array([abs(r[n]) for r in rows for n in FIXED if np.isfinite(r[n])])
        ml = np.array([r[n] for r in rows for n in MIDLINE if np.isfinite(r[n])])
        return dict(fixed_med=float(np.median(fx)), fixed_p90=float(np.percentile(fx, 90)),
                    mid_rms=float(np.sqrt(np.mean(ml ** 2))), mid_p90=float(np.percentile(np.abs(ml), 90)),
                    surf_rms=float(np.mean([r["_surf"]["rms"] for r in rows])), surf_med=float(np.median([r["_surf"]["med"] for r in rows])),
                    surf_p90=float(np.mean([r["_surf"]["p90"] for r in rows])), prof_rms=float(np.mean([r["_prof"] for r in rows])),
                    rad_med=float(np.nanmedian(np.concatenate([np.abs(r["_rad"]) for r in rows]))) if "_rad" in rows[0] else None,
                    rad_p90=float(np.nanpercentile(np.concatenate([np.abs(r["_rad"]) for r in rows]), 90)) if "_rad" in rows[0] else None,
                    rad_face_med=float(np.nanmedian(np.concatenate([np.abs(r["_radf"]) for r in rows]))) if "_radf" in rows[0] else None,
                    rad_face_p90=float(np.nanpercentile(np.concatenate([np.abs(r["_radf"]) for r in rows]), 90)) if "_radf" in rows[0] else None,
                    n=len(rows))
    return agg(None)


def ring_model_rec(V, T, zs, M):
    """任一網格（例：模型 m00、真網格本身）用同樣的層與點數取外包絡 → 跟切面重建一樣的資料結構（算半徑誤差的基準）"""
    sl = Slicer(V, T)
    P = []
    zk = []
    for z in zs:
        rg = ring_of_mesh(sl, float(z), M)
        if rg is None: continue
        P.append(np.c_[rg["R"], np.full(M, z)]); zk.append(z)
    return dict(P=np.array(P), zs=np.array(zk))


def apply_par(args):
    for kv in args.get("par", "").split(","):
        if "=" in kv:
            k, v = kv.split("="); PAR[k] = type(PAR[k])(v) if k in PAR and not isinstance(PAR[k], str) else v


def cmd_gt(args):
    apply_par(args)
    tag = args.get("tag", "")
    truth = jload(os.path.join(GTW, "truth.json"))
    tmpl = make_template(truth, "m00")
    sets = args.get("set", "test,tune").split(",")
    scens = args.get("scen", "exact,real,nod6").split(",")
    reps = int(args.get("reps", 2))
    heads = (HEADS_TEST if "test" in sets else []) + (HEADS_TUNE if "tune" in sets else [])
    res = dict(cases=[], par=dict(PAR, levels=LEVELS, M=128, dz=2.0))
    t0 = time.time()
    per = {}
    for h in heads:
        H = load_head(h); cache = {}
        pts = truth["heads"][h]["points"]
        Vsk = H["V"][np.unique(H["Tskin"])]
        zlo, zhi = pts["me"][2] - 15, Vsk[:, 2].max() - 3
        facev = Vsk[(Vsk[:, 1] > 100) & (Vsk[:, 2] > pts["me"][2]) & (Vsk[:, 2] < pts["g"][2] + 25)]
        # 模型（直接用 ICT 中性 m00，不量）
        mm = metrics(model_aligned(truth, tmpl, h), tmpl["T"], h, truth, cache)
        for n in FIXED + MIDLINE:     # 模型的點＝ICT 中性頭同名真值點（兩眼角中點已對齊）；跟點深度工具「模型」欄同定義（但沒做 gauge 相似對齊）
            mm[n] = float(_mpt(truth, h, n) - truth["heads"][h]["points"][n][1])
        zs_ref = np.arange(zhi, zlo, -2.0)
        mrec = ring_model_rec(model_aligned(truth, tmpl, h), tmpl["T"], zs_ref, 128)
        mm["_rad"], _ = radial_err(mrec, Vsk, zlo, zhi); mm["_radf"], _ = radial_err(mrec, facev, zlo, zhi)
        # 理想（真網格自己的切面外包絡：切面表示法本身的下限）
        orec = ring_model_rec(H["V"], H["Tall"], zs_ref, 128)
        Vo, Fo = loft(orec["P"])
        om = metrics(Vo, Fo, h, truth, cache)
        om["_rad"], _ = radial_err(orec, Vsk, zlo, zhi); om["_radf"], _ = radial_err(orec, facev, zlo, zhi)
        per.setdefault(("model", h), []).append(mm); per.setdefault(("oracle", h), []).append(om)
        for sc in scens:
            for rep in range(reps if sc != "exact" else 1):
                for lv, (dz, M) in LEVELS.items():
                    rec, _ = gt_case(h, truth, tmpl, sc, rep, M=M, dz=dz)
                    m = metrics(rec["V"], rec["F"], h, truth, cache)
                    m["_rad"], _ = radial_err(rec, Vsk, zlo, zhi); m["_radf"], _ = radial_err(rec, facev, zlo, zhi)
                    per.setdefault(("%s_%s" % (sc, lv), h), []).append(m)
                    res["cases"].append(dict(head=h, scen=sc, rep=rep, level=lv, sg=rec["sg"],
                                             pts={n: m[n] for n in FIXED + MIDLINE}, surf=m["_surf"], prof=m["_prof"],
                                             rad_med=float(np.nanmedian(np.abs(m["_rad"]))), rad_p90=float(np.nanpercentile(np.abs(m["_rad"]), 90))))
        print("  %s 完成（%.0f s）" % (h, time.time() - t0), flush=True)
    keys = sorted({k for k, _ in per})
    lines = []
    summ = {}
    for st, hs in (("test", HEADS_TEST), ("tune", HEADS_TUNE)):
        if not any(h in heads for h in hs): continue
        lines.append("== %s（%s）==" % ("驗收組" if st == "test" else "調整組", ",".join(hs)))
        lines.append("%-12s %7s %7s %7s %7s %8s %8s %8s %8s %8s %8s %8s %8s" % ("設定", "固定中", "固定P90", "中線RMS", "中線P90", "臉面RMS", "臉面中", "臉面P90", "剖面RMS",
                                                                          "全頭中", "全頭P90", "臉頂點中", "臉頂點P90"))
        for k in keys:
            rows = [r for h in hs for r in per.get((k, h), [])]
            if not rows: continue
            s = summarize(rows); summ["%s/%s" % (st, k)] = s
            lines.append("%-12s %7.2f %7.2f %7.2f %7.2f %8.2f %8.2f %8.2f %8.2f %8.2f %8.2f %8.2f %8.2f" % (
                k, s["fixed_med"], s["fixed_p90"], s["mid_rms"], s["mid_p90"], s["surf_rms"], s["surf_med"], s["surf_p90"], s["prof_rms"],
                s["rad_med"], s["rad_p90"], s["rad_face_med"], s["rad_face_p90"]))
        # 每點（驗收組 real_L2）
        rows = [r for h in hs for r in per.get(("real_L2", h), [])]
        if rows:
            lines.append("  每點 real_L2 |ΔY| 平均： " + "  ".join("%s %.1f" % (n, np.nanmean([abs(r[n]) for r in rows])) for n in FIXED + MIDLINE))
        rows = [r for h in hs for r in per.get(("model", h), [])]
        if rows:
            lines.append("  每點 模型   |ΔY| 平均： " + "  ".join("%s %.1f" % (n, np.nanmean([abs(r[n]) for r in rows])) for n in FIXED + MIDLINE))
    txt = "\n".join(lines)
    print(txt)
    os.makedirs(os.path.join(OUT, "gt"), exist_ok=True)
    open(os.path.join(OUT, "gt", "gt_eval%s.txt" % tag), "w", encoding="utf-8").write("PAR %s\n" % json.dumps(PAR) + txt + "\n")
    jsave(dict(summary=summ, cases=res["cases"], par=dict(PAR)), os.path.join(OUT, "gt", "gt_eval%s.json" % tag))


# ---------------------------------------------------------------------------------------------
# 6. 主角
# ---------------------------------------------------------------------------------------------
HERO_PHOTOS = dict(front="assets/concept/characters-v5/photo/01-hero-photo-front.jpg", side="assets/concept/characters-v5/photo/01-hero-photo-sideR.jpg")
HAIR_LUM = 70.0      # 剪影邊緣往內 12 px 平均亮度低於這個＝頭髮（主角黑髮）→ 這層不量，用模板補
HAIR_MM = 6.0        # 側面剪影頭頂是頭髮：頭頂＝剪影最高點往下 6 mm（服貼油頭；假設）


def hero_inputs():
    cams = jload(os.path.join(CHARS, "face_pointdepth", "out", "r02", "cameras.json"))
    P = jload(os.path.join(CHARS, "face_pointdepth", "out", "r02", "points.json"))["points"]
    pts = {p["name"]: np.array(p["final_xyz_mm"]) for p in P}
    def cam(v):
        c = cams[v]; return dict(R=c["R"], s=c["s_px_per_mm"], t=c["t"])
    imgs = {v: np.asarray(Image.open(os.path.join(ROOT, HERO_PHOTOS[v])).convert("RGB")).astype(float) for v in ("front", "side")}
    bg = {v: np.median(np.concatenate([imgs[v][:40, :40].reshape(-1, 3), imgs[v][:40, -40:].reshape(-1, 3)]), 0) for v in imgs}
    return cams, cam, pts, imgs, bg


def hero_measure():
    """主角照片的剪影量測＋可信範圍：
    正面寬：只用眼睛高度 +8 mm 以下（再上面兩側是頭髮）、下巴 me 下 30 mm 以上（再下是衣服）；耳朵段由 slice_head 自動排除。
    側面前緣：只用髮際線以下（眼睛上方 25 mm 起往上找第一段連續頭髮）；後腦整片頭髮 → 全部用模板。"""
    cams, cam, pts, imgs, bg = hero_inputs()
    Fm = measure_front(imgs["front"], bg["front"], cam("front"), hair_lum=HAIR_LUM)
    Sm = measure_side(imgs["side"], bg["side"], cam("side"), hair_lum=HAIR_LUM)
    eye = float(np.mean([pts[n][2] for n in ("eye_out_R", "eye_in_R", "eye_in_L", "eye_out_L")]))
    me_z = float(pts["pg"][2]) - 13.0
    for k, zk in (("okR", "zR"), ("okL", "zL")):
        Fm[k] = (Fm[zk] < eye + 8) & (Fm[zk] > me_z - 30)
    zF, hair = Sm["zF"], ~Sm["okF"]
    cand = zF[(zF > eye + 25) & hair]
    # 連續 2 mm 以上都是頭髮才算髮際線
    hl = None
    for z0 in np.sort(cand):
        seg = (zF >= z0) & (zF <= z0 + 2.0)
        if seg.any() and hair[seg].mean() > 0.9: hl = float(z0); break
    hl = hl if hl is not None else eye + 60
    Sm["okF"] = (zF < hl - 1.0) & (zF > me_z - 30)
    Sm["okB"][:] = False
    top = float(Sm["z"][-1]) - HAIR_MM
    return cams, cam, pts, imgs, bg, Fm, Sm, me_z, top, hl


def cmd_hero(args):
    apply_par(args)
    truth = jload(os.path.join(GTW, "truth.json"))
    tmpl = make_template(truth, "m00")
    PAR["ring_zsmooth"] = HERO_RING_SMOOTH
    cams, cam, pts, imgs, bg, Fm, Sm, me_z, top, hl = hero_measure()
    print("髮際線（側面前緣）z=%.1f、頭頂 z=%.1f" % (hl, top))
    anc = head_anchors(pts, top)
    out = {}
    for lv, (dz, M) in LEVELS.items():
        rec = slice_head(tmpl, dict(front=Fm, side=Sm), anc, top, me_z - PAR["z_bot_below_me"], dz, M, keep=True)
        out[lv] = rec
        np.savez_compressed(os.path.join(OUT, "hero_%s.npz" % lv), V=rec["V"], T=rec["F"], TP=np.array(["face"] * len(rec["F"])),
                            P=rec["P"], zs=rec["zs"])
        write_glb(os.path.join(OUT, "01-hero_slice_%s.glb" % lv), rec["V"] / 1000.0 + np.array([0, 0, EYE_SHIFT]), rec["F"])
        print("%s：%d 層 × %d 點 → %d 頂點 %d 面，整體寬度比 sg=%.3f" % (lv, len(rec["zs"]), M, len(rec["V"]), len(rec["F"]), rec["sg"]))
    L2 = out["L2"]
    nm = sum(1 for l in L2["layers"] if l["meas"]["xR"] is not None)
    nf = sum(1 for l in L2["layers"] if l["meas"]["yF"] is not None)
    info = dict(top=top, anchors=anc, sg=L2["sg"], n_layers=len(L2["layers"]), n_width_meas=nm, n_front_meas=nf,
                z_range=[float(L2["zs"].min()), float(L2["zs"].max())],
                layers=[dict((k, v) for k, v in l.items() if k != "tmpl_norm") for l in L2["layers"]])
    jsave(info, os.path.join(OUT, "hero_layers.json"))
    # 跟點深度工具的 3D 點比（主角沒有標準答案，只看兩個方法是否一致）
    V, F = L2["V"], L2["F"]
    lines = ["主角切面頭 vs 點深度工具 r02 解出的點（ΔY＝切面頭表面 − 工具點，mm；兩者都不是真值）"]
    for n in FIXED + MIDLINE:
        if n not in pts: continue
        p = pts[n]; ys = y_hits(V, F, p[0], p[2])
        if len(ys): lines.append("  %-11s %+6.1f" % (n, ys[np.argmin(np.abs(ys - p[1]))] - p[1]))
    lines.append("錨點 z：" + "  ".join("%s %.1f" % (k, v) for k, v in anc.items()))
    lines.append("量到寬度的層 %d／%d、量到前緣的層 %d／%d；整體寬度比 %.3f（相對 ICT 中性頭）" % (nm, len(L2["layers"]), nf, len(L2["layers"]), L2["sg"]))
    open(os.path.join(OUT, "hero_vs_pointdepth.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines))


EYE_SHIFT = 0.0   # GLB 用英雄座標（m），跟點深度工具的低多邊形一樣，不另外位移


def write_glb(path, V, F):
    """最簡 GLB（只有位置＋索引，平滑法線讓檢視器自己算）"""
    V = np.asarray(V, np.float32); F = np.asarray(F, np.uint32)
    # glTF：+Y 上、+Z 前 → 英雄（+X 右、+Y 前、+Z 上）轉成 (x, z, -y)?? 依 Blender 匯入慣例：glTF (x, y, z) = Blender (x, z, -y)
    Vg = np.stack([V[:, 0], V[:, 2], -V[:, 1]], 1).astype(np.float32)
    vb = Vg.tobytes(); ib = F.reshape(-1).tobytes()
    pad = lambda b, c=b"\x00": b + c * ((4 - len(b) % 4) % 4)
    bin_ = pad(vb) + pad(ib)
    gl = {"asset": {"version": "2.0", "generator": "face_slice.py"},
          "scenes": [{"nodes": [0]}], "scene": 0, "nodes": [{"mesh": 0, "name": "slice_head"}],
          "meshes": [{"name": "slice_head", "primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
          "buffers": [{"byteLength": len(bin_)}],
          "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(vb), "target": 34962},
                          {"buffer": 0, "byteOffset": len(pad(vb)), "byteLength": len(ib), "target": 34963}],
          "accessors": [{"bufferView": 0, "componentType": 5126, "count": len(Vg), "type": "VEC3",
                         "min": Vg.min(0).tolist(), "max": Vg.max(0).tolist()},
                        {"bufferView": 1, "componentType": 5125, "count": int(F.size), "type": "SCALAR"}]}
    js = pad(json.dumps(gl).encode(), b" ")
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(bin_)))
        f.write(struct.pack("<II", len(js), 0x4E4F534A)); f.write(js)
        f.write(struct.pack("<II", len(bin_), 0x004E4942)); f.write(bin_)


# ---------------------------------------------------------------------------------------------
# 7. 圖
# ---------------------------------------------------------------------------------------------
def cam_basis(az, el):
    a, e = math.radians(az), math.radians(el)
    d = np.array([math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)])     # 目標 → 相機
    f = -d; r = np.cross(f, [0, 0, 1.0]); r /= np.linalg.norm(r); up = np.cross(r, f)
    return d, r, up


def render_mesh(V, F, az, el, size, ctr, scale, col=(205, 160, 135), wire=None, bg=(236, 236, 238), flat=True):
    """PIL 軟體算圖：正交、畫家演算法、Lambert（光從左前上）"""
    d, r, up = cam_basis(az, el)
    P = V - ctr
    u = P @ r * scale + size[0] / 2; v = -(P @ up) * scale + size[1] / 2; dep = P @ d
    n = face_normals(V, F)
    vis = (n @ d) > 0
    L = d * 0.8 + up * 0.45 - r * 0.35; L /= np.linalg.norm(L)        # 光從相機左上
    sh = 0.42 + 0.58 * np.clip(n @ L, 0, 1)
    order = np.argsort(dep[F].mean(1))
    im = Image.new("RGB", size, bg); dr = ImageDraw.Draw(im)
    for i in order:
        if not vis[i]: continue
        f = F[i]; pts = list(zip(u[f], v[f]))
        c = tuple(int(min(255, x * sh[i])) for x in col)
        dr.polygon(pts, fill=c, outline=(wire if wire else None))
    return im


def ring_colors(n):
    import colorsys
    return [tuple(int(255 * x) for x in colorsys.hsv_to_rgb(0.75 * k / max(n - 1, 1), 0.75, 0.85)) for k in range(n)]


def draw_rings_oblique(P, size, az, el, ctr, scale, cols, bg=(250, 250, 250), width=2, dots=True):
    d, r, up = cam_basis(az, el)
    im = Image.new("RGB", size, bg); dr = ImageDraw.Draw(im)
    order = np.argsort([(P[i] - ctr).mean(0) @ d for i in range(len(P))])
    for i in order:
        Q = P[i] - ctr
        u = Q @ r * scale + size[0] / 2; v = -(Q @ up) * scale + size[1] / 2
        pts = list(zip(u, v)) + [(u[0], v[0])]
        dr.line(pts, fill=cols[i], width=width)
        if dots:
            for a, b in zip(u, v): dr.ellipse([a - 2, b - 2, a + 2, b + 2], fill=cols[i])
    return im


def label(im, txt, sub=None, sz=24):
    dr = ImageDraw.Draw(im)
    dr.rectangle([0, 0, im.size[0], 34 if not sub else 60], fill=(255, 255, 255))
    dr.text((10, 4), txt, fill=(20, 20, 20), font=font(sz))
    if sub: dr.text((10, 34), sub, fill=(90, 90, 90), font=font(17))
    return im


def photo_panel(img, cam, rec, meas, view, size, box):
    """照片裁切＋每層水平切線＋量到（綠）／補的（橘）邊界點"""
    im = Image.fromarray(img.astype(np.uint8)).crop(box).resize(size, Image.LANCZOS)
    sx = size[0] / (box[2] - box[0]); sy = size[1] / (box[3] - box[1])
    dr = ImageDraw.Draw(im)
    cols = ring_colors(len(rec["layers"]))
    for i, l in enumerate(rec["layers"]):
        z = l["z"]
        if view == "front":
            a = np.array([l["used"]["xR"], 100, z]); b = np.array([l["used"]["xL"], 100, z]); ma = l["meas"]["xR"]; mb = l["meas"]["xL"]
        else:
            a = np.array([0, l["used"]["yF"], z]); b = np.array([0, l["used"]["yB"], z]); ma = l["meas"]["yF"]; mb = l["meas"]["yB"]
        q = project(cam, np.vstack([a, b]))
        q[:, 0] = (q[:, 0] - box[0]) * sx; q[:, 1] = (q[:, 1] - box[1]) * sy
        dr.line([tuple(q[0]), tuple(q[1])], fill=cols[i] + (0,), width=1)
        for k, m in ((0, ma), (1, mb)):
            c = (30, 190, 60) if m is not None else (255, 140, 0)
            dr.ellipse([q[k, 0] - 3.5, q[k, 1] - 3.5, q[k, 0] + 3.5, q[k, 1] + 3.5], fill=c, outline=(0, 0, 0))
    return im


def topview(rings, size, scale, ctr, cols, bg=(250, 250, 250), width=2, grid=True):
    im = Image.new("RGB", size, bg); dr = ImageDraw.Draw(im)
    if grid:
        for g in range(-150, 151, 25):
            x = size[0] / 2 + g * scale; y = size[1] / 2 - g * scale
            dr.line([(x, 0), (x, size[1])], fill=(228, 228, 228)); dr.line([(0, y), (size[0], y)], fill=(228, 228, 228))
    for R, c in zip(rings, cols):
        u = size[0] / 2 - (R[:, 0] - ctr[0]) * scale; v = size[1] / 2 - (R[:, 1] - ctr[1]) * scale   # 俯視：臉（+Y）朝上，角色右在畫面左
        dr.line(list(zip(u, v)) + [(u[0], v[0])], fill=c, width=width)
    return im


def cmd_figs(args):
    apply_par(args)
    web = args.get("web", WEB)
    truth = jload(os.path.join(GTW, "truth.json"))
    tmpl = make_template(truth, "m00")
    rz0 = PAR["ring_zsmooth"]; PAR["ring_zsmooth"] = HERO_RING_SMOOTH
    cams, cam, pts, imgs, bg, Fm, Sm, me_z, top, hl = hero_measure()
    anc = head_anchors(pts, top)
    R1 = slice_head(tmpl, dict(front=Fm, side=Sm), anc, top, me_z - PAR["z_bot_below_me"], 8.0, 32, keep=True)
    R2 = slice_head(tmpl, dict(front=Fm, side=Sm), anc, top, me_z - PAR["z_bot_below_me"], 2.0, 128, keep=True)
    n1 = len(R1["layers"]); cols = ring_colors(n1)
    ctr = np.array([0.0, 120.0, 1590.0])
    # ---- slice_layers.jpg ----
    S1 = (375, 375)
    cf, cs = cam("front"), cam("side")
    qf = project(cf, np.array([[0, 100, 1600.0]]))[0]; qs = project(cs, np.array([[0, 60, 1600.0]]))[0]
    hb = 150 * cf["s"]; A = photo_panel(imgs["front"], cf, R1, None, "front", S1, (int(qf[0] - hb), int(qf[1] - hb), int(qf[0] + hb), int(qf[1] + hb)))
    hb = 150 * cs["s"]; B = photo_panel(imgs["side"], cs, R1, None, "side", S1, (int(qs[0] - hb), int(qs[1] - hb), int(qs[0] + hb), int(qs[1] + hb)))
    label(A, "① 正面照：每層量左右寬", "綠＝量到　橘＝頭髮／耳朵，用模板補")
    label(B, "② 側面照：每層量最前、最後", "綠＝量到　橘＝後腦是頭髮，用模板補")
    C = Image.new("RGB", S1, (250, 250, 250)); dr = ImageDraw.Draw(C)
    for i, l in enumerate(R1["layers"]):
        tn = l["tmpl_norm"]
        u = S1[0] / 2 - tn[:, 0] * 150; v = S1[1] * 0.85 - tn[:, 1] * 260
        dr.line(list(zip(u, v)) + [(u[0], v[0])], fill=cols[i], width=2)
    label(C, "③ 標準切面形狀（ICT 中性頭）", "每層正規化：寬 -1～1、後→前 0～1")
    D = topview([R1["P"][i] for i in range(n1)], S1, 1.45, ctr, cols)
    label(D, "④ 主角每層切面（俯視疊圖）", "上＝臉前方；顏色＝高度（紅＝頭頂 → 紫＝脖子）")
    S2 = (500, 500)
    E = draw_rings_oblique(R1["P"], S2, 35, 25, ctr, 1.85, cols)
    label(E, "⑤ 一排一排疊起來（%d 層 × 32 點）" % n1, "每 8 mm 一層，每層同樣 32 點")
    Fp = render_mesh(R1["V"], R1["F"], 35, 10, S2, ctr, 1.85, wire=(120, 90, 80))
    label(Fp, "⑥ 上下層串起來：低多邊形", "%d 頂點、%d 三角面" % (len(R1["V"]), len(R1["F"])))
    G = render_mesh(R2["V"], R2["F"], 35, 10, S2, ctr, 1.85)
    label(G, "⑦ 細分：每 2 mm 一層 × 128 點", "%d 層、%d 頂點" % (len(R2["layers"]), len(R2["V"])))
    W = Image.new("RGB", (1500, 375 + 500), (255, 255, 255))
    for k, im in enumerate((A, B, C, D)): W.paste(im, (k * 375, 0))
    for k, im in enumerate((E, Fp, G)): W.paste(im, (k * 500, 375))
    dr = ImageDraw.Draw(W)
    for k in range(1, 4): dr.line([(k * 375, 0), (k * 375, 375)], fill=(255, 255, 255), width=3)
    for k in range(1, 3): dr.line([(k * 500, 375), (k * 500, 875)], fill=(255, 255, 255), width=3)
    dr.line([(0, 375), (1500, 375)], fill=(255, 255, 255), width=3)
    os.makedirs(OUT, exist_ok=True)
    W.save(os.path.join(OUT, "slice_layers.jpg"), quality=85)
    if web: W.save(os.path.join(web, "slice_layers.jpg"), quality=85)
    # ---- 每層切面圖（face_slice/hero_layers_grid.png）----
    cw = 250; ncol = 6; nrow = int(math.ceil(n1 / ncol))
    Gd = Image.new("RGB", (cw * ncol, cw * nrow), (255, 255, 255))
    f14 = font(14)
    for i, l in enumerate(R1["layers"]):
        cell = Image.new("RGB", (cw, cw), (250, 250, 250)); dr = ImageDraw.Draw(cell)
        R = R1["P"][i]
        sc = 0.95; c2 = np.array([0.0, 60.0])
        def uv(x, y): return cw / 2 - (x - c2[0]) * sc, cw / 2 + 10 - (y - c2[1]) * sc
        pts_ = [uv(x, y) for x, y in R[:, :2]]
        dr.line(pts_ + [pts_[0]], fill=cols[i], width=2)
        for x, y in R[:, :2]:
            a, b = uv(x, y); dr.ellipse([a - 2, b - 2, a + 2, b + 2], fill=cols[i])
        u_ = l["used"]; m_ = l["meas"]
        for key, (x, y) in (("xR", (u_["xR"], None)), ("xL", (u_["xL"], None)), ("yF", (None, u_["yF"])), ("yB", (None, u_["yB"]))):
            c = (30, 170, 60) if m_[key] is not None else (255, 140, 0)
            if x is not None:
                a, _ = uv(x, 0); dr.line([(a, 20), (a, cw - 5)], fill=c, width=1)
            else:
                _, b = uv(0, y); dr.line([(5, b), (cw - 5, b)], fill=c, width=1)
        dr.text((6, 3), "z=%.0f mm（第 %d 層）" % (l["z"], i + 1), fill=(30, 30, 30), font=f14)
        Gd.paste(cell, ((i % ncol) * cw, (i // ncol) * cw))
    Gd.save(os.path.join(OUT, "hero_layers_grid.png"))
    # 側面疊層（每層的高度、前後點）與俯視圖單獨存
    D.save(os.path.join(OUT, "hero_topview.png")); E.save(os.path.join(OUT, "hero_stack_oblique.png"))
    print("存 slice_layers.jpg、hero_layers_grid.png")
    # ---- slice_gt.jpg ----（驗證用的設定：不平滑）
    PAR["ring_zsmooth"] = rz0
    fig_gt(truth, tmpl, web)


def err_img(err, roi, xs, zs, box, size, lim=6.0):
    """正面深度誤差（重建 − 真，mm）→ 藍白紅；框外灰"""
    x0, x1, z0, z1 = box
    j = (xs >= x0) & (xs <= x1); i = (zs >= z0) & (zs <= z1)
    E = err[np.ix_(i, j)]; Rr = roi[np.ix_(i, j)]
    t = np.clip(E / lim, -1, 1)
    rgb = np.zeros(E.shape + (3,))
    pos = t > 0
    rgb[..., 0] = np.where(pos, 1.0, 1 + t); rgb[..., 1] = 1 - np.abs(t); rgb[..., 2] = np.where(pos, 1 - t, 1.0)
    rgb = (rgb * 255)
    rgb[~Rr] = (215, 215, 215)
    rgb = rgb[::-1, ::-1]                                     # 上＝高；角色右在畫面左
    return Image.fromarray(rgb.astype(np.uint8)).resize(size, Image.NEAREST)


def fig_gt(truth, tmpl, web):
    js = jload(os.path.join(OUT, "gt", "gt_eval_final.json")) if os.path.exists(os.path.join(OUT, "gt", "gt_eval_final.json")) else None
    P = 330; LW = 160; heads = HEADS_TEST
    W = Image.new("RGB", (LW + 4 * P + 20, 110 + P * len(heads) + 60), (255, 255, 255)); dr = ImageDraw.Draw(W)
    f26, f18, f15 = font(26), font(18), font(15)
    dr.text((12, 8), "標準答案驗證：ICT 驗收頭 v01～v04 的正面＋側面算圖 → 切面法重建 → 跟真網格比", fill=(20, 20, 20), font=f26)
    if js:
        s = js["summary"]; a = s.get("test/real_L2"); m = s.get("test/model")
        if a and m:
            dr.text((12, 46), "切面法（真實雜訊）：臉面深度 RMS %.1f mm（中位 %.1f、P90 %.1f）｜中線剖面 %.1f｜中線點 RMS %.1f｜固定點 中位 %.1f／P90 %.1f mm"
                    % (a["surf_rms"], a["surf_med"], a["surf_p90"], a["prof_rms"], a["mid_rms"], a["fixed_med"], a["fixed_p90"]), fill=(30, 30, 30), font=f18)
            dr.text((12, 72), "直接用模型（ICT 中性頭）：中線剖面 %.1f｜中線點 RMS %.1f｜固定點 中位 %.1f／P90 %.1f mm" % (m["prof_rms"], m["mid_rms"], m["fixed_med"], m["fixed_p90"]),
                    fill=(90, 90, 90), font=f18)
    heads_lab = ("正面深度誤差：切面法", "正面深度誤差：模型（不量）", "側面中線剖面", "俯視切面（眼／鼻／嘴）")
    for j, t in enumerate(heads_lab):
        dr.text((LW + j * P + 10, 98 - 0), t, fill=(40, 40, 40), font=f18)
    y0 = 122
    for r, h in enumerate(heads):
        rec, ms = gt_case(h, truth, tmpl, "real", 0, M=128, dz=2.0)
        cache = {}
        mr = metrics(rec["V"], rec["F"], h, truth, cache)
        mm = metrics(model_aligned(truth, tmpl, h), tmpl["T"], h, truth, cache)
        xs, zs, Dt = cache["xs"], cache["zs"], cache["Dt"]
        pts = truth["heads"][h]["points"]
        box = (-55, 55, pts["pg"][2] - 12, pts["g"][2] + 25)
        sz = (P - 10, P - 10)
        W.paste(err_img(mr["_D"] - Dt, mr["_roi"], xs, zs, box, sz), (LW + 5, y0 + r * P))
        W.paste(err_img(mm["_D"] - Dt, mm["_roi"], xs, zs, box, sz), (LW + P + 5, y0 + r * P))
        dr.text((LW + 12, y0 + r * P + P - 34), "RMS %.1f mm" % mr["_surf"]["rms"], fill=(0, 0, 0), font=f15)
        dr.text((LW + P + 12, y0 + r * P + P - 34), "RMS %.1f mm" % mm["_surf"]["rms"], fill=(0, 0, 0), font=f15)
        # 側面剖面
        pim = Image.new("RGB", sz, (250, 250, 250)); pd = ImageDraw.Draw(pim)
        band = np.abs(xs) <= 3.0
        with np.errstate(all="ignore"):
            pt = np.nanmax(Dt[:, band], 1); pr = np.nanmax(mr["_D"][:, band], 1); pm = np.nanmax(mm["_D"][:, band], 1)
        zc = (box[2] + box[3]) / 2; sc = (P - 20) / (box[3] - box[2])
        for prof, c, w in ((pm, (150, 150, 150), 2), (pt, (0, 0, 0), 3), (pr, (220, 60, 40), 2)):
            ok = np.isfinite(prof) & (zs > box[2]) & (zs < box[3])
            q = [((y - 150) * sc + sz[0] * 0.55, sz[1] / 2 - (z - zc) * sc) for y, z in zip(prof[ok], zs[ok])]
            for a, b in zip(q[:-1], q[1:]):
                if abs(a[1] - b[1]) < 3: pd.line([a, b], fill=c, width=w)
        pd.text((8, 6), "黑＝真　紅＝切面法　灰＝模型", fill=(40, 40, 40), font=f15)
        pd.text((8, sz[1] - 24), "剖面 RMS 切面 %.1f／模型 %.1f" % (mr["_prof"], mm["_prof"]), fill=(40, 40, 40), font=f15)
        W.paste(pim, (LW + 2 * P + 5, y0 + r * P))
        # 俯視三層
        tim = Image.new("RGB", sz, (250, 250, 250)); td = ImageDraw.Draw(tim)
        H = load_head(h); slt = Slicer(H["V"], H["Tall"])
        eye = np.mean([pts[n][2] for n in ("eye_out_R", "eye_in_R", "eye_in_L", "eye_out_L")])
        for z, c in ((eye, (60, 90, 200)), (pts["prn"][2], (40, 150, 60)), (pts["sto"][2], (200, 60, 40))):
            rt = ring_of_mesh(slt, z, 128)
            i = int(np.argmin(np.abs(rec["zs"] - z))); Rr = rec["P"][i]
            for R, col, w in ((rt["R"], (0, 0, 0), 3), (Rr[:, :2], c, 2)):
                q = [(sz[0] / 2 - x * 1.25, sz[1] / 2 + 15 - (y - 60) * 1.25) for x, y in R]
                td.line(q + [q[0]], fill=col, width=w)
        td.text((8, 6), "黑＝真　彩＝切面法（藍眼 綠鼻 紅嘴）", fill=(40, 40, 40), font=f15)
        W.paste(tim, (LW + 3 * P + 5, y0 + r * P))
        dr.text((14, y0 + r * P + P // 2 - 30), "驗收頭 " + h, fill=(20, 20, 20), font=f26)
        dr.text((14, y0 + r * P + P // 2 + 6), "（調整時沒看）", fill=(110, 110, 110), font=f15)
    # 色條
    yb = y0 + len(heads) * P + 10
    for k in range(300):
        t = (k / 299) * 2 - 1
        c = (255, int(255 * (1 - t)), int(255 * (1 - t))) if t > 0 else (int(255 * (1 + t)), int(255 * (1 + t)), 255)
        dr.line([(LW + 5 + k, yb), (LW + 5 + k, yb + 18)], fill=c)
    dr.text((LW + 315, yb - 2), "-6 mm（重建比真的凹）… 0 … +6 mm（重建比真的凸）；灰＝不比的區域（眼裂、口裂、框外）", fill=(40, 40, 40), font=f15)
    Wd = W.resize((1500, int(W.size[1] * 1500 / W.size[0])), Image.LANCZOS)
    Wd.save(os.path.join(OUT, "slice_gt.jpg"), quality=85)
    if web: Wd.save(os.path.join(web, "slice_gt.jpg"), quality=85)
    print("存 slice_gt.jpg", Wd.size)


def cmd_skin(args):
    """Blender 算好的 slice__<row>__<view>.png → slice_skin.jpg（每排三視角）"""
    src = args.get("src", os.path.join(OUT, "renders")); web = args.get("web", WEB)
    rows = [("a", "切面頭（細：2 mm × 128 點）"), ("b", "切面頭（低多邊形：8 mm × 32 點）")]
    rows = [r for r in rows if os.path.exists(os.path.join(src, "slice__%s__front.png" % r[0]))]
    S = 500; BGC = (186, 186, 188)
    W = Image.new("RGB", (S * 3, S * len(rows)), BGC); dr = ImageDraw.Draw(W)
    for i, (r, lab) in enumerate(rows):
        for j, (v, vl) in enumerate((("front", "正面"), ("q34", "3/4"), ("side", "側面"))):
            im = Image.open(os.path.join(src, "slice__%s__%s.png" % (r, v))).convert("RGBA").resize((S, S), Image.LANCZOS)
            b = Image.new("RGB", (S, S), BGC); b.paste(im, mask=im.split()[3]); W.paste(b, (j * S, i * S))
            dr.text((j * S + 12, i * S + 10), vl, fill=(40, 40, 40), font=font(18))
        dr.text((12, i * S + S - 36), lab, fill=(20, 20, 20), font=font(22))
    W.save(os.path.join(OUT, "slice_skin.jpg"), quality=85)
    if web: W.save(os.path.join(web, "slice_skin.jpg"), quality=85)
    print("存 slice_skin.jpg", W.size)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    a = {}
    it = iter(sys.argv[2:])
    for k in it:
        if k.startswith("--"): a[k[2:]] = next(it)
    if cmd == "gt": cmd_gt(a)
    elif cmd == "hero": cmd_hero(a)
    elif cmd == "figs": cmd_figs(a)
    elif cmd == "skin": cmd_skin(a)
    else:
        print(open(__file__, encoding="utf-8").read().split("import os")[0])
