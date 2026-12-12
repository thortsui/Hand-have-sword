# 主角臉部新方法 key=nonparallel-contours「非平行截面重建（Hermite RBF 隱函數）」（2026-12-12，Claude）
#
# 來源領域：醫學影像。CT／超音波常只拿到「各種方向」的截面輪廓（不是一疊平行切片），
#   Macêdo 2011 的 HRBF（Hermite 徑向基函數）把每個截面點的「位置＋法向」一起放進去，解一個通過所有截面的隱函數 f(x)=0。
#   地理對應：等於把「水平等高線＋縱斷面＋任意方向的測線（斜截面）」全部當成測線，一起做 3D 內插（不是逐層 loft）。
#
# 人臉對應（模型座標 mm，+X 角色右、+Y 前、+Z 上）：
#   截面（全部是「量到的」曲線＋法向）：
#     矢狀面   側面照片剪影 → x=0 平面的中線剖面（每 2 mm 一點），法向＝曲線在平面內的法向。
#     冠狀面   正面照片外輪廓（左右兩邊）：模型同一列的輪廓生成點，沿相機水平軸移到照片輪廓；法向＝模板法向扣掉視線分量。
#     斜截面   ±25° 照片遠側外輪廓（3/4 輪廓生成線，rim），同上（profile-network 的 far_contour）。
#     水平層   face_slice 的水平層（每 6 mm 一層），只取臉前半；法向＝圈在水平面內的法向。
#     具名點   點深度工具 BA 三角測量的固定點與中線點（只有位置，法向用模板的、權重很低）。
#   先驗：模板（ICT m00／主角 MPFB 頭）表面點每 ~5 mm 一點，離量測點 r_ex mm 以外才放，值＝0、法向＝模板法向，平滑權重大（弱）。
#   HRBF：f(x)=Σ α_j φ(x−x_j) − β_j·∇φ(x−x_j) + a·x + b，φ=r³（3D 多諧核），同時滿足 f(p_i)=目標值、∇f(p_i)=目標法向；
#     加對角平滑 λ（量測雜訊）。
#   兩種版本：
#     abs（純 HRBF）：f 本身就是曲面（目標值 0、法向＝截面法向），模板只當弱先驗點。
#     res（殘差 HRBF）：Φ＝模板有號距離 sdf_T ＋ f，f 只擬合「量測 − 模板」（值 −sdf_T(p)、法向 n−∇sdf_T），
#        沒有量測的地方 f→0 → 模板的眼窩、鼻翼細部原樣保留。
#   網格化：64³ 格做 marching cubes（skimage，只給圖用）；正式輸出＝模板每個頂點沿自己的法向找 Φ=0（±12 mm 內最近的根，
#     等於投回模板拓樸），非皮膚頂點（眼球、牙齒）跟著最近皮膚頂點平移。
#
# 用法（DGX ~/projects/face-more，compose 服務 fm；/fm/src 要有 face_slice.py 的複本、face_more_profile-network.py）：
#   docker compose run --rm -T -e FM_CAM=ba fm python -X utf8 /fm/src/face_more_nonparallel-contours.py sweep --set tune --opts "k=v,...;k=v"
#   docker compose run --rm -T -e FM_CAM=ba fm python -X utf8 /fm/src/face_more_nonparallel-contours.py sweep --set test --opts "..."
#   docker compose run --rm -T fm python -X utf8 /fm/src/face_more_nonparallel-contours.py hero
#   docker compose run --rm -T -e FM_CAM=ba fm python -X utf8 /fm/src/face_more_nonparallel-contours.py figs
# 輸出：/fm/out/nonparallel-contours/
import os, sys, json, math, time, importlib.util
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as FM          # noqa: E402
F, G = FM.F, FM.G
from scipy.spatial import cKDTree          # noqa: E402
from scipy.ndimage import gaussian_filter1d          # noqa: E402

KEY = "nonparallel-contours"
OUTD = os.path.join(FM.FM, "out", KEY)
SRC = os.path.dirname(os.path.abspath(__file__))
DEF = dict(mode="res", mid=1, front=1, c34=1, rings=1, pts=1, ring_dz=6.0, ring_step=2, mid_step=2.0,
           lam_d=1e-4, lam_c=3e-3, lam_r=1e-3, lam_p=3e-3, lam_pr=3e-2, lam_g=3e-2, w_grad_pts=0.0,
           prior_step=5.0, r_ex=6.0, search=12.0, du_clip=12.0, ring_back=25.0, clip=10.0)
# lam_*：各來源的平滑（＝量測誤差的平方，單位為正規化座標 /100 mm）；d＝中線剖面、c＝外輪廓（正面＋3/4）、r＝水平層、p＝具名點、pr＝模板先驗
# lam_g：法向條件的平滑倍數；w_grad_pts：具名點是否加法向條件（0＝只有位置）；clip：最後頂點位移限幅 mm


def load_mod(name, fn):
    sp = importlib.util.spec_from_file_location(name, os.path.join(SRC, fn))
    m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m


PN = load_mod("pn", "face_more_profile-network.py")
_FS = {}


def FSm():
    if not _FS: _FS["m"] = load_mod("fslice", "face_slice.py")
    return _FS["m"]


def parse_opt(s):
    o = dict(DEF)
    for kv in (s or "").split(","):
        if "=" in kv:
            k, v = kv.split("=")
            o[k] = v if k == "mode" else float(v)
    return o


# ---------------------------------------------------------------------------------------------
# 1. 截面（量測）
# ---------------------------------------------------------------------------------------------
def tmpl_normals(V, T):
    return FM.vert_normals(V, T)


def front_contour(img, cam, Vm, Tm, mode, zlo, zhi, bg=None, step=2):
    """正面照外輪廓（左右兩邊）vs 模型輪廓生成點 → 每列 (side, x,y,z 模型點, du px, hair)"""
    Mm, P = PN.raster_mask(Vm, Tm, cam)
    Lm, Rm = PN.row_ext(Mm)
    full, skin = PN.photo_mask(img, mode, bg)
    Lf, Rf = PN.row_ext(full); Ls, Rs = PN.row_ext(skin)
    used = np.unique(Tm); Pv = P[used]; Vv = Vm[used]
    rows = []
    for side in (-1, 1):
        for v in range(0, Mm.shape[0], step):
            um = Rm[v] if side > 0 else Lm[v]
            if not np.isfinite(um): continue
            sel = np.abs(Pv[:, 1] - (v + 0.5)) < 4
            if sel.sum() < 3: continue
            j = np.flatnonzero(sel)
            k = j[np.argmax(Pv[j, 0])] if side > 0 else j[np.argmin(Pv[j, 0])]
            X = Vv[k]
            if not (zlo < X[2] < zhi): continue
            us = Rs[v] if side > 0 else Ls[v]; uf = Rf[v] if side > 0 else Lf[v]
            if not np.isfinite(us): continue
            rows.append((side, X[0], X[1], X[2], us - um, abs(uf - us) > 3))
    return np.array(rows, float) if rows else np.zeros((0, 6))


def rim_points(A, cam, Vm, Nm, kd, du_clip, cols=(1, 2, 3), du_col=4, hair_col=None):
    """輪廓列 → 3D 點（模型輪廓點沿相機水平軸移 du/s）＋法向（模板法向扣掉視線分量）"""
    if len(A) == 0: return np.zeros((0, 3)), np.zeros((0, 3))
    ok = np.ones(len(A), bool)
    if hair_col is not None: ok &= A[:, hair_col] < 0.5
    A = A[ok]
    X = A[:, list(cols)]
    du = np.clip(A[:, du_col] / cam["s"], -du_clip, du_clip)
    R = np.asarray(cam["R"])
    P = X + du[:, None] * R[0][None]
    _, j = kd.query(X)
    n = Nm[j]; d = R[2]
    n = n - (n @ d)[:, None] * d[None]
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    return P, n


def mid_points(mid, step):
    Z, Y = mid
    if len(Z) < 5: return np.zeros((0, 3)), np.zeros((0, 3))
    o = np.argsort(Z); Z, Y = Z[o], Y[o]
    dz = max(np.median(np.diff(Z)), 1e-3)
    Ys = gaussian_filter1d(Y, 1.0 / dz)
    dY = np.gradient(Ys, Z)
    zz = np.arange(Z[0] + 1, Z[-1] - 1, step)
    y = np.interp(zz, Z, Y); g = np.interp(zz, Z, dY)
    P = np.stack([np.zeros_like(zz), y, zz], 1)
    n = np.stack([np.zeros_like(zz), np.ones_like(zz), -g], 1)      # (Y,Z) 切線 (g,1) → 法向 (1,−g)
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    return P, n


def ring_points(Pr, zs, dz, step, ymin):
    """face_slice 的圈（層×M×3，射線 CCW、θ=90°＝臉前）→ 每 dz 一層、每 step 點，臉前半，法向＝水平面內的外法向"""
    Pr = np.asarray(Pr); zs = np.asarray(zs)
    if len(zs) < 2: return np.zeros((0, 3)), np.zeros((0, 3))
    dz0 = abs(zs[1] - zs[0]); k = max(1, int(round(dz / dz0)))
    out, nn = [], []
    for i in range(0, len(Pr), k):
        R = Pr[i]
        t = np.roll(R, -1, 0) - np.roll(R, 1, 0)
        n = np.stack([t[:, 1], -t[:, 0], np.zeros(len(R))], 1)
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
        sel = np.arange(0, len(R), int(step))
        sel = sel[R[sel, 1] > ymin]
        out.append(R[sel]); nn.append(n[sel])
    return np.vstack(out), np.vstack(nn)


def gt_rings(case, meas, opt):
    """標準答案：face_slice 的水平層，用跟其他截面同一組 BA 相機量（模型座標），每 6 mm"""
    FSx = FSm()
    C = FM.ctx()
    if "tmpl" not in _FS: _FS["tmpl"] = FSx.make_template(C["truth"], "m00")
    tmpl = _FS["tmpl"]
    cams = meas["cams"]
    Fm = FSx.measure_front(case["imgs"]["front"], FM.BG, cams["front"])
    Sm = FSx.measure_side(case["imgs"]["side"], FM.BG, cams["side"])
    P = meas["pts"]
    pts = {n: np.asarray(P[n]) for n in ("eye_out_R", "eye_in_R", "eye_in_L", "eye_out_L", "sn", "sto", "pg") if n in P}
    if len(pts) < 7: return None
    top = float(Sm["z"][-1])
    anc = FSx.head_anchors(pts, top)
    zme = P["pg"][2] - 12
    rec = FSx.slice_head(tmpl, dict(front=Fm, side=Sm), anc, top, zme - 6, opt["ring_dz"], 128)
    return dict(P=rec["P"], zs=rec["zs"], yc=anc["yc"])


def gather(case, Vt, Tt, Tskin, mode, opt, meas=None, rings=None):
    """所有截面點＋法向＋種類。回傳 dict(P, N, kind, info, meas)"""
    t0 = time.time()
    if meas is None: meas = PN.measure_case(case, Vt, Tskin, mode, dict(PN.DEF))
    cams = meas["cams"]; P = meas["pts"]; dm = case["dm"]
    Nm = tmpl_normals(Vt, Tskin); used = np.unique(Tskin)
    kd = cKDTree(Vt[used]); Nu = Nm[used]
    zme = P["pg"][2] - 12 if "pg" in P else dm.zp - 125
    yc = np.mean([P[n][1] for n in ("eye_in_R", "eye_in_L", "eye_out_R", "eye_out_L") if n in P])
    zlo, zhi = zme - 4, dm.zp + 55
    Ps, Ns, Ks = [], [], []
    def add(p, n, k):
        if len(p): Ps.append(p); Ns.append(n); Ks.append(np.full(len(p), k))
    info = {}
    if opt["mid"]:
        p, n = mid_points(meas["mid"], opt["mid_step"]); m = (p[:, 2] > zlo) & (p[:, 2] < zhi); add(p[m], n[m], 0); info["mid"] = int(m.sum())
    if opt["front"]:
        A = front_contour(case["imgs"]["front"], cams["front"], Vt, Tskin, mode, zlo, zhi, case.get("bg"))
        if len(A):                                              # 耳朵那幾列（耳垂下 3 mm ～ 眼上 20 mm）正面輪廓是耳朵 → 不用
            ze = np.mean([P[n][2] for n in ("eye_in_R", "eye_in_L", "eye_out_R", "eye_out_L") if n in P])
            eb = np.mean([P[n][2] for n in ("ear_bot_R", "ear_bot_L") if n in P]) if any(n in P for n in ("ear_bot_R", "ear_bot_L")) else ze - 45
            A = A[(A[:, 3] < eb - 3) | (A[:, 3] > ze + 20)]
        p, n = rim_points(A, cams["front"], Vt[used], Nu, kd, opt["du_clip"], hair_col=5)
        add(p, n, 1); info["front"] = int(len(p))
    if opt["c34"]:
        for v, sd in (("q34L", "R"), ("q34R", "L")):
            A = meas["cont"].get(sd, np.zeros((0, 7)))
            p, n = rim_points(A, cams[v], Vt[used], Nu, kd, opt["du_clip"], hair_col=6)
            add(p, n, 2); info[v] = int(len(p))
    if opt["rings"]:
        if rings is None and mode == "gt": rings = gt_rings(case, meas, opt)
        if rings is not None:
            p, n = ring_points(rings["P"], rings["zs"], opt["ring_dz"], opt["ring_step"], yc - opt["ring_back"])
            m = (p[:, 2] > zlo) & (p[:, 2] < zhi) & (np.abs(p[:, 0]) < 85); add(p[m], n[m], 3); info["rings"] = int(m.sum())
    if opt["pts"]:
        names = [k for k in FM.FIXED + FM.MID if k in P and not k.startswith("tragus") and not k.startswith("ear_")]
        p = np.array([P[k] for k in names]); _, j = kd.query(p); add(p, Nu[j], 4); info["pts"] = len(names)
    out = dict(P=np.vstack(Ps), N=np.vstack(Ns), kind=np.concatenate(Ks), info=info, meas=meas, box=(zlo, zhi, yc), t=time.time() - t0)
    return out


# ---------------------------------------------------------------------------------------------
# 2. 模板有號距離、先驗點、HRBF
# ---------------------------------------------------------------------------------------------
class TemplateSDF:
    """模板皮膚面密取樣（每個三角形 6 點）→ 點到切平面的有號距離（正＝外面）"""
    def __init__(self, V, T):
        N = FM.vert_normals(V, T)
        bc = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1], [1 / 3, 1 / 3, 1 / 3], [.5, .5, 0], [0, .5, .5], [.5, 0, .5]])
        S = np.einsum("kb,tbd->tkd", bc, V[T]).reshape(-1, 3)
        Sn = np.einsum("kb,tbd->tkd", bc, N[T]).reshape(-1, 3)
        Sn /= np.maximum(np.linalg.norm(Sn, axis=1, keepdims=True), 1e-9)
        self.S, self.Sn, self.kd = S, Sn, cKDTree(S)

    def __call__(self, X):
        d, j = self.kd.query(X)
        return ((X - self.S[j]) * self.Sn[j]).sum(1), self.Sn[j]


class HRBF:
    """Macêdo 2011 Hermite RBF，φ=r³，線性多項式；座標先正規化（中心 c、尺度 S）"""
    def __init__(self, X, fv, g, lam_v, lam_g, c, S=100.0):
        self.c, self.S = np.asarray(c, float), float(S)
        Xn = (X - self.c) / self.S
        n = len(Xn); self.X = Xn
        D = Xn[:, None, :] - Xn[None, :, :]                 # d_ij = x_i − x_j
        r = np.linalg.norm(D, axis=2)
        Phi = r ** 3
        Gd = 3 * r[..., None] * D                           # ∇φ(d_ij)
        with np.errstate(all="ignore"):
            rr = np.where(r > 0, r, 1.0)
            H = 3 * (r[..., None, None] * np.eye(3)[None, None] + D[..., :, None] * D[..., None, :] / rr[..., None, None])
        H[r == 0] = 0
        Nn = 4 * n + 4
        A = np.zeros((Nn, Nn))
        A[:n, :n] = Phi
        A[:n, n:4 * n] = -Gd.reshape(n, n * 3)               # 值列 × β：−∇φ(d_ij)·β_j
        A[n:4 * n, :n] = Gd.transpose(0, 2, 1).reshape(n * 3, n)            # 梯度列 × α：∇φ(d_ij) α_j
        A[n:4 * n, n:4 * n] = -H.transpose(0, 2, 1, 3).reshape(n * 3, n * 3)  # 梯度列 × β：−H(d_ij) β_j
        A[:n, 4 * n:4 * n + 3] = Xn; A[:n, 4 * n + 3] = 1
        A[n:4 * n, 4 * n:4 * n + 3] = np.tile(np.eye(3), (n, 1))
        A[4 * n:4 * n + 3, :n] = Xn.T; A[4 * n + 3, :n] = 1
        A[4 * n:4 * n + 3, n:4 * n] = -np.tile(np.eye(3), (1, n))   # Σ(α x − β)＝0
        A[np.arange(n), np.arange(n)] += lam_v
        dg = np.repeat(lam_g, 3); A[np.arange(n, 4 * n), np.arange(n, 4 * n)] += dg
        b = np.concatenate([fv / self.S, g.reshape(-1), np.zeros(4)])
        sol = np.linalg.solve(A, b)
        self.al = sol[:n]; self.be = sol[n:4 * n].reshape(n, 3); self.a = sol[4 * n:4 * n + 3]; self.b0 = sol[4 * n + 3]
        self.n = n

    def __call__(self, Q, chunk=4000):
        """回傳 f(Q)（mm 單位）"""
        Qn = (np.atleast_2d(Q) - self.c) / self.S
        out = np.empty(len(Qn))
        for s in range(0, len(Qn), chunk):
            q = Qn[s:s + chunk]
            D = q[:, None, :] - self.X[None]
            r = np.sqrt((D * D).sum(2))
            v = (r ** 3) @ self.al - 3 * (r * np.einsum("qjd,jd->qj", D, self.be)).sum(1)
            out[s:s + chunk] = v + q @ self.a + self.b0
        return out * self.S


def prior_points(Vt, Tskin, Nm, box, step, data_P, r_ex, xlim=88.0):
    zlo, zhi, yc = box
    used = np.unique(Tskin)
    V = Vt[used]; N = Nm[used]
    m = (V[:, 2] > zlo - 15) & (V[:, 2] < zhi + 15) & (np.abs(V[:, 0]) < xlim) & (V[:, 1] > yc - 70)
    V, N = V[m], N[m]
    key = np.floor(V / step).astype(np.int64)
    _, first = np.unique(key, axis=0, return_index=True)
    V, N = V[first], N[first]
    if len(data_P):
        d, _ = cKDTree(data_P).query(V); V, N = V[d > r_ex], N[d > r_ex]
    return V, N


def thin(P, N, K, r=1.5):
    """太近的點（< r mm）只留一個（HRBF 矩陣才不會奇異）"""
    kd = cKDTree(P); keep = np.ones(len(P), bool)
    order = np.argsort(K)          # 種類小的（中線、輪廓）優先保留
    for i in order:
        if not keep[i]: continue
        for j in kd.query_ball_point(P[i], r):
            if j != i and keep[j] and (np.where(order == j)[0][0] > np.where(order == i)[0][0]): keep[j] = False
    return keep


def fit(con, Vt, Tskin, opt, sdf=None):
    """截面＋先驗 → HRBF；回傳 dict(phi=函式, hr, ...)"""
    Nm = tmpl_normals(Vt, Tskin)
    P, N, K = con["P"], con["N"], con["kind"]
    # 太近的點合併（同一位置兩個來源打架會讓矩陣接近奇異）
    kd = cKDTree(P); keep = np.ones(len(P), bool)
    for i in np.argsort(K, kind="stable"):
        if not keep[i]: continue
        for j in kd.query_ball_point(P[i], 1.2):
            if j != i and keep[j] and K[j] >= K[i]: keep[j] = False
    P, N, K = P[keep], N[keep], K[keep]
    Pp, Np = prior_points(Vt, Tskin, Nm, con["box"], opt["prior_step"], P, opt["r_ex"])
    X = np.vstack([P, Pp]); Nall = np.vstack([N, Np]); Kall = np.concatenate([K, np.full(len(Pp), 9)])
    lamk = {0: opt["lam_d"], 1: opt["lam_c"], 2: opt["lam_c"], 3: opt["lam_r"], 4: opt["lam_p"], 9: opt["lam_pr"]}
    lv = np.array([lamk[k] for k in Kall])
    lg = lv * opt["lam_g"] / max(opt["lam_d"], 1e-12)
    lg = np.where(Kall == 4, 1e3 if not opt["w_grad_pts"] else lg, lg)          # 具名點：法向幾乎不約束
    lg = np.maximum(lg, 1e-4)
    if opt["mode"] == "res":
        s, gs = sdf(X)
        fv = -s; g = Nall - gs
        fv[Kall == 9] = 0; g[Kall == 9] = 0
    else:
        fv = np.zeros(len(X)); g = Nall
    c = np.array([0.0, X[:, 1].mean(), X[:, 2].mean()])
    hr = HRBF(X, fv, g, lv, lg, c)
    if opt["mode"] == "res":
        phi = lambda Q: sdf(Q)[0] + hr(Q)
    else:
        phi = hr
    return dict(phi=phi, hr=hr, X=X, K=Kall, N=Nall, n_data=len(P), n_prior=len(Pp))


def project_verts(phi, Vt, Tskin, box, opt, Tall=None):
    """模板頂點沿法向找 Φ=0（±search mm，最近 t=0 的根），在盒子邊緣漸弱；非皮膚頂點跟最近皮膚頂點走"""
    zlo, zhi, yc = box
    Nm = tmpl_normals(Vt, Tskin)
    used = np.unique(Tskin)
    V = Vt[used]; N = Nm[used]
    w = np.ones(len(V))
    def ss(t): t = np.clip(t, 0, 1); return t * t * (3 - 2 * t)
    w *= ss((V[:, 2] - zlo + 2) / 10) * ss((zhi - V[:, 2]) / 12) * ss((V[:, 1] - (yc - 45)) / 15) * ss((86 - np.abs(V[:, 0])) / 10)
    act = np.flatnonzero(w > 0)
    S = opt["search"]; ts = np.arange(-S, S + 1e-9, 1.5)
    Q = V[act, None, :] + ts[None, :, None] * N[act, None, :]
    f = phi(Q.reshape(-1, 3)).reshape(len(act), len(ts))
    sgn = np.sign(f)
    cross = (sgn[:, :-1] * sgn[:, 1:] <= 0) & (f[:, :-1] < f[:, 1:])        # 由內（−）到外（＋）
    tmid = 0.5 * (ts[:-1] + ts[1:])
    dist = np.where(cross, np.abs(tmid)[None], np.inf)
    k = np.argmin(dist, 1); ok = np.isfinite(dist[np.arange(len(act)), k])
    lo = ts[k]; hi = ts[k + 1]
    flo = f[np.arange(len(act)), k]
    for _ in range(6):
        mid = 0.5 * (lo + hi)
        fm = phi(V[act] + mid[:, None] * N[act])
        left = np.sign(fm) == np.sign(flo)
        lo = np.where(left, mid, lo); flo = np.where(left, fm, flo); hi = np.where(left, hi, mid)
    t = np.where(ok, 0.5 * (lo + hi), 0.0)
    t = np.clip(t, -opt["clip"], opt["clip"])
    disp = np.zeros(len(V)); disp[act] = t * w[act]
    Vn = Vt.copy(); Vn[used] = V + disp[:, None] * N
    rest = np.setdiff1d(np.arange(len(Vt)), used)
    if len(rest):
        _, j = cKDTree(V).query(Vt[rest]); Vn[rest] = Vt[rest] + (disp[j][:, None] * N[j])
    return Vn, dict(disp=disp, used=used, ok=float(ok.mean()), n_act=int(len(act)))


def marching(phi, box, res=64, xlim=88.0, ylo=None, yhi=None):
    from skimage.measure import marching_cubes
    zlo, zhi, yc = box
    xs = np.linspace(-xlim, xlim, res); ys = np.linspace(ylo if ylo is not None else yc - 50, yhi if yhi is not None else yc + 75, res)
    zs = np.linspace(zlo - 5, zhi + 5, res)
    Gx, Gy, Gz = np.meshgrid(xs, ys, zs, indexing="ij")
    f = phi(np.stack([Gx.ravel(), Gy.ravel(), Gz.ravel()], 1)).reshape(Gx.shape)
    v, t, _, _ = marching_cubes(f, 0.0, spacing=(xs[1] - xs[0], ys[1] - ys[0], zs[1] - zs[0]))
    v += np.array([xs[0], ys[0], zs[0]])
    return v, t[:, ::-1]


# ---------------------------------------------------------------------------------------------
# 3. 標準答案
# ---------------------------------------------------------------------------------------------
_MM = {}


def gt_model():
    if not _MM:
        H = G.load_head("m00")
        _MM.update(V=H["V"], T=H["T"], skinT=H["skinT"], sdf=TemplateSDF(H["V"], H["skinT"]))
    return _MM


def run_one(case, con, M, opt):
    t0 = time.time()
    ft = fit(con, M["V"], M["skinT"], opt, M["sdf"])
    Vr, pi = project_verts(ft["phi"], M["V"], M["skinT"], con["box"], opt)
    ev = FM.evaluate(Vr, M["T"], case, label=KEY)
    ev.update(n_data=ft["n_data"], n_prior=ft["n_prior"], proj_ok=round(pi["ok"], 3), secs=round(time.time() - t0, 1), info=con["info"])
    return ev, Vr, ft, pi


def cmd_sweep(a):
    st = a.get("set", "tune"); tag = a.get("tag", "sw")
    heads = a["heads"].split(",") if a.get("heads") else {"tune": FM.HEADS_TUNE, "test": FM.HEADS_TEST, "all": FM.HEADS_TUNE + FM.HEADS_TEST}[st]
    cfgs = a.get("opts", "").split(";")
    M = gt_model(); cache = []
    print("%s sweep %s 相機 FM_CAM=%s，%d 組" % (KEY, st, os.environ.get("FM_CAM", "ba"), len(cfgs)), flush=True)
    for h in heads:
        t0 = time.time()
        case = FM.gt_case(h)
        meas = PN.measure_case(case, M["V"], M["skinT"], "gt", dict(PN.DEF))
        rings = gt_rings(case, meas, parse_opt(cfgs[0]))
        cache.append((case, meas, rings))
        print("  量測 %s %.0f s" % (h, time.time() - t0), flush=True)
    allres = {}
    for c in cfgs:
        opt = parse_opt(c); rows = []
        for case, meas, rings in cache:
            con = gather(case, M["V"], M["T"], M["skinT"], "gt", opt, meas=meas, rings=rings)
            ev, Vr, ft, pi = run_one(case, con, M, opt)
            rows.append(ev)
            print("    %s 固定 %.2f/%.2f 中線 %.2f 面 %.2f/%.2f/%.2f 偏%+.2f 點 %d+%d 根 %.2f %s %.0fs" % (
                case["h"], ev["fixed_med"], ev["fixed_p90"], ev["mid_rms"], ev["surf_med"], ev["surf_p90"], ev["surf_rms"], ev["surf_bias"],
                ev["n_data"], ev["n_prior"], ev["proj_ok"], con["info"], ev["secs"]), flush=True)
            if case["h"] in ("t01", "v01"):
                FM.save_mesh(os.path.join(OUTD, "gt_%s_%s.npz" % (case["h"], tag)), Vr, M["T"])
        s = FM.summarize(rows); allres[c or "預設"] = dict(summary=s, rows=rows, opt=opt)
        print(FM.fmt_row(("%s" % (c or "預設"))[:40], s), flush=True)
    FM.jsave(allres, os.path.join(OUTD, "sweep_%s_%s.json" % (tag, st)))


# ---------------------------------------------------------------------------------------------
# 4. 主角
# ---------------------------------------------------------------------------------------------
def hero_setup():
    """主角網格平移到模型座標（同 profile-network）"""
    case = FM.hero_case()
    Vh, Th = FM.hero_head_mesh()
    dm = case["dm"]
    names = [n for n in ("prn", "sn", "ls", "li", "pg", "nasion", "eye_in_R", "eye_in_L", "eye_out_R", "eye_out_L", "mouth_R", "mouth_L", "ala_R", "ala_L") if n in case["mp"]["points"]]
    XP = np.array([case["mp"]["points"][n]["xyz"] for n in names])
    Hm0 = F.raster_depth(Vh, Th, dm); best = None
    for dz in np.arange(-20, 20.01, 0.5):
        y = PN.field_at(np.where(np.isfinite(Hm0), Hm0, -1e3), dm, XP[:, 0], XP[:, 2] - dz)
        dy = np.median(XP[:, 1] - y); e = np.median(np.abs(XP[:, 1] - y - dy))
        if best is None or e < best[0]: best = (e, dy, dz)
    e, dy, dz = best
    shift = np.array([0.0, dy, dz])
    print("主角 GLB → 模型座標 dy %.2f dz %.2f（殘差 %.2f）" % (dy, dz, e), flush=True)
    return case, Vh + shift, Th, shift


def export_skin(V2, Vh, Th, shift, path_new, path_orig, eye_z=1585.442):
    """給 face_skin_render.py（kind=ict）的 npz（同 profile-network）"""
    Mg = FM.read_glb(os.path.join(FM.HERO, "01-hero.glb"))
    eyes = [k for k in Mg if k.lower() in ("low-poly", "high-poly") or k.lower().endswith("eyes")]
    VV, TT, TP = [V2], [Th], ["face"] * len(Th); VV0 = [Vh]; n0 = len(V2)
    for k in eyes:
        Ve, Te = Mg[k]; Ve = FM.gl_to_model(Ve) + shift
        VV.append(Ve); VV0.append(Ve); TT.append(Te + n0); TP += ["eyeR"] * len(Te); n0 += len(Ve)
    back = -shift + np.array([0, 0, 1597.5 - eye_z])
    for nm, VVx in ((path_new, VV), (path_orig, VV0)):
        if nm: np.savez_compressed(nm, V=(np.vstack(VVx) + back).astype(np.float32), T=np.vstack(TT).astype(np.int32), TP=np.array(TP))


def cmd_hero(a):
    opt = parse_opt(a.get("opt"))
    case, Vh, Th, shift = hero_setup()
    meas = PN.measure_case(case, Vh, Th, "hero", dict(PN.DEF))
    L2 = np.load(os.path.join(OUTD, "in", "hero_L2.npz"))
    rings = dict(P=L2["P"], zs=L2["zs"])
    # 檢查：face_slice 圈的中線前緣 vs 側面剪影中線
    Z, Y = meas["mid"]; Pr = L2["P"]
    fy = Pr[:, :, 1].max(1); dif = fy - np.interp(L2["zs"], Z, Y)
    zok = (L2["zs"] > meas["pts"]["pg"][2]) & (L2["zs"] < case["dm"].zp + 40)
    print("face_slice 圈最前 − 側面中線：中位 %.2f mm（z 在臉範圍 %d 層）" % (np.median(dif[zok]), zok.sum()), flush=True)
    sdf = TemplateSDF(Vh, Th)
    con = gather(case, Vh, Th, Th, "hero", opt, meas=meas, rings=rings)
    print("截面點", con["info"], flush=True)
    ft = fit(con, Vh, Th, opt, sdf)
    V2, pi = project_verts(ft["phi"], Vh, Th, con["box"], opt)
    d = np.linalg.norm(V2 - Vh, axis=1); mv = d > 1e-6
    print("主角變形：|位移| 中位 %.2f P90 %.2f 最大 %.2f（動 %d 頂點，根找到 %.2f）" % (np.median(d[mv]), np.quantile(d[mv], .9), d.max(), mv.sum(), pi["ok"]), flush=True)
    np.savez_compressed(os.path.join(OUTD, "hero_mesh.npz"), V=V2.astype(np.float32), T=Th.astype(np.int32), V0=Vh.astype(np.float32),
                        P=con["P"], N=con["N"], kind=con["kind"], X=ft["X"], K=ft["K"], disp=pi["disp"], used=pi["used"])
    FM.jsave(dict(info=con["info"], opt=opt, shift=shift, n_data=ft["n_data"], n_prior=ft["n_prior"]), os.path.join(OUTD, "hero_info.json"))
    export_skin(V2, Vh, Th, shift, os.path.join(OUTD, "hero_skin_nc.npz"), os.path.join(OUTD, "hero_skin_orig.npz"))
    FM.write_obj(os.path.join(OUTD, "hero_head_nc.obj"), V2, Th)
    # 圖用的 marching cubes（純 HRBF 的樣子）
    try:
        mv_, mt_ = marching(ft["phi"], con["box"], 72)
        np.savez_compressed(os.path.join(OUTD, "hero_mc.npz"), V=mv_.astype(np.float32), T=mt_.astype(np.int32))
        print("marching cubes", mv_.shape, mt_.shape, flush=True)
    except Exception as e:
        print("marching cubes 失敗", e)


# ---------------------------------------------------------------------------------------------
# 5. 過程圖（一顆標準答案頭 v01）
# ---------------------------------------------------------------------------------------------
def cmd_figs(a):
    """DGX：算圖用資料 → figdata.npz（容器沒有 matplotlib，畫圖在本機用 plot 子指令）"""
    opt = parse_opt(a.get("opt")); h = a.get("head", "v01")
    M = gt_model()
    case = FM.gt_case(h)
    meas = PN.measure_case(case, M["V"], M["skinT"], "gt", dict(PN.DEF))
    con = gather(case, M["V"], M["T"], M["skinT"], "gt", opt, meas=meas)
    ev, Vr, ft, pi = run_one(case, con, M, opt)
    ev0, Vr0, ft0, _ = run_one(case, con, M, dict(opt, mode="abs"))
    Va, H = FM.head_aligned(h, case["sim"])
    dm = case["dm"]
    Dt = F.raster_depth(Va, H["T"], dm); Dm = F.raster_depth(M["V"], M["T"], dm); Dr = F.raster_depth(Vr, M["T"], dm)
    X, Z = np.meshgrid(dm.xs, dm.zs)
    roi = np.isfinite(Dt) & np.isfinite(Dm) & (np.abs(X) < 45) & (Z > dm.zp - 110) & (Z < dm.zp + 22) & (Dt > Dm - 25)
    ys = np.linspace(con["box"][2] - 40, con["box"][2] + 60, 160); zs = np.linspace(con["box"][0] - 5, con["box"][1] + 5, 200)
    Yg, Zg = np.meshgrid(ys, zs)
    fz = ft0["phi"](np.stack([np.zeros(Yg.size), Yg.ravel(), Zg.ravel()], 1)).reshape(Yg.shape)
    mv_, mt_ = marching(ft0["phi"], con["box"], 56)
    uv = F.project(meas["cams"]["front"], con["P"])
    img = case["imgs"]["front"].astype(np.uint8)
    np.savez_compressed(os.path.join(OUTD, "figdata.npz"), img=img, uv=uv, kind=con["kind"], X=ft["X"], K=ft["K"], N=ft["N"],
                        X0=ft0["X"], K0=ft0["K"], Yg=Yg, Zg=Zg, fz=fz, mv=mv_, mt=mt_, Em=np.where(roi, Dm - Dt, np.nan), Er=np.where(roi, Dr - Dt, np.nan),
                        xs=dm.xs, zs=dm.zs, zp=dm.zp, n_data=ft["n_data"], n_prior=ft["n_prior"], h=h,
                        ev=json.dumps(dict(res=ev, abs=ev0), default=str))
    print("存 figdata", ev["surf_med"], ev0["surf_med"])


def cmd_plot(a):
    """本機：figdata.npz → 過程圖 png"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Microsoft JhengHei", "Noto Sans CJK TC", "sans-serif"]; plt.rcParams["axes.unicode_minus"] = False
    d = np.load(a["data"], allow_pickle=True)
    cols = {0: "#d62728", 1: "#1f77b4", 2: "#2ca02c", 3: "#ff7f0e", 4: "#000000", 9: "#bbbbbb"}
    names = {0: "矢狀面（側面剪影中線）", 1: "冠狀面（正面外輪廓）", 2: "斜截面（±25° 輪廓 rim）", 3: "水平層", 4: "具名點（BA）", 9: "模板先驗點（弱）"}
    fig = plt.figure(figsize=(15, 10.2))
    ax = fig.add_subplot(2, 3, 1); ax.imshow(d["img"]); uv = d["uv"]; kd = d["kind"]
    for k in (0, 1, 2, 3, 4):
        m = kd == k
        if m.any(): ax.scatter(uv[m, 0], uv[m, 1], s=3, c=cols[k], label=names[k])
    ax.set_xlim(uv[:, 0].min() - 80, uv[:, 0].max() + 80); ax.set_ylim(uv[:, 1].max() + 60, uv[:, 1].min() - 60)
    ax.set_title("① 各方向的截面投到正面照上\n（斜截面來自 ±25° 照片、中線來自側面照）", fontsize=10); ax.axis("off"); ax.legend(fontsize=7, loc="lower left", markerscale=3)
    ax = fig.add_subplot(2, 3, 2, projection="3d"); X, K, Nn = d["X"], d["K"], d["N"]
    for k in (9, 0, 1, 2, 4):
        m = K == k
        if m.any(): ax.scatter(X[m, 0], X[m, 1], X[m, 2], s=2 if k == 9 else 4, c=cols[k], alpha=0.3 if k == 9 else 1)
    for k in (0, 1, 2):
        m = np.flatnonzero(K == k)[::4]
        ax.quiver(X[m, 0], X[m, 1], X[m, 2], Nn[m, 0], Nn[m, 1], Nn[m, 2], length=7, color=cols[k], linewidth=0.6)
    ax.view_init(elev=12, azim=35); ax.set_box_aspect((1, 0.8, 1.1)); ax.set_axis_off()
    n = len(X); ax.set_title("② 每個截面點加法向（箭頭），灰＝模板先驗點\n資料 %d＋先驗 %d 點 → HRBF 方程 %d 條" % (int(d["n_data"]), int(d["n_prior"]), 4 * n + 4), fontsize=10)
    ax = fig.add_subplot(2, 3, 3)
    ax.contourf(d["Yg"], d["Zg"], np.clip(d["fz"], -15, 15), levels=np.linspace(-15, 15, 31), cmap="RdBu_r")
    ax.contour(d["Yg"], d["Zg"], d["fz"], levels=[0], colors="k", linewidths=1.5)
    m = (np.abs(d["X0"][:, 0]) < 1.5) & (d["K0"] < 9); ax.scatter(d["X0"][m, 1], d["X0"][m, 2], s=5, c="#d62728", label="中線截面點")
    ax.set_aspect("equal"); ax.set_xlabel("Y（往前）mm"); ax.set_ylabel("Z mm"); ax.legend(fontsize=8)
    ax.set_title("③ 純 HRBF 隱函數 f 在中線平面\n（藍＝裡面、紅＝外面，黑線＝f=0 的臉）", fontsize=10)
    ax = fig.add_subplot(2, 3, 4, projection="3d"); mv, mt = d["mv"], d["mt"]
    ax.plot_trisurf(mv[:, 0], mv[:, 1], mv[:, 2], triangles=mt, color="#d8b8a8", linewidth=0, antialiased=False, shade=True)
    ax.view_init(elev=8, azim=60); ax.set_box_aspect((1, 0.8, 1.1)); ax.set_axis_off()
    ax.set_title("④ 純 HRBF 用 marching cubes（56³）取出的曲面\n（正式輸出改成「模板頂點沿法向投到 Φ=0」）", fontsize=10)
    ev = json.loads(str(d["ev"]))
    for i, (E, ttl) in enumerate(((d["Em"], "⑤ 中性模型（不改）"), (d["Er"], "⑥ 殘差 HRBF 投回模板（主版本）"))):
        ax = fig.add_subplot(2, 3, 5 + i)
        im = ax.imshow(E, origin="lower", extent=(d["xs"][0], d["xs"][-1], d["zs"][0], d["zs"][-1]), cmap="RdBu_r", vmin=-6, vmax=6)
        zp = float(d["zp"]); ax.set_xlim(-50, 50); ax.set_ylim(zp - 115, zp + 25)
        q = np.nanquantile(np.abs(E), [.5, .9])
        ax.set_title("%s\n正面深度誤差 中位 %.1f／P90 %.1f mm" % (ttl, q[0], q[1]), fontsize=10)
        plt.colorbar(im, ax=ax, fraction=0.04, label="重建 − 真值 Y（mm）")
    fig.suptitle("非平行截面重建（醫學影像 Hermite RBF）：標準答案頭 %s（FM_CAM=ba）" % str(d["h"]), fontsize=14)
    fig.tight_layout(); fig.savefig(a["out"], dpi=110, facecolor="white"); print("存", a["out"])


def main():
    cmd = sys.argv[1]; a = {}
    it = iter(sys.argv[2:])
    for k in it:
        if k.startswith("--"): a[k[2:]] = next(it)
    if cmd != "plot": os.makedirs(OUTD, exist_ok=True)
    if cmd == "sweep": cmd_sweep(a)
    elif cmd == "hero": cmd_hero(a)
    elif cmd == "figs": cmd_figs(a)
    elif cmd == "plot": cmd_plot(a)
    else: raise SystemExit("未知指令 " + cmd)


if __name__ == "__main__":
    main()
