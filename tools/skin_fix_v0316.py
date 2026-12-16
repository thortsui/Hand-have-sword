# -*- coding: utf-8 -*-
"""
skin_fix_v0316.py — skin_audit.py 找到的「明確錯誤」蒙皮權重修正（V0.3.16，2026-12-16）。直接改 glb 裡的 JOINTS_0／WEIGHTS_0（原地覆寫，
其他資料、貼圖、動畫一個位元組都不動），不經 Blender 重新匯出。

規則（只改下面這些點，其他頂點權重原封不動）：
  R1 neutral：掛在 neutral_bone（Blender 匯出時沒有頂點群組的點，動畫時留在原地）的權重 → 改給 head（主角頭髮底層 hair_base）
  R2 side：非布料、有左右之分的骨頭（clavicle_l…）牽動到身體另一側（離中線 > 0.04 身高）的點 → 權重移到鏡像骨頭（_l↔_r）
  R3 wrap：披在肩上的布（prim 名含 cloak／cape／shawl）領口掛 head 的權重 → neck_01（披風不跟著轉頭）；
           再把整片布的權重做 20 次鄰點平滑（每次：自己 50%＋鄰點平均 50%，同一個 prim 內、焊接重合點），
           去掉相鄰點權重斷層（例如 head 0.96 緊鄰 upperarm 0.4）在抬手時撕出的碎片／尖刺
  R4 lining：背心內裡（vest_in）跟外層（vest）同位置（< 1 cm）的點，權重差很多（L1 > 0.5）→ 照抄外層
  R5 breastplate：守衛胸甲（鋼板）上的 upperarm_* 權重 → clavicle_*、thigh_* → pelvis（抬手／抬腿時胸甲不會被拉長 3～4 倍）
  R6 stray：跑掉的頂點（相連邊最短 >0.15 身高、是鄰點最短邊中位數 8 倍以上、離骨架 >0.2 身高）→ 位置＝相鄰一圈平均、權重＝相鄰平均
       （主角斗篷 1 個點：原本權重 thumb_03_r，從左肩拉出一根到右手的長刺；所有畫質都有）。這條會改 POSITION 和該 accessor 的 min／max
  動漫版（toon_l／toon_m：整個人合成一個網格，沒有 prim 名）：R1、R2 直接套；R3、R4 從修好的高畫質原檔用最近點（< 1% 身高）抄改過的點
  每個點最後只留最大 4 個影響、和＝1（WEIGHTS 是 0～255 的整數格式時，和剛好 255）。

用法：
  python -X utf8 tools/skin_fix_v0316.py <輸入.glb> <輸出.glb> [--ref <修好的高畫質.glb> --ref-orig <原高畫質.glb>] [--rules R1,R2,R3,R4]
  輸出會印出每條規則改了幾個點。
"""
import sys, os, json, struct, argparse, re
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from glb_skin import GLB, skin_points  # noqa: E402
import skin_audit as SA  # noqa: E402


def dense_of(J, W, nJ):
    D = np.zeros((len(J), nJ))
    for k in range(J.shape[1]):
        np.add.at(D, (np.arange(len(J)), J[:, k]), W[:, k])
    return D


def top4(D):
    idx = np.argsort(-D, axis=1)[:, :4]
    w = np.take_along_axis(D, idx, 1)
    w = np.maximum(w, 0)
    s = w.sum(1, keepdims=True); s[s == 0] = 1
    return idx, w / s


def mirror_name(n):
    if n.endswith('_l'):
        return n[:-2] + '_r'
    if n.endswith('_r'):
        return n[:-2] + '_l'
    return None


R3_ITER, R3_CLOTH = 20, 1.01
TOON_SMOOTH = 8   # 動漫版抄完後平滑次數
REF_ALL = False   # 動漫版：True＝對應到那些 prim 的點全部照抄（不只改過的點）
WRAP_RE = re.compile(r'cloak|cape|shawl')   # 披在肩上的布：披風（守衛）、斗篷（主角）、披肩（未婚妻）


def fix(path, out, rules, ref=None, ref_orig=None):
    rep, ctx = SA.audit_file(path, samples=1)
    g, rig, prims = ctx['g'], ctx['rig'], ctx['prims']
    X0, h, PR = ctx['X0'], ctx['h'], ctx['PR']
    nJ = rig.nJ; names = rig.names
    D0 = dense_of(ctx['J'], ctx['W'], nJ)
    D = D0.copy()
    log = {}
    # R1 neutral → head
    if 'R1' in rules and rig.neutral:
        hd = names.index('head'); n = 0
        for k in rig.neutral:
            m = D[:, k] > 0; n += int(m.sum())
            D[m, hd] += D[m, k]; D[m, k] = 0
        log['R1'] = n
    # R2 左右錯置
    if 'R2' in rules:
        P0 = rig.jpos(rig.W0)
        Lk = [k for k, nm in enumerate(names) if SA.sided(nm) == 1 and not nm.startswith('cloth')]
        Rk = [k for k, nm in enumerate(names) if SA.sided(nm) == -1 and not nm.startswith('cloth')]
        lat = P0[Lk].mean(0) - P0[Rk].mean(0); lat /= np.linalg.norm(lat)
        ctr = (P0[Lk].mean(0) + P0[Rk].mean(0)) / 2
        sv = (X0 - ctr) @ lat
        n = 0
        for k, nm in enumerate(names):
            sd = SA.sided(nm)
            if sd == 0 or nm.startswith('cloth'):
                continue
            mn = mirror_name(nm)
            if mn not in names:
                continue
            mk = names.index(mn)
            m = (D[:, k] > 0.02) & (sd * sv < -SA.TH['side_margin'] * h)
            n += int(m.sum())
            D[m, mk] += D[m, k]; D[m, k] = 0
        log['R2'] = n
    # R6 跑掉的頂點：主角斗篷有 1 個點在身體前方 70 cm（權重 thumb_03_r），4 個三角形從左肩拉成一根長刺（所有畫質都有）
    #    偵測：相連的邊最短都 > 0.15 身高、是鄰點自己最短邊中位數的 8 倍以上、離骨架 > 0.2 身高
    #    修法：位置＝相鄰點（填洞的一圈）的平均（原始存放單位），權重＝相鄰點權重平均
    moved = {}
    if 'R6' in rules:
        E = ctx['E']
        L = np.linalg.norm(X0[E[:, 0]] - X0[E[:, 1]], axis=1)
        mnE = np.full(len(X0), np.inf); np.minimum.at(mnE, E[:, 0], L); np.minimum.at(mnE, E[:, 1], L)
        A_, B_, _ = rig.segs(rig.jpos(rig.W0))
        offs = np.cumsum([0] + [len(p['pos']) for p in prims])
        nbr = [[] for _ in range(len(X0))]
        for a_, b_ in E:
            nbr[a_].append(b_); nbr[b_].append(a_)
        dskel = lambda idx: SA.pt_seg_dist(X0[idx], A_, B_).min(1)
        S = set()
        for v in np.where((mnE > 0.15 * h) & np.isfinite(mnE))[0]:
            nb = np.unique(nbr[v])
            if mnE[v] > 8 * np.median(mnE[nb]) and dskel(np.array([v]))[0] > 0.2 * h:
                # 從這個點往外長：鄰點離骨架也 > 0.12 身高的一起算（極高畫質細分過，長刺中間也有點）
                st = [int(v)]
                while st:
                    u = st.pop()
                    if u in S:
                        continue
                    S.add(u)
                    for w_ in nbr[u]:
                        if w_ not in S and dskel(np.array([w_]))[0] > 0.12 * h:
                            st.append(int(w_))
        if S:
            Sl = np.array(sorted(S))
            # 位置（原始存放單位）和權重：邊界固定、S 內做 200 次鄰點平均（等於把洞用平的一片補起來）
            raw = {int(v): prims[int(PR[v])]['pos'][v - offs[int(PR[v])]].astype(float).copy() for v in set(Sl.tolist()) | {int(w_) for v in Sl for w_ in nbr[v]}}
            for _ in range(200):
                for v in Sl:
                    raw[int(v)] = np.mean([raw[int(w_)] for w_ in nbr[v]], 0)
                    D[v] = D[nbr[v]].mean(0)
            for v in Sl:
                pi = int(PR[v]); moved[int(v)] = (pi, int(v - offs[pi]), raw[int(v)])
        log['R6'] = len(moved)
    has_names = len(prims) > 1
    # R3 披風
    if 'R3' in rules and has_names:
        cp = [i for i, p in enumerate(prims) if WRAP_RE.search(p['nname'])]
        if cp:
            cm = np.isin(PR, cp)
            hd, nk = names.index('head'), names.index('neck_01')
            m = cm & (D[:, hd] > 0)
            log['R3_head'] = int(m.sum())
            D[m, nk] += D[m, hd]; D[m, hd] = 0
            cloth = np.array([nm.startswith('cloth') for nm in names])
            free = cm & (D[:, cloth].sum(1) < R3_CLOTH)
            # 焊接後的鄰接（同 prim 內）
            wid = SA.weld(X0 + PR[:, None] * 1000.0, 1e-5 * h)
            E = ctx['E']; wE = np.unique(np.sort(wid[E], 1), axis=0); wE = wE[wE[:, 0] != wE[:, 1]]
            nW = wid.max() + 1
            Dw = np.zeros((nW, nJ)); cnt = np.zeros(nW)
            np.add.at(Dw, wid, D); np.add.at(cnt, wid, 1); Dw /= np.maximum(cnt, 1)[:, None]
            fw = np.zeros(nW, bool); fw[wid[free]] = True
            # 焊接點若有任何一個非 free（例如布料骨頭的點）就不動
            nf = np.zeros(nW, bool); nf[wid[~free]] = True; fw &= ~nf
            deg = np.bincount(wE.ravel(), minlength=nW).astype(float)
            for _ in range(R3_ITER):
                S = np.zeros_like(Dw)
                np.add.at(S, wE[:, 0], Dw[wE[:, 1]]); np.add.at(S, wE[:, 1], Dw[wE[:, 0]])
                avg = S / np.maximum(deg, 1)[:, None]
                Dw[fw] = 0.5 * Dw[fw] + 0.5 * avg[fw]
            sel = free & fw[wid]
            D[sel] = Dw[wid[sel]]
            log['R3_smooth'] = int(sel.sum())
    # R4 背心內裡抄外層
    if 'R4' in rules and has_names:
        from scipy.spatial import cKDTree
        n = 0
        for i, p in enumerate(prims):
            if not (p['mat'].startswith('M_vest_in')):
                continue
            shell = [k for k, q in enumerate(prims) if q['nname'] == p['nname'] and q['mat'].startswith('M_vest') and not q['mat'].startswith('M_vest_in')]
            if not shell:
                continue
            sm = np.isin(PR, shell); si = np.where(sm)[0]
            vi = np.where(PR == i)[0]
            d, nn = cKDTree(X0[si]).query(X0[vi])
            l1 = np.abs(D[vi] - D[si[nn]]).sum(1)
            m = (d < 0.01) & (l1 > 0.5)
            D[vi[m]] = D[si[nn[m]]]; n += int(m.sum())
        log['R4'] = n
    # R5 胸甲（硬的鋼板）不該被上臂／大腿拉：upperarm_* → clavicle_*、thigh_* → pelvis
    if 'R5' in rules and has_names:
        bp = [i for i, p in enumerate(prims) if 'breastplate' in p['nname']]
        if bp:
            bm = np.isin(PR, bp); n = 0
            for src, dst in (('upperarm_l', 'clavicle_l'), ('upperarm_r', 'clavicle_r'), ('thigh_l', 'pelvis'), ('thigh_r', 'pelvis')):
                if src in names and dst in names:
                    k, d = names.index(src), names.index(dst)
                    m = bm & (D[:, k] > 0); n += int(m.sum())
                    D[m, d] += D[m, k]; D[m, k] = 0
            log['R5'] = n
    # 動漫版：R3／R4 從修好的高畫質抄
    if ref and ('R3' in rules or 'R4' in rules or 'R5' in rules) and not has_names:
        from scipy.spatial import cKDTree
        _, cr = SA.audit_file(ref, samples=1); _, co = SA.audit_file(ref_orig, samples=1)
        Dn = dense_of(cr['J'], cr['W'], nJ); Do = dense_of(co['J'], co['W'], nJ)
        # 原檔 R1／R2 也算在 Do→Dn 的差裡；只抄「R3／R4 才改的點」：先把 R1、R2 套在 Do 上比較
        changed = np.abs(Dn - Do).sum(1) > 1e-6
        rid = cr['rig'].names
        assert rid == names, '骨頭順序不同'
        d, nn = cKDTree(cr['X0']).query(X0)
        m = (d < 0.01 * h) & (changed[nn] | REF_ALL)
        # 同一塊面才抄：動漫版原本的權重要跟高畫質原檔對應點的原權重像（L1 < 0.3），避免把胸前別塊（例如 spine_03 的衣領）抄成斗篷權重
        m &= np.abs(D0 - Do[nn]).sum(1) < 0.3
        # R1／R2 已經直接套過的點：只有在 ref 的改動不是 R1／R2 時才抄（披風、背心內裡的 prim）
        refp = np.array([bool(WRAP_RE.search(cr['prims'][cr['PR'][j]]['nname'])) or cr['prims'][cr['PR'][j]]['mat'].startswith('M_vest_in') or 'breastplate' in cr['prims'][cr['PR'][j]]['nname'] for j in nn])
        m &= refp
        if moved:
            m[list(moved)] = False
        D[m] = Dn[nn[m]]
        log['ref_copy'] = int(m.sum())
        # 抄過來的區域跟旁邊沒抄的點之間會有權重落差 → 抄過的點＋外圍一圈做 TOON_SMOOTH 次鄰點平滑（同 R3 做法，焊接重合點）
        if TOON_SMOOTH and m.any():
            E = ctx['E']
            wid = SA.weld(X0, 1e-5 * h)
            wE = np.unique(np.sort(wid[E], 1), axis=0); wE = wE[wE[:, 0] != wE[:, 1]]
            nW = wid.max() + 1
            Dw = np.zeros((nW, nJ)); cnt = np.zeros(nW)
            np.add.at(Dw, wid, D); np.add.at(cnt, wid, 1); Dw /= np.maximum(cnt, 1)[:, None]
            fw = np.zeros(nW, bool); fw[wid[m]] = True
            ring = fw.copy(); ring[wE[fw[wE[:, 0]], 1]] = True; ring[wE[fw[wE[:, 1]], 0]] = True
            deg = np.bincount(wE.ravel(), minlength=nW).astype(float)
            for _ in range(TOON_SMOOTH):
                S_ = np.zeros_like(Dw)
                np.add.at(S_, wE[:, 0], Dw[wE[:, 1]]); np.add.at(S_, wE[:, 1], Dw[wE[:, 0]])
                avg = S_ / np.maximum(deg, 1)[:, None]
                Dw[ring] = 0.5 * Dw[ring] + 0.5 * avg[ring]
            sel = ring[wid]
            if moved:
                sel[list(moved)] = False
            D[sel] = Dw[wid[sel]]
            log['toon_smooth'] = int(sel.sum())
    changed = np.abs(D - D0).sum(1) > 1e-6
    log['changed_total'] = int(changed.sum())
    # ---------- 寫回 ----------
    with open(path, 'rb') as f:
        data = bytearray(f.read())
    # 找 BIN chunk 位移
    jl = struct.unpack_from('<I', data, 12)[0]
    bin_off = 12 + 8 + jl + 8
    off = 0
    for pi, p in enumerate(prims):
        n = len(p['pos'])
        sl = slice(off, off + n); off += n
        if not changed[sl].any():
            continue
        idx, w = top4(D[sl])
        mesh = g.j['meshes'][g.nodes[p['node']]['mesh']]['primitives'][p['prim']]['attributes']
        for key, arr in (('JOINTS_0', idx), ('WEIGHTS_0', w)):
            a = g.j['accessors'][mesh[key]]
            bv = g.j['bufferViews'][a['bufferView']]
            o = bin_off + bv.get('byteOffset', 0) + a.get('byteOffset', 0)
            ct = a['componentType']
            if key == 'JOINTS_0':
                dt = np.uint8 if ct == 5121 else np.uint16
                old = np.frombuffer(bytes(data[o:o + n * 4 * np.dtype(dt).itemsize]), dt).reshape(n, 4)
                new = old.copy()
                ch = changed[sl]   # 沒改的點保留原本的 joint 排列
                ii = idx[ch].copy(); ii[w[ch] == 0] = 0   # 權重 0 的槽 joint 設 0
                new[ch] = ii.astype(dt)
                b = new.tobytes()
            else:
                ch = changed[sl]
                if ct == 5126:
                    old = np.frombuffer(bytes(data[o:o + n * 16]), np.float32).reshape(n, 4)
                    new = old.copy(); new[ch] = w[ch].astype(np.float32)
                elif ct == 5121 and a.get('normalized'):
                    old = np.frombuffer(bytes(data[o:o + n * 4]), np.uint8).reshape(n, 4)
                    new = old.copy()
                    q = np.floor(w[ch] * 255).astype(int)
                    rem = 255 - q.sum(1)
                    frac = w[ch] * 255 - q
                    for r in range(len(q)):
                        for kk in np.argsort(-frac[r])[:rem[r]]:
                            q[r, kk] += 1
                    new[ch] = q.astype(np.uint8)
                elif ct == 5123 and a.get('normalized'):
                    old = np.frombuffer(bytes(data[o:o + n * 8]), np.uint16).reshape(n, 4)
                    new = old.copy(); q = np.round(w[ch] * 65535).astype(int); q[:, 0] += 65535 - q.sum(1); new[ch] = q.astype(np.uint16)
                else:
                    raise RuntimeError('不支援的權重格式 %s' % ct)
                b = new.tobytes()
            data[o:o + len(b)] = b
    if moved:
        jj = g.j
        for v, (pi, lv, raw) in moved.items():
            p = prims[pi]
            acc_i = jj['meshes'][g.nodes[p['node']]['mesh']]['primitives'][p['prim']]['attributes']['POSITION']
            a = jj['accessors'][acc_i]; bv = jj['bufferViews'][a['bufferView']]
            ct = a['componentType']; dt = {5126: np.float32, 5122: np.int16, 5123: np.uint16, 5120: np.int8, 5121: np.uint8}[ct]
            es = np.dtype(dt).itemsize * 3; stride = bv.get('byteStride') or es
            o = bin_off + bv.get('byteOffset', 0) + a.get('byteOffset', 0) + lv * stride
            val = raw.astype(np.float32) if ct == 5126 else np.round(raw).astype(dt)
            data[o:o + es] = val.astype(dt).tobytes()
            # 這個 accessor 的 min／max 重算
            n = a['count']
            if stride == es:
                arr = np.frombuffer(bytes(data[bin_off + bv.get('byteOffset', 0) + a.get('byteOffset', 0):][:n * es]), dt).reshape(n, 3)
            else:
                base = bin_off + bv.get('byteOffset', 0) + a.get('byteOffset', 0)
                arr = np.stack([np.frombuffer(bytes(data[base + i * stride:base + i * stride + es]), dt) for i in range(n)])
            if 'min' in a:
                a['min'] = [float(x) if ct == 5126 else int(x) for x in arr.min(0)]
                a['max'] = [float(x) if ct == 5126 else int(x) for x in arr.max(0)]
        js = json.dumps(jj, ensure_ascii=False, separators=(',', ':')).encode('utf8')
        js += b' ' * ((4 - len(js) % 4) % 4)
        binc = bytes(data[12 + 8 + jl:])   # BIN chunk（含 8 位元組標頭）原樣
        total = 12 + 8 + len(js) + len(binc)
        data = bytearray(struct.pack('<III', 0x46546C67, 2, total) + struct.pack('<II', len(js), 0x4E4F534A) + js + binc)
    with open(out, 'wb') as f:
        f.write(bytes(data))
    return log


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('inp'); ap.add_argument('out')
    ap.add_argument('--rules', default='R1,R2,R6,R3,R4,R5')
    ap.add_argument('--ref', default=''); ap.add_argument('--ref-orig', default='')
    ap.add_argument('--ref-all', action='store_true'); ap.add_argument('--r3iter', type=int, default=20); ap.add_argument('--r3cloth', type=float, default=1.01)
    a = ap.parse_args()
    R3_ITER, R3_CLOTH = a.r3iter, a.r3cloth
    REF_ALL = a.ref_all
    log = fix(a.inp, a.out, a.rules.split(','), a.ref or None, a.ref_orig or None)
    print(os.path.basename(a.inp), json.dumps(log, ensure_ascii=False))
