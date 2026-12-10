# 把概念圖的正面臉、右側面臉兩格裁成 512×512 參考圖（一般 Python + PIL）
# 用法：python face_ref_crop.py   → face_loop/ref_front.png、ref_side.png
# 概念圖 1792×1008：左上格 x 0–562、上排中格 x 566–1138，上排高 0–406（白色格線已量過）
import os
from PIL import Image
SRC = os.path.dirname(os.path.abspath(__file__))
CHARS = os.path.dirname(SRC)
CONCEPT = os.path.join(CHARS, "..", "..", "concept", "characters-v5", "01-hero-details-d.jpg")
OUT = os.path.join(CHARS, "face_loop")
S = 406                      # 正方形邊長＝格子高度（頭頂到頸部上段）
BOXES = {
    "ref_front": (77, 0),    # 臉中線約 x=280
    "ref_side": (612, 0),    # 鼻尖約 x=642、後腦約 x=1000
}
if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    im = Image.open(CONCEPT).convert("RGB")
    for name, (x, y) in BOXES.items():
        im.crop((x, y, x + S, y + S)).resize((512, 512), Image.LANCZOS).save(os.path.join(OUT, name + ".png"))
        print("存", name)
