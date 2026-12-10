# 共用流程：第 2 步 衣服（獨立物件＋布料模擬垂墜）
# 執行：python run_all.py <角色> clothes
# 內容由 cfg_<角色>.py 的 clothes(G) 決定，G = garments.py（共用的版型、布料模擬、配件小工具）
import bpy, os, sys, importlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
import garments as G

CFG = load_cfg()
mod = importlib.import_module("cfg_" + char_id())
G.init(CFG)
mod.clothes(G)
for o in bpy.data.objects:
    if o.type == "MESH" and o.parent is None and not o.name.endswith(("_body", "_proxy")):
        print("衣服", o.name, "三角形", tri_count(o))
OUT = work(CFG, "clothes")
save(OUT)
print("DONE", OUT)
