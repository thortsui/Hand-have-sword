# breakline-tin 主角：把 TIN 位移（hero_disp_<v>.npz：P0 模型座標 mm、D mm）套到正式主角 01-hero.glb，另存 GLB（不改原檔）。
# 用法（DGX sword-chars-blender 容器）：blender -b --factory-startup --python face_more_breakline_tin_bl.py -- <in.glb> <disp.npz> <out.glb>
# 身體網格：頂點世界座標（m×1000＝模型 mm）跟 P0 對最近點（<0.5 mm 才算同一點）直接加 D；
# 其他網格（眼球、眉毛、睫毛、頭髮）：找 P0 最近 4 點（15 mm 內）按距離加權平均位移，讓附件跟著臉走。
import sys
import bpy
import numpy as np
from mathutils import Vector, kdtree

argv = sys.argv[sys.argv.index("--") + 1:]
src, dpath, out = argv[:3]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
Z = np.load(dpath)
P0 = Z["P0"].astype(float) / 1000.0
D = Z["D"].astype(float) / 1000.0
mv = np.linalg.norm(D, axis=1) > 1e-6
kd = kdtree.KDTree(len(P0))
for i, p in enumerate(P0):
    kd.insert(Vector(p), i)
kd.balance()
tot = 0
for o in bpy.data.objects:
    if o.type != "MESH":
        continue
    Mw = o.matrix_world; Mi = Mw.inverted()
    is_body = o.name.lower().endswith("body")
    n = 0
    for v in o.data.vertices:
        w = Mw @ v.co
        if is_body:
            co, i, d = kd.find(w)
            if d < 0.0005 and mv[i]:
                v.co = Mi @ (w + Vector(D[i])); n += 1
        else:
            near = kd.find_n(w, 4)
            near = [(i, d) for co, i, d in near if d < 0.015]
            if not near:
                continue
            ww = np.array([1.0 / (d + 0.001) for i, d in near])
            dd = sum(wk * D[i] for wk, (i, d) in zip(ww, near)) / ww.sum()
            if np.linalg.norm(dd) > 1e-6:
                v.co = Mi @ (w + Vector(dd)); n += 1
    o.data.update()
    print("移動", o.name, n, flush=True)
    tot += n
print("共移動頂點", tot)
bpy.ops.export_scene.gltf(filepath=out, export_format="GLB")
print("BT_DONE", out)
