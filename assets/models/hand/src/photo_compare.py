# -*- coding: utf-8 -*-
"""V0.3.17c：把「同角度算圖」（render_photo）疊回使用者照片的座標，做並排與疊圖；量色差。
含照片的輸出一律檔名加 _private（docs/experiments/hand_model/img/*_private* 在 .gitignore）。
用法：python photo_compare.py"""
import os, sys, json
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from hand_lib import Ref, Hand, adjust_skeleton, PhotoMap, srgb2lab, de76, de2000, REF_PRIVATE, ROOT
IMG = ROOT + '/docs/experiments/hand_model/img'; WORK = ROOT + '/assets/models/hand/work'
RI = json.load(open(WORK + '/photo_render.json'))
H = Hand(adjust_skeleton(Ref()))
try: F = ImageFont.truetype('C:/Windows/Fonts/msjh.ttc', 28)
except Exception: F = ImageFont.load_default()
SP = json.load(open(REF_PRIVATE + '/skin_photo.json', encoding='utf8'))
out = {}; rows = []
for nm in ('user_palm', 'user_back'):
    pm = PhotoMap(H, nm); z = np.load(REF_PRIVATE + f'/photo_{nm}.npz'); Hh, Ww = pm.core.shape
    photo = (np.clip(z['albedo'].astype(np.float32), 0, 1) * 255).astype(np.uint8)   # 白平衡＋去光照前的照片看起來比較像原本 → 用原圖
    from PIL import ImageOps
    orig = np.asarray(ImageOps.exif_transpose(Image.open(REF_PRIVATE + f'/{nm}.jpg')).convert('RGB').resize((Ww, Hh), Image.LANCZOS))
    ri = RI[nm]; cL, cV = ri['center_LV']; mpp = ri['mm_per_px']; RW, RH = ri['size']; sx = -1 if ri['mirror_L'] else 1
    # 照片像素 → (L,V) → 算圖像素
    yy, xx = np.mgrid[0:Hh, 0:Ww].astype(np.float32)
    Ai = np.linalg.inv(pm.Aff[:2]); o0 = pm.Aff[2]
    L = (xx - o0[0]) * Ai[0, 0] + (yy - o0[1]) * Ai[1, 0]; V = (xx - o0[0]) * Ai[0, 1] + (yy - o0[1]) * Ai[1, 1]
    u = (sx * (L - cL) / mpp + RW / 2).astype(np.float32); v = (-(V - cV) / mpp + RH / 2).astype(np.float32)
    res = {}
    for kind in ('real', 'anime'):
        r = np.asarray(Image.open(IMG + f'/photo_{nm}_{kind}.png').convert('RGBA')).astype(np.float32) / 255
        w = cv2.remap(r, u, v, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        a = w[..., 3:4]; comp = (w[..., :3] * a + orig / 255 * (1 - a)); over = orig / 255 * 0.5 + comp * 0.5
        # 色差：手掌核心區（照片多邊形內、遮罩內縮 3 mm）且算圖不透明的地方，各取中位數
        poly = np.zeros((Hh, Ww), np.uint8); cv2.fillPoly(poly, [pm.P[[0, 1, 2, 5, 9, 13, 17]].astype(np.int32)], 1)
        sel = (poly > 0) & pm.core & (a[..., 0] > 0.99)
        Lr = srgb2lab(w[..., :3][sel]); lo, hi = np.percentile(Lr[:, 0], [25, 85]); kr = (Lr[:, 0] >= lo) & (Lr[:, 0] <= hi)
        rl = srgb2lab(np.median(w[..., :3][sel][kr], 0)); pl = np.array(SP[nm]['skin_lab'])
        # 輪廓重疊：照片皮膚遮罩 vs 算圖不透明（IoU）
        m1 = z['mask'] > 0; m2 = a[..., 0] > 0.5; iou = float((m1 & m2).sum() / max((m1 | m2).sum(), 1))
        res[kind] = {'render_lab': [round(float(x), 2) for x in rl], 'photo_lab(白平衡)': SP[nm]['skin_lab'], 'dE76': round(de76(rl, pl), 2), 'dE2000': round(de2000(rl, pl), 2), 'silhouette_IoU': round(iou, 3)}
        tiles = [Image.fromarray(orig), Image.fromarray((np.clip(comp, 0, 1) * 255).astype(np.uint8)), Image.fromarray((np.clip(over, 0, 1) * 255).astype(np.uint8))]
        row = Image.new('RGB', (Ww * 3, Hh), (40, 40, 40))
        for k, t in enumerate(tiles): row.paste(t, (k * Ww, 0))
        d = ImageDraw.Draw(row)
        for k, t in enumerate(['使用者照片' + ('（手心）' if nm == 'user_palm' else '（手背）'), f'新{"寫實" if kind == "real" else "動漫"}版（同角度）', f'疊圖 50%　ΔE {res[kind]["dE76"]:.1f}　輪廓 IoU {iou:.2f}']):
            d.rectangle((k * Ww, 0, k * Ww + 560, 44), fill=(20, 20, 20)); d.text((k * Ww + 10, 6), t, font=F, fill=(255, 255, 255))
        rows.append(row)
    out[nm] = res
sheet = Image.new('RGB', (rows[0].width, sum(r.height for r in rows)), (40, 40, 40)); y = 0
for r in rows: sheet.paste(r, (0, y)); y += r.height
sheet.save(IMG + '/photo_compare_private.jpg', quality=85)
s = sheet.copy(); s.thumbnail((512, 512)); s.save(IMG + '/photo_compare_private_512.jpg', quality=85)
json.dump(out, open(WORK + '/photo_compare.json', 'w', encoding='utf8'), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False))
