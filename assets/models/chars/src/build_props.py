# 共用流程：第 3 步 配件（剛體：皮帶、包包、武器、帽子…）
# 執行：python run_all.py <角色> props
# 內容由 cfg_<角色>.py 的 props(G) 決定，G = garments.py（共用的版型、布料模擬、配件小工具）
import bpy, os, sys, importlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
import garments as G

CFG = load_cfg()
mod = importlib.import_module("cfg_" + char_id())
G.init(CFG)
mod.props(G)
for o in bpy.data.objects:
    if o.type == "MESH" and o.parent is None and not o.name.endswith(("_body", "_proxy")):
        print("配件", o.name, "三角形", tri_count(o))
OUT = work(CFG, "props")
save(OUT)
print("DONE", OUT)
