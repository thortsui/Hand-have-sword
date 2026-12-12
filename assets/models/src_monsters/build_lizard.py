exec(open(r"C:\Users\ethan\AppData\Local\Temp\claude\s\102817539298\scratchpad\bmon.py", encoding="utf8").read())
# 火焰蜥蜴：身長約 2 m（含尾巴，尾巴往上捲）、高約 0.95 m、原點在腳底、公尺；-Y 朝前。黑曜石鱗片＋熔岩裂縫發光、背上一排岩刺、口中火（flame_mouth 空物件）
sc = scene_for('lizard'); sc.world = bpy.data.worlds.get('mon_world')
l = bpy.data.lights.get('kz') or bpy.data.lights.new('kz', 'SUN'); l.energy = 3.5; o = bpy.data.objects.new('key', l); sc.collection.objects.link(o); o.rotation_euler = (math.radians(50), math.radians(15), math.radians(-35))
root = empty('lizard')
m_scale = ramp_mat('lz_scale', [(0.0, (1.0, 0.35, 0.12)), (0.02, (0.6, 0.15, 0.04)), (0.045, (0.07, 0.055, 0.05)), (0.5, (0.09, 0.075, 0.065)), (1.0, (0.13, 0.11, 0.095))], scale=9, kind='voronoi', rough=0.6, emit=((1.0, 0.32, 0.05), 0.0))
# 熔岩裂縫：Voronoi 的「邊」發光（Distance to Edge）
nt = m_scale.node_tree; vor = [n for n in nt.nodes if n.type == 'TEX_VORONOI'][0]; vor.feature = 'DISTANCE_TO_EDGE'
bsdf = [n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'][0]; r2 = nt.nodes.new('ShaderNodeMapRange'); r2.inputs['From Min'].default_value = 0.0; r2.inputs['From Max'].default_value = 0.012; r2.inputs['To Min'].default_value = 3.0; r2.inputs['To Max'].default_value = 0.0
nt.links.new(vor.outputs['Distance'], r2.inputs['Value']); nt.links.new(r2.outputs['Result'], bsdf.inputs['Emission Strength'])
m_belly = ramp_mat('lz_belly', [(0.0, (0.16, 0.1, 0.08)), (1.0, (0.24, 0.15, 0.11))], scale=30, rough=0.8)
m_spike = ramp_mat('lz_spike', [(0.0, (0.03, 0.02, 0.02)), (1.0, (0.15, 0.08, 0.06))], scale=12, rough=0.4)
m_eye = ramp_mat('lz_eye', [(0.0, (1, 0.7, 0.1)), (1.0, (1, 0.95, 0.5))], scale=3, rough=0.1, emit=((1, 0.6, 0.1), 6))
bump = tex('lz_bump', 'VORONOI', 0.03)
def seg(name, parent, loc, scale, rot=(0, 0, 0), mat=None):
    o = prim('sphere', name, parent, loc=loc, rot=rot, scale=scale, u=24, v=16); set_mat(o, mat or m_scale); sculpt(o, 2, [(bump, -0.008, 0.0)]); return o
body = empty('body', root, loc=(0, 0, 0.42))
seg('torso', body, (0, 0, 0), (0.24, 0.62, 0.19))
seg('belly', body, (0, -0.02, -0.08), (0.19, 0.52, 0.11), mat=m_belly)
neck = empty('neck', body, loc=(0, -0.45, 0.08))
seg('neckm', neck, (0, -0.1, 0.05), (0.16, 0.18, 0.15), rot=(-0.4, 0, 0))
head = empty('head', neck, loc=(0, -0.25, 0.12))
skull = seg('skull', head, (0, -0.05, 0.02), (0.15, 0.2, 0.11))
deform(skull, lambda v: Vector((v.x * (1 - 0.35 * max(0, -v.y / 0.2)), v.y, v.z * (1 - 0.3 * max(0, -v.y / 0.2)))))
jaw = empty('jaw', head, loc=(0, 0.06, -0.06))
jm = seg('jawm', jaw, (0, -0.13, -0.01), (0.12, 0.17, 0.05)); deform(jm, lambda v: Vector((v.x * (1 - 0.35 * max(0, -v.y / 0.17)), v.y, v.z)))
empty('flame_mouth', head, loc=(0, -0.26, -0.03))
for s, nm in ((-1, 'l'), (1, 'r')):
    e = prim('sphere', 'eye_' + nm, head, loc=(s * 0.09, -0.07, 0.07), scale=(0.025, 0.03, 0.02), u=12, v=8); set_mat(e, m_eye)
    horn = prim('cone', 'horn_' + nm, head, loc=(s * 0.08, 0.06, 0.09), rot=(-1.1, 0, s * -0.4), scale=(0.025, 0.025, 0.12), offset=(0, 0, 0.12), seg=10); set_mat(horn, m_spike); sculpt(horn, 1)
    for k, (y, fr) in enumerate(((-0.32, 'f'), (0.3, 'b'))):
        leg = empty('leg_%d' % (k * 2 + (0 if s < 0 else 1)), body, loc=(s * 0.24, y, -0.05))
        up = seg('legu_%s%s' % (fr, nm), leg, (s * 0.05, 0, -0.1), (0.1, 0.1, 0.22), rot=(0, s * 0.5, 0))
        lo = seg('legl_%s%s' % (fr, nm), leg, (s * 0.16, -0.02, -0.33), (0.06, 0.06, 0.13))
        foot = seg('foot_%s%s' % (fr, nm), leg, (s * 0.17, -0.07, -0.45), (0.08, 0.12, 0.035))
        for c in range(3):
            cl = prim('cone', 'claw_%s%s%d' % (fr, nm, c), leg, loc=(s * 0.17 + (c - 1) * 0.04, -0.18, -0.46), rot=(math.radians(-95), 0, 0), scale=(0.012, 0.012, 0.04), offset=(0, 0, 0.04), seg=8); set_mat(cl, m_spike)
# 尾巴：一節節往後再往上捲（每節一個樞紐，遊戲裡左右甩）
par = body; y0 = 0.45
for k in range(6):
    t = empty('tail%d' % k, par, loc=(0, y0 if k == 0 else 0.19, 0.0))
    t.rotation_euler = (0.22 * max(0, k - 2), 0, 0)
    r = 0.17 * (1 - k * 0.14)
    seg('tailm%d' % k, t, (0, 0.11, 0), (r, 0.15, r * 0.85)); par = t; y0 = 0.2
# 背上岩刺
for k in range(11):
    y = -0.5 + k * 0.1; h = 0.1 + 0.06 * math.sin(k * 0.8)
    sp = prim('cone', 'dorsal%d' % k, body if y < 0.4 else bpy.data.objects[[o.name for o in sc.objects if o.name.startswith('tail0')][0]], loc=(0, y if y < 0.4 else y - 0.45, 0.22 if y < 0.4 else 0.15), rot=(0.35, 0, 0), scale=(0.035, 0.05, h), offset=(0, 0, h), seg=6)
    set_mat(sp, m_spike); sculpt(sp, 1)

# 熔岩裂縫：身體兩側、背上嵌幾條發光的細長裂縫（低多邊形看得到的形狀，佔身體表面約 15%）
m_lava = ramp_mat('lz_lava', [(0.0, (1.0, 0.36, 0.1)), (1.0, (1.0, 0.6, 0.2))], scale=4, rough=0.4, emit=((1.0, 0.4, 0.1), 3))
rs2 = random.Random(5)
for k in range(9):
    side = 1 if k % 2 else -1; y = -0.5 + k * 0.12; z = rs2.uniform(-0.02, 0.1)
    c = prim('cube', 'crack_%d' % k, body, loc=(side * 0.2, y, z), rot=(rs2.uniform(-0.6, 0.6), 0, side * 0.25), scale=(0.012, 0.05 + rs2.random() * 0.05, 0.006)); set_mat(c, m_lava)
for k in range(3):
    c = prim('cube', 'crack_t%d' % k, bpy.data.objects[[o.name for o in sc.objects if o.name.startswith('neck')][0]], loc=(rs2.uniform(-0.08, 0.08), -0.1, 0.12), rot=(0.4, 0, rs2.uniform(-0.5, 0.5)), scale=(0.01, 0.05, 0.005)); set_mat(c, m_lava)
