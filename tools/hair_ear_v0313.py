# V0.3.13 主角頭髮離耳朵（H4）量法：在 Blender MCP 裡跑，可量 .blend 原物件，也可量匯入的遊戲 GLB。
#   GLB 裡耳朵已併進皮膚材質 → 用 01-hero_new_body.blend 的耳朵（ears 材質）面，對齊（平移 ICP）後找 GLB 皮膚上對應的面當耳朵。
#   用法（MCP）：先 open 01-hero_new_body.blend、匯入要量的 GLB，再
#     import hair_ear_v0313 as he; he.measure(hair_obj, body_obj, T, ear_pts)
#   H4 定義跟 face_sketch_detail.hair_check 一樣：|x| > 55 mm、耳上緣 −4～+15 mm、耳前後 ±15 mm 的頭髮頂點到耳朵面的最近距離。
import numpy as np
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree


def world(o):
    dg = bpy.context.evaluated_depsgraph_get(); ev = o.evaluated_get(dg); me = ev.to_mesh(); mw = o.matrix_world
    V = np.array([(mw @ v.co)[:] for v in me.vertices]); Fs = [list(p.vertices) for p in me.polygons]
    ev.to_mesh_clear(); return V, Fs


def blend_ears(body):
    em = {i for i, m in enumerate(body.data.materials) if m and m.name.lower().endswith("ears")}
    V, Fs = world(body)
    idx = sorted({i for p in body.data.polygons if p.material_index in em for i in p.vertices})
    return V[idx]


def align(body_src, body_dst, zmin=1.5, iters=30):
    """回傳平移 T：dst ≈ src + T（頭部區域）"""
    A, _ = world(body_src); B, _ = world(body_dst)
    A = A[A[:, 2] > zmin]; B = B[B[:, 2] > zmin]
    kd = KDTree(len(A)); [kd.insert(p, i) for i, p in enumerate(A)]; kd.balance()
    T = np.zeros(3)
    for _ in range(iters):
        Q = np.array([kd.find(p - T)[0][:] for p in B]); T = (B - Q).mean(0)
    return T


def ear_tree(body, ear_pts, tol=0.0004):
    V, Fs = world(body)
    kd = KDTree(len(ear_pts)); [kd.insert(p, i) for i, p in enumerate(ear_pts)]; kd.balance()
    near = np.array([kd.find(p)[2] < tol for p in V])
    F = [f for f in Fs if all(near[i] for i in f)]
    E = V[sorted({i for f in F for i in f})]
    return BVHTree.FromPolygons([Vector(v) for v in V], F), E, len(F)


def measure(hair, body, ear_pts, verts=None, log=print):
    te, E, nf = ear_tree(body, ear_pts)
    ear_top = float(E[:, 2].max()); ear_front = float(E[:, 1].max()); ear_back = float(E[:, 1].min())
    H, _ = world(hair) if verts is None else (verts, None)
    near = []; sel = []
    for i, q in enumerate(H):
        if abs(q[0]) < 0.055 or not (ear_top - 0.004 < q[2] < ear_top + 0.015) or not (ear_back - 0.015 < q[1] < ear_front + 0.015): continue
        n = te.find_nearest(Vector(q))
        if n[0] is not None: near.append(n[3]); sel.append(i)
    near = np.array(near)
    res = dict(ear_faces=nf, ear_top=ear_top, n=len(near), min_mm=round(float(near.min()) * 1000, 3) if len(near) else None,
               lt0p5=int((near < 0.0005).sum()), lt1=int((near < 0.001).sum()), lt2=int((near < 0.002).sum()))
    log("H4 %s：耳朵面 %d、範圍內頭髮頂點 %d、最近 %s mm、<0.5 mm %d、<1 mm %d、<2 mm %d" % (hair.name, nf, res["n"], res["min_mm"], res["lt0p5"], res["lt1"], res["lt2"]))
    return res, np.array(sel), near
