# 差異軸搜尋：座標下降（u∈[-1,1] 正規化空間），目標＝快速剪影幾何分（滿分 65）− 正則化 λ·Σu²
import sys, json, time, math, os
from pa_core import *
from specs import SPECS
LAM = float(os.environ.get("PA_LAMBDA", "1.5"))
OUT = os.path.abspath(os.path.join(HERE, ".."))

def u2v(ax, u):
    lo, hi = ax["rng"]
    if ax["kind"] == "scale": return hi ** u if u >= 0 else lo ** (-u)
    return u * hi if u >= 0 else -u * lo

def human(ax, v):
    k = ax["kind"]
    if k == "scale":
        p = (v - 1) * 100
        if abs(p) < 0.5: return "%s：不變" % ax["label"]
        return "%s：比原本%s %d%%" % (ax["label"], "大／長" if p > 0 else "小／短", round(abs(p)))
    if k == "move":
        if abs(v) < 0.003: return "%s：不變" % ax["label"]
        return "%s：往%s移 %.1f%% 身高" % (ax["label"], "上" if v > 0 else "下", abs(v) * 100)
    if k == "spread":
        if abs(v) < 0.003: return "%s：不變" % ax["label"]
        return "%s：每邊往%s %.1f%% 身高" % (ax["label"], "外" if v > 0 else "內", abs(v) * 100)
    if abs(v) < 0.01: return "%s：不變" % ax["label"]
    return "%s：頂端比底端%s %d%%" % (ax["label"], "寬" if v > 0 else "窄", round(abs(v) * 100))

def run(mid, log=print):
    e = REFS[mid]; m = Model(os.path.join(ROOT, e["model"])); axes = SPECS[mid]; view = VIEWS[mid]
    empty = [a["label"] for a in axes if not m.sel(a["parts"])]
    if empty: log("  警告：這些軸選不到部位 %s" % empty)
    cache = {}
    def ev(u):
        key = tuple(round(x, 4) for x in u)
        if key not in cache:
            P, J = m.apply(axes, [u2v(a, x) for a, x in zip(axes, u)])
            r = geo_score(e, sil(m, P, view), init=None if os.environ.get("PA_FULL") else base_al[0]); r["obj"] = r["geo"] - LAM * sum(x * x for x in u); cache[key] = r
        return cache[key]
    P0, _ = m.apply([], []); a0 = sil(m, P0, view); full0 = geo_score(e, a0); base_al = [full0["al"]]
    u = [0.0] * len(axes); base = ev(u); cur = base; t0 = time.time()
    for step in (0.5, 0.25, 0.125):
        for sweep in range(4):
            moved = False
            for i in range(len(axes)):
                for sg in (1, -1):
                    u2 = list(u); u2[i] = max(-1, min(1, u2[i] + sg * step)); r = ev(u2)
                    if r["obj"] > cur["obj"] + 0.02: u, cur, moved = u2, r, True; break
            if not moved: break
    vals = [u2v(a, x) for a, x in zip(axes, u)]
    P, J = m.apply(axes, vals); fin = geo_score(e, sil(m, P, view))   # 最後用完整對齊再算一次
    # 退讓：快速對齊可能高估；用完整對齊比，新分不到原本 +0.3 就把軸值縮成 1/2、1/4 再試，都不行就退回原模型
    if fin["geo"] < full0["geo"] + 0.3:
        best = (fin["geo"] - LAM * sum(x * x for x in u), u, fin)
        for f in (0.5, 0.25, 0.0):
            uu = [x * f for x in u]; Pq, _ = m.apply(axes, [u2v(a, x) for a, x in zip(axes, uu)]); r = geo_score(e, sil(m, Pq, view))
            o = r["geo"] - LAM * sum(x * x for x in uu); log("  退讓 ×%.2f：完整對齊幾何分 %.2f" % (f, r["geo"]))
            if o > best[0] + 1e-6: best = (o, uu, r)
        u, fin = best[1], best[2]; vals = [u2v(a, x) for a, x in zip(axes, u)]; P, J = m.apply(axes, vals)
    log("  完整對齊：原本 %.2f → 新 %.2f（快速對齊估 %.2f）" % (full0["geo"], fin["geo"], cur["geo"]))
    base, cur = dict(full0, obj=full0["geo"]), dict(fin, obj=cur["obj"])
    log("%s：幾何分 %.2f → %.2f（目標 %.2f → %.2f），%d 次評估，%.0f 秒" % (mid, base["geo"], cur["geo"], base["obj"], cur["obj"], len(cache), time.time() - t0))
    m.save(P, J, os.path.join(OUT, mid + ".glb"))
    res = dict(id=mid, lam=LAM, axes=[dict(label=a["label"], kind=a["kind"], parts=a["parts"], u=round(x, 4), value=round(v, 4), text=human(a, v)) for a, x, v in zip(axes, u, vals)],
               base={k: base[k] for k in ("iou", "p90", "prop", "geo")}, new={k: cur[k] for k in ("iou", "p90", "prop", "geo")}, evals=len(cache))
    os.makedirs(os.path.join(OUT, "search"), exist_ok=True)
    json.dump(res, open(os.path.join(OUT, "search", mid + ".json"), "w", encoding="utf8"), ensure_ascii=False, indent=1)
    for a in res["axes"]: log("    " + a["text"])
    return res

if __name__ == "__main__":
    for mid in sys.argv[1].split(","): run(mid)
