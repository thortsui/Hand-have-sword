# 家具／木製道具審查：拆零件、懸空/接觸、埋入、UV 拉伸、轉角 UV 連續、板件是否整塊
import sys, json, math
import numpy as np
sys.path.insert(0, r'D:/Documents/ThorWorkSpace/MR Sword game/assets/models/src_scene')
import fix_wood as fw
GLB = sys.argv[1] if len(sys.argv) > 1 else r'D:/Documents/ThorWorkSpace/MR Sword game/assets/models/street/street.glb'
j, b = fw.load_glb(GLB)
mats = [m['name'] for m in j['materials']]
nm = fw.node_mats(j)
parts = []   # dict(node, mat, P(world tris Nx3x3), UV(Nx3x2))
for mi, mesh in enumerate(j['meshes']):
    if mi not in nm: continue
    for (nname, W) in nm[mi]:
        if nname.startswith('tree_'): continue
        # weld across primitives of the same mesh
        allP = []; allUV = []; allM = []
        for prim in mesh['primitives']:
            P, _, _ = fw.acc_view(j, b, prim['attributes']['POSITION'])
            UV, _, _ = fw.acc_view(j, b, prim['attributes']['TEXCOORD_0']) if 'TEXCOORD_0' in prim['attributes'] else (np.zeros((len(P), 2)), 0, 0)
            I, _, _ = fw.acc_view(j, b, prim['indices']); I = I.reshape(-1, 3).astype(np.int64)
            Pw = (W[:3, :3] @ P.astype(np.float64).T).T + W[:3, 3]
            allP.append(Pw[I]); allUV.append(UV.astype(np.float64)[I]); allM += [mats[prim['material']]] * len(I)
        T = np.concatenate(allP); U = np.concatenate(allUV); M = np.array(allM)
        mid = np.unique(M, return_inverse=True)[1]
        key = np.round(T.reshape(-1, 3) / 1e-4).astype(np.int64)
        key = np.concatenate([key, np.repeat(mid, 3)[:, None]], 1)
        _, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.reshape(-1, 3)
        uf = fw.UF(inv.max() + 1)
        for a, c, d in inv:
            uf.u(a, c); uf.u(a, d)
        root = np.array([uf.f(a) for a in inv[:, 0]])
        for r in np.unique(root):
            sel = root == r
            mm = M[sel]
            vals, cnt = np.unique(mm, return_counts=True)
            parts.append(dict(node=nname, mat=vals[cnt.argmax()], mats=sorted(set(mm)), T=T[sel], UV=U[sel]))
for i, p in enumerate(parts):
    V = p['T'].reshape(-1, 3)
    p['id'] = i; p['lo'] = V.min(0); p['hi'] = V.max(0); p['c'] = V.mean(0)
print('parts', len(parts), file=sys.stderr)

def tri_normals(T):
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); a = np.linalg.norm(n, axis=1)
    return n / np.maximum(a, 1e-12)[:, None], a / 2

def samples(p):
    T = p['T']
    pts = [T.reshape(-1, 3), T.mean(1), (T[:, 0] + T[:, 1]) / 2, (T[:, 1] + T[:, 2]) / 2, (T[:, 2] + T[:, 0]) / 2]
    return np.unique(np.round(np.concatenate(pts), 5), axis=0)

def sdist(pts, q):
    """點到零件 q（凸體近似）的帶號距離：凸包平面＋AABB 取最大"""
    T = q['T']; n, a = tri_normals(T); ok = a > 1e-8
    n = n[ok]; d = (n * T[ok, 0]).sum(1)
    s1 = (pts @ n.T - d).max(1) if len(n) else np.full(len(pts), 1e9)
    s2 = np.maximum(q['lo'] - pts, pts - q['hi']).max(1)
    return np.maximum(s1, s2)

def pt_tri(P, T):
    """點 P(n,3) 到三角形 T(m,3,3) 的最近距離（取近似：平面距離若投影在三角形內，否則到三邊的距離）"""
    A, B, C = T[:, 0], T[:, 1], T[:, 2]
    best = np.full(len(P), 1e9)
    for s in range(0, len(T), 400):
        a, b_, c = A[s:s+400], B[s:s+400], C[s:s+400]
        n = np.cross(b_ - a, c - a); nn = np.linalg.norm(n, axis=1); ok = nn > 1e-12
        a, b_, c, n = a[ok], b_[ok], c[ok], n[ok] / nn[ok, None]
        d = ((P[:, None, :] - a[None]) * n[None]).sum(2)
        Q = P[:, None, :] - d[..., None] * n[None]
        def side(u, v):
            return (np.cross(v - u, Q - u[None]) * n[None]).sum(2)
        inside = (side(a, b_) >= -1e-9) & (side(b_, c) >= -1e-9) & (side(c, a) >= -1e-9)
        dd = np.where(inside, np.abs(d), 1e9)
        for u, v in ((a, b_), (b_, c), (c, a)):
            e = v - u; L2 = (e * e).sum(1)
            t = np.clip(((P[:, None, :] - u[None]) * e[None]).sum(2) / np.maximum(L2, 1e-12)[None], 0, 1)
            R = u[None] + t[..., None] * e[None]
            dd = np.minimum(dd, np.linalg.norm(P[:, None, :] - R, axis=2))
        best = np.minimum(best, dd.min(1))
    return best

def seg_tri_hit(p, q):
    """p 的邊是否穿過 q 的三角形"""
    T = p['T']; E = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    E = np.unique(np.round(E, 5), axis=0)
    Q = q['T']; a, b_, c = Q[:, 0], Q[:, 1], Q[:, 2]
    n = np.cross(b_ - a, c - a)
    d0 = ((E[:, 0][:, None] - a[None]) * n[None]).sum(2); d1 = ((E[:, 1][:, None] - a[None]) * n[None]).sum(2)
    cross = (d0 * d1) < 0
    if not cross.any(): return False
    t = d0 / np.where(d0 - d1 == 0, 1e-12, d0 - d1)
    X = E[:, 0][:, None] + t[..., None] * (E[:, 1] - E[:, 0])[:, None]
    def side(u, v): return (np.cross(v - u, X - u[None]) * n[None]).sum(2)
    ins = (side(a, b_) >= 0) & (side(b_, c) >= 0) & (side(c, a) >= 0)
    return bool((cross & ins).any())

def contact(p, q, tol=0.005):
    if np.any(p['lo'] - tol > q['hi']) or np.any(q['lo'] - tol > p['hi']): return 1e9
    d = min(pt_tri(samples(p), q['T']).min(), pt_tri(samples(q), p['T']).min())
    if d <= tol: return d
    if seg_tri_hit(p, q) or seg_tri_hit(q, p): return 0.0
    # 完全包在裡面（小物件埋進大零件）
    if (sdist(samples(p), q) < 0).all() or (sdist(samples(q), p) < 0).all(): return -0.001
    return d

ENV_MATS = {'ground', 'cobble', 'pave', 'curb', 'floor', 'stone', 'stone_grey', 'stone_trim', 'stone_step', 'interior', 'brick'} | {m for m in mats if m.startswith('plaster')}

GROUPS = {
 # 名稱: (xmin,xmax,ymin,ymax,zmin,zmax)
 'tavern_table+benches (street_*)': (99.35, 101.45, -0.01, 0.95, -4.25, -2.45),
 'tavern_barrels (street_*)': (94.8, 98.0, 0.0, 1.1, -4.45, -3.55),
 'blacksmith_barrel (street_*)': (51.4, 52.2, -0.01, 0.9, -3.9, -3.1),
 'bakery_shelf+bread (street_0)': (-0.1, 3.0, 0.8, 1.2, -4.55, -4.05),
 'bakery_bench+sack (street_0)': (-3.35, -2.7, -0.01, 0.85, -4.5, -4.0),
 'oven_firewood (street_0)': (1.7, 2.5, 0.0, 0.5, -3.85, -3.15),
 'flower_stall (node)': None,
 'crate (node)': None,
 'crafter_shelves+goods (street_4)': (76.75, 83.25, 0.9, 2.3, -7.55, -7.1),
 'crafter_counter (street_4)': (78.2, 81.8, 0.1, 1.3, -4.95, -3.9),
 'crafter_workbench (street_4)': (76.65, 78.05, 0.1, 1.15, -6.95, -6.05),
 'cottage_table+chairs (street_*)': (159.95, 161.65, 0.3, 1.45, -8.95, -6.75),
 'cottage_wallshelves (street_*)': (161.35, 162.85, 1.0, 1.9, -10.65, -10.3),
 'fruit_stand_crates (street_*)': (-9.15, -5.55, -0.01, 1.2, 4.45, 5.25),
 'cafe_tables+chairs (street_*)': (42.1, 45.9, 0.0, 1.1, 3.75, 4.45),
}
def in_box(c, B): return B[0] <= c[0] <= B[1] and B[2] <= c[1] <= B[3] and B[4] <= c[2] <= B[5]

SKIPMAT = {'warm_glow', 'win'}
out = {}
for g, B in GROUPS.items():
    if B is None:
        nmn = g.split(' ')[0]
        mem = [p for p in parts if p['node'] == nmn]
        lo = np.min([p['lo'] for p in mem], 0); hi = np.max([p['hi'] for p in mem], 0)
        B = (lo[0], hi[0], lo[1], hi[1], lo[2], hi[2])
    else:
        mem = [p for p in parts if in_box(p['c'], B) and p['mat'] not in ENV_MATS and p['mat'] not in SKIPMAT and (p['hi'] - p['lo']).max() < 8]
    ids = {p['id'] for p in mem}
    Bx = np.array(B, float); Bx[[0, 2, 4]] -= 0.3; Bx[[1, 3, 5]] += 0.3
    env = [p for p in parts if p['id'] not in ids and not (np.any(p['lo'] > Bx[[1, 3, 5]]) or np.any(p['hi'] < Bx[[0, 2, 4]]))]
    # 接觸圖
    adj = {p['id']: set() for p in mem}; touch_env = {}
    info = []
    for p in mem:
        best = (1e9, None)
        for q in mem + env:
            if q['id'] == p['id']: continue
            d = contact(p, q)
            if d <= 0.005:
                if q['id'] in ids: adj[p['id']].add(q['id'])
                else: touch_env.setdefault(p['id'], []).append(q['mat'])
            if d < best[0]: best = (d, q)
        info.append((p, best))
    # 從碰到環境的零件出發 BFS
    seen = set(touch_env); st = list(seen)
    while st:
        x = st.pop()
        for y in adj[x]:
            if y not in seen: seen.add(y); st.append(y)
    rows = []
    for p, (d, q) in info:
        dims = (p['hi'] - p['lo'])
        # 下方支撐間隙：零件最低點正下方的最近表面
        rows.append(dict(id=p['id'], mat=p['mat'], lo=[round(float(v), 3) for v in p['lo']], hi=[round(float(v), 3) for v in p['hi']],
                         dims=[round(float(v), 3) for v in dims], tris=len(p['T']),
                         contacts_in=len(adj[p['id']]), contacts_env=sorted(set(touch_env.get(p['id'], []))),
                         grounded=p['id'] in seen, nearest=round(float(d), 4), nearest_mat=q['mat'] if q else None))
    out[g] = dict(box=[round(float(v), 2) for v in B], parts=rows)
json.dump(out, open(sys.argv[2] if len(sys.argv) > 2 else 'furn.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
for g, v in out.items():
    fl = [r for r in v['parts'] if not r['grounded']]
    print(f"== {g}: parts {len(v['parts'])}, floating(not connected to env) {len(fl)}")
    for r in v['parts']:
        flag = '' if r['grounded'] else '  <<< FLOAT'
        print(f"  #{r['id']} {r['mat']:12s} lo{r['lo']} dims{r['dims']} in{r['contacts_in']} env{r['contacts_env']} near {r['nearest']}({r['nearest_mat']}){flag}")
