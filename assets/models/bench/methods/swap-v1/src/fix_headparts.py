# -*- coding: utf-8 -*-
# 修 part-axes 的「頭上配件沒跟著頭走」：bat 的 身體大小 軸把 head／ear／eye／fang／nose 各自當 carry（各用自己的接點位移平移），
# 加上 頭大小（−15%）、頭部高度（下移 3%），結果眼睛整顆埋進頭裡（遊戲裡紅眼睛不見）、尖牙鼻子也偏 2.4～3.6% 身高。
# 修法：用頭本身「原模型→新模型」的最小平方仿射，把這些配件的原頂點重新變換一次（等於跟頭黏在一起縮放、移動）；法線用 J⁻ᵀ。
# 用法：python fix_headparts.py <原模型> <要修的模型> <輸出> <頭節點名> <配件 regex>
import os, sys, re
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'sil-deform', 'src'))
from gltfio import Gltf


def h(P, W): return (np.c_[P, np.ones(len(P))] @ W.T)[:, :3]


def run(orig, src, out, head, feat):
    o, g = Gltf(orig), Gltf(src); W = o.node_world(); N = o.j['nodes']; base = lambda n: re.sub(r'\.\d{3}$', '', n.get('name', ''))
    hi = [i for i, n in enumerate(N) if base(n) == head and 'mesh' in n][0]
    A = np.vstack([h(o.read(p['attributes']['POSITION']), W[hi]) for p in o.j['meshes'][N[hi]['mesh']]['primitives']])
    B = np.vstack([h(g.read(p['attributes']['POSITION']), W[hi]) for p in g.j['meshes'][N[hi]['mesh']]['primitives']])
    M, *_ = np.linalg.lstsq(np.c_[A, np.ones(len(A))], B, rcond=None)   # 4x3：world_new = [p,1] @ M
    res = np.abs(np.c_[A, np.ones(len(A))] @ M - B).max(); L = M[:3].T; Lit = np.linalg.inv(L).T
    done = []
    for i, n in enumerate(N):
        if 'mesh' not in n or i == hi or not re.match(feat, base(n)): continue
        Wi = W[i]; Winv = np.linalg.inv(Wi)
        for po, pg in zip(o.j['meshes'][n['mesh']]['primitives'], g.j['meshes'][n['mesh']]['primitives']):
            Pw = h(o.read(po['attributes']['POSITION']), Wi); Pn = np.c_[Pw, np.ones(len(Pw))] @ M
            g.write(pg['attributes']['POSITION'], h(Pn, Winv))
            if 'NORMAL' in po['attributes']:
                Nw = o.read(po['attributes']['NORMAL']) @ (Wi[:3, :3]).T; Nn = Nw @ Lit.T; Nl = Nn @ np.linalg.inv(Wi[:3, :3]).T
                Nl /= np.linalg.norm(Nl, axis=1, keepdims=True) + 1e-12; g.write(pg['attributes']['NORMAL'], Nl)
        done.append(base(n))
    os.makedirs(os.path.dirname(out), exist_ok=True); g.save_glb(out)
    print(f'頭部仿射殘差 {res:.2e}；重新放置：{", ".join(done)}')


if __name__ == '__main__':
    run(*sys.argv[1:6])
