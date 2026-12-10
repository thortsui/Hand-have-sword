# 預覽渲染（Eevee 低取樣或 Workbench，640x480）
# 用法：blender -b <檔.blend 或空> --python preview.py -- <輸出前綴> [workbench|eevee] [glb路徑] [views...]
# views：front side back q34 face walk cast
import bpy, os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
CFG = load_cfg()
if argv and argv[0] == "auto":
    # python run_all.py <角色> preview：拍桌機版 GLB，視角用 CFG["preview_views"]
    prefix = os.path.join(PREVIEW, CFG["file"]); engine = "eevee"
    glb = os.path.join(CHARS, CFG["file"] + ".glb")
    views = CFG.get("preview_views", ["front", "q34", "face", "walk"])
else:
    prefix = argv[0] if argv else os.path.join(PREVIEW, CFG["file"])
    engine = argv[1] if len(argv) > 1 else "eevee"
    glb = argv[2] if len(argv) > 2 and argv[2] != "-" else None
    views = argv[3:] or ["front", "side", "back", "q34", "face"]

if glb:
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb)

sc = bpy.context.scene
for o in list(sc.objects):
    if o.type in ("CAMERA", "LIGHT"):
        bpy.data.objects.remove(o)
    elif o.name.endswith("_proxy"):
        o.hide_render = True
sc.render.resolution_x, sc.render.resolution_y = 640, 480
sc.render.film_transparent = False
if engine == "workbench":
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"
    sc.display.shading.color_type = "RANDOM"
else:
    sc.render.engine = "BLENDER_EEVEE_NEXT"
    sc.eevee.taa_render_samples = 16
    try:
        sc.eevee.use_shadows = True
        sc.eevee.use_raytracing = False
    except Exception:
        pass
w = bpy.data.worlds.new("W") if not sc.world else sc.world
sc.world = w; w.use_nodes = True
bg = w.node_tree.nodes.get("Background")
bg.inputs[0].default_value = (0.55, 0.55, 0.57, 1); bg.inputs[1].default_value = 0.6
sc.view_settings.view_transform = "AgX" if engine != "workbench" else "Standard"

def light(name, rot, energy, size=2.0):
    ld = bpy.data.lights.new(name, "SUN"); ld.energy = energy; ld.angle = math.radians(size)
    lo = bpy.data.objects.new(name, ld); sc.collection.objects.link(lo)
    lo.rotation_euler = [math.radians(a) for a in rot]
light("key", (50, 0, 150), 3.5)      # 角色面向 +Y：燈從前右上
light("fill", (60, 0, -140), 1.2)
light("rim", (60, 0, 20), 2.0)

cam_d = bpy.data.cameras.new("cam"); cam = bpy.data.objects.new("cam", cam_d)
sc.collection.objects.link(cam); sc.camera = cam

def shoot(name, az_deg, height, dist, target_z, lens=50):
    a = math.radians(az_deg)          # 0 = 正面（角色面向 +Y，所以相機在 +Y）
    cam.location = Vector((dist * math.sin(a), dist * math.cos(a), height))
    d = Vector((0, 0, target_z)) - cam.location
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    cam_d.lens = lens
    sc.render.filepath = prefix + "-" + name + ".png"
    bpy.ops.render.render(write_still=True)
    print("渲染", sc.render.filepath)

arm = next((o for o in sc.objects if o.type == "ARMATURE"), None)

def set_action(nm, frac):
    if not arm: return False
    act = bpy.data.actions.get(nm) or next((a for a in bpy.data.actions if a.name.startswith(nm + "_") or a.name == nm), None)
    if not act: return False
    arm.animation_data_create(); arm.animation_data.action = act
    f0, f1 = act.frame_range
    sc.frame_set(int(round(f0 + (f1 - f0) * frac)))
    return True

def rest():
    if arm and arm.animation_data:
        arm.animation_data.action = None
        for tr in arm.animation_data.nla_tracks: tr.mute = True
    if arm:
        for pb in arm.pose.bones:
            pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0)
    sc.frame_set(0)

for v in views:
    if v in ("front", "side", "back", "q34", "face", "face_hd"):
        rest()
        if CFG.get("preview_pose"):          # 例如拿著花籃的角色：正面圖用 idle 第 0 格
            set_action(CFG["preview_pose"], 0.0)
    if v == "front": shoot("front", 0, 1.0, 4.2, 0.88)
    elif v == "side": shoot("side", 90, 1.0, 4.2, 0.88)
    elif v == "back": shoot("back", 180, 1.0, 4.2, 0.88)
    elif v == "q34": shoot("q34", 35, 1.2, 4.2, 0.88)
    elif v == "face":
        fz = CFG.get("face_z", 1.58)
        shoot("face", 12, fz, 0.75, fz, lens=60)
    elif v == "face_hd":
        fz = CFG.get("face_z", 1.58)
        shoot("face_hd", 8, fz, 0.55, fz - 0.01, lens=85)
    elif v in ("walk", "cast", "idle", "wave", "talk", "enter", "walk_happy", "lean_out"):
        for k, fr in enumerate((0.0, 0.25, 0.5, 0.75)):
            if set_action(v, fr):
                shoot("%s%d" % (v, k + 1), 60 if v != "cast" else 30, 1.1, 4.4, 0.85)
