exec(open(r"C:\Users\ethan\AppData\Local\Temp\claude\s\102817539298\scratchpad\bmon.py", encoding="utf8").read())
# 寶箱怪：寬 0.8 m、原點在腳底、公尺；-Y 朝前。老木板＋鐵箍＋金邊的寶箱，蓋子（lid，樞紐在後緣）張開露出尖牙、舌頭、裡面發光的眼睛；四隻細長的腳（leg_0..3）逃跑時才伸出來
sc = scene_for('mimic'); sc.world = bpy.data.worlds.get('mon_world')
l = bpy.data.lights.get('kx') or bpy.data.lights.new('kx', 'SUN'); l.energy = 3.5; o = bpy.data.objects.new('key', l); sc.collection.objects.link(o); o.rotation_euler = (math.radians(50), math.radians(15), math.radians(-35))
root = empty('mimic')
m_wood = ramp_mat('mm_wood', [(0.0, (0.06, 0.035, 0.02)), (0.5, (0.16, 0.09, 0.05)), (1.0, (0.26, 0.15, 0.08))], scale=3, detail=12, rough=0.8, mix2=(60, [(0.0, (0.6, 0.55, 0.5)), (0.5, (1, 1, 1))]))
m_iron = ramp_mat('mm_iron', [(0.0, (0.03, 0.03, 0.035)), (0.7, (0.12, 0.11, 0.11)), (1.0, (0.3, 0.18, 0.1))], scale=20, rough=0.5, metal=0.85)
m_gold = ramp_mat('mm_gold', [(0.0, (0.35, 0.22, 0.05)), (1.0, (0.85, 0.62, 0.2))], scale=15, rough=0.3, metal=1.0)
m_mouth = ramp_mat('mm_mouth', [(0.0, (0.12, 0.01, 0.02)), (1.0, (0.35, 0.05, 0.07))], scale=10, rough=0.4)
m_tooth = ramp_mat('mm_tooth', [(0.0, (0.6, 0.55, 0.42)), (1.0, (0.92, 0.88, 0.75))], scale=12, rough=0.35)
m_eye = ramp_mat('mm_eye', [(0.0, (1.0, 0.75, 0.1)), (1.0, (1.0, 0.95, 0.5))], scale=3, rough=0.1, emit=((1.0, 0.7, 0.15), 6))
m_leg = ramp_mat('mm_leg', [(0.0, (0.1, 0.03, 0.04)), (1.0, (0.26, 0.09, 0.1))], scale=20, rough=0.5)
grain = tex('mm_grain', 'MARBLE', 0.05); dent = tex('mm_dent', 'CLOUDS', 0.05)
def box(name, parent, loc, sc_, mat, bev=0.01, d=0.004, tx=grain):
    o = prim('cube', name, parent, loc=loc, scale=sc_); set_mat(o, mat)
    b = o.modifiers.new('bev', 'BEVEL'); b.width = bev; b.segments = 2
    m = o.modifiers.new('sub', 'SUBSURF'); m.subdivision_type = 'SIMPLE'; m.levels = 3
    dd = o.modifiers.new('d', 'DISPLACE'); dd.texture = tx; dd.strength = d
    for p in o.data.polygons: p.use_smooth = False
    return o
body = empty('body', root, loc=(0, 0, 0.18))
W, D, H = 0.4, 0.28, 0.2
box('base', body, (0, 0, H), (W, D, H), m_wood, d=0.006)
box('mouthbase', body, (0, -0.01, H * 2 - 0.02), (W - 0.03, D - 0.03, 0.02), m_mouth, d=0.0)
for zz in (0.05, 0.33):
    box('band_b%d' % int(zz * 100), body, (0, 0, zz), (W + 0.012, D + 0.012, 0.02), m_iron, d=0.002, tx=dent)
for s in (-1, 1):
    box('corner_%d' % s, body, (s * (W - 0.005), -D + 0.005, H), (0.025, 0.025, H + 0.01), m_gold, d=0.001, tx=dent)
# 蓋子：樞紐在後緣上方
lid = empty('lid', body, loc=(0, D, H * 2))
lb = box('lidbox', lid, (0, -D, 0.07), (W, D, 0.07), m_wood, d=0.005)
top = prim('cyl', 'lidtop', lid, loc=(0, -D, 0.13), rot=(0, math.pi / 2, 0), scale=(0.1, D, W), seg=24); set_mat(top, m_wood); deform(top, lambda v: Vector((v.x, v.y, max(v.z, -0.0) if False else v.z)))
box('band_l', lid, (0, -D, 0.15), (0.03, D + 0.01, 0.11), m_iron, d=0.002, tx=dent)
lock = box('lock', lid, (0, -2 * D - 0.01, 0.06), (0.05, 0.015, 0.06), m_gold, d=0.001, tx=dent)
# 牙：上排（蓋子邊緣）、下排（箱口）
for k in range(9):
    x = -W + 0.04 + k * (2 * W - 0.08) / 8; Lt = 0.05 + 0.03 * ((k * 7) % 3)
    t1 = prim('cone', 'toothU%d' % k, lid, loc=(x, -2 * D + 0.03, 0.0), rot=(math.pi, 0, 0), scale=(0.018, 0.012, Lt), offset=(0, 0, Lt), seg=8); set_mat(t1, m_tooth)
    t2 = prim('cone', 'toothD%d' % k, body, loc=(x, -D + 0.03, H * 2 - 0.01), scale=(0.016, 0.011, Lt * 0.8), offset=(0, 0, Lt * 0.8), seg=8); set_mat(t2, m_tooth)
tongue = empty('tongue', body, loc=(0, 0.05, H * 2 - 0.02))
tm = prim('sphere', 'tonguem', tongue, loc=(0, -0.18, 0.0), scale=(0.08, 0.22, 0.025), u=16, v=10); set_mat(tm, m_mouth); sculpt(tm, 1)
for s, nm in ((-1, 'l'), (1, 'r')):
    e = prim('sphere', 'eye_' + nm, body, loc=(s * 0.12, 0.05, H * 2 + 0.02), scale=(0.03, 0.03, 0.03), u=12, v=8); set_mat(e, m_eye)
# 腳：四隻細長多節的腳（像昆蟲），樞紐在箱底四角
for i, (x, y) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1))):
    leg = empty('leg_%d' % i, body, loc=(x * (W - 0.06), y * (D - 0.06), 0.02))
    up = prim('cyl', 'legu%d' % i, leg, loc=(x * 0.06, 0, -0.04), rot=(0, x * 0.9, 0), scale=(0.018, 0.018, 0.08), seg=8); set_mat(up, m_leg)
    lo = prim('cone', 'legl%d' % i, leg, loc=(x * 0.12, 0, -0.1), rot=(0, x * 0.25 + math.pi, 0), scale=(0.016, 0.016, 0.1), offset=(0, 0, 0.1), seg=8); set_mat(lo, m_leg)
