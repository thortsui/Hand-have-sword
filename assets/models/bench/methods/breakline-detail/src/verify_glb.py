# -*- coding: utf-8 -*-
# 規格檢查（一般 python）：新 GLB 跟原模型比 —— 節點名稱與階層、材質名、頂點屬性（COLOR_0 等）、三角形數 ≤ 1.5 倍、包圍盒（原點／大小）。
#   python verify_glb.py <原模型> <新.glb>   → 印一行 JSON（ok=true/false 與原因）
import sys, json, struct, os
import numpy as np


def load(p):
    if p.endswith(".gltf"):
        j = json.load(open(p, encoding="utf8")); base = os.path.dirname(p)
        bufs = [open(os.path.join(base, b["uri"]), "rb").read() for b in j["buffers"]]
    else:
        b = open(p, "rb").read(); n = struct.unpack("<I", b[12:16])[0]; j = json.loads(b[20:20 + n])
        off = 20 + n; n2 = struct.unpack("<I", b[off:off + 4])[0]; bufs = [b[off + 8:off + 8 + n2]]
    return j, bufs


def acc(j, bufs, i):
    a = j["accessors"][i]; bv = j["bufferViews"][a["bufferView"]]
    nc = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
    dt = {5126: np.float32, 5123: np.uint16, 5125: np.uint32, 5121: np.uint8}[a["componentType"]]
    st = bv.get("byteStride", 0); o = bv.get("byteOffset", 0) + a.get("byteOffset", 0); buf = bufs[bv["buffer"]]
    isz = np.dtype(dt).itemsize * nc
    if st and st != isz:
        raw = np.frombuffer(buf, np.uint8, a["count"] * st, o).reshape(-1, st)[:, :isz].copy()
        return raw.view(dt).reshape(-1, nc)
    return np.frombuffer(buf, dt, a["count"] * nc, o).reshape(-1, nc)


def summary(p):
    j, bufs = load(p)
    names = {}
    def walk(ni, parent):
        nd = j["nodes"][ni]; names[nd.get("name", "?")] = parent
        for c in nd.get("children", []): walk(c, nd.get("name", "?"))
    for sc in j.get("scenes", []):
        for r in sc["nodes"]: walk(r, None)
    tris = 0; attrs = set(); mats = set(m.get("name") for m in j.get("materials", []))
    # 世界座標包圍盒
    def mat_of(nd):
        M = np.eye(4)
        if "matrix" in nd: return np.array(nd["matrix"]).reshape(4, 4).T
        T = np.eye(4); T[:3, 3] = nd.get("translation", [0, 0, 0])
        x, y, z, w = nd.get("rotation", [0, 0, 0, 1])
        R = np.eye(4); R[:3, :3] = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
        S = np.diag(list(nd.get("scale", [1, 1, 1])) + [1]); return T @ R @ S
    pts = []
    def walk2(ni, M):
        nd = j["nodes"][ni]; M2 = M @ mat_of(nd)
        if "mesh" in nd:
            for pr in j["meshes"][nd["mesh"]]["primitives"]:
                nonlocal tris
                attrs.update(pr["attributes"].keys())
                P = acc(j, bufs, pr["attributes"]["POSITION"]).astype(float)
                pts.append(P @ M2[:3, :3].T + M2[:3, 3])
                tris += (j["accessors"][pr["indices"]]["count"] if "indices" in pr else len(P)) // 3
        for c in nd.get("children", []): walk2(c, M2)
    for sc in j.get("scenes", []):
        for r in sc["nodes"]: walk2(r, np.eye(4))
    P = np.concatenate(pts); return dict(names=names, tris=tris, attrs=attrs, mats=mats, bmin=P.min(0), bmax=P.max(0))


if __name__ == "__main__":
    A, Bn = summary(sys.argv[1]), summary(sys.argv[2]); why = []
    if A["names"] != Bn["names"]:
        miss = set(A["names"]) - set(Bn["names"]); extra = set(Bn["names"]) - set(A["names"])
        diffp = [k for k in A["names"] if k in Bn["names"] and A["names"][k] != Bn["names"][k]]
        why.append("節點不同：少 %s 多 %s 父節點變 %s" % (sorted(miss)[:5], sorted(extra)[:5], diffp[:5]))
    if A["mats"] != Bn["mats"]: why.append("材質名不同 %s / %s" % (sorted(A["mats"] - Bn["mats"]), sorted(Bn["mats"] - A["mats"])))
    if not A["attrs"] <= Bn["attrs"]: why.append("少了頂點屬性 %s" % sorted(A["attrs"] - Bn["attrs"]))
    r = Bn["tris"] / max(1, A["tris"])
    if r > 1.5: why.append("三角形 %.2f 倍" % r)
    size = np.linalg.norm(A["bmax"] - A["bmin"]); bd = float(max(np.abs(A["bmin"] - Bn["bmin"]).max(), np.abs(A["bmax"] - Bn["bmax"]).max()) / size)
    if bd > 0.02: why.append("包圍盒變了 %.1f%%" % (bd * 100))
    print(json.dumps(dict(ok=not why, why=why, tris0=A["tris"], tris1=Bn["tris"], ratio=round(r, 3), bbox_dev_pct=round(bd * 100, 2)), ensure_ascii=False))
