# -*- coding: utf-8 -*-
# 防過擬合／防壞形把關：看 deform_report.json 的幾何檢查，不合格的模型
#   1) 用保守參數重做一次（cap 0.05、單步 0.03、最多 3 輪、det ≥ 0.5）；
#   2) 還是不合格 → 退回原模型（原 GLB／gltf 原樣打包成 <id>.glb，頂點完全不動）。
# 合格條件（全部要過）：翻面三角形 ≤ 0.5%、翻面面積 ≤ 0.1%、邊長最大伸長 ≤ 4 倍、最大縮短 ≥ 0.25 倍、外框任一軸尺寸變化 ≤ 20%、3D Jacobian 行列式最小值 ≥ 0.2。
# 另外可以用 --force-revert id,id / --force-redo id,id 依人工看圖（_work/views/<id>.jpg）的結果強制處理。
# 用法：python guard.py [--force-revert ...] [--force-redo ...]
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sil_deform import process, P, B, BENCH, ROOT, opt
from gltfio import Gltf

OUT = os.path.join(BENCH, "methods", "sil-deform")
SAFE = dict(cap=0.05, step=0.03, iters=3, det_total_min=0.5)


def ok(r):
    why = []
    if r["flip_frac"] > 0.005: why.append("翻面 %.2f%%" % (100 * r["flip_frac"]))
    if r.get("flip_area_frac", 0) > 0.001: why.append("翻面面積 %.2f%%" % (100 * r["flip_area_frac"]))
    if r["edge_ratio_max"] > 4: why.append("邊長伸長 %.1f 倍" % r["edge_ratio_max"])
    if r["edge_ratio_min"] < 0.25: why.append("邊長縮短到 %.2f 倍" % r["edge_ratio_min"])
    if max(abs(x) for x in r["size_change"]) > 0.20: why.append("尺寸變化 %s" % ["%+.0f%%" % (100 * x) for x in r["size_change"]])
    if r["det3_min"] < 0.2: why.append("Jacobian 最小 %.2f" % r["det3_min"])
    return why


def main(a):
    rp = os.path.join(OUT, "_work", "deform_report.json"); reps = json.load(open(rp, encoding="utf8"))
    frev = set((opt(a, "--force-revert", "") or "").split(",")) - {""}; fredo = set((opt(a, "--force-redo", "") or "").split(",")) - {""}
    logf = open(os.path.join(OUT, "_work", "guard_log.txt"), "a", encoding="utf8")
    def log(s): print(s, flush=True); logf.write(s + "\n"); logf.flush()
    refs = {e["id"]: e for e in B.load_refs()}
    import numpy as np
    from sil_deform import Model
    for eid, r in reps.items():
        if "flip_area_frac" not in r and r.get("status") != "reverted":
            m0 = Model(os.path.join(ROOT, refs[eid]["model"])); m1 = Model(os.path.join(OUT, eid + ".glb"))
            tn = lambda V, T: np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
            n0, n1 = tn(m0.V, m0.T), tn(m1.V, m1.T); a0 = np.linalg.norm(n0, axis=1)
            r["flip_area_frac"] = float(a0[(n0 * n1).sum(1) < 0].sum() / a0.sum())
    for eid, r in list(reps.items()):
        if r.get("status") in ("reverted",) and eid not in fredo: continue
        why = ok(r) if eid not in frev else ["人工看圖判定退回"]
        if eid in fredo and r.get("status") != "safe": why = why or ["人工看圖判定重做"]
        if not why: r.setdefault("status", "ok"); continue
        log("%s 不合格：%s" % (eid, "、".join(why)))
        if eid not in frev and r.get("status") != "safe":
            prm = dict(P); prm.update(SAFE); r2 = process(eid, OUT, prm, log); r2["first_try"] = {k: r[k] for k in ("iou_before", "iou_after", "flip_frac", "edge_ratio_max", "edge_ratio_min", "size_change", "det3_min")}
            r2["first_fail"] = why; w2 = ok(r2) if eid not in fredo else []
            if not w2:
                r2["status"] = "safe"; reps[eid] = r2; log("  保守參數重做 → 合格（IoU %.3f → %.3f）" % (r2["iou_before"], r2["iou_after"])); continue
            log("  保守參數重做仍不合格：%s" % "、".join(w2)); r = r2; why = why + w2
        g = Gltf(os.path.join(ROOT, refs[eid]["model"])); g.save_glb(os.path.join(OUT, eid + ".glb"))
        r["status"] = "reverted"; r["revert_reason"] = why; reps[eid] = r; log("  → 退回原模型")
    json.dump(reps, open(rp, "w", encoding="utf8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1:])
