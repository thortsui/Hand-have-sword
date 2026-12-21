# -*- coding: utf-8 -*-
# rune_zombie_build.py — 殭屍模式的新殭屍「魔紋石污染的石化殭屍」（使用者 2026-12-20 選設計 B）→ 四級畫質 GLB＋動畫
# 在本機 Blender 4.3.2（MCP）裡 exec：
#   G = {'LOD': 'm'}; exec(open(r'...\assets\models\src_monsters\rune_zombie_build.py', encoding='utf8').read(), G)
#   LOD：l 低／m 中（動漫 C：平面著色、每面一色）、h 高／u 極高（寫實：面多、身體平滑著色＋頂點色平均、岩塊維持硬邊多切面）
# 輸出：assets/models/zombie/rune_zombie_l.glb、_m、rune_zombie.glb（高）、_u；同名 _info.json（工具產生：三角形、節點、骨頭）
# 做法：
#   1. 身體、上色、配件用 humanoid_from_body.py（MPFB 寫實人體＋game_engine 骨架 → 擺姿勢 → 拆成 11 個剛體零件節點）；
#      設定檔 humanoid_cfg/rune_zombie.json＋rune_zombie_acc.py；這裡依畫質覆寫 source／tris／acc_tris／rz（岩塊、裂縫旋鈕）
#   2. 動畫：零件節點就是骨架（pelvis → body → head／arm → fore；pelvis → leg → shin，樞紐在關節）。在 Blender 對節點打關鍵影格，
#      一條時間軸放三段：走路 0～24（1 秒一步循環，24＝0）、攻擊 25～45（往前撲抓）、被炸飛亂揮 46～58（循環，58＝46），
#      段落寫在根節點的 extras.clips；遊戲（fx3d/zombie.js）載入後把每個零件每一格的矩陣烘成一張小貼圖（剛體零件的 VAT），
#      上千隻殭屍一次繪製、各自在頂點著色器查自己那一格 → 不用每隻一個 SkinnedMesh。
#   3. 關節角度都在 ROM 內（肩屈曲最多約 125°、膝 0～60°、肘 0～40°）。
# 2026-12-21 三種殭屍共用這支：G 裡多給 KIND（預設 'rune_zombie'）
#   KIND='zombie_office'（腐爛上班族，概念圖 A）、'zombie_guard'（盔甲亡靈衛兵，概念圖 C）：
#   讀 humanoid_cfg/<KIND>.json（身體、姿勢、上色）、<KIND>_acc.py（配件）、<KIND>_anim.py（四級面數 CFGS／BASE_TRIS 和自己的走路／攻擊／亂揮動作）
#   <KIND>_anim.py 有 GROUND＝這些動作每一格自動把骨盆上下移，讓最低的腳底剛好貼地（不浮空、不插進地面）
import bpy, os, sys, json, math, time

HERE = os.path.dirname(os.path.abspath(__file__)) if '__file__' in globals() and globals().get('__file__') else r"D:\Documents\ThorWorkSpace\MR Sword game\assets\models\src_monsters"
HERE = globals().get('HERE_OVERRIDE') or HERE
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
OUT_DIR = os.path.join(ROOT, 'assets', 'models', 'zombie')
LOD = globals().get('LOD', 'm'); KIND = globals().get('KIND', 'rune_zombie'); KD = {}
BASE_TRIS = {"head": 160, "torso": 200, "hip": 60, "upper": 50, "lower": 80, "thigh": 80, "calf": 70}
CFGS = {   # source 身體網格、tk 每部位面數倍率（0＝不減）、acc_tris 岩塊預算、rz 配件旋鈕、smooth 平滑著色
    'l': dict(source='proxy741', tk=0.5, acc_tris=150, rz=dict(n_rock=0.6, pts=8, crack=0.6, cw=0.02, body_crack=3), smooth=False),
    'm': dict(source='proxy741', tk=1.0, acc_tris=340, rz=dict(n_rock=1.0, pts=10, crack=1.0, cw=0.016, body_crack=6), smooth=False),
    'h': dict(source='male1591', tk=0, tris={'head': 500, 'lower': 300}, acc_tris=900, rz=dict(n_rock=1.4, pts=16, crack=1.5, cw=0.012, body_crack=12), smooth=True),
    'u': dict(source='male_generic', tk=0, tris={'head': 1200, 'torso': 1100, 'hip': 200, 'upper': 260, 'lower': 600, 'thigh': 380, 'calf': 400}, acc_tris=1800, rz=dict(n_rock=2.0, pts=22, crack=2.0, cw=0.01, body_crack=22), smooth=True),
}
if KIND != 'rune_zombie':
    exec(compile(open(os.path.join(HERE, 'humanoid_cfg', KIND + '_anim.py'), encoding='utf8').read(), KIND + '_anim.py', 'exec'), KD)
    CFGS, BASE_TRIS = KD['CFGS'], KD['BASE_TRIS']
C = dict(CFGS[LOD]); C.update(globals().get('OVERRIDE', {}))
NAME = KIND + {'l': '_l', 'm': '_m', 'h': '', 'u': '_u'}[LOD]
OUT = os.path.join(OUT_DIR, NAME + '.glb'); os.makedirs(OUT_DIR, exist_ok=True)
t0 = time.time()

# ---------- 1. 設定檔（依畫質覆寫）→ 跑 humanoid_from_body.py ----------
cfg = json.load(open(os.path.join(HERE, 'humanoid_cfg', KIND + '.json'), encoding='utf8'))
cfg['source'] = C['source']; cfg['acc_tris'] = C['acc_tris']; cfg['rz'] = C['rz']
cfg['tris'] = {k: int(v * C['tk']) for k, v in BASE_TRIS.items()} if C['tk'] else {}
if C.get('tris'): cfg['tris'] = dict(C['tris'])   # 高／極高：只限制臉、手這些面特別多的部位（male1591 臉 944 面、male_generic 全身 3 萬面）
tmp = os.path.join(HERE, 'humanoid_cfg', '_%s_%s.json' % (KIND, LOD))   # 暫存（acc 腳本要在同一個資料夾）
json.dump(cfg, open(tmp, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
old_argv = sys.argv
sys.argv = ['blender', '--', tmp, OUT]
try:
    TG = {'__file__': os.path.join(HERE, 'humanoid_from_body.py'), '__name__': 'rune_zombie_hb', 'IN_SESSION': True}
    exec(compile(open(os.path.join(HERE, 'humanoid_from_body.py'), encoding='utf8').read(), 'humanoid_from_body.py', 'exec'), TG)
finally:
    sys.argv = old_argv
    try: os.remove(tmp)
    except Exception: pass
INFO = TG['INFO']; NODES = TG['NODES']; root = TG['root']; parts_of = TG['parts_of']

# ---------- 2. 高／極高：身體平滑著色＋頂點色改成頂點平均（每面一色的低多邊形感拿掉）；岩塊、裂縫維持硬邊 ----------
if C['smooth']:
    for o in parts_of(root):
        if not o.name.startswith(('skin_', 'sm_')): continue   # sm_＝配件裡要圓滑的（盔甲弧面、衣服），稜角 > 40° 的邊仍是硬邊
        me = o.data; ca = me.color_attributes['Col']; acc = {}
        for p in me.polygons:
            for li in p.loop_indices:
                vi = me.loops[li].vertex_index; c = ca.data[li].color_srgb; a = acc.setdefault(vi, [0, 0, 0, 0])
                a[0] += c[0]; a[1] += c[1]; a[2] += c[2]; a[3] += 1
        for p in me.polygons:
            p.use_smooth = True
            for li in p.loop_indices:
                a = acc[me.loops[li].vertex_index]; col = [a[k] / a[3] for k in (0, 1, 2)]
                if 'tint' in KD: col = [max(0.0, min(1.0, x)) for x in KD['tint'](o.matrix_world @ me.vertices[me.loops[li].vertex_index].co, col, o.name)]   # 斑駁（鏽、髒污）
                ca.data[li].color_srgb = (*col, 1)
        if o.name.startswith('sm_'): me.set_sharp_from_angle(angle=math.radians(40))

# ---------- 3. 動畫（節點關鍵影格；Blender 座標：+X 角色左、−Y 前、+Z 上；繞 X 正轉＝往後／往下擺）----------
sc = bpy.context.scene; sc.render.fps = 24
CLIPS = {'walk': [0, 24, True], 'attack': [25, 45, False], 'flail': [46, 58, True]}   # [起, 迄, 循環]；循環的最後一格＝第一格
REST = {n: o.location.copy() for n, o in NODES.items()}
def ss(x): x = max(0.0, min(1.0, x)); return x * x * (3 - 2 * x)
def keyseq(points, s):
    """分段平滑內插：points＝[(時間 0～1, 值)]"""
    for (a, va), (b, vb) in zip(points, points[1:]):
        if s <= b: return va + (vb - va) * ss((s - a) / max(1e-9, b - a))
    return points[-1][1]
def pose_walk(f):
    t = 2 * math.pi * f / 24; s, c = math.sin(t), math.cos(t)
    return {'pelvis': ((0, 0.07 * s, 0.09 * s), (0, 0, -0.02 * abs(c))), 'body': ((0.04 * math.sin(2 * t), -0.06 * s, -0.07 * s), None),
            'head': ((0.07 * math.sin(2 * t + 0.5), 0.12 * s, 0.06 * math.sin(t + 1)), None),
            'leg_l': ((-0.42 * s, 0, 0), None), 'leg_r': ((0.42 * s, 0, 0), None),
            'shin_l': ((0.08 + 0.55 * max(0, c), 0, 0), None), 'shin_r': ((0.08 + 0.55 * max(0, -c), 0, 0), None),
            'arm_l': ((0.1 * s, 0, 0.04 * c), None), 'arm_r': ((-0.06 * s, 0, 0), None),   # 石化的右臂重：擺得小
            'fore_l': ((-0.06 - 0.06 * math.sin(t + 0.6), 0, 0), None), 'fore_r': ((-0.03, 0, 0), None)}
def pose_attack(f):
    s = f / 20
    A = keyseq([(0, 0), (0.4, -0.75), (0.55, 0.45), (1, 0)], s)       # 舉起 → 往下抓
    B = keyseq([(0, 0), (0.4, -0.1), (0.55, 0.28), (1, 0)], s)        # 身體後仰 → 前撲
    F = keyseq([(0, 0), (0.4, -0.35), (0.55, 0.12), (1, 0)], s)
    Hd = keyseq([(0, 0), (0.4, -0.15), (0.55, 0.12), (1, 0)], s)
    L = keyseq([(0, 0), (0.45, -0.32), (0.7, -0.32), (1, 0)], s)      # 左腳往前跨一步
    return {'pelvis': ((0, 0, 0), (0, -0.06 * max(0, -L) / 0.32, -0.03 * max(0, -L) / 0.32)), 'body': ((B, 0, 0), None), 'head': ((Hd, 0, 0), None),
            'arm_l': ((A, 0, 0), None), 'arm_r': ((A * 0.9, 0, 0), None), 'fore_l': ((F - 0.06, 0, 0), None), 'fore_r': ((F - 0.03, 0, 0), None),
            'leg_l': ((L, 0, 0), None), 'leg_r': ((0.12 * max(0, -L) / 0.32, 0, 0), None),
            'shin_l': ((0.08 + 0.3 * max(0, -L) / 0.32, 0, 0), None), 'shin_r': ((0.08 + 0.15 * max(0, -L) / 0.32, 0, 0), None)}
def pose_flail(f):
    t = 2 * math.pi * f / 12; s, c = math.sin(t), math.cos(t)
    return {'pelvis': ((0, 0, 0), None), 'body': ((0.2 * s, 0, 0.1 * c), None), 'head': ((0.3 * s, 0.2 * c, 0), None),
            'arm_l': ((-0.4 + 0.9 * s, 0.35 * c, 0), None), 'arm_r': ((-0.4 - 0.9 * s, -0.35 * c, 0), None),
            'fore_l': ((-0.3 + 0.25 * c, 0, 0), None), 'fore_r': ((-0.3 - 0.25 * c, 0, 0), None),
            'leg_l': ((0.6 * s, 0, 0.1 * c), None), 'leg_r': ((-0.6 * s, 0, -0.1 * c), None),
            'shin_l': ((0.5 + 0.4 * c, 0, 0), None), 'shin_r': ((0.5 - 0.4 * c, 0, 0), None)}
for o in NODES.values(): o.animation_data_clear(); o.rotation_mode = 'XYZ'
V3 = __import__('mathutils').Vector
FEET = [o for o in parts_of(root) if o.name.startswith('skin_calf')]
for name, (a, b, loop) in CLIPS.items():
    fn = {'walk': pose_walk, 'attack': pose_attack, 'flail': pose_flail}[name]; fn = KD.get('pose_' + name, fn)
    for f in range(a, b + 1):
        P = fn(f - a)
        for n, o in NODES.items():
            rot, dl = P.get(n, ((0, 0, 0), None))
            o.rotation_euler = rot; o.keyframe_insert('rotation_euler', frame=f)
            o.location = REST[n] + (__import__('mathutils').Vector(dl) if dl else __import__('mathutils').Vector()); o.keyframe_insert('location', frame=f)
        if name in KD.get('GROUND', ()):   # 腳底貼地：量兩隻腳的最低點，骨盆補上差距
            bpy.context.view_layer.update(); zm = min((o.matrix_world @ v.co).z for o in FEET for v in o.data.vertices)
            pv = NODES['pelvis']; pv.location.z -= zm; pv.keyframe_insert('location', frame=f)
for o in NODES.values():
    for fc in o.animation_data.action.fcurves:
        for kp in fc.keyframe_points: kp.interpolation = 'LINEAR'
sc.frame_start, sc.frame_end = 0, 58; sc.frame_set(0)
root['clips'] = json.dumps({k: v for k, v in CLIPS.items()}); root['fps'] = 24; root['lod'] = LOD

# ---------- 4. 匯出（覆寫工具剛匯出的靜態檔）----------
for ob in bpy.data.objects:
    try: ob.select_set(False)
    except Exception: pass
def sel(o):
    o.select_set(True)
    for c in o.children: sel(c)
sel(root)
kw = dict(filepath=OUT, export_format='GLB', use_selection=True, export_apply=True, export_yup=True, export_texcoords=False, export_normals=True,
          export_materials='EXPORT', export_extras=True, export_animations=True, export_animation_mode='SCENE', export_force_sampling=True,
          export_frame_range=True, export_optimize_animation_size=False)
try: bpy.ops.export_scene.gltf(export_vertex_color='ACTIVE', **kw)
except TypeError: bpy.ops.export_scene.gltf(export_colors=True, **kw)
INFO.update(bytes=os.path.getsize(OUT), clips=CLIPS, lod=LOD, cfg=C, secs_total=round(time.time() - t0, 1))
json.dump(INFO, open(OUT[:-4] + '_info.json', 'w', encoding='utf8'), ensure_ascii=False, indent=1)
print('RZ_DONE', json.dumps({k: INFO[k] for k in ('tris', 'bytes', 'parts', 'bbox', 'secs_total')}))
