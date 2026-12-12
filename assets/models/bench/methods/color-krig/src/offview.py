# -*- coding: utf-8 -*-
# 參考視角以外的檢查算圖（防過擬合）：3/4 背面（參考 yaw+135°）、側面（參考 yaw+90°），仰角 10°。
# 燈光、頂點色處理跟 bench 一樣（直接借 bench_score 的 bl_import / creature_cam / bl_render），只是解析度、取樣數低。
# 用法：blender -b --factory-startup --python offview.py -- <job.json>
#   job.json：[{"model": 路徑, "out": 輸出資料夾, "id": id, "yaw": 參考 yaw}, ...]  → <out>/<id>_back.png、<id>_side.png
import sys, os, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..")))
import bench_score as BS
BS.SAMPLES["creature"] = 24
import bpy
_orig_render = bpy.ops.render.render
class _Ops:   # 筆電：執行緒上限 6（bench 的 bl_render 寫死 8）
    @staticmethod
    def render(**kw):
        bpy.context.scene.render.threads = 6; return _orig_render(**kw)
class _OpsProxy:
    render = _Ops
    def __getattr__(self, k): return getattr(bpy.ops, k)
class _BpyProxy:
    ops = _OpsProxy()
    def __getattr__(self, k): return getattr(bpy, k)
BS.bpy = _BpyProxy()
job = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf8"))
for j in job:
    try:
        for tag, dy in (("back", 135), ("side", 90)):
            BS.bl_import(j["model"]); T = BS.bl_tris(); bmin, bmax = T.reshape(-1, 3).min(0), T.reshape(-1, 3).max(0)   # 每張重開場景（bl_render 會加燈）
            v = dict(yaw=j["yaw"] + dy, elev=10, lens=50); loc, tgt, lens = BS.creature_cam(v, bmin, bmax)
            BS.bl_render("creature", loc, tgt, lens, 320, 320, os.path.join(j["out"], "%s_%s.png" % (j["id"], tag)), {})
        print("[off] ok", j["id"], flush=True)
    except Exception as e:
        print("[off] 失敗", j["id"], e, flush=True)
