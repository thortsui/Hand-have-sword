# 列出場景物件（名稱、三角形、包圍盒、材質、父物件）
import bpy, sys, json, os
import numpy as np
args = sys.argv[sys.argv.index("--") + 1:]
out = {}
for path in args[1:]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=path)
    L = []
    dg = bpy.context.evaluated_depsgraph_get()
    for o in bpy.context.scene.objects:
        d = dict(n=o.name, t=o.type, p=o.parent.name if o.parent else None)
        if o.type == "MESH":
            bb = np.array([o.matrix_world @ __import__("mathutils").Vector(c) for c in o.bound_box])
            d.update(tri=sum(len(p.vertices) - 2 for p in o.data.polygons), mn=bb.min(0).round(2).tolist(), mx=bb.max(0).round(2).tolist(),
                     mat=[m.name for m in o.data.materials][:4], mesh=o.data.name, users=o.data.users)
        L.append(d)
    out[os.path.basename(path)] = L
json.dump(out, open(args[0], "w", encoding="utf8"), ensure_ascii=False, indent=0)
