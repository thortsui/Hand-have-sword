# -*- coding: utf-8 -*-
"""V0.3.17d：三張彎曲手勢「照片｜模型同角度｜疊圖」（含照片 → _private，只放本機）
算圖的相機＝照片左右翻回來之後的正交投影 → 算圖再左右翻一次就跟原照片對齊。"""
import os, sys, json
import numpy as np
from PIL import Image, ImageOps, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from hand_lib import REF_PRIVATE, ROOT
IMG = ROOT + '/docs/experiments/hand_model/img'; WORK = ROOT + '/assets/models/hand/work'
PP = json.load(open(WORK + '/pose_photos.json', encoding='utf8'))
Q = json.load(open(WORK + '/log_render_pose_photos.json', encoding='utf8'))['pose_photos']
try: F = ImageFont.truetype('C:/Windows/Fonts/msjh.ttc', 26)
except Exception: F = ImageFont.load_default()
rows = []; stats = {}
for nm, v in PP.items():
    W, Hh = v['size']; w, h = W // 4, Hh // 4
    ph = ImageOps.exif_transpose(Image.open(REF_PRIVATE + f'/{nm}.jpg')).convert('RGB').resize((w, h), Image.LANCZOS)
    tiles = [ph]
    for kind in ('real', 'anime'):
        r = Image.open(IMG + f'/pose_{nm}_{kind}.png').convert('RGBA').transpose(Image.FLIP_LEFT_RIGHT).resize((w, h))
        comp = ph.convert('RGBA'); comp.alpha_composite(r); tiles.append(comp.convert('RGB'))
        if kind == 'real':
            ov = Image.blend(ph, comp.convert('RGB'), 0.5); tiles.append(ov)
            # 輪廓 IoU（照片皮膚遮罩：R>B+15 且 R>G）
            a = np.asarray(ph).astype(int); m1 = (a[..., 0] > a[..., 2] + 15) & (a[..., 0] > a[..., 1]) & (a[..., 0] > 70)
            m2 = np.asarray(r)[..., 3] > 128; stats[nm] = round(float((m1 & m2).sum() / max((m1 | m2).sum(), 1)), 3)
    row = Image.new('RGB', (w * 4, h), (40, 40, 40))
    for k, t in enumerate(tiles): row.paste(t, (k * w, 0))
    d = ImageDraw.Draw(row)
    for k, t in enumerate([f'照片：{v["zh"]}', '新寫實（同角度）', f'疊圖 50%（輪廓 IoU {stats[nm]:.2f}）', '新動漫（同角度）']):
        d.rectangle((k * w, 0, k * w + 470, 38), fill=(20, 20, 20)); d.text((k * w + 8, 4), t, font=F, fill=(255, 255, 255))
    rows.append(row)
sheet = Image.new('RGB', (rows[0].width, sum(r.height for r in rows)), (40, 40, 40)); y = 0
for r in rows: sheet.paste(r, (0, y)); y += r.height
sheet.save(IMG + '/pose_compare_private.jpg', quality=85)
s = sheet.copy(); s.thumbnail((512, 512)); s.save(IMG + '/pose_compare_private_512.jpg', quality=85)
json.dump(stats, open(WORK + '/pose_compare.json', 'w'), indent=1); print(stats)
