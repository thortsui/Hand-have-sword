import sys, re
from pa_core import *
for i in sys.argv[1].split(","):
    e = REFS[i]; m = Model(os.path.join(ROOT, e["model"]))
    print("##", i, e.get("cls"), "H=%.2f" % m.H, "bbox", m.bmin.round(2).tolist(), m.bmax.round(2).tolist())
    rows = {}
    for d in m.inst:
        k = re.sub(r"(\.\d{3}|\d+)$", "", d["name"]); k = re.sub(r"\d+", "#", k)
        rows.setdefault(k, []).append(d["P0"])
    out = []
    for k, ps in rows.items():
        a = np.concatenate(ps); lo, hi = a.min(0), a.max(0)
        out.append("%s(%d) c%s s%s" % (k, len(ps), ((lo + hi) / 2).round(2).tolist(), (hi - lo).round(2).tolist()))
    print("; ".join(out))
