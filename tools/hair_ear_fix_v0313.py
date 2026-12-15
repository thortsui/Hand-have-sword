# -*- coding: utf-8 -*-
"""
hair_ear_fix_v0313.py — V0.3.13 主角頭髮離耳朵上緣太近（H4 0.3 mm）的修正：直接改遊戲 GLB 的頭髮頂點（綁定姿勢位置，權重不動）。

【量法】跟 face_sketch_detail.hair_check 的 H4 一樣：|x| > 55 mm、耳上緣 −4～+15 mm、耳前後 ±15 mm 內的頭髮頂點，到「耳朵面」的最近距離。
  GLB 裡耳朵已併進皮膚材質 → 用 01-hero_new_body.blend 的 ears 材質頂點（存在 tools/hair_ear_ref_v0313.npz，hair_ear_v0313.py 產生）
  ＋頭部頂點做平移 ICP 對齊（遊戲 GLB 的頭比 body.blend 往前 1.25、往下 0.78 mm），GLB 皮膚上三個頂點都貼著參考耳朵點的三角形＝耳朵。
【修法】離耳朵 < C（預設 1.5 mm）的頭髮頂點，沿「耳朵最近點 → 頭髮頂點」方向推到 C；周圍 R（5 mm）內的頭髮頂點用平滑權重跟著動
  （不會只有一個點凸出來），反覆 4 輪直到全部 ≥ C−0.05 mm。同位置的分身頂點（UV 縫）位移相同，不會裂開。
【用法】在 Blender MCP（mathutils）裡：
    import sys; sys.path.insert(0, r'<專案>/tools'); import hair_ear_fix_v0313 as HF
    HF.run(r'<in.glb>', out=None)                 # 只量
    HF.run(r'<in.glb>', out=r'<out.glb>')         # 量＋修＋寫檔（out 可以等於 in）
  動漫版（_toon_l／_toon_m，整隻一個網格）：用連通塊分頭髮——離寫實手機版（01-hero_m.glb）頭髮 < 1 mm 的塊＝頭髮。
"""
import os, sys
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'assets', 'models', 'src_scene'))
import coplanar_fix as CF  # noqa: E402

REF = os.path.join(HERE, 'hair_ear_ref_v0313.npz')
LAB = None     # (BVH, 耳朵標記)：01-hero.glb 皮膚（標準解析度）三角形，給細分／減面版找耳朵


def make_lab(ref):
    global LAB
    g0 = CF.G(os.path.join(ROOT, 'assets', 'models', 'chars', '01-hero.glb'))
    _, sk = parts(g0)
    ke = kd_of(ref['ear'].astype(np.float64))
    lab = np.array([all(ke.find(Vector(v))[2] < 0.0004 for v in t) for t in sk])
    LAB = (BVHTree.FromPolygons([Vector(v) for v in sk.reshape(-1, 3)], [[3 * i, 3 * i + 1, 3 * i + 2] for i in range(len(sk))]), lab)


def g2b(P):   # glTF (Y 上) → Blender (Z 上)
    return np.stack([P[:, 0], -P[:, 2], P[:, 1]], 1)


def b2g(P):
    return np.stack([P[:, 0], P[:, 2], -P[:, 1]], 1)


def kd_of(P):
    kd = KDTree(len(P)); [kd.insert(Vector(p), i) for i, p in enumerate(P)]; kd.balance(); return kd


def comps(I, n):
    par = np.arange(n)
    def f(a):
        while par[a] != a:
            par[a] = par[par[a]]; a = par[a]
        return a
    for t in I:
        a, b, c = f(t[0]), f(t[1]), f(t[2]); par[b] = a; par[f(c)] = a
    return np.array([f(i) for i in range(n)])


def parts(g, ref_hair=None):
    """回傳 hair 清單 [(prim, 世界 Blender 座標)]、皮膚三角形（Blender 座標 (m,3,3)）"""
    hair, skin = [], []
    for pr in g.prims:
        P = g.pos[pr['pacc']] @ pr['W'][:3, :3].T + pr['W'][:3, 3]
        B = g2b(P)
        if 'hair' in pr['name'].lower() or 'hair' in pr['mat'].lower():
            hair.append((pr, B, np.ones(len(B), bool)))
        elif 'body' in pr['name'].lower():
            skin.append(B[pr['I']])
        elif pr['mat'] == 'M_toon':
            # 動漫版：連通塊（依位置焊接）→ 離寫實頭髮 < 1 mm 的塊＝頭髮，其他頭部塊＝皮膚候選
            key = np.round(B / 1e-4).astype(np.int64)
            _, wid = np.unique(key, axis=0, return_inverse=True); wid = wid.reshape(-1)
            c = comps(wid[pr['I']], wid.max() + 1)[wid]
            kd = kd_of(ref_hair)
            dh = np.array([kd.find(Vector(p))[2] for p in B])
            ishair = np.zeros(len(B), bool)
            for k in np.unique(c):
                m = c == k
                if B[m, 2].max() > 1.45 and np.median(dh[m]) < 0.001:
                    ishair |= m
            hair.append((pr, B, ishair))
            It = pr['I']; nh = ~ishair[It].any(1)
            skin.append(B[It[nh]])
    return hair, np.concatenate(skin) if skin else None


def ear_setup(skinT, ref, tol, align=False):
    ear, head = ref['ear'].astype(np.float64), ref['head'].astype(np.float64)
    C = skinT.reshape(-1, 3); C = np.unique(C[C[:, 2] > 1.5], axis=0)
    kd = kd_of(head); T = np.zeros(3)
    for _ in range(25 if align else 0):   # 遊戲 GLB 的綁定姿勢跟 body.blend 一樣（量過 T＝0）；細分過的 _u 皮膚會縮 1 mm，ICP 反而偏 → 預設不對齊
        Q = np.array([kd.find(Vector(p - T))[0][:] for p in C]); T = (C - Q).mean(0)
    ke = kd_of(ear + T)
    dv = np.array([[ke.find(Vector(v))[2] for v in t] for t in skinT])
    m = (dv < tol).all(1)
    if m.sum() < 1000:
        if LAB is None:
            make_lab(ref)
        # 細分過（_u，耳朵邊緣縮 1～2 mm）或減面（動漫）的皮膚：三角形重心找 01-hero.glb 皮膚最近的三角形，那個是耳朵就算耳朵
        bvh, lab = LAB
        cen = skinT.mean(1); m = np.zeros(len(skinT), bool)
        for k, c in enumerate(cen):
            n = bvh.find_nearest(Vector(c))
            if n[0] is not None and n[3] < 0.004 and lab[n[2]]:
                m[k] = True
    E = skinT[m]
    tre = BVHTree.FromPolygons([Vector(v) for v in E.reshape(-1, 3)], [[3 * i, 3 * i + 1, 3 * i + 2] for i in range(len(E))])
    sk = skinT[~m]
    trs = BVHTree.FromPolygons([Vector(v) for v in sk.reshape(-1, 3)], [[3 * i, 3 * i + 1, 3 * i + 2] for i in range(len(sk))])
    Ev = E.reshape(-1, 3)
    box = dict(top=float(Ev[:, 2].max()), front=float(Ev[:, 1].max()), back=float(Ev[:, 1].min()))
    return T, tre, trs, int(m.sum()), box


def h4(H, mask, tre, box):
    sel = np.nonzero(mask & (np.abs(H[:, 0]) >= 0.055) & (H[:, 2] > box['top'] - 0.004) & (H[:, 2] < box['top'] + 0.015)
                     & (H[:, 1] > box['back'] - 0.015) & (H[:, 1] < box['front'] + 0.015))[0]
    d = np.full(len(H), np.inf); nrm = np.zeros((len(H), 3))
    for i in sel:
        n = tre.find_nearest(Vector(H[i]))
        if n[0] is not None:
            d[i] = n[3]; v = H[i] - np.array(n[0][:]); nrm[i] = v / max(1e-9, np.linalg.norm(v))
    return sel, d, nrm


def stat(sel, d):
    x = d[sel]; x = x[np.isfinite(x)]
    return dict(n=int(len(x)), min_mm=round(float(x.min()) * 1000, 3) if len(x) else None,
                lt0p5=int((x < 0.0005).sum()), lt1=int((x < 0.001).sum()), lt1p5=int((x < 0.0015).sum()), lt2=int((x < 0.002).sum()))


def skin_side(H, idx, trs, hc):
    """頭髮頂點在皮膚內的數量（往外打射線先打到背面＝在皮膚內）、離非耳朵皮膚的距離"""
    inside = 0; dist = []
    for i in idx:
        q = Vector(H[i]); dv = q - hc; dv.normalize()
        h = trs.ray_cast(q + dv * 0.00005, dv, 0.05)
        if h[0] is not None and h[1].dot(dv) > 0:
            inside += 1
        n = trs.find_nearest(q); dist.append(n[3] if n[0] is not None else np.nan)
    return inside, np.array(dist)


HUG = 0.0025


def run(path, out=None, C=0.0015, R=0.005, rounds=12, tol=None, log=print):
    ref = np.load(REF)
    if LAB is None:
        make_lab(ref)
    g = CF.G(path)
    ref_hair = None
    if any(pr['mat'] == 'M_toon' for pr in g.prims):
        gm = CF.G(os.path.join(ROOT, 'assets', 'models', 'chars', '01-hero_m.glb'))
        ref_hair = np.concatenate([g2b(gm.pos[pr['pacc']] @ pr['W'][:3, :3].T + pr['W'][:3, 3]) for pr in gm.prims if 'hair' in pr['name'].lower()])
        tol = tol or 0.0015
    tol = tol or 0.0004
    hair, skinT = parts(g, ref_hair)
    T, tre, trs, nE, box = ear_setup(skinT, ref, tol)
    hc = Vector((0.0, 0.035 + T[1], box['top'] + 0.03))
    E3 = [g2b(g.pos[pr['pacc']] @ pr['W'][:3, :3].T + pr['W'][:3, 3]) for pr in g.prims if 'eyes' in pr['name'].lower()]
    ez = float(np.concatenate([P[P[:, 0] > 0] for P in E3])[:, 2].mean()) if E3 else box['top'] + 0.015
    hc3 = Vector((0.0, 0.035, ez + 0.035))
    sk3 = skinT[skinT.mean(1)[:, 2] > 1.40]
    tb3 = BVHTree.FromPolygons([Vector(v) for v in sk3.reshape(-1, 3)], [[3 * i, 3 * i + 1, 3 * i + 2] for i in range(len(sk3))])
    res = dict(file=os.path.basename(path), T_mm=(T * 1000).round(3).tolist(), ear_tris=nE)
    # 同一個 POSITION accessor 只處理一次
    seen = {}
    for pr, B, mask in hair:
        if pr['pacc'] in seen:
            continue
        seen[pr['pacc']] = (pr, B.copy(), mask)
    before = []; after = []; moved_all = 0; maxmv = 0.0; ins_b = ins_a = 0; fl = []
    for pa, (pr, B0, mask) in seen.items():
        B = B0.copy()
        sel, d, nrm = h4(B, mask, tre, box)
        before.append(stat(sel, d))
        # 貼著頭皮（離非耳朵皮膚 < HUG）的頭髮頂點：記住原本離皮膚多遠，推完再貼回同樣距離（不穿進頭皮、也不浮起來）
        def skin_near(P):
            n = trs.find_nearest(Vector(P))
            if n[0] is None:
                return None, None, np.inf
            co = np.array(n[0][:]); nv = np.array(n[1][:]); v = P - co
            if v @ nv < 0: nv = -nv
            return co, nv, float(np.linalg.norm(v))
        hug0 = {}
        for r in range(rounds if out else 0):
            bad = sel[d[sel] < C - 0.00005]
            if not len(bad):
                break
            push = (C - d[bad])[:, None] * nrm[bad]
            for k, i in enumerate(bad):
                co, nv, ds = skin_near(B0[i])
                if ds < HUG:      # 沿頭皮切線推：拿掉皮膚法線分量，大小不變
                    t = push[k] - (push[k] @ nv) * nv
                    if np.linalg.norm(t) > 1e-9:
                        push[k] = t / np.linalg.norm(t) * np.linalg.norm(push[k])
            kd = kd_of(B[bad])
            disp = np.zeros_like(B); wsum = np.zeros(len(B))
            cand = np.nonzero(mask)[0]
            for i in cand:
                for (co, j, dist) in kd.find_range(Vector(B[i]), R):
                    w = 1 - dist / R; w = w * w * (3 - 2 * w)
                    disp[i] += w * push[j]; wsum[i] += w
            m = wsum > 0
            disp[m] /= np.maximum(1.0, wsum[m])[:, None]
            disp[bad] = np.where((np.linalg.norm(disp[bad], axis=1) < np.linalg.norm(push, axis=1))[:, None], push, disp[bad])
            for i in np.nonzero(np.linalg.norm(disp, axis=1) > 1e-7)[0]:
                if i not in hug0:
                    hug0[i] = skin_near(B0[i])[2]
                B[i] = B[i] + disp[i]
                if hug0[i] < HUG:     # 貼回原本離頭皮的距離
                    co, nv, ds = skin_near(B[i])
                    if co is not None:
                        B[i] = co + nv * hug0[i]
            sel, d, nrm = h4(B, mask, tre, box)
        # H3（跟 face_sketch_detail 一樣的「在皮膚內」判斷，皮膚含耳朵）：推完新變成「在皮膚內」的頂點 → 沿原路退回（二分），退到不算在內為止
        if out:
            def inside(q):
                qv = Vector(q); dv = qv - hc3
                if dv.length < 1e-6: return False
                dv.normalize(); h = tb3.ray_cast(qv + dv * 0.00005, dv, 0.05)
                return h[0] is not None and h[1].dot(dv) > 0
            nrev = 0
            for i in np.nonzero(np.linalg.norm(B - B0, axis=1) > 1e-6)[0]:
                if inside(B[i]) and not inside(B0[i]):
                    lo, hi = 0.0, 1.0
                    for _ in range(12):
                        t = (lo + hi) / 2
                        if inside(B0[i] + t * (B[i] - B0[i])): hi = t
                        else: lo = t
                    B[i] = B0[i] + lo * (B[i] - B0[i]); nrev += 1
            res['reverted_for_h3'] = res.get('reverted_for_h3', 0) + nrev
            sel, d, nrm = h4(B, mask, tre, box)
        mv = np.linalg.norm(B - B0, axis=1); moved = np.nonzero(mv > 1e-6)[0]
        moved_all += len(moved); maxmv = max(maxmv, float(mv.max()) if len(mv) else 0)
        after.append(stat(sel, d))
        if len(moved):
            ib, d0 = skin_side(B0, moved, trs, hc); ia, d1 = skin_side(B, moved, trs, hc)
            res.setdefault('detail', []).extend([dict(v=int(i), pos_mm=(B0[i] * 1000).round(1).tolist(), move_mm=((B[i] - B0[i]) * 1000).round(2).tolist(),
                                                      skin_before_mm=round(float(a) * 1000, 2), skin_after_mm=round(float(b) * 1000, 2)) for i, a, b in zip(moved, d0, d1)])
            ins_b += ib; ins_a += ia; fl.append((d1 - d0))
            if out:
                P = b2g(B)
                W = pr['W']; Wi = np.linalg.inv(W)
                g.pos[pa] = P @ Wi[:3, :3].T + Wi[:3, 3]; g.dirty_pos.add(pa)
    res.update(before=before, after=after if out else None, moved_verts=moved_all, max_move_mm=round(maxmv * 1000, 3),
               inside_skin_before=ins_b, inside_skin_after=ins_a,
               skin_dist_change_mm=(round(float(np.nanmax(np.abs(np.concatenate(fl)))) * 1000, 3) if fl else 0.0))
    if out:
        g.save(out)
    log(res)
    return res


def h3(path, step_n=6000):
    """face_sketch_detail H3 同法：頭髮頂點往「離頭中心」方向打射線，先打到的皮膚（含耳朵，z > 1.40）面背對射線＝在皮膚內。
    回傳 (在皮膚內數, 檢查數, 在皮膚內頂點清單 mm)。頭中心＝右眼球中心往前 35 mm、往上 35 mm（同 hair_check）。"""
    g = CF.G(path)
    rh = None
    if any(pr['mat'] == 'M_toon' for pr in g.prims):
        gm = CF.G(os.path.join(ROOT, 'assets', 'models', 'chars', '01-hero_m.glb'))
        rh = np.concatenate([g2b(gm.pos[pr['pacc']] @ pr['W'][:3, :3].T + pr['W'][:3, 3]) for pr in gm.prims if 'hair' in pr['name'].lower()])
    hair, skinT = parts(g, rh)
    E = []
    for pr in g.prims:
        if 'eyes' in pr['name'].lower():
            P = g2b(g.pos[pr['pacc']] @ pr['W'][:3, :3].T + pr['W'][:3, 3]); E.append(P[P[:, 0] > 0])
    ez = float(np.concatenate(E)[:, 2].mean()) if E else 1.62
    hc = Vector((0.0, 0.035, ez + 0.035))
    sk = skinT[skinT.mean(1)[:, 2] > 1.40]
    tb = BVHTree.FromPolygons([Vector(v) for v in sk.reshape(-1, 3)], [[3 * i, 3 * i + 1, 3 * i + 2] for i in range(len(sk))])
    Hn = np.unique(np.concatenate([B[m] for _, B, m in hair]), axis=0)
    step = max(1, len(Hn) // step_n)
    ins = []
    for q in Hn[::step]:
        qv = Vector(q); dv = qv - hc
        if dv.length < 1e-6: continue
        dv.normalize()
        h = tb.ray_cast(qv + dv * 0.00005, dv, 0.05)
        if h[0] is not None and h[1].dot(dv) > 0:
            ins.append((q * 1000).round(1).tolist())
    return len(ins), len(Hn[::step]), ins


def transfer(src_before, src_after, dst_in, dst_out, maxd=0.006, log=print):
    """把「標準版修前 → 修後」的頭髮位移搬到另一個畫質（_u 是標準版細分來的）：
    dst 每個頭髮頂點找標準版（修前）同材質頭髮最近的三角形，用重心座標內插三個頂點的位移。"""
    from mathutils.geometry import barycentric_transform  # noqa: F401
    ga, gb, gd = CF.G(src_before), CF.G(src_after), CF.G(dst_in)
    n = 0
    for prd in gd.prims:
        if 'hair' not in prd['name'].lower():
            continue
        pa = next(p for p in ga.prims if p['name'] == prd['name'] and p['mat'] == prd['mat'])
        pb = next(p for p in gb.prims if p['name'] == prd['name'] and p['mat'] == prd['mat'])
        A = g2b(ga.pos[pa['pacc']] @ pa['W'][:3, :3].T + pa['W'][:3, 3]); Bv = g2b(gb.pos[pb['pacc']] @ pb['W'][:3, :3].T + pb['W'][:3, 3])
        D = Bv - A
        if not np.abs(D).max() > 1e-7:
            continue
        I = pa['I']
        tri = [t for t in I if np.abs(D[t]).max() > 1e-7 or True]
        bvh = BVHTree.FromPolygons([Vector(v) for v in A], [list(map(int, t)) for t in tri])
        P = g2b(gd.pos[prd['pacc']] @ prd['W'][:3, :3].T + prd['W'][:3, 3]); P2 = P.copy()
        for i, q in enumerate(P):
            h = bvh.find_nearest(Vector(q), maxd)
            if h[0] is None:
                continue
            t = I[h[2]]; a, b, c = A[t]
            # 重心座標
            v0, v1, v2 = b - a, c - a, np.array(h[0][:]) - a
            d00, d01, d11, d20, d21 = v0 @ v0, v0 @ v1, v1 @ v1, v2 @ v0, v2 @ v1
            den = d00 * d11 - d01 * d01
            if abs(den) < 1e-18:
                continue
            w1 = (d11 * d20 - d01 * d21) / den; w2 = (d00 * d21 - d01 * d20) / den; w0 = 1 - w1 - w2
            dd = w0 * D[t[0]] + w1 * D[t[1]] + w2 * D[t[2]]
            if np.abs(dd).max() > 1e-7:
                P2[i] = q + dd; n += 1
        Wi = np.linalg.inv(prd['W'])
        gd.pos[prd['pacc']] = b2g(P2) @ Wi[:3, :3].T + Wi[:3, 3]; gd.dirty_pos.add(prd['pacc'])
    gd.save(dst_out)
    log('transfer：%s 動了 %d 個頂點' % (os.path.basename(dst_in), n))
    return n


def revert_h3(orig, cur, out, log=print):
    """cur 跟 orig 比：H3 新變成「在皮膚內」的頭髮頂點沿原路退回（二分），寫到 out。"""
    go, gc = CF.G(orig), CF.G(cur)
    _, skinT = parts(go)
    E3 = [g2b(go.pos[pr['pacc']] @ pr['W'][:3, :3].T + pr['W'][:3, 3]) for pr in go.prims if 'eyes' in pr['name'].lower()]
    ez = float(np.concatenate([P[P[:, 0] > 0] for P in E3])[:, 2].mean())
    hc = Vector((0.0, 0.035, ez + 0.035))
    sk = skinT[skinT.mean(1)[:, 2] > 1.40]
    tb = BVHTree.FromPolygons([Vector(v) for v in sk.reshape(-1, 3)], [[3 * i, 3 * i + 1, 3 * i + 2] for i in range(len(sk))])
    def inside(q):
        qv = Vector(q); dv = qv - hc
        if dv.length < 1e-6: return False
        dv.normalize(); h = tb.ray_cast(qv + dv * 0.00005, dv, 0.05)
        return h[0] is not None and h[1].dot(dv) > 0
    n = 0
    for pc in gc.prims:
        if 'hair' not in pc['name'].lower():
            continue
        po = next(p for p in go.prims if p['name'] == pc['name'] and p['mat'] == pc['mat'])
        A = g2b(go.pos[po['pacc']]); Bc = g2b(gc.pos[pc['pacc']])
        for i in np.nonzero(np.abs(Bc - A).max(1) > 1e-7)[0]:
            if inside(Bc[i]) and not inside(A[i]):
                lo, hi = 0.0, 1.0
                for _ in range(12):
                    t = (lo + hi) / 2
                    if inside(A[i] + t * (Bc[i] - A[i])): hi = t
                    else: lo = t
                Bc[i] = A[i] + lo * (Bc[i] - A[i]); n += 1
        gc.pos[pc['pacc']] = b2g(Bc); gc.dirty_pos.add(pc['pacc'])
    gc.save(out)
    log('revert_h3：退回 %d 個頂點' % n)
    return n


def search_fix(orig, cur, out, C=0.0012, maxmv=0.002, log=print):
    """剩下推不開的頂點（卡在耳朵和頭皮夾縫）：每個頂點試 300 個方向 × 0.1～2 mm，找「離耳朵 ≥ C、H3 不算在皮膚內、離頭皮不比原本近」的最小位移。"""
    go, gc = CF.G(orig), CF.G(cur)
    _, skinT = parts(go)
    T, tre, trs, nE, box = ear_setup(skinT, np.load(REF), 0.0004)
    E3 = [g2b(go.pos[pr['pacc']] @ pr['W'][:3, :3].T + pr['W'][:3, 3]) for pr in go.prims if 'eyes' in pr['name'].lower()]
    ez = float(np.concatenate([P[P[:, 0] > 0] for P in E3])[:, 2].mean())
    hc = Vector((0.0, 0.035, ez + 0.035))
    sk = skinT[skinT.mean(1)[:, 2] > 1.40]
    tb = BVHTree.FromPolygons([Vector(v) for v in sk.reshape(-1, 3)], [[3 * i, 3 * i + 1, 3 * i + 2] for i in range(len(sk))])
    def inside(q):
        qv = Vector(q); dv = qv - hc
        if dv.length < 1e-6: return False
        dv.normalize(); h = tb.ray_cast(qv + dv * 0.00005, dv, 0.05)
        return h[0] is not None and h[1].dot(dv) > 0
    rng = np.random.default_rng(0); D = rng.normal(size=(300, 3)); D /= np.linalg.norm(D, axis=1)[:, None]
    done = []
    for pc in gc.prims:
        if 'hair' not in pc['name'].lower():
            continue
        Bc = g2b(gc.pos[pc['pacc']])
        sel, d, _ = h4(Bc, np.ones(len(Bc), bool), tre, box)
        # 同位置分身一起動
        key = np.round(Bc / 1e-5).astype(np.int64)
        for i in sel[d[sel] < C]:
            q = Bc[i]; s0 = trs.find_nearest(Vector(q))[3]
            best = None
            for mag in np.arange(0.0001, maxmv + 1e-9, 0.0001):
                for dv in D:
                    p = q + dv * mag
                    if tre.find_nearest(Vector(p))[3] >= C and not inside(p) and trs.find_nearest(Vector(p))[3] >= min(s0, 0.0003):
                        best = p; break
                if best is not None:
                    break
            if best is not None:
                twins = np.nonzero((key == key[i]).all(1))[0]
                Bc[twins] = best; done.append((int(i), round(float(np.linalg.norm(best - q)) * 1000, 2)))
        gc.pos[pc['pacc']] = b2g(Bc); gc.dirty_pos.add(pc['pacc'])
    gc.save(out)
    log('search_fix：%s' % done)
    return done


def pipeline(src_dir, dst_dir, tmp_dir, log=print):
    """V0.3.13 正式流程（src＝修前備份 old/V0.3.12/assets/models/chars，dst＝assets/models/chars）：
      01-hero.glb      run（C 1.5 mm、R 5 mm、貼頭皮 2.5 mm 內沿切線推並貼回原距離、H3 新穿的退回）
      01-hero_u.glb    標準版位移 transfer（_u 是標準版細分：原頂點不動、新頂點在邊中點）→ run（C 1.5、R 3 mm、不貼頭皮）
                       → revert_h3（跟修前比，新穿皮膚的退回）→ search_fix（剩下 < 1.2 mm 的試 300 方向找最小位移）
      01-hero_toon_m   run（同標準版）
      01-hero_toon_l   不用修（耳上最近 13.4 mm）"""
    global HUG
    J = lambda d, f: os.path.join(d, f)
    out = {}
    HUG = 0.0025
    out['01-hero.glb'] = run(J(src_dir, '01-hero.glb'), out=J(dst_dir, '01-hero.glb'), log=log)
    transfer(J(src_dir, '01-hero.glb'), J(dst_dir, '01-hero.glb'), J(src_dir, '01-hero_u.glb'), J(tmp_dir, 'u1.glb'), log=log)
    HUG = 0.0
    out['01-hero_u.glb'] = run(J(tmp_dir, 'u1.glb'), out=J(tmp_dir, 'u2.glb'), C=0.0015, R=0.003, log=log)
    HUG = 0.0025
    revert_h3(J(src_dir, '01-hero_u.glb'), J(tmp_dir, 'u2.glb'), J(tmp_dir, 'u3.glb'), log=log)
    search_fix(J(src_dir, '01-hero_u.glb'), J(tmp_dir, 'u3.glb'), J(dst_dir, '01-hero_u.glb'), C=0.0012, log=log)
    out['01-hero_toon_m.glb'] = run(J(src_dir, '01-hero_toon_m.glb'), out=J(dst_dir, '01-hero_toon_m.glb'), log=log)
    return out
