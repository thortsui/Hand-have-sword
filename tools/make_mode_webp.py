# 2026-12-20 其他模式滾輪的示意動圖：tests/record-mode-gifs.js 錄的畫面 → 動畫 WebP（assets/ui/modes/<按鈕id>.webp）
#   照遊戲時間挑成每秒 FPS 格（錄的時候畫面不一定等速），縮到 480×360，無限循環；超過 300 KB 就降畫質再試
# 用法：python3 tools/make_mode_webp.py <錄影資料夾（裡面每個模式一個子資料夾＋times.json）> <輸出資料夾> [ids] [秒數起,迄]
import json, os, sys
from PIL import Image

src, out = sys.argv[1], sys.argv[2]
ids = sys.argv[3].split(',') if len(sys.argv) > 3 and sys.argv[3] else sorted(os.listdir(src))
rng = [float(x) for x in sys.argv[4].split(',')] if len(sys.argv) > 4 else [0.1, 4.1]
FPS, W, H, LIMIT = 12, 480, 360, 300 * 1024
os.makedirs(out, exist_ok=True)
for mid in ids:
    d = os.path.join(src, mid)
    times = json.load(open(os.path.join(d, 'times.json')))
    fr = sorted(f for f in os.listdir(d) if f.endswith('.jpg'))
    picks, t = [], rng[0]
    while t <= min(rng[1], times[-1]) + 1e-6:
        j = min(range(len(times)), key=lambda i: abs(times[i] - t))
        picks.append(j); t += 1 / FPS
    imgs = [Image.open(os.path.join(d, fr[j])).convert('RGB').resize((W, H), Image.LANCZOS) for j in picks]
    dst = os.path.join(out, mid + '.webp')
    for q in (70, 60, 50, 42, 35, 28):
        imgs[0].save(dst, save_all=True, append_images=imgs[1:], duration=round(1000 / FPS), loop=0, quality=q, method=6)
        if os.path.getsize(dst) <= LIMIT:
            break
    print(mid, 'frames', len(imgs), 'uniq', len(set(picks)), 'q', q, 'KB', round(os.path.getsize(dst) / 1024))
