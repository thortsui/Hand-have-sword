# 法線／凹凸貼圖實驗：Lee 上「拿答案調參」的樂觀上限（只當參考，不是正式數字）
#   正式參數是在 ICT 調整組選的；ICT 的殘差大多是低頻，所以選到的參數偏「不高通、低增益」。Lee 的細節是高頻（毛孔、皺紋），
#   這裡直接在 Lee 上掃 σh（高通）×增益，看每種照片方法「最好能到哪」。用法：python -X utf8 /fm/src/face_nrm_leesweep.py [ideal]
import os, sys, json, importlib.util
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_nrm_common as N

SWEEP = {"sfs-hf": dict(sig_h=[2.0, 4.0, 0.0], gain=[0.25, 0.5, 1.0], lam=[0.03, 0.3, 3.0]),
         "retinex-sfs": dict(sig_h=[2.0, 4.0, 0.0], gain=[0.25, 0.5, 1.0], lam=[0.3, 3.0]),
         "multi-consensus": dict(sig_h=[2.0, 4.0, 0.0], gain=[0.25, 0.5, 1.0], lam=[0.3, 3.0]),
         "freqsep": dict(sig=[0.75, 1.5, 3.0], gain=[0.05, 0.1, 0.25]),
         "featcurve": dict(gain=[0.25, 0.5, 1.0], w=[0.6, 1.0]),
         "unsharp": dict(sig=[1.0, 2.0, 4.0], gain=[-0.25, 0.1, 0.25]),
         "anat-lib": dict(gain=[0.1, 0.25, 0.5])}
def ideal():
    """診斷：把「照片」換成理想的 UV 明暗（沒有皮膚花色、沒有投影誤差，只有真值法線的 Lambert 明暗）→ 線性 SfS 能補回多少"""
    res = {}
    for h, b in (("lee", "L"), ("v01", "G"), ("v02", "G"), ("v03", "G"), ("v04", "G")):
        C = N.get_case(h, b); m = C["mask"]; B = C["B"]
        a0 = float(np.median(N.angle(B["N"], C["Ntrue"])[m]))
        for nm, L in (("三燈", N.LIGHT_PHOTO), ("單光", dict(amb=0.1, lights=[N.LIGHT_PHOTO["lights"][0]]))):
            Y = N.shade(C["Ntrue"], L)
            C2 = dict(C); C2["photo_uv"] = dict(C["photo_uv"]); C2["photo_w"] = dict(C["photo_w"])
            C2["photo_uv"]["front"] = np.repeat(Y[..., None], 3, -1); C2["photo_w"]["front"] = np.clip(B["N"][..., 1], 0, None) ** 2 * B["m"]
            o = N.shading_obs(C2, "front", 4.0)
            best = None
            for lam in (0.03, 0.3):
                H = N.sfs_solve(B, [o], C["mask_fit"], lam=lam)
                for g in (0.5, 1.0):
                    a = float(np.median(N.angle(N.normals_from_H(B, H * g), C["Ntrue"])[m]))
                    if best is None or a < best[0]: best = (a, lam, g)
            res["%s_%s_%s" % (h, b, nm)] = dict(none=a0, sfs=best[0], lam=best[1], gain=best[2])
            print("[理想明暗] %s/%s %s：無貼圖 %.2f° → SfS %.2f°（lam %g、增益 %g）" % (h, b, nm, a0, best[0], best[1], best[2]), flush=True)
    N.jsave(res, os.path.join(N.OUT, "ideal_sfs.json"))


if sys.argv[1:2] == ["ideal"]:
    ideal(); sys.exit(0)
C = N.get_case("lee", "L")
out = {}
for key, grid in SWEEP.items():
    sp = importlib.util.spec_from_file_location(key.replace("-", "_"), os.path.join(N.SRC_DIR, "face_nrm_%s.py" % key))
    md = importlib.util.module_from_spec(sp); sp.loader.exec_module(md)
    base = N.jload(os.path.join(N.method_dir(key), "params.json"))["params"]
    res = []
    for p in N.grid_list(grid):
        pp = dict(base); pp.update(p)
        H, _ = md.predict(C, pp); s = N.score(C, H)
        res.append(dict(params=p, ang_med=s["ang_med"], ang_p90=s["ang_p90"], sh2=s["sh2"]))
    best = min(res, key=lambda r: r["ang_med"])
    out[key] = dict(best=best, all=res)
    N.jsave(out[key], os.path.join(N.method_dir(key), "lee_sweep.json"))
    print("[Lee 樂觀] %-16s 最好 %.2f／%.2f°（無貼圖 %.2f）換光 %.2f%%  參數 %s" % (key, best["ang_med"], best["ang_p90"], s["ang0_med"], best["sh2"], json.dumps(best["params"])), flush=True)
N.jsave(out, os.path.join(N.OUT, "lee_sweep.json"))
