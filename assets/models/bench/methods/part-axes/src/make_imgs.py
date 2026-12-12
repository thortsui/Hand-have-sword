# 網頁圖：<key>_<id>.jpg＝「概念圖｜原模型｜新模型」三格（從 bench 對照圖裁出來），寬 1500、品質 85
import os, sys, json
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__)); BENCH = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SITE = r"C:/Users/ethan/AppData/Local/Temp/claude/s/815745965785/scratchpad/modelsite/img"; os.makedirs(SITE, exist_ok=True)
KEY = "part-axes"
def font(n):
    for p in (r"C:/Windows/Fonts/msjh.ttc", r"C:/Windows/Fonts/msjhbd.ttc"):
        if os.path.exists(p): return ImageFont.truetype(p, n)
    return ImageFont.load_default()
def panels(path):
    im = Image.open(path).convert("RGB"); w = (im.size[0] - 8) // 3
    return [im.crop((i * (w + 4), 74, i * (w + 4) + w, 74 + 360)) for i in range(3)]
def entry(tag, i): return json.load(open(os.path.join(BENCH, "results", tag, "entries", i + ".json"), encoding="utf8"))["scores"]
if __name__ == "__main__":
    ids = sys.argv[1].split(",")
    for i in ids:
        b = panels(os.path.join(BENCH, "results", "baseline", "img", i + ".jpg")) if os.path.exists(os.path.join(BENCH, "results", "baseline", "img", i + ".jpg")) else panels(os.path.join(BENCH, "img", i + ".jpg"))
        n = panels(os.path.join(BENCH, "results", KEY, "img", i + ".jpg"))
        sb, sn = entry("baseline", i), entry(KEY, i)
        W = 1500; pw = (W - 20) // 3; ph = int(360 * pw / b[0].size[0]); top = 54
        out = Image.new("RGB", (W, ph + top + 40), (245, 244, 240)); d = ImageDraw.Draw(out)
        for k, p in enumerate([b[0], b[1], n[1]]): out.paste(p.resize((pw, ph), Image.LANCZOS), (5 + k * (pw + 5), top))
        d.text((10, 8), "%s　部位比例差異軸（part-axes）　總分 %.1f → %.1f（%+.1f）" % (i, sb["total"], sn["total"], sn["total"] - sb["total"]), fill=(20, 20, 20), font=font(26))
        for k, t in enumerate(["概念圖", "原模型（IoU %.3f、比例誤差 %.3f）" % (sb["iou"], sb["prop_err"]), "新模型（IoU %.3f、比例誤差 %.3f）" % (sn["iou"], sn["prop_err"])]):
            d.text((12 + k * (pw + 5), top + ph + 6), t, fill=(40, 40, 40), font=font(20))
        out.save(os.path.join(SITE, "%s_%s.jpg" % (KEY, i)), quality=85)
    print("ok", len(ids))
    