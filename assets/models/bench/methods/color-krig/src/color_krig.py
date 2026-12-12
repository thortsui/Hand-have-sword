# -*- coding: utf-8 -*-
# color-krig：概念圖色塊轉移（對應臉部的 krig／測站內插）
#
# 原理（詳見 ../NOTES.md）：
#   1. 參考視角（bench 的 views.json＋算圖時的相機）下，把模型三角形自己光柵化 → 每個像素知道是哪個三角形。
#   2. 用 bench 的剪影對齊（相似變換）把概念圖對到算圖上；每個可見三角形＝一個「測站」：
#      觀測值＝log(概念圖線性 RGB／目前算圖線性 RGB)（每通道的增益，已經含燈光、貼圖的影響）。
#   3. 內插（克利金）：每個部位（glTF 節點＋材質）先算趨勢面（加權一次面，強嶺回歸＋穩健剔除），
#      殘差用簡單克利金（高斯共變異、測地距離、塊金效應）內插；
#      沒有觀測的面（被遮住、背面）只靠趨勢面，信心隨「到最近測站的測地距離」衰減 → 越遠越回到原本的顏色。
#      整個部位都沒測站 → 用同材質（遊戲版＝整隻怪同一個材質）的趨勢，信心隨歐氏距離衰減。
#   4. 結果乘進既有的 COLOR_0 頂點色（就地改 buffer 的位元組；JSON、材質、節點、名字、幾何全部不動）。
#      不改的部位：發光零件（extras.glow、有 emissive 的材質）、遊戲程式自己上色的零件（名字規則見 SKIP_RE）。
#
# 用法（一般 python，numpy/scipy/PIL；不用 Blender）：
#   python color_krig.py <id> <輸入模型 .glb/.gltf> <目前算圖 render.png> <meta.json> <輸出 .glb> [--debug 資料夾] [--strength 1.0]
import os, sys, json, struct, math, re, argparse
import numpy as np
from PIL import Image, ImageFilter
import heapq
try:
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import dijkstra as _sp_dijkstra
except ImportError:   # DGX 的 bench 容器沒有 scipy → 用下面的純 numpy／heapq 版本（結果相同）
    csr_matrix = _sp_dijkstra = None


def sample(img, cy, cx, order):
    """雙線性（order=1，超出邊界取最近）或最近鄰（order=0，超出邊界＝0）取樣。"""
    H, W = img.shape
    if order == 0:
        iy, ix = np.round(cy).astype(int), np.round(cx).astype(int); ok = (iy >= 0) & (iy < H) & (ix >= 0) & (ix < W)
        out = np.zeros(cy.shape); out[ok] = img[iy[ok], ix[ok]]; return out
    cy, cx = np.clip(cy, 0, H - 1), np.clip(cx, 0, W - 1); y0, x0 = np.floor(cy).astype(int), np.floor(cx).astype(int)
    y1, x1 = np.minimum(y0 + 1, H - 1), np.minimum(x0 + 1, W - 1); fy, fx = cy - y0, cx - x0
    return (img[y0, x0] * (1 - fy) * (1 - fx) + img[y0, x1] * (1 - fy) * fx + img[y1, x0] * fy * (1 - fx) + img[y1, x1] * fy * fx)


def geodesic(n, r_, c_, dd, src, limit):
    """三角形鄰接圖上從每個測站出發的最短路徑（超過 limit 的為 inf）。"""
    if _sp_dijkstra is not None:
        return _sp_dijkstra(csr_matrix((dd, (r_, c_)), shape=(n, n)), directed=False, indices=src, limit=limit)
    nb = [[] for _ in range(n)]
    for a, b, w in zip(r_.tolist(), c_.tolist(), dd.tolist()): nb[a].append((b, w)); nb[b].append((a, w))
    D = np.full((len(src), n), np.inf)
    for k, s0 in enumerate(src):
        d = D[k]; d[s0] = 0; h = [(0.0, int(s0))]
        while h:
            du, u = heapq.heappop(h)
            if du > d[u]: continue
            for v, w in nb[u]:
                nd = du + w
                if nd < d[v] and nd <= limit: d[v] = nd; heapq.heappush(h, (nd, v))
    return D

HERE = os.path.dirname(os.path.abspath(__file__))
BENCH = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, BENCH)
import bench_score as BS   # 只用純 numpy 的部分（concept_ref、align、project），bpy 不存在時自動略過

# ------------------------------------------------------------------ 參數
P = dict(
    eps=0.02,            # 線性 RGB 的平滑常數（避免很暗的像素除出極端增益）
    blur=2.0,            # 概念圖先做高斯模糊（畫布 px；物體高＝256 px）：取「部位主色」，不抄筆觸
    min_px=2,            # 三角形至少要有幾個有效像素才當測站
    rho=0.15,            # 克利金變程（×模型包圍盒對角線），高斯共變異
    nugget=0.6,          # 塊金（相對於基台 1）：越大越平滑、越不追單一測站
    lam=0.30,            # 信心衰減長度（×對角線）：conf＝exp(-d/lam)
    lam_mat=0.20,        # 沒有測站的部位，用同材質趨勢時的歐氏衰減長度（×對角線）
    clamp=math.log(4.0), # 每通道增益上限（log）
    slope_max=0.5,       # 一次趨勢面在部位內最多能造成的 log 增益變化
    ridge=4.0,           # 一次趨勢面的嶺回歸強度
    trim=2.5,            # 穩健剔除：|測站−中位數| > trim×MAD 的不用
    strength=1.0,        # 整體強度
    mode="lab",          # lab：在 CIELAB 做「加法」轉移（L* 差保留 → 每面色差／細節不被壓扁）；ratio：線性 RGB 乘法增益（第一輪）
    clampL=35.0, clampab=25.0,   # lab 模式每個點的 ΔL*、Δa*b* 上限
    gain_max=6.0,        # lab 模式換算回頂點色時的倍率上限（1/6～6）
    keep_contrast=True,  # 變暗時把「每面色差」放大，讓 L* 面與面的差維持原本大小（低多邊形每面色差的風格不被壓扁）
    contrast_max=2.5,    # 放大倍率上限
    krige=True,          # False＝只用趨勢面（部位內一次面），不做殘差克利金
    shrink=0.0,          # 部位趨勢往「同材質趨勢」收縮的等效測站數 m0：β＝(m·β部位＋m0·β材質)/(m＋m0)；0＝不收縮
)
SKIP_RE = re.compile(r"^(mirror_|seam_|crys_|runering|jelly|inner|core|eye|iris|glint|brow|mouth|crowngem|tongue)")
PROGRAM_COLORED = {"slime", "boss"}   # 遊戲程式上色，不改


# ------------------------------------------------------------------ glTF 讀寫（就地改 COLOR_0）
def load_gltf(path):
    if path.lower().endswith(".glb"):
        b = open(path, "rb").read(); jl = struct.unpack("<I", b[12:16])[0]
        J = json.loads(b[20:20 + jl].decode("utf8")); off = 20 + jl
        bl = struct.unpack("<I", b[off:off + 4])[0]; B = bytearray(b[off + 8:off + 8 + bl])
        return J, B, None
    J = json.load(open(path, encoding="utf8")); d = os.path.dirname(path)
    B = bytearray(open(os.path.join(d, J["buffers"][0]["uri"]), "rb").read())
    return J, B, d


CT = {5126: ("f4", 4, 1.0), 5123: ("u2", 2, 65535.0), 5121: ("u1", 1, 255.0), 5125: ("u4", 4, None)}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def acc_view(J, B, ai):
    a = J["accessors"][ai]; bv = J["bufferViews"][a["bufferView"]]
    f, sz, dv = CT[a["componentType"]]; n = NC[a["type"]]; st = bv.get("byteStride", sz * n)
    off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
    arr = np.ndarray((a["count"], n), dtype=np.dtype("<" + f), buffer=B, offset=off, strides=(st, sz))
    return arr, dv, a


def read_acc(J, B, ai):
    arr, dv, a = acc_view(J, B, ai); x = arr.astype(np.float64)
    if a.get("normalized") and dv: x = x / dv
    return x


def write_color(J, B, ai, rgb):
    arr, dv, a = acc_view(J, B, ai)
    if a["componentType"] == 5126: arr[:, :3] = rgb.astype(np.float32)
    else: arr[:, :3] = np.clip(np.round(rgb * dv), 0, dv).astype(arr.dtype)
    if "max" in a: a["max"][:3] = [float(v) for v in arr[:, :3].astype(float).max(0) / (dv if a["componentType"] != 5126 else 1)]
    if "min" in a: a["min"][:3] = [float(v) for v in arr[:, :3].astype(float).min(0) / (dv if a["componentType"] != 5126 else 1)]


def save_glb(J, B, srcdir, out):
    """輸出 .glb：原本是 .gltf 的話，外部圖片內嵌進 BIN（JSON 其他部分不動）。"""
    J = json.loads(json.dumps(J)); B = bytearray(B)
    if srcdir is not None:
        for im in J.get("images", []):
            if "uri" in im:
                data = open(os.path.normpath(os.path.join(srcdir, im.pop("uri"))), "rb").read()
                while len(B) % 4: B.append(0)
                J["bufferViews"].append(dict(buffer=0, byteOffset=len(B), byteLength=len(data))); B += data
                im["bufferView"] = len(J["bufferViews"]) - 1; im.setdefault("mimeType", "image/jpeg")
    while len(B) % 4: B.append(0)
    J["buffers"] = [dict(byteLength=len(B))]
    js = json.dumps(J, separators=(",", ":"), ensure_ascii=False).encode("utf8")
    while len(js) % 4: js += b" "
    tot = 12 + 8 + len(js) + 8 + len(B)
    with open(out, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, tot)); f.write(struct.pack("<II", len(js), 0x4E4F534A)); f.write(js)
        f.write(struct.pack("<II", len(B), 0x004E4942)); f.write(bytes(B))


def node_mats(J):
    def local(n):
        if "matrix" in n: return np.array(n["matrix"], float).reshape(4, 4).T
        t = np.array(n.get("translation", [0, 0, 0]), float); q = np.array(n.get("rotation", [0, 0, 0, 1]), float); s = np.array(n.get("scale", [1, 1, 1]), float)
        x, y, z, w = q
        R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                      [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                      [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        M = np.eye(4); M[:3, :3] = R * s; M[:3, 3] = t; return M
    out = {}
    def walk(i, Mp):
        M = Mp @ local(J["nodes"][i]); out[i] = M
        for c in J["nodes"][i].get("children", []): walk(c, M)
    for r in J["scenes"][J.get("scene", 0)]["nodes"]: walk(r, np.eye(4))
    return out


# ------------------------------------------------------------------ 幾何收集
def collect(J, B):
    """每個 (節點, primitive) 實例：世界座標（Blender 軸向 Z 上）、三角形、COLOR_0 accessor、是否要改。"""
    mats = node_mats(J); inst = []
    for ni, M in mats.items():
        n = J["nodes"][ni]
        if "mesh" not in n: continue
        nm = n.get("name", ""); glow = bool((n.get("extras") or {}).get("glow"))
        for pi, pr in enumerate(J["meshes"][n["mesh"]]["primitives"]):
            if pr.get("mode", 4) != 4 or "COLOR_0" not in pr["attributes"]: continue
            pos = read_acc(J, B, pr["attributes"]["POSITION"])
            w = pos @ M[:3, :3].T + M[:3, 3]; w = np.stack([w[:, 0], -w[:, 2], w[:, 1]], 1)   # glTF Y 上 → Blender Z 上
            idx = read_acc(J, B, pr["indices"]).astype(np.int64).reshape(-1, 3) if "indices" in pr else np.arange(len(pos)).reshape(-1, 3)
            mi = pr.get("material"); mat = J["materials"][mi] if mi is not None else {}
            emis = any(v > 0.01 for v in mat.get("emissiveFactor", [0, 0, 0]))
            skip = glow or emis or bool(SKIP_RE.match(nm)) or bool(SKIP_RE.match(mat.get("name", "")[2:] if mat.get("name", "").startswith(("D_", "E_")) else ""))
            inst.append(dict(node=ni, name=nm, prim=pi, mat=mi, matname=mat.get("name", ""), V=w, T=idx, col=pr["attributes"]["COLOR_0"], skip=skip))
    return inst


# ------------------------------------------------------------------ 光柵化（三角形 id 緩衝）
def raster_ids(inst, cam, W, H):
    loc, tgt, lens = np.array(cam["loc"]), np.array(cam["target"]), cam["lens"]
    allp, allz, tri_owner = [], [], []
    for k, it in enumerate(inst):
        px, py, z = BS.project(it["V"], loc, tgt, lens, W, H)
        it["px"], it["py"], it["pz"] = px, py, z
    zbuf = np.full((H, W), np.inf); ibuf = np.full((H, W), -1, np.int64); gid = 0; it_off = []
    for k, it in enumerate(inst):
        it_off.append(gid); T = it["T"]; px, py, z = it["px"][T], it["py"][T], it["pz"][T]
        for t in range(len(T)):
            if (z[t] <= 1e-3).any(): continue
            x0, x1 = int(max(0, math.floor(px[t].min()))), int(min(W - 1, math.ceil(px[t].max())))
            y0, y1 = int(max(0, math.floor(py[t].min()))), int(min(H - 1, math.ceil(py[t].max())))
            if x1 < x0 or y1 < y0: continue
            xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            (ax, bx, cx), (ay, by, cy) = px[t], py[t]
            den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
            if abs(den) < 1e-12: continue
            l1 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / den; l2 = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) / den; l3 = 1 - l1 - l2
            ins = (l1 >= -1e-6) & (l2 >= -1e-6) & (l3 >= -1e-6)
            if not ins.any(): continue
            zz = l1 * z[t, 0] + l2 * z[t, 1] + l3 * z[t, 2]
            sub_z = zbuf[y0:y1 + 1, x0:x1 + 1]; sub_i = ibuf[y0:y1 + 1, x0:x1 + 1]
            m = ins & (zz < sub_z); sub_z[m] = zz[m]; sub_i[m] = gid + t
        gid += len(T)
    return ibuf, it_off, gid


# ------------------------------------------------------------------ 主流程
def lin(c): c = np.asarray(c, float) / 255.0; return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


_M = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]]); _WP = np.array([0.95047, 1.0, 1.08883])


def lin2lab(c):
    xyz = np.asarray(c, float) @ _M.T / _WP; f = np.where(xyz > 0.008856, np.cbrt(np.maximum(xyz, 0)), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def lab2lin(L):
    fy = (L[..., 0] + 16) / 116; fx = fy + L[..., 1] / 500; fz = fy - L[..., 2] / 200; f = np.stack([fx, fy, fz], -1)
    xyz = np.where(f > 0.206893, f ** 3, (f - 16 / 116) / 7.787) * _WP
    return np.clip(xyz @ np.linalg.inv(_M).T, 0, None)


def run(eid, model, render_png, meta_json, out_glb, debug=None, strength=1.0):
    refs = {e["id"]: e for e in BS.load_refs()}; e = refs[eid]
    J, B, srcdir = load_gltf(model); inst = collect(J, B)
    meta = json.load(open(meta_json, encoding="utf8")); cam = meta["camera"]
    rim = Image.open(render_png).convert("RGBA"); W, H = rim.size
    ibuf, it_off, ntri = raster_ids(inst, cam, W, H)
    # 對齊：bench 同一個 align（畫布＝s×算圖＋t）
    C = BS.concept_ref(e); cm = C["mask"]
    iou, s, tx, ty = BS.align(rim.split()[3], cm)
    yy, xx = np.mgrid[0:H, 0:W]; cx, cy = s * (xx + 0.5) - 0.5 + tx, s * (yy + 0.5) - 0.5 + ty
    crgb = np.asarray(Image.fromarray(C["rgb"]).filter(ImageFilter.GaussianBlur(P["blur"])), float)
    cl = np.stack([sample(lin(crgb[..., k] * 1.0), cy, cx, 1) for k in range(3)], -1)
    cmask = sample(BS.erode(cm, 5).astype(float), cy, cx, 0) > 0.5
    ra = np.asarray(rim, float); ralpha = ra[..., 3] >= 250
    rmask = BS.erode(ralpha, 3); rl = lin(ra[..., :3])
    valid = cmask & rmask & (ibuf >= 0)
    # 測站：每個三角形的有效像素平均
    ids = ibuf[valid]; cnt = np.bincount(ids, minlength=ntri).astype(float)
    sumR = np.stack([np.bincount(ids, rl[valid][:, k], ntri) for k in range(3)], 1)
    sumC = np.stack([np.bincount(ids, cl[valid][:, k], ntri) for k in range(3)], 1)
    st = cnt >= P["min_px"]
    obs = np.zeros((ntri, 3))
    if P["mode"] == "ratio":
        obs[st] = np.log((sumC[st] / cnt[st, None] + P["eps"]) / (sumR[st] / cnt[st, None] + P["eps"]))
    else:   # 每個像素算 Lab 差再平均
        dlab = lin2lab(cl[valid]) - lin2lab(rl[valid])
        sumD = np.stack([np.bincount(ids, dlab[:, k], ntri) for k in range(3)], 1); obs[st] = sumD[st] / cnt[st, None]
    rmean = np.zeros((ntri, 3)); rmean[st] = sumR[st] / cnt[st, None]
    # 幾何量：三角形重心（世界）、包圍盒對角線
    allV = np.concatenate([it["V"] for it in inst]); diag = float(np.linalg.norm(allV.max(0) - allV.min(0)))
    cent = np.zeros((ntri, 3)); part_of = np.zeros(ntri, np.int64)
    for k, it in enumerate(inst):
        a = it_off[k]; cent[a:a + len(it["T"])] = it["V"][it["T"]].mean(1); part_of[a:a + len(it["T"])] = k
    rho, lam = P["rho"] * diag, P["lam"] * diag
    G = np.zeros((ntri, 3)); CONF = np.zeros(ntri); stats = []
    # 同材質（全模型）趨勢：之後給沒有測站的部位用
    usable = st & np.array([not inst[part_of[t]]["skip"] for t in range(ntri)])
    def robust_w(o, w):
        L = o.mean(1) if P["mode"] == "ratio" else o[:, 0]; med = np.median(L); mad = np.median(np.abs(L - med)) * 1.4826 + (0.05 if P["mode"] == "ratio" else 2.0)
        return w * (np.abs(L - med) <= P["trim"] * mad)
    mat_trend = {}
    for mi in set(it["mat"] for it in inst):
        sel = usable & np.array([inst[part_of[t]]["mat"] == mi for t in range(ntri)])
        if sel.sum() >= 3:
            w = robust_w(obs[sel], cnt[sel]); mat_trend[mi] = ((obs[sel] * w[:, None]).sum(0) / (w.sum() + 1e-9), cent[sel])
    for k, it in enumerate(inst):
        a = it_off[k]; n = len(it["T"]); sl = slice(a, a + n)
        if it["skip"]: stats.append(dict(part=it["name"], skip=True, n=n, st=int(st[sl].sum()))); continue
        S = np.nonzero(st[sl])[0]; ctr = cent[sl]
        # 三角形鄰接（焊接頂點：平面著色的模型每面頂點是分開的）
        q = np.round(it["V"] / (diag * 1e-5)).astype(np.int64); _, wid = np.unique(q, axis=0, return_inverse=True); wid = wid.reshape(-1)
        Tw = wid[it["T"]]
        # 共用（焊接後）頂點的三角形互為鄰居
        vt = np.stack([Tw.reshape(-1), np.repeat(np.arange(n), 3)], 1); vt = vt[np.argsort(vt[:, 0], kind="stable")]
        pairs = set()
        for grp in np.split(vt[:, 1], np.nonzero(np.diff(vt[:, 0]))[0] + 1):
            g = np.unique(grp)
            for x in range(len(g)):
                for y in range(x + 1, len(g)): pairs.add((int(g[x]), int(g[y])))
        pr = np.array(sorted(pairs), np.int64).reshape(-1, 2); r_, c_ = pr[:, 0], pr[:, 1]
        dd = np.linalg.norm(ctr[r_] - ctr[c_], axis=1) + 1e-9
        if len(S) >= 3:
            o = obs[sl][S]; w = robust_w(o, cnt[sl][S]); keep = w > 0; S, o, w = S[keep], o[keep], w[keep]
        if len(S) >= 3:
            # 趨勢面：加權一次面（嶺回歸），斜率造成的變化限制在 slope_max 內
            X = (ctr[S] - ctr[S].mean(0)) / diag; Xa = np.hstack([np.ones((len(S), 1)), X])
            Wd = np.diag(w / w.sum()); Rg = np.diag([0, 1, 1, 1]) * P["ridge"] * 1e-2
            beta = np.linalg.solve(Xa.T @ Wd @ Xa + Rg, Xa.T @ Wd @ o)
            if P["shrink"] > 0 and it["mat"] in mat_trend:   # 測站少、或跟同材質差很多的部位，不要整塊被推成怪顏色（例：拳頭被推成粉紅）
                beta[0] = (len(S) * beta[0] + P["shrink"] * mat_trend[it["mat"]][0]) / (len(S) + P["shrink"])
            Xall = np.hstack([np.ones((n, 1)), (ctr - ctr[S].mean(0)) / diag])
            lin_part = Xall[:, 1:] @ beta[1:]; lin_part = np.clip(lin_part, -P["slope_max"], P["slope_max"])
            trend = beta[0][None] + lin_part
            # 測地距離（從每個測站出發，限制在 4×變程內）
            D = geodesic(n, r_, c_, dd, S, 4 * rho)   # (測站數, n)
            # 圖不連通的地方用 1.5×歐氏距離補
            De = np.linalg.norm(ctr[S][:, None] - ctr[None], axis=2) * 1.5
            D = np.where(np.isfinite(D), D, De)
            res = o - trend[S]
            K = np.exp(-(D[:, S] / rho) ** 2); K = 0.5 * (K + K.T) + P["nugget"] * np.eye(len(S))
            kf = np.exp(-(D / rho) ** 2)                      # (測站, n)
            wts = np.linalg.solve(K, kf)                       # 簡單克利金權重
            R = wts.T @ res if P["krige"] else np.zeros((n, 3))
            dmin = D.min(0); conf = np.exp(-dmin / lam)
            G[sl] = conf[:, None] * trend + R; CONF[sl] = conf
            stats.append(dict(part=it["name"], n=n, st=int(len(S)), trend=[round(float(v), 3) for v in beta[0]], conf_mean=round(float(conf.mean()), 3)))
        else:
            mt = mat_trend.get(it["mat"])
            if mt is None: stats.append(dict(part=it["name"], n=n, st=int(len(S)), none=True)); continue
            dE = np.linalg.norm(ctr[:, None] - mt[1][None], axis=2).min(1); conf = 0.5 * np.exp(-dE / (P["lam_mat"] * diag))
            G[sl] = conf[:, None] * mt[0][None]; CONF[sl] = conf
            stats.append(dict(part=it["name"], n=n, st=int(len(S)), from_material=True, conf_mean=round(float(conf.mean()), 3)))
    if P["mode"] == "ratio": G = np.clip(G * strength, -P["clamp"], P["clamp"])
    else: G = G * strength; G[:, 0] = np.clip(G[:, 0], -P["clampL"], P["clampL"]); G[:, 1:] = np.clip(G[:, 1:], -P["clampab"], P["clampab"])
    # lab 模式：每個部位估「算圖線性色／頂點色」的比例 k（燈光×貼圖），拿來把頂點色換算成大概的算圖色
    tri_vc = np.zeros((ntri, 3))
    for k, it in enumerate(inst):
        a = it_off[k]; vc = read_acc(J, B, it["col"])[:, :3]; tri_vc[a:a + len(it["T"])] = vc[it["T"]].mean(1)
    sel = usable if usable.any() else st
    k_all = np.median(rmean[sel] / (tri_vc[sel] + 1e-3), 0) if sel.any() else np.ones(3)
    # 三角形的值 → 頂點的 log 倍率（同一個 COLOR_0 accessor 的所有實例平均）
    accum = {}
    for k, it in enumerate(inst):
        if it["skip"]: continue
        a = it_off[k]; n = len(it["T"]); nv = len(it["V"])
        g = np.zeros((nv, 3)); c = np.zeros(nv)
        for j in range(3): np.add.at(g, it["T"][:, j], G[a:a + n]); np.add.at(c, it["T"][:, j], 1)
        gv = g / np.maximum(c, 1)[:, None]
        if P["mode"] != "ratio":
            sk = st[a:a + n] & usable[a:a + n]
            kk = np.median(rmean[a:a + n][sk] / (tri_vc[a:a + n][sk] + 1e-3), 0) if sk.sum() >= 3 else k_all
            vc = read_acc(J, B, it["col"])[:, :3]; rv = np.clip(vc * kk, 1e-4, None)
            L0 = lin2lab(rv)[:, 0]
            gv = np.log(np.clip((lab2lin(lin2lab(rv) + gv) + 1e-4) / (rv + 1e-4), 1 / P["gain_max"], P["gain_max"]))
            if P["keep_contrast"]:
                # L*≈116·Y^(1/3)−16 → 面與面的 L* 差 ∝ (L*+16)·Δln Y；變暗後把 ln Y 的偏差放大 (L0+16)/(L1+16) 倍，L* 差就維持原樣
                Y = np.clip(vc @ _M[1], 1e-5, None); lnY = np.log(Y); ref = c > 0
                dev = lnY - (lnY[ref].mean() if ref.any() else 0)
                L1 = lin2lab(rv * np.exp(gv))[:, 0]
                gam = np.clip((L0 + 16) / (L1 + 16), 1.0, P["contrast_max"])
                gv = gv + ((gam - 1) * dev)[:, None]
            gv[c == 0] = 0
        acc = accum.setdefault(it["col"], [np.zeros((nv, 3)), np.zeros(nv)]); acc[0] += gv * (c > 0)[:, None]; acc[1] += (c > 0)
    changed = {}
    for ai, (g, c) in accum.items():
        old = read_acc(J, B, ai)[:, :3]; gv = g / np.maximum(c, 1)[:, None]
        new = np.clip(old * np.exp(gv), 0, 1); write_color(J, B, ai, new); changed[ai] = (old, new)
    os.makedirs(os.path.dirname(os.path.abspath(out_glb)), exist_ok=True); save_glb(J, B, srcdir, out_glb)
    summ = dict(id=eid, align_iou=round(float(iou), 4), stations=int(st.sum()), tris=int(ntri), parts=len(inst),
                parts_skipped=sum(1 for it in inst if it["skip"]), mean_abs_loggain=round(float(np.abs(G).mean()), 4),
                clipped_frac=round(float(np.mean([((n >= 0.999) & (o * 1.0 > 0)).mean() for o, n in changed.values()])) if changed else 0, 4),
                params=P, parts_stats=stats)
    if debug:
        os.makedirs(debug, exist_ok=True)
        json.dump(summ, open(os.path.join(debug, eid + ".json"), "w", encoding="utf8"), ensure_ascii=False, indent=1)
        # 過程圖素材：測站增益圖（像素）、內插後增益圖（像素）
        gpix = np.zeros((H, W, 3)); gpix[valid] = obs[ibuf[valid]]
        Gpix = np.zeros((H, W, 3)); hit = ibuf >= 0; Gpix[hit] = G[ibuf[hit]]
        np.savez_compressed(os.path.join(debug, eid + "_maps.npz"), station=gpix.astype(np.float32), interp=Gpix.astype(np.float32),
                            valid=valid, hit=hit, concept_on_render=cl.astype(np.float32), conf=np.where(hit, CONF[np.maximum(ibuf, 0)], 0).astype(np.float32))
    return summ


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("id"); ap.add_argument("model"); ap.add_argument("render"); ap.add_argument("meta"); ap.add_argument("out")
    ap.add_argument("--debug"); ap.add_argument("--strength", type=float, default=1.0); ap.add_argument("--mode", default="lab")
    ap.add_argument("--set", action="append", default=[], help="覆寫參數，例 --set krige=0 --set rho=0.1")
    a = ap.parse_args(); P["mode"] = a.mode
    for kv in a.set:
        k, v = kv.split("="); P[k] = type(P[k])(float(v)) if not isinstance(P[k], str) else v
    if a.id in PROGRAM_COLORED: sys.exit("%s 的顏色由遊戲程式上，不改（見 NOTES）" % a.id)
    s = run(a.id, a.model, a.render, a.meta, a.out, a.debug, a.strength)
    print(json.dumps({k: v for k, v in s.items() if k not in ("parts_stats", "params")}, ensure_ascii=False))
