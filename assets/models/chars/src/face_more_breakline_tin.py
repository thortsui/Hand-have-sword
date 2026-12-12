# 主角臉「更多建模方法」第 2 項 breakline-tin：骨架線＋斷裂線約束 TIN（地理：Delaunay TIN＋山脊線／谷線／斷裂線）
#
# 一句話：在 4 張照片上「描線」（側面中線剖面、正面下顎輪廓、3/4 遠側顴骨／下顎輪廓、具名點串成的唇縫／鼻唇溝／眼裂／鼻底／唇紅邊），
#   每條線用相機算出 3D 位置 → 跟模板（中性臉＝趨勢面）比出「位移」→ 在正面平面 (x,z) 上用「線不能被三角形邊跨過」的
#   約束（conforming）Delaunay 三角網 TIN 線性內插位移 → 加回模板。山脊不會被抹平、溝不會被填平，因為三角形不跨線。
#
# 地理對應：
#   DEM 的 TIN＋斷裂線（breakline）   → 臉的 TIN（平面＝正面 x,z；高程＝位移，主要是深度 Y）
#   山脊線（ridge）                   → 鼻樑／鼻背、眉間、下巴（側面剖面的凸段）、顴骨弓（3/4 遠側輪廓）、下顎線（正面輪廓）
#   谷線（valley／drainage）           → 鼻根、鼻下點、頦唇溝（剖面凹段）、唇縫、鼻唇溝
#   斷裂線／陡坎（hard breakline）     → 眼裂（眼瞼緣）、鼻底（鼻翼—鼻下點）、唇紅邊
#   高程點（spot height）              → 耳屏、耳垂（點深度工具光束法平差量到的點）
#   趨勢面（trend surface）            → 模板頭（GT：ICT 中性 m00；主角：01-hero.glb）
#   外框零值錨點（DEM 外圍 nodata 邊） → 臉外圍一圈位移 0
#
# 用法（DGX face-more 容器；/fm/src 放本檔＋face_more_gt.py）：
#   docker compose run --rm -T fm python -X utf8 /fm/src/face_more_breakline_tin.py gt --set tune [--variants R,RS,...]
#   docker compose run --rm -T fm python -X utf8 /fm/src/face_more_breakline_tin.py gt --set test --variants R
#   docker compose run --rm -T fm python -X utf8 /fm/src/face_more_breakline_tin.py hero
#   docker compose run --rm -T fm python -X utf8 /fm/src/face_more_breakline_tin.py proc   （方法示意圖）
# 只用 numpy／scipy／opencv／Pillow（自己寫 conforming Delaunay，不用 Triangle〔非商用授權〕或 CGAL）。
import os, sys, json, math, time
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M          # noqa: E402
F, G = M.F, M.G
from scipy.spatial import Delaunay, cKDTree     # noqa: E402

KEY = "breakline-tin"
OUTD = os.path.join(M.FM, "out", KEY)
C0 = F.C0

# 線的種類（畫圖顏色、說明）
KIND = dict(ridge=("山脊線", (200, 40, 40)), valley=("谷線", (30, 90, 220)), brk=("斷裂線", (230, 150, 0)),
            cont=("輪廓山脊線", (150, 40, 170)), spot=("高程點", (0, 140, 60)), ring=("外框錨點", (120, 120, 120)))
OPT0 = dict(prof=1, front=1, q34=1, chain=1, ear=0, smooth=0, step=2.0, ring=1, wfade=10.0, prof_lo=-10.0, prof_hi=12.0)
VARIANTS = {
    "R": dict(),                                   # 主方法：位移 TIN（線性）
    "RS": dict(smooth=40),                         # ＋斷裂線保形平滑（Laplacian，跨線的網格邊切斷，線上的值釘住）
    "R-prof": dict(prof=0), "R-front": dict(front=0), "R-q34": dict(q34=0), "R-chain": dict(chain=0), "R+ear": dict(ear=1), "RS+ear": dict(ear=1, smooth=40),
    "R-nocon": dict(con=0),                        # 同樣的點、不強制斷裂線成為邊（普通 Delaunay）＝看「約束」本身有沒有用
    "RS20": dict(smooth=20), "RS80": dict(smooth=80), "RS-front": dict(smooth=40, front=0),
    "RS-oracle": dict(smooth=40, oracle=1),
    "RSD": dict(smooth=40, front=0, detrend=1),     # ＋剖面共配準去傾斜        # 診斷用：側面相機換成「真的相機」（主角做不到），看剖面的上限
    "R-pts": dict(prof=0, front=0, q34=0),         # 只有具名點（不描線）＝「沒有斷裂線、只有高程點」的 TIN
    "ABS": dict(abs=1),                            # 古典 DEM：量到的線＋模板稀疏質量點 → 直接把 TIN 當網格（不加回模板）
}


# ---------------------------------------------------------------------------------------------
# 1. 照片 → 3D 線
# ---------------------------------------------------------------------------------------------
def tri_mask(V, T, cam, size=1408):
    import cv2
    P = F.project(cam, V)
    pts = np.round(P[T] * 16).astype(np.int32)
    m = np.zeros((size, size), np.uint8)
    cv2.fillPoly(m, list(pts), 1, lineType=cv2.LINE_8, shift=4)
    return m.astype(bool), P


def row_ext(mask):
    H = mask.shape[0]
    any_ = mask.any(1)
    L = np.where(any_, mask.argmax(1).astype(float), np.nan)
    R = np.where(any_, (mask.shape[1] - 1 - mask[:, ::-1].argmax(1)).astype(float) + 1.0, np.nan)
    return L, R


def zrange(mp):
    P = mp["points"]
    zp = float(mp["meta"].get("pupil_z", np.mean([P[k]["xyz"][2] for k in ("eye_in_R", "eye_in_L")])))
    pgz = P["pg"]["xyz"][2]
    mez = P["me"]["xyz"][2] if "me" in P else pgz - 10
    gz = P["g"]["xyz"][2] if "g" in P else zp + 15
    return zp, pgz, mez, gz


def profile_line(case, cam, Vt, Tt, mp, opt):
    """側面中線：照片剪影每列 → (0,y,z)（x=0 假設，2×2 線性解）；模板剖面最近點對應 → 位移 (0,dy,dz)"""
    vs, us, fl = F._SIL["side"]
    zp, pgz, mez, gz = zrange(mp)
    R, s, t = cam["R"], cam["s"], cam["t"]
    A = s * np.array([[R[0, 1], R[0, 2]], [R[1, 1], R[1, 2]]])
    Ai = np.linalg.inv(A)
    ok = np.isfinite(us) & ~fl
    rows = []
    for v, u in zip(vs[ok], us[ok]):
        b = np.array([u - t[0] - s * R[0, 0] * (0 - C0[0]), v - t[1] - s * R[1, 0] * (0 - C0[0])])
        yz = Ai @ b + C0[1:]
        rows.append(yz)
    rows = np.array(rows)
    sel = (rows[:, 1] > pgz + opt["prof_lo"]) & (rows[:, 1] < gz + opt["prof_hi"])
    meas = rows[sel]
    # 模板剖面（x=0 切線，每 0.2 mm）
    zs = np.arange(pgz - 30, gz + 30, 0.2)
    yt = G.mesh_profile(Vt, Tt, zs, 0.0)
    okt = np.isfinite(yt)
    tp = np.stack([yt[okt], zs[okt]], 1)
    kd = cKDTree(tp)
    # 沿弧長每 step 取一點
    meas = resample(meas, opt["step"])
    _, j = kd.query(meas)
    o = np.argsort(j, kind="stable"); meas = meas[o]; j = j[o]      # 平面上沿 z 單調（不然 x=0 線上會前後交錯）
    keep = np.r_[True, np.diff(j) > 0]; meas = meas[keep]; j = j[keep]
    q = tp[j]
    D = np.zeros((len(meas), 3)); D[:, 1:] = meas - q
    X0 = np.stack([np.zeros(len(q)), q[:, 0], q[:, 1]], 1)
    if opt.get("detrend"):
        # DEM 共配準（Nuth & Kääb 的精神）：剖面位移對 z 做穩健一次式（偏移＋傾斜）擬合後扣掉 → 去掉側面相機的整體偏移／傾斜，只留局部山脊／谷
        z = q[:, 1] - q[:, 1].mean(); A = np.c_[np.ones(len(z)), z]
        for k in (1, 2):
            w = np.ones(len(z))
            for _ in range(5):
                c = np.linalg.lstsq(A * w[:, None], D[:, k] * w, rcond=None)[0]
                r = D[:, k] - A @ c; sc = 1.4826 * np.median(np.abs(r)) + 1e-6
                w = 1 / np.maximum(1, np.abs(r) / (1.5 * sc))
            D[:, k] -= A @ c
        meas = q + D[:, 1:]
    # 山脊／谷：模板剖面曲率（平滑後 y'' 的正負；y 往前為正 → y''<0 是凸＝山脊）
    ysm = np.convolve(np.interp(zs, zs[okt], yt[okt]), np.ones(25) / 25, mode="same")
    d2 = np.gradient(np.gradient(ysm, zs), zs)
    kz = np.interp(q[:, 1], zs, d2)
    kinds = np.where(kz < 0, "ridge", "valley")
    return dict(name="中線剖面", P=X0[:, [0, 2]], D=D, X0=X0, kinds=kinds, prio=10, meas3=np.c_[np.zeros(len(meas)), meas])


def resample(Pts, step):
    """折線（N×d）沿弧長每 step mm 取點"""
    if len(Pts) < 2: return Pts
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(Pts, axis=0), axis=1))]
    n = max(int(d[-1] / step), 1)
    tt = np.linspace(0, d[-1], n + 1)
    return np.stack([np.interp(tt, d, Pts[:, k]) for k in range(Pts.shape[1])], 1)


def contour_line(img, bg, cam, Vt, Tt, side, zlo, zhi, gate, name, prio, kind="cont", maxd=12.0):
    """輪廓線：照片剪影 vs 模板剪影（同一台相機）每列的水平差 → 沿相機 u 軸的 3D 位移，掛在模板的輪廓生成點上"""
    mp_ = M.silhouette_mask(img, bg)
    Lp, Rp = row_ext(mp_)
    mt, P = tri_mask(Vt, Tt, cam)
    Lt, Rt = row_ext(mt)
    up = Rp if side == "R" else Lp
    ut = Rt if side == "R" else Lt
    s = cam["s"]; ax = cam["R"][0] / np.linalg.norm(cam["R"][0])
    out = []
    for v in range(0, 1408, 3):
        if not (np.isfinite(up[v]) and np.isfinite(ut[v])): continue
        c = np.flatnonzero((np.abs(P[:, 1] - (v + 0.5)) < 3.0) & (np.abs(P[:, 0] - ut[v]) < 6.0))
        if len(c) == 0: continue
        g = c[np.argmax(P[c, 0])] if side == "R" else c[np.argmin(P[c, 0])]
        X = Vt[g]
        if not (zlo < X[2] < zhi) or not gate(X): continue
        du = (up[v] - ut[v]) / s
        if abs(du) > maxd: continue
        out.append((X, du))
    if len(out) < 4: return None
    X0 = np.array([o[0] for o in out]); du = np.array([o[1] for o in out])
    o = np.argsort(X0[:, 2]); X0 = X0[o]; du = du[o]
    # 生成點在相鄰頂點間跳（每列挑最外的頂點）→ 平面上鋸齒。地圖上的「線簡化／平滑」：7 點中位數再 5 點平均（x、y；z 保持排序）
    def runmed(a, k):
        return np.array([np.median(a[max(i - k // 2, 0):i + k // 2 + 1], axis=0) for i in range(len(a))])
    def runmean(a, k):
        return np.array([np.mean(a[max(i - k // 2, 0):i + k // 2 + 1], axis=0) for i in range(len(a))])
    X0[:, :2] = runmean(runmed(X0[:, :2], 7), 5)
    du = runmean(runmed(du, 5), 3)
    # 沿弧長重取樣（平面 x,z）
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(X0[:, [0, 2]], axis=0), axis=1))]
    n = max(int(d[-1] / 2.0), 1); tt = np.linspace(0, d[-1], n + 1)
    X0r = np.stack([np.interp(tt, d, X0[:, k]) for k in range(3)], 1)
    dur = np.interp(tt, d, du)
    D = dur[:, None] * ax[None, :]
    return dict(name=name, P=X0r[:, [0, 2]], D=D, X0=X0r, kinds=np.array([kind] * len(X0r)), prio=prio,
                meas3=X0r + D, du=dur)


CHAINS = [("唇縫", ["mouth_R", "sto", "mouth_L"], "valley"),
          ("唇紅邊", ["mouth_R", "lip_peak_R", "ls", "lip_peak_L", "mouth_L"], "brk"),
          ("鼻唇溝 R", ["ala_R", "mouth_R"], "valley"), ("鼻唇溝 L", ["ala_L", "mouth_L"], "valley"),
          ("鼻底", ["ala_R", "sn", "ala_L"], "brk"),
          ("眼裂 R", ["eye_in_R", "eye_out_R"], "brk"), ("眼裂 L", ["eye_in_L", "eye_out_L"], "brk")]
SPOTS = ["tragus_R", "tragus_L", "ear_bot_R", "ear_bot_L"]


def named_disp(n, ba, mp, dm_t):
    """具名點：量到（BA，對齊到模型座標）− 模板點。模板沒有這個點（主角 lip_peak）→ 模板表面在量到的 (x,z)，只比深度"""
    if n not in ba["idx"]: return None
    Xm = ba["X"][ba["idx"][n]]
    if n in mp["points"]:
        X0 = np.array(mp["points"][n]["xyz"], float)
    else:
        y = float(dm_t.at(Xm[0], Xm[2]))
        if not np.isfinite(y): return None
        X0 = np.array([Xm[0], y, Xm[2]])
    return X0, Xm - X0


def chain_lines(ba, mp, dm_t, prof, opt):
    out = []
    MIDN = ("sto", "ls", "sn")
    for name, ns, kind in CHAINS:
        nodes = []
        for n in ns:
            if n in MIDN and prof is not None:
                # 中線點共用剖面線上的頂點（同一個平面位置不能有兩個不同的值）
                z0 = mp["points"][n]["xyz"][2] if n in mp["points"] else None
                if z0 is None: continue
                k = int(np.argmin(np.abs(prof["X0"][:, 2] - z0)))
                nodes.append((prof["X0"][k], prof["D"][k]))
                continue
            r = named_disp(n, ba, mp, dm_t)
            if r is not None: nodes.append(r)
        if len(nodes) < 2: continue
        X0s, Ds = [], []
        for (Xa, Da), (Xb, Db) in zip(nodes[:-1], nodes[1:]):
            L = np.linalg.norm((Xb - Xa)[[0, 2]]); n = max(int(L / opt["step"]), 1)
            for w in np.linspace(0, 1, n + 1)[:-1]:
                X0s.append(Xa + w * (Xb - Xa)); Ds.append(Da + w * (Db - Da))
        X0s.append(nodes[-1][0]); Ds.append(nodes[-1][1])
        X0s = np.array(X0s); Ds = np.array(Ds)
        out.append(dict(name=name, P=X0s[:, [0, 2]], D=Ds, X0=X0s, kinds=np.array([kind] * len(X0s)), prio=5, meas3=X0s + Ds))
    return out


def spot_points(ba, mp, dm_t):
    out = []
    for n in SPOTS:
        r = named_disp(n, ba, mp, dm_t)
        if r is None: continue
        X0, D = r
        out.append(dict(name=n, P=X0[None, [0, 2]], D=D[None], X0=X0[None], kinds=np.array(["spot"]), prio=3, meas3=(X0 + D)[None]))
    return out


def ring_points(mp):
    zp, pgz, mez, gz = zrange(mp)
    zc = (mez - 45 + zp + 110) / 2; rz = (zp + 110 - (mez - 45)) / 2
    a = np.linspace(0, 2 * np.pi, 48, endpoint=False)
    P = np.stack([115 * np.cos(a), zc + rz * np.sin(a)], 1)
    X0 = np.stack([P[:, 0], np.zeros(len(P)), P[:, 1]], 1)
    return dict(name="外框", P=P, D=np.zeros((len(P), 3)), X0=X0, kinds=np.array(["ring"] * len(P)), prio=0, meas3=X0, noseg=True)


# ---------------------------------------------------------------------------------------------
# 2. conforming Delaunay TIN（斷裂線一定是三角網的邊：沒出現就在線段中點加點，重做，直到全部出現）
# ---------------------------------------------------------------------------------------------
def seg_cross(a, b, c, d):
    """線段 ab 與 cd（2D，向量化：a,b (n,2)；c,d (m,2)）是否在內部相交 → (n,m) bool"""
    def orient(p, q, r):
        return (q[..., 0] - p[..., 0]) * (r[..., 1] - p[..., 1]) - (q[..., 1] - p[..., 1]) * (r[..., 0] - p[..., 0])
    A, B = a[:, None], b[:, None]; C, D = c[None], d[None]
    o1, o2 = orient(A, B, C), orient(A, B, D); o3, o4 = orient(C, D, A), orient(C, D, B)
    return (o1 * o2 < -1e-9) & (o3 * o4 < -1e-9)


def build_tin(lines, max_iter=40, con=True):
    P, D, X0, K, LID, segs = [], [], [], [], [], []
    n0 = 0
    for li, L in enumerate(lines):
        m = len(L["P"])
        P.append(L["P"]); D.append(L["D"]); X0.append(L["X0"]); K += list(L["kinds"]); LID += [li] * m
        if not L.get("noseg"):
            for k in range(m - 1):
                if np.linalg.norm(L["P"][k + 1] - L["P"][k]) < 8.0:
                    segs.append((n0 + k, n0 + k + 1, L["prio"], li))
        n0 += m
    P = np.vstack(P).astype(float); D = np.vstack(D).astype(float); X0 = np.vstack(X0).astype(float)
    K = np.array(K); LID = np.array(LID)
    # 重複點合併（平面 0.4 mm 內）：保留優先權高的線的值
    prio = np.array([lines[l]["prio"] for l in LID])
    order = np.argsort(-prio, kind="stable")
    kd = cKDTree(P); keep = np.ones(len(P), bool); remap = np.arange(len(P))
    for i in order:
        if not keep[i] or remap[i] != i: continue
        for j in kd.query_ball_point(P[i], 0.4):
            if j != i and remap[j] == j and keep[j]:
                keep[j] = False; remap[j] = i
    segs = [(remap[a], remap[b], p, l) for a, b, p, l in segs if remap[a] != remap[b]]
    # 不同線的線段交叉：丟掉優先權低的那段
    if segs:
        S = np.array([(a, b) for a, b, _, _ in segs]); pr = np.array([p for _, _, p, _ in segs]); li = np.array([l for _, _, _, l in segs])
        X = seg_cross(P[S[:, 0]], P[S[:, 1]], P[S[:, 0]], P[S[:, 1]])     # 同一條線自己交叉也算（輪廓生成點會跳）
        drop = np.zeros(len(S), bool)
        for i, j in zip(*np.nonzero(np.triu(X))):
            if drop[i] or drop[j]: continue
            drop[i if pr[i] < pr[j] else j] = True
        segs = [s for s, d in zip(segs, drop) if not d]
    # 只留用到的點，重新編號
    idx = np.flatnonzero(keep); new = -np.ones(len(P), int); new[idx] = np.arange(len(idx))
    P, D, X0, K, LID = P[idx], D[idx], X0[idx], K[idx], LID[idx]
    segs = [(new[a], new[b]) for a, b, _, _ in segs]
    P, D, X0, K, LID = list(P), list(D), list(X0), list(K), list(LID)
    n_split = 0
    it = -1
    for it in range(max_iter if con else 0):
        tri = Delaunay(np.array(P))
        E = set()
        for t in tri.simplices:
            for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                E.add((min(a, b), max(a, b)))
        miss = [s for s in segs if (min(s), max(s)) not in E]
        if not miss: break
        segs = [s for s in segs if (min(s), max(s)) in E]
        for a, b in miss:
            k = len(P)
            P.append((P[a] + P[b]) / 2); D.append((D[a] + D[b]) / 2); X0.append((X0[a] + X0[b]) / 2); K.append(K[a]); LID.append(LID[a])
            segs += [(a, k), (k, b)]; n_split += 1
    P = np.array(P); D = np.array(D); X0 = np.array(X0)
    tri = Delaunay(P)
    E = set()
    for t in tri.simplices:
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])): E.add((min(a, b), max(a, b)))
    n_ok = sum((min(s), max(s)) in E for s in segs)
    return dict(P=P, D=D, X0=X0, K=np.array(K), LID=np.array(LID), segs=np.array(segs, int).reshape(-1, 2), tri=tri,
                n_split=n_split, seg_ok=n_ok, seg_n=len(segs), iters=it + 1)


def tin_interp(tin, Q):
    """平面點 Q (n,2) → TIN 線性內插的位移 (n,3)；三角網外面＝0"""
    tri = tin["tri"]
    s = tri.find_simplex(Q)
    out = np.zeros((len(Q), 3))
    ok = s >= 0
    Tm = tri.transform[s[ok]]
    b = np.einsum("nij,nj->ni", Tm[:, :2], Q[ok] - Tm[:, 2])
    w = np.c_[b, 1 - b.sum(1)]
    out[ok] = np.einsum("nk,nkj->nj", w, tin["D"][tri.simplices[s[ok]]])
    return out


# ---------------------------------------------------------------------------------------------
# 3. 套到模板＋（選用）斷裂線保形平滑
# ---------------------------------------------------------------------------------------------
def front_weight(Vt, Yf, dmg, fade):
    """正面最前層的頂點才跟著 TIN 走（後腦、嘴巴裡面不動）：比最前面深 2 mm 以內＝1，再往後 fade mm 漸變到 0"""
    tmp = type("D", (), {})(); tmp.xs, tmp.zs, tmp.Y = dmg.xs, dmg.zs, Yf
    yf = F.DepthMap.at(tmp, Vt[:, 0], Vt[:, 2])
    w = np.clip(1 - (yf - Vt[:, 1] - 2.0) / fade, 0, 1)
    w[~np.isfinite(yf)] = 0
    return w


def edges_of(T):
    E = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    E = np.sort(E, 1)
    return np.unique(E, axis=0)


def smooth_disp(Vt, T, Dv, w, tin, iters):
    """Laplacian 平滑位移：網格邊在平面上跨過斷裂線的就切斷（兩側不互相影響）；靠近線上頂點（0.8 mm）的值釘住"""
    E = edges_of(T)
    act = (w[E[:, 0]] > 0) & (w[E[:, 1]] > 0)
    E = E[act]
    Pp = Vt[:, [0, 2]]
    S = tin["segs"]; A, B = tin["P"][S[:, 0]], tin["P"][S[:, 1]]
    cut = np.zeros(len(E), bool)
    # 只檢查靠近任何線段的邊（分塊）
    kd = cKDTree((A + B) / 2)
    mid = (Pp[E[:, 0]] + Pp[E[:, 1]]) / 2
    near = kd.query(mid, distance_upper_bound=6.0)[0] < 6.0
    ii = np.flatnonzero(near)
    for k0 in range(0, len(ii), 4000):
        sl = ii[k0:k0 + 4000]
        X = seg_cross(Pp[E[sl, 0]], Pp[E[sl, 1]], A, B)
        cut[sl] = X.any(1)
    E = E[~cut]
    pin = np.zeros(len(Vt), bool)
    d, _ = cKDTree(tin["P"][tin["K"] != "ring"]).query(Pp)
    pin = (d < 0.8) | (w < 0.05)
    D = Dv.copy()
    deg = np.bincount(E.ravel(), minlength=len(Vt)).astype(float)
    for _ in range(iters):
        acc = np.zeros_like(D)
        np.add.at(acc, E[:, 0], D[E[:, 1]]); np.add.at(acc, E[:, 1], D[E[:, 0]])
        upd = (deg > 0) & ~pin
        D[upd] = 0.5 * D[upd] + 0.5 * acc[upd] / deg[upd, None]
    return D, int(cut.sum())


def run_method(case, Vt, Tt, Yf, dmg, opt, ba=None):
    """回傳 dict：V（重建網格頂點）、T、tin、lines、ba"""
    mp, dm = case["mp"], case["dm"]
    if ba is None:
        ba = F.ba(case["lab"], mp, list(F.VIEWS), case["cams"], dict(dm=dm))
        ba["idx"] = {n: i for i, n in enumerate(ba["names"])}
    cams = ba["cams"]
    zp, pgz, mez, gz = zrange(mp)
    lines = []
    scam = case["cam_oracle"] if opt.get("oracle") else cams["side"]
    prof = profile_line(case, scam, Vt, Tt, mp, opt) if opt["prof"] or opt["chain"] else None
    if opt["prof"]: lines.append(prof)
    P = mp["points"]
    tragY = np.mean([P[k]["xyz"][1] for k in ("tragus_R", "tragus_L") if k in P])
    earz = np.mean([P[k]["xyz"][2] for k in ("ear_bot_R", "ear_bot_L") if k in P])
    if opt["front"]:
        for sd, nm in (("R", "正面下顎輪廓（畫面右）"), ("L", "正面下顎輪廓（畫面左）")):
            L = contour_line(case["imgs"]["front"], case["bg"], cams["front"], Vt, Tt, sd, mez + 4, earz,
                             lambda X: X[1] > tragY + 8, nm, 8)
            if L is not None: lines.append(L)
    if opt["q34"]:
        for v in ("q34L", "q34R"):
            # 遠側＝模板輪廓生成點比較前面（Y 大）的那側
            mt, Pp = tri_mask(Vt, Tt, cams[v]); Lt, Rt = row_ext(mt)
            vv = int(np.median(F.project(cams[v], np.array(P["sn"]["xyz"]))[0, 1]))
            ys = []
            for ut in (Lt[vv], Rt[vv]):
                c = np.flatnonzero((np.abs(Pp[:, 1] - vv) < 3) & (np.abs(Pp[:, 0] - ut) < 6))
                ys.append(Vt[c, 1].max() if len(c) else -1e9)
            sd = "L" if ys[0] > ys[1] else "R"
            L = contour_line(case["imgs"][v], case["bg"], cams[v], Vt, Tt, sd, mez + 4, zp + 12,
                             lambda X: abs(X[0]) > 15 and X[1] > tragY + 8, "%s 遠側輪廓（顴骨／下顎）" % v, 7)
            if L is not None: lines.append(L)
    dm_t = type("D", (), {})(); dm_t.xs, dm_t.zs, dm_t.Y = dmg.xs, dmg.zs, Yf
    dm_t.at = lambda x, z: F.DepthMap.at(dm_t, x, z)
    if opt["chain"]: lines += chain_lines(ba, mp, dm_t, prof, opt)
    if opt["ear"]: lines += spot_points(ba, mp, dm_t)
    if opt.get("abs"):
        return run_abs(lines, Vt, Tt, Yf, dmg, mp)
    if opt["ring"]: lines.append(ring_points(mp))
    tin = build_tin(lines, con=bool(opt.get("con", 1)))
    w = front_weight(Vt, Yf, dmg, opt["wfade"])
    Dv = tin_interp(tin, Vt[:, [0, 2]]) * w[:, None]
    ncut = 0
    if opt["smooth"]:
        Dv, ncut = smooth_disp(Vt, Tt, Dv, w, tin, int(opt["smooth"]))
    return dict(V=Vt + Dv, T=Tt, Dv=Dv, w=w, tin=tin, lines=lines, ba=ba, ncut=ncut)


def run_abs(lines, Vt, Tt, Yf, dmg, mp):
    """古典 DEM 做法（對照）：量到的線（絕對位置）＋模板每 12 mm 一個質量點（離線 6 mm 以上才放）→ TIN 直接當網格"""
    Q = np.vstack([L["meas3"] for L in lines])
    zp, pgz, mez, gz = zrange(mp)
    gx, gz_ = np.meshgrid(np.arange(-90, 91, 12.0), np.arange(mez - 20, zp + 100, 12.0))
    G2 = np.c_[gx.ravel(), gz_.ravel()]
    tmp = type("D", (), {})(); tmp.xs, tmp.zs, tmp.Y = dmg.xs, dmg.zs, Yf
    y = F.DepthMap.at(tmp, G2[:, 0], G2[:, 1])
    ok = np.isfinite(y)
    d, _ = cKDTree(Q[:, [0, 2]]).query(G2)
    ok &= d > 6
    mass = np.c_[G2[ok, 0], y[ok], G2[ok, 1]]
    A = np.vstack([Q, mass])
    tri = Delaunay(A[:, [0, 2]])
    T = tri.simplices
    # 繞向：法線朝前（+Y）
    n = np.cross(A[T[:, 1]] - A[T[:, 0]], A[T[:, 2]] - A[T[:, 0]])
    T = np.where((n[:, 1] < 0)[:, None], T[:, [0, 2, 1]], T)
    return dict(V=A, T=T, Dv=None, w=None, tin=None, lines=lines, ba=None, ncut=0, abs=True)


# ---------------------------------------------------------------------------------------------
# 4. 標準答案驗證
# ---------------------------------------------------------------------------------------------
def _gt_worker(args):
    h, vnames = args
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    t0 = time.time()
    case = M.gt_case(h)
    F._SIL["side"] = G.silhouette_from_render(h, G.SCEN["base"]["img"]["side"])
    F.PERSP_F = None
    Vt, Tt = M.model_mesh()
    dmg = case["dm"]; Yf = dmg.Y
    ba = F.ba(case["lab"], case["mp"], list(F.VIEWS), case["cams"], dict(dm=case["dm"]))
    ba["idx"] = {n: i for i, n in enumerate(ba["names"])}
    case["cam_oracle"] = oracle_side(h, case)
    rows = []
    for vn in vnames:
        opt = dict(OPT0); opt.update(VARIANTS[vn])
        r = run_method(case, Vt, Tt, Yf, dmg, opt, ba=ba)
        e = M.evaluate(r["V"], r["T"], case, label=vn)
        e["variant"] = vn
        if r["tin"] is not None:
            e["tin"] = dict(nv=len(r["tin"]["P"]), nseg=r["tin"]["seg_n"], seg_ok=r["tin"]["seg_ok"], split=r["tin"]["n_split"], cut=r["ncut"])
        e["lines"] = {L["name"]: len(L["P"]) for L in r["lines"]}
        rows.append(e)
        if vn == "R" and h in ("t01", "v01"):
            M.save_mesh(os.path.join(OUTD, "gt", "%s_R.npz" % h), r["V"], r["T"])
    print("  %s 完成 %.0f s" % (h, time.time() - t0), flush=True)
    return rows


def oracle_side(h, case):
    """真的側面相機換到「真值對齊到模型」的座標（只給診斷用）"""
    Va, H = M.head_aligned(h, case["sim"])
    s_, R_, t_ = case["sim"]; ct = case["cams_true"]["side"]
    Rt = ct["R"] @ R_.T; st = ct["s"] / s_
    u0 = G.proj(ct, H["V"][:1])[0]
    return dict(R=Rt, s=st, t=u0 - st * (Rt @ (Va[0] - C0))[:2])


def cmd_gt(a):
    from multiprocessing import Pool
    st = a.get("set", "tune")
    heads = M.HEADS_TUNE if st == "tune" else M.HEADS_TEST
    vnames = a.get("variants", ",".join(VARIANTS)).split(",")
    os.makedirs(OUTD, exist_ok=True)
    with Pool(int(a.get("procs", 6))) as pool:
        res = pool.map(_gt_worker, [(h, vnames) for h in heads])
    rows = [r for rr in res for r in rr]
    lines = ["breakline-tin 標準答案驗證（%s 組 %s；base 情境；標點 7.6 px＋兩次平均＝點深度工具 h03 主角能用的版本）" % (st, ",".join(heads)),
             "指標：固定點沿真值法線距離（中位數／P90）、中線剖面 RMS、臉部正面深度 |ΔY|（|x|<45、下巴到眼上 22 mm）；mm",
             "對照：點深度工具 驗收組 固定 1.02／3.03、中線 1.96；點籠正面深度 RMS ~4.1", ""]
    summ = {}
    for vn in vnames:
        rr = [r for r in rows if r["variant"] == vn]
        s = M.summarize(rr); summ[vn] = s
        lines.append(M.fmt_row(vn, s) + " 面RMS %.2f" % s["model_surf_rms"])
    lines.append("")
    for r in rows:
        if r["variant"] in ("R", "RS"):
            lines.append("  %s %-3s 固定 %.2f／%.2f 中線 %.2f 面 %.2f／%.2f／%.2f  TIN %s  線 %s" % (
                r["head"], r["variant"], r["fixed_med"], r["fixed_p90"], r["mid_rms"], r["surf_med"], r["surf_p90"], r["surf_rms"],
                r.get("tin"), r.get("lines")))
    txt = "\n".join(lines)
    print(txt)
    open(os.path.join(OUTD, "gt_%s.txt" % st), "w", encoding="utf-8").write(txt)
    M.jsave(dict(rows=rows, summary=summ), os.path.join(OUTD, "gt_%s.json" % st))


# ---------------------------------------------------------------------------------------------
# 5. 主角
# ---------------------------------------------------------------------------------------------
def cmd_hero(a):
    case = M.hero_case()
    F.PH = M.HERO; F._SIL.clear()
    F.side_silhouette()
    case["bg"] = None
    Vt, Tt = M.hero_head_mesh()
    dmg = case["dm"]
    cache = os.path.join(OUTD, "hero", "Yf.npy")
    if os.path.exists(cache): Yf = np.load(cache)
    else:
        tmp = type("D", (), {})(); tmp.xs, tmp.zs, tmp.Y = dmg.xs, dmg.zs, dmg.Y
        Yf = F.raster_depth(Vt, Tt, tmp); os.makedirs(os.path.dirname(cache), exist_ok=True); np.save(cache, Yf)
    vn = a.get("variant", "R")
    opt = dict(OPT0); opt.update(VARIANTS[vn])
    r = run_method(case, Vt, Tt, Yf, dmg, opt)
    od = os.path.join(OUTD, "hero"); os.makedirs(od, exist_ok=True)
    np.savez_compressed(os.path.join(od, "hero_disp_%s.npz" % vn), P0=Vt.astype(np.float32), D=r["Dv"].astype(np.float32), T=Tt.astype(np.int32))
    M.save_mesh(os.path.join(od, "hero_%s.npz" % vn), r["V"], Tt)
    save_tin(r, os.path.join(od, "tin_%s.json" % vn))
    dn = np.linalg.norm(r["Dv"], axis=1)
    face = (np.abs(Vt[:, 0]) < 45) & (r["w"] > 0.5)
    rep = ["主角 breakline-tin（%s）" % vn,
           "TIN 頂點 %d、斷裂線段 %d（全部是三角網的邊：%d）、為了讓線成為邊加的點 %d、迭代 %d" % (
               len(r["tin"]["P"]), r["tin"]["seg_n"], r["tin"]["seg_ok"], r["tin"]["n_split"], r["tin"]["iters"]),
           "位移大小（臉部正面頂點）：中位數 %.2f、P90 %.2f、最大 %.2f mm" % (np.median(dn[face]), np.quantile(dn[face], .9), dn[face].max()),
           "各線：" + "；".join("%s %d 點（|位移| 中位 %.2f、最大 %.2f）" % (L["name"], len(L["P"]), np.median(np.linalg.norm(L["D"], axis=1)),
                                                                     np.linalg.norm(L["D"], axis=1).max()) for L in r["lines"] if L["name"] != "外框")]
    prof = next((L for L in r["lines"] if L["name"] == "中線剖面"), None)
    if prof is not None:
        for n in M.MID:
            if n in case["mp"]["points"]:
                z0 = case["mp"]["points"][n]["xyz"][2]; k = int(np.argmin(np.abs(prof["X0"][:, 2] - z0)))
                rep.append("  剖面 %-6s 位移 dy %+.2f dz %+.2f" % (n, prof["D"][k, 1], prof["D"][k, 2]))
    txt = "\n".join(rep); print(txt)
    open(os.path.join(od, "hero_%s.txt" % vn), "w", encoding="utf-8").write(txt)


def save_tin(r, p):
    t = r["tin"]
    M.jsave(dict(P=t["P"].round(3), D=t["D"].round(3), X0=t["X0"].round(3), K=t["K"].tolist(), segs=t["segs"], tri=t["tri"].simplices,
                 lines=[dict(name=L["name"], P=L["P"].round(3), D=L["D"].round(3), X0=L["X0"].round(3), kinds=L["kinds"].tolist(),
                             meas3=L["meas3"].round(3)) for L in r["lines"]]), p)


# ---------------------------------------------------------------------------------------------
# 6. 方法示意圖（主角）：照片描線 → 平面 TIN → 位移圖 → 前後黏土
# ---------------------------------------------------------------------------------------------
def cmd_proc(a):
    from PIL import Image, ImageDraw, ImageFont
    vn = a.get("variant", "R")
    od = os.path.join(OUTD, "hero")
    J = json.load(open(os.path.join(od, "tin_%s.json" % vn), encoding="utf-8"))
    case = M.hero_case()
    D = np.load(os.path.join(od, "hero_disp_%s.npz" % vn)); P0, Dv, T = D["P0"].astype(float), D["D"].astype(float), D["T"]
    cj = json.load(open(os.path.join(M.HERO, "cameras.json"), encoding="utf-8"))
    cams = {v: F.cam_from_json(cj[v]) for v in F.VIEWS}
    def font(n):
        for f in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"):
            if os.path.exists(f): return ImageFont.truetype(f, n)
        return ImageFont.load_default()
    f30, f22, f18 = font(30), font(22), font(17)
    W = 1500
    canvas = Image.new("RGB", (W, 1640), (250, 249, 246)); d = ImageDraw.Draw(canvas)
    d.text((24, 14), "breakline-tin：骨架線＋斷裂線約束 TIN（地理 DEM 的山脊線／谷線／斷裂線，套到臉）", fill=(20, 20, 20), font=f30)
    # 第 1 列：四張照片＋描到的線（用 3D 量測位置投影回照片）
    S = 360
    d.text((24, 62), "① 在照片上描線：側面剪影＝中線（山脊紅／谷藍）、正面與 3/4 剪影＝下顎／顴骨輪廓（紫）、具名點串線＝唇縫、鼻唇溝、眼裂、鼻底（橘／藍）",
           fill=(40, 40, 40), font=f18)
    crop = dict(front=(330, 330, 1080, 1080), q34L=(250, 330, 1000, 1080), q34R=(400, 330, 1150, 1080), side=(560, 300, 1310, 1050))
    for i, v in enumerate(F.VIEWS):
        im = Image.fromarray(case["imgs"][v].astype(np.uint8)); dd = ImageDraw.Draw(im)
        for L in J["lines"]:
            if L["name"] == "外框": continue
            Q = F.project(cams[v], np.array(L["meas3"]))
            # 只畫這張照片「看得到」的線：側面只畫中線與右側；正面全畫
            if v == "side" and np.mean(np.array(L["meas3"])[:, 0]) < -15: continue
            for k in range(len(Q)):
                col = KIND[L["kinds"][k]][1]
                r = 5 if L["kinds"][k] == "spot" else 3
                dd.ellipse([Q[k, 0] - r, Q[k, 1] - r, Q[k, 0] + r, Q[k, 1] + r], fill=col)
        im = im.crop(crop[v]).resize((S, S), Image.LANCZOS)
        canvas.paste(im, (24 + i * (S + 8), 90))
        d.text((30 + i * (S + 8), 94), {"front": "正面", "q34L": "3/4 左", "q34R": "3/4 右", "side": "側面"}[v], fill=(255, 255, 255), font=f22)
    # 第 2 列：平面 TIN（約束）＋位移色圖
    y2 = 90 + S + 40
    d.text((24, y2 - 30), "② 正面平面 (x,z) 上做 Delaunay 三角網，斷裂線必須是三角形的邊（沒出現就在線上加點重做）   "
                          "③ 每個頂點的值＝照片量到 − 模板（深度位移），三角形內線性內插", fill=(40, 40, 40), font=f18)
    Pp = np.array(J["P"]); TRI = np.array(J["tri"]); SG = np.array(J["segs"]); K = J["K"]
    Dt = np.array(J["D"])
    S2 = 560
    def to_px(xz, box=(-120, 1440, 120, 1720)):
        x0, z0, x1, z1 = box
        return np.c_[(-(xz[:, 0]) - x0) / (x1 - x0) * S2, (z1 - xz[:, 1]) / (z1 - z0) * S2]
    zp = case["mp"]["meta"]["pupil_z"]
    box = (-115, zp - 175, 115, zp + 55)
    tinim = Image.new("RGB", (S2, S2), (255, 255, 255)); td = ImageDraw.Draw(tinim)
    q = to_px(Pp, box)
    for t in TRI:
        td.polygon([tuple(q[t[0]]), tuple(q[t[1]]), tuple(q[t[2]])], outline=(190, 190, 190))
    for a_, b_ in SG:
        col = KIND[K[a_]][1] if K[a_] == K[b_] else (60, 60, 60)
        td.line([tuple(q[a_]), tuple(q[b_])], fill=col, width=3)
    for k in range(len(Pp)):
        if K[k] in ("spot",):
            td.ellipse([q[k, 0] - 5, q[k, 1] - 5, q[k, 0] + 5, q[k, 1] + 5], fill=KIND["spot"][1])
    canvas.paste(tinim, (24, y2)); d.rectangle([24, y2, 24 + S2, y2 + S2], outline=(120, 120, 120))
    d.text((32, y2 + 6), "約束 TIN（灰＝三角形邊；彩色＝斷裂線）", fill=(30, 30, 30), font=f18)
    # 位移色圖：模板頂點在平面上的深度位移（Y），藍＝往後、紅＝往前
    dep = Image.new("RGB", (S2, S2), (255, 255, 255)); dp = ImageDraw.Draw(dep)
    tmp = type("D", (), {})(); dmg = case["dm"]
    Vn = P0 + Dv
    Yb = F.raster_depth(P0, T, dmg); Ya = F.raster_depth(Vn, T, dmg)
    dY = Ya - Yb
    xs, zs = dmg.xs, dmg.zs
    X, Z = np.meshgrid(xs, zs)
    qq = to_px(np.c_[X.ravel(), Z.ravel()], box)
    lim = 4.0
    ui, vi = np.meshgrid(np.arange(S2) + 0.5, np.arange(S2) + 0.5)
    gx = -(ui / S2 * (box[2] - box[0]) + box[0]); gz = box[3] - vi / S2 * (box[3] - box[1])
    jx = np.round((gx - xs[0]) / (xs[1] - xs[0])).astype(int); iz = np.round((gz - zs[0]) / (zs[1] - zs[0])).astype(int)
    inb = (jx >= 0) & (jx < len(xs)) & (iz >= 0) & (iz < len(zs))
    val = np.full((S2, S2), np.nan); val[inb] = dY[iz[inb], jx[inb]]
    c = np.clip(np.nan_to_num(val) / lim, -1, 1)
    arr = np.stack([np.where(c > 0, 255, 255 * (1 + c)), 255 * (1 - np.abs(c)), np.where(c < 0, 255, 255 * (1 - c))], 2).astype(np.uint8)
    arr[~np.isfinite(val)] = 255
    dep = Image.fromarray(arr); dp = ImageDraw.Draw(dep)
    for a_, b_ in SG:
        dp.line([tuple(q[a_]), tuple(q[b_])], fill=(40, 40, 40), width=1)
    canvas.paste(dep, (24 + S2 + 16, y2)); d.rectangle([24 + S2 + 16, y2, 24 + 2 * S2 + 16, y2 + S2], outline=(120, 120, 120))
    d.text((32 + S2 + 16, y2 + 6), "深度位移（紅＝往前、藍＝往後，±4 mm）", fill=(30, 30, 30), font=f18)
    # 圖例＋GT 數字
    lx = 24 + 2 * S2 + 34; ly = y2
    d.text((lx, ly), "線的種類（地理 → 臉）", fill=(20, 20, 20), font=f22); ly += 36
    legend = [("ridge", "山脊線：鼻樑、眉間、唇、下巴"), ("valley", "谷線：鼻根、唇縫、鼻唇溝"),
              ("brk", "斷裂線：眼裂、鼻底、唇紅邊"), ("cont", "輪廓山脊線：下顎線、顴骨弓"), ("spot", "高程點：耳屏、耳垂"),
              ("ring", "外框錨點：位移 0")]
    for k, s_ in legend:
        d.rectangle([lx, ly + 4, lx + 22, ly + 18], fill=KIND[k][1]); d.text((lx + 30, ly), s_, fill=(40, 40, 40), font=f18); ly += 28
    gtp = os.path.join(OUTD, "gt_test.json")
    if os.path.exists(gtp):
        GS = json.load(open(gtp, encoding="utf-8"))["summary"]
        ly += 16; d.text((lx, ly), "標準答案驗收 v01～v04（mm）", fill=(20, 20, 20), font=f22); ly += 34
        for k, nm in (("RS-front", "定案 RS-front"), ("R", "線性 TIN")):
            if k in GS:
                s_ = GS[k]
                d.text((lx, ly), "%s：固定點 %.2f／P90 %.2f" % (nm, s_["fixed_med"], s_["fixed_p90"]), fill=(40, 40, 40), font=f18); ly += 24
                d.text((lx + 20, ly), "中線 %.2f、正面深度 RMS %.2f" % (s_["mid_rms"], s_["surf_rms"]), fill=(40, 40, 40), font=f18); ly += 28
        s_ = GS.get("R")
        if s_:
            d.text((lx, ly), "中性模型：固定 %.2f／%.2f" % (s_["model_fixed_med"], s_["model_fixed_p90"]), fill=(90, 90, 90), font=f18); ly += 24
            d.text((lx + 20, ly), "中線 %.2f、正面深度 RMS %.2f" % (s_["model_mid_rms"], s_["model_surf_rms"]), fill=(90, 90, 90), font=f18); ly += 28
        d.text((lx, ly), "點深度工具：固定 1.02／3.03、中線 1.96", fill=(90, 90, 90), font=f18)
    # 第 3 列：黏土 前（模板）／後（TIN）三視角
    y3 = y2 + S2 + 50
    d.text((24, y3 - 32), "④ 位移加回模板（趨勢面）：上＝原本主角頭、下＝breakline-tin 結果（灰黏土，正面／3/4／側面）", fill=(40, 40, 40), font=f18)
    S3 = 240
    face = P0[:, 2] > zp - 200
    cen = np.array([0, 60.0, zp - 40]); scl = S3 * 0.42 / 120
    for row, VV in enumerate((P0, Vn)):
        for j, vw in enumerate(("front", "q34R", "side")):
            im = F.render_clay(VV, T, vw, size=S3, center=cen, scale=scl)
            canvas.paste(im, (24 + j * (S3 + 6), y3 + row * (S3 + 6)))
    d.text((24 + 3 * (S3 + 6) + 10, y3 + 100), "原本", fill=(40, 40, 40), font=f22)
    d.text((24 + 3 * (S3 + 6) + 10, y3 + S3 + 106), "TIN 後", fill=(40, 40, 40), font=f22)
    # 剖面比較（側面）
    px0 = 24 + 3 * (S3 + 6) + 90; pw = W - px0 - 24; ph = 2 * S3 + 6
    pr = Image.new("RGB", (pw, ph), (255, 255, 255)); pd_ = ImageDraw.Draw(pr)
    prof = next(L for L in J["lines"] if L["name"] == "中線剖面")
    X0p = np.array(prof["X0"]); Mp = np.array(prof["meas3"])
    zlo, zhi = X0p[:, 2].min() - 5, X0p[:, 2].max() + 5
    ylo, yhi = min(X0p[:, 1].min(), Mp[:, 1].min()) - 5, max(X0p[:, 1].max(), Mp[:, 1].max()) + 5
    sc = min(pw / (yhi - ylo), ph / (zhi - zlo)) * 0.95
    def pp(y, z): return ((y - ylo) * sc + 10, (zhi - z) * sc + 5)
    pd_.line([pp(*p) for p in X0p[:, 1:]], fill=(150, 150, 150), width=3)
    for k in range(len(Mp)):
        x_, y_ = pp(Mp[k, 1], Mp[k, 2]); col = KIND[prof["kinds"][k]][1]
        pd_.ellipse([x_ - 3, y_ - 3, x_ + 3, y_ + 3], fill=col)
    pd_.text((8, ph - 52), "側面中線：灰＝模板，點＝照片剪影量到", fill=(30, 30, 30), font=f18)
    pd_.text((8, ph - 28), "（紅＝山脊段、藍＝谷段）", fill=(30, 30, 30), font=f18)
    canvas.paste(pr, (px0, y3)); d.rectangle([px0, y3, px0 + pw, y3 + ph], outline=(120, 120, 120))
    canvas = canvas.crop((0, 0, W, y3 + ph + 20))
    p = os.path.join(OUTD, "%s_proc.jpg" % KEY.replace("-", "_"))
    canvas.save(p, quality=85); print("存", p, canvas.size)


def parse(argv):
    a = {"cmd": argv[0] if argv else "gt"}
    k = 1
    while k < len(argv):
        if argv[k].startswith("--"):
            a[argv[k][2:]] = argv[k + 1] if k + 1 < len(argv) else "1"; k += 2
        else: k += 1
    return a


if __name__ == "__main__":
    a = parse(sys.argv[1:])
    dict(gt=cmd_gt, hero=cmd_hero, proc=cmd_proc)[a["cmd"]](a)
