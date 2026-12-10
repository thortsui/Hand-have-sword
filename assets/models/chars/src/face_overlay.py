# 臉部循環 r05：套圖比對（系統 python + PIL）：python face_overlay.py <輪次>
# 讀 face_loop/rNN/overlay_front_model.png、overlay_side_model.png（face_eval 照概念圖構圖拍的）、landmarks_model.json，
# 和 face_loop/ref_front.png、ref_side.png、ref_landmarks.json，輸出：
#   overlay_front.png / overlay_side.png：左＝50% 混合；右＝模型上疊概念圖邊緣（紅）＋模型輪廓（青）
#   landmarks.png：上排正面、下排側面；左＝概念圖＋概念特徵點（黃），右＝模型＋模型特徵點（青）＋概念位置（黃）＋差距連線（紅）
# 終端機印每個特徵點「模型 − 概念圖」（畫面像素、公釐；u 往右／v 往下為正）
# r06：側面構圖改成「鼻根＋下巴底」兩點對齊（見 face_eval）；舊的瞳孔對齊差距一併印出（side_pupil.*）
# r07：側面改成「瞳孔＋下巴底」兩點對齊（旋轉上限 ±3°，超過就不旋轉）
import os, sys, json, math
from PIL import Image, ImageDraw, ImageFilter, ImageChops, ImageFont
sys.stdout.reconfigure(encoding="utf-8")
SRC = os.path.dirname(os.path.abspath(__file__))
FL = os.path.join(os.path.dirname(SRC), "face_loop")
BG = (192, 190, 191)
rn = sys.argv[1] if len(sys.argv) > 1 else "r00"
if not rn.startswith("r"): rn = "r%02d" % int(rn)
D = os.path.join(FL, rn)
REF = json.load(open(os.path.join(FL, "ref_landmarks.json"), encoding="utf-8"))
MOD = json.load(open(os.path.join(D, "landmarks_model.json"), encoding="utf-8"))
try:
    font = ImageFont.truetype(r"C:\Windows\Fonts\msjh.ttc", 13)
except Exception:
    font = ImageFont.load_default()


def flat(p):
    im = Image.open(p)
    if im.mode == "RGBA":
        b = Image.new("RGB", im.size, BG); b.paste(im, mask=im.split()[3]); return b, im.split()[3]
    return im.convert("RGB"), None


def edges(im, thr=28):
    g = im.convert("L").filter(ImageFilter.GaussianBlur(1.2)).filter(ImageFilter.FIND_EDGES)
    return g.point(lambda x: 255 if x > thr else 0)


summary = {}
for view in ("front", "side"):
    ref = Image.open(os.path.join(FL, "ref_%s.png" % view)).convert("RGB").resize((512, 512))
    mod, alpha = flat(os.path.join(D, "overlay_%s_model.png" % view))
    blend = Image.blend(ref, mod, 0.5)
    ov = mod.copy()
    red = Image.new("RGB", ov.size, (255, 40, 40))
    ov.paste(red, mask=edges(ref))
    if alpha is not None:
        sil = alpha.point(lambda a: 255 if a > 128 else 0).filter(ImageFilter.FIND_EDGES).point(lambda x: 255 if x > 0 else 0)
        sil = sil.filter(ImageFilter.MaxFilter(3))
        ov.paste(Image.new("RGB", ov.size, (0, 230, 255)), mask=sil)
    out = Image.new("RGB", (1030, 512), (255, 255, 255))
    out.paste(blend, (0, 0)); out.paste(ov, (518, 0))
    dr = ImageDraw.Draw(out)
    dr.text((6, 4), "%s %s 50%% 混合" % (rn, "正面" if view == "front" else "側面"), fill=(255, 255, 0), font=font)
    dr.text((524, 4), "紅＝概念圖邊緣  青＝模型輪廓", fill=(255, 255, 0), font=font)
    out.save(os.path.join(D, "overlay_%s.png" % view))
    summary[view] = (ref, mod)

# 特徵點圖＋差距
pm = {"front": MOD["front_px_per_mm"], "side": MOD["side_px_per_mm"]}
conf = REF.get("conf", {})
L = Image.new("RGB", (1030, 1030), (255, 255, 255))
print("特徵點差距（模型 − 概念圖；du 正＝畫面往右、dv 正＝往下；正面 %.2f px/mm、側面 %.2f px/mm）" % (pm["front"], pm["side"]))
rows = []
for r_, view in enumerate(("front", "side")):
    ref, mod = summary[view]
    a = ref.copy(); b = mod.copy()
    da, db = ImageDraw.Draw(a), ImageDraw.Draw(b)
    for k, (u, v) in REF[view].items():
        da.ellipse((u - 3, v - 3, u + 3, v + 3), outline=(255, 230, 0), width=2)
        da.text((u + 4, v - 7), k, fill=(255, 230, 0), font=font)
        if k in MOD[view]:
            mu, mv = MOD[view][k]
            db.line((u, v, mu, mv), fill=(255, 40, 40), width=1)
            db.ellipse((u - 2, v - 2, u + 2, v + 2), outline=(255, 230, 0), width=1)
            db.ellipse((mu - 3, mv - 3, mu + 3, mv + 3), outline=(0, 230, 255), width=2)
            db.text((mu + 4, mv - 7), k, fill=(0, 230, 255), font=font)
            du, dv = mu - u, mv - v
            rows.append((view, k, du, dv, du / pm[view], dv / pm[view], conf.get(k, 1.0)))
    L.paste(a, (0, r_ * 518)); L.paste(b, (518, r_ * 518))
dl = ImageDraw.Draw(L)
dl.text((6, 4), "概念圖（黃）", fill=(255, 230, 0), font=font); dl.text((524, 4), "模型 %s（青）＋概念位置（黃）＋差距（紅）" % rn, fill=(0, 230, 255), font=font)
L.save(os.path.join(D, "landmarks.png"))
res = {}
for view, k, du, dv, mu_, mv_, c in rows:
    print("  %-5s %-12s du %+6.1f px  dv %+6.1f px  |  %+5.1f mm  %+5.1f mm%s" % (view, k, du, dv, mu_, mv_, "" if c >= 1 else "  （概念點信心 %.1f）" % c))
    res["%s.%s" % (view, k)] = [round(mu_, 2), round(mv_, 2)]
# r06：側面改成兩點對齊（鼻根＋下巴底，face_eval 用相機 roll／比例／平移讓這兩點剛好對上）；舊的瞳孔對齊數字另外印、存 side_pupil.*
if MOD.get("side_align"):
    print("側面對齊：%s（旋轉 %.1f°、%.2f px/mm）" % (MOD["side_align"], MOD.get("side_rot_deg", 0.0), pm["side"]))
if MOD.get("side_pupil"):
    spp = MOD["side_pupil_px_per_mm"]
    print("（舊）側面瞳孔對齊的差距：")
    for k, (u, v) in REF["side"].items():
        if k in MOD["side_pupil"]:
            mu, mv = MOD["side_pupil"][k]
            print("  side* %-12s %+5.1f mm  %+5.1f mm" % (k, (mu - u) / spp, (mv - v) / spp))
            res["side_pupil.%s" % k] = [round((mu - u) / spp, 2), round((mv - v) / spp, 2)]
json.dump(res, open(os.path.join(D, "landmarks_diff.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("套圖", os.path.join(D, "overlay_front.png"), os.path.join(D, "overlay_side.png"), os.path.join(D, "landmarks.png"))
