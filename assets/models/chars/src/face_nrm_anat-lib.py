# 法線／凹凸貼圖方法 anat-lib：解剖細節庫——法令、眼皮摺、眼下（淚溝）、頦唇溝、人中嵴、唇紋的參數化細節，只靠具名點擺位置
#   不看照片。每種細節＝沿解剖曲線的剖面（深度、寬度、沿線的漸變），參數取「年輕成年人」的典型值（文獻量級）：
#     鼻唇溝 0.6 mm／寬 σ1.8；上眼皮摺 0.35／0.8；眼下 0.25／2.0；頦唇溝 0.7／2.5；人中嵴 +0.25／1.0；唇紋 0.04 mm、間距 1.3 mm。
#   整體增益預設 1（調整組也掃了 0～2，但正式數字照解剖先驗、不調，見 tune.json 的 best）。
#   地理對應：地圖符號庫的「標準地物剖面」（堤防、溝渠用標準斷面套到線上），不是量出來的。
#   用法：python -X utf8 /fm/src/face_nrm_anat-lib.py [all|tune|test|lee|hero]
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_nrm_common as N

DEFAULT = dict(gain=1.0)
GRID = dict(gain=[0.0, 0.5, 1.0, 2.0])
LIB = [  # (曲線, 深度 mm（負＝凹）, 寬 σ mm, 沿線剖面)
    ("nlf_R", -0.6, 1.8, "nlf"), ("nlf_L", -0.6, 1.8, "nlf"),
    ("lid_R", -0.35, 0.8, "mid"), ("lid_L", -0.35, 0.8, "mid"),
    ("und_R", -0.25, 2.0, "mid"), ("und_L", -0.25, 2.0, "mid"),
    ("chin", -0.7, 2.5, "mid"),
    ("phil_R", 0.25, 1.0, "flat"), ("phil_L", 0.25, 1.0, "flat"),
]


def curves(pts):
    p = {k: np.asarray(v, float) for k, v in pts.items()}
    cv = N.feature_curves(pts)
    for sd in ("R", "L"):
        ei, eo = p["eye_in_" + sd], p["eye_out_" + sd]
        mid = 0.5 * (ei + eo)
        cv["und_" + sd] = np.array([ei + [0, 0, -4.0], mid + [0, 0, -7.5], eo + [0, 0, -5.0]])
        sx = np.sign(p["mouth_" + sd][0] - p["sn"][0])
        lp = p.get("lip_peak_" + sd, p["ls"] + np.array([sx * 4.5, -0.5, 0.5]))     # 主角具名點沒有唇峰 → 上唇中點往外 4.5 mm
        cv["phil_" + sd] = np.array([p["sn"] + [sx * 3.5, 0, -1.5], lp])
    return cv


def prof(kind, t):
    if kind == "nlf": return np.sin(np.pi * np.clip(t * 1.15, 0, 1)) ** 0.7
    if kind == "mid": return np.sin(np.pi * t) ** 0.8
    return np.ones_like(t)


def predict(C, p):
    B = C["B"]; m = C["mask_fit"]; P = B["P"]
    cv = curves(C["pts"]); H = np.zeros(m.shape)
    for name, dep, wid, kind in LIB:
        d, t = N.poly_dist(P, cv[name])
        H += dep * prof(kind, t) * np.exp(-d ** 2 / (2 * wid ** 2))
    # 唇紋：唇部（橢圓）內的直條細紋
    pp = {k: np.asarray(v, float) for k, v in C["pts"].items()}
    c = 0.5 * (pp["ls"] + pp["li"]); hw = abs(pp["mouth_L"][0] - pp["mouth_R"][0]) / 2; hh = (pp["ls"][2] - pp["li"][2]) / 2 + 1.0
    e = ((P[..., 0] - c[0]) / hw) ** 2 + ((P[..., 2] - c[2]) / hh) ** 2
    soft = np.clip((1 - e) * 3, 0, 1) * np.clip(np.abs(P[..., 2] - pp["sto"][2]) / 1.0, 0, 1)
    H += -0.04 * (0.5 + 0.5 * np.cos(2 * np.pi * P[..., 0] / 1.3)) ** 6 * soft
    H = p["gain"] * H * m
    return H, dict(H=H)


if __name__ == "__main__":
    N.run_method("anat-lib", predict, DEFAULT, GRID, keep_default=True)
