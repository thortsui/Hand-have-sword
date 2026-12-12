# 方法 sliding-semilandmarks：幾何形態測量的「滑動半標點＋3D 薄板樣條（TPS）」（Bookstein 1997、Gunz 2005）
#   問題：曲線（眼瞼緣、唇紅邊、鼻底、眉、側面剖面、臉頰輪廓）上的點沒有固定的對應位置——照片只告訴你「點在線上」，
#         不告訴你在線上的哪裡。featcurve 用 Laplacian 把模板拉到曲線（點不滑動，用模板原本的間距）。
#   做法：
#   ① 曲線：模板（ICT m00／主角 MPFB）同名曲線，等距放 K 個半標點；固定點（眼角、嘴角、唇峰、鼻翼、耳…）當標點。
#   ② 照片端 3D 曲線：每條曲線在 4 張照片的描線上「沿線滑動」三角化（投影只要求落在描線上，沿線方向用位移的平滑項定）；
#      側面剖面＝側面剪影每列最前點（krig 的測站 a）；臉頰輪廓＝3/4 剪影輪廓點（krig 的測站 b）；固定點＝標點三角化。
#   ③ 滑動：目標半標點沿自己曲線的切線滑動，讓「模板 → 目標」的 TPS 彎曲能量最小（Gunz 2005 的閉式解），
#      再投回目標曲線上；交替 4 次。
#   ④ 用最後的對應解平滑 TPS（每個點依量測 σ 加 λ），變形整個模板網格；離所有標點越遠位移越淡出（TPS 是全域的）。
#   全部 numpy／scipy 自己寫，沒有學習模型。只動頂點位置：拓樸、UV、骨架不變。
# 用法（DGX face-more 容器）：
#   python -X utf8 /fm/src/face_more_sliding-semilandmarks.py gt [--set tune|test] [--opts k=v,...] [--tag x]
#   python -X utf8 /fm/src/face_more_sliding-semilandmarks.py hero [--opts ...]
import os, sys, time, json, math, zlib, importlib, pickle
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M
import face_more_krig as K
FC = importlib.import_module("face_more_featcurve-rubbersheet")
F, G = M.F, M.G

KEY = "sliding-semilandmarks"
OUT = os.path.join(M.FM, "out", KEY)
DEF = dict(
    slide=1,          # 1＝滑動（本方法）；0＝不滑動（半標點留在三角化的位置）
    n_slide=4,
    lam=1.0,          # TPS 平滑：λ·σ²（mm²）加在對角
    sig_semi=1.2,     # 曲線半標點 σ mm
    sig_prof=1.0, sig_cont=2.5, sig_pt=3.0,
    fade0=12.0, fade1=35.0,   # 離最近標點 fade0 mm 內全量，fade1 外為 0
    curves="eyes,lips,mouth,nose,bridge,brows",
    prof=1, cont=1, pts=1,
    lam_s=30.0,       # 三角化：位移二階差分平滑
    eps=0.01,         # 三角化：位移弱錨（mm⁻²）
    sig_tr=2.0,       # 描線 σ px
)


def parse_opts(s):
    o = {}
    for kv in (s or "").split(","):
        if "=" in kv:
            k, v = kv.split("=", 1)
            try: v = float(v)
            except ValueError: pass
            o[k.strip()] = v
    return o


def resample(P, n):
    P = np.asarray(P, float)
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    s = np.linspace(0, d[-1], n)
    return np.stack([np.interp(s, d, P[:, k]) for k in range(3)], 1)


def n_semi(name, L):
    return int(np.clip(round(L / 4.0), 6, 18))


# ---------------------------------------------------------------------------------------------
# ② 照片端 3D 曲線：沿描線滑動的三角化
# ---------------------------------------------------------------------------------------------
def triangulate_curve(P0, cams, traces, cname, o):
    n = len(P0)
    X = P0.copy()
    D2 = np.zeros((max(n - 2, 0), n))
    for i in range(n - 2): D2[i, i:i + 3] = [1, -2, 1]
    for it in range(5):
        gate = 15.0 if it < 2 else 6.0
        A, b = [], []
        for v, c in cams.items():
            tr = traces.get((cname, v))
            if tr is None: continue
            uv = M.project(c, X)
            good, p, nn = tr.query(uv, gate)
            R2 = c["s"] * np.asarray(c["R"])[:2]
            for i in np.flatnonzero(good):
                row = np.zeros(3 * n); row[3 * i:3 * i + 3] = nn[i] @ R2
                A.append(row / o["sig_tr"]); b.append(-(nn[i] @ (uv[i] - p[i])) / o["sig_tr"])
        if not A: return None, 0
        A = np.array(A); b = np.array(b)
        # 正則：位移（X+dX−P0）的二階差分、弱錨
        Dx = X - P0
        Ls = np.kron(D2, np.eye(3)) * math.sqrt(o["lam_s"])
        Le = np.eye(3 * n) * math.sqrt(o["eps"])
        AA = np.vstack([A, Ls, Le]); bb = np.concatenate([b, -Ls @ Dx.ravel(), -Le @ Dx.ravel()])
        dX = np.linalg.lstsq(AA, bb, rcond=None)[0].reshape(n, 3)
        X = X + dX
    return X, len(A)


# ---------------------------------------------------------------------------------------------
# ③ 滑動（Gunz 2005）＋ ④ TPS
# ---------------------------------------------------------------------------------------------
def tps_L(Pt):
    n = len(Pt)
    Kk = -np.linalg.norm(Pt[:, None] - Pt[None], axis=2)         # 3D 雙調和核 U(r)＝−r（條件正定 → 彎曲能量矩陣半正定、可加平滑 λ）
    Pm = np.hstack([np.ones((n, 1)), Pt])
    L = np.zeros((n + 4, n + 4)); L[:n, :n] = Kk; L[:n, n:] = Pm; L[n:, :n] = Pm.T
    return L


def bending_matrix(Pt):
    n = len(Pt)
    Li = np.linalg.pinv(tps_L(Pt))
    return Li[:n, :n]


def polyline_project(Q, curve):
    """Q 投到折線 curve 上的最近點與該處切線"""
    A, B = curve[:-1], curve[1:]
    AB = B - A; l2 = np.maximum((AB ** 2).sum(1), 1e-12)
    out, tan = np.zeros_like(Q), np.zeros_like(Q)
    for i, q in enumerate(Q):
        t = np.clip(((q - A) * AB).sum(1) / l2, 0, 1)
        P = A + AB * t[:, None]; k = int(np.argmin(((P - q) ** 2).sum(1)))
        out[i] = P[k]; tan[i] = AB[k] / math.sqrt(l2[k])
    return out, tan


def slide(Pt, Y, groups, n_it=4, maxs=None):
    """Pt 模板組態、Y 目標組態；groups: list of (索引陣列, 目標折線)；回傳滑動後的 Y 與每點移動量"""
    Be = bending_matrix(Pt)
    n = len(Pt)
    B3 = np.kron(np.eye(3), Be)
    Y = Y.copy(); Y0 = Y.copy()
    semi = np.concatenate([g[0] for g in groups]) if groups else np.zeros(0, int)
    for it in range(n_it):
        Tn = np.zeros((n, 3))
        for idx, curve in groups:
            _, t = polyline_project(Y[idx], curve); Tn[idx] = t
        U = np.zeros((3 * n, len(semi)))
        for j, i in enumerate(semi):
            for d in range(3): U[d * n + i, j] = Tn[i, d]
        y = np.concatenate([Y[:, d] for d in range(3)])
        s = -np.linalg.lstsq(U.T @ B3 @ U, U.T @ B3 @ y, rcond=None)[0]
        if maxs is not None: s = np.clip(s, -maxs, maxs)
        Y[semi] += s[:, None] * Tn[semi]
        for idx, curve in groups:
            Y[idx], _ = polyline_project(Y[idx], curve)
    return Y, np.linalg.norm(Y - Y0, axis=1)


def tps_fit(Pt, Y, sig, lam):
    n = len(Pt)
    L = tps_L(Pt); L[:n, :n] += np.diag(lam * sig ** 2)
    rhs = np.zeros((n + 4, 3)); rhs[:n] = Y - Pt
    return np.linalg.solve(L, rhs)


def tps_apply(Pt, coef, X):
    n = len(Pt)
    out = np.zeros_like(X)
    for i in range(0, len(X), 20000):
        Q = X[i:i + 20000]
        Kq = -np.linalg.norm(Q[:, None] - Pt[None], axis=2)
        out[i:i + 20000] = Kq @ coef[:n] + np.hstack([np.ones((len(Q), 1)), Q]) @ coef[n:]
    return out


def fade_weight(V, Pt, o):
    from scipy.spatial import cKDTree
    d, _ = cKDTree(Pt).query(V)
    w = np.clip((o["fade1"] - d) / (o["fade1"] - o["fade0"]), 0, 1)
    return w * w * (3 - 2 * w)


# ---------------------------------------------------------------------------------------------
# 組態：模板端（Pt）、目標端（Y）、半標點群組
# ---------------------------------------------------------------------------------------------
def build_config(V, T, curves, cams, traces, case, ptmap, o, log=None):
    Pt, Y, sig, groups, kinds, info = [], [], [], [], [], {}
    grps = str(o["curves"]).split(",")
    def add(pt, y, s, kd):
        i0 = len(Pt); Pt.extend(list(pt)); Y.extend(list(y)); sig.extend([s] * len(pt)); kinds.extend([kd] * len(pt))
        return np.arange(i0, i0 + len(pt))
    # 曲線
    for cname, cu in curves.items():
        if cu["grp"] not in grps: continue
        P = V[cu["idx"]]
        L = np.linalg.norm(np.diff(P, axis=0), axis=1).sum()
        P0 = resample(P, n_semi(cname, L))
        X, nobs = triangulate_curve(P0, cams, traces, cname, o)
        if X is None or nobs < len(P0): continue
        # 端點（眼角、嘴角）交給固定點；半標點用中間的
        Xd = resample(X, 4 * len(X))           # 目標折線（滑動用）
        idx = add(P0[1:-1], X[1:-1], o["sig_semi"], "curve")
        groups.append((idx, Xd)); info[cname] = (len(P0), nobs)
    # 側面剖面、臉頰輪廓（剪影 → krig 的測站）
    if o["prof"] or o["cont"]:
        Dt = F.raster_depth(V, T, case["dm"])
        S = K.stations(case, V, T, Dt, pts=False)
        if o["prof"]:
            s0 = S[S[:, 4] == 0]; s0 = s0[np.argsort(s0[:, 1])]
            band = np.abs(case["dm"].xs) <= 3.0
            from scipy.ndimage import maximum_filter1d
            with np.errstate(all="ignore"): prof = np.nanmax(Dt[:, band], 1)
            prof = maximum_filter1d(np.where(np.isfinite(prof), prof, -1e9), 7); prof[prof < -1e8] = np.nan
            yt = np.interp(s0[:, 1], case["dm"].zs, prof)
            ok = np.isfinite(yt)
            s0, yt = s0[ok], yt[ok]
            if len(s0) > 8:
                Pp = np.stack([np.zeros(len(s0)), yt, s0[:, 1]], 1); Yp = Pp + np.stack([0 * yt, s0[:, 2], 0 * yt], 1)
                from scipy.ndimage import uniform_filter1d
                Yp[:, 1] = uniform_filter1d(Yp[:, 1], 3, mode="nearest")
                sel = np.arange(2, len(s0) - 2, 4)
                idx = add(Pp[sel], Yp[sel], o["sig_prof"], "prof")
                groups.append((idx, Yp)); info["profile"] = len(sel)
        if o["cont"]:
            s1 = S[S[:, 4] == 1]
            for sg in (1, -1):
                ss = s1[np.sign(s1[:, 0]) == sg]; ss = ss[np.argsort(ss[:, 1])]
                if len(ss) < 6: continue
                yt = np.array([M.sample_grid(Dt, case["dm"], x, z) for x, z in ss[:, :2]])
                ok = np.isfinite(yt); ss, yt = ss[ok], yt[ok]
                Pc = np.stack([ss[:, 0], yt, ss[:, 1]], 1); Yc = Pc.copy(); Yc[:, 1] += ss[:, 2]
                sel = np.arange(1, len(ss) - 1, 2)
                idx = add(Pc[sel], Yc[sel], o["sig_cont"], "cont")
                groups.append((idx, Yc)); info["contour%+d" % sg] = len(sel)
    # 固定點
    if o["pts"]:
        Pd = triangulate_named(case, list(ptmap))
        n_ = 0
        for nm, X in Pd.items():
            xt = ptmap[nm]
            if np.linalg.norm(X - xt) < 15:
                add([xt], [X], o["sig_pt"], "pt"); n_ += 1
        info["points"] = n_
    return np.array(Pt), np.array(Y), np.array(sig), groups, np.array(kinds), info


def triangulate_named(case, names):
    obs = F.load_obs(case["lab"], types=("fixed",))
    byn = {}
    for ob in obs: byn.setdefault(ob[1], []).append(ob)
    out = {}
    for n in names:
        A, bb = [], []
        for (v, _, u, vv, su, sv) in byn.get(n, []):
            c = case["cams"][v]
            for ax, (val, sg) in enumerate(((u, su), (vv, sv))):
                if sg >= 1e3: continue
                A.append(c["s"] * np.asarray(c["R"][ax]) / sg); bb.append((val - c["t"][ax] + c["s"] * np.asarray(c["R"][ax]) @ F.C0) / sg)
        if len(A) >= 4:
            out[n] = np.linalg.lstsq(np.array(A), np.array(bb), rcond=None)[0]
    return out


def deform(V, T, curves, cams, traces, case, ptmap, o):
    Pt, Y, sig, groups, kinds, info = build_config(V, T, curves, cams, traces, case, ptmap, o)
    if o["slide"]:
        Ys, mv = slide(Pt, Y, groups, int(o["n_slide"]), maxs=8.0)
    else:
        Ys, mv = Y, np.zeros(len(Y))
    coef = tps_fit(Pt, Ys, sig, o["lam"])
    D = tps_apply(Pt, coef, V)
    w = fade_weight(V, Pt, o)
    Vn = V + w[:, None] * D
    info["slide_med"] = float(np.median(mv[kinds != "pt"])) if (kinds != "pt").any() else 0.0
    info["slide_p90"] = float(np.quantile(mv[kinds != "pt"], .9)) if (kinds != "pt").any() else 0.0
    info["n"] = int(len(Pt))
    return Vn, dict(Pt=Pt, Y=Y, Ys=Ys, kinds=kinds, sig=sig), info


# ---------------------------------------------------------------------------------------------
def run_gt(heads, o, tag):
    TM = FC.template_ict()
    V, T = TM["V"], TM["T"]
    curves = TM["curves"]
    ptmap = {n: np.array(p["xyz"], float) for n, p in M.ctx()["mp"]["points"].items() if n in M.FIXED}
    fo = dict(FC.DEF)
    rows, t0 = [], time.time()
    for h in heads:
        case = M.gt_case(h)
        rng = np.random.default_rng(zlib.crc32(("fc|" + h).encode()))
        traces, _ = FC.make_traces_gt(h, case, curves, fo, rng)
        Vn, cfg, info = deform(V, T, curves, case["cams"], traces, case, ptmap, o)
        r = M.evaluate(Vn, T, case, KEY); r["info"] = info
        rows.append(r)
        print("  %s 點 %d 滑動 中位 %.2f/P90 %.2f mm | 固定 %.2f/%.2f 中線 %.2f 面 %.2f/%.2f/%.2f 偏 %+.2f (%.0f s)" % (
            h, info["n"], info["slide_med"], info["slide_p90"], r["fixed_med"], r["fixed_p90"], r["mid_rms"], r["surf_med"], r["surf_p90"], r["surf_rms"], r["surf_bias"], time.time() - t0), flush=True)
        if h in ("t01", "v01"):
            M.save_mesh(os.path.join(OUT, "gt_%s%s.npz" % (h, tag)), Vn, T)
            np.savez_compressed(os.path.join(OUT, "gt_%s%s_cfg.npz" % (h, tag)), **cfg)
    s = M.summarize(rows)
    print(M.fmt_row(KEY[:8] + tag, s))
    M.jsave(dict(rows=rows, summary=s, opts=o), os.path.join(OUT, "eval%s.json" % tag))


def run_hero(o, pkl):
    TMh = FC.hero_template()
    V, T, vm = TMh["V"], TMh["T"], TMh["vmap"]
    P = pickle.load(open(pkl, "rb"))
    cams = P["cams"]
    traces = {k: FC.Trace(r) for k, r in P["traces"].items()}
    case = M.hero_case(); case["cams"] = cams
    mp = dict(case["mp"]); mp["points"] = {n: dict(p, xyz=(np.array(p["xyz"]) + [0, 0, FC.HERO_DZ]).tolist()) for n, p in case["mp"]["points"].items()}
    case["mp"] = mp
    ptmap = {n: V[vm[n]] for n in M.FIXED if n in vm}
    o = dict(o, curves="eyes,lips,mouth,nose,bridge")      # 主角模板沒有眉毛曲線
    Vn, cfg, info = deform(V, T, TMh["curves"], cams, traces, case, ptmap, o)
    o0 = dict(o, slide=0)
    Vn0, _, info0 = deform(V, T, TMh["curves"], cams, traces, case, ptmap, o0)
    face = (V[:, 1] > 60)
    Dd = np.linalg.norm(Vn - V, axis=1)
    print("hero 點 %s；滑動 中位 %.2f／P90 %.2f mm；臉部位移 中位 %.2f、P90 %.2f、最大 %.2f；滑動 vs 不滑動 差 中位 %.2f、最大 %.2f mm" % (
        {k: v for k, v in info.items() if not k.startswith("slide")}, info["slide_med"], info["slide_p90"], np.median(Dd[face]), np.quantile(Dd[face], .9), Dd.max(),
        np.median(np.linalg.norm(Vn - Vn0, axis=1)[face]), np.linalg.norm(Vn - Vn0, axis=1).max()))
    M.save_mesh(os.path.join(OUT, "hero.npz"), Vn, T)
    M.save_mesh(os.path.join(OUT, "hero_noslide.npz"), Vn0, T)
    np.savez_compressed(os.path.join(OUT, "hero_cfg.npz"), V0=V, **cfg)
    M.jsave(dict(info=info, info_noslide=info0, opts=o), os.path.join(OUT, "hero_info.json"))


if __name__ == "__main__":
    a = sys.argv[1:]; mode = a[0]; A = {a[i][2:]: a[i + 1] for i in range(1, len(a) - 1, 2)}
    o = dict(DEF); o.update(parse_opts(A.get("opts", "")))
    if mode == "gt":
        st = A.get("set", "tune")
        heads = A["heads"].split(",") if "heads" in A else (M.HEADS_TUNE if st == "tune" else M.HEADS_TEST)
        run_gt(heads, o, A.get("tag", "_" + st))
    else:
        run_hero(o, A.get("pkl", "/fm/out/featcurve-rubbersheet/hero/hero_lap.pkl"))
