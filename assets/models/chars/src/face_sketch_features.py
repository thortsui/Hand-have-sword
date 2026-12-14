# 打草稿第 4 步：五官定位（五官整塊移動：只做平移＋等比縮放（眼睛可以繞內眼角微轉），不改形狀；第 3 步的大面不動，遮罩邊緣漸進）
#   apply_features(basemesh, parts, CFG)   build_body 用（接在 face_sketch_planes.apply_planes 之後）：照 CFG["sketch_features"] 量 → 算每塊的變換 → 套位移場
#   measure(body, eyes, CFG, G)            五官特徵點＋比例（face_r10.measure 的側面輪廓量法＋眼裂、鼻翼溝、嘴角、耳朵）
#   targets(F, CFG, G)                     每個特徵點的目標位置（照輔助線＋比例研究）
# 開發（不重建整條）：
#   blender -b src/work/01-hero_s3body.blend --python src/face_sketch_features.py -- apply src/work/01-hero_s4dev.blend
#   blender -b src/work/01-hero_s4dev.blend --python src/face_sketch_features.py --python src/face_sketch_eval.py --python src/face_sketch_features.py -- s4 planes features
#   （第二行：本檔先量五官（灰模會換材質，要在之前量）、投影三個視角 → face_sketch_eval 拍灰模＋輔助線＋大面線 → 本檔再跑一次：併 errors.json、叫系統 python 畫標記、合成 compare_s4.png）
# 正式：python src/run_all.py 01（body→check），再跑上面第二行（body.blend）。
#
# 作法（參數在 cfg_01.py 的 sketch_features）：
#   每塊五官一個遮罩群組：核心（廣義橢球，指數 p）內權重 1、外圍 fall mm 平滑降到 0；位移＝權重 ×（相似變換(P) − P）。
#   眼睛：眼球、睫毛（同一側）權重一律 1 → 眼皮、睫毛、眼球一起動，不穿模、不露縫。
#   變換：X' = c' + s·Rot·(X − c)。c＝樞紐（眼：瞳孔；鼻：鼻底中點；嘴：唇縫中點；耳：耳朵前下角），c'＝目標位置。
#   順序：眼 → 鼻根 → 鼻 → （重量 E-line）→ 嘴 → 耳 → 嘴唇閉合（face_r09.lip_weld）→ 量殘差，再做一次只平移的修正。
# 座標：Blender 世界座標（+X 角色右、+Y 臉朝前、+Z 上、公尺）；log／設定用 mm。
import os, sys, json, math
import numpy as np

SRC = os.path.dirname(os.path.abspath(__file__))
CHARS = os.path.dirname(SRC)
SK = os.path.join(CHARS, os.environ.get("SKETCH_DIR") or "face_sketch")  # 主角新臉：SKETCH_DIR=face_sketch/hero_new
if SRC not in sys.path:
    sys.path.insert(0, SRC)


def _ss(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def blob_w(P, c, r, fall, p=2.0):
    """廣義橢球遮罩：核心（半徑 r，指數 p）內 1；往外 fall（同單位）平滑降到 0。P (N,3)"""
    d = P - np.asarray(c, float)
    r = np.asarray(r, float); ro = r + fall
    rc = (np.abs(d / r) ** p).sum(-1) ** (1 / p)
    rho = (np.abs(d / ro) ** p).sum(-1) ** (1 / p)
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (1 - 1 / rc) / (1 / rho - 1 / rc)
    w = 1 - _ss(np.nan_to_num(t, nan=0.0))
    w[rc <= 1] = 1.0
    return w


def rot_y(deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    # 繞 +Y：x' = x cos + z sin、z' = −x sin + z cos（角度＞0：+x 那側往下）
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


class Xf:
    """相似變換 X' = c2 + s·R·(X − c)"""
    def __init__(self, c, s=1.0, R=None, c2=None):
        self.c = np.asarray(c, float); self.s = float(s)
        self.R = np.eye(3) if R is None else np.asarray(R, float)
        self.c2 = self.c.copy() if c2 is None else np.asarray(c2, float)

    def __call__(self, P):
        return self.c2 + self.s * (np.asarray(P, float) - self.c) @ self.R.T


# ---------------------------------------------------------------- 量測
def _co(o):
    co = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    mw = np.array(o.matrix_world)
    return co @ mw[:3, :3].T + mw[:3, 3]


def _mat_verts(body, suffix):
    me = body.data
    mi = {i for i, m in enumerate(me.materials) if m and m.name.lower().endswith(suffix)}
    vs = set()
    for p in me.polygons:
        if p.material_index in mi:
            vs |= set(p.vertices)
    return np.array(sorted(vs), np.int64)


def ala_groove(tb, sn_z, sg, zr=(3.0, 13.0)):
    """鼻翼溝（鼻翼外緣接臉頰的凹折）：sn 上 zr mm 每 0.5 mm 一條正前方射線剖面 y(x)，
    x 10～30 mm 之間二階差分最大（最凹）的位置；取各高度最外側。回傳 (|x| m, z m, y m)"""
    from mathutils import Vector
    xs = np.arange(0.0, 0.034, 0.00025)
    best = (0.0, sn_z, 0.0)
    for dz in np.arange(zr[0], zr[1] + 1e-6, 0.5):
        z = sn_z + dz / 1000
        ys = []
        for x in xs:
            h = tb.ray_cast(Vector((sg * x, 0.5, z)), Vector((0, -1, 0)))
            ys.append(h[0].y if h[0] is not None else np.nan)
        ys = np.array(ys) * 1000
        ysm = np.convolve(np.nan_to_num(ys, nan=np.nanmin(ys)), np.ones(5) / 5, mode="same")
        d2 = ysm[:-8] + ysm[8:] - 2 * ysm[4:-4]
        xm = xs[4:-4]
        k = (xm > 0.010) & (xm < 0.030)
        i = int(np.argmax(np.where(k, d2, -99)))
        if d2[i] > 1.0 and xm[i] > best[0]:
            best = (float(xm[i]), float(z), float(ysm[4:-4][i] / 1000))
    return best


def measure(body, eyes, CFG, G):
    """五官特徵點（世界座標 m）＋比例。回傳 dict"""
    import face_r10
    from mathutils import Vector
    inb = face_r10._inbody(body)
    tb = face_r10._tree(body.data, inb)
    te = face_r10._tree(eyes.data)
    m = face_r10.measure(body, eyes, CFG, photo=False, log=lambda *a: None)
    pt = m["_pts"]
    V = _co(body)
    F = {"r10": {k: v for k, v in m.items() if not k.startswith("_") and isinstance(v, (int, float))}}
    # ---- 眼 ----
    for sg, sd in ((1, "R"), (-1, "L")):
        C, R, yf = face_r10.eye_fit(eyes, sg)
        f = face_r10.eye_fissure(tb, te, C, sg)
        def eye_y(x, z):
            h = te.ray_cast(Vector((x, C.y + 0.3, z)), Vector((0, -1, 0)))
            return h[0].y if h[0] is not None else C.y + R * 0.7
        F["pupil_" + sd] = [C.x, yf, C.z]
        F["eye_c_" + sd] = [C.x, C.y, C.z]
        F["eye_in_" + sd] = [sg * f["a0"], eye_y(sg * f["a0"], f["zin"]), f["zin"]]
        F["eye_out_" + sd] = [sg * f["a1"], eye_y(sg * f["a1"], f["zout"]), f["zout"]]
        k = min(f["top"], key=lambda a: abs(a - abs(C.x)))
        F["lid_top_" + sd] = [C.x, yf, f["top"][k]]; F["lid_bot_" + sd] = [C.x, yf, f["bot"][k]]
        F["eye_w_" + sd] = f["a1"] - f["a0"]
        F["eye_h_" + sd] = f["h"]
        F["eye_tilt_" + sd] = math.degrees(math.atan2(f["zout"] - f["zin"], f["a1"] - f["a0"]))
    F["ipd"] = F["pupil_R"][0] - F["pupil_L"][0]
    F["ez"] = (F["pupil_R"][2] + F["pupil_L"][2]) / 2
    F["icd"] = F["eye_in_R"][0] - F["eye_in_L"][0]
    # ---- 側面輪廓（face_r10 量法）----
    for k in ("N", "Prn", "Sn", "Ls", "Li", "Sl", "Pg", "Me", "Cm"):
        F[k.lower() if k != "N" else "nasion"] = [0.0, float(pt[k][0]), float(pt[k][1])]
    F["convexity"] = m["convexity"]; F["nasolabial"] = m["nasolabial"]; F["mentolabial"] = m["mentolabial"]
    F["eline_upper"] = m["eline_upper"]; F["eline_lower"] = m["eline_lower"]
    # ---- 鼻翼 ----
    for sg, sd in ((1, "R"), (-1, "L")):
        x, z, y = ala_groove(tb, F["sn"][2], sg)
        F["ala_" + sd] = [sg * x, y, z]
    F["ala_w"] = F["ala_R"][0] - F["ala_L"][0]
    # ---- 嘴：嘴角＝唇紅（lips 材質）最外側頂點；唇縫中點＝mouth_center 頂點 ----
    lv = _mat_verts(body, "lips")
    P = V[lv]
    cr = P[np.argmax(P[:, 0])]; cl = P[np.argmin(P[:, 0])]
    F["mouth_R"] = cr.tolist(); F["mouth_L"] = cl.tolist()
    LMI = CFG["face_landmarks"]
    F["stomion"] = V[LMI["mouth_center"]].tolist()
    F["mouth_hw_R"] = cr[0]; F["mouth_hw_L"] = -cl[0]
    # ---- 耳 ----
    ev = _mat_verts(body, "ears")
    E = V[ev]
    for sg, sd in ((1, "R"), (-1, "L")):
        Q = E[E[:, 0] * sg > 0]
        F["ear_" + sd] = dict(top=float(Q[:, 2].max()), bot=float(Q[:, 2].min()), front=float(Q[:, 1].max()),
                             back=float(Q[:, 1].min()), root=float(np.abs(Q[:, 0]).min()), out=float(np.abs(Q[:, 0]).max()))
        F["ear_top_" + sd] = Q[np.argmax(Q[:, 2])].tolist(); F["ear_bot_" + sd] = Q[np.argmin(Q[:, 2])].tolist()
        F["ear_front_" + sd] = Q[np.argmax(Q[:, 1])].tolist()
    return F


# ---------------------------------------------------------------- 目標
def targets(F, CFG, G):
    """每個特徵點的目標（世界座標 m）＋比例目標。眉毛只記目標（第 6 步畫在貼圖上）"""
    SF = CFG["sketch_features"]
    L = {k: v["z"] for k, v in G["front"]["lines"].items()}
    S = G["side"]
    ipd = F["ipd"]
    T = {}
    E = SF["eye"]
    w_t = E["w_ipd"] * ipd
    for sg, sd in ((1, "R"), (-1, "L")):
        px = F["pupil_" + sd][0]
        T["pupil_" + sd] = [px, F["pupil_" + sd][1], L["eye"]]
        a_in = E["icd_ipd"] * ipd / 2
        a_out = a_in + w_t
        dz = math.tan(math.radians(E["tilt"])) * w_t
        # 內外眼角高度：照目前（變換後）眼角相對瞳孔的高度關係，傾斜改成目標；用眼裂中點高度不變近似
        zin0 = F["eye_in_" + sd][2] - F["pupil_" + sd][2]; zout0 = F["eye_out_" + sd][2] - F["pupil_" + sd][2]
        zmid = (zin0 + zout0) / 2
        T["eye_in_" + sd] = [sg * a_in, F["eye_in_" + sd][1], L["eye"] + zmid - dz / 2]
        T["eye_out_" + sd] = [sg * a_out, F["eye_out_" + sd][1], L["eye"] + zmid + dz / 2]
        # 眉毛（只記）：眉頭在內眼角正上方、眉峰在外側虹膜邊緣上方；眉毛中心高度＝眉線（瞳孔上 13 mm，約離眼睛 12 mm）
        B = SF["brow"]
        bz = L["brow"]
        T["brow_head_" + sd] = [sg * a_in, None, bz + B.get("head_dz", 0) / 1000]
        T["brow_peak_" + sd] = [sg * (abs(px) + B["iris_r"] / 1000), None, bz + B.get("peak_dz", 0) / 1000]
    T["nasion"] = [0.0, F["nasion"][1] + SF["nasion"].get("dy", 0) / 1000, L["nasion"]]
    T["sn"] = [0.0, F["sn"][1], L["sn"]]
    aw = SF["nose"]["ala_w"] / 1000
    T["ala_R"] = [aw / 2, F["ala_R"][1], F["ala_R"][2]]; T["ala_L"] = [-aw / 2, F["ala_L"][1], F["ala_L"][2]]
    M = SF["mouth"]
    sto_z = L["sn"] - (L["sn"] - L["chin"]) / (1 + M["sto_ratio"])
    T["stomion"] = [0.0, F["stomion"][1], sto_z]
    hw = M["half_w"] / 1000
    T["mouth_R"] = [hw, F["mouth_R"][1], sto_z + (F["mouth_R"][2] - F["stomion"][2])]
    T["mouth_L"] = [-hw, F["mouth_L"][1], sto_z + (F["mouth_L"][2] - F["stomion"][2])]
    for sd, sg in (("R", 1), ("L", -1)):
        e = F["ear_" + sd]
        T["ear_" + sd] = dict(top=S["ear"]["top"], bot=S["ear"]["bot"], front=S["ear"]["front"])
    return T


# ---------------------------------------------------------------- 套用
def _objs(basemesh, parts):
    out = [(basemesh, "body")]
    for k, o in parts.items():
        if o is None or o is basemesh or o.type != "MESH":
            continue
        kind = "eyes" if o.name.endswith("_eyes") else ("lashes" if o.name.endswith("_eyelashes") else "other")
        out.append((o, kind))
    return out


class Body:
    """身體網格的快取：邊、鄰接（調和內插用）"""
    def __init__(self, o):
        self.o = o
        me = o.data
        ed = np.empty(len(me.edges) * 2, np.int64); me.edges.foreach_get("vertices", ed)
        self.ED = ed.reshape(-1, 2)
        self.n = len(me.vertices)

    def co(self):
        return _co(self.o)

    def set(self, P):
        mw = np.array(self.o.matrix_world)
        loc = (P - mw[:3, 3]) @ np.linalg.inv(mw[:3, :3]).T
        self.o.data.vertices.foreach_set("co", loc.ravel()); self.o.data.update()


def harmonic(body, Dfix, fixed, free, iters=None):
    """固定點（fixed）位移 Dfix，自由點（free）解拉普拉斯方程 L_ff X = −L_fc D_c（直接解，自由點最多幾千個）。
    調和內插：應變平均分散，不會在遮罩邊緣折出一圈稜線"""
    fi = np.where(free & ~fixed)[0]
    if len(fi) == 0:
        return Dfix.copy(), 0
    remap = -np.ones(body.n, np.int64); remap[fi] = np.arange(len(fi))
    A = np.zeros((len(fi), len(fi))); rhs = np.zeros((len(fi), 3))
    E = body.ED
    for a_, b_ in ((E[:, 0], E[:, 1]), (E[:, 1], E[:, 0])):
        m = remap[a_] >= 0
        ra = remap[a_[m]]; bb = b_[m]
        np.add.at(A, (ra, ra), 1.0)
        mf = remap[bb] >= 0
        np.add.at(A, (ra[mf], remap[bb[mf]]), -1.0)
        mc = ~mf & fixed[bb]
        np.add.at(rhs, ra[mc], Dfix[bb[mc]])
        # 其他（不在 fixed、也不在 free 的鄰點）＝位移 0（跟 fixed 0 一樣）
    A[np.diag_indices_from(A)] += 1e-9
    X = np.linalg.solve(A, rhs)
    out = Dfix.copy(); out[fi] = X
    return out, len(fi)


def apply_group(ctx, xf, name, support, core, rigid_side=None, slide=True, soft=0.0, log=print):
    """一塊五官：身體 core 照相似變換 xf 整塊動、support 外不動、中間調和內插（slide：漸進區只沿表面滑）；
    眼球、睫毛（rigid_side 那側）整塊照 xf；其他物件（頭髮、代理網格、眉毛網格）跟最近的皮膚點。
    support、core：身體頂點的 bool；support 也可以是 0～1 權重（滑動混合用）"""
    from face_sketch_planes import vnormals
    body = ctx["body"]
    P = body.co()
    ws = support.astype(float) if support.dtype == bool else support
    sup = ws > 0
    core = core & sup
    T = xf(P) - P
    Dfix = np.zeros_like(P); Dfix[core] = T[core]
    # support 外鄰接的一圈固定 0
    nb = np.zeros(body.n, bool)
    e = body.ED
    m = sup[e[:, 0]] & ~sup[e[:, 1]]; nb[e[m, 1]] = True
    m = sup[e[:, 1]] & ~sup[e[:, 0]]; nb[e[m, 0]] = True
    free = sup & ~core
    D, it = harmonic(body, Dfix, core | nb, free)
    D[~(sup | core)] = 0
    if soft > 0 and core.any():
        # 核心邊緣軟化：離核心 soft m 內，位移從「整塊」平滑過渡到調和解（核心邊緣不會有一條折線）
        from mathutils.kdtree import KDTree
        from mathutils import Vector
        ci = np.where(core)[0]
        kd = KDTree(len(ci))
        for i, j in enumerate(ci):
            kd.insert(Vector(P[j]), i)
        kd.balance()
        for i in np.where(free)[0]:
            d = kd.find(Vector(P[i]))[2]
            if d < soft:
                a = 1 - float(_ss(np.array(d / soft)))
                D[i] = a * T[i] + (1 - a) * D[i]
    if slide and (ctx.get("slide", True) or slide == "force"):
        N = vnormals(P, body.o)
        ring = free
        dn = (D * N).sum(1)
        # 漸進區：法線分量依「位移比例」保留（靠核心照動，靠外圈只沿表面滑）
        k = np.zeros(body.n)
        tn = np.linalg.norm(T, axis=1)
        k[ring] = np.clip(np.linalg.norm(D[ring], axis=1) / np.maximum(tn[ring], 1e-9), 0, 1)
        D[ring] -= ((1 - k[ring]) * dn[ring])[:, None] * N[ring]
    body.set(P + D)
    log("  %-8s 核心 %4d 點（整塊）、漸進 %4d 點（調和內插）、最大 %.2f mm" % (name, core.sum(), free.sum(), np.linalg.norm(D, axis=1).max() * 1000))
    # 其他物件
    from mathutils.kdtree import KDTree
    from mathutils import Vector
    mv = np.where(np.linalg.norm(D, axis=1) > 1e-7)[0]
    kd = None
    if len(mv):
        kd = KDTree(len(mv))
        for i, j in enumerate(mv):
            kd.insert(Vector(P[j]), i)
        kd.balance()
    for o, kind in ctx["objs"]:
        if kind == "body":
            continue
        Q = _co(o)
        if kind in ("eyes", "lashes"):
            if rigid_side is None:
                continue
            sel = Q[:, 0] * rigid_side > 0
            dq = np.zeros_like(Q); dq[sel] = xf(Q[sel]) - Q[sel]
        else:
            if kd is None:
                continue
            dq = np.zeros_like(Q)
            lo = P[mv].min(0) - 0.012; hi = P[mv].max(0) + 0.012
            for i in np.where(np.all((Q > lo) & (Q < hi), axis=1))[0]:
                res = kd.find_n(Vector(Q[i]), 4)
                if not res or res[0][2] > 0.012:
                    continue
                ws_ = 0; acc = np.zeros(3)
                for co_, j, dist in res:
                    ww = 1.0 / (dist + 0.001); acc += ww * D[mv[j]]; ws_ += ww
                dq[i] = acc / ws_ * (1 - float(_ss(np.array((res[0][2] - 0.006) / 0.006))))
        if np.abs(dq).max() > 0:
            mw = np.array(o.matrix_world)
            co = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
            co += dq @ np.linalg.inv(mw[:3, :3]).T
            o.data.vertices.foreach_set("co", co.ravel()); o.data.update()


def ear_support(P, ear_idx, fall):
    """離耳朵（材質 ears）fall m 內的權重（1 → 0）"""
    from mathutils.kdtree import KDTree
    from mathutils import Vector
    kd = KDTree(len(ear_idx))
    for i, j in enumerate(ear_idx):
        kd.insert(Vector(P[j]), i)
    kd.balance()
    out = np.zeros(len(P))
    lo = P[ear_idx].min(0) - fall; hi = P[ear_idx].max(0) + fall
    for i in np.where(np.all((P > lo) & (P < hi), axis=1))[0]:
        d = kd.find(Vector(P[i]))[2]
        if d < fall:
            out[i] = 1 - float(_ss(np.array(d / fall)))
    return out


def eye_core(P, eyes, sg, dist):
    """皮膚離眼球（同一側）dist m 內＝眼皮貼著眼球的部分（眼瞼緣、眼皮內面）→ 跟眼球整塊動"""
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    me = eyes.data
    V = _co(eyes)
    fs_ = [list(p.vertices) for p in me.polygons if V[list(p.vertices), 0].mean() * sg > 0]
    T = BVHTree.FromPolygons([Vector(v) for v in V], fs_)
    out = np.zeros(len(P), bool)
    c = V[V[:, 0] * sg > 0].mean(0)
    for i in np.where(np.linalg.norm(P - c, axis=1) < 0.035)[0]:
        h = T.find_nearest(Vector(P[i]), dist)
        if h[0] is not None:
            out[i] = True
    return out


def plan_and_apply(basemesh, parts, CFG, G, log=print):
    SF = CFG["sketch_features"]
    eyes = parts["eyes"]
    objs = _objs(basemesh, parts)
    ctx = dict(body=Body(basemesh), objs=objs, slide=SF.get("slide", True))
    def blob(P, cc, B):
        return blob_w(P, cc, np.array(B["core_r"]) / 1000, B["fall"] / 1000, B.get("p", 2.0))
    F0 = measure(basemesh, eyes, CFG, G)
    T = targets(F0, CFG, G)
    ez_line = G["front"]["lines"]["eye"]["z"]
    rep = dict(before=F0)
    # ===== 1. 眼（左右各一塊；樞紐＝瞳孔前緣再往前 pivot_dy；s＝目標眼寬÷目前眼寬；繞 y 軸轉，把傾斜改成目標；瞳孔放回眼線）=====
    E = SF["eye"]
    for sg, sd in ((1, "R"), (-1, "L")):
        # 左右用平均（網格本來對稱；眼裂量測是 0.25 mm 格，左右會差一格 → 用平均才不會做出不對稱）
        w_c = (F0["eye_w_R"] + F0["eye_w_L"]) / 2; w_t = E["w_ipd"] * F0["ipd"]
        s = w_t / w_c
        dth = (F0["eye_tilt_R"] + F0["eye_tilt_L"]) / 2 - E["tilt"]           # ＞0：外眼角往下
        R = rot_y(sg * dth)
        p = np.array(F0["pupil_" + sd])
        c = p + np.array([0, E["pivot_dy"] / 1000, 0])
        c2 = c.copy(); c2[2] = ez_line + (c[2] - p[2])
        xf = Xf(c, s, R, c2)
        core_c = p + np.array([sg * E["core_dx"], E["core_dy"], E["core_dz"]]) / 1000
        P = ctx["body"].co()
        sup = blob(P, core_c, E)
        core = eye_core(P, eyes, sg, E["rigid_mm"] / 1000)
        log("眼 %s：眼寬（左右平均）%.2f → %.2f mm（×%.3f）、傾斜 %.1f° → %.1f°（轉 %+.2f°）、瞳孔 z %+.2f mm"
            % (sd, w_c * 1000, w_t * 1000, s, dth + E["tilt"], E["tilt"], -dth, (c2[2] - c[2]) * 1000))
        apply_group(ctx, xf, "眼" + sd, sup, core, rigid_side=sg, soft=E.get("soft", 0) / 1000, log=log)
    # ===== 2. 鼻根（中線小塊平移：自動抓的最凹點 → 瞳孔上 2.5 mm）=====
    NS = SF["nasion"]
    F1 = measure(basemesh, eyes, CFG, G)
    n = np.array(F1["nasion"])
    tz = T["nasion"][2] - n[2]; ty = NS.get("dy", 0) / 1000
    xf = Xf(n, 1.0, None, n + np.array([0, ty, tz]))
    cc = n + np.array(NS.get("core_off", (0, 0, 0))) / 1000
    P = ctx["body"].co(); sup = blob(P, cc, NS)
    log("鼻根：z %+.2f mm（目前在瞳孔 %+.2f → 目標 %+.2f）、y %+.2f mm" % (tz * 1000, (n[2] - F1["ez"]) * 1000, (T["nasion"][2] - F1["ez"]) * 1000, ty * 1000))
    apply_group(ctx, xf, "鼻根", sup, sup >= 0.999, log=log)
    # ===== 3. 鼻（下半鼻：鼻頭、鼻翼、鼻小柱；樞紐＝鼻底中點（鼻翼溝深度）；s＝目標鼻翼寬÷目前；鼻底留在鼻底線）=====
    NO = SF["nose"]
    F2 = measure(basemesh, eyes, CFG, G)
    s = NO["ala_w"] / 1000 / F2["ala_w"]
    c = np.array([0.0, (F2["ala_R"][1] + F2["ala_L"][1]) / 2, F2["sn"][2]])
    c2 = c + np.array([0, NO.get("dy", 0) / 1000, G["front"]["lines"]["sn"]["z"] - F2["sn"][2]])       # dy＝整塊往後（−）／前（＋），調鼻唇角、E-line
    xf = Xf(c, s, None, c2)
    cc = np.array([0.0, c[1], c[2]]) + np.array(NO["core_off"]) / 1000
    P = ctx["body"].co(); sup = blob(P, cc, NO)
    log("鼻：鼻翼寬 %.2f → %.2f mm（×%.3f）、鼻底 z %+.2f mm" % (F2["ala_w"] * 1000, NO["ala_w"], s, (c2[2] - c[2]) * 1000))
    apply_group(ctx, xf, "鼻", sup, sup >= 0.999, soft=NO.get("soft", 0) / 1000, log=log)
    # ===== 4. 嘴（樞紐＝唇縫中點、深度取前緣與嘴角中間；s＝目標嘴角半寬÷目前；唇縫放到目標高度；前後移到 E-line 平均＝目標平均）=====
    MO = SF["mouth"]
    F3 = measure(basemesh, eyes, CFG, G)
    hw = (F3["mouth_hw_R"] + F3["mouth_hw_L"]) / 2
    s = MO["half_w"] / 1000 / hw
    st = np.array(F3["stomion"])
    c = np.array([0.0, (st[1] + (F3["mouth_R"][1] + F3["mouth_L"][1]) / 2) / 2, st[2]])
    # E-line：Prn–Pg 連線，Ls、Li 先照縮放預測，再算要往前後移多少（沿 y）
    prn = np.array(F3["prn"][1:]); pg = np.array(F3["pg"][1:])
    d = pg - prn; nrm = np.array([d[1], -d[0]]) / np.linalg.norm(d)
    if nrm[0] < 0: nrm = -nrm
    def el(q):
        return float((q - prn) @ nrm) * 1000
    pls = c[1:] + s * (np.array(F3["ls"][1:]) - c[1:]); pli = c[1:] + s * (np.array(F3["li"][1:]) - c[1:])
    tz = T["stomion"][2] - st[2]
    pls[1] += tz; pli[1] += tz
    cur = (el(pls) + el(pli)) / 2; tgt = (MO["eline_upper"] + MO["eline_lower"]) / 2 + MO.get("eline_bias", 0.0)
    ty = (tgt - cur) / 1000 / nrm[0] + MO.get("dy", 0) / 1000
    xf = Xf(c, s, None, c + np.array([0, ty, tz]))
    cc = c + np.array(MO["core_off"]) / 1000
    P = ctx["body"].co(); sup = blob(P, cc, MO)
    lipc = np.zeros(len(P), bool); lipc[_mat_verts(basemesh, "lips")] = True
    log("嘴：嘴角半寬 %.2f → %.2f mm（×%.3f）、唇縫 z %+.2f、y %+.2f mm（E-line 平均 %+.2f → %+.2f）"
        % (hw * 1000, MO["half_w"], s, tz * 1000, ty * 1000, (F3["eline_upper"] + F3["eline_lower"]) / 2, tgt))
    apply_group(ctx, xf, "嘴", sup, (sup >= 0.999) | lipc, soft=MO.get("soft", 0) / 1000, log=log)
    # ===== 5. 耳（左右；樞紐＝耳朵前下角（耳根 x）；s＝目標高÷目前高；上緣到眉線、下緣到鼻底線、前緣到輔助線）=====
    EA = SF["ear"]
    for sg, sd in ((1, "R"), (-1, "L")):
        e = F3["ear_" + sd]; t = T["ear_" + sd]
        hh = ((F3["ear_R"]["top"] - F3["ear_R"]["bot"]) + (F3["ear_L"]["top"] - F3["ear_L"]["bot"])) / 2
        s = (t["top"] - t["bot"]) / hh
        c = np.array([sg * e["root"], e["front"], e["bot"]])
        c2 = np.array([sg * e["root"], t["front"], t["bot"]])
        xf = Xf(c, s, None, c2)
        P = ctx["body"].co()
        ev = _mat_verts(basemesh, "ears"); ev = ev[P[ev, 0] * sg > 0]
        sup = ear_support(P, ev, EA["fall"] / 1000)
        core = np.zeros(len(P), bool); core[ev] = True
        log("耳 %s：高 %.1f → %.1f mm（×%.3f）、下緣 %+.2f、前緣 %+.2f mm" % (sd, (e["top"] - e["bot"]) * 1000, (t["top"] - t["bot"]) * 1000, s, (t["bot"] - e["bot"]) * 1000, (t["front"] - e["front"]) * 1000))
        apply_group(ctx, xf, "耳" + sd, sup, core, slide="force" if EA.get("slide", True) else False, log=log)
    # ===== 6. 嘴唇閉合（唇縫焊回：face_r09.lip_weld，嘴角用 lips 材質最外側頂點）=====
    if SF.get("lip_seal"):
        import face_r09
        F4 = measure(basemesh, eyes, CFG, G)
        V = _co(basemesh)
        lv = _mat_verts(basemesh, "lips")
        iR = int(lv[np.argmax(V[lv, 0])]); iL = int(lv[np.argmin(V[lv, 0])])
        cfg2 = dict(lip_weld=SF["lip_seal"], face_landmarks=dict(CFG["face_landmarks"], mouth_R=iR, mouth_L=iL))
        face_r09.lip_weld(basemesh, cfg2)
    # ===== 7. 殘差修正（只平移，同樣的遮罩）：瞳孔高度、鼻根、鼻底、唇縫 =====
    for it in range(SF.get("fix_passes", 1)):
        Fc = measure(basemesh, eyes, CFG, G)
        for sg, sd in ((1, "R"), (-1, "L")):
            p = np.array(Fc["pupil_" + sd]); dz = ez_line - p[2]
            if abs(dz) > 0.00005:
                core_c = p + np.array([sg * E["core_dx"], E["core_dy"], E["core_dz"]]) / 1000
                P = ctx["body"].co()
                apply_group(ctx, Xf(p, 1, None, p + [0, 0, dz]), "修正眼" + sd, blob(P, core_c, E), eye_core(P, eyes, sg, E["rigid_mm"] / 1000), rigid_side=sg, log=log)
        n = np.array(Fc["nasion"]); dz = T["nasion"][2] - n[2]
        if abs(dz) > 0.0003:
            cc = n + np.array(NS.get("core_off", (0, 0, 0))) / 1000
            P = ctx["body"].co(); w_ = blob(P, cc, NS)
            apply_group(ctx, Xf(n, 1, None, n + [0, 0, dz]), "修正鼻根", w_, w_ >= 0.999, log=log)
        sn = np.array(Fc["sn"]); dz = G["front"]["lines"]["sn"]["z"] - sn[2]
        if abs(dz) > 0.0002:
            cc = np.array([0.0, (Fc["ala_R"][1] + Fc["ala_L"][1]) / 2, sn[2]]) + np.array(NO["core_off"]) / 1000
            P = ctx["body"].co(); w_ = blob(P, cc, NO)
            apply_group(ctx, Xf(sn, 1, None, sn + [0, 0, dz]), "修正鼻底", w_, w_ >= 0.999, log=log)
        st = np.array(Fc["stomion"]); dz = T["stomion"][2] - st[2]
        if abs(dz) > 0.0002:
            cc = np.array([0.0, st[1], st[2]]) + np.array(MO["core_off"]) / 1000
            P = ctx["body"].co(); w_ = blob(P, cc, MO)
            lipc = np.zeros(len(P), bool); lipc[_mat_verts(basemesh, "lips")] = True
            apply_group(ctx, Xf(st, 1, None, st + [0, 0, dz]), "修正唇縫", w_, (w_ >= 0.999) | lipc, log=log)
    return rep


def apply_features(basemesh, parts, CFG, verbose=True):
    from face_sketch_planes import load_guides
    G = load_guides()
    lines = []
    plan_and_apply(basemesh, parts, CFG, G, log=lines.append)
    if verbose:
        print("== 五官定位（第 4 步）")
        for l in lines:
            print("  " + l)


# ---------------------------------------------------------------- 評估（誤差表＋投影）
def report(F, T, G, CFG):
    """每個特徵點誤差（mm）＋比例表"""
    SF = CFG["sketch_features"]
    L = {k: v["z"] for k, v in G["front"]["lines"].items()}
    S = G["side"]
    mm = lambda a: a * 1000
    feats = {}
    def add(name, act, tgt, axes="xz", note=""):
        a = np.array(act, float); t = np.array([np.nan if v is None else v for v in tgt], float)
        idx = {"x": 0, "y": 1, "z": 2}
        d = {ax: mm(a[idx[ax]] - t[idx[ax]]) for ax in axes}
        feats[name] = dict(actual_mm=[round(mm(v), 2) for v in a], target_mm=[None if v != v else round(mm(v), 2) for v in t],
                           err_mm={k: round(v, 2) for k, v in d.items()}, err=round(float(np.sqrt(sum(v * v for v in d.values()))), 2), note=note)
    for sd in ("R", "L"):
        add("瞳孔_" + sd, F["pupil_" + sd], T["pupil_" + sd], "z", "瞳孔在眼線上")
        add("內眼角_" + sd, F["eye_in_" + sd], T["eye_in_" + sd], "xz")
        add("外眼角_" + sd, F["eye_out_" + sd], T["eye_out_" + sd], "xz")
        add("鼻翼_" + sd, F["ala_" + sd], T["ala_" + sd], "x")
        add("嘴角_" + sd, F["mouth_" + sd], T["mouth_" + sd], "xz")
        e = F["ear_" + sd]
        add("耳上緣_" + sd, F["ear_top_" + sd], [None, None, S["ear"]["top"]], "z", "眉線")
        add("耳下緣_" + sd, F["ear_bot_" + sd], [None, None, S["ear"]["bot"]], "z", "鼻底線")
        add("耳前緣_" + sd, F["ear_front_" + sd], [None, S["ear"]["front"], None], "y", "側面輔助線")
    add("鼻根", F["nasion"], T["nasion"], "z", "側面最凹點，目標瞳孔上 2.5 mm")
    add("鼻底", F["sn"], T["sn"], "z", "鼻底線")
    add("唇縫", F["stomion"], T["stomion"], "z", "嘴線（上唇：下唇＋下巴 1:%.2f 的位置）" % SF["mouth"]["sto_ratio"])
    ipd = F["ipd"]
    R = {}
    def rt(name, act, tgt, lo=None, hi=None, unit=""):
        ok = None
        if lo is not None and hi is not None:
            ok = bool(lo - 1e-9 <= act <= hi + 1e-9)
        R[name] = dict(actual=round(float(act), 3), target=tgt, ok=ok, unit=unit)
    rt("瞳距 mm", mm(ipd), "%.1f（輔助線錨點）" % mm(G["anchor"]["ipd"]), unit="mm")
    for sd in ("R", "L"):
        rt("眼寬÷瞳距 " + sd, F["eye_w_" + sd] / ipd, "0.45", 0.44, 0.46)
        rt("眼寬 mm " + sd, mm(F["eye_w_" + sd]), "%.1f" % (0.45 * mm(ipd)), unit="mm")
        rt("眼角傾斜 ° " + sd, F["eye_tilt_" + sd], "5～7°", 5.0, 7.0, "°")
        rt("外眼角比內眼角高 mm " + sd, mm(F["eye_out_" + sd][2] - F["eye_in_" + sd][2]), "1～1.5（與 5～7° 衝突，見說明）", unit="mm")
        rt("眼裂高÷眼寬 " + sd, F["eye_h_" + sd] / F["eye_w_" + sd], "0.28～0.31（s5_plan）", 0.28, 0.31, unit="")
    rt("內眼角距÷瞳距", F["icd"] / ipd, "0.57～0.59", 0.57, 0.59)
    rt("內眼角距 mm", mm(F["icd"]), "%.1f～%.1f" % (0.57 * mm(ipd), 0.59 * mm(ipd)), unit="mm")
    rt("鼻根在瞳孔上 mm", mm(F["nasion"][2] - F["ez"]), "+2.5", 2.0, 3.0, "mm")
    rt("鼻底−鼻底線 mm", mm(F["sn"][2] - L["sn"]), "0", -0.5, 0.5, "mm")
    rt("鼻翼寬 mm", mm(F["ala_w"]), "33～34", 33.0, 34.0, "mm")
    rt("鼻翼寬÷內眼角距", F["ala_w"] / F["icd"], "約 1.0（研究 0.85～1.05）", 0.85, 1.05)
    rt("側面凸度 n-prn-pg °", F["convexity"], "140～143°（s5_plan）", 140.0, 143.0, "°")
    rt("鼻唇角 °", F["nasolabial"], "96～100°", 96.0, 100.0, "°")
    rt("唇縫−嘴線 mm", mm(F["stomion"][2] - L["mouth"]), "0", -0.5, 0.5, "mm")
    for sd in ("R", "L"):
        rt("嘴角半寬 mm " + sd, mm(F["mouth_hw_" + sd]), "22.5", 22.0, 23.0, "mm")
    mw = F["mouth_hw_R"] + F["mouth_hw_L"]
    rt("嘴寬÷瞳距", mw / ipd, "0.73～0.75（s5_plan）", 0.73, 0.75)
    rt("E-line 上唇 mm", F["eline_upper"], "−2～0（s5_plan）", -2.0, 0.0, "mm")
    rt("E-line 下唇 mm", F["eline_lower"], "−0.5～+1.5（s5_plan）", -0.5, 1.5, "mm")
    up = F["sn"][2] - F["stomion"][2]; lo = F["stomion"][2] - L["chin"]
    rt("上唇：下唇＋下巴（sn-sto : sto-me，用下巴底線）", lo / up, "1 : 2（範圍 1.8～2.2）", 1.8, 2.2)
    rt("  sn-sto mm", mm(up), "", unit="mm"); rt("  sto-me mm", mm(lo), "", unit="mm")
    # 5b 補進 errors.json（MEASURES X7）：face_r10.measure 已經算、之前沒寫出來的
    r10 = F.get("r10", {})
    if "mentolabial" in F: rt("頦唇角 Li-Sl-Pg °", F["mentolabial"], "122～131°（RESEARCH-face-proportions）", 122.0, 131.0, unit="°")
    if "face_index" in r10: rt("臉型指數 N-Me÷雙顴寬×100（r10 量法）", r10["face_index"], "參考（設計 87.5）")
    if "Sn_Pg_over_N_Sn" in r10: rt("Sn-Pg÷N-Sn", r10["Sn_Pg_over_N_Sn"], "1.00～1.05（研究）", 1.00, 1.05)
    if "bizyg" in r10: rt("雙顴寬 mm（鼻翼高度頂點最外，r10）", r10["bizyg"], "參考", unit="mm")
    if "lip_upper_h" in r10: rt("上唇紅高 mm（r10：中線 lips 頂點最高 − 唇縫 F7 高）", r10["lip_upper_h"], "參考；5b 驗收用 lip_metrics 的 upper_red_h", unit="mm")
    for sd in ("R", "L"):
        e = F["ear_" + sd]
        rt("耳上緣−眉線 mm " + sd, mm(e["top"] - S["ear"]["top"]), "0", -1.0, 1.0, "mm")
        rt("耳下緣−鼻底線 mm " + sd, mm(e["bot"] - S["ear"]["bot"]), "0", -1.0, 1.0, "mm")
        rt("耳前緣 mm " + sd, mm(e["front"] - S["ear"]["front"]), "0", -1.0, 1.0, "mm")
    # 左右對稱：同一特徵點 x 鏡像、z、y 差
    asym = {}
    # 鼻翼溝、耳朵上下緣是「最外／最高的那個頂點」，z、y 會跳格 → 只比主要的軸
    for a, b, ax in (("eye_in", "內眼角", (0, 2)), ("eye_out", "外眼角", (0, 2)), ("pupil", "瞳孔", (0, 2)), ("ala", "鼻翼", (0,)), ("mouth", "嘴角", (0, 2)),
                     ("ear_top", "耳上緣", (2,)), ("ear_bot", "耳下緣", (2,)), ("ear_front", "耳前緣", (1,))):
        r_, l_ = np.array(F[a + "_R"]), np.array(F[a + "_L"]) * np.array([-1, 1, 1])
        asym[b] = round(float(np.abs(r_ - l_)[list(ax)].max()) * 1000, 2)
    rt("左右不對稱最大 mm", max(asym.values()), "≤ 0.5", 0.0, 0.5, "mm")
    return feats, R, asym


def brow_targets(F, T):
    out = {}
    for sd in ("R", "L"):
        for k in ("brow_head_", "brow_peak_"):
            x, _, z = T[k + sd]
            out[k + sd] = dict(x_mm=round(x * 1000, 2), z_mm=round(z * 1000, 2), z_rel_pupil_mm=round((z - F["pupil_" + sd][2]) * 1000, 2))
    out["說明"] = "眉頭＝內眼角正上方；眉峰＝外側虹膜邊緣上方（瞳孔外 iris_r mm）；高度＝眉毛中心（眉線＝瞳孔上 13 mm，約離眼睛 12 mm）。眉毛畫在貼圖上，第 6 步照這裡的位置畫。"
    return out


def eval_measure(TAG):
    """第一次（face_sketch_eval 之前，材質還在）：量五官、投影三個視角（自己建相機），存 features_meta.json"""
    import bpy
    from bpy_extras.object_utils import world_to_camera_view
    from mathutils import Vector
    from common import load_cfg
    CFG = load_cfg()
    from face_sketch_planes import load_guides
    G = load_guides()
    nm = CFG["name"]
    body = bpy.data.objects[nm + "_body"]; eyes = bpy.data.objects[nm + "_eyes"]
    OUT = os.path.join(SK, TAG)
    F = measure(body, eyes, CFG, G)
    T = targets(F, CFG, G)
    feats, R, asym = report(F, T, G, CFG)
    bt = brow_targets(F, T)
    os.makedirs(OUT, exist_ok=True)
    print("== 五官特徵點誤差（模型 − 目標，mm）")
    for k, v in feats.items():
        print("  %-10s %s  |%.2f|" % (k, " ".join("%s %+6.2f" % (a, b) for a, b in v["err_mm"].items()), v["err"]))
    print("== 比例（實測／目標）")
    for k, v in R.items():
        print("  %-44s %8.3f   目標 %-22s %s" % (k, v["actual"], v["target"], "" if v["ok"] is None else ("OK" if v["ok"] else "!!")))
    print("== 左右不對稱 mm", asym)
    # ---- 投影（照 face_sketch_eval 的相機）----
    sc = bpy.context.scene
    sc.render.resolution_x = sc.render.resolution_y = 1408; sc.render.resolution_percentage = 100
    cd = bpy.data.cameras.new("F4cam"); cd.type = "ORTHO"; cd.clip_end = 10
    cam = bpy.data.objects.new("F4cam", cd); sc.collection.objects.link(cam)
    ez = G["anchor"]["pupil_z"]; ipd = G["anchor"]["ipd"]; py = G["anchor"]["pupil_y"]
    Lz = {k: v["z"] for k, v in G["front"]["lines"].items()}
    PPM_F = 358.0 / ipd; PPM_S = (1093 - 558) / (ez - Lz["chin"])
    def setcam(view):
        if view == "front":
            cd.ortho_scale = 1408 / PPM_F; cam.location = (0.0, 2.0, ez - (704 - 572) / PPM_F)
            cam.rotation_euler = (math.radians(90), 0, math.radians(180))
        elif view == "side":
            cd.ortho_scale = 1408 / PPM_S; cam.location = (2.0, py - (1080 - 704) / PPM_S, ez - (704 - 558) / PPM_S)
            cam.rotation_euler = (math.radians(90), 0, math.radians(90))
        else:
            a = math.radians(35.0); cd.ortho_scale = 1408 / PPM_F
            c0 = Vector((0.0, py - 0.075, ez - 0.035)); cam.location = c0 + Vector((math.sin(a), math.cos(a), 0)) * 2.0
            cam.rotation_euler = (math.radians(90), 0, math.radians(180) - a)
        bpy.context.view_layer.update()
    pts = {}
    # 每個特徵：(名稱, 實際 3D, 目標 3D（缺的軸用實際補）, 哪些視角)
    def fill(t, a):
        return [a[i] if t[i] is None else t[i] for i in range(3)]
    items = []
    for sd in ("R", "L"):
        items += [("pupil_" + sd, F["pupil_" + sd], T["pupil_" + sd]), ("eye_in_" + sd, F["eye_in_" + sd], T["eye_in_" + sd]),
                  ("eye_out_" + sd, F["eye_out_" + sd], T["eye_out_" + sd]), ("ala_" + sd, F["ala_" + sd], T["ala_" + sd]),
                  ("mouth_" + sd, F["mouth_" + sd], T["mouth_" + sd]),
                  ("ear_top_" + sd, F["ear_top_" + sd], [None, None, G["side"]["ear"]["top"]]),
                  ("ear_bot_" + sd, F["ear_bot_" + sd], [None, None, G["side"]["ear"]["bot"]]),
                  ("ear_front_" + sd, F["ear_front_" + sd], [None, G["side"]["ear"]["front"], None])]
        # 眉毛目標：投到皮膚上（正前方射線）
        import face_r10
        tb = face_r10._tree(body.data, face_r10._inbody(body))
        for k in ("brow_head_", "brow_peak_"):
            x, _, z = T[k + sd]
            h = tb.ray_cast(Vector((x, 0.5, z)), Vector((0, -1, 0)))
            y = h[0].y if h[0] is not None else F["pupil_" + sd][1]
            items.append((k + sd, None, [x, y + 0.0005, z]))
    for k in ("nasion", "sn", "stomion", "prn", "ls", "li", "pg"):
        items.append((k, F[k], T.get(k, F[k])))
    for view in ("front", "side", "q34"):
        setcam(view)
        pv = {}
        for name, a, t in items:
            rec = {}
            for lab, p in (("a", a), ("t", None if t is None else fill(t, a if a is not None else t))):
                if p is None: continue
                v = world_to_camera_view(sc, cam, Vector(p))
                rec[lab] = (float(v.x * 1408), float((1 - v.y) * 1408))
            pv[name] = rec
        pts[view] = pv
    meta = dict(tag=TAG, pts=pts, ratios=R, feats=feats, asym=asym,
                front=os.path.join(OUT, "front_guides.png"), side=os.path.join(OUT, "side_guides.png"), q34=os.path.join(OUT, "q34_guides.png"))
    meta["brow_targets"] = bt
    json.dump(meta, open(os.path.join(OUT, "features_meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    bpy.data.objects.remove(cam)


def eval_label(TAG):
    """第二次（face_sketch_eval 拍完圖之後）：把五官誤差併進 errors.json（保留外輪廓誤差，確認大面沒被破壞），叫系統 python 畫標記"""
    OUT = os.path.join(SK, TAG)
    M = json.load(open(os.path.join(OUT, "features_meta.json"), encoding="utf-8"))
    ep = os.path.join(OUT, "errors.json")
    old = json.load(open(ep, encoding="utf-8")) if os.path.isfile(ep) else {}
    json.dump(dict(features=M["feats"], ratios=M["ratios"], asymmetry_mm=M["asym"], brow_targets=M["brow_targets"],
                   contour=old.get("contour"), angles=old.get("angles"), guide_lines_s3_style=old.get("features")),
              open(ep, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(M["brow_targets"], open(os.path.join(SK, "brow_targets_%s.json" % TAG), "w", encoding="utf-8"), ensure_ascii=False, indent=1)   # 每輪各自一份（不蓋掉 s4 的）
    import subprocess
    r = subprocess.run(["python", "-X", "utf8", os.path.abspath(__file__), "label", OUT], capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(r.stdout[-3000:], r.stderr[-3000:])




# ---------------------------------------------------------------- 畫標記（系統 python，PIL）
def label_features(out):
    from PIL import Image, ImageDraw
    _argv = sys.argv; sys.argv = [_argv[0]]          # face_sketch_guides 在 import 時會看 argv[1]=="label"（它自己的標籤），先藏起來
    import face_sketch_guides as fg
    sys.argv = _argv
    M = json.load(open(os.path.join(out, "features_meta.json"), encoding="utf-8"))
    TAG = M["tag"]; P = M["pts"]
    ref = json.load(open(os.path.join(CHARS, "face_loop", "ref_photo_landmarks.json"), encoding="utf-8"))
    f = fg.font(24); fs_ = fg.font(22)
    COLS = dict(pupil=(0, 230, 255), eye_in=(0, 230, 255), eye_out=(0, 230, 255), ala=(255, 210, 0), mouth=(255, 90, 200), stomion=(255, 90, 200),
                ear_top=(255, 140, 0), ear_bot=(255, 140, 0), ear_front=(255, 140, 0), brow_head=(120, 255, 120), brow_peak=(120, 255, 120),
                nasion=(255, 210, 0), sn=(255, 210, 0), prn=(255, 255, 255), ls=(255, 90, 200), li=(255, 90, 200), pg=(255, 255, 255))
    def col(name):
        for k, c in COLS.items():
            if name.startswith(k): return c
        return (255, 255, 255)
    def mark(d, pv, names=None, only_target=False):
        for name, rec in pv.items():
            if names and not any(name.startswith(n) for n in names): continue
            c = col(name)
            if "t" in rec:
                u, v = rec["t"]
                d.line([(u - 9, v - 9), (u + 9, v + 9)], fill=(255, 255, 255), width=3); d.line([(u - 9, v + 9), (u + 9, v - 9)], fill=(255, 255, 255), width=3)
                d.line([(u - 9, v - 9), (u + 9, v + 9)], fill=(20, 20, 20), width=1); d.line([(u - 9, v + 9), (u + 9, v - 9)], fill=(20, 20, 20), width=1)
            if "a" in rec and not only_target:
                u, v = rec["a"]
                d.ellipse([u - 6, v - 6, u + 6, v + 6], fill=c, outline=(0, 0, 0), width=2)
                if "t" in rec:
                    d.line([rec["a"], rec["t"]], fill=c, width=2)
    def legend(d, y=1300):
        fg.label(d, (20, y), "● 實際位置　× 目標位置（青＝眼、黃＝鼻、粉＝嘴、橘＝耳、綠＝眉毛目標（第 6 步畫））", (255, 255, 255), fs_)
    # 模型三張
    R = M["ratios"]
    def g(k): return R[k]["actual"] if k in R else float("nan")
    lines_front = [
        "眼寬÷瞳距 %.3f／%.3f（0.45）、內眼角距÷瞳距 %.3f（0.57～0.59）、傾斜 %.1f°／%.1f°（5～7）" % (g("眼寬÷瞳距 R"), g("眼寬÷瞳距 L"), g("內眼角距÷瞳距"), g("眼角傾斜 ° R"), g("眼角傾斜 ° L")),
        "鼻翼寬 %.1f mm（33～34）、嘴角半寬 %.1f／%.1f（22.5）、嘴寬÷瞳距 %.3f（0.74）" % (g("鼻翼寬 mm"), g("嘴角半寬 mm R"), g("嘴角半寬 mm L"), g("嘴寬÷瞳距")),
    ]
    im = Image.open(M["front"]).convert("RGB"); d = ImageDraw.Draw(im)
    mark(d, P["front"], ["pupil", "eye_in", "eye_out", "ala", "mouth", "stomion", "brow", "sn", "nasion"])
    for i, t in enumerate(lines_front):
        fg.label(d, (20, 300 + i * 30), t, (255, 255, 255), fs_)
    legend(d, 360)
    im.save(M["front"]); front_m = im
    im = Image.open(M["side"]).convert("RGB"); d = ImageDraw.Draw(im)
    mark(d, P["side"], ["pupil_R", "eye_out_R", "nasion", "sn", "prn", "ls", "li", "pg", "stomion", "ear_top_R", "ear_bot_R", "ear_front_R", "brow_peak_R"])
    fg.label(d, (20, 260), "鼻根在瞳孔上 %+.1f mm（+2.5）、凸度 %.1f°（≧143）、鼻唇角 %.1f°（96～100）" % (g("鼻根在瞳孔上 mm"), g("側面凸度 n-prn-pg °"), g("鼻唇角 °")), (255, 255, 255), fs_)
    fg.label(d, (20, 290), "E-line 上 %+.1f（-1）下 %+.1f（+1）mm、上唇：下唇＋下巴 1:%.2f（1:2）" % (g("E-line 上唇 mm"), g("E-line 下唇 mm"), g("上唇：下唇＋下巴（sn-sto : sto-me，用下巴底線）")), (255, 255, 255), fs_)
    legend(d, 320)
    im.save(M["side"]); side_m = im
    im = Image.open(M["q34"]).convert("RGB"); d = ImageDraw.Draw(im)
    mark(d, P["q34"], ["pupil", "eye_in", "eye_out", "ala", "mouth", "stomion", "nasion", "sn", "brow", "ear_top_R", "ear_bot_R"])
    legend(d, 150)
    im.save(M["q34"]); q34_m = im
    # 照片三張：照片特徵點（實際）＋模型目標投影（正面、側面跟灰模同構圖）
    pf = Image.open(os.path.join(SK, "photo_front_planes.png")).convert("RGB")
    pq = Image.open(os.path.join(SK, "photo_q34_planes.png")).convert("RGB")
    ps = Image.open(os.path.join(SK, "photo_side_planes.png")).convert("RGB")
    def photo_marks(im_, lm, keys):
        d = ImageDraw.Draw(im_)
        for k, (u, v) in lm.items():
            if not any(k.startswith(x) for x in keys): continue
            c = col(k.replace("mouth_center", "stomion").replace("nose_tip", "prn").replace("lower_lip", "li"))
            d.ellipse([u - 6, v - 6, u + 6, v + 6], fill=c, outline=(0, 0, 0), width=2)
        return d
    d = photo_marks(pf, ref["front"], ["pupil", "eye_in", "eye_out", "ala", "mouth", "brow_head", "brow_peak"])
    mark(d, P["front"], ["pupil", "eye_in", "eye_out", "ala", "mouth", "stomion", "brow", "sn", "nasion"], only_target=True)
    fg.label(d, (20, 1330), "● 照片特徵點　× 模型的目標位置（同構圖投影）", (255, 255, 255), fs_)
    sr = {k: v for k, v in ref["side_raw"].items()}
    d = photo_marks(ps, sr, ["pupil", "eye_out", "nasion", "nose_tip", "mouth_center", "lower_lip", "ear_top", "ear_bot", "brow_peak"])
    mark(d, P["side"], ["pupil_R", "eye_out_R", "nasion", "sn", "stomion", "ear_top_R", "ear_bot_R", "ear_front_R", "brow_peak_R"], only_target=True)
    fg.label(d, (20, 1290), "● 照片特徵點　× 模型的目標位置（同構圖投影）", (255, 255, 255), fs_)
    d = photo_marks(pq, ref["q34R"], ["pupil", "eye_in", "eye_out", "ala", "mouth", "brow_head", "brow_peak", "ear_top", "ear_bot"])
    fg.label(d, (20, 150), "● 照片特徵點（3/4 照片構圖不同，不投目標）", (255, 255, 255), fs_)
    H = 704
    cmp_ = Image.new("RGB", (H * 2, H * 3), (40, 40, 40))
    for i, im_ in enumerate((pf, front_m, pq, q34_m, ps, side_m)):
        cmp_.paste(im_.convert("RGB").resize((H, H), Image.LANCZOS), ((i % 2) * H, (i // 2) * H))
    d = ImageDraw.Draw(cmp_)
    for i, t in enumerate(("照片＋輔助線＋特徵點（正面）", "灰模＋輔助線＋五官目標／實際（正面）", "照片＋特徵點（3/4）", "灰模＋五官目標／實際（3/4）",
                           "照片＋輔助線＋特徵點（側面）", "灰模＋輔助線＋五官目標／實際（側面）")):
        fg.label(d, ((i % 2) * H + 12, (i // 2) * H + 50), t, (255, 255, 255), fg.font(26))
    cmp_.save(os.path.join(out, "compare_%s.png" % TAG))
    # 五官近拍對照（正面裁切，放大）：照片｜灰模
    def crop(im_, box): return im_.crop(box).resize((704, int(704 * (box[3] - box[1]) / (box[2] - box[0]))), Image.LANCZOS)
    box = (330, 380, 1078, 1100)
    a = crop(pf, box); b = crop(front_m, box)
    cl = Image.new("RGB", (1408, a.size[1]), (40, 40, 40)); cl.paste(a, (0, 0)); cl.paste(b, (704, 0))
    cl.save(os.path.join(out, "closeup_front_%s.png" % TAG))
    print("標籤完成（五官）", out)


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    if len(argv) >= 2 and argv[0] == "label":
        sys.stdout.reconfigure(encoding="utf-8")
        label_features(argv[1]); sys.exit(0)
    import bpy
    os.environ.setdefault("CHAR", "01")
    from common import load_cfg
    if argv and argv[0] == "apply":
        CFG = load_cfg()
        nm = CFG["name"]
        body = bpy.data.objects[nm + "_body"]
        parts = {k: bpy.data.objects.get(nm + "_" + k) for k in ("eyes", "eyelashes", "eyebrows", "hair", "proxy")}
        apply_features(body, parts, CFG)
        if len(argv) > 1:
            bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(argv[1]), copy=True)
            print("存檔", argv[1])
    elif "features" in argv:
        ns = bpy.app.driver_namespace
        if not ns.get("sk4_measured"):
            eval_measure(argv[0]); ns["sk4_measured"] = True
        else:
            eval_label(argv[0])
