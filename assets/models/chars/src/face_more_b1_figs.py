# 第 1 批（rim-poisson／frontier-points／inner-contours）網頁用過程圖（本機輕量：PIL＋matplotlib＋cv2，只畫圖）
#   python -X utf8 src/face_more_b1_figs.py <網頁 img 資料夾>
#   資料：assets/models/chars/face_more/<key>/（從 DGX 拉回）
import os, sys, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_figs as FG       # 只用它的唯讀小工具（字型、相機、投影、存檔）

FMD = FG.FMD
VIEWS, VLAB = FG.VIEWS, FG.VLAB
ZP = 1597.5


def J(p):
    return json.load(open(p, encoding="utf-8"))


def ev_text(key, tag="test"):
    d = J(os.path.join(FMD, key, "eval_%s.json" % tag))["summary"]
    return ("驗收組 v01～v04（FM_CAM=ba）：固定點 %.2f／P90 %.2f　中線 RMS %.2f　正面深度 %.2f／P90 %.2f\n"
            "  同一批的中性模型：固定點 %.2f／%.2f　中線 %.2f　正面深度 %.2f／%.2f；krig 1.3／3.1、2.1、1.6／4.0；ict3dmm 0.55／2.5、1.4、1.2／3.0" % (
                d["fixed_med"], d["fixed_p90"], d["mid_rms"], d["surf_med"], d["surf_p90"],
                d["model_fixed_med"], d["model_fixed_p90"], d["model_mid_rms"], d["model_surf_med"], d["model_surf_p90"]))


def vnormals(V, T):
    n = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    N = np.zeros_like(V)
    for k in range(3): np.add.at(N, T[:, k], n)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


def load_hero(key):
    A = np.load(os.path.join(FMD, key, "hero", "hero_%s.npz" % key)); B = np.load(os.path.join(FMD, key, "hero", "hero_model.npz"))
    C = np.load(os.path.join(FMD, key, "hero", "hero_cons.npz"))
    return A["V"].astype(float), B["V"].astype(float), A["T"], A["TP"], C


def cons_of(C, kind, view):
    p = "%s_%s_" % (kind, view)
    if p + "X" not in C.files: return None
    return {k: C[p + k] for k in ("X0", "X", "N", "dmm", "uv")}


def photo_panel(ax, ph, cam, view, C, kinds=("outer",), title=""):
    bx = FG.crop_box(cam)
    im = np.asarray(ph[view]); x0, y0 = max(bx[0], 0), max(bx[1], 0)
    ax.imshow(im[y0:bx[3], x0:bx[2]], alpha=0.75)
    sc = None
    for kind in kinds:
        c = cons_of(C, kind, view)
        if c is None or not len(c["X"]): continue
        q0 = FG.project(cam, c["X0"])
        ax.scatter(q0[:, 0] - x0, q0[:, 1] - y0, s=2, c="0.35", lw=0)
        sc = ax.scatter(c["uv"][:, 0] - x0, c["uv"][:, 1] - y0, s=9 if kind == "outer" else 16, c=c["dmm"], cmap="RdBu_r", vmin=-6, vmax=6,
                        marker="o" if kind == "outer" else "D", lw=0)
    ax.set_title(title, fontsize=12); ax.axis("off")
    return sc


def body_panels(fig, plt, V, Vm, T, TP, C, views_for_slice=("q34L", "q34R", "front")):
    skin = np.unique(T[TP == "face"])
    N = vnormals(Vm, T[TP == "face"])
    D = ((V - Vm) * N).sum(1)
    sel = skin[(Vm[skin, 1] > 60) & (np.abs(Vm[skin, 0]) < 95) & (Vm[skin, 2] > ZP - 150) & (Vm[skin, 2] < ZP + 70)]
    ax = fig.add_axes([0.03, 0.07, 0.2, 0.4])
    s = ax.scatter(Vm[sel, 0], Vm[sel, 2] - ZP, c=D[sel], cmap="RdBu_r", vmin=-6, vmax=6, s=3, lw=0)
    ax.set_aspect("equal"); ax.set_xlabel("X mm"); ax.set_ylabel("Z（相對瞳孔）mm")
    ax.set_title("④ 套回主角網格的位移（沿法線）\n紅＝往外　藍＝往內", fontsize=12)
    plt.colorbar(s, ax=ax, fraction=0.045, label="mm")
    ax = fig.add_axes([0.28, 0.07, 0.17, 0.4])
    m = skin[np.abs(Vm[skin, 0]) < 1.2]
    o = np.argsort(Vm[m, 2])
    ax.plot(Vm[m, 1][o], Vm[m, 2][o] - ZP, ".", ms=2.5, c="0.55", label="原本主角")
    ax.plot(V[m, 1][o], V[m, 2][o] - ZP, ".", ms=2.5, c="tab:red", label="rim 約束後")
    c = cons_of(C, "outer", "side")
    if c is not None:
        k = (c["X"][:, 1] > 100)
        ax.quiver(c["X"][k, 1][::3], c["X"][k, 2][::3] - ZP, c["N"][k, 1][::3], c["N"][k, 2][::3], scale=25, width=0.004, color="tab:blue")
    ax.set_ylim(-150, 70); ax.set_xlim(90, 200); ax.set_xlabel("Y mm（臉朝前＋）"); ax.legend(fontsize=9, loc="lower left")
    ax.set_title("⑤ 中線剖面（側面）\n藍箭頭＝側面剪影的 rim 點＋法線", fontsize=12)
    ax = fig.add_axes([0.5, 0.07, 0.2, 0.4])
    z0 = ZP - 38
    m = skin[np.abs(Vm[skin, 2] - z0) < 0.8]
    ax.plot(Vm[m, 0], Vm[m, 1], ".", ms=2.5, c="0.55"); ax.plot(V[m, 0], V[m, 1], ".", ms=2.5, c="tab:red")
    for v in views_for_slice:
        for kind, col in (("outer", "tab:blue"), ("inner", "tab:green")):
            c = cons_of(C, kind, v)
            if c is None: continue
            k = np.abs(c["X"][:, 2] - z0) < 4
            if k.any():
                ax.quiver(c["X"][k, 0], c["X"][k, 1], c["N"][k, 0], c["N"][k, 1], scale=18, width=0.005, color=col)
    ax.set_aspect("equal"); ax.set_xlim(-95, 95); ax.set_ylim(40, 200); ax.set_xlabel("X mm"); ax.set_ylabel("Y mm")
    ax.set_title("⑥ 鼻子高度的水平切面（瞳孔下 38 mm）\n灰＝原本　紅＝結果　箭頭＝這一層附近的 rim 點", fontsize=12)


def proc_rim(dst):
    plt = FG.mpl(); key = "rim-poisson"
    V, Vm, T, TP, C = load_hero(key)
    ph = FG.photos(); cams = FG.hero_cams()
    fig = plt.figure(figsize=(17, 11.5))
    sc = None
    for i, v in enumerate(VIEWS):
        ax = fig.add_axes([0.005 + i * 0.235, 0.53, 0.225, 0.38])
        sc = photo_panel(ax, ph, cams[v], v, C, title="①② %s：剪影輪廓取樣（彩點）\n灰點＝模板的 rim（法線⊥視線的那圈）" % VLAB[v]) or sc
    if sc is not None:
        cax = fig.add_axes([0.945, 0.56, 0.01, 0.32]); plt.colorbar(sc, cax=cax, label="照片 − 模板（mm，沿外法線）")
    body_panels(fig, plt, V, Vm, T, TP, C)
    ax = fig.add_axes([0.74, 0.05, 0.25, 0.44]); ax.axis("off")
    st = J(os.path.join(FMD, key, "hero", "hero_stats.json"))
    txt = ("做法\n"
           "① 4 張照片的剪影輪廓每 1 mm 取一點，算 2D 切線、外法線。\n"
           "② 正交相機下，輪廓背後的曲面點（rim）法線一定 ⊥ 視線、⊥ 輪廓切線\n"
           "    → 3D 法線＝Rᵀ[n₂, 0]：每個輪廓點都是「有坡向的表面點」。\n"
           "③ 深度沿射線不知道 → 先用模板最外圈 rim 的深度，\n"
           "    每輪用新網格重找 rim（3 輪，殘差 2～4 mm → 0.2～1.5 mm）。\n"
           "④ 自己寫的 Poisson（DST 解）：模板頂點＋法線當低權重先驗\n"
           "    （rim 點 12 mm 內漸弱），rim 點權重 10；\n"
           "    「差分 Poisson」＝rim 在模板位置 vs 量測位置各解一次，\n"
           "    兩個等值面沿法線的距離差＝位移 → 保留主角 MPFB 拓樸。\n"
           "地理對應：rim＝帶坡向的山脊斷線；Poisson＝坡向場積分成高程。\n\n"
           "主角：頂點位移 中位 %.2f、P90 %.2f、最大 %.1f mm" % (st["move_med"], st["move_p90"], st["move_max"]))
    ax.text(0, 1, txt, fontsize=11, va="top")
    fig.suptitle("方法 rim-poisson：輪廓生成線（rim）的切平面＋差分 Poisson —— 剪影每一點都變成「位置＋法線」的表面觀測", fontsize=15)
    for k, line in enumerate(ev_text(key).split("\n")):
        fig.text(0.03, 0.935 - k * 0.0, "", fontsize=1)
    fig.text(0.005, 0.005, ev_text(key).replace("\n", "　"), fontsize=9.5)
    FG.save_jpg(fig, os.path.join(dst, key + "_proc.jpg"))


def proc_inner(dst):
    plt = FG.mpl(); key = "inner-contours"
    V, Vm, T, TP, C = load_hero(key)
    ph = FG.photos(); cams = FG.hero_cams()
    fig = plt.figure(figsize=(17, 11.5))
    sc = None
    for i, v in enumerate(("q34L", "q34R")):
        cam = cams[v]; c = cons_of(C, "inner", v)
        ax = fig.add_axes([0.005 + i * 0.25, 0.53, 0.24, 0.38])
        bx = FG.crop_box(cam); im = np.asarray(ph[v]); x0, y0 = max(bx[0], 0), max(bx[1], 0)
        # 放大到鼻子
        q = FG.project(cam, np.array([[0, 150, ZP - 30]]))[0]; r = 45 * cam["s"]
        X0, X1, Y0, Y1 = int(q[0] - r), int(q[0] + r), int(q[1] - r), int(q[1] + r)
        ax.imshow(im[Y0:Y1, X0:X1])
        if c is not None and len(c["X"]):
            q0 = FG.project(cam, c["X0"])
            for a, b in zip(q0, c["uv"]):
                ax.plot([a[0] - X0, b[0] - X0], [a[1] - Y0, b[1] - Y0], c="yellow", lw=1)
            ax.scatter(q0[:, 0] - X0, q0[:, 1] - Y0, s=10, c="tab:blue", lw=0, label="模板預測的遮擋輪廓")
            sc = ax.scatter(c["uv"][:, 0] - X0, c["uv"][:, 1] - Y0, s=18, c=c["dmm"], cmap="RdBu_r", vmin=-3, vmax=3, marker="D", lw=0, label="照片找到的邊")
            ax.legend(fontsize=9, loc="lower left")
        ax.set_title("①② %s 鼻子放大：藍＝模板預測（法線·視線＝0、看得到、不在外剪影）\n菱形＝沿法線 ±12 px 找到的梯度最大處" % VLAB[v], fontsize=11)
        ax.axis("off")
    if sc is not None:
        cax = fig.add_axes([0.505, 0.56, 0.008, 0.32]); plt.colorbar(sc, cax=cax, label="位移 mm")
    # 診斷：偵測 vs 真值
    ax = fig.add_axes([0.58, 0.56, 0.4, 0.33]); ax.axis("off")
    dg = J(os.path.join(FMD, key, "diag_ba.json")) if os.path.exists(os.path.join(FMD, key, "diag_ba.json")) else None
    txt = ("③ 標準答案上量「找到的邊」準不準（鼻子區，驗收組 v01～v04）\n")
    if dg:
        r = [x for x in dg["rows"] if x["region"] == "nose"]
        txt += ("   偵測位移跟真值位移的誤差 中位 %.2f mm（什麼都不改＝%.2f），P90 %.2f\n"
                "   相關係數 %.2f（真值位移本來就小：模板 rim 離真臉的 rim 中位 %.2f mm）\n" % (
                    np.mean([x["err_med"] for x in r]), np.mean([x["zero_err_med"] for x in r]), np.mean([x["err_p90"] for x in r]),
                    np.nanmean([x["corr"] if x["corr"] is not None else np.nan for x in r]), np.mean([x["true_med"] for x in r])))
    txt += ("   顴骨線：灰黏土算圖幾乎沒有可用的邊（每顆頭 0～3 點，誤差 5 mm 以上）→ 只用鼻子。\n\n"
            "④ 位移轉 rim 約束（同 rim-poisson 的法線式），跟外剪影 rim 一起進差分 Poisson。\n"
            "地理對應：暈渲圖的「遮擋線」——前面的山脊擋住後面的谷，那條線就是高程斷層。")
    ax.text(0, 1, txt, fontsize=11, va="top")
    body_panels(fig, plt, V, Vm, T, TP, C, views_for_slice=("q34L", "q34R"))
    ax = fig.add_axes([0.74, 0.05, 0.25, 0.44]); ax.axis("off")
    st = J(os.path.join(FMD, key, "hero", "hero_stats.json"))
    n_in = sum(len(C[k]) for k in C.files if k.startswith("inner_") and k.endswith("_dmm"))
    ax.text(0, 1, "主角（AI 照片）\n內輪廓約束點 %d 個（最後一輪）\n頂點位移 中位 %.2f、P90 %.2f、最大 %.1f mm\n\n"
            "⑤⑥ 綠箭頭＝內輪廓 rim 點，藍＝外剪影 rim 點" % (n_in, st["move_med"], st["move_p90"], st["move_max"]), fontsize=11, va="top")
    fig.suptitle("方法 inner-contours：3/4 照片裡鼻子壓在臉頰上的「內部遮擋輪廓」當 rim 約束（外剪影拿不到的資訊）", fontsize=15)
    fig.text(0.005, 0.005, ev_text(key).replace("\n", "　"), fontsize=9.5)
    FG.save_jpg(fig, os.path.join(dst, key + "_proc.jpg"))


def proc_fp(dst):
    import cv2
    plt = FG.mpl(); key = "frontier-points"
    cams = FG.hero_cams(); ph = FG.photos()
    Mk = np.load(os.path.join(FMD, "hull", "hero_masks.npz"))
    fig = plt.figure(figsize=(17, 10.5))
    vd = {v: cams[v]["R"][2] for v in VIEWS}
    # ① 俯視示意：4 台相機都繞垂直軸轉 → 極平面法線 d1×d2 幾乎都是 ±Z
    ax = fig.add_axes([0.02, 0.5, 0.2, 0.38])
    th = np.linspace(0, 2 * np.pi, 100); ax.plot(80 * np.cos(th), 100 * np.sin(th) + 60, c="0.6")
    for v in VIEWS:
        d = vd[v]; p = np.array([0, 60]) - 230 * d[:2]
        ax.annotate("", xy=p + 90 * d[:2], xytext=p, arrowprops=dict(arrowstyle="->", lw=2))
        ax.text(p[0], p[1], VLAB[v], fontsize=11)
    ax.set_aspect("equal"); ax.set_xlim(-280, 280); ax.set_ylim(-150, 330); ax.axis("off")
    pairs = [(a, b) for i, a in enumerate(VIEWS) for b in VIEWS[i + 1:]]
    ns = []
    for a, b in pairs:
        n = np.cross(vd[a], vd[b]); n /= np.linalg.norm(n); ns.append(abs(n[2]))
    ax.set_title("① 俯視：4 台相機都繞垂直軸轉\n6 對的極平面法線 |n·Z| = %.3f～%.3f\n→ 極平面全是「水平面」" % (min(ns), max(ns)), fontsize=12)
    # ② 兩張剪影上的 n·X（≈高度）與區域極值
    for i, v in enumerate(("q34L", "side")):
        m = Mk[v].astype(np.uint8)
        cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        P = max(cs, key=len)[:, 0, :].astype(float) + 0.5
        n = np.cross(vd["q34L"], vd["side"]); n /= np.linalg.norm(n)
        c = cams[v]
        X = FG.C0 + np.stack([(P[:, 0] - c["t"][0]) / c["s"], (P[:, 1] - c["t"][1]) / c["s"], np.zeros(len(P))], 1) @ c["R"]
        cv = X @ n
        from scipy.ndimage import gaussian_filter1d
        cvs = gaussian_filter1d(cv, 6, mode="wrap")
        ext = []
        W = 40
        H_, W_ = m.shape
        for k in range(len(P)):
            idx = np.arange(k - W, k + W + 1) % len(P)
            if (cvs[k] >= cvs[idx].max() or cvs[k] <= cvs[idx].min()) and 4 < P[k, 0] < W_ - 4 and 4 < P[k, 1] < H_ - 4:
                ext.append(k)
        ax = fig.add_axes([0.25 + i * 0.25, 0.5, 0.23, 0.4])
        ax.imshow(np.asarray(ph[v]), alpha=0.6)
        s = ax.scatter(P[::4, 0], P[::4, 1], c=cvs[::4] - ZP, s=2, cmap="viridis")
        if ext:
            ax.scatter(P[ext, 0], P[ext, 1], s=60, facecolors="none", edgecolors="red", lw=2)
        ax.set_title("② %s 剪影：顏色＝n·X（≈高度，相對瞳孔）\n紅圈＝區域極值（候選前沿點）%d 個" % (VLAB[v], len(ext)), fontsize=12)
        ax.axis("off")
    plt.colorbar(s, ax=ax, fraction=0.04, label="mm")
    ax = fig.add_axes([0.77, 0.5, 0.22, 0.4]); ax.axis("off")
    E = J(os.path.join(FMD, key, "eval_test.json")); T_ = J(os.path.join(FMD, key, "eval_tune.json"))
    fs = E["fp_stats"]
    ax.text(0, 1, "③ 配對＋三角測量\n"
            "兩張剪影的極值，n·X 相同（±1.5 mm）、外法線同號\n→ 同一個表面點，兩條射線交會。\n"
            "σ＝相機擾動（0.4°、1.5 px、0.4%%）蒙地卡羅。\n\n"
            "結果：標準答案 12 顆頭（調整 8＋驗收 4）\n"
            "  每顆頭找到前沿點 %.1f 個（調整組 %.1f）\n"
            "  能進 krig 的 0 個 → krig＋前沿點＝krig\n\n"
            "原因（幾何退化）：前沿點要「曲面法線 ∥ 極平面法線」，\n"
            "這裡＝法線朝正上／正下，而且兩張都在外剪影上。\n"
            "臉上這種點只有頭頂（被裁掉／主角是頭髮）、下巴底\n"
            "（接脖子，不是剪影極值）、耳朵上緣（只在正面是剪影）。" % (fs["n_per_head"], T_["fp_stats"]["n_per_head"]), fontsize=11, va="top")
    ax = fig.add_axes([0.03, 0.05, 0.94, 0.38]); ax.axis("off")
    s0, s1 = E["summary_krig"], E["summary"]
    ax.text(0, 1, "④ 比較（驗收組 v01～v04，FM_CAM=ba）\n"
            "  krig（本次重跑）　　固定點 %.2f／%.2f　中線 %.2f　正面深度 %.2f／%.2f\n"
            "  krig＋前沿點　　　　固定點 %.2f／%.2f　中線 %.2f　正面深度 %.2f／%.2f（完全一樣：沒有可用的前沿點）\n"
            "  中性模型　　　　　　固定點 %.2f／%.2f　中線 %.2f　正面深度 %.2f／%.2f\n\n"
            "地理對應：大地測量的「切線交會」——兩個測站對同一座山的地平線切線，交點就是山頂（不用標記點）。\n"
            "要讓前沿點有用，相機要有「上下」的角度差（例如俯拍 30°／仰拍 30° 各一張）：極平面才會斜切過臉，\n"
            "鼻樑、顴骨、下巴前緣都會出現前沿點。現在 4 張全是水平環繞，所以這個方法在目前的照片組合下拿不到新測站。" % (
                s0["fixed_med"], s0["fixed_p90"], s0["mid_rms"], s0["surf_med"], s0["surf_p90"],
                s1["fixed_med"], s1["fixed_p90"], s1["mid_rms"], s1["surf_med"], s1["surf_p90"],
                s1["model_fixed_med"], s1["model_fixed_p90"], s1["model_mid_rms"], s1["model_surf_med"], s1["model_surf_p90"]), fontsize=12, va="top")
    fig.suptitle("方法 frontier-points：前沿點（Cipolla & Giblin）——兩張剪影在同一個極平面相切的地方＝同一個真表面點", fontsize=15)
    FG.save_jpg(fig, os.path.join(dst, key + "_proc.jpg"))


def skin(src, dst):
    """DGX 算圖（<key>__a|b__front|q34|side.png）→ <key>_skin.jpg（上＝方法結果、下＝原本主角）"""
    from PIL import Image, ImageDraw
    f22, f18 = FG.font(24), FG.font(20)
    NM = {"rim-poisson": "rim 切平面＋差分 Poisson", "inner-contours": "內部遮擋輪廓＋rim-poisson", "frontier-points": "krig＋前沿點（＝krig）"}
    for key, nm in NM.items():
        rows = [r for r in ("a", "b") if os.path.exists(os.path.join(src, "%s__%s__front.png" % (key, r)))]
        if not rows: print("缺算圖", key); continue
        S = 500; W = Image.new("RGB", (S * 3, S * len(rows)), FG.BGC); d = ImageDraw.Draw(W)
        for i, r in enumerate(rows):
            for j, v in enumerate(("front", "q34", "side")):
                im = Image.open(os.path.join(src, "%s__%s__%s.png" % (key, r, v))).convert("RGBA").resize((S, S), Image.LANCZOS)
                b = Image.new("RGB", (S, S), FG.BGC); b.paste(im, mask=im.split()[3]); W.paste(b, (j * S, i * S))
                d.text((j * S + 12, i * S + 10), ("正面", "3/4", "側面")[j], fill=(40, 40, 40), font=f18)
            d.text((12, i * S + S - 40), (nm if r == "a" else "原本主角（對照）") + "（統一膚色）", fill=(20, 20, 20), font=f22)
        FG.save_jpg(W, os.path.join(dst, key + "_skin.jpg"))


if __name__ == "__main__":
    if sys.argv[1] == "skin":
        skin(sys.argv[2], sys.argv[3])
    else:
        dst = sys.argv[1]
        for f in (proc_rim, proc_inner, proc_fp):
            try:
                f(dst)
            except Exception as e:
                import traceback; traceback.print_exc()
