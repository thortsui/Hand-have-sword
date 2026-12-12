exec(open(r"C:\Users\ethan\AppData\Local\Temp\claude\s\102817539298\scratchpad\bmon.py", encoding="utf8").read())
# 殭屍鼴鼠：高約 1 m、原點在腳底、公尺；-Y 朝前。紫灰腐皮、縫線、露出的肋骨、巨大鏟形爪、小眼發綠光；土堆（mound）在遊戲裡鑽地時才顯示
sc = scene_for('mole'); sc.world = bpy.data.worlds.get('mon_world')
l = bpy.data.lights.get('km') or bpy.data.lights.new('km', 'SUN'); l.energy = 3.5; o = bpy.data.objects.new('key', l); sc.collection.objects.link(o); o.rotation_euler = (math.radians(50), math.radians(15), math.radians(-35))
root = empty('mole')
m_skin = ramp_mat('ml_skin', [(0.0, (0.2, 0.18, 0.22)), (0.5, (0.3, 0.28, 0.33)), (0.8, (0.36, 0.33, 0.38)), (1.0, (0.4, 0.37, 0.42))], scale=4, rough=0.9, mix2=(9, [(0.0, (0.55, 0.62, 0.45)), (0.35, (1, 1, 1))]))
m_bone = ramp_mat('ml_bone', [(0.0, (0.45, 0.4, 0.3)), (1.0, (0.82, 0.78, 0.66))], scale=14, rough=0.7)
m_claw = ramp_mat('ml_claw', [(0.0, (0.04, 0.035, 0.03)), (1.0, (0.18, 0.15, 0.12))], scale=12, rough=0.4)
m_eye = ramp_mat('ml_eye', [(0.0, (0.5, 1.0, 0.3)), (1.0, (0.85, 1.0, 0.6))], scale=3, rough=0.1, emit=((0.5, 1.0, 0.25), 6))
m_dirt = ramp_mat('ml_dirt', [(0.0, (0.08, 0.06, 0.04)), (0.6, (0.2, 0.15, 0.1)), (1.0, (0.3, 0.24, 0.17))], scale=12, detail=8, rough=0.95)
m_stitch = ramp_mat('ml_st', [(0.0, (0.1, 0.06, 0.05)), (1.0, (0.2, 0.12, 0.08))], scale=10, rough=0.8)
wr = tex('ml_wr', 'STUCCI', 0.04); lump = tex('ml_lump', 'CLOUDS', 0.12)
body = empty('body', root, loc=(0, 0, 0.46)); body.rotation_euler = (0.22, 0, 0)   # 駝背前傾
tor = prim('sphere', 'torso', body, loc=(0, 0.02, 0), scale=(0.36, 0.34, 0.46), u=28, v=20); set_mat(tor, m_skin)
deform(tor, lambda v: Vector((v.x * (1 + 0.15 * max(0, -v.z / 0.46)), v.y * (1 + 0.2 * max(0, -v.z / 0.46)), v.z)))
sculpt(tor, 2, [(lump, 0.04, 0.5), (wr, 0.012, 0.5)])
# 肋骨從破皮裡露出來（右側）
for k in range(4):
    rb = prim('cyl', 'rib%d' % k, body, loc=(0.31, -0.14, 0.14 - k * 0.09), rot=(0, 0.3, -0.4), scale=(0.022, 0.022, 0.14), seg=8); set_mat(rb, m_bone)
# 縫線
for k in range(7):
    st = prim('cube', 'stitch%d' % k, body, loc=(-0.08 + 0.02 * math.sin(k), -0.33, 0.25 - k * 0.07), rot=(0, 0.2, 0), scale=(0.035, 0.006, 0.006)); set_mat(st, m_stitch)
head = empty('head', body, loc=(0, -0.2, 0.36))
hd = prim('sphere', 'skull', head, loc=(0, -0.05, 0), scale=(0.2, 0.24, 0.17), u=24, v=16); set_mat(hd, m_skin); sculpt(hd, 2, [(wr, 0.01, 0.5)])
deform(hd, lambda v: Vector((v.x * (1 - 0.45 * max(0, -v.y / 0.24)), v.y - 0.08 * max(0, -v.y / 0.24) ** 2, v.z * (1 - 0.35 * max(0, -v.y / 0.24)))))
snout = prim('sphere', 'snout', head, loc=(0, -0.3, -0.03), scale=(0.06, 0.05, 0.05), u=16, v=10); set_mat(snout, bpy.data.materials.get('ml_nose') or ramp_mat('ml_nose', [(0.0, (0.35, 0.18, 0.2)), (1.0, (0.55, 0.3, 0.32))], scale=10, rough=0.4))
jaw = empty('jaw', head, loc=(0, -0.12, -0.09))
jm = prim('sphere', 'jawm', jaw, loc=(0, -0.08, -0.01), scale=(0.11, 0.13, 0.045), u=16, v=10); set_mat(jm, m_skin)
for k in range(6):
    tooth = prim('cone', 'tooth%d' % k, jaw, loc=((k - 2.5) * 0.025, -0.14 + abs(k - 2.5) * 0.015, 0.02), scale=(0.008, 0.008, 0.025), offset=(0, 0, 0.025), seg=6); set_mat(tooth, m_bone)
for s, nm in ((-1, 'l'), (1, 'r')):
    eye = prim('sphere', 'eye_' + nm, head, loc=(s * 0.08, -0.17, 0.06), scale=(0.018, 0.015, 0.016), u=10, v=8); set_mat(eye, m_eye)
    arm = empty('arm_' + nm, body, loc=(s * 0.3, -0.12, 0.12))
    ua = prim('sphere', 'upper_' + nm, arm, loc=(s * 0.07, -0.05, -0.1), rot=(0.5, 0, s * 0.4), scale=(0.09, 0.09, 0.17), u=16, v=12); set_mat(ua, m_skin); sculpt(ua, 2, [(wr, 0.008, 0.5)])
    paw = empty('paw_' + nm, arm, loc=(s * 0.14, -0.2, -0.26))
    pm = prim('sphere', 'palm_' + nm, paw, loc=(0, 0, 0), scale=(0.11, 0.06, 0.11), u=16, v=12); set_mat(pm, m_skin)
    for c in range(3):   # 3 根長骨爪（剪影招牌）
        cl = prim('cone', 'claw_%s%d' % (nm, c), paw, loc=((c - 1) * 0.06, -0.07, -0.02), rot=(math.radians(120), 0, (c - 1) * 0.15), scale=(0.03, 0.014, 0.32), offset=(0, 0, 0.32), seg=4); set_mat(cl, m_bone)
    leg = empty('leg_' + nm, body, loc=(s * 0.18, 0.05, -0.32))
    lm = prim('sphere', 'thigh_' + nm, leg, loc=(0, 0, -0.06), scale=(0.1, 0.12, 0.1), u=14, v=10); set_mat(lm, m_skin)
    ft = prim('sphere', 'foot_' + nm, leg, loc=(0, -0.06, -0.15), scale=(0.08, 0.13, 0.035), u=14, v=10); set_mat(ft, m_skin)
# 土堆（鑽地時顯示，遊戲裡控制）
mound = prim('sphere', 'mound', root, loc=(0, 0, 0), scale=(0.6, 0.6, 0.22), u=28, v=14); set_mat(mound, m_dirt)
deform(mound, lambda v: Vector((v.x, v.y, max(-0.02, v.z))))
sculpt(mound, 2, [(tex('ml_clod', 'VORONOI', 0.06), 0.06, 0.3), (lump, 0.03, 0.5)])
for k in range(8):
    a = k / 8 * math.tau + random.random(); r = random.uniform(0.45, 0.75)
    c = prim('ico', 'clod%d' % k, mound, loc=(math.cos(a) * r, math.sin(a) * r, 0.03), scale=(0.06, 0.05, 0.04), sub=1); set_mat(c, m_dirt)
