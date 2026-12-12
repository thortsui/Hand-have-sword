# -*- coding: utf-8 -*-
# 從 results/<tag>/entries 產生 NOTES.md 用的分數表（DGX 分數，dgx.sh 拉回來的）。
# 用法：python score_table.py
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from tone_opt import B
TAGS = [("td-tone", "第1輪調色"), ("td-tone2", "第2輪調色(f校正)"), ("td-dens", "只加密度"), ("td-tone2d", "第2輪＋密度"), ("tone-density", "最終")]
def g(tag, i):
    p = os.path.join(B.RESDIR, tag, "entries", i + ".json"); return json.load(open(p, encoding="utf8"))["scores"] if os.path.exists(p) else None
ids = [e["id"] for e in B.load_refs() if e["kind"] == "scene"]
print("| id | 基準 | " + " | ".join(n for _, n in TAGS) + " | 最終−基準 |"); print("|---|---|" + "---|" * (len(TAGS) + 1))
for i in ids:
    b = g("baseline", i); row = [("%.1f" % g(t, i)["total"]) if g(t, i) else "—" for t, _ in TAGS]; f = g("tone-density", i)
    print("| %s | %.1f | %s | %s |" % (i, b["total"], " | ".join(row), ("%+.1f" % (f["total"] - b["total"])) if f else "—"))
print()
print("| id | 色塊ΔE | 直方圖 | 細節比 | 結構 | 遠中近景 mIoU | 深度 ρ | 亮度差 ΔL | 冷暖差 Δb |"); print("|---|---|---|---|---|---|---|---|---|")
for i in ids:
    b, f = g("baseline", i), g("tone-density", i)
    if not f: continue
    fm = lambda k, d: ("%." + str(d) + "f→%." + str(d) + "f") % (b[k], f[k])
    print("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (i, fm("de_grid", 1), fm("hist_inter", 2), fm("edge_ratio", 2), fm("struct", 3), fm("layer_miou", 3), fm("depth_rho", 2), fm("dL", 1), fm("db", 1)))
