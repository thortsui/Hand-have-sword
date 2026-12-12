# 法線／凹凸貼圖方法 featcurve：用特徵曲線（featcurve 的眼皮、唇線、鼻唇溝、頦唇溝）程序化生成摺痕，位置和深度從照片描
#   1) 具名點 → 先驗摺痕曲線（鼻唇溝左右、上眼皮摺左右、頦唇溝、唇線；跟 featcurve-rubbersheet 同一組解剖曲線）；
#   2) 沿曲線每 1 mm 取樣，往垂直方向 ±R mm 在照片相對明暗 r（正面、σ 3 mm 高通）找最暗處（加一點「離先驗越遠越貴」）→ 描出實際摺痕；
#   3) 摺痕深度＝g·(最暗處的相對暗度)，沿曲線平滑；4) 高度＝−深度·exp(−d²/2w²)（d＝到描出曲線的距離）。
#   地理對應：數位化「斷裂線／谷線」——先用地形圖上的谷線位置，再拿航照的陰影帶修正，最後依谷線生成 V 形谷剖面。
#   用法：python -X utf8 /fm/src/face_nrm_featcurve.py [all|tune|test|lee|hero]
import os, sys
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_nrm_common as N

CURVES = ["nlf_R", "nlf_L", "lid_R", "lid_L", "chin", "lipline"]
DEFAULT = dict(gain=4.0, w=1.5, R=4.0, pen=0.03, sig=3.0)
GRID = dict(gain=[1.0, 3.0, 8.0], w=[1.0, 2.0], R=[2.0, 4.0])


def resample(pts, step=1.0):
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1); s = np.concatenate([[0], np.cumsum(seg)])
    t = np.arange(0, s[-1] + 1e-6, step)
    return np.stack([np.interp(t, s, pts[:, k]) for k in range(pts.shape[1])], 1)


def predict(C, p):
    B = C["B"]; m = C["mask_fit"]; P = B["P"]
    Y = N.lum(C["photo_uv"]["front"]); w = (C["photo_w"]["front"] > 0.15) & m
    r = np.where(w, Y / np.maximum(N.lowpass(Y, w.astype(float), p["sig"] / C["tx"]), 1e-6) - 1, 0)
    ii, jj = np.nonzero(w)
    tree = cKDTree(P[ii, jj][:, [0, 2]])
    cv = N.feature_curves(C["pts"])
    H = np.zeros(m.shape); traced = {}
    for name in CURVES:
        s = resample(cv[name][:, [0, 2]], 1.0)
        if len(s) < 3: continue
        tg = np.gradient(s, axis=0); tg /= np.maximum(np.linalg.norm(tg, axis=1, keepdims=True), 1e-9)
        nv = np.stack([-tg[:, 1], tg[:, 0]], 1)
        offs = np.arange(-p["R"], p["R"] + 1e-6, 0.5)
        X = s[:, None, :] + offs[None, :, None] * nv[:, None, :]
        d, k = tree.query(X.reshape(-1, 2))
        val = np.where(d < 1.0, r[ii[k], jj[k]], 0).reshape(len(s), len(offs))
        cost = val + p["pen"] * (offs[None] / max(p["R"], 1e-6)) ** 2
        o = offs[np.argmin(cost, 1)]
        dep = np.maximum(0, -val[np.arange(len(s)), np.argmin(cost, 1)])
        o = ndi.gaussian_filter1d(ndi.median_filter(o, 5, mode="nearest"), 2, mode="nearest")
        dep = ndi.gaussian_filter1d(ndi.median_filter(dep, 5, mode="nearest"), 2, mode="nearest")
        tr = s + o[:, None] * nv
        traced[name] = tr
        dist, tt = N.poly_dist(P[..., [0, 1, 2]], np.stack([tr[:, 0], np.zeros(len(tr)), tr[:, 1]], 1))
        dpt = np.interp(tt, np.linspace(0, 1, len(dep)), dep)
        H += -p["gain"] * dpt * np.exp(-dist ** 2 / (2 * p["w"] ** 2)) * m
    return H, dict(r=r, H=H)


if __name__ == "__main__":
    N.run_method("featcurve", predict, DEFAULT, GRID)
