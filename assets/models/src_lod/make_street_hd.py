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
  3. python -X utf8 assets/models/src_lod/make_lods.py stats（lods.json 的 高／極高 雜湊）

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
        Ts = [np.asarray(T).reshape(-1, 3, 3) for T, _ in coll]
        P = np.concatenate(Ts) if Ts else np.zeros((0, 3, 3))
        mats = sorted({m for _, m in coll})
        M = np.concatenate([np.full(len(T), mats.index(m), np.int32) for T, (_, m) in zip(Ts, coll)]) if Ts else np.zeros(0, np.int32)
        np.savez_compressed(os.path.join(WORK, 'parts_%s.npz' % lv), P=P, M=M, mats=np.array(mats))
        print('%s：窗 %d 扇、木箱 %d 個、零件三角形 %d、%.1f 秒' % (lv, nwin, ncr, len(P), time.time() - t0))
    print('MCP 步驟結束')


# ───────────── 一般 Python：寫 glb ─────────────
def cmd_write():
    import numpy as np
    sys.path.insert(0, os.path.join(MODELS, 'src_scene'))
    import scene_realism as SR
    sys.path.insert(0, HERE)
    import make_anime_c as MAC
    for lv in ('h', 'u'):
        R = rules(lv)
        j, binb = SR.load_glb(SRC)
        Z = np.load(os.path.join(WORK, 'parts_%s.npz' % lv))
        P, M, mats = Z['P'], Z['M'], [str(x) for x in Z['mats']]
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
            # UV（公尺）：朝上／朝下的面 u＝x、v＝z；直立的面 u＝x＋z（沿牆水平）、v＝高度
            up = np.abs(N[:, 1]) > 0.7
            uv = np.zeros((len(T), 3, 2))
            uv[up, :, 0] = T[up][:, :, 0]; uv[up, :, 1] = T[up][:, :, 2]
            uv[~up, :, 0] = T[~up][:, :, 0] + T[~up][:, :, 2]; uv[~up, :, 1] = T[~up][:, :, 1]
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
                Pv = SR.acc(j, binb, pr['attributes']['POSITION']) @ W[:3, :3].T + W[:3, 3]
                I = SR.acc(j, binb, pr['indices']).astype(np.int64).reshape(-1, 3)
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
        print('%s → %s：新零件 %d 三角形（%d 個材質）、灰泥分色 %d 個 primitive、%.2f MB' % (lv, os.path.relpath(OUT[lv], ROOT), len(P), len(prims), nsplit, os.path.getsize(OUT[lv]) / 1e6))


if __name__ == '__main__':
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    if argv and argv[0] == 'blender':
        bl_main(argv[1].split(','))
    elif argv and argv[0] == 'write':
        cmd_write()
    else:
        print(__doc__)
