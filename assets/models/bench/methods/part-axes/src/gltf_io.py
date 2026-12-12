# 讀寫 glTF/GLB（純 Python＋numpy），只改 POSITION／NORMAL 的數值，其餘（骨架、動畫、名稱、材質）原封不動
import json, struct, os, numpy as np
CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

class G:
    def __init__(s, path):
        s.path = path; s.dir = os.path.dirname(path)
        if path.lower().endswith(".glb"):
            b = open(path, "rb").read(); n = struct.unpack("<I", b[12:16])[0]
            s.j = json.loads(b[20:20 + n]); o = 20 + n
            bl = struct.unpack("<I", b[o:o + 4])[0]; s.bins = [bytearray(b[o + 8:o + 8 + bl])]; s.glb = True
        else:
            s.j = json.load(open(path, encoding="utf8")); s.glb = False
            s.bins = [bytearray(open(os.path.join(s.dir, bf["uri"]), "rb").read()) for bf in s.j["buffers"]]
    def acc(s, i):
        a = s.j["accessors"][i]; bv = s.j["bufferViews"][a["bufferView"]]; dt = CT[a["componentType"]]; nc = NC[a["type"]]
        off = bv.get("byteOffset", 0) + a.get("byteOffset", 0); st = bv.get("byteStride", 0); isz = np.dtype(dt).itemsize * nc
        buf = s.bins[bv["buffer"]]
        if st and st != isz:
            raw = np.frombuffer(bytes(buf[off:off + st * a["count"]]), np.uint8).reshape(a["count"], st)[:, :isz]
            arr = np.frombuffer(raw.tobytes(), dt).reshape(a["count"], nc)
        else:
            arr = np.frombuffer(bytes(buf[off:off + isz * a["count"]]), dt).reshape(a["count"], nc)
        if a.get("normalized") and dt != np.float32: arr = arr.astype(np.float32) / np.iinfo(dt).max
        return arr.copy()
    def put(s, i, arr):
        a = s.j["accessors"][i]; bv = s.j["bufferViews"][a["bufferView"]]; assert a["componentType"] == 5126
        nc = NC[a["type"]]; off = bv.get("byteOffset", 0) + a.get("byteOffset", 0); st = bv.get("byteStride", 0) or 4 * nc
        arr = np.asarray(arr, np.float32).reshape(a["count"], nc); buf = s.bins[bv["buffer"]]
        for k in range(a["count"]): buf[off + k * st: off + k * st + 4 * nc] = arr[k].tobytes()
        if "min" in a: a["min"] = [float(v) for v in arr.min(0)]; a["max"] = [float(v) for v in arr.max(0)]
    def save(s, out):
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        if out.lower().endswith(".glb"):
            assert len(s.bins) == 1, "多 buffer 的 gltf 不能直接存 glb"
            js = json.dumps(s.j, ensure_ascii=False, separators=(",", ":")).encode("utf8"); js += b" " * ((4 - len(js) % 4) % 4)
            bn = bytes(s.bins[0]); bn += b"\0" * ((4 - len(bn) % 4) % 4)
            j2 = dict(s.j); 
            tot = 12 + 8 + len(js) + 8 + len(bn)
            with open(out, "wb") as f:
                f.write(struct.pack("<III", 0x46546C67, 2, tot)); f.write(struct.pack("<II", len(js), 0x4E4F534A)); f.write(js)
                f.write(struct.pack("<II", len(bn), 0x004E4942)); f.write(bn)
        else:
            raise NotImplementedError
