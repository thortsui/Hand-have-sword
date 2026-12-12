# 第 2 批「截面造型」共用：剪影 → 每層水平截面的「支撐線」量測（conic-lofting、support-function 共用）
#   不改任何既有共用 src：face_more_gt.py、face_pointdepth.py、face_slice.py 只 import。
#
#   核心觀念（凸幾何）：照片剪影的每一列邊緣＝一個「切平面」（含視線、碰到臉的輪廓生成點）。
#     切平面跟水平層 z 的交線＝這一層截面的一條「支撐線」：n·x＝h（n＝層內外法線方向，h＝支撐函數值）。
#     4 張照片 × 左右兩邊＝每層 8 個方向的支撐線（正面 ±X、3/4 的臉頰與後側、側面的臉前緣與後腦）。
#   量法（差分，抵消剪影門檻與相機偏差）：同一個相機把模板頭也「拍」一張剪影，
#     δh＝（照片剪影邊 − 模板剪影邊）在影像水平方向的差 → 換成切平面法線方向的位移 → 換成層內 n 方向的支撐差。
#   每層的接觸點（模板截面在 n 方向最外的點）決定這一層對應照片的哪一列（v）。
#   之後兩種方法各自把 8 個 (θ, δh) 變成整圈的位移場 D(z, φ)，套到模板頂點（xy 平面內），模板的細節（眼窩、鼻翼）全保留。
import os, sys, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M
import face_pointdepth as F
import face_slice as FS

VIEWS = ("front", "q34L", "q34R", "side")


def tmpl_mask(V, T, cam, shape):
    """模板網格用同一個相機投影 → 剪影（像素中心在三角形內＝前景）"""
    import cv2
    uv = M.project(cam, V)
    pts = np.round(uv * 8).astype(np.int32)[T]
    m = np.zeros(shape[:2], np.uint8)
    for tri in pts:          # 一次 fillPoly 多個重疊三角形會互相抵消（奇偶規則）→ 逐個填
        cv2.fillConvexPoly(m, tri, 1, lineType=cv2.LINE_8, shift=3)
    return m.astype(bool)


def smooth_rows(a, k=3):
    """列邊緣曲線（有 nan）做小視窗平均，給斜率用"""
    out = a.copy(); n = len(a)
    for i in range(n):
        w = a[max(0, i - k): i + k + 1]; w = w[np.isfinite(w)]
        out[i] = w.mean() if len(w) >= k else np.nan
    return out


def interp_row(arr, v):
    k = int(np.floor(v))
    if k < 0 or k >= len(arr) - 1: return np.nan
    a, b = arr[k], arr[k + 1]
    if not (np.isfinite(a) and np.isfinite(b)): return np.nan
    return a + (b - a) * (v - k)


def ear_boxes(mp):
    """耳朵區（模板座標）：耳屏、耳垂點附近的盒子 → 接觸點落在這裡的量測不用（正面剪影在耳朵那段量到的是耳朵，不是頭）"""
    P = mp["points"]; out = []
    for s in ("R", "L"):
        tr, eb = P.get("tragus_" + s), P.get("ear_bot_" + s)
        if tr is None or eb is None: continue
        tr = np.array(tr["xyz"]); eb = np.array(eb["xyz"])
        out.append(dict(sx=np.sign(tr[0]), xmin=abs(tr[0]) - 8.0, z0=eb[2] - 8.0, z1=eb[2] + 70.0, y0=tr[1] - 50.0, y1=tr[1] + 8.0))
    return out


def in_ear(p, z, boxes):
    for b in boxes:
        if np.sign(p[0]) == b["sx"] and abs(p[0]) >= b["xmin"] and b["z0"] <= z <= b["z1"] and b["y0"] <= p[1] <= b["y1"]:
            return True
    return False


def layers(Vt, Tt, zp, dz=2.0, lo=175.0, hi=125.0):
    """模板每層的截面點（線段端點）、凸包、平滑中心"""
    from scipy.spatial import ConvexHull
    sl = FS.Slicer(Vt, Tt)
    zs = np.arange(zp - lo, zp + hi + 1e-6, dz)
    L = []
    for z in zs:
        A, B = sl.segs(float(z))
        if len(A) < 6:
            L.append(None); continue
        P = np.vstack([A, B])
        try:
            hv = ConvexHull(P).vertices          # 逆時針
        except Exception:
            L.append(None); continue
        L.append(dict(P=P, A=A, B=B, H=P[hv], c=np.array([(P[:, 0].min() + P[:, 0].max()) / 2, (P[:, 1].min() + P[:, 1].max()) / 2])))
    # 中心沿 z 平滑（σ 10 mm），上下層射線指向一致
    ok = np.array([l is not None for l in L])
    C = np.array([l["c"] if l is not None else [np.nan, np.nan] for l in L])
    k = np.arange(len(zs))
    for j in range(2): C[:, j] = np.interp(k, k[ok], C[ok, j])
    sg = 10.0 / dz; kk = int(3 * sg); g = np.exp(-0.5 * (np.arange(-kk, kk + 1) / sg) ** 2); g /= g.sum()
    for j in range(2): C[:, j] = np.convolve(np.pad(C[:, j], kk, mode="edge"), g, "valid")
    return zs, L, C


def measure(case, Vt, Tt, P, zs, L, hero=False, keep_masks=False):
    """回傳量測 list：dict(i 層, z, th 層內法線角, dh 支撐差 mm, p 模板接觸點 xy, ht 模板支撐值, view, side, w)"""
    cams = case["cams"]; boxes = ear_boxes(case["mp"]) if P.get("ear", 1) else []
    zp = case["dm"].zp
    out, masks = [], {}
    for v in VIEWS:
        c = cams[v]; img = case["imgs"][v]
        mt = M.silhouette_mask(img, case["bg"])
        mm = tmpl_mask(Vt, Tt, c, mt.shape)
        if keep_masks: masks[v] = (mt, mm)
        Lt, Rt = M.row_extremes(mt); Lm, Rm = M.row_extremes(mm)
        R = np.asarray(c["R"], float); s = float(c["s"]); H, W = mt.shape
        lum = img.mean(2)
        for side in (-1, 1):
            at = Rt if side > 0 else Lt; am = Rm if side > 0 else Lm
            st, sm = smooth_rows(at), smooth_rows(am)
            e = side * R[0]; exy = e[:2] / np.linalg.norm(e[:2])
            for i, (z, l) in enumerate(zip(zs, L)):
                if l is None: continue
                if hero and not (P["hz0"] + zp <= z <= P["hz1"] + zp): continue
                j = int(np.argmax(l["P"] @ exy)); p = l["P"][j]
                vrow = M.project(c, np.array([p[0], p[1], z]))[0][1]
                ut, um = interp_row(at, vrow), interp_row(am, vrow)
                if not (np.isfinite(ut) and np.isfinite(um)): continue
                if ut <= 2 or ut >= W - 2 or um <= 2 or um >= W - 2: continue
                k = int(vrow)
                if k < 2 or k >= H - 3: continue
                g1 = (st[k + 2] - st[k - 2]) / 4.0 if np.isfinite(st[k + 2]) and np.isfinite(st[k - 2]) else np.nan
                g2 = (sm[k + 2] - sm[k - 2]) / 4.0 if np.isfinite(sm[k + 2]) and np.isfinite(sm[k - 2]) else np.nan
                g = np.nanmean([g1, g2]) if np.isfinite([g1, g2]).any() else 0.0
                n_img = side * np.array([1.0, -g]) / math.sqrt(1 + g * g)
                n3 = n_img[0] * R[0] + n_img[1] * R[1]
                nxy = np.linalg.norm(n3[:2])
                if nxy < P.get("nmin", 0.6): continue
                dperp = side * (ut - um) / s                          # 影像水平方向（朝外）位移 mm
                dh = dperp * abs(n_img[0]) / nxy                       # → 切平面法線位移 → 層內支撐差
                th = math.atan2(n3[1], n3[0])
                nn = np.array([math.cos(th), math.sin(th)])
                j2 = int(np.argmax(l["P"] @ nn)); p2 = l["P"][j2]; ht = float(p2 @ nn)
                if boxes and in_ear(p2, z, boxes): continue
                if abs(dh) > P.get("dmax", 15.0): continue
                if hero:
                    # 頭髮：剪影邊往內 4～30 px 平均亮度太暗＝頭髮 → 不量
                    ui = int(round(ut))
                    seg = lum[k, ui - 30: ui - 3] if side > 0 else lum[k, ui + 3: ui + 30]
                    if len(seg) and seg.mean() < P.get("hair_lum", 70.0): continue
                out.append(dict(i=i, z=float(z), th=th, dh=float(dh), p=p2, ht=ht, view=v, side=side, w=1.0))
    return (out, masks) if keep_masks else out


def smooth_series(meas, zs, sigz, gapmax=24.0, debias=0, zp=None, band=(-110.0, 30.0)):
    """同一個 (view, side) 的 δh 沿 z 做歸一化高斯平滑（缺的層：兩邊都有資料、缺口 < gapmax mm 才補）。
    debias＝1：每條序列扣掉臉部那段（瞳孔下 110～上 30 mm）δh 的中位數 → 只留「形狀起伏」，
      整條平移（解出相機跟真臉之間的基準差，標準答案實測 1～6 mm、每張照片方向不同）不要。"""
    from collections import defaultdict
    grp = defaultdict(list)
    for m in meas: grp[(m["view"], m["side"])].append(m)
    if debias in (1, 4) and zp is not None:
        for key, ms in grp.items():
            if debias == 4 and key[0] == "side": continue          # 4＝同 1，但側面照不扣（中線剖面保留絕對位置）
            dd = [m["dh"] for m in ms if band[0] <= m["z"] - zp <= band[1]]
            off = float(np.median(dd)) if len(dd) >= 5 else float(np.median([m["dh"] for m in ms]))
            for m in ms: m["dh"] -= off
    if debias in (2, 3) and zp is not None:
        # 2：每張照片只扣「整張照片水平平移」：左右兩邊在同一層的 δh 反號部分 (δ右−δ左)/2 的中位數（＝相機 t 的誤差），寬度變化保留
        # 3：同 2，但側面照不扣
        views = set(k[0] for k in grp)
        for v in views:
            if debias == 3 and v == "side": continue
            a = {m["i"]: m["dh"] for m in grp.get((v, 1), []) if band[0] <= m["z"] - zp <= band[1]}
            b = {m["i"]: m["dh"] for m in grp.get((v, -1), []) if band[0] <= m["z"] - zp <= band[1]}
            com = [(a[i] - b[i]) / 2 for i in a if i in b]
            if len(com) < 5: continue
            sh = float(np.median(com))
            for m in grp.get((v, 1), []): m["dh"] -= sh
            for m in grp.get((v, -1), []): m["dh"] += sh
    out = []
    dz = zs[1] - zs[0]
    for key, ms in grp.items():
        zi = np.array([m["z"] for m in ms]); d = np.array([m["dh"] for m in ms]); th = np.array([m["th"] for m in ms])
        idx = np.array([m["i"] for m in ms])
        # 每層：用 σz 平滑（原本有資料的層）
        for m in ms:
            if sigz > 0:
                w = np.exp(-0.5 * ((zi - m["z"]) / sigz) ** 2)
                dd = float((w * d).sum() / w.sum())
            else:
                dd = m["dh"]
            mm = dict(m); mm["dh"] = dd; out.append(mm)
        # 補缺口（例：耳朵段）
        have = set(idx.tolist())
        for i in range(idx.min(), idx.max() + 1):
            if i in have: continue
            z = zs[i]
            lo = zi[zi < z]; hi = zi[zi > z]
            if not len(lo) or not len(hi) or (hi.min() - lo.max()) > gapmax: continue
            a = int(np.argmax(np.where(zi < z, zi, -1e9))); b = int(np.argmin(np.where(zi > z, zi, 1e9)))
            f = (z - zi[a]) / (zi[b] - zi[a])
            dd = (1 - f) * d[a] + f * d[b]
            tt = th[a] + f * ((th[b] - th[a] + np.pi) % (2 * np.pi) - np.pi)
            out.append(dict(i=int(i), z=float(z), th=float(tt), dh=float(dd), p=None, ht=None, view=key[0], side=key[1], w=0.5, filled=True))
    return out


def by_layer(meas, n):
    B = [[] for _ in range(n)]
    for m in meas: B[m["i"]].append(m)
    return B


def contact_of(l, th):
    nn = np.array([math.cos(th), math.sin(th)])
    j = int(np.argmax(l["P"] @ nn)); return l["P"][j], float(l["P"][j] @ nn)


def apply_field(Vt, zs, C, Dfield, phis, decay=None):
    """Dfield：(層, J, 2) 每層在射線角 phis 的 xy 位移；頂點依 (z, φ) 雙線性內插。decay：(層,) 0～1 權重"""
    dz = zs[1] - zs[0]
    fi = (Vt[:, 2] - zs[0]) / dz
    i0 = np.clip(np.floor(fi).astype(int), 0, len(zs) - 2); f = np.clip(fi - i0, 0, 1)
    out_rng = (fi < 0) | (fi > len(zs) - 1)
    c = C[i0] * (1 - f)[:, None] + C[i0 + 1] * f[:, None]
    phi = np.arctan2(Vt[:, 1] - c[:, 1], Vt[:, 0] - c[:, 0])
    J = len(phis); dphi = 2 * np.pi / J
    pj = ((phi - phis[0]) / dphi) % J
    j0 = np.floor(pj).astype(int) % J; j1 = (j0 + 1) % J; g = pj - np.floor(pj)
    def at(ii):
        return Dfield[ii, j0] * (1 - g)[:, None] + Dfield[ii, j1] * g[:, None]
    D = at(i0) * (1 - f)[:, None] + at(i0 + 1) * f[:, None]
    D[out_rng] = 0
    V = Vt.copy(); V[:, :2] += D
    return V, D


def layer_weights(B, zs, tau=20.0, nmin=3):
    """有效層（量測 ≥ nmin）＝1；其他層往外 exp(−距離/τ) 衰減（回到模板）"""
    have = np.array([len(b) >= nmin for b in B])
    w = np.ones(len(zs))
    if not have.any(): return np.zeros(len(zs)), have
    zh = zs[have]
    for i in np.flatnonzero(~have):
        d = np.min(np.abs(zh - zs[i])); w[i] = math.exp(-d / tau)
    return w, have


def nearest_fill(Dfield, have, zs, w):
    """沒量測的層：位移用最近有效層的 × 衰減權重"""
    out = Dfield.copy(); hi = np.flatnonzero(have)
    if not len(hi): return out * 0
    for i in np.flatnonzero(~have):
        j = hi[np.argmin(np.abs(zs[hi] - zs[i]))]
        out[i] = Dfield[j] * w[i]
    return out


# ---------------------------------------------------------------------------------------------
# 標準答案 case 快取（BA 相機解一次就存；照片每次重讀）
# ---------------------------------------------------------------------------------------------
def gt_case_cached(h):
    import pickle
    import face_pointdepth_gt as G
    d = os.path.join(M.FM, "out", "sections_cache"); os.makedirs(d, exist_ok=True)
    p = os.path.join(d, "%s_%s.pkl" % (h, os.environ.get("FM_CAM", "ba")))
    if os.path.exists(p):
        cs = pickle.load(open(p, "rb"))
        M.ctx()
        cs["imgs"] = {v: G.photo_of(h, G.SCEN["base"]["img"][v]) for v in F.VIEWS}
        cs["mp"] = M._C["mp"]; cs["dm"] = M._C["dm"]
        return cs
    cs = M.gt_case(h)
    sv = {k: v for k, v in cs.items() if k not in ("imgs", "mp", "dm")}
    pickle.dump(sv, open(p, "wb"))
    return cs


# ---------------------------------------------------------------------------------------------
# 共用流程：量測 → 每層位移場（由方法給 field_fn）→ 套到模板
# ---------------------------------------------------------------------------------------------
J_RAYS = 180


def build(case, Vt, Tt, P, field_fn, hero=False, keep=False):
    import time
    zs, L, C = layers(Vt, Tt, case["dm"].zp, P.get("dz", 2.0))
    meas = measure(case, Vt, Tt, P, zs, L, hero=hero)
    for m in meas:                      # 每個視角各自的增益（側面剖面、3/4、正面）
        m["dh"] *= P.get({"side": "gside", "front": "gfront"}.get(m["view"], "g34"), 1.0)
    if P.get("back", 1) == 0:           # 只用前半圈的方向（後腦、耳後離 gauge 點遠，相機基準誤差大）
        meas = [m for m in meas if math.sin(m["th"]) > P.get("back_s", -0.3)]
    sm = smooth_series([dict(m) for m in meas], zs, P.get("sigz", 3.0), debias=int(P.get("debias", 0)), zp=case["dm"].zp)
    B = by_layer(sm, len(zs))
    phis = np.linspace(-np.pi, np.pi, J_RAYS, endpoint=False)
    Df = np.zeros((len(zs), J_RAYS, 2)); info = [None] * len(zs)
    nmin = int(P.get("nmin_layer", 3))
    for i in range(len(zs)):
        if L[i] is None or len(B[i]) < nmin: continue
        for m in B[i]:
            if m.get("p") is None: m["p"], m["ht"] = contact_of(L[i], m["th"])
        psx = P.get("psx", 0.0)
        if psx > 0:
            # 變體：側面剖面（側面照臉前緣）那條不進整圈內插，改成中線附近的高斯側向衰減（σx＝psx mm，同 face_slice 的做法）
            prof = [m for m in B[i] if m["view"] == "side" and math.sin(m["th"]) > 0.8]
            rest = [m for m in B[i] if not (m["view"] == "side" and math.sin(m["th"]) > 0.8)]
            Df[i], info[i] = field_fn(L[i], C[i], rest, phis, P) if len(rest) >= 2 else (np.zeros((len(phis), 2)), None)
            if prof:
                m = prof[0]; n = np.array([math.cos(m["th"]), math.sin(m["th"])])
                r, d = FS.ray_ring(L[i]["A"], L[i]["B"], C[i], len(phis))
                r = np.roll(r, -len(phis) // 2); d = np.roll(d, -len(phis) // 2, 0)
                X = C[i] + d * np.nan_to_num(r, nan=0.0)[:, None]
                wgt = np.exp(-0.5 * ((X[:, 0] - m["p"][0]) / psx) ** 2) * (X[:, 1] > C[i][1])
                Df[i] += (m["dh"] * wgt)[:, None] * n[None, :]
        else:
            Df[i], info[i] = field_fn(L[i], C[i], B[i], phis, P)
    for i in range(len(zs)):
        if L[i] is None or len(B[i]) < nmin: B[i] = []
    w, have = layer_weights(B, zs, P.get("tau", 20.0), nmin)
    Df = nearest_fill(Df, have, zs, w)
    fsz = P.get("fsz", 2.0) / (zs[1] - zs[0])
    if fsz >= 0.5:
        kk = int(math.ceil(3 * fsz)); g = np.exp(-0.5 * (np.arange(-kk, kk + 1) / fsz) ** 2); g /= g.sum()
        Pp = np.pad(Df, ((kk, kk), (0, 0), (0, 0)), mode="edge")
        Df = sum(g[j] * Pp[j:j + len(Df)] for j in range(2 * kk + 1))
    gain = P.get("gain", 1.0)
    V, D = apply_field(Vt, zs, C, Df * gain, phis)
    ex = dict(n_meas=len(meas), n_layers=int(have.sum()), zs=zs, C=C, Df=Df, phis=phis)
    if keep: ex.update(L=L, B=B, meas=meas, info=info)
    return V, ex


def run_gt(heads, P, field_fn, key, tag, save_heads=("t01", "v01")):
    import time
    out = os.path.join(M.FM, "out", key)
    rows, t0 = [], time.time()
    Vm, Tm = M.model_mesh()
    for h in heads:
        case = gt_case_cached(h)
        V, ex = build(case, Vm, Tm, P, field_fn)
        r = M.evaluate(V, Tm, case, key); r["n_meas"] = ex["n_meas"]; r["n_layers"] = ex["n_layers"]
        rows.append(r)
        print("  %s 量測 %d 層 %d 固定 %.2f/%.2f 中線 %.2f 面 %.2f/%.2f/%.2f 偏 %+.2f (模型 %.2f/%.2f %.2f %.2f/%.2f) %.0fs" % (
            h, r["n_meas"], r["n_layers"], r["fixed_med"], r["fixed_p90"], r["mid_rms"], r["surf_med"], r["surf_p90"], r["surf_rms"],
            r["surf_bias"], r["model_fixed_med"], r["model_fixed_p90"], r["model_mid_rms"], r["model_surf_med"], r["model_surf_p90"], time.time() - t0), flush=True)
        if h in save_heads:
            M.save_mesh(os.path.join(out, "gt_%s%s.npz" % (h, tag)), V, Tm)
    s = M.summarize(rows)
    print(M.fmt_row(key + tag, s), flush=True)
    M.jsave(dict(rows=rows, summary=s, params=P), os.path.join(out, "eval%s.json" % tag))
    return s


HERO_P = dict(hz0=-125.0, hz1=70.0, hair_lum=70.0)


def run_hero(P, field_fn, key):
    out = os.path.join(M.FM, "out", key)
    case = M.hero_case()
    Vt, Tt = M.hero_head_mesh()
    PP = dict(P); PP.update(HERO_P)
    V, ex = build(case, Vt, Tt, PP, field_fn, hero=True, keep=True)
    M.save_mesh(os.path.join(out, "hero.npz"), V, Tt)
    M.save_mesh(os.path.join(out, "hero_model.npz"), Vt, Tt)
    Dm = F.raster_depth(Vt, Tt, case["dm"]); Dr = F.raster_depth(V, Tt, case["dm"])
    np.savez_compressed(os.path.join(out, "hero_depth.npz"), D0=Dm, D=Dr, xs=case["dm"].xs, zs=case["dm"].zs)
    mv = np.linalg.norm(V - Vt, axis=1)
    msg = dict(n_meas=ex["n_meas"], n_layers=ex["n_layers"], move_med=float(np.median(mv[mv > 0])) if (mv > 0).any() else 0,
               move_p90=float(np.quantile(mv, 0.9)), move_max=float(mv.max()))
    M.jsave(msg, os.path.join(out, "hero_stats.json"))
    print("hero", msg)
    # 示意圖資料：三層（眼、鼻、嘴）的截面、量測、位移場；四張剪影（照片、模板）
    zp = case["dm"].zp; fd = {}
    for nm, dzz in (("eye", 0.0), ("nose", -35.0), ("mouth", -68.0)):
        i = int(np.argmin(np.abs(ex["zs"] - (zp + dzz))))
        l = ex["L"][i]
        if l is None: continue
        B = ex["B"][i]
        fd[nm + "_z"] = ex["zs"][i]; fd[nm + "_P"] = l["P"]; fd[nm + "_H"] = l["H"]; fd[nm + "_c"] = ex["C"][i]
        fd[nm + "_D"] = ex["Df"][i]
        fd[nm + "_m"] = np.array([[m["th"], m["dh"], m["p"][0], m["p"][1], m["ht"]] for m in B if m.get("p") is not None]).reshape(-1, 5)
        fd[nm + "_mv"] = np.array(["%s%+d" % (m["view"], m["side"]) for m in B if m.get("p") is not None])
    fd["phis"] = ex["phis"]; fd["zs"] = ex["zs"]; fd["Dmag"] = np.linalg.norm(ex["Df"], axis=2)
    allm = ex["meas"]
    fd["meas_all"] = np.array([[m["z"], m["th"], m["dh"]] for m in allm]).reshape(-1, 3)
    fd["meas_view"] = np.array(["%s%+d" % (m["view"], m["side"]) for m in allm])
    np.savez_compressed(os.path.join(out, "hero_fig.npz"), **fd)
    _, masks = measure(case, Vt, Tt, PP, ex["zs"][:1], ex["L"][:1], hero=True, keep_masks=True)
    np.savez_compressed(os.path.join(out, "hero_masks.npz"), **{v + "_photo": m[0] for v, m in masks.items()}, **{v + "_tmpl": m[1] for v, m in masks.items()})
    return V, Tt, ex


# ---------------------------------------------------------------------------------------------
# 網頁圖（本機：python -X utf8 src/face_more_sections.py figs <key> <資料夾 face_more/<key>> <網頁 img 夾> [算圖夾]）
# ---------------------------------------------------------------------------------------------
TITLE = {"conic-lofting": "圓錐曲線放樣（Liming 飛機外形放樣）", "support-function": "支撐函數截面（凸幾何）"}
VLAB = dict(front="正面", q34L="3/4 左", q34R="3/4 右", side="側面")


def _font(n):
    from PIL import ImageFont
    for f in (r"C:\Windows\Fonts\msjhbd.ttc", r"C:\Windows\Fonts\msjh.ttc"):
        if os.path.exists(f): return ImageFont.truetype(f, n)
    return ImageFont.load_default()


def figs(key, d, web, rdir=None):
    import json as _j
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from PIL import Image
    plt.rcParams["font.family"] = ["Microsoft JhengHei", "sans-serif"]; plt.rcParams["axes.unicode_minus"] = False
    fd = np.load(os.path.join(d, "hero_fig.npz")); mk = np.load(os.path.join(d, "hero_masks.npz"))
    dep = np.load(os.path.join(d, "hero_depth.npz"))
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
    ph = os.path.join(root, "assets", "concept", "characters-v5", "photo")
    PHOTO = dict(front="01-hero-photo-front.jpg", q34L="01-hero-photo-34L.jpg", q34R="01-hero-photo-34R.jpg", side="01-hero-photo-sideR.jpg")
    fig = plt.figure(figsize=(16, 15))
    gs = fig.add_gridspec(3, 4, height_ratios=[0.95, 1.05, 1.0], hspace=0.38, wspace=0.42)
    fig.suptitle("%s（%s）\n每層水平截面：剪影給 8 條支撐線 → 整圈位移 → 套到模板頭" % (TITLE[key], key), fontsize=16, y=0.995)
    # ① 剪影：照片（藍）vs 模板頭用同一個相機拍的剪影（橘）
    for j, v in enumerate(("front", "q34L", "q34R", "side")):
        ax = fig.add_subplot(gs[0, j])
        im = np.asarray(Image.open(os.path.join(ph, PHOTO[v])).convert("L"))
        ax.imshow(im, cmap="gray", alpha=0.75)
        ax.contour(mk[v + "_photo"].astype(float), [0.5], colors=["#1f6feb"], linewidths=1.2)
        ax.contour(mk[v + "_tmpl"].astype(float), [0.5], colors=["#f28c28"], linewidths=1.2)
        ax.set_xlim(150, 1260); ax.set_ylim(1250, 100); ax.axis("off")
        ax.set_title("① %s：照片剪影（藍）vs 模板剪影（橘）\n每一列邊緣的差＝一條支撐線的 δh" % VLAB[v], fontsize=10.5)
    # ② 三層俯視：模板截面（灰）、模板支撐線（虛線）、照片量到的支撐線（實線）、結果截面（紅）
    cols = {"front": "#1f6feb", "q34L": "#2da44e", "q34R": "#8250df", "side": "#cf222e"}
    for j, nm in enumerate(("eye", "nose", "mouth")):
        if nm + "_P" not in fd: continue
        ax = fig.add_subplot(gs[1, j])
        P = fd[nm + "_P"]; c = fd[nm + "_c"]; D = fd[nm + "_D"]; phis = fd["phis"]
        phi = np.arctan2(P[:, 1] - c[1], P[:, 0] - c[0])
        Dx = np.interp(phi, phis, D[:, 0], period=2 * np.pi); Dy = np.interp(phi, phis, D[:, 1], period=2 * np.pi)
        ax.scatter(P[:, 0], P[:, 1], s=0.6, c="#999999")
        ax.scatter(P[:, 0] + Dx, P[:, 1] + Dy, s=0.6, c="#d1242f")
        for (th, dh, px, py, ht), vv in zip(fd[nm + "_m"], fd[nm + "_mv"]):
            n = np.array([math.cos(th), math.sin(th)]); t = np.array([-n[1], n[0]]); p = np.array([px, py])
            col = cols.get(vv[:-2], "k")
            for hh, ls in ((ht, "--"), (ht + dh, "-")):
                q = p + (hh - ht) * n
                ax.plot([q[0] - 28 * t[0], q[0] + 28 * t[0]], [q[1] - 28 * t[1], q[1] + 28 * t[1]], ls, c=col, lw=1)
            ax.plot(*p, "o", c=col, ms=3)
        ax.set_aspect("equal"); ax.grid(alpha=0.3)
        ax.set_title("② %s層（z %+.0f mm）俯視\n灰＝模板　紅＝結果　虛→實＝支撐線" % (
            dict(eye="眼睛", nose="鼻子", mouth="嘴巴")[nm], fd[nm + "_z"] - 1597.5), fontsize=10.5)
        ax.set_xlabel("x mm（角色右 +）"); ax.set_ylabel("y mm（臉朝前 +）")
    # ③ 位移場 |D|(z, φ)
    ax = fig.add_subplot(gs[1, 3])
    Dm = fd["Dmag"]; zs = fd["zs"]
    imh = ax.imshow(Dm, aspect="auto", origin="lower", extent=[-180, 180, zs[0] - 1597.5, zs[-1] - 1597.5], cmap="magma", vmin=0, vmax=max(4, np.quantile(Dm, 0.98)))
    plt.colorbar(imh, ax=ax, fraction=0.05, label="mm")
    ax.set_xlabel("射線角 φ（90°＝臉正前）"); ax.set_ylabel("高度（瞳孔 0）mm")
    ax.set_title("③ 每層整圈位移大小 |D|(z, φ)\n%s" % ("相鄰接觸點之間用圓錐曲線差" if key == "conic-lofting" else "8 個 δh → 低階傅立葉 h(θ) → δh n＋δh′ t"), fontsize=10.5)
    # ④ 量測 δh（全部層）
    ax = fig.add_subplot(gs[2, 0:2])
    ma = fd["meas_all"]; mv = fd["meas_view"]
    for vv in sorted(set(mv.tolist())):
        s_ = mv == vv
        ax.plot(ma[s_, 0] - 1597.5, ma[s_, 2], ".", ms=3, label="%s %s（θ≈%.0f°）" % (VLAB[vv[:-2]], "右邊" if vv.endswith("+1") else "左邊", np.degrees(np.median(ma[s_, 1]))))
    ax.axhline(0, c="k", lw=0.8); ax.legend(fontsize=8, ncol=2); ax.grid(alpha=0.3)
    ax.set_xlabel("高度（瞳孔 0）mm"); ax.set_ylabel("δh mm（照片 − 模板，外 +）")
    ax.set_title("④ 主角：每條剪影支撐線的 δh（頭髮、耳朵段、太斜的列不量）", fontsize=10.5)
    # ⑤ 主角正面深度變化
    ax = fig.add_subplot(gs[2, 2])
    dd = dep["D"] - dep["D0"]; xs, zz = dep["xs"], dep["zs"]
    imh = ax.imshow(dd, origin="lower", extent=[xs[0], xs[-1], zz[0] - 1597.5, zz[-1] - 1597.5], cmap="RdBu_r", vmin=-6, vmax=6)
    plt.colorbar(imh, ax=ax, fraction=0.05, label="ΔY mm（紅＝往前）")
    ax.set_xlim(-75, 75); ax.set_title("⑤ 主角：結果 − 原頭（正面深度）", fontsize=10.5); ax.set_xlabel("x mm")
    # ⑥ 標準答案比較
    ax = fig.add_subplot(gs[2, 3])
    S_ = _j.load(open(os.path.join(d, "eval_test_ba.json"), encoding="utf-8"))["summary"]
    rows = [("中性模型", S_["model_fixed_med"], S_["model_fixed_p90"], S_["model_mid_rms"], S_["model_surf_med"]),
            ("點深度工具", 1.0, 3.0, 2.0, np.nan), ("ict3dmm", 0.55, 2.5, 1.4, 1.2), ("krig", 1.3, 3.1, 2.1, 1.6),
            (key, S_["fixed_med"], S_["fixed_p90"], S_["mid_rms"], S_["surf_med"])]
    lab = ["固定點中位", "固定點P90", "中線RMS", "正面深度中位"]
    x = np.arange(4); w = 0.16
    for k, r in enumerate(rows):
        ax.bar(x + (k - 2) * w, r[1:], w, label=r[0], color=["#bbbbbb", "#8c959f", "#57606a", "#0969da", "#d1242f"][k])
    ax.set_xticks(x); ax.set_xticklabels(["固定點\n中位", "固定點\nP90", "中線\nRMS", "正面深度\n中位"], fontsize=9); ax.set_ylabel("mm（越低越好）"); ax.legend(fontsize=8)
    ax.set_title("⑥ 標準答案驗收組 v01～v04（FM_CAM=ba）", fontsize=10.5)
    os.makedirs(web, exist_ok=True)
    import io
    buf = io.BytesIO(); fig.savefig(buf, dpi=100, facecolor="white", bbox_inches="tight"); buf.seek(0)
    im = Image.open(buf).convert("RGB"); im = im.resize((1500, int(im.height * 1500 / im.width)), Image.LANCZOS)
    im.save(os.path.join(web, key + "_proc.jpg"), quality=85); im.save(os.path.join(d, key + "_proc.jpg"), quality=85)
    print("存", key + "_proc.jpg", im.size)
    if rdir: skin_compose(key, rdir, web, d)


def skin_compose(key, rdir, web, d):
    from PIL import Image, ImageDraw
    S = 500; BGC = (186, 186, 188); views = ("front", "q34", "side")
    rows = [("a", "%s（統一膚色）" % TITLE[key]), ("b", "原主角頭（模板，統一膚色）")]
    W = Image.new("RGB", (S * 3, S * 2 + 40), BGC); dr = ImageDraw.Draw(W)
    for i, (r, lab) in enumerate(rows):
        for j, v in enumerate(views):
            im = Image.open(os.path.join(rdir, "%s__%s__%s.png" % (key, r, v))).convert("RGBA").resize((S, S), Image.LANCZOS)
            b = Image.new("RGB", (S, S), BGC); b.paste(im, mask=im.split()[3]); W.paste(b, (j * S, 40 + i * S))
        dr.text((12, 40 + i * S + 8), lab, fill=(20, 20, 20), font=_font(22))
    dr.text((12, 6), "主角貼膚色三視角：正面／3/4／側面（上＝%s，下＝原頭）" % key, fill=(20, 20, 20), font=_font(22))
    W.save(os.path.join(web, key + "_skin.jpg"), quality=85); W.save(os.path.join(d, key + "_skin.jpg"), quality=85)
    print("存", key + "_skin.jpg", W.size)


if __name__ == "__main__":
    if sys.argv[1] == "figs":
        figs(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5] if len(sys.argv) > 5 else None)
    elif sys.argv[1] == "skin":
        skin_compose(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5])
