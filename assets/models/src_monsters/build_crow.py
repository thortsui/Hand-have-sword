exec(open(r"C:\Users\ethan\AppData\Local\Temp\claude\s\102817539298\scratchpad\bmon.py", encoding="utf8").read())
# 骷髏烏鴉：翼展約 1 m、身體飛在 1.5 m（原點在腳底正下方的地面）、公尺；-Y 朝前。骨頭鳥：頭骨＋鳥喙、肋骨籠、黑色破羽毛翅膀、眼窩藍白鬼火
sc = scene_for('crow'); sc.world = bpy.data.worlds.get('mon_world')
l = bpy.data.lights.get('kc') or bpy.data.lights.new('kc', 'SUN'); l.energy = 3.5; o = bpy.data.objects.new('key', l); sc.collection.objects.link(o); o.rotation_euler = (math.radians(50), math.radians(15), math.radians(-35))
root = empty('crow')
m_bone = ramp_mat('cr_bone', [(0.0, (0.35, 0.3, 0.24)), (0.5, (0.72, 0.67, 0.56)), (1.0, (0.88, 0.85, 0.76))], scale=14, rough=0.75, mix2=(40, [(0.0, (0.55, 0.45, 0.35)), (0.6, (1, 1, 1))]))
m_feather = ramp_mat('cr_fe', [(0.0, (0.01, 0.01, 0.015)), (0.6, (0.04, 0.04, 0.06)), (1.0, (0.12, 0.12, 0.17))], scale=40, detail=6, rough=0.5)
m_eye = ramp_mat('cr_eye', [(0.0, (0.5, 0.85, 1.0)), (1.0, (0.85, 0.97, 1.0))], scale=3, rough=0.1, emit=((0.5, 0.85, 1.0), 6))
m_beak = ramp_mat('cr_beak', [(0.0, (0.06, 0.06, 0.07)), (1.0, (0.2, 0.2, 0.22))], scale=20, rough=0.35)
crack = tex('cr_crack', 'VORONOI', 0.03); crack.distance_metric = 'DISTANCE'
body = empty('body', root, loc=(0, 0, 1.5))
# 肋骨籠：脊椎＋一圈圈彎肋骨
spine = prim('cyl', 'spine', body, loc=(0, 0.02, 0.04), rot=(math.pi / 2, 0, 0), scale=(0.018, 0.018, 0.16), seg=8); set_mat(spine, m_bone); sculpt(spine, 1, [(crack, -0.003, 0.0)])
for k in range(6):
    y = -0.08 + k * 0.032; r = 0.075 * (1 - abs(k - 2) * 0.12)
    bm = bmesh.new(); bmesh.ops.create_circle(bm, segments=16, radius=1)
    rib = mesh_from_bm('rib%d' % k, bm, body, loc=(0, y, 0.0), rot=(math.pi / 2, 0, 0))
    rib.scale = (r, r * 1.2, 1); sk = rib.modifiers.new('skin', 'SKIN'); set_mat(rib, m_bone)
    for v in rib.data.skin_vertices[0].data: v.radius = (0.006, 0.006)
    # 下方開口
    bm2 = bmesh.new(); bm2.from_mesh(rib.data); [bm2.verts.remove(v) for v in list(bm2.verts) if v.co.y < -0.8]; bm2.to_mesh(rib.data); bm2.free()
skull = empty('head', body, loc=(0, -0.13, 0.07))
sk = prim('sphere', 'skull', skull, loc=(0, 0, 0), scale=(0.055, 0.065, 0.05), u=20, v=14); set_mat(sk, m_bone); sculpt(sk, 2, [(crack, -0.003, 0.0)])
beak = prim('cone', 'beak', skull, loc=(0, -0.05, -0.008), rot=(math.radians(-90 - 8), 0, 0), scale=(0.022, 0.016, 0.07), offset=(0, 0, 0.07), seg=12); set_mat(beak, m_beak); sculpt(beak, 1)
for s, nm in ((-1, 'l'), (1, 'r')):
    eye = prim('sphere', 'eye_' + nm, skull, loc=(s * 0.03, -0.035, 0.012), scale=(0.014, 0.012, 0.014), u=10, v=8); set_mat(eye, m_eye)
    w = empty('wing_' + nm, body, loc=(s * 0.05, -0.04, 0.05))
    hb = prim('cyl', 'wbone_' + nm, w, loc=(s * 0.2, 0, 0), rot=(0, math.pi / 2, 0), scale=(0.01, 0.01, 0.2), seg=8); set_mat(hb, m_bone)
    tip = empty('wingtip_' + nm, w, loc=(s * 0.4, 0, 0))
    hb2 = prim('cyl', 'wbone2_' + nm, tip, loc=(s * 0.12, 0, 0), rot=(0, math.pi / 2, 0), scale=(0.008, 0.008, 0.12), seg=8); set_mat(hb2, m_bone)
    # 破羽毛：一片片細長的羽毛卡片（有厚度）沿著翅骨排，有的缺一塊
    for par, x0, x1, n, L in ((w, 0.02, 0.38, 12, 0.17), (tip, 0.0, 0.25, 10, 0.24)):
        for j in range(n):
            if random.random() < 0.12: continue
            x = x0 + (x1 - x0) * j / max(1, n - 1); Lj = L * random.uniform(0.75, 1.05)
            f = prim('cube', 'fe_%s_%s_%d' % (par.name, nm, j), par, loc=(s * x, 0.03 + Lj / 2, -0.005), rot=(random.uniform(-0.08, 0.04), 0, s * (-0.1 - 0.5 * x / 0.4) + random.uniform(-0.06, 0.06)), scale=(0.03, Lj / 2, 0.004))
            deform(f, lambda v: Vector((v.x * (1 - 0.6 * max(0, (v.y) / (Lj / 2))), v.y, v.z + 0.01 * (v.y / Lj) ** 2)))
            set_mat(f, m_feather)
# 尾羽、腳爪
tail = empty('tail', body, loc=(0, 0.12, 0.0))
for j in range(5):
    f = prim('cube', 'tailf%d' % j, tail, loc=((j - 2) * 0.018, 0.08, 0), rot=(0, 0, (j - 2) * 0.12), scale=(0.016, 0.09, 0.004)); set_mat(f, m_feather)
for s, nm in ((-1, 'l'), (1, 'r')):
    leg = prim('cyl', 'leg_' + nm, body, loc=(s * 0.025, 0.0, -0.08), scale=(0.006, 0.006, 0.05), seg=6); set_mat(leg, m_beak)
    for k in range(3):
        c = prim('cone', 'claw_%s%d' % (nm, k), body, loc=(s * 0.025 + (k - 1) * 0.008, -0.01, -0.13), rot=(math.radians(110), 0, (k - 1) * 0.4), scale=(0.004, 0.004, 0.022), offset=(0, 0, 0.022), seg=6); set_mat(c, m_beak)
