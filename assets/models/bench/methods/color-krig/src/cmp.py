# -*- coding: utf-8 -*-
# 逐模型比較兩個 tag（含子項）。python cmp.py <基準 tag> <新 tag> [--md 輸出.md]
import os, sys, json
BENCH = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
a, b = sys.argv[1], sys.argv[2]
refs = json.load(open(os.path.join(BENCH, "bench_refs.json"), encoding="utf8"))["entries"]
ids = [e["id"] for e in refs if e["kind"] == "creature" and not e["id"].startswith("ss-char")]
def L(t, i):
    p = os.path.join(BENCH, "results", t, "entries", i + ".json")
    return json.load(open(p, encoding="utf8"))["scores"] if os.path.exists(p) else None
rows = ["| id | 總分 基準→新（差） | 剪影 IoU | 主色 ΔE | 色塊 ΔE | 直方圖交集 | 細節比 | 顏色分項 | 細節分項 |", "|---|---|---|---|---|---|---|---|---|"]
d = []
for i in ids:
    x, y = L(a, i), L(b, i)
    if not x: continue
    if not y:
        rows.append("| %s | %.1f（未改） | %.3f | %.1f | %.1f | %.2f | %.2f | %.3f | %.3f |" % (i, x["total"], x["iou"], x["de_main"], x["de_grid"], x["hist_inter"], x["edge_ratio"], x["sub"]["col"], x["sub"]["det"])); continue
    d.append((y["total"] - x["total"], i))
    f = lambda k, fmt: (fmt + "→" + fmt) % (x[k], y[k])
    rows.append("| %s | %.1f→%.1f（%+.1f） | %s | %s | %s | %s | %s | %.3f→%.3f | %.3f→%.3f |" % (
        i, x["total"], y["total"], y["total"] - x["total"], f("iou", "%.3f"), f("de_main", "%.1f"), f("de_grid", "%.1f"), f("hist_inter", "%.2f"), f("edge_ratio", "%.2f"),
        x["sub"]["col"], y["sub"]["col"], x["sub"]["det"], y["sub"]["det"]))
txt = "\n".join(rows)
if d:
    ds = sorted(d); m = sum(v for v, _ in d) / len(d)
    txt += "\n\n改過的 %d 個模型平均 %+.2f 分；進步最多：%s；退步最多：%s\n" % (len(d), m, "、".join("%s %+.1f" % (i, v) for v, i in ds[::-1][:3]), "、".join("%s %+.1f" % (i, v) for v, i in ds[:3]))
print(txt)
if "--md" in sys.argv: open(sys.argv[sys.argv.index("--md") + 1], "w", encoding="utf8").write(txt + "\n")
