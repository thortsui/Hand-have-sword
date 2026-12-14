# -*- coding: utf-8 -*-
"""
float_fix.py — 懸空零件自動貼回（怪物、道具；V0.3.12 稽核建，2026-12-14）

【為什麼】使用者規則「面與面可以重疊甚至互相插入，但是千萬不能有懸空」（scene_realism.py R01）。
  怪物是很多個獨立零件（爪、眼、刺、牙…）各自一個節點，glbmon.js 依節點名稱做程序動畫；
  稽核發現 15 種怪物每一級都有 1～26 群「離最近的支撐 5 mm～9 cm」的零件。

【用法】（專案根目錄；純 numpy／scipy）
  python -X utf8 assets/models/src_scene/float_fix.py check <a.glb> [--model id]          # 列出懸空群：節點名、間隙、要移的向量
  python -X utf8 assets/models/src_scene/float_fix.py fix <in.glb> <out.glb> [--model id] [--insert 0.003]
  --model：規則表 scene_realism_rules.json 的 R01.threshold.intended_floating／ground_y 用哪一筆（預設從檔名推：bat_ac_l → bat）

【修法】
  1. 零件＝同節點同材質、位置焊接 0.1 mm 的連通塊（跟 coplanar_fix／scene_realism 一樣）；接觸＝精確三角形距離 ≤ 5 mm（SR.contacts）。
  2. 錨點＝水平面積最大的零件（身體／底座）；規則表有 ground_y 的模型（例：鼴鼠 0＝遊戲地面），最低點 ≤ ground_y＋1 mm 的零件也算有支撐（放在地上）。
  3. 白名單（故意懸空）：R01.threshold.intended_floating[<模型>] 的節點名樣式，例如元素魔像環繞的水晶（crys_orb*）、地上的符文環（runering）、
     史萊姆透明身體裡的碎塊（bits*、inner*、core*）——這些不動，報告列「故意」。
  4. 其他懸空群：在群的三角形上取樣（頂點＋重心＋邊中點），找最近的「有支撐」三角形取樣點 → 向量 v（長度＝間隙）；
     整群剛體平移 v＋插入 --insert（3 mm，讓它確實插進去一點，不是剛好碰到）。有 ground_y 時也算「垂直落到地面」的距離，取比較短的。
     只改頂點（局部座標＝世界位移乘節點矩陣的反矩陣），節點的位置、旋轉（＝程序動畫的樞紐）一律不動 → 遊戲程式找節點、動畫照常；
     動漫版 _ac_* 跟來源 _l／_m 的節點比對（make_anime_c.py check）也不受影響。
  5. 一次一群、由近到遠；每修一群重算支撐（剛貼回的可以當別群的支撐），最多 40 輪。
  6. 整個包在有支撐零件的封閉體積「裡面」的（過半頂點、+x／+z 兩條射線都奇數交點）＝插入，不算懸空（scene_realism R01 同步）。
"""
import os, sys, json, argparse, fnmatch, re, math
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import scene_realism as SR  # noqa: E402
import coplanar_fix as CF  # noqa: E402


def rules_for(model):
    R = json.load(open(SR.RULES_PATH, encoding='utf-8'))
    th = next(r for r in R['rules'] if r['id'] == 'R01')['threshold']
    return th['eps_m'], th.get('intended_floating', {}).get(model, []), th.get('ground_y', {}).get(model)


def model_of(path):
    b = os.path.splitext(os.path.basename(path))[0]
    return re.sub(r'(_ac_l|_ac_m|_l|_m|_u)$', '', b)


def inside(P, T):
    """點是否在封閉三角網格 T 裡面：沿 +x 和 +z 兩條射線數交點（Möller–Trumbore），兩條都奇數才算（避開剛好擦過邊的誤判）"""
    res = np.ones(len(P), bool)
    for d in (np.array([1.0, 0.0137, 0.0071]), np.array([0.0093, 0.0121, 1.0])):
        d = d / np.linalg.norm(d)
        e1 = T[:, 1] - T[:, 0]; e2 = T[:, 2] - T[:, 0]
        h = np.cross(d, e2); a = np.einsum('ij,ij->i', e1, h)
        ok = np.abs(a) > 1e-12
        f = np.where(ok, 1.0 / np.where(ok, a, 1), 0)
        cnt = np.zeros(len(P), int)
        for s0 in range(0, len(P), 256):
            Pp = P[s0:s0 + 256]
            sv = Pp[:, None, :] - T[None, :, 0]
            u = f[None] * np.einsum('pij,ij->pi', sv, h)
            q = np.cross(sv, e1[None])
            v = f[None] * np.einsum('k,pik->pi', d, q)
            t = f[None] * np.einsum('ij,pij->pi', e2, q)
            hit = ok[None] & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-9)
            cnt[s0:s0 + 256] = hit.sum(1)
        res &= (cnt % 2 == 1)
    return res


def samples(T):
    """三角形上的取樣點：頂點、重心、邊上 1/4、1/2、3/4"""
    c = T.mean(1); R = np.roll(T, -1, 1)
    es = [T + (R - T) * f for f in (0.25, 0.5, 0.75)]
    return np.concatenate([T.reshape(-1, 3), c] + [e.reshape(-1, 3) for e in es])


def analyse(g, eps, wl, gy):
    T, own, loc = g.tris()
    part, vkey = CF.components(g, own, loc)
    np_ = part.max() + 1
    parts = []
    for p in range(np_):
        sel = np.nonzero(part == p)[0]
        tr = T[sel]
        parts.append(dict(tris=tr, lo=tr.reshape(-1, 3).min(0), hi=tr.reshape(-1, 3).max(0), sel=sel, name=g.prims[own[sel[0]]]['name']))
    adj = SR.contacts(parts, eps)
    analyse.adj = adj
    # 錨點＝「接觸連通後總面積最大的那一團」（身體主體）。不用 scene_realism 的「水平面積最大的零件」：
    #   這裡零件是逐節點分開的（scene_realism 是整隻怪物同一個根節點、同材質焊在一起），單一零件最大水平面積可能是盾牌。
    areas = [float(SR.tri_normals(p['tris'])[1].sum()) for p in parts]
    lab = -np.ones(len(parts), int); cl = 0
    for i in range(len(parts)):
        if lab[i] >= 0:
            continue
        st = [i]; lab[i] = cl
        while st:
            k = st.pop()
            for m in adj[k]:
                if lab[m] < 0:
                    lab[m] = cl; st.append(m)
        cl += 1
    tot = np.bincount(lab, weights=areas)
    anc = set(np.nonzero(lab == int(np.argmax(tot)))[0].tolist())
    if gy is not None:
        anc |= {i for i, p in enumerate(parts) if p['lo'][1] <= gy + 0.001}
    intended = {i for i, p in enumerate(parts) if wl and any(fnmatch.fnmatchcase(p['name'], x) for x in wl)}
    seen = set(anc); st = list(anc)
    while st:
        i = st.pop()
        for k in adj[i]:
            if k not in seen and k not in intended:
                seen.add(k); st.append(k)
    fl = [i for i in range(len(parts)) if i not in seen and i not in intended]
    # 整個包在別的零件「裡面」（嵌入、插進去）＝使用者允許的「互相插入」，不算懸空：過半頂點在某個有支撐零件的封閉體積內
    emb = set()
    for i in fl:
        V = parts[i]['tris'].reshape(-1, 3)
        for k in seen:
            if np.all(parts[k]['lo'] <= parts[i]['lo']) and np.all(parts[k]['hi'] >= parts[i]['hi']):
                if inside(V, parts[k]['tris']).mean() > 0.5:
                    emb.add(i); break
    if emb:
        seen = seen | emb
        st = list(emb)
        while st:
            i = st.pop()
            for k in adj[i]:
                if k not in seen and k not in intended:
                    seen.add(k); st.append(k)
        fl = [i for i in fl if i not in seen]
    groups, gs = [], set()
    for i in fl:
        if i in gs:
            continue
        grp, st = [], [i]; gs.add(i)
        while st:
            k = st.pop(); grp.append(k)
            for m in adj[k]:
                if m not in gs and m not in seen and m not in intended:
                    gs.add(m); st.append(m)
        groups.append(grp)
    analyse.lab = lab
    return T, own, loc, parts, seen, groups, intended


def closest_vec(G, S, k=24):
    """群 G 到支撐 S 的最短向量（從 G 上的點指向 S 上的點）：兩邊各取密取樣點，對另一邊最近 k 個三角形做精確點－三角形距離（SR.pt_tri）"""
    from scipy.spatial import cKDTree
    p, q = closest_pts(G, S, k)
    return None if p is None else q - p


def closest_pts(G, S, k=24):
    """(G 上的點 p, S 上的點 q)，|q−p| 最短"""
    from scipy.spatial import cKDTree
    best = (np.inf, None, None)
    for A, B, sgn in ((samples(G), S, 1), (samples(S), G, -1)):
        cb = B.mean(1)
        kk = min(k, len(B))
        _, ix = cKDTree(cb).query(A, k=kk)
        ix = ix.reshape(len(A), kk)
        P = np.repeat(A, kk, 0); TT = B[ix.reshape(-1)]
        Q = SR.pt_tri(P, TT[:, 0], TT[:, 1], TT[:, 2], want_point=True)
        d = np.linalg.norm(Q - P, axis=1)
        a = int(np.argmin(d))
        if d[a] < best[0]:
            best = (d[a], P[a], Q[a]) if sgn > 0 else (d[a], Q[a], P[a])
    return best[1], best[2]


def move_vec(parts, seen, grp, gy, ins):
    from scipy.spatial import cKDTree
    G = np.concatenate([parts[i]['tris'] for i in grp])
    glo, ghi = G.reshape(-1, 3).min(0), G.reshape(-1, 3).max(0)
    sup = [k for k in seen if np.all(parts[k]['lo'] <= ghi + 0.6) and np.all(parts[k]['hi'] >= glo - 0.6)]
    best = None
    if sup:
        ST = np.concatenate([parts[k]['tris'] for k in sup])
        v = closest_vec(G, ST)
        L = np.linalg.norm(v)
        if L > 1e-9:
            best = v / L * (L + ins)
    if gy is not None:
        dv = np.array([0, -(glo[1] - gy) - ins, 0])
        if best is None or np.linalg.norm(dv) < np.linalg.norm(best):
            best = dv
    return best


def bridge_map(parts, seen, grp, lab, ins):
    """鏈狀零件（腿的上段：一頭該接身體、一頭該接放在地上的下段）：只平移會接上一頭、另一頭斷開 →
    改用「沿零件主軸伸縮＋小角度旋轉」把兩端同時接上：p_a→q_a、p_b→q_b（各再插入 ins）。
    條件：群附近 12 cm 內有兩團不同的有支撐零件；伸縮 0.75～1.6 倍、旋轉 ≤ 35°，不然退回平移。回傳函式 f(X) 或 None。"""
    G = np.concatenate([parts[i]['tris'] for i in grp])
    glo, ghi = G.reshape(-1, 3).min(0), G.reshape(-1, 3).max(0)
    cand = {}
    for k in seen:
        if np.all(parts[k]['lo'] <= ghi + 0.12) and np.all(parts[k]['hi'] >= glo - 0.12):
            cand.setdefault(lab[k], []).append(k)
    if len(cand) < 2:
        return None
    res = []
    for c, ks in cand.items():
        p, q = closest_pts(G, np.concatenate([parts[k]['tris'] for k in ks]))
        if p is not None:
            res.append((np.linalg.norm(q - p), p, q))
    res.sort(key=lambda r: r[0])
    if len(res) < 2 or res[1][0] > 0.12:
        return None
    (_, pa, qa), (_, pb, qb) = res[0], res[1]
    if np.linalg.norm(pb - pa) < 0.03:
        return None
    da = qa - pa; db = qb - pb
    qa2 = qa + (da / np.linalg.norm(da) * ins if np.linalg.norm(da) > 1e-9 else 0)
    qb2 = qb + (db / np.linalg.norm(db) * ins if np.linalg.norm(db) > 1e-9 else 0)
    u = (pb - pa) / np.linalg.norm(pb - pa); u2 = (qb2 - qa2) / np.linalg.norm(qb2 - qa2)
    sc = np.linalg.norm(qb2 - qa2) / np.linalg.norm(pb - pa)
    ang = math.degrees(math.acos(max(-1, min(1, float(u @ u2)))))
    if not (0.75 <= sc <= 1.6) or ang > 35:
        return None
    ax = np.cross(u, u2); sa = np.linalg.norm(ax)
    if sa < 1e-9:
        R = np.eye(3)
    else:
        ax /= sa; th = math.radians(ang)
        K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
        R = np.eye(3) + math.sin(th) * K + (1 - math.cos(th)) * K @ K

    def f(X):
        Y = X - pa
        Y = Y + (sc - 1) * (Y @ u)[:, None] * u[None]
        return qa2 + Y @ R.T
    f.info = 'bridge 伸縮 %.2f 倍、轉 %.1f°' % (sc, ang)
    return f


def apply_map(g, own, loc, sel, f):
    done = {}
    for t in sel.tolist():
        pr = g.prims[own[t]]
        for c in range(3):
            key = (pr['pacc'], int(loc[t, c]))
            if key in done:
                continue
            done[key] = pr
    for (pa, vi), pr in done.items():
        W = pr['W']
        x = g.pos[pa][vi] @ W[:3, :3].T + W[:3, 3]
        y = f(x[None])[0]
        g.pos[pa][vi] = np.linalg.solve(W[:3, :3], y - W[:3, 3])
        g.dirty_pos.add(pa)


def apply_move(g, own, loc, sel, dv):
    done = set()
    for t in sel.tolist():
        pr = g.prims[own[t]]
        for c in range(3):
            key = (pr['pacc'], int(loc[t, c]))
            if key in done:
                continue
            done.add(key)
            g.pos[pr['pacc']][loc[t, c]] += np.linalg.solve(pr['W'][:3, :3], dv)
            g.dirty_pos.add(pr['pacc'])


def use_bridge(model, names):
    R = json.load(open(SR.RULES_PATH, encoding='utf-8'))
    pats = next(r for r in R['rules'] if r['id'] == 'R01')['threshold'].get('bridge', {}).get(model, [])
    return any(fnmatch.fnmatchcase(n, p) for n in names for p in pats)


def run(path, out, model, ins=0.003, dry=False, batch=False):
    eps, wl, gy = rules_for(model)
    g = CF.G(path)
    log = []
    T, own, loc, parts, seen, groups, intended = analyse(g, eps, wl, gy)
    n0 = len(groups)
    log.append('  懸空群 %d（故意 %d 個零件：%s）' % (n0, len(intended), sorted({parts[i]['name'] for i in intended})[:8]))
    for rnd in range(40):
        if not groups:
            break
        info = []
        for grp in groups:
            v = move_vec(parts, seen, grp, gy, ins)
            info.append((np.linalg.norm(v) if v is not None else 9, grp, v))
        info.sort(key=lambda x: x[0])
        L, grp, v = info[0]
        adjs = analyse.adj
        names = sorted({parts[i]['name'] for i in grp})
        log.append('  第 %d 輪 %s：移 %.1f mm %s' % (rnd + 1, names[:4], L * 1000, np.round(v, 4).tolist() if v is not None else None))
        if dry:
            for L2, grp2, v2 in info[1:]:
                log.append('    （待修）%s：%.1f mm' % (sorted({parts[i]['name'] for i in grp2})[:4], L2 * 1000))
            break
        # 一次只修最近的一群，然後重算支撐（鏈狀的零件：大腿先貼回身體，腳掌下一輪才有東西可以貼）
        sel = np.concatenate([parts[i]['sel'] for i in grp])
        # 有支撐的零件分團（接觸連通）→ 給 bridge 判斷「兩頭各一團」
        lab = np.full(len(parts), -1)
        cl = 0
        for i0 in seen:
            if lab[i0] >= 0:
                continue
            st = [i0]; lab[i0] = cl
            while st:
                k = st.pop()
                for m in adjs[k]:
                    if m in seen and lab[m] < 0:
                        lab[m] = cl; st.append(m)
            cl += 1
        bf = bridge_map(parts, seen, grp, lab, ins) if use_bridge(model, names) else None
        if bf is not None:
            apply_map(g, own, loc, sel, bf); log[-1] += '（' + bf.info + '）'
        elif v is not None:
            apply_move(g, own, loc, sel, v)
        if batch and len(info) > 1:
            # 場景（商店街）零件幾千個、每輪重算支撐要 1 分多鐘 → batch：這一輪其他懸空群也各自照最短向量貼回（彼此獨立的小東西，例：花攤的花）
            for L2, grp2, v2 in info[1:]:
                if v2 is not None:
                    apply_move(g, own, loc, np.concatenate([parts[i]['sel'] for i in grp2]), v2)
            log[-1] += '（batch：同輪另修 %d 群）' % (len(info) - 1)
        else:
            log.append('    !! 找不到支撐，跳過'); break
        T, own, loc, parts, seen, groups, intended = analyse(g, eps, wl, gy)
        log.append('    → 剩 %d 群' % len(groups))
    if not dry:
        g.save(out)
    return n0, len(groups), log


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest='cmd', required=True)
    c = sp.add_parser('check'); c.add_argument('src'); c.add_argument('--model')
    f = sp.add_parser('fix'); f.add_argument('src'); f.add_argument('dst'); f.add_argument('--model'); f.add_argument('--insert', type=float, default=0.003)
    f.add_argument('--batch', action='store_true', help='每輪所有懸空群一起修（場景用；怪物的腿這種鏈狀零件不要用）')
    a = ap.parse_args()
    model = a.model or model_of(a.src)
    if a.cmd == 'check':
        n0, n1, log = run(a.src, None, model, dry=True)
    else:
        n0, n1, log = run(a.src, a.dst, model, a.insert, batch=a.batch)
    print(os.path.basename(a.src), '懸空群 修前 %d → 修後 %d' % (n0, n1))
    print('\n'.join(log))


if __name__ == '__main__':
    main()
