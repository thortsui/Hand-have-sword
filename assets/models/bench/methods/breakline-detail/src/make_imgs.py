# -*- coding: utf-8 -*-
# 網頁用圖（一般 python）：
#   python make_imgs.py site <tag> <id,...|monsters> <輸出資料夾>   → <out>/breakline-detail_<id>.jpg（概念圖｜原模型｜新模型，寬 1500）
#   python make_imgs.py proc <id> <tag> <輸出資料夾>                 → <out>/breakline-detail_proc.jpg（方法步驟圖）
# 算圖取自 bench：results/baseline/raw/<id>/render.png 與 results/<tag>/raw/<id>/render.png（DGX 評分時算的那張）。
import os, sys, json
import numpy as np, cv2
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__)); BENCH = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, BENCH)
import bench_score as B  # noqa: E402
KEY = "breakline-detail"; BG = (238, 238, 236)


def crop_render(p, H):
    im = Image.open(p).convert("RGBA"); a = np.asarray(im.split()[3]) > 10
    ys, xs = np.nonzero(a); m = 12
    im = im.crop((max(0, xs.min() - m), max(0, ys.min() - m), min(im.width, xs.max() + m), min(im.height, ys.max() + m)))
    s = H / im.height; im = im.resize((max(1, int(im.width * s)), H), Image.LANCZOS)
    out = Image.new("RGB", im.size, BG); out.paste(im, (0, 0), im); return out


def panel_row(panels, labels, W=1500, H=560, title=None):
    top = 44 if title else 0
    canvas = Image.new("RGB", (W, H + 40 + top), BG); d = ImageDraw.Draw(canvas); f = B.font(24); ft = B.font(22)
    if title: d.text((16, 10), title, fill=(30, 30, 30), font=ft)
    cw = W // len(panels)
    for i, (p, lab) in enumerate(zip(panels, labels)):
        if p.width > cw - 10: s = (cw - 10) / p.width; p = p.resize((cw - 10, max(1, int(p.height * s))), Image.LANCZOS)
        x = i * cw + (cw - p.width) // 2; y = top + (H - p.height) // 2; canvas.paste(p, (x, y))
        d.text((i * cw + 12, top + H + 6), lab, fill=(40, 40, 40), font=f)
    return canvas


def concept_img(i, refs, H):
    e = next(r for r in refs if r["id"] == i); C = B.concept_ref(e)
    im = Image.fromarray(C["rgb"]); s = H / im.height; return im.resize((int(im.width * s), H), Image.LANCZOS), C


def site(tag, sel, out):
    refs = B.load_refs(); ids = [e["id"] for e in B.select(sel, refs)]
    os.makedirs(out, exist_ok=True)
    for i in ids:
        f0 = os.path.join(BENCH, "results", "baseline", "raw", i, "render.png"); f1 = os.path.join(BENCH, "results", tag, "raw", i, "render.png")
        if not os.path.exists(f1): print("沒有新算圖", i); continue
        e0 = json.load(open(os.path.join(BENCH, "results", "baseline", "entries", i + ".json"), encoding="utf8"))["scores"]
        e1 = json.load(open(os.path.join(BENCH, "results", tag, "entries", i + ".json"), encoding="utf8"))["scores"]
        c, _ = concept_img(i, refs, 540)
        row = panel_row([c, crop_render(f0, 540), crop_render(f1, 540)],
                        ["概念圖", "原模型  %.1f 分｜細節比 %.2f" % (e0["total"], e0["edge_ratio"]), "斷線雕刻  %.1f 分｜細節比 %.2f" % (e1["total"], e1["edge_ratio"])],
                        title="%s　breakline-detail（斷線細節雕刻）" % i)
        row.save(os.path.join(out, "%s_%s.jpg" % (KEY, i)), quality=85)
    print("ok", len(ids))


def proc(i, tag, out):
    refs = B.load_refs(); e = next(r for r in refs if r["id"] == i); C = B.concept_ref(e)
    J = json.load(open(os.path.join(HERE, "..", "work", i + "_lines.json"), encoding="utf8"))
    st = json.load(open(os.path.join(HERE, "..", "out", i + "_stat.json"), encoding="utf8"))
    crgb = C["rgb"].copy(); H = 520
    # 1 概念圖；2 Canny 強邊緣（剪影內縮後）；3 選中的斷線（紅＝刻溝、藍＝凸稜）；4 投影到原模型算圖；5 刻完
    L = B.srgb_to_lab(crgb)[..., 0].astype(np.float32)
    L8 = cv2.GaussianBlur(np.clip(L * 2.55, 0, 255).astype(np.uint8), (0, 0), 1.0)
    ed = (cv2.Canny(L8, 8 * 2.55, 20 * 2.55, L2gradient=True) > 0) & B.erode(C["mask"], 7)
    p2 = np.full_like(crgb, 255); p2[ed] = (20, 20, 20)
    p3 = (crgb * 0.45 + 140).astype(np.uint8); acc = 0
    for l in J["lines"]:
        if acc >= st["gain"] * J["budget_len"]: break
        acc += l["len_canvas"]
        cv2.polylines(p3, [np.array(l["canvas"], np.int32)], False, (220, 30, 30) if l["kind"] == "groove" else (30, 120, 230), 2)
    r0 = Image.open(os.path.join(BENCH, "results", "baseline", "raw", i, "render.png")).convert("RGBA")
    p4 = Image.new("RGB", r0.size, BG); p4.paste(r0, (0, 0), r0); d4 = ImageDraw.Draw(p4); acc = 0
    for l in J["lines"]:
        if acc >= st["gain"] * J["budget_len"]: break
        acc += l["len_canvas"]; d4.line([tuple(q) for q in l["pts"]], fill=(230, 30, 30) if l["kind"] == "groove" else (30, 120, 230), width=2)
    a = np.asarray(r0.split()[3]) > 10; ys, xs = np.nonzero(a); bb = (xs.min() - 10, ys.min() - 10, xs.max() + 10, ys.max() + 10)
    p4 = p4.crop(bb)
    r1 = Image.open(os.path.join(BENCH, "results", tag, "raw", i, "render.png")).convert("RGBA")
    p5 = Image.new("RGB", r1.size, BG); p5.paste(r1, (0, 0), r1); p5 = p5.crop(bb)
    ims = [Image.fromarray(crgb), Image.fromarray(p2), Image.fromarray(p3), p4, p5]
    ims = [im.resize((int(im.width * H / im.height), H), Image.LANCZOS) for im in ims]
    row = panel_row(ims, ["① 概念圖", "② 抽強邊緣", "③ 斷線（紅溝藍稜）", "④ 從參考相機投到模型", "⑤ 沿斷線切邊、壓溝"], W=1900, H=H,
                    title="breakline-detail 做法：概念圖的強邊緣 → 斷線 → 投影到模型表面 → 切三道平行邊、中線壓下（溝）或推出（稜），溝底頂點色變暗；三角形不超過原本 1.45 倍（%s）" % i)
    row.save(os.path.join(out, "%s_proc.jpg" % KEY), quality=85)
    print("ok proc")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "site": site(a[1], a[2], a[3])
    else: proc(a[1], a[2], a[3])
