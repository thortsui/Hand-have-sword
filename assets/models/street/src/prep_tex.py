# 商店街貼圖前處理（一般 python＋PIL 執行，不用 Blender）：
#   python prep_tex.py
# 從 story-souls/tex 讀 <名>_col_n.jpg（已正規化亮度）、_nor.jpg、_orm.jpg，
# 輸出 street/src/tex/（顏色、法線 1024；ORM 512）與 street/src/tex512/（全部 512，手機版）。
# 重新壓成 JPEG（品質見 Q）以符合檔案大小預算。
import os
from PIL import Image, ImageEnhance

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.abspath(os.path.join(HERE, '..', '..', 'story-souls', 'tex'))
OUT = {1024: os.path.join(HERE, 'tex'), 512: os.path.join(HERE, 'tex512')}
NAMES = 'cobble stonewall plaster darkwood plank slate brick iron brass linen bark leaves dirt'.split()
Q = dict(col=75, nor=75, orm=75)
SIZE = {1024: dict(col=1024, nor=1024, orm=512), 512: dict(col=512, nor=256, orm=128)}   # 手機版法線、ORM 再縮
SAT = dict(brick=0.85, brass=0.9, leaves=0.6, dirt=0.8, bark=0.8, darkwood=0.9)   # 顏色圖飽和度（貼圖再乘色調）

for d in OUT.values():
    os.makedirs(d, exist_ok=True)
for n in NAMES:
    for suf in ('col', 'nor', 'orm'):
        p = os.path.join(SRC, f'{n}_{suf}_n.jpg' if suf == 'col' else f'{n}_{suf}.jpg')
        im = Image.open(p).convert('RGB')
        if suf == 'col':
            im = ImageEnhance.Color(im).enhance(SAT.get(n, 0.7))
        for size, d in OUT.items():
            q = Q[suf] if size == 1024 else (66 if suf == 'col' else 72)
            s = SIZE[size][suf]
            im2 = im.resize((s, s), Image.LANCZOS) if im.size[0] != s else im
            im2.save(os.path.join(d, f'{n}_{suf}.jpg'), quality=q, optimize=True)
tot = {s: sum(os.path.getsize(os.path.join(d, f)) for f in os.listdir(d)) for s, d in OUT.items()}
print('貼圖總大小 KB', {k: v // 1024 for k, v in tot.items()})
