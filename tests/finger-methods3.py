# 手指伸直／彎曲判斷「第三批：補半彎資料重訓」（V0.3.14 研究，紀錄在 docs/experiments/FINGER_METHODS3_V0314.md）
# 資料：第二批 datasets/hand/finger_state2_v0314/（A-full、B-half）＋第三批 datasets/hand/finger_state3_v0316/（H 訓練池、T 半彎測試）
# 用法：python tests/finger-methods3.py --old 第二批資料夾 --new 第三批資料夾 [--out 報表.md] [--json 摘要.json] [--only m0,m1] [--export-trees 模型.json]
#   資料夾裡可以是 *.jsonl 或 *.jsonl.gz（A-*、B-* 是第二批；H-*、T-* 是第三批）
# 特徵（palm3／aff2／sim2／fingerfeats／'all'）跟 tests/finger-methods2.py 完全一樣（照抄，那支是整支直接跑的腳本，不能 import）。
# 驗證：(1) 左右手分半（第二批 A；跟 70.9 比）、(2) 留一手形、(3) 留一角度、(4) 半彎 B（第二批，從沒進訓練）、(5) 新半彎測試 T（從沒進訓練）
import json, sys, os, glob, gzip, math, time, warnings
import numpy as np
warnings.filterwarnings('ignore')
try: sys.stdout.reconfigure(encoding='utf-8')
except Exception: pass
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline

args = sys.argv[1:]
def opt(k, d=None):
    if k in args:
        i = args.index(k); v = args[i + 1]; del args[i:i + 2]; return v
    return d
OLD, NEW, OUT, JS, ONLY, TREES = opt('--old'), opt('--new'), opt('--out'), opt('--json'), opt('--only'), opt('--export-trees')
def load(d, pre):
    fs = sorted(glob.glob(os.path.join(d, pre + '*.jsonl')) + glob.glob(os.path.join(d, pre + '*.jsonl.gz')))
    rows = []
    for f in fs:
        op = gzip.open if f.endswith('.gz') else open
        with op(f, 'rt', encoding='utf-8') as fh:
            for l in fh:
                l = l.strip()   # Windows 寫的檔可能帶 \r
                if l: rows.append(json.loads(l))
    return rows, fs
T0 = time.time()
RA, fa_ = load(OLD, 'A-'); RB, fb_ = load(OLD, 'B-'); RH, fh_ = load(NEW, 'H-'); RT, ft_ = load(NEW, 'T-')
FN = ['拇', '食', '中', '無名', '小']
CH = [[0, 1, 2, 3, 4], [0, 5, 6, 7, 8], [0, 9, 10, 11, 12], [0, 13, 14, 15, 16], [0, 17, 18, 19, 20]]

def nz(v): n = np.linalg.norm(v); return v / n if n > 1e-9 else v * 0
def ang(a, b):
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na < 1e-9 or nb < 1e-9: return 0.0
    return math.degrees(math.acos(max(-1, min(1, float(np.dot(a, b) / na / nb)))))
def palm3(W, left):
    y = W[9] - W[0]; L = np.linalg.norm(y) or 1e-6; y = y / L
    x = W[17] - W[5]; x = nz(x - y * np.dot(x, y)); z = np.cross(x, y)
    if left: z = -z
    return (W - W[0]) @ np.stack([x, y, z], 1) / L, z
def aff2(p):
    M = np.stack([p[17] - p[5], p[9] - p[0]], 1)
    if abs(np.linalg.det(M)) < 1e-6: M = M + np.eye(2) * 1e-3
    return np.clip(np.linalg.solve(M, (p - p[0]).T).T, -6, 6)
def sim2(p):
    v = p[9] - p[0]; L = np.linalg.norm(v) or 1e-6; v = v / L; u = np.array([v[1], -v[0]])
    q = (p - p[0]) @ np.stack([u, v], 1) / L
    if q[17, 0] < q[5, 0]: q[:, 0] *= -1
    return q
def fingerfeats(Q, d3):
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
            b = M.copy(); b[2] = 0; e1 = nz(b); e2 = np.array([0, 0, 1.0])
            th = [math.degrees(math.atan2(np.dot(s, e2), np.dot(s, e1))) for s in (P - M, D - P, T - D)]
            f.update(fl1=th[0], fl2=th[1] - th[0], fl3=th[2] - th[1], flT=th[2], tz=T[2], pz=P[2])
        if j == 0:
            f.update(t_i=np.linalg.norm(T - Q[5]), t_m=np.linalg.norm(T - Q[9]), t_p=np.linalg.norm(T - Q[17]), t_ip=np.linalg.norm(T - Q[6]),
                     tx=T[0], dx=D[0], ip=ang(D - P, T - D), mcp=ang(P - M, D - P), cmc=ang(M - w, P - M), spread=ang(T - M, Q[5] - Q[0]))
        F.append(f)
    return F
def feats_of(raw, last, hand):
    """一張畫面的特徵（raw＝MediaPipe 21 點；last＝遊戲量）。回傳 5 根手指各一條 'all' 向量（跟第二批 5l 同順序）＋'fa'＋法向、手背"""
    lm = np.array(raw['lm'], float); p2 = np.stack([lm[:, 0] * 640, lm[:, 1] * 480], 1); W = np.array(raw['wl'], float)
    left = (raw.get('hd') or ('Left' if hand == 'L' else 'Right')) == 'Left'
    Q3, n = palm3(W, left); Qa, Qs = aff2(p2), sim2(p2)
    f3, fa, fs = fingerfeats(Q3, True), fingerfeats(Qa, False), fingerfeats(Qs, False)
    L = last
    game = [L['f5'][j] for j in range(5)] + list(L['trO']) + list(L['tipR']) + list(L['reach']) + list(L['pips']) + list(L['sums']) + [L['latT'], L.get('thumbX') or 0, L.get('dors') or 0]
    feat = [list(f3[k].values()) + list(fa[k].values()) + list(fs[k].values()) + list(n) + [L.get('dors') or 0] for k in range(5)]
    pts = list(Q3[1:].ravel()) + list(Qa[1:].ravel())
    allv = [sum(feat, []) + pts + game for j in range(5)]   # 每指都一樣（第二批 'all' 也是：手工特徵五指全放＋21 點＋遊戲量）
    return dict(all=np.nan_to_num(np.array(allv[0], float)), fa=[np.nan_to_num(np.array(list(fa[j].values()), float)) for j in range(5)])

def prep(r, src):
    r['src'] = src
    r['ok'] = bool(r.get('last') and r['last'].get('f5') and r.get('raw') and r['raw'].get('lm') and r['raw'].get('wl'))
    if 'bend' not in r:   # 第二批：A＝bits 0/1；B＝伸直的指彎 imp、彎的指只握 1−imp
        u = r.get('imp') or 0; r['bend'] = [u if b else 1 - u for b in r['bits']]
    if not r['ok']: return
    F = feats_of(r['raw'], r['last'], r['hand']); r['X'] = F['all']; r['Xfa'] = F['fa']
    r['dorsal'] = (r['last'].get('dors') or 0) > 0.5
    r['Xseq'] = []   # 第三批：最後 4 張每張的特徵（遊戲量只有最後一張，所以每張都拿最後一張的遊戲量；近似）
    for fr in r.get('seq') or []:
        if fr and fr.get('lm') and fr.get('wl'): r['Xseq'].append(feats_of(fr, r['last'], r['hand']))
for r in RA: prep(r, 'A')
for r in RB: prep(r, 'B')
for r in RH: prep(r, 'H')
for r in RT: prep(r, 'T')
A = [r for r in RA if r['ok'] and not r.get('cal') and not r['imp']]
B = [r for r in RB if r['ok'] and not r.get('cal') and r['imp']]
H = [r for r in RH if r['ok']]; T = [r for r in RT if r['ok']]
print(f'載入＋特徵 {time.time() - T0:.0f} 秒；A {len(A)}/{len(RA)}、B {len(B)}/{len(RB)}、H {len(H)}/{len(RH)}、T {len(T)}/{len(RT)}（偵測到手／全部）', file=sys.stderr)
Y = lambda rows: np.array([r['bits'] for r in rows], int)
BEND = lambda rows: np.array([r['bend'] for r in rows], float)
def c4(b): return 0 if b < 0.1 else 1 if b < 0.5 else 2 if b < 0.9 else 3   # 伸直／微彎（還算伸直）／大半彎（算彎）／握緊

# ---------- 方法：每個回傳 fit(train_rows, j) → predict(rows) 給「伸直機率」；回歸另外給彎曲量 ----------
GBs = lambda: HistGradientBoostingClassifier(max_iter=40, max_depth=3, learning_rate=0.15, l2_regularization=1.0, random_state=0)
GBm = lambda: HistGradientBoostingClassifier(max_iter=80, max_depth=4, learning_rate=0.12, l2_regularization=1.0, random_state=0)
GBr = lambda: HistGradientBoostingRegressor(max_iter=40, max_depth=3, learning_rate=0.15, l2_regularization=1.0, random_state=0)
LR = lambda: make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=3000))
def Xm(rows, j, kind): return np.array([r['X'] if kind == 'all' else r['Xfa'][j] for r in rows])
def clf(make, kind='all'):
    def fit(tr, j):
        y = Y(tr)[:, j]; m = make().fit(Xm(tr, j, kind), y)
        return dict(p=lambda te, X=None: m.predict_proba(X if X is not None else Xm(te, j, kind))[:, 1], m=m, kind=kind)
    return fit
def clf4(make):
    def fit(tr, j):
        y = np.array([c4(b) for b in BEND(tr)[:, j]]); m = make().fit(Xm(tr, j, 'all'), y); cl = list(m.classes_)
        def p(te, X=None):
            P = m.predict_proba(X if X is not None else Xm(te, j, 'all'))
            return sum(P[:, cl.index(c)] for c in (0, 1) if c in cl)
        def bend(te, X=None):   # 期望彎曲量（每類取代表值）
            P = m.predict_proba(X if X is not None else Xm(te, j, 'all')); rep = {0: 0, 1: 0.3, 2: 0.7, 3: 1}
            return sum(P[:, i] * rep[c] for i, c in enumerate(cl))
        return dict(p=p, bend=bend, m=m)
    return fit
def reg(make):
    def fit(tr, j):
        m = make().fit(Xm(tr, j, 'all'), BEND(tr)[:, j])
        def bend(te, X=None): return np.clip(m.predict(X if X is not None else Xm(te, j, 'all')), 0, 1)
        return dict(p=lambda te, X=None: 1 - bend(te, X), bend=bend, m=m)   # 伸直「機率」＝1−彎曲量（≥0.5 算伸直）
    return fit
# (名稱, fit, 訓練池用不用第三批 H)
METHODS = [
    ('m0 5l 第二批原樣（只用舊 A 訓練）', clf(GBs), False),
    ('m1 5l＋新資料（二分類）', clf(GBs), True),
    ('m2 5l 四類（伸直／微彎／大半彎／握緊）＋新資料', clf4(GBs), True),
    ('m3 5l 回歸彎曲量＋新資料', reg(GBr), True),
    ('m4 中梯度提升 80 輪深 4＋新資料', clf(GBm), True),
    ('m5 3d 邏輯迴歸 2D 仿射＋新資料', clf(LR, 'fa'), True),
    ('m6 3d 邏輯迴歸 2D 仿射（只用舊 A）', clf(LR, 'fa'), False),
    ('m7 四類 20 輪深 3＋新資料（跟 m1 差不多大）', clf4(lambda: HistGradientBoostingClassifier(max_iter=20, max_depth=3, learning_rate=0.25, l2_regularization=1.0, random_state=0)), True),
    ('m8 二分類 80 輪深 3＋新資料', clf(lambda: HistGradientBoostingClassifier(max_iter=80, max_depth=3, learning_rate=0.12, l2_regularization=1.0, random_state=0)), True),
]
if ONLY: METHODS = [m for m in METHODS if any(m[0].startswith(o) for o in ONLY.split(','))]

def run(name, fit, useH):
    """回傳每個驗證的「伸直機率」n×5（和回歸／四類的彎曲量）"""
    pool = A + (H if useH else [])
    out = {}
    def fold(tr, tests):
        res = {}
        for j in range(5):
            f = fit(tr, j)
            for k, te in tests.items():
                if not te: continue
                res.setdefault(k, np.zeros((len(te), 5)))[:, j] = f['p'](te)
                if 'bend' in f: res.setdefault(k + '_bend', np.zeros((len(te), 5)))[:, j] = f['bend'](te)
                if k == 'T':   # 時間：4 張畫面各算一次再平均
                    kind = f.get('kind', 'all'); one = lambda F: F['all'] if kind == 'all' else F['fa'][j]
                    fr = [[one(F) for F in r['Xseq']] or [r['X'] if kind == 'all' else r['Xfa'][j]] for r in te]
                    ri = np.repeat(np.arange(len(te)), [len(x) for x in fr]); pf = f['p'](None, np.array(sum(fr, [])))
                    res.setdefault('Tseq', np.zeros((len(te), 5)))[:, j] = np.bincount(ri, pf) / np.bincount(ri)
        return res
    def scatter(key, rows, sel_fn, res_key, res):
        if res_key not in res: return
        if key not in out: out[key] = np.full((len(rows), 5), np.nan)
        idx = [i for i, r in enumerate(rows) if sel_fn(r)]
        out[key][idx] = res[res_key]
    # (1) 左右手分半（同時給 B、H 的另一手、T 的另一手）
    for g in ('R', 'L'):
        sel = lambda r, g=g: r['hand'] == g
        tr = [r for r in pool if r['hand'] != g]
        tests = dict(A=[r for r in A if sel(r)], B=[r for r in B if sel(r)], H=[r for r in H if sel(r)], Th=[r for r in T if sel(r)])
        res = fold(tr, tests)
        for k, rows in (('A', A), ('B', B), ('H', H), ('Th', T)):
            scatter('hand_' + k, rows, sel, k, res); scatter('hand_' + k + '_bend', rows, sel, k + '_bend', res)
    # (5) T：全部訓練池訓練一次
    res = fold(pool, dict(T=T))
    out['T'] = res['T']; out['Tseq'] = res['Tseq']
    if 'T_bend' in res: out['T_bend'] = res['T_bend']
    # (2) 留一手形（第二批 A 的 3 種手形；新資料同手形也一起拿掉）
    for s in sorted(set(r['shape'] for r in A)):
        sel = lambda r, s=s: r['shape'] == s
        res = fold([r for r in pool if not sel(r)], dict(A=[r for r in A if sel(r)], Tx=[r for r in T if sel(r)]))
        scatter('shape_A', A, sel, 'A', res); scatter('shape_T', T, sel, 'Tx', res)
    # (3) 留一角度（8 個角度；新資料同角度也拿掉）
    for a in sorted(set(r['ang'] for r in A)):
        sel = lambda r, a=a: r['ang'] == a
        res = fold([r for r in pool if not sel(r)], dict(A=[r for r in A if sel(r)], Tx=[r for r in T if sel(r)]))
        scatter('ang_A', A, sel, 'A', res); scatter('ang_T', T, sel, 'Tx', res)
    return out

FEAS = [b for b in (tuple((n >> (4 - k)) & 1 for k in range(5)) for n in range(32)) if not (b[3] != b[2] and b[3] != b[4])]
feas = lambda b: not (b[3] != b[2] and b[3] != b[4])
def score(rows, P):
    if P is None or not len(rows): return None
    pr = (P >= 0.5).astype(int); Yt = Y(rows); ok = pr == Yt; allok = ok.all(1); fm = np.array([feas(b) for b in Yt])
    return dict(fin=ok.mean(0), all=allok.mean(), feas=allok[fm].mean() if fm.any() else np.nan, n=len(rows))
pct = lambda v: '—' if v is None or (isinstance(v, float) and np.isnan(v)) else f'{100 * v:.1f}'
def sub(rows, P, fn):
    idx = [i for i, r in enumerate(rows) if fn(r)]
    return [rows[i] for i in idx], (P[idx] if P is not None else None)

RES = {}
# 現在做法 F5（遊戲每指伸直度 ≥ 0.5）
f5P = lambda rows: np.array([r['last']['f5'] for r in rows], float)
RES['F5 遊戲（現在做法）'] = {k: f5P(rows) for k, rows in (('hand_A', A), ('shape_A', A), ('ang_A', A), ('hand_B', B), ('hand_H', H), ('T', T), ('hand_Th', T), ('shape_T', T), ('ang_T', T))}
RES['F5 遊戲（現在做法）']['Tseq'] = np.array([np.mean([f for f in r['f5s'] if f] or [r['last']['f5']], 0) for r in T])   # 4 張 F5 平均
for name, fit, useH in METHODS:
    t1 = time.time(); RES[name] = run(name, fit, useH)
    print(f'  {name}：{time.time() - t1:.0f} 秒；A 左右手分半全對 {pct(score(A, RES[name]["hand_A"])["all"])}；T 全對 {pct(score(T, RES[name]["T"])["all"])}', file=sys.stderr)

g = lambda m, k, rows: score(rows, RES[m].get(k))
md = [f'資料：第二批 A {len(A)} 題、B {len(B)} 題；第三批 H {len(H)} 題（訓練池）、T {len(T)} 題（半彎測試，從沒進訓練）（都是偵測到手的）。耗時 {time.time() - T0:.0f} 秒。', '',
      '### 總表（五指全對 %）', '',
      '| 方法 | 舊 A 左右手分半 | 比現在 | 24 種 | 留一手形 | 留一角度 | 舊 B 25% | 舊 B 40% | 新 T 半彎 | T（4 張平均） | T 留一角度 | 新 H（左右手分半） |', '|---|---|---|---|---|---|---|---|---|---|---|---|']
base = g('F5 遊戲（現在做法）', 'hand_A', A)['all']
for m in RES:
    h = g(m, 'hand_A', A)
    b25 = score(*sub(B, RES[m].get('hand_B'), lambda r: abs(r['imp'] - 0.25) < 1e-6)); b40 = score(*sub(B, RES[m].get('hand_B'), lambda r: abs(r['imp'] - 0.4) < 1e-6))
    hh = g(m, 'hand_H', H)
    md.append(f'| {m} | **{pct(h["all"])}** | {100 * (h["all"] - base):+.1f} | {pct(h["feas"])} | {pct(g(m, "shape_A", A)["all"])} | {pct(g(m, "ang_A", A)["all"])} | {pct(b25["all"])} | {pct(b40["all"])} | **{pct(g(m, "T", T)["all"])}** | {pct(g(m, "Tseq", T)["all"])} | {pct(g(m, "ang_T", T)["all"])} | {pct(hh["all"]) if hh else "—"} |')
md += ['', '### 每根手指（舊 A 左右手分半／新 T）', '', '| 方法 | A：拇 食 中 無名 小 | T：拇 食 中 無名 小 |', '|---|---|---|']
for m in RES:
    md.append(f'| {m} | ' + ' '.join(pct(v) for v in g(m, 'hand_A', A)['fin']) + ' | ' + ' '.join(pct(v) for v in g(m, 'T', T)['fin']) + ' |')
ANGS = list(dict.fromkeys(r['ang'] for r in A))
def by_ang(key, rows):
    t = ['| 方法 | ' + ' | '.join(ANGS) + ' |', '|---|' + '---|' * len(ANGS)]
    for m in RES:
        if key not in RES[m]: continue
        t.append(f'| {m} | ' + ' | '.join(pct((score(*sub(rows, RES[m][key], lambda r, a=a: r['ang'] == a)) or {}).get('all')) for a in ANGS) + ' |')
    return t
md += ['', '### 依角度：舊 A 左右手分半', ''] + by_ang('hand_A', A)
md += ['', '### 依角度：舊 A 留一角度（這個角度完全沒訓練過）', ''] + by_ang('ang_A', A)
md += ['', '### 依角度：新 T 半彎測試（全部訓練池訓練）', ''] + by_ang('T', T)
# 依彎曲等級：T 每根手指在每個等級的正確率（四指＋拇指合起來）
LV = [0, 0.2, 0.3, 0.4, 0.6, 0.7, 0.8, 1]
md += ['', '### 新 T：依彎曲等級的單指正確率（五指合計；0＝伸直、1＝握緊，< 0.5 的答案是伸直）', '', '| 方法 | ' + ' | '.join(str(v) for v in LV) + ' |', '|---|' + '---|' * len(LV)]
bT = BEND(T); yT = Y(T)
for m in RES:
    P = RES[m]['T']; ok = ((P >= 0.5).astype(int) == yT)
    md.append(f'| {m} | ' + ' | '.join(pct(ok[np.abs(bT - v) < 1e-6].mean()) for v in LV) + ' |')
# 「半彎」三類：回歸／四類可以直接說「這指半彎」（伸直 <0.15、半彎、握緊 >0.85）
md += ['', '### 新 T：三類（伸直／半彎／全彎）單指正確率（只有輸出彎曲量的方法）', '', '| 方法 | 三類正確率 | 伸直 | 半彎 | 全彎 | 彎曲量平均誤差 |', '|---|---|---|---|---|---|']
cT = np.array([r['cls'] for r in T])
for m in RES:
    if 'T_bend' not in RES[m]: continue
    pb = RES[m]['T_bend']; pc = np.where(pb < 0.15, 0, np.where(pb > 0.85, 2, 1)); ok = pc == cT
    md.append(f'| {m} | {pct(ok.mean())} | {pct(ok[cT == 0].mean())} | {pct(ok[cT == 1].mean())} | {pct(ok[cT == 2].mean())} | {np.abs(pb - bT).mean():.3f} |')
# 手背、手轉 45° 摘要
md += ['', '### 弱項摘要（五指全對 %）', '', '| 方法 | 手背（A 分半） | 手背（A 留一角度） | 手背（T） | 手轉 45°（A 分半） | 手轉 45°（A 留一角度） | 手轉 45°（T） |', '|---|---|---|---|---|---|---|']
isD = lambda r: r['ang'] == '手背朝鏡頭'; isT = lambda r: r['ang'] in ('左轉 45°', '右轉 45°')
for m in RES:
    c = [score(*sub(rows, RES[m].get(k), fn)) for fn in (isD, isT) for k, rows in (('hand_A', A), ('ang_A', A), ('T', T))]
    md.append(f'| {m} | ' + ' | '.join(pct((x or {}).get('all')) for x in c) + ' |')
# 模型大小（全部訓練池訓練）
md += ['', '### 模型大小（五指合計，全部訓練池）', '', '| 方法 | 樹的節點數 | 約 JSON 大小 |', '|---|---|---|']
SIZE = {}
for name, fit, useH in METHODS:
    pool = A + (H if useH else []); nodes = 0; coef = 0
    for j in range(5):
        m = fit(pool, j)['m']; e = m[-1] if hasattr(m, 'steps') else m
        if hasattr(e, '_predictors'): nodes += sum(len(p.nodes) for ps in e._predictors for p in ps)
        if hasattr(e, 'coef_'): coef += e.coef_.size + 1
    SIZE[name] = nodes or coef
    md.append(f'| {name} | {nodes:,} | ~{(nodes * 13 if nodes else coef * 24) / 1024:.0f} KB |')

txt = '\n'.join(md); print(txt)
if OUT: open(OUT, 'w', encoding='utf8').write(txt + '\n')
if JS:
    S = {}
    for m in RES:
        S[m] = {k: (lambda s: None if s is None else dict(all=float(s['all']), fin=[float(v) for v in s['fin']]))(score(rows, RES[m].get(k))) for k, rows in (('hand_A', A), ('shape_A', A), ('ang_A', A), ('hand_B', B), ('T', T), ('Tseq', T), ('ang_T', T)) if k in RES[m]}
    json.dump(S, open(JS, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
if TREES:   # 匯出 m1（5l＋新資料）每指一組樹，格式同第二批 --export-trees
    out = []
    pool = A + H
    for j in range(5):
        X = Xm(pool, j, 'all'); m = GBs().fit(X, Y(pool)[:, j])
        trees = [[[int(n['feature_idx']), round(float(n['num_threshold']), 5), int(n['left']), int(n['right']), int(n['is_leaf']), round(float(n['value']), 5)] for n in p[0].nodes] for p in m._predictors]
        out.append(dict(base=float(np.ravel(m._baseline_prediction)[0]), trees=trees))
    json.dump(dict(fingers=out), open(TREES, 'w'))
