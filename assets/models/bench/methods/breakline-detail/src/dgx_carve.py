# -*- coding: utf-8 -*-
# breakline-detail：在 DGX 容器裡（sword-chars-blender:4.3.2，工作目錄＝專案副本根目錄）批次刻線＋規格檢查。
#   python3 assets/models/bench/methods/breakline-detail/src/dgx_carve.py <輸出資料夾> <id,...|monsters> [--jobs 4] [--gains gains.json] [carve.py 參數...]
# 例（本機 Git Bash，專案根目錄）：
#   bash assets/models/bench/dgx.sh push
#   ssh dgx "cd ~/projects/sword-bench && ~/projects/facemethods_run.sh docker compose run --rm -T blender \
#            python3 assets/models/bench/methods/breakline-detail/src/dgx_carve.py assets/models/bench/methods/breakline-detail/out monsters --gain 3"
import os, sys, json, subprocess
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__)); M = os.path.dirname(HERE)
ROOT = os.path.abspath(os.path.join(M, "..", "..", "..", "..", ".."))
a = sys.argv[1:]; OUT = os.path.abspath(a[0]); sel = a[1]; rest = a[2:]
jobs = 4; gains = {}
if "--jobs" in rest: i = rest.index("--jobs"); jobs = int(rest[i + 1]); rest = rest[:i] + rest[i + 2:]
if "--gains" in rest: i = rest.index("--gains"); gains = json.load(open(rest[i + 1])); rest = rest[:i] + rest[i + 2:]
refs = json.load(open(os.path.join(ROOT, "assets/models/bench/bench_refs.json"), encoding="utf8"))["entries"]
mons = [e["id"] for e in refs if e["kind"] == "creature" and not e["id"].startswith("ss-char")]
ids = mons if sel == "monsters" else sel.split(",")
os.makedirs(OUT, exist_ok=True)


def one(i):
    src = os.path.join(ROOT, next(e["model"] for e in refs if e["id"] == i))
    extra = (["--gain", str(gains[i])] if i in gains else []) + rest
    cmd = ["blender", "-b", "--factory-startup", "-t", "2", "--python", os.path.join(HERE, "carve.py"), "--",
           os.path.join(M, "work", i + "_lines.json"), src, os.path.join(OUT, i + ".glb")] + extra
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
    open(os.path.join(OUT, i + "_carve.log"), "w", encoding="utf8").write(p.stdout[-20000:] + "\n" + p.stderr[-5000:])
    v = subprocess.run(["python3", os.path.join(HERE, "verify_glb.py"), src, os.path.join(OUT, i + ".glb")], capture_output=True, text=True, encoding="utf-8", errors="replace")
    open(os.path.join(OUT, i + "_verify.json"), "w", encoding="utf8").write(v.stdout.strip().splitlines()[-1] if v.stdout.strip() else v.stderr[-2000:])
    st = next((l for l in p.stdout.splitlines() if l.startswith("[carve]")), "（沒有 [carve] 行，看 log）")
    print(i, st[:300], (v.stdout.strip().splitlines() or [v.stderr[-300:]])[-1], flush=True)


with ThreadPoolExecutor(jobs) as ex: list(ex.map(one, ids))
