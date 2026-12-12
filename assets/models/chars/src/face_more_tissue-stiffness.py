# 方法 tissue-stiffness：軟組織厚度表當克利金的「變形剛度」（法醫顏面重建的解剖先驗）
#   想法：皮膚貼骨的地方（額、眉間、鼻根、鼻樑、顴骨）軟組織薄 → 外形跟著骨頭走，人跟人之間只會整片一起動；
#         頰、唇、頦唇溝這些軟組織厚的地方 → 局部變化多、變異大。
#   做法：krig（趨勢面＝中性臉＋殘差克利金）的高斯核原本整張臉同一個變程、同一個 sill；
#         這裡改成「非穩態」核（Paciorek–Schervish 2004）：每一點的變程 ℓ(p)＝ℓ0·(t(p)/t_ref)^(−α)（組織越厚變程越短），
#         sill σ(p)＝sf·(SD(p)/SD_ref)^β（組織厚度的族群 SD 越大，允許的變異越大）。α＝β＝0 就是原本的 krig（均勻核）。
#   t(p)、SD(p)：約 30 個顱面測點的成年男性軟組織厚度表（族群平均，公開文獻；見 TISSUE 表與 NOTES），
#         測點位置用模板的具名點換算，在 (x,z) 上用高斯加權平均內插成整張圖（左右對稱）。
#   測站、趨勢面、輸出方式全部沿用 face_more_krig.py（只 import，不改）。
# 用法（DGX face-more 容器）：
#   python -X utf8 /fm/src/face_more_tissue-stiffness.py gt [--set tune|test] [--a 1] [--b 1] [--tag x]
#   python -X utf8 /fm/src/face_more_tissue-stiffness.py hero [--a 1] [--b 1]
import os, sys, time, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M
import face_more_krig as K
F = M.F

KEY = "tissue-stiffness"
OUT = os.path.join(M.FM, "out", KEY)
LX, LZ, SF = 15.0, 8.0, 4.0          # krig 的最佳設定（調整組選的），這裡不再動

# ---------------------------------------------------------------------------------------------
# 軟組織厚度表（成年男性，mm：平均、SD）。數值是 Stephan & Simpson 2008（T-Table 統合）、De Greef 2006、
# 以及東亞（日、韓、中）研究常見值的近似整理；族群平均，不是任何一個人的臉。位置：用模板具名點換算（dx, dz 相對於基準點）。
#   名稱, 平均, SD, 位置函式（mp → [(x, z), ...]，左右兩邊都列）
# ---------------------------------------------------------------------------------------------
def tissue_points(P):
    p = lambda n: np.array(P[n], float)
    xe = abs(p("eye_out_R")[0]); xp = abs(p("pupil_R")[0]) if "pupil_R" in P else (abs(p("eye_out_R")[0]) + abs(p("eye_in_R")[0])) / 2
    xm = abs(p("mouth_R")[0]); ze = (p("eye_in_R")[2] + p("eye_out_R")[2]) / 2
    zg, zn, zprn, zsn, zls, zsto, zli, zsl, zpg, zme = [p(n)[2] for n in ("g", "nasion", "prn", "sn", "ls", "sto", "li", "sl", "pg", "me")]
    za = p("ala_R")[2]; xa = abs(p("ala_R")[0])
    mid = lambda z: [(0.0, z)]
    both = lambda x, z: [(x, z), (-x, z)]
    T = [
        ("額結節 frontal eminence", 4.5, 1.1, both(28, zg + 28)),
        ("額中 metopion", 4.8, 1.1, mid(zg + 30)),
        ("眉間 glabella", 5.5, 1.1, mid(zg)),
        ("鼻根 nasion", 6.5, 1.4, mid(zn)),
        ("鼻樑 rhinion", 2.8, 0.9, mid(zn + 0.6 * (zprn - zn))),
        ("鼻背側 nasal side", 3.0, 1.0, both(9, zn + 0.5 * (zprn - zn))),
        ("鼻尖 pronasale（軟骨）", 10.0, 2.5, mid(zprn)),
        ("人中 mid-philtrum", 12.5, 2.2, mid((zsn + zls) / 2)),
        ("上唇 labrale sup.", 13.0, 2.4, mid(zls)),
        ("口裂 stomion", 13.5, 2.4, mid(zsto)),
        ("下唇 labrale inf.", 14.0, 2.3, mid(zli)),
        ("頦唇溝 mentolabial", 11.3, 1.9, mid(zsl)),
        ("頦前 pogonion", 11.5, 2.6, mid(zpg)),
        ("頦下 menton", 7.0, 2.2, mid(zme)),
        ("眶上 supraorbital", 6.3, 1.4, both(xp, ze + 12)),
        ("眶下 infraorbital", 6.5, 2.2, both(xp, ze - 11)),
        ("眶外 lateral orbit", 7.0, 1.8, both(xe + 4, ze)),
        ("顴骨 zygomatic", 7.5, 2.3, both(xe + 10, ze - 15)),
        ("顴下 malar", 12.0, 3.2, both(xp + 6, za)),
        ("鼻翼旁 alar side", 10.5, 2.5, both(xa + 6, za + 2)),
        ("口角 cheilion", 11.0, 2.4, both(xm, zsto)),
        ("上頰 supra-M2", 24.0, 4.6, both(xm + 14, (za + zsto) / 2)),
        ("下頰 infra-M2", 20.0, 5.0, both(xm + 13, zsl)),
        ("咬肌中 mid-masseter", 18.0, 4.5, both(56, zsto)),
        ("下顎角 gonion", 14.0, 4.8, both(58, zme + 22)),
        ("下顎中 mid-mandible", 10.0, 3.0, both(xm + 8, zme + 6)),
    ]
    rows = []
    for nm, t, sd, locs in T:
        for (x, z) in locs: rows.append((x, z, t, sd, nm))
    return rows


def tissue_field(rows, x, z, r=11.0):
    """(x,z) → 厚度 t、SD：測點高斯加權平均（半徑 r mm）；離所有測點都很遠的地方 → 表的中位數"""
    A = np.array([[a[0], a[1], a[2], a[3]] for a in rows])
    d2 = (x[:, None] - A[None, :, 0]) ** 2 + (z[:, None] - A[None, :, 1]) ** 2
    w = np.exp(-0.5 * d2 / r ** 2)
    w0 = 0.02
    t = (w @ A[:, 2] + w0 * np.median(A[:, 2])) / (w.sum(1) + w0)
    s = (w @ A[:, 3] + w0 * np.median(A[:, 3])) / (w.sum(1) + w0)
    return t, s


class TissueKernel:
    """非穩態高斯核（Paciorek–Schervish）：K(a,b)=σaσb·Π_k sqrt(2ℓaℓb/(ℓa²+ℓb²))·exp(−Σ_k d_k²/(ℓa_k²+ℓb_k²))"""
    def __init__(self, rows, a, b, lx=LX, lz=LZ, sf=SF, tref=None, sref=None):
        self.rows, self.a, self.b = rows, a, b
        self.lx, self.lz, self.sf = lx, lz, sf
        self.tref, self.sref = tref, sref

    def par(self, X):
        t, s = tissue_field(self.rows, X[:, 0], X[:, 1])
        g = (t / self.tref) ** (-self.a)
        g = np.clip(g, 0.4, 2.5)
        sig = self.sf * np.clip((s / self.sref) ** self.b, 0.3, 3.0)
        return np.stack([self.lx * g, self.lz * g, sig], 1)

    def K(self, A, PA, B, PB):
        out = PA[:, None, 2] * PB[None, :, 2]
        for k in (0, 1):
            la, lb = PA[:, None, k], PB[None, :, k]
            ss = la ** 2 + lb ** 2
            out = out * np.sqrt(2 * la * lb / ss) * np.exp(-(A[:, None, k] - B[None, :, k]) ** 2 / ss)
        return out


def krige_ns(S, xq, zq, ker):
    P = S[:, :2]; PP = ker.par(P)
    Kss = ker.K(P, PP, P, PP) + np.diag(S[:, 3] ** 2)
    L = np.linalg.cholesky(Kss)
    alpha = np.linalg.solve(L.T, np.linalg.solve(L, S[:, 2]))
    Q = np.stack([xq, zq], 1); PQ = ker.par(Q)
    out = np.zeros(len(Q)); sd = np.zeros(len(Q))
    for i in range(0, len(Q), 20000):
        Kq = ker.K(Q[i:i + 20000], PQ[i:i + 20000], P, PP)
        out[i:i + 20000] = Kq @ alpha
        vq = np.linalg.solve(L, Kq.T)
        sd[i:i + 20000] = np.sqrt(np.maximum(PQ[i:i + 20000, 2] ** 2 - (vq ** 2).sum(0), 0))
    return out, sd


def make_kernel(mp_pts, a, b, dz=0.0):
    P = {n: (np.array(p["xyz"], float) + [0, 0, dz]).tolist() for n, p in mp_pts.items()}
    rows = tissue_points(P)
    # 參考值：臉部區（|x|<45、下巴到眼上 22 mm）的中位數 → α、β 只改「相對」分布，整體變程／sill 跟 krig 一樣
    ze = P["pupil_R"][2] if "pupil_R" in P else P["eye_in_R"][2]
    xs, zs = np.meshgrid(np.arange(-45, 46, 3.0), np.arange(P["me"][2], ze + 22, 3.0))
    t, s = tissue_field(rows, xs.ravel(), zs.ravel())
    return TissueKernel(rows, a, b, tref=float(np.median(t)), sref=float(np.median(s))), rows


def apply_ns(Vt, Tt, S, ker):
    N = M.vert_normals(Vt, Tt)
    w = np.clip((N[:, 1] - 0.05) / 0.3, 0, 1); w = w * w * (3 - 2 * w)
    d, sd = krige_ns(S, Vt[:, 0], Vt[:, 2], ker)
    V = Vt.copy(); V[:, 1] += w * d
    return V, d, sd


def run_gt(heads, a, b, tag):
    Vm, Tm = M.model_mesh()
    rows_u, rows_t, t0 = [], [], time.time()
    for h in heads:
        case = M.gt_case(h)
        Dt = F.raster_depth(Vm, Tm, case["dm"])
        S = K.stations(case, Vm, Tm, Dt, pts=True)
        ker, _ = make_kernel(case["mp"]["points"], a, b)
        ker0, _ = make_kernel(case["mp"]["points"], 0.0, 0.0)
        Vu, _, _ = apply_ns(Vm, Tm, S, ker0)
        Vt_, _, _ = apply_ns(Vm, Tm, S, ker)
        ru = M.evaluate(Vu, Tm, case, "uniform"); rt = M.evaluate(Vt_, Tm, case, "tissue")
        rows_u.append(ru); rows_t.append(rt)
        print("  %s 均勻 固定 %.2f/%.2f 中線 %.2f 面 %.2f/%.2f | 組織 固定 %.2f/%.2f 中線 %.2f 面 %.2f/%.2f (%.0f s)" % (
            h, ru["fixed_med"], ru["fixed_p90"], ru["mid_rms"], ru["surf_med"], ru["surf_p90"],
            rt["fixed_med"], rt["fixed_p90"], rt["mid_rms"], rt["surf_med"], rt["surf_p90"], time.time() - t0), flush=True)
        if h in ("t01", "v01"):
            M.save_mesh(os.path.join(OUT, "gt_%s%s.npz" % (h, tag)), Vt_, Tm)
    su, st = M.summarize(rows_u), M.summarize(rows_t)
    print(M.fmt_row("均勻核", su)); print(M.fmt_row("組織核 a%g b%g" % (a, b), st))
    M.jsave(dict(rows_uniform=rows_u, rows_tissue=rows_t, summary_uniform=su, summary_tissue=st, a=a, b=b), os.path.join(OUT, "eval%s.json" % tag))


def run_hero(a, b, cams_pkl=None):
    import pickle
    case = M.hero_case()
    Vt, Tt = M.hero_head_mesh()
    dz = 0.0
    if cams_pkl:      # featcurve 用固定點把相機對到 01-hero.glb 的模板（舊 model_points 座標系比模板高 12.4 mm）
        case["cams"] = pickle.load(open(cams_pkl, "rb"))["cams"]; dz = -12.4
        case["mp"] = dict(case["mp"]); case["mp"]["points"] = {n: dict(p, xyz=(np.array(p["xyz"]) + [0, 0, dz]).tolist()) for n, p in case["mp"]["points"].items()}
    Dt = F.raster_depth(Vt, Tt, case["dm"])
    S = K.stations(case, Vt, Tt, Dt, pts=True)
    ker, rows = make_kernel(case["mp"]["points"], a, b)
    ker0, _ = make_kernel(case["mp"]["points"], 0.0, 0.0)
    V, d, sd = apply_ns(Vt, Tt, S, ker)
    V0, d0, _ = apply_ns(Vt, Tt, S, ker0)
    M.save_mesh(os.path.join(OUT, "hero.npz"), V, Tt)
    M.save_mesh(os.path.join(OUT, "hero_uniform.npz"), V0, Tt)
    np.save(os.path.join(OUT, "hero_stations.npy"), S)
    dm = case["dm"]
    X, Z = np.meshgrid(dm.xs[::2], dm.zs[::2])
    tf, sfd = tissue_field(rows, X.ravel(), Z.ravel())
    pf = ker.par(np.stack([X.ravel(), Z.ravel()], 1))
    dg, sg = krige_ns(S, X.ravel(), Z.ravel(), ker)
    dg0, sg0 = krige_ns(S, X.ravel(), Z.ravel(), ker0)
    np.savez_compressed(os.path.join(OUT, "hero_field.npz"), t=tf.reshape(X.shape), tsd=sfd.reshape(X.shape), lx=pf[:, 0].reshape(X.shape),
                        sig=pf[:, 2].reshape(X.shape), d=dg.reshape(X.shape), sd=sg.reshape(X.shape), d0=dg0.reshape(X.shape), sd0=sg0.reshape(X.shape),
                        xs=dm.xs[::2], zs=dm.zs[::2], trend=F.raster_depth(Vt, Tt, dm)[::2, ::2],
                        lm=np.array([[r[0], r[1], r[2], r[3]] for r in rows]))
    face = (Vt[:, 1] > 60)
    print("hero 測站 %d；ΔY 組織核 %.1f～%.1f、均勻核 %.1f～%.1f mm；兩者差 中位 %.2f、最大 %.2f mm" % (
        len(S), d.min(), d.max(), d0.min(), d0.max(), np.median(np.abs(V[face, 1] - V0[face, 1])), np.abs(V[:, 1] - V0[:, 1]).max()))


if __name__ == "__main__":
    a_ = sys.argv[1:]; mode = a_[0]; A = {a_[i][2:]: a_[i + 1] for i in range(1, len(a_) - 1, 2)}
    a, b = float(A.get("a", 1)), float(A.get("b", 1))
    if mode == "gt":
        st = A.get("set", "tune")
        heads = A["heads"].split(",") if "heads" in A else (M.HEADS_TUNE if st == "tune" else M.HEADS_TEST)
        run_gt(heads, a, b, A.get("tag", "_%s_a%g_b%g" % (st, a, b)))
    else:
        run_hero(a, b, A.get("cams"))
