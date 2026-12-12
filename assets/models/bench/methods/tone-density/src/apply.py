# -*- coding: utf-8 -*-
# 把調色參數（tone_opt.py 的 json）＋密度（density.py 的 json）套到原本的 glTF，輸出單一 .glb。
#   - 有底色貼圖的材質：另存一張調過色的貼圖（線性空間：增益 → 繞亮度調飽和度），材質改指向新貼圖；法線、ORM 貼圖不動。
#   - 沒有貼圖的材質：改 baseColorFactor（截在 0～1）。
#   - 密度：新增節點，指向同一個 mesh（實例化），名字＝原名 + "_td01"…，原本的節點、材質名、順序全部不動。
# 用法：python apply.py <原模型> <輸出.glb> [--tone x_tone.json] [--density x_density.json]
import os, sys, json, io, math
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import gltfio
from tone_opt import grade, lin, srgb


def qmul(a, b):
    x1, y1, z1, w1 = a; x2, y2, z2, w2 = b
    return [w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2, w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2]


def main():
    a = sys.argv[1:]; src, out = a[0], a[1]
    tone = json.load(open(a[a.index("--tone") + 1], encoding="utf8")) if "--tone" in a else None
    dens = json.load(open(a[a.index("--density") + 1], encoding="utf8")) if "--density" in a else None
    J, imgs, BIN = gltfio.load(src); log = []
    if tone:
        for m in J["materials"]:
            p = tone["params"].get(m.get("name"))
            if not p: continue
            P = np.array([p["v"], p["t"], p["q"], p["s"]]); pbr = m.setdefault("pbrMetallicRoughness", {})
            if "baseColorTexture" in pbr:
                ti = pbr["baseColorTexture"]["index"]; tex = J["textures"][ti]; by, mime = imgs[tex["source"]]
                im = Image.open(io.BytesIO(by)); mode = im.mode; rgb = np.asarray(im.convert("RGB"), float)
                g = srgb(grade(lin(rgb), P)).round().clip(0, 255).astype(np.uint8); o = Image.fromarray(g)
                if mode == "RGBA": o.putalpha(im.getchannel("A"))
                bio = io.BytesIO()
                if mime == "image/png": o.save(bio, "PNG", optimize=True)
                else: o.save(bio, "JPEG", quality=92)
                J["images"].append(dict(name=(J["images"][tex["source"]].get("name") or "img") + "_td_" + m["name"])); imgs.append((bio.getvalue(), mime))
                nt = dict(tex); nt["source"] = len(J["images"]) - 1; J["textures"].append(nt); pbr["baseColorTexture"]["index"] = len(J["textures"]) - 1
                log.append("貼圖 %s" % m["name"])
            else:
                f = pbr.get("baseColorFactor", [1, 1, 1, 1]); c = grade(np.array(f[:3], float), P)
                pbr["baseColorFactor"] = [float(x) for x in np.clip(c, 0, 1)] + [f[3]]; log.append("底色 %s" % m["name"])
    if dens:
        byname = {n.get("name"): i for i, n in enumerate(J["nodes"])}; scn = J["scenes"][J.get("scene", 0)]["nodes"]; cnt = {}
        for p in dens["placed"]:
            sn = J["nodes"][byname[p["src"]]]; cnt[p["src"]] = cnt.get(p["src"], 0) + 1
            th = p["rotz"]; q = qmul([0, math.sin(th / 2), 0, math.cos(th / 2)], sn.get("rotation", [0, 0, 0, 1]))
            nn = dict(name="%s_td%02d" % (p["src"], cnt[p["src"]]), mesh=sn["mesh"], translation=[p["x"], p["z"], -p["y"]], rotation=q,
                      scale=[s * p["s"] for s in sn.get("scale", [1, 1, 1])])
            J["nodes"].append(nn); scn.append(len(J["nodes"]) - 1)
        log.append("密度：新增 %d 個節點" % len(dens["placed"]))
    gltfio.save_glb(J, imgs, BIN, out); print(out, "；".join(log), "%.1f MB" % (os.path.getsize(out) / 2**20))


if __name__ == "__main__": main()
