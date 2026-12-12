# 產生 NOTES 用的分數表（DGX bench：baseline vs part-axes）與軸值說明
import json, os
from pa_core import BENCH
from specs import SPECS
HERE = os.path.dirname(os.path.abspath(__file__))
def ent(tag, i): return json.load(open(os.path.join(BENCH, "results", tag, "entries", i + ".json"), encoding="utf8"))["scores"]
rows = ["| id | 總分 基準→新（差） | 剪影 IoU | 邊界 P90 % | 比例誤差 | 主色 ΔE | 色塊 ΔE | 直方圖 | 細節比 |", "|---|---|---|---|---|---|---|---|---|"]
d = []
for i in SPECS:
    a, b = ent("baseline", i), ent("part-axes", i); d.append((b["total"] - a["total"], i))
    f = lambda k, fmt: (fmt + "→" + fmt) % (a[k], b[k])
    rows.append("| %s | %.1f→**%.1f**（%+.1f） | %s | %s | %s | %s | %s | %s | %s |" % (i, a["total"], b["total"], b["total"] - a["total"], f("iou", "%.3f"), f("bd_p90", "%.1f"),
                f("prop_err", "%.3f"), f("de_main", "%.1f"), f("de_grid", "%.1f"), f("hist_inter", "%.2f"), f("edge_ratio", "%.2f")))
g = [x for x, i in d if not i.startswith("ss-")]; s = [x for x, i in d if i.startswith("ss-")]
print("\n".join(rows)); print("\n平均：全部 %+.2f｜遊戲版 %+.2f｜劇情版 %+.2f" % (sum(x for x, _ in d) / len(d), sum(g) / len(g), sum(s) / len(s)))
d.sort(); print("最大進步", d[::-1][:3], "最小", d[:3])
print("\n## 每隻解出來的軸值\n")
for i in SPECS:
    r = json.load(open(os.path.join(HERE, "..", "search", i + ".json"), encoding="utf8"))
    ch = [a["text"] for a in r["axes"] if "不變" not in a["text"]]; same = [a["label"] for a in r["axes"] if "不變" in a["text"]]
    print("- **%s**（%d 軸；快速剪影幾何分 %.1f→%.1f）：%s。%s" % (i, len(r["axes"]), r["base"]["geo"], r["new"]["geo"], "；".join(ch) if ch else "全部不變", ("沒動的軸：" + "、".join(same) + "。") if same else ""))
