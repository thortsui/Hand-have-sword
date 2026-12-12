# -*- coding: utf-8 -*-
# 防過擬合檢查：參考視角以外的 2 個角度（以場景中心為軸，把參考相機轉 90°＝側面、150°＝接近背面），用 bench 同一套燈光低取樣算圖。
# 用法：blender -b --factory-startup --python offview.py -- <模型> <id> <輸出前綴>   → <前綴>_side.png、<前綴>_back.png
import sys, os, math
import numpy as np
import bpy
HERE = os.path.dirname(os.path.abspath(__file__)); BENCH = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, BENCH)
import types
_pm = types.ModuleType('PIL'); [setattr(_pm, k, None) for k in ('Image', 'ImageDraw', 'ImageFilter', 'ImageFont')]; sys.modules.setdefault('PIL', _pm)
import bench_score as B
a = sys.argv[sys.argv.index("--") + 1:]; model, vid, pre = a
refs = {e["id"]: e for e in B.load_refs()}; e = refs[vid]; v = B.load_views()[vid]
B.bl_import(model); T = B.bl_tris(); B.SAMPLES["scene"] = 24
loc, tgt, lens = B.scene_cam(v)
# 軸心：參考相機前方 8 m 的地面點（場景很大時不要用整個包圍盒中心）
f = B.dir_yp(v["yaw"], 0); c = np.array(loc) + f * 8.0; c[2] = 1.5
for tag, ang in (("side", 90), ("back", 150)):
    r = np.array(loc) - c; th = math.radians(ang); R = np.array([[math.cos(th), -math.sin(th), 0], [math.sin(th), math.cos(th), 0], [0, 0, 1]])
    L = c + R @ r; L[2] = max(L[2], 2.2)
    B.bl_render("scene", L, c, max(lens, 20), 480, 270, pre + "_" + tag + ".png", e)
    for o in [o for o in bpy.data.objects if o.name.startswith(("bench_cam", "key", "fill"))]: bpy.data.objects.remove(o, do_unlink=True)
print("offview", vid, "ok", flush=True)
