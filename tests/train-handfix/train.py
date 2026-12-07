# 骨骼修正模型（V0.1.36）：輸入 MediaPipe 偵測到的 21 個關節（畫面上的位置＋3D 關節），輸出每個關節要往哪裡移才是真正的位置。
# 資料：gen.js 用 FreiHAND 真手照片產生（gt＝資料集標準答案，mp＝MediaPipe）。
# 用法：python train.py <資料夾> --out handfix-model.json
# 座標框（跟遊戲 hfFeat 一模一樣）：原點＝手腕，y 軸＝手腕→中指根，長度單位 L＝max(手腕～中指根, 食指根～小指根 × 1.6)；
#   手掌朝向（食指根→小指根在左邊還是右邊）反過來就左右鏡射，左右手、手心手背都轉成同一種方向。
# 輸出：handfix-model.json（mean、std、layers[{W:[輸出][輸入], b}]；輸出 42 個數字＝21 關節在座標框裡的 (dx, dy)）
import json, glob, sys, argparse, math, random
import numpy as np, torch, torch.nn as nn

ap = argparse.ArgumentParser(); ap.add_argument('dir'); ap.add_argument('--out', default='handfix-model.json')
ap.add_argument('--epochs', type=int, default=120); ap.add_argument('--hid', type=int, default=128)
a = ap.parse_args()

def frame(P):
    w, m = P[0], P[9]; L = max(np.linalg.norm(m - w), np.linalg.norm(P[17] - P[5]) * 1.6, 1e-6)
    y = (m - w) / max(np.linalg.norm(m - w), 1e-6); x = np.array([y[1], -y[0]])   # x 軸＝y 軸轉 -90°（畫面座標 y 往下）
    q = P[5] - w; r = P[17] - w; mir = (q[0] * r[1] - q[1] * r[0]) < 0
    return w, x * (-1 if mir else 1), y, L, mir

def feat(mp, wl):
    P = np.array(mp)[:, :2]; w, x, y, L, mir = frame(P)
    loc = np.stack([(P - w) @ x, (P - w) @ y], 1) / L
    W = np.array(wl); W = W - W[0]; s = max(np.linalg.norm(W[9]), 1e-6); W = W / s
    if mir: W[:, 0] *= -1
    return np.concatenate([loc.ravel(), W.ravel()]), (w, x, y, L)

def target(gt, fr):
    w, x, y, L = fr; G = np.array(gt)
    return (np.stack([(G - w) @ x, (G - w) @ y], 1) / L).ravel()

rows, rows0 = [], []
for f in sorted(glob.glob(a.dir + '/hf-*.jsonl')):
    for line in open(f):
        r = json.loads(line)
        rows0.append(r)
        if 'mp' in r: rows.append(r)
print('資料', len(rows))
tr = [r for r in rows if r['split'] == 'training']; ev = [r for r in rows if r['split'] == 'evaluation']
# 同一個人／同一組手勢（u 相同）不要同時出現在訓練和驗證：驗證集用 u 的 10%；最後再用官方 evaluation（不同人、不同場景）檢查
us = sorted({r['u'] for r in tr}); random.seed(1); random.shuffle(us); vu = set(us[:len(us) // 10])
def mk(rs):
    X, Y, I = [], [], []
    for r in rs:
        fx, fr = feat(r['mp'], r['wl']); t = target(r['gt'], fr)
        if np.abs(t - fx[:42]).max() > 1.5: continue   # 偵測到別的東西（錯手）
        X.append(fx); Y.append(t - fx[:42]); I.append(r)
    return np.array(X, np.float32), np.array(Y, np.float32), I
Xt, Yt, It = mk([r for r in tr if r['u'] not in vu]); Xv, Yv, Iv = mk([r for r in tr if r['u'] in vu]); Xe, Ye, Ie = mk(ev)
print('訓練', len(Xt), '驗證', len(Xv), '官方測試', len(Xe))
mean = Xt.mean(0); std = Xt.std(0) + 1e-4
net = nn.Sequential(nn.Linear(Xt.shape[1], a.hid), nn.ReLU(), nn.Linear(a.hid, a.hid), nn.ReLU(), nn.Linear(a.hid, 42))
opt = torch.optim.AdamW(net.parameters(), 2e-3, weight_decay=1e-4); sch = torch.optim.lr_scheduler.CosineAnnealingLR(opt, a.epochs)
T = lambda v: torch.tensor(v)
xt, yt = T((Xt - mean) / std), T(Yt)
def pred(X):
    with torch.no_grad(): return net(T((X - mean) / std)).numpy()
for ep in range(a.epochs):
    net.train(); perm = torch.randperm(len(xt))
    for b in range(0, len(xt), 256):
        i = perm[b:b + 256]; d = (net(xt[i]) - yt[i]).view(-1, 21, 2)
        loss = d.norm(dim=2).mean(); opt.zero_grad(); loss.backward(); opt.step()
    sch.step()
    if ep % 20 == 19 or ep == a.epochs - 1:
        net.eval(); e = lambda X, Y, p: np.linalg.norm((p - Y).reshape(-1, 21, 2), axis=2).mean()
        print(ep + 1, '驗證 誤差（手長單位） 原本 %.4f → 修正 %.4f' % (np.linalg.norm(Yv.reshape(-1, 21, 2), axis=2).mean(), e(Xv, Yv, pred(Xv))))

# ---- 報告：像素誤差、指尖誤差、手長比例（修正前後） ----
TIPS = [4, 8, 12, 16, 20]
def report(name, X, Y, I):
    P = pred(X); out = {}
    for tag, D in (('原本', Y), ('修正', Y - P)):
        d = np.linalg.norm(D.reshape(-1, 21, 2), axis=2) * np.array([r_L(r) for r in I])[:, None]
        out[tag] = d
    # 手長比例：手腕→中指尖、各指根→指尖 長度 ÷ 正確長度
    def lens(Z): Z = Z.reshape(-1, 21, 2); return np.linalg.norm(Z[:, 12] - Z[:, 0], axis=1), np.mean([np.linalg.norm(Z[:, t] - Z[:, t - 3], axis=1) for t in TIPS[1:]], 0)
    gt = X[:, :42] + Y; g1, g2 = lens(gt); o1, o2 = lens(X[:, :42]); f1, f2 = lens(X[:, :42] + P)
    print(f'== {name}（{len(X)} 張）')
    for tag in ('原本', '修正'):
        d = out[tag]; print(f'  {tag}：平均 {d.mean():.1f} px、指尖 {d[:, TIPS].mean():.1f} px、手掌 {d[:, [0,5,9,13,17]].mean():.1f} px、最差 95% {np.percentile(d.max(1),95):.1f} px')
    print(f'  手腕→中指尖 長度比例：原本 {np.median(o1/g1):.3f} → 修正 {np.median(f1/g1):.3f}（1＝剛好）；四指 指根→指尖：原本 {np.median(o2/g2):.3f} → 修正 {np.median(f2/g2):.3f}')
    jl = ['腕'] + [f + str(k) for f in '拇食中無小' for k in range(1, 5)]
    print('  各關節 原本→修正 px：' + '  '.join(f'{jl[j]} {out["原本"][:, j].mean():.0f}→{out["修正"][:, j].mean():.0f}' for j in range(21)))
    return {'n': len(X), 'before': float(out['原本'].mean()), 'after': float(out['修正'].mean()), 'tipBefore': float(out['原本'][:, TIPS].mean()), 'tipAfter': float(out['修正'][:, TIPS].mean()),
            'lenBefore': float(np.median(o1 / g1)), 'lenAfter': float(np.median(f1 / g1)), 'fingerBefore': float(np.median(o2 / g2)), 'fingerAfter': float(np.median(f2 / g2))}
def r_L(r): return frame(np.array(r['mp'])[:, :2])[3]
rep = {'val': report('驗證（訓練集裡沒用過的手）', Xv, Yv, Iv), 'eval': report('官方 evaluation（不同人、不同場景）', Xe, Ye, Ie)}
for bg in ('blur', 'clutter'):
    k = np.array([r.get('bg', 'blur') == bg for r in Ie])
    if k.sum(): rep['eval-' + bg] = report(f'官方 evaluation・背景 {bg}', Xe[k], Ye[k], [r for r, kk in zip(Ie, k) if kk])
# 偵測率（雜亂背景會不會找不到手、或抓到別的手）
for bg in ('blur', 'clutter'):
    a1 = [r for r in rows0 if r['split'] == 'evaluation' and r.get('bg', 'blur') == bg]
    if a1: print(f'  官方 evaluation 背景 {bg}：偵測到 {sum("mp" in r for r in a1)}/{len(a1)}')
# 依手的大小分組（手在畫面上的長度）看官方測試
Le = np.array([r_L(r) for r in Ie]); P = pred(Xe)
for lo, hi in ((0, 60), (60, 90), (90, 130), (130, 999)):
    k = (Le >= lo) & (Le < hi)
    if k.sum(): print(f'  手掌長 {lo}～{hi} px（{k.sum()} 張）：原本 {(np.linalg.norm(Ye[k].reshape(-1,21,2),axis=2)*Le[k,None]).mean():.1f} → 修正 {(np.linalg.norm((Ye[k]-P[k]).reshape(-1,21,2),axis=2)*Le[k,None]).mean():.1f} px')
L = [m for m in net if isinstance(m, nn.Linear)]
model = {'mean': [round(float(v), 5) for v in mean], 'std': [round(float(v), 5) for v in std], 'report': rep,
         'layers': [{'W': [[round(float(w), 5) for w in row] for row in mm.weight.detach().numpy()], 'b': [round(float(v), 5) for v in mm.bias.detach().numpy()]} for mm in L]}
json.dump(model, open(a.out, 'w'), separators=(',', ':'), ensure_ascii=False); print('寫入', a.out)
