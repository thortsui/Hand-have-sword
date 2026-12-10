# 臉部評估渲染（逐項修改循環用）：拍 01 主角臉部正面＋右側面，構圖對齊概念圖 01-hero-details-d.jpg 上排兩格
# 用法（在 assets/models/chars 底下）：
#   "/c/Program Files/Blender Foundation/Blender 4.2/blender.exe" -b --python src/face_eval.py -- <輪次> [glb路徑]
#   輪次例如 0、1、12 → face_loop/r00、r01、r12；預設拍 01-hero.glb（遊戲實際用的桌機版）
# 輸出 face_loop/rNN/front.png、side.png（512×512），最後自動呼叫系統 python 跑 face_compare.py 產生 compare.png
# 為什麼用 GLB：最終成品（含減面、貼圖壓縮、骨架靜止姿勢），載入只要約 2 秒，比 .blend 中間檔準也快
# Eevee 低取樣（16），不用 Cycles；一次只開一個 Blender（筆電會過熱）
import bpy, os, sys, math, subprocess, time
from mathutils import Vector

T0 = time.time()
SRC = os.path.dirname(os.path.abspath(__file__))
CHARS = os.path.dirname(SRC)
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
RN = "r%02d" % int(argv[0]) if argv else "r00"
GLB = argv[1] if len(argv) > 1 else os.path.join(CHARS, "01-hero.glb")
OUT = os.path.join(CHARS, "face_loop", RN)
os.makedirs(OUT, exist_ok=True)
PFX = "hero01_"

# ---- 構圖參數（從概念圖量的，比例＝畫面高度的位置，0＝上緣）----
LENS = 85                      # 概念圖像中長焦人像
FRONT = dict(eye=0.34, chin=0.86)            # 正面：眼睛高度、下巴底
SIDE = dict(eye=0.33, chin=0.83, nose=0.075)  # 側面：另外鼻尖在畫面左側 7.5%
SAMPLES = 16
KEY_W = 55                      # 主光瓦數（其他燈按比例）；用 face_compare 的亮度數字對齊概念圖

bpy.ops.wm.read_homefile(use_empty=True)
bpy.ops.import_scene.gltf(filepath=GLB)
sc = bpy.context.scene
for o in list(sc.objects):
    if o.type in ("CAMERA", "LIGHT") or not o.name.startswith(PFX):
        bpy.data.objects.remove(o)       # 匯入時多出的東西（例如 Icosphere）一律拿掉
    elif o.name.endswith("_proxy"):
        o.hide_render = True

# 靜止姿勢（不要停在任何動作的某一格）
arm = next((o for o in sc.objects if o.type == "ARMATURE"), None)
if arm:
    if arm.animation_data:
        arm.animation_data.action = None
        for tr in arm.animation_data.nla_tracks: tr.mute = True
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"; pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0); pb.scale = (1, 1, 1)
sc.frame_set(0)
# glTF 匯入的材質都是 HASHED，低取樣時衣領會有顆粒、看起來半透明；沒接 Alpha 的材質改成不透明（只影響這張評估圖）
for m in bpy.data.materials:
    b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if m.use_nodes else None
    if b and not b.inputs["Alpha"].is_linked and b.inputs["Alpha"].default_value >= 0.999:
        m.blend_method = "OPAQUE"
dg = bpy.context.evaluated_depsgraph_get()

def world_verts(name):
    o = bpy.data.objects[PFX + name].evaluated_get(dg)
    me = o.to_mesh(); mw = o.matrix_world
    vs = [mw @ v.co for v in me.vertices]
    o.to_mesh_clear(); return vs

# ---- 量臉部關鍵點（角色面向 +Y）----
ev = world_verts("eyes")
eye_z = sum(v.z for v in ev) / len(ev)
eye_y = max(v.y for v in ev)
mid = [v for v in world_verts("body") if abs(v.x) < 0.008 and eye_z - 0.20 < v.z < eye_z + 0.02]
nose = max((v for v in mid if v.z > eye_z - 0.08), key=lambda v: v.y)           # 鼻尖
chin_f = max((v for v in mid if eye_z - 0.16 < v.z < eye_z - 0.085), key=lambda v: v.y)  # 下巴最前點
chin_z = min(v.z for v in mid if v.y > chin_f.y - 0.015)                          # 下巴底
print("量測 眼 z=%.4f 鼻尖 y=%.4f z=%.4f 下巴底 z=%.4f 眼到下巴 %.1f mm" % (eye_z, nose.y, nose.z, chin_z, (eye_z - chin_z) * 1000))
# r04：臉型比例。嘴角高度＝眼睛下方 70.4 mm（build_body 量的嘴唇面最外側點；嘴這幾輪沒動）
# 臉寬＝該高度 ±1.5 mm 的身體頂點最外側 |x| × 2（正面輪廓）；下巴正面寬＝下巴最前點高度、從正前方打射線、表面法線 y > 0.6 且跟中線連續的寬度
_bv = world_verts("body")
_mz = eye_z - 0.0704
_fw = 2 * max(abs(v.x) for v in _bv if abs(v.z - _mz) < 0.0015 and v.y > eye_y - 0.10)
_ec = eye_z - chin_z
_bo = bpy.data.objects[PFX + "body"].evaluated_get(dg); _bme = _bo.to_mesh()
from mathutils.bvhtree import BVHTree as _BVH
_tr = _BVH.FromPolygons([_bo.matrix_world @ v.co for v in _bme.vertices], [list(p.vertices) for p in _bme.polygons])
_bo.to_mesh_clear()
_ok = set()
for _i in range(-80, 81):
    _h = _tr.ray_cast(Vector((_i * 0.0005, chin_f.y + 0.2, chin_f.z)), Vector((0, -1, 0)))
    if _h[0] is not None and _h[1].y > 0.6: _ok.add(_i)
_l = _r = 0
while -_l - 1 in _ok: _l += 1
while _r + 1 in _ok: _r += 1
# r05：比例一律用「全寬 ÷ 瞳距」（瞳距＝兩顆眼球中心距離）
_er = [v for v in ev if v.x > 0]; _el = [v for v in ev if v.x < 0]
IPD = ((sum(_er, Vector()) / len(_er)) - (sum(_el, Vector()) / len(_el))).length
CHIN_W = (_l + _r) * 0.0005
# 下巴底平台：正面看下巴底輪廓（每 1 mm 一格最低 z），比最低點高不到 1 mm 的連續寬度
_bot = {}
for v in _bv:
    if v.y > chin_f.y - 0.02 and abs(v.x) < 0.03 and v.z < chin_f.z:
        k = int(round(v.x / 0.001)); _bot[k] = min(_bot.get(k, 9.0), v.z)
def _run(sg):                                            # 從中線往外，網格疏的空格跳過，碰到高出 1 mm 的格就停
    n = 0; k = sg
    while abs(k) < 30:
        if k in _bot:
            if _bot[k] >= chin_z + 0.001: break
            n = abs(k)
        k += sg
    return n
print("下巴底平台（離最低點 1 mm 內）寬 %d mm" % (_run(-1) + _run(1)))
print("臉型 嘴角高度臉寬 %.1f mm ÷ 眼到下巴 %.1f mm = %.3f（半寬 %.3f）；下巴正面寬 %.1f mm；下巴最前 y=%.4f"
      % (_fw * 1000, _ec * 1000, _fw / _ec, _fw / 2 / _ec, (_l + _r) * 0.5, chin_f.y))

# ---- 渲染設定 ----
sc.render.engine = "BLENDER_EEVEE_NEXT"
sc.eevee.taa_render_samples = SAMPLES
try:
    sc.eevee.use_shadows = True; sc.eevee.use_raytracing = False
    sc.eevee.shadow_ray_count = 1; sc.eevee.shadow_step_count = 4
except Exception:
    pass
sc.render.resolution_x = sc.render.resolution_y = 512
sc.render.resolution_percentage = 100
sc.render.film_transparent = True       # 背景之後在 face_compare.py 用概念圖的淺灰 (192,190,191) 補
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "None"
w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
bg = w.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.6, 0.6, 0.62, 1); bg.inputs[1].default_value = 0.2

cd = bpy.data.cameras.new("cam"); cd.lens = LENS; cd.sensor_fit = "VERTICAL"; cd.sensor_height = 36
cd.clip_start = 0.05
cam = bpy.data.objects.new("cam", cd); sc.collection.objects.link(cam); sc.camera = cam

# 柔和攝影棚燈：跟著相機轉（每個鏡頭都是「主光前上方偏畫面左、柔光補光、淡輪廓光」）
rig = bpy.data.objects.new("lightrig", None); sc.collection.objects.link(rig)
def area(name, local, energy, size, color=(1, 1, 1)):
    ld = bpy.data.lights.new(name, "AREA"); ld.energy = energy; ld.size = size; ld.color = color
    lo = bpy.data.objects.new(name, ld); sc.collection.objects.link(lo); lo.parent = rig
    lo.location = local
    lo.rotation_euler = (Vector((0, 0, 0)) - Vector(local)).to_track_quat("-Z", "Y").to_euler()
    return lo
# rig 的局部座標：-Y＝朝相機（相機在 rig 的 -Y 方向），+X＝畫面右，+Z＝上
area("key", (-0.9, -1.1, 0.75), KEY_W, 1.4)                 # 主光：前上方偏畫面左，大柔光箱
area("fill", (1.0, -1.0, 0.1), KEY_W * 0.3, 1.8, (0.97, 0.98, 1.0))  # 補光：畫面右，弱
area("top", (0.0, -0.2, 1.4), KEY_W * 0.2, 1.2)                    # 頂光：頭髮輪廓
area("rim", (0.5, 1.2, 0.4), KEY_W * 0.25, 1.0)                     # 背後淡輪廓

def shoot(fname, cam_dir, center, H):
    """cam_dir：從臉看向相機的水平單位向量；center：畫面中心的世界座標；H：在 center 深度的畫面高度（公尺）"""
    d = H * LENS / 36.0
    cam.location = center + cam_dir * d
    q = (-cam_dir).to_track_quat("-Z", "Y")
    cam.rotation_euler = q.to_euler()
    rig.location = center
    rig.rotation_euler = (Vector((0, 0, 0)) - cam_dir).to_track_quat("Y", "Z").to_euler()  # rig 的 +Y 指向遠離相機
    sc.render.filepath = os.path.join(OUT, fname)
    t = time.time(); bpy.ops.render.render(write_still=True)
    print("渲染 %s %.1f 秒" % (sc.render.filepath, time.time() - t))

# 正面：相機在 +Y，畫面中心在眼睛下方
Hf = (eye_z - chin_z) / (FRONT["chin"] - FRONT["eye"])
cz = eye_z - (0.5 - FRONT["eye"]) * Hf

# r05：三個比例（全寬 ÷ 瞳距）
#   嘴角全寬（正面畫面）：相機實際位置（透視）往嘴角高度那一排打射線，第一個碰到的是身體皮膚、從中線連續的寬度，
#     換成畫面上的寬度 ÷ 畫面上的瞳距（衣領擋住的部分不算，跟看圖量的一樣）；另外印 3D 正面輪廓（不管衣領）
#   下巴寬：下巴最前點高度、正面朝前（法線 y > 0.6）的連續寬度；眼睛到下巴：眼睛高度 − 下巴底
from bpy_extras.object_utils import world_to_camera_view as _w2c
_camloc = Vector((0, eye_y, cz)) + Vector((0, 1, 0)) * (Hf * LENS / 36.0)
cam.location = _camloc; cam.rotation_euler = (Vector((0, -1, 0))).to_track_quat("-Z", "Y").to_euler()
bpy.context.view_layer.update()
_trees = []
for _o in sc.objects:
    if _o.type != "MESH" or _o.hide_render: continue
    _oe = _o.evaluated_get(dg); _m = _oe.to_mesh()
    _trees.append((_o.name, _BVH.FromPolygons([_oe.matrix_world @ v.co for v in _m.vertices], [list(p.vertices) for p in _m.polygons])))
    _oe.to_mesh_clear()
def _first(target):
    d = (target - _camloc).normalized(); best = None
    for n_, t_ in _trees:
        h = t_.ray_cast(_camloc, d)
        if h[0] is not None and (best is None or h[3] < best[1]): best = (n_, h[3], h[0])
    return best
def _vis_width(z):
    ok = {}
    for i in range(-160, 161):
        h = _first(Vector((i * 0.0005, eye_y - 0.03, z)))
        if h and h[0] == PFX + "body": ok[i] = h[2]
    l = r = 0
    while -l - 1 in ok: l += 1
    while r + 1 in ok: r += 1
    if not ok or 0 not in ok: return 0.0
    pl = _w2c(sc, cam, ok[-l]); pr = _w2c(sc, cam, ok[r])
    return (pr.x - pl.x)
_pe = [_w2c(sc, cam, sum(_e, Vector()) / len(_e)) for _e in (_el, _er)]
_ipd_img = _pe[1].x - _pe[0].x
_mw_img = _vis_width(_mz)
print("比例（全寬 ÷ 瞳距 %.1f mm）：嘴角全寬 %.2f（正面畫面，衣領擋住不算；3D 輪廓 %.1f mm = %.2f）｜下巴寬 %.1f mm = %.2f｜眼睛到下巴 %.1f mm = %.2f"
      % (IPD * 1000, _mw_img / _ipd_img, _fw * 1000, _fw / IPD, CHIN_W * 1000, CHIN_W / IPD, _ec * 1000, _ec / IPD))
# 側面：下巴底 → 下顎角（耳垂正下方往前 10 mm、往下 33 mm 的輪廓點）直線，跟脖子前緣的夾角
try:
    _bvs = world_verts("body")
    _ear = [v for v in _bvs if v.x < -0.07 and 0.03 < v.y < 0.08 and eye_z - 0.07 < v.z < eye_z - 0.03]
    _lobe = min(_ear, key=lambda v: v.z)
    _gy = _lobe.y + 0.010
    _gz = min(v.z for v in _bvs if abs(v.y - _gy) < 0.003 and -0.06 < v.x < -0.035 and v.z > chin_z - 0.004 and v.z < eye_z - 0.05)
    _yb = max(v.y for v in _bvs if abs(v.x) < 0.004 and abs(v.z - chin_z) < 0.0015)
    # 脖子前緣：中線下巴底下 15～45 mm 的頂點（網格很疏，取最前的兩個高度）
    _nk = sorted(((v.z, v.y) for v in _bvs if abs(v.x) < 0.006 and chin_z - 0.045 < v.z < chin_z - 0.012), key=lambda t: -t[0])
    _nk = [max((t for t in _nk if abs(t[0] - zz) < 0.004), key=lambda t: t[1]) for zz in (_nk[0][0], _nk[-1][0])]
    _u = Vector((_yb - _gy, chin_z - _gz)).normalized()
    _n = Vector((_nk[1][1] - _nk[0][1], _nk[1][0] - _nk[0][0])).normalized()      # 脖子往下的方向
    _ra = Vector((_lobe.y - _gy, _lobe.z - _gz)).normalized()                      # 下顎角 → 耳垂（下顎枝方向）
    _ang = lambda a, b: math.degrees(math.acos(max(-1, min(1, a.dot(b)))))
    print("側面下顎線：下巴底 (y %.4f, z %.4f) → 下顎角 (y %.4f, z %.4f)；下顎線 vs 脖子前緣（往下）%.0f°；下顎角角度（下顎線 vs 下顎角→耳垂）%.0f°"
          % (_yb, chin_z, _gy, _gz, _ang(_u, _n), _ang(_u, _ra)))
except Exception as e:
    print("側面下顎線量不到", e)
shoot("front.png", Vector((0, 1, 0)), Vector((0, eye_y, cz)), Hf)
# 右側面：相機在角色右手邊（-X），臉朝畫面左；深度以臉中線 x=0 為準
Hs = (eye_z - chin_z) / (SIDE["chin"] - SIDE["eye"])
cz = eye_z - (0.5 - SIDE["eye"]) * Hs
cy = nose.y - (0.5 - SIDE["nose"]) * Hs
shoot("side.png", Vector((-1, 0, 0)), Vector((0, cy, cz)), Hs)

# ---- r05：套圖比對（構圖照概念圖：正面瞳距、側面眼睛到下巴的像素跟概念圖一樣，原點對齊瞳孔）----
# 輸出 overlay_front_model.png／overlay_side_model.png（模型）、landmarks_model.json（模型特徵點的畫面座標）
# 之後 face_overlay.py 疊成 overlay_front.png／overlay_side.png／landmarks.png，並印每個特徵點「模型 − 概念圖」差距
import json
sys.path.insert(0, SRC)
import importlib
from face_landmarks import load_ref, ref_scales
CFGL = importlib.import_module("cfg_01").CFG.get("face_landmarks", {})
BLEND = os.path.abspath(argv[2]) if len(argv) > 2 else os.path.join(SRC, "work", "01-hero_body.blend")
try:
    REF = load_ref()
    with bpy.data.libraries.load(BLEND) as (_src, _dst):
        _dst.objects = [PFX + "body"]
    _lb = _dst.objects[0]
    LM3 = {k: _lb.data.vertices[i].co.copy() for k, i in CFGL.items() if i < len(_lb.data.vertices)}
    bpy.data.objects.remove(_lb)
    # 瞳孔：眼球最前面的點；髮際線：髮帽（不是髮片）中線最低點
    for sfx, sg in (("R", 1), ("L", -1)):
        _es = [v for v in ev if v.x * sg > 0]; _c = sum(_es, Vector()) / len(_es)
        LM3["pupil_" + sfx] = Vector((_c.x, max(v.y for v in _es), _c.z))       # 眼球中心的 x、z，眼球最前面的 y
    _ho = bpy.data.objects.get(PFX + "hair")
    if _ho:
        _hme = _ho.data
        _cap = {i for i, m in enumerate(_hme.materials) if m and not m.name.startswith("M_hair_cards")}
        _hv = set()
        for p in _hme.polygons:
            if p.material_index in _cap: _hv |= set(p.vertices)
        _hc = [_ho.matrix_world @ _hme.vertices[i].co for i in _hv]
        _hc = [c for c in _hc if abs(c.x) < 0.006 and c.y > eye_y - 0.03 and c.z > eye_z + 0.02]
        if _hc: LM3["hairline"] = min(_hc, key=lambda c: c.z)
    # r06：眉毛特徵點直接用貼圖上畫的眉形（common.brow_shape）算，不再用最近的頂點（頂點離眉形 3～5 mm，眉尾尤其不準）：
    #   眉頭＝s 0.02 中心、眉峰＝上緣最高點、眉尾＝s 0.98 中心；(x, z) 從正前方打射線到身體表面拿 y
    #   環境變數 FE_BROW＝cfg 裡另一組眉形的名字（例如量舊輪 GLB 時用 brow_paint_r05）
    from common import brow_shape, brow_x1, brow_x0
    _CF = importlib.import_module("cfg_01").CFG
    _bp = _CF.get(os.environ.get("FE_BROW", "brow_paint"), _CF["brow_paint"])
    for sfx, sg in (("R", 1), ("L", -1)):
        _x0, _x1 = brow_x0(_bp, sfx), brow_x1(_bp, sfx)
        _xs = [_x0 + (_x1 - _x0) * i / 400 for i in range(401)]
        _tops = [(sum(brow_shape(_bp, x, sfx)[:2]), x) for x in _xs]
        _pk = max(_tops)
        if not _bp.get("arch"):                            # 平直眉（r05 以前）：沒有眉峰 → 照舊定義用眉身 65% 的上緣
            _xp = _x0 + 0.65 * (_x1 - _x0); _pk = (sum(brow_shape(_bp, _xp, sfx)[:2]), _xp)
        for nm, ax_, zr_ in (("brow_head_", _x0 + 0.02 * (_x1 - _x0), None), ("brow_peak_", _pk[1], _pk[0]), ("brow_tail_", _x0 + 0.98 * (_x1 - _x0), None)):
            zr_ = brow_shape(_bp, ax_, sfx)[0] if zr_ is None else zr_
            _h = _tr.ray_cast(Vector((sg * ax_, eye_y + 0.2, eye_z + zr_)), Vector((0, -1, 0)))
            if _h[0] is not None:
                LM3[nm + sfx] = Vector((sg * ax_, _h[0].y, eye_z + zr_))
        print("眉形 %s：眉頭 |x| %.1f、眉峰 |x| %.1f 上緣 %.1f mm、眉尾 |x| %.1f（相對眼睛高度）" % (sfx, (_x0 + 0.02 * (_x1 - _x0)) * 1000, _pk[1] * 1000, _pk[0] * 1000, (_x0 + 0.98 * (_x1 - _x0)) * 1000))
    # r07：眼角特徵點改成「看得到的眼裂」兩端：正前方射線（只算身體＋眼球），先打到眼球的格子（0.25 mm）裡 |x| 最小／最大的那格；
    #   r06 以前用的頂點 104／147（6888／6925）其實是鼻樑旁、外眼角外的皮膚，離眼裂 5～8 mm（舊值另外印出對照）
    _eo = bpy.data.objects[PFX + "eyes"].evaluated_get(dg); _em = _eo.to_mesh()
    _te = _BVH.FromPolygons([_eo.matrix_world @ v.co for v in _em.vertices], [list(p.vertices) for p in _em.polygons]); _eo.to_mesh_clear()
    EYE_OPEN = {}
    for sfx, sg in (("R", 1), ("L", -1)):
        _cells = []
        for ix in range(32, 232):
            for iz in range(-40, 41):
                _o = Vector((sg * ix * 0.00025, eye_y + 0.3, eye_z + iz * 0.00025))
                _hb = _tr.ray_cast(_o, Vector((0, -1, 0))); _he = _te.ray_cast(_o, Vector((0, -1, 0)))
                if _he[0] is not None and (_hb[0] is None or _he[3] < _hb[3]): _cells.append((ix, iz, _he[0]))
        _ai = min(c[0] for c in _cells); _ao = max(c[0] for c in _cells)
        _pi = [c[2] for c in _cells if c[0] == _ai]; _po = [c[2] for c in _cells if c[0] == _ao]
        _cols = {}
        for c in _cells: _cols.setdefault(c[0], []).append(c[1])
        _hmax = max(max(v) - min(v) + 1 for v in _cols.values()) * 0.25
        LM3["eye_in_" + sfx + "_vtx"] = LM3.get("eye_in_" + sfx); LM3["eye_out_" + sfx + "_vtx"] = LM3.get("eye_out_" + sfx)
        LM3["eye_in_" + sfx] = sum(_pi, Vector()) / len(_pi); LM3["eye_out_" + sfx] = sum(_po, Vector()) / len(_po)
        EYE_OPEN[sfx] = (_ai * 0.25, _ao * 0.25, _hmax)
    _wR = (EYE_OPEN["R"][1] - EYE_OPEN["R"][0]); _wL = (EYE_OPEN["L"][1] - EYE_OPEN["L"][0])
    print("眼裂（看得到眼球的範圍，瞳距 %.1f mm）：右 |x| %.2f～%.2f 寬 %.2f 高 %.2f mm｜左 |x| %.2f～%.2f 寬 %.2f 高 %.2f mm"
          % (IPD * 1000, EYE_OPEN["R"][0], EYE_OPEN["R"][1], _wR, EYE_OPEN["R"][2], EYE_OPEN["L"][0], EYE_OPEN["L"][1], _wL, EYE_OPEN["L"][2]))
    print("眼型比例：每眼寬 ÷ 瞳距 右 %.3f 左 %.3f（平均 %.3f）｜兩眼內眼角距 ÷ 瞳距 %.3f｜張開高 ÷ 眼寬 右 %.3f 左 %.3f"
          % (_wR / 1000 / IPD, _wL / 1000 / IPD, (_wR + _wL) / 2000 / IPD, (EYE_OPEN["R"][0] + EYE_OPEN["L"][0]) / 1000 / IPD, EYE_OPEN["R"][2] / _wR, EYE_OPEN["L"][2] / _wL))
    fpx, spx, ec_ipd = ref_scales(REF)                    # 概念圖：正面 px／瞳距、側面 px／瞳距
    fr_, sd_ = REF["front"], REF["side"]
    _emid = (sum(_er, Vector()) / len(_er) + sum(_el, Vector()) / len(_el)) / 2
    def shoot_ref(fname, cam_dir, px_per_m, anchor_world, anchor_px):
        H = 512 / px_per_m; d = H * LENS / 36.0
        # 畫面中心 = 讓 anchor 落在 anchor_px 的點（正面：畫面右＝-X；側面：畫面右＝-Y）
        du, dv = (anchor_px[0] - 256) / px_per_m, (anchor_px[1] - 256) / px_per_m
        right = Vector((-1, 0, 0)) if cam_dir.y > 0.5 else Vector((0, -1, 0))
        center = anchor_world - right * du + Vector((0, 0, dv))
        if cam_dir.y > 0.5: center.y = eye_y
        else: center.x = 0.0
        # 正交相機（沒有透視放大，跟 build_body 的 landmark_fit 換算一致）
        cd.type = "ORTHO"; cd.ortho_scale = H; cd.sensor_fit = "VERTICAL"
        shoot(fname, cam_dir, center, H)
        bpy.context.view_layer.update()
        return lambda co: (lambda p: (p.x * 512, (1 - p.y) * 512))(_w2c(sc, cam, co))
    fpm = fpx / IPD; spm = spx / IPD                       # 像素／公尺
    _pc = ((fr_["pupil_L"][0] + fr_["pupil_R"][0]) / 2, (fr_["pupil_L"][1] + fr_["pupil_R"][1]) / 2)
    projF = shoot_ref("overlay_front_model.png", Vector((0, 1, 0)), fpm, _emid, _pc)
    outF = {k: projF(LM3[k]) for k in fr_ if k in LM3}
    for k in ("eye_in_R", "eye_out_R", "eye_in_L", "eye_out_L"):           # r07：舊定義（頂點）的差距，對照用
        if LM3.get(k + "_vtx") is not None:
            _u, _v = projF(LM3[k + "_vtx"])
            print("  舊眼角頂點 %-9s du %+5.1f mm  dv %+5.1f mm（新定義：看得到的眼裂）" % (k, (_u - fr_[k][0]) / (fpm / 1000), (_v - fr_[k][1]) / (fpm / 1000)))
    _pl = LM3["pupil_L"]                                   # 側面相機在 -X，看到角色左邊（_L）
    # r05 的側面對齊（瞳孔原點、眼到下巴比例）：只算數字（side_pupil），給前後對照
    outSP = {}
    for k in sd_:
        kk = k if k in LM3 else k + "_L"
        if kk in LM3:
            P = LM3[kk]
            outSP[k] = (sd_["pupil"][0] - (P.y - _pl.y) * spm, sd_["pupil"][1] - (P.z - _emid.z) * spm)
    # r06：側面改成兩點對齊（鼻根＋下巴底）
    # r07（評審決定）：改成「瞳孔＋下巴底」兩點對齊；旋轉最多 ±3°，超過就不旋轉（比例照兩點距離、兩點的中點對齊）；鼻根不當對齊點
    from face_landmarks import two_point_fit
    _p2 = lambda P: (-P.y, P.z)                            # 側面畫面：右＝-Y、上＝+Z
    s2, phi2, pC = two_point_fit(sd_["pupil"], sd_["chin_bottom"], _p2(LM3["pupil_L"]), _p2(LM3["chin_bottom"]), max_rot=math.radians(3.0))
    H2 = 512 / s2; cd.type = "ORTHO"; cd.ortho_scale = H2; cd.sensor_fit = "VERTICAL"
    C2 = Vector((0.0, -pC[0], pC[1]))
    _th = -phi2
    _rt = Vector((0, -1, 0)) * math.cos(_th) + Vector((0, 0, 1)) * math.sin(_th)
    _up = Vector((0, -1, 0)) * -math.sin(_th) + Vector((0, 0, 1)) * math.cos(_th)
    from mathutils import Matrix
    _M = Matrix((_rt, _up, Vector((-1, 0, 0)))).transposed()
    cam.rotation_euler = _M.to_euler()
    cam.location = C2 + Vector((-1, 0, 0)) * (H2 * LENS / 36.0)
    rig.location = C2
    rig.rotation_euler = (Vector((0, 0, 0)) - Vector((-1, 0, 0))).to_track_quat("Y", "Z").to_euler()
    sc.render.filepath = os.path.join(OUT, "overlay_side_model.png")
    bpy.ops.render.render(write_still=True)
    bpy.context.view_layer.update()
    projS = lambda co: (lambda p: (p.x * 512, (1 - p.y) * 512))(_w2c(sc, cam, co))
    print("側面兩點對齊（瞳孔＋下巴底）：%.2f px/mm（舊瞳孔對齊 %.2f）、旋轉 %.1f°（概念圖相對模型 %.1f°，上限 ±3°）" % (s2 / 1000, spm / 1000, math.degrees(phi2), math.degrees(getattr(two_point_fit, "raw_phi", phi2))))
    spm_old = spm; spm = s2
    outS = {}
    for k in sd_:
        kk = k if k in LM3 else k + "_L"
        if kk in LM3: outS[k] = projS(LM3[kk])
    with open(os.path.join(OUT, "landmarks_model.json"), "w", encoding="utf-8") as f:
        json.dump(dict(front=outF, side=outS, side_pupil=outSP, front_px_per_mm=fpm / 1000, side_px_per_mm=spm / 1000, side_pupil_px_per_mm=spm_old / 1000,
                       side_rot_deg=math.degrees(phi2), side_align="pupil+chin_bottom", ipd_mm=IPD * 1000), f, ensure_ascii=False, indent=1)
    print("套圖：正面 %.2f px/mm、側面 %.2f px/mm；模型特徵點 %d／%d" % (fpm / 1000, spm / 1000, len(outF), len(outS)))
except Exception as e:
    import traceback; traceback.print_exc()
    print("!! 套圖比對沒做成", e)
print("face_eval 完成 %s，Blender 內共 %.1f 秒" % (RN, time.time() - T0))

# 合成對照圖（系統 python + PIL；Blender 內建 python 沒有 PIL）
try:
    r = subprocess.run(["python", os.path.join(SRC, "face_compare.py"), RN], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    print(r.stdout.strip(), r.stderr.strip()[-800:])
except Exception as e:
    print("!! 對照圖沒做成，請手動跑：python src/face_compare.py", RN, e)
try:
    r = subprocess.run(["python", os.path.join(SRC, "face_overlay.py"), RN], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    print(r.stdout.strip(), r.stderr.strip()[-1500:])
except Exception as e:
    print("!! 套圖沒做成，請手動跑：python src/face_overlay.py", RN, e)
