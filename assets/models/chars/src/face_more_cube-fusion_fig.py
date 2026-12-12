# cube-fusion／vce-joint 的網頁圖（本機，純 numpy＋PIL；資料從 DGX out/cube-fusion/figdata_v01.npz、結果 json 拷貝下來）
#   python -X utf8 src/face_more_cube-fusion_fig.py proc <資料夾> <網頁 img 資料夾>      → cube-fusion_proc.jpg、vce-joint_proc.jpg
#   python -X utf8 src/face_more_cube-fusion_fig.py skin <算圖資料夾> <網頁 img 資料夾>   → cube-fusion_skin.jpg、vce-joint_skin.jpg
import os, sys, json
import numpy as np
from PIL import Image, ImageDraw, ImageFont

BG = (246, 245, 242)
BGC = (186, 186, 188)


def font(n, bold=False):
    for f in ((r"C:\Windows\Fonts\msjhbd.ttc",) if bold else ()) + (r"C:\Windows\Fonts\msjh.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"):
        if os.path.exists(f): return ImageFont.truetype(f, n)
    return ImageFont.load_default()


def div_col(v, lim):
    """藍（往內）—白—紅（往外）"""
    t = np.clip(np.nan_to_num(v) / lim, -1, 1)
    r = np.where(t > 0, 1.0, 1 + t); b = np.where(t < 0, 1.0, 1 - t); g = 1 - np.abs(t)
    c = np.stack([0.15 + 0.85 * r, 0.15 + 0.85 * g, 0.15 + 0.85 * b], -1)
    c[~np.isfinite(v)] = 0.75
    return (c * 255).astype(np.uint8)


def seq_col(v, lo, hi):
    t = np.clip((np.nan_to_num(v, nan=lo) - lo) / (hi - lo), 0, 1)
    stops = np.array([[250, 250, 235], [253, 200, 90], [230, 100, 40], [150, 20, 40], [60, 0, 40]], float)
    x = t * (len(stops) - 1); i = np.clip(np.floor(x).astype(int), 0, len(stops) - 2); f = (x - i)[:, None]
    c = stops[i] * (1 - f) + stops[i + 1] * f
    c[~np.isfinite(v)] = 190
    return c.astype(np.uint8)


def front_panel(V, T, col, size, box):
    """正面正射（x 橫、z 直），三角形依 Y 由後往前畫；col：每頂點 RGB"""
    x0, x1, z0, z1 = box
    sc = size / max(x1 - x0, z1 - z0)
    im = Image.new("RGB", (size, size), BG); d = ImageDraw.Draw(im)
    P = np.c_[(V[:, 0] - x0) * sc + (size - (x1 - x0) * sc) / 2, (z1 - V[:, 2]) * sc + (size - (z1 - z0) * sc) / 2]
    sel = T[(V[T, 2].mean(1) > z0 - 5) & (V[T, 2].mean(1) < z1 + 5) & (np.abs(V[T, 0].mean(1)) < max(abs(x0), abs(x1)) + 5)]
    n = np.cross(V[sel[:, 1]] - V[sel[:, 0]], V[sel[:, 2]] - V[sel[:, 0]])
    sel = sel[n[:, 1] > 0]
    order = np.argsort(V[sel, 1].mean(1))
    for t in sel[order]:
        c = col[t].mean(0).astype(int)
        d.polygon([tuple(P[k]) for k in t], fill=tuple(c))
    return im


def titled(im, title, f, sub=None, fs=None):
    h = 34 + (24 if sub else 0)
    W = Image.new("RGB", (im.size[0], im.size[1] + h), BG); W.paste(im, (0, h)); d = ImageDraw.Draw(W)
    d.text((6, 4), title, fill=(25, 25, 25), font=f)
    if sub: d.text((6, 34), sub, fill=(90, 90, 90), font=fs)
    return W


def legend_div(w, lim, label, f):
    im = Image.new("RGB", (w, 46), BG); d = ImageDraw.Draw(im)
    v = np.linspace(-lim, lim, w - 40); c = div_col(v, lim)
    for i, cc in enumerate(c): d.line([(20 + i, 4), (20 + i, 20)], fill=tuple(int(x) for x in cc))
    d.text((14, 22), "-%g" % lim, fill=(40, 40, 40), font=f); d.text((w // 2 - 6, 22), "0", fill=(40, 40, 40), font=f)
    d.text((w - 46, 22), "+%g" % lim, fill=(40, 40, 40), font=f); d.text((w // 2 + 20, 22), label, fill=(70, 70, 70), font=f)
    return im


def legend_seq(w, lo, hi, label, f):
    im = Image.new("RGB", (w, 46), BG); d = ImageDraw.Draw(im)
    v = np.linspace(lo, hi, w - 40); c = seq_col(v, lo, hi)
    for i, cc in enumerate(c): d.line([(20 + i, 4), (20 + i, 20)], fill=tuple(int(x) for x in cc))
    d.text((14, 22), "%g" % lo, fill=(40, 40, 40), font=f); d.text((w - 40, 22), "%g" % hi, fill=(40, 40, 40), font=f)
    d.text((w // 2 - 40, 22), label, fill=(70, 70, 70), font=f)
    return im


NAMEZH = dict(ict3dmm="ICT 3DMM 擬合", krig="克利金", featcurve="特徵曲線橡皮布", slice="切面法", pn="剖面網", hv="人體差異軸",
              btin="斷裂線 TIN", hillshade="暈渲比值", model="中性模型", cube="CUBE 融合", dem="σ 加權平均（dem-fusion）", gls="相關誤差 GLS 融合")


def table_img(rows, cols, w, f, fb, title=None):
    lh = 34
    im = Image.new("RGB", (w, lh * (len(rows) + 1) + (40 if title else 0) + 8), BG); d = ImageDraw.Draw(im)
    y = 4
    if title: d.text((10, y), title, fill=(20, 20, 20), font=fb); y += 40
    xs = [10] + [int(10 + w * c) for c in cols[1]]
    for j, c in enumerate(cols[0]): d.text((xs[j], y), c, fill=(60, 60, 60), font=fb)
    y += lh
    for r in rows:
        hl = r[-1] if isinstance(r[-1], bool) else False
        rr = r[:-1] if isinstance(r[-1], bool) else r
        if hl: d.rectangle([4, y - 2, w - 4, y + lh - 6], fill=(255, 236, 200))
        for j, c in enumerate(rr): d.text((xs[j], y), str(c), fill=(25, 25, 25), font=f)
        y += lh
    return im


def stack(ims, gap=10, bg=BG):
    W = max(i.size[0] for i in ims); H = sum(i.size[1] for i in ims) + gap * (len(ims) - 1)
    out = Image.new("RGB", (W, H), bg); y = 0
    for i in ims: out.paste(i, (0, y)); y += i.size[1] + gap
    return out


def row(ims, gap=8, bg=BG):
    H = max(i.size[1] for i in ims); W = sum(i.size[0] for i in ims) + gap * (len(ims) - 1)
    out = Image.new("RGB", (W, H), bg); x = 0
    for i in ims: out.paste(i, (x, 0)); x += i.size[0] + gap
    return out


def fit_w(im, w):
    h = int(im.size[1] * w / im.size[0]); return im.resize((w, h), Image.LANCZOS)


def summ(s):
    return "%.2f／%.2f" % (s["fixed_med"], s["fixed_p90"]), "%.2f" % s["mid_rms"], "%.2f／%.2f" % (s["surf_med"], s["surf_p90"])


def proc(src, dst):
    D = np.load(os.path.join(src, "figdata_v01.npz"), allow_pickle=False)
    R = json.load(open(os.path.join(src, "numbers.json"), encoding="utf-8"))
    V, T = D["V"], D["T"]
    skin = set(D["skin"].tolist())
    Ts = T[np.isin(T, list(skin)).all(1)]
    zc = np.median(V[D["skin"], 2])
    eyez = R["eye_z"]
    box = (-62, 62, eyez - 120, eyez + 45)
    f, fb, fs = font(20), font(22, True), font(17)
    PS = 230
    # ① 各方法 v01 誤差
    srcs = ["ict3dmm", "krig", "featcurve", "slice", "pn", "hv", "btin", "hillshade", "model"]
    p1 = []
    for s in srcs:
        e = D["err_" + s]; e = np.where(np.abs(e) < 25, e, np.nan)
        im = front_panel(V, Ts, div_col(e, 6.0), PS, box)
        p1.append(titled(im, NAMEZH[s], fs))
    r1 = stack([row(p1[:5]), row(p1[5:])])
    h1 = titled(stack([r1, legend_div(600, 6, "驗收頭 v01：沿真值法線的誤差 mm（紅＝太外、藍＝太內）", fs)]),
                "① 8 種已做方法＋中性模型在同一顆驗收頭上的結果（同一組 BA 相機、同一組標點雜訊）", fb)
    # ② σ 圖
    p2 = []
    for s in ["ict3dmm", "featcurve", "slice", "pn", "krig", "model"]:
        im = front_panel(V, Ts, seq_col(D["sig_" + s], 0.3, 6.0), PS, box)
        p2.append(titled(im, NAMEZH[s], fs))
    h2 = titled(stack([row(p2[:5]), legend_seq(600, 0.3, 6.0, "σ（mm）＝調整組 8 顆頭的 RMS 誤差，3D 高斯 4 mm 平滑", fs)]),
                "② 不確定度模型（像測深的 TPU）：每個方法、每個頂點一個 σ，只用調整組 t01～t08 算", fb)
    # ③ CUBE 假設數＋GLS 權重
    nh = D["nh"].astype(float); nh[nh == 0] = np.nan
    im_nh = titled(front_panel(V, Ts, seq_col(nh, 1, 4), PS, box), "CUBE 每頂點假設數", fs)
    names = [str(x) for x in D["names"]]
    w = D["w_gls"]
    p3 = [im_nh]
    for s in ["ict3dmm", "featcurve", "slice"]:
        k = names.index(s)
        p3.append(titled(front_panel(V, Ts, div_col(w[:, k], 1.0), PS, box), "GLS 權重：" + NAMEZH[s], fs))
    txt = Image.new("RGB", (PS + 40, PS + 34), BG); d = ImageDraw.Draw(txt)
    lines = ["CUBE：每頂點依 σ 由小到大", "收量測；差 ≤ 2.5σ 就併進", "同一個假設（卡爾曼更新），", "否則開新假設。選假設：", "支持權重最大；不明確時", "選最接近鄰點平滑面的。",
             "GLS：用調整組估各方法", "誤差的共變異數 C，", "權重 w = C⁻¹1／1ᵀC⁻¹1", "（共用相機 → 誤差相關）"]
    for i, l in enumerate(lines): d.text((6, 6 + i * 26), l, fill=(30, 30, 30), font=fs)
    p3.append(txt)
    h3 = titled(row(p3), "③ 選假設（CUBE）與相關誤差加權（GLS）；權重顏色：紅＝正、藍＝負、白＝0", fb)
    # ④ 融合結果
    p4 = []
    for s in ["dem", "cube", "gls"]:
        e = D["err_" + s]; e = np.where(np.abs(e) < 25, e, np.nan)
        p4.append(titled(front_panel(V, Ts, div_col(e, 6.0), PS, box), NAMEZH[s], fs))
    e = D["err_ict3dmm"]; p4.append(titled(front_panel(V, Ts, div_col(np.where(np.abs(e) < 25, e, np.nan), 6.0), PS, box), "參考：ICT 3DMM 單獨", fs))
    h4 = titled(row(p4), "④ 融合後同一顆頭的誤差（色階同 ①）", fb)
    # ⑤ 數字
    S = R["test"]
    rows = []
    for k, lab in R["order"]:
        if k in S: rows.append((lab,) + summ(S[k]) + (k in R.get("hl", []),))
    tb = table_img(rows, (["驗收組 v01～v04（mm）", "固定點 中位／P90", "中線 RMS", "正面深度 中位／P90"], [0.43, 0.62, 0.76]), 1500, f, fb,
                   "⑤ 正式數字（FM_CAM=ba、不做 ICP；點深度工具 GT_LOG：固定點 1.0／3.0、中線約 2.0）")
    top = stack([h1, h2])
    W = 1500
    out = stack([fit_w(top, W), fit_w(h3, W), fit_w(h4, W), tb], gap=14)
    out.save(os.path.join(dst, "cube-fusion_proc.jpg"), quality=85)
    print("存 cube-fusion_proc.jpg", out.size)
    # ---------------- vce-joint ----------------
    pm = []
    if "vce_modes" in D.files:
        for i, lab in enumerate(["第 1 個（整體平移）", "第 6 個", "第 21 個", "第 67 個（最細）"]):
            m = D["vce_modes"][i]; m = m / max(np.abs(m).max(), 1e-9)
            m = np.where(np.abs(m) > 0, m, np.nan)
            pm.append(titled(front_panel(V, Ts, div_col(m, 1.0), PS, box), lab, fs))
    g1 = titled(row(pm), "① 未知數：臉部網格 Laplacian 特徵向量（低頻→高頻）× 邊緣淡出，xyz 各一組，共 201 個係數（圖為 Y 分量）", fb)
    # 群組 σ 長條
    VS = R["vce_sig"]
    groups = ["lm_front", "lm_q34L", "lm_q34R", "lm_side", "sil_front", "sil_q34L", "sil_q34R", "sil_side", "prior"]
    gz = dict(lm_front="標點 正面", lm_q34L="標點 3/4 左", lm_q34R="標點 3/4 右", lm_side="標點 側面", sil_front="剪影 正面",
              sil_q34L="剪影 3/4 左", sil_q34R="剪影 3/4 右", sil_side="剪影 側面（剖面）", prior="先驗（平滑量）")
    bw = 1500; bh = 60 + 34 * len(groups)
    bar = Image.new("RGB", (bw, bh), BG); d = ImageDraw.Draw(bar)
    cfgs = list(VS.keys())
    colors = [(70, 120, 190), (220, 120, 50), (90, 160, 90)]
    vmax = max(max(VS[c].get(g, 0) for g in groups) for c in cfgs)
    for j, c in enumerate(cfgs):
        d.rectangle([260 + j * 380, 10, 280 + j * 380, 26], fill=colors[j]); d.text((288 + j * 380, 6), c, fill=(30, 30, 30), font=fs)
    for i, g in enumerate(groups):
        y = 44 + i * 34
        d.text((10, y), gz[g], fill=(30, 30, 30), font=fs)
        for j, c in enumerate(cfgs):
            v = VS[c].get(g)
            if v is None: continue
            L = int(1150 * v / vmax)
            d.rectangle([250, y + j * 9, 250 + L, y + j * 9 + 8], fill=colors[j])
            if j == len(cfgs) - 1 or True: d.text((256 + L, y + j * 9 - 6), "%.2f" % v, fill=(60, 60, 60), font=font(12))
    g2 = titled(bar, "② VCE 估出的各組 σ（驗收組 4 顆平均；標點單位＝px（7.6 px 標點為 7.6），剪影 px，先驗＝係數）", fb,
                "標點 σ ≈ 8～15 px：比標點本身的 7.6 px 大 → 模板頂點跟具名點對不準（耳屏等）；剪影 σ 被估得很小（0.2～2 px）→ 剪影權重太大、把相機誤差當成臉形", fs)
    pv = []
    for k, lab in R["vce_maps"]:
        if k in D.files:
            e = D[k]; pv.append(titled(front_panel(V, Ts, div_col(np.where(np.abs(e) < 25, e, np.nan), 6.0), PS, box), lab, fs))
    g3 = titled(row(pv), "③ 驗收頭 v01 誤差（沿真值法線 mm，色階同上）", fb)
    rows = []
    for k, lab in R["vce_order"]:
        if k in R["vce_test"]: rows.append((lab,) + summ(R["vce_test"][k]) + (k in R.get("vce_hl", []),))
    tb2 = table_img(rows, (["驗收組 v01～v04（mm）", "固定點 中位／P90", "中線 RMS", "正面深度 中位／P90"], [0.43, 0.62, 0.76]), 1500, f, fb,
                    "④ 正式數字（FM_CAM=ba、不做 ICP）")
    out = stack([fit_w(g1, 1500), g2, fit_w(g3, 1500), tb2], gap=14)
    out.save(os.path.join(dst, "vce-joint_proc.jpg"), quality=85)
    print("存 vce-joint_proc.jpg", out.size)


def skin(src, dst):
    views = ("front", "q34", "side"); vlab = ("正面", "3/4", "側面")
    f22, f18 = font(24, True), font(18)
    for key, rows in (("cube-fusion", [("a", "原本的正式主角（MPFB）"), ("b", "相關誤差 GLS 融合 8 種方法後（同一個 MPFB 網格，只動臉）")]),
                      ("vce-joint", [("a", "對照：ICT 3DMM 擬合（ict3dmm）"), ("b", "VCE 聯合平差（ICT 身分＋Laplacian 局部，σ 由資料估）")])):
        S = 500
        have = [r for r in rows if os.path.exists(os.path.join(src, "%s__%s__front.png" % (key, r[0])))]
        if not have: print("缺算圖", key); continue
        W = Image.new("RGB", (S * 3, S * len(have)), BGC); d = ImageDraw.Draw(W)
        for i, (r, lab) in enumerate(have):
            for j, v in enumerate(views):
                im = Image.open(os.path.join(src, "%s__%s__%s.png" % (key, r, v))).convert("RGBA").resize((S, S), Image.LANCZOS)
                b = Image.new("RGB", (S, S), BGC); b.paste(im, mask=im.split()[3]); W.paste(b, (j * S, i * S))
                d.text((j * S + 12, i * S + 10), vlab[j], fill=(40, 40, 40), font=f18)
            d.text((12, i * S + S - 40), lab, fill=(20, 20, 20), font=f22)
        W.save(os.path.join(dst, key + "_skin.jpg"), quality=85)
        print("存", key + "_skin.jpg", W.size)


if __name__ == "__main__":
    dict(proc=proc, skin=skin)[sys.argv[1]](sys.argv[2], sys.argv[3])
