# 主角臉「更多建模方法」共用：標準答案驗證＋主角輸入＋網格工具（face_more_hull／ict3dmm／krig 共用）
#   不改任何既有共用 src：face_pointdepth.py／face_pointdepth_gt.py 只 import 唯讀函式。
#   座標：模型世界 mm（+X 角色右、+Y 臉朝前、+Z 上），跟點深度工具一樣；相機 [u,v] = s·(R·(X − C0))[:2] + t（弱透視）。
#   DGX：~/projects/face-more（compose 服務 fm），/work＝pointdepth 工作區（唯讀），/fm＝本專案 work。
#
#   驗證流程（三種方法一樣）：
#     1) 標準答案頭（ICT t01～t08 調整、v01～v04 驗收）base 情境的四張算圖當「照片」；
#     2) 相機：真值點投影＋7.6 px 雜訊（有第二次盲標的取平均，＝點深度工具 h03「主角能用的版本」）→ audit 起始＋F.ba（點深度工具的 BA，
#        gauge 對齊到模型 m00）＝預設 FM_CAM=ba（正式數字）；FM_CAM=true＝算圖真相機、真值不對齊（只當參考）；
#     3) 方法輸出網格（模型座標）；真值頭用 gauge 點相似對齊到模型座標（跟 GT_LOG 同一套）；
#     4) 指標：固定點沿真值法線的距離誤差（中位數／P90）、中線剖面 RMS、臉部正面深度 |ΔY|（中位數／P90／RMS）。
import os, sys, json, math, zlib, struct
import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
PDSRC = os.environ.get("PD_SRC", "/work/src")
if not os.path.isdir(PDSRC):
    PDSRC = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PDSRC)
import face_pointdepth as F          # noqa: E402
import face_pointdepth_gt as G       # noqa: E402

FM = os.environ.get("FM_WORK", "/fm")
HERO = os.path.join(FM, "hero")
FIXED = ["eye_out_R", "eye_in_R", "eye_in_L", "eye_out_L", "mouth_R", "mouth_L", "lip_peak_R", "lip_peak_L",
         "ala_R", "ala_L", "tragus_R", "tragus_L", "ear_bot_R", "ear_bot_L"]
MID = ["g", "nasion", "prn", "sn", "ls", "sto", "li", "sl", "pg"]
BG = G.BG

# ---------------------------------------------------------------------------------------------
# 標準答案
# ---------------------------------------------------------------------------------------------
_C = {}


def ctx():
    if not _C:
        G.init_ctx()
        _C.update(G._CTX)
    return _C


def gt_case(h, opts=None, seed_tag=""):
    """回傳 dict：imgs{view: RGB float}、cams（解出來的）、cams_true、lab、sim（真值→模型座標）、mp、dm"""
    C = ctx()
    opts = dict(avg2="1") if opts is None else opts
    rng = np.random.default_rng(zlib.crc32(("%s|%s|%d" % (h, "base", 0)).encode()))     # 跟點深度工具 eval 同一組雜訊
    lab, cams_true, Tt = G.make_labels(h, C["truth"], "base", rng, opts, C["pat"], C["L0"])
    cams0 = F.audit_cams(lab, C["mp"])
    mode = os.environ.get("FM_CAM", "ba")        # 預設＝ba（正式回報數字）；true＝理想相機，只當參考
    if mode == "true":
        # 理想相機：算圖的真相機，真值頭不對齊（sim＝單位）→ 只量「方法本身」的形狀誤差
        imgs = {v: G.photo_of(h, G.SCEN["base"]["img"][v]) for v in F.VIEWS}
        return dict(h=h, imgs=imgs, cams={v: dict(R=c["R"], s=c["s"], t=c["t"]) for v, c in cams_true.items()}, cams_true=cams_true,
                    lab=lab, sim=(1.0, np.eye(3), np.zeros(3)), mp=C["mp"], dm=C["dm"], bg=BG, cam_mode="true")
    if mode == "ba":
        # 跟主角一樣用點深度工具的 BA 相機（點＋相機一起解、gauge 對齊到模型；主角用的是 r02 的 BA 相機）。
        # 只用 audit（3D 點固定在模型點）的相機會被「模型 vs 真臉」的差（耳朵 5～17 mm）帶歪，側面剖面整條錯好幾 mm。
        vs, us, fl = G.silhouette_from_render(h, G.SCEN["base"]["img"]["side"]) if h != "lee" else _lee_sil()
        F._SIL["side"] = (vs, us, fl)
        F.PERSP_F = None
        full = F.ba(lab, C["mp"], list(F.VIEWS), cams0, G.ba_opts(opts, C["dm"]))
        cams = full["cams"]
    else:
        cams = cams0
    gn = [n for n in F.GAUGE if n in Tt and n in C["mp"]["points"]]
    sim = F.umeyama(np.array([Tt[n] for n in gn]), np.array([C["mp"]["points"][n]["xyz"] for n in gn]))
    imgs = {v: G.photo_of(h, G.SCEN["base"]["img"][v]) for v in F.VIEWS}
    return dict(h=h, imgs=imgs, cams=cams, cams_true=cams_true, lab=lab, sim=sim, mp=C["mp"], dm=C["dm"], bg=BG, cam_mode=mode)


_LEE_SIL = {}


def _lee_sil():
    return _LEE_SIL["sil"]


def model_mesh():
    H = G.load_head("m00")
    return H["V"], H["T"]


def head_aligned(h, sim):
    H = G.load_head(h)
    s_, R_, t_ = sim
    return G.sim_apply(s_, R_, t_, H["V"]), H


# ---------------------------------------------------------------------------------------------
# 幾何工具
# ---------------------------------------------------------------------------------------------
def project(c, X):
    return F.project(c, X)


def vert_normals(V, T):
    n = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    N = np.zeros_like(V)
    for k in range(3):
        np.add.at(N, T[:, k], n)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


def ray_hits(V, T, O, D):
    """每條光線（O 起點、D 方向，可正可負）跟網格的所有交點參數 t（list of arrays）"""
    A, B, Cc = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    e1, e2 = B - A, Cc - A
    out = []
    for o, d in zip(np.atleast_2d(O), np.atleast_2d(D)):
        p = np.cross(d, e2); det = (e1 * p).sum(1)
        ok = np.abs(det) > 1e-12
        inv = np.where(ok, 1.0 / np.where(ok, det, 1), 0)
        tv = o - A
        u = (tv * p).sum(1) * inv
        q = np.cross(tv, e1)
        v = (d[None, :] * q).sum(1) * inv
        tt = (e2 * q).sum(1) * inv
        hit = ok & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9)
        out.append(tt[hit])
    return out


def normal_dist(Vr, Tr, X, n, lim=25.0):
    """從真值點 X 沿法線 n 找重建網格最近的交點：回傳有號距離（正＝重建在外面）；沒打到回 nan"""
    res = []
    for x, nn in zip(np.atleast_2d(X), np.atleast_2d(n)):
        t = ray_hits(Vr, Tr, x[None], nn[None])[0]
        t = t[np.abs(t) <= lim]
        res.append(float(t[np.argmin(np.abs(t))]) if len(t) else np.nan)
    return np.array(res)


def silhouette_mask(img, bg=None, thr=40.0):
    """照片（RGB float）→ 前景遮罩（跟背景差 > thr，補洞、只留最大塊）"""
    import cv2
    if bg is None:
        c = np.concatenate([img[:20, :20].reshape(-1, 3), img[:20, -20:].reshape(-1, 3)])
        bg = np.median(c, 0)
    m = (np.abs(img - np.asarray(bg, float)).sum(2) > thr).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    if n > 1:
        k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA])); m = (lab == k).astype(np.uint8)
    # 補洞：從邊框 floodfill 背景
    inv = (1 - m).astype(np.uint8); h, w = m.shape
    ff = np.zeros((h + 2, w + 2), np.uint8)
    pad = inv.copy()
    for (x, y) in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        if pad[y, x] == 1:
            cv2.floodFill(pad, ff, (x, y), 2)
    m = (pad != 2).astype(np.uint8)
    return m.astype(bool)


def row_extremes(mask):
    """每列最左、最右前景像素（次像素不做；像素中心 +0.5）"""
    H = mask.shape[0]
    L = np.full(H, np.nan); R = np.full(H, np.nan)
    for v in range(H):
        idx = np.flatnonzero(mask[v])
        if len(idx):
            L[v] = idx[0] + 0.5 - 0.5; R[v] = idx[-1] + 0.5 + 0.5
    return L, R


def mesh_edges(T):
    E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    E = np.sort(E, 1)
    return np.unique(E, axis=0)


def mesh_row_extreme(uv, E, rows, sgn):
    """網格投影（uv）每一列 r 的最外點（sgn=+1 最右、−1 最左），用三角形邊跟水平線的交點（不是頂點，頂點太稀）。
    回傳 list of (r, u, ia, ib, lam)：交點＝(1−lam)·頂點 ia ＋ lam·頂點 ib"""
    ua, va = uv[E[:, 0], 0], uv[E[:, 0], 1]; ub, vb = uv[E[:, 1], 0], uv[E[:, 1], 1]
    lo = np.minimum(va, vb); hi = np.maximum(va, vb)
    out = []
    for r in rows:
        m = (lo <= r) & (hi > r) & (hi - lo > 1e-9)
        if not m.any(): continue
        idx = np.flatnonzero(m)
        lam = (r - va[idx]) / (vb[idx] - va[idx])
        u = ua[idx] + lam * (ub[idx] - ua[idx])
        k = int(np.argmax(sgn * u))
        out.append((float(r), float(u[k]), int(E[idx[k], 0]), int(E[idx[k], 1]), float(lam[k])))
    return out


# ---------------------------------------------------------------------------------------------
# 指標
# ---------------------------------------------------------------------------------------------
def evaluate(Vr, Tr, case, label=""):
    """重建網格（模型座標）跟真值頭比。回傳 dict（mm）"""
    C = ctx(); dm = case["dm"]; h = case["h"]
    Va, H = head_aligned(h, case["sim"])
    TP = H.get("TP")
    Dt = F.raster_depth(Va, H["T"], dm)
    Dp = F.raster_depth(Vr, Tr, dm)
    Vm, Tm = model_mesh()
    Dm = _DM.get("m") if "m" in _DM else _DM.setdefault("m", F.raster_depth(Vm, Tm, dm))
    zp = dm.zp
    X, Z = np.meshgrid(dm.xs, dm.zs)
    pg = np.array(C["truth"]["heads"][h]["points"]["pg"])
    mez = G.sim_apply(*case["sim"], pg)[0][2] - 9
    base = (np.abs(X) < 45) & (Z > mez + 4) & (Z < zp + 22) & np.isfinite(Dt) & np.isfinite(Dm)
    base &= Dt > Dm - 25
    roi = base & np.isfinite(Dp)
    cover = float(roi.sum() / max(base.sum(), 1))
    dP = (Dp - Dt)[roi]; dM = (Dm - Dt)[base]
    band = np.abs(dm.xs) <= 3.0
    zr = (dm.zs > mez + 6) & (dm.zs < zp + 20)
    with np.errstate(all="ignore"):
        pr_t = np.nanmax(Dt[zr][:, band], 1); pr_p = np.nanmax(Dp[zr][:, band], 1); pr_m = np.nanmax(Dm[zr][:, band], 1)
    # 唇縫看穿（剖面帶整帶看到後面）的列不算：重建跟模型各自判斷，免得模型的看穿列拖累基準
    okp = np.isfinite(pr_t) & np.isfinite(pr_p) & (pr_t > pr_p - 25) & (pr_p > pr_t - 25)
    okm = np.isfinite(pr_t) & np.isfinite(pr_m) & (pr_t > pr_m - 25) & (pr_m > pr_t - 25)
    # 固定點：沿真值法線
    TPt = C["truth"]["heads"][h]["points"]
    Nt = vert_normals(Va, H["skinT"])
    fe, fm, names = [], [], []
    for n in FIXED:
        if TPt.get(n) is None: continue
        Xa = G.sim_apply(*case["sim"], np.array(TPt[n]))[0]
        j = np.argsort(np.linalg.norm(Va - Xa, axis=1))[:6]
        nn = Nt[j].mean(0); nn /= np.linalg.norm(nn)
        fe.append(normal_dist(Vr, Tr, Xa, nn)[0]); fm.append(normal_dist(Vm, Tm, Xa, nn)[0]); names.append(n)
    fe = np.array(fe); fm = np.array(fm)
    q = lambda a, p: float(np.nanquantile(np.abs(a), p)) if np.isfinite(a).any() else float("nan")
    out = dict(head=h, label=label, cover=round(cover, 3),
               surf_med=q(dP, .5), surf_p90=q(dP, .9), surf_rms=float(np.sqrt(np.mean(dP ** 2))) if len(dP) else float("nan"),
               surf_bias=float(np.mean(dP)) if len(dP) else float("nan"),
               model_surf_med=q(dM, .5), model_surf_p90=q(dM, .9), model_surf_rms=float(np.sqrt(np.mean(dM ** 2))),
               mid_rms=float(np.sqrt(np.mean((pr_p - pr_t)[okp] ** 2))) if okp.any() else float("nan"), mid_rows=int(okp.sum()), mid_rows_all=int(zr.sum()),
               model_mid_rms=float(np.sqrt(np.mean((pr_m - pr_t)[okm] ** 2))) if okm.any() else float("nan"),
               fixed_med=q(fe, .5), fixed_p90=q(fe, .9), fixed_hit=int(np.isfinite(fe).sum()),
               model_fixed_med=q(fm, .5), model_fixed_p90=q(fm, .9),
               fixed=dict(zip(names, [None if not np.isfinite(e) else round(float(e), 2) for e in fe])))
    return out


_DM = {}


# （2026-12-12 移除）icp_to_truth：會把 ICT 眼球、牙齒等內部頂點也拿去對齊，連中性模型都偏 +6.5 mm → 拿掉，
#   對齊一律照 GT_LOG：解出的相機（BA，gauge 對齊到模型）＋真值用 gauge 點相似對齊。FM_ICP 環境變數已不再有作用。


def sample_grid(D, dm, x, z):
    """深度格 D（zs×xs）在 (x,z) 雙線性取值（nan 會傳染）"""
    gx = (np.asarray(x) - dm.xs[0]) / (dm.xs[1] - dm.xs[0]); gz = (np.asarray(z) - dm.zs[0]) / (dm.zs[1] - dm.zs[0])
    i0 = np.clip(np.floor(gx).astype(int), 0, len(dm.xs) - 2); k0 = np.clip(np.floor(gz).astype(int), 0, len(dm.zs) - 2)
    fx = np.clip(gx - i0, 0, 1); fz = np.clip(gz - k0, 0, 1)
    out = (D[k0, i0] * (1 - fx) * (1 - fz) + D[k0, i0 + 1] * fx * (1 - fz) + D[k0 + 1, i0] * (1 - fx) * fz + D[k0 + 1, i0 + 1] * fx * fz)
    inside = (gx >= 0) & (gx <= len(dm.xs) - 1) & (gz >= 0) & (gz <= len(dm.zs) - 1)
    return np.where(inside, out, np.nan)


def summarize(rows):
    keys = ["fixed_med", "fixed_p90", "mid_rms", "surf_med", "surf_p90", "surf_rms", "surf_bias", "cover",
            "model_fixed_med", "model_fixed_p90", "model_mid_rms", "model_surf_med", "model_surf_p90", "model_surf_rms"]
    return {k: round(float(np.nanmean([r[k] for r in rows])), 2) for k in keys}


def fmt_row(name, s):
    return ("%-14s 固定點 %5.2f／P90 %5.2f | 中線 RMS %5.2f | 正面深度 中 %5.2f／P90 %5.2f／RMS %5.2f（偏 %+.2f，涵蓋 %.2f）"
            "  ‖ 中性模型：固定 %4.2f／%4.2f 中線 %4.2f 面 %4.2f／%4.2f" % (
                name, s["fixed_med"], s["fixed_p90"], s["mid_rms"], s["surf_med"], s["surf_p90"], s["surf_rms"], s["surf_bias"], s["cover"],
                s["model_fixed_med"], s["model_fixed_p90"], s["model_mid_rms"], s["model_surf_med"], s["model_surf_p90"]))


HEADS_TUNE = G.HEADS_TUNE
HEADS_TEST = G.HEADS_TEST


# ---------------------------------------------------------------------------------------------
# 主角
# ---------------------------------------------------------------------------------------------
def hero_case():
    from PIL import Image
    imgs = {}
    names = dict(front="01-hero-photo-front.jpg", q34L="01-hero-photo-34L.jpg", q34R="01-hero-photo-34R.jpg", side="01-hero-photo-sideR.jpg")
    for v, fn in names.items():
        imgs[v] = np.asarray(Image.open(os.path.join(HERO, fn)).convert("RGB")).astype(float)
    cj = json.load(open(os.path.join(HERO, "cameras.json"), encoding="utf-8"))
    cams = {v: F.cam_from_json(cj[v]) for v in F.VIEWS}
    lab = json.load(open(os.path.join(HERO, "labels.json"), encoding="utf-8"))
    mp = json.load(open(os.path.join(HERO, "model_points.json"), encoding="utf-8"))
    dm = F.DepthMap(os.path.join(HERO, "probe_base.npz"))
    return dict(h="hero", imgs=imgs, cams=cams, lab=lab, mp=mp, dm=dm, bg=None)


def read_glb(path):
    """最小 GLB 讀取：回傳 {mesh 名: (V(N,3) glTF 座標, T)}（套用節點的平移／旋轉／縮放；只處理三角形）"""
    b = open(path, "rb").read()
    assert b[:4] == b"glTF"
    off = 12; js = None; bin_ = None
    while off < len(b):
        ln, ty = struct.unpack_from("<II", b, off); ch = b[off + 8: off + 8 + ln]
        if ty == 0x4E4F534A: js = json.loads(ch)
        elif ty == 0x004E4942: bin_ = ch
        off += 8 + ln
    def acc(i):
        a = js["accessors"][i]; bv = js["bufferViews"][a["bufferView"]]
        ct = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a["componentType"]]
        nc = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        o = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        st = bv.get("byteStride", 0)
        if st and st != nc * np.dtype(ct).itemsize:
            raw = np.frombuffer(bin_, np.uint8, count=st * a["count"], offset=o).reshape(a["count"], st)
            return raw[:, :nc * np.dtype(ct).itemsize].copy().view(ct).reshape(a["count"], nc)
        return np.frombuffer(bin_, ct, count=a["count"] * nc, offset=o).reshape(a["count"], nc)
    def qmat(q):
        x, y, z, w = q
        return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    def nmat(nd):
        M = np.eye(4)
        if "matrix" in nd: return np.array(nd["matrix"]).reshape(4, 4).T
        S = np.diag(nd.get("scale", [1, 1, 1])); Rm = qmat(nd.get("rotation", [0, 0, 0, 1]))
        M[:3, :3] = Rm @ S; M[:3, 3] = nd.get("translation", [0, 0, 0]); return M
    out = {}
    def walk(i, P):
        nd = js["nodes"][i]; M = P @ nmat(nd)
        if "mesh" in nd:
            me = js["meshes"][nd["mesh"]]
            Vs, Ts, n0 = [], [], 0
            for pr in me["primitives"]:
                if pr.get("mode", 4) != 4: continue
                V = acc(pr["attributes"]["POSITION"]).astype(float)
                T = acc(pr["indices"]).reshape(-1, 3).astype(int) if "indices" in pr else np.arange(len(V)).reshape(-1, 3)
                Vs.append(V); Ts.append(T + n0); n0 += len(V)
            if Vs:
                V = np.vstack(Vs); V = V @ M[:3, :3].T + M[:3, 3]
                out[me.get("name", nd.get("name", "m%d" % i))] = (V, np.vstack(Ts))
        for c in nd.get("children", []): walk(c, M)
    for r in js["scenes"][js.get("scene", 0)]["nodes"]:
        walk(r, np.eye(4))
    return out


def gl_to_model(V):
    """glTF（+Y 上、+Z 前？）→ Blender（x, −z, y）→ mm"""
    return np.stack([V[:, 0], -V[:, 2], V[:, 1]], 1) * 1000.0


def hero_head_mesh():
    """正式主角 01-hero.glb 的身體網格（模型座標 mm），只留頭頸（瞳孔下 260 mm 以上）"""
    M = read_glb(os.path.join(HERO, "01-hero.glb"))
    name = next((k for k in M if k.lower().endswith("body")), "base")
    V, T = M[name]; V = gl_to_model(V)
    keep = V[:, 2] > 1597.5 - 260
    tk = keep[T].all(1); T = T[tk]
    used = np.unique(T); remap = -np.ones(len(V), int); remap[used] = np.arange(len(used))
    return V[used], remap[T]


def save_mesh(path, V, T, TP=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if TP is None: TP = np.array(["face"] * len(T))
    np.savez_compressed(path, V=np.asarray(V, np.float32), T=np.asarray(T, np.int32), TP=np.asarray(TP))


def write_obj(path, V, T):
    with open(path, "w") as f:
        for v in V: f.write("v %.3f %.3f %.3f\n" % tuple(v))
        for t in T: f.write("f %d %d %d\n" % tuple(t + 1))


def jsave(o, p):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(o, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=lambda x: x.tolist() if hasattr(x, "tolist") else str(x))
