# -*- coding: utf-8 -*-
# 檢查 final/<id>.glb 能不能直接換進遊戲：
#   節點名稱、階層、材質、mesh 名、每個 primitive 的屬性集合、三角形數跟原模型一樣（→ glbmon 走同一條路、同一個 customProgramCacheKey，不會多著色器變體）
#   世界座標頂點跟選定的方法檔一樣（搬樞紐只換座標系，形狀不變）
#   原點（根節點）不變、著地高度（最低點）、外框尺寸變化
import os, sys, json, copy
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', '..', 'sil-deform', 'src'))
from gltfio import Gltf
from assemble import SRC, CHOICE, M, ROOT


def world(g):
    W = g.node_world(); P = []
    for i, n in enumerate(g.j['nodes']):
        if 'mesh' not in n: continue
        for p in g.j['meshes'][n['mesh']]['primitives']:
            X = g.read(p['attributes']['POSITION']); P.append((np.c_[X, np.ones(len(X))] @ W[i].T)[:, :3])
    return np.vstack(P)


def sig(g):
    j = g.j
    return dict(nodes=[(n.get('name'), n.get('mesh'), n.get('children', []), n.get('rotation'), n.get('scale'), json.dumps(n.get('extras'), sort_keys=True)) for n in j['nodes']],
                meshes=[(m.get('name'), [(sorted(p['attributes']), p.get('material'), j['accessors'][p['indices']]['count'] if 'indices' in p else None) for p in m['primitives']]) for m in j['meshes']],
                materials=j.get('materials'), scenes=j['scenes'], textures=j.get('textures'), images=len(j.get('images', [])))


if __name__ == '__main__':
    rows = []; ok_all = True
    for eid, k in CHOICE.items():
        o = Gltf(os.path.join(ROOT, 'old', 'V0.3.6', 'assets', 'models', eid + '.glb')); f = Gltf(os.path.join(M, 'swap-v1', 'final', eid + '.glb'))
        s = o if SRC[k] is None else Gltf(os.path.join(M, SRC[k], eid + '.glb'))
        bad = []
        if sig(o) != sig(f): bad.append('結構不同')
        roots = f.j['scenes'][0]['nodes']
        if any(f.j['nodes'][r].get('translation') != o.j['nodes'][r].get('translation') for r in roots): bad.append('根節點原點變了')
        Po, Ps, Pf = world(o), world(s), world(f)
        dvv = Pf - Ps; dy = np.median(dvv[:, 1]); dvv[:, 1] -= dy; dv = np.abs(dvv).max()   # 允許整隻上下平移（著地修正），其他要一模一樣
        if dv > 1e-4: bad.append(f'世界頂點跟方法檔差 {dv:.2e}')
        if abs(dy) > 1e-6: k = k + f'（著地 {dy * 100:+.1f} cm）'
        H = Po[:, 1].max() - Po[:, 1].min(); g0, g1 = Po[:, 1].min(), Pf[:, 1].min()
        sz = (Pf.max(0) - Pf.min(0)) / (Po.max(0) - Po.min(0)) - 1
        ctr = ((Pf.max(0) + Pf.min(0)) / 2 - (Po.max(0) + Po.min(0)) / 2) / H * 100
        FLY = ('bat', 'fairy', 'crow')   # 飛在空中（原點在身體中心或離地），沒有著地點：最低點差只記錄、不算錯
        if abs(g1 - g0) > 0.01 * H and eid not in FLY: bad.append(f'著地高度差 {(g1 - g0) / H * 100:.1f}%')
        ok_all &= not bad
        rows.append(f'| {eid} | {k} | {"OK" if not bad else "；".join(bad)} | {dv:.1e} | {(g1 - g0) * 100:+.2f} cm | ' + '/'.join(f'{v * 100:+.0f}' for v in sz) + ' | ' + '/'.join(f'{v:+.1f}' for v in ctr) + ' | ' + f'{os.path.getsize(os.path.join(M, "swap-v1", "final", eid + ".glb")) // 1024} KB |')
    hdr = '| id | 版本 | 檢查 | 世界頂點差（vs 方法檔） | 最低點差 | 外框尺寸 x/y/z % | 外框中心移動 x/y/z（% 高） | 檔案 |\n|---|---|---|---|---|---|---|---|'
    txt = hdr + '\n' + '\n'.join(rows); print(txt); open(os.path.join(M, 'swap-v1', 'verify_final.txt'), 'w', encoding='utf-8').write(txt + '\n')
    print('全部 OK' if ok_all else '有問題')
