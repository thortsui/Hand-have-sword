# -*- coding: utf-8 -*-
# 霧的建議值（只給 patch 建議，不改遊戲程式、不改 bench）：用跟 bench 一樣的 three.js 線性霧公式
#   k ＝ clip((深度 − near)/(far − near), 0, 1)，顏色 ＝ 算圖·(1−k) ＋ 霧色·k（sRGB 混色，天空＝深度無限＝霧色）
# 在「已經調過色的 DGX 算圖」上找霧色／near／far，讓同一套場景分數最高。（bench 在 768×432 混霧再縮小；這裡直接在 384×216 混，差很小）
# 也算「遊戲現在的霧」當對照（例：town.js 白天 #f4e6c8 18～70 m）。
# 用法：python fog_opt.py <群組名> <tag> <id,id,...> [--ref r,g,b,near,far]  → work/fog_<群組名>.json
import os, sys, json
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); TD = os.path.dirname(HERE); sys.path.insert(0, HERE)
from tone_opt import B, score_arr, coord_descent

a = sys.argv[1:]; name, tag, ids = a[0], a[1], a[2].split(",")
ref = [float(v) for v in a[a.index("--ref") + 1].split(",")] if "--ref" in a else None
refs = {e["id"]: e for e in B.load_refs()}; V = []
for i in ids:
    e = refs[i]; raw = os.path.join(B.RESDIR, tag, "raw", i)
    c = np.asarray(Image.open(os.path.join(B.REFDIR, i + "_concept.png")).convert("RGB").resize((B.SA_W, B.SA_H), Image.LANCZOS)).astype(float)
    r = np.asarray(Image.open(os.path.join(raw, "render.png")).convert("RGB").resize((B.SA_W, B.SA_H), Image.LANCZOS)).astype(float)
    dr = np.load(os.path.join(raw, "depth.npy")); V.append(dict(e=e, c=c, r=r, dr=dr, D=np.where(np.isfinite(dr), dr, 1e4), dc=B.concept_depth(e, B.SA_W, B.SA_H)))
def fogged(v, x):
    F = np.array(x[:3]); k = np.clip((v["D"] - x[3]) / max(0.5, x[4] - x[3]), 0, 1)[..., None]; return v["r"] * (1 - k) + F * k
def tot(x): return float(np.mean([score_arr(v["e"], v["c"], fogged(v, x), v["dc"], v["dr"])["total"] for v in V]))
none = float(np.mean([score_arr(v["e"], v["c"], v["r"], v["dc"], v["dr"])["total"] for v in V]))
x0 = np.array(ref if ref else [60, 60, 70, 15, 80], float)
bnd = [(5, 250)] * 3 + [(1, 60), (10, 200)]
FAR = "--far-color" in a
if FAR:
    # 空氣透視版（第二版，正式建議）：霧色不自由找，固定＝概念圖「遠景層」（概念圖深度最遠 1/3）的平均色，彩度打 6 折；只找 near／far（near ≥ 3 m）。
    # 第一版霧色自由找，結果找出綠色、黑色的霧（其實是在拿霧色當天空色衝分數），見 NOTES「失敗的例子」。
    labs = []
    for v in V: L = B.srgb_to_lab(v["c"]); t = B.terciles(v["dc"]); labs.append(L[t == 2].mean(0))
    lab = np.mean(labs, 0); lab[1:] *= 0.6
    fy = (lab[0] + 16) / 116; fx = fy + lab[1] / 500; fz = fy - lab[2] / 200; ff = lambda u: np.where(u ** 3 > 0.008856, u ** 3, (u - 16 / 116) / 7.787)
    xyz = np.array([ff(fx) * 0.95047, ff(fy), ff(fz) * 1.08883])
    rl = np.clip(np.array([[3.2404542, -1.5371385, -0.4985314], [-0.969266, 1.8760108, 0.041556], [0.0556434, -0.2040259, 1.0572252]]) @ xyz, 0, 1)
    FC = 255 * np.where(rl <= 0.0031308, rl * 12.92, 1.055 * rl ** (1 / 2.4) - 0.055)
    r2 = coord_descent(lambda y: -tot(np.r_[FC, y]) if y[1] > y[0] + 2 else 1e9, np.array([15.0, 80.0]), [(3, 60), (10, 200)], 300)
    class R: pass
    res = R(); res.x = np.r_[FC, r2.x]; res.fun = r2.fun; name = name + "_far"
else:
    res = coord_descent(lambda x: -tot(x) if x[4] > x[3] + 2 else 1e9, x0, bnd, 800)
out = dict(group=name, tag=tag, ids=ids, no_fog=round(none, 2), game_fog=(dict(rgb=ref[:3], near=ref[3], far=ref[4], score=round(tot(ref), 2)) if ref else None),
           best=dict(rgb=[int(round(v)) for v in res.x[:3]], hex="#%02x%02x%02x" % tuple(int(round(v)) for v in res.x[:3]), near=round(float(res.x[3]), 1), far=round(float(res.x[4]), 1), score=round(-float(res.fun), 2)),
           per_id={v["e"]["id"]: round(score_arr(v["e"], v["c"], fogged(v, res.x), v["dc"], v["dr"])["total"], 2) for v in V})
json.dump(out, open(os.path.join(TD, "work", "fog_%s.json" % name), "w", encoding="utf8"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False))
