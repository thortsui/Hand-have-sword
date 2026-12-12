# 方法 krig：地形式內插 ——「趨勢面＋殘差克利金（Kriging）」
#   借用地理／測量製圖做數值高程模型（DEM）的標準流程：
#     趨勢面（trend）＝中性臉模型的正面深度圖 Y(x,z)（標準答案用 ICT 中性 m00、主角用正式主角頭）；
#     測站（station）＝照片上「量得到」的高程差（殘差＝量測 Y − 趨勢 Y），全部來自剪影，不用 AI：
#       a) 側面剪影：每一列的最前點 → 中線 (x≈0, z) 的 Y（像地形圖的山脊斷線）；
#       b) 3/4 剪影（臉那一邊）：每一列「照片輪廓」跟「模型輪廓生成點」的水平差 Δ⊥（mm），
#          輪廓法線 n＝相機水平軸（朝外），曲面往前 ΔY 會讓輪廓外移 ΔY·n_y → 測站 ΔY＝Δ⊥／n_y；
#       c) （變體 +pts）具名標點三角化（不加先驗的線性三角化）當散點測站。
#     殘差場用簡單克利金（零均值＝離測站遠就回到趨勢面）內插，共變異數＝高斯（各向異性：橫向 ℓx、縱向 ℓz），
#     每個測站有自己的 nugget（量測誤差）。輸出＝趨勢網格的朝前頂點加上 ΔY（附克利金標準差圖）。
# 用法（DGX face-more 容器）：
#   python -X utf8 /fm/src/face_more_krig.py gt [--set tune|test|all] [--lx 10] [--lz 6] [--sf 4] [--pts 0] [--tag _x]
#   python -X utf8 /fm/src/face_more_krig.py hero [同上參數]
import os, sys, time, json, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M
import face_pointdepth as F

OUT = os.path.join(M.FM, "out", "krig")


def stations(case, Vt, Tt, Dt, pts=False, sig_side=1.0, sig_c=1.5, sig_p=3.0, xmin_c=30.0):
    """回傳 S：array (n,5)＝x, z, 殘差 ΔY, σ, 種類(0 側面 1 3/4 輪廓 2 標點)"""
    dm = case["dm"]; cams = case["cams"]; mp = case["mp"]["points"]
    zp = dm.zp
    zme = mp["me"]["xyz"][2] if "me" in mp else zp - 120
    band = np.abs(dm.xs) <= 3.0
    from scipy.ndimage import maximum_filter1d
    with np.errstate(all="ignore"):
        prof = np.nanmax(Dt[:, band], 1)
    # 唇縫那幾列趨勢面的中線帶會「看穿」到口腔（Y 掉很多）→ 用 ±1.5 mm 的最大值濾波補起來（側面剪影看到的是外形）
    prof = maximum_filter1d(np.where(np.isfinite(prof), prof, -1e9), 7)
    prof[prof < -1e8] = np.nan
    S = []
    # a) 側面
    c = cams["side"]; m = M.silhouette_mask(case["imgs"]["side"], case["bg"]); L_, R_ = M.row_extremes(m)
    face_right = c["R"][0][1] > 0                       # +Y（臉朝前）投到畫面右邊
    arr = R_ if face_right else L_
    A2 = np.array([[c["R"][0][1], c["R"][0][2]], [c["R"][1][1], c["R"][1][2]]])
    for z in np.arange(zme + 2, zp + 20, 1.0):
        # 這個高度在照片的列：用模型中線點投影求 v（列幾乎只跟 z 有關）
        v = M.project(c, np.array([0.0, float(np.nan_to_num(np.interp(z, dm.zs, prof), nan=150.0)), z]))[0][1]
        k = int(np.floor(v))
        if k < 0 or k >= len(arr) - 1 or not np.isfinite(arr[k]) or not np.isfinite(arr[k + 1]): continue
        u = arr[k] + (arr[k + 1] - arr[k]) * (v - k)
        if u <= 1 or u >= m.shape[1] - 1: continue
        b = np.array([(u - c["t"][0]) / c["s"] - c["R"][0][0] * (0 - F.C0[0]), (v - c["t"][1]) / c["s"] - c["R"][1][0] * (0 - F.C0[0])])
        yz = np.linalg.solve(A2, b) + F.C0[1:]
        pt = np.interp(yz[1], dm.zs, prof)
        if np.isfinite(pt) and abs(yz[0] - pt) < 15:
            S.append((0.0, yz[1], yz[0] - pt, sig_side, 0))
    # b) 3/4 輪廓（臉那一邊）
    N = M.vert_normals(Vt, Tt)
    E = M.mesh_edges(Tt)
    for vw in ("q34L", "q34R"):
        c = cams[vw]; m = M.silhouette_mask(case["imgs"][vw], case["bg"]); L_, R_ = M.row_extremes(m)
        sgn = 1 if c["R"][0][1] > 0 else -1              # 朝外方向 n＝sgn·R[0] 要有正的 Y（臉那一邊）
        ny = sgn * c["R"][0][1]
        arr = R_ if sgn > 0 else L_
        uv = M.project(c, Vt)
        ez = zp; v_eye = M.project(c, np.array([0, 140.0, ez]))[0][1]; v_chin = M.project(c, np.array([0, 140.0, zme]))[0][1]
        rows_ = np.arange(int(min(v_eye, v_chin)), int(max(v_eye, v_chin)), 4.0)
        for (rr, um, ia, ib, lm_) in M.mesh_row_extreme(uv, E, rows_, sgn):
            k = int(rr)
            if not np.isfinite(arr[k]): continue
            ui = arr[k]
            if ui <= 1 or ui >= m.shape[1] - 1: continue
            dperp = sgn * (ui - um) / c["s"]
            P = (1 - lm_) * Vt[ia] + lm_ * Vt[ib]
            if (1 - lm_) * N[ia, 1] + lm_ * N[ib, 1] < -0.2: continue       # 後腦那一側的輪廓不要
            if abs(P[0]) < xmin_c: continue                 # 鼻子、嘴唇那幾列 3/4 剪影是鼻唇側面，不是臉頰 → 交給側面剖面
            dy = dperp / ny
            if abs(dy) > 15: continue                      # 明顯對錯輪廓的測站丟掉
            S.append((P[0], P[2], dy, sig_c / ny, 1))
    # c) 標點三角化（變體）
    if pts:
        obs = F.load_obs(case["lab"], types=("fixed",))
        byn = {}
        for o in obs: byn.setdefault(o[1], []).append(o)
        for n, ol in byn.items():
            if len(ol) < 2: continue
            A, bb = [], []
            for (v, _, u, vv, su, sv) in ol:
                c = cams[v]
                for ax, (val, sg) in enumerate(((u, su), (vv, sv))):
                    if sg >= 1e3: continue
                    A.append(c["s"] * c["R"][ax] / sg); bb.append((val - c["t"][ax] + c["s"] * c["R"][ax] @ F.C0) / sg)
            if len(A) < 4: continue
            X = np.linalg.lstsq(np.array(A), np.array(bb), rcond=None)[0]
            yt = M.sample_grid(Dt, dm, X[0], X[2])
            if np.isfinite(yt) and abs(X[0]) < 60:
                S.append((X[0], X[2], X[1] - yt, sig_p, 2))
    return np.array(S, float)


def krige(S, xq, zq, lx, lz, sf):
    """簡單克利金（零均值）：回傳 (預測 ΔY, 標準差)"""
    def K(a, b):
        dx = (a[:, None, 0] - b[None, :, 0]) / lx; dz = (a[:, None, 1] - b[None, :, 1]) / lz
        return sf ** 2 * np.exp(-0.5 * (dx ** 2 + dz ** 2))
    P = S[:, :2]
    Kss = K(P, P) + np.diag(S[:, 3] ** 2)
    L = np.linalg.cholesky(Kss)
    alpha = np.linalg.solve(L.T, np.linalg.solve(L, S[:, 2]))
    Q = np.stack([xq, zq], 1)
    out = np.zeros(len(Q)); sd = np.zeros(len(Q))
    for i in range(0, len(Q), 20000):
        Kq = K(Q[i:i + 20000], P)
        out[i:i + 20000] = Kq @ alpha
        vq = np.linalg.solve(L, Kq.T)
        sd[i:i + 20000] = np.sqrt(np.maximum(sf ** 2 - (vq ** 2).sum(0), 0))
    return out, sd


def apply(Vt, Tt, S, lx, lz, sf):
    N = M.vert_normals(Vt, Tt)
    w = np.clip((N[:, 1] - 0.05) / 0.3, 0, 1)              # 朝前的頂點才動，側面漸弱
    w = w * w * (3 - 2 * w)
    d, sd = krige(S, Vt[:, 0], Vt[:, 2], lx, lz, sf)
    V = Vt.copy(); V[:, 1] += w * d
    return V, d, sd


def run_case(case, Vt, Tt, P):
    Dt = F.raster_depth(Vt, Tt, case["dm"])
    S = stations(case, Vt, Tt, Dt, pts=P["pts"])
    V, d, sd = apply(Vt, Tt, S, P["lx"], P["lz"], P["sf"])
    return V, S, d, sd


def run_gt(heads, P, tag):
    rows, t0 = [], time.time()
    Vm, Tm = M.model_mesh()
    for h in heads:
        case = M.gt_case(h)
        V, S, d, sd = run_case(case, Vm, Tm, P)
        r = M.evaluate(V, Tm, case, "krig"); r["n_st"] = [int((S[:, 4] == k).sum()) for k in range(3)]
        rows.append(r)
        print("  %s 測站 %s 固定 %.2f/%.2f 中線 %.2f 面 %.2f/%.2f/%.2f 偏 %+.2f (%.0f s)" % (
            h, r["n_st"], r["fixed_med"], r["fixed_p90"], r["mid_rms"], r["surf_med"], r["surf_p90"], r["surf_rms"], r["surf_bias"], time.time() - t0), flush=True)
        if h in ("t01", "v01"):
            M.save_mesh(os.path.join(OUT, "gt_%s%s.npz" % (h, tag)), V, Tm)
            np.save(os.path.join(OUT, "gt_%s%s_stations.npy" % (h, tag)), S)
    s = M.summarize(rows)
    print(M.fmt_row("krig" + tag, s))
    M.jsave(dict(rows=rows, summary=s, params=P), os.path.join(OUT, "eval%s.json" % tag))
    return s


def run_hero(P):
    case = M.hero_case()
    Vt, Tt = M.hero_head_mesh()
    V, S, d, sd = run_case(case, Vt, Tt, P)
    M.save_mesh(os.path.join(OUT, "hero.npz"), V, Tt)
    np.save(os.path.join(OUT, "hero_stations.npy"), S)
    # 示意圖用：正面格上的殘差場與標準差
    dm = case["dm"]
    X, Z = np.meshgrid(dm.xs[::2], dm.zs[::2])
    dg, sg = krige(S, X.ravel(), Z.ravel(), P["lx"], P["lz"], P["sf"])
    D0 = F.raster_depth(Vt, Tt, dm)
    np.savez_compressed(os.path.join(OUT, "hero_field.npz"), d=dg.reshape(X.shape), sd=sg.reshape(X.shape), xs=dm.xs[::2], zs=dm.zs[::2], trend=D0[::2, ::2])
    print("hero 測站 側面 %d、3/4 輪廓 %d、標點 %d；ΔY 範圍 %.1f～%.1f mm" % ((S[:, 4] == 0).sum(), (S[:, 4] == 1).sum(), (S[:, 4] == 2).sum(), d.min(), d.max()))


if __name__ == "__main__":
    a = sys.argv[1:]; mode = a[0]; A = {a[i][2:]: a[i + 1] for i in range(1, len(a) - 1, 2)}
    P = dict(lx=float(A.get("lx", 10)), lz=float(A.get("lz", 6)), sf=float(A.get("sf", 4)), pts=A.get("pts", "0") == "1")
    if mode == "gt":
        st = A.get("set", "tune")
        heads = A["heads"].split(",") if "heads" in A else (M.HEADS_TUNE if st == "tune" else M.HEADS_TEST if st == "test" else M.HEADS_TUNE + M.HEADS_TEST)
        run_gt(heads, P, A.get("tag", "_" + st))
    else:
        run_hero(P)
