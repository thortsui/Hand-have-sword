# 商店街檢查：重新匯入 GLB → 三角形數、名稱、座標、NaN → Eevee 預覽圖（640×480、低取樣）
# 執行：blender --background --factory-startup --python check_street.py -- [street.glb|street_m.glb] [nopreview]
import bpy, os, sys, json, math
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
glb = os.path.join(ROOT, argv[0] if argv else 'street.glb')
do_prev = 'nopreview' not in argv
only = [a for a in argv[1:] if a not in ('nopreview',)]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb)
sc = bpy.context.scene
dg = bpy.context.evaluated_depsgraph_get()


def bt(p):
    return (round(p[0], 3), round(p[2], 3), round(-p[1], 3))


tris = 0; bad = 0; mats = set()
for o in sc.objects:
    if o.type != 'MESH':
        continue
    me = o.data
    tris += sum(len(p.vertices) - 2 for p in me.polygons)
    for v in me.vertices:
        if any(math.isnan(c) or math.isinf(c) for c in v.co):
            bad += 1
    for m in me.materials:
        if m:
            mats.add(m.name)
print('檔案', os.path.basename(glb), round(os.path.getsize(glb) / 1048576, 2), 'MiB')
print('三角形（場景中，實例展開）', tris, ' NaN 頂點', bad)
print('材質 win' , 'win' in mats, ' lamp_glow', 'lamp_glow' in mats, ' 材質數', len(mats))
anch = json.load(open(os.path.join(ROOT, 'anchors.json'), encoding='utf8'))
need = ['oven', 'stairs', 'step_broken', 'flower_stall', 'log_L', 'log_R', 'crate', 'gate_door_L', 'gate_door_R'] + \
       [f'lamp_{i}' for i in range(1, 11)] + [k for k in anch if k.startswith('keeper_')]
miss = [n for n in need if n not in sc.objects]
print('缺少物件', miss)
for n in need:
    o = sc.objects.get(n)
    if not o:
        continue
    p = bt(o.matrix_world.translation)
    a = anch.get(n, {}).get('pos')
    ok = a is None or all(abs(p[i] - a[i]) < 0.01 for i in range(3))
    if not ok or not n.startswith(('keeper_', 'lamp_')):
        print(f'  {n}: {p}  anchors {a}  {"OK" if ok else "不一致!"}  type={o.type}')
kp = [n for n in sc.objects.keys() if n.startswith('keeper_')]
print('keeper Empty', len(kp), sorted(kp))
# 特定幾何位置檢查：世界包圍盒
def wbb(n):
    o = sc.objects[n]
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    lo = bt(Vector((min(p.x for p in pts), max(p.y for p in pts), min(p.z for p in pts))))
    hi = bt(Vector((max(p.x for p in pts), min(p.y for p in pts), max(p.z for p in pts))))
    return lo, hi
for n in ('oven', 'stairs', 'log_L', 'log_R', 'crate', 'gate_door_L', 'gate_door_R', 'flower_stall'):
    print('  包圍盒', n, wbb(n))

if do_prev:
    out = os.path.join(ROOT, 'preview'); os.makedirs(out, exist_ok=True)
    w = bpy.data.worlds.new('pw'); w.use_nodes = True; sc.world = w
    bg = next(n for n in w.node_tree.nodes if n.type == 'BACKGROUND')
    sky = w.node_tree.nodes.new('ShaderNodeTexSky')
    try:
        sky.sky_type = 'NISHITA'; sky.sun_elevation = math.radians(38); sky.sun_rotation = math.radians(200)
        sky.sun_disc = False
    except Exception:
        pass
    w.node_tree.links.new(sky.outputs['Color'], bg.inputs['Color'])
    bg.inputs['Strength'].default_value = 0.35
    ld = bpy.data.lights.new('sun', 'SUN'); ld.energy = 4.0; ld.angle = math.radians(2); ld.color = (1.0, 0.93, 0.82)
    sun = bpy.data.objects.new('sun', ld); sc.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(52), 0, math.radians(200))
    cd = bpy.data.cameras.new('cam'); cd.clip_end = 600
    cam = bpy.data.objects.new('cam', cd); sc.collection.objects.link(cam); sc.camera = cam
    r = sc.render
    for eng in ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE'):
        try:
            r.engine = eng; break
        except TypeError:
            pass
    try:
        sc.eevee.taa_render_samples = 12
        sc.eevee.use_shadows = True
    except Exception:
        pass
    try:
        sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Medium High Contrast'
    except Exception:
        pass
    r.resolution_x, r.resolution_y = 640, 480; r.resolution_percentage = 100
    r.image_settings.file_format = 'PNG'
    # (名稱, 相機 three 座標, 目標 three 座標, 焦距)
    shots = [
        ('01_street_to_gate', (-14, 1.7, 0.4), (190, 3.0, 0.4), 24),
        ('02_bakery', (0.5, 1.7, 4.0), (0.0, 2.6, -4.5), 22),
        ('03_flower_stairs', (41.0, 1.8, 2.6), (40.8, 0.8, -4.2), 22),
        ('04_crafter', (80, 1.6, 2.2), (80, 1.5, -6.0), 24),
        ('05_lane_log', (112.5, 1.8, 3.6), (120, 0.6, 0.4), 26),
        ('06_cottage_window', (160.9, 1.55, -3.0), (160.8, 1.35, -7.5), 28),
        ('07_gate', (170, 2.0, 0.4), (190, 5.0, 0.4), 24),
        ('08_overview', (20, 22, 0.4), (90, 0, 0.4), 24),
        ('09_oven', (3.2, 1.6, -0.8), (0.9, 0.8, -3.3), 30),
    ]
    for name, c, t, lens in shots:
        if only and name not in only:
            continue
        cd.lens = lens
        cam.location = Vector((c[0], -c[2], c[1]))
        d = Vector((t[0], -t[2], t[1])) - cam.location
        cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
        r.filepath = os.path.join(out, name + '.png')
        bpy.ops.render.render(write_still=True)
        print('預覽', r.filepath)
