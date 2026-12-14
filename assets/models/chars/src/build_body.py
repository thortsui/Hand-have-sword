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
BC = CFG.get("body_calib") or {}
if BC:
    # 全身比例校準（2026-12-11，body_measure/CALIB.md）：腿長類 target（measure-upperleg-height-incr）不會帶動 MPFB 的輔助網格
    # （helper：衣服輔助、關節方塊），整個網格的包圍盒會被輔助網格的腳底拉低 → 身高改成只用 "body" 頂點群組量
    _gi = basemesh.vertex_groups["body"].index
    _dg = bpy.context.evaluated_depsgraph_get(); _ev = basemesh.evaluated_get(_dg); _me = _ev.to_mesh()
    _bz = [(basemesh.matrix_world @ _me.vertices[v.index].co).z for v in basemesh.data.vertices
           if any(g.group == _gi and g.weight > 0.5 for g in v.groups)]
    _ev.to_mesh_clear()
    top, bot = max(_bz), min(_bz)
    print("身高(無髮，只算 body 群組) =", round(top - bot, 4))

# 等比縮放到目標身高（整副骨架一起縮）
s = CFG["height_m"] / (top - bot)
rig.scale = (s, s, s)
# 面向：MPFB 預設面向 Blender -Y；three.js 要面向 -Z => Blender +Y，所以轉 180°
rig.rotation_euler = (0, 0, math.pi)
if BC:
    rig.location = (0, 0, -bot * s)      # 腿長 target 會讓腳底低於原點 → 抬回地面（腳底 z＝0）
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
bpy.ops.object.transform_apply(location=bool(BC), rotation=True, scale=True)

# ---- 全身比例校準：頭部錨點平移（body_calib["head_anchor"]）----
# 臉部打草稿（晶格、大面、五官、頭髮）的控制點都是「校準前那副身體」的世界座標（瞳孔 z 1.5856 等）。身體比例／身高改了以後，
# 頭會整個往上（身高 1.70 → 1.715 約 +13 mm）。這裡先把整個人（骨架＋所有網格）平移，讓眼球中心回到校準前的位置，
# 做完臉部打草稿和頭髮再平移回去（純平移，網格形狀不變）。
_HSHIFT = None
def _shift_all(d):
    bpy.ops.object.select_all(action="DESELECT")
    rig.location = rig.location + Vector(d); rig.select_set(True)
    for c in rig.children_recursive: c.select_set(True)
    for o in bpy.data.objects:
        if o.type == "MESH" and o not in rig.children_recursive:
            o.location = o.location + Vector(d); o.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.context.view_layer.update()
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
if BC.get("head_anchor") and CFG.get("sketch_lattice"):
    _ec = [parts["eyes"].matrix_world @ v.co for v in parts["eyes"].data.vertices]
    _cur = sum(_ec, Vector()) / len(_ec)
    _HSHIFT = _cur - Vector(BC["head_anchor"])
    _HSHIFT.x = 0.0
    print("頭部錨點：眼球中心 %s → 參考 %s，先平移 %s mm" % (tuple(round(c * 1000, 2) for c in _cur), BC["head_anchor"], tuple(round(-c * 1000, 2) for c in _HSHIFT)))
    _shift_all(-_HSHIFT)

# ---- 打草稿第 2 步（FACE_MODE=sketch）：包覆晶格變形整顆頭（只管外輪廓，五官整塊跟著動；face_sketch.py）----
if CFG.get("sketch_lattice"):
    import face_sketch
    if os.environ.get("SKETCH_DUMP"):          # 給 face_sketch_fit.py 解晶格用：晶格之前的狀態
        bpy.ops.wm.save_as_mainfile(filepath=work(CFG, "prelattice"), copy=True)
        print("晶格前存檔", work(CFG, "prelattice"))
    face_sketch.apply_lattice(basemesh, parts, CFG)
    if os.environ.get("SKETCH_SAVE_STEPS"):    # 校準 2a：存每一步的中間檔（評估第 2、3 步用）
        bpy.ops.wm.save_as_mainfile(filepath=work(CFG, "s2body"), copy=True); print("第 2 步存檔", work(CFG, "s2body"))
    # ---- 打草稿第 3 步：大面（下顎下緣切面、頸頦角、各塊面；五官遮罩固定；face_sketch_planes.py）----
    if CFG.get("sketch_planes"):
        import face_sketch_planes
        face_sketch_planes.apply_planes(basemesh, parts, CFG)
        if CFG["sketch_planes"].get("crown"):          # 校準 2a：頭蓋加密＋平滑（H6 頭頂網格稜角）
            face_sketch_planes.densify_crown(basemesh, parts, CFG)
        if CFG["sketch_planes"].get("crown_shape"):    # 校準 2b：頭頂弧形（H2b，分段橢球投影）
            face_sketch_planes.shape_crown(basemesh, parts, CFG)
        if os.environ.get("SKETCH_SAVE_STEPS"):
            bpy.ops.wm.save_as_mainfile(filepath=work(CFG, "s3body"), copy=True); print("第 3 步存檔", work(CFG, "s3body"))
    # ---- 打草稿第 4 步：五官定位（五官整塊平移＋等比縮放、調和內插銜接；大面不動；face_sketch_features.py）----
    if CFG.get("sketch_features"):
        import face_sketch_features
        face_sketch_features.apply_features(basemesh, parts, CFG)
        if os.environ.get("SKETCH_SAVE_STEPS"):    # 主角新臉（2026-12-14）：第 4 步存檔（平移回去之前，輔助線座標）
            bpy.ops.wm.save_as_mainfile(filepath=work(CFG, "s4body"), copy=True); print("第 4 步存檔", work(CFG, "s4body"))
    # ---- 打草稿第 5 步：五官形狀（5a 眼型：眼球重做、眼裂、眼皮貼合、雙眼皮、淚阜、睫毛；face_sketch_shapes.py）----
    if CFG.get("sketch_shapes"):
        import face_sketch_shapes
        face_sketch_shapes.apply_shapes(basemesh, parts, CFG)
        if os.environ.get("SKETCH_SAVE_STEPS"):    # 主角新臉（2026-12-14）：第 5 步存檔
            bpy.ops.wm.save_as_mainfile(filepath=work(CFG, "s5body"), copy=True); print("第 5 步存檔", work(CFG, "s5body"))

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
if CFG.get("hair_cap"):
    # V0.3.3（主角）：底層縮成貼頭皮的髮帽，髮片沿頭皮長（細碎、有層次）
    from hair_cards import make_hair_cap, grow_hair_locks
    _cap = dict(CFG["hair_cap"]); _cap.setdefault("head_y", hcen.y)
    make_hair_cap(hair, basemesh, _cap)
    gen = grow_hair_locks(hair, basemesh, rig, CFG["hair_gen"], CFG["name"] + "_hairgen")
else:
    gen = grow_hair_cards(hair, rig, CFG["hair_gen"], CFG["name"] + "_hairgen")
cards.append(gen)
if CFG.get("hair_clip"):
    # 底層頭髮前面的瀏海剪掉（z < 門檻、且在額頭前方）→ 露出額頭
    import bmesh as _bm
    # 2026-12-12（21 劍聖）：hair_clip 也可以是多組 [(zc, yrel), …]（任一組成立就剪）；原本單組的寫法不變
    _hc = CFG["hair_clip"] if isinstance(CFG["hair_clip"][0], (tuple, list)) else [CFG["hair_clip"]]
    hbm = _bm.new(); hbm.from_mesh(hair.data)
    kill = [f for f in hbm.faces if any(f.calc_center_median().z < zc and f.calc_center_median().y > hcen.y + yrel for zc, yrel in _hc)]
    _bm.ops.delete(hbm, geom=kill, context="FACES"); hbm.to_mesh(hair.data); hbm.free()
    print("剪掉底層瀏海面數", len(kill))
if CFG.get("hair_clip_low"):
    # 2026-12-12（14 小孩）：底層頭髮太長 → 剪掉面中心 z < 門檻的部分（做及肩髮）。沒設這個鍵的角色完全不受影響。
    import bmesh as _bm
    hbm = _bm.new(); hbm.from_mesh(hair.data)
    kill = [f for f in hbm.faces if f.calc_center_median().z < CFG["hair_clip_low"]]
    _bm.ops.delete(hbm, geom=kill, context="FACES"); hbm.to_mesh(hair.data); hbm.free()
    print("剪掉底層長髮面數", len(kill))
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
# ---- V0.3.3：眼裂放大（兩眼同時，非等比：橫向 sx、縱向 sz；眼球本體等比 ball）----
EG = CFG.get("eye_grow")
if EG:
    sx, sz = EG.get("sx", 1.0), EG.get("sz", 1.0)
    for sg in (1, -1):
        pts = [v.co for v in eyes.data.vertices if v.co.x * sg > 0]
        c = sum(pts, Vector()) / len(pts) + Vector(EG.get("off", (0, 0, 0))) * Vector((sg, 1, 1))
        r = EG.get("r", 0.028)
        for o in (basemesh, parts["eyelashes"], parts["eyebrows"]):
            for v in o.data.vertices:
                d = (v.co - c).length
                if d < r and v.co.x * sg > -0.005:
                    w = 0.5 + 0.5 * math.cos(math.pi * d / r)
                    dv = v.co - c
                    v.co = c + Vector((dv.x * (1 + (sx - 1) * w), dv.y, dv.z * (1 + (sz - 1) * w)))
            o.data.update()
        ec0 = sum(pts, Vector()) / len(pts)
        for v in eyes.data.vertices:
            if v.co.x * sg > 0:
                v.co = ec0 + (v.co - ec0) * EG.get("ball", 1.0)
    eyes.data.update()
    print("眼裂放大", sx, sz, "眼球", EG.get("ball", 1.0))

# ---- 臉部循環 r01：嘴型重塑（嘴寬縮小、上下唇變薄、人中加深、下唇下方凹陷）----
# 在嘴唇閉合之前做，閉合會沿新的唇縫再壓一次。座標：+X 角色右、+Y 前、+Z 上。
MR = CFG.get("mouth_reshape")
if MR:
    _ev = [v.co for v in eyes.data.vertices]
    ez = sum(v.z for v in _ev) / len(_ev)
    bme = basemesh.data
    seam = ez + MR["seam_dz"]
    _lm = {i for i, m in enumerate(bme.materials) if m and m.name.lower().endswith("lips")}
    _lv = set()
    for p in bme.polygons:
        if p.material_index in _lm: _lv |= set(p.vertices)
    _lp = [bme.vertices[i].co for i in _lv]
    hw0 = max(abs(c.x) for c in _lp)                                   # 嘴角（嘴唇面最外側）
    _c = [c for c in _lp if abs(c.x) < 0.003]
    up0 = max(c.z for c in _c) - seam; lo0 = seam - min(c.z for c in _c)   # 中間的上唇／下唇高度
    def _sm(t):
        t = max(0.0, min(1.0, t)); return t * t * (3 - 2 * t)
    # 1) 嘴寬：|x| ≤ 嘴角 的部分 x 乘 sx，往外 fx 內漸弱；z 方向在嘴唇帶 ±2 mm 內全效、往外 fz 漸弱
    sx = MR.get("width", 0.8); fx = MR.get("fx", 0.014); fz = MR.get("fz", 0.010)
    ztop, zbot = seam + up0 + 0.002, seam - lo0 - 0.002
    # 正面輪廓：唇縫高度附近每 2 mm 一格的最前 y（嘴角往內移時，y 跟著臉的弧度往前）
    prof = {}
    for v in bme.vertices:
        c = v.co
        if abs(c.z - seam) < 0.006 and c.y > 0.08:
            b = int(round(abs(c.x) / 0.002)); prof[b] = max(prof.get(b, -1), c.y)
    def py(ax):
        b = int(round(ax / 0.002))
        while b not in prof and b > 0: b -= 1
        return prof.get(b, 0.0)
    nmv = 0
    for v in bme.vertices:
        c = v.co
        if c.y < 0.08 or abs(c.x) > hw0 + fx: continue
        wz = 1.0 if zbot <= c.z <= ztop else 1 - _sm((max(zbot - c.z, c.z - ztop)) / fz)
        if wz <= 0: continue
        ax = abs(c.x)
        nx = ax * sx if ax <= hw0 else ax - hw0 * (1 - sx) * (1 - _sm((ax - hw0) / fx))
        nx = ax + (nx - ax) * wz
        dy = (py(nx) - py(ax)) * MR.get("follow_y", 1.0) if c.y > py(ax) - 0.012 else 0.0
        c.x = math.copysign(nx, c.x); c.y += dy; nmv += 1
    hw1 = hw0 * sx
    # 2) 唇高：往唇縫壓（上唇高 → up_h、下唇高 → lo_h），唇緣外的皮膚 fu／fl 內漸弱（被拉長，不會折）
    su = MR.get("up_h", 0.0055) / up0; sl = MR.get("lo_h", 0.0075) / lo0
    fu = MR.get("fu", 0.014); fl = MR.get("fl", 0.012); fxx = MR.get("fx2", 0.008)
    for v in bme.vertices:
        c = v.co
        if c.y < 0.08: continue
        ax = abs(c.x)
        wx = 1.0 if ax <= hw1 + 0.003 else 1 - _sm((ax - hw1 - 0.003) / fxx)
        if wx <= 0: continue
        d = c.z - seam
        if d >= 0:
            nd = d * su if d <= up0 else d - up0 * (1 - su) * (1 - _sm((d - up0) / fu))
        else:
            nd = d * sl if -d <= lo0 else d + lo0 * (1 - sl) * (1 - _sm((-d - lo0) / fl))
        c.z = seam + d + (nd - d) * wx
    # 2b) 唇的前凸量（相對唇縫凹處）乘 protrude：唇變薄時不要變成往前突的鳥嘴
    sp = MR.get("protrude", 1.0)
    spu, spl = (sp, sp) if not isinstance(sp, (tuple, list)) else sp   # (上唇, 下唇)
    if (spu, spl) != (1.0, 1.0):
        top_y = {}; dip = {}
        for v in bme.vertices:
            c = v.co
            if c.y > 0.08 and abs(c.z - seam) < 0.008:
                b = int(round(c.x / 0.002)); top_y[b] = max(top_y.get(b, -1), c.y)
        for v in bme.vertices:
            c = v.co
            b = int(round(c.x / 0.002))
            if b in top_y and abs(c.z - seam) < 0.0015 and c.y > top_y[b] - 0.008:
                dip[b] = min(dip.get(b, 9), c.y)
        ub_, lb_ = seam + MR.get("up_h", 0.0055), seam - MR.get("lo_h", 0.0075)
        for v in bme.vertices:
            c = v.co
            b = int(round(c.x / 0.002))
            if b not in dip or c.y <= dip[b] or abs(c.x) > hw1 + 0.004: continue
            if c.y < top_y[b] - 0.010: continue
            wz = 1.0 if lb_ <= c.z <= ub_ else 1 - _sm((max(lb_ - c.z, c.z - ub_)) / 0.003)
            wx = 1.0 if abs(c.x) <= hw1 else 1 - _sm((abs(c.x) - hw1) / 0.004)
            k_ = spu if c.z >= seam else spl
            c.y = dip[b] + (c.y - dip[b]) * (1 + (k_ - 1) * wz * wx)
    # 3) 人中加深、下唇下方凹陷（往後推）
    ph = MR.get("philtrum", (0.001, 0.0035, 0.0015, 0.024))    # (深, 半寬, 唇緣上方起點, 頂端)
    sul = MR.get("sulcus", (0.0015, 0.016, 0.004, 0.0045))      # (深, 半寬, 唇緣下方距離, z 半徑)
    ub = seam + MR.get("up_h", 0.0055); lb = seam - MR.get("lo_h", 0.0075)
    for v in bme.vertices:
        c = v.co
        if c.y < 0.10: continue
        ax = abs(c.x)
        # 人中：中線凹槽，上下兩端漸弱
        if ax < ph[1] * 1.6 and ub + ph[2] * 0.3 < c.z < seam + ph[3]:
            wx = 0.5 + 0.5 * math.cos(math.pi * min(1.0, ax / (ph[1] * 1.6)))
            t = (c.z - ub) / (seam + ph[3] - ub)
            wz = _sm(t / 0.25) * (1 - _sm((t - 0.7) / 0.3))
            c.y -= ph[0] * wx * wz
        # 頦唇溝
        zc = lb - sul[2]
        if ax < sul[1] and abs(c.z - zc) < sul[3]:
            wx = 0.5 + 0.5 * math.cos(math.pi * ax / sul[1])
            wz = 0.5 + 0.5 * math.cos(math.pi * (c.z - zc) / sul[3])
            c.y -= sul[0] * wx * wz
    bme.update()
    print("嘴型重塑：嘴角 %.1f→%.1f mm、上唇 %.1f→%.1f mm、下唇 %.1f→%.1f mm、移動 %d 點"
          % (hw0 * 1000, hw1 * 1000, up0 * 1000, MR.get("up_h") * 1000, lo0 * 1000, MR.get("lo_h") * 1000, nmv))

# ---- V0.3.3：嘴唇閉合（找上下唇之間的凹縫，縫兩側往縫壓）----
LC = CFG.get("lip_close")
if LC:
    _ev = [v.co for v in eyes.data.vertices]
    ez = sum(v.z for v in _ev) / len(_ev); ey = max(v.y for v in _ev)
    mz0 = ez + LC.get("dz", -0.073); hw = LC.get("half_w", 0.027)
    bme = basemesh.data
    gi = basemesh.vertex_groups["body"].index if "body" in basemesh.vertex_groups else None
    def inbody(v):
        return gi is None or any(g.group == gi for g in v.groups)
    cand = [v for v in bme.vertices if abs(v.co.x) < hw + 0.008 and abs(v.co.z - mz0) < 0.02 and v.co.y > ey - 0.04 and inbody(v)]
    # 每 2 mm 一格：前緣 ymax，凹縫＝前緣附近 y 最小（最凹）的點；從中間往兩側追（嘴角上揚時縫跟著往上）
    seam = {}; ymx = {}
    nb = int((hw + 0.008) / 0.002) + 1
    for direction in (1, -1):
        zc = mz0
        for b in (range(0, nb + 1) if direction == 1 else range(-1, -nb - 1, -1)):
            xs = [v for v in cand if abs(v.co.x - b * 0.002) < 0.0015 and abs(v.co.z - zc) < LC.get("win", 0.0035)]
            if not xs: continue
            ym = max(v.co.y for v in cand if abs(v.co.x - b * 0.002) < 0.0015 and abs(v.co.z - zc) < 0.012)
            fr = [v for v in xs if v.co.y > ym - 0.012]
            if not fr: continue
            s_ = min(fr, key=lambda v: v.co.y)
            seam[b] = s_.co.z; ymx[b] = ym; zc = s_.co.z
    bs = sorted(seam)
    sm = {b: sum(seam[c] for c in bs if abs(c - b) <= 1) / len([c for c in bs if abs(c - b) <= 1]) for b in bs}
    def seam_at(x):
        b = min(bs, key=lambda c: abs(c * 0.002 - x)); return sm[b], ymx[b]
    r = LC.get("r", 0.008); k = LC.get("k", 0.1); nmov = 0
    for v in cand:
        sz_, ym = seam_at(v.co.x)
        dz = v.co.z - sz_
        if abs(dz) >= r: continue
        wy = max(0.0, min(1.0, (v.co.y - (ym - LC.get("depth", 0.016))) / 0.006))
        wx = max(0.0, min(1.0, (hw + 0.006 - abs(v.co.x)) / 0.006))
        nd = dz * (k + (1 - k) * abs(dz) / r)
        v.co.z += (nd - dz) * wx * wy
        if abs(dz) < 0.003:
            v.co.y += max(0.0, (ym - LC.get("fill", 0.004)) - v.co.y) * wx * wy * LC.get("fill_k", 0.5)
        nmov += 1
    bme.update()
    print("嘴唇閉合：凹縫中心 z=%.4f（眼 %.4f）移動 %d 點" % (sm[min(bs, key=abs)], ez, nmov))

# ---- 臉部循環 r02：上唇唇峰（邱比特弓）＋人中溝（兩條人中嵴夾一條溝）----
LB = CFG.get("lip_bow")
if LB:
    bme = basemesh.data
    _lm = {i for i, m in enumerate(bme.materials) if m and m.name.lower().endswith("lips")}
    _lv = set()
    for p in bme.polygons:
        if p.material_index in _lm: _lv |= set(p.vertices)
    _ev = [v.co for v in eyes.data.vertices]; _ez = sum(v.z for v in _ev) / len(_ev)
    _seam = _ez + CFG["lip_close"]["dz"]
    # 上唇緣（唇紅上緣）：每 1 mm 一格，嘴唇面頂點裡最高的 z；唇的最前 y
    top = {}; yfr = {}
    for i in _lv:
        c = bme.vertices[i].co
        if c.z > _seam:
            b = int(round(c.x / 0.001)); top[b] = max(top.get(b, -9), c.z); yfr[b] = max(yfr.get(b, -9), c.y)
    hw = max(abs(b) for b in top) * 0.001
    def _top(x):
        b = int(round(x / 0.001))
        while b not in top and abs(b) > 0: b -= 1 if b > 0 else -1
        return top.get(b, _seam + 0.006), yfr.get(b, 0.15)
    def _S0(t):
        t = max(0.0, min(1.0, t)); return t * t * (3 - 2 * t)
    pkx, pk, dip, sig, zr = LB["peak_x"], LB["peak"], LB["dip"], LB.get("sig", 0.0025), LB.get("zr", 0.003)
    col_x, col_h, col_w, col_top = LB.get("col", (0.0045, 0.0004, 0.0012, 0.012))
    gr = LB.get("groove", 0.0003)
    nmv = 0
    for v in bme.vertices:
        c = v.co
        if abs(c.x) > hw + 0.004 or c.z < _seam + 0.001: continue
        tz, ty = _top(c.x)
        if c.y < ty - 0.012: continue
        ax = abs(c.x)
        wedge = 1 - max(0.0, min(1.0, (ax - hw + 0.003) / 0.006))
        # 唇峰：唇緣在 ±peak_x 往上、中間往下凹一點；唇緣上下 zr 內漸弱
        d = c.z - tz
        if abs(d) < zr:
            wz = 0.5 + 0.5 * math.cos(math.pi * d / zr)
            bow = pk * math.exp(-((ax - pkx) / sig) ** 2) - dip * math.exp(-(ax / (sig * 0.6)) ** 2)
            # r05：整條唇緣上提 lift（上唇變厚）；中線 V 字凹（notch：(深, 半寬)，線性 → 尖底）
            bow += LB.get("lift", 0.0)
            if LB.get("notch"):
                bow -= LB["notch"][0] * max(0.0, 1 - ax / LB["notch"][1])
            c.z += bow * wz * wedge
            # 唇緣微微往前翹（唇線受光，唇形清楚）
            c.y += LB.get("roll", 0.0003) * math.exp(-(d / (zr * 0.35)) ** 2) * wedge
            nmv += 1
        # 人中：唇緣上方到鼻底，兩條人中嵴（往鼻子收窄）＋中間的溝
        if 0.0008 < d < col_top:
            t = d / col_top
            wz = math.sin(math.pi * min(1.0, t / 0.9)) ** 0.7 if t < 0.9 else 0.0
            cx = col_x * (1 - 0.25 * t)
            c.y += col_h * math.exp(-((ax - cx) / col_w) ** 2) * wz - gr * math.exp(-(ax / (col_w * 1.2)) ** 2) * wz
            nmv += 1
    # r05：下唇往前 lower_fwd=(dy, 下唇緣下方淡出距離)：唇縫下 0.8～2 mm 漸入、下唇緣到下方 fade 內淡出；嘴角 4 mm 內淡出
    lfw = LB.get("lower_fwd")
    if lfw:
        bot = {}
        for i in _lv:
            c = bme.vertices[i].co
            if c.z < _seam:
                b = int(round(c.x / 0.001)); bot[b] = min(bot.get(b, 9), c.z)
        def _bot(x):
            b = int(round(x / 0.001))
            while b not in bot and abs(b) > 0: b -= 1 if b > 0 else -1
            return bot.get(b, _seam - 0.007)
        n2 = 0
        for v in bme.vertices:
            c = v.co
            if abs(c.x) > hw + 0.002 or c.z > _seam - 0.0008: continue
            tz, ty = _top(c.x)
            if c.y < ty - 0.008: continue
            zb = _bot(c.x)
            wz = _S0((_seam - 0.0008 - c.z) / 0.0012) * (1 - _S0((zb - c.z) / lfw[1]))
            wx = 1 - _S0((abs(c.x) - (hw - 0.004)) / 0.004)
            if wz * wx <= 0: continue
            c.y += lfw[0] * wz * wx; n2 += 1
        print("下唇往前 %.1f mm、%d 點、下唇緣中間 z=%.4f（唇縫 %.4f → 下唇高 %.1f mm）" % (lfw[0] * 1000, n2, _bot(0.0), _seam, (_seam - _bot(0.0)) * 1000))
    # r06：下唇加厚 lower_down=(dz, 下唇緣下方淡出距離)：下唇下緣往下 dz（唇縫 0 → 下唇緣全效，線性拉長下唇；下唇緣下方 fade 內淡出），
    #      嘴角附近（唇半寬 −8 mm 起 7 mm 內）淡出；唇下陰影照嘴唇面下緣畫，會自動跟著下移
    ldn = LB.get("lower_down")
    if ldn:
        bme.update()
        bot2 = {}
        for i in _lv:
            c = bme.vertices[i].co
            if c.z < _seam:
                b = int(round(c.x / 0.001)); bot2[b] = min(bot2.get(b, 9), c.z)
        def _bot2(x):
            b = int(round(x / 0.001))
            while b not in bot2 and abs(b) > 0: b -= 1 if b > 0 else -1
            return bot2.get(b, _seam - 0.007)
        z_before = _bot2(0.0); n3 = 0
        for v in bme.vertices:
            c = v.co
            if abs(c.x) > hw + 0.002 or c.z >= _seam: continue
            tz, ty = _top(c.x)
            if c.y < ty - 0.010: continue
            zb = _bot2(c.x)
            wz = (_seam - c.z) / max(1e-4, _seam - zb) if c.z >= zb else 1 - _S0((zb - c.z) / ldn[1])
            wx = 1 - _S0((abs(c.x) - (hw - 0.008)) / 0.007)
            if wz * wx <= 0: continue
            c.z -= ldn[0] * wz * wx; n3 += 1
        bme.update()
        print("下唇加厚：下唇緣往下 %.1f mm、%d 點、下唇緣中間 z %.4f → %.4f（唇縫 %.4f → 下唇高 %.1f mm）"
              % (ldn[0] * 1000, n3, z_before, _bot2(0.0) - 0.0, _seam, (_seam - min(bme.vertices[i].co.z for i in _lv if abs(bme.vertices[i].co.x) < 0.0008)) * 1000))
    # r06：唇縫中間往下彎 seam_sag=(深, 半寬 x, 上下範圍 z)：唇縫附近的點往下（中間全效、往嘴角餘弦淡出，離唇縫 z 範圍內淡出）
    ss = LB.get("seam_sag")
    if ss:
        n4 = 0
        for v in bme.vertices:
            c = v.co
            if abs(c.x) > ss[1] or abs(c.z - _seam) > ss[2]: continue
            tz, ty = _top(c.x)
            if c.y < ty - 0.012: continue
            w = (0.5 + 0.5 * math.cos(math.pi * abs(c.x) / ss[1])) * (0.5 + 0.5 * math.cos(math.pi * abs(c.z - _seam) / ss[2]))
            c.z -= ss[0] * w; n4 += 1
        print("唇縫中間往下彎 %.1f mm（半寬 %.0f mm）、%d 點" % (ss[0] * 1000, ss[1] * 1000, n4))
    bme.update()
    _ut = max(bme.vertices[i].co.z for i in _lv if abs(bme.vertices[i].co.x) < 0.0008)
    _pt = max(bme.vertices[i].co.z for i in _lv if abs(abs(bme.vertices[i].co.x) - pkx) < 0.0008)
    print("上唇：中線唇緣 z=%.4f（唇縫 %.4f → 上唇高 %.1f mm）、唇峰 z=%.4f（比中線高 %.1f mm）" % (_ut, _seam, (_ut - _seam) * 1000, _pt, (_pt - _ut) * 1000))
    print("唇峰／人中：唇半寬 %.1f mm、唇峰 ±%.1f mm 上提 %.1f mm、人中嵴 %.1f mm、溝 %.1f mm、移動 %d 點"
          % (hw * 1000, pkx * 1000, pk * 1000, col_h * 1000, gr * 1000, nmv))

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
# V0.3.3：眉頭略抬（不要皺眉、兇的感覺）：|x| < brow_inner[1] 的部分往上 brow_inner[0]，往外漸弱
BI = CFG.get("brow_inner")
if BI:
    for v in brows.data.vertices:
        t = max(0.0, min(1.0, 1 - (abs(v.co.x) - 0.012) / max(1e-4, BI[1] - 0.012)))
        v.co.z += BI[0] * t
brows.data.update()

# ---- 臉部精修（設定檔 sculpt：在最終座標上做平滑的局部移動／縮放）----
# op: ("move", 中心, 半徑, 位移) / ("scale", 中心, 半徑, (sx, sy, sz))；中心可用 "eye_l" 等錨點＋偏移
# 套用到身體、眉毛、睫毛；眼球整顆跟著中心點的權重平移
def _w(d, r):
    return 0.5 + 0.5 * math.cos(math.pi * d / r) if d < r else 0.0
def _wv(dv, r):
    # r 可以是 (rx, ry, rz)：橢球範圍（r01 下巴用，不要影響到嘴唇）
    if isinstance(r, (tuple, list)):
        return _w(Vector((dv.x / r[0], dv.y / r[1], dv.z / r[2])).length, 1.0)
    return _w(dv.length, r)
def _deform(objs, c, r, fn):
    for o in objs:
        for v in o.data.vertices:
            w = _wv(v.co - c, r)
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
# r01：下巴錨點＝中線上「眼睛下方 8.5～16 cm」最前面的點
_ez = (ANCH["eye_r"].z + ANCH["eye_l"].z) / 2
_mid = [v.co for v in basemesh.data.vertices if abs(v.co.x) < 0.008 and _ez - 0.16 < v.co.z < _ez - 0.085]
ANCH["chin"] = max(_mid, key=lambda c: c.y).copy() if _mid else ANCH["head"]
print("下巴錨點", tuple(round(x, 4) for x in ANCH["chin"]))
for op in CFG.get("sculpt", []):
    kind, anchor, off, r, val = op
    c = ANCH[anchor] + Vector(off)
    objs = [basemesh, parts["eyebrows"], parts["eyelashes"]]
    if kind == "move":
        d = Vector(val)
        _deform(objs, c, r, lambda p, d=d: p + d)
        for side in ("eye_r", "eye_l"):
            w = _wv(ANCH[side] - c, r)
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

# ---- 臉部循環 r07：眼裂內眼角往鼻樑側移、睫毛尾端收短（在眼周 eye_region 之前；眼周的開口邊界、睫毛根、雙眼皮折線都照移動後重量）----
# 「看得到的眼裂」＝正前方射線先打到眼球的範圍（身體群組的面＋眼球）。內眼角那端的眼皮（含淚阜一帶、helper、睫毛）沿 x 往鼻樑側移 inner[side]，
# 內眼角往外 fade_out 內淡出（瞳孔附近不動）、往鼻樑 fade_in 內淡出；上下 |z−球心| z_full 內全效、z_fade 外 0。
# 離球心 R＋keep 內的點移動後沿球心拉回原本距離（繞眼球轉：不會穿進眼球、也不會跟眼球之間出縫）；再外面漸漸變成單純平移。
# 睫毛尾端（外眼角那端）：lash_trim[side]＝睫毛最外端往內收的量，從「眼裂外角 − 6 mm」到最外端線性壓縮，一樣繞球心轉。
ERS = CFG.get("eye_reshape")
if ERS:
    import numpy as _np
    from mathutils.bvhtree import BVHTree as _BVH
    def _S(t):
        t = max(0.0, min(1.0, t)); return t * t * (3 - 2 * t)
    bme = basemesh.data
    _gi = basemesh.vertex_groups["body"].index
    _inb = [any(g.group == _gi for g in v.groups) for v in bme.vertices]
    _lash = parts["eyelashes"]
    def _open(sg, C):
        tb = _BVH.FromPolygons([v.co.copy() for v in bme.vertices], [list(p.vertices) for p in bme.polygons if all(_inb[i] for i in p.vertices)])
        ed = parts["eyes"].data
        te = _BVH.FromPolygons([v.co.copy() for v in ed.vertices], [list(p.vertices) for p in ed.polygons])
        cells = []
        for ix in range(32, 232):
            for iz in range(-40, 41):
                o = Vector((sg * ix * 0.00025, C.y + 0.3, C.z + iz * 0.00025))
                hb = tb.ray_cast(o, Vector((0, -1, 0))); he = te.ray_cast(o, Vector((0, -1, 0)))
                if he[0] is not None and (hb[0] is None or he[3] < hb[3]): cells.append((ix * 0.00025, iz * 0.00025))
        cols = {}
        for x_, z_ in cells: cols.setdefault(x_, []).append(z_)
        return min(cols), max(cols), max(max(v) - min(v) + 0.00025 for v in cols.values())
    for sg, sd in ((1, "R"), (-1, "L")):
        Q = _np.array([v.co[:] for v in parts["eyes"].data.vertices if v.co.x * sg > 0])
        _A = _np.c_[2 * Q, _np.ones(len(Q))]; _b = (Q ** 2).sum(1)
        _s = _np.linalg.lstsq(_A, _b, rcond=None)[0]
        C = Vector(_s[:3]); R = float(_np.sqrt(_s[3] + _s[:3] @ _s[:3]))
        ain, aout, hgt = _open(sg, C)
        din = ERS["inner"][sd]; fi, fo = ERS.get("fade_in", 0.007), ERS.get("fade_out", 0.008)
        zf, zfd = ERS.get("z_full", 0.005), ERS.get("z_fade", 0.011)
        kp, kpf = ERS.get("keep", (0.006, 0.010))
        def _dx(ax):
            if ax <= ain: return din * (1 - _S((ain - ax) / fi))
            return din * (1 - _S((ax - ain) / fo))
        n = 0
        for o, mask in ((basemesh, None), (_lash, None)):
            for v in o.data.vertices:
                c = v.co
                if c.x * sg <= 0 or c.y < C.y - 0.008: continue
                ax = abs(c.x); dz = abs(c.z - C.z)
                if dz >= zfd or ax > ain + fo or ax < ain - fi: continue
                w = 1 - _S((dz - zf) / (zfd - zf))
                d = _dx(ax) * w
                if abs(d) < 1e-7: continue
                r0 = (c - C).length
                p2 = c + Vector((-sg * d, 0, 0))
                kr = 1 - _S((r0 - R - kp) / (kpf - kp))
                if kr > 0:
                    p2 = p2.lerp(C + (p2 - C).normalized() * r0, kr)
                v.co = p2; n += 1
            o.data.update()
        # 睫毛尾端收短
        lt = ERS.get("lash_trim", {}).get(sd, 0.0); nl = 0
        if lt:
            lv = [v for v in _lash.data.vertices if v.co.x * sg > 0]
            lmax = max(abs(v.co.x) for v in lv); a0 = aout - 0.006
            for v in lv:
                ax = abs(v.co.x)
                if ax <= a0: continue
                nx = a0 + (ax - a0) * (lmax - lt - a0) / (lmax - a0)
                r0 = (v.co - C).length
                p2 = Vector((sg * nx, v.co.y, v.co.z))
                v.co = C + (p2 - C).normalized() * r0; nl += 1
            _lash.data.update()
        ain2, aout2, hgt2 = _open(sg, C)
        print("眼裂重塑 %s：內眼角往鼻樑 %.1f mm（%d 點）、睫毛尾端收 %.1f mm（%d 點）；看得到的眼裂 |x| %.2f～%.2f → %.2f～%.2f mm、寬 %.1f → %.1f、高 %.1f → %.1f mm"
              % ("右" if sg > 0 else "左", din * 1000, n, lt * 1000, nl, ain * 1000, aout * 1000, ain2 * 1000, aout2 * 1000, (aout - ain) * 1000, (aout2 - ain2) * 1000, hgt * 1000, hgt2 * 1000))
    bme.update()

# ---- 臉部循環 r02：眼周（眉骨往前、眉骨下到雙眼皮折線往內壓、上眼皮下緣往下、下眼皮往上）----
# 每隻眼：用眼球頂點擬合球心 C、半徑 R；身體網格的眼睛開口邊界＝眼皮邊緣（上方邊界最低那圈＝睫毛根）。
# 眼皮移動：往下（上）移 dz 後，再沿球心把距離拉回原本長度（像繞眼球轉，不會穿進眼球、也不會離開出縫）；睫毛一起動。
ER = CFG.get("eye_region")
if ER:
    import numpy as _np, bmesh as _bm
    def _S(t):
        t = max(0.0, min(1.0, t)); return t * t * (3 - 2 * t)
    bme = basemesh.data
    _E = parts["eyes"].data.vertices
    _lash = parts["eyelashes"]
    for sg in (1, -1):
        Q = _np.array([v.co[:] for v in _E if v.co.x * sg > 0])
        _A = _np.c_[2 * Q, _np.ones(len(Q))]; _b = (Q ** 2).sum(1)
        _s = _np.linalg.lstsq(_A, _b, rcond=None)[0]
        C = Vector(_s[:3]); R = float(_np.sqrt(_s[3] + _s[:3] @ _s[:3]))
        bm_ = _bm.new(); bm_.from_mesh(bme); bm_.verts.ensure_lookup_table()
        _be = [e for e in bm_.edges if e.is_boundary and all(abs(v.co.x - C.x) < 0.025 and abs(v.co.z - C.z) < 0.014 and v.co.y > C.y for v in e.verts)]
        bv = list({v.co.copy().freeze() for e in _be for v in e.verts})
        # 開口邊界分成幾圈（前緣皮膚、後緣眼皮內側）：用連通性分開
        _adj = {}
        for e in _be:
            a_, b_ = e.verts; _adj.setdefault(a_.index, set()).add(b_.index); _adj.setdefault(b_.index, set()).add(a_.index)
        _comp = {}; _cid = 0
        for vi in _adj:
            if vi in _comp: continue
            st = [vi]
            while st:
                u = st.pop()
                if u in _comp: continue
                _comp[u] = _cid; st += list(_adj[u])
            _cid += 1
        _rings = {}
        for vi, ci in _comp.items():
            _rings.setdefault(ci, []).append(bm_.verts[vi].co.copy())
        bm_.free()
        pin = min(bv, key=lambda p: abs(p.x)); pout = max(bv, key=lambda p: abs(p.x))
        a0, a1 = abs(pin.x), abs(pout.x)
        def split(ax, pin=pin, pout=pout, a0=a0, a1=a1):
            return pin.z + (pout.z - pin.z) * (ax - a0) / (a1 - a0)
        # 上眼皮：上方幾圈裡平均最低的那圈＝看得到的眼皮下緣（睫毛根）；下眼皮：下方平均最高的那圈
        _up = [r for r in _rings.values() if sum(p.z - split(abs(p.x)) for p in r) / len(r) > 0.0005 and len(r) >= 4]
        _lo = [r for r in _rings.values() if sum(p.z - split(abs(p.x)) for p in r) / len(r) < -0.0005 and len(r) >= 4]
        _ur = min(_up, key=lambda r: sum(p.z for p in r) / len(r))
        _lr = max(_lo, key=lambda r: sum(p.z for p in r) / len(r))
        ub = {abs(p.x): p.z for p in _ur if p.z > split(abs(p.x)) - 0.0002}
        lb = {abs(p.x): p.z for p in _lr if p.z < split(abs(p.x)) + 0.0002}
        ub[a0] = pin.z; ub[a1] = pout.z; lb[a0] = pin.z; lb[a1] = pout.z
        def curve(d, ax):
            # 前後兩圈常連成一圈：取 ±2.2 mm 內的下包絡（上眼皮）／上包絡（下眼皮），再線性內插
            ks = sorted(d); up_ = d is ub
            env = []
            for k in ks:
                near = [d[j] for j in ks if abs(j - k) < 0.0022]
                env.append(min(near) if up_ else max(near))
            return float(_np.interp(ax, ks, env))
        mu0 = curve(ub, abs(C.x)); ml0 = curve(lb, abs(C.x))
        # 1) 眉骨往前
        rg = ER.get("ridge", 0.0)
        # 2) 眉骨下方到雙眼皮折線之間往內壓（沿頂點法線），範圍：內眼角上方 → 外眼角外 5 mm
        hp = ER.get("hollow", 0.0)
        n_r = n_h = 0
        nrm = [v.normal.copy() for v in bme.vertices]
        for v, nv in zip(bme.vertices, nrm):
            c = v.co
            if c.x * sg <= 0 or c.y < C.y: continue
            ax = abs(c.x); h = c.z - C.z
            if rg:
                wx = _S((ax - (a0 - 0.012)) / 0.006) * (1 - _S((ax - (a1 + 0.004)) / 0.008))
                wz = _S((h - ER.get("ridge_z", (0.009, 0.0125))[0]) / (ER.get("ridge_z", (0.009, 0.0125))[1] - ER.get("ridge_z", (0.009, 0.0125))[0])) * (1 - _S((h - 0.018) / 0.008))
                if wx * wz > 0:
                    c.y += rg * wx * wz; n_r += 1
            if hp:
                hz = c.z - curve(ub, min(max(ax, a0), a1))                       # 離睫毛根多高
                wx = _S((ax - (a0 - 0.001)) / ER.get("hollow_in", 0.008)) * (1 - _S((ax - (a1 + 0.003)) / 0.004))   # 內眼角那端慢慢加深（鼻樑側面不折）
                z_ = ER.get("hollow_z", (0.0025, 0.0045, 0.0060, 0.0085))
                wz = _S((hz - z_[0]) / (z_[1] - z_[0])) * (1 - _S((hz - z_[2]) / (z_[3] - z_[2])))
                if wx * wz > 0:
                    p2 = c - nv * hp * wx * wz
                    r0_ = (c - C).length
                    if (p2 - C).length < min(r0_, R + 0.001):                     # 不能壓進眼球（本來就在球裡的點不動，避免折出鋸齒）
                        continue
                    v.co = p2; n_h += 1
        # 3) 上眼皮下緣往下 lid_up、下眼皮往上 lid_lo（內外眼角不動，中間最多）
        lu, ll = ER.get("lid_up", 0.0), ER.get("lid_lo", 0.0)
        # r03：外眼角比內眼角高 corner_tilt（不夠的才補）：眼裂繞內眼角往上轉，外眼角那端最多、往外 2 mm 內淡出
        ct = max(0.0, ER.get("corner_tilt", 0.0) - (pout.z - pin.z)) if ER.get("corner_tilt") else 0.0
        def _tw(t):
            return _S(t) if t <= 1 else 1 - _S((t - 1) / ER.get("tilt_out", 0.15))
        n_l = 0
        for o in (basemesh, _lash):
            for v in o.data.vertices:
                c = v.co
                if c.x * sg <= 0 or c.y < C.y + 0.004: continue
                ax = abs(c.x); t = (ax - a0) / (a1 - a0)
                if not 0 < t < (1 + ER.get("tilt_out", 0.15) if ct else 1): continue
                wx = math.sin(math.pi * min(t, 1.0)) ** 0.6
                sp = split(min(ax, a1))
                if c.z >= sp:
                    hz = c.z - curve(ub, ax)
                    wz = 1.0 if hz < ER.get("lid_full", 0.004) else 1 - _S((hz - ER.get("lid_full", 0.004)) / ER.get("lid_fall", 0.005))
                    dz = -lu * wx * wz
                else:
                    hz = curve(lb, ax) - c.z
                    wz = 1.0 if hz < 0.0015 else 1 - _S((hz - 0.0015) / 0.004)
                    dz = ll * wx * wz
                    if ct:                                                   # 下眼皮的外眼角也一起抬（範圍寬一點）
                        wz = 1.0 if hz < 0.003 else 1 - _S((hz - 0.003) / 0.005)
                if ct:
                    dz += ct * _tw(t) * wz
                if dz == 0: continue
                r0 = (c - C).length
                p2 = c + Vector((0, 0, dz))
                v.co = C + (p2 - C).normalized() * r0; n_l += 1
            o.data.update()
        bme.update()
        # 睫毛根（移動後）存在身體物件上，給貼圖步驟畫雙眼皮折線用（後面步驟的網格眼皮邊界會被縫起來，量不到）
        _xs = [a0 + (a1 - a0) * k / 24 for k in range(25)]
        basemesh["lash_" + ("r" if sg > 0 else "l")] = [v for x_ in _xs for v in (x_, curve(ub, x_) - lu * math.sin(math.pi * (x_ - a0) / (a1 - a0)) ** 0.6 + ct * _S((x_ - a0) / (a1 - a0)))]
        print("眼周 %s：球心 z=%.4f R=%.1f mm、睫毛根 %.4f→約 %.4f、下眼皮 %.4f→約 %.4f、眉骨 %d 點、眼窩 %d 點、眼皮 %d 點"
              % ("右" if sg > 0 else "左", C.z, R * 1000, mu0, mu0 - lu, ml0, ml0 + ll, n_r, n_h, n_l))
        _h = (mu0 - lu) - (ml0 + ll); _w = a1 - a0
        print("眼裂 %s：內眼角 z=%.4f、外眼角 z=%.4f（原本高 %.2f mm、補 %.2f mm → 外高 %.2f mm）、寬 %.1f mm、高 %.1f mm、高寬比 %.3f"
              % ("右" if sg > 0 else "左", pin.z, pout.z + ct, (pout.z - pin.z) * 1000, ct * 1000, (pout.z + ct - pin.z) * 1000, _w * 1000, _h * 1000, _h / _w))

# ---- 臉部循環 r04：下顎收窄、下巴收尖（只動身體網格；骨頭權重不動）----
# 1) 下巴尖往前／往下；2) 下顎角（耳垂正下方往前 10 mm）往內、往上，餘弦衰減；
# 3) 嘴角高度以下：X 縮放從嘴角 1.00 線性降到下巴底 s_end（中心線不動），只作用在臉（head 權重高、在耳朵前方），嘴唇附近淡出
# 臉部循環 r05：r04 的 V 字尖下巴修回來：
#   0) densify：下顎角附近（半徑 r）網格細分一次（原本每邊只有 5 個點，轉折做不出來）
#   1b) lift：嘴角以下整段往上收（下巴底上移 dz，嘴角不動、線性），脖子（head 權重低）不動
#   4) flat：下巴底正面輪廓做出平台（中線兩側 half 內等高，外側輪廓整段往外移 half）
#   5) line：側面下巴底 → 下顎角拉成直線（朝下的面往直線靠）
JR = CFG.get("jaw_reshape")
if JR:
    import bmesh as _bmesh
    bme = basemesh.data
    _gi = basemesh.vertex_groups["body"].index
    _hi = basemesh.vertex_groups["head"].index
    def _hw(v):
        for g in v.groups:
            if g.group == _hi: return g.weight
        return 0.0
    _ev = [v.co for v in parts["eyes"].data.vertices]; _ez = sum(v.z for v in _ev) / len(_ev)
    _ipd = (sum((c for c in _ev if c.x > 0), Vector()) / len([c for c in _ev if c.x > 0])
            - sum((c for c in _ev if c.x < 0), Vector()) / len([c for c in _ev if c.x < 0])).length
    _lm = {i for i, m in enumerate(bme.materials) if m and m.name.lower().endswith("lips")}
    _em = {i for i, m in enumerate(bme.materials) if m and "ear" in m.name.lower()}
    def _sets():
        lv = set(); erv = set()
        for p in bme.polygons:
            if p.material_index in _lm: lv |= set(p.vertices)
            if p.material_index in _em: erv |= set(p.vertices)
        return lv, erv, [any(g.group == _gi for g in v.groups) for v in bme.vertices]
    _lv, _erv, _inb = _sets()
    def _S(t):
        t = max(0.0, min(1.0, t)); return t * t * (3 - 2 * t)
    def _cw(d, r):                                                        # 餘弦衰減（眼周段把 _w 蓋成數字了，這裡自己定義）
        return 0.5 + 0.5 * math.cos(math.pi * d / r) if d < r else 0.0
    def _cwv(dv, r, p=0.0):                                                # p：內圈 p 以內權重 1（平台），外圈才衰減
        d = Vector((dv.x / r[0], dv.y / r[1], dv.z / r[2])).length if isinstance(r, (tuple, list)) else dv.length / r
        return _cw(max(0.0, (d - p) / (1 - p)), 1.0)
    # 下顎角位置（耳垂正下方往前 dy、往下 dz，x 貼到那裡最外側的皮膚）
    ga = JR["gonion"]
    def _gon(sg):
        ecs = [bme.vertices[i].co for i in _erv if bme.vertices[i].co.x * sg > 0]
        lobe = min(ecs, key=lambda c: c.z).copy()
        gy, gz = lobe.y + ga["dy"], lobe.z + ga["dz"]
        near = [v.co for v, b in zip(bme.vertices, _inb) if b and v.co.x * sg > 0.02 and abs(v.co.y - gy) < 0.005 and abs(v.co.z - gz) < 0.005]
        return lobe, Vector((max(near, key=lambda c: c.x * sg).x, gy, gz))
    # 0) 下顎角附近加密（只在那一小區細分一次）
    dn = JR.get("densify")
    if dn:
        Gs = [(_gon(sg)[1], dn["r"]) for sg in (1, -1)]
        if dn.get("chin_r"):                                               # 下巴也加密（正面平台、下巴底平台才做得出來）
            _mid0 = [v.co for v, b in zip(bme.vertices, _inb) if b and abs(v.co.x) < 0.008 and _ez - 0.16 < v.co.z < _ez - 0.085]
            _cf = max(_mid0, key=lambda c: c.y); _cz = min(c.z for c in _mid0 if c.y > _cf.y - 0.015)
            Gs.append((Vector((0.0, _cf.y - 0.008, (_cf.z + _cz) / 2)), dn["chin_r"]))
        bm_ = _bmesh.new(); bm_.from_mesh(bme)
        dl = bm_.verts.layers.deform.active
        fs = [f for f in bm_.faces if any((f.calc_center_median() - G).length < r_ for G, r_ in Gs)
              and all(dl is None or _gi in v[dl] for v in f.verts)]
        es = list({e for f in fs for e in f.edges})
        nf0 = len(bm_.faces)
        _bmesh.ops.subdivide_edges(bm_, edges=es, cuts=dn.get("cuts", 1), use_grid_fill=True, use_only_quads=False)
        bm_.to_mesh(bme); bm_.free(); bme.update()
        _lv, _erv, _inb = _sets()
        print("下顎角加密：半徑 %.0f mm、%d 面細分 → 面數 %d → %d" % (dn["r"] * 1000, len(fs), nf0, len(bme.polygons)))
    _lp = [bme.vertices[i].co.copy() for i in _lv]
    zm = max(_lp, key=lambda c: abs(c.x)).z                               # 嘴角高度
    def _midchin():
        mid = [v.co for v, b in zip(bme.vertices, _inb) if b and abs(v.co.x) < 0.008 and _ez - 0.16 < v.co.z < _ez - 0.085]
        cf = max(mid, key=lambda c: c.y).copy()
        return cf, min(c.z for c in mid if c.y > cf.y - 0.015)
    def _fw(v, xs):                                                       # 臉（head 權重）× 耳朵前方
        return _S((_hw(v) - xs["hw"][0]) / (xs["hw"][1] - xs["hw"][0])) * _S((v.co.y - xs["y"][0]) / (xs["y"][1] - xs["y"][0]))
    cf0, cz0 = _midchin()
    # 1) 下巴尖：下巴最前點和下巴底之間（偏下）往前 fwd、往下 down；橢球範圍（不碰嘴唇）
    ct = JR["chin_tip"]
    c_ = Vector((0.0, cf0.y + ct.get("dy", -0.004), cf0.z + (cz0 - cf0.z) * ct.get("zt", 0.5)))
    d_ = Vector((0.0, ct["fwd"], -ct["down"]))
    for v, b in zip(bme.vertices, _inb):
        if not b: continue
        w = _cwv(v.co - c_, ct["r"], ct.get("plateau", 0.0))
        if w > 0: v.co += d_ * w
    # 1b) 下巴往上收：嘴角 zm 不動 → 下巴底上移 dz（線性），下巴底以下整段上移 dz；只動臉（head 權重、耳朵前）
    lf = JR.get("lift")
    if lf:
        D = zm - cz0
        for v, b in zip(bme.vertices, _inb):
            if not b or v.co.z >= zm: continue
            w = _fw(v, lf)
            if w <= 0: continue
            v.co.z += lf["dz"] * min(1.0, (zm - v.co.z) / D) * w
    # 2) 下顎角：往內 in、往上 up（負值＝往下），餘弦衰減
    for sg in (1, -1):
        lobe, G = _gon(sg)
        dG = Vector((-sg * ga["in"], 0.0, ga["up"]))
        n_ = 0
        for v, b in zip(bme.vertices, _inb):
            if not b or v.co.x * sg <= 0: continue
            w = _cw((v.co - G).length, ga["r"])
            if w > 0: v.co += dG * w; n_ += 1
        print("下顎角 %s：耳垂 (%.4f, %.4f, %.4f) → 下顎角 (%.4f, %.4f, %.4f) 往內 %.1f mm、往上 %.1f mm、%d 點"
              % ("右" if sg > 0 else "左", lobe.x, lobe.y, lobe.z, G.x, G.y, G.z, ga["in"] * 1000, ga["up"] * 1000, n_))
    # 3) X 縮放：嘴角 zm → 下巴底 zc 線性 1.00 → s_end；權重＝head 權重 × 前方（耳朵前）× 離嘴唇 > lip_r
    xs = JR["xscale"]
    cf1, zc = _midchin()
    from mathutils.kdtree import KDTree
    kd = KDTree(len(_lp))
    for i, c in enumerate(_lp): kd.insert(c, i)
    kd.balance()
    n_ = 0
    for v, b in zip(bme.vertices, _inb):
        c = v.co
        if not b or c.z >= zm or abs(c.x) < 1e-6: continue
        t = min(1.0, (zm - c.z) / (zm - zc))
        s = 1.0 + (xs["end"] - 1.0) * t
        w = _fw(v, xs)
        if xs.get("lip_r"):
            _, _, dl_ = kd.find(c)
            w *= _S((dl_ - xs["lip_r"][0]) / (xs["lip_r"][1] - xs["lip_r"][0]))
        if w <= 0: continue
        c.x *= 1.0 + (s - 1.0) * w; n_ += 1
    n_xs = n_
    # 3b) 下巴正面加寬：下巴最前點和下巴底之間，橢球範圍 X ×s（平台內全效）→ 正面朝前的那一片變寬（不是尖點）
    wd = JR.get("widen")
    if wd:
        cfw, czw = _midchin()
        cw_ = Vector((0.0, cfw.y + wd.get("dy", -0.006), cfw.z + (czw - cfw.z) * wd.get("zt", 0.5)))
        n_ = 0
        for v, b in zip(bme.vertices, _inb):
            if not b: continue
            w = _cwv(v.co - cw_, wd["r"], wd.get("plateau", 0.0))
            if w > 0: v.co.x *= 1.0 + (wd["s"] - 1.0) * w; n_ += 1
        print("下巴加寬：X ×%.2f、%d 點" % (wd["s"], n_))
    # 3c) 下巴正面變平：中線不動，|x| x0→x1 漸入、x1→x2 漸出往前推 a（下巴前面那片朝前的面變寬，不是圓錐）
    fr_ = JR.get("front")
    if fr_:
        cff, czf = _midchin()
        cfr = Vector((0.0, cff.y - 0.010, cff.z + (czf - cff.z) * 0.4))
        x0, x1, x2 = fr_["x"]; n_ = 0
        for v, b in zip(bme.vertices, _inb):
            if not b or v.co.y < cff.y - fr_.get("depth", 0.018): continue
            ax = abs(v.co.x)
            wx = _S((ax - x0) / (x1 - x0)) * (1 - _S((ax - x1) / (x2 - x1)))
            if wx <= 0: continue
            w = _cwv(v.co - cfr, fr_["r"], fr_.get("plateau", 0.0)) * wx
            if w > 0: v.co.y += fr_["a"] * w; n_ += 1
        print("下巴正面變平：往前 %.1f mm（|x| %.0f～%.0f mm）、%d 點" % (fr_["a"] * 1000, x0 * 1000, x2 * 1000, n_))
    # 4) 下巴底平台：正面輪廓（每 1 mm 一格，下巴前方 y 範圍內的最低 z）→ 中線 ±half 內拉到同一高度，外側輪廓往外移 half
    fl = JR.get("flat")
    if fl:
        cf3, cz3 = _midchin()
        reg = [(v, b) for v, b in zip(bme.vertices, _inb) if b and v.co.y > cf3.y - fl["y"] and abs(v.co.x) < 0.030 and v.co.z < cf3.z]
        bot = {}
        for v, _b in reg:
            k = int(round(abs(v.co.x) / 0.001)); bot[k] = min(bot.get(k, 9.0), v.co.z)
        ks = sorted(bot)
        def z0(ax):                                                        # 輪廓線（線性內插）
            k = ax / 0.001; i = int(k)
            if i >= ks[-1]: return bot[ks[-1]]
            a_ = bot.get(i, bot[min(ks, key=lambda q: abs(q - i))]); b_ = bot.get(i + 1, a_)
            return a_ + (b_ - a_) * (k - i)
        h = fl["half"]; n_ = 0
        for v, _b in reg:
            ax = abs(v.co.x)
            dz = z0(max(0.0, ax - h)) - z0(ax)                              # ≤ 0：往下補成平台
            if dz >= 0: continue
            w = 1 - _S((v.co.z - z0(ax)) / fl["h"])                         # 只動輪廓附近 h 內
            wy = _S((v.co.y - (cf3.y - fl["y"])) / 0.006)
            if w * wy <= 0: continue
            v.co.z += dz * w * wy; n_ += 1
        print("下巴平台：半寬 %.1f mm、動 %d 點" % (h * 1000, n_))
    # 4b) 臉部循環 r06：V 型收尖
    #   raise：下顎下緣（下巴底 → 下顎角）往上抬，下巴底不動、下顎角全效（線性，右 up_R、左 up_L，中線兩側平滑過渡）；
    #          離下顎線上下 band[0] 內全效、band[1]（上）／band[2]（下）淡出；下顎角後方 15 mm 淡出（耳朵、脖子後面不動）
    #   cheek：嘴角外下方 → 下顎角這段（正面 x-z 平面上的線段）往內收 a，兩端 0、中間全效（sin），離線段 r 內淡出；只動下顎角前方的面
    vj = JR.get("vjaw")
    _vlift = {1: 0.0, -1: 0.0}
    if vj:
        bme.update()
        cfv, czv = _midchin()
        _ybv = max(v.co.y for v, b in zip(bme.vertices, _inb) if b and abs(v.co.x) < 0.004 and abs(v.co.z - czv) < 0.0015)
        uR, uL = vj["up"]
        _vlift = {1: uR, -1: uL}
        Gv = {sg: _gon(sg)[1] for sg in (1, -1)}
        b0, b1, b2 = vj.get("band", (0.004, 0.018, 0.018))
        n_ = 0
        for v, b in zip(bme.vertices, _inb):
            c = v.co
            if not b or v.index in _erv: continue
            sg = 1 if c.x >= 0 else -1
            G = Gv[sg]
            if abs(c.x) > abs(G.x) + 0.006: continue
            t = (_ybv - c.y) / (_ybv - G.y)
            if t <= 0: continue
            ft = min(1.0, t)
            if c.y < G.y: ft *= 1 - _S((G.y - c.y) / 0.015)
            zl = czv + (G.z - czv) * min(1.0, t)
            h = c.z - zl
            wz = 1 - _S((abs(h) - b0) / ((b1 if h >= 0 else b2) - b0))
            lift = uL + (uR - uL) * _S((c.x + 0.010) / 0.020)
            dz = lift * ft * wz
            if dz > 1e-6: c.z += dz; n_ += 1
        print("下顎 V 型：下顎下緣往上 右 %.1f／左 %.1f mm（下巴底不動、下顎角全效）、%d 點" % (uR * 1000, uL * 1000, n_))
        ck = vj.get("cheek")
        if ck:
            bme.update()
            n_ = 0
            for sg in (1, -1):
                G = Gv[sg]
                P1 = Vector((ck["p0"][0], zm + ck["p0"][1])); P2 = Vector((abs(G.x), G.z + _vlift[sg]))
                Dv = P2 - P1; L2 = Dv.length_squared
                for v, b in zip(bme.vertices, _inb):
                    c = v.co
                    if not b or c.x * sg <= 0 or c.y < G.y - 0.004 or v.index in _lv: continue
                    q = Vector((abs(c.x), c.z))
                    t = max(0.0, min(1.0, (q - P1).dot(Dv) / L2))
                    d = (q - (P1 + Dv * t)).length
                    w = math.sin(math.pi * t) * (1 - _S(d / ck["r"]))
                    if w <= 0: continue
                    c.x -= sg * ck["a"] * w; n_ += 1
            print("腮幫往內收 %.1f mm（嘴角外下方 → 下顎角）、%d 點" % (ck["a"] * 1000, n_))
    # 5) 側面直線：每一側，下巴底（中線、往外 off_x）→ 下顎角，朝下的面往直線靠（y 兩端淡出）
    ln = JR.get("line")
    if ln:
        cf4, cz4 = _midchin()
        bme.update()
        _yb = max(v.co.y for v, b in zip(bme.vertices, _inb) if b and abs(v.co.x) < 0.004 and abs(v.co.z - cz4) < 0.0015)
        A_ = Vector((0.0, _yb - ln.get("back", 0.004), cz4))
        n_ = 0
        for sg in (1, -1):
            _, G = _gon(sg)
            B_ = Vector((G.y, G.z + _vlift[sg]))                                 # r06：下顎角跟著 vjaw 抬高
            for v, b in zip(bme.vertices, _inb):
                c = v.co
                if not b or c.x * sg < 0 or abs(c.x) > abs(G.x) + 0.004: continue
                if v.normal.z > -ln.get("nz", 0.35): continue                   # 只動朝下的面
                t = (A_.y - c.y) / (A_.y - B_.x)
                if t <= 0.05 or t >= 0.95: continue
                zl = A_.z + (B_.y - A_.z) * t
                if abs(c.z - zl) > ln["band"]: continue
                # 側面輪廓上的點：x 接近該 y 的外緣（從中線往外的 off）
                w = math.sin(math.pi * t) ** 0.5 * ln.get("k", 0.7) * _fw(v, ln) * (1 - _S((abs(c.z - zl) - ln["band"] * 0.5) / (ln["band"] * 0.5)))
                c.z += (zl - c.z) * w; n_ += 1
        print("側面下顎直線：下巴底 (y %.4f, z %.4f) → 下顎角、動 %d 點" % (A_.y, A_.z, n_))
    # 6) 平滑：上面幾步在很疏的網格上做，會留下小折角（下巴底鋸齒、下顎側面一階一階）→ 下巴／下顎區域 Laplacian 平滑幾次
    smo = JR.get("smooth")
    if smo:
        bme.update()
        bm_ = _bmesh.new(); bm_.from_mesh(bme); bm_.verts.ensure_lookup_table()
        _cfs, _czs = _midchin()
        sel = [bm_.verts[i] for i, (v, b) in enumerate(zip(bme.vertices, _inb))
               if b and i not in _lv and _czs - smo.get("below", 0.012) < v.co.z < zm - smo.get("top", 0.006)
               and v.co.y > smo.get("ymin", 0.035) and _hw(v) > smo.get("hw", 0.5) and abs(v.co.x) < smo.get("xmax", 0.042)]
        for _ in range(smo.get("iters", 3)):
            _bmesh.ops.smooth_vert(bm_, verts=sel, factor=smo.get("k", 0.5), use_axis_x=True, use_axis_y=True, use_axis_z=True)
        bm_.to_mesh(bme); bm_.free(); bme.update()
        print("下巴／下顎平滑：%d 點 × %d 次" % (len(sel), smo.get("iters", 3)))
    bme.update()
    cf2, cz2 = _midchin()
    # 量：嘴角高度的臉寬（正面輪廓＝該高度 ±1.5 mm 的最外側 |x|）÷ 眼到下巴；下巴正面寬（下巴最前點高度，比最前 y 少 4 mm 以內的寬度）
    def _width(z):
        return 2 * max(abs(v.co.x) for v, b in zip(bme.vertices, _inb) if b and abs(v.co.z - z) < 0.0015 and v.co.y > 0.03)
    def _chinw():
        # 下巴正面寬：在下巴最前點的高度，從正前方每 0.5 mm 打一條射線，表面朝前（法線 y > 0.6）且跟中線連續的寬度
        from mathutils.bvhtree import BVHTree as _BVH
        bme.calc_loop_triangles()                                          # 用三角形（跟 GLB 一樣），量到的數字才對得上 face_eval
        _ps = [list(t.vertices) for t in bme.loop_triangles if all(_inb[i] for i in t.vertices) and t.center.z < zm]
        tr_ = _BVH.FromPolygons([v.co for v in bme.vertices], _ps)
        ok = set()
        for i in range(-80, 81):
            h = tr_.ray_cast(Vector((i * 0.0005, 0.4, cf2.z)), Vector((0, -1, 0)))
            if h[0] is not None and h[1].y > 0.6: ok.add(i)
        l = r = 0
        while -l - 1 in ok: l += 1
        while r + 1 in ok: r += 1
        return (l + r) * 0.0005
    fw = _width(zm); ec_ = _ez - cz2; chw = _chinw()
    print("下顎：嘴角 z=%.4f、下巴底 %.4f → %.4f、下巴最前 y %.4f → %.4f、X 縮放 %d 點"
          % (zm, cz0, cz2, cf0.y, cf2.y, n_xs))
    print("下顎量測（÷ 瞳距 %.1f mm）：嘴角全寬 %.1f mm = %.2f、下巴正面寬 %.1f mm = %.2f、眼到下巴 %.1f mm = %.2f"
          % (_ipd * 1000, fw * 1000, fw / _ipd, chw * 1000, chw / _ipd, ec_ * 1000, ec_ / _ipd))
    basemesh["jaw_line"] = [zm, cz2]

# ---- 臉部循環 r05：套圖對齊（概念圖特徵點當位置目標，平滑衰減移動頂點；只當位置參考，不投影貼圖）----
# 設定 landmark_fit.points：{特徵點: dict(axes="xyz 哪幾軸", view 來源：front 給 x/z、side 給 y/z, r, k, cap)}；概念點座標在 face_loop/ref_landmarks.json
LF = CFG.get("landmark_fit")
if LF:
    from face_landmarks import load_ref, ref_to_model, move_to_targets
    bme = basemesh.data
    _gi = basemesh.vertex_groups["body"].index
    _mask = [any(g.group == _gi for g in v.groups) for v in bme.vertices]
    _ev = [v.co for v in parts["eyes"].data.vertices]
    _er = [c for c in _ev if c.x > 0]; _el = [c for c in _ev if c.x < 0]
    _cr = sum(_er, Vector()) / len(_er); _cl = sum(_el, Vector()) / len(_el)
    _ipd = (_cr - _cl).length; _mid = (_cr + _cl) / 2
    _ref = load_ref()
    T = ref_to_model(_ref, _ipd, _mid, max(c.y for c in _el))
    LMI = CFG["face_landmarks"]; conf = _ref.get("conf", {})
    tg = []
    for name, p in LF["points"].items():
        base = name[:-2] if name.endswith(("_R", "_L")) else name
        sg = 1 if name.endswith("_R") else (-1 if name.endswith("_L") else 0)
        x = y = z = None
        if "x" in p["axes"] and name in T["front"]:
            x = T["front"][name][0]
            if p.get("sym") and sg:                                       # 左右平均（概念圖頭有一點點轉）
                x = sg * (abs(T["front"][base + "_R"][0]) + abs(T["front"][base + "_L"][0])) / 2
        if "z" in p["axes"]:
            if name in T["front"]: z = T["front"][name][1]
            elif base in T["side"]: z = T["side"][base][1]
        if "y" in p["axes"] and base in T["side"]: y = T["side"][base][0]
        cf_ = conf.get(name, conf.get(base, 1.0)) if p.get("use_conf", True) else 1.0
        k = p.get("k", 1.0) * cf_
        if p.get("ky") is not None: k = (k, p["ky"] * cf_, k)                 # 側面 y 另外給比例
        tg.append(dict(idx=LMI[name], target=(x, y, z), r=p["r"], k=k, cap=p.get("cap"), side=sg, name=name))
    print("套圖對齊：瞳距 %.1f mm、%d 個目標" % (_ipd * 1000, len(tg)))
    move_to_targets(bme, tg, _mask)
    bme.update()
    if "jaw_line" in basemesh:
        _mid0 = [v.co for v, b in zip(bme.vertices, _mask) if b and abs(v.co.x) < 0.008 and _mid.z - 0.16 < v.co.z < _mid.z - 0.085]
        _cf = max(_mid0, key=lambda c: c.y)
        _cz = min(c.z for c in _mid0 if c.y > _cf.y - 0.015)
        basemesh["jaw_line"] = [basemesh["jaw_line"][0], _cz]
        print("套圖對齊後：眼到下巴 %.1f mm（%.2f 瞳距）" % ((_mid.z - _cz) * 1000, (_mid.z - _cz) / _ipd))

# ---- 臉部循環 r07：左嘴角往外（嘴唇左半邊整片往外拉，唇峰跟著）＋鼻根往下往後 ----
# mouth_shift：side＝-1（角色左＝-X）；位移量 |x| 從中線 0 線性升到唇峰 peak（唇峰點的 |x|），再線性變到嘴角 corner，嘴角外 fade 內淡出；
# 唇縫上下 z_full 內全效、z_fade 外 0；位移後沿原本表面滑（正前方高度場：y 補上「新 x 處表面 − 舊 x 處表面」）→ 不會鼓起或陷進去。
# 臉部循環 r10：mouth_shifts（清單）＝左右各一次（嘴角兩邊都到 22.5 mm）；沒有就用舊的單邊 mouth_shift
for MS in (CFG.get("mouth_shifts") or [CFG.get("mouth_shift")]):
 if MS:
    from mathutils.bvhtree import BVHTree as _BVH
    def _S(t):
        t = max(0.0, min(1.0, t)); return t * t * (3 - 2 * t)
    bme = basemesh.data
    _gi = basemesh.vertex_groups["body"].index
    _inb = [any(g.group == _gi for g in v.groups) for v in bme.vertices]
    _tb = _BVH.FromPolygons([v.co.copy() for v in bme.vertices], [list(p.vertices) for p in bme.polygons if all(_inb[i] for i in p.vertices)])
    LMI = CFG["face_landmarks"]; sg = MS.get("side", -1); sd = "L" if sg < 0 else "R"
    pc = bme.vertices[LMI["mouth_" + sd]].co.copy(); pp = bme.vertices[LMI["lip_peak_" + sd]].co.copy()
    seam = pc.z; ac, ap = abs(pc.x), abs(pp.x)
    dC, dP = MS["corner"], MS["peak"]
    _sm = MS.get("smooth", 0.0)       # r08：中線到唇峰改成「線性 × (1−smooth) ＋ 平滑曲線 × smooth」→ 中線附近拉長變少、唇縫中間不折
    def _d(ax):
        if ax <= ap:
            t_ = ax / ap
            return dP * ((1 - _sm) * t_ + _sm * t_ * t_ * (3 - 2 * t_))
        if ax <= ac: return dP + (dC - dP) * (ax - ap) / (ac - ap)
        return dC * (1 - _S((ax - ac) / MS.get("fade", 0.012)))
    def _sy(x, z):
        h = _tb.ray_cast(Vector((x, pc.y + 0.2, z)), Vector((0, -1, 0)))
        return h[0].y if h[0] is not None else None
    _pc = {}
    def _prof(x):
        k = round(x, 4)
        if k not in _pc:
            ys = [_sy(x, seam + dz_) for dz_ in (-0.012, -0.010, -0.008, 0.008, 0.010, 0.012)]
            ys = [y for y in ys if y is not None]
            _pc[k] = sum(ys) / len(ys) if ys else 0.0
        return _pc[k]
    moves = []
    for i, v in enumerate(bme.vertices):
        c = v.co
        if not _inb[i] or c.x * sg < 0 or c.y < pc.y - MS.get("depth", 0.020): continue
        dz = abs(c.z - seam)
        if dz >= MS["z_fade"]: continue
        w = 1 - _S((dz - MS["z_full"]) / (MS["z_fade"] - MS["z_full"]))
        dd = _d(abs(c.x)) * w
        if dd < 1e-6: continue
        nx = c.x + sg * dd
        # y 補償只跟 x 有關（同一個 x 的點補一樣多 → 唇縫、嘴唇內側不會錯開或皺起來）：
        # 臉頰輪廓＝唇縫上下 8～12 mm（嘴唇外面的皮膚）的表面 y 平均，補「新 x − 舊 x」的差
        dy = _prof(nx) - _prof(c.x)
        moves.append((i, nx, dy))
    # r08：唇縫中間往下彎（lip_bow.seam_sag）原本左右對稱，左半邊被拉長後變寬 → 依新 x 重算彎的量（中間左右對稱，不出折角）
    _ss = (CFG.get("lip_bow") or {}).get("seam_sag") if MS.get("resag") else None
    _sz = sum(v.co.z for v in parts["eyes"].data.vertices) / len(parts["eyes"].data.vertices) + CFG["lip_close"]["dz"]
    def _sagw(x):
        return 0.5 + 0.5 * math.cos(math.pi * abs(x) / _ss[1]) if abs(x) < _ss[1] else 0.0
    nrs = 0
    for i, nx, dy in moves:
        c = bme.vertices[i].co
        if _ss and abs(c.z - _sz) < _ss[2]:
            wz_ = 0.5 + 0.5 * math.cos(math.pi * abs(c.z - _sz) / _ss[2])
            c.z -= _ss[0] * (_sagw(nx) - _sagw(c.x)) * wz_; nrs += 1
        c.x = nx; c.y += dy
    if _ss: print("唇縫下彎依新位置重算：%d 點" % nrs)
    bme.update()
    print("嘴角往外（%s）：嘴角 |x| %.1f → %.1f mm、唇峰 |x| %.1f → %.1f mm、%d 點"
          % ("左" if sg < 0 else "右", ac * 1000, abs(bme.vertices[LMI["mouth_" + sd]].co.x) * 1000, ap * 1000, abs(bme.vertices[LMI["lip_peak_" + sd]].co.x) * 1000, len(moves)))
NS = CFG.get("nasion_sculpt")
if NS:
    bme = basemesh.data
    _gi = basemesh.vertex_groups["body"].index
    nc = bme.vertices[CFG["face_landmarks"]["nasion"]].co.copy()
    D = Vector((0.0, -NS["back"], -NS["down"])); n = 0
    for v in bme.vertices:
        if not any(g.group == _gi for g in v.groups): continue
        dv = v.co - nc
        d = Vector((dv.x / NS["r"][0], dv.y / NS["r"][1], dv.z / NS["r"][2])).length
        if d >= 1: continue
        v.co += D * (0.5 + 0.5 * math.cos(math.pi * d)); n += 1
    bme.update()
    print("鼻根往下 %.1f、往後 %.1f mm（%d 點）" % (NS["down"] * 1000, NS["back"] * 1000, n))

# ---- 臉部循環 r08：嘴唇整片往前（側面唇的厚度、立體感）、鼻翼往下、左外眼角往外 ----
# lip_fwd：唇縫為中心，往前 y：中線 center → 嘴角 corner（平滑內插），嘴角外 x_fade 內淡出；唇縫上方 z_up、下方 z_dn（全效, 0）；
#          深度＝正前方射線打到的表面 − 頂點 y：depth[0] 內全效、depth[1] 外 0（嘴唇內側只帶一點 → 唇變厚）
LFW = CFG.get("lip_fwd")
if LFW:
    from mathutils.bvhtree import BVHTree as _BVH
    def _S(t):
        t = max(0.0, min(1.0, t)); return t * t * (3 - 2 * t)
    bme = basemesh.data
    _gi = basemesh.vertex_groups["body"].index
    _inb = [any(g.group == _gi for g in v.groups) for v in bme.vertices]
    _tb = _BVH.FromPolygons([v.co.copy() for v in bme.vertices], [list(p.vertices) for p in bme.polygons if all(_inb[i] for i in p.vertices)])
    LMI = CFG["face_landmarks"]
    _sz = (bme.vertices[LMI["mouth_R"]].co.z + bme.vertices[LMI["mouth_L"]].co.z) / 2      # 唇縫高度＝兩嘴角平均（lip_close 的 dz 比實際唇縫低 4 mm）
    _ac = {1: abs(bme.vertices[LMI["mouth_R"]].co.x), -1: abs(bme.vertices[LMI["mouth_L"]].co.x)}
    _y0 = bme.vertices[LMI["mouth_center"]].co.y
    mv = []
    for i, v in enumerate(bme.vertices):
        c = v.co
        if not _inb[i] or c.y < _y0 - 0.040: continue
        sg_ = 1 if c.x >= 0 else -1; ac_ = _ac[sg_]; ax = abs(c.x)
        if ax > ac_ + LFW["x_fade"]: continue
        dz = c.z - _sz
        if dz > LFW["z_up"][1] or dz < -LFW["z_dn"][1]: continue
        wz = 1 - _S((dz - LFW["z_up"][0]) / (LFW["z_up"][1] - LFW["z_up"][0])) if dz > 0 else 1 - _S((-dz - LFW["z_dn"][0]) / (LFW["z_dn"][1] - LFW["z_dn"][0]))
        wx = 1 - _S((ax - ac_) / LFW["x_fade"])
        h = _tb.ray_cast(Vector((c.x, c.y + 0.1, c.z)), Vector((0, -1, 0)))
        dep = (h[0].y - c.y) if h[0] is not None else 0.0
        wd = 1 - _S((dep - LFW["depth"][0]) / (LFW["depth"][1] - LFW["depth"][0]))
        # 嘴角藏在上下唇後面（正前方射線先打到唇，深 14～15 mm）→ 嘴角附近深度範圍放寬到 corner_depth
        cdp = LFW.get("corner_depth")
        if cdp:
            kc = _S((ax - (ac_ - 0.008)) / 0.006) * (1 - _S((ax - ac_ - 0.003) / 0.006))
            wd = max(wd, kc * (1 - _S((dep - cdp[0]) / (cdp[1] - cdp[0]))))
        dy = LFW["center"] + (LFW["corner"] - LFW["center"]) * _S(ax / ac_)
        w = wz * wx * wd
        if w > 1e-4: mv.append((i, dy * w))
    for i, dy in mv:
        bme.vertices[i].co.y += dy
    bme.update()
    print("嘴唇往前：中線 %.1f、嘴角 %.1f mm、%d 點；嘴縫中點 y %.4f → %.4f" % (LFW["center"] * 1000, LFW["corner"] * 1000, len(mv), _y0, bme.vertices[LMI["mouth_center"]].co.y))
# ala_down：鼻翼特徵點往下（餘弦半徑 r）
AD = CFG.get("ala_down")
if AD:
    bme = basemesh.data
    _gi = basemesh.vertex_groups["body"].index
    for nm in ("ala_R", "ala_L"):
        c0 = bme.vertices[CFG["face_landmarks"][nm]].co.copy(); n = 0
        sg_ = 1 if c0.x > 0 else -1
        for v in bme.vertices:
            if v.co.x * sg_ < 0.0005: continue
            d = (v.co - c0).length
            if d >= AD["r"] or not any(g.group == _gi for g in v.groups): continue
            v.co.z -= AD["down"] * (0.5 + 0.5 * math.cos(math.pi * d / AD["r"])); n += 1
        print("鼻翼往下 %s %.1f mm（%d 點）" % (nm, AD["down"] * 1000, n))
    bme.update()
# eye_outer：外眼角往太陽穴拉長（只設定的那隻眼）：一個平滑的 x 位移場，同時套在皮膚、眼球、睫毛、眉毛網格 → 眼皮、睫毛、眼球一起動，不出縫不穿模。
#   瞳孔外 x0 起到眼裂外角：0 → D（smoothstep）；外角外 fade 內淡回 0；|z−球心| z_full 內全效、z_fade 外 0；球心往後 y_full 內全效、y_fade 外 0
EO = CFG.get("eye_outer")
if EO:
    import numpy as _np
    from mathutils.bvhtree import BVHTree as _BVH
    def _S(t):
        t = max(0.0, min(1.0, t)); return t * t * (3 - 2 * t)
    bme = basemesh.data
    _gi = basemesh.vertex_groups["body"].index
    _inb = [any(g.group == _gi for g in v.groups) for v in bme.vertices]
    def _open2(sg, C):
        tb = _BVH.FromPolygons([v.co.copy() for v in bme.vertices], [list(p.vertices) for p in bme.polygons if all(_inb[i] for i in p.vertices)])
        ed = parts["eyes"].data
        te = _BVH.FromPolygons([v.co.copy() for v in ed.vertices], [list(p.vertices) for p in ed.polygons])
        cols = {}
        for ix in range(32, 232):
            for iz in range(-40, 41):
                o = Vector((sg * ix * 0.00025, C.y + 0.3, C.z + iz * 0.00025))
                hb = tb.ray_cast(o, Vector((0, -1, 0))); he = te.ray_cast(o, Vector((0, -1, 0)))
                if he[0] is not None and (hb[0] is None or he[3] < hb[3]): cols.setdefault(ix * 0.00025, []).append(iz * 0.00025)
        return min(cols), max(cols), max(max(v) - min(v) + 0.00025 for v in cols.values())
    for sd, D in EO["move"].items():
        sg = 1 if sd == "R" else -1
        _lift = EO.get("lift", {}).get(sd, 0.0)
        Q = _np.array([v.co[:] for v in parts["eyes"].data.vertices if v.co.x * sg > 0])
        _A = _np.c_[2 * Q, _np.ones(len(Q))]; _b = (Q ** 2).sum(1)
        _s = _np.linalg.lstsq(_A, _b, rcond=None)[0]; C = Vector(_s[:3])
        ain, aout, hgt = _open2(sg, C)
        a0 = abs(C.x) + EO["x0"]
        def _dx(ax):
            if ax <= a0: return 0.0
            if ax <= aout: return D * _S((ax - a0) / (aout - a0))
            return D * (1 - _S((ax - aout) / EO["fade"]))
        n = 0
        objs = [basemesh, parts["eyes"], parts["eyelashes"]] + ([parts["eyebrows"]] if parts.get("eyebrows") else [])
        _x_before = sum(v.co.x for v in parts["eyes"].data.vertices if v.co.x * sg > 0)
        for o in objs:
            for v in o.data.vertices:
                c = v.co
                if c.x * sg <= 0: continue
                dz = abs(c.z - C.z); 
                if dz >= EO["z_fade"]: continue
                yb = C.y - c.y
                if yb >= EO["y_fade"]: continue
                w = (1 - _S((dz - EO["z_full"]) / (EO["z_fade"] - EO["z_full"]))) * (1 - _S((yb - EO["y_full"]) / (EO["y_fade"] - EO["y_full"])))
                d = _dx(abs(c.x)) * w
                if abs(d) < 1e-7: continue
                c.x += sg * d; n += 1
                if _lift and o is not parts["eyes"] and D:                 # r10：外眼角往上（眼皮、睫毛；眼球不動）
                    c.z += _lift * d / D
            if o is parts["eyes"] and EO.get("keep_center"):
                # 眼球頂點平均（評估的瞳孔／瞳距用它）不要跟著外移 → 後半球（看不到）往內補回同樣的總量
                _ev_ = [v for v in o.data.vertices if v.co.x * sg > 0]
                _back = [v for v in _ev_ if v.co.y < C.y - 0.006]
                _tot = sum(v.co.x for v in _ev_) - _x_before
                for v in _back: v.co.x -= _tot / len(_back)
                print("眼球平均 x 補回 %.2f mm（後半球 %d 點）" % (_tot * 1000, len(_back)))
            o.data.update()
        ain2, aout2, hgt2 = _open2(sg, C)
        print("外眼角往外 %s %.1f mm（%d 點）：看得到的眼裂 |x| %.2f～%.2f → %.2f～%.2f mm、高 %.2f → %.2f mm"
              % ("右" if sg > 0 else "左", D * 1000, n, ain * 1000, aout * 1000, ain2 * 1000, aout2 * 1000, hgt * 1000, hgt2 * 1000))

# ---- 臉部循環 r09：唇縫焊回（開縫、鋸齒）＋眼窩深度（摺痕、眉骨、鼻根、內眼角、下眼瞼、淚溝）；程式在 face_r09.py ----
# 放在瀏海之前：眉骨往前之後瀏海才照新的皮膚長
import face_r09
if CFG.get("lip_weld"):
    face_r09.lip_weld(basemesh, CFG)
if CFG.get("orbit_r09"):
    face_r09.orbit_depth(basemesh, parts, CFG)
# ---- 臉部循環 r10：照比例研究修臉型（鼻根、鼻尖、嘴唇、下巴、雙顴、下顎角；face_r10.py）----
import face_r10
if CFG.get("r10"):
    face_r10.sculpt(basemesh, parts, CFG)

if CFG.get("fringe") and (CFG["fringe"].get("locks") or CFG["fringe"].get("bundles") or CFG["fringe"].get("back")):
    # 臉部循環 r02：瀏海改成 3～4 束髮束；髮尾對齊「畫在貼圖上的眉毛」上緣
    from hair_cards import grow_fringe_locks
    _ev = [v.co for v in parts["eyes"].data.vertices]
    _ez = sum(v.z for v in _ev) / len(_ev)
    _bp = CFG.get("fringe_brow", CFG["brow_paint"])          # r06：眉毛改微弧形，瀏海照舊（r05 眉形）對齊，頭髮不動
    def _brow_top(x):
        zc, hw, s = brow_shape(_bp, abs(x))
        if s < 0: zc, hw, _ = brow_shape(_bp, _bp["x0"])     # 眉心：用眉頭高度
        return _ez + zc + hw
    if CFG["fringe"].get("back"):                            # r04：兩層 22 束（後層蓋額頭、前層細碎）
        from hair_cards import grow_fringe_layers
        _fc = dict(CFG["fringe"])
        if _fc.get("peak_clear") and CFG["brow_paint"].get("arch"):
            # r07：實際畫的眉形（微弧，左右各自）上緣，給眉峰上方的髮束對齊用
            def _arch_top(x):
                sd_ = "R" if x > 0 else "L"
                zc, hw, s = brow_shape(CFG["brow_paint"], abs(x), sd_)
                return _ez + zc + hw
            _fc["_arch_top"] = _arch_top
        fr = grow_fringe_layers(basemesh, _brow_top, rig, _fc, CFG["name"] + "_fringe")
    elif CFG["fringe"].get("bundles"):                         # r03：7～8 束尖髮束
        from hair_cards import grow_fringe_bundles
        fr = grow_fringe_bundles(basemesh, _brow_top, rig, CFG["fringe"], CFG["name"] + "_fringe")
    else:
        fr = grow_fringe_locks(basemesh, _brow_top, rig, CFG["fringe"], CFG["name"] + "_fringe")
    bpy.ops.object.select_all(action="DESELECT")
    fr.select_set(True); hair.select_set(True); bpy.context.view_layer.objects.active = hair
    bpy.ops.object.join()
    print("頭髮三角形（含瀏海）", tri_count(hair))
elif CFG.get("fringe"):
    # 臉部循環 r01：厚瀏海（垂到眉毛上緣、5～7 撮尖尾）。在眉毛、眉骨都調完之後才長，尖尾才對得到眉毛上緣
    from hair_cards import grow_fringe
    fr = grow_fringe(basemesh, parts["eyebrows"], rig, CFG["fringe"], CFG["name"] + "_fringe")
    bpy.ops.object.select_all(action="DESELECT")
    fr.select_set(True); hair.select_set(True); bpy.context.view_layer.objects.active = hair
    bpy.ops.object.join()
    print("頭髮三角形（含瀏海）", tri_count(hair))

# 臉部循環 r07：補髮片蓋住角色左太陽穴（畫面右）那塊灰色禿塊
if CFG.get("temple_cards"):
    from hair_cards import grow_patch_cards
    tc = grow_patch_cards(basemesh, rig, CFG["temple_cards"], CFG["name"] + "_temple")
    bpy.ops.object.select_all(action="DESELECT")
    tc.select_set(True); hair.select_set(True); bpy.context.view_layer.objects.active = hair
    bpy.ops.object.join()
    print("頭髮三角形（含太陽穴補髮）", tri_count(hair))

if _HSHIFT is not None:
    _shift_all(_HSHIFT)
    print("頭部錨點：平移回去 %s mm" % (tuple(round(c * 1000, 2) for c in _HSHIFT),))

# 眼睛大小量測（不對稱確認）
eyes = parts["eyes"]
ev = bbox_world(eyes)
L = [v for v in ev if v.x < 0]; R = [v for v in ev if v.x > 0]   # 面向 +Y 時角色左邊在 -X
def width(vv): return max(v.x for v in vv) - min(v.x for v in vv)
print("眼球寬 左/右 =", round(width(L), 5), round(width(R), 5), "差 %.2f%%" % (100 * (1 - min(width(L), width(R)) / max(width(L), width(R)))))
if CFG.get("brow_paint"):
    # 臉部循環 r02：眉毛改畫在臉部貼圖上（facetex.paint_brows），MPFB 眉毛網格刪掉
    bpy.data.objects.remove(parts.pop("eyebrows"))
    print("眉毛網格已刪（改畫在貼圖上）")
else:
    eb = bbox_world(parts["eyebrows"])
    EL = [v for v in eb if v.x < 0]; ER_ = [v for v in eb if v.x > 0]
    print("眉毛最高點 左/右 =", round(max(v.z for v in EL), 4), round(max(v.z for v in ER_), 4))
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
if CFG.get("sketch_detail"):
    # 打草稿第 6 步：貼圖步驟要的錨點改用 s5c 特徵點（舊的頂點編號版在 sketch 幾何上不準；face_sketch_detail.py）
    import face_sketch_detail
    face_sketch_detail.store_face_info(basemesh, parts, CFG)
elif CFG.get("orbit_r09") or CFG.get("skin_r09"):
    face_r09.store_face_info(basemesh, parts, CFG)          # r09：貼圖步驟要的錨點
save(OUT)
print("DONE", OUT)
