# 合成臉部對照圖：python face_compare.py <輪次 例如 r03 或 3>
# 把 face_loop/rNN/front.png、side.png 補上概念圖的淺灰背景（覆寫成 RGB），再做 compare.png：
#   上排：概念圖正面｜模型正面    下排：概念圖側面｜模型側面
import os, sys
from PIL import Image, ImageDraw, ImageFont
sys.stdout.reconfigure(encoding="utf-8")
SRC = os.path.dirname(os.path.abspath(__file__))
FL = os.path.join(os.path.dirname(SRC), "face_loop")
BG = (192, 190, 191)          # 概念圖背景灰
rn = sys.argv[1] if len(sys.argv) > 1 else "r00"
if not rn.startswith("r"): rn = "r%02d" % int(rn)
D = os.path.join(FL, rn)

def flat(p):
    im = Image.open(p)
    if im.mode == "RGBA":
        b = Image.new("RGB", im.size, BG); b.paste(im, mask=im.split()[3]); b.save(p); return b
    return im.convert("RGB")

tiles = [[Image.open(os.path.join(FL, "ref_front.png")).convert("RGB"), flat(os.path.join(D, "front.png"))],
         [Image.open(os.path.join(FL, "ref_side.png")).convert("RGB"), flat(os.path.join(D, "side.png"))]]
S = 512
out = Image.new("RGB", (S * 2 + 6, S * 2 + 6), (255, 255, 255))
for r, row in enumerate(tiles):
    for c, im in enumerate(row):
        out.paste(im.resize((S, S)), (c * (S + 6), r * (S + 6)))
try:
    font = ImageFont.truetype(r"C:\Windows\Fonts\msjh.ttc", 22)
except Exception:
    font = ImageFont.load_default()
dr = ImageDraw.Draw(out)
for (x, y, t) in ((8, 6, "概念圖 正面"), (S + 14, 6, "模型 %s 正面" % rn), (8, S + 12, "概念圖 側面"), (S + 14, S + 12, "模型 %s 側面" % rn)):
    dr.rectangle((x - 4, y - 2, x + 10 + 22 * len(t) * 0.8, y + 28), fill=(0, 0, 0))
    dr.text((x, y), t, fill=(255, 255, 255), font=font)
out.save(os.path.join(D, "compare.png"))
print("對照圖", os.path.join(D, "compare.png"))

# 亮度對照（臉頰、額頭附近的平均亮度 0–255；用來調燈，不是評分）
def lum(im, box):
    g = im.convert("L").crop(box); h = g.histogram(); n = sum(h)
    return sum(i * c for i, c in enumerate(h)) / max(n, 1)
fb = (180, 200, 330, 300)   # 正面：雙眼下方到鼻翼一帶
print("亮度 概念正面 %.0f  模型正面 %.0f" % (lum(tiles[0][0], fb), lum(tiles[0][1], fb)))
