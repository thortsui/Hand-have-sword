exec(open(r"C:\Users\ethan\AppData\Local\Temp\claude\s\102817539298\scratchpad\bmon.py", encoding="utf8").read())
# 骷髏士兵（V0.1.28）：1.6 公尺、原點在腳底、公尺、-Y 朝前。低多邊形骨架（稜柱骨頭）、鏽劍、破圓盾、破頭盔；眼窩暗紅微光。節點名稱跟暗影騎士一樣（pelvis/body/head/arm_/fore_/leg_/shin_）→ 動畫共用
sc = scene_for('skeleton'); sc.world = bpy.data.worlds.get('mon_world')
l = bpy.data.lights.get('ksk') or bpy.data.lights.new('ksk', 'SUN'); l.energy = 3.5; o = bpy.data.objects.new('key', l); sc.collection.objects.link(o); o.rotation_euler = (math.radians(50), math.radians(15), math.radians(-35))
root = empty('skeleton')
m_bone = ramp_mat('sk_bone', [(0.0, (0.42, 0.38, 0.3)), (0.6, (0.6, 0.56, 0.46)), (1.0, (0.74, 0.7, 0.6))], scale=7, rough=0.8)
m_dark = ramp_mat('sk_dark', [(0.0, (0.03, 0.025, 0.025)), (1.0, (0.07, 0.06, 0.06))], scale=6, rough=0.9)
m_rust = ramp_mat('sk_rust', [(0.0, (0.16, 0.09, 0.05)), (0.6, (0.26, 0.17, 0.11)), (1.0, (0.36, 0.33, 0.3))], scale=9, rough=0.6, metal=0.6)
m_wood = ramp_mat('sk_wood', [(0.0, (0.14, 0.1, 0.07)), (1.0, (0.26, 0.19, 0.13))], scale=8, rough=0.85)
m_cloth = ramp_mat('sk_cloth', [(0.0, (0.16, 0.05, 0.05)), (1.0, (0.28, 0.1, 0.08))], scale=8, rough=0.95)
m_eye = ramp_mat('sk_eye', [(0.0, (0.7, 0.12, 0.08)), (1.0, (0.9, 0.25, 0.12))], scale=3, rough=0.3, emit=((0.9, 0.15, 0.08), 2.5))
def bone(name, parent, a, b, r, sides=5, mat=None, r2=0.8):
    a = Vector(a); b = Vector(b); d = b - a; L = d.length
    o = prim('cyl', name, parent, loc=tuple(a), scale=(r, r, L / 2), offset=(0, 0, L / 2), seg=sides, r2=r2)
    o.rotation_euler = d.to_track_quat('Z', 'Y').to_euler(); set_mat(o, mat or m_bone)
    for p in o.data.polygons: p.use_smooth = False
    return o
FORE = {}   # 物件名稱在 Blender 裡是全域的（別的怪物也有 fore_r）→ 自己記住這隻的前臂
pelvis = empty('pelvis', root, loc=(0, 0, 0.82))
o = prim('cube', 'hip', pelvis, loc=(0, 0, 0), scale=(0.13, 0.07, 0.06)); set_mat(o, m_bone)
for k, (x, L) in enumerate(((-0.09, 0.3), (0.0, 0.38), (0.08, 0.26))):   # 破腰布
    bm = bmesh.new(); vs = [bm.verts.new(p) for p in ((x - 0.05, -0.075, -0.02), (x + 0.05, -0.075, -0.02), (x + 0.035, -0.09, -0.02 - L), (x - 0.03, -0.085, -0.02 - L * 0.8))]; bm.faces.new(vs)
    t = mesh_from_bm('rag%d' % k, bm, pelvis); set_mat(t, m_cloth); so = t.modifiers.new('sol', 'SOLIDIFY'); so.thickness = 0.008
body = empty('body', pelvis, loc=(0, 0, 0.04))
bone('spine', body, (0, 0.03, 0.0), (0, 0.02, 0.44), 0.035, 5)
for k in range(4):   # 肋骨：左右各 4 根弧形（兩段）
    z = 0.16 + k * 0.07; w = 0.15 - abs(k - 1.5) * 0.015
    for s in (-1, 1):
        bone('rib%d%s' % (k, 'l' if s < 0 else 'r'), body, (0, 0.03, z), (s * w, -0.03, z - 0.02), 0.016, 4)
        bone('ribf%d%s' % (k, 'l' if s < 0 else 'r'), body, (s * w, -0.03, z - 0.02), (s * 0.03, -0.1, z - 0.045), 0.014, 4)
bone('sternum', body, (0, -0.1, 0.1), (0, -0.1, 0.36), 0.022, 4)
bone('clavicle', body, (-0.19, 0, 0.42), (0.19, 0, 0.42), 0.022, 5, r2=1.0)
head = empty('head', body, loc=(0, -0.01, 0.52))
sk = prim('ico', 'skull', head, loc=(0, 0, 0.07), scale=(0.095, 0.11, 0.105), sub=1); set_mat(sk, m_bone)
jaw = prim('cube', 'jaw', head, loc=(0, -0.045, -0.035), scale=(0.06, 0.055, 0.025)); set_mat(jaw, m_bone)
for s, nm in ((-1, 'l'), (1, 'r')):
    so_ = prim('ico', 'socket_' + nm, head, loc=(s * 0.04, -0.095, 0.075), scale=(0.028, 0.02, 0.028), sub=0); set_mat(so_, m_dark)
    e = prim('ico', 'eye_' + nm, head, loc=(s * 0.04, -0.107, 0.075), scale=(0.01, 0.006, 0.01), sub=0); set_mat(e, m_eye)
for k in range(4): t = prim('cube', 'tooth%d' % k, head, loc=((k - 1.5) * 0.024, -0.1, -0.005), scale=(0.008, 0.006, 0.013)); set_mat(t, m_bone)
hl = prim('ico', 'helm', head, loc=(0, 0.01, 0.12), scale=(0.11, 0.125, 0.075), sub=1); set_mat(hl, m_rust)   # 破鐵盔（只蓋頭頂、缺一角）
bmh = bmesh.new(); bmh.from_mesh(hl.data); [bmh.verts.remove(v) for v in list(bmh.verts) if v.co.z < -0.01 or (v.co.x > 0.05 and v.co.y < -0.03)]; bmh.to_mesh(hl.data); bmh.free()
for s, nm in ((-1, 'l'), (1, 'r')):
    arm = empty('arm_' + nm, body, loc=(s * 0.2, 0, 0.42))
    bone('upper_' + nm, arm, (0, 0, 0), (s * 0.02, 0, -0.27), 0.026, 5)
    fore = empty('fore_' + nm, arm, loc=(s * 0.02, 0, -0.27)); FORE[nm] = fore
    bone('ulna_' + nm, fore, (0, 0, 0), (0, -0.1, -0.22), 0.022, 5)
    h = prim('cube', 'hand_' + nm, fore, loc=(0, -0.115, -0.25), scale=(0.028, 0.035, 0.035)); set_mat(h, m_bone)
    leg = empty('leg_' + nm, pelvis, loc=(s * 0.09, 0, -0.04))
    bone('femur_' + nm, leg, (0, 0, 0), (0, -0.01, -0.38), 0.03, 5)
    shin = empty('shin_' + nm, leg, loc=(0, -0.01, -0.38))
    bone('tibia_' + nm, shin, (0, 0, 0), (0, 0.01, -0.36), 0.025, 5)
    f = prim('cube', 'foot_' + nm, shin, loc=(0, -0.05, -0.385), scale=(0.035, 0.09, 0.02)); set_mat(f, m_bone)
# 鏽劍（右手）
fr = FORE['r']
sword = empty('sword', fr, loc=(0, -0.115, -0.25))
bl = prim('cube', 'blade', sword, loc=(0, 0, 0.36), scale=(0.028, 0.006, 0.3)); set_mat(bl, m_rust)
deform(bl, lambda v: Vector((v.x * (1 - 0.9 * max(0, (v.z - 0.18) / 0.12)) + (0.012 if (0.02 < v.z < 0.1 and v.x > 0) else 0) * -1, v.y, v.z)))
g = prim('cube', 'guard', sword, loc=(0, 0, 0.05), scale=(0.07, 0.014, 0.012)); set_mat(g, m_rust)
gr = prim('cyl', 'grip', sword, loc=(0, 0, -0.01), scale=(0.013, 0.013, 0.05), seg=5); set_mat(gr, m_wood)
sword.rotation_euler = (math.radians(55), 0, 0)   # 劍尖朝前上方
# 破圓盾（左手）：八邊形木盾缺一塊＋鐵心
fl = FORE['l']
shield = empty('shield', fl, loc=(-0.02, -0.14, -0.2))
sp = prim('cyl', 'shieldplate', shield, loc=(0, 0, 0), rot=(math.radians(90), 0, 0), scale=(0.19, 0.19, 0.014), seg=8); set_mat(sp, m_wood)
bms = bmesh.new(); bms.from_mesh(sp.data); [bms.verts.remove(v) for v in list(bms.verts) if v.co.x > 0.1 and v.co.z > 0.05]; bms.to_mesh(sp.data); bms.free()
ub = prim('ico', 'shieldboss', shield, loc=(0, -0.02, 0), scale=(0.05, 0.03, 0.05), sub=0); set_mat(ub, m_rust)
