# 共用流程第 4 步：身體清理（被衣服蓋住的部分刪掉）、衣服綁骨（從身體轉移權重）、配件剛體綁骨、布料骨頭鏈
# 執行：python run_all.py <角色> rig      輸出：work/<檔>_rigged.blend
# 設定（cfg_<角色>.py）：
#   rigid = {物件後綴: 骨頭}                         剛體配件
#   cover_skip = [物件後綴]                         不拿來判斷「身體被蓋住」的物件（例如背在背上的長槍）
#   chains = [dict(name, obj, parent, deg, ztop, nseg, zbot=None, width=10)]   扇形取點的布料鏈（裙襬、披風、圍裙）
#   chain_paths = [dict(name, parent, pts)]          直接給點的鏈（辮子、綁帶）
#   chain_blend = [dict(obj, ztop, fade, chains=[...], width=95, keep_min=0.0, zmin=-9)]  頂點權重從身體慢慢轉到鏈
#   path_blend = [dict(obj, chain, radius, keep=0.0)]  沿直接給點的鏈附近的頂點
import bpy, bmesh, os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

CFG = load_cfg()
NAME = CFG["name"]
OUT = work(CFG, "rigged")
sc = bpy.context.scene
rig = bpy.data.objects[NAME + "_rig"]
body = bpy.data.objects[NAME + "_body"]
proxy = bpy.data.objects[NAME + "_proxy"]
BONES = [b.name for b in rig.data.bones]
import importlib
_mod = importlib.import_module("cfg_" + char_id())
if hasattr(_mod, "rig_setup"):          # 依骨頭位置算出的鏈設定（每個角色身高不同）
    CFG.update(_mod.rig_setup({b.name: b.head_local.copy() for b in rig.data.bones}))
MPFB_PARTS = {NAME + "_" + k for k in ("body", "proxy", "eyes", "eyebrows", "eyelashes", "hair", "rig")}


def activate(o):
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = o; o.select_set(True)


def bone(n): return rig.data.bones[n]


# 衣服／配件物件（clothes、props 步驟產生，還沒綁到骨架）
NEW = [o for o in bpy.data.objects if o.type == "MESH" and o.name not in MPFB_PARTS and o.parent is None]
RIGID = {NAME + "_" + k: b for k, b in CFG.get("rigid", {}).items()}
SKIP = {NAME + "_" + k for k in CFG.get("cover_skip", [])}

# ---------- 0) 權重來源：完整身體的複本 ----------
src = body.copy(); src.data = body.data.copy(); src.name = "wsrc"
sc.collection.objects.link(src)
for m in list(src.modifiers):
    src.modifiers.remove(m)
bm = bmesh.new(); bm.from_mesh(src.data)
dl = bm.verts.layers.deform.active
bidx = src.vertex_groups["body"].index
bm.verts.ensure_lookup_table()
bmesh.ops.delete(bm, geom=[v for v in bm.verts if bidx not in v[dl]], context="VERTS"); bm.to_mesh(src.data); bm.free()
for g in list(src.vertex_groups):
    if g.name not in BONES:
        src.vertex_groups.remove(g)
src.parent = None; src.matrix_world = body.matrix_world.copy()

# ---------- 1) 身體：沿法線往外打射線，碰到衣服（距離內）就算被蓋住 → 刪掉 ----------
cover = [o for o in NEW if o.name not in SKIP and o.name not in RIGID] + [o for o in NEW if o.name in RIGID and o.name not in SKIP and CFG.get("rigid_cover", False)]
bmc = bmesh.new()
for o in cover:
    t = o.data.copy(); t.transform(o.matrix_world); bmc.from_mesh(t); bpy.data.meshes.remove(t)
tree = BVHTree.FromBMesh(bmc)
names = {g.index: g.name for g in body.vertex_groups}
HIDE_B = set(CFG.get("hide_bones", []))      # 主骨頭在這些裡的身體頂點一律刪（例如穿鞋的腳）
HEAD_KEEP = CFG.get("head_keep_z", 9.0)          # 這個高度以上一律保留（頭、臉）
def reach(z):
    # 允許的蓋住距離：腰以下（裙子）比較遠
    return CFG.get("cover_dist_low", 0.09) if z < Z_HIP else CFG.get("cover_dist", 0.05)
Z_HIP = bone("thigh_l").head_local.z
me = body.data
cov = []
for v in me.vertices:
    gs = {names[g.group] for g in v.groups if g.weight > 0.0}
    if "body" not in gs or gs & {"genitals", "nipple", "nippleTip", "toenails"}:
        cov.append(True); continue
    if v.co.z > HEAD_KEEP:
        cov.append(False); continue
    if HIDE_B:
        bw = max(((names[g.group], g.weight) for g in v.groups if names[g.group] in BONES), key=lambda x: x[1], default=(None, 0))[0]
        if bw in HIDE_B:
            cov.append(True); continue
    n = v.normal
    hit = 0
    for d in (n, (n + Vector((0, 0, 0.5))).normalized(), (n + Vector((0, 0, -0.5))).normalized()):
        loc, nor, idx, dist = tree.ray_cast(v.co + d * 0.001, d, reach(v.co.z))
        if loc is not None:
            hit += 1
    cov.append(hit >= 2)
bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
# 只刪「每個頂點都被蓋住」的面，邊緣保留一圈（避免衣服邊緣露出縫）
kill_f = [f for f in bm.faces if all(cov[v.index] for v in f.verts)]
bmesh.ops.delete(bm, geom=kill_f, context="FACES_ONLY")
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
bm.to_mesh(me); bm.free(); bmc.free()
for m in list(body.modifiers):
    if m.type == "MASK":
        body.modifiers.remove(m)
for g in list(body.vertex_groups):
    if g.name not in BONES:
        body.vertex_groups.remove(g)
print("身體剩下三角形", tri_count(body))
bpy.data.objects.remove(proxy)


# ---------- 2) 綁骨 ----------
def transfer(ob):
    for g in list(ob.vertex_groups):
        ob.vertex_groups.remove(g)
    for b in BONES:
        ob.vertex_groups.new(name=b)
    m = ob.modifiers.new("DT", "DATA_TRANSFER")
    m.object = src; m.use_vert_data = True
    m.data_types_verts = {"VGROUP_WEIGHTS"}
    m.vert_mapping = "POLYINTERP_NEAREST"
    m.layers_vgroup_select_src = "ALL"; m.layers_vgroup_select_dst = "NAME"
    activate(ob)
    bpy.ops.object.modifier_move_to_index(modifier="DT", index=0)
    bpy.ops.object.modifier_apply(modifier="DT")
    # 衣服不能綁 Root（Root 走路時不動 → 衣服被拖在後面）。2026-12-14 cloth_fit.py 發現 shell 做的貼身衣服有 0.34～0.47 的 Root 權重。
    # 拿掉 Root 群組，後面 vertex_group_normalize_all 會把剩下的骨頭權重補滿。
    if "Root" in ob.vertex_groups:
        ob.vertex_groups.remove(ob.vertex_groups["Root"])
        ob.vertex_groups.new(name="Root")       # 群組名稱留著（空的），骨頭清單順序不變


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

for ob in NEW:
    bind(ob)
    if ob.name in RIGID:
        rigid(ob, RIGID[ob.name])
    else:
        transfer(ob)
print("綁骨物件", [o.name for o in NEW])

# ---------- 3) 布料骨頭鏈 ----------
CY = bone("pelvis").head_local.y
def phi_of(co):
    return math.atan2(co.x, co.y - CY) % (2 * math.pi)
def ang_d(a, b):
    return abs((a - b + math.pi) % (2 * math.pi) - math.pi)

def path_from_verts(ob, sel, n_seg, top_z, bot_z=None):
    pts = sorted([ob.matrix_world @ v.co for v in ob.data.vertices if sel(v.co)], key=lambda p: -p.z)
    if len(pts) < 4:
        return None
    z0 = top_z; z1 = pts[-1].z if bot_z is None else max(bot_z, pts[-1].z)
    out = []
    for k in range(n_seg + 1):
        z = z0 + (z1 - z0) * k / n_seg
        near = [p for p in pts if abs(p.z - z) < 0.03] or [min(pts, key=lambda p: abs(p.z - z))]
        c = sum(near, Vector()) / len(near); c.z = z
        # 鏈放在布的外表面附近（取最外側一點的平均），擺動時才不會穿進身體
        out.append(c)
    return out

CHAINS = {}
for ch in CFG.get("chains", []):
    ob = bpy.data.objects[NAME + "_" + ch["obj"]]
    a = math.radians(ch["deg"]); w = math.radians(ch.get("width", 10))
    p = path_from_verts(ob, lambda co, a=a, w=w, ch=ch: co.z < ch["ztop"] and ang_d(phi_of(co), a) < w, ch["nseg"], ch["ztop"], ch.get("zbot"))
    CHAINS[ch["name"]] = (ch["parent"], p)
for ch in CFG.get("chain_paths", []):
    CHAINS[ch["name"]] = (ch["parent"], [Vector(p) for p in ch["pts"]])

activate(rig)
bpy.ops.object.mode_set(mode="EDIT")
eb = rig.data.edit_bones
for nm, (par, pts) in CHAINS.items():
    if pts is None:
        print("!! 找不到鏈路徑", nm); continue
    prev = eb[par]
    for k in range(len(pts) - 1):
        b = eb.new("%s_%d" % (nm, k + 1))
        b.head = pts[k]; b.tail = pts[k + 1]
        if (b.tail - b.head).length < 0.01:
            b.tail = b.head + Vector((0, 0, -0.03))
        b.roll = 0; b.parent = prev; b.use_connect = k > 0; b.use_deform = True
        prev = b
bpy.ops.object.mode_set(mode="OBJECT")
ALL = [b.name for b in rig.data.bones]
print("骨頭總數", len(ALL))


def chain_bones(nm):
    return [b for b in ALL if b.startswith(nm + "_") and b[len(nm) + 1:].isdigit()]

def seg_weights(co, nm):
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
    if f < 0.5 and i > 0:
        w[bs[i - 1]] = 0.5 - f; w[bs[i]] = 0.5 + f
    elif f >= 0.5 and i < len(bs) - 1:
        w[bs[i]] = 1.5 - f; w[bs[i + 1]] = f - 0.5
    else:
        w[bs[i]] = 1.0
    return w

def blend_into(ob, fn):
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
            if not chain_bones(nm):
                continue
            for b, w in seg_weights(v.co, nm).items():
                new[b] = new.get(b, 0) + (1 - keep) * (cw / csum) * w
        for k, w in new.items():
            gi[k].add([v.index], w, "REPLACE")

DEG = {ch["name"]: ch["deg"] for ch in CFG.get("chains", [])}
for spec in CFG.get("chain_blend", []):
    ob = bpy.data.objects[NAME + "_" + spec["obj"]]
    table = {n: DEG[n] for n in spec["chains"] if n in DEG and chain_bones(n)}
    width = math.radians(spec.get("width", 95))
    def fn(co, spec=spec, table=table, width=width):
        if co.z > spec["ztop"] or co.z < spec.get("zmin", -9):
            return 1.0, None
        keep = max(spec.get("keep_min", 0.0), 1.0 - (spec["ztop"] - co.z) / spec["fade"])
        p = phi_of(co); out = {}
        for nm, deg in table.items():
            d = ang_d(p, math.radians(deg))
            if d < width:
                out[nm] = 0.5 + 0.5 * math.cos(math.pi * d / width)
        return keep, out
    blend_into(ob, fn)
for spec in CFG.get("path_blend", []):
    ob = bpy.data.objects[NAME + "_" + spec["obj"]]
    nm = spec["chain"]
    def fn(co, nm=nm, spec=spec):
        bs = chain_bones(nm)
        if not bs:
            return 1.0, None
        d = min((co - (rig.data.bones[b].head_local + (rig.data.bones[b].tail_local - rig.data.bones[b].head_local) * max(0.0, min(1.0, (co - rig.data.bones[b].head_local).dot(rig.data.bones[b].tail_local - rig.data.bones[b].head_local) / (rig.data.bones[b].tail_local - rig.data.bones[b].head_local).length_squared)))).length for b in bs)
        if d > spec["radius"]:
            return 1.0, None
        h0 = rig.data.bones[bs[0]].head_local
        if co.z > h0.z + 0.01:
            return 1.0, None
        k = min(1.0, (h0.z - co.z) / spec.get("fade", 0.06))
        return max(spec.get("keep", 0.0), 1 - k), {nm: 1.0}
    blend_into(ob, fn)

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
for nm in CHAINS:
    print("鏈", nm, "父骨", CHAINS[nm][0], "節數", len(chain_bones(nm)))
save(OUT)
print("DONE", OUT)
