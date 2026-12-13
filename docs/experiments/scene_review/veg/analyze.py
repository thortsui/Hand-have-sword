# 量測：每張截圖依遮罩分類（重點／地面／植物／其他背景／天空），算 L*、彩度 C*、HSV 飽和度、局部對比（RMS），
# 並做「淡化試算」：背景類像素 降飽和＋往空氣色靠＋降局部對比，重點不動 → 出「現在｜建議」對照圖。
# 用法：python analyze.py 名稱1 名稱2 ...（讀 veg/名稱.png 與 名稱_mask.png）
import sys, json, os
import numpy as np
from PIL import Image, ImageFilter, ImageDraw, ImageFont
D = os.path.dirname(os.path.abspath(__file__))
CLS = {'sky': (0, 0, 0), 'focal': (255, 255, 255), 'ground': (255, 0, 0), 'veg': (0, 255, 0), 'bg': (0, 0, 255)}

def srgb2lin(c): return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
def lin2srgb(c): c = np.clip(c, 0, 1); return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)
def lab(rgb):
    l = srgb2lin(rgb); M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]]); xyz = l @ M.T
    xyz = xyz / np.array([0.95047, 1.0, 1.08883]); f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    L = 116 * f[..., 1] - 16; a = 500 * (f[..., 0] - f[..., 1]); b = 200 * (f[..., 1] - f[..., 2]); return L, a, b

def classify(m):
    out = np.full(m.shape[:2], 'none', dtype=object)
    for k, c in CLS.items():
        d = np.abs(m.astype(int) - np.array(c)).sum(-1); out[d < 90] = k
    return out

# 淡化參數（跟報告的建議數字一致；地面／背景分開）
P0 = {'ground': dict(sat=0.62, toward=0.22, contrast=0.70), 'veg': dict(sat=0.70, toward=0.15, contrast=0.75), 'bg': dict(sat=0.75, toward=0.15, contrast=0.80)}

P = json.loads(os.environ['PJSON']) if os.environ.get('PJSON') else P0
def soften(img, cls, air):
    f = img.astype(float) / 255; out = f.copy()
    blur = np.asarray(Image.fromarray(img).filter(ImageFilter.GaussianBlur(3))).astype(float) / 255
    gray = (f * np.array([0.2126, 0.7152, 0.0722])).sum(-1, keepdims=True)
    for k, p in P.items():
        sel = cls == k
        if not sel.any(): continue
        x = f[sel]; g = gray[sel]; bl = blur[sel]
        x = g + (x - g) * p['sat']                                  # 降飽和
        x = bl + (x - bl) * p['contrast']                           # 降局部對比（紋理對比）
        x = x * (1 - p['toward']) + np.array(air) * p['toward']    # 往空氣色（霧色）靠 → 明度往中間收
        out[sel] = x
    return (np.clip(out, 0, 1) * 255).astype(np.uint8)

def stats(img, cls):
    f = img.astype(float) / 255; L, a, b = lab(f); C = np.hypot(a, b)
    mx = f.max(-1); mn = f.min(-1); S = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0)
    blur = np.asarray(Image.fromarray(img).filter(ImageFilter.GaussianBlur(3)).convert('L')).astype(float) / 255
    Y = np.asarray(Image.fromarray(img).convert('L')).astype(float) / 255; loc = np.abs(Y - blur)
    hue = (np.degrees(np.arctan2(b, a)) + 360) % 360
    r = {}
    for k in CLS:
        sel = cls == k; n = int(sel.sum())
        if n < 200: continue
        hh = np.histogram(hue[sel & (C > 8)], bins=12, range=(0, 360))[0]; hh = (hh / max(1, hh.sum()) * 100).round(0).astype(int).tolist()
        r[k] = dict(pct=round(100 * n / sel.size, 1), L=round(float(L[sel].mean()), 1), Lsd=round(float(L[sel].std()), 1), C=round(float(C[sel].mean()), 1),
                    S=round(float(S[sel].mean()), 3), local=round(float(loc[sel].mean() * 100), 2), hue30=hh)
    if 'focal' in r:
        bgsel = np.isin(cls, ['ground', 'veg', 'bg'])
        r['focal_vs_bg'] = dict(dL=round(r['focal']['L'] - float(L[bgsel].mean()), 1), dC=round(r['focal']['C'] - float(C[bgsel].mean()), 1),
                               Cratio=round(r['focal']['C'] / max(0.1, float(C[bgsel].mean())), 2), localRatio=round(r['focal']['local'] / max(0.01, float(loc[bgsel].mean() * 100)), 2))
    return r

def label(im, txt):
    d = ImageDraw.Draw(im)
    try: ft = ImageFont.truetype('C:/Windows/Fonts/msjh.ttc', 22)
    except Exception: ft = None
    d.rectangle([0, 0, 150, 30], fill=(0, 0, 0)); d.text((6, 3), txt, fill=(255, 255, 255), font=ft); return im

res = {}
for n in sys.argv[1:]:
    img = np.asarray(Image.open(os.path.join(D, n + '.png')).convert('RGB')); m = np.asarray(Image.open(os.path.join(D, n + '_mask.png')).convert('RGB'))
    cls = classify(m)
    air = json.loads(os.environ.get('AIR', 'null')) or [0.5, 0.5, 0.5]
    # 空氣色：天空像素平均（沒有天空就用背景平均往亮處提）
    sky = cls == 'sky'
    if sky.sum() > 500 and not os.environ.get('AIR'): air = (img[sky].astype(float).mean(0) / 255).tolist()
    s0 = stats(img, cls); new = soften(img, cls, air); s1 = stats(new, cls)
    res[n] = dict(now=s0, proposed=s1, air=[round(x, 3) for x in air])
    W = img.shape[1]; comp = Image.new('RGB', (W * 2 + 8, img.shape[0]), (255, 255, 255))
    comp.paste(label(Image.fromarray(img), '現在'), (0, 0)); comp.paste(label(Image.fromarray(new), '建議（淡化）'), (W + 8, 0))
    comp.save(os.path.join(D, n + '_compare.jpg'), quality=88)
json.dump(res, open(os.path.join(D, 'stats_' + '_'.join(sys.argv[1:2]) + '.json'), 'w'), ensure_ascii=False, indent=1)
for n, r in res.items():
    print('==', n, 'air', r['air'])
    for k in ('focal', 'ground', 'veg', 'bg', 'sky', 'focal_vs_bg'):
        if k in r['now']: print(' ', k, 'NOW', {kk: vv for kk, vv in r['now'][k].items() if kk != 'hue30'}, '| PROP', {kk: vv for kk, vv in r['proposed'].get(k, {}).items() if kk not in ('hue30', 'pct')})
