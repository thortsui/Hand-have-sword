exec(open(r"C:\Users\ethan\AppData\Local\Temp\claude\s\102817539298\scratchpad\bmon.py", encoding="utf8").read())
# 史萊姆／史萊姆王（低多邊形魂系）：多面寶石狀果凍（icosphere 1～2 級＋擾動，平面切面）、沒有卡通眼白（暗色凹洞眼＋一點反光）、不笑的嘴；王：舊金王冠缺一角、3～4 顆斷牙、皺眉
# 舊模型單位：原點＝身體中心、半徑約 1、底部 y≈-0.77；-Y 朝前。jelly／inner 在遊戲裡換半透明果凍材質（顏色依 opts.sc）
def build_slime2(name, king=False):
    sc = scene_for(name); sc.world = bpy.data.worlds.get('mon_world')
    l = bpy.data.lights.get('ks2') or bpy.data.lights.new('ks2', 'SUN'); l.energy = 3.5; o = bpy.data.objects.new('key', l); sc.collection.objects.link(o); o.rotation_euler = (math.radians(50), math.radians(15), math.radians(-35))
    rs = random.Random(3 if not king else 5)
    root = empty(name)
    m_jelly = ramp_mat(name + '2_jelly', [(0.0, (0.5, 0.5, 0.5)), (1.0, (0.55, 0.55, 0.55))], scale=4, rough=0.3)
    m_core = ramp_mat(name + '2_core', [(0.0, (0.55, 0.15, 0.06)), (1.0, (0.85, 0.35, 0.12))], scale=6, rough=0.4, emit=((1.0, 0.35, 0.1), 2))
    m_bone = ramp_mat(name + '2_bone', [(0.0, (0.55, 0.5, 0.42)), (1.0, (0.72, 0.68, 0.6))], scale=8, rough=0.7)
    m_socket = ramp_mat(name + '2_socket', [(0.0, (0.03, 0.025, 0.03)), (1.0, (0.06, 0.05, 0.06))], scale=6, rough=0.9)
    m_glint = ramp_mat(name + '2_glint', [(0.0, (0.75, 0.6, 0.45) if king else (0.7, 0.72, 0.68)), (1.0, (0.85, 0.7, 0.5) if king else (0.8, 0.82, 0.78))], scale=3, rough=0.2, emit=(((1.0, 0.55, 0.15) if king else (0.8, 0.85, 0.8)), 1.2))
    m_mouth = ramp_mat(name + '2_mouth', [(0.0, (0.04, 0.01, 0.015)), (1.0, (0.1, 0.02, 0.03))], scale=6, rough=0.9)
    m_gold = ramp_mat(name + '2_gold', [(0.0, (0.28, 0.21, 0.09)), (1.0, (0.48, 0.37, 0.17))], scale=8, rough=0.55, metal=0.7)
    m_gem = ramp_mat(name + '2_gem', [(0.0, (0.35, 0.03, 0.05)), (1.0, (0.6, 0.06, 0.08))], scale=4, rough=0.2, emit=((0.8, 0.05, 0.08), 1.0))
    body = empty('body', root)
    def facet(o, amp):
        for v in o.data.vertices:
            k = 1 + rs.uniform(-amp, amp); v.co *= k
    def sag(v):
        z = v.z; k = max(0, -z / 0.78)
        r = 1 + 0.22 * k - 0.05 * max(0, z / 0.78)
        return Vector((v.x * r, v.y * r, max(-0.77, z) + 0.06 * max(0, z / 0.78) ** 3))
    j = prim('ico', 'jelly', body, scale=(1.0, 0.95, 0.78), sub=4 if king else 1); facet(j, 0.06); deform(j, sag); set_mat(j, m_jelly)
    inn = prim('ico', 'inner', body, loc=(0, 0.05, -0.12), scale=(0.7, 0.66, 0.5), sub=1); facet(inn, 0.08); deform(inn, sag); set_mat(inn, m_jelly)
    core = prim('ico', 'core', body, loc=(0.08, 0.15, -0.15), scale=(0.22, 0.2, 0.19), sub=1); facet(core, 0.15); set_mat(core, m_core)
    for k in range(3):
        a = k * 2.1
        if king:
            b = prim('cube', 'bits%d' % k, body, loc=(math.cos(a) * 0.38, 0.1 + math.sin(a) * 0.3, -0.25 + 0.15 * k), rot=(a, a * 0.5, 0.3), scale=(0.025, 0.006, 0.17)); set_mat(b, bpy.data.materials.get('kn_blade') or m_bone)
        else:
            b = prim('cyl', 'bits%d' % k, body, loc=(math.cos(a) * 0.4, 0.15 + math.sin(a) * 0.3, -0.35 + 0.1 * k), rot=(a, a * 0.7, 0.4), scale=(0.03, 0.03, 0.09), seg=5); set_mat(b, m_bone)
    face = empty('face', body, loc=(0, -0.86 if not king else -0.9, 0.12 if not king else 0.16))
    for s, nm in ((-1, 'l'), (1, 'r')):
        # 眼：暗色凹洞（壓扁的切面球）＋洞裡一點反光；王的眼比較小、斜（皺眉）
        sk = prim('ico', 'eye_' + nm, face, loc=(s * 0.28, 0.02, 0.05), rot=(0, 0, s * (0.35 if king else 0.1)), scale=((0.14, 0.06, 0.1) if not king else (0.12, 0.05, 0.06)), sub=1); set_mat(sk, m_socket)
        gl = prim('ico', 'glint_' + nm, face, loc=(s * 0.28 + s * 0.02, -0.045, 0.06), scale=((0.03, 0.01, 0.03) if not king else (0.035, 0.01, 0.025)), sub=0); set_mat(gl, m_glint)
        if king:
            br = prim('cube', 'brow_' + nm, face, loc=(s * 0.27, -0.03, 0.15), rot=(0, s * 0.45, 0), scale=(0.17, 0.05, 0.035)); set_mat(br, m_jelly)
    # 嘴：不笑的暗縫（一般）；王：咧開的大嘴＋3～4 顆不規則斷牙
    if not king:
        mo = prim('cube', 'mouth', face, loc=(0, -0.02, -0.25), rot=(0, 0.08, 0), scale=(0.15, 0.04, 0.025)); set_mat(mo, m_mouth)
    else:
        mo = prim('ico', 'mouth', face, loc=(0, -0.02, -0.28), scale=(0.34, 0.06, 0.12), sub=1); set_mat(mo, m_mouth)
        for k, (x, up, L) in enumerate(((-0.2, 0, 0.07), (-0.05, 1, 0.05), (0.1, 0, 0.09), (0.24, 1, 0.04))):
            t = prim('cone', 'tooth%d' % k, face, loc=(x, -0.06, -0.19 if not up else -0.38), rot=((math.pi if not up else 0) + rs.uniform(-0.2, 0.2), 0, rs.uniform(-0.2, 0.2)), scale=(0.028, 0.016, L), offset=(0, 0, L), seg=4); set_mat(t, m_bone)
        crown = empty('crown', body, loc=(0.12, 0, 0.8)); crown.rotation_euler = (0.12, -0.22, 0)
        band = prim('cyl', 'crownband', crown, scale=(0.42, 0.42, 0.06), seg=10); set_mat(band, m_gold)
        for k in range(10):
            if k == 3: continue   # 缺一個尖角（不對稱、歲月）
            a = k / 10 * math.tau; h = 0.28 if k % 2 == 0 else 0.16
            sp = prim('cone', 'crownspike%d' % k, crown, loc=(math.cos(a) * 0.41, math.sin(a) * 0.41, 0.05), scale=(0.07, 0.03, h), offset=(0, 0, h), seg=4, rot=(0, 0, a + math.pi / 2)); set_mat(sp, m_gold)
            if k % 4 == 0:
                g = prim('ico', 'crowngem%d' % k, crown, loc=(math.cos(a) * 0.44, math.sin(a) * 0.44, 0.04), scale=(0.035, 0.035, 0.045), sub=0); set_mat(g, m_gem)
    return root
