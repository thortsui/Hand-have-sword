# 方法 support-function：支撐函數截面（凸幾何）
#   每層水平截面的凸包可以用「支撐函數」h(θ)＝該方向最遠距離 完整描述；剪影邊正好是 h 在「垂直視線方向」上的取樣。
#   ① 每層 8 個方向（4 張照片 × 左右）的 δh＝照片剪影 − 模板剪影（face_more_sections.measure）。
#   ② h(θ)＝h_模板(θ)＋Σ 低階傅立葉修正（0～K 階），8 個取樣＋平滑先驗（高階罰 λ·k⁴）解出來。
#   ③ 包絡曲線 x(θ)＝h n＋h′ t → 位移 D(θ)＝δh n＋δh′ t（線性！）。
#      模板截面每一點用「凸包上對應的法線角 θ(φ)」拿位移：凸的部分＝直接到新包絡；凹的部分（眼窩、鼻翼溝）跟著鄰近凸包點平移，保留模板的凹處。
#   ④ 每層位移場沿 z 平滑，套到模板頂點（同 face_slice 的分層、射線角）。
# 用法（DGX face-more 容器）：
#   python -X utf8 /fm/src/face_more_support-function.py gt [--set tune|test|all] [--K 4] [--lam 0.05] [--sigz 3] [--tag _x]
#   python -X utf8 /fm/src/face_more_support-function.py hero [同上]
import os, sys, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M
import face_more_sections as S

KEY = "support-function"


def basis(th, K):
    th = np.atleast_1d(th)
    cols = [np.ones_like(th)]; dcols = [np.zeros_like(th)]
    for k in range(1, K + 1):
        cols += [np.cos(k * th), np.sin(k * th)]; dcols += [-k * np.sin(k * th), k * np.cos(k * th)]
    return np.stack(cols, 1), np.stack(dcols, 1)


def fourier_fit(th, dh, w, K, lam, lam0=1e-3):
    A, _ = basis(th, K)
    reg = np.diag([lam0] + [lam * k ** 4 for k in range(1, K + 1) for _ in (0, 1)])
    W = np.diag(w)
    return np.linalg.solve(A.T @ W @ A + reg, A.T @ W @ dh)


def theta_of_phi(l, c, phis):
    """模板凸包：射線角 φ（從層中心）→ 凸包上對應的外法線角 θ（頂點用相鄰兩邊的平均、邊用邊的法線），週期內插"""
    Hv = l["H"]; n = len(Hv)
    E = np.roll(Hv, -1, 0) - Hv
    the = np.arctan2(-E[:, 0], E[:, 1])                   # 逆時針多邊形外法線 (dy, −dx)
    mids = Hv + E / 2
    thv = np.arctan2(np.sin(the) + np.sin(np.roll(the, 1)), np.cos(the) + np.cos(np.roll(the, 1)))
    pts = np.vstack([Hv, mids]); ths = np.r_[thv, the]
    ph = np.arctan2(pts[:, 1] - c[1], pts[:, 0] - c[0])
    dd = (ths - ph + np.pi) % (2 * np.pi) - np.pi
    o = np.argsort(ph)
    return phis + np.interp(phis, ph[o], dd[o], period=2 * np.pi)


def field(l, c, B, phis, P):
    th = np.array([m["th"] for m in B]); dh = np.array([m["dh"] for m in B]); w = np.array([m["w"] for m in B])
    coef = fourier_fit(th, dh, w, int(P["K"]), P["lam"])
    T = theta_of_phi(l, c, phis)
    A, dA = basis(T, int(P["K"]))
    h, hp = A @ coef, dA @ coef
    n = np.stack([np.cos(T), np.sin(T)], 1); t = np.stack([-np.sin(T), np.cos(T)], 1)
    D = h[:, None] * n + hp[:, None] * t
    return D, dict(coef=coef, th=th, dh=dh)


DEF = dict(K=4, lam=0.05, sigz=3.0, fsz=2.0, tau=20.0, dz=2.0, ear=1, nmin=0.6, dmax=15.0, gain=1.0, debias=0, back=1, back_s=-0.3, gside=1.0, g34=1.0, gfront=1.0, psx=0.0)


def parse(a):
    A = {a[i][2:]: a[i + 1] for i in range(1, len(a) - 1, 2)}
    P = dict(DEF)
    for k in DEF:
        if k in A: P[k] = float(A[k])
    return A, P


if __name__ == "__main__":
    a = sys.argv[1:]; mode = a[0]; A, P = parse(a)
    if mode == "gt":
        st = A.get("set", "tune")
        heads = A["heads"].split(",") if "heads" in A else (M.HEADS_TUNE if st == "tune" else M.HEADS_TEST if st == "test" else M.HEADS_TUNE + M.HEADS_TEST)
        S.run_gt(heads, P, field, KEY, A.get("tag", "_" + st))
    elif mode == "hero":
        S.run_hero(P, field, KEY)
