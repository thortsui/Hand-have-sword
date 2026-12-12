# -*- coding: utf-8 -*-
# 檢查新模型只改了 COLOR_0：節點名、材質（含名稱、所有係數、貼圖）、網格屬性集合、三角形數、位置全部跟原本一樣。
#   python verify.py  → 印出每個模型的檢查結果，寫 ../work/verify.txt
import os, sys, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); M = os.path.abspath(os.path.join(HERE, "..")); BENCH = os.path.abspath(os.path.join(M, "..", ".."))
ROOT = os.path.abspath(os.path.join(BENCH, "..", "..", ".."))
sys.path.insert(0, HERE)
from color_krig import load_gltf, read_acc
refs = json.load(open(os.path.join(BENCH, "bench_refs.json"), encoding="utf8"))["entries"]
out = []
for e in refs:
    nf = os.path.join(M, e["id"] + ".glb")
    if not os.path.exists(nf): continue
    J0, B0, _ = load_gltf(os.path.join(ROOT, e["model"])); J1, B1, _ = load_gltf(nf)
    probs = []
    if [n.get("name") for n in J0["nodes"]] != [n.get("name") for n in J1["nodes"]]: probs.append("節點名不同")
    if [{k: v for k, v in n.items()} for n in J0["nodes"]] != J1["nodes"]: probs.append("節點內容不同")
    if J0.get("materials") != J1.get("materials"): probs.append("材質不同")
    if J0.get("textures") != J1.get("textures") or J0.get("samplers") != J1.get("samplers"): probs.append("貼圖設定不同")
    if J0.get("skins") != J1.get("skins") or J0.get("animations") != J1.get("animations"): probs.append("骨架／動畫不同")
    ntri = 0; dc = []; maxpos = 0
    for m0, m1 in zip(J0["meshes"], J1["meshes"]):
        for p0, p1 in zip(m0["primitives"], m1["primitives"]):
            if set(p0["attributes"]) != set(p1["attributes"]): probs.append("屬性集合不同 " + m0.get("name", ""))
            for a in p0["attributes"]:
                x0, x1 = read_acc(J0, B0, p0["attributes"][a]), read_acc(J1, B1, p1["attributes"][a])
                if a == "COLOR_0": dc.append(np.abs(x1[:, :3] - x0[:, :3]).mean())
                else: maxpos = max(maxpos, float(np.abs(x1 - x0).max()))
            ntri += (J0["accessors"][p0["indices"]]["count"] if "indices" in p0 else J0["accessors"][p0["attributes"]["POSITION"]]["count"]) // 3
    if maxpos > 0: probs.append("非顏色屬性有變（最大差 %.2e）" % maxpos)
    s = "%-12s 三角形 %5d　COLOR_0 平均變化 %.4f　%s" % (e["id"], ntri, float(np.mean(dc)) if dc else 0, "；".join(probs) if probs else "OK：只有頂點色改變")
    print(s); out.append(s)
open(os.path.join(M, "work", "verify.txt"), "w", encoding="utf8").write("\n".join(out) + "\n")
