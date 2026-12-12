# -*- coding: utf-8 -*-
# 《符文劍》模型評分基準：概念圖 vs 3D 算圖（說明、分數解讀見同資料夾 README.md）
#
# 同一套指令（DGX 容器內，工作目錄＝專案副本根目錄；本機請用 dgx.sh 包好的版本）：
#   python3 assets/models/bench/bench_score.py run <選擇> [--tag 方法名] [--glb 新模型檔] [--model-dir 新模型資料夾] [--jobs N]
#   python3 assets/models/bench/bench_score.py fit <選擇> [--force]      # 只有建基準時用：搜尋參考視角 → views.json
#   python3 assets/models/bench/bench_score.py report [--tag baseline]   # 由 results/<tag>/entries/*.json 產生 BASELINE.md／SCORES.md
#   python3 assets/models/bench/bench_score.py compare <tagA> <tagB>     # 兩個方法逐模型比較
#   python3 assets/models/bench/bench_score.py list
#   <選擇>：all｜monsters｜chars｜scenes｜id,id,...（id 見 bench_refs.json）
# Blender 內部模式（程式自己呼叫，不用手動跑）：blender -b --factory-startup --python bench_score.py -- _blender <job.json>
import os, sys, json, math, time, glob, subprocess, traceback
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
try:
    import bpy
    from mathutils import Vector
except ImportError:
    bpy = None

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
REFDIR, RESDIR, IMGDIR = os.path.join(HERE, "ref"), os.path.join(HERE, "results"), os.path.join(HERE, "img")
VIEWS = os.path.join(HERE, "views.json")
BENCH_VERSION = "bench-1"
CRE_RES = 512                 # 怪物算圖解析度（正方形）
AN_H, AN_M = 256, 48          # 怪物分析畫布：概念圖物體外框高度＝256 px（＝100%），四周留 48 px
SCN_W, SCN_H = 768, 432       # 場景算圖
SA_W, SA_H = 384, 216         # 場景分析解析度
FIT_W, FIT_H = 96, 54         # 場景視角搜尋用的深度圖解析度
SAMPLES = {"creature": 128, "scene": 96}   # 這個 Blender 版本沒有 OIDN 降噪 → 不降噪、取樣多一點


# ======================================================================= 共用數學
def nrm(v):
    v = np.asarray(v, float); return v / (np.linalg.norm(v) + 1e-12)


def look_basis(loc, target):
    f = nrm(np.subtract(target, loc)); r = np.cross(f, [0, 0, 1.0])
    r = nrm(r) if np.linalg.norm(r) > 1e-6 else np.array([1.0, 0, 0]); u = np.cross(r, f)
    return f, r, u


def project(P, loc, target, lens, W, H):
    """Blender 相機（sensor 36 mm、水平對齊）的投影：回傳像素 x, y 與深度 z。"""
    f, r, u = look_basis(loc, target); d = np.asarray(P, float) - loc
    x, y, z = d @ r, d @ u, d @ f; t = 18.0 / lens; zz = np.maximum(z, 1e-6)
    return (x / zz / t + 1) * W / 2, (1 - y / zz / (t * H / W)) * H / 2, z


def dir_yp(yaw, pitch):   # yaw 0＝看 +Y（怪物面向 -Y，所以 yaw 0 看到正面），正值往左轉；pitch 正＝往上看
    y, p = math.radians(yaw), math.radians(pitch)
    return np.array([-math.sin(y) * math.cos(p), math.cos(y) * math.cos(p), math.sin(p)])


def creature_cam(v, bmin, bmax):
    c = (np.asarray(bmin) + bmax) / 2; R = np.linalg.norm(np.subtract(bmax, bmin)) / 2
    d = dir_yp(v["yaw"], -v["elev"]); dist = R / math.sin(math.atan(18.0 / v["lens"])) * 1.02
    return c - d * dist, c, v["lens"]


def scene_cam(v):
    loc = np.asarray(v["loc"], float); return loc, loc + dir_yp(v["yaw"], v["pitch"]), v["lens"]


def yp_of(loc, target):
    d = nrm(np.subtract(target, loc)); return math.degrees(math.atan2(-d[0], d[1])), math.degrees(math.asin(max(-1, min(1, d[2]))))


# ======================================================================= 影像工具
def erode(m, k=3):
    return np.asarray(Image.fromarray(m.astype(np.uint8) * 255).filter(ImageFilter.MinFilter(k))) > 127


def dilate(m, k=3):
    return np.asarray(Image.fromarray(m.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(k))) > 127


def components(m):
    """連通區塊（PIL floodfill，8 連通近似用 4 連通）：回傳 [(面積, 布林遮罩)]。"""
    out = []; lab = 1
    work = Image.new("L", (m.shape[1], m.shape[0]), 0); work.paste(Image.fromarray(np.where(m, 255, 0).astype(np.uint8)))   # 注意：fromarray 出來的圖 floodfill 寫不進去，要先貼到新圖
    while True:
        arr = np.asarray(work)
        idx = np.flatnonzero(arr == 255)
        if not len(idx) or lab > 250:
            break
        y, x = divmod(int(idx[0]), arr.shape[1])
        ImageDraw.floodfill(work, (x, y), lab)
        comp = np.asarray(work) == lab; out.append((int(comp.sum()), comp)); lab += 1
    if lab > 250:  # 雜點太多：剩下的當成一塊
        arr = np.asarray(work); rest = arr == 255
        if rest.any(): out.append((int(rest.sum()), rest))
    return out


def clean_mask(m, keep=0.03):
    cs = components(m)
    if not cs: return m
    big = max(a for a, _ in cs); out = np.zeros_like(m)
    for a, c in cs:
        if a >= keep * big: out |= c
    return out


def fill_holes(m, maxfrac=0.05):
    """補小洞：沒碰到畫面邊、面積 < 物體面積 5% 的空洞填滿（去背常把臉、眼睛挖空；手臂和身體圍出的大空隙保留）。"""
    area = m.sum(); out = m.copy()
    for a, c in components(~m):
        if a < maxfrac * area and not (c[0].any() or c[-1].any() or c[:, 0].any() or c[:, -1].any()): out |= c
    return out


def bbox(m):
    ys, xs = np.nonzero(m)
    if not len(ys): return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def srgb_to_lab(rgb):
    c = np.asarray(rgb, np.float64) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    M = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
    xyz = c @ M.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def de2000(l1, l2):
    l1, l2 = np.asarray(l1, float), np.asarray(l2, float)
    L1, a1, b1 = l1[..., 0], l1[..., 1], l1[..., 2]; L2, a2, b2 = l2[..., 0], l2[..., 1], l2[..., 2]
    C1, C2 = np.hypot(a1, b1), np.hypot(a2, b2); Cb = (C1 + C2) / 2
    G = 0.5 * (1 - np.sqrt(Cb ** 7 / (Cb ** 7 + 25 ** 7)))
    a1p, a2p = (1 + G) * a1, (1 + G) * a2; C1p, C2p = np.hypot(a1p, b1), np.hypot(a2p, b2)
    h1p, h2p = np.degrees(np.arctan2(b1, a1p)) % 360, np.degrees(np.arctan2(b2, a2p)) % 360
    dLp, dCp = L2 - L1, C2p - C1p
    dh = h2p - h1p; dh = np.where(dh > 180, dh - 360, np.where(dh < -180, dh + 360, dh)); dh = np.where(C1p * C2p == 0, 0, dh)
    dHp = 2 * np.sqrt(C1p * C2p) * np.sin(np.radians(dh / 2))
    Lbp, Cbp = (L1 + L2) / 2, (C1p + C2p) / 2
    hs = h1p + h2p; hbp = np.where(np.abs(h1p - h2p) > 180, np.where(hs < 360, (hs + 360) / 2, (hs - 360) / 2), hs / 2)
    hbp = np.where(C1p * C2p == 0, hs, hbp)
    T = 1 - 0.17 * np.cos(np.radians(hbp - 30)) + 0.24 * np.cos(np.radians(2 * hbp)) + 0.32 * np.cos(np.radians(3 * hbp + 6)) - 0.20 * np.cos(np.radians(4 * hbp - 63))
    dth = 30 * np.exp(-((hbp - 275) / 25) ** 2); Rc = 2 * np.sqrt(Cbp ** 7 / (Cbp ** 7 + 25 ** 7))
    Sl = 1 + 0.015 * (Lbp - 50) ** 2 / np.sqrt(20 + (Lbp - 50) ** 2); Sc = 1 + 0.045 * Cbp; Sh = 1 + 0.015 * Cbp * T
    Rt = -np.sin(np.radians(2 * dth)) * Rc
    return np.sqrt((dLp / Sl) ** 2 + (dCp / Sc) ** 2 + (dHp / Sh) ** 2 + Rt * (dCp / Sc) * (dHp / Sh))


def kmeans(X, k=5, it=30):
    X = X[np.argsort(X[:, 0], kind="stable")]
    if len(X) > 20000: X = X[np.linspace(0, len(X) - 1, 20000).astype(int)]
    k = min(k, len(X)); C = X[((np.arange(k) + 0.5) / k * len(X)).astype(int)].copy()
    for _ in range(it):
        lab = ((X[:, None, :] - C[None]) ** 2).sum(-1).argmin(1)
        for j in range(k):
            if (lab == j).any(): C[j] = X[lab == j].mean(0)
    lab = ((X[:, None, :] - C[None]) ** 2).sum(-1).argmin(1)
    return C, np.bincount(lab, minlength=k) / len(X)


def lab_hist(lab):
    h, _ = np.histogramdd(np.clip(lab, [0, -47.9, -47.9], [99.9, 47.9, 47.9]), bins=(6, 6, 6), range=((0, 100), (-48, 48), (-48, 48)))
    return h.ravel() / max(1, h.sum())


def gray_edges(rgb, mask=None, thr=6.0):
    """細節密度：L*（0～100）高斯模糊 1 px 後的 Sobel 梯度 > thr（L*/px）的比例。"""
    L = srgb_to_lab(rgb)[..., 0]
    L = np.asarray(Image.fromarray(np.clip(L * 2.55, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1)), float) / 2.55
    gx = np.zeros_like(L); gy = np.zeros_like(L)
    gx[1:-1, 1:-1] = (L[:-2, 2:] + 2 * L[1:-1, 2:] + L[2:, 2:] - L[:-2, :-2] - 2 * L[1:-1, :-2] - L[2:, :-2]) / 8
    gy[1:-1, 1:-1] = (L[2:, :-2] + 2 * L[2:, 1:-1] + L[2:, 2:] - L[:-2, :-2] - 2 * L[:-2, 1:-1] - L[:-2, 2:]) / 8
    mag = np.hypot(gx, gy); e = mag > thr
    if mask is None: return float(e[2:-2, 2:-2].mean()), gx, gy, mag
    return float(e[mask].mean()) if mask.any() else 0.0, gx, gy, mag


def clamp01(x): return float(max(0.0, min(1.0, x)))


def font(n):
    for f in (os.environ.get("BENCH_FONT", ""), "/fonts/NotoSansCJK-Regular.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
              r"C:\Windows\Fonts\msjh.ttc"):
        if f and os.path.exists(f): return ImageFont.truetype(f, n)
    return ImageFont.load_default()


# ======================================================================= 概念圖參考（怪物）
_cref_cache = {}


def concept_ref(e):
    """概念圖分析畫布：物體外框高 AN_H、四周 AN_M。回傳 dict(mask, rgb, bg)。"""
    if e["id"] in _cref_cache: return _cref_cache[e["id"]]
    img = Image.open(os.path.join(REFDIR, e["id"] + "_concept.png")).convert("RGB")
    prob = Image.open(os.path.join(REFDIR, e["id"] + "_mask.png")).convert("L")
    m = np.asarray(prob.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))) >= 128
    # 先在低解析度清掉雜點／鄰居碎片，再定外框
    sc0 = 400.0 / max(m.shape)
    small = np.asarray(Image.fromarray(m.astype(np.uint8) * 255).resize((max(1, int(m.shape[1] * sc0)), max(1, int(m.shape[0] * sc0))), Image.NEAREST)) > 127
    small = clean_mask(small)
    x0, y0, x1, y1 = bbox(small); x0, y0, x1, y1 = int(x0 / sc0), int(y0 / sc0), int(math.ceil(x1 / sc0)), int(math.ceil(y1 / sc0))
    keep = np.zeros_like(m); keep[max(0, y0 - 2):y1 + 2, max(0, x0 - 2):x1 + 2] = True
    big = np.asarray(Image.fromarray(small.astype(np.uint8) * 255).resize((m.shape[1], m.shape[0]), Image.NEAREST)) > 127
    m = m & keep & dilate(big, 9)
    x0, y0, x1, y1 = bbox(m); h = y1 - y0; s = AN_H / h
    W = int(round((x1 - x0) * s)) + 2 * AN_M; H = AN_H + 2 * AN_M
    full = np.asarray(img); bgpix = full[~dilate(m, 15)]
    bg = tuple(int(v) for v in np.median(bgpix, 0)) if len(bgpix) else (128, 128, 128)
    def warp(im, rs, fill):
        return im.transform((W, H), Image.AFFINE, (1 / s, 0, x0 - AN_M / s, 0, 1 / s, y0 - AN_M / s), resample=rs, fillcolor=fill)
    mm = np.asarray(warp(Image.fromarray(m.astype(np.uint8) * 255), Image.BILINEAR, 0)) >= 128
    mm = fill_holes(clean_mask(mm))
    rgb = np.asarray(warp(img, Image.BICUBIC, bg))
    r = dict(mask=mm, rgb=rgb, bg=bg, W=W, H=H)
    _cref_cache[e["id"]] = r
    return r


# ======================================================================= 剪影對齊（相似變換：等比縮放＋平移，找 IoU 最大）
def align(rmask_img, cm, coarse=True):
    """rmask_img：算圖 alpha（PIL L）；cm：概念圖畫布遮罩。回傳 (iou, s, tx, ty)：畫布座標＝s×算圖座標＋t。"""
    H, W = cm.shape; ra = np.asarray(rmask_img) >= 128
    if not ra.any(): return 0.0, 1.0, 0.0, 0.0
    ys, xs = np.nonzero(ra); cys, cxs = np.nonzero(cm)
    s0 = math.sqrt(len(cxs) / len(xs)); rc = np.array([xs.mean(), ys.mean()]); cc = np.array([cxs.mean(), cys.mean()])
    ca = cm.sum()

    def iou(s, tx, ty):
        w = np.asarray(rmask_img.transform((W, H), Image.AFFINE, (1 / s, 0, -tx / s, 0, 1 / s, -ty / s), resample=Image.BILINEAR)) >= 128
        i = np.logical_and(w, cm).sum(); return i / (w.sum() + ca - i + 1e-9)

    best = (-1, s0, 0, 0)
    for k in range(-6, 7) if coarse else range(-3, 4):
        s = s0 * 2 ** (k / 24.0); t0 = cc - s * rc
        for dx in range(-12, 13, 4):
            for dy in range(-12, 13, 4):
                v = iou(s, t0[0] + dx, t0[1] + dy)
                if v > best[0]: best = (v, s, t0[0] + dx, t0[1] + dy)
    _, s, tx, ty = best
    for k in range(-2, 3):
        s2 = s * 2 ** (k / 96.0)
        for dx in range(-3, 4):
            for dy in range(-3, 4):
                v = iou(s2, tx + dx, ty + dy)
                if v > best[0]: best = (v, s2, tx + dx, ty + dy)
    return best


# ======================================================================= 怪物評分
def neck_ratio(m):
    x0, y0, x1, y1 = bbox(m); h = y1 - y0; w = m[y0:y1, x0:x1].sum(1).astype(float)
    k = max(3, int(h * 0.04)); ws = np.convolve(w, np.ones(k) / k, mode="same")
    a, b = int(h * 0.08), int(h * 0.38)
    return (a + int(np.argmin(ws[a:b]))) / h


def profiles(m, n=10):
    x0, y0, x1, y1 = bbox(m); sub = m[y0:y1, x0:x1]; h, w = sub.shape
    rows = sub.sum(1) / w; cols = sub.sum(0) / h
    rb = np.array([rows[int(i * h / n):max(int(i * h / n) + 1, int((i + 1) * h / n))].mean() for i in range(n)])
    cb = np.array([cols[int(i * w / n):max(int(i * w / n) + 1, int((i + 1) * w / n))].mean() for i in range(n)])
    return h / w, rb, cb, sub.mean()


def score_creature(e, render_png, out_img=None):
    C = concept_ref(e); cm, crgb = C["mask"], C["rgb"]
    rim = Image.open(render_png).convert("RGBA"); alpha = rim.split()[3]
    iou, s, tx, ty = align(alpha, cm)
    W, H = C["W"], C["H"]; aff = (1 / s, 0, -tx / s, 0, 1 / s, -ty / s)
    rw = rim.transform((W, H), Image.AFFINE, aff, resample=Image.BILINEAR)
    rm = fill_holes(np.asarray(rw.split()[3]) >= 128)
    bgim = Image.new("RGBA", (W, H), C["bg"] + (255,)); rrgb = np.asarray(Image.alpha_composite(bgim, rw).convert("RGB"))
    res = dict(iou=float(iou), align_scale=float(s))
    # 邊界距離
    ec, er = cm & ~erode(cm), rm & ~erode(rm)
    pc, pr = np.argwhere(ec).astype(float), np.argwhere(er).astype(float)
    if len(pc) and len(pr):
        def nn(A, B): return np.concatenate([np.sqrt(((A[i:i + 1500, None] - B[None]) ** 2).sum(-1)).min(1) for i in range(0, len(A), 1500)])
        d = np.concatenate([nn(pc, pr), nn(pr, pc)]) / AN_H * 100
        res.update(bd_med=float(np.median(d)), bd_p90=float(np.percentile(d, 90)))
    else:
        res.update(bd_med=100.0, bd_p90=100.0)
    # 比例
    if rm.sum() > 50:
        arc, rbc, cbc, fc = profiles(cm); arr, rbr, cbr, fr = profiles(rm)
        parts = dict(aspect=abs(math.log(arr / arc)), rows=float(np.abs(rbc - rbr).mean()), cols=float(np.abs(cbc - cbr).mean()), fill=abs(fr - fc))
        res.update(aspect_c=float(arc), aspect_r=float(arr))
        if e.get("cls") == "biped":
            hc, hr = neck_ratio(cm), neck_ratio(rm); parts["head"] = abs(hr - hc) * 2; res.update(head_c=float(hc), head_r=float(hr))
        res["prop_parts"] = {k: float(v) for k, v in parts.items()}
        res["prop_err"] = float(np.mean(list(parts.values())))
    else:
        res["prop_err"] = 1.0
    # 顏色
    cme, rme = erode(cm, 5), erode(rm, 5)
    if rme.sum() > 50 and cme.sum() > 50:
        lc, lr = srgb_to_lab(crgb[cme]), srgb_to_lab(rrgb[rme])
        Cc, wc = kmeans(lc); Cr, wr = kmeans(lr)
        dcr = de2000(Cc[:, None], Cr[None]); de_main = 0.5 * ((wc * dcr.min(1)).sum() + (wr * dcr.min(0)).sum())
        hint = float(np.minimum(lab_hist(lc), lab_hist(lr)).sum())
        x0, y0, x1, y1 = bbox(cm); g = 6; cells = []
        for i in range(g):
            for j in range(g):
                ya, yb = y0 + (y1 - y0) * i // g, y0 + (y1 - y0) * (i + 1) // g; xa, xb = x0 + (x1 - x0) * j // g, x0 + (x1 - x0) * (j + 1) // g
                a, b = cm[ya:yb, xa:xb], rm[ya:yb, xa:xb]; n = max(1, a.size)
                if a.sum() > 0.15 * n and b.sum() > 0.15 * n:
                    cells.append(float(de2000(srgb_to_lab(crgb[ya:yb, xa:xb][a]).mean(0), srgb_to_lab(rrgb[ya:yb, xa:xb][b]).mean(0))))
        res.update(de_main=float(de_main), hist_inter=hint, de_grid=float(np.median(cells)) if cells else 60.0, grid_cells=len(cells),
                   dL=float(lr[:, 0].mean() - lc[:, 0].mean()), main_c=[[round(float(v), 1) for v in c] for c in Cc], main_w=[round(float(v), 3) for v in wc])
    else:
        res.update(de_main=60.0, hist_inter=0.0, de_grid=60.0, grid_cells=0, dL=0.0)
    # 細節
    dc = gray_edges(crgb, erode(cm, 7))[0]; dr = gray_edges(rrgb, erode(rm, 7))[0] if rm.sum() > 50 else 0.0
    ratio = dr / dc if dc > 1e-6 else 0.0
    res.update(edge_c=dc, edge_r=dr, edge_ratio=float(ratio))
    # 分項分數（0～1）＋總分（0～100）
    sub = dict(sil=clamp01(res["iou"]), bnd=clamp01(1 - res["bd_p90"] / 20.0), prop=clamp01(1 - res["prop_err"] / 0.3),
               col=float(np.mean([clamp01(1 - res["de_main"] / 30.0), clamp01(1 - res["de_grid"] / 40.0), res["hist_inter"]])),
               det=float(min(ratio, 1 / ratio)) if ratio > 0 else 0.0)
    res["sub"] = sub
    res["total"] = 100 * (0.30 * sub["sil"] + 0.20 * sub["bnd"] + 0.15 * sub["prop"] + 0.25 * sub["col"] + 0.10 * sub["det"])
    if out_img: compare_creature(e, C, rrgb, rm, res, out_img)
    return res


def compare_creature(e, C, rrgb, rm, res, path):
    cm = C["mask"]; H, W = cm.shape; S = 360; sc = S / H; w = int(W * sc)
    diff = np.full((H, W, 3), 255, np.uint8); diff[cm & rm] = (160, 160, 160); diff[cm & ~rm] = (220, 40, 40); diff[rm & ~cm] = (40, 90, 230)
    pan = [Image.fromarray(C["rgb"]), Image.fromarray(rrgb), Image.fromarray(diff)]
    top, bot = 74, 30
    out = Image.new("RGB", (w * 3 + 8, S + top + bot), (245, 244, 240)); d = ImageDraw.Draw(out)
    for i, p in enumerate(pan): out.paste(p.resize((w, S), Image.LANCZOS), (i * (w + 4), top))
    f1, f2 = font(22), font(15)
    d.text((8, 6), "%s  %s  總分 %.1f" % (e["id"], e.get("name", ""), res["total"]), fill=(20, 20, 20), font=f1)
    d.text((8, 40), "IoU %.3f｜邊界中位 %.1f%%／P90 %.1f%%｜比例誤差 %.3f｜主色ΔE %.1f｜色塊ΔE %.1f｜直方圖 %.2f｜細節比 %.2f" % (
        res["iou"], res["bd_med"], res["bd_p90"], res["prop_err"], res["de_main"], res["de_grid"], res["hist_inter"], res["edge_ratio"]), fill=(60, 60, 60), font=f2)
    for i, t in enumerate(["概念圖", "算圖（對齊後）", "剪影差異：灰＝重疊 紅＝只在概念圖 藍＝只在算圖"]):
        d.text((i * (w + 4) + 6, S + top + 6), t, fill=(40, 40, 40), font=f2)
    os.makedirs(os.path.dirname(path), exist_ok=True); out.save(path, quality=88)


# ======================================================================= 場景評分
def terciles(d):
    v = np.where(np.isfinite(d), d, 1e9); q1, q2 = np.quantile(v, [1 / 3, 2 / 3])
    return np.where(v <= q1, 0, np.where(v <= q2, 1, 2))


def layer_miou(dc, dr):
    lc, lr = terciles(dc), terciles(dr); s = []
    for k in range(3):
        a, b = lc == k, lr == k; s.append(np.logical_and(a, b).sum() / max(1, np.logical_or(a, b).sum()))
    return float(np.mean(s)), lc, lr


def spearman(a, b):
    a = np.where(np.isfinite(a), a, 1e9).ravel(); b = np.where(np.isfinite(b), b, 1e9).ravel()
    ra = np.argsort(np.argsort(a, kind="stable"), kind="stable").astype(float); rb = np.argsort(np.argsort(b, kind="stable"), kind="stable").astype(float)
    return float(np.corrcoef(ra, rb)[0, 1])


def concept_depth(e, W, H):
    disp = np.load(os.path.join(REFDIR, e["id"] + "_disp.npy")).astype(np.float32)
    d = -disp   # 視差越大越近 → 取負號當「深度順序」
    if (W, H) != (d.shape[1], d.shape[0]):
        d = np.asarray(Image.fromarray(d, "F").resize((W, H), Image.BOX))
    return d


def orient_sim(rgb_a, rgb_b, gx_=4, gy_=4, nb=8):
    def hog(rgb):
        _, gx, gy, mag = gray_edges(rgb); ang = (np.degrees(np.arctan2(gy, gx)) % 180) // (180 / nb)
        H, W = mag.shape; hs = []
        for i in range(gy_):
            for j in range(gx_):
                sl = (slice(H * i // gy_, H * (i + 1) // gy_), slice(W * j // gx_, W * (j + 1) // gx_))
                h = np.bincount(ang[sl].ravel().astype(int), weights=mag[sl].ravel(), minlength=nb)[:nb]; hs.append(h / (np.linalg.norm(h) + 1e-9))
        return np.array(hs)
    return float((hog(rgb_a) * hog(rgb_b)).sum(1).mean())


def score_scene(e, render_png, depth_npy, out_img=None):
    crgb = np.asarray(Image.open(os.path.join(REFDIR, e["id"] + "_concept.png")).convert("RGB").resize((SA_W, SA_H), Image.LANCZOS))
    rrgb = np.asarray(Image.open(render_png).convert("RGB").resize((SA_W, SA_H), Image.LANCZOS))
    dc = concept_depth(e, SA_W, SA_H); dr = np.load(depth_npy)
    lm, lc, lr = layer_miou(dc, dr)
    rho = spearman(dc[::4, ::4], dr[::4, ::4])
    st = orient_sim(crgb, rrgb)
    lc_, lr_ = srgb_to_lab(crgb), srgb_to_lab(rrgb)
    hint = float(np.minimum(lab_hist(lc_.reshape(-1, 3)), lab_hist(lr_.reshape(-1, 3))).sum())
    cells = []
    for i in range(4):
        for j in range(6):
            sl = (slice(SA_H * i // 4, SA_H * (i + 1) // 4), slice(SA_W * j // 6, SA_W * (j + 1) // 6))
            cells.append(float(de2000(lc_[sl].reshape(-1, 3).mean(0), lr_[sl].reshape(-1, 3).mean(0))))
    ec, er = gray_edges(crgb)[0], gray_edges(rrgb)[0]; ratio = er / ec if ec > 1e-6 else 0.0
    res = dict(layer_miou=lm, depth_rho=rho, struct=st, hist_inter=hint, de_grid=float(np.median(cells)),
               dL=float(lr_[..., 0].mean() - lc_[..., 0].mean()), db=float(lr_[..., 2].mean() - lc_[..., 2].mean()),
               edge_c=ec, edge_r=er, edge_ratio=float(ratio), sky_frac=float((~np.isfinite(dr)).mean()))
    sub = dict(lay=clamp01((lm - 0.2) / 0.6), rho=clamp01(rho), struct=clamp01((st - 0.6) / 0.4),
               col=float(np.mean([clamp01(1 - res["de_grid"] / 40.0), hint])), det=float(min(ratio, 1 / ratio)) if ratio > 0 else 0.0)
    res["sub"] = sub
    res["total"] = 100 * (0.25 * sub["lay"] + 0.15 * sub["rho"] + 0.20 * sub["struct"] + 0.30 * sub["col"] + 0.10 * sub["det"])
    if out_img: compare_scene(e, crgb, rrgb, lc, lr, res, out_img)
    return res


def compare_scene(e, crgb, rrgb, lc, lr, res, path):
    H, W = lc.shape
    g = srgb_to_lab(crgb)[..., 0] * 2.2 + 30; agree = np.stack([g, g, g], -1).clip(0, 255).astype(np.uint8)
    agree[lr < lc] = (230, 60, 50); agree[lr > lc] = (50, 100, 230)
    S = 300; w = int(W * S / H); top, bot = 74, 30
    out = Image.new("RGB", (w * 3 + 8, S + top + bot), (245, 244, 240)); d = ImageDraw.Draw(out)
    for i, p in enumerate([crgb, rrgb, agree]): out.paste(Image.fromarray(p).resize((w, S), Image.LANCZOS), (i * (w + 4), top))
    f1, f2 = font(22), font(15)
    d.text((8, 6), "%s  %s  總分 %.1f" % (e["id"], e.get("name", ""), res["total"]), fill=(20, 20, 20), font=f1)
    d.text((8, 40), "遠中近景 mIoU %.3f｜深度順序 ρ %.2f｜結構 %.3f｜色塊ΔE %.1f｜直方圖 %.2f｜亮度差 %+.1f｜冷暖差 %+.1f｜細節比 %.2f" % (
        res["layer_miou"], res["depth_rho"], res["struct"], res["de_grid"], res["hist_inter"], res["dL"], res["db"], res["edge_ratio"]), fill=(60, 60, 60), font=f2)
    for i, t in enumerate(["概念圖", "算圖", "遠中近景差異：灰＝同一層 紅＝算圖比較近 藍＝算圖比較遠"]):
        d.text((i * (w + 4) + 6, S + top + 6), t, fill=(40, 40, 40), font=f2)
    os.makedirs(os.path.dirname(path), exist_ok=True); out.save(path, quality=88)


# ======================================================================= Blender 端
def bl_import(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ext = os.path.splitext(path)[1].lower()
    if ext in (".glb", ".gltf"): bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".ply": bpy.ops.wm.ply_import(filepath=path)
    elif ext == ".obj": bpy.ops.wm.obj_import(filepath=path)
    elif ext == ".fbx": bpy.ops.import_scene.fbx(filepath=path)
    elif ext == ".blend":
        with bpy.data.libraries.load(path) as (src, dst): dst.objects = src.objects
        for o in dst.objects:
            if o is not None: bpy.context.scene.collection.objects.link(o)
    else: raise RuntimeError("不支援的模型格式：" + ext)
    for o in list(bpy.context.scene.objects):
        if o.type in ("CAMERA", "LIGHT"): bpy.data.objects.remove(o, do_unlink=True)
    # 頂點色：three.js 的 GLTFLoader 只要有 COLOR_0 就把它乘進底色 → 這裡照做（材質裡已經有頂點色節點就不動）
    wired = 0
    for ob in bpy.context.scene.objects:
        if ob.type != "MESH" or not ob.data.color_attributes: continue
        ca = ob.data.color_attributes; name = ca.get("Color").name if ca.get("Color") else ca[0].name
        for sl in ob.material_slots:
            mat = sl.material
            if not mat or not mat.use_nodes: continue
            nt = mat.node_tree
            if any(n.type in ("VERTEX_COLOR", "ATTRIBUTE") for n in nt.nodes): continue
            bs = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bs is None: continue
            inp = bs.inputs["Base Color"]; vc = nt.nodes.new("ShaderNodeVertexColor"); vc.layer_name = name
            mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs[0].default_value = 1.0
            if inp.is_linked: nt.links.new(inp.links[0].from_socket, mx.inputs[6])
            else: mx.inputs[6].default_value = inp.default_value
            nt.links.new(vc.outputs["Color"], mx.inputs[7]); nt.links.new(mx.outputs[2], inp); wired += 1
    return wired


def bl_tris():
    dg = bpy.context.evaluated_depsgraph_get(); out = []
    for ob in bpy.context.scene.objects:
        if ob.type != "MESH" or ob.hide_render: continue
        eo = ob.evaluated_get(dg); me = eo.to_mesh(); me.calc_loop_triangles(); n = len(me.loop_triangles)
        if n:
            co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
            tri = np.empty(n * 3, np.int32); me.loop_triangles.foreach_get("vertices", tri)
            M = np.array(eo.matrix_world, np.float64); cw = co @ M[:3, :3].T + M[:3, 3]; out.append(cw[tri.reshape(-1, 3)].astype(np.float32))
        eo.to_mesh_clear()
    return np.concatenate(out) if out else np.zeros((0, 3, 3), np.float32)


def raster_sil(T, loc, target, lens, W, H):
    px, py, z = project(T.reshape(-1, 3), loc, target, lens, W, H)
    px, py, z = px.reshape(-1, 3), py.reshape(-1, 3), z.reshape(-1, 3)
    ok = (z > 1e-3).all(1); pts = np.stack([px, py], -1)[ok]
    im = Image.new("L", (W, H), 0); d = ImageDraw.Draw(im)
    for a in pts: d.polygon([(float(a[0, 0]), float(a[0, 1])), (float(a[1, 0]), float(a[1, 1])), (float(a[2, 0]), float(a[2, 1]))], fill=255)
    return im


def fit_creature(e, T, log):
    """參考視角搜尋：繞模型轉一圈（yaw 每 10°、仰角 -10～50°），用三角形投影剪影對概念圖剪影算 IoU，最後微調。"""
    C = concept_ref(e); cm = C["mask"]
    # 搜尋用縮小版概念圖遮罩（高 128）
    f = 0.5; cms = np.asarray(Image.fromarray(cm.astype(np.uint8) * 255).resize((int(cm.shape[1] * f), int(cm.shape[0] * f)), Image.BILINEAR)) >= 128
    bmin, bmax = T.reshape(-1, 3).min(0), T.reshape(-1, 3).max(0)
    if len(T) > 12000: T = T[np.linspace(0, len(T) - 1, 12000).astype(int)]
    cache = {}

    def ev(yaw, elev, lens):
        key = (round(yaw % 360, 2), round(elev, 2), lens)
        if key not in cache:
            v = dict(yaw=yaw % 360, elev=elev, lens=lens); loc, tgt, ln = creature_cam(v, bmin, bmax)
            cache[key] = align(raster_sil(T, loc, tgt, ln, 192, 192), cms, coarse=False)[0]
        return cache[key]
    # 概念圖都是看得到臉、接近平視的正面／側前方 → 只搜 yaw −70°～+70°、仰角 −10°～30°
    # （不限制的話會選到從背後看的鏡像側面、正側面（姿勢不同時側面剪影反而比較像），或從正上方往下看這種剪影比較「圓」但不像畫的角度）
    grid = sorted(((ev(y, el, 50), y, el) for y in range(-70, 71, 10) for el in (-10, 0, 10, 20, 30)), reverse=True)
    best = None
    for sc_, y, el in grid[:3]:
        cur = (sc_, y, el, 50)
        for step in (5, 2.5, 1.25):
            moved = True
            while moved:
                moved = False
                for dy, de in ((step, 0), (-step, 0), (0, step), (0, -step)):
                    el2 = max(-10, min(30, cur[2] + de)); y2 = max(-70, min(70, cur[1] + dy)); v = ev(y2, el2, 50)
                    if v > cur[0] + 1e-4: cur = (v, y2, el2, 50); moved = True
        if best is None or cur[0] > best[0]: best = cur
    for lens in (30, 80):
        v = ev(best[1], best[2], lens)
        if v > best[0] + 0.005: best = (v, best[1], best[2], lens)
    log("  視角搜尋：最佳 yaw %.1f° 仰角 %.1f° 焦距 %d mm，粗估 IoU %.3f（試了 %d 個角度）" % (best[1], best[2], best[3], best[0], len(cache)))
    return dict(yaw=round(float(best[1]), 2), elev=round(best[2], 2), lens=best[3], fit_iou=round(float(best[0]), 4))


def bl_depth(loc, target, lens, W, H):
    f, r, u = look_basis(loc, target); t = 18.0 / lens; th = t * H / W
    xs = ((np.arange(W) + 0.5) / W * 2 - 1) * t; ys = (1 - (np.arange(H) + 0.5) / H * 2) * th
    sc = bpy.context.scene; dg = bpy.context.evaluated_depsgraph_get(); o = Vector([float(v) for v in loc])
    D = np.full((H, W), np.inf, np.float32)
    for j in range(H):
        for i in range(W):
            d = f + r * xs[i] + u * ys[j]; dn = d / np.linalg.norm(d)
            hit, p, *_ = sc.ray_cast(dg, o, Vector((float(dn[0]), float(dn[1]), float(dn[2]))), distance=3000.0)
            if hit: D[j, i] = float(np.dot(np.array(p) - loc, f))
    return D


def fit_scene(e, T, log):
    """場景視角搜尋（fixed_view 的場景直接用 cam0，不搜尋）：從起始相機出發，座標下降法調位置／方向／焦距，讓算圖的深度圖（ray cast）跟概念圖的深度（Depth Anything）最像。"""
    if e.get("fixed_view"):
        c = e["cam0"][0]; yw, pt = yp_of(c["loc"], c["target"])
        log("  場景視角：固定用 cam0（%s）" % e["id"])
        return dict(loc=[round(float(v), 3) for v in c["loc"]], yaw=round(yw, 2), pitch=round(pt, 2), lens=float(c["lens"]), fit_obj=None, fixed=True)
    dc = concept_depth(e, FIT_W, FIT_H); bmin, bmax = T.reshape(-1, 3).min(0), T.reshape(-1, 3).max(0)
    starts = []
    for c in e.get("cam0", []):
        yw, pt = yp_of(c["loc"], c["target"]); starts.append([*c["loc"], yw, pt, c["lens"]])
    if not e.get("search_box"):
        cx = 0.0 if bmin[0] < 0 < bmax[0] else float((bmin[0] + bmax[0]) / 2)
        for dx in (-4.0, 0.0, 4.0):
            for dy in (-2.0, -6.0, -10.0):
                for yw in (-20.0, 0.0, 20.0):
                    starts.append([cx + dx, dy, 1.7, yw, 0.0, 20.0])
    box = float(e.get("search_box", 10.0)); lo0 = [np.array(s[:3]) for s in starts]

    def ev(p, s0):
        p[2] = max(1.0, min(8.0, p[2])); p[4] = max(-25, min(20, p[4])); p[5] = max(14, min(50, p[5]))
        p[0] = max(s0[0] - box, min(s0[0] + box, p[0])); p[1] = max(s0[1] - box, min(s0[1] + box, p[1]))
        loc, tgt, lens = scene_cam(dict(loc=p[:3], yaw=p[3], pitch=p[4], lens=p[5]))
        dr = bl_depth(loc, tgt, lens, FIT_W, FIT_H)
        near = float((dr < 1.2).mean()); lm = layer_miou(dc, dr)[0]; rho = spearman(dc, dr)
        return 0.5 * lm + 0.5 * max(0.0, rho) - 1.5 * max(0.0, near - 0.1)   # 鏡頭貼著樹幹／牆／地面扣分
    scored = sorted([(ev(list(s), lo0[i]), i) for i, s in enumerate(starts)], reverse=True)
    best = None; n = 0
    for sc0, i in scored[:3]:
        p = list(starts[i]); cur = sc0; steps = [1.5, 1.5, 0.6, 8.0, 5.0, 4.0]
        for rnd in range(4):
            moved = True
            while moved and n < 600:
                moved = False
                for k in range(6):
                    for sg in (1, -1):
                        q = list(p); q[k] += sg * steps[k]; v = ev(q, lo0[i]); n += 1
                        if v > cur + 1e-4: cur, p, moved = v, q, True
            steps = [s / 2 for s in steps]
        if best is None or cur > best[0]: best = (cur, p)
    p = best[1]
    log("  場景視角搜尋：位置 (%.2f, %.2f, %.2f) yaw %.1f° pitch %.1f° 焦距 %.1f mm，目標函數 %.3f（評估 %d 次）" % (*p, best[0], n))
    return dict(loc=[round(float(v), 3) for v in p[:3]], yaw=round(float(p[3]), 2), pitch=round(float(p[4]), 2), lens=round(float(p[5]), 2), fit_obj=round(float(best[0]), 4))


def bl_render(kind, loc, target, lens, W, H, out_png, e):
    sc = bpy.context.scene
    cd = bpy.data.cameras.new("bench_cam"); cd.lens = lens; cd.sensor_width = 36; cd.sensor_fit = "HORIZONTAL"; cd.clip_start = 0.01; cd.clip_end = 5000
    cam = bpy.data.objects.new("bench_cam", cd); sc.collection.objects.link(cam); sc.camera = cam
    cam.location = Vector([float(v) for v in loc]); f, r, u = look_basis(loc, target)
    cam.rotation_euler = Vector([float(v) for v in f]).to_track_quat("-Z", "Y").to_euler()
    # 燈光：跟著相機（左上前方主光＋右側補光）＋均勻環境光 → 每個模型、每個方法都一樣
    def sun(name, dvec, strength):
        ld = bpy.data.lights.new(name, "SUN"); ld.energy = strength; ld.angle = math.radians(3)
        lo = bpy.data.objects.new(name, ld); sc.collection.objects.link(lo)
        lo.rotation_euler = Vector([float(v) for v in nrm(dvec)]).to_track_quat("-Z", "Y").to_euler()
    sun("key", f + 0.55 * r - 0.75 * u, 3.0); sun("fill", f - 0.8 * r - 0.2 * u, 0.9)
    w = bpy.data.worlds.new("bench_world"); sc.world = w; w.use_nodes = True; nt = w.node_tree
    bgn = next(n for n in nt.nodes if n.type == "BACKGROUND"); amb = (0.42, 0.42, 0.45)
    bgn.inputs[0].default_value = (*amb, 1); bgn.inputs[1].default_value = 0.7
    if kind == "scene" and e.get("bg_srgb"):   # 天空顏色只給相機看，不影響打光
        lp = nt.nodes.new("ShaderNodeLightPath"); b2 = nt.nodes.new("ShaderNodeBackground")
        b2.inputs[0].default_value = (*[((c / 255) / 12.92 if c / 255 <= 0.04045 else ((c / 255 + 0.055) / 1.055) ** 2.4) for c in e["bg_srgb"]], 1); b2.inputs[1].default_value = 1.0
        mx = nt.nodes.new("ShaderNodeMixShader"); out = next(n for n in nt.nodes if n.type == "OUTPUT_WORLD")
        nt.links.new(lp.outputs["Is Camera Ray"], mx.inputs[0]); nt.links.new(bgn.outputs[0], mx.inputs[1]); nt.links.new(b2.outputs[0], mx.inputs[2])
        nt.links.new(mx.outputs[0], out.inputs[0])
    sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = SAMPLES[kind]; sc.cycles.seed = 0
    sc.cycles.use_adaptive_sampling = False; sc.cycles.use_denoising = False
    sc.cycles.max_bounces = 4; sc.render.threads_mode = "FIXED"; sc.render.threads = 8
    sc.render.film_transparent = (kind == "creature")
    sc.view_settings.view_transform = "Standard"; sc.view_settings.look = "None"; sc.view_settings.exposure = 0; sc.view_settings.gamma = 1
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, 100
    sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA" if kind == "creature" else "RGB"
    sc.render.filepath = out_png
    bpy.ops.render.render(write_still=True)


def bl_entry(job, e, log):
    t0 = time.time(); out = os.path.join(job["out"], e["id"]); os.makedirs(out, exist_ok=True)
    meta = dict(id=e["id"], model=e["model_used"], bench=BENCH_VERSION, blender=bpy.app.version_string)
    wired = bl_import(os.path.join(ROOT, e["model_used"])); T = bl_tris()
    bmin, bmax = T.reshape(-1, 3).min(0), T.reshape(-1, 3).max(0)
    meta.update(tris=int(len(T)), bbox_min=bmin.round(4).tolist(), bbox_max=bmax.round(4).tolist(), vcol_wired=wired,
                nan=bool(not np.isfinite(T).all()))
    log("%s：%d 三角形，包圍盒 %s ～ %s" % (e["id"], len(T), meta["bbox_min"], meta["bbox_max"]))
    view = e.get("view")
    if job.get("fit"):
        view = fit_creature(e, T, log) if e["kind"] == "creature" else fit_scene(e, T, log); meta["fit"] = view
    if not view: raise RuntimeError("views.json 沒有這個模型的參考視角，要先跑 fit")
    meta["view"] = view
    if e["kind"] == "creature":
        loc, tgt, lens = creature_cam(view, bmin, bmax)
        bl_render("creature", loc, tgt, lens, CRE_RES, CRE_RES, os.path.join(out, "render.png"), e)
    else:
        loc, tgt, lens = scene_cam(view)
        bl_render("scene", loc, tgt, lens, SCN_W, SCN_H, os.path.join(out, "render.png"), e)
        D = bl_depth(loc, tgt, lens, SA_W, SA_H); np.save(os.path.join(out, "depth.npy"), D)
        fog = e.get("fog")
        if fog:   # three.js 線性霧：依相機深度把顏色混向霧色（只用在程式生成、遊戲裡有霧的場景）
            im = np.asarray(Image.open(os.path.join(out, "render.png")).convert("RGB"), float)
            Db = np.asarray(Image.fromarray(np.where(np.isfinite(D), D, 1e4).astype(np.float32), "F").resize((SCN_W, SCN_H), Image.NEAREST))
            k = np.clip((Db - fog["near"]) / (fog["far"] - fog["near"]), 0, 1)[..., None]
            im = im * (1 - k) + np.array(fog["color_srgb"], float) * k
            Image.fromarray(im.clip(0, 255).astype(np.uint8)).save(os.path.join(out, "render.png"))
    meta["camera"] = dict(loc=[round(float(v), 4) for v in loc], target=[round(float(v), 4) for v in tgt], lens=lens)
    meta["sec"] = round(time.time() - t0, 1)
    json.dump(meta, open(os.path.join(out, "meta.json"), "w", encoding="utf8"), ensure_ascii=False, indent=1)


def bl_main(job_path):
    job = json.load(open(job_path, encoding="utf8"))
    logf = open(os.path.join(job["out"], "blender_log.txt"), "a", encoding="utf8")   # 多個 Blender 同時跑時共用這個紀錄檔（逐行附加）
    def log(s): print("[bench] " + s, flush=True); logf.write(s + "\n"); logf.flush()
    for e in job["entries"]:
        try: bl_entry(job, e, log)
        except Exception:
            log("錯誤 %s\n%s" % (e["id"], traceback.format_exc()))
            os.makedirs(os.path.join(job["out"], e["id"]), exist_ok=True)
            open(os.path.join(job["out"], e["id"], "error.txt"), "w", encoding="utf8").write(traceback.format_exc())


# ======================================================================= 驅動（一般 python3）
def load_refs(): return json.load(open(os.path.join(HERE, "bench_refs.json"), encoding="utf8"))["entries"]


def load_views(): return json.load(open(VIEWS, encoding="utf8")) if os.path.exists(VIEWS) else {}


def select(sel, refs):
    if sel == "all": return refs
    if sel == "monsters": return [e for e in refs if e["kind"] == "creature" and not e["id"].startswith("ss-char")]
    if sel == "chars": return [e for e in refs if e["id"].startswith("ss-char")]
    if sel == "scenes": return [e for e in refs if e["kind"] == "scene"]
    ids = sel.split(","); by = {e["id"]: e for e in refs}; bad = [i for i in ids if i not in by]
    if bad: raise SystemExit("沒有這些 id：%s（用 list 看全部）" % bad)
    return [by[i] for i in ids]


def opt(args, name, default=None):
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else default


def run_blender(entries, out, fit=False, timeout=None):
    job = dict(out=out, fit=fit, entries=entries); os.makedirs(out, exist_ok=True)
    import uuid; jp = os.path.join(out, "job_%s.json" % uuid.uuid4().hex)
    json.dump(job, open(jp, "w", encoding="utf8"), ensure_ascii=False)
    bl = os.environ.get("BLENDER", "blender")
    tmo = timeout or sum(1500 if (e["kind"] == "scene" and fit) else 600 if e["kind"] == "scene" else 240 for e in entries)
    try:
        p = subprocess.run([bl, "-b", "--factory-startup", "--python", os.path.abspath(__file__), "--", "_blender", jp],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=tmo)
        for line in p.stdout.splitlines():
            if line.startswith("[bench]") or "Error" in line: print(line, flush=True)
        if p.returncode: print("Blender 結束碼", p.returncode, p.stderr[-2000:], flush=True)
    except subprocess.TimeoutExpired:
        print("Blender 逾時（%d 秒）" % tmo, flush=True)
    os.remove(jp)


def model_for(e, args):
    if opt(args, "--glb"): return os.path.relpath(os.path.abspath(opt(args, "--glb")), ROOT).replace("\\", "/")
    md = opt(args, "--model-dir")
    if md:
        # <id>.glb 優先：方法輸出都叫 <id>.glb，遊戲版 slime.glb 跟劇情版 ss-slime 放同一資料夾時才不會撞名（2026-12-12 修）
        cand = [os.path.join(md, e["id"] + ".glb"), os.path.join(md, os.path.basename(e["model"])),
                os.path.join(md, os.path.basename(e["model"]).replace("_tex.gltf", ".glb"))]
        for c in cand:
            if os.path.exists(c): return os.path.relpath(os.path.abspath(c), ROOT).replace("\\", "/")
        return None
    return e["model"]


def cmd_run(args, fit=False):
    refs = load_refs(); ents = select(args[0] if args else "all", refs); views = load_views()
    tag = opt(args, "--tag", "baseline"); jobs = int(opt(args, "--jobs", "1"))
    if opt(args, "--glb") and len(ents) != 1: raise SystemExit("--glb 只能配一個 id")
    if (opt(args, "--glb") or opt(args, "--model-dir")) and fit: raise SystemExit("新模型不能重新搜尋視角：視角固定用 views.json（基準用）")
    out = os.path.join(RESDIR, tag); raw = os.path.join(out, "raw"); todo = []
    for e in ents:
        e = dict(e); mu = model_for(e, args)
        if mu is None: print("略過 %s：--model-dir 裡找不到對應檔案" % e["id"]); continue
        if not os.path.exists(os.path.join(ROOT, mu)): print("略過 %s：找不到模型 %s" % (e["id"], mu)); continue
        e["model_used"] = mu; e["view"] = views.get(e["id"])
        if fit and e["view"] and "--force" not in args: print("已有視角（加 --force 重找）：", e["id"]); fit_e = False
        else: fit_e = fit
        if not fit_e and not e["view"]: print("略過 %s：views.json 沒有視角，先跑 fit" % e["id"]); continue
        e["_fit"] = fit_e; todo.append(e)
    # Blender 算圖（可平行：--jobs N 個 Blender 同時跑，每個 8 執行緒）
    groups = [[e for e in todo if e["_fit"] == fv] for fv in (True, False)]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as ex:
        futs = []
        for fv, g in zip((True, False), groups):
            for i in range(max(1, jobs)):
                part = g[i::max(1, jobs)]
                if part: futs.append(ex.submit(run_blender, part, raw, fv))
        for f in futs: f.result()
    # 視角存檔（fit）
    if fit:
        views = load_views()
        for e in todo:
            mp = os.path.join(raw, e["id"], "meta.json")
            if e["_fit"] and os.path.exists(mp):
                views[e["id"]] = json.load(open(mp, encoding="utf8"))["fit"]
        json.dump(dict(sorted(views.items())), open(VIEWS, "w", encoding="utf8"), ensure_ascii=False, indent=1)
    # 評分
    os.makedirs(os.path.join(out, "entries"), exist_ok=True)
    imgdir = IMGDIR if tag == "baseline" else os.path.join(out, "img")
    for e in todo:
        d = os.path.join(raw, e["id"]); mp = os.path.join(d, "meta.json")
        if not os.path.exists(mp):
            err = open(os.path.join(d, "error.txt"), encoding="utf8").read()[-600:] if os.path.exists(os.path.join(d, "error.txt")) else "沒有輸出"
            print("失敗 %s：%s" % (e["id"], err)); continue
        meta = json.load(open(mp, encoding="utf8"))
        try:
            if e["kind"] == "creature": r = score_creature(e, os.path.join(d, "render.png"), os.path.join(imgdir, e["id"] + ".jpg"))
            else: r = score_scene(e, os.path.join(d, "render.png"), os.path.join(d, "depth.npy"), os.path.join(imgdir, e["id"] + ".jpg"))
        except Exception:
            print("評分失敗", e["id"], traceback.format_exc()); continue
        rec = dict(id=e["id"], name=e.get("name"), group=e.get("group"), kind=e["kind"], tag=tag, model=meta["model"], tris=meta["tris"],
                   bench=BENCH_VERSION, time=time.strftime("%Y-%m-%d %H:%M:%S"), view=meta["view"], camera=meta["camera"],
                   concept=e["concept"], concept_status=e.get("concept_status"), scores=r)
        json.dump(rec, open(os.path.join(out, "entries", e["id"] + ".json"), "w", encoding="utf8"), ensure_ascii=False, indent=1)
        print("%-22s 總分 %5.1f   %s" % (e["id"], r["total"], brief(e["kind"], r)), flush=True)
    write_scores_md(tag)


def brief(kind, r):
    if kind == "creature":
        return "IoU %.3f 邊界P90 %.1f%% 比例 %.3f 主色ΔE %.1f 色塊ΔE %.1f 直方圖 %.2f 細節比 %.2f" % (
            r["iou"], r["bd_p90"], r["prop_err"], r["de_main"], r["de_grid"], r["hist_inter"], r["edge_ratio"])
    return "層mIoU %.3f ρ %.2f 結構 %.3f 色塊ΔE %.1f 直方圖 %.2f 細節比 %.2f" % (r["layer_miou"], r["depth_rho"], r["struct"], r["de_grid"], r["hist_inter"], r["edge_ratio"])


def load_tag(tag):
    return {json.load(open(p, encoding="utf8"))["id"]: json.load(open(p, encoding="utf8")) for p in sorted(glob.glob(os.path.join(RESDIR, tag, "entries", "*.json")))}


def table_rows(recs, refs, kind):
    L = []
    for e in refs:
        if e["kind"] != kind or e["id"] not in recs: continue
        r = recs[e["id"]]["scores"]; flag = {"borrowed": "（借用）", "lineup": "", "own": "", "sheet": ""}.get(e.get("concept_status"), "")
        if kind == "creature":
            L.append("| %s | %s%s | **%.1f** | %.3f | %.1f／%.1f | %.3f | %.1f | %.1f | %.2f | %.2f | %d |" % (
                e["id"], e["name"], flag, r["total"], r["iou"], r["bd_med"], r["bd_p90"], r["prop_err"], r["de_main"], r["de_grid"], r["hist_inter"], r["edge_ratio"], recs[e["id"]]["tris"]))
        else:
            L.append("| %s | %s%s | **%.1f** | %.3f | %.2f | %.3f | %.1f | %.2f | %+.1f | %+.1f | %.2f | %d |" % (
                e["id"], e["name"], flag, r["total"], r["layer_miou"], r["depth_rho"], r["struct"], r["de_grid"], r["hist_inter"], r["dL"], r["db"], r["edge_ratio"], recs[e["id"]]["tris"]))
    return L


HDR_C = ["| id | 名稱 | 總分 | 剪影 IoU | 邊界距離 中位／P90（%） | 比例誤差 | 主色 ΔE | 色塊 ΔE | 直方圖交集 | 細節比 | 三角形 |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
HDR_S = ["| id | 名稱 | 總分 | 遠中近景 mIoU | 深度順序 ρ | 結構相似 | 色塊 ΔE | 直方圖交集 | 亮度差 ΔL | 冷暖差 Δb | 細節比 | 三角形 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]


def write_scores_md(tag):
    refs = load_refs(); recs = load_tag(tag)
    L = ["# 評分結果：%s" % tag, "", "由 `bench_score.py run ... --tag %s` 產生（%s，%s）。分數解讀見 README.md。" % (tag, BENCH_VERSION, time.strftime("%Y-%m-%d %H:%M")), "",
         "## 怪物／人物", ""] + HDR_C + table_rows(recs, refs, "creature") + ["", "## 場景", ""] + HDR_S + table_rows(recs, refs, "scene")
    open(os.path.join(RESDIR, tag, "SCORES.md"), "w", encoding="utf8").write("\n".join(L) + "\n")


def cmd_compare(a, b):
    A, B = load_tag(a), load_tag(b); refs = load_refs()
    print("| id | %s | %s | 差 |" % (a, b)); print("|---|---|---|---|")
    for e in refs:
        if e["id"] in A and e["id"] in B:
            x, y = A[e["id"]]["scores"]["total"], B[e["id"]]["scores"]["total"]
            print("| %s | %.1f | %.1f | %+.1f |" % (e["id"], x, y, y - x))


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    if not argv: print(open(__file__, encoding="utf8").read().split("import os")[0]); sys.exit(0)
    c, rest = argv[0], argv[1:]
    if c == "_blender": bl_main(rest[0])
    elif c == "run": cmd_run(rest)
    elif c == "fit": cmd_run(rest, fit=True)
    elif c == "report":
        import importlib.util
        sp = importlib.util.spec_from_file_location("bench_report", os.path.join(HERE, "tools", "bench_report.py")); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
        m.main(opt(rest, "--tag", "baseline"))
    elif c == "compare": cmd_compare(rest[0], rest[1])
    elif c == "list":
        for e in load_refs(): print("%-24s %-10s %-8s %s" % (e["id"], e["kind"], e.get("concept_status"), e["model"]))
    else: raise SystemExit("不認得的指令：" + c)
