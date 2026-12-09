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
    faces = [f for f in bm0.faces if f.calc_center_median().z > 1.50 and f.normal.dot((f.calc_center_median() - head_c).normalized()) > 0.2]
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
        layer = rnd.choice((0.003, 0.006, 0.010))
        # 流向：從髮旋往外 + 重力；瀏海往前下
        loc, n, _, _ = tree.find_nearest(root)
        radial = tangent(root - crown, n)
        flow = (radial * 1.0 + tangent(down, n) * 0.9)
        if reg == "front":
            flow = tangent(Vector((0, 0.55, -1)), n) + radial * 0.5
        flow = flow.normalized()
        ang = math.radians(rnd.uniform(-18, 18))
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
            lift = layer + 0.004 * (i + 1) / cfg["segs"] + rnd.uniform(0, 0.002)
            # 髮尾離開頭皮：底層表面以外的部分（瀏海、後頸）就順著重力
            if (q - loc2).length > 0.02:
                p = q; n = n2
            else:
                p = loc2 + n2 * lift; n = n2
            if p.z < minz:
                p.z = minz + rnd.uniform(0, 0.006)
            flow = (flow + tangent(down, n) * 0.35).normalized()
        u0 = rnd.choice((0.0, 0.25, 0.5))
        rows = []
        for i, (pp, nn) in enumerate(zip(pts, nors)):
            t = i / cfg["segs"]
            d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
            side = nn.cross(d).normalized()
            tilt = math.radians(rnd.uniform(-20, 20))
            side = (side * math.cos(tilt) + nn * math.sin(tilt)).normalized()
            w = W * (1 - 0.45 * t)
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
