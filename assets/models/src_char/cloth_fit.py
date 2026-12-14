# -*- coding: utf-8 -*-
# =====================================================================================================
# cloth_fit.py — 衣服貼合身體（Blender 布料模擬）＋蒙皮權重從身體重抄＋盔甲修正 的 numpy 端（2026-12-14 建）
# =====================================================================================================
# 【目的】使用者：「盔甲修正 以及布料的部分 可以改用 blender 的布料類型 讓他更貼合身體」。
#   做法（使用者選的）：Blender Cloth 讓衣服自然垂落、貼合身體後烘成固定網格；盔甲用碰撞撐開包在外面；
#   衣服／盔甲的蒙皮權重改成從身體就近複製，修掉「衣服頂點被 Root 骨綁住、走路時衣服往後拖」。遊戲執行時不加布料物理。
#
# 【為什麼對 GLB 做、不改整條建模管線】
#   遊戲用的 GLB 在 export 之後還有很多步驟（換臉 c2fh、半臉鏡像、armor_fit、畫質分級…），重跑整條管線會把那些都洗掉。
#   所以這支工具對「任何一個 GLB」都能跑：原版 <id>.glb、手機 _m、寫實臉 _c2fh（＋_m），名字相同的衣服節點都套同一份布料結果。
#   只改既有 accessor 的內容（POSITION、JOINTS_0、WEIGHTS_0），網格結構、三角形數、骨架、動畫、材質、貼圖一律不變。
#
# 【流程】（id＝cloth_rules.json 的 chars 鍵，例 13-guard）
#   0. （DGX，一次）完整身體：blender -b work/<id>_props.blend --python chars/src/cloth_drape.py -- body <name> <id>_body.npz
#      → assets/models/chars/dgx_out/cloth/<id>_body.npz（衣服底下的皮膚在遊戲 GLB 裡被刪了，碰撞與權重都要完整身體）
#   1. prep：python cloth_fit.py prep <id>            從桌機版 <id>.glb 取每件衣服的「模擬層」→ dgx_out/cloth/jobs/<id>_job.npz
#   2. （DGX）drape：blender -b --python cloth_drape.py -- drape <id>_job.npz <id>_drape.npz   ← cloth_fit.py dgx <id> 一鍵（傳上去、跑、拉回）
#   3. apply：python cloth_fit.py apply <id> [--variants orig,m,c2fh,c2fh_m]   → chars/<id>_cloth.glb、_m_cloth、_c2fh_cloth…（不覆蓋原檔）
#        位移：目標 GLB 每個衣服頂點找桌機版模擬層最近 4 點，反距離加權內插位移（手機版減過面、c2fh 換過頭都能用）。
#        權重：衣服（不含 rigid 清單）＝完整身體上最近三角形的重心座標內插（不含 Root），原本布料骨頭鏈（cloth_*）的份量保留。
#        全部非身體網格：拿掉 Root 權重、重新正規化。之後若有盔甲 → armor_fit.fix（往外推、甲片權重有改善才換）。
#   4. audit：python cloth_fit.py audit <glb 路徑> --id <id>   數字驗收（見下）；apply 會自動跑修前修後並寫 JSON。
#   5. render：apply 會畫修前修後對照圖 chars/cloth_fit/<id>_修前修後.jpg（正面、側面、走路抽格；軟體算圖、純色材質）。
#
# 【2026-12-14 起改用本機 Blender MCP（使用者決定，不再用 DGX 的 Blender）】
#   本機 Blender：C:/Users/ethan/Blender/blender-4.3.2-windows-x64/blender.exe（4.3.2，跟 DGX 容器同版本 → 布料結果一致，DGX 做的結果可沿用）。
#   使用者開著它並連上 MCP（工具 mcp__blender__execute_blender_code）。這支程式的 dgx 子指令保留作歷史紀錄，之後不要再用。
#   本機 MCP 的做法（Blender 一次只給一個 agent 用，要先問協調者）：
#     1. python cloth_fit.py prep <id>                → dgx_out/cloth/jobs/<id>_job.npz
#     2. 在 MCP 裡執行：
#          import sys; sys.argv = ['blender', '--', 'drape', r'<專案>/assets/models/chars/dgx_out/cloth/jobs/<id>_job.npz',
#                                  r'<專案>/assets/models/chars/dgx_out/cloth/jobs/<id>_drape.npz']
#          exec(open(r'<專案>/assets/models/chars/src/cloth_drape.py', encoding='utf-8').read())
#        ★ drape 模式第一步會「刪掉場景裡所有物件」→ 一定要先在 MCP 開新的空檔（bpy.ops.wm.read_homefile(use_empty=True)），
#          不要在使用者正在編輯的檔案裡跑；完整身體 body 模式則是先 bpy.ops.wm.open_mainfile(filepath=<id>_props.blend) 再同樣 exec（argv＝body <name> <輸出>）。
#        也可以不用 MCP、直接命令列：blender.exe -b --python cloth_drape.py -- drape <job> <輸出>（同一時間只開一個 Blender）。
#     3. python cloth_fit.py apply <id>              （純 numpy，不需要 Blender）
#
# 【驗收數字】（全部用完整身體＝Root 以外照 GLB 骨架動畫蒙皮）
#   in_body：衣服頂點在身體表面內側 > 2 mm（只算離皮膚 3 cm 內的頂點）的數量。
#   float：衣服頂點到「身體＋它的內層衣服＋static 零件」的距離分布（p50／p90／p99、> 3 cm 的數量）；貼身衣服看這個。
#   under_pen：外層衣服頂點穿進內層衣服 > 2 mm 的數量。
#   anim：每段動畫抽 6 格，in_body＋under_pen 的總和，報每段最差格。
#   root_v：非身體網格裡 Root 權重 > 0 的頂點數（目標 0）。tris：三角形數（不變）。
#   盔甲：armor_fit.audit 的 deficit／pen（照 armor_rules.json）。
# =====================================================================================================
import sys, os, json, math, re, argparse, subprocess, time
import numpy as np
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
CHARS = os.path.join(ROOT, 'assets', 'models', 'chars')
WORK = os.path.join(CHARS, 'dgx_out', 'cloth')
OUTIMG = os.path.join(CHARS, 'cloth_fit')
sys.path.insert(0, HERE)
import armor_fit as AF
from armor_fit import Model, Glb, Surface, closest_on_tri, nrm

RULES = json.load(open(os.path.join(HERE, 'cloth_rules.json'), encoding='utf-8'))
PEN = 0.002          # 穿透容許
NEAR = 0.03          # 只算離表面 3 cm 內
LAYER_GAP = 0.0025   # 外層衣服離內層至少 2.5 mm（層次修正用）
LAYER_CAP = 0.012    # 層次修正每點最多推 1.2 cm


# ---------------------------------------------------------------------------------------------
# 完整身體（npz）＋蒙皮
# ---------------------------------------------------------------------------------------------
class Body:
    def __init__(self, path, m):
        d = np.load(path, allow_pickle=True)
        self.V = d['V'].astype(float); self.F = d['F'].astype(np.int64)
        self.bones = [str(b) for b in d['bones']]
        jn = {m.name[j]: k for k, j in enumerate(m.joints)}           # 骨頭名稱 → 目標 GLB 的 joint 索引
        miss = [b for b in self.bones if b not in jn]
        if miss: raise SystemExit(f'GLB 骨架沒有這些骨頭：{miss[:5]}')
        bmap = np.array([jn[b] for b in self.bones])
        self.J = bmap[d['J']]; self.W = d['W'].astype(float)
        self.root = jn.get('Root', -1)
        # 權重來源（給衣服抄）：Root 的份量拿掉後重新正規化（身體本來就沒有 Root，保險）
        W = np.where(self.J == self.root, 0.0, self.W); s = W.sum(1, keepdims=True)
        self.Wsrc = np.where(s > 0, W / np.maximum(s, 1e-9), self.W)

    def posed(self, Jm):
        M = np.einsum('vk,vkij->vij', self.W, Jm[self.J])
        return np.einsum('vij,vj->vi', M[:, :3, :3], self.V) + M[:, :3, 3]


def joint_mats(m, over=None):
    W = m.world_mats(m.local_mats(over))
    return np.stack([W[jn] @ m.ibm[k] for k, jn in enumerate(m.joints)])


def nearest_tri(S, P):
    """P 每點在 Surface S 上的最近三角形索引與重心座標（給權重內插用）。"""
    _, ii = S.tree.query(P, k=S.K); ii = ii.reshape(len(P), -1)
    best = np.full(len(P), np.inf); bt = np.zeros(len(P), int); bq = np.zeros((len(P), 3))
    for c in range(ii.shape[1]):
        t = ii[:, c]; q = closest_on_tri(P, S.A[t], S.B[t], S.C[t]); dd = np.linalg.norm(P - q, axis=1)
        m = dd < best; best[m] = dd[m]; bt[m] = t[m]; bq[m] = q[m]
    A, B, C = S.A[bt], S.B[bt], S.C[bt]
    v0 = B - A; v1 = C - A; v2 = bq - A
    d00 = (v0 * v0).sum(1); d01 = (v0 * v1).sum(1); d11 = (v1 * v1).sum(1); d20 = (v2 * v0).sum(1); d21 = (v2 * v1).sum(1)
    den = np.maximum(d00 * d11 - d01 * d01, 1e-20)
    v = (d11 * d20 - d01 * d21) / den; w = (d00 * d21 - d01 * d20) / den; u = 1 - v - w
    return S.F[bt], np.clip(np.stack([u, v, w], 1), 0, 1)


# ---------------------------------------------------------------------------------------------
# 模型＋規則
# ---------------------------------------------------------------------------------------------
class Ctx:
    def __init__(self, cid, path):
        self.cid = cid; self.cfg = RULES['chars'][cid]; self.path = path
        self.m = Model(path); m = self.m
        self.body = Body(os.path.join(WORK, self.cfg['body']), m)
        self.gar = [g['node'] for g in self.cfg['garments']]
        self.byname = {}
        for p in m.prims: self.byname.setdefault(p.node_name, []).append(p)
        self.body_node = [n for n in self.byname if n.endswith('_body')][0]
        self.Sb0 = Surface(self.body.V, self.body.F)

    def gspec(self, node):
        g = next(x for x in self.cfg['garments'] if x['node'] == node)
        d = dict(RULES['defaults'][g['kind']]); d.update(g.get('p', {})); d.update({k: v for k, v in g.items() if k != 'p'})
        return d

    def cloth_nodes(self):
        return [n for n in self.gar + list(self.cfg.get('follow', {})) + self.cfg.get('weights_only', []) if n in self.byname]


def merged(prims, P):
    V = np.vstack([P[p.id] for p in prims]); off = np.cumsum([0] + [len(p.P) for p in prims[:-1]])
    F = np.vstack([p.F + o for p, o in zip(prims, off)]); return V, F


# ---------------------------------------------------------------------------------------------
# 量測
# ---------------------------------------------------------------------------------------------
def measure(ctx, P, Vb):
    """一個姿勢：P＝{prim.id: 世界頂點}，Vb＝完整身體頂點。回傳每件衣服的數字。"""
    Sb = Surface(Vb, ctx.body.F); out = {}
    surf = {}
    for n in ctx.gar + [s for g in ctx.cfg['garments'] for s in g.get('static', [])]:
        if n in ctx.byname and n not in surf: surf[n] = Surface(*merged(ctx.byname[n], P))
    for n in ctx.cloth_nodes():
        X = np.vstack([P[p.id] for p in ctx.byname[n]])
        d, _, _ = Sb.signed(X)
        dead = np.concatenate([collapsed(p, P[p.id]) for p in ctx.byname[n]])   # 縮成一點的碎塊（看不到）不算
        d = np.where(dead, 1.0, d)
        r = {'n': len(X), 'in_body': int(((d < -PEN) & (d > -NEAR)).sum()), 'in_body_max_mm': round(float(max(0, -d[d > -NEAR].min())) * 1000, 1) if (d > -NEAR).any() else 0.0}
        if n in ctx.gar:
            sp = ctx.gspec(n); refs = [s for s in sp.get('under', []) + sp.get('static', []) if s in surf]
            near = np.abs(d); upen = 0
            for s in refs:
                ds, _, _ = surf[s].signed(X); near = np.minimum(near, np.abs(ds))
                upen += int(((ds < -PEN) & (ds > -NEAR)).sum())
            r['under_pen'] = upen
            r['float_p50_mm'] = round(float(np.percentile(near, 50)) * 1000, 1); r['float_p90_mm'] = round(float(np.percentile(near, 90)) * 1000, 1)
            r['float_p99_mm'] = round(float(np.percentile(near, 99)) * 1000, 1); r['float_gt3cm'] = int((near > 0.03).sum())
            r['hem_y'] = round(float(X[:, 1].min()), 4)
        out[n] = r
    return out


def collapsed(p, X):
    """頂點周圍所有三角形面積都 0（cloth_fit apply 把垃圾碎塊縮成一點）→ True。"""
    if len(p.F) == 0: return np.zeros(len(X), bool)
    A = np.linalg.norm(np.cross(X[p.F[:, 1]] - X[p.F[:, 0]], X[p.F[:, 2]] - X[p.F[:, 0]]), axis=1)
    alive = np.zeros(len(X), bool); alive[p.F[A > 1e-12].reshape(-1)] = True
    return ~alive & np.isin(np.arange(len(X)), p.F.reshape(-1))


def root_verts(ctx):
    r = ctx.m.joints.index(next(j for j in ctx.m.joints if ctx.m.name[j] == 'Root')) if any(ctx.m.name[j] == 'Root' for j in ctx.m.joints) else -1
    n = 0; per = {}
    for p in ctx.m.prims:
        if p.J is None or p.node_name == ctx.body_node: continue
        k = int(((p.J == r) & (p.W > 0)).any(1).sum())
        if k: per[p.node_name] = per.get(p.node_name, 0) + k
        n += k
    return n, per


def audit(ctx, n_anim=6):
    m = ctx.m
    P, _ = m.posed(); Vb = ctx.body.posed(joint_mats(m))
    rep = {'file': os.path.relpath(ctx.path, ROOT).replace('\\', '/'), 'tris': int(sum(len(p.F) for p in m.prims))}
    rep['root_v'], rep['root_per'] = root_verts(ctx)
    rep['rest'] = measure(ctx, P, Vb)
    anim = {}
    for an, (ch, dur) in m.anims.items():
        worst = None
        for k in range(n_anim):
            t = dur * (k + 0.5) / n_anim; over = m.sample(an, t)
            Pf, _ = m.posed(over); r = measure(ctx, Pf, ctx.body.posed(joint_mats(m, over)))
            s_in = sum(v['in_body'] for v in r.values()); s_up = sum(v.get('under_pen', 0) for v in r.values())
            if worst is None or s_in + s_up > worst['in_body'] + worst['under_pen']:
                worst = {'t': round(t, 2), 'in_body': s_in, 'under_pen': s_up, 'per': {k2: (v['in_body'], v.get('under_pen', 0)) for k2, v in r.items()}}
        anim[an] = worst
    rep['anim'] = anim
    rep['sum'] = {'rest_in_body': sum(v['in_body'] for v in rep['rest'].values()),
                  'rest_under_pen': sum(v.get('under_pen', 0) for v in rep['rest'].values()),
                  'anim_worst_in_body': max((a['in_body'] for a in anim.values()), default=0),
                  'anim_worst_under_pen': max((a['under_pen'] for a in anim.values()), default=0),
                  'anim_sum_in_body': sum(a['in_body'] for a in anim.values()),
                  'tight_float_gt3cm': sum(v.get('float_gt3cm', 0) for n, v in rep['rest'].items() if n in ctx.gar and ctx.gspec(n)['kind'] == 'tight'),
                  'root_v': rep['root_v'], 'tris': rep['tris']}
    return rep


def print_rep(rep, title=''):
    print(f'== {title}{rep["file"]}  三角形 {rep["tris"]}  Root 權重頂點 {rep["root_v"]} {rep["root_per"]}')
    for n, r in rep['rest'].items():
        s = f'  {n:24s} 頂點 {r["n"]:5d} 穿進身體 {r["in_body"]:4d}（最深 {r["in_body_max_mm"]} mm）'
        if 'float_p50_mm' in r: s += f' 穿進內層 {r["under_pen"]:4d} 離身 p50/p90/p99 {r["float_p50_mm"]}/{r["float_p90_mm"]}/{r["float_p99_mm"]} mm >3cm {r["float_gt3cm"]} 下緣 y={r["hem_y"]}'
        print(s)
    print('  動畫最差格：' + '，'.join(f'{a} {v["in_body"]}+{v["under_pen"]}' for a, v in rep['anim'].items()))
    print('  合計', rep['sum'])


# ---------------------------------------------------------------------------------------------
# prep：模擬層 → job npz
# ---------------------------------------------------------------------------------------------
def weld(V, F, tol=1e-5):
    key = np.round(V / tol).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    inv = inv.reshape(-1)
    F2 = inv[F]; F2 = F2[(F2[:, 0] != F2[:, 1]) & (F2[:, 1] != F2[:, 2]) & (F2[:, 0] != F2[:, 2])]
    return V[first], F2, inv


def sim_layer(ctx, node):
    """一件衣服的模擬層：有厚度的衣服只取外層。回傳 (V, F, 厚度)。
    規則：材質名稱 _in 結尾（內裡）、M_fringe（流蘇）的 primitive 不模擬；其餘的面「3 個頂點至少 2 個法線朝外（跟最近身體法線同向）」才算外層。
    （第 1 版要 3 個都朝外 → 折角處的面被剔掉，衣服被切成好幾塊，沒釘到的塊直接掉下去）"""
    prims = ctx.byname[node]
    V = np.vstack([p.P for p in prims]); N = np.vstack([p.N for p in prims])
    off = np.cumsum([0] + [len(p.P) for p in prims[:-1]])
    F = np.vstack([p.F + o for p, o in zip(prims, off)])
    pf = np.concatenate([np.full(len(p.F), not (p.mat.endswith('_in') or 'fringe' in p.mat)) for p in prims])
    _, _, nb = ctx.Sb0.signed(V)
    out = (nrm(N) * nb).sum(1) > 0
    fo = (out[F].sum(1) >= 2) & pf
    if fo.sum() < 0.3 * pf.sum(): fo = pf.copy()
    Fs = F[fo]; used = np.unique(Fs)
    rest = np.setdiff1d(np.arange(len(V)), used)
    thick = 0.0
    if len(rest):
        dd, _ = cKDTree(V[used]).query(V[rest]); thick = float(min(np.median(dd), 0.02))
    # 只留模擬層用到的頂點（沒用到的散點留在網格裡會被重力拉走，位移內插會抄到錯的值）
    remap = -np.ones(len(V), np.int64); remap[used] = np.arange(len(used))
    Vw, Fw, _ = weld(V[used], remap[Fs])
    return Vw, Fw, thick


def islands(V, F):
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    E = np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    A = coo_matrix((np.ones(len(E)), (E[:, 0], E[:, 1])), shape=(len(V), len(V)))
    return connected_components(A, directed=False)


def cmd_prep(cid):
    path = os.path.join(CHARS, cid + '.glb'); ctx = Ctx(cid, path)
    os.makedirs(os.path.join(WORK, 'jobs'), exist_ok=True)
    arr = {'body_V': ctx.body.V, 'body_F': ctx.body.F}; meta = {'garments': [], 'static': [], 'body_outer': 0.001}
    statics = {}
    for g in ctx.cfg['garments']:
        for s in g.get('static', []):
            statics[s] = max(statics.get(s, 0), g.get('as_under_outer', 0.01))
    for s, o in statics.items():
        V, F = merged(ctx.byname[s], {p.id: p.P for p in ctx.byname[s]}); arr[s + '_V'] = V; arr[s + '_F'] = F
        meta['static'].append({'key': s, 'outer': o})
    for g in ctx.cfg['garments']:
        n = g['node']; sp = ctx.gspec(n)
        V, F, th = sim_layer(ctx, n)
        dist = sp['gap'] + th
        # 釘選：每一個連通塊各自釘住最上面一圈（袖子、下襬片如果是分開的塊，沒釘會直接掉下去；第 1 次試驗的 gambeson 掉了 1.7 m）
        pin = np.zeros(len(V)); nc, lab = islands(V, F)
        for c in range(nc):
            mk = lab == c; y = V[mk, 1]; top = y.max()
            if mk.sum() < 12: pin[mk] = 1.0; continue          # 小碎塊整塊固定
            pin[mk] = np.clip((y - (top - sp['pin_band'] - sp['pin_fade'])) / max(sp['pin_fade'], 1e-6), 0, 1)
        if sp.get('pin_boundary'):                                # 貼身衣服：開口（領口、袖口、褲管、下襬）也釘住 → 縮布時長度不變、只在圍度方向收
            pin[AF.boundary_verts(F, len(V))] = np.maximum(pin[AF.boundary_verts(F, len(V))], sp['pin_boundary'])
        # 起始位置：離身體比碰撞距離還近的頂點先推到碰撞距離外（一開始就卡在碰撞區裡，Blender 會把布彈開、整件膨脹）
        d, _, nb = ctx.Sb0.signed(V)
        need = np.where(np.abs(d) < 0.06, dist + 0.001 - d, -np.inf)
        if (need > 0).any(): V = V + AF.smooth_field(V, nb, need, 0.015)
        Vr = V
        arr[n + '_V'] = V; arr[n + '_F'] = F; arr[n + '_pin'] = pin
        meta['garments'].append({'key': n, 'kind': sp['kind'], 'under': sp.get('under', []), 'static': sp.get('static', []),
                                 'gravity': sp['gravity'], 'shrink': sp['shrink'], 'dist': dist, 'frames': sp['frames'],
                                 'tension': sp['tension'], 'bend': sp['bend'], 'mass': sp['mass'], 'quality': sp['quality'],
                                 'as_under_outer': 0.002, 'thick': th, 'subdiv': sp.get('subdiv', 0), 'air': sp.get('air', 2.0)})
        print(f'  {n}: 模擬層 {len(V)} 頂點 {len(F)} 面 {nc} 塊，厚度 {th * 1000:.1f} mm，釘選 {int((pin > 0.99).sum())} 點，碰撞距離 {dist * 1000:.1f} mm，'
              f'起始推出 {int((need > 0).sum())} 點，細分 {sp.get("subdiv", 0)} 級')
    arr['meta'] = json.dumps(meta, ensure_ascii=False)
    out = os.path.join(WORK, 'jobs', cid + '_job.npz'); np.savez_compressed(out, **arr); print('JOB', out)
    return out


# ---------------------------------------------------------------------------------------------
# dgx：傳上去 → 在 DGX 容器跑 drape → 拉回（一次只開一個 Blender 容器，跑完容器就結束 --rm）
# ---------------------------------------------------------------------------------------------
DGX_WS = 'projects/sword-chars-blender/workspace/cloth'

def cmd_dgx(cids):
    """（停用：2026-12-14 起改用本機 Blender MCP，見檔頭）"""
    src = os.path.join(CHARS, 'src', 'cloth_drape.py')
    subprocess.run(['scp', '-q', src, f'dgx:{DGX_WS}/src/'], check=True)
    for cid in cids:
        subprocess.run(['scp', '-q', os.path.join(WORK, 'jobs', cid + '_job.npz'), f'dgx:{DGX_WS}/jobs/'], check=True)
    sh = ' ; '.join(f'blender -b --python src/cloth_drape.py -- drape jobs/{c}_job.npz out/{c}_drape.npz 2>&1 | grep -E "DRAPE|碰撞|Error|rror|Traceback"' for c in cids)
    cmd = f'cd ~/projects/sword-chars-blender && timeout 3000 docker compose run --rm -T blender bash -c \'cd /work/cloth && {sh}\''
    t0 = time.time(); r = subprocess.run(['ssh', 'dgx', cmd], capture_output=True, text=True, encoding='utf-8', errors='replace')
    print(r.stdout[-6000:]); print(r.stderr[-1500:] if r.returncode else '', f'DGX {time.time() - t0:.0f} 秒')
    for cid in cids:
        subprocess.run(['scp', '-q', f'dgx:{DGX_WS}/out/{cid}_drape.npz', os.path.join(WORK, 'jobs')], check=True)


# ---------------------------------------------------------------------------------------------
# apply：位移＋權重 → 新 GLB
# ---------------------------------------------------------------------------------------------
def idw(tree, D, X, k=4):
    d, i = tree.query(X, k=k); w = 1.0 / np.maximum(d, 1e-5) ** 2; w /= w.sum(1, keepdims=True)
    return (D[i] * w[..., None]).sum(1), d[:, 0]


def apply_one(cid, src, dst, log, revert=()):
    job = np.load(os.path.join(WORK, 'jobs', cid + '_job.npz'), allow_pickle=True)
    dr = np.load(os.path.join(WORK, 'jobs', cid + '_drape.npz'))
    ctx = Ctx(cid, src); m = ctx.m; g = m.g; cfg = ctx.cfg
    fields = {}
    for gg in cfg['garments']:
        n = gg['node']; S0 = dr[n + '_V0'] if n + '_V0' in dr.files else job[n + '_V']; S1 = dr[n + '_P']
        bad = ~np.isfinite(S1).all(1); S1 = np.where(bad[:, None], S0, S1)
        # 安全上限：模擬位移超過上限（沒釘好的碎塊掉下去、被彈飛）→ 縮回上限並記錄
        D = S1 - S0; L = np.linalg.norm(D, axis=1); cap = ctx.gspec(n).get('cap', 0.04 if ctx.gspec(n)['kind'] == 'tight' else 0.10)
        if (L > cap).any():
            log.append(f'  ！{n}：{int((L > cap).sum())} 個模擬點位移超過 {cap * 100:.0f} cm（最大 {L.max() * 100:.1f} cm）→ 截到上限')
            D = D * np.minimum(1, cap / np.maximum(L, 1e-9))[:, None]
        if n in revert:
            D = D * 0; log.append(f'  {n}：模擬後穿模變多 → 形狀退回原本（權重照樣從身體重抄、Root 照樣拿掉）')
        fields[n] = (cKDTree(S0), D)
    newP = {}
    for n in ctx.gar:
        if n not in ctx.byname: continue
        tree, D = fields[n]
        for p in ctx.byname[n]:
            dP, dist = idw(tree, D, p.P); newP[p.id] = p.P + dP
            if dist.max() > 0.03: log.append(f'  ！{p.id} 有頂點離模擬層 {dist.max() * 100:.1f} cm（手機版減面的邊緣？）')
    # 層次修正（2026-12-14，主角新臉發現）：外袍、披風被自動退回原形狀，但裡面的襯衫、褲子模擬後往外推了 → 舊形狀的外層蓋不住內層
    #   （主角靜止「外層穿內層」14→152）。使用者規定寬鬆外層保持原本輪廓 → 只在被內層頂到的地方局部往外推，留 LAYER_GAP 間隙。
    #   做法同 armor_fit：必要位移（沿內層表面法線）＋空間高斯平滑（半徑 1.5 cm），內→外依序做、每件做 2 輪；內層（已貼合）不動。
    #   試過的另一個做法（內層往內收）見 CLOTH_FIT.md。cloth_rules.json 的 layer_fix＝false 可以關掉。
    if cfg.get('layer_fix', True):
        for gg in cfg['garments']:
            n = gg['node']; unders = [u for u in ctx.gspec(n).get('under', []) if u in ctx.byname]
            if n not in ctx.byname or not unders: continue
            for rnd in range(2):
                uprims = [q for u in unders for q in ctx.byname[u]]
                Su = Surface(*merged(uprims, {q.id: newP.get(q.id, q.P) for q in uprims}))
                X = np.vstack([newP.get(p.id, p.P) for p in ctx.byname[n]])
                d, _, nn = Su.signed(X)
                need = np.where((d < LAYER_GAP) & (d > -NEAR), LAYER_GAP - d, -np.inf)
                # 上限 1.2 cm：更深的多半是內層開口邊緣（袖口、領口）附近正負號不準，推了會把外層輪廓推歪
                need = np.minimum(need, LAYER_CAP)
                if not (need > 0).any(): break
                D2 = AF.smooth_field(X, nn, need, 0.015); o = 0
                for p in ctx.byname[n]:
                    newP[p.id] = newP.get(p.id, p.P) + D2[o:o + len(p.P)]; o += len(p.P)
                log.append(f'  層次修正 {n} 第 {rnd + 1} 輪：{int((need > 0).sum())} 個頂點離內層不到 {LAYER_GAP * 1000:.1f} mm（最深穿進 {max(0.0, float(-d[d > -NEAR].min())) * 1000:.1f} mm）→ 局部推出，最大位移 {np.linalg.norm(D2, axis=1).max() * 1000:.1f} mm')
    for n, par in cfg.get('follow', {}).items():
        if n not in ctx.byname or par not in fields: continue
        tree, D = fields[par]
        for p in ctx.byname[n]:
            dP, _ = idw(tree, D, p.P, k=8); newP[p.id] = p.P + dP
        # 跟著搬完之後，皮帶／扣環常常本來就陷進衣服或身體（例：16、13 的皮帶正面陷進肚子 3 cm）→ 推到外面 2 mm
        #   做法同 armor_fit：必要位移＋空間高斯平滑（零件形狀不變形），參考面＝完整身體＋所跟的那件衣服（新位置）
        if par in ctx.byname:
            Sp = Surface(*merged(ctx.byname[par], {q.id: newP.get(q.id, q.P) for q in ctx.byname[par]}))
            X = np.vstack([newP[p.id] for p in ctx.byname[n]])
            need = np.full(len(X), -np.inf); dirn = np.zeros_like(X)
            for S_ in (ctx.Sb0, Sp):
                d, _, nn = S_.signed(X); df = np.where(np.abs(d) < NEAR, 0.002 - d, -np.inf)
                mm = df > need; need[mm] = df[mm]; dirn[mm] = nn[mm]
            if (need > 0).any():
                D2 = AF.smooth_field(X, dirn, need, 0.02); o = 0
                for p in ctx.byname[n]:
                    newP[p.id] = newP[p.id] + D2[o:o + len(p.P)]; o += len(p.P)
                log.append(f'  {n}：{int((need > 0).sum())} 個頂點陷進去（最深 {need.max() * 1000:.1f} mm）→ 推出')
    # 權重
    root = next((k for k, j in enumerate(m.joints) if m.name[j] == 'Root'), -1)
    # 垃圾碎塊：非身體網格裡「整塊一半以上權重掛在 Root、而且小於 15 cm」的連通塊＝建模時混進來的身體輔助網格
    #   （13 守衛手套裡兩塊 51 頂點、10 cm 的方塊，Root 權重 0.5 → 手一動就留在原地，看起來是手臂外側一塊棕色方塊）。
    #   不能刪頂點（accessor 大小要不變）→ 整塊縮成一點（三角形面積 0、看不到），三角形數不變。
    for p in m.prims:
        if p.J is None or p.node_name == ctx.body_node: continue
        rw = (p.W * (p.J == root)).sum(1)
        if rw.max() < 0.3: continue
        _, _, inv = weld(p.P, p.F); nc, lab = islands(*weld(p.P, p.F)[:2]); lv = lab[inv]
        for c in range(nc):
            mk = lv == c; X = newP.get(p.id, p.P)[mk]
            if (rw[mk] >= 0.3).mean() > 0.5 and (X.max(0) - X.min(0)).max() < 0.15:
                Y = newP.get(p.id, p.P.copy()).copy(); Y[mk] = X.mean(0); newP[p.id] = Y
                log.append(f'  {p.id}：Root 碎塊 {int(mk.sum())} 頂點（{(X.max(0) - X.min(0)).max() * 100:.0f} cm）縮成一點（看不到）')
    rigid = set(cfg.get('rigid', []))
    Sb = ctx.Sb0; nchg = 0
    for p in m.prims:
        if p.J is None or p.node_name == ctx.body_node: continue
        J = p.J.copy(); W = p.W.copy()
        isroot = (J == root) & (W > 0)
        redo = p.node_name in ctx.gar or p.node_name in cfg.get('weights_only', []) or (p.node_name in cfg.get('follow', {}) and p.node_name not in rigid)
        if not redo and not isroot.any(): continue
        if redo:
            X = newP.get(p.id, p.P)
            tri, bc = nearest_tri(Sb, X)
            # 身體權重（每點 3 個頂點 × 8 骨頭）→ 稠密累加
            nj = len(m.joints); acc = np.zeros((len(X), nj))
            for c in range(3):
                vi = tri[:, c]
                for k in range(ctx.body.J.shape[1]):
                    np.add.at(acc, (np.arange(len(X)), ctx.body.J[vi, k]), bc[:, c] * ctx.body.Wsrc[vi, k])
            # 原本布料骨頭鏈（cloth_*）的份量保留
            chain = np.zeros((len(X), nj)); isch = np.array([m.name[j].startswith('cloth_') for j in m.joints])
            for k in range(J.shape[1]):
                msk = isch[J[:, k]] & (W[:, k] > 0)
                chain[np.arange(len(X))[msk], J[msk, k]] += W[msk, k]
            cs = chain.sum(1, keepdims=True)
            acc = acc / np.maximum(acc.sum(1, keepdims=True), 1e-9) * (1 - np.minimum(cs, 1)) + chain
        else:
            acc = np.zeros((len(J), len(m.joints)))
            for k in range(J.shape[1]): np.add.at(acc, (np.arange(len(J)), J[:, k]), W[:, k])
            acc[:, root] = 0
            dead = acc.sum(1) < 1e-6
            if dead.any():   # 全部都在 Root 上 → 抄同網格最近的乾淨頂點
                t = cKDTree(p.P[~dead]); _, ii = t.query(p.P[dead]); acc[dead] = acc[~dead][ii]
        acc[:, root] = 0
        top = np.argsort(-acc, 1)[:, :4]; tw = np.take_along_axis(acc, top, 1)
        tw = tw / np.maximum(tw.sum(1, keepdims=True), 1e-9)
        nc = J.shape[1]; J2 = np.zeros_like(J); W2 = np.zeros_like(W)
        J2[:, :min(4, nc)] = top[:, :nc]; W2[:, :min(4, nc)] = tw[:, :nc]
        g.set_acc(p.j_acc, J2); g.set_acc(p.w_acc, W2); nchg += 1
    for p in m.prims:
        if p.id in newP: g.set_acc(p.pos_acc, newP[p.id])
    g.save(dst); log.append(f'  寫出 {os.path.relpath(dst, ROOT)}（改位置 {len(newP)} 塊、改權重 {nchg} 塊）')
    if cfg.get('armor'):
        R = AF.load_rules(); actx = AF.Ctx(cfg['armor'], R, dst)
        outs, alog = AF.fix(actx, dst, 6); log += ['  盔甲：' + x.strip() for x in alog]
    return dst


VARIANTS = {'orig': '', 'm': '_m', 'c2fh': '_c2fh', 'c2fh_m': '_c2fh_m'}

def cmd_apply(cid, variants, n_anim, render=True):
    res = {}; log = []; rev = {}
    for v in variants:
        suf = VARIANTS[v]; src = os.path.join(CHARS, cid + suf + '.glb')
        if not os.path.exists(src): log.append(f'  沒有 {src}'); continue
        dst = os.path.join(CHARS, cid + suf + '_cloth.glb')
        before = audit(Ctx(cid, src), n_anim); print_rep(before, '修前 ')
        apply_one(cid, src, dst, log, rev.get(cid, ())); print('\n'.join(log)); log.clear()
        after = audit(Ctx(cid, dst), n_anim)
        # 自動退回：某件衣服模擬後「靜止＋各動畫最差格」的穿模分數比原本多 10%＋5 以上 → 那件形狀退回原本、重做一次
        #   （只用第一個版本＝桌機版決定，其他版本照同一份清單）
        if v == variants[0] and cid not in rev:
            def score(r, n): return r['rest'].get(n, {}).get('in_body', 0) + r['rest'].get(n, {}).get('under_pen', 0) + sum(sum(a['per'].get(n, (0, 0))) for a in r['anim'].values())
            bad = [n for n in Ctx(cid, src).gar if score(after, n) > score(before, n) * 1.1 + 5]
            rev[cid] = tuple(bad)
            if bad:
                print('  自動退回形狀：', bad, [(score(before, n), score(after, n)) for n in bad])
                after0 = after
                apply_one(cid, src, dst, log, rev[cid]); print('\n'.join(log)); log.clear()
                after = audit(Ctx(cid, dst), n_anim)
                # 退回外層後，內層（已經貼合、往外推過的）可能反而穿出外層 → 比整體總分（靜止穿進身體＋穿進內層＋動畫最差兩項），退回比較差就不退
                tot = lambda r: r['sum']['rest_in_body'] + r['sum']['rest_under_pen'] + r['sum']['anim_worst_in_body'] + r['sum']['anim_worst_under_pen']
                if tot(after) > tot(after0):
                    print('  退回後整體更差（%d > %d）→ 不退回' % (tot(after), tot(after0))); rev[cid] = ()
                    apply_one(cid, src, dst, log, ()); log.clear(); after = audit(Ctx(cid, dst), n_anim)
        print_rep(after, '修後 ')
        res[v] = {'before': before, 'after': after, 'reverted': list(rev.get(cid, ()))}
        if cfg_armor(cid):
            R = AF.load_rules()
            res[v]['armor_before'] = AF.summarize(AF.audit(AF.Ctx(cfg_armor(cid), R, src), n_anim=n_anim))
            res[v]['armor_after'] = AF.summarize(AF.audit(AF.Ctx(cfg_armor(cid), R, dst), n_anim=n_anim))
            print('  盔甲 修前', res[v]['armor_before']); print('  盔甲 修後', res[v]['armor_after'])
        if render and v == 'orig':
            import cloth_render
            cloth_render.compare(src, dst, os.path.join(OUTIMG, cid + '_修前修後.jpg'), cid)
    os.makedirs(OUTIMG, exist_ok=True)
    json.dump(res, open(os.path.join(OUTIMG, cid + '_數字.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=lambda o: o.tolist() if hasattr(o, 'tolist') else str(o))
    return res


def cfg_armor(cid): return RULES['chars'][cid].get('armor')


def main():
    try: sys.stdout.reconfigure(encoding='utf-8')
    except Exception: pass
    ap = argparse.ArgumentParser(description='衣服布料貼合＋權重＋盔甲')
    ap.add_argument('cmd', choices=['audit', 'prep', 'dgx', 'apply', 'all'])
    ap.add_argument('ids', nargs='+'); ap.add_argument('--id'); ap.add_argument('--anim', type=int, default=6)
    ap.add_argument('--variants', default='orig,m,c2fh,c2fh_m'); ap.add_argument('--norender', action='store_true')
    a = ap.parse_args()
    if a.cmd == 'audit':
        for x in a.ids:
            cid = a.id or next(k for k in RULES['chars'] if os.path.basename(x).startswith(k))
            print_rep(audit(Ctx(cid, os.path.abspath(x)), a.anim))
    elif a.cmd == 'prep':
        for c in a.ids: cmd_prep(c)
    elif a.cmd == 'dgx': cmd_dgx(a.ids)
    elif a.cmd == 'apply':
        for c in a.ids: cmd_apply(c, a.variants.split(','), a.anim, not a.norender)
    elif a.cmd == 'all':
        for c in a.ids: cmd_prep(c)
        cmd_dgx(a.ids)
        for c in a.ids: cmd_apply(c, a.variants.split(','), a.anim, not a.norender)

if __name__ == '__main__':
    main()
