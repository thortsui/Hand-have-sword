# -*- coding: utf-8 -*-
"""
cull_proc.py — 程式產生的場景（森林 forest2.js、城門 town.js buildGate、劇情室內 town.js 深夜慘劇／晨光鏡前）的可見性（V0.3.13，2026-12-15）
  紀錄：docs/experiments/CULL_HIDDEN_V0313.md「程式產生的場景」。glb 的商店街用 cull_hidden.py（Blender gpu ID 緩衝區）；這裡沒有 glb，
  幾何由 tests/cull-dump.js 在瀏覽器建出來匯出（<名>_d<畫質>.cull.json），在 DGX 用 Open3D（Embree）射線算。

【取樣點（鏡頭到得了的地方）】views(scene)：
  forest：自由模式 VR.lim＝85（index.html：|x|,|z| ≤ 85、鏡頭高固定 VR_EYE 1.58，不跟地形）＋VR 頭部 ±1.5 m → x,z ∈ [−86.5, 86.5]，高 0.9／1.58／2.2
  gate ：城門只在劇情森林出現（stEnv：gate.root.visible＝forest && STORY.on）；第四幕 stBattleTick 限制 x∈[−9,9]、z∈[−14,1.2]，其他幕鎖在 (0,0)／(0,−2.5)／(0,−3)，
         第三人稱鏡頭 (1.3,1.85,2.0)、(−1.9,1.9,−3.6)、(1.3,1.7,1.2) 都在裡面 → 加 VR ±1.5 m：x∈[−10.5,10.5]、z∈[−15.5,2.7]，高 0.9～2.2（每 0.5 m）
  story：深夜慘劇 spot (200,−59.4)、晨光鏡前 (240,−60)（town.js spots、index.html stView 鎖 x,z）＋VR ±1.5 m、高 0.9～2.2（每 0.25 m）
【可見（seen）】FORMAT.md 第 4 節的保守規則，但樣本點全部往重心內縮 1%：重心＋3 頂點＋3 邊中點 共 7 點（只有邊線碰到別的面＝面積 0，不算看得到）；任一點從任一取樣點沒被擋 → seen。
  遮擋物＝opaque（不透明、會寫深度、沒有 alphaTest、不是風吹的樹／草）；單面材質從背面看不算 seen、也不擋（射線穿過去再找下一個）。
  森林取樣點太多（2.3 萬）→ 每個樣本點只對「各方位最近的取樣點」打射線（距離 1.5～48 m、12 個方位、3 種高度），一圈一圈往外，看到就停。
  InstancedMesh（gid 相同）：每個實例各算；「每個實例都看不到」的三角形才能從共用幾何刪。
【輸出】<名>_d<畫質>.vis.npz：seen（bool，m＋1，seen[0] 不用，跟 cull_hidden.py 同格式）、done（取樣點編號）；<名>_d<畫質>.hidden.json：每個 gid 看不到的三角形編號＋來源＋分類
用法（DGX 容器裡，/work）：python cull_proc.py <名>_d<畫質>.cull.json [...]
      檢查（純 numpy，筆電也行）：python cull_proc.py check <改之前.cull.json> <改之後.cull.json> [...]（改之前的 .vis.npz 要在同一個資料夾）
"""
import sys, json, base64, time, math, os
import numpy as np

EPS = 1e-3


def load(path):
    d = json.load(open(path, encoding='utf-8'))
    T, own = [], []
    for k, p in enumerate(d['parts']):
        t = np.frombuffer(base64.b64decode(p['b64']), np.float32).reshape(-1, 3, 3).astype(np.float64)
        if p.get('flip'):
            t = t[:, ::-1]
        T.append(t); own.append(np.full(len(t), k, np.int64))
    return d, np.concatenate(T), np.concatenate(own)


def views(scene):
    if scene == 'forest':
        g = np.arange(-86.5, 86.5 + 1e-6, 1.0)
        return dict(grid=(g, g, np.array([0.9, 1.58, 2.2])))
    if scene == 'gate':
        xs = np.arange(-10.5, 10.5 + 1e-6, 0.5); zs = np.arange(-15.5, 2.7 + 1e-6, 0.5); ys = np.array([0.9, 1.3, 1.58, 1.9, 2.2])
        P = np.array([[x, y, z] for x in xs for z in zs for y in ys] + [[1.3, 1.85, 2.0], [-1.9, 1.9, -3.6], [1.3, 1.7, 1.2]])
        return dict(pts=P)
    P = []
    for cx, cz in ((200, -59.4), (240, -60)):
        for x in np.arange(-1.5, 1.5 + 1e-6, 0.25):
            for z in np.arange(-1.5, 1.5 + 1e-6, 0.25):
                for y in (0.9, 1.2, 1.4, 1.58, 1.8, 2.0, 2.2):
                    P.append([cx + x, y, cz + z])
    return dict(pts=np.array(P))


def samples(T):
    c = T.mean(1, keepdims=True)
    R = np.roll(T, -1, 1)
    M = (T + R) / 2
    S = np.concatenate([c, T + (c - T) * 0.01, M + (c - M) * 0.01], 1)   # (m,7,3)：重心＋頂點、邊中點都往重心內縮 1%（剛好落在別的面上的邊線不算：面積 0，坑 P1）
    return S


class Rays:
    def __init__(s, T, occ, single):
        import open3d as o3d
        s.o3d = o3d
        s.idx = np.nonzero(occ)[0]
        V = T[s.idx].reshape(-1, 3).astype(np.float32)
        F = np.arange(len(V), dtype=np.uint32).reshape(-1, 3)
        s.sc = o3d.t.geometry.RaycastingScene(); s.sc.add_triangles(o3d.core.Tensor(V), o3d.core.Tensor(F))
        n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        s.N = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-20)
        s.single = single

    def first(s, O, D, L, target):
        """O→O+D*L（D 單位向量）：沒被擋（打到的第一個「會擋」的三角形在終點前 1 mm 以外、或就是 target 自己）→ True"""
        ok = np.zeros(len(O), bool); act = np.arange(len(O)); o = O.copy(); rem = L.copy()
        for it in range(12):
            if not len(act):
                break
            r = np.concatenate([o[act], D[act]], 1).astype(np.float32)
            res = s.sc.cast_rays(s.o3d.core.Tensor(r))
            th = res['t_hit'].numpy().astype(np.float64); pid = res['primitive_ids'].numpy().astype(np.int64)
            hit = np.isfinite(th) & (th < rem[act] - EPS)
            ok[act[~hit]] = True
            a2 = act[hit]; g = s.idx[pid[hit]]
            mine = g == target[a2]
            ok[a2[mine]] = True
            # 單面、從背面打到 → 不擋，從打到的點往前 0.5 mm 再找
            back = ~mine & s.single[g] & (np.einsum('ij,ij->i', s.N[g], D[a2]) > 0)
            nxt = a2[back]; adv = th[hit][back] + 5e-4
            o[nxt] = o[nxt] + D[nxt] * adv[:, None]; rem[nxt] = rem[nxt] - adv
            act = nxt
        return ok


def run(path):
    t0 = time.time()
    d, T, own = load(path)
    parts = d['parts']; scene = d['scene']
    m = len(T)
    opaque = np.array([p['opaque'] for p in parts])[own]
    single = np.array([p['side'] != 2 for p in parts])[own]
    backside = np.array([p['side'] == 1 for p in parts])[own]
    cand = opaque.copy()
    R = Rays(T, opaque, single)
    S = samples(T)
    N = R.N
    V = views(scene)
    seen = np.zeros(m, bool)
    seen[~cand] = True        # 不是候選（透明／風吹／雙面草卡…）的一律保留
    todo = np.nonzero(~seen)[0]
    nray = 0
    def test(ids, E):   # 成對：ids[i] 這個三角形 從 E[i] 看
        nonlocal nray
        for k in range(S.shape[1]):
            keep = ~seen[ids]; ids = ids[keep]; E = E[keep]
            if not len(ids):
                return
            P = S[ids, k]
            v = P - E; L = np.linalg.norm(v, axis=1); D = v / np.maximum(L, 1e-12)[:, None]
            dn = np.einsum('ij,ij->i', N[ids], D)
            face = np.where(single[ids], np.where(backside[ids], dn > 0, dn < 0), np.abs(dn) > 1e-9)   # 從正面看（雙面：不是剛好側著）
            sel = face & (L > 0.1 + EPS)
            if not sel.any():
                continue
            ii = ids[sel]
            ok = R.first(E[sel], D[sel], L[sel] - EPS, ii)
            nray += int(sel.sum())
            seen[ii[ok]] = True
    if 'pts' in V:
        P = V['pts']; npts = len(P); B = max(1, 4000000 // max(len(todo), 1))
        for j in range(0, npts, B):
            ids = todo[~seen[todo]]
            if not len(ids):
                break
            Pc = P[j:j + B]
            test(np.repeat(ids, len(Pc)), np.tile(Pc, (len(ids), 1)))
        print('  看得到 %d/%d（候選 %d）%.0f 秒' % (int(seen.sum()), m, int(cand.sum()), time.time() - t0), flush=True)
    else:
        gx, gz, ys = V['grid']; lo, hi = gx[0], gx[-1]
        npts = len(gx) * len(gz) * len(ys)
        C = T.mean(1)
        for r in [1.5, 3, 6, 12, 24, 48]:
            for a in range(12):
                an = a * math.pi / 6 + (0.26 if r in (3, 12, 48) else 0)
                for y in ys:
                    ids = todo[~seen[todo]]
                    E = np.stack([np.clip(np.round(C[ids, 0] + r * math.cos(an)), lo, hi), np.full(len(ids), y), np.clip(np.round(C[ids, 2] + r * math.sin(an)), lo, hi)], 1)
                    test(ids, E)
            print('  環 %.1f m：看得到 %d/%d（候選 %d）%.0f 秒' % (r, int(seen.sum()), m, int(cand.sum()), time.time() - t0), flush=True)
    base = os.path.splitext(os.path.splitext(path)[0])[0]
    np.savez_compressed(base + '.vis.npz', seen=np.concatenate([[False], seen]), done=np.arange(npts, dtype=np.int64))
    # 每個 gid：每個實例都看不到的三角形
    gid = np.array([p['gid'] for p in parts]); ginfo = {}
    start = np.zeros(len(parts) + 1, np.int64); np.add.at(start, own + 1, 1); start = np.cumsum(start)
    for k, p in enumerate(parts):
        s_ = seen[start[k]:start[k + 1]]
        g = p['gid']
        if g not in ginfo:
            ginfo[g] = dict(name=p['name'], src=p['src'], inst=0, tris=len(s_), opaque=p['opaque'], side=p['side'], cast=p['cast'], hid=np.ones(len(s_), bool), first=k)
        ginfo[g]['inst'] += 1; ginfo[g]['hid'] &= ~s_
    out = []
    for g, v in sorted(ginfo.items()):
        h = np.nonzero(v['hid'])[0]
        k = v['first']; t = T[start[k]:start[k + 1]]; n = N[start[k]:start[k + 1]]
        cls = {}
        for i in h:
            nn = n[i]; ax = int(np.argmax(np.abs(nn))); key = '%s%s' % ('+-'[int(nn[ax] < 0)], 'xyz'[ax])
            if t[i][:, 1].max() <= 0.0005:
                key += '/地下'
            cls[key] = cls.get(key, 0) + 1
        out.append(dict(gid=int(g), name=v['name'], src=v['src'], inst=v['inst'], tris=v['tris'], hidden=h.tolist(), cls=cls, opaque=v['opaque'], side=v['side'], cast=v['cast']))
    json.dump(dict(scene=scene, detail=d['detail'], tris=m, cand=int(cand.sum()), seen=int(seen.sum()), npts=npts, rays=nray, sec=round(time.time() - t0, 1), gids=out),
              open(base + '.hidden.json', 'w', encoding='utf-8'), ensure_ascii=False)
    hid_g = sum(len(x['hidden']) * x['inst'] for x in out)
    print('%s：三角形 %d、候選 %d、看得到 %d（%.1f%%）、可刪（每個實例都看不到）%d、取樣點 %d、射線 %.1f M、%.1f 秒'
          % (os.path.basename(base), m, int(cand.sum()), int(seen.sum()), 100 * seen.mean(), hid_g, npts, nray / 1e6, time.time() - t0), flush=True)


def check(orig, new):
    """執行期規則（fx3d/cullfaces.js）刪掉的三角形，必須全部是射線算出來「看不到」的（orig＝改之前的匯出、它的 .vis.npz；new＝改之後的匯出，含 removed）"""
    d0, T0, _ = load(orig)
    base = os.path.splitext(os.path.splitext(orig)[0])[0]
    seen = np.load(base + '.vis.npz')['seen'][1:]
    d1 = json.load(open(new, encoding='utf-8'))
    Rm = np.frombuffer(base64.b64decode(d1.get('removed', '')), np.float32).reshape(-1, 3, 3).astype(np.float64)
    m1 = sum(len(base64.b64decode(p['b64'])) // 36 for p in d1['parts'])
    key = lambda T: [tuple(sorted(tuple(np.round(v, 3)) for v in t)) for t in T]
    idx = {}
    for i, k in enumerate(key(T0)):
        idx.setdefault(k, []).append(i)
    bad = miss = 0; badl = []
    for k in key(Rm):
        L = idx.get(k)
        if not L:
            miss += 1; continue
        if all(seen[i] for i in L):
            bad += 1; badl.append(k)
    print('%s → %s：改之前 %d、改之後 %d 三角形（刪 %d，規則記錄 %d）；射線看得到卻被刪 %d、對不到原三角形 %d'
          % (os.path.basename(orig), os.path.basename(new), len(T0), m1, len(T0) - m1, len(Rm), bad, miss))
    for k in badl[:5]:
        print('   !!', k)
    return bad + miss


if __name__ == '__main__':
    if sys.argv[1] == 'check':
        sys.exit(1 if sum(check(a, b) for a, b in zip(sys.argv[2::2], sys.argv[3::2])) else 0)
    for p in sys.argv[1:]:
        run(p)
