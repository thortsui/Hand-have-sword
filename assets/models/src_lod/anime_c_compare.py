# -*- coding: utf-8 -*-
"""
anime_c_compare.py — 動漫風格 C 對照圖：參考圖（C_street.jpg 等）＋遊戲內 低／中 截圖並排，下面標字
用法：python -X utf8 assets/models/src_lod/anime_c_compare.py <圖1> <圖2> [<圖3> …] <輸出.jpg> [--labels 'a|b|…'] [--title 標題] [--note 說明]
（第二版起可以放任意張，例：參考｜改前低｜改後低｜改後中）
（截圖由 node tests/anime-c-shot.js 產生；每格縮成同高 540、標題用微軟正黑體）
"""
import argparse
from PIL import Image, ImageDraw, ImageFont

FONT = 'C:/Windows/Fonts/msjh.ttc'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('imgs', nargs='+')
    ap.add_argument('--cols', type=int, default=0, help='排成幾欄（0＝全部一列）；總覽圖用')
    ap.add_argument('--h', type=int, default=540, help='每格高度')
    ap.add_argument('--title', default='商店街：動漫風格 C（低多邊形＋漸層平塗）'); ap.add_argument('--note', default='')
    ap.add_argument('--labels', default='參考圖 C_street.jpg|遊戲內 畫質「低」|遊戲內 畫質「中」')
    a = ap.parse_args()
    H = a.h
    ims = []
    a.out = a.imgs[-1]
    for p in a.imgs[:-1]:
        im = Image.open(p).convert('RGB')
        ims.append(im.resize((round(im.width * H / im.height), H), Image.LANCZOS))
    labels = a.labels.split('|')
    cols = a.cols or len(ims)
    rows = (len(ims) + cols - 1) // cols
    nl = len(a.note.split('\n')) if a.note else 0
    pad, top, lab = 12, 64, 44
    cw = max(i.width for i in ims)
    W = cw * cols + pad * (cols + 1)
    out = Image.new('RGB', (W, top + rows * (H + lab) + 12 + 32 * nl), (24, 22, 28))
    d = ImageDraw.Draw(out)
    f1, f2 = ImageFont.truetype(FONT, 34), ImageFont.truetype(FONT, 26)
    d.text((pad, 14), a.title, font=f1, fill=(240, 232, 220))
    for k, (im, lb) in enumerate(zip(ims, labels + [''] * len(ims))):
        r, c = divmod(k, cols)
        x, y = pad + c * (cw + pad), top + r * (H + lab)
        out.paste(im, (x, y)); d.text((x + 6, y + H + 8), lb, font=f2, fill=(230, 220, 200))
    for k, line in enumerate(a.note.split('\n') if a.note else []):
        d.text((pad, top + rows * (H + lab) + 4 + k * 32), line, font=f2, fill=(190, 184, 170))
    out.save(a.out, quality=90)
    print(a.out, out.size)


if __name__ == '__main__':
    main()
