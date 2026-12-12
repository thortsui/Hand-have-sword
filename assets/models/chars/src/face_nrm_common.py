# 主角臉「法線／凹凸貼圖」實驗共用模組（2026-12-13）
#   問題：幾何方法（cube-fusion GLS 等）做完還剩 1～3 mm 的誤差；網格不動、只加一張法線／凹凸（位移）貼圖，能補回多少？
#   作法：所有方法都輸出同一種東西＝UV 空間的「高度圖」H（mm，沿底網格法線往外為正）；法線貼圖由 H 算出（切線空間、OpenGL 綠色朝上）。
#
#   標準答案
#     ICT 頭 t01～t08（調參）／v01～v04（驗收）：同拓樸 → 每個 UV 貼圖格都知道「真值表面在哪」
#       真值位移 D＝(真值位置 − 底網格位置)·底網格法線；真值法線＝真值網格的內插法線。
#       底網格兩種：M＝ICT 中性 m00（等於「主角網格不動」的情況）、G＝cube-fusion 相關誤差 GLS 融合結果（目前最好的幾何）。
#     LeePerrySmith：底網格＝Lee 本身、真值法線＝Lee 的真實切線空間法線貼圖（three.js 範例 Infinite-Level_02_Tangent_SmoothUV.jpg，CC-BY 3.0）。
#   「照片」：自己的軟體算圖（numpy 光柵化）——真值頭（＋Lee 的法線貼圖）在真相機下、世界座標固定的三盞燈（同 face_skin 的方位）、
#     有顏色變化的皮膚反照率（嘴唇、眉毛、紅斑、痣）、少量高光、sRGB 8 位元。方法只拿到照片＋解出的 BA 相機＋底網格。
#   指標：法線角度誤差（中位數／P90，°）、位移 RMS（mm）、同光／換光的明暗誤差（%）、分區（鼻唇溝、眼皮摺、唇紋、法令、下巴凹）、
#     加位移後的表面誤差（face_more_gt.evaluate 同一套：固定點、中線、正面深度）。
#
# 用法（DGX face-more 容器，/fm/src）：
#   python -X utf8 /fm/src/face_nrm_common.py pack            準備：UV、相機、真值、GLS 底網格（調整組用 cube-fusion 的 vgls 重算）、Lee、主角
#   python -X utf8 /fm/src/face_nrm_common.py photos          合成照片（ICT 12 顆＋Lee，4 個角度）
#   python -X utf8 /fm/src/face_nrm_common.py prep            每個（頭, 底網格）烘 UV、投影照片 → 快取
#   python -X utf8 /fm/src/face_nrm_<key>.py tune|test|lee|hero   各方法（見 run_method）
#   python -X utf8 /fm/src/face_nrm_common.py surf <key,...>   加位移後的表面誤差（face_more_gt.evaluate）
#   python -X utf8 /fm/src/face_nrm_common.py summary          總表 SUMMARY.md、比較圖
import os, sys, json, math, time, glob, struct, zlib, importlib.util
import numpy as np
from scipy import ndimage as ndi
from scipy import sparse
from scipy.sparse import linalg as spla

sys.stdout.reconfigure(encoding="utf-8")
SRC_DIR = os.path.dirname(os.path.abspath(__file__))
FM = os.environ.get("FM_WORK", "/fm")
OUT = os.path.join(FM, "out", "face-nrm")
PACK = os.path.join(OUT, "pack")
SCEN = os.environ.get("NRM_SCEN", "")        # ""＝正式（四張照片一致）；"ai"＝壓力測試：每張照片的皮膚花色、光都重畫（模擬 AI 照片不一致）
SFX = ("_" + SCEN) if SCEN else ""
CACHE = os.path.join(OUT, "cache" + SFX)
PHOTOS = os.path.join(PACK, "photos" + SFX)
GTW = os.environ.get("GT_WORK", "/work/face_pointdepth/gt_work")
GTD = "/gt"
VIEWS = ("front", "q34L", "q34R", "side")
HEADS_TUNE = ["t%02d" % k for k in range(1, 9)]
HEADS_TEST = ["v%02d" % k for k in range(1, 5)]
C0 = None      # 相機中心（從 face_pointdepth 取）

# 照片燈光（世界座標固定，方位照 face_skin：主光左前上、補光右前、輪廓光後上）
def ldir(az, el):
    a, e = math.radians(az), math.radians(el)
    return np.array([math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)])


LIGHT_PHOTO = dict(amb=0.16, lights=[(ldir(-35, 30), 0.85), (ldir(50, 5), 0.30), (ldir(150, 40), 0.45)])
LIGHT_NOVEL = dict(amb=0.12, lights=[(ldir(65, -25), 0.95)])                 # 換光源：右下方（照片裡沒有的方向）
LIGHT_TOP = dict(amb=0.12, lights=[(ldir(0, 70), 0.95)])                     # 頂光：最容易看出摺痕
REGIONS = [("nlf", "鼻唇溝"), ("lid", "眼皮摺"), ("lip", "唇紋"), ("fold", "法令"), ("chin", "下巴凹")]


# ---------------------------------------------------------------------------------------------
# 小工具
# ---------------------------------------------------------------------------------------------
def jsave(o, p):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(o, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=lambda x: x.tolist() if hasattr(x, "tolist") else str(x))


def jload(p):
    return json.load(open(p, encoding="utf-8"))


def nrm(a, axis=-1):
    return a / np.maximum(np.linalg.norm(a, axis=axis, keepdims=True), 1e-12)


def vert_normals(V, T):
    n = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    N = np.zeros_like(V, dtype=float)
    for k in range(3):
        np.add.at(N, T[:, k], n)
    return nrm(N)


def srgb2lin(x):
    x = np.asarray(x, float)
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def lin2srgb(x):
    x = np.clip(np.asarray(x, float), 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)


def lum(rgb):
    return rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722


def bilinear(img, x, y):
    """img (H,W[,C])；x＝欄、y＝列（像素中心在 i+0.5）。超出範圍夾邊。"""
    Hh, Ww = img.shape[:2]
    gx = np.clip(np.asarray(x, float) - 0.5, 0, Ww - 1.001); gy = np.clip(np.asarray(y, float) - 0.5, 0, Hh - 1.001)
    x0 = np.floor(gx).astype(int); y0 = np.floor(gy).astype(int); fx = gx - x0; fy = gy - y0
    if img.ndim == 3: fx = fx[..., None]; fy = fy[..., None]
    return (img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x0 + 1] * fx * (1 - fy) + img[y0 + 1, x0] * (1 - fx) * fy + img[y0 + 1, x0 + 1] * fx * fy)


def lowpass(x, w, sig_px):
    """遮罩加權的高斯低通（normalized convolution）"""
    if sig_px <= 0: return x.copy()
    w = w.astype(float)
    num = ndi.gaussian_filter(np.where(w > 0, x, 0) * w, sig_px, mode="constant")
    den = ndi.gaussian_filter(w, sig_px, mode="constant")
    return np.where(den > 1e-6, num / np.maximum(den, 1e-6), 0.0)


def fill_nearest(x, mask):
    """遮罩外的格子填最近的遮罩內值（算梯度時不會在邊界跳）"""
    if mask.all(): return x
    idx = ndi.distance_transform_edt(~mask, return_distances=False, return_indices=True)
    return x[tuple(idx)]


# ---------------------------------------------------------------------------------------------
# 光柵化（numpy，向量化）：同一支給「UV 烘焙」和「影像算圖」用
# ---------------------------------------------------------------------------------------------
def raster(xy, T, W, Hh, z=None, maxcand=6_000_000):
    """xy：(Nv,2) 或 (Nt,3,2) 像素座標（x＝欄、y＝列，像素 (i,j) 中心在 (j+0.5, i+0.5)）。
    z：(Nv,) 或 (Nt,3) 「越大越靠近」；None＝不做 z 緩衝（UV 用）。回傳 fid (H,W)（−1＝空）、bary (H,W,3)"""
    tri = xy if xy.ndim == 3 else xy[T]
    tz = None if z is None else (z if np.ndim(z) == 2 else z[T])
    fid = -np.ones(Hh * W, np.int64); bar = np.zeros((Hh * W, 3)); zb = np.full(Hh * W, -np.inf)
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    den = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
    ok = np.abs(den) > 1e-12
    j0 = np.ceil(tri[..., 0].min(1) - 0.5).astype(int); j1 = np.floor(tri[..., 0].max(1) - 0.5).astype(int)
    i0 = np.ceil(tri[..., 1].min(1) - 0.5).astype(int); i1 = np.floor(tri[..., 1].max(1) - 0.5).astype(int)
    j0 = np.maximum(j0, 0); i0 = np.maximum(i0, 0); j1 = np.minimum(j1, W - 1); i1 = np.minimum(i1, Hh - 1)
    w = j1 - j0 + 1; h = i1 - i0 + 1
    ok &= (w > 0) & (h > 0)
    k = np.maximum(w, h)
    ks = np.where(ok, 2 ** np.ceil(np.log2(np.maximum(k, 1))).astype(int), 0)
    for kk in np.unique(ks[ks > 0]):
        sel = np.flatnonzero(ks == kk)
        oy, ox = np.mgrid[0:kk, 0:kk]; ox = ox.ravel(); oy = oy.ravel()
        step = max(1, maxcand // (kk * kk))
        for s0 in range(0, len(sel), step):
            t = sel[s0:s0 + step]
            jj = j0[t][:, None] + ox[None]; ii = i0[t][:, None] + oy[None]
            valid = (ox[None] < w[t][:, None]) & (oy[None] < h[t][:, None])
            px = jj + 0.5; py = ii + 0.5
            at, bt, ct, dt = a[t], b[t], c[t], den[t]
            l0 = ((bt[:, 1:2] - ct[:, 1:2]) * (px - ct[:, 0:1]) + (ct[:, 0:1] - bt[:, 0:1]) * (py - ct[:, 1:2])) / dt[:, None]
            l1 = ((ct[:, 1:2] - at[:, 1:2]) * (px - ct[:, 0:1]) + (at[:, 0:1] - ct[:, 0:1]) * (py - ct[:, 1:2])) / dt[:, None]
            l2 = 1 - l0 - l1
            ins = valid & (l0 >= -1e-6) & (l1 >= -1e-6) & (l2 >= -1e-6)
            if not ins.any(): continue
            r, cidx = np.nonzero(ins)
            pix = ii[r, cidx] * W + jj[r, cidx]
            L = np.stack([l0[r, cidx], l1[r, cidx], l2[r, cidx]], 1)
            ft = t[r]
            if tz is not None:
                zc = (L * tz[ft]).sum(1)
                o = np.argsort(zc, kind="stable")
                pix, L, ft, zc = pix[o], L[o], ft[o], zc[o]
                better = zc > zb[pix]
                pix, L, ft, zc = pix[better], L[better], ft[better], zc[better]
                # 同一像素多筆：排序後最後一筆（最大 z）寫入
                zb[pix] = zc
            fid[pix] = ft; bar[pix] = L
    return fid.reshape(Hh, W), bar.reshape(Hh, W, 3)


def interp(fid, bar, T, attr):
    """頂點屬性 (Nv,C) 用重心座標內插到每格；空格＝0"""
    m = fid >= 0
    out = np.zeros(fid.shape + attr.shape[1:])
    f = fid[m]; b = bar[m]
    out[m] = (attr[T[f, 0]] * b[:, 0:1] + attr[T[f, 1]] * b[:, 1:2] + attr[T[f, 2]] * b[:, 2:3]) if attr.ndim == 2 else \
        (attr[T[f, 0]] * b[:, 0] + attr[T[f, 1]] * b[:, 1] + attr[T[f, 2]] * b[:, 2])
    return out


# ---------------------------------------------------------------------------------------------
# 相機（face_pointdepth 的弱透視：[u,v] = s·(R·(X − C0))[:2] + t）
# ---------------------------------------------------------------------------------------------
def cam_project(c, X):
    Xc = (np.atleast_2d(X) - c["C0"]) @ np.asarray(c["R"]).T
    return c["s"] * Xc[..., :2] + c["t"], Xc[..., 2] * c["zs"]


def cam_dir(c):
    """模型座標裡「朝向相機」的方向"""
    return np.asarray(c["R"])[2] * c["zs"]


def cams_from(d, C0v):
    """d：{view: {R,s,t}} → 加上 C0、zs（深度朝相機的符號：正面相機讓 +Y 朝相機）"""
    out = {v: dict(R=np.asarray(c["R"], float), s=float(c["s"]), t=np.asarray(c["t"], float), C0=np.asarray(C0v, float)) for v, c in d.items()}
    zs = 1.0 if out["front"]["R"][2] @ np.array([0, 1.0, 0]) > 0 else -1.0
    for c in out.values(): c["zs"] = zs
    return out


def cams_to_json(cams):
    return {v: dict(R=c["R"].tolist(), s=c["s"], t=c["t"].tolist()) for v, c in cams.items()}


# ---------------------------------------------------------------------------------------------
# 網格＋UV
# ---------------------------------------------------------------------------------------------
class Grid:
    """UV 貼圖格：整張圖 Rf×Rf（列方向 rowmode：'flip'＝列＝1−v（OBJ／OpenGL）、'gltf'＝列＝v），裁切 [ci0:ci0+H, cj0:cj0+W]"""
    def __init__(self, Rf, rowmode, ci0=0, cj0=0, H=None, W=None):
        self.Rf, self.rowmode, self.ci0, self.cj0 = int(Rf), rowmode, int(ci0), int(cj0)
        self.H = int(H if H is not None else Rf); self.W = int(W if W is not None else Rf)

    def px(self, uv):
        uv = np.asarray(uv, float)
        r = (1 - uv[..., 1]) if self.rowmode == "flip" else uv[..., 1]
        return np.stack([uv[..., 0] * self.Rf - self.cj0, r * self.Rf - self.ci0], -1)

    def d(self):
        return dict(Rf=self.Rf, rowmode=self.rowmode, ci0=self.ci0, cj0=self.cj0, H=self.H, W=self.W)


def crop_grid(Rf, rowmode, tri_px_full, margin=8):
    lo = np.floor(tri_px_full.reshape(-1, 2).min(0)).astype(int) - margin
    hi = np.ceil(tri_px_full.reshape(-1, 2).max(0)).astype(int) + margin
    lo = np.maximum(lo, 0); hi = np.minimum(hi, Rf)
    return Grid(Rf, rowmode, ci0=lo[1], cj0=lo[0], H=hi[1] - lo[1], W=hi[0] - lo[0])


def ict_uv(T):
    """ICT generic_neutral_mesh.obj 的 UV → 每個三角形角的 UV（跟 npz 的 T 同順序；用頂點集合比對，四邊形兩種對角線都登記）"""
    p = os.path.join(GTD, "ict", "FaceXModel", "generic_neutral_mesh.obj")
    vt = []; faces = []
    for ln in open(p, encoding="utf-8", errors="ignore"):
        if ln.startswith("vt "):
            vt.append([float(x) for x in ln.split()[1:3]])
        elif ln.startswith("f "):
            faces.append([(int(a.split("/")[0]) - 1, int(a.split("/")[1]) - 1) for a in ln.split()[1:]])
    vt = np.array(vt)
    look = {}
    for f in faces:
        n = len(f)
        vmap = {vi: ti for vi, ti in f}
        if n == 3:
            combos = [(0, 1, 2)]
        else:
            combos = [(0, 1, 2), (0, 2, 3), (0, 1, 3), (1, 2, 3)]
        for cb in combos:
            key = frozenset(f[i][0] for i in cb)
            if key not in look: look[key] = vmap
    Tuv = np.full(T.shape + (2,), np.nan)
    miss = 0
    for i, t in enumerate(T):
        m = look.get(frozenset(t.tolist()))
        if m is None: miss += 1; continue
        Tuv[i] = vt[[m[x] for x in t]]
    print("ICT UV：三角形 %d、找不到 UV %d" % (len(T), miss))
    return Tuv


def read_glb_full(path):
    """GLB → 每個 primitive：V（套節點轉換，glTF 座標）、T、UV、材質名、網格名；另回傳 images（bytes）、materials"""
    b = open(path, "rb").read()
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
        o = bv.get("byteOffset", 0) + a.get("byteOffset", 0); st = bv.get("byteStride", 0)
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
    prims = []
    def walk(i, P):
        nd = js["nodes"][i]; Mx = P @ nmat(nd)
        if "mesh" in nd:
            me = js["meshes"][nd["mesh"]]
            for pr in me["primitives"]:
                if pr.get("mode", 4) != 4: continue
                V = acc(pr["attributes"]["POSITION"]).astype(float); V = V @ Mx[:3, :3].T + Mx[:3, 3]
                T = acc(pr["indices"]).reshape(-1, 3).astype(int) if "indices" in pr else np.arange(len(V)).reshape(-1, 3)
                UV = acc(pr["attributes"]["TEXCOORD_0"]).astype(float) if "TEXCOORD_0" in pr["attributes"] else None
                mat = js["materials"][pr["material"]]["name"] if "material" in pr else None
                prims.append(dict(V=V, T=T, UV=UV, mat=mat, mesh=me.get("name", "")))
        for c in nd.get("children", []): walk(c, Mx)
    for r in js["scenes"][js.get("scene", 0)]["nodes"]:
        walk(r, np.eye(4))
    images = []
    for im in js.get("images", []):
        bv = js["bufferViews"][im["bufferView"]]; o = bv.get("byteOffset", 0)
        images.append(dict(name=im.get("name"), data=bin_[o:o + bv["byteLength"]]))
    return prims, images, js


# ---------------------------------------------------------------------------------------------
# 烘焙：底網格（＋真值網格）→ UV 貼圖格
# ---------------------------------------------------------------------------------------------
def bake(V, T, Tpx, grid, extra=None, zsel=None):
    """V (Nv,3) 模型座標、T (Nt,3)、Tpx (Nt,3,2) 貼圖格像素座標 → dict：fid、bar、P、N、Pu、Pv（每格 mm／格）、J、sgn
    zsel：UV 重疊時（例如主角臉部貼圖是正面投影，後腦、下巴底跟臉共用同一格）選「zsel 最大」的三角形"""
    fid, bar = raster(Tpx, T, grid.W, grid.H, z=zsel)
    Nv = vert_normals(V, T)
    # 每個三角形的 dP/d欄、dP/d列（解析），面積加權平均到頂點再內插 → 平滑的切線
    E1 = V[T[:, 1]] - V[T[:, 0]]; E2 = V[T[:, 2]] - V[T[:, 0]]
    q1 = Tpx[:, 1] - Tpx[:, 0]; q2 = Tpx[:, 2] - Tpx[:, 0]
    det = q1[:, 0] * q2[:, 1] - q2[:, 0] * q1[:, 1]
    okd = np.abs(det) > 1e-9
    inv = np.where(okd, 1.0 / np.where(okd, det, 1), 0)
    Pu_t = (E1 * q2[:, 1:2] - E2 * q1[:, 1:2]) * inv[:, None]
    Pv_t = (-E1 * q2[:, 0:1] + E2 * q1[:, 0:1]) * inv[:, None]
    area = np.linalg.norm(np.cross(E1, E2), axis=1)[:, None]
    Pu_v = np.zeros_like(V); Pv_v = np.zeros_like(V); cnt = np.zeros((len(V), 1))
    for k in range(3):
        np.add.at(Pu_v, T[:, k], Pu_t * area); np.add.at(Pv_v, T[:, k], Pv_t * area); np.add.at(cnt, T[:, k], area)
    Pu_v /= np.maximum(cnt, 1e-12); Pv_v /= np.maximum(cnt, 1e-12)
    m = fid >= 0
    P = interp(fid, bar, T, V); N = nrm(interp(fid, bar, T, Nv)); N[~m] = 0
    Pu = interp(fid, bar, T, Pu_v); Pv = interp(fid, bar, T, Pv_v)
    cr = np.cross(Pu, Pv)
    J = np.linalg.norm(cr, axis=-1); sgn = np.sign((cr * N).sum(-1)); sgn[sgn == 0] = 1
    out = dict(fid=fid, bar=bar, P=P, N=N, Pu=Pu, Pv=Pv, J=J, sgn=sgn, m=m, Nv=Nv)
    if extra:
        for k, a in extra.items(): out[k] = interp(fid, bar, T, a)
    return out


def along_normal(B, Pmap, mmap, iters=8, maxd=15.0):
    """「沿底網格法線打到另一個網格」（烘焙高模→低模的標準定義）：另一個網格跟底網格同 UV（同拓樸）烘成 Pmap，
    從同 UV 的點出發，在另一個網格的 UV 上牛頓迭代，讓 (Pmap(u') − P_B(u)) 跟 N_B 平行。回傳 D（mm）、u'（x,y 格座標）、有效遮罩"""
    m = B["m"]
    Pf = np.stack([fill_nearest(Pmap[..., k], mmap) for k in range(3)], -1)
    Pv_, Pu_ = np.gradient(Pf, axis=(0, 1))
    Hh, W = m.shape
    yy, xx = np.nonzero(m)
    x = xx + 0.5; y = yy + 0.5
    P0 = B["P"][m]; N0 = B["N"][m]
    for _ in range(iters):
        Q = bilinear(Pf, x, y); e = Q - P0
        rt = e - (e * N0).sum(1, keepdims=True) * N0
        A1 = bilinear(Pu_, x, y); A2 = bilinear(Pv_, x, y)
        # 解 [A1 A2] δ ≈ −rt（投影到切平面的最小平方）
        a11 = (A1 * A1).sum(1); a12 = (A1 * A2).sum(1); a22 = (A2 * A2).sum(1)
        b1 = -(A1 * rt).sum(1); b2 = -(A2 * rt).sum(1)
        det = a11 * a22 - a12 ** 2; det = np.where(np.abs(det) < 1e-12, 1e-12, det)
        dx = (a22 * b1 - a12 * b2) / det; dy = (a11 * b2 - a12 * b1) / det
        st = np.sqrt(dx ** 2 + dy ** 2); f = np.minimum(1, 6 / np.maximum(st, 1e-9))
        x = np.clip(x + dx * f, 0.5, W - 0.5); y = np.clip(y + dy * f, 0.5, Hh - 0.5)
    Q = bilinear(Pf, x, y); e = Q - P0
    D = np.zeros(m.shape); D[m] = (e * N0).sum(1)
    res = np.linalg.norm(e - (e * N0).sum(1, keepdims=True) * N0, axis=1)
    ok = np.zeros(m.shape, bool)
    ok[m] = (res < 0.3) & (np.abs(D[m]) < maxd) & (bilinear(mmap.astype(float), x, y) > 0.99)
    X = np.zeros(m.shape); Y = np.zeros(m.shape); X[m] = x; Y[m] = y
    return D, X, Y, ok


def normals_from_H(B, H, mask=None):
    """高度圖 H（mm，沿底法線）→ 新法線（每格）。δN = sgn·(Hu·(N×Pv) + Hv·(Pu×N)) / J"""
    m = B["m"] if mask is None else mask
    Hf = fill_nearest(np.where(m, H, 0.0), m)
    Hv, Hu = np.gradient(Hf)
    N, Pu, Pv, J, s = B["N"], B["Pu"], B["Pv"], B["J"], B["sgn"]
    dN = (Hu[..., None] * np.cross(N, Pv) + Hv[..., None] * np.cross(Pu, N)) * (s / np.maximum(J, 1e-9))[..., None]
    out = nrm(N + dN); out[~B["m"]] = 0
    return out


def tangent_frame(B):
    """OpenGL 切線空間：T＝dP/d欄、B＝−dP/d列（綠色朝上），對 N 正交化"""
    N = B["N"]
    T = nrm(B["Pu"] - (B["Pu"] * N).sum(-1, keepdims=True) * N)
    Bt = -B["Pv"]; Bt = Bt - (Bt * N).sum(-1, keepdims=True) * N - (Bt * T).sum(-1, keepdims=True) * T
    return T, nrm(Bt)


def to_tangent(B, Nw):
    T, Bt = tangent_frame(B)
    n = np.stack([(Nw * T).sum(-1), (Nw * Bt).sum(-1), (Nw * B["N"]).sum(-1)], -1)
    n[~B["m"]] = [0, 0, 1]
    return nrm(n)


def from_tangent(B, nts):
    T, Bt = tangent_frame(B)
    return nrm(nts[..., 0:1] * T + nts[..., 1:2] * Bt + nts[..., 2:3] * B["N"])


def shade(N, light, P=None, view=None, spec=0.0, spec_map=None, shin=30.0):
    s = np.full(N.shape[:-1], light["amb"])
    for l, w in light["lights"]:
        s = s + w * np.clip((N * l).sum(-1), 0, None)
    if spec and view is not None:
        for l, w in light["lights"]:
            h = nrm(l + view)
            sp = np.clip((N * h).sum(-1), 0, None) ** shin * w * spec
            s = s + (sp * spec_map if spec_map is not None else sp)
    return s


def integrate_normals(B, Nw, mask, lam=1e-4):
    """法線場 → 高度圖（最小平方 Poisson）：要的高度梯度 = −(δN 在切線上的分量)；給 Lee 真值法線貼圖算「真值高度」用"""
    N, Pu, Pv, J = B["N"], B["Pu"], B["Pv"], B["J"]
    # 對 z=H(x)：δN ≈ −∇H；在 UV 格上：Hu ≈ −δN·Pu、Hv ≈ −δN·Pv（一階）
    dN = Nw - N
    gu = -(dN * Pu).sum(-1); gv = -(dN * Pv).sum(-1)
    return poisson(gu, gv, mask, lam=lam)


def poisson(gu, gv, mask, lam=1e-4, w=None):
    idx = -np.ones(mask.shape, int); idx[mask] = np.arange(mask.sum()); n = int(mask.sum())
    rows, cols, vals, b, ww = [], [], [], [], []
    r = 0
    Hh, W = mask.shape
    for di, dj, g in ((0, 1, gu), (1, 0, gv)):
        a = mask[:Hh - di, :W - dj] & mask[di:, dj:]
        i, j = np.nonzero(a)
        k0 = idx[i, j]; k1 = idx[i + di, j + dj]
        gg = 0.5 * (g[i, j] + g[i + di, j + dj])
        wv = np.ones(len(i)) if w is None else np.sqrt(0.5 * (w[i, j] + w[i + di, j + dj]))
        m = len(i); rr = np.arange(r, r + m)
        rows += [rr, rr]; cols += [k1, k0]; vals += [wv, -wv]; b.append(gg * wv); r += m
    A = sparse.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(r, n))
    bb = np.concatenate(b)
    M_ = (A.T @ A + lam * sparse.identity(n)).tocsc()
    x = spla.spsolve(M_, A.T @ bb)
    out = np.zeros(mask.shape); out[mask] = x - np.median(x)
    return out


# ---------------------------------------------------------------------------------------------
# 線性 SfS（明暗推高度）：δS = c·δN，δN 是 H 梯度的線性函數 → 稀疏最小平方（加拉普拉斯平滑＋小脊）
# ---------------------------------------------------------------------------------------------
def fit_light(I, N, w, iters=3):
    """I ≈ c0 + c·N（加權、Huber 迭代）→ (c0, c)"""
    sel = w > 0.05
    A = np.concatenate([np.ones((sel.sum(), 1)), N[sel]], 1); y = I[sel]; ww = w[sel]
    x = np.linalg.lstsq(A * ww[:, None], y * ww, rcond=None)[0]
    for _ in range(iters):
        r = y - A @ x; s = 1.4826 * np.median(np.abs(r)) + 1e-6
        hw = np.minimum(1, 1.5 * s / np.maximum(np.abs(r), 1e-9))
        x = np.linalg.lstsq(A * (ww * hw)[:, None], y * ww * hw, rcond=None)[0]
    return x[0], x[1:]


def lap_matrix(mask, idx):
    Hh, W = mask.shape; n = int(mask.sum())
    i, j = np.nonzero(mask)
    rows, cols, vals = [], [], []
    k = idx[i, j]
    for di, dj in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        ii, jj = i + di, j + dj
        ok = (ii >= 0) & (ii < Hh) & (jj >= 0) & (jj < W)
        ok2 = ok.copy(); ok2[ok] = mask[ii[ok], jj[ok]]
        rows += [k[ok2], k[ok2]]; cols += [idx[ii[ok2], jj[ok2]], k[ok2]]; vals += [np.ones(ok2.sum()), -np.ones(ok2.sum())]
    return sparse.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n))


def sfs_solve(B, obs, mask, lam=0.5, mu=1e-3, irls=0):
    """obs：list of dict(q=相對明暗殘差, S=底網格明暗, c=光向量, w=權重)。解 H（mm）。"""
    idx = -np.ones(mask.shape, int); idx[mask] = np.arange(mask.sum()); n = int(mask.sum())
    Hh, W = mask.shape
    i, j = np.nonzero(mask)
    # 中央差分（邊界單邊）
    def dmat(di, dj):
        ip, jp = np.clip(i + di, 0, Hh - 1), np.clip(j + dj, 0, W - 1)
        im, jm = np.clip(i - di, 0, Hh - 1), np.clip(j - dj, 0, W - 1)
        okp = mask[ip, jp] & ((ip != i) | (jp != j)); okm = mask[im, jm] & ((im != i) | (jm != j))
        kp = np.where(okp, idx[ip, jp], idx[i, j]); km = np.where(okm, idx[im, jm], idx[i, j])
        den = okp.astype(float) + okm.astype(float); den[den == 0] = 1
        r = np.arange(n)
        return sparse.csr_matrix((np.concatenate([1 / den, -1 / den]), (np.concatenate([r, r]), np.concatenate([kp, km]))), shape=(n, n))
    Du, Dv = dmat(0, 1), dmat(1, 0)
    N, Pu, Pv, J, s = B["N"][mask], B["Pu"][mask], B["Pv"][mask], B["J"][mask], B["sgn"][mask]
    AtA = sparse.csr_matrix((n, n)); Atb = np.zeros(n)
    for o in obs:
        c = o["c"]
        cu = s * (np.cross(N, Pv) @ c) / np.maximum(J, 1e-9)
        cv = s * (np.cross(Pu, N) @ c) / np.maximum(J, 1e-9)
        w = o["w"][mask]; b = (o["q"] * o["S"])[mask]
        A = sparse.diags(cu) @ Du + sparse.diags(cv) @ Dv
        Wd = sparse.diags(w)
        AtA = AtA + A.T @ Wd @ A; Atb = Atb + A.T @ (w * b)
    L = lap_matrix(mask, idx)
    tx = float(np.median(np.sqrt(J)))           # mm／格
    Mx = (AtA + lam * (L.T @ L) / tx ** 2 + mu * sparse.identity(n)).tocsc()
    x = spla.spsolve(Mx, Atb)
    out = np.zeros(mask.shape); out[mask] = x
    return out


def shading_obs(C, view, sig_a_mm=6.0, Y=None, qclip=0.4, wmin=0.15):
    """一張照片投到 UV → 光照擬合 → 相對明暗殘差 q（去掉低頻：反照率、光照誤差）。Y＝另外算好的亮度（Retinex 用）"""
    B = C["B"]; m = C["mask_fit"]
    I = C["photo_uv"][view]; w = C["photo_w"][view] * m
    Y = lum(I) if Y is None else Y
    c0, c = fit_light(Y, B["N"], w)
    S = c0 + B["N"] @ c
    S = np.maximum(S, 0.05 * np.max(S[m]))
    r = np.where(w > 0, Y / S, 1.0)
    sp = sig_a_mm / C["tx"]
    q = r / np.maximum(lowpass(r, (w > wmin).astype(float), sp), 1e-6) - 1
    q = np.clip(np.where(w > wmin, q, 0), -qclip, qclip)
    return dict(q=q, S=S, c=c, c0=c0, w=np.where(w > wmin, w, 0), Y=Y)


def sfs_view(C, view, sig_a, lam, Yfun=None, tag="lum"):
    """單張照片的 SfS 高度（未高通），存檔快取（調參時同一組 (頭,底,角度,sig_a,lam) 只解一次）"""
    d = os.path.join(OUT, "sfs_cache" + SFX); os.makedirs(d, exist_ok=True)
    f = os.path.join(d, "%s_%s_%s_%s_a%g_l%g.npz" % (C["h"], C["base"], view, tag, sig_a, lam))
    if os.path.exists(f):
        z = np.load(f); return z["H"], z["q"]
    Y = None if Yfun is None else Yfun(C, view)
    o = shading_obs(C, view, sig_a_mm=sig_a, Y=Y)
    H = sfs_solve(C["B"], [o], C["mask_fit"], lam=lam)
    np.savez_compressed(f, H=H.astype(np.float32), q=o["q"].astype(np.float32))
    return H, o["q"]


def highpass(H, mask, sig_mm, tx):
    if sig_mm <= 0 or not np.isfinite(sig_mm): return H
    return np.where(mask, H - lowpass(H, mask.astype(float), sig_mm / tx), 0)


# ---------------------------------------------------------------------------------------------
# 分區（模型座標的具名點定義）
# ---------------------------------------------------------------------------------------------
def seg_dist(P, A, Bp):
    d = Bp - A; t = np.clip(((P - A) @ d) / max(d @ d, 1e-12), 0, 1)
    return np.linalg.norm(P - (A + t[..., None] * d), axis=-1), t


def poly_dist(P, pts, xz=True):
    """到折線的距離；xz＝只看正面投影（x,z）——摺痕曲線的 3D 點不一定剛好在皮膚上，正面投影比較穩"""
    if xz:
        P = P[..., [0, 2]]; pts = np.asarray(pts)[:, [0, 2]]
    best = np.full(P.shape[:-1], np.inf); tt = np.zeros(P.shape[:-1]); L = 0
    seglen = [np.linalg.norm(pts[k + 1] - pts[k]) for k in range(len(pts) - 1)]; tot = sum(seglen)
    for k in range(len(pts) - 1):
        d, t = seg_dist(P, pts[k], pts[k + 1])
        b = d < best; best = np.where(b, d, best); tt = np.where(b, (L + t * seglen[k]) / tot, tt); L += seglen[k]
    return best, tt


def feature_curves(pts):
    """解剖摺痕曲線（3D 折線，模型座標 mm）：鼻唇溝／法令、上眼皮摺、頦唇溝（下巴凹）、唇線"""
    p = {k: np.asarray(v, float) for k, v in pts.items()}
    cv = {}
    for sd in ("R", "L"):
        ala, mo = p["ala_" + sd], p["mouth_" + sd]
        sx = np.sign(ala[0]) if abs(ala[0]) > 1 else (1 if sd == "L" else -1)
        A = ala + np.array([sx * 4.0, -2.0, 2.0])
        E = mo + np.array([sx * 9.0, -4.0, -9.0])
        Mid = 0.5 * (A + E) + np.array([sx * 4.0, 0, 0])
        cv["nlf_" + sd] = np.array([A, 0.5 * (A + Mid), Mid, 0.5 * (Mid + E), E])
        ei, eo = p["eye_in_" + sd], p["eye_out_" + sd]
        mid = 0.5 * (ei + eo) + np.array([0, -1.0, 9.0])
        cv["lid_" + sd] = np.array([ei + np.array([0, -1.5, 5.5]), 0.5 * (ei + mid) + np.array([0, 0, 1.0]), mid,
                                    0.5 * (eo + mid) + np.array([0, 0, 1.0]), eo + np.array([0, -2.0, 4.5])])
    sl = p["sl"]
    cv["chin"] = np.array([sl + np.array([-13, -3, 3]), sl + np.array([-6, -0.5, 0.5]), sl, sl + np.array([6, -0.5, 0.5]), sl + np.array([13, -3, 3])])
    cv["lipline"] = np.array([p["mouth_R"], 0.5 * (p["mouth_R"] + p["sto"]) + np.array([0, 1.0, 0]), p["sto"],
                              0.5 * (p["mouth_L"] + p["sto"]) + np.array([0, 1.0, 0]), p["mouth_L"]])
    return cv


def region_masks(P, mask, pts):
    """回傳 {nlf, lid, lip, fold, chin, face}（布林 UV 遮罩）"""
    p = {k: np.asarray(v, float) for k, v in pts.items()}
    cv = feature_curves(pts)
    out = {}
    d1 = np.minimum(*[poly_dist(P, cv["nlf_" + s])[0] for s in ("R", "L")])
    t1 = [poly_dist(P, cv["nlf_" + s]) for s in ("R", "L")]
    up = np.zeros(P.shape[:-1], bool)
    for d, t in t1: up |= (d < 3.5) & (t < 0.5)
    out["nlf"] = mask & up
    out["fold"] = mask & (d1 < 7.0)
    dl = np.minimum(*[poly_dist(P, cv["lid_" + s])[0] for s in ("R", "L")])
    out["lid"] = mask & (dl < 3.0)
    c = 0.5 * (p["ls"] + p["li"]); hw = abs(p["mouth_L"][0] - p["mouth_R"][0]) / 2; hh = (p["ls"][2] - p["li"][2]) / 2 + 1.0
    e = ((P[..., 0] - c[0]) / hw) ** 2 + ((P[..., 2] - c[2]) / hh) ** 2
    out["lip"] = mask & (e < 1) & (P[..., 1] > c[1] - 12)
    out["chin"] = mask & (np.linalg.norm(P - p["sl"], axis=-1) < 7.0)
    return out


def face_mask(B, pts, ymin=0.15):
    p = {k: np.asarray(v, float) for k, v in pts.items()}
    P, N = B["P"], B["N"]
    m = B["m"] & (np.abs(P[..., 0] - p["prn"][0]) < 45) & (P[..., 2] > p["pg"][2] - 5) & (P[..., 2] < p["g"][2] + 20) & (N[..., 1] > ymin)
    # 眼球開口附近（眼裂內）不算：眼角連線上下 2.5 mm 帶
    for sd in ("R", "L"):
        d, t = seg_dist(P, p["eye_in_" + sd], p["eye_out_" + sd])
        m &= ~((d < 2.5) & (t > 0.02) & (t < 0.98))
    return m


# ---------------------------------------------------------------------------------------------
# 合成照片算圖（影像空間）
# ---------------------------------------------------------------------------------------------
def render_photo(V, T, Tpx, cam, grid_attr, light, size=1408, spec=0.06, bg=(196, 194, 190), Nmap=None, Bgrid=None,
                 const_alb=None, noise=1.2, seed=0, Nv=None):
    """V,T：真值網格（照片座標）；Tpx：每個三角形角的貼圖格座標（nan＝沒有 UV）；grid_attr：{'alb':(H,W,3) 線性, 'spec':(H,W)}；
    Nmap：貼圖格上的世界法線（Lee 法線貼圖）；const_alb：(Nt,3) 每個三角形固定反照率（眼球等，nan＝用貼圖）"""
    uv, z = cam_project(cam, V)
    fid, bar = raster(uv, T, size, size, z=z)
    m = fid >= 0
    Nv = vert_normals(V, T) if Nv is None else Nv
    N = nrm(interp(fid, bar, T, Nv))
    f = fid[m]; b = bar[m]
    tp = (Tpx[f] * b[:, :, None]).sum(1)
    alb = np.zeros((size, size, 3)); spm = np.ones((size, size))
    A = grid_attr["alb"]; hasuv = np.isfinite(tp).all(1)
    al = np.tile(np.array([0.62, 0.43, 0.35]), (len(f), 1))
    al[hasuv] = bilinear(A, tp[hasuv, 0], tp[hasuv, 1])
    if const_alb is not None:
        ca = const_alb[f]; okc = np.isfinite(ca).all(1); al[okc] = ca[okc]
    alb[m] = al
    if "spec" in grid_attr:
        sp = np.ones(len(f)); sp[hasuv] = bilinear(grid_attr["spec"], tp[hasuv, 0], tp[hasuv, 1]); spm[m] = sp
    if Nmap is not None:
        nn = N[m]; nn[hasuv] = nrm(bilinear(Nmap, tp[hasuv, 0], tp[hasuv, 1])); N[m] = nn
    S = shade(N, light, view=cam_dir(cam), spec=spec, spec_map=spm)
    img = alb * S[..., None] + np.where(m[..., None], 0, 0)
    # 高光加白色
    rng = np.random.default_rng(seed)
    out = lin2srgb(np.clip(img, 0, 1))
    out = np.where(m[..., None], out, np.array(bg) / 255.0)
    out = out * 255 + rng.normal(0, noise, out.shape)
    return np.clip(np.round(out), 0, 255).astype(np.uint8), m


def project_photo(C, view, img_u8, zb_tol=1.5):
    """照片 → 底網格 UV 格（雙線性取色、z 緩衝可見度、權重＝(N·朝相機)²）"""
    B = C["B"]; cam = C["cams"][view]
    uv, z = cam_project(cam, C["V"])
    zbuf = C.setdefault("_zb", {}).get(view)
    if zbuf is None:
        fid, bar = raster(uv, C["Tvis"], img_u8.shape[1], img_u8.shape[0], z=z)
        zz = np.full(fid.shape, -np.inf); mm = fid >= 0
        zz[mm] = interp(fid, bar, C["Tvis"], z[:, None])[mm][:, 0]
        C["_zb"][view] = zbuf = zz
    P = B["P"]; m = B["m"]
    puv, pz = cam_project(cam, P[m])
    zs = bilinear(np.where(np.isfinite(zbuf), zbuf, -1e9), puv[:, 0], puv[:, 1])
    vis = pz >= zs - zb_tol
    img = srgb2lin(img_u8.astype(float) / 255.0)
    col = np.zeros(P.shape); col[m] = bilinear(img, puv[:, 0], puv[:, 1])
    w = np.zeros(m.shape)
    cd = cam_dir(cam)
    ww = np.clip(B["N"][m] @ cd, 0, None) ** 2 * vis
    inside = (puv[:, 0] > 2) & (puv[:, 0] < img_u8.shape[1] - 2) & (puv[:, 1] > 2) & (puv[:, 1] < img_u8.shape[0] - 2)
    w[m] = ww * inside
    return col, w


# ---------------------------------------------------------------------------------------------
# 案例（頭×底網格）快取：方法拿得到的（照片投影、底網格烘焙、具名點）＋評分用的（真值，方法不准看）
# ---------------------------------------------------------------------------------------------
def load_pack(name):
    return dict(np.load(os.path.join(PACK, name + ".npz"), allow_pickle=True))


def ict_common():
    if "_ict" in _MEMO: return _MEMO["_ict"]
    d = load_pack("ict_common"); _MEMO["_ict"] = d
    return d


_MEMO = {}


def case_path(h, base):
    return os.path.join(CACHE, "%s_%s.npz" % (h, base))


def build_case(h, base):
    """ICT：h∈t01…v04，base∈M／G；Lee：h='lee'，base='L'；主角：h='hero'，base='H'"""
    from PIL import Image
    if h == "hero":
        return build_hero_case()
    if h == "lee":
        L = load_pack("lee")
        grid = Grid(**json.loads(str(L["grid"])))
        V = L["V"].astype(float); T = L["T"]; Tpx = L["Tpx"]
        B = bake(V, T, Tpx, grid)
        pts = json.loads(str(L["pts"]))
        cams = cams_from(json.loads(str(L["cams"])), L["C0"])
        Ntrue = from_tangent(B, L["nts"])            # 真值：Lee 法線貼圖
        Ntrue[~B["m"]] = 0
        C = dict(h=h, base=base, grid=grid.d(), V=V, T=T, Tvis=T, Tpx=Tpx, B=B, pts=pts, cams=cams, Ntrue=Ntrue, Dtrue=None)
        photos = {v: np.asarray(Image.open(os.path.join(PHOTOS, "lee_%s.png" % v)).convert("RGB")) for v in VIEWS}
    else:
        I = ict_common(); Hd = load_pack("head_" + h)
        grid = Grid(**json.loads(str(I["grid"])))
        T = I["T"]; Tpx = I["Tpx"]; skinT = I["skinT"]
        Vb = (I["Vm"] if base == "M" else Hd["Vgls"]).astype(float)
        Vt = Hd["Vt_model"].astype(float)
        sk = np.flatnonzero(np.isin(np.arange(len(T)), I["skin_idx"]))
        Ts = T[sk]; Tps = Tpx[sk]
        B = bake(Vb, Ts, Tps, grid, extra=dict(Pt=Vt, Nt=vert_normals(Vt, Ts)))
        # 底網格的具名點：m00 具名點的最近頂點 → 同一個頂點在底網格的位置（同拓樸）
        mp = json.loads(str(I["mp_pts"]))
        pts = {k: Vb[int(i)].tolist() for k, i in json.loads(str(I["mp_vidx"])).items()}
        cams = cams_from(json.loads(str(Hd["cams_ba"])), I["C0"])
        Ntm = nrm(B.pop("Nt")); Pt = B.pop("Pt")
        # 真值：沿底網格法線打到真值網格（不是同 UV 的點——同 UV 會把切向滑動算成誤差）
        Dtrue, X, Y, ok = along_normal(B, Pt, B["m"])
        Ntrue = np.zeros_like(Ntm); Ntrue[B["m"]] = nrm(bilinear(Ntm, X[B["m"]], Y[B["m"]]))
        Ntrue[~ok] = 0; Dtrue[~ok] = 0
        B["truth_ok"] = ok
        C = dict(h=h, base=base, grid=grid.d(), V=Vb, T=Ts, Tvis=I["visT"], Tpx=Tps, B=B, pts=pts, cams=cams, Ntrue=Ntrue, Dtrue=Dtrue,
                 Vt=Vt, Vt_tri=Ts)
        photos = {v: np.asarray(Image.open(os.path.join(PHOTOS, "%s_%s.png" % (h, v))).convert("RGB")) for v in VIEWS}
    finish_case(C, photos)
    return C


def finish_case(C, photos):
    B = C["B"]
    C["tx"] = float(np.median(np.sqrt(B["J"][B["m"]])))
    C["mask"] = face_mask(B, C["pts"]) & B.get("truth_ok", B["m"])
    C["mask_fit"] = C["mask"] | (B["m"] & (B["N"][..., 1] > 0.0) & (np.abs(B["P"][..., 0] - C["pts"]["prn"][0]) < 60))
    C["regions"] = region_masks(B["P"], C["mask"], C["pts"])
    C["photo_uv"], C["photo_w"] = {}, {}
    for v in VIEWS:
        C["photo_uv"][v], C["photo_w"][v] = project_photo(C, v, photos[v])
    C["photo_front"] = photos["front"][::2, ::2].copy()      # 只留正面半解析度給過程圖


def get_case(h, base):
    k = (h, base)
    if k in _MEMO: return _MEMO[k]
    p = case_path(h, base)
    if os.path.exists(p):
        d = np.load(p, allow_pickle=True)
        C = d["C"].item()
        C["regions"] = region_masks(C["B"]["P"], C["mask"], C["pts"])      # 分區定義改了不用重烘
    else:
        C = build_case(h, base)
        os.makedirs(CACHE, exist_ok=True)
        C.pop("_zb", None)
        np.savez(p, C=np.array(C, dtype=object))
    _MEMO[k] = C
    return C


# ---------------------------------------------------------------------------------------------
# 評分
# ---------------------------------------------------------------------------------------------
def angle(a, b):
    return np.degrees(np.arccos(np.clip((a * b).sum(-1), -1, 1)))


def score(C, H):
    """H（mm）→ 指標 dict"""
    B = C["B"]; m = C["mask"]
    Np = normals_from_H(B, H)
    Nt = C["Ntrue"]
    ang = angle(Np, Nt); ang0 = angle(B["N"], Nt)
    out = dict(ang_med=float(np.median(ang[m])), ang_p90=float(np.quantile(ang[m], 0.9)),
               ang0_med=float(np.median(ang0[m])), ang0_p90=float(np.quantile(ang0[m], 0.9)))
    for key, L in (("sh1", LIGHT_PHOTO), ("sh2", LIGHT_NOVEL), ("sh3", LIGHT_TOP)):
        St = shade(Nt, L); Sp = shade(Np, L); S0 = shade(B["N"], L)
        den = float(np.mean(St[m]))
        out[key] = float(np.mean(np.abs(Sp - St)[m]) / den * 100); out[key + "_0"] = float(np.mean(np.abs(S0 - St)[m]) / den * 100)
    if C.get("Dtrue") is not None:
        D = C["Dtrue"]
        out["disp_rms"] = float(np.sqrt(np.mean((H - D)[m] ** 2))); out["disp0_rms"] = float(np.sqrt(np.mean(D[m] ** 2)))
        out["disp_med"] = float(np.median(np.abs(H - D)[m])); out["disp0_med"] = float(np.median(np.abs(D[m])))
    for rk, nm in REGIONS:
        r = C["regions"][rk]
        if r.sum() < 10: continue
        out["reg_" + rk] = float(np.median(ang[r])); out["reg0_" + rk] = float(np.median(ang0[r]))
    return out


def agg(rows):
    keys = sorted({k for r in rows for k in r if isinstance(r[k], (int, float))})
    return {k: round(float(np.nanmean([r.get(k, np.nan) for r in rows])), 3) for k in keys}


# ---------------------------------------------------------------------------------------------
# 方法執行器（各 face_nrm_<key>.py 呼叫）
# ---------------------------------------------------------------------------------------------
def method_dir(key):
    return os.path.join(OUT, key)


def grid_list(spec):
    """{'a':[1,2],'b':[3]} → list of dict"""
    import itertools
    ks = list(spec.keys())
    return [dict(zip(ks, vals)) for vals in itertools.product(*[spec[k] for k in ks])]


def run_method(key, predict, default, tune_grid=None, bases=("M", "G"), objective="ang_med", lee=True, hero=True, argv=None, keep_default=False,
               hero_params=None):
    """子指令：tune（調整組格點搜尋，選 objective 最小）、test（驗收組＋存 H）、lee、hero、all"""
    argv = sys.argv[1:] if argv is None else argv
    cmd = argv[0] if argv else "all"
    D0 = method_dir(key); D = os.path.join(D0, SCEN) if SCEN else D0; os.makedirs(D, exist_ok=True)
    pfile = os.path.join(D0, "params.json")
    if SCEN and cmd == "all": cmd = "test+lee"           # 壓力測試：參數沿用正式調參，只跑驗收組＋Lee
    params = jload(pfile)["params"] if os.path.exists(pfile) else dict(default)
    t0 = time.time()
    if cmd in ("tune", "all") and tune_grid:
        res = []
        for p in grid_list(tune_grid):
            pp = dict(default); pp.update(p)
            rows = {b: [] for b in bases}
            for b in bases:
                for h in HEADS_TUNE:
                    C = get_case(h, b)
                    H, _ = predict(C, pp)
                    rows[b].append(score(C, H))
            s = {b: agg(rows[b]) for b in bases}
            obj = float(np.mean([s[b][objective] for b in bases]))
            res.append(dict(params=pp, obj=obj, summary=s))
            print("[%s tune] %s → %s %.3f（%.0fs）" % (key, json.dumps(p, ensure_ascii=False), objective, obj, time.time() - t0), flush=True)
        best = min(res, key=lambda r: r["obj"])
        params = dict(default) if keep_default else best["params"]
        jsave(dict(params=params, best=best["params"], obj=best["obj"], objective=objective, keep_default=keep_default, grid=res), os.path.join(D, "tune.json"))
        jsave(dict(params=params), pfile)
        print("[%s] 選定參數 %s" % (key, json.dumps(params, ensure_ascii=False)), flush=True)
    if cmd in ("test", "all", "test+lee"):
        out = {}
        for b in bases:
            rows = []
            for h in HEADS_TEST:
                C = get_case(h, b)
                H, dbg = predict(C, params)
                r = score(C, H); r["head"] = h; rows.append(r)
                np.savez_compressed(os.path.join(D, "H_%s_%s.npz" % (h, b)), H=H.astype(np.float32))
                if h == "v01": save_dbg(D, "%s_%s" % (h, b), dbg)
            out[b] = dict(summary=agg(rows), rows=rows)
            s = out[b]["summary"]
            print("[%s test %s] 角度 %.2f／%.2f°（無貼圖 %.2f／%.2f）位移 RMS %.3f（%.3f）明暗 同光 %.2f%% 換光 %.2f%%（%.2f／%.2f）" % (
                key, b, s["ang_med"], s["ang_p90"], s["ang0_med"], s["ang0_p90"], s.get("disp_rms", np.nan), s.get("disp0_rms", np.nan),
                s["sh1"], s["sh2"], s["sh1_0"], s["sh2_0"]), flush=True)
        jsave(dict(params=params, bases=out), os.path.join(D, "eval_test.json"))
    if cmd in ("lee", "all", "test+lee") and lee:
        C = get_case("lee", "L")
        H, dbg = predict(C, params)
        r = score(C, H)
        np.savez_compressed(os.path.join(D, "H_lee.npz"), H=H.astype(np.float32))
        save_dbg(D, "lee", dbg)
        jsave(dict(params=params, summary=r), os.path.join(D, "eval_lee.json"))
        print("[%s lee] 角度 %.2f／%.2f°（無貼圖 %.2f／%.2f）明暗 同光 %.2f%% 換光 %.2f%%（%.2f／%.2f）" % (
            key, r["ang_med"], r["ang_p90"], r["ang0_med"], r["ang0_p90"], r["sh1"], r["sh2"], r["sh1_0"], r["sh2_0"]), flush=True)
    if cmd in ("hero", "all") and hero:
        C = get_case("hero", "H")
        hp = dict(params); hp.update(hero_params or {})
        H, dbg = predict(C, hp)
        np.savez_compressed(os.path.join(D, "H_hero.npz"), H=H.astype(np.float32))
        save_dbg(D, "hero", dbg)
        write_hero_maps(C, H, D)
        print("[%s hero] H 範圍 %.2f～%.2f mm，臉部 RMS %.3f" % (key, float(H[C["mask"]].min()), float(H[C["mask"]].max()),
                                                          float(np.sqrt(np.mean(H[C["mask"]] ** 2)))), flush=True)
    print("[%s] 完成 %.0fs" % (key, time.time() - t0), flush=True)


def save_dbg(D, tag, dbg):
    if not dbg: return
    np.savez_compressed(os.path.join(D, "dbg_%s.npz" % tag), **{k: np.asarray(v, np.float32) for k, v in dbg.items()})


# ---------------------------------------------------------------------------------------------
# 主角
# ---------------------------------------------------------------------------------------------
def build_hero_case():
    from PIL import Image
    Hk = load_pack("hero")
    grid = Grid(**json.loads(str(Hk["grid"])))
    V = Hk["V"].astype(float); T = Hk["T"]; Tpx = Hk["Tpx"]
    B = bake(V, T, Tpx, grid, zsel=V[:, 1])     # 主角臉部 UV 有重疊（正面投影式）：一格只留最前面（Y 最大）的皮膚
    fm = Hk["face_tri"].astype(bool)
    # 只算臉部材質的三角形覆蓋的格（其他材質的 UV 可能疊在同一張圖的別處）
    fidf = B["fid"]; okf = fidf >= 0
    keep = np.zeros_like(okf); keep[okf] = fm[fidf[okf]]
    B["m"] = keep
    for k in ("P", "N", "Pu", "Pv"): B[k][~keep] = 0
    B["J"][~keep] = 0
    pts = json.loads(str(Hk["pts"]))
    cams = cams_from(json.loads(str(Hk["cams"])), Hk["C0"])
    C = dict(h="hero", base="H", grid=grid.d(), V=V, T=T, Tvis=T, Tpx=Tpx, B=B, pts=pts, cams=cams, Ntrue=None, Dtrue=None,
             Vgls=Hk["Vgls"].astype(float))
    photos = {v: np.asarray(Image.open(os.path.join(FM, "hero", fn)).convert("RGB")) for v, fn in
              dict(front="01-hero-photo-front.jpg", q34L="01-hero-photo-34L.jpg", q34R="01-hero-photo-34R.jpg", side="01-hero-photo-sideR.jpg").items()}
    finish_case(C, photos)
    return C


HERO_RANGE = 32.0       # 主角高度圖 PNG：0.5＝0 mm、±16 mm 滿格（幾何殘差會到 ±12 mm；16 位元解析度 0.0005 mm）


def write_hero_maps(C, H, D):
    """主角：高度圖（16 位元 PNG，0.5＝0 mm，±16 mm 滿格）＋切線空間法線貼圖（整張 2048，非臉部＝平）"""
    from PIL import Image
    g = Grid(**C["grid"]); B = C["B"]
    Hf = np.zeros((g.Rf, g.Rf)); Hc = np.where(B["m"], H, 0)
    Hf[g.ci0:g.ci0 + g.H, g.cj0:g.cj0 + g.W] = Hc
    Hf = ndi.zoom(Hf, 2048 / g.Rf, order=1)
    np.save(os.path.join(D, "hero_height_full.npy"), Hf.astype(np.float32))
    h16 = np.clip((Hf / HERO_RANGE + 0.5) * 65535, 0, 65535).astype(np.uint16)
    Image.fromarray(h16).save(os.path.join(D, "hero_height.png"))
    Np = normals_from_H(B, H); nts = to_tangent(B, Np)
    full = np.zeros((g.Rf, g.Rf, 3)); full[..., 2] = 1
    sub = full[g.ci0:g.ci0 + g.H, g.cj0:g.cj0 + g.W]; sub[B["m"]] = nts[B["m"]]
    full = nrm(ndi.zoom(full, (2048 / g.Rf, 2048 / g.Rf, 1), order=1))
    Image.fromarray(np.round((full * 0.5 + 0.5) * 255).astype(np.uint8)).save(os.path.join(D, "hero_normal.png"))


# ---------------------------------------------------------------------------------------------
# pack：DGX 容器裡跑（要 face_more_gt、cube-fusion 的函式）
# ---------------------------------------------------------------------------------------------
def cmd_pack():
    sys.path.insert(0, SRC_DIR)
    import face_more_gt as M
    import face_pointdepth as F
    import face_pointdepth_gt as G
    from PIL import Image
    os.makedirs(PACK, exist_ok=True)
    C = M.ctx()
    H0 = G.load_head("m00")
    Vm = H0["V"].astype(float); T = H0["T"]; TP = np.load(os.path.join(GTW, "heads", "m00.npz"))["TP"]
    Tuv = ict_uv(T)
    skin = np.isin(TP, ["face", "head"]) & np.isfinite(Tuv).all((1, 2))
    vis = np.isin(TP, ["face", "head", "eyeL", "eyeR"])
    print("TP 種類", {k: int((TP == k).sum()) for k in np.unique(TP)})
    # 貼圖格：整張 UV 用多大才會「臉部約 0.4 mm／格」
    mpp = C["mp"]["points"]
    pts_m = {k: v["xyz"] for k, v in mpp.items()}
    cen = Vm[T].mean(1)
    near = skin.copy(); near[skin] = (np.abs(cen[skin][:, 0]) < 70) & (cen[skin][:, 2] > pts_m["pg"][2] - 25) & (cen[skin][:, 2] < pts_m["g"][2] + 40) & (cen[skin][:, 1] > pts_m["prn"][1] - 110)
    E = Vm[T[near]]; Q = Tuv[near]
    l3 = np.linalg.norm(E[:, 1] - E[:, 0], axis=1); l2 = np.linalg.norm((Q[:, 1] - Q[:, 0]), axis=1)
    mm_per_uv = float(np.median(l3 / np.maximum(l2, 1e-9)))
    Rf = int(2 ** round(math.log2(mm_per_uv / 0.4)))
    g0 = Grid(Rf, "flip")
    grid = crop_grid(Rf, "flip", g0.px(Tuv[near]))
    print("ICT UV：每 UV 單位 %.1f mm → 整張 %d，裁切 %dx%d（%.2f mm／格）" % (mm_per_uv, Rf, grid.H, grid.W, mm_per_uv / Rf))
    Tpx = grid.px(Tuv)
    # 具名點 → 最近的 m00 頂點
    skv = np.unique(T[skin])
    vidx = {k: int(skv[np.argmin(np.linalg.norm(Vm[skv] - np.asarray(v), axis=1))]) for k, v in pts_m.items()}
    np.savez_compressed(os.path.join(PACK, "ict_common.npz"), Vm=Vm, T=T, TP=TP, Tpx=Tpx, skin_idx=np.flatnonzero(skin), skinT=T[skin],
                        visT=T[vis], grid=json.dumps(grid.d()), mp_pts=json.dumps(pts_m), mp_vidx=json.dumps(vidx), C0=np.asarray(F.C0, float))
    # 調整組的 GLS（cube-fusion vgls，跟 vfinal 同一套設定 sel=gls,sig_s=8；留一法 σ）
    sp = importlib.util.spec_from_file_location("cf", os.path.join(SRC_DIR, "face_more_cube-fusion.py"))
    CF = importlib.util.module_from_spec(sp); sp.loader.exec_module(CF)
    o = dict(CF.VOPT); o.update(sel="gls", sig_s=8.0)
    srcs = [s for s in o["srcs"].split(",") if s]
    mi = CF.model_info()
    for h in HEADS_TUNE + HEADS_TEST:
        t0 = time.time()
        case = CF.get_case(h)
        Hh = G.load_head(h)
        Va = G.sim_apply(*case["sim"], Hh["V"])
        if False:      # vfinal_*.npz 其實是最後一組選項（拿掉 ict3dmm／hv 的 GLS），不是正式 GLS → 一律重算
            Vg = np.load(os.path.join(FM, "out", "cube-fusion", "gt", "vfinal_%s.npz" % h))["V"]
            src = "vfinal"
        else:
            sg = CF.vsigma(srcs, o, exclude=h if h in HEADS_TUNE else None)
            names = [s for s in srcs + (["model"] if o["model"] else []) if s in sg]
            Vs = [mi["V"] if s == "model" else CF.src_vertices(s, h) for s in names]
            Vg, _ = CF.vgls(names, np.stack(Vs), sg, o)
            Vg = np.where(np.isfinite(Vg).all(1)[:, None], Vg, mi["V"]); src = "vgls"
        cams = {v: dict(R=c["R"].tolist(), s=float(c["s"]), t=np.asarray(c["t"]).tolist()) for v, c in case["cams"].items()}
        camt = {v: dict(R=np.asarray(c["R"]).tolist(), s=float(c["s"]), t=np.asarray(c["t"]).tolist()) for v, c in case["cams_true"].items()}
        r = M.evaluate(Vg, mi["T"], case, "gls")
        np.savez_compressed(os.path.join(PACK, "head_%s.npz" % h), Vt_raw=Hh["V"], Vt_model=Va, Vgls=Vg, cams_ba=json.dumps(cams), cams_true=json.dumps(camt),
                            sim_s=float(case["sim"][0]), sim_R=case["sim"][1], sim_t=case["sim"][2], gls_eval=json.dumps(r))
        print("pack %s（GLS 來源 %s）正面深度 %.2f／%.2f 中線 %.2f（%.0fs）" % (h, src, r["surf_med"], r["surf_p90"], r["mid_rms"], time.time() - t0), flush=True)
    pack_lee(M, F, G, C)
    pack_hero(M, F)


def pack_lee(M, F, G, C):
    """Lee：照 face_more_lee.prep 一樣的轉換（英雄座標＋剛體 ICP 到 m00＋切肩膀），但保留 UV；真值法線貼圖、顏色、高光貼圖"""
    from scipy.spatial import cKDTree
    from PIL import Image
    prims, _, _ = read_glb_full(os.path.join(GTD, "lee", "LeePerrySmith.glb"))
    pr = prims[0]; V, T, UV = pr["V"], pr["T"], pr["UV"]
    P = np.stack([-V[:, 0], V[:, 2], V[:, 1]], 1)
    Vm, Tm = M.model_mesh(); H = G.load_head("m00")
    mpts = C["truth"]["heads"]["m00"]["points"]
    nose_m = np.array(mpts["prn"]); top_m = Vm[:, 2].max()
    i_n = np.argmax(P[:, 1]); top_l = P[:, 2].max()
    s = (top_m - nose_m[2]) / (top_l - P[i_n, 2])
    Q = (P - P[i_n]) * s + nose_m
    face_m = np.unique(H["faceT"]); sel_m = Vm[face_m]
    zp = np.mean([mpts[k][2] for k in ("eye_in_R", "eye_in_L", "eye_out_R", "eye_out_L")])
    sel_m = sel_m[(np.abs(sel_m[:, 0]) < 60) & (sel_m[:, 2] > zp - 130) & (sel_m[:, 2] < zp + 60) & (sel_m[:, 1] > 60)]
    tree_m = cKDTree(sel_m)
    for it in range(30):
        cand = (np.abs(Q[:, 0]) < 60) & (Q[:, 2] > zp - 130) & (Q[:, 2] < zp + 60) & (Q[:, 1] > 60)
        d, j = tree_m.query(Q[cand]); keep = d < np.quantile(d, 0.9)
        s_, R_, t_ = F.umeyama(Q[cand][keep], sel_m[j[keep]], scale=False)
        Q = (s_ * (R_ @ Q.T)).T + t_
    keepv = Q[:, 2] > zp - 260
    tk = keepv[T].all(1); T2 = T[tk]
    used = np.unique(T2); rm = -np.ones(len(Q), int); rm[used] = np.arange(len(used))
    Vl = Q[used]; Tl = rm[T2]; UVl = UV[used]
    cen = Vl.mean(0); fc = Vl[Tl].mean(1); fn = np.cross(Vl[Tl[:, 1]] - Vl[Tl[:, 0]], Vl[Tl[:, 2]] - Vl[Tl[:, 0]])
    if ((fn * (fc - cen)).sum(1) > 0).mean() < 0.5: Tl = Tl[:, [0, 2, 1]]
    ref = np.load(os.path.join(FM, "lee_gt", "heads", "lee.npz"))["V"]
    print("Lee：頂點 %d（face_more_lee 的 %d），最大差 %.3f mm" % (len(Vl), len(ref), float(np.abs(Vl - ref).max()) if len(ref) == len(Vl) else -1))
    nimg = np.asarray(Image.open(os.path.join(GTD, "lee_nrm", "Infinite-Level_02_Tangent_SmoothUV.jpg")).convert("RGB")).astype(float) / 255
    col = srgb2lin(np.asarray(Image.open(os.path.join(GTD, "lee", "Map-COL.jpg")).convert("RGB")).astype(float) / 255)
    spc = np.asarray(Image.open(os.path.join(GTD, "lee_nrm", "Map-SPEC.jpg")).convert("L")).astype(float) / 255
    Rf = nimg.shape[0]
    g0 = Grid(Rf, "flip")
    # 臉部三角形的 UV 範圍 → 裁切
    lt = json.load(open(os.path.join(FM, "lee_gt", "truth.json"), encoding="utf-8"))["heads"]["lee"]["points"]
    cen = Vl[Tl].mean(1)
    near = (np.abs(cen[:, 0]) < 70) & (cen[:, 2] > lt["pg"][2] - 25) & (cen[:, 2] < lt["g"][2] + 40) & (cen[:, 1] > lt["prn"][1] - 110)
    Tuv = UVl[Tl]
    grid = crop_grid(Rf, "flip", g0.px(Tuv[near]))
    Tpx = grid.px(Tuv)
    sl = (slice(grid.ci0, grid.ci0 + grid.H), slice(grid.cj0, grid.cj0 + grid.W))
    nts = nrm(nimg[sl] * 2 - 1)
    Hd = load_pack("head_v01")
    cams = json.loads(str(Hd["cams_true"]))
    # Lee 不在 ICT 空間；具名點＝face_more_lee 投到 Lee 表面的點（中線點 pg 有已知誤差，只拿來定分區）
    pts = {k: v for k, v in lt.items()}
    np.savez_compressed(os.path.join(PACK, "lee.npz"), V=Vl, T=Tl, Tpx=Tpx, grid=json.dumps(grid.d()), nts=nts, alb=col[sl], spec=spc[sl],
                        pts=json.dumps(pts), cams=json.dumps(cams), C0=np.asarray(F.C0, float))
    print("Lee 貼圖格 %dx%d（整張 %d）" % (grid.H, grid.W, Rf))


def pack_hero(M, F):
    from PIL import Image
    import io
    prims, images, js = read_glb_full(os.path.join(FM, "hero", "01-hero.glb"))
    body = [p for p in prims if p["mat"] in ("M_face", "M_skin")]
    # 合併順序跟 face_more_gt.hero_head_mesh 一樣（同一個 mesh 的 primitive 依序）
    names = {p["mesh"] for p in body}
    mesh = [n for n in names if any(p["mat"] == "M_face" for p in body if p["mesh"] == n)][0]
    ps = [p for p in prims if p["mesh"] == mesh]
    Vs, Ts, UVs, FT, n0 = [], [], [], [], 0
    for p in ps:
        Vs.append(p["V"]); Ts.append(p["T"] + n0); UVs.append(p["UV"] if p["UV"] is not None else np.zeros((len(p["V"]), 2)))
        FT.append(np.full(len(p["T"]), p["mat"] == "M_face")); n0 += len(p["V"])
    V = M.gl_to_model(np.vstack(Vs)); T = np.vstack(Ts); UV = np.vstack(UVs); FT = np.concatenate(FT)
    keep = V[:, 2] > 1597.5 - 260
    tk = keep[T].all(1); T = T[tk]; FT = FT[tk]
    used = np.unique(T); remap = -np.ones(len(V), int); remap[used] = np.arange(len(used))
    V = V[used]; T = remap[T]; UV = UV[used]
    Vg = np.load(os.path.join(FM, "out", "cube-fusion", "hero", "hero_vgls.npz"))["V"]
    print("主角：頂點 %d（GLS %d）臉部三角形 %d" % (len(V), len(Vg), int(FT.sum())))
    if len(Vg) != len(V):
        Vg = V.copy()
    faceimg = [i for i in images if i["name"] == "hero01_face_n"]
    if faceimg:
        im = Image.open(io.BytesIO(faceimg[0]["data"]))
        im.convert("RGB").save(os.path.join(PACK, "hero_face_n_orig.png")); print("主角原本臉部法線貼圖", im.size)
    Rf = 1024          # 工作解析度（2048 太細，SfS 未知數會到 50 萬）；輸出時放大回 2048
    g0 = Grid(Rf, "gltf")
    Tuv = UV[T]
    grid = crop_grid(Rf, "gltf", g0.px(Tuv[FT]))
    Tpx = grid.px(Tuv)
    mp = json.load(open(os.path.join(FM, "hero", "model_points.json"), encoding="utf-8"))["points"]
    pts = {k: v["xyz"] for k, v in mp.items()}
    cj = json.load(open(os.path.join(FM, "hero", "cameras.json"), encoding="utf-8"))
    cams = {v: dict(R=cj[v]["R"], s=cj[v]["s_px_per_mm"], t=cj[v]["t"]) for v in VIEWS}
    np.savez_compressed(os.path.join(PACK, "hero.npz"), V=V, T=T, Tpx=Tpx, face_tri=FT, grid=json.dumps(grid.d()), pts=json.dumps(pts),
                        cams=json.dumps(cams), C0=np.asarray(F.C0, float), Vgls=Vg)
    print("主角貼圖格 %dx%d（整張 %d）具名點 %s" % (grid.H, grid.W, Rf, sorted(pts)))


# ---------------------------------------------------------------------------------------------
# 合成照片
# ---------------------------------------------------------------------------------------------
def ict_albedo(grid, P, pts, seed=3):
    """ICT 用的皮膚反照率（線性 RGB，在貼圖格上）：底色＋嘴唇偏紅＋眉毛深＋紅斑（色度）＋明暗斑＋痣"""
    rng = np.random.default_rng(seed)
    Hh, W = P.shape[:2]
    base = np.array([0.56, 0.36, 0.28])
    alb = np.tile(base, (Hh, W, 1))
    p = {k: np.asarray(v, float) for k, v in pts.items()}
    c = 0.5 * (p["ls"] + p["li"]); hw = abs(p["mouth_L"][0] - p["mouth_R"][0]) / 2 + 1; hh = (p["ls"][2] - p["li"][2]) / 2 + 1.5
    e = ((P[..., 0] - c[0]) / hw) ** 2 + ((P[..., 2] - c[2]) / hh) ** 2
    lipw = np.clip(1.3 - e, 0, 1) * (P[..., 1] > c[1] - 15)
    alb = alb * (1 - lipw[..., None]) + np.array([0.50, 0.22, 0.20]) * lipw[..., None]
    for sd in ("R", "L"):
        ei, eo = p["eye_in_" + sd], p["eye_out_" + sd]
        a = ei + np.array([0, 0, 12.0]); b = eo + np.array([0, 0, 13.0])
        d, t = seg_dist(P, a, b)
        bw = np.clip(1 - d / 3.5, 0, 1) * (t > 0.0) * 0.85
        alb = alb * (1 - bw[..., None]) + np.array([0.10, 0.07, 0.05]) * bw[..., None]
    n1 = ndi.gaussian_filter(rng.normal(size=(Hh, W)), 10); n1 /= n1.std() + 1e-9
    n2 = ndi.gaussian_filter(rng.normal(size=(Hh, W)), 3); n2 /= n2.std() + 1e-9
    red = np.clip(n1, 0, None) * 0.10
    alb = alb * (1 + np.stack([red * 0.3, -red, -red * 0.8], -1)) * (1 + 0.04 * n2)[..., None]
    for _ in range(6):
        i, j = rng.integers(0, Hh), rng.integers(0, W)
        yy, xx = np.ogrid[:Hh, :W]
        r2 = (yy - i) ** 2 + (xx - j) ** 2
        alb = alb * (1 - 0.6 * np.exp(-r2 / (2 * 2.0 ** 2)))[..., None]
    return np.clip(alb, 0.01, 1)


def ai_jitter(alb, seed, Hh_W=None):
    """壓力測試：每張照片的皮膚花色重畫（色度＋亮度斑、新的痣）"""
    rng = np.random.default_rng(seed)
    Hh, W = alb.shape[:2]
    n1 = ndi.gaussian_filter(rng.normal(size=(Hh, W)), 8); n1 /= n1.std() + 1e-9
    n2 = ndi.gaussian_filter(rng.normal(size=(Hh, W)), 2.5); n2 /= n2.std() + 1e-9
    red = np.clip(n1, 0, None) * 0.12
    a = alb * (1 + np.stack([red * 0.3, -red, -red * 0.8], -1)) * (1 + 0.06 * n2)[..., None]
    yy, xx = np.ogrid[:Hh, :W]
    for _ in range(5):
        i, j = rng.integers(0, Hh), rng.integers(0, W)
        a = a * (1 - 0.6 * np.exp(-((yy - i) ** 2 + (xx - j) ** 2) / (2 * 2.0 ** 2)))[..., None]
    return np.clip(a, 0.01, 1)


def ai_light(seed):
    rng = np.random.default_rng(seed)
    az, el = -35 + rng.uniform(-10, 10), 30 + rng.uniform(-8, 8)
    L = dict(LIGHT_PHOTO); L["lights"] = [(ldir(az, el), 0.85 * rng.uniform(0.85, 1.15))] + LIGHT_PHOTO["lights"][1:]
    return L


def cmd_photos():
    from PIL import Image
    os.makedirs(PHOTOS, exist_ok=True)
    I = ict_common(); grid = Grid(**json.loads(str(I["grid"])))
    T = I["T"]; TP = I["TP"]; Tpx = I["Tpx"]
    vis = np.isin(TP, ["face", "head", "eyeL", "eyeR"])
    Tv = T[vis]; Tpv = Tpx[vis]
    ca = np.full((len(Tv), 3), np.nan); eye = np.isin(TP[vis], ["eyeL", "eyeR"]); ca[eye] = [0.55, 0.52, 0.50]
    Tpv = np.where(eye[:, None, None], np.nan, Tpv)
    # 反照率畫在 m00 的貼圖格（所有頭同一張：同拓樸＝同一塊皮膚）
    skinT = I["skinT"]; sk = I["skin_idx"]
    Bm = bake(I["Vm"].astype(float), skinT, Tpx[sk], grid)
    pts_m = json.loads(str(I["mp_pts"]))
    alb = fill_nearest(ict_albedo(grid, Bm["P"], pts_m), Bm["m"])
    np.save(os.path.join(PACK, "ict_albedo.npy"), alb.astype(np.float32))
    for h in (HEADS_TEST if SCEN else HEADS_TUNE + HEADS_TEST):
        Hd = load_pack("head_" + h)
        cams = cams_from(json.loads(str(Hd["cams_true"])), I["C0"])
        V = Hd["Vt_raw"].astype(float)
        Nv = vert_normals(V, I["skinT"])
        for k, v in enumerate(VIEWS):
            sd = zlib.crc32(("%s|%s" % (h, v)).encode()) % 100000
            a_ = ai_jitter(alb, sd) if SCEN == "ai" else alb
            L_ = ai_light(sd) if SCEN == "ai" else LIGHT_PHOTO
            img, _ = render_photo(V, Tv, Tpv, cams[v], dict(alb=a_), L_, const_alb=ca, seed=sd, Nv=Nv)
            Image.fromarray(img).save(os.path.join(PHOTOS, "%s_%s.png" % (h, v)))
        print("照片", h, flush=True)
    L = load_pack("lee")
    lg = Grid(**json.loads(str(L["grid"])))
    V = L["V"].astype(float); T = L["T"]; Tpx = L["Tpx"]
    B = bake(V, T, Tpx, lg)
    Nw = fill_nearest(from_tangent(B, L["nts"]), B["m"])
    cams = cams_from(json.loads(str(L["cams"])), L["C0"])
    for v in VIEWS:
        sd = zlib.crc32(("lee|%s" % v).encode()) % 100000
        a_ = ai_jitter(L["alb"], sd) if SCEN == "ai" else L["alb"]
        L_ = ai_light(sd) if SCEN == "ai" else LIGHT_PHOTO
        img, _ = render_photo(V, T, Tpx, cams[v], dict(alb=a_, spec=L["spec"]), L_, Nmap=Nw, seed=7, spec=0.10)
        Image.fromarray(img).save(os.path.join(PHOTOS, "lee_%s.png" % v))
    print("照片 lee")


def cmd_prep(which=None):
    todo = [(h, b) for h in (HEADS_TEST if SCEN else HEADS_TUNE + HEADS_TEST) for b in ("M", "G")] + [("lee", "L")] + ([] if SCEN else [("hero", "H")])
    if which: todo = [t for t in todo if t[0] in which.split(",")]
    for h, b in todo:
        t0 = time.time()
        p = case_path(h, b)
        if os.path.exists(p): os.remove(p)
        C = get_case(h, b)
        m = C["mask"]
        msg = "%s/%s 臉部格 %d、%.2f mm／格" % (h, b, int(m.sum()), C["tx"])
        if C.get("Dtrue") is not None:
            msg += "、真值位移 RMS %.2f mm、法線差中位 %.2f°" % (float(np.sqrt(np.mean(C["Dtrue"][m] ** 2))), float(np.median(angle(C["B"]["N"], C["Ntrue"])[m])))
        elif C.get("Ntrue") is not None:
            msg += "、法線貼圖差中位 %.2f°" % float(np.median(angle(C["B"]["N"], C["Ntrue"])[m]))
        msg += "；分區格數 " + ", ".join("%s %d" % (k, int(v.sum())) for k, v in C["regions"].items())
        msg += "；照片權重>0.2 的格：" + ", ".join("%s %.0f%%" % (v, 100 * float((C["photo_w"][v][m] > 0.2).mean())) for v in VIEWS)
        print(msg, "（%.0fs）" % (time.time() - t0), flush=True)


# ---------------------------------------------------------------------------------------------
# 表面誤差（face_more_gt.evaluate）：H 取樣到頂點 → 頂點沿法線移動
# ---------------------------------------------------------------------------------------------
def H_at_vertices(C, H):
    """每個頂點的貼圖格座標（取第一個用到它的角），雙線性取 H；遮罩外＝0"""
    T, Tpx = C["T"], C["Tpx"]
    nv = len(C["V"])
    vpx = np.full((nv, 2), np.nan)
    flat = T.ravel(); fp = Tpx.reshape(-1, 2)
    vpx[flat[::-1]] = fp[::-1]
    Hm = np.where(C["B"]["m"], H, 0.0)
    ok = np.isfinite(vpx).all(1)
    out = np.zeros(nv)
    out[ok] = bilinear(Hm, vpx[ok, 0], vpx[ok, 1])
    return out


def cmd_surf(keys):
    sys.path.insert(0, SRC_DIR)
    import face_more_gt as M
    import face_pointdepth_gt as G
    I = ict_common()
    res = {}
    for key in keys:
        D = method_dir(key)
        out = {}
        for b in ("M", "G"):
            rows = []
            for h in HEADS_TEST:
                f = os.path.join(D, "H_%s_%s.npz" % (h, b))
                if not os.path.exists(f) and key not in ("none",): continue
                C = get_case(h, b)
                H = np.load(f)["H"] if os.path.exists(f) else np.zeros(C["mask"].shape)
                Hd = load_pack("head_" + h)
                case = dict(h=h, sim=(float(Hd["sim_s"]), Hd["sim_R"], Hd["sim_t"]), dm=M.ctx()["dm"])
                Vb = (I["Vm"] if b == "M" else Hd["Vgls"]).astype(float)
                Nv = vert_normals(Vb, C["T"])
                hv = H_at_vertices(C, H)
                r = M.evaluate(Vb + hv[:, None] * Nv, I["T"], case, key)
                rows.append(r)
            if rows:
                out[b] = dict(summary=M.summarize(rows), rows=rows)
                print("[surf %s %s] %s" % (key, b, M.fmt_row(key, out[b]["summary"])), flush=True)
        jsave(out, os.path.join(D, "eval_surf.json"))
        res[key] = out
    return res


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "pack": cmd_pack()
    elif a[0] == "photos": cmd_photos()
    elif a[0] == "prep": cmd_prep(a[1] if len(a) > 1 else None)
    elif a[0] == "surf": cmd_surf(a[1].split(","))
    else: print("未知指令", a)
