# 符文劍怪物建模工具（在使用者的 Blender 裡 exec 這個檔）：
# 每隻怪物在自己的場景裡建：零件（會動的部位分開、原點在關節）→ 高模（細分＋雕刻細節的位移）→ 低模（減面）→ 共用一張 UV 圖集
# → 從高模烘焙顏色、法線到低模 → 匯出 GLB（零件名稱保留，遊戲照名稱做程序動畫）
import bpy, bmesh, math, os, random, contextlib, io
from mathutils import Vector, Matrix, Euler

OUT = r"D:\Documents\ThorWorkSpace\MR Sword game\assets\models"
os.makedirs(OUT, exist_ok=True)

def scene_for(name):
    sc = bpy.data.scenes.get('mon_' + name)
    if sc:
        for o in list(sc.objects): bpy.data.objects.remove(o, do_unlink=True)
    else:
        sc = bpy.data.scenes.new('mon_' + name)
    bpy.context.window.scene = sc
    sc.render.engine = 'CYCLES'; sc.cycles.samples = 4; sc.cycles.device = 'CPU'
    try: sc.cycles.use_denoising = False
    except Exception: pass
    return sc

def link(o):
    bpy.context.scene.collection.objects.link(o); return o

def empty(name, parent=None, loc=(0, 0, 0)):
    e = bpy.data.objects.new(name, None); e.empty_display_size = 0.05; link(e)
    if parent: e.parent = parent
    e.location = loc; return e

def mesh_from_bm(name, bm, parent=None, loc=(0, 0, 0), rot=(0, 0, 0)):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); link(o)
    if parent: o.parent = parent
    o.location = loc; o.rotation_euler = rot
    for p in me.polygons: p.use_smooth = True
    return o

def prim(kind, name, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), **kw):
    """kind: sphere / cube / cyl / cone / torus。scale 直接套進頂點（零件的原點＝loc＝關節）。offset：頂點相對原點的位移"""
    bm = bmesh.new()
    if kind == 'sphere': bmesh.ops.create_uvsphere(bm, u_segments=kw.get('u', 24), v_segments=kw.get('v', 16), radius=1)
    elif kind == 'ico': bmesh.ops.create_icosphere(bm, subdivisions=kw.get('sub', 3), radius=1)
    elif kind == 'cube': bmesh.ops.create_cube(bm, size=2)
    elif kind == 'cyl': bmesh.ops.create_cone(bm, cap_ends=True, segments=kw.get('seg', 16), radius1=1, radius2=kw.get('r2', 1), depth=2)
    elif kind == 'cone': bmesh.ops.create_cone(bm, cap_ends=True, segments=kw.get('seg', 12), radius1=1, radius2=0, depth=2)
    sx, sy, sz = scale; off = Vector(kw.get('offset', (0, 0, 0)))
    for v in bm.verts: v.co = Vector((v.co.x * sx, v.co.y * sy, v.co.z * sz)) + off
    return mesh_from_bm(name, bm, parent, loc, rot)

def deform(o, fn):
    """fn(Vector) -> Vector：直接改頂點（塑形用）"""
    for v in o.data.vertices: v.co = fn(v.co.copy())

def tex(name, kind='VORONOI', size=0.2, **kw):
    t = bpy.data.textures.get(name) or bpy.data.textures.new(name, kind)
    if kind == 'VORONOI': t.noise_scale = size; t.distance_metric = kw.get('metric', 'DISTANCE')
    elif kind in ('CLOUDS', 'MUSGRAVE', 'MARBLE', 'STUCCI'): t.noise_scale = size
    if hasattr(t, 'noise_depth') and 'depth' in kw: t.noise_depth = kw['depth']
    return t

def sculpt(o, levels=2, disp=()):
    """高模細節：細分 levels 次＋一層層位移（disp = [(texture, strength, mid)]）"""
    m = o.modifiers.new('sub', 'SUBSURF'); m.levels = levels; m.render_levels = levels
    for i, (t, s, mid) in enumerate(disp):
        d = o.modifiers.new('d%d' % i, 'DISPLACE'); d.texture = t; d.strength = s; d.mid_level = mid; d.texture_coords = 'OBJECT' if False else 'LOCAL'
    return o

# ---- 材質：程序節點（只拿來烘焙顏色，遊戲裡用烘好的貼圖）----
def node_mat(name, build):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial'); bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    build(nt, bsdf); return m

def ramp_mat(name, stops, scale=5.0, kind='noise', detail=6, rough=0.7, metal=0.0, emit=None, mix2=None):
    """stops: [(位置, (r,g,b))]；kind：noise／voronoi／wave；mix2：再疊一層 (scale, stops) 的雜訊"""
    def b(nt, bsdf):
        tc = nt.nodes.new('ShaderNodeTexCoord')
        if kind == 'voronoi': n = nt.nodes.new('ShaderNodeTexVoronoi'); n.inputs['Scale'].default_value = scale; outk = 'Distance'
        else: n = nt.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = scale; n.inputs['Detail'].default_value = detail; outk = 'Fac'
        nt.links.new(tc.outputs['Object'], n.inputs['Vector'])
        r = nt.nodes.new('ShaderNodeValToRGB'); el = r.color_ramp.elements
        while len(el) > 1: el.remove(el[-1])
        el[0].position = stops[0][0]; el[0].color = (*stops[0][1], 1)
        for p, c in stops[1:]: e = el.new(p); e.color = (*c, 1)
        nt.links.new(n.outputs[outk], r.inputs[0]); col = r.outputs[0]
        if mix2:
            n2 = nt.nodes.new('ShaderNodeTexNoise'); n2.inputs['Scale'].default_value = mix2[0]; nt.links.new(tc.outputs['Object'], n2.inputs['Vector'])
            r2 = nt.nodes.new('ShaderNodeValToRGB'); e2 = r2.color_ramp.elements
            while len(e2) > 1: e2.remove(e2[-1])
            e2[0].position = mix2[1][0][0]; e2[0].color = (*mix2[1][0][1], 1)
            for p, c in mix2[1][1:]: e = e2.new(p); e.color = (*c, 1)
            nt.links.new(n2.outputs['Fac'], r2.inputs[0])
            mx = nt.nodes.new('ShaderNodeMixRGB'); mx.blend_type = 'MULTIPLY'; mx.inputs[0].default_value = 1
            nt.links.new(col, mx.inputs[1]); nt.links.new(r2.outputs[0], mx.inputs[2]); col = mx.outputs[0]
        nt.links.new(col, bsdf.inputs['Base Color'])
        bsdf.inputs['Roughness'].default_value = rough; bsdf.inputs['Metallic'].default_value = metal
        if emit:
            bsdf.inputs['Emission Color'].default_value = (*emit[0], 1); bsdf.inputs['Emission Strength'].default_value = emit[1]
    return node_mat(name, b)

def set_mat(o, m):
    o.data.materials.clear(); o.data.materials.append(m)

# ---- 烘焙＋匯出 ----
def parts_of(root):
    out = []
    def walk(o):
        if o.type == 'MESH': out.append(o)
        for c in o.children: walk(c)
    walk(root); return out

def bake_export(root, name, tris=4000, size=1024, ratio_min=0.02, emissive_parts=()):
    """每個零件：複製一份高模（套用細分、位移）→ 原本那份減面成低模 → 所有低模共用一張 UV 圖集 → 烘焙顏色、法線 → 換成貼圖材質 → 匯出 GLB"""
    sc = bpy.context.scene; parts = parts_of(root)
    dg = bpy.context.evaluated_depsgraph_get()
    his = {}
    for o in parts:
        hi_me = bpy.data.meshes.new_from_object(o.evaluated_get(dg)); hi = bpy.data.objects.new(o.name + '_HI', hi_me); link(hi)
        hi.matrix_world = o.matrix_world.copy(); his[o.name] = hi
    # 低模：細分 1 次（圓順）＋位移的一半，再減面到預算（依零件面積分配）
    hi_tris = {o.name: sum(len(p.vertices) - 2 for p in his[o.name].data.polygons) for o in parts}; tot = sum(hi_tris.values()) or 1
    for o in parts:
        for md in list(o.modifiers):
            if md.type == 'SUBSURF': md.levels = 1
        lo_me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        o.modifiers.clear(); old = o.data; o.data = lo_me; bpy.data.meshes.remove(old)
        n = sum(len(p.vertices) - 2 for p in o.data.polygons); want = max(48, tris * hi_tris[o.name] / tot)
        if n > want:
            d = o.modifiers.new('dec', 'DECIMATE'); d.ratio = max(ratio_min, want / n)
            me2 = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get())); o.modifiers.clear(); old = o.data; o.data = me2; bpy.data.meshes.remove(old)
        for p in o.data.polygons: p.use_smooth = True
    # 共用 UV 圖集
    bpy.ops.object.select_all(action='DESELECT')
    for o in parts: o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    for o in parts:
        while o.data.uv_layers: o.data.uv_layers.remove(o.data.uv_layers[0])
        o.data.uv_layers.new(name='UV')
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.004, scale_to_bounds=False)
    bpy.ops.uv.pack_islands(margin=0.004, rotate=True)
    bpy.ops.object.mode_set(mode='OBJECT')
    # 圖：顏色＋法線（＋自發光）
    imgs = {}
    for k in ('col', 'nor', 'emi'):
        nm = f'{name}_{k}'; im = bpy.data.images.get(nm)
        if im: bpy.data.images.remove(im)
        im = bpy.data.images.new(nm, size, size, alpha=False, float_buffer=False); im.colorspace_settings.name = 'Non-Color' if k == 'nor' else 'sRGB'; imgs[k] = im
    # 低模先換一個只有「烘焙目標貼圖」的材質（每個低模材質裡放同一張圖、設成 active）
    bake_mat = bpy.data.materials.get(name + '_bake') or bpy.data.materials.new(name + '_bake'); bake_mat.use_nodes = True
    nt = bake_mat.node_tree; nt.nodes.clear(); out = nt.nodes.new('ShaderNodeOutputMaterial'); b = nt.nodes.new('ShaderNodeBsdfPrincipled'); nt.links.new(b.outputs[0], out.inputs[0])
    tn = nt.nodes.new('ShaderNodeTexImage'); nt.nodes.active = tn
    for o in parts: set_mat(o, bake_mat)
    sc.render.bake.use_selected_to_active = True; sc.render.bake.cage_extrusion = 0.03; sc.render.bake.max_ray_distance = 0.08; sc.render.bake.margin = 6
    # 自發光烘焙時強度一律當 1（不然會過曝成白色、失去顏色）；遊戲裡再用 emissiveIntensity 放大
    emi_saved = []
    for m in {sl.material for h in his.values() for sl in h.material_slots if sl.material and sl.material.use_nodes}:
        for n in m.node_tree.nodes:
            if n.type == 'BSDF_PRINCIPLED' and n.inputs['Emission Strength'].default_value > 0:
                emi_saved.append((n, n.inputs['Emission Strength'].default_value)); n.inputs['Emission Strength'].default_value = 1.0
    for k, typ in (('col', 'DIFFUSE'), ('nor', 'NORMAL'), ('emi', 'EMIT')):
        tn.image = imgs[k]
        for i, o in enumerate(parts):
            bpy.ops.object.select_all(action='DESELECT'); his[o.name].select_set(True); o.select_set(True); bpy.context.view_layer.objects.active = o
            kw = dict(type=typ, use_clear=(i == 0))
            if typ == 'DIFFUSE': kw.update(pass_filter={'COLOR'})
            with contextlib.redirect_stdout(io.StringIO()): bpy.ops.object.bake(**kw)
    for n, v in emi_saved: n.inputs['Emission Strength'].default_value = v
    # 遊戲用的材質：貼圖＋（粗糙度、金屬感在遊戲裡設）
    fm = bpy.data.materials.get(name + '_mat') or bpy.data.materials.new(name + '_mat'); fm.use_nodes = True
    nt = fm.node_tree; nt.nodes.clear(); out = nt.nodes.new('ShaderNodeOutputMaterial'); b = nt.nodes.new('ShaderNodeBsdfPrincipled'); nt.links.new(b.outputs[0], out.inputs[0])
    tc = nt.nodes.new('ShaderNodeTexImage'); tc.image = imgs['col']; nt.links.new(tc.outputs[0], b.inputs['Base Color'])
    tnn = nt.nodes.new('ShaderNodeTexImage'); tnn.image = imgs['nor']; nm = nt.nodes.new('ShaderNodeNormalMap'); nt.links.new(tnn.outputs[0], nm.inputs['Color']); nt.links.new(nm.outputs[0], b.inputs['Normal'])
    te = nt.nodes.new('ShaderNodeTexImage'); te.image = imgs['emi']; nt.links.new(te.outputs[0], b.inputs['Emission Color']); b.inputs['Emission Strength'].default_value = 1.0
    b.inputs['Roughness'].default_value = 0.75
    for o in parts: set_mat(o, fm)
    for hi in his.values(): bpy.data.objects.remove(hi, do_unlink=True)
    # 縮小法線、自發光圖（檔案小一點，手機載得快）
    imgs['nor'].scale(size // 2, size // 2); imgs['emi'].scale(256, 256)
    # 匯出
    for o in bpy.data.objects:
        try: o.select_set(False)
        except Exception: pass
    def sel(o):
        o.select_set(True)
        for c in o.children: sel(c)
    sel(root)
    path = os.path.join(OUT, name + '.glb')
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True, use_active_scene=True, export_image_format='JPEG', export_jpeg_quality=80,
                              export_apply=True, export_yup=True, export_texcoords=True, export_normals=True, export_materials='EXPORT')
    tris_out = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in parts)
    return path, tris_out, os.path.getsize(path)

# ==== V0.1.27 低多邊形版匯出（委員會標準：平面著色、不用法線貼圖、頂點色每面色差）====
SMOOTH_OK = ('cape',)   # 只有果凍、披風准平滑
def lowpoly_export(root, name, tris=1200, size=512, jitter=0.07, seed=1):
    import numpy as np
    rnd = random.Random(seed)
    sc = bpy.context.scene; parts = parts_of(root)
    def glows(o):
        for sl in o.material_slots:
            m = sl.material
            if m and m.use_nodes:
                for nd in m.node_tree.nodes:
                    if nd.type == 'BSDF_PRINCIPLED' and nd.inputs['Emission Strength'].default_value > 0.3: return True
        return False
    emi_parts = [o.name for o in parts if glows(o)]
    dg = bpy.context.evaluated_depsgraph_get()
    # 高模（烘焙顏色來源）
    his = {}
    for o in parts:
        hi_me = bpy.data.meshes.new_from_object(o.evaluated_get(dg)); hi = bpy.data.objects.new(o.name + '_HI', hi_me); link(hi); hi.matrix_world = o.matrix_world.copy(); his[o.name] = hi
    hi_tris = {o.name: max(1, sum(len(p.vertices) - 2 for p in his[o.name].data.polygons)) for o in parts}; tot = sum(hi_tris.values())
    # 低模：細分 0、位移減半 → 減面到預算
    for o in parts:
        for md in list(o.modifiers):
            if md.type == 'SUBSURF': md.levels = 0 if not any(k in o.name for k in SMOOTH_OK) else 1
            if md.type == 'DISPLACE': md.strength *= 0.6
        me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get())); o.modifiers.clear(); old = o.data; o.data = me; bpy.data.meshes.remove(old)
        n = sum(len(p.vertices) - 2 for p in o.data.polygons); want = max(16, tris * hi_tris[o.name] / tot)
        if n > want:
            d = o.modifiers.new('dec', 'DECIMATE'); d.ratio = max(0.01, want / n)
            me2 = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get())); o.modifiers.clear(); old = o.data; o.data = me2; bpy.data.meshes.remove(old)
        bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.triangulate(bm, faces=bm.faces[:]); bm.to_mesh(o.data); bm.free()
        smooth = any(k in o.name for k in SMOOTH_OK)
        for p in o.data.polygons: p.use_smooth = smooth
    # 每面顏色：直接用零件原本材質的色階（ColorRamp）隨機取色（不烘焙，比較穩）；有第二層色階就相乘
    def ramp_of(o):
        m = o.material_slots[0].material if o.material_slots else None
        if not (m and m.use_nodes): return None, None, (0.5, 0.5, 0.5)
        rs_ = [n for n in m.node_tree.nodes if n.type == 'VALTORGB']
        b = [n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED']
        base = tuple(b[0].inputs['Base Color'].default_value[:3]) if b else (0.5, 0.5, 0.5)
        return (rs_[0] if rs_ else None), (rs_[1] if len(rs_) > 1 else None), base
    ramps = {o.name: ramp_of(o) for o in parts}
    # 每面一個顏色（取面中心＋三個角的平均）＋色差 ±jitter；朝上的面亮一點、朝下的面暗（凹處髒污的近似）
    fm = bpy.data.materials.get(name + '_lp') or bpy.data.materials.new(name + '_lp'); fm.use_nodes = True
    nt = fm.node_tree; nt.nodes.clear(); out = nt.nodes.new('ShaderNodeOutputMaterial'); b = nt.nodes.new('ShaderNodeBsdfPrincipled'); nt.links.new(b.outputs[0], out.inputs[0])
    vc = nt.nodes.new('ShaderNodeVertexColor'); vc.layer_name = 'Col'; nt.links.new(vc.outputs[0], b.inputs['Base Color']); b.inputs['Roughness'].default_value = 0.85
    for o in parts:
        me = o.data; r1, r2, base = ramps[o.name]
        if 'Col' in me.color_attributes: me.color_attributes.remove(me.color_attributes['Col'])
        ca = me.color_attributes.new('Col', 'BYTE_COLOR', 'CORNER')
        nz = o.matrix_world.to_3x3()
        for p in me.polygons:
            t = min(1, max(0, rnd.gauss(0.5, 0.2)))
            c = list(r1.color_ramp.evaluate(t)[:3]) if r1 else list(base)
            if r2: c2 = r2.color_ramp.evaluate(min(1, max(0, rnd.gauss(0.6, 0.25))))[:3]; c = [a * b for a, b in zip(c, c2)]
            wn = (nz @ p.normal).normalized(); kk = 1 + rnd.uniform(-jitter, jitter) + 0.06 * max(0, wn.z) - 0.18 * max(0, -wn.z)
            c = [min(1, max(0, ch * kk)) for ch in c]
            for li in p.loop_indices: ca.data[li].color_srgb = (c[0], c[1], c[2], 1)   # 我寫的色階數字是照 sRGB 色碼想的 → 成品 sRGB＝色階數字
        me.color_attributes.active_color = ca
        while me.uv_layers: me.uv_layers.remove(me.uv_layers[0])
        set_mat(o, fm)
    for hi in his.values(): bpy.data.objects.remove(hi, do_unlink=True)
    for ob in bpy.data.objects:
        try: ob.select_set(False)
        except Exception: pass
    def sel(o):
        o.select_set(True)
        for c in o.children: sel(c)
    sel(root)
    # 發光零件記在物件自訂屬性（匯出成 glTF extras，遊戲讀 userData.glow）
    for nm in emi_parts: bpy.data.objects[nm]['glow'] = 1
    path = os.path.join(OUT, name + '.glb')
    kw = dict(filepath=path, export_format='GLB', use_selection=True, use_active_scene=True, export_apply=True, export_yup=True, export_texcoords=False, export_normals=True, export_materials='EXPORT', export_extras=True)
    try: bpy.ops.export_scene.gltf(export_vertex_color='ACTIVE', **kw)
    except TypeError: bpy.ops.export_scene.gltf(export_colors=True, **kw)
    tris_out = sum(len(o.data.polygons) for o in parts)
    return path, tris_out, os.path.getsize(path), emi_parts
