# -*- coding: utf-8 -*-
# 網頁圖：<out>/sil-deform_<id>.jpg（概念圖｜原模型｜新模型，各自用 bench 的對齊方式放到概念圖畫布上）
# 以及 <out>/sil-deform_proc.jpg（方法流程圖）。
# 用法：python make_site.py <out資料夾> [--tag sil-deform] [--proc ss-bat]
import os, sys, json
import numpy as np
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sil_deform import B, BENCH, ROOT, opt, correspondences, P

KEY = "sil-deform"


def aligned(e, png):
    C = B.concept_ref(e); rim = Image.open(png).convert("RGBA"); iou, s, tx, ty = B.align(rim.split()[3], C["mask"])
    rw = rim.transform((C["W"], C["H"]), Image.AFFINE, (1 / s, 0, -tx / s, 0, 1 / s, -ty / s), resample=Image.BILINEAR)
    bg = Image.new("RGBA", (C["W"], C["H"]), C["bg"] + (255,)); return Image.alpha_composite(bg, rw).convert("RGB"), iou


def panel_row(ims, labels, title, W=1500):
    w = (W - 8) // 3; h = int(ims[0].height * w / ims[0].width); h = min(h, 700); top = 64
    out = Image.new("RGB", (W, h + top + 8), (245, 244, 240)); d = ImageDraw.Draw(out)
    for i, (im, lb) in enumerate(zip(ims, labels)):
        r = im.copy(); r.thumbnail((w, h)); out.paste(r, (i * (w + 4) + (w - r.width) // 2, top))
        d.text((i * (w + 4) + 8, 36), lb, fill=(40, 40, 40), font=B.font(20))
    d.text((8, 4), title, fill=(10, 10, 10), font=B.font(24)); return out


def site(out, tag):
    refs = {e["id"]: e for e in B.load_refs()}
    rep = json.load(open(os.path.join(BENCH, "methods", KEY, "_work", "deform_report.json"), encoding="utf8"))
    for eid in rep:
        e = refs[eid]; C = B.concept_ref(e)
        p0 = os.path.join(BENCH, "results", "baseline", "raw", eid, "render.png"); p1 = os.path.join(BENCH, "results", tag, "raw", eid, "render.png")
        if not os.path.exists(p1): print("沒有新算圖", eid); continue
        s0 = json.load(open(os.path.join(BENCH, "results", "baseline", "entries", eid + ".json"), encoding="utf8"))["scores"]
        s1 = json.load(open(os.path.join(BENCH, "results", tag, "entries", eid + ".json"), encoding="utf8"))["scores"]
        a0, _ = aligned(e, p0); a1, _ = aligned(e, p1)
        im = panel_row([Image.fromarray(C["rgb"]), a0, a1], ["概念圖", "原模型 %.1f 分（IoU %.3f）" % (s0["total"], s0["iou"]), "新模型 %.1f 分（IoU %.3f）" % (s1["total"], s1["iou"])],
                       "%s %s｜sil-deform 剪影驅動變形" % (eid, e.get("name", "")))
        im.save(os.path.join(out, "%s_%s.jpg" % (KEY, eid)), quality=85); print("ok", eid, flush=True)


def proc(out, eid):
    refs = {e["id"]: e for e in B.load_refs()}; e = refs[eid]
    d = np.load(os.path.join(BENCH, "methods", KEY, "_work", eid + "_2d.npz")); cm, m0, m1, q0, qf = d["cm"], d["m0"], d["m1"], d["q0"], d["qf"]
    H, W = cm.shape; Hobj = float(B.AN_H)
    def diff(m):
        im = np.full((H, W, 3), 255, np.uint8); im[cm & m] = (170, 170, 170); im[cm & ~m] = (220, 40, 40); im[m & ~cm] = (40, 90, 230); return Image.fromarray(im)
    # 1 對應向量
    pts, D, st = correspondences(m0, cm, P["search"] * Hobj, P["smooth_px"], P["sample_cell"])
    p1 = diff(m0); dr = ImageDraw.Draw(p1)
    for p, v in zip(pts[::2], D[::2]):
        dr.line([tuple(p), tuple(p + v)], fill=(0, 140, 0), width=1); dr.ellipse([p[0] - 1, p[1] - 1, p[0] + 1, p[1] + 1], fill=(0, 90, 0))
    # 2 變形格線（用頂點位移內插近似整體位移場）
    from scipy.interpolate import RBFInterpolator
    sel = np.linspace(0, len(q0) - 1, min(len(q0), 1500)).astype(int)
    f = RBFInterpolator(q0[sel], (qf - q0)[sel], kernel="thin_plate_spline", smoothing=50.0, degree=1)
    p2 = Image.fromarray(np.where(m0[..., None], np.array([225, 225, 225], np.uint8), np.array([255, 255, 255], np.uint8))); dr = ImageDraw.Draw(p2)
    ys, xs = np.nonzero(m0); x0, x1, y0, y1 = xs.min() - 10, xs.max() + 10, ys.min() - 10, ys.max() + 10
    for gx in np.arange(x0, x1, 12):
        L = np.stack([np.full(60, gx), np.linspace(y0, y1, 60)], 1); L2 = L + f(L); dr.line([tuple(p) for p in L2], fill=(60, 60, 200), width=1)
    for gy in np.arange(y0, y1, 12):
        L = np.stack([np.linspace(x0, x1, 60), np.full(60, gy)], 1); L2 = L + f(L); dr.line([tuple(p) for p in L2], fill=(60, 60, 200), width=1)
    p3 = diff(m1)
    views = Image.open(os.path.join(BENCH, "methods", KEY, "_work", "views", eid + ".jpg"))
    labels = ["① 參考視角剪影差（紅＝只在概念圖，藍＝只在模型）＋綠線＝邊界點位移（沿法線找概念圖邊界、概念圖邊界找最近模型邊界；超過 12% 物體高不拉）",
              "② 位移平滑成薄板樣條場（內部錨點＝0、單步 ≤4%、總位移 ≤10%、Jacobian 行列式 ≥0.3 才收）",
              "③ 反覆 5 輪後的剪影差 → 頂點用原相機深度反投影回 3D（深度方向依局部寬度比例 0.85～1.2 倍）",
              "④ 參考視角以外（3/4 背面、側面）檢查：上原模型、下新模型，洋紅＝翻面三角形"]
    Wt = 1500; w = (Wt - 8) // 3; h = int(H * w / W); top = 40
    sheet = Image.new("RGB", (Wt, h + 2 * top + 70 + int(views.height * Wt / views.width) + 10), (245, 244, 240)); dd = ImageDraw.Draw(sheet)
    dd.text((8, 6), "sil-deform 剪影驅動變形：%s %s（IoU %.3f → %.3f）" % (eid, e.get("name", ""), (cm & m0).sum() / (cm | m0).sum(), (cm & m1).sum() / (cm | m1).sum()), fill=(0, 0, 0), font=B.font(22))
    for i, im in enumerate([p1, p2, p3]): sheet.paste(im.resize((w, h)), (i * (w + 4), top))
    for i, t in enumerate(labels[:3]): dd.text((8, top + h + 6 + i * 20), t, fill=(30, 30, 30), font=B.font(15))
    y = top + h + 70; dd.text((8, y), labels[3], fill=(30, 30, 30), font=B.font(15))
    sheet.paste(views.resize((Wt, int(views.height * Wt / views.width))), (0, y + 24))
    sheet.save(os.path.join(out, KEY + "_proc.jpg"), quality=85); print("ok proc")


if __name__ == "__main__":
    a = sys.argv[1:]; out = a[0]; os.makedirs(out, exist_ok=True)
    if "--proc" in a: proc(out, opt(a, "--proc"))
    else: site(out, opt(a, "--tag", KEY))
