# -*- coding: utf-8 -*-
# 其他角度檢查總表：每隻一列「原 3/4 背面｜新 3/4 背面｜原側面｜新側面」→ work/off/final/sheet{1,2}.jpg
import os, json
from PIL import Image, ImageDraw, ImageFont
H = os.path.dirname(os.path.abspath(__file__)); D = os.path.join(H, '..', 'work', 'off', 'final')
C = json.load(open(os.path.join(H, '..', 'choice.json'), encoding='utf-8')); ids = list(C)
try: F = ImageFont.truetype('C:/Windows/Fonts/msjh.ttc', 18)
except Exception: F = ImageFont.load_default()
S = 230
for part, sub in ((1, ids[:8]), (2, ids[8:])):
    im = Image.new('RGB', (S * 4 + 110, S * len(sub) + 30), (255, 255, 255)); d = ImageDraw.Draw(im)
    for c, t in enumerate(['原 3/4背面', '新 3/4背面', '原 側面', '新 側面']): d.text((110 + c * S + 6, 4), t, fill=(0, 0, 0), font=F)
    for r, i in enumerate(sub):
        d.text((4, 30 + r * S + 90), f'{i}\n{C[i]}', fill=(0, 0, 0), font=F)
        for c, (w, a) in enumerate([('orig', 'back'), ('new', 'back'), ('orig', 'side'), ('new', 'side')]):
            p = os.path.join(D, w, f'{i}_{a}.png')
            if os.path.exists(p):
                x = Image.open(p).convert('RGBA'); bg = Image.new('RGBA', x.size, (200, 200, 196, 255)); bg.alpha_composite(x)
                im.paste(bg.convert('RGB').resize((S, S)), (110 + c * S, 30 + r * S))
    im.save(os.path.join(D, f'sheet{part}.jpg'), quality=85)
print('ok')
