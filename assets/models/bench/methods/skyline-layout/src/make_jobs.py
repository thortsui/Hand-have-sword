# 產生 skyline-layout 的工作檔（jobs/*.json）。python3 make_jobs.py [noop]
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); M = os.path.dirname(HERE)
B = "assets/models/bench/methods/skyline-layout"
noop = len(sys.argv) > 1 and sys.argv[1] == "noop"
story = {"bakery": dict(protect_objs=["puddles"]), "cottage": {}, "forest": {}, "gate": {}, "lane": {}, "mirror": dict(cam_r=0.8, corridor_w=0.6, max_disp=0.8),
         "plaza": dict(protect_objs=["puddles", "step", "step_broken", "flower_bed"]), "shop": dict(cam_r=1.0, corridor_w=0.8, max_disp=1.2), "tragedy": dict(cam_r=1.0, corridor_w=0.8, max_disp=1.2)}
os.makedirs(os.path.join(M, "jobs"), exist_ok=True); sub = "noop" if noop else "out"
for k, extra in story.items():
    sid = "ss-scene-" + k
    j = dict(ids=[sid], model="assets/models/story-souls/scenes/%s_tex.gltf" % k, out="%s/%s/%s.glb" % (B, sub, sid), log="%s/%s/%s.json" % (B, sub, sid), noop=noop, iters=40, max_disp=4.0, dup=True)
    j.update(extra); json.dump(j, open(os.path.join(M, "jobs", "%s_%s.json" % (sub, sid)), "w"), indent=1)
# 商店街：5 個視角一起最佳化同一個模型；路面＋人行道（Blender y −5.4～4.5）整條保護；只當參考 → 位移上限小、不複製
j = dict(ids=["street-bakery", "street-flower", "street-lane", "street-cottage", "street-gate"], model="assets/models/street/street.glb",
         out="%s/%s/street.glb" % (B, sub), log="%s/%s/street.json" % (B, sub), noop=noop, iters=25, max_disp=2.5, dup=False, road_band=[-5.4, 4.5], corridor=False, lam=0.004)
json.dump(j, open(os.path.join(M, "jobs", "%s_street.json" % sub), "w"), indent=1)
