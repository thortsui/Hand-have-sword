# 網頁圖：概念圖｜原模型｜新模型（skyline-layout_<id>.jpg），以及方法流程圖 skyline-layout_proc.jpg。本機跑（只用 PIL／numpy）。
# python make_site.py <輸出資料夾>
import os, sys, json
import numpy as np
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__)); M = os.path.dirname(HERE); BENCH = os.path.abspath(os.path.join(M, "..", ".."))
OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)
def font(n):
    for p in ["C:/Windows/Fonts/msjh.ttc", "/fonts/NotoSansCJK-Regular.ttc"]:
        if os.path.exists(p): return ImageFont.truetype(p, n)
    return ImageFont.load_default()
ids = ["ss-scene-" + s for s in "bakery cottage forest gate lane mirror plaza shop tragedy".split()] + ["street-" + s for s in "bakery flower lane cottage gate".split()] + ["forest2"]
def score(tag, i):
    p = os.path.join(BENCH, "results", tag, "entries", i + ".json")
    return json.load(open(p, encoding="utf8"))["scores"] if os.path.exists(p) else None
PW, PH = 496, 279
for i in ids:
    a = os.path.join(BENCH, "ref", i + "_concept.png"); b = os.path.join(BENCH, "results", "baseline", "raw", i, "render.png"); c = os.path.join(BENCH, "results", "skyline-layout", "raw", i, "render.png")
    if not all(os.path.exists(x) for x in (a, b, c)): print("缺圖", i); continue
    s0, s1 = score("baseline", i), score("skyline-layout", i)
    W = Image.new("RGB", (PW * 3 + 8, PH + 64), (245, 244, 240)); d = ImageDraw.Draw(W)
    for k, p in enumerate((a, b, c)): W.paste(Image.open(p).convert("RGB").resize((PW, PH), Image.LANCZOS), (k * (PW + 4), 34))
    d.text((8, 6), "%s　天際線剖面配置 skyline-layout　總分 %.1f → %.1f（%+.1f）　遠中近景 mIoU %.3f → %.3f　深度順序 %.2f → %.2f" % (
        i, s0["total"], s1["total"], s1["total"] - s0["total"], s0["layer_miou"], s1["layer_miou"], s0["depth_rho"], s1["depth_rho"]), fill=(20, 20, 20), font=font(17))
    for k, t in enumerate(["概念圖", "原模型（基準）", "新模型（skyline-layout）"]): d.text((k * (PW + 4) + 6, PH + 38), t, fill=(40, 40, 40), font=font(16))
    W.save(os.path.join(OUT, "skyline-layout_%s.jpg" % i), quality=85)
# 流程圖：以 ss-scene-forest 為例
pid = sys.argv[2] if len(sys.argv) > 2 else "ss-scene-forest"
z = np.load(os.path.join(M, "out", pid + "_dbg.npz")); log = json.load(open(os.path.join(M, "out", pid + ".json"), encoding="utf8"))
def terc(D):
    v = np.where(np.isfinite(D), D, 1e9); q1, q2 = np.quantile(v, [1 / 3, 2 / 3]); return np.where(v <= q1, 0, np.where(v <= q2, 1, 2))
def prof(L):
    H = L.shape[0]; out = []
    for k in (0, 1):
        m = L <= k; out.append(np.where(m.any(0), np.argmax(m, 0), H))
    return out
COL = np.array([[220, 70, 60], [240, 190, 60], [70, 110, 200]], np.uint8)
def layer_img(L, profs, profs_c=None, S=5):
    im = Image.fromarray(COL[L]).resize((L.shape[1] * S, L.shape[0] * S), Image.NEAREST); d = ImageDraw.Draw(im)
    for k, (p, c) in enumerate(zip(profs, [(120, 0, 0), (120, 90, 0)])):
        d.line([(x * S + S // 2, int(p[x]) * S) for x in range(len(p))], fill=(255, 255, 255), width=4); d.line([(x * S + S // 2, int(p[x]) * S) for x in range(len(p))], fill=c, width=2)
    if profs_c:
        for p in profs_c:
            for x in range(0, len(p), 2): d.line([(x * S, int(p[x]) * S), (x * S + S, int(p[x]) * S)], fill=(0, 0, 0), width=2)
    return im
Lc, L0, L1 = terc(-(-z["dc"][0])), terc(z["d0"][0]), terc(z["d1"][0])
Lc = terc(z["dc"][0])
pc = prof(Lc)
P1 = Image.open(os.path.join(BENCH, "ref", pid + "_concept.png")).convert("RGB").resize((480, 270), Image.LANCZOS)
P2, P3, P4 = layer_img(Lc, pc), layer_img(L0, prof(L0), pc), layer_img(L1, prof(L1), pc)
W = Image.new("RGB", (480 * 2 + 12, 270 * 2 + 200), (245, 244, 240)); d = ImageDraw.Draw(W)
for k, im in enumerate((P1, P2, P3, P4)): W.paste(im.resize((480, 270)), ((k % 2) * 492, 40 + (k // 2) * 300))
d.text((8, 8), "天際線剖面配置（skyline-layout）流程：%s" % pid, fill=(20, 20, 20), font=font(20))
cap = ["① 概念圖（bench 已算好的 Depth Anything 視差）", "② 概念圖切三層（紅近／黃中／藍遠）＋每欄天際線剖面（近、近＋中）",
       "③ 原模型 ray cast 深度切三層；黑虛線＝概念圖剖面", "④ 移動／縮放／複製場景裡已有的物件後：剖面貼近概念圖"]
for k, t in enumerate(cap): d.text(((k % 2) * 492 + 4, 40 + (k // 2) * 300 + 272), t, fill=(40, 40, 40), font=font(14))
ops = "；".join("%s %s%s" % ({"move": "移動", "scale": "縮放", "dup": "複製", "remove": "刪掉複製品"}[o["op"]], o["unit"], "×%.2f" % o["s"] if o["op"] == "scale" else "") for o in log["ops"][:10])
d.text((8, 270 * 2 + 150), "⑤ 貪婪搜尋（每輪試所有合法動作，選目標函數 0.4×三層mIoU＋0.4×深度順序＋0.2×剖面貼合 進步最多的）：" , fill=(20, 20, 20), font=font(14))
d.text((8, 270 * 2 + 172), ops[:120], fill=(60, 60, 60), font=font(13))
W.save(os.path.join(OUT, "skyline-layout_proc.jpg"), quality=85)
print("完成")
