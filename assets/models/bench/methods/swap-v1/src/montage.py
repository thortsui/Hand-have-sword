# -*- coding: utf-8 -*-
# 「舊模型｜新模型」遊戲內截圖拼圖，每隻一張：上排＝遊戲路徑近照（同一個框裁切），下排＝四種姿勢（靜止｜走路｜攻擊｜特殊）
# 用法：python montage.py <t13-out 資料夾（含 old/ new/）> <輸出資料夾...>
import os, sys, json, shutil
from PIL import Image, ImageDraw, ImageFont
src, outs = sys.argv[1], sys.argv[2:]
try: F = ImageFont.truetype('C:/Windows/Fonts/msjh.ttc', 22); FS = ImageFont.truetype('C:/Windows/Fonts/msjh.ttc', 16)
except Exception: F = FS = ImageFont.load_default()
J = {w: json.load(open(os.path.join(src, w, 'monswap.json'), encoding='utf-8')) for w in ('old', 'new')}
C = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'choice.json'), encoding='utf-8'))
for o in outs: os.makedirs(o, exist_ok=True)
for t in J['new']['types']:
    ro, rn = J['old']['types'][t]['game']['rect'], J['new']['types'][t]['game']['rect']
    x0, y0 = max(0, min(ro[0], rn[0]) - 30), max(0, min(ro[1], rn[1]) - 30); x1, y1 = min(900, max(ro[2], rn[2]) + 30), min(560, max(ro[3], rn[3]) + 30)
    g = [Image.open(os.path.join(src, w, f'game-{t}.png')).convert('RGB').crop((x0, y0, x1, y1)) for w in ('old', 'new')]
    s = min(1.0, 520 / g[0].height, 560 / g[0].width); g = [i.resize((int(i.width * s), int(i.height * s))) for i in g]
    p = [Image.open(os.path.join(src, w, f'pose-{t}.png')).convert('RGB').resize((560, 348)) for w in ('old', 'new')]
    W = max(g[0].width * 2, 1120) + 30; Hh = 44 + g[0].height + 40 + 348 + 30
    im = Image.new('RGB', (W, Hh), (250, 250, 248)); d = ImageDraw.Draw(im)
    d.text((10, 8), f'{t}　舊模型（左）｜新模型（右，{C.get(t, "?")}）', fill=(0, 0, 0), font=F)
    cx = (W - g[0].width * 2 - 10) // 2; im.paste(g[0], (cx, 44)); im.paste(g[1], (cx + g[0].width + 10, 44))
    y = 44 + g[0].height + 8; d.text((10, y + 6), '動作：靜止｜走路｜攻擊｜特殊（左舊、右新）', fill=(60, 60, 60), font=FS)
    im.paste(p[0], (10, y + 32)); im.paste(p[1], (W - 570, y + 32))
    for o in outs: im.save(os.path.join(o, f'{t}.jpg'), quality=85)
print('ok', len(J['new']['types']))
