# -*- coding: utf-8 -*-
# 網頁圖：<key>_<id>.jpg（概念圖｜原模型｜新模型，寬約 1500）與 <key>_proc.jpg（方法步驟圖）。
# 用法：python make_imgs.py <新 tag> <輸出資料夾> [id,...]     proc：python make_imgs.py --proc <新 tag> <輸出資料夾> <示範 id>
import os, sys, json
import numpy as np
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__)); TD = os.path.dirname(HERE); sys.path.insert(0, HERE)
from tone_opt import B
KEY = "tone-density"
def font(n): return ImageFont.truetype(r"C:\Windows\Fonts\msjh.ttc", n)
def ent(tag, i):
    p = os.path.join(B.RESDIR, tag, "entries", i + ".json"); return json.load(open(p, encoding="utf8")) if os.path.exists(p) else None
def sc(en): return en["scores"] if "scores" in en else en


def tri(tag, out, i):
    W, H = 496, 279; c = Image.open(os.path.join(B.REFDIR, i + "_concept.png")).convert("RGB").resize((W, H), Image.LANCZOS)
    r0 = Image.open(os.path.join(B.RESDIR, "baseline", "raw", i, "render.png")).convert("RGB").resize((W, H), Image.LANCZOS)
    r1 = Image.open(os.path.join(B.RESDIR, tag, "raw", i, "render.png")).convert("RGB").resize((W, H), Image.LANCZOS)
    e0, e1 = sc(ent("baseline", i)), sc(ent(tag, i)); top = 64
    o = Image.new("RGB", (W * 3 + 8, H + top + 6), (245, 244, 240)); d = ImageDraw.Draw(o)
    for k, im in enumerate([c, r0, r1]): o.paste(im, (k * (W + 4), top))
    d.text((8, 4), "%s　分層設色＋密度（tone-density）　總分 %.1f → %.1f（%+.1f）" % (i, e0["total"], e1["total"], e1["total"] - e0["total"]), fill=(20, 20, 20), font=font(22))
    d.text((8, 36), "色塊ΔE %.1f→%.1f｜直方圖 %.2f→%.2f｜細節比 %.2f→%.2f｜遠中近景 %.3f→%.3f｜亮度差 %+.1f→%+.1f" % (
        e0["de_grid"], e1["de_grid"], e0["hist_inter"], e1["hist_inter"], e0["edge_ratio"], e1["edge_ratio"], e0["layer_miou"], e1["layer_miou"], e0["dL"], e1["dL"]), fill=(70, 70, 70), font=font(15))
    for k, t in enumerate(["概念圖", "原模型", "新模型"]):
        d.rectangle((k * (W + 4) + 4, top + 4, k * (W + 4) + 70, top + 28), fill=(0, 0, 0)); d.text((k * (W + 4) + 10, top + 5), t, fill=(255, 255, 255), font=font(16))
    os.makedirs(out, exist_ok=True); o.save(os.path.join(out, "%s_%s.jpg" % (KEY, i)), quality=85)


def proc(tag, out, i):
    W, H = 496, 279; e = {x["id"]: x for x in B.load_refs()}[i]
    c = np.asarray(Image.open(os.path.join(B.REFDIR, i + "_concept.png")).convert("RGB").resize((W, H), Image.LANCZOS)).astype(float)
    dc = B.concept_depth(e, W, H); t = B.terciles(dc); tint = np.array([[230, 90, 60], [240, 200, 60], [70, 120, 230]], float)
    p1 = (c * 0.55 + tint[t] * 0.45).astype(np.uint8)
    z = np.load(os.path.join(TD, "work", i + "_matid.npz")); M = z["mat"]; rng = np.random.RandomState(3); pal = rng.randint(40, 230, (len(z["names"]) + 1, 3))
    p2 = np.where(M[..., None] >= 0, pal[M], 30).astype(np.uint8)
    r0 = Image.open(os.path.join(B.RESDIR, "baseline", "raw", i, "render.png")).convert("RGB").resize((W, H), Image.LANCZOS)
    pr = Image.open(os.path.join(TD, "work", i + "_pred.png")).convert("RGB").resize((W, H), Image.LANCZOS)
    r1 = Image.open(os.path.join(B.RESDIR, tag, "raw", i, "render.png")).convert("RGB").resize((W, H), Image.LANCZOS)
    js = [f for f in (i + "_tone2.json", i + "_tone.json") if os.path.exists(os.path.join(TD, "work", f))][0]
    R = json.load(open(os.path.join(TD, "work", js), encoding="utf8")); P = R["pred"][i]
    sw = Image.new("RGB", (W, H), (250, 250, 248)); d = ImageDraw.Draw(sw)
    def lab2rgb(L):
        L = np.array(L, float); fy = (L[0] + 16) / 116; fx = fy + L[1] / 500; fz = fy - L[2] / 200
        f = lambda u: np.where(u ** 3 > 0.008856, u ** 3, (u - 16 / 116) / 7.787)
        X, Y, Z = f(fx) * 0.95047, f(fy), f(fz) * 1.08883
        rgb = np.array([[3.2404542, -1.5371385, -0.4985314], [-0.969266, 1.8760108, 0.041556], [0.0556434, -0.2040259, 1.0572252]]) @ [X, Y, Z]
        rgb = np.clip(rgb, 0, 1); return tuple(int(v) for v in 255 * np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * rgb ** (1 / 2.4) - 0.055))
    d.text((10, 6), "每層平均色（依概念圖深度三等分）", fill=(30, 30, 30), font=font(17))
    for r, (nm, key) in enumerate([("概念圖", "layers_concept"), ("原模型", "layers_before"), ("預測", "layers_after")]):
        d.text((10, 52 + r * 72), nm, fill=(30, 30, 30), font=font(16))
        for k, ln in enumerate(["近", "中", "遠"]):
            d.rectangle((90 + k * 130, 40 + r * 72, 200 + k * 130, 100 + r * 72), fill=lab2rgb(P[key][k]))
            if r == 0: d.text((130 + k * 130, 248), ln, fill=(30, 30, 30), font=font(16))
    panels = [(Image.fromarray(p1), "① 概念圖深度分三層（紅近 黃中 藍遠）"), (Image.fromarray(p2), "② 逐像素材質圖（ray cast）"), (r0, "③ 原模型算圖"),
              (sw, "④ 每層色調對照"), (pr, "⑤ 調色預測（含 f 校正）"), (r1, "⑥ 套到 GLB 後 DGX 實際算圖")]
    top = 40; o = Image.new("RGB", (W * 3 + 8, (H + 34) * 2 + top), (245, 244, 240)); dd = ImageDraw.Draw(o)
    dd.text((8, 6), "分層設色（tone-density）示範：%s" % i, fill=(20, 20, 20), font=font(22))
    for k, (im, t) in enumerate(panels):
        x, y = (k % 3) * (W + 4), top + (k // 3) * (H + 34); o.paste(im, (x, y)); dd.text((x + 6, y + H + 6), t, fill=(30, 30, 30), font=font(16))
    o.save(os.path.join(out, "%s_proc.jpg" % KEY), quality=85)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "--proc": proc(a[1], a[2], a[3])
    else:
        for i in (a[2].split(",") if len(a) > 2 else []): tri(a[0], a[1], i)
