# 第 1 步：用 MPFB 建人體（01 主角法師）
# 執行：blender -b --python build_body.py        （不要 --factory-startup，MPFB 才會載入）
# 輸出：src/work/01-hero_body.blend
import bpy, os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
from mathutils import Vector

import importlib
HS = importlib.import_module("bl_ext.user_default.mpfb.services.humanservice").HumanService
TS = importlib.import_module("bl_ext.user_default.mpfb.services.targetservice").TargetService

# ---- 角色設定（其他角色複製這段改數值即可）----
CFG = dict(
    name="hero01",
    macro={"gender": 1.0, "age": 0.478, "muscle": 0.6, "weight": 0.36, "proportions": 0.8,
           "height": 0.42, "cupsize": 0.5, "firmness": 0.5,
           "race": {"asian": 0.72, "caucasian": 0.28, "african": 0.0}},
    height_m=1.70,                      # 頭頂（不含頭髮）高度；頭髮另外約 +2 cm
    # 臉部微調（目標名稱 -> 權重），含自然不對稱
    targets={
        "eyes/r-eye-scale-decr": 0.20,      # 右眼略小（量測後約 4%）
        "asym/asym-brown-1-l": 0.35,        # 左眉略高、形狀不同
        "asym/asym-brown-2-r": 0.25,
        "asym/asym-eye-3-l": 0.15,
        "asym/asym-mouth-1-r": 0.15,
        "asym/asym-jaw-1-l": 0.10,
        "eyebrows/eyebrows-angle-down": 0.25,  # 概念圖眉毛較平直
        # 臉型瘦長、顴骨與下顎線清楚、少稚氣
        "head/head-oval": 0.45,
        "head/head-scale-horiz-decr": 0.22,
        "head/head-scale-vert-incr": 0.12,
        "head/head-fat-decr": 0.5,
        "head/head-age-incr": 0.25,
        "cheek/l-cheek-bones-incr": 0.45, "cheek/r-cheek-bones-incr": 0.40,
        "cheek/l-cheek-volume-decr": 0.5, "cheek/r-cheek-volume-decr": 0.5,
        "cheek/l-cheek-inner-decr": 0.3, "cheek/r-cheek-inner-decr": 0.3,
        "chin/chin-bones-incr": 0.35,
        "chin/chin-height-incr": 0.2,
        "chin/chin-width-decr": 0.1,
        "chin/chin-prominent-incr": 0.15,
        # 鼻樑稍挺、嘴唇自然
        "nose/nose-scale-horiz-decr": 0.15,
        "nose/nose-scale-depth-incr": 0.25,
        "nose/nose-greek-incr": 0.2,
        "nose/nose-point-width-decr": 0.2,
        "mouth/mouth-lowerlip-volume-incr": 0.15,
        "mouth/mouth-upperlip-volume-decr": 0.05,
    },
    skin="skins/young_asian_male/young_asian_male.mhmat",
    eyes="eyes/low-poly/low-poly.mhclo",
    eye_tex="eyes/materials/brown_eye.png",
    eyebrows="eyebrows/eyebrow001/eyebrow001.mhclo",
    eyelashes="eyelashes/eyelashes01/eyelashes01.mhclo",
    # 頭髮三層：實心底層（給體積、不透光）＋ 兩組 alpha 髮片（碎髮、瀏海），最後合成一個物件
    hair="hair/short02/short02.mhclo",
    hair_cards=[],                      # 現在改用自己長的髮片（grow_hair_cards），不用 MPFB 髮片
    hair_card_push=1.015,
    hair_gen=dict(n=700, seed=3, len=(0.055, 0.10), width=(0.014, 0.024), segs=4,
                  min_z={"front": 1.615, "side": 1.555, "back": 1.50}),
    hair_tris=9000,
    hair_tint=(0.10, 0.09, 0.09, 1.0),
    rig="game_engine",
)
OUT = os.path.join(SRC, "work", "01-hero_body.blend")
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
proxy = HS.add_mhclo_asset(os.path.join(MPFB_USER, "proxymeshes/male1591/male1591.proxy"), basemesh,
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
EYE_SMALL = 0.96                                                 # 右眼小 4%
soft_scale([basemesh, parts["eyelashes"]], ec, 0.030, EYE_SMALL)   # 眼皮、睫毛平滑縮
for v in eyes.data.vertices:                                     # 眼球本體等比縮
    if v.co.x > 0:
        v.co = ec + (v.co - ec) * EYE_SMALL
eyes.data.update()
# 眉毛：左眉高 1.6 mm、眉尾略往上翹；右眉尾略低
brows = parts["eyebrows"]
for v in brows.data.vertices:
    if v.co.x < 0:
        tail = max(0.0, min(1.0, (-v.co.x - 0.015) / 0.035))
        v.co.z += 0.0016 + 0.0012 * tail
    else:
        tail = max(0.0, min(1.0, (v.co.x - 0.015) / 0.035))
        v.co.z -= 0.0008 * tail
brows.data.update()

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
