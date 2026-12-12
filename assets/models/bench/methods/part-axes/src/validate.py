# 驗證快速剪影評分 ≈ DGX bench（原模型）
import sys, json, time, os
from pa_core import *
ids = sys.argv[1].split(",") if len(sys.argv) > 1 else [k for k, e in REFS.items() if e["kind"] == "creature" and not k.startswith("ss-char")]
for i in ids:
    e = REFS[i]; t = time.time(); m = Model(os.path.join(ROOT, e["model"]))
    P, J = m.apply([], []); r = geo_score(e, sil(m, P, VIEWS[i]))
    b = json.load(open(os.path.join(BENCH, "results/baseline/entries/%s.json" % i), encoding="utf8"))["scores"]
    bg = 100 * (0.3 * b["sub"]["sil"] + 0.2 * b["sub"]["bnd"] + 0.15 * b["sub"]["prop"])
    print("%-12s iou %.3f/%.3f p90 %5.1f/%5.1f prop %.3f/%.3f geo %.1f/%.1f  %.1fs" % (i, r["iou"], b["iou"], r["p90"], b["bd_p90"], r["prop"], b["prop_err"], r["geo"], bg, time.time() - t), flush=True)
