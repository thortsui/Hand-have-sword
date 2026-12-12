# 方法 inner-contours：內部遮擋輪廓（鼻子壓在臉頰上、顴骨線）當 rim 約束（第 1 批，2026-12-12，Claude）
#   ① 模板用 BA 相機算出 3/4 視角的遮擋輪廓：法線·視線＝0、看得到、而且不在外剪影上（往外 4 px 還在臉裡）。
#      只取鼻樑側面／鼻翼（|x|<24、鼻下～鼻根）與顴骨線（28<|x|<70、瞳孔下 8～45 mm）。
#   ② 照片灰階（高斯 1.2 px）沿預測輪廓的 2D 外法線 ±12 px 找梯度最大（乘 8 px 高斯先驗），要比剖面中位數強 2 倍。
#   ③ 位移 → rim 約束：3D 點＝模板 rim 點＋位移（像平面內），法線＝Rᵀ[n2,0]。
#   ④ 套網格：跟 rim-poisson 一樣的差分 Poisson（當 rim-poisson 的額外點：opts outer=1；只用內輪廓：outer=0）。
#   地理對應：地形圖的「暈渲遮擋線／陡坎符號」——山脊擋住後面山谷的那條線就是高程斷層，位置本身就是量測。
# 用法：同 face_more_rim-poisson.py（預設 inner=1、outer=1）；另有 diag 模式量「偵測到的位移 vs 真值 rim 位移」：
#   python -X utf8 /fm/src/face_more_inner-contours.py diag --set tune [--opts ...]
import os, sys, importlib.util, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
_sp = importlib.util.spec_from_file_location("rimp", os.path.join(os.path.dirname(os.path.abspath(__file__)), "face_more_rim-poisson.py"))
RP = importlib.util.module_from_spec(_sp); _sp.loader.exec_module(RP)
import face_more_gt as M          # noqa: E402
import face_more_rimkit as RK     # noqa: E402

KEY = "inner-contours"
DEFAULTS = "inner=1,outer=1,icheek=0"


def diag(heads, o):
    """偵測位移 vs 真值：真值頭（gauge 對齊到模型座標）在同一相機下的 rim，沿同一條 2D 法線找最近的 rim → 真位移"""
    Vm, Tm, Ts = RP.skin_tris("gt")
    rows = []
    for h in heads:
        case = M.gt_case(h)
        Va, H = M.head_aligned(h, case["sim"])
        cs = RK.inner_cons(case, Vm, Ts, views=tuple(o["ivw"].split("+")), search=o["isearch"], prior=o["iprior"], rel=o["irel"], use_cheek=bool(o["icheek"]))
        for c in cs:
            cam = case["cams"][c["view"]]
            rimT = RK.mesh_rim(Va, H["skinT"], cam)
            n2 = (c["N0"] @ RK.R_(cam).T)[:, :2]; n2 /= np.linalg.norm(n2, axis=1, keepdims=True)
            idx, dn = RK.match_rim(c["uv0"], n2, rimT, tol_t=2.5, max_n=15 * cam["s"], outer=False, cam=cam)
            tru = np.where(idx >= 0, -dn / cam["s"], np.nan)          # match_rim 回傳「輸入點 − rim」，這裡要「真值 − 模板」
            ok = np.isfinite(tru)
            err = np.abs(c["dmm"][ok] - tru[ok])
            for reg in ("nose", "cheek"):
                m = ok & (c["region"] == reg)
                if not m.any(): continue
                e = np.abs(c["dmm"][m] - tru[m])
                rows.append(dict(h=h, view=c["view"], region=reg, n=int(m.sum()), det_med=float(np.median(np.abs(c["dmm"][m]))),
                                 true_med=float(np.median(np.abs(tru[m]))), err_med=float(np.median(e)), err_p90=float(np.quantile(e, .9)),
                                 zero_err_med=float(np.median(np.abs(tru[m]))), corr=float(np.corrcoef(c["dmm"][m], tru[m])[0, 1]) if m.sum() > 3 else None))
                print("  %s %s %-5s n=%3d 偵測|Δ| %.2f 真|Δ| %.2f 誤差 中 %.2f／P90 %.2f（不改＝%.2f）相關 %s" % (
                    h, c["view"], reg, m.sum(), rows[-1]["det_med"], rows[-1]["true_med"], rows[-1]["err_med"], rows[-1]["err_p90"], rows[-1]["zero_err_med"],
                    "%.2f" % rows[-1]["corr"] if rows[-1]["corr"] is not None else "-"), flush=True)
    od = RP.out_dir(KEY); os.makedirs(od, exist_ok=True)
    M.jsave(dict(opts=o, rows=rows, cam=os.environ.get("FM_CAM", "ba")), os.path.join(od, "diag_%s.json" % os.environ.get("FM_CAM", "ba")))
    for reg in ("nose", "cheek"):
        r = [x for x in rows if x["region"] == reg]
        if r:
            print("總 %-5s 誤差中位 %.2f（不改 %.2f）P90 %.2f 相關 %.2f" % (reg, np.mean([x["err_med"] for x in r]), np.mean([x["zero_err_med"] for x in r]),
                                                              np.mean([x["err_p90"] for x in r]), np.nanmean([x["corr"] or np.nan for x in r])))


if __name__ == "__main__":
    if sys.argv[1] == "diag":
        a = sys.argv[1:]; A = {a[i][2:]: a[i + 1] for i in range(1, len(a) - 1, 2)}
        o = RP.parse(DEFAULTS)
        for kv in (A.get("opts") or "").split(","):
            if kv:
                k, v = kv.split("="); o[k] = type(RP.DEF[k])(v) if not isinstance(RP.DEF[k], str) else v
        st = A.get("set", "tune")
        diag(A["heads"].split(",") if "heads" in A else (M.HEADS_TUNE if st == "tune" else M.HEADS_TEST), o)
    else:
        RP.main(KEY, DEFAULTS)
