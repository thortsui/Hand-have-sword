# 主角臉「更多建模方法」第 2 輪第 6 批：terminator-line「明暗分界線（n·l＝0）」
#   想法（光學）：只要在照片上找到「亮暗交界」那條線，線上的法線就跟光源垂直（n·l＝0），跟反照率（膚色深淺）無關；
#   比逐像素的 shape-from-shading 穩。地理對應：月面／行星影像的「晨昏線」（terminator），沿晨昏線的地形起伏
#   會讓晨昏線彎曲，用來量月面高度（Galileo 量月山就是這個原理）。
#   ★ 調查文件規定第一步：先在標準答案算圖（Blender Workbench「STUDIO」棚燈＋Workbench 陰影）上確認「分界線」
#     這件事成不成立；不成立就在 NOTES 寫明原因後停止，不硬做。
#
#   本檔只有「check」：用真值頭＋真相機（FM_CAM=true，量物理本身，不量相機誤差）檢查算圖亮度能不能寫成
#     I＝平滑光照(n)＋k·[n·l_s＜0]（一盞燈的硬分界）；掃 l_s 方向（相機座標）找最好的，報告：
#       R²（只用 2 階球諧）→ R²（球諧＋分界階梯）、階梯高 k／亮度中位數、分界帶（|n·l_s|＜0.05）格數、
#       分界線兩側（扣掉平滑光照後）的亮度差、各張照片找到的 l_s 是否一致（同一盞燈應該一致）、
#       以及 hillshade 擬合的球諧光照本身有沒有「夾零」（I＝a＋b·max(0,n·l) 比線性好多少）。
#   用法（DGX ~/projects/face-more，compose 服務 fm；重任務包 ~/projects/facemethods_run.sh）：
#     FM_CAM=true python -X utf8 /fm/src/face_more_terminator-line.py check --heads t01,t02,t03,t04
#   只用 numpy／scipy；不用任何學習模型。沒有改共用 src（face_more_gt、face_more_hillshade 只 import）。
import os, sys, json, math
import numpy as np
from scipy import ndimage as ndi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M          # noqa: E402
import face_more_hillshade as HS  # noqa: E402
F, G = M.F, M.G
OUT = os.path.join(M.FM, "out", "terminator-line")


def fib_dirs(n=600):
    """半球上（朝相機那一半 z_cam<0.3 都要，因為燈可以在側後）的均勻方向：回傳相機座標（右、下、視線）"""
    i = np.arange(n) + 0.5
    z = 1 - 2 * i / n; r = np.sqrt(1 - z * z); ph = math.pi * (3 - math.sqrt(5)) * i
    return np.stack([r * np.cos(ph), r * np.sin(ph), z], 1)


def fit_ls(A, y, w=None):
    if w is None: w = np.ones(len(y))
    c = np.linalg.lstsq(A * w[:, None], y * w, rcond=None)[0]
    r = y - A @ c
    return c, r


def r2(y, r):
    return float(1 - np.var(r) / np.var(y))


def soft_step(x, wid):
    return 1.0 / (1.0 + np.exp(np.clip(x / max(wid, 1e-4), -50, 50)))     # x<0 → 1（在背光側）


def cmd_check(a):
    heads = a.get("heads", "t01,t02,t03,t04").split(",")
    views = a.get("views", "front,q34L,q34R").split(",")
    wid = float(a.get("wid", "0.03"))
    D = fib_dirs(int(a.get("ndir", "800")))
    rows = []
    for h in heads:
        case = M.gt_case(h)
        g = HS.gt_grid(case)
        Dt = HS.truth_grid(case, g)
        roi, use, zp = HS.masks(g, case["mp"])
        Dtt = np.where(np.isfinite(Dt), Dt, np.nan)
        p, q = HS.grad(Dtt, g.h); n = HS.normals(p, q)
        for v in views:
            cam = case["cams"][v]
            L = HS.lum(case["imgs"][v], 2.2)
            I, vis = HS.sample_view(g, Dtt, cam, L, roi & np.isfinite(Dtt))
            vd = HS.view_dir(cam)
            m = use & vis & np.isfinite(I) & np.isfinite(n[..., 1]) & ((n @ vd) > 0.2)
            y = I[m]; nn = n[m]
            A9 = HS.sh9(nn)
            c9, r9 = fit_ls(A9, y)
            R2_9 = r2(y, r9)
            # 一階＋夾零（單燈 Lambert）vs 一階線性
            A4 = HS.sh9(nn)[:, :4]
            c4, r4 = fit_ls(A4, y)
            l1 = c4[1:4] / (np.linalg.norm(c4[1:4]) + 1e-12)
            best_clamp = None
            for d in D:
                dw = d @ cam["R"]                 # 相機座標 → 模型座標（R 的列是相機軸）
                x = nn @ dw
                Ac = np.stack([np.ones_like(x), np.maximum(x, 0)], 1)
                cc, rc = fit_ls(Ac, y)
                if cc[1] <= 0: continue
                e = float(np.mean(rc ** 2))
                if best_clamp is None or e < best_clamp[0]: best_clamp = (e, d, cc)
            R2_lin = r2(y, r4); R2_clamp = 1 - best_clamp[0] / np.var(y)
            fr_back_sh = float(np.mean((nn @ l1) < 0))
            # 球諧＋分界階梯：掃 l_s
            best = None
            for d in D:
                dw = d @ cam["R"]
                s = soft_step(nn @ dw, wid)
                if s.mean() < 0.005 or s.mean() > 0.995: continue
                A = np.concatenate([A9, s[:, None]], 1)
                cc, rr = fit_ls(A, y)
                e = float(np.mean(rr ** 2))
                if best is None or e < best[0]: best = (e, d, cc, rr)
            e, d, cc, rr = best
            dw = d @ cam["R"]
            x = nn @ dw
            band = np.abs(x) < 0.05
            # 分界線兩側（扣掉平滑球諧）亮度差：0.05<x<0.2 對 −0.2<x<−0.05
            res9 = y - A9 @ cc[:9]
            hi = (x > 0.05) & (x < 0.2); lo = (x < -0.05) & (x > -0.2)
            jump = float(res9[hi].mean() - res9[lo].mean()) if hi.any() and lo.any() else float("nan")
            row = dict(head=h, view=v, n=int(m.sum()), R2_sh9=round(R2_9, 4), R2_sh9_step=round(r2(y, rr), 4),
                       step_k_rel=round(float(cc[9] / np.median(y)), 3), band_cells=int(band.sum()),
                       jump_rel=round(jump / float(np.median(y)), 3), ls_cam=[round(float(t), 3) for t in d],
                       ls_model=[round(float(t), 3) for t in dw], frac_dark=round(float(np.mean(x < 0)), 3),
                       R2_sh1_lin=round(R2_lin, 4), R2_sh1_clamp=round(float(R2_clamp), 4),
                       sh1_frac_back=round(fr_back_sh, 3), resid_rms_rel=round(float(np.sqrt(np.mean(rr ** 2)) / np.median(y)), 4))
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
    # 一致性：同一張視角的 l_s（相機座標）在各頭之間的角度散布
    summ = {}
    for v in views:
        L_ = np.array([r["ls_cam"] for r in rows if r["view"] == v])
        mean = L_.mean(0); mean /= np.linalg.norm(mean)
        ang = np.degrees(np.arccos(np.clip(L_ @ mean, -1, 1)))
        summ[v] = dict(ls_cam_mean=mean.round(3).tolist(), spread_deg=ang.round(1).tolist(),
                       R2_sh9=float(np.mean([r["R2_sh9"] for r in rows if r["view"] == v])),
                       R2_sh9_step=float(np.mean([r["R2_sh9_step"] for r in rows if r["view"] == v])),
                       step_k_rel=float(np.mean([r["step_k_rel"] for r in rows if r["view"] == v])),
                       jump_rel=float(np.mean([r["jump_rel"] for r in rows if r["view"] == v])),
                       band_cells=float(np.mean([r["band_cells"] for r in rows if r["view"] == v])),
                       R2_sh1_lin=float(np.mean([r["R2_sh1_lin"] for r in rows if r["view"] == v])),
                       R2_sh1_clamp=float(np.mean([r["R2_sh1_clamp"] for r in rows if r["view"] == v])))
        print(v, json.dumps(summ[v], ensure_ascii=False), flush=True)
    M.jsave(dict(rows=rows, summary=summ, cam_mode=os.environ.get("FM_CAM", "ba"), wid=wid), os.path.join(OUT, "check_%s.json" % a.get("tag", "a")))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    a = HS.parse(sys.argv[2:])
    dict(check=cmd_check)[cmd](a)
