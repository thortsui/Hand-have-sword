# 主角 01 臉部各建模方法：貼上正常膚色後，用同一套鏡頭／燈光／背景重新算圖（正面、3/4、側面）。
# 只讀既有 GLB／npz，不改任何檔；輸出到 <out>/<key>__<row>__<view>.png（透明背景，之後本機用 PIL 拼圖）。
#
# 用法（DGX sword-chars-blender 容器內，Cycles CPU，不需要 Xvfb）：
#   blender -b --python src/face_skin_render.py -- <jobs.json> <out資料夾> [只跑的 key,...]
# jobs.json：{"hero": "<正式主角 GLB>", "jobs": [{"key": "sketch", "rows": [{"name": "a", "kind": "hero", "path": "...glb", "skin": "tex"}]}]}
#   kind：hero（MPFB 主角流程出的整套 GLB，沿用自己的皮膚貼圖）
#         trellis（生成 GLB，"aln" 給相似變換 npz → 放到主角座標）
#         glb（已經在主角座標的 GLB，例如點籠）
#         ict（標準答案頭 npz：V 英雄座標 mm、T、TP）
#         lee（LeePerrySmith.glb＋"tex" 顏色貼圖；自動縮放對到主角頭）
#   skin：tex＝用模型自帶貼圖（再補上跟主角一樣的 SSS）；uniform＝統一膚色（主角臉部貼圖的中位色＋SSS）
# 鏡頭、燈光、背景、曝光全部固定，以正式主角 GLB 的頭部中心為準，所有方法都一樣。
#
# 拼圖（本機系統 python，不用 Blender）：
#   python src/face_skin_render.py compose <算圖資料夾> <輸出資料夾>
#   → <key>_skin.jpg（每種方法橫排三視圖，多個版本就上下排）、all_skin.jpg（8 種上下排，左側中文方法名）
import sys, os, json, math
try:
    import bpy
except ImportError:
    bpy = None

NAMES = [("sketch", "1 打草稿建模法", "正式主角 01-hero.glb"),
         ("contour", "2 Gemini 等高線圖", "雕刻 100% 版"),
         ("depth", "3 單眼深度模型", "雕刻 100% 版"),
         ("trellis", "4 TRELLIS.2 照片轉 3D", "種子 1"),
         ("wrap", "5 TRELLIS 法線貼合", "100% 版"),
         ("nicp", "6 特徵點強化貼合", "TRELLIS NICP 100% 版"),
         ("pd", "7 照片點深度工具", "低多邊形點籠"),
         ("gt", "8 標準答案比對訓練", "ICT 標準答案頭")]
ROWLAB = {("trellis", "a"): "自帶貼圖", ("trellis", "b"): "統一膚色",
          ("gt", "a"): "ICT 標準答案頭（統一膚色）", ("gt", "b"): "LeePerrySmith 掃描頭（自帶貼圖）"}
SKINLAB = {"sketch": "主角皮膚貼圖", "contour": "主角皮膚貼圖", "depth": "主角皮膚貼圖", "wrap": "主角皮膚貼圖",
           "nicp": "主角皮膚貼圖", "pd": "統一膚色", "trellis": "自帶貼圖", "gt": "統一膚色"}
BGC = (186, 186, 188)


def compose(src, dst):
    import glob
    from PIL import Image, ImageDraw, ImageFont
    def font(n):
        for f in (r"C:\Windows\Fonts\msjhbd.ttc", r"C:\Windows\Fonts\msjh.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"):
            if os.path.exists(f): return ImageFont.truetype(f, n)
        return ImageFont.load_default()
    def tile(key, row, view, size):
        im = Image.open(os.path.join(src, "%s__%s__%s.png" % (key, row, view))).convert("RGBA").resize((size, size), Image.LANCZOS)
        b = Image.new("RGB", (size, size), BGC); b.paste(im, mask=im.split()[3]); return b
    views = ("front", "q34", "side"); vlab = ("正面", "3/4", "側面")
    os.makedirs(dst, exist_ok=True)
    f22, f18 = font(22), font(18)
    for key, name, sub in NAMES:
        rows = sorted({os.path.basename(p).split("__")[1] for p in glob.glob(os.path.join(src, key + "__*__front.png"))})
        if not rows:
            print("缺算圖：", key); continue
        S = 500
        W = Image.new("RGB", (S * 3, S * len(rows)), BGC); d = ImageDraw.Draw(W)
        for i, r in enumerate(rows):
            for j, v in enumerate(views):
                W.paste(tile(key, r, v, S), (j * S, i * S))
                d.text((j * S + 12, i * S + 10), vlab[j], fill=(40, 40, 40), font=f18)
            lab = ROWLAB.get((key, r))
            if lab:
                d.text((12, i * S + S - 36), lab, fill=(20, 20, 20), font=f22)
        W.save(os.path.join(dst, key + "_skin.jpg"), quality=85)
        print("存", key + "_skin.jpg", W.size)
    S, LW = 400, 300
    W = Image.new("RGB", (LW + S * 3, S * len(NAMES)), BGC); d = ImageDraw.Draw(W)
    f26 = font(26)
    for i, (key, name, sub) in enumerate(NAMES):
        if not os.path.exists(os.path.join(src, key + "__a__front.png")):
            d.text((16, i * S + S // 2 - 20), name + "（沒有算圖）", fill=(120, 0, 0), font=f26); continue
        d.rectangle([0, i * S, LW - 1, (i + 1) * S - 1], fill=(244, 243, 240))
        d.text((16, i * S + S // 2 - 52), name, fill=(20, 20, 20), font=f26)
        d.text((16, i * S + S // 2 + 2), sub, fill=(70, 70, 70), font=f22)
        d.text((16, i * S + S // 2 + 34), SKINLAB[key], fill=(110, 70, 40), font=f22)
        for j, v in enumerate(views):
            W.paste(tile(key, "a", v, S), (LW + j * S, i * S))
        d.line([0, (i + 1) * S - 1, W.size[0], (i + 1) * S - 1], fill=(255, 255, 255), width=2)
    W.save(os.path.join(dst, "all_skin.jpg"), quality=85)
    print("存 all_skin.jpg", W.size)


if bpy is None:
    if len(sys.argv) >= 4 and sys.argv[1] == "compose":
        compose(sys.argv[2], sys.argv[3])
    else:
        print(__doc__ or "用法見檔頭")
    sys.exit(0)

import numpy as np
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
JOBS = json.load(open(argv[0], encoding="utf-8"))
OUT = argv[1]
ONLY = set(argv[2].split(",")) if len(argv) > 2 and argv[2] else None
os.makedirs(OUT, exist_ok=True)
RES = int(os.environ.get("FS_RES", "720"))
SAMPLES = int(os.environ.get("FS_SAMPLES", "64"))
VIEWS = (("front", 0.0), ("q34", 35.0), ("side", 90.0))
CAM_DIST, LENS = 1.25, 120.0
HIDE = ("sword", "book", "cape", "robe", "scabbard")
SSS_W, SSS_R, SSS_S = 0.2, (1.0, 0.35, 0.2), 0.004


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def world_np(o):
    me = o.data; M = np.array(o.matrix_world)
    V = np.array([v.co[:] for v in me.vertices]).reshape(-1, 3)
    return V @ M[:3, :3].T + M[:3, 3]


def import_glb(p):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.abspath(p))
    return [o for o in bpy.data.objects if o not in before]


def principled(mat):
    if not mat or not mat.use_nodes: return None
    return next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


def add_sss(mat):
    b = principled(mat)
    if not b: return
    b.inputs["Subsurface Weight"].default_value = SSS_W
    b.inputs["Subsurface Radius"].default_value = SSS_R
    b.inputs["Subsurface Scale"].default_value = SSS_S


def hero_ref(path):
    """正式主角：頭部中心（鏡頭目標）、頭頂、鼻尖 y、頭寬、皮膚中位色（線性）"""
    cache = os.path.join(OUT, "_hero_ref.json")
    if os.path.exists(cache):
        return json.load(open(cache, encoding="utf-8"))
    reset(); objs = import_glb(path)
    body = next(o for o in objs if o.type == "MESH" and o.name.lower().endswith("body"))
    P = world_np(body)
    zt = P[:, 2].max()
    H = P[P[:, 2] > zt - 0.150]
    head_c = [0.0, float(np.median(H[:, 1])), zt - 0.115]
    Hh = P[(P[:, 2] > zt - 0.24) & (P[:, 2] < zt - 0.06)]
    eyes = next((o for o in objs if o.type == "MESH" and o.name.lower().endswith("eyes")), None)
    eye_z = float(world_np(eyes)[:, 2].mean()) if eyes else zt - 0.11
    # 皮膚中位色：M_face 的 base color 貼圖，取亮度在中段的像素中位數
    col = [0.62, 0.42, 0.33]
    for m in bpy.data.materials:
        if m.name.startswith("M_face"):
            b = principled(m)
            lk = b.inputs["Base Color"].links if b else []
            if lk and lk[0].from_node.type == "TEX_IMAGE":
                im = lk[0].from_node.image
                px = np.array(im.pixels[:]).reshape(-1, 4)[:, :3]          # Blender 已轉成線性？sRGB 圖 pixels 是原始 sRGB 值
                lum = px.mean(1); sel = px[(lum > 0.25) & (lum < 0.95)]
                srgb = np.median(sel, 0)
                col = [float(((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92) for c in srgb]
                print("皮膚中位色 sRGB", np.round(srgb * 255).astype(int).tolist(), "像素", len(sel))
    ref = dict(head_c=head_c, top=float(zt), nose_y=float(H[:, 1].max()), head_w=float(Hh[:, 0].max() - Hh[:, 0].min()),
               eye_z=eye_z, skin_lin=col)
    json.dump(ref, open(cache, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("HERO_REF", ref)
    return ref


def skin_mat(ref, name="M_skin_uniform"):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = principled(m)
    b.inputs["Base Color"].default_value = (*ref["skin_lin"], 1.0)
    b.inputs["Roughness"].default_value = 0.5
    add_sss(m)
    return m


def flat_mat(name, rgb, rough=0.2):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = principled(m); b.inputs["Base Color"].default_value = (*rgb, 1.0); b.inputs["Roughness"].default_value = rough
    return m


def set_all(objs, mat):
    for o in objs:
        if o.type != "MESH": continue
        o.data.materials.clear(); o.data.materials.append(mat)


def recalc_normals(o):
    import bmesh
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(o.data); bm.free()


def mesh_from(name, V, T, mat, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(V.tolist(), [], T.tolist()); me.update()
    if smooth:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    me.materials.append(mat)
    return o


def build_row(row, ref):
    reset()
    k = row["kind"]
    if k == "hero":
        objs = import_glb(row["path"])
        for o in objs:
            # 2026-12-14：只比對「人物前綴_」後面的部分（books09_body、swordm21_body 的前綴含 book／sword，整隻被藏掉、算出空白圖）
            if o.type == "MESH" and any(h in o.name.lower().split("_", 1)[-1] for h in HIDE):
                o.hide_render = True
        for m in bpy.data.materials:
            if m.name.startswith(("M_face", "M_skin")):
                add_sss(m)
        if row.get("skin") == "uniform":
            sm = skin_mat(ref)
            for o in objs:
                if o.type == "MESH" and o.name.lower().endswith("body"):
                    set_all([o], sm)
    elif k == "trellis":
        objs = import_glb(row["path"])
        A = np.load(row["aln"]); S, R, T = float(A["S"]), A["R"], A["T"]
        M = Matrix.Identity(4)
        for i in range(3):
            for j in range(3):
                M[i][j] = S / 1000.0 * R[i, j]
            M[i][3] = T[i] / 1000.0
        for o in objs:
            if o.parent is None:
                o.matrix_world = M @ o.matrix_world
        bpy.context.view_layer.update()
        for o in objs:
            if o.type == "MESH":
                recalc_normals(o)
                for p in o.data.polygons: p.use_smooth = True
        if row.get("skin") == "uniform":
            set_all(objs, skin_mat(ref))
        else:
            for o in objs:
                for m in (o.data.materials if o.type == "MESH" else []):
                    if m: add_sss(m)
    elif k == "glb":
        objs = import_glb(row["path"])
        set_all(objs, skin_mat(ref))
        for o in objs:
            if o.type == "MESH":
                for a in list(o.data.color_attributes): o.data.color_attributes.remove(a)
    elif k == "ict":
        D = np.load(row["path"])
        V = D["V"].astype(float) / 1000.0; T = D["T"]; TP = D["TP"]
        # 兩眼角中點對到主角眼睛高度（ICT 頭本來就放在主角瞳孔位置，這裡只補主角 GLB 與舊座標的高低差）
        dz = ref["eye_z"] - 1.5975
        V = V + np.array([0, 0, dz])
        skin = (TP == "face") | (TP == "head")
        mesh_from("ict_skin", V, T[skin], skin_mat(ref))
        eye = (TP == "eyeL") | (TP == "eyeR")
        if eye.any():
            mesh_from("ict_eyes", V, T[eye], flat_mat("M_eye", (0.62, 0.58, 0.55), 0.08))
    elif k == "lee":
        objs = import_glb(row["path"])
        meshes = [o for o in objs if o.type == "MESH"]
        P = np.vstack([world_np(o) for o in meshes])
        lo, hi = P.min(0), P.max(0)
        rz = math.radians(row.get("rotz", 180.0))
        Rz = Matrix.Rotation(rz, 4, "Z")
        Pr = (np.array(Rz.to_3x3()) @ (P - (lo + hi) / 2).T).T
        # 縮放：Lee 有肩膀，不能用整體寬；用「頭頂往下 60～240 mm 那一段」的寬對主角同一段的頭寬，疊代幾次收斂
        s = 1.0
        for _ in range(8):
            Q = Pr * s; zt = Q[:, 2].max()
            band = Q[(Q[:, 2] > zt - 0.24) & (Q[:, 2] < zt - 0.06)]
            s *= ref["head_w"] / (band[:, 0].max() - band[:, 0].min())
        Pr = Pr * s
        off = Vector((-(Pr[:, 0].max() + Pr[:, 0].min()) / 2, ref["nose_y"] - Pr[:, 1].max(), ref["top"] - Pr[:, 2].max()))
        M = Matrix.Translation(off) @ Matrix.Scale(s, 4) @ Rz @ Matrix.Translation(Vector(-(lo + hi) / 2))
        for o in objs:
            if o.parent is None: o.matrix_world = M @ o.matrix_world
        if row.get("skin") == "uniform" or not row.get("tex"):
            set_all(meshes, skin_mat(ref))
        else:
            m = bpy.data.materials.new("M_lee"); m.use_nodes = True
            b = principled(m); nt = m.node_tree
            tx = nt.nodes.new("ShaderNodeTexImage"); tx.image = bpy.data.images.load(os.path.abspath(row["tex"]))
            if row.get("flipv", True):
                uv = nt.nodes.new("ShaderNodeUVMap"); sep = nt.nodes.new("ShaderNodeSeparateXYZ"); cmb = nt.nodes.new("ShaderNodeCombineXYZ")
                inv = nt.nodes.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0
                nt.links.new(uv.outputs["UV"], sep.inputs[0]); nt.links.new(sep.outputs[0], cmb.inputs[0])
                nt.links.new(sep.outputs[1], inv.inputs[1]); nt.links.new(inv.outputs[0], cmb.inputs[1])
                nt.links.new(cmb.outputs[0], tx.inputs["Vector"])
            nt.links.new(tx.outputs["Color"], b.inputs["Base Color"])
            b.inputs["Roughness"].default_value = 0.5
            add_sss(m)
            set_all(meshes, m)
        for o in meshes:
            for p in o.data.polygons: p.use_smooth = True
    else:
        raise ValueError(k)


def stage(ref):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"; sc.cycles.samples = SAMPLES; sc.cycles.use_denoising = False            # DGX 的 Blender（debian arm64）沒有 OpenImageDenoise → 用高解析度算圖再縮小去雜訊
    sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = 0.02
    sc.render.threads_mode = "FIXED"; sc.render.threads = int(os.environ.get("FS_THREADS", "16"))
    sc.render.resolution_x = sc.render.resolution_y = RES
    sc.render.film_transparent = True
    sc.view_settings.view_transform = os.environ.get("FS_VT", "AgX"); sc.view_settings.look = os.environ.get("FS_LOOK", "None"); sc.view_settings.exposure = float(os.environ.get("FS_EXPO", "0"))
    w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (0.55, 0.56, 0.58, 1); bg.inputs[1].default_value = 0.2
    hc = Vector(ref["head_c"])
    # 燈固定在世界座標（不跟鏡頭轉）：主光左前上、補光右前、輪廓光後上
    for nm, (az, el), en, size in (("key", (-35, 30), 110, 0.8), ("fill", (50, 5), 35, 1.2), ("rim", (150, 40), 70, 0.6)):
        L = bpy.data.lights.new(nm, "AREA"); L.energy = en; L.size = size
        lo = bpy.data.objects.new(nm, L); sc.collection.objects.link(lo)
        a, e = math.radians(az), math.radians(el)
        lo.location = hc + Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e))) * 1.6
        lo.rotation_euler = (lo.location - hc).to_track_quat("Z", "Y").to_euler()
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.lens = LENS; cam.data.clip_start = 0.05
    return cam, hc


ref = hero_ref(JOBS["hero"])
for job in JOBS["jobs"]:
    if ONLY and job["key"] not in ONLY: continue
    for row in job["rows"]:
        build_row(row, ref)
        cam, hc = stage(ref)
        sc = bpy.context.scene
        for vn, az in VIEWS:
            a = math.radians(az)
            cam.location = hc + Vector((math.sin(a), math.cos(a), 0.0)) * CAM_DIST
            cam.rotation_euler = (hc - cam.location).to_track_quat("-Z", "Y").to_euler()
            sc.render.filepath = os.path.join(OUT, "%s__%s__%s.png" % (job["key"], row["name"], vn))
            bpy.ops.render.render(write_still=True)
            print("RENDER", sc.render.filepath, flush=True)
print("FS_DONE")
