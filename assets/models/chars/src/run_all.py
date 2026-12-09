# 一鍵重跑整條流程（用系統的 python 執行：python run_all.py [起始步驟]）
# 一次只開一個 Blender（筆電會過熱），每步都存 work/*.blend，可以從中間某步重跑。
import subprocess, sys, os
sys.stdout.reconfigure(encoding='utf-8')
BL = r"C:\Program Files\Blender Foundation\Blender 4.2\blender.exe"
SRC = os.path.dirname(os.path.abspath(__file__))
W = os.path.join(SRC, "work")
STEPS = [
    ("body",    None,                     "build_body.py",     []),
    ("clothes", "01-hero_body.blend",     "build_clothes.py",  []),
    ("props",   "01-hero_clothes.blend",  "build_props.py",    []),
    ("rig",     "01-hero_props.blend",    "rig_clothes.py",    []),
    ("tex",     "01-hero_rigged.blend",   "paint_textures.py", []),
    ("anim",    "01-hero_mat.blend",      "animate.py",        []),
    ("export",  "01-hero_anim.blend",     "export.py",         ["--", "desktop"]),
    ("export_m","01-hero_anim.blend",     "export.py",         ["--", "mobile"]),
    ("check",   None,                     "check_glb.py",      []),
]
start = sys.argv[1] if len(sys.argv) > 1 else "body"
go = False
for name, blend, script, extra in STEPS:
    go = go or name == start
    if not go:
        continue
    cmd = [BL, "-b"] + ([os.path.join(W, blend)] if blend else []) + ["--python", os.path.join(SRC, script)] + extra
    print("==", name, flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    for line in r.stdout.splitlines():
        if not line.startswith(("[INFO", "[DEBUG", "Fra:", "Warning: Path")):
            if any(k in line for k in ("Error", "rror", "DONE", "三角形", "骨頭", "動作", "匯出", "鏈", "檢查", "眼", "眉", "身高", "修正", "!!")):
                print("  ", line)
    if r.returncode != 0 or "Traceback" in r.stdout + r.stderr:
        print(r.stderr[-3000:]); sys.exit(1)
