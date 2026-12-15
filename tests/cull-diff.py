# -*- coding: utf-8 -*-
"""tests/cull-shot.js 截圖的前後比對（CULL_HIDDEN_V0313.md）
用法：python -X utf8 tests/cull-diff.py <截圖資料夾> [l,m,h,u] [後|前2]
每張：差異像素比例（任一通道差 > 24／255）、平均差、最大差；最大差異的幾張另存放大差異圖 diff_<級>_<nn>.png
「破洞／透光」看最大連續差異塊（8 連通的像素數）＋侵蝕 3×3 後還剩的像素（thick：至少 3 像素寬的差異區）：刪錯面會露出天空或背景，是一整塊；縫隙閃點、反鋸齒邊緣是零散 1～幾個像素"""
import sys, os, json, glob
import numpy as np
from PIL import Image
from scipy import ndimage

D = sys.argv[1]
LVS = (sys.argv[2] if len(sys.argv) > 2 else 'l,m,h,u').split(',')
TAG = sys.argv[3] if len(sys.argv) > 3 else '後'
TH = 24
out = {}
for lv in LVS:
    rows = []
    for fa in sorted(glob.glob(os.path.join(D, '%s_前_*.png' % lv))):
        i = fa[-7:-4]
        fb = os.path.join(D, '%s_%s_%s.png' % (lv, TAG, i))
        if not os.path.exists(fb):
            continue
        a = np.asarray(Image.open(fa).convert('RGB'), np.int16); b = np.asarray(Image.open(fb).convert('RGB'), np.int16)
        d = np.abs(a - b).max(2)
        lab, n = ndimage.label(d > TH, structure=np.ones((3, 3)))
        blob = int(np.bincount(lab.ravel())[1:].max()) if n else 0
        thick = int(ndimage.binary_erosion(d > TH, structure=np.ones((3, 3))).sum())   # 至少 3×3 的差異區（破洞／透光會是一整塊；邊緣線、閃點會被侵蝕掉）
        rows.append((int(i), float((d > TH).mean()), float(d.mean()), int(d.max()), blob, thick))
        if (d > TH).mean() > 0.0005:
            Image.fromarray(np.clip(d * 4, 0, 255).astype(np.uint8)).save(os.path.join(D, 'diff_%s_%s_%s.png' % (lv, TAG, i)))
    if not rows:
        continue
    r = np.array(rows)
    worst = sorted(rows, key=lambda x: -x[1])[:5]
    out[lv] = dict(n=len(rows), frac_mean=float(r[:, 1].mean()), frac_max=float(r[:, 1].max()), absmean_mean=float(r[:, 2].mean()),
                   identical=int((r[:, 3] == 0).sum()), over_0_1pct=int((r[:, 1] > 0.001).sum()), blob_max=int(r[:, 4].max()), blob_max_cam=int(r[int(r[:, 4].argmax()), 0]), thick_px_max=int(r[:, 5].max()), thick_cams=[int(x) for x in r[r[:, 5] > 0, 0]],
                   worst=[(w[0], round(w[1] * 100, 4), round(w[2], 4), w[3], w[4]) for w in worst])
    print(lv, TAG, json.dumps(out[lv], ensure_ascii=False))
json.dump(out, open(os.path.join(D, 'diff_%s.json' % TAG), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
