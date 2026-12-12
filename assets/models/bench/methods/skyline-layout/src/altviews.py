# 防過擬合檢查：參考視角以外的 2 個角度（側面 90°、3/4 背面 150°）算圖，原模型｜新模型並排。
# blender -b --factory-startup --python altviews.py -- <scene id> <原模型> <新模型> <輸出 jpg> [中心距離 m]
import bpy, sys, os, json, math
import numpy as np
from mathutils import Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import skyline_opt as S
from PIL import Image, ImageDraw
a = sys.argv[sys.argv.index("--") + 1:]
sid, m0, m1, outp = a[:4]; dmid = float(a[4]) if len(a) > 4 else 7.0
v = json.load(open(os.path.join(S.BENCH, "views.json"), encoding="utf8"))[sid]
loc, tgt, lens = S.B.scene_cam(v); f = S.B.nrm(np.subtract(tgt, loc)); fh = S.B.nrm([f[0], f[1], 0])
P = np.array(loc) + fh * dmid; P[2] = 1.0
cams = []
for ang in (90, 150):
    r = math.radians(ang); d = np.array(loc[:2]) - P[:2]
    q = np.array([d[0] * math.cos(r) - d[1] * math.sin(r), d[0] * math.sin(r) + d[1] * math.cos(r)])
    cams.append((np.array([P[0] + q[0], P[1] + q[1], loc[2] + 2.0]), P))
tiles = []
for mp in (m0, m1):
    for c, t in cams:
        S.B.bl_import(os.path.join(S.B.ROOT, mp))
        png = outp + "_tmp.png"
        e = dict(bg_srgb=[72, 74, 82])
        S.B.SAMPLES["scene"] = 16
        S.B.bl_render("scene", c, t, 20.0, 480, 270, png, e)
        tiles.append(Image.open(png).convert("RGB"))
W = Image.new("RGB", (480 * 2 + 4, 270 * 2 + 30), (245, 244, 240)); d = ImageDraw.Draw(W)
for i, im in enumerate(tiles):
    col, row = i // 2, i % 2; W.paste(im, (col * 484, 30 + row * 270))
d.text((6, 6), "%s  左：原模型  右：新模型  上：側面 90°  下：3/4 背面 150°" % sid, fill=(20, 20, 20), font=S.B.font(16))
W.save(outp, quality=85); os.remove(outp + "_tmp.png")
