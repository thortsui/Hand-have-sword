# -*- coding: utf-8 -*-
# 左右對稱檢查／對稱化。
#   sil-deform 只在一個斜的參考視角（例 jiangshi yaw 41°、knight、mole）算位移，原本左右對稱的怪物變形後會一邊大一邊小、看起來歪一邊（扭曲）。
#   檢查：原模型每個頂點找鏡像（x→−x）的配對頂點（距離 < 0.4% 身高才算），新模型量 |v − 鏡像(配對)| → 平均、P95（% 身高）。
#   對稱化（--fix）：每個頂點的位移取「自己」和「鏡像位置最近頂點（≤1.5% 身高）的鏡像位移」的平均（法線從原法線依周圍面的轉動量轉過去），找不到的（盾、劍這種單邊零件）維持原位移。
# 用法：python symmetry.py <原模型> <新模型> [--fix <輸出>]
import os, sys
import numpy as np
from scipy.spatial import cKDTree
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'sil-deform', 'src'))
from gltfio import Gltf


def load(g):
    W = g.node_world(); rec = []; P = []; N = []; T = []
    for i, n in enumerate(g.j['nodes']):
        if 'mesh' not in n: continue
        for p in g.j['meshes'][n['mesh']]['primitives']:
            X = g.read(p['attributes']['POSITION']); Pw = (np.c_[X, np.ones(len(X))] @ W[i].T)[:, :3]
            Nn = g.read(p['attributes']['NORMAL']) @ W[i][:3, :3].T if 'NORMAL' in p['attributes'] else np.zeros_like(Pw)
            off = sum(len(q) for q in P)
            idx = g.read(p['indices']).ravel().astype(np.int64) if 'indices' in p else np.arange(len(X))
            rec.append((i, p, off, len(X))); P.append(Pw); N.append(Nn); T.append(idx.reshape(-1, 3) + off)
    load.T = np.vstack(T)
    return W, rec, np.vstack(P), np.vstack(N)


def vnormal_rot(P0, P1, N0, T):
    """新法線＝把原法線轉一個角度：這個角度＝頂點周圍三角形（面積加權）的平均法線，從原模型轉到新模型的最小旋轉。
    （低多邊形每面頂點分開，不能拿鏡像最近頂點的法線來平均，可能是別的面的）"""
    def acc(P):
        fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]); A = np.zeros_like(P)
        for k in range(3): np.add.at(A, T[:, k], fn)
        return A / (np.linalg.norm(A, axis=1, keepdims=True) + 1e-12)
    a, b = acc(P0), acc(P1); v = np.cross(a, b); c = (a * b).sum(1); out = N0.copy()
    for i in range(len(N0)):
        if np.linalg.norm(a[i]) < 0.5 or c[i] < -0.99: continue
        vx = np.array([[0, -v[i, 2], v[i, 1]], [v[i, 2], 0, -v[i, 0]], [-v[i, 1], v[i, 0], 0]])
        R = np.eye(3) + vx + vx @ vx / (1 + c[i]); out[i] = R @ N0[i]
    return out / (np.linalg.norm(out, axis=1, keepdims=True) + 1e-12)


def run(orig, new, out=None):
    go, gn = Gltf(orig), Gltf(new)
    W, rec, P0, N0 = load(go); T = load.T; _, _, P1, N1 = load(gn)
    H = np.ptp(P0[:, 1]); Mx = np.array([-1.0, 1, 1])
    d, pi = cKDTree(P0).query(P0 * Mx); ok = d < 0.004 * H
    asym = np.linalg.norm(P1[ok] - P1[pi[ok]] * Mx, axis=1) / H * 100
    asym0 = np.linalg.norm(P0[ok] - P0[pi[ok]] * Mx, axis=1) / H * 100
    rep = dict(pair=float(ok.mean()), mean=float(asym.mean()), p95=float(np.percentile(asym, 95)), mean0=float(asym0.mean()), p95_0=float(np.percentile(asym0, 95)))
    if out:
        # 位移場對稱化：每個頂點找「鏡像位置」最近的原頂點（≤ 1.5% 身高；雕刻的岩石、果凍不會剛好有鏡像頂點，所以不要求完全配對），
        # 位移取平均；法線用 vnormal_rot 從原法線轉過去。找不到的（盾、劍這種單邊零件）維持原位移。
        D = P1 - P0; Ds = D.copy(); Ns = N1.copy()
        d2, q = cKDTree(P0).query(P0 * Mx); ok2 = d2 < 0.015 * H
        Ds[ok2] = (D[ok2] + D[q[ok2]] * Mx) / 2
        rep['fixed'] = float(ok2.mean())
        Pn = P0 + Ds; Ns = vnormal_rot(P0, Pn, N0, T)
        # 著地：最低點跟原本一樣（對稱化可能改變最低點）
        Pn[:, 1] += P0[:, 1].min() - Pn[:, 1].min()
        for i, p, off, n in rec:
            Wi = np.linalg.inv(W[i]); gn.write(p['attributes']['POSITION'], (np.c_[Pn[off:off + n], np.ones(n)] @ Wi.T)[:, :3])
            if 'NORMAL' in p['attributes']:
                nl = Ns[off:off + n] @ np.linalg.inv(W[i][:3, :3]).T; nl /= np.linalg.norm(nl, axis=1, keepdims=True) + 1e-12; gn.write(p['attributes']['NORMAL'], nl)
        os.makedirs(os.path.dirname(out), exist_ok=True); gn.save_glb(out)
    return rep


if __name__ == '__main__':
    a = sys.argv[1:]; out = a[a.index('--fix') + 1] if '--fix' in a else None
    r = run(a[0], a[1], out)
    print(f"{os.path.basename(a[1])}：配對 {r['pair']*100:.0f}%，不對稱 平均 {r['mean0']:.2f}→{r['mean']:.2f}%、P95 {r['p95_0']:.2f}→{r['p95']:.2f}% 身高" + (f"；對稱化涵蓋 {r['fixed']*100:.0f}% 頂點" if 'fixed' in r else ''))
