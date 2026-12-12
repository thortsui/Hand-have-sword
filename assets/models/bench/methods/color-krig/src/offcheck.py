# -*- coding: utf-8 -*-
# 參考視角以外的檢查：比原模型與新模型在 3/4 背面、側面的算圖。
# 幾何沒改（verify.py 已確認），所以這裡看的是「顏色有沒有壞」：剪影要一模一樣、平均色差、最大局部色差（色斑）、細節（邊緣）密度比。
#   python offcheck.py <work/off/名稱>  → <...>/offcheck.txt、sheet.jpg（全部模型的縮圖對照）
import os, sys
import numpy as np
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))
import bench_score as BS
d = sys.argv[1]; ids = sorted({f.rsplit("_", 1)[0] for f in os.listdir(os.path.join(d, "new")) if f.endswith(".png")})
lines = []; tiles = []
for i in ids:
    row = []
    for v in ("back", "side"):
        a = np.asarray(Image.open(os.path.join(d, "orig", "%s_%s.png" % (i, v))).convert("RGBA"), float)
        b = np.asarray(Image.open(os.path.join(d, "new", "%s_%s.png" % (i, v))).convert("RGBA"), float)
        ma, mb = a[..., 3] > 128, b[..., 3] > 128; sil = (ma ^ mb).sum() / max(1, ma.sum())
        m = BS.erode(ma & mb, 3); la, lb = BS.srgb_to_lab(a[..., :3]), BS.srgb_to_lab(b[..., :3])
        de = BS.de2000(la[m], lb[m]) if m.any() else np.zeros(1)
        # 局部色斑：8×8 格平均色差的最大值
        H, W = m.shape; g = 8; cells = []
        for y in range(g):
            for x in range(g):
                mm = m[y * H // g:(y + 1) * H // g, x * W // g:(x + 1) * W // g]
                if mm.sum() > 30: cells.append(float(BS.de2000(la[y * H // g:(y + 1) * H // g, x * W // g:(x + 1) * W // g][mm].mean(0), lb[y * H // g:(y + 1) * H // g, x * W // g:(x + 1) * W // g][mm].mean(0))))
        ea = BS.gray_edges(a[..., :3].astype(np.uint8), BS.erode(ma, 5))[0]; eb = BS.gray_edges(b[..., :3].astype(np.uint8), BS.erode(mb, 5))[0]
        row.append((v, sil, float(np.mean(de)), max(cells) if cells else 0, eb / ea if ea > 0 else 1))
        tiles.append((i, v, Image.fromarray(a.astype(np.uint8)), Image.fromarray(b.astype(np.uint8))))
    s = "%-12s " % i + "　".join("%s：剪影差 %.4f 平均ΔE %.1f 最大格ΔE %.1f 細節比 %.2f" % r for r in row)
    flag = any(r[1] > 0.002 for r in row) or any(r[4] < 0.5 or r[4] > 2.0 for r in row)
    lines.append(s + ("　←要看" if flag else "")); print(lines[-1])
open(os.path.join(d, "offcheck.txt"), "w", encoding="utf8").write("\n".join(lines) + "\n")
# 縮圖總表：每列 4 個（原背｜新背｜原側｜新側）＋ 每頁 2 個模型並排
S = 150; cols = 2; per = 4 * S + 10
rows = (len(ids) + cols - 1) // cols
sheet = Image.new("RGB", (cols * per, rows * (S + 18)), (235, 235, 235)); dr = ImageDraw.Draw(sheet); f = BS.font(13)
for k, i in enumerate(ids):
    x0, y0 = (k % cols) * per, (k // cols) * (S + 18)
    ims = [t for t in tiles if t[0] == i]
    for j, (_, v, a, b) in enumerate(ims):
        for q, im in enumerate((a, b)):
            bg = Image.new("RGBA", im.size, (235, 235, 235, 255)); bg.alpha_composite(im)
            sheet.paste(bg.convert("RGB").resize((S, S)), (x0 + (2 * j + q) * S, y0 + 16))
    dr.text((x0 + 4, y0), "%s（原背｜新背｜原側｜新側）" % i, fill=(20, 20, 20), font=f)
sheet.save(os.path.join(d, "sheet.jpg"), quality=80)
