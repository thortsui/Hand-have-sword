# 臉部快速預覽（調臉用）：blender -b work/<檔>_body.blend --python face_iter.py -- <輸出前綴>
# 只拍頭部：正面、3/4、側面（Eevee 低取樣），頭髮隱藏
import bpy, os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
from mathutils import Vector
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
prefix = argv[0]
hide_hair = not (len(argv) > 1 and argv[1] == "hair")
CFG = load_cfg()
sc = bpy.context.scene
for o in sc.objects:
    if o.name.endswith(("_proxy",)) or (hide_hair and o.name.endswith("_hair")):
        o.hide_render = True
rig = bpy.data.objects[CFG["name"] + "_rig"]
hb = rig.data.bones["head"]
_ev = bpy.data.objects[CFG["name"] + "_eyes"].data.vertices
fz = sum(v.co.z for v in _ev) / len(_ev) - 0.045
fy = hb.head_local.y + 0.03
sc.render.engine = "BLENDER_EEVEE_NEXT"; sc.eevee.taa_render_samples = 16
sc.render.resolution_x = sc.render.resolution_y = 512
w = sc.world or bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.55, 0.55, 0.57, 1); w.node_tree.nodes["Background"].inputs[1].default_value = 0.6
sc.view_settings.view_transform = "AgX"
for nm, rot, en in (("key", (50, 0, 150), 3.5), ("fill", (60, 0, -140), 1.2), ("rim", (60, 0, 20), 2.0)):
    ld = bpy.data.lights.new(nm, "SUN"); ld.energy = en; lo = bpy.data.objects.new(nm, ld); sc.collection.objects.link(lo)
    lo.rotation_euler = [math.radians(a) for a in rot]
cd = bpy.data.cameras.new("c"); cam = bpy.data.objects.new("c", cd); sc.collection.objects.link(cam); sc.camera = cam; cd.lens = 85
for name, az in (("f", 0), ("q", 35), ("s", 85)):
    a = math.radians(az); cam.location = Vector((0.6 * math.sin(a), fy + 0.6 * math.cos(a), fz + 0.01))
    cam.rotation_euler = (Vector((0, fy, fz)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = prefix + "-" + name + ".png"; bpy.ops.render.render(write_still=True)
