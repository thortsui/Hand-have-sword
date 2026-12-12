# interp-bench 主角版（Blender 端）：把內插出來的殘差深度場 ΔY(x,z) 加到正式主角 01-hero.glb 臉上，另存 GLB（不改原檔）。
#   只動臉部朝前的那層（頂點 Y 離中性深度圖 15 mm 內），範圍 |x|<58、下巴下 10 mm～眼上 35 mm，邊緣 12 mm 平滑淡出；
#   身體、眉毛、睫毛、眼睛、牙齒等所有網格用同一個場，才不會脫開。有 shape key 的話每個 key 加同樣的量。
# 用法（DGX sword-chars-blender 容器）：
#   blender -b --python src/face_more_interp-bench_bl.py -- <01-hero.glb> <hero_field.npz> <輸出.glb>
import sys, os
import bpy
import numpy as np
from mathutils import Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
SRC, FIELD, OUTP = argv[:3]
D = np.load(FIELD, allow_pickle=True)
gx, gz, R, Ym, zp = D["gx"], D["gz"], D["R"], D["Ym"], float(D["zp"])
S = D["S"]
zme = float(S[S[:, 4] == 1][:, 1].min()) - 2 if (S[:, 4] == 1).any() else zp - 120


def samp(A, x, z):
    fx = (x - gx[0]) / (gx[1] - gx[0]); fz = (z - gz[0]) / (gz[1] - gz[0])
    j0 = np.clip(np.floor(fx).astype(int), 0, len(gx) - 2); i0 = np.clip(np.floor(fz).astype(int), 0, len(gz) - 2)
    ax = np.clip(fx - j0, 0, 1); az = np.clip(fz - i0, 0, 1)
    v = A[i0, j0] * (1 - ax) * (1 - az) + A[i0, j0 + 1] * ax * (1 - az) + A[i0 + 1, j0] * (1 - ax) * az + A[i0 + 1, j0 + 1] * ax * az
    inside = (fx >= 0) & (fx <= len(gx) - 1) & (fz >= 0) & (fz <= len(gz) - 1)
    return np.where(inside, v, 0.0)


def smooth(t):
    t = np.clip(t, 0, 1); return t * t * (3 - 2 * t)


def weight(P):
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    wx = smooth((58 - np.abs(x)) / 12)
    wz = smooth((z - (zme - 10)) / 12) * smooth(((zp + 35) - z) / 12)
    ym = samp(Ym, x, z)
    wy = smooth((y - (ym - 15)) / 6)            # 只動臉表面那層（後腦、耳後不動）
    return wx * wz * wy


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.abspath(SRC))
log = []
for o in bpy.data.objects:
    if o.type != "MESH": continue
    me = o.data
    Mw = np.array(o.matrix_world); Mi = np.linalg.inv(Mw)
    n = len(me.vertices)
    co = np.empty(n * 3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    P = (co @ Mw[:3, :3].T + Mw[:3, 3]) * 1000.0
    w = weight(P)
    if not (w > 1e-4).any(): continue
    dY = w * samp(R, P[:, 0], P[:, 2])
    dl = np.zeros_like(P); dl[:, 1] = dY / 1000.0
    dloc = dl @ Mi[:3, :3].T                       # 世界位移 → 物件座標位移
    if "body" in o.name.lower():
        sel = (w > 0.9) & (np.abs(P[:, 0]) < 40) & (P[:, 2] > zme + 5) & (P[:, 2] < zp + 20)
        off = P[sel, 1] - samp(Ym, P[sel, 0], P[sel, 2])
        log.append("%s：前面頂點跟中性深度圖（probe_base）的差 中位 %+.2f mm、|·| P90 %.2f mm（%d 點）" % (o.name, np.median(off), np.quantile(np.abs(off), .9), sel.sum()))
    if me.shape_keys:
        for kb in me.shape_keys.key_blocks:
            kc = np.empty(n * 3); kb.data.foreach_get("co", kc); kb.data.foreach_set("co", (kc.reshape(-1, 3) + dloc).ravel())
    me.vertices.foreach_set("co", (co + dloc).ravel()); me.update()
    log.append("%s：動了 %d 點，ΔY %.2f～%.2f mm" % (o.name, int((np.abs(dY) > 0.05).sum()), dY.min(), dY.max()))
os.makedirs(os.path.dirname(os.path.abspath(OUTP)), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=os.path.abspath(OUTP), export_format="GLB")
print("\n".join(log))
print("IB_DONE", OUTP)
