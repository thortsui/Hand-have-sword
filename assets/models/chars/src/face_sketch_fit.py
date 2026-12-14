# 打草稿第 2 步：解包覆晶格的控制點位移，讓頭的外輪廓對上輔助線（五官不單獨動，整塊跟著晶格走）
# 執行（assets/models/chars 底下）：
#   1) SKETCH_DUMP=1 python src/run_all.py 01 body body      → src/work/01-hero_prelattice.blend（晶格之前的中性素臉）
#   2) "/c/Program Files/Blender Foundation/Blender 4.2/blender.exe" -b src/work/01-hero_prelattice.blend --python src/face_sketch_fit.py
#      → face_sketch/lattice_s2.json（cfg_01.py 的 sketch_lattice.file 指到這裡；build_body 重跑就會套用）
# 作法：晶格（B-spline）的變形對控制點是線性的 → 先用 Blender 量出每個控制點對每個頂點的權重 W，
#       再用高斯-牛頓迭代：量目前輪廓 → 每條輔助線一列方程式（輪廓點＝命中三角形頂點的加權）→ 最小平方解控制點位移增量；
#       左右對稱、最下層（脖子）不動、控制點之間平滑、瞳孔不動。
import bpy, os, sys, json, math, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("CHAR", "01")
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from common import load_cfg
import face_sketch as fs

CFG = load_cfg()
SL = CFG["sketch_lattice"]
SRC = os.path.dirname(os.path.abspath(__file__)); CHARS = os.path.dirname(SRC)
SK = os.path.join(CHARS, os.environ.get("SKETCH_DIR") or "face_sketch")  # 主角新臉：SKETCH_DIR=face_sketch/hero_new
G = json.load(open(os.environ.get("FIT_GUIDES") or os.path.join(SK, "guides.json"), encoding="utf-8"))
NEU = json.load(open(os.environ.get("FIT_NEU") or os.path.join(SK, "neutral_measure.json"), encoding="utf-8"))
NAME = CFG["name"]
B = bpy.data.objects[NAME + "_body"]; EY = bpy.data.objects[NAME + "_eyes"]
LM = CFG["face_landmarks"]
F, S = G["front"], G["side"]

P0 = fs.obj_co(B); E0 = fs.obj_co(EY)
BM = fs.body_mask(B); EM = fs.ear_mask(B)
me = B.data
FA = [list(p.vertices) for p in me.polygons if all(BM[i] for i in p.vertices) and not all(EM[i] for i in p.vertices)]
FA = [f for f in FA if not any(EM[i] for i in f)]

# ---- 控制網格（7 圈 × 8 點＋頂底＝58 點） ----
chin_z = NEU["me"][2]; ez0 = NEU["eye_z"]
HAIR = bpy.data.objects.get(NAME + "_hair")
allp = [P0[BM & (P0[:, 2] > chin_z - 0.06)], E0]
if HAIR: allp.append(fs.obj_co(HAIR))
ALLP = np.vstack(allp)
ring_z = [chin_z - 0.040, chin_z + 0.010, ez0 - 0.075, ez0 - 0.030, ez0 + 0.015, ez0 + 0.065, ez0 + 0.105]
HEADG = G.get("head")
if HEADG:
    # 校準 2a 的預設（DGX 比較 10 組後選的；耳朵在控制網格之後另外重做（face_sketch.apply_ears），所以耳朵限制放鬆 10 → 1）
    for _k, _v in dict(FIT_EAR="1", FIT_BLK="3", FIT_LS="0.15", FIT_IT="50", FIT_CW="2").items():
        os.environ.setdefault(_k, _v)
if HEADG and os.environ.get("FIT_RINGS", "v2") == "v2":
    # 校準 2a：頭蓋加兩圈（眼上 40 mm＝頂結節下方、眼上 85 mm＝頭頂下 30 mm），控制頭頂圓度（H2）、頂結節（H3）、後腦（頭長）
    ring_z = [chin_z - 0.040, chin_z + 0.010, ez0 - 0.075, ez0 - 0.030, ez0 + 0.015, ez0 + 0.040, ez0 + 0.065, ez0 + 0.085, ez0 + 0.105]
def yc_at(z):
    band = ALLP[np.abs(ALLP[:, 2] - z) < 0.01]
    return float((band[:, 1].min() + band[:, 1].max()) / 2)
rings = [(z, yc_at(z)) for z in ring_z]
OFF = float(os.environ.get("FIT_OFF", "0.012"))
cap_top = (0.0, rings[-1][1], ALLP[:, 2].max() + 0.020)
cap_bot = (0.0, rings[0][1], ring_z[0] - 0.030)
CV, CF = fs.build_cage(rings, ALLP, OFF, cap_top, cap_bot)
CV = np.array(CV)
K = len(CV); NR = len(fs.CAGE_ANG)
print("控制網格：%d 圈 × %d 點＋頂底＝%d 點；圈高度（相對瞳孔 mm）%s" % (len(rings), NR, K, [round((z - ez0) * 1000) for z in ring_z]))
cage = fs.cage_object(CV.tolist(), CF, "FitCage")
grp = fs.fade_group(B, chin_z, SL["neck_fade"])
t0 = time.time()
mdB = fs.bind_cage(B, cage, grp, 5); mdE = fs.bind_cage(EY, cage, None, 5)
print("綁定 %.1f 秒" % (time.time() - t0))

# ---- 權重 W：每個控制點往 x 推 1 cm，量每個頂點的位移 ----
DLT = 0.01
W = np.zeros((len(P0), K)); WE = np.zeros((len(E0), K))
fs.set_cage(cage, CV, np.zeros_like(CV))
base = fs.eval_obj(B); baseE = fs.eval_obj(EY)
print("網格靜止時的偏差（應接近 0）：身體最大 %.3f mm、眼睛 %.3f mm" % (np.abs(base - P0).max() * 1000, np.abs(baseE - E0).max() * 1000))
for k in range(K):
    off = np.zeros_like(CV); off[k, 0] = DLT
    fs.set_cage(cage, CV, off)
    W[:, k] = (fs.eval_obj(B)[:, 0] - base[:, 0]) / DLT
    WE[:, k] = (fs.eval_obj(EY)[:, 0] - baseE[:, 0]) / DLT
fs.set_cage(cage, CV, np.zeros_like(CV))
hm = (P0[:, 2] > chin_z + 0.01) & BM
print("權重量完 %.1f 秒；頭部頂點權重和 %.3f～%.3f（應該接近 1）" % (time.time() - t0, W[hm].sum(1).min(), W[hm].sum(1).max()))
# 卸掉修改器（之後直接用 W 算位置）
for o, md in ((B, mdB), (EY, mdE)):
    fs.unbind(o, md, write=False)
me.vertices.foreach_set("co", P0.ravel()); me.update()

MIR = []
for k in range(K):
    d = np.linalg.norm(CV - CV[k] * np.array([-1, 1, 1]), axis=1); MIR.append(int(np.argmin(d)))
NB = [set() for _ in range(K)]
for f in CF:
    for a in range(len(f)):
        u, v = f[a], f[(a + 1) % len(f)]; NB[u].add(v); NB[v].add(u)
FIXED = set(range(NR)) | {K - 1}          # 最下圈（脖子）＋底點不動


def mirror(k):
    return MIR[k]


# ---- 量測工具（目前的網格）----
def set_mesh(D):
    P = base + W @ D
    me.vertices.foreach_set("co", P.ravel()); me.update()
    PE = baseE + WE @ D
    EY.data.vertices.foreach_set("co", PE.ravel()); EY.data.update()
    return P, PE


def bvh(P):
    return BVHTree.FromPolygons([Vector(p) for p in P], FA)


def bary(P, h):
    """命中點 → 命中面頂點的權重（反距離）"""
    f = FA[h[2]]
    d = np.linalg.norm(P[f] - np.array(h[1]), axis=1) + 1e-5
    w = 1 / d; w /= w.sum()
    return f, w


ROWS = []
CONTOUR = []
CROWN = []


def row(f, w, axis, resid, wt):
    """命中點（頂點 f 的加權 w）沿 axis 要再移動 resid"""
    if not np.isfinite(resid) or not np.all(np.isfinite(w)):
        return
    a = np.zeros(3 * K)
    coef = (w[:, None] * W[f]).sum(0)
    a[axis * K:(axis + 1) * K] = coef
    ROWS.append((a * wt, resid * wt))


def solve_step(D, lam_s=0.6, lam_0=0.05):
    A = [r[0] for r in ROWS]; b = [r[1] for r in ROWS]
    # 對稱：x 相反、y z 相同
    for k in range(K):
        m = mirror(k)
        if m < k: continue
        for ax in range(3):
            a = np.zeros(3 * K)
            if m == k:
                if ax == 0:
                    a[k] = 1; A.append(a * 30); b.append(-D[k, 0] * 30)
                continue
            a[ax * K + k] = 1; a[ax * K + m] = (1 if ax == 0 else -1)
            tgt = -(D[k, ax] + D[m, ax]) if ax == 0 else -(D[k, ax] - D[m, ax])
            A.append(a * 30); b.append(tgt * 30)
    # 最下圈（脖子）不動
    for k in range(K):
        if k in FIXED:
            for ax in range(3):
                a = np.zeros(3 * K); a[ax * K + k] = 1; A.append(a * 50); b.append(-D[k, ax] * 50)
    # 平滑：每個控制點跟網格鄰居平均的差
    for k in range(K):
        nb = sorted(NB[k])
        for ax in range(3):
            a = np.zeros(3 * K); a[ax * K + k] = 1
            for n in nb: a[ax * K + n] -= 1 / len(nb)
            A.append(a * lam_s); b.append(-(D[k, ax] - D[nb, ax].mean()) * lam_s)
    for i in range(3 * K):
        a = np.zeros(3 * K); a[i] = 1; A.append(a * lam_0); b.append(0.0)
    A = np.array(A); b = np.array(b)
    ok = np.all(np.isfinite(A), 1) & np.isfinite(b); A, b = A[ok], b[ok]
    x, *_ = np.linalg.lstsq(A, b, rcond=None)
    return x.reshape(3, K).T


# ---- 目標 ----
ft = fs.contour_targets(G)
cp = F["contour"]
zy_half = F["widths"]["zy"]["w"] / 2
ez = G["anchor"]["pupil_z"]
mouth_z = F["lines"]["mouth"]["z"]
yc = NEU["vertex_y"]
kback = (S["back"]["y"] - yc) / (NEU["op"][1] - yc)
prz = np.array(NEU["_prof"]["z"]); prb = np.array(NEU["_prof"]["back"])
fh = S["forehead"]
me_t, go_t, pg_t = S["me"], S["go"], S["pg"]
ear_top = NEU["ear"]["top"]
pup0 = [E0[E0[:, 0] > 0].mean(0), E0[E0[:, 0] < 0].mean(0)]


def build_rows(P, PE):
    ROWS.clear()
    T = bvh(P)
    # 1) 正面輪廓：顴骨 → 下顎角 → 下巴（每 4 mm）。輪廓點在第一輪（素臉）挑好就固定（之後只追同一組頂點，不會跳到脖子）
    if not CONTOUR:
        for z in np.arange(cp[2][0], cp[0][0] + 1e-9, 0.004):
            r, l, hr, hl = fs.front_outline(T, z, 0.0 if z < mouth_z - 0.015 else 0.030)
            for h, sg in ((hr, 1), (hl, -1)):
                if h:
                    f, w = bary(P, (None, h[1], h[2])); CONTOUR.append((z, sg, f, w))
    for z, sg, f, w in CONTOUR:
        x = float((w * P[f, 0]).sum())
        row(f, w, 0, sg * ft(z) - x, 1.0)
    # 目前看得到的輪廓如果超出目標（例如下巴底下的肉、脖子頂端變成輪廓），也往內推（不等式）
    for z in np.arange(cp[2][0], cp[0][0] + 1e-9, 0.004):
        r, l, hr, hl = fs.front_outline(T, z, 0.0 if z < mouth_z - 0.015 else 0.030)
        for h, sg in ((hr, 1), (hl, -1)):
            if h and abs(h[1].x) > ft(z) + 0.0005:
                f, w = bary(P, (None, h[1], h[2]))
                if (w[:, None] * W[f]).sum() > 0.9:          # 脖子（淡出區）的點推不動，不加
                    row(f, w, 0, sg * ft(z) - h[1].x, 1.0)
    # 顴骨以上到眼上 10 mm：不超出臉寬線（不等式，有超出才加）
    for z in np.arange(cp[0][0] + 0.004, ez + 0.0005, 0.004):
        r, l, hr, hl = fs.front_outline(T, z, 0.030)
        for h, sg in ((hr, 1), (hl, -1)):
            if h and abs(h[1].x) > zy_half:
                f, w = bary(P, (None, h[1], h[2])); row(f, w, 0, sg * zy_half - h[1].x, 1.0)
    # 2') 校準 2a：頭頂正面剪影照 guides.json 的 head.crown_mm（頭頂圓度 H2、頂結節 H3、頭寬 162）
    if HEADG:
        vz = HEADG["vertex_z"]
        for z in np.arange(HEADG["ear_top_z"] + 0.002, vz - 0.008, 0.004):
            tx = float(np.interp((vz - z) * 1000, CROWN_D, CROWN_W)) / 2000
            for sg in (1, -1):
                hh = None
                for y in np.arange(NEU["op"][1] - 0.005, NEU["g"][1] + 0.005, 0.003):
                    h = T.ray_cast(Vector((sg * 1.0, y, z)), Vector((-sg, 0, 0)), 3.0)
                    if h[0] is not None and (hh is None or abs(h[0].x) > abs(hh[0].x)): hh = h
                if hh: f, w = bary(P, (None, hh[0], hh[2])); row(f, w, 0, sg * tx - hh[0].x, CROWN_WT)
        # 人體測量點：顴弓點（A7）、下顎角點（A8 皮膚剪影）的 x
        ap = {} if not (ZY_W or GO_W) else fs.anthro_points(B, dict(eye_z=ez, pupil_R=NEU["pupil_R"], me=[0, me_t["y"], me_t["z"]]), C=P, hb=HB)
        for sd, sg in ((("R", 1), ("L", -1)) if (ZY_W or GO_W) else ()):
            j = ap["zygion_i_" + sd]; row([j], np.array([1.0]), 0, sg * F["widths"]["zy"]["w_anthro"] / 2 - P[j, 0], ZY_W)
            if "gonion_i_" + sd in ap:
                j = ap["gonion_i_" + sd]; row([j], np.array([1.0]), 0, sg * F["widths"]["go"]["w_anthro"] / 2 - P[j, 0], GO_W)
    # 2) 頭寬：耳朵以上每 4 mm 的全寬剪影，最寬那條＝目標，其他超出的壓回（舊版輔助線才用）
    hw_t = F["widths"]["head"]["w"] / 2
    if HEADG: hw_t = 9.0
    best = None
    for z in np.arange(ear_top + 0.008, NEU["vertex_z"] - 0.02, 0.004):
        for sg in (1, -1):
            hh = None
            for y in np.arange(NEU["op"][1] - 0.005, NEU["g"][1] + 0.005, 0.003):
                h = T.ray_cast(Vector((sg * 1.0, y, z)), Vector((-sg, 0, 0)), 3.0)
                if h[0] is not None and (hh is None or abs(h[0].x) > abs(hh[0].x)): hh = h
            if hh is None: continue
            if best is None or abs(hh[0].x) > abs(best[0][0].x): best = (hh, sg)
            if abs(hh[0].x) > hw_t:
                f, w = bary(P, (None, hh[0], hh[2])); row(f, w, 0, sg * hw_t - hh[0].x, 0.7)
    # 頭頂一帶（眼上 45 mm 到頭頂下 6 mm）的正面剪影照素臉的圓弧等比縮放（不要變成方頭）
    if not CROWN and not HEADG:
        for z in np.arange(ez + 0.045, NEU["vertex_z"] - 0.006, 0.005):
            xs = []
            for y in np.arange(NEU["op"][1] - 0.005, NEU["g"][1] + 0.005, 0.003):
                h = T.ray_cast(Vector((1.0, y, z)), Vector((-1, 0, 0)), 3.0)
                if h[0] is not None: xs.append(h[0].x)
            if xs: CROWN.append((z, max(xs) * hw_t / (NEU["eu"]["w"] / 2)))
    for z, tx in CROWN:
        for sg in (1, -1):
            hh = None
            for y in np.arange(NEU["op"][1] - 0.005, NEU["g"][1] + 0.005, 0.003):
                h = T.ray_cast(Vector((sg * 1.0, y, z)), Vector((-sg, 0, 0)), 3.0)
                if h[0] is not None and (hh is None or abs(h[0].x) > abs(hh[0].x)): hh = h
            if hh: f, w = bary(P, (None, hh[0], hh[2])); row(f, w, 0, sg * tx - hh[0].x, 1.0)
    if best and abs(best[0][0].x) < hw_t and not HEADG:
        hh, sg = best; f, w = bary(P, (None, hh[0], hh[2])); row(f, w, 0, sg * hw_t - hh[0].x, float(os.environ.get("FIT_HW", "4")))
    # 3) 頭頂高度不變
    h = T.ray_cast(Vector((0, NEU["vertex_y"], 2.5)), Vector((0, 0, -1)), 3.0)
    f, w = bary(P, (None, h[0], h[2])); row(f, w, 2, F["lines"]["vertex"]["z"] - h[0].z, 2.0)
    # 4) 後腦：中線後輪廓照目標頭長等比收（每 5 mm）
    for z in np.arange(ez - 0.030, NEU["vertex_z"] - 0.012, 0.005):
        h = T.ray_cast(Vector((0, -1.0, z)), Vector((0, 1, 0)), 3.0)
        if h[0] is None: continue
        y_n = np.interp(z, prz, prb)
        tgt = yc + (y_n - yc) * kback
        f, w = bary(P, (None, h[0], h[2])); row(f, w, 1, tgt - h[0].y, BACK_W)
    # 5) 額頭斜度（眉間上 8 mm 到髮際線）
    for z in np.arange(fh["p0"][1] + 0.008, fh["z1"] + 1e-9, 0.004):
        h = T.ray_cast(Vector((0, 1.0, z)), Vector((0, -1, 0)), 3.0)
        if h[0] is None: continue
        tgt = fh["p0"][0] - (z - fh["p0"][1]) * math.tan(math.radians(fh["deg"]))
        f, w = bary(P, (None, h[0], h[2])); row(f, w, 1, tgt - h[0].y, BACK_W)
    # 6) 下巴：Pg（下巴最前）y、Me（下巴底）z
    h = T.ray_cast(Vector((0, 1.0, pg_t["z"])), Vector((0, -1, 0)), 3.0)
    f, w = bary(P, (None, h[0], h[2])); row(f, w, 1, pg_t["y"] - h[0].y, float(os.environ.get("FIT_PGW", "8")))
    # 下巴底：中線前輪廓在 Me 高度要退到「下唇往後 28 mm」（下巴底轉進脖子的位置），用 Me 高度的前輪廓點（y）＋下巴底附近最低點（z）
    best = None
    for y in np.arange(me_t["y"] - 0.004, me_t["y"] + 0.006, 0.0005):
        h = T.ray_cast(Vector((0, y, pg_t["z"])), Vector((0, 0, -1)), 3.0)
        if h[0] is not None and (best is None or h[0].z < best[0].z): best = h
    if best: f, w = bary(P, (None, best[0], best[2])); row(f, w, 2, me_t["z"] - best[0].z, 2.0)
    # 7) 下顎角（特徵點頂點）往目標 Go（側面 y、z），下顎下緣往下顎線
    for nm in ("gonion_R", "gonion_L"):
        i = LM[nm]
        row([i], np.array([1.0]), 1, go_t["y"] - P[i, 1], 0.7)
        row([i], np.array([1.0]), 2, go_t["z"] - P[i, 2], 0.7)
    jb = fs.jaw_border(B, go_t["y"] + 0.004, me_t["y"] - 0.008, me_t["z"] - 0.015, go_t["z"] + 0.030)
    for y, z, j in (jb if os.environ.get("FIT_JAWLINE", "1") == "1" else []):
        tz = me_t["z"] + (y - me_t["y"]) * (go_t["z"] - me_t["z"]) / (go_t["y"] - me_t["y"])
        row([j], np.array([1.0]), 2, tz - z, 0.5)
    # 8) 瞳孔不動（眼睛整塊）
    for sg, p0 in ((1, pup0[0]), (-1, pup0[1])):
        sel = np.where(E0[:, 0] * sg > 0)[0]
        cur = PE[sel].mean(0)
        a_w = np.ones(len(sel)) / len(sel)
        for ax in range(3):
            a = np.zeros(3 * K); a[ax * K:(ax + 1) * K] = (a_w[:, None] * WE[sel]).sum(0)
            ROWS.append((a * EYE_W, (p0[ax] - cur[ax]) * EYE_W))
    # 10) 五官整塊移動（嘴唇、鼻子、眼皮各自只能平移，不能被拉歪、錯開）
    for blk in BLOCKS:
        Wm = W[blk].mean(0)
        for v in blk[::max(1, len(blk) // 25)]:
            dW = W[v] - Wm
            for ax in range(3):
                a = np.zeros(3 * K); a[ax * K:(ax + 1) * K] = dW
                ROWS.append((a * BLK_W, -float(dW @ D[:, ax]) * BLK_W))
    # 9) 耳朵不單獨移動（五官）：左右耳的重心不動
    for sg in (1, -1):
        e_all = np.where(EM & BM & (P0[:, 0] * sg > 0))[0]
        zq = np.quantile(P0[e_all, 2], [0.15, 0.85]); yq = np.quantile(P0[e_all, 1], [0.15, 0.85])
        for sel in (e_all, e_all[P0[e_all, 2] > zq[1]], e_all[P0[e_all, 2] < zq[0]],
                    e_all[P0[e_all, 1] > yq[1]], e_all[P0[e_all, 1] < yq[0]]):     # 重心＋上、下、前、後緣（耳朵大小形狀不變）
            a_w = np.ones(len(sel)) / len(sel)
            cur = P[sel].mean(0); p0 = P0[sel].mean(0)
            for ax in range(3):
                a = np.zeros(3 * K); a[ax * K:(ax + 1) * K] = (a_w[:, None] * W[sel]).sum(0)
                ROWS.append((a * EAR_W, (p0[ax] - cur[ax]) * EAR_W))
    return len(ROWS)


FIX_BOTTOM = bool(int(os.environ.get("FIT_FIXB", "0")))
if HEADG:
    CROWN_D = [c[0] for c in HEADG["crown_mm"]]; CROWN_W = [c[1] for c in HEADG["crown_mm"]]
CROWN_WT = float(os.environ.get("FIT_CW", "1.0"))
# 人體測量點（顴弓點、下顎角點）的列：預設不用（0）——在素臉上跟正面可見輪廓互相衝突（下顎角點會跳），第 2 步只追正面可見輪廓
# （目標＝人體測量 − s6 實測差），人體測量點在第 3 步後驗收
ZY_W = float(os.environ.get("FIT_ZYW", "0")); GO_W = float(os.environ.get("FIT_GOW", "0"))
HB = fs.head_bone_mask(B)
# 五官區塊（素臉頂點）
_lipm = {i for i, m in enumerate(me.materials) if m and m.name.lower().endswith("lips")}
_lipv = sorted({v for p in me.polygons if p.material_index in _lipm for v in p.vertices})
_n, _sn, _prn = NEU["n"], NEU["sn"], NEU["prn"]
_nose = np.where(BM & (np.abs(P0[:, 0]) < 0.020) & (P0[:, 2] > _sn[2] - 0.004) & (P0[:, 2] < _n[2] + 0.004) & (P0[:, 1] > _prn[1] - 0.030))[0]
BLOCKS = [np.array(_lipv), _nose]
for sg in (1, -1):
    c = E0[E0[:, 0] * sg > 0].mean(0)
    BLOCKS.append(np.where(BM & ~EM & (np.linalg.norm(P0 - c, axis=1) < 0.022))[0])
print("五官區塊頂點數：嘴唇 %d、鼻子 %d、眼周 %d／%d" % tuple(len(b) for b in BLOCKS))
BLK_W = float(os.environ.get("FIT_BLK", "10"))
EAR_W = float(os.environ.get("FIT_EAR", "10"))
EYE_W = float(os.environ.get("FIT_EYE", "20"))
D = np.zeros((K, 3))
P, PE = set_mesh(D)
NIT = int(os.environ.get("FIT_IT", "30"))
BACK_W = float(os.environ.get("FIT_BW", "2.0"))
best_D, best_score = D.copy(), 1e9
for it in range(NIT):
    n = build_rows(P, PE)
    dD = solve_step(D, lam_s=float(os.environ.get("FIT_LS", "0.3")), lam_0=float(os.environ.get("FIT_L0", "0.2")))
    m = np.abs(dD).max()
    step = min(float(os.environ.get("FIT_DAMP", "0.6")), float(os.environ.get("FIT_CLAMP", "0.003")) / max(m, 1e-9))     # 每輪最多動 3 mm
    D = D + dD * step
    P, PE = set_mesh(D)
    E, R, M = fs.guide_errors(B, EY, G, LM)
    [E.pop(k, None) for k in ("_jaw", "_outline", "_anthro", "_crown")]
    keys = [k for k in E if not k.endswith(("_左右差", "_平均", "_平均絕對")) and k not in ("下顎線 最大", "輪廓（顴骨→下顎→下巴）最大") and "人體測量" not in k and "皮膚剪影" not in k]
    score = sum(min(abs(E[k]), 30) ** 2 for k in keys) + (3 * E["輪廓_平均絕對"]) ** 2 + (2 * E["下顎線_平均"]) ** 2
    worst = max((abs(E[k]), k) for k in keys)
    if score < best_score:
        best_D, best_score = D.copy(), score
    print("第 %d 輪：%d 條方程式，步長 %.2f，最大位移 %.1f mm，最差 %s %+.2f mm，分數 %.1f" % (it + 1, n, step, np.abs(D).max() * 1000, worst[1], E[worst[1]], score))
if not os.environ.get("FIT_LAST"):
    D = best_D
P, PE = set_mesh(D)
E, R, M = fs.guide_errors(B, EY, G, LM); [E.pop(k, None) for k in ("_jaw", "_outline", "_anthro", "_crown")]
print("== 控制網格解完（取分數最好的一輪）：各輔助線誤差（mm）")
for k, v in E.items():
    print("  %-22s %+7.2f" % (k, v))
for k, v in R.items():
    print("  （五官）%-24s %+7.2f" % (k, v))
out = dict(type="cage", rings=len(rings), ring_z=ring_z, precision=5, chin_z=chin_z, neck_fade=list(SL["neck_fade"]),
           cage_rest=[[round(float(a), 6) for a in v] for v in CV], cage_faces=CF,
           offsets=[[round(float(a), 6) for a in d] for d in D],
           note="打草稿第 2 步控制網格＋Mesh Deform（face_sketch_fit.py 解出）。cage_rest＝控制點靜止位置、offsets＝位移（公尺，世界座標）；圈 0 是脖子（固定），每圈 8 點從臉正前方往角色右轉 0/40/90/140/180/-140/-90/-40°，最後兩點是頭頂、底",
           errors_mm={k: round(float(v), 2) for k, v in E.items()},
           fit_params={k: v for k, v in os.environ.items() if k.startswith("FIT_")}, guides_version=G.get("version", "v1"))
p = os.environ.get("FIT_OUT") or os.path.join(CHARS, SL["file"])
json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("DONE", p)
