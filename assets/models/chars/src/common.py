# 共用工具：路徑、MPFB 匯入、材質重建（只用 Principled BSDF，glTF 可匯出）
import bpy, os, sys, math

SRC = os.path.dirname(os.path.abspath(__file__))
CHARS = os.path.dirname(SRC)
TEX = os.path.join(SRC, "tex")
PREVIEW = os.path.join(CHARS, "preview")
os.makedirs(TEX, exist_ok=True)
os.makedirs(PREVIEW, exist_ok=True)

MPFB_USER = os.path.join(os.environ["APPDATA"], "Blender Foundation", "Blender", "4.2",
                         "extensions", ".user", "user_default", "mpfb", "data")
MPFB_SYS = os.path.join(os.environ["APPDATA"], "Blender Foundation", "Blender", "4.2",
                        "extensions", "user_default", "mpfb", "data")


def mpfb():
    import importlib
    return importlib.import_module("bl_ext.user_default.mpfb")


def clean_scene():
    bpy.ops.wm.read_homefile(use_empty=True)


def principled(name, base=None, base_color=(0.8, 0.8, 0.8, 1), rough=0.6, metal=0.0,
               normal=None, normal_strength=1.0, emission=None, emission_strength=1.0,
               alpha_from_base=False, rough_img=None, metal_img=None, sheen=0.0,
               sheen_tint=(1, 1, 1, 1), sheen_rough=0.5, tint=None, blend="OPAQUE", normal_scale=None,
               alpha_clip=False, subsurface=0.0, sss_radius=(1.0, 0.35, 0.2), coat=0.0, spec_tint=None):
    """建立一個只有 Principled BSDF + 貼圖的材質。base/normal/emission 可以是 bpy image 或路徑。"""
    def img(x, noncolor=False):
        if x is None:
            return None
        if isinstance(x, str):
            im = bpy.data.images.load(x, check_existing=True)
        else:
            im = x
        if noncolor:
            im.colorspace_settings.name = "Non-Color"
        return im

    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (400, 0)
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(b.outputs[0], out.inputs[0])
    b.inputs["Base Color"].default_value = base_color
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if subsurface > 0:
        b.inputs["Subsurface Weight"].default_value = subsurface
        b.inputs["Subsurface Radius"].default_value = sss_radius
        b.inputs["Subsurface Scale"].default_value = 0.01
    if coat > 0:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.03
    m.use_backface_culling = False
    if sheen > 0:
        b.inputs["Sheen Weight"].default_value = sheen
        b.inputs["Sheen Tint"].default_value = sheen_tint
        b.inputs["Sheen Roughness"].default_value = sheen_rough
    y = 300
    bi = img(base)
    if bi is not None:
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = bi; t.location = (-500, y)
        if tint is not None:
            mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"
            mix.inputs["Factor"].default_value = 1.0
            mix.inputs[7].default_value = tint
            nt.links.new(t.outputs["Color"], mix.inputs[6])
            nt.links.new(mix.outputs[2], b.inputs["Base Color"])
        else:
            nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
        if alpha_from_base:
            if alpha_clip:
                # glTF MASK：1 - (alpha < cutoff)
                cut = 0.5 if alpha_clip is True else float(alpha_clip)
                lt = nt.nodes.new("ShaderNodeMath"); lt.operation = "LESS_THAN"; lt.inputs[1].default_value = cut
                sb = nt.nodes.new("ShaderNodeMath"); sb.operation = "SUBTRACT"; sb.inputs[0].default_value = 1.0
                nt.links.new(t.outputs["Alpha"], lt.inputs[0]); nt.links.new(lt.outputs[0], sb.inputs[1])
                nt.links.new(sb.outputs[0], b.inputs["Alpha"])
            else:
                nt.links.new(t.outputs["Alpha"], b.inputs["Alpha"])
    ri = img(rough_img, True)
    mi = img(metal_img, True)
    if ri is not None or mi is not None:
        # glTF：metallicRoughness 打包在一張圖（G=粗糙、B=金屬）
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = ri or mi; t.location = (-700, 0)
        sep = nt.nodes.new("ShaderNodeSeparateColor"); sep.location = (-300, 0)
        nt.links.new(t.outputs["Color"], sep.inputs[0])
        if ri is not None:
            nt.links.new(sep.outputs[1], b.inputs["Roughness"])
        if mi is not None:
            nt.links.new(sep.outputs[2], b.inputs["Metallic"])
    ni = img(normal, True)
    if ni is not None:
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = ni; t.location = (-500, -300)
        if normal_scale:
            tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-1000, -300)
            mp = nt.nodes.new("ShaderNodeMapping"); mp.location = (-800, -300)
            mp.inputs["Scale"].default_value = (normal_scale, normal_scale, 1)
            nt.links.new(tc.outputs["UV"], mp.inputs["Vector"]); nt.links.new(mp.outputs[0], t.inputs["Vector"])
        nm = nt.nodes.new("ShaderNodeNormalMap"); nm.location = (-200, -300)
        nm.inputs["Strength"].default_value = normal_strength
        nt.links.new(t.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs[0], b.inputs["Normal"])
    ei = img(emission)
    if ei is not None:
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = ei; t.location = (-500, -600)
        nt.links.new(t.outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = emission_strength
    if blend != "OPAQUE":
        m.blend_method = "HASHED" if blend == "HASHED" else "BLEND"
        try:
            m.surface_render_method = "DITHERED" if blend in ("HASHED", "CLIP") else "BLENDED"
        except Exception:
            pass
    return m


def images_in_material(mat):
    out = []
    if mat and mat.node_tree:
        def walk(tree):
            for n in tree.nodes:
                if n.type == "TEX_IMAGE" and n.image:
                    out.append(n.image)
                if n.type == "GROUP" and n.node_tree:
                    walk(n.node_tree)
        walk(mat.node_tree)
    return out


def tri_count(obj):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    me.calc_loop_triangles()
    n = len(me.loop_triangles)
    ev.to_mesh_clear()
    return n


def save(path):
    bpy.ops.wm.save_as_mainfile(filepath=path)


# ---- 角色設定檔：環境變數 CHAR（例如 01、03）→ cfg_<CHAR>.py 的 CFG ----
def char_id():
    return os.environ.get("CHAR", "01")


def load_cfg():
    import importlib
    if SRC not in sys.path:
        sys.path.insert(0, SRC)
    return importlib.import_module("cfg_" + char_id()).CFG


def work(cfg, step):
    """中間檔路徑：src/work/<檔名代號>_<step>.blend"""
    return os.path.join(SRC, "work", cfg["file"] + "_" + step + ".blend")
