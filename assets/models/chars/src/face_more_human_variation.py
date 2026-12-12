# 方法 human-variation「人與人差異軸調整法」（2026-12-12，Claude）
#   使用者原話：「先去研究人類所謂的人跟人之間的差異差在哪裡然後整理出來人和人之間的差距在哪裡？並且按照那些差距去調整就好」
#   想法：人跟人的臉差在少數幾條「差異軸」（人體測量學 Farkas 的臉寬、臉高、眼距、鼻寬、鼻突出、下巴突出…，見
#         face_more/human-variation/DIFFERENCES.md）。從平均頭（ICT-FaceKit 中性臉）出發，只量主角在這些軸上跟平均差多少，
#         再「只沿這些軸」去變形；其他方向一律維持平均臉，不做自由變形。
#   每軸 = 一個變形控制：ICT 100 個身分係數 w ~ N(0,1) 是一個「人群」；軸 a 的量測 m_a(w) ≈ m_a0 + J_a·w（在 ICT 人群裡是線性的）。
#         控制方向 = 「這條軸變大 1 個標準差時，平均來說整張臉怎麼跟著變」（高斯條件期望 E[w | m]，不用學習模型、只是線性代數）。
#         多軸一起：w = J^T (J J^T + λ·Σ量測)^-1 · Δm  —— w 只落在 J 的列空間（＝這些軸張出來的子空間），其餘方向 0。
#   量法（照片上，跟點深度工具同一組相機、同一組標點）：
#     點軸：具名點在 4 張照片的標點（弱透視相機）→ 帶先驗的三角測量（先驗＝目前模型點，σ 6 mm），軸值＝點座標的線性組合；
#           中線點（g、ls、li、sl、pg…）的前後深度用側面剪影在該列的最前點。
#     剪影軸：臉寬類（下顎寬、下巴寬、顴部輪廓）＝在指定高度的剪影最外點，跟模型投影最外點比。
#   驗證：ICT 標準答案頭 t01～t08（調）、v01～v04（驗）四張算圖＋7.6 px 標點雜訊（同 face_more_gt）。
# 用法（DGX face-more 容器）：
#   python -X utf8 /fm/src/face_more_human_variation.py gt [--set tune|test|all] [--lam 1] [--tag _x]
#   python -X utf8 /fm/src/face_more_human_variation.py hero
import os, sys, time, json, math, zlib
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M
import face_pointdepth as F
import face_pointdepth_gt as G
import face_more_ict3dmm as I

OUT = os.path.join(M.FM, "out", "human-variation")

# ---------------------------------------------------------------------------------------------
# 具名點 → ICT 頂點（iBUG 68 點編號，R＝角色右＝iBUG 0～8／17～21／36～41 那側）
# ---------------------------------------------------------------------------------------------
LMV = dict(eye_out_R=[36], eye_in_R=[39], eye_in_L=[42], eye_out_L=[45], mouth_R=[48], mouth_L=[54],
           lip_peak_R=[50], lip_peak_L=[52], ala_R=[31], ala_L=[35], tragus_R=[0], tragus_L=[16],
           sn=[33], nasion=[27], prn=[30], me=[8], sto=[62, 66], ls=[51], li=[57],
           brow_head_R=[21], brow_tail_R=[17], brow_peak_R=[19], brow_head_L=[22], brow_tail_L=[26], brow_peak_L=[24],
           lid_top_R=[37, 38], lid_bot_R=[40, 41], lid_top_L=[43, 44], lid_bot_L=[46, 47])
EARV = dict(ear_bot_R=7447, ear_bot_L=6720)
PROF = ("g", "sl", "pg")            # 側面外形上的極值點（每次依目前網格重找頂點）
EXTRA_GT = ["me", "brow_head_R", "brow_tail_R", "brow_head_L", "brow_tail_L", "lid_top_R", "lid_bot_R", "lid_top_L", "lid_bot_L"]
SIG_PRIOR = 6.0                    # 三角測量先驗（mm），跟點深度工具一樣
SIG_SIL = 0.8                      # 剪影項 σ（mm）
ZCLIP = 3.0                        # 每軸目標最多離平均 ±3 個標準差
SIL_GATE_WIDE = 12.0               # 平均頭這列外緣就是臉時，照片可差到這麼多（額頭、顴部人跟人差很大）
SIL_GATE = 2.5                     # 剪影列：照片外緣跟模型臉輪廓差超過這個（mm）就當成不是臉、不用

X_, Y_, Z_ = 0, 1, 2
# 差異軸：(代號, 中文, [(係數, 項)], 單位說明)；項 ("p", 點名, 座標軸) 或 ("s", 照片, 邊, 錨點, dz0, dz1)
#   邊：front 用 "R"/"L"（畫面右／左邊緣）；3/4 用 "nose"（鼻子那側＝遠側臉頰輪廓）
AXES = [
    ("A01", "臉寬（顴部輪廓，3/4 照）", [(1, ("s", "q34L", "nose", "eye_out", -5, -20)), (1, ("s", "q34R", "nose", "eye_out", -5, -20))]),
    ("A02", "下顎寬（正面剪影，口角高）", [(1, ("s", "front", "R", "mouth", 5, -12)), (1, ("s", "front", "L", "mouth", 5, -12))]),
    ("A03", "形態臉高 n–gn", [(1, ("p", "nasion", Z_)), (-1, ("p", "me", Z_))]),
    ("A04", "上臉高 n–sto", [(1, ("p", "nasion", Z_)), (-1, ("p", "sto", Z_))]),
    ("A05", "鼻高 n–sn", [(1, ("p", "nasion", Z_)), (-1, ("p", "sn", Z_))]),
    ("A06", "下臉高 sn–gn", [(1, ("p", "sn", Z_)), (-1, ("p", "me", Z_))]),
    ("A07", "內眥間距 en–en", [(1, ("p", "eye_in_R", X_)), (-1, ("p", "eye_in_L", X_))]),
    ("A08", "外眥寬 ex–ex", [(1, ("p", "eye_out_R", X_)), (-1, ("p", "eye_out_L", X_))]),
    ("A09", "眼裂高（上下眼瞼）", [(.5, ("p", "lid_top_R", Z_)), (-.5, ("p", "lid_bot_R", Z_)), (.5, ("p", "lid_top_L", Z_)), (-.5, ("p", "lid_bot_L", Z_))]),
    ("A10", "鼻寬 al–al（鼻翼基部）", [(1, ("p", "ala_R", X_)), (-1, ("p", "ala_L", X_))]),
    ("A11", "鼻尖突出 sn→prn", [(1, ("p", "prn", Y_)), (-1, ("p", "sn", Y_))]),
    ("A12", "鼻根高度 n 比內眼角前", [(1, ("p", "nasion", Y_)), (-.5, ("p", "eye_in_R", Y_)), (-.5, ("p", "eye_in_L", Y_))]),
    ("A13", "口寬 ch–ch", [(1, ("p", "mouth_R", X_)), (-1, ("p", "mouth_L", X_))]),
    ("A14", "人中／上唇高 sn–sto", [(1, ("p", "sn", Z_)), (-1, ("p", "sto", Z_))]),
    ("A15", "唇紅厚 ls–li", [(1, ("p", "ls", Z_)), (-1, ("p", "li", Z_))]),
    ("A16", "下巴高 sto–gn", [(1, ("p", "sto", Z_)), (-1, ("p", "me", Z_))]),
    ("A17", "下巴突出 pg 相對 sn", [(1, ("p", "pg", Y_)), (-1, ("p", "sn", Y_))]),
    ("A18", "眉骨突出 g 比 n 前", [(1, ("p", "g", Y_)), (-1, ("p", "nasion", Y_))]),
    ("A19", "額頭斜度（g 上 25 mm 比 g 後退）", [(1, ("p", "g", Y_)), (-1, ("s", "side", "nose", "g", 22, 28))]),
    ("A20", "頰前突（3/4 輪廓，鼻翼高）", [(1, ("s", "q34L", "nose", "ala", 6, -6)), (1, ("s", "q34R", "nose", "ala", 6, -6))]),
    ("A21", "眉眼距（眉頭眉尾到眼角）", [(.25, ("p", "brow_head_R", Z_)), (.25, ("p", "brow_tail_R", Z_)), (.25, ("p", "brow_head_L", Z_)), (.25, ("p", "brow_tail_L", Z_)),
                                     (-.25, ("p", "eye_in_R", Z_)), (-.25, ("p", "eye_out_R", Z_)), (-.25, ("p", "eye_in_L", Z_)), (-.25, ("p", "eye_out_L", Z_))]),
    ("A22", "耳垂高度（耳垂在鼻下點上方多少）", [(.5, ("p", "ear_bot_R", Z_)), (.5, ("p", "ear_bot_L", Z_)), (-1, ("p", "sn", Z_))]),
    ("A23", "臉深 t→sn（耳屏到鼻下點）", [(1, ("p", "sn", Y_)), (-1, ("p", "tragus_R", Y_))]),
    ("A24", "下巴寬（正面剪影，me 上 15～30 mm）", [(1, ("s", "front", "R", "me", 15, 30)), (1, ("s", "front", "L", "me", 15, 30))]),
    ("A25", "上唇前突 ls 比 sn 前", [(1, ("p", "ls", Y_)), (-1, ("p", "sn", Y_))]),
]
AX_IDS = [a[0] for a in AXES]
# 調整時用的軸：A24 下巴寬在 ICT 頭上被脖子剪影污染（調整組：拿掉它整體較好）→ 只量、只報 z，不拿來變形。
# A22 耳垂高在標準答案上幫助不大（拿掉時固定點 P90 3.58 vs 3.79），但主角不用它的話，別的軸的連帶效果會把耳朵往上推 14 mm
# （跟照片量到的方向相反）→ 保留。
USE_DEFAULT = [a for a in AX_IDS if a not in ("A24",)]


# ---------------------------------------------------------------------------------------------
# 網格上的具名點
# ---------------------------------------------------------------------------------------------
class Mesh:
    def __init__(self, X, lm, skin_v, mid_v, face_v=None):
        self.X, self.lm, self.skin_v, self.mid_v = X, lm, skin_v, mid_v
        self._vid = {}
        if face_v is not None:
            # 輪廓用的頂點：臉部、在耳屏前面（不含耳朵、脖子、後腦）→ 剪影軸量的是「臉的輪廓」
            yt = X[lm[[0, 16]], 1].mean()
            self.cont_v = skin_v[X[skin_v, 1] > yt - 8]
        else:
            self.cont_v = skin_v
        E = basis()[0]["E"]
        ok = np.zeros(len(X), bool); ok[self.cont_v] = True
        self.E_all = E; self.E_cont = E[ok[E[:, 0]] & ok[E[:, 1]]]

    def vid(self, n):
        if n in self._vid: return self._vid[n]
        X, lm = self.X, self.lm
        if n in LMV: v = [int(lm[i]) for i in LMV[n]]
        elif n in EARV: v = [EARV[n]]
        elif n in ("eye_out", "mouth", "ala"):          # 錨點（兩側平均）
            v = self.vid(n + "_R") + self.vid(n + "_L")
        elif n in PROF:
            mv = self.mid_v; Xm = X[mv]
            if n == "g":
                zt = X[lm[[36, 39, 42, 45]]][:, 2].mean() + 15
                band = np.abs(Xm[:, 2] - zt) < 2.5
                v = [int(mv[band][np.argmax(Xm[band, 1])])]
            elif n == "sl":
                z0 = X[lm[57], 2]; band = (Xm[:, 2] < z0 - 2) & (Xm[:, 2] > z0 - 20)
                v = [int(mv[band][np.argmin(Xm[band, 1])])]
            else:  # pg
                zs = X[self.vid("sl")[0], 2]; zm = X[lm[8], 2]; band = (Xm[:, 2] < zs - 1) & (Xm[:, 2] > zm + 2)
                v = [int(mv[band][np.argmax(Xm[band, 1])])]
        else:
            raise KeyError(n)
        self._vid[n] = v
        return v

    def pt(self, n):
        return self.X[self.vid(n)].mean(0)


def basis():
    Bd = I.basis()
    T, TP = Bd["T"], Bd["TP"]
    skin_v = np.unique(T[(TP == "face") | (TP == "head")])
    face_v = np.unique(T[TP == "face"])
    if "E" not in Bd:
        St = T[(TP == "face") | (TP == "head")]
        E = np.sort(np.vstack([St[:, [0, 1]], St[:, [1, 2]], St[:, [2, 0]]]), 1)
        Bd["E"] = np.unique(E, axis=0)
    return Bd, skin_v, face_v


def contour(mesh, cam, rows, sgn, cont=True):
    """每列：網格（三角形邊跟這列的交點）最外點。回傳 list of (row, u, i, j, a)（點＝(1−a)X_i＋aX_j）；沒交點的列略過"""
    E = mesh.E_cont if cont else mesh.E_all
    uv = M.project(cam, mesh.X)
    v0, v1 = uv[E[:, 0], 1], uv[E[:, 1], 1]
    out = []
    for r in rows:
        sel = (np.minimum(v0, v1) <= r) & (np.maximum(v0, v1) >= r) & (np.abs(v1 - v0) > 1e-9)
        if not sel.any(): continue
        e = E[sel]; a = (r - v0[sel]) / (v1[sel] - v0[sel])
        u = (1 - a) * uv[e[:, 0], 0] + a * uv[e[:, 1], 0]
        k = np.argmax(sgn * u)
        out.append((r, float(u[k]), int(e[k, 0]), int(e[k, 1]), float(a[k])))
    return out


def make_mesh(Bd, w, s, R, t, skin_v, face_v):
    V = Bd["N"] + np.tensordot(w, Bd["B"], 1)
    X = s * V @ R.T + t
    xm = X[Bd["lm"][[27, 30, 33, 51, 57, 8]], 0].mean()
    mid_v = face_v[np.abs(X[face_v, 0] - xm) < 3.0]
    return Mesh(X, Bd["lm"], skin_v, mid_v, face_v)


# ---------------------------------------------------------------------------------------------
# 照片量測
# ---------------------------------------------------------------------------------------------
def cam_lin(c):
    A = c["s"] * c["R"][:2]
    b = M.project(c, np.zeros(3))[0]
    return A, b


def side_sil_u(ext, v):
    L_, R_ = ext
    return float(np.interp(v, np.arange(len(R_)), R_)) if np.isfinite(R_[int(np.clip(round(v), 0, len(R_) - 1))]) else np.nan


def triangulate(lab, cams, ext, mesh, prior=None):
    """每個具名點：4 張照片的標點（＋側面中線的剪影深度）＋模型先驗 → 3D 位置與共變異"""
    res = {}
    for n, p in lab["points"].items():
        try:
            Xm = (prior or mesh).pt(n)          # 先驗＝平均頭（目前姿勢）上的同名點，不是目前的解（免得自己拉自己）
        except KeyError:
            continue
        Hh = np.eye(3) / SIG_PRIOR ** 2; g = Xm / SIG_PRIOR ** 2; nobs = 0
        for v, o in p["obs"].items():
            if o is None: continue
            c = cams[v]; A, b = cam_lin(c)
            u0, v0, su, sv = o
            if v == "side" and su >= 1e3 and ext.get("side") is not None:      # 中線點：前後深度用側面剪影
                us = side_sil_u(ext["side"], v0)
                if np.isfinite(us): u0, su = us, 3.0
            for ax, (ob, sg) in enumerate(((u0, su), (v0, sv))):
                if sg >= 1e3: continue
                a = A[ax]; Hh += np.outer(a, a) / sg ** 2; g += a * (ob - b[ax]) / sg ** 2; nobs += 1
        P = np.linalg.inv(Hh)
        res[n] = (P @ g, P, nobs)
    return res


def sil_term(mesh, cam, ext_v, edge, anchor, dz0, dz1, Bd, s, R):
    """剪影項：在錨點高度 +dz0～dz1（mm）那幾列，照片最外點 vs 網格（臉的輪廓）最外點（沿相機水平軸，向外為正，mm）。
    回傳 (照片值, 模型值, J（K）, 列數)；可用列 < 3 回 None"""
    a0 = mesh.pt(anchor)
    va = M.project(cam, a0 + [0, 0, dz0])[0][1]; vb = M.project(cam, a0 + [0, 0, dz1])[0][1]
    rows = np.arange(math.ceil(min(va, vb)), math.floor(max(va, vb)) + 1, 2)
    sgn = side_sign(mesh, cam, edge)
    L_, R_ = ext_v
    arr = R_ if sgn > 0 else L_
    t0 = cam["t"][0]; sc = cam["s"]
    face = {r: (u, i, j, a) for r, u, i, j, a in contour(mesh, cam, rows, sgn, True)}
    full = {r: u for r, u, *_ in contour(mesh, cam, rows, sgn, False)}
    ph, mo, J = [], [], []
    g = sc * cam["R"][0]
    for r in rows:
        if r not in face or not (0 <= r < len(arr)) or not np.isfinite(arr[r]): continue
        ui = arr[r]
        if ui <= 1 or ui >= len(arr) - 1: continue
        u, i, j, a = face[r]
        p_, m_ = sgn * (ui - t0) / sc, sgn * (u - t0) / sc
        m_all = sgn * (full.get(r, u) - t0) / sc
        # 平均頭在這列的外緣是脖子／耳朵（比臉輪廓還外面）→ 照片要很接近臉輪廓才收（瘦脖子的人才看得到下顎）
        gate = SIL_GATE if m_all > m_ + 1.0 else SIL_GATE_WIDE
        if abs(p_ - m_) > gate: continue
        ph.append(p_); mo.append(m_)
        Bij = (1 - a) * Bd["B"][:, i] + a * Bd["B"][:, j]
        J.append(sgn * (s * (Bij @ R.T)) @ g / sc)
    if len(ph) < 3: return None
    return float(np.mean(ph)), float(np.mean(mo)), np.mean(J, 0), len(ph)


def side_sign(mesh, cam, edge):
    if edge == "nose":
        uv = M.project(cam, mesh.X[mesh.cont_v])
        return 1 if M.project(cam, mesh.pt("prn"))[0][0] > uv[:, 0].mean() else -1
    return 1 if edge == "R" else -1


def measure(case, mesh, Bd, s, R, ext, prior=None):
    """→ 每軸 (照片值, 模型值, σ, J)；有點完全沒被量到的軸不收（量不到就不調）"""
    tri = triangulate(case["lab"], case["cams"], ext, mesh, prior)
    out = {}
    for aid, name, terms in AXES:
        ph = mo = var = 0.0; J = np.zeros(len(Bd["B"])); ok = True
        for c, tm in terms:
            if tm[0] == "p":
                n, e = tm[1], tm[2]
                Xm = mesh.pt(n); vid = mesh.vid(n)
                if n in tri and tri[n][2] > 0:
                    Xp, P, _ = tri[n]; ph += c * Xp[e]; var += c * c * P[e, e]
                else:
                    ok = False; break
                mo += c * Xm[e]
                J += c * (s * (Bd["B"][:, vid].mean(1) @ R.T))[:, e]
            else:
                _, v, edge, anc, dz0, dz1 = tm
                r = sil_term(mesh, case["cams"][v], ext[v], edge, anc, dz0, dz1, Bd, s, R)
                if r is None: ok = False; break
                ph += c * r[0]; mo += c * r[1]; var += c * c * SIG_SIL ** 2; J += c * r[2]
        if ok:
            out[aid] = (ph, mo, math.sqrt(var), J)
    return out


def axis_values_mesh(mesh, case_cams=None):
    """網格本身的軸值（真值頭／重建頭比較用；剪影軸用正面或 3/4 相機的投影最外點）"""
    out = {}
    for aid, name, terms in AXES:
        val = 0.0
        for c, tm in terms:
            if tm[0] == "p":
                val += c * mesh.pt(tm[1])[tm[2]]
            else:
                _, v, edge, anc, dz0, dz1 = tm
                cam = case_cams[v]; a0 = mesh.pt(anc)
                va = M.project(cam, a0 + [0, 0, dz0])[0][1]; vb = M.project(cam, a0 + [0, 0, dz1])[0][1]
                sgn = side_sign(mesh, cam, edge)
                rows = np.arange(math.ceil(min(va, vb)), math.floor(max(va, vb)) + 1, 2)
                vv = [sgn * (u - cam["t"][0]) / cam["s"] for r, u, *_ in contour(mesh, cam, rows, sgn, True)]
                val += c * float(np.mean(vv))
        out[aid] = val
    return out


# ---------------------------------------------------------------------------------------------
# 擬合：只沿差異軸
# ---------------------------------------------------------------------------------------------
def fit(case, lam=1.0, iters=6, use=None, verbose=False):
    Bd, skin_v, face_v = basis(); K = len(Bd["B"]); lm = Bd["lm"]
    mp = case["mp"]["points"]
    gn = [n for n in ("eye_in_R", "eye_in_L", "eye_out_R", "eye_out_L", "ala_R", "ala_L", "mouth_R", "mouth_L", "sn") if n in mp]
    A = np.array([Bd["N"][lm[LMV[n]]].mean(0) for n in gn]); Bm = np.array([mp[n]["xyz"] for n in gn])
    s, R, t = F.umeyama(A, Bm)
    s = float(s)
    ext = {}
    for v in F.VIEWS:
        m = M.silhouette_mask(case["imgs"][v], case["bg"])
        ext[v] = M.row_extremes(m)
    w = np.zeros(K); hist = []
    use = use or USE_DEFAULT
    for it in range(iters):
        mesh = make_mesh(Bd, w, s, R, t, skin_v, face_v)
        neu = make_mesh(Bd, np.zeros(K), s, R, t, skin_v, face_v)
        meas = measure(case, mesh, Bd, s, R, ext, neu)
        ids = [a for a in use if a in meas]
        J = np.array([meas[a][3] for a in ids])
        d = np.array([meas[a][0] - meas[a][1] for a in ids]) + J @ w        # 目標軸值 − 平均臉軸值（線性化）
        sdv = np.linalg.norm(J, axis=1)                                    # ICT 人群裡每軸的標準差
        d = np.clip(d, -ZCLIP * sdv, ZCLIP * sdv)                          # 超過 ±3 SD 當成量錯／定義不合（人群 99.7% 在內）→ 截到 ±3
        Sn = np.diag([meas[a][2] ** 2 for a in ids])
        w = J.T @ np.linalg.solve(J @ J.T + lam * Sn, d)
        # 重新定姿勢（只轉＋移，不縮放）：網格的具名點 → 三角測量點
        mesh = make_mesh(Bd, w, s, R, t, skin_v, face_v)
        tri = triangulate(case["lab"], case["cams"], ext, mesh, neu)
        names = [n for n in ("eye_in_R", "eye_in_L", "eye_out_R", "eye_out_L", "ala_R", "ala_L", "mouth_R", "mouth_L", "sn", "nasion", "me", "sto")
                 if n in tri and tri[n][2] >= 3]
        if len(names) >= 4:
            P0 = np.array([mesh.pt(n) for n in names]); P1 = np.array([tri[n][0] for n in names])
            _, dR, dt = F.umeyama(P0, P1, scale=False)
            R = dR @ R; t = dR @ t + dt
        hist.append(dict(it=it, wnorm=round(float(np.linalg.norm(w)), 3), nax=len(ids)))
        if verbose: print(hist[-1], flush=True)
    mesh = make_mesh(Bd, w, s, R, t, skin_v, face_v)
    neutral = make_mesh(Bd, np.zeros(K), s, R, t, skin_v, face_v)
    meas = measure(case, mesh, Bd, s, R, ext, neutral)
    measN = measure(case, neutral, Bd, s, R, ext)
    return dict(V=mesh.X, T=Bd["T"], TP=Bd["TP"], w=w, s=s, R=R, t=t, hist=hist, mesh=mesh, neutral=neutral,
                meas=meas, measN=measN, ext=ext)


def ict_axis_sd(res):
    """ICT 人群（w~N(0,1)）裡每軸的標準差 mm（＝|J_a|）"""
    return {a: float(np.linalg.norm(res["measN"][a][3])) for a in res["measN"]}


# ---------------------------------------------------------------------------------------------
# 標準答案：多合成眉頭眉尾、眼瞼（真值頭的 iBUG 頂點，照主角的 σ 與照片）
# ---------------------------------------------------------------------------------------------
def gt_case_hv(h):
    case = M.gt_case(h)
    C = M.ctx(); H = G.load_head(h); L0 = C["L0"]; pat = C["pat"]
    Bd = I.basis(); lm = Bd["lm"]
    rng = np.random.default_rng(zlib.crc32(("hv|%s" % h).encode()))
    cams_t = case["cams_true"]
    for n in EXTRA_GT:
        X = H["V"][[lm[i] for i in LMV[n]]].mean(0)
        obs = {}
        for v in F.VIEWS:
            o = pat.get(n, {}).get(v)
            if o is None: obs[v] = None; continue
            if not G.ray_visible(H["V"], H["skinT"], X, cams_t[v], tol=1.5)[0]: obs[v] = None; continue
            q = G.proj(cams_t[v], X)[0] + rng.normal(0, o[2], 2)
            obs[v] = [float(q[0]), float(q[1]), o[2], o[3]]
        case["lab"]["points"][n] = dict(type="extra", obs=obs)
    return case


def axis_err(res, case):
    """差異軸重建誤差：真值頭（對齊到模型座標）的軸值 vs 重建、vs 中性臉"""
    Bd, skin_v, face_v = basis()
    Va, H = M.head_aligned(case["h"], case["sim"])
    tmesh = Mesh(Va, Bd["lm"], skin_v, face_v[np.abs(Va[face_v, 0] - Va[Bd["lm"][[27, 30, 33, 51, 57, 8]], 0].mean()) < 3.0], face_v)
    cams = case["cams"]
    vt = axis_values_mesh(tmesh, cams); vr = axis_values_mesh(res["mesh"], cams); vn = axis_values_mesh(res["neutral"], cams)
    return {a: dict(truth=vt[a], rec=vr[a], neu=vn[a], err=vr[a] - vt[a], err_neu=vn[a] - vt[a]) for a in AX_IDS}


def run_gt(heads, opts, tag):
    rows, AE, t0 = [], [], time.time()
    for h in heads:
        case = gt_case_hv(h)
        res = fit(case, **opts)
        r = M.evaluate(res["V"], res["T"], case, "human-variation")
        ae = axis_err(res, case)
        r["axis_rms"] = float(np.sqrt(np.mean([ae[a]["err"] ** 2 for a in AX_IDS])))
        r["axis_rms_neu"] = float(np.sqrt(np.mean([ae[a]["err_neu"] ** 2 for a in AX_IDS])))
        r["axes"] = ae
        rows.append(r); AE.append(ae)
        print("  %s 固定 %.2f/%.2f 中線 %.2f 面 %.2f/%.2f/%.2f 偏 %+.2f | 軸 RMS %.2f（中性 %.2f） (%.0f s)" % (
            h, r["fixed_med"], r["fixed_p90"], r["mid_rms"], r["surf_med"], r["surf_p90"], r["surf_rms"], r["surf_bias"],
            r["axis_rms"], r["axis_rms_neu"], time.time() - t0), flush=True)
        if h in ("t01", "v01"):
            M.save_mesh(os.path.join(OUT, "gt_%s%s.npz" % (h, tag)), res["V"], res["T"], res["TP"])
            M.save_mesh(os.path.join(OUT, "gt_%s_truth.npz" % h), M.head_aligned(h, case["sim"])[0], res["T"], res["TP"])
    s = M.summarize(rows)
    s["axis_rms"] = round(float(np.mean([r["axis_rms"] for r in rows])), 2)
    s["axis_rms_neu"] = round(float(np.mean([r["axis_rms_neu"] for r in rows])), 2)
    per = {a: dict(rms=round(float(np.sqrt(np.mean([ae[a]["err"] ** 2 for ae in AE]))), 2),
                   rms_neu=round(float(np.sqrt(np.mean([ae[a]["err_neu"] ** 2 for ae in AE]))), 2)) for a in AX_IDS}
    print(M.fmt_row("hv" + tag, s), " 軸 RMS %.2f（中性 %.2f）" % (s["axis_rms"], s["axis_rms_neu"]))
    for a in AX_IDS:
        print("   %s %-26s 重建 %.2f  中性 %.2f" % (a, dict((x[0], x[1]) for x in AXES)[a], per[a]["rms"], per[a]["rms_neu"]))
    M.jsave(dict(rows=rows, summary=s, per_axis=per, opts=opts), os.path.join(OUT, "eval%s.json" % tag))


def run_hero(opts):
    case = M.hero_case()
    res = fit(case, verbose=True, **opts)
    M.save_mesh(os.path.join(OUT, "hero.npz"), res["V"], res["T"], res["TP"])
    M.save_mesh(os.path.join(OUT, "hero_neutral.npz"), res["neutral"].X, res["T"], res["TP"])
    sd = ict_axis_sd(res)
    # 照片量到的絕對軸值、平均臉的軸值、重建後的軸值
    vr = axis_values_mesh(res["mesh"], case["cams"]); vn = axis_values_mesh(res["neutral"], case["cams"])
    ax = {}
    for aid, name, _ in AXES:
        m = res["measN"].get(aid)
        ax[aid] = dict(name=name, photo=None if m is None else round(m[0], 2), sigma=None if m is None else round(m[2], 2),
                       neutral=round(vn[aid], 2), fitted=round(vr[aid], 2), ict_sd=None if aid not in sd else round(sd[aid], 2),
                       z_ict_photo=None if m is None else round((m[0] - vn[aid]) / sd[aid], 2),
                       z_ict_fit=None if aid not in sd else round((vr[aid] - vn[aid]) / sd[aid], 2),
                       used=aid in USE_DEFAULT)
    M.jsave(dict(axes=ax, w=res["w"], s=res["s"], R=res["R"], t=res["t"], hist=res["hist"], opts=opts,
                 ext={v: [np.asarray(e[0]).tolist(), np.asarray(e[1]).tolist()] for v, e in res["ext"].items()},
                 cams={v: dict(R=c["R"].tolist(), s=c["s"], t=c["t"].tolist()) for v, c in case["cams"].items()}),
            os.path.join(OUT, "hero_fit.json"))
    for a, d in ax.items():
        print(a, d)
    # 每軸的變形控制示範：只動這一軸 ±2 個 ICT 標準差，其他軸保持平均（最小範數、其他軸 J 固定為 0）
    Bd, skin_v, face_v = basis()
    ids = [a for a in AX_IDS if a in res["measN"]]
    J = np.array([res["measN"][a][3] for a in ids])
    G_ = J @ J.T + 1e-6 * np.eye(len(ids))
    ctrl = {}
    for k, a in enumerate(ids):
        e = np.zeros(len(ids)); e[k] = sd[a]
        ctrl[a] = J.T @ np.linalg.solve(G_, e)
    np.savez_compressed(os.path.join(OUT, "controls.npz"), ids=np.array(ids), C=np.array([ctrl[a] for a in ids]))
    for a in ("A03", "A02", "A11", "A17", "A12", "A22"):
        for sg in (-2, 2):
            mm = make_mesh(Bd, sg * ctrl[a], res["s"], res["R"], res["t"], skin_v, face_v)
            M.save_mesh(os.path.join(OUT, "demo_%s_%+d.npz" % (a, sg)), mm.X, res["T"], res["TP"])


if __name__ == "__main__" and sys.argv[1] != "figs":
    a = sys.argv[1:]; mode = a[0]; A = {a[i][2:]: a[i + 1] for i in range(1, len(a) - 1, 2)}
    opts = dict(lam=float(A.get("lam", 2.0)), iters=int(A.get("iters", 6)))
    if "use" in A: opts["use"] = A["use"].split(",")
    if mode == "gt":
        st = A.get("set", "tune")
        heads = A["heads"].split(",") if "heads" in A else (M.HEADS_TUNE if st == "tune" else M.HEADS_TEST if st == "test" else M.HEADS_TUNE + M.HEADS_TEST)
        run_gt(heads, opts, A.get("tag", "_" + st))
    else:
        run_hero(opts)


# ---------------------------------------------------------------------------------------------
# 圖（本機）：python -X utf8 src/face_more_human_variation.py figs <資料夾（DGX out/human-variation 拷貝）> <網頁 img 資料夾> [skin 算圖資料夾]
# ---------------------------------------------------------------------------------------------
NORMS_FILE = "norms.json"          # face_more/human-variation/norms.json：{軸: [東亞男平均, SD, 來源]}（DIFFERENCES.md 整理出來的）


def figs(src, dst, skin_dir=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from PIL import Image, ImageDraw, ImageFont
    fp = "C:/Windows/Fonts/msjh.ttc"
    font_manager.fontManager.addfont(fp)
    plt.rcParams["font.family"] = font_manager.FontProperties(fname=fp).get_name()
    plt.rcParams["axes.unicode_minus"] = False
    HF = json.load(open(os.path.join(src, "hero_fit.json"), encoding="utf-8"))
    ax_ = HF["axes"]
    nf = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "face_more", "human-variation", NORMS_FILE)
    norms = json.load(open(nf, encoding="utf-8")) if os.path.exists(nf) else {}
    EV = {}
    for tg in ("tune", "test"):
        p = os.path.join(src, "eval_%s.json" % tg)
        if os.path.exists(p): EV[tg] = json.load(open(p, encoding="utf-8"))
    ids = [a for a in AX_IDS if ax_[a]["z_ict_photo"] is not None]
    names = {a: ax_[a]["name"] for a in ids}
    zi = np.array([ax_[a]["z_ict_photo"] for a in ids])
    zl = np.array([((ax_[a]["photo"] - norms[a][0]) / norms[a][1]) if a in norms and norms[a][1] else np.nan for a in ids])
    W, Hh = 1500, 1000
    # ---- 圖表（matplotlib，1000×1000 px）
    fig = plt.figure(figsize=(10, 10), dpi=100)
    a1 = fig.add_axes([0.40, 0.06, 0.57, 0.86])
    yy = np.arange(len(ids))[::-1]
    a1.barh(yy + 0.2, np.clip(zi, -4, 4), 0.38, color="#4C78A8", label="z：跟 ICT 人群比（照片量到 − 平均頭）")
    a1.barh(yy - 0.2, np.clip(np.nan_to_num(zl), -4, 4), 0.38, color="#F58518", label="z：跟文獻東亞成年男性比（有常模的軸）")
    for k, a in enumerate(ids):
        if not ax_[a]["used"]:
            a1.text(3.95, yy[k], "只量不調", ha="right", va="center", fontsize=8, color="#888")
    a1.set_yticks(yy); a1.set_yticklabels(["%s %s" % (a, names[a]) for a in ids], fontsize=9)
    a1.axvline(0, color="k", lw=0.8)
    for v in (-3, -2, -1, 1, 2, 3): a1.axvline(v, color="#ccc", lw=0.5, ls="--")
    a1.set_xlim(-4, 4); a1.set_xlabel("離平均幾個標準差 z（0＝平均人；超過 ±4 截斷）", fontsize=10)
    a1.legend(loc="lower left", fontsize=8.5, framealpha=0.9)
    a1.set_title("② 量：主角在 25 條差異軸上的 z 值", fontsize=13)
    fig.savefig(os.path.join(src, "_bars.png")); plt.close(fig)
    fig = plt.figure(figsize=(4.6, 4.6), dpi=100)
    a2 = fig.add_axes([0.12, 0.08, 0.76, 0.76], polar=True)
    top = [ids[i] for i in np.argsort(-np.abs(zi))[:10]]
    ang = np.linspace(0, 2 * np.pi, len(top), endpoint=False)
    r = np.clip(np.array([ax_[a]["z_ict_photo"] for a in top]), -3, 3) + 3
    rf = np.clip(np.array([ax_[a]["z_ict_fit"] for a in top]), -3, 3) + 3
    a2.plot(np.r_[ang, ang[:1]], np.full(len(top) + 1, 3.0), color="#555", lw=1, ls="--", label="平均人")
    a2.plot(np.r_[ang, ang[:1]], np.r_[r, r[:1]], color="#E45756", lw=2, label="照片量到")
    a2.fill(np.r_[ang, ang[:1]], np.r_[r, r[:1]], color="#E45756", alpha=0.18)
    a2.plot(np.r_[ang, ang[:1]], np.r_[rf, rf[:1]], color="#54A24B", lw=2, label="調整後模型")
    a2.set_xticks(ang); a2.set_xticklabels(top, fontsize=9)
    a2.set_yticks([1, 2, 3, 4, 5]); a2.set_yticklabels(["-2", "-1", "0", "+1", "+2"], fontsize=7); a2.set_ylim(0, 6)
    a2.legend(loc="upper right", bbox_to_anchor=(1.18, 1.2), fontsize=8)
    fig.text(0.02, 0.96, "③ 差最多的 10 條軸", fontsize=12)
    fig.savefig(os.path.join(src, "_radar.png")); plt.close(fig)
    # ---- 灰黏土
    def load(p, eyes=True):
        D = np.load(os.path.join(src, p)); TP = D["TP"]
        sk = (TP == "face") | (TP == "head"); ey = (TP == "eyeL") | (TP == "eyeR")
        T = np.vstack([D["T"][sk], D["T"][ey]]) if eyes else D["T"][sk]
        col = [(0.78, 0.76, 0.72)] * int(sk.sum()) + [(0.55, 0.55, 0.58)] * (int(ey.sum()) if eyes else 0)
        return D["V"].astype(float), T, col
    Vn, Tn, Cn = load("hero_neutral.npz"); Vh, Th, Ch = load("hero.npz")
    lmv = Vn[np.abs(Vn[:, 0]) < 60]
    cen = np.array([0.0, Vn[:, 1].max() - 100, Vn[:, 2].max() - 140])
    def clay(V, T, C, view, size, sc):
        keep = (V[T][:, :, 2].min(1) > cen[2] - 150)
        return F.render_clay(V, T[keep], view, size=size, center=cen, scale=sc, colors=[c for c, k in zip(C, keep) if k])
    out = Image.new("RGB", (W, Hh), (255, 255, 255)); d = ImageDraw.Draw(out)
    fT = ImageFont.truetype(fp, 24); fH = ImageFont.truetype(fp, 17); fs = ImageFont.truetype(fp, 14)
    d.text((16, 10), "人與人差異軸調整法：先量主角在每條「人跟人差異軸」離平均幾個標準差，再只沿這些軸變形平均頭", font=fT, fill=(0, 0, 0))
    steps = ["① 平均頭：ICT-FaceKit 中性臉（100 個身分係數＝0）",
             "② 量：4 張照片的標點三角測量＋剪影 → 25 條差異軸（mm）→ z",
             "③ 每軸＝一個變形控制：『這軸 +1 SD 時臉平均怎麼變』（高斯條件期望）",
             "④ 只沿這些軸調：w＝J^T (J J^T＋λΣ)^-1 Δ，其他方向全留平均（不做自由變形）"]
    for k, st in enumerate(steps):
        x = 16 + (k % 2) * 740; y = 46 + (k // 2) * 26
        d.text((x, y), st, font=fH, fill=(30, 30, 120))
    bars = Image.open(os.path.join(src, "_bars.png")).convert("RGB").resize((640, 640), Image.LANCZOS)
    out.paste(bars, (0, 100))
    rad = Image.open(os.path.join(src, "_radar.png")).convert("RGB").resize((380, 380), Image.LANCZOS)
    out.paste(rad, (640, 100))
    # 驗證文字
    y = 490
    d.text((650, y), "⑥ 標準答案驗證（ICT 頭算圖、7.6 px 標點解相機）", font=fH, fill=(0, 0, 0)); y += 28
    for tg, lb in (("tune", "調整組 t01–t08"), ("test", "驗收組 v01–v04")):
        if tg not in EV: continue
        s = EV[tg]["summary"]
        for ln in ("%s" % lb,
                   "  差異軸誤差 RMS %.2f mm（平均頭 %.2f）" % (s["axis_rms"], s["axis_rms_neu"]),
                   "  整臉深度 中位 %.2f／P90 %.2f（平均頭 %.2f／%.2f）" % (s["surf_med"], s["surf_p90"], s["model_surf_med"], s["model_surf_p90"]),
                   "  固定點 中位 %.2f／P90 %.2f（點深度工具 1.0／3.0）" % (s["fixed_med"], s["fixed_p90"]),
                   "  中線 RMS %.2f mm（點深度工具約 2）" % s["mid_rms"]):
            d.text((650, y), ln, font=fs, fill=(0, 0, 0)); y += 21
        y += 6
    # 調整前後
    x0 = 1030
    d.text((x0, 100), "④ 調整前（平均頭）→ 調整後（主角）", font=fH, fill=(0, 0, 0))
    for k, (lb, V, T, C) in enumerate((("前：平均頭", Vn, Tn, Cn), ("後：主角", Vh, Th, Ch))):
        for j, vw in enumerate(("front", "side")):
            out.paste(clay(V, T, C, vw, 225, 0.92), (x0 + j * 232, 128 + k * 240))
        d.text((x0 + 4, 130 + k * 240), lb, font=fs, fill=(180, 0, 0))
    y1 = 128 + 2 * 240 + 6
    d.text((x0, y1), "⑤ 每條軸＝一個變形控制（只動這軸 -2／+2 SD）", font=fH, fill=(0, 0, 0))
    demos = [("A03", "side", "臉高"), ("A11", "side", "鼻尖突出"), ("A17", "side", "下巴突出"), ("A02", "front", "下顎寬")]
    for k, (a, vw, lb) in enumerate(demos):
        x = x0 + (k % 2) * 232; yy_ = y1 + 28 + (k // 2) * 140
        for j, sg in enumerate((-2, 2)):
            V, T, C = load("demo_%s_%+d.npz" % (a, sg))
            out.paste(clay(V, T, C, vw, 112, 0.46), (x + j * 114, yy_))
        d.text((x + 2, yy_ + 2), "%s %s" % (a, lb), font=fs, fill=(0, 0, 0))
    for k, ln in enumerate(["說明：z 藍＝跟 ICT 人群（平均頭）比、橘＝跟文獻東亞男性常模比（DIFFERENCES.md；多數常模是估計值）。",
                            "超過 ±3 SD 的軸視為量錯或定義不合，調整時截到 ±3。A24 下巴寬：ICT 頭這裡被脖子污染 → 只量不調。"]):
        d.text((16, 750 + 22 * k), ln, font=fs, fill=(80, 80, 80))
    out = out.crop((0, 0, W, 910))
    os.makedirs(dst, exist_ok=True)
    out.save(os.path.join(dst, "human-variation_proc.jpg"), quality=85)
    print("寫出", os.path.join(dst, "human-variation_proc.jpg"))
    if skin_dir:
        tiles = []
        for vw in ("front", "q34", "side"):
            p = os.path.join(skin_dir, "human-variation__a__%s.png" % vw)
            im = Image.open(p).convert("RGBA").resize((500, 500), Image.LANCZOS)
            bg = Image.new("RGBA", im.size, (186, 186, 188, 255)); bg.alpha_composite(im); tiles.append(bg.convert("RGB"))
        S = Image.new("RGB", (1500, 540), (255, 255, 255)); dd = ImageDraw.Draw(S)
        for k, t_ in enumerate(tiles): S.paste(t_, (k * 500, 40))
        dd.text((10, 8), "人與人差異軸調整法：主角（ICT 平均頭只沿 24 條差異軸調整），統一膚色 sRGB 181,132,107；正面／3/4／側面", font=fH, fill=(0, 0, 0))
        S.save(os.path.join(dst, "human-variation_skin.jpg"), quality=85)
        print("寫出 skin")


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "figs":
    figs(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else None)
