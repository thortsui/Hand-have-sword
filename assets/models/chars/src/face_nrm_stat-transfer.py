# 法線／凹凸貼圖方法 stat-transfer：統計細節轉移——從 ICT 族群或 Lee 的細節貼圖，依位置轉到目標臉
#   (a) ICT 族群：調整組 t01～t08 的「真值位移 D」在同一張 UV 上平均（自己那顆頭留一法排除）→ 族群共同的系統性殘差，乘 g_ict。
#       底網格 G（GLS）時＝GLS 的系統偏差改正；底網格 M（中性臉）時族群平均≈0。
#   (b) Lee 細節：Lee 真實法線貼圖 → Poisson 積分成高度 → 只留 σ 4 mm 高頻 → 用 3D 最近點（主角先用具名點相似變換對齊）搬到目標，乘 g_lee。
#   Lee 驗收：只能用 (a)（用 m00 的族群平均搬過去）；搬 Lee 自己的細節＝作弊，不做。
#   地理對應：區域化變數的「趨勢面＋區域殘差移植」——用鄰近同類地形的統計紋理補沒量到的小地形（地形合成 texture synthesis 的統計版）。
#   用法：python -X utf8 /fm/src/face_nrm_stat-transfer.py [all|tune|test|lee|hero]
import os, sys, json
import numpy as np
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_nrm_common as N

DEFAULT = dict(g_ict=1.0, g_lee=0.0)
GRID = dict(g_ict=[0.0, 0.5, 1.0], g_lee=[0.0, 0.5, 1.0])
HERO = dict(g_ict=0.0, g_lee=1.0)        # 主角：底網格是 MPFB（不是 GLS），ICT 族群偏差不適用；用 Lee 真人細節
_M = {}


def ict_mean(base, exclude=None):
    k = ("ict", base, exclude)
    if k in _M: return _M[k]
    S = None; W = None
    for h in N.HEADS_TUNE:
        if h == exclude: continue
        if N.SCEN:      # 壓力測試沒有調整組的照片；真值位移跟照片無關 → 讀正式快取
            C = np.load(os.path.join(N.OUT, "cache", "%s_%s.npz" % (h, base)), allow_pickle=True)["C"].item()
        else:
            C = N.get_case(h, base)
        D = C["Dtrue"]; m = C["B"]["m"].astype(float)
        S = D * m if S is None else S + D * m; W = m if W is None else W + m
    out = np.where(W > 0, S / np.maximum(W, 1), 0)
    _M[k] = out
    return out


def lee_detail():
    if "lee" in _M: return _M["lee"]
    f = os.path.join(N.method_dir("stat-transfer"), "lee_detail.npz")
    if os.path.exists(f):
        z = np.load(f); _M["lee"] = (z["P"], z["H"], json.loads(str(z["pts"]))); return _M["lee"]
    C = N.get_case("lee", "L")
    mm = C["B"]["m"]
    H = N.integrate_normals(C["B"], C["Ntrue"], mm, lam=1e-4)
    Hh = N.highpass(H, mm, 4.0, C["tx"])
    sel = C["mask_fit"]
    P = C["B"]["P"][sel]; hv = Hh[sel]
    np.savez_compressed(f, P=P, H=hv, pts=json.dumps(C["pts"]))
    _M["lee"] = (P, hv, C["pts"])
    return _M["lee"]


def umeyama(A, B):
    ma, mb = A.mean(0), B.mean(0); a, b = A - ma, B - mb
    U, S, Vt = np.linalg.svd(b.T @ a / len(A)); D = np.eye(3)
    if np.linalg.det(U @ Vt) < 0: D[2, 2] = -1
    R = U @ D @ Vt; s = np.trace(np.diag(S) @ D) / ((a ** 2).sum() / len(A))
    return s, R, mb - s * R @ ma


def transfer(Psrc, Hsrc, pts_src, C, maxd=3.0):
    names = [k for k in ("eye_in_R", "eye_in_L", "eye_out_R", "eye_out_L", "ala_R", "ala_L", "mouth_R", "mouth_L", "prn", "sn", "ls", "li", "nasion")
             if k in pts_src and k in C["pts"]]
    s, R, t = umeyama(np.array([pts_src[k] for k in names], float), np.array([C["pts"][k] for k in names], float))
    Q = (s * (R @ Psrc.T)).T + t
    tree = cKDTree(Q)
    m = C["mask_fit"]; P = C["B"]["P"][m]
    d, j = tree.query(P)
    out = np.zeros(m.shape); out[m] = np.where(d < maxd, Hsrc[j], 0)
    return out


def predict(C, p):
    H = np.zeros(C["mask"].shape)
    if C["h"] == "lee":
        if p["g_ict"]:
            Cm = np.load(os.path.join(N.OUT, "cache", "t01_M.npz"), allow_pickle=True)["C"].item() if N.SCEN else N.get_case("t01", "M")
            mu = ict_mean("M")
            H += p["g_ict"] * transfer(Cm["B"]["P"][Cm["B"]["m"]], mu[Cm["B"]["m"]], Cm["pts"], C)
        return H, dict(H=H)
    if C["base"] in ("M", "G") and p["g_ict"]:
        H += p["g_ict"] * ict_mean(C["base"], exclude=C["h"] if C["h"] in N.HEADS_TUNE else None) * C["B"]["m"]
    if p["g_lee"]:
        P, hv, pts = lee_detail()
        H += p["g_lee"] * transfer(P, hv, pts, C)
    return H, dict(H=H)


if __name__ == "__main__":
    N.run_method("stat-transfer", predict, DEFAULT, GRID, hero_params=HERO)
