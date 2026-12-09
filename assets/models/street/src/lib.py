# 商店街建模共用函式庫（Blender 4.2 無頭執行時由 build_street.py 匯入）
# 所有建模座標都用 three.js 座標（X 沿街、Y 朝上、Z 朝南），建網格時才換成 Blender (X, -Z, Y)。
import bpy, bmesh, math, os, random
from mathutils import Matrix, Vector, Euler

HERE = os.path.dirname(os.path.abspath(__file__))
C3B = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0)))     # three → blender（真旋轉，det=1）
R = random.Random(11)


def tb(p):
    """three 座標 → blender 座標"""
    return Vector((p[0], -p[2], p[1]))


def bt(p):
    """blender 座標 → three 座標"""
    return (p[0], p[2], -p[1])


# ───────────────────────── 變換堆疊 ─────────────────────────
XF = [Matrix.Identity(4)]


class xf:
    """with xf(M): 在目前變換之後再套 M（three 空間 4×4）"""
    def __init__(s, M):
        s.M = M

    def __enter__(s):
        XF.append(XF[-1] @ s.M)

    def __exit__(s, *a):
        XF.pop()


def T(x, y, z):
    return Matrix.Translation((x, y, z))


def RY(a):
    return Matrix.Rotation(a, 4, 'Y')


def RZ(a):
    return Matrix.Rotation(a, 4, 'Z')


def RX(a):
    return Matrix.Rotation(a, 4, 'X')


def W(p):
    """目前變換下的本地點 → three 世界座標"""
    return XF[-1] @ Vector(p)


# ───────────────────────── 累加器 ─────────────────────────
class Acc:
    def __init__(s):
        s.v = []
        s.f = []      # (索引 tuple, 材質名, smooth)


ACC = {}            # key：('seg', k) 或 ('obj', 名稱)
TARGET = [None]     # 目前的獨立物件名稱（None＝依 x 分段合併）
SEG_W = 40.0


class target:
    """with target('oven'): 裡面加的幾何都進獨立物件 oven"""
    def __init__(s, name):
        s.name = name

    def __enter__(s):
        TARGET.append(s.name)

    def __exit__(s, *a):
        TARGET.pop()


def _acc_for(cx):
    if TARGET[-1]:
        k = ('obj', TARGET[-1])
    else:
        k = ('seg', int(math.floor((cx + 20.0) / SEG_W)))
    a = ACC.get(k)
    if a is None:
        a = ACC[k] = Acc()
    return a


def add(pts, faces, mat, smooth=False, convex=True, world=False):
    """pts：本地點（three 空間）；faces：索引 tuple；convex＝依形心修正面朝外。
    smooth 可以是 bool 或每個面一個 bool 的 list。"""
    M = XF[-1]
    P = [Vector(p) if world else M @ Vector(p) for p in pts]
    if not P:
        return
    cen = sum(P, Vector()) / len(P)
    a = _acc_for(cen.x)
    base = len(a.v)
    a.v.extend(P)
    for i, f in enumerate(faces):
        if convex and len(f) >= 3:
            fc = sum((P[j] for j in f), Vector()) / len(f)
            n = (P[f[1]] - P[f[0]]).cross(P[f[2]] - P[f[0]])
            if n.length < 1e-12 and len(f) > 3:
                n = (P[f[2]] - P[f[0]]).cross(P[f[3]] - P[f[0]])
            if n.dot(fc - cen) < 0:
                f = tuple(reversed(f))
        sm = smooth[i] if isinstance(smooth, (list, tuple)) else smooth
        a.f.append((tuple(base + j for j in f), mat, sm))


BOX_F = [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]


def hexa(P, mat, smooth=False, skip=()):
    """skip：不輸出的面（0 底 −y、1 頂 +y、2 −z、3 +x、4 +z、5 −x；beam() 則是 0/1 兩長側、2 背、4 正、3/5 兩端）"""
    add(P, [f for i, f in enumerate(BOX_F) if i not in skip] if skip else BOX_F, mat, smooth)


def box(c, s, mat, rot=None, skip=()):
    """中心 c、尺寸 s（x,y,z）、rot＝three 尤拉 XYZ（繞中心）"""
    hx, hy, hz = s[0] / 2, s[1] / 2, s[2] / 2
    L = [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz), (-hx, -hy, hz),
         (-hx, hy, -hz), (hx, hy, -hz), (hx, hy, hz), (-hx, hy, hz)]
    L = [Vector(p) for p in L]
    if rot:
        Rm = Euler(rot, 'XYZ').to_matrix()
        L = [Rm @ p for p in L]
    c = Vector(c)
    hexa([c + p for p in L], mat, skip=skip)


def bx(x0, x1, y0, y1, z0, z1, mat, skip=()):
    if abs(x1 - x0) < 1e-5 or abs(y1 - y0) < 1e-5 or abs(z1 - z0) < 1e-5:
        return
    box(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), (abs(x1 - x0), abs(y1 - y0), abs(z1 - z0)), mat, skip=skip)


def beam(a, b, w, d, mat, up=(0, 0, 1), skip=()):
    """從 a 到 b 的方木（截面 w×d；d 沿 up 方向）"""
    a = Vector(a); b = Vector(b)
    ax = b - a
    L = ax.length
    if L < 1e-6:
        return
    ex = ax / L
    ez = Vector(up)
    ez = (ez - ex * ez.dot(ex))
    if ez.length < 1e-6:
        ez = Vector((0, 1, 0)) - ex * ex.y
    ez.normalize()
    ey = ez.cross(ex)
    P = []
    for yy in (-w / 2, w / 2):
        for (xx, zz) in ((0, -d / 2), (L, -d / 2), (L, d / 2), (0, d / 2)):
            P.append(a + ex * xx + ey * yy + ez * zz)
    hexa(P, mat, skip=skip)


def prism(pts, off, mat, smooth=False):
    """凸多邊形 pts（本地 3D 點）沿 off 擠出"""
    n = len(pts)
    off = Vector(off)
    P = [Vector(p) for p in pts] + [Vector(p) + off for p in pts]
    F = [tuple(range(n)), tuple(range(n, 2 * n))]
    for i in range(n):
        j = (i + 1) % n
        F.append((i, j, n + j, n + i))
    add(P, F, mat, smooth)


def cyl(p0, p1, r0, r1=None, n=8, mat='wood', caps=True, smooth=True, phase=0.0):
    r1 = r0 if r1 is None else r1
    p0 = Vector(p0); p1 = Vector(p1)
    ax = (p1 - p0).normalized()
    t = Vector((0, 1, 0)) if abs(ax.y) < 0.9 else Vector((1, 0, 0))
    u = ax.cross(t).normalized(); v = ax.cross(u)
    P = []; F = []; S = []
    for k in range(n):
        a = phase + 2 * math.pi * k / n
        d = u * math.cos(a) + v * math.sin(a)
        P.append(p0 + d * r0); P.append(p1 + d * r1)
    for k in range(n):
        j = (k + 1) % n
        F.append((2 * k, 2 * j, 2 * j + 1, 2 * k + 1)); S.append(smooth)
    if caps:
        b = len(P)
        for k in range(n):
            a = phase + 2 * math.pi * k / n
            d = u * math.cos(a) + v * math.sin(a)
            P.append(p0 + d * r0)
        F.append(tuple(range(b, b + n))); S.append(False)
        if r1 > 1e-6:
            b = len(P)
            for k in range(n):
                a = phase + 2 * math.pi * k / n
                d = u * math.cos(a) + v * math.sin(a)
                P.append(p1 + d * r1)
            F.append(tuple(range(b, b + n))); S.append(False)
    add(P, F, mat, S)


def sphere(c, r, mat, seg=8, rings=5, jitter=0.0, smooth=True, rnd=None):
    rnd = rnd or R
    c = Vector(c)
    if not isinstance(r, (tuple, list)):
        r = (r, r, r)
    P = [c + Vector((0, -r[1], 0))]
    for i in range(1, rings):
        th = math.pi * i / rings
        for k in range(seg):
            ph = 2 * math.pi * k / seg + (0.5 * math.pi / seg if i % 2 else 0)
            q = Vector((math.sin(th) * math.cos(ph) * r[0], -math.cos(th) * r[1], math.sin(th) * math.sin(ph) * r[2]))
            if jitter:
                q *= 1 + rnd.uniform(-jitter, jitter)
            P.append(c + q)
    P.append(c + Vector((0, r[1], 0)))
    F = []
    top = len(P) - 1
    for k in range(seg):
        F.append((0, 1 + (k + 1) % seg, 1 + k))
    for i in range(rings - 2):
        b0 = 1 + i * seg; b1 = b0 + seg
        for k in range(seg):
            j = (k + 1) % seg
            F.append((b0 + k, b0 + j, b1 + j, b1 + k))
    b0 = 1 + (rings - 2) * seg
    for k in range(seg):
        F.append((b0 + k, b0 + (k + 1) % seg, top))
    add(P, F, mat, smooth)


def wall_holes(x0, x1, y0, y1, z0, z1, holes, mat, ends=True):
    """x0..x1 × y0..y1 的牆（厚度 z0..z1），挖掉 holes=[(hx0,hx1,hy0,hy1)]。
    相鄰牆塊之間、上下樓層接縫的面不輸出（ends=False 時連牆兩端的面也不輸出）"""
    def in_hole(x, y):
        return any(h[0] < x < h[1] and h[2] < y < h[3] for h in holes)
    xs = sorted(set([x0, x1] + [min(max(h[i], x0), x1) for h in holes for i in (0, 1)]))
    for xa, xb in zip(xs, xs[1:]):
        if xb - xa < 1e-4:
            continue
        cut = sorted((h[2], h[3]) for h in holes if h[0] <= xa + 1e-4 and h[1] >= xb - 1e-4)
        segs = []
        y = y0
        for ha, hb in cut:
            if ha > y:
                segs.append((y, min(ha, y1)))
            y = max(y, hb)
        if y < y1:
            segs.append((y, y1))
        for ya, yb in segs:
            ym = (ya + yb) / 2
            sk = []
            if ya <= y0 + 1e-4:
                sk.append(0)
            if yb >= y1 - 1e-4:
                sk.append(1)
            if not ((xa <= x0 + 1e-4 and ends) or in_hole(xa - 1e-3, ym)):
                sk.append(5)
            if not ((xb >= x1 - 1e-4 and ends) or in_hole(xb + 1e-3, ym)):
                sk.append(3)
            bx(xa, xb, ya, yb, z0, z1, mat, skip=tuple(sk))


# ───────────────────────── 材質 ─────────────────────────
TILE = dict(cobble=2.4, stonewall=2.0, plaster=2.0, darkwood=1.2, plank=1.6, slate=1.6, brick=1.4,
            iron=1.0, brass=0.6, linen=1.2, bark=1.6, leaves=1.6, dirt=3.0)
NOR = dict(cobble=1.0, stonewall=1.0, plaster=0.5, darkwood=0.8, plank=0.7, slate=1.0, brick=1.0,
           iron=0.7, brass=0.5, linen=0.5, bark=1.2, leaves=0.9, dirt=0.8)
MATS = {}       # 名稱 → dict(lib, tint, tile)


def defmat(name, lib, tint=(1, 1, 1), tile=None, **kw):
    MATS[name] = dict(lib=lib, tint=tint, tile=tile or TILE.get(lib, 2.0), **kw)


def _lin(c):
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]


_IMG = {}


def _img(lib, suf, texdir):
    k = (lib, suf)
    im = _IMG.get(k)
    if im is None:
        im = bpy.data.images.load(os.path.join(texdir, f'{lib}_{suf}.jpg'), check_existing=False)
        im.name = f'{lib}_{suf}'
        im.colorspace_settings.name = 'sRGB' if suf == 'col' else 'Non-Color'
        _IMG[k] = im
    return im


def _gltf_group():
    name = 'glTF Material Output'
    ng = bpy.data.node_groups.get(name)
    if ng:
        return ng
    ng = bpy.data.node_groups.new(name, 'ShaderNodeTree')
    ng.interface.new_socket('Occlusion', in_out='INPUT', socket_type='NodeSocketFloat')
    ng.interface.new_socket('Thickness', in_out='INPUT', socket_type='NodeSocketFloat')
    ng.nodes.new('NodeGroupInput')
    return ng


def build_mat(name, texdir):
    d = MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear(); L = nt.links
    out = nt.nodes.new('ShaderNodeOutputMaterial'); out.location = (900, 0)
    b = nt.nodes.new('ShaderNodeBsdfPrincipled'); b.location = (550, 0)
    L.new(b.outputs['BSDF'], out.inputs['Surface'])
    if d['lib'] is None:      # 無貼圖（玻璃、發光）
        b.inputs['Base Color'].default_value = (*_lin(d['tint']), 1)
        b.inputs['Roughness'].default_value = d.get('rough', 0.5)
        b.inputs['Metallic'].default_value = d.get('metal', 0.0)
        if d.get('emit'):
            b.inputs['Emission Color'].default_value = (*_lin(d['emit']), 1)
            b.inputs['Emission Strength'].default_value = d.get('estr', 1.0)
        return m
    lib = d['lib']
    tc = nt.nodes.new('ShaderNodeTexImage'); tc.image = _img(lib, 'col', texdir); tc.location = (-500, 300)
    tn = nt.nodes.new('ShaderNodeTexImage'); tn.image = _img(lib, 'nor', texdir); tn.location = (-500, -350)
    to = nt.nodes.new('ShaderNodeTexImage'); to.image = _img(lib, 'orm', texdir); to.location = (-500, -50)
    base = tc.outputs['Color']
    if tuple(d['tint']) != (1, 1, 1):
        mt = nt.nodes.new('ShaderNodeMix'); mt.data_type = 'RGBA'; mt.blend_type = 'MULTIPLY'; mt.location = (100, 400)
        mt.inputs['Factor'].default_value = 1.0
        L.new(base, mt.inputs[6]); mt.inputs[7].default_value = (*_lin(d['tint']), 1.0)
        base = mt.outputs[2]
    L.new(base, b.inputs['Base Color'])
    nm = nt.nodes.new('ShaderNodeNormalMap'); nm.location = (250, -350)
    nm.inputs['Strength'].default_value = NOR.get(lib, 0.8)
    L.new(tn.outputs['Color'], nm.inputs['Color']); L.new(nm.outputs['Normal'], b.inputs['Normal'])
    sp = nt.nodes.new('ShaderNodeSeparateColor'); sp.location = (-150, -50)
    L.new(to.outputs['Color'], sp.inputs['Color'])
    L.new(sp.outputs['Green'], b.inputs['Roughness']); L.new(sp.outputs['Blue'], b.inputs['Metallic'])
    g = nt.nodes.new('ShaderNodeGroup'); g.node_tree = _gltf_group(); g.location = (550, -450)
    occ = next((i for i in g.inputs if i.name == 'Occlusion'), None)
    if occ is not None:
        L.new(sp.outputs['Red'], occ)
    if d.get('emit'):
        b.inputs['Emission Color'].default_value = (*_lin(d['emit']), 1)
        b.inputs['Emission Strength'].default_value = d.get('estr', 1.0)
    return m


# ───────────────────────── 建網格 ─────────────────────────
def _uv(p, n, tile):
    if abs(n.y) > 0.9:
        return (p.x / tile, p.z / tile)
    t = Vector((n.z, 0, -n.x))
    if t.length < 1e-6:
        t = Vector((1, 0, 0))
    t.normalize()
    v = n.cross(t)
    if v.y < 0:
        v = -v
    return (p.dot(t) / tile, p.dot(v) / tile)


CAM_BOX = None     # (xmin,xmax,ymin,ymax,zmin,zmax)：鏡頭可能在的範圍；看不到的面（背面、貼地底面）不輸出
STATS = {}


def _visible(P, n):
    if CAM_BOX is None:
        return True
    c = sum(P, Vector()) / len(P)
    for x0, x1, y0, y1, z0, z1 in CAM_BOX:
        best = max((px - c.x) * n.x + (py - c.y) * n.y + (pz - c.z) * n.z
                   for px in (x0, x1) for py in (y0, y1) for pz in (z0, z1))
        if best > 1e-3:
            return True
    return False


def make_mesh(name, acc, origin=(0, 0, 0), mats=None, cull=False):
    """acc 的世界座標幾何 → Blender 網格（頂點減 origin）。cull＝剔除鏡頭範圍看不到的面。回傳 mesh。"""
    org = Vector(origin)
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    BV = [bm.verts.new(tb(p - org)) for p in acc.v]
    uvl = bm.loops.layers.uv.new('UVMap')
    names = []
    for f, mn, sm in acc.f:
        if mn not in names:
            names.append(mn)
    for mn in names:
        me.materials.append(mats[mn])
    idx = {mn: i for i, mn in enumerate(names)}
    for f, mn, sm in acc.f:
        P = [acc.v[i] for i in f]
        n = (P[1] - P[0]).cross(P[2] - P[0])
        if n.length < 1e-12 and len(P) > 3:
            n = (P[2] - P[0]).cross(P[3] - P[0])
        n = n.normalized() if n.length > 1e-12 else Vector((0, 1, 0))
        st = STATS.setdefault(mn, [0, 0])
        if cull and not _visible(P, n):
            st[1] += 1
            continue
        try:
            face = bm.faces.new([BV[i] for i in f])
        except ValueError:
            continue
        st[0] += len(f) if not sm else 1
        face.material_index = idx[mn]
        face.smooth = bool(sm)
        tile = MATS[mn]['tile']
        for l, p in zip(face.loops, P):
            l[uvl].uv = _uv(p, n, tile)
    for v in [v for v in bm.verts if not v.link_faces]:
        bm.verts.remove(v)
    bm.to_mesh(me); bm.free()
    return me


def three_rot_to_blender(rx, ry, rz):
    R3 = Euler((rx, ry, rz), 'XYZ').to_matrix()
    return C3B @ R3 @ C3B.transposed()
