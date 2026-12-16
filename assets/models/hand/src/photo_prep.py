# -*- coding: utf-8 -*-
"""V0.3.17c：使用者手部照片前處理（本機 Python＋OpenCV；照片與輸出都只放 ref_private/，不上 git、不上傳）
1. 白平衡：照片上方有一張白紙 → 取上方 12% 裡「很亮、很不飽和」的像素當中性灰，算 R、G、B 增益讓它變灰（藍色褲子讓整張偏藍，
   這一步把「整體色偏」拿掉）。
2. 皮膚遮罩：白平衡後 R > B＋15、R > G、R > 70，留最大一塊；再往內縮 3 mm（約 33 像素）＝「核心區」，
   邊緣那圈會反射褲子的藍光（實測邊緣 b* 比中間低 4～6）→ 取樣、貼圖都只用核心區，邊緣用核心區的顏色補。
3. 膚色取樣：手掌多邊形（關節點 0,1,2,5,9,13,17）往內縮之後的核心區像素，L* 在 25～85 百分位（去陰影與反光）取中位數；
   手心照片＝手心色、手背照片＝手背色。另外量手指（各指近節～遠節中線兩側 3 mm 內）的顏色。
4. 去光照（給貼圖用）：亮度除以大範圍模糊（σ＝12 mm）＝只留細節（掌紋、皺摺、汗毛、指甲邊），再乘回取樣的中位數
   → 照片的明暗漸層不會烤進貼圖。
5. 紋路高度（給法線貼圖）：亮度的高通（原圖 − σ 0.8 mm 模糊），暗線＝凹。
輸出：ref_private/photo_<名稱>.npz（albedo、高度、遮罩、核心區、像素→mm 比例）、ref_private/skin_photo.json、檢查圖 ref_private/prep_<名稱>.png"""
import os, json
import numpy as np, cv2
from PIL import Image, ImageOps
HERE = os.path.dirname(os.path.abspath(__file__)); REF = os.path.join(HERE, '../ref_private')
LM = json.load(open(os.path.join(REF, 'landmarks.json')))
PM = json.load(open(os.path.join(REF, 'photo_measure.json'), encoding='utf8'))
DS = 2   # 縮一半處理（0.18 mm／像素，夠用）


def srgb2lab(c):
    c = np.clip(np.asarray(c, float), 0, 1); lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = lin @ M.T / np.array([0.95047, 1.0, 1.08883]); f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


res = {}
for nm in ('user_palm', 'user_back'):
    im = np.asarray(ImageOps.exif_transpose(Image.open(os.path.join(REF, nm + '.jpg'))).convert('RGB')).astype(np.float32) / 255
    im = cv2.resize(im, (im.shape[1] // DS, im.shape[0] // DS), interpolation=cv2.INTER_AREA); H, W = im.shape[:2]
    mm_px = PM[nm]['scale_mm_per_px'] * DS
    # 1. 白平衡（白紙）
    top = im[: int(H * 0.12)].reshape(-1, 3); mx, mn = top.max(1), top.min(1)
    paper = top[(mn > 0.6) & (mx - mn < 0.12)]
    g = paper.mean(0); gain = g.mean() / g if len(paper) > 200 else np.ones(3)
    wb = np.clip(im * gain, 0, 1)
    # 2. 皮膚遮罩
    R, G, B = wb[..., 0], wb[..., 1], wb[..., 2]
    m = ((R > B + 15 / 255) & (R > G) & (R > 70 / 255)).astype(np.uint8)
    n, lab_, st, _ = cv2.connectedComponentsWithStats(m); k = 1 + np.argmax(st[1:, cv2.CC_STAT_AREA]); m = (lab_ == k).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    er = int(round(3.0 / mm_px)); core = cv2.erode(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * er + 1, 2 * er + 1)))
    # 3. 取樣：手掌多邊形
    P = np.array(LM[nm]['px'])[:, :2] / DS
    poly = np.zeros_like(m); cv2.fillPoly(poly, [P[[0, 1, 2, 5, 9, 13, 17]].astype(np.int32)], 1)
    poly = cv2.erode(poly, np.ones((15, 15), np.uint8))
    sel = (poly > 0) & (core > 0); px = wb[sel]; L = srgb2lab(px)
    lo, hi = np.percentile(L[:, 0], [25, 85]); kk = (L[:, 0] >= lo) & (L[:, 0] <= hi); med = np.median(px[kk], 0)
    # 手指
    fm = np.zeros_like(m)
    for c in ([5, 6, 7, 8], [9, 10, 11, 12], [13, 14, 15, 16], [17, 18, 19, 20]):
        for a, b in zip(c[:-1], c[1:]): cv2.line(fm, tuple(P[a].astype(int)), tuple(P[b].astype(int)), 1, max(3, int(6 / mm_px)))
    fsel = (fm > 0) & (core > 0); fpx = wb[fsel]; fL = srgb2lab(fpx); flo, fhi = np.percentile(fL[:, 0], [25, 85])
    fmed = np.median(fpx[(fL[:, 0] >= flo) & (fL[:, 0] <= fhi)], 0)
    # 邊緣藍光：遮罩邊 3 mm 內 vs 核心區的 b*
    edge = (m > 0) & (core == 0)
    eb = float(np.median(srgb2lab(wb[edge & (poly > 0) | edge])[:, 2])) if edge.any() else None
    # 4. 去光照（亮度 ÷ σ12 mm 模糊，只在皮膚內算）
    Y = (wb @ np.array([0.2126, 0.7152, 0.0722])).astype(np.float32)
    sig = 12 / mm_px; mf = m.astype(np.float32)
    bl = cv2.GaussianBlur(Y * mf, (0, 0), sig) / np.maximum(cv2.GaussianBlur(mf, (0, 0), sig), 1e-3)
    ratio = np.clip(Y / np.maximum(bl, 1e-3), 0.6, 1.5)
    albedo = np.clip(med[None, None, :] * ratio[..., None] * (wb / np.maximum(Y[..., None], 1e-3)) / (med / max(med @ np.array([0.2126, 0.7152, 0.0722]), 1e-3))[None, None, :], 0, 1)
    # 色度：照片的色度（R:G:B 比例）稍微模糊（σ 0.6 mm）去雜訊，再拉到取樣中位數（保留局部偏紅、偏黃）
    # 4b. V0.3.17d：遮罩邊緣（核心區外）用核心區顏色往外補（σ 2 mm 正規化模糊），手指邊緣不再用中位色補成一圈白灰
    cf = core.astype(np.float32)[..., None]; sg = 2.0 / mm_px
    fill = cv2.GaussianBlur(albedo * cf, (0, 0), sg) / np.maximum(cv2.GaussianBlur(cf, (0, 0), sg), 1e-4)[..., None]
    for _ in range(3):   # 離核心區更遠的地方再擴一次
        w2 = cv2.GaussianBlur(cf, (0, 0), sg * 2)[..., None]; fill = np.where(w2 > 1e-3, fill, cv2.GaussianBlur(fill, (0, 0), sg * 2))
    albedo = np.where(cf > 0, albedo, np.clip(fill, 0, 1))
    # 5. 紋路高度（V0.3.17d：只留「線」）：Hessian 找暗的谷線（掌紋、橫紋、皺摺），兩個尺度（0.5、1.0 mm）取大；
    #    非等向性 (λ1−|λ2|)/λ1 低（顆粒、毛孔、汗毛點）的不要 → 法線貼圖不會有細碎顆粒
    hp = np.zeros_like(Y)
    for smm in (0.5, 1.0):
        sgm = smm / mm_px; Yb = cv2.GaussianBlur(Y, (0, 0), sgm)
        dxx = cv2.Sobel(Yb, cv2.CV_32F, 2, 0, ksize=3); dyy = cv2.Sobel(Yb, cv2.CV_32F, 0, 2, ksize=3); dxy = cv2.Sobel(Yb, cv2.CV_32F, 1, 1, ksize=3)
        tr = dxx + dyy; dt = np.sqrt(np.maximum((dxx - dyy) ** 2 + 4 * dxy ** 2, 0)); l1 = (tr + dt) / 2; l2 = (tr - dt) / 2
        aniso = np.clip((l1 - np.abs(l2)) / np.maximum(l1, 1e-6), 0, 1)
        resp = np.where(l1 > 0, l1 * aniso ** 2, 0) * sgm ** 2
        hp = np.minimum(hp, -resp)
    hp = hp / max(float(np.percentile(-hp[core > 0], 99.5)), 1e-6) * 0.08   # 最深的 0.5% 約 = 舊高通的 −0.08（→ −0.32 mm）
    hp = np.minimum(0, hp + 0.012) * (0.08 / 0.068)   # 弱的（皮膚紋理、顆粒）整個去掉，只留明顯的線
    hp = hp * (cv2.GaussianBlur(cf[..., 0], (0, 0), 1.0 / mm_px) > 0.5)
    np.savez_compressed(os.path.join(REF, f'photo_{nm}.npz'), albedo=albedo.astype(np.float16), height=hp.astype(np.float16), mask=m, core=core, mm_px=mm_px, P=P)
    res[nm] = {'wb_gain': [round(float(x), 3) for x in gain], 'paper_px': int(len(paper)), 'skin_srgb': [round(float(x), 4) for x in med], 'skin_lab': [round(float(x), 2) for x in srgb2lab(med)],
               'finger_srgb': [round(float(x), 4) for x in fmed], 'finger_lab': [round(float(x), 2) for x in srgb2lab(fmed)], 'n_px': int(kk.sum()),
               'edge_b_star': round(eb, 2) if eb is not None else None, 'core_b_star': round(float(np.median(L[kk, 2])), 2),
               'no_wb_skin_lab': [round(float(x), 2) for x in srgb2lab(np.median(im[sel][kk], 0))]}
    # 檢查圖
    chk = (np.clip(albedo, 0, 1) * 255).astype(np.uint8).copy(); chk[(m > 0) & (core == 0)] = (chk[(m > 0) & (core == 0)] * 0.5 + np.array([0, 0, 128]) * 0.5).astype(np.uint8)
    Image.fromarray(chk).resize((W // 2, H // 2)).save(os.path.join(REF, f'prep_{nm}.png'))
json.dump(res, open(os.path.join(REF, 'skin_photo.json'), 'w', encoding='utf8'), ensure_ascii=False, indent=1)
print(json.dumps(res, ensure_ascii=False, indent=1))
