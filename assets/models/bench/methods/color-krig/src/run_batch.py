# -*- coding: utf-8 -*-
# 批次：對 bench 的 30 隻怪物跑一輪 color-krig（slime、boss 不改）。
#   python run_batch.py <輸入來源> <算圖來源 tag> <輸出資料夾> [--strength 1.0] [--mode lab|ratio] [--set 參數=值 ...] [--only id,id]
#   輸入來源：orig＝原本的模型；或一個資料夾（裡面 game/<id>.glb、ss/<id>.glb，上一輪的結果）
#   算圖來源 tag：bench results/<tag>/raw/<id>/render.png＋meta.json（baseline 或上一輪的 tag）
#   輸出：<輸出資料夾>/game/<id>.glb、<輸出資料夾>/ss/<id>.glb（分開放是為了避開 bench --model-dir 的檔名撞名，見 NOTES）
import os, sys, json, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); BENCH = os.path.abspath(os.path.join(HERE, "..", "..", "..")); ROOT = os.path.abspath(os.path.join(BENCH, "..", "..", ".."))
src, tag, out = sys.argv[1], sys.argv[2], sys.argv[3]
strength = sys.argv[sys.argv.index("--strength") + 1] if "--strength" in sys.argv else "1.0"
mode = sys.argv[sys.argv.index("--mode") + 1] if "--mode" in sys.argv else "lab"
sets = [sys.argv[k + 1] for k, a in enumerate(sys.argv) if a == "--set"]
only = sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else None
refs = json.load(open(os.path.join(BENCH, "bench_refs.json"), encoding="utf8"))["entries"]
mons = [e for e in refs if e["kind"] == "creature" and not e["id"].startswith("ss-char")]
for e in mons:
    i = e["id"]
    if i in ("slime", "boss") or (only and i not in only): continue
    sub = "ss" if i.startswith("ss-") else "game"
    model = os.path.join(ROOT, e["model"]) if src == "orig" else os.path.join(src, sub, i + ".glb")
    raw = os.path.join(BENCH, "results", tag, "raw", i)
    o = os.path.join(out, sub, i + ".glb")
    r = subprocess.run([sys.executable, os.path.join(HERE, "color_krig.py"), i, model, os.path.join(raw, "render.png"), os.path.join(raw, "meta.json"), o,
                        "--debug", os.path.join(out, "debug"), "--strength", strength, "--mode", mode] + sum((["--set", x] for x in sets), []), capture_output=True, text=True, encoding="utf8")
    print(i, (r.stdout.strip() or r.stderr.strip()[-600:]), flush=True)
