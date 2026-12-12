# 全部怪物重建成低多邊形魂系並匯出（主 agent 在 Blender 裡 exec；ONLY 可以只做部分：ONLY = ['knight', ...]）
import math, random, bmesh as B
from mathutils import Vector
BASEDIR = r"C:\Users\ethan\AppData\Local\Temp\claude\s\102817539298\scratchpad\\"
def run(f, seed=None):
    if seed is not None: random.seed(seed)
    exec(open(BASEDIR + f, encoding='utf8').read(), globals())
def objs(prefix, typ=None): return [o for o in bpy.context.scene.objects if o.name.startswith(prefix) and (typ is None or o.type == typ)]
RES = {}
todo = globals().get('ONLY') or ['icehog', 'slime', 'boss', 'lizard', 'mole', 'mirror', 'fairy', 'crow', 'golem', 'bat', 'knight', 'mimic', 'eboss']
for name in todo:
    if name == 'icehog':
        run('build_icehog.py'); bpy.data.objects['icehog'].scale = (1.4, 1.4, 1.4); r = lowpoly_export(bpy.data.objects['icehog'], 'icehog', tris=1000)
    elif name in ('slime', 'boss'):
        run('build_slime2.py'); rt = build_slime2(name, king=(name == 'boss')); r = lowpoly_export(rt, name, tris=700 if name == 'slime' else 2200)
    elif name == 'lizard':
        run('build_lizard.py', 13)
        for o in objs('leg_', 'EMPTY'): o.location.y *= 1.25
        r = lowpoly_export(bpy.data.objects['lizard'], 'lizard', tris=1050)
    elif name == 'mole':
        run('build_mole.py', 17); r = lowpoly_export(bpy.data.objects['mole'], 'mole', tris=1050)
    elif name == 'mirror':
        run('build_mirror2.py'); r = lowpoly_export(bpy.data.objects['mirror'], 'mirror', tris=1800)
    elif name == 'fairy':
        run('build_fairy.py'); body = objs('body', 'EMPTY')[0]; body.scale = (1.2, 1.2, 1.35); body.location.z = 1.4
        for o in objs('wingm_', 'MESH'):
            bm = B.new(); bm.from_mesh(o.data); fs = list(bm.faces); random.seed(len(o.name))
            for f in random.sample(fs, max(1, len(fs) // 7)): bm.faces.remove(f)
            bm.to_mesh(o.data); bm.free()
        r = lowpoly_export(bpy.data.objects['fairy'], 'fairy', tris=900)
    elif name == 'crow':
        run('build_crow.py', 11); crow = bpy.data.objects['crow']; body = [c for c in crow.children][0]; body.scale = (1.6, 1.6, 1.6)
        for nm in ('wing_l', 'wing_r'): objs(nm, 'EMPTY')[0].scale = (0.75, 1.35, 1)
        objs('skull')[0].scale = (0.85, 1.25, 0.9)
        for o in objs('rib', 'MESH'):
            for v in o.data.skin_vertices[0].data: v.radius = (0.01, 0.01)
        crow.scale = (1.3, 1.3, 1.3); body.location.z = 1.5 / 1.3
        r = lowpoly_export(crow, 'crow', tris=600)
    elif name == 'golem':
        run('build_golem.py')
        m_rock = bpy.data.materials['gl_rock']
        # 藍灰本體（#4A5866～#6A7886）、肩背 4 根岩刺（不對稱：左肩少一根）
        r1 = [n for n in m_rock.node_tree.nodes if n.type == 'VALTORGB'][0]; els = r1.color_ramp.elements
        for e, c in zip(els, [(0.2, 0.24, 0.29), (0.29, 0.35, 0.4), (0.36, 0.42, 0.48), (0.42, 0.47, 0.53)]): e.color = (*c, 1)
        bodyo = objs('body', 'MESH')[0]
        for k, (x, y, z, rx, ry) in enumerate(((0.45, 0.2, 0.6, -0.5, 0.4), (-0.3, 0.3, 0.62, -0.6, -0.3), (0.1, 0.4, 0.55, -0.9, 0.1), (0.55, 0.05, 0.45, -0.2, 0.9))):
            sp = prim('cone', 'rockspike%d' % k, bodyo, loc=(x, y, z), rot=(rx, ry, 0), scale=(0.09, 0.09, 0.3), offset=(0, 0, 0.3), seg=4); set_mat(sp, m_rock)
        r = lowpoly_export(bpy.data.objects['golem'], 'golem', tris=2000)
    elif name == 'bat':
        run('build_bat.py')
        # 翼膜不透明暗紫 #2E2238、破 1～2 個洞；毛改切面
        mm = bpy.data.materials['bt_mem']; r1 = [n for n in mm.node_tree.nodes if n.type == 'VALTORGB'][0]
        for e, c in zip(r1.color_ramp.elements, [(0.12, 0.08, 0.15), (0.17, 0.12, 0.21), (0.21, 0.15, 0.25), (0.25, 0.18, 0.29)]): e.color = (*c, 1)
        for o in objs('mem_out_', 'MESH'):
            bm = B.new(); bm.from_mesh(o.data); fs = list(bm.faces); random.seed(3)
            for f in random.sample(fs, max(1, len(fs) // 9)): bm.faces.remove(f)
            bm.to_mesh(o.data); bm.free()
        r = lowpoly_export(bpy.data.objects['bat'], 'bat', tris=650)
    elif name == 'knight':
        run('build_knight.py', 5)
        # 盾縮 20%、偏向身側、缺一角；腰下 4 條撕碎布條；劍刃崩口（缺口用刃上一個小三角切掉——低多邊形下改成刃身少一段寬度）
        sh = objs('shield', 'EMPTY')[0]; sh.scale = (0.8, 0.8, 0.8); sh.location.x -= 0.06
        sp = objs('shieldplate', 'MESH')[0]
        bm = B.new(); bm.from_mesh(sp.data); vs = sorted(bm.verts, key=lambda v: -(v.co.x * 0.7 + v.co.z))[:2]
        for v in vs: v.co *= 0.82
        bm.to_mesh(sp.data); bm.free()
        cloth = bpy.data.materials['kn_cloth']; pel = objs('pelvis', 'EMPTY')[0]
        for k, (x, L, rz) in enumerate(((-0.12, 0.42, 0.1), (-0.03, 0.55, -0.05), (0.07, 0.38, 0.08), (0.15, 0.5, -0.12))):
            bmx = B.new(); a = bmx.verts.new((x - 0.045, -0.2, -0.05)); b2 = bmx.verts.new((x + 0.045, -0.2, -0.05)); c = bmx.verts.new((x + 0.02 + rz * 0.2, -0.22, -0.05 - L)); d = bmx.verts.new((x - 0.03, -0.21, -0.05 - L * 0.8)); bmx.faces.new((a, b2, c, d))
            t = mesh_from_bm('tabard%d' % k, bmx, pel); set_mat(t, cloth); so = t.modifiers.new('sol', 'SOLIDIFY'); so.thickness = 0.008
        r = lowpoly_export(bpy.data.objects['knight'], 'knight', tris=2200)
    elif name == 'mimic':
        run('build_mimic.py')
        mw = bpy.data.materials['mm_wood']; r1 = [n for n in mw.node_tree.nodes if n.type == 'VALTORGB'][0]
        for e, c in zip(r1.color_ramp.elements, [(0.2, 0.15, 0.11), (0.25, 0.19, 0.14), (0.29, 0.23, 0.17), (0.33, 0.26, 0.19)]): e.color = (*c, 1)
        mi = bpy.data.materials['mm_iron']; r2 = [n for n in mi.node_tree.nodes if n.type == 'VALTORGB'][0]
        for e, c in zip(r2.color_ramp.elements, [(0.16, 0.16, 0.17), (0.2, 0.19, 0.19), (0.36, 0.22, 0.14)]): e.color = (*c, 1)
        # 觸手舌：3 條（原本的扁舌換掉）
        for o in objs('tonguem', 'MESH'): bpy.data.objects.remove(o, do_unlink=True)
        tg = objs('tongue', 'EMPTY')[0]; mm2 = bpy.data.materials['mm_mouth']
        for k, ang in enumerate((-0.35, 0.0, 0.4)):
            t = prim('cone', 'tentacle%d' % k, tg, loc=(ang * 0.25, -0.05, 0.02), rot=(math.radians(-70), 0, ang), scale=(0.035, 0.03, 0.22), offset=(0, 0, 0.22), seg=6)
            deform(t, lambda v: Vector((v.x + 0.04 * math.sin(v.z * 14), v.y, v.z))); set_mat(t, mm2)
        r = lowpoly_export(bpy.data.objects['mimic'], 'mimic', tris=1100)
    elif name == 'eboss':
        run('build_eboss.py', 21)
        for o in bpy.context.scene.objects:
            if o.type != 'MESH': continue
            mn = o.data.materials[0].name if o.data.materials else ''
            if mn == 'eb_bas': o.scale = (1.3, 1.3, 1.3)
            elif mn == 'eb_crys' and not o.name.startswith('crys_visor'): o.scale = (1.35, 1.35, 1.35)
        for nm in ('arm_l', 'arm_r'):
            a = objs(nm, 'EMPTY')[0]; a.location.x = math.copysign(0.85, a.location.x)
        # 符文圈：只留細線（不要亮金填色），半徑縮到 1.5 倍腳距
        ring = objs('runering', 'MESH')[0]; ring.scale = (0.85, 0.85, 1)
        for o in [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name.startswith('crys_fist')]: bpy.data.objects.remove(o, do_unlink=True)
        mc = bpy.data.materials['eb_crys']; bn = [n for n in mc.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'][0]; bn.inputs['Emission Strength'].default_value = 0.6
        for nm in ('fist_l', 'fist_r'):
            f = objs(nm, 'EMPTY')[0]
            for k, (rx, ry) in enumerate(((0.3, 0.2), (-0.25, 0.1), (0.05, -0.35))):
                crystal('crys_fist%s%d' % (nm[-1], k), f, (0, 0, 0), 0.09, 0.2, rot=(math.pi + rx, ry, 0))
        r = lowpoly_export(bpy.data.objects['eboss'], 'eboss', tris=3200)
    RES[name] = (r[1], r[2])
print(RES)
