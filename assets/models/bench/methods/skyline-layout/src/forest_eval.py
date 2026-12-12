# forest2 調參用：對每個匯出的 GLB 算 skyline-layout 的目標函數（遠中近景 mIoU、深度順序、天際線剖面差），跟 skyline_opt.py 同一套。
# blender -b --factory-startup --python forest_eval.py -- <out.jsonl> <glb...>
import bpy, sys, os, json
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import skyline_opt as S
args = sys.argv[sys.argv.index("--") + 1:]
views = json.load(open(os.path.join(S.BENCH, "views.json"), encoding="utf8"))
v = S.View("forest2", views["forest2"])
out = open(args[0], "a", encoding="utf8")
for g in args[1:]:
    bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=g)
    T = []
    for ob in bpy.context.scene.objects:
        if ob.type == "MESH":
            co, tv = S.world_tris(ob); T.append(co[tv])
    T = np.concatenate(T)
    bvh = BVHTree.FromPolygons([Vector(p) for p in T.reshape(-1, 3)], [(3 * i, 3 * i + 1, 3 * i + 2) for i in range(len(T))], all_triangles=True)
    D = v.cast(bvh); J, det = S.objective(v, D)
    lr = S.B.terciles(D); pr = S.profiles(lr)
    rec = dict(glb=g, J=J, tris=len(T), **det, gap_near=float((pr[0] - v.prof_c[0]).mean()), gap_mid=float((pr[1] - v.prof_c[1]).mean()))
    np.save(g.replace(".glb", "_depth96.npy"), D)
    out.write(json.dumps(rec) + "\n"); out.flush(); print("[feval]", json.dumps(rec), flush=True)
