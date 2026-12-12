# 法線／凹凸貼圖實驗：過程圖（nrm-<key>_proc.jpg）、總表 SUMMARY.md、各方法 NOTES.txt
#   用法（DGX fm 容器）：python -X utf8 /fm/src/face_nrm_figs.py figs [key,...]   → /fm/out/face-nrm/img/
#                        python -X utf8 /fm/src/face_nrm_figs.py summary          → /fm/out/face-nrm/SUMMARY.md、<key>/NOTES.txt
import os, sys, json, glob
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_nrm_common as N

KEYS = ["sfs-hf", "freqsep", "retinex-sfs", "featcurve", "anat-lib", "stat-transfer", "geo-residual", "multi-consensus", "unsharp", "combo"]
NAMES = {"none": "對照組（不加貼圖）", "sfs-hf": "參考照 SfS，只取高頻", "freqsep": "頻率分離（照片高頻→凹凸）", "retinex-sfs": "Retinex 去花色＋SfS",
         "featcurve": "特徵曲線程序化摺痕", "anat-lib": "解剖細節庫（參數化）", "stat-transfer": "統計細節轉移（ICT 族群／Lee）",
         "geo-residual": "幾何殘差烘焙（GLS−網格）", "multi-consensus": "多張照片一致性", "unsharp": "網格高頻加強（不看照片）",
         "combo": "疊加組合（梯度域 nnls）", "oracle-full": "上限：真值位移全頻", "oracle-hf8": "上限：真值 σ8 mm 以下", "oracle-hf4": "上限：真值 σ4 mm 以下",
         "oracle-hf2": "上限：真值 σ2 mm 以下"}
DBG_LAB = {"sfs-hf": ("q", "相對明暗殘差 q"), "freqsep": ("r", "照片高頻 r"), "retinex-sfs": ("att", "花色邊界抑制（暗＝壓掉）"),
           "featcurve": ("r", "照片高頻＋描出的摺痕"), "anat-lib": ("H", "細節庫高度"), "stat-transfer": ("H", "轉移來的細節"),
           "geo-residual": ("H", "GLS−網格 沿法線距離"), "multi-consensus": ("agree", "四張一致度（亮＝同意）"), "unsharp": ("d", "網格高頻起伏"),
           "combo": ("H", "疊加結果")}
REG = N.REGIONS
IMG = os.path.join(N.OUT, "img")


# ---------------------------------------------------------------------------------------------
# 畫圖工具
# ---------------------------------------------------------------------------------------------
def font(n):
    from PIL import ImageFont
    for f in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", r"C:\Windows\Fonts\msjh.ttc"):
        if os.path.exists(f): return ImageFont.truetype(f, n)
    return ImageFont.load_default()


def div_cmap(x, r):
    t = np.clip(x / max(r, 1e-9), -1, 1)
    out = np.ones(x.shape + (3,))
    pos = t > 0
    out[pos] = np.stack([np.ones(pos.sum()), 1 - t[pos] * 0.85, 1 - t[pos] * 0.9], -1)
    neg = ~pos
    out[neg] = np.stack([1 + t[neg] * 0.9, 1 + t[neg] * 0.7, np.ones(neg.sum())], -1)
    return out


def seq_cmap(x, r):
    t = np.clip(x / max(r, 1e-9), 0, 1)[..., None]
    lo = np.array([1.0, 1.0, 0.95]); mid = np.array([0.95, 0.55, 0.2]); hi = np.array([0.45, 0.05, 0.15])
    return np.where(t < 0.5, lo + (mid - lo) * (t * 2), mid + (hi - mid) * (t * 2 - 1))


def front_view(C, tex, view="front", size=300, bg=(0.73, 0.73, 0.74), crop=None):
    """貼圖格上的 RGB（或灰階）→ 用底網格在該角度相機下算成影像（只畫有貼圖的皮膚三角形）"""
    cam = C["cams"][view]
    uv, z = N.cam_project(cam, C["V"])
    T = C["T"]; Tpx = C["Tpx"]
    if crop is None:
        pts = C["pts"]; c = np.mean([pts[k] for k in ("eye_in_R", "eye_in_L", "mouth_R", "mouth_L")], 0)
        cu, _ = N.cam_project(cam, np.asarray(c)[None]); cu = cu[0]
        half = 75 * cam["s"]
        crop = (cu[0] - half, cu[1] - half * 1.05, 2 * half)
    x0, y0, w = crop
    sc = size / w
    uvs = (uv - [x0, y0]) * sc
    fid, bar = N.raster(uvs, T, size, size, z=z)
    m = fid >= 0
    tp = np.zeros((size, size, 2)); f = fid[m]; b = bar[m]
    tp[m] = (Tpx[f] * b[:, :, None]).sum(1)
    tex = tex if tex.ndim == 3 else np.repeat(tex[..., None], 3, -1)
    out = np.tile(np.array(bg), (size, size, 1))
    val = N.bilinear(tex, tp[m][:, 0], tp[m][:, 1])
    okm = N.bilinear(C["B"]["m"].astype(float), tp[m][:, 0], tp[m][:, 1]) > 0.5
    vv = out[m]; vv[okm] = val[okm]; out[m] = vv
    return np.clip(out, 0, 1)


def shade_img(C, Nw, light, size=300, alb=(0.71, 0.52, 0.42)):
    S = N.shade(Nw, light)
    S = np.where(C["B"]["m"], S, 0)
    rgb = N.lin2srgb(np.clip(S[..., None] * np.array([N.srgb2lin(a) for a in alb]) * 1.6, 0, 1))
    return front_view(C, rgb, size=size)


def tile(arr, title, f):
    from PIL import Image, ImageDraw
    im = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, im.size[0], 22], fill=(255, 255, 255))
    d.text((5, 1), title, fill=(10, 10, 10), font=f)
    return im


def photo_tile(C, size=300):
    from PIL import Image
    ph = C["photo_front"]           # 半解析度
    cam = C["cams"]["front"]; pts = C["pts"]
    c = np.mean([pts[k] for k in ("eye_in_R", "eye_in_L", "mouth_R", "mouth_L")], 0)
    cu, _ = N.cam_project(cam, np.asarray(c)[None]); cu = cu[0] / 2
    half = 75 * cam["s"] / 2
    box = (int(cu[0] - half), int(cu[1] - half * 1.05), int(cu[0] + half), int(cu[1] + half * 0.95))
    im = Image.fromarray(ph).crop(box).resize((size, size), Image.LANCZOS)
    return np.asarray(im).astype(float) / 255


def method_H(key, h, b):
    D = N.method_dir(key)
    if h == "lee": f = os.path.join(D, "H_lee.npz")
    elif h == "hero": f = os.path.join(D, "H_hero.npz")
    else: f = os.path.join(D, "H_%s_%s.npz" % (h, b))
    return np.load(f)["H"].astype(float) if os.path.exists(f) else None


def load_dbg(key, tag):
    f = os.path.join(N.method_dir(key), "dbg_%s.npz" % tag)
    return dict(np.load(f)) if os.path.exists(f) else {}


def fig(key):
    from PIL import Image, ImageDraw
    os.makedirs(IMG, exist_ok=True)
    f14, f22 = font(15), font(22)
    S = 300; rows = []
    lab = []
    # 第 1、2 排：標準答案 v01（底網格 G；geo-residual 用 M）
    b = "M" if key == "geo-residual" else "G"
    C = N.get_case("v01", b); H = method_H(key, "v01", b); m = C["mask"]
    if H is None: H = np.zeros(m.shape)
    dbg = load_dbg(key, "v01_%s" % b)
    dk, dl = DBG_LAB.get(key, ("H", "高度"))
    dv = dbg.get(dk, H)
    rr = float(np.quantile(np.abs(dv[m]), 0.98)) if np.any(dv[m]) else 1
    dimg = seq_cmap(dv, max(float(dv[m].max()), 1e-6)) if dk in ("agree", "att") else div_cmap(dv, rr)
    hr = max(float(np.quantile(np.abs(C["Dtrue"][m]), 0.98)), 0.3)
    Np = N.normals_from_H(C["B"], H)
    e0 = N.angle(C["B"]["N"], C["Ntrue"]); e1 = N.angle(Np, C["Ntrue"])
    r1 = [tile(photo_tile(C), "① 輸入：正面照（標準答案 v01）", f14),
          tile(front_view(C, dimg), "② " + dl, f14),
          tile(front_view(C, div_cmap(H, hr)), "③ 方法的高度圖（±%.1f mm）" % hr, f14),
          tile(front_view(C, div_cmap(C["Dtrue"], hr)), "④ 答案：真值位移（底網格%s）" % ("＝中性臉" if b == "M" else "＝GLS"), f14),
          tile(front_view(C, seq_cmap(e1 - e0 + 6, 12)), "⑤ 法線誤差變化（藍白＝變好）", f14)]
    # ⑤ 改成雙向色：變好藍、變差紅
    r1[4] = tile(front_view(C, div_cmap(e1 - e0, 4)), "⑤ 法線誤差變化（藍＝變好 紅＝變差）", f14)
    rows.append(r1); lab.append("標準答案 ICT v01｜底網格 %s" % ("M 中性臉" if b == "M" else "G＝cube-fusion GLS"))
    L2 = N.LIGHT_NOVEL
    r2 = [tile(shade_img(C, C["Ntrue"], N.LIGHT_PHOTO), "⑥ 真值（照片同光）", f14),
          tile(shade_img(C, C["B"]["N"], L2), "⑦ 無貼圖（換光源）", f14),
          tile(shade_img(C, Np, L2), "⑧ 加這個方法（換光源）", f14),
          tile(shade_img(C, C["Ntrue"], L2), "⑨ 真值（換光源）", f14),
          tile(shade_img(C, Np, N.LIGHT_TOP), "⑩ 加這個方法（頂光）", f14)]
    rows.append(r2); lab.append("同一顆頭：明暗比較（右下方單光＝照片裡沒有的光）")
    # 第 3 排：Lee
    if key != "geo-residual":
        Cl = N.get_case("lee", "L"); Hl = method_H(key, "lee", "L")
        if Hl is None: Hl = np.zeros(Cl["mask"].shape)
        Npl = N.normals_from_H(Cl["B"], Hl); ml = Cl["mask"]
        lr = max(float(np.quantile(np.abs(Hl[ml]), 0.98)), 0.05)
        rows.append([tile(photo_tile(Cl), "① Lee 正面照（含真法線貼圖）", f14),
                     tile(front_view(Cl, div_cmap(Hl, lr)), "② 方法的高度圖（±%.2f mm）" % lr, f14),
                     tile(shade_img(Cl, Cl["B"]["N"], L2), "③ 無貼圖（換光源）", f14),
                     tile(shade_img(Cl, Npl, L2), "④ 加這個方法（換光源）", f14),
                     tile(shade_img(Cl, Cl["Ntrue"], L2), "⑤ 真值法線貼圖（換光源）", f14)])
        lab.append("LeePerrySmith 掃描頭（有真實法線貼圖；網格＝真值，只差細節）")
    # 第 4 排：主角
    Ch = N.get_case("hero", "H"); Hh = method_H(key, "hero", "H")
    if Hh is not None:
        mh = Ch["mask"]; hr2 = max(float(np.quantile(np.abs(Hh[mh]), 0.98)), 0.05)
        Nph = N.normals_from_H(Ch["B"], Hh)
        dh = load_dbg(key, "hero").get(dk)
        rows.append([tile(photo_tile(Ch), "① 主角正面參考照（AI）", f14),
                     tile(front_view(Ch, div_cmap(Hh, hr2)), "② 主角高度圖（±%.2f mm）" % hr2, f14),
                     tile(shade_img(Ch, Ch["B"]["N"], L2), "③ 主角網格（換光源）", f14),
                     tile(shade_img(Ch, Nph, L2), "④ 加這個方法（換光源）", f14),
                     tile(shade_img(Ch, Nph, N.LIGHT_PHOTO), "⑤ 加這個方法（照片同光）", f14)])
        lab.append("主角 01（網格不動，簡易 Lambert 預覽；正式貼膚色算圖見 _skin）")
    top = 44; band = 26
    W = Image.new("RGB", (S * 5, top + len(rows) * (S + band)), (248, 248, 248)); d = ImageDraw.Draw(W)
    d.text((10, 8), "法線／凹凸貼圖：%s" % NAMES.get(key, key), fill=(0, 0, 0), font=f22)
    y = top
    for rw, lb in zip(rows, lab):
        d.text((10, y + 3), lb, fill=(40, 40, 90), font=f14); y += band
        for j, im in enumerate(rw): W.paste(im, (j * S, y))
        y += S
    W.save(os.path.join(IMG, "nrm-%s_proc.jpg" % key), quality=85)
    print("圖", key, flush=True)


# ---------------------------------------------------------------------------------------------
# 總表
# ---------------------------------------------------------------------------------------------
def ld(p):
    return N.jload(p) if os.path.exists(p) else None


def collect():
    rows = {}
    for key in ["none", "oracle-full", "oracle-hf8", "oracle-hf4", "oracle-hf2"] + KEYS:
        D = N.method_dir(key)
        rows[key] = dict(test=ld(os.path.join(D, "eval_test.json")), lee=ld(os.path.join(D, "eval_lee.json")),
                         surf=ld(os.path.join(D, "eval_surf.json")), params=ld(os.path.join(D, "params.json")), tune=ld(os.path.join(D, "tune.json")))
    return rows


def f2(x, d=2):
    return "—" if x is None or (isinstance(x, float) and not np.isfinite(x)) else ("%." + str(d) + "f") % x


def recov(x, x0, xo):
    """補回比例：(無貼圖 − 方法)／(無貼圖 − 全頻上限)"""
    if x is None or x0 is None or xo is None or abs(x0 - xo) < 1e-9: return None
    return 100 * (x0 - x) / (x0 - xo)


def cmd_summary():
    R = collect()
    o_full = R["oracle-full"]["test"]["bases"]
    o_lee = R["oracle-full"]["lee"]["summary"]
    L = []
    L.append("# 主角臉部：法線／凹凸貼圖實驗總表（2026-12-13，自動產生：face_nrm_figs.py summary）\n")
    L.append("網格不動，只加一張高度（凹凸）貼圖；所有方法都輸出 UV 上的高度圖 H（mm），法線貼圖由 H 算出。數字是驗收組 v01～v04 平均（參數只在調整組 t01～t08 選）。\n")
    L.append("- 底網格 **G**＝cube-fusion 相關誤差 GLS（目前最好的幾何）：問的是「幾何做完剩下的誤差，貼圖能補多少」。")
    L.append("- 底網格 **M**＝ICT 中性臉 m00：等於「主角網格完全不動、全部靠貼圖」。")
    L.append("- **Lee**：LeePerrySmith 掃描頭，網格就是真值，只差真實法線貼圖的細節（毛孔、皺紋、摺痕）。")
    L.append("- 角度＝法線角度誤差中位數／P90（°）；明暗＝Lambert 明暗跟真值的平均差（% 真值平均亮度），同光＝照片的燈、換光＝右下方單光；")
    L.append("  補回＝(無貼圖 − 方法)／(無貼圖 − 全頻上限) 的角度中位數比例；表面＝加位移後 face_more_gt 正面深度中位／P90（mm）與中線 RMS。\n")
    hdr = "| 方法 | G 角度 | G 補回 | G 換光明暗 | G 位移 RMS | G 表面 中位／P90、中線 | M 角度 | M 補回 | M 表面 中位／P90、中線 | Lee 角度 | Lee 補回 | Lee 換光明暗 |"
    L.append("## 1. 總表（驗收組）\n"); L.append(hdr); L.append("|" + "---|" * 12)
    order = ["none"] + KEYS + ["oracle-hf2", "oracle-hf4", "oracle-hf8", "oracle-full"]
    best = {}
    for key in order:
        r = R[key]; t = r["test"]; le = r["lee"]; su = r["surf"] or {}
        cells = [NAMES.get(key, key)]
        for b in ("G", "M"):
            s = t["bases"].get(b, {}).get("summary") if t else None
            if s is None:
                cells += ["—"] * (4 if b == "G" else 2) + ["—"]; continue
            rc = recov(s["ang_med"], s["ang0_med"], o_full[b]["summary"]["ang_med"])
            ss = su.get(b, {}).get("summary") if su else None
            stxt = ("%s／%s、%s" % (f2(ss["surf_med"]), f2(ss["surf_p90"]), f2(ss["mid_rms"]))) if ss else "—"
            if b == "G":
                cells += ["%s／%s" % (f2(s["ang_med"]), f2(s["ang_p90"])), f2(rc, 0) + "%" if rc is not None else "—", f2(s["sh2"]), f2(s.get("disp_rms"), 3), stxt]
            else:
                cells += ["%s／%s" % (f2(s["ang_med"]), f2(s["ang_p90"])), f2(rc, 0) + "%" if rc is not None else "—", stxt]
            if key in KEYS: best.setdefault(b, []).append((s["ang_med"], key))
        if le:
            s = le["summary"]; rc = recov(s["ang_med"], s["ang0_med"], o_lee["ang_med"])
            cells += ["%s／%s" % (f2(s["ang_med"]), f2(s["ang_p90"])), f2(rc, 0) + "%" if rc is not None else "—", f2(s["sh2"])]
            if key in KEYS: best.setdefault("L", []).append((s["ang_med"], key))
        else:
            cells += ["—"] * 3
        L.append("| " + " | ".join(cells) + " |")
    s0 = R["none"]["test"]["bases"]
    L.append("\n無貼圖基準：G 角度 %s／%s°、位移 RMS %s mm、換光明暗 %s%%；M 角度 %s／%s°；Lee 角度 %s／%s°。" % (
        f2(s0["G"]["summary"]["ang_med"]), f2(s0["G"]["summary"]["ang_p90"]), f2(s0["G"]["summary"]["disp_rms"], 3), f2(s0["G"]["summary"]["sh2"]),
        f2(s0["M"]["summary"]["ang_med"]), f2(s0["M"]["summary"]["ang_p90"]), f2(R["none"]["lee"]["summary"]["ang_med"]), f2(R["none"]["lee"]["summary"]["ang_p90"])))
    L.append("\n## 2. 分區（底網格 G，法線角度中位數 °；括號＝無貼圖）\n")
    L.append("| 方法 | " + " | ".join(nm for _, nm in REG) + " |"); L.append("|" + "---|" * (len(REG) + 1))
    for key in ["none"] + KEYS + ["oracle-hf4", "oracle-full"]:
        t = R[key]["test"]
        s = t["bases"].get("G", t["bases"].get("M"))["summary"] if t else None
        if s is None: continue
        L.append("| " + NAMES.get(key, key) + " | " + " | ".join("%s（%s）" % (f2(s.get("reg_" + rk)), f2(s.get("reg0_" + rk))) for rk, _ in REG) + " |")
    L.append("\n## 3. 分區（Lee，法線角度中位數 °；括號＝無貼圖）\n")
    L.append("| 方法 | " + " | ".join(nm for _, nm in REG) + " |"); L.append("|" + "---|" * (len(REG) + 1))
    for key in ["none"] + KEYS + ["oracle-hf4", "oracle-full"]:
        le = R[key]["lee"]
        if not le: continue
        s = le["summary"]
        L.append("| " + NAMES.get(key, key) + " | " + " | ".join("%s（%s）" % (f2(s.get("reg_" + rk)), f2(s.get("reg0_" + rk))) for rk, _ in REG) + " |")
    L.append("\n## 4. 選定參數（調整組格點搜尋，目標＝兩種底網格的角度中位數平均）\n")
    for key in KEYS:
        p = R[key]["params"]
        L.append("- %s：`%s`" % (key, json.dumps(p["params"] if p else None, ensure_ascii=False)))
    # 壓力測試：AI 照片不一致
    L.append("\n## 5. 壓力測試：四張照片的皮膚花色、主光方向每張重畫（模擬 AI 參考照不一致；參數沿用正式調參）\n")
    L.append("| 方法 | G 角度（正式→不一致） | M 角度（正式→不一致） | Lee 角度（正式→不一致） |"); L.append("|---|---|---|---|")
    for key in ["none", "sfs-hf", "freqsep", "retinex-sfs", "featcurve", "multi-consensus", "combo"]:
        D = N.method_dir(key); ta = ld(os.path.join(D, "ai", "eval_test.json")); la = ld(os.path.join(D, "ai", "eval_lee.json"))
        t = R[key]["test"]; le = R[key]["lee"]
        if not ta: continue
        cs = []
        for b in ("G", "M"):
            cs.append("%s → %s" % (f2(t["bases"][b]["summary"]["ang_med"]), f2(ta["bases"][b]["summary"]["ang_med"])))
        cs.append("%s → %s" % (f2(le["summary"]["ang_med"]) if le else "—", f2(la["summary"]["ang_med"]) if la else "—"))
        L.append("| %s | %s |" % (NAMES.get(key, key), " | ".join(cs)))
    ls_ = ld(os.path.join(N.OUT, "lee_sweep.json"))
    if ls_:
        L.append("\n## 6. Lee 上「拿答案調參」的樂觀上限（只當參考）\n")
        L.append("| 方法 | 最好角度 中位／P90 | 參數 |"); L.append("|---|---|---|")
        for k, v in ls_.items():
            L.append("| %s | %s／%s（無貼圖 %s） | `%s` |" % (NAMES.get(k, k), f2(v["best"]["ang_med"]), f2(v["best"]["ang_p90"]), f2(R["none"]["lee"]["summary"]["ang_med"]), json.dumps(v["best"]["params"])))
    idl = ld(os.path.join(N.OUT, "ideal_sfs.json"))
    if idl:
        L.append("\n## 7. 診斷：理想明暗（沒有皮膚花色、沒有投影誤差）時線性 SfS 能補多少\n")
        L.append("| 案例 | 無貼圖 | SfS | 參數 |"); L.append("|---|---|---|---|")
        for k, v in idl.items():
            L.append("| %s | %s | %s | lam %g、增益 %g |" % (k, f2(v["none"]), f2(v["sfs"]), v["lam"], v["gain"]))
    L.append("\n## 8. 最好的方法\n")
    for b, nm in (("G", "底網格 G（GLS）"), ("M", "底網格 M（中性臉）"), ("L", "Lee")):
        if b in best:
            a = sorted(best[b])[:3]
            L.append("- %s：%s" % (nm, "、".join("%s %.2f°" % (k, v) for v, k in a)))
    N.jsave(dict(best={b: sorted(v) for b, v in best.items()}), os.path.join(N.OUT, "summary.json"))
    open(os.path.join(N.OUT, "SUMMARY_auto.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("\n".join(L))


def cmd_notes():
    """各方法 NOTES.txt：原理（程式開頭註解）、參數、數字、結論／失敗原因（conclusions.json，看完數字手寫）、重跑指令"""
    R = collect()
    CC = ld(os.path.join(N.OUT, "conclusions.json")) or {}
    o_full = R["oracle-full"]["test"]["bases"]; o_lee = R["oracle-full"]["lee"]["summary"]
    for key in KEYS + ["none"]:
        r = R[key]; D = N.method_dir(key)
        src = os.path.join(N.SRC_DIR, "face_nrm_%s.py" % key)
        head = []
        for ln in open(src, encoding="utf-8"):
            if not ln.startswith("#"): break
            head.append(ln[1:].rstrip())
        L = ["法線／凹凸貼圖方法 %s：%s（2026-12-13，Claude）" % (key, NAMES.get(key, key)), "=" * 60, "",
             "一、原理（程式 src/face_nrm_%s.py 開頭）" % key] + ["  " + h.strip() for h in head] + [""]
        L.append("二、參數")
        if r["params"]: L.append("  選定：" + json.dumps(r["params"]["params"], ensure_ascii=False))
        if r["tune"]:
            L.append("  調整組格點搜尋最好：%s（目標 %s＝%.3f）%s" % (json.dumps(r["tune"].get("best"), ensure_ascii=False), r["tune"].get("objective"), r["tune"].get("obj", float("nan")),
                     "；※ 照先驗不採用調參結果" if r["tune"].get("keep_default") else ""))
            g = sorted(r["tune"]["grid"], key=lambda x: x["obj"])
            L.append("  格點 %d 組，前 5：" % len(g))
            for x in g[:5]: L.append("    %.3f  %s" % (x["obj"], json.dumps(x["params"], ensure_ascii=False)))
        L.append("")
        L.append("三、數字（驗收組 v01～v04 平均；補回＝(無貼圖−方法)/(無貼圖−全頻上限)）")
        t = r["test"]
        if t:
            for b, nm in (("G", "底網格 G（GLS）"), ("M", "底網格 M（中性臉）")):
                s = t["bases"].get(b, {}).get("summary")
                if not s: continue
                rc = recov(s["ang_med"], s["ang0_med"], o_full[b]["summary"]["ang_med"])
                L.append("  %s：法線角度 %.2f／%.2f°（無貼圖 %.2f／%.2f，補回 %s%%）；位移 RMS %.3f mm（%.3f）；明暗 同光 %.2f%%（%.2f）換光 %.2f%%（%.2f）頂光 %.2f%%（%.2f）" % (
                    nm, s["ang_med"], s["ang_p90"], s["ang0_med"], s["ang0_p90"], f2(rc, 0), s.get("disp_rms", np.nan), s.get("disp0_rms", np.nan),
                    s["sh1"], s["sh1_0"], s["sh2"], s["sh2_0"], s["sh3"], s["sh3_0"]))
                L.append("     分區角度：" + "、".join("%s %s（%s）" % (nm2, f2(s.get("reg_" + rk)), f2(s.get("reg0_" + rk))) for rk, nm2 in REG))
                su = (r["surf"] or {}).get(b, {}).get("summary")
                if su:
                    L.append("     加位移後表面（face_more_gt）：固定點 %.2f／%.2f、中線 %.2f、正面深度 %.2f／%.2f（RMS %.2f）mm" % (
                        su["fixed_med"], su["fixed_p90"], su["mid_rms"], su["surf_med"], su["surf_p90"], su["surf_rms"]))
        le = r["lee"]
        if le:
            s = le["summary"]; rc = recov(s["ang_med"], s["ang0_med"], o_lee["ang_med"])
            L.append("  Lee：法線角度 %.2f／%.2f°（無貼圖 %.2f／%.2f，補回 %s%%）；明暗 同光 %.2f%%（%.2f）換光 %.2f%%（%.2f）" % (
                s["ang_med"], s["ang_p90"], s["ang0_med"], s["ang0_p90"], f2(rc, 0), s["sh1"], s["sh1_0"], s["sh2"], s["sh2_0"]))
            L.append("     分區角度：" + "、".join("%s %s（%s）" % (nm2, f2(s.get("reg_" + rk)), f2(s.get("reg0_" + rk))) for rk, nm2 in REG))
        L.append("  參考上限（真值位移當貼圖）：G 全頻 %.2f°、σ8 %.2f、σ4 %.2f、σ2 %.2f；Lee 全頻（積分後）%.2f°" % (
            o_full["G"]["summary"]["ang_med"], R["oracle-hf8"]["test"]["bases"]["G"]["summary"]["ang_med"], R["oracle-hf4"]["test"]["bases"]["G"]["summary"]["ang_med"],
            R["oracle-hf2"]["test"]["bases"]["G"]["summary"]["ang_med"], o_lee["ang_med"]))
        L.append("")
        c = CC.get(key, {})
        L.append("四、結論"); L += ["  " + x for x in c.get("concl", ["（見 SUMMARY.md）"])]; L.append("")
        L.append("五、失敗原因／限制"); L += ["  " + x for x in c.get("fail", ["—"])]; L.append("")
        L.append("六、檔案")
        L.append("  本資料夾：params.json、tune.json（格點全部結果）、eval_test.json（驗收組逐頭）、eval_lee.json、eval_surf.json（加位移後 face_more_gt）、")
        L.append("    H_<頭>_<底>.npz（驗收組高度圖）、H_lee.npz、H_hero.npz、hero_height.png（16 位元，0.5＝0、±16 mm）、hero_normal.png（切線空間 OpenGL）、dbg_*.npz（中間量）、")
        L.append("    nrm-%s_proc.jpg（過程圖）、nrm-%s_skin.jpg（主角貼膚色 5 視角：上排對照、下排加貼圖）、renders/（原始算圖）" % (key, key))
        L.append("  網頁圖：C:\\Users\\ethan\\AppData\\Local\\Temp\\claude\\s\\815745965785\\scratchpad\\facesite\\img\\nrm-%s_proc.jpg、nrm-%s_skin.jpg" % (key, key))
        L.append("")
        L.append("七、重跑（DGX；規則 dgx:~/projects/CLAUDE.md；重任務包 facemethods_run.sh）")
        L.append("  cd ~/projects/face-more")
        L.append("  # 一次性準備（全部方法共用）：pack → photos → prep")
        L.append("  ~/projects/facemethods_run.sh docker compose run --rm -T -e FM_CAM=ba fm python -X utf8 /fm/src/face_nrm_common.py pack")
        L.append("  ~/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8 /fm/src/face_nrm_common.py photos")
        L.append("  ~/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8 /fm/src/face_nrm_common.py prep")
        L.append("  ~/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8 /fm/src/face_nrm_%s.py all      # tune＋test＋lee＋hero" % key)
        L.append("  ~/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8 /fm/src/face_nrm_common.py surf %s" % key)
        L.append("  ~/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8 /fm/src/face_nrm_figs.py figs %s" % key)
        L.append("  主角算圖：cd ~/projects/sword-chars-blender && ~/projects/facemethods_run.sh env USE_XVFB=0 CPUS=8 MEM_LIMIT=12g docker compose run --rm -T blender \\")
        L.append("    blender-run -b --factory-startup --python /work/face_nrm/src/face_nrm_render.py -- /work/faceskin/in/01-hero.glb /work/face_nrm/in /work/face_nrm/out none,%s" % key)
        L.append("  拼圖：python face_nrm_render.py compose <out> <img> %s" % key)
        open(os.path.join(D, "NOTES.txt"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("NOTES 完成")


def cmd_heroexport(dst, keys):
    """各方法 hero_height_full.npy → <dst>/<key>_height.png（±16 mm 編碼，給 face_nrm_render.py）"""
    from PIL import Image
    os.makedirs(dst, exist_ok=True)
    for k in keys:
        f = os.path.join(N.method_dir(k), "hero_height_full.npy")
        if not os.path.exists(f): print("缺", k); continue
        Hf = np.load(f).astype(float)
        h16 = np.clip((Hf / N.HERO_RANGE + 0.5) * 65535, 0, 65535).astype(np.uint16)
        Image.fromarray(h16).save(os.path.join(dst, "%s_height.png" % k))
        Image.fromarray(h16).save(os.path.join(N.method_dir(k), "hero_height.png"))
        print("匯出", k, "範圍 %.2f～%.2f mm" % (Hf.min(), Hf.max()))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "notes": cmd_notes()
    elif a[0] == "heroexport": cmd_heroexport(a[1], a[2].split(","))
    if a[0] == "figs":
        for k in (a[1].split(",") if len(a) > 1 else KEYS):
            fig(k)
    elif a[0] == "summary":
        cmd_summary()
