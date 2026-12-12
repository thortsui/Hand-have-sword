exec(open(r"C:\Users\ethan\AppData\Local\Temp\claude\s\102817539298\scratchpad\bmon.py", encoding="utf8").read())
# 治療精靈：身高約 0.6 m、腳底離地 1.2 m（原點在正下方地面）、公尺；-Y 朝前。蒼白皮膚、銀白長髮、金色葉狀長袍、四片半透明蜻蜓翅（wingf_*／wingb_*，遊戲裡設成半透明虹彩）、右手法杖頂端發光球（orb）
sc = scene_for('fairy'); sc.world = bpy.data.worlds.get('mon_world')
l = bpy.data.lights.get('kf') or bpy.data.lights.new('kf', 'SUN'); l.energy = 3.5; o = bpy.data.objects.new('key', l); sc.collection.objects.link(o); o.rotation_euler = (math.radians(50), math.radians(15), math.radians(-35))
root = empty('fairy')
m_skin = ramp_mat('fy_skin', [(0.0, (0.2, 0.15, 0.25)), (1.0, (0.29, 0.23, 0.35))], scale=8, rough=0.8)
m_hair = ramp_mat('fy_hair', [(0.0, (0.1, 0.08, 0.12)), (1.0, (0.18, 0.15, 0.2))], scale=30, detail=4, rough=0.8)
m_robe = ramp_mat('fy_robe', [(0.0, (0.12, 0.1, 0.14)), (0.6, (0.2, 0.17, 0.22)), (1.0, (0.26, 0.23, 0.28))], scale=12, detail=6, rough=0.9)
m_wing = ramp_mat('fy_wing', [(0.0, (0.35, 0.36, 0.38)), (1.0, (0.55, 0.56, 0.58))], scale=14, kind='voronoi', rough=0.4)
m_wood = ramp_mat('fy_wood', [(0.0, (0.12, 0.08, 0.04)), (1.0, (0.35, 0.24, 0.12))], scale=30, rough=0.6)
m_orb = ramp_mat('fy_orb', [(0.0, (0.62, 0.9, 0.7)), (1.0, (0.85, 0.98, 0.88))], scale=3, rough=0.1, emit=((0.72, 0.94, 0.75), 6))
m_eye = ramp_mat('fy_eye', [(0.0, (0.85, 0.85, 0.8)), (1.0, (0.95, 0.95, 0.9))], scale=3, rough=0.1, emit=((0.9, 0.95, 0.9), 3))
body = empty('body', root, loc=(0, 0, 1.45))
torso = prim('sphere', 'torso', body, loc=(0, 0, 0.1), scale=(0.045, 0.034, 0.085), u=20, v=14); set_mat(torso, m_robe); sculpt(torso, 1)
# 長袍：往下展開的葉片裙（一片片）
for k in range(10):
    a = k / 10 * math.tau
    lf = prim('sphere', 'leaf%d' % k, body, loc=(math.sin(a) * 0.06, math.cos(a) * 0.045, -0.1), rot=(math.cos(a) * 0.35, -math.sin(a) * 0.35, 0), scale=(0.04, 0.012, 0.16), u=12, v=10); set_mat(lf, m_robe)
    deform(lf, lambda v: Vector((v.x * (1 - 0.6 * max(0, -v.z / 0.16)), v.y, v.z)))
head = empty('head', body, loc=(0, 0, 0.26))
hd = prim('sphere', 'face', head, loc=(0, 0, 0), scale=(0.055, 0.06, 0.07), u=20, v=14); set_mat(hd, m_skin); sculpt(hd, 1)
hair = prim('sphere', 'hair', head, loc=(0, 0.015, 0.012), scale=(0.064, 0.065, 0.078), u=20, v=14); set_mat(hair, m_hair)
deform(hair, lambda v: Vector((v.x, v.y, v.z)) if v.y > -0.02 or v.z > 0.04 else Vector((v.x * 1.02, v.y * 0.3 + 0.01, v.z)))
for k in range(7):   # 長髮往後垂
    hs = prim('cone', 'lock%d' % k, head, loc=((k - 3) * 0.014, 0.05, 0.0), rot=(math.radians(160 + (k % 3) * 6), 0, (k - 3) * 0.05), scale=(0.014, 0.01, 0.18), offset=(0, 0, 0.18), seg=8); set_mat(hs, m_hair)
for s, nm in ((-1, 'l'), (1, 'r')):
    e = prim('sphere', 'eye_' + nm, head, loc=(s * 0.022, -0.052, 0.005), scale=(0.009, 0.005, 0.007), u=10, v=8); set_mat(e, m_eye)
    ear = prim('cone', 'ear_' + nm, head, loc=(s * 0.05, 0, 0.01), rot=(0, s * 1.2, 0), scale=(0.012, 0.006, 0.05), offset=(0, 0, 0.05), seg=8); set_mat(ear, m_skin)
    arm = empty('arm_' + nm, body, loc=(s * 0.07, 0, 0.15))
    a1 = prim('cyl', 'armm_' + nm, arm, loc=(s * 0.02, -0.01, -0.07), rot=(0.2, s * 0.3, 0), scale=(0.013, 0.013, 0.07), r2=0.8, seg=10); set_mat(a1, m_skin)
    for wn, z0, sz, ang in (('wingf_', 0.14, 0.24, 0.5), ('wingb_', 0.06, 0.17, -0.2)):   # 蜻蜓翅：細長、有翅脈
        w = empty(wn + nm, body, loc=(s * 0.03, 0.04, z0))
        bm = bmesh.new(); N = 14
        pts = [(s * (0.02 + sz * (i / N)), 0, 0.035 * math.sin(math.pi * i / N) * (1.4 if i < N / 2 else 1.0)) for i in range(N + 1)] + [(s * (0.02 + sz * (i / N)), 0, -0.028 * math.sin(math.pi * i / N)) for i in range(N - 1, 0, -1)]
        c = bm.verts.new((sum(p[0] for p in pts) / len(pts), 0, 0)); vs = [bm.verts.new(p) for p in pts]
        for i in range(len(vs)): bm.faces.new((c, vs[i], vs[(i + 1) % len(vs)]))
        wo = mesh_from_bm('wingm_' + wn + nm, bm, w, rot=(0, s * ang, 0)); set_mat(wo, m_wing)
        so = wo.modifiers.new('sol', 'SOLIDIFY'); so.thickness = 0.002
        sub = wo.modifiers.new('sub', 'SUBSURF'); sub.subdivision_type = 'SIMPLE'; sub.levels = 2
# 法杖（右手）：彎曲的樹枝杖，頂端金色光球
staff = empty('staff', bpy.data.objects[[o.name for o in sc.objects if o.name.startswith('arm_r')][0]], loc=(0.03, -0.03, -0.12))
st = prim('cyl', 'staffm', staff, loc=(0, 0, 0.1), scale=(0.007, 0.007, 0.26), r2=0.7, seg=8); set_mat(st, m_wood)
deform(st, lambda v: Vector((v.x + 0.01 * math.sin(v.z * 20), v.y, v.z)))
for k in range(3):
    br = prim('cone', 'twig%d' % k, staff, loc=(0, 0, 0.34), rot=(0.5 * math.cos(k * 2.1), 0.5 * math.sin(k * 2.1), 0), scale=(0.004, 0.004, 0.06), offset=(0, 0, 0.06), seg=6); set_mat(br, m_wood)
orb = prim('sphere', 'orb', staff, loc=(0, 0, 0.39), scale=(0.028, 0.028, 0.028), u=16, v=12); set_mat(orb, m_orb)
