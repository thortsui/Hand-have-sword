# 主角臉「更多建模方法」網頁用圖（本機 python：PIL＋matplotlib，只做投影與畫圖，不做重計算）
#   python -X utf8 src/face_more_figs.py skin <算圖資料夾> <網頁 img 資料夾>     → <key>_skin.jpg（主角三視角貼膚色）
#   python -X utf8 src/face_more_figs.py proc <網頁 img 資料夾>                   → <key>_proc.jpg（過程示意）
#   資料：assets/models/chars/face_more/<key>/（從 DGX 拉回）
import os, sys, json, math
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.stdout.reconfigure(encoding="utf-8")
SRC = os.path.dirname(os.path.abspath(__file__))
CHARS = os.path.dirname(SRC)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(CHARS)))
FMD = os.path.join(CHARS, "face_more")
PH = os.path.join(ROOT, "assets", "concept", "characters-v5", "photo")
PHOTO = dict(front="01-hero-photo-front.jpg", q34L="01-hero-photo-34L.jpg", q34R="01-hero-photo-34R.jpg", side="01-hero-photo-sideR.jpg")
VIEWS = ("front", "q34L", "q34R", "side")
VLAB = dict(front="正面", q34L="3/4 左", q34R="3/4 右", side="側面")
NAMES = dict(hull="多視角剪影雕刻（visual hull）", ict3dmm="ICT 3DMM 特徵點＋剪影擬合", krig="地形式內插：趨勢面＋殘差克利金")
BGC = (186, 186, 188)
C0 = np.array([0.0, 140.0, 1560.0])


def font(n):
    for f in (r"C:\Windows\Fonts\msjhbd.ttc", r"C:\Windows\Fonts\msjh.ttc"):
        if os.path.exists(f): return ImageFont.truetype(f, n)
    return ImageFont.load_default()


def mpl():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Microsoft JhengHei", "sans-serif"]
    plt.rcParams["axes.unicode_minus"] = False
    return plt


def cam(j):
    return dict(R=np.array(j["R"], float), s=float(j["s_px_per_mm"]), t=np.array(j["t"], float))


def project(c, X):
    X = np.atleast_2d(X)
    return c["s"] * ((X - C0) @ c["R"].T)[:, :2] + c["t"]


def hero_cams():
    J = json.load(open(os.path.join(CHARS, "face_pointdepth", "out", "r02", "cameras.json"), encoding="utf-8"))
    return {v: cam(J[v]) for v in VIEWS}


def photos():
    return {v: Image.open(os.path.join(PH, f)).convert("RGB") for v, f in PHOTO.items()}


def save_jpg(fig_or_img, path, width=1500):
    if not isinstance(fig_or_img, Image.Image):
        import io
        buf = io.BytesIO(); fig_or_img.savefig(buf, dpi=100, facecolor="white"); buf.seek(0)
        im = Image.open(buf).convert("RGB")
    else:
        im = fig_or_img
    if im.size[0] != width:
        im = im.resize((width, int(im.size[1] * width / im.size[0])), Image.LANCZOS)
    im.save(path, quality=85)
    print("存", path, im.size)


# ---------------------------------------------------------------------------------------------
# 貼膚色三視角
# ---------------------------------------------------------------------------------------------
def skin(src, dst):
    os.makedirs(dst, exist_ok=True)
    f22, f18 = font(24), font(20)
    for key in NAMES:
        rows = sorted({os.path.basename(p).split("__")[1] for p in os.listdir(src) if p.startswith(key + "__") and p.endswith("__front.png")})
        if not rows:
            print("缺算圖", key); continue
        S = 500
        W = Image.new("RGB", (S * 3, S * len(rows)), BGC); d = ImageDraw.Draw(W)
        for i, r in enumerate(rows):
            for j, v in enumerate(("front", "q34", "side")):
                im = Image.open(os.path.join(src, "%s__%s__%s.png" % (key, r, v))).convert("RGBA").resize((S, S), Image.LANCZOS)
                b = Image.new("RGB", (S, S), BGC); b.paste(im, mask=im.split()[3]); W.paste(b, (j * S, i * S))
                d.text((j * S + 12, i * S + 10), ("正面", "3/4", "側面")[j], fill=(40, 40, 40), font=f18)
            d.text((12, i * S + S - 40), NAMES[key] + "（主角，統一膚色）", fill=(20, 20, 20), font=f22)
        save_jpg(W, os.path.join(dst, key + "_skin.jpg"))


# ---------------------------------------------------------------------------------------------
# 過程示意
# ---------------------------------------------------------------------------------------------
def crop_box(c):
    """主角頭部在照片的裁切框（瞳孔附近 ±120 mm）"""
    P = np.array([[0, 140, 1597.5]])
    q = project(c, P)[0]; r = 125 * c["s"]
    return (int(q[0] - r), int(q[1] - r * 0.95), int(q[0] + r), int(q[1] + r * 1.05))


def eval_line(key):
    p = os.path.join(FMD, key, "eval_summary.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None


def proc_hull(dst):
    plt = mpl()
    D = np.load(os.path.join(FMD, "hull", "hero_masks.npz"))
    ph = photos(); cams = hero_cams()
    fig = plt.figure(figsize=(15, 10.2))
    for i, v in enumerate(VIEWS):
        ax = fig.add_axes([0.005 + i * 0.25, 0.5, 0.24, 0.42])
        im = np.asarray(ph[v]).astype(float) / 255
        m = D[v]
        ov = im.copy(); ov[~m] = ov[~m] * 0.35 + np.array([0.15, 0.25, 0.55]) * 0.65
        bx = crop_box(cams[v])
        ax.imshow(ov[max(bx[1], 0):bx[3], max(bx[0], 0):bx[2]]); ax.contour(m[max(bx[1], 0):bx[3], max(bx[0], 0):bx[2]], [0.5], colors="red", linewidths=1.2)
        ax.set_title("① %s：剪影（藍＝背景）" % VLAB[v], fontsize=13); ax.axis("off")
    S = np.load(os.path.join(FMD, "hull", "fig_slices.npz"))
    for i, (nm, lab) in enumerate((("eye", "眼睛高"), ("nose", "鼻子高"), ("mouth", "嘴巴高"))):
        ax = fig.add_axes([0.04 + i * 0.25, 0.05, 0.21, 0.38])
        occ = S[nm + "_occ"]; xs = S[nm + "_xs"]; ys = S[nm + "_ys"]; sec = S[nm + "_sec"]
        ax.imshow(occ.T[::-1] if False else occ, extent=[xs[0], xs[-1], ys[0], ys[-1]], origin="lower", cmap="Greys", alpha=0.35, vmin=0, vmax=1.4)
        ax.contour(xs, ys, occ.astype(float), [0.5], colors="tab:blue", linewidths=2)
        ax.scatter(sec[:, 0], sec[:, 1], s=0.6, c="tab:red")
        ax.set_xlim(-100, 100); ax.set_ylim(-60, 220); ax.set_aspect("equal")
        ax.set_title("② 水平切面（%s，標準答案 t01）\n藍框＝4 張剪影交集　紅＝真的臉" % lab, fontsize=12)
        ax.set_xlabel("X（mm，角色右＋）"); ax.set_ylabel("Y（mm，臉朝前＋）")
    ax = fig.add_axes([0.78, 0.05, 0.21, 0.38]); ax.axis("off")
    ax.text(0, 1, "③ 結論（標準答案 ICT 12 顆頭）", fontsize=14, weight="bold", va="top")
    ev = eval_line("hull")
    if ev: ax.text(0, 0.88, ev["text"], fontsize=11.5, va="top", wrap=True)
    fig.suptitle("方法 hull：多視角剪影雕刻 —— 只用 4 張照片的剪影，體素投影到每張照片，落在任一張剪影外就挖掉", fontsize=15)
    save_jpg(fig, os.path.join(dst, "hull_proc.jpg"))


def proc_ict(dst):
    plt = mpl()
    D = np.load(os.path.join(FMD, "ict3dmm", "hero.npz"))
    V, T, TP = D["V"].astype(float), D["T"], D["TP"]
    J = json.load(open(os.path.join(FMD, "ict3dmm", "hero_fit.json"), encoding="utf-8"))
    cams = {v: cam(c) for v, c in J["cams"].items()}
    lm = np.array(J["lm"]); L = json.load(open(os.path.join(CHARS, "face_pointdepth", "labels.json"), encoding="utf-8"))
    ph = photos()
    skin = np.unique(T[(TP == "face") | (TP == "head")])
    fig = plt.figure(figsize=(15, 9.4))
    for i, v in enumerate(VIEWS):
        ax = fig.add_axes([0.005 + i * 0.25, 0.36, 0.24, 0.56])
        c = cams[v]; bx = crop_box(c)
        im = np.asarray(ph[v])
        ax.imshow(im[max(bx[1], 0):bx[3], max(bx[0], 0):bx[2]], extent=[max(bx[0], 0), bx[2], bx[3], max(bx[1], 0)])
        uv = project(c, V[skin][::3])
        ax.scatter(uv[:, 0], uv[:, 1], s=0.15, c="cyan", alpha=0.25)
        for n, p in L["points"].items():
            o = p["obs"].get(v)
            if o is None: continue
            vid = None
            if n in J["lmk"]: vid = [lm[J["lmk"][n]]]
            elif n in J["earv"]: vid = [J["earv"][n]]
            elif n == "sto": vid = [lm[62], lm[66]]
            if vid is None: continue
            q = project(c, V[vid].mean(0))[0]
            ax.plot([o[0], q[0]], [o[1], q[1]], "-", c="yellow", lw=1)
            ax.plot(o[0], o[1], "o", ms=4, mfc="none", mec="red", mew=1.3); ax.plot(q[0], q[1], "+", ms=6, c="lime", mew=1.5)
        ax.set_xlim(bx[0], bx[2]); ax.set_ylim(bx[3], bx[1]); ax.axis("off")
        ax.set_title(VLAB[v], fontsize=13)
    ax = fig.add_axes([0.05, 0.06, 0.4, 0.24])
    w = np.array(J["w"]); ax.bar(np.arange(len(w)), w, color=np.where(np.abs(w) > 2, "tab:red", "tab:blue"))
    ax.axhline(0, c="k", lw=0.8); ax.set_title("主角擬合出的 100 個 ICT 身分係數（先驗 N(0,1)；紅＝|w|>2）", fontsize=12)
    ax.set_xlabel("身分模態編號")
    ax = fig.add_axes([0.49, 0.04, 0.5, 0.26]); ax.axis("off")
    ax.text(0, 1, "上排：擬合網格投影（青點）、照片標點（紅圈）→ 擬合後的對應點（綠＋），黃線＝殘差\n"
            "做法：最小化 Σ(特徵點重投影/σ)² ＋ Σ(每列剪影差/σ)² ＋ Σw²，相機一起微調；純數學擬合、不用神經網路", fontsize=11.5, va="top")
    ev = eval_line("ict3dmm")
    if ev: ax.text(0, 0.78, ev["text"], fontsize=11, va="top")
    fig.suptitle("方法 ict3dmm：ICT-FaceKit 參數化人臉（MIT）用特徵點＋剪影擬合身分係數", fontsize=15)
    save_jpg(fig, os.path.join(dst, "ict3dmm_proc.jpg"))


def proc_krig(dst):
    plt = mpl()
    D = np.load(os.path.join(FMD, "krig", "hero_field.npz"))
    S = np.load(os.path.join(FMD, "krig", "hero_stations.npy"))
    xs, zs, d, sd, tr = D["xs"], D["zs"], D["d"], D["sd"], D["trend"]
    zp = 1597.5
    fig = plt.figure(figsize=(16.5, 7.2))
    ext = [xs[0], xs[-1], zs[0] - zp, zs[-1] - zp]
    ax = fig.add_axes([0.03, 0.16, 0.22, 0.72])
    ax.imshow(tr, origin="lower", extent=ext, cmap="terrain"); ax.contour(xs, zs - zp, tr, levels=np.arange(60, 200, 5), colors="k", linewidths=0.4)
    ax.set_title("① 趨勢面＝正式主角的正面深度\n（等高線 5 mm）", fontsize=12); ax.set_xlabel("X mm"); ax.set_ylabel("Z（相對瞳孔）mm")
    ax.set_xlim(-80, 80); ax.set_ylim(-140, 60)
    ax = fig.add_axes([0.275, 0.16, 0.2, 0.72])
    ax.imshow(tr, origin="lower", extent=ext, cmap="Greys", alpha=0.35)
    sc = ax.scatter(S[:, 0], S[:, 1] - zp, c=S[:, 2], cmap="RdBu_r", vmin=-8, vmax=8, s=np.where(S[:, 4] == 0, 10, 6), marker="o")
    ax.set_title("② 測站：側面剖面（中線）＋3/4 輪廓\n殘差 ΔY＝照片量到 − 趨勢（紅＝要往前）", fontsize=12)
    ax.set_xlim(-80, 80); ax.set_ylim(-140, 60); ax.set_xlabel("X mm")
    plt.colorbar(sc, ax=ax, fraction=0.04, label="ΔY mm")
    ax = fig.add_axes([0.53, 0.16, 0.2, 0.72])
    im = ax.imshow(d, origin="lower", extent=ext, cmap="RdBu_r", vmin=-8, vmax=8)
    ax.contour(xs, zs - zp, d, levels=np.arange(-10, 11, 2), colors="k", linewidths=0.4)
    ax.set_title("③ 克利金內插的殘差場 ΔY(x,z)\n（離測站遠就回到 0＝趨勢面）", fontsize=12); ax.set_xlim(-80, 80); ax.set_ylim(-140, 60)
    plt.colorbar(im, ax=ax, fraction=0.04, label="ΔY mm")
    ax = fig.add_axes([0.785, 0.16, 0.18, 0.72])
    im = ax.imshow(sd, origin="lower", extent=ext, cmap="viridis", vmin=0)
    ax.set_title("④ 克利金標準差（哪裡沒量到）", fontsize=12); ax.set_xlim(-80, 80); ax.set_ylim(-140, 60)
    plt.colorbar(im, ax=ax, fraction=0.04, label="σ mm")
    fig.suptitle("方法 krig：地形式內插（DEM 的趨勢面＋殘差克利金），測站全來自剪影", fontsize=15)
    ev = eval_line("krig")
    if ev:
        for k, line in enumerate(ev["text"].split("\n")):
            fig.text(0.03, 0.045 - k * 0.03, line, fontsize=10.5, va="bottom")
    save_jpg(fig, os.path.join(dst, "krig_proc.jpg"))


if __name__ == "__main__":
    if sys.argv[1] == "skin":
        skin(sys.argv[2], sys.argv[3])
    else:
        dst = sys.argv[2]
        for f in (proc_hull, proc_ict, proc_krig):
            try: f(dst)
            except Exception as ex:
                import traceback; traceback.print_exc()
