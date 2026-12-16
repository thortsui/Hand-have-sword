# -*- coding: utf-8 -*-
"""
toon_m_compare_v0316.py — _toon_m 貼圖 2048 → 1024 前後對照圖（V0.3.16 資產修正，2026-12-16）
  不用瀏覽器、不用 Blender：numpy 軟體光柵化（正交投影、z-buffer、UV 取樣最近點，alpha < 0.3 丟掉＝遊戲的 alphaMask），
  靜止姿勢（bind pose）正面全身＋頭部特寫，左＝修改前（備份）、右＝修改後。輸出長邊 512。
用法：python -X utf8 tools/toon_m_compare_v0316.py [id ...]
"""
import os, sys, io, json
import numpy as np
from PIL import Image, ImageDraw, ImageFont
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'assets', 'models', 'src_scene'))
import scene_realism as SR  # noqa: E402
OUT = os.path.join(ROOT, 'docs', 'experiments', 'model_audit', 'img')
BK = os.path.join(ROOT, 'docs', 'experiments', 'model_audit', 'backup', 'chars')
CH = os.path.join(ROOT, 'assets', 'models', 'chars')


def load(path):
    j, b = SR.load_glb(path)
    im = j['images'][0]; bv = j['bufferViews'][im['bufferView']]; o = bv.get('byteOffset', 0)
    tex = np.asarray(Image.open(io.BytesIO(bytes(b[o:o + bv['byteLength']]))).convert('RGBA')).astype(np.float32) / 255
    Ps, UVs, Is, off = [], [], [], 0
    for _, _, P, I, UV in SR.glb_meshes(path)[0]:      # 節點矩陣已套（KHR_mesh_quantization 的反量化 scale 在節點上）
        Ps.append(P); UVs.append(UV); Is.append(I + off); off += len(P)
    return np.concatenate(Ps), np.concatenate(UVs), np.concatenate(Is), tex


def raster(P, UV, I, tex, x0, x1, y0, y1, W, H):
    """正面（人物面向 -Z → 相機在 -Z 看 +Z；左右鏡像回來）；畫面 x∈[x0,x1]、y∈[y0,y1]"""
    img = np.ones((H, W, 3), np.float32) * np.array([0.93, 0.93, 0.9]); zb = np.full((H, W), -np.inf)
    sx = (x1 - P[:, 0]) / (x1 - x0) * W; sy = (y1 - P[:, 1]) / (y1 - y0) * H; z = -P[:, 2]
    th, tw = tex.shape[:2]
    for t in I:
        a, b_, c = t
        xs = np.array([sx[a], sx[b_], sx[c]]); ys = np.array([sy[a], sy[b_], sy[c]])
        bx0, bx1 = max(int(np.floor(xs.min())), 0), min(int(np.ceil(xs.max())), W - 1)
        by0, by1 = max(int(np.floor(ys.min())), 0), min(int(np.ceil(ys.max())), H - 1)
        if bx0 > bx1 or by0 > by1:
            continue
        gx, gy = np.meshgrid(np.arange(bx0, bx1 + 1) + 0.5, np.arange(by0, by1 + 1) + 0.5)
        d = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
        if abs(d) < 1e-12:
            continue
        w0 = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / d
        w1 = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / d
        w2 = 1 - w0 - w1
        m = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
        if not m.any():
            continue
        zz = w0 * z[a] + w1 * z[b_] + w2 * z[c]
        u = w0 * UV[a, 0] + w1 * UV[b_, 0] + w2 * UV[c, 0]; v = w0 * UV[a, 1] + w1 * UV[b_, 1] + w2 * UV[c, 1]
        px = np.clip((u % 1) * tw, 0, tw - 1).astype(int); py = np.clip((v % 1) * th, 0, th - 1).astype(int)
        col = tex[py, px]
        sub = zb[by0:by1 + 1, bx0:bx1 + 1]
        ok = m & (zz > sub) & (col[..., 3] >= 0.3)
        sub[ok] = zz[ok]
        img[by0:by1 + 1, bx0:bx1 + 1][ok] = col[..., :3][ok]
    return Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8))


def views(path):
    P, UV, I, tex = load(path)
    lo, hi = P.min(0), P.max(0); cx = (lo[0] + hi[0]) / 2; h = hi[1] - lo[1]
    full = raster(P, UV, I, tex, cx - h * 0.3, cx + h * 0.3, lo[1] - h * 0.02, hi[1] + h * 0.02, 240, 400)
    mid = P[np.abs(P[:, 0] - cx) < 0.12]; top = mid[:, 1].max(); hh = top - lo[1]   # 頭頂＝身體中線附近最高點（守衛的長槍比頭高）
    hy = top - hh * 0.085; r = hh * 0.08            # 頭：頂端往下約 1/13 身高
    head = raster(P, UV, I, tex, cx - r, cx + r, hy - r, hy + r, 400, 400)
    return full, head, tex.shape[1]


def main():
    ids = sys.argv[1:] or ['01-hero', '03-fiancee', '04-baker', '05-flower-girl', '06-crafter', '13-guard']
    os.makedirs(OUT, exist_ok=True)
    try:
        font = ImageFont.truetype('C:/Windows/Fonts/msjh.ttc', 18)
    except Exception:
        font = ImageFont.load_default()
    for cid in ids:
        (fa, ha, wa), (fb, hb, wb) = views(os.path.join(BK, cid + '_toon_m.glb')), views(os.path.join(CH, cid + '_toon_m.glb'))
        S = Image.new('RGB', (2 * (240 + 400) + 30, 430), (255, 255, 255)); d = ImageDraw.Draw(S)
        S.paste(fa, (0, 30)); S.paste(ha, (240, 30)); S.paste(fb, (670, 30)); S.paste(hb, (910, 30))
        d.text((6, 4), '%s 修改前（%d²）' % (cid, wa), fill=(0, 0, 0), font=font)
        d.text((676, 4), '修改後（%d²）' % wb, fill=(0, 0, 0), font=font)
        S.thumbnail((512, 512), Image.LANCZOS)
        p = os.path.join(OUT, 'toon_m_%s.png' % cid); S.save(p); print(p, S.size)
        # 頭部特寫另存（長邊 512，前後並排）
        H2 = Image.new('RGB', (800, 430), (255, 255, 255)); d = ImageDraw.Draw(H2)
        H2.paste(ha, (0, 30)); H2.paste(hb, (400, 30))
        d.text((6, 4), '%s 頭部 修改前 %d²' % (cid, wa), fill=(0, 0, 0), font=font); d.text((406, 4), '修改後 %d²' % wb, fill=(0, 0, 0), font=font)
        H2.thumbnail((512, 512), Image.LANCZOS); p2 = os.path.join(OUT, 'toon_m_%s_head.png' % cid); H2.save(p2); print(p2, H2.size)


if __name__ == '__main__':
    main()
