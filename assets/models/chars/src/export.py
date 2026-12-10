# 第 7 步：匯出 GLB（桌機版＋手機版）
# 執行：python run_all.py <角色> export   （或 blender -b work/<檔>_anim.blend --python export.py -- [desktop|mobile]）
# 減面策略（V0.3.2 起）：
#   頭部（body 中 z > head_z 的面）不減（手機版減到 head_ratio_m）→ 臉不再被簡化
#   預算不夠時依序減：身體其他部分（手、前臂）→ decimate_tiers 第 1 組（被蓋住較多的衣服）→ 第 2 組 → 其他所有物件
#   髮片減面會破：手機版改成「隔一片刪一片」，實心底層頭髮另外減面
import bpy, bmesh, os, sys, math
from mathutils import Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
variant = argv[0] if argv else "desktop"
CFG = load_cfg()
NAME = CFG["name"]
TRI_MAX = 33800 if variant == "desktop" else 16900
TEX_MAX = 2048 if variant == "desktop" else 1024
OUT = os.path.join(CHARS, CFG["file"] + (".glb" if variant == "desktop" else "_m.glb"))
HEAD_Z = CFG.get("head_z", 1.43)

rig = bpy.data.objects[NAME + "_rig"]
meshes = [o for o in rig.children if o.type == "MESH"]
for o in list(bpy.data.objects):
    if o not in meshes and o is not rig:
        bpy.data.objects.remove(o)
O = lambda n: bpy.data.objects.get(NAME + "_" + n)
body = O("body")
hair = O("hair")


def total():
    return sum(tri_count(o) for o in meshes)


def face_tris(o, pred):
    o.data.calc_loop_triangles()
    return sum(1 for t in o.data.loop_triangles if pred(o.data.polygons[t.polygon_index]))


def decimate_sel(o, pred, ratio):
    """只減選到的面（編輯模式 mesh.decimate），其他面不動。"""
    if ratio >= 0.999:
        return
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = o; o.select_set(True)
    for p in o.data.polygons:
        p.select = bool(pred(p))
    for e in o.data.edges:
        e.select = False
    for v in o.data.vertices:
        v.select = False
    for p in o.data.polygons:
        if p.select:
            for vi in p.vertices:
                o.data.vertices[vi].select = True
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_mode(type="FACE")
    bpy.ops.mesh.decimate(ratio=max(0.05, ratio))
    bpy.ops.object.mode_set(mode="OBJECT")
    o.select_set(False)


ALL = lambda p: True
is_head = lambda p: p.center.z > HEAD_Z
not_head = lambda p: p.center.z <= HEAD_Z

if variant == "mobile" and hair is not None:
    # 手機版：髮片隔一片刪一片
    ci = [i for i, m in enumerate(hair.data.materials) if m and m.name.startswith("M_hair_cards")]
    bm = bmesh.new(); bm.from_mesh(hair.data); bm.faces.ensure_lookup_table()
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
    keep = CFG.get("hair_keep_m", 0.5)
    fz = CFG.get("hair_keep_front_m")          # (z 上限, y 下限)：額前瀏海整片保留，手機版也不稀
    def _front(isl):
        return fz and min(v.co.z for f in isl for v in f.verts) < fz[0] and min(v.co.y for f in isl for v in f.verts) > fz[1]
    kill = []; acc = 0.0; nkill = 0
    for isl in islands:
        if _front(isl): continue
        acc += 1 - keep
        if acc >= 1.0:
            acc -= 1.0; kill.extend(isl); nkill += 1
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(hair.data); bm.free()
    print("手機版髮片", len(islands), "→", len(islands) - nkill)
    base_i = {i for i, m in enumerate(hair.data.materials) if m and not m.name.startswith("M_hair_cards")}
    decimate_sel(hair, lambda p: p.material_index in base_i, CFG.get("hair_base_ratio_m", 0.5))

t0 = total()
print("原始三角形", t0, {o.name: tri_count(o) for o in meshes})
if variant == "mobile":
    decimate_sel(body, is_head, CFG.get("head_ratio_m", 0.55))

# 依序減面
tiers = [[(body, not_head)]]
named = set()
for tier in CFG.get("decimate_tiers", []):
    objs = [O(n) for n in tier if O(n) is not None]
    named |= set(objs)
    tiers.append([(o, ALL) for o in objs])
rest = [o for o in meshes if o not in named and o not in (body, hair) and tri_count(o) > 300]
tiers.append([(o, ALL) for o in rest])
MIN_R = 0.40 if variant == "desktop" else 0.18
for tier in tiers:
    need = total() - TRI_MAX + 40       # 減面結果常比比例多幾個，留一點餘裕
    if need <= 0:
        break
    have = sum(face_tris(o, pr) for o, pr in tier)
    if have <= 0:
        continue
    r = max(MIN_R, (have - need) / have)
    for o, pr in tier:
        decimate_sel(o, pr, r)
    print("減面", [o.name for o, _ in tier], "比例 %.2f" % r, "→ 總數", total())
if total() > TRI_MAX:
    print("!! 超過三角形預算", total())
print("頭部三角形", face_tris(body, is_head))
print("最後三角形", total(), {o.name: tri_count(o) for o in meshes})

# 貼圖大小上限
for im in bpy.data.images:
    if im.users and im.size[0] > TEX_MAX:
        im.scale(TEX_MAX, max(1, im.size[1] * TEX_MAX // im.size[0]))
        print("縮圖", im.name, TEX_MAX)
    if variant == "mobile" and im.users and im.size[0] > 512 and ("weave" in im.name or "leather_n" in im.name):
        im.scale(512, 512)

# 臉部循環 r03：髮片法線改成「從頭中心往外」為主（k）＋髮片本身法線（1-k）→ 整頭像一團體積在受光，
# 側面髮片不會因為補光掠射角反成一大片灰白（glTF 會帶自訂法線匯出）
hn = CFG.get("hair_radial_normals")
if hn and hair is not None:
    ci = {i for i, m in enumerate(hair.data.materials) if m and m.name.startswith("M_hair_cards")}
    hb_ = rig.data.bones["head"]
    hc_ = rig.matrix_world @ hb_.head_local.lerp(hb_.tail_local, 0.45) + Vector(hn.get("offset", (0.0, 0.0, 0.0)))
    me = hair.data; mw = hair.matrix_world; m3 = mw.to_3x3(); inv3 = m3.inverted()
    nl = []
    for p in me.polygons:
        for li in p.loop_indices:
            v = me.vertices[me.loops[li].vertex_index]
            if p.material_index in ci:
                # 用頂點法線（同一個頂點各面一樣）→ glTF 不會因為法線不同把頂點拆開
                fn = (m3 @ v.normal).normalized()
                r = mw @ v.co - hc_; r.z *= hn.get("zs", 0.7); r.normalize()
                f2 = fn if fn.dot(r) >= 0 else -fn
                n = (r * hn.get("k", 0.75) + f2 * (1 - hn.get("k", 0.75))).normalized()
                nl.append((inv3 @ n).normalized())
            else:
                nl.append(me.loops[li].normal.copy())
    me.normals_split_custom_set(nl)
    print("髮片自訂法線（往外）", sum(1 for p in me.polygons if p.material_index in ci), "面")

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
