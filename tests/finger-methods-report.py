# 手指伸直／彎曲判斷「各種方法」比較（V0.3.14 研究，紀錄在 docs/experiments/FINGER_METHODS_V0314.md）
# 資料：tests/finger-state-test2.js 產生的 jsonl（每題存 MediaPipe 21 個關節的畫面 2D 和 3D 世界座標、遊戲的 F5／trO、開局校正兩題）
# 用法：python tests/finger-methods-report.py 資料夾或 jsonl… [--out 報表.md] [--json 摘要.json]
# 分半驗證：要「找門檻」的方法，門檻只在一半資料上找、在另一半上算正確率（預設依左右手分：右手找→左手算、左手找→右手算，兩半合起來報）；
#   另外也算「依手形分」（留一個手形出來算）當第二種檢查。半彎（B）資料一律用 A 的門檻（A 全部沒碰過 B）。
import json, sys, os, glob, math
import numpy as np
sys.stdout.reconfigure(encoding='utf-8')

args = sys.argv[1:]
def opt(k):
    if k in args:
        i = args.index(k); v = args[i + 1]; del args[i:i + 2]; return v
OUT, JS = opt('--out'), opt('--json')
files = []
for a in args:
    files += sorted(glob.glob(os.path.join(a, '*.jsonl'))) if os.path.isdir(a) else [a]
R = []
for f in files:
    for l in open(f, encoding='utf8'):
        if l.strip(): R.append(json.loads(l))

FN = ['拇', '食', '中', '無名', '小']
CH = [[0, 1, 2, 3, 4], [0, 5, 6, 7, 8], [0, 9, 10, 11, 12], [0, 13, 14, 15, 16], [0, 17, 18, 19, 20]]   # [根, 第一節起點(MCP/CMC), 第二節(PIP), 第三節(DIP), 指尖]
DORS_NEW = {1: 0.96, 2: 1.12, 4: 0.76}   # 手背朝鏡頭新門檻（trO；食、中、小）
GAME_LOHI = {False: [(-0.1, 0.4), (0.65, 0.88), (0.5, 0.9), (0.45, 0.78), (0.45, 0.75)], True: [(0.2, 0.6), (0.75, 1.0), (0.85, 1.1), (0.82, 1.0), (0.55, 0.75)]}

def ang(a, b):
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na < 1e-9 or nb < 1e-9: return np.nan
    return math.degrees(math.acos(max(-1, min(1, float(np.dot(a, b) / na / nb)))))

def geo(P):
    """P：21×k（k=2 畫面像素或 3 世界座標）→ 每指的幾何量"""
    w, m9 = P[0], P[9]
    hs = np.linalg.norm(m9 - w) or 1e-6
    pc = (P[0] + P[5] + P[9] + P[13] + P[17]) / 5
    out = []
    for c in CH:
        r, M, Pp, D, T = (P[i] for i in c)
        seg = np.linalg.norm(Pp - M) + np.linalg.norm(D - Pp) + np.linalg.norm(T - D)
        a1, a2, a3 = ang(M - r, Pp - M), ang(Pp - M, D - Pp), ang(D - Pp, T - D)
        out.append(dict(
            tipR=np.linalg.norm(T - pc) / hs,
            reach=np.linalg.norm(T - M) / (seg or 1e-6),
            pip=a2, sum=a1 + a2 + a3,
            lenN=np.linalg.norm(T - M) / hs,            # 指根→指尖 ÷ 手掌長（畫面 2D 用，消掉距離）
            lenA=np.linalg.norm(T - M),                  # 指根→指尖 絕對長度（3D 公尺）
            beyond=np.linalg.norm(T - w) / (np.linalg.norm(Pp - w) or 1e-6),   # 指尖離手腕 ÷ 第二節離手腕（>1＝指尖超過第二節）
            dirPalm=ang(T - D, m9 - w),                  # 最後一節方向 vs 手掌方向（手腕→中指根）
            dirSeg=ang(T - D, Pp - M),                   # 最後一節方向 vs 第一節方向
        ))
    return out

def rawpts(r):
    raw = r.get('raw')
    if not raw or not raw.get('lm') or not raw.get('wl'): return None, None
    lm = np.array(raw['lm'], float); p2 = np.stack([lm[:, 0] * 640, lm[:, 1] * 480], 1)
    return p2, np.array(raw['wl'], float)

# ---- 每題算特徵 ----
for r in R:
    r['ok'] = bool(r.get('last') and r['last'].get('f5') and r.get('raw'))
    if not r['ok']: continue
    p2, p3 = rawpts(r)
    if p2 is None: r['ok'] = False; continue
    r['g2'], r['g3'] = geo(p2), geo(p3)
    r['dorsal'] = (r['last'].get('dors') or 0) > 0.5

cal = {}   # (shape, hand, ang, dist, 'open'/'fist') → 那題
for r in R:
    if r.get('cal') and r['ok']: cal[(r['shape'], r['hand'], r['ang'], r['dist'], r['cal'])] = r
def calrec(r, kind, same):
    k = (r['shape'], r['hand'], r['ang'], r['dist'], kind) if same else (r['shape'], r['hand'], '正面', '中', kind)
    return cal.get(k)

# 特徵：名稱 → (說明, 函式(r, j) → 數值，越大越像伸直)
def F(name):
    return lambda r, j: r[name[0]][j][name[1]]
def neg(f): return lambda r, j: -f(r, j)
def calratio(dim, same):
    def f(r, j):
        c = calrec(r, 'open', same)
        if not c: return np.nan
        k = 'lenA' if dim == 3 else 'lenN'; g = 'g3' if dim == 3 else 'g2'
        return r[g][j][k] / (c[g][j][k] or 1e-6)
    return f
def calnorm(dim, same):
    def f(r, j):
        o, c = calrec(r, 'open', same), calrec(r, 'fist', same)
        if not o or not c: return np.nan
        g = 'g3' if dim == 3 else 'g2'; a, b = c[g][j]['tipR'], o[g][j]['tipR']
        return (r[g][j]['tipR'] - a) / ((b - a) if abs(b - a) > 1e-3 else 1e-3)
    return f
def trO(r, j): return -r['last']['latT'] if j == 0 else r['last']['trO'][j - 1]

FEATS = {
    'F5 遊戲（現在做法）': (lambda r, j: r['last']['f5'][j], 0.5),     # 固定門檻
    'F5 特徵 trO 重找門檻': (trO, None),
    '指尖離掌心 3D（tipR）': (F(('g3', 'tipR')), None),
    '指尖離掌心 2D': (F(('g2', 'tipR')), None),
    'reach 3D（伸直度）': (F(('g3', 'reach')), None),
    'reach 2D': (F(('g2', 'reach')), None),
    'pips 第二節角 3D': (neg(F(('g3', 'pip'))), None),
    'pips 2D': (neg(F(('g2', 'pip'))), None),
    '③ 三關節加總 3D': (neg(F(('g3', 'sum'))), None),
    '③ 三關節加總 2D': (neg(F(('g2', 'sum'))), None),
    '② 校正長度比 3D（開局正面）': (calratio(3, False), None),
    '② 校正長度比 2D（開局正面）': (calratio(2, False), None),
    '② 校正 tipR 位置 3D（開局正面，固定 0.5）': (calnorm(3, False), 0.5),
    '② 校正 tipR 位置 2D（開局正面，固定 0.5）': (calnorm(2, False), 0.5),
    '② 校正長度比 3D（同角度同距離，偏樂觀）': (calratio(3, True), None),
    '② 校正長度比 2D（同角度同距離，偏樂觀）': (calratio(2, True), None),
    '④ 指尖超過第二節 3D（固定 1.0）': (F(('g3', 'beyond')), 1.0),
    '④ 指尖超過第二節 2D（固定 1.0）': (F(('g2', 'beyond')), 1.0),
    '④ 指尖/第二節 比值 3D 重找門檻': (F(('g3', 'beyond')), None),
    '④ 指尖/第二節 比值 2D 重找門檻': (F(('g2', 'beyond')), None),
    '⑤ 指尖朝向 vs 手掌 3D': (neg(F(('g3', 'dirPalm'))), None),
    '⑤ 指尖朝向 vs 手掌 2D': (neg(F(('g2', 'dirPalm'))), None),
    '⑤ 指尖朝向 vs 第一節 3D': (neg(F(('g3', 'dirSeg'))), None),
    '⑤ 指尖朝向 vs 第一節 2D': (neg(F(('g2', 'dirSeg'))), None),
}
def dorsNew(r, j):   # ⑥ 手背新門檻：手背朝鏡頭時食／中／小用新門檻，其他照遊戲
    f5 = r['last']['f5'][j]
    if not r['dorsal'] or j not in DORS_NEW: return f5 >= 0.5
    t = r['last']['trO']
    if j == 4 and t[3] > max(t[1], t[2]) + 0.3: return True
    return t[j - 1] >= DORS_NEW[j]

A = [r for r in R if r['ok'] and not r.get('cal') and not r['imp']]
B = [r for r in R if r['ok'] and not r.get('cal') and r['imp']]
nA = sum(1 for r in R if not r.get('cal') and not r['imp']); nB = sum(1 for r in R if not r.get('cal') and r['imp'])

def vals(rows, fn, j): return np.array([fn(r, j) for r in rows], float)
def truth(rows, j): return np.array([r['bits'][j] for r in rows], int)

def best_thr(x, y):
    """在訓練資料上找最好的門檻（x ≥ t 算伸直）；nan 算錯"""
    ok = ~np.isnan(x)
    if ok.sum() < 5: return np.inf
    xs = np.unique(np.quantile(x[ok], np.linspace(0.01, 0.99, 197)))
    best, bt = -1, xs[0]
    for t in xs:
        acc = np.sum((x[ok] >= t) == (y[ok] == 1))
        if acc > best: best, bt = acc, t
    return bt

def predict_method(name, train, test):
    """回傳 test 的 預測 bits（n×5）；需要門檻的用 train 找（手心、手背各自一個門檻）"""
    out = np.zeros((len(test), 5), int)
    if name == '⑥ 手背新門檻（食0.96 中1.12 小0.76）':
        for i, r in enumerate(test): out[i] = [dorsNew(r, j) for j in range(5)]
        return out
    fn, fixed = FEATS[name]
    for j in range(5):
        xt = vals(test, fn, j)
        if fixed is not None:
            p = xt >= fixed
        else:
            p = np.zeros(len(test), bool)
            for d in (False, True):
                tr = [r for r in train if r['dorsal'] == d] or train
                t = best_thr(vals(tr, fn, j), truth(tr, j))
                m = np.array([r['dorsal'] == d for r in test])
                p[m] = xt[m] >= t
        p[np.isnan(xt)] = False
        out[:, j] = p
    return out

METHODS = list(FEATS) + ['⑥ 手背新門檻（食0.96 中1.12 小0.76）']

# ---- 「每指挑最好」和「全部特徵合併（邏輯迴歸）」：只用訓練那半決定 ----
LEARN = [k for k, v in FEATS.items() if 'F5 遊戲' not in k]
def featmat(rows, j):
    X = np.stack([vals(rows, FEATS[k][0], j) for k in LEARN] + [np.array([1.0 if r['dorsal'] else 0.0 for r in rows])], 1)
    return X
def logreg(X, y, l2=1e-2, it=600):
    mu, sd = np.nanmean(X, 0), np.nanstd(X, 0) + 1e-6
    Z = np.nan_to_num((X - mu) / sd); Z = np.clip(Z, -5, 5); Z = np.hstack([Z, np.ones((len(Z), 1))])
    w = np.zeros(Z.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-Z @ w)); g = Z.T @ (p - y) / len(y) + l2 * w; w -= 0.5 * g
    return lambda X2: (np.hstack([np.clip(np.nan_to_num((X2 - mu) / sd), -5, 5), np.ones((len(X2), 1))]) @ w) > 0
def predict_combo(kind, train, test):
    out = np.zeros((len(test), 5), int)
    if kind == 'best':
        Ytr = np.array([r['bits'] for r in train]); acc = {k: (predict_method(k, train, train) == Ytr).mean(0) for k in METHODS}
        te = {}
    for j in range(5):
        if kind == 'best':
            bk = max(METHODS, key=lambda k: acc[k][j])
            if bk not in te: te[bk] = predict_method(bk, train, test)
            out[:, j] = te[bk][:, j]
            CHOSEN.setdefault(j, []).append(bk)
        else:
            out[:, j] = logreg(featmat(train, j), truth(train, j))(featmat(test, j))
    return out
CHOSEN = {}
ALLM = METHODS + ['每指挑最好的方法（訓練那半挑）', '全部特徵合併（邏輯迴歸）']
def pred(name, train, test):
    if name == '每指挑最好的方法（訓練那半挑）': return predict_combo('best', train, test)
    if name == '全部特徵合併（邏輯迴歸）': return predict_combo('lr', train, test)
    return predict_method(name, train, test)

def crossval(rows, key, testset=None):
    """依 key 分組：每組用「其他組」找門檻、在自己這組算。testset 有給（半彎 B）時：用全部 rows 找門檻，在 testset 上算"""
    P = {}
    for m in ALLM:
        if testset is not None:
            # B：照左右手分（A 的另一隻手找門檻），跟主表一致
            pr = np.zeros((len(testset), 5), int)
            for h in ('R', 'L'):
                te = [i for i, r in enumerate(testset) if r['hand'] == h]
                tr = [r for r in rows if r['hand'] != h]
                if te: pr[te] = pred(m, tr, [testset[i] for i in te])
            P[m] = pr; continue
        pr = np.zeros((len(rows), 5), int)
        for g in sorted(set(r[key] for r in rows)):
            te = [i for i, r in enumerate(rows) if r[key] == g]
            tr = [r for r in rows if r[key] != g]
            if tr: pr[te] = pred(m, tr, [rows[i] for i in te])
        P[m] = pr
    return P

feas = lambda b: not (b[3] != b[2] and b[3] != b[4])
def score(rows, pr):
    Y = np.array([r['bits'] for r in rows]); ok = pr == Y
    allok = ok.all(1); fm = np.array([feas(r['bits']) for r in rows])
    return dict(fin=ok.mean(0), all=allok.mean(), feas=allok[fm].mean() if fm.any() else np.nan, n=len(rows))
pct = lambda v: '—' if v is None or (isinstance(v, float) and np.isnan(v)) else f'{100 * v:.1f}'

PA = crossval(A, 'hand')
CH_A = {j: list(v) for j, v in CHOSEN.items()}
PS = crossval(A, 'shape')
PB = crossval(A, 'hand', B)
S = {m: score(A, PA[m]) for m in ALLM}
SS = {m: score(A, PS[m]) for m in ALLM}

md = [f'資料：{len(files)} 個檔；A 完整姿勢 {len(A)}/{nA} 題偵測到手（{pct(len(A) / max(nA, 1))}%），B 半彎 {len(B)}/{nB}。遊戲版本 {", ".join(sorted(set(r["ver"] for r in R)))}。',
      f'校正題 {sum(1 for r in R if r.get("cal"))} 題（偵測到 {len(cal)}）。正確率只算偵測到手的；「%」省略。', '',
      '### 每個方法 × 每根手指（A 完整姿勢；分半驗證＝右手找門檻→左手算、左手找→右手算）', '',
      '| 方法 | 拇 | 食 | 中 | 無名 | 小 | 五指全對 | 真人可做 24 種全對 | 依手形分半：五指全對 |', '|---|---|---|---|---|---|---|---|---|']
for m in ALLM:
    s = S[m]; md.append(f'| {m} | ' + ' | '.join(pct(v) for v in s['fin']) + f' | **{pct(s["all"])}** | {pct(s["feas"])} | {pct(SS[m]["all"])} |')
base = S['F5 遊戲（現在做法）']
# 依條件
def by(key, rows, P, ms):
    groups = list(dict.fromkeys(r[key] for r in rows))
    t = [f'| 方法 | ' + ' | '.join(groups) + ' |', '|---|' + '---|' * len(groups)]
    for m in ms:
        cells = []
        for g in groups:
            idx = [i for i, r in enumerate(rows) if r[key] == g]
            cells.append(pct(score([rows[i] for i in idx], P[m][idx])['all']))
        t.append(f'| {m} | ' + ' | '.join(cells) + ' |')
    return t
rank = sorted(ALLM, key=lambda m: -S[m]['all'])
SHOW = ['F5 遊戲（現在做法）', '⑥ 手背新門檻（食0.96 中1.12 小0.76）'] + [m for m in rank if m not in ('F5 遊戲（現在做法）', '⑥ 手背新門檻（食0.96 中1.12 小0.76）')][:6]
md += ['', '### 五指全對：依角度（前 6 名＋現在做法＋⑥）', ''] + by('ang', A, PA, SHOW)
md += ['', '### 五指全對：依距離', ''] + by('dist', A, PA, SHOW)
md += ['', '### 五指全對：依手形', ''] + by('shape', A, PA, SHOW)
# 手背那一角度的每指
idx = [i for i, r in enumerate(A) if r['ang'] == '手背朝鏡頭']
md += ['', '### 手背朝鏡頭那一角度：每指正確率', '', '| 方法 | 拇 | 食 | 中 | 無名 | 小 | 五指全對 |', '|---|---|---|---|---|---|---|']
for m in SHOW:
    s = score([A[i] for i in idx], PA[m][idx]); md.append(f'| {m} | ' + ' | '.join(pct(v) for v in s['fin']) + f' | {pct(s["all"])} |')
dn = sum(1 for i in idx if A[i]['dorsal']); md.append(f'\n（這個角度遊戲判成手背 {dn}/{len(idx)} 題；全部 A 判成手背 {sum(r["dorsal"] for r in A)} 題）')
# 半彎
md += ['', '### 半彎（B，用 A 的門檻）：每指／五指全對', '', '| 方法 | 25%：拇 食 中 無名 小 | 25% 全對 | 40%：拇 食 中 無名 小 | 40% 全對 |', '|---|---|---|---|---|']
for m in SHOW + [m for m in ('每指挑最好的方法（訓練那半挑）', '全部特徵合併（邏輯迴歸）') if m not in SHOW]:
    cells = []
    for u in (0.25, 0.4):
        ii = [i for i, r in enumerate(B) if abs(r['imp'] - u) < 1e-6]
        if not ii: cells += ['—', '—']; continue
        s = score([B[i] for i in ii], PB[m][ii]); cells += [' '.join(pct(v) for v in s['fin']), pct(s['all'])]
    md.append(f'| {m} | ' + ' | '.join(cells) + ' |')
from collections import Counter
md += ['', '### 「每指挑最好」各手指被挑中的方法（兩半各挑一次）', '']
for j in range(5): md.append(f'- {FN[j]}：' + '、'.join(f'{k}×{v}' for k, v in Counter(CH_A.get(j, [])).most_common()))
txt = '\n'.join(md)
print(txt)
if OUT: open(OUT, 'w', encoding='utf8').write(txt + '\n')
if JS:
    json.dump({m: dict(fin=[float(v) for v in S[m]['fin']], all=float(S[m]['all']), feas=float(S[m]['feas']), shapeSplitAll=float(SS[m]['all'])) for m in ALLM}, open(JS, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
