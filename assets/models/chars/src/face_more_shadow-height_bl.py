# 陰影測高（shadow-height）用的「硬光標準答案算圖」：Cycles＋太陽燈（物理正確的投影陰影），光固定在世界座標（像真的拍照：
#   一盞主光從前上方偏角色右邊打，人不動、相機換角度）。相機＝truth.json 的 front／q34L／q34R（正交，跟工具同一套）。
#   原本 GT 算圖是 Workbench（陰影方向跟著相機、明暗跟陰影不同一盞光）→ 這組是補「光源物理一致」的情境。
#   blender-run -b --factory-startup --python face_more_shadow-height_bl.py -- --gtw <gt_work> --out <輸出夾> --heads t01,.. [--az 20 --el 35 --samples 32]
import bpy, sys, os, json, math
import numpy as np
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
A = {}
it = iter(argv)
for s in it:
    if s.startswith("--"): A[s[2:]] = next(it, "1")
GTW = A["gtw"]; OUTD = A["out"]
truth = json.load(open(os.path.join(GTW, "truth.json"), encoding="utf-8"))
heads = A.get("heads", "t01").split(",")
views = A.get("views", "front,q34L,q34R").split(",")
AZ, EL = float(A.get("az", 20)), float(A.get("el", 35))
SIZE = 1408
C0 = np.array([0.0, 140.0, 1560.0])

sc = bpy.context.scene
for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"; sc.cycles.samples = int(A.get("samples", 32)); sc.cycles.use_adaptive_sampling = True
try: sc.cycles.use_denoising = False
except Exception: pass
sc.render.resolution_x = sc.render.resolution_y = SIZE
sc.render.resolution_percentage = 100
sc.render.film_transparent = True
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"
sc.view_settings.view_transform = "Standard"
sc.world = bpy.data.worlds.new("w"); sc.world.use_nodes = True
bg = next(n for n in sc.world.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs[0].default_value = (1, 1, 1, 1); bg.inputs[1].default_value = float(A.get("amb", 0.25))

# 太陽：指向光的方向（模型座標 +X 角色右、+Y 前、+Z 上）
l = np.array([math.sin(math.radians(AZ)) * math.cos(math.radians(EL)), math.cos(math.radians(AZ)) * math.cos(math.radians(EL)), math.sin(math.radians(EL))])
sun_d = bpy.data.lights.new("sun", "SUN"); sun_d.energy = float(A.get("sun", 3.0)); sun_d.angle = math.radians(float(A.get("ang", 0.5)))
sun = bpy.data.objects.new("sun", sun_d); sc.collection.objects.link(sun)
sun.rotation_euler = Vector((-l).tolist()).to_track_quat("-Z", "Y").to_euler()

cam_data = bpy.data.cameras.new("cam"); cam = bpy.data.objects.new("cam", cam_data); sc.collection.objects.link(cam); sc.camera = cam
cam_data.clip_start = 1.0; cam_data.clip_end = 100000.0; cam_data.sensor_fit = "HORIZONTAL"; cam_data.sensor_width = 36.0


def mat(name, rgb):
    m = bpy.data.materials.new(name); m.use_nodes = True
    p = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    p.inputs["Base Color"].default_value = (*rgb, 1.0); p.inputs["Roughness"].default_value = 0.6
    return m


M_SKIN = mat("skin", (0.62, 0.60, 0.58)); M_EYE = mat("eye", (0.85, 0.85, 0.83))


def build(h):
    D = np.load(os.path.join(GTW, "heads", h + ".npz"))
    V = D["V"].astype(float); T = D["T"]; TP = D["TP"]
    me = bpy.data.meshes.new(h); me.from_pydata(V.tolist(), [], T.tolist()); me.update()
    ob = bpy.data.objects.new(h, me); sc.collection.objects.link(ob)
    for m in (M_SKIN, M_EYE): ob.data.materials.append(m)
    me.polygons.foreach_set("material_index", np.array([0 if p in ("face", "head") else 1 for p in TP], np.int32))
    me.polygons.foreach_set("use_smooth", np.ones(len(T), bool)); me.update()
    return ob


def set_cam(c):
    R = np.array(c["R"]); s = c["s"]; t = np.array(c["t"])
    rot = Matrix([[R[0][i], -R[1][i], -R[2][i]] for i in range(3)])
    cam_data.type = "ORTHO"; cam_data.ortho_scale = SIZE / s
    pos = C0 - 2000.0 * R[2]
    Mx = rot.to_4x4(); Mx.translation = Vector(pos.tolist()); cam.matrix_world = Mx
    cam_data.shift_x = -(t[0] - SIZE / 2) / SIZE
    cam_data.shift_y = (t[1] - SIZE / 2) / SIZE


for h in heads:
    ob = build(h)
    od = os.path.join(OUTD, h); os.makedirs(od, exist_ok=True)
    for v in views:
        set_cam(truth["cams"][v]); bpy.context.view_layer.update()
        sc.render.filepath = os.path.join(od, v + ".png")
        bpy.ops.render.render(write_still=True)
        print("render", h, v, flush=True)
    bpy.data.objects.remove(ob, do_unlink=True)
json.dump(dict(az=AZ, el=EL, l=l.tolist()), open(os.path.join(OUTD, "sun.json"), "w"))
print("SUN_DONE")
