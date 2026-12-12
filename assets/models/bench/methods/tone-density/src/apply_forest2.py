# -*- coding: utf-8 -*-
# forest2：把整體調色套到 gen/forest2.glb 的 COLOR_0（只有 forest_lit 材質的網格；發光材質不動）→ 評分用的模擬檔。
# 遊戲端對應的改法見 NOTES.md 的 forest2.js patch（C3() 出來的顏色套同一個公式）。
# 用法：python apply_forest2.py <forest2_tone.json> <輸出.glb>
import os, sys, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import gltfio
from tone_opt import grade

tone = json.load(open(sys.argv[1], encoding="utf8")); out = sys.argv[2]
src = os.path.join(HERE, "..", "..", "..", "gen", "forest2.glb")
J, imgs, BIN = gltfio.load(src); BIN = bytearray(BIN); p = tone["params"]["forest_lit"]; P = np.array([p["v"], p["t"], p["q"], p["s"]])
lit = [i for i, m in enumerate(J["materials"]) if m.get("name") == "forest_lit"]; n = 0
for me in J["meshes"]:
    for pr in me["primitives"]:
        if pr.get("material") not in lit or "COLOR_0" not in pr["attributes"]: continue
        a = J["accessors"][pr["attributes"]["COLOR_0"]]; bv = J["bufferViews"][a["bufferView"]]
        assert a["componentType"] == 5126, "只處理 float 頂點色"
        nc = 4 if a["type"] == "VEC4" else 3; st = bv.get("byteStride", 4 * nc); o = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        assert st == 4 * nc
        C = np.frombuffer(bytes(BIN[o:o + a["count"] * st]), np.float32).reshape(-1, nc).copy()
        C[:, :3] = np.clip(grade(C[:, :3].astype(float), P), 0, 1); BIN[o:o + a["count"] * st] = C.astype(np.float32).tobytes(); n += a["count"]
gltfio.save_glb(J, imgs, bytes(BIN), out); print(out, "調了", n, "個頂點色")
