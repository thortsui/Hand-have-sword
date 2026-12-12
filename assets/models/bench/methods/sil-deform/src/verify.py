# -*- coding: utf-8 -*-
# 檢查 methods/sil-deform/<id>.glb 是不是真的是 deform_report 那一次的輸出：用原相機重投影新頂點，跟當時存的 qf（2D 目標位置）比。
# （共用工作區會被別的 agent 的 dgx.sh push 用舊檔蓋掉，發生過一次 → 每次跑分前先驗。）退回的模型改比原模型。
import os, sys, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sil_deform import Model, B, BENCH, ROOT
OUT = os.path.join(BENCH, "methods", "sil-deform")
reps = json.load(open(os.path.join(OUT, "_work", "deform_report.json"), encoding="utf8")); refs = {e["id"]: e for e in B.load_refs()}
bad = []
for eid, r in reps.items():
    m = Model(os.path.join(OUT, eid + ".glb")); al = r["align"]
    c = json.load(open(os.path.join(BENCH, "results", "baseline", "raw", eid, "meta.json"), encoding="utf8"))["camera"]
    px, py, _ = B.project(m.V, np.array(c["loc"]), np.array(c["target"]), c["lens"], 512, 512)
    q = np.stack([px * al["s"] + al["tx"], py * al["s"] + al["ty"]], 1)
    d = np.load(os.path.join(OUT, "_work", eid + "_2d.npz"))
    ref = d["q0"] if r.get("status") == "reverted" else d["qf"]
    err = np.median(np.abs((q - q.mean(0)) - (ref - ref.mean(0))))   # 著地平移不算
    ok = err < 2.0; bad += [] if ok else [eid]
    print("%-12s %s 中位誤差 %.3f px" % (eid, "OK" if ok else "不符！", err))
print("不符：", bad)
