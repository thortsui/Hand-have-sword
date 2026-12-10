# 共用衣服／配件工具（03 之後的角色用；主角 01 的 hero01_*.py 是同一套做法的專用版）
# 座標：Blender，角色面向 +Y（匯出後是 three.js 的 -Z），+X＝角色右邊，原點腳底，單位公尺。
# 用法：在 build_clothes.py / build_props.py 裡 init(cfg)，再由 cfg_NN.py 的 clothes(G)／props(G) 呼叫這裡的函式。
import bpy, bmesh, math
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

S = {}          # 目前角色的狀態：rig、body、proxy、骨頭、量測
TORSO = {"pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "clavicle_l", "clavicle_r"}
LEGS = {"thigh_l", "thigh_r", "calf_l", "calf_r"}
FEET = {"foot_l", "foot_r", "ball_l", "ball_r"}
ARMS = {"upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r"}
HANDS_ = {"hand_l", "hand_r"}


def init(cfg):
    n = cfg["name"]
    S["cfg"] = cfg; S["name"] = n
    S["rig"] = rig = bpy.data.objects[n + "_rig"]
    S["body"] = bpy.data.objects[n + "_body"]
    S["proxy"] = proxy = bpy.data.objects.get(n + "_proxy")
    S["bones"] = {b.name for b in rig.data.bones}
    S["scene"] = bpy.context.scene
    S["pdom"] = dominant(proxy) if proxy else None
    L = {}
    for b in rig.data.bones:
        L[b.name] = b.head_local.copy()
        L[b.name + ".t"] = b.tail_local.copy()
    S["L"] = L
    return S


def H(n): return S["rig"].data.bones[n].head_local.copy()
def T(n): return S["rig"].data.bones[n].tail_local.copy()
def Z(n): return S["rig"].data.bones[n].head_local.z


def dominant(obj):
    bones = {b.name for b in S["rig"].data.bones}
    names = {g.index: g.name for g in obj.vertex_groups}
    out = []
    for v in obj.data.vertices:
        best, bw = None, 0.0
        for g in v.groups:
            nm = names.get(g.group)
            if nm in bones and g.weight > bw:
                best, bw = nm, g.weight
        out.append(best)
    return out


def section(z, bones, tol=0.02, src="proxy"):
    """取 z 高度附近、屬於 bones 的代理網格頂點 → (cx, cy, rx, ry)。"""
    ob = S["proxy"]; dom = S["pdom"]
    for t in (tol, tol * 2, tol * 4):
        vs = [v.co for v, d in zip(ob.data.vertices, dom) if d in bones and abs(v.co.z - z) < t]
        if len(vs) >= 4:
            break
    xs = [v.x for v in vs]; ys = [v.y for v in vs]
    return ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2)


def frac(c, bone):
    h = H(bone); t = T(bone); d = t - h
    return (c - h).dot(d) / d.length_squared


def dist_bone(c, bone):
    h = H(bone); t = T(bone); d = t - h
    f = max(0.0, min(1.0, (c - h).dot(d) / d.length_squared))
    return (c - (h + d * f)).length


# ---------------- 網格工具 ----------------
def new_obj(name, bm):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me)
    S["scene"].collection.objects.link(ob)
    return ob


def majority(ds, allowed):
    return sum(1 for d in ds if d in allowed) >= max(2, len(ds) - 1)


def shell(name, pred, offset, src=None):
    """從代理網格挑出一塊沿法線外推（貼身衣服）。pred(面中心, [各頂點主骨頭]) → bool。"""
    proxy = src or S["proxy"]
    dom = S["pdom"] if src is None else dominant(src)
    bm = bmesh.new(); bm.from_mesh(proxy.data)
    bm.verts.ensure_lookup_table(); bm.normal_update()
    normals = {tuple(round(x, 6) for x in v.co): v.normal.copy() for v in bm.verts}
    kill = [f for f in bm.faces if not pred(f.calc_center_median(), [dom[v.index] for v in f.verts])]
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    for v in bm.verts:
        n = normals.get(tuple(round(x, 6) for x in v.co))
        if n is not None:
            v.co += n * (offset(v.co) if callable(offset) else offset)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    return new_obj(name, bm)


def body_radius(bone, f, pct=0.8, src=None):
    """沿骨頭 f 位置量身體（完整 MPFB 身體）的半徑。"""
    body = src or S["body"]
    h = H(bone); t = T(bone); d = t - h
    rs = []
    for v in body.data.vertices:
        p = v.co
        ff = (p - h).dot(d) / d.length_squared
        if abs(ff - f) < 0.06:
            r = ((p - h) - d * ff).length
            if r < 0.12:
                rs.append(r)
    return sorted(rs)[int(len(rs) * pct)] if rs else 0.04


def tube(name, bone, f0, f1, radius, n=14, rings=9, ovality=1.0, bone_end=None, flat_y=1.0):
    """沿骨頭做一段管子（袖子、褲管、襪子、護臂）。radius(f, r_body) → 半徑。UV：u 繞一圈、v 沿骨頭。
    bone_end：管子終點改用另一根骨頭（例如上臂到前臂連成一條）。"""
    h = H(bone); t = T(bone) if bone_end is None else T(bone_end); d = t - h
    ax = d.normalized()
    up = Vector((0, 0, 1)) if abs(ax.z) < 0.9 else Vector((0, 1, 0))
    x = ax.cross(up).normalized(); y = ax.cross(x).normalized()
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap"); rows = []
    for j in range(rings):
        f = f0 + (f1 - f0) * j / (rings - 1)
        c = h + d * f
        rb = body_radius(bone if bone_end is None else (bone if f < 0.5 else bone_end), f if bone_end is None else (f * 2 if f < 0.5 else f * 2 - 1))
        r = radius(f, rb)
        rows.append([bm.verts.new(c + (x * math.cos(2 * math.pi * k / n) * ovality + y * math.sin(2 * math.pi * k / n) * flat_y) * r) for k in range(n)])
    for j in range(rings - 1):
        for k in range(n):
            fq = bm.faces.new((rows[j][k], rows[j][(k + 1) % n], rows[j + 1][(k + 1) % n], rows[j + 1][k]))
            for lp, (uu, vv) in zip(fq.loops, ((k / n, j / (rings - 1)), ((k + 1) / n, j / (rings - 1)), ((k + 1) / n, (j + 1) / (rings - 1)), (k / n, (j + 1) / (rings - 1)))):
                lp[uvl].uv = (uu, vv)
    return new_obj(name, bm)


def skirt(name, z_top, hem, rows=20, cols=40, add_top=0.018, flare=0.12, flare_y=None, arc=None, gap_deg=0.0,
          center_shift=(0.0, 0.0), push_out=0.03, ruffle=0.0):
    """參數化裙子／圍裙／衣襬。hem(phi)→下擺高度（phi：0=前、π/2=右、π=後）。
    arc=(a0, a1)：只做一段弧（圍裙）；gap_deg：前方開口。UV：u 沿圓周、v 由上 1 → 下擺 0。"""
    wc = section(z_top, TORSO, 0.02)
    hz = Z("thigh_l") - 0.02
    hc = section(hz, TORSO | {"thigh_l", "thigh_r"}, 0.02)
    fy = flare * 0.75 if flare_y is None else flare_y
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    if arc is None:
        g = math.radians(gap_deg)
        a0, a1 = g, 2 * math.pi - g
        closed = gap_deg == 0
    else:
        a0, a1 = arc; closed = False
    ncol = cols if closed else cols + 1
    grid = []
    for j in range(rows + 1):
        v = j / rows
        row = []
        for i in range(ncol):
            phi = a0 + (a1 - a0) * i / cols
            hz_ = hem(phi % (2 * math.pi))
            z = z_top + (hz_ - z_top) * v
            if z > hz:
                k = (z_top - z) / max(1e-4, z_top - hz)
                cx = wc[0] + (hc[0] - wc[0]) * k; cy = wc[1] + (hc[1] - wc[1]) * k
                rx = wc[2] + (hc[2] - wc[2]) * k + add_top
                ry = wc[3] + (hc[3] - wc[3]) * k + add_top
            else:
                k = (hz - z) / 0.5
                cx, cy = hc[0], hc[1]
                rx = hc[2] + add_top + flare * k
                ry = hc[3] + add_top + fy * k
            r_ = 1 + ruffle * math.sin(phi * 18) * v
            p = Vector((cx + center_shift[0] + rx * r_ * math.sin(phi), cy + center_shift[1] + ry * r_ * math.cos(phi), z))
            row.append(bm.verts.new(p))
        grid.append(row)
    for j in range(rows):
        for i in range(cols):
            i2 = (i + 1) % ncol if closed else i + 1
            fq = bm.faces.new((grid[j][i], grid[j][i2], grid[j + 1][i2], grid[j + 1][i]))
            for lp, (uu, vv) in zip(fq.loops, ((i / cols, 1 - j / rows), ((i + 1) / cols, 1 - j / rows), ((i + 1) / cols, 1 - (j + 1) / rows), (i / cols, 1 - (j + 1) / rows))):
                lp[uvl].uv = (uu, vv)
    push_from_proxy(bm, push_out)
    ob = new_obj(name, bm)
    ob["rows"] = rows; ob["ncol"] = ncol
    return ob


def push_from_proxy(bm, dist):
    """起始形狀推到身體外 dist，避免模擬一開始就穿進身體。"""
    if dist <= 0:
        return
    pb = bmesh.new(); pb.from_mesh(S["proxy"].data); tree = BVHTree.FromBMesh(pb); pb.free()
    for v in bm.verts:
        for _ in range(3):
            loc, nor, idx, d = tree.find_nearest(v.co)
            if loc is None: break
            dd = (v.co - loc).dot(nor)
            if dd < dist:
                v.co = v.co + nor * (dist - dd)


def cape(name, length, open_deg=32.0, z_top=None, rings=12, seg=44, collar=0.022, hmax=(0.08, 0.08), push=0.035, center=None):
    """披風／披肩：從脖子一圈往外蓋過肩膀再往下垂。length(phi) → 長度（公尺）。UV：u 沿圓周、v 由上 1 → 下 0。"""
    nz = Z("neck_01") + 0.01
    cx, cy, rx, ry = section(nz, {"neck_01", "spine_03"}, 0.012) if center is None else center
    zt = (nz + 0.035) if z_top is None else z_top
    bm = bmesh.new(); grid = {}
    a0 = math.radians(open_deg / 2)
    for j in range(rings + 1):
        t = j / rings
        for i in range(seg + 1):
            phi = a0 + (2 * math.pi - 2 * a0) * i / seg
            L = length(phi % (2 * math.pi)) * t
            side = abs(math.sin(phi))
            hm = hmax[0] + hmax[1] * side ** 2
            horiz = min(L, hm); drop = max(0.0, L - hm) + horiz * 0.25
            p = Vector((cx + (rx + collar + horiz) * math.sin(phi), cy + (ry + collar + horiz * 0.85) * math.cos(phi), zt - drop))
            grid[(j, i)] = bm.verts.new(p)
    for j in range(rings):
        for i in range(seg):
            bm.faces.new((grid[(j, i)], grid[(j, i + 1)], grid[(j + 1, i + 1)], grid[(j + 1, i)]))
    uvl = bm.loops.layers.uv.new("UVMap")
    idx = {v: k for k, v in grid.items()}
    for f in bm.faces:
        for lp in f.loops:
            j, i = idx[lp.vert]; lp[uvl].uv = (i / seg, 1 - j / rings)
    push_from_proxy(bm, push)
    ob = new_obj(name, bm)
    ob["rows"] = rings; ob["ncol"] = seg + 1
    ob["neck"] = (cx, cy, zt)
    return ob


def pin(ob, fn, name="pin"):
    g = ob.vertex_groups.new(name=name)
    for v in ob.data.vertices:
        w = fn(v.co)
        if w > 0:
            g.add([v.index], min(1.0, w), "REPLACE")
    return g


def pin_rows(ob, nrows, soft_rows=1, name="pin"):
    """參數化網格（skirt／cape）：最上面 nrows 排釘住，再往下 soft_rows 排半釘。"""
    ncol = ob["ncol"]
    g = ob.vertex_groups.new(name=name)
    for v in ob.data.vertices:
        r = v.index // ncol
        if r < nrows:
            g.add([v.index], 1.0, "REPLACE")
        elif r < nrows + soft_rows:
            g.add([v.index], 0.5, "REPLACE")
    return g


def collider(ob, outer=0.008):
    ob.modifiers.new("Collision", "COLLISION")
    ob.collision.thickness_outer = outer
    ob.collision.thickness_inner = 0.02
    ob.collision.cloth_friction = 8.0


def uncollide(objs):
    for o in objs:
        for m in list(o.modifiers):
            if m.type == "COLLISION":
                o.modifiers.remove(m)


def rest_lengths(ob):
    me = ob.data
    return [(e.vertices[0], e.vertices[1], (me.vertices[e.vertices[0]].co - me.vertices[e.vertices[1]].co).length) for e in me.edges]


def fix_spikes(ob, rest, ratio=1.5, iters=10):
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


def cloth(ob, frames=40, mass=0.25, tension=12, bend=0.4, shrink=0.0, quality=6, pin_name="pin", kill_stretch=0.0):
    """跑布料模擬，最後一格套用成網格形狀（主角同一套參數意義）。"""
    sc = S["scene"]
    sc.frame_start, sc.frame_end = 1, max(sc.frame_end, frames + 2)
    m = ob.modifiers.new("Cloth", "CLOTH")
    s = m.settings
    s.quality = quality; s.mass = mass
    s.tension_stiffness = s.compression_stiffness = tension
    s.shear_stiffness = tension * 0.6
    s.bending_stiffness = bend
    s.air_damping = 2.0
    s.vertex_group_mass = pin_name
    s.shrink_min = shrink
    cs = m.collision_settings
    cs.distance_min = 0.006; cs.collision_quality = 4; cs.use_self_collision = False
    m.point_cache.frame_start = 1; m.point_cache.frame_end = frames + 1
    rest = rest_lengths(ob)
    for f in range(1, frames + 1):
        sc.frame_set(f)
    bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    bpy.ops.object.modifier_apply(modifier=m.name)
    ob.select_set(False)
    sc.frame_set(1)
    fix_spikes(ob, rest)
    if kill_stretch:
        # 還是被拉得太長的面（穿過身體的碎片）直接刪掉；頂點保留，參數化網格的索引才不會亂
        import bmesh as _bm
        rl = {frozenset((a, b)): l for a, b, l in rest}
        bm = _bm.new(); bm.from_mesh(ob.data)
        bad = [f for f in bm.faces if any((e.verts[0].co - e.verts[1].co).length > kill_stretch * rl.get(frozenset((e.verts[0].index, e.verts[1].index)), 1e9) + 0.01 for e in f.edges)]
        _bm.ops.delete(bm, geom=bad, context="FACES_ONLY"); bm.to_mesh(ob.data); bm.free()
        print("刪掉拉長的面", ob.name, len(bad))
    print("布料模擬完成", ob.name, "格數", frames)


def smooth(ob, factor=0.3, it=2):
    m = ob.modifiers.new("Smooth", "SMOOTH"); m.factor = factor; m.iterations = it
    apply_mod(ob, m)


def apply_mod(ob, m):
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    bpy.ops.object.modifier_apply(modifier=m.name); ob.select_set(False)


def subsurf(ob, lv=1):
    m = ob.modifiers.new("Sub", "SUBSURF"); m.levels = lv
    apply_mod(ob, m)


def smart_uv(ob, margin=0.01):
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=margin)
    bpy.ops.object.mode_set(mode="OBJECT")
    ob.select_set(False)


def solidify(ob, thick, mat_off=1, rim_off=2, rim=True, clean=False):
    if clean:
        # 布料模擬後可能有退化（面積≈0）的面，solidify 的 even offset 會把它們推成很長的尖刺 → 先清掉
        bm = bmesh.new(); bm.from_mesh(ob.data)
        bmesh.ops.dissolve_degenerate(bm, dist=0.0015, edges=bm.edges[:])
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(ob.data); bm.free()
    m = ob.modifiers.new("Solidify", "SOLIDIFY")
    m.thickness = thick; m.offset = -1.0
    m.use_even_offset = not clean          # 模擬過的皺布：不用 even offset（尖角會被推很遠）
    m.use_quality_normals = True
    m.material_offset = mat_off; m.material_offset_rim = rim_off
    m.use_rim = rim
    apply_mod(ob, m)


def mats(ob, names):
    ob.data.materials.clear()
    for n in names:
        ob.data.materials.append(bpy.data.materials.get(n) or bpy.data.materials.new(n))


def join(target, others):
    bpy.ops.object.select_all(action="DESELECT")
    for o in others:
        o.select_set(True)
    target.select_set(True); bpy.context.view_layer.objects.active = target
    bpy.ops.object.join()
    target.select_set(False)
    return target


def flatten_feet(ob, z=0.0, below=0.004):
    for v in ob.data.vertices:
        if v.co.z < below:
            v.co.z = z


def fringe(ob, length=0.06, mat_index=0, name=None):
    """沿網格最下面一排（rows/ncol 屬性）往外延伸做流蘇條（之後用 alpha 貼圖）。要在 solidify 之前呼叫。"""
    rows = ob["rows"]; ncol = ob["ncol"]
    vs = ob.data.vertices
    last = [vs[rows * ncol + i].co.copy() for i in range(ncol)]
    prev = [vs[(rows - 1) * ncol + i].co.copy() for i in range(ncol)]
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    top = []; bot = []
    for i in range(ncol):
        d = (last[i] - prev[i]).normalized()
        d = (d + Vector((0, 0, -0.6))).normalized()
        top.append(bm.verts.new(last[i] - d * 0.004)); bot.append(bm.verts.new(last[i] + d * length))
    for i in range(ncol - 1):
        fq = bm.faces.new((top[i], top[i + 1], bot[i + 1], bot[i]))
        for lp, uv in zip(fq.loops, ((i * 0.25, 1), ((i + 1) * 0.25, 1), ((i + 1) * 0.25, 0), (i * 0.25, 0))):
            lp[uvl].uv = uv
    return new_obj(name or (ob.name + "_fringe"), bm)


# ---------------- 配件（剛體）小工具 ----------------
def link(name, bm, mat_names):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); S["scene"].collection.objects.link(ob)
    for m in mat_names:
        ob.data.materials.append(bpy.data.materials.get(m) or bpy.data.materials.new(m))
    for p in ob.data.polygons:
        p.use_smooth = True
    if not ob.data.uv_layers:
        ob.data.uv_layers.new(name="UVMap")
    return ob


def put(bm, geom_bm, mat_index=0, matrix=Matrix.Identity(4)):
    tmp = bpy.data.meshes.new("tmp"); geom_bm.to_mesh(tmp); geom_bm.free()
    tmp.transform(matrix)
    for p in tmp.polygons:
        p.material_index = mat_index
    bm.from_mesh(tmp); bpy.data.meshes.remove(tmp)


def box(sx, sy, sz):
    b = bmesh.new(); bmesh.ops.create_cube(b, size=1.0)
    bmesh.ops.scale(b, vec=(sx, sy, sz), verts=b.verts); return b


def torus(R, r, seg=12, ring=6):
    b = bmesh.new(); vs = []
    for i in range(seg):
        a = 2 * math.pi * i / seg; row = []
        for j in range(ring):
            t = 2 * math.pi * j / ring
            row.append(b.verts.new(((R + r * math.cos(t)) * math.cos(a), (R + r * math.cos(t)) * math.sin(a), r * math.sin(t))))
        vs.append(row)
    for i in range(seg):
        for j in range(ring):
            b.faces.new((vs[i][j], vs[(i + 1) % seg][j], vs[(i + 1) % seg][(j + 1) % ring], vs[i][(j + 1) % ring]))
    return b


def cyl(r, h, seg=12, r2=None, caps=True):
    b = bmesh.new()
    bmesh.ops.create_cone(b, cap_ends=caps, segments=seg, radius1=r, radius2=r if r2 is None else r2, depth=h)
    return b


def sphere(r, seg=12, rings=8):
    b = bmesh.new(); bmesh.ops.create_uvsphere(b, u_segments=seg, v_segments=rings, radius=r)
    return b


def lathe(profile, seg=16, cap_top=False, cap_bottom=True):
    """旋轉體：profile = [(r, z), ...]（由下到上）。"""
    b = bmesh.new(); uvl = b.loops.layers.uv.new("UVMap"); rows = []
    for r, z in profile:
        rows.append([b.verts.new((r * math.cos(2 * math.pi * k / seg), r * math.sin(2 * math.pi * k / seg), z)) for k in range(seg)])
    for j in range(len(rows) - 1):
        for k in range(seg):
            fq = b.faces.new((rows[j][k], rows[j][(k + 1) % seg], rows[j + 1][(k + 1) % seg], rows[j + 1][k]))
            for lp, uv in zip(fq.loops, ((k / seg, j / (len(rows) - 1)), ((k + 1) / seg, j / (len(rows) - 1)), ((k + 1) / seg, (j + 1) / (len(rows) - 1)), (k / seg, (j + 1) / (len(rows) - 1)))):
                lp[uvl].uv = uv
    if cap_bottom:
        b.faces.new(list(reversed(rows[0])))
    if cap_top:
        b.faces.new(rows[-1])
    return b


def strap(pts, width, thick=0.004, normal_hint=None):
    """沿點列做一條扁帶（皮帶、背帶）：寬 width、厚 thick。normal_hint(p) → 帶面朝外的法線。"""
    b = bmesh.new(); uvl = b.loops.layers.uv.new("UVMap"); rows = []
    acc = 0.0
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        n = normal_hint(p) if normal_hint else Vector((0, 1, 0))
        side = t.cross(n).normalized(); n = side.cross(t).normalized()
        rows.append([b.verts.new(p + side * width / 2), b.verts.new(p - side * width / 2),
                     b.verts.new(p - side * width / 2 - n * thick), b.verts.new(p + side * width / 2 - n * thick)])
    for i in range(len(rows) - 1):
        for k in range(4):
            b.faces.new((rows[i][k], rows[i][(k + 1) % 4], rows[i + 1][(k + 1) % 4], rows[i + 1][k]))
    return b


def bvh_of(ob):
    bm = bmesh.new(); bm.from_mesh(ob.data); bm.transform(ob.matrix_world)
    t = BVHTree.FromBMesh(bm); bm.free(); return t


def on_surface(tree, p, out=0.004):
    loc, nor, idx, d = tree.find_nearest(p)
    return loc + nor * out, nor


def ring_around(ob, z, xsign=0, tol=0.012):
    """量某物件在 z 高度的橢圓（xsign=±1 只取一邊，量腿用）。"""
    vs = [ob.matrix_world @ v.co for v in ob.data.vertices if abs((ob.matrix_world @ v.co).z - z) < tol and (xsign == 0 or (ob.matrix_world @ v.co).x * xsign > 0.01)]
    xs = [v.x for v in vs]; ys = [v.y for v in vs]
    return ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2)


def band(bm_out, ell, z0, z1, mat, off=0.006, thick=0.005, n=28, tilt=0.0):
    """一圈帶子（腰帶）：ell=(cx,cy,rx,ry)，z0 上緣、z1 下緣；tilt：左邊（-X）往下。"""
    b = bmesh.new(); rows = []
    for zz in (z0, z1):
        row = []
        for i in range(n):
            phi = 2 * math.pi * i / n
            row.append(b.verts.new((ell[0] + (ell[2] + off) * math.sin(phi), ell[1] + (ell[3] + off) * math.cos(phi), zz + tilt * (-math.sin(phi)))))
        rows.append(row)
    for i in range(n):
        b.faces.new((rows[0][i], rows[0][(i + 1) % n], rows[1][(i + 1) % n], rows[1][i]))
    b.normal_update()
    bmesh.ops.solidify(b, geom=b.faces[:], thickness=thick)
    put(bm_out, b, mat)


def clamp_radius(ob, rmax, center=(0.0, 0.0), iters=20):
    """布料模擬後的保險：離身體中心軸（水平距離）超過 rmax 的頂點，用鄰點平均慢慢拉回來（去掉飛出去的尖刺）。"""
    me = ob.data
    nb = {i: [] for i in range(len(me.vertices))}
    for e in me.edges:
        a, b = e.vertices; nb[a].append(b); nb[b].append(a)
    cx, cy = center
    fixed = 0
    for _ in range(iters):
        bad = [v.index for v in me.vertices if math.hypot(v.co.x - cx, v.co.y - cy) > rmax]
        if not bad:
            break
        fixed += len(bad)
        for i in bad:
            ns = [me.vertices[j].co for j in nb[i]]
            if ns:
                me.vertices[i].co = sum(ns, Vector()) / len(ns)
            v = me.vertices[i].co
            r = math.hypot(v.x - cx, v.y - cy)
            if r > rmax:
                k = rmax / r
                v.x = cx + (v.x - cx) * k; v.y = cy + (v.y - cy) * k
    me.update()
    print("拉回飛出的頂點", ob.name, fixed)
