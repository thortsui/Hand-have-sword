# -*- coding: utf-8 -*-
# sil-deform（剪影驅動變形）：怪物版的 rim-poisson／featcurve 橡皮布。
# 在 bench 的參考視角下：模型剪影 vs 概念圖剪影 → 邊界點位移（沿法線找概念圖邊界＋概念圖邊界找最近模型邊界）
# → 薄板樣條（TPS，帶內部錨點、平滑）擬合成 2D 位移場 → 反覆 N 輪 → 套到所有頂點的螢幕座標 → 用原相機深度反投影回 3D。
# 深度（視線方向）沒有觀測：預設「局部比例推估」：z' = z̄ + (z − z̄)·k，k = sqrt(det J₂ᴅ) 截在 [0.85, 1.20]，
#   z̄ ＝ 螢幕上附近頂點（高斯 σ = 8% 物體高）的平均深度 → 某部位在畫面上變寬 k 倍，厚度也跟著變 k 倍；DEPTH=keep 則 z' = z。
# 只改 POSITION（法線、切線用變形的 Jacobian 轉），拓樸、UV、節點、材質、名字全部原樣。
# 用法：python sil_deform.py <id,...|monsters> [--out 資料夾] [--depth ratio|keep] [--iters 5] [--cap 0.10]
import os, sys, json, math, time
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.interpolate import RBFInterpolator
from scipy.spatial import cKDTree
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates

HERE = os.path.dirname(os.path.abspath(__file__))
BENCH = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
ROOT = os.path.abspath(os.path.join(BENCH, "..", "..", ".."))
sys.path.insert(0, HERE); sys.path.insert(0, BENCH)
import bench_score as B
from gltfio import Gltf

G2B = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)   # glTF Y-up → Blender Z-up
P = dict(iters=5, cap=0.10, search=0.12, step=0.04, smooth_px=6.0, anchor_depth=0.10, det_min=0.55, kmin=0.85, kmax=1.20,
         depth="ratio", det_total_min=0.30, tps_smooth=3000.0, anchor_smooth=40.0, sample_cell=4)


def opt(a, n, d=None): return a[a.index(n) + 1] if n in a else d


# ---------------------------------------------------------------- 模型載入（世界座標，Blender 軸）
class Model:
    def __init__(self, path):
        self.g = Gltf(path); j = self.g.j; W = self.g.node_world()
        self.inst = []   # (node, mesh, prim_idx, pos_acc, M(4x4 Blender 世界), offset, n)
        V, T = [], []; off = 0
        for ni, M in W.items():
            n = j["nodes"][ni]
            if "mesh" not in n: continue
            Mb = np.eye(4); Mb[:3, :3] = G2B @ M[:3, :3]; Mb[:3, 3] = G2B @ M[:3, 3]
            for pi, pr in enumerate(j["meshes"][n["mesh"]]["primitives"]):
                if pr.get("mode", 4) != 4: continue
                pa = pr["attributes"]["POSITION"]; p = self.g.read(pa)
                idx = self.g.read(pr["indices"]).ravel().astype(np.int64) if "indices" in pr else np.arange(len(p))
                V.append(p @ Mb[:3, :3].T + Mb[:3, 3]); T.append(idx.reshape(-1, 3) + off)
                self.inst.append(dict(node=ni, prim=pr, pos=pa, M=Mb, off=off, n=len(p))); off += len(p)
        self.V = np.concatenate(V); self.T = np.concatenate(T)


def raster(pts2, T, W, H, ss=2):
    im = Image.new("L", (W * ss, H * ss), 0); d = ImageDraw.Draw(im); q = pts2 * ss
    for t in T:
        d.polygon([tuple(q[t[0]]), tuple(q[t[1]]), tuple(q[t[2]])], fill=255)
    if ss > 1: im = im.resize((W, H), Image.BILINEAR)
    return im


def unproject(px, py, z, loc, tgt, lens, W, H):
    f, r, u = B.look_basis(loc, tgt); t = 18.0 / lens
    x = (px / (W / 2) - 1) * t * z; y = (1 - py / (H / 2)) * t * (H / W) * z
    return loc + np.outer(x, r) + np.outer(y, u) + np.outer(z, f)


# ---------------------------------------------------------------- 2D 剪影對應＋TPS 場
def boundary_samples(m, cell):
    e = m & ~B.erode(m); ys, xs = np.nonzero(e)
    key = (ys // cell) * 10000 + xs // cell; _, first = np.unique(key, return_index=True)
    return np.stack([xs[first], ys[first]], 1).astype(float) + 0.5


def correspondences(mm, cm, R, smooth_px, cell):
    """回傳 (模型邊界樣本點, 位移, 統計)。mm：模型遮罩（畫布），cm：概念圖遮罩。"""
    pts = boundary_samples(mm, cell)
    bl = gaussian_filter(mm.astype(float), 2.0); gy, gx = np.gradient(bl)
    nx = -map_coordinates(gx, [pts[:, 1] - .5, pts[:, 0] - .5], order=1); ny = -map_coordinates(gy, [pts[:, 1] - .5, pts[:, 0] - .5], order=1)
    nn = np.hypot(nx, ny) + 1e-9; N = np.stack([nx / nn, ny / nn], 1)
    H, W = cm.shape
    def C(p):
        x = np.clip(p[..., 0].astype(int), 0, W - 1); y = np.clip(p[..., 1].astype(int), 0, H - 1); return cm[y, x]
    inside = C(pts); D = np.zeros_like(pts); ok = np.zeros(len(pts), bool)
    ts = np.arange(1, int(R) + 1, dtype=float)
    for sgn, sel in ((1.0, inside), (-1.0, ~inside)):
        if not sel.any(): continue
        p, n = pts[sel], N[sel]
        ray = p[:, None, :] + sgn * ts[None, :, None] * n[:, None, :]
        hit = (C(ray) != (sgn > 0))   # 往外走找到概念圖外面／往內走找到概念圖裡面
        has = hit.any(1); k = hit.argmax(1)
        d = (sgn * (ts[k] - 0.5))[:, None] * n
        idx = np.flatnonzero(sel); D[idx[has]] = d[has]; ok[idx[has]] = True
    n_normal = int(ok.sum())
    # 概念圖邊界 → 最近模型邊界（補足凸出部位，例如角、尾巴尖）
    cpts = boundary_samples(cm, cell); tr = cKDTree(pts); dist, ii = tr.query(cpts)
    good = dist <= R
    extra_p, extra_d = pts[ii[good]], cpts[good] - pts[ii[good]]
    allp = np.concatenate([pts[ok], extra_p]); alld = np.concatenate([D[ok], extra_d])
    if not len(allp): return allp, alld, dict(n_model=len(pts), n_normal=0, n_concept=0, dropped=len(pts))
    # 鄰域平滑（高斯加權），去掉單點雜訊
    t2 = cKDTree(allp); nb = t2.query_ball_point(allp, 2.5 * smooth_px); Ds = np.zeros_like(alld)
    for i, l in enumerate(nb):
        l = np.asarray(l); w = np.exp(-((allp[l] - allp[i]) ** 2).sum(1) / (2 * smooth_px ** 2)); Ds[i] = (w[:, None] * alld[l]).sum(0) / w.sum()
    # 同一點重複 → 合併
    key = np.round(allp).astype(int); _, u = np.unique(key[:, 0] * 100000 + key[:, 1], return_index=True)
    st = dict(n_model=len(pts), n_normal=n_normal, n_concept=int(good.sum()), dropped=int(len(pts) - n_normal))
    return allp[u], Ds[u], st


class Field:
    """累積的 2D 位移場：q → q + Σ αₖ·φₖ(q)（逐輪套用），最後整體位移上限 cap（平滑截斷）。"""
    def __init__(self, cap): self.steps = []; self.cap = cap

    def apply(self, q, capped=True):
        q0 = q.copy(); q = q.copy()
        for a, rbf in self.steps: q = q + a * rbf(q)
        if capped:
            d = q - q0; m = np.linalg.norm(d, axis=1); s = np.where(m > self.cap, self.cap / (m + 1e-9), 1.0); q = q0 + d * s[:, None]
        return q

    def jac(self, q, h=0.5):
        fx1, fx0 = self.apply(q + [h, 0]), self.apply(q - [h, 0]); fy1, fy0 = self.apply(q + [0, h]), self.apply(q - [0, h])
        return np.stack([(fx1 - fx0) / (2 * h), (fy1 - fy0) / (2 * h)], 2)   # J[:, i, j] = ∂F_i/∂x_j


def fit_step(pts, D, mm, cm, prm, Hobj):
    dmax = prm["step"] * Hobj
    m = np.linalg.norm(D, axis=1); D = D * np.minimum(1, dmax / (m + 1e-9))[:, None]
    # 錨點：模型與概念圖都在的深內部（距離邊界 > anchor_depth×物體高）→ 位移 0（軟約束）；畫布四周 → 0
    both = mm & cm; dt = distance_transform_edt(both); H, W = mm.shape
    ys, xs = np.nonzero((dt > prm["anchor_depth"] * Hobj) & ((np.arange(H)[:, None] % 12 == 0) & (np.arange(W)[None] % 12 == 0)))
    anc = np.stack([xs, ys], 1).astype(float)
    bx = np.linspace(0, W, 9); by = np.linspace(0, H, 9)
    frame = np.array([(x, y) for x in bx for y in (0, H)] + [(x, y) for y in by[1:-1] for x in (0, W)], float)
    X = np.concatenate([pts, anc, frame]); Y = np.concatenate([D, np.zeros((len(anc) + len(frame), 2))])
    sm = np.concatenate([np.full(len(pts), prm["tps_smooth"]), np.full(len(anc), prm["anchor_smooth"]), np.full(len(frame), prm["anchor_smooth"])])
    return RBFInterpolator(X, Y, kernel="thin_plate_spline", smoothing=sm, degree=1)


def det_min_on(field_step, a, mm):
    ys, xs = np.nonzero(B.dilate(mm, 9)); sel = slice(None, None, max(1, len(xs) // 4000))
    q = np.stack([xs[sel], ys[sel]], 1).astype(float); h = 0.5
    fx1, fx0 = q + [h, 0] + a * field_step(q + [h, 0]), q - [h, 0] + a * field_step(q - [h, 0])
    fy1, fy0 = q + [0, h] + a * field_step(q + [0, h]), q - [0, h] + a * field_step(q - [0, h])
    J = np.stack([(fx1 - fx0) / (2 * h), (fy1 - fy0) / (2 * h)], 2)
    return float(np.min(J[:, 0, 0] * J[:, 1, 1] - J[:, 0, 1] * J[:, 1, 0]))


def iou(a, b): return float((a & b).sum() / max(1, (a | b).sum()))


# ---------------------------------------------------------------- 主流程
def process(eid, outdir, prm, log):
    refs = {e["id"]: e for e in B.load_refs()}; e = refs[eid]; views = B.load_views(); v = views[eid]
    mdl = Model(os.path.join(ROOT, e["model"])); V, T = mdl.V, mdl.T
    bmin, bmax = V[T.ravel()].min(0), V[T.ravel()].max(0)
    loc, tgt, lens = B.creature_cam(v, bmin, bmax); R = B.CRE_RES
    meta = json.load(open(os.path.join(BENCH, "results", "baseline", "raw", eid, "meta.json"), encoding="utf8"))
    cam_err = float(np.abs(np.array(meta["camera"]["loc"]) - loc).max())
    px, py, z = B.project(V, loc, tgt, lens, R, R)
    al = raster(np.stack([px, py], 1), T, R, R)
    ralpha = Image.open(os.path.join(BENCH, "results", "baseline", "raw", eid, "render.png")).split()[3]
    sanity = iou(np.asarray(al) >= 128, np.asarray(ralpha) >= 128)
    Cr = B.concept_ref(e); cm = Cr["mask"]; Hc, Wc = cm.shape
    a_iou, s, tx, ty = B.align(al, cm)
    q0 = np.stack([px * s + tx, py * s + ty], 1)
    Hobj = float(B.AN_H)
    def mmask(q): return B.fill_holes(np.asarray(raster(q, T, Wc, Hc)) >= 128)
    qchk = q0[np.linspace(0, len(q0) - 1, min(len(q0), 3000)).astype(int)]
    F = Field(prm["cap"] * Hobj); mm = mmask(q0); best = (iou(mm, cm), 0); hist = [dict(it=0, iou=best[0])]
    for it in range(1, prm["iters"] + 1):
        q = F.apply(q0); mm = mmask(q)
        pts, D, st = correspondences(mm, cm, prm["search"] * Hobj, prm["smooth_px"], prm["sample_cell"])
        if len(pts) < 20: break
        rbf = fit_step(pts, D, mm, cm, prm, Hobj)
        a = 1.0
        while a > 0.1 and det_min_on(rbf, a, mm) < prm["det_min"]: a *= 0.7
        F.steps.append((a, rbf))
        while True:   # 累積後的場也不能壓得太扁（det ≥ det_total_min），不然退步長
            Jc = F.jac(qchk); dc = float(np.min(Jc[:, 0, 0] * Jc[:, 1, 1] - Jc[:, 0, 1] * Jc[:, 1, 0]))
            if dc >= prm["det_total_min"] or a < 0.1: break
            a *= 0.7; F.steps[-1] = (a, rbf)
        if dc < prm["det_total_min"]: F.steps.pop(); break
        qn = F.apply(q0); mn = mmask(qn); vi = iou(mn, cm)
        hist.append(dict(it=it, iou=vi, alpha=round(a, 3), det_total=round(dc, 3), **st))
        if vi < best[0] + 1e-3:   # 沒進步 → 退掉這一步，停止
            F.steps.pop(); break
        best = (vi, it)
    qf = F.apply(q0); mf = mmask(qf); iou_new = iou(mf, cm)
    # 2D Jacobian（變寬幾倍）與摺疊檢查
    J2 = F.jac(q0); det2 = J2[:, 0, 0] * J2[:, 1, 1] - J2[:, 0, 1] * J2[:, 1, 0]
    # ---- 深度推估
    pxn, pyn = (qf[:, 0] - tx) / s, (qf[:, 1] - ty) / s
    Hpx = (q0[:, 1].max() - q0[:, 1].min()) / s; sig = 0.08 * Hpx
    tr = cKDTree(np.stack([px, py], 1))
    def zbar(pp, zz):
        out = np.empty(len(pp))
        for i, l in enumerate(tr.query_ball_point(pp, 2.5 * sig)):
            l = np.asarray(l); w = np.exp(-((np.stack([px[l], py[l]], 1) - pp[i]) ** 2).sum(1) / (2 * sig ** 2)); out[i] = (w * zz[l]).sum() / w.sum()
        return out
    pp0 = np.stack([px, py], 1)
    if prm["depth"] == "ratio":
        k = np.clip(np.sqrt(np.clip(det2, 1e-6, None)), prm["kmin"], prm["kmax"]); zb = zbar(pp0, z); zn = zb + (z - zb) * k
    else:
        k = np.ones_like(z); zn = z.copy()
    Vn = unproject(pxn, pyn, zn, loc, tgt, lens, R, R)
    # 3D 映射（給法線用）：任意點 X → 投影 → 2D 場 → 深度推估 → 反投影（z̄ 當常數，用頂點的值）
    def map3(X, zb_const, k_const):
        ax, ay, az = B.project(X, loc, tgt, lens, R, R); qq = F.apply(np.stack([ax * s + tx, ay * s + ty], 1))
        zz = zb_const + (az - zb_const) * k_const if prm["depth"] == "ratio" else az
        return unproject((qq[:, 0] - tx) / s, (qq[:, 1] - ty) / s, zz, loc, tgt, lens, R, R)
    zbc = zb if prm["depth"] == "ratio" else z
    h = 1e-3 * float(np.linalg.norm(bmax - bmin)); J3 = np.zeros((len(V), 3, 3))
    for j in range(3):
        dv = np.zeros(3); dv[j] = h; J3[:, :, j] = (map3(V + dv, zbc, k) - map3(V - dv, zbc, k)) / (2 * h)
    det3 = np.linalg.det(J3)
    # 著地：原本最低點的高度保留（整體只做垂直平移）
    Vn[:, 2] += bmin[2] - Vn[T.ravel()].min(0)[2]
    # ---- 寫回各 primitive（局部座標）；同一個 accessor 被多個節點用 → 平均
    g = mdl.g; acc = {}
    for ins in mdl.inst:
        sl = slice(ins["off"], ins["off"] + ins["n"]); Mi = np.linalg.inv(ins["M"])
        loc_new = Vn[sl] @ Mi[:3, :3].T + Mi[:3, 3]
        A = ins["M"][:3, :3]; Jl = np.einsum("ij,njk,kl->nil", Mi[:3, :3], J3[sl], A)   # 局部座標的 Jacobian
        for key, arr in (("POSITION", loc_new),):
            acc.setdefault(ins["prim"]["attributes"]["POSITION"], []).append((arr, Jl))
    for ai, lst in acc.items():
        g.write(ai, np.mean([a for a, _ in lst], 0))
    done = set()
    for ins in mdl.inst:
        at = ins["prim"]["attributes"]; ai = at["POSITION"]
        Jl = np.mean([j for _, j in acc[ai]], 0)
        if "NORMAL" in at and at["NORMAL"] not in done:
            n = g.read(at["NORMAL"]); nn = np.einsum("nji,nj->ni", np.linalg.inv(Jl), n)   # n' = J⁻ᵀ n
            nn /= np.linalg.norm(nn, axis=1, keepdims=True) + 1e-12; g.write(at["NORMAL"], nn); done.add(at["NORMAL"])
        if "TANGENT" in at and at["TANGENT"] not in done:
            t4 = g.read(at["TANGENT"]); tt = np.einsum("nij,nj->ni", Jl, t4[:, :3]); tt /= np.linalg.norm(tt, axis=1, keepdims=True) + 1e-12
            g.write(at["TANGENT"], np.concatenate([tt, t4[:, 3:]], 1)); done.add(at["TANGENT"])
    os.makedirs(outdir, exist_ok=True); outp = os.path.join(outdir, eid + ".glb"); g.save_glb(outp)
    # ---- 檢查：三角形翻面／拉伸、尺寸
    def tri_n(X):
        a, b, c = X[T[:, 0]], X[T[:, 1]], X[T[:, 2]]; return np.cross(b - a, c - a)
    n0, n1 = tri_n(V), tri_n(Vn); a0, a1 = np.linalg.norm(n0, axis=1), np.linalg.norm(n1, axis=1)
    big = a0 > 1e-10 * a0.max()
    flip = float(((n0 * n1).sum(1)[big] < 0).mean()); flip_area = float(a0[(n0 * n1).sum(1) < 0].sum() / a0.sum()); area_r = a1[big] / a0[big]
    e0 = np.linalg.norm(V[T[:, 0]] - V[T[:, 1]], axis=1); e1 = np.linalg.norm(Vn[T[:, 0]] - Vn[T[:, 1]], axis=1)
    er = e1[e0 > 1e-9] / e0[e0 > 1e-9]
    nb0, nb1 = bmax - bmin, Vn[T.ravel()].max(0) - Vn[T.ravel()].min(0)
    disp = np.linalg.norm(Vn - V, axis=1) / float(np.linalg.norm(nb0))
    rep = dict(id=eid, model=e["model"], out=outp.replace("\\", "/"), params=prm, view=v,
               cam_err=cam_err, sanity_iou_vs_cycles=sanity, align=dict(iou=a_iou, s=s, tx=tx, ty=ty),
               iou_before=hist[0]["iou"], iou_after=iou_new, iters=hist,
               det2_min=float(det2.min()), det3_min=float(det3.min()), det3_p01=float(np.percentile(det3, 1)),
               k_mean=float(k.mean()), k_min=float(k.min()), k_max=float(k.max()),
               flip_frac=flip, flip_area_frac=flip_area, area_ratio_p01=float(np.percentile(area_r, 1)), area_ratio_p99=float(np.percentile(area_r, 99)),
               edge_ratio_min=float(er.min()), edge_ratio_max=float(er.max()),
               size_before=nb0.tolist(), size_after=nb1.tolist(), size_change=(nb1 / nb0 - 1).tolist(),
               disp_mean=float(disp.mean()), disp_max=float(disp.max()), tris=int(len(T)), verts=int(len(V)))
    # 存 2D 圖（給流程圖用）
    np.savez_compressed(os.path.join(outdir, "_work", eid + "_2d.npz") if os.path.isdir(os.path.join(outdir, "_work")) else os.path.join(outdir, eid + "_2d.npz"),
                        cm=cm, m0=mmask(q0), m1=mf, q0=q0, qf=qf, T=T)
    log("%-12s IoU(自算) %.3f → %.3f  輪 %d  det2min %.2f det3min %.2f 翻面 %.4f 位移均 %.3f 最大 %.3f  sanity %.3f camerr %.4f" % (
        eid, hist[0]["iou"], iou_new, best[1], det2.min(), det3.min(), flip, disp.mean(), disp.max(), sanity, cam_err))
    return rep


def main(argv):
    sel = argv[0]; outdir = opt(argv, "--out", os.path.join(BENCH, "methods", "sil-deform"))
    prm = dict(P)
    for k in ("iters",): prm[k] = int(opt(argv, "--" + k, prm[k]))
    for k in ("cap", "search", "step", "det_min", "det_total_min", "tps_smooth", "smooth_px"): prm[k] = float(opt(argv, "--" + k, prm[k]))
    prm["depth"] = opt(argv, "--depth", prm["depth"])
    refs = B.load_refs()
    ids = [e["id"] for e in refs if e["kind"] == "creature" and not e["id"].startswith("ss-char")] if sel == "monsters" else sel.split(",")
    os.makedirs(os.path.join(outdir, "_work"), exist_ok=True)
    logf = open(os.path.join(outdir, "_work", "deform_log.txt"), "a", encoding="utf8")
    def log(s): print(s, flush=True); logf.write(s + "\n"); logf.flush()
    reps = {}
    rp = os.path.join(outdir, "_work", "deform_report.json")
    if os.path.exists(rp): reps = json.load(open(rp, encoding="utf8"))
    for i in ids:
        t0 = time.time(); reps[i] = process(i, outdir, prm, log); reps[i]["sec"] = round(time.time() - t0, 1)
        json.dump(reps, open(rp, "w", encoding="utf8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1:])
