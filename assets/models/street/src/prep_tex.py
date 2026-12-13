# 商店街貼圖前處理（一般 python＋numpy＋PIL 執行，不用 Blender）：
#   python prep_tex.py
# 1. 照片貼圖：從 story-souls/tex 讀 <名>_col_n.jpg（已正規化亮度）、_nor.jpg、_orm.jpg，
#    輸出 street/src/tex（高：顏色 1024、法線 512、ORM 512）與 street/src/tex512（中：顏色 512、法線 256、ORM 128）。
# 2. 程式產生的貼圖（2026-12-14 場景寫實修正，使用者規則「建築物與地板的材質不要共用同一張貼圖」）：
#    石板路方石 setts、人行道石板 flags、路緣花崗岩 granite、城牆大方石 citywall、門框／壓頂加工砂岩 ashlar、
#    窗台石灰岩 limestone、台階條石 stepstone、陶土魚鱗瓦 claytile、烤窯燻黑磚 ovenbrick、
#    門窗板木紋 grain_door、家具木紋 grain_furn、圓木牆 grain_log（都沒有畫板縫：板縫改用幾何）、
#    葉簇卡片 leafcard（RGBA PNG）、鉛條菱格玻璃 leaded。
#    全部用週期性（FFT）雜訊＋週期性排磚，保證左右上下可以平鋪（scene_realism 規則 R09）。
# 3. 背景淡化（只動貼圖本身的「髒、花」，整體淡化交給執行期著色器，避免淡兩次）：
#    stonewall 飽和 0.7→0.45、對比 ×0.6；dirt 飽和 0.8→0.5、對比 ×0.6；程式產生的地面貼圖一開始就做低對比
#    （石塊間明暗差 ±6～8%，舊 cobble 照片 L* 標準差 17.5）。數字來源：docs/experiments/scene_review/stone.md 第 2.3 節。
import os
import numpy as np
from PIL import Image, ImageEnhance, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.abspath(os.path.join(HERE, '..', '..', 'story-souls', 'tex'))
OUT = {1024: os.path.join(HERE, 'tex'), 512: os.path.join(HERE, 'tex512')}
NAMES = 'stonewall plaster darkwood plank slate brick iron brass linen bark leaves dirt'.split()   # cobble 照片不再用（換成 setts／flags）
SIZE = {1024: dict(col=1024, nor=512, orm=512), 512: dict(col=512, nor=192, orm=96)}     # 中：法線 192（檔案預算 5 MiB）
PSIZE = {1024: dict(col=512, nor=512, orm=128), 512: dict(col=256, nor=128, orm=64)}      # 程式產生的貼圖
SAT = dict(brick=0.85, brass=0.9, leaves=0.6, dirt=0.5, bark=0.8, darkwood=0.9, stonewall=0.45)
CON = dict(stonewall=0.6, dirt=0.6)                                                          # 對比（背景不要太花）


def save(im, d, name, q):
    if name.endswith('.png'):
        im.save(os.path.join(d, name), optimize=True)
    else:
        im.save(os.path.join(d, name), quality=q, optimize=True)


# ───────────────────────── 週期性雜訊 ─────────────────────────
def pnoise(n, beta=2.0, seed=0, aniso=(1.0, 1.0)):
    """週期性 1/f^beta 雜訊（FFT），值域約 −1～1；aniso＝(x, y) 方向頻率縮放（木紋：y 方向拉長＝aniso[1] 小）"""
    r = np.random.default_rng(seed)
    w = r.standard_normal((n, n))
    fy = np.fft.fftfreq(n)[:, None] * aniso[1]
    fx = np.fft.fftfreq(n)[None, :] * aniso[0]
    f = np.sqrt(fx * fx + fy * fy)
    f[0, 0] = 1
    F = np.fft.fft2(w) / f ** (beta / 2)
    F[0, 0] = 0
    z = np.real(np.fft.ifft2(F))
    return z / (np.abs(z).max() + 1e-9)


def normal_from_h(h, k):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / 2
    dv = (np.roll(h, 1, 0) - np.roll(h, -1, 0)) / 2        # 列 −1 在上＝V 增加
    n = np.stack([-k * dx, -k * dv, np.ones_like(h)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return Image.fromarray(((n * 0.5 + 0.5) * 255).clip(0, 255).astype(np.uint8))


def to_img(a):
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))


# ───────────────────────── 排磚（週期性） ─────────────────────────
def blocks(n, rows, widths, seed, joint=0.01, bevel=0.02, stagger=True):
    """回傳 (block_id, 到邊距離（貼圖單位）, row_id)。rows：每列高（加總＝1）；widths：(最小, 最大) 塊寬（貼圖單位）"""
    r = np.random.default_rng(seed)
    ys = np.concatenate([[0.0], np.cumsum(np.asarray(rows, float))])
    ys /= ys[-1]
    yy = (np.arange(n) + 0.5) / n
    xx = (np.arange(n) + 0.5) / n
    bid = np.zeros((n, n), np.int32)
    dist = np.zeros((n, n))
    rid = np.zeros((n, n), np.int32)
    nb = 0
    for k in range(len(ys) - 1):
        y0, y1 = ys[k], ys[k + 1]
        sel = (yy >= y0) & (yy < y1)
        cuts = []
        x = r.uniform(0, 1)
        start = x
        while True:
            w = r.uniform(*widths)
            if x + w >= start + 1 - widths[0] * 0.6:
                break
            x += w
            cuts.append(x % 1)
        cuts.append(start % 1)
        cuts = np.sort(np.array(cuts))
        ext = np.concatenate([cuts - 1, cuts, cuts + 1])
        j = np.searchsorted(ext, xx) - 1
        left = ext[j]; right = ext[j + 1]
        dx = np.minimum(xx - left, right - xx)
        idx = (j % len(cuts)) + nb
        nb += len(cuts)
        dy = np.minimum(yy[sel] - y0, y1 - yy[sel])
        bid[sel] = idx[None, :]
        dist[sel] = np.minimum(dx[None, :], dy[:, None])
        rid[sel] = k
    return bid, dist, rid, nb


def masonry(n, rows, widths, seed, base, var, mortar, joint, bevel, noise=0.05, speck=0.0, tool=0.0, hk=3.0, dome=0.5):
    bid, dist, rid, nb = blocks(n, rows, widths, seed)
    r = np.random.default_rng(seed + 1)
    bv = r.uniform(-var, var, nb + 1)
    hue = r.uniform(-var * 0.4, var * 0.4, (nb + 1, 3))
    fine = pnoise(n, 1.2, seed + 2)
    mid = pnoise(n, 2.2, seed + 3)
    col = np.array(base)[None, None, :] * (1 + bv[bid][..., None] + hue[bid]) * (1 + noise * (0.6 * fine + 0.4 * mid))[..., None]
    if speck:
        s = r.random((n, n))
        col *= (1 - speck * (s > 0.985))[..., None]
        col *= (1 + speck * 0.5 * (s < 0.01))[..., None]
    if tool:          # 鑿痕（細平行線）
        yy = np.arange(n)[:, None] / n
        col *= (1 - tool * (0.5 + 0.5 * np.sin(yy * 2 * np.pi * 90 + 3 * fine)))[..., None] * np.ones((1, n, 1))
    jm = dist < joint
    col[jm] = np.array(mortar) * (1 + 0.05 * fine[jm])[:, None]
    h = np.clip((dist - joint) / max(1e-6, bevel), 0, 1) ** dome * (1 + 0.15 * mid) + 0.05 * fine
    h[jm] = 0
    return col, h


def grain(n, seed, base, var=0.12, streak=0.18, checks=0.0):
    """木紋（沿 V 方向），沒有板縫"""
    g1 = pnoise(n, 2.0, seed, aniso=(1.0, 16.0))     # y 方向（V＝木紋）頻率壓低 → 紋路沿 V 拉長
    g2 = pnoise(n, 1.4, seed + 1, aniso=(1.0, 6.0))
    lo = pnoise(n, 2.6, seed + 2)
    t = 0.5 + 0.5 * np.sin(g1 * 9.0 + lo * 2.0)
    col = np.array(base)[None, None, :] * (1 - streak * t[..., None] + var * 0.5 * g2[..., None] + 0.06 * lo[..., None])
    h = 0.5 * t + 0.2 * g2
    if checks:
        r = np.random.default_rng(seed + 9)
        for _ in range(int(6 * checks)):
            x = r.integers(0, n); y0 = r.integers(0, n); L = r.integers(n // 8, n // 3)
            ys = (y0 + np.arange(L)) % n
            col[ys, x] *= 0.55; col[ys, (x + 1) % n] *= 0.75
            h[ys, x] -= 0.6
    return col, h


def leafcard(n, seed):
    """2×2 圖集：每格一枝小枝，上面 9～14 片 6～9 cm 的葉（格子邊長＝卡片 0.3～0.45 m）。秋天黃綠。"""
    r = np.random.default_rng(seed)
    im = Image.new('RGBA', (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pal = [(118, 140, 52), (142, 150, 58), (98, 122, 44), (170, 160, 60), (186, 140, 50), (128, 112, 40)]
    h = n // 2
    for qx in range(2):
        for qy in range(2):
            ox, oy = qx * h, qy * h
            # 小枝
            x0, y0 = ox + h * 0.5 + r.uniform(-0.1, 0.1) * h, oy + h * 0.97
            x1, y1 = ox + h * 0.5 + r.uniform(-0.25, 0.25) * h, oy + h * 0.12
            d.line([(x0, y0), (x1, y1)], fill=(80, 60, 40, 255), width=max(2, n // 256))
            for k in range(r.integers(18, 27)):
                t = r.uniform(0.15, 1.0)
                px, py = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
                a = r.uniform(-2.4, 2.4) - np.pi / 2
                L = h * r.uniform(0.2, 0.3); W2 = L * r.uniform(0.3, 0.42)
                cx, cy = px + np.cos(a) * L * 0.55, py + np.sin(a) * L * 0.55
                ca, sa = np.cos(a), np.sin(a)
                pts = []
                for s in np.linspace(0, 2 * np.pi, 18, endpoint=False):
                    lx, ly = np.cos(s) * L / 2, np.sin(s) * W2 / 2 * (1 - 0.3 * np.cos(s))
                    pts.append((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca))
                c = pal[r.integers(0, len(pal))]
                f = r.uniform(0.85, 1.12)
                cc = tuple(int(min(255, v * f)) for v in c) + (255,)
                d.polygon(pts, fill=cc)
                d.line([(px, py), (cx + np.cos(a) * L / 2, cy + np.sin(a) * L / 2)], fill=tuple(int(v * 0.75) for v in c) + (255,), width=1)
    # 內緣稍暗（假遮蔽），alpha 保持二值
    return im


def leaded(n):
    """鉛條菱格玻璃（灰藍玻璃反射天空＋深色鉛條），菱形對角 0.5 張（tile 0.3 m → 15 cm）"""
    yy, xx = np.mgrid[0:n, 0:n] / n
    u = (xx + yy) * 2; v = (xx - yy) * 2
    du = np.abs(u - np.round(u)); dv = np.abs(v - np.round(v))
    lead = np.minimum(du, dv) < 0.035
    g = pnoise(n, 2.4, 77)
    col = np.stack([0.50 + 0.05 * g, 0.57 + 0.05 * g, 0.62 + 0.04 * g], -1) * (1 - 0.18 * yy[..., None])
    col[lead] = (0.14, 0.14, 0.15)
    return col


# ───────────────────────── 產生 ─────────────────────────
def gen_proc():
    S = 1024
    P = {}
    # 石板路小方石（Kleinpflaster）：tile 1.0 m、8 列（12.5 cm）、塊寬 10～16 cm、縫 1.2 cm；低對比
    P['setts'] = masonry(S, [1] * 8, (0.10, 0.16), 11, (0.62, 0.60, 0.57), 0.07, (0.47, 0.45, 0.42), 0.006, 0.02, noise=0.05, speck=0.15)
    # 人行道石板：tile 1.5 m、3 列（40～60 cm）、塊寬 0.23～0.47（35～70 cm）、縫 6 mm；砂岩
    P['flags'] = masonry(S, [0.36, 0.3, 0.34], (0.23, 0.47), 12, (0.74, 0.71, 0.65), 0.06, (0.55, 0.52, 0.47), 0.002, 0.01, noise=0.06)
    # 路緣花崗岩（塊由幾何分，貼圖不畫縫）：灰色椒鹽
    g = pnoise(S, 0.8, 13); g2 = pnoise(S, 2.0, 14)
    col = np.array((0.62, 0.62, 0.63))[None, None] * (1 + 0.06 * g[..., None] + 0.05 * g2[..., None])
    rr = np.random.default_rng(15).random((S, S)); col *= (1 - 0.35 * (rr > 0.97))[..., None]
    P['granite'] = (col, 0.3 * g + 0.2 * g2)
    # 城牆大方石：tile 2.4、7 列（34 cm）、塊寬 0.2～0.38（48～90 cm）、灰
    P['citywall'] = masonry(S, [1] * 7, (0.2, 0.38), 16, (0.60, 0.60, 0.62), 0.08, (0.48, 0.47, 0.46), 0.006, 0.03, noise=0.07, dome=0.35)
    # 加工砂岩（門框、過樑、壓頂、轉角石）：tile 1.2、3 列（40 cm）、一列一塊、細鑿痕
    P['ashlar'] = masonry(S, [1] * 3, (0.9, 1.0), 17, (0.80, 0.74, 0.64), 0.05, (0.62, 0.57, 0.49), 0.004, 0.012, noise=0.05, tool=0.04)
    # 窗台石灰岩：平滑、淡、無縫
    g = pnoise(S, 1.8, 18)
    P['limestone'] = (np.array((0.86, 0.84, 0.78))[None, None] * (1 + 0.05 * g[..., None]), 0.2 * g)
    # 台階條石：灰藍砂岩、無縫（塊由幾何分）、踏面中間走亮
    g = pnoise(S, 1.5, 19); g2 = pnoise(S, 2.4, 20)
    P['stepstone'] = (np.array((0.66, 0.67, 0.66))[None, None] * (1 + 0.06 * g[..., None] + 0.05 * g2[..., None]), 0.3 * g)
    # 陶土魚鱗瓦（Biberschwanz）：tile 0.75 → 4 片（18.75 cm）× 5 列（15 cm 外露），每列錯半片、下緣圓弧陰影
    yy, xx = np.mgrid[0:S, 0:S] / S
    row = np.floor(yy * 5).astype(int)
    xs = (xx * 4 + 0.5 * (row % 2)) % 1
    ty = (yy * 5) % 1                      # 0＝列上緣、1＝下緣
    yedge = 1 - 0.28 * (1 - np.sqrt(np.clip(1 - ((xs - 0.5) * 2) ** 2, 0, 1)))     # 下緣圓弧（兩角往上收）
    edge = (ty > yedge) | (np.minimum(xs, 1 - xs) < 0.01)
    tid = row * 8 + np.floor(xx * 4 + 0.5 * (row % 2)).astype(int)
    rv = np.random.default_rng(21).uniform(-0.09, 0.09, 64)
    g = pnoise(S, 1.6, 22)
    col = np.array((0.74, 0.38, 0.26))[None, None] * (1 + rv[tid % 64][..., None] + 0.05 * g[..., None]) * (1 - 0.25 * ty[..., None] ** 3)
    col[edge] *= 0.55
    P['claytile'] = (col, ty * 0.6 - edge * 0.5 + 0.1 * g)
    # 木紋（門窗板、家具、圓木牆）：沒有板縫
    P['grain_door'] = grain(S, 31, (0.74, 0.62, 0.48), streak=0.16)
    P['grain_furn'] = grain(S, 32, (0.80, 0.66, 0.48), streak=0.2)
    P['grain_log'] = grain(S, 33, (0.66, 0.52, 0.38), streak=0.22, checks=1.0)
    # 烤窯燻黑磚：拿磚照片改色＋燻黑斑塊（看得出跟煙囪磚是不同材料）
    b = np.asarray(Image.open(os.path.join(SRC, 'brick_col_n.jpg')).convert('RGB').resize((S, S)), float) / 255
    sm = 0.5 + 0.5 * pnoise(S, 3.0, 34)
    b = b * np.array((0.86, 0.72, 0.62)) * (1 - 0.45 * sm[..., None])
    hb = np.asarray(Image.open(os.path.join(SRC, 'brick_nor.jpg')).convert('RGB').resize((S, S)), float)
    P['ovenbrick'] = (b, None, hb)
    return P


def main():
    for d in OUT.values():
        os.makedirs(d, exist_ok=True)
    for n in NAMES:
        for suf in ('col', 'nor', 'orm'):
            p = os.path.join(SRC, f'{n}_{suf}_n.jpg' if suf == 'col' else f'{n}_{suf}.jpg')
            im = Image.open(p).convert('RGB')
            if suf == 'col':
                im = ImageEnhance.Color(im).enhance(SAT.get(n, 0.7))
                if n in CON:
                    im = ImageEnhance.Contrast(im).enhance(CON[n])
            for size, d in OUT.items():
                q = 75 if size == 1024 else (66 if suf == 'col' else 72)
                s = SIZE[size][suf]
                im2 = im.resize((s, s), Image.LANCZOS) if im.size[0] != s else im
                save(im2, d, f'{n}_{suf}.jpg', q)
    P = gen_proc()
    for name, v in P.items():
        col, h = v[0], v[1]
        nim = normal_from_h(h, 6.0) if h is not None else Image.fromarray(v[2].astype(np.uint8))
        rough = 0.82 if not name.startswith('grain') else 0.7
        cim = to_img(col)
        for size, d in OUT.items():
            ps = PSIZE[size]
            save(cim.resize((ps['col'],) * 2, Image.LANCZOS), d, f'{name}_col.jpg', 78 if size == 1024 else 70)
            save(nim.resize((ps['nor'],) * 2, Image.LANCZOS), d, f'{name}_nor.jpg', 75)
            orm = Image.new('RGB', (ps['orm'],) * 2, (255, int(rough * 255), 0))
            save(orm, d, f'{name}_orm.jpg', 80)
    lc = leafcard(1024, 41)
    lead = to_img(leaded(512))
    for size, d in OUT.items():
        s = 512 if size == 1024 else 256
        lc.resize((s, s), Image.LANCZOS).save(os.path.join(d, 'leafcard_col.png'), optimize=True)
        save(lead.resize((s // 2, s // 2), Image.LANCZOS), d, 'leaded_col.jpg', 80)
    for d in OUT.values():      # 舊 cobble 照片不再使用
        for suf in ('col', 'nor', 'orm'):
            p = os.path.join(d, f'cobble_{suf}.jpg')
            if os.path.exists(p):
                os.remove(p)
    tot = {s: sum(os.path.getsize(os.path.join(d, f)) for f in os.listdir(d)) for s, d in OUT.items()}
    print('貼圖總大小 KB', {k: v // 1024 for k, v in tot.items()})


if __name__ == '__main__':
    main()
