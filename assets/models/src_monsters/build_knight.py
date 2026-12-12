exec(open(r"C:\Users\ethan\AppData\Local\Temp\claude\s\102817539298\scratchpad\bmon.py", encoding="utf8").read())
# 暗影騎士：2 公尺高、原點在腳底、公尺；-Y 朝前。破舊黑鐵板甲＋鎖子甲＋破披風；左手盾、右手長劍；頭盔一字視縫發紫光；頭上的紫火在遊戲裡用 shader 加（flame_ 空物件）
sc = scene_for('knight'); sc.world = bpy.data.worlds.get('mon_world')
l = bpy.data.lights.get('kk') or bpy.data.lights.new('kk', 'SUN'); l.energy = 3.5; o = bpy.data.objects.new('key', l); sc.collection.objects.link(o); o.rotation_euler = (math.radians(50), math.radians(15), math.radians(-35))
root = empty('knight')
m_iron = ramp_mat('kn_iron', [(0.0, (0.02, 0.02, 0.025)), (0.5, (0.07, 0.07, 0.08)), (0.8, (0.16, 0.16, 0.18)), (1.0, (0.3, 0.29, 0.3))], scale=9, rough=0.45, metal=0.9, mix2=(40, [(0.0, (0.55, 0.42, 0.35)), (0.55, (1, 1, 1))]))
m_chain = ramp_mat('kn_chain', [(0.0, (0.03, 0.03, 0.035)), (1.0, (0.2, 0.2, 0.22))], scale=180, kind='voronoi', rough=0.5, metal=0.8)
m_cloth = ramp_mat('kn_cloth', [(0.0, (0.01, 0.01, 0.012)), (0.6, (0.05, 0.04, 0.06)), (1.0, (0.1, 0.08, 0.11))], scale=25, detail=8, rough=0.95)
m_leather = ramp_mat('kn_leather', [(0.0, (0.02, 0.015, 0.012)), (1.0, (0.08, 0.06, 0.05))], scale=30, rough=0.7)
m_glow = ramp_mat('kn_glow', [(0.0, (0.55, 0.2, 1.0)), (1.0, (0.8, 0.5, 1.0))], scale=3, rough=0.2, emit=((0.6, 0.25, 1.0), 5))
m_blade = ramp_mat('kn_blade', [(0.0, (0.25, 0.25, 0.28)), (1.0, (0.55, 0.55, 0.6))], scale=20, rough=0.25, metal=1.0)
dent = tex('kn_dent', 'CLOUDS', 0.06); scratch = tex('kn_scr', 'STUCCI', 0.015)
def plate(name, parent, kind, loc, scale, rot=(0, 0, 0), mat=None, sub=2, d=0.006, **kw):
    # 盔甲要硬邊：倒角（邊緣一圈小圓角）＋簡單細分（只加密、不圓化）＋凹痕刮痕位移
    o = prim(kind, name, parent, loc=loc, rot=rot, scale=scale, **kw); set_mat(o, mat or m_iron)
    if kind in ('sphere',):
        sculpt(o, 1, [])
    else:
        b = o.modifiers.new('bev', 'BEVEL'); b.width = 0.012; b.segments = 3; b.limit_method = 'ANGLE'
    m = o.modifiers.new('sub', 'SUBSURF'); m.subdivision_type = 'SIMPLE'; m.levels = 2; m.render_levels = 2
    for i, (t, st) in enumerate(((dent, d), (scratch, d * 0.35))):
        dd = o.modifiers.new('d%d' % i, 'DISPLACE'); dd.texture = t; dd.strength = st; dd.mid_level = 0.5
    for p in o.data.polygons: p.use_smooth = kind in ('sphere', 'cyl')
    return o
pelvis = empty('pelvis', root, loc=(0, 0, 1.0))
torso = empty('body', pelvis, loc=(0, 0, 0.05))
chest = plate('chest', torso, 'sphere', (0, -0.02, 0.38), (0.27, 0.17, 0.3), u=24, v=16)
deform(chest, lambda v: Vector((v.x * (1 - 0.25 * max(0, -v.z / 0.3)), v.y * (1 + 0.3 * max(0, -v.y / 0.17)), v.z)))
plate('waist', torso, 'cyl', (0, 0, 0.06), (0.2, 0.15, 0.12), r2=1.15, seg=20, mat=m_chain)
plate('belt', torso, 'cyl', (0, 0, -0.04), (0.215, 0.16, 0.035), seg=20, mat=m_leather)
skirt = plate('skirt', pelvis, 'cyl', (0, 0, -0.18), (0.24, 0.18, 0.17), r2=0.85, seg=20, mat=m_chain); deform(skirt, lambda v: Vector((v.x * (1 + 0.25 * max(0, -v.z / 0.17)), v.y * (1 + 0.25 * max(0, -v.z / 0.17)), v.z)))
for s, nm in ((-1, 'l'), (1, 'r')):
    plate('tasset_' + nm, pelvis, 'cube', (s * 0.16, -0.08, -0.12), (0.09, 0.025, 0.12), rot=(0.15, 0, s * 0.2))
# 頭盔：桶狀＋圓頂＋一字視縫
head = empty('head', torso, loc=(0, -0.02, 0.78))
helm = plate('helm', head, 'cyl', (0, 0, 0.0), (0.13, 0.14, 0.15), seg=24)
plate('helmtop', head, 'sphere', (0, 0, 0.13), (0.13, 0.14, 0.09), u=24, v=12)
crest = plate('crest', head, 'cube', (0, 0.02, 0.2), (0.012, 0.13, 0.05))
visor = prim('cube', 'visor', head, loc=(0, -0.14, 0.03), scale=(0.1, 0.012, 0.012)); set_mat(visor, m_glow)
empty('flame_head', head, loc=(0, 0.02, 0.25))
# 肩甲（三層）、手臂、手
for s, nm in ((-1, 'l'), (1, 'r')):
    arm = empty('arm_' + nm, torso, loc=(s * 0.3, -0.02, 0.58))
    for k in range(3):
        plate('pauldron%d_%s' % (k, nm), arm, 'sphere', (s * (0.04 + k * 0.015), 0, 0.03 - k * 0.07), (0.15 - k * 0.015, 0.14 - k * 0.012, 0.08), u=20, v=10)
    plate('upperarm_' + nm, arm, 'cyl', (s * 0.04, 0, -0.2), (0.06, 0.06, 0.15), seg=12, mat=m_chain)
    fore = empty('fore_' + nm, arm, loc=(s * 0.04, 0, -0.36))
    plate('vambrace_' + nm, fore, 'cyl', (0, -0.04, -0.14), (0.065, 0.065, 0.15), r2=0.85, seg=14, rot=(0.25, 0, 0))
    plate('gauntlet_' + nm, fore, 'sphere', (0, -0.1, -0.3), (0.06, 0.07, 0.07), u=14, v=10)
    leg = empty('leg_' + nm, pelvis, loc=(s * 0.12, 0, -0.08))
    plate('thigh_' + nm, leg, 'cyl', (0, 0, -0.22), (0.09, 0.09, 0.2), r2=0.85, seg=14, mat=m_chain)
    plate('knee_' + nm, leg, 'sphere', (0, -0.07, -0.44), (0.07, 0.05, 0.07), u=14, v=10)
    shin = empty('shin_' + nm, leg, loc=(0, 0, -0.46))
    plate('greave_' + nm, shin, 'cyl', (0, 0, -0.22), (0.075, 0.08, 0.2), r2=0.85, seg=14)
    plate('boot_' + nm, shin, 'cube', (0, -0.05, -0.47), (0.07, 0.13, 0.05))
# 盾（左手）：鳶形盾＋紫色紋章
fl = bpy.data.objects['fore_l']
shield = empty('shield', fl, loc=(-0.02, -0.14, -0.22))
sb = prim('cube', 'shieldplate', shield, loc=(0, 0, 0), scale=(0.24, 0.025, 0.34)); set_mat(sb, m_iron)
deform(sb, lambda v: Vector((v.x * (1 - 0.75 * max(0, -v.z / 0.34) ** 1.6), v.y - 0.06 * (1 - (v.x / 0.24) ** 2), v.z)))
b = sb.modifiers.new('bev', 'BEVEL'); b.width = 0.01; b.segments = 3
m = sb.modifiers.new('sub', 'SUBSURF'); m.subdivision_type = 'SIMPLE'; m.levels = 2
dd = sb.modifiers.new('d0', 'DISPLACE'); dd.texture = dent; dd.strength = 0.006
rim = prim('cube', 'shieldrune', shield, loc=(0, -0.08, 0.05), scale=(0.02, 0.01, 0.16)); set_mat(rim, m_glow)
rim2 = prim('cube', 'shieldrune2', shield, loc=(0, -0.08, 0.1), scale=(0.11, 0.01, 0.02)); set_mat(rim2, m_glow)
# 劍（右手）：長劍、護手、刃上紫色符文
fr = bpy.data.objects['fore_r']
sword = empty('sword', fr, loc=(0, -0.1, -0.3))
blade = prim('cube', 'blade', sword, loc=(0, 0, 0.62), scale=(0.035, 0.008, 0.55)); set_mat(blade, m_blade)
deform(blade, lambda v: Vector((v.x * (1 - 0.85 * max(0, (v.z - 0.35) / 0.2)), v.y * (1 - abs(v.x) / 0.04 * 0.6), v.z)))
sculpt(blade, 1, [(scratch, 0.002, 0.5)])
fuller = prim('cube', 'fuller', sword, loc=(0, -0.009, 0.5), scale=(0.006, 0.002, 0.38)); set_mat(fuller, m_glow)
guard = prim('cube', 'guard', sword, loc=(0, 0, 0.06), scale=(0.13, 0.025, 0.02)); set_mat(guard, m_iron)
grip = prim('cyl', 'grip', sword, loc=(0, 0, -0.04), scale=(0.018, 0.018, 0.08), seg=10); set_mat(grip, m_leather)
prim('sphere', 'pommel', sword, loc=(0, 0, -0.14), scale=(0.03, 0.03, 0.03), u=12, v=8).data.materials.append(m_iron)
sword.rotation_euler = (math.radians(-160), 0, 0)
# 破披風
bm = bmesh.new(); W, H, NX, NZ = 0.5, 1.15, 10, 14
vs = [[bm.verts.new(((i / NX - 0.5) * W * (1 + 0.5 * j / NZ), 0.0, -j / NZ * H)) for i in range(NX + 1)] for j in range(NZ + 1)]
for j in range(NZ):
    for i in range(NX):
        if j == NZ - 1 and random.random() < 0.35: continue   # 下襬破洞
        bm.faces.new((vs[j][i], vs[j][i + 1], vs[j + 1][i + 1], vs[j + 1][i]))
cape = mesh_from_bm('cape', bm, torso, loc=(0, 0.17, 0.62))
deform(cape, lambda v: Vector((v.x, v.y + 0.05 * math.sin(v.x * 18) + 0.15 * (-v.z), v.z)))
set_mat(cape, m_cloth); so = cape.modifiers.new('sol', 'SOLIDIFY'); so.thickness = 0.01; sculpt(cape, 1, [(tex('kn_cl', 'CLOUDS', 0.05), 0.02, 0.5)])
