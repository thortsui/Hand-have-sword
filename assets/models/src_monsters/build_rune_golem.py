# 魔紋石巨人 Boss（rune_golem）v2 建模腳本：在使用者的 Blender 4.3 裡 exec 這個檔（可重跑）
# 外觀照概念圖 G（金色藤蔓魔紋、尖角岩塊群、黑灰花崗岩＋黑曜反光），比例取 F（巨大、駝背壓迫感）。v1 留在 build_rune_golem.v1.py。
# 階段：大形＋材質 → 預覽圖給使用者確認（目前）。同意後：高模／低模分開、烘焙、匯出 GLB。
# 座標：Blender Z 上、正面朝 -Y（匯出 glTF 後面向 +Z）；角色左邊 _L = +X。單位公尺，原點在兩腳之間地面。
# 對稱：左半邊（+X）與中線岩塊只定義一次；右半邊＝同一個點雲 x→-x 再做凸包；中線岩塊＝半邊點雲＋鏡像。
#   目前不對稱處：表面位移雜訊與魔紋圖案用物件座標算，左右不完全鏡像（烘焙階段改成先做好左半高模再鏡像）。
import bpy, bmesh, math, os, random
from mathutils import Vector, Matrix, Euler

SRC = r"D:\Documents\ThorWorkSpace\MR Sword game\assets\models\src_monsters"
exec(open(os.path.join(SRC, 'bmon.py'), encoding='utf8').read())

GOLD = (1.0, 0.62, 0.22)      # 魔紋金色（遊戲裡用 emissive 調色）
HEART = (0.0, -3.25, 7.75)    # 流動起點（胸口心核石座，前傾＋放大後的世界座標），能量從這裡沿紋路往四肢跑
FLOW_WAVE = 3.0               # 流動波長（公尺）
FLOW_FPS = 30.0               # 預覽：每 40 影格跑一個波長
sc = scene_for('rune_golem')

# ================= 材質 =================
def stone_mat(name, vein_cov=0.25, vein_emit=1.1, l2w=0.6):
    """黑灰花崗岩（細碎晶點、局部黑曜光滑）＋金色藤蔓細絲（扭曲座標的 Voronoi 邊線，兩層粗細）"""
    def b(nt, bsdf):
        L = nt.links; N = nt.nodes
        def node(t, **kw):
            n = N.new(t)
            for k, v in kw.items(): setattr(n, k, v)
            return n
        def mrange(src, a, b_, c, d):
            m = node('ShaderNodeMapRange'); m.inputs['From Min'].default_value = a; m.inputs['From Max'].default_value = b_
            m.inputs['To Min'].default_value = c; m.inputs['To Max'].default_value = d; L.new(src, m.inputs['Value']); return m.outputs[0]
        def math_(op, a, b_):
            m = node('ShaderNodeMath', operation=op)
            for i, x in enumerate((a, b_)):
                if isinstance(x, (int, float)): m.inputs[i].default_value = x
                else: L.new(x, m.inputs[i])
            return m.outputs[0]
        def noise(vec, scale, detail=2):
            n = node('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = scale; n.inputs['Detail'].default_value = detail; L.new(vec, n.inputs['Vector']); return n
        tc = node('ShaderNodeTexCoord'); obj = tc.outputs['Object']
        # 扭曲座標 → 藤蔓般彎曲的線
        wn = noise(obj, 0.45, 3)
        sub = node('ShaderNodeVectorMath', operation='SUBTRACT'); L.new(wn.outputs['Color'], sub.inputs[0]); sub.inputs[1].default_value = (0.5, 0.5, 0.5)
        scl = node('ShaderNodeVectorMath', operation='SCALE'); L.new(sub.outputs[0], scl.inputs[0]); scl.inputs['Scale'].default_value = 1.6
        add = node('ShaderNodeVectorMath', operation='ADD'); L.new(obj, add.inputs[0]); L.new(scl.outputs[0], add.inputs[1]); wv = add.outputs[0]
        def vlines(scale, width):
            v = node('ShaderNodeTexVoronoi', feature='DISTANCE_TO_EDGE'); v.inputs['Scale'].default_value = scale; L.new(wv, v.inputs['Vector'])
            return mrange(v.outputs['Distance'], 0.0, width, 1.0, 0.0)
        l1 = vlines(0.85, 0.016); l2 = vlines(2.3, 0.02)
        m1 = mrange(noise(obj, 0.28, 1).outputs['Fac'], 0.5 - vein_cov * 0.25, 0.5 - vein_cov * 0.25 + 0.03, 0.0, 1.0)
        m2 = mrange(noise(obj, 0.5, 1).outputs['Fac'], 0.6 - vein_cov * 0.1, 0.63 - vein_cov * 0.1, 0.0, 1.0)
        veins = math_('MAXIMUM', math_('MULTIPLY', l1, m1), math_('MULTIPLY', math_('MULTIPLY', l2, m2), l2w))
        # 流動相位：離胸口「心核」的距離 / 波長 ＋ 雜訊（烘焙時存成 cos/sin 兩個通道，遊戲 shader 用 time 推動）
        geo = node('ShaderNodeNewGeometry')
        dv = node('ShaderNodeVectorMath', operation='DISTANCE'); L.new(geo.outputs['Position'], dv.inputs[0]); dv.inputs[1].default_value = HEART
        phase = math_('ADD', math_('DIVIDE', dv.outputs['Value'], FLOW_WAVE), math_('MULTIPLY', noise(obj, 0.6, 1).outputs['Fac'], 0.35))
        tnode = node('ShaderNodeValue'); tnode.label = 'flow_time'
        fcu = tnode.outputs[0].driver_add('default_value'); fcu.driver.expression = 'frame / %g' % FLOW_FPS
        p = math_('FRACT', math_('SUBTRACT', phase, tnode.outputs[0]), 0.0)
        band = math_('MULTIPLY', mrange(p, 0.0, 0.12, 0.0, 1.0), mrange(p, 0.12, 0.38, 1.0, 0.0))   # 往外跑的一段亮帶
        flow = math_('ADD', 0.2, math_('MULTIPLY', band, 3.0))
        # 石色：黑灰＋細碎晶點
        bn = noise(obj, 0.7, 8)
        r1 = node('ShaderNodeValToRGB'); e = r1.color_ramp.elements
        e[0].position = 0.3; e[0].color = (0.025, 0.025, 0.028, 1); e[1].position = 0.75; e[1].color = (0.16, 0.155, 0.15, 1)
        L.new(bn.outputs['Fac'], r1.inputs[0])
        sp = node('ShaderNodeTexVoronoi'); sp.inputs['Scale'].default_value = 55; L.new(obj, sp.inputs['Vector'])
        spark = mrange(sp.outputs['Distance'], 0.0, 0.09, 0.35, 0.0)
        base = node('ShaderNodeMixRGB', blend_type='ADD'); L.new(spark, base.inputs[0]); L.new(r1.outputs[0], base.inputs[1]); base.inputs[2].default_value = (0.5, 0.52, 0.55, 1)
        col = node('ShaderNodeMixRGB'); L.new(veins, col.inputs[0]); L.new(base.outputs[0], col.inputs[1]); col.inputs[2].default_value = (0.55, 0.36, 0.12, 1)
        L.new(col.outputs[0], bsdf.inputs['Base Color'])
        # 粗糙度：局部黑曜岩光滑反光
        rough = mrange(noise(obj, 0.35, 2).outputs['Fac'], 0.45, 0.6, 0.22, 0.82)
        L.new(math_('MINIMUM', rough, math_('SUBTRACT', 1.0, math_('MULTIPLY', veins, 0.6))), bsdf.inputs['Roughness'])
        L.new(veins, bsdf.inputs['Metallic'])
        bsdf.inputs['Emission Color'].default_value = (*GOLD, 1)
        L.new(math_('MULTIPLY', math_('MULTIPLY', veins, vein_emit), flow), bsdf.inputs['Emission Strength'])   # 發光只來自紋路
        bp = node('ShaderNodeBump', invert=True); bp.inputs['Strength'].default_value = 0.7; bp.inputs['Distance'].default_value = 0.03
        L.new(veins, bp.inputs['Height']); L.new(bp.outputs['Normal'], bsdf.inputs['Normal'])
    return node_mat(name, b)

m_stone = stone_mat('rg_stone')
m_core = stone_mat('rg_core', vein_cov=1.4, vein_emit=1.3, l2w=1.0)   # 藏在岩塊後面：紋路很密，從石縫透出金光（一樣只有紋路發光）
m_glow = ramp_mat('rg_glow', [(0.0, (0.9, 0.55, 0.2)), (1.0, (1.0, 0.75, 0.4))], scale=2, rough=0.3, emit=(GOLD, 1.6))  # 眼縫、面罩金紋

# ================= 岩塊 =================
tx_fine = tex('rg_fine', 'CLOUDS', 0.3); tx_chip = tex('rg_chip', 'VORONOI', 0.22)

def hull_obj(name, pts, mat):
    bm = bmesh.new()
    for p in pts: bm.verts.new(p)
    bmesh.ops.convex_hull(bm, input=bm.verts)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); link(o)
    for p in me.polygons: p.use_smooth = False   # 平面著色：小切面要看得出來
    set_mat(o, mat); return o

def detail(o, size, k=1.0, bw=0.02, levels=0):
    """v6：只留「一段式」倒角（平的斜切面、硬邊），不細分、不位移——全身 flat shading、多面體稜角靠凸包＋削角做"""
    b = o.modifiers.new('bev', 'BEVEL'); b.width = bw * size; b.segments = 1; b.limit_method = 'ANGLE'; b.harden_normals = False
    for p in o.data.polygons: p.use_smooth = False

def rock_pts(radii, rs, npts=14, sym=False):
    """尖角岩塊：橢球上的隨機點（半徑 0.55～1.0），偶爾一個尖角往外推"""
    pts = []
    n = npts // 2 if sym else npts
    for i in range(n):
        while True:
            v = Vector((rs.uniform(-1, 1), rs.uniform(-1, 1), rs.uniform(-1, 1)))
            if 0.2 < v.length <= 1: break
        v = v.normalized() * (0.55 + 0.45 * rs.random()) * (1.25 if rs.random() < 0.12 else 1.0)
        if sym: v.x = abs(v.x)
        pts.append(Vector((v.x * radii[0], v.y * radii[1], v.z * radii[2])))
    if sym: pts += [Vector((-p.x, p.y, p.z)) for p in pts]
    return pts

def slab_pts(half, rs, chamfer=0.35, jit=0.04):
    """一面平的厚石板（法陣錨點、腳底用）：局部 +Z 那一面完全平"""
    a, b, c = half; pts = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                for ax in range(3):
                    p = [sx * a, sy * b, sz * c]; p[ax] -= (sx, sy, sz)[ax] * chamfer * (0.5 + rs.random()) * min(half)
                    for i in range(3):
                        if i == 2 and sz > 0: continue
                        p[i] += rs.uniform(-jit, jit) * half[i]
                    if sz < 0: p[2] -= c * 0.4 * rs.random()      # 背面凹凸不平，像從岩體剝下來的
                    pts.append(Vector(p))
    return pts

def rot_to(normal):
    return Vector((0, 0, 1)).rotation_difference(Vector(normal).normalized()).to_matrix()

# ---- 關節 pivot（世界座標，左邊；右邊 x 取負）----
J = {
    'pelvis': (0, 0.15, 4.2), 'torso': (0, 0.2, 5.1), 'head': (0, -0.75, 9.7),
    'upperarm_L': (3.3, 0.2, 9.0), 'forearm_L': (3.95, 0.0, 6.1), 'hand_L': (4.2, -0.35, 3.9),
    'thigh_L': (1.55, 0.15, 3.9), 'shin_L': (1.75, 0.0, 2.1),
}
J0 = dict(J)   # v5：放大、前傾、外移之前的關節位置（跟岩塊中心 c 同一座標系，岩種指派用）
ARM_DX = 0.55   # 手臂整組往外移（跟軀幹之間留出空隙，輪廓才不會變成一塊方磚）；下面手臂座標都是移動前的值
ARMS = ('upperarm', 'forearm', 'hand')
for k in ('upperarm_L', 'forearm_L', 'hand_L'): J[k] = (J[k][0] + ARM_DX, J[k][1], J[k][2])
# 駝背前傾：上半身（軀幹、頭、手臂）整組繞腰往前傾 LEAN 度——直接寫進幾何與 pivot（不是姿勢旋轉，靜止姿勢的關節角度仍是 0）
# 下面上半身的座標都是「前傾前」的值，合併時才套 LEANM
LEAN = 14.0
UPPER = ('torso', 'head', 'upperarm', 'forearm', 'hand')
LEANM = Matrix.Translation(J['torso']) @ Matrix.Rotation(math.radians(LEAN), 4, 'X') @ Matrix.Translation(-Vector(J['torso']))
def is_upper(pn): return (pn[:-2] if pn[-2:] in ('_L', '_R') else pn) in UPPER
for k in ('head', 'upperarm_L', 'forearm_L', 'hand_L'): J[k] = tuple(LEANM @ Vector(J[k]))
GS = 1.045   # 前傾後身高掉到 11.47 m → 整隻等比放大回 12 m（幾何、pivot、錨點、特效都套）
FIN = Matrix.Scale(GS, 4)
for k in list(J): J[k] = tuple(FIN @ Vector(J[k]))
for k in list(J):
    if k.endswith('_L'): J[k[:-2] + '_R'] = (-J[k][0], J[k][1], J[k][2])
PARENT = {'pelvis': None, 'torso': 'pelvis', 'head': 'torso', 'upperarm': 'torso', 'forearm': 'upperarm', 'hand': 'forearm', 'thigh': 'pelvis', 'shin': 'thigh'}
LIMB = ('upperarm', 'forearm', 'hand', 'thigh', 'shin')

# ---- 三處法陣平面（左邊；中心＝平面上的點、法線、石板半尺寸）----
N_SH = Vector((0.8, -0.42, 0.42)).normalized()
PLATES = {
    'shoulder': ('upperarm', Vector((4.8, -0.45, 10.3)), N_SH, (1.2, 1.15, 0.55)),
    'elbow': ('forearm', Vector((5.45, 0.05, 5.55)), Vector((1, 0, 0)), (0.95, 0.95, 0.5)),
    'hand': ('hand', None, None, (0.85, 0.82, 0.42)),   # 手背：位置由下面的手部座標系算
}
# 手部座標系（左手、外移前）：手背朝「外偏前」→ 正面看得到手背法陣和一排粗石手指；掌心朝內偏後（舉手丟球時會轉成朝前）
HW = Vector((4.2, -0.35, 3.9))                       # 手腕
HN = Vector((0.55, -0.83, 0)).normalized()          # 手背法線
HS = Vector((0.83, 0.55, 0)).normalized()           # 指節排列方向
HD = Vector((0, 0, -1))                             # 手指往下
PLATES['hand'] = ('hand', HW + HD * 0.85 + HN * 0.62, HN, (0.8, 0.8, 0.42))

# ---- 岩塊配置（座標寫左半 +X；右半另外隨機生成，不鏡像形狀）：('seg', part, A, B, 半徑, 數量, seed) ／('rock', part, 中心, 半徑xyz, seed, center) ----
# v4：使用者要求「不對稱」（這隻 Boss 是「能對稱就只做一半再鏡像」規定的例外）：
#   左右兩邊的岩塊「形狀種類」不同（STYLE），位置、大小也各自隨機；只有法陣平面石板、核心、頭部楔形面罩維持左右對稱（遊戲錨點要對稱）。
STYLE = {   # (部位, 邊)：抽岩型的籤筒（同一種放越多張越常出現）；邊 +1＝左（+X），-1＝右
    ('pelvis', 1): ['block', 'block', 'shard'], ('pelvis', -1): ['shard', 'wedge', 'shard'],
    ('torso', 1): ['slab', 'slab', 'block', 'round'], ('torso', -1): ['wedge', 'crystal', 'shard', 'bar'],
    ('head', 1): ['block'], ('head', -1): ['shard'],
    ('upperarm', 1): ['slab', 'slab', 'block'], ('upperarm', -1): ['crystal', 'crystal', 'shard'],     # 左肩板狀層岩／右肩尖晶柱岩
    ('forearm', 1): ['block', 'block', 'round'], ('forearm', -1): ['shard', 'shard', 'crystal'],      # 左前臂大方岩／右前臂多塊尖岩綁一起
    ('hand', 1): ['block', 'round'], ('hand', -1): ['wedge', 'shard'],
    ('thigh', 1): ['round', 'round', 'block'], ('thigh', -1): ['bar', 'bar', 'wedge'],                 # 左大腿圓滾岩／右大腿長條岩柱
    ('shin', 1): ['bar', 'bar', 'block'], ('shin', -1): ['round', 'round', 'shard'],
}
COUNT = {('forearm', -1): (1.7, 0.7), ('upperarm', -1): (1.3, 0.85), ('torso', -1): (1.2, 0.9)}   # (數量倍率, 大小倍率)
LAYOUT = [
    # 骨盆
    ('rock', 'pelvis', (0, 0.15, 4.2), (1.6, 1.2, 0.75), 1, True),
    ('rock', 'pelvis', (0, -1.0, 3.75), (0.7, 0.45, 0.65), 2, True),
    ('seg', 'pelvis', (0.9, 0.1, 4.1), (1.7, 0.1, 3.9), 1.0, 6, 3),
    # 軀幹（駝背：背上隆起、胸口往前）
    ('seg', 'torso', (0.45, 0.2, 5.3), (0.8, 0.1, 6.1), 1.0, 6, 10),
    ('seg', 'torso', (0.9, -1.0, 6.6), (1.5, -1.5, 8.6), 1.2, 7, 11),
    ('rock', 'torso', (0, -0.95, 6.1), (1.1, 0.85, 0.95), 12, True),
    ('rock', 'torso', (0, -1.75, 7.9), (0.85, 0.7, 1.05), 13, True),
    ('seg', 'torso', (0.8, 1.6, 6.0), (1.3, 2.1, 8.8), 1.15, 7, 14),
    ('seg', 'torso', (1.3, 0.45, 9.4), (2.3, 0.35, 10.1), 1.05, 7, 17),
    # 肩頂（v4：拆成幾塊中型岩，一半跟 torso 走、一半跟 upperarm 走 → 舉手時不會整顆大石翹起來）
    ('rock', 'torso', (2.45, 0.45, 10.15), (0.8, 0.7, 0.55), 18, False),
    ('rock', 'torso', (2.0, 1.25, 9.9), (0.75, 0.7, 0.6), 19, False),
    # 頭：楔形尖石（另外做）＋下巴、兩頰
    ('rock', 'head', (0, -1.35, 9.95), (0.6, 0.45, 0.38), 20, True),
    ('seg', 'head', (0.65, -1.15, 10.0), (0.7, -0.6, 10.6), 0.38, 2, 21),
    # 上臂：圓厚的肩＋粗上臂
    ('seg', 'upperarm', (3.2, 0.25, 9.85), (3.9, 0.1, 9.5), 1.15, 11, 30),
    ('rock', 'upperarm', (3.35, 0.55, 10.35), (0.85, 0.8, 0.6), 31, False),
    ('rock', 'upperarm', (3.95, 0.9, 9.85), (0.8, 0.7, 0.7), 32, False),
    ('rock', 'upperarm', (3.05, 1.3, 9.55), (0.8, 0.75, 0.8), 33, False),
    ('seg', 'upperarm', (3.75, 0.15, 8.6), (3.95, 0.05, 6.6), 1.2, 8, 34),
    # 前臂：特別巨大
    ('seg', 'forearm', (4.05, -0.05, 5.9), (4.3, -0.3, 4.3), 1.3, 8, 40),
]
# 特大主岩：(part, 中心, 半徑xyz, seed, center)
BIG = [
    ('torso', (1.25, -1.8, 7.9), (1.3, 0.8, 1.4), 101, False),     # 胸甲主岩
    ('torso', (0.95, -1.55, 6.2), (1.05, 0.7, 0.85), 102, False),  # 腹
    ('torso', (1.45, 2.2, 8.2), (1.35, 0.95, 1.6), 103, False),    # 背
    ('torso', (0, 2.7, 9.45), (2.0, 1.7, 1.5), 104, True),         # 駝背最高的那塊
    ('torso', (0, 2.6, 7.3), (1.05, 0.95, 1.45), 105, True),       # 脊
    ('forearm', (4.25, -0.75, 5.1), (1.15, 0.95, 1.4), 108, False),    # 前臂前
    ('forearm', (4.2, 0.65, 4.8), (1.05, 0.95, 1.3), 109, False),      # 前臂後
    ('thigh', (1.6, -0.65, 3.05), (0.95, 0.7, 0.9), 110, False),
]
# v4 胸口到脖子補件：(part, 中心, 半徑, seed, {邊: 岩型}, 旋轉度數 or None)；中心 x=0 的只做一塊
NECK = [
    ('torso', (1.35, -1.05, 9.5), (1.05, 0.34, 0.3), 201, {1: 'slab', -1: 'wedge'}, (0, -12, -8)),     # 鎖骨岩
    ('torso', (0, -1.5, 9.1), (0.95, 0.55, 0.42), 202, {1: 'slab'}, (0, 0, 0)),                        # 頸根層岩
    ('torso', (0.32, -1.35, 9.55), (0.6, 0.5, 0.35), 203, {1: 'block'}, None),
    ('torso', (-0.38, -1.2, 9.5), (0.55, 0.5, 0.42), 204, {1: 'crystal'}, None),
]
for i, a in enumerate((-55, 0, 55)):   # 護頸岩：脖子前方一圈三片（不對稱：左、中是方板，右是楔形）
    ar = math.radians(a)
    NECK.append(('torso', (1.15 * math.sin(ar), -1.4 - 1.0 * math.cos(ar), 9.3), (0.55, 0.2, 0.5), 210 + i,
                 {1: 'wedge' if a > 0 else 'block'}, (-15, 0, -a)))
HEART_C = Vector((0, -2.7, 8.2))   # 心核石座（胸口中央、流動起點）
SEAT = [((0.72, -2.45, 8.2), 0.45, 'wedge'), ((-0.72, -2.45, 8.25), 0.42, 'crystal'), ((0, -2.4, 8.95), 0.42, 'slab'), ((0.05, -2.4, 7.45), 0.45, 'block')]
# 手掌岩塊（手部座標系：腕往下 d、沿指節 s、往手背 n）
PALM = [((0.15, 0, -0.1), 0.95), ((0.75, -0.6, -0.25), 0.85), ((0.75, 0.6, -0.25), 0.85), ((1.3, 0, -0.4), 0.9)]
def hand_pt(d, sx, n): return HW + HD * d + HS * sx + HN * n
FINGERS = []   # 三根粗石手指＋拇指（左手方塊指節、右手尖楔爪）
for k in (-1.0, 0.0, 1.0):
    FINGERS.append([hand_pt(1.75, k, 0.25), hand_pt(2.6, k * 1.05, 0.05), hand_pt(3.15, k * 1.05, -0.7)])
FINGERS.append([hand_pt(0.8, -1.25, -0.3), hand_pt(1.5, -1.55, -0.75), hand_pt(1.9, -1.35, -1.35)])   # 拇指
LEGS = [
    ('seg', 'thigh', (1.6, 0.15, 3.7), (1.75, 0.05, 2.5), 1.1, 8, 60),
    ('seg', 'shin', (1.8, 0.0, 2.0), (1.85, -0.05, 0.95), 1.05, 7, 61),
]
FOOT = ('shin', Vector((1.9, -0.4, 0.0)), Vector((0, 0, -1)), (1.15, 1.5, 0.45))   # 腳底平：大岩基
TOES = [((1.35, -1.7, 0.4), 0.45), ((1.95, -1.8, 0.42), 0.5), ((2.5, -1.6, 0.4), 0.42), ((1.9, 0.95, 0.45), 0.5)]

# 核心（藏在岩塊裡、從縫透金光）：('ell', part, 中心, 半徑) ／('cap', part, A, B, 半徑)
CORES = [
    ('ell', 'pelvis', (0, 0.15, 4.1), (1.3, 0.9, 0.7)),
    ('ell', 'torso', (0, 0.3, 7.5), (1.6, 1.5, 2.1)),
    ('ell', 'torso', (0, 0.2, 5.15), (1.25, 1.0, 0.55)),
    ('ell', 'torso', (0, -1.0, 9.2), (0.9, 0.7, 0.5)),
    ('ell', 'head', (0, -0.8, 9.75), (0.55, 0.55, 0.4)),
    ('cap', 'upperarm', (3.55, 0.15, 9.7), (3.9, 0.05, 6.6), 0.95),
    ('cap', 'forearm', (4.05, -0.05, 6.2), (4.3, -0.35, 3.9), 1.0),
    ('cap', 'hand', tuple(hand_pt(0.1, 0, -0.1)), tuple(hand_pt(1.4, 0, -0.2)), 0.75),
    ('cap', 'thigh', (1.6, 0.15, 3.9), (1.75, 0.05, 2.3), 0.85),
    ('cap', 'shin', (1.75, 0.0, 2.1), (1.85, -0.1, 0.6), 0.8),
]

# ---- 岩型（v4）：回傳一組或多組點雲（局部座標）----
def box_pts(half, rs, chamfer=0.3, jit=0.06, taper=0.0):
    """倒角方塊；taper>0 時 +Z 那頭收窄成楔形"""
    a, b, c = half; pts = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                for ax in range(3):
                    p = [sx * a, sy * b, sz * c]; p[ax] -= (sx, sy, sz)[ax] * chamfer * (0.5 + rs.random()) * min(half)
                    for i in range(3): p[i] += rs.uniform(-jit, jit) * half[i]
                    if sz > 0: p[0] *= (1 - taper); p[1] *= (1 - taper * 0.3)
                    pts.append(Vector(p))
    return pts

def shape_sets(kind, radii, rs):
    a, b, c = radii
    if kind == 'shard': return [rock_pts(radii, rs, rs.choice((11, 13, 15)))]
    if kind == 'round':   # 圓滾岩：點多、半徑變化小（仍然是多切面）
        out = []
        for i in range(26):
            while True:
                v = Vector((rs.uniform(-1, 1), rs.uniform(-1, 1), rs.uniform(-1, 1)))
                if 0.2 < v.length <= 1: break
            v = v.normalized() * rs.uniform(0.9, 1.0); out.append(Vector((v.x * a, v.y * b, v.z * c)))
        return [out]
    if kind == 'block': return [box_pts((a * 0.82, b * 0.82, c * 0.82), rs, 0.3, 0.07)]
    if kind == 'wedge': return [box_pts((a * 0.9, b * 0.8, c * 0.95), rs, 0.2, 0.05, taper=rs.uniform(0.6, 0.85))]
    if kind == 'bar':     # 長條岩柱：一到兩根直立長方岩
        w = min(a, b) * 0.5; out = []
        for i in range(rs.choice((1, 2))):
            off = Vector((rs.uniform(-0.4, 0.4) * a, rs.uniform(-0.3, 0.3) * b, rs.uniform(-0.2, 0.2) * c))
            out.append([p + off for p in box_pts((w * rs.uniform(0.8, 1.1), w * rs.uniform(0.8, 1.1), c * rs.uniform(1.1, 1.35)), rs, 0.35, 0.08)])
        return out
    if kind == 'slab':    # 板狀層岩：2～3 片薄板疊起來、每片錯開一點
        n = rs.choice((2, 3)); t = c / n; out = []
        for i in range(n):
            u = rs.uniform(0.75, 1.05); off = Vector((rs.uniform(-0.15, 0.15) * a, rs.uniform(-0.15, 0.15) * b, (i - (n - 1) / 2) * t * 1.9))
            M = Euler((rs.uniform(-0.12, 0.12), rs.uniform(-0.12, 0.12), rs.uniform(-0.3, 0.3))).to_matrix()
            out.append([M @ p + off for p in box_pts((a * u, b * u, t * 0.55), rs, 0.25, 0.05)])
        return out
    if kind == 'crystal': # 尖晶柱岩：2～4 根六角柱從底部放射出來、尖頭
        out = []; base = Vector((0, 0, -c * 0.5))
        for i in range(rs.choice((2, 3, 4))):
            d = Vector((rs.uniform(-0.6, 0.6), rs.uniform(-0.6, 0.6), 1)).normalized(); L = c * rs.uniform(1.3, 2.0); rr = min(a, b) * rs.uniform(0.28, 0.42)
            M = Vector((0, 0, 1)).rotation_difference(d).to_matrix(); ps = []
            for j in range(6):
                ang = j * math.pi / 3 + rs.uniform(-0.15, 0.15)
                ps += [Vector((math.cos(ang) * rr, math.sin(ang) * rr, 0)), Vector((math.cos(ang) * rr * 0.9, math.sin(ang) * rr * 0.9, L * 0.68))]
            ps.append(Vector((rs.uniform(-0.1, 0.1) * rr, rs.uniform(-0.1, 0.1) * rr, L)))
            out.append([M @ p + base for p in ps])
        return out
    raise ValueError(kind)

def bake_xf(o):
    """把物件的位移旋轉寫進頂點（合併時只讀網格座標）"""
    o.data.transform(o.matrix_basis); o.matrix_basis = Matrix.Identity(4)

def pname(part, s):
    return part + ('_L' if s > 0 else '_R') if part in LIMB else part

def mirror_pts(W, s):
    return W if s > 0 else [Vector((-w.x, w.y, w.z)) for w in W]

def push_off_plates(part, c, R):
    """岩塊不能蓋住法陣平面：中心離平面太近、又在平面範圍內的岩塊往內推"""
    for key, (pp, P, n, half) in PLATES.items():
        if pp != part: continue
        d = (c - P).dot(n); lat = ((c - P) - n * d).length
        if lat < max(half[:2]) + R * 0.6 and d + R > -0.08:
            c = c - n * (d + R + 0.08)
    return c

PREV = r"D:\Documents\ThorWorkSpace\MR Sword game\docs\experiments\boss_golem"
exec(open(os.path.join(SRC, 'build_rune_golem_rocks.py'), encoding='utf8').read())   # v5：八種岩石材質、岩種指派、拆四塊
if all(os.path.exists(os.path.join(ATLAS_DIR, 'rock_atlas_%s.png' % k)) for k in ('col', 'nor', 'rgh')): ATLAS_MAT = atlas_mat()
else: USE_ATLAS = False   # 圖集還沒烘：先跑 bake_atlas()
SPLIT = True   # 每塊岩石拆四塊（使用者要求，沒有大小門檻）
ROCK_LOG = {}

def build():
    pieces = {}
    specs = []
    def add(pn, o): pieces.setdefault(pn, []).append(o)
    rid = [0]
    def place(part, s, c, radii, rs, kind=None, k=1.0, rot=None, mat=None, rot_mirror=False, grounded=False):
        """在世界座標 c 放一塊（或一組）岩：岩型從 STYLE[(部位, 邊)] 抽"""
        """v5：先記下規格（spec），等全部岩塊的岩種指派完（含比例檢查、重抽）再生成幾何"""
        kind = kind or rs.choice(STYLE[(part, s)])
        R = None
        if rot is not None:
            R = Euler([math.radians(x) for x in rot]).to_matrix()
            if rot_mirror and s < 0: R = Matrix(((-1, 0, 0), (0, 1, 0), (0, 0, 1))) @ R @ Matrix(((-1, 0, 0), (0, 1, 0), (0, 0, 1)))   # 指定角度時右邊取鏡像角度（形狀仍不同）
        specs.append(dict(part=part, s=s, c=Vector(c), radii=tuple(radii), kind=kind, seed=rs.randrange(1 << 30), k=k, R=R, grounded=grounded))
    def side_of(part, c): return 1 if c[0] >= 0 else -1
    def rock(part, c, radii, seed, center=False, k=1.0, kinds=None, rot=None, push=True, grounded=False):
        """左邊座標 c；center＝中線只做一塊；否則左右各做一塊（右邊另外抽形狀、位置大小也各自抖動，不鏡像）"""
        c = Vector(c)
        if center:
            rs = random.Random(seed * 7); s = rs.choice((1, -1)) if abs(c.x) < 1e-6 else side_of(part, c)
            place(part, s, c, radii, rs, kind=(kinds or {}).get(1), k=k, rot=rot); return
        for s in (1, -1):
            rs = random.Random(seed * 7 + (0 if s > 0 else 3))
            r2 = radii if s > 0 else tuple(x * rs.uniform(0.85, 1.15) for x in radii)
            cL = c if s > 0 else c + Vector([rs.uniform(-0.15, 0.15) * max(radii) for _ in range(3)])
            if push and part in LIMB + ('torso',): cL = push_off_plates(part, cL, max(r2))
            place(part, s, mirror_pts([cL], s)[0], r2, rs, kind=(kinds or {}).get(s), k=k, rot=rot, rot_mirror=True, grounded=grounded)
    def seg(part, A, B, r, n, seed):
        A = Vector(A); B = Vector(B); ax = (B - A).normalized(); u = ax.orthogonal().normalized(); w = ax.cross(u)
        for s in (1, -1):
            mult, szk = COUNT.get((part, s), (1.0, 1.0)); rs = random.Random(seed * 13 + (0 if s > 0 else 5)); nn = max(1, round(n * mult))
            for i in range(nn):
                t = (i + rs.uniform(0.2, 0.8)) / nn; ang = i * 2.39996 + rs.uniform(-0.4, 0.4)
                cL = A.lerp(B, t) + (u * math.cos(ang) + w * math.sin(ang)) * r * rs.uniform(0.25, 0.45)
                g = min(1.35, max(0.22, rs.lognormvariate(-0.3, 0.45)))   # v6：大小用對數常態（少數特大、多數中小）
                rad = [r * g * rs.uniform(0.75, 1.15) * szk for _ in range(3)]
                cL = push_off_plates(part, cL, max(rad))
                place(part, s, mirror_pts([cL], s)[0], rad, rs)
            for i in range(nn):   # v6：表面碎石（很小的那一端）
                t = rs.uniform(0, 1); ang = rs.uniform(0, 6.283)
                cL = A.lerp(B, t) + (u * math.cos(ang) + w * math.sin(ang)) * r * rs.uniform(0.6, 0.85)
                rr = r * rs.uniform(0.07, 0.2); rad = [rr * rs.uniform(0.7, 1.3) for _ in range(3)]
                cL = push_off_plates(part, cL, max(rad))
                place(part, s, mirror_pts([cL], s)[0], rad, rs, kind=rs.choice(('shard', 'shard', 'wedge', 'block')))
    for item in LAYOUT + LEGS:
        if item[0] == 'seg': seg(*item[1:])
        else: rock(item[1], item[2], item[3], item[4], center=item[5])
    for part, c, rad, seed, center in BIG:   # 主岩：位移小一點
        rock(part, c, rad, seed, center=center, k=0.55)
    for part, c, rad, seed, kinds, rot in NECK:
        rock(part, c, rad, seed, center=len(kinds) == 1, kinds=kinds, rot=rot, k=0.6, push=False)
    # 心核石座：發光晶石＋四塊不同形狀的座石
    rs = random.Random(300); hp = []
    for v in ((0, 0, 1), (0, 0, -1), (1, 0, 0.1), (-1, 0, 0.1), (0, -1, 0.15), (0, 1, 0), (0.6, -0.6, 0.5), (-0.6, -0.6, -0.4)):
        hp.append(HEART_C + Vector((v[0] * 0.38, v[1] * 0.3, v[2] * 0.62)))
    rid[0] += 1; o = hull_obj('heart', hp, m_glow); add('torso', o)
    for i, (c, r, kind) in enumerate(SEAT):
        place('torso', side_of('torso', c), Vector(c), (r, r * 0.8, r), random.Random(310 + i), kind=kind, k=0.6)
    for (dd, sx, nn), r in PALM:
        for s in (1, -1):
            rs = random.Random(120 + int(dd * 10 + sx * 3) + (0 if s > 0 else 50))
            cL = push_off_plates('hand', hand_pt(dd, sx, nn), r * 0.8); place('hand', s, mirror_pts([cL], s)[0], (r, r * 0.85, r * 0.9), rs)
    # 手指：左手倒角方塊指節、右手尖楔爪（往指尖收窄）
    for fi, pts in enumerate(FINGERS):
        for j in range(len(pts) - 1):
            a, b_ = Vector(pts[j]), Vector(pts[j + 1]); c = (a + b_) / 2; L_ = (b_ - a).length
            for s in (1, -1):
                rs = random.Random(70 + fi * 10 + j + (0 if s > 0 else 500)); r = 0.46 - 0.05 * j
                M = Vector((0, 0, 1)).rotation_difference((b_ - a).normalized()).to_matrix() @ Euler((0, 0, rs.uniform(-0.3, 0.3))).to_matrix()
                if s > 0: P = slab_pts((r, r * 0.92, L_ * 0.5 + 0.22), rs, chamfer=0.45, jit=0.08)
                else: P = box_pts((r * 1.05, r * 0.85, L_ * 0.5 + 0.25), rs, 0.2, 0.06, taper=0.55 + 0.2 * j)
                W = mirror_pts([M @ p + c for p in P], s); Sx = Matrix(((-1, 0, 0), (0, 1, 0), (0, 0, 1)))
                specs.append(dict(part='hand', s=s, c=sum(W, Vector()) / len(W), radii=(r, r, L_ * 0.5 + 0.22), kind='block' if s > 0 else 'wedge', seed=rs.randrange(1 << 30),
                                  k=0.6, pts=W, M=M if s > 0 else Sx @ M @ Sx, grounded=False))
    # 平面石板（法陣錨點）＋腳底大岩基：兩邊都有平面（位置對稱），形狀細節各自隨機
    Sx = Matrix(((-1, 0, 0), (0, 1, 0), (0, 0, 1)))
    for key, (part, P, n, half) in list(PLATES.items()) + [('foot', FOOT)]:
        M = rot_to(n)
        for s in (1, -1):
            rs = random.Random(sum(map(ord, key)) + (0 if s > 0 else 77))
            Pts = mirror_pts([M @ p + (P - n * half[2]) for p in slab_pts(half, rs)], s); Ms = M if s > 0 else Sx @ M @ Sx
            if key == 'foot':   # 腳底大岩基：一樣拆四塊，但接地那塊不動
                specs.append(dict(part=part, s=s, c=sum(Pts, Vector()) / len(Pts), radii=half, kind='block', seed=rs.randrange(1 << 30), k=0.35, pts=Pts, M=Ms, grounded=True)); continue
            # 法陣石板：固定板岩、不拆（遊戲錨點要一整面平）；也算進比例統計
            specs.append(dict(part=part, s=s, c=sum(Pts, Vector()) / len(Pts), radii=half, kind='slab', fixed='SLT', nogeo=True))
            rid[0] += 1; o = hull_obj('pl%03d' % rid[0], Pts, RK_MAT['SLT']); set_rk_attrs(o, sum(Pts, Vector()) / len(Pts), Ms, rs.random(), max(half), t='SLT')
            detail(o, min(half) * 2, 0.35, bw=0.008 * 2 * max(half) / (min(half) * 2)); add(pname(part, s), o)
    for i, (c, r) in enumerate(TOES): rock('shin', c, (r, r * 1.1, r * 0.8), 90 + i, push=False, kinds={1: 'block', -1: 'round'}, grounded=True)   # 腳趾固定岩型（長條岩柱會插進地面）
    # 頭：楔形尖石（前面斜面＝面罩）
    head_pts = []
    for (x, y, z) in [(0.75, -1.6, 9.75), (0.78, -0.3, 9.8), (0.85, -1.7, 10.55), (0.8, -0.35, 10.7), (0.45, -1.6, 11.3), (0.4, -0.5, 11.4),
                      (0.3, -1.95, 10.2), (0.55, -1.85, 10.9)]:
        head_pts += [Vector((x, y, z)), Vector((-x, y, z))]
    head_pts += [Vector((0, -1.35, 12.0)), Vector((0, -0.75, 11.75)), Vector((0, -2.05, 10.6)), Vector((0, -2.0, 10.0))]
    o = hull_obj('headwedge', head_pts, RK_MAT['OBS']); set_rk_attrs(o, sum(head_pts, Vector()) / len(head_pts), Euler((0.3, 0.2, 0.1)).to_matrix(), 0.37, 1.2, t='OBS')
    detail(o, 1.2, 0.5, bw=0.003 * 2.4 / 1.2); add('head', o)   # 頭部面罩：固定黑曜岩、不拆
    specs.append(dict(part='head', s=1, c=Vector((0, -1.2, 10.7)), radii=(0.8, 0.9, 1.1), kind='shard', fixed='OBS', nogeo=True))
    # ---- v5：指派岩種（ROCK_SPEC 2.2／2.3）→ 生成並拆四塊（ROCK_SPEC 4）----
    seed_used, st, tries = assign_types(specs)
    ROCK_LOG.update(seed=seed_used, tries=tries, stats=st, n_mother=len(specs))
    npieces = 0; nhull = 0; nthree = 0
    for sp in specs:
        if sp.get('nogeo'): continue
        t = sp['type']; rsr = random.Random(sp['seed'])
        if 'pts' in sp: sets = [sp['pts']]; M = sp['M']
        else:
            M = sp['R'] if sp['R'] is not None else frame_for(t, sp['part'], sp['s'], sp['c'], rsr)
            sets = [[M @ p + sp['c'] for p in pts] for pts in shape_sets(sp['kind'], sp['radii'], rsr)]
        for W in sets:
            nhull += 1
            pcs, c0, size, V0 = split4(W, t, M, rsr) if SPLIT else ([(bm_hull(W), [])], sum(W, Vector()) / len(W), 1, 1)
            if len(pcs) < 4: nthree += 1
            bottom = min(range(len(pcs)), key=lambda i: sum((v.co.z for v in pcs[i][0].verts)) / len(pcs[i][0].verts))
            Rr = max((p - c0).length for p in W); sd = rsr.random()
            for i, (bmp, cuts) in enumerate(pcs):
                rid[0] += 1; npieces += 1
                o = realize_piece('rk%04d' % rid[0], bmp, cuts, t, M, c0, sd, Rr, rsr, sp['grounded'], i == bottom)
                psz = 2 * max(o.dimensions) / 2
                detail(o, psz, sp['k'] * (0.55 if sp['kind'] in ('block', 'slab', 'wedge', 'bar', 'crystal') else 1.0), bw=CUT[t][3] * size / max(psz, 1e-3), levels=1)
                add(pname(sp['part'], sp['s']), o)
    ROCK_LOG.update(n_hull=nhull, n_pieces=npieces, n_three=nthree)
    # 面罩金紋：眼縫（V 形兩段）＋額頭中線
    for s in (1, -1):
        e = prim('cube', 'eyeslit', None, loc=(0.32 * s, -2.0, 10.45), rot=(0, math.radians(-14 * s), 0), scale=(0.3, 0.1, 0.045)); set_mat(e, m_glow); bake_xf(e); add('head', e)
    e = prim('cube', 'browline', None, loc=(0, -1.92, 10.95), rot=(math.radians(-18), 0, 0), scale=(0.035, 0.06, 0.42)); set_mat(e, m_glow); bake_xf(e); add('head', e)
    # 核心
    def core(part, s, c, radii, M=None):
        """核心也做成多切面的岩體（不要平滑蛋形），從縫裡看到的是密集金紋的深色岩"""
        rs = random.Random(int(abs(c[0]) * 100 + c[2] * 10)); pts = []
        for i in range(36):
            while True:
                v = Vector((rs.uniform(-1, 1), rs.uniform(-1, 1), rs.uniform(-1, 1)))
                if 0.2 < v.length <= 1: break
            v = v.normalized() * (0.8 + 0.2 * rs.random()); p = Vector((v.x * radii[0], v.y * radii[1], v.z * radii[2]))
            p = (M @ p if M else p) + Vector(c); pts.append(Vector((p.x * s, p.y, p.z)))
        o = hull_obj('core', pts, m_core); detail(o, min(radii) * 2, 0.6); add(pname(part, s), o)
    for cdef in CORES:
        sides = (1, -1) if cdef[1] in LIMB else (1,)
        for s in sides:
            if cdef[0] == 'ell': core(cdef[1], s, cdef[2], cdef[3])
            else:
                A, B = Vector(cdef[2]), Vector(cdef[3]); M = Vector((0, 0, 1)).rotation_difference((B - A).normalized()).to_matrix()
                core(cdef[1], s, (A + B) / 2, (cdef[4], cdef[4], (B - A).length / 2 + cdef[4] * 0.3), M)
    # ---- 合併成零件（原點在關節）----
    dg = bpy.context.evaluated_depsgraph_get(); objs = {}
    for pn, lst in pieces.items():
        bm = bmesh.new(); mats = []
        for o in lst:
            me = bpy.data.meshes.new_from_object(o.evaluated_get(dg)); m = o.data.materials[0]
            if m not in mats: mats.append(m)
            for p in me.polygons: p.material_index = mats.index(m)
            bm.from_mesh(me); bpy.data.meshes.remove(me)
        for o in lst: bpy.data.objects.remove(o, do_unlink=True)
        piv = Vector(J[pn]); dx = (ARM_DX if pn.endswith('_L') else -ARM_DX) if pn[:-2] in ARMS else 0.0
        bmesh.ops.translate(bm, verts=bm.verts, vec=Vector((dx, 0, 0)))
        if is_upper(pn): bmesh.ops.transform(bm, matrix=LEANM, verts=bm.verts)
        bmesh.ops.transform(bm, matrix=FIN, verts=bm.verts)
        if pn.startswith('shin'):   # 插進地面的岩塊壓平在地面（像岩石坐在地上）
            for v in bm.verts: v.co.z = max(v.co.z, 0.0)
        bmesh.ops.translate(bm, verts=bm.verts, vec=-piv)
        me = bpy.data.meshes.new(pn); bm.to_mesh(me); bm.free()
        for m in mats: me.materials.append(m)
        for p_ in me.polygons: p_.use_smooth = False   # v6：全身 flat shading（眼縫等 prim 原本是平滑的）
        o = bpy.data.objects.new(pn, me); link(o); o.location = piv; objs[pn] = o
    for pn, o in objs.items():
        base = pn[:-2] if pn[-2:] in ('_L', '_R') else pn; par = PARENT[base]
        if par:
            ppn = par if par not in LIMB else par + pn[-2:]
            o.parent = objs[ppn]; o.location = Vector(J[pn]) - Vector(J[ppn])
    def emp(name, parent, world, normal=None):
        e = bpy.data.objects.new(name, None); e.empty_display_size = 0.6; e.empty_display_type = 'ARROWS'; link(e)
        world = Vector(world)
        if is_upper(parent.name):
            world = LEANM @ world
            if normal: normal = LEANM.to_3x3() @ Vector(normal)
        world = FIN @ world
        e.parent = parent; e.location = world - Vector(J[parent.name])
        if normal: e.rotation_euler = rot_to(normal).to_euler()
        return e
    for s, sfx in ((1, '_L'), (-1, '_R')):
        mx = lambda v: Vector((v[0] * s, v[1], v[2]))
        for key, part in (('shoulder', 'upperarm'), ('elbow', 'forearm'), ('hand', 'hand')):
            _, P, n, _h = PLATES[key]; emp('rc_' + key + sfx, objs[part + sfx], mx(P + n * 0.03 + Vector((ARM_DX, 0, 0))), mx(n))
        emp('orb' + sfx, objs['hand' + sfx], mx(hand_pt(1.3, 0, -1.5) + Vector((ARM_DX, 0, 0))))
    emp('eye', objs['head'], (0, -2.05, 10.45))
    return objs

objs = build()
bpy.context.view_layer.update()
print('parts', sorted(objs), 'tris', sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objs.values()),
      'top', round(max((o.matrix_world @ v.co).z for o in objs.values() for v in o.data.vertices), 2),
      'bottom', round(min((o.matrix_world @ v.co).z for o in objs.values() for v in o.data.vertices), 2))

# ================= 姿勢（預覽用：只轉關節）=================
def pose(name):
    for o in objs.values(): o.rotation_euler = (0, 0, 0)
    if name == 'throw_R':
        objs['torso'].rotation_euler = (math.radians(-8), 0, math.radians(-20))       # 右肩往後扭、上身微後仰
        objs['upperarm_R'].rotation_euler = (math.radians(168), math.radians(12), 0)  # 右上臂舉過頭、往後
        objs['forearm_R'].rotation_euler = (math.radians(-25), 0, 0)                  # 前臂往後折（蓄力）
        objs['hand_R'].rotation_euler = (math.radians(-10), 0, 0)
        objs['head'].rotation_euler = (0, 0, math.radians(12))
        objs['upperarm_L'].rotation_euler = (math.radians(-50), math.radians(-10), 0)  # 左手往前平衡
        objs['forearm_L'].rotation_euler = (math.radians(-30), 0, 0)
        objs['thigh_R'].rotation_euler = (math.radians(15), 0, 0); objs['shin_R'].rotation_euler = (math.radians(10), 0, 0)
        objs['thigh_L'].rotation_euler = (math.radians(-18), 0, 0); objs['shin_L'].rotation_euler = (math.radians(12), 0, 0)

# ================= 預覽圖 =================
PREV = r"D:\Documents\ThorWorkSpace\MR Sword game\docs\experiments\boss_golem"
def setup_render():
    os.makedirs(PREV, exist_ok=True)
    for eng in ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE'):
        try: sc.render.engine = eng; break
        except TypeError: pass
    sc.render.resolution_x = 1000; sc.render.resolution_y = 1200
    try: sc.view_settings.view_transform = 'Standard'
    except TypeError: pass
    w = bpy.data.worlds.get('rg_world') or bpy.data.worlds.new('rg_world'); w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == 'BACKGROUND'); bg.inputs[0].default_value = (0.13, 0.14, 0.17, 1); bg.inputs[1].default_value = 0.7
    sc.world = w
    def light(nm, rot, e, col=(1, 1, 1)):
        l = bpy.data.lights.get(nm) or bpy.data.lights.new(nm, 'SUN'); l.energy = e; l.color = col; l.angle = math.radians(2)
        o = bpy.data.objects.new(nm, l); link(o); o.rotation_euler = [math.radians(r) for r in rot]
    light('rg_key', (48, 0, -35), 3.5, (1, 0.95, 0.88)); light('rg_rim', (65, 0, 155), 2.2, (0.65, 0.78, 1.0)); light('rg_fill', (70, 0, 60), 0.6, (0.8, 0.85, 1.0))
    g = prim('cube', 'rg_ground', None, loc=(0, 0, -0.05), scale=(40, 40, 0.05))
    gm = bpy.data.materials.get('rg_groundm') or bpy.data.materials.new('rg_groundm'); gm.use_nodes = True
    next(n for n in gm.node_tree.nodes if n.type == 'BSDF_PRINCIPLED').inputs['Base Color'].default_value = (0.05, 0.05, 0.055, 1); set_mat(g, gm)
    cam = bpy.data.objects.new('rg_cam', bpy.data.cameras.new('rg_cam')); link(cam); cam.data.lens = 50; sc.camera = cam
    return cam

def save_small(path, fname, long=512):
    im = bpy.data.images.load(path, check_existing=False); w, h = im.size; k = long / max(w, h)
    im.scale(int(w * k), int(h * k)); im.filepath_raw = os.path.join(PREV, fname + '_small.png'); im.file_format = 'PNG'; im.save(); bpy.data.images.remove(im)

def shot(cam, fname, direction=None, dist=30, target=(0, 0, 6.0), loc=None, lens=50):
    t = Vector(target); cam.data.lens = lens
    cam.location = Vector(loc) if loc else t + Vector(direction).normalized() * dist
    cam.rotation_euler = (t - cam.location).to_track_quat('-Z', 'Y').to_euler()
    path = os.path.join(PREV, fname + '.png'); sc.render.filepath = path
    bpy.ops.render.render(write_still=True); save_small(path, fname); return path

def preview_all(prefix='v6_'):
    cam = setup_render(); pose('rest')
    shot(cam, prefix + '1_front', (0, -1, 0.12)); shot(cam, prefix + '2_side', (1, 0, 0.12))
    shot(cam, prefix + '3_three_quarter', (0.75, -1, 0.25)); shot(cam, prefix + '4_back', (0, 1, 0.12))
    pose('throw_R'); shot(cam, prefix + '5_throw_R', (-1, -0.45, 0.12), dist=40, target=(0, 0, 8.0))
    pose('rest')
    # 玩家視角：平台上眼高 1.58 m、距離約 20 m 仰視（對照概念圖 F）
    shot(cam, prefix + 'lowangle', loc=(5.0, -19.4, 1.58), target=(0, 0, 5.6), lens=35)

# ================= 預覽特效（不進 GLB；遊戲裡用 three.js 做）：繞圈碎岩＋飄落粉塵 =================
def fx_preview(frames=60):
    """肩膀、前臂周圍小碎岩繞圈飄浮（掛在零件上，跟著身體動）；肩頂、背上不時飄落灰色粉塵（粒子）"""
    for o in [o for o in sc.objects if o.name.startswith('fx_')]: bpy.data.objects.remove(o, do_unlink=True)
    m_dust = bpy.data.materials.get('rg_dust') or bpy.data.materials.new('rg_dust'); m_dust.use_nodes = True
    bs = next(n for n in m_dust.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'); bs.inputs['Base Color'].default_value = (0.5, 0.48, 0.45, 1)
    bs.inputs['Alpha'].default_value = 0.55; bs.inputs['Roughness'].default_value = 1
    try: m_dust.surface_render_method = 'BLENDED'
    except Exception: pass
    rings = []
    for s, sfx in ((1, '_L'), (-1, '_R')):
        # (掛在哪個零件, 圓心(世界、外移前), 半徑, 顆數, 方向)
        for part, c, R, n, dirn, tilt in (('upperarm', (3.45, 0.2, 9.9), 3.1, 11, 1, 15), ('forearm', (4.25, -0.1, 5.0), 2.6, 9, -1, -10)):
            par = objs[part + sfx]; cw = FIN @ LEANM @ Vector((s * (c[0] + ARM_DX), c[1], c[2]))
            e = bpy.data.objects.new('fx_orbit_%s%s' % (part, sfx), None); link(e); e.parent = par
            e.location = cw - Vector(J[par.name]); e.rotation_euler = (math.radians(tilt), math.radians(s * 12), 0)
            rs = random.Random(sum(map(ord, part)) + (s > 0))
            for i in range(n):
                a = i / n * 2 * math.pi + rs.uniform(-0.2, 0.2); rr = R * rs.uniform(0.9, 1.15); sz = rs.uniform(0.22, 0.5)
                pts = rock_pts((sz, sz * rs.uniform(0.6, 1), sz * rs.uniform(0.6, 1)), rs, 10)
                o = hull_obj('fx_rk', pts, m_stone); o.parent = e
                o.location = (math.cos(a) * rr, math.sin(a) * rr, rs.uniform(-0.45, 0.45))
                o.rotation_euler = [rs.uniform(0, 6.28) for _ in range(3)]
                for f, k in ((1, 0), (frames + 1, 1)):   # 自轉
                    o.rotation_euler.z += k * dirn * 2 * math.pi; o.keyframe_insert('rotation_euler', frame=f)
            for f, k in ((1, 0), (frames + 1, 1)):       # 公轉一圈＝動畫長度（無縫循環）
                e.rotation_euler.z = k * dirn * 2 * math.pi; e.keyframe_insert('rotation_euler', index=2, frame=f)
            rings.append(e)
    for e in rings + [c for e in rings for c in e.children]:
        if e.animation_data and e.animation_data.action:
            for fc in e.animation_data.action.fcurves:
                for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
    # 粉塵：肩頂、背上的隱形發射點
    bm = bmesh.new()
    for c in ((3.6 + ARM_DX, 0.3, 10.8), (-3.6 - ARM_DX, 0.3, 10.8), (0, 2.4, 10.4), (1.6, 2.0, 9.4), (-1.6, 2.0, 9.4), (4.4 + ARM_DX, 0, 5.8), (-4.4 - ARM_DX, 0, 5.8)):
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.9, matrix=Matrix.Translation(c))
    bmesh.ops.transform(bm, matrix=FIN @ LEANM, verts=bm.verts)
    me = bpy.data.meshes.new('fx_dust_emit'); bm.to_mesh(me); bm.free()
    em = bpy.data.objects.new('fx_dust_emit', me); link(em); em.show_instancer_for_render = False; em.show_instancer_for_viewport = False
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1)
    me = bpy.data.meshes.new('fx_dust'); bm.to_mesh(me); bm.free(); dust = bpy.data.objects.new('fx_dust', me); link(dust); set_mat(dust, m_dust)
    dust.location = (0, 0, -50)
    ps = em.modifiers.new('fx_ps', 'PARTICLE_SYSTEM').particle_system; st = ps.settings
    st.count = 1100; st.frame_start = -80; st.frame_end = frames; st.lifetime = 70; st.lifetime_random = 0.4
    st.normal_factor = 0.15; st.factor_random = 0.5; st.effector_weights.gravity = 0.12
    st.render_type = 'OBJECT'; st.instance_object = dust; st.particle_size = 0.1; st.size_random = 0.7
    st.use_rotations = True; st.rotation_factor_random = 1
    return rings, em

def render_anim(frames=60, res=(400, 480), f0=1, f1=None):
    """3/4 視角短動畫：魔紋流動＋碎岩繞圈＋粉塵；輸出 PNG 序列（之後在外面組成 GIF）"""
    cam = setup_render(); pose('rest'); fx_preview(frames)
    sc.frame_start = f0; sc.frame_end = f1 or frames; sc.render.fps = 24   # 可以分段算（避免一次跑太久）
    sc.render.resolution_x, sc.render.resolution_y = res
    t = Vector((0, 0, 6.3)); d = Vector((0.75, -1, 0.22)).normalized(); cam.location = t + d * 31; cam.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler(); cam.data.lens = 50
    os.makedirs(os.path.join(PREV, 'v6_anim_frames'), exist_ok=True)
    sc.render.filepath = os.path.join(PREV, 'v6_anim_frames', 'f_'); sc.render.image_settings.file_format = 'PNG'
    sc.frame_set(f0)
    bpy.ops.render.render(animation=True)
    sc.render.resolution_x, sc.render.resolution_y = 1000, 1200

def closeup(fname='v6_closeup'):
    """胸、左肩、左前臂近照（看得出不同岩種的紋路）"""
    cam = sc.camera or setup_render()
    sc.render.resolution_x, sc.render.resolution_y = 1200, 1000
    shot(cam, fname, (0.5, -1, 0.18), dist=12.5, target=(2.9, -1.6, 7.4), lens=35)
    sc.render.resolution_x, sc.render.resolution_y = 1000, 1200
