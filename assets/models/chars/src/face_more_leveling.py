# 主角臉部建模新方法 key=leveling：差分深度水準網平差（2026-12-12，Claude）
#   地理對應：水準測量。不量絕對高程，只量「相鄰兩點的高程差」，一段一段傳遞；多條路線環線閉合，
#   閉合差（照片之間對不起來的量）用來抓出畫錯的照片；最後用最小平方法（含變異數分量估計、資料探測）平差出每點高程＝臉的深度。
#
#   人臉怎麼做：
#     1) 平面控制（像先做導線測量）：正面照片 → 每點的 (x, z)。
#     2) 每張斜照片（3/4 左、3/4 右、側面）＝一條水準路線：照片上的橫向讀數 u/s 就像水準尺讀數，
#        同一張照片「整體平移」不知道（每張一個未知常數 o_p，等於只用相鄰點的差），所以只用到「點跟點之間誰比誰前面多少」。
#        側面中線用剪影連續讀數（像加密水準點）。
#     3) 儀器誤差改正（自率定）：每張照片一組 κ（視準軸誤差：x 漏進讀數）、ζ（高度漏進讀數）、λ（尺長／比例誤差），有先驗。
#     4) 已知路線（模型先驗）：中性模型的相鄰點高差當「舊水準成果」，權跟路線長度成反比（σ² ∝ 距離，水準測量的定權法）。
#     5) 基準：gauge 點（眼角、鼻翼、嘴角、鼻下點）對模型做最小約束（平移＋兩個傾斜＝0），跟點深度工具的對齊一樣。
#     6) 平差：加權最小平方；每張照片的變異數分量（Helmert 估計）重新定權；Baarda 資料探測刪粗差。
#     7) 閉合差：每張照片拿掉後用其他照片平差，再把這張的路線「附合」上去 → 附合閉合差（χ²/自由度）；大的就是畫錯的照片。
#   輸出：點深度（含 σ）→ 深度改正量場（3D 徑向基底內插）把模型網格往前／往後推 → 網格。
#
#   用法（DGX face-more 容器）：
#     docker compose run --rm -T fm python -X utf8 /fm/src/face_more_leveling.py gt [--set tune|test|all] [--opts k=v,...]
#     ... face_more_leveling.py bad                 # 故意讓一張照片畫錯，看閉合差抓不抓得到
#     ... face_more_leveling.py hero                # 主角照片 → 點深度＋網格（GLB）
#     ... face_more_leveling.py figs                # 過程圖
import os, sys, json, math, zlib, time
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M          # noqa: E402
F, G = M.F, M.G

OUT = os.path.join(M.FM, "out", "leveling")
LEVV = ("q34L", "q34R", "side")           # 水準路線（有深度資訊的照片）
DEF = dict(sig_edge=10.0, edge_len=30.0, selfcal=1, sk=0.05, sz=0.05, sl=0.06, vce=0, snoop=1, sil=1, sil_px=1.0,
           plan_prior=6.0, closure_drop=1, prior_abs=0.0, recam=1, sym=2.0, post_align=1, cl_sc=0, cl_thr=2.5)


def opts_of(s):
    o = dict(DEF)
    for kv in (s or "").split(","):
        if not kv: continue
        k, v = kv.split("=")
        o[k] = type(DEF.get(k, 1.0))(float(v)) if k in DEF else float(v)
    return o


# ---------------------------------------------------------------------------------------------
# 1. 觀測整理
# ---------------------------------------------------------------------------------------------
def names_of(lab, mp):
    return [n for n, p in lab["points"].items() if p["type"] in ("fixed", "midline") and n in mp["points"]]


def sil_reader(sil):
    vs, us, fl = sil
    ok = np.isfinite(us) & ~fl
    vv, uu = vs[ok].astype(float), us[ok]
    # 平滑後的斜率（du/dv），算 v 雜訊造成的 u 誤差
    k = 7
    us_s = np.convolve(uu, np.ones(k) / k, mode="same")
    sl = np.gradient(us_s, vv)

    def f(v):
        return float(np.interp(v, vv, uu)), float(np.interp(v, vv, sl))
    return f, (vv, uu)


def plan_xz(lab, cams, mp, names, Y, sig_prior=6.0):
    """平面控制：正面（沒有正面就用其他照片的 v）→ 每點 (x, z)，給定目前的 Y。回傳 x, z, sx, sz"""
    x = np.zeros(len(names)); z = np.zeros(len(names)); sx = np.zeros(len(names)); sz = np.zeros(len(names))
    for i, n in enumerate(names):
        Xm = np.array(mp["points"][n]["xyz"], float)
        A, b, w = [], [], []
        P = lab["points"][n]
        srcs = ["front"] if P["obs"].get("front") is not None else [v for v in ("side", "q34R", "q34L") if P["obs"].get(v) is not None]
        for v in srcs:
            o = P["obs"].get(v); c = cams[v]
            for row, val, sg in ((0, o[0], o[2]), (1, o[1], o[3])):
                if sg >= 1000: continue
                if v != "front" and row == 0: continue          # 斜照片的 u 留給水準路線（不重複用）
                r = c["R"][row]
                rhs = (val - c["t"][row]) / c["s"] + r @ F.C0 - r[1] * Y[i]
                A.append([r[0], r[2]]); b.append(rhs); w.append(1.0 / (sg / c["s"]) ** 2)
        # 先驗（模型平面位置，弱）
        A += [[1, 0], [0, 1]]; b += [Xm[0], Xm[2]]; w += [1 / sig_prior ** 2] * 2
        A, b, w = np.array(A), np.array(b), np.array(w)
        N = A.T @ (A * w[:, None]); Q = np.linalg.inv(N)
        sol = Q @ (A.T @ (w * b))
        x[i], z[i] = sol; sx[i], sz[i] = np.sqrt(np.diag(Q))
    return x, z, sx, sz


def edges_of(names, mp, maxlen=60.0):
    """水準網路線：模型點正面 (x,z) 的 Delaunay（太長的不要）＋耳朵連線"""
    from scipy.spatial import Delaunay
    P = np.array([[mp["points"][n]["xyz"][0], mp["points"][n]["xyz"][2]] for n in names])
    tri = Delaunay(P)
    E = set()
    for s in tri.simplices:
        for a, b in ((0, 1), (1, 2), (0, 2)):
            i, j = sorted((s[a], s[b]))
            if np.linalg.norm(P[i] - P[j]) <= maxlen: E.add((i, j))
    idx = {n: k for k, n in enumerate(names)}
    for sd in "RL":
        for a, b in (("tragus_" + sd, "ear_bot_" + sd), ("tragus_" + sd, "eye_out_" + sd), ("ear_bot_" + sd, "mouth_" + sd)):
            if a in idx and b in idx: E.add(tuple(sorted((idx[a], idx[b]))))
    return sorted(E)


def photo_obs(lab, cams, names, sil, opt, drop=()):
    """每張斜照片的「讀數」：w＝(u − t_u)/s（mm），模型 w = a·x + b·Y + c·z + o_p（＋自率定項）。
    回傳 list of dict(view, i, w, sig, a, b, c, kind)"""
    out = []
    sf = sil_reader(sil)[0] if (sil is not None and opt["sil"]) else None
    for v in LEVV:
        c = cams[v]; r = c["R"][0]
        for i, n in enumerate(names):
            if (v, n) in drop: continue
            P = lab["points"][n]; o = P["obs"].get(v)
            if o is None: continue
            if o[2] < 1000:
                u, su, kind = o[0], o[2], "pt"
            elif v == "side" and P["type"] == "midline" and sf is not None:
                u, slope = sf(o[1]); su = math.hypot(opt["sil_px"], slope * o[3]); kind = "sil"
            else:
                continue
            out.append(dict(view=v, i=i, name=n, w=(u - c["t"][0]) / c["s"] + r @ F.C0, sig=su / c["s"], a=r[0], b=r[1], c=r[2], kind=kind))
    return out


# ---------------------------------------------------------------------------------------------
# 2. 平差
# ---------------------------------------------------------------------------------------------
def adjust(case, opt, drop=(), skip_views=(), sil=None, verbose=False, fixed_scale=None):
    lab, cams, mp = case["lab"], case["cams"], case["mp"]
    names = names_of(lab, mp); N = len(names)
    Ym = np.array([mp["points"][n]["xyz"][1] for n in names])
    Xm = np.array([mp["points"][n]["xyz"] for n in names])
    E = edges_of(names, mp)
    gauge = [i for i, n in enumerate(names) if n in F.GAUGE]
    obs_all = [o for o in photo_obs(lab, cams, names, sil, opt, drop) if o["view"] not in skip_views]
    views = sorted({o["view"] for o in obs_all}, key=LEVV.index)
    Y = Ym.copy()
    scale = {v: 1.0 for v in views} if fixed_scale is None else dict(fixed_scale)
    removed = []
    for it in range(4):
        x0, z0, sx, sz = plan_xz(lab, cams, mp, names, Y, opt["plan_prior"])
        xc, zc, yc = x0 - x0.mean(), z0 - z0.mean(), Y - Y.mean()
        # 未知數：Y(N), dx(N), dz(N), 每張照片 o, κ, ζ, λ
        nv = len(views); vi = {v: k for k, v in enumerate(views)}
        iY, idx_, idz = 0, N, 2 * N
        ip = 3 * N; NP = 4 if opt["selfcal"] else 1
        nu = 3 * N + nv * NP
        rows, rhs, sig, grp = [], [], [], []

        def add(coef, val, s, g):
            a = np.zeros(nu)
            for k, cval in coef: a[k] += cval
            rows.append(a); rhs.append(val); sig.append(s); grp.append(g)
        obs = [o for o in obs_all if (o["view"], o["name"]) not in removed]
        for o in obs:
            i = o["i"]; k = ip + vi[o["view"]] * NP
            sc = scale.get(o["view"], 1.0)
            coef = [(iY + i, o["b"]), (idx_ + i, o["a"]), (idz + i, o["c"]), (k, 1.0)]
            if opt["selfcal"]:
                coef += [(k + 1, xc[i]), (k + 2, zc[i]), (k + 3, o["b"] * yc[i])]
            val = o["w"] - o["a"] * x0[i] - o["c"] * z0[i]
            add(coef, val, o["sig"] * sc, o["view"] + ("·剪影" if o["kind"] == "sil" else ""))
        # 平面位置觀測（dx, dz = 0 ± σ）
        for i in range(N):
            add([(idx_ + i, 1.0)], 0.0, max(sx[i], 0.3), "平面")
            add([(idz + i, 1.0)], 0.0, max(sz[i], 0.3), "平面")
        # 舊水準成果（模型相鄰點高差），σ² ∝ 路線長
        for (i, j) in E:
            d = np.linalg.norm(Xm[i, [0, 2]] - Xm[j, [0, 2]])
            add([(iY + j, 1.0), (iY + i, -1.0)], Ym[j] - Ym[i], opt["sig_edge"] * math.sqrt(max(d, 5.0) / opt["edge_len"]) * scale.get("模型", 1.0), "模型")
        # 對稱路線（左右同名點等高）：Y_R − Y_L = 0 ± σ_sym
        if opt["sym"] > 0:
            ix = {n: k for k, n in enumerate(names)}
            for n in names:
                if n.endswith("_R") and n[:-2] + "_L" in ix:
                    add([(iY + ix[n], 1.0), (iY + ix[n[:-2] + "_L"], -1.0)], 0.0, opt["sym"], "對稱")
        if opt["prior_abs"] > 0:
            for i in range(N): add([(iY + i, 1.0)], Ym[i], opt["prior_abs"], "模型絕對")
        # 自率定先驗
        if opt["selfcal"]:
            for v in views:
                k = ip + vi[v] * NP
                add([(k + 1, 1.0)], 0.0, opt["sk"], "先驗"); add([(k + 2, 1.0)], 0.0, opt["sz"], "先驗"); add([(k + 3, 1.0)], 0.0, opt["sl"], "先驗")
        # 基準（最小約束）：gauge 點 Y−Ym 的平均、對 x、對 z 的傾斜＝0
        gx = Xm[gauge, 0] - Xm[gauge, 0].mean(); gz = Xm[gauge, 2] - Xm[gauge, 2].mean()
        for wts in (np.ones(len(gauge)), gx / 30.0, gz / 30.0):
            add([(iY + g, w) for g, w in zip(gauge, wts)], float(np.sum(wts * Ym[gauge])), 0.01, "基準")
        A = np.array(rows); b = np.array(rhs); s = np.array(sig); W = 1 / s ** 2
        Nm = A.T @ (A * W[:, None])
        Q = np.linalg.pinv(Nm)
        xh = Q @ (A.T @ (W * b))
        v_ = A @ xh - b
        # 多餘觀測分量 r_i 與標準化殘差
        Qvv = 1 / W - np.einsum("ij,jk,ik->i", A, Q, A)
        r = np.clip(Qvv * W, 1e-6, 1)
        wst = v_ / np.sqrt(np.clip(Qvv, 1e-12, None))
        Y = xh[:N]
        # 變異數分量（每張照片、模型各一組）
        grp = np.array(grp)
        vc = {}
        for g in set(grp):
            m = grp == g
            if g in ("基準", "先驗", "平面", "模型絕對", "對稱"): continue
            if r[m].sum() < 0.5: continue
            vc[g] = float(np.sum(v_[m] ** 2 * W[m]) / r[m].sum())
        if opt["vce"] and it < 3 and fixed_scale is None:
            for v in views:
                ks = [g for g in vc if g.startswith(v)]
                if ks:
                    tot = sum(vc[g] * max(r[grp == g].sum(), 0) for g in ks) / max(sum(r[grp == g].sum() for g in ks), 1e-6)
                    scale[v] = float(np.clip(scale[v] * math.sqrt(tot), 0.5, 6.0))
            if "模型" in vc: scale["模型"] = float(np.clip(scale.get("模型", 1.0) * math.sqrt(vc["模型"]), 0.5, 3.0))
        # 資料探測（Baarda，α＝0.001 → 3.29）：照片觀測一次刪最大的一個
        if opt["snoop"] and it < 3:
            ph = np.array([g not in ("基準", "先驗", "平面", "模型", "模型絕對", "對稱") for g in grp])
            k = np.where(ph)[0]
            if len(k):
                j = k[np.argmax(np.abs(wst[k]))]
                if abs(wst[j]) > 3.29:
                    oo = obs[j]; removed.append((oo["view"], oo["name"]))
    sY = np.sqrt(np.clip(np.diag(Q)[:N], 0, None))
    X = np.stack([x0 + xh[idx_:idx_ + N], Y, z0 + xh[idz:idz + N]], 1)
    sc = {v: dict(o=float(xh[ip + vi[v] * NP]), **({} if not opt["selfcal"] else dict(kappa=float(xh[ip + vi[v] * NP + 1]), zeta=float(xh[ip + vi[v] * NP + 2]), lam=float(xh[ip + vi[v] * NP + 3])))) for v in views}
    res = dict(names=names, X=X, sY=sY, Ym=Ym, E=E, scale=scale, vc=vc, removed=removed, selfcal=sc, views=views,
               resid=[dict(view=o["view"], name=o["name"], kind=o["kind"], v=float(v_[k]), w=float(wst[k])) for k, o in enumerate(obs)],
               nobs=len(obs))
    return res


def closures(case, opt, sil, full):
    """附合閉合差：每張照片拿掉 → 其他照片平差 → 把這張的讀數附合上去（只解它自己的常數 o＋自率定），
    閉合差＝這張路線上相鄰點高差 − 網的高差。回傳 {view: dict(chi2dof, rms_mm, legs=[(i,j,f)])}"""
    out = {}
    names = full["names"]; N = len(names)
    for v in full["views"]:
        sub = adjust(case, opt, skip_views=(v,), sil=sil)
        Yn = sub["X"][:, 1]; Xn = sub["X"]
        obs = [o for o in photo_obs(case["lab"], case["cams"], names, sil, opt) if o["view"] == v]
        if len(obs) < 3: continue
        # 只用這張的觀測、Y 固定在 Yn（網的值），解 o（＋κ ζ λ）
        A, b, s = [], [], []
        xc = Xn[:, 0] - Xn[:, 0].mean(); zc = Xn[:, 2] - Xn[:, 2].mean(); yc = Yn - Yn.mean()
        for o in obs:
            i = o["i"]
            A.append([1.0, xc[i], zc[i], o["b"] * yc[i]] if opt["cl_sc"] else [1.0])
            b.append(o["w"] - o["a"] * Xn[i, 0] - o["c"] * Xn[i, 2] - o["b"] * Yn[i]); s.append(o["sig"])
        A, b, s = np.array(A), np.array(b), np.array(s)
        npar = A.shape[1]
        # 自率定參數加先驗（讓少點的照片也解得出來）
        if opt["cl_sc"]:
            A = np.vstack([A, np.diag([0, 1, 1, 1])[1:]]); b = np.r_[b, 0, 0, 0]; s = np.r_[s, opt["sk"], opt["sz"], opt["sl"]]
        W = 1 / s ** 2
        p = np.linalg.lstsq(A * np.sqrt(W)[:, None], b * np.sqrt(W), rcond=None)[0]
        res = (b - A @ p)[:len(obs)]
        # 換成深度（mm）：讀數殘差 / b
        fy = np.array([res[k] / obs[k]["b"] for k in range(len(obs))])
        # 期望誤差：觀測 σ ＋ 網的 σ
        sy = np.array([math.hypot(obs[k]["sig"] / abs(obs[k]["b"]), sub["sY"][obs[k]["i"]]) for k in range(len(obs))])
        chi2 = float(np.sum((fy / sy) ** 2)); dof = max(len(obs) - 1, 1)
        # 路線（依 z 排序的相鄰點）上的閉合差
        order = sorted(range(len(obs)), key=lambda k: -Xn[obs[k]["i"], 2])
        legs = [(obs[order[k]]["name"], obs[order[k + 1]]["name"], float(fy[order[k + 1]] - fy[order[k]])) for k in range(len(order) - 1)]
        out[v] = dict(chi2dof=chi2 / dof, rms_mm=float(np.sqrt(np.mean(fy ** 2))), n=len(obs), legs=legs,
                      pts={obs[k]["name"]: float(fy[k]) for k in range(len(obs))})
    return out


def reorient(case, res, sil=None):
    """儀器重新定向：用平差後的點位重解每張照片的相機（像水準儀整置後再讀一次）；側面中線用剪影讀數"""
    Xmap = {n: res["X"][i] for i, n in enumerate(res["names"])}
    obs = [o for o in F.load_obs(case["lab"], types=("fixed", "midline")) if o[1] in Xmap]
    if sil is not None:
        sf = sil_reader(sil)[0]
        o2 = []
        for o in obs:
            if o[0] == "side" and o[4] >= 1000 and case["lab"]["points"][o[1]]["type"] == "midline":
                u, sl = sf(o[3]); o = (o[0], o[1], u, o[3], math.hypot(1.0, sl * o[5]), o[5])
            o2.append(o)
        obs = o2
    return F.solve_cameras(obs, Xmap, list(F.VIEWS), cams0=case["cams"])


def solve(case, opt, sil):
    """完整流程：（平差 → 重新定向）× recam 次 → 閉合差檢查 → 閉合差太大的照片剔除壞點 → 再平差"""
    full = adjust(case, opt, sil=sil)
    for _ in range(int(opt["recam"])):
        case = dict(case, cams=reorient(case, full, sil))
        full = adjust(case, opt, sil=sil)
    cl = closures(case, opt, sil, full) if opt.get("closure_drop", 1) else {}
    vmax = max(cl, key=lambda v: cl[v]["chi2dof"]) if cl else None          # 閉合差最大的那張，超過門檻才算壞（一次只抓一張）
    bad = [vmax] if vmax and cl[vmax]["chi2dof"] > opt["cl_thr"] else []
    final = full
    if bad:
        # 壞照片：路線上閉合差 > 3σ 的點拿掉；整張很糟（χ²/df > 9）就整張降權 ×3
        drop = []
        for v in bad:
            for n, f in cl[v]["pts"].items():
                if abs(f) > 3 * max(2.0, cl[v]["rms_mm"] * 0.5): drop.append((v, n))
        final = adjust(case, opt, drop=tuple(drop), sil=sil)
        final["dropped"] = drop
    if opt["post_align"]:
        # 跟評估同一套：gauge 點 3D 相似對齊到模型（只用於報告座標；不改內部）
        gi = [i for i, n in enumerate(final["names"]) if n in F.GAUGE]
        Xg = final["X"][gi]; Mg = np.array([case["mp"]["points"][final["names"][i]]["xyz"] for i in gi])
        s_, R_, t_ = F.umeyama(Xg, Mg, scale=bool(opt["post_align"] > 1))
        final["X"] = G.sim_apply(s_, R_, t_, final["X"])
    final["closure"] = cl; final["bad"] = bad; final["first"] = dict(X=full["X"].tolist()); final["cams"] = case["cams"]
    return final


# ---------------------------------------------------------------------------------------------
# 3. 網格：深度改正量場（3D 徑向基底內插）推模型網格
# ---------------------------------------------------------------------------------------------
def side_profile_points(case, res, sil, zr=(-70, 30), step=3.0):
    """側面剪影 → 中線加密點（x=0）：用平差後的側面儀器參數把讀數換成 Y"""
    if sil is None or "side" not in res["views"]: return np.zeros((0, 3))
    c = case["cams"]["side"]; r0, r1 = c["R"][0], c["R"][1]
    f, (vv, uu) = sil_reader(sil)
    sc = res["selfcal"]["side"]; X = res["X"]
    xbar, zbar, ybar = X[:, 0].mean(), X[:, 2].mean(), X[:, 1].mean()
    zp = case["dm"].zp
    out = []
    for z in np.arange(zp + zr[0], zp + zr[1], step):
        Y = case["dm"].profile_y(z)
        if not np.isfinite(Y) or Y < -100: continue
        for _ in range(3):
            # 由 z 找 v（v 列幾乎只看 z）
            v = c["s"] * (r1 @ (np.array([0, Y, z]) - F.C0)) + c["t"][1]
            if v < vv[0] or v > vv[-1]: break
            u, _s = f(v)
            w = (u - c["t"][0]) / c["s"] + r0 @ F.C0
            k = sc.get("kappa", 0); zt = sc.get("zeta", 0); lam = sc.get("lam", 0)
            # w = a x + b(1+λ)Y + c z + o + κ(x−x̄) + ζ(z−z̄) − bλȳ
            Y = (w - r0[0] * 0 - r0[2] * z - sc["o"] - k * (0 - xbar) - zt * (z - zbar) + r0[1] * lam * ybar) / (r0[1] * (1 + lam))
        else:
            out.append([0.0, Y, z])
    return np.array(out)


def deform_mesh(V, T, case, res, prof=None, sig=None):
    """模型網格 V（模型座標）→ 依點的 ΔY 推。錨點：模型點位置（ΔY＝平差 Y − 模型 Y）、中線剪影加密點、
    遠處零錨點（後腦、頭頂、脖子）。3D 多調和（r）RBF，平滑量看點的 σ。"""
    from scipy.interpolate import RBFInterpolator
    mp = case["mp"]; names = res["names"]
    P, D, S = [], [], []
    for i, n in enumerate(names):
        P.append(mp["points"][n]["xyz"]); D.append(res["X"][i, 1] - res["Ym"][i]); S.append(res["sY"][i])
    if prof is not None and len(prof):
        dm = case["dm"]
        for x, y, z in prof:
            ym = dm.profile_y(z)
            P.append([0.0, ym, z]); D.append(y - ym); S.append(1.0)
    P, D, S = np.array(P, float), np.array(D, float), np.array(S, float)
    # 零錨點：離臉遠的網格點（Y 在耳屏後 25 mm 以後，或比瞳孔高 70 mm 以上，或低於下巴 40 mm）
    zp = case["dm"].zp
    ytr = np.mean([mp["points"][n]["xyz"][1] for n in ("tragus_R", "tragus_L") if n in mp["points"]])
    far = (V[:, 1] < ytr - 25) | (V[:, 2] > zp + 75) | (V[:, 2] < zp - 150)
    rng = np.random.default_rng(0)
    fz = np.flatnonzero(far)
    fz = rng.choice(fz, min(400, len(fz)), replace=False)
    P2 = np.vstack([P, V[fz]]); D2 = np.r_[D, np.zeros(len(fz))]
    sm = np.r_[(np.clip(S, 0.5, 6.0) / 3.0) ** 2, np.full(len(fz), 0.05)]
    rbf = RBFInterpolator(P2, D2, kernel="linear", smoothing=sm, degree=0)
    dY = np.zeros(len(V))
    near = ~far
    dY[near] = rbf(V[near])
    # 邊界淡出（避免接縫）
    Vn = V.copy(); Vn[:, 1] += dY
    return Vn, dY


# ---------------------------------------------------------------------------------------------
# 4. 標準答案驗證
# ---------------------------------------------------------------------------------------------
def gt_inputs(h, rep=0, scen="base", corrupt=None):
    C = M.ctx()
    opts = dict(avg2="1")
    rng = np.random.default_rng(zlib.crc32(("%s|%s|%d" % (h, scen, rep)).encode()))
    lab, cams_true, Tt = G.make_labels(h, C["truth"], scen, rng, opts, C["pat"], C["L0"])
    if corrupt:
        lab = corrupt_labels(lab, cams_true, Tt, h, **corrupt)
    cams = F.audit_cams(lab, C["mp"])
    gn = [n for n in F.GAUGE if n in Tt and n in C["mp"]["points"]]
    sim = F.umeyama(np.array([Tt[n] for n in gn]), np.array([C["mp"]["points"][n]["xyz"] for n in gn]))
    sil = G.silhouette_from_render(h, G.SCEN[scen]["img"]["side"])
    return dict(h=h, lab=lab, cams=cams, cams_true=cams_true, Tt=Tt, sim=sim, mp=C["mp"], dm=C["dm"], sil=sil)


CORRUPT = dict(prn=1.0, sto=1.0, mouth_R=-1.0, mouth_L=-1.0)


def corrupt_labels(lab, cams_true, Tt, h, view="q34R", dy=6.0, pts=CORRUPT):
    """模擬 AI 照片畫錯：在某一張照片裡，鼻尖、口裂中點往前 dy、兩邊嘴角往後 dy（臉的立體感畫得比較誇張；只有這張照片這樣畫）。
    整片點一起往前推的錯誤＝相機平移，任何方法都分不出來，所以測「形狀」的錯。"""
    import copy
    lab = copy.deepcopy(lab)
    c = cams_true[view]
    for n, sg in pts.items():
        P = lab["points"].get(n)
        if P is None or P["obs"].get(view) is None or n not in Tt: continue
        X = np.array(Tt[n], float)
        q0 = G.proj(c, X)[0]; q1 = G.proj(c, X + np.array([0, sg * dy, 0]))[0]
        o = P["obs"][view]; o[0] += float(q1[0] - q0[0]); o[1] += float(q1[1] - q0[1])
    return lab


def point_errors(case, res):
    s_, R_, t_ = case["sim"]
    rows = {}
    for i, n in enumerate(res["names"]):
        if n not in case["Tt"]: continue
        Xa = G.sim_apply(s_, R_, t_, np.array(case["Tt"][n]))[0]
        Xm = np.array(case["mp"]["points"][n]["xyz"])
        rows[n] = dict(type=case["lab"]["points"][n]["type"], ey=float(res["X"][i, 1] - Xa[1]), em=float(Xm[1] - Xa[1]), sy=float(res["sY"][i]))
    return rows


def pd_tool(case):
    """點深度工具（F.ba，h03 設定）同一組輸入，當對照"""
    F._SIL["side"] = case["sil"]
    F.PERSP_F = None
    full = F.ba(case["lab"], case["mp"], list(F.VIEWS), case["cams"], dict(dm=case["dm"]))
    s_, R_, t_ = case["sim"]; rows = {}
    for i, n in enumerate(full["names"]):
        if n not in case["Tt"]: continue
        Xa = G.sim_apply(s_, R_, t_, np.array(case["Tt"][n]))[0]
        rows[n] = dict(type=case["lab"]["points"][n]["type"], ey=float(full["X"][i][1] - Xa[1]))
    return rows


def summ(rowsets, key="ey"):
    fx = [abs(r[key]) for rs in rowsets for r in rs.values() if r["type"] == "fixed"]
    md = [r[key] for rs in rowsets for r in rs.values() if r["type"] == "midline"]
    q = lambda a, p: float(np.quantile(a, p)) if len(a) else float("nan")
    return dict(fixed_med=q(fx, .5), fixed_p90=q(fx, .9), mid_rms=float(np.sqrt(np.mean(np.square(md)))) if md else float("nan"),
                mid_p90=q(np.abs(md), .9))


def cover(rowsets):
    c = [abs(r["ey"]) <= 2 * max(r["sy"], 1e-6) for rs in rowsets for r in rs.values()]
    w = [abs(r["ey"]) < abs(r["em"]) for rs in rowsets for r in rs.values()]
    return float(np.mean(c)), float(np.mean(w))


def cmd_gt(a):
    st = a.get("set", "tune"); reps = int(a.get("reps", "2"))
    heads = (M.HEADS_TUNE if st == "tune" else M.HEADS_TEST if st == "test" else M.HEADS_TUNE + M.HEADS_TEST)
    if "heads" in a: heads = a["heads"].split(",")
    opt = opts_of(a.get("opts", "")); tag = a.get("tag", "run")
    mesh = a.get("mesh", "1") == "1"; pdcmp = a.get("pd", "1") == "1"
    t0 = time.time()
    L, P, MR, rec = [], [], [], []
    Vm, Tm = M.model_mesh()
    for h in heads:
        for rep in range(reps):
            case = gt_inputs(h, rep)
            res = solve(case, opt, case["sil"])
            pe = point_errors(case, res); L.append(pe)
            if pdcmp: P.append(pd_tool(case))
            r = dict(h=h, rep=rep, bad=res["bad"], scale=res["scale"], removed=res["removed"],
                     closure={v: round(c["chi2dof"], 2) for v, c in res["closure"].items()})
            if mesh and rep == 0:
                prof = side_profile_points(case, res, case["sil"])
                Vr, _ = deform_mesh(Vm, Tm, case, res, prof)
                mc = dict(h=h, imgs={}, cams=case["cams"], lab=case["lab"], sim=case["sim"], mp=case["mp"], dm=case["dm"])
                ev = M.evaluate(Vr, Tm, mc, "leveling"); MR.append(ev)
                r["mesh"] = {k: ev[k] for k in ("fixed_med", "fixed_p90", "mid_rms", "surf_med", "surf_p90", "surf_rms")}
            rec.append(r)
            print(h, rep, "壞照片", res["bad"], "閉合 χ²/df", r["closure"], "刪", res["removed"], "%.0fs" % (time.time() - t0), flush=True)
    S = summ(L); Sm = summ(L, "em"); cv, win = cover(L)
    lines = ["差分深度水準網平差（leveling）標準答案驗證　組=%s 頭=%d 次=%d 選項=%s" % (st, len(heads), reps, json.dumps(opt, ensure_ascii=False)),
             "點（|ΔY|，mm）　　　　固定點 中位數 %.2f／P90 %.2f　中線 RMS %.2f（P90 %.2f）　2σ涵蓋 %.2f　贏模型 %.2f" % (S["fixed_med"], S["fixed_p90"], S["mid_rms"], S["mid_p90"], cv, win),
             "中性模型（不量）　　　固定點 中位數 %.2f／P90 %.2f　中線 RMS %.2f" % (Sm["fixed_med"], Sm["fixed_p90"], Sm["mid_rms"])]
    if P:
        Sp = summ(P)
        lines.append("點深度工具（同輸入）　固定點 中位數 %.2f／P90 %.2f　中線 RMS %.2f（P90 %.2f）" % (Sp["fixed_med"], Sp["fixed_p90"], Sp["mid_rms"], Sp["mid_p90"]))
    if MR:
        lines.append("網格：" + M.fmt_row("leveling", M.summarize(MR)))
    # 每點
    per = {}
    for rs in L:
        for n, r in rs.items(): per.setdefault(n, []).append(r["ey"])
    lines.append("每點 ΔY RMS（平均，mm）：" + "　".join("%s %.2f(%+.1f)" % (n, math.sqrt(np.mean(np.square(v))), np.mean(v)) for n, v in per.items()))
    lines.append("用時 %.0f s" % (time.time() - t0))
    txt = "\n".join(lines); print(txt)
    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "gt_%s_%s.txt" % (tag, st)), "w", encoding="utf-8").write(txt + "\n")
    M.jsave(dict(summary=S, model=Sm, pd=summ(P) if P else None, mesh=M.summarize(MR) if MR else None, rec=rec, per=per,
                 pts=L, pdpts=P), os.path.join(OUT, "gt_%s_%s.json" % (tag, st)))


def cmd_bad(a):
    """畫錯照片測試：每顆頭 × 每張斜照片 各做一次（下半臉深度 +dy），看閉合差抓不抓得到、平差後誤差"""
    st = a.get("set", "test"); dy = float(a.get("dy", "6"))
    heads = M.HEADS_TUNE if st == "tune" else M.HEADS_TEST if st == "test" else M.HEADS_TUNE + M.HEADS_TEST
    opt = opts_of(a.get("opts", ""))
    out = []; Lc, Ln, Lo, Lp = [], [], [], []
    vlist = a.get("views", ",".join(LEVV)).split(",")
    for h in heads:
        clean = gt_inputs(h, 0)
        rc = solve(clean, opt, clean["sil"])
        Lc.append(point_errors(clean, rc))
        for v in vlist:
            case = gt_inputs(h, 0, corrupt=dict(view=v, dy=dy))
            r0 = adjust(case, opt, sil=case["sil"])
            Ln.append(point_errors(case, r0))
            res = solve(case, opt, case["sil"])
            Lo.append(point_errors(case, res))
            Lp.append(pd_tool(case))
            out.append(dict(h=h, view=v, flagged=res["bad"], hit=v in res["bad"], closure={k: round(c["chi2dof"], 2) for k, c in res["closure"].items()},
                            clean_closure={k: round(c["chi2dof"], 2) for k, c in rc["closure"].items()}, dropped=res.get("dropped", [])))
            print(h, v, "標出", res["bad"], "閉合", out[-1]["closure"], flush=True)
    hit = np.mean([o["hit"] for o in out]); fa = np.mean([len([b for b in o["flagged"] if b != o["view"]]) > 0 for o in out])
    fa_clean = np.mean([max(o["clean_closure"].values()) > opt["cl_thr"] for o in out[::len(vlist)]])
    S = {k: summ(v) for k, v in (("乾淨照片", Lc), ("畫錯·不檢查", Ln), ("畫錯·閉合差檢查", Lo), ("畫錯·點深度工具", Lp))}
    lines = ["畫錯照片測試（一張斜照片：鼻尖、口裂往前 %.0f mm，兩嘴角往後同量）組=%s" % (dy, st),
             "抓到率 %.2f　誤抓別張 %.2f　乾淨照片誤報 %.2f" % (hit, fa, fa_clean)]
    for k, s in S.items():
        lines.append("%-12s 固定點 中位數 %.2f／P90 %.2f　中線 RMS %.2f" % (k, s["fixed_med"], s["fixed_p90"], s["mid_rms"]))
    txt = "\n".join(lines); print(txt)
    open(os.path.join(OUT, "bad_%s_dy%g.txt" % (st, dy)), "w", encoding="utf-8").write(txt + "\n")
    M.jsave(dict(rows=out, summary=S), os.path.join(OUT, "bad_%s_dy%g.json" % (st, dy)))


# ---------------------------------------------------------------------------------------------
# 5. 主角
# ---------------------------------------------------------------------------------------------
def cmd_hero(a):
    opt = opts_of(a.get("opts", ""))
    hc = M.hero_case()
    F.PH = M.HERO
    sil = F.side_silhouette()
    case = dict(lab=hc["lab"], cams=hc["cams"], mp=hc["mp"], dm=hc["dm"])
    # labels.json 的點：只用 fixed／midline（工具格式一樣）
    res = solve(case, opt, sil)
    prof = side_profile_points(case, res, sil)
    V, T = M.hero_head_mesh()
    Vn, dY = deform_mesh(V, T, case, res, prof)
    os.makedirs(OUT, exist_ok=True)
    M.save_mesh(os.path.join(OUT, "hero_mesh.npz"), Vn, T)
    lines = ["主角照片：差分深度水準網平差", "壞照片（附合閉合差最大且 χ²/df > %.1f）：%s" % (opt["cl_thr"], res["bad"]),
             "閉合差：" + "　".join("%s χ²/df %.2f RMS %.2f mm（%d 點）" % (v, c["chi2dof"], c["rms_mm"], c["n"]) for v, c in res["closure"].items()),
             "變異數分量（σ 倍率）：" + "　".join("%s ×%.2f" % (k, v) for k, v in res["scale"].items()),
             "自率定：" + "　".join("%s κ %+.3f ζ %+.3f λ %+.3f" % (v, s.get("kappa", 0), s.get("zeta", 0), s.get("lam", 0)) for v, s in res["selfcal"].items()),
             "資料探測刪除：%s　閉合差剔除：%s" % (res["removed"], res.get("dropped", [])),
             "每點（平差 Y − 模型 Y，σ）："]
    for i, n in enumerate(res["names"]):
        lines.append("  %-11s ΔY %+6.2f ± %.2f" % (n, res["X"][i, 1] - res["Ym"][i], res["sY"][i]))
    lines.append("網格位移：|ΔY| 中位數 %.2f、最大 %.2f mm（%d 頂點有動 >0.2 mm）；中線加密點 %d 個" % (
        np.median(np.abs(dY[np.abs(dY) > 0.2])) if (np.abs(dY) > 0.2).any() else 0, np.abs(dY).max(), int((np.abs(dY) > 0.2).sum()), len(prof)))
    txt = "\n".join(lines); print(txt)
    open(os.path.join(OUT, "hero.txt"), "w", encoding="utf-8").write(txt + "\n")
    M.jsave(dict(names=res["names"], X=res["X"], sY=res["sY"], Ym=res["Ym"], closure=res["closure"], scale=res["scale"],
                 selfcal=res["selfcal"], prof=prof, removed=res["removed"], E=res["E"]), os.path.join(OUT, "hero.json"))
    write_hero_glb(V, Vn)


def write_hero_glb(Vhead, Vnew):
    """01-hero.glb 的身體網格位置改成推過的（只改 POSITION／NORMAL 數值，其他不動）→ out/leveling/01-hero_leveling.glb"""
    import struct
    src = os.path.join(M.HERO, "01-hero.glb")
    b = bytearray(open(src, "rb").read())
    off = 12; js = None; jo = bo = None
    while off < len(b):
        ln, ty = struct.unpack_from("<II", b, off)
        if ty == 0x4E4F534A: js = json.loads(bytes(b[off + 8: off + 8 + ln])); jo = off
        elif ty == 0x004E4942: bo = off + 8
        off += 8 + ln
    # 位移查表：頭頸頂點（模型 mm）→ 新位置；用位置雜湊對應（同位置的接縫頂點一起動）
    key = lambda P: [tuple(np.round(p, 2)) for p in P]
    mp_ = {k: v for k, v in zip(key(Vhead), Vnew)}
    changed = 0
    body_mesh = {nd["mesh"] for nd in js["nodes"] if "mesh" in nd and nd.get("name", "").lower().endswith("body")}
    for mi, me in enumerate(js["meshes"]):
        if mi not in body_mesh: continue
        for pr in me["primitives"]:
            a = js["accessors"][pr["attributes"]["POSITION"]]; bv = js["bufferViews"][a["bufferView"]]
            o = bo + bv.get("byteOffset", 0) + a.get("byteOffset", 0); n = a["count"]
            assert bv.get("byteStride", 12) == 12
            P = np.frombuffer(bytes(b[o:o + 12 * n]), np.float32).reshape(n, 3).astype(float)
            Pm = M.gl_to_model(P)
            Pn = Pm.copy()
            for k, kk in enumerate(key(Pm)):
                if kk in mp_: Pn[k] = mp_[kk]
            d = np.abs(Pn - Pm).max(1) > 1e-4; changed += int(d.sum())
            # 回 glTF：model (x, y, z)/1000 → gl (x, z, −y)
            G_ = np.stack([Pn[:, 0], Pn[:, 2], -Pn[:, 1]], 1) / 1000.0
            b[o:o + 12 * n] = G_.astype(np.float32).tobytes()
            # 法線：用新位置（依位置焊接）重算，只換有動到的頂點
            if "NORMAL" in pr["attributes"] and "indices" in pr:
                an = js["accessors"][pr["attributes"]["NORMAL"]]; bn = js["bufferViews"][an["bufferView"]]
                on = bo + bn.get("byteOffset", 0) + an.get("byteOffset", 0)
                ai = js["accessors"][pr["indices"]]; bi = js["bufferViews"][ai["bufferView"]]
                ct = {5125: np.uint32, 5123: np.uint16}[ai["componentType"]]
                oi = bo + bi.get("byteOffset", 0) + ai.get("byteOffset", 0)
                T = np.frombuffer(bytes(b[oi:oi + ai["count"] * np.dtype(ct).itemsize]), ct).reshape(-1, 3).astype(int)
                kk = key(np.round(G_ * 1000, 3)); uid = {}
                wid = np.array([uid.setdefault(k_, len(uid)) for k_ in kk])
                Nw = np.zeros((len(uid), 3))
                fn = np.cross(G_[T[:, 1]] - G_[T[:, 0]], G_[T[:, 2]] - G_[T[:, 0]])
                for c_ in range(3): np.add.at(Nw, wid[T[:, c_]], fn)
                Nw /= np.maximum(np.linalg.norm(Nw, axis=1, keepdims=True), 1e-12)
                Nold = np.frombuffer(bytes(b[on:on + 12 * n]), np.float32).reshape(n, 3).copy()
                # 只在有動的區域（含鄰近 3 mm）換成新法線，旋轉量＝新舊焊接法線差（保留原本的接縫／硬邊）
                Nold0 = np.zeros((len(uid), 3))
                fo = np.cross(M.gl_to_model(P)[T[:, 1]] - M.gl_to_model(P)[T[:, 0]], M.gl_to_model(P)[T[:, 2]] - M.gl_to_model(P)[T[:, 0]])
                fo = np.stack([fo[:, 0], fo[:, 2], -fo[:, 1]], 1)
                for c_ in range(3): np.add.at(Nold0, wid[T[:, c_]], fo)
                Nold0 /= np.maximum(np.linalg.norm(Nold0, axis=1, keepdims=True), 1e-12)
                Nn = Nold.astype(float) + (Nw[wid] - Nold0[wid])
                Nn /= np.maximum(np.linalg.norm(Nn, axis=1, keepdims=True), 1e-12)
                upd = np.linalg.norm(Nw[wid] - Nold0[wid], axis=1) > 1e-4
                Nout = np.where(upd[:, None], Nn, Nold)
                b[on:on + 12 * n] = Nout.astype(np.float32).tobytes()
            # 外框
            a["min"] = G_.min(0).tolist(); a["max"] = G_.max(0).tolist()
    # JSON 塊（min/max 改了）：長度可能變 → 重組檔案
    jb = json.dumps(js, separators=(",", ":")).encode()
    jb += b" " * ((4 - len(jb) % 4) % 4)
    ln0, _ = struct.unpack_from("<II", b, jo)
    rest = bytes(b[jo + 8 + ln0:])
    body = struct.pack("<II", len(jb), 0x4E4F534A) + jb + rest
    outb = b"glTF" + struct.pack("<II", 2, 12 + len(body)) + body
    p = os.path.join(OUT, "01-hero_leveling.glb")
    open(p, "wb").write(outb)
    print("存", p, "改動頂點", changed)


# ---------------------------------------------------------------------------------------------
# 6. 過程圖
# ---------------------------------------------------------------------------------------------
def _font(n):
    from PIL import ImageFont
    for f in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
              r"C:\Windows\Fonts\msjhbd.ttc"):
        if os.path.exists(f): return ImageFont.truetype(f, n)
    return ImageFont.load_default()


def _dcol(d, lim=6.0):
    t = float(np.clip(d / lim, -1, 1))
    return (int(255 * min(1, 1 + t)), int(255 * (1 - abs(t)) * 0.9 + 20), int(255 * min(1, 1 - t))) if True else None


def cmd_figs(a):
    from PIL import Image, ImageDraw
    H = json.load(open(os.path.join(OUT, "hero.json"), encoding="utf-8"))
    hc = M.hero_case(); lab = hc["lab"]; cams = hc["cams"]
    names = H["names"]; X = np.array(H["X"]); Ym = np.array(H["Ym"]); sY = np.array(H["sY"])
    dY = X[:, 1] - Ym
    S = 500; W = Image.new("RGB", (1500, 1130), (246, 245, 241)); d = ImageDraw.Draw(W)
    f30, f22, f18, f15 = _font(30), _font(21), _font(17), _font(14)
    d.text((16, 10), "差分深度水準網平差：每張斜照片當一條水準路線，只量相鄰點「誰比誰前面多少」，再用閉合差抓錯、最小二乘平差出深度", fill=(20, 20, 20), font=f22)

    def crop(view, box):
        im = Image.fromarray(hc["imgs"][view].astype(np.uint8))
        x0, y0, x1, y1 = box
        return im.crop(box).resize((S, S)), (lambda u, v: ((u - x0) * S / (x1 - x0), (v - y0) * S / (y1 - y0)))
    top = 44
    # (1) 正面：水準網（路線＝相鄰點連線），點顏色＝平差後比模型前（紅）／後（藍）
    im, tf = crop("front", (304, 330, 1104, 1130)); W.paste(im, (0, top))
    pos = {}
    for i, n in enumerate(names):
        o = lab["points"][n]["obs"].get("front")
        if o is not None: pos[i] = tf(o[0], o[1])
        else:
            q = F.project(cams["front"], X[i])[0]; pos[i] = tf(q[0], q[1])
    for (i, j) in H["E"]:
        a_, b_ = pos[i], pos[j]
        d.line([(a_[0], a_[1] + top), (b_[0], b_[1] + top)], fill=(255, 230, 90), width=2)
    for i, p in pos.items():
        c = _dcol(dY[i]); r = 7
        d.ellipse([p[0] - r, p[1] + top - r, p[0] + r, p[1] + top + r], fill=c, outline=(0, 0, 0))
    d.rectangle([0, top, S, top + 34], fill=(0, 0, 0)); d.text((8, top + 5), "① 正面：平面位置＋水準網路線（黃線）", fill=(255, 255, 255), font=f18)
    d.text((8, top + S - 50), "點色＝平差後比模型：紅＝前、藍＝後（±6 mm）", fill=(255, 255, 255), font=f15, stroke_width=2, stroke_fill=(0, 0, 0))
    # (2) 側面：水準尺讀數（每點橫向讀數 u → 相鄰點讀數差＝高程差），剪影＝連續路線
    im, tf = crop("side", (700, 330, 1500, 1130)); W.paste(im, (S, top))
    F.PH = M.HERO; vs, us, fl = F.side_silhouette()
    pts = [tf(u, v) for u, v in zip(us, vs) if np.isfinite(u)]
    d.line([(S + p[0], top + p[1]) for p in pts], fill=(0, 200, 255), width=2)
    rx = S + 40
    d.line([(rx, top + 40), (rx, top + S - 10)], fill=(255, 255, 255), width=3)
    sf = sil_reader((vs, us, fl))[0]
    rows = []
    for i, n in enumerate(names):
        o = lab["points"][n]["obs"].get("side")
        if o is None: continue
        u = o[0] if o[2] < 1000 else sf(o[1])[0]
        p = tf(u, o[1]); rows.append((p[1], p[0], n))
    for (py, px, n) in sorted(rows):
        d.line([(rx, top + py), (S + px, top + py)], fill=(255, 210, 60), width=1)
        d.ellipse([S + px - 4, top + py - 4, S + px + 4, top + py + 4], fill=(255, 80, 40))
    for k in range(len(rows) - 1):
        pass
    d.rectangle([S, top, 2 * S, top + 34], fill=(0, 0, 0)); d.text((S + 8, top + 5), "② 側面＝一條水準路線：橫線長＝尺讀數", fill=(255, 255, 255), font=f18)
    d.text((S + 8, top + S - 50), "藍線＝剪影（連續讀數，中線加密點）", fill=(255, 255, 255), font=f15, stroke_width=2, stroke_fill=(0, 0, 0))
    # (3) 3/4 右：同樣讀數；平移未知 → 只用相鄰點的差
    im, tf = crop("q34R", (500, 330, 1300, 1130)); W.paste(im, (2 * S, top))
    rows = []
    for i, n in enumerate(names):
        o = lab["points"][n]["obs"].get("q34R")
        if o is None or o[2] >= 1000: continue
        p = tf(o[0], o[1]); rows.append((p[1], p[0], n))
    rx = 2 * S + 30
    d.line([(rx, top + 40), (rx, top + S - 10)], fill=(255, 255, 255), width=3)
    for (py, px, n) in sorted(rows):
        d.line([(rx, top + py), (2 * S + px, top + py)], fill=(255, 210, 60), width=1)
        d.ellipse([2 * S + px - 4, top + py - 4, 2 * S + px + 4, top + py + 4], fill=(255, 80, 40))
    d.rectangle([2 * S, top, 3 * S, top + 34], fill=(0, 0, 0)); d.text((2 * S + 8, top + 5), "③ 3/4 右：第二條路線（整張平移不用）", fill=(255, 255, 255), font=f18)
    d.text((2 * S + 8, top + S - 50), "讀數＝a·x＋b·深度＋c·z＋常數；b＝sin25°", fill=(255, 255, 255), font=f15, stroke_width=2, stroke_fill=(0, 0, 0))
    # 下排
    y0 = top + S + 14; h2 = 1130 - y0 - 10
    # (4) 閉合差：標準答案頭 乾淨 vs 一張畫錯（10 mm）
    bx = 0
    d.rectangle([bx + 6, y0, bx + S - 6, y0 + h2], fill=(255, 255, 255))
    d.text((bx + 16, y0 + 8), "④ 附合閉合差（χ²/自由度）抓畫錯的照片", fill=(20, 20, 20), font=f18)
    try:
        B = json.load(open(os.path.join(OUT, "bad_all_dy10.json"), encoding="utf-8"))["rows"]
        ex = [r for r in B if r["view"] == "q34L" and r["hit"]][:1] or B[:1]
        r = ex[0]
        groups = [("乾淨照片（%s）" % r["h"], r["clean_closure"], None), ("3/4 左畫錯 10 mm", r["closure"], "q34L")]
        HC = H["closure"]; groups.append(("主角照片", {k: v["chi2dof"] for k, v in HC.items()}, None))
        gy = y0 + 50; vmax = 5.0
        for g, (title, cl, badv) in enumerate(groups):
            d.text((bx + 16, gy), title, fill=(40, 40, 40), font=f15)
            for k, v in enumerate(LEVV):
                val = cl.get(v, 0); yy = gy + 22 + k * 24
                L_ = int(min(val, vmax) / vmax * (S - 170))
                col = (220, 60, 50) if (val > 2.5) else (90, 140, 200)
                d.text((bx + 16, yy), {"q34L": "3/4左", "q34R": "3/4右", "side": "側面"}[v], fill=(40, 40, 40), font=f15)
                d.rectangle([bx + 70, yy + 3, bx + 70 + L_, yy + 18], fill=col)
                d.text((bx + 76 + L_, yy), "%.2f" % val, fill=(40, 40, 40), font=f15)
            gy += 22 + 3 * 24 + 16
        xt = bx + 70 + int(2.5 / vmax * (S - 170))
        d.line([(xt, y0 + 50), (xt, gy - 10)], fill=(200, 0, 0), width=1)
        d.text((bx + 16, gy - 4), "紅線＝門檻 2.5：超過且最大的那張判為畫錯，\n刪掉它閉合差 > 3σ 的點再平差", fill=(120, 30, 30), font=f15)
    except Exception as e:
        d.text((bx + 16, y0 + 60), "（沒有 bad 結果：%s）" % e, fill=(120, 0, 0), font=f15)
    # (5) 主角平差結果：每點 ΔY ± σ
    bx = S
    d.rectangle([bx + 6, y0, bx + S - 6, y0 + h2], fill=(255, 255, 255))
    d.text((bx + 16, y0 + 8), "⑤ 平差結果（主角）：每點深度 − 模型，±1σ", fill=(20, 20, 20), font=f18)
    n = len(names); rowh = (h2 - 50) / n; cx = bx + 300; sc = 14.0
    d.line([(cx, y0 + 40), (cx, y0 + h2 - 6)], fill=(150, 150, 150), width=1)
    for i, nm in enumerate(names):
        yy = y0 + 44 + i * rowh
        d.text((bx + 16, yy - 2), nm, fill=(40, 40, 40), font=f15)
        x1 = cx + dY[i] * sc; e1 = cx + (dY[i] - sY[i]) * sc; e2 = cx + (dY[i] + sY[i]) * sc
        d.line([(e1, yy + 8), (e2, yy + 8)], fill=(120, 120, 120), width=2)
        d.ellipse([x1 - 4, yy + 4, x1 + 4, yy + 12], fill=_dcol(dY[i]))
        d.text((bx + 150, yy - 2), "%+.1f" % dY[i], fill=(60, 60, 60), font=f15)
    d.text((cx - 60, y0 + h2 - 24), "← 後　　模型　　前 →", fill=(90, 90, 90), font=f15)
    # (6) 標準答案誤差比較
    bx = 2 * S
    d.rectangle([bx + 6, y0, bx + S - 6, y0 + h2], fill=(255, 255, 255))
    d.text((bx + 16, y0 + 8), "⑥ 標準答案頭驗證（驗收組 4 顆×2 次，mm）", fill=(20, 20, 20), font=f18)
    try:
        T = json.load(open(os.path.join(OUT, "gt_final_test.json"), encoding="utf-8"))
        rowsT = [("中性模型（不量）", T["model"]), ("點深度工具", T["pd"]), ("水準網平差", T["summary"])]
        mets = [("fixed_med", "固定點中位數"), ("fixed_p90", "固定點 P90"), ("mid_rms", "中線 RMS")]
        cols = [(170, 170, 170), (90, 140, 200), (220, 110, 40)]
        gy = y0 + 50; vmax = 4.5; bw = S - 200
        for m, (k, lbl) in enumerate(mets):
            d.text((bx + 16, gy), lbl, fill=(30, 30, 30), font=f15); gy += 22
            for j, (nm, st) in enumerate(rowsT):
                val = st[k]; L_ = int(val / vmax * bw)
                d.text((bx + 24, gy), nm, fill=(60, 60, 60), font=f15)
                d.rectangle([bx + 150, gy + 3, bx + 150 + L_, gy + 17], fill=cols[j])
                d.text((bx + 156 + L_, gy), "%.2f" % val, fill=(40, 40, 40), font=f15)
                gy += 21
            gy += 10
        if T.get("mesh"):
            ms = T["mesh"]
            d.text((bx + 16, gy + 4), "網格（推模型）：正面深度 中位數 %.2f／P90 %.2f\n（中性模型 %.2f／%.2f）；中線剖面 RMS %.2f（模型 %.2f）" % (
                ms["surf_med"], ms["surf_p90"], ms["model_surf_med"], ms["model_surf_p90"], ms["mid_rms"], ms["model_mid_rms"]), fill=(60, 60, 60), font=f15)
    except Exception as e:
        d.text((bx + 16, y0 + 60), "（沒有 gt 結果：%s）" % e, fill=(120, 0, 0), font=f15)
    W.save(os.path.join(OUT, "leveling_proc.jpg"), quality=85)
    print("存 leveling_proc.jpg", W.size)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "gt"
    a = {}
    k = 2
    while k < len(sys.argv):
        if sys.argv[k].startswith("--"):
            a[sys.argv[k][2:]] = sys.argv[k + 1]; k += 2
        else: k += 1
    dict(gt=cmd_gt, bad=cmd_bad, hero=cmd_hero, figs=cmd_figs)[cmd](a)
