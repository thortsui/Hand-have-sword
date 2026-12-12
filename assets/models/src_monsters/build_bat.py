exec(open(r"C:\Users\ethan\AppData\Local\Temp\claude\s\102817539298\scratchpad\bmon.py", encoding="utf8").read())
# 蝙蝠（舊模型單位：原點＝身體中心、翼展約 ±2.3、耳尖約 1.0；-Y 朝前）
sc = scene_for('bat'); sc.world = bpy.data.worlds.get('mon_world')
l = bpy.data.lights.get('kb') or bpy.data.lights.new('kb', 'SUN'); l.energy = 3.5; o = bpy.data.objects.new('key', l); sc.collection.objects.link(o); o.rotation_euler = (math.radians(50), math.radians(15), math.radians(-35))
root = empty('bat')
m_fur = ramp_mat('bt_fur', [(0.0, (0.02, 0.015, 0.03)), (0.5, (0.09, 0.06, 0.11)), (1.0, (0.2, 0.14, 0.22))], scale=60, detail=10, rough=0.95)
m_chest = ramp_mat('bt_chest', [(0.0, (0.16, 0.11, 0.15)), (1.0, (0.34, 0.26, 0.29))], scale=50, detail=10, rough=0.95)
m_mem = ramp_mat('bt_mem', [(0.0, (0.05, 0.02, 0.04)), (0.45, (0.13, 0.05, 0.08)), (0.8, (0.26, 0.1, 0.13)), (1.0, (0.4, 0.16, 0.18))], scale=7, kind='voronoi', rough=0.55, mix2=(30, [(0.0, (0.7, 0.6, 0.65)), (0.7, (1, 1, 1))]))
m_skin = ramp_mat('bt_skin', [(0.0, (0.08, 0.04, 0.06)), (1.0, (0.22, 0.12, 0.14))], scale=20, rough=0.55)
m_eye = ramp_mat('bt_eye', [(0.0, (1, 0.1, 0.05)), (1.0, (1, 0.45, 0.15))], scale=3, rough=0.1, emit=((1, 0.15, 0.05), 6))
m_tooth = ramp_mat('bt_tooth', [(0.0, (0.85, 0.82, 0.72)), (1.0, (0.95, 0.93, 0.86))], scale=10, rough=0.3)
furT = tex('bt_furT', 'STUCCI', 0.03)
body = prim('sphere', 'body', root, loc=(0, 0, 0), scale=(0.42, 0.38, 0.5), u=28, v=20); set_mat(body, m_fur); sculpt(body, 2, [(furT, 0.05, 0.5)])
deform(body, lambda v: Vector((v.x * (1 - 0.25 * max(0, -v.z / 0.5)), v.y, v.z)))
chest = prim('sphere', 'chest', body, loc=(0, -0.2, -0.02), scale=(0.3, 0.16, 0.38), u=20, v=14); set_mat(chest, m_chest); sculpt(chest, 2, [(furT, 0.03, 0.5)])
collar = prim('torus' if False else 'sphere', 'collar', body, loc=(0, -0.02, 0.36), scale=(0.46, 0.4, 0.16), u=24, v=12); set_mat(collar, m_fur); sculpt(collar, 2, [(tex('bt_coll', 'STUCCI', 0.02), 0.07, 0.5)])
head = prim('sphere', 'head', body, loc=(0, -0.18, 0.52), scale=(0.3, 0.27, 0.25), u=24, v=16); set_mat(head, m_fur); sculpt(head, 2, [(furT, 0.03, 0.5)])
nose = prim('sphere', 'nose', head, loc=(0, -0.25, -0.05), scale=(0.1, 0.07, 0.08), u=16, v=10); set_mat(nose, m_skin); sculpt(nose, 1)
for s, nm in ((-1, 'l'), (1, 'r')):
    ear = prim('cone', 'ear_' + nm, head, loc=(s * 0.16, 0.0, 0.18), rot=(0.25, s * -0.3, s * -0.35), scale=(0.13, 0.05, 0.27), offset=(0, 0, 0.27), seg=16); set_mat(ear, m_skin); sculpt(ear, 1)
    eye = prim('sphere', 'eye_' + nm, head, loc=(s * 0.11, -0.22, 0.06), scale=(0.045, 0.03, 0.04), u=12, v=8); set_mat(eye, m_eye)
    fang = prim('cone', 'fang_' + nm, head, loc=(s * 0.05, -0.27, -0.12), rot=(math.pi, 0, 0), scale=(0.018, 0.018, 0.06), offset=(0, 0, 0.06), seg=8); set_mat(fang, m_tooth)
    foot = prim('cone', 'foot_' + nm, body, loc=(s * 0.15, 0.05, -0.5), rot=(math.pi, 0, 0), scale=(0.06, 0.06, 0.12), offset=(0, 0, 0.12), seg=10); set_mat(foot, m_skin)
    # 翅膀：內段（肩→腕）、外段（腕→翼尖）各一個樞紐；皮膜是連續的一片（後緣扇形凹進去），骨頭是細長的指骨
    wi = empty('wing_' + nm, body, loc=(s * 0.33, 0.0, 0.25))
    wo = empty('wingtip_' + nm, wi, loc=(s * 0.95, 0.04, 0.12))
    def membrane(name, parent, outline, mat, bulge=0.06):
        # outline：XZ 平面上的點（順時針），做成三角扇＋中間往後鼓一點（兜風）
        bm = bmesh.new(); cx = sum(p[0] for p in outline) / len(outline); cz = sum(p[1] for p in outline) / len(outline)
        c = bm.verts.new((cx, bulge, cz)); vs = [bm.verts.new((x, 0.0, z)) for x, z in outline]
        for i in range(len(vs)): bm.faces.new((c, vs[i], vs[(i + 1) % len(vs)]))
        bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=3, use_grid_fill=True)
        o = mesh_from_bm(name, bm, parent); set_mat(o, mat)
        so = o.modifiers.new('sol', 'SOLIDIFY'); so.thickness = 0.014; so.offset = 0
        d = o.modifiers.new('vein', 'DISPLACE'); d.texture = tex('bt_vein', 'VORONOI', 0.1); d.strength = 0.008; d.direction = 'Y'
        return o
    # 後緣：在三根指骨之間凹進去
    membrane('mem_in_' + nm, wi, [(0, 0.06), (s * 0.95, 0.12), (s * 0.85, -0.38), (s * 0.55, -0.28), (s * 0.3, -0.42), (0, -0.55)], m_mem)
    membrane('mem_out_' + nm, wo, [(0, 0), (s * 0.95, 0.3), (s * 1.3, -0.1), (s * 1.0, -0.2), (s * 0.85, -0.55), (s * 0.5, -0.36), (s * 0.15, -0.6), (-s * 0.1, -0.5)], m_mem)
    bone = prim('cyl', 'arm_' + nm, wi, loc=(s * 0.48, 0.0, 0.09), rot=(0, s * math.atan2(0.95, 0.06) - 0, 0), scale=(0.035, 0.035, 0.48), seg=10); bone.rotation_euler = (0, math.pi / 2, 0); set_mat(bone, m_skin)
    for k, (dx, dz) in enumerate(((0.95, 0.3), (1.3, -0.1), (0.85, -0.55), (0.15, -0.6))):
        L = math.hypot(dx, dz); f = prim('cyl', 'finger%d_%s' % (k, nm), wo, loc=(s * dx / 2, 0.0, dz / 2), rot=(0, math.atan2(s * dx, dz), 0), scale=(0.02, 0.02, L / 2), r2=0.35, seg=8); set_mat(f, m_skin)
    claw = prim('cone', 'thumb_' + nm, wo, loc=(0, -0.02, 0.05), rot=(-0.6, 0, 0), scale=(0.02, 0.02, 0.07), offset=(0, 0, 0.07), seg=8); set_mat(claw, m_tooth)
