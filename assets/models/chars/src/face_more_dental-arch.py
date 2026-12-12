# 方法 dental-arch：牙弓形先驗（牙科 Braun β 函數）修口周的水平截面
#   想法：上下唇和口周的皮膚包在牙弓外面，水平截面的弧度跟著牙弓走；牙弓寬跟口寬（ch–ch）有比例關係。
#         剪影和標點都量不到「嘴角往後繞多少」，這裡用牙弓的形狀來補：
#   ① 底面＝krig 的結果（中線已由側面剪影量好）。
#   ② 在口裂（sto）那一列，把底面的水平截面擬合 Braun β 弓：y(x)＝yb＋3.0314·D·[(1/2＋x/W)(1/2−x/W)]^0.8（W 弓寬、D 弓深）。
#   ③ 照片量：嘴角 mouth_R/L、唇峰 lip_peak_R/L 的三角化 3D 位置（標點，不加先驗）→ 口寬比、嘴角／唇峰的深度殘差。
#   ④ 解新的弓 (D′, W′)：中線深度固定（剪影量的），嘴角／唇峰殘差（σ 標點）、W′≈W·口寬比（先驗）、D′≈D（先驗）。
#   ⑤ 修正：口周 sto ±15 mm 的每一列，模板截面＋（β′ 弓 − β 弓），上下用高斯淡出、左右到 |x|≈W/2 外淡出。
#   全部 numpy／scipy 自己寫；測站、趨勢面沿用 face_more_krig.py（只 import）。
# 用法（DGX face-more 容器）：
#   python -X utf8 /fm/src/face_more_dental-arch.py gt [--set tune|test] [--k 1] [--sw 0.08] [--sd 3] [--tag x]
#   python -X utf8 /fm/src/face_more_dental-arch.py hero [--cams <featcurve pkl>]
import os, sys, time, json
import numpy as np
from scipy.optimize import least_squares
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M
import face_more_krig as K
F, G = M.F, M.G

KEY = "dental-arch"
OUT = os.path.join(M.FM, "out", KEY)
LX, LZ, SF = 15.0, 8.0, 4.0
CB = 3.0314


def beta(x, yb, D, W):
    u = np.clip(0.25 - (np.asarray(x) / W) ** 2, 0, None)
    return yb + CB * D * u ** 0.8


def fit_arch(xs, ys):
    ok = np.isfinite(ys)
    xs, ys = xs[ok], ys[ok]
    y0 = ys[np.argmin(np.abs(xs))]
    f = lambda p: beta(xs, p[0], p[1], p[2]) - ys
    r = least_squares(f, [y0 - 25, 25, 90], bounds=([y0 - 80, 3, 50], [y0, 80, 130]))
    return r.x, float(np.sqrt(np.mean(r.fun ** 2)))


def triangulate(case, names):
    obs = F.load_obs(case["lab"], types=("fixed",))
    byn = {}
    for o in obs: byn.setdefault(o[1], []).append(o)
    out = {}
    for n in names:
        ol = byn.get(n, [])
        A, bb = [], []
        for (v, _, u, vv, su, sv) in ol:
            c = case["cams"][v]
            for ax, (val, sg) in enumerate(((u, su), (vv, sv))):
                if sg >= 1e3: continue
                A.append(c["s"] * c["R"][ax] / sg); bb.append((val - c["t"][ax] + c["s"] * c["R"][ax] @ F.C0) / sg)
        if len(A) >= 4:
            out[n] = np.linalg.lstsq(np.array(A), np.array(bb), rcond=None)[0]
    return out


def arch_correct(V, T, case, mpP, k=1.0, sw=0.08, sd=3.0, sig_p=3.0, zfade=8.0, log=None):
    """V＝底面（krig 結果）。回傳修正後的 V 與資訊"""
    dm = case["dm"]
    D0 = F.raster_depth(V, T, dm)
    zs, xs = dm.zs, dm.xs
    zsto = mpP["sto"][2]; zls = mpP["ls"][2]
    row = lambda z: np.array([np.nanmax(D0[np.abs(zs - z) <= 0.6][:, j]) if np.isfinite(D0[np.abs(zs - z) <= 0.6][:, j]).any() else np.nan for j in range(len(xs))])
    xsel = np.abs(xs) <= 34
    # 口裂那一列有唇縫 → 用上下 2 mm 的最大值（外形）
    with np.errstate(all="ignore"):
        yrow = np.nanmax(np.stack([row(zsto + d) for d in (-2, -1, 0, 1, 2)]), 0)
    (yb, Dd, W), rms = fit_arch(xs[xsel], yrow[xsel])
    tmw = abs(mpP["mouth_R"][0] - mpP["mouth_L"][0])
    P = triangulate(case, ["mouth_R", "mouth_L", "lip_peak_R", "lip_peak_L"])
    info = dict(yb=yb, D=Dd, W=W, fit_rms=rms)
    if "mouth_R" not in P or "mouth_L" not in P:
        return V.copy(), dict(info, skip="沒有嘴角")
    chw = abs(P["mouth_R"][0] - P["mouth_L"][0]); ratio = chw / tmw
    obs = []          # (x, 觀測殘差 δ)
    for n in ("mouth_R", "mouth_L", "lip_peak_R", "lip_peak_L"):
        if n not in P: continue
        X = P[n]
        yk = M.sample_grid(D0, dm, X[0], X[2])
        if np.isfinite(yk) and abs(X[1] - yk) < 12: obs.append((X[0], X[1] - yk, n))
    if not obs:
        return V.copy(), dict(info, skip="沒有觀測")
    y0 = yb + Dd * CB * 0.25 ** 0.8      # 中線深度（固定）
    def res(p):
        D2, W2 = p
        yb2 = y0 - CB * D2 * 0.25 ** 0.8
        r = [((beta(x, yb2, D2, W2) - beta(x, yb, Dd, W)) - d) / sig_p for (x, d, _) in obs]
        r.append((W2 - W * ratio) / (sw * W)); r.append((D2 - Dd) / sd)
        return np.array(r)
    sol = least_squares(res, [Dd, W * ratio], bounds=([3, 45], [100, 150])).x
    D2 = Dd + k * (sol[0] - Dd); W2 = W + k * (sol[1] - W)
    yb2 = y0 - CB * D2 * 0.25 ** 0.8
    # 套到頂點：Δy(x,z)＝w_z·w_x·（β′−β）
    dy = beta(V[:, 0], yb2, D2, W2) - beta(V[:, 0], yb, Dd, W)
    wx = np.clip((min(W, W2) / 2 - np.abs(V[:, 0])) / 8.0, 0, 1); wx = wx * wx * (3 - 2 * wx)
    wz = np.exp(-0.5 * ((V[:, 2] - zsto) / zfade) ** 2) * (np.abs(V[:, 2] - zsto) < 15 + 2 * zfade)
    N = M.vert_normals(V, T)
    wn = np.clip((N[:, 1] - 0.05) / 0.3, 0, 1); wn = wn * wn * (3 - 2 * wn)
    Vn = V.copy(); Vn[:, 1] += wx * wz * wn * dy
    info.update(D2=D2, W2=W2, yb2=yb2, ratio=ratio, obs=[(round(float(x), 1), round(float(d), 2), n) for x, d, n in obs],
                dy_max=float(np.abs(wx * wz * wn * dy).max()))
    return Vn, info


def peri_eval(Vr, Tr, case):
    """口周單項：|x|<35、真值 sto ±15 mm 的正面深度 |ΔY| 中位／P90；嘴角（mouth_R/L）沿法線誤差見 evaluate 的 fixed"""
    C = M.ctx(); dm = case["dm"]; h = case["h"]
    Va, H = M.head_aligned(h, case["sim"])
    Dt = F.raster_depth(Va, H["T"], dm); Dp = F.raster_depth(Vr, Tr, dm)
    sto = G.sim_apply(*case["sim"], np.array(C["truth"]["heads"][h]["points"]["sto"]))[0]
    X, Z = np.meshgrid(dm.xs, dm.zs)
    roi = (np.abs(X) < 35) & (np.abs(Z - sto[2]) < 15) & np.isfinite(Dt) & np.isfinite(Dp) & (np.abs(Dp - Dt) < 25)
    side = roi & (np.abs(X) > 15)
    e = np.abs(Dp - Dt)
    return dict(peri_med=float(np.median(e[roi])), peri_p90=float(np.quantile(e[roi], .9)),
                peri_side_med=float(np.median(e[side])), peri_side_p90=float(np.quantile(e[side], .9)))


def corner(r):
    v = [abs(r["fixed"].get(n)) for n in ("mouth_R", "mouth_L") if r["fixed"].get(n) is not None]
    return float(np.mean(v)) if v else float("nan")


def run_gt(heads, o, tag):
    Vm, Tm = M.model_mesh()
    out = {"model": [], "krig": [], "arch": []}; extra = {"model": [], "krig": [], "arch": []}; infos = []
    t0 = time.time()
    for h in heads:
        case = M.gt_case(h)
        Dt = F.raster_depth(Vm, Tm, case["dm"])
        S = K.stations(case, Vm, Tm, Dt, pts=True)
        Vk, _, _ = K.apply(Vm, Tm, S, LX, LZ, SF)
        Va, info = arch_correct(Vk, Tm, case, {n: p["xyz"] for n, p in case["mp"]["points"].items()}, **o)
        infos.append(dict(head=h, **{k: (round(v, 3) if isinstance(v, float) else v) for k, v in info.items()}))
        for nm, V in (("model", Vm), ("krig", Vk), ("arch", Va)):
            r = M.evaluate(V, Tm, case, nm); r.update(peri_eval(V, Tm, case)); r["corner"] = corner(r)
            out[nm].append(r)
        a, kk = out["arch"][-1], out["krig"][-1]
        print("  %s krig 嘴角 %.2f 口周 %.2f/%.2f 側 %.2f | 牙弓 嘴角 %.2f 口周 %.2f/%.2f 側 %.2f | 整體 固定 %.2f 面 %.2f/%.2f | W %.0f→%.0f D %.1f→%.1f 最大修 %.1f (%.0f s)" % (
            h, kk["corner"], kk["peri_med"], kk["peri_p90"], kk["peri_side_med"], a["corner"], a["peri_med"], a["peri_p90"], a["peri_side_med"],
            a["fixed_med"], a["surf_med"], a["surf_p90"], info["W"], info.get("W2", np.nan), info["D"], info.get("D2", np.nan), info.get("dy_max", 0), time.time() - t0), flush=True)
        if h in ("t01", "v01"):
            M.save_mesh(os.path.join(OUT, "gt_%s%s.npz" % (h, tag)), Va, Tm)
    summ = {}
    for nm in out:
        s = M.summarize(out[nm])
        for k2 in ("peri_med", "peri_p90", "peri_side_med", "peri_side_p90", "corner"):
            s[k2] = round(float(np.nanmean([r[k2] for r in out[nm]])), 2)
        summ[nm] = s
        print(M.fmt_row(nm, s), "| 嘴角 %.2f 口周 %.2f/%.2f 口周側 %.2f/%.2f" % (s["corner"], s["peri_med"], s["peri_p90"], s["peri_side_med"], s["peri_side_p90"]))
    M.jsave(dict(rows=out, summary=summ, info=infos, opts=o), os.path.join(OUT, "eval%s.json" % tag))


def run_hero(o, cams_pkl=None):
    import pickle
    case = M.hero_case()
    Vt, Tt = M.hero_head_mesh()
    mpP = {n: p["xyz"] for n, p in case["mp"]["points"].items()}
    if cams_pkl:
        case["cams"] = pickle.load(open(cams_pkl, "rb"))["cams"]
        mpP = {n: (np.array(x) + [0, 0, -12.4]).tolist() for n, x in mpP.items()}
        case["mp"] = dict(case["mp"]); case["mp"]["points"] = {n: dict(p, xyz=mpP[n]) for n, p in case["mp"]["points"].items()}
    Dt = F.raster_depth(Vt, Tt, case["dm"])
    S = K.stations(case, Vt, Tt, Dt, pts=True)
    Vk, _, _ = K.apply(Vt, Tt, S, LX, LZ, SF)
    Va, info = arch_correct(Vk, Tt, case, mpP, **o)
    M.save_mesh(os.path.join(OUT, "hero.npz"), Va, Tt)
    M.save_mesh(os.path.join(OUT, "hero_krig.npz"), Vk, Tt)
    # 示意圖用：口裂列的截面（krig、β、β′）
    dm = case["dm"]; D0 = F.raster_depth(Vk, Tt, dm); D1 = F.raster_depth(Va, Tt, dm)
    zsto = mpP["sto"][2]
    rows = [np.nanmax(Dx[np.abs(dm.zs - zsto) <= 2.1], 0) for Dx in (D0, D1)]
    np.savez_compressed(os.path.join(OUT, "hero_arch.npz"), xs=dm.xs, krig=rows[0], arch=rows[1], zsto=zsto,
                        dD=np.nan_to_num(D1 - D0)[::2, ::2], gxs=dm.xs[::2], gzs=dm.zs[::2],
                        p=np.array([info["yb"], info["D"], info["W"], info.get("yb2", np.nan), info.get("D2", np.nan), info.get("W2", np.nan)]))
    M.jsave(info, os.path.join(OUT, "hero_info.json"))
    print("hero 牙弓：", {k: (round(v, 2) if isinstance(v, float) else v) for k, v in info.items()})


if __name__ == "__main__":
    a = sys.argv[1:]; mode = a[0]; A = {a[i][2:]: a[i + 1] for i in range(1, len(a) - 1, 2)}
    o = dict(k=float(A.get("k", 1)), sw=float(A.get("sw", 0.08)), sd=float(A.get("sd", 3)), zfade=float(A.get("zf", 8)), sig_p=float(A.get("sp", 3)))
    if mode == "gt":
        st = A.get("set", "tune")
        heads = A["heads"].split(",") if "heads" in A else (M.HEADS_TUNE if st == "tune" else M.HEADS_TEST)
        run_gt(heads, o, A.get("tag", "_%s_k%g_sw%g_sd%g_zf%g_sp%g" % (st, o["k"], o["sw"], o["sd"], o["zfade"], o["sig_p"])))
    else:
        run_hero(o, A.get("cams"))
