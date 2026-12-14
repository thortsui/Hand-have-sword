# 第 6 步：照片｜模型並排（系統 python＋PIL）。python src/face_sketch_s6_compare.py <輸出資料夾> <輪>
#   三排：正面（01-hero-photo-front）、3/4（01-hero-photo-34R）、側面（01-hero-photo-sideR，原圖：臉朝畫面右＝從角色右邊看）
#   照片縮成 704（跟渲染同構圖：正面瞳距 358 px、側面瞳孔→下巴底 535 px，見 face_sketch_s6_eval.py）
#   另外把三張近拍排成 closeup_sheet_s6.png
import sys, os
from PIL import Image, ImageDraw, ImageFont
OUT = sys.argv[1]; TAG = sys.argv[2] if len(sys.argv) > 2 else "s6"
CH = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(CH)))
PH = os.path.join(ROOT, "assets", "concept", "characters-v5", "photo")
try:
    FONT = ImageFont.truetype("C:/Windows/Fonts/msjh.ttc", 22)
except Exception:
    FONT = ImageFont.load_default()
rows = [("01-hero-photo-front.jpg", "front.png", "正面"), ("01-hero-photo-34R.jpg", "q34.png", "3/4（往角色右 35°）"), ("01-hero-photo-sideR.jpg", "side.png", "側面（角色右）")]
W = 704
sheet = Image.new("RGB", (W * 2, W * 3), (40, 40, 40))
d = ImageDraw.Draw(sheet)
for i, (ph, md, lab) in enumerate(rows):
    p = Image.open(os.path.join(PH, ph)).convert("RGB").resize((W, W), Image.LANCZOS)
    mp = os.path.join(OUT, md)
    m = Image.open(mp).convert("RGB").resize((W, W), Image.LANCZOS) if os.path.exists(mp) else Image.new("RGB", (W, W))
    sheet.paste(p, (0, i * W)); sheet.paste(m, (W, i * W))
    d.text((10, i * W + 8), "照片 " + lab, fill=(255, 255, 0), font=FONT)
    d.text((W + 10, i * W + 8), "模型 %s（Eevee、遊戲 GLB）" % TAG, fill=(255, 255, 0), font=FONT)
sheet.save(os.path.join(OUT, "compare_%s.png" % TAG))
cl = ["closeup_eye.png", "closeup_eye_q34.png", "closeup_nose.png", "closeup_mouth.png"]
ims = [Image.open(os.path.join(OUT, c)).convert("RGB") for c in cl if os.path.exists(os.path.join(OUT, c))]
if ims:
    cs = Image.new("RGB", (512 * len(ims), 512))
    for k, im in enumerate(ims): cs.paste(im.resize((512, 512)), (512 * k, 0))
    cs.save(os.path.join(OUT, "closeup_sheet_%s.png" % TAG))
print("合成", os.path.join(OUT, "compare_%s.png" % TAG))
