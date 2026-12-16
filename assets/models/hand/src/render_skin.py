# -*- coding: utf-8 -*-
"""V0.3.17b：主角膚色比對（背景 Blender：blender -b --python render_skin.py）
同一個光照（世界灰 0.5＋正面主光，光從相機方向打）、正交相機正對各物件的平均法線，分別算：
  主角手（01-hero.glb 只留手的面）、主角臉（M_face 的面）、新寫實手（hand_real.glb 手背）、主角 toon 手（01-hero_toon_m.glb）、新動漫手（hand_anime.glb）
每張只看不透明像素、亮度 25～80 百分位（去掉陰影與反光）取 Lab 中位數 → ΔE76／ΔE2000。另外也比貼圖本身（albedo）的中位數。
輸出：docs/experiments/hand_model/img/skin_*.png、assets/models/hand/work/skin_compare.json、skin_ref_tile.png（總覽表第 4 欄）"""
import bpy, sys, json, math, os
import numpy as np
SRC = r'D:/Documents/ThorWorkSpace/MR Sword game/assets/models/hand/src'
sys.path.insert(0, SRC)
from hand_lib import srgb2lab, de76, de2000, ROOT
G = {'__name__': 'lib'}; exec(open(SRC + '/skin_ref.py', encoding='utf8').read(), G)
IMG = ROOT + '/docs/experiments/hand_model/img'; WORK = ROOT + '/assets/models/hand/work'
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'BLENDER_EEVEE_NEXT'; sc.render.film_transparent = True
sc.render.resolution_x = sc.render.resolution_y = 512
try: sc.view_settings.view_transform = 'Standard'
except Exception: pass
w = bpy.data.worlds.new('W'); sc.world = w; w.use_nodes = True
bg = next(n for n in w.node_tree.nodes if n.type == 'BACKGROUND'); bg.inputs[0].default_value = (1.0, 1.0, 1.0, 1); bg.inputs[1].default_value = 1.0   # V0.3.17d：均勻白色環境光（沒有方向光）→ 不受兩隻手擺的角度、朝向影響；亮面≈貼圖顏色，只剩自己遮自己（AO）
cam = bpy.data.objects.new('Cam', bpy.data.cameras.new('Cam')); cam.data.type = 'ORTHO'; sc.collection.objects.link(cam); sc.camera = cam
sun = bpy.data.objects.new('Sun', bpy.data.lights.new('Sun', 'SUN')); sun.data.energy = 0.0; sc.collection.objects.link(sun)


def imp(path):
    before = set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=path)
    return [o for o in bpy.data.objects if o not in before]


def keep_faces(o, pred, name):
    """複製物件、只留 pred(poly) 為真的面（套用目前的骨架變形）"""
    dg = bpy.context.evaluated_depsgraph_get(); me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    import bmesh
    bm = bmesh.new(); bm.from_mesh(me)
    kill = [f for f in bm.faces if not pred(f)]
    bmesh.ops.delete(bm, geom=kill, context='FACES'); bm.to_mesh(me); bm.free()
    n = bpy.data.objects.new(name, me); n.matrix_world = o.matrix_world.copy(); sc.collection.objects.link(n); return n


hero = imp(ROOT + '/assets/models/chars/01-hero.glb'); toon = imp(ROOT + '/assets/models/chars/01-hero_toon_m.glb')
real = imp(ROOT + '/assets/models/hand/hand_real.glb'); anime = imp(ROOT + '/assets/models/hand/hand_anime.glb')
body = next(o for o in hero if o.type == 'MESH' and any(m and m.name.startswith('M_skin') for m in o.data.materials))
tbody = max((o for o in toon if o.type == 'MESH'), key=lambda o: len(o.data.vertices))
hm = G['hand_mask'](body); tm = G['hand_mask'](tbody)
mats = [m.name for m in body.data.materials]; si = next(i for i, m in enumerate(mats) if m.startswith('M_skin')); fi = next(i for i, m in enumerate(mats) if m.startswith('M_face'))
# 只要右手（x < 0 是角色的右手？兩手都留也可以，取 x 較小那側避免兩手互擋）
xs = np.array([body.matrix_world @ v.co for v in body.data.vertices])
side = xs[hm, 0].mean() if hm.any() else 0
subj = {
    'hero_hand': keep_faces(body, lambda f: f.material_index == si and all(hm[v.index] for v in f.verts) and (body.matrix_world @ f.calc_center_median()).x < 0, 'S_hero_hand'),
    'hero_face': keep_faces(body, lambda f: f.material_index == fi, 'S_hero_face'),
    'hero_toon_hand': keep_faces(tbody, lambda f: all(tm[v.index] for v in f.verts) and (tbody.matrix_world @ f.calc_center_median()).x < 0, 'S_toon_hand'),
    'new_real': keep_faces(max((o for o in real if o.type == 'MESH'), key=lambda o: len(o.data.vertices)), lambda f: True, 'S_new_real'),   # glTF 匯入器會多一顆 Icosphere（骨頭顯示用）
    'new_anime': keep_faces(max((o for o in anime if o.type == 'MESH'), key=lambda o: len(o.data.vertices)), lambda f: True, 'S_new_anime'),
}
for o in list(sc.objects):
    if o.type in ('MESH', 'ARMATURE') and o not in subj.values(): o.hide_render = True
RO = max((o for o in real if o.type == 'MESH'), key=lambda o: len(o.data.vertices)); AO = max((o for o in anime if o.type == 'MESH'), key=lambda o: len(o.data.vertices))
for o in subj.values():   # new_from_object 不一定帶材質 → 補回原物件的材質
    src = {'S_new_real': RO, 'S_new_anime': AO, 'S_toon_hand': tbody}.get(o.name, body)
    if not o.data.materials:
        for m in src.data.materials: o.data.materials.append(m)
res = {}
for k, o in subj.items():
    for o2 in subj.values(): o2.hide_render = (o2 is not o)
    me = o.data; P = np.array([o.matrix_world @ v.co for v in me.vertices])
    # 相機方向：面積加權平均法線（手＝手背那一面，新手用手背方向 −N → glTF +x 附近，直接用平均法線也可以；取「面向最多」的方向）
    Nw = np.array([(o.matrix_world.to_3x3() @ p.normal) * p.area for p in me.polygons]); 
    if k.startswith('new_'):
        d = np.array([1.0, 0, 0])   # glTF +x（＝手背，原骨架手心法線 ≈ −x），Blender 匯入後 glTF +x 還是 +x
    elif k == 'hero_face':
        d = np.array([0, -1.0, 0])   # 角色面向 −Y
    else:
        d = Nw.sum(0); d /= np.linalg.norm(d)
    c = (P.min(0) + P.max(0)) / 2; ext = np.ptp(P, 0).max()
    from mathutils import Vector
    cam.location = Vector(c + d * 2.0); cam.rotation_euler = (Vector(-d)).to_track_quat('-Z', 'Y').to_euler(); cam.data.ortho_scale = ext * 1.15
    sun.rotation_euler = (Vector(-d)).to_track_quat('-Z', 'Y').to_euler()
    fp = IMG + f'/skin_{k}.png'; sc.render.filepath = fp; bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(fp); W, H = im.size; px = np.array(im.pixels[:]).reshape(H, W, 4); bpy.data.images.remove(im)
    a = px[..., 3] > 0.99; rgb = px[..., :3][a]; lab = srgb2lab(rgb)
    lo, hi = np.percentile(lab[:, 0], [60, 95]); keep = (lab[:, 0] >= lo) & (lab[:, 0] <= hi)   # V0.3.17d：只取正對光的亮面（主角的手半握、自己遮自己，暗面比例不同會讓比較不公平）
    med = np.median(rgb[keep], 0)
    res[k] = {'render_srgb': [round(float(x), 4) for x in med], 'render_lab': [round(float(x), 2) for x in srgb2lab(med)], 'px': int(keep.sum())}
# 貼圖本身（albedo）
res['albedo'] = {'hero_hand': G['sample'](body, 'M_skin', hm)['lab'], 'hero_face': G['sample'](body, 'M_face')['lab'], 'hero_toon_hand': G['sample'](tbody, mats_t[0] if False else tbody.data.materials[0].name, tm)['lab'],
                 'new_real': G['sample'](RO, RO.data.materials[0].name)['lab'], 'new_anime': G['sample'](AO, AO.data.materials[0].name)['lab']}
R = res
res['dE'] = {
    'render new_real vs hero_hand': [round(de76(R['new_real']['render_lab'], R['hero_hand']['render_lab']), 2), round(de2000(R['new_real']['render_lab'], R['hero_hand']['render_lab']), 2)],
    'render new_real vs hero_face': [round(de76(R['new_real']['render_lab'], R['hero_face']['render_lab']), 2), round(de2000(R['new_real']['render_lab'], R['hero_face']['render_lab']), 2)],
    'render new_anime vs hero_toon_hand': [round(de76(R['new_anime']['render_lab'], R['hero_toon_hand']['render_lab']), 2), round(de2000(R['new_anime']['render_lab'], R['hero_toon_hand']['render_lab']), 2)],
    'albedo new_real vs hero_hand': [round(de76(R['albedo']['new_real'], R['albedo']['hero_hand']), 2), round(de2000(R['albedo']['new_real'], R['albedo']['hero_hand']), 2)],
    'albedo new_anime vs hero_toon_hand': [round(de76(R['albedo']['new_anime'], R['albedo']['hero_toon_hand']), 2), round(de2000(R['albedo']['new_anime'], R['albedo']['hero_toon_hand']), 2)],
    'albedo hero_hand vs hero_face（主角自己手跟臉的差，參考）': [round(de76(R['albedo']['hero_hand'], R['albedo']['hero_face']), 2), round(de2000(R['albedo']['hero_hand'], R['albedo']['hero_face']), 2)],
}
json.dump(res, open(WORK + '/skin_compare.json', 'w', encoding='utf8'), ensure_ascii=False, indent=1)
print(json.dumps(res['dE'], ensure_ascii=False))
