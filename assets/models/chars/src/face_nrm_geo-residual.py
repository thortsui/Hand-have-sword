# 法線／凹凸貼圖方法 geo-residual：幾何方法的殘差（融合結果 − 主角網格）烘成位移／法線貼圖，網格本身不動
#   底網格 M（ICT 中性 m00，等於「主角網格不動」）：H＝從 m00 每個貼圖格沿法線打到 cube-fusion GLS 網格的距離（GLS 同拓樸烘到同一張 UV，牛頓迭代找交點），乘增益 g。
#   主角：H＝(hero_vgls − 主角網格)·法線（GLS 主角結果跟主角同拓樸）。底網格 G 本身就是 GLS → 這個方法＝0（不適用）；Lee 不適用。
#   地理對應：DEM 差分（新舊測量相減的「改正面」）做成一張改正格網，套在舊圖上而不重畫舊圖。
#   用法：python -X utf8 /fm/src/face_nrm_geo-residual.py [all|tune|test|hero]
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_nrm_common as N

DEFAULT = dict(gain=1.0, sig_h=0.0)
GRID = dict(gain=[0.5, 0.75, 1.0, 1.25])


def predict(C, p):
    if C["h"] == "lee" or C["base"] == "G":
        return np.zeros(C["mask"].shape), {}
    Vg = C["Vgls"] if C["h"] == "hero" else N.load_pack("head_" + C["h"])["Vgls"].astype(float)
    B = C["B"]
    Pg = N.interp(B["fid"], B["bar"], C["T"], Vg)          # GLS 網格烘到同一張 UV（同拓樸）
    Hm, _, _, ok = N.along_normal(B, Pg, B["m"])           # 沿底網格法線打到 GLS 網格的距離
    Hm = np.where(ok, Hm, 0)
    H = N.highpass(Hm, C["mask_fit"], p["sig_h"], C["tx"]) if p["sig_h"] > 0 else Hm
    return p["gain"] * H, dict(H=p["gain"] * H)


if __name__ == "__main__":
    N.run_method("geo-residual", predict, DEFAULT, GRID, bases=("M",), lee=False)
