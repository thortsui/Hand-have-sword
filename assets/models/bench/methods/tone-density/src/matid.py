# -*- coding: utf-8 -*-
# 在 bench 的參考視角上逐像素 ray cast，記下每個像素打到的「材質名」與「物件名」與深度（384×216＝bench 場景分析解析度）。
# 用法：blender -b --factory-startup --python matid.py -- <模型檔> <id,id,...> <輸出資料夾>
# 輸出：<輸出>/<id>_matid.npz（mat: int16 像素材質索引，-1＝天空；names: 材質名；obj: 物件索引；onames；depth）
import sys, os, json
import numpy as np
import bpy
from mathutils import Vector
HERE = os.path.dirname(os.path.abspath(__file__))
BENCH = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, BENCH)
import types
for _m in ('PIL',):
    _pm = types.ModuleType('PIL'); [setattr(_pm, k, None) for k in ('Image','ImageDraw','ImageFilter','ImageFont')]; sys.modules.setdefault('PIL', _pm)
import bench_score as B

argv = sys.argv[sys.argv.index("--") + 1:]
model, ids, out = argv[0], argv[1].split(","), argv[2]
views = B.load_views()
B.bl_import(model)
dg = bpy.context.evaluated_depsgraph_get(); sc = bpy.context.scene
W, H = B.SA_W, B.SA_H
for vid in ids:
    loc, tgt, lens = B.scene_cam(views[vid])
    f, r, u = B.look_basis(loc, tgt); t = 18.0 / lens; th = t * H / W
    xs = ((np.arange(W) + 0.5) / W * 2 - 1) * t; ys = (1 - (np.arange(H) + 0.5) / H * 2) * th
    names, onames = [], []; M = np.full((H, W), -1, np.int16); O = np.full((H, W), -1, np.int16); D = np.full((H, W), np.inf, np.float32)
    o = Vector([float(v) for v in loc])
    for j in range(H):
        for i in range(W):
            d = f + r * xs[i] + u * ys[j]; dn = d / np.linalg.norm(d)
            hit, p, n, fi, ob, mw = sc.ray_cast(dg, o, Vector((float(dn[0]), float(dn[1]), float(dn[2]))), distance=3000.0)
            if not hit: continue
            D[j, i] = float(np.dot(np.array(p) - loc, f))
            me = ob.evaluated_get(dg).data
            mi = me.polygons[fi].material_index if fi < len(me.polygons) else 0
            mn = ob.material_slots[mi].material.name if len(ob.material_slots) > mi and ob.material_slots[mi].material else "?"
            if mn not in names: names.append(mn)
            if ob.name not in onames: onames.append(ob.name)
            M[j, i] = names.index(mn); O[j, i] = onames.index(ob.name)
    np.savez_compressed(os.path.join(out, vid + "_matid.npz"), mat=M, names=np.array(names), obj=O, onames=np.array(onames), depth=D)
    print("matid", vid, len(names), "materials", flush=True)
