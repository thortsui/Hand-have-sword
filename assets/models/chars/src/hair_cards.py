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


# ---------------------------------------------------------------------------
# V0.3.3（主角 01）：細碎、有層次的短髮。
#   底層頭髮先縮成貼頭皮的深色「髮帽」（build_body 的 hair_cap），髮片改沿頭皮（身體網格）長，
#   用「離頭皮的高度（體積）」做出頭頂蓬鬆、兩側與後頸貼服收細的層次；
#   髮片細、多、長短不一、尖髮尾，部分成簇（一撮一撮的尖髮束），少量髮尾往外翹（自然亂翹）。
#   UV：u0 ∈ {0, 0.5}、寬 0.5 → 每片剛好對到貼圖裡的一束髮（髮尾收在中間）。
def grow_hair_locks(cap, body, rig, cfg, name):
    rnd = random.Random(cfg.get("seed", 1))
    hb = rig.data.bones["head"]
    head_c = hb.head_local.lerp(hb.tail_local, 0.45)
    # 導引面：頭部的身體網格（只取 body 群組，不含牙齒等輔助網格）
    bmb = bmesh.new(); bmb.from_mesh(body.data); bmb.transform(body.matrix_world)
    dl = bmb.verts.layers.deform.active
    bi = body.vertex_groups["body"].index if "body" in body.vertex_groups else None
    ear = {i for i, m in enumerate(body.data.materials) if m and "ear" in m.name.lower()}
    # r01：耳朵輪廓（每 3 mm 高度一格的最外側 |x|），側邊頭髮蓋過耳朵上緣時往外推，不穿進耳朵
    ec = cfg.get("ear_cover")
    ear_prof = {}; ear_y = ear_z = None
    if ec and ear:
        evs = [v.co for f in bmb.faces if f.material_index in ear for v in f.verts]
        if evs:
            for c in evs:
                b = int(c.z / 0.003); ear_prof[b] = max(ear_prof.get(b, 0.0), abs(c.x))
            ear_y = (min(c.y for c in evs), max(c.y for c in evs)); ear_z = (min(c.z for c in evs), max(c.z for c in evs))
    # r02：耳朵高度圖：只取突出頭側的耳朵頂點（|x| > xmin），(y, z) 每 2.5 mm 一格的最外側 |x|；每個 z 格的前後範圍 (ymin, ymax)
    ear_hm = {}; ear_yr = {}; ear_top = None; ear_cut = None
    if ec and ec.get("mode") == "hmap" and ear:
        cs = 0.0025
        evs_ = [v.co for f in bmb.faces if f.material_index in ear for v in f.verts if abs(v.co.x) > ec.get("xmin", 0.073)]
        for c in evs_:
            k_ = (int(math.floor(c.y / cs)), int(math.floor(c.z / cs)))
            ear_hm[k_] = max(ear_hm.get(k_, 0.0), abs(c.x))
            iz_ = k_[1]; y0_, y1_ = ear_yr.get(iz_, (9.0, -9.0)); ear_yr[iz_] = (min(y0_, c.y), max(y1_, c.y))
        if evs_:
            zs_ = [c.z for c in evs_]; ear_top = max(zs_)
            ear_cut = ear_top - (ear_top - min(zs_)) * ec.get("cover", 1 / 3)     # 髮尾最多蓋到耳朵上 1/3
            print("耳朵：上緣 z=%.4f、髮尾下限 z=%.4f" % (ear_top, ear_cut))
    kill = [f for f in bmb.faces if f.calc_center_median().z < 1.42 or f.material_index in ear or (bi is not None and dl is not None and not all(bi in v[dl] for v in f.verts))]
    bmesh.ops.delete(bmb, geom=kill, context="FACES")
    bmb.normal_update()
    tree = BVHTree.FromBMesh(bmb)

    def ear_zone(p):
        """回傳 (這個高度的耳朵前後範圍 ymin, ymax, 需要的 |x|) 或 None（不在耳朵附近）"""
        if not ear_hm or abs(p.x) < 0.05: return None
        cs = 0.0025; m = ec.get("margin", 0.003); tb = ec.get("top_blend", 0.012)
        iz = int(math.floor(p.z / cs)); iy = int(math.floor(p.y / cs))
        k = 1.0; iz0 = iz
        if iz not in ear_yr:
            if ear_top is None or not (ear_top < p.z < ear_top + tb): return None
            iz0 = int(math.floor(ear_top / cs)); k = 1 - (p.z - ear_top) / tb         # 耳朵上緣往上漸弱
        y0, y1 = ear_yr[iz0]
        if not (y0 - m < p.y < y1 + m): return None
        xr = max(ear_hm.get((iy + d, iz0), 0.0) for d in (-1, 0, 1))
        if xr <= 0: xr = max(v for (yy, zz), v in ear_hm.items() if zz == iz0)
        return y0 - m, y1 + m, (xr + m) * k + abs(p.x) * (1 - k) if k < 1 else xr + m

    def ear_req(p):
        z_ = ear_zone(p)
        return z_[2] if z_ else 0.0

    def ear_fix(pts):
        """整片髮片一起往外推（推的量沿髮片平滑擴散，不會在耳朵上緣突然折出去）；
        在耳朵前後緣的點如果往前／往後移比較少，就往前／往後讓開"""
        dx = [0.0] * len(pts); dy = [0.0] * len(pts)
        for i, q in enumerate(pts):
            z_ = ear_zone(q)
            if not z_ or abs(q.x) >= z_[2]: continue
            nx = z_[2] - abs(q.x); nb = q.y - z_[0]; nf = z_[1] - q.y
            mn = min(nx, nb, nf)
            if mn == nx: dx[i] = nx
            elif mn == nb: dy[i] = -nb
            else: dy[i] = nf
        if not any(dx) and not any(dy): return pts
        for _ in range(2):
            for i in range(1, len(dx)): dx[i] = max(dx[i], dx[i - 1] * 0.55)
            for i in range(len(dx) - 2, -1, -1): dx[i] = max(dx[i], dx[i + 1] * 0.55)
        return [Vector((q.x + math.copysign(a_, q.x), q.y + b_, q.z)) for q, a_, b_ in zip(pts, dx, dy)]

    # 髮根：在髮帽上面積加權撒點
    bm0 = bmesh.new(); bm0.from_mesh(cap.data); bm0.transform(cap.matrix_world); bm0.normal_update()
    top = max(v.co.z for v in bm0.verts)
    crown = Vector((cfg.get("crown_x", 0.0), head_c.y + cfg.get("crown_y", -0.035), top - 0.01))
    faces = [f for f in bm0.faces if f.calc_center_median().z > cfg.get("root_min_z", 1.50)]
    down = Vector((0, 0, -1))
    hl = cfg.get("hairline_z", 1.65)

    def region(p):
        r = p - head_c
        if r.y > 0.025 and abs(r.x) < 0.07 and p.z < hl + 0.045: return "front"
        if p.z > hl + 0.012 and r.y > -0.075: return "top"
        if r.y < -0.03: return "back"
        return "side"

    def tangent(v, n):
        t = v - n * v.dot(n)
        return t.normalized() if t.length > 1e-6 else Vector((0, 0, -1))

    # 面積加權（各區域再乘 region_w，例如瀏海加密）
    rw = cfg.get("region_w", {})
    areas = [f.calc_area() * rw.get(region(f.calc_center_median()), 1.0) for f in faces]
    tot = sum(areas); cum = []; a = 0
    for x in areas:
        a += x; cum.append(a / tot)

    def smooth(e0, e1, x):
        t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
        return t * t * (3 - 2 * t)

    def sample_root():
        u = rnd.random(); lo, hi = 0, len(cum) - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if cum[mid] < u: lo = mid + 1
            else: hi = mid
        f = faces[lo]
        vs = [l.vert.co for l in f.loops]
        w1, w2 = rnd.random(), rnd.random()
        if w1 + w2 > 1: w1, w2 = 1 - w1, 1 - w2
        return vs[0] + (vs[1] - vs[0]) * w1 + (vs[2] - vs[0]) * w2

    def base_flow(root, n, reg):
        radial = tangent(root - crown, n)
        flow = radial * 1.0 + tangent(down, n) * cfg.get("gravity", 0.7)
        if reg in ("front", "top") and (root - head_c).y > -0.01:
            # 前半部往前梳；瀏海在 part_x 分線，兩側往外、往前下
            px = cfg.get("part_x", 0.02)
            side = 1 if root.x > px else -1
            off = min(1.0, abs(root.x - px) / 0.05)
            fw = tangent(Vector((side * (cfg.get("part_side", 0.35) + 0.45 * off), cfg.get("part_fwd", 0.6), -1.0)), n)
            k = smooth(-0.01, 0.04, (root - head_c).y)
            flow = flow * (1 - k) + (fw + radial * 0.3) * k
        return flow.normalized()

    # 髮簇中心（一撮一撮的尖髮束）
    clumps = []
    for _ in range(cfg.get("n_clumps", 0)):
        r = sample_root(); loc, n, _, _ = tree.find_nearest(r)
        clumps.append((r, base_flow(r, n, region(r))))

    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    n_cards = 0; ntri = 0
    stats = {}
    for k in range(cfg["n"]):
        root = sample_root()
        loc, n, _, _ = tree.find_nearest(root)
        reg = region(root)
        flow = base_flow(root, n, reg)
        if clumps and rnd.random() < cfg.get("clump_frac", 0.0):
            cr, cf = min(clumps, key=lambda c: (c[0] - root).length)
            if (cr - root).length < cfg.get("clump_r", 0.02):
                cw = cfg.get("clump_w", 0.65)                 # r03：同一簇的髮片方向更一致（一束一束收尖）
                flow = (flow * (1 - cw) + cf * cw).normalized()
        L = rnd.uniform(*cfg["len"][reg])
        if rnd.random() < cfg.get("short_frac", 0.2):
            L *= rnd.uniform(0.45, 0.75)                    # 長短不一：一部分短碎髮
        W = rnd.uniform(*cfg["width"][reg])
        vlo, vhi = cfg["vol"][reg]
        zt = smooth(cfg.get("vol_z", (1.60, 1.69))[0], cfg.get("vol_z", (1.60, 1.69))[1], root.z)
        layer = vlo[0] + (vhi[0] - vlo[0]) * zt
        layer = layer + rnd.uniform(0, vlo[1] + (vhi[1] - vlo[1]) * zt)
        ang = math.radians(rnd.uniform(-cfg.get("jitter", 12), cfg.get("jitter", 12)))
        flow = (flow * math.cos(ang) + n.cross(flow) * math.sin(ang)).normalized()
        mseg = cfg.get("min_segs", {}).get(reg, 2)                 # r02：側面／後面每片至少 3 段（順著頭骨彎）
        segs = max(mseg, min(cfg.get("segs", 4), int(round(L / cfg.get("seg_len", 0.022)))))
        flick = rnd.random() < cfg.get("flick", {}).get(reg, 0.0)
        flick_a = math.radians(rnd.uniform(15, cfg.get("flick_max", 45)))
        pts = []; nors = []
        # r03：頭頂髮片：髮根離頭皮固定抬高 root_h、沿長度拱起 bend 度（不要平貼成平板）
        rh_ = cfg.get("root_h", {}).get(reg)
        arch_b = 0.0
        if rh_:
            rh_ = rnd.uniform(*rh_)
            bend_ = math.radians(rnd.uniform(*cfg.get("bend", {}).get(reg, (0.0, 0.0))))
            arch_b = L * math.tan(bend_ / 2) / math.pi          # 弧高：根、尾切線夾角 ≈ bend
        p = loc + n * (rh_ if rh_ else layer * cfg.get("root_lift", 0.6))
        seg = L / segs
        minz = cfg["min_z"][reg] + rnd.uniform(0, cfg.get("minz_var", {}).get(reg, 0.0))
        for y0, y1, mz_ in cfg.get("side_minz", []):          # r01：側邊依前後位置（鬢角、耳朵上方、耳後）給不同下限
            if reg in ("side", "back") and y0 <= root.y < y1:
                minz = mz_ + rnd.uniform(0, cfg.get("minz_var", {}).get(reg, 0.0)); break
        tv = cfg.get("tail_var")
        if tv and reg in ("side", "back") and tv["y"][0] <= root.y < tv["y"][1] and abs(root.x) > tv.get("xmin", 0.04):
            # r04：耳朵前、後的髮尾：每束下限隨機 ±6～10 mm（不再切在同一高度 → 下緣不會出現水平直線）
            minz = max(tv.get("floor", 1.519), minz + rnd.choice((-1, 1)) * rnd.uniform(*tv["d"]))
        fs = cfg.get("fringe_shape")
        if fs and reg == "front":
            # 瀏海中間短、兩側長（修飾臉型）：fs = (中間下限, 兩側下限, 半寬)
            minz = fs[0] + (fs[1] - fs[0]) * smooth(0.0, fs[2], abs(root.x)) + rnd.uniform(0, cfg.get("minz_var", {}).get(reg, 0.0))
            L *= 1.0 + 0.4 * smooth(0.02, fs[2], abs(root.x))
        if reg in ("side", "back") and root.z - minz < cfg.get("min_room", 0.0):
            continue                                          # r02：髮根離下限太近（長不出 3 段）→ 不長，避免橫的短刺
        p0, n0_, flow0 = p.copy(), n.copy(), flow.copy()
        nape = cfg.get("nape_hug")                            # r02：(z 上限, 最大離皮距離)：後頸短髮貼脖子
        for attempt in range(3):
            pts = []; nors = []; p = p0.copy(); n = n0_.copy(); flow = flow0.copy(); cut = None
            for i in range(segs + 1):
                pts.append(p.copy()); nors.append(n.copy())
                if i == segs: break
                q = p + flow * seg
                if cfg.get("truncate") and q.z < minz and i >= 1:
                    if reg in cfg.get("trunc_exact", ()) and p.z > minz + 0.002:
                        # r03：最後一節拉長到剛好碰到下限（原本停在下限上方最多一整節 → 後頸蓋不到衣領）；不多加面
                        fr_ = (p.z - minz) / max(1e-6, p.z - q.z)
                        l2_, n2_, _, _ = tree.find_nearest(p + flow * seg * fr_)
                        hh_ = (p - tree.find_nearest(p)[0]).length
                        pts[-1] = l2_ + n2_ * hh_; nors[-1] = n2_
                    cut = i; break                            # 髮尾高度不齊：到了這根的下限就結束（不壓平）
                if ear_cut is not None and q.z < ear_cut and i >= 1:
                    ez_ = ear_zone(Vector((q.x, q.y, min(q.z, ear_top - 0.001))))
                    if ez_ and ez_[0] < q.y < ez_[1]:
                        cut = i; break                        # r02：耳朵前後範圍內，髮尾停在耳朵上 1/3
                loc2, n2, _, _ = tree.find_nearest(q)
                t = (i + 1) / segs
                h = layer * (cfg.get("root_lift", 0.6) + (1 - cfg.get("root_lift", 0.6)) * min(1.0, t * 2)) + cfg.get("lift", 0.0) * t
                th = cfg.get("tip_hug", 0.5)
                th = th.get(reg, 0.0) if isinstance(th, dict) else (th if reg in ("back", "side") else 0.0)
                h = h * (1 - th * t)                          # 髮尾往頭皮收（側面、後頸貼服收細）
                if rh_:
                    h = rh_ + (rh_ * (1 - th) - rh_) * t + arch_b * math.sin(math.pi * t)
                if nape and loc2.z < nape[0]:
                    h = min(h, nape[1] + (layer - nape[1]) * max(0.0, 1 - (nape[0] - loc2.z) / 0.015))
                p = loc2 + n2 * h; n = n2
                if flick and i >= segs - 2:
                    p = p + n * seg * math.sin(flick_a) * (1 if i == segs - 1 else 0.5)
                if p.z < minz:
                    p.z = minz + rnd.uniform(0, 0.004)
                if ec and not ear_hm: p = ear_push(p)
                fg = cfg.get("face_guard")
                if fg and p.z < fg[0] and abs(p.x) < fg[1] and p.y > head_c.y + fg[2]:
                    # 臉前方：髮片不能貼進皮膚，至少離開 fg[3]
                    l3, n3, _, d3 = tree.find_nearest(p)
                    if d3 is not None and d3 < fg[3]:
                        p = l3 + n3 * fg[3]
                flow = (flow + tangent(down, n) * cfg.get("droop", 0.25)).normalized()
            if cut is None or cut >= mseg or attempt == 2:
                if cut is not None: segs = cut
                break
            seg *= (cut + 0.4) / mseg                         # r02：太早碰到下限 → 每段縮短重長，保證至少 mseg 段
        if ear_hm: pts = ear_fix(pts)
        u0 = rnd.choice((0.0, 0.5))
        rows = []
        tl = cfg.get("tilt_reg", {}).get(reg, cfg.get("tilt", 15))     # r02：側面髮片平貼（不要立起來）
        tilt0 = math.radians(rnd.uniform(-tl, tl))
        for i, (pp, nn) in enumerate(zip(pts, nors)):
            t = i / segs
            d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
            side = nn.cross(d).normalized()
            tilt = tilt0 * (0.4 + 0.6 * t)
            side = (side * math.cos(tilt) + nn * math.sin(tilt)).normalized()
            t0_ = cfg.get("taper_t0", 0.0)                    # r03：前段不收（髮束），只有後段 (1-t0) 收尖 → 尖刺變短
            tt_ = max(0.0, (t - t0_) / (1 - t0_))
            w = W * max(cfg.get("tip_w", 0.12), (1 - tt_) ** cfg.get("taper_pow", 0.8))
            e0, e1 = pp - side * w / 2, pp + side * w / 2
            if ear_hm:                                        # 兩邊邊緣也不能插進耳朵
                e0, e1 = ear_fix([e0])[0], ear_fix([e1])[0]
            rows.append((bm.verts.new(e0), bm.verts.new(e1), 1 - t * (1 - cfg.get("v_tip", 0.0))))
        for i in range(len(rows) - 1):
            a0, a1, v0 = rows[i]; b0, b1, v1 = rows[i + 1]
            # r03：面的順序反過來 → 法線朝外（原本全部朝頭內，側面掠射角會反出灰白片）
            fq = bm.faces.new((a0, b0, b1, a1))
            for lp, uv in zip(fq.loops, ((u0, v0), (u0, v1), (u0 + 0.5, v1), (u0 + 0.5, v0))):
                lp[uvl].uv = uv
        n_cards += 1; ntri += 2 * (len(rows) - 1)
        stats[reg] = stats.get(reg, 0) + 1
    bm0.free(); bmb.free()
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    for pl in me.polygons:
        pl.use_smooth = True
    mat = bpy.data.materials.new("HAIRGEN"); me.materials.append(mat)
    g = ob.vertex_groups.new(name="head"); g.add(list(range(len(me.vertices))), 1.0, "REPLACE")
    ob.parent = rig
    m = ob.modifiers.new("Armature", "ARMATURE"); m.object = rig
    print("髮片數", n_cards, "三角形", ntri, "區域", stats)
    return ob


def make_hair_cap(hair, body, cfg):
    """底層頭髮縮成貼頭皮的深色髮帽：每個頂點移到最近的頭皮點＋offset（lerp 比例 shrink），
    額頭前方低於髮際線的面刪掉（不要在額頭上看到一塊殼），最後減面到 tris。"""
    bmb = bmesh.new(); bmb.from_mesh(body.data); bmb.transform(body.matrix_world)
    dl = bmb.verts.layers.deform.active
    bi = body.vertex_groups["body"].index if "body" in body.vertex_groups else None
    ear = {i for i, m in enumerate(body.data.materials) if m and "ear" in m.name.lower()}
    kill = [f for f in bmb.faces if f.calc_center_median().z < 1.40 or f.material_index in ear or (bi is not None and dl is not None and not all(bi in v[dl] for v in f.verts))]
    bmesh.ops.delete(bmb, geom=kill, context="FACES"); bmb.normal_update()
    tree = BVHTree.FromBMesh(bmb)
    mw = hair.matrix_world; inv = mw.inverted()
    base_i = {i for i, m in enumerate(hair.data.materials) if m and m.name.startswith("HAIRBASE")}
    sh = cfg.get("shrink", 1.0); off = cfg.get("offset", 0.002)
    for v in hair.data.vertices:
        w = mw @ v.co
        loc, n, _, d = tree.find_nearest(w)
        if loc is None: continue
        v.co = inv @ w.lerp(loc + n * off, sh)
    hair.data.update()
    # r01：髮帽延伸（鬢角、太陽穴、耳朵上方）：MPFB 短髮在這裡沒有底層，會透出膚色 → 複製那裡的頭皮面、往外 offset
    ext = []
    for ax0, y0, y1, z0, z1 in cfg.get("extend", []):
        for f in bmb.faces:
            c = f.calc_center_median()
            if abs(c.x) > ax0 and y0 < c.y < y1 and z0 < c.z < z1:
                ext.append([v.co + v.normal * off * 0.8 for v in f.verts])
    bmb.free()
    hz, hy = cfg.get("clip", (1.65, 0.03))
    bm = bmesh.new(); bm.from_mesh(hair.data)
    yc = cfg.get("head_y", 0.0)
    sz_, sy_ = cfg.get("side_clip", (0.0, 0.0))
    def _k(f):
        c = mw @ f.calc_center_median()
        if c.z < hz and c.y > yc + hy: return True               # 額頭
        if c.z < sz_ and c.y > yc + sy_: return True             # 耳朵前、上方（鬢角交給髮片）
        if c.z < cfg.get("min_z", 0.0): return True               # r03：後頸／耳後髮帽下緣（交給髮片＋頭皮漸層）
        return False
    kill = [f for f in bm.faces if f.material_index in base_i and _k(f)]
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    if ext:
        uvl = bm.loops.layers.uv.active
        mi = min(base_i) if base_i else 0
        uv0 = cfg.get("extend_uv", (0.3, 0.5))
        newv = []
        for pts in ext:
            vv = [bm.verts.new(inv @ p) for p in pts]; newv += vv
            try:
                f = bm.faces.new(vv)
            except ValueError:
                continue
            f.material_index = mi; f.smooth = True
            if uvl is not None:
                for lp in f.loops: lp[uvl].uv = uv0
        bmesh.ops.remove_doubles(bm, verts=newv, dist=0.0002)          # 複製的面彼此接起來（平滑）
        print("髮帽延伸面數", len(ext))
    bm.to_mesh(hair.data); bm.free()
    n0 = sum(len(p.vertices) - 2 for p in hair.data.polygons)
    if cfg.get("tris") and n0 > cfg["tris"]:
        m = hair.modifiers.new("DecCap", "DECIMATE"); m.ratio = cfg["tris"] / n0
        bpy.ops.object.select_all(action="DESELECT"); bpy.context.view_layer.objects.active = hair; hair.select_set(True)
        bpy.ops.object.modifier_move_to_index(modifier="DecCap", index=0)
        bpy.ops.object.modifier_apply(modifier="DecCap")
    print("髮帽：刪前額面", len(kill), "三角形", n0, "→", sum(len(p.vertices) - 2 for p in hair.data.polygons))
    fl = cfg.get("flush")
    if fl:
        # r03：髮帽邊緣貼平到頭皮（邊界 d0、往內一圈 d1）→ 髮帽和頭皮的深色漸層接起來，不留一圈硬邊黑塊
        bmb = bmesh.new(); bmb.from_mesh(body.data); bmb.transform(body.matrix_world)
        dl = bmb.verts.layers.deform.active
        kill = [f for f in bmb.faces if f.calc_center_median().z < 1.40 or f.material_index in ear or (bi is not None and dl is not None and not all(bi in v[dl] for v in f.verts))]
        bmesh.ops.delete(bmb, geom=kill, context="FACES"); bmb.normal_update()
        tree = BVHTree.FromBMesh(bmb)
        bm = bmesh.new(); bm.from_mesh(hair.data)
        bnd = {v for v in bm.verts if v.is_boundary}
        ring = {u for v in bnd for e in v.link_edges for u in e.verts} - bnd
        n_ = 0
        for vs_, d_ in ((bnd, fl[0]), (ring, fl[1])):
            for v in vs_:
                w = mw @ v.co
                loc, n, _, d = tree.find_nearest(w)
                if loc is None or (w - loc).length > 0.012: continue
                if w.z > fl[2]: continue                               # 只處理下緣（額前那圈交給瀏海）
                v.co = inv @ (loc + n * d_); n_ += 1
        bm.to_mesh(hair.data); bm.free(); bmb.free()
        print("髮帽邊緣貼平頂點", n_)


# ---------------------------------------------------------------------------
# 臉部循環 r01（主角 01）：厚瀏海。從髮際線往下垂到眉毛上緣（留 gap），尾端分成幾撮尖尾，
# 左右兩邊略分開、中間露一點額頭。每一撮＝好幾片髮片（髮根散開、髮尾收到同一個尖點），層層疊出厚度。
# cfg：tips=[(尖尾 x, 尖尾到眉上緣的額外高度 m, 髮根 x 寬)], cards, hairline_z, gap, off_root, off_tip, bulge,
#      width=(min,max), segs, seed
def grow_fringe(body, brows, rig, cfg, name):
    rnd = random.Random(cfg.get("seed", 5))
    hb = rig.data.bones["head"]
    head_c = hb.head_local.lerp(hb.tail_local, 0.45)
    bmb = bmesh.new(); bmb.from_mesh(body.data); bmb.transform(body.matrix_world)
    dl = bmb.verts.layers.deform.active
    bi = body.vertex_groups["body"].index if "body" in body.vertex_groups else None
    kill = [f for f in bmb.faces if f.calc_center_median().z < 1.50 or (bi is not None and dl is not None and not all(bi in v[dl] for v in f.verts))]
    bmesh.ops.delete(bmb, geom=kill, context="FACES"); bmb.normal_update()
    tree = BVHTree.FromBMesh(bmb)
    bw = [brows.matrix_world @ v.co for v in brows.data.vertices]

    def brow_top(x):
        t = [v.z for v in bw if abs(v.x - x) < 0.005]
        if t: return max(t)
        return max(v.z for v in bw if abs(v.x) < 0.02)              # 眉心：用眉頭高度

    def surf(x, z):
        """額頭表面（從正前方打射線）：回傳 (點, 法線)"""
        hit = tree.ray_cast(Vector((x, head_c.y + 0.3, z)), Vector((0, -1, 0)))
        if hit[0] is None:
            loc, n, _, _ = tree.find_nearest(Vector((x, head_c.y + 0.09, z)))
            return loc, n
        return hit[0], hit[1]

    hl = cfg.get("hairline_z", 1.655); gap = cfg.get("gap", 0.001)
    segs = cfg.get("segs", 5)
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    ncard = 0; lens = []
    for tx, extra, rw in cfg["tips"]:
        tz = brow_top(tx) + gap + extra
        for k in range(cfg.get("cards", 8)):
            main = k == 0
            xr = tx * cfg.get("root_pull", 0.8) + (0 if main else rnd.uniform(-rw / 2, rw / 2))
            zr = hl + rnd.uniform(-0.004, 0.006)
            xt = tx + (0 if main else rnd.uniform(-1, 1) * cfg.get("tip_spread", 0.0025))
            ztk = tz + (0 if main else rnd.uniform(0.0, cfg.get("tip_var", 0.006)))
            layer = rnd.uniform(*cfg.get("layer", (0.0, 0.004)))
            W = rnd.uniform(*cfg.get("width", (0.012, 0.018)))
            pts = []; nors = []
            for i in range(segs + 1):
                t = i / segs
                tt = t ** 0.85
                x = xr + (xt - xr) * tt
                z = zr + (ztk - zr) * t
                s, n = surf(x, z)
                off = cfg.get("off_root", 0.006) * (1 - t) + cfg.get("off_tip", 0.003) * t \
                    + cfg.get("bulge", 0.004) * math.sin(math.pi * min(1.0, t * 1.2)) + layer * (1 - 0.6 * t)
                pts.append(s + n * off); nors.append(n)
            lens.append(sum((pts[i + 1] - pts[i]).length for i in range(segs)))
            u0 = rnd.choice((0.0, 0.5)); rows = []
            for i, (pp, nn) in enumerate(zip(pts, nors)):
                t = i / segs
                d = (pts[min(i + 1, segs)] - pts[max(i - 1, 0)]).normalized()
                side = nn.cross(d).normalized()
                w = W * max(cfg.get("tip_w", 0.06), (1 - t) ** cfg.get("taper_pow", 0.8))
                rows.append((bm.verts.new(pp - side * w / 2), bm.verts.new(pp + side * w / 2), 1 - t * (1 - cfg.get("v_tip", 0.3))))
            for i in range(segs):
                a0, a1, v0 = rows[i]; b0, b1, v1 = rows[i + 1]
                fq = bm.faces.new((a0, a1, b1, b0))
                for lp, uv in zip(fq.loops, ((u0, v0), (u0 + 0.5, v0), (u0 + 0.5, v1), (u0, v1))):
                    lp[uvl].uv = uv
            ncard += 1
    bmb.free()
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    for pl in me.polygons:
        pl.use_smooth = True
    me.materials.append(bpy.data.materials.get("HAIRGEN") or bpy.data.materials.new("HAIRGEN"))
    g = ob.vertex_groups.new(name="head"); g.add(list(range(len(me.vertices))), 1.0, "REPLACE")
    ob.parent = rig
    m = ob.modifiers.new("Armature", "ARMATURE"); m.object = rig
    lens.sort()
    print("瀏海：%d 撮、%d 片、三角形 %d、長度中位 %.1f mm" % (len(cfg["tips"]), ncard, len(me.polygons) * 2, lens[len(lens) // 2] * 1000))
    return ob


# ---------------------------------------------------------------------------
# 臉部循環 r02（主角 01）：瀏海改成 3～4 束髮束（取代 r01 的三角鋸齒）。
# 每束 6～10 張細髮片：髮根寬 root_w、髮尾收到 tip_w（絕對寬度，公尺）；髮尾停在眉毛上緣上方 tip_above；
# 中間的髮束垂直往下、兩側的往外偏 angle 度；cross 比例的髮片髮尾偏到隔壁髮束、疊在最上層（交叉）。
# brow_top(x)：眉毛上緣高度（r02 眉毛改畫在臉部貼圖上，由 common.brow_shape 算）
# cfg：locks=[(中心 x, 外偏角度°, 髮根寬)], cards=(最少, 最多), hairline_z, root_w, tip_w, tip_above, conv, cross,
#      segs, off_root, off_tip, bulge, layer, v_tip, seed
def grow_fringe_locks(body, brow_top, rig, cfg, name):
    rnd = random.Random(cfg.get("seed", 5))
    hb = rig.data.bones["head"]
    head_c = hb.head_local.lerp(hb.tail_local, 0.45)
    bmb = bmesh.new(); bmb.from_mesh(body.data); bmb.transform(body.matrix_world)
    dl = bmb.verts.layers.deform.active
    bi = body.vertex_groups["body"].index if "body" in body.vertex_groups else None
    kill = [f for f in bmb.faces if f.calc_center_median().z < 1.50 or (bi is not None and dl is not None and not all(bi in v[dl] for v in f.verts))]
    bmesh.ops.delete(bmb, geom=kill, context="FACES"); bmb.normal_update()
    tree = BVHTree.FromBMesh(bmb)

    def surf(x, z):
        hit = tree.ray_cast(Vector((x, head_c.y + 0.3, z)), Vector((0, -1, 0)))
        if hit[0] is None:
            loc, n, _, _ = tree.find_nearest(Vector((x, head_c.y + 0.09, z)))
            return loc, n
        return hit[0], hit[1]

    hl = cfg.get("hairline_z", 1.656); segs = cfg.get("segs", 5)
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    ncard = 0; tips = []; nl = len(cfg["locks"])
    for li, (cx, ang, lw) in enumerate(cfg["locks"]):
        nc = rnd.randint(*cfg.get("cards", (6, 10)))
        sgn = 1 if cx > 0 else -1
        lock_dz = rnd.uniform(0.0, 0.0015)                   # 每束髮尾高度略不同（看得出一束一束）
        for k in range(nc):
            o = ((k + 0.5) / nc - 0.5) * lw + rnd.uniform(-0.0012, 0.0012)
            zr = hl + rnd.uniform(-0.003, 0.005)
            cross = rnd.random() < cfg.get("cross", 0.2)
            # 髮尾：以髮束中心為準往內收一點（conv）；交叉的髮尾偏到隔壁髮束那邊
            xt = cx + o * (1 - cfg.get("conv", 0.3))
            if cross:
                xt += rnd.choice((-1, 1)) * rnd.uniform(0.004, 0.007)
            # 髮束中間的髮尾最長、兩邊略短（一束一束的尖），但都在眉毛上緣上方 tip_above 內
            zt = brow_top(xt) + lock_dz + rnd.uniform(*cfg.get("tip_above", (0.0, 0.004))) + cfg.get("edge_up", 0.0) * min(1.0, (2 * abs(o) / lw)) ** 2
            # 髮根：依髮束角度往內移（髮尾位置不變，兩側髮束往外偏 ang 度）
            xr = cx + o - sgn * math.tan(math.radians(ang)) * (zr - zt)
            layer = rnd.uniform(*cfg.get("layer", (0.0, 0.003))) + (0.0025 if cross else 0.0) + (li % 2) * cfg.get("lock_layer", 0.0)
            W0 = rnd.uniform(*cfg.get("root_w", (0.006, 0.009))); W1 = rnd.uniform(*cfg.get("tip_w", (0.001, 0.002)))
            pts = []; nors = []
            for i in range(segs + 1):
                t = i / segs
                # 前段比較直往下、後段才偏（自然垂下）
                x = xr + (xt - xr) * t
                z = zr + (zt - zr) * t
                s, n = surf(x, z)
                off = cfg.get("off_root", 0.006) * (1 - t) + cfg.get("off_tip", 0.002) * t \
                    + cfg.get("bulge", 0.003) * math.sin(math.pi * min(1.0, t * 1.15)) + layer * (1 - 0.5 * t)
                pts.append(s + n * off); nors.append(n)
            tips.append(zt)
            u0 = rnd.choice((0.0, 0.5)); rows = []
            us0, us1 = cfg.get("u_span", (0.0, 0.5))          # 只用貼圖每束髮中間比較密的部分 → 髮片看起來滿、不透額頭
            for i, (pp, nn) in enumerate(zip(pts, nors)):
                t = i / segs
                d = (pts[min(i + 1, segs)] - pts[max(i - 1, 0)]).normalized()
                side = nn.cross(d).normalized()
                w = W1 + (W0 - W1) * (1 - t) ** cfg.get("taper_pow", 0.8)
                rows.append((bm.verts.new(pp - side * w / 2), bm.verts.new(pp + side * w / 2), 1 - t * (1 - cfg.get("v_tip", 0.45))))
            for i in range(segs):
                a0, a1, v0 = rows[i]; b0, b1, v1 = rows[i + 1]
                fq = bm.faces.new((a0, a1, b1, b0))
                for lp, uv in zip(fq.loops, ((u0 + us0, v0), (u0 + us1, v0), (u0 + us1, v1), (u0 + us0, v1))):
                    lp[uvl].uv = uv
            ncard += 1
    bmb.free()
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    for pl in me.polygons:
        pl.use_smooth = True
    me.materials.append(bpy.data.materials.get("HAIRGEN") or bpy.data.materials.new("HAIRGEN"))
    g = ob.vertex_groups.new(name="head"); g.add(list(range(len(me.vertices))), 1.0, "REPLACE")
    ob.parent = rig
    m = ob.modifiers.new("Armature", "ARMATURE"); m.object = rig
    print("瀏海（髮束）：%d 束、%d 片、三角形 %d" % (nl, ncard, len(me.polygons) * 2))
    return ob


# ---------------------------------------------------------------------------
# 臉部循環 r03（主角 01）：瀏海改成 7～8 束「尖髮束」，取代 r02 的 4 束直條（鍋蓋頭）。
# 每束＝幾張髮片疊起來（主片全寬＋前後各一張窄一點的），髮根寬 8～15 mm → 髮尾 1～2 mm，全部收到同一個尖點；
# 束與束之間（髮根處）留 2～4 mm 縫看得到額頭；每束各自偏 ±10～20°（從分線往外梳）；
# 髮尾高度：眉毛上緣往上 0～10 mm，中間短、兩側長，最外側可斜斜蓋過一點眉尾。
# cfg["bundles"]＝[(髮根中心 x, 髮根寬, 偏角°（+＝髮尾往 +x）, 髮尾在眉上緣上方 m)]
def grow_fringe_bundles(body, brow_top, rig, cfg, name):
    rnd = random.Random(cfg.get("seed", 5))
    hb = rig.data.bones["head"]
    head_c = hb.head_local.lerp(hb.tail_local, 0.45)
    bmb = bmesh.new(); bmb.from_mesh(body.data); bmb.transform(body.matrix_world)
    dl = bmb.verts.layers.deform.active
    bi = body.vertex_groups["body"].index if "body" in body.vertex_groups else None
    kill = [f for f in bmb.faces if f.calc_center_median().z < 1.50 or (bi is not None and dl is not None and not all(bi in v[dl] for v in f.verts))]
    bmesh.ops.delete(bmb, geom=kill, context="FACES"); bmb.normal_update()
    tree = BVHTree.FromBMesh(bmb)

    def surf(x, z):
        hit = tree.ray_cast(Vector((x, head_c.y + 0.3, z)), Vector((0, -1, 0)))
        if hit[0] is None:
            loc, n, _, _ = tree.find_nearest(Vector((x, head_c.y + 0.09, z)))
            return loc, n
        return hit[0], hit[1]

    hl = cfg.get("hairline_z", 1.656); segs = cfg.get("segs", 6)
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    ncard = 0
    B = sorted(cfg["bundles"], key=lambda b: b[0])
    for i in range(len(B) - 1):
        g = (B[i + 1][0] - B[i + 1][1] / 2) - (B[i][0] + B[i][1] / 2)
        print("瀏海 束 %d～%d 髮根縫 %.1f mm" % (i, i + 1, g * 1000))
    us0, us1 = cfg.get("u_span", (0.10, 0.40))
    for li, (xr, W, ang, above) in enumerate(B):
        zr = hl + rnd.uniform(-0.002, 0.003)
        ta = math.tan(math.radians(ang))
        zt = brow_top(xr) + above
        for _ in range(3):                                   # 髮尾 x 跟高度互相影響 → 疊代幾次
            xt = xr + ta * (zr - zt)
            zt = brow_top(xt) + above
        # 這束的髮片：(髮根 x 偏移／W, 寬度比例, 前後層 m, 髮尾高一點 m)
        cards = [(0.0, 1.0, 0.0, 0.0),
                 (rnd.uniform(-0.28, -0.18), rnd.uniform(0.55, 0.7), cfg.get("front_layer", 0.0012), rnd.uniform(0.001, 0.003)),
                 (rnd.uniform(0.18, 0.28), rnd.uniform(0.55, 0.7), cfg.get("front_layer", 0.0012) * 0.6, rnd.uniform(0.0015, 0.0035)),
                 (rnd.uniform(-0.1, 0.1), rnd.uniform(0.75, 0.9), -cfg.get("back_layer", 0.0008), rnd.uniform(0.0, 0.001))]
        for (ox, ws, lay, dz) in cards:
            x0 = xr + ox * W; z0 = zr + rnd.uniform(-0.001, 0.002)
            x1 = xt + ox * W * 0.08; z1 = zt + dz
            W0 = W * ws; W1 = rnd.uniform(*cfg.get("tip_w", (0.001, 0.002)))
            pts = []; nors = []
            for k in range(segs + 1):
                t = k / segs
                tc = t ** cfg.get("sweep_pow", 1.35)          # 髮根先往下、後段才往外偏（自然的弧）
                x = x0 + (x1 - x0) * tc
                z = z0 + (z1 - z0) * t
                s, n = surf(x, z)
                off = cfg.get("off_root", 0.008) * (1 - t) + cfg.get("off_tip", 0.0022) * t \
                    + cfg.get("bulge", 0.004) * math.sin(math.pi * min(1.0, t * 1.15)) + lay * (1 - 0.6 * t)
                pts.append(s + n * off); nors.append(n)
            u0 = rnd.choice((0.0, 0.5)); rows = []
            for k, (pp, nn) in enumerate(zip(pts, nors)):
                t = k / segs
                d = (pts[min(k + 1, segs)] - pts[max(k - 1, 0)]).normalized()
                side = nn.cross(d).normalized()
                w = W1 + (W0 - W1) * (1 - t) ** cfg.get("taper_pow", 0.8)
                rows.append((bm.verts.new(pp - side * w / 2), bm.verts.new(pp + side * w / 2), 1 - t * (1 - cfg.get("v_tip", 0.75))))
            for k in range(segs):
                a0, a1, v0 = rows[k]; b0, b1, v1 = rows[k + 1]
                fq = bm.faces.new((a0, b0, b1, a1))                 # 法線朝外
                for lp, uv in zip(fq.loops, ((u0 + us0, v0), (u0 + us0, v1), (u0 + us1, v1), (u0 + us1, v0))):
                    lp[uvl].uv = uv
            ncard += 1
        print("瀏海 束 %d：髮根 x=%.1f mm 寬 %.1f mm、偏 %+.0f°、髮尾 x=%.1f mm、眉上緣上方 %.1f mm"
              % (li, xr * 1000, W * 1000, ang, xt * 1000, above * 1000))
    bmb.free()
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    for pl in me.polygons:
        pl.use_smooth = True
    me.materials.append(bpy.data.materials.get("HAIRGEN") or bpy.data.materials.new("HAIRGEN"))
    g = ob.vertex_groups.new(name="head"); g.add(list(range(len(me.vertices))), 1.0, "REPLACE")
    ob.parent = rig
    m = ob.modifiers.new("Armature", "ARMATURE"); m.object = rig
    print("瀏海（尖髮束）：%d 束、%d 片、三角形 %d" % (len(B), ncard, len(me.polygons) * 2))
    return ob


# ---------------------------------------------------------------------------
# 臉部循環 r04（主角 01）：瀏海改成兩層、20～24 束細碎髮束（取代 r03 的 8 束實心尖三角）。
#   後層 back：n 束、髮根寬 root_w、互相重疊 overlap（把額頭整片蓋住）；幾何尖端仍留 tip_w 寬，
#              UV 用到貼圖 v_tip（髮絲尾端透明的那段）→ 尾端是一根根髮絲收尖的參差邊，不是一條直線。
#   前層 front：n 束、髮根寬 root_w、幾何尖端 tip_w，UV 用到整根髮束（v 1 → v_tip≈0.03）＝靠貼圖的透明漸層收到 < 1 mm。
#   整體往分線的反方向偏 lean 度（分線在 part_x，偏角色右；瀏海往角色左 -x 梳）；髮根先往下、後段才偏（sweep_pow）。
#   髮尾高度：眉毛上緣上方 above=(min, max)；有 brow_touch 束（髮尾落在眉頭 |x|∈brow_x 的）碰到／稍微壓過眉頭（touch_above）。
def grow_fringe_layers(body, brow_top, rig, cfg, name):
    rnd = random.Random(cfg.get("seed", 9))
    hb = rig.data.bones["head"]
    head_c = hb.head_local.lerp(hb.tail_local, 0.45)
    bmb = bmesh.new(); bmb.from_mesh(body.data); bmb.transform(body.matrix_world)
    dl = bmb.verts.layers.deform.active
    bi = body.vertex_groups["body"].index if "body" in body.vertex_groups else None
    kill = [f for f in bmb.faces if f.calc_center_median().z < 1.50 or (bi is not None and dl is not None and not all(bi in v[dl] for v in f.verts))]
    bmesh.ops.delete(bmb, geom=kill, context="FACES"); bmb.normal_update()
    tree = BVHTree.FromBMesh(bmb)

    def surf(x, z):
        hit = tree.ray_cast(Vector((x, head_c.y + 0.3, z)), Vector((0, -1, 0)))
        if hit[0] is None:
            loc, n, _, _ = tree.find_nearest(Vector((x, head_c.y + 0.09, z)))
            return loc, n
        return hit[0], hit[1]

    hl = cfg.get("hairline_z", 1.656); segs = cfg.get("segs", 6)
    lean = cfg.get("lean", 15.0); bx0, bx1 = cfg.get("brow_x", (0.012, 0.026))
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    ncard = 0; tips = []
    touch_left = cfg.get("brow_touch", 4)
    for lname in ("back", "front"):
        L = cfg[lname]
        n = L["n"]; ws = [rnd.uniform(*L["root_w"]) for _ in range(n)]
        sp = sum(ws) / n * (1 - L.get("overlap", 0.0)) if L.get("overlap") is not None else (L["x"][1] - L["x"][0]) / (n - 1)
        xs = [L["x"][0] + sp * i for i in range(n)] if L.get("overlap") is not None else [L["x"][0] + (L["x"][1] - L["x"][0]) * i / (n - 1) for i in range(n)]
        xs = [x + rnd.uniform(-1, 1) * L.get("x_jit", 0.0) for x in xs]
        if L.get("overlap") is not None:
            print("瀏海 %s 層：%d 束、髮根間距 %.1f mm、平均寬 %.1f mm、重疊 %.0f%%、髮根範圍 x %.1f～%.1f mm"
                  % (lname, n, sp * 1000, sum(ws) / n * 1000, (1 - sp / (sum(ws) / n)) * 100, (xs[0] - ws[0] / 2) * 1000, (xs[-1] + ws[-1] / 2) * 1000))
        us0, us1 = L.get("u_span", (0.03, 0.47))
        for li, (xr, W) in enumerate(zip(xs, ws)):
            ang = -(lean + rnd.uniform(-1, 1) * cfg.get("lean_jit", 3.0))   # 往 -x（分線反方向）
            zr = hl + rnd.uniform(-0.002, 0.003) + L.get("root_dz", 0.0)
            ta = math.tan(math.radians(ang))
            ab = rnd.uniform(*L["above"])
            zt = brow_top(xr) + ab
            for _ in range(3):
                xt = xr + ta * (zr - zt)
                zt = brow_top(xt) + ab
            if L.get("touch", False) and touch_left > 0 and bx0 < abs(xt) < bx1:
                ab = rnd.uniform(*cfg.get("touch_above", (-0.0012, 0.0)))
                touch_left -= 1
                for _ in range(3):
                    zt = brow_top(xt) + ab; xt = xr + ta * (zr - zt)
                zt = brow_top(xt) + ab
            # r07：眉峰正上方的髮束（髮尾 x 落在 peak_clear 範圍）：髮尾往上收 up、至少停在「實際畫的眉形（微弧）上緣」上方 gap；寬度 ×w
            Wl = W; pcl = cfg.get("peak_clear"); arch_top = cfg.get("_arch_top")
            if pcl and arch_top:
                zone = pcl["R"] if xt > 0 else pcl["L"]
                if zone[0] <= abs(xt) <= zone[1]:
                    zt0 = zt; zt = zt + pcl["up"]
                    for _ in range(3):
                        xt = xr + ta * (zr - zt)
                        zt = max(zt, arch_top(xt) + pcl["gap"])
                    ab = zt - brow_top(xt); Wl = W * pcl["w"]
                    print("瀏海 %s %d 在眉峰上方：髮尾往上 %.1f mm、離眉峰形上緣 %.1f mm、寬 %.1f → %.1f mm"
                          % (lname, li, (zt - zt0) * 1000, (zt - arch_top(xt)) * 1000, W * 1000, Wl * 1000))
            tips.append((lname, xt, ab))
            # 每束的髮片：(髮根 x 偏移／W, 寬度比例, 前後層 m, 髮尾高一點 m, 髮尾 x 偏移 m)
            cards = [(0.0, 1.0, 0.0, 0.0, 0.0)]
            for _ in range(L.get("extra", 1)):
                cards.append((rnd.uniform(-0.3, 0.3), rnd.uniform(0.55, 0.8), rnd.uniform(0.0004, 0.0010), rnd.uniform(0.0005, 0.003), rnd.uniform(-0.002, 0.002)))
            for (ox, wsc, lay, dz, dxt) in cards:
                x0 = xr + ox * Wl; z0 = zr + rnd.uniform(-0.001, 0.002)
                x1 = xt + ox * Wl * 0.15 + dxt; z1 = zt + dz
                W0 = Wl * wsc; W1 = rnd.uniform(*L["tip_w"]) * (0.7 + 0.3 * wsc)
                pts = []; nors = []
                for k in range(segs + 1):
                    t = k / segs
                    tc = t ** cfg.get("sweep_pow", 1.35)
                    x = x0 + (x1 - x0) * tc
                    z = z0 + (z1 - z0) * t
                    s, nn = surf(x, z)
                    off = cfg.get("off_root", 0.008) * (1 - t) + cfg.get("off_tip", 0.0022) * t \
                        + cfg.get("bulge", 0.004) * math.sin(math.pi * min(1.0, t * 1.15)) + (L.get("layer", 0.0) + lay) * (1 - 0.5 * t)
                    pts.append(s + nn * off); nors.append(nn)
                u0 = rnd.choice((0.0, 0.5)); rows = []
                for k, (pp, nn) in enumerate(zip(pts, nors)):
                    t = k / segs
                    d = (pts[min(k + 1, segs)] - pts[max(k - 1, 0)]).normalized()
                    side = nn.cross(d).normalized()
                    w = W1 + (W0 - W1) * (1 - t) ** cfg.get("taper_pow", 0.8)
                    rows.append((bm.verts.new(pp - side * w / 2), bm.verts.new(pp + side * w / 2), 1 - t * (1 - L.get("v_tip", 0.05))))
                # UV 的 u 範圍跟著貼圖裡髮束的收攏走（髮根 u_span → 髮尾 u_tip）：髮片內部是密的髮絲，
                # 只有髮尾那段（貼圖 v 小）是一根根收尖的透明漸層 → 不會一片片透出額頭，也不是實心三角
                ut0, ut1 = L.get("u_tip", (us0, us1))
                def _u(t, a, b): return a + (b - a) * t
                for k in range(segs):
                    a0, a1, v0 = rows[k]; b0, b1, v1 = rows[k + 1]
                    ta_, tb_ = k / segs, (k + 1) / segs
                    fq = bm.faces.new((a0, b0, b1, a1))                 # 法線朝外
                    for lp, uv in zip(fq.loops, ((u0 + _u(ta_, us0, ut0), v0), (u0 + _u(tb_, us0, ut0), v1), (u0 + _u(tb_, us1, ut1), v1), (u0 + _u(ta_, us1, ut1), v0))):
                        lp[uvl].uv = uv
                ncard += 1
            print("瀏海 %s %d：髮根 x=%.1f 寬 %.1f mm、偏 %+.0f°、髮尾 x=%.1f mm、眉上緣上方 %.1f mm"
                  % (lname, li, xr * 1000, W * 1000, ang, xt * 1000, ab * 1000))
    bmb.free()
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    for pl in me.polygons:
        pl.use_smooth = True
    me.materials.append(bpy.data.materials.get("HAIRGEN") or bpy.data.materials.new("HAIRGEN"))
    g = ob.vertex_groups.new(name="head"); g.add(list(range(len(me.vertices))), 1.0, "REPLACE")
    ob.parent = rig
    m = ob.modifiers.new("Armature", "ARMATURE"); m.object = rig
    nt = cfg.get("brow_touch", 4) - touch_left
    print("瀏海（兩層）：%d 束、%d 片、三角形 %d；壓過眉頭 %d 束；幾何髮尾在眉上緣上方 %.1f～%.1f mm"
          % (len(tips), ncard, len(me.polygons) * 2, nt, min(t[2] for t in tips) * 1000, max(t[2] for t in tips) * 1000))
    return ob



def grow_patch_cards(body, rig, cfg, name):
    """臉部循環 r07：補髮片蓋住露出來的頭皮（例：畫面右邊＝角色左太陽穴那塊灰色禿塊）。
    cfg["cards"]＝[(髮根 x, 髮根 z, 髮尾 x, 髮尾 z, 寬)]（正面看的位置；從正前方打射線貼到皮膚，再沿法線離開 off_root → off_tip）；
    每片另外加 extra 張窄一點的疊片（錯開一點），UV 跟瀏海後層一樣（髮片內部是密的髮絲，只有髮尾透明漸層）。材質 HAIRGEN、權重 head。"""
    rnd = random.Random(cfg.get("seed", 13))
    hb = rig.data.bones["head"]
    head_c = hb.head_local.lerp(hb.tail_local, 0.45)
    bmb = bmesh.new(); bmb.from_mesh(body.data); bmb.transform(body.matrix_world)
    dl = bmb.verts.layers.deform.active
    bi = body.vertex_groups["body"].index if "body" in body.vertex_groups else None
    kill = [f for f in bmb.faces if f.calc_center_median().z < 1.50 or (bi is not None and dl is not None and not all(bi in v[dl] for v in f.verts))]
    bmesh.ops.delete(bmb, geom=kill, context="FACES"); bmb.normal_update()
    tree = BVHTree.FromBMesh(bmb)

    def surf(x, z):
        hit = tree.ray_cast(Vector((x, head_c.y + 0.3, z)), Vector((0, -1, 0)))
        if hit[0] is None:
            loc, n, _, _ = tree.find_nearest(Vector((x, head_c.y + 0.09, z)))
            return loc, n
        return hit[0], hit[1]

    segs = cfg.get("segs", 5)
    us0, us1 = cfg.get("u_span", (0.05, 0.45)); ut0, ut1 = cfg.get("u_tip", (0.13, 0.37))
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap"); nc = 0
    for (xr, zr, xt, zt, W) in cfg["cards"]:
        layers = [(0.0, 1.0, 0.0, 0.0)] + [(rnd.uniform(-0.35, 0.35), rnd.uniform(0.55, 0.8), rnd.uniform(0.0006, 0.0012), rnd.uniform(0.002, 0.006)) for _ in range(cfg.get("extra", 1))]
        for (ox, wsc, lay, dz) in layers:
            pts = []; nors = []
            for k in range(segs + 1):
                t = k / segs
                x = xr + ox * W + (xt - xr + ox * W * -0.6) * t
                z = zr + (zt + dz - zr) * t
                p_, nn = surf(x, z)
                off = cfg.get("off_root", 0.0045) * (1 - t) + cfg.get("off_tip", 0.003) * t + lay
                pts.append(p_ + nn * off); nors.append(nn)
            rows = []
            W0 = W * wsc; W1 = rnd.uniform(*cfg.get("tip_w", (0.003, 0.005)))
            for k, (pp, nn) in enumerate(zip(pts, nors)):
                t = k / segs
                d = (pts[min(k + 1, segs)] - pts[max(k - 1, 0)]).normalized()
                side = nn.cross(d).normalized()
                w = W1 + (W0 - W1) * (1 - t) ** cfg.get("taper_pow", 0.8)
                rows.append((bm.verts.new(pp - side * w / 2), bm.verts.new(pp + side * w / 2), 1 - t * (1 - cfg.get("v_tip", 0.25))))
            u0 = rnd.choice((0.0, 0.5))
            def _u(t, a, b): return a + (b - a) * t
            for k in range(segs):
                a0, a1, v0 = rows[k]; b0, b1, v1 = rows[k + 1]
                ta_, tb_ = k / segs, (k + 1) / segs
                fq = bm.faces.new((a0, b0, b1, a1))
                for lp, uv in zip(fq.loops, ((u0 + _u(ta_, us0, ut0), v0), (u0 + _u(tb_, us0, ut0), v1), (u0 + _u(tb_, us1, ut1), v1), (u0 + _u(ta_, us1, ut1), v0))):
                    lp[uvl].uv = uv
            nc += 1
    bm.normal_update()
    # 法線朝外（跟其他髮片一樣）：面法線跟皮膚法線反向就翻面
    for f in bm.faces:
        p_, nn = surf(f.calc_center_median().x, f.calc_center_median().z)
        if f.normal.dot(nn) < 0: f.normal_flip()
    bmb.free()
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    for pl in me.polygons:
        pl.use_smooth = True
    me.materials.append(bpy.data.materials.get("HAIRGEN") or bpy.data.materials.new("HAIRGEN"))
    g = ob.vertex_groups.new(name="head"); g.add(list(range(len(me.vertices))), 1.0, "REPLACE")
    ob.parent = rig
    m = ob.modifiers.new("Armature", "ARMATURE"); m.object = rig
    print("補髮片（%s）：%d 片、三角形 %d" % (cfg.get("label", name), nc, len(me.polygons) * 2))
    return ob
