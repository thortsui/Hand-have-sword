# 第 4 步：身體清理、衣服綁骨（從身體轉移權重）、加布料骨頭鏈
# 執行：blender -b work/01-hero_props.blend --python rig_clothes.py
# 輸出：src/work/01-hero_rigged.blend
import bpy, bmesh, os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

OUT = os.path.join(SRC, "work", "01-hero_rigged.blend")
NAME = "hero01"
sc = bpy.context.scene
rig = bpy.data.objects[NAME + "_rig"]
body = bpy.data.objects[NAME + "_body"]
proxy = bpy.data.objects[NAME + "_proxy"]
BONES = [b.name for b in rig.data.bones]


def activate(o):
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = o; o.select_set(True)


def bone(n): return rig.data.bones[n]


# ---------- 0) 權重來源：完整身體的複本（只留骨頭群組）----------
src = body.copy(); src.data = body.data.copy(); src.name = "wsrc"
sc.collection.objects.link(src)
for m in list(src.modifiers):
    src.modifiers.remove(m)
# 先刪掉 helper 幾何（要在刪群組之前，群組索引才對）
bm = bmesh.new(); bm.from_mesh(src.data)
dl = bm.verts.layers.deform.active
bidx = src.vertex_groups["body"].index
bm.verts.ensure_lookup_table()
kill = [v for v in bm.verts if bidx not in v[dl]]
bmesh.ops.delete(bm, geom=kill, context="VERTS"); bm.to_mesh(src.data); bm.free()
for g in list(src.vertex_groups):
    if g.name not in BONES:
        src.vertex_groups.remove(g)
src.parent = None; src.matrix_world = body.matrix_world.copy()


# ---------- 1) 身體：刪掉被衣服完全蓋住的部分 ----------
def dominant_list(ob):
    names = {g.index: g.name for g in ob.vertex_groups}
    out = []
    for v in ob.data.vertices:
        best, bw = None, 0
        for g in v.groups:
            n = names.get(g.group)
            if n in BONES and g.weight > bw:
                best, bw = n, g.weight
        out.append(best)
    return out

dom = dominant_list(body)
names = {g.index: g.name for g in body.vertex_groups}
KEEP_HEAD = {"head", "neck_01"}
HANDS = {n for n in BONES if any(k in n for k in ("hand_", "index", "middle", "ring_", "pinky", "thumb"))}
def keep(v, d):
    gs = {names[g.group] for g in v.groups if g.weight > 0.0}
    if "body" not in gs:
        return False                       # helper 幾何
    if gs & {"genitals", "nipple", "nippleTip", "toenails"}:
        return False
    if d in KEEP_HEAD:
        return v.co.z > 1.43
    if d in HANDS:
        return True
    for s in ("l", "r"):
        if d == "lowerarm_" + s:
            h = bone("lowerarm_" + s).head_local; t = bone("lowerarm_" + s).tail_local
            return (v.co - h).dot(t - h) / (t - h).length_squared > 0.78
    return False
bm = bmesh.new(); bm.from_mesh(body.data); bm.verts.ensure_lookup_table()
kill = [bm.verts[i] for i, (v, d) in enumerate(zip(body.data.vertices, dom)) if not keep(v, d)]
bmesh.ops.delete(bm, geom=kill, context="VERTS"); bm.to_mesh(body.data); bm.free()
for m in list(body.modifiers):
    if m.type == "MASK":
        body.modifiers.remove(m)
for g in list(body.vertex_groups):
    if g.name not in BONES:
        body.vertex_groups.remove(g)
# 拿掉沒用到的材質槽
used = {p.material_index for p in body.data.polygons}
print("身體剩下三角形", tri_count(body), "材質", [body.data.materials[i].name for i in sorted(used)])
bpy.data.objects.remove(proxy)


# ---------- 2) 權重轉移 ----------
def transfer(ob):
    for g in list(ob.vertex_groups):
        ob.vertex_groups.remove(g)
    for b in BONES:
        ob.vertex_groups.new(name=b)
    m = ob.modifiers.new("DT", "DATA_TRANSFER")
    m.object = src
    m.use_vert_data = True
    m.data_types_verts = {"VGROUP_WEIGHTS"}
    m.vert_mapping = "POLYINTERP_NEAREST"
    m.layers_vgroup_select_src = "ALL"
    m.layers_vgroup_select_dst = "NAME"
    activate(ob)
    bpy.ops.object.modifier_move_to_index(modifier="DT", index=0)
    bpy.ops.object.modifier_apply(modifier="DT")


def rigid(ob, bone_name):
    for g in list(ob.vertex_groups):
        ob.vertex_groups.remove(g)
    g = ob.vertex_groups.new(name=bone_name)
    g.add(list(range(len(ob.data.vertices))), 1.0, "REPLACE")


def bind(ob):
    mw = ob.matrix_world.copy()
    ob.parent = rig; ob.matrix_world = mw
    activate(ob); bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    ob.parent = rig; ob.matrix_parent_inverse = rig.matrix_world.inverted()
    if not any(m.type == "ARMATURE" for m in ob.modifiers):
        a = ob.modifiers.new("Armature", "ARMATURE"); a.object = rig

CLOTH = ["robe", "cape", "shirt", "pants", "boots", "cuffs", "boot_metal"]
for n in CLOTH:
    ob = bpy.data.objects[NAME + "_" + n]
    bind(ob); transfer(ob)
for n, b in (("belt", "pelvis"), ("book", "pelvis"), ("sword", "pelvis"), ("scabbard", "pelvis"), ("brooch", "spine_03")):
    ob = bpy.data.objects[NAME + "_" + n]
    bind(ob); rigid(ob, b)


# ---------- 3) 布料骨頭鏈 ----------
CHAINS = {}   # name -> (parent, [points])

def path_from_verts(ob, sel, n_seg, top_z=None):
    """取一群頂點，依高度排序後等距取點，當骨頭鏈路徑。"""
    pts = sorted([ob.matrix_world @ v.co for v in ob.data.vertices if sel(v.co)], key=lambda p: -p.z)
    if len(pts) < 4:
        return None
    z0 = top_z if top_z is not None else pts[0].z
    z1 = pts[-1].z
    out = []
    for k in range(n_seg + 1):
        z = z0 + (z1 - z0) * k / n_seg
        near = [p for p in pts if abs(p.z - z) < 0.03] or [min(pts, key=lambda p: abs(p.z - z))]
        c = sum(near, Vector()) / len(near); c.z = z
        out.append(c)
    return out

def phi_of(co, cy=0.01):
    return math.atan2(co.x, co.y - cy) % (2 * math.pi)

def ang_d(a, b):
    return abs((a - b + math.pi) % (2 * math.pi) - math.pi)

robe = bpy.data.objects[NAME + "_robe"]
cape = bpy.data.objects[NAME + "_cape"]
SKIRT_TOP = 0.95
ROBE_CH = {"cloth_robe_front_L": 318, "cloth_robe_front_R": 42, "cloth_robe_back_L": 205, "cloth_robe_back_R": 155}
for nm, deg in ROBE_CH.items():
    a = math.radians(deg)
    p = path_from_verts(robe, lambda co: co.z < SKIRT_TOP and ang_d(phi_of(co), a) < math.radians(9), 4, top_z=SKIRT_TOP)
    CHAINS[nm] = ("pelvis", p, a)
CAPE_CH = {"cloth_cape_L": 215, "cloth_cape_C": 180, "cloth_cape_R": 145}
for nm, deg in CAPE_CH.items():
    a = math.radians(deg)
    p = path_from_verts(cape, lambda co: co.z < 1.40 and ang_d(phi_of(co), a) < math.radians(10), 4 if nm != "cloth_cape_C" else 3, top_z=1.40)
    CHAINS[nm] = ("spine_03", p, a)
for s, S in (("l", "L"), ("r", "R")):
    h = bone("lowerarm_" + s).head_local; t = bone("lowerarm_" + s).tail_local
    down = Vector((0, 0, -0.035))
    pts = [h.lerp(t, f) + down for f in (0.45, 0.65, 0.82, 0.98)]
    CHAINS["cloth_sleeve_" + S] = ("lowerarm_" + s, pts, None)

activate(rig)
bpy.ops.object.mode_set(mode="EDIT")
eb = rig.data.edit_bones
for nm, (par, pts, a) in CHAINS.items():
    if pts is None:
        print("!! 找不到鏈路徑", nm); continue
    prev = eb[par]
    for k in range(len(pts) - 1):
        b = eb.new("%s_%d" % (nm, k + 1))
        b.head = pts[k]; b.tail = pts[k + 1]
        if (b.tail - b.head).length < 0.01:
            b.tail = b.head + Vector((0, 0, -0.03))
        b.roll = 0
        b.parent = prev
        b.use_connect = k > 0
        b.use_deform = True
        prev = b
bpy.ops.object.mode_set(mode="OBJECT")
ALL = [b.name for b in rig.data.bones]
print("骨頭總數", len(ALL))


# ---------- 4) 布料頂點分到鏈上（平順） ----------
def chain_bones(nm):
    return [b for b in ALL if b.startswith(nm + "_") and b[len(nm) + 1:].isdigit()]

def seg_weights(ob, co, nm):
    """沿鏈投影，回傳 {骨頭: 權重}（相鄰骨頭線性過渡）。"""
    bs = chain_bones(nm)
    best = None
    for i, b in enumerate(bs):
        h = rig.data.bones[b].head_local; t = rig.data.bones[b].tail_local
        d = t - h; f = max(0.0, min(1.0, (co - h).dot(d) / d.length_squared))
        dist = (h + d * f - co).length
        if best is None or dist < best[0]:
            best = (dist, i, f)
    _, i, f = best
    w = {}
    # 骨頭中段權重最大，兩端和鄰骨平分
    if f < 0.5 and i > 0:
        w[bs[i - 1]] = 0.5 - f; w[bs[i]] = 0.5 + f
    elif f >= 0.5 and i < len(bs) - 1:
        w[bs[i]] = 1.5 - f; w[bs[i + 1]] = f - 0.5
    else:
        w[bs[i]] = 1.0
    return w

def blend_into(ob, fn):
    """fn(co) -> (原權重保留比例 keep, {鏈名: 權重})"""
    gi = {g.name: g for g in ob.vertex_groups}
    for b in ALL:
        if b not in gi:
            gi[b] = ob.vertex_groups.new(name=b)
    idx2name = {g.index: g.name for g in ob.vertex_groups}
    for v in ob.data.vertices:
        keep, chains = fn(v.co)
        if keep >= 0.999 or not chains:
            continue
        old = {idx2name[g.group]: g.weight for g in v.groups}
        tot = sum(old.values()) or 1
        new = {k: keep * w / tot for k, w in old.items()}
        csum = sum(chains.values()) or 1
        for nm, cw in chains.items():
            for b, w in seg_weights(ob, v.co, nm).items():
                new[b] = new.get(b, 0) + (1 - keep) * (cw / csum) * w
        for k, w in new.items():
            gi[k].add([v.index], w, "REPLACE")

def sector(co, table, width):
    p = phi_of(co); out = {}
    for nm, deg in table.items():
        d = ang_d(p, math.radians(deg))
        if d < width:
            out[nm] = 0.5 + 0.5 * math.cos(math.pi * d / width)
    return out

def robe_fn(co):
    if co.z > SKIRT_TOP:
        return 1.0, None
    s = (SKIRT_TOP - co.z) / 0.5
    keep = max(0.0, 1.0 - s * 4.0)          # 腰下 12 cm 內慢慢從身體權重轉到鏈
    return keep, sector(co, ROBE_CH, math.radians(95))
def sleeve_fn(co):
    for s, S in (("l", "L"), ("r", "R")):
        h = bone("lowerarm_" + s).head_local; t = bone("lowerarm_" + s).tail_local
        f = (co - h).dot(t - h) / (t - h).length_squared
        if 0.35 < f < 1.1 and (co - h.lerp(t, max(0, min(1, f)))).length < 0.09:
            return 1.0 - 0.35 * min(1.0, (f - 0.35) / 0.5), {"cloth_sleeve_" + S: 1.0}
    return 1.0, None
def robe_all(co):
    k, c = robe_fn(co)
    if c: return k, c
    return sleeve_fn(co)
blend_into(robe, robe_all)
blend_into(bpy.data.objects[NAME + "_cuffs"], sleeve_fn)

def cape_fn(co):
    if co.z > 1.40:
        return 1.0, None
    s = (1.40 - co.z) / 0.15
    keep = max(0.0, 1.0 - s)
    p = phi_of(co)
    if ang_d(p, math.radians(180)) > math.radians(100):
        return max(keep, 0.6), sector(co, {"cloth_cape_L": 215, "cloth_cape_R": 145}, math.radians(140))
    return keep, sector(co, CAPE_CH, math.radians(55))
blend_into(cape, cape_fn)

# 每點最多 4 根骨頭、正規化
for ob in rig.children:
    if ob.type != "MESH": continue
    activate(ob)
    bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
    bpy.ops.object.vertex_group_clean(group_select_mode="ALL", limit=0.001)
    for g in list(ob.vertex_groups):
        if g.name not in ALL:
            ob.vertex_groups.remove(g)

bpy.data.objects.remove(src)
for nm, (par, pts, a) in CHAINS.items():
    print("鏈", nm, "父骨", par, "節數", len(chain_bones(nm)))
save(OUT)
print("DONE", OUT)
