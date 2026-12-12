exec(open(r"C:\Users\ethan\AppData\Local\Temp\claude\s\102817539298\scratchpad\bmon.py", encoding="utf8").read())
# 中式殭屍（V0.1.28）：1.8 公尺、原點在腳底、公尺、-Y 朝前。清朝官服（深藍長袍＋胸前補子）、官帽（暖帽＋紅纓＋頂珠）、青灰臉、額頭貼黃符（零件名 talisman：被打掉後遊戲裡隱藏）、雙手平舉、長指甲
# 節點：pelvis/body/head/arm_l/arm_r/fore_/leg_/shin_（腿藏在袍子裡、只露鞋）
sc = scene_for('jiangshi'); sc.world = bpy.data.worlds.get('mon_world')
l = bpy.data.lights.get('kjs') or bpy.data.lights.new('kjs', 'SUN'); l.energy = 3.5; o = bpy.data.objects.new('key', l); sc.collection.objects.link(o); o.rotation_euler = (math.radians(50), math.radians(15), math.radians(-35))
root = empty('jiangshi')
m_robe = ramp_mat('js_robe', [(0.0, (0.03, 0.05, 0.11)), (0.6, (0.06, 0.09, 0.18)), (1.0, (0.1, 0.14, 0.25))], scale=6, rough=0.9)
m_trim = ramp_mat('js_trim', [(0.0, (0.3, 0.07, 0.06)), (1.0, (0.45, 0.12, 0.08))], scale=6, rough=0.85)
m_skin = ramp_mat('js_skin', [(0.0, (0.36, 0.44, 0.4)), (1.0, (0.52, 0.6, 0.54))], scale=6, rough=0.8)
m_black = ramp_mat('js_black', [(0.0, (0.02, 0.02, 0.025)), (1.0, (0.06, 0.06, 0.07))], scale=6, rough=0.85)
m_gold = ramp_mat('js_gold', [(0.0, (0.4, 0.3, 0.12)), (1.0, (0.6, 0.47, 0.2))], scale=6, rough=0.5, metal=0.6)
m_paper = ramp_mat('js_paper', [(0.0, (0.72, 0.6, 0.22)), (1.0, (0.85, 0.74, 0.32))], scale=5, rough=0.9)
m_ink = ramp_mat('js_ink', [(0.0, (0.5, 0.06, 0.05)), (1.0, (0.65, 0.1, 0.07))], scale=4, rough=0.8)
m_eye = ramp_mat('js_eye', [(0.0, (0.75, 0.8, 0.5)), (1.0, (0.9, 0.95, 0.65))], scale=3, rough=0.3, emit=((0.8, 0.9, 0.5), 1.6))
def flat(o):
    for p in o.data.polygons: p.use_smooth = False
    return o
pelvis = empty('pelvis', root, loc=(0, 0, 0.95))
skirt = flat(prim('cyl', 'robe_low', pelvis, loc=(0, 0, -0.42), scale=(0.2, 0.15, 0.44), seg=8, r2=0.78)); set_mat(skirt, m_robe)   # 長袍下半（上窄下寬：r2 是頂端比例）
hem = flat(prim('cyl', 'hem', pelvis, loc=(0, 0, -0.84), scale=(0.205, 0.155, 0.025), seg=8)); set_mat(hem, m_trim)
body = empty('body', pelvis, loc=(0, 0, 0.02))
chest = flat(prim('cyl', 'robe_up', body, loc=(0, 0, 0.26), scale=(0.2, 0.13, 0.27), seg=8, r2=1.15)); set_mat(chest, m_robe)
flat(prim('cube', 'badge', body, loc=(0, -0.135, 0.3), scale=(0.085, 0.008, 0.085))).data.materials.append(m_gold)   # 胸前補子
flat(prim('cube', 'badge_in', body, loc=(0, -0.145, 0.3), scale=(0.055, 0.004, 0.055))).data.materials.append(m_trim)
flat(prim('cyl', 'collar', body, loc=(0, 0, 0.55), scale=(0.1, 0.09, 0.035), seg=8)).data.materials.append(m_trim)
bd = flat(prim('cube', 'beads', body, loc=(0, -0.13, 0.43), scale=(0.012, 0.008, 0.1))); set_mat(bd, m_gold)   # 朝珠（簡化成一串）
head = empty('head', body, loc=(0, -0.01, 0.62))
face = flat(prim('ico', 'face', head, loc=(0, 0, 0.09), scale=(0.1, 0.105, 0.125), sub=1)); set_mat(face, m_skin)
for s, nm in ((-1, 'l'), (1, 'r')):
    so_ = flat(prim('ico', 'socket_' + nm, head, loc=(s * 0.042, -0.092, 0.1), scale=(0.027, 0.014, 0.02), sub=0)); set_mat(so_, m_black)
    e = flat(prim('ico', 'eye_' + nm, head, loc=(s * 0.042, -0.102, 0.1), scale=(0.011, 0.006, 0.011), sub=0)); set_mat(e, m_eye)
mo = flat(prim('cube', 'mouth', head, loc=(0, -0.098, 0.025), scale=(0.04, 0.008, 0.012))); set_mat(mo, m_black)
for s in (-1, 1): flat(prim('cone', 'fang%d' % (s + 1), head, loc=(s * 0.022, -0.103, 0.022), rot=(math.pi, 0, 0), scale=(0.007, 0.006, 0.02), offset=(0, 0, 0.02), seg=4)).data.materials.append(m_paper)
# 官帽：帽簷（上翻的圓盤）＋帽頂＋紅纓＋頂珠
brim = flat(prim('cyl', 'hat_brim', head, loc=(0, 0.005, 0.2), scale=(0.165, 0.165, 0.03), seg=10, r2=1.25)); set_mat(brim, m_black)
crown = flat(prim('cone', 'hat_crown', head, loc=(0, 0.005, 0.22), scale=(0.115, 0.115, 0.06), offset=(0, 0, 0.06), seg=10)); set_mat(crown, m_trim)
flat(prim('ico', 'hat_bead', head, loc=(0, 0.005, 0.35), scale=(0.022, 0.022, 0.028), sub=0)).data.materials.append(m_gold)
q = flat(prim('cyl', 'queue', head, loc=(0, 0.1, -0.08), scale=(0.02, 0.02, 0.2), seg=5, r2=0.5)); set_mat(q, m_black)   # 辮子
# 符：黃紙條從額頭垂到下巴，上面紅色符文（三橫一豎）
tal = empty('talisman', head, loc=(0, -0.112, 0.2))
p = flat(prim('cube', 'talisman_paper', tal, loc=(0, 0, -0.11), scale=(0.034, 0.003, 0.125))); set_mat(p, m_paper)
for k, (z, w) in enumerate(((-0.03, 0.022), (-0.075, 0.016), (-0.12, 0.022), (-0.165, 0.012))):
    flat(prim('cube', 'talisman_ink%d' % k, tal, loc=(0, -0.004, z), scale=(w, 0.002, 0.008))).data.materials.append(m_ink)
flat(prim('cube', 'talisman_inkv', tal, loc=(0, -0.004, -0.1), scale=(0.005, 0.002, 0.085))).data.materials.append(m_ink)
tal.rotation_euler = (math.radians(-6), 0, 0)
for s, nm in ((-1, 'l'), (1, 'r')):
    arm = empty('arm_' + nm, body, loc=(s * 0.2, 0, 0.47))
    up = flat(prim('cyl', 'sleeve_' + nm, arm, loc=(0, -0.17, 0), rot=(math.radians(90), 0, 0), scale=(0.062, 0.062, 0.18), seg=6, r2=1.25)); set_mat(up, m_robe)   # 雙手平舉：袖子朝前（-Y）
    fore = empty('fore_' + nm, arm, loc=(0, -0.35, 0))
    cu = flat(prim('cyl', 'cuff_' + nm, fore, loc=(0, -0.03, 0), rot=(math.radians(90), 0, 0), scale=(0.08, 0.08, 0.035), seg=6)); set_mat(cu, m_trim)
    hd = flat(prim('cube', 'hand_' + nm, fore, loc=(0, -0.1, -0.01), scale=(0.035, 0.045, 0.018))); set_mat(hd, m_skin)
    for k in range(4): flat(prim('cone', 'nail_%s%d' % (nm, k), fore, loc=((k - 1.5) * 0.018, -0.14, -0.015), rot=(math.radians(100), 0, 0), scale=(0.006, 0.006, 0.035), offset=(0, 0, 0.035), seg=4)).data.materials.append(m_black)
    leg = empty('leg_' + nm, pelvis, loc=(s * 0.08, 0, -0.5))
    shin = empty('shin_' + nm, leg, loc=(0, 0, -0.3))
    sh = flat(prim('cube', 'shoe_' + nm, shin, loc=(0, -0.05, -0.12), scale=(0.05, 0.11, 0.03))); set_mat(sh, m_black)
    flat(prim('cube', 'sole_' + nm, shin, loc=(0, -0.05, -0.145), scale=(0.052, 0.112, 0.008))).data.materials.append(m_paper)
