# face_tex：過程圖（tex-<key>_proc.jpg）、主角三視角拼圖（tex-<key>_skin.jpg）、總表 SUMMARY.md、各方法 NOTES.txt
# 用法：
#   python src/face_tex_figs.py proc [key,...]          過程圖（本機，軟體光柵）
#   python src/face_tex_figs.py skin <Blender 算圖夾>     主角三視角＋參考照片
#   python src/face_tex_figs.py summary                  SUMMARY.md＋NOTES.txt
import os, sys, json, math
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_tex_lib as L
import face_tex_bench as B

KEYS = ["baseline", "direct", "bestview", "median", "krig", "mirror", "pyramid", "poisson", "delight", "reinhard", "histmatch",
        "landmark", "procedural", "deltakrig", "combo"]
NAME = {
    "baseline": "對照組：現有 hero01_tex 流程",
    "direct": "直接投影＋角度權重融合",
    "bestview": "最佳視角（勝者全拿＋羽化）",
    "median": "加權中位數融合",
    "krig": "測地克利金補洞",
    "mirror": "左右對稱補洞",
    "pyramid": "多頻段（Laplacian）融合",
    "poisson": "泊松梯度域接縫融合",
    "delight": "球諧估光去光照",
    "reinhard": "照片間校色（Reinhard）",
    "histmatch": "照片間校色（直方圖）",
    "landmark": "特徵點對齊（重解相機＋TPS）",
    "procedural": "分區色票＋程序紋理",
    "deltakrig": "色差克利金轉移（類 color-krig）",
    "combo": "組合：對齊＋去光＋校色＋多頻段＋補洞",
}
FIGLAB = {"weight_sum": "權重和（越亮越多照片看得到）", "winner": "最佳視角分區", "shading_front": "估出的正面陰影 S",
          "krig_fill": "克利金補出的顏色", "conf": "信心（cos 權重和）", "mirror_used": "用鏡射補的地方",
          "swatch": "8 mm 色票", "lowfreq": "色票模糊＝低頻", "delta_L": "照片−原貼圖 ΔL*（灰＝0）"}
VCOL = np.array([[0.85, 0.3, 0.3], [0.3, 0.7, 0.3], [0.3, 0.45, 0.9], [0.9, 0.75, 0.2]])
VNAME = {"front": "正面", "q34L": "左 3/4", "q34R": "右 3/4", "side": "右側面"}


def turbo(x):
    try:
        import matplotlib.cm as cm
        return cm.get_cmap("inferno")(np.clip(x, 0, 1))[..., :3]
    except Exception:
        return np.stack([x, x ** 2, 1 - x], -1)


def to_rgb(a, key):
    a = np.asarray(a, np.float32)
    if key == "winner":
        w = a.astype(int); out = np.full(a.shape + (3,), 0.15, np.float32)
        for i in range(4): out[w == i] = VCOL[i]
        return out
    if a.ndim == 2:
        if key in ("conf", "weight_sum"): a = np.clip(a / max(np.percentile(a, 99), 1e-6), 0, 1)
        return np.repeat(np.clip(a, 0, 1)[..., None], 3, 2)
    return L.l2s(np.clip(a, 0, 1)) if key in ("krig_fill", "swatch", "lowfreq", "tex") else np.clip(a, 0, 1)


def crop_box(h, pad=20):
    ys, xs = np.nonzero(h.face)
    return max(0, ys.min() - pad), min(h.res, ys.max() + pad), max(0, xs.min() - pad), min(h.res, xs.max() + pad)


def tile(img, w, hgt=None):
    im = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8))
    hgt = hgt or int(round(im.size[1] * w / im.size[0]))
    return im.resize((w, hgt), Image.LANCZOS)


def label(d, xy, s, f, fill=(20, 20, 20), bg=(255, 255, 255)):
    x, y = xy
    bb = d.textbbox((x, y), s, font=f)
    d.rectangle([bb[0] - 4, bb[1] - 3, bb[2] + 4, bb[3] + 3], fill=bg)
    d.text((x, y), s, fill=fill, font=f)


def proc(key):
    hL, dL, oref = B.ctx_lee(); hH, ph = B.ctx_hero()
    M = json.load(open(os.path.join(L.FT, key, "metrics.json"), encoding="utf-8"))
    F = np.load(os.path.join(B.CACHE, "figs_%s.npz" % key), allow_pickle=True)["d"].item()
    W = 1500; f28, f20, f17 = L.font(28), L.font(20), L.font(17)
    rows = []
    # --- 標題列 ---
    top = Image.new("RGB", (W, 92), (246, 244, 239)); d = ImageDraw.Draw(top)
    d.text((16, 10), "%s（%s）" % (NAME[key], key), fill=(20, 20, 20), font=f28)
    c, i = M["lee"]["cons"], M["lee"]["inc"]
    d.text((16, 54), "Lee 一致：UV ΔE 中位 %.2f／P90 %.2f，高頻相關 %.2f　｜　Lee 不一致（AI 照片模擬）：UV ΔE %.2f／%.2f，高頻相關 %.2f，接縫比 %.2f" % (
        c["uv_med"], c["uv_p90"], c["hf_corr"], i["uv_med"], i["uv_p90"], i["hf_corr"], i["seam_ratio"]), fill=(60, 60, 60), font=f17)
    rows.append(top)
    # --- 第 1 排：輸入照片（不一致組）＋方法中間圖 ---
    S = 250
    r1 = Image.new("RGB", (W, S + 30), (255, 255, 255)); d = ImageDraw.Draw(r1)
    for k, v in enumerate(B.VIEWS):
        p = dL["inc"]["photos"][v][112:912, 112:912]
        r1.paste(tile(p, S, S), (k * S, 30))
        label(d, (k * S + 6, 34), VNAME[v], f17)
    d.text((6, 4), "① 輸入：4 張「不一致」照片（燈光、色調、五官偏移各不同）", fill=(20, 20, 20), font=f20)
    figs = F["lee_inc"][2]
    y0, y1, x0, x1 = crop_box(hL)
    ks = [k for k in figs if k in FIGLAB][:2]
    for j, k in enumerate(ks):
        a = np.asarray(figs[k], np.float32)
        a = a[y0:y1, x0:x1]
        r1.paste(tile(to_rgb(a, k), S, S), (4 * S + j * S, 30))
        label(d, (4 * S + j * S + 6, 34), "② " + FIGLAB[k], f17)
    if key in ("landmark", "combo"):
        r1.paste(landmark_panel(hL, dL), (4 * S + len(ks) * S if len(ks) < 2 else 5 * S, 30)) if len(ks) < 2 else None
    rows.append(r1)
    # --- 第 2 排：Lee 結果 ---
    S2 = 300
    r2 = Image.new("RGB", (W, S2 + 30), (255, 255, 255)); d = ImageDraw.Draw(r2)
    tex, dE, _ = F["lee_inc"]
    tex = np.asarray(tex, np.float32); dE = np.asarray(dE, np.float32)
    r2.paste(tile(L.l2s(tex[y0:y1, x0:x1]), S2, S2), (0, 30)); label(d, (6, 34), "③ 重建貼圖（UV，臉部）", f17)
    r2.paste(tile(L.l2s(hL.gt[y0:y1, x0:x1]), S2, S2), (S2, 30)); label(d, (S2 + 6, 34), "標準答案 Map-COL", f17)
    em = turbo(dE / 20.0) * hL.cov[..., None]
    r2.paste(tile(em[y0:y1, x0:x1], S2, S2), (2 * S2, 30)); label(d, (2 * S2 + 6, 34), "ΔE2000（黑 0 → 亮 20）", f17)
    pv = B.preview(hL, tex, views=((0, 0), (40, 0)), size=300, lit=False)
    r2.paste(tile(pv, 2 * S2, S2), (3 * S2, 30)); label(d, (3 * S2 + 6, 34), "④ 新貼圖投回 Lee（不打光；正面、左 3/4）", f17)
    d.text((6, 4), "Lee 頭（不一致組）結果", fill=(20, 20, 20), font=f20)
    rows.append(r2)
    # --- 第 3 排：主角 ---
    r3 = Image.new("RGB", (W, S2 + 30), (255, 255, 255)); d = ImageDraw.Draw(r3)
    th = np.asarray(F["hero"][0], np.float32)
    hy0, hy1, hx0, hx1 = crop_box(hH)
    r3.paste(tile(L.l2s(th[hy0:hy1, hx0:hx1]), S2, S2), (0, 30)); label(d, (6, 34), "⑤ 主角新貼圖（臉部範圍）", f17)
    t2 = L.s2l(L.load_rgb(os.path.join(L.FT, key, "hero01_face_c_%s.jpg" % key)))
    import cv2
    t2 = cv2.resize(t2, (B.RES, B.RES), interpolation=cv2.INTER_AREA)
    pv = B.preview(hH, t2, views=((0, 0), (-35, 0), (-90, 0)), size=300, lit=True)
    r3.paste(tile(pv, 3 * S2, S2), (S2, 30)); label(d, (S2 + 6, 34), "⑥ 主角預覽（軟體光柵、簡單打光；正式三視角見 _skin 圖）", f17)
    pr = ph["photos"]["front"][150:1258, 150:1258]
    r3.paste(tile(pr, S2, S2), (4 * S2, 30)); label(d, (4 * S2 + 6, 34), "參考照（正面）", f17)
    hm = M["hero"]
    d.text((6, 4), "主角（01-hero.glb 臉部網格不動，只換 M_face 貼圖；臉部範圍外沿用原貼圖）　正面重投影 ΔE %.2f、接縫比 %.2f" % (hm["reproj_front_dE"], hm["seam_ratio"]),
           fill=(20, 20, 20), font=f20)
    rows.append(r3)
    H = sum(r.size[1] for r in rows)
    out = Image.new("RGB", (W, H), (255, 255, 255)); y = 0
    for r in rows: out.paste(r, (0, y)); y += r.size[1]
    os.makedirs(L.SITE, exist_ok=True)
    out.save(os.path.join(L.SITE, "tex-%s_proc.jpg" % key), quality=85)
    out.save(os.path.join(L.FT, key, "proc.jpg"), quality=85)
    print("存", "tex-%s_proc.jpg" % key, out.size)


def landmark_panel(h, d, S=250):
    """正面不一致照片：標點（綠）vs 給的相機投影（紅）"""
    v = "front"; D = d["inc"]
    im = Image.fromarray((D["photos"][v] * 255).astype(np.uint8)); dr = ImageDraw.Draw(im)
    for k, p in D["labels"][v].items():
        q, _ = L.proj(D["cams_given"][v], h.lm3[k]); q = q[0]
        dr.line([tuple(q), tuple(p)], fill=(255, 255, 0), width=2)
        dr.ellipse([p[0] - 5, p[1] - 5, p[0] + 5, p[1] + 5], outline=(0, 200, 0), width=3)
        dr.ellipse([q[0] - 4, q[1] - 4, q[0] + 4, q[1] + 4], fill=(230, 30, 30))
    im = im.crop((250, 250, 774, 774)).resize((S, S), Image.LANCZOS)
    dd = ImageDraw.Draw(im); dd.text((6, 6), "標點(綠) vs 投影(紅)", fill=(255, 255, 255), font=L.font(16))
    return im


def skin(rdir):
    from PIL import ImageFont
    f20, f26 = L.font(20), L.font(26)
    BGC = (186, 186, 188)
    ph_files = {"front": "01-hero-photo-front.jpg", "q34": "01-hero-photo-34R.jpg", "side": "01-hero-photo-sideR.jpg"}
    J = json.load(open(os.path.join(L.CHARS, "face_loop", "ref_photo_landmarks.json"), encoding="utf-8"))
    # 參考照裁切：以兩眼／鼻尖附近為中心，跟算圖的頭部大小接近（算圖頭寬約 0.42×畫面）
    crops = {"front": (714, 700, 560), "q34": (720, 700, 560), "side": (845, 700, 560)}
    S = 500
    refrow = Image.new("RGB", (S * 3, S), BGC)
    for j, (v, fn) in enumerate(ph_files.items()):
        im = Image.open(os.path.join(L.ROOT, "assets", "concept", "characters-v5", "photo", fn)).convert("RGB")
        cx_, cy_, r = crops[v]
        refrow.paste(im.crop((cx_ - r, cy_ - r, cx_ + r, cy_ + r)).resize((S, S), Image.LANCZOS), (j * S, 0))
    for key in KEYS + ["orig"]:
        p0 = os.path.join(rdir, "%s__a__front.png" % key)
        if not os.path.exists(p0): continue
        W = Image.new("RGB", (S * 3, S * 2 + 40), (246, 244, 239)); d = ImageDraw.Draw(W)
        d.text((12, 6), "%s（%s）：上＝主角換新臉部貼圖（face_skin 同一套燈光鏡頭），下＝參考照片" % (NAME.get(key, "原本貼圖"), key), fill=(20, 20, 20), font=f20)
        for j, v in enumerate(("front", "q34", "side")):
            im = Image.open(os.path.join(rdir, "%s__a__%s.png" % (key, v))).convert("RGBA").resize((S, S), Image.LANCZOS)
            b = Image.new("RGB", (S, S), BGC); b.paste(im, mask=im.split()[3]); W.paste(b, (j * S, 40))
        W.paste(refrow, (0, 40 + S))
        for j, lab in enumerate(("正面", "3/4（右臉）", "側面（右）")):
            label(d, (j * S + 10, 48), lab, f20)
        nm = "tex-%s_skin.jpg" % key
        W.save(os.path.join(L.SITE, nm), quality=85)
        if key in KEYS: W.save(os.path.join(L.FT, key, "skin.jpg"), quality=85)
        print("存", nm, W.size)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "proc":
        ks = sys.argv[2].split(",") if len(sys.argv) > 2 else KEYS
        for k in ks: proc(k)
    elif cmd == "skin":
        skin(sys.argv[2])


# =============================================================================================
# 總表＋各方法 NOTES
# =============================================================================================
TXT = {
 "baseline": ("主角：現在遊戲裡的 hero01_face_c（MPFB 皮膚＋程式畫的眉、唇、摺痕、毛孔、痣），不用照片。Lee：模擬同一種做法＝手調膚色模板（正面照片臉部中位色＋唇色＋毛孔雜訊）。",
              "模板只有一個膚色＋唇色", "跟照片無關：高頻相關 0、眉毛／鬍渣／紅暈全部沒有。一致組反而比不一致組差（一致組的正面照片有燈光明暗，中位色偏暗）。當作對照組。"),
 "direct": ("每個貼圖格投到 4 張照片（z-buffer＋背面剔除判斷看不看得到），權重 cos(法線,視線)^3 加權平均；看不到的用 UV 推拉補。",
            "權重 cos^3、可見深度容差 2 mm、cos>0.08", "細節最好（一致組高頻相關 0.87），但燈光明暗整個烘進貼圖（P90 14）；不一致組五官偏移 → 高頻相關掉到 0.29，痣、嘴唇出現疊影。"),
 "bestview": ("每格只取最正對的那張照片（7×7 眾數平滑去碎塊、分界羽化 3 格）。",
              "眾數平滑 σ2、羽化 σ3", "不一致組細節不會被平均糊掉（能量比 1.03），但分界兩邊色調不同 → 接縫比最高之一；高頻相關反而比平均低（只取一張，偏移沒有被平均掉）。"),
 "median": ("加權中位數：依亮度排序，取累積權重過半的那張（只有兩張看得到時退回平均）。",
            "≥3 張才用中位數", "一致組＝direct；不一致組最差（ΔE 7.94／P90 14.5，接縫比 1.39）：每張照片色調不同時，中位數在相鄰格子間換來換去，產生斑駁。照片要先校色才適合。"),
 "krig": ("direct 之後，信心低（cos 權重和 <0.15）的頂點當目標，信心夠的頂點當測站，網格邊圖測地距離＋普通克利金（指數共變異）補回，再依信心混合。",
          "range 14 mm、塊金 0.15、最近 24 站、60 mm 內", "看不到的區域誤差明顯下降（一致組 6.2→4.8、不一致組 10.0→5.6），整體中位數小幅進步；看得到的地方不變。適合當補洞的標準做法。"),
 "mirror": ("信心低的格子拿 3D 鏡射（x→−x）那一格的顏色，剩下用克利金補。",
            "鏡射搜尋 3 mm 內、信心門檻 0.15", "看不到區域在不一致組最好（5.26），但一致組的「其他」區（下巴下、耳前）反而變差：燈光是單邊的，鏡射過去把亮暗也搬過去；痣、斑這種不對稱特徵也會被複製。"),
 "pyramid": ("多頻段融合：每張照片在 UV 各建 7 層 Laplacian 金字塔，細 3 層只取最佳視角（勝者遮罩逐層模糊），粗 4 層用 cos 權重平均。",
             "7 層、分界在第 3 層", "高頻能量保留（不一致組 0.95 vs 平均 0.83），P90 小降；但五官偏移的問題它解不了（相關 0.23）。主角接縫比 1.88→1.59。"),
 "poisson": ("screened Poisson：梯度取最佳視角（跨分界時兩張梯度平均），低頻用 λ 拉向加權平均，共軛梯度解。",
             "λ=0.006、CG 500 次、Jacobi 前置", "數字跟 pyramid 差不多、略差；計算慢一倍。分界的色階跳動被抹平，但跟 pyramid 一樣解不了偏移。"),
 "delight": ("每張照片估 9 係數 SH 光照（IRLS 降權眉毛、嘴唇），陰影正規化成臉部中位數 1，albedo＝顏色／S，各張通道增益對齊正面；陰影很暗的格子降權。",
             "SH 2 階、IRLS 4 輪、S 下限 0.25、0.2～0.5 降權", "單項效果最大：一致組 ΔE 4.81→3.87、算圖 P90 13.0→6.3（燈光明暗被拿掉）。不一致組中位數也降（7.2→5.5），但各張估的光不一樣 → 接縫比 1.43、P90 沒降。主角膚色變淡（照片本身偏白）。"),
 "reinhard": ("照片間校色：每張的 Lab 平均／標準差對到「其他照片的加權共識」（只用重疊區、標準差比截 0.7～1.4），做 2 輪，再直接融合。",
              "共識參考、2 輪", "一致組沒影響（本來就一致）；不一致組 ΔE 7.20→6.34、P90 11.7→10.7。第一版對到「正面」，正面自己色偏時 P90 爆到 27 → 改成對共識。"),
 "histmatch": ("同上，但每個 Lab 通道用 CDF（直方圖）對 CDF，能對上伽瑪／對比曲線差異。",
               "共識參考、2 輪、1～99 百分位", "校色類最好：不一致組 ΔE 6.04／P90 10.1。代價是高頻能量比降到 0.64（直方圖壓縮了對比）。"),
 "landmark": ("每張照片用標點（眼角、鼻、嘴、下巴…；耳朵不用）穩健重解透視相機，剩餘偏移用薄板樣條 TPS 內插成位移場（離標點太遠淡出），取樣時把模型投影位置推到照片上對應的五官。",
              "soft_l1 6 px、TPS smoothing 4、遠處淡出到 0.3", "唯一能救「五官偏移」的方法：不一致組高頻相關 0.29→0.45（痣、唇線不再疊影），P90 11.7→11.35。主角照片跟模型差很多（耳朵 25 mm、下巴 15 mm、相機重投影中位 10～18 px），TPS 把照片五官拉到模型五官上。"),
 "procedural": ("去光照＋融合＋克利金得到 albedo → 8 mm 3D 方格色票（中位數）模糊成低頻 → 每區量毛孔標準差、深色斑點密度與深度 → 帶通雜訊＋隨機雀斑。",
                "色票 8 mm、模糊 σ6、斑點門檻 3σ", "低頻很準（一致組 P90 8.7、不一致組 9.0，P90 第二好），而且完全沒有接縫、不怕偏移；但細節是隨機的（高頻相關 0.03～0.06、能量比 0.45），照片上特定的痣不見了。適合當「底色層」。"),
 "deltakrig": ("類比怪物 color-krig：不換掉原貼圖，只把「去光照後的照片顏色 − 原貼圖」的 Lab 差低通（σ8）當測站、網格克利金補到看不到的地方，再加回原貼圖。",
               "低通 σ8、信心門檻 0.15", "接縫比最低（1.03）、P90 10～11，保留原貼圖全部細節；但細節是原貼圖的（Lee 上相關 0.04），照片的眉毛、痣只剩模糊的色塊。主角最安全的升級路線（膚色分布照照片、質感不變）。"),
 "combo": ("特徵點對齊 → SH 去光照 → Reinhard 校色（共識）→ 多頻段融合 → 對稱補洞 → 克利金補洞。",
           "同各單項", "綜合最好：一致組 ΔE 3.72／P90 8.36（全部第一），不一致組 4.82／10.0、算圖 4.39／7.94（中位數第一）、高頻相關 0.39（只輸 landmark）。主角：五官對齊、燈光去掉、膚色偏淡（照片本身偏白，臉頰 sRGB 約 196,157,136；原貼圖 188,139,115）。"),
}


def summary():
    rows = []
    for k in KEYS:
        M = json.load(open(os.path.join(L.FT, k, "metrics.json"), encoding="utf-8"))
        rows.append((k, M))
    best_c = min(rows, key=lambda r: r[1]["lee"]["cons"]["uv_med"])[0]
    best_i = min(rows, key=lambda r: r[1]["lee"]["inc"]["uv_med"])[0]
    o = ["# 主角臉部：顏色貼圖改善實驗總表（face_tex）", "",
         "2026-12-13，Claude。只做實驗：**沒有換進遊戲、沒有改 01-hero.glb、沒有 commit**。法線／凹凸貼圖由另一個 agent 做。", "",
         "## 標準答案怎麼量", "",
         "- 標準答案頭：LeePerrySmith 掃描頭（CC-BY 3.0，Lee Perry-Smith／triplegangers.com）＋真膚色貼圖 Map-COL（1024，v 要翻）。用 face_more Lee 頭的相似變換放到英雄座標（`_gt/lee_xf.npz`）。",
         "- 合成照片：自寫軟體光柵（2× 超取樣），4 張＝正面、左 3/4（35°）、右 3/4、右側面（跟主角照片同一組），1 m 外、f 3000 px、1024²。燈光＝Lambert（主光左前上＋補光＋環境）＋白色高光，曝光讓正面臉部陰影中位數＝1，加 1.2/255 雜訊。",
         "- **一致組**：同一組燈光、真相機、沒有偏移。",
         "- **不一致組（模擬 AI 照片，主角的真實狀況）**：每張主光方向／強度／冷暖不同、各自自動曝光、通道增益 ±10%、伽瑪 0.88～1.12、飽和度 ±15%；眼、眉、鼻、嘴各加 4～10 px 的局部偏移（高斯位移場）；給方法用的相機有誤差（角度 ±2°、焦距 ±2%、平移 ±4 px、滾轉 ±1°）；標點＝偏移後的真位置＋1.5 px 雜訊。",
         "- 指標（臉部範圍＝下巴到眼上 70 mm、耳前 12 mm 以內，貼圖格 1024²）：",
         "  - UV ΔE2000 中位數／P90（重建 vs Map-COL）；算圖 ΔE＝不打光投回 3 個新視角（正面、左 50°、右下 25°）的臉部像素。",
         "  - 分區中位數：額頭、臉頰、鼻、唇、眼周、其他（下巴、下顎）。",
         "  - 高頻：L* 帶通（σ0.8−σ3）標準差比（能量比，1＝一樣銳利）與相關係數（1＝細節位置也對）。",
         "  - 接縫比：誤差場梯度在「最佳視角分界帶」內／帶外（1＝看不出接縫）。",
         "- 主角沒有標準答案：列「正面照片重投影 ΔE」（新貼圖不打光投回正面照片的差，照片有燈光所以去光照的方法會比較高，只當參考）、接縫比（用新貼圖自己的梯度）、臉頰中位色。", "",
         "## Lee 頭（一致／不一致）", "",
         "| # | 方法 | 一致 UV ΔE 中位／P90 | 一致 算圖 中位／P90 | 一致 高頻 能量比／相關 | 不一致 UV ΔE 中位／P90 | 不一致 算圖 中位／P90 | 不一致 高頻 能量比／相關 | 不一致 接縫比 | 不一致 看不到區 ΔE |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for n, (k, M) in enumerate(rows):
        c, i = M["lee"]["cons"], M["lee"]["inc"]
        o.append("| %d | %s `%s` | %.2f／%.2f | %.2f／%.2f | %.2f／%.2f | %.2f／%.2f | %.2f／%.2f | %.2f／%.2f | %.2f | %.2f |" % (
            n, NAME[k], k, c["uv_med"], c["uv_p90"], c["r_med"], c["r_p90"], c["hf_ratio"], c["hf_corr"],
            i["uv_med"], i["uv_p90"], i["r_med"], i["r_p90"], i["hf_ratio"], i["hf_corr"], i["seam_ratio"], i["uv_med_unseen"]))
    o += ["", "臉部範圍有 %.0f%% 的貼圖格至少一張照片看得到（剩下是下巴下面、左耳前）。" % (rows[0][1]["lee"]["cons"]["coverage"] * 100), "",
          "## 分區 ΔE 中位數（不一致組）", "", "| 方法 | " + " | ".join(["額頭", "臉頰", "鼻", "唇", "眼周", "其他"]) + " |", "|---" * 7 + "|"]
    for k, M in rows:
        r = M["lee"]["inc"]["region"]
        o.append("| %s | " % k + " | ".join("%.2f" % r.get(x, float("nan")) for x in ["額頭", "臉頰", "鼻", "唇", "眼周", "其他"]) + " |")
    o += ["", "## 主角（01-hero.glb 臉部網格不動，只換 M_face 貼圖）", "",
          "| 方法 | 正面照片重投影 ΔE | 接縫比 | 臉頰中位色 sRGB | 過程圖 | 三視角 |", "|---|---|---|---|---|---|"]
    for k, M in rows:
        h = M["hero"]
        o.append("| %s | %.2f | %.2f | %s | tex-%s_proc.jpg | tex-%s_skin.jpg |" % (k, h["reproj_front_dE"], h["seam_ratio"], tuple(h["skin_srgb"]), k, k))
    o += ["", "主角相機：用 `face_loop/ref_photo_landmarks.json` 的照片標點對 `face_3dgen/probe_base_lm.json` 模型點，透視 f 固定 85 mm 等效（3324 px），穩健最小平方。重投影中位 10～18 px（RMS 25～44 px，耳朵差 25 mm、下巴差 15 mm）→ 照片跟模型本來就對不準，這就是主角的「不一致」。", "",
          "## 結論", "",
          "- **最好：combo（組合）**。一致組 UV ΔE %.2f／P90 %.2f、不一致組 %.2f／%.2f（兩組中位數都第一%s）。" % (
              rows[-1][1]["lee"]["cons"]["uv_med"], rows[-1][1]["lee"]["cons"]["uv_p90"], rows[-1][1]["lee"]["inc"]["uv_med"], rows[-1][1]["lee"]["inc"]["uv_p90"],
              "" if best_c == best_i == "combo" else "；單項最好：一致 %s、不一致 %s" % (best_c, best_i)),
          "- 單項貢獻：去光照（delight）對膚色最有效；特徵點對齊（landmark）是唯一能保住細節位置的（AI 照片的痣、唇線疊影）；克利金／對稱補看不到的地方；校色（histmatch／reinhard）修色調不一致；多頻段、泊松主要改善接縫。",
          "- 低頻派（procedural、deltakrig）P90 很低、沒有接縫，但細節不是照片的。deltakrig 保留原貼圖質感、只改膚色分布，是風險最低的升級；combo 才能把照片上的眉形、痣、唇色真的帶進來。",
          "- 加權中位數在照片色調不一致時最差，要先校色。",
          "- 主角實際問題：照片比模型白（臉頰約 196,157,136 vs 原貼圖 188,139,115）、照片裡的痣位置各張不一樣、模型眼瞼／嘴唇跟照片差 3～4 mm。要換進遊戲前建議：combo 的低頻＋原貼圖的高頻，或膚色再往原貼圖色調拉（這輪沒做，等使用者看圖決定）。",
          "- Blender 三視角看到的問題：新貼圖只換臉部範圍，下顎／脖子交界、耳前看得到新舊兩種膚色的分界（照片膚色比原貼圖淡）；照片上的痣在不同照片位置不同，融合後有些變淡或重影（landmark／combo 比較少）。", "",
          "## 檔案", "",
          "- 程式：`src/face_tex_lib.py`（光柵、色彩、GLB）、`src/face_tex_bench.py`（標準答案、合成照片、觀測、指標、主角）、`src/face_tex_ops.py`（各運算）、`src/face_tex_<key>.py`（15 個方法）、`src/face_tex_figs.py`（圖、總表）、`src/face_tex_render_bl.py`（Blender 三視角，沿用 face_skin_render.py 的燈光鏡頭）。",
          "- 資料：`face_tex/<key>/`（NOTES.txt、metrics.json、lee_cons_tex.jpg、lee_inc_tex.jpg、hero01_face_c_<key>.jpg（2048）、proc.jpg、skin.jpg）；`face_tex/_gt/`（Lee 頭、貼圖、授權、變換）；`face_tex/renders/`（Blender 原始算圖）；`face_tex/_cache/`（快取）。",
          "- 網頁圖：scratchpad `facesite/img/tex-<key>_proc.jpg`、`tex-<key>_skin.jpg`（另有 tex-orig_skin.jpg＝原本貼圖）。", "",
          "## 重跑", "", "```",
          "python C:/Users/ethan/AppData/Local/Temp/claude/s/815745965785/scratchpad/local_run.py python -X utf8 src/face_tex_<key>.py      # 每個約 1.5 分鐘（含快取）",
          "python -X utf8 src/face_tex_figs.py proc            # 過程圖",
          "# DGX：上傳 face_tex/*/hero01_face_c_*.jpg 到 workspace/facetex/in，跑 face_tex/_cache/dgx_render.sh（facemethods_run.sh 包住）",
          "python -X utf8 src/face_tex_figs.py skin face_tex/renders   # 三視角拼圖",
          "python -X utf8 src/face_tex_figs.py summary         # 本檔＋各 NOTES.txt", "```"]
    open(os.path.join(L.FT, "SUMMARY.md"), "w", encoding="utf-8").write("\n".join(o) + "\n")
    for k, M in rows:
        pr, pa, cc = TXT[k]
        c, i, h = M["lee"]["cons"], M["lee"]["inc"], M["hero"]
        t = ["%s（%s）—— 主角臉部顏色貼圖實驗（2026-12-13）" % (NAME[k], k), "=" * 40, "",
             "一、原理", pr, "", "二、參數", pa, "",
             "三、數字（Lee 標準答案頭）",
             "  一致組：UV ΔE2000 中位 %.2f／P90 %.2f；算圖 %.2f／%.2f；高頻 能量比 %.2f、相關 %.2f；中頻相關 %.2f；接縫比 %.2f；看得到 %.2f／看不到 %.2f" % (
                 c["uv_med"], c["uv_p90"], c["r_med"], c["r_p90"], c["hf_ratio"], c["hf_corr"], c["mf_corr"], c["seam_ratio"], c["uv_med_seen"], c["uv_med_unseen"]),
             "    分區：" + "、".join("%s %.2f" % kv for kv in c["region"].items()),
             "  不一致組：UV ΔE2000 中位 %.2f／P90 %.2f；算圖 %.2f／%.2f；高頻 能量比 %.2f、相關 %.2f；中頻相關 %.2f；接縫比 %.2f；看得到 %.2f／看不到 %.2f" % (
                 i["uv_med"], i["uv_p90"], i["r_med"], i["r_p90"], i["hf_ratio"], i["hf_corr"], i["mf_corr"], i["seam_ratio"], i["uv_med_seen"], i["uv_med_unseen"]),
             "    分區：" + "、".join("%s %.2f" % kv for kv in i["region"].items()),
             "  主角：正面照片重投影 ΔE %.2f、接縫比 %.2f、臉頰中位色 sRGB %s" % (h["reproj_front_dE"], h["seam_ratio"], tuple(h["skin_srgb"])),
             "", "四、結論／失敗原因", cc, "",
             "五、檔案",
             "  lee_cons_tex.jpg／lee_inc_tex.jpg：Lee 重建貼圖（1024）；hero01_face_c_%s.jpg：主角新臉部貼圖（2048，臉部範圍外＝原貼圖，羽化 10 格）" % k,
             "  proc.jpg（＝網頁 tex-%s_proc.jpg）過程圖；skin.jpg（＝tex-%s_skin.jpg）Blender 三視角＋參考照；metrics.json 全部數字" % (k, k),
             "", "六、重跑",
             "  python C:/Users/ethan/AppData/Local/Temp/claude/s/815745965785/scratchpad/local_run.py python -X utf8 src/face_tex_%s.py" % k,
             "  （共用：src/face_tex_bench.py、face_tex_ops.py、face_tex_lib.py；總表 face_tex/SUMMARY.md）"]
        open(os.path.join(L.FT, k, "NOTES.txt"), "w", encoding="utf-8").write("\n".join(t) + "\n")
    print("SUMMARY.md＋NOTES 完成")


if __name__ == "__main__" and sys.argv[1] == "summary":
    summary()
