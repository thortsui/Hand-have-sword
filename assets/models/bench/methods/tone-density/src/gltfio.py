# -*- coding: utf-8 -*-
# 讀 .gltf/.glb → (json, 圖片位元組清單, bin)；寫回成單一 .glb（全部圖片內嵌）。不經過 Blender，所以材質名、物件名、骨架、節點順序完全不動。
import json, struct, os, io


def load(path):
    path = os.path.abspath(path); d = os.path.dirname(path)
    if path.lower().endswith(".glb"):
        b = open(path, "rb").read(); off = 12; J = None; BIN = b""
        while off < len(b):
            ln, ty = struct.unpack("<II", b[off:off + 8]); ch = b[off + 8:off + 8 + ln]
            if ty == 0x4E4F534A: J = json.loads(ch.decode("utf8"))
            elif ty == 0x004E4942: BIN = ch
            off += 8 + ln
    else:
        J = json.load(open(path, encoding="utf8")); BIN = open(os.path.join(d, J["buffers"][0]["uri"]), "rb").read()
    imgs = []
    for im in J.get("images", []):
        if "uri" in im: imgs.append((open(os.path.join(d, im["uri"]), "rb").read(), im.get("mimeType") or ("image/png" if im["uri"].lower().endswith(".png") else "image/jpeg")))
        else:
            bv = J["bufferViews"][im["bufferView"]]; o = bv.get("byteOffset", 0); imgs.append((BIN[o:o + bv["byteLength"]], im.get("mimeType", "image/png")))
    return J, imgs, BIN


def save_glb(J, imgs, BIN, out):
    """imgs：每個 image 的 (bytes, mime)。圖片的 bufferView 全部重建（原 BIN 裡的舊圖片資料留著不用也沒關係，但會變大 → 只保留幾何用的 bufferView）。"""
    J = json.loads(json.dumps(J))
    img_bv = set(im["bufferView"] for im in J.get("images", []) if "bufferView" in im)
    # 重新排幾何 bufferView：舊的圖片 bufferView 丟掉，索引重編
    keep = [i for i in range(len(J.get("bufferViews", []))) if i not in img_bv]
    remap = {}; data = io.BytesIO(); nbv = []
    for i in keep:
        bv = dict(J["bufferViews"][i]); o = bv.get("byteOffset", 0); chunk = BIN[o:o + bv["byteLength"]]
        while data.tell() % 4: data.write(b"\0")
        bv["byteOffset"] = data.tell(); bv["buffer"] = 0; data.write(chunk); remap[i] = len(nbv); nbv.append(bv)
    for a in J.get("accessors", []):
        if "bufferView" in a: a["bufferView"] = remap[a["bufferView"]]
        sp = a.get("sparse")
        if sp: sp["indices"]["bufferView"] = remap[sp["indices"]["bufferView"]]; sp["values"]["bufferView"] = remap[sp["values"]["bufferView"]]
    for k, (by, mime) in enumerate(imgs):
        while data.tell() % 4: data.write(b"\0")
        nbv.append(dict(buffer=0, byteOffset=data.tell(), byteLength=len(by))); data.write(by)
        im = J["images"][k]; im.pop("uri", None); im["bufferView"] = len(nbv) - 1; im["mimeType"] = mime
    while data.tell() % 4: data.write(b"\0")
    J["bufferViews"] = nbv; J["buffers"] = [dict(byteLength=data.tell())]
    js = json.dumps(J, ensure_ascii=False, separators=(",", ":")).encode("utf8")
    while len(js) % 4: js += b" "
    bb = data.getvalue()
    with open(out, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(bb)))
        f.write(struct.pack("<II", len(js), 0x4E4F534A)); f.write(js)
        f.write(struct.pack("<II", len(bb), 0x004E4942)); f.write(bb)
