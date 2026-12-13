# -*- coding: utf-8 -*-
"""
face_shape_adjust.py — 臉形微調工具：用「幾個有解剖意義的參數」改臉的輪廓（下巴長短、臉圓度、下顎寬、臉頰），可重複調用
=====================================================================================================================
2026-12-14，Claude。使用者看了主角新臉（半臉＋鏡像 L2）後說：「主角的我覺得現在不太好看，需要改成下巴再短一點，然後臉稍微圓一點的」。
純 numpy／scipy（＋matplotlib 畫差異圖），不需要 Blender；只讀底 GLB，輸出都是新檔（不會覆蓋 01-hero.glb／_m）。

做什麼
  1. 在底 GLB 的頭頸網格上自動找定位點（中線剖面＋水平切片，不用手標）：
       n 鼻根、prn 鼻尖、sn 鼻下點、ls 上唇、sto 口裂、li 下唇、sl 頦唇溝、pg 頦前點、me 頦下點（下巴最低點）、
       顴寬（zy–zy）、各高度的臉寬、下顎角高度與位置（gonion 近似：口裂高度＋3 mm 的切片最寬處）。
  2. 依參數組一個「位移場」（每個參數一塊區域，區域內權重 1、區域邊緣 smoothstep 平滑衰減到 0，區域外完全不動）：
       --chin_len   下巴長度（mm，負＝變短）。整塊頦部（me、pg 與下巴底面）往上平移 |chin_len|，
                    下唇下緣到頦部之間的軟組織被壓短（smoothstep：靠下唇那端位移與斜率都是 0 → 嘴唇不動）。
                    左右在 |x| 22→50 mm 間衰減（下顎體往後一半不動，下顎角不動）；下巴底面往喉嚨方向衰減（脖子不動）。
                    解剖上＝頦成形術的「縮短頦部」：骨頭（頦聯合）變矮，軟組織跟著，嘴和下顎角不動。
       --round      臉圓度 0～1。沒另外指定時決定下面四個參數：--jaw_width 6×、--cheek 3×、--chin_width 2×、--zygo 0×（mm）。
                    （第一版 4×／2.5×／1.5×：圓度 0.5 時口裂高度臉寬只 +2.9 mm，看不太出來 → 加大）
       --jaw_width  下顎角（gonion）往外（每邊 mm，水平朝外）。從下巴往上漸增、在下顎角高度最大、往顴骨漸弱；
                    前後只在咬肌／下顎枝那一帶（耳垂前、嘴角後）→ 下顎線從「V」變緩、下臉變寬。
       --cheek      臉頰（顴下凹陷，頰脂墊位置：鼻下高度、臉寬約 0.78 處）沿平滑過的法線往外鼓（mm）→ 凹陷變淺、臉頰圓。
       --chin_width 下巴左右變寬（每邊 mm，|x| ≥ 18 mm 全量，中線不動）→ 下巴不尖。
       --zygo       顴骨往外（每邊 mm，水平）；預設 0（使用者沒說顴骨要寬）。
       --chin_proj  頦部往前（mm，正＝往前）；預設 0，留給之後「下巴縮短後看起來後縮」時用。
     眼、鼻、嘴（口裂兩端外 ~8 mm）有保護遮罩：--jaw_width／--cheek／--zygo／--chin_width 的位移在那裡淡出到 0 → 五官形狀不變，只改輪廓。
     位移場最後做 --smooth 次拉普拉斯平滑（只平滑位移，不平滑形狀）。
  3. 位移換進 GLB：完全沿用 face_gls_apply.py 的 apply_full()／apply_mobile()（--mode raw）：
       焊接 UV 接縫、翻面檢查與局部修正（脖子切口 40 mm 鎖住）、附件（睫毛、eyeocc、淚線、頭髮、領口）跟頭皮、
       眼球整顆平移、手機版 _m 從桌機版最終位移投影、只改 POSITION／NORMAL（拓樸、UV、骨架、權重、動畫不動）、重讀驗證。
  4. 量測：修前修後各一次（同一套自動定位點）→ 下巴長（sn–me）、臉長（n–me）、臉寬（顴寬、鼻下、口裂、下巴中段、下巴寬）、
     臉長寬比（n–me ÷ 顴寬）、下臉寬比（下巴中段寬 ÷ 顴寬，越大越圓）、翻面、手機版一致性。存 json＋差異圖。

用法（在 assets/models/chars 底下；Windows 不要用 /tmp 路徑）
  # 量現在的主角（不改檔）
  python -X utf8 src/face_shape_adjust.py measure --glb 01-hero.glb
  # 產生一個候選：下巴短 5 mm、圓度 0.5 → 01-hero_fsB.glb、01-hero_fsB_m.glb、face_shape/01-hero_fsB_measure.json、_diff.png
  python -X utf8 src/face_shape_adjust.py apply --chin_len -5 --round 0.5 --suffix _fsB --label "B 下巴−5 圓0.5"
  # 只改下巴不改圓度；或單獨指定某一項（會覆蓋 --round 算出的值）
  python -X utf8 src/face_shape_adjust.py apply --chin_len -4 --suffix _try
  python -X utf8 src/face_shape_adjust.py apply --round 0.5 --cheek 0 --suffix _try2
  # 對照圖（Blender 4.2，筆電自動包 local_run.py；已有的圖不重算）＋拼圖
  python -X utf8 src/face_shape_adjust.py render  --rows _fsA,_fsB,_fsC,_fsD
  python -X utf8 src/face_shape_adjust.py compose --rows _fsA,_fsB,_fsC,_fsD --name 01-hero_face_shape
      → face_shape/01-hero_face_shape_compare.jpg（每列一版：正面／3/4／側面）、_closeup.jpg（眼鼻近拍）
  # 遊戲開場（three.js、動漫風材質）裡的臉部近拍：node＋全域 playwright，拍原主角＋各候選再拼圖
  python -X utf8 src/face_shape_adjust.py ingame  --rows _fsA,_fsB,_fsC,_fsD --name 01-hero_face_shape
      → face_shape/ingame/title_<列>.png、_q34.png、face_shape/01-hero_face_shape_ingame.jpg（--skip_shots 只拼圖）
  # 換到其他人物：--id 03-fiancee --zcut <瞳孔高度 − 260>（定位點自動找；先跑 measure 看找到的點合不合理）

參數單位與座標
  模型座標 mm：x 左右（＋＝人物左邊）、y 前、z 上（glTF 公尺 (x, y, z) → (x, −z, y)×1000）。主角瞳孔高 1597.5 mm。
  --chin_len 負值＝變短（−3～−7 mm 合理；成人 sn–me 男約 70～78 mm，主角原本 ~75）。超過 −10 mm 下唇到頦部會擠成一團，不建議。
  --round 0～1：1 時下顎每邊 +6 mm、臉頰 +3 mm、下巴每邊 +2 mm（下臉寬約 +9～12 mm），仍在一般成人變異內（下顎寬 SD 約 5～6 mm，約 2 SD）。

輸出
  <id><suffix>.glb、<id><suffix>_m.glb（跟 chars 底下其他候選一樣放在 assets/models/chars）
  face_shape/<id><suffix>_target.npz（頭頸頂點新位置，face_gls_apply 的輸入格式，可重用）
  face_shape/<id><suffix>_measure.json：params、landmarks／measures（before、after、diff）、apply（face_gls_apply 的 full／mobile／verify）
  face_shape/<id><suffix>_diff.png：①位移大小（正面）②上下位移 ③中線剖面前後 ④正面輪廓（半臉寬）前後

失敗／注意（做的時候試過的）
  - 一開始想用 face_pointdepth/model_points.json 的點（me 1476、pg 1491）：那是舊主角量的，現在的主角（半臉＋鏡像 L2）
    頦下點實測在 1465 mm → 改成每次從網格自動找，不讀舊點表。
  - 現在的主角下巴沒有明顯的頦前突（頦唇溝到頦下幾乎一直線往後退），pg／sl 用「弦的最遠點」定義（見 landmarks()），數字只當參考；
    下巴長度用 sn–me 和 sto–me 判斷，這兩個點很穩。
  - 圓度用「水平朝外推」而不是沿法線：沿法線在下顎下緣會把皮往下推（臉變長），跟要的相反。臉頰才用（平滑過的）法線。
"""
import os, sys, json, argparse
import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_gls_apply as GA                                     # noqa: E402  共用 GLB 讀寫、焊接、修翻面、附件、手機版、算圖

CH = GA.CH


def ss(x):
    """smoothstep 0～1（端點位移與斜率都是 0 → 不會有折痕）"""
    return GA.smoothstep(x)


# ---------------------------------------------------------------------------------------------
# 定位點與量測（自動，從網格切片）
# ---------------------------------------------------------------------------------------------
def slice_pts(V, T, ax, c):
    """網格跟平面（第 ax 軸 = c）的交點（每條被切到的邊一點）"""
    a = V[T][:, :, ax] - c; P = []
    for i, j in ((0, 1), (1, 2), (2, 0)):
        m = (a[:, i] * a[:, j]) < 0
        t = a[m, i] / (a[m, i] - a[m, j])
        P.append(V[T[m, i]] + t[:, None] * (V[T[m, j]] - V[T[m, i]]))
    return np.vstack(P) if P else np.zeros((0, 3))


def front_profile(V, T, y_min):
    """中線（x=0）剖面的「最前緣」→ (z, y) 陣列（z 由低到高）＋全部剖面點。
       只留「上下 ±3 mm 內沒有比它前面 1 mm 以上的點」的點（上包絡）→ 避開嘴巴裡面、鼻孔裡面、下巴底下被切到的點。
       （一開始用每 0.5 mm 一格取最前點：格子裡剛好沒有外表面的交點時會抓到嘴巴裡面 → sn、sto 錯 8 mm，改成這樣）"""
    P = slice_pts(V, T, 0, 0.0); P = P[P[:, 1] > y_min]
    P = P[np.argsort(P[:, 2])]
    z, y = P[:, 2], P[:, 1]; keep = np.zeros(len(P), bool)
    lo = np.searchsorted(z, z - 3.0); hi = np.searchsorted(z, z + 3.0, side="right")
    for k in range(len(P)):
        keep[k] = y[k] >= y[lo[k]:hi[k]].max() - 1.0
    Q = P[keep]
    _, u = np.unique(np.round(Q[:, 2], 2), return_index=True)
    Q = Q[u]
    return np.c_[Q[:, 2], Q[:, 1]], P


def landmarks(V, T, eye_z):
    """自動定位點（模型座標 mm）。V, T＝頭頸網格；eye_z＝瞳孔高度（眼球網格中心）。
       定義（中線最前緣剖面 (z, y)）：
         prn 鼻尖：瞳孔下 20～70 mm 最前點；n 鼻根：瞳孔 −10～+15 mm 最後點
         ls 上唇：鼻尖下 25～45 mm 最前點；sn 鼻下點：prn～ls 之間離弦最凹的點
         li 下唇：ls 下 4～14 mm 最前點；sto 口裂：ls～li 之間（全部剖面點、不在嘴裡）最後面的點
         me 頦下點：口裂以下、y > li−35 mm 的剖面點裡最低的（下巴最低點）
         sl 頦唇溝：li～me 之間離弦最凹；pg 頦前點：sl～me 之間離弦最凸（主角下巴後縮，sl／pg 只當參考）"""
    prof, P = front_profile(V, T, 60.0)
    Z, Y = prof[:, 0], prof[:, 1]
    def rng(lo, hi): return np.where((Z >= lo) & (Z <= hi))[0]
    i = rng(eye_z - 70, eye_z - 20); prn = i[np.argmax(Y[i])]
    i = rng(eye_z - 10, eye_z + 15); n_ = i[np.argmin(Y[i])]
    i = rng(Z[prn] - 45, Z[prn] - 25); ls = i[np.argmax(Y[i])]
    i = rng(Z[ls], Z[prn]); dd = []
    zl, yl, zp, yp = Z[ls], Y[ls], Z[prn], Y[prn]
    for k in i:                                    # 離 prn–ls 弦往後最深
        t = (Z[k] - zl) / max(zp - zl, 1e-9); dd.append((yl + t * (yp - yl)) - Y[k])
    sn = i[int(np.argmax(dd))]
    i = rng(Z[ls] - 14, Z[ls] - 4); li = i[np.argmax(Y[i])]
    # 口裂是上下唇之間 2～3 mm 的溝，上包絡會把它濾掉 → 用全部剖面點：上唇～下唇之間、比兩唇較後者再後 5 mm 以內（排除嘴巴裡面）最後面的點
    Sq = P[(P[:, 2] > Z[li]) & (P[:, 2] < Z[ls]) & (P[:, 1] > min(Y[ls], Y[li]) - 5)]
    sto_p = Sq[np.argmin(Sq[:, 1])] if len(Sq) else np.array([0, (Y[ls] + Y[li]) / 2, (Z[ls] + Z[li]) / 2])
    Q = P[(P[:, 1] > Y[li] - 35) & (P[:, 2] < Z[li])]
    me_p = Q[np.argmin(Q[:, 2])]
    me_z, me_y = float(me_p[2]), float(me_p[1])
    def deep(i0, i1, conv):
        """i0..i1（Z 由低到高的索引）離弦最凹（conv=False）或最凸（True）的點"""
        k = np.arange(min(i0, i1), max(i0, i1) + 1)
        if len(k) < 3: return k[0]
        za, ya, zb, yb = Z[k[0]], Y[k[0]], Z[k[-1]], Y[k[-1]]
        t = (Z[k] - za) / max(zb - za, 1e-9); d = Y[k] - (ya + t * (yb - ya))
        return k[int(np.argmax(d if conv else -d))]
    ime = int(np.argmin(np.abs(Z - (me_z + 1.0))))
    sl = deep(ime, li, False); pg = deep(ime, sl, True)
    pt = lambda k: [0.0, round(float(Y[k]), 2), round(float(Z[k]), 2)]
    L = dict(n=pt(n_), prn=pt(prn), sn=pt(sn), ls=pt(ls), sto=[0.0, round(float(sto_p[1]), 2), round(float(sto_p[2]), 2)], li=pt(li), sl=pt(sl), pg=pt(pg),
             me=[0.0, round(me_y, 2), round(me_z, 2)])
    return L


def width_at(V, T, z, ylo, yhi):
    """高度 z 的水平切片、前後 y∈[ylo, yhi] 的左右寬（mm）與最寬點 y（左右各自最外的點）"""
    P = slice_pts(V, T, 2, z); P = P[(P[:, 1] >= ylo) & (P[:, 1] <= yhi)]
    if len(P) < 2: return None, None, None
    iR, iL = np.argmax(P[:, 0]), np.argmin(P[:, 0])
    return float(P[iR, 0] - P[iL, 0]), float(P[iR, 1]), float(P[iR, 0])


def measure(V, T, eye_z, zref=None):
    """修前／修後同一套量測（mm）。寬度只取耳朵前面（y ≥ 瞳孔 y − 74，主角 70 mm）到鼻翼後（瞳孔 y − 20）→ 不量到耳朵、鼻子。"""
    L = landmarks(V, T, eye_z)
    yp = L["n"][1]                     # 鼻根 y 當前後基準（≈瞳孔 y＋5）
    ylo, yhi = yp - 79, yp - 25
    zs = {k: L[k][2] for k in L}
    W = {}
    best = (0, None)
    for z in np.arange(eye_z - 30, eye_z + 0.1, 1.0):                  # 顴寬：瞳孔下 0～30 mm 的最寬處
        w, y, x = width_at(V, T, z, ylo, yhi)
        if w and w > best[0]: best = (w, z)
    W["zy_顴寬"] = dict(w=round(best[0], 2), z=round(float(best[1]), 1))
    # 口裂以下：下顎下緣後面是脖子（主角 z 1473 的 y 40～80 是脖子，半寬 37～44 mm）→ 只量「該高度中線最前緣往後 45 mm（下巴 30 mm）」以內
    prof, _ = front_profile(V, T, 60.0)
    yf = lambda zz: float(np.interp(zz, prof[:, 0], prof[:, 1]))
    for key, z, yl in (("sn_鼻下", zs["sn"], ylo), ("sto_口裂", zs["sto"], ylo),
                       ("mid_下巴中段", (zs["sto"] + zs["me"]) / 2, None), ("chin_下巴（頦下點上 8 mm）", zs["me"] + 8, None)):
        if yl is None: yl = yf(z) - (45 if key.startswith("mid") else 30)
        w, y, x = width_at(V, T, z, yl, yhi + 60)
        W[key] = dict(w=round(w, 2) if w else None, z=round(float(z), 1), y_at_max=round(y, 1) if y else None)
    if zref:                                                            # 修後：也在「修前同一個高度」量一次（下巴變短後相對高度會跟著上移，混在一起看不出圓度）
        W["同高度"] = {}
        for key, z in zref.items():
            yl = ylo if key in ("sn_鼻下", "sto_口裂") else yf(z) - (45 if key.startswith("mid") else 30)
            w, y, x = width_at(V, T, z, yl, yhi + 60)
            W["同高度"][key] = dict(w=round(w, 2) if w else None, z=round(float(z), 1))
    d = lambda a, b: round(abs(L[a][2] - L[b][2]), 2)
    M = dict(sn_me_下巴長=d("sn", "me"), sto_me_口裂到頦下=d("sto", "me"), sn_sto_上唇高=d("sn", "sto"), n_me_臉長=d("n", "me"),
             n_sn_中臉高=d("n", "sn"))
    M["臉長寬比_n-me÷顴寬"] = round(M["n_me_臉長"] / W["zy_顴寬"]["w"], 4)
    M["下臉寬比_中段寬÷顴寬"] = round((W["mid_下巴中段"]["w"] or 0) / W["zy_顴寬"]["w"], 4)
    M["口裂寬比_口裂高度臉寬÷顴寬"] = round((W["sto_口裂"]["w"] or 0) / W["zy_顴寬"]["w"], 4)
    M["下唇到頦下÷上唇高"] = round(M["sto_me_口裂到頦下"] / max(M["sn_sto_上唇高"], 1e-6), 3)
    return dict(landmarks=L, widths=W, lengths=M)


def eye_center_z(ms):
    """瞳孔高度：眼球網格（節點名結尾 eyes）的平均 z（現在的主角 1585.0；舊點表 model_points.json 的 1597.5 是改臉前的）；沒有眼球就用 1585"""
    k = next((k for k in ms if k.lower().endswith("eyes")), None)
    return float(ms[k]["V"][:, 2].mean()) if k else 1585.0


def eye_centers(ms):
    """左右眼球中心（擬合球），保護遮罩用"""
    k = next((k for k in ms if k.lower().endswith("eyes")), None)
    if not k: return []
    V = ms[k]["V"]; out = []
    for s in (-1, 1):
        m = np.sign(V[:, 0]) == s
        if m.any(): out.append(GA.fit_sphere(V[m])[0])
    return out


def head_mesh(path, zcut):
    """讀 GLB → (meshes, 身體鍵, 頭頸全域索引, 頭頸三角形（全域索引）, 頭頸頂點, 頭頸三角形（區域索引）)"""
    G = GA.GLB(path); ms = G.meshes(); bk = GA.body_key(ms)
    V, T = ms[bk]["V"], ms[bk]["T"]
    hidx, Th = GA.head_index(V, T, zcut)
    li = -np.ones(len(V), int); li[hidx] = np.arange(len(hidx))
    return ms, bk, hidx, Th, V[hidx], li[Th]


# ---------------------------------------------------------------------------------------------
# 位移場
# ---------------------------------------------------------------------------------------------
def resolve(a):
    """--round 換算成各項（沒另外指定的才用 round 算）"""
    R = a.round
    out = dict(chin_len=a.chin_len, chin_proj=a.chin_proj,
               jaw_width=a.jaw_width if a.jaw_width is not None else 6.0 * R,
               cheek=a.cheek if a.cheek is not None else 3.0 * R,
               chin_width=a.chin_width if a.chin_width is not None else 2.0 * R,
               zygo=a.zygo if a.zygo is not None else 0.0 * R)
    return out


def build_field(V, T, L, eyes, eye_z, P, a, log):
    """在焊接過的頭頸網格 (V, T) 上算位移場 D（mm）。L＝landmarks()、eyes＝眼球中心、P＝resolve() 的參數。
       每一項都是「區域權重 × 量」，區域邊緣 smoothstep → 位移連續、斜率連續，不會有折痕或撕裂。"""
    x, y, z = V[:, 0], V[:, 1], V[:, 2]; ax_ = np.abs(x); sx = np.sign(x)
    D = np.zeros_like(V)
    me_z, me_y = L["me"][2], L["me"][1]; li_z = L["li"][2]; sto_z = L["sto"][2]; sn_z = L["sn"][2]
    # ---- 保護遮罩（1＝可動，0＝五官不動）：眼睛、鼻子、嘴 ----
    prot = np.ones(len(V))
    for c in eyes:                                                     # 眼球中心 22 mm 內不動、34 mm 外全動（含眼瞼、眼角）
        prot *= ss((np.linalg.norm(V - c, axis=1) - 22) / 12)
    nc = np.array([0.0, L["prn"][1] - 12, L["prn"][2] - 4])               # 鼻子（含鼻翼）
    prot *= ss((np.linalg.norm(V - nc, axis=1) - 20) / 10)
    mc = np.array([0.0, L["ls"][1] - 4, sto_z])                          # 嘴：橢球（左右 1.6 倍長，口角 ±23 mm 也在裡面）
    dm = np.sqrt((x / 1.6) ** 2 + (y - mc[1]) ** 2 + ((z - mc[2]) / 1.1) ** 2)
    prot *= ss((dm - 17) / 10)
    # ---- 1. 下巴長度：頦部整塊上下平移（＋選用往前），下唇到頦部之間的軟組織壓縮／拉長 ----
    z_top = li_z - 6.0                                   # 下唇下緣（主角 li 1502 → 1496）：這以上不動
    z_full = me_z + a.chin_full * (z_top - me_z)         # 這以下整塊跟著頦部走（0.15：頦部軟組織本身也一起變矮一點，壓縮分散在 ~26 mm 裡）
    Wz = ss((z_top - z) / max(z_top - z_full, 1e-6))
    Wx = 1 - ss((ax_ - a.chin_xin) / (a.chin_xout - a.chin_xin))
    y_thr = me_y - 45.0                                  # 下巴底面往喉嚨方向衰減：y < me−45 mm（喉嚨）不動
    Wy = ss((y - y_thr) / max((me_y - 12) - y_thr, 1e-6))
    Wc = Wz * Wx * Wy
    D[:, 2] += -P["chin_len"] * Wc
    D[:, 1] += P["chin_proj"] * Wc
    # ---- 2. 下巴寬（圓度）：頦部左右往外，中線不動 ----
    D[:, 0] += P["chin_width"] * np.clip(x / 18.0, -1, 1) * Wz * Wx * Wy * prot
    # ---- 3. 下顎寬（圓度）：下顎角／咬肌一帶水平往外 ----
    z_go = sto_z + 3.0
    w_go, y_go, x_go = width_at(V, T, z_go, L["n"][1] - 79, L["n"][1] - 25 + 60)
    Wzj = ss((z - me_z) / max(z_go - 8 - me_z, 1e-6)) * (1 - ss((z - (z_go + 10)) / 30.0))
    Wyj = ss((y - (y_go - 38)) / 25.0) * (1 - ss((y - (y_go + 22)) / 30.0))
    Wl = ss((ax_ - 12) / 30.0)
    Wj = Wzj * Wyj * Wl * prot
    D[:, 0] += sx * P["jaw_width"] * Wj
    # ---- 4. 臉頰（圓度）：顴下凹陷沿平滑法線往外 ----
    Nn = GA.vert_normals(V, T)
    A = GA.adjacency(T, len(V)); deg = np.asarray(A.sum(1)).ravel()
    for _ in range(15):                                   # 法線平滑 15 次（避免皮膚小起伏讓推出去的量忽大忽小）
        Nn = (A @ Nn + Nn) / (deg + 1)[:, None]
    Nn /= np.maximum(np.linalg.norm(Nn, axis=1, keepdims=True), 1e-9)
    zc = sn_z - 5.0
    w_c, y_c0, x_c0 = width_at(V, T, zc, L["n"][1] - 79, L["n"][1] - 25 + 60)
    xc = 0.78 * w_c / 2
    Sl = slice_pts(V, T, 2, zc); Sl = Sl[np.abs(np.abs(Sl[:, 0]) - xc) < 2.0]
    yc = float(Sl[:, 1].max()) if len(Sl) else L["n"][1] - 40
    Wk = np.zeros(len(V))
    for s in (-1, 1):
        c = np.array([s * xc, yc, zc]); r = np.linalg.norm(V - c, axis=1)
        Wk = np.maximum(Wk, 1 - ss((r - 8) / 22.0))
    Wk *= (Nn[:, 1] > -0.2) * prot
    D += P["cheek"] * Wk[:, None] * Nn
    # ---- 5. 顴骨（選用）：顴寬最寬處水平往外 ----
    if P["zygo"]:
        best = (0, None, None)
        for zz in np.arange(eye_z - 30, eye_z + 0.1, 1.0):
            w, yy, xx = width_at(V, T, zz, L["n"][1] - 79, L["n"][1] - 25)
            if w and w > best[0]: best = (w, zz, yy)
        Wz_ = np.zeros(len(V))
        for s in (-1, 1):
            c = np.array([s * best[0] / 2, best[2], best[1]]); r = np.linalg.norm(V - c, axis=1)
            Wz_ = np.maximum(Wz_, 1 - ss((r - 8) / 25.0))
        D[:, 0] += sx * P["zygo"] * Wz_ * prot
    # ---- 位移場平滑（只平滑位移；脖子切口附近鎖住）----
    lock = z < a.zcut + 40
    Ar = A.multiply(1 / np.maximum(deg, 1)[:, None]).tocsr()
    for _ in range(a.smooth):
        Dn = Ar @ D; D[~lock] = 0.5 * D[~lock] + 0.5 * Dn[~lock]
    D[lock] = 0
    log.update(regions=dict(
        chin=dict(z_top=round(z_top, 1), z_full=round(z_full, 1), x_in=a.chin_xin, x_out=a.chin_xout, y_throat=round(y_thr, 1), verts_w_gt_0_5=int((Wc > 0.5).sum())),
        gonion=dict(z=round(z_go, 1), y=round(y_go, 1), x=round(x_go, 1), width=round(w_go, 1), verts_w_gt_0_5=int((Wj > 0.5).sum())),
        cheek=dict(center=[round(xc, 1), round(yc, 1), round(zc, 1)], verts_w_gt_0_5=int((Wk > 0.5).sum())),
        protect_verts_lt_0_5=int((prot < 0.5).sum())))
    return D, dict(Wc=Wc, Wj=Wj, Wk=Wk, prot=prot)


# ---------------------------------------------------------------------------------------------
# 子指令
# ---------------------------------------------------------------------------------------------
def ga_namespace(a, npz):
    """face_gls_apply.apply_full 要的參數（--mode raw：位移直接用，只修翻面；附件／眼球／手機版照它的做法）"""
    return argparse.Namespace(zcut=a.zcut, mode="raw", ring=1, sweeps=8, maxit=60, max_ring=a.max_ring, amount=1.0, tangent=1.0,
                              smooth_disp=0, near=8.0, far=25.0, gls=npz, mobile=a.mobile)


def cmd_measure(a):
    """measure：只量，不改檔（可給多個 GLB，逗號分隔）"""
    res = {}
    for g in a.glb.split(","):
        ms, bk, hidx, Th, Vh, Tl = head_mesh(os.path.join(CH, g), a.zcut)
        res[g] = measure(Vh, Tl, eye_center_z(ms))
    print(json.dumps(res, ensure_ascii=False, indent=1))


def cmd_apply(a):
    """apply：自動定位點 → 位移場 → face_gls_apply（翻面、附件、眼球、手機版、驗證）→ 量測前後 → json＋差異圖"""
    out_dir = os.path.join(CH, a.out); os.makedirs(out_dir, exist_ok=True)
    glb = os.path.join(CH, a.glb or a.id + ".glb")
    out_glb = os.path.join(CH, a.id + a.suffix + ".glb")
    if os.path.abspath(out_glb) == os.path.abspath(glb) or a.suffix in ("", "_m"):
        sys.exit("輸出會覆蓋底 GLB，換一個 --suffix")
    ms, bk, hidx, Th, Vh, Tl = head_mesh(glb, a.zcut)
    eye_z = eye_center_z(ms)
    before = measure(Vh, Tl, eye_z)
    P = resolve(a); log = dict(params=P)
    print("參數：", json.dumps(P, ensure_ascii=False))
    print("定位點（修前）：", json.dumps(before["landmarks"], ensure_ascii=False))
    wid, Vw0 = GA.weld(Vh)
    Tw = wid[Tl]; Tw = Tw[(Tw[:, 0] != Tw[:, 1]) & (Tw[:, 1] != Tw[:, 2]) & (Tw[:, 0] != Tw[:, 2])]
    Dw, Wd = build_field(Vw0, Tw, before["landmarks"], eye_centers(ms), eye_z, P, a, log)
    fl, big, _ = GA.flips(Vw0, Vw0 + Dw, Tw)
    log["field"] = dict(moved_verts=int((np.linalg.norm(Dw, axis=1) > 0.01).sum()), max_mm=round(float(np.linalg.norm(Dw, axis=1).max()), 3),
                        flips_before_fix=int(fl.sum()), over60_before_fix=int(big.sum()))
    print("位移場：", log["field"], log["regions"])
    npz = os.path.join(out_dir, a.id + a.suffix + "_target.npz")
    np.savez_compressed(npz, V=(Vh + Dw[wid]).astype(np.float64))
    ns = ga_namespace(a, npz)
    G, ms0, newV, info, pd = GA.apply_full(glb, npz, ns)
    G.save(out_glb)
    meta = dict(tool="src/face_shape_adjust.py", id=a.id, label=a.label, base_glb=GA.git_state(glb), out_glb=os.path.relpath(out_glb, CH).replace("\\", "/"),
                argv=sys.argv[1:], field=log)
    mob = None if a.mobile == "none" else os.path.join(CH, a.mobile or a.id + "_m.glb")
    if mob and os.path.exists(mob):
        Gm, minfo = GA.apply_mobile(mob, ms0, newV, ns)
        out_m = os.path.join(CH, a.id + a.suffix + "_m.glb"); Gm.save(out_m)
        meta.update(out_glb_m=os.path.relpath(out_m, CH).replace("\\", "/"), mobile=minfo)
    meta["verify"] = GA.verify(glb, out_glb, newV)
    if mob and os.path.exists(mob):
        meta["verify_m"] = GA.verify(mob, out_m, None)
    # 量修後（重讀輸出檔，跟修前同一套方法）
    ms1, _, _, _, Vh1, Tl1 = head_mesh(out_glb, a.zcut)
    after = measure(Vh1, Tl1, eye_center_z(ms1), zref={k: v["z"] for k, v in before["widths"].items() if k != "zy_顴寬"})
    diff = dict(lengths={k: round(after["lengths"][k] - before["lengths"][k], 3) for k in before["lengths"]},
                widths={k: (round(after["widths"][k]["w"] - before["widths"][k]["w"], 2) if after["widths"][k]["w"] and before["widths"][k]["w"] else None) for k in before["widths"]},
                widths_same_z={k: (round(v["w"] - before["widths"][k]["w"], 2) if v["w"] and before["widths"][k]["w"] else None) for k, v in after["widths"]["同高度"].items()})
    if mob and os.path.exists(mob):
        msm0, _, _, _, Vm0, Tm0 = head_mesh(mob, a.zcut); msm1, _, _, _, Vm1, Tm1 = head_mesh(out_m, a.zcut)
        bm, am = measure(Vm0, Tm0, eye_center_z(msm0)), measure(Vm1, Tm1, eye_center_z(msm1))
        meta["mobile_measure"] = dict(before=bm["lengths"], after=am["lengths"],
                                      widths_diff={k: (round(am["widths"][k]["w"] - bm["widths"][k]["w"], 2) if am["widths"][k]["w"] and bm["widths"][k]["w"] else None) for k in bm["widths"]})
    meta["measure"] = dict(before=before, after=after, diff=diff)
    meta["apply"] = {k: info.get(k) for k in ("head_verts", "weld", "flips_after_fit", "fix", "vs_orig", "disp_gradient", "accessories", "degenerate_flipped_after", "roughness_deg_p50_p90_p99")}
    js = os.path.join(out_dir, a.id + a.suffix + "_measure.json")
    json.dump(meta, open(js, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=lambda x: x.tolist() if hasattr(x, "tolist") else str(x))
    plot(Vw0, Tw, Dw, before, after, os.path.join(out_dir, a.id + a.suffix + "_diff.png"), "%s%s：%s" % (a.id, a.suffix, a.label or json.dumps(P, ensure_ascii=False)))
    print("存", out_glb, js)
    summ = dict(diff=diff, flips_final=info["fix"]["flips_after"], mobile_flips=(meta.get("mobile", {}).get(bk, {}) or {}).get("flips_after"),
                verify=meta["verify"].get("only_position_normal_changed"), anim=meta["verify"].get("animations_same"), skins=meta["verify"].get("skins_same"))
    print(json.dumps(summ, ensure_ascii=False))


def plot(V, T, D, before, after, path, title):
    """差異圖：①位移大小 ②上下位移（＋＝往上）③中線剖面前後 ④正面輪廓（各高度半臉寬）前後"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt, matplotlib.tri as mtri, warnings
    matplotlib.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "Noto Sans CJK TC"] + matplotlib.rcParams["font.sans-serif"]
    matplotlib.rcParams["axes.unicode_minus"] = False; warnings.filterwarnings("ignore", message="Glyph")
    front = (GA.face_normals(V, T)[:, 1] > 0)
    tri = mtri.Triangulation(V[:, 0], V[:, 2], T[front])
    fig, ax = plt.subplots(1, 4, figsize=(20, 6.4))
    dA = np.linalg.norm(D, axis=1)
    h = ax[0].tripcolor(tri, dA, cmap="magma", vmin=0, vmax=max(1, dA.max()), shading="gouraud"); fig.colorbar(h, ax=ax[0], shrink=0.7, label="mm"); ax[0].set_title("位移大小（正面）")
    lim = max(1, np.abs(D[:, 2]).max())
    h = ax[1].tripcolor(tri, D[:, 2], cmap="RdBu_r", vmin=-lim, vmax=lim, shading="gouraud"); fig.colorbar(h, ax=ax[1], shrink=0.7, label="mm"); ax[1].set_title("上下位移（紅＝往上）")
    for x in ax[:2]:
        x.set_aspect("equal"); x.set_xlim(-90, 90); x.set_ylim(1440, 1660); x.set_xticks([]); x.set_yticks([])
    m = (np.abs(V[:, 0]) < 0.5) & (GA.vert_normals(V, T)[:, 1] > -0.3)
    o = np.argsort(V[m, 2])
    for PP, lab, c in ((V, "修前", "#888"), (V + D, "修後", "#d62728")):
        ax[2].plot(PP[m][o, 1], PP[m][o, 2], ".", ms=2, label=lab, color=c)
    for k in ("sn", "sto", "me"):
        ax[2].plot(before["landmarks"][k][1], before["landmarks"][k][2], "kx"); ax[2].plot(after["landmarks"][k][1], after["landmarks"][k][2], "r+")
        ax[2].text(after["landmarks"][k][1] + 2, after["landmarks"][k][2], k)
    ax[2].set_xlim(60, 180); ax[2].set_ylim(1440, 1630); ax[2].set_aspect("equal"); ax[2].legend(); ax[2].grid(alpha=0.3); ax[2].set_title("中線剖面（右＝前）")
    for PP, lab, c in ((V, "修前", "#888"), (V + D, "修後", "#d62728")):
        zs = np.arange(1450, 1610, 2.0); hw = []
        for zz in zs:
            Q = slice_pts(PP, T, 2, zz); Q = Q[(Q[:, 1] > 70) & (Q[:, 1] < 185)]
            hw.append(Q[:, 0].max() if len(Q) else np.nan)
        ax[3].plot(hw, zs, "-", label=lab, color=c)
    ax[3].set_aspect("equal"); ax[3].set_xlim(0, 90); ax[3].legend(); ax[3].grid(alpha=0.3); ax[3].set_title("正面輪廓（半臉寬，耳朵前）")
    fig.suptitle(title); fig.tight_layout(); fig.savefig(path, dpi=100); plt.close(fig)


def _labels(a):
    """對照圖每列的名字：讀 face_shape/<id><suffix>_measure.json 的 label（apply 時 --label 給的）"""
    for s in (a.rows or "").split(","):
        if not s: continue
        js = os.path.join(CH, a.out, a.id + s + "_measure.json")
        if os.path.exists(js):
            lab = json.load(open(js, encoding="utf-8")).get("label")
            if lab: GA.ROWLAB[s] = lab


def cmd_render(a):
    """render：交給 face_gls_apply.cmd_render（Blender 4.2、同鏡頭／燈、筆電包 local_run.py；已有的圖不重算）"""
    _labels(a)
    GA.cmd_render(argparse.Namespace(out=a.out, rows=a.rows, suffix=a.rows.split(",")[0], glb=a.glb, id=a.id, blender=a.blender, no_guard=a.no_guard))


def cmd_compose(a):
    """compose：交給 face_gls_apply.cmd_compose（列名用 --label）"""
    _labels(a)
    GA.cmd_compose(argparse.Namespace(out=a.out, rows=a.rows, suffix=a.rows.split(",")[0], glb=a.glb, id=a.id, name=a.name))


def cmd_ingame(a):
    """ingame：遊戲開場（index.html，主角是動漫風 toon 材質）裡的臉部近拍＋拼圖。
       ① 跑 tests/face-shape-title.js（node＋全域 playwright，無頭 Chrome swiftshader；每個候選約 2～4 分鐘）→ <out>/ingame/title_<列>.png、_q34.png
          （--skip_shots：已經拍好，只拼圖）
       ② 拼成 <out>/<name>_ingame.jpg：欄＝原主角＋各候選，列＝正面／3/4（裁臉部中間）"""
    import subprocess
    from PIL import Image, ImageDraw, ImageFont
    d = os.path.join(CH, a.out, "ingame"); os.makedirs(d, exist_ok=True)
    rows = [""] + [x for x in a.rows.split(",") if x]
    if not a.skip_shots:
        env = dict(os.environ)
        env["NODE_PATH"] = subprocess.run("npm root -g", shell=True, capture_output=True, text=True).stdout.strip()
        root = os.path.dirname(os.path.dirname(os.path.dirname(CH)))
        subprocess.run(["node", os.path.join(root, "tests", "face-shape-title.js"), d, ",".join(rows)], env=env, cwd=root, check=True)
    _labels(a)
    def font(n):
        """中文字型（微軟正黑體）"""
        for f in (r"C:\Windows\Fonts\msjhbd.ttc", r"C:\Windows\Fonts\msjh.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"):
            if os.path.exists(f): return ImageFont.truetype(f, n)
        return ImageFont.load_default()
    S, TOP, L = 420, 50, 90
    W = Image.new("RGB", (L + S * len(rows), TOP + S * 2), (186, 186, 188)); dr = ImageDraw.Draw(W)
    for j, r in enumerate(rows):
        lab = "原主角（現在）" if not r else GA.ROWLAB.get(r, r.lstrip("_"))
        dr.text((L + j * S + 10, 10), lab, fill=(20, 20, 20), font=font(24))
        for i, v in enumerate(("", "_q34")):
            f = os.path.join(d, "title_%s%s.png" % (r.lstrip("_") or "orig", v))
            if not os.path.exists(f): continue
            im = Image.open(f).convert("RGB"); w, h = im.size
            im = im.crop((int(w * 0.12), int(h * 0.06), int(w * 0.88), int(h * 0.82))).resize((S, S), Image.LANCZOS)
            W.paste(im, (L + j * S, TOP + i * S))
    for i, t in enumerate(("正面", "3/4")):
        dr.text((10, TOP + i * S + S // 2 - 14), t, fill=(20, 20, 20), font=font(24))
    p = os.path.join(CH, a.out, (a.name or a.id + "_face_shape") + "_ingame.jpg"); W.save(p, quality=90); print("存", p)


def main():
    """命令列入口"""
    ap = argparse.ArgumentParser(description="臉形微調工具（下巴長短、臉圓度…）")
    ap.add_argument("cmd", choices=["apply", "measure", "render", "compose", "ingame"])
    ap.add_argument("--id", default="01-hero")
    ap.add_argument("--glb", default=None, help="底 GLB（相對 assets/models/chars；預設 <id>.glb）；measure 可逗號分隔多個")
    ap.add_argument("--mobile", default=None, help="手機版底 GLB（預設 <id>_m.glb；none＝不做）")
    ap.add_argument("--suffix", default="_fs", help="輸出 <id><suffix>.glb／_m.glb")
    ap.add_argument("--label", default=None, help="對照圖列名（例 \"B 下巴−5 圓0.5\"）")
    ap.add_argument("--out", default="face_shape", help="量測／差異圖／算圖資料夾（相對 assets/models/chars）")
    ap.add_argument("--zcut", type=float, default=1337.5, help="頭頸範圍 z（mm）＞這個（主角＝瞳孔 1597.5 − 260）")
    ap.add_argument("--chin_len", type=float, default=0.0, help="下巴長度變化 mm（負＝變短：頦部 me／pg 往上）")
    ap.add_argument("--chin_proj", type=float, default=0.0, help="頦部往前 mm（正＝往前）")
    ap.add_argument("--chin_full", type=float, default=0.15, help="下巴區域從頦下點往上多少比例（到下唇下緣）是整塊平移；其餘是壓縮帶")
    ap.add_argument("--chin_xin", type=float, default=22.0, help="下巴區域左右全量範圍 |x| mm")
    ap.add_argument("--chin_xout", type=float, default=50.0, help="下巴區域左右衰減到 0 的 |x| mm（下顎角前）")
    ap.add_argument("--round", type=float, default=0.0, help="臉圓度 0～1（決定 jaw_width 6×、cheek 3×、chin_width 2×）")
    ap.add_argument("--jaw_width", type=float, default=None, help="下顎角往外，每邊 mm（覆蓋 --round）")
    ap.add_argument("--cheek", type=float, default=None, help="臉頰（顴下凹陷）沿法線往外 mm（覆蓋 --round）")
    ap.add_argument("--chin_width", type=float, default=None, help="下巴左右變寬，每邊 mm（覆蓋 --round）")
    ap.add_argument("--zygo", type=float, default=None, help="顴骨往外，每邊 mm（預設 0）")
    ap.add_argument("--smooth", type=int, default=6, help="位移場拉普拉斯平滑次數")
    ap.add_argument("--max_ring", type=int, default=6, help="修翻面範圍最多擴幾圈")
    ap.add_argument("--rows", default=None, help="render／compose：要比較的後綴（逗號分隔）")
    ap.add_argument("--name", default=None, help="compose 輸出檔名前綴")
    ap.add_argument("--blender", default=GA.BLENDER)
    ap.add_argument("--no_guard", action="store_true", help="render 不包 local_run.py（DGX 用）")
    ap.add_argument("--skip_shots", action="store_true", help="ingame：不重拍，只拼圖")
    a = ap.parse_args()
    dict(apply=cmd_apply, measure=cmd_measure, render=cmd_render, compose=cmd_compose, ingame=cmd_ingame)[a.cmd](a)


if __name__ == "__main__":
    main()
