# -*- coding: utf-8 -*-
# swap-v1 樞紐搬移：形狀方法（part-axes、sil-deform）只動頂點、節點原點（＝遊戲轉動部位的樞紐）沒動。
# 這支把每個節點的原點搬到「跟著變形走」的位置，世界座標的頂點一個都不動（靜止姿勢、bench 分數完全一樣），
# 只有遊戲裡轉動部位時，轉軸會在變形後的關節上。
#   每個節點：在它（含子孫）的頂點裡找離舊原點最近的 16 個，位移（新−原，世界座標）用距離平方反比加權平均 → 原點跟著移這麼多；
#   （一開始用整個部位的仿射擬合外插，遠離頂點的原點會被放大到超過任何頂點的位移，改成就近內插，樞紐位移不會超過頂點位移）
#   沒有頂點的空節點（flame_*）用最近有頂點的祖先。
#   旋轉、縮放不動；由上往下重算各節點 translation，再把頂點、法線換回各節點的新局部座標（法線的線性部分沒變 → 數值不變）。
# 用法：python pivot.py <原模型.glb> <新模型.glb> <輸出.glb>   → 印出每個有動畫的節點樞紐移了多少（% 模型高度）
import os, sys, json, re
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'sil-deform', 'src'))
from gltfio import Gltf

ANIM = r'^(body|head|arm_l|arm_r|leg_l|leg_r|leg_\d|shin_l|shin_r|wing_l|wing_r|wingtip_l|wingtip_r|wingf_l|wingf_r|wingb_l|wingb_r|tail\d?|neck|jaw|lid|tongue|mound|spikes|orb|orbit|runering|core|crown|talisman|eye_l|eye_r|iris_l|iris_r|glint_l|glint_r)$'


def local(n):
    T = np.eye(4); T[:3, 3] = n.get('translation', [0, 0, 0])
    x, y, z, w = n.get('rotation', [0, 0, 0, 1])
    R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    M = np.eye(4); M[:3, :3] = R @ np.diag(n.get('scale', [1, 1, 1])); return T @ M


def h(P, W): return (np.c_[P, np.ones(len(P))] @ W.T)[:, :3]


def run(orig, new, out, quiet=False, keep=(), ground=False):
    # ground：整隻上下平移，讓最低點（腳底）跟原模型一樣高（part-axes 把腿／下袍從上端縮短時腳會離地 8～10 cm）；飛行怪不用
    # keep：這些節點（去掉 .001 尾碼的名字）的樞紐不搬。史萊姆／史萊姆王的 body 是「以樞紐為中心壓扁、再往下補 0.77」的果凍彈跳，搬了樞紐落地時底部會離地
    o, g = Gltf(orig), Gltf(new); j = g.j; N = j['nodes']
    assert [n.get('name') for n in o.j['nodes']] == [n.get('name') for n in N]
    W = o.node_world()   # 兩邊節點 TRS 一樣
    parent = {c: i for i, n in enumerate(N) for c in n.get('children', [])}
    # 每個節點自己的頂點（世界）：原、新
    own = {}
    for i, n in enumerate(N):
        if 'mesh' not in n: continue
        A, B = [], []
        for po, pn in zip(o.j['meshes'][n['mesh']]['primitives'], j['meshes'][n['mesh']]['primitives']):
            A.append(h(o.read(po['attributes']['POSITION']), W[i])); B.append(h(g.read(pn['attributes']['POSITION']), W[i]))
        own[i] = (np.vstack(A), np.vstack(B))
    DY = np.zeros(3)
    if ground:
        DY[1] = min(v[0][:, 1].min() for v in own.values()) - min(v[1][:, 1].min() for v in own.values())
        own = {k: (a, b + DY) for k, (a, b) in own.items()}
    def subtree(i):
        A, B = ([own[i][0]], [own[i][1]]) if i in own else ([], [])
        for c in N[i].get('children', []):
            a, b = subtree(c); A += a; B += b
        return A, B
    allA = np.vstack([v[0] for v in own.values()]); H = allA[:, 1].max() - allA[:, 1].min()
    fit = {}
    for i in range(len(N)):
        A, B = subtree(i)
        if not A: continue
        A, B = np.vstack(A), np.vstack(B); d = B - A
        if np.abs(d).max() < 1e-7: fit[i] = ('id', None); continue
        fit[i] = ('idw', (A, d))
    def apply(i, p):
        k = i
        while k is not None and k not in fit: k = parent.get(k)
        if k is None: return p
        t, M = fit[k]
        if t == 'id': return p
        A, d = M; r2 = ((A - p) ** 2).sum(1); nn = np.argsort(r2)[:16]; w = 1 / (r2[nn] + (0.01 * H) ** 2)
        return p + (d[nn] * w[:, None]).sum(0) / w.sum()
    piv0 = {i: W[i][:3, 3] for i in range(len(N))}; piv1 = {i: apply(i, piv0[i]) for i in range(len(N))}
    # 根節點不搬（原點、著地不變）
    sc = j['scenes'][j.get('scene', 0)]; roots = sc['nodes']
    for r in roots: piv1[r] = piv0[r]
    for i, n in enumerate(N):
        if re.sub(r'\.\d{3}$', '', n.get('name', '')) in keep: piv1[i] = piv0[i]
    # 由上往下：新世界矩陣 = 父新世界 × 新局部（R、S 不變、T 重解）
    Wn = {}
    def walk(i, P):
        L = local(N[i]); Mlin = P[:3, :3] @ L[:3, :3]
        # P · [T] 的原點 = piv1 → T = P⁻¹ piv1
        T = np.linalg.solve(P[:3, :3], piv1[i] - P[:3, 3])
        if i not in roots or True:
            if np.abs(T - np.array(N[i].get('translation', [0, 0, 0]))).max() > 1e-7: N[i]['translation'] = [float(x) for x in T]
        Wi = np.eye(4); Wi[:3, :3] = Mlin; Wi[:3, 3] = piv1[i]; Wn[i] = Wi
        for c in N[i].get('children', []): walk(c, Wi)
    for r in roots: walk(r, np.eye(4))
    # 頂點：世界座標不動，換回新局部
    for i, n in enumerate(N):
        if 'mesh' not in n: continue
        # 同一個 mesh 被多個節點共用就不能這樣改
        users = [k for k, m in enumerate(N) if m.get('mesh') == n['mesh']]; assert len(users) == 1, '共用網格'
        Winv = np.linalg.inv(Wn[i])
        for pn in j['meshes'][n['mesh']]['primitives']:
            ai = pn['attributes']['POSITION']; Pw = h(g.read(ai), W[i]) + DY; g.write(ai, h(Pw, Winv))
    g.save_glb(out)
    # 報告
    rep = []
    for i, n in enumerate(N):
        nm = re.sub(r'\.\d{3}$', '', n.get('name', ''))
        if re.match(ANIM, nm):
            rep.append((nm, float(np.linalg.norm(piv1[i] - piv0[i]) / H * 100)))
    if ground and not quiet: print(f'著地平移 {DY[1] * 100:+.2f} cm')
    if not quiet: print(os.path.basename(new), '樞紐位移（% 模型高）：', ', '.join(f'{a} {b:.1f}' for a, b in rep))
    return rep


if __name__ == '__main__':
    run(*sys.argv[1:4])
