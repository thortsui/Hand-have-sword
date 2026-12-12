# 把防過擬合檢查圖拼成總表：每列一個模型：原 3/4 背｜新 3/4 背｜原 側面｜新 側面
import os, sys
from PIL import Image, ImageDraw
from make_imgs import font
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "check")
ids = sys.argv[1].split(","); out = sys.argv[2]; s = 200
im = Image.new("RGB", (130 + 4 * s, len(ids) * s), (255, 255, 255)); d = ImageDraw.Draw(im)
for r, i in enumerate(ids):
    d.text((4, r * s + 80), i, fill=(0, 0, 0), font=font(18))
    for c, (t, v) in enumerate((("orig", "back34"), ("new", "back34"), ("orig", "side"), ("new", "side"))):
        p = os.path.join(D, "%s_%s_%s.png" % (i, t, v))
        if os.path.exists(p): im.paste(Image.open(p).convert("RGB").resize((s, s)), (130 + c * s, r * s))
im.save(out, quality=80)
