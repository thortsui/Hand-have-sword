# 主角臉部新方法 key=lines-fairing「型線光順（造船 fairing）」（2026-12-12，Claude）
#
# 來源領域：造船。船體外形用三組型線表示：水線（水平切）、縱剖線（平行中線的縱切）、橫剖線（站位切），
#   放樣師用「壓條」（細長木條，最小應變能）把每條線壓順，三組線在交點必須三方一致，反覆調到全部順又一致。
#   Class-A 汽車外形的「曲率梳」檢查（∫κ′² 最小）一起併在這裡。
#
# 人臉對應（模型座標 mm，+X 角色右、+Y 前、+Z 上；臉的「深度」Y＝船的半寬）：
#   輸入：任何一個方法的結果網格（標準答案：krig、featcurve-rubbersheet、face_slice、profile-network 各做一次）。
#   ① 把網格的正面深度 D(x,z)（1 mm 格）切出三組型線：
#      水線   ＝每 4 mm 一條水平線 z＝常數 → Y(x)
#      縱剖線 ＝x＝0、±10、±20、±30、±40 → Y(z)
#      橫剖線 ＝深度等值線 Y＝常數（每 5 mm，臉上的「站位」）→ 平面曲線 (x(s), z(s))
#   ② 每條線做壓條光順：min λ·Σ(Δ³)² ＋ Σ(線 − 原線)²（三階差分≈曲率變化 κ′），
#      量測點是硬約束（BA 具名點、側面剪影中線），斷裂線（鼻唇溝、唇紅邊、口裂、眼裂，breakline-tin 同一組線）
#      上的點固定，而且跨過斷裂線的差分不算（不把折線壓平）。
#   ③ 三方一致：三組線的修正量全部放進同一張格子，用薄板（thin-plate，∇⁴）最小平方合成一個修正場（薄膜會在線與線之間做出折角） → 交點自動取平均；
#      加回 D 後重新切線，再光順，反覆 n_it 次。
#   ④ 修正場拉回網格：最前面那層的頂點沿 Y 移（同 profile-network 的 deform 帶寬）。
#   報告「光順前後」的分數差。
#
# 用法（DGX ~/projects/face-more）：
#   docker compose run --rm -T -e FM_CAM=ba fm python -X utf8 /fm/src/face_more_lines-fairing.py prep --set all     （各輸入方法的網格存檔）
#   docker compose run --rm -T -e FM_CAM=ba fm python -X utf8 /fm/src/face_more_lines-fairing.py sweep --set tune --inputs krig,pn --opts "lam=20;lam=80"
#   docker compose run --rm -T fm python -X utf8 /fm/src/face_more_lines-fairing.py hero --input pn
#   docker compose run --rm -T -e FM_CAM=ba fm python -X utf8 /fm/src/face_more_lines-fairing.py figs
import os, sys, json, math, time, importlib.util
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as FM          # noqa: E402
F, G = FM.F, FM.G
import scipy.sparse as sp          # noqa: E402
from scipy.sparse.linalg import spsolve          # noqa: E402

KEY = "lines-fairing"
OUTD = os.path.join(FM.FM, "out", KEY)
IND = os.path.join(OUTD, "inputs")
SRC = os.path.dirname(os.path.abspath(__file__))
DEF = dict(lam=40.0, lam_s=40.0, wl_dz=4.0, bt="0,10,20,30,40", st_dy=5.0, n_it=3, mu=0.3, w_line=1.0, w_sec=0.5,
           bl_r=1.5, pt_r=1.5, mid_hard=1, sec_clip=3.0, w_band=12.0, wl=1, btk=1, sec=1, bl=1, hard=1)
# lam：水線／縱剖線壓條強度（三階差分權重，格距 1 mm）；lam_s：橫剖線（等深線）壓條強度；mu：合成修正場的薄板平滑
# bl_r：斷裂線保護半徑 mm；pt_r：具名點硬約束半徑；mid_hard：中線 x=0（側面剪影量的）當硬約束
INPUTS = ("krig", "featcurve", "slice", "pn")


def load_mod(name, fn):
    s = importlib.util.spec_from_file_location(name, os.path.join(SRC, fn))
    m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m


_MODS = {}


def mod(k):
    if k not in _MODS:
        _MODS[k] = load_mod(k, {"pn": "face_more_profile-network.py", "krig": "face_more_krig.py",
                                "fc": "face_more_featcurve-rubbersheet.py", "fs": "face_slice.py"}[k])
    return _MODS[k]


def parse_opt(s):
    o = dict(DEF)
    for kv in (s or "").split(","):
        if "=" in kv:
            k, v = kv.split("="); o[k] = v if k == "bt" else float(v)
    return o


# ---------------------------------------------------------------------------------------------
# 1. 壓條光順（1D）
# ---------------------------------------------------------------------------------------------
def d3_matrix(n):
    if n < 4: return sp.csr_matrix((0, n))
    r = np.arange(n - 3)
    rows = np.repeat(r, 4); cols = (r[:, None] + np.arange(4)[None]).ravel()
    vals = np.tile([-1.0, 3.0, -3.0, 1.0], n - 3)
    return sp.csr_matrix((vals, (rows, cols)), shape=(n - 3, n))


def spline_fair(y0, lam, hard, brk):
    """y0：原線（等距 1 mm）；hard：固定的點；brk：斷裂線上的點（固定＋跨過的差分不算）。回傳光順後的線"""
    n = len(y0)
    if n < 5: return y0.copy()
    D = d3_matrix(n)
    fix = hard | brk
    # 跨過斷裂點的差分列拿掉
    win = np.lib.stride_tricks.sliding_window_view(brk, 4)
    keep = ~win[:, 1:3].any(1)
    D = D[np.flatnonzero(keep)]
    w = np.where(fix, 1e6, 1.0)
    A = (lam * (D.T @ D) + sp.diags(w)).tocsc()
    return spsolve(A, w * y0)


# ---------------------------------------------------------------------------------------------
# 2. 格子、斷裂線、硬約束
# ---------------------------------------------------------------------------------------------
class Grid:
    def __init__(self, dm, zlo, zhi, xl=52.0, h=1.0):
        self.xs = np.arange(-xl, xl + 1e-9, h); self.zs = np.arange(zlo, zhi + 1e-9, h); self.h = h
        self.X, self.Z = np.meshgrid(self.xs, self.zs)

    def depth(self, V, T, dm):
        D = F.raster_depth(V, T, dm)
        return FM.sample_grid(D, dm, self.X, self.Z)


def seg_dist(P, A, B):
    AB = B - A; t = np.clip(((P - A) @ AB) / max(AB @ AB, 1e-9), 0, 1)
    return np.linalg.norm(P - (A + t[:, None] * AB), axis=1)


def breaklines(pts):
    """斷裂線（x,z 折線）：鼻唇溝、上唇紅邊、口裂、下唇（唇下緣近似）、眼裂；只用 BA 點"""
    g = lambda n: np.array([pts[n][0], pts[n][2]]) if n in pts else None
    L = []
    for s in ("R", "L"):
        a, m = g("ala_" + s), g("mouth_" + s)
        if a is not None and m is not None:
            d = m - a; L.append(np.array([a, m + 0.35 * d]))              # 鼻翼 → 嘴角外下方
        eo, ei = g("eye_out_" + s), g("eye_in_" + s)
        if eo is not None and ei is not None: L.append(np.array([eo, ei]))
    seq = [g(n) for n in ("mouth_R", "lip_peak_R", "ls", "lip_peak_L", "mouth_L")]
    if all(x is not None for x in seq): L.append(np.array(seq))
    seq = [g(n) for n in ("mouth_R", "sto", "mouth_L")]
    if all(x is not None for x in seq): L.append(np.array(seq))
    seq = [g(n) for n in ("mouth_R", "li", "mouth_L")]
    if all(x is not None for x in seq): L.append(np.array(seq))
    return L


def masks(grid, pts, opt, roi):
    P = np.stack([grid.X.ravel(), grid.Z.ravel()], 1)
    brk = np.zeros(len(P), bool); hard = np.zeros(len(P), bool)
    if opt["bl"]:
        for pl in breaklines(pts):
            for a, b in zip(pl[:-1], pl[1:]): brk |= seg_dist(P, a, b) <= opt["bl_r"]
    if opt["hard"]:
        for n in FM.FIXED + FM.MID:
            if n in pts: hard |= np.hypot(P[:, 0] - pts[n][0], P[:, 1] - pts[n][2]) <= opt["pt_r"]
    if opt["mid_hard"]: hard |= np.abs(P[:, 0]) < 0.5 * grid.h + 1e-6
    brk = brk.reshape(grid.X.shape); hard = hard.reshape(grid.X.shape)
    return brk & roi, hard & roi


# ---------------------------------------------------------------------------------------------
# 3. 一輪：三組型線各自光順 → 修正量樣本 → 薄板合成
# ---------------------------------------------------------------------------------------------
def runs(mask1d):
    """連續 True 的區段"""
    m = np.concatenate([[False], mask1d, [False]]).astype(int)
    d = np.diff(m); st = np.flatnonzero(d == 1); en = np.flatnonzero(d == -1)
    return list(zip(st, en))


def fair_round(D, roi, brk, hard, grid, opt, keep_lines=False):
    nz, nx = D.shape
    W = np.zeros(D.shape); R = np.zeros(D.shape)         # 樣本權重、修正量×權重
    lines = dict(wl=[], bt=[], st=[])
    # 水線
    if opt["wl"]:
        step = max(1, int(round(opt["wl_dz"] / grid.h)))
        for i in range(0, nz, step):
            for a, b in runs(roi[i]):
                y0 = D[i, a:b]; y1 = spline_fair(y0, opt["lam"], hard[i, a:b], brk[i, a:b])
                W[i, a:b] += opt["w_line"]; R[i, a:b] += opt["w_line"] * (y1 - y0)
                if keep_lines: lines["wl"].append((grid.xs[a:b], np.full(b - a, grid.zs[i]), y0, y1))
    # 縱剖線
    if opt["btk"]:
        for xv in [float(v) for v in str(opt["bt"]).split(",")]:
            for sx in ((1, -1) if xv else (1,)):
                j = int(np.argmin(np.abs(grid.xs - sx * xv)))
                for a, b in runs(roi[:, j]):
                    y0 = D[a:b, j]; y1 = spline_fair(y0, opt["lam"], hard[a:b, j], brk[a:b, j])
                    W[a:b, j] += opt["w_line"]; R[a:b, j] += opt["w_line"] * (y1 - y0)
                    if keep_lines: lines["bt"].append((np.full(b - a, grid.xs[j]), grid.zs[a:b], y0, y1))
    # 橫剖線（等深線）
    if opt["sec"]:
        from skimage.measure import find_contours
        Dm = np.where(roi, D, np.nan)
        lv = np.arange(np.ceil(np.nanmin(Dm) / opt["st_dy"]) * opt["st_dy"], np.nanmax(Dm), opt["st_dy"])
        gy, gx = np.gradient(np.where(roi, D, np.nan), grid.h)
        for L in lv:
            for c in find_contours(Dm, L):
                if len(c) < 8: continue
                # 弧長 1 mm 重取樣
                s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))] * grid.h
                if s[-1] < 8: continue
                sq = np.arange(0, s[-1], 1.0)
                ci = np.stack([np.interp(sq, s, c[:, 0]), np.interp(sq, s, c[:, 1])], 1)       # (列 z, 欄 x) 索引
                ii = np.clip(np.round(ci[:, 0]).astype(int), 0, nz - 1); jj = np.clip(np.round(ci[:, 1]).astype(int), 0, nx - 1)
                fx = hard[ii, jj].copy(); fx[[0, -1]] = True
                bk = brk[ii, jj]
                p1 = np.stack([spline_fair(ci[:, k], opt["lam_s"], fx, bk) for k in (0, 1)], 1)
                dp = (p1 - ci) * grid.h                       # mm（z, x）
                g = np.stack([gy[ii, jj], gx[ii, jj]], 1)
                dY = -(g * dp).sum(1)
                ok = np.isfinite(dY)
                dY = np.clip(dY, -opt["sec_clip"], opt["sec_clip"])
                i1 = np.clip(np.round(p1[:, 0]).astype(int), 0, nz - 1); j1 = np.clip(np.round(p1[:, 1]).astype(int), 0, nx - 1)
                ok &= roi[i1, j1]
                np.add.at(W, (i1[ok], j1[ok]), opt["w_sec"]); np.add.at(R, (i1[ok], j1[ok]), opt["w_sec"] * dY[ok])
                if keep_lines: lines["st"].append((ci * grid.h, p1 * grid.h, L))
    # 薄板合成修正場：min Σ W(C − R/W)² + mu‖ΔC‖²；硬約束與斷裂線 C＝0
    n = nz * nx
    idx = np.arange(n).reshape(nz, nx)
    # 組裝梯度矩陣
    Gs = []
    for a, b in ((idx[:, :-1], idx[:, 1:]), (idx[:-1, :], idx[1:, :])):
        a = a.ravel(); b = b.ravel(); k = np.arange(len(a))
        Gs.append(sp.csr_matrix((np.r_[np.ones(len(a)), -np.ones(len(a))], (np.r_[k, k], np.r_[a, b])), shape=(len(a), n)))
    Gm = sp.vstack(Gs)
    Lp = (Gm.T @ Gm)                                   # 圖拉普拉斯（邊界自然條件）
    w = W.ravel().copy(); r = R.ravel().copy()
    fix = (hard | brk).ravel(); w[fix] = 1e4; r[fix] = 0
    out = ~roi.ravel(); w[out] += 1e-3
    A = (opt["mu"] * (Lp.T @ Lp) + sp.diags(w)).tocsc()
    C = spsolve(A, r).reshape(nz, nx)
    return np.where(roi, C, 0.0), lines


def fair_depth(D0, roi, brk, hard, grid, opt, keep=False):
    D = D0.copy(); hist = []; L0 = None
    for it in range(int(opt["n_it"])):
        C, lines = fair_round(D, roi, brk, hard, grid, opt, keep_lines=(keep and it == 0))
        if keep and it == 0: L0 = lines
        D = D + C; hist.append(float(np.sqrt(np.mean(C[roi] ** 2))))
    return D, hist, L0


def roughness(D, roi, h=1.0):
    """曲率變化量（三階差分 RMS，水平＋垂直），mm/mm³ 的相對值"""
    # 用中位數（網格破洞、鼻孔、眼縫邊緣的少數大值不影響）
    out = []
    for ax in (0, 1):
        d3 = np.diff(np.where(roi, D, np.nan), 3, axis=ax) / h ** 3
        out.append(np.abs(d3[np.isfinite(d3)]))
    return float(np.median(np.concatenate(out)))


def apply_to_mesh(V, T, dY, grid, dm, opt, roi):
    """修正場 → 網格（最前面那層 w_band mm 內）"""
    from scipy.ndimage import distance_transform_edt
    dist = distance_transform_edt(roi) * grid.h
    taper = np.clip(dist / 4.0, 0, 1)
    dd = dY * taper
    Hm = F.raster_depth(V, T, dm)
    x, y, z = V[:, 0], V[:, 1], V[:, 2]
    gx = (x - grid.xs[0]) / grid.h; gz = (z - grid.zs[0]) / grid.h
    inside = (gx >= 0) & (gx <= len(grid.xs) - 1) & (gz >= 0) & (gz <= len(grid.zs) - 1)
    j0 = np.clip(np.floor(gx).astype(int), 0, len(grid.xs) - 2); i0 = np.clip(np.floor(gz).astype(int), 0, len(grid.zs) - 2)
    ax_ = np.clip(gx - j0, 0, 1); az = np.clip(gz - i0, 0, 1)
    r = (1 - az) * ((1 - ax_) * dd[i0, j0] + ax_ * dd[i0, j0 + 1]) + az * ((1 - ax_) * dd[i0 + 1, j0] + ax_ * dd[i0 + 1, j0 + 1])
    hm = FM.sample_grid(np.where(np.isfinite(Hm), Hm, -1e4), dm, x, z)
    w = np.clip(1 - (hm - y) / opt["w_band"], 0, 1)
    w = np.where(inside & (hm > -1e3), w, 0)
    V2 = V.copy(); V2[:, 1] += np.nan_to_num(r) * w
    return V2


def fair_mesh(V, T, pts, dm, opt, Vm=None, Tm=None, keep=False):
    zlo = pts["pg"][2] - 14 if "pg" in pts else dm.zp - 125
    grid = Grid(dm, zlo, dm.zp + 32)
    D0 = grid.depth(V, T, dm)
    roi = np.isfinite(D0) & (np.abs(grid.X) <= 50)
    # 看穿的洞（眼窩、鼻孔、口縫：深度比周圍中位數深 4 mm 以上）不算型線
    from scipy.ndimage import median_filter
    Dmed = median_filter(np.where(np.isfinite(D0), D0, -1e3), size=9)
    roi &= ~(D0 < Dmed - 4.0)
    if Vm is not None:
        Dm = grid.depth(Vm, Tm, dm); roi &= np.isfinite(Dm) & (D0 > Dm - 25)
    brk, hard = masks(grid, pts, opt, roi)
    D1, hist, L0 = fair_depth(np.where(roi, D0, 0.0), roi, brk, hard, grid, opt, keep)
    dY = np.where(roi, D1 - D0, 0.0)
    V2 = apply_to_mesh(V, T, dY, grid, dm, opt, roi)
    info = dict(hist=[round(x, 3) for x in hist], rough0=roughness(D0, roi), rough1=roughness(np.where(roi, D1, np.nan), roi),
                dY_med=float(np.median(np.abs(dY[roi]))), dY_p90=float(np.quantile(np.abs(dY[roi]), .9)), dY_max=float(np.abs(dY[roi]).max()))
    if keep: info.update(grid=grid, D0=D0, D1=D1, roi=roi, brk=brk, hard=hard, lines=L0)
    return V2, info


# ---------------------------------------------------------------------------------------------
# 4. 標準答案：各輸入方法的網格（存檔，之後光順只讀檔）
# ---------------------------------------------------------------------------------------------
def heads_of(a):
    st = a.get("set", "tune")
    return a["heads"].split(",") if a.get("heads") else {"tune": FM.HEADS_TUNE, "test": FM.HEADS_TEST, "all": FM.HEADS_TUNE + FM.HEADS_TEST}[st]


def cmd_prep(a):
    PN = mod("pn")
    H = G.load_head("m00"); Vm, Tm, skinT = H["V"], H["T"], H["skinT"]
    C = FM.ctx(); dm = C["dm"]; Hm = F.raster_depth(Vm, Tm, dm)
    ins = a.get("inputs", ",".join(INPUTS)).split(",")
    os.makedirs(IND, exist_ok=True)
    for h in heads_of(a):
        t0 = time.time()
        case = FM.gt_case(h)
        meas = PN.measure_case(case, Vm, skinT, "gt", dict(PN.DEF))
        pts = {k: np.asarray(v, float) for k, v in meas["pts"].items()}
        FM.jsave(dict(pts=pts), os.path.join(IND, "pts_%s.json" % h))
        if "pn" in ins:
            o = PN.parse_opt("")
            net = PN.build_network(meas, Hm, dm, o, "res"); V = PN.deform(Vm, Hm, net["field"], dm, o, Tm)
            FM.save_mesh(os.path.join(IND, "pn_%s.npz" % h), V, Tm)
        if "krig" in ins:
            V, *_ = mod("krig").run_case(case, Vm, Tm, dict(lx=15.0, lz=8.0, sf=4.0, pts=True))
            FM.save_mesh(os.path.join(IND, "krig_%s.npz" % h), V, Tm)
        if "slice" in ins:
            FS = mod("fs")
            if "tmpl" not in _MODS: _MODS["tmpl"] = FS.make_template(C["truth"], "m00")
            rec, _ = FS.gt_case(h, C["truth"], _MODS["tmpl"], "real", 0, M=128, dz=2.0)
            V = G.sim_apply(*case["sim"], rec["V"])
            FM.save_mesh(os.path.join(IND, "slice_%s.npz" % h), V, rec["F"])
        if "featcurve" in ins:
            FC = mod("fc")
            o = dict(FC.DEF); o.update(FC.parse_opts("lam_b=300,huber=2.5")); o["_want"] = 1
            r = FC.run_gt_head((h, o))
            TM = r["TM"]; Tr = TM["T"][np.isin(TM["TP"], ["face", "head", "eyeL", "eyeR"])]
            FM.save_mesh(os.path.join(IND, "featcurve_%s.npz" % h), r["Vr"], Tr)
        print("  prep %s %.0f s" % (h, time.time() - t0), flush=True)


def load_in(meth, h):
    d = np.load(os.path.join(IND, "%s_%s.npz" % (meth, h)))
    return d["V"].astype(float), d["T"].astype(int)


def cmd_sweep(a):
    st = a.get("set", "tune"); tag = a.get("tag", "sw")
    heads = heads_of(a); ins = a.get("inputs", ",".join(INPUTS)).split(",")
    cfgs = a.get("opts", "").split(";")
    H = G.load_head("m00"); Vm, Tm = H["V"], H["T"]
    cases = {h: FM.gt_case(h) for h in heads}
    pts = {h: {k: np.asarray(v) for k, v in json.load(open(os.path.join(IND, "pts_%s.json" % h), encoding="utf-8"))["pts"].items()} for h in heads}
    res = {}
    for meth in ins:
        rows0 = []
        for h in heads:
            V, T = load_in(meth, h); rows0.append(FM.evaluate(V, T, cases[h], label=meth))
        s0 = FM.summarize(rows0); res[meth + "|before"] = dict(summary=s0, rows=rows0)
        print(FM.fmt_row(meth + " 光順前", s0), flush=True)
        for c in cfgs:
            opt = parse_opt(c); rows = []
            for h in heads:
                V, T = load_in(meth, h)
                V2, info = fair_mesh(V, T, pts[h], cases[h]["dm"], opt, Vm, Tm)
                ev = FM.evaluate(V2, T, cases[h], label=meth); ev.update({k: info[k] for k in ("hist", "rough0", "rough1", "dY_med", "dY_p90", "dY_max")})
                rows.append(ev)
            s = FM.summarize(rows)
            for k in ("rough0", "rough1", "dY_med", "dY_p90"): s[k] = round(float(np.mean([r[k] for r in rows])), 3)
            res[meth + "|" + (c or "預設")] = dict(summary=s, rows=rows, opt=opt)
            print(FM.fmt_row(("%s %s" % (meth, c or "預設"))[:40], s) + "  粗糙 %.3f→%.3f 改 |ΔY| 中 %.2f P90 %.2f" % (
                s["rough0"], s["rough1"], s["dY_med"], s["dY_p90"]), flush=True)
    FM.jsave(res, os.path.join(OUTD, "sweep_%s_%s.json" % (tag, st)))


# ---------------------------------------------------------------------------------------------
# 5. 主角
# ---------------------------------------------------------------------------------------------
def cmd_hero(a):
    NC = load_mod("nc", "face_more_nonparallel-contours.py")
    opt = parse_opt(a.get("opt"))
    meth = a.get("input", "pn")
    case, Vh, Th, shift = NC.hero_setup()
    PN = mod("pn")
    meas = PN.measure_case(case, Vh, Th, "hero", dict(PN.DEF))
    pts = {k: np.asarray(v) for k, v in meas["pts"].items()}
    src = {"pn": os.path.join(FM.FM, "out", "profile-network", "hero_mesh.npz")}[meth]
    d = np.load(src); V = d["V"].astype(float); T = d["T"].astype(int)
    print("輸入 %s：跟本程式的主角網格差 %.3f mm（應該只差變形）" % (meth, float(np.median(np.abs(d["V0"] - Vh)))), flush=True)
    V2, info = fair_mesh(V, T, pts, case["dm"], opt, Vh, Th, keep=True)
    dd = V2[:, 1] - V[:, 1]; mv = np.abs(dd) > 1e-6
    print("主角光順：|ΔY| 中位 %.2f P90 %.2f 最大 %.2f（動 %d 頂點）粗糙 %.3f→%.3f 各輪 %s" % (
        np.median(np.abs(dd[mv])), np.quantile(np.abs(dd[mv]), .9), np.abs(dd).max(), mv.sum(), info["rough0"], info["rough1"], info["hist"]), flush=True)
    np.savez_compressed(os.path.join(OUTD, "hero_mesh_%s.npz" % meth), V=V2.astype(np.float32), T=T.astype(np.int32), Vin=V.astype(np.float32),
                        D0=info["D0"], D1=info["D1"], roi=info["roi"], brk=info["brk"], hard=info["hard"], xs=info["grid"].xs, zs=info["grid"].zs)
    NC.export_skin(V2, V, Th, shift, os.path.join(OUTD, "hero_skin_lf_%s.npz" % meth), os.path.join(OUTD, "hero_skin_in_%s.npz" % meth))
    FM.write_obj(os.path.join(OUTD, "hero_head_lf_%s.obj" % meth), V2, T)
    FM.jsave(dict(input=meth, opt=opt, hist=info["hist"], rough0=info["rough0"], rough1=info["rough1"], dY_med=info["dY_med"], dY_p90=info["dY_p90"]),
             os.path.join(OUTD, "hero_info_%s.json" % meth))


# ---------------------------------------------------------------------------------------------
# 6. 過程圖（標準答案頭 v01，輸入 a.input）
# ---------------------------------------------------------------------------------------------
def cmd_figs(a):
    """DGX：過程圖資料 → figdata_<input>.npz（容器沒有 matplotlib；畫圖用本機 plot 子指令）"""
    import pickle
    opt = parse_opt(a.get("opt")); h = a.get("head", "v01"); meth = a.get("input", "slice")
    H = G.load_head("m00"); Vm, Tm = H["V"], H["T"]
    case = FM.gt_case(h); dm = case["dm"]
    pts = {k: np.asarray(v) for k, v in json.load(open(os.path.join(IND, "pts_%s.json" % h), encoding="utf-8"))["pts"].items()}
    V, T = load_in(meth, h)
    V2, info = fair_mesh(V, T, pts, dm, opt, Vm, Tm, keep=True)
    ev0 = FM.evaluate(V, T, case); ev1 = FM.evaluate(V2, T, case)
    grid = info["grid"]
    Va, Ht = FM.head_aligned(h, case["sim"])
    Dt = grid.depth(Va, Ht["T"], dm)
    k = dict(h=h, meth=meth, opt=opt, xs=grid.xs, zs=grid.zs, D0=info["D0"], D1=info["D1"], roi=info["roi"], brk=info["brk"], hard=info["hard"],
             lines=info["lines"], Dt=Dt, ala_z=float(pts["ala_R"][2]), ev0=ev0, ev1=ev1, dY_med=info["dY_med"], dY_p90=info["dY_p90"])
    pickle.dump(k, open(os.path.join(OUTD, "figdata_%s.pkl" % meth), "wb")); print("存 figdata", meth)


def cmd_plot(a):
    import pickle
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Microsoft JhengHei", "Noto Sans CJK TC", "sans-serif"]; plt.rcParams["axes.unicode_minus"] = False
    d = pickle.load(open(a["data"], "rb"))
    info = d; opt = d["opt"]; h = d["h"]; meth = d["meth"]; ev0, ev1 = d["ev0"], d["ev1"]
    class _G: pass
    grid = _G(); grid.xs, grid.zs = d["xs"], d["zs"]; grid.X, grid.Z = np.meshgrid(d["xs"], d["zs"])
    roi = d["roi"]; Dt = d["Dt"]
    fig = plt.figure(figsize=(15, 10.5))
    ext = (grid.xs[0], grid.xs[-1], grid.zs[0], grid.zs[-1])
    # ① 型線網
    ax = fig.add_subplot(2, 3, 1)
    ax.imshow(np.where(roi, info["D0"], np.nan), origin="lower", extent=ext, cmap="Greys_r")
    for xx, zz, y0, y1 in info["lines"]["wl"]: ax.plot(xx, zz, color="#1f77b4", lw=0.6)
    for xx, zz, y0, y1 in info["lines"]["bt"]: ax.plot(xx, zz, color="#d62728", lw=1.0)
    for c0, c1, L in info["lines"]["st"]: ax.plot(c0[:, 1] + grid.xs[0], c0[:, 0] + grid.zs[0], color="#2ca02c", lw=0.8)
    bz, bx = np.nonzero(info["brk"]); ax.scatter(grid.xs[bx], grid.zs[bz], s=1, c="#ff7f0e")
    hz, hx = np.nonzero(info["hard"] & (np.abs(grid.X) > 1)); ax.scatter(grid.xs[hx], grid.zs[hz], s=2, c="k")
    ax.set_title("① 三組型線：藍＝水線（每 %g mm）、紅＝縱剖線（x＝0,±10…±40）\n綠＝橫剖線（等深線每 %g mm）、橘＝斷裂線、黑＝量測點（硬約束）" % (opt["wl_dz"], opt["st_dy"]), fontsize=9)
    ax.set_aspect("equal")
    # ② 一條水線光順前後
    ax = fig.add_subplot(2, 3, 2)
    wl = info["lines"]["wl"]
    k = int(np.argmin([abs(z[0] - (d["ala_z"] + 2)) for _, z, _, _ in wl])) if wl else 0
    if wl:
        xx, zz, y0, y1 = wl[k]
        ax.plot(xx, y0, color="#888", lw=2, label="原線（%s）" % meth); ax.plot(xx, y1, color="#1f77b4", lw=1.2, label="壓條光順後")
        yt = Dt[int(np.argmin(np.abs(grid.zs - zz[0])))][np.searchsorted(grid.xs, xx)]; ax.plot(xx, yt, "k--", lw=0.8, label="真值")
        ax.set_title("② 一條水線（z＝%.0f，鼻翼高）壓條光順：min λΣ(Δ³)²＋Σ(線−原線)²" % zz[0], fontsize=9)
        ax.set_xlabel("x mm"); ax.set_ylabel("Y（深度）mm"); ax.legend(fontsize=8)
    # ③ 曲率變化（三階差分）前後
    for i, (D, ttl) in enumerate(((info["D0"], "③ 光順前：水平三階差分 |Δ³Y|（曲率變化）"), (info["D1"], "④ 光順後（三方一致、反覆 %d 輪）" % int(opt["n_it"])))):
        ax = fig.add_subplot(2, 3, 3 + i)
        d3 = np.abs(np.diff(np.where(roi, D, np.nan), 3, axis=1)); d3 = np.pad(d3, ((0, 0), (1, 2)), constant_values=np.nan)
        im = ax.imshow(d3, origin="lower", extent=ext, cmap="magma", vmin=0, vmax=0.6); ax.set_aspect("equal")
        ax.set_title(ttl, fontsize=9); plt.colorbar(im, ax=ax, fraction=0.04)
    # ⑤ 修正量
    ax = fig.add_subplot(2, 3, 5)
    im = ax.imshow(np.where(roi, info["D1"] - info["D0"], np.nan), origin="lower", extent=ext, cmap="RdBu_r", vmin=-1.5, vmax=1.5); ax.set_aspect("equal")
    ax.set_title("⑤ 光順修正量 ΔY（|ΔY| 中位 %.2f／P90 %.2f mm）" % (info["dY_med"], info["dY_p90"]), fontsize=9); plt.colorbar(im, ax=ax, fraction=0.04, label="mm")
    # ⑥ 誤差前後
    ax = fig.add_subplot(2, 3, 6)
    e0 = np.where(roi, info["D0"] - Dt, np.nan); e1 = np.where(roi, info["D1"] - Dt, np.nan)
    im = ax.imshow(np.abs(e1) - np.abs(e0), origin="lower", extent=ext, cmap="RdBu_r", vmin=-1, vmax=1); ax.set_aspect("equal")
    ax.set_title("⑥ 跟真值的誤差變化 |光順後|−|光順前|（藍＝變準）\n正面深度 中位 %.2f→%.2f、P90 %.2f→%.2f mm" % (ev0["surf_med"], ev1["surf_med"], ev0["surf_p90"], ev1["surf_p90"]), fontsize=9)
    plt.colorbar(im, ax=ax, fraction=0.04, label="mm")
    fig.suptitle("型線光順（造船 fairing）：標準答案頭 %s，輸入＝%s 的結果（FM_CAM=ba）" % (h, meth), fontsize=14)
    fig.tight_layout()
    fig.savefig(a["out"], dpi=110, facecolor="white"); print("存", a["out"])


def main():
    cmd = sys.argv[1]; a = {}
    it = iter(sys.argv[2:])
    for k in it:
        if k.startswith("--"): a[k[2:]] = next(it)
    if cmd != "plot": os.makedirs(OUTD, exist_ok=True)
    {"prep": cmd_prep, "sweep": cmd_sweep, "hero": cmd_hero, "figs": cmd_figs, "plot": cmd_plot}[cmd](a)


if __name__ == "__main__":
    main()
