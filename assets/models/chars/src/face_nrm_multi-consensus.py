# 法線／凹凸貼圖方法 multi-consensus：多張照片一致性——四個角度各自做 SfS，只保留多張都同意的凹凸（對抗 AI 照片每張重畫）
#   1) front、q34L、q34R、side 各自：投影 → 光照擬合 → 線性 SfS → 高通（σh）；權重＝可見度×(N·朝相機)²（平滑）；
#   2) 每格：加權平均 μ、加權標準差 s、看得到的張數 n；一致度 a＝clip(1 − s/(|μ|+τ))；
#   3) n≥2 的格用 μ·a；只有一張看得到的格打折（solo 倍）；乘增益 g。
#   地理對應：多測回觀測取一致（測量的「多測回、互差超限就捨棄」），也像多期 InSAR 只留相干性高的像元。
#   用法：python -X utf8 /fm/src/face_nrm_multi-consensus.py [all|tune|test|lee|hero]
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_nrm_common as N

DEFAULT = dict(sig_a=5.0, lam=0.3, sig_h=4.0, gain=1.0, tau=0.05, solo=0.3)
GRID = dict(lam=[0.3, 3.0], sig_h=[4.0, 0.0], gain=[0.5, 1.0, 1.5], tau=[0.03, 0.15])


def predict(C, p):
    m = C["mask_fit"]
    Hs, Ws = [], []
    for v in N.VIEWS:
        H, q = N.sfs_view(C, v, p["sig_a"], p["lam"])
        Hs.append(N.highpass(H, m, p["sig_h"], C["tx"]) if p["sig_h"] > 0 else H)
        w = C["photo_w"][v] * (C["photo_w"][v] > 0.15) * m
        Ws.append(N.lowpass(w, m.astype(float), 1.5 / C["tx"]) * (w > 0))
    Hs = np.stack(Hs); W = np.stack(Ws)
    sw = np.maximum(W.sum(0), 1e-9)
    mu = (W * Hs).sum(0) / sw
    sd = np.sqrt((W * (Hs - mu) ** 2).sum(0) / sw)
    n = (W > 0.2).sum(0)
    a = np.clip(1 - sd / (np.abs(mu) + p["tau"]), 0, 1)
    keep = np.where(n >= 2, a, p["solo"])
    H = p["gain"] * mu * keep * m
    return H, dict(mu=mu, sd=sd, agree=keep, n=n, H=H)


if __name__ == "__main__":
    N.run_method("multi-consensus", predict, DEFAULT, GRID)
