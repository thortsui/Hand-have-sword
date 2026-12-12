# 第 4 批（形態測量和解剖先驗）三種方法的過程示意圖：sliding-semilandmarks、tissue-stiffness、dental-arch
#   本機系統 python（matplotlib），只讀 face_more/<key>/ 底下從 DGX 拷回來的 npz／json。
#   用法：python src/face_more_morpho_figs.py <face_more 資料夾> <網頁 img 資料夾> [key,...]
import os, sys, json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

for fp in (r"C:\Windows\Fonts\msjh.ttc", r"C:\Windows\Fonts\msjhbd.ttc"):
    if os.path.exists(fp):
        font_manager.fontManager.addfont(fp)
plt.rcParams["font.family"] = ["Microsoft JhengHei", "sans-serif"]
plt.rcParams["axes.unicode_minus"] = False

FMD, IMG = sys.argv[1], sys.argv[2]
ONLY = set(sys.argv[3].split(",")) if len(sys.argv) > 3 else None
SKIN = next((x[5:] for x in sys.argv[3:] if x.startswith("skin:")), None)
BASE = json.load(open(os.path.join(FMD, "tissue-stiffness", "batch4_baselines.json"), encoding="utf-8"))


def save(fig, key):
    p = os.path.join(IMG, key + "_proc.jpg")
    fig.savefig(p, dpi=100, pil_kwargs=dict(quality=85))
    from PIL import Image
    im = Image.open(p)
    if im.size[0] != 1500:
        im = im.resize((1500, int(im.size[1] * 1500 / im.size[0])), Image.LANCZOS); im.save(p, quality=85)
    import shutil; shutil.copy(p, os.path.join(FMD, key, key + "_proc.jpg"))
    print("存", p, im.size)


def bars(ax, rows, title, extra=None):
    """rows: [(名稱, dict(fixed_med, fixed_p90, mid_rms, surf_med, surf_p90))]"""
    keys = [("fixed_med", "固定點\n中位"), ("fixed_p90", "固定點\nP90"), ("mid_rms", "中線\nRMS"), ("surf_med", "正面深度\n中位"), ("surf_p90", "正面深度\nP90")]
    if extra: keys += extra
    n = len(rows); w = 0.8 / n
    cols = ["#b9b9b9", "#8c9fb3", "#6a8f6a", "#c59a52", "#7b6fb0", "#c0504d", "#3a7fc1"]
    for i, (nm, s) in enumerate(rows):
        vals = [s.get(k, np.nan) if s.get(k) is not None else np.nan for k, _ in keys]
        xs = np.arange(len(keys)) + (i - (n - 1) / 2) * w
        ax.bar(xs, vals, w * 0.92, label=nm, color=cols[i % len(cols)])
        for x, v in zip(xs, vals):
            if np.isfinite(v): ax.text(x, v + 0.05, "%.1f" % v, ha="center", va="bottom", fontsize=7.5, rotation=90)
    ax.set_xticks(np.arange(len(keys))); ax.set_xticklabels([l for _, l in keys], fontsize=10)
    ax.set_ylabel("mm（越低越好）"); ax.set_title(title, fontsize=12)
    ax.legend(fontsize=9, ncol=min(n, 4), loc="upper left"); ax.grid(axis="y", alpha=.3)
    ax.set_ylim(0, max(7.5, ax.get_ylim()[1]))


def baseline_rows():
    b = BASE
    return [("中性模型（不量）", b["model"]), ("點深度工具 h03", b["pointdepth"]), ("ict3dmm", b["ict3dmm"]), ("krig", b["krig"])]


def heat(ax, Z, xs, zs, title, cmap="RdBu_r", vmax=None, label="mm", pts=None):
    vmax = vmax or np.nanmax(np.abs(Z))
    vmin = -vmax if cmap in ("RdBu_r", "PuOr_r", "coolwarm") else (np.nanmin(Z) if vmax is None else 0)
    im = ax.imshow(Z, origin="lower", extent=[xs[0], xs[-1], zs[0], zs[-1]], cmap=cmap, vmin=vmin, vmax=vmax, aspect="equal")
    ax.set_title(title, fontsize=11); ax.set_xlabel("x mm（角色右 +）", fontsize=8); ax.tick_params(labelsize=7)
    plt.colorbar(im, ax=ax, fraction=0.04, pad=0.02).set_label(label, fontsize=8)
    if pts is not None: ax.scatter(pts[:, 0], pts[:, 1], s=8, c="k")
    return im


# ---------------------------------------------------------------------------------------------
def fig_tissue():
    key = "tissue-stiffness"; d = os.path.join(FMD, key)
    H = np.load(os.path.join(d, "hero_field.npz")); E = json.load(open(os.path.join(d, "eval_test_ba.json"), encoding="utf-8"))
    xs, zs = H["xs"], H["zs"]
    zc = zs[np.nanargmax(np.nan_to_num(H["trend"][:, len(xs) // 2], nan=-1e9))]
    sel = (zs > zc - 95) & (zs < zc + 70); xsel = np.abs(xs) <= 70
    cut = lambda A: A[sel][:, xsel]
    X, Z = xs[xsel], zs[sel]
    face = np.isfinite(cut(H["trend"]))
    m = lambda A: np.where(face, cut(A), np.nan)
    fig = plt.figure(figsize=(15, 10.4))
    fig.suptitle("tissue-stiffness：軟組織厚度表 → 克利金的「剛度」（組織薄＝變程長、變異小；組織厚＝局部可變）", fontsize=15)
    ax = fig.add_subplot(2, 4, 1); heat(ax, m(H["t"]), X, Z, "① 厚度表內插 t(x,z)\n（黑點＝約 30 個顱面測點）", cmap="viridis", vmax=24, label="軟組織厚 mm", pts=H["lm"][:, :2])
    ax = fig.add_subplot(2, 4, 2); heat(ax, m(H["lx"] / 15.0), X, Z, "② 變程倍率 ℓ/ℓ0＝(t/t_ref)^−0.5\n（額、鼻根長；頰、唇短）", cmap="magma", vmax=2.0, label="倍")
    ax = fig.add_subplot(2, 4, 3); heat(ax, m(H["d0"]), X, Z, "③ 均勻核（原 krig）殘差 ΔY", vmax=10)
    ax = fig.add_subplot(2, 4, 4); heat(ax, m(H["d"]), X, Z, "④ 組織核 殘差 ΔY", vmax=10)
    ax = fig.add_subplot(2, 4, 5); heat(ax, m(H["d"] - H["d0"]), X, Z, "⑤ 差＝組織核 − 均勻核", vmax=2.5)
    ax = fig.add_subplot(2, 4, 6); heat(ax, m(H["sd"]), X, Z, "⑥ 組織核的克利金標準差\n（量不到的地方多大的不確定）", cmap="magma", vmax=4.5, label="σ mm")
    ax = fig.add_subplot(2, 4, (7, 8))
    rows = baseline_rows() + [("均勻核（重跑）", E["summary_uniform"]), ("組織核（本方法）", E["summary_tissue"])]
    bars(ax, rows, "⑦ 標準答案驗收組 v01～v04（FM_CAM=ba、不做 ICP）")
    fig.tight_layout(rect=[0, 0, 1, 0.95]); save(fig, key)


def fig_dental():
    key = "dental-arch"; d = os.path.join(FMD, key)
    A = np.load(os.path.join(d, "hero_arch.npz")); E = json.load(open(os.path.join(d, "eval_test_ba.json"), encoding="utf-8"))
    yb, D, W, yb2, D2, W2 = A["p"]
    CB = 3.0314
    beta = lambda x, yb, D, W: yb + CB * D * np.clip(0.25 - (x / W) ** 2, 0, None) ** 0.8
    fig = plt.figure(figsize=(15, 10.4))
    fig.suptitle("dental-arch：牙弓形先驗（Braun β 函數）——口周水平截面跟著牙弓走，補「嘴角往後繞多少」", fontsize=15)
    ax = fig.add_subplot(2, 3, 1)
    x = np.linspace(-W / 2, W / 2, 300)
    ax.plot(x, beta(x, 0, 1, 1.0 * W) * 0 + beta(x, 0, D, W) - D, "k-", lw=2)
    ax.set_aspect("equal"); ax.set_title("① Braun β 弓：y＝3.0314·D·[(½+x/W)(½−x/W)]^0.8\n（W 弓寬、D 弓深；牙科描述牙弓用）", fontsize=10)
    ax.annotate("", xy=(W / 2, -D), xytext=(-W / 2, -D), arrowprops=dict(arrowstyle="<->")); ax.text(0, -D + 2, "W", ha="center")
    ax.annotate("", xy=(0, 0), xytext=(0, -D), arrowprops=dict(arrowstyle="<->")); ax.text(2, -D / 2, "D")
    ax.set_xlabel("x mm"); ax.set_ylabel("前後 mm")
    ax = fig.add_subplot(2, 3, 2)
    xs = A["xs"]; s = np.abs(xs) <= 45
    ax.plot(xs[s], A["krig"][s], color="#888", lw=3, label="底面（krig）口裂截面")
    xx = np.linspace(-34, 34, 200)
    ax.plot(xx, beta(xx, yb, D, W), "b--", label="擬合 β 弓（W %.0f、D %.0f）" % (W, D))
    if np.isfinite(D2): ax.plot(xx, beta(xx, yb2, D2, W2), "r-", label="新 β′ 弓（W′ %.0f、D′ %.0f）" % (W2, D2))
    ax.plot(xs[s], A["arch"][s], color="#c0504d", lw=1, alpha=.6, label="修正後截面")
    ax.set_title("② 主角：口裂（sto）那一列的水平截面", fontsize=11); ax.legend(fontsize=8); ax.set_xlabel("x mm"); ax.set_ylabel("Y（往前）mm"); ax.grid(alpha=.3)
    ax = fig.add_subplot(2, 3, 3)
    gz, gx = A["gzs"], A["gxs"]; zs_ = (gz > A["zsto"] - 40) & (gz < A["zsto"] + 40); xs_ = np.abs(gx) <= 50
    dd = A["dD"][zs_][:, xs_]; dd = np.where(np.abs(dd) < 1e-6, np.nan, dd)
    heat(ax, dd, gx[xs_], gz[zs_], "③ 主角 口周修正量 ΔY（sto ±15 mm 淡出）", vmax=max(1.0, np.nanmax(np.abs(np.nan_to_num(dd)))))
    ax = fig.add_subplot(2, 3, (4, 5))
    S = E["summary"]
    rows = baseline_rows()[:3] + [("krig（底面，重跑）", S["krig"]), ("牙弓修正（本方法）", S["arch"])]
    bars(ax, rows, "④ 標準答案驗收組 v01～v04（FM_CAM=ba、不做 ICP）：整體指標")
    ax = fig.add_subplot(2, 3, 6)
    keys = [("corner", "嘴角\n沿法線"), ("peri_med", "口周深度\n中位"), ("peri_p90", "口周深度\nP90"), ("peri_side_med", "口周側邊\n中位"), ("peri_side_p90", "口周側邊\nP90")]
    for i, (nm, s, c) in enumerate((("中性模型", S["model"], "#b9b9b9"), ("krig", S["krig"], "#c59a52"), ("牙弓修正", S["arch"], "#c0504d"))):
        v = [s[k] for k, _ in keys]; xs2 = np.arange(len(keys)) + (i - 1) * 0.27
        ax.bar(xs2, v, 0.25, label=nm, color=c)
        for a_, b_ in zip(xs2, v): ax.text(a_, b_ + 0.04, "%.2f" % b_, ha="center", fontsize=7, rotation=90)
    ax.set_xticks(range(len(keys))); ax.set_xticklabels([l for _, l in keys], fontsize=9); ax.legend(fontsize=8)
    ax.set_title("⑤ 口周單項（|x|<35、sto ±15 mm；側邊＝|x|>15）", fontsize=11); ax.set_ylabel("mm"); ax.grid(axis="y", alpha=.3)
    fig.tight_layout(rect=[0, 0, 1, 0.95]); save(fig, key)


def fig_sliding():
    key = "sliding-semilandmarks"; d = os.path.join(FMD, key)
    C = np.load(os.path.join(d, "hero_cfg.npz"), allow_pickle=True); E = json.load(open(os.path.join(d, "eval_test_ba.json"), encoding="utf-8"))
    E0 = json.load(open(os.path.join(d, "eval_test_ba_noslide.json"), encoding="utf-8"))
    Hm = np.load(os.path.join(d, "hero.npz")); V0 = C["V0"]; V = Hm["V"]
    Pt, Y, Ys, kinds = C["Pt"], C["Y"], C["Ys"], C["kinds"]
    col = dict(curve="#1f77b4", prof="#d62728", cont="#2ca02c", pt="#000000")
    lab = dict(curve="曲線半標點（眼瞼、唇、口裂、鼻底、鼻樑）", prof="側面剖面半標點", cont="臉頰輪廓半標點", pt="固定點（標點）")
    fig = plt.figure(figsize=(15, 10.6))
    fig.suptitle("sliding-semilandmarks：曲線上的點沒有固定對應 → 讓目標點沿曲線滑動，使模板→目標的 TPS 彎曲能量最小，再用 TPS 變形整顆頭", fontsize=13.5)
    face = (V0[:, 1] > 40) & (V0[:, 2] > Pt[:, 2].min() - 30)
    ax = fig.add_subplot(2, 3, 1)
    ax.scatter(V0[face, 0], V0[face, 2], s=0.3, c="#cccccc")
    for k in col:
        m = kinds == k
        if m.any(): ax.scatter(Pt[m, 0], Pt[m, 2], s=10, c=col[k], label=lab[k])
    ax.set_aspect("equal"); ax.set_title("① 模板（主角 MPFB 頭）上的標點與半標點：正面", fontsize=11); ax.legend(fontsize=7, loc="lower left")
    ax = fig.add_subplot(2, 3, 2)
    ax.scatter(V0[face, 1], V0[face, 2], s=0.3, c="#cccccc")
    for k in col:
        m = kinds == k
        if m.any(): ax.scatter(Pt[m, 1], Pt[m, 2], s=10, c=col[k])
    ax.set_aspect("equal"); ax.set_title("② 同上：側面（Y 往右＝往前）", fontsize=11)
    ax = fig.add_subplot(2, 3, 3)
    m = kinds != "pt"
    zc = np.median(Pt[kinds == "curve", 2])
    sel = m & (np.abs(Pt[:, 0]) < 40)
    ax.scatter(Y[sel, 0], Y[sel, 2], s=12, facecolors="none", edgecolors="#888", label="滑動前（三角化的位置）")
    ax.scatter(Ys[sel, 0], Ys[sel, 2], s=10, c="#d62728", label="滑動後（彎曲能量最小）")
    for a_, b_ in zip(Y[sel], Ys[sel]): ax.plot([a_[0], b_[0]], [a_[2], b_[2]], "-", c="#d62728", lw=0.8)
    ax.set_aspect("equal"); ax.legend(fontsize=8, loc="lower left"); ax.set_title("③ 主角：目標半標點沿曲線滑動（正面，|x|<40）\n滑動量 中位 %.1f／P90 %.1f mm" % (
        np.median(np.linalg.norm(Ys - Y, axis=1)[m]), np.quantile(np.linalg.norm(Ys - Y, axis=1)[m], .9)), fontsize=10.5)
    ax = fig.add_subplot(2, 3, 4)
    dd = V[:, 1] - V0[:, 1]
    f2 = face & (V0[:, 1] > 60)
    sc = ax.scatter(V0[f2, 0], V0[f2, 2], s=1.2, c=dd[f2], cmap="RdBu_r", vmin=-8, vmax=8)
    ax.set_aspect("equal"); plt.colorbar(sc, ax=ax, fraction=0.04).set_label("前後位移 ΔY mm", fontsize=8)
    ax.set_title("④ 主角：TPS 變形後的前後位移（臉外圍淡出）", fontsize=11)
    ax = fig.add_subplot(2, 3, (5, 6))
    rows = baseline_rows() + [("不滑動（對照）", E0["summary"]), ("滑動半標點＋TPS（本方法）", E["summary"])]
    bars(ax, rows, "⑤ 標準答案驗收組 v01～v04（FM_CAM=ba、不做 ICP）")
    fig.tight_layout(rect=[0, 0, 1, 0.95]); save(fig, key)




# ---------------------------------------------------------------------------------------------
# 貼膚色三視角拼圖（算圖：src/face_skin_render.py，Blender；這裡只拼圖）
#   用法：python src/face_more_morpho_figs.py <face_more> <img> skin:<算圖資料夾>
# ---------------------------------------------------------------------------------------------
def fig_skin(src):
    from PIL import Image, ImageDraw, ImageFont
    f = ImageFont.truetype(r"C:\Windows\Fonts\msjh.ttc", 22)
    sub = {"sliding-semilandmarks": "滑動半標點＋TPS（主角 MPFB 頭，統一膚色）", "tissue-stiffness": "軟組織厚度核 krig（主角頭，統一膚色）",
           "dental-arch": "牙弓先驗修口周（主角頭，統一膚色）"}
    for key in sub:
        S = 500; W = Image.new("RGB", (S * 3, S), (186, 186, 188)); d = ImageDraw.Draw(W)
        for j, (v, lab) in enumerate((("front", "正面"), ("q34", "3/4"), ("side", "側面"))):
            p = os.path.join(src, "%s__a__%s.png" % (key, v))
            if not os.path.exists(p): print("缺", p); continue
            im = Image.open(p).convert("RGBA").resize((S, S), Image.LANCZOS)
            b = Image.new("RGB", (S, S), (186, 186, 188)); b.paste(im, mask=im.split()[3]); W.paste(b, (j * S, 0))
            d.text((j * S + 12, 10), lab, fill=(40, 40, 40), font=f)
        d.text((12, S - 36), sub[key], fill=(20, 20, 20), font=f)
        out = os.path.join(IMG, key + "_skin.jpg"); W.save(out, quality=85)
        import shutil; shutil.copy(out, os.path.join(FMD, key, key + "_skin.jpg")); print("存", out, W.size)


if SKIN:
    fig_skin(SKIN)
else:
    for k, f in (("tissue-stiffness", fig_tissue), ("dental-arch", fig_dental), ("sliding-semilandmarks", fig_sliding)):
        if ONLY is None or k in ONLY:
            f()
