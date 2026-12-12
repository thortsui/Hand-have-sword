# 概念圖參考資料（只要做一次，結果存在 assets/models/bench/ref/，之後所有方法共用同一份）：
#   怪物／人物：裁切概念圖 → ref/<id>_concept.png；BiRefNet 去背機率圖 → ref/<id>_mask.png（0～255，評分時 >=128 當前景）
#   場景：概念圖縮成 768x432 → ref/<id>_concept.png；Depth Anything V2 Large 視差 → ref/<id>_disp.npy（384x216，float16，越大越近）
# 用法（DGX：cd ~/projects/sword-bench && docker compose --profile gpu run --rm -T gpu python tools 路徑 ...）：
#   python assets/models/bench/tools/concept_refs.py [id,id,...|all] [--force]
import os, sys, json
import numpy as np, torch
from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
REF = os.path.join(HERE, "ref")
dev = "cuda" if torch.cuda.is_available() else "cpu"
_seg = _dep = None


def seg_model():
    global _seg
    if _seg is None:
        from transformers import AutoModelForImageSegmentation
        _seg = AutoModelForImageSegmentation.from_pretrained("ZhengPeng7/BiRefNet", trust_remote_code=True).to(dev).eval().float()
    return _seg


def depth_model():
    global _dep
    if _dep is None:
        from transformers import AutoImageProcessor, AutoModelForDepthEstimation
        rid = "depth-anything/Depth-Anything-V2-Large-hf"
        _dep = (AutoImageProcessor.from_pretrained(rid), AutoModelForDepthEstimation.from_pretrained(rid).to(dev).eval())
    return _dep


def birefnet(img):
    W, H = img.size
    x = np.asarray(img.convert("RGB").resize((1024, 1024), Image.BICUBIC), np.float32) / 255.0
    x = (x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    t = torch.from_numpy(x.transpose(2, 0, 1)[None].astype(np.float32)).to(dev)
    with torch.no_grad():
        p = seg_model()(t)[-1].sigmoid()[0, 0].float().cpu().numpy()
    return Image.fromarray((p * 255).clip(0, 255).astype(np.uint8)).resize((W, H), Image.BILINEAR)


def disparity(img):
    proc, net = depth_model()
    inp = proc(images=img, return_tensors="pt", size={"height": 518, "width": 518}, do_resize=True, keep_aspect_ratio=True, ensure_multiple_of=14)
    with torch.no_grad():
        out = net(pixel_values=inp["pixel_values"].to(dev)).predicted_depth
    d = torch.nn.functional.interpolate(out[:, None], size=(216, 384), mode="bicubic", align_corners=False)[0, 0].float().cpu().numpy()
    return d


def main():
    sel = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "all"
    force = "--force" in sys.argv
    refs = json.load(open(os.path.join(HERE, "bench_refs.json"), encoding="utf8"))["entries"]
    os.makedirs(REF, exist_ok=True)
    for e in refs:
        if sel != "all" and e["id"] not in sel.split(","):
            continue
        cpath = os.path.join(REF, e["id"] + "_concept.png")
        img = Image.open(os.path.join(ROOT, e["concept"])).convert("RGB")
        if e["kind"] == "creature":
            mpath = os.path.join(REF, e["id"] + "_mask.png")
            if os.path.exists(mpath) and not force:
                continue
            if e.get("crop"):
                img = img.crop(tuple(e["crop"]))
            img.save(cpath)
            birefnet(img).save(mpath)
            print("去背", e["id"], img.size, flush=True)
        else:
            dpath = os.path.join(REF, e["id"] + "_disp.npy")
            if os.path.exists(dpath) and not force:
                continue
            img.resize((768, 432), Image.LANCZOS).save(cpath)
            np.save(dpath, disparity(img).astype(np.float16))
            print("深度", e["id"], flush=True)


if __name__ == "__main__":
    main()
