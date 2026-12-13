# -*- coding: utf-8 -*-
"""
fix_wood.py —— 場景木頭物件「木紋方向」檢查＋修正工具（商店街 street.glb / street_m.glb）

【用途】
  《符文劍》商店街（assets/models/street/street.glb，由 street/src/build_street.py 在 Blender 產生）的 UV
  是「牆面投影」：lib.py 的 _uv() 對所有材質一律這樣算 ——
    - 水平面（頂面、底面）：U＝X、V＝Z（three.js 座標，Z＝跨街方向）
    - 其他面（直立面）    ：U＝沿牆水平方向、V＝垂直向上
  木頭貼圖（plank / darkwood / bark）的木紋都沿著貼圖的 V 方向（本工具 grain 指令量過，見下）。
  結果：直立的柱子、門板、木桶板條對了，但所有「橫放」的木頭 —— 沿街的橫樑、窗台、層板、桌面、長椅、
  柵欄橫條、木屋的橫向圓木牆、倒在路上的枯樹幹 —— 木紋全部變成「橫著切過木材」（垂直於纖維），不符合真實。
  本工具逐個面找出「這個零件的長軸」，木紋跟長軸夾角 > 30° 的面就重新投影 UV，讓木紋沿著長軸。

【為什麼不用 Blender 重新匯出】
  直接改 glb 裡的 TEXCOORD_0（UV）數字，其他東西（頂點、法線、材質、貼圖、節點名稱、Empty、anchors）
  一個位元組都不動；不用開 Blender（不佔筆電重工作名額、不會閃退），也不會因為重新匯出改掉材質設定。
  ※ 如果以後用 build_street.py 重新產生 street.glb，要再跑一次本工具（或把同樣的邏輯搬進 lib.py 的 _uv）。

【用法】（在專案根目錄；只需要 numpy、Pillow）
  python assets/models/src_scene/fix_wood.py grain  <貼圖...>            # 量貼圖木紋沿 U 還是 V
  python assets/models/src_scene/fix_wood.py audit  <in.glb> [--json 輸出.json]   # 只檢查、不改
  python assets/models/src_scene/fix_wood.py fix    <in.glb> <out.glb> [--json 輸出.json]  # 修正並寫出
  python assets/models/src_scene/fix_wood.py endtex <輸出資料夾> <1024|512>            # 程式畫年輪貼圖 endgrain_col/nor/orm.jpg
  python assets/models/src_scene/fix_wood.py endgrain <in.glb> <out.glb> <年輪貼圖資料夾> [--json]  # 端面改用年輪材質（先 fix 再 endgrain）
  修前修後對照圖是用遊戲本身的 fx3d/town.js＋glb 在無頭瀏覽器算的（見 docs/experiments/WOOD_AUDIT.md 第 6 節）。
  修 street.glb 與 street_m.glb 兩份（幾何相同、貼圖解析度不同），原檔先備份到 old/V0.3.9/。

【判斷規則（每個數字的理由）】
  1. 木頭材質：wood、beam、floor、logwood、bark、shut_*（全部用 plank／darkwood／bark 貼圖）。
     woodend（圓木切面）是「端面」，真實應該看到年輪，不是木紋 → 不改，報告列為待辦（沒有年輪貼圖）。
  2. 面＝共平面、共用邊的三角形合成的多邊形（一個方木的一個側面、一片木板的正面）。
     零件＝共用頂點相連的所有面（一根樑、一片板、一個木桶）。
  3. 這個面該有的木紋方向 g：
     a) 面本身是長條（最小外接矩形長寬比 ≥ 1.4）→ g＝面的長邊方向。
        （方木側面、木板正面、圓柱的側面長條都屬於這種；1.4 是「明顯是長條」的門檻，比它方的不硬判）
     b) 面接近正方形，但零件是長條（主軸長度 ≥ 1.8 × 次軸）且長軸不垂直於這個面 → g＝零件長軸投影到面上。
     c) 面接近正方形、零件的長軸又垂直於這個面 → 這是端面（截面），真實是年輪 → 不改。
     d) 都不是（例如方形招牌、正方形木箱面）→ 任何方向都合理 → 不改。
     e) 例外：logwood（木屋外牆，LAYOUT 寫的是圓木屋）是橫疊的圓木，直立面一律水平木紋
        （門窗洞把牆切成很多窄直條，用 a) 會被判成直紋 → 第一版修完看圖發現不對，加了這條）。
  4. 現在的木紋方向：貼圖木紋沿 V，所以 3D 木紋＝「U 不變」的方向＝ n × ∇u（∇u＝U 在面上的梯度）。
  5. 夾角 > 30° 判定為錯（使用者規格）。
  6. 修正：新 UV  u＝P·(n×g)/跨紋長度、v＝P·g/順紋長度；兩個長度沿用這個面原本的貼圖比例
     （= 材質原本的 tile：plank 1.6 m、darkwood 1.2 m、logwood 1.3 m、bark 1.6 m 一張圖），
     所以紋路粗細不變、只轉方向；每個零件加一個固定的隨機位移（種子＝零件編號），相鄰的樑不會長得一模一樣。
"""
import json
import struct
import sys
import math
import random

import numpy as np

WOOD_MATS = {'wood', 'beam', 'floor', 'logwood', 'bark', 'wood_dark', 'gate_wood'}      # 加上 shut_* 開頭的（wood_dark、gate_wood：2026-12-14 場景寫實修正新增）
END_MATS = {'woodend'}
HORIZ_MATS = {'logwood'}                                       # 直立面木紋一律水平的材質（橫疊圓木牆）                                          # 端面材質（不改，只報告）
ANG_BAD = 30.0          # 夾角門檻（度）
FACE_RATIO = 1.4        # 面算「長條」的長寬比
PART_RATIO = 1.8        # 零件算「長條」的長寬比
END_COS = 0.8           # 零件長軸跟面法線的 |cos| 大於這個 → 端面
WELD = 1e-4             # 焊接頂點的容差（公尺）


def is_wood(name):
    if name.endswith('_end'):          # endgrain 加的年輪材質（端面），不是順紋木頭
        return False
    return name in WOOD_MATS or name.startswith('shut_')


# ───────────────────────── glb 讀寫 ─────────────────────────
def load_glb(path):
    b = open(path, 'rb').read()
    assert b[:4] == b'glTF'
    jl = struct.unpack('<I', b[12:16])[0]
    j = json.loads(b[20:20 + jl].decode('utf-8'))
    o = 20 + jl
    bl = struct.unpack('<I', b[o:o + 4])[0]
    assert b[o + 4:o + 8] == b'BIN\x00'
    return j, bytearray(b[o + 8:o + 8 + bl])


def save_glb(path, j, binb):
    js = json.dumps(j, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    js += b' ' * ((4 - len(js) % 4) % 4)
    binb = bytes(binb) + b'\x00' * ((4 - len(binb) % 4) % 4)
    total = 12 + 8 + len(js) + 8 + len(binb)
    with open(path, 'wb') as f:
        f.write(struct.pack('<4sII', b'glTF', 2, total))
        f.write(struct.pack('<I4s', len(js), b'JSON')); f.write(js)
        f.write(struct.pack('<I4s', len(binb), b'BIN\x00')); f.write(binb)


CT = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}


def acc_view(j, binb, ai):
    """回傳 (numpy 陣列複本, 位元組位置, 每筆 stride)"""
    a = j['accessors'][ai]
    bv = j['bufferViews'][a['bufferView']]
    dt = np.dtype(CT[a['componentType']])
    n = NC[a['type']]
    off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    stride = bv.get('byteStride') or dt.itemsize * n
    raw = np.frombuffer(binb, dtype=np.uint8, count=stride * (a['count'] - 1) + dt.itemsize * n, offset=off)
    arr = np.lib.stride_tricks.as_strided(raw, shape=(a['count'], dt.itemsize * n), strides=(stride, 1))
    arr = np.ascontiguousarray(arr).view(dt).reshape(a['count'], n)
    return arr.copy(), off, stride


def write_acc(binb, off, stride, arr):
    arr = np.ascontiguousarray(arr.astype(np.float32))
    rb = arr.tobytes()
    w = arr.shape[1] * 4
    if stride == w:
        binb[off:off + len(rb)] = rb
    else:
        for i in range(arr.shape[0]):
            binb[off + i * stride:off + i * stride + w] = rb[i * w:(i + 1) * w]


def repack(j, binb, repl):
    """把 repl（accessor → 新陣列）寫進去，整個 BIN 重新排（每段 4 位元組對齊），其他資料原樣搬過去"""
    bv_of = {}
    for ai, arr in repl.items():
        a = j['accessors'][ai]
        assert a.get('byteOffset', 0) == 0, '這個 accessor 跟別人共用 bufferView，不支援'
        bv_of[a['bufferView']] = ai
    out = bytearray()
    for bi, bv in enumerate(j['bufferViews']):
        if bi in bv_of:
            ai = bv_of[bi]; a = j['accessors'][ai]; arr = repl[ai]
            if a['type'] == 'SCALAR':
                if arr.max() > 65535 or a['componentType'] == 5125:
                    data = arr.astype(np.uint32).tobytes(); a['componentType'] = 5125
                else:
                    data = arr.astype(np.uint16).tobytes()
            else:
                data = np.ascontiguousarray(arr.astype(np.float32)).tobytes()
                bv.pop('byteStride', None)
            a['count'] = int(arr.shape[0])
            if 'min' in a:
                a['min'] = [float(x) for x in np.atleast_1d(arr.min(0))]; a['max'] = [float(x) for x in np.atleast_1d(arr.max(0))]
                if a['type'] == 'SCALAR':
                    a['min'] = [int(a['min'][0])]; a['max'] = [int(a['max'][0])]
        else:
            o = bv.get('byteOffset', 0); data = bytes(binb[o:o + bv['byteLength']])
        out += bytes(((4 - len(out) % 4) % 4))   # 補 0 對齊
        bv['byteOffset'] = len(out); bv['byteLength'] = len(data)
        out += data
    j['buffers'][0]['byteLength'] = len(out)
    return out


def gc(j, binb):
    """刪掉沒人用的 accessor／bufferView（endgrain 換掉的舊索引），BIN 重新排；回傳新 BIN"""
    used = set()
    for m in j['meshes']:
        for p in m['primitives']:
            used.update(p['attributes'].values()); used.add(p['indices'])
    amap = {}
    accs = []
    for i, a in enumerate(j['accessors']):
        if i in used:
            amap[i] = len(accs); accs.append(a)
    for m in j['meshes']:
        for p in m['primitives']:
            p['attributes'] = {k: amap[v] for k, v in p['attributes'].items()}; p['indices'] = amap[p['indices']]
    j['accessors'] = accs
    vused = sorted(set(a['bufferView'] for a in accs) | set(im['bufferView'] for im in j['images'] if 'bufferView' in im))
    vmap = {}; views = []; out = bytearray()
    for vi in vused:
        bv = dict(j['bufferViews'][vi]); o = bv.get('byteOffset', 0)
        data = bytes(binb[o:o + bv['byteLength']])
        out += bytes((4 - len(out) % 4) % 4)
        bv['byteOffset'] = len(out); out += data
        vmap[vi] = len(views); views.append(bv)
    for a in accs:
        a['bufferView'] = vmap[a['bufferView']]
    for im in j['images']:
        if 'bufferView' in im:
            im['bufferView'] = vmap[im['bufferView']]
    j['bufferViews'] = views
    j['buffers'][0]['byteLength'] = len(out)
    return out


def quat_mat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def node_mats(j):
    """mesh 編號 → [(節點名稱, 4x4 世界矩陣)]（本場景節點都在最上層）"""
    out = {}

    def walk(ni, M):
        n = j['nodes'][ni]
        L = np.eye(4)
        if 'matrix' in n:
            L = np.array(n['matrix']).reshape(4, 4).T
        else:
            S = np.diag(n.get('scale', [1, 1, 1]) + [1])
            R = np.eye(4); R[:3, :3] = quat_mat(n.get('rotation', [0, 0, 0, 1]))
            T = np.eye(4); T[:3, 3] = n.get('translation', [0, 0, 0])
            L = T @ R @ S
        W = M @ L
        if 'mesh' in n:
            out.setdefault(n['mesh'], []).append((n.get('name', ''), W))
        for c in n.get('children', []):
            walk(c, W)
    for sc in j['scenes']:
        for ni in sc['nodes']:
            walk(ni, np.eye(4))
    return out


# ───────────────────────── 幾何分析 ─────────────────────────
class UF:
    def __init__(s, n):
        s.p = np.arange(n)

    def f(s, a):
        p = s.p
        r = a
        while p[r] != r:
            r = p[r]
        while p[a] != r:
            p[a], a = r, p[a]
        return r

    def u(s, a, b):
        a, b = s.f(a), s.f(b)
        if a != b:
            s.p[max(a, b)] = min(a, b)


def min_rect(pts2):
    """平面點的最小外接矩形（用每條凸包邊方向試）：回傳 (長邊方向2D, 長, 短)"""
    best = None
    P = pts2 - pts2.mean(0)
    n = len(P)
    dirs = []
    for i in range(n):
        for k in range(i + 1, n):
            d = P[k] - P[i]
            L = np.hypot(*d)
            if L > 1e-6:
                dirs.append(d / L)
    for d in dirs:
        e = np.array([-d[1], d[0]])
        a = P @ d; b = P @ e
        ea, eb = a.max() - a.min(), b.max() - b.min()
        area = ea * eb
        if best is None or area < best[0] - 1e-9:
            best = (area, d if ea >= eb else e, max(ea, eb), min(ea, eb))
    if best is None:
        return np.array([1.0, 0.0]), 0.0, 0.0
    return best[1], best[2], best[3]


def analyze(P, UV, I, horiz=False):
    """P：頂點 (n,3) 本地座標；UV (n,2)；I：三角形 (m,3)。回傳每個三角形與每個面的分析結果"""
    m = len(I)
    key = np.round(P / WELD).astype(np.int64)
    _, wid = np.unique(key, axis=0, return_inverse=True)
    wid = wid.reshape(-1)
    W = wid[I]                                  # 焊接後的三角形頂點編號
    A, B, C = P[I[:, 0]], P[I[:, 1]], P[I[:, 2]]
    nrm = np.cross(B - A, C - A)
    area2 = np.linalg.norm(nrm, axis=1)
    nrm = nrm / np.maximum(area2, 1e-12)[:, None]
    # 面：共用邊＋共平面
    uf = UF(m)
    edge = {}
    for t in range(m):
        if area2[t] < 1e-10:
            continue
        for a, b in ((0, 1), (1, 2), (2, 0)):
            k = (min(W[t, a], W[t, b]), max(W[t, a], W[t, b]))
            edge.setdefault(k, []).append(t)
    for ts in edge.values():
        for i in range(len(ts)):
            for k in range(i + 1, len(ts)):
                if nrm[ts[i]] @ nrm[ts[k]] > 0.9995:
                    uf.u(ts[i], ts[k])
    face = np.array([uf.f(t) for t in range(m)])
    # 零件：共用（焊接後）頂點
    nv = wid.max() + 1
    uv_ = UF(nv)
    for t in range(m):
        uv_.u(W[t, 0], W[t, 1]); uv_.u(W[t, 0], W[t, 2])
    part = np.array([uv_.f(W[t, 0]) for t in range(m)])
    # 零件主軸（PCA，用焊接後的不重複頂點）
    pinfo = {}
    for pid in np.unique(part):
        vs = np.unique(W[part == pid])
        Q = np.zeros((len(vs), 3))
        Q[:] = [P[np.where(wid == v)[0][0]] for v in vs]
        c = Q.mean(0)
        if len(Q) >= 3:
            ev, evec = np.linalg.eigh(np.cov((Q - c).T))
            axes = evec[:, ::-1].T
        else:
            axes = np.eye(3)
        ext = np.array([(Q @ a).max() - (Q @ a).min() for a in axes])
        o = np.argsort(-ext)
        axes, ext = axes[o], ext[o]
        pinfo[pid] = dict(c=c, axis=axes[0], axes=axes, ext=ext, lo=Q.min(0), hi=Q.max(0), ntri=int((part == pid).sum()))
    # 每個三角形目前的木紋方向（貼圖木紋沿 V → 3D 木紋＝n×∇u）與貼圖比例
    e1, e2 = B - A, C - A
    du1 = UV[I[:, 1], 0] - UV[I[:, 0], 0]; du2 = UV[I[:, 2], 0] - UV[I[:, 0], 0]
    dv1 = UV[I[:, 1], 1] - UV[I[:, 0], 1]; dv2 = UV[I[:, 2], 1] - UV[I[:, 0], 1]
    g11 = (e1 * e1).sum(1); g12 = (e1 * e2).sum(1); g22 = (e2 * e2).sum(1)
    det = g11 * g22 - g12 * g12
    det = np.where(np.abs(det) < 1e-14, 1e-14, det)

    def grad(d1, d2):
        a = (g22 * d1 - g12 * d2) / det
        b = (g11 * d2 - g12 * d1) / det
        return a[:, None] * e1 + b[:, None] * e2
    gu, gv = grad(du1, du2), grad(dv1, dv2)
    cur = np.cross(nrm, gu)
    cur /= np.maximum(np.linalg.norm(cur, axis=1), 1e-12)[:, None]
    gu_n = np.linalg.norm(gu, axis=1)
    rep_across = 1 / np.maximum(gu_n, 1e-9)                         # 跨紋方向：幾公尺一張圖
    rep_along = 1 / np.maximum(np.abs((gv * cur).sum(1)), 1e-9)    # 順紋方向：幾公尺一張圖
    # 每個面該有的木紋方向
    finfo = {}
    for fid in np.unique(face):
        ts = np.where(face == fid)[0]
        tb_ = ts[np.argmax(area2[ts])]
        n = nrm[tb_]
        if area2[ts].sum() < 1e-10 or np.linalg.norm(n) < 0.5:     # 退化（面積 0）的三角形：跳過
            finfo[fid] = dict(tris=ts, n=np.array([0, 1.0, 0]), g=None, rule='degenerate', ang=None, area=0.0, L=0.0, S=0.0,
                              part=int(part[ts[0]]), rep_along=0.0, rep_across=0.0)
            continue
        vs = np.unique(I[ts])
        Q = P[vs]
        t1 = np.cross(n, [0, 1, 0] if abs(n[1]) < 0.9 else [1, 0, 0]); t1 /= np.linalg.norm(t1)
        t2 = np.cross(n, t1)
        d2, Lf, Sf = min_rect(np.stack([Q @ t1, Q @ t2], 1))
        fa = d2[0] * t1 + d2[1] * t2
        pi = pinfo[part[ts[0]]]
        pr = pi['ext'][0] / max(pi['ext'][1], 1e-6)
        g, rule = None, 'any'
        if Sf > 1e-6 and Lf / Sf >= FACE_RATIO:
            g, rule = fa, 'face'
        elif pr >= PART_RATIO:
            L = pi['axis']
            if abs(L @ n) > END_COS:
                rule = 'end'
            else:
                g = L - (L @ n) * n; g /= np.linalg.norm(g); rule = 'part'
        if horiz and abs(n[1]) < 0.9:
            # logwood（木屋的圓木牆）：牆是一根根「橫疊」的圓木，不管被門窗洞切成多窄的直條，木紋都沿牆水平
            g = np.cross([0.0, 1.0, 0.0], n); g /= np.linalg.norm(g); rule = 'horiz'
        ang = None
        if g is not None:
            cs = np.abs(cur[ts] @ g).clip(0, 1)
            w = area2[ts]
            ang = float(np.degrees(np.arccos((cs * w).sum() / w.sum())))
        finfo[fid] = dict(tris=ts, n=n, g=g, rule=rule, ang=ang, area=float(area2[ts].sum() / 2),
                          L=float(Lf), S=float(Sf), part=int(part[ts[0]]),
                          rep_along=float(np.median(rep_along[ts])), rep_across=float(np.median(rep_across[ts])))
    return dict(face=face, part=part, pinfo=pinfo, finfo=finfo, nrm=nrm)


def split_shared(I, attrs, an):
    """一個頂點被兩個以上的「面」共用（圓柱平滑面、拱門片）時，要改 UV 的面拿到自己的一份複本，
    不然改一個面的 UV 會連帶把隔壁面的貼圖扯歪。attrs＝{名稱: (n,k) 陣列}，回傳 (新 I, 新 attrs, 複製數)"""
    need = set(fid for fid, f in an['finfo'].items() if f['g'] is not None and f['ang'] is not None and f['ang'] > ANG_BAD)
    I = I.copy()
    users = {}
    for fid, f in an['finfo'].items():
        for v in np.unique(I[f['tris']]):
            users.setdefault(int(v), []).append(fid)
    n0 = len(next(iter(attrs.values())))
    extra = []                       # 新頂點對應的原頂點
    for v, fs in users.items():
        if len(fs) < 2:
            continue
        keep = next((f for f in fs if f not in need), fs[0])     # 不改的面保留原頂點
        for fid in fs:
            if fid == keep or fid not in need:
                continue
            nv = n0 + len(extra); extra.append(v)
            ts = an['finfo'][fid]['tris']
            sub = I[ts]; sub[sub == v] = nv; I[ts] = sub
    if extra:
        attrs = {k: np.concatenate([a, a[extra]], 0) for k, a in attrs.items()}
    return I, attrs, len(extra)


def fix_uv(P, UV, I, an, seed_base=0):
    """把夾角 > 30° 的面重新投影。回傳 (新 UV, 需要複製的頂點衝突數, 改了幾個面)"""
    UV2 = UV.copy()
    owner = -np.ones(len(P), dtype=np.int64)
    conflicts = 0
    nfix = 0
    for fid, f in an['finfo'].items():
        vs = np.unique(I[f['tris']])
        for v in vs:
            if owner[v] == -1:
                owner[v] = fid
            elif owner[v] != fid:
                conflicts += 1
    for fid, f in an['finfo'].items():
        if f['g'] is None or f['ang'] is None or f['ang'] <= ANG_BAD:
            continue
        g = f['g']; n = f['n']; c = np.cross(n, g)
        rr = random.Random(seed_base * 100003 + f['part'])
        ou, ov = rr.random(), rr.random()
        vs = np.unique(I[f['tris']])
        UV2[vs, 0] = P[vs] @ c / f['rep_across'] + ou
        UV2[vs, 1] = P[vs] @ g / f['rep_along'] + ov
        nfix += 1
    return UV2, conflicts, nfix


# ───────────────────────── 主流程 ─────────────────────────
def describe(pi):
    e = pi['ext']
    return '%.2f×%.2f×%.2f' % tuple(e)


def run(path, out=None, js=None):
    j, binb = load_glb(path)
    mats = [m['name'] for m in j['materials']]
    nm = node_mats(j)
    rep = []
    REPL = {}            # accessor 編號 → 新資料（頂點數變了的 primitive）
    tot = dict(faces=0, bad=0, fixed=0, end=0, any=0, conflicts=0, area_bad=0.0, area=0.0)
    for mi, mesh in enumerate(j['meshes']):
        if mi not in nm:
            continue
        nodes = [x[0] for x in nm[mi]]
        Wm = nm[mi][0][1]
        for pi_, prim in enumerate(mesh['primitives']):
            mname = mats[prim['material']]
            if not (is_wood(mname) or mname in END_MATS):
                continue
            P, _, _ = acc_view(j, binb, prim['attributes']['POSITION'])
            UV, uoff, ustr = acc_view(j, binb, prim['attributes']['TEXCOORD_0'])
            I, _, _ = acc_view(j, binb, prim['indices'])
            I = I.reshape(-1, 3).astype(np.int64)
            P = P.astype(np.float64); UV = UV.astype(np.float64)
            if mname in END_MATS:
                rep.append(dict(mesh=mesh.get('name'), nodes=nodes, mat=mname, note='端面（年輪）材質，不改'))
                continue
            an = analyze(P, UV, I, horiz=mname in HORIZ_MATS)
            for fid, f in an['finfo'].items():
                pi = an['pinfo'][f['part']]
                cw = (Wm[:3, :3] @ pi['c']) + Wm[:3, 3]
                tot['faces'] += 1; tot['area'] += f['area']
                bad = f['ang'] is not None and f['ang'] > ANG_BAD
                tot['bad'] += bad; tot['area_bad'] += f['area'] if bad else 0
                tot['end'] += f['rule'] == 'end'; tot['any'] += f['rule'] == 'any'
                rep.append(dict(mesh=mesh.get('name'), node=nodes[0], mat=mname, part=f['part'],
                                part_dims=describe(pi), part_center=[round(float(x), 2) for x in cw],
                                face_LxS=[round(f['L'], 3), round(f['S'], 3)], normal=[round(float(x), 2) for x in f['n']],
                                rule=f['rule'], ang=None if f['ang'] is None else round(f['ang'], 1),
                                rep_along=round(f['rep_along'], 2), rep_across=round(f['rep_across'], 2),
                                area=round(f['area'], 4), bad=bool(bad)))
            if out:
                pa = prim['attributes']
                names = [k for k in pa]                      # POSITION / NORMAL / TEXCOORD_0
                attrs = {k: acc_view(j, binb, pa[k])[0] for k in names}
                I2, attrs, ndup = split_shared(I, attrs, an)
                P2 = attrs['POSITION'].astype(np.float64)
                UV2, conf, nfix = fix_uv(P2, attrs['TEXCOORD_0'].astype(np.float64), I2, an, seed_base=mi * 97 + pi_)
                tot['conflicts'] += conf; tot['fixed'] += nfix; tot.setdefault('dup_verts', 0); tot['dup_verts'] += ndup
                if conf:
                    print('  %s/%s：%d 個頂點被不同面共用 → 複製 %d 個頂點給要改的面' % (mesh.get('name'), mname, conf, ndup))
                attrs['TEXCOORD_0'] = UV2.astype(np.float32)
                if ndup == 0:
                    write_acc(binb, uoff, ustr, UV2)
                    a = j['accessors'][pa['TEXCOORD_0']]
                    if 'min' in a:
                        a['min'] = [float(x) for x in UV2.min(0)]; a['max'] = [float(x) for x in UV2.max(0)]
                else:
                    for k in names:
                        REPL[pa[k]] = attrs[k].astype(np.float32)
                    REPL[prim['indices']] = I2.reshape(-1)
    if out:
        if REPL:
            binb = repack(j, binb, REPL)
        save_glb(out, j, binb)
    if js:
        json.dump(dict(total=tot, faces=rep), open(js, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    return tot, rep


def grain_cmd(files):
    from PIL import Image
    for f in files:
        a = np.asarray(Image.open(f).convert('L').resize((512, 512)), dtype=np.float32) / 255
        gy, gx = np.gradient(a)
        Jxx, Jyy = (gx * gx).mean(), (gy * gy).mean()

        def corr(dx, dy):
            b = np.roll(np.roll(a, dy, 0), dx, 1); x = a - a.mean(); y = b - b.mean()
            return float((x * y).mean() / x.var())
        print('%-24s 水平梯度能量=%.5f 垂直梯度能量=%.5f 自相關(沿U 8px)=%.2f (沿V 8px)=%.2f → 木紋沿 %s'
              % (f.replace('\\', '/').split('/')[-1], Jxx, Jyy, corr(8, 0), corr(0, 8), 'V（圖的直向）' if Jxx > Jyy else 'U（圖的橫向）'))


# ───────────────────────── 端面年輪（V0.3.9 第二輪，使用者選「修」）─────────────────────────
# 木頭截面（倒木切口、樑頭、長椅端）真實看到的是年輪，原本卻貼木板貼圖。
#   endtex：用程式畫年輪貼圖（不用 AI 生圖）：同心年輪（早材淺、晚材深，間距 6～12 mm 慢慢變化、輪廓微微抖動）、
#           心材略深、髓心小黑點、3～5 條從髓心往外的放射裂紋、很淡的鋸痕；整張平均亮度／顏色對齊 plank_col
#           （RGB 平均約 209/199/183、標準差約 43），材質再乘原本的 baseColorFactor → 跟原木頭同色系。
#           一張圖代表 ENDTEX_M＝0.8 m 見方（直徑 0.8 m 的原木截面），所以小樑頭只看到中心幾圈、倒木看到大半圈。
#   endgrain：glb 裡新增 <原材質>_end 材質（同 baseColorFactor、換年輪貼圖），
#           把「端面」三角形搬到新的 primitive（頂點複製一份、UV 改成以年輪中心為原點的平面投影），原 primitive 刪掉這些三角形。
ENDTEX_M = 0.8           # 年輪貼圖代表幾公尺見方
END_ANG = 30.0           # 面法線跟零件長軸夾角 < 30° 才算端面（使用者規格）
END_MAX = 0.6            # 端面較長邊 > 0.6 m 的不算（那是木板拼成的大面，例如櫃台側板、城門頂，不是一整根實木的截面）
ROUND_MATS = {'woodend', 'bark'}   # 圓木：截面可以比 0.6 m 大，woodend 是薄圓片（法線沿最短軸）


def make_endtex(size, seed=5):
    """回傳 (col, height, rough) 三張 numpy 圖（0～1）"""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:size, 0:size].astype(np.float64)
    px = (x + 0.5) / size - 0.5; py = (y + 0.5) / size - 0.5
    r = np.hypot(px, py) * ENDTEX_M; th = np.arctan2(py, px)
    wob = np.zeros_like(r)
    for k in range(1, 7):        # 年輪輪廓的低頻抖動（越外圈越明顯）
        wob += rng.uniform(0.3, 1.0) / k * np.sin(k * th + rng.uniform(0, 6.28))
    rr = r + wob * 0.004 * (0.3 + r / 0.4)
    # 年輪間距 6～12 mm：用相位積分（間距隨半徑慢慢變）
    rs = np.linspace(0, 0.6, 2000); w = 0.009 + 0.003 * np.sin(rs * 23 + 1.3) + 0.0015 * np.sin(rs * 71)
    ph_tab = np.concatenate([[0], np.cumsum(np.diff(rs) / w[1:])])
    ph = np.interp(rr, rs, ph_tab)
    f = ph - np.floor(ph)
    late = np.clip((f - 0.55) / 0.3, 0, 1) ** 1.5 * np.clip((1.0 - f) / 0.07, 0, 1)   # 晚材（深色帶，早材→晚材漸深、輪界清楚）
    ringv = np.interp(np.floor(ph), np.arange(400), rng.uniform(-1, 1, 400))          # 每一圈深淺不同（年份差異）
    early = 1 - late
    # 細微纖維雜訊
    n1 = rng.normal(0, 1, (size // 4 + 1, size // 4 + 1))
    from PIL import Image as _I
    n1 = np.asarray(_I.fromarray(((n1 - n1.min()) / (np.ptp(n1)) * 255).astype(np.uint8)).resize((size, size), _I.BICUBIC), np.float64) / 255 - 0.5
    heart = np.clip(1 - rr / 0.22, 0, 1) ** 1.5                                  # 心材
    rays = np.sin(th * 260 + 3 * n1) * np.sin(th * 97)                               # 很淡的木射線（放射細紋）
    lum = 0.84 - 0.34 * late * (1 + 0.35 * ringv) - 0.05 * ringv - 0.12 * heart + 0.07 * n1 + 0.02 * rays
    # 放射裂紋（乾裂）：從髓心往外，越外越寬
    crack = np.zeros_like(r)
    nck = int(rng.integers(3, 6))
    for k in range(nck):         # 裂紋方向大致平均分布、幾乎是直的（乾裂沿木射線）
        a0 = 2 * np.pi * k / nck + rng.uniform(-0.5, 0.5); L = rng.uniform(0.08, 0.3); wd = rng.uniform(0.002, 0.005)
        da = np.angle(np.exp(1j * (th - a0 - 0.02 * np.sin(rr * 90 + k))))
        dist = np.abs(da) * np.maximum(rr, 1e-3)
        width = wd * (0.2 + rr / L)
        crack = np.maximum(crack, np.clip(1 - dist / np.maximum(width, 1e-4), 0, 1) * (rr < L) * np.clip(rr / 0.01, 0, 1))
    pith = np.clip(1 - rr / 0.005, 0, 1)
    saw = 0.02 * np.sin((px * 0.8 + py * 0.15) * size * 0.9)                     # 很淡的鋸痕
    lum = lum * (1 - 0.65 * crack) * (1 - 0.5 * pith) + saw
    # 顏色：淺木色 → 對齊 plank_col 的平均與對比
    base = np.array([0.93, 0.86, 0.75]); dark = np.array([0.55, 0.42, 0.30])
    t = np.clip(lum, 0, 1)[..., None]
    col = dark + (base - dark) * t
    col = (col - col.reshape(-1, 3).mean(0)) / max(col.reshape(-1, 3).std(0).mean(), 1e-6) * (43 / 255) + np.array([209.5, 199.3, 183.0]) / 255
    height = 0.55 + 0.08 * early - 0.6 * crack - 0.3 * pith + 0.03 * n1
    rough = 0.76 + 0.06 * late + 0.1 * crack
    return np.clip(col, 0, 1), np.clip(height, 0, 1), np.clip(rough, 0, 1)


def endtex_cmd(outdir, size):
    """寫 endgrain_col/_nor/_orm.jpg 到 outdir（size＝1024 → street/src/tex 用；512 → tex512 手機版用）"""
    import os
    from PIL import Image
    size = int(size)
    col, h, ro = make_endtex(1024)
    gy, gx = np.gradient(h * 6.0)
    nrm = np.stack([-gx, gy, np.ones_like(h)], -1); nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    ao = np.clip(0.35 + 0.65 * (h / 0.55), 0, 1)
    orm = np.stack([ao, ro, np.zeros_like(h)], -1)
    # 端面都很小（最大是 0.6 m 的倒木切口），一張圖代表 0.8 m → 512 px 已經是 1.6 mm／像素；
    # 用比一般貼圖小一級的尺寸，讓 street.glb 守住 12 MB、street_m.glb 守住 5 MB 的預算（LAYOUT.md）
    sz = dict(col=512, nor=512, orm=256) if size == 1024 else dict(col=256, nor=128, orm=64)
    for nm, arr in (('col', col), ('nor', nrm * 0.5 + 0.5), ('orm', orm)):
        im = Image.fromarray((np.clip(arr, 0, 1) * 255 + 0.5).astype(np.uint8))
        if im.size[0] != sz[nm]:
            im = im.resize((sz[nm], sz[nm]), Image.LANCZOS)
        im.save(os.path.join(outdir, 'endgrain_%s.jpg' % nm), quality=80 if size == 1024 else 70, optimize=True)
    print('年輪貼圖 →', outdir, sz, '平均顏色', (col.reshape(-1, 3).mean(0) * 255).round(1))


def end_faces(P, I, an, mname):
    """回傳 {面編號: (年輪中心3D, 面內基底 t1, t2)}：面法線跟零件長軸夾角 < 30° 的端面（woodend 圓片：法線沿最短軸）"""
    out = {}
    cmax = math.cos(math.radians(END_ANG))
    for fid, f in an['finfo'].items():
        if f['rule'] == 'degenerate' or f['area'] < 1e-5:
            continue
        pi = an['pinfo'][f['part']]
        n = f['n']; ext = pi['ext']; axes = pi['axes']
        if mname == 'woodend':
            if not (ext[2] < 0.35 * ext[1] and abs(axes[2] @ n) > cmax):
                continue
            L = axes[2]
        else:
            if ext[0] < PART_RATIO * ext[1] or abs(pi['axis'] @ n) <= cmax:
                continue
            if f['L'] > END_MAX and mname not in ROUND_MATS:
                continue
            L = pi['axis']
        # 年輪中心＝零件中軸線跟端面平面的交點（髓心在樑的正中）
        p0 = P[I[f['tris'][0], 0]]
        c = pi['c'] + L * (((p0 - pi['c']) @ n) / (L @ n))
        rr = random.Random(int(abs(c[0] * 1000) + abs(c[1] * 7919) + abs(c[2] * 104729)))
        # 薄板（截面長寬比 > 2）是從大原木外圈鋸下來的：髓心偏到板外 0.12～0.3 m → 看到的是弧形年輪
        if ext[1] > 2 * max(ext[2], 1e-3) and mname not in ROUND_MATS:
            d = np.cross(n, axes[1] if abs(axes[1] @ n) < 0.9 else axes[2]); d /= np.linalg.norm(d)
            c = c + d * rr.choice([-1, 1]) * rr.uniform(0.12, 0.3)
        else:
            c = c + (np.array([rr.uniform(-1, 1), rr.uniform(-1, 1), rr.uniform(-1, 1)]) * 0.15 * ext[1] * 0.5 if mname not in ROUND_MATS else 0)
            c = c - ((c - p0) @ n) * n
        a = rr.uniform(0, 2 * math.pi)            # 每根轉個角度，裂紋方向不同
        t1 = np.cross(n, [0, 1, 0] if abs(n[1]) < 0.9 else [1, 0, 0]); t1 /= np.linalg.norm(t1)
        t2 = np.cross(n, t1)
        t1, t2 = math.cos(a) * t1 + math.sin(a) * t2, -math.sin(a) * t1 + math.cos(a) * t2
        out[fid] = (c, t1, t2)
    return out


def endgrain_cmd(src, dst, texdir, js=None):
    import os
    j, binb = load_glb(src)
    binb = bytearray(binb)
    mats = j['materials']
    if any(m['name'].endswith('_end') for m in mats):
        raise SystemExit('這個 glb 已經做過 endgrain（有 *_end 材質），請用還沒做過的檔案')

    def add_view(data, target=None):
        binb.extend(b'\x00' * ((4 - len(binb) % 4) % 4))
        bv = dict(buffer=0, byteOffset=len(binb), byteLength=len(data))
        if target:
            bv['target'] = target
        binb.extend(data)
        j['bufferViews'].append(bv)
        return len(j['bufferViews']) - 1

    def add_acc(arr, typ, ct, target, minmax=False):
        a = np.ascontiguousarray(arr)
        acc = dict(bufferView=add_view(a.tobytes(), target), componentType=ct, count=int(a.shape[0]), type=typ)
        if minmax:
            acc['min'] = [float(v) for v in a.min(0)]; acc['max'] = [float(v) for v in a.max(0)]
        j['accessors'].append(acc)
        return len(j['accessors']) - 1
    # 年輪貼圖 → images / textures
    tex = {}
    for nm in ('nor', 'orm', 'col'):
        data = open(os.path.join(texdir, 'endgrain_%s.jpg' % nm), 'rb').read()
        j['images'].append(dict(bufferView=add_view(data), mimeType='image/jpeg', name='endgrain_' + nm))
        j['textures'].append(dict(sampler=0, source=len(j['images']) - 1))
        tex[nm] = len(j['textures']) - 1
    endmat = {}

    def get_end_mat(mi):
        if mi not in endmat:
            m = json.loads(json.dumps(mats[mi]))
            m['name'] = mats[mi]['name'] + '_end'
            m['normalTexture'] = dict(index=tex['nor'], scale=0.8)
            m['occlusionTexture'] = dict(index=tex['orm'])
            m['pbrMetallicRoughness']['baseColorTexture'] = dict(index=tex['col'])
            m['pbrMetallicRoughness']['metallicRoughnessTexture'] = dict(index=tex['orm'])
            mats.append(m); endmat[mi] = len(mats) - 1
        return endmat[mi]
    nm_ = node_mats(j)
    stat = []
    for mi_, mesh in enumerate(j['meshes']):
        if mi_ not in nm_:
            continue
        newp = []
        for prim in mesh['primitives']:
            mname = mats[prim['material']]['name']
            if not (is_wood(mname) or mname in END_MATS):
                continue
            pa = prim['attributes']
            P = acc_view(j, binb, pa['POSITION'])[0].astype(np.float64)
            UV = acc_view(j, binb, pa['TEXCOORD_0'])[0].astype(np.float64)
            I, ioff, _ = acc_view(j, binb, prim['indices'])
            I = I.reshape(-1, 3).astype(np.int64)
            an = analyze(P, UV, I, horiz=mname in HORIZ_MATS)
            ef = end_faces(P, I, an, mname)
            if not ef:
                continue
            etri = np.concatenate([an['finfo'][fid]['tris'] for fid in ef])
            keep = np.ones(len(I), bool); keep[etri] = False
            # 原 primitive：只留非端面三角形 → 寫成「新的」索引 accessor
            # （不能原地改：Blender 匯出會讓內容相同的索引共用一個 accessor，例如 stairs 跟 crate 的某個 primitive；
            #   第一版原地改 count，stairs 少了 16 個三角形，核對總數時抓到）
            ia = j['accessors'][prim['indices']]
            Ik = I[keep].reshape(-1)
            prim['indices'] = add_acc(Ik.astype(np.uint16 if ia['componentType'] == 5123 else np.uint32), 'SCALAR', ia['componentType'], 34963)
            # 新 primitive：端面三角形，每個面自己一份頂點
            attrs = {k: acc_view(j, binb, pa[k])[0] for k in pa}
            NP = {k: [] for k in pa}; NUV = []; NI = []
            for fid, (c, t1, t2) in ef.items():
                tris = an['finfo'][fid]['tris']
                vs, inv = np.unique(I[tris], return_inverse=True)
                base = sum(len(x) for x in NP['POSITION'])
                for k in pa:
                    NP[k].append(attrs[k][vs])
                q = P[vs] - c
                NUV.append(np.stack([0.5 + (q @ t1) / ENDTEX_M, 0.5 + (q @ t2) / ENDTEX_M], 1))
                NI.append(inv.reshape(-1, 3) + base)
            NA = {k: np.concatenate(v, 0).astype(np.float32) for k, v in NP.items()}
            NA['TEXCOORD_0'] = np.concatenate(NUV, 0).astype(np.float32)
            nidx = np.concatenate(NI, 0).reshape(-1)
            attr = {}
            for k in pa:
                typ = j['accessors'][pa[k]]['type']
                attr[k] = add_acc(NA[k], typ, 5126, 34962, minmax=(k == 'POSITION'))
            ii = add_acc(nidx.astype(np.uint16 if nidx.max() < 65535 else np.uint32), 'SCALAR', 5123 if nidx.max() < 65535 else 5125, 34963)
            newp.append(dict(attributes=attr, indices=ii, material=get_end_mat(prim['material'])))
            stat.append(dict(mesh=mesh.get('name'), mat=mname, faces=len(ef), tris=int(len(etri)),
                             area=round(float(sum(an['finfo'][f]['area'] for f in ef)), 3)))
        mesh['primitives'].extend(newp)
    binb = gc(j, binb)      # 換掉的舊索引沒人用了 → 刪掉省空間
    save_glb(dst, j, binb)
    tot = dict(faces=sum(s['faces'] for s in stat), tris=sum(s['tris'] for s in stat), area=round(sum(s['area'] for s in stat), 2),
               new_mats=[mats[i]['name'] for i in endmat.values()])
    if js:
        json.dump(dict(total=tot, by=stat), open(js, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps(tot, ensure_ascii=False))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    cmd = sys.argv[1]
    args = sys.argv[2:]
    jsn = None
    if '--json' in args:
        k = args.index('--json'); jsn = args[k + 1]; args = args[:k] + args[k + 2:]
    if cmd == 'grain':
        grain_cmd(args)
    elif cmd == 'audit':
        t, _ = run(args[0], None, jsn)
        print(json.dumps(t, ensure_ascii=False))
    elif cmd == 'endtex':
        endtex_cmd(args[0], args[1])
    elif cmd == 'endgrain':
        endgrain_cmd(args[0], args[1], args[2], jsn)
    elif cmd == 'fix':
        t, _ = run(args[0], args[1], jsn)
        print(json.dumps(t, ensure_ascii=False))
