# -*- coding: utf-8 -*-
# 最小的 glTF／GLB 讀寫：只就地改 POSITION／NORMAL／TANGENT 的數值，其他（拓樸、UV、材質、節點、名字）一個位元組都不動。
# .gltf（外部 .bin＋貼圖檔）會打包成單一 .glb（貼圖嵌進同一個 buffer）。
import json, struct, os, mimetypes
import numpy as np

CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


class Gltf:
    def __init__(self, path):
        self.path = path; d = os.path.dirname(path)
        if path.lower().endswith(".glb"):
            b = open(path, "rb").read(); n = struct.unpack("<I", b[12:16])[0]
            self.j = json.loads(b[20:20 + n].decode("utf8")); o = 20 + n
            bl = struct.unpack("<I", b[o:o + 4])[0]; self.bin = bytearray(b[o + 8:o + 8 + bl])
        else:
            self.j = json.load(open(path, encoding="utf8"))
            assert len(self.j["buffers"]) == 1, "只支援單一 buffer"
            self.bin = bytearray(open(os.path.join(d, self.j["buffers"][0]["uri"]), "rb").read())
            # 貼圖嵌進 buffer
            for im in self.j.get("images", []):
                if "uri" in im:
                    data = open(os.path.join(d, im["uri"]), "rb").read()
                    while len(self.bin) % 4: self.bin.append(0)
                    self.j["bufferViews"].append(dict(buffer=0, byteOffset=len(self.bin), byteLength=len(data)))
                    self.bin += data
                    im["mimeType"] = im.get("mimeType") or mimetypes.guess_type(im["uri"])[0] or "image/png"
                    im["bufferView"] = len(self.j["bufferViews"]) - 1; del im["uri"]
            self.j["buffers"][0].pop("uri", None)
        self.j["buffers"][0]["byteLength"] = len(self.bin)

    def _view(self, ai):
        a = self.j["accessors"][ai]; assert "sparse" not in a, "不支援 sparse accessor"
        bv = self.j["bufferViews"][a["bufferView"]]; dt = np.dtype(CT[a["componentType"]]); nc = NC[a["type"]]
        stride = bv.get("byteStride") or dt.itemsize * nc
        off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        return a, dt, nc, stride, off

    def read(self, ai):
        a, dt, nc, stride, off = self._view(ai); n = a["count"]
        raw = np.frombuffer(self.bin, np.uint8, count=stride * (n - 1) + dt.itemsize * nc, offset=off)
        out = np.lib.stride_tricks.as_strided(raw, shape=(n, nc * dt.itemsize), strides=(stride, 1)).copy()
        return out.view(dt).reshape(n, nc).astype(np.float64 if dt == np.float32 else dt)

    def write(self, ai, arr):
        a, dt, nc, stride, off = self._view(ai); assert dt == np.float32
        arr = np.asarray(arr, np.float32).reshape(a["count"], nc)
        for i in range(a["count"]):
            o = off + i * stride; self.bin[o:o + 4 * nc] = arr[i].tobytes()
        if a["type"] == "VEC3" and "min" in a:
            a["min"] = arr.min(0).tolist(); a["max"] = arr.max(0).tolist()

    def node_world(self):
        """回傳 {node_index: 4x4 世界矩陣（glTF 座標）}。"""
        def local(n):
            if "matrix" in n: return np.array(n["matrix"], float).reshape(4, 4).T
            T = np.eye(4); T[:3, 3] = n.get("translation", [0, 0, 0])
            x, y, z, w = n.get("rotation", [0, 0, 0, 1])
            R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                          [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                          [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
            S = np.diag(n.get("scale", [1, 1, 1]))
            M = np.eye(4); M[:3, :3] = R @ S; return T @ M
        out = {}
        def walk(i, P):
            M = P @ local(self.j["nodes"][i]); out[i] = M
            for c in self.j["nodes"][i].get("children", []): walk(c, M)
        sc = self.j["scenes"][self.j.get("scene", 0)]
        for r in sc["nodes"]: walk(r, np.eye(4))
        return out

    def save_glb(self, path):
        self.j["buffers"][0]["byteLength"] = len(self.bin)
        js =json.dumps(self.j, ensure_ascii=False, separators=(",", ":")).encode("utf8")
        js += b" " * ((4 - len(js) % 4) % 4)
        bn = bytes(self.bin) + b"\0" * ((4 - len(self.bin) % 4) % 4)
        self.j["buffers"][0]["byteLength"] = len(self.bin)
        total = 12 + 8 + len(js) + 8 + len(bn)
        with open(path, "wb") as f:
            f.write(struct.pack("<III", 0x46546C67, 2, total))
            f.write(struct.pack("<II", len(js), 0x4E4F534A)); f.write(js)
            f.write(struct.pack("<II", len(bn), 0x004E4942)); f.write(bn)
