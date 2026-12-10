# 檢查：重新匯入 GLB，量骨頭數、動畫、三角形、包圍盒、NaN、貼圖大小
# 執行：python run_all.py <角色> check
import bpy, os, sys, math, json, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
from mathutils import Vector


def glb_json(path):
    with open(path, "rb") as f:
        f.read(12); ln, typ = struct.unpack("<II", f.read(8))
        return json.loads(f.read(ln))


CFG = load_cfg()
for fn in (CFG["file"] + ".glb", CFG["file"] + "_m.glb"):
    path = os.path.join(CHARS, fn)
    if not os.path.isfile(path):
        print("檢查", fn, "不存在"); continue
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=path)
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    meshes = [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith(CFG["name"])]
    arm.animation_data.action = None if arm.animation_data else None
    for pb in arm.pose.bones:
        pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0)
    bpy.context.view_layer.update()
    tris = sum(tri_count(o) for o in meshes)
    lo = Vector((1e9,) * 3); hi = Vector((-1e9,) * 3); nan = 0
    for o in meshes:
        for v in o.data.vertices:
            p = o.matrix_world @ v.co
            if any(math.isnan(c) for c in p): nan += 1; continue
            lo = Vector(map(min, lo, p)); hi = Vector(map(max, hi, p))
    j = glb_json(path)
    anims = [(a["name"], round(max(j["accessors"][s["input"]]["max"][0] for s in a["samplers"]), 3)) for a in j.get("animations", [])]
    joints = len(j["skins"][0]["joints"]) if j.get("skins") else 0
    imgs = [(im.name, im.size[:]) for im in bpy.data.images if im.size[0] > 0]
    exts = j.get("extensionsUsed", [])
    # 臉朝向：鼻尖（頭部最前面的點）在 glTF 的 -Z → Blender 匯入後是 +Y
    print("檢查", fn, "大小 %.2f MB" % (os.path.getsize(path) / 1e6))
    print("檢查 三角形", tris, "骨頭(skin joints)", joints, "Blender 骨頭", len(arm.data.bones), "NaN 頂點", nan)
    print("檢查 包圍盒 min", tuple(round(x, 3) for x in lo), "max", tuple(round(x, 3) for x in hi), "身高 %.3f m" % (hi.z - lo.z))
    print("檢查 動畫", anims)
    print("檢查 貼圖", imgs)
    print("檢查 擴充", exts)
    print("檢查 物件", sorted(o.name for o in meshes))
