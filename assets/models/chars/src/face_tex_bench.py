# 臉部顏色貼圖實驗（face_tex）測試台：
#   1. LeePerrySmith 掃描頭（CC-BY 3.0）＋真膚色貼圖 Map-COL ＝ 標準答案。
#   2. 用真貼圖＋固定燈光算 4 張「照片」（正面、左右 3/4、右側面，跟主角照片同一組角度），
#      另一組「彼此不一致」：每張燈光方向／色調／伽瑪不同、五官有小偏移（局部扭曲）、相機只知道大概（模擬 AI 照片＋解相機誤差）。
#   3. 各方法從照片重建貼圖 → 跟真貼圖比：UV 空間 ΔE2000（中位數／P90）、算圖空間 ΔE2000（3 個新視角、不打光）、
#      分區（額、頰、鼻、唇、眼周）、高頻細節（能量比、相關）、接縫可見度。
#   4. 主角：同一個方法用主角 4 張 AI 照片＋手標特徵點解相機，對 01-hero.glb 的臉部網格（M_face）做新貼圖（網格不動），
#      臉部範圍外沿用原本 hero01_face_c（羽化接起來）。
# 每個方法檔 face_tex_<key>.py 只要寫 recon(ctx, obs) 回傳線性 RGB 貼圖，呼叫 main(KEY, recon, ...)。
import os, sys, json, math, time
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_tex_lib as L

RES = 1024
VIEWS = ("front", "q34L", "q34R", "side")
YAW = dict(front=0.0, q34L=35.0, q34R=-35.0, side=-90.0)
PH = 1024             # Lee 照片解析度
FPX = 3000.0          # Lee 照片焦距（px）：1 m 外、臉寬約 480 px（主角照片臉寬約 600 px／1408）
CACHE = os.path.join(L.FT, "_cache")
os.makedirs(CACHE, exist_ok=True)


# =============================================================================================
# 網格＋UV 光柵（每顆頭共用）
# =============================================================================================
class Head:
    def __init__(self, name, V, T, UV, lm, res=RES, tri_ok=None):
        self.name, self.V, self.T, self.UV, self.lm, self.res = name, V, T, UV, lm, res
        self.N = L.vertex_normals(V, T)
        P2 = UV * res
        cull = tri_ok if tri_ok is not None else np.ones(len(T), bool)
        # UV 重疊（主角：嘴巴內側、眼窩跟外面的皮膚共用貼圖格）→ 深度＝−離頭中心距離，外表面的三角形優先
        cen = np.array([0.0, np.median(V[:, 1]), np.median(V[:, 2])])
        self.tri_uv, self.bary_uv, _ = L.raster(P2, -np.linalg.norm(V - cen, axis=1), T, res, res, cull=cull)
        self.cov = self.tri_uv >= 0
        self.P = L.interp(self.tri_uv, self.bary_uv, T, V)
        n = L.interp(self.tri_uv, self.bary_uv, T, self.N)
        self.Nn = n / np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-9)
        self._regions()
        self._islands()

    # ---- 臉部評估範圍＋分區 ----
    def _regions(self):
        lm = self.lm; P = self.P; x, y, z = P[..., 0], P[..., 1], P[..., 2]
        eR = (np.array(lm["eye_in_R"]) + lm["eye_out_R"]) / 2; eL = (np.array(lm["eye_in_L"]) + lm["eye_out_L"]) / 2
        ez = (eR[2] + eL[2]) / 2
        ear = lm["ear"]; ex = abs(ear[0]); ey = ear[1]
        me = np.array(lm["me"]); ala = abs(lm["ala_R"][0]) if "ala_R" in lm else 17
        mx = abs(np.array(lm["mouth_R"])[0]); mz = (lm["mouth_R"][2] + lm["mouth_L"][2]) / 2
        top = ez + lm.get("top_off", 70)
        face = self.cov & (z > me[2] - 2) & (z < top) & (np.abs(x) < ex - 6) & (y > ey + 12)
        if "pupil_R" in lm:        # 主角：眼窩內（眼球後面、眼瞼緣以內）不算臉，沿用原貼圖（照片眼白會投到這裡）
            for S in ("R", "L"):
                pu = lm["pupil_" + S]
                face &= ~((np.abs(x - pu[0]) < 14) & (np.abs(z - pu[2]) < 7.5) & (y < pu[1] - 1.5))
        reg = np.zeros(P.shape[:2], np.int8)          # 0 其他（下巴、下顎、太陽穴）
        dR = np.linalg.norm(P - eR, axis=2); dL = np.linalg.norm(P - eL, axis=2)
        peri = (np.minimum(dR, dL) < 21) & (z > ez - 14)
        lips = (np.abs(x) < mx + 3) & (z > lm["li"][2] - 5) & (z < lm["ls"][2] + 3) & (y > lm["mouth_R"][1] - 12)
        nose = (np.abs(x) < ala + 2) & (z > lm["sn"][2] - 2) & (z < lm["nasion"][2] + 2) & (y > lm["sn"][1] - 22)
        fore = z > ez + 22
        cheek = (np.abs(x) > ala + 4) & (z > mz - 4) & (z < ez - 12)
        for k, m in ((2, cheek), (1, fore), (3, nose), (4, lips), (5, peri)):
            reg[m] = k
        self.face = face; self.reg = np.where(face, reg, -1)
        self.REGN = ["其他", "額頭", "臉頰", "鼻", "唇", "眼周"]
        self.eyes = (eR, eL); self.ez = ez

    def _islands(self):
        """UV 島邊界（相鄰貼圖格 3D 距離跳太多、或鄰格沒覆蓋）"""
        P = self.P; c = self.cov
        tex_mm = np.median(np.linalg.norm(P[1:, :][c[1:] & c[:-1]] - P[:-1, :][c[1:] & c[:-1]], axis=1))
        b = np.zeros_like(c)
        for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
            Q = np.roll(P, (dy, dx), (0, 1)); cc = np.roll(c, (dy, dx), (0, 1))
            b |= c & (~cc | (np.linalg.norm(P - Q, axis=2) > 4 * tex_mm))
        self.iborder = b; self.tex_mm = tex_mm


def lee_prep():
    """_gt/ 準備（一次）：LeePerrySmith.glb、Map-COL.jpg、授權從 DGX face-groundtruth/lee 複製；lee_head.npz、lee_truth.json 是
    face_more_lee.py prep 的輸出（DGX face-more/work/lee_gt）。這裡算 GLB → 那顆頭（英雄座標）的相似變換 lee_xf.npz（ICP，中位距離 0）。"""
    from scipy.spatial import cKDTree
    pr, _ = L.read_glb_prims(os.path.join(L.GT, "LeePerrySmith.glb"))
    P = pr[0]["V"] * np.array([-1, -1, 1])          # Lee 在 glTF 朝 +z（跟主角相反）
    V = np.load(os.path.join(L.GT, "lee_head.npz"))["V"].astype(float)
    s = (V[:, 2].max() - V[:, 2].min()) / (P[:, 2].max() - P[:, 2].min()); Q = (P - P.mean(0)) * s + V.mean(0)
    t = cKDTree(V)
    for _ in range(40):
        dd, ii = t.query(Q); k = dd < np.percentile(dd, 90)
        s_, R, tt = L.umeyama(Q[k], V[ii[k]]); Q = s_ * Q @ R.T + tt
    s_, R, tt = L.umeyama(P, Q)
    np.savez(os.path.join(L.GT, "lee_xf.npz"), s=s_, R=R, t=tt)


def lee_head():
    if not os.path.exists(os.path.join(L.GT, "lee_xf.npz")): lee_prep()
    pr, js = L.read_glb_prims(os.path.join(L.GT, "LeePerrySmith.glb")); p = pr[0]
    X = np.load(os.path.join(L.GT, "lee_xf.npz"))
    V = float(X["s"]) * (p["V"] * np.array([-1, -1, 1])) @ X["R"].T + X["t"]
    UV = p["UV"].copy(); UV[:, 1] = 1 - UV[:, 1]
    tj = json.load(open(os.path.join(L.GT, "lee_truth.json"), encoding="utf-8"))["heads"]["lee"]["points"]
    lm = {k: np.array(v, float) for k, v in tj.items()}
    lm["ear"] = (np.abs(lm["tragus_R"]) + np.abs(lm["tragus_L"])) / 2 * np.array([1, 0, 0]) + np.array([0, (lm["tragus_R"][1] + lm["tragus_L"][1]) / 2, 0])
    h = Head("lee", V, p["T"], UV, lm)
    h.gt = L.s2l(L.load_rgb(os.path.join(L.GT, "Map-COL.jpg")))
    if h.gt.shape[0] != RES:
        import cv2; h.gt = cv2.resize(h.gt, (RES, RES), interpolation=cv2.INTER_AREA)
    # 相機特徵點（Lee 真值點，名字同主角照片標點的對應）
    h.lm3 = {k: lm[k] for k in ("eye_out_R", "eye_in_R", "eye_in_L", "eye_out_L", "mouth_R", "mouth_L", "ala_R", "ala_L",
                                "nasion", "prn", "sn", "ls", "sto", "li", "pg", "me", "tragus_R", "tragus_L", "lip_peak_R", "lip_peak_L")}
    return h


HERO_LM_MAP = {   # 照片標點名 → 主角模型點名（probe_base_lm.json）
    "pupil_R": "pupil_R", "pupil_L": "pupil_L", "eye_out_R": "eye_out_R", "eye_in_R": "eye_in_R", "eye_in_L": "eye_in_L", "eye_out_L": "eye_out_L",
    "nose_tip": "prn", "ala_R": "ala_R", "ala_L": "ala_L", "mouth_R": "mouth_R", "mouth_L": "mouth_L", "mouth_center": "stomion",
    "lower_lip": "li", "chin_bottom": "me", "lid_top_R": "lid_top_R", "lid_bot_R": "lid_bot_R", "lid_top_L": "lid_top_L", "lid_bot_L": "lid_bot_L",
    "nasion": "nasion", "ear_top_R": "ear_top_R", "ear_bot_R": "ear_bot_R", "ear_top_L": "ear_top_L", "ear_bot_L": "ear_bot_L",
    "lip_peak": "ls", "chin_front": "pg"}
HERO_F = 1408 * 85 / 36.0      # 主角照片焦距固定（85 mm 等效）：AI 照片的透視未知，放開會跟距離互相抵消（試過：f 2900～14500 亂跳）


def hero_head():
    pr, js = L.read_glb_prims(os.path.join(L.CHARS, "01-hero.glb"))
    p = [q for q in pr if q["mat"] == 2][0]
    lm0 = json.load(open(os.path.join(L.CHARS, "face_3dgen", "probe_base_lm.json"), encoding="utf-8"))
    lm = {k: np.array(v, float) for k, v in lm0.items()}
    lm["ear"] = np.array([(abs(lm["ear_front_R"][0]) + abs(lm["ear_front_L"][0])) / 2, (lm["ear_front_R"][1] + lm["ear_front_L"][1]) / 2, 0])
    lm["top_off"] = 58
    tri_ok = p["UV"][p["T"]].max(1)[:, 0] <= 1.0001        # 21 個跨 u=1 的三角形（後腦中線）不處理
    h = Head("hero", p["V"], p["T"], p["UV"], lm, tri_ok=tri_ok)
    # 原本貼圖（GLB 內嵌的 hero01_face_c）
    tex_i = js["materials"][2]["pbrMetallicRoughness"]["baseColorTexture"]["index"]
    img_i = js["textures"][tex_i]["source"]
    h.orig_path = os.path.join(CACHE, "hero01_face_c_orig.jpg")
    if not os.path.exists(h.orig_path):
        import struct
        b = open(os.path.join(L.CHARS, "01-hero.glb"), "rb").read()
        ln, _ = struct.unpack_from("<II", b, 12); jl = 20 + ln
        bl, _ = struct.unpack_from("<II", b, jl); bin_ = b[jl + 8: jl + 8 + bl]
        bv = js["bufferViews"][js["images"][img_i]["bufferView"]]
        open(h.orig_path, "wb").write(bin_[bv.get("byteOffset", 0): bv.get("byteOffset", 0) + bv["byteLength"]])
    h.orig2048 = L.load_rgb(h.orig_path)
    import cv2
    h.orig = L.s2l(cv2.resize(h.orig2048, (RES, RES), interpolation=cv2.INTER_AREA))
    return h


# =============================================================================================
# 合成照片（Lee）
# =============================================================================================
def _dirv(az, el):
    a, e = math.radians(az), math.radians(el)
    return np.array([-math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)])


def lee_target(h):
    return (np.array(h.lm["nasion"]) + h.lm["sn"]) / 2 + np.array([0, 0, -5.0])


def shade_render(h, cam, tex_lin, lights, amb, ks=0.035, shin=28.0, ss=2):
    """渲染：albedo ×（環境＋Σ方向光 Lambert）＋白色高光。ss 倍超取樣後縮小。回傳線性 RGB、alpha、陰影項（給除錯）"""
    import cv2
    c2 = dict(cam); c2["f"] *= ss; c2["cx"] *= ss; c2["cy"] *= ss; c2["W"] *= ss; c2["H"] *= ss
    tri, bary, zb = L.render_ids(c2, h.V, h.T)
    m = tri >= 0
    uv = L.interp(tri, bary, h.T, h.UV); P = L.interp(tri, bary, h.T, h.V)
    n = L.interp(tri, bary, h.T, h.N); n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-9)
    alb = L.sample_tex(tex_lin, uv)
    vdir = c2["C"] - P; vdir /= np.maximum(np.linalg.norm(vdir, axis=2, keepdims=True), 1e-9)
    S = np.zeros(P.shape[:2] + (3,)) + np.asarray(amb, float)
    spec = np.zeros(P.shape[:2] + (3,))
    for d, col in lights:
        d = d / np.linalg.norm(d)
        S += np.maximum(0, n @ d)[..., None] * np.asarray(col, float)
        hv = d + vdir; hv /= np.maximum(np.linalg.norm(hv, axis=2, keepdims=True), 1e-9)
        spec += ks * np.maximum(0, (n * hv).sum(2))[..., None] ** shin * np.asarray(col, float) * (n @ d > 0)[..., None]
    img = alb * S + spec
    img[~m] = 0; a = m.astype(np.float32)
    S[~m] = 0
    if ss > 1:
        Wd, Hd = cam["W"], cam["H"]
        img = cv2.resize(img.astype(np.float32), (Wd, Hd), interpolation=cv2.INTER_AREA)
        S = cv2.resize(S.astype(np.float32), (Wd, Hd), interpolation=cv2.INTER_AREA)
        a = cv2.resize(a, (Wd, Hd), interpolation=cv2.INTER_AREA)
    return img, a, S


def _bump_warp(cam, h, rng, amp=(4.0, 10.0)):
    """五官局部偏移：在眼、眉、鼻、嘴放高斯形狀的位移（px），回傳位移場 (H,W,2)＝內容被推動的量"""
    W, H = cam["W"], cam["H"]
    eR, eL = h.eyes
    cen = [eR, eL, eR + np.array([0, 4, 16]), eL + np.array([0, 4, 16]), h.lm["prn"], (np.array(h.lm["mouth_R"]) + h.lm["mouth_L"]) / 2]
    yy, xx = np.mgrid[0:H, 0:W] + 0.5
    D = np.zeros((H, W, 2))
    for c in cen:
        p, _ = L.proj(cam, c); p = p[0]
        ang = rng.uniform(0, 2 * math.pi); mag = rng.uniform(*amp); r = rng.uniform(22, 38)
        g = np.exp(-((xx - p[0]) ** 2 + (yy - p[1]) ** 2) / (2 * r * r))
        D[..., 0] += g * mag * math.cos(ang); D[..., 1] += g * mag * math.sin(ang)
    return D


def apply_warp(img, D):
    """out(q) = img(q − D(q))：內容往 D 方向移"""
    import cv2
    H, W = img.shape[:2]
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    return cv2.remap(img.astype(np.float32), xx - D[..., 0].astype(np.float32), yy - D[..., 1].astype(np.float32),
                     cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def warp_point(D, p):
    q = np.array(p, float)
    for _ in range(6):
        d = L.bilinear(D, q[:, 0:1].ravel(), q[:, 1:2].ravel()); q = p + d
    return q


def lee_photos(h, mode, seed=11):
    """mode：'cons' 一致（同燈光、真相機、沒有偏移）；'inc' 不一致（AI 照片模擬）。
    回傳 dict(photos={v: sRGB 0..1}, cams_true, cams_given, labels={v:{名:[u,v]}}, info)"""
    path = os.path.join(CACHE, "lee_%s.npz" % mode)
    if os.path.exists(path):
        Z = np.load(path, allow_pickle=True); return Z["d"].item()
    rng = np.random.default_rng(seed)
    tg = lee_target(h)
    photos, ct, cg, labels, info = {}, {}, {}, {}, {}
    base_lights = [(_dirv(-35, 30), (0.80, 0.80, 0.80)), (_dirv(50, 5), (0.25, 0.25, 0.25))]
    base_amb = (0.32, 0.32, 0.32)
    expo = None
    for v in VIEWS:
        cam = L.look_cam(tg, YAW[v], 0.0, 1000.0, FPX, PH, PH)
        ct[v] = cam
        if mode == "cons":
            lights, amb = base_lights, base_amb
        else:
            az = rng.uniform(-70, 70); el = rng.uniform(5, 50); kI = rng.uniform(0.6, 1.0)
            warm = rng.uniform(-0.08, 0.08)
            kc = np.array([1 + warm, 1.0, 1 - warm]) * kI
            lights = [(_dirv(az, el), kc), (_dirv(rng.uniform(-80, 80), rng.uniform(-10, 20)), np.full(3, rng.uniform(0.1, 0.35)))]
            amb = np.full(3, rng.uniform(0.2, 0.42))
            info[v] = dict(key_az=round(az, 1), key_el=round(el, 1), key_I=round(kI, 2), warm=round(warm, 3), amb=round(float(amb[0]), 2))
        img, a, S = shade_render(h, cam, h.gt, lights, amb)
        # 曝光：一致組用正面的臉部陰影中位數當基準、四張都一樣；不一致組每張自動曝光
        Sm = S.mean(2)[a > 0.99]
        e = 1.0 / np.median(Sm) if (expo is None or mode == "inc") else expo
        if mode == "cons" and expo is None: expo = e
        img = img * e
        bg = np.full(3, 0.55 ** 2.2)
        img = img * a[..., None] + bg * (1 - a[..., None])
        srgb = L.l2s(img)
        lab3 = {k: L.proj(cam, X)[0][0] for k, X in h.lm3.items()}
        if mode == "inc":
            g = rng.uniform(0.9, 1.1, 3); g /= g.mean(); g *= rng.uniform(0.95, 1.05)
            gam = rng.uniform(0.88, 1.12); sat = rng.uniform(0.85, 1.15)
            s2 = np.clip(srgb * g, 0, 1) ** gam
            m = s2.mean(2, keepdims=True); s2 = np.clip(m + (s2 - m) * sat, 0, 1)
            D = _bump_warp(cam, h, rng)
            srgb = apply_warp(s2, D)
            info[v].update(gain=np.round(g, 3).tolist(), gamma=round(gam, 3), sat=round(sat, 3), warp_max_px=round(float(np.linalg.norm(D, axis=2).max()), 1))
            ks = list(lab3.keys()); P0 = np.array([lab3[k] for k in ks])
            Pq = warp_point(D, P0) + rng.normal(0, 1.5, P0.shape)
            lab3 = {k: Pq[i] for i, k in enumerate(ks)}
            # 給方法用的相機：解相機的誤差（角度 ±2°、焦距 ±2%、平移 ±4 px）
            cam_g = L.look_cam(tg, YAW[v] + rng.uniform(-2, 2), rng.uniform(-2, 2), 1000.0, FPX * rng.uniform(0.98, 1.02), PH, PH,
                               roll_deg=rng.uniform(-1, 1), shift=tuple(rng.uniform(-4, 4, 2)))
        else:
            cam_g = cam
        srgb = np.clip(srgb + rng.normal(0, 1.2 / 255, srgb.shape), 0, 1)
        photos[v] = srgb.astype(np.float32); cg[v] = cam_g; labels[v] = {k: np.asarray(p).tolist() for k, p in lab3.items()}
    d = dict(photos=photos, cams_true=ct, cams_given=cg, labels=labels, info=info)
    np.savez_compressed(path, d=np.array(d, dtype=object))
    return d


# =============================================================================================
# 主角照片＋解相機
# =============================================================================================
HERO_PH = {"front": "01-hero-photo-front.jpg", "q34L": "01-hero-photo-34L.jpg", "q34R": "01-hero-photo-34R.jpg", "side": "01-hero-photo-sideR.jpg"}


def fit_cam(X, x, init, fix_f=None, prior_w=0.0, robust=None):
    """透視相機：最小化特徵點重投影（旋轉向量＋相機位置＋log f）。init 是 look_cam 的 dict"""
    from scipy.optimize import least_squares
    from scipy.spatial.transform import Rotation as Rr
    R0 = init["R"]; C0 = init["C"].copy(); f0 = init["f"]
    def mk(p):
        R = Rr.from_rotvec(p[:3]).as_matrix() @ R0
        c = dict(init); c["R"] = R; c["C"] = C0 + p[3:6]; c["f"] = f0 * math.exp(p[6]) if fix_f is None else fix_f
        return c
    def res(p):
        c = mk(p); q, _ = L.proj(c, X)
        r = (q - x).ravel()
        if prior_w: r = np.concatenate([r, prior_w * p[:3] * 100, prior_w * p[3:6] / 10, prior_w * np.array([p[6] * 50])])
        return r
    kw = dict(loss="soft_l1", f_scale=robust) if robust else {}
    s = least_squares(res, np.zeros(7), x_scale=np.array([0.01, 0.01, 0.01, 5, 5, 5, 0.02]), **kw)
    c = mk(s.x); q, _ = L.proj(c, X)
    return c, np.linalg.norm(q - x, axis=1)


def hero_photos(h):
    path = os.path.join(CACHE, "hero_photos.npz")
    if os.path.exists(path):
        Z = np.load(path, allow_pickle=True); return Z["d"].item()
    J = json.load(open(os.path.join(L.CHARS, "face_loop", "ref_photo_landmarks.json"), encoding="utf-8"))
    photos, cams, labels, rms = {}, {}, {}, {}
    tg = (h.lm["nasion"] + h.lm["sn"]) / 2 + np.array([0, 0, -5.0])
    for v in VIEWS:
        im = L.load_rgb(os.path.join(L.ROOT, "assets", "concept", "characters-v5", "photo", HERO_PH[v]))
        photos[v] = im
        key = "side_raw" if v == "side" else v
        lab = J[key]
        names, X, x = [], [], []
        for k, p in lab.items():
            if not isinstance(p, (list, tuple)) or len(p) < 2: continue
            m = HERO_LM_MAP.get(k, None)
            if v == "side" and m is None and (k + "_R") in HERO_LM_MAP: m = HERO_LM_MAP[k + "_R"]
            if m is None or m not in h.lm: continue
            names.append(k); X.append(h.lm[m]); x.append(p[:2])
        X = np.array(X, float); x = np.array(x, float)
        init = L.look_cam(tg, YAW[v], 0.0, 1000.0, 1408 * 85 / 36.0, 1408, 1408)
        # 先粗對：只解平移縮放（用 f 固定），再全部
        c, r = fit_cam(X, x, init, fix_f=HERO_F, prior_w=0.02, robust=8.0)   # 穩健：耳朵、下巴（模型跟照片差很多）自動降權
        cams[v] = c; labels[v] = dict(zip(names, x.tolist())); rms[v] = float(np.sqrt((r ** 2).mean()))
        print("主角相機", v, "點數", len(names), "重投影 RMS %.1f px、中位 %.1f px" % (rms[v], float(np.median(r))), "f %.0f" % c["f"])
    d = dict(photos=photos, cams_given=cams, labels=labels, rms=rms, lm_names={v: list(labels[v].keys()) for v in VIEWS})
    np.savez_compressed(path, d=np.array(d, dtype=object))
    return d


def hero_lm3(h, v, names):
    out = {}
    for k in names:
        m = HERO_LM_MAP.get(k)
        if v == "side" and m is None: m = HERO_LM_MAP.get(k + "_R")
        out[k] = h.lm[m]
    return out


# =============================================================================================
# 觀測：每個貼圖格在每張照片的顏色、權重
# =============================================================================================
def observe(h, photos, cams, warps=None, valid=None):
    """回傳 dict(col={v:(R,R,3) 線性}, w={v:(R,R)}, cos={v}, vis={v}, xy={v})
    warps[v]：函式 (N,2)→(N,2)，把「模型投影位置」換成「照片上的位置」（特徵點對齊用）。"""
    import cv2
    out = dict(col={}, w={}, cos={}, vis={}, xy={})
    c = h.cov; P = h.P[c]; Nn = h.Nn[c]
    for v in VIEWS:
        cam = cams[v]
        tri, bary, zb = L.render_ids(cam, h.V, h.T)
        zmin = cv2.erode(np.where(np.isfinite(zb), zb, 1e9).astype(np.float32), np.ones((3, 3), np.uint8))
        xy, z = L.proj(cam, P)
        ins = (xy[:, 0] > 1) & (xy[:, 0] < cam["W"] - 2) & (xy[:, 1] > 1) & (xy[:, 1] < cam["H"] - 2)
        xi = np.clip(xy[:, 0].astype(int), 0, cam["W"] - 1); yi = np.clip(xy[:, 1].astype(int), 0, cam["H"] - 1)
        vis = ins & (z <= zmin[yi, xi] + 2.0)
        vd = cam["C"] - P; vd /= np.linalg.norm(vd, axis=1, keepdims=True)
        cs = (Nn * vd).sum(1)
        vis &= cs > 0.08
        if warps is not None and warps.get(v) is not None:
            xy = warps[v](xy)
        col = L.s2l(L.bilinear(photos[v], xy[:, 0], xy[:, 1]))
        if valid is not None and valid.get(v) is not None:
            ok = L.bilinear(valid[v][..., None].astype(np.float32), xy[:, 0], xy[:, 1])[:, 0] > 0.5
            vis &= ok
        w = np.where(vis, np.clip(cs, 0, 1) ** 3, 0.0)
        def grid(a, fill=0.0):
            g = np.full(c.shape + a.shape[1:], fill, np.float32); g[c] = a; return g
        out["col"][v] = grid(col); out["w"][v] = grid(w); out["cos"][v] = grid(cs); out["vis"][v] = grid(vis.astype(np.float32)) > 0.5
        out["xy"][v] = grid(xy)
    return out


def blend(obs, power=1.0, views=VIEWS):
    num = 0; den = 0
    for v in views:
        w = obs["w"][v] ** power
        num = num + obs["col"][v] * w[..., None]; den = den + w
    return num / np.maximum(den, 1e-9)[..., None], den


def seen(obs):
    return np.any([obs["vis"][v] for v in VIEWS], axis=0)


def best_view(obs):
    W = np.stack([obs["w"][v] for v in VIEWS], 0)
    return np.argmax(W, 0), W.max(0)


def fill_holes(h, tex, known, mode="pushpull"):
    """UV 空間補洞（簡單推拉）。tex 線性 RGB；known 遮罩"""
    out = L.pushpull(tex, known)
    return np.where(known[..., None], tex, out)


# =============================================================================================
# 指標
# =============================================================================================
def metrics(h, tex, obs_ref=None):
    """tex：線性 RGB (R,R,3)。回傳 dict。"""
    gt = h.gt
    A = L.lin2lab(np.clip(tex, 0, 1)); B = L.lin2lab(np.clip(gt, 0, 1))
    dE = L.de2000(A, B)
    f = h.face
    m = {}
    m["uv_med"] = float(np.median(dE[f])); m["uv_p90"] = float(np.percentile(dE[f], 90))
    if obs_ref is not None:
        s = seen(obs_ref) & f
        m["uv_med_seen"] = float(np.median(dE[s])); m["uv_med_unseen"] = float(np.median(dE[f & ~s])) if (f & ~s).any() else None
        m["coverage"] = float(s.sum() / f.sum())
    m["region"] = {}
    for k, nm in enumerate(h.REGN):
        r = h.reg == k
        if r.sum() > 50: m["region"][nm] = round(float(np.median(dE[r])), 2)
    # 高頻：L* 的 DoG（σ 0.8 vs 3 貼圖格）
    def band(Lc):
        return L.gblur(Lc, 0.8) - L.gblur(Lc, 3.0)
    fi = f & ~L_dil(h.iborder, 4)
    br, bt = band(A[..., 0])[fi], band(B[..., 0])[fi]
    m["hf_ratio"] = float(br.std() / bt.std()); m["hf_corr"] = float(np.corrcoef(br, bt)[0, 1])
    # 中頻（σ 3 vs 12：雀斑、痣、毛孔群）
    def band2(Lc):
        return L.gblur(Lc, 3.0) - L.gblur(Lc, 12.0)
    b2r, b2t = band2(A[..., 0])[fi], band2(B[..., 0])[fi]
    m["mf_corr"] = float(np.corrcoef(b2r, b2t)[0, 1])
    # 接縫：用「一致組」的最佳視角分界（跟方法無關）當接縫帶；誤差場的梯度在帶內 vs 帶外
    if obs_ref is not None:
        E = A - B
        gx = np.linalg.norm(E[:, 1:] - E[:, :-1], axis=2); gy = np.linalg.norm(E[1:, :] - E[:-1, :], axis=2)
        G = np.zeros(E.shape[:2]); G[:, :-1] += gx; G[:-1, :] += gy
        band_ = seam_band(h, obs_ref)
        ok = f & ~L_dil(h.iborder, 2)
        m["seam_in"] = float(G[band_ & ok].mean()); m["seam_out"] = float(G[~band_ & ok].mean())
        m["seam_ratio"] = m["seam_in"] / m["seam_out"]
    return m, dE


def L_dil(m, r):
    import cv2
    return cv2.dilate(m.astype(np.uint8), np.ones((2 * r + 1, 2 * r + 1), np.uint8)) > 0


def seam_band(h, obs):
    bv, wm = best_view(obs)
    bv = np.where(wm > 0, bv, -1)
    edge = np.zeros_like(h.cov)
    for dy, dx in ((0, 1), (1, 0)):
        q = np.roll(bv, (dy, dx), (0, 1)); qc = np.roll(h.cov, (dy, dx), (0, 1))
        edge |= h.cov & qc & (q != bv)
    edge &= ~L_dil(h.iborder, 1)
    return L_dil(edge, 3) & h.cov


def render_metric(h, tex, views=((0, 0), (50, 0), (-25, -25))):
    """算圖空間：不打光（純顏色）三個新視角，臉部像素 ΔE2000"""
    tg = lee_target(h) if h.name == "lee" else (h.lm["nasion"] + h.lm["sn"]) / 2
    allE = []
    for yaw, pit in views:
        cam = L.look_cam(tg, yaw, pit, 1000.0, 2400, 640, 640)
        k = ("rm", yaw, pit)
        if k not in h.__dict__.setdefault("_rcache", {}):
            tri, bary, zb = L.render_ids(cam, h.V, h.T)
            uv = L.interp(tri, bary, h.T, h.UV)
            P = L.interp(tri, bary, h.T, h.V)
            # 臉部像素：這個像素的 uv 落在臉部遮罩
            ui = np.clip((uv[..., 0] * RES).astype(int), 0, RES - 1); vi = np.clip((uv[..., 1] * RES).astype(int), 0, RES - 1)
            fm = (tri >= 0) & h.face[vi, ui]
            h._rcache[k] = (uv, fm)
        uv, fm = h._rcache[k]
        a = L.sample_tex(np.clip(tex, 0, 1), uv[fm]); b = L.sample_tex(h.gt, uv[fm])
        allE.append(L.de2000(L.lin2lab(a), L.lin2lab(b)))
    e = np.concatenate(allE)
    return dict(r_med=float(np.median(e)), r_p90=float(np.percentile(e, 90)))


# =============================================================================================
# 主角：合成貼圖、拼三視圖、照片重投影
# =============================================================================================
def hero_mask_weight(h, feather=10.0):
    m = h.face.astype(np.float32)
    w = L.gblur(m, feather) * m      # 邊緣往內羽化
    w = np.clip(w * 1.6, 0, 1)
    return w


def hero_compose(h, tex_lin):
    """臉部範圍用重建、外面沿用原本 hero01_face_c（2048）"""
    import cv2
    w = hero_mask_weight(h)
    up = cv2.resize(L.l2s(np.clip(tex_lin, 0, 1)).astype(np.float32), (2048, 2048), interpolation=cv2.INTER_CUBIC)
    w2 = cv2.resize(w, (2048, 2048), interpolation=cv2.INTER_LINEAR)[..., None]
    return np.clip(up * w2 + h.orig2048 * (1 - w2), 0, 1)


def hero_reproj(h, tex2048, ph):
    """主角正面照片 vs 用新貼圖投回正面（不打光）的 ΔE2000（臉部像素）——只是參考（照片有燈光）"""
    import cv2
    cam = ph["cams_given"]["front"]
    k = "front_rp"
    if k not in h.__dict__.setdefault("_rcache", {}):
        c2 = dict(cam); s = 0.5
        for q in ("f", "cx", "cy"): c2[q] = cam[q] * s
        c2["W"] = int(cam["W"] * s); c2["H"] = int(cam["H"] * s)
        tri, bary, zb = L.render_ids(c2, h.V, h.T)
        uv = L.interp(tri, bary, h.T, h.UV)
        ui = np.clip((uv[..., 0] * RES).astype(int), 0, RES - 1); vi = np.clip((uv[..., 1] * RES).astype(int), 0, RES - 1)
        fm = (tri >= 0) & h.face[vi, ui] & (uv[..., 0] <= 1)
        phs = cv2.resize(ph["photos"]["front"], (c2["W"], c2["H"]), interpolation=cv2.INTER_AREA)
        h._rcache[k] = (uv, fm, phs)
    uv, fm, phs = h._rcache[k]
    a = L.sample_tex(tex2048, uv[fm]); b = phs[fm]
    e = L.de2000(L.lin2lab(L.s2l(a)), L.lin2lab(L.s2l(b)))
    return float(np.median(e))


# =============================================================================================
# 主流程
# =============================================================================================
_CTX = {}


def ctx_lee():
    if "lee" not in _CTX:
        h = lee_head()
        d = {}
        for mode in ("cons", "inc"):
            d[mode] = lee_photos(h, mode)
        obs_ref = observe(h, d["cons"]["photos"], d["cons"]["cams_true"])
        _CTX["lee"] = (h, d, obs_ref)
    return _CTX["lee"]


def ctx_hero():
    if "hero" not in _CTX:
        h = hero_head(); ph = hero_photos(h)
        _CTX["hero"] = (h, ph)
    return _CTX["hero"]


class Ctx:
    """傳給 recon 的情境：head、照片、相機、特徵點、模式"""
    def __init__(self, h, photos, cams, labels, mode, lm3=None):
        self.h, self.photos, self.cams, self.labels, self.mode, self.lm3 = h, photos, cams, labels, mode, lm3
        self.figs = {}          # 方法可以放中間圖（線性 RGB 貼圖或任意 0..1 影像）給過程圖用

    def lm3_for(self, v):
        if self.h.name == "lee":
            return {k: self.h.lm3[k] for k in self.labels[v]}
        return hero_lm3(self.h, v, self.labels[v].keys())


def finalize(h, tex, known=None):
    if known is None: known = h.cov
    t = fill_holes(h, np.clip(tex, 0, 1), known & h.cov)
    return np.clip(t, 0, 1)


def run_key(key, recon, out_dir=None, hero=True, lee=True, note=None):
    out_dir = out_dir or os.path.join(L.FT, key)
    os.makedirs(out_dir, exist_ok=True)
    res = dict(key=key, time={})
    figs = {}
    if lee:
        h, d, obs_ref = ctx_lee()
        res["lee"] = {}
        for mode in ("cons", "inc"):
            D = d[mode]
            cx = Ctx(h, D["photos"], D["cams_given"], D["labels"], mode)
            t0 = time.time()
            obs = observe(h, D["photos"], D["cams_given"])
            tex = recon(cx, obs)
            tex = finalize(h, tex)
            dt = time.time() - t0
            m, dE = metrics(h, tex, obs_ref)
            m.update(render_metric(h, tex)); m["sec"] = round(dt, 1)
            m["extra"] = {k[1:]: v for k, v in cx.figs.items() if k.startswith("_")}
            res["lee"][mode] = m
            L.save_jpg(L.l2s(tex), os.path.join(out_dir, "lee_%s_tex.jpg" % mode), 92)
            figs["lee_" + mode] = (tex, dE, cx.figs)
            print("[%s] Lee %s：UV ΔE 中位 %.2f P90 %.2f｜算圖 %.2f/%.2f｜高頻 能量比 %.2f 相關 %.2f｜接縫比 %.2f｜%.1f s" % (
                key, mode, m["uv_med"], m["uv_p90"], m["r_med"], m["r_p90"], m["hf_ratio"], m["hf_corr"], m["seam_ratio"], dt), flush=True)
    if hero:
        h, ph = ctx_hero()
        cx = Ctx(h, ph["photos"], ph["cams_given"], ph["labels"], "hero")
        t0 = time.time()
        valid = hero_valid(ph)
        obs = observe(h, ph["photos"], ph["cams_given"], valid=valid)
        tex = recon(cx, obs)
        tex = finalize(h, tex)
        t2048 = hero_compose(h, tex)
        L.save_jpg(t2048, os.path.join(out_dir, "hero01_face_c_%s.jpg" % key), 92)
        rp = hero_reproj(h, t2048, ph)
        # 接縫（沒有標準答案）：新貼圖本身的梯度在視角分界帶 vs 其他
        A = L.lin2lab(np.clip(tex, 0, 1))
        gx = np.linalg.norm(A[:, 1:] - A[:, :-1], axis=2); gy = np.linalg.norm(A[1:, :] - A[:-1, :], axis=2)
        G = np.zeros(A.shape[:2]); G[:, :-1] += gx; G[:-1, :] += gy
        sb = seam_band(h, obs); ok = h.face & ~L_dil(h.iborder, 2)
        res["hero"] = dict(reproj_front_dE=round(rp, 2), seam_ratio=round(float(G[sb & ok].mean() / G[~sb & ok].mean()), 3),
                           skin_srgb=np.round(np.median(L.l2s(tex[h.reg == 2]), 0) * 255).astype(int).tolist(), sec=round(time.time() - t0, 1))
        res["hero"]["extra"] = {k[1:]: v for k, v in cx.figs.items() if k.startswith("_")}
        figs["hero"] = (tex, None, cx.figs)
        print("[%s] 主角：正面照片重投影 ΔE %.2f｜接縫比 %.2f｜臉頰中位色 %s" % (key, rp, res["hero"]["seam_ratio"], res["hero"]["skin_srgb"]), flush=True)
    json.dump(res, open(os.path.join(out_dir, "metrics.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1,
              default=lambda x: x.tolist() if hasattr(x, "tolist") else float(x))
    np.savez_compressed(os.path.join(CACHE, "figs_%s.npz" % key), d=np.array({k: (v[0].astype(np.float16), None if v[1] is None else v[1].astype(np.float16),
                                                                               {a: np.asarray(b).astype(np.float16) for a, b in v[2].items() if not a.startswith("_")}) for k, v in figs.items()}, dtype=object))
    return res


def hero_valid(ph):
    """主角照片：去掉頭髮（很暗、低彩度）、眼白（很亮、低彩度）的像素，不拿來投影"""
    out = {}
    for v in VIEWS:
        lab = L.lin2lab(L.s2l(ph["photos"][v]))
        ch = np.hypot(lab[..., 1], lab[..., 2])
        hair = (lab[..., 0] < 24) & (ch < 14)
        sclera = (lab[..., 0] > 72) & (ch < 11)          # 眼白：模型眼瞼跟照片對不準時會被投到眼瞼／眉頭
        out[v] = ~L_dil(hair, 3) & ~L_dil(sclera, 2)
    return out


def main(key, recon, **kw):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-hero", action="store_true"); ap.add_argument("--no-lee", action="store_true")
    a = ap.parse_args()
    run_key(key, recon, hero=not a.no_hero, lee=not a.no_lee, **kw)


# =============================================================================================
# 預覽算圖（軟體光柵，給過程圖用；正式主角三視角用 Blender face_skin_render 的燈光鏡頭）
# =============================================================================================
def preview(h, tex_lin, views=((0, 0), (35, 0), (-90, 0)), size=420, lit=True, f=None):
    tg = lee_target(h) if h.name == "lee" else (h.lm["nasion"] + h.lm["sn"]) / 2 + np.array([0, 0, -5.0])
    f = f or size * 4.2
    tiles = []
    for yaw, pit in views:
        cam = L.look_cam(tg, yaw, pit, 1000.0, f, size, size)
        if lit:
            img, a, S = shade_render(h, cam, np.clip(tex_lin, 0, 1), [(_dirv(-30, 25), (0.75,) * 3), (_dirv(45, 0), (0.25,) * 3)], (0.35,) * 3, ks=0.0)
        else:
            tri, bary, zb = L.render_ids(cam, h.V, h.T); a = (tri >= 0).astype(float)
            img = L.sample_tex(np.clip(tex_lin, 0, 1), L.interp(tri, bary, h.T, h.UV)) * a[..., None]
        bg = np.full(3, (186 / 255) ** 2.2)
        tiles.append(L.l2s(img * a[..., None] + bg * (1 - a[..., None])))
    return np.concatenate(tiles, 1)
