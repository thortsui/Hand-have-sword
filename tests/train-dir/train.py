# 方向小模型訓練：從手部關鍵點估「掌心朝哪」和「食指指哪」（3D 單位向量，遊戲畫面座標）
# 輸入：tests/gen-dir-data.js 產生的 .jsonl（特徵 x、標準答案 palm、idx）
# 輸出：dir-model.json（遊戲 index.html 的 dmRun 讀：mean、std、layers[{W:[輸出][輸入], b}]；輸出 6 個數字＝掌心 3 ＋ 食指 3）
# 用法（DGX：docker compose run --rm train python /game/tests/train-dir/train.py /data/dd --out /data/dir-model.json）
import argparse, glob, json, os, random
import numpy as np
import torch, torch.nn as nn

ap = argparse.ArgumentParser()
ap.add_argument('src', nargs='+')
ap.add_argument('--out', default='dir-model.json')
ap.add_argument('--hidden', type=int, default=128)
ap.add_argument('--epochs', type=int, default=400)
ap.add_argument('--seed', type=int, default=1)
a = ap.parse_args()
random.seed(a.seed); np.random.seed(a.seed); torch.manual_seed(a.seed)

files = []
for s in a.src: files += sorted(glob.glob(os.path.join(s, '*.jsonl'))) if os.path.isdir(s) else [s]
rows = []
for f in files:
    for l in open(f, encoding='utf-8'):
        try: rows.append(json.loads(l))
        except ValueError: pass
rows = [r for r in rows if r.get('x') and len(r['x']) == 105]
X = np.array([r['x'] for r in rows], dtype=np.float32)
YP = np.array([r['palm'] for r in rows], dtype=np.float32); YI = np.array([r['idx'] for r in rows], dtype=np.float32)
STRAIGHT = {'open', 'point', 'gun', 'sword', 'v', 'rock', 'three', 'four'}   # 食指伸直的手勢才學食指方向
MI = np.array([1.0 if r['pose'] in STRAIGHT else 0.0 for r in rows], dtype=np.float32)
pose = np.array([r['pose'] for r in rows]); back = np.array([abs(((r['ang']['ry'] + 180) % 360) - 180) > 90 for r in rows])
print(f'資料 {len(rows)} 筆（檔案 {len(files)} 個），食指伸直 {int(MI.sum())} 筆，手背朝鏡頭 {int(back.sum())} 筆')

idx = np.random.permutation(len(X)); nv = len(X) // 6; va, tr = idx[:nv], idx[nv:]
mean = X[tr].mean(0); std = X[tr].std(0) + 1e-4
Xn = (X - mean) / std
T = lambda v: torch.tensor(v)
xt, xv = T(Xn[tr]), T(Xn[va])
H = a.hidden
net = nn.Sequential(nn.Linear(105, H), nn.ReLU(), nn.Linear(H, H), nn.ReLU(), nn.Linear(H, 6))
opt = torch.optim.AdamW(net.parameters(), lr=2e-3, weight_decay=1e-3)
sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, a.epochs)
def cosl(z, y): return 1 - (nn.functional.normalize(z, dim=1) * y).sum(1)
def lossf(x, yp, yi, mi): z = net(x); return cosl(z[:, :3], yp).mean() + (cosl(z[:, 3:], yi) * mi).sum() / mi.sum().clamp(min=1)
def angs(x, yp, yi):
    with torch.no_grad(): z = net(x)
    ap_ = torch.rad2deg(torch.acos((nn.functional.normalize(z[:, :3], dim=1) * yp).sum(1).clamp(-1, 1))).numpy()
    ai = torch.rad2deg(torch.acos((nn.functional.normalize(z[:, 3:], dim=1) * yi).sum(1).clamp(-1, 1))).numpy()
    return ap_, ai, z.numpy()
ypt, yit, mit = T(YP[tr]), T(YI[tr]), T(MI[tr]); ypv, yiv = T(YP[va]), T(YI[va])
best, best_state = 1e9, None
for ep in range(a.epochs):
    net.train(); perm = torch.randperm(len(xt))
    for i in range(0, len(xt), 256):
        b = perm[i:i + 256]; xb = xt[b] + 0.03 * torch.randn_like(xt[b])
        opt.zero_grad(); l = lossf(xb, ypt[b], yit[b], mit[b]); l.backward(); opt.step()
    sched.step(); net.eval()
    ap_, ai, _ = angs(xv, ypv, yiv); m = MI[va] > 0
    score = np.median(ap_) + np.median(ai[m]) + 0.2 * (np.mean(ap_ > 90) + np.mean(ai[m] > 90)) * 100
    if score < best: best, best_state = score, {k: v.clone() for k, v in net.state_dict().items()}
    if ep % 50 == 0 or ep == a.epochs - 1: print(f'第 {ep} 輪：掌心 中位 {np.median(ap_):.1f}° 反掉 {np.mean(ap_ > 90):.3f}；食指 中位 {np.median(ai[m]):.1f}° 反掉 {np.mean(ai[m] > 90):.3f}')
net.load_state_dict(best_state); net.eval()
ap_, ai, z = angs(xv, ypv, yiv); m = MI[va] > 0
# 對照：直接用 MediaPipe 3D 骨架算（遊戲原本的算法：手腕、食指根、中指根、小指根的法線；食指根→指尖）
def base(xs):
    P = xs[:, 42:].reshape(-1, 21, 3)   # 3D 骨架部分（相對手腕）
    w, ip, mp, pp = P[:, 0], P[:, 5], P[:, 9], P[:, 17]
    lat = ip - pp; lat /= np.linalg.norm(lat, axis=1, keepdims=True) + 1e-9
    fwd = mp - w; fwd -= (fwd * lat).sum(1, keepdims=True) * lat; fwd /= np.linalg.norm(fwd, axis=1, keepdims=True) + 1e-9
    n = -np.cross(lat, fwd); d = P[:, 8] - P[:, 5]; d /= np.linalg.norm(d, axis=1, keepdims=True) + 1e-9
    return n, d
bn, bd = base(X[va]); A = lambda u, v: np.degrees(np.arccos(np.clip((u * v).sum(1), -1, 1)))
bpa, bia = A(bn, YP[va]), A(bd, YI[va])
lab = lambda v: np.argmax(np.concatenate([v, -v], 1), 1)
zp = z[:, :3] / np.linalg.norm(z[:, :3], axis=1, keepdims=True); zi = z[:, 3:] / np.linalg.norm(z[:, 3:], axis=1, keepdims=True)
print(f'\n驗證 {len(va)} 筆（食指伸直 {int(m.sum())}）')
print(f'掌心：模型 中位 {np.median(ap_):.1f}° 反掉(>90°) {np.mean(ap_ > 90):.3f} 主要方向對 {np.mean(lab(zp) == lab(YP[va])):.3f} ｜ 骨架直接算 中位 {np.median(bpa):.1f}° 反掉 {np.mean(bpa > 90):.3f} 主要方向對 {np.mean(lab(bn) == lab(YP[va])):.3f}')
print(f'食指：模型 中位 {np.median(ai[m]):.1f}° 反掉 {np.mean(ai[m] > 90):.3f} 主要方向對 {np.mean(lab(zi[m]) == lab(YI[va][m])):.3f} ｜ 骨架直接算 中位 {np.median(bia[m]):.1f}° 反掉 {np.mean(bia[m] > 90):.3f} 主要方向對 {np.mean(lab(bd[m]) == lab(YI[va][m])):.3f}')
dz = lambda u, v: np.mean(np.abs(u[:, 2] - v[:, 2]))
print(f'深度（z）平均誤差：掌心 模型 {dz(zp, YP[va]):.2f} 骨架 {dz(bn, YP[va]):.2f}；食指 模型 {dz(zi[m], YI[va][m]):.2f} 骨架 {dz(bd[m], YI[va][m]):.2f}')
for p in sorted(set(pose[va])):
    k = pose[va] == p; print(f'  {p:10s} {k.sum():4d} 筆  掌心中位 模型 {np.median(ap_[k]):5.1f}° 骨架 {np.median(bpa[k]):5.1f}°' + (f'   食指中位 模型 {np.median(ai[k]):5.1f}° 骨架 {np.median(bia[k]):5.1f}°' if p in STRAIGHT else ''))
L = [mm for mm in net if isinstance(mm, nn.Linear)]
model = {'ver': 1, 'feat': 105, 'mean': [round(float(v), 5) for v in mean], 'std': [round(float(v), 5) for v in std],
         'layers': [{'W': [[round(float(w), 5) for w in row] for row in mm.weight.detach().numpy()], 'b': [round(float(v), 5) for v in mm.bias.detach().numpy()]} for mm in L],
         'val': {'n': int(len(va)), 'palm_med': round(float(np.median(ap_)), 2), 'idx_med': round(float(np.median(ai[m])), 2)}, 'train_n': int(len(tr))}
json.dump(model, open(a.out, 'w'), separators=(',', ':'))
print(f'\n存到 {a.out}（{os.path.getsize(a.out) // 1024} KB）')
