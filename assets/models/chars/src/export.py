# 第 7 步：匯出 GLB（桌機版＋手機版）
# 執行：blender -b work/01-hero_anim.blend --python export.py -- [desktop|mobile]
import bpy, os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
variant = argv[0] if argv else "desktop"
NAME = "hero01"
TRI_MAX = 33800 if variant == "desktop" else 16900
TEX_MAX = 2048 if variant == "desktop" else 1024
OUT = os.path.join(CHARS, "01-hero.glb" if variant == "desktop" else "01-hero_m.glb")

rig = bpy.data.objects[NAME + "_rig"]
meshes = [o for o in rig.children if o.type == "MESH"]
for o in list(bpy.data.objects):
    if o not in meshes and o is not rig:
        bpy.data.objects.remove(o)


def apply_decimate(o, ratio):
    m = o.modifiers.new("Dec", "DECIMATE"); m.ratio = ratio; m.use_collapse_triangulate = True
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = o; o.select_set(True)
    bpy.ops.object.modifier_move_to_index(modifier="Dec", index=0)
    bpy.ops.object.modifier_apply(modifier="Dec")


def total():
    return sum(tri_count(o) for o in meshes)

if variant == "mobile":
    # 手機版：髮片隔一片刪一片（髮片減面會破，所以用刪片的方式）
    import bmesh
    h = bpy.data.objects[NAME + "_hair"]
    ci = [i for i, m in enumerate(h.data.materials) if m and m.name.startswith("M_hair_cards")]
    bm = bmesh.new(); bm.from_mesh(h.data); bm.faces.ensure_lookup_table()
    seen = set(); islands = []
    for f in bm.faces:
        if f.index in seen or f.material_index not in ci: continue
        stack = [f]; isl = []
        while stack:
            g = stack.pop()
            if g.index in seen: continue
            seen.add(g.index); isl.append(g)
            for e in g.edges:
                for g2 in e.link_faces:
                    if g2.index not in seen: stack.append(g2)
        islands.append(isl)
    kill = [f for k, isl in enumerate(islands) if k % 2 == 1 for f in isl]
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(h.data); bm.free()
    print("手機版髮片", len(islands), "→", len(islands) - len(islands) // 2)
t0 = total()
print("原始三角形", t0, {o.name: tri_count(o) for o in meshes})
if t0 > TRI_MAX:
    if variant == "desktop":
        # 減身體（MPFB 頭、手高面數）和頭髮，其他保留
        cand = [bpy.data.objects[NAME + "_body"]]
        ct = sum(tri_count(o) for o in cand)
        r = max(0.35, (ct - (t0 - TRI_MAX)) / ct)
        for o in cand:
            apply_decimate(o, r)
    else:
        big = [o for o in meshes if tri_count(o) > 400 and not o.name.endswith("_hair")]   # 髮片減面會破，不減
        fixed = sum(tri_count(o) for o in meshes if o not in big)
        bt = sum(tri_count(o) for o in big)
        r = max(0.15, (TRI_MAX - fixed) / bt)
        for o in big:
            apply_decimate(o, r)
print("最後三角形", total(), {o.name: tri_count(o) for o in meshes})

# 貼圖大小上限
for im in bpy.data.images:
    if im.users and im.size[0] > TEX_MAX:
        im.scale(TEX_MAX, TEX_MAX)
        print("縮圖", im.name, TEX_MAX)
    if variant == "mobile" and im.users and im.size[0] > 512 and ("weave" in im.name or "leather_n" in im.name):
        im.scale(512, 512)

rig.animation_data.action = None
for tr in rig.animation_data.nla_tracks:
    tr.mute = False
bpy.context.scene.frame_set(0)
bpy.ops.object.select_all(action="DESELECT")
bpy.ops.export_scene.gltf(
    filepath=OUT, export_format="GLB", use_selection=False,
    export_yup=True, export_apply=True, export_texcoords=True, export_normals=True,
    export_tangents=False, export_materials="EXPORT", export_image_format="AUTO", export_jpeg_quality=85,
    export_skins=True, export_all_influences=False, export_animations=True, export_animation_mode="ACTIONS",
    export_force_sampling=True, export_optimize_animation_size=True, export_anim_single_armature=True,
    export_reset_pose_bones=True, export_def_bones=False, export_morph=False, export_lights=False, export_cameras=False,
    export_extras=False)
print("匯出", OUT, "%.2f MB" % (os.path.getsize(OUT) / 1e6))
