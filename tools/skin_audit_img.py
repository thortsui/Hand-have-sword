# -*- coding: utf-8 -*-
"""
skin_audit_img.py — skin_audit.py 找到的疑似問題出小圖（長邊 ≤ 512）
用法：python -X utf8 tools/skin_audit_img.py <glb> <片段名|rest> <時間> <輸出.png> [--verts i,j,…] [--view front|side|back] [--zoom 0.25] [--title 文字]
  --verts：要標紅的頂點（skin_audit 的全域頂點編號，例如 bad_worst_edge）；--zoom：以這些點為中心、半徑＝身高×zoom
  --bone 名稱：把主骨頭＝這根的點全部標紅（看某根骨頭牽動範圍）
"""
import sys, os, argparse
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import skin_audit as SA  # noqa: E402
from glb_skin import skin_points  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument('glb'); ap.add_argument('clip'); ap.add_argument('t', type=float); ap.add_argument('out')
ap.add_argument('--verts', default=''); ap.add_argument('--view', default='front'); ap.add_argument('--zoom', type=float, default=0)
ap.add_argument('--title', default=''); ap.add_argument('--bone', default=''); ap.add_argument('--size', type=int, default=480)
ap.add_argument('--at', default='', help='以這根骨頭（動畫中的位置）為中心放大（配 --zoom）')
ap.add_argument('--hide', default='', help='不畫的 prim 名稱關鍵字（逗號）')
a = ap.parse_args()
_, ctx = SA.audit_file(a.glb, samples=1)
if a.hide:
    keys = a.hide.split(',')
    keep = [i for i, p in enumerate(ctx['prims']) if not any(k in p['nname'] or k in p['mat'] for k in keys)]
else:
    keep = list(range(len(ctx['prims'])))
clip = None if a.clip == 'rest' else next(c for c in ctx['clips'] if c['name'] == a.clip)
n = len(ctx['X0'])
mask = np.zeros(n, bool)
if a.verts:
    mask[[int(x) for x in a.verts.split(',')]] = True
if a.bone:
    k = ctx['rig'].names.index(a.bone)
    mask |= ctx['dom'] == k
# 只留要畫的 prim（頂點編號照全域，三角形只畫 keep）
g, rig, prims = ctx['g'], ctx['rig'], ctx['prims']
if clip is not None:
    W = g.world(g.pose_local(clip, a.t))
    X = np.concatenate([skin_points(p['pos'], p['J'], p['W'], rig.mats(W)) for p in prims])
else:
    X = ctx['X0']
sub = dict(ctx)
offs = np.cumsum([0] + [len(p['pos']) for p in prims])
sub['prims'] = [dict(p, tri=(p['tri'] if i in keep else None)) for i, p in enumerate(prims)]
sub['X0'] = X
zoom = None
if a.zoom and a.at:
    Wt = g.world(g.pose_local(clip, a.t)) if clip is not None else rig.W0
    c = Wt[rig.joints[rig.names.index(a.at)]][:3, 3]
    u = {'side': -c[2], 'back': c[0]}.get(a.view, -c[0])
    zoom = (u, c[1], ctx['h'] * a.zoom)
elif a.zoom and mask.any():
    c = X[mask].mean(0)
    u = {'side': -c[2], 'back': c[0]}.get(a.view, -c[0])
    zoom = (u, c[1], ctx['h'] * a.zoom)
SA.render(sub, a.out, mask=mask, view=a.view, title=a.title, size=a.size, zoom=zoom)
print(a.out)
