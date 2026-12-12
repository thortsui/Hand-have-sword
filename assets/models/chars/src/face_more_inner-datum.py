# 主角臉部建模新方法 key=inner-datum：自由網平差＋內約束基準＋Helmert 轉換（2026-12-12，Claude）
#   地理對應：大地測量的「自由網平差」（free network adjustment）。
#     - 傳統做法（點深度工具 F.ba）：每個點對中性模型點有「絕對位置先驗」（σ 6 mm），相機角度也有絕對先驗 → 座標基準（datum）
#       被綁在模型上；臉跟模型差很多時，先驗會把整組點（和相機）往模型拉，等於「用不準的已知點當控制點」。
#     - 自由網：不固定任何點，只加 7 個內約束（相對初始近似座標 X0：重心不動 3、繞重心不轉 3、尺度不變 1）定義基準，
#       形狀先驗改成「跟姿勢／位置／尺度無關」（先把模型點相似對齊到目前的解再比，＝S 轉換後的形狀差）；
#       相機角度先驗改成「相對正面照片」的角度差（不綁絕對方向）。
#     - 平差後用 gauge 點（眼角、鼻翼、嘴角、sn）做 7 參數 Helmert（相似）轉換到模型座標（評分照 face_more_gt 不變）。
#   產出：每顆標準答案頭（ICT t01～t08、v01～v04、Lee）與主角的新相機 → out/inner-datum/cams/<頭>_<變體>.json，
#         其他方法可用 gt_case(h)（本檔）或 patch_gt() 讓 M.gt_case 在 FM_CAM=inner 時改用新相機（不改共用 face_more_gt.py 的預設）。
#
#   用法（DGX face-more 容器，重任務一律包 ~/projects/facemethods_run.sh）：
#     python -X utf8 /fm/src/face_more_inner-datum.py gt --set test|tune|lee [--vars abs,sim,inner,innerrel] [--methods pts,model,krig,ict]
#     python -X utf8 /fm/src/face_more_inner-datum.py hero          # 主角新相機＋krig 主角網格
#     （本機）python -X utf8 src/face_more_inner-datum.py figs ／ skin（圖的程式在 src/face_more_b8_figs.py，第 8 批兩個 key 共用）
import os, sys, json, math, time, importlib
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
KEY = "inner-datum"
if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] in ("figs", "skin"):
    M = F = G = None
else:
    import face_more_gt as M          # noqa: E402
    F, G = M.F, M.G
    OUT = os.path.join(M.FM, "out", KEY)

# 變體：prior（abs＝絕對模型先驗＝點深度工具原版；sim＝相似不變形狀先驗）、datum（none／inner）、ang（abs／rel）
VARS = {
    "abs":      dict(prior="abs", datum="none", ang="abs"),     # ＝F.ba（重寫驗證用）
    "sim":      dict(prior="sim", datum="none", ang="abs"),     # 只換形狀先驗（F.ba 本來就有 prior_mode=sim 選項）
    "inner":    dict(prior="sim", datum="inner", ang="abs"),    # ＋內約束 7 條件
    "innerrel": dict(prior="sim", datum="inner", ang="rel"),    # ＋相機角度先驗改相對（★ 主要版本，事先指定）
    # 診斷用（找 Lee 偏差來源）
    "ir_sp3":   dict(prior="sim", datum="inner", ang="rel", sp=3.0),      # 形狀先驗放寬 3 倍
    "ir_noang": dict(prior="sim", datum="inner", ang="none"),             # 不加角度先驗
    "ir_nosym": dict(prior="sim", datum="inner", ang="rel", sym=False),   # 不加左右對稱
    "ir_nosil": dict(prior="sim", datum="inner", ang="rel", sil=False),   # 不加側面剪影
    "ir_sp0":   dict(prior="none", datum="inner", ang="rel"),             # 完全不加形狀先驗（只有觀測＋對稱＋剪影）
}
MAIN = "innerrel"
SIG_INNER = 1e-3       # 內約束當作（幾乎）硬約束：σ 0.001 mm


def ba_inner(labels, mp, views, cams0, opt=None, var="innerrel"):
    """自由網 BA。回傳 dict(names, X（Helmert 到模型後）, cams, gauge, X_free, cams_free)。觀測、權、Huber、對稱、側面剪影跟 F.ba 一樣。"""
    V_ = VARS[var]
    opt = dict(opt or {})
    dm = opt.get("dm") or F.DepthMap()
    use_sil = "side" in views and V_.get("sil", True)
    use_sym = V_.get("sym", True)
    obs = list(F.load_obs(labels, views, F.BA_TYPES))
    names = [n for n, P in labels["points"].items() if P["type"] in F.BA_TYPES and any(o[1] == n for o in obs)]
    idx = {n: i for i, n in enumerate(names)}
    obs = [o for o in obs if o[1] in idx]
    VW = [v for v in views if v in cams0]
    cidx = {v: i for i, v in enumerate(VW)}
    X0, prior = [], []
    for n in names:
        X, src = F.init_point(n, labels["points"][n], mp, dm, cams0, labels)
        if X is None: X = np.array([0, 120.0, 1550.0]); src = "none"
        X0.append(X)
        sp = F.SIG_PRIOR.get(labels["points"][n]["type"], 6.0) * V_.get("sp", 1.0)
        prior.append((idx[n], X.copy(), sp if src == "model" else sp * 1.5))
    X0 = np.array(X0, float)
    X0c = X0 - X0.mean(0)
    Rref = [cams0[v]["R"].copy() for v in VW]
    p0 = np.concatenate([np.r_[0, 0, 0, math.log(cams0[v]["s"]), cams0[v]["t"]] for v in VW] + [X0.ravel()])
    oc = np.array([cidx[o[0]] for o in obs]); op = np.array([idx[o[1]] for o in obs])
    ouv = np.array([[o[2], o[3]] for o in obs]); osg = np.array([[o[4], o[5]] for o in obs])
    pairs = [(idx[n], idx[labels["points"][n]["mirror"]]) for n in names
             if labels["points"][n]["side"] == "R" and labels["points"][n]["mirror"] in idx] if use_sym else []
    mids = [idx[n] for n in names if labels["points"][n]["side"] == "M"] if use_sym else []
    sil_pts = [idx[n] for n in names if labels["points"][n]["type"] == "midline" and labels["points"][n]["obs"].get("side") is not None] if use_sil else []
    pr_i = np.array([p[0] for p in prior]); pr_X = np.array([p[1] for p in prior]); pr_s = np.array([p[2] for p in prior])
    NC = len(VW)
    ak = 3.0
    AP = {v: tuple((m, ak * s) for m, s in F.ANG_PRIOR[v]) for v in VW}

    def unpack(p):
        cams = [(Rref[k] @ F.rod(p[6 * k:6 * k + 3]), math.exp(p[6 * k + 3]), p[6 * k + 4:6 * k + 6]) for k in range(NC)]
        return cams, p[6 * NC:].reshape(-1, 3)

    def fun(p):
        cams, X = unpack(p)
        Rs = np.array([c[0] for c in cams]); ss = np.array([c[1] for c in cams]); ts = np.array([c[2] for c in cams])
        pr = F._pp(ss[oc, None], np.einsum("nij,nj->ni", Rs[oc], X[op] - F.C0)) + ts[oc]
        r = [((pr - ouv) / osg).ravel()]; g = [np.repeat(np.arange(len(obs)), 2)]
        if V_["prior"] == "sim":
            s_, R_, t_ = F.umeyama(pr_X, X[pr_i], scale=True)
            PX = (s_ * (R_ @ pr_X.T)).T + t_
        else:
            PX = pr_X
        if V_["prior"] != "none":
            r.append(((X[pr_i] - PX) / pr_s[:, None]).ravel()); g.append(np.full(3 * len(pr_i), -1))
        if pairs:
            a = np.array(pairs); XA, XB = X[a[:, 0]], X[a[:, 1]]
            r.append(np.stack([XA[:, 0] + XB[:, 0], XA[:, 1] - XB[:, 1], XA[:, 2] - XB[:, 2]], 1).ravel() / F.SIG_SYM); g.append(np.full(3 * len(a), -1))
        if mids:
            r.append(X[mids, 0] / F.SIG_SYM); g.append(np.full(len(mids), -1))
        if sil_pts:
            k = cidx["side"]; R, s, t = cams[k]
            q = F._pp(s, (X[sil_pts] - F.C0) @ R.T) + t
            su = F.sil_u(q[:, 1])
            r.append(np.where(np.isfinite(su), (q[:, 0] - np.nan_to_num(su)) / (s * F.SIG_SIL), 0.0)); g.append(np.full(len(sil_pts), -1))
        A = [F.ypr(c[0]) for c in cams]
        if V_["ang"] == "abs":
            for k, v in enumerate(VW):
                r.append(np.array([(A[k][i] - AP[v][i][0]) / AP[v][i][1] for i in range(3)])); g.append(np.full(3, -1))
        elif V_["ang"] == "rel":   # 相對正面照片的角度差（yaw 差、pitch 差、roll 差）；正面自己不加
            kf = cidx.get("front", 0); vf = VW[kf]
            for k, v in enumerate(VW):
                if k == kf: continue
                r.append(np.array([((A[k][i] - A[kf][i]) - (AP[v][i][0] - AP[vf][i][0])) / math.hypot(AP[v][i][1], AP[vf][i][1])
                                   for i in range(3)])); g.append(np.full(3, -1))
        if V_["datum"] == "inner":
            dX = X - X0
            c1 = dX.sum(0)                                   # 重心（3）
            c2 = np.cross(X0c, dX).sum(0)                    # 旋轉（3）：Σ X0c × dX
            c3 = np.array([(X0c * dX).sum()])                # 尺度（1）：Σ X0c·dX
            sc = math.sqrt(len(X0)); rr = math.sqrt((X0c ** 2).sum())
            r.append(np.r_[c1 / sc, c2 / (rr * 1.0), c3 / (rr * 1.0)] / SIG_INNER); g.append(np.full(7, -1))
        return np.concatenate(r), np.concatenate(g)

    p, J, r, w = F.lm_solve(fun, p0, iters=80, huber=2.0)
    cams, X = unpack(p)
    # Helmert（7 參數相似）：gauge 點 → 模型點
    gnames = [n for n in F.GAUGE if n in idx and n in mp["points"]]
    B = np.array([F.model_xyz(mp, n) for n in gnames]); gi = [idx[n] for n in gnames]
    sg, Rg, tg = F.umeyama(X[gi], B, scale=True)
    Xa = (sg * (Rg @ X.T)).T + tg
    gres = np.linalg.norm(Xa[gi] - B, axis=1)
    cams_a = {}
    for k, v in enumerate(VW):
        R, s, t = cams[k]
        R2 = R @ Rg.T; s2c = s / sg; t2 = t + s2c * (R2[:2] @ (F.C0 - tg)) - s * (R[:2] @ F.C0)
        cams_a[v] = dict(R=R2, s=s2c, t=t2)
    inner_chk = None
    if V_["datum"] == "inner":
        dX = X - X0
        inner_chk = [float(np.abs(dX.sum(0)).max()), float(np.abs(np.cross(X0c, dX).sum(0)).max()), float(abs((X0c * dX).sum()))]
    rep = ((r[:2 * len(obs)] * w[:2 * len(obs)]) ** 2).sum()
    return dict(names=names, X=Xa, cams=cams_a, gauge=dict(scale=float(sg), rms=float(np.sqrt((gres ** 2).mean())),
                rot_deg=float(np.degrees(np.arccos(np.clip((np.trace(Rg) - 1) / 2, -1, 1))))),
                inner=inner_chk, chi2_rep=float(rep), n_obs=len(obs), angles={v: F.ypr(cams_a[v]["R"]) for v in VW})


# ---------------------------------------------------------------------------------------------
# 相機檔（其他方法可選用）
# ---------------------------------------------------------------------------------------------
def cam_path(h, var=MAIN):
    return os.path.join(M.FM, "out", KEY, "cams", "%s_%s.json" % (h, var))


def save_cams(h, var, cams):
    M.jsave({v: F.cam_json(c) for v, c in cams.items()}, cam_path(h, var))


def load_cams(h, var=MAIN):
    j = json.load(open(cam_path(h, var), encoding="utf-8"))
    return {v: F.cam_from_json(c) for v, c in j.items()}


def inner_cams_for_case(case, var=MAIN):
    """case＝M.gt_case(h)（FM_CAM=ba，已設定 F._SIL）或 lee_case → 用同一組標點解自由網相機"""
    C = M.ctx()
    cams0 = F.audit_cams(case["lab"], C["mp"])
    F.PERSP_F = None
    return ba_inner(case["lab"], C["mp"], list(F.VIEWS), cams0, G.ba_opts(dict(avg2="1"), C["dm"]), var)


def gt_case(h, var=MAIN):
    """給其他方法用：跟 M.gt_case(h) 一樣，但相機換成內約束自由網相機（有檔就讀檔）"""
    case = _orig_gt_case(h) if _orig_gt_case else M.gt_case(h)
    p = cam_path(h, var)
    if os.path.exists(p):
        case["cams"] = load_cams(h, var)
    else:
        case["cams"] = inner_cams_for_case(case, var)["cams"]
    case["cam_mode"] = "inner"
    return case


_orig_gt_case = None


def patch_gt():
    """其他方法：import 本檔後呼叫 patch_gt()，環境變數 FM_CAM=inner 時 M.gt_case 就改用新相機（FM_CAM 其他值完全不變）"""
    global _orig_gt_case
    if _orig_gt_case is not None: return
    _orig_gt_case = M.gt_case

    def wrapped(h, opts=None, seed_tag=""):
        if os.environ.get("FM_CAM", "ba") != "inner":
            return _orig_gt_case(h, opts, seed_tag)
        os.environ["FM_CAM"] = "ba"
        try:
            return gt_case(h)
        finally:
            os.environ["FM_CAM"] = "inner"
    M.gt_case = wrapped


# ---------------------------------------------------------------------------------------------
# 評估
# ---------------------------------------------------------------------------------------------
def point_rows(case, names, X):
    """點深度工具同一套：具名點 ΔY（平差 − 真值 gauge 對齊）"""
    C = M.ctx(); TP = C["truth"]["heads"][case["h"]]["points"]
    rows = {}
    for i, n in enumerate(names):
        if TP.get(n) is None or case["lab"]["points"][n]["type"] not in ("fixed", "midline"): continue
        Xa = G.sim_apply(*case["sim"], np.array(TP[n]))[0]
        rows[n] = dict(type=case["lab"]["points"][n]["type"], ey=float(X[i, 1] - Xa[1]), e3=float(np.linalg.norm(X[i] - Xa)))
    return rows


def pt_summary(rowsets):
    fx = [abs(r["ey"]) for rs in rowsets for r in rs.values() if r["type"] == "fixed"]
    md = [r["ey"] for rs in rowsets for r in rs.values() if r["type"] == "midline"]
    allb = [r["ey"] for rs in rowsets for r in rs.values()]
    q = lambda a, p: float(np.quantile(a, p)) if len(a) else float("nan")
    return dict(fixed_med=round(q(fx, .5), 2), fixed_p90=round(q(fx, .9), 2), mid_rms=round(float(np.sqrt(np.mean(np.square(md)))), 2),
                bias_y=round(float(np.mean(allb)), 2))


def cam_err(cams, cams_true, sim):
    """相機跟真相機（轉到模型座標）比：角度差（度）"""
    s_, R_, t_ = sim
    out = {}
    for v, c in cams.items():
        Rt = cams_true[v]["R"] @ R_.T
        dR = c["R"] @ Rt.T
        out[v] = float(np.degrees(np.arccos(np.clip((np.trace(dR) - 1) / 2, -1, 1))))
    return out


def lee_case_fixed():
    """Lee 頭（修正版，不改 face_more_lee.py）：原本 prep 的中線具名點（g、nasion…pg）Y 值不在 Lee 表面上
    （例：pg 在表面後 22 mm、sl 10 mm、li 7 mm），標點是用這些「臉裡面的點」投影出來的，跟算圖的側面剪影互相矛盾。
    這裡把中線點改成：同一高度 z、|x|≤3 mm 光線從正前方打到 Lee 表面的最前點；其餘流程跟 lee_case 完全一樣。"""
    import zlib
    from PIL import Image
    import face_more_lee as LE
    C = M.ctx()
    tr = F.jload(os.path.join(LE.LEEGT, "truth.json"))
    D = np.load(os.path.join(LE.LEEGT, "heads", "lee.npz"))
    H = dict(V=D["V"].astype(float), T=D["T"], faceT=D["T"], skinT=D["T"], TP=D["TP"])
    G._HEAD["lee"] = H
    pts = dict(tr["heads"]["lee"]["points"]); fixlog = {}
    for n in M.MID:
        if pts.get(n) is None: continue
        z = float(pts[n][2]); best = -1e9
        for x0 in np.arange(-3, 3.01, 0.5):
            t = M.ray_hits(H["V"], H["T"], np.array([[x0, 400.0, z]]), np.array([[0, -1.0, 0]]))[0]
            if len(t): best = max(best, 400.0 - float(t.min()))
        if best > -1e8:
            fixlog[n] = round(best - pts[n][1], 1); pts[n] = [0.0, best, z]
    tr["heads"]["lee"]["points"] = pts
    C["truth"]["heads"]["lee"] = tr["heads"]["lee"]
    rng = np.random.default_rng(zlib.crc32(b"lee|base|0"))
    lab, cams_true, Tt = G.make_labels("lee", C["truth"], "base", rng, dict(avg2="1"), C["pat"], C["L0"])
    gn = [n for n in F.GAUGE if n in Tt and n in C["mp"]["points"]]
    sim = F.umeyama(np.array([Tt[n] for n in gn]), np.array([C["mp"]["points"][n]["xyz"] for n in gn]))
    imgs = {}
    for v in F.VIEWS:
        im = np.asarray(Image.open(os.path.join(LE.LEEGT, "render", "lee", v + ".png")).convert("RGBA")).astype(float)
        al = im[..., 3:4] / 255.0
        imgs[v] = im[..., :3] * al + G.BG * (1 - al)
    d = np.abs(imgs["side"] - G.BG).sum(2); thr = 40.0
    vs = np.arange(d.shape[0]); us = np.full(len(vs), np.nan)
    for k in vs:
        idx = np.flatnonzero(d[k, :1400] > thr)
        if len(idx) == 0: continue
        u = int(idx.max())
        us[k] = u + 0.5 + ((d[k, u] - thr) / max(d[k, u] - d[k, u + 1], 1e-6) if d[k, u] > thr >= d[k, u + 1] else 0.5)
    F._SIL["side"] = (vs, us, np.zeros(len(vs), bool)); F.PERSP_F = None
    cams0 = F.audit_cams(lab, C["mp"])
    cams = F.ba(lab, C["mp"], list(F.VIEWS), cams0, G.ba_opts(dict(avg2="1"), C["dm"]))["cams"]
    print("   Lee 中線點修正（新 Y − 舊 Y，mm）：", fixlog, flush=True)
    return dict(h="lee", imgs=imgs, cams=cams, cams_true=cams_true, lab=lab, sim=sim, mp=C["mp"], dm=C["dm"], bg=G.BG, cam_mode="ba", midfix=fixlog)


def get_case(h):
    if h == "leefix":
        os.environ["FM_CAM"] = "ba"
        return lee_case_fixed()
    if h == "lee":
        import face_more_lee as LE
        os.environ["FM_CAM"] = "ba"
        return LE.lee_case()
    os.environ["FM_CAM"] = "ba"
    return (_orig_gt_case or M.gt_case)(h)


def cmd_gt(a):
    st = a.get("set", "test")
    heads = a["heads"].split(",") if "heads" in a else (M.HEADS_TUNE if st == "tune" else M.HEADS_TEST if st == "test" else ["lee"] if st == "lee" else ["leefix"])
    vars_ = a.get("vars", "abs,sim,inner,innerrel").split(",")
    meths = a.get("methods", "pts,model,krig,ict").split(",")
    tag = a.get("tag", st)
    os.makedirs(OUT, exist_ok=True)
    import face_more_krig as KR
    import face_more_ict3dmm as IC
    Vm, Tm = M.model_mesh()
    P = json.load(open(os.path.join(M.FM, "out", "krig", "best.json")))
    ICO = dict(gate=20.0 if st not in ("lee", "leefix") else 40.0, sigw=1.0, sigsil=15.0, use_sil=True, nw=100, camref=True, gauge=True)
    res = {}
    t0 = time.time()
    for h in heads:
        case = get_case(h)
        cams_ba = case["cams"]
        C = M.ctx()
        for var in ["ba"] + vars_:
            if var == "ba":
                # 點深度工具原版（F.ba）：再跑一次拿點
                full = F.ba(case["lab"], C["mp"], list(F.VIEWS), F.audit_cams(case["lab"], C["mp"]), G.ba_opts(dict(avg2="1"), C["dm"]))
                names, X, cams = full["names"], full["X"], full["cams"]; extra = dict(gauge_rms=full["gauge"]["rms"])
            else:
                R = ba_inner(case["lab"], C["mp"], list(F.VIEWS), F.audit_cams(case["lab"], C["mp"]), G.ba_opts(dict(avg2="1"), C["dm"]), var)
                names, X, cams = R["names"], R["X"], R["cams"]; extra = dict(gauge_rms=R["gauge"]["rms"], inner=R["inner"], angles=R["angles"])
                save_cams(h, var, cams)
            cs = dict(case, cams=cams)
            row = dict(head=h, var=var, cam_deg=cam_err(cams, case["cams_true"], case["sim"]), **extra)
            row["ypr"] = {v: F.ypr(cams[v]["R"]) for v in cams}
            row["ypr_true"] = {v: F.ypr(case["cams_true"][v]["R"] @ case["sim"][1].T) for v in cams}
            if "pts" in meths:
                row["pts"] = point_rows(case, names, X)
            if "model" in meths and var == "ba":
                row["model"] = M.evaluate(Vm, Tm, cs, "model")
            if "krig" in meths:
                Vk, S, d, sd = KR.run_case(cs, Vm, Tm, P)
                row["krig"] = M.evaluate(Vk, Tm, cs, "krig")
            if "ict" in meths and var in ("ba", MAIN):
                fr = IC.fit(cs, **ICO)
                row["ict"] = M.evaluate(fr["V"], fr["T"], cs, "ict3dmm")
                M.save_mesh(os.path.join(OUT, "ict", "%s_%s.npz" % (h, var)), fr["V"], fr["T"], fr["TP"])
            res.setdefault(var, []).append(row)
            msg = "  %s %-9s 相機誤差 %s" % (h, var, " ".join("%.2f" % row["cam_deg"][v] for v in F.VIEWS))
            if "pts" in row:
                s = pt_summary([row["pts"]]); msg += " | 點 固定 %.2f/%.2f 中線 %.2f 偏Y %+.2f" % (s["fixed_med"], s["fixed_p90"], s["mid_rms"], s["bias_y"])
            for k in ("krig", "ict"):
                if k in row: msg += " | %s 固 %.2f/%.2f 中 %.2f 面 %.2f/%.2f 偏 %+.2f" % (k, row[k]["fixed_med"], row[k]["fixed_p90"], row[k]["mid_rms"], row[k]["surf_med"], row[k]["surf_p90"], row[k]["surf_bias"])
            print(msg + " (%.0f s)" % (time.time() - t0), flush=True)
            if a.get("diag"):
                print("      ypr 估 " + " ".join("%s(%.1f,%.1f,%.1f)" % (v, *row["ypr"][v]) for v in F.VIEWS) + " | 真 " + " ".join("%s(%.1f,%.1f,%.1f)" % (v, *row["ypr_true"][v]) for v in F.VIEWS))
    summ = {}
    for var, rows in res.items():
        S = dict(cam_deg=round(float(np.mean([np.mean(list(r["cam_deg"].values())) for r in rows])), 2))
        if "pts" in rows[0]: S["pts"] = pt_summary([r["pts"] for r in rows])
        for k in ("model", "krig", "ict"):
            if k in rows[0]: S[k] = M.summarize([r[k] for r in rows])
        summ[var] = S
        line = "%-9s 相機 %.2f°" % (var, S["cam_deg"])
        if "pts" in S: line += " | 點深度工具點 固定 %.2f/%.2f 中線 %.2f 偏Y %+.2f" % (S["pts"]["fixed_med"], S["pts"]["fixed_p90"], S["pts"]["mid_rms"], S["pts"]["bias_y"])
        print(line)
        for k in ("model", "krig", "ict"):
            if k in S: print("   " + M.fmt_row(k, S[k]))
    M.jsave(dict(summary=summ, rows=res), os.path.join(OUT, "eval_%s.json" % tag))


def cmd_hero(a):
    """主角：新相機（innerrel）→ 存相機檔、跟舊 r02 相機比、用新相機跑 krig 主角網格（MPFB 拓樸）"""
    import face_more_krig as KR
    import face_more_leveling as LV
    hc = M.hero_case()
    F.PH = M.HERO
    F._SIL["side"] = F.side_silhouette(); F.PERSP_F = None
    cams0 = F.audit_cams(hc["lab"], hc["mp"])
    out = {}
    for var in ("abs", MAIN):
        R = ba_inner(hc["lab"], hc["mp"], list(F.VIEWS), cams0, dict(dm=hc["dm"]), var)
        save_cams("hero", var, R["cams"])
        out[var] = R
    lines = ["主角：自由網＋內約束（%s）vs 點深度工具式絕對先驗（abs）" % MAIN]
    for v in F.VIEWS:
        a0 = F.ypr(hc["cams"][v]["R"]); a1 = F.ypr(out[MAIN]["cams"][v]["R"]); a2 = F.ypr(out["abs"]["cams"][v]["R"])
        lines.append("  %-5s yaw/pitch/roll  r02 %6.1f %5.1f %5.1f | abs %6.1f %5.1f %5.1f | inner %6.1f %5.1f %5.1f | s %.3f→%.3f" % (
            v, *a0, *a2, *a1, hc["cams"][v]["s"], out[MAIN]["cams"][v]["s"]))
    ia = {n: i for i, n in enumerate(out["abs"]["names"])}
    lines.append("每點 ΔY（inner − abs，mm）：" + "　".join("%s %+.1f" % (n, out[MAIN]["X"][i, 1] - out["abs"]["X"][ia[n], 1])
                                                          for i, n in enumerate(out[MAIN]["names"]) if n in ia))
    P = json.load(open(os.path.join(M.FM, "out", "krig", "best.json")))
    Vt, Tt = M.hero_head_mesh()
    cs = dict(hc, cams=out[MAIN]["cams"])
    V, S, d, sd = KR.run_case(cs, Vt, Tt, P)
    M.save_mesh(os.path.join(OUT, "hero_krig_inner.npz"), V, Tt)
    cs0 = dict(hc)
    V0, S0, d0, sd0 = KR.run_case(cs0, Vt, Tt, P)
    dd = V[:, 1] - V0[:, 1]
    lines.append("krig 主角網格：新相機 vs 舊 r02 相機 ΔY 中位 %.2f、P90 %.2f、最大 %.2f mm" % (np.median(np.abs(dd)), np.quantile(np.abs(dd), .9), np.abs(dd).max()))
    txt = "\n".join(lines); print(txt)
    open(os.path.join(OUT, "hero.txt"), "w", encoding="utf-8").write(txt + "\n")
    # GLB：沿用 leveling 的寫法（只改頭頸頂點位置），輸出檔名改成本 key
    LV.OUT = OUT
    LV.write_hero_glb(Vt, V)
    src = os.path.join(OUT, "01-hero_leveling.glb"); dst = os.path.join(OUT, "01-hero_inner-datum.glb")
    if os.path.exists(src): os.replace(src, dst); print("改名 →", dst)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "gt"
    a = {}; k = 2
    while k < len(sys.argv):
        if sys.argv[k].startswith("--"): a[sys.argv[k][2:]] = sys.argv[k + 1]; k += 2
        else: k += 1
    if cmd == "gt": cmd_gt(a)
    elif cmd == "hero": cmd_hero(a)
    elif cmd in ("figs", "skin"):
        import face_more_b8_figs as B8
        getattr(B8, "id_" + cmd)(a)
