# 法線／凹凸貼圖實驗：主角貼上各方法的凹凸（高度）貼圖後算圖（網格不動，只改 M_face 材質的法線輸入）
#   鏡頭、燈光、曝光跟 face_skin_render.py 一樣（主光左前上、補光右前、輪廓光後上；120 mm、1.25 m；Standard −1.0），
#   另加一組「換光源」：只有一盞右下方的燈（方位 65°、仰角 −25°），看凹凸在照片沒有的光下是否自然。
#   皮膚：統一膚色 sRGB (181,132,107)（拿掉臉部顏色貼圖，只看形狀／凹凸），保留主角原本的臉部法線貼圖（毛孔）和粗糙度；
#   方法的高度圖（16 位元 PNG，0.5＝0、±16 mm 滿格）→ Bump 節點（Distance 0.032 m），原本的法線貼圖接進 Bump 的 Normal。
#
# 用法（DGX sword-chars-blender 容器，Cycles CPU）：
#   blender-run -b --factory-startup --python face_nrm_render.py -- <hero.glb> <高度圖資料夾> <輸出資料夾> <key,...>
#     高度圖：<資料夾>/<key>_height.png；key＝none 不加凹凸
# 拼圖（fm 容器或本機 python）：python face_nrm_render.py compose <算圖資料夾> <網頁 img 資料夾> <key,...>
import sys, os, json, math
try:
    import bpy
except ImportError:
    bpy = None

NAMES = {"none": "對照組（不加貼圖）", "sfs-hf": "SfS 只取高頻", "freqsep": "頻率分離", "retinex-sfs": "Retinex＋SfS",
         "featcurve": "特徵曲線摺痕", "anat-lib": "解剖細節庫", "stat-transfer": "統計細節轉移", "geo-residual": "幾何殘差烘焙",
         "multi-consensus": "多張照片一致性", "unsharp": "網格高頻加強", "combo": "疊加組合"}
VIEWS = (("front", 0.0, "std"), ("q34", 35.0, "std"), ("side", 90.0, "std"), ("front_re", 0.0, "relight"), ("q34_re", 35.0, "relight"))
VLAB = ("正面", "3/4", "側面", "換光・正面", "換光・3/4")
BGC = (186, 186, 188)


def compose(src, dst, keys):
    from PIL import Image, ImageDraw, ImageFont
    def font(n):
        for f in (r"C:\Windows\Fonts\msjhbd.ttc", r"C:\Windows\Fonts\msjh.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"):
            if os.path.exists(f): return ImageFont.truetype(f, n)
        return ImageFont.load_default()
    S = 300; f20 = font(20); f16 = font(16)
    def row(key):
        W = Image.new("RGB", (S * len(VIEWS), S), BGC)
        for j, (vn, _, _) in enumerate(VIEWS):
            p = os.path.join(src, "%s__%s.png" % (key, vn))
            if not os.path.exists(p): continue
            im = Image.open(p).convert("RGBA")
            w, h = im.size; c = int(min(w, h) * 0.62)          # 裁到臉
            box = ((w - c) // 2, int(h * 0.12), (w - c) // 2 + c, int(h * 0.12) + c)
            im = im.crop(box).resize((S, S), Image.LANCZOS)
            b = Image.new("RGB", (S, S), BGC); b.paste(im, mask=im.split()[3]); W.paste(b, (j * S, 0))
        return W
    os.makedirs(dst, exist_ok=True)
    base = row("none")
    for key in keys:
        if key == "none": continue
        top = 34
        W = Image.new("RGB", (S * len(VIEWS), top + 2 * S + 30), (245, 245, 245)); d = ImageDraw.Draw(W)
        d.text((10, 6), "主角（網格不動）＋「%s」凹凸貼圖　上排：對照組（主角原本的毛孔法線）　下排：加上這個方法" % NAMES.get(key, key), fill=(20, 20, 20), font=f20)
        W.paste(base, (0, top)); W.paste(row(key), (0, top + S))
        for j, t in enumerate(VLAB):
            d.text((j * S + 8, top + 2 * S + 6), t, fill=(60, 60, 60), font=f16)
        W.save(os.path.join(dst, "nrm-%s_skin.jpg" % key), quality=85)
        print("拼圖", key)


if bpy is None:
    if len(sys.argv) >= 5 and sys.argv[1] == "compose":
        compose(sys.argv[2], sys.argv[3], sys.argv[4].split(","))
    sys.exit(0)

import numpy as np
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
HERO, HDIR, OUT, KEYS = argv[0], argv[1], argv[2], argv[3].split(",")
os.makedirs(OUT, exist_ok=True)
RES = int(os.environ.get("FS_RES", "1000")); SAMPLES = int(os.environ.get("FS_SAMPLES", "128"))
CAM_DIST, LENS = 1.25, 120.0
HIDE = ("sword", "book", "cape", "robe", "scabbard")
SKIN_SRGB = (181, 132, 107)


def lin(c):
    c = c / 255.0
    return ((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92


def principled(mat):
    if not mat or not mat.use_nodes: return None
    return next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


def build(key):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.abspath(HERO))
    objs = [o for o in bpy.data.objects if o not in before]
    for o in objs:
        if o.type == "MESH" and any(h in o.name.lower() for h in HIDE): o.hide_render = True
    body = next(o for o in objs if o.type == "MESH" and o.name.lower().endswith("body"))
    W = np.array(body.matrix_world); P = np.array([v.co[:] for v in body.data.vertices]) @ W[:3, :3].T + W[:3, 3]
    zt = P[:, 2].max(); Hh = P[P[:, 2] > zt - 0.150]
    head_c = Vector((0.0, float(np.median(Hh[:, 1])), zt - 0.115))
    col = tuple(lin(c) for c in SKIN_SRGB)
    for m in bpy.data.materials:
        if not m.name.startswith(("M_face", "M_skin")): continue
        b = principled(m)
        if not b: continue
        b.inputs["Subsurface Weight"].default_value = 0.2; b.inputs["Subsurface Radius"].default_value = (1.0, 0.35, 0.2)
        b.inputs["Subsurface Scale"].default_value = 0.004
        nt = m.node_tree
        for l in list(b.inputs["Base Color"].links): nt.links.remove(l)
        b.inputs["Base Color"].default_value = (*col, 1.0)
        if m.name.startswith("M_face") and key != "none":
            hp = os.path.join(HDIR, "%s_height.png" % key)
            img = bpy.data.images.load(os.path.abspath(hp)); img.colorspace_settings.name = "Non-Color"
            tx = nt.nodes.new("ShaderNodeTexImage"); tx.image = img; tx.interpolation = "Cubic"
            bump = nt.nodes.new("ShaderNodeBump"); bump.inputs["Distance"].default_value = 0.032; bump.inputs["Strength"].default_value = 1.0
            prev = b.inputs["Normal"].links[0].from_socket if b.inputs["Normal"].links else None
            nt.links.new(tx.outputs["Color"], bump.inputs["Height"])
            if prev is not None: nt.links.new(prev, bump.inputs["Normal"])
            nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    return head_c


def stage(hc, rig):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = SAMPLES; sc.cycles.use_denoising = False
    sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = 0.02
    sc.render.threads_mode = "FIXED"; sc.render.threads = int(os.environ.get("FS_THREADS", "8"))
    sc.render.resolution_x = sc.render.resolution_y = RES; sc.render.film_transparent = True
    sc.view_settings.view_transform = "Standard"; sc.view_settings.look = "None"; sc.view_settings.exposure = -1.0
    w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (0.55, 0.56, 0.58, 1); bg.inputs[1].default_value = 0.2 if rig == "std" else 0.12
    for o in [o for o in sc.objects if o.type == "LIGHT"]: bpy.data.objects.remove(o)
    lights = (("key", (-35, 30), 110, 0.8), ("fill", (50, 5), 35, 1.2), ("rim", (150, 40), 70, 0.6)) if rig == "std" else (("re", (65, -25), 150, 0.6),)
    for nm, (az, el), en, size in lights:
        L = bpy.data.lights.new(nm, "AREA"); L.energy = en; L.size = size
        lo = bpy.data.objects.new(nm, L); sc.collection.objects.link(lo)
        a, e = math.radians(az), math.radians(el)
        lo.location = hc + Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e))) * 1.6
        lo.rotation_euler = (lo.location - hc).to_track_quat("Z", "Y").to_euler()
    cam = sc.camera
    if cam is None:
        cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.lens = LENS; cam.data.clip_start = 0.05
    return cam


for key in KEYS:
    hc = build(key)
    for vn, az, rig in VIEWS:
        cam = stage(hc, rig)
        a = math.radians(az)
        cam.location = hc + Vector((math.sin(a), math.cos(a), 0.0)) * CAM_DIST
        cam.rotation_euler = (hc - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc = bpy.context.scene
        sc.render.filepath = os.path.join(OUT, "%s__%s.png" % (key, vn))
        bpy.ops.render.render(write_still=True)
        print("RENDER", sc.render.filepath, flush=True)
print("NRM_RENDER_DONE")
