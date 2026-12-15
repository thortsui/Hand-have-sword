# -*- coding: utf-8 -*-
"""
make_street_hd.py — 寫實商店街（畫質高、極高）加上動漫 C 第二版的新內容：牆上窗戶、木箱 X 木條、相鄰房子不同牆色

【用途】
  使用者（2026-12-14）：「高清建模也要記得替換新的」——動漫 C 第二版加的窗戶、X 木條、多色牆，寫實版也要有。
  寫實版用寫實材質：沿用 street.glb 原本的木頭、石頭、灰泥、玻璃（win）材質與貼圖（UV 依公尺投影，密度量原本同材質的三角形），
  不用頂點色、不加動漫的硬邊陰影。極高另外：窗框／窗台／百葉正面倒角、每扇窗都有花台、百葉比例高一點。
  窗戶、木條的擺法跟動漫版共用 anime_c_enhance.py（同一套射線檢查：整扇窗都在同一面牆上；零件插進牆 1 cm → 不懸空；窗戶只做右半邊再鏡像）。

【流程】（專案根目錄）
  1. Blender MCP（只用 mathutils 的 BVH 打射線，不建物件）：
       import sys; sys.argv = ['blender', '--', 'blender', 'h,u']
       exec(open(r'<這支 .py>', encoding='utf-8').read(), {'__name__': '__main__', '__file__': r'<這支 .py>'})
     → assets/models/src_lod/work/street_hd/parts_<級>.npz（每個三角形：世界座標、材質名）
  2. python -X utf8 assets/models/src_lod/make_street_hd.py write
     → 讀 assets/models/street/old/V0.3.11/street.glb（改前的備份，重跑不會疊兩次），加上零件、灰泥換色
     → assets/models/street/street.glb（高）、street_u.glb（極高）
  3. 共面修正：coplanar_fix.py fix --off 0.003 跑到 0 → Blender MCP make_street_hd.py uvfix（共面推過頂點後重修 UV）→ float_fix check
  4. V0.3.13 刪看不到的面（一定最後做；順序：產生 → 共面修正 → uvfix → 刪看不到的面）：
       Blender MCP：cull_hidden.py vis assets/models/street/street.glb（再 street_u.glb；可 --chunk 分段）→ cull_hidden.py apply <檔> <檔>
       見 assets/models/src_scene/cull_hidden.py、docs/experiments/CULL_HIDDEN_V0313.md
  5. python -X utf8 assets/models/src_lod/make_lods.py stats（lods.json 的 高／極高 雜湊）

【做法細節】
  - 新零件放在一個新節點 hd_decor（原點、不旋轉）底下，每個材質一個 primitive；位置、法線、UV 都存 float32（不量化，零件不多）。
  - UV：每個三角形依法線主軸投影成公尺座標 × 該材質「每公尺幾個 UV」（量原本 street.glb 同材質三角形的中位數），
    再除以材質的 KHR_texture_transform 縮放（原檔 UV 是量化過、靠 transform 放大的）。
  - 牆色：灰泥（plaster_*）三角形依世界 x 每 7 m 一段＋南北側錯開，換成「原材質 × 色調」的新材質 plaster_<色>_t<k>（貼圖不變，只乘 baseColorFactor）；
    原本的頂點資料共用，只把索引分成幾個 primitive。town.js 的背景淡化認 plaster_\\w+ → 新名稱照樣淡化。
  - 參數在 anime_c_rules.json 的 street_hd 段。
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(MODELS))
SRC = os.path.join(MODELS, 'street', 'old', 'V0.3.11', 'street.glb')
WORK = os.path.join(HERE, 'work', 'street_hd')
OUT = {'h': os.path.join(MODELS, 'street', 'street.glb'), 'u': os.path.join(MODELS, 'street', 'street_u.glb')}


def rules(lv):
    R = json.load(open(os.path.join(HERE, 'anime_c_rules.json'), encoding='utf-8'))
    out = json.loads(json.dumps(R['defaults']))
    out.update(R['models']['street/street'])
    H = R['street_hd']
    for k, v in H.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and not k.startswith('_'):
            out[k] = dict(out[k]); out[k].update({kk: (vv[lv] if isinstance(vv, dict) and lv in vv else vv) for kk, vv in v.items()})
        elif not k.startswith('_'):
            out[k] = v
    return out


def load_meshes(np):
    """來源 glb → {網格名: dict(P 父空間三角形, M, mats, Ws 實例世界矩陣)}（跟 make_anime_c 一樣的格式，給 anime_c_enhance 用）"""
    sys.path.insert(0, HERE)
    import make_anime_c as MAC
    sys.path.insert(0, os.path.join(MODELS, 'src_scene'))
    import scene_realism as SR
    j, b = SR.load_glb(SRC)
    data = MAC.mesh_tris_from_glb(j, b, SR, np)
    WS = MAC.node_worlds(SRC)
    for n, d in data.items():
        d['Ws'] = WS.get(n, [np.eye(4)])
        d['O'] = np.zeros(len(d['P']), bool)
    return data, MAC


def crate_posts(data, np):
    """木箱立柱（3×3 cm 的 beam 小零件）：beam 三角形焊接成零件 → 外框符合的記下來（父空間）"""
    posts = {}
    for n, d in data.items():
        if 'beam' not in d['mats'] or len(d['Ws']) != 1:
            continue
        sel = np.where(d['M'] == d['mats'].index('beam'))[0]
        T = d['P'][sel]
        V = np.round(T.reshape(-1, 3) / 2e-4).astype(np.int64)
        _, inv = np.unique(V, axis=0, return_inverse=True)
        inv = inv.ravel().reshape(-1, 3)
        lab = np.arange(inv.max() + 1)
        for _ in range(60):                     # 標籤傳遞（同一個三角形的三個頂點取最小）
            m = lab[inv].min(1)
            new = lab.copy()
            np.minimum.at(new, inv[:, 0], m); np.minimum.at(new, inv[:, 1], m); np.minimum.at(new, inv[:, 2], m)
            new = new[new]
            if (new == lab).all():
                break
            lab = new
        tl = lab[inv[:, 0]]
        for L in np.unique(tl):
            pts = T[tl == L].reshape(-1, 3)
            lo, hi = pts.min(0), pts.max(0); ex = hi - lo
            if ex[0] <= 0.05 and ex[2] <= 0.05 and 0.15 <= ex[1] <= 1.3:
                posts.setdefault(n, []).append((lo[0], hi[0], lo[1], hi[1], lo[2], hi[2]))
    return posts


def bl_main(levels):
    import numpy as np
    sys.path.insert(0, HERE)
    import importlib
    import anime_c_enhance as E
    importlib.reload(E)
    os.makedirs(WORK, exist_ok=True)
    for lv in levels:
        t0 = time.time()
        data, MAC = load_meshes(np)
        R = rules(lv)
        coll = []
        # V0.3.13（STREET_TRIM_V0313.md）：原本的窗加窗扇（要在加新窗之前找）
        sx, nsx = E.sashes_existing(data, R, lv)
        coll.extend((T, m) for T, m, _ in sx)
        R['windows'] = dict(R['windows'], _collect=coll)
        rng = np.random.default_rng(20261214)
        nwin = E.windows(data, R, 'm', rng)         # 擺法用中畫質的間距（窗多一點）；_collect → 只收集不併入
        # 木箱 X：先記下每個網格原本的三角形數，crate_x 會把斜條加在網格尾巴 → 切出來
        n0 = {k: len(d['P']) for k, d in data.items()}
        posts = crate_posts(data, np)
        ncr = E.crate_x(data, posts, R, 'm')
        for k, d in data.items():
            if len(d['P']) > n0[k]:
                W = d['Ws'][0]
                for T, mi in zip(d['P'][n0[k]:], d['M'][n0[k]:]):
                    coll.append((T @ W[:3, :3].T + W[:3, 3], d['mats'][mi]))
        # V0.3.13：收邊（R16）、雨水槽（路徑檢查要看得到新加的窗 → extra＝目前收集到的零件）
        sys.path.insert(0, os.path.join(MODELS, 'src_scene'))
        if os.path.isdir('C:/Users/ethan/Tools/blender_py311_site'):
            sys.path.insert(0, 'C:/Users/ethan/Tools/blender_py311_site')
        trims, tst = E.trim_parts(data, R, lv)
        coll.extend((T, m) for T, m, _ in trims)
        gut, gst = E.gutters(data, R, lv, extra=list(coll))
        coll.extend((T, m) for T, m, _ in gut)
        Ts = [np.asarray(T).reshape(-1, 3, 3) for T, _ in coll]
        # 每個零件的長軸（PCA）：寫 UV 時木頭類的紋理沿長軸（R04 不拉伸、木紋方向對）
        Gs = []
        for T in Ts:
            V = T.reshape(-1, 3); V = V - V.mean(0)
            g = np.linalg.svd(V, full_matrices=False)[2][0] if len(V) > 2 else np.zeros(3)
            Gs.append(np.tile(g, (len(T), 1)))
        P = np.concatenate(Ts) if Ts else np.zeros((0, 3, 3))
        mats = sorted({m for _, m in coll})
        M = np.concatenate([np.full(len(T), mats.index(m), np.int32) for T, (_, m) in zip(Ts, coll)]) if Ts else np.zeros(0, np.int32)
        GA = np.concatenate(Gs) if Gs else np.zeros((0, 3))
        np.savez_compressed(os.path.join(WORK, 'parts_%s.npz' % lv), P=P, M=M, mats=np.array(mats), G=GA)
        print('%s：窗 %d 扇、木箱 %d 個、零件三角形 %d、%.1f 秒' % (lv, nwin, ncr, len(P), time.time() - t0))
        print('   V0.3.13：原窗加窗扇 %d 扇（%d 面）、收邊 %s（%d 面）、雨水槽 %s（%d 面）' % (
            nsx, sum(len(t) for t, _, _ in sx), tst, sum(len(t) for t, _, _ in trims), gst, sum(len(t) for t, _, _ in gut)))
    print('MCP 步驟結束')


# ───────────── V0.3.13：UV（公尺投影、拉伸修正） ─────────────
GRAINY = ['beam', 'beam_end', 'wood', 'wood_end', 'wood_dark', 'gate_wood', 'shut_*', 'floor', 'iron', 'logwood']


def meter_uv(T, N, G, grainy):
    """每個三角形在自己的平面上的正交座標（公尺）→ (k,3,2)。grainy：v 沿 G（零件長軸，投影到平面上）；
    否則直立面 u＝水平切線、v＝沿面往上，朝上／朝下的面 u＝x 方向。"""
    import numpy as np
    k = len(T)
    Y = np.array([0, 1.0, 0]); X = np.array([1.0, 0, 0])
    vd = np.zeros((k, 3))
    if grainy:
        g = G - (np.einsum('ij,ij->i', G, N))[:, None] * N
        okg = np.linalg.norm(g, axis=1) > 0.3
        vd[okg] = g[okg] / np.linalg.norm(g[okg], axis=1, keepdims=True)
    else:
        okg = np.zeros(k, bool)
    up = (~okg) & (np.abs(N[:, 1]) > 0.9)
    ud = np.zeros((k, 3))
    xu = X - (N[up] @ X)[:, None] * N[up]
    ud[up] = xu / np.linalg.norm(xu, axis=1, keepdims=True)
    vd[up] = np.cross(N[up], ud[up])
    side = (~okg) & ~up
    t = np.cross(Y, N[side]); t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-12)
    ud[side] = t; vd[side] = np.cross(N[side], t)
    ud[okg] = np.cross(vd[okg], N[okg])
    return np.stack([np.einsum('kij,kj->ki', T, ud), np.einsum('kij,kj->ki', T, vd)], -1)


def raw_acc(j, binb, ai, np):
    """accessor 原始值（不換算 normalized）→ (n, c) 原本的 dtype"""
    import scene_realism as SR
    a = j['accessors'][ai]
    bv = j['bufferViews'][a['bufferView']]
    dt = np.dtype(SR.CT[a['componentType']]); n = SR.NC[a['type']]
    off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    stride = bv.get('byteStride') or dt.itemsize * n
    raw = np.frombuffer(bytes(binb), dtype=np.uint8, count=stride * (a['count'] - 1) + dt.itemsize * n, offset=off)
    arr = np.lib.stride_tricks.as_strided(raw, shape=(a['count'], dt.itemsize * n), strides=(stride, 1))
    return np.ascontiguousarray(arr).view(dt).reshape(a['count'], n)


def fix_stretch(j, binb, put, np, SR, MAC, skip_decor=True):
    """R04（scene_realism 同一套判斷：UV 面積／3D 面積 對材質中位數 0.5～2 倍、UV→3D 奇異值比 ≤ 1.5）不合格的零件重新投影 UV：
    零件（primitive 內焊接 0.1 mm 的連通塊）依平面分片，每片用最小平方法擬合「平面座標 → 原本 UV」的 2×2 矩陣，
    取它最接近的旋轉（SVD 極分解，保留原本貼圖方向、鏡像）× 材質的密度（1／中位數每張公尺數）；原本 UV 退化（全擠在一點／一條線）
    就用 meter_uv 的方向。三角形的角點複製成新頂點（不同片的 UV 不共用），其他屬性照抄。回傳 dict(零件數, 三角形數)。"""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    th = next(r for r in json.load(open(SR.RULES_PATH, encoding='utf-8'))['rules'] if r['id'] == 'R04')['threshold']
    PW = MAC.node_parent_world(j, np)
    loc = {}
    for n in j['nodes']:
        if 'mesh' in n:
            loc.setdefault(n['mesh'], MAC.node_local(n, np))
    recs = []
    for mi_, me in enumerate(j['meshes']):
        if skip_decor and me.get('name') == 'hd_decor':
            continue
        W = PW.get(me.get('name'), np.eye(4)) @ loc.get(mi_, np.eye(4))
        for pi_, pr in enumerate(me['primitives']):
            if 'TEXCOORD_0' not in pr['attributes'] or 'indices' not in pr or pr.get('material') is None:
                continue
            mn = j['materials'][pr['material']]['name']
            if MAC.fnm(MAC.base_mat(mn), ['foliage*', 'hedge*', 'grass*', 'flower_*', 'stem', 'litter', 'lamp_glow', 'warm_glow', 'win', 'potion']):
                continue
            Pv = SR.acc(j, binb, pr['attributes']['POSITION']) @ W[:3, :3].T + W[:3, 3]
            I = SR.acc(j, binb, pr['indices']).astype(np.int64).reshape(-1, 3)
            tt = SR.uv_transform(j, pr['material']) or {}
            sc = np.array(tt.get('scale', [1, 1]), float); of = np.array(tt.get('offset', [0, 0]), float)
            UV = SR.acc(j, binb, pr['attributes']['TEXCOORD_0']) * sc + of
            key = np.round(Pv / 1e-4).astype(np.int64)
            _, inv = np.unique(key, axis=0, return_inverse=True); inv = inv.ravel()
            J = inv[I]; nv = inv.max() + 1
            g = coo_matrix((np.ones(2 * len(J)), (np.r_[J[:, 0], J[:, 1]], np.r_[J[:, 1], J[:, 2]])), shape=(nv, nv))
            _, lab = connected_components(g, directed=False)
            recs.append(dict(mi=mi_, pi=pi_, mat=mn, P=Pv, I=I, UV=UV, sc=sc, of=of, lab=lab[J[:, 0]]))
    # 每個材質的中位數（每張貼圖幾公尺），跟 R04 一樣先算每個零件的中位數再取中位數
    tiles = {}
    for r_ in recs:
        T = r_['P'][r_['I']]; U = r_['UV'][r_['I']]
        a3 = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
        au = np.abs((U[:, 1, 0] - U[:, 0, 0]) * (U[:, 2, 1] - U[:, 0, 1]) - (U[:, 1, 1] - U[:, 0, 1]) * (U[:, 2, 0] - U[:, 0, 0]))
        r_['a3'], r_['au'] = a3, au
        for L in np.unique(r_['lab']):
            s_ = (r_['lab'] == L) & (a3 > 1e-6) & (au > 1e-12)
            if s_.any():
                tiles.setdefault(r_['mat'], []).append(float(np.median(np.sqrt(a3[s_] / au[s_]))))
    tm = {k: float(np.median(v)) for k, v in tiles.items()}
    nparts = ntris = 0
    for r_ in recs:
        if r_['mat'] not in tm:
            continue
        T = r_['P'][r_['I']]; U = r_['UV'][r_['I']]; a3, au = r_['a3'], r_['au']
        ok = (a3 > 1e-5) & (au > 1e-12)
        ratio = np.where(ok, au * tm[r_['mat']] ** 2 / np.maximum(a3, 1e-12), 1.0)
        e1, e2 = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
        u1, u2 = U[:, 1] - U[:, 0], U[:, 2] - U[:, 0]
        det = u1[:, 0] * u2[:, 1] - u1[:, 1] * u2[:, 0]
        an = np.ones(len(T))
        gd = ok & (np.abs(det) > 1e-14)
        if gd.any():
            inv_ = np.stack([np.stack([u2[gd, 1], -u2[gd, 0]], -1), np.stack([-u1[gd, 1], u1[gd, 0]], -1)], -2) / det[gd][:, None, None]
            Jm = np.einsum('nij,njk->nik', np.stack([e1[gd], e2[gd]], -1), inv_)
            sv = np.linalg.svd(Jm, compute_uv=False)
            an[gd] = sv[:, 0] / np.maximum(sv[:, 1], 1e-12)
        badt = ok & ((ratio > th['area_ratio'][1]) | (ratio < th['area_ratio'][0]) | (an > th['aniso_max']))
        badL = np.unique(r_['lab'][badt])
        if not len(badL):
            continue
        sel = np.where(np.isin(r_['lab'], badL))[0]
        nparts += len(badL); ntris += len(sel)
        dens = 1.0 / tm[r_['mat']]
        Ts = T[sel]; Us = U[sel]
        Nn = np.cross(Ts[:, 1] - Ts[:, 0], Ts[:, 2] - Ts[:, 0]); Nn /= np.maximum(np.linalg.norm(Nn, axis=1, keepdims=True), 1e-12)
        newUV = np.zeros((len(sel), 3, 2))
        grainy = MAC.fnm(MAC.base_mat(r_['mat']), GRAINY)
        for L in badL:
            ts = np.where(r_['lab'][sel] == L)[0]
            Vp = Ts[ts].reshape(-1, 3); ax = Vp - Vp.mean(0)
            G = np.linalg.svd(ax, full_matrices=False)[2][0]
            pk = {}
            for q in ts:            # 依平面分片（法線 0.02、平面距離 2 mm）
                kk = (tuple(np.round(Nn[q] * 50).astype(int)), round(float(Nn[q] @ Ts[q, 0]) / 0.002))
                pk.setdefault(kk, []).append(q)
            for qs in pk.values():
                qs = np.array(qs)
                n0 = Nn[qs[0]]
                if np.linalg.norm(n0) < 0.5 or not np.isfinite(Us[qs]).all():      # 退化三角形（面積 0）：UV 照舊
                    newUV[qs] = Us[qs]
                    continue
                X = Ts[qs].reshape(-1, 3); Uo = Us[qs].reshape(-1, 2)
                d0 = meter_uv(Ts[qs[:1]], n0[None], G[None], grainy)[0]     # 預設方向（公尺）
                t1 = np.cross(n0, np.array([0.0, 1, 0]) if abs(n0[1]) < 0.9 else np.array([1.0, 0, 0])); t1 /= np.linalg.norm(t1)
                t2 = np.cross(n0, t1)
                x2 = np.c_[X @ t1, X @ t2]
                Xa = np.c_[x2, np.ones(len(x2))]
                sol, *_ = np.linalg.lstsq(Xa, Uo, rcond=None)
                Am = sol[:2].T                              # UV ≈ Am @ x2 + b
                Us_, S_, Vt_ = np.linalg.svd(Am)
                if S_[0] < 1e-9 or S_[1] / S_[0] < 0.05:
                    Uv = meter_uv(Ts[qs], Nn[qs], np.tile(G, (len(qs), 1)), grainy).reshape(-1, 2) * dens
                    Uv += Uo.mean(0) - Uv.mean(0)
                else:
                    Rm = Us_ @ Vt_ * dens
                    Uv = x2 @ Rm.T
                    Uv += Uo.mean(0) - Uv.mean(0)
                newUV[qs] = Uv.reshape(-1, 3, 2)
        # 寫回：選到的三角形角點複製成新頂點
        pr = j['meshes'][r_['mi']]['primitives'][r_['pi']]
        Iold = r_['I']
        nv0 = len(r_['P'])
        corner = Iold[sel].ravel()
        attrs = {}
        for an_, ai in pr['attributes'].items():
            if an_ == 'TEXCOORD_0':
                continue
            a = j['accessors'][ai]
            raw = raw_acc(j, binb, ai, np)
            new = np.concatenate([raw, raw[corner]])
            stride = j['bufferViews'][a['bufferView']].get('byteStride')
            if stride and stride != new.dtype.itemsize * new.shape[1]:          # 量化的 int8／int16 有補齊到 4 byte 的 stride → 照補
                padc = stride // new.dtype.itemsize - new.shape[1]
                new = np.c_[new, np.zeros((len(new), padc), new.dtype)]
            k_ = put(new, a['componentType'], a['type'], 34962)
            if stride:
                j['bufferViews'][-1]['byteStride'] = stride
            for f_ in ('normalized', 'min', 'max'):                         # 只是複製頂點 → 外框不變
                if f_ in a:
                    j['accessors'][k_][f_] = a[f_]
            attrs[an_] = k_
        stored = (np.concatenate([r_['UV'], newUV.reshape(-1, 2)]) - r_['of']) / r_['sc']
        attrs['TEXCOORD_0'] = put(stored.astype(np.float32), 5126, 'VEC2', 34962)
        Inew = Iold.copy()
        Inew[sel] = (nv0 + np.arange(len(sel) * 3)).reshape(-1, 3)
        nvt = nv0 + len(sel) * 3
        ia = put(Inew.ravel().astype(np.uint32 if nvt > 65535 else np.uint16), 5125 if nvt > 65535 else 5123, 'SCALAR', 34963)
        pr['attributes'] = attrs; pr['indices'] = ia
    return dict(parts=nparts, tris=ntris)


# ───────────── 一般 Python：寫 glb ─────────────
def cmd_write(levels=('h', 'u')):
    import numpy as np
    if os.path.isdir('C:/Users/ethan/Tools/blender_py311_site'):
        sys.path.insert(0, 'C:/Users/ethan/Tools/blender_py311_site')     # 在 Blender MCP 裡跑時要 scipy（fix_stretch 的連通塊）
    sys.path.insert(0, os.path.join(MODELS, 'src_scene'))
    import scene_realism as SR
    sys.path.insert(0, HERE)
    import make_anime_c as MAC
    for lv in levels:
        R = rules(lv)
        j, binb = SR.load_glb(SRC)
        Z = np.load(os.path.join(WORK, 'parts_%s.npz' % lv))
        P, M, mats = Z['P'], Z['M'], [str(x) for x in Z['mats']]
        GA = Z['G'] if 'G' in Z.files else np.zeros((len(P), 3))
        mid = {m.get('name'): i for i, m in enumerate(j['materials'])}
        # 每個材質「每公尺幾個 UV」（套了 KHR_texture_transform 之後），量原本的三角形
        out, _, _ = SR.glb_meshes(SRC)
        dens = {}
        for node, mn, Pm, I, UV in out:
            if UV is None or mn not in mats:
                continue
            T = Pm[I]; U = UV[I]
            a3 = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
            au = np.abs(np.cross(np.c_[U[:, 1] - U[:, 0], np.zeros(len(U))], np.c_[U[:, 2] - U[:, 0], np.zeros(len(U))])[:, 2])
            ok = a3 > 1e-6
            if ok.sum():
                dens.setdefault(mn, []).append(np.sqrt(au[ok] / a3[ok]))
        dens = {k: float(np.median(np.concatenate(v))) for k, v in dens.items()}
        add = bytearray(binb)
        while len(add) % 4:
            add.append(0)

        def put(arr, ctype, typ, target=None, minmax=False):
            arr = np.ascontiguousarray(arr)
            while len(add) % 4:
                add.append(0)
            off = len(add); add.extend(arr.tobytes())
            bv = dict(buffer=0, byteOffset=off, byteLength=arr.nbytes)
            if target:
                bv['target'] = target
            j['bufferViews'].append(bv)
            a = dict(bufferView=len(j['bufferViews']) - 1, componentType=ctype, count=int(arr.shape[0]), type=typ)
            if minmax:
                a['min'] = arr.min(0).tolist(); a['max'] = arr.max(0).tolist()
            j['accessors'].append(a)
            return len(j['accessors']) - 1
        # 1) 新零件：每個材質一個 primitive（量化：整組零件一個外框）
        prims = []
        Pall = P.reshape(-1, 3).astype(np.float64)
        # 位置不量化（float32）：整條街 200 m 量化成 int16 一格 3 mm，窗戶零件故意錯開的 2～6 mm 會被吃掉 → 又共面（第一次 294 組）
        QC = np.zeros(3); QS = np.ones(3)
        for k, mn in enumerate(mats):
            if mn not in mid:
                print('  !! 沒有材質', mn); continue
            T = P[M == k].astype(np.float64)
            if not len(T):
                continue
            N = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
            # UV（公尺）：每個三角形在自己的平面上取正交座標（等距 → R04 不拉伸）。V0.3.12 版直立面用 u＝x＋z、|ny|>0.7 當朝上，
            #   斜放的 X 木條側面被拉長（R04 20 個零件）→ 改成：木頭類 v 沿零件長軸（木紋）、其他 v 沿高度（朝上的面 u＝x）
            uv = meter_uv(T, N, GA[M == k], MAC.fnm(mn, GRAINY))
            m = j['materials'][mid[mn]]
            tt = m.get('pbrMetallicRoughness', {}).get('baseColorTexture', {}).get('extensions', {}).get('KHR_texture_transform', {})
            sc = np.array(tt.get('scale', [1, 1]), float)
            uv = uv * dens.get(mn, 1.0) / sc
            # 檔案小一點：同位置＋法線＋UV 的頂點合併（方盒每面 4 點共用）＋KHR_mesh_quantization（位置 int16、法線 int8，跟原檔同一種做法）
            Pv = T.reshape(-1, 3); Nv = np.repeat(N, 3, 0); Uv = uv.reshape(-1, 2)
            qp = np.round(Pv * 1e4).astype(np.int64)        # 0.1 mm（只拿來合併頂點）
            nq = Nv * QS; nq /= np.maximum(np.linalg.norm(nq, axis=1, keepdims=True), 1e-12)
            qn = np.round(nq * 127).clip(-127, 127).astype(np.int8)
            key = np.concatenate([qp, qn, np.round(Uv * 4096).astype(np.int64)], 1).astype(np.int64)
            _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
            n4 = np.zeros((len(first), 4), np.int8); n4[:, :3] = qn[first]
            pa = put(Pv[first].astype(np.float32), 5126, 'VEC3', 34962, True)
            na = put(n4, 5120, 'VEC3', 34962); j['accessors'][na]['normalized'] = True; j['bufferViews'][-1]['byteStride'] = 4
            ua = put(Uv[first].astype(np.float32), 5126, 'VEC2', 34962)
            idx = inv.ravel()
            ia = put(idx.astype(np.uint16 if len(first) < 65536 else np.uint32), 5123 if len(first) < 65536 else 5125, 'SCALAR', 34963)
            prims.append(dict(attributes=dict(POSITION=pa, NORMAL=na, TEXCOORD_0=ua), indices=ia, material=mid[mn], mode=4))
        j['meshes'].append(dict(name='hd_decor', primitives=prims))
        j['nodes'].append(dict(name='hd_decor_q', mesh=len(j['meshes']) - 1))
        j['nodes'].append(dict(name='hd_decor', children=[len(j['nodes']) - 1]))
        j['scenes'][j.get('scene', 0)]['nodes'].append(len(j['nodes']) - 1)
        # V0.3.13：原本零件的 UV 拉伸（R04）依公尺重新投影（保留原本貼圖方向）
        nfix = fix_stretch(j, binb, put, np, SR, MAC)
        # 2) 灰泥換色：依三角形世界 x 分段，索引分成幾個 primitive、各用一個「原材質 × 色調」的新材質
        HP = R['house_tint']
        PW = MAC.node_parent_world(j, np)
        loc = {}
        for n in j['nodes']:
            if 'mesh' in n:
                loc.setdefault(n['mesh'], MAC.node_local(n, np))
        newmat = {}
        nsplit = 0
        for mi_, me in enumerate(j['meshes'][:-1]):
            W = PW.get(me.get('name'), np.eye(4)) @ loc.get(mi_, np.eye(4))
            newp = []
            for pr in me['primitives']:
                mn = j['materials'][pr['material']]['name'] if pr.get('material') is not None else ''
                if not MAC.fnm(MAC.base_mat(mn), HP['mats']) or 'indices' not in pr:
                    newp.append(pr); continue
                Pv = SR.acc(j, add, pr['attributes']['POSITION']) @ W[:3, :3].T + W[:3, 3]      # add：fix_stretch 換過的 accessor 在新資料裡
                I = SR.acc(j, add, pr['indices']).astype(np.int64).reshape(-1, 3)
                cw = Pv[I].mean(1)
                side = (cw[:, 2] > 0.5).astype(int)
                k = (np.floor((cw[:, 0] - HP['offset']) / HP['bin']).astype(int) * 2 + side * 5) % len(HP['tints'])
                for t in np.unique(k):
                    key = (pr['material'], int(t))
                    if key not in newmat:
                        m2 = json.loads(json.dumps(j['materials'][pr['material']]))
                        m2['name'] = '%s_t%d' % (mn, t)
                        f = m2.setdefault('pbrMetallicRoughness', {}).setdefault('baseColorFactor', [1, 1, 1, 1])
                        m2['pbrMetallicRoughness']['baseColorFactor'] = [min(1.0, f[c] * HP['tints'][t][c]) for c in range(3)] + [f[3]]
                        j['materials'].append(m2); newmat[key] = len(j['materials']) - 1
                    sub = I[k == t].ravel()
                    ia = put(sub.astype(np.uint32 if sub.max() > 65535 else np.uint16), 5125 if sub.max() > 65535 else 5123, 'SCALAR', 34963)
                    p2 = json.loads(json.dumps(pr)); p2['indices'] = ia; p2['material'] = newmat[key]
                    newp.append(p2); nsplit += 1
            me['primitives'] = newp
        j['buffers'] = [dict(byteLength=len(add))]
        SR.save_glb(OUT[lv], j, add)
        print('%s → %s：新零件 %d 三角形（%d 個材質）、灰泥分色 %d 個 primitive、UV 拉伸重投影 %s、%.2f MB' % (lv, os.path.relpath(OUT[lv], ROOT), len(P), len(prims), nsplit, nfix, os.path.getsize(OUT[lv]) / 1e6))


def cmd_uvfix(paths):
    """V0.3.13：coplanar_fix 推頂點（3 mm）之後，薄零件（鐵件、木條側面）的 3D 形狀變了、UV 沒變 → R04 拉伸又冒出來（第一次 0 → 292）。
    所以共面修到 0 之後再跑一次 fix_stretch（只換 UV、複製頂點，位置不動 → 不會再產生共面）。"""
    import numpy as np
    if os.path.isdir('C:/Users/ethan/Tools/blender_py311_site'):
        sys.path.insert(0, 'C:/Users/ethan/Tools/blender_py311_site')
    sys.path.insert(0, os.path.join(MODELS, 'src_scene'))
    import scene_realism as SR
    sys.path.insert(0, HERE)
    import make_anime_c as MAC
    for path in paths:
        j, binb = SR.load_glb(path)
        add = bytearray(binb)
        while len(add) % 4:
            add.append(0)

        def put(arr, ctype, typ, target=None, minmax=False):
            arr = np.ascontiguousarray(arr)
            while len(add) % 4:
                add.append(0)
            off = len(add); add.extend(arr.tobytes())
            bv = dict(buffer=0, byteOffset=off, byteLength=arr.nbytes)
            if target:
                bv['target'] = target
            j['bufferViews'].append(bv)
            a = dict(bufferView=len(j['bufferViews']) - 1, componentType=ctype, count=int(arr.shape[0]), type=typ)
            j['accessors'].append(a)
            return len(j['accessors']) - 1
        nfix = fix_stretch(j, binb, put, np, SR, MAC, skip_decor=False)
        j['buffers'] = [dict(byteLength=len(add))]
        # 沒人用的舊 accessor／bufferView 拿掉（檔案不要一直變大）
        sys.path.insert(0, HERE)
        import make_lods as ML
        bvdata = [bytes(add[bv.get('byteOffset', 0): bv.get('byteOffset', 0) + bv['byteLength']]) for bv in j['bufferViews']]
        j, data = ML.compact(j, bvdata)
        ML.glb_write(path, j, data)
        print('%s：UV 拉伸重投影 %s、%.2f MB' % (os.path.relpath(path, ROOT), nfix, os.path.getsize(path) / 1e6))


if __name__ == '__main__':
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    if argv and argv[0] == 'blender':
        bl_main(argv[1].split(','))
    elif argv and argv[0] == 'uvfix':
        cmd_uvfix(argv[1:])
    elif argv and argv[0] == 'write':
        cmd_write(tuple(argv[1].split(',')) if len(argv) > 1 else ('h', 'u'))
    else:
        print(__doc__)
