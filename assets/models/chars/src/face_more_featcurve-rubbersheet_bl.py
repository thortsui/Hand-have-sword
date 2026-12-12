# featcurve-rubbersheet 的 Blender 端：把「橡皮布變形」的頂點位移套回正式主角 GLB（拓樸、UV、骨架、權重都不動），另存新 GLB。
#   blender -b --factory-startup --python face_more_featcurve-rubbersheet_bl.py -- <hero.glb> <hero_lap.npz> <out.glb>
#   npz：V0（焊接後模板，模型座標 mm）、V（變形後）。body 的頂點用位置對回 V0（GLB 在 UV 縫有重複頂點，同位置同位移）；
#   眼球、睫毛、眼部遮擋片、淚線、頭髮等附件：取最近 8 個模板頂點位移的平均（局部幾乎是剛體平移）。
import sys, os
import numpy as np
import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
src, npz, dst = argv[0], argv[1], argv[2]
D = np.load(npz)
V0 = D["V0"].astype(float); V1 = D["V"].astype(float); DV = V1 - V0

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.abspath(src))


def nearest(P, Q, k=1, chunk=2000):
    out_i = np.zeros((len(P), k), int); out_d = np.zeros((len(P), k))
    for a in range(0, len(P), chunk):
        d = ((P[a:a + chunk, None, :] - Q[None, :, :]) ** 2).sum(2)
        j = np.argsort(d, 1)[:, :k]
        out_i[a:a + chunk] = j; out_d[a:a + chunk] = np.sqrt(np.take_along_axis(d, j, 1))
    return out_i, out_d


for o in bpy.data.objects:
    if o.type != "MESH": continue
    me = o.data
    Mw = np.array(o.matrix_world); Mi = np.linalg.inv(Mw)
    co = np.array([v.co[:] for v in me.vertices]).reshape(-1, 3)
    W = co @ Mw[:3, :3].T + Mw[:3, 3]
    P = W * 1000.0                                          # Blender 世界（公尺，Z 上）＝模型座標 /1000
    if P[:, 2].max() < 1597.5 - 260: continue
    body = o.name.lower().endswith("body") or o.name.lower() == "base"
    if body:
        j, d = nearest(P, V0, 1)
        dv = np.where(d[:, :1] < 0.05, DV[j[:, 0]], 0.0)
    else:
        near_head = P[:, 2] > 1597.5 - 200
        if not near_head.any(): continue
        j, d = nearest(P, V0, 8)
        dv = DV[j].mean(1) * (d.min(1, keepdims=True) < 25.0)
    n_moved = int((np.linalg.norm(dv, axis=1) > 0.01).sum())
    if n_moved == 0: continue
    dl = (dv / 1000.0) @ Mi[:3, :3].T                       # 世界位移 → 物件區域座標
    new = co + dl
    if me.shape_keys:
        for kb in me.shape_keys.key_blocks:
            arr = np.array([p.co[:] for p in kb.data]).reshape(-1, 3) + dl
            kb.data.foreach_set("co", arr.ravel())
    me.vertices.foreach_set("co", new.ravel())
    me.update()
    print("MOVED", o.name, n_moved, "max %.2f mm" % np.linalg.norm(dv, axis=1).max(), flush=True)

bpy.ops.export_scene.gltf(filepath=os.path.abspath(dst), export_format="GLB")
print("FC_BL_DONE", dst)
