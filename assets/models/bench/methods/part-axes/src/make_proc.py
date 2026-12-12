# 方法流程圖 part-axes_proc.jpg：① 依節點名稱分部位 ② 定差異軸 ③ 剪影比對（原）④ 搜尋後（新）＋軸值
import os, sys, json, colorsys
import numpy as np
from PIL import Image, ImageDraw
from pa_core import *
from specs import SPECS
from search import u2v
from make_imgs import font, SITE, KEY
mid = sys.argv[1] if len(sys.argv) > 1 else "lizard"
e = REFS[mid]; m = Model(os.path.join(ROOT, e["model"])); axes = SPECS[mid]; view = VIEWS[mid]
res = json.load(open(os.path.join(HERE, "..", "search", mid + ".json"), encoding="utf8"))
vals = [a["value"] for a in res["axes"]]
def shaded(P, colors, size=420):
    T = []; C = []
    for Pk, d, col in zip(P, m.inst, colors):
        if len(d["tri"]): t = to_bl(Pk)[d["tri"]]; T.append(t); C += [col] * len(t)
    T = np.concatenate(T); flat = T.reshape(-1, 3); loc, tgt, lens = bs.creature_cam(view, flat.min(0), flat.max(0))
    px, py, z = bs.project(flat, loc, tgt, lens, size, size); px, py, z = px.reshape(-1, 3), py.reshape(-1, 3), z.reshape(-1, 3)
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
    f, r, u = bs.look_basis(loc, tgt); L = bs.nrm(-f + 0.5 * u - 0.4 * r); sh = 0.35 + 0.65 * np.abs(n @ L)
    im = Image.new("RGB", (size, size), (250, 250, 248)); d = ImageDraw.Draw(im)
    for i in np.argsort(-z.mean(1)):
        c = tuple(int(v * sh[i]) for v in C[i]); d.polygon([(px[i, k], py[i, k]) for k in range(3)], fill=c)
    return im
grp = [-1] * len(m.inst)
for ai, a in enumerate(axes):
    for k in m.sel(a["parts"]):
        if grp[k] < 0: grp[k] = ai
pal = [tuple(int(c * 255) for c in colorsys.hsv_to_rgb((i * 0.618) % 1, 0.55, 0.95)) for i in range(len(axes))]
cols = [pal[g] if g >= 0 else (180, 180, 180) for g in grp]
P0, _ = m.apply([], []); P1, _ = m.apply(axes, vals)
p1 = shaded(P0, cols); p2 = shaded(P1, cols)
def diffpan(P):
    a = sil(m, P, view); C = bs.concept_ref(e); cm = C["mask"]; iou, s, tx, ty = bs.align(a, cm)
    rm = np.asarray(a.transform((C["W"], C["H"]), Image.AFFINE, (1 / s, 0, -tx / s, 0, 1 / s, -ty / s), resample=Image.BILINEAR)) >= 128
    dd = np.full(cm.shape + (3,), 255, np.uint8); dd[cm & rm] = (160, 160, 160); dd[cm & ~rm] = (220, 40, 40); dd[rm & ~cm] = (40, 90, 230)
    im = Image.fromarray(dd); im.thumbnail((420, 420)); return im, iou
d1, i1 = diffpan(P0); d2, i2 = diffpan(P1)
W = 1500; out = Image.new("RGB", (W, 980), (245, 244, 240)); d = ImageDraw.Draw(out)
d.text((16, 10), "部位比例差異軸（part-axes）怎麼做：以 %s 為例" % mid, fill=(20, 20, 20), font=font(30))
pans = [(p1, "① 依節點名稱把網格分成部位群（顏色＝第幾個差異軸）"), (d1, "② 原模型剪影 vs 概念圖（灰重疊 紅缺 藍多）IoU %.3f" % i1),
        (d2, "④ 搜尋後剪影 IoU %.3f" % i2)]
x = 16
for im, t in pans:
    out.paste(im, (x, 70)); d.text((x, 500), t, fill=(40, 40, 40), font=font(17)); x += 490
d.text((16, 540), "③ 每個差異軸＝對一群部位「沿某方向縮放（以接點為中心）＋相連部位跟著平移」；用快速剪影分（同 bench 的剪影 30%＋邊界 20%＋比例 15%）", fill=(30, 30, 30), font=font(19))
d.text((16, 566), "　 做座標下降搜尋（步長 0.5→0.25→0.125），扣掉正則化 λ·Σu²（λ=%.1f 分，u＝軸值在合理範圍裡的比例），避免偏離原設計。只改頂點，節點／名稱／材質不動。" % res["lam"], fill=(30, 30, 30), font=font(19))
y = 610; d.text((16, y), "解出來的軸值（%s，幾何分 %.1f → %.1f）：" % (mid, res["base"]["geo"], res["new"]["geo"]), fill=(20, 20, 20), font=font(22)); y += 36
for k, a in enumerate(res["axes"]):
    xx = 16 + (k % 2) * 740; yy = y + (k // 2) * 30
    d.rectangle((xx, yy + 5, xx + 16, yy + 21), fill=pal[k]); d.text((xx + 24, yy), a["text"], fill=(40, 40, 40), font=font(19))
out.paste(p2.resize((300, 300)), (W - 316, 600)); d.text((W - 316, 905), "③→ 套用軸值後的新模型", fill=(40, 40, 40), font=font(16))
out.save(os.path.join(SITE, KEY + "_proc.jpg"), quality=85); print("ok")
