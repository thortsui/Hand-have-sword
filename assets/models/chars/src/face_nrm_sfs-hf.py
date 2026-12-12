# 法線／凹凸貼圖方法 sfs-hf：參考照（正面）做 shape-from-shading，只取高頻當細節（低頻交給幾何）
#   1) 正面照投到底網格的 UV（BA 相機、z 緩衝可見度）；2) 用底網格法線擬合一階光照 I ≈ c0 + c·N（Huber）；
#   3) 相對明暗殘差 q＝I/S − 1，再除掉 σa 的低通（吃掉反照率的大斑、光照擬合誤差）；
#   4) 線性 SfS：δS＝c·δN，δN 是高度梯度的線性函數 → 稀疏最小平方（加 λ·拉普拉斯平滑）解 H；
#   5) H 減掉 σh 低通＝只留高頻，再乘增益 g。參數在調整組 t01～t08（兩種底網格）上格點搜尋，目標＝法線角度誤差中位數。
#   地理對應：暈渲圖反推起伏（photoclinometry），像月面／火星用單張影像的明暗推小尺度地形，大地形交給雷射測高。
#   用法：python -X utf8 /fm/src/face_nrm_sfs-hf.py [all|tune|test|lee|hero]
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_nrm_common as N

DEFAULT = dict(sig_a=4.0, lam=0.3, sig_h=4.0, gain=1.0)
GRID = dict(sig_a=[2.0, 5.0], lam=[0.03, 0.3, 3.0], sig_h=[3.0, 6.0, 0.0], gain=[0.5, 1.0])


def predict(C, p):
    H, q = N.sfs_view(C, "front", p["sig_a"], p["lam"])
    Hh = N.highpass(H, C["mask_fit"], p["sig_h"], C["tx"]) * p["gain"]
    return Hh, dict(q=q, H_raw=H, H=Hh)


if __name__ == "__main__":
    N.run_method("sfs-hf", predict, DEFAULT, GRID)
