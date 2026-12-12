# 第 5 批（ens-assim／gp-posterior／sh-geoid）網頁用圖（本機 python：只做投影與畫圖）
#   python -X utf8 src/face_more_assim5_figs.py proc <網頁 img 資料夾>
#   python -X utf8 src/face_more_assim5_figs.py skin <算圖資料夾> <網頁 img 資料夾>
#   資料：assets/models/chars/face_more/<key>/（hero.npz、hero_extra.npz、hero_fit.json、eval_summary.json，從 DGX 拉回）
import os, sys, json
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_figs as FG          # 只 import 唯讀函式（字型、相機、照片、存檔）

KEYS = ("ens-assim", "gp-posterior", "sh-geoid")
NAMES = {"ens-assim": "系集卡爾曼同化＋局地化（氣象 EnKF）", "gp-posterior": "高斯過程形狀模型後驗（GPMM）",
         "sh-geoid": "球諧展開＋Kaula 先驗（大地水準面）"}
ZP = 1597.5


def front_poly(ax, V, T, val=None, cmap="RdBu_r", vmin=None, vmax=None, shade=False, xlim=95):
    """正面正投影（X 橫、Z 縱），只畫朝前的三角形，由後往前疊（畫家演算法）"""
    from matplotlib.collections import PolyCollection
    import matplotlib.cm as cm
    n = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    c = V[T].mean(1)
    keep = (n[:, 1] > 0.02) & (np.abs(c[:, 0]) < xlim) & (c[:, 2] > ZP - 150) & (c[:, 2] < ZP + 75)
    Tk = T[keep]; o = np.argsort(V[Tk].mean(1)[:, 1]); Tk = Tk[o]; nk = n[keep][o]
    polys = V[Tk][:, :, [0, 2]] - np.array([0, ZP])
    if shade:
        L = np.array([-0.35, 0.8, 0.5]); L /= np.linalg.norm(L)
        g = np.clip(nk @ L, 0, 1) * 0.75 + 0.2
        fc = np.stack([g * 0.95, g * 0.82, g * 0.75, np.ones_like(g)], 1)
    else:
        fv = val[Tk].mean(1)
        fc = cm.get_cmap(cmap)((np.clip(fv, vmin, vmax) - vmin) / (vmax - vmin))
    ax.add_collection(PolyCollection(polys, facecolors=fc, edgecolors="none", antialiased=False))
    ax.set_xlim(-xlim, xlim); ax.set_ylim(-150, 75); ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([])
    sm = cm.ScalarMappable(cmap=cmap); sm.set_clim(vmin if vmin is not None else 0, vmax if vmax is not None else 1)
    return sm


def load(key):
    d = os.path.join(FG.FMD, key)
    H = np.load(os.path.join(d, "hero.npz")); X = np.load(os.path.join(d, "hero_extra.npz"))
    ev = json.load(open(os.path.join(d, "eval_summary.json"), encoding="utf-8"))
    return H, X, ev


def full_field(X, nv, name):
    f = np.zeros(nv); f[X["skinv"]] = X[name]; return f


def common_row(fig, plt, key, H, X, y0=0.52, h=0.4):
    """上排：①模板 ②觀測（測站）位置 ③後驗位移（沿法線）④後驗標準差"""
    V0 = X["X0"].astype(float); T = H["T"]; TP = H["TP"]; Ts = T[(TP == "face") | (TP == "head")]
    nv = len(V0)
    dn = np.zeros(nv); dn[X["skinv"]] = (X["d"][X["skinv"]] * X["Nrm"]).sum(1)
    sp = full_field(X, nv, "sig_post"); spr = full_field(X, nv, "sig_prior")
    ax = fig.add_axes([0.0, y0, 0.2, h]); front_poly(ax, V0, Ts, shade=True)
    L = X["obs_loc"]; k = X["obs_kind"]
    ax.scatter(L[k == 1, 0], L[k == 1, 2] - ZP, s=2, c="tab:cyan", label="剪影列（輪廓生成點）")
    ax.scatter(L[k == 0, 0], L[k == 0, 2] - ZP, s=14, c="red", marker="x", label="特徵點")
    ax.legend(loc="lower left", fontsize=8.5, markerscale=2)
    ax.set_title("① 背景場＝ICT 中性臉（模板）\n＋觀測位置（4 張照片）", fontsize=11.5)
    ax = fig.add_axes([0.2, y0, 0.2, h]); vm = 6
    sm = front_poly(ax, V0, Ts, spr, "viridis", 0, max(4, float(np.quantile(spr[X["skinv"]], 0.98))))
    plt.colorbar(sm, ax=ax, fraction=0.04, label="mm"); ax.set_title("② 先驗（背景誤差）標準差\n沿法線 σ_b", fontsize=11.5)
    ax = fig.add_axes([0.4, y0, 0.2, h])
    sm = front_poly(ax, V0, Ts, dn, "RdBu_r", -vm, vm); plt.colorbar(sm, ax=ax, fraction=0.04, label="mm")
    ax.set_title("③ 分析增量（沿法線位移）\n紅＝往外、藍＝往內", fontsize=11.5)
    ax = fig.add_axes([0.6, y0, 0.2, h])
    sm = front_poly(ax, V0, Ts, sp, "viridis", 0, max(4, float(np.quantile(spr[X["skinv"]], 0.98))))
    plt.colorbar(sm, ax=ax, fraction=0.04, label="mm"); ax.set_title("④ 後驗標準差 σ_a\n（深色＝照片量得到）", fontsize=11.5)
    ax = fig.add_axes([0.8, y0, 0.2, h]); front_poly(ax, H["V"].astype(float), Ts, shade=True)
    ax.set_title("⑤ 主角結果（分析場）", fontsize=11.5)


def text_block(fig, ev, y=0.035):
    for k, line in enumerate(ev["text"].split("\n")):
        fig.text(0.02, y + 0.028 * (len(ev["text"].split("\n")) - 1 - k), line, fontsize=10.5, va="bottom")


def proc_ens(dst):
    plt = FG.mpl(); key = "ens-assim"; H, X, ev = load(key)
    fig = plt.figure(figsize=(16, 10.5))
    common_row(fig, plt, key, H, X)
    V0 = X["X0"].astype(float); T = H["T"]; TP = H["TP"]; Ts = T[(TP == "face") | (TP == "head")]
    for i in range(3):
        ax = fig.add_axes([0.005 + i * 0.13, 0.13, 0.13, 0.33]); front_poly(ax, X["members"][i].astype(float), Ts, shade=True)
        ax.set_title("系集成員 %d" % (i + 1), fontsize=11)
    fig.text(0.02, 0.47, "⑥ 系集：ICT 身分係數 w~N(0,1) 隨機抽 %s 顆頭 → 樣本共變異數＝「人臉哪裡會一起變」" % ev.get("ne", "150"), fontsize=11.5)
    v0 = int(X["v0"])
    for i, (nm, lab) in enumerate((("corr_raw", "未局地化"), ("corr_loc", "Gaspari-Cohn 局地化後"))):
        ax = fig.add_axes([0.41 + i * 0.2, 0.13, 0.19, 0.33])
        sm = front_poly(ax, V0, Ts, X[nm].astype(float), "RdBu_r", -1, 1)
        ax.plot(V0[v0, 0], V0[v0, 2] - ZP, "k*", ms=12)
        ax.set_title("⑦ 跟鼻尖（★）前後方向的相關：%s" % lab, fontsize=11)
        plt.colorbar(sm, ax=ax, fraction=0.04)
    ax = fig.add_axes([0.81, 0.13, 0.18, 0.33]); ax.axis("off")
    ax.text(0, 1, "做法（每輪）：\n1 用目前的臉投到 4 張照片，\n   找特徵點與每列剪影的差 r\n2 Kalman 增益\n   K＝(ρ∘P)Hᵀ(H(ρ∘P)Hᵀ＋R)⁻¹\n3 分析＝背景＋K·(觀測−預報)\n4 重新線性化，同化 10 輪\nρ＝局地化：遠處的假相關截掉，\n允許超出 PCA 的局部變化", fontsize=11, va="top")
    fig.suptitle("方法 ens-assim：系集卡爾曼同化（氣象 EnKF）＋ Gaspari-Cohn 局地化 —— 把照片觀測「同化」進 ICT 平均臉", fontsize=15)
    text_block(fig, ev)
    FG.save_jpg(fig, os.path.join(dst, key + "_proc.jpg"))


def proc_gp(dst):
    plt = FG.mpl(); key = "gp-posterior"; H, X, ev = load(key)
    fig = plt.figure(figsize=(16, 7.6))
    common_row(fig, plt, key, H, X, y0=0.3, h=0.56)
    fig.text(0.02, 0.2, "核（先驗共變異數）k(x,x′)＝Σ_k b_k(x)b_k(x)ᵀ（ICT 100 個身分模態，低秩）＋ σ²·exp(−|x−x′|²/ℓ²)·I（局部平滑的 3D 向量高斯核，表示 PCA 空間外的差異）\n"
             "後驗平均＝K Hᵀ(H K Hᵀ＋R)⁻¹·(觀測−預報)（Woodbury：只解「觀測數×觀測數」的方程），後驗變異數＝K − K Hᵀ(…)⁻¹ H K → ④ 的 σ 圖；每輪重找剪影輪廓點、重新線性化。",
             fontsize=11, va="bottom")
    fig.suptitle("方法 gp-posterior：高斯過程形狀模型的後驗（醫學統計形狀模型，Lüthi 2017）—— ICT 共變異數＋平滑核，解析條件化", fontsize=15)
    text_block(fig, ev)
    FG.save_jpg(fig, os.path.join(dst, key + "_proc.jpg"))


def proc_sh(dst):
    plt = FG.mpl(); key = "sh-geoid"; H, X, ev = load(key)
    fig = plt.figure(figsize=(16, 10.5))
    common_row(fig, plt, key, H, X)
    Dl = X["Dl"]; vl = X["var_l"]; A, b = X["kaula"]; L = len(Dl) - 1; ll = np.arange(L + 1)
    ax = fig.add_axes([0.05, 0.12, 0.27, 0.31])
    ax.loglog(ll[1:], Dl[1:], "o-", label="ICT 族群的階方差 D_l")
    ax.loglog(ll[2:], A * ll[2:] ** (-b), "r--", label="Kaula 型冪次律 %.0f·l^−%.2f" % (A, b))
    c = X["coef"]; ls = np.concatenate([[l] * (2 * l + 1) for l in range(L + 1)])
    ax.loglog(ll[1:], [(c[ls == l] ** 2).sum() for l in ll[1:]], "g.-", label="主角分析出的係數 Σc²")
    ax.set_xlabel("球諧階數 l"); ax.set_ylabel("mm²"); ax.legend(fontsize=9); ax.grid(alpha=0.3)
    ax.set_title("⑥ 各階變異數（地球重力場的 Kaula 法則同一套）", fontsize=11.5)
    # 半徑殘差在 (θ,φ) 平面
    ax = fig.add_axes([0.38, 0.12, 0.3, 0.31])
    V0 = X["X0"].astype(float); cen = X["center"]; sk = X["skinv"]
    D = V0[sk] - cen; u = D / np.linalg.norm(D, axis=1, keepdims=True)
    th = np.degrees(np.arccos(u[:, 2])); ph = np.degrees(np.arctan2(u[:, 1], u[:, 0]))
    dr = (X["d"][sk] * u).sum(1)
    s = ax.scatter(ph, th, c=dr, s=1.5, cmap="RdBu_r", vmin=-6, vmax=6)
    ax.invert_yaxis(); ax.set_xlabel("方位角 φ（90°＝臉朝前）"); ax.set_ylabel("極角 θ（0＝頭頂）")
    plt.colorbar(s, ax=ax, fraction=0.04, label="Δr mm")
    ax.set_title("⑦ 半徑殘差 r−r_模板 展開在球面座標（像大地水準面高）", fontsize=11.5)
    ax = fig.add_axes([0.72, 0.12, 0.27, 0.33]); ax.axis("off")
    ax.text(0, 1, "做法：\n1 頭中心為原點，模板每點的方向 (θ,φ)\n2 只展開半徑殘差 δr＝Σ c_lm Y_lm(θ,φ)\n   （鼻子、耳朵同方向兩層 → 用殘差就不會錯）\n3 c_lm 的先驗變異數＝Kaula 律 / (2l+1)\n4 觀測（特徵點、剪影列）→ 最小平方＋先驗\n   （配置法；每輪重新線性化）\n5 高階被先驗壓住 → 雜訊不會變成皺紋", fontsize=11, va="top")
    fig.suptitle("方法 sh-geoid：頭的半徑殘差球諧展開＋Kaula 先驗（重力場／大地水準面模型）", fontsize=15)
    text_block(fig, ev)
    FG.save_jpg(fig, os.path.join(dst, key + "_proc.jpg"))


def skin(src, dst):
    f22, f18 = FG.font(24), FG.font(20); S = 500
    for key in KEYS:
        W = Image.new("RGB", (S * 3, S), FG.BGC); d = ImageDraw.Draw(W)
        for j, v in enumerate(("front", "q34", "side")):
            p = os.path.join(src, "%s__a__%s.png" % (key, v))
            if not os.path.exists(p): print("缺", p); continue
            im = Image.open(p).convert("RGBA").resize((S, S), Image.LANCZOS)
            b = Image.new("RGB", (S, S), FG.BGC); b.paste(im, mask=im.split()[3]); W.paste(b, (j * S, 0))
            d.text((j * S + 12, 10), ("正面", "3/4", "側面")[j], fill=(40, 40, 40), font=f18)
        d.text((12, S - 40), NAMES[key] + "（主角，統一膚色）", fill=(20, 20, 20), font=f22)
        FG.save_jpg(W, os.path.join(dst, key + "_skin.jpg"))


if __name__ == "__main__":
    if sys.argv[1] == "skin": skin(sys.argv[2], sys.argv[3])
    else:
        for f in (proc_ens, proc_gp, proc_sh):
            try: f(sys.argv[2])
            except Exception:
                import traceback; traceback.print_exc()
