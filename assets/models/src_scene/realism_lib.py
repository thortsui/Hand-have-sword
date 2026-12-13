# -*- coding: utf-8 -*-
"""
realism_lib.py —— 場景「寫實構件」函式庫（給 Blender 產生程式用；也能在 scene_realism.py dump 的替身環境跑）

【用途】
  2026-12-14 五份場景審查（docs/experiments/scene_review/*.md）找到的問題，大多是「產生程式只會放一個實心盒子」造成的：
  門板／桌面是一整塊假裝多片、窗板只有兩個面、木桶箍浮在桶外、咖啡座腳寫死高度浮在路上、台階一整條、轉角石紋斷掉……
  這裡把「真實的做法」寫成函式，產生程式（例：assets/models/street/src/build_street.py）改呼叫這些函式，
  之後任何場景都能直接用，並用 scene_realism.py audit 驗證（規則表 scene_realism_rules.json）。

【依賴】
  底層幾何函式庫要提供 add/bx/box/beam/cyl/prism/sphere/xf/T/RY/W/uvgroup/tag（商店街的 street/src/lib.py）。
  匯入方式：產生程式先把 lib 所在資料夾、本資料夾放進 sys.path，再 `import realism_lib as RL`。
  座標：three.js（Y 朝上、公尺）；所有函式都在「目前的 xf 變換」下（跟 lib 一樣）。

【用法範例】
  import realism_lib as RL
  RL.GROUND.add(-14, 188.5, -3.6, 4.4, 0.0, 'cobble')        # 登記地面高度（之後 RL.gy(x, z) 查）
  RL.planks(0, 1.6, 0.72, 0.76, -0.4, 0.4, 'wood', along='x')  # 1.6 m 長桌面：自動拆成 16 cm 寬的板、倒角 3 mm
  with xf(T(x, RL.gy(x, z), z)): RL.barrel_staved(...)         # 放在查到的地面高度上（不寫死 0.12）
  RL.sem('door', ...)                                           # 語意紀錄 → <glb>.semantic.json，給 audit 量比例

【每個函式的數字與現實來源】（詳細來源見 scene_realism_rules.json 的 source 欄）
  planks          板寬 12～20 cm（Make: ledged door；桌面 15～30 cm 板，Fine Woodworking trestle table）、縫 1～3 mm、倒角 3 mm
  ledged_door     直板＋背面 3 根橫擋＋Z 斜撐＋2 條鍛鐵長鉸鏈（長 0.6～0.8 m、寬 4 cm、厚 5 mm）＋門環（Building Conservation: Early Timber Doors）
  shutter         3 片直板＋2 橫擋＋斜撐、厚 3.5 cm、2 個帶狀鉸鏈＋牆上門樞 pintle＋擋片 shutter dog（John Wright 安裝說明、Hinge Outlet）
  barrel_staved   24 片桶板、6 道貼合鐵箍（內徑＝該高度桶身半徑）、桶頭凹進 3 cm（chime）（Decanter、Wikipedia: Cask）
  crate           板條 9 cm 寬 1.2 cm 厚、縫 1.5 cm、四角立柱＋包角鐵（Ana White、Wikipedia: Crate）
  trestle_table   板拼桌面＋兩端封邊（breadboard end）＋托木＋腳座＋長橫撐貫穿榫（Fine Woodworking）
  bench / chair   座高 0.45～0.48；椅背接在後腳延伸的立柱上（Lakeland、Wayfair）
  bracket_l       L 形托架：立板貼牆＋水平臂＋斜撐；層板托架間距 ≤ 0.9 m（WoodWeb 跨距）
  quoins          轉角石一長一短交錯咬進兩面牆，長 0.45～0.6 m、短 0.25～0.35 m、凸出 1.5 cm（Wikipedia: Quoin）
  curb_run        花崗岩路緣 1.0 m 一塊（0.8～1.2）、縫 6 mm、上緣倒角 1.5 cm、頂面與人行道齊平（toom、DIN 483）
  sill            石窗台頂面外斜 ≥ 5°、外伸、底面離前緣 1.5 cm 滴水槽（Designing Buildings: Drip groove）
  grass_tuft      一叢 4～8 片窄葉（近景葉寬 ≤ 1.5 cm、長寬比 ≥ 8；遠了看不到單片），長在牆腳、路緣、石縫（vegetation_ground.md G8）
  leaf_cards      行道樹葉簇卡片（每張 0.3～0.45 m、alpha 葉片圖），裡面一層暗色殼擋穿透（vegetation_ground.md T1）
  snap / GROUND   放東西一律查地面高度，不寫死 y（furniture.md 規則 3、timber_floating.md 規則 7）

【已知失敗做法】（不要再用）
  - hexa(skip=側面) 做薄板：匯出後只剩兩個面、厚度 0（窗板 440 片）→ 板子一律輸出 6 面，只有貼著別的零件的面能 skip。
  - 腳底寫死 y＝0.12（以為是人行道）：放到石板路上就浮 12 cm（咖啡座）→ 用 gy()。
  - 鐵箍半徑＝r*0.9+0.01：比鼓起的桶身大 8～13 mm 浮空 → 用該高度實際半徑。
  - 多片板只靠貼圖畫縫：板縫跟零件邊不對齊、出現 1～8 cm 碎板 → 幾何拆板，貼圖用「沒有板縫的木紋」。
  - 用頂點亂數做「手作感」：木板會扭曲 2～4 cm（森林木屋）→ 木頭只能整塊平移／旋轉。
"""
import math
import random

from mathutils import Vector
import lib as G
from lib import add, bx, box, beam, cyl, prism, xf, T, RY, W, uvgroup, tag

PI = math.pi
SEM = []            # 語意紀錄（kind、名稱、世界座標的關鍵點與量測）→ 產生程式寫成 <glb>.semantic.json
DETAIL = [1.0]      # 細節倍率（之後畫質系統要做「極高」時可以調大；1＝高）
MIN_BEVEL = [0.0]   # 倒角小於這個就省略（檔案大小預算用：遠看看不到 3 mm 木頭倒角）；force=True 的（桌面、座板等常摸的邊）照做


def wpt(p):
    """目前變換下的本地點 → 世界座標 list（寫進語意紀錄用）"""
    q = W(p)
    return [round(q.x, 4), round(q.y, 4), round(q.z, 4)]


def sem(kind, **d):
    d['kind'] = kind
    SEM.append(d)
    return d


# ───────────────────────── 地面高度表（放東西用） ─────────────────────────
class Ground:
    """矩形地面高度表（世界座標）。後加的優先（例：人行道蓋在大地面上）。"""
    def __init__(s):
        s.rects = []

    def add(s, x0, x1, z0, z1, top, name=''):
        s.rects.append((min(x0, x1), max(x0, x1), min(z0, z1), max(z0, z1), top, name))

    def y(s, x, z, default=0.0):
        for x0, x1, z0, z1, top, nm in reversed(s.rects):
            if x0 - 1e-6 <= x <= x1 + 1e-6 and z0 - 1e-6 <= z <= z1 + 1e-6:
                return top
        return default

    def name(s, x, z):
        for x0, x1, z0, z1, top, nm in reversed(s.rects):
            if x0 <= x <= x1 and z0 <= z <= z1:
                return nm
        return ''


GROUND = Ground()


def gy(x, z):
    """世界座標 (x, z) 的地面頂面高度"""
    return GROUND.y(x, z)


def gy_local(lx, lz):
    """目前變換下本地 (lx, lz) 正下方的地面高度，換回本地 y（frame 只有平移＋繞 Y 旋轉時成立）"""
    p = W((lx, 0, lz))
    return GROUND.y(p.x, p.z) - p.y


def gy_local_min(pts):
    """多個腳點下方地面的最高值（腳底要放在最高的那個面上，其他腳用 leg 延長補到地，避免浮空）"""
    return max(gy_local(x, z) for x, z in pts)


# ───────────────────────── 倒角方塊 ─────────────────────────
def cbox(x0, x1, y0, y1, z0, z1, mat, b=0.003, skip=(), force=False):
    """倒角方塊（每條邊 45° 小斜面，三角形 12 → 44）。b ≤ 0 或比邊長還大時退回直角盒。
    skip：不輸出的主面（同 lib.hexa：0 底、1 頂、2 −z、3 +x、4 +z、5 −x）"""
    hx, hy, hz = abs(x1 - x0) / 2, abs(y1 - y0) / 2, abs(z1 - z0) / 2
    if b <= 0 or min(hx, hy, hz) <= b * 1.2 or DETAIL[0] <= 0 or (b < MIN_BEVEL[0] and not force):
        return bx(x0, x1, y0, y1, z0, z1, mat, skip=skip)
    c = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
    cbox_c(c, (2 * hx, 2 * hy, 2 * hz), mat, b=b, skip=skip)


def cbox_c(c, s, mat, rot=None, b=0.003, skip=()):
    hx, hy, hz = s[0] / 2, s[1] / 2, s[2] / 2
    if b <= 0 or min(hx, hy, hz) <= b * 1.2:
        return box(c, s, mat, rot=rot, skip=skip)
    from mathutils import Euler
    P, idx = [], {}
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                for ax in range(3):
                    p = [sx * (hx - b), sy * (hy - b), sz * (hz - b)]
                    p[ax] = (sx, sy, sz)[ax] * (hx, hy, hz)[ax]
                    idx[(sx, sy, sz, ax)] = len(P)
                    P.append(Vector(p))
    if rot:
        Rm = Euler(rot, 'XYZ').to_matrix()
        P = [Rm @ p for p in P]
    c = Vector(c)
    P = [c + p for p in P]
    F = []
    # 主面（順序對應 hexa 的 skip 編號）
    main = [(1, -1), (1, 1), (2, -1), (0, 1), (2, 1), (0, -1)]
    cyc = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    for k, (ax, sg) in enumerate(main):
        if k in skip:
            continue
        o = [a for a in range(3) if a != ax]
        f = []
        for u, v in cyc:
            s3 = [0, 0, 0]; s3[ax] = sg; s3[o[0]] = u; s3[o[1]] = v
            f.append(idx[(s3[0], s3[1], s3[2], ax)])
        F.append(tuple(f))
    # 12 條邊的斜面
    for a in range(3):
        for bb in range(a + 1, 3):
            r = 3 - a - bb
            for sa in (-1, 1):
                for sb in (-1, 1):
                    q = []
                    for sr, axk in ((-1, a), (1, a), (1, bb), (-1, bb)):
                        s3 = [0, 0, 0]; s3[a] = sa; s3[bb] = sb; s3[r] = sr
                        q.append(idx[(s3[0], s3[1], s3[2], axk)])
                    F.append(tuple(q))
    # 8 個角
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                F.append((idx[(sx, sy, sz, 0)], idx[(sx, sy, sz, 1)], idx[(sx, sy, sz, 2)]))
    add(P, F, mat, world=False)


# ───────────────────────── 板材 ─────────────────────────
def planks(x0, x1, y0, y1, z0, z1, mat, along='y', board=0.16, gap=0.002, bevel=0.003, rnd=None, jit=0.0,
           min_n=1, force=False):
    """把一塊板面拆成 n 片真的木板（使用者規則：木板面與面之間要有接縫，不能一整塊實心盒假裝多片板）。
    along：板長方向（木紋）'x'/'y'/'z'；跨板方向＝另外兩軸裡較寬的那個；厚度＝最窄的那軸。
    board：目標板寬（12～20 cm）；gap：板縫（真的留縫 1～3 mm；門板要擋光就用 0.0005＋倒角形成 V 槽）。
    回傳 (片數, 實際板寬)。"""
    lo = [x0, y0, z0]; hi = [x1, y1, z1]
    ai = 'xyz'.index(along)
    o = [k for k in range(3) if k != ai]
    span = [hi[k] - lo[k] for k in range(3)]
    across = o[0] if span[o[0]] >= span[o[1]] else o[1]
    W_ = span[across]
    n = max(min_n, int(round(W_ / board)))
    bw = (W_ - gap * (n - 1)) / n
    rnd = rnd or random.Random(int(abs(x0 * 131 + y0 * 17 + z0 * 7) * 100) % 99991)
    thick_ax = 3 - ai - across
    for k in range(n):
        a = lo[across] + k * (bw + gap)
        b = a + bw
        l2 = list(lo); h2 = list(hi)
        l2[across], h2[across] = a, b
        if jit:      # 每片板厚／長度差 ±jit（真實手工板不會完全一樣）
            h2[thick_ax] -= rnd.uniform(0, jit)
        cbox(l2[0], h2[0], l2[1], h2[1], l2[2], h2[2], mat, b=bevel, force=force)
    return n, bw


# ───────────────────────── 五金 ─────────────────────────
def strap_hinge(p0, d, nrm, L, w=0.04, t=0.005, knuckle=False, tip=True, mat='iron'):
    """鍛鐵長鉸鏈：從鉸鏈邊 p0 沿 d（板面上、垂直鉸鏈軸）伸出 L，貼在法線 nrm 的板面上（厚 t、寬 w），尾端收尖（tip）；
    knuckle＝鉸鏈邊加一節套管。p0 在板面上。三角形：帶 12＋尖 8＋套管 12。"""
    p0 = Vector(p0); d = Vector(d).normalized(); nrm = Vector(nrm).normalized()
    a = p0 + nrm * (t / 2 - 0.0005) - d * 0.012
    b = a + d * (L - (0.05 if tip else 0.0))
    beam(a, b, w, t, mat, up=tuple(nrm))
    if tip:
        up = d.cross(nrm).normalized()
        q = [b + up * (w / 2), b - up * (w / 2), b + d * 0.05]
        prism([tuple(x - nrm * (t / 2)) for x in q], tuple(nrm * t), mat)
    if knuckle:
        up = d.cross(nrm).normalized()
        k0 = p0 - d * 0.008 + nrm * 0.006
        cyl(tuple(k0 - up * (w * 0.6)), tuple(k0 + up * (w * 0.6)), 0.009, n=6, mat=mat, caps=False)


def ring_pull(c, nrm, r=0.06, mat='iron'):
    """門環：貼門面的圓底座（rose）＋一個鐵環（八段方截面）"""
    c = Vector(c); nrm = Vector(nrm).normalized()
    cyl(tuple(c - nrm * 0.002), tuple(c + nrm * 0.008), 0.035, n=6, mat=mat)
    up = Vector((0, 1, 0))
    side = up.cross(nrm).normalized()
    cen = c + nrm * 0.014 - up * r
    pts = []
    for k in range(5):
        a = 2 * PI * k / 4
        pts.append(cen + up * (r * math.cos(a)) + side * (r * math.sin(a)))
    for k in range(4):
        beam(tuple(pts[k]), tuple(pts[k + 1]), 0.012, 0.012, mat, up=tuple(nrm))


def bracket_iron_l(p_wall, out, down, arm, drop, w=0.035, t=0.006, mat='iron'):
    """L 形扁鐵托架（花箱、擱板）：貼牆立臂（往下 drop）＋水平臂（往外 arm）＋斜撐。p_wall＝牆面上的轉角點"""
    p = Vector(p_wall); out = Vector(out).normalized(); down = Vector(down).normalized()
    side = out.cross(down).normalized()
    beam(tuple(p + out * (t / 2)), tuple(p + down * drop + out * (t / 2)), w, t, mat, up=tuple(out))     # 立臂（貼牆）
    beam(tuple(p + down * (drop * 0.9) + out * t), tuple(p + out * arm - down * (t / 2)), w * 0.8, t, mat, up=tuple(side))   # 斜臂（直接撐到箱底外緣）


def bracket_wood_l(x, y_top, z_wall, depth, h, t=0.035, mat='beam', zdir=1):
    """木 L 托架：貼牆立板（高 h）＋水平臂（深 depth，在 y_top 下方）＋45° 斜撐。牆面在 z_wall，往 zdir 伸出"""
    z1 = z_wall + zdir * depth
    za, zb = sorted((z_wall, z_wall + zdir * 0.03))
    bx(x - t / 2, x + t / 2, y_top - h, y_top - 0.0, za, zb, mat)                               # 立板
    za, zb = sorted((z_wall, z1))
    bx(x - t / 2, x + t / 2, y_top - 0.045, y_top, za, zb, mat)                                 # 水平臂
    d = min(depth, h) * 0.75
    beam((x, y_top - 0.045, z_wall + zdir * (0.03 + d * 0.95)), (x, y_top - 0.045 - d * 0.95, z_wall + zdir * 0.03),
         t, 0.04, mat, up=(1, 0, 0))


# ───────────────────────── 門、窗板 ─────────────────────────
def ledged_door(w, h, mat, hinge='L', t=0.026, ledge_mat=None, hinge_mat='iron', handle_h=1.0, board=0.15,
                inside_dir=-1, rnd=None, latch=True):
    """直板門（本地：門板 x∈[0,w]、y∈[0,h]、正面 z=0 朝 +z（街上），背面往 inside_dir 方向）：
    n 片直板（倒角 3 mm 形成 V 槽、縫 0.5 mm 擋光）＋背面 3 根橫擋＋2 根斜撐（Z 形，斜撐下端在鉸鏈側）
    ＋正面 2 條鍛鐵長鉸鏈（從鉸鏈側伸出 0.7 w）＋門環。回傳 dict(hinge_x, handle=(x,y,z))。"""
    ledge_mat = ledge_mat or mat
    zb = inside_dir * t
    z0, z1 = sorted((0.0, zb))
    planks(0, w, 0, h, z0, z1, mat, along='y', board=board, gap=0.0015, bevel=0.003, rnd=rnd)
    lz0, lz1 = sorted((zb, zb + inside_dir * 0.024))
    ys = [0.16 * h, 0.5 * h, 0.86 * h]
    for y in ys:
        bx(0.05, w - 0.05, y - 0.06, y + 0.06, lz0, lz1, ledge_mat)
    hx = 0.0 if hinge == 'L' else w
    ox = w - 0.12 if hinge == 'L' else 0.12
    for ya, yb in ((ys[0] + 0.06, ys[1] - 0.06), (ys[1] + 0.06, ys[2] - 0.06)):
        a = (0.09 if hinge == 'L' else w - 0.09, ya, (lz0 + lz1) / 2)
        b = (w - 0.09 if hinge == 'L' else 0.09, yb, (lz0 + lz1) / 2)
        beam(a, b, 0.1, abs(lz1 - lz0) - 0.002, ledge_mat, up=(0, 0, 1))
    d = (1, 0, 0) if hinge == 'L' else (-1, 0, 0)
    for y in (ys[0], ys[2]):
        strap_hinge((hx, y, 0.0), d, (0, 0, 1), L=0.7 * w, mat=hinge_mat)
    if latch:
        ring_pull((ox, handle_h, 0.0), (0, 0, 1), r=0.055, mat=hinge_mat)
    return dict(hinge_x=hx, handle=(ox, handle_h, 0.0), ledges=ys)


def shutter(w, h, mat, t=0.032, hinge_mat='iron', boards=2, ledge_side=1):
    """外開木窗板（本地：鉸鏈軸在 x=0，板 x∈[0,w]、y∈[0,h]，板厚 z∈[0,t]；ledge_side＝橫擋／斜撐在 +z（1）或 −z（−1））。
    2～3 片直板（縫 2 mm）＋2 根橫擋＋1 根斜撐（Z 形）＋另一面（貼牆那面）2 條帶狀鉸鏈，帶子越過鉸鏈邊 1.2 cm 碰到牆上門樞。
    全部 6 面輸出（不再 skip 成兩個面）；貼牆那面由匯出時的鏡頭剔除拿掉。"""
    planks(0, w, 0, h, 0.0, t, mat, along='y', board=w / boards, gap=0.002, bevel=0.0)
    lz0, lz1 = (t, t + 0.022) if ledge_side > 0 else (-0.022, 0.0)
    ys = (0.18 * h, 0.82 * h)
    for y in ys:
        bx(0.03, w - 0.03, y - 0.045, y + 0.045, lz0, lz1, mat, skip=(2,) if ledge_side > 0 else (4,))
    beam((0.06, ys[0] + 0.045, (lz0 + lz1) / 2), (w - 0.06, ys[1] - 0.045, (lz0 + lz1) / 2), 0.08, lz1 - lz0 - 0.002, mat, up=(0, 0, 1))
    hz = 0.0 if ledge_side > 0 else t
    hn = (0, 0, -1) if ledge_side > 0 else (0, 0, 1)
    for y in ys:
        strap_hinge((0.0, y, hz), (1, 0, 0), hn, L=0.6 * w, w=0.032, t=0.004, tip=False, mat=hinge_mat)
    return ys


def pintle(p, wall_n, mat='iron', reach=0.012):
    """牆上的門樞（L 形釘軸，簡化成一段插進牆、伸出 reach 的方棒）"""
    p = Vector(p); n = Vector(wall_n).normalized()
    beam(tuple(p - n * 0.04), tuple(p + n * reach), 0.016, 0.016, mat, up=(0, 1, 0))


def shutter_dog(p, wall_n, mat='iron'):
    """窗板擋片（shutter dog）：釘在牆上、伸出 4 cm 扣住打開的窗板下緣"""
    p = Vector(p); n = Vector(wall_n).normalized()
    beam(tuple(p - n * 0.03), tuple(p + n * 0.05), 0.012, 0.03, mat, up=(0, 1, 0))


def ring(c, axis, r_in0, r_out0, r_in1, r_out1, h, n=24, mat='iron', inner=False):
    """有厚度的環（鐵箍、桶口）：內外兩層錐面＋上下環面（實心環，不是單面管）。c＝底面中心，axis＝單位軸"""
    c = Vector(c); A = Vector(axis).normalized()
    t = Vector((0, 1, 0)) if abs(A.y) < 0.9 else Vector((1, 0, 0))
    u = A.cross(t).normalized(); v = A.cross(u)
    P = []
    for k in range(n):
        a = 2 * PI * k / n
        d = u * math.cos(a) + v * math.sin(a)
        P += [c + d * r_in0, c + d * r_out0, c + A * h + d * r_out1, c + A * h + d * r_in1]
    F = []
    for k in range(n):
        j = (k + 1) % n
        i0, i1 = 4 * k, 4 * j
        F += [(i0 + 1, i1 + 1, i1 + 2, i0 + 2), (i0 + 0, i1 + 0, i1 + 1, i0 + 1), (i0 + 2, i1 + 2, i1 + 3, i0 + 3)]
        if inner:
            F.append((i0 + 3, i1 + 3, i1 + 0, i0 + 0))
    add(P, F, mat, smooth=([True, False, False] + ([True] if inner else [])) * n, convex=False)


def barrel_staved(c, h=0.9, r_end=0.28, r_belly=0.34, staves=20, hoops=6, mat='wood', hoop_mat='iron', head_mat='wood',
                  open_top=False, water=None, segs=3):
    """木桶（直立，c＝桶底中心）：staves 片桶板（每片沿高度 segs 段，跟著鼓起的弧線；板間 1 mm）、
    桶頭凹進 3 cm 形成 chime、hoops 道鐵箍（頭箍、頸箍、腹箍各一對），箍的內徑＝該高度桶身半徑（貼合 ±1 mm）。
    open_top＝開口水桶（看得到水面 water 材質）。回傳 dict(hoops, staves)。"""
    c = Vector(c)
    th = 0.022           # 桶板厚

    def R(t):
        return r_end + (r_belly - r_end) * math.sin(PI * t)
    gap = 0.001
    for k in range(staves):
        a0 = 2 * PI * k / staves + gap / r_belly / 2
        a1 = 2 * PI * (k + 1) / staves - gap / r_belly / 2
        P = []; F = []
        for s in range(segs + 1):
            t = s / segs
            y = c.y + h * t
            r = R(t)
            for a in (a0, a1):
                for rr in (r, r - th):
                    P.append(Vector((c.x + rr * math.cos(a), y, c.z + rr * math.sin(a))))
        for s in range(segs):
            b0, b1 = 4 * s, 4 * (s + 1)
            # 外、內、兩側
            F += [(b0 + 0, b0 + 2, b1 + 2, b1 + 0), (b0 + 1, b1 + 1, b1 + 3, b0 + 3),
                  (b0 + 0, b1 + 0, b1 + 1, b0 + 1), (b0 + 2, b0 + 3, b1 + 3, b1 + 2)]
        F += [(0, 1, 3, 2), (4 * segs, 4 * segs + 2, 4 * segs + 3, 4 * segs + 1)]
        F = [tuple(reversed(f)) for f in F]       # x→z 的角度在 three 座標（Y 朝上）是順時針 → 全部反轉成朝外
        add(P, F, mat, smooth=False, convex=False, axis=(0, 1, 0))
    # 桶頭（凹進 3 cm）／桶底
    ri = R(0.0) - th + 0.002

    def head(y0_, y1_):          # 桶頭＝3 片板拼成的圓（每片一個凸多邊形，板縫 2 mm）
        nb = 3 if ri > 0.15 else 2
        for b in range(nb):
            xa, xb = -ri + 2 * ri * b / nb + (0.001 if b else 0), -ri + 2 * ri * (b + 1) / nb - (0.001 if b < nb - 1 else 0)
            pts = []
            for k in range(25):
                x = xa + (xb - xa) * k / 24
                pts.append((x, math.sqrt(max(0.0, ri * ri - x * x))))
            poly = pts + [(x, -z) for x, z in reversed(pts)]
            prism([(c.x + x, c.y + y0_, c.z + z) for x, z in poly], (0, y1_ - y0_, 0), head_mat)
    head(0.03, 0.055)
    if not open_top:
        head(h - 0.055, h - 0.03)
    elif water:
        cyl((c.x, c.y + h * 0.8, c.z), (c.x, c.y + h * 0.8 + 0.005, c.z), R(0.8) - th + 0.002, n=staves, mat=water, smooth=False)
    # 鐵箍：t 位置（頭箍、頸箍、腹箍）
    ts = {6: (0.04, 0.15, 0.36, 0.64, 0.85, 0.96 - 0.05), 4: (0.04, 0.2, 0.8, 0.91), 2: (0.12, 0.83)}.get(hoops, (0.04, 0.96 - 0.05))
    hh = 0.035 if h > 0.6 else 0.025
    for t0 in ts:
        t1 = min(1.0, t0 + hh / h)
        r0, r1 = R(t0), R(t1)
        ring((c.x, c.y + h * t0, c.z), (0, 1, 0), r0 - 0.004, r0 + 0.003, r1 - 0.004, r1 + 0.003, h * (t1 - t0), n=staves, mat=hoop_mat)
    return dict(hoops=len(ts), staves=staves)


def crate(x0, x1, y0, y1, z0, z1, mat='wood', post_mat='beam', iron='iron', slat_w=0.09, slat_t=0.012, gap=0.015,
          open_top=True, nails=False):
    """木箱：四角立柱（3×3 cm）＋每面板條（寬 9 cm、厚 1.2 cm、縫 1.5 cm）＋底板＋上緣四角包角鐵。開口朝上（水果箱）。"""
    p = 0.03
    for xa, za in ((x0, z0), (x1 - p, z0), (x0, z1 - p), (x1 - p, z1 - p)):
        bx(xa, xa + p, y0, y1, za, za + p, post_mat)
    H = y1 - y0
    n = max(1, int((H + gap) / (slat_w + gap)))
    sw = (H - gap * (n - 1)) / n
    for k in range(n):
        ya = y0 + k * (sw + gap); yb = ya + sw
        bx(x0, x1, ya, yb, z0 - slat_t, z0, mat)          # 前後板條（釘在立柱外側）
        bx(x0, x1, ya, yb, z1, z1 + slat_t, mat)
        bx(x0 - slat_t, x0, ya, yb, z0, z1, mat)          # 左右
        bx(x1, x1 + slat_t, ya, yb, z0, z1, mat)
    planks(x0 + p, x1 - p, y0, y0 + 0.012, z0, z1, mat, along='x', board=0.1, gap=0.004, bevel=0.0)
    if not open_top:       # 蓋板（倒角 3 mm＝邊緣收口）
        planks(x0 - slat_t, x1 + slat_t, y1, y1 + 0.014, z0 - slat_t, z1 + slat_t, mat, along='x', board=0.1, gap=0.004, bevel=0.003, force=True)
    # 包角鐵（上緣四角，L 形：兩片 6×6 cm、厚 2 mm）
    yt = y1 if open_top else y1 + 0.014
    for xs, zs in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        xe = x0 - slat_t if xs < 0 else x1 + slat_t
        ze = z0 - slat_t if zs < 0 else z1 + slat_t
        xa, xb = sorted((xe, xe - xs * 0.06))
        za, zb = sorted((ze, ze - zs * 0.06))
        z2a, z2b = (ze, ze + 0.002) if zs > 0 else (ze - 0.002, ze)
        x2a, x2b = (xe, xe + 0.002) if xs > 0 else (xe - 0.002, xe)
        bx(xa, xb, yt - 0.06, yt, z2a, z2b, iron)
        bx(x2a, x2b, yt - 0.06, yt, za, zb, iron)
    return n


# ───────────────────────── 家具 ─────────────────────────
def trestle_table(x0, x1, z0, z1, floor_y, h=0.75, mat='wood', leg='beam', top_t=0.04, board=0.19, ends=True):
    """支架桌（世界／本地座標皆可）：板拼桌面（沿 x）＋兩端封邊（breadboard end，木紋橫向，收住板的端面）
    ＋桌面下 2 條托木＋每端「腳座＋立柱＋頂托」＋兩端之間一根長橫撐（貫穿榫頭露出 3 cm）。腳底＝floor_y。"""
    yt = floor_y + h
    e = 0.07 if ends else 0.0
    planks(x0 + e, x1 - e, yt - top_t, yt, z0, z1, mat, along='x', board=board, gap=0.002, bevel=0.004, force=True)
    if ends:
        for xa, xb in ((x0, x0 + e), (x1 - e, x1)):
            cbox(xa, xb, yt - top_t, yt, z0, z1, mat, b=0.003)       # 封邊（橫紋）
    cz = (z0 + z1) / 2
    d = z1 - z0
    for xm in (x0 + 0.22, x1 - 0.22):
        cbox(xm - 0.04, xm + 0.04, floor_y, floor_y + 0.07, cz - d / 2 + 0.06, cz + d / 2 - 0.06, leg, b=0.004)   # 腳座
        cbox(xm - 0.04, xm + 0.04, floor_y + 0.07, yt - top_t - 0.06, cz - 0.045, cz + 0.045, leg, b=0.004)         # 立柱
        cbox(xm - 0.04, xm + 0.04, yt - top_t - 0.06, yt - top_t, cz - d / 2 + 0.08, cz + d / 2 - 0.08, leg, b=0.004)  # 頂托
    for xm in ((x0 + x1) / 2,):
        pass
    cbox(x0 + 0.18 - 0.03, x1 - 0.18 + 0.03, floor_y + 0.25, floor_y + 0.33, cz - 0.025, cz + 0.025, leg, b=0.004)    # 長橫撐＋榫頭
    for xm in (x0 + 0.18 - 0.02, x1 - 0.18 + 0.02):
        bx(xm - 0.008, xm + 0.008, floor_y + 0.235, floor_y + 0.345, cz - 0.04, cz + 0.04, leg)                     # 木楔
    sem('table', top_y=round(yt, 3), floor_y=round(floor_y, 3), p0=wpt((x0, floor_y, z0)), p1=wpt((x1, yt, z1)))
    return yt


def bench(x0, x1, cz, floor_y, h=0.46, d=0.32, mat='wood', leg='beam'):
    """長椅：2 片座板（3.5 cm、前緣倒角）＋兩片 3.5 cm 腳板（下緣開 V 口不做，留平）＋一根橫撐"""
    ys = floor_y + h
    planks(x0, x1, ys - 0.035, ys, cz - d / 2, cz + d / 2, mat, along='x', board=d / 2, gap=0.003, bevel=0.005, force=True)
    for xm in (x0 + 0.18, x1 - 0.18):
        cbox(xm - 0.0175, xm + 0.0175, floor_y, ys - 0.035, cz - d / 2 + 0.03, cz + d / 2 - 0.03, leg, b=0.003)
    cbox(x0 + 0.18, x1 - 0.18, floor_y + 0.12, floor_y + 0.2, cz - 0.015, cz + 0.015, leg, b=0.003)
    sem('seat', seat_y=round(ys, 3), floor_y=round(floor_y, 3), p=wpt(((x0 + x1) / 2, ys, cz)))
    return ys


def chair(cx, cz, floor_y, face=(0, 0, 1), seat_h=0.46, mat='wood', leg='beam', seat_w=0.42, back_h=0.95):
    """椅子：4 腳（後腳往上延伸成椅背立柱，到 back_h）、2 片座板（3 cm）、1 塊靠背板＋1 條橫檔、腳間 2 根橫撐。
    face＝人坐下時面向的方向（水平）。"""
    f = Vector(face).normalized()
    ang = math.atan2(f.x, f.z)
    with xf(T(cx, 0, cz) @ RY(ang)):
        hw = seat_w / 2
        ys = floor_y + seat_h
        planks(-hw, hw, ys - 0.03, ys, -hw, hw, mat, along='x', board=seat_w / 2, gap=0.002, bevel=0.004, force=True)
        for sx in (-1, 1):
            cbox(sx * (hw - 0.03) - 0.02, sx * (hw - 0.03) + 0.02, floor_y, ys - 0.03, hw - 0.07, hw - 0.03, leg, b=0.003)          # 前腳
            cbox(sx * (hw - 0.03) - 0.02, sx * (hw - 0.03) + 0.02, floor_y, floor_y + back_h, -hw + 0.03, -hw + 0.07, leg, b=0.003)  # 後腳＋椅背立柱
            bx(sx * (hw - 0.03) - 0.012, sx * (hw - 0.03) + 0.012, floor_y + 0.15, floor_y + 0.19, -hw + 0.07, hw - 0.07, leg)    # 側橫撐
        cbox(-hw + 0.01, hw - 0.01, floor_y + back_h - 0.16, floor_y + back_h - 0.04, -hw + 0.035, -hw + 0.06, mat, b=0.003)   # 靠背板
        bx(-hw + 0.05, hw - 0.05, ys + 0.12, ys + 0.16, -hw + 0.04, -hw + 0.06, leg)                                        # 橫檔
    sem('seat', seat_y=round(floor_y + seat_h, 3), floor_y=round(floor_y, 3), p=wpt((cx, floor_y + seat_h, cz)))


def wall_shelf(x0, x1, y, z_wall, depth, mat='wood', bracket='beam', zdir=1, t=0.03, max_span=0.85):
    """牆上層板：板（厚 t）＋托架（間距 ≤ max_span，至少 2 支）。木 L 托架貼牆。"""
    za, zb = sorted((z_wall, z_wall + zdir * depth))
    planks(x0, x1, y - t, y, za, zb, mat, along='x', board=min(depth, 0.2), gap=0.002, bevel=0.003)
    max_span = min(max_span, t * 21)
    n = max(2, int(math.ceil((x1 - x0 - 0.2) / max_span)) + 1)
    xs = [x0 + 0.1 + (x1 - x0 - 0.2) * k / (n - 1) for k in range(n)]
    for x in xs:
        bracket_wood_l(x, y - t, z_wall, depth * 0.85, min(0.25, depth), mat=bracket, zdir=zdir)
    sem('shelf', span=round(max(b - a for a, b in zip(xs, xs[1:])), 3), thick=t, brackets=len(xs),
        p0=wpt((x0, y, za)), p1=wpt((x1, y, zb)))
    return xs


# ───────────────────────── 石作 ─────────────────────────
def quoins(xc, zc, sx, sz, y0, y1, mat, course=0.28, long_=0.52, short=0.3, proud=0.015, depth=0.12, b=0.01):
    """轉角石（世界／本地座標）：牆角在 (xc, zc)，兩面牆分別朝 sx（x 方向外側 ±1）、sz（z 方向外側 ±1）。
    每層一長一短交錯咬進兩面牆，凸出 proud；層與層之間、埋在牆裡的面不輸出（看不到）。"""
    y = y0
    k = 0
    while y < y1 - 0.05:
        yb = min(y1, y + course)
        la = long_ if k % 2 == 0 else short
        lb = short if k % 2 == 0 else long_
        sk = []           # 上下面保留（被剔除也要跟牆面相交，懸空檢查才量得到接觸）
        xa, xb = sorted((xc + sx * proud, xc - sx * la))
        za, zb = sorted((zc + sz * proud, zc - sz * depth))
        bx(xa, xb, y + 0.004, yb - 0.004, za, zb, mat, skip=tuple(sk + [2 if sz > 0 else 4]))
        x2a, x2b = sorted((xc + sx * proud, xc - sx * depth))
        z2a, z2b = sorted((zc - sz * la * 0 + sz * 0.0, zc - sz * lb))
        bx(x2a, x2b, y + 0.004, yb - 0.004, z2a, z2b, mat, skip=tuple(sk + [5 if sx > 0 else 3]))
        y = yb
        k += 1


def split_run(x0, x1, y0, y1, z0, z1, mat, axis='x', max_len=1.2, gap=0.006, b=0.0, rnd=None, force=False, skip=()):
    """長條石材分塊（壓頂、窗台、門框、平台、檐口）：沿 axis 每塊 ≤ max_len（隨機 0.75～1.0 倍）、塊間縫 gap（stone.md #6、規則 R17）"""
    lo = [x0, y0, z0]; hi = [x1, y1, z1]
    k = 'xyz'.index(axis)
    L = hi[k] - lo[k]
    n = max(1, int(math.ceil(L / max_len)))
    cuts = [lo[k] + L * i / n for i in range(n + 1)]
    if rnd is not None and n > 1:
        for i in range(1, n):
            cuts[i] += rnd.uniform(-0.12, 0.12) * L / n
    for i in range(n):
        a, b_ = list(lo), list(hi)
        a[k] = cuts[i] + (gap / 2 if i > 0 else 0)
        b_[k] = cuts[i + 1] - (gap / 2 if i < n - 1 else 0)
        cbox(a[0], b_[0], a[1], b_[1], a[2], b_[2], mat, b=b, force=force, skip=skip)
    return n


def curb_run(x0, x1, z0, z1, y_top, mat, rnd, seg=1.0, gap=0.006, bevel=0.015, depth=0.25):
    """路緣石：每塊 seg（±20%）長、塊間縫 gap、兩側上緣倒角 bevel；往地下埋 depth（交疊允許、懸空不允許）。
    用 6 邊形截面擠出（16 個三角形／塊，倒角方塊要 44 個）。"""
    x = x0
    n = 0
    b = bevel
    prof = [(y_top - depth, z0), (y_top - depth, z1), (y_top - b, z1), (y_top, z1 - b), (y_top, z0 + b), (y_top - b, z0)]
    while x < x1 - 0.05:
        L = seg * rnd.uniform(0.8, 1.2)
        xb = min(x1, x + L)
        if x1 - xb < 0.35:
            xb = x1
        prism([(x + gap / 2, y, z) for y, z in prof], (xb - x - gap, 0, 0), mat)
        x = xb
        n += 1
    return n


def sill(x0, x1, y_top, z_in, z_face, out, mat, drop=0.02, h=0.08, drip=True):
    """石窗台：頂面從內緣 y_top 往外降 drop（≥ 5°）、外伸 out、底面離前緣 1.5 cm 有滴水槽（1 cm 寬、1 cm 深）。
    做成 3 個凸塊（主體＋槽上方橋＋前唇），槽就是它們之間的空隙。z_face＝牆面，外側往 +z。"""
    zf = z_face + out
    yb = y_top - h

    def top_at(z):
        return y_top - drop * max(0.0, (z - z_face)) / max(1e-6, out)

    n = max(1, int(math.ceil((x1 - x0) / 1.2)))          # 長窗台分塊（≤ 1.2 m，6 mm 縫）
    for i in range(n):
        xa = x0 + (x1 - x0) * i / n + (0.003 if i else 0)
        xb = x0 + (x1 - x0) * (i + 1) / n - (0.003 if i < n - 1 else 0)

        def body(za, zb, ybot):
            pts = [(xa, ybot, za), (xa, ybot, zb), (xa, top_at(zb), zb), (xa, top_at(za), za)]
            prism(pts, (xb - xa, 0, 0), mat)
        if drip and out > 0.05:
            body(z_in, zf - 0.025, yb)
            body(zf - 0.025, zf - 0.015, yb + 0.01)
            body(zf - 0.015, zf, yb)
        else:
            body(z_in, zf, yb)


# ───────────────────────── 植物 ─────────────────────────
def grass_tuft(p, rnd, n=6, h=(0.05, 0.14), w=0.012, mat='grass', lean=0.35, segs=2):
    """一叢草：n 片窄葉（segs＝2：底寬 w → 中段 0.7w → 尖，會彎垂；segs＝1：一個三角形，給很矮的石縫草），
    隨機方位、外傾。一叢＝一個零件（雙面材質）。根部壓進地面 1 cm（植物最低點 ≤ 承載面）。"""
    p = Vector(p)
    P, F = [], []
    for k in range(n):
        a = rnd.uniform(0, 2 * PI)
        hh = rnd.uniform(*h)
        ln = rnd.uniform(0.1, lean)
        d = Vector((math.cos(a), 0, math.sin(a)))
        s = Vector((-d.z, 0, d.x))
        b = p + d * rnd.uniform(0, 0.03) - Vector((0, 0.01, 0))
        tp = b + Vector((0, hh, 0)) + d * (hh * ln * 1.1)
        i = len(P)
        ww = w * rnd.uniform(0.7, 1.2)
        if segs >= 2:
            m = b + Vector((0, hh * 0.55, 0)) + d * (hh * ln * 0.4)
            P += [b - s * ww / 2, b + s * ww / 2, m + s * ww * 0.35, m - s * ww * 0.35, tp]
            F += [(i, i + 1, i + 2, i + 3), (i + 3, i + 2, i + 4)]
        else:
            P += [b - s * ww / 2, b + s * ww / 2, tp]
            F += [(i, i + 1, i + 2)]
    add(P, F, mat, smooth=False, convex=False, uv=[(0.0, 0.0)] * len(P))


def leaf_cards(center, rx, ry, rz, count, rnd, mat='leafcard', size=(0.3, 0.45), shell_mat=None, y_min=None):
    """樹冠葉簇卡片：在橢球殼（半徑 rx, ry, rz）外層 0.7～1.0 撒 count 張正方形卡片（邊長 size），
    卡片朝向＝從樹冠中心往外的法線＋亂數傾斜（卡片才不會一片片閃）；UV 用 2×2 圖集隨機一格。
    shell_mat：裡面一顆暗色低面數殼（擋住穿透、做遮蔽；低畫質版只留這顆殼）。"""
    c = Vector(center)
    P, F, UV = [], [], []
    for k in range(count):
        th = rnd.uniform(0, 2 * PI)
        ph = math.asin(rnd.uniform(-0.75, 1.0))
        rr = rnd.uniform(0.72, 1.0)
        nrm = Vector((math.cos(ph) * math.cos(th), math.sin(ph), math.cos(ph) * math.sin(th)))
        q = c + Vector((nrm.x * rx * rr, nrm.y * ry * rr, nrm.z * rz * rr))
        if y_min is not None and q.y < y_min:
            continue
        nn = (nrm + Vector((rnd.uniform(-0.5, 0.5), rnd.uniform(-0.3, 0.5), rnd.uniform(-0.5, 0.5)))).normalized()
        t = Vector((0, 1, 0)) if abs(nn.y) < 0.9 else Vector((1, 0, 0))
        u = nn.cross(t).normalized(); v = nn.cross(u)
        a = rnd.uniform(0, 2 * PI)
        u, v = u * math.cos(a) + v * math.sin(a), v * math.cos(a) - u * math.sin(a)
        s = rnd.uniform(*size) / 2
        i = len(P)
        P += [q - u * s - v * s, q + u * s - v * s, q + u * s + v * s, q - u * s + v * s]
        cu, cv = rnd.choice((0.0, 0.5)), rnd.choice((0.0, 0.5))
        UV += [(cu, cv), (cu + 0.5, cv), (cu + 0.5, cv + 0.5), (cu, cv + 0.5)]
        F.append((i, i + 1, i + 2, i + 3))
    if P:
        add(P, F, mat, smooth=False, convex=False, uv=UV)
    if shell_mat:
        G.sphere(tuple(c), (rx * 0.72, ry * 0.7, rz * 0.72), shell_mat, seg=7, rings=4, jitter=0.15, rnd=rnd)
