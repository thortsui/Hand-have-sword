exec(open(r"C:\Users\ethan\AppData\Local\Temp\claude\s\102817539298\scratchpad\bmon.py", encoding="utf8").read())
# 冰晶刺蝟（低多邊形魂系）：暗石板色身體（#3A4250）、往後上方扇形的大冰刺（×1.5，有幾根朝前）、冰刺暗邊；公尺、原點腳底、-Y 朝前
sc = scene_for('icehog'); sc.world = bpy.data.worlds.get('mon_world')
l = bpy.data.lights.get('ki') or bpy.data.lights.new('ki', 'SUN'); l.energy = 3.5; o = bpy.data.objects.new('key', l); sc.collection.objects.link(o); o.rotation_euler = (math.radians(50), math.radians(15), math.radians(-35))
random.seed(7)
root = empty('icehog')
m_body = ramp_mat('ih2_body', [(0.0, (0.14, 0.15, 0.18)), (0.5, (0.2, 0.23, 0.28)), (1.0, (0.28, 0.31, 0.36))], scale=6, rough=0.9)
m_face = ramp_mat('ih2_face', [(0.0, (0.2, 0.2, 0.22)), (1.0, (0.3, 0.3, 0.32))], scale=6, rough=0.9)
m_skin = ramp_mat('ih2_skin', [(0.0, (0.05, 0.05, 0.06)), (1.0, (0.1, 0.1, 0.11))], scale=6, rough=0.7)
m_ice = ramp_mat('ih2_ice', [(0.0, (0.12, 0.29, 0.42)), (0.5, (0.5, 0.66, 0.75)), (1.0, (0.81, 0.9, 0.95))], scale=4, rough=0.2, emit=((0.35, 0.75, 1.0), 0.4))
m_eye = ramp_mat('ih2_eye', [(0.0, (0.55, 0.88, 1.0)), (1.0, (0.85, 0.97, 1.0))], scale=3, rough=0.1, emit=((0.6, 0.9, 1.0), 4.0))
body = prim('ico', 'body', root, loc=(0, 0, 0.18), scale=(0.19, 0.26, 0.16), sub=2)
deform(body, lambda v: Vector((v.x * (1 - 0.15 * max(0, -v.y / 0.26)), v.y, v.z + 0.04 * max(0, v.z / 0.16) ** 2 - 0.02 * max(0, -v.y / 0.26))))
set_mat(body, m_body)
head = prim('ico', 'head', body, loc=(0, -0.21, -0.03), scale=(0.09, 0.12, 0.08), sub=1); set_mat(head, m_face)
deform(head, lambda v: Vector((v.x * (1 - 0.5 * max(0, -v.y / 0.12)), v.y - 0.05 * max(0, -v.y / 0.12), v.z * (1 - 0.3 * max(0, -v.y / 0.12)))))
nose = prim('ico', 'nose', head, loc=(0, -0.13, -0.02), scale=(0.018, 0.016, 0.015), sub=1); set_mat(nose, m_skin)
for s, nm in ((-1, 'l'), (1, 'r')):
    e = prim('ico', 'eye_' + nm, head, loc=(s * 0.042, -0.07, 0.025), scale=(0.013, 0.01, 0.011), sub=1); set_mat(e, m_eye)
for i, (x, y) in enumerate([(-1, -1), (1, -1), (-1, 1), (1, 1)]):
    leg = empty('leg_%d' % i, body, loc=(x * 0.1, y * 0.12, -0.08))
    lg = prim('cyl', 'legm_%d' % i, leg, scale=(0.03, 0.03, 0.05), offset=(0, 0, -0.05), seg=5, r2=0.7); set_mat(lg, m_skin)
    for k in (-1, 0, 1):
        cl = prim('cone', 'claw_%d%d' % (i, k + 1), leg, loc=(k * 0.014, -0.03, -0.1), rot=(math.radians(100), 0, 0), scale=(0.006, 0.006, 0.03), offset=(0, 0, 0.03), seg=4); set_mat(cl, m_skin)
# 冰刺扇：往後上方，越靠中線越長；少數朝前（威脅）；斷一根（不對稱）
bm = bmesh.new()
for k in range(46):
    th = random.uniform(-0.6 * math.pi, 0.6 * math.pi); ph = random.uniform(0.0, 1.0)
    fwd = k < 5
    dirv = Vector((math.sin(th) * 0.75, (-0.5 if fwd else 0.45 + 0.6 * ph), math.cos(th) * 0.95 + 0.25)).normalized()
    base = Vector((0.16 * math.sin(th) * 0.9, (-0.05 if fwd else 0.02 + 0.16 * ph), 0.12 * math.cos(th) * 0.9 + 0.05))
    L = random.uniform(0.12, 0.3) * (1.2 if abs(th) < 0.7 else 0.85) * (0.6 if fwd else 1) * (0.45 if k == 20 else 1)
    r = L * random.uniform(0.1, 0.14); n = 5; q = dirv.to_track_quat('Z', 'Y')
    vs = [bm.verts.new(base + q @ Vector((math.cos(j / n * math.tau) * r, math.sin(j / n * math.tau) * r, 0))) for j in range(n)]
    tip = bm.verts.new(base + q @ Vector((0, 0, L)))
    for j in range(n): bm.faces.new((vs[j], vs[(j + 1) % n], tip))
spk = mesh_from_bm('spikes', bm, body); set_mat(spk, m_ice)
for p in spk.data.polygons: p.use_smooth = False
