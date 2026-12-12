# -*- coding: utf-8 -*-
# 防過擬合檢查算圖（DGX 容器裡）：原模型與新模型各算 參考視角／側面（+90°）／3/4 背面（+150°），再拼成一張（上排原、下排新）。
#   python3 assets/models/bench/methods/breakline-detail/src/dgx_views.py <新模型資料夾> <id,...|monsters> [--jobs 6]
# 輸出 <新模型資料夾>/views/<id>_views.jpg
import os, sys, json, subprocess
from concurrent.futures import ThreadPoolExecutor
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__)); M = os.path.dirname(HERE)
ROOT = os.path.abspath(os.path.join(M, "..", "..", "..", "..", ".."))
a = sys.argv[1:]; D = os.path.abspath(a[0]); sel = a[1]
jobs = int(a[a.index("--jobs") + 1]) if "--jobs" in a else 6
refs = json.load(open(os.path.join(ROOT, "assets/models/bench/bench_refs.json"), encoding="utf8"))["entries"]
ids = [e["id"] for e in refs if e["kind"] == "creature" and not e["id"].startswith("ss-char")] if sel == "monsters" else sel.split(",")
V = os.path.join(D, "views"); os.makedirs(V, exist_ok=True)
ENT = os.path.join(ROOT, "assets/models/bench/results/baseline/entries")


def one(i):
    src = os.path.join(ROOT, next(e["model"] for e in refs if e["id"] == i))
    for tag, p in (("o", src), ("n", os.path.join(D, i + ".glb"))):
        subprocess.run(["blender", "-b", "--factory-startup", "-t", "2", "--python", os.path.join(HERE, "render_views.py"), "--", p,
                        os.path.join(ENT, i + ".json"), os.path.join(V, "%s_%s" % (i, tag)), "--res", "384", "--spp", "32"],
                       capture_output=True, timeout=900)
    S = 384; W = Image.new("RGB", (S * 3, S * 2), (236, 236, 236))
    for r, tag in enumerate("on"):
        for c, v in enumerate(("ref", "side", "back")):
            f = os.path.join(V, "%s_%s_%s.png" % (i, tag, v))
            if os.path.exists(f): im = Image.open(f).convert("RGBA"); W.paste(im, (c * S, r * S), im); os.remove(f)
    W.save(os.path.join(V, i + "_views.jpg"), quality=85); print(i, "ok", flush=True)


with ThreadPoolExecutor(jobs) as ex: list(ex.map(one, ids))
