# 程式長頭髮髮片（hair cards）：在實心底層頭髮表面撒髮根，沿「髮旋往外＋重力往下」的流向長出帶狀髮片。
# 每片 = segs 節的四邊形條，UV：u 橫跨、v 髮根 1 → 髮尾 0。材質名稱 HAIRGEN（paint_textures 會畫貼圖）。
import bpy, bmesh, math, random
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def grow_hair_cards(base, rig, cfg, name):
    rnd = random.Random(cfg.get("seed", 1))
    bm0 = bmesh.new(); bm0.from_mesh(base.data); bm0.transform(base.matrix_world)
    bm0.faces.ensure_lookup_table(); bm0.normal_update()
    tree = BVHTree.FromBMesh(bm0)
    hb = rig.data.bones["head"]
    head_c = hb.head_local.lerp(hb.tail_local, 0.45)
    crown = Vector((0.0, head_c.y - 0.035, max(v.co.z for v in bm0.verts) - 0.01))
    top = crown.z
    # 面積加權撒點（只取朝外、夠高的面）
    faces = [f for f in bm0.faces if cfg.get("root_min_z", 1.50) < f.calc_center_median().z < cfg.get("root_max_z", 9.0) and f.normal.dot((f.calc_center_median() - head_c).normalized()) > 0.2]
    areas = [f.calc_area() for f in faces]
    tot = sum(areas); cum = []; a = 0
    for x in areas:
        a += x; cum.append(a / tot)
    down = Vector((0, 0, -1))

    def region(p):
        r = p - head_c
        if r.y > 0.035 and abs(r.x) < 0.075: return "front"
        if r.y < -0.02: return "back"
        return "side"

    def tangent(v, n):
        t = v - n * v.dot(n)
        return t.normalized() if t.length > 1e-6 else Vector((0, 0, -1))

    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    n_cards = 0
    for k in range(cfg["n"]):
        u = rnd.random(); lo, hi = 0, len(cum) - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if cum[mid] < u: lo = mid + 1
            else: hi = mid
        f = faces[lo]
        vs = [l.vert.co for l in f.loops]
        w1, w2 = rnd.random(), rnd.random()
        if w1 + w2 > 1: w1, w2 = 1 - w1, 1 - w2
        root = vs[0] + (vs[1] - vs[0]) * w1 + (vs[2] - vs[0]) * w2
        reg = region(root)
        L = rnd.uniform(*cfg["len"]) * (0.85 if reg == "front" else 1.0)
        W = rnd.uniform(*cfg["width"])
        layer = rnd.choice(cfg.get("layers", (0.003, 0.006, 0.010)))
        # 流向：從髮旋往外 + 重力；瀏海往前下
        loc, n, _, _ = tree.find_nearest(root)
        radial = tangent(root - crown, n)
        flow = (radial * 1.0 + tangent(down, n) * 0.9)
        if reg == "front":
            px = cfg.get("part_x")
            if px is None:
                flow = tangent(Vector((0, 0.55, -1)), n) + radial * 0.5
            else:
                # 瀏海分線：分線兩側往外、往前下梳，中間露出一點額頭
                side = 1 if root.x > px else -1
                off = min(1.0, abs(root.x - px) / 0.05)
                flow = tangent(Vector((side * (cfg.get("part_side", 0.35) + 0.45 * off), cfg.get("part_fwd", 0.5), -1)), n) + radial * 0.3
        fb = cfg.get("flow_back", 0.0)
        if fb and reg != "front":
            flow = flow + tangent(Vector((0, -1, -0.2)), n) * fb      # 往後梳（綁辮子、馬尾）
        so = cfg.get("side_out", 0.0)
        if so and reg != "front":
            ox = Vector((root.x - head_c.x, (root.y - head_c.y) * 0.3, 0))
            if ox.length > 1e-6:
                flow = flow + tangent(ox.normalized(), n) * so
        flow = flow.normalized()
        ang = math.radians(rnd.uniform(-cfg.get("jitter", 18), cfg.get("jitter", 18)))
        flow = (flow * math.cos(ang) + n.cross(flow) * math.sin(ang)).normalized()
        pts = []; nors = []
        p = loc + n * layer
        seg = L / cfg["segs"]
        minz = cfg["min_z"][reg]
        for i in range(cfg["segs"] + 1):
            pts.append(p.copy()); nors.append(n.copy())
            if i == cfg["segs"]: break
            q = p + flow * seg
            loc2, n2, _, _ = tree.find_nearest(q)
            lift = layer + cfg.get("lift", 0.004) * (i + 1) / cfg["segs"] + rnd.uniform(0, 0.002)
            # 髮尾離開頭皮：底層表面以外的部分（瀏海、後頸）就順著重力
            if (q - loc2).length > (cfg.get("free_front", 0.02) if reg == "front" else cfg.get("free_dist", 0.02)):
                p = q; n = n2
            else:
                p = loc2 + n2 * lift; n = n2
            if p.z < minz:
                p.z = minz + rnd.uniform(0, 0.006)
            fg = cfg.get("face_guard")
            if fg and p.z < fg[0] and abs(p.x) < fg[1] and p.y > head_c.y + fg[2]:
                p.x = math.copysign(fg[1], p.x if abs(p.x) > 1e-4 else (root.x or 1e-3))   # 不讓髮片垂到臉前面
            flow = (flow + tangent(down, n) * 0.35).normalized()
        u0 = rnd.choice((0.0, 0.25, 0.5))
        rows = []
        for i, (pp, nn) in enumerate(zip(pts, nors)):
            t = i / cfg["segs"]
            d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
            side = nn.cross(d).normalized()
            tilt = math.radians(rnd.uniform(-cfg.get("tilt", 20), cfg.get("tilt", 20)))
            side = (side * math.cos(tilt) + nn * math.sin(tilt)).normalized()
            w = W * (1 - cfg.get("taper", 0.45) * t)
            rows.append((bm.verts.new(pp - side * w / 2), bm.verts.new(pp + side * w / 2), 1 - t))
        for i in range(len(rows) - 1):
            a0, a1, v0 = rows[i]; b0, b1, v1 = rows[i + 1]
            fq = bm.faces.new((a0, a1, b1, b0))
            for lp, uv in zip(fq.loops, ((u0, v0), (u0 + 0.5, v0), (u0 + 0.5, v1), (u0, v1))):
                lp[uvl].uv = uv
        n_cards += 1
    bm0.free()
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    for pl in me.polygons:
        pl.use_smooth = True
    mat = bpy.data.materials.new("HAIRGEN"); me.materials.append(mat)
    g = ob.vertex_groups.new(name="head"); g.add(list(range(len(me.vertices))), 1.0, "REPLACE")
    ob.parent = rig
    m = ob.modifiers.new("Armature", "ARMATURE"); m.object = rig
    print("髮片數", n_cards, "三角形", len(me.polygons) * 2)
    return ob


def grow_beard(body, rig, eyes, cfg, name):
    """鬍子髮片：長在身體網格的下巴／下顎／人中區域（相對眼睛高度），往下、稍微往外長。
    cfg：n, len, width, segs, zones=[(x_max, dz_top, dz_bot)]（相對眼睛中心高度，負＝往下），skip_mouth=(半寬, 半高)"""
    rnd = random.Random(cfg.get("seed", 7))
    bm0 = bmesh.new(); bm0.from_mesh(body.data); bm0.transform(body.matrix_world)
    bm0.faces.ensure_lookup_table(); bm0.normal_update()
    tree = BVHTree.FromBMesh(bm0)
    ev = [eyes.matrix_world @ v.co for v in eyes.data.vertices]
    ez = sum(v.z for v in ev) / len(ev); ey = max(v.y for v in ev)
    hb = rig.data.bones["head"]; hc = hb.head_local.lerp(hb.tail_local, 0.45)
    mz = ez + cfg.get("mouth_dz", -0.075)
    sx, sz = cfg.get("skip_mouth", (0.026, 0.009))

    def ok(c, nrm):
        if nrm.dot((c - Vector((0, hc.y - 0.03, c.z))).normalized()) < 0.1:
            return False
        if abs(c.x) < sx and abs(c.z - mz) < sz and c.y > ey - 0.06:
            return False
        for xm, dt, db in cfg["zones"]:
            if abs(c.x) < xm and ez + db < c.z < ez + dt and c.y > hc.y - cfg.get("back", 0.0):
                return True
        return False
    dl = bm0.verts.layers.deform.active
    bi = body.vertex_groups["body"].index if "body" in body.vertex_groups else None
    def onbody(f):
        return bi is None or all(bi in v[dl] for v in f.verts)
    faces = [f for f in bm0.faces if onbody(f) and ok(f.calc_center_median(), f.normal)]
    if not faces:
        print("!! 鬍子區域沒有面"); bm0.free(); return None
    areas = [f.calc_area() for f in faces]; tot = sum(areas); cum = []; a = 0
    for x in areas:
        a += x; cum.append(a / tot)
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    down = Vector((0, 0, -1))
    for k in range(cfg["n"]):
        u = rnd.random(); lo, hi = 0, len(cum) - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if cum[mid] < u: lo = mid + 1
            else: hi = mid
        f = faces[lo]
        vs = [l.vert.co for l in f.loops]
        w1, w2 = rnd.random(), rnd.random()
        if w1 + w2 > 1: w1, w2 = 1 - w1, 1 - w2
        root = vs[0] + (vs[1] - vs[0]) * w1 + (vs[2] - vs[0]) * w2
        loc, n, _, _ = tree.find_nearest(root)
        L = rnd.uniform(*cfg["len"]); W = rnd.uniform(*cfg["width"])
        # 上唇（八字鬍）往外下、下巴往下、兩頰往下略往後
        flow = (down * 1.0 + n * cfg.get("out", 0.35) + Vector((math.copysign(0.25, root.x) if root.z > mz else 0, 0, 0))).normalized()
        segs = cfg.get("segs", 2); pts = []; p = loc + n * 0.001
        for i in range(segs + 1):
            pts.append(p.copy())
            p = p + flow * (L / segs)
            flow = (flow + down * 0.3).normalized()
        u0 = rnd.choice((0.0, 0.25, 0.5)); rows = []
        for i, pp in enumerate(pts):
            t = i / segs
            d = (pts[min(i + 1, segs)] - pts[max(i - 1, 0)]).normalized()
            side = n.cross(d).normalized()
            w = W * (1 - 0.6 * t)
            rows.append((bm.verts.new(pp - side * w / 2), bm.verts.new(pp + side * w / 2), 1 - t))
        for i in range(segs):
            a0, a1, v0 = rows[i]; b0, b1, v1 = rows[i + 1]
            fq = bm.faces.new((a0, a1, b1, b0))
            for lp, uv in zip(fq.loops, ((u0, v0), (u0 + 0.5, v0), (u0 + 0.5, v1), (u0, v1))):
                lp[uvl].uv = uv
    bm0.free()
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    for pl in me.polygons:
        pl.use_smooth = True
    me.materials.append(bpy.data.materials.get("HAIRGEN") or bpy.data.materials.new("HAIRGEN"))
    g = ob.vertex_groups.new(name="head"); g.add(list(range(len(me.vertices))), 1.0, "REPLACE")
    ob.parent = rig
    m = ob.modifiers.new("Armature", "ARMATURE"); m.object = rig
    print("鬍子髮片", cfg["n"], "三角形", len(me.polygons) * 2)
    return ob
