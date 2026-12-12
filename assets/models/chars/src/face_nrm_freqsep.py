# 法線／凹凸貼圖方法 freqsep：頻率分離——照片的高頻亮度直接轉凹凸（美術常用的「cavity」做法：暗＝凹）
#   正面照投到 UV → 亮度 Y → r＝Y / 低通σ(Y) − 1（只留高頻）→ H＝g·r（mm）。不估光照、不解方程。
#   地理對應：遙測影像的「高通濾波＋紋理當地形粗糙度」——只看相對明暗起伏，不管光從哪來。
#   用法：python -X utf8 /fm/src/face_nrm_freqsep.py [all|tune|test|lee|hero]
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_nrm_common as N

DEFAULT = dict(sig=3.0, gain=1.0, view="front")
GRID = dict(sig=[1.5, 3.0, 6.0], gain=[0.25, 0.5, 1.0, 2.0])


def predict(C, p):
    v = p.get("view", "front")
    Y = N.lum(C["photo_uv"][v]); w = (C["photo_w"][v] > 0.15) & C["mask_fit"]
    lp = N.lowpass(Y, w.astype(float), p["sig"] / C["tx"])
    r = np.where(w, Y / np.maximum(lp, 1e-6) - 1, 0)
    r = np.clip(r, -0.4, 0.4)
    H = p["gain"] * r
    return H, dict(r=r, H=H)


if __name__ == "__main__":
    N.run_method("freqsep", predict, DEFAULT, GRID)
