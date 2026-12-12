# 方法 vce-joint：方差分量估計（VCE，Helmert／Förstner）聯合平差 —— 大地測量把不同種類的觀測（測角、測距、GNSS）一起平差，
#   每一組觀測的權重（σ²）不是人工給，而是從平差後的殘差和「多餘觀測數」（redundancy）反覆估出來。
#   套到臉：
#     未知數：模板（ICT 中性臉，MIT）臉部位移 = Σ c_k·φ_k，φ_k＝臉部區網格 Laplacian 特徵向量（低頻→高頻）× 邊緣淡出，xyz 各一組
#             （預設 67 個特徵向量 × 3 ＝ 201 個係數）＋每張照片的相機微調（6 個，弱先驗；頭的姿勢固定當基準，同 ict3dmm）。
#     觀測群組（每一組一個未知的 σ²）：
#       lm_front／lm_q34L／lm_q34R／lm_side：每張照片的標點（具名點，對到模板頂點）；
#       sil_front／sil_q34L／sil_q34R：每張照片的剪影列極值（網格投影最外點 vs 照片剪影邊）；
#       sil_side：側面剪影的臉那一邊＝側面剖面；
#       prior：位移係數的先驗（c_k ~ 0），它的 σ² 也一起估 ＝ 平滑量由資料決定。
#     迭代：Gauss-Newton 最小平方（固定權）→ 每組 σ²_new = σ²·(vᵀPv)_g / r_g（r_g＝該組多餘觀測數 = n_g − tr(N⁻¹N_g)）→ 收斂。
#     輸出各組 σ：看得出「哪一張照片、哪一種觀測不可信」。
#   評分：face_more_gt.evaluate（FM_CAM=ba、不做 ICP），驗收組 v01～v04。
# 用法（DGX face-more 容器）：
#   python -X utf8 /fm/src/face_more_vce-joint.py gt --set tune|test [--opts k=v,...] [--tag x]
#   python -X utf8 /fm/src/face_more_vce-joint.py hero [--opts ...]
import os, sys, json, math, time
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl
import scipy.sparse.csgraph  # noqa: F401
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M            # noqa: E402
import face_pointdepth as F         # noqa: E402
import face_more_ict3dmm as I       # noqa: E402

KEY = "vce-joint"
OUT = os.path.join(M.FM, "out", KEY)
DEF = dict(neig=67, taper=15.0, iters=12, outer=8, vce=1, sig_lm=7.6, sig_sil=3.0, sig_pri=3.0, gate=40.0,
           sig_rot=0.05, sig_ls=0.03, sig_t=20.0, camref=1, gauge=1, fix_pri=0, zlo=-25.0, zhi=50.0, xmax=75.0, minvar=0.05,
           kref=8.0, pexp=1.0, notragus=1, acorr=0, ictb=0)
# 先驗：係數 k 的 σ ∝ 1/(1+λ_k/λ_kref)^pexp（高頻模態壓得比較緊＝平滑先驗；整體大小 σ_pri 由 VCE 估）
_B = {}


def basis(o):
    """臉部區 Laplacian 特徵向量（均勻圖 Laplacian，臉部區子網格），乘邊緣淡出 → Φ（K×N×3，xyz 各一組）"""
    key = (int(o["neig"]), o["taper"], o["zlo"], o["zhi"], o["xmax"])
    if key in _B: return _B[key]
    Bd = I.basis(); N, T, TP, lm = Bd["N"], Bd["T"], Bd["TP"], Bd["lm"]
    Ts = T[np.isin(TP, ["face", "head"])]
    sk = np.unique(Ts)
    Nn = M.vert_normals(N, Ts)
    chin = N[lm[8], 2]; eye = N[lm[[36, 39, 42, 45]], 2].mean()
    inreg = np.zeros(len(N), bool)
    inreg[sk] = (N[sk, 2] > chin + o["zlo"]) & (N[sk, 2] < eye + o["zhi"]) & (np.abs(N[sk, 0]) < o["xmax"]) & (Nn[sk, 1] > -0.2)
    # 子網格的圖 Laplacian
    idx = np.flatnonzero(inreg); mp = -np.ones(len(N), int); mp[idx] = np.arange(len(idx))
    E = np.vstack([Ts[:, [0, 1]], Ts[:, [1, 2]], Ts[:, [2, 0]]])
    E = E[(mp[E[:, 0]] >= 0) & (mp[E[:, 1]] >= 0)]
    a, b = mp[E[:, 0]], mp[E[:, 1]]
    n = len(idx)
    W = sp.coo_matrix((np.ones(2 * len(a)), (np.r_[a, b], np.r_[b, a])), shape=(n, n)).tocsr(); W.data[:] = 1.0
    # 只留最大連通區（小島會變成振幅很大的零特徵值模態）
    ncc, lab = sp.csgraph.connected_components(W, directed=False)
    if ncc > 1:
        keep = lab == np.argmax(np.bincount(lab))
        inreg[idx[~keep]] = False
        idx = idx[keep]; W = W[keep][:, keep]; n = len(idx)
    deg = np.asarray(W.sum(1)).ravel()
    L = sp.diags(deg) - W
    K = int(o["neig"])
    vals, vecs = spl.eigsh(L + 1e-8 * sp.eye(n), k=K, sigma=-1e-3, which="LM")
    order = np.argsort(vals); vals, vecs = vals[order], vecs[:, order]
    # 邊緣淡出：到區外頂點的距離
    from scipy.spatial import cKDTree
    out_v = np.setdiff1d(sk, idx)
    dist = cKDTree(N[out_v]).query(N[idx])[0]
    tp = np.clip(dist / o["taper"], 0, 1); tp = tp * tp * (3 - 2 * tp)
    phi = vecs * tp[:, None]
    phi /= np.sqrt((phi ** 2).mean(0))[None]           # 每個基底在區內 RMS = 1 mm
    B = np.zeros((3 * K, len(N), 3), np.float32)
    for k in range(K):
        for d in range(3):
            B[3 * k + d, idx, d] = phi[:, k]
    _B[key] = dict(B=B, vals=vals, idx=idx, tp=tp)
    return _B[key]


def fit(case, o, verbose=False):
    Bd = I.basis(); N, T, TP, lm = Bd["N"], Bd["T"], Bd["TP"], Bd["lm"]
    Bs = basis(o); B = Bs["B"].astype(float)
    KI = 0
    if o.get("ictb", 0) == 1:      # 除錯：只用 ICT 身分基底（應該重現 ict3dmm）
        B = Bd["B"][:100].astype(float); KI = 100
    elif o.get("ictb", 0) == 2:    # 兩層：ICT 身分 100 個（先驗 N(0,1) 固定）＋臉部 Laplacian 模態（先驗 σ 由 VCE 估）
        B = np.concatenate([Bd["B"][:100].astype(float), B]); KI = 100
    K = len(B)
    cams0 = case["cams"]; mp = case["mp"]["points"]
    VW = list(F.VIEWS)
    camref = bool(o["camref"])
    E = M.mesh_edges(T[(TP == "face") | (TP == "head")])
    gn = [n for n in F.GAUGE if n in mp and (n in I.LMK)]
    A = np.array([N[lm[I.LMK[n]]] for n in gn]); Bm = np.array([mp[n]["xyz"] for n in gn])
    s0, R0, t0 = F.umeyama(A, Bm)
    tg = I.lm_targets(case["lab"], lm)
    if o.get("notragus", 1):      # ICT 的 tragus 對應是 iBUG 下顎輪廓 0／16 號（不是真的耳屏）：自由變形時會把臉側拉歪 → 不用
        bad = {lm[I.LMK["tragus_R"]], lm[I.LMK["tragus_L"]]}
        tg = [t for t in tg if not (len(t[1]) == 1 and t[1][0] in bad)]
    ext = {v: M.row_extremes(M.silhouette_mask(case["imgs"][v], case["bg"])) for v in VW}
    NP = K + (6 * len(VW) if camref else 0); iC = K
    lam_ = np.repeat(Bs["vals"], 3); fw = (1 + lam_ / max(Bs["vals"][int(o["kref"])], 1e-9)) ** o["pexp"]
    fw = np.r_[np.ones(KI), fw][:K]
    groups = ["lm_" + v for v in VW] + ["sil_" + v for v in VW] + ["prior"]
    sig2 = {g: (o["sig_lm"] ** 2 if g.startswith("lm") else o["sig_sil"] ** 2 if g.startswith("sil") else o["sig_pri"] ** 2) for g in groups}

    def unpack(p):
        c = p[:K]; cams = {}
        for j, v in enumerate(VW):
            cc = cams0[v]
            if camref:
                q = p[iC + 6 * j: iC + 6 * j + 6]
                cams[v] = dict(R=cc["R"] @ F.rod(q[:3]), s=cc["s"] * math.exp(q[3]), t=cc["t"] + q[4:6])
            else:
                cams[v] = cc
        return c, cams

    def jac(c, ax, Bp, X, j):
        out = np.zeros(NP)
        g = c["s"] * c["R"][ax]
        out[:K] = s0 * (Bp @ R0.T) @ g
        if camref:
            Xc = X - F.C0
            out[iC + 6 * j: iC + 6 * j + 3] = -c["s"] * (c["R"][ax] @ I.skew(Xc))
            out[iC + 6 * j + 3] = c["s"] * (c["R"][ax] @ Xc)
            out[iC + 6 * j + 4 + ax] = 1.0
        return out

    def residuals(p, want_J=True):
        """回傳未加權殘差 r（單位：px 或係數），群組標籤，J（未加權）"""
        cvec, cams = unpack(p)
        V = N + np.tensordot(cvec, B, 1); X = s0 * V @ R0.T + t0
        rows, J, grp = [], [], []
        for (v, vid, u0, v0, su, sv) in tg:
            c = cams[v]; j = VW.index(v)
            P = X[vid].mean(0); Bp = B[:, vid].mean(1)
            uv = M.project(c, P)[0]
            for ax, (obs, sg) in enumerate(((u0, su), (v0, sv))):
                if sg >= 1e3: continue
                rows.append((uv[ax] - obs) * (7.6 / sg)); grp.append("lm_" + v)       # 標點自己的 σ 比例保留（7.6 px 為 1）
                if want_J: J.append(jac(c, ax, Bp, P, j) * (7.6 / sg))
        for j, v in enumerate(VW):
            c = cams[v]; uv_all = M.project(c, X)
            L_, R_ = ext[v]
            eyez = X[lm[[36, 39, 42, 45]]].mean(0); chin = X[lm[8]]; ala = X[lm[[31, 35]]].mean(0)
            vtop_side = M.project(c, eyez + np.array([0, 0, 20.0]))[0][1]
            v_eye = M.project(c, eyez)[0][1]; v_ala = M.project(c, ala)[0][1]; v_chin = M.project(c, chin)[0][1]
            fs = 1 if (c["R"][0] @ np.array([0, 1.0, 0])) > 0 else -1
            if v == "side": spec = [(fs, vtop_side, v_chin)]
            elif v == "front": spec = [(+1, v_ala, v_chin), (-1, v_ala, v_chin)]
            else: spec = [(fs, v_eye, v_chin)]
            for sgn, va, vb in spec:
                rr_ = np.arange(math.ceil(min(va, vb)), math.floor(max(va, vb)), 2.0)
                arr = R_ if sgn > 0 else L_
                for (rr, um, ia, ib, lm_) in M.mesh_row_extreme(uv_all, E, rr_, sgn):
                    k = int(rr)
                    if k < 0 or k >= len(arr) or not np.isfinite(arr[k]): continue
                    u_img = arr[k]
                    if u_img <= 1 or u_img >= len(arr) - 1: continue
                    if abs(um - u_img) > o["gate"]: continue
                    rows.append(um - u_img); grp.append("sil_" + v)
                    if want_J:
                        Bp = (1 - lm_) * B[:, ia] + lm_ * B[:, ib]; P = (1 - lm_) * X[ia] + lm_ * X[ib]
                        J.append(jac(c, 0, Bp, P, j))
        rows.extend(list(cvec * fw)); grp.extend(["prior_ict"] * KI + ["prior"] * (K - KI))
        if want_J:
            for k in range(K):
                e = np.zeros(NP); e[k] = fw[k]; J.append(e)
        # 相機先驗（固定權，不參加 VCE）
        if camref:
            for j in range(len(VW)):
                q = p[iC + 6 * j: iC + 6 * j + 6]
                for qi, sg in enumerate((o["sig_rot"],) * 3 + (o["sig_ls"],) + (o["sig_t"],) * 2):
                    rows.append(q[qi] / sg); grp.append("cam")
                    if want_J:
                        e = np.zeros(NP); e[iC + 6 * j + qi] = 1.0 / sg; J.append(e)
        return np.array(rows), np.array(grp), (np.array(J) if want_J else None)

    infl = {g: 1.0 for g in groups}       # 自相關膨脹係數：剪影一列接一列的殘差高度相關（相機誤差整條帶著走），有效觀測數 n/infl

    def wvec(grp):
        return np.array([1.0 if g in ("cam", "prior_ict") else 1.0 / math.sqrt(sig2[g] * infl[g]) for g in grp])

    def acorr_infl(rg, kmax=40):
        rg = rg - rg.mean(); d = float(rg @ rg)
        if len(rg) < 8 or d <= 0: return 1.0
        tot = 0.0
        for k in range(1, min(kmax, len(rg) // 3)):
            rho = float(rg[:-k] @ rg[k:]) / d
            if rho < 0.05: break
            tot += rho
        return max(1.0, 1 + 2 * tot)

    p = np.zeros(NP); hist = []
    for outer in range(int(o["outer"]) if o["vce"] else 1):
        lam = 1e-3
        for it in range(int(o["iters"])):
            r, grp, J = residuals(p)
            w = wvec(grp); rw = r * w; Jw = J * w[:, None]
            e0 = float(rw @ rw)
            H = Jw.T @ Jw; g = Jw.T @ rw
            while True:
                d = -np.linalg.solve(H + lam * np.diag(np.diag(H) + 1e-9), g)
                r1, grp1, _ = residuals(p + d, want_J=False)
                e1 = float(((r1 * wvec(grp1)) ** 2).sum())
                if e1 < e0 or lam > 1e6: break
                lam *= 4
            if e1 < e0: p = p + d; lam = max(lam / 3, 1e-6)
            if abs(e0 - e1) < 1e-4 * e0 and it > 3: break
        # VCE：每組 σ² 重估
        r, grp, J = residuals(p)
        w = wvec(grp); Jw = J * w[:, None]
        Ninv = np.linalg.inv(Jw.T @ Jw + 1e-9 * np.eye(NP))
        st = {}
        for gname in groups:
            m = grp == gname
            if m.sum() == 0: continue
            Jg = Jw[m]
            red = float(m.sum() - np.einsum("ij,jk,ik->", Jg, Ninv, Jg))
            vpv = float(((r[m] * w[m]) ** 2).sum())
            eff = sig2[gname] * infl[gname] * vpv / max(red, 1e-3)     # σ²_eff＝σ²·infl 的新估值
            if o.get("acorr", 0) and gname.startswith("sil"):
                infl[gname] = acorr_infl(r[m])
            new = eff / infl[gname]
            st[gname] = dict(n=int(m.sum()), red=round(red, 1), infl=round(infl[gname], 1), sigma=round(math.sqrt(sig2[gname]), 3), sigma_new=round(math.sqrt(max(new, 0)), 3))
            if o["vce"] and not (gname == "prior" and o["fix_pri"]):
                sig2[gname] = max(new, o["minvar"])
        hist.append(dict(outer=outer, groups=st))
        if verbose: print(outer, {k: (v["sigma_new"], v["red"]) for k, v in st.items()}, flush=True)
        if outer > 0 and all(abs(v["sigma_new"] / max(v["sigma"], 1e-6) - 1) < 0.02 for v in st.values()): break
    cvec, cams = unpack(p)
    X = s0 * (N + np.tensordot(cvec, B, 1)) @ R0.T + t0
    if o["gauge"]:
        Ag = np.array([X[lm[I.LMK[n]]] for n in gn])
        sg_, Rg, tg_ = F.umeyama(Ag, Bm)
        X = (sg_ * (Rg @ X.T)).T + tg_
    return dict(V=X, T=T, Tall=T, TP=TP, c=cvec, cams=cams, sig={g: round(math.sqrt(s), 3) for g, s in sig2.items()},
                infl={g: round(v, 1) for g, v in infl.items()}, hist=hist)


def parse_opts(s):
    o = dict(DEF)
    for kv in (s or "").split(","):
        if "=" in kv:
            k, v = kv.split("=", 1); o[k] = float(v)
    return o


def run_gt_head(args):
    h, o = args
    t0 = time.time()
    case = M.gt_case(h)
    res = fit(case, o)
    ev = M.evaluate(res["V"], res["T"], case, KEY)
    ev["sig"] = res["sig"]; ev["infl"] = res["infl"]; ev["secs"] = round(time.time() - t0, 1); ev["vce_hist"] = res["hist"]
    return h, ev, res


def cmd_gt(a):
    from multiprocessing import Pool
    o = parse_opts(a.get("opts", "")); st = a.get("set", "tune"); tag = a.get("tag", "r")
    heads = a["heads"].split(",") if a.get("heads") else (M.HEADS_TUNE if st == "tune" else M.HEADS_TEST)
    os.makedirs(os.path.join(OUT, "gt"), exist_ok=True)
    basis(o)
    rows = []
    with Pool(int(a.get("procs", 4))) as pool:
        for h, ev, res in pool.imap(run_gt_head, [(h, o) for h in heads]):
            rows.append(ev)
            print("  %s 固定 %.2f/%.2f 中線 %.2f 面 %.2f/%.2f/%.2f 偏 %+.2f  σ %s (%ss)" % (
                h, ev["fixed_med"], ev["fixed_p90"], ev["mid_rms"], ev["surf_med"], ev["surf_p90"], ev["surf_rms"], ev["surf_bias"],
                json.dumps(ev["sig"], ensure_ascii=False), ev["secs"]), flush=True)
            if a.get("save") == "1":
                M.save_mesh(os.path.join(OUT, "gt", "%s_%s.npz" % (tag, h)), res["V"], res["T"])
    s = M.summarize(rows)
    sg = {g: round(float(np.mean([r["sig"][g] for r in rows])), 3) for g in rows[0]["sig"]}
    print(M.fmt_row(tag, s), "平均 σ", json.dumps(sg, ensure_ascii=False), flush=True)
    M.jsave(dict(tag=tag, set=st, opts=o, summary=s, sig_mean=sg, rows=rows), os.path.join(OUT, "gt_%s_%s.json" % (tag, st)))


def cmd_lee(a):
    """LeePerrySmith 掃描頭（不在 ICT 空間）：用到 ICT 基底的設定一定要看這個"""
    import importlib.util
    spx = importlib.util.spec_from_file_location("lee", os.path.join(os.path.dirname(os.path.abspath(__file__)), "face_more_lee.py"))
    LE = importlib.util.module_from_spec(spx); spx.loader.exec_module(LE)
    case = LE.lee_case(); out = {}
    Vm, Tm = M.model_mesh(); out["model"] = M.evaluate(Vm, Tm, case, "m00")
    for c in a.get("opts", "").split(";"):
        o = parse_opts(c); res = fit(case, o)
        r = M.evaluate(res["V"], res["T"], case, c); r["sig"] = res["sig"]; out[c] = r
        M.save_mesh(os.path.join(OUT, "lee_%s.npz" % c.replace(",", "_").replace("=", "")), res["V"], res["T"])
    for k, r in out.items():
        print(M.fmt_row(k[:40], r), r.get("sig", ""), flush=True)
    M.jsave(out, os.path.join(OUT, "lee_eval.json"))


def cmd_hero(a):
    o = parse_opts(a.get("opts", ""))
    case = M.hero_case()
    o = dict(o, gauge=1)
    res = fit(case, o, verbose=True)
    M.save_mesh(os.path.join(OUT, "hero.npz"), res["V"], res["Tall"], res["TP"])
    M.jsave(dict(sig=res["sig"], hist=res["hist"], opts=o, c=res["c"]), os.path.join(OUT, "hero_fit.json"))
    print("hero σ", res["sig"])


def parse(argv):
    a = {}; it = iter(argv)
    for k in it:
        if k.startswith("--"): a[k[2:]] = next(it)
    return a


if __name__ == "__main__":
    cmd = sys.argv[1]; a = parse(sys.argv[2:])
    dict(gt=cmd_gt, hero=cmd_hero, lee=cmd_lee)[cmd](a)
