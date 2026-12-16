# -*- coding: utf-8 -*-
"""V0.3.17 手部模型：在 Blender 4.3.2 裡跑（MCP execute_blender_code：設 STAGE 後 exec 這個檔）
打草稿建模法（由大到小，每層只做一件事，每層量數字）：
  s1 外形：骨架（原 generic-hand 的 25 個關節）→ 手掌／五指／拇指根肌肉／小魚際／指根肉墊／虎口 的大塊體 → 體素聯集 → 只在接縫處平滑
  s2 大面＋s3 五官定位（手的版本：指節、肉墊、掌心凹）＋s4 形狀（指甲、掌紋、指節橫紋）：都是沿法線的位移場，在高面數網格上做
  s5 細節：膚色（頂點色 → 烤成貼圖）
  lod：QuadriFlow 重新佈線 → 寫實版約 6,400 三角形、動漫版約 2,100 三角形 → UV → 烤貼圖（顏色＋法線）→ 權重 → 寫 glb
Blender 裡的顯示座標：x＝L、y＝−N、z＝V（公尺）→ 正面（−y 看過去）＝手心、背面＝手背。
"""
import sys, os, math, json, time
import numpy as np
import bpy, bmesh
from mathutils.bvhtree import BVHTree
from mathutils import Vector

SRC = r'D:/Documents/ThorWorkSpace/MR Sword game/assets/models/hand/src'
OUT = r'D:/Documents/ThorWorkSpace/MR Sword game/assets/models/hand'
WORK = OUT + '/work'
IMG = r'D:/Documents/ThorWorkSpace/MR Sword game/docs/experiments/hand_model/img'
if SRC not in sys.path: sys.path.insert(0, SRC)
import importlib, hand_lib
importlib.reload(hand_lib)
from hand_lib import *

os.makedirs(WORK, exist_ok=True); os.makedirs(IMG, exist_ok=True)
LOG = {}
CLAMP = True   # 同角度算圖用「推出手掌」修正後的追蹤點（建議遊戲也這樣做）
REAL_LAB_BIAS = (3.5, 0.0, -1.5)   # V0.3.17e：主角材質（雙面、較亮的反光）同光照下比我們的貼圖亮約 5 L → 貼圖目標 L＋3.5、b−1.5，讓「算圖」與「貼圖」對主角的 ΔE 都 < 5
USE_NRM = False   # V0.3.17e：不用法線貼圖（使用者：皮膚乾淨、不要紋路；而且烤出來的法線貼圖在手指上有一段一段的亮暗帶）
USE_PHOTO = False   # V0.3.17e：關掉照片貼圖（使用者：不要掌紋，程式畫乾淨皮膚）；True＝V0.3.17c／d 照片投影版（照片量的形狀不受影響）
SEAM_MM, SEAM_SOFT_MM, SEAM_IT = 4.5, 9.0, 30   # 接縫平滑：離兩塊塊面都在 4.5 mm 內的點、平滑 24 次


def new_ref():
    """V0.3.17b：骨架改成一般成人的手指長度（hand_lib.FINGER_LEN）；名稱、層級、旋轉不變，位置與 IBM 重算"""
    return adjust_skeleton(Ref())


def d2b(P):   # LVN 毫米 → Blender 顯示座標（公尺）
    P = np.asarray(P, float) / 1000.0; return np.stack([P[:, 0], -P[:, 2], P[:, 1]], 1)


def b2d(P):
    P = np.asarray(P, float) * 1000.0; return np.stack([P[:, 0], P[:, 2], -P[:, 1]], 1)


def coll(name):
    c = bpy.data.collections.get(name)
    if not c:
        c = bpy.data.collections.new(name); bpy.context.scene.collection.children.link(c)
    return c


def clear_coll(name):
    c = bpy.data.collections.get(name)
    if c:
        for o in list(c.objects): bpy.data.objects.remove(o, do_unlink=True)


def mk_obj(name, V, F, cname):
    me = bpy.data.meshes.get(name)
    if me: bpy.data.meshes.remove(me)
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(v) for v in V], [], [list(f) for f in F]); me.update()
    o = bpy.data.objects.new(name, me); coll(cname).objects.link(o); return o


def verts(o):
    a = np.zeros(len(o.data.vertices) * 3); o.data.vertices.foreach_get('co', a); return a.reshape(-1, 3)


def set_verts(o, P):
    o.data.vertices.foreach_set('co', np.asarray(P, float).reshape(-1)); o.data.update()


def vnormals(o):
    a = np.zeros(len(o.data.vertices) * 3); o.data.vertices.foreach_get('normal', a); return a.reshape(-1, 3)


def apply_mods(o):
    bpy.context.view_layer.objects.active = o
    for o2 in bpy.context.view_layer.objects: o2.select_set(False)
    o.select_set(True)
    for m in list(o.modifiers): bpy.ops.object.modifier_apply(modifier=m.name)


def tri_count(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)


def nonmanifold(o):
    bm = bmesh.new(); bm.from_mesh(o.data)
    n = sum(1 for e in bm.edges if not e.is_manifold); bm.free(); return n


def nearest_d(bvh, p, dmax):
    """到網格表面的距離（公尺）；超過 dmax 回傳 dmax。注意距離剛好 0 時不能用 `or`（以前把 0 當成「找不到」，拇指尖的點被標成手掌）"""
    r = bvh.find_nearest(Vector(p), dmax)
    return dmax if r[3] is None else r[3]


# ============ s1 外形 ============
def s1():
    t0 = time.time()
    ref = new_ref(); H = Hand(ref)
    LOG['ibm_err'] = float(ref.check_ibm())
    clear_coll('s1_pieces'); clear_coll('s1')
    P = H.pieces(); objs = []
    for k, (V, F) in P.items():
        objs.append(mk_obj('pc_' + k, d2b(V), F, 's1_pieces'))
    # 聯集：全部合成一個物件 → 體素重建（0.5 mm）
    import bmesh as _b
    allV = []; allF = []; off = 0
    for k, (V, F) in P.items():
        allV.append(d2b(V)); allF += [[i + off for i in f] for f in F]; off += len(V)
    o = mk_obj('hand_s1', np.concatenate(allV), allF, 's1')
    m = o.modifiers.new('rm', 'REMESH'); m.mode = 'VOXEL'; m.voxel_size = 0.0005; m.adaptivity = 0
    apply_mods(o)
    # 接縫：離兩塊以上的原始塊面都很近（< 3 mm）的點 → 平滑（做出肉的圓角，不動其他地方）
    X = b2d(verts(o)); D = []
    for po in objs:
        bm = bmesh.new(); bm.from_mesh(po.data); bvh = BVHTree.FromBMesh(bm); bm.free()
        d = np.array([nearest_d(bvh, p, 0.02) for p in verts(o)]) * 1000
        D.append(d)
    D = np.array(D); order = np.argsort(D, 0); Ds = np.take_along_axis(D, order, 0)
    names = list(P.keys()); soft = np.array([k in ('thenar', 'hypo', 'web', 'pad') for k in names])
    rad = np.where(soft[order[0]] | soft[order[1]], SEAM_SOFT_MM, SEAM_MM)   # 肌肉塊（大魚際、小魚際、虎口、指根肉墊）跟手掌接的地方圓角比較大
    w = np.clip(1 - (Ds[1] - Ds[0]) / rad, 0, 1) * (Ds[0] < 2.0)
    vg = o.vertex_groups.new(name='seam');
    for i in np.nonzero(w > 0.01)[0]: vg.add([int(i)], float(w[i]), 'REPLACE')
    sm = o.modifiers.new('sm', 'SMOOTH'); sm.factor = 0.9; sm.iterations = SEAM_IT; sm.vertex_group = 'seam'
    apply_mods(o)
    for po in objs: po.hide_set(True); po.hide_render = True
    nk = clean_mesh(o)
    LOG['s1'] = {'islands_removed_verts': nk, 'euler': euler(o), 'verts': len(o.data.vertices), 'tris': tri_count(o), 'nonmanifold': nonmanifold(o), 'seam_verts': int((w > 0.01).sum()), 'sec': round(time.time() - t0, 1)}
    LOG['s1'].update(measure(o, H))
    return o


# ============ 量測（每一層都跑） ============
def measure(o, H):
    """量：每根手指在 PIP／DIP 的寬（側向）與厚（手心-手背）、掌寬（MCP 高度）、掌厚（中指掌骨中段）、手長（手腕到中指尖）"""
    X = b2d(verts(o)); out = {}
    for f in FINGERS + ['thumb']:
        S, dist, AN, AL = H.chain_coords(f, X)
        l = H.seglen(f); r = {}
        cf = H.cfg['finger'][f]
        for nm, sc, bb in (('PIP', l[0], cf['bP']), ('DIP', l[0] + l[1], cf['bD'])) if f != 'thumb' else (('MCP', l[0], cf['bM']), ('midP1', l[0] + 0.5 * l[1], cf['bP']), ('IP-1.5', l[0] + l[1] - 1.5, cf['bP']), ('pad', l[0] + l[1] + 0.45 * (l[2] + l[3]), cf['bP'])):   # 拇指 IP 正上方切片會被彎折影響（少算 4 mm），改量 IP 前 1.5 mm
            m = (np.abs(S - sc) < 0.6) & (dist < 0.62 * bb)
            if m.sum() > 4: r[nm] = [round(float(AL[m].max() - AL[m].min()), 1), round(float(AN[m].max() - AN[m].min()), 1)]
        r['len_tip'] = round(float(S[dist < 14].max()), 1)
        out[f] = r
    Lv = H.ref.lvn
    m = (np.abs(X[:, 1] - 70) < 0.6) & (X[:, 0] < 40) & (X[:, 2] < 25); out['palm_breadth_V70'] = round(float(X[m, 0].max() - X[m, 0].min()), 1)
    m = (np.abs(X[:, 1] - 55) < 0.6) & (np.abs(X[:, 0] - 0) < 1.0); out['palm_thick_V55'] = round(float(X[m, 2].max() - X[m, 2].min()), 1) if m.sum() else None
    m = (np.abs(X[:, 0] - Lv['middle-finger-tip'][0]) < 3) & (np.abs(X[:, 2] - Lv['middle-finger-tip'][2]) < 3)
    out['hand_len_wrist_to_middle_tip'] = round(float(X[m, 1].max()), 1)
    # 相鄰兩指 PIP 高度的縫
    gaps = {}
    for a, b in (('index', 'middle'), ('middle', 'ring'), ('ring', 'pinky')):
        Sa, da, _, ALa = H.chain_coords(a, X); Sb, db, _, ALb = H.chain_coords(b, X)
        la = H.seglen(a)[0]
        pa = X[(np.abs(Sa - la) < 1) & (da < 14)]; pb = X[(np.abs(Sb - H.seglen(b)[0]) < 1) & (db < 14)]
        if len(pa) and len(pb):
            bt = BVHTree.FromPolygons([tuple(p) for p in pb], [[i] for i in range(0)]) if False else None
            dd = np.min(np.linalg.norm(pa[:, None, :] - pb[None, ::3, :], axis=2))
            gaps[a + '-' + b] = round(float(dd), 1)
    out['gap_PIP'] = gaps
    # 拇指根：拇指掌骨段（CMC→MCP）表面最高點高出掌心中央表面多少（N 方向）；手心面 V=30／40 的拇指側最寬到哪
    Np = X[(np.abs(X[:, 0]) < 2) & (np.abs(X[:, 1] - 50) < 2), 2].max()
    S, dist, AN, AL = H.chain_coords('thumb', X); l = H.seglen('thumb')
    m = (S > 0) & (S < l[0]) & (dist < 30)
    out['thumb_base_protrusion_mm'] = round(float(X[m, 2].max() - Np), 1)
    out['thumb_MC_mid_section'] = [round(float(np.ptp(AL[(np.abs(S - l[0] / 2) < 0.5) & (dist < 20)])), 1), round(float(np.ptp(AN[(np.abs(S - l[0] / 2) < 0.5) & (dist < 20)])), 1)]
    out['web'] = measure_web(H, X)   # V0.3.17e：指蹼位置
    return out


def euler(o):
    """V−E+F：一整塊、沒有洞的封閉網格＝2（＝1 代表有一個穿過去的洞，例如兩指之間被連成一條橋）"""
    me = o.data; return len(me.vertices) - len(me.edges) + len(me.polygons)


def save(name):
    bpy.ops.wm.save_as_mainfile(filepath=WORK + '/' + name + '.blend', copy=True)


def run(stage):
    r = globals()[stage]()
    json.dump(LOG, open(WORK + f'/log_{stage}.json', 'w'), ensure_ascii=False, indent=1)
    return r




# ============ 標記（每個高面數頂點：屬於哪一塊、骨軸座標） ============
REG = ['palm', 'index', 'middle', 'ring', 'pinky', 'thumb', 'thenar', 'hypo', 'pad', 'web']


def labels(o, H, X=None):
    """回傳 dict：reg（REG 的編號）、X（LVN）、Nn（LVN 法線）、每根手指的 S/dist/AN/AL"""
    if X is None: X = b2d(verts(o))
    Pdist = []
    for k in REG:
        po = bpy.data.objects['pc_' + k]
        bm = bmesh.new(); bm.from_mesh(po.data); bvh = BVHTree.FromBMesh(bm); bm.free()
        B = d2b(X)
        Pdist.append(np.array([nearest_d(bvh, p, 0.03) for p in B]) * 1000)
    Pdist = np.array(Pdist)
    reg = Pdist.argmin(0)
    ch = {f: H.chain_coords(f, X) for f in FINGERS + ['thumb']}
    return {'reg': reg, 'X': X, 'ch': ch, 'pd': Pdist}


# ============ s2～s4：大面、定位、形狀（沿法線的位移場） ============
PALM_CREASES = {   # (L, V) 折線（毫米）；深度、寬度
    'distal':   [(-49, 63), (-32, 66), (-14, 72), (0, 78), (11, 82)],
    'proximal': [(31, 67), (17, 62), (0, 56), (-18, 51), (-33, 47)],
    'thenar':   [(31, 67), (22, 57), (17, 45), (16, 31), (18, 16)],
}


def seg_dist2d(P, poly):
    best = np.full(len(P), 1e9)
    for a, b in zip(poly[:-1], poly[1:]):
        a = np.array(a, float); b = np.array(b, float); d = b - a; t = np.clip(((P - a) @ d) / (d @ d), 0, 1)
        best = np.minimum(best, np.linalg.norm(P - (a + np.outer(t, d)), axis=1))
    return best


def detail_fields(lab, Nn, H, layers=('s2', 's3', 's4')):
    """回傳 位移（毫米，沿法線）、各種遮罩（給上色用）"""
    X = lab['X']; reg = lab['reg']; n = len(X)
    disp = np.zeros(n); M = {k: np.zeros(n) for k in ('knuckle', 'crease', 'nail', 'lunula', 'free', 'groove', 'pad', 'palmar')}
    L, V = X[:, 0], X[:, 1]
    is_palm = np.isin(reg, [REG.index(k) for k in ('palm', 'hypo', 'pad', 'thenar', 'web')])
    pal = sstep(0.15, 0.6, Nn[:, 2]); dor = sstep(0.15, 0.6, -Nn[:, 2])
    M['palmar'] = pal.copy()
    Lv = H.ref.lvn
    if 's2' in layers:   # 大面：掌心凹
        disp += -1.8 * np.exp(-((L + 6) / 18) ** 2 - ((V - 52) / 16) ** 2) * pal * is_palm
    if 's3' in layers:   # 定位：指根關節（MCP）的骨頭凸起、伸肌腱、指節凸起、指腹
        for f in FINGERS:
            m = Lv[jn(f, 'phalanx-proximal')]
            k = 1.7 * np.exp(-(((L - m[0]) / 6.5) ** 2 + ((V - m[1] + 2) / 6.0) ** 2)) * dor
            disp += k; M['knuckle'] = np.maximum(M['knuckle'], k / 1.7)
            dl = seg_dist2d(np.stack([L, V], 1), [(m[0], m[1] - 8), (m[0] * 0.3, 14)])
            pass   # V0.3.17e：伸肌腱的線拿掉（使用者：不要有線條）   # 伸肌腱：很淡（0.35 mm 時看起來像扇子的骨架）
        for f in FINGERS + ['thumb']:
            S, dist, AN, AL = lab['ch'][f]; l = H.seglen(f); own = reg == REG.index(f)
            nf = orth(H.palmar_ref(f), nrm(H.chain[f][2] - H.chain[f][1]))
            # 指頭的手心／手背：用法線跟這根手指的手心方向比
            fp = sstep(0.15, 0.6, Nn @ nf); fd = sstep(0.15, 0.6, -(Nn @ nf))
            for sc, amp, wd in ([(l[0], 0.9, 4.0), (l[0] + l[1], 0.5, 3.0)] if f != 'thumb' else [(l[0], 1.0, 5.0), (l[0] + l[1], 0.6, 3.5)]):
                k = amp * np.exp(-((S - sc) / wd) ** 2) * fd * np.exp(-(AL / 5.0) ** 2) * own
                disp += k; M['knuckle'] = np.maximum(M['knuckle'], k / amp * 0.7)
            tipc = l[0] + l[1] + 0.45 * (l[2] + l[3])
            k = 0.6 * np.exp(-((S - tipc) / 5.0) ** 2) * fp * own
            disp += k; M['pad'] = np.maximum(M['pad'], k / 0.6)
    if 's4' in layers:   # 形狀：指甲、指節橫紋、掌紋
        for f in FINGERS + ['thumb']:
            S, dist, AN, AL = lab['ch'][f]; l = H.seglen(f); own = reg == REG.index(f)
            nf = orth(H.palmar_ref(f), nrm(H.chain[f][-1] - H.chain[f][-2]))
            fp = sstep(0.15, 0.6, Nn @ nf); fd = sstep(0.15, 0.6, -(Nn @ nf))
            # V0.3.17c：指節橫紋、手背皺紋改用照片的紋路（貼圖＋法線貼圖），不再用幾何刻（使用者：「掌紋能用貼圖的」）
            # 指甲：遠端指節的手背面
            cf = H.cfg['finger'][f]; a = S - (l[0] + l[1]); aend = l[2] + l[3]
            nl = (0.56 if f != 'thumb' else 0.5) * aend; a0 = aend - 0.8 - nl
            hw = (0.36 if f != 'thumb' else 0.38) * cf['bD']
            edge = a0 + 2.6 * (1 - np.sqrt(np.clip(1 - (AL / hw) ** 2, 0, 1)))
            dn = np.minimum(a - edge, hw - np.abs(AL))          # 指甲邊界的有號距離（裡面為正）
            onf = own * sstep(0.0, 0.5, fd)
            plate = sstep(0, 0.6, dn) * onf
            disp += 0.15 * plate - 0.35 * np.exp(-(dn / 0.45) ** 2) * onf * (a > a0 - 3) + 0.12 * np.exp(-((dn + 1.0) / 0.5) ** 2) * onf * (a > a0 - 3)
            M['nail'] = np.maximum(M['nail'], plate)
            M['groove'] = np.maximum(M['groove'], np.exp(-(dn / 0.45) ** 2) * onf * (a > a0 - 3))
            M['lunula'] = np.maximum(M['lunula'], plate * (1 - sstep(1.2, 2.6, a - edge)) * (f != 'pinky'))
            M['free'] = np.maximum(M['free'], plate * sstep(aend - 2.4, aend - 1.6, a))
        pass   # V0.3.17c：掌紋改用照片（photo_fields）
    return disp, M


def srgb2lin(c):
    c = np.asarray(c, float); return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def vnoise(X, scale, seed):
    """3D 值雜訊（格點亂數＋三線性 smoothstep 內插），回傳 −1～1"""
    rng = np.random.default_rng(seed); tab = rng.uniform(-1, 1, 65536)
    g = X / scale; i0 = np.floor(g).astype(np.int64); f = g - i0; f = f * f * (3 - 2 * f); out = np.zeros(len(X))
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                h = ((i0[:, 0] + dx) * 73856093 ^ (i0[:, 1] + dy) * 19349663 ^ (i0[:, 2] + dz) * 83492791) % 65536
                w = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                out += tab[h] * w
    return out


def skin_ref():
    """主角 01-hero 的膚色（skin_ref.py 取樣：手的貼圖中位數；臉另外記著比對用）"""
    try: return json.load(open(WORK + '/skin_ref.json'))
    except Exception: return None


def colors(lab, M, H):
    """V0.3.17b：膚色跟主角一樣——先照原本的明暗分佈（手背／手心／指節／指腹／紋路／指甲）上色，
    再把「指甲以外」所有點的 Lab 中位數平移到主角手（寫實＝01-hero.glb 的 M_skin、動漫＝01-hero_toon_m 的 M_toon）的中位數"""
    X = lab['X']; n = len(X)
    def mix(a, b, t): return a * (1 - t[:, None]) + np.asarray(b)[None, :] * t[:, None]
    base = np.tile([0.82, 0.64, 0.53], (n, 1))
    c = mix(base, [0.87, 0.68, 0.60], M['palmar'])
    c = mix(c, [0.78, 0.54, 0.47], 0.45 * M['knuckle'])
    c = mix(c, [0.88, 0.62, 0.58], 0.35 * M['pad'])
    c = c * (1 - 0.20 * M['crease'])[:, None]
    # V0.3.17e：皮膚雜訊改成 3D 值雜訊（1.2 mm ±1.2%＋7 mm ±2%），沒有方向、不會出現線條（以前的 sin 乘積會有斜紋）
    nz_ = 1 + 0.012 * vnoise(X, 1.2, 1) + 0.02 * vnoise(X, 7.0, 2)
    c = np.clip(c * nz_[:, None], 0, 1)
    ref = skin_ref(); skin = M['nail'] < 0.3
    if ref:
        L = srgb2lab(c); d = np.array(ref['real_hand']['lab']) + np.array(REAL_LAB_BIAS) - np.median(L[skin], 0)
        c = lab2srgb(L + d); LOG.setdefault('skin_shift', {})['real_lab_shift'] = [round(float(x), 2) for x in d]
    # 指甲：主角膚色往亮、往粉（甲板＝膚色 L+12、a 不變；甲半月、前緣更白）
    sk = srgb2lab(np.median(c[skin], 0))
    nail = lab2srgb(sk + np.array([12, 0, -4])); lun = lab2srgb(sk + np.array([20, -4, -8])); free = lab2srgb(sk + np.array([26, -8, -6]))
    c = mix(c, nail, M['nail']); c = mix(c, lun, M['lunula'] * 0.8); c = mix(c, free, M['free'])
    c = c * (1 - 0.25 * M['groove'])[:, None]
    real = np.clip(c, 0, 1)
    # 動漫：平塗 3 色＝主角 toon 手的中位數、手心亮 4、指甲亮 12
    tb = np.array(ref['toon_hand']['lab']) if ref else srgb2lab(np.array([0.98, 0.80, 0.68]))
    an = np.tile(lab2srgb(tb), (n, 1))
    an = mix(an, lab2srgb(tb + np.array([4, 0, -1])), (M['palmar'] > 0.5).astype(float))
    an = mix(an, lab2srgb(tb + np.array([12, 0, -4])), (M['nail'] > 0.5).astype(float))
    if ref:
        LOG['skin_shift']['real_median_after'] = [round(float(x), 2) for x in srgb2lab(np.median(real[skin], 0))]
        LOG['skin_shift']['anime_median_after'] = [round(float(x), 2) for x in srgb2lab(np.median(an[skin], 0))]
    return srgb2lin(real), srgb2lin(an)


def photo_fields(lab, Nn, H, M):
    """V0.3.17c：照使用者照片上色＋紋路高度（手心照給手心面、手背照給手背面；側面用兩張照片的中位色補）
    回傳 real、anime（線性 RGB）、紋路位移（mm，只給高面數網格烤法線貼圖用；低面數網格是平滑的）"""
    X = lab['X']; reg = lab['reg']; ch = lab['ch']; n = len(X)
    sp = json.load(open(REF_PRIVATE + '/skin_photo.json', encoding='utf8'))
    palm_c = np.array(sp['user_palm']['skin_srgb']); back_c = np.array(sp['user_back']['skin_srgb']); fing_c = np.array(sp['user_back']['finger_srgb'])
    # 每點用哪根手指的骨軸
    reg_f = np.array([None] * n, dtype=object)
    fd = np.array([ch[f][1] for f in FINGERS]); nearest = np.array(FINGERS, dtype=object)[fd.argmin(0)]
    for f in FINGERS:
        reg_f[(reg == REG.index(f)) & (ch[f][0] > -3)] = f
    padm = (reg == REG.index('pad')); reg_f[padm & (np.array([ch[nf][0][i] for i, nf in enumerate(nearest)]) > 0)] = nearest[padm & (np.array([ch[nf][0][i] for i, nf in enumerate(nearest)]) > 0)]
    reg_f[(reg == REG.index('thumb')) & (ch['thumb'][0] > 0)] = 'thumb'
    td = H.thumb_dorsal; isth = reg_f == 'thumb'
    # V0.3.17d：兩張照片的範圍互相重疊到側面（以前側面兩邊都 0 → 用中位色補，手心面手指邊緣一圈白灰、拇指根一道白接縫）
    wp = np.where(isth, sstep(-0.35, 0.35, -(Nn @ td)), sstep(-0.3, 0.35, Nn[:, 2]))
    wb = np.where(isth, sstep(-0.35, 0.35, Nn @ td), sstep(-0.3, 0.35, -Nn[:, 2]))
    acc = np.zeros((n, 3)); hacc = np.zeros(n); wacc = np.zeros(n); okc = {}
    for nm, w in (('user_palm', wp), ('user_back', wb)):
        pm = PhotoMap(H, nm); px = pm.to_px(X, reg_f, ch); c, h, ok = pm.sample(px)
        ww = w * ok; acc += c * ww[:, None]; hacc += h * ww; wacc += ww; okc[nm] = {'affine_fit_err_px': round(pm.fit_err_px, 1), 'covered': int((ww > 0.5).sum())}
    def mix(a, b, t): return a * (1 - t[:, None]) + np.asarray(b)[None, :] * t[:, None]
    side = mix(np.tile(fing_c, (n, 1)), palm_c, sstep(-0.3, 0.3, Nn[:, 2]))
    eps = 0.03
    real = (acc + side * eps) / (wacc + eps)[:, None]
    hgt = hacc / np.maximum(wacc, 1e-6) * np.clip(wacc, 0, 1)
    disp = np.clip(hgt, -0.08, 0.04) * 4.0      # 暗線＝凹（最多 −0.32 mm），只進法線貼圖
    # V0.3.17d：膚色按主角（使用者：「膚色不重要 按主角的來」）——照片的明暗與紋路分佈保留，整張在 Lab 平移：
    #   平移量＝主角寫實手 Lab − （照片手心中位＋手背中位）／2 → 手心比手背偏粉的相對差保留，指甲跟著一起平移
    hero = skin_ref(); skin = M['nail'] < 0.3
    pal_m = (Nn[:, 2] > 0.6) & np.isin(reg, [REG.index('palm')]); bak_m = (Nn[:, 2] < -0.6) & np.isin(reg, [REG.index('palm')])
    Lr = srgb2lab(np.clip(real, 0, 1)); Pm = np.median(Lr[pal_m & skin], 0); Bm = np.median(Lr[bak_m & skin], 0)
    shift = np.array(hero['real_hand']['lab']) - (Pm + Bm) / 2
    real = lab2srgb(Lr + shift)
    LOG['hero_shift'] = {'photo_palm_lab': [round(float(x), 2) for x in Pm], 'photo_back_lab': [round(float(x), 2) for x in Bm], 'shift': [round(float(x), 2) for x in shift],
                         'hero_hand_lab': hero['real_hand']['lab'], 'hero_toon_lab': hero['toon_hand']['lab']}
    # 動漫：主角 toon 手的色系，手心／手背相對差照照片（各 ±一半），指甲照照片指甲相對膚色的差
    tb = np.array(hero['toon_hand']['lab']); half = (Pm - Bm) / 2
    nail_d = (np.median(Lr[M['nail'] > 0.6], 0) - (Pm + Bm) / 2) if (M['nail'] > 0.6).any() else np.array([10, -2, -4])
    an = mix(np.tile(lab2srgb(tb - half), (n, 1)), lab2srgb(tb + half), (Nn[:, 2] > 0.1).astype(float))
    an = mix(an, lab2srgb(tb + nail_d), (M['nail'] > 0.5).astype(float))
    line = ((hgt < -0.045) & (wp > 0.6)).astype(float)
    an = mix(an, lab2srgb(tb + half + np.array([-14, 2, 1])), line)
    real_s = real
    LOG['photo'] = {**okc, 'skin_photo_palm_lab': sp['user_palm']['skin_lab'], 'skin_photo_back_lab': sp['user_back']['skin_lab'],
                    'model_palm_median_lab': [round(float(x), 2) for x in srgb2lab(np.median(real[(Nn[:, 2] > 0.6) & np.isin(reg, [REG.index('palm')])], 0))],
                    'model_back_median_lab': [round(float(x), 2) for x in srgb2lab(np.median(real[(Nn[:, 2] < -0.6) & np.isin(reg, [REG.index('palm')])], 0))],
                    'anime_line_verts': int(line.sum()), 'disp_range': [round(float(disp.min()), 2), round(float(disp.max()), 2)]}
    pl, bl = LOG['photo']['model_palm_median_lab'], LOG['photo']['model_back_median_lab']
    LOG['photo']['dE76_palm'] = round(de76(pl, sp['user_palm']['skin_lab']), 2); LOG['photo']['dE76_back'] = round(de76(bl, sp['user_back']['skin_lab']), 2)
    LOG['photo']['dE00_palm'] = round(de2000(pl, sp['user_palm']['skin_lab']), 2); LOG['photo']['dE00_back'] = round(de2000(bl, sp['user_back']['skin_lab']), 2)
    return srgb2lin(np.clip(real, 0, 1)), srgb2lin(np.clip(an, 0, 1)), disp


def set_color_attr(o, name, C):
    me = o.data
    if name in me.color_attributes: me.color_attributes.remove(me.color_attributes[name])
    a = me.color_attributes.new(name, 'FLOAT_COLOR', 'POINT')
    rgba = np.concatenate([C, np.ones((len(C), 1))], 1)
    a.data.foreach_set('color', rgba.reshape(-1))


def s234():
    t0 = time.time()
    ref = new_ref(); H = Hand(ref)
    src = bpy.data.objects['hand_s1']
    clear_coll('hi')
    o = src.copy(); o.data = src.data.copy(); o.name = 'hand_hi'; o.data.name = 'hand_hi'; coll('hi').objects.link(o)
    for m in list(o.modifiers): o.modifiers.remove(m)
    src.hide_set(True); src.hide_render = True
    lab = labels(o, H)
    Nn = b2d(vnormals(o)) / 1000.0; Nn = nrm(Nn)
    disp, M = detail_fields(lab, Nn, H)
    pdisp = np.zeros_like(disp)
    if USE_PHOTO:
        real, an, pdisp = photo_fields(lab, Nn, H, M)
    else:
        real, an = colors(lab, M, H)
    # hand_mid＝只有大形（指節、指腹、指甲），給低面數網格貼表面用；hand_hi 另外加照片紋路（只烤進法線貼圖，低面數網格不刻掌紋）
    set_verts(o, d2b(lab['X'] + Nn * disp[:, None]))
    clear_coll('mid'); om = o.copy(); om.data = o.data.copy(); om.name = 'hand_mid'; om.data.name = 'hand_mid'; coll('mid').objects.link(om); om.hide_set(True); om.hide_render = True
    set_verts(o, d2b(lab['X'] + Nn * (disp + pdisp)[:, None]))
    set_color_attr(o, 'real', real); set_color_attr(o, 'anime', an)
    np.savez_compressed(WORK + '/hi_labels.npz', reg=lab['reg'], disp=disp, **{k: v for k, v in M.items()})
    LOG['s234'] = {'disp_min': round(float(disp.min()), 2), 'disp_max': round(float(disp.max()), 2),
                   'nail_verts': int((M['nail'] > 0.5).sum()), 'crease_verts': int((M['crease'] > 0.5).sum()),
                   'regions': {k: int((lab['reg'] == i).sum()) for i, k in enumerate(REG)}, 'sec': round(time.time() - t0, 1)}
    return o



def clean_mesh(o, minv=1000):
    """刪掉孤立的點、小碎塊（體素重建偶爾會產生幾個點的小泡泡）"""
    bm = bmesh.new(); bm.from_mesh(o.data); bm.verts.ensure_lookup_table()
    seen = set(); kill = []
    for v in bm.verts:
        if v.index in seen: continue
        st = [v]; seen.add(v.index); comp = [v]
        while st:
            x = st.pop()
            for e in x.link_edges:
                y = e.other_vert(x)
                if y.index not in seen: seen.add(y.index); st.append(y); comp.append(y)
        if len(comp) < minv: kill += comp
    kill += [v for v in bm.verts if not v.link_faces and v not in kill]
    bmesh.ops.delete(bm, geom=kill, context='VERTS'); bm.to_mesh(o.data); bm.free(); return len(kill)


# ============ LOD：重新佈線（QuadriFlow）→ 寫實版／動漫版 ============
TARGET = {'real': 3200, 'anime': 1200}     # 四邊形數（×2 ≈ 三角形數）


def make_low(kind):
    srcname = ('hand_mid' if 'hand_mid' in bpy.data.objects else 'hand_hi') if kind == 'real' else 'hand_s1'
    src = bpy.data.objects[srcname]
    clear_coll('low_' + kind)
    o = src.copy(); o.data = src.data.copy(); o.name = 'hand_' + kind; o.data.name = 'hand_' + kind; coll('low_' + kind).objects.link(o)
    o.hide_set(False); o.hide_render = False
    pass   # QuadriFlow 會丟掉頂點色
    bpy.context.view_layer.objects.active = o
    for o2 in bpy.context.view_layer.objects: o2.select_set(False)
    o.select_set(True)
    # QuadriFlow 在 Blender 裡吃不下 25 萬面（回傳 FINISHED 但沒動）→ 先減到約 1.2 萬面再重新佈線（實測可以）
    #   實測同一個網格，減到幾面會不會成功不固定 → 依序試幾種面數／亂數種子，成功就停
    clean_mesh(o); base = o.data.copy(); tries = []
    for nf, seed in ((20000, 7), (16000, 7), (10000, 7), (20000, 3), (14000, 11), (8000, 5)):
        o.data = base.copy()
        dm = o.modifiers.new('dec', 'DECIMATE'); dm.ratio = nf / (2 * len(o.data.polygons)); apply_mods(o)
        nf0 = len(o.data.polygons)
        r = bpy.ops.object.quadriflow_remesh(target_faces=TARGET[kind], use_mesh_symmetry=False, use_preserve_sharp=False, use_preserve_boundary=False, smooth_normals=False, seed=seed)
        tries.append((nf, seed, len(o.data.polygons) != nf0))
        if len(o.data.polygons) != nf0: break
    else:
        raise RuntimeError('QuadriFlow 沒有成功 %s' % tries)
    # 貼回高面數表面（QuadriFlow 的點不一定剛好在表面上）
    sw = o.modifiers.new('sw', 'SHRINKWRAP'); sw.target = src; sw.wrap_method = 'NEAREST_SURFACEPOINT'
    apply_mods(o)
    if kind == 'anime':   # 動漫版：再輕輕平滑 3 次（拇指根接縫在低面數下會變成一道硬折痕）
        sm = o.modifiers.new('sm', 'SMOOTH'); sm.factor = 0.5; sm.iterations = 3; apply_mods(o)
    me = o.data
    for p in me.polygons: p.use_smooth = True
    # 全部變三角形（glTF 要三角形；在這裡做，三角形數才準）
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.triangulate(bm, faces=bm.faces[:], quad_method='BEAUTY'); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    # UV
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.012, scale_to_bounds=True)
    bpy.ops.object.mode_set(mode='OBJECT')
    LOG['low_' + kind] = {'quadriflow_tries': tries, 'tris': tri_count(o), 'verts': len(me.vertices), 'nonmanifold': nonmanifold(o)}
    return o


def lod():
    for k in ('real', 'anime'): make_low(k)


# ============ 權重 ============
# 關節混合寬度（毫米，關節中心 ± h）：MCP（中心, h）、指根肉墊（中心往指尖 5 mm）、PIP、DIP
WB = {'mcp': (0.0, 7.0), 'pad': (5.0, 9.0), 'pip': 4.0, 'dip': 3.0}
# 拇指：CMC（從手腕漸變的 S 範圍）、MCP（前, 後 mm）、IP（±）、大魚際（離拇指骨軸幾 mm 之間從拇指權重漸變到手掌）
WT = {'cmc': (-24, 16), 'mcp': (12, 10), 'ip': 5, 'kt': (6, 42)}   # V0.3.17d：照三張彎曲照片的實驗（wt_sweep）放寬；舊值 (-12,6)/(7,6)/3.5/(11,32)
def weights(o, H):
    """V0.3.17 權重（第 2 版：所有分界都用平滑混合，避免相鄰兩點跟不同骨頭走而被拉長）
    手指：沿骨軸的位置 S 在 MCP／PIP／DIP 各混合 ± WB；離手指骨軸越遠越改用手掌的權重（0.6～1.1 倍指根寬之間漸變）
    指蹼（兩指之間、近端指節前半段）：跟隔壁手指各半，膜才不會被兩根手指拉開
    拇指：大魚際、虎口照離拇指骨軸的距離，從拇指的權重漸變到手腕（大魚際有一部分跟拇指掌骨走）"""
    ref = H.ref; X = b2d(verts(o)); n = len(X)
    lab = labels(o, H, X)
    reg = lab['reg']; ch = lab['ch']; J = {nm: i for i, nm in enumerate(ref.names)}
    Lv = ref.lvn
    mcpL = np.array([Lv[jn(f, 'phalanx-proximal')][0] for f in FINGERS])
    def palm_rule(i):
        w = np.zeros(25); L, V = X[i, 0], X[i, 1]
        t = np.interp(L, mcpL[::-1], np.arange(4)[::-1]); k0 = int(min(np.floor(t), 2)); a = t - k0
        wr = 1 - sstep(-5, 25, V)
        w[J[jn(FINGERS[k0], 'metacarpal')]] = (1 - a) * (1 - wr); w[J[jn(FINGERS[k0 + 1], 'metacarpal')]] = a * (1 - wr); w[J['wrist']] += wr
        return w
    def finger_rule(f, i, pad=False):
        w = np.zeros(25); S = ch[f][0][i]; l = H.seglen(f)
        c0, h0 = WB['pad'] if pad else WB['mcp']; hp, hd = WB['pip'], WB['dip']
        w0 = sstep(c0 - h0, c0 + h0, S); w1 = sstep(l[0] - hp, l[0] + hp, S); w2 = sstep(l[0] + l[1] - hd, l[0] + l[1] + hd, S)
        w[J[jn(f, 'metacarpal')]] = 1 - w0; w[J[jn(f, 'phalanx-proximal')]] = w0 * (1 - w1)
        w[J[jn(f, 'phalanx-intermediate')]] = w1 * (1 - w2); w[J[jn(f, 'phalanx-distal')]] = w2
        return w
    def thumb_rule(i):
        w = np.zeros(25); S = ch['thumb'][0][i]; l = H.seglen('thumb')
        w0 = sstep(WT['cmc'][0], WT['cmc'][1], S); w1 = sstep(l[0] - WT['mcp'][0], l[0] + WT['mcp'][1], S); w2 = sstep(l[0] + l[1] - WT['ip'], l[0] + l[1] + WT['ip'], S)
        w[J['wrist']] = 1 - w0; w[J['thumb-metacarpal']] = w0 * (1 - w1); w[J['thumb-phalanx-proximal']] = w1 * (1 - w2); w[J['thumb-phalanx-distal']] = w2
        return w
    fd = np.array([ch[f][1] for f in FINGERS])
    near_f = np.where(np.isin(reg, [REG.index(f) for f in FINGERS]), reg - 1, fd.argmin(0))
    W = np.zeros((n, 25)); web_zone = np.zeros(n, bool)
    for i in range(n):
        r = REG[reg[i]]
        if r == 'thumb':
            W[i] = thumb_rule(i); continue
        # V0.3.17b：大魚際、虎口、手掌共用同一個連續的場——離拇指骨軸 11～32 mm 之間從「拇指的權重」漸變到「手掌／手指的權重」
        #   （以前大魚際／虎口跟手掌各算各的，交界一邊 0.49 拇指掌骨、一邊 0，彎拇指時那條邊被拉長 5～6 倍＝拇指根的摺痕）
        kt = 1 - sstep(WT['kt'][0], WT['kt'][1], ch['thumb'][1][i])
        if r in ('thenar', 'web'):
            W[i] = kt * thumb_rule(i) + (1 - kt) * palm_rule(i); continue
        k = near_f[i]; f = FINGERS[k]; S, dist, AN, AL = (c[i] for c in ch[f]); l = H.seglen(f); bM = H.cfg['finger'][f]['bM']
        tf = (1 - sstep(0.6 * bM, 1.1 * bM, dist)) * sstep(-14, -6, S)
        w = tf * finger_rule(f, i, r == 'pad') + (1 - tf) * palm_rule(i)
        # 指蹼：近端指節前半段、靠隔壁手指那一側 → 跟隔壁手指的權重混（交界處各半）
        side = 1 if AL > 0 else -1   # +AL＝往食指（拇指）那側＝FINGERS 編號小的那根
        g = k - 1 if side > 0 else k + 1
        if 0 <= g < 4 and S > -6 and min(S / l[0], ch[FINGERS[g]][0][i] / H.seglen(FINGERS[g])[0]) < 0.6:
            # V0.3.17e：照「離兩根手指骨軸的相對距離」分（正中間＝各半，兩邊算出來一樣 → 指縫中間不會有一條邊被拉開）
            dg = ch[FINGERS[g]][1][i]; rel = dist / max(dist + dg, 1e-6)
            sg_ = ch[FINGERS[g]][0][i] / H.seglen(FINGERS[g])[0]; sf_ = S / l[0]
            tw = sstep(0.3, 0.7, rel) * (1 - sstep(0.35, 0.6, min(sf_, sg_)))   # 兩根手指 MCP 高度不同（小指低）→ 用兩邊比較小的那個，兩側算出來才一樣
            if tw > 0.01:
                web_zone[i] = True
                gname = FINGERS[g]
                w = (1 - tw) * w + tw * (tf * finger_rule(gname, i) + (1 - tf) * palm_rule(i))
        W[i] = kt * thumb_rule(i) + (1 - kt) * w if (kt > 0.001 and r not in FINGERS) else w   # 手指本身不混拇指（每根手指只受自己的骨頭影響）
    W[W < 1e-3] = 0
    order = np.argsort(-W, 1)[:, :4]; W4 = np.take_along_axis(W, order, 1); W4 /= W4.sum(1, keepdims=True)
    lab['web_zone'] = web_zone
    return order, W4, lab


def check_weights(JI, JW, lab, H):
    """乾淨度：手指上（MCP 之後 3 mm 起）的點，不能有別根手指的骨頭；每點權重和＝1"""
    names = H.ref.names; bad = 0; tot = 0
    for f in FINGERS + ['thumb']:
        S, dist = lab['ch'][f][0], lab['ch'][f][1]
        own = lab['reg'] == REG.index(f)
        m = own & (S > (WT['cmc'][1] if f == 'thumb' else 3)) & ~lab.get('web_zone', np.zeros(len(S), bool))   # 拇指 CMC 附近（8 mm 內）本來就要跟手腕混；指蹼（兩指之間的膜）另外算
        for i in np.nonzero(m)[0]:
            tot += 1
            for k in range(4):
                if JW[i, k] > 0 and not names[JI[i, k]].startswith(f): bad += 1; break
    return {'finger_verts': int(tot), 'foreign_bone_verts': int(bad), 'web_zone_verts': int(lab.get('web_zone', np.zeros(1)).sum()), 'sum_err': float(np.abs(JW.sum(1) - 1).max()), 'max_infl': int((JW > 0).sum(1).max())}


# ============ 烤貼圖（Cycles：高面數 → 低面數） ============
TEX = {'real': 1024, 'anime': 512}


def node_mat(name, attr=None, img=None, nimg=None, rough=0.6):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree
    for n in list(nt.nodes):
        if n.type not in ('BSDF_PRINCIPLED', 'OUTPUT_MATERIAL'): nt.nodes.remove(n)
    bs = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'); bs.inputs['Roughness'].default_value = rough
    if attr:
        ca = nt.nodes.new('ShaderNodeVertexColor'); ca.layer_name = attr; nt.links.new(ca.outputs[0], bs.inputs['Base Color'])
    if img:
        t = nt.nodes.new('ShaderNodeTexImage'); t.image = img; t.name = 'col'; nt.links.new(t.outputs[0], bs.inputs['Base Color'])
    if nimg:
        t2 = nt.nodes.new('ShaderNodeTexImage'); t2.image = nimg; t2.name = 'nrm'; nimg.colorspace_settings.name = 'Non-Color'
        nm = nt.nodes.new('ShaderNodeNormalMap'); nt.links.new(t2.outputs[0], nm.inputs['Color']); nt.links.new(nm.outputs[0], bs.inputs['Normal'])
    return m


def bake_one(low, hi, img, btype, ext=0.003, ray=0.008):
    sc = bpy.context.scene
    m = node_mat('M_bake_' + low.name)
    t = m.node_tree.nodes.new('ShaderNodeTexImage'); t.image = img
    for n in m.node_tree.nodes: n.select = False
    t.select = True; m.node_tree.nodes.active = t
    low.data.materials.clear(); low.data.materials.append(m)
    for o2 in bpy.context.view_layer.objects: o2.select_set(False)
    hi.hide_set(False); low.hide_set(False); hi.select_set(True); low.select_set(True); bpy.context.view_layer.objects.active = low
    b = sc.render.bake; b.use_selected_to_active = True; b.cage_extrusion = ext; b.max_ray_distance = ray; b.margin = 8
    if btype == 'DIFFUSE':
        b.use_pass_direct = False; b.use_pass_indirect = False; b.use_pass_color = True
        bpy.ops.object.bake(type='DIFFUSE', pass_filter={'COLOR'})
    else:
        b.normal_space = 'TANGENT'
        bpy.ops.object.bake(type='NORMAL')


def bake():
    sc = bpy.context.scene; eng = sc.render.engine
    sc.render.engine = 'CYCLES'; sc.cycles.samples = 1; sc.cycles.device = 'CPU'
    hi = bpy.data.objects['hand_hi']
    hi.data.materials.clear()
    for kind in ('real', 'anime'):
        low = bpy.data.objects['hand_' + kind]; R = TEX[kind]
        hi.data.materials.clear(); hi.data.materials.append(node_mat('M_hi_' + kind, attr=kind))
        for nm in ('col', 'nrm') if kind == 'real' else ('col',):
            iname = f'hand_{kind}_{nm}'
            if iname in bpy.data.images: bpy.data.images.remove(bpy.data.images[iname])
            img = bpy.data.images.new(iname, R, R, alpha=False, float_buffer=False)
            if nm == 'nrm': img.colorspace_settings.name = 'Non-Color'
            t0 = time.time(); bake_one(low, hi, img, 'DIFFUSE' if nm == 'col' else 'NORMAL', *((0.003, 0.008) if kind == 'real' else (0.006, 0.016)))   # 動漫版有平滑過、離高面數表面比較遠，射線要長一點（不然指甲上會有黑條）
            for retry in range(2):   # V0.3.17d：偶爾整張烤成黑的（原因不明，重烤就好）→ 檢查平均值，黑的就重烤
                if np.asarray(img.pixels[:], dtype=np.float32).reshape(-1, 4)[:, :3].mean() > 0.02: break
                hi.data.materials.clear(); hi.data.materials.append(node_mat('M_hi_' + kind, attr=kind))
                bake_one(low, hi, img, 'DIFFUSE' if nm == 'col' else 'NORMAL', *((0.003, 0.008) if kind == 'real' else (0.006, 0.016)))
                LOG.setdefault('bake_retry', []).append(iname)
            img.filepath_raw = WORK + f'/{iname}.png'; img.file_format = 'PNG'; img.save()
            LOG.setdefault('bake', {})[iname] = round(time.time() - t0, 1)
        col = bpy.data.images[f'hand_{kind}_col']; nim = bpy.data.images.get(f'hand_{kind}_nrm') if kind == 'real' else None
        low.data.materials.clear(); low.data.materials.append(node_mat('M_' + kind, img=col, nimg=nim, rough=0.55 if kind == 'real' else 0.8))
    sc.render.engine = eng
    hi.data.materials.clear(); hi.data.materials.append(node_mat('M_hi_real', attr='real'))


# ============ 輸出 glb ============
def img_bytes(img, path, fmt='JPEG', q=90):
    sc = bpy.context.scene; st = sc.render.image_settings
    old = (st.file_format, st.quality, st.color_mode)
    st.file_format = fmt; st.quality = q; st.color_mode = 'RGB'
    img.save_render(path, scene=sc)
    st.file_format, st.quality, st.color_mode = old
    return open(path, 'rb').read()


def mesh_arrays(o):
    me = o.data; me.calc_loop_triangles() if hasattr(me, 'calc_loop_triangles') else None
    nv = len(me.vertices); X = b2d(verts(o))
    Nv = np.zeros(nv * 3); me.vertices.foreach_get('normal', Nv); Nv = nrm(b2d(Nv.reshape(-1, 3)) / 1000.0)
    tri_loops = np.array([[l for l in p.loop_indices] for p in me.polygons])   # 全部已經是三角形
    lv = np.zeros(len(me.loops), int); me.loops.foreach_get('vertex_index', lv)
    uv = np.zeros(len(me.loops) * 2); me.uv_layers.active.data.foreach_get('uv', uv); uv = uv.reshape(-1, 2)
    # 每個角（loop）→ 唯一的（頂點, UV）
    key = np.round(np.concatenate([lv[:, None], uv * 65536], 1)).astype(np.int64)
    uk, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.reshape(-1)
    first = np.zeros(len(uk), int); first[inv[::-1]] = np.arange(len(lv))[::-1]
    vid = lv[first]
    return X, Nv, vid, uv[first], inv[tri_loops]


def export():
    ref = new_ref(); H = Hand(ref); out = {}
    for kind in ('real', 'anime'):
        o = bpy.data.objects['hand_' + kind]
        JI, JW, lab = weights(o, H)
        out[kind + '_weights'] = check_weights(JI, JW, lab, H)
        X, Nv, vid, uv, tris = mesh_arrays(o)
        Pg = ref.to_g(X[vid]); Ng = nrm(Nv[vid] @ ref.R.T)
        uvg = np.stack([uv[:, 0], 1 - uv[:, 1]], 1)
        col = img_bytes(bpy.data.images[f'hand_{kind}_col'], WORK + f'/hand_{kind}_col.jpg', 'JPEG', 88 if kind == 'real' else 85)
        nrmb = img_bytes(bpy.data.images['hand_real_nrm'], WORK + '/hand_real_nrm.jpg', 'JPEG', 92) if (kind == 'real' and USE_NRM) else None
        fn = OUT + f'/hand_{kind}.glb'
        size = write_glb(fn, ref, Pg, Ng, tris, JI[vid], JW[vid], uv=uvg, tex=col, normal_tex=nrmb, rough=0.55 if kind == 'real' else 0.8, name='hand_' + kind)
        out[kind] = {'file': fn, 'bytes': size, 'tris': int(len(tris)), 'verts_gltf': int(len(Pg)), 'tex_col_kb': round(len(col) / 1024, 1), 'tex_nrm_kb': round(len(nrmb) / 1024, 1) if nrmb else 0}
        np.savez_compressed(WORK + f'/low_{kind}.npz', X=X, JI=JI, JW=JW, tris=tris, vid=vid, uv=uv)
    LOG['export'] = out


# ============ 擺姿勢：彎曲測試＋對照圖 ============
def load_meshes(ref):
    d = json.load(open(WORK + '/old_lowpoly.json'))
    P = np.array(d['pos'], float).reshape(-1, 3)
    out = {'old': {'X': ref.to_lvn(P), 'JI': np.array(d['ji']).reshape(-1, 4), 'JW': np.array(d['jw'], float).reshape(-1, 4), 'T': np.arange(len(P)).reshape(-1, 3)}}
    for k in ('real', 'anime'):
        z = np.load(WORK + f'/low_{k}.npz')
        out[k] = {'X': z['X'], 'JI': z['JI'], 'JW': z['JW'], 'T': z['vid'][z['tris']], 'vid': z['vid'], 'uv': z['uv'], 'tris': z['tris']}
    return out


def bend_test(H, M, Hs=None):
    """握拳時：翻面的三角形數、各指 PIP 處厚度（彎後 ÷ 彎前）"""
    res = {}; names = H.ref.names
    for k in ('old', 'real', 'anime'):
        H = (Hs or {}).get(k, H); bones = pose_bones(H, POSES['fist'])
        m = M[k]; X, JI, JW, T = m['X'], m['JI'], m['JW'], m['T']
        Y = lbs(X, JI, JW, names, bones)
        n0 = face_normals(X, T); n1 = face_normals(Y, T)
        dom = JI[np.arange(len(X)), JW.argmax(1)]
        Rf = np.array([bones[names[dom[t[0]]]][0] for t in T])
        exp = np.einsum('nij,nj->ni', Rf, n0)
        flipped = int((np.sum(n1 * exp, 1) < 0).sum())
        th = {}
        for f in FINGERS:
            S, dist, AN, AL = H.chain_coords(f, X); l = H.seglen(f)
            sel = (np.abs(S - l[0]) < 1.5) & (dist < 0.75 * H.cfg['finger'][f]['bP'])
            if sel.sum() < 4: continue
            u = nrm(H.chain[f][1] - H.chain[f][0]); n = orth(np.array([0, 0, 1.0]), u)
            R1 = bones[jn(f, 'phalanx-proximal')][0]; R2 = bones[jn(f, 'phalanx-intermediate')][0]
            npz = nrm(R1 @ n + R2 @ n)
            t0 = np.ptp(X[sel] @ n); t1 = np.ptp(Y[sel] @ npz)
            th[f] = round(float(t1 / t0), 2)
        E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
        st = {}
        for pn, pz in POSES.items():
            Yp = lbs(X, JI, JW, names, pose_bones(H, pz))
            st[pn] = round(float((np.linalg.norm(Yp[E[:, 0]] - Yp[E[:, 1]], axis=1) / np.maximum(np.linalg.norm(X[E[:, 0]] - X[E[:, 1]], axis=1), 1e-6)).max()), 2)
        res[k] = {'tris': int(len(T)), 'flipped_fist': flipped, 'PIP_thick_ratio_fist': th, 'max_edge_stretch': st}
    return res


def render_setup():
    sc = bpy.context.scene
    try: sc.render.engine = 'BLENDER_EEVEE_NEXT'
    except TypeError: pass
    sc.render.resolution_x, sc.render.resolution_y = 1200, 640; sc.render.film_transparent = False
    w = sc.world or bpy.data.worlds.new('W'); sc.world = w; w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == 'BACKGROUND'); bg.inputs[0].default_value = (0.30, 0.30, 0.31, 1); bg.inputs[1].default_value = 1.0
    for nm in ('Key', 'Fill'):
        if nm not in bpy.data.objects:
            L = bpy.data.lights.new(nm, 'SUN'); ob = bpy.data.objects.new(nm, L); sc.collection.objects.link(ob)
    if 'CamR' not in bpy.data.objects:
        c = bpy.data.cameras.new('CamR'); c.type = 'ORTHO'; ob = bpy.data.objects.new('CamR', c); sc.collection.objects.link(ob)
    sc.camera = bpy.data.objects['CamR']
    try: sc.view_settings.view_transform = 'Standard'
    except Exception: pass


def old_mat():
    m = bpy.data.materials.get('M_old') or bpy.data.materials.new('M_old'); m.use_nodes = True
    bs = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    c = srgb2lin(np.array([0xa4, 0x8a, 0x7a]) / 255.0); bs.inputs['Base Color'].default_value = (*c, 1); bs.inputs['Roughness'].default_value = 0.85
    return m


def place(name, X, T, uv_corner, mat, dx, smooth=True):
    V = d2b(X) + np.array([dx, 0, 0])
    o = mk_obj(name, V, T, 'render')
    assert np.asarray(T).max() < len(V)
    if uv_corner is not None:
        ul = o.data.uv_layers.new(name='UV'); ul.data.foreach_set('uv', uv_corner.reshape(-1))
    for p in o.data.polygons: p.use_smooth = smooth
    o.data.materials.append(mat); return o


def poses():
    ref = new_ref(); H = Hand(ref); H0 = Hand(Ref()); M = load_meshes(Ref())   # 舊手綁在原本的骨架上 → 用原骨架擺姿勢
    Hs = {'old': H0, 'real': H, 'anime': H}
    LOG['bend'] = bend_test(H, M, Hs)
    if not bpy.app.background:   # GUI 裡 bpy.ops.render.render 會卡死（2026-12-16 實測卡 20 分鐘）→ 只在背景 Blender 算圖
        return
    render_setup(); clear_coll('render')
    for o in bpy.context.view_layer.objects:
        if o.type == 'MESH' and o.name not in ('CamR',): o.hide_render = True; o.hide_set(True)
    sc = bpy.context.scene; cam = bpy.data.objects['CamR']; names = ref.names
    def ld(nm, noncolor=False):
        im = bpy.data.images.load(WORK + f'/{nm}.png', check_existing=True)
        if noncolor: im.colorspace_settings.name = 'Non-Color'
        return im
    mats = {'old': old_mat(), 'real': node_mat('M_real', img=ld('hand_real_col'), nimg=(ld('hand_real_nrm', True) if USE_NRM else None), rough=0.55),
            'anime': node_mat('M_anime', img=ld('hand_anime_col'), rough=0.8)}
    files = []
    PP = json.load(open(WORK + '/pose_photos.json', encoding='utf8')) if os.path.exists(WORK + '/pose_photos.json') else {}
    ALL = list(POSES.items()) + [(k, None) for k in PP]
    for pn, pose in ALL:
      if pose is None:   # V0.3.17d：使用者三張彎曲手勢（照片關節點，推出手掌修正後；跟遊戲一樣骨頭放在追蹤點）
          Tt = clamp_targets(H, {k: np.array(p) for k, p in PP[pn]['targets_LVN'].items()})[0]
          BN = {k: pose_to_targets(Hs[k], Tt, at_targets=True) for k in Hs}
      else:
          BN = {k: pose_bones(Hs[k], pose) for k in Hs}
      for side, sgn in (('palm', -1), ('back', 1)):
        clear_coll('render'); allV = []
        for j0, k in enumerate(('old', 'real', 'anime')):
            j = j0 if sgn < 0 else 2 - j0   # 背面相機轉 180°：反過來排，畫面上一樣是 舊｜寫實｜動漫
            m = M[k]; Y = lbs(m['X'], m['JI'], m['JW'], names, BN[k])
            if k == 'old': o = place('R_old', Y, m['T'], None, mats[k], j * 0.17, smooth=False)
            else:
                uvc = m['uv'][m['tris']]   # 每個三角形 3 個角的 UV
                o = place('R_' + k, Y[m['vid']], m['tris'], uvc, mats[k], j * 0.17)   # 頂點＝拆開 UV 縫之後的點（vid），三角形索引指向它們
            allV.append(d2b(Y) + np.array([j * 0.17, 0, 0]))
        A = np.concatenate(allV); lo, hi = A.min(0), A.max(0); c = (lo + hi) / 2
        cam.data.ortho_scale = max(hi[0] - lo[0], (hi[2] - lo[2]) * 1200 / 640) * 1.08
        if True:
            cam.location = (c[0], c[1] + sgn * 0.6, c[2]); cam.rotation_euler = (math.radians(90), 0, 0 if sgn < 0 else math.radians(180))
            key = bpy.data.objects['Key']; key.data.energy = 2.2;   # V0.3.17c：跟同角度算圖一樣的亮度（白色正面≈1.0），膚色才看得準
            bpy.data.objects['Fill'].data.energy = 0.6; key.rotation_euler = (math.radians(90 - 35) * (1), 0, math.radians(-30 if sgn < 0 else 150))
            fill = bpy.data.objects['Fill']; fill.data.energy = 0.6; fill.rotation_euler = (math.radians(60), 0, math.radians(40 if sgn < 0 else 220))
            fp = IMG + f'/{pn}_{side}.png'; sc.render.filepath = fp
            bpy.ops.render.render(write_still=True); files.append(fp)
    LOG['renders'] = files


def wb_sweep():
    """權重混合寬度實驗：只算握拳的彎曲數字，不輸出"""
    ref = new_ref(); H = Hand(ref); res = []
    o = bpy.data.objects['hand_real']; X = b2d(verts(o))
    T = np.array([list(p.vertices) for p in o.data.polygons])
    for mcp, pip, dip in ((7, 4, 3), (5, 3, 2.2), (4, 2.5, 1.8), (6, 2.5, 2), (5, 2, 1.5)):
        WB['mcp'] = (0.0, mcp); WB['pip'] = pip; WB['dip'] = dip
        JI, JW, lab = weights(o, H)
        r = bend_test(H, {'old': {'X': X, 'JI': JI, 'JW': JW, 'T': T}, 'real': {'X': X, 'JI': JI, 'JW': JW, 'T': T}, 'anime': {'X': X, 'JI': JI, 'JW': JW, 'T': T}})['real']
        res.append({'mcp': mcp, 'pip': pip, 'dip': dip, **r})
    LOG['wb_sweep'] = res


def render_photo():
    """V0.3.17c：跟使用者照片同角度的算圖（背景 Blender）：照片的 21 個關節點 → 擺姿勢（pose_to_targets，跟遊戲同做法）
    → 正交相機正對手心（手心照）或手背（手背照）→ 存算圖與「算圖像素 ↔ (L,V) mm」的對應，之後 photo_compare.py 疊到照片上。
    輸出：img/photo_<名稱>_<real|anime>.png（只有模型，可上 git）、work/photo_render.json"""
    if not bpy.app.background: return
    ref = new_ref(); H = Hand(ref); M = load_meshes(Ref()); names = ref.names
    render_setup(); clear_coll('render'); sc = bpy.context.scene; cam = bpy.data.objects['CamR']
    for o in bpy.context.view_layer.objects:
        if o.type == 'MESH': o.hide_render = True
    def ld(nm, noncolor=False):
        im = bpy.data.images.load(WORK + f'/{nm}.png', check_existing=True)
        if noncolor: im.colorspace_settings.name = 'Non-Color'
        return im
    mats = {'real': node_mat('M_real', img=ld('hand_real_col'), nimg=(ld('hand_real_nrm', True) if USE_NRM else None), rough=0.55), 'anime': node_mat('M_anime', img=ld('hand_anime_col'), rough=0.8)}
    info = {}
    for nm in ('user_palm', 'user_back'):
        T, pm = photo_targets(H, nm); bones = pose_to_targets(H, T)
        Hh, Ww = pm.core.shape; Ai = np.linalg.inv(pm.Aff[:2]); o0 = pm.Aff[2]
        corners = np.array([[0, 0], [Ww, 0], [0, Hh], [Ww, Hh]], float) * 1.0
        LV = (corners - o0) @ Ai; lo, hi = LV.min(0), LV.max(0); c = (lo + hi) / 2
        mpp = 0.25; RW, RH = int((hi[0] - lo[0]) / mpp), int((hi[1] - lo[1]) / mpp)
        sc.render.resolution_x, sc.render.resolution_y = RW, RH; sc.render.film_transparent = True
        sgn = -1 if nm == 'user_palm' else 1
        cam.data.ortho_scale = max(RW, RH) * mpp / 1000.0
        cam.location = (c[0] / 1000.0, sgn * 0.6, c[1] / 1000.0); cam.rotation_euler = (math.radians(90), 0, 0 if sgn < 0 else math.radians(180))
        # 背面相機轉 180°：畫面右邊＝−L；中心要用 L 的鏡像
        if sgn > 0: cam.location = (c[0] / 1000.0, 0.6, c[1] / 1000.0)
        # 光：讓正對相機的白色面＝1.0（太陽 2.2／π≈0.70＋環境 0.30）→ 算圖顏色≈貼圖，才能跟照片比色
        wd = sc.world.node_tree.nodes; bgn = next(n for n in wd if n.type == 'BACKGROUND'); bgn.inputs[0].default_value = (0.30, 0.30, 0.30, 1); bgn.inputs[1].default_value = 1.0
        key = bpy.data.objects['Key']; key.data.energy = 2.2; key.rotation_euler = (0 if sgn < 0 else math.radians(180), 0, 0)   # 光從相機方向來（照片是室內正面光）
        if sgn < 0: key.rotation_euler = (math.radians(90), 0, 0)
        else: key.rotation_euler = (math.radians(-90), 0, 0)
        bpy.data.objects['Fill'].data.energy = 0.0
        for kind in ('real', 'anime'):
            clear_coll('render'); m = M[kind]; Y = lbs(m['X'], m['JI'], m['JW'], names, bones)
            place('R_' + kind, Y[m['vid']], m['tris'], m['uv'][m['tris']], mats[kind], 0.0)
            fp = IMG + f'/photo_{nm}_{kind}.png'; sc.render.filepath = fp; bpy.ops.render.render(write_still=True)
        info[nm] = {'center_LV': c.tolist(), 'mm_per_px': mpp, 'size': [RW, RH], 'mirror_L': sgn > 0}
    sc.render.film_transparent = False
    json.dump(info, open(WORK + '/photo_render.json', 'w'), indent=1)
    LOG['photo_render'] = info



def pose_quality(H, M, bones, names):
    """彎曲品質：翻面三角形、邊拉長／壓縮、手指穿進手掌（手指頂點在手掌表面內側多深）"""
    from mathutils.kdtree import KDTree
    res = {}
    for kind in ('real', 'anime'):
        m = M[kind]; X, JI, JW, T = m['X'], m['JI'], m['JW'], m['T']
        Y = lbs(X, JI, JW, names, bones)
        n0 = face_normals(X, T); n1 = face_normals(Y, T); dom = JI[np.arange(len(X)), JW.argmax(1)]
        Rf = np.array([bones[names[dom[t[0]]]][0] for t in T]); flipped = int((np.sum(n1 * np.einsum('nij,nj->ni', Rf, n0), 1) < 0).sum())
        E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); r = np.linalg.norm(Y[E[:, 0]] - Y[E[:, 1]], axis=1) / np.maximum(np.linalg.norm(X[E[:, 0]] - X[E[:, 1]], axis=1), 1e-6)
        dn = np.array([names[k] for k in dom])
        palm = np.array([n == 'wrist' or n.endswith('metacarpal') and not n.startswith('thumb') for n in dn])
        fing = np.array([('phalanx' in n) and not n.startswith('thumb') for n in dn]) | np.array([n.startswith('thumb-phalanx') for n in dn])
        vn = np.zeros_like(Y)
        for k in range(3): np.add.at(vn, T[:, k], n1)
        vn = nrm(vn)
        kd = KDTree(int(palm.sum())); pi = np.nonzero(palm)[0]
        for j, i in enumerate(pi): kd.insert(Y[i].tolist(), j)
        kd.balance(); depth = 0.0; cnt = 0
        for i in np.nonzero(fing)[0]:
            co, j, dist = kd.find(Y[i].tolist())
            if j is None or dist > 8: continue
            p = pi[j]; sd = float((Y[i] - Y[p]) @ vn[p])
            if sd < -1.0: cnt += 1; depth = min(depth, sd)
        th = np.isin(dom, [names.index(n) for n in ('thumb-metacarpal', 'thumb-phalanx-proximal')]) | (dn == 'wrist')
        thE = th[E[:, 0]] & th[E[:, 1]]
        res[kind] = {'flipped': flipped, 'edge_max': round(float(r.max()), 2), 'edge_min': round(float(r.min()), 2),
                     'thumb_base_edge_min': round(float(r[thE].min()), 2) if thE.any() else None, 'thumb_base_edge_max': round(float(r[thE].max()), 2) if thE.any() else None,
                     'finger_into_palm_verts': cnt, 'finger_into_palm_max_mm': round(-depth, 1)}
    return res


def render_pose_photos():
    """V0.3.17d：三張彎曲手勢照片 → 同角度算圖（相機＝照片的正交投影，照片已左右翻回右手）＋彎曲品質數字"""
    ref = new_ref(); H = Hand(ref); M = load_meshes(Ref()); names = ref.names
    PP = json.load(open(WORK + '/pose_photos.json', encoding='utf8')); out = {}
    for nm, v in PP.items():
        T = {k: np.array(p) for k, p in v['targets_LVN'].items()}; bones = pose_to_targets(H, T, at_targets=True)   # 跟遊戲一樣：骨頭放在追蹤點
        Tc, moved = clamp_targets(H, T)
        out[nm] = {'quality': pose_quality(H, M, bones, names), 'quality_clamped': pose_quality(H, M, pose_to_targets(H, Tc, at_targets=True), names), 'clamp_moved_mm': moved}
        # 模型擺好之後各指尖的落點（LVN）vs 照片目標
        out[nm]['tip_err_mm'] = {f: round(float(np.linalg.norm(bones[jn(f, 'tip')][2] - T[jn(f, 'tip')])), 1) for f in FINGERS + ['thumb']}
    LOG['pose_photos'] = out
    if not bpy.app.background: return
    render_setup(); sc = bpy.context.scene; cam = bpy.data.objects['CamR']
    for o in bpy.context.view_layer.objects:
        if o.type == 'MESH': o.hide_render = True
    def ld(n2, noncolor=False):
        im = bpy.data.images.load(WORK + f'/{n2}.png', check_existing=True)
        if noncolor: im.colorspace_settings.name = 'Non-Color'
        return im
    mats = {'real': node_mat('M_real', img=ld('hand_real_col'), nimg=(ld('hand_real_nrm', True) if USE_NRM else None), rough=0.55), 'anime': node_mat('M_anime', img=ld('hand_anime_col'), rough=0.8)}
    wd = sc.world.node_tree.nodes; bgn = next(n for n in wd if n.type == 'BACKGROUND'); bgn.inputs[0].default_value = (0.30, 0.30, 0.30, 1)
    from mathutils import Matrix
    for nm, v in PP.items():
        T = {k: np.array(p) for k, p in v['targets_LVN'].items()}; bones = pose_to_targets(H, clamp_targets(H, T)[0] if CLAMP else T, at_targets=True)
        R = np.array(v['sim']['R']); s = v['sim']['s']; t = np.array(v['sim']['t']); W, Hh = v['size']
        D = lambda a: np.array([a[0], -a[2], a[1]])   # LVN 向量 → Blender 顯示座標
        ax, ay, az = D(R[:, 0]), D(R[:, 1]), D(R[:, 2])
        cen = s * (R @ np.array([W / 2, -Hh / 2, 0.0])) + t
        cam.matrix_world = Matrix(((ax[0], ay[0], az[0], 0), (ax[1], ay[1], az[1], 0), (ax[2], ay[2], az[2], 0), (0, 0, 0, 1)))
        cam.location = tuple(d2b(np.array([cen]))[0] + az * 0.6)
        cam.data.ortho_scale = W * s / 1000.0
        sc.render.resolution_x, sc.render.resolution_y = W // 4, Hh // 4; sc.render.film_transparent = True
        key = bpy.data.objects['Key']; key.data.energy = 2.2; key.matrix_world = cam.matrix_world.copy(); bpy.data.objects['Fill'].data.energy = 0.0
        for kind in ('real', 'anime'):
            clear_coll('render'); m = M[kind]; Y = lbs(m['X'], m['JI'], m['JW'], names, bones)
            place('R_' + kind, Y[m['vid']], m['tris'], m['uv'][m['tris']], mats[kind], 0.0)
            sc.render.filepath = IMG + f'/pose_{nm}_{kind}.png'; bpy.ops.render.render(write_still=True)
    sc.render.film_transparent = False



def wt_sweep():
    """拇指權重混合寬度實驗：三個照片姿勢下拇指根的最小邊壓縮比、翻面數"""
    ref = new_ref(); H = Hand(ref); names = ref.names; PP = json.load(open(WORK + '/pose_photos.json', encoding='utf8')); res = []
    o = bpy.data.objects['hand_real']; X = b2d(verts(o)); Tm = np.array([list(p.vertices) for p in o.data.polygons])
    for cfg in ({'cmc': (-12, 6), 'mcp': (7, 6), 'ip': 3.5, 'kt': (11, 32)}, {'cmc': (-20, 12), 'mcp': (10, 8), 'ip': 5, 'kt': (8, 38)},
                {'cmc': (-24, 16), 'mcp': (12, 10), 'ip': 5, 'kt': (6, 42)}, {'cmc': (-20, 12), 'mcp': (12, 10), 'ip': 6, 'kt': (10, 40)}):
        WT.update(cfg); JI, JW, lab = weights(o, H); Mx = {'real': {'X': X, 'JI': JI, 'JW': JW, 'T': Tm}, 'anime': {'X': X, 'JI': JI, 'JW': JW, 'T': Tm}}
        r = {'cfg': {k: v for k, v in cfg.items()}}
        for nm, v in PP.items():
            T = {k: np.array(p) for k, p in v['targets_LVN'].items()}; q = pose_quality(H, Mx, pose_to_targets(H, clamp_targets(H, T)[0], at_targets=True), names)['real']
            r[nm] = {k: q[k] for k in ('flipped', 'thumb_base_edge_min', 'thumb_base_edge_max', 'edge_max')}
        res.append(r)
    LOG['wt_sweep'] = res


def web_closeup():
    """V0.3.17e：指縫特寫——張開手（rest）與劍指，手心／手背，寫實與動漫；框在 MCP 到 PIP 之間（L −55～45、V 55～140 mm）"""
    if not bpy.app.background: return
    ref = new_ref(); H = Hand(ref); M = load_meshes(Ref()); names = ref.names
    render_setup(); sc = bpy.context.scene; cam = bpy.data.objects['CamR']
    for o in bpy.context.view_layer.objects:
        if o.type == 'MESH': o.hide_render = True
    def ld(n2, noncolor=False):
        im = bpy.data.images.load(WORK + f'/{n2}.png', check_existing=True)
        if noncolor: im.colorspace_settings.name = 'Non-Color'
        return im
    NOMAP = os.environ.get('HAND_NONRM') == '1'
    mats = {'real': node_mat('M_real', img=ld('hand_real_col'), nimg=None if (NOMAP or not USE_NRM) else ld('hand_real_nrm', True), rough=0.55), 'anime': node_mat('M_anime', img=ld('hand_anime_col'), rough=0.8)}
    sc.render.resolution_x, sc.render.resolution_y = 1000, 840
    for pn in ('open', 'sword'):
        bones = pose_bones(H, POSES[pn])
        for side, sgn in (('palm', -1), ('back', 1)):
            clear_coll('render')
            for j, kind in enumerate(('real', 'anime')):
                m = M[kind]; Y = lbs(m['X'], m['JI'], m['JW'], names, bones)
                jj = j if sgn < 0 else 1 - j
                place('R_' + kind, Y[m['vid']], m['tris'], m['uv'][m['tris']], mats[kind], jj * 0.105)
            cam.data.ortho_scale = 0.21; cam.location = (0.0475 - 0.005, sgn * 0.6, 0.098)
            cam.rotation_euler = (math.radians(90), 0, 0 if sgn < 0 else math.radians(180))
            key = bpy.data.objects['Key']; key.data.energy = 2.2; key.rotation_euler = (math.radians(55), 0, math.radians(-30 if sgn < 0 else 150))
            sc.render.filepath = IMG + f'/web_{pn}_{side}' + ('_nonrm' if NOMAP else '') + '.png'; bpy.ops.render.render(write_still=True)


# ---- 最後：執行指定的階段 ----
if __name__ == '__main__' and 'STAGE' in globals():
    run(STAGE)
    print(json.dumps(LOG, ensure_ascii=False))
