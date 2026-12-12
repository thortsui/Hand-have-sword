# face_more_profile-network.py 的過程示意圖（profile-network_proc.jpg）。由主程式 figs 指令載入。
#   --head v01（標準答案頭）--opt "..."（同主程式參數）
import os, json
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"


def font(n):
    try: return ImageFont.truetype(FONT, n)
    except Exception: return ImageFont.load_default()


def div_rgb(d, lim):
    t = np.clip(np.nan_to_num(d) / lim, -1, 1)
    r = np.where(t > 0, 255, 255 * (1 + t)); b = np.where(t < 0, 255, 255 * (1 - t)); g = 255 * (1 - np.abs(t))
    out = np.stack([r, g, b], -1)
    out[~np.isfinite(d)] = 235
    return out.astype(np.uint8)


def seq_rgb(d, lim):
    t = np.clip(np.nan_to_num(np.abs(d)) / lim, 0, 1)
    out = np.stack([255 * np.ones_like(t), 255 * (1 - t), 255 * (1 - t) * 0.85], -1)
    out[~np.isfinite(d)] = 235
    return out.astype(np.uint8)


def shade(H, dm):
    """模型高度場 → 灰階暈渲（地形 hillshade）"""
    Hn = np.nan_to_num(H, nan=np.nanmin(H))
    gz, gx = np.gradient(Hn, 0.5)
    L = np.array([-0.5, 0.6, 0.62]); L /= np.linalg.norm(L)
    n = np.stack([-gx, np.ones_like(Hn), gz], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True)
    s = np.clip(n @ np.array([L[0], L[1], -L[2]]), 0, 1)
    out = (60 + 180 * s)
    out[~np.isfinite(H)] = 235
    return np.repeat(out[..., None], 3, -1).astype(np.uint8)


def main(a, m):
    FM, F, G = m.FM, m.F, m.G
    h = a.get("head", "v01"); opt = m.parse_opt(a.get("opt"))
    M = m.gt_model()
    case = FM.gt_case(h); dm = case["dm"]
    meas = m.measure_case(case, M["V"], M["skinT"], "gt", opt)
    net = m.build_network(meas, M["Hm"], dm, opt, "res")
    Vr = m.deform(M["V"], M["Hm"], net["field"], dm, opt, M["T"])
    ev = FM.evaluate(Vr, M["T"], case)
    Va, H = FM.head_aligned(h, case["sim"])
    Dt = F.raster_depth(Va, H["T"], dm); Dp = F.raster_depth(Vr, M["T"], dm); Hm = M["Hm"]
    xs, zs = dm.xs, dm.zs; zp = dm.zp
    # 臉部視窗（x −75..75，z zp−125..zp+45）
    jx = (xs >= -75) & (xs <= 75); iz = (zs >= zp - 125) & (zs <= zp + 45)
    def crop(A): return A[np.ix_(iz, jx)][::-1]          # 上＝頭頂
    def to_px(x, z, W, Hh):
        return ((x + 75) / 150 * W, (zp + 45 - z) / 170 * Hh)
    W0 = 1500
    canvas = Image.new("RGB", (W0, 1900), (250, 250, 248)); d = ImageDraw.Draw(canvas)
    f1, f2, f3 = font(30), font(20), font(16)
    d.text((24, 14), "縱橫斷面網＋Coons 補面（profile-network）：道路／河道的縱斷面＋橫斷面測量套到人臉", fill=(20, 20, 20), font=f1)
    d.text((24, 54), "例：標準答案頭 %s（照片＝算圖，標點雜訊 7.6 px，相機用標點解）。深度＝Y（往前為正），單位 mm。" % h, fill=(70, 70, 70), font=f2)
    # ---- 第 1 排：四張照片＋量到的線
    y0 = 92; tw = 360
    d.text((24, y0), "① 在照片上量「縱斷面」：側面剪影＝中線縱斷面（紅）；3/4 照片遠側外輪廓（綠＝照片、藍＝中性模型）＝±25° 側線", fill=(20, 20, 20), font=f2)
    y0 += 34
    cams = meas["cams"]
    import cv2
    for k, v in enumerate(("q34L", "front", "q34R", "side")):
        img = case["imgs"][v].astype(np.uint8).copy()
        if v in ("q34L", "q34R"):
            full, _ = m.photo_mask(case["imgs"][v], "gt", G.BG)
            Lf, Rf = m.row_ext(full)
            Mm, _ = m.raster_mask(M["V"], M["skinT"], cams[v]); Lm, Rm = m.row_ext(Mm)
            sd = "R" if v == "q34L" else "L"
            A = meas["cont"][sd]
            if len(A):
                vv = A[:, 0].astype(int)
                usePh = Lf if np.nanmedian(np.abs(Lm[vv] - A[:, 0] * 0)) and abs(np.nanmedian(Lf[vv] - Lm[vv])) < abs(np.nanmedian(Rf[vv] - Rm[vv])) + 999 else Rf
                # 用輪廓點投影判斷是哪一側
                pu = F.project(cams[v], A[:, 1:4])[:, 0]
                left = np.nanmedian(np.abs(pu - Lm[vv])) < np.nanmedian(np.abs(pu - Rm[vv]))
                ph, mo = (Lf, Lm) if left else (Rf, Rm)
                for r in vv:
                    if np.isfinite(ph[r]): cv2.circle(img, (int(ph[r]), r), 3, (0, 170, 0), -1)
                    if np.isfinite(mo[r]): cv2.circle(img, (int(mo[r]), r), 2, (30, 60, 230), -1)
        if v == "side":
            vs, us, fl = G.silhouette_from_render(h, "side")
            for r in range(300, 1150, 2):
                if np.isfinite(us[r]): cv2.circle(img, (int(us[r]), r), 3, (220, 20, 20), -1)
        if v == "front":
            for n, X in meas["pts"].items():
                if n.startswith(("tragus", "ear")): continue
                q = F.project(cams["front"], X)[0]
                cv2.circle(img, (int(q[0]), int(q[1])), 9, (240, 140, 0), -1)
        im = Image.fromarray(img).crop((250, 250, 1158, 1158)).resize((tw, tw))
        canvas.paste(im, (24 + k * (tw + 9), y0))
        d.text((30 + k * (tw + 9), y0 + 4), {"q34L": "3/4 左（量角色右半側線）", "front": "正面（具名點＝橫斷面節點）", "q34R": "3/4 右（量左半側線）", "side": "側面（中線縱斷面）"}[v], fill=(0, 0, 0), font=f3)
    y0 += tw + 18
    # ---- 第 2 排：織網
    pw, ph_ = 470, 533
    d.text((24, y0), "② 織網：縱斷面 M 中線（紅）、P 眼瞳線（橘，由交點推）、C ±25° 側線（綠）；橫斷面（藍）：額、眉、眼、鼻底、口、下巴；● 節點", fill=(20, 20, 20), font=f2)
    y0 += 34
    base = Image.fromarray(shade(crop(Hm), dm)).resize((pw, ph_))
    def draw_net(img, col_lines=True):
        dd = ImageDraw.Draw(img)
        for sd, hv in net["halves"].items():
            sg = hv["sg"]
            zz = np.arange(zp - 125, zp + 45, 1.0)
            pts = [to_px(0, z, pw, ph_) for z in zz]; dd.line(pts, fill=(220, 30, 30), width=3)
            xc = np.abs(net["xC"][sd](zz))
            zr = [r["z"] for r in hv["rows"]]
            inr = (zz >= zr[0] - 25) & (zz <= zr[-1] + 5)
            dd.line([to_px(sg * x, z, pw, ph_) for x, z in zip(xc[inr], zz[inr])], fill=(20, 160, 40), width=3)
            if hv["xP"] is not None:
                dd.line([to_px(sg * hv["xP"], z, pw, ph_) for z in (zr[0], zr[-1])], fill=(240, 140, 0), width=3)
            for r in hv["rows"]:
                dd.line([to_px(0, r["z"], pw, ph_), to_px(sg * r["xc"], r["z"], pw, ph_)], fill=(30, 80, 220), width=2)
                for x in r["nx"]:
                    px, py = to_px(sg * x, r["z"], pw, ph_); dd.ellipse((px - 5, py - 5, px + 5, py + 5), fill=(10, 10, 10))
                if sg > 0:
                    px, py = to_px(sg * r["xc"] + 3, r["z"], pw, ph_); dd.text((px, py - 10), r["name"], fill=(30, 80, 220), font=f3)
        return img
    canvas.paste(draw_net(base.copy()), (24, y0))
    d.text((30, y0 + 4), "網（底圖＝中性模型暈渲）", fill=(0, 0, 0), font=f3)
    fld = Image.fromarray(div_rgb(crop(net["field"]), 6)).resize((pw, ph_))
    canvas.paste(draw_net(fld), (24 + pw + 15, y0))
    d.text((30 + pw + 15, y0 + 4), "③ Coons 補面後的修正量（紅＝往前、藍＝往後，±6 mm）", fill=(0, 0, 0), font=f3)
    # Coons 公式說明
    tx = 24 + 2 * (pw + 15); ty = y0
    lines = ["Coons 補面（每一格）：", "S(u,v) = (1−v)·下邊(u) + v·上邊(u)", "        + (1−u)·左邊(v) + u·右邊(v)", "        − 四個角的雙線性", "",
             "• 四條邊都是量到的斷面曲線", "• 側線 C 的 x 隨高度變 → u 依", "  該高度的 x_C(z) 正規化", "• 補的是「量測 − 中性模型」的", "  殘差，再加回模型（模型＝趨勢面，", "  眼窩、鼻翼等細部保留）",
             "", "量測精度（像水準網依精度分配）：", "• 中線：側面剪影反投影，密", "• 節點：四張照片光束法三角測量", "• 側線：3/4 外輪廓水平差 Δu →", "  δY = Δu ／(s·sin25°)，誤差放大 2.4 倍",
             "  → 只用側線的起伏形狀，", "    絕對高低交給模型"]
    for i, s in enumerate(lines):
        d.text((tx, ty + i * 27), s, fill=(30, 30, 30), font=f2 if i == 0 else f3 if False else f2)
    y0 += ph_ + 18
    # ---- 第 3 排：誤差圖＋中線剖面
    d.text((24, y0), "④ 跟標準答案比：正面深度誤差 |ΔY|（白＝0、紅＝6 mm 以上；量測範圍 |x|<45、下巴～眉上）與中線縱斷面", fill=(20, 20, 20), font=f2)
    y0 += 34
    ew = 300; eh = 340
    e1 = Image.fromarray(seq_rgb(crop(Hm - Dt), 6)).resize((ew, eh)); e2 = Image.fromarray(seq_rgb(crop(Dp - Dt), 6)).resize((ew, eh))
    canvas.paste(e1, (24, y0)); canvas.paste(e2, (24 + ew + 12, y0))
    d.text((30, y0 + 4), "中性模型 RMS %.1f" % ev["model_surf_rms"], fill=(0, 0, 0), font=f3)
    d.text((36 + ew + 12, y0 + 4), "斷面網 RMS %.1f" % ev["surf_rms"], fill=(0, 0, 0), font=f3)
    # 中線剖面圖
    gx0 = 24 + 2 * (ew + 12) + 10; gw = W0 - gx0 - 24; gh = eh
    d.rectangle((gx0, y0, gx0 + gw, y0 + gh), outline=(160, 160, 160), fill=(255, 255, 255))
    band = np.abs(xs) <= 3
    with np.errstate(all="ignore"):
        pt = np.nanmax(np.where(band[None, :], Dt, np.nan), 1); pm = np.nanmax(np.where(band[None, :], Hm, np.nan), 1); pp = np.nanmax(np.where(band[None, :], Dp, np.nan), 1)
    zr_ = (zs > zp - 120) & (zs < zp + 30)
    yref = np.nanmax(pt[zr_])
    def gp(y, z): return (gx0 + gw - 30 - (yref - y) / 60 * (gw - 60) * 0.55, y0 + 20 + (zp + 30 - z) / 150 * (gh - 40))
    for prof, col, nm in ((pm, (60, 90, 230), "中性模型"), (pt, (20, 20, 20), "標準答案"), (pp, (220, 30, 30), "斷面網")):
        ok = zr_ & np.isfinite(prof) & np.isfinite(pt) & (np.abs(prof - pt) < 15)      # 唇縫看穿的列不畫
        seg = []
        for y, z, o in zip(prof, zs, ok):
            if o: seg.append(gp(y, z))
            else:
                if len(seg) > 1: d.line(seg, fill=col, width=3)
                seg = []
        if len(seg) > 1: d.line(seg, fill=col, width=3)
    for i, (col, nm) in enumerate((((20, 20, 20), "標準答案"), ((60, 90, 230), "中性模型"), ((220, 30, 30), "斷面網（中線＋網）"))):
        d.line((gx0 + 12, y0 + 22 + i * 24, gx0 + 40, y0 + 22 + i * 24), fill=col, width=4); d.text((gx0 + 46, y0 + 12 + i * 24), nm, fill=col, font=f3)
    d.text((gx0 + 12, y0 + gh - 26), "中線 RMS：斷面網 %.2f／模型 %.2f mm（臉朝右）" % (ev["mid_rms"], ev["model_mid_rms"]), fill=(0, 0, 0), font=f3)
    y0 += eh + 18
    # ---- 數字
    S = a.get("summary")
    d.text((24, y0), "⑤ 數字（%s；固定點＝沿真值法線距離）" % h, fill=(20, 20, 20), font=f2); y0 += 32
    txt = ["本頭：固定點 中位 %.2f／P90 %.2f；中線 RMS %.2f；正面深度 中位 %.2f／P90 %.2f／RMS %.2f mm" % (ev["fixed_med"], ev["fixed_p90"], ev["mid_rms"], ev["surf_med"], ev["surf_p90"], ev["surf_rms"]),
           "中性模型：固定點 %.2f／%.2f；中線 %.2f；正面深度 %.2f／%.2f／%.2f mm" % (ev["model_fixed_med"], ev["model_fixed_p90"], ev["model_mid_rms"], ev["model_surf_med"], ev["model_surf_p90"], ev["model_surf_rms"])]
    if S: txt += S.split("\n")
    for s in txt:
        d.text((24, y0), s, fill=(30, 30, 30), font=f2); y0 += 28
    canvas = canvas.crop((0, 0, W0, y0 + 16))
    out = os.path.join(m.OUTD, "%s_proc.jpg" % m.KEY)
    canvas.save(out, quality=85)
    print("圖", out, canvas.size)
