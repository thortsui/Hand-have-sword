# -*- coding: utf-8 -*-
# 破面檢查（一般 python）：把 GLB/GLTF 每個網格的頂點依座標合併，算「開口邊」（只有 1 個面用到的邊）總長度。
# 切線只會把原本的開口邊切成好幾段（段數變多、總長不變）；真的裂開時總長會變長。
#   python holes.py <原模型> <新模型>   → 開口邊總長（原／新，單位：模型對角線 %）
import sys, numpy as np
sys.path.insert(0, __import__("os").path.dirname(__file__))
from verify_glb import load, acc

def openlen(p):
    j, bufs = load(p); tot = 0.0; allp = []
    for m in j["meshes"]:
        for pr in m["primitives"]:
            P = acc(j, bufs, pr["attributes"]["POSITION"]).astype(float); allp.append(P)
            I = acc(j, bufs, pr["indices"]).ravel() if "indices" in pr else np.arange(len(P))
            key = np.round(P / 1e-5).astype(np.int64); _, vid = np.unique(key, axis=0, return_inverse=True); vid = vid.ravel()
            T = vid[I.reshape(-1, 3)]; E = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1)
            E = E[E[:, 0] != E[:, 1]]; u, c = np.unique(E, axis=0, return_counts=True)
            # 頂點座標（用合併後第一個代表點）
            rep = np.zeros((vid.max() + 1, 3)); rep[vid] = P
            b = u[c == 1]; tot += np.linalg.norm(rep[b[:, 0]] - rep[b[:, 1]], axis=1).sum()
    A = np.concatenate(allp); return tot, np.linalg.norm(A.max(0) - A.min(0))

a, d = openlen(sys.argv[1]); b, _ = openlen(sys.argv[2])
print("%.2f %.2f" % (a / d * 100, b / d * 100))
