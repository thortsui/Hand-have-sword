# -*- coding: utf-8 -*-
"""
face_gls_albedo_check.py — 量「臉部貼圖跟著頂點滑走」造成的污塊（不打光，只看貼圖顏色投到畫面上）
=====================================================================================================
2026-12-13，Claude。配合 src/face_gls_apply.py（GLS 臉形換進主角）。純 numpy＋PIL。

為什麼要這支：face_gls_apply 的 lap 模式讓頂點沿 GLS 表面「滑動」（點到平面 ICP），但 UV 沒動 → 貼圖跟著頂點走；
  鼻孔、鼻翼溝的深色貼圖區可能被拉到鼻翼外面，算圖看到深色污塊。打光算圖分不出「形狀陰影」跟「貼圖變深」，
  所以這裡把身體網格用正交投影光柵化，每個像素取「最前面那個三角形」的 UV → 讀膚色貼圖（無光照的 albedo）。

用法（在 assets/models/chars）：
  python -X utf8 src/face_gls_albedo_check.py <out.json> <名稱>=<glb> [<名稱>=<glb> ...]
    例：python -X utf8 src/face_gls_albedo_check.py face_gls/albedo_check.json orig=01-hero.glb gls100=01-hero_gls.glb gls50=01-hero_gls50.glb
  → json（每個 glb 每個視角的指標）＋ <out 同名>_<名稱>_<視角>.png（albedo 圖，鼻子區）

指標（每個視角，鼻翼區＝|x| 8～26 mm、z 1532～1566 mm 的畫面格，只算有打到皮膚的像素）：
  dark_ratio：L*（CIELAB）< 原主角同視角鼻翼區 L* 的 5 百分位 的像素比例（原主角≈5%；污塊會讓它變大）
  L_p10／L_med：L* 的 10 百分位、中位數
  dE_med／dE_p90：跟「原主角同一畫面格」的 ΔE76（形狀改了位置會不同，只當參考）
  lit_dark_ratio／lit_L_p10：同上但「貼圖×簡單打光」（GLB 的 NORMAL，主光方位 −35° 仰角 30°＋0.25 環境光）→ 分得出污塊是貼圖還是形狀陰影
視角：front（從 +y 看）、q34（繞 z 轉 35°）、below（從下前方 45° 往上看鼻底）。
"""
import os, sys, json, io
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_gls_apply as F

RES = 0.2          # mm／像素
BOX = dict(x=(-34, 34), z=(1520, 1580))
ALA = dict(ax=(8, 26), z=(1532, 1566))
VIEWS = (("front", 0.0, 0.0), ("q34", 35.0, 0.0), ("below", 0.0, 45.0))


def body_tex(G):
    """身體節點每個 primitive：(UV, 三角形(primitive 內索引), 貼圖 RGB 陣列 0～1, 該 primitive 在串接頂點裡的起點)"""
    js = G.js
    nd = next(n for n in js["nodes"] if "mesh" in n and n.get("name", "").lower().endswith("body"))
    out = []; n0 = 0
    for pr in js["meshes"][nd["mesh"]]["primitives"]:
        P = G.get(pr["attributes"]["POSITION"]); UV = G.get(pr["attributes"]["TEXCOORD_0"]).astype(float)
        Nn = G.get(pr["attributes"]["NORMAL"]).astype(float); Nn = np.stack([Nn[:, 0], -Nn[:, 2], Nn[:, 1]], 1)   # glTF → 模型座標
        T = G.get(pr["indices"]).reshape(-1, 3).astype(int)
        mat = js["materials"][pr["material"]]
        ti = mat["pbrMetallicRoughness"]["baseColorTexture"]["index"]
        im = js["images"][js["textures"][ti]["source"]]
        bv = js["bufferViews"][im["bufferView"]]; o = bv.get("byteOffset", 0)
        img = np.asarray(Image.open(io.BytesIO(bytes(G.bin[o:o + bv["byteLength"]]))).convert("RGB")).astype(float) / 255.0
        out.append((UV, T, img, n0, Nn)); n0 += len(P)
    return out


def srgb_to_lab(c):
    """sRGB 0～1 → CIELAB（D65）"""
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    X = c @ M.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(X > 0.008856, np.cbrt(X), 7.787 * X + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def render_albedo(V, prims, az, el):
    """正交投影光柵化（z-buffer），回傳 (RGB 影像, 有打到的 mask, 畫面 x 座標, z 座標)"""
    a, e = np.radians(az), np.radians(el)
    Rz = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    c = np.array([0, 0, 1550.0])
    Q = (V - c) @ Rz.T
    Rx = np.array([[1, 0, 0], [0, np.cos(e), -np.sin(e)], [0, np.sin(e), np.cos(e)]])
    Q = Q @ Rx.T + c                       # 看的方向＝ −y（從 +y 往回看）
    xs = np.arange(BOX["x"][0], BOX["x"][1], RES); zs = np.arange(BOX["z"][1], BOX["z"][0], -RES)
    W, H = len(xs), len(zs)
    zbuf = np.full((H, W), -1e9); img = np.zeros((H, W, 3)); hit = np.zeros((H, W), bool); shade = np.zeros((H, W))
    # 固定在世界座標的主光（跟 face_skin_render 的 key 一樣：方位 −35°、仰角 30°）＋0.25 環境光；用 GLB 裡的 NORMAL（遊戲實際用的法線）
    la, le = np.radians(-35), np.radians(30); Ld = np.array([np.sin(la) * np.cos(le), np.cos(la) * np.cos(le), np.sin(le)])
    for UV, T, tex, n0, Nn in prims:
        th, tw = tex.shape[:2]
        P = Q[T + n0]                              # (m,3,3)
        keep = (P[:, :, 0].max(1) > BOX["x"][0]) & (P[:, :, 0].min(1) < BOX["x"][1]) & (P[:, :, 2].max(1) > BOX["z"][0]) & (P[:, :, 2].min(1) < BOX["z"][1])
        fn = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
        keep &= fn[:, 1] > 0                  # 朝觀看者
        for k in np.flatnonzero(keep):
            p = P[k]; uv = UV[T[k]]
            x0 = int(np.floor((p[:, 0].min() - BOX["x"][0]) / RES)); x1 = int(np.ceil((p[:, 0].max() - BOX["x"][0]) / RES))
            z0 = int(np.floor((BOX["z"][1] - p[:, 2].max()) / RES)); z1 = int(np.ceil((BOX["z"][1] - p[:, 2].min()) / RES))
            x0, z0 = max(x0, 0), max(z0, 0); x1, z1 = min(x1, W - 1), min(z1, H - 1)
            if x1 < x0 or z1 < z0: continue
            gx, gz = np.meshgrid(xs[x0:x1 + 1], zs[z0:z1 + 1])
            d = (p[1, 0] - p[0, 0]) * (p[2, 2] - p[0, 2]) - (p[2, 0] - p[0, 0]) * (p[1, 2] - p[0, 2])
            if abs(d) < 1e-12: continue
            l1 = ((gx - p[0, 0]) * (p[2, 2] - p[0, 2]) - (p[2, 0] - p[0, 0]) * (gz - p[0, 2])) / d
            l2 = ((p[1, 0] - p[0, 0]) * (gz - p[0, 2]) - (gx - p[0, 0]) * (p[1, 2] - p[0, 2])) / d
            l0 = 1 - l1 - l2
            ins = (l0 >= -1e-6) & (l1 >= -1e-6) & (l2 >= -1e-6)
            if not ins.any(): continue
            y = l0 * p[0, 1] + l1 * p[1, 1] + l2 * p[2, 1]
            zb = zbuf[z0:z1 + 1, x0:x1 + 1]
            m = ins & (y > zb)
            if not m.any(): continue
            u = l0 * uv[0, 0] + l1 * uv[1, 0] + l2 * uv[2, 0]; v = l0 * uv[0, 1] + l1 * uv[1, 1] + l2 * uv[2, 1]
            px = np.clip((u % 1.0) * tw, 0, tw - 1).astype(int); py = np.clip((v % 1.0) * th, 0, th - 1).astype(int)
            col = tex[py, px]
            nn = l0[..., None] * Nn[T[k, 0]] + l1[..., None] * Nn[T[k, 1]] + l2[..., None] * Nn[T[k, 2]]
            nn /= np.maximum(np.linalg.norm(nn, axis=-1, keepdims=True), 1e-9)
            sh = 0.25 + 0.75 * np.clip(nn @ Ld, 0, 1)
            zb[m] = y[m]; img[z0:z1 + 1, x0:x1 + 1][m] = col[m]; hit[z0:z1 + 1, x0:x1 + 1][m] = True; shade[z0:z1 + 1, x0:x1 + 1][m] = sh[m]
    return img, hit, xs, zs, shade


def shade_hf(shade, hit, gx, gz):
    """鼻子區（|x| < 22、z 1530～1580 mm）打光明暗的高頻量：明暗 − 高斯模糊（σ 1.5 mm）的標準差 ×100。
       明暗分界線鋸齒、鼻翼兩側波浪（對照圖的「深色污塊」）會讓它變大；平滑的大起伏不太影響。"""
    from scipy.ndimage import gaussian_filter
    m = hit & (np.abs(gx) < 22) & (gz > 1530) & (gz < 1580)
    sm = gaussian_filter(np.where(hit, shade, 0), 1.5 / RES) / np.maximum(gaussian_filter(hit.astype(float), 1.5 / RES), 1e-6)
    return round(float(np.std((shade - sm)[m]) * 100), 3)


def main():
    out = sys.argv[1]; items = [s.split("=", 1) for s in sys.argv[2:]]
    res = {}; ref = {}
    for name, path in items:
        G = F.GLB(path); prims = body_tex(G)
        ms = G.meshes(); V = ms[F.body_key(ms)]["V"]
        res[name] = {}
        for vn, az, el in VIEWS:
            img, hit, xs, zs, shade = render_albedo(V, prims, az, el)
            lit = img * shade[..., None]
            gx, gz = np.meshgrid(xs, zs)
            reg = hit & (np.abs(gx) >= ALA["ax"][0]) & (np.abs(gx) <= ALA["ax"][1]) & (gz >= ALA["z"][0]) & (gz <= ALA["z"][1])
            lab = srgb_to_lab(img); labl = srgb_to_lab(np.clip(lit, 0, 1))
            if vn not in ref:
                ref[vn] = dict(lab=lab, hit=hit, thr=float(np.percentile(lab[..., 0][reg], 5)), thrl=float(np.percentile(labl[..., 0][reg], 5)))
            Ll = labl[..., 0][reg]
            L = lab[..., 0][reg]
            both = reg & ref[vn]["hit"]
            dE = np.linalg.norm(lab - ref[vn]["lab"], axis=-1)[both]
            res[name][vn] = dict(pixels=int(reg.sum()), dark_thr_L=round(ref[vn]["thr"], 2), dark_ratio=round(float((L < ref[vn]["thr"]).mean()), 4),
                                 L_p10=round(float(np.percentile(L, 10)), 2), L_med=round(float(np.median(L)), 2),
                                 dE_med=round(float(np.median(dE)), 2), dE_p90=round(float(np.percentile(dE, 90)), 2),
                                 lit_dark_ratio=round(float((Ll < ref[vn]["thrl"]).mean()), 4), lit_L_p10=round(float(np.percentile(Ll, 10)), 2),
                                 shade_hf=shade_hf(shade, hit, gx, gz))
            for tag, im_ in (("albedo", img), ("lit", lit)):
                Image.fromarray((np.clip(im_, 0, 1) * 255).astype(np.uint8)).resize((img.shape[1] * 2, img.shape[0] * 2)).save(
                    os.path.splitext(out)[0] + "_%s_%s_%s.png" % (name, vn, tag))
        print(name, json.dumps(res[name], ensure_ascii=False))
    json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
