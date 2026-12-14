# 打草稿評估：灰模（中性灰黏土、不貼皮膚）正面／側面＋輔助線，跟照片並排；印每條輔助線的誤差（mm）
# 執行（assets/models/chars 底下）：
#   "/c/Program Files/Blender Foundation/Blender 4.2/blender.exe" -b src/work/01-hero_body.blend --python src/face_sketch_eval.py -- s2
#   第 2 個參數 hair＝連頭髮一起拍（預設不拍頭髮，才看得到頭型）
# 輸出 face_sketch/<輪>/：front_guides.png、side_guides.png、compare_s2.png（上排照片正面｜模型正面，下排側面）、errors.json
# 輔助線在 Blender 場景裡是細長方塊（集合 SketchGuides_front／_side），只在這個評估場景建立，不會存進 body.blend、不會匯出到 GLB。
import bpy, os, sys, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("CHAR", "01")
import numpy as np
from mathutils import Vector
from common import load_cfg
import face_sketch as fs

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
TAG = argv[0] if argv else "s2"
SHOW_HAIR = "hair" in argv[1:]
PLANES = "planes" in argv[1:]        # 第 3 步起：EEVEE 側光灰黏土、3/4 視角、大面分界線、頸頦角／下顎角、三排對照
CFG = load_cfg()
SRC = os.path.dirname(os.path.abspath(__file__)); CHARS = os.path.dirname(SRC)
SK = os.path.join(CHARS, os.environ.get("SKETCH_DIR") or "face_sketch"); OUT = os.path.join(SK, TAG); os.makedirs(OUT, exist_ok=True)
G = json.load(open(os.path.join(SK, "guides.json"), encoding="utf-8"))
NAME = CFG["name"]
body = bpy.data.objects[NAME + "_body"]; eyes = bpy.data.objects[NAME + "_eyes"]

# ---- 誤差 ----
E, R, M = fs.guide_errors(body, eyes, G, CFG.get("face_landmarks"))
jaw = E.pop("_jaw"); outline = E.pop("_outline"); ANTHRO_PTS = E.pop("_anthro", None); CROWN = E.pop("_crown", None)
if CROWN: print("== 頭頂剪影（頭頂下 d mm → 全寬 mm；目標見 guides.json head.crown_mm）", CROWN)
print("== 外輪廓誤差（模型 − 輔助線，mm；目標 |誤差| ≤ 1.5）")
for k, v in E.items():
    flag = "" if k.endswith(("_左右差", "_平均", "_平均絕對")) else ("  OK" if abs(v) <= 1.5 or (k == "顴骨到眼線超出臉寬線" and v <= 1.5) else "  !!")
    if PLANES and k == "下顎線 最大": flag = "  （舊量法 nz<−0.55：錐形下顎側面本身朝下，會抓到側面，見下面的底面量法）"
    print("  %-22s %+7.2f%s" % (k, v, flag))
print("== 五官參考線（這一步不動五官，只量）")
for k, v in R.items():
    print("  %-26s %+7.2f" % (k, v))
ANG = {}
if PLANES:
    import face_sketch_planes as fpl
    ANG = fpl.measure_angles(body, G, M)
    jb_strict = fs.jaw_border(body, G["side"]["go"]["y"] + 0.004, G["side"]["me"]["y"] - 0.008, G["side"]["me"]["z"] - 0.015,
                              G["side"]["go"]["z"] + 0.030, nz_cut=-0.80)
    S_ = G["side"]; me_, go_ = S_["me"], S_["go"]
    def _jl(y): return me_["z"] + (y - me_["y"]) * (go_["z"] - me_["z"]) / (go_["y"] - me_["y"])
    dv = [(z - _jl(y)) * 1000 for y, z, _ in jb_strict]
    E["下顎線（底面 nz<-0.8）最大"] = float(max(dv, key=abs)) if dv else float("nan")
    E["下顎線（底面 nz<-0.8）_平均"] = float(np.mean(dv)) if dv else float("nan")
    ANG["jaw_strict"] = [(a, b) for a, b, _ in jb_strict]
    print("== 角度")
    print("  頸頦角（Me→C→脖子 C 下 30 mm，三點）  %.1f°（目標 100～110）" % ANG["cma_3pt"])
    if "cma_lines" in ANG: print("  頸頦角（下巴底面直線 vs 脖子前面直線）  %.1f°" % ANG["cma_lines"])
    if "gonial" in ANG: print("  下顎角（下顎下緣直線 vs 下顎枝後緣直線）  %.1f°（舊量法 A3，只參考；目標 122～126 看 5b 新量法 gonial_stable）" % ANG["gonial"])
    else: print("  下顎角：下顎枝後緣點不夠（%d 點）" % len(ANG.get("ramus_pts", [])))
    try:
        import face_sketch_shapes as _fss
        _g = _fss.gonial_stable(body, G); ANG["gonial_stable"] = _g["angle"]
        print("  下顎角（5b 新量法：側面剪影下緣 vs 後緣，左右平均）  %.1f°（目標 122～126）" % _g["angle"])
    except Exception as _e:
        print("  下顎角新量法失敗", _e)
    print("  下顎線（底面 nz<-0.8）最大 %+.2f、平均 %+.2f" % (E["下顎線（底面 nz<-0.8）最大"], E["下顎線（底面 nz<-0.8）_平均"]))
json.dump(dict(contour=E, features=R, jaw=jaw, angles={k: v for k, v in ANG.items()}, anthro_points=ANTHRO_PTS, crown_mm=CROWN), open(os.path.join(OUT, "errors.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# ---- 場景：灰模 ----
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sh = sc.display.shading
sh.light = "STUDIO"; sh.color_type = "OBJECT"; sh.show_cavity = False; sh.show_object_outline = False
sh.show_specular_highlight = False
sc.display.shading.background_type = "VIEWPORT" if hasattr(sh, "background_type") else None
try:
    sh.background_type = "VIEWPORT"; sh.background_color = (0.80, 0.80, 0.81)
except Exception:
    pass
sc.render.film_transparent = False
if sc.world is None:
    sc.world = bpy.data.worlds.new("W")
sc.world.color = (0.80, 0.80, 0.81)
sc.render.resolution_x = sc.render.resolution_y = 1408
sc.render.resolution_percentage = 100
sc.view_settings.view_transform = "Standard"
for o in sc.objects:
    if o.type == "MESH":
        o.color = (0.62, 0.62, 0.62, 1.0)
        hide = (o.name.endswith("_hair") and not SHOW_HAIR) or o.name.endswith("_proxy")
        o.hide_render = hide
        # 衣服（如果是後面步驟的 blend）不拍
        if not (o.name.startswith(NAME + "_body") or o.name.endswith(("_eyes", "_eyelashes", "_hair"))):
            o.hide_render = True
eyes.color = (0.50, 0.50, 0.52, 1.0)
lash = bpy.data.objects.get(NAME + "_eyelashes")
if lash: lash.hide_render = True

# ---- 輔助線物件 ----
T = 0.0007   # 線寬 0.7 mm
COLS = dict(h=(1.0, 0.82, 0.0), eye=(0.0, 0.85, 1.0), mouth=(1.0, 0.35, 0.78), w=(0.2, 0.95, 0.2), mid=(1.0, 1.0, 1.0),
            ear=(1.0, 0.55, 0.0), jaw=(1.0, 0.15, 0.15), e=(0.7, 0.45, 1.0), back=(0.45, 0.75, 1.0))


def coll(name):
    c = bpy.data.collections.new(name); sc.collection.children.link(c); return c


def bar(c, p0, p1, col, t=T, name="g"):
    """p0→p1 的細長方塊（世界座標）"""
    p0, p1 = Vector(p0), Vector(p1)
    me = bpy.data.meshes.new(name)
    d = p1 - p0; L = d.length
    if L < 1e-6: return
    import bmesh
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); c.objects.link(ob)
    ob.scale = (t, t, L)
    ob.rotation_mode = "QUATERNION"; ob.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d.normalized())
    ob.location = (p0 + p1) / 2
    ob.color = (*col, 1.0)
    return ob


F, S = G["front"], G["side"]
Lz = {k: v["z"] for k, v in F["lines"].items()}
gf = coll("SketchGuides_front"); gs = coll("SketchGuides_side")
YF = 0.40      # 正面輔助線放在臉前面
XS = 0.40      # 側面輔助線放在角色右邊
for k, c in (("vertex", "h"), ("hairline", "h"), ("brow", "h"), ("eye", "eye"), ("sn", "h"), ("mouth", "mouth"), ("chin", "h")):
    bar(gf, (-0.13, YF, Lz[k]), (0.13, YF, Lz[k]), COLS[c], name="F_" + k)
    bar(gs, (XS, -0.12, Lz[k]), (XS, 0.24, Lz[k]), COLS[c], name="S_" + k)
bar(gf, (0, YF, Lz["chin"] - 0.03), (0, YF, Lz["vertex"] + 0.01), COLS["mid"], name="F_mid")
for k, c in (("zy", "w"), ("go", "jaw"), ("chin", "jaw")):
    w = F["widths"][k]
    for sg in (1, -1):
        bar(gf, (sg * w["w"] / 2, YF, w["z"] - 0.012), (sg * w["w"] / 2, YF, w["z"] + 0.012), COLS[c], name="F_" + k)
hw = F["widths"]["head"]["w"] / 2
for sg in (1, -1):
    bar(gf, (sg * hw, YF, Lz["brow"]), (sg * hw, YF, Lz["hairline"] + 0.02), COLS["back"], name="F_head")
cp = F["contour"]
for sg in (1, -1):
    for (za, wa), (zb, wb) in zip(cp[:-1], cp[1:]):
        bar(gf, (sg * wa, YF, za), (sg * wb, YF, zb), COLS["w"], t=0.0005, name="F_contour")
# 側面
bar(gs, (XS, S["back"]["y"], Lz["sn"]), (XS, S["back"]["y"], Lz["hairline"] + 0.02), COLS["back"], name="S_back")
fh = S["forehead"]; z1 = fh["z1"]
bar(gs, (XS, fh["p0"][0], fh["p0"][1]), (XS, fh["p0"][0] - (z1 - fh["p0"][1]) * math.tan(math.radians(fh["deg"])), z1), COLS["w"], name="S_forehead")
me, go, cd = S["me"], S["go"], S["cond"]
bar(gs, (XS, me["y"], me["z"]), (XS, go["y"], go["z"]), COLS["jaw"], name="S_jaw")
bar(gs, (XS, go["y"], go["z"]), (XS, cd["y"], cd["z"]), COLS["jaw"], t=0.0005, name="S_ramus")
er = S["ear"]
ear_back = M["ear"]["back"]
for a, b in (((er["front"], er["top"]), (ear_back, er["top"])), ((er["front"], er["bot"]), (ear_back, er["bot"])),
             ((ear_back, er["top"]), (ear_back, er["bot"]))):
    bar(gs, (XS, a[0], a[1]), (XS, b[0], b[1]), COLS["ear"], name="S_ear")
bar(gs, (XS, er["front"], er["top"] + 0.02), (XS, er["front"], Lz["mouth"]), COLS["ear"], name="S_earfront")
el = S["eline"]; p0 = np.array(el["prn"]); p1 = np.array(el["pg"]); dd = p1 - p0
a = p0 - dd * 0.15; b = p1 + dd * 0.15
bar(gs, (XS, a[0], a[1]), (XS, b[0], b[1]), COLS["e"], name="S_eline")
for k in ("pg", "me", "go"):
    p = S[k]
    bar(gs, (XS, p["y"] - 0.002, p["z"]), (XS, p["y"] + 0.002, p["z"]), (1, 1, 1), t=0.0012, name="S_pt")
    bar(gs, (XS, p["y"], p["z"] - 0.002), (XS, p["y"], p["z"] + 0.002), (1, 1, 1), t=0.0012, name="S_pt")

# ---- 相機（照片構圖：正面瞳距像素跟照片一樣、瞳孔對齊；側面瞳孔→下巴底像素跟照片一樣）----
ez = G["anchor"]["pupil_z"]; ipd = G["anchor"]["ipd"]; py = G["anchor"]["pupil_y"]
PPM_F = 358.0 / ipd
PPM_S = (1093 - 558) / (ez - Lz["chin"])
cam_d = bpy.data.cameras.new("C"); cam_d.type = "ORTHO"; cam_d.clip_end = 10
cam = bpy.data.objects.new("C", cam_d); sc.collection.objects.link(cam); sc.camera = cam


def shoot(view, path):
    if view == "front":
        cam_d.ortho_scale = 1408 / PPM_F
        cam.location = (0.0, 2.0, ez - (704 - 572) / PPM_F)
        cam.rotation_euler = (math.radians(90), 0, math.radians(180))
        gf.hide_render, gs.hide_render = False, True
    else:
        cam_d.ortho_scale = 1408 / PPM_S
        cam.location = (2.0, py - (1080 - 704) / PPM_S, ez - (704 - 558) / PPM_S)
        cam.rotation_euler = (math.radians(90), 0, math.radians(90))
        gf.hide_render, gs.hide_render = True, False
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


fp, sp = os.path.join(OUT, "front_guides.png"), os.path.join(OUT, "side_guides.png")
qp = os.path.join(OUT, "q34_guides.png")
Q34 = 35.0           # 3/4 視角：從正面往角色右轉 35°（對照 01-hero-photo-34R.jpg）
if PLANES:
    # EEVEE：灰黏土＋一盞側光（每個視角都從畫面左上方 60°、仰角 35° 打）＋很弱的環境光；輔助線、分界線用自發光
    try:
        sc.render.engine = "BLENDER_EEVEE_NEXT"
    except TypeError:
        sc.render.engine = "BLENDER_EEVEE"
    try:
        sc.eevee.use_shadows = True; sc.eevee.taa_render_samples = 32
    except Exception:
        pass
    # 世界：相機直接看到的背景是淺灰，照到物體的環境光很弱（陰影面還看得出塊面）
    wt = sc.world; wt.use_nodes = True; nt_ = wt.node_tree
    for nd in list(nt_.nodes): nt_.nodes.remove(nd)
    lp = nt_.nodes.new("ShaderNodeLightPath")
    b1 = nt_.nodes.new("ShaderNodeBackground"); b1.inputs[0].default_value = (0.80, 0.80, 0.81, 1); b1.inputs[1].default_value = 1.0
    b2 = nt_.nodes.new("ShaderNodeBackground"); b2.inputs[0].default_value = (0.80, 0.80, 0.81, 1); b2.inputs[1].default_value = 0.30
    mx = nt_.nodes.new("ShaderNodeMixShader"); wo = nt_.nodes.new("ShaderNodeOutputWorld")
    nt_.links.new(lp.outputs["Is Camera Ray"], mx.inputs[0]); nt_.links.new(b2.outputs[0], mx.inputs[1]); nt_.links.new(b1.outputs[0], mx.inputs[2])
    nt_.links.new(mx.outputs[0], wo.inputs[0])
    clay = bpy.data.materials.new("Clay"); clay.use_nodes = True
    bs = next(nd for nd in clay.node_tree.nodes if nd.type == "BSDF_PRINCIPLED")
    bs.inputs["Base Color"].default_value = (0.42, 0.42, 0.42, 1); bs.inputs["Roughness"].default_value = 0.75
    try: bs.inputs["Specular IOR Level"].default_value = 0.2
    except Exception: pass
    eyem = clay.copy(); next(nd for nd in eyem.node_tree.nodes if nd.type == "BSDF_PRINCIPLED").inputs["Base Color"].default_value = (0.30, 0.30, 0.32, 1)
    for o in sc.objects:
        if o.type == "MESH" and not o.hide_render and o.data.materials:
            m_ = eyem if o is eyes else clay
            for i in range(len(o.data.materials)):
                o.data.materials[i] = m_
    _em = {}
    def emis(col):
        k = tuple(round(c, 3) for c in col)
        if k not in _em:
            m_ = bpy.data.materials.new("E%d" % len(_em)); m_.use_nodes = True; nt = m_.node_tree
            for nd in list(nt.nodes): nt.nodes.remove(nd)
            e_ = nt.nodes.new("ShaderNodeEmission"); e_.inputs[0].default_value = (*col, 1); e_.inputs[1].default_value = 1.0
            ou = nt.nodes.new("ShaderNodeOutputMaterial"); nt.links.new(e_.outputs[0], ou.inputs[0]); _em[k] = m_
        return _em[k]
    for c_ in (gf, gs):
        for o in c_.objects:
            o.data.materials.append(emis(tuple(o.color[:3])))
    # 大面分界線（貼在皮膚上的細管）
    gp = coll("SketchPlaneLines")
    LINE_COL = (0.10, 0.08, 0.55)
    for nm_, poly, _L in fpl.plane_lines(body, CFG, G):
        if _L.get("draw") is False: continue
        cd_ = bpy.data.curves.new("PL", "CURVE"); cd_.dimensions = "3D"; cd_.bevel_depth = 0.00042; cd_.bevel_resolution = 1
        spn = cd_.splines.new("POLY"); spn.points.add(len(poly) - 1)
        for i, p_ in enumerate(poly): spn.points[i].co = (*p_, 1)
        ob_ = bpy.data.objects.new("PL_" + nm_, cd_); gp.objects.link(ob_); cd_.materials.append(emis(LINE_COL))
    sun_d = bpy.data.lights.new("Key", "SUN"); sun_d.energy = 3.0; sun_d.angle = math.radians(4)
    sun = bpy.data.objects.new("Key", sun_d); sc.collection.objects.link(sun)
    sun.rotation_mode = "XYZ"

    KEY_AZ = {0: 55.0, 90: 60.0, "q34": 5.0}     # 主光方位（0＝正前方、90＝角色右），仰角 35°：正面從畫面左、側面從前上方、3/4 從靠鏡頭那側

    def key_from(cam_az):
        a = math.radians(KEY_AZ.get(cam_az, 55.0)); el = math.radians(40)
        d = Vector((math.sin(a) * math.cos(el), math.cos(a) * math.cos(el), math.sin(el)))     # 指向光源
        sun.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()


def shoot_q34(path):
    a = math.radians(Q34)
    cam_d.ortho_scale = 1408 / PPM_F
    c0 = Vector((0.0, py - 0.075, ez - 0.035))
    cam.location = c0 + Vector((math.sin(a), math.cos(a), 0)) * 2.0
    cam.rotation_euler = (math.radians(90), 0, math.radians(180) - a)
    gf.hide_render, gs.hide_render = True, True
    key_from("q34")
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


if PLANES:
    _shoot0 = shoot
    def shoot(view, path):
        key_from(0 if view == "front" else 90)
        _shoot0(view, path)
shoot("front", fp); shoot("side", sp)
if PLANES:
    shoot_q34(qp)

# ---- 標籤、並排（Blender 沒有 PIL → 交給系統 python：face_sketch_guides.py label）----
meta = dict(tag=TAG, E=E, R=R, jaw=jaw, outline=outline, ez=ez, ipd=ipd, py=py, ppm_f=PPM_F, ppm_s=PPM_S, ear_back=M["ear"]["back"],
            planes=PLANES, q34=qp if PLANES else None, q34_deg=Q34, ang={k: ANG[k] for k in ("cma_3pt", "cma_lines", "gonial", "C", "N30", "go_pt", "ramus_pts", "jaw_strict") if k in ANG},
            front=fp, side=sp)
json.dump(meta, open(os.path.join(OUT, "eval_meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
import subprocess
r = subprocess.run(["python", "-X", "utf8", os.path.join(SRC, "face_sketch_guides.py"), "label", OUT], capture_output=True, text=True, encoding="utf-8", errors="replace")
print(r.stdout[-2000:], r.stderr[-2000:])
print("DONE", OUT)
