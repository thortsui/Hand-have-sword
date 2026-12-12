# 主角臉部建模新方法 key=harmonic-transfer：調和映射（圓盤參數化）＋特徵點 TPS 校正 → 把 ICT 拓樸的結果轉成 MPFB 拓樸（2026-12-12，Claude）
#   地理對應：地圖投影＋橡皮膜校正（rubber-sheeting）。兩張不同測繪系統的「地圖」（ICT 網格、MPFB 網格）各自投影到同一個圓盤
#            （調和映射＝保持「鄰點平均」的投影，像等角投影一樣不會摺疊），再用約 20 個同名特徵點（控制點）做 2D 薄板樣條校正，
#            讓兩張圖的參數域對齊；最後 MPFB 每個頂點到 ICT 圖上「同一經緯度」取樣 3D 位置。
#   步驟：
#     0. MPFB 頭先用同名點 3D TPS 粗對到 ICT 結果（只當起點，臉部位置之後全部換掉）。
#     1. 兩邊用同一個 3D 範圍切臉部圓盤：耳屏前 6 mm、鼻根上 40 mm、me 下 25 mm；正面看不到的內面（嘴巴裡、眼瞼內緣、鼻孔）拿掉；
#        取含鼻尖的最大連通塊。內部的洞（眼、嘴、鼻孔）加中心點扇形補起來（只為了參數化，取樣時不用）。
#     2. 外邊界依弧長對到單位圓（起點＝下巴正下方、方向統一），內部解平均值座標（Floater mean-value，權重恆正 → 保證不摺疊）的調和映射。
#     3. 同名點（眼角、嘴角、唇峰、鼻翼、sn、鼻根、鼻尖、me、口裂、中線半標點）在兩個圓盤上的位置 → 2D TPS（邊界 24 點固定）把 MPFB 圓盤校正到 ICT 圓盤。
#     4. MPFB 圓盤頂點在 ICT 圓盤找所在三角形，重心座標取 ICT 3D 位置；落在補洞區的改用最近點。
#     5. 臉外圍（頭、耳、脖子）：用（同名點＋圓盤頂點對應）3D TPS 推，再把離 ICT 表面 < 10 mm、法線一致的頂點貼上 ICT 表面（耳朵、頭殼形狀）。
#        嘴巴內、眼瞼內緣等看不到的頂點只跟著 TPS 推。
#   驗證：把 ict3dmm 在 v01～v04（FM_CAM=ba）的結果轉成 MPFB 拓樸重新評分，轉換損失（轉後 − 轉前）目標 < 0.3 mm；
#         對照組＝「TPS 粗對＋最近點投影」（不做參數化）。
#   用法（DGX face-more 容器）：
#     python -X utf8 /fm/src/face_more_harmonic-transfer.py gt [--src out/inner-datum/ict] [--heads v01,...] [--var ba]
#     python -X utf8 /fm/src/face_more_harmonic-transfer.py hero
import os, sys, json, math, time
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import spsolve
from scipy.interpolate import RBFInterpolator
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
KEY = "harmonic-transfer"
if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] in ("figs", "skin"):
    M = F = G = None            # 本機畫圖不需要標準答案環境
else:
    import face_more_gt as M          # noqa: E402
    F, G = M.F, M.G
    OUT = os.path.join(M.FM, "out", KEY)

ICT_LMK = dict(eye_out_R=36, eye_in_R=39, eye_in_L=42, eye_out_L=45, mouth_R=48, mouth_L=54, lip_peak_R=50, lip_peak_L=52,
               ala_R=31, ala_L=35, tragus_R=0, tragus_L=16, sn=33, nasion=27, prn=30, me=8)
ICT_EAR = dict(ear_bot_R=7447, ear_bot_L=6720)
# 2D 校正用（圓盤內）：tragus／ear_bot 在圓盤外，不用
DISC_LM = ["eye_out_R", "eye_in_R", "eye_in_L", "eye_out_L", "mouth_R", "mouth_L", "ala_R", "ala_L", "sn", "nasion", "prn", "me", "sto"]
EAR_X = 60.0                # |x| > 60 mm 而且在下巴以上＝耳朵區
SNAP_D = 10.0               # 外圍貼面距離上限（mm）
SEMI = ["g", "ls", "li", "sl", "pg"]           # 中線半標點：MPFB 有名字，ICT 端用 3D 粗對後的最近點


def ict_basis():
    D = np.load(os.path.join(M.FM, "ict_basis.npz"))
    return dict(T=D["T"], TP=D["TP"], lm=D["lm"])


def ict_points(V, lm):
    P = {n: V[np.atleast_1d(lm[k])].mean(0) for n, k in ICT_LMK.items()}
    for n, k in ICT_EAR.items(): P[n] = V[k]
    P["sto"] = 0.5 * (V[np.atleast_1d(lm[62])].mean(0) + V[np.atleast_1d(lm[66])].mean(0))
    return P


def compact(V, T):
    used = np.unique(T); rm = -np.ones(len(V), int); rm[used] = np.arange(len(used))
    return V[used], rm[T], used


def tps3(src, dst, sm=0.0):
    f = RBFInterpolator(src, dst - src, kernel="thin_plate_spline", smoothing=sm, degree=1)
    return lambda X: X + f(X)


def vnormals(V, T):
    return M.vert_normals(V, T)


def front_hidden(V, T, thr=3.0, step=0.5):
    """正面（+Y）看不到的頂點：同一個 (x,z) 格最前面的 Y 比它前面 thr mm 以上"""
    x0, z0 = V[:, 0].min() - 1, V[:, 2].min() - 1
    nx = int((V[:, 0].max() + 1 - x0) / step) + 2; nz = int((V[:, 2].max() + 1 - z0) / step) + 2

    class DM: pass
    dm = DM(); dm.xs = x0 + step * np.arange(nx); dm.zs = z0 + step * np.arange(nz); dm.Y = np.zeros((nz, nx))
    D = F.raster_depth(V, T, dm)
    yf = M.sample_grid(D, dm, V[:, 0], V[:, 2])
    # 格子最大值鄰域（陡坡容錯）：取 3×3 最大
    return np.isfinite(yf) & (yf - V[:, 1] > thr)


def components(T, nv):
    from scipy.sparse.csgraph import connected_components
    E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    A = sparse.coo_matrix((np.ones(len(E)), (E[:, 0], E[:, 1])), shape=(nv, nv))
    return connected_components(A, directed=False)[1]


def boundary_loops(T):
    """回傳邊界環（頂點序列 list），依長度排序前先不排"""
    E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    key = np.sort(E, 1)
    u, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    bd = E[cnt[inv] == 1]                       # 有向邊（保持三角形方向）
    nxt = {}
    for a, b in bd: nxt.setdefault(a, []).append(b)
    loops, seen = [], set()
    for a0 in list(nxt.keys()):
        if a0 in seen: continue
        L = [a0]; seen.add(a0); a = a0
        while True:
            bs = [b for b in nxt.get(a, []) if b not in seen or b == a0]
            if not bs: break
            b = bs[0]
            if b == a0: break
            L.append(b); seen.add(b); a = b
        if len(L) >= 3: loops.append(L)
    return loops


HOLE = os.environ.get("HT_HOLE", "closest")           # 落洞頂點：closest（最近點，預設）／idw（跟鄰點位移；試過：翻面沒少、固定點 P90 損失 0.40→1.26）
RIM = os.environ.get("HT_RIM", "0") == "1"            # 開口邊緣（眼、嘴）環對應當控制點（試過：主角翻面 815→1642，變差，預設關）
BACK_NY = float(os.environ.get("HT_BACK", "-2"))      # 法線 Y 分量小於這個（背向）的三角形不放進圓盤（試過 0.0：主角翻面 998→815，但驗收組損失 P90 變大 0.40→1.02，預設關＝-2）
YT, ZB = 6.0, 25.0          # 圓盤範圍：耳屏前 YT mm、me 下 ZB mm


def disc_select(V, T, P, keep_tri=None):
    """臉部圓盤：所有頂點在範圍內＋看得到的三角形，最大（含鼻尖）連通塊。P＝這個網格的同名點（模型座標）"""
    yt = 0.5 * (P["tragus_R"][1] + P["tragus_L"][1])
    zt = P["nasion"][2] + 40.0 + (P["nasion"][2] - P["me"][2]) * 0.0
    zb = P["me"][2] - ZB
    hid = front_hidden(V, T)
    inr = (V[:, 1] > yt + YT) & (V[:, 2] < zt) & (V[:, 2] > zb) & ~hid
    tm = inr[T].all(1)
    # 背向的面（眼瞼緣、鼻孔緣、唇內緣往內捲的那一圈）也拿掉：樣本落在這些捲回去的面上，三角形會翻面
    fnv = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]); fnv /= np.maximum(np.linalg.norm(fnv, axis=1, keepdims=True), 1e-12)
    cz = V[T].mean(1)
    tm &= ~((fnv[:, 1] < BACK_NY) & (cz[:, 2] > P["me"][2] + 15) & (np.abs(cz[:, 0]) < 45))
    if keep_tri is not None: tm &= keep_tri
    Ts = T[tm]
    lab = components(Ts, len(V))
    ip = int(np.argmin(np.linalg.norm(V - P["prn"], axis=1)))
    used = np.zeros(len(V), bool); used[np.unique(Ts)] = True
    if not used[ip]:
        cand = np.flatnonzero(used); ip = cand[np.argmin(np.linalg.norm(V[cand] - P["prn"], axis=1))]
    Ts = Ts[lab[Ts[:, 0]] == lab[ip]]
    return Ts, hid


def mvc_param(V, T, bstart_pt):
    """平均值座標調和映射到單位圓盤。回傳 uv（全部頂點，不在圓盤的是 nan）、補洞後的 (V2, T2, ncap)"""
    Vd, Td, used = compact(V, T)
    loops = boundary_loops(Td)
    L3 = [sum(np.linalg.norm(Vd[l] - np.roll(Vd[l], -1, 0), axis=1)) for l in loops]
    io = int(np.argmax(L3)); outer = loops[io]
    # 補洞：其他環加中心點扇形
    Vx = [Vd]; Tx = [Td]; nv = len(Vd); caps = []
    for k, l in enumerate(loops):
        if k == io: continue
        c = Vd[l].mean(0); Vx.append(c[None]); ci = nv; nv += 1
        l2 = np.array(l)
        Tx.append(np.stack([l2[::-1], np.roll(l2[::-1], -1), np.full(len(l2), ci)], 1)); caps.append(ci)
    V2 = np.vstack(Vx); T2 = np.vstack(Tx)
    ncap_tri = len(T2) - len(Td)
    # 外邊界弧長 → 單位圓；起點＝最接近 bstart_pt（下巴正下方）的邊界點；方向：正面 (x,z) 逆時針
    ol = np.array(outer)
    P2 = V2[ol][:, [0, 2]]
    area = 0.5 * np.sum(P2[:, 0] * np.roll(P2[:, 1], -1) - np.roll(P2[:, 0], -1) * P2[:, 1])
    if area < 0: ol = ol[::-1]
    s0 = int(np.argmin(np.linalg.norm(V2[ol] - bstart_pt, axis=1))); ol = np.roll(ol, -s0)
    seg = np.linalg.norm(V2[ol] - np.roll(V2[ol], -1, 0), axis=1)
    th = -np.pi / 2 + 2 * np.pi * np.r_[0, np.cumsum(seg)[:-1]] / seg.sum()
    # 平均值座標權重 w_ij = (tan(α/2)+tan(β/2))/|e_ij|（α、β＝在 i 點、邊 ij 兩側三角形的角）
    n = len(V2)
    I, J, W = [], [], []
    for a, b, c in ((0, 1, 2), (1, 2, 0), (2, 0, 1)):
        i, j, k = T2[:, a], T2[:, b], T2[:, c]
        e1 = V2[j] - V2[i]; e2 = V2[k] - V2[i]
        l1 = np.linalg.norm(e1, axis=1); l2 = np.linalg.norm(e2, axis=1)
        ang = np.arccos(np.clip((e1 * e2).sum(1) / np.maximum(l1 * l2, 1e-12), -1, 1))
        t = np.tan(ang / 2)
        I += [i, i]; J += [j, k]; W += [t / np.maximum(l1, 1e-9), t / np.maximum(l2, 1e-9)]
    I = np.concatenate(I); J = np.concatenate(J); W = np.concatenate(W)
    A = sparse.coo_matrix((W, (I, J)), shape=(n, n)).tocsr()
    A.sum_duplicates()
    isb = np.zeros(n, bool); isb[ol] = True
    ub = np.stack([np.cos(th), np.sin(th)], 1)
    inn = np.flatnonzero(~isb)
    deg = np.asarray(A.sum(1)).ravel()
    L = sparse.diags(deg) - A
    Lii = L[inn][:, inn].tocsc(); Lib = L[inn][:, ol]
    uv = np.zeros((n, 2)); uv[ol] = ub
    for d in range(2):
        uv[inn, d] = spsolve(Lii, -Lib @ ub[:, d])
    full = np.full((len(V), 2), np.nan); full[used] = uv[:len(Vd)]
    if os.environ.get("HT_DEBUG"):
        print("   圓盤：頂點 %d 三角 %d 環 %s 外環 %d nan %d" % (len(Vd), len(Td), sorted(len(l) for l in loops)[-8:], len(ol), int(np.isnan(uv).any(1).sum())))
    um = np.zeros(len(V), bool); um[used] = True
    inner_loops = [used[np.array(l)] for k, l in enumerate(loops) if k != io]
    return dict(uv=full, uv2=uv, V2=V2, T2=T2, ncap=ncap_tri, used=um, outer=ol, nflip=int(flips(uv, T2)), loops=inner_loops)


def rim_controls(Rm, Wm, Ri, Vi, anchor, n=16):
    """開口邊緣（眼、嘴）對應：兩邊各找離 anchor（開口中心）最近的洞環，從離 anchor["start"]（眼尾／右嘴角）最近的點開始，
    依 3D 弧長等分 n 點、方向統一（uv 逆時針）→ 回傳 (MPFB uv 點, ICT uv 點)。沒找到就回空。"""
    out = []
    for R, V in ((Rm, Wm), (Ri, Vi)):
        best = None
        for l in R["loops"]:
            d = np.linalg.norm(V[l].mean(0) - anchor["c"])
            if best is None or d < best[0]: best = (d, l)
        if best is None or best[0] > anchor["r"]: return None
        l = np.array(best[1]); P = R["uv"][l]
        area = 0.5 * np.sum(P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1])
        if area < 0: l = l[::-1]
        l = np.roll(l, -int(np.argmin(np.linalg.norm(V[l] - anchor["start"], axis=1))))
        X = V[np.r_[l, l[:1]]]; seg = np.linalg.norm(np.diff(X, axis=0), axis=1); cs = np.r_[0, np.cumsum(seg)]
        tt = np.linspace(0, cs[-1], n, endpoint=False)
        U = R["uv"][np.r_[l, l[:1]]]
        out.append(np.stack([np.interp(tt, cs, U[:, 0]), np.interp(tt, cs, U[:, 1])], 1))
    return out


def flips(uv, T):
    a = uv[T[:, 1]] - uv[T[:, 0]]; b = uv[T[:, 2]] - uv[T[:, 0]]
    s = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    return min((s < 0).sum(), (s > 0).sum())


def locate(uvT, T, q, k=24):
    """q 在 2D 三角網（uvT 頂點、T）裡的三角形與重心座標；找不到回 -1"""
    cen = uvT[T].mean(1)
    tree = cKDTree(cen)
    _, cand = tree.query(q, k=min(k, len(T)))
    out_t = -np.ones(len(q), int); out_b = np.zeros((len(q), 3))
    best = np.full(len(q), -np.inf)
    for j in range(cand.shape[1]):
        t = cand[:, j]; A = uvT[T[t, 0]]; B = uvT[T[t, 1]]; C = uvT[T[t, 2]]
        v0 = B - A; v1 = C - A; v2 = q - A
        den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
        den = np.where(np.abs(den) < 1e-14, 1e-14, den)
        b1 = (v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den
        b2 = (v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den
        b0 = 1 - b1 - b2
        mn = np.minimum(np.minimum(b0, b1), b2)
        upd = mn > best
        best[upd] = mn[upd]; out_t[upd] = t[upd]; out_b[upd] = np.stack([b0, b1, b2], 1)[upd]
    out_t[best < -1e-3] = -1
    return out_t, out_b


def closest_on_mesh(V, T, Q, k=12):
    """Q 每點到網格的最近點（近似：最近 k 個三角形重心候選，精確點－三角形距離）"""
    cen = V[T].mean(1); tree = cKDTree(cen)
    _, cand = tree.query(Q, k=k)
    best = np.full(len(Q), np.inf); bp = Q.copy(); bt = np.zeros(len(Q), int)
    for j in range(k):
        t = cand[:, j]
        p = _pt_tri(Q, V[T[t, 0]], V[T[t, 1]], V[T[t, 2]])
        d = np.linalg.norm(p - Q, axis=1)
        u = d < best; best[u] = d[u]; bp[u] = p[u]; bt[u] = t[u]
    return bp, best, bt


def _pt_tri(P, A, B, C):
    # Ericson 最近點（向量化）
    ab = B - A; ac = C - A; ap = P - A
    d1 = (ab * ap).sum(1); d2 = (ac * ap).sum(1)
    bp_ = P - B; d3 = (ab * bp_).sum(1); d4 = (ac * bp_).sum(1)
    cp = P - C; d5 = (ab * cp).sum(1); d6 = (ac * cp).sum(1)
    va = d3 * d6 - d5 * d4; vb = d5 * d2 - d1 * d6; vc = d1 * d4 - d3 * d2
    den = np.where(np.abs(va + vb + vc) < 1e-18, 1e-18, va + vb + vc)
    v = vb / den; w = vc / den
    R = A + ab * v[:, None] + ac * w[:, None]
    # 區域判斷
    m = (d1 <= 0) & (d2 <= 0); R[m] = A[m]
    m = (d3 >= 0) & (d4 <= d3); R[m] = B[m]
    m = (d6 >= 0) & (d5 <= d6); R[m] = C[m]
    m = (vc <= 0) & (d1 >= 0) & (d3 <= 0) & ~((d1 <= 0) & (d2 <= 0)) & ~((d3 >= 0) & (d4 <= d3))
    t = d1 / np.where(np.abs(d1 - d3) < 1e-18, 1e-18, d1 - d3); R[m] = (A + ab * t[:, None])[m]
    m = (vb <= 0) & (d2 >= 0) & (d6 <= 0) & ~((d1 <= 0) & (d2 <= 0)) & ~((d6 >= 0) & (d5 <= d6))
    t = d2 / np.where(np.abs(d2 - d6) < 1e-18, 1e-18, d2 - d6); R[m] = (A + ac * t[:, None])[m]
    m = (va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0) & ~((d3 >= 0) & (d4 <= d3)) & ~((d6 >= 0) & (d5 <= d6))
    t = (d4 - d3) / np.where(np.abs((d4 - d3) + (d5 - d6)) < 1e-18, 1e-18, (d4 - d3) + (d5 - d6)); R[m] = (B + (C - B) * t[:, None])[m]
    return R


def mpfb_points(Vh, mp):
    """MPFB 同名點 → 最近頂點編號"""
    tree = cKDTree(Vh)
    return {n: int(tree.query(np.array(p["xyz"]))[1]) for n, p in mp["points"].items()}


def weld(V, T):
    """GLB 的頂點在 UV 接縫處是分開的 → 依位置焊接（參數化需要連通的曲面，接縫會變成假的邊界）"""
    _, first, inv = np.unique(np.round(V, 4), axis=0, return_index=True, return_inverse=True)
    inv = inv.ravel(); Tw = inv[T]
    Tw = Tw[(Tw[:, 0] != Tw[:, 1]) & (Tw[:, 1] != Tw[:, 2]) & (Tw[:, 0] != Tw[:, 2])]
    return V[first], Tw, inv


def transfer(Vi, Ti_face, TPi, lm, Vm, Tm, mp_idx, mode="harmonic", verbose=True):
    """Vi＝ICT 結果（模型座標）、Ti_face＝ICT 皮膚三角形（face+head）、Vm/Tm＝MPFB 頭（已粗對到同一座標）、mp_idx＝MPFB 同名點頂點。
    回傳 Vnew（MPFB 拓樸，跟輸入同樣的頂點順序）、info（info 裡的網格是焊接後的：Tw、W0、uv）"""
    Vw, Tw, inv = weld(Vm, Tm)
    Vn_w, info = _transfer(Vi, Ti_face, TPi, lm, Vw, Tw, {n: int(inv[j]) for n, j in mp_idx.items()}, mode)
    info["Tw"] = Tw; info["inv"] = inv; info["nweld"] = len(Vm) - len(Vw)
    return Vn_w[inv], info


def _transfer(Vi, Ti_face, TPi, lm, Vm, Tm, mp_idx, mode="harmonic"):
    Pi = ict_points(Vi, lm)
    names = [n for n in list(ICT_LMK) + list(ICT_EAR) + ["sto"] if n in mp_idx]
    # 0. 3D TPS 粗對 MPFB → ICT
    src = np.array([Vm[mp_idx[n]] for n in names]); dst = np.array([Pi[n] for n in names])
    W0 = tps3(src, dst, sm=1.0)(Vm)
    Pm = {n: W0[mp_idx[n]] for n in mp_idx}
    info = dict(names=names)
    if mode == "closest":
        bp, d, _ = closest_on_mesh(Vi, Ti_face, W0)
        Nm = vnormals(W0, Tm);
        return bp, dict(info, mode="closest")
    # 1. 圓盤（兩邊用 ICT 的同名點定範圍）
    Ti_d, hid_i = disc_select(Vi, Ti_face, Pi)
    Tm_d, hid_m = disc_select(W0, Tm, Pi)
    bot = Pi["me"] + np.array([0, -5.0, -12.0])
    Ri = mvc_param(Vi, Ti_d, bot); Rm = mvc_param(W0, Tm_d, bot)
    info.update(ict_disc_v=int(Ri["used"].sum()), mpfb_disc_v=int(Rm["used"].sum()), flips_ict=Ri["nflip"], flips_mpfb=Rm["nflip"])
    # 2. 同名點在兩個圓盤上的位置
    def uv_of(R, V, X):
        cand = np.flatnonzero(R["used"]); j = cand[np.argmin(np.linalg.norm(V[cand] - X, axis=1))]
        return R["uv"][j]
    ctrl_m, ctrl_i, used_names = [], [], []
    for n in DISC_LM:
        if n not in Pi or n not in Pm: continue
        ctrl_m.append(uv_of(Rm, W0, Pm[n])); ctrl_i.append(uv_of(Ri, Vi, Pi[n])); used_names.append(n)
    # 中線半標點：MPFB 有名字；ICT 端＝粗對後最近的 ICT 圓盤點
    ci = np.flatnonzero(Ri["used"]); ti = cKDTree(Vi[ci])
    for n in SEMI:
        if n not in Pm: continue
        j = ci[ti.query(Pm[n])[1]]
        ctrl_m.append(uv_of(Rm, W0, Pm[n])); ctrl_i.append(Ri["uv"][j]); used_names.append(n)
    # 開口邊緣對應（眼、嘴）：只用點對齊時，MPFB 的眼瞼緣、唇緣會落在 ICT 捲進去的面或洞裡 → 三角形翻面
    rims = 0
    if RIM:
        for nm, c_, st in (("eyeR", 0.5 * (Pi["eye_in_R"] + Pi["eye_out_R"]), Pi["eye_out_R"]), ("eyeL", 0.5 * (Pi["eye_in_L"] + Pi["eye_out_L"]), Pi["eye_out_L"]),
                           ("mouth", 0.5 * (Pi["mouth_R"] + Pi["mouth_L"]), Pi["mouth_R"])):
            rc = rim_controls(Rm, W0, Ri, Vi, dict(c=c_, start=st, r=12.0))
            if rc is None: continue
            ctrl_m += list(rc[0]); ctrl_i += list(rc[1]); used_names += ["%s_rim%d" % (nm, k) for k in range(len(rc[0]))]; rims += 1
    info["rims"] = rims
    # 邊界固定 24 點
    th = np.linspace(-np.pi / 2, 1.5 * np.pi, 24, endpoint=False)
    bd = np.stack([np.cos(th), np.sin(th)], 1)
    S = np.vstack([np.array(ctrl_m), bd]); D = np.vstack([np.array(ctrl_i), bd])
    f2 = RBFInterpolator(S, D - S, kernel="thin_plate_spline", smoothing=1e-5, degree=1)
    md = np.flatnonzero(Rm["used"])
    q = Rm["uv"][md] + f2(Rm["uv"][md])
    info["lm_uv_resid_before"] = float(np.median(np.linalg.norm(np.array(ctrl_m) - np.array(ctrl_i), axis=1)))
    # 3. 取樣：只用 ICT 真三角形（補洞的扇形不算）
    Tlive = Ri["T2"][:len(Ri["T2"]) - Ri["ncap"]]
    t, b = locate(Ri["uv2"], Tlive, q)
    Vnew = W0.copy()
    ok = t >= 0
    X = (Ri["V2"][Tlive[t[ok]]] * b[ok][:, :, None]).sum(1)
    Vnew[md[ok]] = X
    # 落在洞裡的：最近點
    if (~ok).any() and HOLE == "closest":
        # 落在洞裡（眼瞼緣、唇緣、鼻孔邊）：投影到 ICT 圓盤最近點（眼角、嘴角就在洞緣上，這樣固定點最準）
        bp, _, _ = closest_on_mesh(Vi, Ti_d, W0[md[~ok]]); Vnew[md[~ok]] = bp
    elif (~ok).any():
        # 選項 HT_HOLE=idw：落在洞裡（眼瞼緣、唇緣、鼻孔邊；兩邊洞的大小不同）：跟著附近有取樣到的頂點位移走（反距離加權 8 鄰點），不用最近點（最近點會跳到鼻翼側面、造成摺疊）
        mo = md[ok]; dsp = Vnew[mo] - W0[mo]
        dd_, jj = cKDTree(W0[mo]).query(W0[md[~ok]], k=8)
        ww = 1.0 / np.maximum(dd_, 0.5) ** 2
        Vnew[md[~ok]] = W0[md[~ok]] + (ww[:, :, None] * dsp[jj]).sum(1) / ww.sum(1)[:, None]
    info.update(sampled=int(ok.sum()), in_hole=int((~ok).sum()))
    # 4. 外圍：3D TPS（同名點＋圓盤對應抽樣）→ 外表面頂點貼 ICT
    rng = np.random.default_rng(0)
    ss = rng.choice(md, min(500, len(md)), replace=False)
    src2 = np.vstack([W0[[mp_idx[n] for n in names]], W0[ss]]); dst2 = np.vstack([np.array([Pi[n] for n in names]), Vnew[ss]])
    W1 = tps3(src2, dst2, sm=2.0)(W0)
    out = np.ones(len(W0), bool); out[md] = False
    Vnew[out] = W1[out]
    ear = (np.abs(W1[:, 0]) > EAR_X) & (W1[:, 2] > Pi["me"][2] + 20)       # 耳朵（不是圓盤、兩邊拓樸差太多）：只跟 TPS，不貼面
    # 看不到的內面（鼻孔裡、唇內緣、眼瞼內緣）：不貼面，跟著附近圓盤頂點的位移走（反距離加權 8 鄰點）→ 保留 MPFB 自己的內面形狀
    hid_in = hid_m & (cKDTree(W0[md]).query(W0)[0] < 15.0)     # 只算臉附近的內面（後腦從正面也看不到，不算）
    near = out & hid_in
    if near.any():
        dsp = Vnew[md] - W0[md]
        dd_, jj = cKDTree(W0[md]).query(W0[near], k=8)
        ww = 1.0 / np.maximum(dd_, 0.5) ** 2
        Vnew[near] = W0[near] + (ww[:, :, None] * dsp[jj]).sum(1) / ww.sum(1)[:, None]
    ext = out & ~ear & ~hid_in  # 其餘外圍（頭、脖子、下顎邊）貼 ICT 表面（法線要一致）
    bp, d, bt = closest_on_mesh(Vi, Ti_face, Vnew[ext])
    Nm = vnormals(Vnew, Tm)[ext]
    fi = np.cross(Vi[Ti_face[bt, 1]] - Vi[Ti_face[bt, 0]], Vi[Ti_face[bt, 2]] - Vi[Ti_face[bt, 0]])
    fi /= np.maximum(np.linalg.norm(fi, axis=1, keepdims=True), 1e-12)
    cosn = (Nm * fi).sum(1)
    wgt = np.clip((SNAP_D - d) / 4.0, 0, 1) * np.clip((cosn - 0.2) / 0.3, 0, 1)
    e = np.flatnonzero(ext)
    Vnew[e] = Vnew[e] + wgt[:, None] * (bp - Vnew[e])
    info.update(ext_snapped=int((wgt > 0.99).sum()), ext_total=int(ext.sum()))
    def fnorm(X):
        n_ = np.cross(X[Tm[:, 1]] - X[Tm[:, 0]], X[Tm[:, 2]] - X[Tm[:, 0]]); return n_ / np.maximum(np.linalg.norm(n_, axis=1, keepdims=True), 1e-12)
    fl = (fnorm(Vnew) * fnorm(W0)).sum(1) < 0
    info["flip3d"] = int(fl.sum())
    cat = np.full(len(W0), "ext", object); cat[md[ok]] = "disc"; cat[md[~ok]] = "hole"; cat[out & hid_in] = "inner"; cat[ear & out] = "ear"
    tc = np.array(["+".join(sorted(set(cat[t]))) for t in Tm[fl]])
    u_, c_ = np.unique(tc, return_counts=True)
    info["flip_cat"] = dict(zip(u_.tolist(), c_.tolist()))
    if os.environ.get("HT_DEBUG"): print("翻面分類", info["flip_cat"], "；圓盤內翻面 z 範圍", np.percentile(W0[Tm[fl]].mean(1)[:, 2] - Pi["prn"][2], [5, 50, 95]).round(1))
    info["disc_mpfb"] = Rm; info["disc_ict"] = Ri; info["W0"] = W0; info["q"] = q; info["md"] = md
    info["ctrl"] = dict(m=np.array(ctrl_m), i=np.array(ctrl_i), names=used_names)
    return Vnew, info


# ---------------------------------------------------------------------------------------------
# 標準答案驗證
# ---------------------------------------------------------------------------------------------
def mpfb_in_model(C):
    """主角 MPFB 頭（主角座標）→ 用同名點 3D TPS 推到 GT 模型 m00 座標（只當拓樸起點）"""
    Vh, Th = M.hero_head_mesh()
    hmp = json.load(open(os.path.join(M.HERO, "model_points.json"), encoding="utf-8"))
    idx = mpfb_points(Vh, hmp)
    common = [n for n in idx if n in C["mp"]["points"] and not n.startswith("pupil")]
    src = np.array([Vh[idx[n]] for n in common]); dst = np.array([C["mp"]["points"][n]["xyz"] for n in common])
    Vg = tps3(src, dst, sm=5.0)(Vh)
    return Vg, Th, idx


def with_eyes(Vn, Tm, Vi, Ti, TPi):
    """評分用：MPFB 皮膚＋ICT 眼球＋「口腔袋」（遊戲裡眼球、口腔／牙齒本來就是獨立物件；MPFB 身體網格的嘴是開口）。
    口腔袋＝ICT 嘴唇區（嘴角寬、sn 到 me+8）的皮膚三角形整片往後退 4 mm → 只會從 MPFB 的嘴縫露出來，不會蓋過 MPFB 表面。"""
    eT = Ti[(TPi == "eyeL") | (TPi == "eyeR")]
    sk = Ti[(TPi == "face") | (TPi == "head")]
    P = ict_points(Vi, ict_basis()["lm"])
    Vc = Vi[sk].mean(1)
    box = (np.abs(Vc[:, 0]) < abs(P["mouth_R"][0] - P["mouth_L"][0]) / 2 + 3) & (Vc[:, 2] < P["sn"][2]) & (Vc[:, 2] > P["me"][2] + 8) & (Vc[:, 1] > P["mouth_R"][1] - 15)
    mT = sk[box]
    Vb = Vi.copy(); Vb[:, 1] -= 4.0
    n0 = len(Vn); n1 = n0 + len(Vi)
    return np.vstack([Vn, Vi, Vb]), np.vstack([Tm, eT + n0, mT + n1])


def cmd_gt(a):
    import importlib
    ID = importlib.import_module("face_more_inner-datum")
    heads = a.get("heads", ",".join(M.HEADS_TEST)).split(",")
    if a.get("ears") == "snap":
        global EAR_X; EAR_X = 1e9
    var = a.get("var", "ba")
    srcdir = os.path.join(M.FM, a.get("src", "out/inner-datum/ict"))
    B = ict_basis(); lm = B["lm"]
    C = M.ctx()
    Vg, Tm, idx = mpfb_in_model(C)
    rows = {"ict": [], "harmonic": [], "closest": []}; infos = []
    os.makedirs(OUT, exist_ok=True)
    for h in heads:
        case = ID.get_case(h)
        if var != "ba":
            case["cams"] = ID.load_cams(h, var)
        D = np.load(os.path.join(srcdir, "%s_%s.npz" % (h, var)))
        Vi, Ti, TPi = D["V"].astype(float), D["T"], D["TP"]
        skin = (TPi == "face") | (TPi == "head")
        r0 = M.evaluate(Vi, Ti, case, "ict"); rows["ict"].append(r0)
        t0 = time.time()
        Vn, info = transfer(Vi, Ti[skin], TPi, lm, Vg, Tm, idx, "harmonic")
        Ve, Te = with_eyes(Vn, Tm, Vi, Ti, TPi)
        r1 = M.evaluate(Ve, Te, case, "harmonic"); rows["harmonic"].append(r1)
        Vc, _ = transfer(Vi, Ti[skin], TPi, lm, Vg, Tm, idx, "closest")
        Vce, Tce = with_eyes(Vc, Tm, Vi, Ti, TPi)
        r2 = M.evaluate(Vce, Tce, case, "closest"); rows["closest"].append(r2)
        # 頂點層級：轉後 MPFB 頂點到 ICT 表面距離（臉部圓盤）
        md = info["md"]
        _, dd, _ = closest_on_mesh(Vi, Ti[skin], Vn[np.isin(info["inv"], md)])
        ii = {k: v for k, v in info.items() if not isinstance(v, (dict, np.ndarray)) or k == "ctrl"}
        ii.pop("ctrl", None)
        ii.update(head=h, disc_dist_med=float(np.median(dd)), disc_dist_p99=float(np.quantile(dd, .99)), sec=round(time.time() - t0, 1))
        infos.append(ii)
        print("  %s ICT 固 %.2f/%.2f 中 %.2f 面 %.2f/%.2f | 調和 固 %.2f/%.2f 中 %.2f 面 %.2f/%.2f | 最近點 固 %.2f/%.2f 中 %.2f 面 %.2f/%.2f | %s" % (
            h, r0["fixed_med"], r0["fixed_p90"], r0["mid_rms"], r0["surf_med"], r0["surf_p90"],
            r1["fixed_med"], r1["fixed_p90"], r1["mid_rms"], r1["surf_med"], r1["surf_p90"],
            r2["fixed_med"], r2["fixed_p90"], r2["mid_rms"], r2["surf_med"], r2["surf_p90"], json.dumps(ii, ensure_ascii=False)), flush=True)
        if h == heads[0]:
            np.savez_compressed(os.path.join(OUT, "gt_%s_%s.npz" % (h, var)), Vn=Vn, Tm=Tm, Tw=info["Tw"], Vi=Vi, Ti=Ti, TPi=TPi, W0=info["W0"],
                                uv_m=info["disc_mpfb"]["uv"], uv_i=info["disc_ict"]["uv"], Tmd=info["disc_mpfb"]["T2"][:len(info["disc_mpfb"]["T2"]) - info["disc_mpfb"]["ncap"]],
                                q=info["q"], md=md, cm=info["ctrl"]["m"], ci=info["ctrl"]["i"], cn=np.array(info["ctrl"]["names"]))
    summ = {k: M.summarize(v) for k, v in rows.items()}
    for k, s in summ.items(): print(M.fmt_row(k, s))
    loss = {m: {k: round(summ[m][k] - summ["ict"][k], 2) for k in ("fixed_med", "fixed_p90", "mid_rms", "surf_med", "surf_p90")} for m in ("harmonic", "closest")}
    print("轉換損失（轉後 − ICT）", loss)
    M.jsave(dict(summary=summ, loss=loss, rows=rows, info=infos), os.path.join(OUT, "eval_%s_%s.json" % (a.get("tag", "test"), var)))


def cmd_hero(a):
    """主角：ict3dmm 主角結果（ICT 拓樸）→ MPFB 01-hero 頭頸拓樸 → GLB"""
    import face_more_leveling as LV
    D = np.load(os.path.join(M.FM, "out", "ict3dmm", "hero.npz"))
    Vi, Ti, TPi = D["V"].astype(float), D["T"], D["TP"]
    skin = (TPi == "face") | (TPi == "head")
    B = ict_basis(); lm = B["lm"]
    Vh, Th = M.hero_head_mesh()
    hmp = json.load(open(os.path.join(M.HERO, "model_points.json"), encoding="utf-8"))
    idx = mpfb_points(Vh, hmp)
    Vn, info = transfer(Vi, Ti[skin], TPi, lm, Vh, Th, idx, "harmonic")
    md = info["md"]
    # 遊戲用：離臉部圓盤 25 mm 以內照轉換結果，25～60 mm 漸變回原本 MPFB（後腦、脖子保留原形 → 頭髮、衣服還套得上）
    dfar = cKDTree(Vn[np.isin(info["inv"], md)]).query(Vh)[0]
    fw = np.clip((60.0 - dfar) / 35.0, 0, 1); fw = fw * fw * (3 - 2 * fw)
    Vn = Vh + fw[:, None] * (Vn - Vh)
    _, dd, _ = closest_on_mesh(Vi, Ti[skin], Vn[np.isin(info["inv"], md)])
    os.makedirs(OUT, exist_ok=True)
    M.save_mesh(os.path.join(OUT, "hero_mpfb.npz"), Vn, Th)
    np.savez_compressed(os.path.join(OUT, "hero_proc.npz"), Vn=Vn, Tm=Th, Tw=info["Tw"], Vh=Vh, Vi=Vi, Ti=Ti[skin], W0=info["W0"],
                        uv_m=info["disc_mpfb"]["uv"], uv_i=info["disc_ict"]["uv"], q=info["q"], md=md,
                        Tmd=info["disc_mpfb"]["T2"][:len(info["disc_mpfb"]["T2"]) - info["disc_mpfb"]["ncap"]],
                        Tid=info["disc_ict"]["T2"][:len(info["disc_ict"]["T2"]) - info["disc_ict"]["ncap"]],
                        cm=info["ctrl"]["m"], ci=info["ctrl"]["i"], cn=np.array(info["ctrl"]["names"]))
    dmv = np.linalg.norm(Vn - Vh, axis=1)
    txt = ("主角：ict3dmm（ICT 拓樸 %d 頂點）→ MPFB 01-hero 頭頸 %d 頂點；圓盤 MPFB %d／ICT %d 頂點，摺疊三角形 %d／%d；"
           "開口環對應 %d 個；焊接接縫頂點 %d；取樣 %d、落洞 %d；3D 翻面三角形 %d；外圍貼面 %d／%d；圓盤頂點到 ICT 表面距離 中位 %.3f／P99 %.3f mm；"
           "相對原本 MPFB 位移 中位 %.2f／P90 %.2f／最大 %.2f mm" % (
               len(Vi), len(Vh), info["mpfb_disc_v"], info["ict_disc_v"], info["flips_mpfb"], info["flips_ict"], info["rims"], info["nweld"], info["sampled"], info["in_hole"], info["flip3d"],
               info["ext_snapped"], info["ext_total"], np.median(dd), np.quantile(dd, .99), np.median(dmv), np.quantile(dmv, .9), dmv.max()))
    print(txt); open(os.path.join(OUT, "hero.txt"), "w", encoding="utf-8").write(txt + "\n")
    LV.OUT = OUT
    LV.write_hero_glb(Vh, Vn)
    s = os.path.join(OUT, "01-hero_leveling.glb"); d = os.path.join(OUT, "01-hero_harmonic-transfer.glb")
    if os.path.exists(s): os.replace(s, d); print("改名 →", d)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "gt"
    a = {}; k = 2
    while k < len(sys.argv):
        if sys.argv[k].startswith("--"): a[sys.argv[k][2:]] = sys.argv[k + 1]; k += 2
        else: k += 1
    if cmd in ("figs", "skin"):
        import face_more_b8_figs as B8
        getattr(B8, "ht_" + cmd)(a)
    else:
        dict(gt=cmd_gt, hero=cmd_hero)[cmd](a)
