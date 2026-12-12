# 方法 ict3dmm：ICT-FaceKit 3DMM（MIT 授權）身分係數擬合 —— 純數學最佳化，不用任何神經網路
#   形狀 V(w) = 中性臉 + Σ w_k·身分模態_k（100 個，w ~ N(0,1)）；頭的姿勢＝相似變換（縮放、旋轉、平移）。
#   資料項（全部是照片上量得到的 2D 量，弱透視相機）：
#     1) 特徵點：標點（眼角、嘴角、唇峰、鼻翼、耳屏、耳垂、sn、nasion、prn、sto、me）對 ICT 的 iBUG 頂點，σ＝標點的 σ；
#     2) 剪影：每張照片逐列比「網格投影的最外點」跟「照片剪影邊」：側面＝臉那一邊（眉上 20 mm～下巴），
#        正面＝左右兩邊（鼻翼高～下巴，避開耳朵與頭髮），3/4＝臉那一邊（眼睛高～下巴）；σ_sil；
#     3) 先驗：w_k / σ_w。
#   解法：Gauss-Newton＋阻尼，每一輪重新找每列的最外頂點（輪廓生成點）。
#   ★ 標準答案頭本身就是 ICT 身分空間抽出來的 → ICT 擬合在 ICT 頭上偏樂觀；所以另外用 LeePerrySmith 掃描頭驗（face_more_lee.py）。
# 用法（DGX face-more 容器）：
#   python -X utf8 /fm/src/face_more_ict3dmm.py gt [--set tune|test|all] [--sigw 1] [--sigsil 3] [--sil 1] [--tag _x]
#   python -X utf8 /fm/src/face_more_ict3dmm.py hero
import os, sys, time, json, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M
import face_pointdepth as F
import face_pointdepth_gt as G

OUT = os.path.join(M.FM, "out", "ict3dmm")
ICT = "/gt/ict/FaceXModel"
LMK = dict(eye_out_R=36, eye_in_R=39, eye_in_L=42, eye_out_L=45, mouth_R=48, mouth_L=54, lip_peak_R=50, lip_peak_L=52,
           ala_R=31, ala_L=35, tragus_R=0, tragus_L=16, sn=33, nasion=27, prn=30, me=8)
EARV = dict(ear_bot_R=7447, ear_bot_L=6720)
_B = {}


def basis():
    """→ N（中性，英雄座標 mm，未放位置）、B（K×N×3）、T、TP、lm（68 個 iBUG 頂點編號）"""
    if _B: return _B
    cache = os.path.join(M.FM, "ict_basis.npz")
    if os.path.exists(cache):
        D = np.load(cache, allow_pickle=False)
        _B.update(N=D["N"].astype(float), B=D["B"].astype(float), T=D["T"], TP=D["TP"], lm=D["lm"])
        return _B
    neu = G.read_obj_v(os.path.join(ICT, "generic_neutral_mesh.obj"))
    polys = G.read_obj_f(os.path.join(ICT, "generic_neutral_mesh.obj"))
    T, TP = G.tri_parts(polys)
    lm = np.array(json.load(open(os.path.join(ICT, "vertex_indices.json")))["idx_to_landmark_verts"])
    ids = sorted(f for f in os.listdir(ICT) if f.startswith("identity"))
    B = np.stack([G.to_hero(G.read_obj_v(os.path.join(ICT, f))) - G.to_hero(neu) for f in ids])
    N = G.to_hero(neu)
    np.savez_compressed(cache, N=N.astype(np.float32), B=B.astype(np.float32), T=T, TP=TP, lm=lm)
    _B.update(N=N, B=B, T=T, TP=TP, lm=lm)
    return _B


def rod(w):
    return F.rod(w)


def skew(v):
    return np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])


def lm_targets(lab, lm):
    """標點 → [(view, vid（或兩個平均）, u, v, σu, σv)]"""
    out = []
    for n, p in lab["points"].items():
        if n in LMK: vid = [lm[LMK[n]]]
        elif n in EARV: vid = [EARV[n]]
        elif n == "sto": vid = [lm[62], lm[66]]
        else: continue
        for v, o in p["obs"].items():
            if o is None: continue
            out.append((v, vid, o[0], o[1], o[2], o[3]))
    return out


def fit(case, sigw=1.0, sigsil=3.0, use_sil=True, iters=30, verbose=False, nw=100, camref=True, sig_rot=0.05, sig_ls=0.03, sig_t=20.0, gauge=True, gate=40.0):
    """camref：相機也一起微調（標點雜訊解出的相機有 1～2° 誤差，剪影會把相機誤差當成臉形）；此時頭的姿勢固定當基準，
    相機變化加弱先驗（旋轉 σ 0.05 rad、縮放 3%、平移 20 px）。gauge：解完用穩定點相似對齊到模型點（跟點深度工具一樣）。"""
    Bd = basis(); N, B, T, TP, lm = Bd["N"], Bd["B"][:nw], Bd["T"], Bd["TP"], Bd["lm"]
    K = len(B)
    cams0 = case["cams"]; mp = case["mp"]["points"]
    VW = list(F.VIEWS)
    E = M.mesh_edges(T[(TP == "face") | (TP == "head")])
    gn = [n for n in F.GAUGE if n in mp and (n in LMK)]
    A = np.array([N[lm[LMK[n]]] for n in gn]); Bm = np.array([mp[n]["xyz"] for n in gn])
    s0, R0, t0 = F.umeyama(A, Bm)
    tg = lm_targets(case["lab"], lm)
    ext = {}
    if use_sil:
        for v in VW:
            ext[v] = M.row_extremes(M.silhouette_mask(case["imgs"][v], case["bg"]))
    NP = K + 7 + (6 * len(VW) if camref else 0)
    iH = K; iC = K + 7

    def unpack(p):
        w = p[:K]; Rh = R0 @ rod(p[iH:iH + 3]); sh = s0 * math.exp(p[iH + 3]); th = t0 + p[iH + 4:iH + 7]
        cams = {}
        for j, v in enumerate(VW):
            c = cams0[v]
            if camref:
                q = p[iC + 6 * j: iC + 6 * j + 6]
                cams[v] = dict(R=c["R"] @ rod(q[:3]), s=c["s"] * math.exp(q[3]), t=c["t"] + q[4:6])
            else:
                cams[v] = c
        return w, Rh, sh, th, cams

    def pt_jac(c, ax, sh, Rh, Vp, Bp, X, j):
        """一個觀測（照片 j 的 ax 軸）對全部參數的導數"""
        out = np.zeros(NP)
        g = c["s"] * c["R"][ax]
        out[:K] = (sh * (Bp @ Rh.T)) @ g
        if not camref:
            out[iH:iH + 3] = -sh * (g @ Rh @ skew(Vp)); out[iH + 3] = g @ (sh * Rh @ Vp); out[iH + 4:iH + 7] = g
        else:
            Xc = X - F.C0
            out[iC + 6 * j: iC + 6 * j + 3] = -c["s"] * (c["R"][ax] @ skew(Xc))
            out[iC + 6 * j + 3] = c["s"] * (c["R"][ax] @ Xc)
            out[iC + 6 * j + 4 + ax] = 1.0
        return out

    def residuals(p, want_J=True):
        w, Rh, sh, th, cams = unpack(p)
        V = N + np.tensordot(w, B, 1); X = sh * V @ Rh.T + th
        rows, J = [], []
        nsil = 0
        for (v, vid, u0, v0, su, sv) in tg:
            c = cams[v]; j = VW.index(v)
            P = X[vid].mean(0); Vp = V[vid].mean(0); Bp = B[:, vid].mean(1)
            uv = M.project(c, P)[0]
            for ax, (obs, sg) in enumerate(((u0, su), (v0, sv))):
                if sg >= 1e3: continue
                rows.append((uv[ax] - obs) / sg)
                if want_J: J.append(pt_jac(c, ax, sh, Rh, Vp, Bp, P, j) / sg)
        if use_sil:
            for j, v in enumerate(VW):
                c = cams[v]; uv_all = M.project(c, X)
                L_, R_ = ext[v]
                eyez = X[lm[[36, 39, 42, 45]]].mean(0); chin = X[lm[8]]; ala = X[lm[[31, 35]]].mean(0)
                vtop_side = M.project(c, eyez + np.array([0, 0, 20.0]))[0][1]
                v_eye = M.project(c, eyez)[0][1]; v_ala = M.project(c, ala)[0][1]; v_chin = M.project(c, chin)[0][1]
                fs = 1 if (c["R"][0] @ np.array([0, 1.0, 0])) > 0 else -1          # 臉朝前（+Y）投到畫面哪一邊
                if v == "side": spec = [(fs, vtop_side, v_chin)]
                elif v == "front": spec = [(+1, v_ala, v_chin), (-1, v_ala, v_chin)]
                else: spec = [(fs, v_eye, v_chin)]
                for sgn, va, vb in spec:
                    rows_ = np.arange(math.ceil(min(va, vb)), math.floor(max(va, vb)), 2.0)
                    arr = R_ if sgn > 0 else L_
                    for (rr, um, ia, ib, lm_) in M.mesh_row_extreme(uv_all, E, rows_, sgn):
                        k = int(rr)
                        if k < 0 or k >= len(arr) or not np.isfinite(arr[k]): continue
                        u_img = arr[k]
                        if u_img <= 1 or u_img >= len(arr) - 1: continue
                        if abs(um - u_img) > gate: continue          # 截尾：照片剪影是頭髮、衣領、肩膀那幾列（差太多）不用
                        rows.append((um - u_img) / sigsil); nsil += 1
                        if want_J:
                            Bp = (1 - lm_) * B[:, ia] + lm_ * B[:, ib]; Vp = (1 - lm_) * V[ia] + lm_ * V[ib]
                            P = (1 - lm_) * X[ia] + lm_ * X[ib]
                            J.append(pt_jac(c, 0, sh, Rh, Vp, Bp, P, j) / sigsil)
        # 先驗：身分係數、相機變化
        pri = list(p[:K] / sigw)
        if camref:
            for j in range(len(VW)):
                q = p[iC + 6 * j: iC + 6 * j + 6]
                pri += list(q[:3] / sig_rot) + [q[3] / sig_ls] + list(q[4:6] / sig_t)
        rows.extend(pri)
        if want_J:
            for k in range(K):
                e = np.zeros(NP); e[k] = 1.0 / sigw; J.append(e)
            if camref:
                for j in range(len(VW)):
                    for q, sg in enumerate((sig_rot,) * 3 + (sig_ls,) + (sig_t,) * 2):
                        e = np.zeros(NP); e[iC + 6 * j + q] = 1.0 / sg; J.append(e)
        return np.array(rows), (np.array(J) if want_J else None), nsil

    p = np.zeros(NP); lam = 1e-3; hist = []
    free = np.ones(NP, bool)
    if camref: free[iH:iH + 7] = False            # 頭的姿勢固定（基準），相機可動
    for it in range(iters):
        r, J, nsil = residuals(p)
        e0 = float(r @ r)
        Jf = J[:, free]; H = Jf.T @ Jf; g = Jf.T @ r
        while True:
            d = np.zeros(NP); d[free] = -np.linalg.solve(H + lam * np.diag(np.diag(H) + 1e-9), g)
            # 旋轉參數是「在目前值上再轉 δ」：這裡用加法近似（δ 很小）
            r1, _, _ = residuals(p + d, want_J=False)
            if r1 @ r1 < e0 or lam > 1e6: break
            lam *= 4
        if r1 @ r1 < e0:
            p = p + d; lam = max(lam / 3, 1e-6)
        hist.append(dict(it=it, cost=round(float(r1 @ r1), 2), nsil=nsil, wnorm=round(float(np.linalg.norm(p[:K])), 2)))
        if verbose: print(hist[-1], flush=True)
        if abs(e0 - r1 @ r1) < 1e-4 * e0 and it > 4: break
    w, Rh, sh, th, cams = unpack(p)
    X = sh * (N + np.tensordot(w, B, 1)) @ Rh.T + th
    if gauge:
        Ag = np.array([X[lm[LMK[n]]] for n in gn])
        sg_, Rg, tg_ = F.umeyama(Ag, Bm)
        X = (sg_ * (Rg @ X.T)).T + tg_
    return dict(V=X, T=T, TP=TP, w=w, s=sh, R=Rh, t=th, cams=cams, hist=hist)


def run_gt(heads, opts, tag):
    rows, t0 = [], time.time()
    for h in heads:
        case = M.gt_case(h)
        o = dict(opts)
        if case.get("cam_mode") == "true": o["gauge"] = False          # 真相機時真值沒有對齊到模型 → 結果也不能再對齊到模型
        res = fit(case, **o)
        r = M.evaluate(res["V"], res["T"], case, "ict3dmm")
        # 係數有多接近真值（只當參考：真值頭就是 ICT 空間）
        C = M.ctx(); wt = np.array(C["truth"]["heads"][h]["weights"])
        r["w_corr"] = float(np.corrcoef(wt[:len(res["w"])], res["w"])[0, 1])
        rows.append(r)
        print("  %s 固定 %.2f/%.2f 中線 %.2f 面 %.2f/%.2f/%.2f 偏 %+.2f  係數相關 %.2f 輪 %d (%.0f s)" % (
            h, r["fixed_med"], r["fixed_p90"], r["mid_rms"], r["surf_med"], r["surf_p90"], r["surf_rms"], r["surf_bias"], r["w_corr"],
            len(res["hist"]), time.time() - t0), flush=True)
        if h in ("t01", "v01"):
            M.save_mesh(os.path.join(OUT, "gt_%s%s.npz" % (h, tag)), res["V"], res["T"], res["TP"])
    s = M.summarize(rows)
    print(M.fmt_row("ict3dmm" + tag, s))
    M.jsave(dict(rows=rows, summary=s, opts=opts), os.path.join(OUT, "eval%s.json" % tag))


def run_hero(opts):
    case = M.hero_case()
    opts = dict(opts, gauge=True)         # 相機微調會整組轉 8～10°（等於頭的姿勢基準不同）→ 解完用穩定點相似對齊回主角模型座標，算圖才不會點頭
    res = fit(case, verbose=True, **opts)
    M.save_mesh(os.path.join(OUT, "hero.npz"), res["V"], res["T"], res["TP"])
    Bd0 = basis()
    M.jsave(dict(w=res["w"], s=res["s"], R=res["R"], t=res["t"], hist=res["hist"], opts=opts, lm=Bd0["lm"],
                 lmk=LMK, earv=EARV, cams={v: F.cam_json(c) for v, c in case["cams"].items()},
                 cams_refined={v: F.cam_json(c) for v, c in res["cams"].items()}), os.path.join(OUT, "hero_fit.json"))
    # 殘差：每張照片特徵點重投影
    Bd = basis(); lm = Bd["lm"]
    L = []
    for (v, vid, u0, v0, su, sv) in lm_targets(case["lab"], lm):
        q = M.project(case["cams"][v], res["V"][vid].mean(0))[0]       # 對齊後網格 × 原本 r02 相機
        L.append((v, int(vid[0]), round(float(q[0] - u0), 1), round(float(q[1] - v0), 1) if sv < 1e3 else None))
    M.jsave(L, os.path.join(OUT, "hero_lm_resid.json"))
    print("hero 完成；係數 |w| %.2f" % np.linalg.norm(res["w"]))


if __name__ == "__main__":
    a = sys.argv[1:]; mode = a[0]; A = {a[i][2:]: a[i + 1] for i in range(1, len(a) - 1, 2)}
    opts = dict(gate=float(A.get("gate", 40.0)), sigw=float(A.get("sigw", 1.0)), sigsil=float(A.get("sigsil", 3.0)), use_sil=A.get("sil", "1") == "1", nw=int(A.get("nw", 100)),
                camref=A.get("camref", "1") == "1", gauge=A.get("gauge", "1") == "1")
    if mode == "basis":
        basis(); print("basis ok")
    elif mode == "gt":
        st = A.get("set", "tune")
        heads = A["heads"].split(",") if "heads" in A else (M.HEADS_TUNE if st == "tune" else M.HEADS_TEST if st == "test" else M.HEADS_TUNE + M.HEADS_TEST)
        run_gt(heads, opts, A.get("tag", "_" + st))
    else:
        run_hero(opts)
