exec(open('audit_furn.py',encoding='utf-8').read().split("SKIPMAT =")[0])
WOODM = {'wood','beam','floor','shut_brown','shut_green','shut_blue','shut_red','bark','woodend'}
TILE = {'wood':1.6,'beam':1.2,'bark':1.6,'woodend':0.6}
def ground_h(x, z, envT):
    # 往下打射線：env 中朝上三角形在 (x,z) 的最高點
    best = -9
    for T in envT:
        n, a = tri_normals(T); up = n[:, 1] > 0.5
        for t in T[up]:
            A, B, C = t
            v0 = B - A; v1 = C - A; p = np.array([x, 0, z]) - A
            d = v0[0]*v1[2]-v0[2]*v1[0]
            if abs(d) < 1e-12: continue
            u = (p[0]*v1[2]-p[2]*v1[0])/d; v = (v0[0]*p[2]-v0[2]*p[0])/d
            if u >= -1e-6 and v >= -1e-6 and u+v <= 1+1e-6:
                best = max(best, A[1] + u*v0[1] + v*v1[1])
    return best
SKIPMAT = {'warm_glow', 'win'}
res = {}
for g, B in GROUPS.items():
    if B is None:
        nmn = g.split(' ')[0]; mem = [p for p in parts if p['node'] == nmn]
        lo = np.min([p['lo'] for p in mem], 0); hi = np.max([p['hi'] for p in mem], 0); B = (lo[0], hi[0], lo[1], hi[1], lo[2], hi[2])
    else:
        mem = [p for p in parts if in_box(p['c'], B) and p['mat'] not in ENV_MATS and p['mat'] not in SKIPMAT and (p['hi'] - p['lo']).max() < 8]
    envT = [p['T'] for p in parts if p['mat'] in ENV_MATS and not (np.any(p['lo'] > np.array([B[1],B[3]+1,B[5]])+0.3) or np.any(p['hi'] < np.array([B[0],B[2]-1,B[4]])-0.3))]
    print('==', g, flush=True)
    # 落地零件：埋入/懸空
    for p in mem:
        if p['lo'][1] > 0.3 or p['mat'] in ('beam_end','wood_end'): continue
        V = p['T'].reshape(-1,3); low = V[V[:,1] < p['lo'][1] + 0.003]
        hs = [ground_h(x, z, envT) for x, _, z in np.unique(np.round(low[:, [0,1,2]],4),axis=0)[:8]]
        if hs: print(f"  floor-check #{p['id']} {p['mat']} lo_y {p['lo'][1]:.3f} support_y {min(hs):.3f}..{max(hs):.3f} -> sunk {max(hs)-p['lo'][1]:+.3f}")
    # UV
    for p in mem:
        if p['mat'] not in WOODM: continue
        T, U = p['T'], p['UV']; n, a3 = tri_normals(T)
        ua = np.abs(np.cross(np.c_[U[:,1]-U[:,0], np.zeros(len(U))], np.c_[U[:,2]-U[:,0], np.zeros(len(U))])[:,2])/2
        ok = a3 > 1e-6
        r = ua[ok]/a3[ok]*TILE.get(p['mat'],1.6)**2
        # 轉角連續：共邊、法線差 >30° 的三角形對
        key = {}
        for ti in range(len(T)):
            for e in ((0,1),(1,2),(2,0)):
                k = tuple(sorted([tuple(np.round(T[ti,e[0]],4)), tuple(np.round(T[ti,e[1]],4))]))
                key.setdefault(k, []).append((ti, e))
        jumps = []
        for k, L in key.items():
            for i in range(len(L)):
                for jx in range(i+1, len(L)):
                    (t1,e1),(t2,e2) = L[i], L[jx]
                    if np.dot(n[t1], n[t2]) > 0.866: continue
                    def uvat(t, pt):
                        ii = np.argmin(np.linalg.norm(T[t]-np.array(pt),axis=1)); return U[t,ii]
                    dd0 = uvat(t1,k[0])-uvat(t2,k[0]); dd1 = uvat(t1,k[1])-uvat(t2,k[1]); dd0 = dd0-np.round(dd0); dd1 = dd1-np.round(dd1); d = max(np.linalg.norm(dd0), np.linalg.norm(dd1))
                    jumps.append(d*TILE.get(p['mat'],1.6))
        jumps = np.array(jumps) if jumps else np.zeros(1)
        dims = p['hi']-p['lo']
        print(f"  uv #{p['id']} {p['mat']:6s} dims{np.round(dims,3).tolist()} stretch {r.min():.2f}..{r.max():.2f} med {np.median(r):.2f} | corner-edges {len(jumps)} jump>1cm {np.mean(jumps>0.01)*100:.0f}% max {jumps.max():.2f}m")
