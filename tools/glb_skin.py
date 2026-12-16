# -*- coding: utf-8 -*-
"""
glb_skin.py — 純 numpy 的 glTF/GLB 讀取＋CPU 蒙皮（skin_audit.py 用；不需要 pygltflib／Blender）

讀：節點 TRS／matrix、skin（joints、inverseBindMatrices）、網格（POSITION、JOINTS_n、WEIGHTS_n、indices）、
    動畫（translation／rotation／scale；LINEAR／STEP／CUBICSPLINE）。
注意：glTF 的蒙皮網格忽略網格節點本身的變換，頂點世界座標＝Σ w·(jointWorld·IBM)·v（跟 three.js 一樣，bindMatrix＝節點世界矩陣的情況另計）。
"""
import json, struct
import numpy as np

CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT2': 4, 'MAT3': 9, 'MAT4': 16}
NORM = {5120: 127.0, 5121: 255.0, 5122: 32767.0, 5123: 65535.0}


class GLB:
    def __init__(self, path):
        self.path = path
        with open(path, 'rb') as f:
            data = f.read()
        mg, ver, ln = struct.unpack_from('<III', data, 0)
        assert mg == 0x46546C67, 'not glb'
        o = 12
        self.bin = b''
        while o < ln:
            cl, ctype = struct.unpack_from('<II', data, o)
            chunk = data[o + 8:o + 8 + cl]
            if ctype == 0x4E4F534A:
                self.j = json.loads(chunk.decode('utf8'))
            elif ctype == 0x004E4942:
                self.bin = chunk
            o += 8 + cl
        self.nodes = self.j.get('nodes', [])
        self.parent = [-1] * len(self.nodes)
        for i, n in enumerate(self.nodes):
            for c in n.get('children', []):
                self.parent[c] = i

    def acc(self, i, normalize=True):
        a = self.j['accessors'][i]
        n, k = a['count'], NC[a['type']]
        dt = CT[a['componentType']]
        if 'bufferView' in a:
            bv = self.j['bufferViews'][a['bufferView']]
            off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
            es = np.dtype(dt).itemsize * k
            stride = bv.get('byteStride', es) or es
            if stride == es:
                arr = np.frombuffer(self.bin, dt, n * k, off).reshape(n, k)
            else:
                raw = np.frombuffer(self.bin, np.uint8, stride * (n - 1) + es, off)
                arr = np.lib.stride_tricks.as_strided(raw, (n, es), (stride, 1)).copy().view(dt).reshape(n, k)
            arr = arr.astype(np.float64 if dt == np.float32 else arr.dtype)
        else:
            arr = np.zeros((n, k), np.float64 if dt == np.float32 else dt)
        if 'sparse' in a:
            sp = a['sparse']
            iv = self.j['bufferViews'][sp['indices']['bufferView']]
            idx = np.frombuffer(self.bin, CT[sp['indices']['componentType']], sp['count'], iv.get('byteOffset', 0) + sp['indices'].get('byteOffset', 0))
            vv = self.j['bufferViews'][sp['values']['bufferView']]
            val = np.frombuffer(self.bin, dt, sp['count'] * k, vv.get('byteOffset', 0) + sp['values'].get('byteOffset', 0)).reshape(-1, k)
            arr = arr.copy(); arr[idx] = val
        if normalize and a.get('normalized') and a['componentType'] in NORM:
            arr = np.maximum(arr.astype(np.float64) / NORM[a['componentType']], -1.0)
        return arr

    # ---------- 變換 ----------
    def local_rest(self, i):
        n = self.nodes[i]
        if 'matrix' in n:
            return np.array(n['matrix'], float).reshape(4, 4).T
        return trs(np.array(n.get('translation', [0, 0, 0]), float), np.array(n.get('rotation', [0, 0, 0, 1]), float), np.array(n.get('scale', [1, 1, 1]), float))

    def world(self, local):
        """local: list of 4x4 → list of world 4x4（依父子順序）"""
        W = [None] * len(self.nodes)
        def go(i):
            if W[i] is not None:
                return W[i]
            p = self.parent[i]
            W[i] = local[i] if p < 0 else go(p) @ local[i]
            return W[i]
        for i in range(len(self.nodes)):
            go(i)
        return W

    # ---------- 動畫 ----------
    def clips(self):
        out = []
        for ai, an in enumerate(self.j.get('animations', [])):
            ch = []
            t1 = 0.0
            for c in an['channels']:
                s = an['samplers'][c['sampler']]
                tgt = c['target']
                if 'node' not in tgt or tgt['path'] not in ('translation', 'rotation', 'scale'):
                    continue
                t = self.acc(s['input'])[:, 0].astype(float)
                v = self.acc(s['output']).astype(float)
                t1 = max(t1, float(t[-1]) if len(t) else 0)
                ch.append((tgt['node'], tgt['path'], t, v, s.get('interpolation', 'LINEAR')))
            out.append({'name': an.get('name', 'anim%d' % ai), 'ch': ch, 'dur': t1})
        return out

    def pose_local(self, clip, t):
        T = {}
        for node, path, ts, vs, interp in clip['ch']:
            T.setdefault(node, {})[path] = sample(ts, vs, t, interp, path)
        local = []
        for i, n in enumerate(self.nodes):
            if i in T and 'matrix' not in n:
                d = T[i]
                local.append(trs(d.get('translation', np.array(n.get('translation', [0, 0, 0]), float)),
                                 d.get('rotation', np.array(n.get('rotation', [0, 0, 0, 1]), float)),
                                 d.get('scale', np.array(n.get('scale', [1, 1, 1]), float))))
            else:
                local.append(self.local_rest(i))
        return local

    # ---------- 蒙皮網格 ----------
    def skinned_prims(self):
        """回傳 [{node, mesh, skin, prim, pos, jw:[(J,W)...], idx}]"""
        out = []
        for ni, n in enumerate(self.nodes):
            if 'mesh' not in n or 'skin' not in n:
                continue
            m = self.j['meshes'][n['mesh']]
            for pi, p in enumerate(m['primitives']):
                at = p['attributes']
                if 'JOINTS_0' not in at or 'POSITION' not in at:
                    continue
                pos = self.acc(at['POSITION']).astype(float)
                jw = []
                k = 0
                while 'JOINTS_%d' % k in at:
                    J = self.acc(at['JOINTS_%d' % k], normalize=False).astype(np.int64)
                    W = self.acc(at['WEIGHTS_%d' % k]).astype(float)
                    jw.append((J, W)); k += 1
                if 'indices' in p:
                    idx = self.acc(p['indices'], normalize=False)[:, 0].astype(np.int64)
                else:
                    idx = np.arange(len(pos))
                mode = p.get('mode', 4)
                tri = idx.reshape(-1, 3) if mode == 4 else None
                out.append({'node': ni, 'nname': n.get('name', ''), 'mesh': m.get('name', ''), 'skin': n['skin'], 'prim': pi,
                            'pos': pos, 'J': np.concatenate([a for a, _ in jw], 1), 'W': np.concatenate([b for _, b in jw], 1), 'tri': tri,
                            'mat': (self.j.get('materials', [{}])[p['material']].get('name', '') if 'material' in p else '')})
        return out

    def skin_info(self, si):
        s = self.j['skins'][si]
        joints = s['joints']
        if 'inverseBindMatrices' in s:
            ibm = self.acc(s['inverseBindMatrices']).reshape(-1, 4, 4).transpose(0, 2, 1)
        else:
            ibm = np.tile(np.eye(4), (len(joints), 1, 1))
        return joints, ibm


def quat_mat(q):
    x, y, z, w = q / (np.linalg.norm(q) or 1)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def trs(t, r, s):
    M = np.eye(4)
    M[:3, :3] = quat_mat(r) * s[None, :]
    M[:3, 3] = t
    return M


def slerp(a, b, u):
    d = float(np.dot(a, b))
    if d < 0:
        b, d = -b, -d
    if d > 0.9995:
        r = a + u * (b - a); return r / np.linalg.norm(r)
    th = np.arccos(d); s = np.sin(th)
    return (np.sin((1 - u) * th) * a + np.sin(u * th) * b) / s


def sample(ts, vs, t, interp, path):
    cub = interp == 'CUBICSPLINE'
    if cub:
        vs = vs.reshape(len(ts), 3, -1)[:, 1]   # 只取值（切線忽略，誤差小）
    if t <= ts[0]:
        return vs[0]
    if t >= ts[-1]:
        return vs[-1]
    i = int(np.searchsorted(ts, t) - 1)
    if interp == 'STEP':
        return vs[i]
    u = (t - ts[i]) / max(ts[i + 1] - ts[i], 1e-9)
    if path == 'rotation':
        return slerp(vs[i], vs[i + 1], u)
    return vs[i] * (1 - u) + vs[i + 1] * u


def skin_points(pos, J, W, mats):
    """mats: (nJ,4,4) = jointWorld·IBM。回傳蒙皮後 (n,3)。W 不正規化（跟 three.js 一樣照原值）"""
    ph = np.concatenate([pos, np.ones((len(pos), 1))], 1)
    out = np.zeros((len(pos), 3))
    Jc = np.clip(J, 0, len(mats) - 1)
    for k in range(J.shape[1]):
        w = W[:, k]
        nz = w != 0
        if not nz.any():
            continue
        M = mats[Jc[nz, k]]                      # (m,4,4)
        p = np.einsum('mij,mj->mi', M[:, :3, :], ph[nz])
        out[nz] += w[nz, None] * p
    return out
