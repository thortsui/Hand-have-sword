# -*- coding: utf-8 -*-
# 網頁用圖：<key>_<id>.jpg（概念圖｜原模型｜新模型，寬約 1500）與 <key>_proc.jpg（方法步驟圖）
#   python make_imgs.py <新方法 tag> <輸出資料夾> <debug 資料夾（第一輪的 npz）> [proc 用的 id]
import os, sys, json
import numpy as np
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__)); BENCH = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, BENCH)
import bench_score as BS
KEY = "color-krig"
tag, outdir, dbg = sys.argv[1], sys.argv[2], sys.argv[3]
pid = sys.argv[4] if len(sys.argv) > 4 else "ss-knight"
os.makedirs(outdir, exist_ok=True)
refs = {e["id"]: e for e in BS.load_refs()}
f1, f2 = BS.font(30), BS.font(22)


def aligned(e, png):
    C = BS.concept_ref(e); rim = Image.open(png).convert("RGBA")
    iou, s, tx, ty = BS.align(rim.split()[3], C["mask"])
    rw = rim.transform((C["W"], C["H"]), Image.AFFINE, (1 / s, 0, -tx / s, 0, 1 / s, -ty / s), resample=Image.BILINEAR)
    bg = Image.new("RGBA", (C["W"], C["H"]), C["bg"] + (255,)); return Image.alpha_composite(bg, rw).convert("RGB"), C


def score(t, i):
    p = os.path.join(BENCH, "results", t, "entries", i + ".json")
    return json.load(open(p, encoding="utf8"))["scores"]["total"] if os.path.exists(p) else None


def triptych(i):
    e = refs[i]; new_png = os.path.join(BENCH, "results", tag, "raw", i, "render.png")
    if not os.path.exists(new_png): return
    a, C = aligned(e, os.path.join(BENCH, "results", "baseline", "raw", i, "render.png")); b, _ = aligned(e, new_png)
    pans = [Image.fromarray(C["rgb"]), a, b]; W = 1500; pw = (W - 16) // 3; ph = int(pw * C["H"] / C["W"]); ph = min(ph, 700)
    out = Image.new("RGB", (W, ph + 110), (245, 244, 240)); d = ImageDraw.Draw(out)
    for k, p in enumerate(pans):
        sc = min(pw / p.width, ph / p.height); q = p.resize((int(p.width * sc), int(p.height * sc)), Image.LANCZOS)
        out.paste(q, (k * (pw + 8) + (pw - q.width) // 2, 56 + (ph - q.height) // 2))
    s0, s1 = score("baseline", i), score(tag, i)
    d.text((10, 10), "%s %s　color-krig（概念圖色塊轉移）　總分 %.1f → %.1f" % (i, e.get("name", ""), s0 or 0, s1 or 0), fill=(20, 20, 20), font=f1)
    for k, t in enumerate(["概念圖", "原模型", "新模型（color-krig）"]):
        d.text((k * (pw + 8) + 8, ph + 66), t, fill=(40, 40, 40), font=f2)
    out.save(os.path.join(outdir, "%s_%s.jpg" % (KEY, i)), quality=85)


sys.path.insert(0, HERE)
from color_krig import lab2lin


def gain_img(g, mask):
    # Lab 差 → 顏色：中灰（L*50）＝不變，亮＝要變亮，暗＝要變暗，色相＝往哪個顏色推（a*b* 放大 1.5 倍方便看）
    lab = np.stack([50 + g[..., 0], 1.5 * g[..., 1], 1.5 * g[..., 2]], -1); c = np.clip(lab2lin(lab), 0, 1)
    c = np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)
    im = (np.clip(c, 0, 1) * 255).astype(np.uint8); im[~mask] = 255; return Image.fromarray(im)


def proc(i):
    e = refs[i]; D = np.load(os.path.join(dbg, i + "_maps.npz"))
    r0 = Image.open(os.path.join(BENCH, "results", "baseline", "raw", i, "render.png")).convert("RGBA")
    r1 = Image.open(os.path.join(BENCH, "results", tag, "raw", i, "render.png")).convert("RGBA")
    def flat(im): bg = Image.new("RGBA", im.size, (255, 255, 255, 255)); return Image.alpha_composite(bg, im).convert("RGB")
    cl = D["concept_on_render"]; cs = np.where(cl <= 0.0031308, cl * 12.92, 1.055 * np.power(np.clip(cl, 0, 1), 1 / 2.4) - 0.055)
    cim = (np.clip(cs, 0, 1) * 255).astype(np.uint8); cim[~D["hit"]] = 255
    conf = (np.clip(D["conf"], 0, 1) * 255).astype(np.uint8); conf = np.stack([255 - conf // 2, 255 - conf // 3, np.full_like(conf, 255)], -1); conf[~D["hit"]] = 255
    steps = [(flat(r0), "① 原模型在參考視角的算圖"), (Image.fromarray(cim), "② 概念圖剪影對齊後貼到算圖上"),
             (gain_img(D["station"], D["valid"]), "③ 測站：每個可見三角形的\nLab 差（概念圖−算圖，中灰＝不變）"),
             (gain_img(D["interp"], D["hit"]), "④ 克利金內插＋趨勢面\n（背面、遮住的面一起補）"),
             (Image.fromarray(conf), "⑤ 信心：離測站越遠越淡\n（越淡越回到原本顏色）"), (flat(r1), "⑥ 乘進頂點色後的新算圖")]
    S = 360; out = Image.new("RGB", (3 * (S + 12) + 12, 2 * (S + 90) + 70), (245, 244, 240)); d = ImageDraw.Draw(out)
    d.text((12, 12), "color-krig 步驟（%s %s）：概念圖主色當測站 → 內插到整個模型 → 寫進 COLOR_0 頂點色" % (i, e.get("name", "")), fill=(20, 20, 20), font=f2)
    for k, (im, t) in enumerate(steps):
        x, y = 12 + (k % 3) * (S + 12), 60 + (k // 3) * (S + 90)
        out.paste(im.resize((S, S), Image.LANCZOS), (x, y)); d.multiline_text((x, y + S + 6), t, fill=(40, 40, 40), font=BS.font(18))
    out.save(os.path.join(outdir, "%s_proc.jpg" % KEY), quality=85)


ids = [e["id"] for e in refs.values() if e["kind"] == "creature" and not e["id"].startswith("ss-char")]
for i in ids:
    try: triptych(i)
    except Exception as ex: print("略過", i, ex)
proc(pid); print("ok")
