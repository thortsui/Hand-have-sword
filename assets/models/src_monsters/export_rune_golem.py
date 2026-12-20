# -*- coding: utf-8 -*-
# 魔紋石巨人 rune_golem：v6 外觀（build_rune_golem.py＋build_rune_golem_rocks.py，使用者 2026-12-20 定案）→ 遊戲用 GLB 四級畫質
# 在 Blender 4.3.2（MCP）裡 exec：
#   G = {'LOD': 'h', 'MODE': 'export'}; exec(open(r'...\export_rune_golem.py', encoding='utf8').read(), G)
#   MODE='measure' 只建模＋數三角形（不烘、不匯出）
# 做法（詳見 docs/experiments/boss_golem/GAME.md）：
#   1. 原建模腳本照跑（同一個隨機種子 → 每一級的大形、岩塊位置、岩種完全一樣），只換三個旋鈕：
#      chip＝削小切面的刀數倍率、bevel＝一段式倒角開關、min_piece＝小於這個大小（公尺）的碎石不生成
#   2. UV0＝原本的混岩圖集 UV（UVAtlas）；UV1＝全身獨立攤開（UVEmi），烘一張 emi 圖：灰階＝金紋遮罩（流動相位在遊戲 shader 用靜止姿勢位置算，見 fx3d/boss.js）
#   3. 一個材質：顏色圖集＋法線圖集＋粗糙度（ORM 的 G）＋emi（UV1，接在 emissive，遊戲端 fx3d/boss.js 用 shader 解碼）
#   4. 匯出 glTF：零件 pelvis/torso/head/upperarm/forearm/hand/thigh/shin_L/R、空物件 rc_*/orb_*/eye；+Y 上、面向 +Z、腳底原點
import bpy, os, math, time, json
import numpy as np

SRC_MAIN = r"D:\Documents\ThorWorkSpace\MR Sword game\assets\models\src_monsters"   # 原建模腳本與 bmon.py（主目錄）
HERE = os.path.dirname(os.path.abspath(__file__)) if '__file__' in globals() else globals().get('HERE')
OUT_DIR = globals().get('OUT_DIR') or os.path.abspath(os.path.join(HERE, '..'))
LOD = globals().get('LOD', 'h')
MODE = globals().get('MODE', 'export')
CFG = {   # chip 刀數倍率、倒角、最小碎石（m）、貼圖：col／nor／orm／emi 邊長（0＝不放）
    'l': dict(chip=0.0, bevel=False, min_piece=0.75, split=False, cap=12, col=512, nor=0, orm=0, emi=512),
    'm': dict(chip=0.0, bevel=False, min_piece=0.4, split=True, cap=14, col=1024, nor=512, orm=0, emi=1024),
    'h': dict(chip=0.3, bevel=False, min_piece=0.18, split=True, cap=22, col=1024, nor=1024, orm=512, emi=1024),
    'u': dict(chip=1.0, bevel=False, min_piece=0.0, split=True, cap=56, col=2048, nor=2048, orm=1024, emi=2048),
}
C = dict(CFG[LOD]); C.update(globals().get('OVERRIDE', {}))
NAME = {'l': 'rune_golem_l', 'm': 'rune_golem_m', 'h': 'rune_golem', 'u': 'rune_golem_u'}[LOD]
t0 = time.time()

# ---------- 1. 建模（原腳本，切掉最後的 build() 呼叫與預覽函式）----------
src = open(os.path.join(SRC_MAIN, 'build_rune_golem.py'), encoding='utf8').read()
src = src.split('\nobjs = build()')[0]
G = {'__name__': 'rune_golem_export'}
exec(src, G)
G['SPLIT'] = C['split']
_chip, _real, _detail = G['chip_bm'], G['realize_piece'], G['detail']
STAT = {'skipped': 0, 'kept': 0}
def chip_bm(bm, rs, n, size):
    return _chip(bm, rs, int(round(n * C['chip'])), size)
def realize_piece(name, bm, cuts, t, M, c, seed, R, rs, grounded, is_bottom):
    vs = [v.co for v in bm.verts]; cen = sum(vs, G['Vector']()) / len(vs)
    psize = 2 * max((v - cen).length for v in vs)
    if psize < C['min_piece']:
        STAT['skipped'] += 1; bm.free()
        me = bpy.data.meshes.new(name); o = bpy.data.objects.new(name, me); G['link'](o); G['set_mat'](o, G['ATLAS_MAT']); return o   # 空網格：合併時等於沒有
    STAT['kept'] += 1
    return capped(_real(name, bm, cuts, t, M, c, seed, R, rs, grounded, is_bottom))
def capped(o):
    """每塊岩石最多 cap 個三角形（collapse 減面；凸多面體減完還是硬邊多切面）"""
    n = sum(len(p.vertices) - 2 for p in o.data.polygons)
    if C['cap'] and n > C['cap']:
        d = o.modifiers.new('cap', 'DECIMATE'); d.decimate_type = 'COLLAPSE'; d.ratio = C['cap'] / n; d.use_collapse_triangulate = True
    return o
_hull = G['hull_obj']
def hull_obj(name, pts, mat):
    o = _hull(name, pts, mat)
    return o if name.startswith(('pl', 'headwedge')) else capped(o)   # 法陣石板不減（一面要平）
def detail(o, size, k=1.0, bw=0.02, levels=0):
    if C['bevel']: return _detail(o, size, k, bw, levels)
    for p in o.data.polygons: p.use_smooth = False
G['hull_obj'] = hull_obj; G['chip_bm'] = chip_bm; G['realize_piece'] = realize_piece; G['detail'] = detail
objs = G['build']()
bpy.context.view_layer.update()
parts = [o for o in objs.values()]
def tris(o): return sum(len(p.vertices) - 2 for p in o.data.polygons)
for o in parts:   # 清掉沒用的屬性（減少檔案；匯出本來就不帶，保險）
    for a in [a.name for a in o.data.attributes if a.name.startswith('rk_')]:
        o.data.attributes.remove(o.data.attributes[a])
TRI = {o.name: tris(o) for o in parts}
print('LOD', LOD, 'tris', sum(TRI.values()), 'pieces kept', STAT['kept'], 'skipped', STAT['skipped'], 'build s', round(time.time() - t0, 1))
if MODE == 'measure':
    print(json.dumps(TRI))
    raise SystemExit

sc = bpy.context.scene
empties = [o for o in sc.objects if o.type == 'EMPTY' and (o.name.startswith('rc_') or o.name.startswith('orb') or o.name == 'eye')]

# ---------- 2. UV1（UVEmi）：全身一起攤開、打包 ----------
bpy.ops.object.select_all(action='DESELECT')
for o in parts:
    if 'UVAtlas' not in o.data.uv_layers: o.data.uv_layers.new(name='UVAtlas')
    while len(o.data.uv_layers) > 1 and o.data.uv_layers[-1].name != 'UVAtlas': o.data.uv_layers.remove(o.data.uv_layers[-1])
    o.data.uv_layers.new(name='UVEmi'); o.data.uv_layers.active = o.data.uv_layers['UVEmi']
    o.select_set(True)
bpy.context.view_layer.objects.active = parts[0]
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
mg = 1.5 / C['emi']
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=mg, scale_to_bounds=False)
bpy.ops.uv.pack_islands(margin=mg, rotate=True)
bpy.ops.object.mode_set(mode='OBJECT')
for o in parts: o.data.uv_layers.active = o.data.uv_layers['UVAtlas']; o.data.uv_layers['UVAtlas'].active_render = True
print('uv1 done', round(time.time() - t0, 1))

# ---------- 3. 烘 emi：灰階＝金紋遮罩 ----------
emi = bpy.data.images.get(NAME + '_emi')
if emi: bpy.data.images.remove(emi)
emi = bpy.data.images.new(NAME + '_emi', C['emi'], C['emi'], alpha=False, float_buffer=False); emi.colorspace_settings.name = 'Non-Color'
mats = []
for o in parts:
    for m in o.data.materials:
        if m and m not in mats: mats.append(m)
saved = {}
for m in mats:
    nt = m.node_tree; N = nt.nodes; L = nt.links
    out = next(n for n in N if n.type == 'OUTPUT_MATERIAL'); bsdf = next(n for n in N if n.type == 'BSDF_PRINCIPLED')
    saved[m.name] = out.inputs['Surface'].links[0].from_socket if out.inputs['Surface'].links else None
    def mnode(op, a, b=None):
        n = N.new('ShaderNodeMath'); n.operation = op
        for i, x in enumerate((a, b)):
            if x is None: continue
            if isinstance(x, (int, float)): n.inputs[i].default_value = x
            else: L.new(x, n.inputs[i])
        return n.outputs[0]
    es = bsdf.inputs['Emission Strength']
    if es.links:
        mul_flow = es.links[0].from_node; mul_ve = mul_flow.inputs[0].links[0].from_node; veins = mul_ve.inputs[0].links[0].from_socket
        mask = veins
    else:
        mask = 1.0   # 眼縫、心核晶石：整塊都是紋路
    ft = next((n for n in N if n.type == 'VALUE' and n.label == 'flow_time'), None)
    if ft:
        sub = ft.outputs[0].links[0].to_node; phase = sub.inputs[0].links[0].from_socket
    else:
        geo = N.new('ShaderNodeNewGeometry'); dv = N.new('ShaderNodeVectorMath'); dv.operation = 'DISTANCE'
        L.new(geo.outputs['Position'], dv.inputs[0]); dv.inputs[1].default_value = G['HEART']
        phase = mnode('DIVIDE', dv.outputs['Value'], G['FLOW_WAVE'])
    ang = mnode('MULTIPLY', phase, 2 * math.pi)
    cg = mnode('ADD', mnode('MULTIPLY', mnode('COSINE', ang), 0.5), 0.5)
    cb = mnode('ADD', mnode('MULTIPLY', mnode('SINE', ang), 0.5), 0.5)
    cc = N.new('ShaderNodeCombineColor')
    # 2026-12-20 改：emi 三個通道都放金紋遮罩（灰階）。原本 G/B 放相位 cos/sin，但存 JPEG 時色度抽樣把 G/B 混進 R → 整隻發金光；
    #   PNG 又太大（512² 要 600 KB）。相位改成遊戲 shader 用「靜止姿勢的位置離心核的距離」即時算（fx3d/boss.js），跟這裡的公式同一條（少了 0.35·雜訊）。
    for k in range(3):
        if isinstance(mask, float): cc.inputs[k].default_value = mask
        else: L.new(mask, cc.inputs[k])
    em = N.new('ShaderNodeEmission'); em.inputs['Strength'].default_value = 1.0; L.new(cc.outputs[0], em.inputs['Color'])
    L.new(em.outputs[0], out.inputs['Surface'])
    tn = N.new('ShaderNodeTexImage'); tn.image = emi; tn.name = 'bake_emi'
    uvn = N.new('ShaderNodeUVMap'); uvn.uv_map = 'UVEmi'; L.new(uvn.outputs[0], tn.inputs['Vector'])
    for n in N: n.select = False
    tn.select = True; N.active = tn
try: sc.render.engine = 'CYCLES'
except TypeError: pass
sc.cycles.samples = 4; sc.cycles.device = 'CPU'
try: sc.cycles.use_denoising = False
except Exception: pass
sc.render.bake.use_selected_to_active = False; sc.render.bake.margin = 3; sc.render.bake.target = 'IMAGE_TEXTURES'
bpy.ops.object.select_all(action='DESELECT')
for o in parts: o.select_set(True)
bpy.context.view_layer.objects.active = parts[0]
# 烘焙時 UVEmi 要是 active（Cycles 以 image node 自己的 UV 節點為準，保險起見兩個都設）
for o in parts: o.data.uv_layers.active = o.data.uv_layers['UVEmi']
bpy.ops.object.bake(type='EMIT')
for o in parts: o.data.uv_layers.active = o.data.uv_layers['UVAtlas']
print('bake done', round(time.time() - t0, 1))
TMP = os.path.join(bpy.app.tempdir or os.environ.get('TEMP', '.'), 'rg_export'); os.makedirs(TMP, exist_ok=True)
emi_path = os.path.join(TMP, NAME + '_emi.jpg'); emi.filepath_raw = emi_path; emi.file_format = 'JPEG'; sc.render.image_settings.quality = 92; emi.save()   # PNG 512² 要 600 KB（相位通道有雜訊）→ JPEG
ep = np.array(emi.pixels[:], dtype=np.float32).reshape(-1, 4)
print('emi mask mean', round(float(ep[:, 0].mean()), 4), 'px>0.1', round(float((ep[:, 0] > 0.1).mean()), 4))

# ---------- 4. 匯出材質（一個）：圖集縮到這一級的大小 ----------
ATL = G['ATLAS_DIR']
def load_scaled(k, size, cs, fmt, q=88):
    im = bpy.data.images.load(os.path.join(ATL, 'rock_atlas_%s.png' % k), check_existing=False); im.colorspace_settings.name = cs
    if im.size[0] != size: im.scale(size, size)
    p = os.path.join(TMP, '%s_%s.%s' % (NAME, k, 'jpg' if fmt == 'JPEG' else 'png'))
    im.filepath_raw = p; im.file_format = fmt
    if fmt == 'JPEG': sc.render.image_settings.quality = q
    im.save(); im2 = bpy.data.images.load(p, check_existing=False); im2.colorspace_settings.name = cs; bpy.data.images.remove(im); return im2
xm = bpy.data.materials.get(NAME + '_mat')
if xm: bpy.data.materials.remove(xm)
xm = bpy.data.materials.new(NAME + '_mat'); xm.use_backface_culling = True; xm.use_nodes = True; nt = xm.node_tree; N = nt.nodes; L = nt.links
for n in list(N): N.remove(n)
out = N.new('ShaderNodeOutputMaterial'); b = N.new('ShaderNodeBsdfPrincipled'); L.new(b.outputs[0], out.inputs[0])
uv0 = N.new('ShaderNodeUVMap'); uv0.uv_map = 'UVAtlas'; uv1 = N.new('ShaderNodeUVMap'); uv1.uv_map = 'UVEmi'
def timg(im, uvn):
    n = N.new('ShaderNodeTexImage'); n.image = im; L.new(uvn.outputs[0], n.inputs['Vector']); return n
col = timg(load_scaled('col', C['col'], 'sRGB', 'JPEG', 85), uv0); L.new(col.outputs['Color'], b.inputs['Base Color'])
b.inputs['Metallic'].default_value = 0.0
if C['orm']:
    rg = bpy.data.images.load(os.path.join(ATL, 'rock_atlas_rgh.png'), check_existing=False); rg.colorspace_settings.name = 'Non-Color'; rg.scale(C['orm'], C['orm'])
    px = np.array(rg.pixels[:], dtype=np.float32).reshape(-1, 4); o_ = np.ones_like(px); o_[:, 1] = px[:, 0]; o_[:, 2] = 0.0
    orm = bpy.data.images.new(NAME + '_orm', C['orm'], C['orm'], alpha=False); orm.colorspace_settings.name = 'Non-Color'; orm.pixels[:] = o_.ravel()
    p = os.path.join(TMP, NAME + '_orm.jpg'); orm.filepath_raw = p; orm.file_format = 'JPEG'; orm.save(); bpy.data.images.remove(orm); bpy.data.images.remove(rg)
    orm = bpy.data.images.load(p, check_existing=False); orm.colorspace_settings.name = 'Non-Color'
    on = timg(orm, uv0); sep = N.new('ShaderNodeSeparateColor'); L.new(on.outputs['Color'], sep.inputs[0])
    L.new(sep.outputs[1], b.inputs['Roughness']); L.new(sep.outputs[2], b.inputs['Metallic'])
else:
    b.inputs['Roughness'].default_value = 0.82
if C['nor']:
    nn = timg(load_scaled('nor', C['nor'], 'Non-Color', 'JPEG', 92), uv0); nm = N.new('ShaderNodeNormalMap'); nm.uv_map = 'UVAtlas'
    L.new(nn.outputs['Color'], nm.inputs['Color']); L.new(nm.outputs['Normal'], b.inputs['Normal'])
emi2 = bpy.data.images.load(emi_path, check_existing=False); emi2.colorspace_settings.name = 'Non-Color'
en = timg(emi2, uv1); L.new(en.outputs['Color'], b.inputs['Emission Color']); b.inputs['Emission Strength'].default_value = 1.0
for o in parts:
    o.data.materials.clear(); o.data.materials.append(xm)
    for p in o.data.polygons: p.material_index = 0; p.use_smooth = False

# ---------- 5. 匯出 ----------
for o in bpy.context.view_layer.objects: o.select_set(False)
for o in parts + empties: o.select_set(True)
path = os.path.join(OUT_DIR, NAME + '.glb')
bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True, use_active_scene=True, export_yup=True, export_apply=True,
                          export_texcoords=True, export_normals=False, export_materials='EXPORT', export_image_format='AUTO',
                          export_animations=False, export_skins=False, export_morph=False, export_extras=False, export_cameras=False, export_lights=False)
print('EXPORTED', path, os.path.getsize(path), 'tris', sum(TRI.values()), 'secs', round(time.time() - t0, 1))
print(json.dumps({'lod': LOD, 'file': NAME + '.glb', 'bytes': os.path.getsize(path), 'tris': sum(TRI.values()), 'parts': TRI,
                  'kept': STAT['kept'], 'skipped': STAT['skipped'], 'emi_mask_mean': float(ep[:, 0].mean())}, ensure_ascii=False))
