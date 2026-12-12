exec(open(r"C:\Users\ethan\AppData\Local\Temp\claude\s\102817539298\scratchpad\bmon.py", encoding="utf8").read())
# 鏡面魔像 v2（批判者 #14）：瘦高黑曜石稜柱骨架（頭身約 1:7、高 2.5 m）、四肢一節節相連（每段重疊，不浮空）、胸／肩／大腿 8～10 片六角鏡片（冷灰，遊戲裡金屬反光）；公尺、原點腳底、-Y 朝前
sc = scene_for('mirror'); sc.world = bpy.data.worlds.get('mon_world')
l = bpy.data.lights.get('kr2') or bpy.data.lights.new('kr2', 'SUN'); l.energy = 3.5; o = bpy.data.objects.new('key', l); sc.collection.objects.link(o); o.rotation_euler = (math.radians(50), math.radians(15), math.radians(-35))
root = empty('mirror')
m_obs = ramp_mat('mr2_obs', [(0.0, (0.06, 0.06, 0.08)), (0.6, (0.1, 0.1, 0.13)), (1.0, (0.16, 0.16, 0.2))], scale=6, rough=0.4)
m_mir = ramp_mat('mr2_mir', [(0.0, (0.5, 0.55, 0.62)), (1.0, (0.66, 0.7, 0.78))], scale=3, rough=0.08, metal=1.0)
m_eye = ramp_mat('mr2_eye', [(0.0, (0.6, 0.8, 0.95)), (1.0, (0.85, 0.95, 1.0))], scale=3, rough=0.2, emit=((0.6, 0.85, 1.0), 4))
def prism(name, parent, a, b, r, sides=5, mat=None):
    """從 a 到 b 的稜柱（兩端略收），用來做骨架的每一節"""
    a = Vector(a); b = Vector(b); d = b - a; L = d.length
    o = prim('cyl', name, parent, loc=tuple(a), scale=(r, r, L / 2), offset=(0, 0, L / 2), seg=sides, r2=0.75)
    o.rotation_euler = d.to_track_quat('Z', 'Y').to_euler(); set_mat(o, mat or m_obs)
    for p in o.data.polygons: p.use_smooth = False
    return o
def lens(name, parent, loc, w, h, rot=(0, 0, 0)):
    bm = bmesh.new(); pts = [(math.cos(a) * w, math.sin(a) * h) for a in [i / 6 * math.tau + math.pi / 6 for i in range(6)]]
    vs = [bm.verts.new((x, 0, z)) for x, z in pts]; f = bm.faces.new(vs)
    r = bmesh.ops.extrude_face_region(bm, geom=[f]); [setattr(v, 'co', v.co + Vector((0, 0.02, 0))) for v in r['geom'] if isinstance(v, bmesh.types.BMVert)]
    o = mesh_from_bm(name, bm, parent, loc, rot); set_mat(o, m_mir)
    for p in o.data.polygons: p.use_smooth = False
    return o
pelvis = empty('pelvis', root, loc=(0, 0, 1.12))
body = empty('body', pelvis, loc=(0, 0, 0.0))
prism('spine', body, (0, 0.02, 0.0), (0, 0.02, 0.86), 0.12, 6)
prism('chestframe', body, (0, 0.03, 0.42), (0, 0.03, 0.82), 0.24, 6)
prism('ribL', body, (-0.05, -0.02, 0.5), (-0.26, -0.02, 0.74), 0.045, 4); prism('ribR', body, (0.05, -0.02, 0.5), (0.26, -0.02, 0.74), 0.045, 4)
prism('hips', pelvis, (-0.17, 0, 0.0), (0.17, 0, 0.0), 0.1, 5)
lens('mirror_chest', body, (0, -0.22, 0.64), 0.16, 0.17, rot=(0.08, 0, 0))
lens('mirror_belly', body, (0, -0.14, 0.26), 0.1, 0.09, rot=(-0.05, 0, 0))
head = empty('head', body, loc=(0, 0, 0.98))
prism('skull', head, (0, 0.02, -0.08), (0, 0.0, 0.2), 0.1, 5)
prism('jaw', head, (0, -0.06, -0.08), (0, -0.1, 0.02), 0.05, 4)
e = prim('cube', 'eye', head, loc=(0, -0.1, 0.07), scale=(0.06, 0.01, 0.012)); set_mat(e, m_eye)
for s, nm in ((-1, 'l'), (1, 'r')):
    arm = empty('arm_' + nm, body, loc=(s * 0.3, 0, 0.8))
    prism('shoulder_' + nm, arm, (0, 0, 0.04), (s * 0.08, 0, -0.06), 0.11, 5)
    lens('mirror_sh_' + nm, arm, (s * 0.1, -0.04, 0.06), 0.09, 0.08, rot=(0, s * -0.7, 0))
    prism('upper_' + nm, arm, (s * 0.06, 0, -0.04), (s * 0.1, 0, -0.5), 0.06, 5)
    fore = empty('fore_' + nm, arm, loc=(s * 0.1, 0, -0.5))
    prism('forearm_' + nm, fore, (0, 0, 0.03), (0, -0.04, -0.48), 0.07, 5)
    prism('fist_' + nm, fore, (0, -0.04, -0.44), (0, -0.07, -0.62), 0.085, 5)
    if s > 0: lens('mirror_arm_' + nm, fore, (s * 0.06, -0.06, -0.22), 0.06, 0.12, rot=(0, s * -0.6, 0))
    leg = empty('leg_' + nm, pelvis, loc=(s * 0.13, 0, -0.04))
    prism('thigh_' + nm, leg, (0, 0, 0.03), (s * 0.02, 0, -0.52), 0.08, 5)
    lens('mirror_th_' + nm, leg, (s * 0.02, -0.08, -0.24), 0.06, 0.1, rot=(0.05, 0, 0))
    shin = empty('shin_' + nm, leg, loc=(s * 0.02, 0, -0.52))
    prism('calf_' + nm, shin, (0, 0, 0.04), (0, 0.02, -0.5), 0.065, 5)
    prism('foot_' + nm, shin, (0, 0.05, -0.53), (0, -0.16, -0.56), 0.06, 4)
