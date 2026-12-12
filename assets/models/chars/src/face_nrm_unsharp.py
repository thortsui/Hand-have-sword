# 法線／凹凸貼圖方法 unsharp：底網格自己的高頻起伏加強（網格「銳化」當凹凸），不看照片
#   H＝g·(P − 低通σ(P))·N：把底網格上本來就有的小起伏放大 g 倍（g<0 等於再平滑）。
#   想法：GLS 融合是好幾個方法的加權平均，會把五官的小起伏抹平一點；加回一點高頻也許比較接近真臉。
#   地理對應：地形誇張（vertical exaggeration）＋高通濾波的「地形強化暈渲」。
#   用法：python -X utf8 /fm/src/face_nrm_unsharp.py [all|tune|test|lee|hero]
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_nrm_common as N

DEFAULT = dict(sig=4.0, gain=0.5)
GRID = dict(sig=[2.0, 4.0, 8.0], gain=[-0.5, 0.25, 0.5, 1.0])


def predict(C, p):
    B = C["B"]; m = C["mask_fit"] | False
    mm = B["m"]
    P = B["P"]
    LP = np.stack([N.lowpass(P[..., k], mm.astype(float), p["sig"] / C["tx"]) for k in range(3)], -1)
    d = ((P - LP) * B["N"]).sum(-1)
    H = p["gain"] * d * m
    return H, dict(d=d, H=H)


if __name__ == "__main__":
    N.run_method("unsharp", predict, DEFAULT, GRID)
