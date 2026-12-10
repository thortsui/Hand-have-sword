# 第 3 步：配件（腰封、交叉皮帶、扣環、鏈子、魔法書、符文劍、劍鞘、袖口、胸針、靴環）
# 執行：blender -b work/01-hero_clothes.blend --python build_props.py
# 輸出：src/work/01-hero_props.blend
import bpy, bmesh, os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
from mathutils import Vector, Matrix, Quaternion
from mathutils.bvhtree import BVHTree

OUT = os.path.join(SRC, "work", "01-hero_props.blend")
NAME = "hero01"
sc = bpy.context.scene
rig = bpy.data.objects[NAME + "_rig"]
proxy = bpy.data.objects[NAME + "_proxy"]
robe = bpy.data.objects[NAME + "_robe"]
cape = bpy.data.objects[NAME + "_cape"]
boots = bpy.data.objects[NAME + "_boots"]


def bvh(ob):
    bm = bmesh.new(); bm.from_mesh(ob.data); bm.transform(ob.matrix_world)
    t = BVHTree.FromBMesh(bm); bm.free(); return t
ROBE_T = bvh(robe); CAPE_T = bvh(cape); BOOT_T = bvh(boots)


def link(name, bm, mats):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); sc.collection.objects.link(ob)
    for m in mats:
        ob.data.materials.append(bpy.data.materials.get(m) or bpy.data.materials.new(m))
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def put(bm, geom_bm, mat_index=0, matrix=Matrix.Identity(4)):
    """把一個 bmesh 零件合進 bm，並指定材質槽。"""
    tmp = bpy.data.meshes.new("tmp"); geom_bm.to_mesh(tmp); geom_bm.free()
    tmp.transform(matrix)
    for p in tmp.polygons:
        p.material_index = mat_index
    bm.from_mesh(tmp); bpy.data.meshes.remove(tmp)


def box(sx, sy, sz):
    b = bmesh.new(); bmesh.ops.create_cube(b, size=1.0)
    bmesh.ops.scale(b, vec=(sx, sy, sz), verts=b.verts); return b


def torus(R, r, seg=12, ring=6):
    b = bmesh.new()
    vs = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        row = []
        for j in range(ring):
            t = 2 * math.pi * j / ring
            row.append(b.verts.new(((R + r * math.cos(t)) * math.cos(a), (R + r * math.cos(t)) * math.sin(a), r * math.sin(t))))
        vs.append(row)
    for i in range(seg):
        for j in range(ring):
            b.faces.new((vs[i][j], vs[(i + 1) % seg][j], vs[(i + 1) % seg][(j + 1) % ring], vs[i][(j + 1) % ring]))
    return b


def cyl(r, h, seg=12, r2=None):
    b = bmesh.new()
    bmesh.ops.create_cone(b, cap_ends=True, segments=seg, radius1=r, radius2=r if r2 is None else r2, depth=h)
    return b


def band_ring(bm_out, center_fn, n, z0, z1, mat, thick=0.006, uv=None):
    """一圈皮帶（帶狀），center_fn(phi, k) 回傳 (點, 法線外)；k=0 上緣、1 下緣。"""
    b = bmesh.new()
    rows = []
    for k, zz in enumerate((z0, z1)):
        row = []
        for i in range(n):
            phi = 2 * math.pi * i / n
            p, nrm = center_fn(phi, zz)
            row.append(b.verts.new(p))
        rows.append(row)
    for i in range(n):
        b.faces.new((rows[0][i], rows[0][(i + 1) % n], rows[1][(i + 1) % n], rows[1][i]))
    b.normal_update()
    ret = bmesh.ops.solidify(b, geom=b.faces[:], thickness=thick)
    put(bm_out, b, mat)


def surface_point(tree, p, out=0.004):
    """把點貼到衣服表面外 out 公尺。"""
    loc, nor, idx, d = tree.find_nearest(p)
    return loc + nor * out, nor


# ===================== 腰封與皮帶 =====================
# 量腰圍：從外袍頂點取 z 附近的橢圓
def robe_ellipse(z, tol=0.012):
    vs = [robe.matrix_world @ v.co for v in robe.data.vertices if abs(v.co.z - z) < tol and abs(v.co.x) < 0.25]
    xs = [v.x for v in vs]; ys = [v.y for v in vs]
    return ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2)

E = robe_ellipse(0.99)
print("腰帶橢圓", E)
bm = bmesh.new()
def belt_fn(off, tilt=0.0, zc=0.99):
    def f(phi, z):
        # tilt：左邊（-X）往下
        zz = z + tilt * (-math.sin(phi))
        p = Vector((E[0] + (E[2] + off) * math.sin(phi), E[1] + (E[3] + off) * math.cos(phi), zz))
        return p, None
    return f
band_ring(bm, belt_fn(0.012), 30, 1.035, 0.965, 0)                   # 主腰封（寬）
band_ring(bm, belt_fn(0.022, tilt=0.045), 26, 0.975, 0.945, 0)       # 交叉皮帶 1（左低）
band_ring(bm, belt_fn(0.028, tilt=-0.03), 26, 0.952, 0.926, 0)       # 交叉皮帶 2（右低）
# 扣環（前方偏右）
front = Vector((E[0] + 0.035, E[1] + E[3] + 0.022, 1.0))
bk = torus(0.024, 0.0035, 4, 4)
bmesh.ops.scale(bk, vec=(1.0, 1.0, 0.8), verts=bk.verts)
put(bm, bk, 1, Matrix.Translation(front + Vector((0, 0.006, 0))) @ Matrix.Rotation(math.radians(90), 4, "X") @ Matrix.Rotation(math.radians(45), 4, "Z"))
pin_ = box(0.004, 0.004, 0.03); put(bm, pin_, 1, Matrix.Translation(front + Vector((0, 0.009, 0))))
# 交叉皮帶的圓扣（左前）
for px, pz in ((-0.07, 0.95), (0.09, 0.945)):
    p = Vector((E[0] + px, 0, pz)); p.y = E[1] + (E[3] + 0.03) * math.sqrt(max(0.0, 1 - (px / (E[2] + 0.03)) ** 2))
    r = torus(0.014, 0.003, 10, 4)
    put(bm, r, 1, Matrix.Translation(p + Vector((0, 0.005, 0))) @ Matrix.Rotation(math.radians(90), 4, "X"))
# 鏈子：從左前腰帶垂到書（懸鏈線）
book_c = Vector((-0.215, 0.075, 0.80))
a = Vector((-0.10, E[1] + E[3] + 0.03, 0.955)); b_ = book_c + Vector((0.035, 0.04, 0.07))
links = 13
for i in range(links):
    t = (i + 0.5) / links
    p = a.lerp(b_, t); p.z -= 0.06 * math.sin(math.pi * t)
    nxt = a.lerp(b_, min(1, t + 0.05)); nxt.z -= 0.06 * math.sin(math.pi * min(1, t + 0.05))
    d = (nxt - p).normalized()
    rot = d.to_track_quat("X", "Z").to_matrix().to_4x4()
    lk = torus(0.007, 0.0016, 8, 4); bmesh.ops.scale(lk, vec=(1.5, 1, 1), verts=lk.verts)
    put(bm, lk, 1, Matrix.Translation(p) @ rot @ Matrix.Rotation(math.radians(90 * (i % 2)), 4, "X"))
belt = link(NAME + "_belt", bm, ["M_leather_belt", "M_gold"])

# ===================== 魔法書（左腰）=====================
bm = bmesh.new()
W, H, T = 0.125, 0.165, 0.05
put(bm, box(T * 0.86, W * 0.96, H * 0.96), 2)                       # 書頁
for s in (-1, 1):
    put(bm, box(0.007, W, H), 0 if s < 0 else 3, Matrix.Translation((s * T / 2, 0, 0)))   # 封面（-X 外側為正面）
put(bm, box(T, 0.010, H), 0, Matrix.Translation((0, -W / 2, 0)))     # 書背
for sy in (-1, 1):                                                     # 金屬包角
    for sz in (-1, 1):
        c = box(T + 0.006, 0.026, 0.026)
        put(bm, c, 1, Matrix.Translation((0, sy * (W / 2 - 0.010), sz * (H / 2 - 0.010))))
put(bm, box(T + 0.008, 0.03, 0.022), 1, Matrix.Translation((0, W / 2 - 0.004, 0)))  # 扣片
ring = torus(0.011, 0.0025, 10, 4)
put(bm, ring, 1, Matrix.Translation((0.0, W / 2 - 0.01, H / 2 + 0.008)) @ Matrix.Rotation(math.radians(90), 4, "Y"))
book = link(NAME + "_book", bm, ["M_book_cover", "M_gold", "M_book_pages", "M_book_back"])
book.rotation_euler = (math.radians(4), math.radians(-6), math.radians(-38))
book.location = book_c
# 用 UV 層（確保存在）
if not book.data.uv_layers:
    book.data.uv_layers.new(name="UVMap")
    for poly in book.data.polygons:
        for li in poly.loop_indices:
            v = book.data.vertices[book.data.loops[li].vertex_index].co
            book.data.uv_layers.active.data[li].uv = (0.5 - v.y / W, 0.5 + v.z / H)

# ===================== 符文劍與劍鞘（左腰，斜掛）=====================
hilt_top = Vector((-0.16, 0.20, 1.13))
tip = Vector((-0.27, -0.06, 0.33))
axis = (tip - hilt_top).normalized()
rot = axis.to_track_quat("-Z", "Y").to_matrix().to_4x4()    # 局部 -Z = 劍尖方向
GRIP, GUARD = 0.17, 0.02
BLADE = 0.80
bm = bmesh.new()
put(bm, cyl(0.016, 0.02, 10), 1, Matrix.Translation((0, 0, -0.01)))                  # 柄頭
put(bm, cyl(0.013, GRIP, 10, 0.012), 0, Matrix.Translation((0, 0, -0.02 - GRIP / 2)))  # 握柄
for k in range(6):
    put(bm, torus(0.0135, 0.0022, 10, 4), 0, Matrix.Translation((0, 0, -0.04 - k * 0.022)))
g = box(0.20, 0.024, 0.022); put(bm, g, 1, Matrix.Translation((0, 0, -0.02 - GRIP - 0.011)))  # 護手
for sx in (-1, 1):
    put(bm, cyl(0.012, 0.016, 6, 0.004), 1, Matrix.Translation((sx * 0.105, 0, -0.02 - GRIP - 0.011)) @ Matrix.Rotation(math.radians(90 * sx), 4, "Y"))
# 劍身：菱形斷面，往尖端收
bb = bmesh.new()
z0 = -0.02 - GRIP - GUARD
secs = [(0.0, 0.026), (0.6, 0.023), (0.9, 0.016), (1.0, 0.0005)]
rings = []
for t, w in secs:
    z = z0 - BLADE * t
    th = max(0.0008, w * 0.17)
    rings.append([bb.verts.new((w, 0, z)), bb.verts.new((0, th, z)), bb.verts.new((-w, 0, z)), bb.verts.new((0, -th, z))])
uvl = bb.loops.layers.uv.new("UVMap")
for i in range(len(rings) - 1):
    for k in range(4):
        f = bb.faces.new((rings[i][k], rings[i][(k + 1) % 4], rings[i + 1][(k + 1) % 4], rings[i + 1][k]))
for f in bb.faces:
    for lp in f.loops:
        v = lp.vert.co
        lp[uvl].uv = ((v.z - z0) / -BLADE, 0.5 + v.x / 0.06)
bb.faces.new(rings[0])
put(bm, bb, 2)
sword = link(NAME + "_sword", bm, ["M_sword_grip", "M_gold", "M_sword_blade"])
sword.matrix_world = Matrix.Translation(hilt_top) @ rot

# 劍鞘
bm = bmesh.new()
L = BLADE + 0.02
sb = cyl(0.03, L, 12, 0.018); bmesh.ops.scale(sb, vec=(1.0, 0.45, 1.0), verts=sb.verts)
put(bm, sb, 0, Matrix.Translation((0, 0, z0 - L / 2 + 0.01)))
for zz, hh in ((z0 - 0.02, 0.05), (z0 - 0.30, 0.025), (z0 - L + 0.05, 0.08)):
    m = cyl(0.033 if zz > z0 - 0.5 else 0.023, hh, 12, None); bmesh.ops.scale(m, vec=(1.0, 0.48, 1.0), verts=m.verts)
    put(bm, m, 1, Matrix.Translation((0, 0, zz)))
put(bm, cyl(0.02, 0.05, 8, 0.001), 1, Matrix.Translation((0, 0, z0 - L - 0.02)))
scab = link(NAME + "_scabbard", bm, ["M_leather_scabbard", "M_gold"])
scab.matrix_world = Matrix.Translation(hilt_top) @ rot

# ===================== 袖口（藍底金邊）＋ 內襯袖口（米白）=====================
bm = bmesh.new()
for side in ("l", "r"):
    h = rig.data.bones["lowerarm_" + side].head_local; t = rig.data.bones["lowerarm_" + side].tail_local
    d = (t - h)
    # 前臂半徑：量代理網格
    pts = [v.co for v in proxy.data.vertices if 0.75 < (v.co - h).dot(d) / d.length_squared < 0.95 and ((v.co - h) - d * ((v.co - h).dot(d) / d.length_squared)).length < 0.07]
    rr = sum(((p - h) - d * ((p - h).dot(d) / d.length_squared)).length for p in pts) / max(1, len(pts))
    q = d.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
    c1 = h + d * 0.80
    cuff = cyl(rr + 0.028, d.length * 0.17, 16, rr + 0.034)
    put(bm, cuff, 0, Matrix.Translation(c1) @ q)
    for f_ in (0.715, 0.885):
        put(bm, torus(rr + 0.031 + (f_ - 0.7) * 0.03, 0.0035, 16, 4), 1, Matrix.Translation(h + d * f_) @ q)
    inner = cyl(rr + 0.012, d.length * 0.06, 14)
    put(bm, inner, 2, Matrix.Translation(h + d * 0.93) @ q)
cuffs = link(NAME + "_cuffs", bm, ["M_cuff", "M_gold", "M_shirt"])

# ===================== 胸針（披風扣，右胸）=====================
bm = bmesh.new()
p0 = Vector((0.085, 0.16, 1.37))
p, nrm = surface_point(CAPE_T, p0, 0.004)
q = nrm.to_track_quat("Z", "Y").to_matrix().to_4x4()
put(bm, cyl(0.026, 0.008, 16), 0, Matrix.Translation(p) @ q)
put(bm, torus(0.028, 0.0035, 16, 4), 0, Matrix.Translation(p) @ q)
put(bm, torus(0.016, 0.003, 10, 4), 0, Matrix.Translation(p + nrm * 0.004 + Vector((-0.03, 0, -0.006))) @ q)
brooch = link(NAME + "_brooch", bm, ["M_gold"])

# ===================== 靴子金屬環 =====================
bm = bmesh.new()
for sx in (-1, 1):
    # 靴口下方一圈
    vs = [v.co for v in boots.data.vertices if abs(v.co.z - 0.42) < 0.02 and v.co.x * sx > 0]
    cx = sum(v.x for v in vs) / len(vs); cy = sum(v.y for v in vs) / len(vs)
    rx = (max(v.x for v in vs) - min(v.x for v in vs)) / 2 + 0.004
    ry = (max(v.y for v in vs) - min(v.y for v in vs)) / 2 + 0.004
    t = torus(1.0, 0.012, 14, 4); bmesh.ops.scale(t, vec=(rx, ry, 0.45), verts=t.verts)
    put(bm, t, 0, Matrix.Translation((cx, cy, 0.415)))
    # 腳踝綁帶（斜）
    vs = [v.co for v in boots.data.vertices if abs(v.co.z - 0.09) < 0.02 and v.co.x * sx > 0]
    cx = sum(v.x for v in vs) / len(vs); cy = sum(v.y for v in vs) / len(vs)
    rx = (max(v.x for v in vs) - min(v.x for v in vs)) / 2 + 0.006
    ry = (max(v.y for v in vs) - min(v.y for v in vs)) / 2 + 0.006
    t = torus(1.0, 0.016, 14, 4); bmesh.ops.scale(t, vec=(rx, ry, 0.3), verts=t.verts)
    put(bm, t, 2, Matrix.Translation((cx, cy, 0.085)) @ Matrix.Rotation(math.radians(-18), 4, "X"))
    put(bm, torus(0.016, 0.004, 10, 4), 0, Matrix.Translation((cx + sx * (rx + 0.004), cy - 0.01, 0.08)) @ Matrix.Rotation(math.radians(90), 4, "Y"))
    # 靴口三角徽記
    put(bm, cyl(0.022, 0.006, 3), 0, Matrix.Translation((cx, cy + ry + 0.004, 0.44)) @ Matrix.Rotation(math.radians(90), 4, "X") @ Matrix.Rotation(math.radians(90), 4, "Z"))
bootfx = link(NAME + "_boot_metal", bm, ["M_gold", "M_gold", "M_leather_belt"])

for o in (belt, book, sword, scab, cuffs, brooch, bootfx):
    if not o.data.uv_layers:
        o.data.uv_layers.new(name="UVMap")
    print("配件", o.name, "三角形", tri_count(o))
save(OUT)
print("DONE", OUT)
