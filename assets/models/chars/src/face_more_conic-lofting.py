# 方法 conic-lofting：Liming 圓錐曲線放樣（二戰飛機機身外形放樣法）
#   每一段截面＝一條圓錐曲線（有理二次 Bézier），由兩個端點、兩條端點切線、一個肩點（ρ 值）決定。
#   ① 每層：8 條剪影支撐線（4 張照片 × 左右；face_more_sections.measure）→ 每條給「接觸點＋切線方向」。
#      模板接觸點 Pt＝模板截面在 n 方向最外的點；目標接觸點 Pm＝Pt＋δh·n（切線方向＝剪影的視線方向，已知）。
#   ② 相鄰兩個接觸點之間：P0、P2＝接觸點，P1＝兩條切線的交點，ρ＝模板這一段的肩點值（模板曲線跟 M→P1 線的交點）。
#      模板曲線 C_t(u)、目標曲線 C_m(u) 用同一個 ρ。
#   ③ 模板截面每一點（射線角 φ）找到對應參數 u → 位移 D＝C_m(u) − C_t(u)（只加圓錐曲線的「低頻」差，
#      眼窩、鼻翼溝等模板細節原樣保留）。切線夾角太小（< 4°）或太大（> 170°）的段退化成線性內插。
#   ④ 層與層之間：位移場沿 z 平滑後套到模板頂點（loft 同 face_slice 的分層、射線角）。
# 用法（DGX face-more 容器）：
#   python -X utf8 /fm/src/face_more_conic-lofting.py gt [--set tune|test|all] [--sigz 3] [--rho -1] [--tag _x]
#   python -X utf8 /fm/src/face_more_conic-lofting.py hero
import os, sys, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M
import face_more_sections as S

KEY = "conic-lofting"


def line_x(n1, h1, n2, h2):
    A = np.array([n1, n2]); d = np.linalg.det(A)
    if abs(d) < 1e-6: return None
    return np.linalg.solve(A, np.array([h1, h2]))


def conic(P0, P1, P2, w, u):
    u = np.asarray(u)[:, None]
    a, b, c = (1 - u) ** 2, 2 * u * (1 - u) * w, u ** 2
    return (a * P0 + b * P1 + c * P2) / (a + b + c)


def shoulder_rho(l, P0, P1, P2):
    """模板截面跟「弦中點 M → 切線交點 P1」這條線的最外交點 → ρ"""
    Mm = (P0 + P2) / 2; d = P1 - Mm; L2 = d @ d
    if L2 < 1e-6: return 0.5
    Q = l["P"] - Mm
    t = Q @ d / L2
    perp = np.abs(Q[:, 0] * d[1] - Q[:, 1] * d[0]) / math.sqrt(L2)
    sel = (perp < 1.0) & (t > 0.02) & (t < 1.3)
    if not sel.any(): return 0.5
    return float(np.clip(t[sel].max(), 0.1, 0.9))


def field(l, c, B, phis, P):
    B = sorted(B, key=lambda m: m["th"])
    th = np.array([m["th"] for m in B]); dh = np.array([m["dh"] for m in B])
    Pt = np.array([m["p"] for m in B]); ht = np.array([m["ht"] for m in B])
    N = np.stack([np.cos(th), np.sin(th)], 1)
    # 接觸點依射線角排序；θ 順序跟 φ 順序不一致的（凹處接觸）丟掉
    ph = np.arctan2(Pt[:, 1] - c[1], Pt[:, 0] - c[0])
    keep = list(range(len(B)))
    changed = True
    while changed and len(keep) > 3:
        changed = False
        pk = np.unwrap(ph[keep])
        dif = np.diff(np.r_[pk, pk[0] + 2 * np.pi])
        bad = np.flatnonzero(dif < -1e-3)
        if len(bad):
            keep.pop(int(bad[0]) + 1 if int(bad[0]) + 1 < len(keep) else 0); changed = True
    th, dh, Pt, ht, N, ph = th[keep], dh[keep], Pt[keep], ht[keep], N[keep], ph[keep]
    k = len(th)
    Pm = Pt + dh[:, None] * N
    D = np.zeros((len(phis), 2)); segs = []
    U = np.linspace(0, 1, 121)
    for a in range(k):
        b = (a + 1) % k
        pa, pb = ph[a], ph[b]
        span = (pb - pa) % (2 * np.pi)
        if k == 1: span = 2 * np.pi
        rel = (phis - pa) % (2 * np.pi)
        sel = rel <= span + 1e-9
        if not sel.any(): continue
        dth = (th[b] - th[a]) % (2 * np.pi)
        X1t = line_x(N[a], ht[a], N[b], ht[b]); X1m = line_x(N[a], ht[a] + dh[a], N[b], ht[b] + dh[b])
        chord = np.linalg.norm(Pt[b] - Pt[a])
        lin = (dth < math.radians(4)) or (dth > math.radians(170)) or X1t is None or X1m is None or chord < 1.5
        if not lin:
            # 切線交點要在弦的外側、而且不要離太遠
            mid = (Pt[a] + Pt[b]) / 2; nrm = (N[a] + N[b]); nrm /= max(np.linalg.norm(nrm), 1e-9)
            if (X1t - mid) @ nrm <= 0 or np.linalg.norm(X1t - mid) > 3 * chord: lin = True
        if lin:
            f = rel[sel] / max(span, 1e-9)
            D[sel] = (1 - f)[:, None] * (dh[a] * N[a]) + f[:, None] * (dh[b] * N[b])
            segs.append(dict(a=a, b=b, lin=True)); continue
        rho = P["rho"] if P["rho"] > 0 else shoulder_rho(l, Pt[a], X1t, Pt[b])
        w = rho / (1 - rho)
        Ct = conic(Pt[a], X1t, Pt[b], w, U); Cm = conic(Pm[a], X1m, Pm[b], w, U)
        pc = (np.arctan2(Ct[:, 1] - c[1], Ct[:, 0] - c[0]) - pa) % (2 * np.pi)
        pc[0] = 0.0; pc[-1] = span
        pc = np.maximum.accumulate(pc)
        uu = np.interp(rel[sel], pc, U)
        D[sel] = conic(Pm[a], X1m, Pm[b], w, uu) - conic(Pt[a], X1t, Pt[b], w, uu)
        segs.append(dict(a=a, b=b, lin=False, rho=rho, P1t=X1t, P1m=X1m))
    return D, dict(th=th, dh=dh, Pt=Pt, Pm=Pm, N=N, ht=ht, segs=segs)


DEF = dict(rho=-1.0, sigz=3.0, fsz=2.0, tau=20.0, dz=2.0, ear=1, nmin=0.6, dmax=15.0, gain=1.0, debias=0, back=1, back_s=-0.3, gside=1.0, g34=1.0, gfront=1.0, psx=0.0)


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
