# -*- coding: utf-8 -*-
# 檢查用算圖（不是評分）：參考視角＋側面＋3/4 背面，燈光照 bench（主光／補光跟著相機、灰環境光），頂點色照 three.js 乘進底色。
#   blender -b --factory-startup --python render_views.py -- <模型> <entries/<id>.json> <輸出前綴> [--res 384] [--spp 24]
# 輸出 <前綴>_ref.png、_side.png、_back.png
import bpy, sys, json, math
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
SRC, ENT, PRE = a[0], a[1], a[2]
RES = int(a[a.index("--res") + 1]) if "--res" in a else 384
SPP = int(a[a.index("--spp") + 1]) if "--spp" in a else 24
cam = json.load(open(ENT, encoding="utf8"))["camera"]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
for o in list(bpy.context.scene.objects):
    if o.type in ("CAMERA", "LIGHT"): bpy.data.objects.remove(o, do_unlink=True)
for ob in bpy.context.scene.objects:
    if ob.type != "MESH" or not ob.data.color_attributes: continue
    ca = ob.data.color_attributes; name = ca.get("Color").name if ca.get("Color") else ca[0].name
    for sl in ob.material_slots:
        mat = sl.material
        if not mat or not mat.use_nodes: continue
        nt = mat.node_tree
        if any(n.type in ("VERTEX_COLOR", "ATTRIBUTE") for n in nt.nodes): continue
        bs = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bs is None: continue
        inp = bs.inputs["Base Color"]; vc = nt.nodes.new("ShaderNodeVertexColor"); vc.layer_name = name
        mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs[0].default_value = 1.0
        if inp.is_linked: nt.links.new(inp.links[0].from_socket, mx.inputs[6])
        else: mx.inputs[6].default_value = inp.default_value
        nt.links.new(vc.outputs["Color"], mx.inputs[7]); nt.links.new(mx.outputs[2], inp)

sc = bpy.context.scene
loc0, tgt = Vector(cam["loc"]), Vector(cam["target"]); lens = cam["lens"]
cd = bpy.data.cameras.new("c"); cd.lens = lens; cd.sensor_width = 36; cd.sensor_fit = "HORIZONTAL"; cd.clip_start = 0.01; cd.clip_end = 5000
co = bpy.data.objects.new("c", cd); sc.collection.objects.link(co); sc.camera = co
lights = []
def sun(name):
    ld = bpy.data.lights.new(name, "SUN"); ld.angle = math.radians(3); lo = bpy.data.objects.new(name, ld); sc.collection.objects.link(lo); return lo
key, fill = sun("key"), sun("fill"); key.data.energy = 3.0; fill.data.energy = 0.9
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
bgn = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND"); bgn.inputs[0].default_value = (0.42, 0.42, 0.45, 1); bgn.inputs[1].default_value = 0.7
sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = SPP; sc.cycles.seed = 0; sc.cycles.use_denoising = False
sc.render.film_transparent = True; sc.view_settings.view_transform = "Standard"
sc.render.resolution_x = sc.render.resolution_y = RES; sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"

def shoot(rot_deg, tag):
    d = loc0 - tgt; c, s = math.cos(math.radians(rot_deg)), math.sin(math.radians(rot_deg))
    d = Vector((d.x * c - d.y * s, d.x * s + d.y * c, d.z)); loc = tgt + d
    f = (tgt - loc).normalized(); r = f.cross(Vector((0, 0, 1))).normalized(); u = r.cross(f)
    co.location = loc; co.rotation_euler = f.to_track_quat("-Z", "Y").to_euler()
    key.rotation_euler = (f + 0.55 * r - 0.75 * u).normalized().to_track_quat("-Z", "Y").to_euler()
    fill.rotation_euler = (f - 0.8 * r - 0.2 * u).normalized().to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = PRE + "_" + tag + ".png"; bpy.ops.render.render(write_still=True)

shoot(0, "ref"); shoot(90, "side"); shoot(150, "back")
