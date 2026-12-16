# -*- coding: utf-8 -*-
"""
street_float_fix_v0316.py — 商店街懸空零件貼回牆面（V0.3.16 資產修正，2026-12-16）

【為什麼】MODEL_AUDIT_V0316 第 7 項：street／street_u 的窗飾 hd_decor_q 離牆 6 mm（8／13 處），
  動漫 street_ac_l 3 處、street_ac_m 15 處（street_0/1/4_q，5～30 mm）。違反場景寫實規則「不懸空」。
【判斷】跟 tools/model_audit.py 完全同一套：scene_realism.py 的 glb_meshes(leaf=True) → parts_from_meshes → r01_floating
  （錨點＝地面材質＋水平面積最大的零件，接觸＝精確三角形距離 ≤ 5 mm），只修「真懸空」群（葉片、發光體不動）。
  float_fix.py 的判斷（逐節點分零件、錨點＝最大接觸團）在商店街找不到這些群，所以這裡另寫。
【修法】每群：在群和附近（±0.5 m）有支撐的三角形上密取樣，找最短向量 v（float_fix.closest_pts，精確點－三角形距離），
  整群剛體平移 v 方向「間隙＋插入 3 mm」→ 確實插進牆裡（只能插入／相交，不會跟牆面共面）。
  只改 POSITION 頂點（局部座標＝世界位移乘節點矩陣的反矩陣；KHR_mesh_quantization 的 int16 照原格式寫回，min／max 重算，
  coplanar_fix.G.save），節點、材質、貼圖、擴充、其他位元組一律不動 → 不用經過 Blender 匯出，也不會掉材質。
【用法】python -X utf8 tools/street_float_fix_v0316.py <in.glb> <out.glb> [--insert 0.003]
"""
import os, sys, json, argparse, time
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'assets', 'models', 'src_scene'))
import scene_realism as SR  # noqa: E402
import coplanar_fix as CF  # noqa: E402
import float_fix as FF  # noqa: E402


def floating(path):
    """回傳 (parts, seen, 真懸空群 list[list[part idx]])；跟 SR.r01_floating 同一套"""
    meshes, j, b = SR.glb_meshes(path, leaf=True)
    parts = SR.parts_from_meshes(meshes)
    rules = json.load(open(SR.RULES_PATH, encoding='utf-8'))
    C = SR.Ctx(parts, rules)
    eps = C.th('R01')['eps_m']
    adj = SR.contacts(parts, eps)
    anc = set(i for i, p in enumerate(parts) if SR.match(p['mat'], C.R['ground_materials']))
    areas = [float((np.abs(SR.tri_normals(p['tris'])[0][:, 1]) * SR.tri_normals(p['tris'])[1]).sum()) for p in parts]
    anc.add(int(np.argmax(areas)))
    seen = set(anc); st = list(anc)
    while st:
        i = st.pop()
        for k in adj[i]:
            if k not in seen:
                seen.add(k); st.append(k)
    groups, gs = [], set()
    for i in range(len(parts)):
        if i in seen or i in gs:
            continue
        g, st = [], [i]; gs.add(i)
        while st:
            k = st.pop(); g.append(k)
            for m in adj[k]:
                if m not in gs and m not in seen:
                    gs.add(m); st.append(m)
        mats = {parts[x]['mat'] for x in g}
        if all(SR.match(m, C.R['foliage_materials']) for m in mats) or all(SR.match(m, C.R['glow_materials']) for m in mats):
            continue
        groups.append(g)
    return parts, seen, groups


def fix_once(src, dst, ins):
    parts, seen, groups = floating(src)
    log = ['%s：真懸空群 %d' % (os.path.basename(src), len(groups))]
    if not groups:
        if src != dst:
            open(dst, 'wb').write(open(src, 'rb').read())
        return 0, log
    lo = np.array([p['lo'] for p in parts]); hi = np.array([p['hi'] for p in parts])
    g = CF.G(src)
    for grp in groups:
        TG = np.concatenate([parts[i]['tris'] for i in grp])
        glo, ghi = TG.reshape(-1, 3).min(0), TG.reshape(-1, 3).max(0)
        near = [k for k in np.nonzero(np.all(lo <= ghi + 0.5, 1) & np.all(hi >= glo - 0.5, 1))[0] if k in seen]
        p, q = FF.closest_pts(TG, np.concatenate([parts[k]['tris'] for k in near]))
        v = q - p; L = float(np.linalg.norm(v))
        dv = v / L * (L + ins)
        # 群的頂點（世界座標焊接鍵）→ 對應 (primitive, 局部頂點)
        keys = {tuple(x) for x in np.round(TG.reshape(-1, 3) / SR.WELD).astype(np.int64)}
        leaves = {parts[i]['leaf'] for i in grp}; mats = {parts[i]['mat'] for i in grp}
        moved = 0; done = set()
        for pr in g.prims:
            if pr['name'] not in leaves or SR.base_mat(pr['mat']) not in mats:
                continue
            W = pr['W']; P = g.pos[pr['pacc']] @ W[:3, :3].T + W[:3, 3]
            used = np.unique(pr['I'])
            K = np.round(P[used] / SR.WELD).astype(np.int64)
            sel = used[np.array([tuple(k) in keys for k in K], bool)]
            sel = np.array([s for s in sel if (pr['pacc'], int(s)) not in done], np.int64)
            if not len(sel):
                continue
            done |= {(pr['pacc'], int(s)) for s in sel}
            g.pos[pr['pacc']][sel] += np.linalg.solve(W[:3, :3], dv)
            g.dirty_pos.add(pr['pacc']); moved += len(sel)
        log.append('  %s 中心 %s 間隙 %.1f mm → 移 %.1f mm %s，頂點 %d' % (sorted(leaves), np.round((glo + ghi) / 2, 3).tolist(), L * 1000, (L + ins) * 1000, np.round(dv, 4).tolist(), moved))
    want = {pa: g.pos[pa].copy() for pa in g.dirty_pos}
    g.save(dst)
    # 量化寫回檢查：int16 會四捨五入到格點、超出 ±1 會被夾住 → 量世界座標誤差
    g2 = CF.G(dst); err = 0.0
    for pr in g2.prims:
        if pr['pacc'] in want:
            d = (g2.pos[pr['pacc']] - want[pr['pacc']]) @ pr['W'][:3, :3].T
            err = max(err, float(np.abs(d).max()))
    log.append('  寫回後最大誤差 %.2f mm（int16 量化格點）' % (err * 1000))
    return len(groups), log


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('dst'); ap.add_argument('--insert', type=float, default=0.003)
    a = ap.parse_args()
    t0 = time.time(); cur = a.src
    for rnd in range(3):     # 修完再查；還有（例：貼回後露出別群）就再修，最多 3 輪
        n, log = fix_once(cur, a.dst, a.insert)
        print('\n'.join(log), flush=True)
        if n == 0:
            break
        cur = a.dst
    n, _ = (0, None) if n == 0 else fix_once(a.dst, a.dst, a.insert)
    print('完成：剩 %d 群，%.0f 秒' % (n, time.time() - t0))


if __name__ == '__main__':
    main()
