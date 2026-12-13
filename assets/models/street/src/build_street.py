# 單條商店街（開場動畫＋劇情第一幕）：寫實模型產生器
# 執行（一定包筆電防閃退閘門 local_run.py；同時最多 2 個 blender.exe）：
#   python C:/Users/ethan/AppData/Local/Temp/claude/s/815745965785/scratchpad/local_run.py \
#     "C:/Program Files/Blender Foundation/Blender 4.2/blender.exe" --background --factory-startup --python build_street.py
#   之後依序：fix_wood.py fix → endgrain → scene_realism.py finalize（alpha 材質、量化）→ lowfi（低畫質 street_l.glb）→ audit
#   （整套指令見 docs/experiments/scene_review/FIXES.md「重跑流程」）
# 不開 Blender 快速檢查：python assets/models/src_scene/scene_realism.py dump assets/models/street/src/build_street.py parts.json
# 規格：../LAYOUT.md。輸出 ../street.glb（貼圖 1024）、../street_m.glb（貼圖 512）、../anchors.json、../street.semantic.json
# 貼圖先跑 prep_tex.py（一般 python）產生 src/tex、src/tex512。
#
# 2026-12-14 場景寫實修正（五份審查 docs/experiments/scene_review/*.md 的高／中嚴重度問題）：
#   - 構件改用 assets/models/src_scene/realism_lib.py（多片板、框＋門擋、窗板＋鉸鏈、木桶、木箱、支架桌、托架、轉角石、分塊台階與路緣…）
#   - 放東西一律查 RL.gy()（地面高度表），牆、塔、院牆、基座從 y＝−0.10 起埋進地面（不再懸空 2 cm）
#   - UV 改成「群組框架」（lib.py：轉角、牆分段之間接得上），每個功能類別用自己的貼圖（不共用石材圖）
import bpy, math, os, sys, json, random
from mathutils import Matrix, Vector, Euler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'src_scene')))
import importlib, lib
importlib.reload(lib)
from lib import *
import realism_lib as RL
importlib.reload(RL)

ROOT = os.path.abspath(os.path.join(HERE, '..'))
PI = math.pi
rnd = random.Random(5)
GB = -0.10        # 牆、基座、路緣、台階的底（往地下埋 10 cm：交疊允許、懸空不允許）
RL.MIN_BEVEL[0] = 0.012     # 木頭 3～5 mm 倒角只做桌面、座板（force）；石材 1 cm 倒角照做（檔案預算，見 FIXES.md）
lib.FRONT_FN = lambda c: Vector((0, 0, 1 if c.z < 0.4 else -1))     # UV 周長接縫放在背向街道的那一側

# ───────────────────────── 材質表 ─────────────────────────
# 每個「功能類別」自己一張貼圖（使用者規則：牆、石板路、人行道、台階、路緣、窗台、門框石、屋頂、烤窯…不共用）。
# 類別表在 scene_realism_rules.json 的 categories；色調依 stone.md 2.3 降飽和（整體淡化交給執行期著色器）。
defmat('cobble', 'setts', (0.92, 0.91, 0.88), tile=1.0)          # 石板路：小方石 12.5 cm
defmat('pave', 'flags', (0.97, 0.96, 0.93), tile=1.5)            # 人行道：石板 35～70 cm
defmat('curb', 'granite', (0.95, 0.95, 0.95), tile=2.0)          # 路緣：花崗岩，幾何分塊 1 m
defmat('ground', 'dirt', (0.86, 0.84, 0.78), tile=3.0)
defmat('stone', 'stonewall', (0.95, 0.92, 0.87))                 # 房屋一樓、院牆、林蔭矮牆（亂石砌）
defmat('stone_grey', 'citywall', (1.0, 1.0, 1.0), tile=2.4)      # 城牆、塔樓、勒腳（大方石）
defmat('stone_trim', 'ashlar', (1.0, 1.0, 1.0), tile=1.2)        # 門框、過樑、壓頂、轉角石（加工砂岩）
defmat('stone_sill', 'limestone', (1.0, 1.0, 1.0), tile=1.0)     # 窗台（石灰岩）
defmat('stone_step', 'stepstone', (1.0, 1.0, 1.0), tile=1.2)     # 台階、門檻（條石）
for k, c in dict(cream=(1.0, 0.93, 0.79), pink=(1.0, 0.86, 0.82), blue=(0.82, 0.88, 0.95), white=(1.0, 0.98, 0.95),
                 ochre=(0.98, 0.84, 0.66), sage=(0.86, 0.91, 0.82)).items():
    defmat('plaster_' + k, 'plaster', c)
defmat('interior', 'plaster', (0.92, 0.80, 0.64))
defmat('beam', 'darkwood', (0.66, 0.52, 0.42))                   # 半木造木構、窗框
defmat('wood', 'grain_furn', (0.74, 0.6, 0.46), tile=1.2)        # 家具、木箱、桶（木紋沒有板縫，板縫是幾何；比牆、地面深一階，F19 對比）
defmat('wood_dark', 'grain_furn', (0.62, 0.5, 0.4), tile=1.2)    # 家具腳、托架
defmat('floor', 'plank', (0.82, 0.66, 0.5))                      # 室內地板
defmat('logwood', 'grain_log', (1.0, 1.0, 1.0), tile=1.3)        # 木屋圓木牆
defmat('chink', None, (0.78, 0.74, 0.66), rough=0.9)             # 圓木之間的填縫
defmat('woodend', 'plank', (1.0, 0.86, 0.66), tile=0.6)
for k, c in dict(green=(0.48, 0.78, 0.54), blue=(0.5, 0.7, 1.0), red=(1.0, 0.55, 0.46), brown=(0.95, 0.75, 0.56)).items():
    defmat('shut_' + k, 'grain_door', c, tile=1.6)              # 門、窗板（另一張木紋圖）
defmat('gate_wood', 'grain_door', (0.7, 0.58, 0.46), tile=1.6)
defmat('roof_slate', 'slate', (0.64, 0.7, 0.8))
defmat('roof_red', 'claytile', (1.0, 1.0, 1.0), tile=0.75)       # 陶土魚鱗瓦 18.75×15 cm
defmat('roof_brown', 'claytile', (0.82, 0.7, 0.62), tile=0.75)
defmat('roof_orange', 'claytile', (1.05, 0.92, 0.75), tile=0.75)
defmat('brick', 'brick', (1.0, 0.9, 0.82))                       # 煙囪
defmat('oven_brick', 'ovenbrick', (1.0, 1.0, 1.0), tile=1.4)     # 烤窯（燻黑磚，跟煙囪不同）
defmat('soot', None, (0.07, 0.06, 0.055), rough=0.95)
defmat('iron', 'iron', (0.8, 0.8, 0.82))
defmat('gilt', 'brass', (1.0, 0.92, 0.7))
for k, c in dict(white=(0.98, 0.92, 0.8), red=(0.92, 0.24, 0.2), green=(0.45, 0.7, 0.4), blue=(0.36, 0.5, 0.86),
                 yellow=(1, 0.82, 0.36), purple=(0.62, 0.42, 0.78)).items():
    defmat('linen_' + k, 'linen', c)
defmat('bread', None, (0.78, 0.48, 0.22), rough=0.75)
defmat('paper', None, (0.95, 0.92, 0.84), rough=0.8)
defmat('bark', 'bark', (0.9, 0.8, 0.7))
defmat('foliage', 'leafcard', (1.0, 1.0, 1.0), tile=1.0, alpha=True, double=True, flat_tex=True, rough=0.8)   # 葉簇卡片
defmat('foliage_shell', None, (0.40, 0.45, 0.20), rough=0.9)     # 樹冠內殼（低畫質只留這個）
defmat('hedge', 'leafcard', (0.8, 0.95, 0.8), tile=1.0, alpha=True, double=True, flat_tex=True, rough=0.8)
defmat('hedge_shell', None, (0.22, 0.32, 0.14), rough=0.9)
defmat('litter', 'leaves', (1.0, 0.92, 0.75), tile=0.5)          # 地上落葉（貼圖本來就是地面落葉照片，用途對）
defmat('grass', None, (0.40, 0.50, 0.22), rough=0.85, double=True)
defmat('grass_dry', None, (0.58, 0.54, 0.30), rough=0.9, double=True)
defmat('stem', None, (0.25, 0.42, 0.18), rough=0.8)
defmat('soil', None, (0.24, 0.18, 0.13), rough=0.95)
defmat('water', None, (0.16, 0.2, 0.22), rough=0.08)
for k, c in dict(red=(0.86, 0.16, 0.14), pink=(0.92, 0.48, 0.62), yellow=(0.98, 0.78, 0.2), purple=(0.5, 0.3, 0.72),
                 white=(0.97, 0.9, 0.93), orange=(0.95, 0.5, 0.15)).items():
    defmat('flower_' + k, None, c, rough=0.7)                    # 花瓣純色（不再貼落葉照片）
for k, c in dict(red=(0.85, 0.22, 0.18), blue=(0.28, 0.42, 0.78), green=(0.3, 0.6, 0.35), pink=(1, 0.72, 0.8)).items():
    defmat('paint_' + k, None, c, rough=0.6)
defmat('cheese', None, (0.96, 0.78, 0.34), rough=0.7)
for k, c in dict(red=(0.80, 0.12, 0.10), green=(0.52, 0.74, 0.22), orange=(0.98, 0.52, 0.12), yellow=(0.98, 0.82, 0.24)).items():
    defmat('fruit_' + k, None, c, rough=0.5)
defmat('potion', None, (0.55, 0.28, 0.78), rough=0.08, emit=(0.3, 0.08, 0.45), estr=1.0)
defmat('win', 'leaded', (1.0, 1.0, 1.0), tile=0.3, flat_tex=True, rough=0.12, emit=(0.16, 0.1, 0.045), estr=1.0)   # 鉛條菱格玻璃（反射天空的灰藍，不是黑洞）
defmat('lamp_glow', None, (1.0, 0.88, 0.6), rough=0.2, emit=(1.0, 0.75, 0.4), estr=2.0)
defmat('warm_glow', None, (1.0, 0.8, 0.5), rough=0.5, emit=(1.0, 0.62, 0.28), estr=3.0)

KEEP = {}         # keeper id → (pos three, yaw)
ANCH = {}         # 其他錨點
EXT = {'N': [], 'S': []}     # 房子佔的 x 範圍（補院牆用）
TW = 0.3          # 牆厚
H0 = 3.2          # 一樓高
HU = 2.7          # 樓上每層高
MIRX = Matrix(((-1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))      # 左右鏡射（左邊窗板＝右邊鏡射）
FLOWERS = ['flower_red', 'flower_pink', 'flower_yellow', 'flower_purple', 'flower_white', 'flower_orange']


SHUT_P = dict(bakery=1.0, flower=1.0, crafter=1.0, tavern=0.8, cottage=1.0, tailor=0.6, cheese=0.7)   # 有窗板的機率（劇情鏡頭附近的店多一點）


def frame(side, cx, fz=None):
    if side == 'N':
        return T(cx, 0, -4.5 if fz is None else fz)
    return T(cx, 0, 5.4 if fz is None else fz) @ RY(PI)


def keeper(kid, p_local, side):
    p = W(p_local)
    KEEP[kid] = ((round(p.x, 3), round(p.y, 3), round(p.z, 3)), PI if side == 'N' else 0.0)


def ly(lx, lz):
    """本地 (lx, lz) 正下方地面高度（本地 y）"""
    return RL.gy_local(lx, lz)


# ───────────────────────── 半木造 ─────────────────────────
def _brace(xa, ya, xb, yb, z0, z1, w, mat):
    """斜撐：平行四邊形，兩端「截到柱面為止」（垂直切），不再用方頭插進柱和檻（timber_floating.md A1）"""
    ang = math.atan2(yb - ya, xb - xa)
    hv = w / max(0.2, abs(math.cos(ang)))
    if yb > ya:
        P = [(xa, ya, z0), (xb, yb - hv, z0), (xb, yb, z0), (xa, ya + hv, z0)]
    else:
        P = [(xa, ya - hv, z0), (xb, yb, z0), (xb, yb + hv, z0), (xa, ya, z0)]
    prism(P, (0, 0, z1 - z0), mat)
    c0 = (xa, ya + (hv / 2 if yb > ya else -hv / 2)); c1 = (xb, yb - (hv / 2 if yb > ya else -hv / 2))
    for t in (0.9,):              # 木釘（⌀2.5 cm、凸出 0.8 cm；每根斜撐上端一根）
        x = c0[0] + (c1[0] - c0[0]) * t; y = c0[1] + (c1[1] - c0[1]) * t
        bx(x - 0.0125, x + 0.0125, y - 0.0125, y + 0.0125, z1 - 0.004, z1 + 0.008, mat, skip=(2,))


def timber(x0, x1, y0, y1, zf, holes, rails=True, bw=0.16, mat='beam', braces=True):
    """在 z=zf 的牆面加木構（凸出 2 cm、往牆裡 4 cm；timber_floating.md A3：舊版凸出 5 cm 像貼上去的木條）：
    角柱、洞口兩側柱、上下橫樑、窗台橫樑、斜撐（格寬 < 1.3 m 改短腳撐／頭撐 45°，A5）、窗下 X 撐、木釘（A2）"""
    z0, z1 = zf - 0.04, zf + 0.02
    zr = z1 + 0.002             # 橫樑比柱多凸 2 mm（不共平面，避免 z-fighting：A1）
    zb = z1 - 0.003             # 斜撐退 3 mm
    posts = {x0 + bw / 2, x1 - bw / 2}
    for h in holes:
        if h[0] - bw / 2 > x0 + bw and h[1] + bw / 2 < x1 - bw:
            posts.add(h[0] - bw / 2); posts.add(h[1] + bw / 2)
    posts = sorted(posts)
    extra = []
    for a, b in zip(posts, posts[1:]):
        if b - a > 1.6 and not any(h[0] <= a + bw and h[1] >= b - bw for h in holes):       # 柱距 ≤ 1.4 m（A4）
            n = max(2, int(math.ceil((b - a) / 1.15)))
            extra += [a + (b - a) * k / n for k in range(1, n)]
    posts = sorted(set(posts) | set(extra))
    PS, RS = (0, 1, 2), (2, 3, 5)
    if braces or rails:
        for x in posts:
            bx(x - bw / 2, x + bw / 2, y0, y1, z0, z1, mat, skip=PS)
    bx(x0, x1, y0, y0 + 0.2, z0, zr, mat, skip=RS)
    bx(x0, x1, y1 - 0.18, y1, z0, zr, mat, skip=RS)
    flip = 1
    for a, b in zip(posts, posts[1:]):
        a2, b2 = a + bw / 2, b - bw / 2
        if b2 - a2 < 0.25:
            continue
        hole = next((h for h in holes if h[0] <= a2 + 0.02 and h[1] >= b2 - 0.02), None)
        if hole:
            if hole[2] - (y0 + 0.2) > 0.4 and y0 < 6.0:      # 窗下的 X 撐（Andreaskreuz）＋窗台橫樑
                ya, yb = y0 + 0.2, hole[2] - 0.08
                bx(a2, b2, yb, hole[2], z0, zr, mat, skip=RS)
                _brace(a2, ya, b2, yb, z0, zb, 0.12, mat)
                _brace(a2, yb, b2, ya, z0, zb - 0.003, 0.12, mat)
            continue
        if rails and y1 - y0 > 2.0:
            ym = y0 + 0.95
            bx(a2, b2, ym - 0.07, ym + 0.07, z0, zr, mat, skip=RS)
        if not braces:
            continue
        ya, yb = y0 + 0.2, y1 - 0.18
        steep = math.degrees(math.atan2(yb - ya, b2 - a2)) > 62
        if steep:          # 窄格：腳撐＋頭撐（45°，0.5 m）
            L = min(0.5, (b2 - a2) * 0.8)
            if flip > 0:
                _footbrace(a2, ya, L, 1, z0, zb, mat)
                _footbrace(b2, yb, L, -1, z0, zb, mat, head=True)
            else:
                _footbrace(b2, ya, L, -1, z0, zb, mat)
                _footbrace(a2, yb, L, 1, z0, zb, mat, head=True)
        elif flip > 0:
            _brace(a2, ya, b2, yb, z0, zb, 0.14, mat)
        else:
            _brace(a2, yb, b2, ya, z0, zb, 0.14, mat)
        flip = -flip


def _footbrace(xp, yr, L, sx, z0, z1, mat, head=False):
    """45° 短斜撐：一端截在柱面（x＝xp），一端截在橫樑面（y＝yr）。sx：往 +x(1) 或 −x(−1) 伸；head＝頭撐（往下）"""
    w = 0.12 * math.sqrt(2)
    sy = -1 if head else 1
    P = [(xp, yr + sy * L, z0), (xp, yr + sy * (L + w), z0), (xp + sx * (L + w), yr, z0), (xp + sx * L, yr, z0)]
    prism(P, (0, 0, z1 - z0), mat)


# ───────────────────────── 窗、門、招牌 ─────────────────────────
def flowerbox(cx, y_top, zf, w, mat='shut_brown'):
    """窗下花箱（This Old House／Walpole）：5 片 2 cm 板釘成的空箱（前、後、兩端、底），背板貼牆，
    下面 2 個 L 形扁鐵托架（> 1.5 m 用 3 個）鎖在牆上；箱裡土＋葉簇卡片＋花。y_top＝箱頂（窗台底下 5 mm）"""
    d, h, t = 0.22, 0.2, 0.02
    x0, x1 = cx - w / 2, cx + w / 2
    yb = y_top - h
    za, zb = zf, zf + d
    bx(x0, x1, yb, y_top, zb - t, zb, mat)               # 前板
    bx(x0, x1, yb, y_top, za, za + t, mat)               # 背板（貼牆）
    bx(x0, x0 + t, yb, y_top, za + t, zb - t, mat)       # 兩端
    bx(x1 - t, x1, yb, y_top, za + t, zb - t, mat)
    bx(x0 + t, x1 - t, yb, yb + t, za + t, zb - t, mat)  # 底
    bx(x0 + t, x1 - t, y_top - 0.05, y_top - 0.035, za + t, zb - t, 'soil')
    nb = 3 if w > 1.5 else 2
    for k in range(nb):
        x = x0 + 0.12 + (w - 0.24) * k / (nb - 1)
        RL.bracket_iron_l((x, yb, zf), (0, 0, 1), (0, -1, 0), d * 0.9, 0.16)
    # 葉＋花：卡片在土上（根插進土 1 cm）
    nl = max(2, int(w / 0.35))
    for k in range(nl):
        x = x0 + 0.08 + (w - 0.16) * (k + 0.5) / nl
        RL.leaf_cards((x, y_top + 0.06, zf + d / 2), 0.12, 0.08, 0.08, 3, rnd, mat='hedge', size=(0.2, 0.26))
    fm = rnd.choice(FLOWERS)
    for k in range(max(2, int(w / 0.3))):
        x = x0 + 0.1 + (w - 0.2) * (k + 0.5) / max(2, int(w / 0.3)) + rnd.uniform(-0.04, 0.04)
        yy = y_top + rnd.uniform(0.07, 0.14)
        cyl((x, y_top - 0.04, zf + 0.12), (x, yy, zf + 0.12), 0.004, n=3, mat='stem', caps=False)
        sphere((x, yy + 0.015, zf + 0.12), (0.035, 0.022, 0.035), fm, seg=5, rings=2, jitter=0.15, rnd=rnd)
    RL.sem('flowerbox', brackets=nb, w=round(w, 3), p=RL.wpt((cx, y_top, zf)))


def window(cx, y0, ww, wh, zf, wt=TW, glazed=True, shut=None, fbox=False, muntin=True, sill='stone_sill', reveal=0.12, proud=0.006):
    """洞口已在牆上挖好：窗樘框（8 cm 深，不再包滿整個 33 cm 牆厚）＋下框＋十字木框（8 cm，Kreuzstock）＋鉛條玻璃
    ＋石窗台（外斜＋滴水槽）＋兩片打開貼牆（180°）的木窗板（鉸鏈＋門樞＋擋片）＋窗下花箱（托架）"""
    x0, x1, y1 = cx - ww / 2, cx + ww / 2, y0 + wh
    fw = 0.07
    zb0, zb1 = zf - reveal - 0.08, zf - reveal      # 窗框在牆裡 12 cm 處（外面看得到抹灰的窗洞側面）
    bx(x0, x0 + fw, y0, y1, zb0, zb1, 'beam', skip=(5,))
    bx(x1 - fw, x1, y0, y1, zb0, zb1, 'beam', skip=(3,))
    bx(x0, x1, y1 - fw, y1, zb0, zb1, 'beam', skip=(1,))
    bx(x0, x1, y0, y0 + 0.08, zb0, zb1 + 0.01, 'beam', skip=(0,))      # 下框（M6）
    if glazed:
        bx(x0 + fw, x1 - fw, y0 + 0.08, y1 - fw, zb0 + 0.03, zb0 + 0.05, 'win', skip=(0, 1, 3, 5))
    if muntin:
        zm0, zm1 = zb0 + 0.01, zb1 + 0.005
        bx(cx - 0.04, cx + 0.04, y0 + 0.08, y1 - fw, zm0, zm1, 'beam', skip=(0, 1))
        ym = y0 + wh * 0.64          # 橫框在 2/3 高（Kreuzstockfenster）
        bx(x0 + fw, x1 - fw, ym - 0.04, ym + 0.04, zm0, zm1, 'beam', skip=(3, 5))
    # 窗台：頂面跟洞口底齊平，內緣在窗框下，外伸 6 cm、外斜 2 cm、滴水槽
    RL.sill(x0 - 0.07, x1 + 0.07, y0, zb1 - 0.02, zf, 0.06, sill, drop=0.02, h=0.08)
    if shut:
        sw, sh = ww / 2 + 0.02, wh - 0.02
        for s in (-1, 1):
            hx = x0 if s < 0 else x1
            M = T(hx, y0 + 0.01, zf + proud) @ (MIRX if s < 0 else Matrix.Identity(4))     # 窗板背面離牆 6 mm（半木造牆：蓋在凸出 2 cm 的木構外面），帶狀鉸鏈貼牆／貼木構
            with xf(M):
                RL.shutter(sw, sh, shut, t=0.032, ledge_side=1)
            RL.shutter_dog((hx + s * (sw - 0.04), y0 + 0.01 + 0.12 * sh, zf), (0, 0, 1))
        RL.sem('shutter', n=2, open_deg=180, hinges=2, p=RL.wpt((cx, y0 + wh / 2, zf)))
    if fbox:
        flowerbox(cx, y0 - 0.085, zf, ww + 0.1)


def door(dx, dw, dh, zf, mat, wt=TW, opened=0.0, trim='stone_trim', split=False, upper_open=False, floor=0.15, out_y=0.12):
    """門洞＋石／木門框＋洞內門樘框（6×8 cm，三邊）＋門擋條＋直板門（RL.ledged_door：板、背面橫擋、Z 撐、鍛鐵長鉸鏈、門環）。
    門板寬＝框內淨寬 − 6 mm（每邊 3 mm 縫，後面有門擋條擋光：doors.md H1）。把手高＝室內地板＋0.95 m（M4）。"""
    x0, x1 = dx - dw / 2, dx + dw / 2
    tb = 0.01 if trim.startswith('stone') else 0.004
    RL.split_run(x0 - 0.16, x0, GB, dh, zf - 0.02, zf + 0.06, trim, axis='y', max_len=1.25, b=tb)     # 門框石：上下 2 塊
    RL.split_run(x1, x1 + 0.16, GB, dh, zf - 0.02, zf + 0.06, trim, axis='y', max_len=1.25, b=tb)
    RL.cbox(x0 - 0.2, x1 + 0.2, dh, dh + 0.24, zf - 0.02, zf + 0.08, trim, b=tb)
    th = floor + 0.02                                         # 門檻石：比室內地板高 2 cm
    RL.cbox(x0 - 0.1, x1 + 0.1, GB, th, zf - wt, zf + 0.12, 'stone_step', b=0.012, force=True)
    # 門樘框（洞內，深 8 cm，在牆中間）
    jw, jd = 0.06, wt - 0.002          # 門樘框包住整個洞深（Futter）：洞口前後兩條稜線都有收邊
    zc = zf - wt / 2
    za, zb = zc - jd / 2, zc + jd / 2
    bx(x0, x0 + jw, th, dh, za, zb, 'beam')
    bx(x1 - jw, x1, th, dh, za, zb, 'beam')
    bx(x0, x1, dh - jw, dh, za, zb, 'beam')
    cw = (x1 - x0) - 2 * jw - 0.006
    lh = dh - jw - th - 0.006
    lx0 = x0 + jw + 0.003
    # 門擋條（1.2 cm，門板後面那一側）
    sz0, sz1 = za - 0.015, za
    bx(x0 + jw, x0 + jw + 0.012, th, dh - jw, sz0, zb - 0.02, 'beam')
    bx(x1 - jw - 0.012, x1 - jw, th, dh - jw, sz0, zb - 0.02, 'beam')
    bx(x0 + jw, x1 - jw, dh - jw - 0.012, dh - jw, sz0, zb - 0.02, 'beam')
    lz = zb - 0.02 + 0.026        # 門板正面
    hl = floor + 0.95 - th
    if split:      # 上下兩截的馬廄門：同一個門框、同一條鉸鏈軸（M10）；下半關、上半往內開 100°
        hm = lh * 0.5
        with xf(T(lx0, th, lz)):
            RL.ledged_door(cw, hm - 0.003, mat, hinge='L', handle_h=hl, latch=True)
        bx(x0 + jw, x1 - jw, th + hm - 0.002, th + hm + 0.04, lz - 0.02, lz + 0.12, 'beam')      # 下半門上緣的擱板（貼在門板頂）
        if upper_open:
            with xf(T(lx0, th + hm + 0.04, lz) @ RY(math.radians(100))):
                RL.ledged_door(cw, lh - hm - 0.04, mat, hinge='L', latch=False)
        RL.sem('door', split=True, floor_y=round(W((0, floor, 0)).y, 3), handle=RL.wpt((lx0 + cw - 0.12, th + hl, lz)),
               gap_side=0.003, hinges=4, p0=RL.wpt((lx0, th, lz)), p1=RL.wpt((lx0 + cw, th + lh, lz)))
        return
    M = T(lx0, th, lz)
    if opened:
        M = M @ RY(math.radians(opened))           # 往屋內開（繞鉸鏈軸 x＝0）
    with xf(M):
        RL.ledged_door(cw, lh, mat, hinge='L', handle_h=hl)
    RL.sem('door', split=False, floor_y=round(W((0, floor, 0)).y, 3), handle=RL.wpt((lx0 + cw - 0.12, th + hl, lz)),
           gap_side=0.003, hinges=2, opened=opened, p0=RL.wpt((lx0, th, lz)), p1=RL.wpt((lx0 + cw, th + lh, lz)))


def sign(lx, y, zf, sym, L=0.85, y_ground=0.12):
    """鐵製招牌支架（3 cm 圓／方鐵＋斜撐＋捲花）＋2 個掛環＋鐵框＋2 片板拼的招牌（doors.md M1、L1）。
    y＝橫臂高（≥ 人行道 2.4 m 淨高：招牌底 ＝ y − 0.12 − 0.6）"""
    beam((lx, y, zf - 0.02), (lx, y, zf + L), 0.03, 0.03, 'iron', up=(1, 0, 0))
    beam((lx, y - 0.5, zf - 0.02), (lx, y - 0.02, zf + L * 0.7), 0.025, 0.025, 'iron', up=(1, 0, 0))
    RL.cbox(lx - 0.08, lx + 0.08, y - 0.6, y + 0.1, zf - 0.02, zf + 0.012, 'iron', b=0.003)     # 牆上的固定板
    for k in range(2):            # 捲花（斜撐與橫臂之間的小弧）
        a0, a1 = PI * k / 2, PI * (k + 1) / 2
        c = Vector((lx, y - 0.13, zf + L * 0.42))
        p = c + Vector((0, 0.1 * math.cos(a0 + PI / 2), 0.1 * math.sin(a0 + PI / 2)))
        q = c + Vector((0, 0.1 * math.cos(a1 + PI / 2), 0.1 * math.sin(a1 + PI / 2)))
        beam(tuple(p), tuple(q), 0.012, 0.012, 'iron', up=(1, 0, 0))
    sphere((lx, y, zf + L + 0.02), 0.03, 'iron', seg=6, rings=4)
    zc = zf + L * 0.55
    hw = 0.3
    for zz in (zc - hw + 0.08, zc + hw - 0.08):        # 掛環
        for k in range(3):
            a0, a1 = 2 * PI * k / 3 + PI / 2, 2 * PI * (k + 1) / 3 + PI / 2
            c = Vector((lx, y - 0.055, zz))
            beam(tuple(c + Vector((0, 0.045 * math.cos(a0), 0.045 * math.sin(a0)))), tuple(c + Vector((0, 0.045 * math.cos(a1), 0.045 * math.sin(a1)))), 0.01, 0.01, 'iron', up=(1, 0, 0))
    with xf(T(lx, y - 0.1 - 0.3, zc) @ RY(-PI / 2)):
        RL.planks(-hw + 0.02, hw - 0.02, -0.28, 0.28, -0.02, 0.02, 'beam', along='x', board=0.28, gap=0.002, bevel=0.003)
        for (a, b, c_, d) in ((-hw, hw, 0.28, 0.3), (-hw, hw, -0.3, -0.28), (-hw, -hw + 0.02, -0.3, 0.3), (hw - 0.02, hw, -0.3, 0.3)):
            bx(a, b, c_, d, -0.026, 0.026, 'iron')          # 鐵框
        with xf(T(0, -0.02, 0) @ Matrix.Scale(0.82, 4)):
            SYMBOL[sym]()
    RL.sem('sign', bottom_y=round(W((0, y - 0.1 - 0.6, 0)).y, 3), ground_y=y_ground, out=round(L + 0.02, 3), p=RL.wpt((lx, y, zf)))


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
    """齒輪：齒中心在 1.1 r（內緣插進輪盤，舊版 r+0.03 浮 7～9 mm）；立在層板上時中心高＝r×1.06（齒尖著地）"""
    c = Vector(c)
    cyl(c + Vector((0, 0, -th / 2)), c + Vector((0, 0, th / 2)), r, n=12, mat=mat)
    for k in range(teeth):
        a = 2 * PI * k / teeth
        box(c + Vector((math.cos(a) * (r * 1.1), math.sin(a) * (r * 1.1), 0)), (0.07 * r / 0.17, 0.06 * r / 0.17, th), mat, rot=(0, 0, a), skip=(2,) if teeth < 8 else ())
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
        beam((x, 0.03, 0), (x + 0.03, 0.26, 0), 0.025, 0.02, 'linen_white')      # 蒸氣從杯口冒出（舊版離杯口 1.5 cm）


def _sym_fabric():
    cyl((-0.22, 0.08, 0), (0.22, 0.08, 0), 0.11, n=10, mat='linen_blue')
    bx(-0.2, 0.2, -0.28, 0.08, -0.004, 0.004, 'linen_blue')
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



def awning(x0, x1, y, zf, out=1.0, drop=0.35, mats=('linen_red', 'linen_white'), stripe=0.36, valance=0.2):
    """斜遮陽棚（doors.md M2）：頂邊 y（牆上 4×6 cm 木壓條）、前緣 ⌀4 cm 鐵橫桿、兩側鐵側臂；
    布 5 mm 厚沿法線加厚、每條中段下垂 1.5 cm；垂邊 20 cm → 最低點 y − drop − valance ≥ 人行道 + 2.4 m"""
    n = max(1, int(round((x1 - x0) / stripe)))
    sw = (x1 - x0) / n
    nrm = Vector((0, out, drop)).normalized()
    nrm = Vector((0, nrm.y, nrm.z)) if nrm.y > 0 else -nrm
    th = 0.005
    for k in range(n):
        m = mats[k % len(mats)]
        a, b = x0 + k * sw, x0 + (k + 1) * sw
        mid = 0.5
        sag = 0.015
        pts = lambda t, x: Vector((x, y - drop * t, zf + out * t))
        P0 = [pts(0, a), pts(0, b), pts(mid, b) - Vector((0, sag, 0)), pts(mid, a) - Vector((0, sag, 0))]
        P1 = [pts(mid, a) - Vector((0, sag, 0)), pts(mid, b) - Vector((0, sag, 0)), pts(1, b), pts(1, a)]
        for Q in (P0, P1):
            hexa(Q + [q + nrm * th for q in Q], m)
        bx(a, b, y - drop - valance, y - drop + 0.005, zf + out - 0.003, zf + out + 0.003, m)          # 垂邊
    beam((x0 - 0.02, y + 0.03, zf + 0.03), (x1 + 0.02, y + 0.03, zf + 0.03), 0.06, 0.04, 'beam', up=(0, 0, 1))   # 木壓條
    cyl((x0 - 0.02, y - drop + 0.01, zf + out), (x1 + 0.02, y - drop + 0.01, zf + out), 0.02, n=8, mat='iron')       # 前橫桿
    for x in (x0, x1):
        beam((x, y - 0.55, zf + 0.01), (x, y - drop + 0.01, zf + out), 0.025, 0.025, 'iron', up=(1, 0, 0))        # 側臂
        RL.cbox(x - 0.04, x + 0.04, y - 0.6, y - 0.5, zf - 0.01, zf + 0.012, 'iron', b=0.002)
    RL.sem('awning', low_y=round(W((0, y - drop - valance, 0)).y, 3), out=out, cloth_t=th, p=RL.wpt(((x0 + x1) / 2, y, zf)))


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
        # 室內地板高度登記（給 NPC／家具查）
        p0, p1 = W((-w / 2 + TW, 0, -D + TW)), W((w / 2 - TW, 0, -TW))
        RL.GROUND.add(p0.x, p1.x, p0.z, p1.z, floor_y, kid + '_floor')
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
        with uvgroup():          # 一樓四面牆共用一個 UV 框架：轉角石紋接得上（stone.md #1）
            if open_front:
                bx(-w / 2, -w / 2 + 0.5, GB, H0, -TW, 0, gm)
                bx(w / 2 - 0.5, w / 2, GB, H0, -TW, 0, gm)
            else:
                wall_holes(-w / 2, w / 2, GB, H0, -TW, 0, [(h[0], h[1], (GB if h[2] <= 0 else h[2]), h[3]) for h in holes], gm)
            bx(-w / 2, -w / 2 + TW, GB, H0, -D, -TW, gm, skip=(0, 1, 4))
            bx(w / 2 - TW, w / 2, GB, H0, -D, -TW, gm, skip=(0, 1, 4))
            bx(-w / 2, w / 2, GB, H0, -D, -D + TW, gm, skip=(0, 1, 3, 5))
        if open_front:
            RL.cbox(-w / 2 + 0.5, w / 2 - 0.5, H0 - 0.45, H0, -TW, 0.02, 'beam', b=0.005)
        else:
            pm = 'stone_grey'      # 勒腳＝砌體（不是加工石，長條不用分塊規則）
            with uvgroup():      # 勒腳包轉角（正面＋兩側各 1.5 m，stone.md #13）
                wall_holes(-w / 2 - 0.04, w / 2 + 0.04, GB, 0.4, 0, 0.05,
                           [(h[0], h[1], GB, h[3]) for h in holes if h[2] < 0.4] + ([(sw_rng[0], sw_rng[1], 0.85, 2.45)] if sw_rng else []), pm)
                for s in (-1, 1):
                    xa, xb = sorted((s * w / 2, s * (w / 2 + 0.04)))
                    bx(xa, xb, GB, 0.4, -1.5, 0.0, pm, skip=(2,))
                    bx(xa - 0.002, xb + 0.002, 0.4, 0.43, -1.5, 0.05, pm, skip=(2,))
                bx(-w / 2 - 0.04, w / 2 + 0.04, 0.4, 0.43, 0.0, 0.06, pm, skip=(2,))        # 勒腳頂的斜收邊（收口）
        if gm == 'stone' and not open_front:          # 轉角石（一長一短交錯咬進兩面牆）
            for s in (-1, 1):
                RL.quoins(s * w / 2, 0.0, s, 1, 0.43, H0 - 0.02, 'stone_trim', course=0.4, long_=0.5, short=0.28, b=0.0)
        bx(-w / 2 + TW, w / 2 - TW, GB, floor_y, -D + TW, -TW, 'floor', skip=(0,))
        if ground != 'stone':
            timber(-w / 2, w / 2, 0.4, H0, 0, holes, rails=False)
        if not no_door:
            if kid == 'bakery':
                door(dx, dw, dh, 0, door_mat, split=True, upper_open=True, floor=floor_y)
            else:
                door(dx, dw, dh, 0, door_mat, opened=(door_open if door_open is not None else (75 if keep == 'door' else 0)),
                     trim='stone_trim' if gm == 'stone' else 'beam', floor=floor_y)
        if sw_rng:
            a, b = sw_rng
            fw = 0.08
            bx(a, a + fw, 0.85, 2.45, -0.1, 0.03, 'beam'); bx(b - fw, b, 0.85, 2.45, -0.1, 0.03, 'beam')       # 店面窗框 8×13 cm（不再包滿 33 cm 牆厚）
            bx(a + fw, b - fw, 2.45 - fw, 2.45, -0.1, 0.03, 'beam')
            RL.sill(a - 0.1, b + 0.1, 0.87, -TW, 0.0, 0.12, 'stone_sill', drop=0.02, h=0.15)
            bx(a + fw, b - fw, 0.87, 2.45 - fw, -0.08, -0.06, 'win', skip=(0, 1, 2, 3, 5))
            n = max(3, int(round((b - a) / 0.5)))        # 店面窗：格子 ≤ 0.5 m（舊版 0.75×1.0 單片）
            for k in range(1, n):
                x = a + (b - a) * k / n
                bx(x - 0.03, x + 0.03, 0.87, 2.45 - fw, -0.06, -0.01, 'beam')
            for yy in (1.45, 1.95):
                bx(a + fw, b - fw, yy - 0.03, yy + 0.03, -0.06, -0.01, 'beam')
            if awn:      # 有出挑樓層的房子：遮雨棚掛在樓板樑頭下面（舊版 2.95、新版第一稿 3.12 會插進出挑樑）
                awning(a - 0.2, b + 0.2, 2.78 if J > 0 else 3.12, 0.0, drop=0.3, valance=0.18, mats=awn)
        for gx in gwins:
            window(gx, 1.0, 0.9, 1.25, 0, glazed=True, shut=shut, fbox=True, proud=0.006 if gm == 'stone' else 0.026)
            if gm == 'stone':      # 石牆上的窗：石窗框（Gewände）包住洞口轉角（收邊）
                bx(gx - 0.45 - 0.14, gx - 0.45, 1.0, 2.25, -0.02, 0.04, 'stone_trim')
                bx(gx + 0.45, gx + 0.45 + 0.14, 1.0, 2.25, -0.02, 0.04, 'stone_trim')
                bx(gx - 0.45 - 0.16, gx + 0.45 + 0.16, 2.25, 2.45, -0.02, 0.05, 'stone_trim')

        # ── 樓上 ──
        y = H0
        wins = []
        for fl in range(1, floors):
            y0, y1 = y, y + HU
            Jf = J * fl                         # 每層都出挑（A9：3 層樓的 3 樓也出挑）
            Jp = J * (fl - 1)
            nw = max(1, int((w - 0.8) / 1.9))
            holes = []
            row = []
            for k in range(nw):
                wx = -w / 2 + (k + 0.5) * w / nw
                holes.append((wx - 0.45, wx + 0.45, y0 + 0.85, y0 + 2.1))
                row.append(wx)
            with uvgroup():
                wall_holes(-w / 2, w / 2, y0, y1, Jf - TW, Jf, holes, wall)
                bx(-w / 2, -w / 2 + TW, y0, y1, -D, Jf - TW, wall, skip=(0, 1, 4))
                bx(w / 2 - TW, w / 2, y0, y1, -D, Jf - TW, wall, skip=(0, 1, 4))
                bx(-w / 2, w / 2, y0, y1, -D, -D + TW, wall, skip=(0, 1, 3, 5))
            bx(-w / 2 + TW, w / 2 - TW, y0 - 0.2, y0 + 0.1, -D + TW, Jf - TW, 'floor')
            if J > 0:      # 出挑：樓板樑（bressummer）＋每 0.9 m 一個樑頭（Balkenkopf）＋每根角柱下托架（Knagge）
                RL.cbox(-w / 2 - 0.03, w / 2 + 0.03, y0 - 0.24, y0, Jp - 0.05, Jf + 0.04, 'beam', b=0.005)
                nj = max(2, int(w / 1.2))
                for k in range(nj + 1):
                    x = -w / 2 + 0.12 + (w - 0.24) * k / nj
                    bx(x - 0.07, x + 0.07, y0 - 0.24 - 0.16, y0 - 0.24, Jp - 0.05, Jf - 0.02, 'beam', skip=(1,))
                for px in (-w / 2 + 0.1, w / 2 - 0.1):
                    prism([(px - 0.06, y0 - 0.85, Jp), (px - 0.06, y0 - 0.4, Jp), (px - 0.06, y0 - 0.4, Jf - 0.02)], (0.12, 0, 0), 'beam')
            timber(-w / 2, w / 2, y0, y1, Jf, holes)
            for side_s in (-1, 1):       # 側牆木樑（角柱包住轉角＝收邊）
                with xf(T(side_s * w / 2, 0, (Jf - D) / 2) @ RY(side_s * PI / 2)):
                    timber(-(D + Jf) / 2, (D + Jf) / 2, y0, y1, 0, [], rails=False, braces=False)
            for k, wx in enumerate(row):
                wins.append((fl, k, wx, y0 + 0.85, Jf))
            y = y1
        yT = y
        zfront = J * (floors - 1) if floors > 1 else 0.0

        # 老闆探頭點
        kw = None
        if keep == 'win' and wins:
            cand = [wn for wn in wins if wn[0] == 1]
            kw = cand[keeper_win if keeper_win is not None else len(cand) // 2]
        for wn in wins:
            fl, k, wx, wy, zf_ = wn
            is_k = (wn == kw)
            has_sh = is_k or rnd.random() < SHUT_P.get(kid, 0.5)       # 不是每扇窗都有窗板（真實街景也一樣；省三角形）
            window(wx, wy, 0.9, 1.25, zf_, glazed=not is_k, shut=shut if has_sh else None, fbox=(fl == 1 and (is_k or rnd.random() < 0.6)),
                   muntin=not is_k, proud=0.026)
            if is_k:
                keeper('keeper_' + kid, (wx, wy + 0.47, zf_ + 0.12), side)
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
                if s == 1:                 # 街道那側的椽尾（A10：每 0.8 m 一根，8×14 cm）
                    zw = zc + s * half
                    nr = max(2, int((x1 - x0) / 0.8))
                    for k in range(1, nr):
                        x = x0 + (x1 - x0) * k / nr
                        a_ = Vector((x, yT + 0.02, zw - 0.05)) - nn * 0.08
                        b_ = Vector((x, ye + 0.1, ze - 0.06)) - nn * 0.08
                        beam(tuple(a_), tuple(b_), 0.08, 0.14, 'beam', up=tuple(nn))
            cyl((x0, yr + 0.1, zc), (x1, yr + 0.1, zc), 0.11, n=10, mat=roofm, phase=PI / 10)      # 半圓脊瓦（下半埋在屋面裡）
            for xs in (-1, 1):       # 山牆
                xa = xs * w / 2
                xb = xa - xs * TW
                prism([(xa, yT, zfront), (xa, yT, zb), (xa, yr, zc)], (xb - xa, 0, 0), wall if ground != 'stone' or floors > 1 else gm)
                with xf(T(xa, 0, zc) @ RY(xs * PI / 2)):
                    bx(-half, half, yT, yT + 0.18, -0.04, 0.02, 'beam', skip=(2,))
                    bx(-0.08, 0.08, yT, yr - 0.1, -0.04, 0.02, 'beam', skip=(0, 1, 2))
                    ym = yT + (yr - yT) * 0.45
                    hw = half * (1 - 0.45)
                    bx(-hw, hw, ym - 0.08, ym + 0.08, -0.04, 0.022, 'beam', skip=(2, 3, 5))
            ch_x = rnd.choice((-1, 1)) * (w / 2 - 1.2)
            ch_z = zc - 0.9
        else:
            zf2 = zfront + 0.45
            zb = -D - 0.35
            half = w / 2
            yr = yT + half * tp
            for s in (-1, 1):
                xe = s * (half + ov)
                ye = yT - ov * tp
                nn = Vector((s * math.sin(math.atan(tp)), math.cos(math.atan(tp)), 0))
                P = [Vector((xe, ye, zf2)), Vector((xe, ye, zb)), Vector((0, yr, zb)), Vector((0, yr, zf2))]
                hexa(P + [p + nn * 0.16 for p in P], roofm)
                beam((xe, ye + 0.05, zf2), (0, yr + 0.05, zf2), 0.07, 0.24, 'beam', up=(0, 0, 1), skip=(3, 5))
                bx(xe - 0.06, xe + 0.06, ye - 0.08, ye + 0.1, zb, zf2, 'beam', skip=(1, 2))
            cyl((0, yr + 0.1, zb), (0, yr + 0.1, zf2), 0.11, n=10, mat=roofm, phase=PI / 10)
            for zs, zo in ((zfront, -TW), (-D + TW, -TW)):
                prism([(-half, yT, zs), (half, yT, zs), (0, yr, zs)], (0, 0, zo), wall)
            zz = zfront
            bx(-half, half, yT, yT + 0.18, zz - 0.04, zz + 0.02, 'beam', skip=(2,))
            bx(-0.08, 0.08, yT, yr - 0.1, zz - 0.04, zz + 0.02, 'beam', skip=(0, 1, 2))
            ym = yT + (yr - yT) * 0.55
            hw = half * 0.45
            bx(-hw, hw, ym - 0.08, ym + 0.08, zz - 0.04, zz + 0.022, 'beam', skip=(2, 3, 5))
            for s in (-1, 1):
                _brace(s * half * 0.9, yT + 0.18, s * hw * 0.95, ym - 0.08, zz - 0.04, zz + 0.017, 0.13, 'beam') if s < 0 else \
                    _brace(s * hw * 0.95, ym - 0.08, s * half * 0.9, yT + 0.18, zz - 0.04, zz + 0.017, 0.13, 'beam')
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
            RL.cbox(ch_x - 0.4, ch_x + 0.4, ytop, ytop + 0.12, ch_z - 0.4, ch_z + 0.4, 'stone_trim', b=0.01)
        # ── 招牌：橫臂高 3.45（板底離人行道 ≥ 2.4 m）；有出挑的房子固定在樓上牆面（z＝J），不穿進樓板樑 ──
        if sym:
            sx = sign_x if sign_x is not None else (dx - dw / 2 - 0.45 if dx > -w / 2 + 1.3 else dx + dw / 2 + 0.45)
            sign(sx, 3.45, J, sym, L=max(0.55, 0.9 - J))
        return dict(dx=dx, sw=sw_rng, yT=yT, J=J)


# ───────────────────────── 街道本體 ─────────────────────────
def street():
    """地面（泥土）、石板路（小方石）、人行道（石板）、路緣（1 m 一塊花崗岩、頂面跟人行道齊平）、城門洞內鋪石。
    全部登記到 RL.GROUND（之後放東西查高度）。"""
    RL.GROUND.add(-40, 240, -40, 40, 0.0, 'ground')
    x = -20.0
    while x < 200:
        x1 = min(x + 20, 200)
        bx(x, x1, -0.3, 0.0, -16, -4.5, 'ground')
        bx(x, x1, -0.3, 0.0, 5.4, 18, 'ground')
        if x1 > -14 and x < 188.5:
            a, b = max(x, -14), min(x1, 188.5)
            bx(a, b, -0.3, 0.0, -3.6, 4.4, 'cobble')
            bx(a, b, -0.3, 0.12, -4.5, -3.8, 'pave')
            bx(a, b, -0.3, 0.12, 4.6, 5.4, 'pave')
        if x < -14:
            bx(x, -14, -0.3, 0.0, -4.5, 5.4, 'ground')
        if x1 > 188.5:
            bx(max(x, 188.5), x1, -0.3, 0.0, -4.5, 5.4, 'cobble' if x < 191.5 else 'ground')    # 城門洞內鋪石（M8／R21）
        x = x1
    RL.GROUND.add(-14, 188.5, -3.6, 4.4, 0.0, 'cobble')
    RL.GROUND.add(-14, 188.5, -4.5, -3.6, 0.12, 'pave')
    RL.GROUND.add(-14, 188.5, 4.4, 5.4, 0.12, 'pave')
    rc = random.Random(21)
    RL.curb_run(-14, 188.5, -3.8, -3.6, 0.12, 'curb', rc)
    RL.curb_run(-14, 188.5, 4.4, 4.6, 0.12, 'curb', rc)
    RL.sem('curb', seg=1.0, top=0.12, pave=0.12)


def weeds():
    """街道雜草（vegetation_ground.md G8）：牆腳、路緣兩側、院牆腳的石縫冒出 3～14 cm 小草叢（4～7 片窄葉、寬 ≤ 1.4 cm）。
    越少人踩越多：牆腳 > 路緣 > 路中（路中 0）。"""
    rg = random.Random(77)
    n = 0
    for z_line, y in ((-4.47, 0.12), (5.37, 0.12), (-3.57, 0.0), (4.37, 0.0), (-3.83, 0.12), (4.63, 0.12)):
        x = -13.5
        while x < 188:
            x += rg.uniform(0.8, 3.2) if abs(z_line) > 4.4 else rg.uniform(1.5, 5.0)
            if 39.5 < x < 44.5 and z_line < 0:
                continue
            p = (x, y, z_line + rg.uniform(-0.03, 0.03))
            RL.grass_tuft(p, rg, n=rg.randint(4, 7), h=(0.03, 0.12), w=0.012, mat='grass' if rg.random() < 0.8 else 'grass_dry', segs=1)
            n += 1
    RL.sem('grass', tufts=n, street_len=202.5)


def yard_walls():
    """兩間房子之間較寬的空隙：院牆（石砌＋壓頂）＋木門（直板＋鉸鏈＋門樞，貼著門洞一邊：timber_floating.md 3.1 #3）"""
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
                holes = [(gx - 0.6, gx + 0.6, GB, 1.6)] if b2 - a2 > 2.6 else []
                wall_holes(a2, b2, GB, 1.75, -0.45, 0, holes, 'stone')
                for xe, sx_ in ((a2, -1), (b2, 1)):          # 院牆兩端的收頭石（一根包住牆端前後兩個轉角，牆端收邊）
                    xa_, xb_ = sorted((xe + sx_ * 0.015, xe - sx_ * 0.16))
                    bx(xa_, xb_, 0.0, 1.75, -0.465, 0.015, 'stone_trim')
                RL.split_run(a2 - 0.03, b2 + 0.03, 1.75, 1.88, -0.5, 0.05, 'stone_trim', axis='x', max_len=1.2, rnd=rnd)     # 壓頂分塊
                if holes:
                    RL.cbox(gx - 0.62, gx + 0.62, 1.56, 1.75, -0.46, 0.012, 'stone_trim', b=0.008)      # 門洞過樑（凸出 1.2 cm，不跟牆面共平面）
                    with xf(T(gx - 0.6 + 0.003, 0.05, -0.2)):
                        RL.ledged_door(1.194, 1.5, 'shut_brown', hinge='L', handle_h=0.95, board=0.15, latch=False)
                    bx(gx + 0.35, gx + 0.5, 0.97, 0.99, -0.2, -0.192, 'iron')        # 拇指門閂（貼門板正面）


def lamp(i, x, z=-3.9):
    nm = f'lamp_{i}'
    y0 = RL.gy(x, z)
    with target(nm):
        ORIGIN[nm] = (x, 0, z)
        with xf(T(x, 0, z)):
            cyl((0, y0 - 0.05, 0), (0, y0 + 0.3, 0), 0.16, 0.11, n=8, mat='iron')
            cyl((0, y0 + 0.28, 0), (0, 2.55, 0), 0.055, 0.045, n=8, mat='iron', caps=False)
            sphere((0, 2.58, 0), 0.07, 'iron', seg=6, rings=4)
            bx(-0.17, 0.17, 2.6, 2.64, -0.17, 0.17, 'iron')
            for sx in (-1, 1):
                for sz in (-1, 1):
                    bx(sx * 0.15 - 0.02, sx * 0.15 + 0.02, 2.64, 2.98, sz * 0.15 - 0.02, sz * 0.15 + 0.02, 'iron', skip=(0, 1))
            bx(-0.13, 0.13, 2.64, 2.98, -0.13, 0.13, 'lamp_glow')
            cyl((0, 2.98, 0), (0, 3.0, 0), 0.2, n=4, mat='iron', smooth=False, phase=PI / 4)
            cyl((0, 3.0, 0), (0, 3.16, 0), 0.19, 0.03, n=4, mat='iron', smooth=False, phase=PI / 4)
    ANCH[nm] = dict(pos=[x, y0, z], yaw=0.0)        # 錨點＝實際地面（舊版 y 0，比人行道低 12 cm）


ORIGIN = {}


def oven():
    with target('oven'):
        ORIGIN['oven'] = (0.9, 0, -3.3)
        with xf(T(0.9, 0, -3.3)):
            bx(-0.72, 0.72, GB, 0.58, -0.66, 0.66, 'oven_brick')
            RL.cbox(-0.76, 0.76, 0.56, 0.62, -0.7, 0.7, 'stone_trim', b=0.01)
            sphere((0, 0.6, -0.05), (0.66, 0.72, 0.62), 'oven_brick', seg=16, rings=8, uv=True)      # 經緯度 UV：磚一圈一圈（stone.md #8）
            wall_holes(-0.4, 0.4, 0.6, 1.18, 0.34, 0.66, [(-0.2, 0.2, 0.62, 1.02)], 'oven_brick')
            RL.cbox(-0.44, 0.44, 1.14, 1.22, 0.32, 0.7, 'stone_trim', b=0.008)
            bx(-0.2, 0.2, 0.62, 1.02, 0.3, 0.635, 'soot')
            RL.cbox(-0.26, 0.26, 0.58, 0.63, 0.5, 0.78, 'stone_trim', b=0.006)
            cyl((0, 1.0, -0.4), (0, 1.75, -0.4), 0.11, n=8, mat='oven_brick')
            cyl((0, 1.75, -0.4), (0, 1.8, -0.4), 0.15, n=8, mat='stone_trim')
    ANCH['oven'] = dict(pos=[0.9, 0, -3.3], yaw=PI, mouth=[0.9, 0.82, -2.66])
    # 窯旁的柴堆（furniture.md F8）：放在人行道上、兩根墊木、劈柴 0.4 m、上排卡在下排兩根之間（用內切半徑算高度）
    y0 = RL.gy(2.1, -4.2)
    for zz in (-4.38, -4.02):
        bx(1.7, 2.5, y0, y0 + 0.05, zz - 0.03, zz + 0.03, 'bark')
    r = 0.07
    ri = r * math.cos(PI / 6)
    for row, cnt in ((0, 5), (1, 4)):
        for k in range(cnt):
            x = 1.78 + k * 0.155 + (0.0775 if row else 0) + 0.01
            yy = y0 + 0.05 + ri - 0.004 + row * (2 * ri * math.cos(PI / 6) - 0.006)
            cyl((x, yy, -4.42), (x, yy, -4.0), r, n=6, mat='bark', phase=PI / 6)


def stairs():
    """花店前石階（stone.md #5）：3 級、級高 0.12、踏面 0.39 → 2R＋T＝0.63（戶外 0.60～0.66）；
    每級拆成 2 塊條石（≤ 1.6 m、8 mm 縫）、前緣倒角 1 cm；拿掉舊的灰色前緣條。"""
    T_ = 0.39
    with target('stairs'):
        ORIGIN['stairs'] = (41.5, 0, -3.2)
        for k in range(3):
            zf_ = -4.0 + (3 - k) * T_
            top = (k + 1) * 0.12
            for xa, xb in ((39.9, 41.5), (41.5, 43.1)):
                RL.cbox(xa + 0.004, xb - 0.004, GB, top, -4.0, zf_, 'stone_step', b=0.012, force=True)
        # 右端缺角後殘留的石塊（後半段還在）
        RL.cbox(43.1, 44.0, GB, 0.36, -4.0, -4.0 + T_, 'stone_step', b=0.01)
        RL.cbox(43.1, 44.0, GB, 0.24, -4.0 + T_, -3.35, 'stone_step', b=0.01)
        RL.cbox(43.15, 43.9, GB, 0.05, -2.83, -3.35, 'stone_grey', b=0.005)
    ANCH['stairs'] = dict(pos=[41.5, 0, -3.2], yaw=PI, x=[39.9, 43.1], z=[-4.0, round(-4.0 + 3 * T_, 3)], step_h=0.12, tread=T_)
    RL.sem('stairs', riser=0.12, tread=T_, n=3, max_block=1.6, p=[41.5, 0.0, -3.4])
    # 花店門口的平台
    RL.split_run(39.9, 44.0, GB, 0.36, -4.5, -4.0, 'stone_step', axis='x', max_len=1.4, b=0.012, force=True)
    # 碎塊（獨立物件，幾何以修好後的位置為準：二級的 L 形，物件放在掉落的位置）
    with target('step_broken'):
        ORIGIN['step_broken'] = (43.55, 0.12, -3.0)
        RL.cbox(43.1, 44.0, -0.005, 0.24, -3.35, -4.0 + 2 * T_, 'stone_step', b=0.008)
        RL.cbox(43.1, 44.0, -0.005, 0.12, -4.0 + 2 * T_, -2.83, 'stone_step', b=0.008)
    ANCH['step_broken'] = dict(pos=[43.4, 0.15, -2.85], rot=[0.2, 0.3, -0.35], yaw=0.3,
                               fixed_pos=[43.55, 0.12, -3.0], fixed_rot=[0, 0, 0])


def flower_bucket(c, h=0.38, r=0.18, n_st=10, fm='flower_red', rg=None):
    """小花桶（12 片桶板、2 道箍、開口）＋一把切花（綠莖＋花頭，看得到一枝一枝）"""
    rg = rg or rnd
    RL.barrel_staved(c, h=h, r_end=r * 0.9, r_belly=r, staves=10, hoops=2, open_top=True, water='soil', segs=2)
    c = Vector(c)
    for k in range(n_st):
        a = rg.uniform(0, 2 * PI); rr = rg.uniform(0, r * 0.6)
        p = c + Vector((rr * math.cos(a), h * 0.8, rr * math.sin(a)))
        q = p + Vector(((rr + 0.03) * math.cos(a) * 0.6, rg.uniform(0.25, 0.42), (rr + 0.03) * math.sin(a) * 0.6))
        cyl(tuple(p), tuple(q), 0.004, n=3, mat='stem', caps=False)
        sphere(tuple(q + Vector((0, 0.02, 0))), (0.04, 0.025, 0.04), fm, seg=6, rings=3, jitter=0.12, rnd=rg)
    RL.leaf_cards(tuple(c + Vector((0, h + 0.08, 0))), 0.13, 0.1, 0.13, 5, rg, mat='hedge', size=(0.16, 0.24))


def flower_stall():
    """花攤（furniture.md F3）：四腳桌（板拼檯面、下層板）＋後方兩級階梯架（兩片側板撐住、不再懸空的斜板）；
    花放在架子上的小陶盆／地上的小木桶（花桶避開花店女孩的站位 (38.3, −3.0)）"""
    with target('flower_stall'):
        ORIGIN['flower_stall'] = (37.3, 0, -3.2)
        with xf(T(37.3, 0, -3.2)):
            y0 = ly(0, 0)
            RL.planks(-0.8, 0.8, y0 + 0.74, y0 + 0.78, -0.4, 0.4, 'wood', along='x', board=0.2, gap=0.002, bevel=0.004, force=True)
            for sx in (-1, 1):
                for sz in (-1, 1):
                    RL.cbox(sx * 0.74 - 0.04, sx * 0.74 + 0.04, y0, y0 + 0.74, sz * 0.34 - 0.04, sz * 0.34 + 0.04, 'wood_dark', b=0.003)
                bx(sx * 0.74 - 0.03, sx * 0.74 + 0.03, y0 + 0.62, y0 + 0.7, -0.3, 0.3, 'wood_dark')          # 牙板
            RL.planks(-0.7, 0.7, y0 + 0.18, y0 + 0.21, -0.3, 0.3, 'wood', along='x', board=0.2, gap=0.003)
            for sz in (-1, 1):
                bx(-0.7, 0.7, y0 + 0.14, y0 + 0.18, sz * 0.3 - 0.02, sz * 0.3 + 0.02, 'wood_dark')      # 下層板托木
            # 兩級階梯架
            yt = y0 + 0.78
            for sx in (-1, 1):
                prism([(sx * 0.72, yt, -0.4), (sx * 0.72, yt, -0.06), (sx * 0.72, yt + 0.2, -0.06), (sx * 0.72, yt + 0.4, -0.24),
                       (sx * 0.72, yt + 0.4, -0.4)], (-sx * 0.02, 0, 0), 'wood')
            RL.planks(-0.7, 0.7, yt + 0.18, yt + 0.2, -0.24, -0.06, 'wood', along='x', board=0.18, gap=0.002, bevel=0.004, force=True)
            RL.planks(-0.7, 0.7, yt + 0.38, yt + 0.4, -0.4, -0.24, 'wood', along='x', board=0.16, gap=0.002, bevel=0.004, force=True)
            for tier, (yy, zz) in enumerate(((yt + 0.2, -0.15), (yt + 0.4, -0.32))):
                for k in range(4):
                    x = -0.52 + k * 0.35
                    cyl((x, yy, zz), (x, yy + 0.11, zz), 0.06, 0.075, n=8, mat='brick')       # 陶盆
                    RL.leaf_cards((x, yy + 0.17, zz), 0.09, 0.07, 0.09, 3, rnd, mat='hedge', size=(0.14, 0.2))
                    fm = FLOWERS[(k + tier * 2) % len(FLOWERS)]
                    for j in range(3):
                        sphere((x + rnd.uniform(-0.05, 0.05), yy + 0.17 + rnd.uniform(0, 0.05), zz + rnd.uniform(-0.04, 0.04)),
                               (0.035, 0.022, 0.035), fm, seg=6, rings=3, jitter=0.12, rnd=rnd)
            # 檯面上 2 個花桶
            for k, x in enumerate((-0.45, 0.35)):
                flower_bucket((x, y0 + 0.78, 0.15), h=0.3, r=0.13, n_st=8, fm=FLOWERS[k + 1])
            # 地上的花桶（避開花店女孩 NPC 站位）
            for k, (x, z) in enumerate(((-1.05, 0.25), (-1.02, -0.17), (0.1, 0.62))):      # 第二桶舊位置 z −0.35 會壓到路緣
                flower_bucket((x, ly(x, z), z), fm=FLOWERS[k])
    ANCH['flower_stall'] = dict(pos=[37.3, 0, -3.2], yaw=PI)


def table_items(x, y, z):
    """酒館桌上：木盤＋麵包、陶壺、2 個杯（furniture.md 3.1：桌太空）"""
    cyl((x, y, z), (x, y + 0.02, z), 0.14, n=12, mat='wood')
    sphere((x, y + 0.06, z), (0.09, 0.045, 0.06), 'bread', seg=8, rings=4)
    cyl((x + 0.35, y, z + 0.05), (x + 0.35, y + 0.18, z + 0.05), 0.07, 0.05, n=10, mat='brick')
    for dx_ in (-0.35, 0.6):
        cyl((x + dx_, y, z - 0.1), (x + dx_, y + 0.12, z - 0.1), 0.04, 0.045, n=8, mat='gilt')


# ───────────────────────── 特殊商店 ─────────────────────────
def build_bakery():
    house('bakery', 'N', 0, 7, D=6.5, floors=2, roof='side', wall='plaster_cream', roofm='roof_red', shut='shut_brown',
          sym='bread', keep='door', door_x=-2.0, ground='stone', awn=('linen_red', 'linen_white'), sign_x=-0.85)
    with xf(frame('N', 0)):
        KEEP['keeper_bakery'] = ((-2.0, 1.55, -4.38), PI)
        # 窗台外加寬的擱板（板拼＋3 支鐵托架，F17），擺麵包
        RL.planks(-0.05, 2.95, 0.86, 0.9, 0.0, 0.4, 'wood', along='x', board=0.2, gap=0.002, bevel=0.004, force=True)
        for x in (0.1, 1.45, 2.8):
            RL.bracket_iron_l((x, 0.86, 0.0), (0, 0, 1), (0, -1, 0), 0.36, 0.3)
        for k in range(7):
            x = 0.2 + k * 0.38
            r_ = (0.16, 0.08, 0.1) if k % 3 else (0.12, 0.1, 0.12)
            sphere((x, 0.906 + r_[1] * 0.9, 0.22 + (0.06 if k % 2 else -0.04)), r_, 'bread', seg=8, rings=4)
        bx(0.15, 2.75, 0.9, 0.906, 0.05, 0.35, 'linen_white')          # 墊布 6 mm
        # 門邊的長椅（F10：座板＋腳板＋橫撐，腳底在人行道上）＋麵粉袋
        yb = ly(-3.05, 0.2)
        RL.bench(-3.45, -2.65, 0.21, yb, h=0.46, d=0.3)
        sphere((-3.05, yb + 0.46 + 0.17, 0.2), (0.2, 0.18, 0.16), 'linen_white', seg=8, rings=4, jitter=0.06, rnd=rnd)
    oven()


def build_flower():
    house('flower', 'N', 40, 8, D=6.5, floors=2, roof='front', wall='plaster_pink', roofm='roof_red', shut='shut_green',
          sym='flower', keep='door', door_x=1.5, ground='stone', floor_y=0.36, awn=('linen_green', 'linen_white'))
    with xf(frame('N', 40)):
        KEEP['keeper_flower'] = ((41.5, 1.95, -4.35), PI)
        for x in (-3.6, 3.65):        # 牆邊花盆
            y0 = ly(x, 0.3)
            cyl((x, y0 - 0.01, 0.3), (x, y0 + 0.45, 0.3), 0.22, 0.26, n=10, mat='brick')
            bx(x - 0.2, x + 0.2, y0 + 0.4, y0 + 0.42, 0.12, 0.48, 'soil')
            RL.leaf_cards((x, y0 + 0.66, 0.3), 0.3, 0.24, 0.28, 14, rnd, mat='hedge', size=(0.2, 0.3), shell_mat='hedge_shell')
            for j in range(6):
                a = j * PI / 3
                sphere((x + 0.15 * math.cos(a), y0 + 0.78 + rnd.uniform(0, 0.08), 0.3 + 0.15 * math.sin(a)), (0.045, 0.03, 0.045), 'flower_pink', seg=6, rings=3)
    stairs()
    flower_stall()


def crafter_shelf_items(yy):
    x = -3.0
    while x < 2.95:
        kind = rnd.random()
        if kind < 0.35:
            r = rnd.uniform(0.09, 0.15)
            _sym_gear((x + r, yy + r * 1.06, -2.84), r, 'gilt', 0.05, 6)       # 齒輪立在層板上（齒尖碰板，F7）
            x += 2 * r + 0.12
        elif kind < 0.6:
            hgt = rnd.uniform(0.26, 0.38)
            RL.cbox(x, x + 0.24, yy, yy + hgt, -2.95, -2.78, 'wood_dark', b=0.003)
            cyl((x + 0.12, yy + hgt * 0.6, -2.785), (x + 0.12, yy + hgt * 0.6, -2.765), 0.09, n=12, mat='paper')
            cyl((x + 0.12, yy + hgt * 0.6, -2.78), (x + 0.12, yy + hgt * 0.6, -2.76), 0.1, n=12, mat='gilt')
            x += 0.34
        else:
            s = rnd.uniform(0.14, 0.24)
            m = rnd.choice(['wood', 'paint_red', 'paint_blue', 'paint_green', 'wood_dark'])
            RL.cbox(x, x + s, yy, yy + s * 0.7, -2.92, -2.92 + s * 0.8, m, b=0.003)
            bx(x - 0.005, x + s + 0.005, yy + s * 0.7 - 0.02, yy + s * 0.7 + 0.005, -2.925, -2.915 + s * 0.8, 'gilt')
            x += s + 0.1


def build_crafter():
    house('crafter', 'N', 80, 8, D=6.5, floors=2, roof='side', wall='plaster_ochre', roofm='roof_slate', shut='shut_blue',
          sym='musicbox', keep=None, open_front=True, shopwin=False, no_door=True, sign_x=-3.75, ground='stone', pitch=48)
    with xf(frame('N', 80)):
        # 開放店面的石檻平台：室內地板 0.15 延伸到牆外 0.5 m（櫃台整個站在同一個平面上，F14）
        RL.split_run(-3.5, 3.5, GB, 0.15, -TW, 0.55, 'stone_step', axis='x', max_len=1.2, b=0.012, force=True)
        RL.GROUND.add(77.5, 82.5, -4.5, -3.95, 0.15, 'crafter_sill')
        # 折疊木門板（收在兩側）：每片之間 3 個小鉸鏈、上方吊軌（L3）
        L = 0.6
        for s in (-1, 1):
            p = Vector((s * 3.5, 0.17, 0.0))
            for k in range(3):
                a = math.radians(18)
                d = Vector((-s * math.sin(a), 0, math.cos(a) if k % 2 == 0 else -math.cos(a)))
                q = p + d * L
                ang = math.atan2(d.x, d.z)
                with xf(T(p.x, p.y, p.z) @ RY(ang - PI / 2)):
                    RL.planks(0.0, L, 0.0, 2.7, -0.025, 0.025, 'shut_blue', along='y', board=0.15, gap=0.0008, bevel=0.003)
                for yy in (0.4, 1.35, 2.3):
                    cyl((p.x, p.y + yy, p.z), (p.x, p.y + yy + 0.08, p.z), 0.012, n=6, mat='iron')
                p = q
        RL.cbox(-3.5, 3.5, 2.87, 2.91, -0.02, 0.55, 'iron', b=0.002)       # 吊軌（在過樑下）
        # 室內：隔間後牆、層架（托架每 ≤ 0.85 m）、櫃台
        bx(-3.7, 3.7, 0.15, 3.0, -3.25, -3.0, 'interior')
        bx(-3.7, -3.45, 0.15, 3.0, -3.0, -0.3, 'interior')
        bx(3.45, 3.7, 0.15, 3.0, -3.0, -0.3, 'interior')
        bx(-3.7, 3.7, 2.95, 3.0, -3.0, -0.3, 'interior')
        for k in range(3):
            yy = 1.25 + k * 0.5
            RL.wall_shelf(-3.2, 3.2, yy, -3.0, 0.32, mat='wood', bracket='wood_dark', zdir=1, t=0.035, max_span=0.85)
            crafter_shelf_items(yy)
        # 櫃台（框＋直板拼面＋踢腳＋前凸 4 cm 的檯面）：x 78.3～81.7、z −4.9～−4.0，頂 1.0
        z0c, z1c = -0.4, 0.45
        bx(-1.7, 1.7, 0.15, 0.23, z0c + 0.04, z1c - 0.03, 'wood_dark')                         # 踢腳
        RL.planks(-1.7, 1.7, 0.23, 0.95, z1c - 0.025, z1c, 'wood', along='y', board=0.14, gap=0.001, bevel=0.003)
        for x in (-1.7, 1.7):
            RL.cbox(x - 0.04 if x < 0 else x - 0.04, x + 0.04, 0.15, 0.95, z0c, z1c - 0.025, 'wood_dark', b=0.003)
        RL.planks(-1.66, 1.66, 0.23, 0.95, z0c, z0c + 0.02, 'wood', along='y', board=0.16, gap=0.002)          # 背板
        RL.planks(-1.75, 1.75, 0.96, 1.0, z0c - 0.02, z1c + 0.04, 'wood', along='x', board=0.22, gap=0.002, bevel=0.004, force=True)
        for zz_ in (z0c, z1c - 0.045):
            bx(-1.7, 1.7, 0.92, 0.96, zz_, zz_ + 0.045, 'wood_dark')          # 檯面下的前後橫檔
        cyl((1.45, 1.0, 0.25), (1.45, 1.05, 0.25), 0.07, n=10, mat='gilt')
        cyl((1.45, 1.05, 0.25), (1.45, 1.2, 0.25), 0.025, n=8, mat='linen_white')
        sphere((1.45, 1.24, 0.25), (0.02, 0.04, 0.02), 'warm_glow', seg=5, rings=3)
        # 室內的吊燈：鐵框燈籠（四角柱＋頂底框，看得到裡面的暖光；舊版六面封死，timber 3.3）
        for x in (-1.8, 1.8):
            bx(x - 0.01, x + 0.01, 2.45, 2.95, -1.4, -1.38, 'iron')
            bx(x - 0.14, x + 0.14, 2.43, 2.46, -1.53, -1.25, 'iron')
            bx(x - 0.14, x + 0.14, 2.15, 2.18, -1.53, -1.25, 'iron')
            for sx in (-1, 1):
                for sz in (-1, 1):
                    bx(x + sx * 0.13 - 0.01, x + sx * 0.13 + 0.01, 2.18, 2.43, -1.39 + sz * 0.13 - 0.01, -1.39 + sz * 0.13 + 0.01, 'iron')
            bx(x - 0.11, x + 0.11, 2.18, 2.43, -1.5, -1.28, 'warm_glow')
        # 工作檯（F15）：7 cm 檯面、4 腳 8 cm、橫撐、下層板
        RL.planks(-3.3, -2.0, 0.83, 0.9, -2.4, -1.6, 'wood', along='x', board=0.2, gap=0.002, bevel=0.004, force=True)
        for sx in (-3.22, -2.08):
            for sz in (-2.32, -1.68):
                RL.cbox(sx - 0.04, sx + 0.04, 0.15, 0.83, sz - 0.04, sz + 0.04, 'wood_dark', b=0.003)
            bx(sx - 0.02, sx + 0.02, 0.3, 0.36, -2.32, -1.68, 'wood_dark')
        RL.planks(-3.22, -2.08, 0.3, 0.32, -2.28, -1.72, 'wood', along='x', board=0.19, gap=0.003)
        _sym_gear((-2.6, 0.9 + 0.12 * 1.06, -2.0), 0.12, 'gilt', 0.04, 8)
    KEEP['keeper_crafter'] = ((80.0, 1.6, -5.0), PI)
    ANCH['crafter_counter'] = dict(pos=[80.0, 1.0, -4.2], yaw=PI, note='音樂盒放這裡')


def build_tavern():
    house('tavern', 'N', 98, 9, D=7.0, floors=2, roof='side', wall='plaster_white', roofm='roof_brown', shut='shut_red',
          sym='mug', keep='door', door_x=-1.6, ground='stone', pitch=42)
    with xf(frame('N', 98)):
        for x in (-2.75, -0.45):
            RL.barrel_staved((x, ly(x, 0.5), 0.5), h=0.88, r_end=0.27, r_belly=0.33, staves=20, hoops=6)
        # 戶外桌＋2 長椅：整組移到石板路上（F9：不跨路緣）；長椅內緣伸進桌下 7 cm（F22）
        cz, d = 1.75, 0.75
        y0 = ly(2.4, cz)
        RL.trestle_table(1.6, 3.2, cz - d / 2, cz + d / 2, y0, h=0.75)
        for sz in (-1, 1):
            RL.bench(1.6, 3.2, cz + sz * (d / 2 + 0.09), y0, h=0.46, d=0.3)
        table_items(2.1, y0 + 0.75, cz)
    ANCH['tavern_table'] = dict(pos=[100.4, 0.75, -2.75], yaw=PI)


def build_cottage():
    """未婚妻的木屋（timber_floating.md A18～A20、doors.md M5）：圓木一根根疊（⌀28 cm、轉角交錯伸出 25 cm）、
    中間填縫；門口 2 級石階；籬笆立柱每 2 m 埋地 0.6 m、尖樁 8 cm 寬縫 7 cm 釘在橫樑上；院門有門柱＋鉸鏈。"""
    cx, w, D = 160.0, 7.0, 4.9
    EXT['N'].append((cx - w / 2, cx + w / 2))
    with xf(T(cx, 0, -6.0)):
        hW = 2.55
        fy = 0.35
        p0, p1 = W((-w / 2 + TW, 0, -D + TW)), W((w / 2 - TW, 0, -TW))
        RL.GROUND.add(p0.x, p1.x, p0.z, p1.z, fy + 0.04, 'cottage_floor')
        RL.cbox(-w / 2 - 0.05, w / 2 + 0.05, GB, fy, -D - 0.05, 0.05, 'stone', b=0.01)          # 石基礎
        holes = [(-2.1, -1.1, fy, 2.35), (0.1, 1.5, 0.95, 2.05)]
        # 圓木牆：前後牆的木頭在 y_k，側牆錯半根（轉角咬合），每根伸出轉角 0.25 m
        r = 0.14
        k = 0
        y = fy + r
        while y < hW - 0.05:
            for wall_ in ('front', 'back', 'left', 'right'):
                off = 0.0 if wall_ in ('front', 'back') else r
                yy = y + off
                if yy > hW - 0.02:
                    continue
                if wall_ in ('front', 'back'):
                    z = -0.15 if wall_ == 'front' else -D + 0.15
                    xs = [(-w / 2 - 0.25, w / 2 + 0.25)]
                    if wall_ == 'front':
                        for h in holes:
                            if h[2] - r < yy < h[3] + r:
                                xs = [(a, b) for (a, b) in sum([[(a, min(b, h[0])), (max(a, h[1]), b)] for a, b in xs], []) if b - a > 0.05]
                    for a, b in xs:
                        cyl((a, yy, z), (b, yy, z), r, n=8, mat='logwood', phase=PI / 8)
                else:
                    x = -w / 2 + 0.15 if wall_ == 'left' else w / 2 - 0.15
                    cyl((x, yy, 0.25), (x, yy, -D - 0.25), r, n=8, mat='logwood', phase=PI / 8)
            y += 2 * r - 0.02
            k += 1
        with uvgroup():          # 填縫（圓木之間看得到的灰泥層）
            wall_holes(-w / 2, w / 2, fy, hW, -0.2, -0.1, holes, 'chink')
            bx(-w / 2 + 0.1, -w / 2 + 0.2, fy, hW, -D + 0.1, -0.1, 'chink')
            bx(w / 2 - 0.2, w / 2 - 0.1, fy, hW, -D + 0.1, -0.1, 'chink')
            bx(-w / 2, w / 2, fy, hW, -D + 0.1, -D + 0.2, 'chink')
        bx(-w / 2 - 0.05, w / 2 + 0.05, hW - 0.2, hW, -0.1, 0.08, 'beam')
        bx(-w / 2 + TW, w / 2 - TW, fy - 0.02, fy + 0.015, -D + TW, -TW, 'floor')
        RL.planks(-w / 2 + TW, w / 2 - TW, fy + 0.015, fy + 0.04, -D + TW, -TW, 'floor', along='x', board=0.18, gap=0.003)     # 地板條（從窗看得到）
        bx(-w / 2 + TW, w / 2 - TW, hW - 0.12, hW, -D + TW, -TW, 'floor')   # 天花板
        # 門＋門口 2 級石階（每級 0.145 高、0.30 深；舊版門檻只露 7 cm，M5）
        door(-1.6, 1.0, 2.0 + fy, 0.0, 'shut_green', trim='beam', opened=0, floor=fy + 0.04)
        yg = 0.06
        for k2, (top, z1) in enumerate(((yg + 0.145, 0.64), (fy, 0.32))):          # 踏面 0.32 → 2R＋T＝0.61
            RL.cbox(-2.2, -1.0, GB, top, 0.0, z1, 'stone_step', b=0.012, force=True)
        RL.sem('stairs', riser=0.145, tread=0.32, n=2, max_block=1.2, p=RL.wpt((-1.6, 0.2, 0.4)))
        # 真的窗洞：中心 x=+0.8、y=1.5，1.4×1.1，木窗框＋十字窗櫺，沒有玻璃
        x0, x1, y0, y1 = 0.1, 1.5, 0.95, 2.05
        bx(x0 - 0.1, x0, y0 - 0.05, y1 + 0.05, -TW, 0.05, 'beam')
        bx(x1, x1 + 0.1, y0 - 0.05, y1 + 0.05, -TW, 0.05, 'beam')
        bx(x0 - 0.1, x1 + 0.1, y1, y1 + 0.12, -TW, 0.06, 'beam')
        RL.sill(x0 - 0.15, x1 + 0.15, y0, -TW, 0.0, 0.14, 'beam', drop=0.02, h=0.1)          # 木窗台也要洩水＋滴水槽（4.2 #20）
        bx(0.77, 0.83, y0, y1, -0.2, -0.12, 'beam')
        bx(x0, x1, 1.47, 1.53, -0.2, -0.12, 'beam')
        for s in (-1, 1):
            hx = x0 - 0.1 if s < 0 else x1 + 0.1
            M = T(hx, y0 - 0.04, 0.056) @ (MIRX if s < 0 else Matrix.Identity(4))
            with xf(M):
                RL.shutter(0.72, 1.15, 'shut_green', t=0.032, ledge_side=1, boards=3)
        flowerbox(0.8, y0 - 0.105, 0.0, 1.3, 'shut_green')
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
        cyl((-w / 2 - 0.35, yr + 0.1, zc), (w / 2 + 0.35, yr + 0.1, zc), 0.11, n=10, mat='roof_brown', phase=PI / 10)
        for xs in (-1, 1):
            prism([(xs * w / 2, hW, 0), (xs * w / 2, hW, -D), (xs * w / 2, yr, zc)], (-xs * TW, 0, 0), 'logwood')
        bx(-2.3, -1.7, hW - 0.3, yr + 0.8, zc - 1.0, zc - 0.4, 'stone')
        # 老虎窗
        bx(1.3, 2.5, hW, hW + 1.2, -0.7, -0.1, 'logwood')
        bx(1.5, 2.3, hW + 0.25, hW + 0.95, -0.1, -0.08, 'win')
        bx(1.86, 1.94, hW + 0.25, hW + 0.95, -0.08, -0.05, 'beam')
        prism([(1.2, hW + 1.2, 0.05), (2.6, hW + 1.2, 0.05), (1.9, hW + 1.75, 0.05)], (0, 0, -1.2), 'roof_brown')
        # 屋內：餐桌（四腳＋牙板、白桌布、花、燭台）、2 把椅子（椅背接在後腳延伸的立柱上，F16）
        tx, tz, th = 0.8, -1.85, fy + 0.04 + 0.72
        fl = fy + 0.04
        RL.planks(tx - 0.7, tx + 0.7, th - 0.04, th, tz - 0.42, tz + 0.42, 'wood', along='x', board=0.21, gap=0.002, bevel=0.004, force=True)
        for sx in (-1, 1):
            for sz in (-1, 1):
                RL.cbox(tx + sx * 0.6 - 0.035, tx + sx * 0.6 + 0.035, fl, th - 0.04, tz + sz * 0.33 - 0.035, tz + sz * 0.33 + 0.035, 'wood_dark', b=0.003)
            bx(tx + sx * 0.6 - 0.015, tx + sx * 0.6 + 0.015, th - 0.14, th - 0.04, tz - 0.3, tz + 0.3, 'wood_dark')
        for sz in (-1, 1):
            bx(tx - 0.57, tx + 0.57, th - 0.14, th - 0.04, tz + sz * 0.33 - 0.015, tz + sz * 0.33 + 0.015, 'wood_dark')
        bx(tx - 0.78, tx + 0.78, th, th + 0.004, tz - 0.5, tz + 0.5, 'linen_white')          # 桌布 4 mm
        bx(tx - 0.78, tx + 0.78, th - 0.25, th + 0.002, tz + 0.498, tz + 0.502, 'linen_white')
        bx(tx - 0.78, tx + 0.78, th - 0.25, th + 0.002, tz - 0.502, tz - 0.498, 'linen_white')
        bx(tx - 0.782, tx - 0.778, th - 0.25, th + 0.002, tz - 0.5, tz + 0.5, 'linen_white')
        bx(tx + 0.778, tx + 0.782, th - 0.25, th + 0.002, tz - 0.5, tz + 0.5, 'linen_white')
        RL.sem('table', top_y=round(th, 3), floor_y=round(fl, 3), p0=RL.wpt((tx - 0.7, fl, tz - 0.42)), p1=RL.wpt((tx + 0.7, th, tz + 0.42)))
        cyl((tx - 0.15, th + 0.003, tz), (tx - 0.15, th + 0.2, tz), 0.06, 0.05, n=8, mat='paint_blue')
        RL.leaf_cards((tx - 0.15, th + 0.26, tz), 0.09, 0.07, 0.09, 4, rnd, mat='hedge', size=(0.14, 0.2))
        for k, fm in enumerate(('flower_red', 'flower_yellow', 'flower_pink', 'flower_white')):
            a = k * PI / 2
            cyl((tx - 0.15, th + 0.18, tz), (tx - 0.15 + 0.07 * math.cos(a), th + 0.29, tz + 0.07 * math.sin(a)), 0.004, n=3, mat='stem', caps=False)
            sphere((tx - 0.15 + 0.07 * math.cos(a), th + 0.3, tz + 0.07 * math.sin(a)), 0.035, fm, seg=6, rings=3)
        for dx_ in (0.25, 0.42):
            cyl((tx + dx_, th + 0.003, tz - 0.05), (tx + dx_, th + 0.04, tz - 0.05), 0.06, n=10, mat='gilt')
            cyl((tx + dx_, th + 0.04, tz - 0.05), (tx + dx_, th + 0.22, tz - 0.05), 0.015, n=6, mat='gilt')
            cyl((tx + dx_, th + 0.22, tz - 0.05), (tx + dx_, th + 0.34, tz - 0.05), 0.018, n=6, mat='linen_white')
            sphere((tx + dx_, th + 0.37, tz - 0.05), (0.014, 0.03, 0.014), 'warm_glow', seg=5, rings=3)
        for k, (px, pz) in enumerate(((tx - 0.35, tz + 0.1), (tx + 0.3, tz - 0.1))):
            cyl((px, th + 0.003, pz), (px, th + 0.018, pz), 0.11, n=12, mat='linen_white')
        for sz in (-1, 1):
            RL.chair(tx, tz + sz * 0.72, fl, face=(0, 0, -sz))
        bx(tx - 0.01, tx + 0.01, 1.85, hW - 0.12, tz - 0.01, tz + 0.01, 'iron')
        cyl((tx, 1.78, tz), (tx, 1.85, tz), 0.22, 0.1, n=10, mat='iron')
        sphere((tx, 1.74, tz), (0.08, 0.06, 0.08), 'warm_glow', seg=6, rings=4)
        # 壁爐（後牆）
        RL.cbox(-1.6, -0.2, fl, 1.4, -D + TW, -D + 0.8, 'stone', b=0.01)
        bx(-1.3, -0.5, fl, 0.95, -D + 0.75, -D + 0.81, 'soot')
        bx(-1.25, -0.55, fl + 0.02, fl + 0.25, -D + 0.6, -D + 0.75, 'warm_glow')
        RL.planks(-1.7, -0.1, 1.4, 1.5, -D + TW, -D + 0.9, 'wood', along='x', board=0.2, gap=0.002)
        # 後牆的餐具架（2 條層板＋托架，F17）
        for yy in (1.14, 1.64):
            RL.wall_shelf(1.4, 2.8, yy, -D + 0.28, 0.25, mat='wood', bracket='wood_dark', zdir=1, t=0.035)      # 貼進圓木 1 cm（圓木之間凹進去，舊位置浮 7 mm）
        for k in range(5):
            cyl((1.55 + k * 0.28, 1.14, -D + 0.43), (1.55 + k * 0.28, 1.37, -D + 0.39), 0.1, n=10, mat='linen_white' if k % 2 else 'paint_blue')
        # 前院 1.5 m 小花園＋籬笆
        bx(-w / 2, w / 2, -0.1, yg, 0.0, 1.5, 'ground')
        RL.cbox(-2.1, -1.1, -0.05, yg + 0.02, 0.64, 1.5, 'stone_step', b=0.008)
        for x in (-3.0, -2.5, 0.2, 0.9, 1.6, 2.4, 3.1):
            z = 0.7 + rnd.uniform(-0.2, 0.3)
            RL.leaf_cards((x, yg + 0.22, z), 0.28, 0.22, 0.26, 10, rnd, mat='hedge', size=(0.2, 0.3), shell_mat='hedge_shell')
            for j in range(3):
                sphere((x + rnd.uniform(-0.15, 0.15), yg + 0.42 + rnd.uniform(0, 0.06), z + rnd.uniform(-0.12, 0.12)), (0.04, 0.025, 0.04), rnd.choice(FLOWERS), seg=6, rings=3)
        for k in range(30):     # 花園的草
            RL.grass_tuft((rnd.uniform(-3.4, 3.4), yg, rnd.uniform(0.1, 1.35)), rnd, n=rnd.randint(5, 8), h=(0.06, 0.18), w=0.012)
        for x0_, x1_ in ((-w / 2, -2.25), (-0.95, w / 2)):
            n = max(1, int(math.ceil((x1_ - x0_) / 2.0)))
            for k in range(n + 1):     # 立柱 10×10、每 ≤ 2 m、埋地 0.6 m、頂端斜頂
                x = x0_ + (x1_ - x0_) * k / n
                bx(x - 0.05, x + 0.05, -0.6, 0.9, 1.25, 1.35, 'wood_dark')
                prism([(x - 0.05, 0.9, 1.25), (x + 0.05, 0.9, 1.25), (x, 0.96, 1.25)], (0, 0, 0.1), 'wood_dark')
            for yy in (0.3, 0.7):
                bx(x0_, x1_, yy - 0.04, yy + 0.04, 1.35, 1.38, 'wood')
            x = x0_ + 0.06
            while x < x1_ - 0.08:          # 尖樁 8 cm 寬、縫 7 cm，釘在橫樑外側
                bx(x, x + 0.08, 0.055, 0.85, 1.38, 1.405, 'wood')
                prism([(x, 0.85, 1.38), (x + 0.08, 0.85, 1.38), (x + 0.04, 0.92, 1.38)], (0, 0, 0.025), 'wood')
                x += 0.15
        # 院門（開著 60°）：門柱＋2 個鉸鏈
        with xf(T(-2.2, 0.08, 1.3) @ RY(math.radians(60))):         # 往院子裡開（舊方向會壓到人行道）
            RL.ledged_door(1.05, 0.75, 'wood', hinge='L', handle_h=0.5, board=0.12, latch=False, inside_dir=-1)
    KEEP['keeper_cottage'] = ((160.8, 1.55, -5.85), PI)
    ANCH['cottage_window'] = dict(pos=[160.8, 1.5, -6.0], yaw=PI, size=[1.4, 1.1])
    ANCH['cottage_door'] = dict(pos=[158.4, 0.39, -6.0], yaw=PI)


def leaf_litter(cx, cz, n, rg, spread=(0.5, 0.35)):
    """落葉一片片（6～10 cm 小平面，平貼地面 2 mm 上），被風吹到牆角、路緣（vegetation_ground.md D6）"""
    P, F = [], []
    y0 = RL.gy(cx, cz) + 0.002
    for k in range(n):
        x = cx + rg.gauss(0, spread[0]); z = cz + rg.gauss(0, spread[1])
        a = rg.uniform(0, 2 * PI); s = rg.uniform(0.03, 0.05)
        u = Vector((math.cos(a), 0, math.sin(a))) * s; v = Vector((-math.sin(a), 0, math.cos(a))) * s * 0.6
        c = Vector((x, y0 + rg.uniform(0, 0.004), z))
        i = len(P)
        P += [c - u, c - v * 0.2, c + u, c + v]
        F.append((i, i + 1, i + 2, i + 3))
    add(P, F, rg.choice(('flower_orange', 'flower_yellow', 'litter')), smooth=False, convex=False, uv=[(0.0, 0.0)] * len(P))


def build_lane():
    for side, z, a, b in (('N', -4.8, 103.3, 135.7), ('S', 5.8, 104.8, 137.7)):
        with uvgroup():
            bx(a, b, GB, 0.85, z - 0.25, z + 0.25, 'stone')
        RL.split_run(a - 0.03, b + 0.03, 0.85, 0.97, z - 0.3, z + 0.3, 'stone_trim', axis='x', max_len=1.2, rnd=rnd)
        for x in [a + 0.3] + list(range(int(a) + 4, int(b) - 1, 6)) + [b - 0.3]:     # 兩端也有墩柱（牆端收頭）
            bx(x - 0.3, x + 0.3, GB, 1.15, z - 0.3, z + 0.3, 'stone')
            RL.cbox(x - 0.34, x + 0.34, 1.15, 1.25, z - 0.34, z + 0.34, 'stone_trim', b=0.01)
        bx(a, b, -0.1, 0.04, (z - 0.3) if side == 'S' else (z - 8), (z + 8) if side == 'S' else (z + 0.3), 'ground')
        za, zb = ((z - 8), (z + 0.3)) if side == 'N' else ((z - 0.3), (z + 8))
        RL.GROUND.add(a, b, za, zb, 0.04, 'lane_verge')
        # 路邊草帶（0.5 m 寬：牆腳、樹穴），每叢 6～10 片
        rg = random.Random(88 if side == 'N' else 89)
        x = a + 0.3
        zg = z - 0.6 if side == 'N' else z + 0.6
        while x < b - 0.3:
            RL.grass_tuft((x, 0.04, zg + rg.uniform(-0.3, 0.3)), rg, n=rg.randint(5, 8), h=(0.08, 0.25), w=0.012, segs=2 if rg.random() < 0.5 else 1)
            x += rg.uniform(0.25, 0.6)
    # 落葉（一片片，堆在路緣、牆角）
    rg = random.Random(41)
    for k in range(14):
        x = 108 + rg.uniform(0, 24)
        z = rg.choice((-3.45, 4.25, -4.3, 5.2)) + rg.uniform(-0.1, 0.1)
        if abs(x - 120) < 2 and abs(z) < 2.5:
            continue
        leaf_litter(x, z, rg.randint(25, 45), rg, spread=(0.4, 0.12))
    # 倒在路中間的枯樹幹（沿 Z 橫躺）：每段軸心高度＝該端半徑 − 1 cm（整條貼地、自重壓陷 1 cm，A21）
    for nm, z0, z1 in (('log_L', -1.4, 0.4), ('log_R', 0.4, 2.2)):
        with target(nm):
            zc = (z0 + z1) / 2
            ORIGIN[nm] = (120, 0.3, zc)
            r0, r1 = (0.3, 0.28) if nm == 'log_L' else (0.28, 0.26)
            y0_, y1_ = r0 - 0.01, r1 - 0.01
            cyl((120, y0_, z0), (120, y1_, z1), r0, r1, n=12, mat='bark', caps=False)
            zcap = z0 if nm == 'log_L' else z1
            zbrk = z1 if nm == 'log_L' else z0
            ycap = y0_ if nm == 'log_L' else y1_
            ybrk = y1_ if nm == 'log_L' else y0_
            cyl((120, ycap, zcap), (120, ycap, zcap + (0.01 if nm == 'log_L' else -0.01)), (r0 if nm == 'log_L' else r1), n=12, mat='woodend')
            cyl((120, ybrk, zbrk), (120, ybrk, zbrk + (-0.01 if nm == 'log_L' else 0.01)), 0.28, n=12, mat='woodend')
            s = 1 if nm == 'log_L' else -1
            for k in range(5):     # 斷口的木刺
                a = 2 * PI * k / 5 + 0.3
                p = Vector((120 + 0.18 * math.cos(a), ybrk + 0.18 * math.sin(a), zbrk))
                prism([p + Vector((-0.06, -0.04, 0)), p + Vector((0.06, -0.04, 0)), p + Vector((0, 0.06, 0))],
                      (0.02 * math.cos(a), 0.02 * math.sin(a), s * rnd.uniform(0.08, 0.18)), 'woodend')
            zb = zc + rnd.uniform(-0.4, 0.4)
            yb_ = (y0_ + y1_) / 2
            cyl((120, yb_ + 0.12, zb), (120.55, yb_ + 0.45, zb + 0.2), 0.07, 0.03, n=6, mat='bark')
        ANCH[nm] = dict(pos=[120, 0.3, round((z0 + z1) / 2, 3)], yaw=0.0, axis='z', length=1.8, radius=0.3)
    with target('crate'):        # 林蔭巷木箱：有蓋（遊戲把酒瓶放在 top_y 0.6 上）
        ORIGIN['crate'] = (116.5, 0, -2.6)
        y0 = RL.gy(116.5, -2.6)
        RL.crate(116.2, 116.8, y0, 0.586, -2.89, -2.31, open_top=False)
    ANCH['crate'] = dict(pos=[116.5, 0, -2.6], yaw=0.0, top_y=0.6)


def build_gate():
    X0, X1 = 188.5, 191.5
    zc = 0.4
    oz0, oz1 = zc - 2.5, zc + 2.5
    spring = 3.5            # 拱起點，頂 6.0
    H = 9.0
    with uvgroup():
        bx(X0, X1, GB, H, -14, oz0, 'stone_grey')
    with uvgroup():
        bx(X0, X1, GB, H, oz1, 16, 'stone_grey')
    n = 12
    for k in range(n):
        a0, a1 = PI * k / n, PI * (k + 1) / n
        za, zb = zc - 2.5 * math.cos(a0), zc - 2.5 * math.cos(a1)
        ya, yb = spring + 2.5 * math.sin(a0), spring + 2.5 * math.sin(a1)
        P = [(X0, ya, za), (X0, yb, zb), (X0, H, zb), (X0, H, za)]
        hexa([Vector(p) for p in P] + [Vector((X1, p[1], p[2])) for p in P], 'stone_grey')
        # 拱石：每塊微縮 4 mm 留放射縫；第 6、7 塊（拱心）凸出 3 cm
        za2, zb2 = zc - 3.0 * math.cos(a0), zc - 3.0 * math.cos(a1)
        ya2, yb2 = spring + 3.0 * math.sin(a0), spring + 3.0 * math.sin(a1)
        sh = 0.004
        P = [(za + (zb - za) * 0.0, ya), (zb, yb), (zb2, yb2), (za2, ya2)]
        cz_, cy_ = sum(p[0] for p in P) / 4, sum(p[1] for p in P) / 4
        P = [(cz_ + (pz - cz_) * (1 - sh / 0.25), cy_ + (py - cy_) * (1 - sh / 0.25)) for pz, py in P]
        xo = 0.15 if k in (5, 6) else 0.12
        hexa([Vector((X0 - xo, py, pz)) for pz, py in P] + [Vector((X0 + 0.02, py, pz)) for pz, py in P], 'stone_trim')
    for z in (oz0 - 0.5, oz1):
        RL.split_run(X0 - 0.12, X0 + 0.02, GB, spring, z, z + 0.5, 'stone_trim', axis='y', max_len=0.9)
    for xa, xb in ((X0 - 0.05, X0 + 0.5), (X1 - 0.5, X1 + 0.05)):
        z = -14.0
        while z < 16:
            if not (-8.6 < z < -2.6 or 3.4 < z < 9.4):
                bx(xa, xb, H, H + 1.0, z, min(z + 0.9, 16), 'stone_grey')
            z += 1.6
    for xa_, xb_ in ((X0 - 0.15, X0 + 1.0), (X0 + 1.0, X1 - 1.0), (X1 - 1.0, X1 + 0.15)):
        RL.split_run(xa_ + 0.003, xb_ - 0.003, H - 0.2, H, -14, 16, 'stone_trim', axis='z', max_len=1.2, rnd=rnd)
    for tz in (-5.6, 6.4):
        with uvgroup():
            bx(X0 - 1.2, X1 + 1.0, GB, 12.5, tz - 2.8, tz + 2.8, 'stone_grey')
        for xa_, xb_ in ((X0 - 1.35, X0 + 0.4), (X0 + 0.4, 190.0), (190.0, X1 - 0.4), (X1 - 0.4, X1 + 1.15)):
            RL.split_run(xa_ + 0.003, xb_ - 0.003, 12.5, 12.8, tz - 2.95, tz + 2.95, 'stone_trim', axis='z', max_len=1.2)
        cyl((190.0, 12.8, tz), (190.0, 16.8, tz), 4.4, 0.0, n=4, mat='roof_slate', smooth=False, phase=PI / 4)
        cyl((190.0, 16.7, tz), (190.0, 17.6, tz), 0.04, n=4, mat='iron', smooth=False)
        for yy in (4.0, 8.0):
            for dz in (-0.8, 0.8):
                bx(X0 - 1.25, X0 - 1.2, yy, yy + 1.0, tz + dz - 0.12, tz + dz + 0.12, 'soot')
        RL.split_run(X0 - 1.3, X0 - 1.15, GB, 0.6, tz - 2.85, tz + 2.85, 'stone_trim', axis='z', max_len=1.2)
        RL.quoins(X0 - 1.2, tz - 2.8, -1, -1, 0.6, 12.4, 'stone_trim', course=0.6, long_=0.7, short=0.4, depth=0.15, b=0.0)
        RL.quoins(X0 - 1.2, tz + 2.8, -1, 1, 0.6, 12.4, 'stone_trim', course=0.6, long_=0.7, short=0.4, depth=0.15, b=0.0)
    # 門上的旗座（球心放在桿端：舊版浮 1.2 cm）
    for z in (zc - 1.5, zc + 1.5):
        beam((X0 - 0.1, 6.9, z), (X0 - 0.9, 7.6, z), 0.06, 0.06, 'iron', up=(0, 0, 1))
        RL.cbox(X0 - 0.12, X0, 6.6, 7.1, z - 0.1, z + 0.1, 'iron', b=0.003)
        sphere((X0 - 0.92, 7.62, z), 0.06, 'gilt', seg=6, rings=4)
    beam((X0 - 0.4, 7.15, zc - 2.0), (X0 - 0.4, 7.15, zc + 2.0), 0.05, 0.05, 'iron', up=(1, 0, 0))
    # 兩扇城門（M8）：兩層 6 cm 板（外層直板、內層橫板）＝12 cm；鍛鐵長鉸鏈只在外面、從鉸鏈側伸出 2/3 門寬；
    # 左扇有一扇 0.9×1.9 小門（wicket）的框線；中線 8 cm 搭接壓條；門環有底座（H6）
    for nm, s, hz in (('gate_door_L', 1, oz0), ('gate_door_R', -1, oz1)):
        with target(nm):
            ORIGIN[nm] = (190.0, 0, hz)
            dz0, dz1 = sorted((hz, zc))
            gx0, gxm, gx1 = 189.94, 190.0, 190.06
            # 外層直板（街側 x < 190）
            nb = 13       # 每片 19 cm
            for k in range(nb):
                za_, zb_ = dz0 + (dz1 - dz0) * k / nb + 0.001, dz0 + (dz1 - dz0) * (k + 1) / nb - 0.001
                zmid = (za_ + zb_) / 2
                t = abs(zmid - zc) / 2.5
                top = spring + 2.5 * math.sqrt(max(0.0, 1 - t * t)) - 0.02
                RL.cbox(gx0, gxm, 0.01, top, za_, zb_, 'gate_wood', b=0.004)
            # 內層橫板
            y = 0.01
            while y < spring + 2.3:
                yb_ = min(y + 0.2, spring + 2.48)
                half = 2.5 * math.sqrt(max(0.0, 1 - ((max(y, yb_) - spring) / 2.5) ** 2)) if yb_ > spring else 2.5
                za_, zb_ = (max(dz0, zc - half + 0.02), min(dz1, zc + half - 0.02))
                if zb_ - za_ > 0.1:
                    RL.cbox(gxm, gx1, y + 0.001, yb_ - 0.001, za_, zb_, 'gate_wood', b=0.004)
                y = yb_
            for yy in (0.6, 2.0, 3.4):
                hinge_z = hz
                RL.strap_hinge((gx0, yy, hinge_z), (0, 0, s), (-1, 0, 0), L=2.5 * 0.67, w=0.12, t=0.012)
                for k in range(6):        # 鐵釘頭
                    zz = hz + s * (0.15 + k * 0.27)
                    bx(gx0 - 0.016, gx0 - 0.006, yy - 0.015, yy + 0.015, zz - 0.015, zz + 0.015, 'iron')
            if s > 0:
                bx(gx0 - 0.02, gx0, 0.01, 4.8, zc - 0.04, zc + 0.04, 'gate_wood')          # 中線搭接壓條
                wz0, wz1 = zc - 1.6, zc - 0.7                    # 小門 0.9×1.9 的框線（凹縫）
                for (a, b_, c_, d) in ((wz0 - 0.03, wz0, 0.05, 1.95), (wz1, wz1 + 0.03, 0.05, 1.95), (wz0 - 0.03, wz1 + 0.03, 1.92, 1.95)):
                    bx(gx0 - 0.012, gx0, c_, d, a, b_, 'beam')
                RL.ring_pull((gx0, 1.0, wz1 - 0.12), (-1, 0, 0), r=0.05)
            RL.ring_pull((gx0, 1.6, zc - s * 0.35), (-1, 0, 0), r=0.09)
        ANCH[nm] = dict(pos=[190.0, 0, hz], yaw=PI / 2, hinge=True)
    for xa_, xb_ in ((X0 - 0.3, X0 + 0.8), (X0 + 0.8, X0 + 1.9), (X0 + 1.9, X1)):            # 門洞鋪石：條石（≤ 1.3 m）
        RL.split_run(xa_ + 0.003, xb_ - 0.003, GB, 0.02, oz0, oz1, 'stone_step', axis='z', max_len=1.3, b=0.012, force=True)
    bx(X1, 200, -0.3, 0.0, oz0, oz1, 'cobble')
    RL.GROUND.add(188.5, 200, -4.5, 5.4, 0.0, 'gate_road')


def tree_proto():
    """行道樹（vegetation_ground.md T1～T3）：樹幹胸徑 0.2 m（高徑比約 35）、根張、3 級分枝（截面積守恆），
    樹冠＝葉簇卡片（alpha 葉片圖，每張 0.3～0.45 m）＋暗色內殼（低畫質只留內殼）。之後用連結複製（共用網格）"""
    tr = random.Random(3)
    with target('tree_proto'):
        ORIGIN['tree_proto'] = (0, 0, 0)
        cyl((0, -0.12, 0), (0, 0.4, 0), 0.2, 0.12, n=8, mat='bark')          # 根張
        cyl((0, 0.3, 0), (0, 3.2, 0), 0.11, 0.08, n=8, mat='bark')
        tips = []
        for k in range(4):                      # 一級枝：4 根（半徑 0.045 ≈ 0.08/√4）
            a = k * PI / 2 + tr.uniform(-0.3, 0.3)
            y0 = 2.6 + k * 0.2
            p = Vector((0, y0, 0))
            q = p + Vector((math.cos(a) * 1.2, 1.3 + tr.uniform(-0.2, 0.3), math.sin(a) * 1.2))
            cyl(tuple(p), tuple(q), 0.05, 0.03, n=6, mat='bark')
            for j in range(2):                  # 二級枝
                b = a + (j - 0.5) * 1.0
                r_ = q + Vector((math.cos(b) * 0.8, 0.7 + tr.uniform(-0.1, 0.3), math.sin(b) * 0.8))
                cyl(tuple(q), tuple(r_), 0.022, 0.01, n=5, mat='bark')
                tips.append(r_)
        cyl((0, 3.1, 0), (0.1, 5.6, -0.1), 0.06, 0.02, n=6, mat='bark')      # 中央主枝
        tips.append(Vector((0.1, 5.6, -0.1)))
        for t in tips:
            RL.leaf_cards(tuple(t), 1.25, 1.0, 1.25, 58, tr, mat='foliage', size=(0.36, 0.5), shell_mat='foliage_shell')
        RL.leaf_cards((0, 4.6, 0), 1.6, 1.2, 1.6, 70, tr, mat='foliage', size=(0.36, 0.5), shell_mat='foliage_shell')     # 樹冠中心


# ───────────────────────── 組裝 ─────────────────────────
def build_all():
    street()
    build_bakery()
    house('tailor', 'N', 12, 8, D=6, floors=3, roof='side', wall='plaster_blue', roofm='roof_slate', shut='shut_blue',
          sym='scissors', keep='win', ground='timber', awn=None)
    house('books', 'N', 22, 7, D=6, floors=2, roof='front', wall='plaster_cream', roofm='roof_brown', shut='shut_green',
          sym='book', keep='win', ground='stone', pitch=52)
    build_flower()
    house('blacksmith', 'N', 54, 9, D=7, floors=2, roof='side', wall='plaster_white', roofm='roof_slate', shut='shut_brown',
          sym='anvil', keep='door', door_x=-2.6, ground='stone', chimney='stone', shopwin=False,
          ground_wins=[1.5, 3.2], door_mat='shut_brown')
    with xf(frame('N', 54)):
        y0 = ly(-0.8, 0.9)
        cyl((-0.8, y0 - 0.03, 0.9), (-0.8, y0 + 0.55, 0.9), 0.3, 0.27, n=12, mat='bark')
        cyl((-0.8, y0 + 0.55, 0.9), (-0.8, y0 + 0.56, 0.9), 0.27, n=12, mat='woodend')
        with xf(T(-0.8, y0 + 0.56, 0.9) @ RY(0.4)):
            _sym_anvil_big()
        x_b = -2.2                       # 淬火水桶：開口、矮、看得到水面；放在人行道上（F13：不跨路緣）
        RL.barrel_staved((x_b, ly(x_b, 0.45), 0.45), h=0.6, r_end=0.28, r_belly=0.31, staves=18, hoops=4, open_top=True, water='water', segs=2)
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
        # 水果攤（F11）：低木台（板拼＋腳）上 4 個開口水果箱（50×30×30 cm、板條＋角柱＋包角鐵），水果堆在箱裡冒出一點
        y0 = ly(1.35, 0.6)
        yt = y0 + 0.4
        RL.planks(-0.35, 3.05, yt - 0.04, yt, 0.25, 0.85, 'wood', along='x', board=0.2, gap=0.003, bevel=0.004, force=True)
        for x in (-0.25, 1.35, 2.95):
            for z in (0.3, 0.8):
                RL.cbox(x - 0.035, x + 0.035, y0, yt - 0.04, z - 0.035, z + 0.035, 'wood_dark', b=0.003)
            bx(x - 0.02, x + 0.02, yt - 0.12, yt - 0.04, 0.3, 0.8, 'wood_dark')
        fr = random.Random(12)
        for k, x in enumerate((0.0, 0.9, 1.8, 2.7)):
            RL.crate(x - 0.25, x + 0.25, yt, yt + 0.3, 0.4, 0.7, open_top=True)
            fm = ['fruit_red', 'fruit_green', 'fruit_orange', 'fruit_yellow'][k]
            for j in range(16):
                rr = 0.075
                ix, iz = j % 5, (j // 5) % 3
                lay = j // 15
                px = x - 0.18 + ix * 0.09 + fr.uniform(-0.01, 0.01)
                pz = 0.46 + iz * 0.09 + fr.uniform(-0.01, 0.01)
                py = yt + 0.19 + rr * 0.6 * 0.9 + lay * 0.06        # 坐在墊紙上（壓進 4 mm），第 16 顆疊在上面
                sphere((px, py, pz), rr * 0.6, fm, seg=6, rings=4)
            bx(x - 0.22, x + 0.22, yt + 0.012, yt + 0.19, 0.43, 0.67, 'paper')         # 墊紙／稻草（水果墊高到箱口）
    house('cheese', 'S', 6, 7, D=6, floors=2, roof='front', wall='plaster_white', roofm='roof_brown', shut='shut_red',
          sym='cheese', keep='win', ground='stone', pitch=48)
    with xf(frame('S', 6)):
        y0 = ly(2.0, 0.5)
        RL.planks(1.55, 2.95, y0, y0 + 0.04, 0.22, 0.78, 'wood', along='x', board=0.2, gap=0.003)      # 墊板
        for k in range(3):
            cyl((2.5 - k * 0.5, y0 + 0.04, 0.5), (2.5 - k * 0.5, y0 + 0.24, 0.5), 0.22, n=12, mat='cheese')
        cyl((2.25, y0 + 0.24, 0.5), (2.25, y0 + 0.42, 0.5), 0.2, n=12, mat='cheese')
    house('candle', 'S', 18, 7, D=6, floors=2, roof='side', wall='plaster_pink', roofm='roof_slate', shut='shut_blue',
          sym='candle', keep='door', ground='timber')
    house('toys', 'S', 30, 8, D=6, floors=3, roof='front', wall='plaster_cream', roofm='roof_red', shut='shut_red',
          sym='horse', keep='win', ground='stone', awn=('linen_red', 'linen_yellow'), pitch=50)
    house('cafe', 'S', 46, 9, D=7, floors=2, roof='side', wall='plaster_white', roofm='roof_orange', shut='shut_blue',
          sym='cup', keep='door', ground='stone', awn=('linen_blue', 'linen_white'))
    with xf(frame('S', 46)):
        # 咖啡座（F2）：腳底查地面（石板路 0），不再寫死人行道高度 0.12 → 不會浮 12 cm
        for (x, z) in ((1.0, 1.3), (3.0, 1.3)):
            y0 = ly(x, z)
            cyl((x, y0, z), (x, y0 + 0.03, z), 0.25, n=12, mat='iron')
            cyl((x, y0 + 0.03, z), (x, y0 + 0.685, z), 0.035, n=8, mat='iron')
            cyl((x, y0 + 0.685, z), (x, y0 + 0.715, z), 0.12, 0.08, n=8, mat='iron')
            RL.planks(x - 0.36, x + 0.36, y0 + 0.715, y0 + 0.75, z - 0.36, z + 0.36, 'wood', along='x', board=0.18, gap=0.002, bevel=0.004, force=True)
            bx(x - 0.36, x + 0.36, y0 + 0.695, y0 + 0.715, z - 0.02, z + 0.02, 'wood_dark')
            cyl((x - 0.1, y0 + 0.75, z), (x - 0.1, y0 + 0.83, z), 0.04, 0.05, n=8, mat='linen_white')
            RL.sem('table', top_y=round(y0 + 0.75, 3), floor_y=round(y0, 3), p0=RL.wpt((x - 0.36, y0, z - 0.36)), p1=RL.wpt((x + 0.36, y0 + 0.75, z + 0.36)))
            for s in (-1, 1):
                RL.chair(x + s * 0.62, z, ly(x + s * 0.62, z), face=(-s, 0, 0), leg='iron', seat_w=0.4, back_h=0.92)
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
    weeds()
    tree_proto()
    # 劇情 NPC 站位（站在可站的地面、不穿物件；y＝實際地面／地板高度）。town.js 的 mkNpc 改讀這些錨點（給執行期協調）
    for nm, (x, z) in dict(npc_baker=(-0.4, -3.4), npc_florist=(38.6, -3.1), npc_crafter=(80.7, -5.6), npc_fiancee=(162.0, -7.6)).items():
        ANCH[nm] = dict(pos=[x, RL.gy(x, z), z], yaw=PI if z < -4.2 else 0.0, note='NPC 站位（腳底）')


def _sym_anvil_big():
    bx(-0.2, 0.2, 0, 0.1, -0.13, 0.13, 'iron')
    bx(-0.1, 0.1, 0.1, 0.28, -0.08, 0.08, 'iron')
    bx(-0.3, 0.22, 0.28, 0.42, -0.1, 0.1, 'iron')
    cyl((0.22, 0.36, 0), (0.45, 0.37, 0), 0.07, 0.01, n=6, mat='iron')


# 行道樹位置：林蔭段每 7.5 m 一棵（T4：舊版 4 m 樹冠黏成一排），其他零星
TREES = [(109 + 7.5 * i, -6.4) for i in range(4)] + [(111 + 7.5 * i, 7.3) for i in range(4)]
TREES += [(30.5, -9.5), (70.5, 9.0), (88.0, -9.0), (-12.0, -8.0), (-12.5, 9.0), (186.0, -8.5), (164.5, 9.5),
          (146.0, -9.5), (36.5, 9.5), (106.0, -8.5), (134.5, 9.0)]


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
    o = objs['step_broken']
    Rb = three_rot_to_blender(0.2, 0.3, -0.35)
    o.matrix_world = Matrix.Translation(tb(tuple(ANCH['step_broken']['pos']))) @ Rb.to_4x4()
    proto = objs.pop('tree_proto')
    me = proto.data
    bpy.data.objects.remove(proto)
    tr = random.Random(9)
    for i, (x, z) in enumerate(TREES):
        o = bpy.data.objects.new(f'tree_{i + 1}', me)
        col.objects.link(o)
        s = tr.uniform(0.85, 1.15)
        o.scale = (s, s, s * tr.uniform(0.9, 1.1))
        o.rotation_euler = (0, 0, tr.uniform(0, 2 * PI))
        o.location = tb((x, 0, z))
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
                  'lamp_*：燈籠玻璃材質 lamp_glow；pos.y＝燈座下的實際地面（人行道 0.12）。窗戶玻璃材質 win。'
                  'stairs：3 級、級高 0.12、踏面 0.39（2026-12-14 起）。')
    with open(path, 'w', encoding='utf8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    return out


def write_semantic(path):
    """語意紀錄（門、窗板、台階、招牌、遮雨棚、座椅、桌、層板、花箱、草…）＋地面高度表 → scene_realism.py audit 量比例用"""
    d = dict(items=RL.SEM, ground=[list(r) for r in RL.GROUND.rects], trees=[list(t) for t in TREES])
    with open(path, 'w', encoding='utf8') as f:
        json.dump(d, f, ensure_ascii=False, indent=0)


if __name__ == '__main__':
    reset()
    build_all()
    create_objects(os.path.join(HERE, 'tex'))
    nt = sum(len(f[0]) - 2 for a in ACC.values() for f in a.f)
    print('原始三角形（不含樹實例展開）', nt)
    p1 = os.path.join(ROOT, 'street.glb')
    export(p1)
    for im in bpy.data.images:
        if im.filepath:
            fn = os.path.basename(im.filepath)
            im.filepath = os.path.join(HERE, 'tex512', fn)
            im.reload()
    p2 = os.path.join(ROOT, 'street_m.glb')
    export(p2)
    a = write_anchors(os.path.join(ROOT, 'anchors.json'))
    write_semantic(os.path.join(ROOT, 'street.semantic.json'))
    print('anchors', len(a), 'keepers', len(KEEP), 'semantic', len(RL.SEM))
    for p in (p1, p2):
        print(os.path.basename(p), round(os.path.getsize(p) / 1048576, 2), 'MB')
