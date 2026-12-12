# 法線／凹凸貼圖方法 retinex-sfs：先用顏色把「皮膚花色」跟「明暗」分開（Retinex），再做 SfS
#   皮膚的花色（紅斑、嘴唇、痣、眉毛）幾乎都帶顏色變化；光照明暗是無彩的。
#   1) 投到 UV 的照片 → 對數亮度 ℓ、色度 (r,g)＝RGB/總和；2) ℓ 的梯度裡，同一處色度梯度大的（花色邊界）壓掉：
#      ∇ℓ' ＝ ∇ℓ · exp(−(|∇色度|/τ)²)；3) Poisson 重積分回 ℓ' → 只剩明暗的 Y'；4) 跟 sfs-hf 一樣的線性 SfS＋高通。
#   地理對應：多光譜影像的「陰影／地物分離」——地物（植被、土壤）改變光譜比，地形陰影只改變亮度。
#   用法：python -X utf8 /fm/src/face_nrm_retinex-sfs.py [all|tune|test|lee|hero]
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_nrm_common as N

DEFAULT = dict(tau=0.004, sig_a=5.0, lam=0.3, sig_h=4.0, gain=1.0)
GRID = dict(tau=[0.002, 0.006], lam=[0.3, 3.0], sig_h=[4.0, 0.0], gain=[0.5, 1.0])
_Y = {}


def retinex_Y(C, view, tau):
    k = (C["h"], C["base"], view, tau)
    if k in _Y: return _Y[k]
    I = C["photo_uv"][view]; w = (C["photo_w"][view] > 0.15) & C["mask_fit"]
    Y = N.lum(I)
    l = np.log(np.maximum(Y, 1e-4))
    ch = I / np.maximum(I.sum(-1, keepdims=True), 1e-6)
    gl_v, gl_u = np.gradient(N.fill_nearest(np.where(w, l, 0), w))
    cg = 0
    for c in (0, 1):
        gv, gu = np.gradient(N.fill_nearest(np.where(w, ch[..., c], 0), w))
        cg = cg + gu ** 2 + gv ** 2
    att = np.exp(-cg / tau ** 2)
    l2 = N.poisson(gl_u * att, gl_v * att, w, lam=1e-6)
    # 補回原本的整體亮度（低頻），SfS 只看高頻
    Y2 = np.exp(l2 + np.median(l[w]))
    out = np.where(w, Y2, Y)
    _Y[k] = (out, att)
    return out, att


def predict(C, p):
    H, q = N.sfs_view(C, "front", p["sig_a"], p["lam"], Yfun=lambda C_, v: retinex_Y(C_, v, p["tau"])[0], tag="rtx%g" % p["tau"])
    Hh = N.highpass(H, C["mask_fit"], p["sig_h"], C["tx"]) * p["gain"]
    att = retinex_Y(C, "front", p["tau"])[1]
    return Hh, dict(q=q, att=att, H=Hh)


if __name__ == "__main__":
    N.run_method("retinex-sfs", predict, DEFAULT, GRID)
