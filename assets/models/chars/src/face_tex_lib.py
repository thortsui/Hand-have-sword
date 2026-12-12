# 臉部顏色貼圖實驗（face_tex）共用工具：GLB 讀取、軟體光柵化、相機、合成照片、逐貼圖格取樣、指標。
# 純 numpy／scipy／PIL（＋cv2 只用來做影像縮放／重映射），本機可跑；重的部分用 local_run.py 包。
# 座標：英雄座標 mm（X＝人物右手方向、Y＝朝前（鼻尖方向）、Z＝上）。
import os, sys, json, struct, math
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
CHARS = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(CHARS)))
FT = os.path.join(CHARS, "face_tex")
GT = os.path.join(FT, "_gt")
SITE = r"C:\Users\ethan\AppData\Local\Temp\claude\s\815745965785\scratchpad\facesite\img"


# ---------------------------------------------------------------------------------------------
# 色彩
# ---------------------------------------------------------------------------------------------
def s2l(c):
    c = np.asarray(c, float)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def l2s(c):
    c = np.clip(np.asarray(c, float), 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


_M = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
_WP = np.array([0.95047, 1.0, 1.08883])


def lin2lab(c):
    X = (np.asarray(c, float) @ _M.T) / _WP
    f = np.where(X > (6 / 29) ** 3, np.cbrt(np.maximum(X, 0)), X / (3 * (6 / 29) ** 2) + 4 / 29)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def lab2lin(L):
    L = np.asarray(L, float)
    fy = (L[..., 0] + 16) / 116; fx = fy + L[..., 1] / 500; fz = fy - L[..., 2] / 200
    f = np.stack([fx, fy, fz], -1)
    X = np.where(f > 6 / 29, f ** 3, 3 * (6 / 29) ** 2 * (f - 4 / 29)) * _WP
    return X @ np.linalg.inv(_M).T


def de2000(a, b):
    """CIEDE2000（Lab 陣列 ...×3）"""
    L1, a1, b1 = a[..., 0], a[..., 1], a[..., 2]; L2, a2, b2 = b[..., 0], b[..., 1], b[..., 2]
    C1 = np.hypot(a1, b1); C2 = np.hypot(a2, b2); Cb = (C1 + C2) / 2
    G = 0.5 * (1 - np.sqrt(Cb ** 7 / (Cb ** 7 + 25.0 ** 7)))
    a1p = (1 + G) * a1; a2p = (1 + G) * a2
    C1p = np.hypot(a1p, b1); C2p = np.hypot(a2p, b2)
    h1p = np.degrees(np.arctan2(b1, a1p)) % 360; h2p = np.degrees(np.arctan2(b2, a2p)) % 360
    dLp = L2 - L1; dCp = C2p - C1p
    dh = h2p - h1p; dh = np.where(dh > 180, dh - 360, np.where(dh < -180, dh + 360, dh)); dh = np.where(C1p * C2p == 0, 0, dh)
    dHp = 2 * np.sqrt(C1p * C2p) * np.sin(np.radians(dh) / 2)
    Lbp = (L1 + L2) / 2; Cbp = (C1p + C2p) / 2
    hs = h1p + h2p
    hbp = np.where(C1p * C2p == 0, hs, np.where(np.abs(h1p - h2p) <= 180, hs / 2, np.where(hs < 360, (hs + 360) / 2, (hs - 360) / 2)))
    T = 1 - 0.17 * np.cos(np.radians(hbp - 30)) + 0.24 * np.cos(np.radians(2 * hbp)) + 0.32 * np.cos(np.radians(3 * hbp + 6)) - 0.20 * np.cos(np.radians(4 * hbp - 63))
    dth = 30 * np.exp(-((hbp - 275) / 25) ** 2)
    Rc = 2 * np.sqrt(Cbp ** 7 / (Cbp ** 7 + 25.0 ** 7))
    Sl = 1 + 0.015 * (Lbp - 50) ** 2 / np.sqrt(20 + (Lbp - 50) ** 2); Sc = 1 + 0.045 * Cbp; Sh = 1 + 0.015 * Cbp * T
    Rt = -np.sin(np.radians(2 * dth)) * Rc
    return np.sqrt((dLp / Sl) ** 2 + (dCp / Sc) ** 2 + (dHp / Sh) ** 2 + Rt * (dCp / Sc) * (dHp / Sh))


# ---------------------------------------------------------------------------------------------
# GLB
# ---------------------------------------------------------------------------------------------
def read_glb_prims(path):
    """回傳 primitive 清單：dict(mesh, mat, V（英雄座標 mm）, N, UV（glTF 慣例 v 往下）, T)。
    皮膚網格（有 JOINTS）不套節點矩陣（glTF 規定），其他套。英雄座標＝(x, −z, y)×1000（＝Blender 座標，人物朝 +Y、人物右手 +X）。"""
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
    out = []
    def walk(i, P):
        nd = js["nodes"][i]; M = P @ nmat(nd)
        if "mesh" in nd:
            me = js["meshes"][nd["mesh"]]
            for pr in me["primitives"]:
                if pr.get("mode", 4) != 4: continue
                at = pr["attributes"]
                V = acc(at["POSITION"]).astype(float); Nn = acc(at["NORMAL"]).astype(float) if "NORMAL" in at else None
                UV = acc(at["TEXCOORD_0"]).astype(float) if "TEXCOORD_0" in at else None
                T = acc(pr["indices"]).reshape(-1, 3).astype(int) if "indices" in pr else np.arange(len(V)).reshape(-1, 3)
                if "JOINTS_0" not in at:
                    V = V @ M[:3, :3].T + M[:3, 3]
                    if Nn is not None: Nn = Nn @ M[:3, :3].T
                cv = lambda A, s: np.stack([A[:, 0], -A[:, 2], A[:, 1]], 1) * s
                out.append(dict(mesh=me.get("name"), node=nd.get("name"), mat=pr.get("material"), V=cv(V, 1000.0),
                                N=None if Nn is None else cv(Nn, 1.0), UV=UV, T=T))
        for c in nd.get("children", []): walk(c, M)
    for r in js["scenes"][js.get("scene", 0)]["nodes"]:
        walk(r, np.eye(4))
    return out, js


def vertex_normals(V, T):
    fn = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    N = np.zeros_like(V)
    for k in range(3): np.add.at(N, T[:, k], fn)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


def umeyama(A, B):
    """找 s,R,t 使 s R A + t ≈ B"""
    ma, mb = A.mean(0), B.mean(0); a, b = A - ma, B - mb
    U, S, Vt = np.linalg.svd(b.T @ a / len(A))
    D = np.eye(3); D[2, 2] = np.sign(np.linalg.det(U @ Vt))
    R = U @ D @ Vt; s = np.trace(np.diag(S) @ D) / (a ** 2).sum(1).mean()
    return s, R, mb - s * R @ ma


# ---------------------------------------------------------------------------------------------
# 光柵化（三角形 id ＋ 重心座標 ＋ 深度）
# ---------------------------------------------------------------------------------------------
def raster(P2, Z, T, W, H, cull=None):
    """P2：頂點畫面座標（像素中心在 +0.5）；Z：深度（越小越近）；回傳 tri(H,W)、bary(H,W,3)、zb(H,W)"""
    tri = np.full((H, W), -1, np.int32); bary = np.zeros((H, W, 3), np.float32); zb = np.full((H, W), np.inf, np.float32)
    A = P2[T[:, 0]]; B = P2[T[:, 1]]; C = P2[T[:, 2]]
    area = (B[:, 0] - A[:, 0]) * (C[:, 1] - A[:, 1]) - (B[:, 1] - A[:, 1]) * (C[:, 0] - A[:, 0])
    x0 = np.clip(np.floor(np.minimum(np.minimum(A[:, 0], B[:, 0]), C[:, 0]) - 0.5).astype(int), 0, W - 1)
    x1 = np.clip(np.ceil(np.maximum(np.maximum(A[:, 0], B[:, 0]), C[:, 0]) - 0.5).astype(int), 0, W - 1)
    y0 = np.clip(np.floor(np.minimum(np.minimum(A[:, 1], B[:, 1]), C[:, 1]) - 0.5).astype(int), 0, H - 1)
    y1 = np.clip(np.ceil(np.maximum(np.maximum(A[:, 1], B[:, 1]), C[:, 1]) - 0.5).astype(int), 0, H - 1)
    ok = np.abs(area) > 1e-9
    if cull is not None: ok &= cull
    for i in np.flatnonzero(ok):
        xs = np.arange(x0[i], x1[i] + 1) + 0.5; ys = np.arange(y0[i], y1[i] + 1) + 0.5
        if len(xs) == 0 or len(ys) == 0: continue
        X, Y = np.meshgrid(xs, ys)
        a, b_, c = A[i], B[i], C[i]
        w0 = ((b_[0] - X) * (c[1] - Y) - (b_[1] - Y) * (c[0] - X)) / area[i]
        w1 = ((c[0] - X) * (a[1] - Y) - (c[1] - Y) * (a[0] - X)) / area[i]
        w2 = 1 - w0 - w1
        m = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
        if not m.any(): continue
        z = w0 * Z[T[i, 0]] + w1 * Z[T[i, 1]] + w2 * Z[T[i, 2]]
        sl = (slice(y0[i], y1[i] + 1), slice(x0[i], x1[i] + 1))
        zc = zb[sl]; m &= z < zc
        if not m.any(): continue
        zc[m] = z[m]; tri[sl][m] = i
        bb = bary[sl]; bb[m] = np.stack([w0[m], w1[m], w2[m]], -1)
    return tri, bary, zb


def interp(tri, bary, T, attr):
    out = np.zeros(tri.shape + (attr.shape[1],), float)
    m = tri >= 0
    t = T[tri[m]]
    b = bary[m]
    out[m] = (attr[t[:, 0]] * b[:, :1] + attr[t[:, 1]] * b[:, 1:2] + attr[t[:, 2]] * b[:, 2:3])
    return out


# ---------------------------------------------------------------------------------------------
# 相機（透視；英雄座標 → 畫面）
# ---------------------------------------------------------------------------------------------
def look_cam(target, yaw_deg, pitch_deg=0.0, dist=1000.0, f=3200.0, W=1024, H=1024, roll_deg=0.0, shift=(0.0, 0.0)):
    """yaw：相機繞 Z 從正前方往人物左邊（+X 是人物右）轉的角度；正值＝看到人物左臉（q34L）。"""
    a, e = math.radians(yaw_deg), math.radians(pitch_deg)
    d = np.array([-math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)])   # 相機位置方向（從目標往外）
    C = np.asarray(target, float) + d * dist
    fwd = -d
    up0 = np.array([0, 0, 1.0])
    right = np.cross(fwd, up0); right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    if roll_deg:
        r = math.radians(roll_deg); right, up = right * math.cos(r) + up * math.sin(r), -right * math.sin(r) + up * math.cos(r)
    R = np.stack([right, -up, fwd])            # 相機座標：x 右、y 下、z 前
    return dict(R=R, C=C, f=float(f), cx=W / 2 + shift[0], cy=H / 2 + shift[1], W=W, H=H)


def proj(cam, X):
    Xc = (np.atleast_2d(X) - cam["C"]) @ cam["R"].T
    z = Xc[:, 2]
    return np.stack([cam["f"] * Xc[:, 0] / z + cam["cx"], cam["f"] * Xc[:, 1] / z + cam["cy"]], 1), z


def render_ids(cam, V, T):
    P2, z = proj(cam, V)
    return raster(P2, z, T, cam["W"], cam["H"])


def bilinear(img, x, y):
    """img(H,W,C)，x,y 像素座標（像素中心在 +0.5）"""
    H, W = img.shape[:2]
    x = np.clip(x - 0.5, 0, W - 1.001); y = np.clip(y - 0.5, 0, H - 1.001)
    x0 = np.floor(x).astype(int); y0 = np.floor(y).astype(int); fx = (x - x0)[..., None]; fy = (y - y0)[..., None]
    return (img[y0, x0] * (1 - fx) + img[y0, x0 + 1] * fx) * (1 - fy) + (img[y0 + 1, x0] * (1 - fx) + img[y0 + 1, x0 + 1] * fx) * fy


def sample_tex(tex, uv):
    """tex(H,W,C)，uv：glTF 慣例（v 往下，0..1）"""
    H, W = tex.shape[:2]
    return bilinear(tex, uv[..., 0] * W, uv[..., 1] * H)


# ---------------------------------------------------------------------------------------------
# 影像工具
# ---------------------------------------------------------------------------------------------
def gblur(a, s):
    import cv2
    if s <= 0: return a.astype(np.float32)
    k = int(2 * math.ceil(3 * s) + 1)
    return cv2.GaussianBlur(a.astype(np.float32), (k, k), s, borderType=cv2.BORDER_REFLECT)


def masked_blur(a, m, s):
    """只用遮罩內的值模糊（正規化卷積）"""
    m = m.astype(np.float32)
    if a.ndim == 3:
        num = gblur(a * m[..., None], s); den = gblur(m, s)[..., None]
    else:
        num = gblur(a * m, s); den = gblur(m, s)
    return num / np.maximum(den, 1e-6)


def pushpull(a, m, levels=10):
    """把遮罩外的空格用金字塔推拉補滿（UV 空白處／看不到的地方的簡單補洞）"""
    import cv2
    a = a.astype(np.float32); m = m.astype(np.float32)
    if a.ndim == 2: a = a[..., None]
    pyr = [(a * m[..., None], m)]
    for _ in range(levels):
        aa, mm = pyr[-1]
        if min(mm.shape) < 4: break
        a2 = cv2.resize(aa, (mm.shape[1] // 2, mm.shape[0] // 2), interpolation=cv2.INTER_AREA)
        m2 = cv2.resize(mm, (mm.shape[1] // 2, mm.shape[0] // 2), interpolation=cv2.INTER_AREA)
        if a2.ndim == 2: a2 = a2[..., None]
        pyr.append((a2, m2))
    # 正規化
    cur = pyr[-1][0] / np.maximum(pyr[-1][1][..., None], 1e-6)
    for aa, mm in reversed(pyr[:-1]):
        up = cv2.resize(cur, (mm.shape[1], mm.shape[0]), interpolation=cv2.INTER_LINEAR)
        if up.ndim == 2: up = up[..., None]
        own = aa / np.maximum(mm[..., None], 1e-6)
        w = np.clip(mm, 0, 1)[..., None]
        cur = own * w + up * (1 - w)
    return cur if a.shape[2] > 1 else cur[..., 0]


def save_jpg(arr01, path, q=90):
    Image.fromarray((np.clip(arr01, 0, 1) * 255 + 0.5).astype(np.uint8)).save(path, quality=q)


def save_png(arr01, path):
    Image.fromarray((np.clip(arr01, 0, 1) * 255 + 0.5).astype(np.uint8)).save(path)


def load_rgb(path):
    return np.asarray(Image.open(path).convert("RGB")).astype(np.float32) / 255.0


def font(n):
    from PIL import ImageFont
    for f in (r"C:\Windows\Fonts\msjhbd.ttc", r"C:\Windows\Fonts\msjh.ttc"):
        if os.path.exists(f): return ImageFont.truetype(f, n)
    return ImageFont.load_default()
