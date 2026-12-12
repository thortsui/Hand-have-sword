# 主角臉部新方法 key=profile-network「縱橫斷面網＋Coons 補面」（2026-12-12，Claude）
#
# 地理對應：道路／河道測量的「縱斷面＋橫斷面」。沿中線量一條縱斷面，每隔一段距離量橫斷面，兩個方向交織成網，
#   網格裡面用 Coons 補面（以四條邊界曲線混合出曲面；CAD／地形設計常用的「邊界曲線補面」）。
#   跟「水平切層 loft 切面法」不同：切面法只有一個方向（水平層）往上下 loft；這裡是縱、橫兩個方向的斷面交織，
#   每一格四邊都有量到的曲線，格子內部才用 Coons 混合。
#
# 人臉對應（模型座標 mm，+X 角色右、+Y 前、+Z 上；深度＝Y）：
#   縱斷面（上下走向）
#     M   中線：側面照片（88°）剪影 → 側面相機反投影到 x=0 平面，每 0.5 mm 一點（密）。
#     C±  ±25° 側線：3/4 照片「遠側」臉部外輪廓（臉頰、顴骨、下顎）。外輪廓＝視線剛好擦過臉的地方（輪廓生成線），
#         照片輪廓 − 模型輪廓 的水平差 Δu → 那一點的深度差 δY＝Δu／(s·e_y)（e_y≈sin25°≈0.42）。q34L 給角色右半、q34R 給左半。
#     P±  眼瞳線（x＝眼角中點）：由各橫斷面在這個 x 的值，沿 z 用 PCHIP 串起來（網的交點推出來的縱斷面）。
#   橫斷面（左右走向，每半臉各一組）
#     眉（g 高）、眼（內外眼角）、鼻底（鼻翼）、口（唇峰、嘴角）、下巴（pg 高），外加額頭頂、下巴底兩條邊。
#     節點：中線值（M 在該高度）、具名點深度（點深度工具的光束法平差 F.ba，四張照片三角測量）、側線值（C 在該高度）。
#     節點之間用 PCHIP（保形三次）連成曲線。
#   補面：每一格（兩條縱斷面 × 兩條橫斷面）用雙線性混合 Coons patch：
#     S(u,v) = (1−v)B(u) + vT(u) + (1−u)L(v) + uR(v) − 雙線性(四角)
#     側線 C 的 x 隨高度變（曲線邊界）→ u 用該高度的 x_C(z) 正規化。
#   兩種版本：
#     res（主）：網上存的是「量測 − 中性模型」的殘差，Coons 補的是殘差，最後加回模型（模型當趨勢面，眼窩等細部保留）。
#     abs（純）：網上存的是絕對深度，Coons 直接補深度，不用模型（看「只靠斷面網」能做到哪裡）。
#
# 用法（DGX ~/projects/face-more，compose 服務 fm）：
#   docker compose run --rm -T fm python -X utf8 /fm/src/face_more_profile-network.py gt   [--set tune|test|all] [--opt k=v,...]
#   docker compose run --rm -T fm python -X utf8 /fm/src/face_more_profile-network.py hero
#   docker compose run --rm -T fm python -X utf8 /fm/src/face_more_profile-network.py figs
# 輸出：/fm/out/profile-network/（gt_*.json／txt、hero_*.npz、圖）
import os, sys, json, math, time
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as FM          # noqa: E402
F, G = FM.F, FM.G
from scipy.interpolate import PchipInterpolator          # noqa: E402
from scipy.ndimage import gaussian_filter1d, median_filter          # noqa: E402

KEY = "profile-network"
OUTD = os.path.join(FM.FM, "out", KEY)
DEF = dict(sm_mid=0.75, sm_c=2.0, med_c=9, c_lim=12.0, w_band=12.0, taper=20.0, ext=25.0, pupil=1, contour=1, mid=1, pts=1, top=30.0,
           c_hp=1.0, c_gain=1.0, c_sym=0.0, m_k=6.0, m_w=10.0, lp_row=1, row_gap=2.5, ny_lo=0.2, m_flat=4.0, ny_x=35.0, r_clip=10.0)
# m_k：中線縱斷面在 Coons 裡的混合函數 (1−u)^m_k（>1＝中線的修正只影響鼻樑附近，不往眼睛擴散；廣義 Coons 補面）；m_w：上下延伸時中線影響寬度 mm
# c_hp：側線每半臉減掉中位數的比例（1＝只用側線的「起伏形狀」，絕對高低交給模型；3/4 相機水平位置誤差 1 mm 就會變成 2.2 mm 深度誤差）
# c_gain：側線殘差權重（測量精度加權，像水準網依精度分配）；c_sym：左右側線平均的比例（兩張 3/4 各自的相機誤差互相抵銷）


# ---------------------------------------------------------------------------------------------
# 1. 量測：側面中線、3/4 遠側輪廓、具名點
# ---------------------------------------------------------------------------------------------
def side_midline(cam, vs, us, flag, zlo, zhi):
    """側面剪影每列 (u,v) → x=0 平面上的 (Y,Z)。回傳 z 遞增的 (Z, Y)"""
    A = cam["s"] * cam["R"][:2][:, [1, 2]]
    Ai = np.linalg.inv(A)
    ok = np.isfinite(us) & ~flag
    uv = np.stack([us[ok], vs[ok] + 0.5], 1)          # 像素列中心
    b = uv - cam["t"] + cam["s"] * (cam["R"][:2] @ F.C0)
    YZ = b @ Ai.T
    Z, Y = YZ[:, 1], YZ[:, 0]
    m = (Z > zlo) & (Z < zhi)
    o = np.argsort(Z[m])
    return Z[m][o], Y[m][o]


def raster_mask(V, T, cam, size=1408):
    import cv2
    P = F.project(cam, V)
    M = np.zeros((size, size), np.uint8)
    Q = np.round(P * 16).astype(np.int32)
    for t in T:
        cv2.fillConvexPoly(M, Q[t], 1, lineType=cv2.LINE_8, shift=4)
    return M.astype(bool), P


def row_ext(mask):
    H = mask.shape[0]
    L = np.full(H, np.nan); R = np.full(H, np.nan)
    any_ = mask.any(1)
    idx = np.arange(mask.shape[1])
    first = np.where(any_, np.argmax(mask, 1), -1)
    last = np.where(any_, mask.shape[1] - 1 - np.argmax(mask[:, ::-1], 1), -1)
    L[any_] = first[any_]; R[any_] = last[any_] + 1.0
    return L, R


def photo_mask(img, mode, bg=None):
    """照片 → (前景遮罩, 皮膚遮罩)。GT 算圖：前景＝皮膚（沒有頭髮）。主角：皮膚色判斷，前景＝跟背景差"""
    import cv2
    full = FM.silhouette_mask(img, bg=bg)
    if mode == "gt":
        return full, full
    skin = ((img[..., 0] - img[..., 2]) > 18) & (img.mean(2) > 60) & full
    skin = cv2.morphologyEx(skin.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(skin, 8)
    if n > 1:
        k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA])); skin = lab == k
    return full, skin.astype(bool)


def far_contour(img, cam, Vm, Tm, mode, zlo, zhi, bg=None, far_sign=None):
    """3/4 照片遠側外輪廓 vs 模型外輪廓。回傳每列 dict 陣列：x_c, z_c（模型輪廓點）、dY（深度差）、du（px）"""
    Mm, P = raster_mask(Vm, Tm, cam)
    Lm, Rm = row_ext(Mm)
    full, skin = photo_mask(img, mode, bg)
    Lf, Rf = row_ext(full); Ls, Rs = row_ext(skin)
    used = np.unique(Tm)
    Pv = P[used]; Vv = Vm[used]
    e_y = cam["R"][0, 1]
    # 遠側：模型輪廓點 Y 比較大（臉）那一邊；far_sign：+1＝畫面右側（u 大）
    out = []
    for side in (-1, 1):
        rows = []
        for v in range(0, 1408, 2):
            um = Rm[v] if side > 0 else Lm[v]
            if not np.isfinite(um): continue
            sel = np.abs(Pv[:, 1] - (v + 0.5)) < 5
            if sel.sum() < 3: continue
            j = np.flatnonzero(sel)
            k = j[np.argmax(Pv[j, 0])] if side > 0 else j[np.argmin(Pv[j, 0])]
            X = Vv[k]
            if not (zlo < X[2] < zhi): continue
            us = Rs[v] if side > 0 else Ls[v]; uf = Rf[v] if side > 0 else Lf[v]
            if not np.isfinite(us): continue
            hair = abs(uf - us) > 3          # 皮膚外面還有別的東西（頭髮、耳朵）→ 不用
            du = us - um
            rows.append((v, X[0], X[1], X[2], du, du / (cam["s"] * e_y), hair))
        out.append(np.array(rows, float) if rows else np.zeros((0, 7)))
    my = [np.median(o[:, 2]) if len(o) else -1e9 for o in out]
    k = int(np.argmax(my)) if far_sign is None else (1 if far_sign > 0 else 0)
    return out[k], dict(e_y=float(e_y), side=("右(u大)" if k == 1 else "左(u小)"))


def triangulate(lab, cams, types=("fixed", "midline")):
    """已知相機（理想相機模式）：每點用所有看得到的照片做弱透視最小平方三角測量；只有側面看得到的中線點加 x=0"""
    out = {}
    for n, p in lab["points"].items():
        if p["type"] not in types: continue
        A, b = [], []
        for v, o in p["obs"].items():
            if o is None or v not in cams: continue
            c = cams[v]; R2 = c["s"] * c["R"][:2]
            for k in range(2):
                if o[2 + k] >= F.BIG: continue
                A.append(R2[k]); b.append(o[k] - c["t"][k] + R2[k] @ F.C0)
        if p["side"] == "M":
            A.append(np.array([10.0, 0, 0])); b.append(0.0)
        if len(A) < 3: continue
        X, *_ = np.linalg.lstsq(np.array(A), np.array(b), rcond=None)
        out[n] = X
    return out


def ba_points(case, side_sil):
    F._SIL["side"] = side_sil
    full = F.ba(case["lab"], case["mp"], list(F.VIEWS), case["cams"], dict(dm=case["dm"]))
    return full


# ---------------------------------------------------------------------------------------------
# 2. 斷面網＋Coons
# ---------------------------------------------------------------------------------------------
def smooth_series(z, y, sig_mm, med=1):
    if len(z) < 3: return y
    if med > 1: y = median_filter(y, size=med, mode="nearest")
    dz = np.median(np.diff(z)) if len(z) > 1 else 0.5
    return gaussian_filter1d(y, max(sig_mm / max(dz, 1e-3), 1e-3), mode="nearest") if sig_mm > 0 else y


class Curve1:
    """z → 值（排序、可外插成常數）"""
    def __init__(self, z, y):
        o = np.argsort(z); z = np.asarray(z, float)[o]; y = np.asarray(y, float)[o]
        z, ix = np.unique(z, return_index=True); y = y[ix]
        self.z, self.y = z, y

    def __call__(self, q):
        return np.interp(q, self.z, self.y)


def build_network(meas, Hm, dm, opt, mode="res"):
    """meas：mid(Z,Y)、cont{R:(arr), L:(arr)}、pts{name: xyz}。Hm＝模型高度場（dm 格）。
    回傳 dict：field（dm 格，res 模式＝殘差，abs 模式＝絕對深度）、net（畫圖用的曲線）"""
    xs, zs = dm.xs, dm.zs
    def Hm_at(x, z):
        fx = (np.asarray(x, float) - xs[0]) / (xs[1] - xs[0]); fz = (np.asarray(z, float) - zs[0]) / (zs[1] - zs[0])
        j = np.clip(np.round(fx).astype(int), 0, len(xs) - 1); i = np.clip(np.round(fz).astype(int), 0, len(zs) - 1)
        return Hm[i, j]
    absm = mode == "abs"
    # 中線模型剖面（|x|≤3 最前）
    band = np.abs(xs) <= 3.0
    with np.errstate(all="ignore"):
        hm_mid = np.nanmax(np.where(band[None, :], Hm, np.nan), 1)
    P = meas["pts"]
    zp = dm.zp
    # --- 縱斷面 M（中線）
    Zm, Ym = meas["mid"]
    Ym = smooth_series(Zm, Ym, opt["sm_mid"], 3)
    rM = Ym - (0 if absm else np.interp(Zm, zs, np.nan_to_num(hm_mid, nan=-1e3)))
    okm = np.isfinite(rM) & (np.interp(Zm, zs, np.nan_to_num(hm_mid, nan=-1e3)) > -1e2)
    if not opt["mid"] and not absm:
        rM = np.zeros_like(rM)
    colM = Curve1(Zm[okm], rM[okm])
    zmin_mid, zmax_mid = Zm[okm].min(), Zm[okm].max()
    # --- 縱斷面 C±（3/4 遠側輪廓）
    colC, xC = {}, {}
    for sd, sg in (("R", 1), ("L", -1)):
        A = meas["cont"].get(sd)
        good = A is not None and len(A) > 10
        if good:
            ok = (A[:, 6] < 0.5) & (sg * A[:, 1] > 20)
            if ok.sum() > 10: ok &= np.abs(A[:, 5] - np.median(A[ok, 5])) < opt["c_lim"]
            A = A[ok]; good = len(A) > 10
        if good:
            o = np.argsort(A[:, 3]); A = A[o]
            zc = A[:, 3]
            dY = smooth_series(zc, A[:, 5], opt["sm_c"], opt["med_c"])
            dY = (dY - opt["c_hp"] * np.median(dY)) * opt["c_gain"]
            xc = smooth_series(zc, A[:, 1], 3.0, opt["med_c"])
            yc = Hm_at(xc, zc)
            val = (yc + dY) if absm else dY
            if not opt["contour"] and not absm: val = np.zeros_like(val)
            colC[sd] = Curve1(zc, val); xC[sd] = Curve1(zc, xc)
        else:
            # 沒有輪廓：用模型在 x=±55 當側線（殘差 0）
            zz = np.array([zs[0], zs[-1]])
            colC[sd] = Curve1(zz, np.zeros(2) if not absm else np.array([np.nan, np.nan])); xC[sd] = Curve1(zz, np.array([sg * 55.0] * 2))
            if absm:
                zz = np.arange(zs[0], zs[-1], 1.0)
                colC[sd] = Curve1(zz, Hm_at(np.full_like(zz, sg * 55.0), zz))
    if opt["c_sym"] > 0 and not absm and all(sd in colC for sd in "RL"):
        a = opt["c_sym"]; cR, cL = colC["R"], colC["L"]
        colC = {"R": Curve1(cR.z, (1 - a / 2) * cR.y + a / 2 * cL(cR.z)), "L": Curve1(cL.z, (1 - a / 2) * cL.y + a / 2 * cR(cL.z))}
    # --- 橫斷面（每半臉）
    def pz(n): return P[n][2] if n in P else None
    def node(n):
        X = P[n]; y = X[1] - (0 if absm else Hm_at(X[0], X[2]))
        return (abs(X[0]), float(y))
    halves = {}
    for sd, sg in (("R", 1), ("L", -1)):
        rows = []
        def add(z, nodes, nm):
            if z is None or not np.isfinite(z): return
            rows.append(dict(z=float(z), nodes=nodes, name=nm))
        ztop = zp + opt["top"]
        gz = pz("g") if "g" in P else zp + 15
        add(ztop, [], "額頭")
        add(gz, [], "眉")
        ein, eout = "eye_in_" + sd, "eye_out_" + sd
        if ein in P and eout in P:
            add((P[ein][2] + P[eout][2]) / 2, [node(ein), node(eout)] if opt["pts"] else [], "眼")
        a = "ala_" + sd
        if a in P:
            add(P[a][2], [node(a)] if opt["pts"] else [], "鼻底")
        mo, lp = "mouth_" + sd, "lip_peak_" + sd
        if lp in P and opt["lp_row"]:
            add(P[lp][2], [node(lp)] if opt["pts"] else [], "唇峰")
        if mo in P:
            nds = [node(mo)] + ([node(lp)] if (lp in P and not opt["lp_row"]) else [])
            add(P[mo][2], nds if opt["pts"] else [], "口")
        if "pg" in P: add(pz("pg"), [], "下巴")
        rows.sort(key=lambda r: r["z"])
        # 去掉太靠近的列（< 4 mm）
        rr = []
        for r in rows:
            if rr and r["z"] - rr[-1]["z"] < opt["row_gap"]: rr[-1]["nodes"] += r["nodes"]; continue
            rr.append(r)
        rows = rr
        xP = None
        if ein in P and eout in P and opt["pupil"]:
            xP = abs(P[ein][0] + P[eout][0]) / 2
        # 每列曲線
        for r in rows:
            z = r["z"]
            xc = abs(float(xC[sd](z)))
            nd = [(0.0, float(colM(z)))] + [(x, y) for x, y in r["nodes"] if 2 < x < xc - 3] + [(xc, float(colC[sd](z)))]
            nd.sort()
            xsn = np.array([n[0] for n in nd]); ysn = np.array([n[1] for n in nd])
            # 合併 x 太近的節點
            keep = np.r_[True, np.diff(xsn) > 1.5] & np.isfinite(ysn)
            xsn, ysn = xsn[keep], ysn[keep]
            if len(xsn) < 2: xsn, ysn = np.array([0.0, xc]), np.zeros(2)
            r["xc"] = xc; r["nx"] = xsn; r["ny"] = ysn
            r["f"] = PchipInterpolator(xsn, ysn, extrapolate=True)
        # 眼瞳線縱斷面 P：各列在 xP 的值，沿 z 用 PCHIP
        colP = None
        if xP is not None and len(rows) >= 2:
            colP = PchipInterpolator([r["z"] for r in rows], [float(r["f"](xP)) for r in rows], extrapolate=True)
        halves[sd] = dict(rows=rows, xP=xP, colP=colP, sg=sg)
    # --- Coons 補面（dm 格上）
    X, Z = np.meshgrid(xs, zs)
    out = np.full(X.shape, np.nan)
    for sd, hv in halves.items():
        sg = hv["sg"]; rows = hv["rows"]
        half = (sg * X >= 0)
        ax = sg * X
        xc_z = np.abs(xC[sd](zs))[:, None] * np.ones_like(X)
        cols = [("M", lambda z: colM(z), lambda z: np.zeros_like(z))]
        if hv["colP"] is not None:
            xp = hv["xP"]; cols.append(("P", hv["colP"], lambda z, xp=xp: np.full_like(z, xp)))
        cols.append(("C", lambda z, sd=sd: colC[sd](z), lambda z, sd=sd: np.abs(xC[sd](z))))
        zr = [r["z"] for r in rows]
        for i in range(len(rows) - 1):
            z0, z1 = zr[i], zr[i + 1]
            for k in range(len(cols) - 1):
                _, La, xa_f = cols[k]; _, Rb, xb_f = cols[k + 1]
                m = half & (Z >= z0) & (Z <= z1)
                xa = xa_f(Z); xb = xb_f(Z)
                m &= (ax >= xa) & (ax <= xb) & (xb > xa + 1)
                if not m.any(): continue
                zz = Z[m]; xx = ax[m]; xa_, xb_ = xa[m], xb[m]
                u = (xx - xa_) / (xb_ - xa_); v = (zz - z0) / (z1 - z0)
                xa0, xb0 = float(xa_f(np.array([z0]))[0]), float(xb_f(np.array([z0]))[0])
                xa1, xb1 = float(xa_f(np.array([z1]))[0]), float(xb_f(np.array([z1]))[0])
                B = rows[i]["f"](xa0 + u * (xb0 - xa0)); Tt = rows[i + 1]["f"](xa1 + u * (xb1 - xa1))
                Lv = La(zz); Rv = Rb(zz)
                B0, B1 = rows[i]["f"](xa0), rows[i]["f"](xb0); T0, T1 = rows[i + 1]["f"](xa1), rows[i + 1]["f"](xb1)
                if cols[k][0] == "M":          # 中線：鼻樑寬 m_flat 內全吃中線，外面 (1−u')^m_k 快速退掉
                    up = np.clip((xx - opt["m_flat"]) / np.maximum(xb_ - opt["m_flat"], 1), 0, 1)
                    a0 = (1 - up) ** opt["m_k"]
                else:
                    a0 = 1 - u
                S = (1 - v) * B + v * Tt + a0 * Lv + (1 - a0) * Rv - (a0 * (1 - v) * B0 + (1 - a0) * (1 - v) * B1 + a0 * v * T0 + (1 - a0) * v * T1)
                out[m] = S
        # 側線外面：側線值往外漸弱（res）／沿模型斜率接上（abs）
        zlo_, zhi_ = zr[0], zr[-1]
        m = half & (ax > xc_z) & (Z >= zlo_) & (Z <= zhi_)
        cz = colC[sd](Z[m])
        if absm:
            out[m] = cz + (Hm[m] - Hm_at(sg * xc_z[m], Z[m]))
        else:
            out[m] = cz * np.clip(1 - (ax[m] - xc_z[m]) / opt["taper"], 0, 1)
        # 上下兩端：最外列＋中線變化（只在中間），再往外漸弱
        for edge, zi in (("top", -1), ("bot", 0)):
            ze = zr[zi]
            m = half & ((Z > ze) if edge == "top" else (Z < ze))
            if not m.any(): continue
            zz = Z[m]; xx = ax[m]
            base = rows[zi]["f"](np.minimum(xx, rows[zi]["xc"]))
            dmid = colM(zz) - colM(np.full_like(zz, ze))
            wmid = np.clip(1 - np.maximum(xx - opt["m_flat"], 0) / opt["m_w"], 0, 1)
            S = base + dmid * wmid
            if absm:
                S = S + (Hm[m] - Hm_at(xx * sg, np.full_like(zz, ze))) * (1 - wmid)
                out[m] = S
            else:
                fade = np.clip(1 - np.abs(zz - ze) / opt["ext"], 0, 1)
                out[m] = base * fade + dmid * wmid
    if not absm and opt["r_clip"] > 0:
        out = np.clip(out, -opt["r_clip"], opt["r_clip"])      # 限幅（鼻底、唇下這種近水平面，深度差會被放大）
    return dict(field=out, halves=halves, colM=colM, colC=colC, xC=xC, mid=(Zm[okm], rM[okm]))


def field_at(field, dm, x, z):
    fx = (x - dm.xs[0]) / (dm.xs[1] - dm.xs[0]); fz = (z - dm.zs[0]) / (dm.zs[1] - dm.zs[0])
    j0 = np.clip(np.floor(fx).astype(int), 0, len(dm.xs) - 2); i0 = np.clip(np.floor(fz).astype(int), 0, len(dm.zs) - 2)
    ax, az = np.clip(fx - j0, 0, 1), np.clip(fz - i0, 0, 1)
    f = np.nan_to_num(field)
    return (1 - az) * ((1 - ax) * f[i0, j0] + ax * f[i0, j0 + 1]) + az * ((1 - ax) * f[i0 + 1, j0] + ax * f[i0 + 1, j0 + 1])


def deform(Vm, Hm, field, dm, opt, T=None):
    """殘差場套到模型網格：只動「最前面那層」附近（模型表面後 w_band mm 內線性漸弱），後腦不動"""
    x, y, z = Vm[:, 0], Vm[:, 1], Vm[:, 2]
    r = field_at(field, dm, x, z)
    hm = field_at(np.where(np.isfinite(Hm), Hm, -1e4), dm, x, z)
    w = np.clip(1 - (hm - y) / opt["w_band"], 0, 1)
    inside = (x > dm.xs[0]) & (x < dm.xs[-1]) & (z > dm.zs[0]) & (z < dm.zs[-1])
    w = np.where(inside & (hm > -1e3), w, 0)
    if T is not None:
        N = FM.vert_normals(Vm, T)
        wn = np.clip((N[:, 1] - opt["ny_lo"]) / 0.3, 0, 1)
        w = w * np.where(np.abs(x) > opt["ny_x"], wn, 1.0)        # 側邊（|x|>ny_x）只動朝前的面：耳朵、側頭不動；鼻底、下巴底照動
    V2 = Vm.copy(); V2[:, 1] += r * w
    return V2


def grid_mesh(field, dm, step=2):
    """絕對深度格 → 三角網格（abs 版本）"""
    xs, zs = dm.xs[::step], dm.zs[::step]
    Y = field[::step, ::step]
    idx = -np.ones(Y.shape, int); ok = np.isfinite(Y)
    idx[ok] = np.arange(ok.sum())
    X, Z = np.meshgrid(xs, zs)
    V = np.stack([X[ok], Y[ok], Z[ok]], 1)
    T = []
    a = idx[:-1, :-1]; b = idx[:-1, 1:]; c = idx[1:, :-1]; d = idx[1:, 1:]
    m = (a >= 0) & (b >= 0) & (c >= 0) & (d >= 0)
    T = np.concatenate([np.stack([a[m], c[m], b[m]], 1), np.stack([b[m], c[m], d[m]], 1)])
    return V, T


# ---------------------------------------------------------------------------------------------
# 3. 一顆頭（標準答案）／主角
# ---------------------------------------------------------------------------------------------
def measure_case(case, Vm, Tskin, mode, opt):
    t0 = time.time()
    dm = case["dm"]
    if mode == "gt":
        side_sil = G.silhouette_from_render(case["h"], "side")
    else:
        F.PH = FM.HERO; F._SIL.pop("side", None)
        side_sil = F.side_silhouette()
    if case.get("cam_mode") == "true":
        full = None; cams = case["cams"]; P = triangulate(case["lab"], cams)
    else:
        full = ba_points(case, side_sil)
        P = {n: full["X"][i] for i, n in enumerate(full["names"])}
        cams = full["cams"]
    zme = P["pg"][2] - 12 if "pg" in P else dm.zp - 125
    vs, us, fl = side_sil
    mid = side_midline(cams["side"], vs, us, fl, zme - 5, dm.zp + 60)
    cont = {}; info = {}
    zlo = zme; zhi = dm.zp + opt["top"] + 5
    for v, sd in (("q34L", "R"), ("q34R", "L")):
        A, inf = far_contour(case["imgs"][v], cams[v], Vm, Tskin, mode, zlo, zhi, bg=case.get("bg"))
        # 只留屬於這半臉的
        sg = 1 if sd == "R" else -1
        if len(A): A = A[sg * A[:, 1] > 0]
        cont[sd] = A; info[v] = dict(inf, n=int(len(A)), n_hair=int(A[:, 6].sum()) if len(A) else 0)
    return dict(mid=mid, cont=cont, pts=P, cams=cams, ba=full, info=info, t=time.time() - t0)


_MM = {}


def gt_model():
    if not _MM:
        H = G.load_head("m00")
        C = FM.ctx()
        dm = C["dm"]
        Hm = F.raster_depth(H["V"], H["T"], dm)
        _MM.update(V=H["V"], T=H["T"], skinT=H["skinT"], Hm=Hm)
    return _MM


def run_gt(heads, opt, modes=("res", "abs"), keep=False):
    M = gt_model()
    rows = {m: [] for m in modes}; keepd = {}
    for h in heads:
        case = FM.gt_case(h)
        meas = measure_case(case, M["V"], M["skinT"], "gt", opt)
        for mode in modes:
            net = build_network(meas, M["Hm"], case["dm"], opt, mode)
            if mode == "res":
                Vr, Tr = deform(M["V"], M["Hm"], net["field"], case["dm"], opt, M["T"]), M["T"]
            else:
                Vr, Tr = grid_mesh(net["field"], case["dm"])
            ev = FM.evaluate(Vr, Tr, case, label=KEY + "-" + mode)
            ev["n_cont"] = {k: v["n"] for k, v in meas["info"].items()}
            rows[mode].append(ev)
            if keep: keepd[(h, mode)] = dict(case=case, meas=meas, net=net, Vr=Vr, Tr=Tr, ev=ev)
            print("  %s %-3s 固定 %.2f/%.2f 中線 %.2f 面 中%.2f P90 %.2f RMS %.2f 偏%+.2f 涵蓋%.2f ‖ 模型 固定 %.2f/%.2f 中線 %.2f 面RMS %.2f  輪廓列 %s" % (
                h, mode, ev["fixed_med"], ev["fixed_p90"], ev["mid_rms"], ev["surf_med"], ev["surf_p90"], ev["surf_rms"], ev["surf_bias"], ev["cover"],
                ev["model_fixed_med"], ev["model_fixed_p90"], ev["model_mid_rms"], ev["model_surf_rms"], ev["n_cont"]), flush=True)
    return rows, keepd


def parse_opt(s):
    o = dict(DEF)
    for kv in (s or "").split(","):
        if "=" in kv:
            k, v = kv.split("="); o[k] = float(v) if k not in ("med_c",) else int(v)
    o["med_c"] = int(o["med_c"])
    return o


def cmd_sweep(a):
    """同一批量測（每顆頭只量一次）試多組參數：--opts "k=v,k=v;k=v" """
    st = a.get("set", "tune"); tag = a.get("tag", "sw")
    heads = {"tune": FM.HEADS_TUNE, "test": FM.HEADS_TEST, "all": FM.HEADS_TUNE + FM.HEADS_TEST}[st]
    modes = tuple(a.get("modes", "res").split(","))
    cfgs = [c for c in a.get("opts", "").split(";")]
    M = gt_model(); cache = []
    for h in heads:
        case = FM.gt_case(h); cache.append((case, measure_case(case, M["V"], M["skinT"], "gt", parse_opt(cfgs[0]))))
    allres = {}
    for c in cfgs:
        opt = parse_opt(c)
        for mode in modes:
            rows = []
            for case, meas in cache:
                net = build_network(meas, M["Hm"], case["dm"], opt, mode)
                if mode == "res": Vr, Tr = deform(M["V"], M["Hm"], net["field"], case["dm"], opt, M["T"]), M["T"]
                else: Vr, Tr = grid_mesh(net["field"], case["dm"])
                rows.append(FM.evaluate(Vr, Tr, case, label=c))
            s_ = FM.summarize(rows); allres[c + "|" + mode] = dict(summary=s_, rows=rows)
            print(FM.fmt_row(("%s|%s" % (c or "預設", mode))[:40], s_), flush=True)
    FM.jsave(allres, os.path.join(OUTD, "sweep_%s_%s.json" % (tag, st)))


def cmd_gt(a):
    st = a.get("set", "tune"); opt = parse_opt(a.get("opt")); tag = a.get("tag", "r00")
    heads = {"tune": FM.HEADS_TUNE, "test": FM.HEADS_TEST, "all": FM.HEADS_TUNE + FM.HEADS_TEST}[st]
    modes = tuple(a.get("modes", "res,abs").split(","))
    print("profile-network gt", st, tag, {k: v for k, v in opt.items() if DEF.get(k) != v} or "預設", flush=True)
    rows, _ = run_gt(heads, opt, modes)
    res = {}
    for m in modes:
        s = FM.summarize(rows[m]); res[m] = s
        print(FM.fmt_row(KEY + "-" + m, s))
    FM.jsave(dict(set=st, tag=tag, opt=opt, summary=res, rows=rows), os.path.join(OUTD, "gt_%s_%s.json" % (tag, st)))


def hero_model():
    Vh, Th = FM.hero_head_mesh()
    return Vh, Th


def cmd_hero(a):
    opt = parse_opt(a.get("opt"))
    case = FM.hero_case()
    Vh, Th = hero_model()
    dm = case["dm"]
    # 01-hero.glb（匯出版）跟點深度工具的模型座標（probe）有平移差（GLB 眼睛低約 12 mm）→ 用模型點對網格表面找平移 (dy, dz)
    names = [n for n in ("prn", "sn", "ls", "li", "pg", "nasion", "eye_in_R", "eye_in_L", "eye_out_R", "eye_out_L", "mouth_R", "mouth_L", "ala_R", "ala_L") if n in case["mp"]["points"]]
    XP = np.array([case["mp"]["points"][n]["xyz"] for n in names])
    best = None
    Hm0 = F.raster_depth(Vh, Th, dm)
    for dz in np.arange(-20, 20.01, 0.5):
        y = field_at(np.where(np.isfinite(Hm0), Hm0, -1e3), dm, XP[:, 0], XP[:, 2] - dz)
        dy = np.median(XP[:, 1] - y)
        e = np.median(np.abs(XP[:, 1] - y - dy))
        if best is None or e < best[0]: best = (e, dy, dz)
    e, dy, dz = best
    print("主角 GLB → 模型座標平移 dy %.2f dz %.2f（點到面殘差中位 %.2f mm）" % (dy, dz, e), flush=True)
    shift = np.array([0.0, dy, dz]); Vh = Vh + shift
    Hm = F.raster_depth(Vh, Th, dm)
    # 模型點 vs 主角網格對位檢查
    chk = {}
    for n in ("prn", "sn", "pg", "eye_in_R", "mouth_R"):
        if n in case["mp"]["points"]:
            X = np.array(case["mp"]["points"][n]["xyz"])
            chk[n] = round(float(field_at(np.where(np.isfinite(Hm), Hm, np.nan), dm, np.array([X[0]]), np.array([X[2]]))[0] - X[1]), 2)
    print("主角網格 vs 模型點（網格 Y − 點 Y，mm）", chk, flush=True)
    meas = measure_case(case, Vh, Th, "hero", opt)
    print("輪廓", meas["info"], "BA 側面相機", F.ypr(meas["cams"]["side"]["R"]), flush=True)
    net = build_network(meas, Hm, dm, opt, "res")
    V2 = deform(Vh, Hm, net["field"], dm, opt, Th)
    d = V2[:, 1] - Vh[:, 1]
    print("主角變形：|ΔY| 中位 %.2f P90 %.2f 最大 %.2f mm（動到的頂點 %d）" % (
        np.median(np.abs(d[d != 0])), np.quantile(np.abs(d[d != 0]), .9), np.abs(d).max(), int((d != 0).sum())), flush=True)
    rows = {sd: [dict(name=r["name"], z=r["z"], nx=r["nx"].tolist(), ny=r["ny"].tolist()) for r in hv["rows"]] for sd, hv in net["halves"].items()}
    FM.jsave(dict(check=chk, info=meas["info"], rows=rows, mid=[net["mid"][0].tolist(), net["mid"][1].tolist()],
                  pts={k: v.tolist() for k, v in meas["pts"].items()}), os.path.join(OUTD, "hero_net.json"))
    np.savez_compressed(os.path.join(OUTD, "hero_mesh.npz"), V=V2.astype(np.float32), T=Th.astype(np.int32), V0=Vh.astype(np.float32),
                        field=net["field"].astype(np.float32), xs=dm.xs, zs=dm.zs)
    # 給 face_skin_render.py（kind=ict）的 npz：V 公尺前的 mm、T、TP；眼睛一起放
    M = FM.read_glb(os.path.join(FM.HERO, "01-hero.glb"))
    eyes = [k for k in M if k.lower() in ("low-poly", "high-poly") or k.lower().endswith("eyes")]
    VV, TT, TP = [V2], [Th], ["face"] * len(Th)
    VV0 = [Vh]
    n0 = len(V2)
    for k in eyes:
        Ve, Te = M[k]; Ve = FM.gl_to_model(Ve) + shift
        VV.append(Ve); VV0.append(Ve); TT.append(Te + n0); TP += ["eyeR"] * len(Te); n0 += len(Ve)
    print("眼睛網格", eyes, flush=True)
    # face_skin_render.py 的 kind=ict 會把 V 加上 (主角 GLB 眼高 − 1597.5)；先扣掉平移回 GLB 座標，再補回這個差 → 跟正式主角同位置
    back = -shift + np.array([0, 0, 1597.5 - float(a.get("eye_z", 1585.442))])
    for nm, VVx in (("hero_skin_pn.npz", VV), ("hero_skin_orig.npz", VV0)):
        np.savez_compressed(os.path.join(OUTD, nm), V=(np.vstack(VVx) + back).astype(np.float32), T=np.vstack(TT).astype(np.int32), TP=np.array(TP))
    FM.write_obj(os.path.join(OUTD, "hero_head_pn.obj"), V2, Th)


def main():
    cmd = sys.argv[1]
    a = {}
    it = iter(sys.argv[2:])
    for k in it:
        if k.startswith("--"): a[k[2:]] = next(it)
    os.makedirs(OUTD, exist_ok=True)
    if cmd == "gt": cmd_gt(a)
    elif cmd == "hero": cmd_hero(a)
    elif cmd == "sweep": cmd_sweep(a)
    elif cmd == "figs":
        import importlib.util
        sp = importlib.util.spec_from_file_location("pnfig", os.path.join(os.path.dirname(os.path.abspath(__file__)), "face_more_profile-network_fig.py"))
        mod = importlib.util.module_from_spec(sp); sp.loader.exec_module(mod); mod.main(a, sys.modules[__name__])
    else:
        raise SystemExit("未知指令 " + cmd)


if __name__ == "__main__":
    main()
