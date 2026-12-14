# 打草稿第 6 步評估：遊戲用的桌機 GLB（含照片投影膚色、眉毛、虹膜、tearline、eye occlusion、頭髮）Eevee 預覽，跟照片並排
# 用法（在 assets/models/chars 底下）：
#   "/c/Program Files/Blender Foundation/Blender 4.2/blender.exe" -b --python src/face_sketch_s6_eval.py -- [輪 s6] [glb 路徑]
# 輸出 face_sketch/<輪>/：front.png、q34.png、side.png（正交相機，構圖＝照片：正面瞳距 358 px、瞳孔 (704,572)；側面瞳孔→下巴底 535 px；
#   3/4＝往角色右轉 35°，跟 face_sketch_eval 的 q34 一樣）、closeup_eye.png、closeup_nose.png、closeup_mouth.png，
#   最後呼叫系統 python 合成 compare_s6.png（照片｜模型 × 正面／3/4／側面）。
# 打光：柔光棚燈跟著相機（主光前上方偏畫面左、補光、頂光、輪廓光，同 face_eval）；Eevee 16 取樣，不用 Cycles。
import bpy, os, sys, json, math, time, subprocess
from mathutils import Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.dirname(os.path.abspath(__file__)); CHARS = os.path.dirname(SRC)
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
TAG = argv[0] if argv else "s6"
GLB = argv[1] if len(argv) > 1 else os.path.join(CHARS, "01-hero.glb")
OUT = os.path.join(CHARS, "face_sketch", TAG); os.makedirs(OUT, exist_ok=True)
G = json.load(open(os.path.join(CHARS, "face_sketch", "guides.json"), encoding="utf-8"))
ez = G["anchor"]["pupil_z"]; ipd = G["anchor"]["ipd"]; py = G["anchor"]["pupil_y"]
chin = G["front"]["lines"]["chin"]["z"]
RES = 704                                   # 照片 1408 的一半
PPM_F = 358.0 / ipd * RES / 1408
PPM_S = (1093 - 558) / (ez - chin) * RES / 1408

bpy.ops.wm.read_homefile(use_empty=True)
bpy.ops.import_scene.gltf(filepath=GLB)
sc = bpy.context.scene
for o in list(sc.objects):
    if o.type in ("CAMERA", "LIGHT") or not o.name.startswith("hero01"):
        bpy.data.objects.remove(o)
arm = next((o for o in sc.objects if o.type == "ARMATURE"), None)
if arm:
    if arm.animation_data:
        arm.animation_data.action = None
        for tr in arm.animation_data.nla_tracks: tr.mute = True
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"; pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0); pb.scale = (1, 1, 1)
sc.frame_set(0)
for m in bpy.data.materials:
    b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if m.use_nodes else None
    if b and not b.inputs["Alpha"].is_linked and b.inputs["Alpha"].default_value >= 0.999:
        m.blend_method = "OPAQUE"
sc.render.engine = "BLENDER_EEVEE_NEXT"
sc.eevee.taa_render_samples = 16
try:
    sc.eevee.use_shadows = True; sc.eevee.use_raytracing = False
except Exception:
    pass
sc.render.resolution_x = sc.render.resolution_y = RES
sc.render.film_transparent = False
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGB"
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "None"
w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
bg = w.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.75, 0.75, 0.76, 1); bg.inputs[1].default_value = 0.25
cd = bpy.data.cameras.new("cam"); cd.type = "ORTHO"; cd.clip_start = 0.05; cd.clip_end = 10
cam = bpy.data.objects.new("cam", cd); sc.collection.objects.link(cam); sc.camera = cam
rig = bpy.data.objects.new("lightrig", None); sc.collection.objects.link(rig)
KEY_W = 55
def area(name, local, energy, size, color=(1, 1, 1)):
    ld = bpy.data.lights.new(name, "AREA"); ld.energy = energy; ld.size = size; ld.color = color
    lo = bpy.data.objects.new(name, ld); sc.collection.objects.link(lo); lo.parent = rig
    lo.location = local
    lo.rotation_euler = (Vector((0, 0, 0)) - Vector(local)).to_track_quat("-Z", "Y").to_euler()
area("key", (-0.9, -1.1, 0.75), KEY_W, 1.4)
area("fill", (1.0, -1.0, 0.1), KEY_W * 0.3, 1.8, (0.97, 0.98, 1.0))
area("top", (0.0, -0.2, 1.4), KEY_W * 0.2, 1.2)
area("rim", (0.5, 1.2, 0.4), KEY_W * 0.25, 1.0)


def shoot(fname, cam_dir, center, scale):
    """cam_dir：從臉看向相機的單位向量；center：畫面中心（世界）；scale：正交畫面寬（公尺）"""
    cam_dir = Vector(cam_dir).normalized()
    cd.ortho_scale = scale
    cam.location = Vector(center) + cam_dir * 2.0
    cam.rotation_euler = (-cam_dir).to_track_quat("-Z", "Y").to_euler()
    rig.location = Vector(center)
    rig.rotation_euler = (-cam_dir).to_track_quat("Y", "Z").to_euler()
    sc.render.filepath = os.path.join(OUT, fname)
    t = time.time(); bpy.ops.render.render(write_still=True)
    print("渲染 %s %.1f 秒" % (fname, time.time() - t))


S = RES / PPM_F
# 正面：照片瞳孔 (525/883, 572) → 畫面中心 (704, 704) 在瞳孔下 (704−572) px
shoot("front.png", (0, 1, 0), (0.0, py, ez - (704 - 572) / 1408 * 1408 / (358.0 / ipd)), 1408 / (358.0 / ipd))
a = math.radians(35.0)
c0 = Vector((0.0, py - 0.075, ez - 0.035))
shoot("q34.png", (math.sin(a), math.cos(a), 0), c0, 1408 / (358.0 / ipd))
PPM_S0 = (1093 - 558) / (ez - chin)
shoot("side.png", (1, 0, 0), (0.0, py - (1080 - 704) / PPM_S0, ez - (704 - 558) / PPM_S0), 1408 / PPM_S0)
# 近拍
sc.render.resolution_x = sc.render.resolution_y = 512
shoot("closeup_eye.png", (0, 1, 0), (0.031, py, ez + 0.002), 0.040)
shoot("closeup_eye_q34.png", (math.sin(math.radians(30)), math.cos(math.radians(30)), 0), (0.031, py - 0.004, ez + 0.002), 0.040)
shoot("closeup_nose.png", (math.sin(math.radians(30)), math.cos(math.radians(30)), 0.15), (0.0, py + 0.005, ez - 0.035), 0.060)
shoot("closeup_mouth.png", (0, 1, 0), (0.0, py, G["front"]["lines"]["mouth"]["z"] - 0.002), 0.070)
meta = dict(tag=TAG, glb=GLB, ez=ez, ipd=ipd, py=py, ppm_f=358.0 / ipd, ppm_s=PPM_S0, res=RES)
json.dump(meta, open(os.path.join(OUT, "eval_meta_s6.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
r = subprocess.run(["python", "-X", "utf8", os.path.join(SRC, "face_sketch_s6_compare.py"), OUT, TAG], capture_output=True, text=True, encoding="utf-8", errors="replace")
print(r.stdout[-2000:], r.stderr[-2000:])
print("DONE", OUT)
