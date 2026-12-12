exec(open(r"C:\Users\ethan\AppData\Local\Temp\claude\s\102817539298\scratchpad\bmon.py", encoding="utf8").read())
exec(open(r"C:\Users\ethan\AppData\Local\Temp\claude\s\102817539298\scratchpad\bmon_rock.py", encoding="utf8").read())
# 鏡面魔像：高 2.5 m、原點在腳底、公尺；-Y 朝前。黑曜石骨架嵌著一片片打磨的鏡面（零件名 mirror*，遊戲裡染成被打的元素色、真的反光）、板縫發光（名 seam*）
sc = scene_for('mirror'); sc.world = bpy.data.worlds.get('mon_world')
l = bpy.data.lights.get('kr') or bpy.data.lights.new('kr', 'SUN'); l.energy = 3.5; o = bpy.data.objects.new('key', l); sc.collection.objects.link(o); o.rotation_euler = (math.radians(50), math.radians(15), math.radians(-35))
root = empty('mirror')
m_obs = ramp_mat('mr_obs', [(0.0, (0.01, 0.01, 0.015)), (0.6, (0.04, 0.04, 0.06)), (1.0, (0.1, 0.1, 0.13))], scale=6, rough=0.35, metal=0.3)
m_mir = ramp_mat('mr_mir', [(0.0, (0.55, 0.6, 0.68)), (1.0, (0.82, 0.86, 0.92))], scale=3, rough=0.08, metal=1.0)
m_seam = ramp_mat('mr_seam', [(0.0, (0.25, 0.6, 1.0)), (1.0, (0.5, 0.8, 1.0))], scale=3, rough=0.2, emit=((0.3, 0.65, 1.0), 5))
def shard(name, parent, loc, scale, rot=(0, 0, 0), seed=1, mat=None, npts=10):
    o = hull_rock(name, parent, loc, (scale[0] * 1.05, scale[1] * 1.05, scale[2] * 1.45), seed, mat or m_obs, npts=max(12, npts), rot=rot)
    for md in list(o.modifiers):
        if md.type == 'DISPLACE': o.modifiers.remove(md)
    return o
def panel(name, parent, loc, w, h, rot=(0, 0, 0)):
    # 鏡片：薄的六邊形板（斜角邊），外面一圈發光縫
    bm = bmesh.new(); pts = [(math.cos(a) * w, math.sin(a) * h) for a in [i / 6 * math.tau + math.pi / 6 for i in range(6)]]   # 六角鏡片
    vs = [bm.verts.new((x, 0, z)) for x, z in pts]; f = bm.faces.new(vs)
    r = bmesh.ops.extrude_face_region(bm, geom=[f]); [setattr(v, 'co', v.co + Vector((0, 0.025, 0))) for v in r['geom'] if isinstance(v, bmesh.types.BMVert)]
    o = mesh_from_bm(name, bm, parent, loc, rot); set_mat(o, m_mir)
    for p in o.data.polygons: p.use_smooth = False
    b = o.modifiers.new('bev', 'BEVEL'); b.width = 0.012; b.segments = 2
    return o
pelvis = empty('pelvis', root, loc=(0, 0, 1.05))
body = empty('body', pelvis, loc=(0, 0, 0.1))
shard('torso', body, (0, 0.05, 0.5), (0.5, 0.32, 0.55), seed=3, npts=18)
panel('mirror_chest', body, (0, -0.3, 0.55), 0.3, 0.34, rot=(0.12, 0, 0))
panel('mirror_belly', body, (0, -0.22, 0.12), 0.2, 0.14, rot=(-0.1, 0, 0))
shard('hips', pelvis, (0, 0.02, -0.05), (0.38, 0.26, 0.2), seed=4)
head = empty('head', body, loc=(0, -0.05, 1.12))
shard('skull', head, (0, 0, 0), (0.2, 0.2, 0.22), seed=5, npts=12)
panel('mirror_face', head, (0, -0.18, 0.0), 0.13, 0.14, rot=(0.15, 0, 0))
eye = prim('sphere', 'eye', head, loc=(0, -0.22, 0.03), scale=(0.05, 0.02, 0.02), u=12, v=8); set_mat(eye, m_seam)
for s, nm in ((-1, 'l'), (1, 'r')):
    arm = empty('arm_' + nm, body, loc=(s * 0.55, 0, 0.85))
    shard('shoulder_' + nm, arm, (s * 0.12, 0, 0), (0.25, 0.24, 0.2), seed=6 + s, npts=12)
    panel('mirror_sh_' + nm, arm, (s * 0.22, -0.02, 0.12), 0.14, 0.16, rot=(0, s * -0.9, 0))
    shard('upper_' + nm, arm, (s * 0.2, 0, -0.38), (0.13, 0.13, 0.28), seed=8 + s, npts=10)
    fore = empty('fore_' + nm, arm, loc=(s * 0.22, 0, -0.68))
    shard('forearm_' + nm, fore, (0, -0.02, -0.25), (0.17, 0.17, 0.3), seed=10 + s, npts=12)
    panel('mirror_arm_' + nm, fore, (s * 0.12, -0.08, -0.25), 0.12, 0.22, rot=(0, s * -0.6, 0))
    shard('fist_' + nm, fore, (0, -0.04, -0.6), (0.17, 0.17, 0.15), seed=12 + s, npts=12)
    leg = empty('leg_' + nm, pelvis, loc=(s * 0.22, 0, -0.15))
    shard('thigh_' + nm, leg, (0, 0, -0.25), (0.17, 0.17, 0.27), seed=14 + s, npts=10)
    shin = empty('shin_' + nm, leg, loc=(0, 0, -0.5))
    shard('calf_' + nm, shin, (0, 0, -0.18), (0.15, 0.15, 0.22), seed=16 + s, npts=10)
    shard('foot_' + nm, shin, (0, -0.06, -0.38), (0.17, 0.26, 0.08), seed=18 + s, npts=10)
    panel('mirror_shin_' + nm, shin, (0, -0.14, -0.15), 0.09, 0.15, rot=(0.1, 0, 0))
