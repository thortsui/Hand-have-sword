# -*- coding: utf-8 -*-
# 分層設色（tone）：在 bench 參考視角的算圖上，按「每個像素打到哪個材質」預測改材質底色後的畫面，
# 用 bench 同一套場景分數（色塊ΔE、直方圖、結構、細節；遠中近景與深度順序不受顏色影響）＋正則化求每個材質的調色參數。
# 每個材質 4 個參數：明度 log 增益 v、冷暖 t（R↑B↓）、綠洋紅 q、飽和度 log s。發光材質（名字含 glow/emissive）不動。
# 用法：python tone_opt.py <群組> [--base <raw 資料夾>] [--out work/<群組>_tone.json] [--reg 1.0]
#   群組：ss-scene-bakery …（單一場景）｜street（5 個視角一起解，同一個 street.glb）
#   --base：基底算圖的 raw 資料夾（預設 results/baseline/raw；密度版先在 DGX 跑出算圖再拿來當基底）
import os, sys, json, time
import numpy as np
from PIL import Image
try:
    from scipy.optimize import minimize
except ImportError:   # DGX 的 bench 容器沒有 scipy → 用下面的座標下降（同樣有邊界、同樣的目標函數）
    minimize = None


def coord_descent(f, x0, bounds, maxfev=2500):
    x = np.array(x0, float); lo = np.array([b[0] for b in bounds]); hi = np.array([b[1] for b in bounds]); st = (hi - lo) * 0.25
    fx = f(x); n = 1
    while n < maxfev and (st > (hi - lo) * 0.01).any():
        moved = False
        for i in range(len(x)):
            if st[i] <= (hi[i] - lo[i]) * 0.01: continue
            for d in (1, -1):
                y = x.copy(); y[i] = np.clip(x[i] + d * st[i], lo[i], hi[i])
                if y[i] == x[i]: continue
                fy = f(y); n += 1
                if fy < fx - 1e-4: x, fx, moved = y, fy, True; break
        if not moved: st *= 0.5
    class R: pass
    r = R(); r.x = x; r.fun = fx; r.nfev = n; return r
HERE = os.path.dirname(os.path.abspath(__file__)); TD = os.path.dirname(HERE); BENCH = os.path.abspath(os.path.join(TD, "..", ".."))
sys.path.insert(0, BENCH); import bench_score as B

STREET = ["street-bakery", "street-flower", "street-lane", "street-cottage", "street-gate"]
BOUNDS = {"story": [(-0.5, 0.7), (-0.15, 0.15), (-0.05, 0.05), (-0.4, 0.15)],   # 防過擬合：明度 ×0.6～1.65、色相只能小偏移 → 材質還認得出是同一種（第一版 ±0.9/±0.4 把城門木門漂成灰綠，見 NOTES）
          "street": [(-0.35, 0.35), (-0.15, 0.15), (-0.1, 0.1), (-0.3, 0.2)]}   # 商店街借用概念圖＋白天慶典風 → 範圍收緊，不准把街道整個壓暗
TV, QV = np.array([0.5, 0, -0.5]), np.array([-0.5, 1, -0.5])
LUMW = np.array([0.2126, 0.7152, 0.0722])


def lin(u8): c = np.asarray(u8, float) / 255; return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
def srgb(l): l = np.clip(l, 0, 1); return 255 * np.where(l <= 0.0031308, l * 12.92, 1.055 * l ** (1 / 2.4) - 0.055)


def grade(c, p):   # c：線性 RGB (...,3)；p：(v,t,q,s)
    g = np.exp(p[0] + p[1] * TV + p[2] * QV); c = c * g; L = (c @ LUMW)[..., None]
    return L + np.exp(p[3]) * (c - L)


def score_arr(e, crgb, rrgb, dc, dr):
    lm, _, _ = B.layer_miou(dc, dr); rho = B.spearman(dc[::4, ::4], dr[::4, ::4]); st = B.orient_sim(crgb, rrgb)
    lc_, lr_ = B.srgb_to_lab(crgb), B.srgb_to_lab(rrgb)
    hint = float(np.minimum(B.lab_hist(lc_.reshape(-1, 3)), B.lab_hist(lr_.reshape(-1, 3))).sum())
    H, W = B.SA_H, B.SA_W; cells = []
    for i in range(4):
        for j in range(6):
            sl = (slice(H * i // 4, H * (i + 1) // 4), slice(W * j // 6, W * (j + 1) // 6))
            cells.append(float(B.de2000(lc_[sl].reshape(-1, 3).mean(0), lr_[sl].reshape(-1, 3).mean(0))))
    ec, er = B.gray_edges(crgb)[0], B.gray_edges(rrgb)[0]; ratio = er / ec if ec > 1e-6 else 0.0
    de = float(np.median(cells))
    sub = dict(lay=B.clamp01((lm - 0.2) / 0.6), rho=B.clamp01(rho), struct=B.clamp01((st - 0.6) / 0.4),
               col=float(np.mean([B.clamp01(1 - de / 40.0), hint])), det=float(min(ratio, 1 / ratio)) if ratio > 0 else 0.0)
    tot = 100 * (0.25 * sub["lay"] + 0.15 * sub["rho"] + 0.20 * sub["struct"] + 0.30 * sub["col"] + 0.10 * sub["det"])
    return dict(total=tot, de_grid=de, hist=hint, struct=st, edge_ratio=ratio, dL=float(lr_[..., 0].mean() - lc_[..., 0].mean()),
                db=float(lr_[..., 2].mean() - lc_[..., 2].mean()), sub=sub)


def layer_stats(img, dc):   # 概念圖深度三等分位 → 近／中／遠 各層平均 Lab（分層設色的對照表）
    lab = B.srgb_to_lab(img); t = B.terciles(dc); return [lab[t == k].mean(0).round(1).tolist() for k in range(3)]


def load_view(vid, base):
    refs = {e["id"]: e for e in B.load_refs()}; e = refs[vid]
    crgb = np.asarray(Image.open(os.path.join(B.REFDIR, vid + "_concept.png")).convert("RGB").resize((B.SA_W, B.SA_H), Image.LANCZOS)).astype(float)
    rrgb = np.asarray(Image.open(os.path.join(base, vid, "render.png")).convert("RGB").resize((B.SA_W, B.SA_H), Image.LANCZOS)).astype(float)
    z = np.load(os.path.join(TD, "work", vid + "_matid.npz"))
    return dict(id=vid, e=e, crgb=crgb, rlin=lin(rrgb), r0=rrgb, mat=z["mat"], names=list(z["names"]),
                dc=B.concept_depth(e, B.SA_W, B.SA_H), dr=np.load(os.path.join(base, vid, "depth.npy")))


def main():
    a = sys.argv[1:]; grp = a[0]
    base = a[a.index("--base") + 1] if "--base" in a else os.path.join(B.RESDIR, "baseline", "raw")
    out = a[a.index("--out") + 1] if "--out" in a else os.path.join(TD, "work", grp + "_tone.json")
    reg = float(a[a.index("--reg") + 1]) if "--reg" in a else 1.0
    vids = STREET if grp == "street" else [grp]; bnd = BOUNDS["street" if grp == "street" else "story"]
    V = [load_view(v, base) for v in vids]
    cov = {}
    for v in V:
        for k, n in enumerate(v["names"]): cov[n] = cov.get(n, 0) + float((v["mat"] == k).mean()) / len(V)
    mats = sorted([n for n, c in cov.items() if c >= 0.003 and "glow" not in n.lower() and "emiss" not in n.lower()], key=lambda n: -cov[n])
    print(grp, "可調材質", len(mats), [(m, round(cov[m], 3)) for m in mats], flush=True)
    for v in V:   # 每個視角：材質 → 像素遮罩
        v["masks"] = [(i, v["mat"] == v["names"].index(m)) for i, m in enumerate(mats) if m in v["names"]]
    # 第二輪（--calib <第一輪 tag>）：第一輪在 DGX 真的算圖後，估每個材質「底色只影響多少比例」f（其餘是鏡面反射、環境光反彈，不隨底色變）
    #   f ＝ median[(新亮度 − 舊亮度) / (全部照底色變時的亮度 − 舊亮度)]；之後預測用 c' ＝ c + f·(grade(c) − c)
    F = {m: 1.0 for m in mats}
    if "--calib" in a:
        ctag = a[a.index("--calib") + 1]; P1 = json.load(open(os.path.join(TD, "work", "pass1", grp + "_tone.json"), encoding="utf8"))["params"]; fs = {}
        for v in V:
            n = lin(np.asarray(Image.open(os.path.join(B.RESDIR, ctag, "raw", v["id"], "render.png")).convert("RGB").resize((B.SA_W, B.SA_H), Image.LANCZOS)).astype(float))
            for i, mk in v["masks"]:
                m = mats[i]; p1 = P1.get(m)
                if not p1 or mk.sum() < 50: continue
                b = v["rlin"][mk]; full = grade(b, np.array([p1["v"], p1["t"], p1["q"], p1["s"]])); lb, lf, ln = b @ LUMW, full @ LUMW, n[mk] @ LUMW
                ok = np.abs(lf - lb) > 0.004
                if ok.sum() > 30 and abs(np.median(lf[ok] / np.maximum(lb[ok], 1e-4)) - 1) > 0.08: fs.setdefault(m, []).extend(((ln - lb)[ok] / (lf - lb)[ok]).tolist())
        fs = {m: float(np.clip(np.median(x), 0.1, 1.0)) for m, x in fs.items()}; fdef = float(np.median(list(fs.values()))) if fs else 0.4
        F = {m: fs.get(m, fdef) for m in mats}; print("底色影響比例 f", {m: round(x, 2) for m, x in F.items()}, flush=True)
    def render(v, P):
        c = v["rlin"].copy()
        for i, mk in v["masks"]: c[mk] = v["rlin"][mk] + F[mats[i]] * (grade(v["rlin"][mk], P[i]) - v["rlin"][mk])
        # 原圖 8-bit 量化後已經截過頂（亮處 255）：未調的像素用原值，避免來回轉換誤差
        out = v["r0"].copy(); anyk = np.zeros(v["mat"].shape, bool)
        for _, mk in v["masks"]: anyk |= mk
        out[anyk] = srgb(c[anyk]); return out
    def obj(x):
        P = x.reshape(-1, 4); s = np.mean([score_arr(v["e"], v["crgb"], render(v, P), v["dc"], v["dr"])["total"] for v in V])
        return -s + reg * float((P ** 2).sum())
    n = len(mats); x0 = np.zeros(n * 4); t0 = time.time()
    b0 = [score_arr(v["e"], v["crgb"], v["r0"], v["dc"], v["dr"]) for v in V]
    print("基準（本機重算）", [round(b["total"], 2) for b in b0], flush=True)
    mf = 2500 if grp != "street" else 1500
    res = minimize(obj, x0, method="Powell", bounds=bnd * n, options=dict(maxfev=mf, xtol=1e-2, ftol=1e-3)) if (minimize and "--cd" not in a) else coord_descent(obj, x0, bnd * n, mf)
    P = res.x.reshape(-1, 4); b1 = [score_arr(v["e"], v["crgb"], render(v, P), v["dc"], v["dr"]) for v in V]
    print("預測", [round(b["total"], 2) for b in b1], "評估", res.nfev, "次", round(time.time() - t0), "秒", flush=True)
    rep = dict(group=grp, views=vids, base=base, reg=reg, bounds=bnd, f=F, calib=(a[a.index("--calib") + 1] if "--calib" in a else None),
               params={m: dict(v=round(float(P[i, 0]), 4), t=round(float(P[i, 1]), 4), q=round(float(P[i, 2]), 4), s=round(float(P[i, 3]), 4), cov=round(cov[m], 4)) for i, m in enumerate(mats)},
               pred={v["id"]: dict(before={k: (round(x, 3) if isinstance(x, float) else x) for k, x in b.items() if k != "sub"},
                                   after={k: (round(x, 3) if isinstance(x, float) else x) for k, x in c.items() if k != "sub"},
                                   layers_concept=layer_stats(v["crgb"], v["dc"]), layers_before=layer_stats(v["r0"], v["dc"]),
                                   layers_after=layer_stats(render(v, P), v["dc"])) for v, b, c in zip(V, b0, b1)})
    json.dump(rep, open(out, "w", encoding="utf8"), ensure_ascii=False, indent=1)
    for v in V: Image.fromarray(render(v, P).clip(0, 255).astype(np.uint8)).save(os.path.join(TD, "work", v["id"] + "_pred.png"))


if __name__ == "__main__": main()
