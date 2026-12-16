# -*- coding: utf-8 -*-
"""新手部 glb 跟 WebXR generic-hand right.glb 的骨架相容性檢查（純 Python，不用 Blender）
用法：python assets/models/hand/src/check_glb.py"""
import sys, os, json
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from hand_lib import read_glb, accessor, GLB_SRC, ROOT, q2m
ref_j, ref_b = read_glb(GLB_SRC)
JOINTS = ['wrist', 'thumb-metacarpal', 'thumb-phalanx-proximal', 'thumb-phalanx-distal', 'thumb-tip'] + [f + '-finger-' + s for f in ['index', 'middle', 'ring', 'pinky'] for s in ['metacarpal', 'phalanx-proximal', 'phalanx-intermediate', 'phalanx-distal', 'tip']]
def info(j, b):
    sk = j['skins'][0]; names = [j['nodes'][k]['name'] for k in sk['joints']]
    parent = {}
    for k, n in enumerate(j['nodes']):
        for c in n.get('children', []): parent[c] = k
    par = {j['nodes'][k]['name']: parent.get(k) for k in sk['joints']}
    trs = {j['nodes'][k]['name']: (j['nodes'][k].get('translation'), j['nodes'][k].get('rotation')) for k in sk['joints']}
    ibm = accessor(j, b, sk['inverseBindMatrices'])
    pr = j['meshes'][0]['primitives'][0]; P = accessor(j, b, pr['attributes']['POSITION']); JI = accessor(j, b, pr['attributes']['JOINTS_0']); JW = accessor(j, b, pr['attributes']['WEIGHTS_0'])
    tris = accessor(j, b, pr['indices']).size // 3
    return names, par, trs, ibm, P, JI, JW, tris, pr['attributes']
rn, rp, rt, ri, *_ = info(ref_j, ref_b)
res = {}
for nm in ('hand_real', 'hand_anime'):
    fn = ROOT + f'/assets/models/hand/{nm}.glb'; j, b = read_glb(fn)
    n, p, t, ibm, P, JI, JW, tris, attrs = info(j, b)
    wsum = np.abs(JW.sum(1) - 1).max()
    used = sorted({n[k] for k in np.unique(JI[JW > 0])})
    res[nm] = {
        'bytes': os.path.getsize(fn), 'tris': int(tris), 'verts': int(len(P)), 'attributes': list(attrs),
        '25_joint_names_same_order': n == rn, 'all_JOINTS_present': all(x in n for x in JOINTS),
        'flat_hierarchy_same_parent': len(set(p.values())) == 1 and p == rp,
        'rest_rotation_identical': all(t[k][1] == rt[k][1] for k in t),
        # V0.3.17b 改了手指長度：只有 PIP／DIP／tip、拇指 CMC／IP／tip 的位置變；手腕、四指掌骨根、四指 MCP、拇指 MCP 以外的位置差（mm）
        'moved_joints_mm': {k: round(float(np.linalg.norm(np.array(t[k][0]) - np.array(rt[k][0])) * 1000), 1) for k in t if np.linalg.norm(np.array(t[k][0]) - np.array(rt[k][0])) > 1e-6},
        'palm_frame_joints_unchanged(VRH_PALM)': all(t[k][0] == rt[k][0] for k in ['wrist', 'index-finger-phalanx-proximal', 'pinky-finger-phalanx-proximal', 'middle-finger-phalanx-proximal']),
        'IBM_consistent(jointWorld×IBM=I)': float(max(np.abs((lambda M: M)(np.block([[q2m(t[nn][1]), np.array(t[nn][0])[:, None]], [np.zeros((1, 3)), np.ones((1, 1))]])) @ ibm[k].reshape(4, 4).T - np.eye(4)).max() for k, nn in enumerate(n))),
        'weights_sum_err': float(wsum), 'max_influences': int((JW > 0).sum(1).max()),
        'bones_with_weights': len(used), 'unused_bones': [x for x in n if x not in used],
        'bbox_mm': [np.round(P.min(0) * 1000, 1).tolist(), np.round(P.max(0) * 1000, 1).tolist()],
    }
print(json.dumps(res, ensure_ascii=False, indent=1))
