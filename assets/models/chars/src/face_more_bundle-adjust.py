# 主角臉部建模新方法 key=bundle-adjust：光束法平差＋自率定＋控制點＋穩健權重（2026-12-12，Claude）
#   地理對應：航測的多光束光束法平差（bundle block adjustment）。
#     - 所有「相機」（4 張照片）的外方位（姿態 3、位置 2、比例 1）＋內方位自率定（焦距→透視強度 κ、像素長寬比 α、徑向畸變 k1）
#       ＋所有連接點（眼角、鼻翼、嘴角、中線點…）的 3D 座標，一起用最小平方平差。
#     - 控制點（GCP）：已知比例的距離（瞳距／內眼角距等）＝「已知邊長」控制；穩定點對模型＝平面高程控制（弱）。
#     - 穩健權重：AI 照片每張重畫，某張照片某個點可能整個畫錯 → IRLS（Huber 或 Cauchy）把大殘差的觀測降權（像航測的粗差偵測／資料探測），
#       再加每張照片的變異數分量估計（VCE，Helmert 型）→ 整張畫得比較亂的照片自動降權。
#     - 精度：輸出每點的協變異數（精度橢球），σY 拿來看 2σ 涵蓋率。
#   跟點深度工具（F.ba）的差別：F.ba＝弱透視（縮放正交）、固定 Huber 2、沒有內方位、沒有控制距離、沒有 VCE。
#
#   用法（DGX face-more 容器）：
#     docker compose run --rm -T fm python -X utf8 /fm/src/face_more_bundle-adjust.py gt [--set tune|test] [--scen base,persp,...] [--reps 2]
#     ... gt 的情境另外有：bad（一張 3/4 照片下半臉 8 點深度 +6 mm）、gross（每組隨機 3 個觀測畫錯 25～40 px）
#     ... face_more_bundle-adjust.py hero           # 主角照片 → 點＋網格（GLB）
import os, sys, json, math, zlib, time, copy
import numpy as np
from scipy.optimize import least_squares

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M          # noqa: E402
import face_more_leveling as LV   # noqa: E402  （只用唯讀函式：gt_inputs、corrupt_labels、point_errors、pd_tool、summ、cover、deform_mesh、write_hero_glb）
F, G = M.F, M.G

KEY = "bundle-adjust"
OUT = os.path.join(M.FM, "out", KEY)
VIEWS = list(F.VIEWS)

# 選項：persp（0 弱透視／1 每張照片各自 κ／2 全部共用一個 κ）、aspect、k1 自率定、robust（none/huber/cauchy）、c（穩健常數 σ 倍）、
#       vce（每張照片變異數分量）、ctrl（控制距離）、ctrl_sig（mm）、prior（abs／sim 模型先驗）、sp（先驗 σ 倍率）
DEF = dict(persp=1.0, sk=0.004, aspect=1.0, sa=0.02, k1=0.0, sk1=0.05, robust="cauchy", c=2.5, vce=1.0, ctrl=1.0, ctrl_sig=1.0,
           sp=1.0, sym=1.0, sil=1.0, sil_sig=0.6, ang=3.0, irls=6.0, gcp=0.0, gcp_sig=2.0)
VARIANTS = {
    "weak":  "persp=0,robust=huber,c=2,vce=0,ctrl=0,aspect=0",          # 自己重寫的弱透視（應該≈點深度工具）
    "persp": "persp=1,robust=huber,c=2,vce=0,ctrl=0,aspect=0",          # ＋完整透視（每張 κ 自率定）

    "robust": "persp=1,robust=cauchy,c=2.5,vce=1,ctrl=0,aspect=1",      # ＋Cauchy＋VCE
    "full":  "persp=1,robust=cauchy,c=2.5,vce=1,ctrl=1,aspect=1",       # ＋控制距離＝完整版
    "fullk": "persp=2,robust=cauchy,c=2.5,vce=1,ctrl=1,aspect=1",       # 完整版但 4 張共用一個焦距
    "fullk15": "persp=2,sk=0.0015,robust=cauchy,c=2.5,vce=1,ctrl=1,aspect=1",   # 共用焦距＋較緊的 κ 先驗
    "fullt": "persp=3,robust=cauchy,c=2.5,vce=1,ctrl=1,aspect=1",       # 共用焦距＋顯著性檢定（不顯著就退回弱透視）
    "robw":  "persp=0,robust=cauchy,c=2.5,vce=1,ctrl=1,aspect=0",       # 只有穩健＋VCE＋控制（弱透視）
    "robw3": "persp=0,robust=cauchy,c=3.5,vce=1,ctrl=1,aspect=0",
}
CTRL_PAIRS = [("eye_in_R", "eye_in_L"), ("eye_out_R", "eye_out_L")]     # 已知比例：內眼角距、外眼角距（瞳孔會隨視線動，不用）


def opts_of(s):
    o = dict(DEF)
    for kv in (s or "").split(","):
        if not kv: continue
        k, v = kv.split("=")
        o[k] = v if k == "robust" else float(v)
    return o


# ---------------------------------------------------------------------------------------------
# 1. 相機模型：u = t + s·D(A(xy/(1+κz)))，xy,z＝R(X−C0)；A＝長寬比（v 乘 e^α）；D＝徑向畸變（1+k1 r²）
#    κ＝1/拍攝距離（mm⁻¹）。κ=0 就是點深度工具的弱透視。
# ---------------------------------------------------------------------------------------------
NCP = 9   # 每台相機參數：dω(3) log s t(2) κ α k1


def proj(cp, Rref, X):
    R = Rref @ F.rod(cp[:3]); s = math.exp(cp[3]); t = cp[4:6]; kap, al, k1 = cp[6], cp[7], cp[8]
    Xc = (np.atleast_2d(X) - F.C0) @ R.T
    p = Xc[:, :2] / (1.0 + kap * Xc[:, 2:3])
    p = p * np.array([1.0, math.exp(al)])
    if k1:
        r2 = (p ** 2).sum(1, keepdims=True) / 80.0 ** 2
        p = p * (1 + k1 * r2)
    return s * p + t


# ---------------------------------------------------------------------------------------------
# 2. 平差
# ---------------------------------------------------------------------------------------------
def adjust(case, opt, ctrl=None, verbose=False):
    """case：lab、cams（弱透視 audit 初值）、mp、dm、sil。ctrl：{(a,b): 距離 mm}。回傳 dict"""
    lab, mp, dm = case["lab"], case["mp"], case["dm"]
    cams0 = case["cams"]; ctrl_in = ctrl
    F._SIL["side"] = case["sil"]
    obs = F.load_obs(lab, VIEWS, F.BA_TYPES)
    names = [n for n, P in lab["points"].items() if P["type"] in F.BA_TYPES and any(o[1] == n for o in obs)]
    idx = {n: i for i, n in enumerate(names)}
    obs = [o for o in obs if o[1] in idx]
    V = [v for v in VIEWS if v in cams0]; cidx = {v: k for k, v in enumerate(V)}; NC = len(V)
    X0, prior_s = [], []
    for n in names:
        X, src = F.init_point(n, lab["points"][n], mp, dm, cams0, lab)
        if X is None: X, src = np.array([0, 120.0, 1550.0]), "none"
        X0.append(X)
        sp = F.SIG_PRIOR.get(lab["points"][n]["type"], 6.0) * opt["sp"]
        prior_s.append(sp if src == "model" else sp * 1.5)
    X0 = np.array(X0, float); prior_s = np.array(prior_s); PX = X0.copy()
    Rref = [cams0[v]["R"].copy() for v in V]
    p0 = np.concatenate([np.r_[0, 0, 0, math.log(cams0[v]["s"]), cams0[v]["t"], 0, 0, 0] for v in V] + [X0.ravel()])
    # 哪些相機參數可動
    free = np.ones(len(p0), bool)
    for k in range(NC):
        if opt["persp"] == 0: free[NCP * k + 6] = False
        if not opt["aspect"]: free[NCP * k + 7] = False
        if not opt["k1"]: free[NCP * k + 8] = False
    shared_k = opt["persp"] in (2, 3)
    if shared_k:
        for k in range(1, NC): free[NCP * k + 6] = False
    oc = np.array([cidx[o[0]] for o in obs]); op = np.array([idx[o[1]] for o in obs])
    ouv = np.array([[o[2], o[3]] for o in obs]); osg = np.array([[o[4], o[5]] for o in obs])
    use = osg < F.BIG
    pairs = [(idx[n], idx[lab["points"][n]["mirror"]]) for n in names
             if lab["points"][n]["side"] == "R" and lab["points"][n]["mirror"] in idx]
    mids = [idx[n] for n in names if lab["points"][n]["side"] == "M"]
    sil_pts = [idx[n] for n in names if lab["points"][n]["type"] == "midline" and lab["points"][n]["obs"].get("side") is not None] \
        if (opt["sil"] and "side" in cidx) else []
    ctrl = [(idx[a], idx[b], d) for (a, b), d in (ctrl or {}).items() if a in idx and b in idx] if opt["ctrl"] else []
    gcp = [idx[n] for n in F.GAUGE if n in idx and n in mp["points"]] if opt["gcp"] else []
    ap = {v: tuple((m, opt["ang"] * s) for m, s in F.ANG_PRIOR[v]) for v in V}
    wobs = np.ones(len(obs)); vsc = np.ones(NC)            # 穩健權重（每個觀測）、VCE 倍率（每張照片）
    fi = np.flatnonzero(free)

    def full(pf):
        p = p0.copy(); p[fi] = pf
        if shared_k:
            for k in range(1, NC): p[NCP * k + 6] = p[6]
        return p

    def unpack(p):
        return [p[NCP * k:NCP * k + NCP] for k in range(NC)], p[NCP * NC:].reshape(-1, 3)

    def image_res(p):
        cps, X = unpack(p)
        pr = np.empty((len(obs), 2))
        for k in range(NC):
            m = oc == k
            if m.any(): pr[m] = proj(cps[k], Rref[k], X[op[m]])
        r = np.where(use, (pr - ouv) / osg, 0.0)
        return r

    def fun(pf):
        p = full(pf); cps, X = unpack(p)
        r = image_res(p) * (np.sqrt(wobs) / vsc[oc])[:, None]
        out = [r.ravel()]
        # 模型先驗（弱高程控制）
        out.append(((X - PX) / prior_s[:, None]).ravel())
        if opt["sym"] and pairs:
            a = np.array(pairs); XA, XB = X[a[:, 0]], X[a[:, 1]]
            out.append(np.stack([XA[:, 0] + XB[:, 0], XA[:, 1] - XB[:, 1], XA[:, 2] - XB[:, 2]], 1).ravel() / F.SIG_SYM)
        if opt["sym"] and mids:
            out.append(X[mids, 0] / F.SIG_SYM)
        if sil_pts:
            k = cidx["side"]; q = proj(cps[k], Rref[k], X[sil_pts]); s = math.exp(cps[k][3])
            su = F.sil_u(q[:, 1])
            out.append(np.where(np.isfinite(su), (q[:, 0] - np.nan_to_num(su)) / (s * opt["sil_sig"]), 0.0))
        for k, v in enumerate(V):
            a_ = F.ypr(Rref[k] @ F.rod(cps[k][:3]))
            out.append(np.array([(a_[i] - ap[v][i][0]) / ap[v][i][1] for i in range(3)]))
            out.append(np.array([cps[k][6] / opt["sk"], cps[k][7] / opt["sa"], cps[k][8] / opt["sk1"]]))
        if ctrl:
            out.append(np.array([(np.linalg.norm(X[a] - X[b]) - d) / opt["ctrl_sig"] for a, b, d in ctrl]))
        if gcp:
            # 控制點（相似不變）：穩定點形狀對模型
            s_, R_, t_ = F.umeyama(PX[gcp], X[gcp], scale=True)
            out.append((((s_ * (R_ @ PX[gcp].T)).T + t_ - X[gcp]) / opt["gcp_sig"]).ravel())
        return np.concatenate(out)

    pf = p0[fi].copy()
    nirls = int(opt["irls"]) if opt["robust"] != "none" or opt["vce"] else 1
    hist = []
    for it in range(max(nirls, 1)):
        sol = least_squares(fun, pf, method="trf", x_scale="jac", max_nfev=200, xtol=1e-9, ftol=1e-9)
        pf = sol.x
        r = image_res(full(pf)) / vsc[oc][:, None]
        e = np.sqrt((r ** 2).sum(1))
        c = opt["c"]
        if opt["robust"] == "huber":
            wnew = np.where(e <= c, 1.0, c / np.maximum(e, 1e-9))
        elif opt["robust"] == "cauchy":
            wnew = 1.0 / (1.0 + (e / c) ** 2)
        else:
            wnew = np.ones(len(e))
        if opt["vce"]:
            # Förstner／Helmert 變異數分量：每張照片 σ̂² = Σ(r²) / Σ(冗餘數 rᵢ)，rᵢ = 1 − hᵢᵢ（帽子矩陣對角，用加權 Jacobian）。
            # 先驗、對稱、剪影當已知精度（不估）。行已經除以目前的 vsc，所以 vsc 乘上 σ̂ 迭代。
            Jw = sol.jac; rf = sol.fun
            try:
                Ninv = np.linalg.inv(Jw.T @ Jw)
            except np.linalg.LinAlgError:
                Ninv = np.linalg.pinv(Jw.T @ Jw)
            hdiag = np.einsum("ij,jk,ik->i", Jw, Ninv, Jw)
            nimg = 2 * len(obs)
            redn = np.clip(1 - hdiag[:nimg], 0, 1).reshape(-1, 2) * use
            r2 = (rf[:nimg].reshape(-1, 2) ** 2) * use
            for k in range(NC):
                m = oc == k
                if redn[m].sum() > 1:
                    vsc[k] = float(np.clip(vsc[k] * math.sqrt(r2[m].sum() / redn[m].sum()), 0.5, 4.0))
        dw = np.abs(wnew - wobs).max()
        wobs = wnew
        hist.append(dict(cost=float(sol.cost), dw=float(dw), vsc=vsc.round(3).tolist()))
        if dw < 1e-3 and it > 0: break
    # 最後用最終權重再解一次
    sol = least_squares(fun, pf, method="trf", x_scale="jac", max_nfev=200, xtol=1e-9, ftol=1e-9)
    pf = sol.x; p = full(pf); cps, X = unpack(p)
    # 協變異數（σ̂0² 不小於 1）
    J = sol.jac; rfin = sol.fun
    dof = max(len(rfin) - len(pf), 1); s2 = max(1.0, float((rfin ** 2).sum() / dof))
    try:
        Cp = np.linalg.inv(J.T @ J) * s2
    except np.linalg.LinAlgError:
        Cp = np.linalg.pinv(J.T @ J) * s2
    gnames = [n for n in F.GAUGE if n in idx and n in mp["points"]]
    B = np.array([mp["points"][n]["xyz"] for n in gnames]); gi = [idx[n] for n in gnames]

    def aligned(pf_):
        _, XX = unpack(full(pf_))
        s_, R_, t_ = F.umeyama(XX[gi], B, scale=True)
        return ((s_ * (R_ @ XX.T)).T + t_).ravel()
    a0 = aligned(pf)
    Ja = np.empty((len(a0), len(pf)))
    for k in range(len(pf)):
        pp = pf.copy(); hk = 1e-5 * max(1.0, abs(pf[k])); pp[k] += hk
        Ja[:, k] = (aligned(pp) - a0) / hk
    CA = Ja @ Cp @ Ja.T
    sY = np.sqrt(np.maximum([CA[3 * i + 1, 3 * i + 1] for i in range(len(names))], 1e-6))
    # 自率定參數顯著性檢定（航測做法：附加參數不顯著就拿掉，避免吃掉形狀）
    kap_sig = None
    if opt["persp"] != 0 and free[6]:
        jk = int(np.flatnonzero(fi == 6)[0]); kap_sig = float(math.sqrt(max(Cp[jk, jk], 1e-18)))
        if opt["persp"] == 3 and abs(p[6]) < opt.get("ksig", 2.0) * kap_sig:
            r0 = adjust(case, dict(opt, persp=0), ctrl_in)
            r0["kappa_test"] = dict(kappa=float(p[6]), sigma=kap_sig, kept=False)
            return r0
    sg, Rg, tg = F.umeyama(X[gi], B, scale=True)
    Xa = a0.reshape(-1, 3)
    Ym = np.array([mp["points"][n]["xyz"][1] if n in mp["points"] else PX[i, 1] for i, n in enumerate(names)])
    # 粗差（降權的觀測）
    flagged = [(obs[j][0], obs[j][1], round(float(wobs[j]), 2)) for j in np.flatnonzero(wobs < 0.3)]
    rimg = image_res(p)
    rms_view = {v: float(np.sqrt(np.mean((rimg[oc == k] * osg[oc == k] / math.exp(cps[k][3]))[use[oc == k]] ** 2))) for k, v in enumerate(V)}
    camout = {v: dict(yaw_pitch_roll=[round(a, 2) for a in F.ypr(Rref[k] @ F.rod(cps[k][:3]))], s=math.exp(cps[k][3]),
                      kappa=float(cps[k][6]), dist_mm=(1.0 / cps[k][6] if cps[k][6] > 1e-6 else None),
                      f_mm_equiv=(36.0 * math.exp(cps[k][3]) / cps[k][6] / 1408 if cps[k][6] > 1e-6 else None),
                      aspect=float(math.exp(cps[k][7])), k1=float(cps[k][8]), vce=float(vsc[k]), rms_mm=rms_view[v]) for k, v in enumerate(V)}
    prj = np.empty((len(obs), 2))
    for k in range(NC):
        m = oc == k
        if m.any(): prj[m] = proj(cps[k], Rref[k], X[op[m]])
    obsout = [dict(view=o[0], name=o[1], uv=[o[2], o[3]], use=[bool(use[j, 0]), bool(use[j, 1])], proj=prj[j].tolist(), w=float(wobs[j]))
              for j, o in enumerate(obs)]
    return dict(names=names, X=Xa, sY=sY, Ym=Ym, cams=camout, flagged=flagged, hist=hist, s2=s2, obs=obsout,
                kappa_test=dict(kappa=float(p[6]), sigma=kap_sig, kept=True) if kap_sig else None,
                _ba=dict(cps=cps, Rref=Rref, V=V, cidx=cidx, sim=(sg, Rg, tg), Xb=X))


def mesh_res(case, res):
    """deform_mesh 只吃模型裡有的點（主角的 lip_peak 等模型沒有的點不推網格）"""
    k = [i for i, n in enumerate(res["names"]) if n in case["mp"]["points"]]
    return dict(names=[res["names"][i] for i in k], X=res["X"][k], Ym=res["Ym"][k], sY=res["sY"][k])


def side_profile(case, res, zr=(-70, 30), step=2.0):
    """側面剪影 → 中線加密點（模型座標 x=0）：用平差後的側面相機（含透視），沿模型 +Y 方向找剪影位置"""
    b = res["_ba"]
    if "side" not in b["cidx"] or case.get("sil") is None: return np.zeros((0, 3))
    F._SIL["side"] = case["sil"]
    k = b["cidx"]["side"]; cp, Rr = b["cps"][k], b["Rref"][k]
    sg, Rg, tg = b["sim"]
    to_b = lambda Xa: ((np.atleast_2d(Xa) - tg) @ Rg) / sg       # 模型 → 平差座標（Rg 正交：Rgᵀ 的轉置＝右乘 Rg）
    dm = case["dm"]; out = []
    for z in np.arange(dm.zp + zr[0], dm.zp + zr[1], step):
        Y = dm.profile_y(z)
        if not np.isfinite(Y) or Y < -100: continue
        ok = False
        for _ in range(6):
            q0 = proj(cp, Rr, to_b([0, Y, z]))[0]; q1 = proj(cp, Rr, to_b([0, Y + 1, z]))[0]
            su = F.sil_u(np.array([q0[1]]))[0]
            if not np.isfinite(su): break
            du = q1[0] - q0[0]
            if abs(du) < 1e-6: break
            dY = (su - q0[0]) / du; Y += dY
            if abs(dY) < 0.01: ok = True; break
        if ok and abs(Y - dm.profile_y(z)) < 15: out.append([0.0, Y, z])
    return np.array(out)


# ---------------------------------------------------------------------------------------------
# 3. 標準答案驗證
# ---------------------------------------------------------------------------------------------
def gross_labels(lab, rng, n=3, lo=25.0, hi=40.0):
    """AI 照片「畫錯」的點：隨機挑 n 個 fixed 觀測，往隨機方向偏 25～40 px（≈5～7 mm）"""
    lab = copy.deepcopy(lab); cand = []
    for nm, P in lab["points"].items():
        if P["type"] != "fixed": continue
        for v, o in P["obs"].items():
            if o is not None and o[2] < F.BIG: cand.append((nm, v))
    pick = rng.choice(len(cand), n, replace=False); bad = []
    for j in pick:
        nm, v = cand[j]; o = lab["points"][nm]["obs"][v]
        a = rng.uniform(0, 2 * math.pi); d = rng.uniform(lo, hi)
        o[0] += d * math.cos(a); o[1] += d * math.sin(a); bad.append((v, nm))
    return lab, bad


def make_case(h, rep, scen):
    if scen == "bad":
        views = ("q34L", "q34R", "side")
        return LV.gt_inputs(h, rep, "base", corrupt=dict(view=views[(rep + int(h[1:])) % 3], dy=6.0)), []
    if scen == "gross":
        case = LV.gt_inputs(h, rep, "base")
        rng = np.random.default_rng(zlib.crc32(("gross|%s|%d" % (h, rep)).encode()))
        lab, bad = gross_labels(case["lab"], rng)
        case = dict(case, lab=lab, cams=F.audit_cams(lab, case["mp"]))
        return case, bad
    return LV.gt_inputs(h, rep, scen), []


def ctrl_of(case, noise_rng=None, sig=1.0):
    """控制距離：標準答案＝真值頭的距離（像用尺量到的，加 σ=1 mm 量測誤差），換到模型座標比例（gauge 相似的 s）"""
    s_ = case["sim"][0]; out = {}
    for a, b in CTRL_PAIRS:
        if a in case["Tt"] and b in case["Tt"]:
            d = s_ * float(np.linalg.norm(np.array(case["Tt"][a]) - np.array(case["Tt"][b])))
            out[(a, b)] = d + (noise_rng.normal(0, sig) if noise_rng is not None else 0.0)
    return out


def pd_persp(case):
    """點深度工具＋「已知」85 mm 透視（只當參考：主角焦距不知道）"""
    F._SIL["side"] = case["sil"]
    F.PERSP_F = 1408 * 85 / 36.0
    try:
        full = F.ba(case["lab"], case["mp"], VIEWS, case["cams"], dict(dm=case["dm"]))
    finally:
        F.PERSP_F = None
    s_, R_, t_ = case["sim"]; rows = {}
    for i, n in enumerate(full["names"]):
        if n not in case["Tt"]: continue
        Xa = G.sim_apply(s_, R_, t_, np.array(case["Tt"][n]))[0]
        rows[n] = dict(type=case["lab"]["points"][n]["type"], ey=float(full["X"][i][1] - Xa[1]))
    return rows


def cmd_gt(a):
    st = a.get("set", "tune"); reps = int(a.get("reps", "2"))
    heads = M.HEADS_TUNE if st == "tune" else M.HEADS_TEST if st == "test" else M.HEADS_TUNE + M.HEADS_TEST
    if "heads" in a: heads = a["heads"].split(",")
    scens = a.get("scen", "base,persp,mix,bias5,bad,gross").split(",")
    vnames = a.get("var", ",".join(VARIANTS)).split(",")
    extra = a.get("opts", "")
    mesh = a.get("mesh", "1") == "1"; tag = a.get("tag", "run")
    t0 = time.time()
    R = {sc: {k: [] for k in ["model", "pd", "pd_persp"] + vnames} for sc in scens}
    MR = {sc: {} for sc in scens}
    info = []
    Vm, Tm = M.model_mesh()
    for sc in scens:
        for h in heads:
            for rep in range(reps):
                case, bad = make_case(h, rep, sc)
                rng = np.random.default_rng(zlib.crc32(("ctrl|%s|%s|%d" % (h, sc, rep)).encode()))
                ctrl = ctrl_of(case, rng)
                pdr = LV.pd_tool(case); R[sc]["pd"].append(pdr)
                if sc == "persp": R[sc]["pd_persp"].append(pd_persp(case))
                rec = dict(scen=sc, h=h, rep=rep, bad=bad)
                for vn in vnames:
                    opt = opts_of(VARIANTS[vn] + ("," + extra if extra else ""))
                    res = adjust(case, opt, ctrl)
                    pe = LV.point_errors(case, res); R[sc][vn].append(pe)
                    if mesh and rep == 0 and sc in ("base", "persp") and vn in ("weak", vnames[-1]):
                        prof = side_profile(case, res)
                        Vr, _ = LV.deform_mesh(Vm, Tm, case, mesh_res(case, res), prof)
                        mc = dict(h=h, imgs={}, cams=case["cams"], lab=case["lab"], sim=case["sim"], mp=case["mp"], dm=case["dm"])
                        MR[sc].setdefault(vn, []).append(M.evaluate(Vr, Tm, mc, KEY))
                    if vn == vnames[-1]:
                        R[sc]["model"].append({n: dict(r, ey=r["em"]) for n, r in pe.items()})
                        rec["cams"] = {v: dict(f=c["f_mm_equiv"], aspect=round(c["aspect"], 4), vce=round(c["vce"], 2)) for v, c in res["cams"].items()}
                        rec["flagged"] = res["flagged"]; rec["kappa_test"] = res.get("kappa_test")
                info.append(rec)
                print(sc, h, rep, "%.0fs" % (time.time() - t0), "降權", rec.get("flagged"), "相機", rec.get("cams"), flush=True)
    lines = ["光束法平差＋自率定＋控制點（bundle-adjust）標準答案驗證　組=%s 頭=%d 次=%d 額外選項=%s" % (st, len(heads), reps, extra or "無"),
             "變體：" + "；".join("%s＝%s" % (k, VARIANTS[k]) for k in vnames),
             "數字＝|ΔY| mm：固定點 中位數／P90；中線 RMS（P90）；2σ涵蓋；贏模型比例"]
    S_all = {}
    for sc in scens:
        lines.append("── 情境 %s" % sc)
        S_all[sc] = {}
        for k in ["model", "pd", "pd_persp"] + vnames:
            L = R[sc][k]
            if not L: continue
            S = LV.summ(L); S_all[sc][k] = S
            cv = ""
            if k not in ("model", "pd", "pd_persp"):
                c_, w_ = LV.cover(L); cv = "　2σ涵蓋 %.2f　贏模型 %.2f" % (c_, w_); S_all[sc][k]["cover"] = c_; S_all[sc][k]["win"] = w_
            lab_ = dict(model="中性模型（不量）", pd="點深度工具（弱透視BA）", pd_persp="點深度工具＋已知85mm透視").get(k, "本方法·" + k)
            lines.append("  %-22s 固定 %.2f／P90 %.2f　中線 %.2f（P90 %.2f）%s" % (lab_, S["fixed_med"], S["fixed_p90"], S["mid_rms"], S["mid_p90"], cv))
        for k, L in MR[sc].items():
            if L: lines.append("  網格 " + M.fmt_row(k, M.summarize(L)))
    # 自率定結果（焦距）
    fs = [c["f"] for r in info if r["scen"] == "persp" for c in r.get("cams", {}).values()]
    fb = [c["f"] for r in info if r["scen"] == "base" for c in r.get("cams", {}).values()]
    q = lambda a: "中位 %s" % ("%.0f mm" % np.median([x if x else 1e4 for x in a]) if a else "-")
    lines.append("自率定焦距（35mm 等效）：透視情境（真值 85）%s；正交情境（真值 ∞）%s" % (q(fs), q(fb)))
    gb = [(r["bad"], r["flagged"]) for r in info if r["scen"] == "gross"]
    if gb:
        hit = np.mean([len(set(map(tuple, b)) & {(f[0], f[1]) for f in fl}) / len(b) for b, fl in gb])
        fa = np.mean([len([f for f in fl if (f[0], f[1]) not in set(map(tuple, b))]) for b, fl in gb])
        lines.append("粗差偵測（gross：每組 3 個畫錯觀測）：抓到率 %.2f　每組誤標 %.2f 個" % (hit, fa))
    lines.append("用時 %.0f s" % (time.time() - t0))
    txt = "\n".join(lines); print(txt)
    os.makedirs(OUT, exist_ok=True)
    open(os.path.join(OUT, "gt_%s_%s.txt" % (tag, st)), "w", encoding="utf-8").write(txt + "\n")
    M.jsave(dict(summary=S_all, info=info, mesh={sc: {k: M.summarize(L) for k, L in d.items() if L} for sc, d in MR.items()},
                 pts={sc: {k: L for k, L in d.items()} for sc, d in R.items()}), os.path.join(OUT, "gt_%s_%s.json" % (tag, st)))


def pd_res(case):
    """點深度工具的解包成 deform_mesh 要的格式"""
    F._SIL["side"] = case["sil"]; F.PERSP_F = None
    full = F.ba(case["lab"], case["mp"], VIEWS, case["cams"], dict(dm=case["dm"]))
    names = full["names"]
    Ym = np.array([case["mp"]["points"][n]["xyz"][1] if n in case["mp"]["points"] else full["X"][i][1] for i, n in enumerate(names)])
    return dict(names=names, X=np.array(full["X"]), Ym=Ym, sY=np.array([math.sqrt(max(c[1, 1], 1e-6)) for c in full["cov"]]))


# ---------------------------------------------------------------------------------------------
# 4. 主角
# ---------------------------------------------------------------------------------------------
def cmd_hero(a):
    opt = opts_of(VARIANTS[a.get("var", "full")] + ("," + a["opts"] if a.get("opts") else ""))
    hc = M.hero_case()
    F.PH = M.HERO; F._SIL.pop("side", None)
    sil = F.side_silhouette()
    case = dict(lab=hc["lab"], cams=hc["cams"], mp=hc["mp"], dm=hc["dm"], sil=sil)
    # 控制距離：主角沒有實測 → 用 MPFB 模型（設計比例）的內／外眼角距當已知邊長，σ 1.5 mm
    ctrl = {(p, q_): float(np.linalg.norm(np.array(hc["mp"]["points"][p]["xyz"]) - np.array(hc["mp"]["points"][q_]["xyz"])))
            for p, q_ in CTRL_PAIRS if p in hc["mp"]["points"] and q_ in hc["mp"]["points"]}
    opt["ctrl_sig"] = 1.5
    res = adjust(case, opt, ctrl)
    resw = adjust(case, opts_of(VARIANTS["weak"]), ctrl)
    prof = side_profile(case, res)
    V, T = M.hero_head_mesh()
    Vn, dY = LV.deform_mesh(V, T, case, mesh_res(case, res), prof)
    os.makedirs(OUT, exist_ok=True)
    M.save_mesh(os.path.join(OUT, "hero_mesh.npz"), Vn, T)
    lines = ["主角照片：光束法平差＋自率定＋控制點＋Cauchy 穩健權重＋VCE",
             "控制距離（模型設計比例）：" + "　".join("%s–%s %.1f mm" % (p, q_, d) for (p, q_), d in ctrl.items()),
             "相機（自率定）："]
    for v, c in res["cams"].items():
        lines.append("  %-5s yaw/pitch/roll %s　s %.3f px/mm　焦距(35mm等效) %s　拍攝距離 %s　長寬比 %.4f　VCE σ倍率 %.2f　殘差 RMS %.2f mm" % (
            v, c["yaw_pitch_roll"], c["s"], "%.0f mm" % c["f_mm_equiv"] if c["f_mm_equiv"] else "∞（正交）",
            "%.0f mm" % c["dist_mm"] if c["dist_mm"] else "∞", c["aspect"], c["vce"], c["rms_mm"]))
    lines.append("降權的觀測（權 < 0.3，疑似 AI 畫錯）：%s" % res["flagged"])
    lines.append("每點（平差 Y − 模型 Y ± σY；括號＝弱透視版）：")
    iw = {n: i for i, n in enumerate(resw["names"])}
    for i, n in enumerate(res["names"]):
        w = resw["X"][iw[n], 1] - resw["Ym"][iw[n]] if n in iw else float("nan")
        lines.append("  %-11s ΔY %+6.2f ± %.2f　（弱透視 %+6.2f）" % (n, res["X"][i, 1] - res["Ym"][i], res["sY"][i], w))
    lines.append("網格位移：|ΔY| 中位數 %.2f、最大 %.2f mm；中線加密點 %d 個" % (
        np.median(np.abs(dY[np.abs(dY) > 0.2])) if (np.abs(dY) > 0.2).any() else 0, np.abs(dY).max(), len(prof)))
    txt = "\n".join(lines); print(txt)
    open(os.path.join(OUT, "hero.txt"), "w", encoding="utf-8").write(txt + "\n")
    M.jsave(dict(names=res["names"], X=res["X"], sY=res["sY"], Ym=res["Ym"], cams=res["cams"], flagged=res["flagged"], prof=prof, obs=res["obs"],
                 weak_cams=resw["cams"], weak_obs=resw["obs"],
                 weak=dict(names=resw["names"], X=resw["X"], Ym=resw["Ym"])), os.path.join(OUT, "hero.json"))
    LV.OUT = OUT
    LV.write_hero_glb(V, Vn)
    os.replace(os.path.join(OUT, "01-hero_leveling.glb"), os.path.join(OUT, "01-hero_bundle-adjust.glb"))


# ---------------------------------------------------------------------------------------------
# 5. 過程圖（本機跑：python src/face_more_bundle-adjust.py figs --dir face_more/bundle-adjust --out <img>）
# ---------------------------------------------------------------------------------------------
def cmd_figs(a):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch
    from PIL import Image
    plt.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "Noto Sans CJK TC", "sans-serif"]
    plt.rcParams["axes.unicode_minus"] = False
    D = a["dir"]; out = a["out"]
    H = json.load(open(os.path.join(D, "hero.json"), encoding="utf-8"))
    GT = {st: json.load(open(os.path.join(D, "gt_r1_%s.json" % st), encoding="utf-8")) for st in ("tune", "test") if os.path.exists(os.path.join(D, "gt_r1_%s.json" % st))}
    fig = plt.figure(figsize=(15, 19.5), dpi=100)
    gs = fig.add_gridspec(4, 4, height_ratios=[0.85, 1.25, 1.1, 1.0], hspace=0.38, wspace=0.18, left=0.05, right=0.98, top=0.95, bottom=0.04)
    fig.suptitle("光束法平差＋自率定＋控制點（航測多光束平差 → 人臉）", fontsize=22, fontweight="bold")
    # ① 流程
    ax = fig.add_subplot(gs[0, :]); ax.axis("off"); ax.set_xlim(0, 100); ax.set_ylim(0, 30)
    steps = [("① 4 張照片\n標連接點", "正面／3/4 左右／側面\n眼角、鼻翼、嘴角、中線點"),
             ("② 初值", "點深度工具的弱透視相機\n＋中性模型點"),
             ("③ 光束法平差", "相機姿態＋比例＋位置\n＋所有點 3D 一起解"),
             ("④ 自率定", "焦距（透視 κ）＋長寬比\n不顯著就拿掉"),
             ("⑤ 控制＋穩健", "已知眼角距（控制邊長）\nCauchy 降權＋每張照片 VCE"),
             ("⑥ 精度橢球→網格", "每點 σ；只推 2σ 以上的差\nRBF 推主角網格")]
    for i, (t, sub) in enumerate(steps):
        x = 1 + i * 16.5
        ax.add_patch(FancyBboxPatch((x, 4), 14.5, 22, boxstyle="round,pad=0.4", fc=["#e8f0fb", "#eef6ea"][i % 2], ec="#335", lw=1.5))
        ax.text(x + 7.25, 19.5, t, ha="center", va="center", fontsize=15, fontweight="bold")
        ax.text(x + 7.25, 10, sub, ha="center", va="center", fontsize=11, color="#333")
        if i < 5: ax.annotate("", (x + 16.3, 15), (x + 14.9, 15), arrowprops=dict(arrowstyle="-|>", lw=2, color="#335"))
    ax.text(50, 0.5, "地理對應：航測區域網平差（外方位＋內方位自率定＋連接點）；控制點＝已知邊長；粗差偵測＝穩健權重（IRLS）；照片精度＝變異數分量估計",
            ha="center", fontsize=11.5, color="#444")
    # ② 主角照片：觀測（○）與平差後重投影（＋），線色＝權重
    PH = a.get("photos", os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), "concept", "characters-v5", "photo"))
    files = dict(front="01-hero-photo-front.jpg", q34L="01-hero-photo-34L.jpg", q34R="01-hero-photo-34R.jpg", side="01-hero-photo-sideR.jpg")
    vt = dict(front="正面", q34L="3/4 左", q34R="3/4 右", side="側面")
    for j, v in enumerate(VIEWS):
        ax = fig.add_subplot(gs[1, j])
        im = np.asarray(Image.open(os.path.join(PH, files[v])).convert("RGB"))
        ob = [o for o in H["obs"] if o["view"] == v]
        uv = np.array([o["uv"] for o in ob]); pr = np.array([o["proj"] for o in ob])
        good = np.array([o["use"][0] and o["use"][1] for o in ob])
        allp = np.vstack([uv[good], pr]) if good.any() else pr
        cx, cy = np.median(allp, 0); hw = 360
        ax.imshow(im); ax.set_xlim(cx - hw, cx + hw); ax.set_ylim(cy + hw * 1.15, cy - hw * 0.95)
        for o, q in zip(ob, pr):
            col = plt.cm.RdYlGn(o["w"])
            u = o["uv"][0] if o["use"][0] else q[0]; vv = o["uv"][1] if o["use"][1] else q[1]
            ax.plot([u, q[0]], [vv, q[1]], "-", color=col, lw=2)
            ax.plot(u, vv, "o", mfc="none", mec=col, ms=7, mew=1.6); ax.plot(q[0], q[1], "+", color="k", ms=7, mew=1.2)
        c = H["cams"][v]
        ax.set_title("%s　焦距 %s　照片σ×%.2f\n殘差 RMS %.2f mm" % (vt[v], "%.0f mm" % c["f_mm_equiv"] if c["f_mm_equiv"] else "∞", c["vce"], c["rms_mm"]), fontsize=12)
        ax.axis("off")
    ybot = ax.get_position().y0
    fig.text(0.5, ybot - 0.018, "主角照片：○＝標的點，＋＝平差後投影回去的位置，線色＝穩健權重（綠＝1 完全信任，紅＝被當成 AI 畫錯而降權）", ha="center", fontsize=12)
    # ③ 標準答案：每情境 固定點 P90、中線 RMS
    if GT:
        st = "test" if "test" in GT else "tune"; S = GT[st]["summary"]
        p2 = os.path.join(D, "gt_r2_%s.json" % st)
        if os.path.exists(p2):
            S2 = json.load(open(p2, encoding="utf-8"))["summary"]
            for sc in S:
                if sc in S2 and "fullt" in S2[sc]: S[sc]["fullt"] = S2[sc]["fullt"]
        scens = [s for s in ("base", "persp", "mix", "bias5", "bad", "gross") if s in S]
        sl = dict(base="一致照片", persp="透視85mm", mix="點頭不一致", bias5="系統偏5px", bad="一張畫錯6mm", gross="3點畫錯")
        ks = [("model", "中性模型", "#bbbbbb"), ("pd", "點深度工具", "#e08a3c"), ("weak", "本方法·弱透視", "#c9b07a"), ("persp", "＋透視自率定", "#7fb3e0"),
              ("robust", "＋穩健/VCE（每張焦距）", "#4c86c6"), ("fullt", "完整版（共用焦距＋檢定＋控制）", "#1d4f91")]
        for jj, (met, tl) in enumerate((("fixed_p90", "固定點深度誤差 P90（mm，越低越好）"), ("mid_rms", "中線深度 RMS（mm）"))):
            ax = fig.add_subplot(gs[2, jj * 2:jj * 2 + 2])
            w = 0.13; x = np.arange(len(scens))
            for i, (k, nm, col) in enumerate(ks):
                vals = [S[s].get(k, {}).get(met, np.nan) for s in scens]
                ax.bar(x + (i - 2.5) * w, vals, w, label=nm, color=col)
            ax.axhline(3.0 if met == "fixed_p90" else 2.0, color="r", ls="--", lw=1)
            ax.set_xticks(x); ax.set_xticklabels([sl[s] for s in scens], fontsize=11); ax.set_title(tl + "　驗收組 %s" % ("v01～v04" if st == "test" else "t01～t08"), fontsize=13)
            ax.grid(axis="y", alpha=0.3)
            ax.set_ylim(0, max(5.2, ax.get_ylim()[1] * 1.25))
            if jj == 0: ax.legend(fontsize=10, ncol=3, loc="upper left")
    # ④ 主角每點 ΔY ± σ（完整版 vs 弱透視）
    ax = fig.add_subplot(gs[3, :])
    nm = H["names"]; X = np.array(H["X"]); Ym = np.array(H["Ym"]); sY = np.array(H["sY"])
    wi = {n: i for i, n in enumerate(H["weak"]["names"])}; XW = np.array(H["weak"]["X"]); YW = np.array(H["weak"]["Ym"])
    d = X[:, 1] - Ym; dw = np.array([XW[wi[n], 1] - YW[wi[n]] if n in wi else np.nan for n in nm])
    x = np.arange(len(nm))
    ax.errorbar(x + 0.15, d, yerr=2 * sY, fmt="o", color="#1d4f91", capsize=3, label="完整版 ΔY ± 2σ（精度橢球的深度軸）")
    ax.plot(x - 0.15, dw, "s", color="#e08a3c", label="弱透視版（約等於點深度工具）")
    ax.axhline(0, color="k", lw=0.8); ax.set_xticks(x); ax.set_xticklabels(nm, rotation=60, fontsize=10)
    ax.set_ylabel("照片量到的深度 - 模型（mm，正＝更前面）"); ax.grid(alpha=0.3); ax.legend(fontsize=11)
    ax.set_title("主角：每點深度改正量與 2σ（2σ 跨過 0 的點就不該改）", fontsize=13)
    fig.savefig(out + ".png", dpi=100)
    im = Image.open(out + ".png").convert("RGB")
    if im.size[0] != 1500: im = im.resize((1500, int(im.size[1] * 1500 / im.size[0])), Image.LANCZOS)
    im.save(out, quality=85); os.remove(out + ".png"); print("存", out, im.size)


def cmd_skin(a):
    """拼主角貼膚色三視角（DGX 算圖 → <key>_skin.jpg）"""
    from PIL import Image, ImageDraw, ImageFont
    src = a["dir"]; out = a["out"]; S = 500; BGC = (186, 186, 188)
    fnt = ImageFont.truetype(r"C:\Windows\Fonts\msjh.ttc", 22)
    W = Image.new("RGB", (S * 3, S), BGC); d = ImageDraw.Draw(W)
    for j, (v, lab) in enumerate((("front", "正面"), ("q34", "3/4"), ("side", "側面"))):
        im = Image.open(os.path.join(src, "%s__a__%s.png" % (KEY, v))).convert("RGBA").resize((S, S), Image.LANCZOS)
        b = Image.new("RGB", (S, S), BGC); b.paste(im, mask=im.split()[3]); W.paste(b, (j * S, 0))
        d.text((j * S + 12, 10), lab, fill=(40, 40, 40), font=fnt)
    d.text((12, S - 36), "光束法平差＋自率定＋控制點（主角皮膚貼圖）", fill=(20, 20, 20), font=fnt)
    W.save(out, quality=85); print("存", out)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "gt"
    a = {}; k = 2
    while k < len(sys.argv):
        if sys.argv[k].startswith("--"): a[sys.argv[k][2:]] = sys.argv[k + 1]; k += 2
        else: k += 1
    dict(gt=cmd_gt, hero=cmd_hero, figs=cmd_figs, skin=cmd_skin)[cmd](a)
