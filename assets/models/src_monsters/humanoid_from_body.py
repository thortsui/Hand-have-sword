# -*- coding: utf-8 -*-
# =====================================================================================================
# humanoid_from_body.py — 人形怪物工具（2026-12-13 建）
# =====================================================================================================
# 【目的】
#   使用者要求：「怪物的部分，人形的身體需要用預設好的建模的身體去改顏色或調整比例，做成工具」。
#   「預設好的建模的身體」＝主角同一套 MPFB2 寫實人體＋MPFB 內建 game_engine 骨架。這支程式讀一個怪物設定檔，
#   把這個身體改比例、擺姿勢、拆成遊戲用的部位零件、上頂點色、加上配件，輸出 fx3d/glbmon.js 直接能用的 GLB。
#   實驗紀錄：assets/models/bench/methods/body-preset/SUMMARY.md；總紀錄 docs/experiments/MODELING_EXPERIMENTS.md 第 6.8 節。
#
# 【用法】（Blender 4.3＋MPFB 2.0.18。DGX 容器 sword-chars-blender 裡有；不要加 --factory-startup，不然 MPFB 外掛不會載入）
#   blender -b --python humanoid_from_body.py -- <設定檔.json> <輸出.glb> [--preview <資料夾>] [--blend <存檔.blend>]
#   例：blender -b --python humanoid_from_body.py -- humanoid_cfg/knight.json out/knight.glb --preview out/preview
#   DGX 一行（推檔 → 容器裡跑 → 拉回 assets/models/bench/methods/body-preset/）：
#     bash assets/models/src_monsters/humanoid_dgx.sh skeleton,jiangshi,knight,mirror
#   打分：bash assets/models/bench/dgx.sh score <id,...> --model-dir assets/models/bench/methods/body-preset --tag <名稱>
#
# 【輸入】
#   1. 設定檔 humanoid_cfg/<id>.json（JSON 不能寫註解，欄位說明在下面和 SUMMARY.md「設定檔欄位」）
#   2. 配件腳本 humanoid_cfg/<id>_acc.py（設定檔 acc 欄位指定；定義 build(H)）
#   3. 同資料夾的 bmon.py（舊怪物建模小工具：prim／empty／ramp_mat／deform／set_mat／mesh_from_bm／parts_of）
#   4. MPFB 素材（APPDATA/Blender Foundation/Blender/4.2/extensions/... 底下的 targets、proxymeshes）
# 【輸出】
#   <輸出.glb>、<輸出>_info.json（id、三角形數、位元組、零件數、包圍盒（公尺）、各節點世界位置、發光零件、耗時秒）；
#   --preview：<資料夾>/<id>_{front,q34,side}.png（Cycles 預覽）；--blend：存一份 .blend 方便除錯
#
# 【設定檔欄位】（單位：長度＝公尺、角度＝度、顏色＝sRGB 0～1）
#   id          怪物種類（＝glbmon TYPES 裡的名字，也是根節點和材質 <id>_lp 的名字）
#   height_m    頭頂（不含帽子／頭盔）高度，公尺。整副骨架等比縮放到這個高度，腳底 z＝0
#   source      身體網格：proxy741（MPFB 最低面代理，全身約 1,480 三角形、手指黏在一起，最便宜）、male1591／female1605
#               （約 3,200 三角形、有手指）、base（MPFB 基本網格，約 2.6 萬三角形，只留 body 群組，要靠 tris 大量減面）
#   macro       MPFB 巨集（0～1）：gender、age、muscle、weight、proportions、height、cupsize、firmness、race{asian,caucasian,african}
#   targets     MPFB 形狀目標 {相對路徑: 權重 0～1}，例 "arms/measure-lowerarm-length-incr": 1.0（前臂加長）。在骨架建立前套用，骨架會跟著
#   ops         比例調整 {部位: {...}}；部位＝hip、torso、head、upper、lower、thigh、calf（不寫 _l/_r 就是兩邊一起）
#                 thick：對骨軸「徑向」縮放倍數（四肢、軀幹粗細；1＝不變）
#                 s：[x,y,z] 世界軸縮放倍數（以骨軸上最近點為中心；torso 的 [寬, 厚, 1] 就是肩寬／胸厚）
#                 about："head" 時改以骨頭頭端為中心整塊等比縮放（頭部大小＝頭身比）
#                 move：[dx,dy,dz] 公尺平移
#               每個頂點照骨頭權重混合各部位的結果 → 關節處平順，不會裂開
#   pose        姿勢 {骨頭名: {...}}（骨頭名用 MPFB game_engine：upperarm_l、lowerarm_r、hand_l、thigh_r、calf_l、spine_03、neck_01…）
#                 dir：[x,y,z] 骨頭要指向的世界方向（Blender 座標：+X＝角色左手邊、−Y＝角色前方、+Z＝上）
#                 rot：[x,y,z] 度，繞世界軸再轉（駝背＝spine_03 的 rot [正值,0,0]）
#               照骨鏈從根到末端套，子骨頭會跟著父骨頭動
#   tris        每個部位的三角形數上限 {部位: 數}；左右成對的部位只算一邊
#   hide        不輸出的部位清單（被頭盔、袍子完全蓋住的，例 knight 的 head、jiangshi 的 thigh、hip）
#   cut         刪面條件（Python 運算式字串，擺好姿勢後的世界座標）；變數 x,y,z、part、J(錨點)、H（身高）、n（法線）
#   zones       身體上色分區 [{name, if, ramp, spread, jitter, glow}]，依序套用、後面的蓋前面
#                 if：Python 運算式（變數同 cut，另有 d(錨點)＝面中心到錨點的距離）；省略＝全部
#                 ramp：[[位置 0～1, [r,g,b]], ...] 色階；每個面從 N(0.5, spread) 取一個位置（spread 預設 0.2）
#                 jitter：每面亮度隨機 ±（預設用全域 jitter 0.07）；glow：true＝拆成獨立零件、遊戲讓它發光
#   acc／acc_tris  配件腳本檔名、配件總三角形預算（依各配件高模面數比例分配）
#   進階：node_at {節點: [x,y,z]} 手動指定樞紐；mesh_names {部位: 零件名}；mirror_lr（預設 true）；ground（預設 true）；
#         seed（亂數種子，預設 1；同設定＋同種子通常一樣，但 Blender 減面偶爾不穩定：knight 的球形配件頂點數每次可能差幾個）；jitter（全域色差）
#   說明用（工具不讀）：note、anat_note（解剖修正說明）、special（特殊設計：what／why／rom_fix）
#   輸出 info.json 另有 bones（姿勢後骨頭端點，Blender 座標）、dz（著地平移量）→ anat_rom.py 用來量腕、踝、頸、軀幹、拇指方向
#
# 【輸出 GLB 規格】（跟 glbmon.js 現有怪物一樣，才不用改遊戲程式）
#   原點在腳底、公尺、Blender −Y 朝前（glTF +Z）；只有一個材質 <id>_lp（COLOR_0 頂點色，遊戲用 flatShading）、
#   沒有 UV、沒有蒙皮、沒有動畫軌（glbmon 是照節點名字做程序動畫，不讀骨架）
#   節點：<id> → pelvis → body → head、arm_l/arm_r → fore_l/fore_r；pelvis → leg_l/leg_r → shin_l/shin_r
#   節點都沒有旋轉（遊戲用 rotation.x 前後擺），樞紐在關節（姿勢擺好之後的骨頭頭端）
#
# 【為什麼這樣做／失敗過的做法】
#   - 拆成剛體零件而不是輸出蒙皮：glbmon 只會轉節點，用 SkinnedMesh 要改遊戲程式、clone 也會壞；零件交界的小縫在平面著色下看不出來。
#   - 左邊減面、右邊鏡像：減面左右各自做會不對稱；swap-v1 的 sil-deform 15 隻全部歪一邊、遊戲裡看得出來，所以這裡強制對稱。
#   - 左右照解剖學：_r＝角色自己的右手（Blender −X，從正面看在左邊），跟概念圖一致；現版 V0.3.7 模型剛好相反（劍在 +X）。
#     glbmon 照名字動（knight 舉劍＝arm_r、舉盾＝arm_l），所以劍盾仍是對的那隻手在動。
#   - 著地只看腳（calf 部位）：第一版用全部零件的最低點，knight 劍尖比腳底低 1.3 cm → 整隻被抬高、腳浮空。
#   - 預覽用 Cycles：第一版用 xvfb-run＋Workbench，Blender 沒有輸出就結束、xvfb-run 卡住不退（容器要手動停），DGX 無頭沒有 OpenGL。
#   - 骷髏頭：MPFB 的臉在低面數下還是人臉（像乾屍頭），概念圖是光滑頭骨；只能靠暗色眼窩、鼻孔、牙齒配件補（見 skeleton.json／skeleton_acc.py）。
#   - 配件直接沿用 bmon.py 的工具，因為舊的 build_*.py 都是用它寫的，搬過來只要把座標改成對齊身體錨點。
#   - 解剖學擺放（2026-12-13 加，使用者規則「人體結構要照生物學的骨骼，避免不符合人體工學的姿勢」）：配件腳本用
#     H.fist(側)（拳心、前臂方向、拇指方向）、H.grip(側, phi)（刃從拇指側、跟前臂延長線夾 phi 度）、H.strap(側)（盾綁前臂外側）、
#     H.frame_rot(法線, 上)。第一版 knight 的劍柄放在「手腕和指根中間」、方向用世界向量硬給 → 握把離拳心 15 cm、劍像從手外面伸出；
#     盾只放在手附近 → 盾面跟前臂歪 30°。檢查工具：anat_rom.py（ROM 表、肘膝方向、握持、glbmon 動畫）。
#   - 姿勢角度要在 ROM 內（anat_rom.py 的 ROM 表）；特殊設計（例：殭屍雙手平舉）在設定檔 special 欄位寫明理由。
# =====================================================================================================
import bpy, bmesh, sys, os, json, math, random, importlib, re, time
from mathutils import Vector, Matrix, Euler, Quaternion

T0 = time.time()
HERE = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
CFG_PATH, OUT_GLB = argv[0], argv[1]
OPT = {argv[i][2:]: argv[i + 1] for i in range(2, len(argv) - 1) if argv[i].startswith('--')}
CFG = json.load(open(CFG_PATH, encoding='utf8'))
CFG_DIR = os.path.dirname(os.path.abspath(CFG_PATH))
ID = CFG['id']
rnd = random.Random(CFG.get('seed', 1))
def log(*a):
    """印一行進度（前綴 [HB]，humanoid_dgx.sh 只撈這些行給人看）。"""
    print('[HB]', *a, flush=True)

# ---- bmon.py 的建模小工具（prim／empty／ramp_mat／deform／tex／set_mat／mesh_from_bm），不執行它的 OUT 路徑那兩行 ----
# bmon.py 開頭寫死 Windows 路徑 OUT＝D:\\...，在 DGX（Linux）會在目前目錄建出怪資料夾 → 換成輸出檔所在資料夾、拿掉 makedirs。
# 不呼叫 bmon 的 scene_for()：它用 bpy.context.window，無頭模式下是 None。
_src = open(os.path.join(HERE, 'bmon.py'), encoding='utf8').read()
_src = re.sub(r'^OUT = .*$', 'OUT = ' + repr(os.path.dirname(os.path.abspath(OUT_GLB))), _src, flags=re.M)
_src = re.sub(r'^os\.makedirs\(OUT.*$', '', _src, flags=re.M)
exec(compile(_src, 'bmon.py', 'exec'), globals())

HS = importlib.import_module("bl_ext.user_default.mpfb.services.humanservice").HumanService
TS = importlib.import_module("bl_ext.user_default.mpfb.services.targetservice").TargetService
MPFB_DATA = [os.path.join(os.environ.get("APPDATA", ""), "Blender Foundation", "Blender", ver, "extensions", sub, "user_default", "mpfb", "data")
             for ver in ("4.2", "4.3") for sub in (".user", "")]   # 2026-12-20：加 4.3（筆電 Blender 4.3.2＋MCP 直接跑；4.2 沒裝系統素材 targets）
def mpfb_file(rel):
    """在 MPFB 素材資料夾（使用者版、系統版）找相對路徑 rel 的檔案；找不到回傳 None。"""
    for d in MPFB_DATA:
        p = os.path.join(d, rel)
        if os.path.isfile(p): return p
    return None

# ---- 部位：骨頭 → 部位、部位 → 節點 ----
# 部位＝遊戲裡一起動的一塊（hip、torso、head、upper_l/r＝上臂、lower_l/r＝前臂＋手、thigh_l/r＝大腿、calf_l/r＝小腿＋腳）。
# 脖子算 torso（頭只會小幅搖，脖子留在身體上縫比較小）；手指全算前臂（proxy741 沒有手指，有手指的也不需要單獨動）。
BONE_PART = {'pelvis': 'hip', 'spine_01': 'torso', 'spine_02': 'torso', 'spine_03': 'torso', 'neck_01': 'torso', 'head': 'head', 'Root': 'hip'}
for s in 'lr':
    BONE_PART.update({'clavicle_' + s: 'torso', 'upperarm_' + s: 'upper_' + s, 'lowerarm_' + s: 'lower_' + s, 'hand_' + s: 'lower_' + s,
                      'thigh_' + s: 'thigh_' + s, 'calf_' + s: 'calf_' + s, 'foot_' + s: 'calf_' + s, 'ball_' + s: 'calf_' + s})
    for f in ('thumb', 'index', 'middle', 'ring', 'pinky'):
        for k in '123': BONE_PART['%s_0%s_%s' % (f, k, s)] = 'lower_' + s
PART_NODE = {'hip': 'pelvis', 'torso': 'body', 'head': 'head'}
for s in 'lr': PART_NODE.update({'upper_' + s: 'arm_' + s, 'lower_' + s: 'fore_' + s, 'thigh_' + s: 'leg_' + s, 'calf_' + s: 'shin_' + s})
# 部位的骨軸（徑向縮放用）：(骨, 端) → (骨, 端)
PART_AXIS = {'hip': (('pelvis', 0), ('pelvis', 1)), 'torso': (('spine_01', 0), ('neck_01', 0)), 'head': (('head', 0), ('head', 1))}
for s in 'lr': PART_AXIS.update({'upper_' + s: (('upperarm_' + s, 0), ('upperarm_' + s, 1)), 'lower_' + s: (('lowerarm_' + s, 0), ('hand_' + s, 1)),
                                 'thigh_' + s: (('thigh_' + s, 0), ('thigh_' + s, 1)), 'calf_' + s: (('calf_' + s, 0), ('foot_' + s, 0))})
def side_free(p):
    """去掉部位名稱結尾的 _l／_r（設定檔裡不寫左右就是兩邊一起）。"""
    return p[:-2] if p[-2:] in ('_l', '_r') else p

# ================= 1. 建身體 =================
if globals().get('IN_SESSION'):   # 2026-12-20：在開著的 Blender（MCP）裡跑時不能 read_homefile（MCP 的 context 會壞掉、MPFB 讀不到 context.object）→ 改成清空場景
    for _o in list(bpy.data.objects): bpy.data.objects.remove(_o, do_unlink=True)
    for _c in (bpy.data.meshes, bpy.data.materials, bpy.data.armatures, bpy.data.actions, bpy.data.textures, bpy.data.node_groups):
        for _d in list(_c):
            if _d.users == 0: _c.remove(_d)
else:
    bpy.ops.wm.read_homefile(use_empty=True)
macro = {"gender": 1.0, "age": 0.5, "muscle": 0.5, "weight": 0.5, "proportions": 0.5, "height": 0.5, "cupsize": 0.5, "firmness": 0.5,
         "race": {"asian": 0.34, "caucasian": 0.33, "african": 0.33}}
macro.update(CFG.get('macro', {}))
base = HS.create_human(macro_detail_dict=macro); base.name = ID + '_base'
for rel, w in CFG.get('targets', {}).items():
    p = mpfb_file('targets/' + rel + '.target.gz')
    if p is None: log('!! 找不到 target', rel); continue
    TS.load_target(base, p, weight=w)
rig = HS.add_builtin_rig(base, 'game_engine'); rig.name = ID + '_rig'
SRCN = CFG.get('source', 'proxy741')
body = None
if SRCN != 'base':
    # 代理網格要在骨架之後加，MPFB 才會自動給它骨頭權重；不夠的話下面會從基本網格轉過來
    pp = mpfb_file('proxymeshes/%s/%s.proxy' % (SRCN, SRCN))
    body = HS.add_mhclo_asset(pp, base, asset_type='Proxymeshes', subdiv_levels=0, material_type='NONE'); body.name = ID + '_src'
for o in [base] + ([body] if body else []):
    if o.data.shape_keys: TS.bake_targets(o)
for m in list(base.modifiers):
    if m.type == 'MASK': base.modifiers.remove(m)
if body is None:   # 直接用基本網格：複製一份、只留 body 群組
    body = base.copy(); body.data = base.data.copy(); body.name = ID + '_src'; bpy.context.scene.collection.objects.link(body)
    gi = body.vertex_groups['body'].index; bm = bmesh.new(); bm.from_mesh(body.data); dl = bm.verts.layers.deform.active
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v[dl].get(gi, 0) < 0.5], context='VERTS'); bm.to_mesh(body.data); bm.free()
if not any(m.type == 'ARMATURE' for m in body.modifiers):
    am = body.modifiers.new('Armature', 'ARMATURE'); am.object = rig
body.parent = rig
nvg = len([g for g in body.vertex_groups if g.name in BONE_PART])
log('身體來源', SRCN, '頂點', len(body.data.vertices), '面', len(body.data.polygons), '骨頭權重群組', nvg)
if nvg < 10:   # 代理網格沒帶權重 → 從基本網格轉過來
    dt = body.modifiers.new('wt', 'DATA_TRANSFER'); dt.object = base; dt.use_vert_data = True; dt.data_types_verts = {'VGROUP_WEIGHTS'}
    dt.vert_mapping = 'POLYINTERP_NEAREST'; dt.layers_vgroup_select_src = 'ALL'; dt.layers_vgroup_select_dst = 'NAME'
    with bpy.context.temp_override(object=body, active_object=body):
        bpy.ops.object.datalayout_transfer(modifier='wt'); bpy.ops.object.modifier_apply(modifier='wt')
    for i, m in enumerate(list(body.modifiers)):
        if m.type == 'ARMATURE': body.modifiers.move(i, len(body.modifiers) - 1)
    log('權重從基本網格轉移', len(body.vertex_groups))

# 量身高（只算 body 群組；基本網格還有眼睛、牙齒、衣服輔助網格這些 helper，會把包圍盒撐大）→ 等比縮放、腳底放到 z＝0
gi = base.vertex_groups['body'].index
bz = [v.co.z for v in base.data.vertices if any(g.group == gi and g.weight > 0.5 for g in v.groups)]
top, bot = max(bz), min(bz); S = CFG['height_m'] / (top - bot)
rig.scale = (S, S, S); rig.location = (0, 0, -bot * S)
bpy.ops.object.select_all(action='DESELECT')
for o in [rig] + list(rig.children_recursive): o.select_set(True)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
log('身高 %.3f m（縮放 %.3f）' % (CFG['height_m'], S))

# ================= 2. 比例調整（靜止姿勢，用骨頭權重混合 → 關節平順）=================
REST = {b.name: (b.head_local.copy(), b.tail_local.copy()) for b in rig.data.bones}
def axis_pts(part, P):
    """部位的骨軸兩端（世界座標）。P＝{骨頭: (頭端, 尾端)}，用 PART_AXIS 決定取哪根骨頭的哪一端。"""
    (b0, e0), (b1, e1) = PART_AXIS[part]; return P[b0][e0], P[b1][e1]
def closest_on_seg(v, a, b):
    """點 v 在線段 a→b 上最近的點（徑向縮放的中心）。"""
    d = b - a; t = max(0.0, min(1.0, (v - a).dot(d) / max(1e-9, d.length_squared))); return a + d * t
OPS = CFG.get('ops', {})
def op_of(part):
    """取設定檔 ops 裡這個部位的調整；先找有左右的名字，再找不分左右的。"""
    return OPS.get(part) or OPS.get(side_free(part))
def apply_ops(obj):
    """在靜止姿勢下改比例（直接改頂點）。每個頂點：對它有權重的每根骨頭算出「照該部位 ops 變形後的位置」，
    再依權重平均 → 關節兩側不同倍數也會平順過渡。基本網格也要跑一次，眼睛、嘴這些錨點才會跟著移動。"""
    if not OPS: return
    names = {g.index: g.name for g in obj.vertex_groups}
    for v in obj.data.vertices:
        acc = Vector(); wsum = 0.0
        for g in v.groups:
            bn = names.get(g.group); part = BONE_PART.get(bn)
            if part is None or g.weight <= 0: continue
            op = op_of(part); p = v.co.copy()
            if op:
                a, b = axis_pts(part, REST)
                c = a if op.get('about') == 'head' else closest_on_seg(v.co, a, b)
                d = v.co - c
                if 'thick' in op:
                    # 徑向（垂直骨軸）縮放；about＝head 時整個等比
                    ax = (b - a).normalized(); along = ax * d.dot(ax); rad = d - along
                    d = (along if op.get('about') != 'head' else along * op['thick']) + rad * op['thick']
                if 's' in op: d = Vector((d.x * op['s'][0], d.y * op['s'][1], d.z * op['s'][2]))
                p = c + d + Vector(op.get('move', (0, 0, 0)))
            acc += p * g.weight; wsum += g.weight
        if wsum > 0: v.co = v.co.lerp(acc / wsum, min(1.0, wsum))
for o in (base, body): apply_ops(o)

# ================= 3. 拆部位＋減面（左邊減、右邊鏡像）=================
def dominant_part(obj):
    """每個頂點對各部位的權重總和 [{部位: 權重}]（給 face_part 用）。"""
    names = {g.index: g.name for g in obj.vertex_groups}; vp = []
    for v in obj.data.vertices:
        sc = {}
        for g in v.groups:
            pt = BONE_PART.get(names.get(g.group))
            if pt: sc[pt] = sc.get(pt, 0) + g.weight
        vp.append(sc)
    return vp
VP = dominant_part(body)
def face_part(f):
    """一個面歸給哪個部位：面上所有頂點的部位權重加總，取最大的（沒有權重的歸 torso）。"""
    sc = {}
    for i in f.vertices:
        for k, w in VP[i].items(): sc[k] = sc.get(k, 0) + w
    return max(sc, key=sc.get) if sc else 'torso'
FP = [face_part(f) for f in body.data.polygons]
TRIS = CFG.get('tris', {})
HIDE = set(CFG.get('hide', []))
MIRROR = CFG.get('mirror_lr', True)
parts_rest = {}
def extract(part):
    """從身體複製出只有某部位的面的新物件（保留頂點群組權重，後面套姿勢要用）。"""
    me = body.data.copy(); o = bpy.data.objects.new(ID + '_p_' + part, me); bpy.context.scene.collection.objects.link(o)
    bm = bmesh.new(); bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if FP[f.index] != part], context='FACES')
    bm.to_mesh(me); bm.free(); o.parent = None; o.matrix_world = body.matrix_world.copy()
    return o
def tri_count(o):
    """物件的三角形數（n 邊形算 n−2 個）。"""
    return sum(len(p.vertices) - 2 for p in o.data.polygons)
def decimate(o, want, sym):
    """減面到 want 個三角形（0＝不減），最後全部三角化。sym＝中間部位用 Decimate 的 X 對稱模式，左右才一樣。"""
    n = tri_count(o)
    if n > want > 0:
        d = o.modifiers.new('dec', 'DECIMATE'); d.ratio = max(0.005, want / n); d.use_symmetry = sym; d.symmetry_axis = 'X'; d.use_collapse_triangulate = True
        with bpy.context.temp_override(object=o, active_object=o): bpy.ops.object.modifier_apply(modifier='dec')
    bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.triangulate(bm, faces=bm.faces[:]); bm.to_mesh(o.data); bm.free()
def mirror_part(src, part):
    """把左邊部位鏡像成右邊（x 取負、面翻轉、頂點群組 _l↔_r 對調）→ 左右一定對稱。"""
    me = src.data.copy(); o = bpy.data.objects.new(ID + '_p_' + part, me); bpy.context.scene.collection.objects.link(o)
    for v in me.vertices: v.co.x = -v.co.x
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.reverse_faces(bm, faces=bm.faces[:]); bm.to_mesh(me); bm.free()
    for g in me.vertex_groups if hasattr(me, 'vertex_groups') else o.vertex_groups:
        n = g.name
        if n.endswith('_l'): g.name = n[:-2] + '_TMP_r'
        elif n.endswith('_r'): g.name = n[:-2] + '_l'
    for g in (me.vertex_groups if hasattr(me, 'vertex_groups') else o.vertex_groups):
        if g.name.endswith('_TMP_r'): g.name = g.name.replace('_TMP_r', '_r')
    return o
ALLP = sorted(set(FP))
for part in ALLP:
    if part in HIDE or side_free(part) in HIDE: continue
    if MIRROR and part.endswith('_r') and (part[:-2] + '_l') in ALLP and (part[:-2] + '_l') not in HIDE: continue
    o = extract(part); want = TRIS.get(part, TRIS.get(side_free(part), 0))
    decimate(o, want, sym=not part[-2:] in ('_l', '_r'))
    parts_rest[part] = o
    if MIRROR and part.endswith('_l'): parts_rest[part[:-2] + '_r'] = mirror_part(o, part[:-2] + '_r')
log('部位', {k: tri_count(o) for k, o in parts_rest.items()})

# ================= 4. 擺姿勢 =================
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode='POSE')
POSE = CFG.get('pose', {})
def chain_order(names):
    """把要擺姿勢的骨頭照骨鏈深度排序（父骨先擺，子骨才拿得到正確的目前方向）。"""
    depth = lambda n: 0 if rig.pose.bones[n].parent is None else 1 + depth(rig.pose.bones[n].parent.name)
    return sorted(names, key=depth)
for bn in chain_order([b for b in POSE if b in rig.pose.bones]):
    spec = POSE[bn]; pb = rig.pose.bones[bn]; bpy.context.view_layer.update()
    M = pb.matrix.copy(); h = M.translation.copy(); R = Matrix.Identity(3)
    if 'dir' in spec:
        cur = (pb.tail - pb.head).normalized(); R = cur.rotation_difference(Vector(spec['dir']).normalized()).to_matrix()
    if 'rot' in spec:
        R = Euler([math.radians(a) for a in spec['rot']], 'XYZ').to_matrix() @ R
    M3 = R @ M.to_3x3(); NM = M3.to_4x4(); NM.translation = h; pb.matrix = NM
bpy.context.view_layer.update()
bpy.ops.object.mode_set(mode='OBJECT')
PB = {pb.name: (pb.head.copy(), pb.tail.copy()) for pb in rig.pose.bones}

# 錨點：姿勢後的骨頭端點＋MPFB 關節方塊（joint-*：眼睛、嘴、下巴、頭頂…）
# 關節方塊是基本網格裡的輔助網格（每個關節一小塊），取群組頂點平均＝關節位置；配件和上色條件都用它對位。
# 另外量 head_top（頭頂最高點）、chin（下巴最低點）、face_front（臉最前面一點，通常是鼻尖）。
dg = bpy.context.evaluated_depsgraph_get(); ev = base.evaluated_get(dg); bme = ev.to_mesh()
ANCH = {}
for g in base.vertex_groups:
    if g.name.startswith('joint-'):
        pts = [bme.vertices[v.index].co for v in base.data.vertices if any(x.group == g.index and x.weight > 0.5 for x in v.groups)]
        if pts: ANCH[g.name[6:]] = sum(pts, Vector()) / len(pts)
hgi = base.vertex_groups['head'].index; bgi = base.vertex_groups['body'].index
hv = [bme.vertices[v.index].co for v in base.data.vertices if any(x.group == hgi and x.weight > 0.6 for x in v.groups) and any(x.group == bgi for x in v.groups)]
ANCH['head_top'] = max(hv, key=lambda c: c.z).copy() if hv else PB['head'][1]
ANCH['chin'] = min([c for c in hv if c.y < PB['head'][0].y], key=lambda c: c.z).copy() if hv else PB['head'][0]
ANCH['face_front'] = min(hv, key=lambda c: c.y).copy() if hv else PB['head'][0]
ev.to_mesh_clear()
def J(name):
    """錨點（姿勢之後的世界座標）：'<骨>'＝骨頭頭端、'<骨>.tail'＝尾端、或 MPFB 關節（'l-eye'、'mouth'、'head_top'、'chin'…）"""
    if name in ANCH: return ANCH[name].copy()
    b, _, e = name.partition('.')
    return PB[b][1 if e == 'tail' else 0].copy()

# ================= 5. 節點（樞紐在關節）＋部位網格套姿勢 =================
NODE_AT = {'pelvis': J('pelvis'), 'body': J('spine_01'), 'head': J('head')}
for s in 'lr': NODE_AT.update({'arm_' + s: J('upperarm_' + s), 'fore_' + s: J('lowerarm_' + s), 'leg_' + s: J('thigh_' + s), 'shin_' + s: J('calf_' + s)})
NODE_AT.update({k: Vector(v) for k, v in CFG.get('node_at', {}).items()})
PARENT = {'pelvis': None, 'body': 'pelvis', 'head': 'body', 'arm_l': 'body', 'arm_r': 'body', 'fore_l': 'arm_l', 'fore_r': 'arm_r',
          'leg_l': 'pelvis', 'leg_r': 'pelvis', 'shin_l': 'leg_l', 'shin_r': 'leg_r'}
root = empty(ID); NODES = {}
for n in ('pelvis', 'body', 'head', 'arm_l', 'arm_r', 'fore_l', 'fore_r', 'leg_l', 'leg_r', 'shin_l', 'shin_r'):
    par = PARENT[n]; NODES[n] = empty(n, NODES[par] if par else root, loc=tuple(NODE_AT[n] - (NODE_AT[par] if par else Vector())))
def W(n):
    """節點 n 的世界位置（節點都沒有旋轉、縮放，區域座標＝世界座標－W(節點)）。"""
    return NODE_AT[n].copy() if n in NODE_AT else Vector()
CUT = CFG.get('cut')
MESH_NAME = CFG.get('mesh_names', {})
BODY_OBJS = []
for part, o in parts_rest.items():
    am = o.modifiers.new('arm', 'ARMATURE'); am.object = rig
    dg = bpy.context.evaluated_depsgraph_get(); me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    node = PART_NODE[part]; off = W(node)
    bm = bmesh.new(); bm.from_mesh(me)
    if CUT:
        kill = []
        for f in bm.faces:
            c = f.calc_center_median(); x, y, z = c
            if eval(CUT, {'math': math}, dict(x=x, y=y, z=z, part=part, J=J, H=CFG['height_m'], n=f.normal)): kill.append(f)
        bmesh.ops.delete(bm, geom=kill, context='FACES')
    for v in bm.verts: v.co -= off
    bm.to_mesh(me); bm.free()
    nm = MESH_NAME.get(part, 'skin_' + part)
    ob = bpy.data.objects.new(nm, me); link(ob); ob.parent = NODES[node]; ob['part'] = part
    BODY_OBJS.append(ob)
    bpy.data.objects.remove(o, do_unlink=True)

# ================= 6. 配件 =================
class Helper:
    """傳給配件腳本 build(H) 的工具箱：H.J(錨點)、H.at(節點, 世界座標)、H.W(節點)、H.node[節點名]、H.root、
    H.height（公尺）、H.cfg（設定檔）、H.rnd（固定種子亂數）、H.front／H.back／H.side（量身體表面）。"""
    pass
H = Helper(); H.J = J; H.node = NODES; H.root = root; H.height = CFG['height_m']; H.cfg = CFG; H.rnd = rnd
H.W = W
def at(node, world):
    """世界座標 → 節點底下的區域座標（tuple，直接給 prim(loc=...) 用）。"""
    return tuple(Vector(world) - W(node))
H.at = at
bpy.context.view_layer.update()
BV = [(o.matrix_world @ v.co, o['part']) for o in BODY_OBJS for v in o.data.vertices]
def _ext(key, sel_, default):
    """在身體頂點（世界座標）裡挑出 sel_(頂點, 部位) 為真的，回傳 key(那些頂點)；一個都沒有就回傳 default。"""
    c = [v for v, p in BV if sel_(v, p)]
    return key(c) if c else default
# 身體表面量測（放配件用）：某高度 z、某 x 附近的身體最前面（y 最小）／最後面的 y、最外側的 x
# tol＝搜尋範圍（公尺）；part＝只看某部位。注意胸口中線是凹的，量胸前要把 tol 放寬（jiangshi 補子第一版 ±4 cm 量到凹處、被埋住看不到）。
H.front = lambda z, x=0.0, tol=0.03, part=None: _ext(lambda c: min(v.y for v in c), lambda v, p: abs(v.z - z) < tol and abs(v.x - x) < tol and (part is None or p == part), 0.0)
H.back = lambda z, x=0.0, tol=0.03, part=None: _ext(lambda c: max(v.y for v in c), lambda v, p: abs(v.z - z) < tol and abs(v.x - x) < tol and (part is None or p == part), 0.0)
H.side = lambda z, sgn=1, tol=0.03, part=None: _ext(lambda c: max(sgn * v.x for v in c) * sgn, lambda v, p: abs(v.z - z) < tol and (part is None or p == part), 0.0)
# ---- 解剖學擺放（2026-12-13 ROM 修正加）：武器握在掌心、盾綁在前臂 ----
# 使用者規則：「所有的人體結構都要按照生物學的骨骼去編輯，避免不符合人體工學的姿勢」。第一版 knight 的劍從手外面斜伸出去、
# 盾浮在手臂外（只是在手附近擺一個大概位置）→ 改成用 MPFB 骨頭量出拳頭中心、前臂方向、拇指方向來放。
def fist(side):
    """拳頭（掌心握持點）：回傳 dict(c＝握持中心, fwd＝前臂方向（肘→腕）, thumb＝拇指側方向（垂直前臂）, radial＝同 thumb)。
    中心取腕（hand 頭端）到中指掌指關節（middle_01 頭端）的 65% 處，再往掌側（拇指側的反向不動）——就是握拳時握把穿過的位置。"""
    el, wr, mc = J('lowerarm_' + side), J('hand_' + side), J('middle_01_' + side)
    fwd = (wr - el).normalized(); c = wr.lerp(mc, 0.65)
    th = J('thumb_01_' + side) - c; th = (th - fwd * th.dot(fwd)).normalized()
    return dict(c=c, fwd=fwd, thumb=th, radial=th)
def grip(side, phi=45.0, ulnar=0.0):
    """握武器的方向（世界單位向量）：握把穿過拳頭，刃從拇指側伸出，跟前臂延伸方向夾 phi 度（往拇指側）。
    解剖依據：錘握時握把斜躺在掌心（跟前臂約成 90°～110°），再加腕關節尺偏（0～30°）可以讓刃更接近前臂延長線；
    phi 建議 30～60（＝前臂延長線往拇指側偏 30～60°）。ulnar 保留（目前不用）。"""
    f = fist(side); a = math.radians(phi)
    return (f['fwd'] * math.cos(a) + f['thumb'] * math.sin(a)).normalized()
def strap(side, outward=None):
    """盾綁前臂：回傳 dict(c＝前臂中點, fwd＝前臂方向, n＝盾面朝外的法線（垂直前臂）, r＝前臂半徑)。
    outward：希望盾面朝的大方向（世界向量，預設＝前方 −Y）；會去掉沿前臂的分量，保證前臂躺在盾背的平面上。"""
    el, wr = J('lowerarm_' + side), J('hand_' + side); fwd = (wr - el).normalized(); c = el.lerp(wr, 0.55)
    o = Vector(outward or (0, -1, 0)); n = (o - fwd * o.dot(fwd)).normalized()
    rs = [((v - c) - fwd * (v - c).dot(fwd)).length for v, p in BV if p == 'lower_' + side and abs((v - c).dot(fwd)) < 0.05]
    r = sorted(rs)[len(rs) // 2] if rs else 0.04
    return dict(c=c, fwd=fwd, n=n, r=r)
def frame_rot(n_out, up_hint=(0, 0, 1)):
    """物件的旋轉（Euler）：讓物件區域 −Y 朝 n_out（正面朝外）、區域 +Z 盡量朝 up_hint（盾的長軸）。"""
    y = -Vector(n_out).normalized(); z = Vector(up_hint); z = (z - y * z.dot(y)).normalized(); x = y.cross(z).normalized()
    return Matrix((x, y, z)).transposed().to_euler()
H.fist, H.grip, H.strap, H.frame_rot = fist, grip, strap, frame_rot
ACC = []
if CFG.get('acc'):
    ns = dict(globals()); exec(compile(open(os.path.join(CFG_DIR, CFG['acc']), encoding='utf8').read(), CFG['acc'], 'exec'), ns)
    ns['build'](H)
ACC = [o for o in parts_of(root) if o not in BODY_OBJS]
log('配件零件', len(ACC))

# ================= 7. 低多邊形化＋頂點色（每面一色，色差 ±jitter；朝上亮、朝下暗）=================
FM = bpy.data.materials.new(ID + '_lp'); FM.use_nodes = True
nt = FM.node_tree; nt.nodes.clear(); outn = nt.nodes.new('ShaderNodeOutputMaterial'); bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled'); nt.links.new(bsdf.outputs[0], outn.inputs[0])
vcn = nt.nodes.new('ShaderNodeVertexColor'); vcn.layer_name = 'Col'; nt.links.new(vcn.outputs[0], bsdf.inputs['Base Color']); bsdf.inputs['Roughness'].default_value = 0.85
JIT = CFG.get('jitter', 0.07)
def ramp_eval(stops, t):
    """色階取色：stops＝[[位置, [r,g,b]], ...]，t＝0～1，線性內插。"""
    stops = sorted(stops, key=lambda s: s[0])
    if t <= stops[0][0]: return list(stops[0][1])
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        if t <= p1:
            k = (t - p0) / max(1e-9, p1 - p0); return [a + (b - a) * k for a, b in zip(c0, c1)]
    return list(stops[-1][1])
def shade(c, wn, jit):
    """每面亮度變化（跟 bmon.lowpoly_export 一樣）：±jit 隨機、朝上 +6%、朝下 −18%（凹處髒污的近似）。wn＝世界法線。"""
    kk = 1 + rnd.uniform(-jit, jit) + 0.06 * max(0, wn.z) - 0.18 * max(0, -wn.z)
    return [min(1, max(0, ch * kk)) for ch in c]
def write_colors(o, cols):
    """把每面一色寫成角點頂點色 Col（sRGB 位元組），清掉 UV、換成共用材質 <id>_lp、平面著色。"""
    me = o.data
    for nm in list(me.color_attributes): me.color_attributes.remove(nm)
    ca = me.color_attributes.new('Col', 'BYTE_COLOR', 'CORNER')
    for p, c in zip(me.polygons, cols):
        for li in p.loop_indices: ca.data[li].color_srgb = (c[0], c[1], c[2], 1)
    me.color_attributes.active_color = ca
    while me.uv_layers: me.uv_layers.remove(me.uv_layers[0])
    set_mat(o, FM)
    for p in me.polygons: p.use_smooth = False
ZONES = CFG.get('zones', [])
GLOW_SPLIT = []
for o in BODY_OBJS:
    part = o['part']; me = o.data; mw = o.matrix_world; cols = []; glowf = {}
    bpy.context.view_layer.update(); mw = o.matrix_world.copy()
    for p in me.polygons:
        c = mw @ p.center; x, y, z = c; wn = (mw.to_3x3() @ p.normal).normalized(); col = [0.5, 0.5, 0.5]; zj = JIT; g = None
        for zn in ZONES:
            if eval(zn.get('if', 'True'), {'math': math}, dict(x=x, y=y, z=z, part=part, J=J, H=CFG['height_m'], n=wn, d=lambda a: (c - J(a)).length)):
                col = ramp_eval(zn['ramp'], min(1, max(0, rnd.gauss(0.5, zn.get('spread', 0.2))))); zj = zn.get('jitter', JIT); g = zn['name'] if zn.get('glow') else None
        cols.append(shade(col, wn, zj))
        if g: glowf.setdefault(g, []).append(p.index)
    write_colors(o, cols)
    for g, idx in glowf.items(): GLOW_SPLIT.append((o, g, set(idx)))
# 發光的面拆成獨立零件（glbmon 用 userData.glow 讓整個零件發光）
for o, g, idx in GLOW_SPLIT:
    me2 = o.data.copy(); bm = bmesh.new(); bm.from_mesh(me2); bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index not in idx], context='FACES'); bm.to_mesh(me2); bm.free()
    og = bpy.data.objects.new(g + '_' + o['part'], me2); link(og); og.parent = o.parent; og['glow'] = 1
    bm = bmesh.new(); bm.from_mesh(o.data); bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index in idx], context='FACES'); bm.to_mesh(o.data); bm.free()

# 配件：照 bmon.lowpoly_export 的作法（細分歸零、位移 ×0.6、依高模面數分配預算減面；色階隨機取色）
def glows(o):
    """配件材質的自發光強度 >0.3 就算發光零件（匯出成 extras.glow，glbmon 讓它發光）。"""
    for sl in o.material_slots:
        m = sl.material
        if m and m.use_nodes:
            for nd in m.node_tree.nodes:
                if nd.type == 'BSDF_PRINCIPLED' and nd.inputs['Emission Strength'].default_value > 0.3: return True
    return False
def ramp_of(o):
    """配件材質（bmon.ramp_mat）裡的第 1、2 個色階節點和底色，給每面隨機取色用。"""
    m = o.material_slots[0].material if o.material_slots else None
    if not (m and m.use_nodes): return None, None, (0.5, 0.5, 0.5)
    rs_ = [n for n in m.node_tree.nodes if n.type == 'VALTORGB']; b = [n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED']
    basec = tuple(b[0].inputs['Base Color'].default_value[:3]) if b else (0.5, 0.5, 0.5)
    return (rs_[0] if rs_ else None), (rs_[1] if len(rs_) > 1 else None), basec
if ACC:
    dg = bpy.context.evaluated_depsgraph_get()
    hi_t = {}
    for o in ACC:
        e = o.evaluated_get(dg); m = e.to_mesh(); hi_t[o.name] = max(1, sum(len(p.vertices) - 2 for p in m.polygons)); e.to_mesh_clear()
    tot = max(1, sum(v for k, v in hi_t.items() if not bpy.data.objects[k].get('nodec'))); budget = CFG.get('acc_tris', 600)
    emi = {o.name for o in ACC if glows(o)}; rmp = {o.name: ramp_of(o) for o in ACC}
    for o in ACC:
        for md in list(o.modifiers):
            if md.type == 'SUBSURF': md.levels = 0
            if md.type == 'DISPLACE': md.strength *= 0.6
        me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get())); o.modifiers.clear(); old = o.data; o.data = me; bpy.data.meshes.remove(old)
        n = tri_count(o); want = max(8, budget * hi_t[o.name] / tot)
        if n > want and not o.get('nodec'):   # nodec＝配件腳本指定不減面（例：rune_zombie 的符文裂縫細條，減了就斷掉；面數由配件腳本自己控制）
            d = o.modifiers.new('dec', 'DECIMATE'); d.ratio = max(0.01, want / n)
            me2 = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get())); o.modifiers.clear(); old = o.data; o.data = me2; bpy.data.meshes.remove(old)
        bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.triangulate(bm, faces=bm.faces[:]); bm.to_mesh(o.data); bm.free()
        r1, r2, bc = rmp[o.name]; nz = o.matrix_world.to_3x3(); cols = []
        for p in o.data.polygons:
            t = min(1, max(0, rnd.gauss(0.5, 0.2)))
            c = list(r1.color_ramp.evaluate(t)[:3]) if r1 else list(bc)
            if r2: c2 = r2.color_ramp.evaluate(min(1, max(0, rnd.gauss(0.6, 0.25))))[:3]; c = [a * b for a, b in zip(c, c2)]
            cols.append(shade(c, (nz @ p.normal).normalized(), JIT))
        write_colors(o, cols)
        if o.name in emi: o['glow'] = 1

# ================= 8. 著地、檢查、匯出 =================
bpy.context.view_layer.update()
allp = parts_of(root)
_gp = [o for o in allp if o.get('part', '').startswith('calf')] or allp   # 著地看腳（武器尖端碰地不算）
zmin = min((o.matrix_world @ v.co).z for o in _gp for v in o.data.vertices)
if CFG.get('ground', True) and abs(zmin) > 1e-4:
    NODES['pelvis'].location.z -= zmin; log('著地平移 %.3f m' % -zmin)
bpy.context.view_layer.update()
tris = sum(tri_count(o) for o in allp)
bpy.data.objects.remove(base, do_unlink=True)
for o in list(rig.children_recursive): bpy.data.objects.remove(o, do_unlink=True)
bpy.data.objects.remove(rig, do_unlink=True)
for ob in bpy.data.objects:
    try: ob.select_set(False)
    except Exception: pass
def sel(o):
    """遞迴選取 o 和所有子物件（匯出只匯出選取的）。"""
    o.select_set(True)
    for c in o.children: sel(c)
sel(root)
os.makedirs(os.path.dirname(os.path.abspath(OUT_GLB)), exist_ok=True)
kw = dict(filepath=OUT_GLB, export_format='GLB', use_selection=True, use_active_scene=True, export_apply=True, export_yup=True, export_texcoords=False,
          export_normals=True, export_materials='EXPORT', export_extras=True)
try: bpy.ops.export_scene.gltf(export_vertex_color='ACTIVE', **kw)
except TypeError: bpy.ops.export_scene.gltf(export_colors=True, **kw)
co = [o.matrix_world @ v.co for o in allp for v in o.data.vertices]
bb = [round(min(c[i] for c in co), 3) for i in range(3)] + [round(max(c[i] for c in co), 3) for i in range(3)]
INFO = dict(id=ID, glb=OUT_GLB, tris=tris, bytes=os.path.getsize(OUT_GLB), parts=len(allp), bbox=bb, secs=round(time.time() - T0, 1),
            nodes={n: [round(c, 3) for c in NODE_AT[n]] for n in NODES}, glow=[o.name for o in allp if o.get('glow')],
            # 姿勢後的骨頭端點（Blender 座標、公尺；anat_rom.py 檢查腕、踝、頸、軀幹角度用；著地平移前的值，dz＝著地平移量）
            bones={b: [[round(c, 4) for c in PB[b][0]], [round(c, 4) for c in PB[b][1]]] for b in PB if not re.match(r'(index|middle|ring|pinky|thumb)_0[23]', b)}, dz=round(-zmin if (CFG.get('ground', True) and abs(zmin) > 1e-4) else 0.0, 4))
json.dump(INFO, open(OUT_GLB[:-4] + '_info.json', 'w', encoding='utf8'), ensure_ascii=False, indent=1)
log('完成', json.dumps(INFO, ensure_ascii=False))

# ================= 9. 預覽（選用）：Cycles CPU 低取樣（DGX 無頭沒有 OpenGL，不用 Workbench／EEVEE），正面／四分之三／側面 =================
if OPT.get('blend'):
    bpy.ops.wm.save_as_mainfile(filepath=OPT['blend'], copy=True)
if OPT.get('preview'):
    pd = OPT['preview']; os.makedirs(pd, exist_ok=True); sc = bpy.context.scene
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 24
    try: sc.cycles.use_denoising = False
    except Exception: pass
    sc.render.resolution_x = 420; sc.render.resolution_y = 560; sc.render.film_transparent = False
    try: sc.view_settings.view_transform = 'Standard'
    except Exception: pass
    sc.world = bpy.data.worlds.new('w'); sc.world.use_nodes = True; sc.world.node_tree.nodes['Background'].inputs[0].default_value = (0.4, 0.4, 0.4, 1); sc.world.node_tree.nodes['Background'].inputs[1].default_value = 0.8
    sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')); link(sun); sun.data.energy = 3.0; sun.rotation_euler = (math.radians(50), math.radians(15), math.radians(-35))
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); link(cam); sc.camera = cam; cam.data.type = 'ORTHO'
    hgt = bb[5] - bb[2]; cam.data.ortho_scale = max(hgt, (bb[3] - bb[0]) * 560 / 420, (bb[4] - bb[1]) * 560 / 420) * 1.08
    cz = (bb[2] + bb[5]) / 2
    for nm, yaw in (('front', 0), ('q34', 35), ('side', 90)):
        a = math.radians(yaw); cam.location = (6 * math.sin(a), -6 * math.cos(a), cz)
        cam.rotation_euler = (math.radians(90), 0, a)
        sc.render.filepath = os.path.join(pd, '%s_%s.png' % (ID, nm)); bpy.ops.render.render(write_still=True)
    log('預覽', pd)
