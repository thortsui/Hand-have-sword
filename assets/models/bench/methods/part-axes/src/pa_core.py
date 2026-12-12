# part-axes（部位比例差異軸）核心：
#  - 讀 glTF/GLB，算每個網格節點的世界座標頂點（glTF 空間：Y 上、怪物面向 +Z）
#  - 依節點名稱分群（部位），每個差異軸＝對某些部位做「沿某方向縮放（以錨點為中心）＋帶動相連部位平移」
#  - 只改頂點座標與法線，節點 TRS、階層、名稱、材質、三角形全部原封不動 → 遊戲動畫照舊
#  - 快速剪影評分（跟 bench_score.py 同一套剪影／邊界／比例公式，算圖改成三角形投影）
import os, sys, re, json, math, struct, numpy as np
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__))
BENCH = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
ROOT = os.path.abspath(os.path.join(BENCH, "..", "..", ".."))
sys.path.insert(0, HERE); sys.path.insert(0, BENCH)
from gltf_io import G
import bench_score as bs

def quat_m(q):
    x, y, z, w = q
    return np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)], [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)], [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])

def node_m(n):
    if "matrix" in n: return np.array(n["matrix"], float).reshape(4, 4).T
    M = np.eye(4); R = quat_m(n.get("rotation", [0, 0, 0, 1])) * np.array(n.get("scale", [1, 1, 1]))[None]
    M[:3, :3] = R; M[:3, 3] = n.get("translation", [0, 0, 0]); return M

class Model:
    def __init__(s, path):
        s.g = G(path); j = s.g.j; s.path = path
        par = {}
        for i, n in enumerate(j["nodes"]):
            for c in n.get("children", []): par[c] = i
        s.parent = par
        W = {}
        def wm(i):
            if i not in W: W[i] = (wm(par[i]) if i in par else np.eye(4)) @ node_m(j["nodes"][i])
            return W[i]
        s.inst = []   # 每個 primitive 一筆
        for i, n in enumerate(j["nodes"]):
            if "mesh" not in n: continue
            M = wm(i)
            for p in j["meshes"][n["mesh"]]["primitives"]:
                pa = p["attributes"]["POSITION"]; P = s.g.acc(pa).astype(float)
                Pw = P @ M[:3, :3].T + M[:3, 3]
                na = p["attributes"].get("NORMAL"); N = s.g.acc(na).astype(float) if na is not None else None
                if "indices" in p: idx = s.g.acc(p["indices"]).reshape(-1).astype(np.int64)
                else: idx = np.arange(len(P))
                if p.get("mode", 4) != 4: idx = np.zeros(0, np.int64)
                s.inst.append(dict(node=i, name=n.get("name", ""), M=M, pos=pa, nrm=na, P0=Pw, N0=N, tri=idx.reshape(-1, 3)))
        s.names = [d["name"] for d in s.inst]
        allp = np.concatenate([d["P0"] for d in s.inst]); s.bmin, s.bmax = allp.min(0), allp.max(0)
        s.H = float(s.bmax[1] - s.bmin[1])

    # ---------- 分群
    def sel(s, pat):
        if pat is None: return []
        if isinstance(pat, (list, tuple)): pat = "|".join("(?:%s)" % p for p in pat)
        r = re.compile(pat); return [k for k, nm in enumerate(s.names) if r.search(nm)]

    def bbox_of(s, P, ks):
        if not ks: return None
        a = np.concatenate([P[k] for k in ks]); return a.min(0), a.max(0)

    # ---------- 套用差異軸
    def apply(s, axes, vals):
        """axes：差異軸定義清單；vals：每軸的值（縮放倍率，1＝原本；move 類是「模型高度的比例」）。回傳每個 inst 的新世界座標與 3×3 Jacobian。"""
        P = [d["P0"].copy() for d in s.inst]; J = [np.eye(3) for _ in s.inst]
        for ax, v in zip(axes, vals):
            ks = s.sel(ax["parts"]); cs = [k for k in s.sel(ax.get("carry")) if k not in ks]
            if not ks: continue
            kind = ax.get("kind", "scale")
            if kind == "move":
                d = np.array(ax["dir"], float) * v * s.H
                for k in ks + cs: P[k] = P[k] + d
                continue
            if kind == "spread":      # 左右部位往外（正）／往內（負）平移，v＝模型高度的比例
                for k in ks + cs:
                    sg = 1.0 if s.inst[k]["P0"][:, 0].mean() >= 0 else -1.0
                    P[k] = P[k] + np.array([sg * v * s.H, 0, 0])
                continue
            if kind == "taper":       # 上下漸變寬窄：x、z 依高度線性縮放，v＝頂端相對底端的寬度變化
                lo, hi = s.bbox_of(P, ks); h = max(1e-6, hi[1] - lo[1]); c = (lo + hi) / 2
                for k in ks:
                    t = (P[k][:, 1] - lo[1]) / h - 0.5; f = 1 + v * t
                    P[k] = P[k].copy(); P[k][:, 0] = c[0] + (P[k][:, 0] - c[0]) * f; P[k][:, 2] = c[2] + (P[k][:, 2] - c[2]) * f
                    J[k] = np.diag([1 + v * 0.0, 1, 1 + v * 0.0]) @ J[k]   # 法線用近似（只差斜率項）
                continue
            dirs = ax.get("dirs", "xyz"); sv = np.ones(3)
            for c in dirs: sv["xyz".index(c)] = v
            if ax.get("keepvol"):      # 拉長同時變細（體積大致不變）
                other = [i for i in range(3) if "xyz"[i] not in dirs]
                for i in other: sv[i] = v ** (-len(dirs) / (2.0 * max(1, len(other))))
            groups = [[k] for k in ks] if ax.get("each") else [ks]
            if ax.get("sides"):        # 左右分開各自當一組（以 x 正負分）
                groups = [[k for k in ks if s.inst[k]["P0"][:, 0].mean() >= 0], [k for k in ks if s.inst[k]["P0"][:, 0].mean() < 0]]
                groups = [g for g in groups if g]
            for gk in groups:
                lo, hi = s.bbox_of(P, gk); a = (lo + hi) / 2
                anc = ax.get("anchor", {})
                for i, c in enumerate("xyz"):
                    m = anc.get(c, "c")
                    if m == "lo": a[i] = lo[i]
                    elif m == "hi": a[i] = hi[i]
                    elif m == "o": a[i] = 0.0
                    elif isinstance(m, (int, float)): a[i] = m
                S = np.diag(sv)
                for k in gk: P[k] = a + (P[k] - a) @ S; J[k] = S @ J[k]
                # 相連部位：用「離這組外框最近的那個頂點」（接點）的位移，整塊平移
                sgn = np.sign(np.concatenate([P[q] for q in gk])[:, 0].mean())
                for k in cs:
                    if ax.get("sides") or ax.get("each"):
                        if np.sign(s.inst[k]["P0"][:, 0].mean()) != sgn and abs(s.inst[k]["P0"][:, 0].mean()) > 1e-3: continue
                    q = P[k]; cl = np.clip(q, lo, hi); dd = ((q - cl) ** 2).sum(1); at = q[int(np.argmin(dd))]
                    off = (a + (at - a) @ S) - at
                    P[k] = P[k] + off
        return P, J

    # ---------- 存檔（只改 POSITION／NORMAL）
    def save(s, P, J, out):
        g = s.g
        for d, Pw, Jk in zip(s.inst, P, J):
            M = d["M"]; Mi = np.linalg.inv(M)
            g.put(d["pos"], Pw @ Mi[:3, :3].T + Mi[:3, 3])
            if d["nrm"] is not None:
                R = M[:3, :3]; nw = d["N0"] @ np.linalg.inv(R)       # 局部法線 → 世界（n_w ∝ R^-T n）
                nw = nw @ np.linalg.inv(Jk)                         # 變形：n' ∝ J^-T n
                nl = nw @ R                                         # 世界 → 局部（n_l ∝ R^T n_w）
                nl /= np.linalg.norm(nl, axis=1, keepdims=True) + 1e-12
                g.put(d["nrm"], nl)
        embed_and_save(g, out)

def embed_and_save(g, out):
    """把外部 .bin／貼圖都包進單一 GLB（buffer 0）。"""
    j = g.j
    if len(g.bins) > 1 or any("uri" in im for im in j.get("images", [])):
        blob = bytearray(); base = []
        for b in g.bins:
            base.append(len(blob)); blob += b; blob += b"\0" * ((4 - len(blob) % 4) % 4)
        for bv in j["bufferViews"]:
            bv["byteOffset"] = bv.get("byteOffset", 0) + base[bv["buffer"]]; bv["buffer"] = 0
        for im in j.get("images", []):
            if "uri" in im:
                data = open(os.path.join(g.dir, im["uri"]), "rb").read()
                mt = "image/png" if im["uri"].lower().endswith(".png") else "image/jpeg"
                off = len(blob); blob += data; blob += b"\0" * ((4 - len(blob) % 4) % 4)
                j["bufferViews"].append(dict(buffer=0, byteOffset=off, byteLength=len(data)))
                del im["uri"]; im["bufferView"] = len(j["bufferViews"]) - 1; im["mimeType"] = mt
        j["buffers"] = [dict(byteLength=len(blob))]; g.bins = [blob]
    else:
        j["buffers"][0].pop("uri", None); j["buffers"][0]["byteLength"] = len(g.bins[0])
    g.save(out)

# ======================================================================= 快速剪影評分
REFS = {e["id"]: e for e in json.load(open(os.path.join(BENCH, "bench_refs.json"), encoding="utf8"))["entries"]}
VIEWS = json.load(open(os.path.join(BENCH, "views.json"), encoding="utf8"))

def to_bl(P): return np.stack([P[:, 0], -P[:, 2], P[:, 1]], 1)   # glTF → Blender（Z 上、面向 −Y）

def tris_bl(model, P):
    return np.concatenate([to_bl(Pk)[d["tri"]] for Pk, d in zip(P, model.inst) if len(d["tri"])])

def sil(model, P, view, res=512):
    T = tris_bl(model, P); flat = T.reshape(-1, 3); bmin, bmax = flat.min(0), flat.max(0)
    loc, tgt, lens = bs.creature_cam(view, bmin, bmax)
    S = 2; im = bs.raster_sil(T, loc, tgt, lens, res * S, res * S)   # 2 倍超取樣再縮（近似 Cycles 邊緣反鋸齒）
    return im.resize((res, res), Image.BILINEAR)

def align_local(alpha, cm, init):
    """搜尋用的快速對齊：從上一次的對齊（s, tx, ty）出發做爬山（步長 8→1 px、縮放 2^(±k/96)）。"""
    H, W = cm.shape; ca = cm.sum()
    def iou(s, tx, ty):
        w = np.asarray(alpha.transform((W, H), Image.AFFINE, (1 / s, 0, -tx / s, 0, 1 / s, -ty / s), resample=Image.BILINEAR)) >= 128
        i = np.logical_and(w, cm).sum(); return i / (w.sum() + ca - i + 1e-9)
    s, tx, ty = init; best = iou(s, tx, ty)
    for st, ss in ((8, 4), (4, 2), (2, 1), (1, 0.5)):
        moved = True
        while moved:
            moved = False
            for cand in ((s * 2 ** (ss / 48), tx, ty), (s * 2 ** (-ss / 48), tx, ty), (s, tx + st, ty), (s, tx - st, ty), (s, tx, ty + st), (s, tx, ty - st)):
                v = iou(*cand)
                if v > best + 1e-6: best, (s, tx, ty), moved = v, cand, True; break
    return best, s, tx, ty

def geo_score(e, alpha, init=None):
    """跟 bench score_creature 同一套剪影／邊界／比例；回傳 dict 與幾何分（滿分 65）。init 給了就用快速對齊。"""
    C = bs.concept_ref(e); cm = C["mask"]
    iou, sc, tx, ty = align_local(alpha, cm, init) if init else bs.align(alpha, cm)
    W, H = C["W"], C["H"]
    rw = alpha.transform((W, H), Image.AFFINE, (1 / sc, 0, -tx / sc, 0, 1 / sc, -ty / sc), resample=Image.BILINEAR)
    rm = bs.fill_holes(np.asarray(rw) >= 128)
    ec, er = cm & ~bs.erode(cm), rm & ~bs.erode(rm)
    pc, pr = np.argwhere(ec).astype(float), np.argwhere(er).astype(float)
    def nn(A, B): return np.concatenate([np.sqrt(((A[i:i + 1500, None] - B[None]) ** 2).sum(-1)).min(1) for i in range(0, len(A), 1500)])
    d = np.concatenate([nn(pc, pr), nn(pr, pc)]) / bs.AN_H * 100; p90 = float(np.percentile(d, 90))
    arc, rbc, cbc, fc = bs.profiles(cm); arr, rbr, cbr, fr = bs.profiles(rm)
    parts = dict(aspect=abs(math.log(arr / arc)), rows=float(np.abs(rbc - rbr).mean()), cols=float(np.abs(cbc - cbr).mean()), fill=abs(fr - fc))
    if e.get("cls") == "biped": parts["head"] = abs(bs.neck_ratio(rm) - bs.neck_ratio(cm)) * 2
    pe = float(np.mean(list(parts.values())))
    sub = dict(sil=bs.clamp01(iou), bnd=bs.clamp01(1 - p90 / 20), prop=bs.clamp01(1 - pe / 0.3))
    g = 100 * (0.30 * sub["sil"] + 0.20 * sub["bnd"] + 0.15 * sub["prop"])
    return dict(iou=float(iou), p90=p90, prop=pe, parts=parts, geo=g, al=(sc, tx, ty))
