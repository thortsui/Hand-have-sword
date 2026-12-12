# 方法 hull：多視角剪影雕刻（visual hull／space carving）
#   四張照片（正面、3/4 左、3/4 右、側面）各抽前景剪影 → 1 mm 體素格投影到每張照片，落在任何一張剪影外就挖掉
#   → 剩下的體素＝「所有剪影的交集」→ 高斯平滑＋marching cubes 出網格。完全幾何、不用任何學習模型。
#   相機：標準答案用「真值點＋7.6 px 雜訊」解出的相機（跟點深度工具一樣）；主角用點深度工具 r02 的 BA 相機。
#   照片外（被畫面切掉）的體素不挖（未知）。
# 用法（DGX face-more 容器）：
#   python -X utf8 /fm/src/face_more_hull.py gt [--heads t01,...] [--set tune|test|all] [--vox 1.0] [--sig 1.0] [--shrink 0]
#   python -X utf8 /fm/src/face_more_hull.py hero
import os, sys, time, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M

OUT = os.path.join(M.FM, "out", "hull")


def carve(case, vox=1.0, views=("front", "q34L", "q34R", "side"), shrink=0.0, box=None):
    """回傳 (occ 體素（z,y,x）, xs, ys, zs, masks)"""
    import cv2
    zp = case["dm"].zp
    x0, x1, y0, y1, z0, z1 = box or (-105, 105, -110, 240, zp - 175, zp + 125)
    xs = np.arange(x0, x1 + 1e-6, vox); ys = np.arange(y0, y1 + 1e-6, vox); zs = np.arange(z0, z1 + 1e-6, vox)
    masks = {}
    for v in views:
        m = M.silhouette_mask(case["imgs"][v], case["bg"])
        if shrink > 0:
            k = int(round(shrink)) * 2 + 1
            m = cv2.erode(m.astype(np.uint8), np.ones((k, k), np.uint8)).astype(bool)
        masks[v] = m
    occ = np.ones((len(zs), len(ys), len(xs)), bool)
    X, Y = np.meshgrid(xs, ys)          # (ny, nx)
    for k, z in enumerate(zs):
        P = np.stack([X.ravel(), Y.ravel(), np.full(X.size, z)], 1)
        keep = np.ones(X.size, bool)
        for v in views:
            c = case["cams"][v]; m = masks[v]; H, W = m.shape
            uv = M.project(c, P)
            ui = np.floor(uv[:, 0]).astype(int); vi = np.floor(uv[:, 1]).astype(int)
            inside = (ui >= 0) & (ui < W) & (vi >= 0) & (vi < H)
            hit = np.zeros(X.size, bool)
            hit[inside] = m[vi[inside], ui[inside]]
            # 照片外：只有剪影碰到那一邊（頭被畫面切掉）才當「未知」不挖；剪影沒碰到的邊外面一定是背景
            unk = np.zeros(X.size, bool)
            unk |= (ui < 0) & m[:, 0].any(); unk |= (ui >= W) & m[:, -1].any()
            unk |= (vi < 0) & m[0, :].any(); unk |= (vi >= H) & m[-1, :].any()
            keep &= hit | (~inside & unk)
        occ[k] = keep.reshape(X.shape)
    return occ, xs, ys, zs, masks


def mesh_of(occ, xs, ys, zs, sig=1.0):
    from scipy.ndimage import gaussian_filter
    from skimage.measure import marching_cubes
    f = gaussian_filter(occ.astype(np.float32), sig) if sig > 0 else occ.astype(np.float32)
    f = np.pad(f, 1)            # 邊界封口（照片外的部分會變成平切面）
    vz = zs[1] - zs[0]
    verts, faces, _, _ = marching_cubes(f, 0.5, spacing=(vz, vz, vz))
    verts = verts - vz          # pad
    V = np.stack([verts[:, 2] + xs[0], verts[:, 1] + ys[0], verts[:, 0] + zs[0]], 1)
    T = faces[:, [0, 2, 1]]     # 法線朝外
    return V, T


def carve_model(V, T, case, base=None):
    """變體「剪影雕刻 ∩ 模型」：把模型（標準答案用中性臉 m00、主角用正式主角頭）超出剪影交集的部分往內推（只能變小）。
    做法：模型朝前的頂點（法線 Y>0.2）在 (x,z) 的 Y 取 min(模型, 交集正面深度)。"""
    import face_pointdepth as F
    Vm, Tm = (M.model_mesh() if base is None else base)
    Vm = Vm.copy()
    Dh = F.raster_depth(V, T, case["dm"])
    yh = M.sample_grid(Dh, case["dm"], Vm[:, 0], Vm[:, 2])
    N = M.vert_normals(Vm, Tm)
    sel = (N[:, 1] > 0.2) & np.isfinite(yh) & (Vm[:, 1] > yh)
    Vm[sel, 1] = yh[sel]
    return Vm, Tm


def run_gt(heads, vox, sig, shrink, tag):
    rows, rows2 = [], []
    t0 = time.time()
    for h in heads:
        case = M.gt_case(h)
        occ, xs, ys, zs, _ = carve(case, vox, shrink=shrink)
        V, T = mesh_of(occ, xs, ys, zs, sig)
        r = M.evaluate(V, T, case, "hull")
        rows.append(r)
        Vc, Tc = carve_model(V, T, case)
        rows2.append(M.evaluate(Vc, Tc, case, "hull_model"))
        print("  %s 頂點 %d  固定 %.2f/%.2f 中線 %.2f 面 %.2f/%.2f/%.2f 偏 %+.2f  (%.0f s)" % (
            h, len(V), r["fixed_med"], r["fixed_p90"], r["mid_rms"], r["surf_med"], r["surf_p90"], r["surf_rms"], r["surf_bias"], time.time() - t0), flush=True)
        if h in ("t01", "v01"):
            M.save_mesh(os.path.join(OUT, "gt_%s.npz" % h), V, T)
    s = M.summarize(rows); s2 = M.summarize(rows2)
    print(M.fmt_row("hull" + tag, s)); print(M.fmt_row("hull∩模型" + tag, s2))
    M.jsave(dict(rows=rows, summary=s, rows_model=rows2, summary_model=s2, vox=vox, sig=sig, shrink=shrink), os.path.join(OUT, "eval%s.json" % tag))
    return s


def run_hero(vox, sig, shrink):
    case = M.hero_case()
    occ, xs, ys, zs, masks = carve(case, vox, shrink=shrink)
    V, T = mesh_of(occ, xs, ys, zs, sig)
    M.save_mesh(os.path.join(OUT, "hero.npz"), V, T)
    np.savez_compressed(os.path.join(OUT, "hero_masks.npz"), **{v: m for v, m in masks.items()})
    # 正面深度圖（給示意圖用）
    import face_pointdepth as F
    D = F.raster_depth(V, T, case["dm"])
    np.savez_compressed(os.path.join(OUT, "hero_depth.npz"), D=D, xs=case["dm"].xs, zs=case["dm"].zs)
    print("hero 網格 頂點 %d 面 %d" % (len(V), len(T)))


def figdata():
    """示意圖資料：標準答案 t01（真相機）在鼻子高度的一層水平切面：剪影交集 vs 真的截面"""
    case = M.gt_case("t01")
    zp = case["dm"].zp
    out = {}
    for name, dz in (("nose", -40.0), ("eye", 0.0), ("mouth", -68.0)):
        z = zp + dz
        occ, xs, ys, zs, _ = carve(case, 0.5, box=(-105, 105, -110, 240, z, z))
        Va, H = M.head_aligned("t01", case["sim"])
        A, B, Cc = Va[H["T"][:, 0]], Va[H["T"][:, 1]], Va[H["T"][:, 2]]
        segs = []
        for P, Q in ((A, B), (B, Cc), (Cc, A)):
            dP, dQ = P[:, 2] - z, Q[:, 2] - z
            m = dP * dQ < 0
            w = dP[m] / (dP[m] - dQ[m])
            segs.append(P[m] + (Q[m] - P[m]) * w[:, None])
        out[name] = dict(occ=occ[0], xs=xs, ys=ys, sec=np.concatenate(segs)[:, :2], z=z)
    np.savez_compressed(os.path.join(OUT, "fig_slices.npz"), **{"%s_%s" % (k, kk): vv for k, v in out.items() for kk, vv in v.items()})
    print("figdata ok")


if __name__ == "__main__":
    a = sys.argv[1:]; mode = a[0]; A = {a[i][2:]: a[i + 1] for i in range(1, len(a) - 1, 2)}
    vox = float(A.get("vox", 1.0)); sig = float(A.get("sig", 1.0)); shrink = float(A.get("shrink", 0))
    if mode == "figdata":
        figdata()
    elif mode == "gt":
        st = A.get("set", "tune")
        heads = A["heads"].split(",") if "heads" in A else (M.HEADS_TUNE if st == "tune" else M.HEADS_TEST if st == "test" else M.HEADS_TUNE + M.HEADS_TEST)
        run_gt(heads, vox, sig, shrink, A.get("tag", "_" + st))
    else:
        run_hero(vox, sig, shrink)
