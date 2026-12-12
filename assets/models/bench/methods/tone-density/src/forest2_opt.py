# -*- coding: utf-8 -*-
# forest2（遊戲程式生成森林）：只給 forest2.js 的參數 patch 建議。
#   (A) 色調：整體調色 (v,t,q,s) 套在所有一般材質的顏色（＝forest2.js 的 C3() 出來的顏色），發光材質不動。
#       可以在 DGX 驗證：把 gen/forest2.glb 的 COLOR_0（＝頂點色×材質色×實例色，線性）照同一個公式調 → methods/tone-density/forest2.glb。
#   (B) 霧：顏色、near、far。bench 的霧是 bench_refs.json 寫死的（10～88 m、#272b34），不能改評分程式 →
#       霧的建議值只能用「跟 bench 一樣的線性霧公式」在本機估：先把基準算圖去霧（c0＝(c − F·k)/(1 − k)），再調色、再用新霧上回去。
# 用法：python forest2_opt.py [--fog]   → work/forest2_tone.json 或 work/forest2_tonefog.json
import os, sys, json
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); TD = os.path.dirname(HERE); sys.path.insert(0, HERE)
from tone_opt import B, grade, lin, srgb, score_arr, layer_stats, coord_descent

FOG0 = dict(color_srgb=[39, 43, 52], near=10.0, far=88.0)


def main():
    use_fog = "--fog" in sys.argv; refs = {e["id"]: e for e in B.load_refs()}; e = refs["forest2"]
    base = os.path.join(B.RESDIR, "baseline", "raw", "forest2")
    crgb = np.asarray(Image.open(os.path.join(B.REFDIR, "forest2_concept.png")).convert("RGB").resize((B.SA_W, B.SA_H), Image.LANCZOS)).astype(float)
    r0 = np.asarray(Image.open(os.path.join(base, "render.png")).convert("RGB").resize((B.SA_W, B.SA_H), Image.LANCZOS)).astype(float)
    dr = np.load(os.path.join(base, "depth.npy")); dc = B.concept_depth(e, B.SA_W, B.SA_H)
    z = np.load(os.path.join(TD, "work", "forest2_matid.npz")); names = list(z["names"]); lit = z["mat"] == names.index("forest_lit")
    D = np.where(np.isfinite(dr), dr, 1e4); F0 = np.array(FOG0["color_srgb"], float)
    k0 = np.clip((D - FOG0["near"]) / (FOG0["far"] - FOG0["near"]), 0, 1)[..., None]
    ok = (k0[..., 0] < 0.97)
    c0 = np.where(ok[..., None], (r0 - F0 * k0) / np.maximum(1 - k0, 1e-3), F0).clip(0, 255)   # 去霧後（sRGB，跟 bench 一樣在 sRGB 混色）
    def render(x):
        p = x[:4]; img = c0.copy(); m = lit & ok
        img[m] = srgb(grade(lin(c0[m]), p))
        if use_fog: F = np.array(x[4:7], float); near, far = x[7], x[8]
        else: F, near, far = F0, FOG0["near"], FOG0["far"]
        k = np.clip((D - near) / max(1e-3, far - near), 0, 1)[..., None]
        out = img * (1 - k) + F * k
        return np.where(ok[..., None] | ~np.isfinite(dr)[..., None], out, F * 1.0 if use_fog else r0)
    def obj(x): return -score_arr(e, crgb, render(x), dc, dr)["total"] + 1.0 * float((x[:4] ** 2).sum())
    x0 = np.zeros(4); bnd = [(-0.5, 0.5), (-0.15, 0.15), (-0.05, 0.05), (-0.4, 0.15)]
    if use_fog: x0 = np.r_[x0, F0, FOG0["near"], FOG0["far"]]; bnd += [(10, 120)] * 3 + [(2, 30), (40, 88)]   # far 上限 88：去霧資訊只到 88 m
    b0 = score_arr(e, crgb, render(x0), dc, dr); print("基準（本機重算）", round(b0["total"], 2), flush=True)
    res = coord_descent(obj, x0, bnd, 1500)   # 跟第二輪場景一樣用座標下降（DGX 容器沒有 scipy）
    b1 = score_arr(e, crgb, render(res.x), dc, dr); print("預測", round(b1["total"], 2), res.x.round(3).tolist(), flush=True)
    rd = lambda b: {k: (round(v, 3) if isinstance(v, float) else v) for k, v in b.items() if k != "sub"}
    rep = dict(group="forest2", fog_opt=use_fog, x=res.x.round(4).tolist(), params={"forest_lit": dict(v=round(float(res.x[0]), 4), t=round(float(res.x[1]), 4), q=round(float(res.x[2]), 4), s=round(float(res.x[3]), 4), cov=float(lit.mean()))},
               fog=(dict(color_srgb=[int(round(v)) for v in res.x[4:7]], near=round(float(res.x[7]), 1), far=round(float(res.x[8]), 1)) if use_fog else FOG0),
               pred={"forest2": dict(before=rd(b0), after=rd(b1), layers_concept=layer_stats(crgb, dc), layers_before=layer_stats(r0, dc), layers_after=layer_stats(render(res.x), dc))})
    out = os.path.join(TD, "work", "forest2_tonefog.json" if use_fog else "forest2_tone.json")
    json.dump(rep, open(out, "w", encoding="utf8"), ensure_ascii=False, indent=1)
    Image.fromarray(render(res.x).clip(0, 255).astype(np.uint8)).save(os.path.join(TD, "work", "forest2_pred%s.png" % ("_fog" if use_fog else "")))


if __name__ == "__main__": main()
