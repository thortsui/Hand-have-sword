# 手指伸直／彎曲判斷「第二批新方法」（V0.3.14 研究，紀錄在 docs/experiments/FINGER_METHODS2_V0314.md）
# 跟 tests/finger-methods-report.py 用同一份資料（datasets/hand/finger_state2_v0314/ 的 A-full.jsonl.gz、B-half.jsonl.gz gunzip 後的 A-*.jsonl、B-*.jsonl）
# 用法：python tests/finger-methods2.py 資料夾 [--out 報表.md] [--json 摘要.json] [--export 模型.json]
# 新方法：手掌座標系（3D）／仿射正規化（2D）、彎曲平面角度、距離比＋相鄰手指、時間（f5s 4 張多數決）、
#         決策樹／隨機森林／梯度提升／小 MLP、拇指專門、依角度切換、組合解碼（只在真人可做的 24 種裡挑）。
# 驗證：(1) 左右手分半（跟舊報表一樣）、(2) 留一個手形、(3) 留一個角度（最嚴格：沒看過的角度）。半彎 B 一律用 A 另一隻手訓練。
import json, sys, os, glob, math, time, warnings
import numpy as np
from collections import Counter
warnings.filterwarnings('ignore')
sys.stdout.reconfigure(encoding='utf-8')
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline

args = sys.argv[1:]
def opt(k):
    if k in args:
        i = args.index(k); v = args[i + 1]; del args[i:i + 2]; return v
OUT, JS, EXPORT = opt('--out'), opt('--json'), opt('--export')
FAST = '--fast' in args
ONLY = opt('--only')   # 只跑名字開頭是這些的方法（逗號分隔），例如 --only 5l,5m
TREES = opt('--export-trees')   # 匯出 5l 小梯度提升（全部）的樹給網頁／node 測速度
args = [a for a in args if a != '--fast']
files = []
for a in args: files += sorted(glob.glob(os.path.join(a, '*.jsonl'))) if os.path.isdir(a) else [a]
R = [json.loads(l) for f in files for l in open(f, encoding='utf8') if l.strip()]
FN = ['拇', '食', '中', '無名', '小']
CH = [[0, 1, 2, 3, 4], [0, 5, 6, 7, 8], [0, 9, 10, 11, 12], [0, 13, 14, 15, 16], [0, 17, 18, 19, 20]]

def nz(v): n = np.linalg.norm(v); return v / n if n > 1e-9 else v * 0
def ang(a, b):
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na < 1e-9 or nb < 1e-9: return 0.0
    return math.degrees(math.acos(max(-1, min(1, float(np.dot(a, b) / na / nb)))))

# ---------- 正規化 ----------
def palm3(W, left):
    """3D 手掌座標系：手腕原點、y＝手腕→中指根、x＝食指根→小指根（扣掉 y 分量）、z＝法向（左手翻號，讓「掌心那面」一致）；長度 ÷ 手掌長"""
    y = W[9] - W[0]; L = np.linalg.norm(y) or 1e-6; y = y / L
    x = W[17] - W[5]; x = nz(x - y * np.dot(x, y)); z = np.cross(x, y)
    if left: z = -z
    return (W - W[0]) @ np.stack([x, y, z], 1) / L, z
def aff2(p):
    """2D 仿射正規化：u＝食指根→小指根、v＝手腕→中指根 當新的 x、y 軸（消掉轉動、縮放、剪切；手背、左右手自動一致）"""
    M = np.stack([p[17] - p[5], p[9] - p[0]], 1)
    if abs(np.linalg.det(M)) < 1e-6: M = M + np.eye(2) * 1e-3
    return np.clip(np.linalg.solve(M, (p - p[0]).T).T, -6, 6)
def sim2(p):
    """2D 相似正規化：只轉正＋縮放（v＝手腕→中指根 朝上），食指在左（鏡像統一）"""
    v = p[9] - p[0]; L = np.linalg.norm(v) or 1e-6; v = v / L; u = np.array([v[1], -v[0]])
    q = (p - p[0]) @ np.stack([u, v], 1) / L
    if q[17, 0] < q[5, 0]: q[:, 0] *= -1
    return q

def fingerfeats(Q, d3):
    """Q：正規化後的 21 點。每指回傳一串特徵（越大不一定越伸直，讓模型自己學）"""
    F = []
    ty = [Q[c[4]][1] for c in CH]
    for j, c in enumerate(CH):
        w, M, P, D, T = (Q[i] for i in c)
        seg = np.linalg.norm(P - M) + np.linalg.norm(D - P) + np.linalg.norm(T - D) or 1e-6
        f = dict(ty=T[1], py=P[1], dy=D[1], tyM=T[1] - M[1],
                 tM=np.linalg.norm(T - M), tW=np.linalg.norm(T), pW=np.linalg.norm(P) or 1e-6, reach=np.linalg.norm(T - M) / seg)
        f['tW_pW'] = f['tW'] / f['pW']; f['tW_mW'] = f['tW'] / (np.linalg.norm(M) or 1e-6); f['tM_seg'] = f['tM'] / seg
        nb = [ty[k] for k in (j - 1, j + 1) if 1 <= k <= 4 and j >= 1]
        f['nbr'] = T[1] - (max(nb) if nb else 0); f['vsMax'] = T[1] - max(ty[1:])
        if d3:
            # 彎曲平面：手指根方向（手腕→MCP，扣掉法向分量）和手掌法向 z 張成的平面，側擺（x 方向）不算
            b = M.copy(); b[2] = 0; e1 = nz(b); e2 = np.array([0, 0, 1.0])
            th = [math.degrees(math.atan2(np.dot(s, e2), np.dot(s, e1))) for s in (P - M, D - P, T - D)]
            f.update(fl1=th[0], fl2=th[1] - th[0], fl3=th[2] - th[1], flT=th[2], tz=T[2], pz=P[2])
        if j == 0:   # 拇指專門
            f.update(t_i=np.linalg.norm(T - Q[5]), t_m=np.linalg.norm(T - Q[9]), t_p=np.linalg.norm(T - Q[17]), t_ip=np.linalg.norm(T - Q[6]),
                     tx=T[0], dx=D[0], ip=ang(D - P, T - D), mcp=ang(P - M, D - P), cmc=ang(M - w, P - M), spread=ang(T - M, Q[5] - Q[0]))
        F.append(f)
    return F

def rowfeats(r):
    lm = np.array(r['raw']['lm'], float); p2 = np.stack([lm[:, 0] * 640, lm[:, 1] * 480], 1); W = np.array(r['raw']['wl'], float)
    left = (r['raw'].get('hd') or ('Left' if r['hand'] == 'L' else 'Right')) == 'Left'
    Q3, n = palm3(W, left); Qa, Qs = aff2(p2), sim2(p2)
    # 手掌法向（MediaPipe 世界座標是跟鏡頭對齊的）：nzc＞0 朝鏡頭、|nxc| 大＝側面
    r['Q3'], r['Qa'], r['Qs'], r['nrm'] = Q3, Qa, Qs, n
    r['f3'], r['fa'], r['fs'] = fingerfeats(Q3, True), fingerfeats(Qa, False), fingerfeats(Qs, False)
    L = r['last']; r['game'] = [L['f5'][j] for j in range(5)] + list(L['trO']) + list(L['tipR']) + list(L['reach']) + list(L['pips']) + list(L['sums']) + [L['latT'], L.get('thumbX') or 0, L.get('dors') or 0]
    r['dorsal'] = (L.get('dors') or 0) > 0.5

for r in R:
    r['ok'] = bool(r.get('last') and r['last'].get('f5') and r.get('raw') and r['raw'].get('lm') and r['raw'].get('wl'))
    if r['ok']: rowfeats(r)
A = [r for r in R if r['ok'] and not r.get('cal') and not r['imp']]
B = [r for r in R if r['ok'] and not r.get('cal') and r['imp']]
cal = {(r['shape'], r['hand'], r['cal']): r for r in R if r.get('cal') and r['ok'] and r['ang'] == '正面' and r['dist'] == '中'}
Y = lambda rows: np.array([r['bits'] for r in rows], int)
KF = lambda key, fs: [k for k in fs[0]]

# ---------- 特徵矩陣（每指一個） ----------
def vec(r, j, kind):
    if kind == 'f3': return list(r['f3'][j].values())
    if kind == 'fa': return list(r['fa'][j].values())
    if kind == 'feat':   # 手工特徵全部：3D 手掌＋2D 仿射＋2D 相似＋這根手指的遊戲量＋手的朝向
        return list(r['f3'][j].values()) + list(r['fa'][j].values()) + list(r['fs'][j].values()) + list(r['nrm']) + [r['last'].get('dors') or 0]
    if kind == 'pts':    # 正規化後 21 點（3D 63＋2D 仿射 42）
        return list(r['Q3'][1:].ravel()) + list(r['Qa'][1:].ravel())
    if kind == 'all':    # 全部：手工特徵（每指都放五指的）＋ 21 點 ＋ 遊戲量
        return sum((vec(r, k, 'feat') for k in range(5)), []) + vec(r, j, 'pts') + r['game']
def mat(rows, j, kind): return np.nan_to_num(np.array([vec(r, j, kind) for r in rows], float))

# ---------- 方法 ----------
def thr_fit(x, y):
    xs = np.unique(np.quantile(x, np.linspace(0.01, 0.99, 197))); best, bt, sg = -1, 0, 1
    for t in xs:
        for s in (1, -1):
            a = np.sum(((s * x) >= s * t) == (y == 1))
            if a > best: best, bt, sg = a, t, s
    return bt, sg
def single(kind, key):
    """單一特徵＋門檻（手心／手背各自找門檻，跟舊報表一樣）；拇指沿用現在做法 F5（指尖 y 對拇指沒意義）"""
    def fit(tr, j):
        if j == 0: return lambda te: (np.array([r['last']['f5'][0] for r in te]) >= 0.5).astype(int)
        g = lambda rows: np.array([r[kind][j][key] for r in rows], float)
        th = {}
        for d in (False, True):
            t = [r for r in tr if r['dorsal'] == d] or tr; th[d] = thr_fit(g(t), Y(t)[:, j])
        def pr(te):
            x = g(te); out = np.zeros(len(te), int)
            for d, (t, s) in th.items():
                m = np.array([r['dorsal'] == d for r in te]); out[m] = (s * x[m]) >= s * t
            return out
        return pr
    return fit
def calnorm(kind):
    """開局校正（正面、中距離的張開／握拳）＋正規化後指尖 y：(y − 握拳) ÷ (張開 − 握拳) ≥ 0.5；拇指沿用 F5"""
    def fit(tr, j):
        if j == 0: return lambda te: (np.array([r['last']['f5'][0] for r in te]) >= 0.5).astype(int)
        def pr(te):
            out = np.zeros(len(te), int)
            for i, r in enumerate(te):
                o, c = cal.get((r['shape'], r['hand'], 'open')), cal.get((r['shape'], r['hand'], 'fist'))
                if not o or not c: continue
                a, b = c[kind][j]['ty'], o[kind][j]['ty']; out[i] = (r[kind][j]['ty'] - a) / ((b - a) if abs(b - a) > 1e-3 else 1e-3) >= 0.5
            return out
        return pr
    return fit
def sk(make, kind):
    def fit(tr, j):
        X, y = mat(tr, j, kind), Y(tr)[:, j]
        if len(set(y)) < 2: return lambda te: np.full(len(te), y[0])
        m = make().fit(X, y); fit.last = m
        return lambda te: m.predict_proba(mat(te, j, kind))[:, 1]
    return fit
def byview(make, kind):
    """依角度切換：用手掌法向（3D）分成 手心朝鏡頭／側面／手背朝鏡頭 三種，各自一個模型"""
    def view(r):
        n = r['nrm']
        return 1 if abs(n[2]) < 0.55 else (0 if not r['dorsal'] else 2)
    def fit(tr, j):
        ms = {}
        for v in (0, 1, 2):
            t = [r for r in tr if view(r) == v]
            if len(t) > 50 and len(set(Y(t)[:, j])) == 2: ms[v] = make().fit(mat(t, j, kind), Y(t)[:, j])
        glob_m = make().fit(mat(tr, j, kind), Y(tr)[:, j])
        def pr(te):
            out = np.zeros(len(te))
            for v in (0, 1, 2):
                idx = [i for i, r in enumerate(te) if view(r) == v]
                if idx: out[idx] = (ms.get(v) or glob_m).predict_proba(mat([te[i] for i in idx], j, kind))[:, 1]
            return out
        return pr
    return fit

LR = lambda C=1.0: (lambda: make_pipeline(StandardScaler(), LogisticRegression(C=C, max_iter=2000)))
DT = lambda: DecisionTreeClassifier(max_depth=6, min_samples_leaf=10, random_state=0)
RF = lambda: RandomForestClassifier(n_estimators=40, max_depth=9, min_samples_leaf=3, n_jobs=4, random_state=0)
GB = lambda: HistGradientBoostingClassifier(max_iter=120, max_depth=4, learning_rate=0.08, l2_regularization=1.0, random_state=0)
GBs = lambda: HistGradientBoostingClassifier(max_iter=40, max_depth=3, learning_rate=0.15, l2_regularization=1.0, random_state=0)
MLP = lambda: make_pipeline(StandardScaler(), MLPClassifier((32,), alpha=1e-2, max_iter=600, early_stopping=True, random_state=0))

METHODS = {
    '1a 手掌座標 3D：指尖 y': single('f3', 'ty'),
    '1b 仿射正規化 2D：指尖 y': single('fa', 'ty'),
    '1c 相似正規化 2D：指尖 y': single('fs', 'ty'),
    '1d 仿射 2D＋開局校正（固定 0.5）': calnorm('fa'),
    '2a 彎曲平面 3D：三節彎曲總和': single('f3', 'flT'),
    '2b 彎曲平面 3D：第一節（MCP）': single('f3', 'fl1'),
    '3a 仿射 2D：指尖→手腕 ÷ 第二節→手腕': single('fa', 'tW_pW'),
    '3b 仿射 2D：指尖 y − 相鄰手指': single('fa', 'nbr'),
    '3c 比值組合（邏輯迴歸，3D 手掌）': sk(LR(), 'f3'),
    '3d 比值組合（邏輯迴歸，2D 仿射）': sk(LR(), 'fa'),
    '3e 手工特徵全部（邏輯迴歸）': sk(LR(), 'feat'),
    '5a 決策樹（深 6，手工特徵）': sk(DT, 'feat'),
    '5b 隨機森林（40 棵，手工特徵）': sk(RF, 'feat'),
    '5c 梯度提升（手工特徵）': sk(GB, 'feat'),
    '5d 小 MLP 32（手工特徵）': sk(MLP, 'feat'),
    '5e 梯度提升（正規化 21 點）': sk(GB, 'pts'),
    '5f 小 MLP 32（正規化 21 點）': sk(MLP, 'pts'),
    '5i 小梯度提升 40 輪深 3（手工特徵）': sk(GBs, 'feat'),
    '5j 小梯度提升 40 輪深 3（只用 2D 仿射特徵）': sk(GBs, 'fa'),
    '5k 隨機森林（只用 2D 仿射特徵）': sk(RF, 'fa'),
    '5l 小梯度提升 40 輪深 3（全部）': sk(GBs, 'all'),
    '5m 小梯度提升 40 輪深 3（正規化 21 點）': sk(GBs, 'pts'),
    '5g 梯度提升（全部：五指特徵＋21 點＋遊戲量）': sk(GB, 'all'),
    '5h 邏輯迴歸（全部）': sk(LR(0.3), 'all'),
    '8a 依角度切換（邏輯迴歸，手工特徵）': byview(LR(), 'feat'),
    '8b 依角度切換（梯度提升，手工特徵）': byview(GB, 'feat'),
}
if ONLY: METHODS = {k: v for k, v in METHODS.items() if any(k.startswith(o) for o in ONLY.split(','))}
if FAST: METHODS = {k: v for k, v in METHODS.items() if k[0] in '13' or k[:2] in ('5c', '5i', '5j')}

def cv(rows, key, fit, test=None):
    """依 key 分組：用其他組訓練、在這組算。test（B）有給：A 另一隻手訓練、B 這隻手算。回傳 n×5 機率（或 0/1）"""
    tgt = test if test is not None else rows
    P = np.zeros((len(tgt), 5))
    for g in sorted(set(r[key] for r in rows)):
        te = [i for i, r in enumerate(tgt) if r[key] == g]
        tr = [r for r in rows if r[key] != g]
        if not te: continue
        for j in range(5): P[te, j] = fit(tr, j)([tgt[i] for i in te])
    return P

FEAS = [b for b in (tuple((n >> (4 - k)) & 1 for k in range(5)) for n in range(32)) if not (b[3] != b[2] and b[3] != b[4])]
feas = lambda b: not (b[3] != b[2] and b[3] != b[4])
def decode(P):
    """組合解碼：五指機率 → 在真人可做的 24 種裡挑機率乘積最大的"""
    Pc = np.clip(P, 1e-4, 1 - 1e-4); F = np.array(FEAS)
    ll = np.log(Pc) @ F.T + np.log(1 - Pc) @ (1 - F).T
    return F[ll.argmax(1)]
def score(rows, pr):
    Yt = Y(rows); ok = pr == Yt; allok = ok.all(1); fm = np.array([feas(b) for b in Yt])
    return dict(fin=ok.mean(0), all=allok.mean(), feas=allok[fm].mean(), n=len(rows))
pct = lambda v: '—' if v is None or (isinstance(v, float) and np.isnan(v)) else f'{100 * v:.1f}'

# ---------- 跑 ----------
t0 = time.time()
RES = {}
# 0. 基準＋時間
f5 = np.array([r['last']['f5'] for r in A]) >= 0.5
def f5maj(rows, k=4):
    out = []
    for r in rows:
        fs = [f for f in r['f5s'] if f][-k:] or [r['last']['f5']]
        out.append((np.array(fs, float) >= 0.5).mean(0) >= 0.5)   # 多數決；平手算伸直
    return np.array(out, int)
def f5hyst(rows):
    """遲滯：從第 1 張開始，某指要連續 2 張都跟目前狀態不同才換"""
    out = []
    for r in rows:
        fs = [np.array(f, float) >= 0.5 for f in r['f5s'] if f] or [np.array(r['last']['f5']) >= 0.5]
        cur = fs[0].copy(); cnt = np.zeros(5)
        for f in fs[1:]:
            cnt = np.where(f != cur, cnt + 1, 0); sw = cnt >= 2; cur[sw] = f[sw]; cnt[sw] = 0
        out.append(cur)
    return np.array(out, int)
RES['F5 遊戲（現在做法）'] = dict(hand=f5.astype(int), shape=f5.astype(int), ang=f5.astype(int), B=(np.array([r['last']['f5'] for r in B]) >= 0.5).astype(int))
RES['4a F5＋4 張多數決'] = {k: f5maj(A) for k in ('hand', 'shape', 'ang')} | dict(B=f5maj(B))
RES['4b F5＋遲滯（連 2 張才換）'] = {k: f5hyst(A) for k in ('hand', 'shape', 'ang')} | dict(B=f5hyst(B))
PROB = {}
for name, fit in METHODS.items():
    t1 = time.time(); d = {}
    for key in ('hand', 'shape', 'ang'): d[key] = cv(A, key, fit)
    d['B'] = cv(A, 'hand', fit, B)
    PROB[name] = d
    RES[name] = {k: (v >= 0.5).astype(int) for k, v in d.items()}
    print(f'  {name}：{time.time() - t1:.0f} 秒；左右手分半五指全對 {pct(score(A, RES[name]["hand"])["all"])}', file=sys.stderr)
# 7. 組合解碼（用有機率的學習式方法）
for name in [k for k in METHODS if k[:2] in ('3c', '3d', '3e') or k[0] in '58']:
    RES['＋24 種解碼：' + name] = {k: decode(v) for k, v in PROB[name].items()}
# 6. 拇指專門：拇指用梯度提升（拇指專門特徵在 feat 裡），其他四指沿用現在做法
if '5c 梯度提升（手工特徵）' in RES:
    d = {}
    for k in ('hand', 'shape', 'ang', 'B'):
        base = RES['F5 遊戲（現在做法）'][k].copy(); base[:, 0] = RES['5c 梯度提升（手工特徵）'][k][:, 0]; d[k] = base
    RES['6a 現在做法＋拇指換梯度提升'] = d

# 9. 混合：拇指用梯度提升（手工特徵），食～小用 2D 仿射（換角度最穩）
for a, b in (('5c 梯度提升（手工特徵）', '3d 比值組合（邏輯迴歸，2D 仿射）'), ('5i 小梯度提升 40 輪深 3（手工特徵）', '3d 比值組合（邏輯迴歸，2D 仿射）'),
             ('5i 小梯度提升 40 輪深 3（手工特徵）', '5j 小梯度提升 40 輪深 3（只用 2D 仿射特徵）')):
    if a in RES and b in RES:
        d = {}
        for k in ('hand', 'shape', 'ang', 'B'):
            x = RES[b][k].copy(); x[:, 0] = RES[a][k][:, 0]; d[k] = x
        RES[f'9 混合：拇指 {a[:2]}＋四指 {b[:2]}'] = d
S = {m: dict(hand=score(A, v['hand']), shape=score(A, v['shape']), ang=score(A, v['ang']), B=v['B']) for m, v in RES.items()}
base = S['F5 遊戲（現在做法）']['hand']['all']
md = [f'資料：{len(files)} 個檔；A {len(A)} 題、B {len(B)} 題（偵測到手的）。耗時 {time.time() - t0:.0f} 秒。', '',
      '### 每個方法 × 每根手指（A；左右手分半）＋三種驗證的五指全對', '',
      '| 方法 | 拇 | 食 | 中 | 無名 | 小 | 五指全對（左右手分半） | 比現在 | 真人可做 24 種 | 留一手形 | 留一角度 |', '|---|---|---|---|---|---|---|---|---|---|---|']
for m in RES:
    s = S[m]; h = s['hand']
    md.append(f'| {m} | ' + ' | '.join(pct(v) for v in h['fin']) + f' | **{pct(h["all"])}** | {100 * (h["all"] - base):+.1f} | {pct(h["feas"])} | {pct(s["shape"]["all"])} | {pct(s["ang"]["all"])} |')
rank = sorted(RES, key=lambda m: -S[m]['hand']['all'])
SHOW = ['F5 遊戲（現在做法）'] + [m for m in rank if m != 'F5 遊戲（現在做法）'][:7]
def by(key, rows, ms, split='hand'):
    groups = list(dict.fromkeys(r[key] for r in rows))
    t = ['| 方法 | ' + ' | '.join(groups) + ' |', '|---|' + '---|' * len(groups)]
    for m in ms:
        cells = []
        for g in groups:
            idx = [i for i, r in enumerate(rows) if r[key] == g]
            cells.append(pct(score([rows[i] for i in idx], RES[m][split][idx])['all']))
        t.append(f'| {m} | ' + ' | '.join(cells) + ' |')
    return t
md += ['', '### 五指全對：依角度（左右手分半；前 7 名＋現在做法）', ''] + by('ang', A, SHOW)
md += ['', '### 五指全對：依角度（留一角度＝這個角度完全沒訓練過）', ''] + by('ang', A, SHOW, 'ang')
idx = [i for i, r in enumerate(A) if r['ang'] == '手背朝鏡頭']
md += ['', '### 手背朝鏡頭：每指（左右手分半）', '', '| 方法 | 拇 | 食 | 中 | 無名 | 小 | 五指全對 |', '|---|---|---|---|---|---|---|']
for m in SHOW:
    s = score([A[i] for i in idx], RES[m]['hand'][idx]); md.append(f'| {m} | ' + ' | '.join(pct(v) for v in s['fin']) + f' | {pct(s["all"])} |')
md += ['', '### 半彎 B（A 的另一隻手訓練）', '', '| 方法 | 25%：拇 食 中 無名 小 | 25% 全對 | 40%：拇 食 中 無名 小 | 40% 全對 |', '|---|---|---|---|---|']
for m in SHOW:
    cells = []
    for u in (0.25, 0.4):
        ii = [i for i, r in enumerate(B) if abs(r['imp'] - u) < 1e-6]
        s = score([B[i] for i in ii], RES[m]['B'][ii]); cells += [' '.join(pct(v) for v in s['fin']), pct(s['all'])]
    md.append(f'| {m} | ' + ' | '.join(cells) + ' |')
# 時間資料說明
nd = sum(1 for r in A if len({tuple(f) for f in r['f5s'] if f}) > 1)
md += ['', f'（時間：每題只有 4 張畫面的 F5 結果（f5s），原始關節只有最後一張；{nd}/{len(A)} 題 4 張之間 F5 有變。）']

# ---------- 模型大小、速度（全部 A 訓練一次） ----------
def size_of(name):
    fit = METHODS[name]; ms = []
    for j in range(5):
        X, y = mat(A, j, name_kind[name]), Y(A)[:, j]; m = METHODS_MAKE[name]().fit(X, y); ms.append((m, X))
    nparam = 0
    for m, X in ms:
        e = m[-1] if hasattr(m, 'steps') else m
        if hasattr(e, 'coefs_'): nparam += sum(w.size for w in e.coefs_) + sum(b.size for b in e.intercepts_)
        elif hasattr(e, 'coef_'): nparam += e.coef_.size + 1
        elif hasattr(e, 'estimators_'): nparam += sum(t.tree_.node_count for t in e.estimators_) * 3
        elif hasattr(e, 'tree_'): nparam += e.tree_.node_count * 3
        elif hasattr(e, '_predictors'): nparam += sum(len(p[0].nodes) for p in e._predictors) * 3
        if hasattr(m, 'steps') and m.steps[0][0] == 'standardscaler': nparam += 2 * X.shape[1]
    x1 = [X[:1] for m, X in ms]; t = time.perf_counter()
    for _ in range(50):
        for (m, X), x in zip(ms, x1): m.predict_proba(x)
    py_ms = (time.perf_counter() - t) / 50 * 1000
    return nparam, X.shape[1], py_ms, ms
name_kind = {'3e 手工特徵全部（邏輯迴歸）': 'feat', '5a 決策樹（深 6，手工特徵）': 'feat', '5b 隨機森林（40 棵，手工特徵）': 'feat', '5c 梯度提升（手工特徵）': 'feat', '5i 小梯度提升 40 輪深 3（手工特徵）': 'feat', '5j 小梯度提升 40 輪深 3（只用 2D 仿射特徵）': 'fa', '3d 比值組合（邏輯迴歸，2D 仿射）': 'fa',
             '5d 小 MLP 32（手工特徵）': 'feat', '5f 小 MLP 32（正規化 21 點）': 'pts', '5g 梯度提升（全部：五指特徵＋21 點＋遊戲量）': 'all', '5l 小梯度提升 40 輪深 3（全部）': 'all', '5m 小梯度提升 40 輪深 3（正規化 21 點）': 'pts', '8a 依角度切換（邏輯迴歸，手工特徵）': 'feat'}
METHODS_MAKE = {'3e 手工特徵全部（邏輯迴歸）': LR(), '5a 決策樹（深 6，手工特徵）': DT, '5b 隨機森林（40 棵，手工特徵）': RF, '5c 梯度提升（手工特徵）': GB, '5i 小梯度提升 40 輪深 3（手工特徵）': GBs, '5j 小梯度提升 40 輪深 3（只用 2D 仿射特徵）': GBs, '3d 比值組合（邏輯迴歸，2D 仿射）': LR(),
                '5d 小 MLP 32（手工特徵）': MLP, '5f 小 MLP 32（正規化 21 點）': MLP, '5g 梯度提升（全部：五指特徵＋21 點＋遊戲量）': GB, '5l 小梯度提升 40 輪深 3（全部）': GBs, '5m 小梯度提升 40 輪深 3（正規化 21 點）': GBs, '8a 依角度切換（邏輯迴歸，手工特徵）': LR()}
md += ['', '### 模型大小（五指合計，全部 A 訓練）', '', '| 方法 | 輸入數 | 參數／節點數（×3 存：特徵、門檻、值） | 約 JSON 大小 | Python 單筆推論 |', '|---|---|---|---|---|']
SZ = {}
for n in name_kind:
    if n not in METHODS or n.startswith('8a'): continue
    p, nin, ms_, _ = size_of(n); SZ[n] = p
    md.append(f'| {n} | {nin} | {p:,} | ~{p * 8 / 1024:.0f} KB | {ms_:.2f} ms（sklearn 呼叫開銷為主） |')

txt = '\n'.join(md); print(txt)
if OUT: open(OUT, 'w', encoding='utf8').write(txt + '\n')
if JS:
    json.dump({m: dict(fin=[float(v) for v in S[m]['hand']['fin']], all=float(S[m]['hand']['all']), feas=float(S[m]['hand']['feas']),
                       shape=float(S[m]['shape']['all']), ang=float(S[m]['ang']['all'])) for m in RES}, open(JS, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
if TREES:   # 每指一組樹：[[feature, threshold, left, right, isLeaf, value], ...]；機率＝sigmoid(base＋Σ葉值)
    out = []; Xs = []
    for j in range(5):
        X = mat(A, j, 'all'); m = GBs().fit(X, Y(A)[:, j]); Xs.append(X[:200].round(5).tolist())
        trees = [[[int(n['feature_idx']), round(float(n['num_threshold']), 5), int(n['left']), int(n['right']), int(n['is_leaf']), round(float(n['value']), 5)] for n in p[0].nodes] for p in m._predictors]
        out.append(dict(base=float(np.ravel(m._baseline_prediction)[0]), trees=trees, check=m.predict_proba(X[:200])[:, 1].round(5).tolist()))
    json.dump(dict(fingers=out, X=Xs), open(TREES, 'w'))
if EXPORT:   # 匯出 3e 邏輯迴歸（最小、最好移植）：特徵順序＝vec(r, j, 'feat')
    out = []
    for j in range(5):
        m = LR()().fit(mat(A, j, 'feat'), Y(A)[:, j]); sc, lr = m.steps[0][1], m.steps[1][1]
        out.append(dict(mean=sc.mean_.round(5).tolist(), std=sc.scale_.round(5).tolist(), w=lr.coef_[0].round(5).tolist(), b=float(lr.intercept_[0])))
    json.dump(dict(names=[list(A[0]['f3'][j]) + list(A[0]['fa'][j]) + list(A[0]['fs'][j]) + ['nx', 'ny', 'nz', 'dors'] for j in range(5)], fingers=out), open(EXPORT, 'w', encoding='utf8'))
