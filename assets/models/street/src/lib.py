# 商店街建模共用函式庫（Blender 4.2 無頭執行時由 build_street.py 匯入）
# 所有建模座標都用 three.js 座標（X 沿街、Y 朝上、Z 朝南），建網格時才換成 Blender (X, -Z, Y)。
import bpy, bmesh, math, os, random
import numpy as np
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

# ── UV 群組（2026-12-14 場景寫實修正）──────────────────────────────
# 舊做法：_uv() 每個面各自平面投影 → 同一塊石頭／木頭在轉角兩側貼圖錯位 40～87 cm（stone.md #1、furniture.md F6）。
# 新做法：每次 add()（＝一個零件）或 with uvgroup():（＝好幾個零件當成同一塊材料，例如整面牆的分段）共用一個「UV 框架」：
#   軸 A（石材＝世界 Y；木材＝零件長軸＝木紋方向）、垂直 A 的平面上把所有點做 2D 凸包，
#   側面 U＝沿凸包周長累積的弧長、V＝沿 A 的座標 → 繞過直立轉角時 U、V 都連續；
#   頂／底面從「正面」那條稜線折過去（V 接著側面往內延伸）→ 頂面和正面在前緣也連續；
#   周長接縫放在離鏡頭最遠的角（FRONT_FN 指向鏡頭那一側）；每個群組加固定亂數位移（種子＝群組編號），相鄰房子石層不會一模一樣。
#   不在凸包上的面（門窗洞內側）用面切線投影；斜面（屋頂、倒角）用舊的平面投影。
UVG = [None]        # 目前的 UV 群組編號（None＝每次 add 自己一個）
GROUPS = []         # 群組：dict(axis, front, pts(list), mats(set), F(框架快取))
PART = [0]          # 零件流水號（scene_realism dump 用）
TAGS = [None]       # 語意標籤（scene_realism dump 用；with tag('door'):）
FRONT_FN = None     # f(中心 Vector) → 朝鏡頭的水平方向；None＝(0,0,1)
GRAIN_LIBS = {'plank', 'darkwood', 'bark', 'grain_door', 'grain_furn', 'grain_log'}   # 木紋沿貼圖 V 的貼圖


def _new_group(axis=None, front=None):
    GROUPS.append(dict(axis=axis, front=front, pts=[], mats=set(), F=None))
    return len(GROUPS) - 1


class uvgroup:
    """with uvgroup(): 裡面的零件共用一個 UV 框架（整面牆的分段、一棟房子的一樓四面牆）。
    axis：None＝依材質自動（石材 Y、木材長軸）、'y'、'h'（水平長軸，橫疊圓木）、或 Vector"""
    def __init__(s, axis=None, front=None):
        s.axis, s.front = axis, front

    def __enter__(s):
        UVG.append(_new_group(s.axis, s.front))

    def __exit__(s, *a):
        UVG.pop()


class tag:
    def __init__(s, name):
        s.name = name

    def __enter__(s):
        TAGS.append(s.name)

    def __exit__(s, *a):
        TAGS.pop()


class Acc:
    def __init__(s):
        s.v = []
        s.f = []      # (索引 tuple, 材質名, smooth, 群組, 指定 UV（公尺）或 None, 零件編號, 標籤)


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


def add(pts, faces, mat, smooth=False, convex=True, world=False, uv=None, axis=None):
    """pts：本地點（three 空間）；faces：索引 tuple；convex＝依形心修正面朝外。
    smooth 可以是 bool 或每個面一個 bool 的 list。uv＝每個點的 (u,v)（公尺，會再除以材質 tile）；
    axis＝這個零件的 UV 軸（沒有 uvgroup 時才用）。"""
    M = XF[-1]
    P = [Vector(p) if world else M @ Vector(p) for p in pts]
    if not P:
        return
    cen = sum(P, Vector()) / len(P)
    a = _acc_for(cen.x)
    base = len(a.v)
    a.v.extend(P)
    gid = UVG[-1] if UVG[-1] is not None else _new_group(axis)
    g = GROUPS[gid]
    g['pts'].extend(P); g['mats'].add(mat)
    PART[0] += 1
    pid = PART[0]
    for i, f in enumerate(faces):
        if convex and len(f) >= 3:
            fc = sum((P[j] for j in f), Vector()) / len(f)
            n = (P[f[1]] - P[f[0]]).cross(P[f[2]] - P[f[0]])
            if n.length < 1e-12 and len(f) > 3:
                n = (P[f[2]] - P[f[0]]).cross(P[f[3]] - P[f[0]])
            if n.dot(fc - cen) < 0:
                f = tuple(reversed(f))
        sm = smooth[i] if isinstance(smooth, (list, tuple)) else smooth
        fuv = tuple(uv[j] for j in f) if uv is not None else None
        a.f.append((tuple(base + j for j in f), mat, sm, gid, fuv, pid, TAGS[-1]))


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


def sphere(c, r, mat, seg=8, rings=5, jitter=0.0, smooth=True, rnd=None, uv=False):
    """uv=True：經緯度展開（磚砌圓頂讓磚成一圈一圈）；預設用群組框架"""
    rnd = rnd or R
    c = Vector(c)
    if not isinstance(r, (tuple, list)):
        r = (r, r, r)
    P = [c + Vector((0, -r[1], 0))]
    rm = (r[0] + r[2]) / 2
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
    if not uv:
        add(P, F, mat, smooth, axis='planar')
        return
    # 經緯度 UV（磚一圈一圈）：每個面用自己那一圈的周長（sin θ 取面中間），頂點各自複製 → 不會因為上下兩圈周長不同而剪切拉伸
    th = [0.0] + [math.pi * (1 + (q - 1) // seg) / rings for q in range(1, len(P) - 1)] + [math.pi]
    ph = [0.0] + [2 * math.pi * ((q - 1) % seg) / seg + (0.5 * math.pi / seg if ((q - 1) // seg + 1) % 2 else 0) for q in range(1, len(P) - 1)] + [0.0]
    P2, F2, UV2 = [], [], []
    for f in F:
        tm = sum(th[q] for q in f) / len(f)
        rr = rm * max(0.15, math.sin(tm))
        phs = [ph[q] for q in f if 0 < q < top]
        p0 = phs[0] if phs else 0.0
        base = len(P2)
        for q in f:
            phq = ph[q] if 0 < q < top else p0
            d = (phq - p0 + math.pi) % (2 * math.pi) - math.pi
            P2.append(P[q]); UV2.append(((p0 + d) * rr, th[q] * r[1]))
        F2.append(tuple(range(base, base + len(f))))
    add(P2, F2, mat, smooth, uv=UV2)


def wall_holes(x0, x1, y0, y1, z0, z1, holes, mat, ends=True):
    """x0..x1 × y0..y1 的牆（厚度 z0..z1），挖掉 holes=[(hx0,hx1,hy0,hy1)]。
    相鄰牆塊之間、上下樓層接縫的面不輸出（ends=False 時連牆兩端的面也不輸出）"""
    if UVG[-1] is None:        # 整面牆的分段共用一個 UV 框架（分段之間、轉角都接得上）
        with uvgroup():
            return wall_holes(x0, x1, y0, y1, z0, z1, holes, mat, ends)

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
        thin = abs(z1 - z0) < 0.1          # 薄牆（勒腳 5 cm）：分段之間的面照樣輸出（不然會變成只有兩個平行面的板）
        for ya, yb in segs:
            ym = (ya + yb) / 2
            sk = []
            if ya <= y0 + 1e-4:
                sk.append(0)
            if yb >= y1 - 1e-4:
                sk.append(1)
            if not ((xa <= x0 + 1e-4 and ends) or in_hole(xa - 1e-3, ym)) and not thin:
                sk.append(5)
            if not ((xb >= x1 - 1e-4 and ends) or in_hole(xb + 1e-3, ym)) and not thin:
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
        fn = os.path.join(texdir, f'{lib}_{suf}.jpg')
        if not os.path.exists(fn):
            fn = fn[:-4] + '.png'
        im = bpy.data.images.load(fn, check_existing=False)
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
    if d.get('double'):
        m.use_backface_culling = False
    if d['lib'] is None:      # 無貼圖（玻璃、發光、純色）
        b.inputs['Base Color'].default_value = (*_lin(d['tint']), 1)
        b.inputs['Roughness'].default_value = d.get('rough', 0.5)
        b.inputs['Metallic'].default_value = d.get('metal', 0.0)
        if d.get('emit'):
            b.inputs['Emission Color'].default_value = (*_lin(d['emit']), 1)
            b.inputs['Emission Strength'].default_value = d.get('estr', 1.0)
        return m
    lib = d['lib']
    tc = nt.nodes.new('ShaderNodeTexImage'); tc.image = _img(lib, 'col', texdir); tc.location = (-500, 300)
    if d.get('alpha'):       # 葉簇卡片：PNG 透明 → 匯出後 scene_realism.py finalize 設 alphaMode=MASK
        L.new(tc.outputs['Alpha'], b.inputs['Alpha'])
        try:
            m.blend_method = 'CLIP'
        except Exception:
            pass
    if d.get('flat_tex'):    # 只有顏色圖（沒有法線、ORM）
        base = tc.outputs['Color']
        if tuple(d['tint']) != (1, 1, 1):
            mt = nt.nodes.new('ShaderNodeMix'); mt.data_type = 'RGBA'; mt.blend_type = 'MULTIPLY'
            mt.inputs['Factor'].default_value = 1.0
            L.new(base, mt.inputs[6]); mt.inputs[7].default_value = (*_lin(d['tint']), 1.0)
            base = mt.outputs[2]
        L.new(base, b.inputs['Base Color'])
        b.inputs['Roughness'].default_value = d.get('rough', 0.8)
        return m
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
    """舊的逐面平面投影（斜面、退回用）。回傳公尺（呼叫端再除 tile）"""
    if abs(n.y) > 0.9:
        return (p.x, p.z)
    t = Vector((n.z, 0, -n.x))
    if t.length < 1e-6:
        t = Vector((1, 0, 0))
    t.normalize()
    v = n.cross(t)
    if v.y < 0:
        v = -v
    return (p.dot(t), p.dot(v))


def _hull2(q):
    """2D 凸包（逆時針，去掉共線點）"""
    pts = sorted(set((round(a, 4), round(b, 4)) for a, b in q))
    if len(pts) < 3:
        return pts

    def cr(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, hi = [], []
    for p in pts:
        while len(lo) >= 2 and cr(lo[-2], lo[-1], p) <= 1e-9:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(hi) >= 2 and cr(hi[-2], hi[-1], p) <= 1e-9:
            hi.pop()
        hi.append(p)
    return lo[:-1] + hi[:-1]


def _frame(gid):
    """群組的 UV 框架（見 UVG 說明）。回傳 dict 或 None（退回逐面投影）"""
    g = GROUPS[gid]
    if g['F'] is not None:
        return g['F'] or None
    if isinstance(g['axis'], str) and g['axis'] == 'planar':      # 球、葉團：逐面平面投影（等距、不拉伸）
        g['F'] = False
        return None
    P = np.array([tuple(p) for p in g['pts']], dtype=float)
    grain = any(MATS.get(m, {}).get('lib') in GRAIN_LIBS for m in g['mats'])
    ax = g['axis']
    c = P.mean(0)
    if isinstance(ax, str) and ax == 'y':
        A = np.array([0.0, 1.0, 0.0])
    elif ax is not None and not isinstance(ax, str):
        A = np.array(tuple(ax), float); A /= np.linalg.norm(A)
    elif grain or ax == 'h':
        X = P - c
        w, V = np.linalg.eigh(X.T @ X)
        A = V[:, -1]
        if ax == 'h':
            A = np.array([A[0], 0.0, A[2]])
            if np.linalg.norm(A) < 1e-6:
                A = np.array([1.0, 0, 0])
            A /= np.linalg.norm(A)
        # 固定方向（讓 V 往上或往 +x/+z 增加）
        k = int(np.argmax(np.abs(A)))
        if A[k] < 0:
            A = -A
    else:
        A = np.array([0.0, 1.0, 0.0])
    t = np.array([0.0, 1.0, 0.0]) if abs(A[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
    e1 = np.cross(A, t); e1 /= np.linalg.norm(e1)
    e2 = np.cross(A, e1)          # e1 × e2 = A
    q = np.stack([P @ e1, P @ e2], 1)
    H = _hull2(q.tolist())
    if len(H) < 3:
        g['F'] = False
        return None
    H = np.array(H)
    # 接縫放在離鏡頭最遠的頂點
    fr = g['front']
    if fr is None:
        fr = FRONT_FN(Vector(tuple(c))) if FRONT_FN else Vector((0, 0, 1))
    f2 = np.array([float(np.dot(tuple(fr), e1)), float(np.dot(tuple(fr), e2))])
    if np.linalg.norm(f2) < 1e-6:
        f2 = np.array([1.0, 0.0])
    s0 = int(np.argmin(H @ f2))
    H = np.roll(H, -s0, axis=0)
    nH = len(H)
    E = []
    arc = 0.0
    for i in range(nH):
        a, b = H[i], H[(i + 1) % nH]
        L = float(np.linalg.norm(b - a))
        if L < 1e-6:
            continue
        d = (b - a) / L
        o = np.array([d[1], -d[0]])          # 逆時針多邊形的外法線
        E.append((a, d, o, L, arc))
        arc += L
    tile = min(MATS.get(m, {}).get('tile', 2.0) for m in g['mats']) if g['mats'] else 2.0
    sc = 1.0
    nt = arc / tile
    if nt >= 1.2 and abs(round(nt) / nt - 1) < 0.06:      # 周長剛好是整數張貼圖 → 第 4 個角也接得上
        sc = round(nt) / nt
    fe = max(range(len(E)), key=lambda i: float(E[i][2] @ f2) + 1e-3 * E[i][3])
    rg = random.Random(1000 + gid)
    g['F'] = F = dict(A=A, e1=e1, e2=e2, E=E, sc=sc, fe=fe, ou=rg.uniform(0, 7.3), ov=rg.uniform(0, 7.3))
    return F


def face_uv(P, n, gid, mat):
    """一個面的每個頂點 UV（貼圖單位）。P：世界座標 Vector list；n：面法線"""
    tile = MATS[mat]['tile']
    F = _frame(gid) if gid is not None else None
    if F is None:
        return [tuple(x / tile for x in _uv(p, n, tile)) for p in P]
    A, e1, e2 = F['A'], F['e1'], F['e2']
    nn = np.array(tuple(n))
    c = float(nn @ A)
    Q = [(float(np.dot(tuple(p), e1)), float(np.dot(tuple(p), e2)), float(np.dot(tuple(p), A))) for p in P]
    out = None
    if abs(c) < 0.2:
        n2 = np.array([float(nn @ e1), float(nn @ e2)])
        for (a, d, o, L, arc) in F['E']:
            if float(o @ n2) < 0.5:
                continue
            ok = True
            ts = []
            for (x, y, h) in Q:
                r = np.array([x, y]) - a
                if abs(float(r @ o)) > 0.003:
                    ok = False; break
                t = float(r @ d)
                if t < -0.003 or t > L + 0.003:
                    ok = False; break
                ts.append(t)
            if ok:
                out = [((arc + t) * F['sc'], h) for t, (x, y, h) in zip(ts, Q)]
                break
        if out is None:          # 洞口側面（門窗洞的 reveal）：繞著跟正面共用的那條稜線「攤平」到正面上 → 洞口轉角也接得上
            for (a, d, o, L, arc) in F['E']:
                if abs(float(o @ n2)) > 0.2:
                    continue
                rs = [np.array([x, y]) - a for (x, y, h) in Q]
                ts = [float(r @ d) for r in rs]
                dp = [-float(r @ o) for r in rs]
                if min(dp) < -0.003 or min(dp) > 0.003 or max(ts) - min(ts) > 0.003 or min(ts) < -0.003 or max(ts) > L + 0.003:
                    continue
                sg = 1.0 if float(n2 @ d) > 0 else -1.0
                out = [((arc + t + sg * dd) * F['sc'], h) for t, dd, (x, y, h) in zip(ts, dp, Q)]
                break
        if out is None:
            T = np.cross(A, nn); T /= max(1e-9, np.linalg.norm(T))
            out = [(float(np.dot(tuple(p), T)), h) for p, (x, y, h) in zip(P, Q)]
    elif abs(c) > 0.97:          # 只有真正水平的頂／底面才從正面稜線折過去（斜面折會拉伸）
        a, d, o, L, arc = F['E'][F['fe']]
        sg = 1.0 if c > 0 else -1.0
        out = []
        for (x, y, h) in Q:
            r = np.array([x, y]) - a
            out.append(((arc + float(r @ d)) * F['sc'], h + sg * (-float(r @ o))))
    else:
        out = [_uv(p, n, tile) for p in P]
    return [((u + F['ou']) / tile, (v + F['ov']) / tile) for u, v in out]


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
    for f, mn, *_ in acc.f:
        if mn not in names:
            names.append(mn)
    for mn in names:
        me.materials.append(mats[mn])
    idx = {mn: i for i, mn in enumerate(names)}
    for f, mn, sm, gid, fuv, pid, tg in acc.f:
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
        UV = [(a / tile, b / tile) for a, b in fuv] if fuv is not None else face_uv(P, n, gid, mn)
        for l, uv in zip(face.loops, UV):
            l[uvl].uv = uv
    for v in [v for v in bm.verts if not v.link_faces]:
        bm.verts.remove(v)
    bm.to_mesh(me); bm.free()
    return me


def three_rot_to_blender(rx, ry, rz):
    R3 = Euler((rx, ry, rz), 'XYZ').to_matrix()
    return C3B @ R3 @ C3B.transposed()
