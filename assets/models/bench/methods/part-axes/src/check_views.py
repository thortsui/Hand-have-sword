# 防過擬合檢查：參考視角以外的 2 個角度（3/4 背面 yaw 145°、側面 yaw 90°）用 Workbench 算圖，原模型 vs 新模型
# 用法：blender -b -P check_views.py -- <id,...> <輸出資料夾>
import bpy, sys, os, math, json
import numpy as np
from mathutils import Vector
argv = sys.argv[sys.argv.index("--") + 1:]; ids = argv[0].split(","); out = argv[1]; os.makedirs(out, exist_ok=True)
HERE = os.path.dirname(os.path.abspath(__file__)); BENCH = os.path.abspath(os.path.join(HERE, "..", "..", "..")); ROOT = os.path.abspath(os.path.join(BENCH, "..", "..", ".."))
refs = {e["id"]: e for e in json.load(open(os.path.join(BENCH, "bench_refs.json"), encoding="utf8"))["entries"]}
def render(path, png, yaw, elev):
    bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=path)
    sc = bpy.context.scene; pts = []
    for o in sc.objects:
        if o.type == "MESH": pts += [o.matrix_world @ Vector(c) for c in o.bound_box]
    P = np.array([list(p) for p in pts]); lo, hi = P.min(0), P.max(0); c = (lo + hi) / 2; R = np.linalg.norm(hi - lo) / 2
    y, p = math.radians(yaw), math.radians(-elev); d = np.array([-math.sin(y) * math.cos(p), math.cos(y) * math.cos(p), math.sin(p)])
    cd = bpy.data.cameras.new("c"); cd.lens = 50; cd.sensor_width = 36; cam = bpy.data.objects.new("c", cd); sc.collection.objects.link(cam); sc.camera = cam
    loc = c - d * (R / math.sin(math.atan(18 / 50)) * 1.05); cam.location = Vector(loc); cam.rotation_euler = Vector(d).to_track_quat("-Z", "Y").to_euler()
    sc.render.engine = "BLENDER_WORKBENCH"; sc.display.shading.light = "STUDIO"; sc.display.shading.color_type = "MATERIAL"
    sc.display.shading.show_cavity = True; sc.render.resolution_x = sc.render.resolution_y = 320; sc.render.film_transparent = False
    sc.render.filepath = png; bpy.ops.render.render(write_still=True)
for i in ids:
    for tag, path in (("orig", os.path.join(ROOT, refs[i]["model"])), ("new", os.path.join(HERE, "..", i + ".glb"))):
        for vn, yaw, el in (("back34", 145, 15), ("side", 90, 5)):
            render(path, os.path.join(out, "%s_%s_%s.png" % (i, tag, vn)), yaw, el)
