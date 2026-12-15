# -*- coding: utf-8 -*-
"""
cull_hidden.py — 刪掉「鏡頭到不了、永遠看不到」的面（V0.3.13，2026-12-15；CULL_HIDDEN_V0313.md）

【為什麼】使用者：「去壓縮掉看不到的面 例如房子的背面不需要有之類的（所有畫質都要」。
  商店街（street*.glb）的房子背面、被隔壁擋住的側牆、埋進地下／牆裡的面，遊戲裡哪個鏡頭都看不到，卻照樣佔下載量、記憶體、頂點處理。

【方法】
  1. 取樣點（cull_views.json，`views` 指令產生）：遊戲裡鏡頭到得了的地方——劇情第一人稱站位（town.js spots，位置鎖住、可自由轉頭）、
     第三人稱鏡頭（尾聲）、開場動畫鏡頭沿街移動的整段範圍、測試截圖鏡頭；每個站位四周加 VR／AR 頭部可動範圍（水平 ±1.5 m、高 0.9～2.2 m）。
     每個取樣點看全方位（立方體六面，各 90°）→ 不管往哪轉頭都算到。
  2. 可見性（`vis`，Blender MCP 裡跑，用 gpu 模組離屏渲染）：每個三角形一個 ID 顏色（24 bit），從每個取樣點畫立方體六面（深度測試、
     單面材質照遊戲做背面剔除），讀回畫面上出現的 ID ＝看得到。解析度 --res（預設 3072／面 ≈ 0.029°/像素，約遊戲 62° 視角 720p 一個像素的 1/3；1536 試過，見紀錄坑 3）。
     不擋視線也一律保留：alpha（MASK／BLEND）、win／water／potion／*glow（玻璃、水、發光）；會動的零件（step_broken、log_L／R）、
     共用網格（tree_*）不刪也不當遮擋。
  3. 保留規則（`apply`）：看得到的 ∪ 看得到的三角形的 1 圈鄰居（焊接 0.1 mm 共點；補亞像素漏抓）∪ 程式執行期會打射線／量外框的面：
     彩旗掛點射線（town.js makeBunting：x −10～182 每 8 m、±z 方向 7 m）、音樂盒落點射線（158.4, ·, −5.5）、
     街道雜草落點（高／極高：地面材質 pave／curb／cobble／ground／stone_step 在牆腳、路緣帶上的面）、curb 整個（外框決定路緣位置）。
  4. 懸空保護：刪完用 float_fix.analyse 找懸空群（只看含非樹葉／非玻璃發光零件的群，樹葉卡片本來就算懸空）；新出現的懸空群 → 跟它重疊（外框 ±5 mm）、而且有被刪面的原零件整個還原，重複到跟刪之前一樣。
  5. 寫回：只改索引（刪三角形）＋把沒用到的頂點拿掉（每個屬性照原格式 gather，量化格式不變），節點／材質／名稱都不動；
     primitive 刪光就拿掉該 primitive（網格至少留一個）。

【陰影】高／極高：town.js 的太陽沒開 castShadow、street glb 的網格只有 receiveShadow（技能點光源只畫 castShadow 的怪物／人物）→ 街道不投影，
  刪面不會漏光。低／中（動漫 C）：影子烘在頂點色，刪面不改其他面的頂點色。

【用法】（專案根目錄）
  python -X utf8 assets/models/src_scene/cull_hidden.py views                       # 產生 cull_views.json（純 Python）
  （Blender MCP，分段）sys.argv = ['cull_hidden.py', 'vis', 'assets/models/street/street.glb', '--chunk', '0:300']; exec(...)
      → assets/models/src_lod/work/cull_hidden/<檔名>.vis.npz（累加；--reset 重來）
  （Blender MCP）sys.argv = ['cull_hidden.py', 'apply', <in.glb>, <out.glb>]; exec(...)    # 輸出可以等於輸入
  python -X utf8 assets/models/src_scene/cull_hidden.py stats <a.glb> [<b.glb> …]      # 三角形數
  重產街道的順序：產生 → coplanar_fix 到 0 →（寫實）make_street_hd.py uvfix → float_fix → **cull_hidden（vis＋apply）** → 檢查。
"""
import os, sys, json, math, argparse, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'assets', 'models', 'src_lod'))
import scene_realism as SR  # noqa: E402
import coplanar_fix as CF  # noqa: E402

VIEWS_PATH = os.path.join(HERE, 'cull_views.json')
WORK = os.path.join(ROOT, 'assets', 'models', 'src_lod', 'work', 'cull_hidden')
NEAR, FAR = 0.1, 500.0
CT_NP = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NCOMP = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}

# 不擋視線、也一律保留的材質（名稱開頭）；alphaMode 不是 OPAQUE 的也算
SEE_THROUGH = ('win', 'water', 'potion', 'lamp_glow', 'warm_glow', 'glass')
# 會動（劇情特效）的節點：不刪、不當遮擋
MOVING = ('step_broken', 'log_L', 'log_R')
GROUND_RE = ('pave', 'curb', 'cobble', 'ground', 'stone_step')


# ───────────────────────── 1. 取樣點 ─────────────────────────
def box(cx, cz, cy=None, r=1.5, step=0.75, ys=(0.9, 1.4, 1.8, 2.2)):
    """站位四周的頭部可動範圍：水平 ±r（每 step）、高度 ys（cy 給了就以 cy 為中心 ±0.4 再加 ys 的極值）"""
    out = []
    n = int(round(r / step))
    hs = ys if cy is None else sorted({round(cy - 0.4, 2), round(cy, 2), round(cy + 0.4, 2), ys[0], ys[-1]})
    for i in range(-n, n + 1):
        for k in range(-n, n + 1):
            for y in hs:
                out.append([round(cx + i * step, 3), y, round(cz + k * step, 3)])
    return out


def make_views():
    V = {}
    # 劇情第一人稱站位（fx3d/town.js spots；index.html stView 鎖住 x,z、眼高 VR_EYE 1.58，可自由轉頭；VR／AR 頭可以動）
    spots = dict(bakery=(0, 0), plaza=(40, 0.5), shop=(80, -0.6), lane=(113.5, 0.4), window=(160.2, -1.0), corner=(154.5, 3.5),
                 tragedy=(200, -59.4), mirror=(240, -60))
    for k, (x, z) in spots.items():
        V['spot_' + k] = box(x, z)
    # 尾聲第三人稱鏡頭（index.html stEpi）
    V['epi_A'] = box(161.5, 1.5, cy=1.9)
    V['epi_B'] = box(153.2, 4.6, cy=1.8)
    # 開場動畫（fx3d/title.js camTick）：主角從 x 44 走到 7.5，鏡頭在主角後方 4.3（直式 6.4）m、z＝主角 z(1.2±0.5)+1.9±0.5、高 1.75（直式 2.1）；
    #   走進麵包店時鏡頭固定在 (3.6, 1.75, 3.4／4.6)。整段取 x 0～41 每 0.75 m、z 1.4～4.8、高 1.4／1.9／2.4
    t = []
    x = 0.0
    while x <= 41.01:
        for z in (1.4, 2.5, 3.6, 4.8):
            for y in (1.4, 1.9, 2.4):
                t.append([round(x, 3), y, z])
        x += 0.75
    V['title'] = t
    # 測試截圖鏡頭（tests/anime-c-shot.js CAM、PERF_CAMS；tests/cull-shot.js）
    V['test_cam'] = box(-3.2, 1.0, cy=1.6)
    # 第二批（坑 4：兩個取樣高度中間才看得到的 1 像素細條）：遊戲實際用的精確鏡頭高度。key 以 zz_ 開頭 → 排在最後，前面取樣點的編號不變（已算的不用重算）
    #   劇情站位：眼高 1.58（VR_EYE），外加 1.2、2.0；水平同樣 ±1.5 每 0.75
    #   開場動畫：橫式鏡頭 x＝主角 x−4.3（39.7～3.2）、高 1.75；直式 x＝主角 x−6.4（37.6～1.1）、高 2.1；z 2.1～4.1（主角 z 1.2±0.5 ＋1.9 ±0.5 擺動）；每 0.5 m
    #   尾聲第三人稱：精確鏡頭位置 ±0.375
    e = []
    for k, (x, z) in spots.items():
        e += box(x, z, ys=(1.2, 1.58, 2.0))
    for x0, x1, y in ((3.2, 39.7, 1.75), (1.1, 37.6, 2.1)):
        x = x0
        while x <= x1 + 1e-6:
            for z in (2.1, 2.6, 3.1, 3.6, 4.1):
                e.append([round(x, 3), y, z])
            x += 0.5
    e += [[3.6, 1.75, 3.4], [3.6, 1.75, 4.6], [3.6, 2.1, 4.6]]
    for cx, cy, cz in ((161.5, 1.9, 1.5), (153.2, 1.8, 4.6)):
        e += box(cx, cz, ys=(cy,), r=0.375, step=0.375)
    V['zz_exact'] = e
    return V


# ───────────────────────── 2. 場景三角形 ─────────────────────────
class Scene:
    def __init__(s, path):
        s.g = CF.G(path)
        j = s.g.j
        T, own, loc = s.g.tris()
        s.T, s.own, s.loc = T, own, loc
        mats = j.get('materials', [])
        nuse = {}
        for n in j['nodes']:
            if 'mesh' in n:
                nuse[n['mesh']] = nuse.get(n['mesh'], 0) + 1
        npr = len(s.g.prims)
        s.see = np.zeros(npr, bool); s.cand = np.zeros(npr, bool); s.occ = np.zeros(npr, bool); s.single = np.zeros(npr, bool)
        s.flip = np.zeros(npr, bool)
        for k, pr in enumerate(s.g.prims):
            p = j['meshes'][pr['mesh']]['primitives'][pr['pi']]
            mi = p.get('material')
            m = mats[mi] if mi is not None else {}
            nm = m.get('name', '')
            see = m.get('alphaMode', 'OPAQUE') != 'OPAQUE' or nm.startswith(SEE_THROUGH)
            node = pr['name']
            moving = node.startswith(MOVING)
            shared = nuse[pr['mesh']] > 1
            s.see[k] = see
            s.occ[k] = not see and not moving
            s.cand[k] = not see and not moving and not shared
            s.single[k] = not m.get('doubleSided', False)
            s.flip[k] = np.linalg.det(pr['W'][:3, :3]) < 0
        s.mat_of = [pr['mat'] for pr in s.g.prims]


# ───────────────────────── 3. 可見性（Blender gpu） ─────────────────────────
def persp(fov, near, far):
    f = 1.0 / math.tan(fov / 2)
    return np.array([[f, 0, 0, 0], [0, f, 0, 0], [0, 0, (far + near) / (near - far), 2 * far * near / (near - far)], [0, 0, -1, 0]], float)


def look_dirs():
    """立方體六面：(前方, 上方)"""
    return [((1, 0, 0), (0, 1, 0)), ((-1, 0, 0), (0, 1, 0)), ((0, 0, 1), (0, 1, 0)), ((0, 0, -1), (0, 1, 0)),
            ((0, 1, 0), (0, 0, 1)), ((0, -1, 0), (0, 0, 1))]


def view_mat(eye, fwd, up):
    f = np.array(fwd, float); u = np.array(up, float); r = np.cross(f, u); u = np.cross(r, f)
    M = np.eye(4); M[0, :3] = r; M[1, :3] = u; M[2, :3] = -f
    M[:3, 3] = -M[:3, :3] @ np.array(eye, float)
    return M


def build_batches(S):
    import gpu
    from gpu_extras.batch import batch_for_shader
    sh = gpu.shader.from_builtin('FLAT_COLOR')
    occ_t = S.occ[S.own]
    ids = np.nonzero(occ_t)[0]
    out = []
    for single in (False, True):
        sel = ids[S.single[S.own[ids]] == single]
        if not len(sel):
            continue
        T = S.T[sel].copy()
        fl = S.flip[S.own[sel]]
        T[fl] = T[fl][:, ::-1]            # 負縮放節點：繞序反過來（遊戲裡 three.js 一樣會反）
        idv = (sel + 1).astype(np.int64)
        C = np.stack([(idv & 255) / 255.0, ((idv >> 8) & 255) / 255.0, ((idv >> 16) & 255) / 255.0, np.ones(len(idv))], 1).astype(np.float32)
        C = np.repeat(C, 3, axis=0)
        P = T.reshape(-1, 3).astype(np.float32)
        out.append((single, batch_for_shader(sh, 'TRIS', {'pos': P, 'color': C})))
    return sh, out


def vis(path, chunk=None, res=3072, reset=False, log=print, tag=''):
    import gpu
    from mathutils import Matrix
    os.makedirs(WORK, exist_ok=True)
    name = os.path.splitext(os.path.basename(path))[0]
    vpath = os.path.join(WORK, name + tag + '.vis.npz')
    V = json.load(open(VIEWS_PATH, encoding='utf-8'))
    pts = [p for k in sorted(V['views']) for p in V['views'][k]]
    t0 = time.time()
    # 場景、批次留在 driver_namespace（同一個 Blender 分段呼叫時不重建）
    import bpy
    ns = bpy.app.driver_namespace
    key = ('cull_hidden', os.path.abspath(path), os.path.getmtime(path))
    if ns.get('cull_key') != key:
        S = Scene(path)
        sh, batches = build_batches(S)
        ns['cull_key'] = key; ns['cull_S'] = S; ns['cull_b'] = (sh, batches)
    S = ns['cull_S']; sh, batches = ns['cull_b']
    m = len(S.T)
    if os.path.exists(vpath) and not reset:
        d = np.load(vpath)
        seen = d['seen'] if len(d['seen']) == m + 1 else np.zeros(m + 1, bool)
        done = set(d['done'].tolist()) if len(d['seen']) == m + 1 else set()
    else:
        seen = np.zeros(m + 1, bool); done = set()
    a, b = (0, len(pts)) if not chunk else chunk
    b = min(b, len(pts))
    P = persp(math.pi / 2, NEAR, FAR)
    off = gpu.types.GPUOffScreen(res, res, format='RGBA8')
    buf = gpu.types.Buffer('UBYTE', res * res * 4)
    nd = 0
    try:
        with off.bind():
            fb = gpu.state.active_framebuffer_get()
            gpu.state.depth_test_set('LESS_EQUAL'); gpu.state.depth_mask_set(True)
            gpu.state.blend_set('NONE')
            with gpu.matrix.push_pop():
                gpu.matrix.load_projection_matrix(Matrix(P.tolist()))
                for vi in range(a, b):
                    if vi in done:
                        continue
                    eye = pts[vi]
                    for fwd, up in look_dirs():
                        fb.clear(color=(0, 0, 0, 0), depth=1.0)
                        gpu.matrix.load_matrix(Matrix(view_mat(eye, fwd, up).tolist()))
                        for single, bt in batches:
                            gpu.state.face_culling_set('BACK' if single else 'NONE')
                            bt.draw(sh)
                        fb.read_color(0, 0, res, res, 4, 0, 'UBYTE', data=buf)
                        idv = np.asarray(buf).view('<u4') & 0xFFFFFF      # RGBA8 小端：R＝低 8 位
                        seen[idv] = True
                    done.add(vi); nd += 1
            gpu.state.face_culling_set('NONE'); gpu.state.depth_test_set('NONE'); gpu.state.depth_mask_set(False)
    finally:
        off.free()
    np.savez_compressed(vpath, seen=seen, done=np.array(sorted(done), np.int64))
    log('%s：取樣點 %d～%d（這次 %d 個）完成 %d/%d，看得到 %d/%d 三角形（遮擋用 %d），%.1f 秒'
        % (name, a, b, nd, len(done), len(pts), int(seen[1:].sum()), m, int(S.occ[S.own].sum()), time.time() - t0))
    return len(done), len(pts)


# ───────────────────────── 4. 保留規則＋寫回 ─────────────────────────
def seg_hits(T, O, D, far):
    """線段 O→O+D*far 打到的所有三角形（Möller–Trumbore；雙面）"""
    e1 = T[:, 1] - T[:, 0]; e2 = T[:, 2] - T[:, 0]
    h = np.cross(D, e2); a = np.einsum('ij,ij->i', e1, h)
    ok = np.abs(a) > 1e-12
    f = np.where(ok, 1.0 / np.where(ok, a, 1), 0)
    sv = O - T[:, 0]
    u = f * np.einsum('ij,ij->i', sv, h)
    q = np.cross(sv, e1)
    v = f * (q @ D)
    t = f * np.einsum('ij,ij->i', e2, q)
    return np.nonzero(ok & (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (t >= -1e-4) & (t <= far + 1e-4))[0]


def protected(S, realistic, log=print):
    T = S.T
    keep = np.zeros(len(T), bool)
    lo = T.min(1); hi = T.max(1)
    # 彩旗（town.js makeBunting）：每條線段只看外框重疊的三角形
    n0 = 0
    xs = list(range(-10, 183, 8))
    for jx, x0 in enumerate(xs):
        y0 = 5.2 + (jx % 2) * 0.3; xb = x0 + (0.5 if jx % 2 else 0)
        for dx in (0, 0.4, -0.4, 0.8, -0.8, 1.2, -1.2, 1.6, -1.6):
            x = xb + dx
            for dr in (-1, 1):
                z0, z1 = sorted((0.45, 0.45 + 7 * dr))
                c = np.nonzero((lo[:, 0] <= x + 1e-3) & (hi[:, 0] >= x - 1e-3) & (lo[:, 1] <= y0 + 1e-3) & (hi[:, 1] >= y0 - 1e-3) & (hi[:, 2] >= z0) & (lo[:, 2] <= z1))[0]
                if len(c):
                    hit = c[seg_hits(T[c], np.array([x, y0, 0.45]), np.array([0, 0, dr], float), 7)]
                    keep[hit] = True; n0 += len(hit)
    # 音樂盒落點（town.js afterGlb 4）
    c = np.nonzero((lo[:, 0] <= 158.401) & (hi[:, 0] >= 158.399) & (lo[:, 2] <= -5.499) & (hi[:, 2] >= -5.501))[0]
    if len(c):
        hit = c[seg_hits(T[c], np.array([158.4, 1.0, -5.5]), np.array([0, -1.0, 0]), 2)]
        keep[hit] = True; n0 += len(hit)
    n1 = 0
    if realistic:
        gm = np.array([any(SR.base_mat(m).startswith(g) or m.startswith(g) for g in GROUND_RE) for m in S.mat_of])
        curb = np.array([m.startswith('curb') for m in S.mat_of])
        keep |= curb[S.own]
        cz = []
        for k in np.nonzero(curb)[0]:
            tt = T[S.own == k]
            if len(tt):
                z = tt[:, :, 2]
                if z.max() - z.min() < 1.5:
                    cz.append((z.min() + z.max()) / 2)
        cN = [z for z in cz if z < 0.5]; cS = [z for z in cz if z > 0.5]
        cN = np.mean(cN) if cN else -3.3; cS = np.mean(cS) if cS else 4.2
        bands = [(-4.44, -4.2), (5.14, 5.34), (cN - 0.18, cN + 0.18), (cS - 0.18, cS + 0.18)]
        g_t = gm[S.own] & (hi[:, 0] >= -14.1) & (lo[:, 0] <= 186.1) & (lo[:, 1] <= 0.6)
        for z0, z1 in bands:
            m_ = g_t & (hi[:, 2] >= z0 - 0.08) & (lo[:, 2] <= z1 + 0.08)
            n1 += int((m_ & ~keep).sum()); keep |= m_
    log('  保護（執行期射線／外框）：彩旗＋音樂盒 %d 個三角形、雜草帶＋路緣 %d 個' % (n0, n1))
    return keep


def neighbours(S, mask, pts, px=(math.pi / 2) / 1536, k=3.0):
    """mask 的 1 圈鄰居（同節點、焊接 0.1 mm 共點）裡「可能被像素漏抓」的：從最近的取樣點看，三角形最窄的高（或最長邊）
    張角 < k 個像素 → 立方體圖上可能只有零星像素或完全沒落在像素中心。大三角形（方塊背面等）不補。"""
    from scipy.spatial import cKDTree
    part, vkey = CF.components(S.g, S.own, S.loc)
    vm = np.zeros(vkey.max() + 1, bool)
    vm[vkey[mask].ravel()] = True
    adj = vm[vkey].any(1)
    T = S.T
    e = np.linalg.norm(T - np.roll(T, -1, 1), axis=2)
    L = e.max(1)
    area = 0.5 * np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
    h = 2 * area / np.maximum(L, 1e-12)
    d, _ = cKDTree(np.asarray(pts, float)).query(T.mean(1))
    d = np.maximum(d - L / 2, NEAR)
    risk = (h / d < k * px) | (L / d < k * px)
    return adj & risk


def write(S, keep_t, out, log=print):
    """keep_t：每個「(節點, primitive) 實例」三角形是否保留 → 依 (mesh, primitive) 合併（共用網格不會進來）→ 改索引、壓頂點"""
    import copy
    g = S.g; j = copy.deepcopy(g.j); b = bytes(g.b)
    bvdata = []
    for bv in j['bufferViews']:
        o = bv.get('byteOffset', 0); bvdata.append(b[o:o + bv['byteLength']])
    meshkeep = {}
    for k, pr in enumerate(g.prims):
        sel = keep_t[S.own == k]
        key = (pr['mesh'], pr['pi'])
        meshkeep[key] = sel if key not in meshkeep else (meshkeep[key] | sel)
    def new_bv(data, target, stride=None):
        bv = {'buffer': 0, 'byteOffset': 0, 'byteLength': len(data), 'target': target}
        if stride:
            bv['byteStride'] = stride
        j['bufferViews'].append(bv); bvdata.append(data)
        return len(j['bufferViews']) - 1
    def gather(ai, idx):
        a = j['accessors'][ai]; bv = j['bufferViews'][a['bufferView']]
        dt = np.dtype(CT_NP[a['componentType']]); nc = NCOMP[a['type']]; es = dt.itemsize * nc
        stride = bv.get('byteStride') or es
        raw = np.frombuffer(bvdata[a['bufferView']], np.uint8)
        off = a.get('byteOffset', 0)
        rows = np.lib.stride_tricks.as_strided(raw[off:], shape=(a['count'], es), strides=(stride, 1))
        rows = np.ascontiguousarray(rows[idx])
        st = (es + 3) // 4 * 4
        if st != es:
            pad = np.zeros((len(idx), st), np.uint8); pad[:, :es] = rows; rows = pad
        na = {k: v for k, v in a.items() if k not in ('bufferView', 'byteOffset', 'count', 'min', 'max', 'sparse')}
        na['bufferView'] = new_bv(rows.tobytes(), 34962, st if st != es else None)
        na['count'] = int(len(idx))
        if 'min' in a or 'max' in a:
            vals = np.ascontiguousarray(rows[:, :es]).view(dt).reshape(-1, nc)
            cast = (lambda x: float(x)) if a['componentType'] == 5126 else (lambda x: int(x))
            na['min'] = [cast(x) for x in vals.min(0)]; na['max'] = [cast(x) for x in vals.max(0)]
        j['accessors'].append(na)
        return len(j['accessors']) - 1
    # 共用同一組屬性 accessor 的 primitive 一起壓（聯集）
    groups = {}
    for (mi, pi), kp in meshkeep.items():
        p = j['meshes'][mi]['primitives'][pi]
        groups.setdefault(tuple(sorted(p['attributes'].items())), []).append((mi, pi))
    removed = 0; drop = set()
    for attrs, lst in groups.items():
        if all(meshkeep[x].all() for x in lst):
            continue
        Is = {}
        for (mi, pi) in lst:
            p = j['meshes'][mi]['primitives'][pi]
            I = SR.acc(j, g.b, p['indices']).astype(np.int64).reshape(-1, 3)
            Is[(mi, pi)] = I[meshkeep[(mi, pi)]]
            removed += int((~meshkeep[(mi, pi)]).sum())
        used = np.unique(np.concatenate([I.ravel() for I in Is.values()])) if any(len(I) for I in Is.values()) else np.zeros(0, np.int64)
        remap = np.full(max(int(used.max()) + 1, 1) if len(used) else 1, -1, np.int64); remap[used] = np.arange(len(used))
        newattr = {k: gather(v, used) for k, v in attrs} if len(used) else None
        for (mi, pi) in lst:
            p = j['meshes'][mi]['primitives'][pi]
            I = Is[(mi, pi)]
            if not len(I):
                drop.add((mi, pi)); continue
            p['attributes'] = dict(newattr)
            I2 = remap[I].ravel()
            if len(used) < 65536:
                data = I2.astype(np.uint16).tobytes(); ct = 5123
            else:
                data = I2.astype(np.uint32).tobytes(); ct = 5125
            data += b'\0' * ((4 - len(data) % 4) % 4)
            j['accessors'].append({'bufferView': new_bv(data, 34963), 'componentType': ct, 'count': int(len(I2)), 'type': 'SCALAR'})
            p['indices'] = len(j['accessors']) - 1
    for mi, m in enumerate(j['meshes']):
        ps = [p for pi, p in enumerate(m['primitives']) if (mi, pi) not in drop]
        if not ps:   # 網格全刪：留第一個 primitive 的一個退化三角形（結構不變）
            p = m['primitives'][0]
            j['accessors'].append({'bufferView': new_bv(np.zeros(2, np.uint16).tobytes(), 34963), 'componentType': 5123, 'count': 3, 'type': 'SCALAR'})
            p['indices'] = len(j['accessors']) - 1; ps = [p]
        m['primitives'] = ps
    import make_lods as ML
    j2, data = ML.compact(j, bvdata)
    ML.glb_write(out, j2, data)
    log('  寫出 %s：刪 %d 個三角形，拿掉 %d 個空 primitive，%.2f MB' % (os.path.basename(out), removed, len(drop), os.path.getsize(out) / 1e6))


def float_groups(path):
    import float_fix as FF
    eps, wl, gy = FF.rules_for(FF.model_of(path))
    g = CF.G(path)
    T, own, loc, parts, seen, groups, intended = FF.analyse(g, eps, wl, gy)
    mats = g.j.get('materials', [])
    def leafy(k):   # 樹葉卡片（alpha）、玻璃、發光：高／極高的樹葉卡片本來就算「懸空」（float_fix 報告排除），不管
        p = g.j['meshes'][g.prims[k]['mesh']]['primitives'][g.prims[k]['pi']]
        m = mats[p['material']] if p.get('material') is not None else {}
        return m.get('alphaMode', 'OPAQUE') != 'OPAQUE' or m.get('name', '').startswith(SEE_THROUGH)
    out = []
    for grp in groups:
        if all(leafy(own[parts[i]['sel'][0]]) for i in grp):
            continue
        tr = np.concatenate([parts[i]['tris'] for i in grp])
        out.append((tr.reshape(-1, 3).min(0), tr.reshape(-1, 3).max(0), len(tr), sorted({parts[i]['name'] for i in grp})))
    return out


def pt_tri_dist(P, A, B, C):
    """點到三角形的最短距離（逐列：P[i] 對 (A,B,C)[i]）"""
    n = np.cross(B - A, C - A); nn = np.linalg.norm(n, axis=1, keepdims=True); n = n / np.maximum(nn, 1e-15)
    d = np.einsum('ij,ij->i', P - A, n); Q = P - d[:, None] * n
    def inside(X, Y):
        return np.einsum('ij,ij->i', np.cross(Y - X, Q - X), n) >= -1e-12
    ins = inside(A, B) & inside(B, C) & inside(C, A)
    def seg(X, Y):
        e = Y - X; t = np.clip(np.einsum('ij,ij->i', P - X, e) / np.maximum(np.einsum('ij,ij->i', e, e), 1e-15), 0, 1)
        return np.linalg.norm(P - (X + t[:, None] * e), axis=1)
    de = np.minimum(np.minimum(seg(A, B), seg(B, C)), seg(C, A))
    return np.where(ins, np.abs(d), de)


def tri_samples(T):
    c = T.mean(1); R = np.roll(T, -1, 1)
    return np.concatenate([T.reshape(-1, 3), c] + [(T + (R - T) * f).reshape(-1, 3) for f in (0.25, 0.5, 0.75)])


def near_tris(G, Cs, eps):
    """Cs 裡跟三角形組 G 距離 ≤ eps 的（雙向取樣：G 的取樣點對 Cs、Cs 的取樣點對 G）"""
    from scipy.spatial import cKDTree
    hit = np.zeros(len(Cs), bool)
    if not len(Cs) or not len(G):
        return hit
    for X, Y, flip in ((G, Cs, False), (Cs, G, True)):
        sp = tri_samples(X); own = np.tile(np.arange(len(X)), 1)
        own = np.concatenate([np.repeat(np.arange(len(X)), 3), np.arange(len(X))] + [np.repeat(np.arange(len(X)), 3)] * 3)
        tree = cKDTree(sp)
        c = Y.mean(1); r = np.linalg.norm(Y - c[:, None], axis=2).max(1)
        nb = tree.query_ball_point(c, r + eps)
        cnt = np.array([len(x) for x in nb])
        if not cnt.sum():
            continue
        yi = np.repeat(np.arange(len(Y)), cnt); pi = np.concatenate([np.asarray(x, np.int64) for x in nb if len(x)])
        dd = pt_tri_dist(sp[pi], Y[yi, 0], Y[yi, 1], Y[yi, 2])
        ok = dd <= eps
        if flip:
            hit[own[pi[ok]]] = True
        else:
            hit[yi[ok]] = True
    return hit


def apply(path, out, dilate=True, floatfix=True, log=print, tag='', res=3072):
    t0 = time.time()
    name = os.path.splitext(os.path.basename(path))[0]
    vpath = os.path.join(WORK, name + tag + '.vis.npz')
    d = np.load(vpath)
    V = json.load(open(VIEWS_PATH, encoding='utf-8'))
    npts = sum(len(v) for v in V['views'].values())
    if len(d['done']) < npts:
        raise SystemExit('%s 取樣點只算了 %d/%d，先跑完 vis' % (name, len(d['done']), npts))
    S = Scene(path)
    seen = d['seen'][1:]
    if len(seen) != len(S.T):
        raise SystemExit('vis 檔的三角形數 %d 跟 glb %d 不合（glb 改過？重跑 vis --reset）' % (len(seen), len(S.T)))
    cand_t = S.cand[S.own]
    realistic = '_ac_' not in name
    keep = ~cand_t | seen
    nvis = int((cand_t & seen).sum())
    if dilate:
        pts = [p for k in sorted(V['views']) for p in V['views'][k]]
        nb = neighbours(S, seen & S.occ[S.own], pts, px=(math.pi / 2) / res) & cand_t & ~keep
        keep |= nb
    else:
        nb = np.zeros(len(keep), bool)
    keep |= protected(S, realistic, log)
    log('  %s：三角形 %d，候選 %d，看得到 %d，鄰居補 %d，保留 %d（刪 %d＝%.1f%%）'
        % (name, len(keep), int(cand_t.sum()), nvis, int(nb.sum()), int(keep.sum()), int((~keep).sum()), 100 * (~keep).mean()))
    if floatfix:
        base = float_groups(path)
        log('  刪之前懸空群 %d' % len(base))
        part, _ = CF.components(S.g, S.own, S.loc)
        lo_t = S.T.min(1); hi_t = S.T.max(1)
        for rnd in range(8):
            write(S, keep, out, log=lambda *a: None)
            fg = float_groups(out)
            bkey = {(tuple(np.round(a, 3)), tuple(np.round(b, 3))) for a, b, _, _ in base}
            new = [x for x in fg if (tuple(np.round(x[0], 3)), tuple(np.round(x[1], 3))) not in bkey]
            log('  第 %d 輪懸空檢查：%d 群（刪之前 %d），新出現 %d' % (rnd + 1, len(fg), len(base), len(new)))
            if not new:
                break
            add = np.zeros(len(keep), bool)
            for gi, (lo, hi, n, names) in enumerate(new):
                ov = np.all(hi_t >= lo - 0.006, 1) & np.all(lo_t <= hi + 0.006, 1) & ~keep
                loc_ok = False
                if rnd < 3:   # 先局部還原：跟懸空群距離 ≤ 6 mm 的被刪三角形（通常是物件底下被蓋住的地面／牆面＝原本的接觸面）
                    gsel = np.all(hi_t >= lo - 1e-4, 1) & np.all(lo_t <= hi + 1e-4, 1) & keep
                    ci = np.nonzero(ov)[0]
                    hit = ci[near_tris(S.T[gsel], S.T[ci], 0.006)]
                    add[hit] = True; loc_ok = len(hit) > 0
                if not loc_ok:   # 局部找不到／還不行：外框碰到的、有被刪面的零件整個還原（外框 6 mm 內沒有就放寬到 10 cm）
                    if not ov.any():
                        ov = np.all(hi_t >= lo - 0.1, 1) & np.all(lo_t <= hi + 0.1, 1) & ~keep
                    add |= np.isin(part, np.unique(part[ov]))
                    log('    %s 外框 %s～%s：整個零件還原 %d 個' % (names[:3], np.round(lo, 2).tolist(), np.round(hi, 2).tolist(), len(np.unique(part[ov]))))
            log('    還原 %d 個三角形' % int((add & ~keep).sum()))
            if not (add & ~keep).any():
                log('    !! 找不到可還原的零件'); break
            keep |= add
    write(S, keep, out, log)
    log('  共 %.1f 秒' % (time.time() - t0))
    return keep


def stats(paths):
    for p in paths:
        j, b = SR.load_glb(p)
        n = 0
        for nd in j['nodes']:
            if 'mesh' in nd:
                for pr in j['meshes'][nd['mesh']]['primitives']:
                    n += j['accessors'][pr['indices']]['count'] // 3 if 'indices' in pr else j['accessors'][pr['attributes']['POSITION']]['count'] // 3
        print('%s：三角形（節點展開）%d，%.2f MB' % (os.path.basename(p), n, os.path.getsize(p) / 1e6))


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest='cmd', required=True)
    sp.add_parser('views')
    v = sp.add_parser('vis'); v.add_argument('src'); v.add_argument('--chunk'); v.add_argument('--res', type=int, default=3072); v.add_argument('--tag', default=''); v.add_argument('--reset', action='store_true')
    a_ = sp.add_parser('apply'); a_.add_argument('src'); a_.add_argument('dst'); a_.add_argument('--no-dilate', action='store_true'); a_.add_argument('--no-float', action='store_true'); a_.add_argument('--tag', default=''); a_.add_argument('--res', type=int, default=3072)
    s = sp.add_parser('stats'); s.add_argument('src', nargs='+')
    a = ap.parse_args(sys.argv[1:])
    if a.cmd == 'views':
        V = make_views()
        json.dump({'note': 'cull_hidden.py views 產生：遊戲裡鏡頭到得了的取樣點（three.js 座標 x, y, z；每點看全方位立方體六面）',
                   'count': sum(len(x) for x in V.values()), 'views': V}, open(VIEWS_PATH, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
        print('取樣點', {k: len(x) for k, x in V.items()}, '共', sum(len(x) for x in V.values()))
    elif a.cmd == 'vis':
        ch = tuple(int(x) for x in a.chunk.split(':')) if a.chunk else None
        vis(a.src, ch, a.res, a.reset, tag=a.tag)
    elif a.cmd == 'apply':
        apply(a.src, a.dst, not a.no_dilate, not a.no_float, tag=a.tag, res=a.res)
    else:
        stats(a.src)


if __name__ == '__main__':
    main()
