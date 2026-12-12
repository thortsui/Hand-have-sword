# face_tex：主角換上各方法的新臉部貼圖，用 face_skin_render.py 同一套燈光鏡頭（Cycles）算正面／3/4／側面。
# 不改 face_skin_render.py：讀它的原始碼、執行到「ref = hero_ref(...)」之前（函式、燈光、鏡頭設定），再自己跑迴圈。
# 只在記憶體裡把 M_face 的 hero01_face_c 圖換掉，不存 GLB。
# 用法（DGX sword-chars-blender 容器）：
#   FS_RES=1000 FS_SAMPLES=128 FS_VT=Standard FS_EXPO=-1.0 blender -b --python face_tex_render_bl.py -- \
#       <jobs.json（只用 "hero"）> <輸出夾> <key,key,...> <貼圖夾（hero01_face_c_<key>.jpg）> <face_skin_render.py 路徑>
import sys, os
MYARG = sys.argv[sys.argv.index("--") + 1:]      # 不能叫 argv：face_skin_render 的程式碼會覆蓋它
SRC = MYARG[4]
code = open(SRC, encoding="utf-8").read()
cut = code.index("ref = hero_ref(JOBS")
sys.argv = [sys.argv[0], "--", MYARG[0], MYARG[1], ""]
exec(compile(code[:cut], SRC, "exec"), globals())
import bpy

KEYS = MYARG[2].split(",")
TEXD = MYARG[3]
ref = hero_ref(JOBS["hero"])
for key in KEYS:
    tp = os.path.join(TEXD, "hero01_face_c_%s.jpg" % key)
    build_row(dict(kind="hero", path=JOBS["hero"], skin="tex"), ref)
    n_sw = 0
    if key != "orig":
        img = bpy.data.images.load(os.path.abspath(tp))
        for m in bpy.data.materials:
            if not (m.use_nodes and m.name.startswith("M_face")): continue
            for nd in m.node_tree.nodes:
                if nd.type == "TEX_IMAGE" and nd.image and "face_c" in nd.image.name:
                    img.colorspace_settings.name = nd.image.colorspace_settings.name
                    nd.image = img; n_sw += 1
        print("SWAP", key, n_sw, flush=True)
        assert n_sw >= 1, "找不到 M_face 的 face_c 貼圖節點"
    cam, hc = stage(ref)
    sc = bpy.context.scene
    for vn, az in VIEWS:
        a = math.radians(az)
        cam.location = hc + Vector((math.sin(a), math.cos(a), 0.0)) * CAM_DIST
        cam.rotation_euler = (hc - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(OUT, "%s__a__%s.png" % (key, vn))
        bpy.ops.render.render(write_still=True)
        print("RENDER", sc.render.filepath, flush=True)
print("FT_DONE")
