# 第 8 批（harmonic-transfer、inner-datum）網頁圖：本機 python（matplotlib＋PIL），只讀 face_more/<key>/ 的結果，不做重計算。
#   python -X utf8 src/face_more_harmonic-transfer.py figs     → harmonic-transfer_proc.jpg
#   python -X utf8 src/face_more_harmonic-transfer.py skin     → harmonic-transfer_skin.jpg（DGX 算圖拉回 face_more/harmonic-transfer/skin/）
#   python -X utf8 src/face_more_inner-datum.py figs ／ skin    → inner-datum_proc.jpg ／ inner-datum_skin.jpg
import os, sys, json, math
import numpy as np
from PIL import Image, ImageDraw

sys.stdout.reconfigure(encoding="utf-8")
SRC = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SRC)
import face_more_figs as FG     # 只用唯讀小工具（字型、matplotlib 設定、存 jpg）

CHARS = os.path.dirname(SRC)
FMD = os.path.join(CHARS, "face_more")
IMG = r"C:\Users\ethan\AppData\Local\Temp\claude\s\815745965785\scratchpad\facesite\img"
BGC = (186, 186, 188)


def shade(ax, V, T, view="front", color=(0.78, 0.66, 0.6), wire=0.0, hl=None, hlc=(0.35, 0.55, 0.85), zlim=None):
    """簡單 Lambert 著色＋畫家演算法（模型座標 mm：+X 角色右、+Y 前、+Z 上）"""
    from matplotlib.collections import PolyCollection
    a = dict(front=0.0, q34=math.radians(35), side=math.radians(90))[view]
    # 相機在 (sin a, cos a, 0) 方向看向原點；畫面 x 軸＝(－cos a, sin a, 0)
    d = np.array([math.sin(a), math.cos(a), 0.0]); ex = np.array([-math.cos(a), math.sin(a), 0.0]); ez = np.array([0, 0, 1.0])
    P = np.stack([V @ ex, V @ ez], 1); dep = V @ d
    if zlim is not None:
        keep = (V[T][:, :, 2].min(1) > zlim[0]) & (V[T][:, :, 2].max(1) < zlim[1])
    else:
        keep = np.ones(len(T), bool)
    n = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    vis = keep & ((n @ d) > -0.05)
    L = -0.35 * ex + 0.8 * d + 0.5 * ez; L = L / np.linalg.norm(L)
    lam = np.clip(n @ L, 0, 1) * 0.75 + 0.25
    col = np.tile(np.array(color, float), (len(T), 1))
    if hl is not None: col[hl] = hlc
    C = np.clip(col * lam[:, None], 0, 1)
    idx = np.flatnonzero(vis); idx = idx[np.argsort(dep[T[idx]].mean(1))]
    pc = PolyCollection(P[T[idx]], facecolors=C[idx], edgecolors=(0, 0, 0, 0.35) if wire else C[idx], linewidths=wire if wire else 0.2)
    ax.add_collection(pc)
    pp = P[np.unique(T[idx])]
    ax.set_xlim(pp[:, 0].min() - 5, pp[:, 0].max() + 5); ax.set_ylim(pp[:, 1].min() - 5, pp[:, 1].max() + 5)
    ax.set_aspect("equal"); ax.axis("off")


def fmt(s):
    return "%.2f／%.2f  %.2f  %.2f／%.2f" % (s["fixed_med"], s["fixed_p90"], s["mid_rms"], s["surf_med"], s["surf_p90"])


# ---------------------------------------------------------------------------------------------
# harmonic-transfer
# ---------------------------------------------------------------------------------------------
def ht_figs(a):
    plt = FG.mpl()
    D = np.load(os.path.join(FMD, "harmonic-transfer", "hero_proc.npz"))
    Vn, Tm, Vh, Vi, Ti = D["Vn"], D["Tm"], D["Vh"], D["Vi"], D["Ti"]
    uvm, uvi, q, md = D["uv_m"], D["uv_i"], D["q"], D["md"]
    cm, ci, cn = D["cm"], D["ci"], [str(x) for x in D["cn"]]
    E = json.load(open(os.path.join(FMD, "harmonic-transfer", "eval_test_ba.json"), encoding="utf-8"))
    EL = json.load(open(os.path.join(FMD, "harmonic-transfer", "eval_lee_ba.json"), encoding="utf-8"))
    fig = plt.figure(figsize=(15, 11.0))
    zlo = Vi[:, 2].max() - 330
    # ① ICT 結果＋圓盤
    ax = fig.add_axes([0.0, 0.50, 0.25, 0.41])
    disc_i = np.isfinite(uvi[Ti]).all(1).all(1)
    shade(ax, Vi, Ti, "front", hl=disc_i, zlim=(zlo, 1e9))
    ax.set_title("① ICT 擬合結果（26719 頂點）\n藍＝切出的臉部圓盤（耳屏前、鼻根上 40、下巴下 25 mm）", fontsize=11)
    # ② ICT 圓盤參數化
    ax = fig.add_axes([0.26, 0.50, 0.24, 0.41])
    ti = Ti[disc_i]
    ax.triplot(uvi[:, 0], uvi[:, 1], ti, lw=0.15, color=(0.35, 0.55, 0.85))
    ax.plot(ci[:, 0], ci[:, 1], "o", ms=5, color="crimson")
    ax.add_patch(plt.Circle((0, 0), 1, fill=False, lw=1.5, color="k"))
    ax.set_aspect("equal"); ax.axis("off"); ax.set_xlim(-1.05, 1.05); ax.set_ylim(-1.05, 1.05)
    ax.set_title("② ICT 圓盤：平均值座標調和映射\n（外框弧長→圓周；洞補扇形；權重恆正→不摺疊）", fontsize=11)
    # ③ MPFB 圓盤 + 控制點校正
    ax = fig.add_axes([0.51, 0.50, 0.24, 0.41])
    Tw = D["Tw"]; dm_ = np.isfinite(uvm[Tw]).all(1).all(1); tm = Tw[dm_]
    ax.triplot(uvm[:, 0], uvm[:, 1], tm, lw=0.2, color=(0.6, 0.6, 0.6))
    for k in range(len(cm)):
        ax.annotate("", xy=ci[k], xytext=cm[k], arrowprops=dict(arrowstyle="->", color="crimson", lw=1.3))
    ax.plot(cm[:, 0], cm[:, 1], "o", ms=4, color="k"); ax.plot(ci[:, 0], ci[:, 1], "o", ms=4, color="crimson")
    ax.add_patch(plt.Circle((0, 0), 1, fill=False, lw=1.5, color="k"))
    ax.set_aspect("equal"); ax.axis("off"); ax.set_xlim(-1.05, 1.05); ax.set_ylim(-1.05, 1.05)
    ax.set_title("③ MPFB 圓盤（灰）＋ 18 個同名點 2D 薄板樣條校正\n黑點→紅點＝MPFB 的眼角、嘴角…移到 ICT 圓盤同一位置", fontsize=11)
    # ④ MPFB 結果（線框看得到 MPFB 拓樸）
    ax = fig.add_axes([0.76, 0.50, 0.24, 0.41])
    shade(ax, Vn, Tm, "front", wire=0.25, zlim=(zlo, 1e9))
    ax.set_title("④ 轉好的 MPFB 頭（6360 頂點，線框＝MPFB 拓樸）\n每個頂點到 ICT 圓盤同一「經緯度」取 3D 位置", fontsize=11)
    # ⑤ 側面：原本 MPFB vs 轉後
    ax = fig.add_axes([0.0, 0.03, 0.18, 0.42]); shade(ax, Vh, Tm, "side", color=(0.7, 0.7, 0.72), zlim=(zlo, 1e9)); ax.set_title("⑤ 原本 MPFB（側面）", fontsize=11)
    ax = fig.add_axes([0.18, 0.03, 0.18, 0.42]); shade(ax, Vn, Tm, "side", zlim=(zlo, 1e9)); ax.set_title("轉成 ICT 臉形後（側面）", fontsize=11)
    # ⑥ 數字
    ax = fig.add_axes([0.38, 0.03, 0.61, 0.42]); ax.axis("off")
    S = E["summary"]; L = E["loss"]; SL = EL["summary"]
    lines = ["⑥ 標準答案驗證（驗收組 v01～v04，FM_CAM=ba，單位 mm）",
             "                      固定點 中位／P90   中線 RMS   正面深度 中位／P90",
             "ICT 原拓樸（ict3dmm）    " + fmt(S["ict"]),
             "轉成 MPFB（本方法）       " + fmt(S["harmonic"]),
             "對照：TPS＋最近點投影     " + fmt(S["closest"]),
             "中性模型（不量）          %.2f／%.2f  %.2f  %.2f／%.2f" % (S["ict"]["model_fixed_med"], S["ict"]["model_fixed_p90"], S["ict"]["model_mid_rms"], S["ict"]["model_surf_med"], S["ict"]["model_surf_p90"]),
             "轉換損失（本方法 － ICT）  固定 %+.2f／%+.2f  中線 %+.2f  面 %+.2f／%+.2f" % (L["harmonic"]["fixed_med"], L["harmonic"]["fixed_p90"], L["harmonic"]["mid_rms"], L["harmonic"]["surf_med"], L["harmonic"]["surf_p90"]),
             "最近點投影的損失          固定 %+.2f／%+.2f  中線 %+.2f  面 %+.2f／%+.2f" % (L["closest"]["fixed_med"], L["closest"]["fixed_p90"], L["closest"]["mid_rms"], L["closest"]["surf_med"], L["closest"]["surf_p90"]),
             "Lee 掃描頭：ICT %s → MPFB %s" % (fmt(SL["ict"]), fmt(SL["harmonic"])),
             "",
             "最近點投影會把 MPFB 的唇線、眼瞼「滑」到錯的位置（中線 +5 mm）；",
             "調和映射先對齊參數域再取樣，同名點附近不會滑動。",
             "目標「損失 < 0.3 mm」：中位數和中線達到，P90 約 0.4 mm（嘴縫、耳朵附近）。",
             "問題：主角版眼瞼緣、鼻孔、上唇約 9% 小三角形翻面（兩邊開口形狀不同），進遊戲前要再修。"]
    for i, s_ in enumerate(lines):
        ax.text(0.0, 1 - i * 0.075, s_, fontsize=12 if i else 13, family=["Microsoft JhengHei"], weight="bold" if i in (0, 3, 6) else "normal",
                transform=ax.transAxes, va="top")
    fig.suptitle("harmonic-transfer：調和映射＋特徵點校正，把最準的 ICT 結果轉成遊戲用的 MPFB 拓樸", fontsize=15, weight="bold", y=0.995)
    out = os.path.join(IMG, "harmonic-transfer_proc.jpg"); FG.save_jpg(fig, out)


def _skin(key, label):
    src = os.path.join(FMD, key, "skin")
    S = 500; f22, f18 = FG.font(24), FG.font(20)
    W = Image.new("RGB", (S * 3, S), BGC); d = ImageDraw.Draw(W)
    for j, (v, lab) in enumerate((("front", "正面"), ("q34", "3/4"), ("side", "側面"))):
        im = Image.open(os.path.join(src, "%s__a__%s.png" % (key, v))).convert("RGBA").resize((S, S), Image.LANCZOS)
        b = Image.new("RGB", (S, S), BGC); b.paste(im, mask=im.split()[3]); W.paste(b, (j * S, 0))
        d.text((j * S + 12, 10), lab, fill=(40, 40, 40), font=f18)
    d.text((12, S - 40), label, fill=(20, 20, 20), font=f22)
    FG.save_jpg(W, os.path.join(IMG, key + "_skin.jpg"))


def ht_skin(a):
    _skin("harmonic-transfer", "調和映射轉拓樸：ict3dmm 臉形 → MPFB 主角網格（主角皮膚貼圖）")


def id_skin(a):
    _skin("inner-datum", "內約束自由網相機 → krig 主角網格（主角皮膚貼圖）")


# ---------------------------------------------------------------------------------------------
# inner-datum
# ---------------------------------------------------------------------------------------------
def id_figs(a):
    plt = FG.mpl()
    d = os.path.join(FMD, "inner-datum")
    ET = json.load(open(os.path.join(d, "eval_test.json"), encoding="utf-8"))
    EL = json.load(open(os.path.join(d, "eval_lee.json"), encoding="utf-8"))
    ED = json.load(open(os.path.join(d, "eval_leediag.json"), encoding="utf-8"))
    EF = json.load(open(os.path.join(d, "eval_leefix.json"), encoding="utf-8"))
    fig = plt.figure(figsize=(15, 11.0))
    # ① 示意：絕對基準 vs 自由網
    rng = np.random.default_rng(3)
    th = np.linspace(0, 2 * np.pi, 9)[:-1]
    Pm = np.stack([np.cos(th) * 1.0, np.sin(th) * 0.7], 1)
    Pt = Pm * 1.18 + np.array([0.25, 0.1]) + rng.normal(0, 0.05, Pm.shape)        # 真臉：比模型大、偏移
    for k, (title, X) in enumerate((("① 點深度工具（絕對基準）\n每點被彈簧（σ 6 mm）拉向模型點", Pm + 0.55 * (Pt - Pm)),
                                    ("② 自由網＋內約束\n形狀先驗不管位置／旋轉／尺度，基準＝7 個內約束", Pt))):
        ax = fig.add_axes([0.01 + k * 0.25, 0.51, 0.23, 0.38])
        ax.plot(*np.r_[Pm, Pm[:1]].T, "--", color="gray", lw=1); ax.plot(*Pm.T, "o", color="gray", ms=7, label="模型點")
        ax.plot(*np.r_[Pt, Pt[:1]].T, ":", color="green", lw=1); ax.plot(*Pt.T, "s", color="green", ms=5, label="真臉")
        ax.plot(*X.T, "o", color="crimson", ms=6, label="平差結果")
        if k == 0:
            for p0, p1 in zip(Pm, X): ax.plot([p0[0], p1[0]], [p0[1], p1[1]], color="crimson", lw=0.8, alpha=0.6)
        else:
            c = X.mean(0); ax.plot(*c, "+", color="k", ms=14, mew=2)
            ax.annotate("重心 3＋旋轉 3＋尺度 1", c, (c[0] - 0.9, c[1] - 1.05), fontsize=10, arrowprops=dict(arrowstyle="->"))
        ax.set_aspect("equal"); ax.axis("off"); ax.set_xlim(-1.6, 1.9); ax.set_ylim(-1.3, 1.3)
        ax.set_title(title, fontsize=11); ax.legend(fontsize=9, loc="upper right")
    # ③ Lee 相機角度：估計 vs 真值
    ax = fig.add_axes([0.55, 0.53, 0.43, 0.34])
    VW = ["front", "q34L", "q34R", "side"]; lab = ["正面", "3/4左", "3/4右", "側面"]
    rows = {r["var"]: r for rs in ED["rows"].values() for r in rs}
    show = [("ba", "點深度工具 BA"), ("innerrel", "自由網＋內約束"), ("ir_sp0", "內約束、無形狀先驗"), ("ir_noang", "內約束、無角度先驗")]
    w = 0.18
    for k, (v, nm) in enumerate(show):
        if v not in rows: continue
        ax.bar(np.arange(4) + (k - 1.5) * w, [rows[v]["cam_deg"][x] for x in VW], w, label=nm)
    rt = rows.get("ba")
    ax.set_xticks(range(4)); ax.set_xticklabels(lab); ax.set_ylabel("相機姿態誤差（度）")
    ax.set_title("③ Lee 掃描頭：解出相機跟真相機差幾度（7.6 px 標點）\n換基準、拿掉先驗都還在 → 偏差不是基準造成的", fontsize=11)
    ax.legend(fontsize=9); ax.grid(axis="y", alpha=0.3)
    # ④ 數字
    ax = fig.add_axes([0.01, 0.02, 0.98, 0.46]); ax.axis("off")
    T = ET["summary"]; L = EL["summary"]; LF = EF["summary"]

    def r3(S, k):
        s = S[k]; return "%.2f／%.2f  %.2f  %.2f／%.2f  偏 %+.2f" % (s["fixed_med"], s["fixed_p90"], s["mid_rms"], s["surf_med"], s["surf_p90"], s["surf_bias"])
    lines = ["④ 標準答案驗證（FM_CAM=ba 對照「FM_CAM=inner」＝本方法相機；單位 mm；固定點 中位／P90、中線 RMS、正面深度 中位／P90、偏差）",
             "ICT 驗收組 v01～v04             舊相機（點深度工具 BA）                       新相機（自由網＋內約束）",
             "  點深度工具的點（ΔY）          %.2f／%.2f  中線 %.2f                       %.2f／%.2f  中線 %.2f" % (
                 T["ba"]["pts"]["fixed_med"], T["ba"]["pts"]["fixed_p90"], T["ba"]["pts"]["mid_rms"], T["innerrel"]["pts"]["fixed_med"], T["innerrel"]["pts"]["fixed_p90"], T["innerrel"]["pts"]["mid_rms"]),
             "  krig                          " + r3(T["ba"], "krig") + "      " + r3(T["innerrel"], "krig"),
             "  ict3dmm                       " + r3(T["ba"], "ict") + "      " + r3(T["innerrel"], "ict"),
             "  中性模型                      " + r3(T["ba"], "model"),
             "Lee 掃描頭",
             "  krig                          " + r3(L["ba"], "krig") + "      " + r3(L["innerrel"], "krig"),
             "  ict3dmm                       " + r3(L["ba"], "ict") + "      " + r3(L["innerrel"], "ict"),
             "  中性模型                      " + r3(L["ba"], "model"),
             "  Lee 中線具名點修正後 ict3dmm   " + r3(LF["ba"], "ict") + "      " + r3(LF["innerrel"], "ict"),
             "結論：換成自由網，ICT 頭持平略好（相機 2.30→2.28°）；Lee 的 －5 mm 偏差沒有消失（krig －5.3→－5.0）。",
             "  找到的真正原因：① Lee 相機姿態誤差 7～11°（標點雜訊＋Lee 跟模型差很多，拿掉所有先驗也在；無雜訊時 <2°）；",
             "  ② Lee 測試頭的中線具名點不在表面上（pg 在表面後 22 mm、sl 10、li 6 mm）→ face_more_lee.py prep 要修。"]
    for i, s_ in enumerate(lines):
        ax.text(0.0, 1 - i * 0.07, s_, fontsize=11.5, family=["Microsoft JhengHei"], weight="bold" if i in (0, 1, 6, 11) else "normal", transform=ax.transAxes, va="top")
    fig.suptitle("inner-datum：自由網平差＋內約束基準（大地測量 S 轉換）——相機基準換掉後，偏差去了哪裡", fontsize=15, weight="bold", y=0.995)
    out = os.path.join(IMG, "inner-datum_proc.jpg"); FG.save_jpg(fig, out)
