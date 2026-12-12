# 主角臉「更多建模方法」第 2 輪第 6 批：asaro-planes「Asaro 頭像大面」
#   雕塑／繪畫教學的 Asaro 頭像：把頭簡化成約 30 個平面，每一面只有一個方向（額正面、額側、顴正面、顴側、頰前、頰側、
#   鼻背、鼻側、上唇、頦、下顎側……）。這裡把「每一面的方向」當成觀測量：
#     1) 分面：模板（GT＝ICT 中性 m00 或 krig 結果；主角＝主角頭）正面 1 mm 高度格上，用標點定高度帶（額上、額中、眉帶、眼帶、
#        顴上、顴下、上唇、口帶、頦），橫向用「中央帶」（鼻子／眉間／頦中）＋模板法線的側向分量分「正面」和「側面」，左右分開；
#        鼻子中央帶再按法線分鼻背／左右鼻側。唇面、眉面（主角照片有眉毛、唇色）排除；太小的面（< 40 格）不量。
#     2) 光照：沿用 hillshade 的 2 階球諧光照擬合（face_more_hillshade 只 import），每輪用新形狀重新擬合（relight）。
#     3) 每一面在 3 張照片（正面、±25°）的「平均」亮度殘差 r̄＝mean(I−S)，對該面的平均坡度修正 (δp, δq) 線性化：
#        r̄ ≈ mean(∂S/∂p)·δp ＋ mean(∂S/∂q)·δq（主角另外加每一面一個反照率倍數 δa）；每一面 2（或 3）個未知數、3 張照片的
#        3 個方程 → 過定（或剛好定），加小的脊（ridge）先驗。用整面平均 → 不受痣、毛孔這種小的顏色變化干擾。
#     4) 大面坡度修正（每一面常數，面與面交界羽化）→ 低頻梯度場，用 Poisson（最小平方積分）積成深度修正 δD；
#        ROI 外圈 δD＝0；用 krig 當底時，krig 已經把標點、側面剖面、3/4 輪廓固定好，這裡只修面的方向。
#     5) 外迴圈 6 輪：δD 加回 → 重新取樣、重新擬合光、重新量每一面。
#     6) δD 沿 Y 加到底網格最前面那層頂點（hillshade 的 apply_mesh）。
#   只用 numpy／scipy；不用任何學習模型。沒有改共用 src（face_more_gt、face_more_hillshade、face_more_krig 只 import）。
#
# 用法（DGX ~/projects/face-more，compose 服務 fm；重任務包 ~/projects/facemethods_run.sh）：
#   python -X utf8 /fm/src/face_more_asaro-planes.py sweep --heads t01,..,t08 --grid "rho=0.01:blend=3;..." [--base m00|krig]
#   python -X utf8 /fm/src/face_more_asaro-planes.py gt --heads v01,v02,v03,v04 --base m00 --tag test_m00 [參數]
#   python -X utf8 /fm/src/face_more_asaro-planes.py hero [--base krig] [參數]
#   python face_more_asaro-planes.py fig <輸出夾> <網頁 img 夾>          （本機畫過程圖）
import os, sys, json, math, time
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl
from scipy import ndimage as ndi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "fig":
    M = None
else:
    import face_more_gt as M          # noqa: E402
    import face_more_hillshade as HS  # noqa: E402
    F, G = M.F, M.G

KEY = "asaro-planes"
OUT = os.path.join(M.FM if M else ".", "out", KEY)
DEF = dict(views="front,q34L,q34R", iters=6, rho=0.02, rho_a=0.05, blend=3.0, lam=1.0, mu=0.0003, clip=8.0, edge=6.0, gamma=2.2, sm=1.0,
           minc=40, alb=0, relight=1, oracle=0, nx_side=0.5, nose_side=0.35, step=1.0, base="m00", huber=0.04, exbrow=1)

BANDS = ["額上", "額中", "眉帶", "眼帶", "顴上", "顴下", "上唇", "口帶", "頦"]
ZONES = ["中", "正R", "正L", "側R", "側L"]


# ---------------------------------------------------------------------------------------------
# 分面
# ---------------------------------------------------------------------------------------------
def planes(g, mp, D0, opt, hero=False):
    """回傳 lab（格→面編號，−1＝不量）、names（面名）"""
    roi, use, zp = HS.masks(g, mp, hero)
    P = {k: np.array(v["xyz"], float) for k, v in mp["points"].items()}
    X, Z = g.X, g.Z
    sn = P["sn"][2]
    mz = (P["mouth_R"][2] + P["mouth_L"][2]) / 2
    slz = P["sl"][2] if "sl" in P else mz - 18
    ax = abs(P["ala_R"][0] - P["ala_L"][0]) / 2
    edges = [np.inf, zp + 32, zp + 18, zp + 8, zp - 8, (zp + sn) / 2, sn + 4, mz + 5, slz, -np.inf]
    band = -np.ones(g.shape, int)
    for b in range(9):
        band[(Z <= edges[b]) & (Z > edges[b + 1])] = b
    p, q = HS.grad(D0, g.h); n = HS.normals(p, q)
    nx = np.nan_to_num(n[..., 0])
    xc = np.where(np.isin(band, [3, 4, 5, 6]), ax + 1.0, 13.0)
    zone = np.where(np.abs(X) < xc, 0, np.where(np.abs(nx) < opt["nx_side"], np.where(X > 0, 1, 2), np.where(X > 0, 3, 4)))
    # 唇面排除（GT 也一樣排除，跟主角同一套面）；眉面＝眉帶的正面區（主角有眉毛）
    m0, m1 = P["mouth_R"], P["mouth_L"]
    cz = (P["ls"][2] + P["li"][2]) / 2 if "li" in P and "ls" in P else mz
    lips = ((X / (abs(m0[0] - m1[0]) / 2 + 3)) ** 2 + ((Z - cz) / 10.0) ** 2) < 1
    ok = use & ~lips & (band >= 0)
    if int(opt.get("exbrow", 1)):
        ok &= ~((band == 2) & ((zone == 1) | (zone == 2)))
    lab = -np.ones(g.shape, int); names = []
    for b in range(9):
        for zi in range(5):
            m = ok & (band == b) & (zone == zi)
            if zi == 0 and b in (4, 5):        # 鼻子：鼻背／左右鼻側
                for nm, mm in (("鼻背", np.abs(nx) < opt["nose_side"]), ("鼻側R", nx >= opt["nose_side"]), ("鼻側L", nx <= -opt["nose_side"])):
                    k = m & mm
                    if k.sum() >= opt["minc"]:
                        lab[k] = len(names); names.append(BANDS[b] + nm)
                continue
            if m.sum() >= opt["minc"]:
                lab[m] = len(names); names.append(BANDS[b] + ZONES[zi])
    return lab, names, roi, use


# ---------------------------------------------------------------------------------------------
# 主解
# ---------------------------------------------------------------------------------------------
def solve(g, mp, imgs, cams, opt, hero=False, keep=None, Dlight=None):
    t0 = time.time()
    HS.SHL[0] = 2
    D0 = g.D0
    lab, names, roi, use = planes(g, mp, D0, opt, hero)
    K = len(names)
    views = [v for v in opt["views"].split(",") if v]
    Lm = {}
    for v in views:
        L = HS.lum(imgs[v], float(opt["gamma"]))
        if opt["sm"] > 0: L = ndi.gaussian_filter(L, opt["sm"])
        Lm[v] = L
    inner = ndi.binary_erosion(roi, iterations=max(int(opt["edge"] / g.h), 1))
    sol = ndi.binary_dilation(inner, iterations=2) & roi
    idx, Gx, Gz, Lop = HS.build_ops(sol, g.h)
    N = int(sol.sum())
    dD = np.zeros(N)
    eps = 1e-3
    lam, mu = float(opt["lam"]), float(opt["mu"])
    alb = int(opt["alb"])
    hist = []
    PQ = np.zeros((K, 3))
    lights = {}; Ws_ = {}
    p0, q0 = HS.grad(D0, g.h); n0 = HS.normals(p0, q0)
    for it in range(int(opt["iters"])):
        D = D0.copy(); D[sol] += dD
        p, q = HS.grad(D, g.h); n = HS.normals(p, q)
        zero = np.zeros(g.shape)
        rows = {k: [] for k in range(K)}          # 每一面：[(r̄, S̄, Sp̄, Sq̄, 權重)]
        for v in views:
            I, vis = HS.sample_view(g, D, cams[v], Lm[v], roi)
            fac = (n0 @ HS.view_dir(cams[v])) > 0.35
            m = use & vis & fac & np.isfinite(I) & np.isfinite(n[..., 1])
            if Dlight is not None:          # 診斷：用真值形狀擬合光（光完全正確時，大面量得多準）
                if v not in lights:
                    pl, ql = HS.grad(Dlight, g.h); nl = HS.normals(pl, ql)
                    Il, vl = HS.sample_view(g, Dlight, cams[v], Lm[v], roi)
                    ml = use & vl & fac & np.isfinite(Il) & np.isfinite(nl[..., 1])
                    lights[v], _ = HS.fit_light(nl, zero, Il, ml, opt["huber"], False)
                c = lights[v]; w = np.ones(int(m.sum()))
            elif it == 0 or int(opt["relight"]):
                c, w = HS.fit_light(n, zero, I, m, opt["huber"] if not hero else 0, False)
                lights[v] = c; Ws_[v] = w
            else:
                c = lights[v]; w = Ws_[v] if len(Ws_[v]) == int(m.sum()) else np.ones(int(m.sum()))
            W = np.zeros(g.shape); W[m] = w
            S = HS.shade(c, n, zero, False)
            Sp = (HS.shade(c, HS.normals(p + eps, q), zero, False) - HS.shade(c, HS.normals(p - eps, q), zero, False)) / (2 * eps)
            Sq = (HS.shade(c, HS.normals(p, q + eps), zero, False) - HS.shade(c, HS.normals(p, q - eps), zero, False)) / (2 * eps)
            sc = 1.0 / max(np.median(S[m]), 1e-3)
            for k in range(K):
                mk = (lab == k) & (W > 0)
                if mk.sum() < opt["minc"] * 0.5: continue
                ww = W[mk]; sw = ww.sum()
                rows[k].append((float(((I - S)[mk] * ww).sum() / sw * sc), float((S[mk] * ww).sum() / sw * sc),
                                float((Sp[mk] * ww).sum() / sw * sc), float((Sq[mk] * ww).sum() / sw * sc), math.sqrt(mk.sum() / 100.0)))
            if keep is not None and it == 0 and v == views[0]:
                keep.update(dict(I=I, S0=S, W=W, view=v))
        # 每一面解 (δp, δq)［＋δa］
        dPQ = np.zeros((K, 3)); cond = np.zeros(K)
        for k in range(K):
            R_ = rows[k]
            if len(R_) < 2: continue
            A = np.array([[r[1], r[2], r[3]] if alb else [r[2], r[3]] for r in R_]); y = np.array([r[0] for r in R_]); wv = np.array([r[4] for r in R_])
            AtA = (A * wv[:, None] ** 2).T @ A; Aty = (A * wv[:, None] ** 2).T @ y
            reg = np.diag([opt["rho_a"], opt["rho"], opt["rho"]] if alb else [opt["rho"], opt["rho"]]) * float(wv.sum())
            x = np.linalg.solve(AtA + reg, Aty)
            cond[k] = np.linalg.cond(AtA + reg)
            if alb: dPQ[k] = x
            else: dPQ[k, 1:] = x
        PQ += dPQ
        # 面 → 梯度場（每一面常數，交界羽化）
        on = lab >= 0
        dp = np.zeros(g.shape); dq = np.zeros(g.shape)
        dp[on] = dPQ[lab[on], 1]; dq[on] = dPQ[lab[on], 2]
        if opt["blend"] > 0:
            dp = HS.nsmooth(dp, on, opt["blend"] / g.h); dq = HS.nsmooth(dq, on, opt["blend"] / g.h)
        Wg = on.astype(float)
        if opt["blend"] > 0: Wg = np.clip(ndi.gaussian_filter(Wg, opt["blend"] / g.h), 0, 1)
        Wv = sp.diags(Wg[sol])
        A = Gx.T @ Wv @ Gx + Gz.T @ Wv @ Gz + lam * 1e-3 * (Lop.T @ Lop) + mu * sp.identity(N)
        b = Gx.T @ (Wg[sol] * dp[sol]) + Gz.T @ (Wg[sol] * dq[sol]) - lam * 1e-3 * (Lop.T @ (Lop @ dD)) - mu * dD
        stp = spl.spsolve(A.tocsc(), b) * float(opt["step"])
        dD = np.clip(dD + stp, -opt["clip"], opt["clip"])
        hist.append(dict(it=it, dpq_rms=float(np.sqrt(np.mean(dPQ[:, 1:] ** 2))), step_rms=float(np.sqrt(np.mean(stp ** 2)))))
    dDg = np.zeros(g.shape); dDg[sol] = dD
    dist = ndi.distance_transform_edt(roi) * g.h
    dDg = np.clip(dDg * np.clip(dist / max(opt["edge"], 1e-3), 0, 1), -opt["clip"], opt["clip"])
    info = dict(names=names, PQ=PQ.round(4).tolist(), hist=hist, K=K, sec=round(time.time() - t0, 1),
                lights={v: HS.light_dir(c) for v, c in lights.items()})
    if keep is not None:
        keep.update(dict(lab=lab, roi=roi, use=use, D0=D0, dD=dDg, xs=g.xs, zs=g.zs, PQ=PQ, names=np.array(names)))
    return dDg, info


# ---------------------------------------------------------------------------------------------
# 底網格（m00 中性模板，或 krig 的結果：標點、剖面已固定）
# ---------------------------------------------------------------------------------------------
_KP = dict(lx=15.0, lz=8.0, sf=4.0, pts=True)      # krig 正式參數（face_more/krig/best.json）


def base_mesh(case, base):
    Vm, Tm = M.model_mesh()
    if base == "m00": return Vm, Tm
    import face_more_krig as KR
    V, S, d, sd = KR.run_case(case, Vm, Tm, _KP)
    return V, Tm


def grid_for(case, V, T):
    g = HS.Grid(case["dm"])
    tmp = type("D", (), {})(); tmp.xs, tmp.zs, tmp.Y = g.xs, g.zs, np.zeros(g.shape)
    Dv = F.raster_depth(V, T, tmp)
    g.D0 = np.where(np.isfinite(Dv), Dv, g.D0)
    return g


_CASE = {}


def get_case(h, base):
    k = (h, base)
    if k not in _CASE:
        case = M.gt_case(h)
        V, T = base_mesh(case, base)
        g = grid_for(case, V, T)
        g0 = HS.gt_grid(case)
        Dt = HS.truth_grid(case, g0)
        _CASE[k] = (case, V, T, g, Dt)
    return _CASE[k]


def run_gt(heads, opt, verbose=True):
    rows = []
    for h in heads:
        case, Vb, Tb, g, Dt = get_case(h, opt["base"])
        g0 = HS.gt_grid(case)
        roi0, _, _ = HS.masks(g0, case["mp"])
        DL = np.where(np.isfinite(Dt), Dt, g.D0) if int(opt["oracle"]) else None
        dDg, info = solve(g, case["mp"], case["imgs"], case["cams"], opt, Dlight=DL)
        V2 = HS.apply_mesh(Vb, Tb, g, dDg)
        r = M.evaluate(V2, Tb, case, KEY)
        rb = M.evaluate(Vb, Tb, case, "base")
        r["hp_rms"], r["all_rms"] = HS.hp_err(V2, Tb, case, g0, Dt, roi0)
        r["base_hp_rms"], r["base_all_rms"] = HS.hp_err(Vb, Tb, case, g0, Dt, roi0)
        for kk in ("fixed_med", "fixed_p90", "mid_rms", "surf_med", "surf_p90", "surf_rms"):
            r["base_" + kk] = rb[kk]
        r["dD_rms"] = float(np.sqrt(np.mean(dDg[dDg != 0] ** 2))) if (dDg != 0).any() else 0.0
        # 大面方向準不準：每一面「真值平均坡度 − 底平均坡度」 vs 解出的 (δp, δq)
        pt, qt = HS.grad(np.where(np.isfinite(Dt), Dt, g.D0), g.h); pb, qb = HS.grad(g.D0, g.h)
        lab = planes(g, case["mp"], g.D0, opt)[0]
        PQ = np.array(info["PQ"])
        tr, es = [], []
        for k in range(info["K"]):
            mk = (lab == k) & np.isfinite(Dt) & np.isfinite(pt) & np.isfinite(pb) & (np.abs(Dt - g.D0) < 25)
            if mk.sum() < 10: continue
            tr.append([np.mean(pt[mk] - pb[mk]), np.mean(qt[mk] - qb[mk])]); es.append(PQ[k, 1:])
        tr = np.array(tr); es = np.array(es)
        r["plane_true_rms"] = float(np.sqrt(np.mean(tr ** 2)))
        r["plane_err_rms"] = float(np.sqrt(np.mean((es - tr) ** 2)))
        r["plane_corr"] = float(np.corrcoef(tr.ravel(), es.ravel())[0, 1])
        r["K"] = info["K"]; r["sec"] = info["sec"]
        rows.append(r)
        if verbose:
            print(fmt2(h, dict(M.summarize([r]), **{k: r[k] for k in XK})), " %ss" % info["sec"], flush=True)
    s = M.summarize(rows)
    for k in XK + ["base_fixed_med", "base_fixed_p90", "base_mid_rms", "base_surf_med", "base_surf_p90", "base_surf_rms"]:
        s[k] = round(float(np.mean([r[k] for r in rows])), 3)
    return rows, s


XK = ["hp_rms", "base_hp_rms", "all_rms", "base_all_rms", "dD_rms", "plane_true_rms", "plane_err_rms", "plane_corr"]


def fmt2(name, s):
    return M.fmt_row(name, s) + "  ‖ 細節 %.3f（底 %.3f）全 %.2f（底 %.2f）δD %.2f｜大面坡度 真 %.3f 誤 %.3f 相關 %.2f" % (
        s["hp_rms"], s["base_hp_rms"], s["all_rms"], s["base_all_rms"], s["dD_rms"], s["plane_true_rms"], s["plane_err_rms"], s["plane_corr"])


def opts_from(a):
    o = dict(DEF)
    for k in DEF:
        if k in a: o[k] = type(DEF[k])(a[k]) if not isinstance(DEF[k], str) else a[k]
    return o


def cmd_gt(a):
    opt = opts_from(a)
    heads = a.get("heads", ",".join(M.HEADS_TUNE)).split(",")
    rows, s = run_gt(heads, opt)
    print(fmt2("平均", s))
    print("底（%s）：固定 %.2f／%.2f 中線 %.2f 面 %.2f／%.2f／%.2f" % (opt["base"], s["base_fixed_med"], s["base_fixed_p90"], s["base_mid_rms"], s["base_surf_med"], s["base_surf_p90"], s["base_surf_rms"]))
    M.jsave(dict(opt=opt, heads=heads, summary=s, rows=rows, cam_mode=os.environ.get("FM_CAM", "ba")), os.path.join(OUT, "gt_%s.json" % a.get("tag", "gt")))


def cmd_sweep(a):
    heads = a.get("heads", ",".join(M.HEADS_TUNE)).split(",")
    res = []
    for c in a["grid"].split(";"):
        cb = dict(kv.split("=") for kv in c.split(":")) if c else {}
        opt = opts_from(dict(a, **cb))
        _, s = run_gt(heads, opt, verbose=False)
        print("%-40s " % c + fmt2("", s), flush=True)
        res.append(dict(combo=c, opt=opt, summary=s))
    M.jsave(res, os.path.join(OUT, "sweep_%s.json" % a.get("tag", "a")))


# ---------------------------------------------------------------------------------------------
# 主角
# ---------------------------------------------------------------------------------------------
def cmd_hero(a):
    opt = opts_from(a)
    case = M.hero_case()
    if opt["base"] == "krig":
        K_ = np.load(os.path.join(OUT, "in_krig_hero.npz")); Vb, Tb = K_["V"].astype(float), K_["T"]
    else:
        Vb, Tb = M.hero_head_mesh()
    g = grid_for(case, Vb, Tb)
    keep = {}
    dDg, info = solve(g, case["mp"], case["imgs"], case["cams"], opt, hero=True, keep=keep)
    V2 = HS.apply_mesh(Vb, Tb, g, dDg)
    nz = dDg[dDg != 0]
    print("主角（底 %s）：%d 面；δD RMS %.2f mm、範圍 %+.2f／%+.2f；%ss" % (opt["base"], info["K"], np.sqrt(np.mean(nz ** 2)), nz.min(), nz.max(), info["sec"]))
    for h_ in info["hist"]: print("  ", h_)
    os.makedirs(OUT, exist_ok=True)
    Mg = M.read_glb(os.path.join(M.HERO, "01-hero.glb"))
    ez = float(a.get("eyez", 1585.442))
    for tagname, VV in (("hero_" + KEY, V2), ("hero_base", Vb)):
        Vs, Ts, TPs, n0 = [VV], [Tb], [np.array(["face"] * len(Tb))], len(VV)
        for k, (Ve, Te) in Mg.items():
            kl = k.lower()
            if "eye" in kl and "brow" not in kl and "lash" not in kl:
                Ve = M.gl_to_model(Ve)
                if (Ve[:, 2] > 1500).all():
                    Vs.append(Ve); Ts.append(Te + n0); TPs.append(np.array(["eyeL"] * len(Te))); n0 += len(Ve)
        # face_skin_render 的 kind=ict 會加 dz＝(主角 GLB 眼睛高 − 1597.5)；這份網格已經是主角 GLB 座標 → 先扣回去
        M.save_mesh(os.path.join(OUT, tagname + ".npz"), np.vstack(Vs) - np.array([0, 0, ez - 1597.5]), np.vstack(Ts), np.concatenate(TPs))
    M.write_obj(os.path.join(OUT, "hero_%s_head.obj" % KEY), V2, Tb)
    np.savez_compressed(os.path.join(OUT, "hero_keep.npz"), **{k: np.asarray(v) for k, v in keep.items() if k != "view"})
    M.jsave(dict(opt=opt, info=info), os.path.join(OUT, "hero_info.json"))
    # GT 示範頭（t01）過程資料
    h = a.get("figh", "t01")
    case2, Vb2, Tb2, g2, Dt = get_case(h, opt["base"] if opt["base"] != "krig" or True else "m00")
    o2 = dict(opt, alb=int(a.get("gtalb", 0)))
    keep2 = {}
    dD2, info2 = solve(g2, case2["mp"], case2["imgs"], case2["cams"], o2, keep=keep2)
    keep2["Dt"] = Dt
    pt, qt = HS.grad(np.where(np.isfinite(Dt), Dt, g2.D0), g2.h); pb, qb = HS.grad(g2.D0, g2.h)
    TPQ = np.zeros((info2["K"], 2))
    for k in range(info2["K"]):
        mk = (keep2["lab"] == k) & np.isfinite(pt) & np.isfinite(pb) & np.isfinite(Dt) & (np.abs(Dt - g2.D0) < 25)
        if mk.sum(): TPQ[k] = [np.mean(pt[mk] - pb[mk]), np.mean(qt[mk] - qb[mk])]
    keep2["TPQ"] = TPQ
    np.savez_compressed(os.path.join(OUT, "gt_keep.npz"), **{k: np.asarray(v) for k, v in keep2.items() if k != "view"})


# ---------------------------------------------------------------------------------------------
# 過程圖（本機）：python face_more_asaro-planes.py fig <資料夾（gt_keep/hero_keep/gt json）> <網頁 img 夾>
# ---------------------------------------------------------------------------------------------
def _font(n):
    from PIL import ImageFont
    for f in (r"C:\Windows\Fonts\msjhbd.ttc", r"C:\Windows\Fonts\msjh.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"):
        if os.path.exists(f): return ImageFont.truetype(f, n)
    return ImageFont.load_default()


def cmd_fig(argv):
    from PIL import Image, ImageDraw
    src, dst = argv[0], argv[1]
    K = dict(np.load(os.path.join(src, "gt_keep.npz"), allow_pickle=True))
    Hk = dict(np.load(os.path.join(src, "hero_keep.npz"), allow_pickle=True))
    num = json.load(open(os.path.join(src, "numbers.json"), encoding="utf-8")) if os.path.exists(os.path.join(src, "numbers.json")) else {}
    S = 270
    f24, f17, f15 = _font(24), _font(17), _font(15)
    BGc = (236, 236, 238)

    def crop(Kk, A):
        ii, jj = np.nonzero(Kk["roi"])
        return A[ii.min():ii.max() + 1, jj.min():jj.max() + 1][::-1, ::-1]

    def tile(Kk, A):
        im = Image.fromarray(np.clip(crop(Kk, A), 0, 255).astype(np.uint8)); w, h = im.size; k = S / max(w, h)
        im = im.resize((max(int(w * k), 1), max(int(h * k), 1)), Image.NEAREST)
        b = Image.new("RGB", (S, S), BGc); b.paste(im, ((S - im.size[0]) // 2, (S - im.size[1]) // 2)); return b

    def gray(A, m):
        v = A[m & np.isfinite(A)]; lo, hi = np.quantile(v, .02), np.quantile(v, .98)
        o = np.stack([np.clip((A - lo) / max(hi - lo, 1e-9), 0, 1) * 255] * 3, -1); o[~(m & np.isfinite(A))] = BGc; return o

    def div(A, m, lim):
        t = np.clip(np.nan_to_num(A) / lim, -1, 1)
        o = np.stack([np.where(t > 0, 255, 255 * (1 + t)), 255 * (1 - np.abs(t)), np.where(t < 0, 255, 255 * (1 - t))], -1); o[~m] = BGc; return o

    def planecol(Kk):
        lab = Kk["lab"]; rng = np.random.default_rng(3)
        cols = rng.integers(90, 235, (lab.max() + 2, 3)); o = np.zeros(lab.shape + (3,)); o[:] = BGc
        o[lab >= 0] = cols[lab[lab >= 0]]
        # 面界畫深色
        e = (lab != np.roll(lab, 1, 0)) | (lab != np.roll(lab, 1, 1))
        o[e & Kk["roi"]] = (60, 60, 60)
        o[~Kk["roi"]] = BGc
        return o

    def planemean(Kk, A):
        lab = Kk["lab"]; o = np.full(lab.shape, np.nan)
        for k in range(lab.max() + 1):
            mk = (lab == k) & np.isfinite(A) & (Kk["W"] > 0)
            if mk.any(): o[lab == k] = np.mean(A[mk])
        return o

    def arrows(img_tile, Kk, PQ, col, scale):
        # 每一面中心畫坡度修正箭頭（畫面左右翻轉：角色右在左）
        d = ImageDraw.Draw(img_tile)
        lab = Kk["lab"]; ii, jj = np.nonzero(Kk["roi"]); i0, i1, j0, j1 = ii.min(), ii.max(), jj.min(), jj.max()
        hgt, wid = i1 - i0 + 1, j1 - j0 + 1; k = S / max(hgt, wid); ox = (S - wid * k) / 2; oy = (S - hgt * k) / 2
        for kk in range(len(PQ)):
            mk = lab == kk
            if not mk.any(): continue
            ci, cj = np.argwhere(mk).mean(0)
            x = ox + (j1 - cj) * k; y = oy + (i1 - ci) * k
            dx, dz = -PQ[kk][0] * scale, -PQ[kk][1] * scale        # 畫面 x 翻轉、z 往上
            d.line([(x, y), (x + dx, y + dz)], fill=col, width=3); d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=col)

    def panels(Kk, hero):
        m = Kk["roi"]; u = Kk["use"] & (Kk["W"] > 0)
        rat = np.where(u, Kk["I"] / np.maximum(Kk["S0"], 1e-4) - 1, np.nan)
        pm = planemean(Kk, rat)
        dD = Kk["dD"]; lim_d = max(np.quantile(np.abs(dD[m]), .99), 0.3)
        PQ = Kk["PQ"][:, 1:]
        t5 = tile(Kk, planecol(Kk))
        t6 = tile(Kk, planecol(Kk) * 0.35 + 255 * 0.65)
        arrows(t6, Kk, PQ, (200, 40, 30), 300)
        if not hero and "TPQ" in Kk: arrows(t6, Kk, Kk["TPQ"], (30, 90, 200), 300)
        P = [(tile(Kk, gray(Kk["I"], m)), "① 照片亮度（取到模板格上）", "灰＝眼、鼻孔%s 等不量" % ("、眉、唇" if hero else "")),
             (t5, "② 分成 %d 個 Asaro 大面" % len(Kk["names"]), "額／眉間／鼻背鼻側／顴／頰／上唇／頦，左右分開"),
             (tile(Kk, div(np.where(u, rat, 0), m & np.isfinite(rat), 0.25)), "③ 逐格比值 照片÷擬合光", "雜訊多（痣、毛孔、刻面）"),
             (tile(Kk, div(np.nan_to_num(pm), m & np.isfinite(pm), 0.12)), "④ 每一面平均 → 一個數", "3 張照片 × 每面 → 解面的方向"),
             (t6, "⑤ 每一面坡度修正（紅）", "藍＝標準答案的真修正" if not hero else "箭頭＝該面往哪邊轉"),
             (tile(Kk, div(dD, m, lim_d)), "⑥ Poisson 積成深度 δD", "紅往前、藍往後（±%.1f mm）" % lim_d)]
        return P
    PG = panels(K, False); PH = panels(Hk, True)
    Wd = max(20 + 6 * (S + 6), 1500); Hh = 130 + 2 * (S + 100) + 120
    img = Image.new("RGB", (Wd, Hh), (250, 249, 246)); d = ImageDraw.Draw(img)
    d.text((20, 14), "Asaro 頭像大面（asaro-planes）：把臉分成約 30 個平面，每一面用 3 張照片的平均亮度解出「面朝哪個方向」→ 積分成深度修正", fill=(20, 20, 20), font=f24)
    d.text((20, 52), "雕塑對應：Asaro 頭像把頭簡化成一塊塊平面，面與面的轉折決定立體感。一面只量一個方向（2 個數），整面平均，不怕痣、毛孔、眉影這種小的顏色變化。", fill=(70, 70, 70), font=f17)
    d.text((20, 78), "光照沿用 hillshade 的 2 階球諧擬合，每輪用新形狀重擬。上排：標準答案頭 t01（ICT 算圖當照片）；下排：主角 AI 照片（另外每一面解一個膚色倍數）。圖只畫正面那張。", fill=(70, 70, 70), font=f17)
    y = 110
    for lab_, P in (("標準答案 t01", PG), ("主角", PH)):
        d.text((20, y), lab_, fill=(110, 50, 20), font=f24); y += 34
        for j, (t, t1, t2) in enumerate(P):
            x = 20 + j * (S + 6); img.paste(t, (x, y))
            d.text((x + 4, y + S + 4), t1, fill=(20, 20, 20), font=f17); d.text((x + 4, y + S + 26), t2, fill=(90, 90, 90), font=f15)
        y += S + 60
    for k, t in enumerate(num.get("lines", [])):
        d.text((20, y + k * 26), t, fill=(20, 20, 20), font=f17)
    img.save(os.path.join(dst, KEY + "_proc.jpg"), quality=85)
    print("存", os.path.join(dst, KEY + "_proc.jpg"), img.size)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "gt"
    if cmd == "fig":
        cmd_fig(sys.argv[2:]); sys.exit()
    a = HS.parse(sys.argv[2:])
    dict(gt=cmd_gt, sweep=cmd_sweep, hero=cmd_hero)[cmd](a)
