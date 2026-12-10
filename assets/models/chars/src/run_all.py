# 一鍵重跑整條流程（用系統的 python 執行）：
#   python run_all.py <角色> [起始步驟] [結束步驟]
#   角色＝cfg_<角色>.py 的代號，例如 01、03、04、05、06、13
#   步驟：body clothes props rig tex anim export export_m check preview
# 一次只開一個 Blender（筆電會過熱），每步都存 work/<檔名>_<步驟>.blend，可以從中間某步重跑。
# 每個角色的步驟腳本可以在 CFG["scripts"] 覆寫（主角 01 的衣服／配件／綁骨／貼圖是專用腳本 hero01_*.py）。
import subprocess, sys, os, importlib
sys.stdout.reconfigure(encoding='utf-8')
BL = r"C:\Program Files\Blender Foundation\Blender 4.2\blender.exe"
SRC = os.path.dirname(os.path.abspath(__file__))
W = os.path.join(SRC, "work")
sys.path.insert(0, SRC)

args = sys.argv[1:]
char = args[0] if args and args[0][:2].isdigit() else "01"
if args and args[0][:2].isdigit():
    args = args[1:]
os.environ["CHAR"] = char
# 不 import common（它需要 bpy），直接讀設定檔
CFG = importlib.import_module("cfg_" + char).CFG
F = CFG["file"]
SC = dict(clothes="build_clothes.py", props="build_props.py", rig="rig_clothes.py", tex="paint_textures.py",
          anim="animate.py")
SC.update(CFG.get("scripts", {}))
STEPS = [
    ("body",    None,          "build_body.py", []),
    ("clothes", "body",        SC["clothes"],   []),
    ("props",   "clothes",     SC["props"],     []),
    ("rig",     "props",       SC["rig"],       []),
    ("tex",     "rigged",      SC["tex"],       []),
    ("anim",    "mat",         SC["anim"],      []),
    ("export",  "anim",        "export.py",     ["--", "desktop"]),
    ("export_m", "anim",       "export.py",     ["--", "mobile"]),
    ("check",   None,          "check_glb.py",  []),
    ("preview", None,          "preview.py",    ["--", "auto"]),
]
names = [s[0] for s in STEPS]
start = args[0] if args else "body"
end = args[1] if len(args) > 1 else ("check" if start != "preview" else "preview")
i0, i1 = names.index(start), names.index(end)
for name, blend, script, extra in STEPS[i0:i1 + 1]:
    cmd = [BL, "-b"] + ([os.path.join(W, F + "_" + blend + ".blend")] if blend else []) + ["--python", os.path.join(SRC, script)] + extra
    print("==", char, name, flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    for line in r.stdout.splitlines():
        if not line.startswith(("[INFO", "[DEBUG", "Fra:", "Warning: Path")):
            if any(k in line for k in ("Error", "rror", "DONE", "三角形", "骨頭", "動作", "匯出", "鏈", "檢查", "眼", "眉", "身高", "修正", "精修", "!!", "速度", "步態", "嘴", "瀏海", "下巴", "下顎", "唇", "套圖")):
                print("  ", line)
    if r.returncode != 0 or "Traceback" in r.stdout + r.stderr:
        print(r.stdout[-2000:]); print(r.stderr[-3000:]); sys.exit(1)
