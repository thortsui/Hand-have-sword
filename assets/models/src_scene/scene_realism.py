# -*- coding: utf-8 -*-
"""
scene_realism.py —— 場景寫實度「檢查＋修正輔助」通用工具（任何 glb 場景都能用；商店街是第一個用例）

【用途】
  2026-12-14 五位審查員把商店街（assets/models/street/street.glb）對照現實逐項比過（docs/experiments/scene_review/*.md）：
  懸空、埋太深、貼圖拉伸、轉角貼圖接不上、整塊假裝多片板、只有兩個面的板、木板彎、缺倒角、比例（門、台階、招牌、遮雨棚、
  座高、桌高、層板）、缺鉸鏈／托架、背景太花搶重點、同一張貼圖被不同功能共用、轉折處沒收邊、長條石材沒分塊、石塊尺寸不對……
  這支工具把那些檢查寫成規則（scene_realism_rules.json：每條門檻、現實來源、嚴重度、修法），之後建任何場景都先跑 audit，
  再用 realism_lib.py 的構件函式在產生程式裡修，修完再 audit 比分數。

【子指令】（專案根目錄執行；需要 numpy、scipy、Pillow；不用 Blender）
  python assets/models/src_scene/scene_realism.py audit <場景.glb | parts.json> [--sem 語意.json] [--anchors anchors.json]
         [--rules 規則.json] [--out 報告前綴] [--skip R01,R16] [--fast]
      → <前綴>.md（中文報告：依嚴重度、每條規則的數字、前 N 個問題的位置、分數）＋ <前綴>.json
      glb 沒給 --sem 時自動找同資料夾的 <名稱>.semantic.json（產生程式 realism_lib.SEM 寫的）。
  python assets/models/src_scene/scene_realism.py dump <產生程式.py> <parts.json>
      → 不開 Blender：用 stub/ 的 mathutils 替身重跑產生程式的 build_all()，每次 add() 記成一個零件（世界座標、材質、UV）。
        給 audit 快速迭代用（幾秒～十幾秒；真的匯出要 Blender）。
  python assets/models/src_scene/scene_realism.py finalize <in.glb> <out.glb> [--alpha 材質,...] [--double 材質,...]
         [--quantize] [--drop-small 0.06] [--drop-mats grass,grass_dry] [--keep-small-mats gilt,iron]
      → 匯出後處理：alpha 材質設 alphaMode=MASK、雙面；--quantize＝KHR_mesh_quantization（三.js 原生支援，不用解碼器）：
        位置 int16（每個網格一個反量化子節點）、法線 int8、UV int16＋KHR_texture_transform → 每頂點 32 → 16 bytes；
        --drop-small＝刪掉外框對角線小於 N 公尺的小零件（給「中」畫質用）；
        --flat＝整個 primitive 都是平面著色時不存法線、合併頂點（three.js 沒有 NORMAL 會自動 flatShading，畫面相同）。
  python assets/models/src_scene/scene_realism.py lowfi <in.glb> <out.glb> [--drop-small 0.08] [--quantize]
      → 低畫質版：不要貼圖，每個材質一個代表色（貼圖平均色 × 色調）＋頂點色明暗分區（牆底 30 cm 濺水帶變暗、屋簷下變暗），
        alpha 卡片（葉簇）整片刪掉（樹冠留內殼），小零件刪掉。商店街：street_l.glb。

【使用流程（商店街）】見 docs/experiments/scene_review/FIXES.md「重跑流程」。

【規則與門檻】都在 scene_realism_rules.json（每條有 source＝現實來源）。程式裡的演算法：
  R01 懸空：零件化（同一 primitive、頂點 0.1 mm 焊接的連通成分；dump 模式直接用 add() 呼叫）→ 包圍盒掃描找候選對 →
      三角形精確距離（6 個點－面＋9 組邊－邊＋邊穿面＝0；Ericson《Real-Time Collision Detection》5.1）≤ 5 mm＝接觸 →
      從地面錨點（地面材質＋水平面積最大的零件）沿接觸做 BFS，走不到的＝懸空；懸空零件再連成「群」報告。
      葉片／草（foliage_materials）、發光體（glow_materials）的懸空群另外列，不算「真懸空」。
  R02 埋深：小零件（< 2.5 m）最低點往上打射線，碰到地面材質朝上的面 → 埋入深度。
  R04 UV 拉伸：每三角形 UV 面積／3D 面積 對該材質中位數的比、UV→3D 奇異值比。
  R05 轉角：同零件、兩面夾角 > 40° 的共用邊，兩側 UV（換成公尺、扣整數張）差 > 2 cm＝接不上。
  R07 假多片板：木材零件 PCA 三軸：最薄 ≤ 8 cm 且中間軸 > 30 cm。
  R16 收邊：外凸稜線（夾角 > 40°、長 ≥ 0.4 m）上取樣，6 cm 內沒有「別的材質」零件 → 沒收邊。
  R20 共面（V0.3.12 重寫，使用者規則「兩個面不能在同一個座標疊起來，只能插入、相交或明確偏移覆蓋」，一律算錯、沒有白名單）：
      三角形重心 KD 樹找候選 → 法線平行 2° 內、三頂點離對方平面 < 1 mm、重心落在對方裡面；同零件裡的重複面、背對背零厚度面也算。修正用 coplanar_fix.py。
  其他見規則表。分數＝100 − Σ min(12, 件數 × 權重)（high 4、medium 1.5、low 0.3）。

【已知限制／失敗做法】
  - 只看幾何接觸，不看力學：一個邊碰到也算有支撐（窗板只靠一條邊碰窗框）→ 用 R12（鉸鏈）＋語意紀錄補。
  - glb 模式沒有零件邊界（只能靠焊接），兩個零件剛好共用頂點會被當成一個；dump 模式最準。
  - 比例規則需要語意紀錄（哪個是門、地板多高）；沒有語意檔時 R11 跳過並在報告註明。
  - 第一版 R16 用 3 cm 半徑：窗框在牆裡 4～12 cm，全部被判沒收邊 → 改 6 cm。
  - 第一版懸空用「頂點到頂點」最近距離：柱子穿過方塊但頂點都在外面時判錯 → 改三角形精確距離＋邊穿面。
"""
import argparse
import fnmatch
import io
import json
import math
import os
import struct
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
RULES_PATH = os.path.join(HERE, 'scene_realism_rules.json')
WELD = 1e-4


# ═════════════════════════ 小工具 ═════════════════════════
def match(name, pats):
    return any(fnmatch.fnmatchcase(name or '', p) for p in pats)


def base_mat(name):
    """fix_wood endgrain 加的 xxx_end 併回 xxx"""
    return name[:-4] if name and name.endswith('_end') else name


def cat_of(name, cats):
    for c, pats in cats.items():
        if c.startswith('_'):
            continue
        if match(base_mat(name), pats):
            return c
    return None


# ═════════════════════════ glb 讀寫 ═════════════════════════
CT = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8, 5122: np.int16, 5120: np.int8}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}


def load_glb(path):
    b = open(path, 'rb').read()
    jl = struct.unpack('<I', b[12:16])[0]
    j = json.loads(b[20:20 + jl].decode('utf-8'))
    o = 20 + jl
    if o < len(b):
        bl = struct.unpack('<I', b[o:o + 4])[0]
        binb = bytearray(b[o + 8:o + 8 + bl])
    else:
        binb = bytearray()
    return j, binb


def save_glb(path, j, binb):
    js = json.dumps(j, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    js += b' ' * ((4 - len(js) % 4) % 4)
    binb = bytes(binb) + b'\x00' * ((4 - len(binb) % 4) % 4)
    with open(path, 'wb') as f:
        f.write(struct.pack('<4sII', b'glTF', 2, 12 + 8 + len(js) + 8 + len(binb)))
        f.write(struct.pack('<I4s', len(js), b'JSON')); f.write(js)
        f.write(struct.pack('<I4s', len(binb), b'BIN\x00')); f.write(binb)


def acc(j, binb, ai):
    a = j['accessors'][ai]
    bv = j['bufferViews'][a['bufferView']]
    dt = np.dtype(CT[a['componentType']]); n = NC[a['type']]
    off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    stride = bv.get('byteStride') or dt.itemsize * n
    raw = np.frombuffer(bytes(binb), dtype=np.uint8, count=stride * (a['count'] - 1) + dt.itemsize * n, offset=off)
    arr = np.lib.stride_tricks.as_strided(raw, shape=(a['count'], dt.itemsize * n), strides=(stride, 1))
    out = np.ascontiguousarray(arr).view(dt).reshape(a['count'], n).astype(np.float64)
    if a.get('normalized'):
        out /= {5122: 32767.0, 5120: 127.0, 5123: 65535.0, 5121: 255.0}[a['componentType']]
        if a['componentType'] in (5122, 5120):
            out = np.maximum(out, -1.0)
    return out


def quat_mat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def node_local(n):
    if 'matrix' in n:
        return np.array(n['matrix']).reshape(4, 4).T
    S = np.diag(list(n.get('scale', [1, 1, 1])) + [1])
    R = np.eye(4); R[:3, :3] = quat_mat(n.get('rotation', [0, 0, 0, 1]))
    T = np.eye(4); T[:3, 3] = n.get('translation', [0, 0, 0])
    return T @ R @ S


def uv_transform(j, mi):
    """材質 baseColor 的 KHR_texture_transform（量化後的 UV 要套回來）"""
    if mi is None:
        return None
    t = j['materials'][mi].get('pbrMetallicRoughness', {}).get('baseColorTexture', {}).get('extensions', {}).get('KHR_texture_transform')
    return t


def glb_meshes(path, leaf=False):
    """[(節點名, 材質名, 世界頂點 (n,3), 三角形 (m,3), UV (n,2)|None)]，一個 primitive 一筆
    leaf=True 時每筆多第 6 個欄位：網格所在節點自己的名稱（怪物整隻掛在同一個根節點下，報告要靠這個才知道是哪個零件；2026-12-14 V0.3.12 稽核加）"""
    j, binb = load_glb(path)
    out = []

    def walk(ni, M, top):
        n = j['nodes'][ni]
        W = M @ node_local(n)
        name = n.get('name', f'node{ni}')
        if 'mesh' in n:
            for p in j['meshes'][n['mesh']]['primitives']:
                P = acc(j, binb, p['attributes']['POSITION'])
                P = P @ W[:3, :3].T + W[:3, 3]
                I = acc(j, binb, p['indices']).astype(np.int64).reshape(-1, 3) if 'indices' in p else np.arange(len(P)).reshape(-1, 3)
                mi = p.get('material')
                mn = j['materials'][mi].get('name', str(mi)) if mi is not None else '-'
                UV = acc(j, binb, p['attributes']['TEXCOORD_0']) if 'TEXCOORD_0' in p['attributes'] else None
                tt = uv_transform(j, mi)
                if UV is not None and tt:
                    UV = UV * np.array(tt.get('scale', [1, 1])) + np.array(tt.get('offset', [0, 0]))
                out.append((top or name, mn, P, I, UV, name) if leaf else (top or name, mn, P, I, UV))
        for c in n.get('children', []):
            walk(c, W, top or name if 'mesh' not in n else (top or name))
    for sc in j['scenes']:
        for ni in sc['nodes']:
            walk(ni, np.eye(4), None)
    return out, j, binb


# ═════════════════════════ 幾何（精確三角形距離，向量化） ═════════════════════════
def _dot(a, b):
    return np.einsum('ij,ij->i', a, b)


def pt_tri(p, a, b, c, want_point=False):
    ab, ac, ap = b - a, c - a, p - a
    d1, d2 = _dot(ab, ap), _dot(ac, ap)
    bp = p - b; d3, d4 = _dot(ab, bp), _dot(ac, bp)
    cp = p - c; d5, d6 = _dot(ab, cp), _dot(ac, cp)
    va = d3 * d6 - d5 * d4; vb = d5 * d2 - d1 * d6; vc = d1 * d4 - d3 * d2
    res = np.empty_like(p); done = np.zeros(len(p), bool)

    def put(mask, val):
        m = mask & ~done
        res[m] = val[m] if val.ndim == 2 else val
        done[:] = done | m
    put((d1 <= 0) & (d2 <= 0), a)
    put((d3 >= 0) & (d4 <= d3), b)
    with np.errstate(divide='ignore', invalid='ignore'):
        v = d1 / (d1 - d3); put((vc <= 0) & (d1 >= 0) & (d3 <= 0), a + v[:, None] * ab)
        put((d6 >= 0) & (d5 <= d6), c)
        w = d2 / (d2 - d6); put((vb <= 0) & (d2 >= 0) & (d6 <= 0), a + w[:, None] * ac)
        w2 = (d4 - d3) / ((d4 - d3) + (d5 - d6)); put((va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0), b + w2[:, None] * (c - b))
        den = va + vb + vc
        inner = a + (vb / den)[:, None] * ab + (vc / den)[:, None] * ac
    inner = np.where(np.isfinite(inner), inner, a)
    put(np.ones(len(p), bool), inner)
    if want_point:          # V0.3.12：float_fix.py 要最近點本身（移動方向）
        return res
    return np.linalg.norm(p - res, axis=1)


def seg_seg(p1, q1, p2, q2):
    d1, d2, r = q1 - p1, q2 - p2, p1 - p2
    a, e, f = _dot(d1, d1), _dot(d2, d2), _dot(d2, r)
    c, b = _dot(d1, r), _dot(d1, d2)
    den = a * e - b * b
    with np.errstate(divide='ignore', invalid='ignore'):
        s = np.where(den > 1e-12, np.clip((b * f - c * e) / den, 0, 1), 0.0)
        t = np.where(e > 1e-12, (b * s + f) / e, 0.0)
        s = np.where(t < 0, np.clip(-c / a, 0, 1), np.where(t > 1, np.clip((b - c) / a, 0, 1), s))
    s = np.where(a > 1e-12, s, 0.0)
    t = np.clip(t, 0, 1)
    return np.linalg.norm((p1 + d1 * s[:, None]) - (p2 + d2 * t[:, None]), axis=1)


def seg_hits_tri(p, q, a, b, c):
    d = q - p; e1, e2 = b - a, c - a
    h = np.cross(d, e2); det = _dot(e1, h)
    ok = np.abs(det) > 1e-12
    with np.errstate(divide='ignore', invalid='ignore'):
        f = 1.0 / det; s = p - a
        u = f * _dot(s, h); qv = np.cross(s, e1)
        v = f * _dot(d, qv); t = f * _dot(e2, qv)
    return ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t >= 0) & (t <= 1)


def tri_tri_dist(A, B):
    best = np.full(len(A), np.inf)
    for i in range(3):
        best = np.minimum(best, pt_tri(A[:, i], B[:, 0], B[:, 1], B[:, 2]))
        best = np.minimum(best, pt_tri(B[:, i], A[:, 0], A[:, 1], A[:, 2]))
    for i in range(3):
        for k in range(3):
            best = np.minimum(best, seg_seg(A[:, i], A[:, (i + 1) % 3], B[:, k], B[:, (k + 1) % 3]))
    hit = np.zeros(len(A), bool)
    for i in range(3):
        hit |= seg_hits_tri(A[:, i], A[:, (i + 1) % 3], B[:, 0], B[:, 1], B[:, 2])
        hit |= seg_hits_tri(B[:, i], B[:, (i + 1) % 3], A[:, 0], A[:, 1], A[:, 2])
    best[hit] = 0.0
    return best


def set_dist(TA, TB, cap=np.inf, chunk=300000):
    amin, amax = TA.min(1), TA.max(1)
    bmin, bmax = TB.min(1), TB.max(1)
    best = np.inf
    step = max(1, chunk // max(1, len(TB)))
    for s in range(0, len(TA), step):
        a0, a1 = amin[s:s + step], amax[s:s + step]
        ov = np.all((a0[:, None, :] <= bmax[None] + cap) & (a1[:, None, :] >= bmin[None] - cap), axis=2)
        ia, ib = np.nonzero(ov)
        if len(ia) == 0:
            continue
        d = tri_tri_dist(TA[s + ia], TB[ib])
        best = min(best, float(d.min()))
        if best <= 0:
            return 0.0
    return best


def ray_y(pts, T, up=False, skip=None, need_up_normal=False):
    """每個點往 −Y（up=True：+Y）打射線，回傳到第一個三角形的距離（打不到＝inf）"""
    out = np.full(len(pts), np.inf)
    tmin, tmax = T.min(1), T.max(1)
    if need_up_normal:
        nrm = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        upf = nrm[:, 1] > 1e-9
    for i, p in enumerate(pts):
        m = (tmin[:, 0] <= p[0]) & (tmax[:, 0] >= p[0]) & (tmin[:, 2] <= p[2]) & (tmax[:, 2] >= p[2])
        m &= (tmax[:, 1] >= p[1] - 1e-6) if up else (tmin[:, 1] <= p[1] + 1e-6)
        if skip is not None:
            m &= ~skip
        if need_up_normal:
            m &= upf
        idx = np.nonzero(m)[0]
        if len(idx) == 0:
            continue
        a, b, c = T[idx, 0], T[idx, 1], T[idx, 2]
        v0, v1 = (c - a)[:, [0, 2]], (b - a)[:, [0, 2]]
        v2 = np.array([p[0], p[2]]) - a[:, [0, 2]]
        d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
        d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
        den = d00 * d11 - d01 * d01
        with np.errstate(divide='ignore', invalid='ignore'):
            u = (d11 * d20 - d01 * d21) / den; v = (d00 * d21 - d01 * d20) / den
        ok = (np.abs(den) > 1e-14) & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9)
        if not ok.any():
            continue
        y = a[:, 1] + u * (c[:, 1] - a[:, 1]) + v * (b[:, 1] - a[:, 1])
        d = (y[ok] - p[1]) if up else (p[1] - y[ok])
        d = d[d >= -1e-6]
        if len(d):
            out[i] = max(0.0, float(d.min()))
    return out


# ═════════════════════════ 零件 ═════════════════════════
def parts_from_meshes(meshes):
    """同一節點、同一材質族（xxx_end 併回 xxx）的 primitive 先合併再焊接：fix_wood endgrain 把端面搬到 xxx_end，
    不合併的話一片板會被拆成「只剩兩個大面」的假零件（第一版 R06／R07 誤報的原因）。"""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    groups = {}
    for m_ in meshes:
        name, mat, P, I, UV = m_[:5]
        lf = m_[5] if len(m_) > 5 else name
        if len(I) == 0:
            continue
        groups.setdefault((name, base_mat(mat)), []).append((mat, P, I, UV, lf))
    parts = []
    for (name, bm), L in groups.items():
        Ps, Is, UVs, RM, LF = [], [], [], [], []
        off = 0
        for mat, P, I, UV, lf in L:
            Ps.append(P); Is.append(I + off); off += len(P)
            UVs.append(UV if UV is not None else np.zeros((len(P), 2)))
            RM += [mat] * len(I); LF += [lf] * len(I)
        P = np.concatenate(Ps); I = np.concatenate(Is); UV = np.concatenate(UVs); RM = np.array(RM); LF = np.array(LF)
        key = np.round(P / WELD).astype(np.int64)
        _, inv = np.unique(key, axis=0, return_inverse=True)
        inv = inv.ravel()
        J = inv[I]
        nv = inv.max() + 1
        r = np.concatenate([J[:, 0], J[:, 1]]); c = np.concatenate([J[:, 1], J[:, 2]])
        g = coo_matrix((np.ones(len(r)), (r, c)), shape=(nv, nv))
        _, lab = connected_components(g, directed=False)
        tl = lab[J[:, 0]]
        order = np.argsort(tl, kind='stable')
        cuts = np.nonzero(np.diff(tl[order]))[0] + 1
        for sel in np.split(order, cuts):
            T = P[I[sel]]
            lv_, lc_ = np.unique(LF[sel], return_counts=True)
            parts.append(dict(node=name, leaf=str(lv_[np.argmax(lc_)]), mat=bm, rawmat=RM[sel], tris=T, uv=UV[I[sel]],
                              lo=T.reshape(-1, 3).min(0), hi=T.reshape(-1, 3).max(0)))
    return parts


def parts_from_dump(path):
    d = json.load(open(path, encoding='utf-8'))
    parts = []
    for p in d['parts']:
        T = np.array(p['tris'], float).reshape(-1, 3, 3)
        UV = np.array(p['uv'], float).reshape(-1, 3, 2) if p.get('uv') else None
        parts.append(dict(node=p.get('node', ''), mat=p['mat'], rawmat=np.array([p['mat']] * len(T)), tris=T, uv=UV, tag=p.get('tag'),
                          lo=T.reshape(-1, 3).min(0), hi=T.reshape(-1, 3).max(0)))
    return parts, d


def contacts(parts, eps):
    n = len(parts)
    lo = np.array([p['lo'] for p in parts]); hi = np.array([p['hi'] for p in parts])
    order = np.argsort(lo[:, 0]); los = lo[order, 0]
    adj = [set() for _ in range(n)]
    for oi, i in enumerate(order):
        jmax = np.searchsorted(los, hi[i, 0] + eps, side='right')
        cand = order[oi + 1:jmax]
        if len(cand) == 0:
            continue
        ok = np.all((lo[cand] <= hi[i] + eps) & (hi[cand] >= lo[i] - eps), axis=1)
        for jj in cand[ok]:
            if set_dist(parts[i]['tris'], parts[jj]['tris'], cap=eps) <= eps:
                adj[i].add(jj); adj[jj].add(i)
    return adj


# ═════════════════════════ 規則 ═════════════════════════
class Ctx:
    def __init__(s, parts, rules, sem=None, anchors=None, images=None, matinfo=None):
        s.parts, s.R, s.sem, s.anchors = parts, rules, sem, anchors
        s.images = images or {}          # 材質名 → dict(col=PIL 影像, name=貼圖名, factor=(r,g,b))
        s.matinfo = matinfo or {}
        s.rule = {r['id']: r for r in rules['rules']}
        s.issues = {}                    # id → list of dict
        s.stats = {}
        s.allT = np.concatenate([p['tris'] for p in parts])
        s.owner = np.concatenate([np.full(len(p['tris']), i) for i, p in enumerate(parts)])

    def add(s, rid, **d):
        s.issues.setdefault(rid, []).append(d)

    def th(s, rid):
        return s.rule[rid]['threshold']


def pca_dims(T):
    P = T.reshape(-1, 3)
    P = np.unique(np.round(P, 4), axis=0)
    c = P.mean(0)
    X = P - c
    w, V = np.linalg.eigh(X.T @ X + 1e-12 * np.eye(3))
    proj = X @ V
    ext = proj.max(0) - proj.min(0)
    return ext, V          # ext 依特徵值由小到大（最薄在前）


def tri_normals(T):
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    a = np.linalg.norm(n, axis=1)
    return n / np.maximum(a, 1e-15)[:, None], a / 2


def mesh_volume(T):
    return abs(float(np.einsum('ij,ij->i', T[:, 0], np.cross(T[:, 1], T[:, 2])).sum()) / 6.0)


def r01_floating(C):
    eps = C.th('R01')['eps_m']
    t0 = time.time()
    adj = contacts(C.parts, eps)
    gm = C.R['ground_materials']
    anc = set(i for i, p in enumerate(C.parts) if match(p['mat'], gm))
    areas = []
    for p in C.parts:
        n, a = tri_normals(p['tris'])
        areas.append(float((np.abs(n[:, 1]) * a).sum()))
    anc.add(int(np.argmax(areas)))
    seen = set(anc); st = list(anc)
    while st:
        i = st.pop()
        for k in adj[i]:
            if k not in seen:
                seen.add(k); st.append(k)
    fl = [i for i in range(len(C.parts)) if i not in seen]
    groups, gseen = [], set()
    for i in fl:
        if i in gseen:
            continue
        g, st = [], [i]; gseen.add(i)
        while st:
            k = st.pop(); g.append(k)
            for m in adj[k]:
                if m not in gseen and m not in seen:
                    gseen.add(m); st.append(m)
        groups.append(g)
    lo = np.array([p['lo'] for p in C.parts]); hi = np.array([p['hi'] for p in C.parts])
    true_n = 0
    for g in groups:
        mats = sorted({C.parts[i]['mat'] for i in g})
        TG = np.concatenate([C.parts[i]['tris'] for i in g])
        glo, ghi = TG.reshape(-1, 3).min(0), TG.reshape(-1, 3).max(0)
        gs = set(g)
        near = [k for k in np.nonzero(np.all(lo <= ghi + 0.5, 1) & np.all(hi >= glo - 0.5, 1))[0] if k not in gs]
        gap = set_dist(TG, np.concatenate([C.parts[k]['tris'] for k in near]), cap=0.5) if near else np.inf
        if all(match(m, C.R['foliage_materials']) for m in mats):
            kind = '葉片／草（由細枝連著，記錄）'
        elif all(match(m, C.R['glow_materials']) for m in mats):
            kind = '發光體／玻璃（嵌在框裡？）'
        else:
            kind = '真懸空'
            true_n += 1
        C.add('R01', kind=kind, mats=mats, nodes=sorted({C.parts[i]['node'] for i in g})[:3], leaves=sorted({C.parts[i].get('leaf', '') for i in g})[:4], n_parts=len(g),
              center=[round(float(x), 3) for x in (glo + ghi) / 2], gap_m=round(float(gap), 4) if np.isfinite(gap) else None,
              count=(1 if kind == '真懸空' else 0))
    C.stats['R01'] = dict(parts=len(C.parts), floating_parts=len(fl), groups=len(groups), true_floating=true_n, sec=round(time.time() - t0, 1))
    C.adj = adj


def r02_buried(C):
    th = C.th('R02')
    gmask = np.array([match(C.parts[i]['mat'], C.R['ground_materials']) for i in C.owner])
    GT = C.allT[gmask]
    n = 0
    for i, p in enumerate(C.parts):
        if match(p['mat'], C.R['ground_materials']) or match(p['mat'], C.R['bury_ok_materials']) or match(p['mat'], C.R['foliage_materials']):
            continue
        if (p['hi'] - p['lo']).max() > th['max_part_size_m'] or p['lo'][1] > 0.4:
            continue
        V = p['tris'].reshape(-1, 3)
        b = V[np.argmin(V[:, 1])]
        d = ray_y(np.array([b - [0, 1e-4, 0]]), GT, up=True, need_up_normal=True)[0]
        if np.isfinite(d) and d > th['max_bury_m'] and d < 0.5:
            C.add('R02', mat=p['mat'], node=p['node'], depth_m=round(float(d), 3), at=[round(float(x), 2) for x in b])
            n += 1
    C.stats['R02'] = dict(buried=n)


def r03_anchors(C):
    if not C.anchors:
        C.stats['R03'] = dict(skipped='沒有 anchors.json')
        return
    th = C.th('R03')
    n = 0
    C.gT = C.allT[np.array([match(C.parts[i]['mat'], C.R['ground_materials']) for i in C.owner])]
    for k, v in C.anchors.items():
        if not isinstance(v, dict) or 'pos' not in v or not match(k, C.R['anchor_ground_patterns']):
            continue
        p = np.array(v['pos'], float)
        if k in ('oven', 'flower_stall', 'stairs', 'crate'):     # 物件原點（底部中心）
            pass
        down = ray_y(np.array([p + [0, 0.05, 0]]), C.allT)[0]        # 從錨點上方 5 cm 往下打（物件原點錨點不會打到自己的上層）
        sup = p[1] + 0.05 - down if np.isfinite(down) else None
        if sup is None:
            continue
        gap = p[1] - sup
        if gap > th['max_gap_m'] or gap < -th['max_sink_m']:
            C.add('R03', anchor=k, pos=v['pos'], support_y=round(float(sup), 3), diff_m=round(float(gap), 3))
            n += 1
    C.stats['R03'] = dict(bad=n)


def uv_tile(p):
    """零件 UV 密度 → 每張貼圖幾公尺（中位數）"""
    T, UV = p['tris'], p['uv']
    a3 = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
    au = np.abs(np.cross(np.c_[UV[:, 1] - UV[:, 0], np.zeros(len(UV))], np.c_[UV[:, 2] - UV[:, 0], np.zeros(len(UV))])[:, 2])
    ok = (a3 > 1e-6) & (au > 1e-12)
    if not ok.any():
        return None, a3, au
    return float(np.median(np.sqrt(a3[ok] / au[ok]))), a3, au


def r04_r05_uv(C):
    th4, th5 = C.th('R04'), C.th('R05')
    per_mat = {}
    for p in C.parts:
        if p['uv'] is None or match(p['mat'], C.R['foliage_materials'] + C.R['glow_materials']):
            continue
        for rm in np.unique(p['rawmat']):
            sel = p['rawmat'] == rm
            q = dict(p, tris=p['tris'][sel], uv=p['uv'][sel])
            tile, a3, au = uv_tile(q)
            if tile is None:
                continue
            per_mat.setdefault(str(rm), []).append((q, tile, a3, au))
    C.tiles = {}
    s4 = s5 = 0
    corner_tot = corner_bad = 0
    per_mat_corner = {}
    for m, L in per_mat.items():
        tiles = np.array([t for _, t, _, _ in L])
        tm = float(np.median(tiles))
        C.tiles[m] = tm
        for p, tile, a3, au in L:
            ok = (a3 > 1e-5) & (au > 1e-12)
            ratio = (au[ok] * tm * tm) / a3[ok]
            bad = (ratio > th4['area_ratio'][1]) | (ratio < th4['area_ratio'][0])
            # 各向異性：UV→3D 雅可比奇異值比
            T, UV = p['tris'][ok], p['uv'][ok]
            e1, e2 = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
            u1, u2 = UV[:, 1] - UV[:, 0], UV[:, 2] - UV[:, 0]
            det = u1[:, 0] * u2[:, 1] - u1[:, 1] * u2[:, 0]
            good = np.abs(det) > 1e-14
            if good.any():
                inv = np.stack([np.stack([u2[:, 1], -u2[:, 0]], -1), np.stack([-u1[:, 1], u1[:, 0]], -1)], -2)[good] / det[good][:, None, None]
                Jm = np.einsum('nij,njk->nik', np.stack([e1, e2], -1)[good], inv)
                sv = np.linalg.svd(Jm, compute_uv=False)
                an = sv[:, 0] / np.maximum(sv[:, 1], 1e-12)
                bad_a = an > th4['aniso_max']
            else:
                bad_a = np.zeros(0, bool)
            nb = int(bad.sum()) + int(bad_a.sum())
            if nb:
                s4 += 1
                C.add('R04', mat=m, node=p['node'], bad_tris=nb, at=[round(float(x), 2) for x in (p['lo'] + p['hi']) / 2])
            # 轉角：共用邊（焊接後的頂點），兩面夾角 > 門檻
            T, UV = p['tris'], p['uv']
            if len(T) < 4:
                continue
            n_, _ = tri_normals(T)
            key = np.round(T.reshape(-1, 3) / 1e-4).astype(np.int64)
            _, vid = np.unique(key, axis=0, return_inverse=True)
            vid = vid.reshape(-1, 3)
            edges = {}
            for t in range(len(T)):
                for e in range(3):
                    a, b = vid[t, e], vid[t, (e + 1) % 3]
                    edges.setdefault((min(a, b), max(a, b)), []).append((t, e))
            cos_th = math.cos(math.radians(th5['dihedral_deg']))
            for (a, b), L2 in edges.items():
                if len(L2) != 2:
                    continue
                (t1, e1_), (t2, e2_) = L2
                if float(n_[t1] @ n_[t2]) > cos_th:
                    continue
                ev = T[t1, e1_] - T[t1, (e1_ + 1) % 3]
                vert = abs(ev[1]) / max(1e-9, np.linalg.norm(ev)) > 0.94          # 直立轉角（沿 Y ±20°）
                corner_tot += 1
                pm = per_mat_corner.setdefault(m, [0, 0, 0, 0]); pm[0] += 1
                if vert:
                    pm[2] += 1
                # 兩側在兩個端點的 UV（公尺），扣整數張
                bad = False
                for vv in (a, b):
                    i1 = list(vid[t1]).index(vv); i2 = list(vid[t2]).index(vv)
                    d = (UV[t1, i1] - UV[t2, i2])
                    d = d - np.round(d)
                    if np.linalg.norm(d) * tm > th5['max_offset_m']:
                        bad = True
                if bad:
                    corner_bad += 1; pm[1] += 1
                    if vert:
                        pm[3] += 1
    vt = sum(v[2] for v in per_mat_corner.values()); vb = sum(v[3] for v in per_mat_corner.values())
    for m, (tot, bad, vtot, vbad) in per_mat_corner.items():
        if vtot >= 20 and vbad / vtot > th5['max_broken_frac']:
            C.add('R05', mat=m, vertical_corners=vtot, broken=vbad, frac=round(vbad / vtot, 3), all_edges_frac=round(bad / max(1, tot), 3))
    C.stats['R04'] = dict(parts_with_stretch=s4)
    C.stats['R05'] = dict(vertical_corners=vt, vertical_broken=vb, vertical_frac=round(vb / max(1, vt), 3),
                          all_edges=corner_tot, all_broken=corner_bad, all_frac=round(corner_bad / max(1, corner_tot), 3),
                          per_mat_vertical={k: round(v[3] / max(1, v[2]), 3) for k, v in sorted(per_mat_corner.items()) if v[2] >= 20})


def r06_to_r10_shape(C):
    th6, th7, th8, th9, th10 = (C.th(k) for k in ('R06', 'R07', 'R08', 'R09', 'R10'))
    wood = C.R['wood_materials']
    bevel_cnt = {}
    for p in C.parts:
        m = p['mat']
        T = p['tris']
        n_, ar = tri_normals(T)
        # R06：法線只有 ±n
        if not match(m, C.R['two_sided_ok_materials']) and ar.sum() > th6['min_area_m2'] and len(T) >= 2:
            n0 = n_[np.argmax(ar)]
            d = np.abs(n_ @ n0)
            sep = np.ptp(T.reshape(-1, 3) @ n0)
            if (d > 0.999).all() and 0.001 < sep <= th6.get('max_sep_m', 0.06):     # 兩個平行面、距離 ≤ 6 cm＝薄板沒有側面（牆、樓板被剔除背面不算）
                C.add('R06', mat=m, node=p['node'], area=round(float(ar.sum()), 3), at=[round(float(x), 2) for x in (p['lo'] + p['hi']) / 2])
        if not match(m, wood):
            continue
        ext, V = pca_dims(T)
        fill = mesh_volume(T) / max(1e-9, float(np.prod(ext)))
        # R07：薄且寬的木板只有一個零件（fill＝體積／外框，焊在一起的框架、L 形不算）
        if 0.003 < ext[0] <= th7['max_thick_m'] and ext[1] > th7['max_width_m'] and fill > 0.6 and match(m, C.R.get('board_materials', ['*'])):
            C.add('R07', mat=m, node=p['node'], dims=[round(float(x), 3) for x in ext], at=[round(float(x), 2) for x in (p['lo'] + p['hi']) / 2])
        # R08：實心大木塊
        if ext[0] > th8['min_dim_m'] and fill > 0.6 and match(m, C.R.get('furniture_materials', ['wood', 'wood_dark'])):
            C.add('R08', mat=m, node=p['node'], dims=[round(float(x), 3) for x in ext], at=[round(float(x), 2) for x in (p['lo'] + p['hi']) / 2])
        # R09：相鄰近乎共平面的兩個三角形，第 4 點離平面的距離
        if len(T) <= 400 and fill > 0.6 and ext[0] <= 0.1:          # 只看板狀（球、魯特琴這種本來就是曲面）
            key = np.round(T.reshape(-1, 3) / 1e-4).astype(np.int64)
            _, vid = np.unique(key, axis=0, return_inverse=True)
            vid = vid.reshape(-1, 3)
            ed = {}
            for t in range(len(T)):
                for e in range(3):
                    a, b = vid[t, e], vid[t, (e + 1) % 3]
                    ed.setdefault((min(a, b), max(a, b)), []).append(t)
            cosc = math.cos(math.radians(th9['coplanar_deg']))
            worst = 0.0
            for (a, b), L in ed.items():
                if len(L) != 2:
                    continue
                t1, t2 = L
                if float(n_[t1] @ n_[t2]) < cosc:
                    continue
                other = [k for k in range(3) if vid[t2, k] not in (a, b)]
                if not other:
                    continue
                q = T[t2, other[0]]
                worst = max(worst, abs(float((q - T[t1, 0]) @ n_[t1])))
            if worst > th9['max_dev_m']:
                C.add('R09', mat=m, node=p['node'], dev_m=round(worst, 4), at=[round(float(x), 2) for x in (p['lo'] + p['hi']) / 2])
        # R10：倒角（三角形 > 12 且有 45° 面）
        if match(m, th10['materials']):
            bc = bevel_cnt.setdefault(m, [0, 0]); bc[0] += 1
            if len(T) > 12 and (np.abs(np.abs(n_) - math.sqrt(0.5)) < 0.05).any():
                bc[1] += 1
    for m, (tot, bev) in bevel_cnt.items():
        if tot and bev / tot < th10['min_frac']:
            C.add('R10', mat=m, parts=tot, beveled=bev)
    C.stats['R10'] = {m: f'{b}/{t}' for m, (t, b) in bevel_cnt.items()}


def r11_r12_semantic(C):
    if not C.sem:
        C.stats['R11'] = dict(skipped='沒有語意紀錄（<glb>.semantic.json）')
        return
    th = C.th('R11')
    items = C.sem.get('items', [])
    cnt = {}
    for it in items:
        k = it['kind']
        cnt[k] = cnt.get(k, 0) + 1

        def bad(what, val, rng):
            C.add('R11', kind=k, what=what, value=val, want=rng, at=it.get('p') or it.get('p0') or it.get('handle'))
        if k == 'door':
            h = it['handle'][1] - it['floor_y']
            if not th['handle_above_floor'][0] <= h <= th['handle_above_floor'][1]:
                bad('把手離室內地板', round(h, 3), th['handle_above_floor'])
            if it.get('gap_side', 0) > th['door_gap_max']:
                bad('門縫', it['gap_side'], th['door_gap_max'])
        elif k == 'stairs':
            r, t = it['riser'], it['tread']
            if not th['riser'][0] <= r <= th['riser'][1]:
                bad('級高', r, th['riser'])
            if not th['two_r_plus_t'][0] <= 2 * r + t <= th['two_r_plus_t'][1]:
                bad('2R＋T', round(2 * r + t, 3), th['two_r_plus_t'])
            if it.get('max_block', 0) > th['step_block_max']:
                bad('單塊石長', it['max_block'], th['step_block_max'])
        elif k == 'sign':
            c = it['bottom_y'] - it.get('ground_y', 0.0)
            if c < th['sign_clear_min']:
                bad('招牌淨高', round(c, 3), th['sign_clear_min'])
        elif k == 'awning':
            g = 0.12
            c = it['low_y'] - g
            if c < th['awning_clear_min']:
                bad('遮雨棚淨高', round(c, 3), th['awning_clear_min'])
            if it.get('cloth_t', 0) > th['cloth_max_t']:
                bad('布厚', it['cloth_t'], th['cloth_max_t'])
        elif k == 'seat':
            h = it['seat_y'] - it['floor_y']
            if not th['seat'][0] <= h <= th['seat'][1]:
                bad('座高', round(h, 3), th['seat'])
        elif k == 'table':
            h = it['top_y'] - it['floor_y']
            if not th['table'][0] <= h <= th['table'][1]:
                bad('桌高', round(h, 3), th['table'])
        elif k == 'shelf':
            if it['span'] / it['thick'] > th['shelf_span_over_t']:
                bad('層板跨距／厚', round(it['span'] / it['thick'], 1), th['shelf_span_over_t'])
            if it['brackets'] < th['shelf_brackets_min']:
                bad('層板托架數', it['brackets'], th['shelf_brackets_min'])
        elif k == 'flowerbox':
            if it['brackets'] < th['flowerbox_brackets_min']:
                bad('花箱托架數', it['brackets'], th['flowerbox_brackets_min'])
        elif k == 'shutter':
            if it['open_deg'] < th['shutter_open_min_deg']:
                bad('窗板打開角度', it['open_deg'], th['shutter_open_min_deg'])
            if it['hinges'] < th['shutter_hinges_min']:
                bad('窗板鉸鏈數', it['hinges'], th['shutter_hinges_min'])
        elif k == 'grass':
            per10 = it['tufts'] / max(1e-6, it['street_len']) * 10
            if per10 < th['grass_per_10m_min']:
                bad('每 10 m 雜草叢數', round(per10, 1), th['grass_per_10m_min'])
    C.stats['R11'] = dict(items=cnt)
    # R12：門的鉸鏈側 15 cm 內至少 2 個鐵零件（幾何量）
    th12 = C.th('R12')
    iron = [i for i, p in enumerate(C.parts) if p['mat'] == 'iron']
    if iron:
        from scipy.spatial import cKDTree
        cen = np.array([(C.parts[i]['lo'] + C.parts[i]['hi']) / 2 for i in iron])
        kd = cKDTree(cen)
        nd = 0
        for it in items:
            if it['kind'] != 'door':
                continue
            p0, p1 = np.array(it['p0']), np.array(it['p1'])
            hits = set()
            for t in np.linspace(0.1, 0.9, 9):
                q = p0 + (np.array([p0[0], p1[1], p0[2]]) - p0) * t
                for k in kd.query_ball_point(q, th12['radius_m'] + 0.35):
                    hits.add(k)
            if len(hits) < th12['min_count']:
                C.add('R12', door_at=it['p0'], iron_near=len(hits))
            nd += 1
        C.stats['R12'] = dict(doors=nd)


def delta_e(a, b):
    """兩個線性 RGB 的 CIE76 ΔE（亮度比不夠但顏色差很大＝還是看得出重點，例：紅花對灰牆）"""
    def lab(c):
        M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
        x = M @ np.asarray(c, float)[:3] / np.array([0.9505, 1.0, 1.089])
        f = np.where(x > 0.008856, np.cbrt(x), 7.787 * x + 16 / 116)
        return np.array([116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])])
    return float(np.linalg.norm(lab(a) - lab(b)))


def tex_stats(im):
    a = np.asarray(im.convert('RGB').resize((256, 256)), float) / 255
    lin = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    Y = lin @ np.array([0.2126, 0.7152, 0.0722])
    L = np.where(Y > 0.008856, 116 * np.cbrt(Y) - 16, 903.3 * Y)
    mx, mn = a.max(2), a.min(2)
    sat = np.where(mx > 1e-6, (mx - mn) / np.maximum(mx, 1e-6), 0)
    return lin.reshape(-1, 3).mean(0), float(L.std()), float(sat.mean())


def r13_to_r15_material(C):
    cats = C.R['categories']
    info = {}
    for m, d in C.images.items():
        f = np.array(d.get('factor', (1, 1, 1))[:3], float)
        if d.get('col') is not None:
            mean, lstd, sat = tex_stats(d['col'])
            info[m] = dict(Y=float((mean * f) @ [0.2126, 0.7152, 0.0722]), lstd=lstd, sat=sat, img=d['name'], rgb=mean * f)
        else:
            info[m] = dict(Y=float(f @ [0.2126, 0.7152, 0.0722]), lstd=0.0, sat=0.0, img=None, rgb=f)
    C.stats['materials'] = {m: dict(Y=round(v['Y'], 3), Lstd=round(v['lstd'], 1), S=round(v['sat'], 2), img=v['img']) for m, v in sorted(info.items())}
    # R13 對比：每個重點材質 vs 每個背景材質（取最差）
    th = C.th('R13')
    fg = [m for m in info if match(m, C.R['focus_materials'])]
    bg = [m for m in info if match(m, C.R['background_materials'])]
    for m in fg:
        worst = None
        for b in bg:
            y1, y2 = info[m]['Y'], info[b]['Y']
            r = (max(y1, y2) + 0.05) / (min(y1, y2) + 0.05)
            if worst is None or r < worst[0]:
                worst = (r, b)
        if worst and worst[0] < th['min_ratio']:
            de = delta_e(info[m]['rgb'], info[worst[1]]['rgb'])
            if de < th.get('min_delta_e', 30):
                C.add('R13', focus=m, background=worst[1], ratio=round(worst[0], 2), delta_e=round(de, 1))
    th = C.th('R14')
    for b in bg:
        v = info[b]
        if v['img'] and (v['lstd'] > th['lstd_max'] or v['sat'] > th['sat_max']):
            C.add('R14', mat=b, img=v['img'], Lstd=round(v['lstd'], 1), S=round(v['sat'], 2))
    # R15：同一張顏色貼圖被不同（建築／地面）功能類別共用
    arch = set(C.R['architectural_categories'])
    by_img = {}
    for m, v in info.items():
        if v['img']:
            c = cat_of(m, cats)
            if c in arch:
                by_img.setdefault(v['img'], {}).setdefault(c, []).append(m)
    for img, cm in by_img.items():
        if len(cm) > 1 and not match(img, C.R.get('shared_ok_images', [])):
            C.add('R15', img=img, categories={k: sorted(v) for k, v in cm.items()})
    # R21：葉子材質不可用地面落葉貼圖
    tp = C.R['texture_purpose']
    for m, v in info.items():
        if v['img'] and match(m, ['foliage*', 'hedge*', 'flower_*']):
            for pat, use in tp.items():
                if not pat.startswith('_') and fnmatch.fnmatchcase(v['img'], pat) and use == 'ground_litter':
                    C.add('R21', mat=m, img=v['img'])
    # R18：貼圖塊大小
    tr = C.R['texture_real_size']
    for m, v in info.items():
        if not v['img'] or m not in getattr(C, 'tiles', {}):
            continue
        key = v['img'].replace('.jpg', '').replace('.png', '')
        ent = tr.get(key)
        if not ent:
            continue
        size = C.tiles[m] / ent['units']
        lo_, hi_ = ent['range']
        tol = C.th('R18')['tolerance']
        if size < lo_ * (1 - tol) or size > hi_ * (1 + tol):
            C.add('R18', mat=m, img=key, what=ent['what'], size_m=round(size, 3), want=ent['range'])
    # R22：大片玻璃（沒有鉛條貼圖）
    for m, v in info.items():
        if m == 'win' and (not v['img'] or 'leaded' not in v['img']):
            big = [p for p in C.parts if p['mat'] == 'win' and np.sort(p['hi'] - p['lo'])[1:].prod() > C.th('R22')['max_pane_m2']]
            if big:
                C.add('R22', mat=m, panes=len(big))


def r16_trim(C):
    """外凸稜線取樣，每個取樣點到「別的材質」三角形的精確距離 ≤ cover 半徑＝有收邊"""
    from scipy.spatial import cKDTree
    th = C.th('R16')
    T = C.allT
    cen = T.mean(1)
    rad = np.linalg.norm(T - cen[:, None, :], axis=2).max(1)
    tm = np.array([C.parts[i]['mat'] for i in C.owner])
    small = rad < 0.5
    si = np.nonzero(small)[0]; li = np.nonzero(~small)[0]
    kd = cKDTree(cen[si])
    llo, lhi = T[li].min(1), T[li].max(1)
    r = th['cover_radius_m']

    def covered(s, m, own_i):
        cand = si[kd.query_ball_point(s, r + 0.5)]
        lm = np.all((llo <= s + r) & (lhi >= s - r), axis=1)
        cand = np.concatenate([cand, li[lm]])
        cand = cand[C.owner[cand] != own_i]
        if len(cand) == 0:
            return False
        d = pt_tri(np.repeat(s[None], len(cand), 0), T[cand, 0], T[cand, 1], T[cand, 2])
        other = tm[cand] != m
        # 別的材質在 6 cm 內＝有收邊；同材質的另一個零件在 4 mm 內＝板縫／接縫（不是外露的稜角）
        # same_ok＝False（V0.3.13 trim_parts 用）：同材質 4 mm 內不算收邊 → coplanar_fix 推開 3 mm 之後才冒出來的稜線也先補上
        return bool(((d <= r) & other).any() or (getattr(C, 'r16_same_ok', True) and ((d <= 0.004) & ~other).any()))
    n_edges = n_bad = 0
    bad_len = 0.0
    per = {}
    C.r16_edges = []
    for i, p in enumerate(C.parts):
        m = p['mat']
        if not match(m, C.R['trim_required_materials']):
            continue
        TT = p['tris']
        if (p['hi'] - p['lo']).max() < th['min_edge_m']:
            continue
        n_, _ = tri_normals(TT)
        key = np.round(TT.reshape(-1, 3) / 1e-4).astype(np.int64)
        _, vid = np.unique(key, axis=0, return_inverse=True)
        vid = vid.reshape(-1, 3)
        ed = {}
        for t in range(len(TT)):
            for e in range(3):
                a, b = vid[t, e], vid[t, (e + 1) % 3]
                ed.setdefault((min(a, b), max(a, b)), []).append((t, e))
        pc = TT.reshape(-1, 3).mean(0)
        for (a, b), L in ed.items():
            if len(L) != 2:
                continue
            (t1, e1), (t2, e2) = L
            if float(n_[t1] @ n_[t2]) > math.cos(math.radians(60)):     # 倒角（45°）本身就是收口；只看 ≥ 60° 的硬角
                continue
            A, B = TT[t1, e1], TT[t1, (e1 + 1) % 3]
            Ln = float(np.linalg.norm(B - A))
            if Ln < th['min_edge_m']:
                continue
            mid = (A + B) / 2
            if float((mid - pc) @ (n_[t1] + n_[t2])) <= 0:       # 只看外凸稜線
                continue
            ns = max(3, min(12, int(Ln / 0.25)))
            S = A + (B - A) * np.linspace(0.05, 0.95, ns)[:, None]
            cov = sum(covered(s_, m, i) for s_ in S)
            n_edges += 1
            pm = per.setdefault(m, [0, 0, 0.0]); pm[0] += 1
            if cov / ns < th['min_cover_frac']:
                n_bad += 1; bad_len += Ln
                pm[1] += 1; pm[2] += Ln
                # V0.3.13（STREET_TRIM_V0313.md）：記下沒收邊稜線的幾何，給 anime_c_enhance.trim_parts 加角石／封邊條
                C.r16_edges.append(dict(A=A.copy(), B=B.copy(), n1=n_[t1].copy(), n2=n_[t2].copy(), part=i, mat=m))
                C.add('R16', mat=m, node=p['node'], edge_len=round(Ln, 2), at=[round(float(x), 2) for x in mid], count=1)
    C.stats['R16'] = dict(convex_edges=n_edges, untrimmed=n_bad, untrimmed_len_m=round(bad_len, 1),
                          per_mat={k: f'{v[1]}/{v[0]}（{v[2]:.0f} m）' for k, v in sorted(per.items())})


def r17_r19_r20(C):
    th17, th19, th20 = C.th('R17'), C.th('R19'), C.th('R20')
    for p in C.parts:
        if match(p['mat'], C.R['long_stone_materials']):
            L = float((p['hi'] - p['lo']).max())
            if L > th17['max_len_m']:
                C.add('R17', mat=p['mat'], node=p['node'], len_m=round(L, 2), at=[round(float(x), 2) for x in (p['lo'] + p['hi']) / 2])
        if match(p['mat'], C.R['cloth_materials']):
            _, ar = tri_normals(p['tris'])
            A = float(ar.sum())
            t = 2 * mesh_volume(p['tris']) / max(A, 1e-9)        # 薄板厚度 ≈ 2V／表面積（彎曲、下垂不影響）
            if A / 2 > th19['min_area_m2'] and t > th19['max_t_m'] and t * 10 < math.sqrt(A / 2):     # 只看「片狀」的布（麵粉袋這種實心不算）
                C.add('R19', mat=p['mat'], node=p['node'], thick_m=round(t, 4))
    r20_coplanar(C, th20)


def r20_coplanar(C, th20):
    """R20 共平面重疊（2026-12-14 V0.3.12 稽核重寫；使用者規則：「兩個面只能互相插入或者相交、覆蓋，不能在同一個座標位置疊起來」）。
    任何兩個三角形（不同零件，或同一零件裡的重複面）只要：
      1. 法線平行（|n1·n2| > cos(max_angle_deg)；同向＝會 z-fighting，反向＝背對背的零厚度面，兩種都算）
      2. 平面距離 < plane_tol_m（預設 1 mm）
      3. 互相蓋到（一個的重心落在另一個裡面，邊內縮 0.1 mm；只碰邊不算）且三角形面積 > min_overlap_m2
    就算一組共面。舊版（法線量化 50 格、距離量化後同一格才比）在量化格邊界會漏掉；同一零件內的重複面也不看 → 改成：
    三角形重心 KD 樹，以每個三角形「重心到最遠頂點」為半徑找候選，再逐對驗 1～3（向量化、分批）。
    白名單：規則表 R20.threshold.allow_pairs（材質樣式對），只給「刻意的」：使用者規定共面一律要修，預設空的。
    回報：part 對數（同零件重複面算 (a,a)）、三角形對數、同向／反向各幾對。"""
    from scipy.spatial import cKDTree
    T = C.allT
    n_, ar = tri_normals(T)
    tol = th20['plane_tol_m']; cmin = math.cos(math.radians(th20.get('max_angle_deg', 2.0)))
    ok = np.nonzero(ar > th20['min_overlap_m2'])[0]
    if len(ok) < 2:
        C.stats['R20'] = dict(pairs=0, tri_pairs=0); return
    cen = T.mean(1)
    rad = np.linalg.norm(T - cen[:, None, :], axis=2).max(1)
    tree = cKDTree(cen[ok])
    allow = th20.get('allow_pairs', [])
    pairs, tri_pairs, same, opp = {}, 0, 0, 0
    CH = 4000
    for s0 in range(0, len(ok), CH):
        idx = ok[s0:s0 + CH]
        nb = tree.query_ball_point(cen[idx], rad[idx] + 1e-6, return_sorted=False)
        I = np.repeat(idx, [len(x) for x in nb]); J = ok[np.concatenate([np.asarray(x, dtype=np.int64) for x in nb])] if len(nb) else np.zeros(0, np.int64)
        m = I != J
        I, J = I[m], J[m]
        dn = np.einsum('ij,ij->i', n_[I], n_[J])
        m = np.abs(dn) > cmin
        I, J, dn = I[m], J[m], dn[m]
        # J 的三個頂點都要在 I 的平面上（< tol）
        dv = np.abs(np.einsum('ikj,ij->ik', T[J] - T[I][:, :1, :], n_[I])).max(1)
        m = dv < tol
        I, J, dn = I[m], J[m], dn[m]
        if not len(I):
            continue
        # J 的重心在 I 裡面（邊內縮 0.1 mm）
        p = cen[J]; inn = np.ones(len(I), bool)
        for e in range(3):
            A_, B_ = T[I, e], T[I, (e + 1) % 3]
            ed = B_ - A_
            cr = np.cross(ed, p - A_)
            inn &= np.einsum('ij,ij->i', cr, n_[I]) > 1e-4 * np.linalg.norm(ed, axis=1)
        I, J, dn = I[inn], J[inn], dn[inn]
        for a_, b_, d_ in zip(C.owner[I].tolist(), C.owner[J].tolist(), dn.tolist()):
            k = (min(a_, b_), max(a_, b_))
            if allow and any(match(C.parts[k[0]]["mat"], [x]) and match(C.parts[k[1]]["mat"], [y]) or match(C.parts[k[0]]["mat"], [y]) and match(C.parts[k[1]]["mat"], [x]) for x, y in allow):
                continue
            tri_pairs += 1
            if d_ > 0: same += 1
            else: opp += 1
            e_ = pairs.setdefault(k, [0, 0])
            e_[0 if d_ > 0 else 1] += 1
    for (a_, b_), (ns, no) in sorted(pairs.items(), key=lambda kv: -sum(kv[1]))[:400]:
        pa, pb = C.parts[a_], C.parts[b_]
        C.add('R20', mats=[pa['mat'], pb['mat']], leaves=[pa.get('leaf', pa['node']), pb.get('leaf', pb['node'])], same_part=bool(a_ == b_),
              tri_same_dir=ns, tri_opposite=no, at=[round(float(x), 3) for x in (pa['lo'] + pa['hi']) / 2])
    C.stats['R20'] = dict(pairs=len(pairs), tri_pairs=tri_pairs, same_dir=same, opposite=opp,
                          same_part=sum(1 for k in pairs if k[0] == k[1]))


def inside_tri(p, tri, n, margin=1e-4):
    """p（已在三角形平面上）是否在三角形內（邊內縮 margin）"""
    for k in range(3):
        a, b = tri[k], tri[(k + 1) % 3]
        if float(np.cross(b - a, p - a) @ n) < margin * np.linalg.norm(b - a):
            return False
    return True


def score(C):
    w = C.R['weights']
    sev = {r['id']: r['severity'] for r in C.R['rules']}
    tot = 0.0
    by = {'high': 0, 'medium': 0, 'low': 0}
    per = {}
    for rid, L in C.issues.items():
        n = sum(x.get('count', 1) for x in L)
        if n == 0:
            continue
        by[sev[rid]] += n
        pen = min(w['cap'], n * w[sev[rid]])
        per[rid] = dict(n=n, penalty=round(pen, 2))
        tot += pen
    return round(max(0.0, 100 - tot), 1), by, per


def images_for(j, binb, glb_path):
    """材質名 → 顏色貼圖（PIL）＋ baseColorFactor"""
    from PIL import Image
    out = {}
    imgs = {}
    for m in j.get('materials', []):
        pbr = m.get('pbrMetallicRoughness', {})
        f = pbr.get('baseColorFactor', [1, 1, 1, 1])
        t = pbr.get('baseColorTexture')
        col = None; name = None
        if t is not None:
            src = j['textures'][t['index']].get('source')
            im = j['images'][src]
            name = im.get('name', f'img{src}')
            if src not in imgs:
                bv = j['bufferViews'][im['bufferView']]
                o = bv.get('byteOffset', 0)
                imgs[src] = Image.open(io.BytesIO(bytes(binb[o:o + bv['byteLength']])))
            col = imgs[src]
        out[base_mat(m.get('name', ''))] = dict(col=col, name=name, factor=f)
    return out


def write_report(C, src, out, sc, by, per):
    R = C.R
    lines = [f'# 場景寫實度檢查報告：{os.path.basename(src)}', '',
             f'- 檔案：`{src}`', f'- 時間：{time.strftime("%Y-%m-%d %H:%M")}', f'- 零件數：{len(C.parts)}、三角形：{len(C.allT)}',
             f'- **分數：{sc} / 100**（權重：high {R["weights"]["high"]}、medium {R["weights"]["medium"]}、low {R["weights"]["low"]}；每條最多扣 {R["weights"]["cap"]}）',
             f'- 問題件數：高 {by["high"]}、中 {by["medium"]}、低 {by["low"]}', '']
    if 'R01' in C.stats:
        s = C.stats['R01']
        lines += [f'- 懸空：{s["floating_parts"]} 個零件、{s["groups"]} 群；**真懸空 {s["true_floating"]} 群**（葉片／發光體另列）', '']
    lines += ['## 規則總表', '', '| 規則 | 名稱 | 嚴重度 | 件數 | 扣分 | 數字 |', '|---|---|---|---|---|---|']
    for r in R['rules']:
        rid = r['id']
        n = per.get(rid, {}).get('n', 0)
        st = C.stats.get(rid, '')
        lines.append(f'| {rid} | {r["name"]} | {r["severity"]} | {n} | {per.get(rid, {}).get("penalty", 0)} | {json.dumps(st, ensure_ascii=False)[:300] if st else ""} |')
    lines += ['', '## 各規則前 15 個問題', '']
    for r in R['rules']:
        L = C.issues.get(r['id'])
        if not L:
            continue
        lines += [f'### {r["id"]} {r["name"]}（{r["severity"]}）', '', f'門檻：`{json.dumps(r["threshold"], ensure_ascii=False)}`；來源：{r["source"]}；修法：{r["fix"]}', '']
        for x in [x for x in L if not x.get('more')][:15]:
            lines.append('- ' + json.dumps(x, ensure_ascii=False))
        if len(L) > 15:
            lines.append(f'- …共 {len(L)} 筆')
        lines.append('')
    if 'materials' in C.stats:
        lines += ['## 材質（反照率亮度 Y、貼圖 L* 標準差、飽和度）', '', '| 材質 | Y | L*σ | S | 貼圖 |', '|---|---|---|---|---|']
        for m, v in C.stats['materials'].items():
            lines.append(f'| {m} | {v["Y"]} | {v["Lstd"]} | {v["S"]} | {v["img"] or "—"} |')
    open(out + '.md', 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    js = dict(src=src, score=sc, by_severity=by, per_rule=per, stats=C.stats,
              issues={k: v[:400] for k, v in C.issues.items()})
    json.dump(js, open(out + '.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=lambda o: o.tolist() if hasattr(o, 'tolist') else str(o))


def cmd_audit(a):
    rules = json.load(open(a.rules or RULES_PATH, encoding='utf-8'))
    skip = set((a.skip or '').split(',')) - {''}
    t0 = time.time()
    images = {}
    if a.src.endswith('.glb'):
        meshes, j, binb = glb_meshes(a.src, leaf=True)
        parts = parts_from_meshes(meshes)
        images = images_for(j, binb, a.src)
        sem_p = a.sem or os.path.splitext(a.src)[0].replace('_m', '').replace('_l', '') + '.semantic.json'
    else:
        parts, d = parts_from_dump(a.src)
        sem_p = a.sem
        for m in d.get('materials', {}):
            images[m] = dict(col=None, name=d['materials'][m].get('lib'), factor=d['materials'][m].get('tint', (1, 1, 1)))
    sem = json.load(open(sem_p, encoding='utf-8')) if sem_p and os.path.exists(sem_p) else None
    anchors = json.load(open(a.anchors, encoding='utf-8')) if a.anchors else None
    print(f'讀檔 {len(parts)} 個零件（{time.time() - t0:.1f} s）', flush=True)
    C = Ctx(parts, rules, sem, anchors, images)
    steps = [('R01', r01_floating), ('R02', r02_buried), ('R03', r03_anchors), ('R04', r04_r05_uv), ('R06', r06_to_r10_shape),
             ('R11', r11_r12_semantic), ('R13', r13_to_r15_material), ('R16', r16_trim), ('R17', r17_r19_r20)]
    for rid, fn in steps:
        if rid in skip or (a.fast and rid in ('R01', 'R16')):
            continue
        t1 = time.time()
        fn(C)
        print(f'  {rid} {fn.__name__} {time.time() - t1:.1f} s', flush=True)
    sc, by, per = score(C)
    out = a.out or os.path.splitext(a.src)[0] + '_realism'
    write_report(C, a.src, out, sc, by, per)
    print(f'分數 {sc}／100  高 {by["high"]}、中 {by["medium"]}、低 {by["low"]}  真懸空 {C.stats.get("R01", {}).get("true_floating")}  → {out}.md')


# ═════════════════════════ dump（不開 Blender 重跑產生程式） ═════════════════════════
def cmd_dump(a):
    sys.path.insert(0, os.path.join(HERE, 'stub'))
    sys.path.insert(0, HERE)
    gdir = os.path.dirname(os.path.abspath(a.gen))
    sys.path.insert(0, gdir)
    import importlib
    mod = importlib.import_module(os.path.splitext(os.path.basename(a.gen))[0])
    import lib as L
    mod.build_all()
    from mathutils import Vector
    parts = {}
    for key, ac in L.ACC.items():
        node = f'street_{key[1]}' if key[0] == 'seg' else key[1]
        for f, mn, sm, gid, fuv, pid, tg in ac.f:
            P = [ac.v[i] for i in f]
            n = (P[1] - P[0]).cross(P[2] - P[0])
            if n.length < 1e-12 and len(P) > 3:
                n = (P[2] - P[0]).cross(P[3] - P[0])
            n = n.normalized() if n.length > 1e-12 else Vector((0, 1, 0))
            tile = L.MATS[mn]['tile']
            UV = [(u / tile, v / tile) for u, v in fuv] if fuv is not None else L.face_uv(P, n, gid, mn)
            pr = parts.setdefault(pid, dict(node=node, mat=mn, tag=tg, tris=[], uv=[]))
            for k in range(1, len(P) - 1):
                pr['tris'].append([list(P[0]), list(P[k]), list(P[k + 1])])
                pr['uv'].append([list(UV[0]), list(UV[k]), list(UV[k + 1])])
    mats = {k: dict(lib=v['lib'], tint=list(v['tint']), tile=v['tile']) for k, v in L.MATS.items()}
    js = dict(parts=list(parts.values()), materials=mats)
    json.dump(js, open(a.out, 'w', encoding='utf-8'), separators=(',', ':'), default=float)
    print('零件', len(parts), '→', a.out)


# ═════════════════════════ finalize／lowfi（glb 後處理） ═════════════════════════
class Builder:
    """重新打包 glb buffer：每個 accessor 的資料重新放進新的 bufferView（4 byte 對齊）"""
    def __init__(s):
        s.buf = bytearray(); s.views = []; s.accs = []

    def add(s, arr, ctype, typ, target=None, normalized=False, minmax=False, stride=None):
        arr = np.ascontiguousarray(arr)
        raw = arr.tobytes()
        while len(s.buf) % 4:
            s.buf.append(0)
        off = len(s.buf)
        s.buf += raw
        bv = dict(buffer=0, byteOffset=off, byteLength=len(raw))
        if target:
            bv['target'] = target
        if stride:
            bv['byteStride'] = stride
        s.views.append(bv)
        a = dict(bufferView=len(s.views) - 1, componentType=ctype, count=int(arr.shape[0]), type=typ)
        if normalized:
            a['normalized'] = True
        if minmax:
            a['min'] = arr.reshape(arr.shape[0], -1).min(0).tolist(); a['max'] = arr.reshape(arr.shape[0], -1).max(0).tolist()
        s.accs.append(a)
        return len(s.accs) - 1

    def add_raw(s, data):
        while len(s.buf) % 4:
            s.buf.append(0)
        off = len(s.buf)
        s.buf += data
        s.views.append(dict(buffer=0, byteOffset=off, byteLength=len(data)))
        return len(s.views) - 1


def drop_small_tris(P, I, thr):
    """刪掉外框對角線 < thr 的小零件（焊接連通成分）"""
    if thr <= 0 or len(I) == 0:
        return I
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    key = np.round(P / WELD).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.ravel(); J = inv[I]; nv = inv.max() + 1
    r = np.concatenate([J[:, 0], J[:, 1]]); c = np.concatenate([J[:, 1], J[:, 2]])
    _, lab = connected_components(coo_matrix((np.ones(len(r)), (r, c)), shape=(nv, nv)), directed=False)
    tl = lab[J[:, 0]]
    V = P[I].reshape(-1, 3)
    lo = np.full((lab.max() + 1, 3), np.inf); hi = np.full((lab.max() + 1, 3), -np.inf)
    np.minimum.at(lo, np.repeat(tl, 3), V); np.maximum.at(hi, np.repeat(tl, 3), V)
    big = np.linalg.norm(hi - lo, axis=1) >= thr
    return I[big[tl]]


def rewrite(j, binb, out, alpha=(), double=(), quantize=False, drop_small=0.0, drop_mats=(), lowfi=False, images=None, flat_drop=False, keep_small_mats=()):
    """通用 glb 重寫：材質旗標、刪小零件／刪材質、低畫質換純色＋頂點色、量化。回傳新 (j, buf)"""
    B = Builder()
    mats = j.get('materials', [])
    mname = [m.get('name', '') for m in mats]
    for m in mats:
        n = base_mat(m.get('name', ''))
        if match(n, alpha):
            m['alphaMode'] = 'MASK'; m['alphaCutoff'] = 0.5; m['doubleSided'] = True
        if match(n, double):
            m['doubleSided'] = True
    keep_tex = not lowfi
    if lowfi:
        for i, m in enumerate(mats):
            pbr = m.setdefault('pbrMetallicRoughness', {})
            f = np.array(pbr.get('baseColorFactor', [1, 1, 1, 1]), float)
            im = (images or {}).get(base_mat(m.get('name', '')), {})
            if im.get('col') is not None:
                mean, _, _ = tex_stats(im['col'])
                f[:3] = f[:3] * mean
            pbr['baseColorFactor'] = [round(float(x), 4) for x in f]
            for k in ('baseColorTexture', 'metallicRoughnessTexture'):
                pbr.pop(k, None)
            for k in ('normalTexture', 'occlusionTexture', 'emissiveTexture'):
                m.pop(k, None)
            pbr['roughnessFactor'] = pbr.get('roughnessFactor', 0.85) if 'metallicRoughnessTexture' not in pbr else 0.85
            pbr['metallicFactor'] = min(pbr.get('metallicFactor', 0.0), 0.3)
            if m.get('alphaMode') == 'MASK':
                m['_drop'] = True
        j.pop('textures', None); j.pop('images', None); j.pop('samplers', None)
    # 每個網格：重新寫 primitive
    meshes_q = {}
    for mi, me in enumerate(j['meshes']):
        newp = []
        allP = []
        for p in me['primitives']:
            matn = base_mat(mname[p['material']]) if p.get('material') is not None else ''
            if (lowfi and p.get('material') is not None and mats[p['material']].get('_drop')) or match(matn, drop_mats):
                continue
            P = acc(j, binb, p['attributes']['POSITION'])
            I = acc(j, binb, p['indices']).astype(np.int64).reshape(-1, 3)
            # V0.3.10 整合：keep_small_mats 的材質不刪小零件。原因：工藝品店後牆的齒輪靠 5 cm 的 gilt 齒互相咬合、城門鐵件靠小鐵片貼門，
            #   中／低畫質刪小零件後齒輪、鐵件跟支撐分開 → 執行期 audit 出現 13～24 群「真懸空」（間隙 5.5～8.4 mm）。
            if not match(matn, keep_small_mats):
                I = drop_small_tris(P, I, drop_small)
            if len(I) == 0:
                continue
            used = np.unique(I)
            remap = -np.ones(len(P), np.int64); remap[used] = np.arange(len(used))
            I = remap[I]
            attrs = {k: acc(j, binb, v)[used] for k, v in p['attributes'].items() if k in ('POSITION', 'NORMAL', 'TEXCOORD_0')}
            if lowfi:
                attrs.pop('TEXCOORD_0', None)
            if flat_drop and 'NORMAL' in attrs:
                attrs, I = drop_flat_normals(attrs, I)
            newp.append((p, attrs, I))
            allP.append(attrs['POSITION'])
        if not newp:
            me['primitives'] = []
            continue
        AP = np.concatenate(allP)
        lo, hi = AP.min(0), AP.max(0)
        meshes_q[mi] = (lo, hi)
        prims = []
        for p, attrs, I in newp:
            P = attrs['POSITION']; N = attrs.get('NORMAL')
            na = {}
            if quantize:
                ext = np.maximum(hi - lo, 1e-6)
                q = np.round((P - (lo + hi) / 2) / (ext / 2) * 32767).clip(-32767, 32767).astype(np.int16)
                q4 = np.zeros((len(q), 4), np.int16); q4[:, :3] = q
                na['POSITION'] = B.add(q4, 5122, 'VEC3', 34962, normalized=True, stride=8)
                # glTF 規格：normalized 整數 accessor 的 min/max 要寫「原始整數值」（GLTFLoader 會自己乘 1/32767 算包圍盒；
                # 第一版寫成 −1～1 → 包圍盒縮成一個點 → three.js 視錐剔除把整條街剔掉，只剩獨立物件）
                B.accs[na['POSITION']]['min'] = [int(v) for v in q.min(0)]; B.accs[na['POSITION']]['max'] = [int(v) for v in q.max(0)]
                if N is not None:
                    S = ext / 2
                    nq = N * S
                    nq /= np.maximum(np.linalg.norm(nq, axis=1, keepdims=True), 1e-12)
                    n4 = np.zeros((len(nq), 4), np.int8); n4[:, :3] = np.round(nq * 127).clip(-127, 127)
                    na['NORMAL'] = B.add(n4, 5120, 'VEC3', 34962, normalized=True, stride=4)
            else:
                na['POSITION'] = B.add(P.astype(np.float32), 5126, 'VEC3', 34962, minmax=True)
                if N is not None:
                    na['NORMAL'] = B.add(N.astype(np.float32), 5126, 'VEC3', 34962)
            if 'TEXCOORD_0' in attrs:
                UV = attrs['TEXCOORD_0']
                if quantize:
                    # 每個 UV 島（相連三角形）各自平移整數張（貼圖會重複，畫面完全一樣），再用材質共用的 KHR_texture_transform 縮放
                    UV = shift_islands(UV, I)
                    m = mats[p['material']]
                    sc_ = m.setdefault('_uvq', [0.0])
                    sc_[0] = max(sc_[0], float(np.abs(UV).max()) + 1e-6)
                    na['TEXCOORD_0'] = ('UVQ', UV, p['material'])
                else:
                    na['TEXCOORD_0'] = B.add(UV.astype(np.float32), 5126, 'VEC2', 34962)
            if lowfi:
                col = shade_zones(P)
                na['COLOR_0'] = B.add(col, 5121, 'VEC4', 34962, normalized=True)
            idx = I.astype(np.uint16 if len(P) < 65536 else np.uint32).ravel()
            ia = B.add(idx, 5123 if idx.dtype == np.uint16 else 5125, 'SCALAR', 34963)
            prims.append(dict(attributes=na, indices=ia, material=p.get('material'), mode=4))
        me['primitives'] = prims
    # UV 量化（每個材質一個縮放）
    if quantize:
        for me in j['meshes']:
            for pr in me['primitives']:
                t = pr['attributes'].get('TEXCOORD_0')
                if isinstance(t, tuple):
                    _, UV, mi = t
                    S = mats[mi]['_uvq'][0]
                    q = np.round(UV / S * 32767).clip(-32767, 32767).astype(np.int16)
                    pr['attributes']['TEXCOORD_0'] = B.add(q, 5122, 'VEC2', 34962, normalized=True)
        for m in mats:
            if '_uvq' in m:
                S = m.pop('_uvq')[0]
                tt = {'scale': [S, S], 'offset': [0, 0]}
                pbr = m.get('pbrMetallicRoughness', {})
                for ti in [pbr.get('baseColorTexture'), pbr.get('metallicRoughnessTexture'), m.get('normalTexture'), m.get('occlusionTexture'), m.get('emissiveTexture')]:
                    if ti is not None:
                        ti.setdefault('extensions', {})['KHR_texture_transform'] = dict(tt)
        # 位置反量化：每個網格節點加一個子節點（平移＋縮放），原節點名稱、變換不動（遊戲用名稱找物件）
        newnodes = []
        for ni, n in enumerate(j['nodes']):
            if 'mesh' in n and n['mesh'] in meshes_q:
                lo, hi = meshes_q[n['mesh']]
                ch = dict(name=n.get('name', '') + '_q', mesh=n.pop('mesh'), translation=((lo + hi) / 2).tolist(), scale=(np.maximum(hi - lo, 1e-6) / 2).tolist())
                newnodes.append((ni, ch))
        for ni, ch in newnodes:
            j['nodes'].append(ch)
            j['nodes'][ni].setdefault('children', []).append(len(j['nodes']) - 1)
        for k in ('extensionsUsed', 'extensionsRequired'):
            L = j.setdefault(k, [])
            for e in ('KHR_mesh_quantization', 'KHR_texture_transform') if k == 'extensionsUsed' else ('KHR_mesh_quantization',):
                if e not in L:
                    L.append(e)
    for m in mats:
        m.pop('_drop', None); m.pop('_uvq', None)
    # 貼圖照抄
    if keep_tex:
        for im in j.get('images', []):
            bv = j['bufferViews'][im['bufferView']]
            o = bv.get('byteOffset', 0)
            im['bufferView'] = B.add_raw(bytes(binb[o:o + bv['byteLength']]))
    j['bufferViews'] = B.views
    j['accessors'] = B.accs
    j['buffers'] = [dict(byteLength=len(B.buf))]
    # 拿掉空網格的節點引用
    for n in j['nodes']:
        if 'mesh' in n and not j['meshes'][n['mesh']]['primitives']:
            n.pop('mesh')
    save_glb(out, j, B.buf)
    return j, B.buf


FLAT_FRAC = [1.0]      # --flat-frac：平面三角形比例 ≥ 這個就整個 primitive 改平面著色（中畫質可設 0.7：少數圓柱變成有稜角）


def drop_flat_normals(attrs, I):
    """整個 primitive 都是平面著色（每個角的法線＝所在三角形的面法線）→ 不存法線、把位置＋UV 相同的頂點合併。
    three.js GLTFLoader 遇到沒有 NORMAL 的 primitive 會自動用 flatShading（片段著色器用導數算面法線），畫面一樣，
    頂點數少 30～50%、每頂點再省 4 bytes。有任何平滑面（圓柱、球）的 primitive 不動。"""
    P, N = attrs['POSITION'], attrs['NORMAL']
    T = P[I]
    fn = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    ln = np.linalg.norm(fn, axis=1)
    ok = ln > 1e-12
    fn[ok] /= ln[ok][:, None]
    vn = N[I]
    dots = np.einsum('tkc,tc->tk', vn[ok], fn[ok])
    if len(dots) == 0 or (dots.min(1) > 0.9994).mean() < FLAT_FRAC[0]:      # 平面三角形（2° 內）比例不夠
        return attrs, I
    keys = [np.round(P / 1e-4).astype(np.int64)]
    if 'TEXCOORD_0' in attrs:
        keys.append(np.round(attrs['TEXCOORD_0'] / 1e-5).astype(np.int64))
    K = np.concatenate(keys, 1)
    _, first, inv = np.unique(K, axis=0, return_index=True, return_inverse=True)
    inv = inv.ravel()
    out = {k: v[first] for k, v in attrs.items() if k != 'NORMAL'}
    return out, inv[I]


def shift_islands(UV, I):
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    n = len(UV)
    r = np.concatenate([I[:, 0], I[:, 1]]); c = np.concatenate([I[:, 1], I[:, 2]])
    _, lab = connected_components(coo_matrix((np.ones(len(r)), (r, c)), shape=(n, n)), directed=False)
    lo = np.full((lab.max() + 1, 2), np.inf)
    np.minimum.at(lo, lab, UV)
    sh = np.floor(lo)
    out = UV - sh[lab]
    # 島的中心移到 0 附近（範圍更小）
    hi = np.full((lab.max() + 1, 2), -np.inf)
    np.maximum.at(hi, lab, out)
    mid = np.floor((hi + 0) / 2)
    return out - mid[lab]


def shade_zones(P):
    """低畫質的頂點色明暗分區：牆底 0～0.3 m 濺水帶 ×0.82、0.3～0.6 m 漸變；高處（屋頂、簷下）不動"""
    y = P[:, 1]
    k = np.clip((y - 0.0) / 0.6, 0, 1)
    v = 0.82 + 0.18 * k
    c = np.stack([v, v * 0.99, v * 0.97, np.ones_like(v)], 1)
    return np.round(c * 255).astype(np.uint8)


def cmd_finalize(a):
    FLAT_FRAC[0] = a.flat_frac
    j, binb = load_glb(a.src)
    alpha = (a.alpha or '').split(',') if a.alpha else []
    double = (a.double or '').split(',') if a.double else []
    dm = (a.drop_mats or '').split(',') if a.drop_mats else []
    rewrite(j, binb, a.dst, alpha=alpha, double=double, quantize=a.quantize, drop_small=a.drop_small, drop_mats=dm, flat_drop=a.flat,
            keep_small_mats=(a.keep_small_mats or '').split(',') if a.keep_small_mats else [])
    print(a.dst, round(os.path.getsize(a.dst) / 1048576, 2), 'MiB')


def cmd_lowfi(a):
    FLAT_FRAC[0] = 0.6
    j, binb = load_glb(a.src)
    imgs = images_for(j, binb, a.src)
    rewrite(j, binb, a.dst, quantize=a.quantize, drop_small=a.drop_small, lowfi=True, images=imgs, flat_drop=True,
            drop_mats=(a.drop_mats or '').split(',') if a.drop_mats else [],
            keep_small_mats=(a.keep_small_mats or '').split(',') if a.keep_small_mats else [])
    print(a.dst, round(os.path.getsize(a.dst) / 1048576, 2), 'MiB')


def main():
    ap = argparse.ArgumentParser(description='場景寫實度檢查＋後處理')
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('audit'); p.add_argument('src'); p.add_argument('--sem'); p.add_argument('--anchors'); p.add_argument('--rules')
    p.add_argument('--out'); p.add_argument('--skip'); p.add_argument('--fast', action='store_true')
    p = sp.add_parser('dump'); p.add_argument('gen'); p.add_argument('out')
    p = sp.add_parser('finalize'); p.add_argument('src'); p.add_argument('dst'); p.add_argument('--alpha'); p.add_argument('--double')
    p.add_argument('--quantize', action='store_true'); p.add_argument('--drop-small', type=float, default=0.0); p.add_argument('--drop-mats')
    p.add_argument('--flat', action='store_true', help='平面著色的 primitive 不存法線並合併頂點（three.js 自動 flatShading）')
    p.add_argument('--flat-frac', type=float, default=1.0)
    p.add_argument('--keep-small-mats', help='這些材質的小零件不刪（逗號分隔；V0.3.10：gilt,iron＝齒輪齒、鐵件，刪了會懸空）')
    p = sp.add_parser('lowfi'); p.add_argument('src'); p.add_argument('dst'); p.add_argument('--drop-small', type=float, default=0.08)
    p.add_argument('--quantize', action='store_true'); p.add_argument('--drop-mats')
    p.add_argument('--keep-small-mats', help='這些材質的小零件不刪（同 finalize）')
    a = ap.parse_args()
    dict(audit=cmd_audit, dump=cmd_dump, finalize=cmd_finalize, lowfi=cmd_lowfi)[a.cmd](a)


if __name__ == '__main__':
    main()
