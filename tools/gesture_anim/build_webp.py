# 技能表手勢動畫（skgif）：把 render-frames.js 渲染的逐格 PNG 合成 animated WebP（透明背景），存到 assets/ui/gesture_anim/<手勢>.webp
# 用法（DGX，Pillow 要有 webp_anim）：python3 tools/gesture_anim/build_webp.py [邊長 px，預設 200] [品質 0~100，預設 72]
# 時間軸（每段約 1.5 秒，慢到看得清楚）：第一格（放鬆）停 0.25 秒 → 中間每格 50 ms（18 格＝0.9 秒，慢慢變成手勢）→ 最後一格停 0.35 秒（之後停在最後一格，播一次）
# 另外輸出 overview.png（全部手勢的最後一格拼成一張總覽，縮小）、manifest.json（每段的長度、手心／指尖位置）
import json, os, sys
from PIL import Image, ImageDraw, ImageOps
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
SRC = os.path.join(HERE, 'out'); DST = os.path.join(ROOT, 'assets', 'ui', 'gesture_anim')
SZ = int(sys.argv[1]) if len(sys.argv) > 1 else 256; Q = int(sys.argv[2]) if len(sys.argv) > 2 else 60
T0, TM, T1 = 250, 50, 350
os.makedirs(DST, exist_ok=True)
# 只重渲染部分手勢時 out/anchors.json 只有那幾個 → 有 anchors_all.json（合併過的）就用它
AP = os.path.join(HERE, 'anchors_all.json')
anc = json.load(open(AP if os.path.exists(AP) else os.path.join(SRC, 'anchors.json')))
# 渲染出來是右手手心朝鏡頭（拇指在畫面右邊）；技能表的 2D 手右手拇指在左邊 → 左右翻（手心、指尖位置的 x 也跟著翻）
# 所有手勢、所有格共同的裁切框（手不會在段落之間跳位置），四周留一點邊
box = None
for g in anc:
    for f in sorted(os.listdir(os.path.join(SRC, g))):
        bb = Image.open(os.path.join(SRC, g, f)).getchannel('A').getbbox()
        if bb: box = bb if box is None else (min(box[0], bb[0]), min(box[1], bb[1]), max(box[2], bb[2]), max(box[3], bb[3]))
W0 = Image.open(os.path.join(SRC, 'open', '000.png')).size[0]
side = max(box[2] - box[0], box[3] - box[1]) + 12; cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
crop = (int(cx - side / 2), int(cy - side / 2), int(cx - side / 2) + side, int(cy - side / 2) + side)
man = {'size': SZ, 'dur': 0, 'g': {}}
tot = 0
for g in anc:
    fs = sorted(os.listdir(os.path.join(SRC, g)))
    frames = [ImageOps.mirror(Image.open(os.path.join(SRC, g, f)).convert('RGBA').crop(crop).resize((SZ, SZ), Image.LANCZOS)) for f in fs]
    du = [T0] + [TM] * (len(frames) - 2) + [T1]
    out = os.path.join(DST, g + '.webp')
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=du, loop=1, quality=Q, method=6, lossless=False, alpha_quality=40, minimize_size=True, allow_mixed=False)
    n = os.path.getsize(out); tot += n
    cv = lambda p: [round(1 - (p[0] * W0 - crop[0]) / side, 3), round((p[1] * W0 - crop[1]) / side, 3)]
    man['g'][g] = {k: cv(v) for k, v in anc[g].items()}; man['g'][g]['kb'] = round(n / 1024, 1)
    man['dur'] = sum(du)
    print(g, len(frames), 'frames', round(n / 1024, 1), 'KB')
json.dump(man, open(os.path.join(DST, 'manifest.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
print('total', round(tot / 1024, 1), 'KB', 'crop', crop)
# 總覽圖：每個手勢 4 格（放鬆、1/3、2/3、完成），深色底
G = list(anc); cell = 120; cols = 4
sheet = Image.new('RGB', (cell * cols + 110, cell * len(G)), (26, 20, 12)); d = ImageDraw.Draw(sheet)
for r, g in enumerate(G):
    fs = sorted(os.listdir(os.path.join(SRC, g)))
    for c, k in enumerate([0, len(fs) // 3, 2 * len(fs) // 3, len(fs) - 1]):
        im = ImageOps.mirror(Image.open(os.path.join(SRC, g, fs[k])).convert('RGBA').crop(crop).resize((cell, cell), Image.LANCZOS))
        sheet.paste(im, (110 + c * cell, r * cell), im)
    d.text((6, r * cell + cell // 2 - 6), g, fill=(230, 200, 120))
sheet.save(os.path.join(DST, '..', '..', '..', 'docs', 'experiments', 'skill_gif', 'overview.png')) if os.makedirs(os.path.join(ROOT, 'docs', 'experiments', 'skill_gif'), exist_ok=True) is None else None
