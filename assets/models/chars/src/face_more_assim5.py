# 第 5 批「統計同化」三種方法的共用核心（ens-assim／gp-posterior／sh-geoid）—— 2026-12-12 Claude
#   不用任何神經網路：線性高斯同化（氣象資料同化／大地測量最小平方配置）。三種方法只差在「背景誤差共變異數 P」：
#     ens-assim    P＝ICT 身分係數隨機抽 Ne 顆頭的樣本共變異數 ∘ Gaspari-Cohn 局地化（氣象 EnKF）
#     gp-posterior P＝ICT PCA 共變異數（低秩，解析）＋σ²·exp(−d²/ℓ²) 的 3D 向量高斯核（Lüthi 2017 GPMM 後驗）
#     sh-geoid     P＝頭半徑殘差 r−r_模板 的球諧係數對角先驗，各階變異數照 Kaula 冪次律（從 ICT 族群的階方差擬合）
#   狀態 z＝[模板每個頂點的 3D 位移 δ（模型座標 mm）, 4 台相機的微調 q（每台 6：旋轉 3、log 縮放、平移 2）]，先驗平均 0。
#   觀測（沿用 ict3dmm 的觀測產生器）：特徵點重投影（σ＝標點 σ）＋每列剪影最外點（σ_sil）。
#   分析：迭代的「觀測空間」高斯更新（IEKF／增量 3D-Var 等價形式）：
#       z_{i+1} = P Hᵢᵀ (Hᵢ P Hᵢᵀ + R)⁻¹ (Hᵢ zᵢ − rᵢ)，rᵢ＝h(zᵢ)−y；每一輪重新找每列剪影的輪廓生成點、重新線性化。
#   不確定度：後驗沿法線的標準差 σ_n(v)²＝nᵀP_vv n − u S⁻¹ uᵀ（u＝nᵀ(P Hᵀ)_v）。
#   模板＝ICT 中性臉（MIT），用 gauge 點相似放到模型座標（跟 ict3dmm 一樣）；解完一樣用 gauge 點相似對齊回模型座標。
# 用法（DGX face-more 容器）：
#   python -X utf8 /fm/src/face_more_<key>.py gt  [--set tune|test] [--grid "名:k=v,k=v;名2:..."] [--tag _x]
#   python -X utf8 /fm/src/face_more_<key>.py lee [--grid ...]          （LeePerrySmith 外部測試頭；FM_CAM=ba 正式、true 參考）
#   python -X utf8 /fm/src/face_more_<key>.py hero [--k v ...]
import os, sys, time, json, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M
import face_pointdepth as F
import face_more_ict3dmm as IC

VW = list(F.VIEWS)


def skew(v):
    return np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])


# ---------------------------------------------------------------------------------------------
# 模板
# ---------------------------------------------------------------------------------------------
_TPL = {}


def template(case):
    """ICT 中性臉用 gauge 點相似放到模型座標 → X0；身分模態也轉到模型座標 → Bw（K×N×3）"""
    Bd = IC.basis(); N, B, T, TP, lm = Bd["N"], Bd["B"], Bd["T"], Bd["TP"], Bd["lm"]
    mp = case["mp"]["points"]
    gn = [n for n in F.GAUGE if n in mp and n in IC.LMK]
    A = np.array([N[lm[IC.LMK[n]]] for n in gn]); Bm = np.array([mp[n]["xyz"] for n in gn])
    s0, R0, t0 = F.umeyama(A, Bm)
    key = (round(s0, 6), tuple(np.round(R0.ravel(), 6)), tuple(np.round(t0, 4)))
    if _TPL.get("key") != key:
        X0 = s0 * N @ R0.T + t0
        Bw = (s0 * B) @ R0.T
        skin = (TP == "face") | (TP == "head")
        _TPL.clear()
        _TPL.update(key=key, X0=X0, Bw=Bw, T=T, TP=TP, lm=lm, E=M.mesh_edges(T[skin]), gn=gn, gpts=Bm,
                    skinv=np.unique(T[skin]), Nrm=M.vert_normals(X0, T[skin]))
    return _TPL


# ---------------------------------------------------------------------------------------------
# 觀測（跟 ict3dmm 同一套：特徵點＋每列剪影），回傳線性化需要的資料
# ---------------------------------------------------------------------------------------------
def observe(X, cams, case, ext, S, sigsil=15.0, gate=20.0, use_sil=True):
    lm = S["lm"]; E = S["E"]
    out = []          # (r, σ, ia, ib, wa, wb, g(3), 第幾台相機, 相機導數(6))

    def camjac(c, ax, P):
        Xc = P - F.C0
        cj = np.zeros(6)
        cj[:3] = -c["s"] * (c["R"][ax] @ skew(Xc)); cj[3] = c["s"] * (c["R"][ax] @ Xc); cj[4 + ax] = 1.0
        return cj

    for (v, vid, u0, v0, su, sv) in IC.lm_targets(case["lab"], lm):
        c = cams[v]; j = VW.index(v)
        if len(vid) == 1: ia, ib, wa, wb = vid[0], vid[0], 1.0, 0.0
        else: ia, ib, wa, wb = vid[0], vid[1], 0.5, 0.5
        P = wa * X[ia] + wb * X[ib]
        uv = M.project(c, P)[0]
        for ax, (obs, sg) in enumerate(((u0, su), (v0, sv))):
            if sg >= 1e3: continue
            out.append((uv[ax] - obs, sg, ia, ib, wa, wb, c["s"] * c["R"][ax], j, camjac(c, ax, P), 0))
    if use_sil:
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
                rows_ = np.arange(math.ceil(min(va, vb)), math.floor(max(va, vb)), 2.0)
                arr = R_ if sgn > 0 else L_
                for (rr, um, ia, ib, lm_) in M.mesh_row_extreme(uv_all, E, rows_, sgn):
                    k = int(rr)
                    if k < 0 or k >= len(arr) or not np.isfinite(arr[k]): continue
                    u_img = arr[k]
                    if u_img <= 1 or u_img >= len(arr) - 1: continue
                    if abs(um - u_img) > gate: continue
                    P = (1 - lm_) * X[ia] + lm_ * X[ib]
                    out.append((um - u_img, sigsil, ia, ib, 1 - lm_, lm_, c["s"] * c["R"][0], j, camjac(c, 0, P), 1))
    r = np.array([o[0] for o in out]); sg = np.array([o[1] for o in out])
    O = dict(r=r, sig=sg, ia=np.array([o[2] for o in out]), ib=np.array([o[3] for o in out]),
             wa=np.array([o[4] for o in out]), wb=np.array([o[5] for o in out]), g=np.array([o[6] for o in out]),
             j=np.array([o[7] for o in out]), cj=np.array([o[8] for o in out]), kind=np.array([o[9] for o in out]))
    m = len(r)
    Hc = np.zeros((m, 6 * len(VW)))
    for k in range(m): Hc[k, 6 * O["j"][k]: 6 * O["j"][k] + 6] = O["cj"][k]
    O["Hc"] = Hc
    return O


def H_shape(O, d):
    """觀測算子作用在位移場 d（N×3）"""
    return O["wa"] * (O["g"] * d[O["ia"]]).sum(1) + O["wb"] * (O["g"] * d[O["ib"]]).sum(1)


def obs_loc(O, X0):
    return O["wa"][:, None] * X0[O["ia"]] + O["wb"][:, None] * X0[O["ib"]]


# ---------------------------------------------------------------------------------------------
# 三種先驗（背景誤差共變異數）：HPH(O)、PHt(O, α)、prior_nn(idx, n)、PHt_n(O, idx, n)
# ---------------------------------------------------------------------------------------------
def gaspari_cohn(d, c):
    r = np.abs(d) / c
    out = np.zeros_like(r)
    a = r <= 1; b = (r > 1) & (r < 2)
    ra = r[a]; out[a] = -0.25 * ra ** 5 + 0.5 * ra ** 4 + 0.625 * ra ** 3 - 5.0 / 3.0 * ra ** 2 + 1.0
    rb = r[b]; out[b] = rb ** 5 / 12.0 - 0.5 * rb ** 4 + 0.625 * rb ** 3 + 5.0 / 3.0 * rb ** 2 - 5.0 * rb + 4.0 - 2.0 / (3.0 * rb)
    return out


def dist(A, B):
    return np.sqrt(np.maximum((A * A).sum(1)[:, None] + (B * B).sum(1)[None] - 2 * A @ B.T, 0))


class PriorPCA:
    """ICT PCA 部分（gp-posterior 用）：P＝Σ_k b_k b_kᵀ（w~N(0,σw²)）"""
    def __init__(self, Bw, sigw=1.0):
        self.Bw = Bw * sigw

    def HB(self, O):
        Bw = self.Bw
        return O["wa"][:, None] * np.einsum("kmd,md->mk", Bw[:, O["ia"]], O["g"]) + O["wb"][:, None] * np.einsum("kmd,md->mk", Bw[:, O["ib"]], O["g"])


class PriorGP(PriorPCA):
    def __init__(self, Bw, X0, sigw=1.0, sk=2.0, ell=20.0, pca=True):
        super().__init__(Bw, sigw); self.X0 = X0; self.sk = sk; self.ell = ell; self.pca = pca

    def k(self, A, B):
        return np.exp(-dist(A, B) ** 2 / self.ell ** 2)

    def prep(self, O):
        self._HB = self.HB(O) if self.pca else None
        self._la = self.X0[O["ia"]]; self._lb = self.X0[O["ib"]]

    def HPH(self, O):
        m = len(O["r"]); S = np.zeros((m, m))
        if self.pca: S += self._HB @ self._HB.T
        if self.sk > 0:
            K = (O["wa"][:, None] * O["wa"][None] * self.k(self._la, self._la) + O["wa"][:, None] * O["wb"][None] * self.k(self._la, self._lb)
                 + O["wb"][:, None] * O["wa"][None] * self.k(self._lb, self._la) + O["wb"][:, None] * O["wb"][None] * self.k(self._lb, self._lb))
            S += self.sk ** 2 * K * (O["g"] @ O["g"].T)
        return S

    def PHt(self, O, al, ch=3000):
        d = np.zeros_like(self.X0)
        if self.pca: d += np.tensordot(self._HB.T @ al, self.Bw, 1)
        if self.sk > 0:
            for s in range(0, len(self.X0), ch):
                Xc = self.X0[s:s + ch]
                W = self.k(Xc, self._la) * (O["wa"] * al) + self.k(Xc, self._lb) * (O["wb"] * al)
                d[s:s + ch] += self.sk ** 2 * (W @ O["g"])
        return d

    def prior_nn(self, idx, n):
        v = self.sk ** 2 * np.ones(len(idx))
        if self.pca: v = v + (np.einsum("kvd,vd->vk", self.Bw[:, idx], n) ** 2).sum(1)
        return v

    def PHt_n(self, O, idx, n):
        U = np.zeros((len(idx), len(O["r"])))
        if self.pca: U += np.einsum("kvd,vd->vk", self.Bw[:, idx], n) @ self._HB.T
        if self.sk > 0:
            Xc = self.X0[idx]
            W = self.k(Xc, self._la) * O["wa"] + self.k(Xc, self._lb) * O["wb"]
            U += self.sk ** 2 * W * (n @ O["g"].T)
        return U


class PriorEns:
    """系集共變異數 ∘ Gaspari-Cohn 局地化（c＝半寬 mm，支撐 2c；c=0＝不局地化）"""
    def __init__(self, Bw, X0, Ne=150, cloc=40.0, seed=0, sigw=1.0, infl=1.0):
        rng = np.random.default_rng(seed)
        W = rng.standard_normal((Ne, len(Bw))) * sigw
        W -= W.mean(0)
        self.A = np.tensordot(W, Bw, 1) / math.sqrt(Ne - 1) * infl      # Ne×N×3（距平／√(Ne−1)）
        self.X0 = X0; self.c = cloc; self.Ne = Ne

    def rho(self, A, B):
        if not self.c: return np.ones((len(A), len(B)))
        return gaspari_cohn(dist(A, B), self.c)

    def prep(self, O):
        A = self.A
        self._HA = O["wa"][:, None] * np.einsum("emd,md->me", A[:, O["ia"]], O["g"]) + O["wb"][:, None] * np.einsum("emd,md->me", A[:, O["ib"]], O["g"])
        self._loc = obs_loc(O, self.X0)

    def HPH(self, O):
        return self.rho(self._loc, self._loc) * (self._HA @ self._HA.T)

    def PHt(self, O, al, ch=3000):
        d = np.zeros_like(self.X0); Z = al[:, None] * self._HA
        for s in range(0, len(self.X0), ch):
            Wc = self.rho(self.X0[s:s + ch], self._loc) @ Z            # n×Ne
            d[s:s + ch] = np.einsum("ne,end->nd", Wc, self.A[:, s:s + ch])
        return d

    def prior_nn(self, idx, n):
        return (np.einsum("evd,vd->ve", self.A[:, idx], n) ** 2).sum(1)

    def PHt_n(self, O, idx, n):
        An = np.einsum("evd,vd->ve", self.A[:, idx], n)                 # v×Ne
        return self.rho(self.X0[idx], self._loc) * (An @ self._HA.T)


def real_sh(L, th, ph):
    """實數球諧（正交歸一）：回傳 (n, (L+1)²)，順序 l=0..L、m=−l..l；th＝極角（從 +Z）、ph＝方位角"""
    from scipy.special import sph_harm_y
    cols = []
    for l in range(L + 1):
        for m in range(-l, l + 1):
            Y = sph_harm_y(l, abs(m), th, ph)
            if m == 0: cols.append(Y.real)
            elif m > 0: cols.append(math.sqrt(2) * (-1) ** m * Y.real)
            else: cols.append(math.sqrt(2) * (-1) ** m * Y.imag)
    return np.stack(cols, 1)


class PriorSH:
    """頭的半徑殘差 r(θ,φ)−r_模板 用球諧展開到 L 階；係數先驗對角，各階變異數＝Kaula 型冪次律 A·l^−β（從 ICT 族群擬合）"""
    def __init__(self, Bw, X0, skinv, L=24, kscale=1.0, ridge=1e-3, beta=None):
        self.L = L; self.X0 = X0
        zs = X0[skinv, 2]
        sel = skinv[zs > np.quantile(zs, 0.25)]
        self.center = np.array([0.0, X0[sel, 1].mean(), X0[sel, 2].mean()])
        D = X0 - self.center; r = np.linalg.norm(D, axis=1)
        self.u = D / r[:, None]
        th = np.arccos(np.clip(self.u[:, 2], -1, 1)); ph = np.arctan2(self.u[:, 1], self.u[:, 0])
        self.Y = real_sh(L, th, ph)                                         # N×nc
        self.ls = np.concatenate([[l] * (2 * l + 1) for l in range(L + 1)])
        # ICT 族群：每個身分模態沿半徑方向的位移 → 在皮膚頂點上最小平方擬合球諧係數 → 階方差
        Ys = self.Y[skinv]
        rad = np.einsum("kvd,vd->kv", Bw[:, skinv], self.u[skinv])         # K×ns
        G = Ys.T @ Ys; G += ridge * np.trace(G) / len(G) * np.eye(len(G))
        C = np.linalg.solve(G, Ys.T @ rad.T).T                              # K×nc
        self.Cpop = C
        Dl = np.array([(C[:, self.ls == l] ** 2).sum() for l in range(L + 1)])
        self.Dl = Dl
        ll = np.arange(2, L + 1)
        if beta is None:
            beta_, logA = np.polyfit(np.log(ll), np.log(Dl[2:]), 1); beta_ = -beta_; A = math.exp(logA)
        else:
            beta_ = beta; A = math.exp(np.mean(np.log(Dl[2:]) + beta * np.log(ll)))
        self.kaula = (A, beta_)
        var_l = np.where(np.arange(L + 1) >= 2, A * np.maximum(np.arange(L + 1), 1) ** (-beta_), Dl)
        self.var_l = var_l * kscale
        self.pc = self.var_l[self.ls] / (2 * self.ls + 1)
        # 擬合品質：族群半徑位移被 L 階重現的比例
        self.pop_fit = float(1 - ((rad - C @ Ys.T) ** 2).sum() / (rad ** 2).sum())

    def prep(self, O):
        gu_a = (O["g"] * self.u[O["ia"]]).sum(1); gu_b = (O["g"] * self.u[O["ib"]]).sum(1)
        self._HY = (O["wa"] * gu_a)[:, None] * self.Y[O["ia"]] + (O["wb"] * gu_b)[:, None] * self.Y[O["ib"]]

    def HPH(self, O):
        return (self._HY * self.pc) @ self._HY.T

    def PHt(self, O, al):
        c = self.pc * (self._HY.T @ al)
        self.coef = c
        return self.u * (self.Y @ c)[:, None]

    def prior_nn(self, idx, n):
        nu = (n * self.u[idx]).sum(1)
        return nu ** 2 * ((self.Y[idx] ** 2) * self.pc).sum(1)

    def PHt_n(self, O, idx, n):
        nu = (n * self.u[idx]).sum(1)
        return nu[:, None] * ((self.Y[idx] * self.pc) @ self._HY.T)


def make_prior(method, S, opts):
    if method == "gp-posterior":
        return PriorGP(S["Bw"], S["X0"], sigw=opts.get("sigw", 1.0), sk=opts.get("sk", 2.0), ell=opts.get("ell", 20.0), pca=opts.get("pca", 1) == 1)
    if method == "ens-assim":
        return PriorEns(S["Bw"], S["X0"], Ne=int(opts.get("ne", 150)), cloc=opts.get("cloc", 40.0), seed=int(opts.get("seed", 0)), infl=opts.get("infl", 1.0))
    if method == "sh-geoid":
        key = ("sh", int(opts.get("L", 24)), opts.get("kscale", 1.0), opts.get("beta"), S["key"])
        if _PRI.get("k") != key:
            _PRI.clear(); _PRI.update(k=key, p=PriorSH(S["Bw"], S["X0"], S["skinv"], L=int(opts.get("L", 24)), kscale=opts.get("kscale", 1.0), beta=opts.get("beta")))
        return _PRI["p"]
    raise ValueError(method)


_PRI = {}


# ---------------------------------------------------------------------------------------------
# 同化
# ---------------------------------------------------------------------------------------------
def assimilate(case, method, opts, verbose=False):
    S = template(case)
    X0 = S["X0"]
    P = make_prior(method, S, opts)
    sigsil = opts.get("sigsil", 15.0); gate = opts.get("gate", 20.0); iters = int(opts.get("iters", 8))
    camref = opts.get("camref", 1) == 1; gauge = opts.get("gauge", 1) == 1
    sig_c = np.tile([0.05, 0.05, 0.05, 0.03, 20.0, 20.0], len(VW))
    Pc = sig_c ** 2 if camref else np.zeros(len(sig_c))
    cams0 = case["cams"]
    ext = {v: M.row_extremes(M.silhouette_mask(case["imgs"][v], case["bg"])) for v in VW}
    d = np.zeros_like(X0); q = np.zeros(len(sig_c)); hist = []
    beta = opts.get("damp", 1.0)

    def cams_of(q):
        out = {}
        for j, v in enumerate(VW):
            c = cams0[v]; qq = q[6 * j: 6 * j + 6]
            out[v] = dict(R=c["R"] @ F.rod(qq[:3]), s=c["s"] * math.exp(qq[3]), t=c["t"] + qq[4:6]) if camref else c
        return out

    for it in range(iters):
        X = X0 + d; cams = cams_of(q)
        O = observe(X, cams, case, ext, S, sigsil, gate)
        P.prep(O)
        Sm = P.HPH(O) + (O["Hc"] * Pc) @ O["Hc"].T + np.diag(O["sig"] ** 2)
        inn = H_shape(O, d) + O["Hc"] @ q - O["r"]
        Lc = np.linalg.cholesky(Sm)
        al = np.linalg.solve(Lc.T, np.linalg.solve(Lc, inn))
        d_new = P.PHt(O, al); q_new = Pc * (O["Hc"].T @ al)
        chi = float(((O["r"] / O["sig"]) ** 2).sum())
        hist.append(dict(it=it, m=len(O["r"]), nsil=int(O["kind"].sum()), chi2=round(chi, 1),
                         step=round(float(np.abs(d_new - d)[S["skinv"]].max()), 3), dmax=round(float(np.abs(d_new[S["skinv"]]).max()), 2)))
        if verbose: print(hist[-1], flush=True)
        d = d + beta * (d_new - d); q = q + beta * (q_new - q)
        last = dict(O=O, Sm=Sm, al=al)
    X = X0 + d; cams = cams_of(q)
    res = dict(V=X, T=S["T"], TP=S["TP"], d=d, q=q, cams=cams, hist=hist, prior=P, last=last)
    if gauge:
        lm = S["lm"]; gn = S["gn"]
        Ag = np.array([X[lm[IC.LMK[n]]] for n in gn])
        sg_, Rg, tg_ = F.umeyama(Ag, S["gpts"])
        res["V"] = (sg_ * (Rg @ X.T)).T + tg_
        res["gauge_sim"] = (sg_, Rg, tg_)
    return res


def post_sigma(res, idx=None):
    """沿模板法線的先驗／後驗標準差（皮膚頂點）"""
    S = _TPL; P = res["prior"]; L = res["last"]; O = L["O"]
    idx = S["skinv"] if idx is None else idx
    n = S["Nrm"][idx]
    pri = P.prior_nn(idx, n)
    Lc = np.linalg.cholesky(L["Sm"])
    post = np.zeros(len(idx))
    for s in range(0, len(idx), 2000):
        U = P.PHt_n(O, idx[s:s + 2000], n[s:s + 2000])
        Z = np.linalg.solve(Lc, U.T)
        post[s:s + 2000] = pri[s:s + 2000] - (Z ** 2).sum(0)
    return idx, np.sqrt(np.maximum(pri, 0)), np.sqrt(np.maximum(post, 0))


# ---------------------------------------------------------------------------------------------
# 驗證與主角
# ---------------------------------------------------------------------------------------------
def parse_grid(s, base):
    """"名:k=v,k=v;名2:k=v" → [(名, opts)]"""
    out = []
    for part in s.split(";"):
        if not part.strip(): continue
        nm, _, kv = part.partition(":")
        o = dict(base)
        for t in kv.split(","):
            if "=" in t:
                k, v = t.split("="); o[k.strip()] = float(v)
        out.append((nm.strip(), o))
    return out


def out_dir(method):
    return os.path.join(M.FM, "out", method)


def run_gt(method, heads, grid, tag):
    rows = {nm: [] for nm, _ in grid}; t0 = time.time()
    for h in heads:
        case = M.gt_case(h)
        for nm, o in grid:
            o = dict(o)
            if case.get("cam_mode") == "true": o["gauge"] = 0; o["camref"] = 0
            res = assimilate(case, method, o)
            r = M.evaluate(res["V"], res["T"], case, method + "_" + nm)
            r["hist"] = res["hist"][-1]
            rows[nm].append(r)
            print("  %s %-8s 固定 %.2f/%.2f 中線 %.2f 面 %.2f/%.2f/%.2f 偏 %+.2f  m %d (%.0f s)" % (
                h, nm, r["fixed_med"], r["fixed_p90"], r["mid_rms"], r["surf_med"], r["surf_p90"], r["surf_rms"], r["surf_bias"],
                res["hist"][-1]["m"], time.time() - t0), flush=True)
            if h in ("t01", "v01"):
                M.save_mesh(os.path.join(out_dir(method), "gt_%s_%s%s.npz" % (h, nm, tag)), res["V"], res["T"], res["TP"])
    for nm, o in grid:
        s = M.summarize(rows[nm])
        print(M.fmt_row(nm, s), flush=True)
        M.jsave(dict(rows=rows[nm], summary=s, opts=o), os.path.join(out_dir(method), "eval%s_%s.json" % (tag, nm)))


def run_lee(method, grid, tag=""):
    import face_more_lee as LE
    case = LE.lee_case()
    out = {}
    Vm, Tm = M.model_mesh()
    out["model"] = M.evaluate(Vm, Tm, case, "m00")
    for nm, o in grid:
        o = dict(o)
        if case["cam_mode"] == "true": o["gauge"] = 0; o["camref"] = 0
        res = assimilate(case, method, o)
        out[nm] = M.evaluate(res["V"], res["T"], case, nm)
        M.save_mesh(os.path.join(out_dir(method), "lee_%s_%s.npz" % (case["cam_mode"], nm)), res["V"], res["T"], res["TP"])
    for k, r in out.items():
        print(M.fmt_row(k, {kk: r.get(kk, float("nan")) for kk in r}), flush=True)
    M.jsave(out, os.path.join(out_dir(method), "lee_eval_%s%s.json" % (case["cam_mode"], tag)))


def run_hero(method, opts):
    case = M.hero_case()
    o = dict(opts, gauge=1)
    res = assimilate(case, method, o, verbose=True)
    od = out_dir(method)
    M.save_mesh(os.path.join(od, "hero.npz"), res["V"], res["T"], res["TP"])
    idx, spri, spost = post_sigma(res)
    S = _TPL
    extra = dict(X0=S["X0"].astype(np.float32), d=res["d"].astype(np.float32), skinv=idx, sig_prior=spri.astype(np.float32),
                 sig_post=spost.astype(np.float32), Nrm=S["Nrm"][idx].astype(np.float32))
    O = res["last"]["O"]
    extra.update(obs_loc=obs_loc(O, S["X0"]).astype(np.float32), obs_kind=O["kind"], obs_r=O["r"].astype(np.float32), obs_j=O["j"])
    P = res["prior"]
    if method == "sh-geoid":
        extra.update(Dl=P.Dl, var_l=P.var_l, kaula=np.array(P.kaula), coef=P.coef, center=P.center, pop_fit=P.pop_fit)
    if method == "ens-assim":
        # 示意：鼻尖頂點跟全臉的相關（未局地化 vs 局地化）
        lm = S["lm"]; v0 = lm[30]
        A = P.A; a0 = A[:, v0, 1]
        cov = np.einsum("e,evd->vd", a0, A)[:, 1]
        var = (A[:, :, 1] ** 2).sum(0)
        corr = cov / np.sqrt(var * (a0 ** 2).sum() + 1e-12)
        extra.update(corr_raw=corr.astype(np.float32), corr_loc=(corr * P.rho(S["X0"], S["X0"][v0][None])[:, 0]).astype(np.float32), v0=v0,
                     members=np.stack([S["X0"] + A[e] * math.sqrt(P.Ne - 1) for e in range(3)]).astype(np.float32))
    np.savez_compressed(os.path.join(od, "hero_extra.npz"), **extra)
    M.jsave(dict(opts=o, hist=res["hist"], q=res["q"], cams_refined={v: F.cam_json(c) for v, c in res["cams"].items()}),
            os.path.join(od, "hero_fit.json"))
    print("hero 完成；|δ| 最大 %.1f mm；後驗 σ 中位 %.2f（先驗 %.2f）" % (np.abs(res["d"][idx]).max(), np.median(spost), np.median(spri)))


def main(method, argv):
    a = argv; mode = a[0]; A = {a[i][2:]: a[i + 1] for i in range(1, len(a) - 1, 2)}
    base = {k: float(v) for k, v in A.items() if k not in ("set", "grid", "tag", "heads")}
    grid = parse_grid(A["grid"], base) if "grid" in A else [("main", base)]
    if mode == "gt":
        st = A.get("set", "tune")
        heads = A["heads"].split(",") if "heads" in A else (M.HEADS_TUNE if st == "tune" else M.HEADS_TEST)
        run_gt(method, heads, grid, A.get("tag", "_%s_%s" % (st, os.environ.get("FM_CAM", "ba"))))
    elif mode == "lee":
        run_lee(method, grid, A.get("tag", ""))
    else:
        run_hero(method, base)
