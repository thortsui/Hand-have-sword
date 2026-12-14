# -*- coding: utf-8 -*-
"""
把 SolidCraft 肩甲（Blender 做好的遊戲網格）換進 13 守衛，存成「候選檔」——不覆蓋正式檔（2026-12-14）

輸入：
  assets/models/chars/13-guard.glb、13-guard_m.glb          （底：c2fh 臉＋布料版，使用者已核准）
  out/guard13_pauldron_l_game_hi.glb、_game_lo.glb         （pauldron_game_blender.py 在 Blender 做的；無骨架）
輸出：
  assets/models/chars/13-guard_scpauldron.glb   （桌機：高畫質肩甲 872 面／邊）
  assets/models/chars/13-guard_scpauldron_m.glb （手機：低畫質肩甲 324 面／邊）

做法（GLB 手術，其他網格、材質、骨架、動畫的位元組完全不動）：
  1. 讀新肩甲：依材質分成 鋼（M_steel.001）／黃銅（M_brass.001）兩個 primitive。
  2. 權重：每個新頂點找舊肩甲（同一邊、同一個 glb）表面上最近的三角形，用重心座標內插舊權重
     （舊的 JOINTS 已經是這個 skin 的關節編號，直接沿用），取前 4 大再正規化。
  3. 右肩甲：左肩甲 x 取負（法線 x 取負、三角形繞序反過來），權重從舊右肩甲抄。
  4. 把 guard13_pauldron_l／_r 兩個 mesh 的 primitives 換成新的（新的 accessor／bufferView 加在 BIN 後面；
     舊的 accessor 留著沒人用，glTF 合法，多約 30 KB）。
用法：
    C:/Users/ethan/Tools/solidcraft/venv/Scripts/python.exe -I -X utf8 make_guard_candidate.py
"""
import json
import os
import struct

import numpy as np
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
CHARS = os.path.join(ROOT, "assets", "models", "chars")
JOBS = [("13-guard.glb", "guard13_pauldron_l_game_hi.glb", "13-guard_scpauldron.glb"),
        ("13-guard_m.glb", "guard13_pauldron_l_game_lo.glb", "13-guard_scpauldron_m.glb")]
CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


class Glb:
    def __init__(self, path):
        b = open(path, "rb").read()
        n = struct.unpack("<I", b[12:16])[0]
        self.j = json.loads(b[20:20 + n])
        o = 20 + n
        bl = struct.unpack("<I", b[o:o + 4])[0]
        self.bin = bytearray(b[o + 8:o + 8 + bl])

    def acc(self, i):
        a = self.j["accessors"][i]
        bv = self.j["bufferViews"][a["bufferView"]]
        dt = CT[a["componentType"]]
        nc = NC[a["type"]]
        off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        stride = bv.get("byteStride", 0)
        if stride and stride != nc * np.dtype(dt).itemsize:
            raw = np.frombuffer(bytes(self.bin), np.uint8)
            rows = [np.frombuffer(raw[off + k * stride: off + k * stride + nc * np.dtype(dt).itemsize].tobytes(), dt)
                    for k in range(a["count"])]
            return np.array(rows).reshape(a["count"], nc) if nc > 1 else np.array(rows).reshape(-1)
        arr = np.frombuffer(bytes(self.bin[off:off + a["count"] * nc * np.dtype(dt).itemsize]), dt)
        return arr.reshape(a["count"], nc) if nc > 1 else arr

    def add(self, arr, ctype, typ, target, minmax=False):
        """把 arr 加到 BIN 最後（4 位元組對齊），回傳新 accessor 編號。"""
        while len(self.bin) % 4:
            self.bin.append(0)
        data = np.ascontiguousarray(arr.astype(CT[ctype])).tobytes()
        bv = {"buffer": 0, "byteOffset": len(self.bin), "byteLength": len(data), "target": target}
        self.bin += data
        self.j["bufferViews"].append(bv)
        a = {"bufferView": len(self.j["bufferViews"]) - 1, "componentType": ctype,
             "count": int(arr.shape[0]), "type": typ}
        if minmax:
            a["min"] = arr.min(0).astype(float).tolist()
            a["max"] = arr.max(0).astype(float).tolist()
        self.j["accessors"].append(a)
        return len(self.j["accessors"]) - 1

    def save(self, path):
        while len(self.bin) % 4:
            self.bin.append(0)
        self.j["buffers"][0]["byteLength"] = len(self.bin)
        js = json.dumps(self.j, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        js += b" " * ((4 - len(js) % 4) % 4)
        out = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(self.bin))
        out += struct.pack("<II", len(js), 0x4E4F534A) + js
        out += struct.pack("<II", len(self.bin), 0x004E4942) + bytes(self.bin)
        open(path, "wb").write(out)


def mesh_index(g, name):
    return next(i for i, m in enumerate(g.j["meshes"]) if m["name"] == name)


def mat_index(g, name):
    return next(i for i, m in enumerate(g.j["materials"]) if m["name"] == name)


def old_piece(g, mesh_name):
    """舊肩甲：所有 primitive 合起來的 頂點、三角形、JOINTS、WEIGHTS。"""
    V, F, J, W = [], [], [], []
    off = 0
    for p in g.j["meshes"][mesh_index(g, mesh_name)]["primitives"]:
        a = p["attributes"]
        v = g.acc(a["POSITION"]).astype(float)
        V.append(v)
        F.append(g.acc(p["indices"]).reshape(-1, 3).astype(int) + off)
        J.append(g.acc(a["JOINTS_0"]).astype(int))
        W.append(g.acc(a["WEIGHTS_0"]).astype(float))
        off += len(v)
    return np.vstack(V), np.vstack(F), np.vstack(J), np.vstack(W)


def transfer_weights(Vn, Vo, Fo, Jo, Wo, n_joints):
    """新頂點 → 舊表面最近點的重心座標內插權重（稠密），取前 4 大。"""
    dense = np.zeros((len(Vo), n_joints))
    for k in range(4):
        np.add.at(dense, (np.arange(len(Vo)), Jo[:, k]), Wo[:, k])
    m = trimesh.Trimesh(Vo, Fo, process=False)
    pts, dist, tri = trimesh.proximity.closest_point(m, Vn)
    bary = trimesh.triangles.points_to_barycentric(m.triangles[tri], pts)
    w = np.einsum("ij,ijk->ik", np.clip(bary, 0, 1), dense[Fo[tri]])
    idx = np.argsort(-w, axis=1)[:, :4]
    top = np.take_along_axis(w, idx, 1)
    top = np.where(top < 1e-4, 0, top)
    top /= top.sum(1, keepdims=True)
    return idx.astype(np.uint8), top.astype(np.float32), dist


def new_parts(path):
    """Blender 匯出的新肩甲 → {材質名: (V, N, UV, F)}（glTF 座標＝遊戲座標）。"""
    g = Glb(path)
    out = {}
    for node in g.j["nodes"]:
        if "mesh" not in node:
            continue
        assert not any(k in node for k in ("matrix", "rotation", "translation", "scale")) or \
            node.get("translation", [0, 0, 0]) == [0, 0, 0], "新肩甲節點有變換"
        for p in g.j["meshes"][node["mesh"]]["primitives"]:
            a = p["attributes"]
            # Blender 用 PLACEHOLDER 匯出不寫材質 → 用節點名分：pauldron_*_rivets＝黃銅，其他＝鋼
            mat = "M_brass.001" if node["name"].endswith("_rivets") else "M_steel.001"
            out[mat] = (g.acc(a["POSITION"]).astype(float), g.acc(a["NORMAL"]).astype(float),
                        g.acc(a["TEXCOORD_0"]).astype(float), g.acc(p["indices"]).reshape(-1, 3).astype(int))
    return out


def build(base, new_glb, out_name):
    g = Glb(os.path.join(CHARS, base))
    parts = new_parts(os.path.join(HERE, "out", new_glb))
    n_joints = len(g.j["skins"][0]["joints"])
    report = {}
    for side in ("l", "r"):
        mname = f"guard13_pauldron_{side}"
        Vo, Fo, Jo, Wo = old_piece(g, mname)
        prims = []
        for mat in ("M_steel.001", "M_brass.001"):
            V, N, UV, F = parts[mat]
            if side == "r":                       # 鏡像：x 取負、繞序反過來
                V = V * [-1, 1, 1]
                N = N * [-1, 1, 1]
                F = F[:, ::-1]
            J, W, dist = transfer_weights(V, Vo, Fo, Jo, Wo, n_joints)
            attrs = {
                "POSITION": g.add(V.astype(np.float32), 5126, "VEC3", 34962, minmax=True),
                "NORMAL": g.add(N.astype(np.float32), 5126, "VEC3", 34962),
                "TEXCOORD_0": g.add(UV.astype(np.float32), 5126, "VEC2", 34962),
                "JOINTS_0": g.add(J, 5121, "VEC4", 34962),
                "WEIGHTS_0": g.add(W, 5126, "VEC4", 34962),
            }
            ind = g.add(F.reshape(-1).astype(np.uint16), 5123, "SCALAR", 34963)
            prims.append({"attributes": attrs, "indices": ind, "material": mat_index(g, mat)})
            report[f"{side}:{mat}"] = dict(tris=len(F), verts=len(V), weight_src_dist_mm_max=round(float(dist.max()) * 1000, 1),
                                           joints=sorted({g.j["nodes"][g.j["skins"][0]["joints"][int(k)]]["name"]
                                                          for k in np.unique(J[W > 0.01])}))
        g.j["meshes"][mesh_index(g, mname)]["primitives"] = prims
    dst = os.path.join(CHARS, out_name)
    g.save(dst)
    return dst, report


def tuck_under(path, out_path=None, clear=0.002, sigma=0.02, max_push=0.012, max_total=0.012, iters=4, n_anim=6,
               pieces=("guard13_pauldron_l", "guard13_pauldron_r"), cloth=r"guard13_gambeson"):
    """局部內收：動畫裡肩甲底下的 gambeson 會頂出肩甲內面（手機版 lean_out 最明顯，穿在上面兩片的後端）。
    把「靜止＋每段動畫抽 n_anim 格」裡被肩甲碰到的 gambeson 頂點，沿靜止法線往內收 (clear − d)，
    用空間高斯（sigma 2 cm）擴散成平滑的凹陷，左右鏡像取大（左右對稱），每輪上限 max_push；重複 iters 次。
    累計位移上限 max_total（1.2 cm，約一層 gambeson 的厚度）：沒上限時 4 輪累計到 2.1／2.9 cm，凹太深，肩甲沒蓋到的角度會看到。
    只改 gambeson 的 POSITION（法線不動：位移是幾 mm）；肩甲不動。armor_fit 的量法（Surface.signed）。"""
    import sys
    from scipy.spatial import cKDTree
    sys.path.insert(0, os.path.dirname(HERE))
    import armor_fit as A
    R = A.load_rules()
    out_path = out_path or path
    log = []
    orig = None
    for it in range(iters):
        ctx = A.Ctx("13-guard", R, path if it == 0 else out_path)
        m = ctx.m
        cl = [p for p in ctx.under if p.node_name == cloth]
        if orig is None:
            orig = {p.id: p.P.copy() for p in cl}
        P0, _ = m.posed()
        frames = [("rest", P0)] + A.anim_frames(ctx, n_anim)
        need = {p.id: np.zeros(len(p.P)) for p in cl}
        hits = 0
        for nm, P in frames:
            CV = np.vstack([P[p.id] for p in cl])
            off = np.cumsum([0] + [len(p.P) for p in cl])
            tree = cKDTree(CV)
            S = ctx.surfaces(P)
            for pc in ctx.pieces:
                if pc["name"] not in pieces:
                    continue
                for p, t in pc["prims"]:
                    if t != "plate":
                        continue
                    d, q, n = S["under"].signed(P[p.id])
                    bad = (d < clear) & (np.abs(d) < ctx.tol["skin_far"])
                    if not bad.any():
                        continue
                    hits += int(bad.sum())
                    for qq, dd in zip(q[bad], d[bad]):
                        ii = tree.query_ball_point(qq, 3 * sigma)
                        if not ii:
                            continue
                        ii = np.array(ii)
                        g = np.exp(-np.sum((CV[ii] - qq) ** 2, 1) / (2 * sigma ** 2)) * (clear - dd)
                        for k, p2 in enumerate(cl):
                            sel = (ii >= off[k]) & (ii < off[k + 1])
                            idx = ii[sel] - off[k]
                            need[p2.id][idx] = np.maximum(need[p2.id][idx], g[sel])
        if hits == 0:
            log.append(f"第 {it + 1} 輪：沒有碰到，停")
            break
        # 左右對稱：鏡像點取大
        for p in cl:
            mi = A.mirror_match(p.P, p.P)
            ok = mi >= 0
            need[p.id][ok] = np.maximum(need[p.id][ok], need[p.id][mi[ok]])
        tot = 0.0
        for p in cl:
            nv = np.clip(need[p.id], 0, max_push)
            Nn = p.N / np.maximum(np.linalg.norm(p.N, axis=1, keepdims=True), 1e-12)
            newP = p.P - Nn * nv[:, None]
            dv = newP - orig[p.id]
            L = np.linalg.norm(dv, axis=1)
            sc = np.where(L > max_total, max_total / np.maximum(L, 1e-12), 1.0)
            newP = orig[p.id] + dv * sc[:, None]
            m.g.set_acc(p.pos_acc, newP)
            tot = max(tot, float(np.linalg.norm(newP - orig[p.id], axis=1).max()))
        m.g.save(out_path)
        log.append(f"第 {it + 1} 輪：碰到 {hits} 個肩甲頂點（所有格），gambeson 累計最多內收 {tot * 1000:.1f} mm，"
                   f"動到 {sum(int((need[p.id] > 1e-4).sum()) for p in cl)} 個頂點")
    return log


if __name__ == "__main__":
    for base, new, out in JOBS:
        dst, rep = build(base, new, out)
        print(os.path.relpath(dst, ROOT), os.path.getsize(dst))
        for k, v in rep.items():
            print("  ", k, v)
        # 動畫裡 gambeson 頂出肩甲（lean_out 右肩最明顯）→ 局部內收（見 SOLIDCRAFT_TRIAL.md 10.3）
        for line in tuck_under(dst):
            print("  內收", line)
