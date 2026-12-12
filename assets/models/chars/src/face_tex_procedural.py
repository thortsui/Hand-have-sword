# face_tex 方法：procedural ＝ 分區統計色票＋程序紋理（毛孔、雀斑雜訊）
#   1. 去光照（SH）＋加權融合＋克利金補洞，得到 albedo 估計。
#   2. 色票：把臉切成 8 mm 的 3D 方格，每格取 Lab 中位數（＝一張色票），貼回貼圖格後模糊 σ 6 格 → 只留低頻膚色分布。
#   3. 統計：每個分區（額、頰、鼻、唇、眼周、其他）量 L* 高頻（σ0.8−σ3）標準差、深色斑點密度與深度。
#   4. 程序紋理：帶通雜訊（毛孔）× 分區標準差 ＋ 隨機雀斑（密度、深度照統計）。
#   位置是隨機的（不是照片上那一顆痣），所以「高頻相關」預期接近 0，看的是質感像不像、低頻準不準。
# 用法：python src/face_tex_procedural.py [--no-hero] [--no-lee]
import numpy as np
import face_tex_bench as B, face_tex_ops as O, face_tex_lib as L

KEY = "procedural"


def recon(cx, obs):
    h = cx.h
    o = O.delight(h, obs)
    tex, den = B.blend(o)
    tex = O.krig_fill(h, tex, den)
    lab = L.lin2lab(np.clip(tex, 1e-6, 1))
    # 色票（8 mm 方格中位數）
    c = h.cov
    vox = np.floor(h.P[c] / 8.0).astype(np.int64)
    _, inv = np.unique(vox, axis=0, return_inverse=True); inv = inv.ravel()
    labc = lab[c]
    order = np.argsort(inv, kind="stable"); cuts = np.flatnonzero(np.diff(inv[order])) + 1
    med = np.zeros((inv.max() + 1, 3))
    for gi, grp in enumerate(np.split(order, cuts)):
        med[inv[grp[0]]] = np.median(labc[grp], 0)
    sw = np.zeros_like(lab); sw[c] = med[inv]
    low = L.masked_blur(sw, c, 6.0)
    cx.figs["swatch"] = np.clip(L.lab2lin(sw), 0, 1); cx.figs["lowfreq"] = np.clip(L.lab2lin(low), 0, 1)
    # 分區統計（用最佳視角＝高頻最可信的那張）
    hf = lab[..., 0] - L.gblur(lab[..., 0], 3.0)
    seen = den > 0.3
    reg = np.where(h.reg >= 0, h.reg, 0)
    amp = np.zeros(lab.shape[:2], np.float32); dens = np.zeros_like(amp); depth = np.zeros_like(amp)
    rng = np.random.default_rng(5)
    stats = {}
    for k in range(6):
        m = (reg == k) & seen & c
        if m.sum() < 200: m = seen & c
        s = 1.4826 * np.median(np.abs(hf[m] - np.median(hf[m])))
        dark = (hf < -3.0 * s) & m
        # 斑點數 ≈ 深色連通塊數
        import cv2
        n, _ = cv2.connectedComponents(dark.astype(np.uint8))
        d_ = (n - 1) / max(m.sum(), 1)
        dep = float(-np.median(hf[dark])) if dark.any() else 0.0
        amp[reg == k] = s; dens[reg == k] = d_; depth[reg == k] = dep
        stats[h.REGN[k]] = dict(pore_std=round(float(s), 2), spots_per_1k=round(d_ * 1000, 2), spot_depth=round(dep, 1))
    cx.figs["_stats"] = stats
    amp = L.gblur(amp, 4.0); dens = L.gblur(dens, 4.0); depth = L.gblur(depth, 4.0)
    nz = O.band_noise(amp.shape, rng)
    spots = O.freckles(amp.shape, rng, dens * 0.6)
    out = low.copy()
    out[..., 0] += nz * amp * 1.0 - spots * depth * 1.2
    out[..., 1] += spots * depth * 0.25
    return np.clip(L.lab2lin(out), 0, 1)


if __name__ == "__main__":
    B.main(KEY, recon)
