exec(open(r"C:\Users\ethan\AppData\Local\Temp\claude\s\102817539298\scratchpad\bmon.py", encoding="utf8").read())
# 史萊姆／史萊姆王（舊模型單位：原點＝身體中心、半徑約 1、底部 y≈-0.77；-Y 朝前）
# 零件：jelly（外層果凍，遊戲裡換成半透明果凍材質、依顏色）、inner（內層較濃）、core（核心）、bits*（裡面浮的碎骨／斷劍）、臉（eye_*、iris_*、mouth、tooth*，烘焙顏色）、王冠（crown*，只有王）
def build_slime(name, king=False):
    sc = scene_for(name); sc.world = bpy.data.worlds.get('mon_world')
    l = bpy.data.lights.get('ks') or bpy.data.lights.new('ks', 'SUN'); l.energy = 3.5; o = bpy.data.objects.new('key', l); sc.collection.objects.link(o); o.rotation_euler = (math.radians(50), math.radians(15), math.radians(-35))
    root = empty(name)
    m_jelly = ramp_mat(name + '_jelly', [(0.0, (0.5, 0.5, 0.5)), (1.0, (0.62, 0.62, 0.62))], scale=4, rough=0.15)   # 只是佔位，遊戲裡換掉
    m_core = ramp_mat(name + '_core', [(0.0, (0.5, 0.1, 0.05)), (1.0, (1.0, 0.4, 0.15))], scale=6, rough=0.3, emit=((1.0, 0.35, 0.1), 2))
    m_bone = ramp_mat(name + '_bone', [(0.0, (0.45, 0.4, 0.3)), (1.0, (0.82, 0.78, 0.66))], scale=14, rough=0.6)
    m_white = ramp_mat(name + '_sclera', [(0.0, (0.82, 0.8, 0.76)), (1.0, (0.97, 0.96, 0.93))], scale=20, rough=0.08)
    m_iris = ramp_mat(name + '_iris', [(0.0, (0.0, 0.0, 0.0)), (0.35, (0.02, 0.02, 0.02)), (0.42, (0.55, 0.32, 0.05) if king else (0.12, 0.2, 0.32)), (0.8, (0.85, 0.55, 0.1) if king else (0.28, 0.42, 0.55)), (1.0, (0.1, 0.07, 0.04))], scale=1, kind='voronoi', rough=0.05)
    m_mouth = ramp_mat(name + '_mouth', [(0.0, (0.04, 0.0, 0.01)), (1.0, (0.18, 0.02, 0.04))], scale=8, rough=0.5, emit=((0.6, 0.08, 0.04), 0.6 if king else 0.0))
    m_gold = ramp_mat(name + '_gold', [(0.0, (0.35, 0.2, 0.04)), (1.0, (0.9, 0.65, 0.22))], scale=15, rough=0.25, metal=1.0)
    m_gem = ramp_mat(name + '_gem', [(0.0, (0.5, 0.0, 0.03)), (1.0, (0.95, 0.1, 0.15))], scale=4, rough=0.05, emit=((1.0, 0.05, 0.1), 1.5))
    body = empty('body', root, loc=(0, 0, 0))
    j = prim('sphere', 'jelly', body, loc=(0, 0, 0), scale=(1.0, 0.95, 0.78), u=40, v=28); set_mat(j, m_jelly)
    # 被重量壓扁：下半部往外攤、底部平；頂部微尖
    def sag(v):
        z = v.z; k = max(0, -z / 0.78)
        r = 1 + 0.22 * k - 0.05 * max(0, z / 0.78)
        return Vector((v.x * r, v.y * r, max(-0.77, z) + 0.06 * max(0, z / 0.78) ** 3))
    deform(j, sag); sculpt(j, 2, [(tex('sl_lump', 'CLOUDS', 0.5), 0.05, 0.5), (tex('sl_drip', 'CLOUDS', 0.18), 0.015, 0.5)])
    inn = prim('sphere', 'inner', body, loc=(0, 0.05, -0.12), scale=(0.72, 0.68, 0.52), u=28, v=18); set_mat(inn, m_jelly); deform(inn, sag); sculpt(inn, 1, [(tex('sl_lump', 'CLOUDS', 0.5), 0.05, 0.5)])
    core = prim('ico', 'core', body, loc=(0.08, 0.15, -0.15), scale=(0.24, 0.22, 0.2), sub=2); set_mat(core, m_core); sculpt(core, 1, [(tex('sl_core', 'VORONOI', 0.1), 0.04, 0.5)])
    for k in range(4 if not king else 3):   # 碎骨／斷劍
        a = k * 1.7
        if king:
            b = prim('cube', 'bits%d' % k, body, loc=(math.cos(a) * 0.38, 0.1 + math.sin(a) * 0.3, -0.25 + 0.15 * k), rot=(a, a * 0.5, 0.3), scale=(0.02, 0.006, 0.18)); set_mat(b, m_gold)
        else:
            b = prim('cyl', 'bits%d' % k, body, loc=(math.cos(a) * 0.4, 0.15 + math.sin(a) * 0.3, -0.35 + 0.1 * k), rot=(a, a * 0.7, 0.4), scale=(0.025, 0.025, 0.09), seg=8); set_mat(b, m_bone)
    # 臉
    face = empty('face', body, loc=(0, -0.88 if not king else -0.92, 0.12 if not king else 0.18))
    er = (0.17, 0.12, 0.17) if not king else (0.11, 0.08, 0.08)
    for s, nm in ((-1, 'l'), (1, 'r')):
        e = prim('sphere', 'eye_' + nm, face, loc=(s * (0.3 if not king else 0.3), 0.02, 0.05), scale=er, u=20, v=14); set_mat(e, m_white)
        iris = prim('sphere', 'iris_' + nm, face, loc=(s * (0.3 if not king else 0.3) + s * 0.01, -er[1] + 0.005, 0.04), scale=(er[0] * 0.55, 0.03, er[2] * (0.55 if not king else 0.75)), u=16, v=12); set_mat(iris, m_iris)
        hl = prim('sphere', 'glint_' + nm, face, loc=(s * 0.3 + s * 0.01 - 0.03, -er[1] - 0.01, 0.07), scale=(0.022, 0.008, 0.022), u=8, v=6); set_mat(hl, m_white)
        if king:   # 皺眉：深色眉弓壓住眼睛上半
            br = prim('sphere', 'brow_' + nm, face, loc=(s * 0.28, -0.03, 0.14), rot=(0, s * 0.35, 0), scale=(0.2, 0.06, 0.05), u=16, v=10); set_mat(br, m_jelly)
    mouth = prim('sphere', 'mouth', face, loc=(0, -0.1, -0.26 if not king else -0.3), scale=(0.17 if not king else 0.36, 0.05, 0.07 if not king else 0.14), u=24, v=12); set_mat(mouth, m_mouth)
    deform(mouth, lambda v: Vector((v.x, v.y, v.z - 0.04 * (v.x / 0.2) ** 2 + (0.02 if v.x > 0 else 0))))
    nt = 2 if not king else 9
    for k in range(nt):
        x = (k - (nt - 1) / 2) * (0.1 if not king else 0.075); up = king and k % 2 == 0
        L = 0.05 if not king else 0.04 + 0.04 * ((k * 5) % 3) / 2
        t = prim('cone', 'tooth%d' % k, face, loc=(x, -0.14, (-0.24 if not king else -0.18) if not up else -0.42), rot=((math.pi if not up else 0), 0, 0), scale=(0.022, 0.012, L), offset=(0, 0, L), seg=6); set_mat(t, m_bone)
    if king:
        crown = empty('crown', body, loc=(0.12, 0, 0.62)); crown.rotation_euler = (0.1, -0.2, 0)
        band = prim('cyl', 'crownband', crown, loc=(0, 0, 0), scale=(0.42, 0.42, 0.06), seg=32); set_mat(band, m_gold)
        sol = band.modifiers.new('sol', 'SOLIDIFY'); sol.thickness = 0.03
        for k in range(10):
            a = k / 10 * math.tau; h = 0.3 if k % 2 == 0 else 0.18
            sp = prim('cone', 'crownspike%d' % k, crown, loc=(math.cos(a) * 0.41, math.sin(a) * 0.41, 0.05), scale=(0.07, 0.03, h), offset=(0, 0, h), seg=4, rot=(0, 0, a + math.pi / 2)); set_mat(sp, m_gold)
            if k % 2 == 0:
                g = prim('ico', 'crowngem%d' % k, crown, loc=(math.cos(a) * 0.44, math.sin(a) * 0.44, 0.04), scale=(0.035, 0.035, 0.045), sub=1); set_mat(g, m_gem)
                p = prim('sphere', 'pearl%d' % k, crown, loc=(math.cos(a) * 0.41, math.sin(a) * 0.41, 0.05 + h * 2), scale=(0.025, 0.025, 0.025), u=10, v=8); set_mat(p, bpy.data.materials[name + '_sclera'])
    return root
