# 單條商店街（開場動畫＋劇情第一幕）：寫實模型產生器
# 執行：blender --background --factory-startup --python build_street.py
# 規格：../LAYOUT.md。輸出 ../street.glb（貼圖 1024）、../street_m.glb（貼圖 512）、../anchors.json
# 貼圖先跑 prep_tex.py（一般 python）產生 src/tex、src/tex512。
import bpy, math, os, sys, json, random
from mathutils import Matrix, Vector, Euler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import importlib, lib
importlib.reload(lib)
from lib import *

ROOT = os.path.abspath(os.path.join(HERE, '..'))
PI = math.pi
rnd = random.Random(5)

# ───────────────────────── 材質表 ─────────────────────────
defmat('cobble', 'cobble', (0.86, 0.82, 0.76))
defmat('pave', 'cobble', (0.96, 0.92, 0.85), tile=1.5)
defmat('curb', 'stonewall', (0.86, 0.85, 0.82), tile=1.4)
defmat('ground', 'dirt', (0.8, 0.76, 0.62))
defmat('stone', 'stonewall', (0.97, 0.91, 0.81))
defmat('stone_grey', 'stonewall', (0.84, 0.84, 0.86), tile=2.4)
defmat('stone_trim', 'stonewall', (1.0, 0.97, 0.9), tile=1.2)
defmat('stone_step', 'stonewall', (1.0, 0.95, 0.86), tile=1.0)
for k, c in dict(cream=(1.0, 0.9, 0.68), pink=(1.0, 0.8, 0.74), blue=(0.76, 0.85, 0.95), white=(1.0, 0.98, 0.94),
                 ochre=(0.98, 0.78, 0.5), sage=(0.82, 0.9, 0.76)).items():
    defmat('plaster_' + k, 'plaster', c)
defmat('interior', 'plaster', (0.92, 0.76, 0.56))
defmat('beam', 'darkwood', (0.66, 0.52, 0.42))
defmat('wood', 'plank', (0.95, 0.82, 0.64))
defmat('floor', 'plank', (0.82, 0.66, 0.5))
defmat('logwood', 'plank', (0.86, 0.64, 0.44), tile=1.3)
defmat('woodend', 'plank', (1.0, 0.86, 0.66), tile=0.6)
for k, c in dict(green=(0.5, 0.72, 0.52), blue=(0.52, 0.68, 0.88), red=(0.88, 0.45, 0.38), brown=(0.78, 0.58, 0.4)).items():
    defmat('shut_' + k, 'plank', c)
defmat('roof_slate', 'slate', (0.64, 0.7, 0.8))
defmat('roof_red', 'slate', (1.0, 0.55, 0.42))
defmat('roof_brown', 'slate', (0.84, 0.58, 0.44))
defmat('roof_orange', 'slate', (1.0, 0.66, 0.44))
defmat('brick', 'brick', (1.0, 0.9, 0.82))
defmat('soot', 'stonewall', (0.13, 0.11, 0.1))
defmat('iron', 'iron', (0.8, 0.8, 0.82))
defmat('gilt', 'brass', (1.0, 0.92, 0.7))
for k, c in dict(white=(1, 1, 0.98), red=(0.92, 0.24, 0.2), green=(0.45, 0.7, 0.4), blue=(0.36, 0.5, 0.86),
                 yellow=(1, 0.82, 0.36), purple=(0.62, 0.42, 0.78)).items():
    defmat('linen_' + k, 'linen', c)
defmat('bread', 'linen', (0.95, 0.62, 0.3), tile=0.5)
defmat('paper', 'linen', (1, 0.97, 0.88), tile=0.5)
defmat('bark', 'bark', (0.9, 0.8, 0.7))
defmat('foliage', 'leaves', (0.84, 0.95, 0.5))
defmat('foliage2', 'leaves', (1.0, 0.8, 0.4))
defmat('hedge', 'leaves', (0.5, 0.8, 0.4), tile=1.0)
for k, c in dict(red=(1, 0.32, 0.32), pink=(1, 0.62, 0.78), yellow=(1, 0.9, 0.35), purple=(0.72, 0.5, 1.0), white=(1, 1, 1)).items():
    defmat('flower_' + k, 'leaves', c, tile=0.5)
for k, c in dict(red=(0.85, 0.22, 0.18), blue=(0.28, 0.42, 0.78), green=(0.3, 0.6, 0.35), pink=(1, 0.72, 0.8)).items():
    defmat('paint_' + k, 'plaster', c, tile=0.6)
defmat('cheese', 'plaster', (1, 0.84, 0.38), tile=0.6)
for k, c in dict(red=(0.88, 0.16, 0.12), green=(0.58, 0.82, 0.26), orange=(1, 0.56, 0.14), yellow=(1, 0.86, 0.26)).items():
    defmat('fruit_' + k, 'plaster', c, tile=0.4)
defmat('potion', None, (0.55, 0.28, 0.78), rough=0.08, emit=(0.3, 0.08, 0.45), estr=1.0)
defmat('win', None, (0.05, 0.07, 0.09), rough=0.05, metal=0.3, emit=(0.16, 0.1, 0.045), estr=1.0)
defmat('lamp_glow', None, (1.0, 0.88, 0.6), rough=0.2, emit=(1.0, 0.75, 0.4), estr=2.0)
defmat('warm_glow', None, (1.0, 0.8, 0.5), rough=0.5, emit=(1.0, 0.62, 0.28), estr=3.0)

KEEP = {}         # keeper id → (pos three, yaw)
ANCH = {}         # 其他錨點
EXT = {'N': [], 'S': []}     # 房子佔的 x 範圍（補院牆用）
TW = 0.3          # 牆厚
H0 = 3.2          # 一樓高
HU = 2.7          # 樓上每層高


def frame(side, cx, fz=None):
    if side == 'N':
        return T(cx, 0, -4.5 if fz is None else fz)
    return T(cx, 0, 5.4 if fz is None else fz) @ RY(PI)


def keeper(kid, p_local, side):
    p = W(p_local)
    KEEP[kid] = ((round(p.x, 3), round(p.y, 3), round(p.z, 3)), PI if side == 'N' else 0.0)


# ───────────────────────── 半木造 ─────────────────────────
def timber(x0, x1, y0, y1, zf, holes, rails=True, bw=0.16, mat='beam', braces=True):
    """在 z=zf 的牆面加木樑（凸出 0.05）：角柱、洞口兩側柱、上下橫樑、窗台橫樑、斜撐／X 撐"""
    z0, z1 = zf - 0.01, zf + 0.05
    posts = {x0 + bw / 2, x1 - bw / 2}
    for h in holes:
        if h[0] - bw / 2 > x0 + bw and h[1] + bw / 2 < x1 - bw:
            posts.add(h[0] - bw / 2); posts.add(h[1] + bw / 2)
    posts = sorted(posts)
    extra = []
    for a, b in zip(posts, posts[1:]):
        if b - a > 2.2 and not any(h[0] <= a + bw and h[1] >= b - bw for h in holes):
            n = int((b - a) / 1.5)
            extra += [a + (b - a) * k / n for k in range(1, n)]
    posts = sorted(set(posts) | set(extra))
    PS, RS, DS = (0, 1, 2), (2, 3, 5), (2, 3, 5)     # 柱／橫樑／斜撐只輸出看得到的面
    if braces or rails:
        for x in posts:
            bx(x - bw / 2, x + bw / 2, y0, y1, z0, z1, mat, skip=PS)
    bx(x0, x1, y0, y0 + 0.2, z0, z1 + 0.01, mat, skip=RS)
    bx(x0, x1, y1 - 0.18, y1, z0, z1 + 0.01, mat, skip=RS)
    flip = 1
    for a, b in zip(posts, posts[1:]):
        a2, b2 = a + bw / 2, b - bw / 2
        if b2 - a2 < 0.25:
            continue
        hole = next((h for h in holes if h[0] <= a2 + 0.02 and h[1] >= b2 - 0.02), None)
        if hole:
            if hole[2] - (y0 + 0.2) > 0.4 and y0 < 6.0:      # 窗下的 X 撐（Andreaskreuz，二樓才有）
                ya, yb = y0 + 0.2, hole[2] - 0.08
                bx(a2, b2, yb, hole[2], z0, z1, mat, skip=RS)
                beam((a2, ya, (z0 + z1) / 2), (b2, yb, (z0 + z1) / 2), 0.12, z1 - z0, mat, skip=DS)
                beam((a2, yb, (z0 + z1) / 2), (b2, ya, (z0 + z1) / 2), 0.12, z1 - z0 - 0.005, mat, skip=DS)
            continue
        if rails and y1 - y0 > 2.0:
            ym = y0 + 0.95
            bx(a2, b2, ym - 0.07, ym + 0.07, z0, z1, mat, skip=RS)
        # 斜撐
        if not braces:
            continue
        if flip > 0:
            beam((a2, y0 + 0.2, (z0 + z1) / 2), (b2, y1 - 0.18, (z0 + z1) / 2), 0.14, z1 - z0, mat, skip=DS)
        else:
            beam((b2, y0 + 0.2, (z0 + z1) / 2), (a2, y1 - 0.18, (z0 + z1) / 2), 0.14, z1 - z0, mat, skip=DS)
        flip = -flip


# ───────────────────────── 窗、門、招牌 ─────────────────────────
FLOWERS = ['flower_red', 'flower_pink', 'flower_yellow', 'flower_purple', 'flower_white']


def flowerbox(cx, y, zf, w, mat='shut_brown'):
    bx(cx - w / 2, cx + w / 2, y - 0.22, y, zf + 0.06, zf + 0.3, mat, skip=(1, 2))
    sphere((cx, y + 0.02, zf + 0.19), (w / 2 - 0.02, 0.1, 0.11), 'hedge', seg=6, rings=3, jitter=0.15, rnd=rnd)
    fm = rnd.choice(FLOWERS)
    for k in range(2):
        x = cx - w / 2 + w * (k + 0.5) / 2 + rnd.uniform(-0.05, 0.05)
        sphere((x, y + 0.1, zf + 0.2 + rnd.uniform(-0.04, 0.04)), (0.12, 0.08, 0.09), fm, seg=5, rings=3, jitter=0.2, rnd=rnd)


def window(cx, y0, ww, wh, zf, wt=TW, glazed=True, shut=None, ang=None, fbox=False, muntin=True, sill='stone_trim'):
    """洞口已在牆上挖好：加窗框、玻璃（材質 win）、窗櫺、窗台、兩片往外開的木窗板、花箱"""
    x0, x1, y1 = cx - ww / 2, cx + ww / 2, y0 + wh
    fw = 0.07
    zi = zf - wt
    bx(x0, x0 + fw, y0, y1, zi, zf + 0.03, 'beam', skip=(0, 1, 2, 5))
    bx(x1 - fw, x1, y0, y1, zi, zf + 0.03, 'beam', skip=(0, 1, 2, 3))
    bx(x0, x1, y1 - fw, y1, zi, zf + 0.03, 'beam', skip=(1, 2, 3, 5))
    bx(x0 - 0.08, x1 + 0.08, y0 - 0.07, y0 + 0.02, zi, zf + 0.1, sill, skip=(2,))
    if glazed:
        bx(x0 + fw, x1 - fw, y0 + 0.02, y1 - fw, zf - 0.17, zf - 0.15, 'win', skip=(0, 1, 2, 3, 5))
    if muntin:
        zm0, zm1 = (zf - 0.15, zf - 0.1) if glazed else (zf - 0.12, zf - 0.04)
        bx(cx - 0.025, cx + 0.025, y0, y1, zm0, zm1, 'beam', skip=(0, 1, 2))
        ym = y0 + wh * 0.58
        bx(x0, x1, ym - 0.025, ym + 0.025, zm0, zm1, 'beam', skip=(2, 3, 5))
    if shut:
        a = math.radians(ang if ang is not None else rnd.uniform(140, 168))
        sw = ww / 2
        for s in (-1, 1):
            hx = x0 if s < 0 else x1
            d = Vector((-s * math.cos(a), 0, math.sin(a))) if s > 0 else Vector((math.cos(a), 0, math.sin(a)))
            c = Vector((hx, y0 + wh / 2, zf + 0.05)) + d * (sw / 2)
            box(c, (sw, wh, 0.04), shut, rot=(0, (-a if s < 0 else a), 0), skip=(0, 1, 3, 5))
            phi = -a if s < 0 else a
            nz = Vector((math.sin(phi), 0, math.cos(phi)))
            if nz.z < 0:
                nz = -nz
    if fbox:
        flowerbox(cx, y0 - 0.07, zf, ww + 0.1)


def door(dx, dw, dh, zf, mat, wt=TW, opened=0.0, trim='stone_trim', split=False, upper_open=False):
    x0, x1 = dx - dw / 2, dx + dw / 2
    bx(x0 - 0.16, x0, 0, dh, zf - 0.02, zf + 0.06, trim)
    bx(x1, x1 + 0.16, 0, dh, zf - 0.02, zf + 0.06, trim)
    bx(x0 - 0.2, x1 + 0.2, dh, dh + 0.24, zf - 0.02, zf + 0.08, trim)
    bx(x0 - 0.1, x1 + 0.1, 0, 0.17, zf - wt, zf + 0.12, 'stone_step')
    zc = zf - wt + 0.08
    if split:      # 上下兩截的馬廄門，下半關、上半往外開
        hm = dh * 0.5
        bx(x0 + 0.02, x1 - 0.02, 0.17, hm, zc - 0.03, zc + 0.03, mat)
        bx(x0 - 0.02, x1 + 0.02, hm - 0.05, hm + 0.02, zc - 0.03, zf + 0.04, 'beam')   # 下半門上緣的擱板
        if upper_open:
            a = math.radians(165)
            d = Vector((math.cos(a), 0, math.sin(a)))
            c = Vector((x0, (hm + dh) / 2, zf + 0.05)) + d * (dw / 2)
            box(c, (dw, dh - hm - 0.02, 0.05), mat, rot=(0, -a, 0))
        return
    if opened:
        a = math.radians(opened)
        d = Vector((math.cos(a), 0, -math.sin(a)))
        c = Vector((x0, (0.17 + dh) / 2, zc)) + d * (dw / 2)
        box(c, (dw, dh - 0.17, 0.06), mat, rot=(0, a, 0))
    else:
        bx(x0 + 0.02, x1 - 0.02, 0.17, dh, zc - 0.03, zc + 0.03, mat)
        for yy in (0.6, dh - 0.5):
            bx(x0 + 0.08, x1 - 0.08, yy - 0.05, yy + 0.05, zc + 0.03, zc + 0.05, 'beam')
        cyl((x1 - 0.2, 1.05, zc + 0.03), (x1 - 0.2, 1.05, zc + 0.08), 0.04, n=6, mat='iron')


def sign(lx, y, zf, sym):
    """鐵製招牌支架＋代表圖案的招牌（招牌面垂直於門面，沿街方向看得到）"""
    L = 1.15
    beam((lx, y, zf), (lx, y, zf + L), 0.05, 0.05, 'iron', up=(1, 0, 0))
    beam((lx, y - 0.55, zf), (lx, y - 0.02, zf + 0.75), 0.04, 0.04, 'iron', up=(1, 0, 0))
    bx(lx - 0.09, lx + 0.09, y - 0.65, y + 0.12, zf, zf + 0.03, 'iron', skip=(2,))     # 牆上的固定板
    sphere((lx, y, zf + L + 0.04), 0.05, 'iron', seg=6, rings=4)
    for zz in (zf + 0.42, zf + 1.0):
        bx(lx - 0.012, lx + 0.012, y - 0.16, y, zz - 0.012, zz + 0.012, 'iron', skip=(0, 1))
    with xf(T(lx, y - 0.52, zf + 0.71) @ RY(-PI / 2)):
        bx(-0.38, 0.38, -0.35, 0.35, -0.025, 0.025, 'beam')
        bx(-0.4, 0.4, 0.33, 0.37, -0.035, 0.035, 'iron', skip=(0,))
        SYMBOL[sym]()


def _sym_bread():
    sphere((0, 0, 0), (0.27, 0.13, 0.075), 'bread', seg=8, rings=5)
    for k in (-1, 0, 1):
        box((k * 0.1, 0.06, 0.0), (0.03, 0.12, 0.16), 'beam', rot=(0, 0, 0.6))


def _sym_scissors():
    beam((-0.24, -0.16, 0), (0.24, 0.16, 0), 0.04, 0.12, 'iron', up=(0, 0, 1))
    beam((-0.24, 0.16, 0), (0.24, -0.16, 0), 0.04, 0.1, 'iron', up=(0, 0, 1))
    for yy in (-0.16, 0.16):
        cyl((-0.26, yy, -0.06), (-0.26, yy, 0.06), 0.075, n=8, mat='gilt')
    cyl((0, 0, -0.07), (0, 0, 0.07), 0.025, n=6, mat='gilt')


def _sym_book():
    bx(-0.22, 0.22, -0.16, 0.16, -0.06, 0.06, 'paint_red')
    bx(-0.2, 0.2, -0.14, 0.14, -0.07, 0.07, 'paper')
    bx(-0.22, -0.18, -0.16, 0.16, -0.075, 0.075, 'gilt')


def _sym_anvil():
    bx(-0.14, 0.14, -0.26, -0.18, -0.07, 0.07, 'iron')
    bx(-0.07, 0.07, -0.18, -0.04, -0.05, 0.05, 'iron')
    bx(-0.2, 0.16, -0.04, 0.06, -0.06, 0.06, 'iron')
    cyl((0.16, 0.01, 0), (0.32, 0.02, 0), 0.05, 0.008, n=6, mat='iron')
    beam((-0.1, 0.18, 0), (0.12, 0.3, 0), 0.05, 0.06, 'beam')
    bx(0.1, 0.2, 0.22, 0.36, -0.05, 0.05, 'iron')


def _sym_herbs():
    beam((0, -0.27, 0), (0, 0.15, 0), 0.025, 0.03, 'paint_green')
    for k, (x, y, a) in enumerate([(-0.1, -0.12, 0.7), (0.1, -0.05, -0.7), (-0.11, 0.05, 0.6), (0.11, 0.12, -0.6), (0, 0.24, 0)]):
        box((x, y, 0), (0.07, 0.2, 0.1), 'hedge', rot=(0, 0, a))
    cyl((-0.05, -0.2, -0.07), (0.05, -0.2, -0.07), 0.04, n=6, mat='linen_red', caps=True)


def _sym_gear(c=(0, 0, 0), r=0.17, mat='gilt', th=0.12, teeth=8):
    c = Vector(c)
    cyl(c + Vector((0, 0, -th / 2)), c + Vector((0, 0, th / 2)), r, n=12, mat=mat)
    for k in range(teeth):
        a = 2 * PI * k / teeth
        box(c + Vector((math.cos(a) * (r + 0.03), math.sin(a) * (r + 0.03), 0)), (0.07 * r / 0.17, 0.06 * r / 0.17, th), mat, rot=(0, 0, a), skip=(2,) if teeth < 8 else ())
    cyl(c + Vector((0, 0, -th / 2 - 0.01)), c + Vector((0, 0, th / 2 + 0.01)), r * 0.3, n=6, mat='iron')


def _sym_mug():
    cyl((0, -0.22, 0), (0, 0.12, 0), 0.13, n=10, mat='gilt')
    for (a, b) in [((0.13, 0.06, 0), (0.25, 0.06, 0)), ((0.25, 0.06, 0), (0.25, -0.14, 0)), ((0.25, -0.14, 0), (0.13, -0.14, 0))]:
        beam(a, b, 0.05, 0.05, 'gilt')
    sphere((0, 0.15, 0), (0.15, 0.07, 0.1), 'linen_white', seg=8, rings=4, jitter=0.1, rnd=rnd)


def _sym_clock():
    cyl((0, 0, -0.06), (0, 0, 0.06), 0.24, n=14, mat='gilt')
    cyl((0, 0, -0.07), (0, 0, 0.07), 0.2, n=14, mat='paper')
    beam((0, 0, 0), (0, 0.15, 0), 0.03, 0.16, 'iron', up=(0, 0, 1))
    beam((0, 0, 0), (0.1, -0.04, 0), 0.03, 0.16, 'iron', up=(0, 0, 1))


def _sym_fruit():
    sphere((-0.09, -0.04, 0), 0.13, 'fruit_red', seg=8, rings=5)
    sphere((0.12, -0.07, 0), (0.1, 0.12, 0.1), 'fruit_green', seg=8, rings=5)
    sphere((0.02, 0.13, 0), (0.1, 0.1, 0.09), 'fruit_orange', seg=8, rings=5)
    box((-0.06, 0.12, 0), (0.1, 0.04, 0.05), 'hedge', rot=(0, 0, 0.5))


def _sym_cheese():
    prism([(-0.25, -0.17, -0.07), (0.25, -0.17, -0.07), (0.25, 0.15, -0.07)], (0, 0, 0.14), 'cheese')
    for (x, y) in ((0.12, -0.08), (0.18, 0.04)):
        cyl((x, y, -0.08), (x, y, 0.08), 0.03, n=6, mat='linen_yellow')


def _sym_candle():
    cyl((0, -0.24, 0), (0, -0.2, 0), 0.14, n=10, mat='gilt')
    cyl((0, -0.2, 0), (0, 0.12, 0), 0.06, n=8, mat='linen_white')
    sphere((0, 0.2, 0), (0.035, 0.075, 0.035), 'warm_glow', seg=6, rings=4)


def _sym_horse():
    bx(-0.16, 0.12, -0.04, 0.1, -0.05, 0.05, 'paint_red')
    box((0.17, 0.14, 0), (0.08, 0.2, 0.08), 'paint_red', rot=(0, 0, -0.4))
    box((0.24, 0.22, 0), (0.14, 0.07, 0.07), 'paint_red', rot=(0, 0, -0.2))
    for x in (-0.13, 0.09):
        for z in (-0.03, 0.03):
            beam((x, -0.04, z), (x + (0.05 if x > 0 else -0.05), -0.2, z), 0.03, 0.03, 'wood')
    pts = [(x, -0.27 + 0.6 * x * x) for x in (-0.28, -0.14, 0.0, 0.14, 0.28)]
    for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
        beam((xa, ya, 0), (xb, yb, 0), 0.03, 0.12, 'wood', up=(0, 0, 1))
    beam((-0.16, 0.08, 0), (-0.26, -0.04, 0), 0.03, 0.04, 'linen_yellow')


def _sym_cup():
    cyl((0, -0.2, 0), (0, -0.18, 0), 0.2, n=12, mat='linen_white')
    cyl((0, -0.18, 0), (0, 0.04, 0), 0.11, 0.14, n=12, mat='linen_white')
    for (a, b) in [((0.13, 0.0, 0), (0.22, -0.02, 0)), ((0.22, -0.02, 0), (0.2, -0.12, 0)), ((0.2, -0.12, 0), (0.12, -0.13, 0))]:
        beam(a, b, 0.035, 0.04, 'linen_white')
    for x in (-0.05, 0.04):
        beam((x, 0.08, 0), (x + 0.03, 0.26, 0), 0.025, 0.02, 'linen_white')


def _sym_fabric():
    cyl((-0.22, 0.08, 0), (0.22, 0.08, 0), 0.11, n=10, mat='linen_blue')
    bx(-0.2, 0.2, -0.28, 0.08, -0.01, 0.01, 'linen_blue')
    bx(-0.2, 0.2, -0.28, -0.22, -0.015, 0.015, 'gilt')


def _sym_potion():
    sphere((0, -0.08, 0), 0.16, 'potion', seg=10, rings=6)
    cyl((0, 0.06, 0), (0, 0.2, 0), 0.05, n=8, mat='potion')
    cyl((0, 0.2, 0), (0, 0.27, 0), 0.06, n=8, mat='wood')


def _sym_bed():
    bx(-0.26, 0.26, -0.12, 0.0, -0.07, 0.07, 'wood')
    bx(-0.28, -0.22, -0.22, 0.2, -0.07, 0.07, 'wood')
    bx(0.22, 0.28, -0.22, 0.08, -0.07, 0.07, 'wood')
    bx(-0.22, -0.06, 0.0, 0.08, -0.075, 0.075, 'linen_white')
    bx(-0.06, 0.24, 0.0, 0.06, -0.075, 0.075, 'linen_red')


def _sym_shield():
    prism([(-0.2, 0.22, -0.05), (0.2, 0.22, -0.05), (0.2, 0.0, -0.05), (0.0, -0.27, -0.05), (-0.2, 0.0, -0.05)], (0, 0, 0.1), 'paint_blue')
    bx(-0.02, 0.02, -0.2, 0.2, -0.06, 0.06, 'gilt')
    bx(-0.17, 0.17, 0.06, 0.1, -0.06, 0.06, 'gilt')


def _sym_hat():
    bx(-0.27, 0.27, -0.16, -0.11, -0.07, 0.07, 'linen_green')
    prism([(-0.14, -0.11, -0.06), (0.14, -0.11, -0.06), (0.1, 0.16, -0.06), (-0.1, 0.16, -0.06)], (0, 0, 0.12), 'linen_green')
    bx(-0.135, 0.135, -0.1, -0.04, -0.065, 0.065, 'linen_red')
    box((0.14, 0.12, 0), (0.04, 0.2, 0.02), 'linen_yellow', rot=(0, 0, -0.5))


def _sym_cake():
    bx(-0.22, 0.22, -0.24, -0.08, -0.07, 0.07, 'paint_pink')
    bx(-0.15, 0.15, -0.08, 0.06, -0.06, 0.06, 'linen_white')
    bx(-0.24, 0.24, -0.26, -0.24, -0.08, 0.08, 'gilt')
    sphere((0, 0.11, 0), 0.05, 'fruit_red', seg=6, rings=4)


def _sym_lute():
    sphere((-0.1, -0.08, 0), (0.15, 0.17, 0.06), 'wood', seg=10, rings=5)
    beam((0.0, 0.04, 0), (0.22, 0.24, 0), 0.05, 0.04, 'beam')
    box((0.25, 0.28, 0), (0.06, 0.1, 0.05), 'beam', rot=(0, 0, -0.2))
    cyl((-0.1, -0.06, -0.07), (-0.1, -0.06, 0.07), 0.04, n=8, mat='soot')


def _sym_flower():
    beam((0, -0.27, 0), (0, 0.02, 0), 0.025, 0.03, 'paint_green')
    box((0.07, -0.15, 0), (0.12, 0.05, 0.05), 'hedge', rot=(0, 0, 0.5))
    for k in range(6):
        a = 2 * PI * k / 6
        sphere((0.09 * math.cos(a), 0.1 + 0.09 * math.sin(a), 0), (0.07, 0.07, 0.04), 'flower_pink', seg=6, rings=4)
    sphere((0, 0.1, 0), 0.055, 'flower_yellow', seg=6, rings=4)


def _sym_musicbox():
    bx(-0.2, 0.2, -0.22, 0.0, -0.08, 0.08, 'wood')
    box((0, 0.1, -0.02), (0.4, 0.04, 0.16), 'wood', rot=(0.0, 0, 0.35))
    bx(-0.2, 0.2, -0.04, 0.0, -0.085, 0.085, 'gilt')
    beam((0.2, -0.11, 0), (0.29, -0.11, 0), 0.02, 0.02, 'gilt')
    beam((0.29, -0.11, 0), (0.29, -0.02, 0), 0.02, 0.02, 'gilt')
    _sym_gear((-0.02, 0.18, 0), 0.07, 'gilt', 0.06, 6)


SYMBOL = dict(bread=_sym_bread, scissors=_sym_scissors, book=_sym_book, anvil=_sym_anvil, herbs=_sym_herbs,
              gear=lambda: _sym_gear(), mug=_sym_mug, clock=_sym_clock, fruit=_sym_fruit, cheese=_sym_cheese,
              candle=_sym_candle, horse=_sym_horse, cup=_sym_cup, fabric=_sym_fabric, potion=_sym_potion,
              bed=_sym_bed, shield=_sym_shield, hat=_sym_hat, cake=_sym_cake, lute=_sym_lute, flower=_sym_flower,
              musicbox=_sym_musicbox)


def awning(x0, x1, y, zf, out=1.3, drop=0.5, mats=('linen_red', 'linen_white'), stripe=0.36):
    """斜遮陽棚（條紋：交替兩種布）＋前緣垂邊＋鐵撐桿"""
    n = max(1, int(round((x1 - x0) / stripe)))
    sw = (x1 - x0) / n
    for k in range(n):
        m = mats[k % len(mats)]
        a, b = x0 + k * sw, x0 + (k + 1) * sw
        P = [(a, y, zf), (b, y, zf), (b, y - drop, zf + out), (a, y - drop, zf + out)]
        P2 = [(p[0], p[1] + 0.03, p[2]) for p in P]
        hexa([Vector(p) for p in P + P2], m, skip=(2, 3, 5))
        bx(a, b, y - drop - 0.25, y - drop + 0.01, zf + out - 0.01, zf + out + 0.01, m, skip=(1, 3, 5))
    for x in (x0 + 0.05, x1 - 0.05):
        beam((x, y - 0.75, zf), (x, y - drop - 0.02, zf + out - 0.05), 0.03, 0.03, 'iron', up=(1, 0, 0))


# ───────────────────────── 房子產生器 ─────────────────────────
def house(kid, side, cx, w, D=6.0, floors=2, roof='side', wall='plaster_cream', roofm='roof_red', shut='shut_green',
          sym=None, keep='win', door_x=None, ground='stone', shopwin=True, awn=None, fz=None, pitch=45,
          sign_x=None, keeper_win=None, door_mat=None, ground_wins=None, floor_y=0.15, door_open=None,
          open_front=False, chimney='brick', no_door=False):
    """kid：老闆 id；side 'N'/'S'；cx 中心；w 寬；D 深；floors 層數；roof 'side'（屋脊沿街）或 'front'（山牆朝街）"""
    EXT[side].append((cx - w / 2, cx + w / 2))
    door_mat = door_mat or shut
    J = 0.25 if floors > 1 else 0.0
    gm = 'stone' if ground == 'stone' else wall
    dx = door_x if door_x is not None else (-w / 2 + 1.5 if rnd.random() < 0.5 else w / 2 - 1.5)
    dw, dh = 1.15, 2.35
    with xf(frame(side, cx, fz)):
        # ── 一樓 ──
        holes = []
        if not no_door:
            holes.append((dx - dw / 2, dx + dw / 2, 0, dh))
        sw_rng = None
        if shopwin and not open_front:
            if dx < 0:
                a, b = dx + dw / 2 + 0.6, w / 2 - 0.55
            else:
                a, b = -w / 2 + 0.55, dx - dw / 2 - 0.6
            if b - a > 2.8:
                m = (a + b) / 2; a, b = m - 1.4, m + 1.4
            if b - a > 0.8:
                sw_rng = (a, b)
                holes.append((a, b, 0.85, 2.45))
        gwins = []
        if ground_wins:
            for gx in ground_wins:
                gwins.append(gx)
                holes.append((gx - 0.45, gx + 0.45, 1.0, 2.25))
        if open_front:
            bx(-w / 2, -w / 2 + 0.5, 0, H0, -TW, 0, gm)
            bx(w / 2 - 0.5, w / 2, 0, H0, -TW, 0, gm)
            bx(-w / 2 + 0.5, w / 2 - 0.5, H0 - 0.45, H0, -TW, 0.02, 'beam')
        else:
            wall_holes(-w / 2, w / 2, 0, H0, -TW, 0, holes, gm)
            wall_holes(-w / 2 - 0.04, w / 2 + 0.04, 0, 0.4, 0, 0.05,
                       [h for h in holes if h[2] < 0.4] + ([(sw_rng[0], sw_rng[1], 0.85, 2.45)] if sw_rng else []), 'stone_trim' if gm != 'stone' else 'stone_grey')
        bx(-w / 2, -w / 2 + TW, 0, H0, -D, -TW, gm, skip=(0, 1, 4))
        bx(w / 2 - TW, w / 2, 0, H0, -D, -TW, gm, skip=(0, 1, 4))
        bx(-w / 2, w / 2, 0, H0, -D, -D + TW, gm, skip=(0, 1, 3, 5))
        bx(-w / 2 + TW, w / 2 - TW, 0, floor_y, -D + TW, -TW, 'floor', skip=(0, 2, 3, 4, 5))
        if ground != 'stone':
            timber(-w / 2, w / 2, 0.4, H0, 0, holes, rails=False)
        if not no_door:
            if kid == 'bakery':
                door(dx, dw, dh, 0, door_mat, split=True, upper_open=True)
            else:
                door(dx, dw, dh, 0, door_mat, opened=(door_open if door_open is not None else (75 if keep == 'door' else 0)),
                     trim='stone_trim' if gm == 'stone' else 'beam')
        if sw_rng:
            a, b = sw_rng
            fw = 0.08
            bx(a, a + fw, 0.85, 2.45, -TW, 0.03, 'beam', skip=(0, 1, 2, 5)); bx(b - fw, b, 0.85, 2.45, -TW, 0.03, 'beam', skip=(0, 1, 2, 3))
            bx(a, b, 2.45 - fw, 2.45, -TW, 0.03, 'beam', skip=(1, 2, 3, 5))
            bx(a - 0.1, b + 0.1, 0.72, 0.87, -TW, 0.16, 'stone_trim')
            bx(a + fw, b - fw, 0.87, 2.45 - fw, -0.2, -0.18, 'win', skip=(0, 1, 2, 3, 5))
            n = max(2, int(round((b - a) / 0.75)))
            for k in range(1, n):
                x = a + (b - a) * k / n
                bx(x - 0.03, x + 0.03, 0.87, 2.4, -0.18, -0.13, 'beam', skip=(0, 1, 2))
            bx(a, b, 1.85 - 0.03, 1.85 + 0.03, -0.18, -0.13, 'beam', skip=(2, 3, 5))
            if awn:
                awning(a - 0.2, b + 0.2, 2.95, 0.0, mats=awn)
        for gx in gwins:
            window(gx, 1.0, 0.9, 1.25, 0, glazed=True, shut=shut, fbox=True)

        # ── 樓上 ──
        y = H0
        wins = []
        for fl in range(1, floors):
            y0, y1 = y, y + HU
            nw = max(1, int((w - 0.8) / 1.9))
            holes = []
            row = []
            for k in range(nw):
                wx = -w / 2 + (k + 0.5) * w / nw
                holes.append((wx - 0.45, wx + 0.45, y0 + 0.85, y0 + 2.1))
                row.append(wx)
            wall_holes(-w / 2, w / 2, y0, y1, J - TW, J, holes, wall)
            bx(-w / 2, -w / 2 + TW, y0, y1, -D, J - TW, wall, skip=(0, 1, 4))
            bx(w / 2 - TW, w / 2, y0, y1, -D, J - TW, wall, skip=(0, 1, 4))
            bx(-w / 2, w / 2, y0, y1, -D, -D + TW, wall, skip=(0, 1, 3, 5))
            bx(-w / 2 + TW, w / 2 - TW, y0 - 0.2, y0 + 0.1, -D + TW, J - TW, 'floor', skip=(2, 3, 4, 5))
            if fl == 1 and J > 0:      # 出挑的樓板樑＋托架
                bx(-w / 2 - 0.03, w / 2 + 0.03, y0 - 0.24, y0, -0.05, J + 0.04, 'beam')
                for px in (-w / 2 + 0.1, w / 2 - 0.1):
                    beam((px, y0 - 0.75, 0.0), (px, y0 - 0.22, J - 0.02), 0.12, 0.12, 'beam', up=(1, 0, 0))
            timber(-w / 2, w / 2, y0, y1, J, holes)
            for side_s in (-1, 1):       # 側牆木樑
                with xf(T(side_s * w / 2, 0, (J - D) / 2) @ RY(side_s * PI / 2)):
                    timber(-(D + J) / 2, (D + J) / 2, y0, y1, 0, [], rails=False, braces=False)
            for k, wx in enumerate(row):
                wins.append((fl, k, wx, y0 + 0.85))
            y = y1
        yT = y
        zfront = J if floors > 1 else 0.0

        # 老闆探頭點
        kw = None
        if keep == 'win' and wins:
            cand = [wn for wn in wins if wn[0] == 1]
            kw = cand[keeper_win if keeper_win is not None else len(cand) // 2]
        for wn in wins:
            fl, k, wx, wy = wn
            is_k = (wn == kw)
            window(wx, wy, 0.9, 1.25, zfront, glazed=not is_k, shut=shut, fbox=(fl == 1 and (is_k or rnd.random() < 0.6)),
                   muntin=not is_k, ang=150 if is_k else None)
            if is_k:
                keeper('keeper_' + kid, (wx, wy + 0.47, zfront + 0.12), side)
        if keep == 'door' and not no_door:
            keeper('keeper_' + kid, (dx, 1.58 + (floor_y - 0.15), 0.12), side)

        # ── 屋頂 ──
        tp = math.tan(math.radians(pitch))
        ov = 0.45
        if roof == 'side':
            zb = -D
            zc = (zfront + zb) / 2
            half = (zfront - zb) / 2
            yr = yT + half * tp
            x0, x1 = -w / 2 - 0.32, w / 2 + 0.32
            n = Vector((0, half, half * tp)).normalized()
            n = Vector((0, 1, tp)).normalized()
            for s in (1, -1):
                ze = zc + s * (half + ov)
                ye = yT - ov * tp
                nn = Vector((0, n.y, s * n.z))
                P = [Vector((x0, ye, ze)), Vector((x1, ye, ze)), Vector((x1, yr, zc)), Vector((x0, yr, zc))]
                hexa(P + [p + nn * 0.16 for p in P], roofm)
                bx(x0, x1, ye - 0.06, ye + 0.12, ze - 0.06 * s, ze + 0.02 * s, 'beam', skip=(1, 3, 5))     # 簷口封板
                for xx in (x0, x1):
                    beam((xx, ye + 0.05, ze), (xx, yr + 0.05, zc), 0.06, 0.22, 'beam', up=(0, 1, 0), skip=(3, 5))
            bx(x0, x1, yr + 0.05, yr + 0.2, zc - 0.13, zc + 0.13, roofm)
            for xs in (-1, 1):       # 山牆
                xa = xs * w / 2
                xb = xa - xs * TW
                prism([(xa, yT, zfront), (xa, yT, zb), (xa, yr, zc)], (xb - xa, 0, 0), wall if ground != 'stone' or floors > 1 else gm)
                with xf(T(xa, 0, zc) @ RY(xs * PI / 2)):
                    bx(-half, half, yT, yT + 0.18, -0.01, 0.05, 'beam', skip=(2,))
                    bx(-0.08, 0.08, yT, yr - 0.1, -0.01, 0.05, 'beam', skip=(0, 1, 2))
                    ym = yT + (yr - yT) * 0.45
                    hw = half * (1 - 0.45)
                    bx(-hw, hw, ym - 0.08, ym + 0.08, -0.01, 0.05, 'beam', skip=(2, 3, 5))
            ch_x = rnd.choice((-1, 1)) * (w / 2 - 1.2)
            ch_z = zc - 0.9
        else:
            zf2 = zfront + 0.45
            zb = -D - 0.35
            half = w / 2
            yr = yT + half * tp
            n0 = Vector((1, 0, 0))
            for s in (-1, 1):
                xe = s * (half + ov)
                ye = yT - ov * tp
                nn = Vector((s, 1 / tp, 0)).normalized() if tp > 0 else Vector((0, 1, 0))
                nn = Vector((s * math.sin(math.atan(tp)), math.cos(math.atan(tp)), 0))
                P = [Vector((xe, ye, zf2)), Vector((xe, ye, zb)), Vector((0, yr, zb)), Vector((0, yr, zf2))]
                hexa(P + [p + nn * 0.16 for p in P], roofm)
                beam((xe, ye + 0.05, zf2), (0, yr + 0.05, zf2), 0.07, 0.24, 'beam', up=(0, 0, 1), skip=(3, 5))
                bx(xe - 0.06, xe + 0.06, ye - 0.08, ye + 0.1, zb, zf2, 'beam', skip=(1, 2))
            bx(-0.13, 0.13, yr + 0.05, yr + 0.2, zb, zf2, roofm)
            for zs, zo in ((zfront, -TW), (-D + TW, -TW)):
                prism([(-half, yT, zs), (half, yT, zs), (0, yr, zs)], (0, 0, zo), wall)
            # 正面山牆木樑＋小閣樓窗
            zz = zfront
            bx(-half, half, yT, yT + 0.18, zz - 0.01, zz + 0.05, 'beam', skip=(2,))
            bx(-0.08, 0.08, yT, yr - 0.1, zz - 0.01, zz + 0.05, 'beam', skip=(0, 1, 2))
            ym = yT + (yr - yT) * 0.55
            hw = half * 0.45
            bx(-hw, hw, ym - 0.08, ym + 0.08, zz - 0.01, zz + 0.05, 'beam', skip=(2, 3, 5))
            for s in (-1, 1):
                beam((s * half * 0.9, yT + 0.18, zz + 0.02), (s * hw * 0.95, ym - 0.08, zz + 0.02), 0.13, 0.06, 'beam', skip=(2, 3, 5))
            ay = yT + 0.35
            for s in (-1, 1):
                bx(s * 0.5 - 0.32, s * 0.5 + 0.32, ay, ay + 0.9, zz + 0.0, zz + 0.04, 'beam')
                bx(s * 0.5 - 0.25, s * 0.5 + 0.25, ay + 0.07, ay + 0.83, zz + 0.04, zz + 0.05, 'win')
                bx(s * 0.5 - 0.02, s * 0.5 + 0.02, ay + 0.07, ay + 0.83, zz + 0.05, zz + 0.07, 'beam')
            ch_x = rnd.choice((-1, 1)) * 1.0
            ch_z = -D * 0.6
        if chimney:
            ytop = yr + 0.7
            bx(ch_x - 0.32, ch_x + 0.32, yT - 0.5, ytop, ch_z - 0.32, ch_z + 0.32, chimney)
            bx(ch_x - 0.4, ch_x + 0.4, ytop, ytop + 0.12, ch_z - 0.4, ch_z + 0.4, 'stone_trim')
        # ── 招牌 ──
        if sym:
            sx = sign_x if sign_x is not None else (dx - dw / 2 - 0.45 if dx > -w / 2 + 1.3 else dx + dw / 2 + 0.45)
            sign(sx, 3.0, 0.0, sym)
        return dict(dx=dx, sw=sw_rng, yT=yT, J=J)


# ───────────────────────── 街道本體 ─────────────────────────
def street():
    x = -20.0
    while x < 200:
        x1 = min(x + 20, 200)
        bx(x, x1, -0.3, -0.02, -16, -4.5, 'ground')
        bx(x, x1, -0.3, -0.02, 5.4, 18, 'ground')
        if x1 > -14 and x < 188.5:
            a, b = max(x, -14), min(x1, 188.5)
            bx(a, b, -0.3, 0.0, -3.6, 4.4, 'cobble')
            bx(a, b, -0.3, 0.12, -4.5, -3.8, 'pave')
            bx(a, b, -0.3, 0.13, -3.8, -3.6, 'curb')
            bx(a, b, -0.3, 0.12, 4.6, 5.4, 'pave')
            bx(a, b, -0.3, 0.13, 4.4, 4.6, 'curb')
        if x < -14:
            bx(x, -14, -0.3, -0.01, -4.5, 5.4, 'ground')
        if x1 > 188.5:
            bx(max(x, 188.5), x1, -0.3, -0.01, -4.5, 5.4, 'ground')
        x = x1


def yard_walls():
    """兩間房子之間較寬的空隙：院牆（石砌＋壓頂）＋木門"""
    for side, lim in (('N', (-14, 188.5)), ('S', (-14, 188.5))):
        ex = sorted(EXT[side] + ([(102.5, 136.5)] if side == 'N' else [(104.0, 138.5)]))
        spans = []
        prev = lim[0]
        for a, b in ex:
            spans.append((prev, a)); prev = max(prev, b)
        spans.append((prev, lim[1]))
        for a, b in spans:
            if b - a < 2.0:
                continue
            a2, b2 = a + 0.9, b - 0.9
            if b2 - a2 < 1.0:
                continue
            with xf(frame(side, 0)):
                if side == 'S':
                    a2, b2 = -b2, -a2
                gx = (a2 + b2) / 2 + (0.0 if b2 - a2 < 4 else rnd.uniform(-1, 1))
                holes = [(gx - 0.6, gx + 0.6, 0, 1.6)] if b2 - a2 > 2.6 else []
                wall_holes(a2, b2, 0, 1.75, -0.45, 0, holes, 'stone')
                bx(a2 - 0.03, b2 + 0.03, 1.75, 1.88, -0.5, 0.05, 'stone_trim')
                if holes:
                    bx(gx - 0.58, gx + 0.58, 0.05, 1.55, -0.3, -0.24, 'wood')
                    for yy in (0.4, 1.2):
                        bx(gx - 0.55, gx + 0.55, yy - 0.05, yy + 0.05, -0.24, -0.21, 'beam')



def lamp(i, x, z=-3.9):
    nm = f'lamp_{i}'
    with target(nm):
        ORIGIN[nm] = (x, 0, z)
        with xf(T(x, 0, z)):
            cyl((0, 0.12, 0), (0, 0.42, 0), 0.16, 0.11, n=8, mat='iron')
            cyl((0, 0.42, 0), (0, 2.55, 0), 0.055, 0.045, n=8, mat='iron', caps=False)
            sphere((0, 2.58, 0), 0.07, 'iron', seg=6, rings=4)
            # 燈籠
            bx(-0.17, 0.17, 2.6, 2.64, -0.17, 0.17, 'iron')
            for sx in (-1, 1):
                for sz in (-1, 1):
                    bx(sx * 0.15 - 0.02, sx * 0.15 + 0.02, 2.64, 2.98, sz * 0.15 - 0.02, sz * 0.15 + 0.02, 'iron', skip=(0, 1))
            bx(-0.13, 0.13, 2.64, 2.98, -0.13, 0.13, 'lamp_glow')
            cyl((0, 2.98, 0), (0, 3.0, 0), 0.2, n=4, mat='iron', smooth=False, phase=PI / 4)
            cyl((0, 3.0, 0), (0, 3.16, 0), 0.19, 0.03, n=4, mat='iron', smooth=False, phase=PI / 4)
    ANCH[nm] = dict(pos=[x, 0, z], yaw=0.0)


ORIGIN = {}


def oven():
    with target('oven'):
        ORIGIN['oven'] = (0.9, 0, -3.3)
        with xf(T(0.9, 0, -3.3)):
            bx(-0.72, 0.72, 0, 0.58, -0.66, 0.66, 'brick')
            bx(-0.76, 0.76, 0.56, 0.62, -0.7, 0.7, 'stone_trim')
            sphere((0, 0.6, -0.05), (0.66, 0.72, 0.62), 'brick', seg=12, rings=6)
            # 窯口：前方的磚框，中間是黑的洞（中心 y=0.82、z≈+0.64）
            wall_holes(-0.4, 0.4, 0.6, 1.18, 0.34, 0.66, [(-0.2, 0.2, 0.62, 1.02)], 'brick')
            bx(-0.44, 0.44, 1.14, 1.22, 0.32, 0.7, 'stone_trim')
            bx(-0.2, 0.2, 0.62, 1.02, 0.3, 0.635, 'soot')
            bx(-0.26, 0.26, 0.58, 0.63, 0.5, 0.78, 'stone_trim')
            cyl((0, 1.0, -0.4), (0, 1.75, -0.4), 0.11, n=8, mat='brick')
            cyl((0, 1.75, -0.4), (0, 1.8, -0.4), 0.15, n=8, mat='stone_trim')
    ANCH['oven'] = dict(pos=[0.9, 0, -3.3], yaw=PI, mouth=[0.9, 0.82, -2.66])
    # 窯旁的柴堆（不屬於 oven）
    for k in range(6):
        yy = 0.12 + (k // 3) * 0.17
        zz = -3.7 + (k % 3) * 0.17 + (0.08 if k >= 3 else 0)
        cyl((1.75, yy, zz), (2.45, yy, zz), 0.085, n=6, mat='bark')


def stairs():
    with target('stairs'):
        ORIGIN['stairs'] = (41.5, 0, -3.2)
        d = 1.6 / 3
        for k in range(3):
            z0 = -2.4 - k * d
            bx(39.9, 43.1, k * 0.12, (k + 1) * 0.12, -4.0, z0, 'stone_step')
            bx(39.9, 43.1, (k + 1) * 0.12 - 0.035, (k + 1) * 0.12 + 0.005, z0 - 0.0, z0 + 0.04, 'stone_grey')
        # 右端缺角後殘留的石塊（後半段還在）
        bx(43.1, 44.0, 0, 0.36, -4.0, -3.47, 'stone_step')
        bx(43.1, 44.0, 0, 0.24, -3.47, -3.36, 'stone_step')
        bx(43.15, 43.9, 0, 0.05, -2.55, -3.36, 'stone_grey')
    ANCH['stairs'] = dict(pos=[41.5, 0, -3.2], yaw=PI, x=[39.9, 43.1], z=[-4.0, -2.4], step_h=0.12)
    # 花店門口的平台（花店的一部分）
    bx(39.9, 44.0, 0, 0.36, -4.5, -4.0, 'stone_step')
    bx(39.9, 44.0, 0.33, 0.36, -4.04, -3.98, 'stone_trim')
    # 碎塊（獨立物件，幾何以修好後的位置為準，物件放在掉落的位置）
    with target('step_broken'):
        ORIGIN['step_broken'] = (43.55, 0.12, -3.0)
        bx(43.1, 44.0, -0.005, 0.245, -3.35, -2.65, 'stone_step')
        bx(43.1, 44.0, 0.215, 0.245, -2.69, -2.65, 'stone_trim')
    ANCH['step_broken'] = dict(pos=[43.4, 0.06, -2.85], rot=[0.2, 0.3, -0.35], yaw=0.3,
                               fixed_pos=[43.55, 0.12, -3.0], fixed_rot=[0, 0, 0])


def flower_stall():
    with target('flower_stall'):
        ORIGIN['flower_stall'] = (37.3, 0, -3.2)
        with xf(T(37.3, 0, -3.2)):
            bx(-0.8, 0.8, 0.72, 0.78, -0.4, 0.4, 'wood')
            for sx in (-1, 1):
                for sz in (-1, 1):
                    bx(sx * 0.74 - 0.04, sx * 0.74 + 0.04, 0, 0.72, sz * 0.34 - 0.04, sz * 0.34 + 0.04, 'beam')
            bx(-0.76, 0.76, 0.18, 0.22, -0.36, 0.36, 'wood')
            # 後方階梯式層架
            box((0, 1.0, -0.28), (1.5, 0.05, 0.3), 'wood', rot=(0.3, 0, 0))
            for k in range(5):
                x = -0.6 + k * 0.3
                h = 0.32 if k % 2 else 0.26
                cyl((x, 0.78, 0.08), (x, 0.78 + h, 0.08), 0.11, 0.13, n=8, mat='iron' if k % 2 else 'wood')
                sphere((x, 0.78 + h + 0.1, 0.08), (0.16, 0.12, 0.15), 'hedge', seg=6, rings=3, jitter=0.2, rnd=rnd)
                fm = FLOWERS[k % len(FLOWERS)]
                for j in range(3):
                    sphere((x + rnd.uniform(-0.08, 0.08), 0.78 + h + 0.18 + rnd.uniform(0, 0.06), 0.08 + rnd.uniform(-0.07, 0.07)),
                           0.06, fm, seg=5, rings=3, jitter=0.2, rnd=rnd)
            for k in range(4):
                x = -0.55 + k * 0.37
                sphere((x, 1.15, -0.25), (0.15, 0.1, 0.12), FLOWERS[(k + 2) % 5], seg=6, rings=3, jitter=0.2, rnd=rnd)
            # 地上的花桶
            for k, (x, z) in enumerate(((-1.05, 0.2), (1.05, 0.25), (0.95, -0.3))):
                cyl((x, 0, z), (x, 0.38, z), 0.17, 0.2, n=8, mat='wood')
                sphere((x, 0.5, z), (0.24, 0.16, 0.22), 'hedge', seg=6, rings=3, jitter=0.2, rnd=rnd)
                sphere((x, 0.6, z), (0.18, 0.1, 0.16), FLOWERS[k], seg=6, rings=3, jitter=0.25, rnd=rnd)
    ANCH['flower_stall'] = dict(pos=[37.3, 0, -3.2], yaw=PI)


def barrel(c, r=0.33, h=0.9, axis='y'):
    c = Vector(c)
    if axis == 'y':
        a, m, b = c, c + Vector((0, h / 2, 0)), c + Vector((0, h, 0))
    else:
        a, m, b = c - Vector((h / 2, 0, 0)), c, c + Vector((h / 2, 0, 0))
    cyl(a, m, r * 0.86, r, n=10, mat='wood', caps=True)
    cyl(m, b, r, r * 0.86, n=10, mat='wood', caps=True)
    for t in (0.1, 0.9):
        p = a.lerp(b, t)
        q = a.lerp(b, t + 0.06)
        cyl(p, q, r * 0.9 + 0.01, n=10, mat='iron', caps=False)


def table(cx, cz, w=1.6, d=0.8, h=0.76, benches=True):
    bx(cx - w / 2, cx + w / 2, h - 0.06, h, cz - d / 2, cz + d / 2, 'wood')
    for sx in (-1, 1):
        beam((cx + sx * (w / 2 - 0.15), 0, cz - d / 2 + 0.08), (cx + sx * (w / 2 - 0.15), h - 0.06, cz + d / 2 - 0.08), 0.08, 0.08, 'beam', up=(1, 0, 0))
        beam((cx + sx * (w / 2 - 0.15), 0, cz + d / 2 - 0.08), (cx + sx * (w / 2 - 0.15), h - 0.06, cz - d / 2 + 0.08), 0.08, 0.08, 'beam', up=(1, 0, 0))
    if benches:
        for sz in (-1, 1):
            z = cz + sz * (d / 2 + 0.3)
            bx(cx - w / 2, cx + w / 2, 0.42, 0.47, z - 0.15, z + 0.15, 'wood')
            for sx in (-1, 1):
                bx(cx + sx * (w / 2 - 0.15) - 0.04, cx + sx * (w / 2 - 0.15) + 0.04, 0, 0.42, z - 0.12, z + 0.12, 'beam')


def crate_box(c, s=0.6, mat='wood'):
    x, y, z = c
    h = s / 2
    bx(x - h + 0.02, x + h - 0.02, y, y + s - 0.02, z - h + 0.02, z + h - 0.02, mat)
    for sx in (-1, 1):
        for sz in (-1, 1):
            bx(x + sx * h - 0.035, x + sx * h + 0.035, y, y + s, z + sz * h - 0.035, z + sz * h + 0.035, 'beam')


# ───────────────────────── 特殊商店 ─────────────────────────
def build_bakery():
    house('bakery', 'N', 0, 7, D=6.5, floors=2, roof='side', wall='plaster_cream', roofm='roof_red', shut='shut_brown',
          sym='bread', keep='door', door_x=-2.0, ground='stone', awn=('linen_red', 'linen_white'), sign_x=-0.85)
    with xf(frame('N', 0)):
        KEEP['keeper_bakery'] = ((-2.0, 1.55, -4.38), PI)
        # 窗台外加寬的擱板，擺麵包
        bx(-0.05, 2.95, 0.84, 0.9, 0.0, 0.4, 'wood')
        for k in range(7):
            x = 0.2 + k * 0.38
            sphere((x, 0.97, 0.22 + (0.06 if k % 2 else -0.04)), (0.16, 0.08, 0.1) if k % 3 else (0.12, 0.1, 0.12), 'bread', seg=8, rings=4)
        bx(0.15, 2.75, 0.9, 0.93, 0.05, 0.35, 'linen_white')
        # 門邊的長椅＋麵粉袋
        bx(-3.3, -2.75, 0.0, 0.45, 0.05, 0.45, 'wood')
        sphere((-3.05, 0.6, 0.25), (0.22, 0.2, 0.18), 'linen_white', seg=8, rings=4, jitter=0.08, rnd=rnd)
    oven()


def build_flower():
    house('flower', 'N', 40, 8, D=6.5, floors=2, roof='front', wall='plaster_pink', roofm='roof_red', shut='shut_green',
          sym='flower', keep='door', door_x=1.5, ground='stone', floor_y=0.36, awn=('linen_green', 'linen_white'))
    with xf(frame('N', 40)):
        KEEP['keeper_flower'] = ((41.5, 1.95, -4.35), PI)
        # 牆邊花盆
        for x in (-3.6, 3.65):
            cyl((x, 0, 0.3), (x, 0.45, 0.3), 0.22, 0.26, n=8, mat='brick')
            sphere((x, 0.62, 0.3), (0.32, 0.26, 0.3), 'hedge', seg=7, rings=4, jitter=0.2, rnd=rnd)
            sphere((x, 0.8, 0.3), (0.22, 0.12, 0.2), 'flower_pink', seg=6, rings=3, jitter=0.2, rnd=rnd)
    stairs()
    flower_stall()


def build_crafter():
    house('crafter', 'N', 80, 8, D=6.5, floors=2, roof='side', wall='plaster_ochre', roofm='roof_slate', shut='shut_blue',
          sym='musicbox', keep=None, open_front=True, shopwin=False, no_door=True, sign_x=-3.75, ground='stone', pitch=48)
    with xf(frame('N', 80)):
        # 折疊木門板（收在兩側）
        L = 0.6
        for s in (-1, 1):
            p = Vector((s * 3.5, 1.45, 0.0))
            for k in range(3):
                a = math.radians(18)
                d = Vector((-s * math.sin(a), 0, math.cos(a) if k % 2 == 0 else -math.cos(a)))
                q = p + d * L
                beam(p, q, 0.05, 2.7, 'shut_blue', up=(0, 1, 0))
                p = q
        # 室內：隔間後牆、層架、櫃台
        bx(-3.7, 3.7, 0.15, 3.0, -3.25, -3.0, 'interior')
        bx(-3.7, -3.45, 0.15, 3.0, -3.0, -0.3, 'interior')
        bx(3.45, 3.7, 0.15, 3.0, -3.0, -0.3, 'interior')
        bx(-3.7, 3.7, 2.95, 3.0, -3.0, -0.3, 'interior')
        for k in range(3):
            yy = 1.25 + k * 0.5
            bx(-3.2, 3.2, yy - 0.04, yy, -3.0, -2.68, 'wood')
            for x in (-3.0, 0.0, 3.0):
                beam((x, yy - 0.3, -3.0), (x, yy - 0.04, -2.75), 0.05, 0.05, 'beam', up=(1, 0, 0))
            x = -3.0
            while x < 2.95:
                kind = rnd.random()
                if kind < 0.35:
                    r = rnd.uniform(0.09, 0.15)
                    _sym_gear((x + r, yy + r + 0.03, -2.84), r, 'gilt', 0.05, 6)
                    x += 2 * r + 0.12
                elif kind < 0.6:
                    hgt = rnd.uniform(0.26, 0.38)
                    bx(x, x + 0.24, yy, yy + hgt, -2.95, -2.78, 'beam')
                    cyl((x + 0.12, yy + hgt * 0.6, -2.78), (x + 0.12, yy + hgt * 0.6, -2.76), 0.09, n=10, mat='paper')
                    cyl((x + 0.12, yy + hgt * 0.6, -2.775), (x + 0.12, yy + hgt * 0.6, -2.765), 0.1, n=10, mat='gilt', caps=False)
                    x += 0.34
                else:
                    s = rnd.uniform(0.14, 0.24)
                    m = rnd.choice(['wood', 'paint_red', 'paint_blue', 'paint_green', 'beam'])
                    bx(x, x + s, yy, yy + s * 0.7, -2.92, -2.92 + s * 0.8, m)
                    bx(x - 0.005, x + s + 0.005, yy + s * 0.7 - 0.02, yy + s * 0.7 + 0.005, -2.925, -2.915 + s * 0.8, 'gilt')
                    x += s + 0.1
        # 櫃台：x 78.3～81.7、z −4.0～−4.9（本地 0.5～−0.4），頂面 1.0
        bx(-1.7, 1.7, 0.15, 0.95, -0.4, 0.5, 'wood')
        bx(-1.75, 1.75, 0.95, 1.0, -0.42, 0.52, 'beam')
        for x in (-1.2, 0, 1.2):
            bx(x - 0.03, x + 0.03, 0.2, 0.9, 0.5, 0.52, 'beam')
        cyl((1.45, 1.0, 0.25), (1.45, 1.05, 0.25), 0.07, n=8, mat='gilt')
        cyl((1.45, 1.05, 0.25), (1.45, 1.2, 0.25), 0.025, n=6, mat='linen_white')
        sphere((1.45, 1.24, 0.25), (0.02, 0.04, 0.02), 'warm_glow', seg=5, rings=3)
        # 室內的吊燈（暖光）
        for x in (-1.8, 1.8):
            bx(x - 0.01, x + 0.01, 2.45, 2.95, -1.4, -1.38, 'iron')
            bx(x - 0.14, x + 0.14, 2.15, 2.45, -1.53, -1.25, 'iron')
            bx(x - 0.11, x + 0.11, 2.17, 2.43, -1.5, -1.28, 'warm_glow')
        # 工作檯＋工具
        bx(-3.3, -2.0, 0.15, 0.9, -2.4, -1.6, 'wood')
        _sym_gear((-2.6, 0.97, -2.0), 0.12, 'gilt', 0.04, 8)
    KEEP['keeper_crafter'] = ((80.0, 1.6, -5.0), PI)
    ANCH['crafter_counter'] = dict(pos=[80.0, 1.0, -4.2], yaw=PI, note='音樂盒放這裡')


def build_tavern():
    house('tavern', 'N', 98, 9, D=7.0, floors=2, roof='side', wall='plaster_white', roofm='roof_brown', shut='shut_red',
          sym='mug', keep='door', door_x=-1.6, ground='stone', pitch=42)
    with xf(frame('N', 98)):
        for x in (-2.75, -0.45):
            barrel((x, 0.12, 0.5), r=0.32, h=0.85)
        table(2.4, 1.15, w=1.6, d=0.75)
        cyl((2.0, 0.76, 1.15), (2.0, 0.92, 1.15), 0.05, n=8, mat='gilt')
    ANCH['tavern_table'] = dict(pos=[100.4, 0.76, -3.35], yaw=PI)


def build_cottage():
    cx, w, D = 160.0, 7.0, 4.9
    EXT['N'].append((cx - w / 2, cx + w / 2))
    with xf(T(cx, 0, -6.0)):
        hW = 2.55
        fy = 0.35
        # 石基礎
        bx(-w / 2 - 0.05, w / 2 + 0.05, 0, fy, -D - 0.05, 0.05, 'stone')
        holes = [(-2.1, -1.1, fy, 2.35), (0.1, 1.5, 0.95, 2.05)]
        wall_holes(-w / 2, w / 2, fy, hW, -TW, 0, holes, 'logwood')
        bx(-w / 2, -w / 2 + TW, fy, hW, -D, -TW, 'logwood')
        bx(w / 2 - TW, w / 2, fy, hW, -D, -TW, 'logwood')
        bx(-w / 2, w / 2, fy, hW, -D, -D + TW, 'logwood')
        for sx in (-1, 1):       # 角柱
            bx(sx * w / 2 - 0.12, sx * w / 2 + 0.12, fy, hW, -0.12, 0.08, 'beam')
            bx(sx * w / 2 - 0.12, sx * w / 2 + 0.12, fy, hW, -D - 0.08, -D + 0.12, 'beam')
        bx(-w / 2 - 0.05, w / 2 + 0.05, hW - 0.2, hW, -0.1, 0.08, 'beam')
        bx(-w / 2 + TW, w / 2 - TW, fy - 0.02, fy + 0.04, -D + TW, -TW, 'floor')
        bx(-w / 2 + TW, w / 2 - TW, hW - 0.12, hW, -D + TW, -TW, 'floor')   # 天花板
        # 門
        door(-1.6, 1.0, 2.0 + fy, 0, 'shut_green', trim='beam', opened=0)
        # 真的窗洞：中心 x=+0.8、y=1.5，1.4×1.1，木窗框＋十字窗櫺，沒有玻璃
        x0, x1, y0, y1 = 0.1, 1.5, 0.95, 2.05
        bx(x0 - 0.1, x0, y0 - 0.05, y1 + 0.05, -TW, 0.05, 'beam')
        bx(x1, x1 + 0.1, y0 - 0.05, y1 + 0.05, -TW, 0.05, 'beam')
        bx(x0 - 0.1, x1 + 0.1, y1, y1 + 0.12, -TW, 0.06, 'beam')
        bx(x0 - 0.15, x1 + 0.15, y0 - 0.1, y0, -TW, 0.14, 'beam')
        bx(0.77, 0.83, y0, y1, -0.2, -0.12, 'beam')
        bx(x0, x1, 1.47, 1.53, -0.2, -0.12, 'beam')
        for s in (-1, 1):
            a = math.radians(158)
            hx = x0 - 0.1 if s < 0 else x1 + 0.1
            d = Vector((math.cos(a), 0, math.sin(a))) if s < 0 else Vector((-math.cos(a), 0, math.sin(a)))
            c = Vector((hx, 1.5, 0.07)) + d * 0.36
            box(c, (0.72, 1.15, 0.04), 'shut_green', rot=(0, -a if s < 0 else a, 0))
        flowerbox(0.8, 0.85, 0.0, 1.3, 'shut_green')
        # 屋頂（屋脊沿街，坡度 40°）
        tp = math.tan(math.radians(40))
        zc, half = -D / 2, D / 2
        yr = hW + half * tp
        ov = 0.5
        for s in (1, -1):
            ze = zc + s * (half + ov)
            ye = hW - ov * tp
            nn = Vector((0, 1, s * tp)).normalized()
            P = [Vector((-w / 2 - 0.35, ye, ze)), Vector((w / 2 + 0.35, ye, ze)), Vector((w / 2 + 0.35, yr, zc)), Vector((-w / 2 - 0.35, yr, zc))]
            hexa(P + [p + nn * 0.16 for p in P], 'roof_brown')
            bx(-w / 2 - 0.35, w / 2 + 0.35, ye - 0.06, ye + 0.12, ze - 0.06 * s, ze + 0.02 * s, 'beam')
        bx(-w / 2 - 0.35, w / 2 + 0.35, yr + 0.05, yr + 0.2, zc - 0.13, zc + 0.13, 'roof_brown')
        for xs in (-1, 1):
            prism([(xs * w / 2, hW, 0), (xs * w / 2, hW, -D), (xs * w / 2, yr, zc)], (-xs * TW, 0, 0), 'logwood')
        bx(-2.3, -1.7, hW - 0.3, yr + 0.8, zc - 1.0, zc - 0.4, 'stone')
        # 老虎窗
        bx(1.3, 2.5, hW, hW + 1.2, -0.7, -0.1, 'logwood')
        bx(1.5, 2.3, hW + 0.25, hW + 0.95, -0.1, -0.08, 'win')
        bx(1.86, 1.94, hW + 0.25, hW + 0.95, -0.08, -0.05, 'beam')
        prism([(1.2, hW + 1.2, 0.05), (2.6, hW + 1.2, 0.05), (1.9, hW + 1.75, 0.05)], (0, 0, -1.2), 'roof_brown')
        # 屋內：餐桌（白桌布、花、燭台）、椅子、吊燈、壁爐
        tx, tz, th = 0.8, -1.85, fy + 0.76
        bx(tx - 0.7, tx + 0.7, th - 0.05, th, tz - 0.42, tz + 0.42, 'wood')
        for sx in (-1, 1):
            for sz in (-1, 1):
                bx(tx + sx * 0.6 - 0.04, tx + sx * 0.6 + 0.04, fy, th - 0.05, tz + sz * 0.33 - 0.04, tz + sz * 0.33 + 0.04, 'beam')
        bx(tx - 0.78, tx + 0.78, th, th + 0.01, tz - 0.5, tz + 0.5, 'linen_white')
        bx(tx - 0.78, tx + 0.78, th - 0.25, th + 0.005, tz + 0.495, tz + 0.505, 'linen_white')
        bx(tx - 0.78, tx + 0.78, th - 0.25, th + 0.005, tz - 0.505, tz - 0.495, 'linen_white')
        bx(tx - 0.785, tx - 0.775, th - 0.25, th + 0.005, tz - 0.5, tz + 0.5, 'linen_white')
        bx(tx + 0.775, tx + 0.785, th - 0.25, th + 0.005, tz - 0.5, tz + 0.5, 'linen_white')
        cyl((tx - 0.15, th, tz), (tx - 0.15, th + 0.2, tz), 0.06, 0.05, n=8, mat='paint_blue')
        sphere((tx - 0.15, th + 0.24, tz), (0.13, 0.08, 0.12), 'hedge', seg=6, rings=3, jitter=0.2, rnd=rnd)
        for k, fm in enumerate(('flower_red', 'flower_yellow', 'flower_pink', 'flower_white')):
            a = k * PI / 2
            sphere((tx - 0.15 + 0.07 * math.cos(a), th + 0.3, tz + 0.07 * math.sin(a)), 0.045, fm, seg=5, rings=3)
        for dx_ in (0.25, 0.42):
            cyl((tx + dx_, th, tz - 0.05), (tx + dx_, th + 0.03, tz - 0.05), 0.06, n=8, mat='gilt')
            cyl((tx + dx_, th + 0.03, tz - 0.05), (tx + dx_, th + 0.22, tz - 0.05), 0.015, n=6, mat='gilt')
            cyl((tx + dx_, th + 0.22, tz - 0.05), (tx + dx_, th + 0.34, tz - 0.05), 0.018, n=6, mat='linen_white')
            sphere((tx + dx_, th + 0.37, tz - 0.05), (0.014, 0.03, 0.014), 'warm_glow', seg=5, rings=3)
        for k, (px, pz) in enumerate(((tx - 0.35, tz + 0.1), (tx + 0.3, tz - 0.1))):
            cyl((px, th + 0.0, pz), (px, th + 0.015, pz), 0.11, n=10, mat='linen_white')
        for sz in (-1, 1):
            cz = tz + sz * 0.7
            bx(tx - 0.22, tx + 0.22, fy + 0.45, fy + 0.5, cz - 0.2, cz + 0.2, 'wood')
            bx(tx - 0.22, tx + 0.22, fy + 0.5, fy + 1.0, cz + sz * 0.17, cz + sz * 0.21, 'wood')
            for sx in (-1, 1):
                for sz2 in (-1, 1):
                    bx(tx + sx * 0.18 - 0.025, tx + sx * 0.18 + 0.025, fy, fy + 0.45, cz + sz2 * 0.16 - 0.025, cz + sz2 * 0.16 + 0.025, 'beam')
        bx(tx - 0.01, tx + 0.01, 1.85, hW - 0.12, tz - 0.01, tz + 0.01, 'iron')
        cyl((tx, 1.78, tz), (tx, 1.85, tz), 0.22, 0.1, n=8, mat='iron')
        sphere((tx, 1.74, tz), (0.08, 0.06, 0.08), 'warm_glow', seg=6, rings=4)
        # 壁爐（後牆）
        bx(-1.6, -0.2, fy, 1.4, -D + TW, -D + 0.8, 'stone')
        bx(-1.3, -0.5, fy, 0.95, -D + 0.75, -D + 0.81, 'soot')
        bx(-1.25, -0.55, fy + 0.02, fy + 0.25, -D + 0.6, -D + 0.75, 'warm_glow')
        bx(-1.7, -0.1, 1.4, 1.5, -D + TW, -D + 0.9, 'wood')
        # 後牆的掛畫／餐具架
        bx(1.4, 2.8, 1.1, 1.14, -D + TW, -D + 0.55, 'wood')
        bx(1.4, 2.8, 1.6, 1.64, -D + TW, -D + 0.55, 'wood')
        for k in range(5):
            cyl((1.55 + k * 0.28, 1.14, -D + 0.42), (1.55 + k * 0.28, 1.37, -D + 0.38), 0.1, n=10, mat='linen_white' if k % 2 else 'paint_blue')
        # 前院 1.5 m 小花園＋矮籬笆
        bx(-w / 2, w / 2, -0.02, 0.06, 0.0, 1.5, 'ground')
        bx(-2.1, -1.1, 0.0, 0.08, 0.0, 1.5, 'stone_step')
        for x in (-3.0, -2.5, 0.2, 0.9, 1.6, 2.4, 3.1):
            sphere((x, 0.2, 0.7 + rnd.uniform(-0.2, 0.3)), (0.3, 0.25, 0.28), 'hedge', seg=6, rings=4, jitter=0.2, rnd=rnd)
            sphere((x + 0.05, 0.4, 0.75), (0.18, 0.1, 0.16), rnd.choice(FLOWERS), seg=6, rings=3, jitter=0.25, rnd=rnd)
        for x0_, x1_ in ((-w / 2, -2.15), (-1.05, w / 2)):
            n = max(1, int((x1_ - x0_) / 0.6))
            for k in range(n + 1):
                x = x0_ + (x1_ - x0_) * k / n
                bx(x - 0.04, x + 0.04, 0, 0.85, 1.41, 1.49, 'wood')
                prism([(x - 0.04, 0.85, 1.41), (x + 0.04, 0.85, 1.41), (x, 0.92, 1.41)], (0, 0, 0.08), 'wood')
            for yy in (0.3, 0.65):
                bx(x0_, x1_, yy - 0.04, yy + 0.04, 1.49, 1.53, 'wood')
        # 院門（開著）
        box((-2.1 + 0.42 * math.cos(math.radians(60)), 0.45, 1.45 + 0.42 * math.sin(math.radians(60))), (0.84, 0.7, 0.04), 'wood', rot=(0, -math.radians(60), 0))
    KEEP['keeper_cottage'] = ((160.8, 1.55, -5.85), PI)
    ANCH['cottage_window'] = dict(pos=[160.8, 1.5, -6.0], yaw=PI, size=[1.4, 1.1])
    ANCH['cottage_door'] = dict(pos=[158.4, 0.35, -6.0], yaw=PI)


def build_lane():
    for side, z, a, b in (('N', -4.8, 103.3, 135.7), ('S', 5.8, 104.8, 137.7)):
        bx(a, b, 0, 0.85, z - 0.25, z + 0.25, 'stone')
        bx(a - 0.03, b + 0.03, 0.85, 0.97, z - 0.3, z + 0.3, 'stone_trim')
        for x in range(int(a) + 4, int(b), 6):
            bx(x - 0.3, x + 0.3, 0, 1.15, z - 0.3, z + 0.3, 'stone')
            bx(x - 0.34, x + 0.34, 1.15, 1.25, z - 0.34, z + 0.34, 'stone_trim')
        bx(a, b, -0.02, 0.04, (z - 0.3) if side == 'S' else (z - 8), (z + 8) if side == 'S' else (z + 0.3), 'ground')
    # 路上的落葉堆
    for k in range(18):
        x = 108 + rnd.uniform(0, 24)
        z = rnd.choice((-3.0, 3.8)) + rnd.uniform(-0.5, 0.5)
        if abs(x - 120) < 2 and abs(z) < 2.5:
            continue
        sphere((x, 0.0, z), (rnd.uniform(0.3, 0.7), 0.06, rnd.uniform(0.3, 0.6)), rnd.choice(('foliage', 'foliage2')), seg=6, rings=3, jitter=0.25, rnd=rnd)
    # 倒在路中間的枯樹幹（沿 Z 橫躺，中心 (120, 0.3, 0.4)，總長 3.6）
    for nm, z0, z1 in (('log_L', -1.4, 0.4), ('log_R', 0.4, 2.2)):
        with target(nm):
            zc = (z0 + z1) / 2
            ORIGIN[nm] = (120, 0.3, zc)
            cyl((120, 0.3, z0), (120, 0.3, z1), 0.3 if nm == 'log_L' else 0.28, 0.28 if nm == 'log_L' else 0.26, n=12, mat='bark', caps=False)
            zcap = z0 if nm == 'log_L' else z1
            zbrk = z1 if nm == 'log_L' else z0
            cyl((120, 0.3, zcap), (120, 0.3, zcap + (0.01 if nm == 'log_L' else -0.01)), 0.3, n=12, mat='woodend')
            cyl((120, 0.3, zbrk), (120, 0.3, zbrk + (-0.01 if nm == 'log_L' else 0.01)), 0.28, n=12, mat='woodend')
            s = 1 if nm == 'log_L' else -1
            for k in range(5):     # 斷口的木刺
                a = 2 * PI * k / 5 + 0.3
                p = Vector((120 + 0.18 * math.cos(a), 0.3 + 0.18 * math.sin(a), zbrk))
                prism([p + Vector((-0.06, -0.04, 0)), p + Vector((0.06, -0.04, 0)), p + Vector((0, 0.06, 0))],
                      (0.02 * math.cos(a), 0.02 * math.sin(a), s * rnd.uniform(0.08, 0.18)), 'woodend')
            zb = zc + rnd.uniform(-0.4, 0.4)
            cyl((120, 0.45, zb), (120.55, 0.75, zb + 0.2), 0.07, 0.03, n=6, mat='bark')
        ANCH[nm] = dict(pos=[120, 0.3, round((z0 + z1) / 2, 3)], yaw=0.0, axis='z', length=1.8, radius=0.3)
    with target('crate'):
        ORIGIN['crate'] = (116.5, 0, -2.6)
        crate_box((116.5, 0, -2.6), 0.6)
        for yy in (0.18, 0.4):
            for sz in (-1, 1):
                bx(116.2, 116.8, yy - 0.04, yy + 0.04, -2.6 + sz * 0.3 - 0.01, -2.6 + sz * 0.3 + 0.01, 'beam')
    ANCH['crate'] = dict(pos=[116.5, 0, -2.6], yaw=0.0, top_y=0.6)


def build_gate():
    X0, X1 = 188.5, 191.5
    zc = 0.4
    oz0, oz1 = zc - 2.5, zc + 2.5
    spring = 3.5            # 拱起點，頂 6.0
    H = 9.0
    # 兩側牆（塔樓以外）
    bx(X0, X1, 0, H, -14, oz0, 'stone_grey')
    bx(X0, X1, 0, H, oz1, 16, 'stone_grey')
    # 拱上方：分段條帶
    n = 12
    for k in range(n):
        a0, a1 = PI * k / n, PI * (k + 1) / n
        za, zb = zc - 2.5 * math.cos(a0), zc - 2.5 * math.cos(a1)
        ya, yb = spring + 2.5 * math.sin(a0), spring + 2.5 * math.sin(a1)
        P = [(X0, ya, za), (X0, yb, zb), (X0, H, zb), (X0, H, za)]
        hexa([Vector(p) for p in P] + [Vector((X1, p[1], p[2])) for p in P], 'stone_grey')
        # 拱石
        za2, zb2 = zc - 3.0 * math.cos(a0), zc - 3.0 * math.cos(a1)
        ya2, yb2 = spring + 3.0 * math.sin(a0), spring + 3.0 * math.sin(a1)
        P = [(X0 - 0.12, ya, za), (X0 - 0.12, yb, zb), (X0 - 0.12, yb2, zb2), (X0 - 0.12, ya2, za2)]
        hexa([Vector(p) for p in P] + [Vector((X0 + 0.02, p[1], p[2])) for p in P], 'stone_trim')
    for z in (oz0 - 0.5, oz1):
        bx(X0 - 0.12, X0 + 0.02, 0, spring, z, z + 0.5, 'stone_trim')
    # 城垛（兩面）
    for xa, xb in ((X0 - 0.05, X0 + 0.5), (X1 - 0.5, X1 + 0.05)):
        z = -14.0
        while z < 16:
            if not (-8.6 < z < -2.6 or 3.4 < z < 9.4):
                bx(xa, xb, H, H + 1.0, z, min(z + 0.9, 16), 'stone_grey')
            z += 1.6
    bx(X0 - 0.15, X1 + 0.15, H - 0.2, H, -14, 16, 'stone_trim')
    # 兩側塔樓
    for tz in (-5.6, 6.4):
        bx(X0 - 1.2, X1 + 1.0, 0, 12.5, tz - 2.8, tz + 2.8, 'stone_grey')
        bx(X0 - 1.35, X1 + 1.15, 12.5, 12.8, tz - 2.95, tz + 2.95, 'stone_trim')
        cyl((190.0, 12.8, tz), (190.0, 16.8, tz), 4.4, 0.0, n=4, mat='roof_slate', smooth=False, phase=PI / 4)
        cyl((190.0, 16.7, tz), (190.0, 17.6, tz), 0.04, n=4, mat='iron', smooth=False)
        for yy in (4.0, 8.0):
            for dz in (-0.8, 0.8):
                bx(X0 - 1.25, X0 - 1.2, yy, yy + 1.0, tz + dz - 0.12, tz + dz + 0.12, 'soot')
        bx(X0 - 1.3, X0 - 1.15, 0, 0.6, tz - 2.85, tz + 2.85, 'stone_trim')
    # 門上的旗座
    for z in (zc - 1.5, zc + 1.5):
        beam((X0 - 0.1, 6.9, z), (X0 - 0.9, 7.6, z), 0.06, 0.06, 'iron', up=(0, 0, 1))
        bx(X0 - 0.12, X0, 6.6, 7.1, z - 0.1, z + 0.1, 'iron')
        sphere((X0 - 0.95, 7.65, z), 0.06, 'gilt', seg=6, rings=4)
    beam((X0 - 0.4, 7.15, zc - 2.0), (X0 - 0.4, 7.15, zc + 2.0), 0.05, 0.05, 'iron', up=(1, 0, 0))
    # 兩扇厚木門（關著，原點在門軸）
    for nm, s, hz in (('gate_door_L', 1, oz0), ('gate_door_R', -1, oz1)):
        with target(nm):
            ORIGIN[nm] = (190.0, 0, hz)
            dz0, dz1 = sorted((hz, zc))
            gx0, gx1 = 189.85, 190.15
            bx(gx0, gx1, 0, spring, dz0, dz1, 'wood')
            m = 6
            for k in range(m):
                # 拱頂部分：這扇門那一半的拱
                a0 = PI * k / (2 * m) if s > 0 else PI / 2 + PI * k / (2 * m)
                a1 = a0 + PI / (2 * m)
                za, zb = zc - 2.5 * math.cos(a0), zc - 2.5 * math.cos(a1)
                ya, yb = spring + 2.5 * math.sin(a0), spring + 2.5 * math.sin(a1)
                P = [(gx0, spring, za), (gx0, spring, zb), (gx0, yb, zb), (gx0, ya, za)]
                hexa([Vector(p) for p in P] + [Vector((gx1, p[1], p[2])) for p in P], 'wood')
            for yy in (0.6, 2.0, 3.4, 4.8):
                zz0, zz1 = dz0 + 0.05, dz1 - 0.05
                if yy > spring:
                    t = (yy - spring) / 2.5
                    half = 2.5 * math.sqrt(max(0, 1 - t * t))
                    zz0, zz1 = max(zz0, zc - half + 0.1), min(zz1, zc + half - 0.1)
                bx(gx0 - 0.04, gx0, yy - 0.08, yy + 0.08, zz0, zz1, 'iron')
                bx(gx1, gx1 + 0.04, yy - 0.08, yy + 0.08, zz0, zz1, 'iron')
            cyl((gx0 - 0.06, 1.6, zc - s * 0.35), (gx0 - 0.02, 1.6, zc - s * 0.35), 0.1, n=8, mat='iron', caps=True)
        ANCH[nm] = dict(pos=[190.0, 0, hz], yaw=PI / 2, hinge=True)
    # 門外的路
    bx(X1, 200, -0.3, 0.0, oz0, oz1, 'cobble')


def tree_proto():
    """一棵寫實落葉樹（秋天黃綠色），之後用連結複製（共用網格）"""
    tr = random.Random(3)
    with target('tree_proto'):
        ORIGIN['tree_proto'] = (0, 0, 0)
        cyl((0, -0.1, 0), (0, 3.0, 0), 0.26, 0.17, n=8, mat='bark')
        cyl((0, -0.1, 0), (0, 0.5, 0), 0.38, 0.26, n=8, mat='bark')
        br = [((0, 2.4, 0), (1.3, 4.0, 0.3)), ((0, 2.7, 0), (-1.1, 4.3, -0.5)), ((0, 2.9, 0), (0.2, 4.6, -1.2)),
              ((0, 3.0, 0), (-0.3, 4.9, 1.0)), ((0, 2.9, 0), (0.1, 5.4, 0.1))]
        for a, b in br:
            cyl(a, b, 0.13, 0.05, n=6, mat='bark')
        # 樹冠：很多小葉團沿樹冠外殼分布（輪廓碎、不圓滾滾）
        for k in range(22):
            th = tr.uniform(0, 2 * PI)
            ph = tr.uniform(-0.35, 1.25)
            rr = tr.uniform(0.75, 1.0)
            c = (2.1 * rr * math.cos(ph) * math.cos(th), 5.0 + 1.7 * rr * math.sin(ph), 2.1 * rr * math.cos(ph) * math.sin(th))
            r = tr.uniform(0.55, 0.95)
            sphere(c, (r, r * 0.75, r), 'foliage2' if k % 4 == 0 else 'foliage', seg=7, rings=4, jitter=0.32, rnd=tr)
        for c in ((0, 5.2, 0), (0.6, 4.6, 0.4), (-0.6, 4.8, -0.4)):
            sphere(c, (1.3, 1.0, 1.3), 'foliage', seg=7, rings=4, jitter=0.25, rnd=tr)


# ───────────────────────── 組裝 ─────────────────────────
def build_all():
    street()
    build_bakery()
    # 北側
    house('tailor', 'N', 12, 8, D=6, floors=3, roof='side', wall='plaster_blue', roofm='roof_slate', shut='shut_blue',
          sym='scissors', keep='win', ground='timber', awn=None)
    house('books', 'N', 22, 7, D=6, floors=2, roof='front', wall='plaster_cream', roofm='roof_brown', shut='shut_green',
          sym='book', keep='win', ground='stone', pitch=52)
    build_flower()
    house('blacksmith', 'N', 54, 9, D=7, floors=2, roof='side', wall='plaster_white', roofm='roof_slate', shut='shut_brown',
          sym='anvil', keep='door', door_x=-2.6, ground='stone', chimney='stone', shopwin=False,
          ground_wins=[1.5, 3.2], door_mat='beam')
    with xf(frame('N', 54)):
        cyl((-0.8, 0, 0.9), (-0.8, 0.55, 0.9), 0.3, 0.27, n=10, mat='bark')
        with xf(T(-0.8, 0.55, 0.9) @ RY(0.4)):
            _sym_anvil_big()
        barrel((1.0 - 3.2, 0.0, 1.0), r=0.3, h=0.75)
    house('herbs', 'N', 64, 7, D=6, floors=2, roof='front', wall='plaster_sage', roofm='roof_red', shut='shut_green',
          sym='herbs', keep='win', ground='timber', pitch=50, awn=('linen_green', 'linen_white'))
    build_crafter()
    build_tavern()
    house('clock', 'N', 140, 7, D=6, floors=3, roof='front', wall='plaster_white', roofm='roof_slate', shut='shut_blue',
          sym='clock', keep='win', ground='stone', pitch=52)
    house('house_n1', 'N', 150, 7, D=6, floors=2, roof='side', wall='plaster_pink', roofm='roof_orange', shut='shut_green',
          sym=None, keep='win', ground='timber', shopwin=False, ground_wins=[1.8])
    build_cottage()
    house('house_n2', 'N', 170, 7, D=6, floors=2, roof='front', wall='plaster_cream', roofm='roof_red', shut='shut_red',
          sym=None, keep='win', ground='stone', shopwin=False, ground_wins=[-1.8, 1.8], door_x=0.0, pitch=50)
    house('house_n3', 'N', 180, 7, D=6, floors=3, roof='side', wall='plaster_blue', roofm='roof_slate', shut='shut_brown',
          sym=None, keep='win', ground='timber', shopwin=False, ground_wins=[1.6])
    # 南側
    house('fruit', 'S', -6, 7, D=6, floors=2, roof='side', wall='plaster_ochre', roofm='roof_red', shut='shut_green',
          sym='fruit', keep='door', ground='stone', awn=('linen_green', 'linen_white'), door_x=-2.0)
    with xf(frame('S', -6)):
        for k, x in enumerate((0.0, 0.9, 1.8, 2.7)):
            bx(x - 0.4, x + 0.4, 0, 0.45, 0.2, 0.9, 'wood')
            crate_box((x, 0.45, 0.55), 0.55)
            fm = ['fruit_red', 'fruit_green', 'fruit_orange', 'fruit_yellow'][k]
            for j in range(7):
                sphere((x + rnd.uniform(-0.18, 0.18), 1.02 + rnd.uniform(0, 0.05), 0.55 + rnd.uniform(-0.18, 0.18)),
                       0.075, fm, seg=6, rings=4)
    house('cheese', 'S', 6, 7, D=6, floors=2, roof='front', wall='plaster_white', roofm='roof_brown', shut='shut_red',
          sym='cheese', keep='win', ground='stone', pitch=48)
    with xf(frame('S', 6)):
        for k in range(3):
            cyl((2.5 - k * 0.5, 0.12 + 0.0, 0.5), (2.5 - k * 0.5, 0.32, 0.5), 0.22, n=10, mat='cheese')
        cyl((2.25, 0.32, 0.5), (2.25, 0.5, 0.5), 0.2, n=10, mat='cheese')
    house('candle', 'S', 18, 7, D=6, floors=2, roof='side', wall='plaster_pink', roofm='roof_slate', shut='shut_blue',
          sym='candle', keep='door', ground='timber')
    house('toys', 'S', 30, 8, D=6, floors=3, roof='front', wall='plaster_cream', roofm='roof_red', shut='shut_red',
          sym='horse', keep='win', ground='stone', awn=('linen_red', 'linen_yellow'), pitch=50)
    house('cafe', 'S', 46, 9, D=7, floors=2, roof='side', wall='plaster_white', roofm='roof_orange', shut='shut_blue',
          sym='cup', keep='door', ground='stone', awn=('linen_blue', 'linen_white'))
    with xf(frame('S', 46)):
        for (x, z) in ((1.0, 1.3), (3.0, 1.3)):
            cyl((x, 0.12, z), (x, 0.74, z), 0.04, n=6, mat='iron')
            cyl((x, 0.12, z), (x, 0.15, z), 0.25, n=8, mat='iron')
            cyl((x, 0.74, z), (x, 0.78, z), 0.38, n=12, mat='wood')
            cyl((x - 0.1, 0.78, z), (x - 0.1, 0.86, z), 0.04, 0.05, n=8, mat='linen_white')
            for s in (-1, 1):
                cx_ = x + s * 0.6
                bx(cx_ - 0.2, cx_ + 0.2, 0.55, 0.59, z - 0.2, z + 0.2, 'wood')
                bx(cx_ + s * 0.17, cx_ + s * 0.21, 0.59, 1.05, z - 0.2, z + 0.2, 'wood')
                for a in (-1, 1):
                    for b in (-1, 1):
                        bx(cx_ + a * 0.16 - 0.02, cx_ + a * 0.16 + 0.02, 0.12, 0.55, z + b * 0.16 - 0.02, z + b * 0.16 + 0.02, 'iron')
    house('fabric', 'S', 58, 8, D=6, floors=3, roof='side', wall='plaster_sage', roofm='roof_red', shut='shut_brown',
          sym='fabric', keep='win', ground='timber', pitch=50)
    house('potion', 'S', 70, 7, D=6, floors=2, roof='front', wall='plaster_blue', roofm='roof_slate', shut='shut_red',
          sym='potion', keep='win', ground='stone', pitch=55, awn=('linen_purple', 'linen_white'))
    house('inn', 'S', 86, 9, D=7, floors=3, roof='side', wall='plaster_cream', roofm='roof_brown', shut='shut_green',
          sym='bed', keep='win', ground='stone', door_x=0.0, ground_wins=[-2.8, 2.8], shopwin=False)
    house('armor', 'S', 100, 8, D=6.5, floors=2, roof='front', wall='plaster_white', roofm='roof_slate', shut='shut_blue',
          sym='shield', keep='door', ground='stone', pitch=48)
    house('hat', 'S', 142, 7, D=6, floors=2, roof='side', wall='plaster_pink', roofm='roof_orange', shut='shut_green',
          sym='hat', keep='win', ground='timber', awn=('linen_green', 'linen_white'))
    house('bakery2', 'S', 154, 7, D=6, floors=2, roof='front', wall='plaster_cream', roofm='roof_red', shut='shut_red',
          sym='cake', keep='door', ground='stone', awn=('linen_red', 'linen_white'), pitch=50)
    house('music', 'S', 166, 7, D=6, floors=3, roof='side', wall='plaster_ochre', roofm='roof_slate', shut='shut_blue',
          sym='lute', keep='win', ground='stone')
    house('house_s1', 'S', 178, 7, D=6, floors=2, roof='front', wall='plaster_sage', roofm='roof_brown', shut='shut_brown',
          sym=None, keep='win', ground='timber', shopwin=False, ground_wins=[-1.8], door_x=1.5, pitch=50)
    build_lane()
    build_gate()
    for i, x in enumerate((6, 30, 52, 76, 100, 140, 152, 163, 171, 184)):
        lamp(i + 1, x)
    yard_walls()
    tree_proto()


def _sym_anvil_big():
    bx(-0.2, 0.2, 0, 0.1, -0.13, 0.13, 'iron')
    bx(-0.1, 0.1, 0.1, 0.28, -0.08, 0.08, 'iron')
    bx(-0.3, 0.22, 0.28, 0.42, -0.1, 0.1, 'iron')
    cyl((0.22, 0.36, 0), (0.45, 0.37, 0), 0.07, 0.01, n=6, mat='iron')


# ───────────────────────── 場景輸出 ─────────────────────────
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def create_objects(texdir):
    mats = {}
    for n in MATS:
        mats[n] = build_mat(n, texdir)
    sc = bpy.context.scene
    col = sc.collection
    objs = {}
    for key, acc in sorted(ACC.items(), key=lambda kv: str(kv[0])):
        if key[0] == 'seg':
            name = f'street_{key[1]}'
            org = (0, 0, 0)
        else:
            name = key[1]
            org = ORIGIN.get(name, (0, 0, 0))
        lib.CAM_BOX = [(-14.0, 188.0, 0.3, 25.0, -4.2, 5.1), (156.0, 164.0, 0.3, 3.0, -6.0, -4.2), (36.0, 45.0, 0.5, 3.0, -4.4, -3.9)] if key[0] == 'seg' else None
        me = make_mesh(name, acc, org, mats, cull=(key[0] == 'seg'))
        o = bpy.data.objects.new(name, me)
        col.objects.link(o)
        o.location = tb(org)
        objs[name] = o
    # 碎塊放到掉落位置＋旋轉
    o = objs['step_broken']
    Rb = three_rot_to_blender(0.2, 0.3, -0.35)
    o.matrix_world = Matrix.Translation(tb((43.4, 0.06, -2.85))) @ Rb.to_4x4()
    # 樹：連結複製
    proto = objs.pop('tree_proto')
    me = proto.data
    bpy.data.objects.remove(proto)
    tr = random.Random(9)
    trees = [(110 + 4 * i, -6.4) for i in range(6)] + [(110 + 4 * i, 7.3) for i in range(6)]
    trees += [(30.5, -9.5), (70.5, 9.0), (88.0, -9.0), (-12.0, -8.0), (-12.5, 9.0), (186.0, -8.5), (164.5, 9.5),
              (146.0, -9.5), (36.5, 9.5), (106.0, -8.5), (134.5, 9.0)]
    for i, (x, z) in enumerate(trees):
        o = bpy.data.objects.new(f'tree_{i + 1}', me)
        col.objects.link(o)
        s = tr.uniform(0.85, 1.15)
        o.scale = (s, s, s * tr.uniform(0.9, 1.1))
        o.rotation_euler = (0, 0, tr.uniform(0, 2 * PI))
        o.location = tb((x, 0, z))
    # Empty：老闆探頭點
    for kid, (p, yaw) in sorted(KEEP.items()):
        e = bpy.data.objects.new(kid, None)
        e.empty_display_type = 'ARROWS'; e.empty_display_size = 0.3
        col.objects.link(e)
        e.location = tb(p)
        e.rotation_euler = (0, 0, yaw)
    return objs


def export(path):
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=False, export_apply=False,
                              export_image_format='AUTO', export_jpeg_quality=85, export_cameras=False,
                              export_lights=False, export_yup=True, export_normals=True, export_texcoords=True,
                              export_materials='EXPORT')


def write_anchors(path):
    out = {}
    for kid, (p, yaw) in sorted(KEEP.items()):
        out[kid] = dict(pos=[round(v, 3) for v in p], yaw=round(yaw, 4))
    for k, v in sorted(ANCH.items()):
        v = dict(v)
        v['pos'] = [round(x, 3) for x in v['pos']]
        v['yaw'] = round(v.get('yaw', 0.0), 4)
        out[k] = v
    out['_說明'] = ('three.js 座標（Y 朝上、公尺）。yaw＝繞 Y 軸，0＝看向 −Z（北側老闆 π＝看向 +Z 街上）。'
                  'step_broken：pos/rot 是掉落位置與尤拉角（XYZ），fixed_pos/fixed_rot 是修好後。'
                  'oven.mouth＝窯口中心。gate_door_*：原點在門軸，yaw π/2＝門面朝 −X（街上）。'
                  'lamp_*：燈籠玻璃材質 lamp_glow。窗戶玻璃材質 win。')
    with open(path, 'w', encoding='utf8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    return out


if __name__ == '__main__':
    reset()
    build_all()
    create_objects(os.path.join(HERE, 'tex'))
    nt = sum(len(f[0]) - 2 for a in ACC.values() for f in a.f)
    print('原始三角形（不含樹實例展開）', nt)
    tot = sum(v[0] for v in lib.STATS.values())
    print('約略頂點數（平面面×角數）', tot, sorted(((k, v[0], v[1]) for k, v in lib.STATS.items()), key=lambda t: -t[1])[:25])
    p1 = os.path.join(ROOT, 'street.glb')
    export(p1)
    # 手機版：換成 512 貼圖
    for im in bpy.data.images:
        if im.filepath:
            fn = os.path.basename(im.filepath)
            im.filepath = os.path.join(HERE, 'tex512', fn)
            im.reload()
    p2 = os.path.join(ROOT, 'street_m.glb')
    export(p2)
    a = write_anchors(os.path.join(ROOT, 'anchors.json'))
    print('anchors', len(a), 'keepers', len(KEEP))
    for p in (p1, p2):
        print(os.path.basename(p), round(os.path.getsize(p) / 1048576, 2), 'MB')
