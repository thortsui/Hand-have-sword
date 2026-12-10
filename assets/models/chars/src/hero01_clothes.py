# 第 2 步：衣服與配件（獨立物件）＋ Blender 布料模擬垂墜
# 執行：blender -b work/01-hero_body.blend --python build_clothes.py
# 輸出：src/work/01-hero_clothes.blend
import bpy, bmesh, os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

OUT = os.path.join(SRC, "work", "01-hero_clothes.blend")
NAME = "hero01"
SIM_FRAMES = 45

rig = bpy.data.objects[NAME + "_rig"]
body = bpy.data.objects[NAME + "_body"]
proxy = bpy.data.objects[NAME + "_proxy"]
BONES = {b.name for b in rig.data.bones}
scene = bpy.context.scene
scene.frame_start, scene.frame_end = 1, SIM_FRAMES + 2


# ---------------- 量測 ----------------
def dominant(obj):
    names = {g.index: g.name for g in obj.vertex_groups}
    out = []
    for v in obj.data.vertices:
        best, bw = None, 0.0
        for g in v.groups:
            n = names.get(g.group)
            if n in BONES and g.weight > bw:
                best, bw = n, g.weight
        out.append(best)
    return out

PDOM = dominant(proxy)
TORSO = {"pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "clavicle_l", "clavicle_r"}

def section(z, bones, tol=0.02):
    vs = [v.co for v, d in zip(proxy.data.vertices, PDOM) if d in bones and abs(v.co.z - z) < tol]
    xs = [v.x for v in vs]; ys = [v.y for v in vs]
    return ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2)

WAIST = section(0.98, TORSO)
HIP = section(0.88, TORSO | {"thigh_l", "thigh_r"})
NECK = section(1.45, {"neck_01", "spine_03"}, 0.012)
print("腰", WAIST, "臀", HIP, "頸", NECK)


def bone_head(n): return rig.data.bones[n].head_local.copy()
def bone_tail(n): return rig.data.bones[n].tail_local.copy()


# ---------------- 網格工具 ----------------
def new_obj(name, bm):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    return ob


def shell_from_proxy(name, face_pred, offset):
    """從低面數代理網格挑出一塊，沿法線往外推，當成貼身衣服的版型。"""
    bm = bmesh.new(); bm.from_mesh(proxy.data)
    bm.verts.ensure_lookup_table(); bm.normal_update()
    normals = [v.normal.copy() for v in bm.verts]
    dom = PDOM
    kill = []
    for f in bm.faces:
        c = f.calc_center_median()
        ds = [dom[v.index] for v in f.verts]
        if not face_pred(c, ds):
            kill.append(f)
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    bm.verts.ensure_lookup_table()
    # 刪掉後索引會變，先記下原本法線（用位置對應）
    for v in bm.verts:
        pass
    ob = None
    # 用原始座標比對法線
    src = {tuple(round(x, 6) for x in proxy.data.vertices[i].co): normals[i] for i in range(len(normals))}
    for v in bm.verts:
        n = src.get(tuple(round(x, 6) for x in v.co))
        if n is not None:
            v.co += n * offset
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    return new_obj(name, bm)


def majority(ds, allowed):
    return sum(1 for d in ds if d in allowed) >= max(2, len(ds) - 1)


def add_pin_group(ob, fn):
    g = ob.vertex_groups.new(name="pin")
    for v in ob.data.vertices:
        w = fn(v.co)
        if w > 0:
            g.add([v.index], min(1.0, w), "REPLACE")
    return g


def make_collider(ob, outer=0.008):
    m = ob.modifiers.new("Collision", "COLLISION")
    ob.collision.thickness_outer = outer
    ob.collision.thickness_inner = 0.02
    ob.collision.cloth_friction = 8.0


def run_cloth(ob, pin="pin", frames=SIM_FRAMES, mass=0.25, tension=12, bend=0.4, shrink=0.0, pin_stiff=1.0, quality=6):
    """跑布料模擬，最後一格套用成網格形狀。"""
    m = ob.modifiers.new("Cloth", "CLOTH")
    s = m.settings
    s.quality = quality
    s.mass = mass
    s.tension_stiffness = s.compression_stiffness = tension
    s.shear_stiffness = tension * 0.6
    s.bending_stiffness = bend
    s.air_damping = 2.0
    s.vertex_group_mass = pin
    s.pin_stiffness = pin_stiff
    s.shrink_min = shrink
    cs = m.collision_settings
    cs.distance_min = 0.006
    cs.collision_quality = 4
    cs.use_self_collision = False
    m.point_cache.frame_start = 1
    m.point_cache.frame_end = frames + 1
    rest = rest_lengths(ob)
    for f in range(1, frames + 1):
        scene.frame_set(f)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.modifier_apply(modifier=m.name)
    ob.select_set(False)
    scene.frame_set(1)
    fix_spikes(ob, rest)
    print("布料模擬完成", ob.name, "格數", frames)


def rest_lengths(ob):
    me = ob.data
    return [(e.vertices[0], e.vertices[1], (me.vertices[e.vertices[0]].co - me.vertices[e.vertices[1]].co).length) for e in me.edges]


def fix_spikes(ob, rest, ratio=1.5, iters=10):
    """模擬後如果有頂點被彈飛（邊長暴增），用鄰點平均拉回來。"""
    me = ob.data
    nb = {i: [] for i in range(len(me.vertices))}
    for a, b, l in rest:
        nb[a].append(b); nb[b].append(a)
    total = 0
    for _ in range(iters):
        bad = set()
        for a, b, l in rest:
            if (me.vertices[a].co - me.vertices[b].co).length > l * ratio + 0.004:
                bad.add(a); bad.add(b)
        if not bad:
            break
        total += len(bad)
        for i in bad:
            ns = [me.vertices[j].co for j in nb[i] if j not in bad] or [me.vertices[j].co for j in nb[i]]
            me.vertices[i].co = sum(ns, Vector()) / len(ns)
    me.update()
    print("修正彈飛頂點", ob.name, total)


def smart_uv(ob, margin=0.01):
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=margin)
    bpy.ops.object.mode_set(mode="OBJECT")
    ob.select_set(False)


def solidify(ob, thick, mat_off=1, rim_off=2, apply=True):
    m = ob.modifiers.new("Solidify", "SOLIDIFY")
    m.thickness = thick; m.offset = -1.0
    m.use_even_offset = True
    m.material_offset = mat_off; m.material_offset_rim = rim_off
    m.use_rim = True
    if apply:
        bpy.context.view_layer.objects.active = ob; ob.select_set(True)
        bpy.ops.object.modifier_apply(modifier=m.name); ob.select_set(False)


def set_mat_slots(ob, names):
    ob.data.materials.clear()
    for n in names:
        m = bpy.data.materials.get(n) or bpy.data.materials.new(n)
        ob.data.materials.append(m)


def ellipse_ring(bm, c, rx, ry, z, n, tilt=Matrix.Identity(3), phase=0.0):
    vs = []
    for i in range(n):
        a = 2 * math.pi * i / n + phase
        p = Vector((rx * math.sin(a), ry * math.cos(a), 0))
        vs.append(bm.verts.new(Vector((c[0], c[1], z)) + tilt @ p))
    return vs


def tube(name, path_pts, radii, n=16, cap=False):
    """沿路徑做管子（皮帶、劍鞘、鏈子用）。radii: 每點 (rx, ry)。"""
    bm = bmesh.new()
    rings = []
    for i, p in enumerate(path_pts):
        t = (path_pts[min(i + 1, len(path_pts) - 1)] - path_pts[max(i - 1, 0)]).normalized()
        up = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((0, 1, 0))
        x = t.cross(up).normalized(); y = t.cross(x).normalized()
        rx, ry = radii[i]
        ring = [bm.verts.new(p + x * (rx * math.cos(2 * math.pi * k / n)) + y * (ry * math.sin(2 * math.pi * k / n))) for k in range(n)]
        rings.append(ring)
    uv_v = []
    for i in range(len(rings) - 1):
        for k in range(n):
            bm.faces.new((rings[i][k], rings[i][(k + 1) % n], rings[i + 1][(k + 1) % n], rings[i + 1][k]))
    if cap:
        bm.faces.new(list(reversed(rings[0]))); bm.faces.new(rings[-1])
    return new_obj(name, bm)


# ============ 1) 內襯（米白，立領）============
def shirt_pred(c, ds):
    return majority(ds, {"spine_01", "spine_02", "spine_03", "clavicle_l", "clavicle_r", "neck_01", "pelvis", "upperarm_l", "upperarm_r"}) and 0.93 < c.z < 1.465
shirt = shell_from_proxy(NAME + "_shirt", shirt_pred, 0.006)
# 立領：頸部一圈，前面留小開口
bm = bmesh.new()
cx, cy, rx, ry = NECK
rows = []
for j, z in enumerate((1.425, 1.455, 1.49, 1.515)):
    grow = 0.014 - j * 0.0015
    ring = []
    for i in range(29):
        a = math.radians(10 + 340 * i / 28)          # 前方（a=0）留 20° 開口
        ring.append(bm.verts.new(Vector((cx + (rx + grow) * math.sin(a), cy + (ry + grow) * math.cos(a), z))))
    rows.append(ring)
for j in range(len(rows) - 1):
    for i in range(28):
        bm.faces.new((rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i]))
collar = new_obj(NAME + "_collar", bm)
solidify(collar, 0.004, 0, 0, apply=True)

# ============ 2) 外袍上半（貼身殼）＋袖子 ============
def lower_arm_frac(c, side):
    h = bone_head("lowerarm_" + side); t = bone_tail("lowerarm_" + side)
    d = (t - h); return (c - h).dot(d) / d.length_squared

def robe_pred(c, ds):
    ok = majority(ds, TORSO | {"upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "hand_l", "hand_r"})
    if ok and any(d in ("hand_l", "hand_r") for d in ds) and not any(d in ("lowerarm_l", "lowerarm_r") for d in ds):
        return False                                  # 純手掌的面不要
    if not ok or c.z < 0.90 or c.z > 1.455:
        return False
    for side in ("l", "r"):
        if any(d in ("lowerarm_" + side, "hand_" + side) for d in ds) and lower_arm_frac(c, side) > 0.80:
            return False
    # 胸前 V 形開口，露出內襯
    if c.y > WAIST[1] and abs(c.x) < 0.028 + 0.055 * max(0.0, (c.z - 1.0) / 0.45) and c.z > 0.99:
        return False
    return True
robe = shell_from_proxy(NAME + "_robe", robe_pred, 0.016)

# 前臂袖管：代理網格的前臂太粗略，自己沿前臂骨做一段管子併進外袍
BODY = bpy.data.objects[NAME + "_body"]
def sleeve_tube(side, n=14):
    h = bone_head("lowerarm_" + side); t = bone_tail("lowerarm_" + side); d = t - h
    ax = d.normalized()
    up = Vector((0, 0, 1)); x = ax.cross(up).normalized(); y = ax.cross(x).normalized()
    pts = [v.co for v in BODY.data.vertices]
    bm = bmesh.new(); rings = []
    fs = [-0.06 + 0.92 * k / 8 for k in range(9)]
    for f in fs:
        c = h + d * f
        rs = [((p - h) - d * ((p - h).dot(d) / d.length_squared)).length for p in pts
              if abs((p - h).dot(d) / d.length_squared - f) < 0.05 and ((p - h) - d * ((p - h).dot(d) / d.length_squared)).length < 0.075]
        r = (sorted(rs)[int(len(rs) * 0.8)] if rs else 0.04) + 0.02 + 0.006 * f
        rings.append([bm.verts.new(c + (x * math.cos(2 * math.pi * k / n) + y * math.sin(2 * math.pi * k / n)) * r) for k in range(n)])
    for j in range(len(rings) - 1):
        for k in range(n):
            bm.faces.new((rings[j][k], rings[j][(k + 1) % n], rings[j + 1][(k + 1) % n], rings[j + 1][k]))
    ob = new_obj(NAME + "_sleeve_" + side, bm)
    at = ob.data.attributes.new("notrim", "BOOLEAN", "POINT")
    for i in range(n):
        at.data[i].value = True               # 手肘那一圈藏在上袖裡，不畫金邊
    return ob
for side in ("l", "r"):
    tb = sleeve_tube(side)
    bpy.ops.object.select_all(action="DESELECT")
    tb.select_set(True); robe.select_set(True); bpy.context.view_layer.objects.active = robe
    bpy.ops.object.join()
robe.select_set(False)

# 袖子布料模擬：軀幹釘住，前臂自由下垂
def robe_pin(co):
    # 軀幹、上臂釘住；前臂部分放鬆（權重 0.6→0.35），讓袖子自然下垂出皺褶但不會滑掉
    for side in ("l", "r"):
        f = lower_arm_frac(co, side)
        h = bone_head("lowerarm_" + side); t = bone_tail("lowerarm_" + side)
        if -0.15 < f < 1.2 and (co - h.lerp(t, max(0.0, min(1.0, f)))).length < 0.12:
            return 0.6 - 0.25 * max(0.0, min(1.0, f))
    return 1.0
add_pin_group(robe, robe_pin)

# ============ 3) 外袍下擺（參數化 A 字裙，前開、後開衩）============
def build_skirt():
    bm = bmesh.new()
    wcx, wcy, wrx, wry = WAIST
    hcx, hcy, hrx, hry = HIP
    ROWS, COLS = 22, 20
    z_top = 1.005

    def hem_z(phi):            # phi: 0=前，π/2=右，π=後
        f = (math.cos(phi) + 1) / 2                 # 前 1 → 後 0
        base = 0.30 + 0.11 * f
        tips = 0
        for tc, w in ((math.radians(42), 0.07), (math.radians(318), 0.07), (math.radians(150), 0.06), (math.radians(210), 0.06), (math.radians(95), 0.03), (math.radians(265), 0.03)):
            dd = abs((phi - tc + math.pi) % (2 * math.pi) - math.pi)
            tips = max(tips, w * max(0.0, 1 - dd / math.radians(22)))
        return base - tips

    def radius(v, hem):         # v: 0 頂 → 1 下擺
        z = z_top + (hem - z_top) * v
        if z > 0.88:
            t = (z_top - z) / (z_top - 0.88)
            return wrx + 0.020 + (hrx - wrx + 0.012) * t, wry + 0.022 + (hry - wry + 0.012) * t, z
        t = (0.88 - z) / 0.5
        return hrx + 0.032 + 0.11 * t, hry + 0.034 + 0.08 * t, z

    grid = {}
    for half in (0, 1):
        for j in range(ROWS + 1):
            v = j / ROWS
            gap = math.radians(8 + 22 * v ** 1.3)           # 前開口越往下越開
            z_probe = z_top + (0.33 - z_top) * v
            slit = math.radians(6) * max(0.0, (0.70 - z_probe) / 0.37) if z_probe < 0.70 else 0.0
            for i in range(COLS + 1):
                u = i / COLS
                if half == 0:
                    phi = gap + (math.pi - slit - gap) * u
                else:
                    phi = 2 * math.pi - gap - (math.pi - slit - gap) * u
                if slit == 0 and i == COLS and half == 1:
                    grid[(1, j, i)] = grid[(0, j, i)]      # 後開衩上方縫合
                    continue
                rx, ry, z = radius(v, hem_z(phi))
                cxx = wcx + (hcx - wcx) * min(1, v * 2); cyy = wcy + (hcy - wcy) * min(1, v * 2) - 0.004
                grid[(half, j, i)] = bm.verts.new(Vector((cxx + rx * math.sin(phi), cyy + ry * math.cos(phi), z)))
    for half in (0, 1):
        for j in range(ROWS):
            for i in range(COLS):
                q = (grid[(half, j, i)], grid[(half, j, i + 1)], grid[(half, j + 1, i + 1)], grid[(half, j + 1, i)])
                if half == 1:
                    q = tuple(reversed(q))
                try:
                    bm.faces.new(q)
                except ValueError:
                    continue
    ob = new_obj(NAME + "_skirt", bm)
    return ob, ROWS
skirt, SROWS = build_skirt()
add_pin_group(skirt, lambda co: 1.0 if co.z > 0.955 else (0.6 if co.z > 0.92 else 0.0))

# ============ 4) 披風（單肩加長，前方開口，扣環在右胸）============
def build_cape():
    bm = bmesh.new()
    cx, cy, rx, ry = NECK
    RINGS, SEG = 12, 44
    def length(phi):  # 0=前，π/2=右，π=後，3π/2=左
        d = math.degrees(phi) % 360
        pts = [(0, 0.17), (40, 0.22), (90, 0.25), (150, 0.86), (180, 0.66), (210, 0.90), (265, 0.52), (300, 0.58), (330, 0.38), (360, 0.17)]
        for (a0, l0), (a1, l1) in zip(pts, pts[1:]):
            if a0 <= d <= a1:
                t = (d - a0) / (a1 - a0); return l0 + (l1 - l0) * (0.5 - 0.5 * math.cos(math.pi * t))
        return 0.2
    grid = {}
    for j in range(RINGS + 1):
        t = j / RINGS
        for i in range(SEG + 1):
            phi = math.radians(16 + 328 * i / SEG)        # 前方 32° 開口
            L = length(phi) * t
            r0x, r0y = rx + 0.022, ry + 0.022
            # 先水平蓋過肩膀，再直直往下垂（背後一開始就幾乎垂直，避免被手臂撐開）
            side = abs(math.sin(phi))
            hmax = 0.08 + 0.08 * side ** 2
            horiz = min(L, hmax); drop = max(0.0, L - hmax) + horiz * 0.25
            p = Vector((cx + (r0x + horiz) * math.sin(phi), cy + (r0y + horiz * 0.85) * math.cos(phi), 1.505 - drop))
            grid[(j, i)] = bm.verts.new(p)
    for j in range(RINGS):
        for i in range(SEG):
            bm.faces.new((grid[(j, i)], grid[(j, i + 1)], grid[(j + 1, i + 1)], grid[(j + 1, i)]))
    uvl = bm.loops.layers.uv.new("UVMap")
    idx = {v: k for k, v in grid.items()}
    for f in bm.faces:
        for lp in f.loops:
            j, i = idx[lp.vert]; lp[uvl].uv = (i / SEG, 1 - j / RINGS)
    # 起始形狀推到身體外 3.5 cm，避免一開始就穿進身體而爆開
    pb = bmesh.new(); pb.from_mesh(proxy.data); tree = BVHTree.FromBMesh(pb); pb.free()
    for v in bm.verts:
        for _ in range(3):
            loc, nor, idx, dist = tree.find_nearest(v.co)
            if loc is None: break
            d = (v.co - loc).dot(nor)
            if d < 0.035:
                v.co = v.co + nor * (0.035 - d)
    return new_obj(NAME + "_cape", bm)
cape = build_cape()
add_pin_group(cape, lambda co: 1.0 if (co - Vector((NECK[0], NECK[1], 1.505))).length < NECK[2] + 0.045 else 0.0)

# ============ 5) 褲子 ============
def pants_pred(c, ds):
    return all(d in {"pelvis", "spine_01", "thigh_l", "thigh_r", "calf_l", "calf_r"} for d in ds) and 0.36 < c.z < 0.99
pants = shell_from_proxy(NAME + "_pants", pants_pred, 0.007)

# ============ 6) 皮靴（及膝）============
def boots_pred(c, ds):
    return majority(ds, {"calf_l", "calf_r", "foot_l", "foot_r", "ball_l", "ball_r"}) and c.z < 0.475
boots = shell_from_proxy(NAME + "_boots", boots_pred, 0.011)
for v in boots.data.vertices:
    if v.co.z < 0.004:
        v.co.z = 0.0
# 靴口補一圈翻邊（往外擴）
bmb = bmesh.new(); bmb.from_mesh(boots.data)
top = [e for e in bmb.edges if e.is_boundary and min(v.co.z for v in e.verts) > 0.40]
ext = bmesh.ops.extrude_edge_only(bmb, edges=top)
newv = [g for g in ext["geom"] if isinstance(g, bmesh.types.BMVert)]
for v in newv:
    side = -1 if v.co.x < 0 else 1
    c = Vector((0.155 * side, 0.02, v.co.z))
    d = (v.co - c); d.z = 0
    v.co += d.normalized() * 0.008; v.co.z -= 0.035
bmb.to_mesh(boots.data); bmb.free()

# ============ 7) 碰撞與模擬 ============
make_collider(proxy, 0.010)
run_cloth(robe, frames=20, mass=0.2, tension=20, bend=1.0)
make_collider(robe, 0.006)
make_collider(pants, 0.006)
run_cloth(skirt, frames=SIM_FRAMES, mass=0.3, tension=15, bend=0.5)
make_collider(skirt, 0.004)
run_cloth(cape, frames=60, mass=0.25, tension=15, bend=0.5, quality=10)
for o in (proxy, robe, pants, skirt):
    for m in list(o.modifiers):
        if m.type == "COLLISION":
            o.modifiers.remove(m)

# 輕微平滑，去除模擬雜訊
for o in (skirt, cape, robe):
    m = o.modifiers.new("Smooth", "SMOOTH"); m.factor = 0.3; m.iterations = 2
    bpy.context.view_layer.objects.active = o; o.select_set(True)
    bpy.ops.object.modifier_apply(modifier=m.name); o.select_set(False)

# ============ 8) UV、材質槽、厚度 ============
for o, lv in ((pants, 1), (boots, 1)):
    m = o.modifiers.new("Sub", "SUBSURF"); m.levels = lv
    bpy.context.view_layer.objects.active = o; o.select_set(True)
    bpy.ops.object.modifier_apply(modifier=m.name); o.select_set(False)
for o in (robe, skirt, shirt, pants, boots):
    smart_uv(o)
# 裙子與外袍上身合成一件外袍
for o, mats in ((robe, ["M_robe", "M_lining", "M_trim_gold"]), (skirt, ["M_robe", "M_lining", "M_trim_gold"]),
                (cape, ["M_cape", "M_lining", "M_trim_gold"]), (shirt, ["M_shirt"]), (collar, ["M_shirt"]),
                (pants, ["M_pants"]), (boots, ["M_leather_boot", "M_leather_boot", "M_leather_boot"])):
    set_mat_slots(o, mats)

solidify(robe, 0.004)
solidify(skirt, 0.005)
solidify(cape, 0.004)

# 外袍＝上身＋下擺（一個物件）
bpy.ops.object.select_all(action="DESELECT")
skirt.select_set(True); robe.select_set(True); bpy.context.view_layer.objects.active = robe
bpy.ops.object.join()
# 內襯＝身體殼＋立領
bpy.ops.object.select_all(action="DESELECT")
collar.select_set(True); shirt.select_set(True); bpy.context.view_layer.objects.active = shirt
bpy.ops.object.join()

for o in (robe, cape, shirt, pants, boots):
    for g in list(o.vertex_groups):
        o.vertex_groups.remove(g)
    o.data.shade_smooth() if hasattr(o.data, "shade_smooth") else None
    print("衣服", o.name, "三角形", tri_count(o))
save(OUT)
print("DONE", OUT)
