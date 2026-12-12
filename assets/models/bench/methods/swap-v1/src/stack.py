# -*- coding: utf-8 -*-
# swap-v1 疊加：把 color-krig 的 COLOR_0（只改頂點色）搬到形狀方法（sil-deform／part-axes，只改 POSITION／NORMAL）的 GLB 上。
# 搬之前檢查：兩邊跟原模型的 JSON（除了 accessor min/max）一樣、每個 accessor 的頂點數一樣、索引位元組一樣、
#   color-krig 的 POSITION／NORMAL 跟原模型逐位元組一樣（＝頂點順序沒變）、形狀版的頂點跟原模型一一對應（位移 ≤ 外框對角 15%）。
# 不一致的就不疊。用法：python stack.py   → methods/swap-v1/stack/{sil-ck,part-ck}/<id>.glb ＋ stack_log.txt
import os, sys, json, copy
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
M = os.path.abspath(os.path.join(HERE, '..', '..'))            # methods/
ROOT = os.path.abspath(os.path.join(M, '..', '..', '..', '..'))
sys.path.insert(0, os.path.join(M, 'sil-deform', 'src'))
from gltfio import Gltf

IDS = ['bat', 'crow', 'eboss', 'fairy', 'icehog', 'jiangshi', 'knight', 'lizard', 'mimic', 'mirror', 'mole', 'skeleton']   # slime／boss 顏色由遊戲上、golem 的 color-krig 退回 → 不疊


def strip(j):
    j = copy.deepcopy(j)
    for a in j['accessors']: a.pop('min', None); a.pop('max', None)
    j['buffers'][0].pop('byteLength', None)
    return j


def raw(g, ai):
    a, dt, nc, stride, off = g._view(ai)
    return np.stack([np.frombuffer(bytes(g.bin[off + i * stride: off + i * stride + dt.itemsize * nc]), np.uint8) for i in range(a['count'])]) if a['count'] else np.zeros((0, 0), np.uint8)


def attr_sets(g):
    for m in g.j['meshes']:
        for p in m['primitives']: yield p


def check_and_stack(eid, shape_dir, out_dir, log):
    o = Gltf(os.path.join(ROOT, 'old', 'V0.3.6', 'assets', 'models', eid + '.glb'))   # 原模型＝換進遊戲前的備份
    s = Gltf(os.path.join(M, shape_dir, eid + '.glb'))
    c = Gltf(os.path.join(M, 'color-krig', eid + '.glb'))
    why = []
    if strip(s.j) != strip(o.j): why.append('形狀版 JSON 跟原模型不同')
    if strip(c.j) != strip(o.j): why.append('color-krig JSON 跟原模型不同')
    if why: return why
    diag = None; ncol = 0; nv = 0
    for p_o, p_s, p_c in zip(attr_sets(o), attr_sets(s), attr_sets(c)):
        at = p_o['attributes']
        if 'COLOR_0' not in at: continue
        if 'indices' in p_o and not (raw(o, p_o['indices']) == raw(s, p_s['indices'])).all(): why.append('索引不同')
        for k in at:
            n0, n1, n2 = (g.j['accessors'][pp['attributes'][k]]['count'] for g, pp in ((o, p_o), (s, p_s), (c, p_c)))
            if not (n0 == n1 == n2): why.append(f'{k} 頂點數不同 {n0}/{n1}/{n2}')
            if k != 'COLOR_0' and not (raw(o, at[k]) == raw(c, p_c['attributes'][k])).all(): why.append(f'color-krig 的 {k} 跟原模型不同（頂點順序可能變了）')
            if k not in ('COLOR_0', 'POSITION', 'NORMAL', 'TANGENT') and not (raw(o, at[k]) == raw(s, p_s['attributes'][k])).all(): why.append(f'形狀版的 {k} 跟原模型不同')
        P0, P1 = o.read(at['POSITION']), s.read(p_s['attributes']['POSITION'])
        nv += len(P0)
        # 顏色位元組：從 color-krig 抄到形狀版（同一個 accessor 位置；兩邊 JSON 一樣 → bufferView 偏移也一樣）
        a, dt, nc, stride, off = s._view(p_s['attributes']['COLOR_0']); a2, dt2, nc2, stride2, off2 = c._view(p_c['attributes']['COLOR_0'])
        assert (dt, nc, stride, a['count']) == (dt2, nc2, stride2, a2['count'])
        for i in range(a['count']):
            s.bin[off + i * stride: off + i * stride + dt.itemsize * nc] = c.bin[off2 + i * stride2: off2 + i * stride2 + dt.itemsize * nc]
        ncol += a['count']
    # 一一對應檢查：用世界座標的外框對角
    wo, ws = o.node_world(), s.node_world()
    allP0, allP1 = [], []
    for ni, n in enumerate(o.j['nodes']):
        if 'mesh' not in n: continue
        for p_o, p_s in zip(o.j['meshes'][n['mesh']]['primitives'], s.j['meshes'][n['mesh']]['primitives']):
            P0 = o.read(p_o['attributes']['POSITION']); P1 = s.read(p_s['attributes']['POSITION'])
            h = lambda P, W: (np.c_[P, np.ones(len(P))] @ W.T)[:, :3]
            allP0.append(h(P0, wo[ni])); allP1.append(h(P1, ws[ni]))
    A0, A1 = np.vstack(allP0), np.vstack(allP1)
    dg = np.linalg.norm(A0.max(0) - A0.min(0)); mx = np.linalg.norm(A1 - A0, axis=1).max() / dg
    if mx > 0.15: why.append(f'形狀版頂點位移太大（{mx:.3f} 對角）→ 可能不是同一個頂點順序')
    if why: return why
    os.makedirs(out_dir, exist_ok=True); s.save_glb(os.path.join(out_dir, eid + '.glb'))
    log.append(f'{eid} {shape_dir}+color-krig：OK 頂點色 {ncol} 個（總頂點 {nv}），形狀最大位移 {mx:.3f} 對角')
    return []


if __name__ == '__main__':
    out = os.path.join(M, 'swap-v1', 'stack'); log = []
    for shape, tag in (('sil-deform', 'sil-ck'), ('part-axes', 'part-ck'), ('swap-v1/stack/sil-sym', 'sil-sym-ck')):   # sil-sym＝sil-deform 位移場左右對稱化（symmetry.py）
        for eid in IDS:
            w = check_and_stack(eid, shape, os.path.join(out, tag), log)
            if w: log.append(f'{eid} {shape}+color-krig：不疊（' + '；'.join(sorted(set(w))) + '）')
    open(os.path.join(M, 'swap-v1', 'stack_log.txt'), 'w', encoding='utf-8').write('\n'.join(log) + '\n')
    print('\n'.join(log))
