# 打草稿第 1 步：輔助線
#   python src/face_sketch_guides.py
#   1) 在參考照片上畫輔助線 → face_sketch/guides_photo_front.png、guides_photo_side.png
#   2) 依研究比例（RESEARCH-face-proportions.md）＋照片（研究範圍內取最接近照片的值）＋中性素臉的頭部大小，
#      算出 3D 輔助線（公尺）→ face_sketch/guides.json
#   中性素臉量測：face_sketch/neutral_measure.json（blender -b src/work/01-hero_prelattice.blend --python src/face_sketch_measure.py -- 輸出.json）
# 座標：Blender 世界座標，+X 角色右、+Y 臉朝前、+Z 上；原點腳底；公尺。
import os, sys, json, math
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.stdout.reconfigure(encoding="utf-8")
SRC = os.path.dirname(os.path.abspath(__file__))
CHARS = os.path.dirname(SRC)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(CHARS)))
SK = os.path.join(CHARS, os.environ.get("SKETCH_DIR") or "face_sketch")  # 主角新臉：SKETCH_DIR=face_sketch/hero_new
PH = os.path.join(ROOT, "assets", "concept", "characters-v5", "photo")

# ---------------- 照片上的輔助線（1408×1408 原圖像素；用格線放大圖手量，±5 px） ----------------
# 正面：01-hero-photo-front.jpg（u 從左、v 從上；畫面左＝人物右）
PF = dict(
    mid_u=704,                    # 兩瞳孔中點（525、883）
    pupil_R=(525, 572), pupil_L=(883, 572),
    hairline=160,                 # 中線髮際線（油頭往後梳，額頭皮膚上緣）
    brow=470,                     # 眉線（眉毛中心高度：眉峰上緣 450、眉頭 513）
    eye=572,                      # 眼線（瞳孔）
    sn=850,                       # 鼻底線（鼻小柱接上唇）
    mouth=990,                    # 嘴線（唇縫）
    chin=1215,                    # 下巴底
    zy=(308, 1102, 700),          # 臉寬（顴骨最寬處，耳朵前緣的臉輪廓）u 左、u 右、v
    go=(415, 1040, 975),          # 下顎寬（下顎角，正面輪廓轉折）
    chin_w=(622, 818, 1180),      # 下巴寬（下巴底上方約 6 mm）
    head=(238, 1186, 340),        # 頭寬（含油頭，最寬處）
)
# 側面：01-hero-photo-sideR.jpg（原圖，臉朝畫面右）
PS = dict(
    pupil=(1080, 558), vertex=5, hairline=240, brow=470, eye=558, sn=775, mouth=895, chin=1093,
    ear=(697, 514, 493, 775),     # 耳朵：前緣 u（耳屏）、後緣 u、上緣 v、下緣 v
    prn=(1232, 720), pg=(1140, 1030), me=(1075, 1093), go=(735, 955), g=(1152, 470), n=(1140, 545),
    tr=(1100, 240), ls=(1175, 850), li=(1165, 930), back=(212, 460),
)


def font(sz):
    for f in ("msjh.ttc", "msjhbd.ttc", "mingliu.ttc", "arial.ttf"):
        try:
            return ImageFont.truetype(f, sz)
        except OSError:
            pass
    return ImageFont.load_default()


def label(d, xy, text, col, f, anchor="lm"):
    x, y = xy
    d.text((x + 1, y + 1), text, fill=(0, 0, 0), font=f, anchor=anchor)
    d.text((x, y), text, fill=col, font=f, anchor=anchor)


COL = dict(h=(255, 210, 0), eye=(0, 230, 255), mouth=(255, 90, 200), w=(90, 255, 90), mid=(255, 255, 255),
           ear=(255, 140, 0), jaw=(255, 60, 60), e=(180, 120, 255), back=(120, 200, 255))


def draw_photo_front(out):
    im = Image.open(os.path.join(PH, "01-hero-photo-front.jpg")).convert("RGB")
    d = ImageDraw.Draw(im); f = font(30); W = im.size[0]
    P = PF
    d.line([(P["mid_u"], 0), (P["mid_u"], W)], fill=COL["mid"], width=3); label(d, (P["mid_u"] + 8, 40), "中線", COL["mid"], f)
    for k, name, c in (("hairline", "髮際線", "h"), ("brow", "眉線", "h"), ("eye", "眼線", "eye"), ("sn", "鼻底線", "h"),
                       ("mouth", "嘴線", "mouth"), ("chin", "下巴底", "h")):
        v = P[k]; d.line([(0, v), (W, v)], fill=COL[c], width=3); label(d, (10, v - 20), name, COL[c], f)
    # 三庭長度
    for a, b, nm in (("hairline", "brow", "上庭"), ("brow", "sn", "中庭"), ("sn", "chin", "下庭")):
        y0, y1 = P[a], P[b]; x = W - 150
        d.line([(x, y0), (x, y1)], fill=COL["h"], width=3)
        label(d, (x + 10, (y0 + y1) / 2), "%s %d" % (nm, y1 - y0), COL["h"], f)
    for k, nm, c in (("zy", "臉寬（顴骨）", "w"), ("go", "下顎寬", "jaw"), ("chin_w", "下巴寬", "jaw"), ("head", "頭寬", "back")):
        u0, u1, v = P[k]
        for u in (u0, u1):
            d.line([(u, v - 70), (u, v + 70)], fill=COL[c], width=4)
        d.line([(u0, v), (u1, v)], fill=COL[c], width=2)
        if k == "head":
            label(d, (u0 + 12, v - 34), "%s %d px" % (nm, u1 - u0), COL[c], f)
        else:
            label(d, (u1 + 12, v + (28 if k == "go" else 0)), "%s %d px" % (nm, u1 - u0), COL[c], f)
    ipd = P["pupil_L"][0] - P["pupil_R"][0]
    label(d, (20, W - 40), "瞳距 %d px；臉寬÷瞳距 %.2f、下顎÷臉寬 %.2f、眼到下巴÷瞳距 %.2f" % (
        ipd, (P["zy"][1] - P["zy"][0]) / ipd, (P["go"][1] - P["go"][0]) / (P["zy"][1] - P["zy"][0]), (P["chin"] - P["eye"]) / ipd), (255, 255, 255), f)
    im.save(out)


def draw_photo_side(out):
    im = Image.open(os.path.join(PH, "01-hero-photo-sideR.jpg")).convert("RGB")
    d = ImageDraw.Draw(im); f = font(30); W = im.size[0]
    P = PS
    for k, name, c in (("vertex", "頭頂", "h"), ("hairline", "髮際線", "h"), ("brow", "眉線", "h"), ("eye", "眼線", "eye"),
                       ("sn", "鼻底線", "h"), ("mouth", "嘴線", "mouth"), ("chin", "下巴底", "h")):
        v = P[k]; d.line([(0, v), (W, v)], fill=COL[c], width=3); label(d, (10, v + 20 if k == "vertex" else v - 20), name, COL[c], f)
    u0, u1, v0, v1 = P["ear"]
    d.rectangle([u1, v0, u0, v1], outline=COL["ear"], width=4); label(d, (u1 - 5, v1 + 26), "耳朵範圍", COL["ear"], f, "rm")
    d.line([(u0, 380), (u0, 900)], fill=COL["ear"], width=3); label(d, (u0 + 8, 395), "耳朵前緣", COL["ear"], f)
    # 下顎線（下巴底 → 下顎角）延長到耳垂下
    me, go = P["me"], P["go"]
    d.line([me, go], fill=COL["jaw"], width=5); label(d, ((me[0] + go[0]) / 2, (me[1] + go[1]) / 2 + 34), "下顎線", COL["jaw"], f)
    d.line([go, (go[0] - 25, go[1] - 230)], fill=COL["jaw"], width=3)
    # E-line（鼻尖→下巴最前）
    prn, pg = P["prn"], P["pg"]
    dx, dy = pg[0] - prn[0], pg[1] - prn[1]
    d.line([(prn[0] - dx * 0.15, prn[1] - dy * 0.15), (pg[0] + dx * 0.15, pg[1] + dy * 0.15)], fill=COL["e"], width=4)
    label(d, (prn[0] + 20, prn[1] - 40), "E-line", COL["e"], f)
    # 額頭斜線（眉間 → 髮際線）、後腦最凸
    d.line([P["g"], P["tr"]], fill=COL["w"], width=4); label(d, (P["tr"][0] + 10, P["tr"][1] + 50), "額頭", COL["w"], f)
    d.line([(P["back"][0], 200), (P["back"][0], 760)], fill=COL["back"], width=3); label(d, (P["back"][0] + 8, 215), "後腦（含頭髮）", COL["back"], f)
    for k in ("prn", "pg", "me", "go", "g", "n", "ls", "li"):
        x, y = P[k]; d.ellipse([x - 7, y - 7, x + 7, y + 7], outline=(255, 255, 255), width=3)
    # 量測
    def ang(a, b, c):
        v1 = (a[0] - b[0], -(a[1] - b[1])); v2 = (c[0] - b[0], -(c[1] - b[1]))
        return math.degrees(math.acos((v1[0] * v2[0] + v1[1] * v2[1]) / math.hypot(*v1) / math.hypot(*v2)))
    conv = ang(P["n"], prn, pg)
    L = math.hypot(dx, dy); nx, ny = dy / L, -dx / L        # 朝臉前方（+u）的法線
    def eline(p): return ((p[0] - prn[0]) * nx + (p[1] - prn[1]) * ny)
    sc = (P["chin"] - P["eye"]) / 112.9                      # 照片側面 px/mm（用正面照片的眼到下巴 1.80 瞳距換算）
    label(d, (20, W - 80), "側面凸度 n-prn-pg %.0f°；E-line 上唇 %+.1f、下唇 %+.1f mm" % (conv, eline(P["ls"]) / sc, eline(P["li"]) / sc), (255, 255, 255), f)
    label(d, (20, W - 40), "上庭 %d : 中庭 %d : 下庭 %d px" % (P["brow"] - P["hairline"], P["sn"] - P["brow"], P["chin"] - P["sn"]), (255, 255, 255), f)
    im.save(out)


# ---------------- 3D 輔助線（第 2 版：校準 2a，2026-12-11，人體測量資料為準） ----------------
# 比例來源一律是 RESEARCH-body-proportions.md（簡稱 RB）的條目；跟 RESEARCH-face-proportions.md（簡稱 RF）衝突時以 RB 為準。
# 舊版（只管臉、比例來自 RF＋照片）存成 face_sketch/guides_v1.json；make_guides_v1 留在 git 歷史。
# 座標：第一階段（body_calib）後的身體，在 build_body 的 head_anchor 平移後的座標（＝晶格前存檔 prelattice.blend 的座標）。
#   head_anchor 維持平移（CALIB.md 第 6 點選項二）：第 2 步以後的 cfg 參數（大面、五官、形狀都是相對瞳孔或舊世界座標）全部不用改；
#   輔助線、晶格都用「新身體＋平移」重量重解，所以頭的大小、形狀是新身體的。
ANTHRO = dict(   # RB 第 5 節「建議目標值總表」（mm）
    head_h=(239.0, "RB §5 全頭高（AIST A36 238.7±8.0）"),
    head_len=(190.0, "RB §5 頭長 眉間→後頭點（AIST A1 189.6±6.9）"),
    head_w=(162.0, "RB §5 頭寬 euryon（AIST A2 161.9±5.9）"),
    zy=(146.0, "RB §5 雙顴寬 zy-zy（AIST A7 146.5±5.2）"),
    go_bone=(112.0, "RB §5 下顎寬 go-go 骨（AIST A8 111.7±5.0，用力壓到骨頭）"),
    go_skin=(118.0, "RB §5 下顎寬：軟組織外輪廓比骨寬 → 皮膚 117～120 取 118"),
    n_gn=(124.0, "RB §5 形態面高 鼻根→頦下點（AIST A15 123.9±6.3）"),
    ipd=(63.6, "RB §5 瞳距 62（56～68）；維持第一階段校準後的現值 63.6（+0.5 SD）"),
    icd=(35.0, "RB §5 內眼角距 en-en（AIST A10 34.9±3.1）"),
    nose=(35.5, "RB §5 鼻寬 al-al 36（AIST A12 36.2±2.4）；RB §6 建議 35～36"),
    mouth=(47.5, "RB §5 嘴寬 ch-ch（AIST A13 47.6±3.2）"),
    ear_len=(63.0, "RB §5 耳長（AIST A19 63.1±4.1）"),
    tragion_vertex=(134.0, "RB §5 耳珠→頭頂（垂直）134（122～143）"),
)
# 頭型（RB 沒有直接數字的，寫推導與門檻來源：SKILL.md 頭部檢查 H2～H4、headcheck/FINDINGS.md）
HEAD_SHAPE = dict(
    eu_depth=70.0,     # 頭最寬處（頂結節）在頭頂下 70 mm＝耳上緣上方約 37 mm（FINDINGS：頂結節在耳上 3～5 cm；H3 要 ≥ 20 mm）
    crown_p=2.3,       # 頭頂正面剪影＝超橢圓 (1−(1−d/eu_depth)^p)^(1/p)：p 2.3 → 頭頂下 30 mm 寬 0.869、40 mm 0.935 × 頭寬（H2 門檻 0.85／0.90）
    below=[(70, 1.0), (85, 0.993), (100, 0.982), (115, 0.975)],   # 頂結節以下到耳上緣：慢慢收（太陽穴、顳窩），最寬處才會在耳上方
    ear_protrusion_max=12.0, ear_protrusion_target=9.0,          # H4（暫定 ≤ 12）
)
# 正面「可見輪廓」（front_outline：從正前方看、遇到深度跳 > 6 mm 就停）跟人體測量的點（顴弓點、下顎角點）不是同一個東西：
#   s6 實測（同一個網格）：顴弓點寬 146.2（body_measure A7）vs 瞳孔下 22 mm 可見輪廓 141.1；下顎角點寬 117.4（A8 皮膚剪影）vs 可見輪廓 109.5。
#   → 晶格與大面用的正面輪廓目標 = 人體測量目標 − 這個差（顴骨 −5.1、下顎角 −7.9），驗收時兩種都量（face_sketch.anthro_points）。
FRONT_OFFSET = dict(zy=5.1, go=7.9)
JAW_BULGE = 4.5     # mm：下顎角 → 下巴的正面輪廓往外凸（H11）
CHIN_IPD = 0.58     # 下巴正面寬 ÷ 瞳距（RF）
# 主角新臉（2026-12-14，使用者：主角臉全部重做，「下巴短一點、臉圓一點」）：SKETCH_DIR 底下有 guides_override.json 就覆蓋上面的人體測量目標
#   （anthro：{名稱: [mm, 來源說明]}、jaw_bulge、chin_ipd、version）；舊的 face_sketch/guides.json 不動
_OV_P = os.path.join(SK, "guides_override.json")
OVERRIDE = json.load(open(_OV_P, encoding="utf-8")) if os.path.isfile(_OV_P) else {}
for _k, _v in OVERRIDE.get("anthro", {}).items():
    ANTHRO[_k] = (float(_v[0]), _v[1])
JAW_BULGE = float(OVERRIDE.get("jaw_bulge", JAW_BULGE))
CHIN_IPD = float(OVERRIDE.get("chin_ipd", CHIN_IPD))


def make_guides(neu):
    I = neu["ipd"]; ez = neu["eye_z"]; py = neu["pupil_R"][1]
    sn_z = neu["sn"][2]
    A = {k: v[0] / 1000 for k, v in ANTHRO.items()}
    G = dict(units="m", origin="feet", axes="+X 角色右, +Y 臉朝前, +Z 上", version=OVERRIDE.get("version", "c2a（校準 2a：人體測量）"),
             anchor=dict(pupil_z=ez, ipd=I, pupil_y=py,
                         note="瞳孔（眼線）＝MPFB 中性素臉（第一階段校準後身體、head_anchor 平移後）原本的值；頭部大小改用人體測量（RESEARCH-body-proportions）"),
             frame="head_anchor 平移後（prelattice.blend）；body_calib.head_anchor 維持")
    L = {}; S = {}
    brow = ez + 0.0130
    nasion = ez + 0.0025
    me_z = nasion - A["n_gn"]                               # 形態面高 N-Gn 124
    vertex = me_z + A["head_h"]                             # 全頭高 239
    middle = brow - sn_z; lower = sn_z - me_z
    L["vertex"] = dict(z=vertex, src="下巴底 + 全頭高 239（%s）" % ANTHRO["head_h"][1])
    L["hairline"] = dict(z=brow + middle, src="三庭：上庭＝中庭 %.1f mm（RF；只當參考線）" % (middle * 1000))
    L["brow"] = dict(z=brow, src="眉毛中心＝瞳孔上 13 mm（素臉，五官不動）")
    L["eye"] = dict(z=ez, src="瞳孔（素臉，錨點）")
    L["nasion"] = dict(z=nasion, src="RF：鼻根在瞳孔上 2～3 mm（取 2.5）；形態面高的上端")
    L["sn"] = dict(z=sn_z, src="鼻底（素臉，五官不動）")
    L["mouth"] = dict(z=neu["stomion_z"], src="唇縫（素臉，五官不動）")
    L["chin"] = dict(z=me_z, src="鼻根 − 形態面高 %.1f（%s）→ 眼到下巴 %.1f mm；下庭÷中庭 %.2f（RF 1.0～1.1）"
                     % (ANTHRO["n_gn"][0], ANTHRO["n_gn"][1], (ez - me_z) * 1000, lower / middle))
    # 寬度：w＝正面可見輪廓的目標（晶格、大面用）；w_anthro＝人體測量定義的目標（驗收；face_sketch.anthro_points）
    W = {}
    W["zy"] = dict(z=ez - 0.022, w=A["zy"] - FRONT_OFFSET["zy"] / 1000, w_anthro=A["zy"], anthro="zygion（顴弓最外側；body_measure A7 同法）",
                   src="雙顴寬 146（%s）；正面可見輪廓＝146 − %.1f（s6 實測差）；高度＝瞳孔下 22 mm（照片最寬處；A7 顴弓點實測在瞳孔下約 24 mm）" % (ANTHRO["zy"][1], FRONT_OFFSET["zy"]))
    go_z = ez - 0.627 * (ez - me_z)
    W["go"] = dict(z=go_z, w=A["go_skin"] - FRONT_OFFSET["go"] / 1000, w_anthro=A["go_skin"], w_bone=A["go_bone"], anthro="gonion（下顎角轉角，皮膚剪影；body_measure A8 同法）",
                   src="下顎寬：骨 %.0f、皮膚 %.0f（%s）；正面可見輪廓＝%.0f − %.1f（s6 實測差）；高度＝照片正面下顎角轉折（眼到下巴的 62.7%%）" % (ANTHRO["go_bone"][0], ANTHRO["go_skin"][0], ANTHRO["go_skin"][1], ANTHRO["go_skin"][0], FRONT_OFFSET["go"]))
    W["chin"] = dict(z=me_z + 0.006, w=CHIN_IPD * A["ipd"], src="RF：下巴正面寬 %.2f 瞳距（RB 沒有這項；照片 0.55；舊版 0.58）× 瞳距 63.6；在下巴底上 6 mm" % CHIN_IPD)
    W["head"] = dict(w=A["head_w"], src="頭寬 euryon 162（%s）；量耳朵以上最寬處（不含耳朵）" % ANTHRO["head_w"][1])
    G["front"] = dict(lines=L, widths=W, contour=[[W["zy"]["z"], W["zy"]["w"] / 2], [go_z, W["go"]["w"] / 2],
                                                     [W["chin"]["z"], W["chin"]["w"] / 2], [me_z, 0.0]],
                      contour_src="正面可見輪廓：顴骨 → 下顎角 → 下巴；寬度見 widths。contour_full 在下顎角→下巴中間加一點往外凸 %.1f mm（H11：下顎角要有轉折、不要 V 字錐子臉；v1 用直線＋「超出就往內推」，下顎角被削成 V）" % JAW_BULGE)
    zgo, wgo = go_z, W["go"]["w"] / 2; zch, wch = W["chin"]["z"], W["chin"]["w"] / 2
    mid = [(zgo + zch) / 2, (wgo + wch) / 2 + JAW_BULGE / 1000]
    q1 = [zgo + 0.25 * (zch - zgo), wgo + 0.25 * (wch - wgo) + 0.6 * JAW_BULGE / 1000]
    q3 = [zgo + 0.75 * (zch - zgo), wgo + 0.75 * (wch - wgo) + 0.6 * JAW_BULGE / 1000]
    c = G["front"]["contour"]
    G["front"]["contour_full"] = [c[0], c[1], q1, mid, q3, c[2], c[3]]
    # ---- 耳朵（第 2 步做：長 63、往後貼頭、耳輪上緣修圓）----
    ear = neu["ear"]
    ear_mid = (brow + sn_z) / 2
    ear_top, ear_bot = ear_mid + A["ear_len"] / 2, ear_mid - A["ear_len"] / 2
    # ---- 側面 ----
    prn = neu["prn"]; n = neu["n"]; pg0 = neu["pg"]
    pg_z = me_z + 0.010
    a = math.atan2(n[2] - prn[2], n[1] - prn[1]); b = a + math.radians(140.0)
    pg_y = prn[1] + (pg_z - prn[2]) * math.cos(b) / math.sin(b)
    me_y = neu["me"][1] + (pg_y - pg0[1])
    cond = (ear["front"] - 0.003, (ear_top + ear_bot) / 2 + 0.003)
    t_dir = (-math.cos(math.radians(23)), math.sin(math.radians(23)))
    r_dir = (-math.cos(math.radians(83)), math.sin(math.radians(83)))
    dy, dz = cond[0] - me_y, cond[1] - me_z
    det = t_dir[0] * r_dir[1] - t_dir[1] * r_dir[0]
    t = (dy * r_dir[1] - dz * r_dir[0]) / det
    go = (me_y + t * t_dir[0], me_z + t * t_dir[1])
    g = neu["g"]
    S["vertex"] = L["vertex"]
    S["back"] = dict(y=g[1] - A["head_len"], src="頭長 190（%s），從眉間往後量" % ANTHRO["head_len"][1])
    S["forehead"] = dict(p0=[g[1], g[2]], deg=12.0, z1=L["hairline"]["z"], src="照片：眉間→髮際線往後傾 12°（RB、RF 都沒有）")
    S["pg"] = dict(y=pg_y, z=pg_z, src="RF 側面凸度 n-prn-pg 140°（RB 沒有側面角度）")
    S["me"] = dict(y=me_y, z=me_z, src="下巴底（正面同一條線）")
    S["go"] = dict(y=go[0], z=go[1], src="RF 下顎角 120°、下顎平面 23°（照片）、下顎枝通過耳屏前")
    S["cond"] = dict(y=cond[0], z=cond[1])
    S["ear"] = dict(top=ear_top, bot=ear_bot, front=ear["front"], len=A["ear_len"],
                    protrusion_max=HEAD_SHAPE["ear_protrusion_max"], protrusion_target=HEAD_SHAPE["ear_protrusion_target"],
                    src="耳長 63（%s），中心在眉線與鼻底線中間（傳統比例；耳珠→頭頂 134 驗算）；前緣＝素臉；"
                        "外突 ≤ 12 mm（SKILL H4 暫定，目標 9）、耳輪上緣圓弧（H10）" % ANTHRO["ear_len"][1])
    S["eline"] = dict(prn=[prn[1], prn[2]], pg=[pg_y, pg_z], ls=-1.0, li=1.0, src="RF：上唇在線後 1 mm、下唇在線前 1 mm（這一步不動嘴唇，只量）")
    G["side"] = S
    # ---- 頭型（新增）：頭頂圓度、頂結節、後腦、耳朵外突 ----
    hs = HEAD_SHAPE; W2 = A["head_w"]
    crown = []
    for d in range(4, int(round((vertex - ear_top) * 1000)) + 1, 2):
        if d <= hs["eu_depth"]:
            u = 1 - d / hs["eu_depth"]; r = (1 - u ** hs["crown_p"]) ** (1 / hs["crown_p"])
        else:
            r = float(np.interp(d, [p[0] for p in hs["below"]], [p[1] for p in hs["below"]]))
        crown.append([d, round(W2 * r * 1000, 2)])
    G["head"] = dict(
        breadth=A["head_w"], length=A["head_len"], height=A["head_h"], index=round(A["head_w"] / A["head_len"] * 100, 1),
        vertex_z=vertex, ear_top_z=ear_top, ear_top_depth=vertex - ear_top, eu_depth=hs["eu_depth"] / 1000,
        crown_mm=crown,
        crown_src="頭頂下 d mm 的正面剪影全寬（不含耳朵，跟 head_check 同法）。d ≤ %d：超橢圓 p=%.1f（H2：30 mm %.3f、40 mm %.3f × 頭寬）；以下慢慢收到耳上緣 %.3f（H3：最寬處在耳上緣上方 %.0f mm）"
                  % (hs["eu_depth"], hs["crown_p"], dict(crown)[30] / W2 / 1000, dict(crown)[40] / W2 / 1000, crown[-1][1] / W2 / 1000, (vertex - ear_top) * 1000 - hs["eu_depth"]),
        checks=dict(H1="頭部指數 82～88（162/190＝85.3）", H2="30 mm ≥ 0.85、40 mm ≥ 0.90 × 頭寬", H3="最寬處在耳上緣上方 ≥ 20 mm", H4="耳朵外突 ≤ 12 mm"),
        back_src=S["back"]["src"])
    G["features_ref"] = {k: dict(mm=ANTHRO[k][0], src=ANTHRO[k][1]) for k in ("ipd", "icd", "nose", "mouth", "ear_len", "tragion_vertex")}
    G["features_ref"]["note"] = "五官尺寸由第 4 步（下一個 agent）處理；這裡只記錄人體測量目標"
    G["ratios"] = dict(
        three_courts=[middle * 1000, middle * 1000, lower * 1000],
        eye_chin_ipd=(ez - me_z) / I, face_index=A["n_gn"] / A["zy"] * 100, zy_ipd=A["zy"] / A["ipd"], jaw_zy=A["go_skin"] / A["zy"],
        jaw_zy_bone=A["go_bone"] / A["zy"], chin_ipd=CHIN_IPD, head_index=A["head_w"] / A["head_len"], convexity=140, gonial=120)
    G["sources"] = {k: v[1] for k, v in ANTHRO.items()}
    G["conflicts"] = photo_conflicts(G)
    return G


def photo_conflicts(G):
    """照片量到的（含頭髮）vs 人體測量目標：列出差距（以人體測量為準）"""
    ipd_px = PF["pupil_L"][0] - PF["pupil_R"][0]; ppm_f = ipd_px / 63.6             # 正面 px/mm（用瞳距 63.6 換算）
    ppm_s = (PS["chin"] - PS["eye"]) / ((G["anchor"]["pupil_z"] - G["front"]["lines"]["chin"]["z"]) * 1000)   # 側面 px/mm（眼到下巴）
    out = []
    def add(name, photo, target, note):
        out.append(dict(item=name, photo_mm=round(photo, 1), target_mm=round(target, 1), diff=round(photo - target, 1), note=note))
    add("頭寬（照片含油頭）", (PF["head"][1] - PF["head"][0]) / ppm_f, 162, "照片含頭髮（兩側各約 5 mm）→ 扣掉約 %.0f；以 162 為準" % ((PF["head"][1] - PF["head"][0]) / ppm_f - 10))
    add("頭長（照片側面，含頭髮）", (PS["g"][0] - PS["back"][0]) / ppm_s, 190, "含後腦頭髮；以 190 為準")
    add("正面可見臉寬（顴骨）", (PF["zy"][1] - PF["zy"][0]) / ppm_f, G["front"]["widths"]["zy"]["w"] * 1000, "照片＝可見輪廓，對應 146 − 5.1")
    add("正面可見下顎寬", (PF["go"][1] - PF["go"][0]) / ppm_f, G["front"]["widths"]["go"]["w"] * 1000, "照片＝可見輪廓，對應皮膚 118 − 7.9")
    add("耳長（照片側面）", (PS["ear"][3] - PS["ear"][2]) / ppm_s, 63, "以 63 為準")
    add("眼到下巴（照片正面）", (PF["chin"] - PF["eye"]) / ppm_f, (G["anchor"]["pupil_z"] - G["front"]["lines"]["chin"]["z"]) * 1000, "以形態面高 124 推導的為準")
    return out


def label_renders(out):
    """face_sketch_eval.py 拍完之後：在灰模圖上加標籤，做 compare_<輪>.png"""
    M = json.load(open(os.path.join(out, "eval_meta.json"), encoding="utf-8"))
    G = json.load(open(os.path.join(SK, "guides.json"), encoding="utf-8"))
    E = M["E"]; TAG = M["tag"]; ez, py, PPM_F, PPM_S = M["ez"], M["py"], M["ppm_f"], M["ppm_s"]
    F, S = G["front"], G["side"]; Lz = {k: v["z"] for k, v in F["lines"].items()}
    def uv_front(x, z): return (704 - x * PPM_F, 704 - (z - (ez - (704 - 572) / PPM_F)) * PPM_F)
    def uv_side(y, z): return (704 + (y - (py - (1080 - 704) / PPM_S)) * PPM_S, 704 - (z - (ez - (704 - 558) / PPM_S)) * PPM_S)
    f = font(30); fs_ = font(24)
    NM = dict(vertex="頭頂", hairline="髮際線", brow="眉線", eye="眼線", sn="鼻底線", mouth="嘴線", chin="下巴底")
    def lc(k): return COL["eye"] if k == "eye" else (COL["mouth"] if k == "mouth" else COL["h"])
    im = Image.open(M["front"]).convert("RGB"); d = ImageDraw.Draw(im)
    for k, nm in NM.items():
        u, v = uv_front(0.13, Lz[k]); label(d, (10, v - 20 if k != "vertex" else v + 22), nm, lc(k), f)
    for k, nm, c, e in (("zy", "臉寬", "w", "臉寬（顴骨）"), ("go", "下顎寬", "jaw", "下顎寬"), ("chin", "下巴寬", "jaw", "下巴寬")):
        w = F["widths"][k]; u, v = uv_front(-w["w"] / 2, w["z"])
        label(d, (u + 10, v), "%s %.1f（%+.1f mm）" % (nm, w["w"] * 1000, E[e]), COL[c], fs_)
    hw = F["widths"]["head"]["w"] / 2
    u, v = uv_front(-hw, Lz["hairline"] + 0.01); label(d, (u + 10, v), "頭寬 %.1f（%+.1f）" % (hw * 2000, E["頭寬"]), COL["back"], fs_)
    for z, r, l in M.get("outline", []):
        for x in (r, -l):
            u, v = uv_front(x, z); d.ellipse([u - 3, v - 3, u + 3, v + 3], fill=(255, 255, 0))
    label(d, (20, 1370), "灰模＋輔助線（%s）：頭頂 %+.1f、下巴底 %+.1f、輪廓最大 %+.1f mm" % (TAG, E["頭頂"], E["下巴底"], E["輪廓（顴骨→下顎→下巴）最大"]), (255, 255, 255), fs_)
    im.save(M["front"])
    im = Image.open(M["side"]).convert("RGB"); d = ImageDraw.Draw(im)
    for k, nm in NM.items():
        u, v = uv_side(-0.12, Lz[k]); label(d, (10, v - 20 if k != "vertex" else v + 22), nm, lc(k), f)
    u, v = uv_side(S["back"]["y"], Lz["hairline"] + 0.02); label(d, (u + 8, v + 16), "後腦（%+.1f）" % E["後腦"], COL["back"], fs_)
    fh = S["forehead"]; z1 = fh["z1"]
    u, v = uv_side(fh["p0"][0] - (z1 - fh["p0"][1]) * math.tan(math.radians(fh["deg"])), z1)
    label(d, (u + 12, v + 20), "額頭 12°（最大 %+.1f）" % E["額頭斜度 最大"], COL["w"], fs_)
    me, go = S["me"], S["go"]
    u, v = uv_side((me["y"] + go["y"]) / 2, (me["z"] + go["z"]) / 2); label(d, (u, v + 34), "下顎線（最大 %+.1f）" % E["下顎線 最大"], COL["jaw"], fs_)
    u, v = uv_side(S["pg"]["y"], S["pg"]["z"]); label(d, (u + 14, v), "Pg（%+.1f）" % E["下巴前後（Pg）"], (255, 255, 255), fs_)
    el = S["eline"]; u, v = uv_side(el["prn"][0], el["prn"][1]); label(d, (u + 20, v - 40), "E-line", COL["e"], fs_)
    u, v = uv_side(M["ear_back"], S["ear"]["bot"]); label(d, (u - 5, v + 24), "耳朵範圍", COL["ear"], fs_, "rm")
    for y, z, _ in M["jaw"]:
        u, v = uv_side(y, z); d.ellipse([u - 3, v - 3, u + 3, v + 3], fill=(255, 255, 0))
    label(d, (20, 1370), "側面：後腦 %+.1f、額頭 %+.1f、Pg %+.1f、下顎線 %+.1f mm" % (E["後腦"], E["額頭斜度 最大"], E["下巴前後（Pg）"], E["下顎線 最大"]), (255, 255, 255), fs_)
    im.save(M["side"])
    pf, ps = os.path.join(SK, "guides_photo_front.png"), os.path.join(SK, "guides_photo_side.png")
    H = 704
    if M.get("planes"):
        label_planes(out, M, E, uv_front, uv_side, f, fs_)
        return
    cmp_ = Image.new("RGB", (H * 2, H * 2), (40, 40, 40))
    for i, p in enumerate((pf, M["front"], ps, M["side"])):
        cmp_.paste(Image.open(p).convert("RGB").resize((H, H), Image.LANCZOS), ((i % 2) * H, (i // 2) * H))
    d = ImageDraw.Draw(cmp_)
    for i, t in enumerate(("照片＋輔助線（正面）", "模型灰模＋輔助線（正面）", "照片＋輔助線（側面）", "模型灰模＋輔助線（側面）")):
        label(d, ((i % 2) * H + 12, (i // 2) * H + 50), t, (255, 255, 255), font(26))
    cmp_.save(os.path.join(out, "compare_%s.png" % TAG.replace("/", "_")))
    print("標籤完成", out)


# ---------------- 第 3 步：照片上的大面分界線（手標，1408 px 原圖座標） ----------------
# 正面：只標畫面左半（人物右臉），右半鏡射（中線 u=704）
PLANE_PHOTO = dict(
    front=[
        ("顳線", [(335, 440), (345, 330), (330, 200)]),
        ("眉骨上緣", [(690, 440), (560, 428), (420, 430), (320, 450)]),
        ("顴骨外緣", [(380, 590), (345, 690), (370, 770)]),
        ("顴骨下緣", [(330, 740), (420, 800), (500, 840)]),
        ("顴骨內緣", [(560, 640), (530, 730), (500, 840)]),
        ("口周", [(500, 840), (480, 960), (530, 1090)]),
        ("下顎側面前緣", [(530, 1090), (600, 1170)]),
        ("下顎下緣", [(415, 975), (470, 1080), (560, 1170), (640, 1212)]),
        ("下巴正面", [(615, 1110), (612, 1175), (640, 1212), (704, 1214)]),
    ],
    q34=[   # 01-hero-photo-34R.jpg（臉朝畫面右，近側＝人物右臉）
        ("顳線", [(600, 450), (560, 340), (560, 200)]), ("顳線", [(1080, 445), (1085, 340), (1075, 220)]),
        ("眉骨上緣", [(880, 445), (760, 430), (620, 445)]), ("眉骨上緣", [(950, 450), (1050, 430), (1130, 445)]),
        ("顴骨外緣", [(620, 590), (570, 690), (600, 780)]),
        ("顴骨下緣", [(560, 760), (660, 800), (760, 850)]),
        ("顴骨內緣", [(820, 640), (790, 740), (760, 850)]),
        ("顴弓下緣", [(580, 700), (480, 690), (420, 690)]),
        ("口周", [(760, 850), (760, 960), (800, 1080)]), ("口周", [(1040, 850), (1030, 960), (1000, 1060)]),
        ("下顎下緣", [(890, 1165), (700, 1100), (520, 1030), (455, 985)]), ("下顎下緣", [(990, 1150), (1080, 1080), (1140, 960)]),
        ("下顎枝後緣", [(455, 985), (435, 890), (420, 800)]),
        ("下巴正面", [(820, 1080), (845, 1150), (900, 1170), (990, 1150)]),
    ],
    side=[
        ("顳線", [(1070, 450), (1040, 350), (1040, 250)]),
        ("眉骨上緣", [(1150, 455), (1080, 445), (1030, 455)]),
        ("顴骨外緣", [(1010, 580), (975, 670), (990, 750)]),
        ("顴骨下緣", [(900, 730), (990, 760), (1080, 800)]),
        ("顴弓下緣", [(990, 720), (880, 700), (760, 690)]),
        ("口周", [(1100, 790), (1090, 890), (1110, 990)]),
        ("下顎下緣", [(1075, 1093), (905, 1020), (735, 955)]),
        ("下顎枝後緣", [(735, 955), (720, 860), (705, 775)]),
    ],
)
PLANE_COL = (70, 60, 230)


def draw_planes(im, lines, mirror=False, width=4):
    d = ImageDraw.Draw(im)
    for nm, pts in lines:
        for m in ((False, True) if mirror else (False,)):
            pp = [((1408 - u) if m else u, v) for u, v in pts]
            d.line(pp, fill=PLANE_COL, width=width, joint="curve")
    return im


def label_planes(out, M, E, uv_front, uv_side, f, fs_):
    """第 3 步：照片加大面線、模型圖加角度標註，合成三排對照（正面／3/4／側面）"""
    TAG = M["tag"]; A = M.get("ang", {})
    PH_34 = os.path.join(PH, "01-hero-photo-34R.jpg")
    pf = draw_planes(Image.open(os.path.join(SK, "guides_photo_front.png")).convert("RGB"), PLANE_PHOTO["front"], mirror=True)
    pq = draw_planes(Image.open(PH_34).convert("RGB"), PLANE_PHOTO["q34"])
    ps = draw_planes(Image.open(os.path.join(SK, "guides_photo_side.png")).convert("RGB"), PLANE_PHOTO["side"])
    for im_, p_ in ((pf, "photo_front_planes.png"), (pq, "photo_q34_planes.png"), (ps, "photo_side_planes.png")):
        im_.save(os.path.join(SK, p_))
    # 照片頸頦角（手標：下巴底 1075,1093；頸頦點 915,1085；脖子 855,1255）
    d = ImageDraw.Draw(ps)
    for a, b in (((1075, 1093), (915, 1085)), ((915, 1085), (855, 1255))):
        d.line([a, b], fill=(255, 255, 255), width=3)
    label(d, (870, 1265), "頸頦角約 105°（手標）", (255, 255, 255), fs_)
    # 模型側面：角度
    im = Image.open(M["side"]).convert("RGB"); d = ImageDraw.Draw(im)
    if "C" in A:
        me = M["E_me"] if "E_me" in M else None
    for y, z in A.get("jaw_strict", []):
        u, v = uv_side(y, z); d.ellipse([u - 4, v - 4, u + 4, v + 4], fill=(0, 230, 255))
    for y, z in A.get("ramus_pts", []):
        u, v = uv_side(y, z); d.ellipse([u - 3, v - 3, u + 3, v + 3], fill=(255, 140, 0))
    if "C" in A and "N30" in A:
        u0, v0 = uv_side(*A["C"]); u1, v1 = uv_side(*A["N30"])
        d.line([(u0, v0), (u1, v1)], fill=(255, 255, 255), width=2); d.ellipse([u0 - 5, v0 - 5, u0 + 5, v0 + 5], outline=(255, 255, 255), width=2)
        label(d, (u0 - 20, v0 + 40), "頸頦角 %.0f°（直線法）／%.0f°（三點）" % (A.get("cma_lines", float("nan")), A["cma_3pt"]), (255, 255, 255), fs_, "rm")
    if "gonial" in A:
        u, v = uv_side(*A["go_pt"]); label(d, (u - 10, v - 40), "下顎角 %.0f°" % A["gonial"], (255, 140, 0), fs_, "rm")
    label(d, (20, 1330), "青點＝下顎下緣（底面 nz<-0.8）%+.1f mm；黃點＝舊量法（nz<-0.55，會抓到錐形側面）" % E.get("下顎線（底面 nz<-0.8）最大", float("nan")), (255, 255, 255), fs_)
    im.save(M["side"])
    imq = Image.open(M["q34"]).convert("RGB"); d = ImageDraw.Draw(imq)
    label(d, (20, 1370), "灰模 3/4（右轉 %.0f°）＋大面分界線（%s）" % (M.get("q34_deg", 35), TAG), (40, 40, 40), fs_)
    imq.save(M["q34"])
    H = 704
    cmp_ = Image.new("RGB", (H * 2, H * 3), (40, 40, 40))
    for i, im_ in enumerate((pf, Image.open(M["front"]), pq, imq, ps, Image.open(M["side"]))):
        cmp_.paste(im_.convert("RGB").resize((H, H), Image.LANCZOS), ((i % 2) * H, (i // 2) * H))
    d = ImageDraw.Draw(cmp_)
    for i, t in enumerate(("照片＋輔助線＋大面線（正面）", "灰模＋輔助線＋大面線（正面）", "照片＋大面線（3/4）", "灰模＋大面線（3/4）",
                           "照片＋輔助線＋大面線（側面）", "灰模＋輔助線＋大面線（側面）")):
        label(d, ((i % 2) * H + 12, (i // 2) * H + 50), t, (255, 255, 255), font(26))
    cmp_.save(os.path.join(out, "compare_%s.png" % TAG.replace("/", "_")))
    print("標籤完成（三排）", out)


if len(sys.argv) > 2 and sys.argv[1] == "label":
    label_renders(sys.argv[2]); sys.exit(0)

if __name__ == "__main__":
    os.makedirs(SK, exist_ok=True)
    draw_photo_front(os.path.join(SK, "guides_photo_front.png"))
    draw_photo_side(os.path.join(SK, "guides_photo_side.png"))
    neu_p = sys.argv[1] if len(sys.argv) > 1 else os.path.join(SK, "neutral_measure.json")
    neu = json.load(open(neu_p, encoding="utf-8"))
    G = make_guides(neu)
    G["neutral_measure"] = os.path.relpath(neu_p, CHARS).replace(os.sep, "/")
    gp = os.path.join(SK, "guides.json")
    if not OVERRIDE and os.path.isfile(gp) and not os.path.isfile(os.path.join(SK, "guides_v1.json")):
        import shutil; shutil.copy(gp, os.path.join(SK, "guides_v1.json")); print("舊輔助線備份 → guides_v1.json")
    json.dump(G, open(gp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    ez = neu["eye_z"]
    print("3D 輔助線（相對瞳孔 mm）：")
    for k, v in G["front"]["lines"].items():
        print("  %-8s z=%.4f  %+7.1f  %s" % (k, v["z"], (v["z"] - ez) * 1000, v["src"]))
    for k, v in G["front"]["widths"].items():
        print("  寬 %-5s %.1f mm（人體測量 %s）  %s" % (k, v["w"] * 1000, round(v["w_anthro"] * 1000, 1) if "w_anthro" in v else "-", v["src"]))
    for k, v in G["side"].items():
        print("  側 %-8s %s" % (k, {a: (round(b, 4) if isinstance(b, float) else b) for a, b in v.items() if a != "src"}))
    H = G["head"]
    print("頭型：", {k: (round(v, 4) if isinstance(v, float) else v) for k, v in H.items() if k not in ("crown_mm",)})
    print("頭頂剪影（d mm → 全寬 mm）：", [c for c in H["crown_mm"] if c[0] % 10 == 0])
    print("比例", {k: (round(v, 3) if isinstance(v, float) else v) for k, v in G["ratios"].items()})
    for c in G["conflicts"]: print("照片 vs 人體測量：", c)
