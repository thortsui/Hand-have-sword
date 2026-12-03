# 手指小模型訓練：5 根手指各自 伸直／半彎／全彎（3 類）
# 輸入：tests/gen-finger-data.js 產生的 .jsonl（特徵 x、標準答案 y）
# 輸出：finger-model.json（遊戲 index.html 的 fmRun 直接讀：mean、std、layers[{W:[輸出][輸入], b}]）
# 用法（DGX：dgx:~/projects/hand-variants-test，docker compose run --rm train）：
#   python train.py <資料夾或檔案...> --out finger-model.json
import argparse, glob, json, os, random
import numpy as np
import torch, torch.nn as nn

ap = argparse.ArgumentParser()
ap.add_argument('src', nargs='+')
ap.add_argument('--out', default='finger-model.json')
ap.add_argument('--hidden', type=int, default=64)
ap.add_argument('--epochs', type=int, default=300)
ap.add_argument('--seed', type=int, default=1)
a = ap.parse_args()
random.seed(a.seed); np.random.seed(a.seed); torch.manual_seed(a.seed)

files = []
for s in a.src: files += sorted(glob.glob(os.path.join(s, '*.jsonl'))) if os.path.isdir(s) else [s]
rows = []
for f in files:
    for l in open(f, encoding='utf-8'):
        try: rows.append(json.loads(l))
        except ValueError: pass   # 還在寫的檔案最後一行可能不完整
rows = [r for r in rows if r.get('x') and len(r['x']) == len(rows[0]['x'])]
X = np.array([r['x'] for r in rows], dtype=np.float32); Y = np.array([r['y'] for r in rows], dtype=np.int64)
combo = np.array([r['combo'] for r in rows])
print(f'資料 {len(rows)} 筆（檔案 {len(files)} 個），特徵 {X.shape[1]} 個')

idx = np.random.permutation(len(X)); nv = len(X) // 6; va, tr = idx[:nv], idx[nv:]
mean = X[tr].mean(0); std = X[tr].std(0) + 1e-4
Xn = (X - mean) / std
xt, yt, xv, yv = map(torch.tensor, (Xn[tr], Y[tr], Xn[va], Y[va]))

H = a.hidden
net = nn.Sequential(nn.Linear(X.shape[1], H), nn.ReLU(), nn.Linear(H, H), nn.ReLU(), nn.Linear(H, 15))
opt = torch.optim.AdamW(net.parameters(), lr=3e-3, weight_decay=1e-3)
sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, a.epochs)
ce = nn.CrossEntropyLoss(label_smoothing=0.05)
def loss_of(x, y): z = net(x).view(-1, 5, 3); return ce(z.reshape(-1, 3), y.reshape(-1))
def acc(x, y):
    with torch.no_grad(): p = net(x).view(-1, 5, 3).argmax(-1)
    return (p == y).float().mean(0).numpy(), (p == y).all(1).float().mean().item(), p.numpy()
best, best_state = -1, None
for ep in range(a.epochs):
    net.train(); perm = torch.randperm(len(xt))
    for i in range(0, len(xt), 256):
        b = perm[i:i + 256]; xb = xt[b] + 0.03 * torch.randn_like(xt[b])   # 一點雜訊，模擬 MediaPipe 每次估的不一樣
        opt.zero_grad(); l = loss_of(xb, yt[b]); l.backward(); opt.step()
    sched.step(); net.eval()
    fa, allok, _ = acc(xv, yv)
    if fa.mean() > best: best, best_state = fa.mean(), {k: v.clone() for k, v in net.state_dict().items()}
    if ep % 50 == 0 or ep == a.epochs - 1: print(f'第 {ep} 輪：驗證 每根手指 {np.round(fa, 3)}，5 根全對 {allok:.3f}')
net.load_state_dict(best_state); net.eval()
fa, allok, pv = acc(xv, yv)
NAMES = ['拇指', '食指', '中指', '無名指', '小指']; ST = ['伸直', '半彎', '全彎']
print(f'\n最好的模型（驗證 {len(va)} 筆）：5 根全對 {allok:.3f}')
for j in range(5):
    cm = np.zeros((3, 3), int)
    for t, p in zip(Y[va][:, j], pv[:, j]): cm[t, p] += 1
    print(f'{NAMES[j]} 準確 {fa[j]:.3f}  混淆（列＝答案 伸直/半彎/全彎，行＝模型）: {cm.tolist()}')
# 只看「伸直 vs 不是伸直」（遊戲最在意的）
ext_ok = ((pv == 0) == (Y[va] == 0)).mean(0)
print('伸直 vs 不是伸直：', dict(zip(NAMES, np.round(ext_ok, 3).tolist())))
kn = np.array([c.startswith('known') for c in combo[va]])
print(f'遊戲手勢（known）5 根全對 {(pv[kn] == Y[va][kn]).all(1).mean():.3f}、隨機組合 {(pv[~kn] == Y[va][~kn]).all(1).mean():.3f}')

L = [m for m in net if isinstance(m, nn.Linear)]
model = {'ver': 1, 'feat': int(X.shape[1]), 'mix': 1, 'mean': [round(float(v), 5) for v in mean], 'std': [round(float(v), 5) for v in std],
         'layers': [{'W': [[round(float(w), 5) for w in row] for row in m.weight.detach().numpy()], 'b': [round(float(v), 5) for v in m.bias.detach().numpy()]} for m in L],
         'val': {'n': int(len(va)), 'finger': [round(float(v), 4) for v in fa], 'all5': round(allok, 4)}, 'train_n': int(len(tr))}
json.dump(model, open(a.out, 'w'), separators=(',', ':'))
print(f'\n存到 {a.out}（{os.path.getsize(a.out) // 1024} KB）')
