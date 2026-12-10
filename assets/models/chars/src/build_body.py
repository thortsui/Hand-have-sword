# 第 1 步：用 MPFB 建人體（設定在 cfg_<CHAR>.py）
# 執行：python run_all.py <CHAR> body   或  set CHAR=01 && blender -b --python build_body.py        （不要 --factory-startup，MPFB 才會載入）
# 輸出：src/work/01-hero_body.blend
import bpy, os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
from mathutils import Vector

import importlib
HS = importlib.import_module("bl_ext.user_default.mpfb.services.humanservice").HumanService
TS = importlib.import_module("bl_ext.user_default.mpfb.services.targetservice").TargetService

CFG = load_cfg()
OUT = work(CFG, "body")
os.makedirs(os.path.dirname(OUT), exist_ok=True)


def tpath(rel):
    for root in (MPFB_SYS + "/targets", MPFB_USER + "/targets"):
        p = os.path.join(root, rel + ".target.gz")
        if os.path.isfile(p):
            return p
    return None


clean_scene()
basemesh = HS.create_human(macro_detail_dict=CFG["macro"])
basemesh.name = CFG["name"] + "_body"
for rel, w in CFG["targets"].items():
    p = tpath(rel)
    if p is None:
        print("!! 找不到目標", rel); continue
    TS.load_target(basemesh, p, weight=w)

# 骨架（含手指）
rig = HS.add_builtin_rig(basemesh, CFG["rig"])
rig.name = CFG["name"] + "_rig"

# 皮膚
HS.set_character_skin(os.path.join(MPFB_USER, CFG["skin"]), basemesh, skin_type="MAKESKIN")

# 眼睛、眉毛、睫毛、頭髮（MPFB 自動貼合＋權重）
parts = {}
for kind, key in (("Eyes", "eyes"), ("Eyebrows", "eyebrows"), ("Eyelashes", "eyelashes"), ("Hair", "hair")):
    obj = HS.add_mhclo_asset(os.path.join(MPFB_USER, CFG[key]), basemesh, asset_type=kind,
                             subdiv_levels=0, material_type="MAKESKIN")
    obj.name = CFG["name"] + "_" + key
    parts[key] = obj
    print("加入", kind, obj.name if obj else None)
hair = parts["hair"]
for m in hair.data.materials:
    if m: m.name = "HAIRBASE"
cards = []
for k, rel in enumerate(CFG["hair_cards"]):
    c = HS.add_mhclo_asset(os.path.join(MPFB_USER, rel), basemesh, asset_type="Hair", subdiv_levels=0, material_type="MAKESKIN")
    c.name = CFG["name"] + "_haircard%d" % k
    for m in c.data.materials:
        if m: m.name = "HAIRCARD%d" % k
    cards.append(c)
    print("加入髮片", c.name)
# 頭髮減面（超過預算才減）
n0 = sum(len(p.vertices) - 2 for p in hair.data.polygons)
if n0 > CFG["hair_tris"]:
    m = hair.modifiers.new("Dec", "DECIMATE"); m.ratio = CFG["hair_tris"] / n0
    bpy.ops.object.select_all(action="DESELECT"); bpy.context.view_layer.objects.active = hair; hair.select_set(True)
    bpy.ops.object.modifier_move_to_index(modifier="Dec", index=0)
    bpy.ops.object.modifier_apply(modifier="Dec")
# 低面數身體代理網格（只當衣服的版型，不匯出）
proxy = HS.add_mhclo_asset(os.path.join(MPFB_USER, CFG.get("proxy", "proxymeshes/male1591/male1591.proxy")), basemesh,
                           asset_type="Proxymeshes", subdiv_levels=0, material_type="NONE")
proxy.name = CFG["name"] + "_proxy"
parts["proxy"] = proxy
for m in list(basemesh.modifiers):
    if m.type == "MASK" and m.invert_vertex_group:
        basemesh.modifiers.remove(m)

# 量測：各物件
bpy.context.view_layer.update()
def bbox_world(o):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = o.evaluated_get(dg); me = ev.to_mesh()
    vs = [o.matrix_world @ v.co for v in me.vertices]
    ev.to_mesh_clear()
    return vs

vs = bbox_world(basemesh)
top = max(v.z for v in vs); bot = min(v.z for v in vs)
print("身高(無髮) =", round(top - bot, 4))

# 等比縮放到目標身高（整副骨架一起縮）
s = CFG["height_m"] / (top - bot)
rig.scale = (s, s, s)
# 面向：MPFB 預設面向 Blender -Y；three.js 要面向 -Z => Blender +Y，所以轉 180°
rig.rotation_euler = (0, 0, math.pi)
bpy.context.view_layer.update()

# 把形狀鍵烘進網格（匯出不要 morph），再套用骨架變換
for o in [basemesh] + [p for p in parts.values() if p]:
    if o.data.shape_keys:
        TS.bake_targets(o)
bpy.ops.object.select_all(action="DESELECT")
rig.select_set(True)
for c in rig.children_recursive:
    c.select_set(True)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

# ---- 頭髮：髮片外推後併成一個物件 ----
hc = rig.data.bones["head"]
hcen = hc.head_local.lerp(hc.tail_local, 0.45)
for c in cards:
    if c.data.shape_keys:
        TS.bake_targets(c)
    for v in c.data.vertices:
        v.co = hcen + (v.co - hcen) * CFG["hair_card_push"]
sys.path.insert(0, SRC)
from hair_cards import grow_hair_cards
gen = grow_hair_cards(hair, rig, CFG["hair_gen"], CFG["name"] + "_hairgen")
cards.append(gen)
if CFG.get("hair_clip"):
    # 底層頭髮前面的瀏海剪掉（z < 門檻、且在額頭前方）→ 露出額頭
    import bmesh as _bm
    zc, yrel = CFG["hair_clip"]
    hbm = _bm.new(); hbm.from_mesh(hair.data)
    kill = [f for f in hbm.faces if f.calc_center_median().z < zc and f.calc_center_median().y > hcen.y + yrel]
    _bm.ops.delete(hbm, geom=kill, context="FACES"); hbm.to_mesh(hair.data); hbm.free()
    print("剪掉底層瀏海面數", len(kill))
if CFG.get("beard"):
    from hair_cards import grow_beard
    bd = grow_beard(basemesh, rig, parts["eyes"], CFG["beard"], CFG["name"] + "_beard")
    if bd: cards.append(bd)
bpy.ops.object.select_all(action="DESELECT")
for c in cards:
    c.select_set(True)
hair.select_set(True); bpy.context.view_layer.objects.active = hair
bpy.ops.object.join()
print("頭髮三角形", tri_count(hair))

# ---- 自然不對稱（直接在網格上做，比 target 準）----
def soft_scale(objs, center, radius, factor, offset=Vector((0, 0, 0))):
    for o in objs:
        for v in o.data.vertices:
            d = (v.co - center).length
            if d < radius:
                w = 0.5 + 0.5 * math.cos(math.pi * d / radius)   # 中心 1 → 邊緣 0
                v.co = center + (v.co - center) * (1 + (factor - 1) * w) + offset * w
        o.data.update()

eyes = parts["eyes"]
ecs = [v.co for v in eyes.data.vertices if v.co.x > 0]          # 角色右眼（+X）
ec = sum(ecs, Vector()) / len(ecs)
EYE_SMALL = CFG.get("eye_small", 0.96)                           # 右眼小（主角 V0.3.1：4%）
soft_scale([basemesh, parts["eyelashes"]], ec, 0.030, EYE_SMALL)   # 眼皮、睫毛平滑縮
for v in eyes.data.vertices:                                     # 眼球本體等比縮
    if v.co.x > 0:
        v.co = ec + (v.co - ec) * EYE_SMALL
eyes.data.update()
# 眉毛：左眉高 1.6 mm、眉尾略往上翹；右眉尾略低
_bt = CFG.get("brow_thick", 1.0)
if _bt != 1.0:                                                   # 眉毛加粗：每邊沿眉心線上下放大
    _bv = parts["eyebrows"].data.vertices
    for sg in (1, -1):
        side = [v for v in _bv if v.co.x * sg > 0]
        for v in side:
            near = [u.co.z for u in side if abs(u.co.x - v.co.x) < 0.004]
            mid = sum(near) / len(near)
            v.co.z = mid + (v.co.z - mid) * _bt
    parts["eyebrows"].data.update()
BL = CFG.get("brow_lift", (0.0016, 0.0012, 0.0008))   # 左眉抬高、左眉尾上翹、右眉尾下降（公尺）
brows = parts["eyebrows"]
for v in brows.data.vertices:
    if v.co.x < 0:
        tail = max(0.0, min(1.0, (-v.co.x - 0.015) / 0.035))
        v.co.z += BL[0] + BL[1] * tail
    else:
        tail = max(0.0, min(1.0, (v.co.x - 0.015) / 0.035))
        v.co.z -= BL[2] * tail
brows.data.update()

# ---- 臉部精修（設定檔 sculpt：在最終座標上做平滑的局部移動／縮放）----
# op: ("move", 中心, 半徑, 位移) / ("scale", 中心, 半徑, (sx, sy, sz))；中心可用 "eye_l" 等錨點＋偏移
# 套用到身體、眉毛、睫毛；眼球整顆跟著中心點的權重平移
def _w(d, r):
    return 0.5 + 0.5 * math.cos(math.pi * d / r) if d < r else 0.0
def _deform(objs, c, r, fn):
    for o in objs:
        for v in o.data.vertices:
            w = _w((v.co - c).length, r)
            if w > 0:
                v.co = v.co.lerp(fn(v.co), w)
        o.data.update()
ANCH = {}
_e = parts["eyes"].data.vertices
for side, sg in (("eye_r", 1), ("eye_l", -1)):
    pts = [v.co for v in _e if v.co.x * sg > 0]
    ANCH[side] = sum(pts, Vector()) / len(pts)
_hb = rig.data.bones["head"]
ANCH["head"] = _hb.head_local.copy()
for op in CFG.get("sculpt", []):
    kind, anchor, off, r, val = op
    c = ANCH[anchor] + Vector(off)
    objs = [basemesh, parts["eyebrows"], parts["eyelashes"]]
    if kind == "move":
        d = Vector(val)
        _deform(objs, c, r, lambda p, d=d: p + d)
        for side in ("eye_r", "eye_l"):
            w = _w((ANCH[side] - c).length, r)
            if w > 0:
                sg = 1 if side == "eye_r" else -1
                for v in _e:
                    if v.co.x * sg > 0:
                        v.co += d * w
        parts["eyes"].data.update()
    elif kind == "scale":
        sv = Vector(val)
        _deform(objs, c, r, lambda p, c=c, sv=sv: c + Vector(((p - c).x * sv.x, (p - c).y * sv.y, (p - c).z * sv.z)))
print("臉部精修", len(CFG.get("sculpt", [])), "項")

# 眼睛大小量測（不對稱確認）
eyes = parts["eyes"]
ev = bbox_world(eyes)
L = [v for v in ev if v.x < 0]; R = [v for v in ev if v.x > 0]   # 面向 +Y 時角色左邊在 -X
def width(vv): return max(v.x for v in vv) - min(v.x for v in vv)
print("眼球寬 左/右 =", round(width(L), 5), round(width(R), 5), "差 %.2f%%" % (100 * (1 - min(width(L), width(R)) / max(width(L), width(R)))))
eb = bbox_world(parts["eyebrows"])
EL = [v for v in eb if v.x < 0]; ER = [v for v in eb if v.x > 0]
print("眉毛最高點 左/右 =", round(max(v.z for v in EL), 4), round(max(v.z for v in ER), 4))
vs = bbox_world(basemesh)
print("最終身高(無髮) =", round(max(v.z for v in vs) - min(v.z for v in vs), 4))
hv = bbox_world(parts["hair"])
print("含頭髮最高 =", round(max(v.z for v in hv), 4))
print("骨頭數 =", len(rig.data.bones))
print("骨頭:", [b.name for b in rig.data.bones])
for o in [basemesh] + list(parts.values()):
    if o is None: continue
    print("三角形", o.name, tri_count(o), [m.name for m in o.data.materials],
          [im.filepath for m in o.data.materials for im in images_in_material(m)])
save(OUT)
print("DONE", OUT)
