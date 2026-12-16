# -*- coding: utf-8 -*-
"""
skin_audit.py — 遊戲實際會載入的「有骨架角色 glb」蒙皮權重＋動畫變形全面檢查（V0.3.16，2026-12-16）

【範圍】從 assets/models/lods.json（fx3d/lod.js 讀的清單）展開 chars/* 的 低 toon_l／中 toon_m／高 原檔／極高 _u／手機高 _k／手機極高 _uk，
  再加 fx3d/chars.js 在 lod.js 壞掉時的備援 _m。怪物（glbmon.js）的 glb 沒有 skin（程式動畫），掃到沒有 skin 就記一筆跳過。
【檢查】（全部用數字；門檻見 TH）
  A 權重基本：權重和≈1、NaN／負值、零權重頂點、joint 索引超出範圍、同一頂點重複 joint、掛在 neutral_bone（Blender 匯出時沒有群組的點）
  B 牽動錯位：最大權重骨頭離頂點的距離（點到骨段，÷身高）比最近骨頭遠很多；左右錯置（_l/_L 骨頭牽動另一側）；
    跟四周鄰點的主骨頭都不同、而且在骨架上也不相鄰的孤立點
  C 動畫中變形：每片段取 N 個時間點 CPU 蒙皮 → 邊長比（>2 或 <0.4）、頂點飛出（離最近骨段比靜止時多 >0.15 身高）、
    手／前臂插進軀幹（離脊椎折線 < 0.5×軀幹半徑）、剛體配件（劍、槍、金屬件）邊長變化
  D 同角色各畫質：骨頭名、IBM、片段名／長度、骨頭動畫一致；權重（最近點對應）主骨頭一致率、各時間點位移差
【用法】（專案根目錄）
  python docs/experiments/scratch_backup/local_run.py python -X utf8 tools/skin_audit.py --char 01-hero [--out docs/experiments/skin_audit/01-hero.json] [--samples 13] [--img]
  --char 可給多個（逗號分隔）或 all；--files 直接給 glb 路徑（修正後重跑用，不做 D）
"""
import os, sys, json, argparse, re, time
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from glb_skin import GLB, skin_points  # noqa: E402

MODELS = os.path.join(ROOT, 'assets', 'models')
LV_ORDER = ['h', 'u', 'hk', 'uk', 'm', 'l', 'fb_m']
LV_NAME = {'l': '低 toon_l', 'm': '中 toon_m', 'h': '高 原檔', 'u': '極高 _u', 'hk': '手機高 _k', 'uk': '手機極高 _uk', 'fb_m': '備援 _m'}
TH = dict(wsum=0.01, far_abs=0.20, far_excess=0.12, side_margin=0.04, side_w=0.2, iso_w=0.5,
          stretch=2.0, squash=0.4, min_edge=2e-4, edge_abs=0.004, fly=0.15, torso_k=0.5, rigid=0.10, lod_disp=0.03)
RIGID_RE = re.compile(r'sword|spear|scabbard|book|brooch|buckle|button|clasp|blade|grip|steel|brass|gold|metal', re.I)


def sided(name):
    n = name
    if re.search(r'(_l$|_L$|_L_|\.L$|Left)', n):
        return 1
    if re.search(r'(_r$|_R$|_R_|\.R$|Right)', n):
        return -1
    return 0


class Rig:
    def __init__(self, g):
        self.g = g
        self.joints, self.ibm = g.skin_info(0)
        self.names = [g.nodes[i].get('name', str(i)) for i in self.joints]
        self.nJ = len(self.joints)
        jset = {n: k for k, n in enumerate(self.joints)}
        self.kparent = [jset.get(g.parent[n], -1) for n in self.joints]
        self.kchildren = [[k2 for k2 in range(self.nJ) if self.kparent[k2] == k] for k in range(self.nJ)]
        self.neutral = [k for k, n in enumerate(self.names) if n == 'neutral_bone']
        self.rest_local = [g.local_rest(i) for i in range(len(g.nodes))]
        self.W0 = g.world(self.rest_local)

    def mats(self, W):
        return np.stack([W[n] for n in self.joints]) @ self.ibm

    def jpos(self, W):
        return np.stack([W[n][:3, 3] for n in self.joints])

    def segs(self, P):
        """每根骨頭的骨段（頭→各子骨頭頭；沒有子骨頭＝點）→ (A, B, owner)"""
        A, B, O = [], [], []
        for k in range(self.nJ):
            ch = [c for c in self.kchildren[k] if c not in self.neutral]
            if not ch:
                A.append(P[k]); B.append(P[k]); O.append(k)
            for c in ch:
                A.append(P[k]); B.append(P[c]); O.append(k)
        return np.array(A), np.array(B), np.array(O)

    def adjacent(self, a, b):
        if a == b:
            return True
        pa, pb = self.kparent[a], self.kparent[b]
        return pa == b or pb == a or (pa >= 0 and pa == pb) or (pa >= 0 and self.kparent[pa] == b) or (pb >= 0 and self.kparent[pb] == a)


def pt_seg_dist(X, A, B):
    """X (n,3), A/B (m,3) → (n,m) 距離（分批避免吃記憶體）"""
    out = np.empty((len(X), len(A)), np.float32)
    AB = B - A
    L2 = np.maximum((AB * AB).sum(1), 1e-12)
    for s in range(0, len(X), 4096):
        x = X[s:s + 4096]
        t = np.clip(((x[:, None, :] - A[None]) * AB[None]).sum(2) / L2[None], 0, 1)
        q = A[None] + t[..., None] * AB[None]
        out[s:s + 4096] = np.linalg.norm(x[:, None, :] - q, axis=2)
    return out


def bone_dist(X, segA, segB, segO, nJ):
    """每個點到每根骨頭（多段取最小）的距離 (n, nJ)"""
    d = pt_seg_dist(X, segA, segB)
    out = np.full((len(X), nJ), np.inf, np.float32)
    for s in range(len(segO)):
        np.minimum(out[:, segO[s]], d[:, s], out=out[:, segO[s]])
    return out


def weld(pos, eps):
    q = np.round(pos / eps).astype(np.int64)
    _, inv = np.unique(q, axis=0, return_inverse=True)
    return inv.ravel()


def edges_of(tri):
    if tri is None or len(tri) == 0:
        return np.zeros((0, 2), np.int64)
    e = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
    e.sort(1)
    return np.unique(e, axis=0)


def audit_file(path, samples=13, keep=False):
    t0 = time.time()
    g = GLB(path)
    try:
        rel = os.path.relpath(path, ROOT).replace('\\', '/')
    except ValueError:   # 在別的磁碟（暫存資料夾）
        rel = path.replace('\\', '/')
    R = {'file': rel, 'size': os.path.getsize(path)}
    if not g.j.get('skins'):
        R['skip'] = '沒有 skin（程式動畫或靜態）'
        return R, None
    rig = Rig(g)
    prims = g.skinned_prims()
    M0 = rig.mats(rig.W0)
    P0 = rig.jpos(rig.W0)
    segA, segB, segO = rig.segs(P0)
    # 全部 prim 串起來
    offs, POS, JJ, WW, ED, PRIM = [0], [], [], [], [], []
    for pi, p in enumerate(prims):
        rest = skin_points(p['pos'], p['J'], p['W'], M0)
        POS.append(rest); JJ.append(p['J']); WW.append(p['W'])
        e = edges_of(p['tri'])
        ED.append(e + offs[-1]); PRIM.append(np.full(len(rest), pi))
        offs.append(offs[-1] + len(rest))
    X0 = np.concatenate(POS); J = np.concatenate(JJ); Wt = np.concatenate(WW); E = np.concatenate(ED); PR = np.concatenate(PRIM)
    nV = len(X0)
    h = float(X0[:, 1].max() - X0[:, 1].min())
    R.update(nJ=rig.nJ, nV=nV, nPrim=len(prims), height=round(h, 4))
    # 骨架左右軸
    Lk = [k for k, n in enumerate(rig.names) if sided(n) == 1 and not n.startswith('cloth')]
    Rk = [k for k, n in enumerate(rig.names) if sided(n) == -1 and not n.startswith('cloth')]
    lat = P0[Lk].mean(0) - P0[Rk].mean(0); lat /= np.linalg.norm(lat)
    ctr = (P0[Lk].mean(0) + P0[Rk].mean(0)) / 2
    R['lat_axis'] = [round(float(x), 3) for x in lat]

    # ---------- A 權重基本 ----------
    nan = ~np.isfinite(Wt)
    Wc = np.where(nan, 0, Wt)
    wsum = Wc.sum(1)
    oor = ((J >= rig.nJ) | (J < 0)) & (Wc > 0)
    dup = np.zeros(nV, bool)
    for a in range(J.shape[1]):
        for b in range(a + 1, J.shape[1]):
            dup |= (J[:, a] == J[:, b]) & (Wc[:, a] > 0) & (Wc[:, b] > 0)
    Jc = np.clip(J, 0, rig.nJ - 1)
    neu = np.zeros(nV, bool)
    for k in rig.neutral:
        neu |= ((Jc == k) & (Wc > 0)).any(1)
    A = dict(sum_bad=int((np.abs(wsum - 1) > TH['wsum']).sum()), sum_maxdev=float(np.abs(wsum - 1).max()),
             nan=int(nan.any(1).sum()), neg=int((Wc < 0).any(1).sum()), zero=int((wsum < 1e-6).sum()),
             oor=int(oor.any(1).sum()), dup=int(dup.sum()), neutral=int(neu.sum()),
             max_infl=int((Wc > 0).sum(1).max()))
    if A['neutral']:
        A['neutral_prims'] = sorted({prims[i]['nname'] + '/' + prims[i]['mat'] for i in np.unique(PR[neu])})
    R['A'] = A

    # ---------- B 牽動錯位 ----------
    dom = Jc[np.arange(nV), Wc.argmax(1)]
    domw = Wc.max(1)
    deform = sorted(set(np.unique(Jc[Wc > 0]).tolist()) - set(rig.neutral))
    BD = bone_dist(X0, segA, segB, segO, rig.nJ)
    d_dom = BD[np.arange(nV), dom]
    d_min = BD[:, deform].min(1) if deform else d_dom
    far = (d_dom > TH['far_abs'] * h) & (d_dom - d_min > TH['far_excess'] * h) & ~neu
    side = np.zeros(nV, bool)
    sv = (X0 - ctr) @ lat
    for c in range(J.shape[1]):
        sb = np.array([sided(rig.names[k]) for k in range(rig.nJ)])[Jc[:, c]]
        cb = np.array([rig.names[k].startswith('cloth') for k in range(rig.nJ)])[Jc[:, c]]
        # 布料骨頭鏈（cloth_*_L_n）靠近中線本來就會左右混合 → 布料骨頭要 >0.5 才算錯置
        side |= (Wc[:, c] > np.where(cb, 0.5, TH['side_w'])) & (sb != 0) & (sb * sv < -TH['side_margin'] * h)
    # 孤立點：跟所有焊接後鄰點主骨頭不同、骨架也不相鄰
    wid = weld(X0 + PR[:, None] * 1000.0, 1e-5 * h)   # 不同 prim 不焊在一起
    wE = np.unique(np.sort(wid[E], 1), axis=0); wE = wE[wE[:, 0] != wE[:, 1]]
    nW = wid.max() + 1
    wdom = np.zeros(nW, np.int64); wdom[wid] = dom
    wdw = np.zeros(nW); wdw[wid] = domw
    adjM = np.array([[rig.adjacent(a, b) for b in range(rig.nJ)] for a in range(rig.nJ)])
    deg = np.bincount(wE.ravel(), minlength=nW)
    ok = np.zeros(nW, np.int64)
    for a, b in ((0, 1), (1, 0)):
        good = adjM[wdom[wE[:, a]], wdom[wE[:, b]]]
        np.add.at(ok, wE[good, a], 1)
    iso_w = (deg >= 2) & (ok == 0) & (wdw > TH['iso_w'])
    iso = iso_w[wid]

    def bone_tally(mask):
        if not mask.any():
            return []
        c = np.bincount(dom[mask], minlength=rig.nJ)
        top = np.argsort(-c)[:5]
        return [[rig.names[k], int(c[k])] for k in top if c[k]]

    def prim_tally(mask):
        if not mask.any():
            return []
        c = np.bincount(PR[mask], minlength=len(prims))
        top = np.argsort(-c)[:5]
        return [[prims[k]['nname'] + '/' + prims[k]['mat'], int(c[k])] for k in top if c[k]]
    R['B'] = dict(far=int(far.sum()), far_max=round(float(((d_dom - d_min) / h)[far].max()) if far.any() else 0, 3),
                  far_bones=bone_tally(far), far_prims=prim_tally(far),
                  side=int(side.sum()), side_bones=bone_tally(side), side_prims=prim_tally(side),
                  iso=int(iso.sum()), iso_bones=bone_tally(iso), iso_prims=prim_tally(iso))

    # ---------- C 動畫中變形 ----------
    L0 = np.linalg.norm(X0[E[:, 0]] - X0[E[:, 1]], axis=1)
    ev = L0 > TH['min_edge'] * h
    E2, L0v = E[ev], L0[ev]
    # 軀幹折線（pelvis→spine→neck）＋半徑
    sp = [rig.names.index(n) for n in ('pelvis', 'spine_01', 'spine_02', 'spine_03', 'neck_01') if n in rig.names]
    bodyp = [i for i, p in enumerate(prims) if 'body' in p['nname']]
    torso_v = np.isin(dom, sp) & (np.isin(PR, bodyp) if bodyp else True)
    def spine_dist(X, P):
        a = np.array([P[sp[i]] for i in range(len(sp) - 1)]); b = np.array([P[sp[i + 1]] for i in range(len(sp) - 1)])
        return pt_seg_dist(X, a, b).min(1)
    r_torso = float(np.median(spine_dist(X0[torso_v], P0))) if torso_v.any() else 0.1 * h
    armk = [k for k, n in enumerate(rig.names) if re.match(r'(hand|lowerarm|index|middle|ring|pinky|thumb)_', n)]
    armv = np.isin(dom, armk) & (domw > 0.5)
    arm_rest = spine_dist(X0[armv], P0) if armv.any() else np.zeros(0)
    arm_ok = arm_rest > TH['torso_k'] * r_torso * 1.5   # 靜止時本來就在外面的點才算
    rig_prim = np.array([bool(RIGID_RE.search(p['nname'] + ' ' + p['mat'])) and 'body' not in p['nname'] for p in prims])
    rigid_e = rig_prim[PR[E2[:, 0]]]
    d0n = d_min  # 靜止時離最近骨頭
    R['torso_r'] = round(r_torso / h, 4)
    clips = g.clips()
    CL = []
    snap = {}
    for c in clips:
        ts = np.linspace(0, c['dur'], samples) if c['dur'] > 0 else np.array([0.0])
        st = dict(name=c['name'], dur=round(c['dur'], 3), n_ch=len(c['ch']), max_r=1.0, min_r=1.0, n_bad_e=0, bad_bones=[], bad_prims=[],
                  fly=0, fly_max=0.0, fly_bones=[], torso=0, torso_bones=[], rigid_max=0.0, rigid_prim='', worst_t=0.0)
        bad_acc = np.zeros(len(E2), bool); fly_acc = np.zeros(nV, bool); tor_acc = np.zeros(nV, bool)
        worst = -1
        for t in ts:
            W = g.world(g.pose_local(c, float(t)))
            Mt = rig.mats(W); Pt = rig.jpos(W)
            X = np.concatenate([skin_points(prims[i]['pos'], prims[i]['J'], prims[i]['W'], Mt) for i in range(len(prims))])
            Lt = np.linalg.norm(X[E2[:, 0]] - X[E2[:, 1]], axis=1)
            r = Lt / L0v
            bad = ((r > TH['stretch']) | (r < TH['squash'])) & (np.abs(Lt - L0v) > TH['edge_abs'] * h)
            st['p999'] = max(st.get('p999', 0), float(np.percentile(np.maximum(r, 1 / np.maximum(r, 1e-6)), 99.9)))
            if bad.any():
                rr = np.where(bad, np.maximum(r, 1 / np.maximum(r, 1e-6)), 0); kk = int(rr.argmax())
                if rr[kk] > st.get('bad_worst', 0):
                    st['bad_worst'] = float(rr[kk]); st['bad_worst_edge'] = [int(E2[kk, 0]), int(E2[kk, 1])]; st['bad_worst_t'] = round(float(t), 3)
                    st['bad_worst_bones'] = [rig.names[dom[E2[kk, 0]]], rig.names[dom[E2[kk, 1]]]]; st['bad_worst_prim'] = prims[PR[E2[kk, 0]]]['nname'] + '/' + prims[PR[E2[kk, 0]]]['mat']
                    st['bad_worst_len'] = [round(float(L0v[kk] / h), 4), round(float(Lt[kk] / h), 4)]
            bad_acc |= bad
            sc = max(r.max(), 1 / max(r.min(), 1e-6))
            if sc > worst:
                worst = sc; st['worst_t'] = round(float(t), 3)
            st['max_r'] = max(st['max_r'], float(r.max())); st['min_r'] = min(st['min_r'], float(r.min()))
            if rigid_e.any():
                rd = np.abs(r[rigid_e] - 1)
                if rd.max() > st['rigid_max']:
                    st['rigid_max'] = float(rd.max()); st['rigid_prim'] = prims[PR[E2[rigid_e][rd.argmax(), 0]]]['nname'] + '/' + prims[PR[E2[rigid_e][rd.argmax(), 0]]]['mat']
            sA, sB, sO = rig.segs(Pt)
            # 飛出：只算主骨頭的距離（快），比靜止時多 >0.15 身高
            dd = np.empty(nV, np.float32)
            for s in range(0, nV, 8192):
                sl = slice(s, s + 8192)
                dd[sl] = bone_dist(X[sl], sA, sB, sO, rig.nJ)[np.arange(min(8192, nV - s)), dom[sl]]
            fl = (dd - d_dom > TH['fly'] * h) & ~neu
            fly_acc |= fl
            st['fly_max'] = max(st['fly_max'], float(((dd - d_dom) / h).max()))
            if armv.any():
                ad = spine_dist(X[armv], Pt)
                tm = np.zeros(nV, bool); tm[np.where(armv)[0]] = (ad < TH['torso_k'] * r_torso) & arm_ok
                tor_acc |= tm
            if keep and c['name'] not in snap:
                pass
        st['n_bad_e'] = int(bad_acc.sum())
        if bad_acc.any():
            bv = np.zeros(nV, bool); bv[E2[bad_acc].ravel()] = True
            st['bad_bones'] = bone_tally(bv); st['bad_prims'] = prim_tally(bv)
        st['fly'] = int(fly_acc.sum()); st['fly_bones'] = bone_tally(fly_acc); st['fly_prims'] = prim_tally(fly_acc)
        st['torso'] = int(tor_acc.sum()); st['torso_bones'] = bone_tally(tor_acc)
        for k in ('max_r', 'min_r', 'fly_max', 'rigid_max', 'p999', 'bad_worst'):
            if k in st:
                st[k] = round(st[k], 3)
        CL.append(st)
    R['C'] = CL
    R['sec'] = round(time.time() - t0, 1)
    ctx = dict(g=g, rig=rig, prims=prims, X0=X0, J=Jc, W=Wc, dom=dom, PR=PR, h=h, E=E, flags=dict(far=far, side=side, iso=iso, neu=neu), clips=clips)
    return R, ctx


# ---------- D 各畫質一致 ----------
def compare(ref, oth, samples=7):
    from scipy.spatial import cKDTree
    gR, gO = ref['g'], oth['g']
    rR, rO = ref['rig'], oth['rig']
    D = {}
    D['joint_names_same'] = rR.names == rO.names
    if not D['joint_names_same']:
        D['joint_diff'] = sorted(set(rR.names) ^ set(rO.names))[:10]
        return D
    D['ibm_maxdiff'] = round(float(np.abs(rR.ibm - rO.ibm).max()), 6)
    cR = {c['name']: c for c in ref['clips']}; cO = {c['name']: c for c in oth['clips']}
    D['clips_same'] = sorted(cR) == sorted(cO)
    if not D['clips_same']:
        D['clip_diff'] = sorted(set(cR) ^ set(cO))
    h = ref['h']
    # 對應點：O 的每個點找 R 最近點（靜止）
    tree = cKDTree(ref['X0'])
    dist, nn = tree.query(oth['X0'], k=1)
    near = dist < 0.01 * h
    D['nn_within_1pct'] = round(float(near.mean()), 4)
    nameR = np.array(rR.names); nameO = np.array(rO.names)
    agree = nameR[ref['dom'][nn]] == nameO[oth['dom']]
    D['dom_agree'] = round(float(agree[near].mean()), 4) if near.any() else 0
    # 權重 L1（用骨頭名對齊；兩邊 joint 順序一樣就直接比）
    def dense(J, W, idx, nJ):
        out = np.zeros((len(idx), nJ))
        for c in range(J.shape[1]):
            np.add.at(out, (np.arange(len(idx)), J[idx, c]), W[idx, c])
        return out
    sub = np.where(near)[0]
    if len(sub) > 20000:
        sub = sub[np.linspace(0, len(sub) - 1, 20000).astype(int)]
    l1 = np.abs(dense(ref['J'], ref['W'], nn[sub], rR.nJ) - dense(oth['J'], oth['W'], sub, rO.nJ)).sum(1)
    D['w_l1_mean'] = round(float(l1.mean()), 4); D['w_l1_p95'] = round(float(np.percentile(l1, 95)), 4)
    dis = ~agree & near
    if dis.any():
        pairs = {}
        for a, b in zip(nameR[ref['dom'][nn[dis]]], nameO[oth['dom'][dis]]):
            pairs[f'{a}→{b}'] = pairs.get(f'{a}→{b}', 0) + 1
        D['dom_diff_top'] = sorted(pairs.items(), key=lambda x: -x[1])[:6]
    # 動畫：骨頭世界座標差＋對應點位移差
    per = []
    for name in sorted(set(cR) & set(cO)):
        a, b = cR[name], cO[name]
        ts = np.linspace(0, a['dur'], samples) if a['dur'] > 0 else [0.0]
        jd, vd, vd99 = 0.0, 0.0, 0.0
        for t in ts:
            WR = gR.world(gR.pose_local(a, float(t))); WO = gO.world(gO.pose_local(b, float(t)))
            jd = max(jd, float(np.abs(rR.jpos(WR) - rO.jpos(WO)).max()))
            MR_, MO_ = rR.mats(WR), rO.mats(WO)
            XR = np.concatenate([skin_points(p['pos'], p['J'], p['W'], MR_) for p in ref['prims']])
            XO = np.concatenate([skin_points(p['pos'], p['J'], p['W'], MO_) for p in oth['prims']])
            d = np.linalg.norm((XO - oth['X0'])[near] - (XR - ref['X0'])[nn[near]], axis=1) / h
            vd = max(vd, float(d.max())); vd99 = max(vd99, float(np.percentile(d, 99)))
        per.append(dict(clip=name, dur_same=abs(a['dur'] - b['dur']) < 1e-4, joint_maxdiff=round(jd, 5), disp_max=round(vd, 4), disp_p99=round(vd99, 4)))
    D['clips'] = per
    return D


# ---------- 小圖 ----------
def render(ctx, out, mask=None, clip=None, t=0.0, view='front', title='', size=480, zoom=None):
    """畫三角形（灰）＋標記點（紅）；view: front（-Z 看）／side／back"""
    from PIL import Image, ImageDraw
    g, rig, prims = ctx['g'], ctx['rig'], ctx['prims']
    if clip is not None:
        W = g.world(g.pose_local(clip, t)); X = np.concatenate([skin_points(p['pos'], p['J'], p['W'], rig.mats(W)) for p in prims])
    else:
        X = ctx['X0']
    E = ctx['E']
    lat = np.array(ctx.get('lat', [1, 0, 0]))
    # 相機：front＝從角色正面（-Z 側）看、back＝從背後、side＝從角色右側（+X）看；depth＝離相機的距離（大＝遠，先畫）
    if view == 'side':
        u, dep = -X[:, 2], -X[:, 0]
    elif view == 'back':
        u, dep = X[:, 0], -X[:, 2]
    else:
        u, dep = -X[:, 0], X[:, 2]
    v = X[:, 1]
    if zoom is not None:
        cu, cv, r = zoom
    else:
        cu, cv, r = (u.max() + u.min()) / 2, (v.max() + v.min()) / 2, max(u.max() - u.min(), v.max() - v.min()) / 2 * 1.05
    S = size / (2 * r)
    px = (u - cu) * S + size / 2; py = size / 2 - (v - cv) * S
    im = Image.new('RGB', (size, size), (250, 250, 250)); dr = ImageDraw.Draw(im)
    tris = []
    off = 0
    for p in prims:
        if p['tri'] is not None:
            tris.append(p['tri'] + off)
        off += len(p['pos'])
    T = np.concatenate(tris)
    order = np.argsort(-dep[T].mean(1))
    n = np.cross(X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]])
    nl = np.linalg.norm(n, axis=1) + 1e-12
    shade = (np.abs(n[:, 0] if view == 'side' else n[:, 2]) / nl)
    for k in order:
        tri = T[k]
        c = int(120 + 110 * shade[k])
        dr.polygon([(px[i], py[i]) for i in tri], fill=(c, c, c))
    if mask is not None and mask.any():
        for i in np.where(mask)[0]:
            dr.ellipse([px[i] - 2, py[i] - 2, px[i] + 2, py[i] + 2], fill=(230, 20, 20))
    if title:
        dr.text((6, 6), title, fill=(0, 0, 160))
    im.save(out)
    return out


BACKUP = ''


def char_files(cid):
    fs = _char_files(cid)
    if BACKUP:   # 修正前：用備份檔（同檔名）
        fs = [(lv, os.path.join(BACKUP, os.path.basename(f)) if os.path.exists(os.path.join(BACKUP, os.path.basename(f))) else f) for lv, f in fs]
    return fs


def _char_files(cid):
    man = json.load(open(os.path.join(MODELS, 'lods.json'), encoding='utf8'))['models']
    ent = man.get('chars/' + cid, {})
    fs = [(lv, os.path.join(MODELS, ent[lv][0])) for lv in LV_ORDER if lv in ent]
    fb = os.path.join(MODELS, 'chars', cid + '_m.glb')
    if os.path.exists(fb):
        fs.append(('fb_m', fb))
    return fs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--char', default='')
    ap.add_argument('--files', default='')
    ap.add_argument('--out', default='')
    ap.add_argument('--samples', type=int, default=13)
    ap.add_argument('--img', default='')
    ap.add_argument('--nolod', action='store_true')
    ap.add_argument('--backup', default='', help='修正前的備份資料夾（有同名檔就用備份）')
    a = ap.parse_args()
    global BACKUP
    BACKUP = a.backup
    res = {}
    if a.files:
        for f in a.files.split(','):
            r, _ = audit_file(f, a.samples)
            res[r['file']] = r
            print(json.dumps(summary(r), ensure_ascii=False))
    else:
        man = json.load(open(os.path.join(MODELS, 'lods.json'), encoding='utf8'))['models']
        chars = [k[6:] for k in man if k.startswith('chars/')] if a.char in ('', 'all') else a.char.split(',')
        for cid in chars:
            ctxs = {}
            out = {'files': {}, 'lod': {}}
            for lv, f in char_files(cid):
                r, ctx = audit_file(f, a.samples)
                r['level'] = lv
                out['files'][lv] = r
                print(json.dumps(summary(r), ensure_ascii=False), flush=True)
                if not a.nolod:
                    if lv == 'h':
                        ctxs['h'] = ctx
                    elif ctx is not None and 'h' in ctxs:
                        out['lod'][lv] = compare(ctxs['h'], ctx)
                        print('  D', lv, json.dumps({k: v for k, v in out['lod'][lv].items() if k != 'clips'}, ensure_ascii=False), flush=True)
                        print('    ', [(c['clip'], c['joint_maxdiff'], c['disp_p99'], c['disp_max']) for c in out['lod'][lv].get('clips', [])], flush=True)
                del ctx
            res[cid] = out
            ctxs.clear()
    if a.out:
        os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True)
        json.dump(res, open(a.out, 'w', encoding='utf8'), ensure_ascii=False, indent=1)


def summary(r):
    if 'skip' in r:
        return {'file': r['file'], 'skip': r['skip']}
    return {'file': r['file'], 'nV': r['nV'], 'h': r['height'], 'A': {k: v for k, v in r['A'].items() if v}, 'B': {k: r['B'][k] for k in ('far', 'side', 'iso')},
            'C': [(c['name'], c['max_r'], c['min_r'], c['n_bad_e'], c['fly'], c['torso'], c['rigid_max']) for c in r['C']], 'sec': r['sec']}


if __name__ == '__main__':
    main()
