# -*- coding: utf-8 -*-
# 翻面檢查（同 sil-deform guard 的門檻）：三角形法線跟原模型反向的比例 ≤ 0.5%、面積比例 ≤ 0.1%；外框任一軸變化 ≤ 20%。
# 用法：python flips.py <id,...> <候選資料夾...>
import os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'sil-deform', 'src'))
from sil_deform import Model
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..', '..', '..', '..'))
def tn(V, T): return np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
for d in sys.argv[2:]:
    for i in sys.argv[1].split(','):
        f = os.path.join(d, i + '.glb')
        if not os.path.exists(f): continue
        m0 = Model(os.path.join(ROOT, 'old', 'V0.3.6', 'assets', 'models', i + '.glb')); m1 = Model(f)
        n0, n1 = tn(m0.V, m0.T), tn(m1.V, m1.T); a0 = np.linalg.norm(n0, axis=1); fl = (n0 * n1).sum(1) < 0
        sz = np.ptp(m1.V, 0) / np.ptp(m0.V, 0) - 1
        ok = fl.mean() <= 0.005 and a0[fl].sum() / a0.sum() <= 0.001 and np.abs(sz).max() <= 0.2
        print(f'{os.path.basename(os.path.normpath(d))}/{i}：翻面 {fl.mean() * 100:.2f}%、面積 {a0[fl].sum() / a0.sum() * 100:.3f}%、外框 ' + '/'.join(f'{v * 100:+.0f}' for v in sz) + ('　OK' if ok else '　不合格'))
