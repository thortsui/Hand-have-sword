exec(open(r"C:\Users\ethan\AppData\Local\Temp\claude\s\102817539298\scratchpad\bmon.py", encoding="utf8").read())
exec(open(r"C:\Users\ethan\AppData\Local\Temp\claude\s\102817539298\scratchpad\bmon_rock.py", encoding="utf8").read())
# 元素魔像（舊模型單位：原點＝身體中心、半徑約 1；水晶角到約 1.35、繞身碎片半徑 1.3～1.46、腳下符文圈 z=-1.05；-Y 朝前）
# 玄武岩護甲（basalt）＋元素水晶（零件名 crys*，遊戲裡依屬性上色、發光）；浮空岩石手臂（arm_l/r）；繞身碎片（orbit）；符文圈（runering）
sc = scene_for('eboss'); sc.world = bpy.data.worlds.get('mon_world')
l = bpy.data.lights.get('ke') or bpy.data.lights.new('ke', 'SUN'); l.energy = 3.5; o = bpy.data.objects.new('key', l); sc.collection.objects.link(o); o.rotation_euler = (math.radians(50), math.radians(15), math.radians(-35))
root = empty('eboss')
m_bas = ramp_mat('eb_bas', [(0.0, (0.015, 0.015, 0.02)), (0.5, (0.06, 0.06, 0.07)), (1.0, (0.16, 0.16, 0.18))], scale=5, rough=0.8, mix2=(18, [(0.0, (0.5, 0.5, 0.55)), (0.6, (1, 1, 1))]))
m_crys = ramp_mat('eb_crys', [(0.0, (0.55, 0.55, 0.55)), (1.0, (0.95, 0.95, 0.95))], scale=6, rough=0.1, emit=((1, 1, 1), 1.0))   # 白色（遊戲裡乘上屬性色）
m_rune = ramp_mat('eb_rune', [(0.0, (0.8, 0.8, 0.8)), (1.0, (1, 1, 1))], scale=3, rough=0.3, emit=((1, 1, 1), 1.0))
def crystal(name, parent, loc, r, L, rot=(0, 0, 0)):
    o = prim('cyl', name, parent, loc=loc, rot=rot, scale=(r, r, L * 0.75), offset=(0, 0, L * 0.75), seg=6, r2=0.85); set_mat(o, m_crys)
    tip = prim('cone', name + 'tip', parent, loc=loc, rot=rot, scale=(r * 0.85, r * 0.85, L * 0.35), offset=(0, 0, L * 1.5 + L * 0.35), seg=6); set_mat(tip, m_crys)
    for p in o.data.polygons: p.use_smooth = False
    for p in tip.data.polygons: p.use_smooth = False
    return o
body = empty('body', root, loc=(0, 0, 0))
# 水晶核心（V0.1.27 最終審核 #9）：一顆粗六角水晶從胸甲縫裡斜斜往前上方刺出（大半埋在胸甲裡），旁邊兩片小碎晶；不再是放射狀一叢（楓葉剪影）
core = empty('core', body, loc=(0, -0.2, 0.08))
crystal('crys_core0', core, (0, 0.12, -0.12), 0.12, 0.17, rot=(math.radians(62), 0, 0.05))
crystal('crys_core1', core, (-0.13, 0.1, -0.02), 0.045, 0.09, rot=(math.radians(55), 0, 0.5))
crystal('crys_core2', core, (0.14, 0.1, -0.08), 0.04, 0.08, rot=(math.radians(70), 0, -0.55))
# 玄武岩護甲：胸甲、肩甲、腰甲、頭盔
hull_rock('chestL', body, (-0.3, -0.1, 0.12), (0.32, 0.3, 0.45), 1, m_bas)
hull_rock('chestR', body, (0.3, -0.1, 0.12), (0.32, 0.3, 0.45), 2, m_bas)
hull_rock('back', body, (0, 0.22, 0.15), (0.55, 0.3, 0.5), 3, m_bas)
hull_rock('waist', body, (0, 0.02, -0.5), (0.4, 0.3, 0.25), 4, m_bas)
head = empty('head', body, loc=(0, -0.05, 0.78))
hull_rock('helm', head, (0, 0, 0), (0.28, 0.27, 0.27), 5, m_bas, npts=24)
visor = prim('cube', 'crys_visor', head, loc=(0, -0.25, 0.02), scale=(0.15, 0.02, 0.025)); set_mat(visor, m_crys)
for k in range(5):   # 頭上一圈水晶角
    a = (k - 2) * 0.45; crystal('crys_horn%d' % k, head, (math.sin(a) * 0.2, 0.05, 0.18), 0.05, 0.14 + (0.05 if k == 2 else 0), rot=(0.15, -a * 0.6, 0))
for s, nm in ((-1, 'l'), (1, 'r')):
    arm = empty('arm_' + nm, body, loc=(s * 0.95, 0, 0.1))
    hull_rock('pauldron_' + nm, arm, (0, 0, 0.35), (0.32, 0.3, 0.26), 6 + s, m_bas)
    hull_rock('joint_' + nm, body, (s * 0.62, 0.02, 0.38), (0.24, 0.24, 0.2), 30 + s, m_bas)   # 肩關節：把肩甲和胸甲連起來（不再浮空分離）
    hull_rock('upper_' + nm, arm, (s * -0.04, -0.02, 0.08), (0.17, 0.17, 0.26), 40 + s, m_bas)
    hull_rock('forearm_' + nm, arm, (0, -0.05, -0.25), (0.2, 0.2, 0.3), 8 + s, m_bas)
    fist = empty('fist_' + nm, arm, loc=(0, -0.1, -0.58))
    for k in range(5):
        a = k / 5 * math.tau; crystal('crys_fist%s%d' % (nm, k), fist, (math.cos(a) * 0.06, math.sin(a) * 0.06, 0), 0.06, 0.12, rot=(math.cos(a) * 0.9, math.sin(a) * 0.9, 0))
# 腿：粗短岩柱＋腳掌，站在符文圈上（原本沒有腿、整隻浮空）
for s, nm in ((-1, 'l'), (1, 'r')):
    hull_rock('thigh_' + nm, body, (s * 0.24, 0.02, -0.68), (0.2, 0.2, 0.22), 50 + s, m_bas)
    hull_rock('shin_' + nm, body, (s * 0.27, 0.0, -0.88), (0.17, 0.18, 0.14), 60 + s, m_bas)
    hull_rock('foot_' + nm, body, (s * 0.28, -0.06, -1.0), (0.22, 0.26, 0.06), 70 + s, m_bas, npts=14)
orbit = empty('orbit', body, loc=(0, 0, 0.1))
for k in range(6):
    a = k / 6 * math.tau; crystal('crys_orb%d' % k, orbit, (math.cos(a) * 1.35, math.sin(a) * 1.35, 0.1 * math.sin(k * 2)), 0.05, 0.1, rot=(random.random(), random.random(), a))
# 符文圈（腳下）：外圈＋內圈＋刻紋（一般網格，遊戲裡會轉、會染屬性色）
bm = bmesh.new()
for R, w in ((1.25, 0.03), (1.0, 0.02), (0.55, 0.015)):
    for i in range(96):
        a0, a1 = i / 96 * math.tau, (i + 1) / 96 * math.tau
        vs = [bm.verts.new((math.cos(a) * rr, math.sin(a) * rr, 0)) for a, rr in ((a0, R - w), (a1, R - w), (a1, R + w), (a0, R + w))]; bm.faces.new(vs)
for k in range(12):   # 符文刻紋：內外圈之間的短線與三角
    a = k / 12 * math.tau; c, s_ = math.cos(a), math.sin(a)
    vs = [bm.verts.new(p) for p in ((c * 1.04 - s_ * 0.02, s_ * 1.04 + c * 0.02, 0), (c * 1.04 + s_ * 0.02, s_ * 1.04 - c * 0.02, 0), (c * 1.2 + s_ * 0.02, s_ * 1.2 - c * 0.02, 0), (c * 1.2 - s_ * 0.02, s_ * 1.2 + c * 0.02, 0))]; bm.faces.new(vs)
    vs = [bm.verts.new(p) for p in ((c * 0.6, s_ * 0.6, 0), (c * 0.92 - s_ * 0.06, s_ * 0.92 + c * 0.06, 0), (c * 0.92 + s_ * 0.06, s_ * 0.92 - c * 0.06, 0))]; bm.faces.new(vs)
ring = mesh_from_bm('runering', bm, root, loc=(0, 0, -1.05)); set_mat(ring, m_rune)
