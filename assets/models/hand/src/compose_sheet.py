# -*- coding: utf-8 -*-
"""把 8 張對照圖（4 個手勢 × 手心／手背）加上中文標籤，拼成總覽 overview.jpg（筆電用 PIL 跑）
V0.3.17b：最右邊加一欄「主角膚色參考」（render_skin.py 算的主角手／臉／toon 手＋色塊、ΔE）"""
import os, json
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__))
IMG = os.path.join(HERE, '../../../../docs/experiments/hand_model/img'); WORK = os.path.join(HERE, '../work')
POSE = [('open', '張開手'), ('fist', '握拳'), ('sword', '劍指'), ('thumbsup', '比讚'), ('user_pose_four_thumbin', '拇指彎進手心'), ('user_pose_two_fingers', '食中指伸直'), ('user_pose_index_up', '只伸食指')]
NP = len(POSE)
try: F = ImageFont.truetype('C:/Windows/Fonts/msjh.ttc', 22); FS = ImageFont.truetype('C:/Windows/Fonts/msjh.ttc', 15)
except Exception: F = FS = ImageFont.load_default()
W, H, RW = 600, 320, 240


def ld(p, side):
    fp = os.path.join(IMG, f'{p}_{side}.png'); fp = fp if os.path.exists(fp) else fp[:-4] + '.jpg'
    return Image.open(fp).convert('RGB').resize((W, H))


def tile(name, size):
    a = Image.open(os.path.join(IMG, f'skin_{name}.png')).convert('RGBA').resize((size, size))
    bg = Image.new('RGBA', a.size, (107, 110, 115, 255)); bg.alpha_composite(a); return bg.convert('RGB')


def ref_column():
    """V0.3.17d：膚色按主角——主角手／臉／toon 手 vs 新手（均勻白色環境光下的亮面中位數）＋ΔE"""
    cmp = json.load(open(os.path.join(WORK, 'skin_compare.json'), encoding='utf8'))
    col = Image.new('RGB', (RW, H * NP), (45, 45, 48)); d = ImageDraw.Draw(col)
    d.text((8, 6), '主角膚色參考（同一光照）', font=FS, fill=(255, 255, 255)); y = 34
    for nm, zh, key in (('hero_hand', '主角手（寫實）', None), ('new_real', '新寫實手', 'render new_real vs hero_hand'), ('hero_face', '主角臉（參考）', None),
                        ('hero_toon_hand', '主角手（toon）', None), ('new_anime', '新動漫手', 'render new_anime vs hero_toon_hand')):
        col.paste(tile(nm, 150), (8, y)); lab = cmp[nm]['render_lab']; rgb = tuple(int(round(x * 255)) for x in cmp[nm]['render_srgb'])
        d.rectangle((164, y + 6, 232, y + 56), fill=rgb); d.text((8, y + 152), zh, font=FS, fill=(255, 255, 255))
        d.text((164, y + 62), f'L{lab[0]:.0f}', font=FS, fill=(220, 220, 220)); d.text((164, y + 80), f'a{lab[1]:.0f} b{lab[2]:.0f}', font=FS, fill=(220, 220, 220))
        if key: d.text((164, y + 104), f'ΔE {cmp["dE"][key][0]:.1f}', font=FS, fill=(255, 230, 120))
        y += 250
    return col


def photo_column():
    """_private 版：每一列放使用者照片（手心列＝手心照、手背列＝手背照）"""
    from PIL import ImageOps
    col = Image.new('RGB', (RW, H * 4 * 2), (45, 45, 48))
    return col


rows = []
for p, zh in POSE:
    for side, sz in (('palm', '手心'), ('back', '手背')):
        im = ld(p, side); d = ImageDraw.Draw(im); d.rectangle((0, 0, 150, 30), fill=(30, 30, 30)); d.text((8, 3), f'{zh}・{sz}', font=F, fill=(255, 255, 255))
        rows.append(im)
lt = json.load(open(os.path.join(WORK, 'log_export.json'), encoding='utf8'))['export']
head = Image.new('RGB', (W, 40), (30, 30, 30)); d = ImageDraw.Draw(head)
for k, t in enumerate(['舊手 680 面', f'新寫實 {lt["real"]["tris"]:,} 面', f'新動漫 {lt["anime"]["tris"]:,} 面']): d.text((10 + k * W // 3, 10), t, font=FS, fill=(255, 255, 255))
sheet = Image.new('RGB', (W * 2 + RW, 40 + H * NP), (60, 60, 60))
sheet.paste(head, (0, 0)); sheet.paste(head, (W, 0))
for i, im in enumerate(rows): sheet.paste(im, ((i % 2) * W, 40 + (i // 2) * H))
sheet.paste(ref_column(), (W * 2, 40))
sheet.save(os.path.join(IMG, 'overview.jpg'), quality=88)
s = sheet.copy(); s.thumbnail((512, 512)); s.save(os.path.join(IMG, 'overview_512.jpg'), quality=85)
print(sheet.size)
# _private：每個手勢一列＝ 手心算圖｜手背算圖｜使用者照片（手心、手背），只放本機（.gitignore img/*_private*）
from PIL import ImageOps
ph = {}
for nm in ('user_palm', 'user_back'):
    im = ImageOps.exif_transpose(Image.open(os.path.join(HERE, '../ref_private', nm + '.jpg'))).convert('RGB'); im.thumbnail((H * 1.3, H)); ph[nm] = im
PW = max(p.width for p in ph.values())
priv = Image.new('RGB', (W * 2 + PW * 2, 40 + H * NP), (60, 60, 60)); priv.paste(head, (0, 0)); priv.paste(head, (W, 0))
d = ImageDraw.Draw(priv); d.text((W * 2 + 10, 10), '使用者照片（只放本機；彎曲手勢已左右翻回右手）', font=FS, fill=(255, 255, 255))
for i, im in enumerate(rows): priv.paste(im, ((i % 2) * W, 40 + (i // 2) * H))
for r, (p, zh) in enumerate(POSE):
    if p.startswith('user_pose'):   # 彎曲手勢：那張照片（前鏡頭鏡像，左右翻回右手）
        im = ImageOps.exif_transpose(Image.open(os.path.join(HERE, '../ref_private', p + '.jpg'))).convert('RGB').transpose(Image.FLIP_LEFT_RIGHT); im.thumbnail((PW * 2, H))
        priv.paste(im, (W * 2 + (PW * 2 - im.width) // 2, 40 + r * H))
    else:   # 張開手：手心照、手背照；其他 FK 手勢沒有照片
        if p == 'open': priv.paste(ph['user_palm'], (W * 2, 40 + r * H)); priv.paste(ph['user_back'], (W * 2 + PW, 40 + r * H))
        else: d.text((W * 2 + 20, 40 + r * H + H // 2), '（這個手勢沒有照片）', font=FS, fill=(200, 200, 200))
priv.save(os.path.join(IMG, 'overview_private.jpg'), quality=85)
s = priv.copy(); s.thumbnail((512, 512)); s.save(os.path.join(IMG, 'overview_private_512.jpg'), quality=85)
