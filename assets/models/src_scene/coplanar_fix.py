# -*- coding: utf-8 -*-
"""
coplanar_fix.py — 共面（兩個面疊在同一個座標、同一個平面）檢查＋自動修正；重複 primitive 去重（V0.3.12 稽核建，2026-12-14）

【為什麼】
  使用者規則（2026-12-14 再次強調）：「兩個面只能互相插入或者相交 覆蓋 不能在同一個座標位置疊起來」。
  → 任何兩個三角形（不同零件，或同一零件裡的重複面、背對背零厚度面）法線平行、平面距離 < 1 mm、互相蓋到，一律算錯（沒有白名單）。
  只用 polygonOffset 之類的渲染技巧不算修好；要真的把面推開（看得出的偏移）、插進去或改成相交。
  檢查演算法跟 scene_realism.py 的 R20（r20_coplanar）一樣；這支多了「三角形層級」的修正。

【用法】（專案根目錄；純 numpy／scipy，不用 Blender；輸入輸出都是 glb，輸出可以等於輸入＝就地修）
  python -X utf8 assets/models/src_scene/coplanar_fix.py check <a.glb> [<b.glb> …]          # 只報告：共面三角形對數、零件對數
  python -X utf8 assets/models/src_scene/coplanar_fix.py fix <in.glb> <out.glb> [--off 0.002] [--rounds 4]
  python -X utf8 assets/models/src_scene/coplanar_fix.py dedupe <in.glb> <out.glb>          # 只做「重複 primitive 去重」
  fix 會先 dedupe 再修共面。

【修法】（每一輪：找共面 → 決定誰動 → 改 POSITION → 再找，最多 --rounds 輪）
  1. 重複 primitive（同一個網格裡、同材質、POSITION／索引資料完全一樣）：make_lods.py splice 的舊 bug（依材質名稱對應，
     同材質的多個 primitive 全部塞進同一份減面／細分結果 → 幾何重複 N 次、整片共面閃爍）。
     修法：第一個保留，其他的索引換成 1 個退化三角形（0,0,0）——primitive 數、材質、節點結構都不變（遊戲用名稱找節點不受影響），
     再用 make_lods.compact 拿掉沒人用的資料。make_lods.py 也已經修好（同材質只給第一個 primitive）。
  2. 不同零件（焊接後的連通塊）共面：面積小的那塊「整塊剛體平移」，方向＝它自己共面三角形的法線（面積加權平均），距離 --off。
     同向（兩個面朝同一邊，疊在一起）→ 小的往外浮出 off（＝有明確偏移的覆蓋）；
     反向（背對背貼著）→ 小的沿自己法線移動＝插進對方 off（＝互相插入）。兩種都是「沿自己的法線移動」，一條規則。
  3. 同一零件裡的共面：
     a. 三個頂點完全共用的重複面（同向）→ 後面那個改成退化三角形（刪面）；
     b. 其他（摺進來的零厚度片、細分後疊在一起的面）→ 只動「動的那個三角形」自己的頂點（不共用給對方的），沿自己法線推 off。
     頂點用「同節點、位置焊接 0.1 mm」分組一起動（UV 縫兩側的分身頂點一起動，不會裂開）。
  4. 寫回：POSITION 原本的格式（float32，或 KHR_mesh_quantization 的 int16／int8 normalized）照舊，min／max 重算。
     蒙皮網格：改的是綁定姿勢的位置，權重不動。

【門檻】plane_tol 1 mm、法線夾角 2°、三角形面積 > 1 cm²×0.01（=1e-6 m²，跟 R20 一樣看 scene_realism_rules.json）。
  off 預設 2 mm（人物、怪物：相機近、尺寸小）；場景用 3 mm（50 m 外深度精度約 1.5 mm，見 docs/experiments/MODEL_AUDIT_V0312.md）。

【已知限制】
  - 背對背、三個頂點也完全共用的兩個面（同一組頂點、反向繞序）：沒辦法只動一邊 → 材質是雙面的就刪掉後面那個，不是雙面的報告不修。
  - 共用網格（多個節點用同一個 mesh）：在第一個節點座標系算位移，其他節點也套同一個區域位移。
"""
import os, sys, json, math, argparse, hashlib
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
import scene_realism as SR  # noqa: E402

CT_NP = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NORM = {5122: 32767.0, 5120: 127.0, 5123: 65535.0, 5121: 255.0}
WELD = 1e-4
BIG_PART = 0.25      # 外框對角線超過這個（公尺）的零件不整塊平移，只推局部頂點


class G:
    """一個 glb：可讀寫的 POSITION／索引"""
    def __init__(s, path):
        s.j, s.b = SR.load_glb(path)
        s.path = path
        s.world = {}
        def walk(ni, M):
            n = s.j['nodes'][ni]; W = M @ SR.node_local(n); s.world[ni] = W
            for c in n.get('children', []):
                walk(c, W)
        for sc in s.j['scenes']:
            for ni in sc['nodes']:
                walk(ni, np.eye(4))
        # 每個 (節點, primitive)：世界頂點、三角形；POSITION accessor 只讀一次（共用就共用）
        s.pos = {}      # accessor → local float64 (n,3)
        s.prims = []    # dict(node, mesh, pi, pacc, iacc, I, W, mat)
        for ni, W in s.world.items():
            n = s.j['nodes'][ni]
            if 'mesh' not in n:
                continue
            for pi, p in enumerate(s.j['meshes'][n['mesh']]['primitives']):
                if p.get('mode', 4) != 4:
                    continue
                pa = p['attributes']['POSITION']
                if pa not in s.pos:
                    s.pos[pa] = SR.acc(s.j, s.b, pa)
                I = SR.acc(s.j, s.b, p['indices']).astype(np.int64).reshape(-1, 3) if 'indices' in p else np.arange(len(s.pos[pa])).reshape(-1, 3)
                mi = p.get('material')
                s.prims.append(dict(node=ni, name=n.get('name', str(ni)), mesh=n['mesh'], pi=pi, pacc=pa, iacc=p.get('indices'), I=I, W=W,
                                    mat=s.j['materials'][mi].get('name', str(mi)) if mi is not None else '-',
                                    dbl=bool(s.j['materials'][mi].get('doubleSided')) if mi is not None else False))
        s.dirty_pos, s.dirty_idx = set(), {}

    def headroom(s, f=0.95):
        """量化（normalized int）的網格：數值縮到 95%、節點 scale 放大回來（零件寬 30 cm 的網格，推 3 mm＝0.01，要留 5% 才夠推 4 倍） → 外框邊上的零件也能往外推幾毫米，不會被夾住。
        只動「只掛一個網格、沒有子節點」的節點（KHR_mesh_quantization 的反量化節點 *_q 都是這樣）。回傳處理了幾個節點。"""
        n = 0
        for ni, nd in enumerate(s.j['nodes']):
            if 'mesh' not in nd or nd.get('children') or 'matrix' in nd:
                continue
            prs = [pr for pr in s.prims if pr['node'] == ni]
            if not prs or not all(s.j['accessors'][pr['pacc']].get('normalized') for pr in prs):
                continue
            if sum(1 for x in s.j['nodes'] if x.get('mesh') == nd['mesh']) > 1:
                continue
            if max(float(np.abs(s.pos[pr["pacc"]]).max()) for pr in prs) < 0.955:
                continue          # 已經有留邊（上一次跑過）→ 不再縮
            for pa in {pr['pacc'] for pr in prs}:
                s.pos[pa] = s.pos[pa] * f; s.dirty_pos.add(pa)
            nd['scale'] = [v / f for v in nd.get('scale', [1, 1, 1])]
            S_ = np.diag([1 / f, 1 / f, 1 / f, 1])
            for pr in prs:
                pr['W'] = pr['W'] @ S_
            n += 1
        return n

    def tris(s):
        """全部三角形：T (m,3,3) 世界、owner prim 索引、局部頂點索引"""
        T, own, loc = [], [], []
        for k, pr in enumerate(s.prims):
            P = s.pos[pr['pacc']] @ pr['W'][:3, :3].T + pr['W'][:3, 3]
            T.append(P[pr['I']]); own.append(np.full(len(pr['I']), k)); loc.append(pr['I'])
        return np.concatenate(T), np.concatenate(own), np.concatenate(loc)

    def save(s, out):
        for pa in s.dirty_pos:
            a = s.j['accessors'][pa]; bv = s.j['bufferViews'][a['bufferView']]
            dt = np.dtype(CT_NP[a['componentType']]); nc = 3
            v = s.pos[pa]
            if a.get('normalized'):
                q = np.round(v * NORM[a['componentType']])
                info = np.iinfo(dt); q = np.clip(q, info.min, info.max).astype(dt)
                vals = q
            elif a['componentType'] != 5126:
                info = np.iinfo(dt); vals = np.clip(np.round(v), info.min, info.max).astype(dt)
            else:
                vals = v.astype(np.float32)
            off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
            stride = bv.get('byteStride') or dt.itemsize * nc
            raw = vals.tobytes()
            es = dt.itemsize * nc
            for i in range(a['count']):
                s.b[off + i * stride: off + i * stride + es] = raw[i * es:(i + 1) * es]
            back = SR.acc(s.j, s.b, pa)
            a['min'] = [float(x) for x in (back.min(0) * (NORM[a['componentType']] if a.get('normalized') else 1))]
            a['max'] = [float(x) for x in (back.max(0) * (NORM[a['componentType']] if a.get('normalized') else 1))]
            if a.get('normalized') or a['componentType'] != 5126:
                a['min'] = [int(round(x)) for x in a['min']]; a['max'] = [int(round(x)) for x in a['max']]
        for ia, I in s.dirty_idx.items():
            a = s.j['accessors'][ia]; bv = s.j['bufferViews'][a['bufferView']]
            dt = np.dtype(CT_NP[a['componentType']])
            off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
            raw = I.reshape(-1).astype(dt).tobytes()
            s.b[off: off + len(raw)] = raw
        SR.save_glb(out, s.j, s.b)


# ───────────────────────── 1. 重複 primitive 去重 ─────────────────────────
def dedupe(path, out):
    """回傳 (去掉幾個 primitive, 少掉幾個三角形)"""
    sys.path.insert(0, os.path.join(ROOT, 'assets', 'models', 'src_lod'))
    import make_lods as ML
    j, b = ML.glb_read(path)
    bvdata = [bytes(b[bv.get('byteOffset', 0): bv.get('byteOffset', 0) + bv['byteLength']]) for bv in j['bufferViews']]

    def h(ai):
        return hashlib.md5(ML.acc_bytes(j, b, ai)).hexdigest() + ':%d' % j['accessors'][ai]['count']
    n = tri = 0
    for m in j['meshes']:
        seen = {}
        for p in m['primitives']:
            if 'indices' not in p:
                continue
            k = (p.get('material'), h(p['attributes']['POSITION']), h(p['indices']))
            if k in seen:
                tri += j['accessors'][p['indices']]['count'] // 3
                # 退化三角形：沿用同一組頂點屬性，索引 [0,0,0]
                data = np.zeros(3, np.uint16).tobytes() + b'\0\0'
                bvdata.append(data); j['bufferViews'].append({'buffer': 0, 'byteLength': 6, 'target': 34963})
                j['accessors'].append({'bufferView': len(j['bufferViews']) - 1, 'componentType': 5123, 'count': 3, 'type': 'SCALAR', 'min': [0], 'max': [0]})
                p['indices'] = len(j['accessors']) - 1
                n += 1
            else:
                seen[k] = 1
    if n:
        j, data = ML.compact(j, bvdata)
        ML.glb_write(out, j, data)
    elif out != path:
        import shutil; shutil.copyfile(path, out)
    return n, tri


# ───────────────────────── 2. 共面偵測（三角形層級） ─────────────────────────
def detect(T, th):
    from scipy.spatial import cKDTree
    n_, ar = SR.tri_normals(T)
    tol = th['plane_tol_m']; cmin = math.cos(math.radians(th.get('max_angle_deg', 2.0)))
    ok = np.nonzero(ar > th['min_overlap_m2'])[0]
    if len(ok) < 2:
        return np.zeros((0, 2), np.int64), np.zeros(0), n_, ar
    cen = T.mean(1)
    rad = np.linalg.norm(T - cen[:, None, :], axis=2).max(1)
    tree = cKDTree(cen[ok])
    outI, outJ, outD = [], [], []
    for s0 in range(0, len(ok), 4000):
        idx = ok[s0:s0 + 4000]
        nb = tree.query_ball_point(cen[idx], rad[idx] + 1e-6, return_sorted=False)
        cnt = [len(x) for x in nb]
        if not sum(cnt):
            continue
        I = np.repeat(idx, cnt); J = ok[np.concatenate([np.asarray(x, dtype=np.int64) for x in nb if len(x)])]
        m = I != J; I, J = I[m], J[m]
        dn = np.einsum('ij,ij->i', n_[I], n_[J]); m = np.abs(dn) > cmin; I, J, dn = I[m], J[m], dn[m]
        dv = np.abs(np.einsum('ikj,ij->ik', T[J] - T[I][:, :1, :], n_[I])).max(1); m = dv < tol; I, J, dn = I[m], J[m], dn[m]
        if not len(I):
            continue
        p = cen[J]; inn = np.ones(len(I), bool)
        for e in range(3):
            A_, B_ = T[I, e], T[I, (e + 1) % 3]; ed = B_ - A_
            inn &= np.einsum('ij,ij->i', np.cross(ed, p - A_), n_[I]) > 1e-4 * np.linalg.norm(ed, axis=1)
        outI.append(I[inn]); outJ.append(J[inn]); outD.append(dn[inn])
    if not outI:
        return np.zeros((0, 2), np.int64), np.zeros(0), n_, ar
    P = np.stack([np.concatenate(outI), np.concatenate(outJ)], 1); D = np.concatenate(outD)
    return P, D, n_, ar


def components(g, own, loc):
    """零件＝同一節點、同一基本材質的三角形，依位置焊接（0.1 mm）後的連通塊。回傳 part id (m,)、焊接 key（每個三角形頂點）"""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    m = len(own)
    part = np.zeros(m, np.int64); vkey = np.zeros((m, 3), np.int64)
    groups = {}
    for k, pr in enumerate(g.prims):
        groups.setdefault((pr['node'], SR.base_mat(pr['mat'])), []).append(k)
    tri_of = {k: np.nonzero(own == k)[0] for k in range(len(g.prims))}
    base = 0; kbase = 0
    for (ni, _), ks in groups.items():
        tids = np.concatenate([tri_of[k] for k in ks])
        if not len(tids):
            continue
        # 世界座標焊接
        pts = []
        for k in ks:
            pr = g.prims[k]
            P = g.pos[pr['pacc']] @ pr['W'][:3, :3].T + pr['W'][:3, 3]
            pts.append(P[pr['I']].reshape(-1, 3))
        pts = np.concatenate(pts)
        key = np.round(pts / WELD).astype(np.int64)
        _, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.ravel().reshape(-1, 3)
        r = np.concatenate([inv[:, 0], inv[:, 1]]); c = np.concatenate([inv[:, 1], inv[:, 2]])
        nv = inv.max() + 1
        _, lab = connected_components(coo_matrix((np.ones(len(r)), (r, c)), shape=(nv, nv)), directed=False)
        part[tids] = lab[inv[:, 0]] + base; base += lab.max() + 1
        vkey[tids] = inv + kbase; kbase += nv
    return part, vkey


def check(path, th):
    g = G(path)
    T, own, loc = g.tris()
    P, D, _, _ = detect(T, th)
    part, _ = components(g, own, loc)
    pp = {(min(a, b), max(a, b)) for a, b in zip(part[P[:, 0]], part[P[:, 1]])} if len(P) else set()
    Ps = np.unique(np.sort(P, 1), axis=0) if len(P) else P
    dd = {tuple(k): d for k, d in zip(np.sort(P, 1).tolist(), D.tolist())} if len(P) else {}
    return dict(tri_pairs=int(len(Ps)), part_pairs=len(pp), same=sum(1 for d in dd.values() if d > 0), opp=sum(1 for d in dd.values() if d < 0))


# ───────────────────────── 3. 修正 ─────────────────────────
def fix_round(g, th, off, log):
    T, own, loc = g.tris()
    P, D, n_, ar = detect(T, th)
    if not len(P):
        return 0
    part, vkey = components(g, own, loc)
    # 每對只處理一次（無序對去重；小三角形在大三角形裡時只會偵測到一個方向，不能只留 i<j）
    Ps = np.sort(P, 1); _, ui = np.unique(Ps, axis=0, return_index=True); P, D = Ps[ui], D[ui]
    parea = np.bincount(part, weights=ar, minlength=part.max() + 1)
    V = T.reshape(-1, 3); pv = np.repeat(part, 3)
    plo = np.full((part.max() + 1, 3), np.inf); phi = np.full((part.max() + 1, 3), -np.inf)
    np.minimum.at(plo, pv, V); np.maximum.at(phi, pv, V)
    pdiag = np.linalg.norm(phi - plo, axis=1)
    part_move = {}      # part → 法線向量和
    vert_move = {}      # vkey → 向量和
    kill = set()        # 要退化的三角形（全域索引）
    for (i, jx), d in zip(P.tolist(), D.tolist()):
        pi, pj = part[i], part[jx]
        if pi != pj:
            mv, t = (pi, i) if (parea[pi], pi) < (parea[pj], pj) else (pj, jx)
            if pdiag[mv] > BIG_PART:
                # 大零件（整件襯衫、披風、牆）不整塊搬：只推這個三角形自己的頂點（局部）→ 不會讓整件衣服移位、穿進別處
                other = set(vkey[i if t == jx else jx].tolist())
                for k in vkey[t].tolist():
                    if k not in other:
                        v = n_[t]
                        if k in vert_move and float(np.dot(vert_move[k], v)) < 0:
                            v = -v
                        vert_move[k] = vert_move.get(k, 0) + v
                continue
            v = n_[t] * ar[t]
            if mv in part_move and float(np.dot(part_move[mv], v)) < 0:
                v = -v          # 雙面片（兩面法線相反）會互相抵消 → 跟已累加的方向對齊（往哪邊推都能分開）
            part_move[mv] = part_move.get(mv, 0) + v
        else:
            same_verts = set(vkey[i].tolist()) == set(vkey[jx].tolist())
            t = max(i, jx)
            if same_verts:
                if d > 0 or g.prims[own[t]]['dbl']:
                    kill.add(t)
                else:
                    log.append('  !! 背對背、頂點完全共用、材質單面：不修（%s）' % g.prims[own[t]]['name'])
                continue
            other = set(vkey[i if t == jx else jx].tolist())
            for k in vkey[t].tolist():
                if k not in other:
                    v = n_[t]
                    if k in vert_move and float(np.dot(vert_move[k], v)) < 0:
                        v = -v
                    vert_move[k] = vert_move.get(k, 0) + v
    # 寫入：每個 POSITION accessor 的局部位移
    disp = {}           # pacc → (n,3) world delta 累加 & 計數
    # 三角形 → 局部頂點：用 own/loc
    pm = {}
    # 整塊平移的距離：依序試 +1、+2、−1、−2、+3、−3 倍 off，選第一個「這塊跟附近零件不再共面」的。
    #   （例：精靈前後翅膀是 2.4 mm 厚的片，推 2 mm 會換成背面跟對方正面只差 0.4 mm → 要推 4 mm）
    #   先試 + 號：沿自己法線＝同向時浮在上面、反向時插進對方（使用者允許的「插入」），不會拉開縫。
    Tcur = T.copy()
    for p_, v in sorted(part_move.items(), key=lambda kv: parea[kv[0]]):
        L = np.linalg.norm(v)
        if L <= 1e-12:
            continue
        dirv = v / L
        sel = np.nonzero(part == p_)[0]
        lo = Tcur[sel].reshape(-1, 3).min(0) - 0.02; hi = Tcur[sel].reshape(-1, 3).max(0) + 0.02
        # 附近＝三角形外框跟這塊（放大 2 cm）有重疊（用重心判斷會漏掉大三角形，例：52 cm 長木板的端面，重心離角鐵很遠）
        tlo = Tcur.min(1); thi = Tcur.max(1)
        near = np.nonzero(np.all((thi >= lo) & (tlo <= hi), 1) & (part != p_))[0]
        best = None
        V0 = Tcur[sel].reshape(-1, 3); c0 = V0.mean(0); ext = float(np.ptp(V0 @ dirv))
        cands = [('平移', k, (lambda X, k=k: X + dirv * off * k)) for k in (1, 2, -1, -2, 3, -3, 4, -4)]
        # 平移都不行（例：鐵條跟木箱一樣深，兩端面同時貼齊木箱前後面；往哪邊推都還有一端貼齊）→ 沿法線方向「加長」，兩端各凸出 k×off
        if ext > 1e-4:
            cands += [('加長', k, (lambda X, k=k: X + ((X - c0) @ dirv)[..., None] * (2 * off * k / ext) * dirv)) for k in (1, 2, 3)]
        # 還是不行（例：角鐵、包角同時貼齊木板的兩三個面）→ 三軸各放大，每個面都往外凸 k×off（像包角一樣包住轉角）
        e3 = np.maximum(np.ptp(V0, 0), 1e-4)
        cands += [('包覆放大', k, (lambda X, k=k: c0 + (X - c0) * (1 + 2 * off * k / e3))) for k in (1, 2)]
        for kind, k, fn in cands:
            sh = fn(Tcur[sel])
            if not len(near):
                best = (kind, k, fn); break
            Tsub = np.concatenate([sh, Tcur[near]])
            Pq, _, _, _ = detect(Tsub, th)
            if not len(Pq) or not ((Pq < len(sel)).any(1) & (Pq >= len(sel)).any(1)).any():
                best = (kind, k, fn); break
        if best is None:
            log.append('  !! %s：平移 ±4 倍、加長、包覆放大都還共面，先推 1 倍' % g.prims[own[sel[0]]]['name']); best = cands[0]
        pm[p_] = best[2]
        Tcur[sel] = best[2](Tcur[sel])
    vm = {}
    # 同一組頂點上一輪推過還在共面（例：兩個三角形共用一條邊、摺成 180° 的薄片，只有第三個頂點能動，推 2 mm 重心只離 0.7 mm）
    #   → 這一輪推的距離加倍（2、4、8 mm…），用位置當 key（每輪 vkey 編號會變）
    if not hasattr(g, 'vtry'):
        g.vtry = {}
    Vw = T.reshape(-1, 3); vk_pos = {}
    for t_, c_ in zip(*np.nonzero(np.isin(vkey, list(vert_move.keys())))) if vert_move else []:
        vk_pos[int(vkey[t_, c_])] = tuple(np.round(T[t_, c_] / 1e-4).astype(np.int64).tolist())
    for k, v in vert_move.items():
        L = np.linalg.norm(v)
        if L > 1e-12:
            pk = vk_pos.get(k)
            n_try = g.vtry.get(pk, 0)
            vm[k] = v / L * off * (2 ** n_try)
            if pk is not None:
                g.vtry[tuple(np.round((T.reshape(-1, 3)[0] * 0 + np.array(pk) * 1e-4 + vm[k]) / 1e-4).astype(np.int64).tolist())] = n_try + 1
    moved_parts = set(pm)
    # 逐三角形把位移指派到它的 3 個局部頂點（同一頂點多次指派取同一值）
    tids = np.nonzero(np.isin(part, list(moved_parts)))[0] if moved_parts else np.zeros(0, np.int64)
    assign = {}
    for t in tids.tolist():
        fn = pm[part[t]]
        pr = g.prims[own[t]]
        for c in range(3):
            assign[(pr['pacc'], int(loc[t, c]), own[t])] = fn(T[t, c][None])[0] - T[t, c]
    if vm:
        hit = np.isin(vkey, list(vm.keys()))
        for t, c in zip(*np.nonzero(hit)):
            pr = g.prims[own[t]]
            assign[(pr['pacc'], int(loc[t, c]), own[t])] = vm[int(vkey[t, c])]
    done = set()
    for (pa, vi, k), dv in assign.items():
        if (pa, vi) in done:
            continue
        done.add((pa, vi))
        W3 = g.prims[k]['W'][:3, :3]
        g.pos[pa][vi] += np.linalg.solve(W3, dv)
        g.dirty_pos.add(pa)
    # 量化過的 POSITION（KHR_mesh_quantization 的 int16／int8 normalized）：存檔時會四捨五入到格點 → 這裡先模擬，
    #   下一輪偵測看到的就是存檔後真正的位置（商店街一格約 1～1.5 mm，不模擬的話存完又冒出共面）
    for pa in g.dirty_pos:
        a = g.j['accessors'][pa]
        if a.get('normalized'):
            N = NORM[a['componentType']]
            lo_ = -1.0 if a['componentType'] in (5120, 5122) else 0.0
            g.pos[pa] = np.clip(np.round(g.pos[pa] * N) / N, lo_, 1.0)   # 量化範圍外會被夾住（零件在網格外框邊上時往外推推不動 → 下一輪換方向）
        elif a['componentType'] != 5126:
            g.pos[pa] = np.round(g.pos[pa])
    # 刪面（退化）
    for t in kill:
        pr = g.prims[own[t]]
        if pr['iacc'] is None:
            continue
        lt = t - np.nonzero(own == own[t])[0][0]
        pr['I'][lt] = pr['I'][lt][0]
        g.dirty_idx[pr['iacc']] = pr['I']
    log.append('  共面三角形對 %d → 整塊平移 %d 塊、推頂點 %d 組、刪重複面 %d' % (len(P), len(pm), len(vm), len(kill)))
    return len(P)


def fix(path, out, off=0.002, rounds=4, th=None):
    th = th or rule_th()
    log = []
    nd, nt = dedupe(path, out)
    if nd:
        log.append('  重複 primitive：%d 個（多出的 %d 個三角形）→ 退化' % (nd, nt))
    src = out if nd else path
    before = check(src, th) if not nd else None
    g = G(src)
    hr = g.headroom() if any(g.j['accessors'][pr['pacc']].get('normalized') for pr in g.prims) else 0
    if hr:
        log.append('  量化網格留邊（數值 ×0.95、節點 scale ÷0.95）：%d 個節點' % hr)
    for r in range(rounds):
        n = fix_round(g, th, off, log)
        if not n:
            break
    g.save(out)
    after = check(out, th)
    return log, after


def rule_th():
    R = json.load(open(SR.RULES_PATH, encoding='utf-8'))
    return next(r for r in R['rules'] if r['id'] == 'R20')['threshold']


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    ap = argparse.ArgumentParser(description='共面檢查＋修正')
    sp = ap.add_subparsers(dest='cmd', required=True)
    c = sp.add_parser('check'); c.add_argument('files', nargs='+')
    f = sp.add_parser('fix'); f.add_argument('src'); f.add_argument('dst'); f.add_argument('--off', type=float, default=0.002); f.add_argument('--rounds', type=int, default=4)
    d = sp.add_parser('dedupe'); d.add_argument('src'); d.add_argument('dst')
    a = ap.parse_args()
    th = rule_th()
    if a.cmd == 'check':
        for p in a.files:
            print(os.path.basename(p), json.dumps(check(p, th), ensure_ascii=False))
    elif a.cmd == 'dedupe':
        print(dedupe(a.src, a.dst))
    else:
        b = check(a.src, th)
        log, after = fix(a.src, a.dst, a.off, a.rounds, th)
        print(os.path.basename(a.src), '修前', json.dumps(b), '修後', json.dumps(after))
        print('\n'.join(log))


if __name__ == '__main__':
    main()
