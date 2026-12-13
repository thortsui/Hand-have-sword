# -*- coding: utf-8 -*-
"""
face_c2f_npc.py — 人物 03～22 用主角定案的臉部方法（先定位點、逐級細修＋半臉＋鏡像，停在 L2）
=====================================================================================================
2026-12-14，Claude。主角流程（face_coarse2fine.py hero --half auto --fuse 1）寫死主角的檔案（face_more_gt.hero_case／hero_head_mesh、
face_pointdepth 的 PHOTO／側面剪影）。這支「新增」的驅動程式把同一套流程換成任一人物，不改原本的工具（主角結果不受影響）：
  - 頭頸網格：<id>.glb 身體網格、瞳孔下 260 mm 以上（face_gls_apply.head_index 同一個順序 → npz 直接餵 face_gls_apply apply）。
    瞳孔＝兩顆眼球最前面的頂點（平均）。
  - 工作座標：整顆頭平移 off＝(0, 144.5−瞳孔y, 1597.5−瞳孔z)，讓臉跟主角在同一個位置 → 點深度工具寫死的投影中心 C0、
    深度格範圍、角度先驗都照用（小孩、老奶奶身高差 40 cm，不平移的話 C0 離臉很遠、BA 的共變異數算不準）。輸出 npz 再平移回原座標。
  - 模型點（model_points.json）：跟主角同名的 22 點（L1＋L2），在該人物網格上用幾何規則找（見 model_points()）：
      中線點＝正面深度格中線剖面的極值（g、nasion、prn、ls、li 跟主角 probe 的定義一樣）；sn＝鼻尖到上唇的弦下最深點；
      sto＝唇縫（深度格看穿口腔那條縫）中央；me＝下唇往下第一個「剖面往後跳 > 6 mm」（＝正面照下巴輪廓最低點），
      胖臉沒有跳就用「斜率 dY/dz ≥ 1.5」；pg／sl＝離「下唇→me／下唇→pg 弦」最前／最後；
      內外眼角＝眼球露出皮膚那個洞（深度格眼球在皮膚前）的內／外端；嘴角＝唇縫的左右端；
      鼻翼 ala＝sn＋0.3～0.7 鼻高之間「鼻翼溝」（沿 x 的凹度最大）最外側；耳屏／耳垂＝側面深度格（往 ±x 看）耳朵凸出區：最低點＝耳垂、
      耳高 40～62% 的最前緣＝耳屏。每一點都出圖（mp_front.png／mp_side.png）人工看過。精確定義：face_sketch/MEASURES.md CF6。
  - 標點（labels.json）：實作者在放大格線圖（grid 子指令）上看圖標，記在 clicks_<id>.json（[u,v] 或 [u,v,σu,σv]；
      σ 預設照主角 labels.json：fixed／midline 7.6 px、特別的照 face_pointdepth.point_defs()；被眼鏡、鬍子、頭髮遮住的點給大 σ 或不標）。
  - 相機：face_pointdepth.ba（主角 r02 同一組預設：剪影、對稱、模型先驗 abs、角度先驗 ×3），側面剪影改讀該人物 sideR 照片；
      有鬍子的人物（下巴輪廓是鬍子不是皮膚）剪影只用到鼻下點那一列。
  - 由粗到細：face_coarse2fine.run_levels（--half auto --fuse 1、先驗 4 mm、側面 σ×2＝主角 hero 子指令的參數），只跑 L1、L2。
輸出（assets/models/chars/face_coarse2fine/npc/<id>/）：head.npz、probe_base.npz（深度格）、model_points.json、labels.json、cameras.json、
      ba.json、c2f.json（每級量測）、<id>_L0／L1／L2.npz（原座標，face_gls_apply apply 的 --gls）、mp_*.png、grid_*.jpg、lab_*.jpg。

用法（在 assets/models/chars 底下；都是純 numpy／scipy，一個人物 BA＋c2f 約 4 秒，不需要 DGX；算圖才用 DGX）
  python -X utf8 src/face_c2f_npc.py prep  --id 03-fiancee                  # 頭頸網格、深度格、模型點＋圖（mp_front／mp_side 一定要看）
  python -X utf8 src/face_c2f_npc.py grid  --id 03-fiancee [--views front,q34L,q34R,side] [--zoom 1.6] [--box u0,v0,u1,v1]
                                                                             # 放大格線圖（標點用；Haar 找不到側臉時用 --box 手動框）
  （實作者看 grid_*.jpg 寫 face_coarse2fine/npc/<id>/clicks_<id>.json；格式見 cmd_labels；側面中線點 v 取 face_pointdepth.side_silhouette 的 u(v) 極值）
  python -X utf8 src/face_c2f_npc.py labels --id 03-fiancee                 # clicks → labels.json＋疊圖 lab_*.jpg（看圖修正）
  python -X utf8 src/face_c2f_npc.py solve  --id 03-fiancee [--sil 1|0|nose] [--levels 2]   # BA 相機＋c2f L1、L2 → npz＋c2f.json
  python -X utf8 src/face_c2f_npc.py apply  --id 03-fiancee                 # face_gls_apply apply（raw、max_ring 4）→ <id>_c2fh2.glb／_m.glb
  算圖（DGX）：scp <id>.glb <id>_c2fh2.glb dgx:projects/sword-chars-blender/workspace/c2fh_npc/glb/；
       ssh dgx 'cd ~/projects/sword-chars-blender && ~/projects/facemethods_run.sh docker compose run --rm -T blender bash /work/c2fh_npc/render_npc.sh <id…>'
       → 拉回 face_coarse2fine/npc/<id>/skin/；python -X utf8 src/face_gls_apply.py compose --id <id> --out face_coarse2fine/npc/<id> --rows _c2fh2 --name <id>_c2fh_final
  python -X utf8 src/face_c2f_npc.py finish --id 03-fiancee                 # 量測併進 face_coarse2fine/<id>_c2fh2_measure.json、複製 <id>_c2fh.glb、對照圖

失敗／改過的做法（2026-12-14 實測）
  - 主角的 UV／頂點對應不能拿來轉模型點：主角頭頸 6360 頂點、人物 4165～4721，UV 重合 < 1%（人物之間也不同）→ 改幾何規則。
  - ala 第一版高度 sn−1～中點＋4：04 選到鼻翼根部，BA 對齊殘差 10 mm → 限 sn＋0.3～0.7 鼻高。
  - pg／sl 第一版「區間 Y 極值」：下巴後縮的臉 pg 卡在區間頂、跟 sl 重疊 → 弦距離。
  - me 備用第一版「往下最快往後縮」：18 老奶奶選到下巴底面深處，c2f 把下巴底往前拉 23 mm → 斜率 1.5 規則（改完後各人最大位移都在耳朵：照片的耳屏／耳垂比模型低、往內 10～15 mm）。
  - face_skin_render.py 的 HIDE 用子字串比對：books09_*、swordm21_* 整隻被藏、算出空白圖 → 只比對「前綴_」後面（已改）。
"""
import os, sys, json, math
import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
SRC = os.path.dirname(os.path.abspath(__file__))
CH = os.path.dirname(SRC)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(CH)))
PH = os.path.join(ROOT, "assets", "concept", "characters-v5", "photo")
OUTR = os.path.join(CH, "face_coarse2fine", "npc")
sys.path.insert(0, SRC)
import face_pointdepth as F          # noqa: E402（唯讀使用：ba、DepthMap、raster_depth、side_silhouette）
import face_gls_apply as GA          # noqa: E402（GLB 讀取、head_index）

HERO_PUPIL = np.array([0.0, 144.52, 1597.51])      # 主角 model_points meta 的瞳孔 y、z（工作座標把人物瞳孔搬到這裡）
VIEWS = ("front", "q34L", "q34R", "side")
VFILE = dict(front="front", q34L="34L", q34R="34R", side="sideR")
L12 = ["eye_in_R", "eye_in_L", "eye_out_R", "eye_out_L", "prn", "mouth_R", "mouth_L", "me", "tragus_R", "tragus_L",
       "nasion", "g", "sn", "ala_R", "ala_L", "ls", "sto", "li", "sl", "pg", "ear_bot_R", "ear_bot_L"]


def odir(i):
    d = os.path.join(OUTR, i); os.makedirs(d, exist_ok=True); return d


def jsave(o, p):
    json.dump(o, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=lambda x: x.tolist() if hasattr(x, "tolist") else float(x))


class Grid:
    """跟 face_pointdepth.DepthMap 同介面的深度格（xs, zs, Y, zp）"""
    def __init__(self, xs, zs, Y, zp):
        self.xs, self.zs, self.Y, self.zp = xs, zs, Y, zp


# ---------------------------------------------------------------------------------------------
# 頭頸網格
# ---------------------------------------------------------------------------------------------
def load_head(i):
    """回傳 dict：V（頭頸頂點原座標 mm，face_gls_apply.head_index 順序）、T、off、zcut、pupil、eyes（眼球頂點，原座標）"""
    G = GA.GLB(os.path.join(CH, i + ".glb")); ms = G.meshes(); bk = GA.body_key(ms); m = ms[bk]
    ek = next(k for k in ms if k.lower().endswith("eyes")); E = ms[ek]["V"]; ET = ms[ek]["T"]
    fr = []
    for s in (1, -1):
        e = E[np.sign(E[:, 0]) == s]; fr.append(e[np.argmax(e[:, 1])])
    pupil = np.mean(fr, 0); pupil[0] = 0.0
    zcut = float(pupil[2] - 260.0)
    h, Th = GA.head_index(m["V"], m["T"], zcut)
    remap = -np.ones(len(m["V"]), int); remap[h] = np.arange(len(h))
    off = HERO_PUPIL - pupil; off[0] = 0.0
    return dict(V=m["V"][h], T=remap[Th], off=off, zcut=zcut, pupil=pupil, eyes=E, eyesT=ET, body=bk, n=len(h))


def depth_grid(V, T, zp):
    """正面深度格（0.5 mm，x −100～100、z 瞳孔 −150～+120），每格最前面的 Y"""
    xs = np.arange(-100.0, 100.001, 0.5); zs = np.arange(zp - 150.0, zp + 120.001, 0.5)
    g = Grid(xs, zs, np.zeros((len(zs), len(xs))), zp)
    return Grid(xs, zs, F.raster_depth(V, T, g), zp)


def side_grid(V, T, zp, sgn):
    """側面深度格（往 sgn·x 看）：橫軸 y（−150～200）、縱軸 z，值＝sgn·x 最大（最靠外）"""
    Vs = np.stack([V[:, 1], sgn * V[:, 0], V[:, 2]], 1)
    ys = np.arange(-150.0, 200.001, 0.5); zs = np.arange(zp - 150.0, zp + 120.001, 0.5)
    g = Grid(ys, zs, np.zeros((len(zs), len(ys))), zp)
    return Grid(ys, zs, F.raster_depth(Vs, T, g), zp)


def gidx(g, x, z):
    return int(round((z - g.zs[0]) / 0.5)), int(round((x - g.xs[0]) / 0.5))


def near_max(g, x, z, r=1.0):
    i, j = gidx(g, x, z); k = int(r / 0.5)
    sub = g.Y[max(i - k, 0):i + k + 1, max(j - k, 0):j + k + 1]
    return float(np.nanmax(sub)) if np.isfinite(sub).any() else float("nan")


# ---------------------------------------------------------------------------------------------
# 模型點（工作座標）
# ---------------------------------------------------------------------------------------------
def model_points(H):
    """回傳 (points dict, 除錯資訊)；座標＝工作座標（已平移）"""
    from scipy import ndimage
    V = H["V"] + H["off"]; T = H["T"]; zp = HERO_PUPIL[2]; py = HERO_PUPIL[1]
    D = depth_grid(V, T, zp)
    Ye = F.raster_depth(H["eyes"] + H["off"], H["eyesT"], Grid(D.xs, D.zs, np.zeros_like(D.Y), zp))
    xs, zs, Y = D.xs, D.zs, D.Y
    P = {}; info = {}
    X, Z = np.meshgrid(xs, zs)
    # --- 眼角：眼球露在皮膚前面的洞 ---
    vis = np.isfinite(Ye) & (~np.isfinite(Y) | (Ye > Y + 0.05)) & (np.abs(Z - zp) < 25)
    lab_, n_ = ndimage.label(vis)
    for S, sg in (("R", 1), ("L", -1)):
        best = None
        for k in range(1, n_ + 1):
            mk = lab_ == k
            if mk.sum() < 30 or np.sign(X[mk].mean()) != sg: continue
            if best is None or mk.sum() > best.sum(): best = mk
        if best is None: raise RuntimeError("找不到眼洞 " + S)
        ax = np.abs(X[best])
        for nm, sel in (("eye_in", ax <= ax.min() + 0.01), ("eye_out", ax >= ax.max() - 0.01)):
            x = float(X[best][sel].mean()); z = float(Z[best][sel].mean())
            x2 = x - sg * 0.5 if nm == "eye_in" else x + sg * 0.5        # 往洞外半格＝眼角皮膚
            y = near_max(D, x2, z, 1.5)
            P[nm + "_" + S] = dict(xyz=[x2, y, z], src="眼洞（眼球露出皮膚）%s端" % ("內" if nm == "eye_in" else "外"))
        info["eye_hole_" + S] = int(best.sum())
    zeye = np.mean([P[n]["xyz"][2] for n in ("eye_in_R", "eye_in_L", "eye_out_R", "eye_out_L")])
    # --- 中線剖面（|x| ≤ 1 最大 Y）---
    band = np.abs(xs) <= 1.0
    with np.errstate(all="ignore"):
        prof_raw = np.nanmax(Y[:, band], 1)
    # 唇縫：看穿口腔的列（比上下 ±3 mm 的最大值低 > 2.5 mm）
    pf = np.where(np.isfinite(prof_raw), prof_raw, -1e9)
    mx = ndimage.maximum_filter1d(pf, 13)
    def zrange(a, b):
        return (zs >= min(a, b)) & (zs <= max(a, b))
    # 鼻尖
    m = zrange(zeye - 70, zeye - 15) & np.isfinite(prof_raw)
    k = np.flatnonzero(m)[np.argmax(prof_raw[m])]; zprn = zs[k]
    P["prn"] = dict(xyz=[0.0, float(prof_raw[k]), float(zprn)], src="剖面 眼下 15～70 Y 最大")
    # 唇縫（mouth gap）：鼻尖下 10～50 mm、|x| < 40，Y 比沿 z ±3 mm 最大值低 2.5 mm 以上的格（含看穿 nan）
    Yf = np.where(np.isfinite(Y), Y, -1e3)
    Ymx = ndimage.maximum_filter1d(Yf, 13, axis=0)
    gap = (Ymx - Yf > 2.5) & (np.abs(X) < 40) & (Z < zprn - 10) & (Z > zprn - 55) & (Ymx > py - 40)
    lg, ng = ndimage.label(gap)
    cands = []
    for k2 in range(1, ng + 1):
        mk = lg == k2
        if (np.abs(X[mk]) < 1.0).any(): cands.append((mk.sum(), mk))
    if not cands: raise RuntimeError("找不到唇縫")
    mk = max(cands, key=lambda t: t[0])[1]
    zsto = float(Z[mk & (np.abs(X) < 1.0)].mean())
    for S, sg in (("R", 1), ("L", -1)):
        xx = X[mk] * sg; sel = xx >= xx.max() - 0.01
        x = float(X[mk][sel].mean()); z = float(Z[mk][sel].mean())
        P["mouth_" + S] = dict(xyz=[x, near_max(D, x, z, 1.0), z], src="唇縫外端")
    info["mouth_gap_px"] = int(mk.sum())
    # 剖面補洞（唇縫列用 ±3 mm 最大值，＝側面剪影看到的外形）
    prof = np.where(np.abs(zs - zsto) < 3.0, ndimage.maximum_filter1d(pf, 13), pf)
    prof = np.where(prof < -1e8, np.nan, prof)
    yup = float(np.nanmax(prof_raw[zrange(zsto + 0.5, zsto + 3)])); ydn = float(np.nanmax(prof_raw[zrange(zsto - 3, zsto - 0.5)]))
    P["sto"] = dict(xyz=[0.0, min(yup, ydn) - 1.0, zsto], src="唇縫中央（上下唇較後者 −1 mm）")
    def argext(a, b, f, raw=False):
        # raw＝用沒補洞的剖面、避開唇縫 ±1.5 mm（找上下唇最前點時不能用補洞後的值）
        m = zrange(a, b) & np.isfinite(prof) & ((np.abs(zs - zsto) > 1.5) | (not raw))
        j = np.flatnonzero(m); k = j[f(prof[m])]; return float(zs[k]), float(prof[k])
    z, y = argext(zsto + 0.5, zsto + 15, np.argmax, True); P["ls"] = dict(xyz=[0.0, y, z], src="剖面 唇縫上 15 mm 內 Y 最大")
    zls = z
    # sn：鼻尖到上唇 ls 的弦下最深
    m = zrange(zls, zprn) & np.isfinite(prof); j = np.flatnonzero(m)
    yc = np.interp(zs[j], [zls, zprn], [P["ls"]["xyz"][1], P["prn"]["xyz"][1]])
    k = j[np.argmax(yc - prof[j])]
    P["sn"] = dict(xyz=[0.0, float(prof[k]), float(zs[k])], src="剖面 鼻尖～上唇弦下最深")
    z, y = argext(zsto - 15, zsto - 0.5, np.argmax, True); P["li"] = dict(xyz=[0.0, y, z], src="剖面 唇縫下 15 mm 內 Y 最大")
    # me：下唇往下第一個「深度往後跳 > 6 mm」（正面看是下巴輪廓最低點，下面是脖子）
    zli, yli = P["li"]["xyz"][2], P["li"]["xyz"][1]; me = None
    j = np.flatnonzero(zrange(zli - 70, zli - 5))[::-1]
    for a in j:
        if a - 2 < 0: break
        if not np.isfinite(prof[a]): continue
        nxt = prof[a - 2] if np.isfinite(prof[a - 2]) else -1e3
        if prof[a] - nxt > 6.0:
            me = (float(zs[a]), float(prof[a])); break
    src_me = "剖面 下唇往下第一個往後跳 > 6 mm（正面下巴輪廓最低點）"
    if me is None:
        # 胖臉／雙下巴：下巴到脖子沒有深度跳 → 從下唇下 12 mm 往下，第一個「剖面斜率 dY/dz ≥ 1.5」（下巴前面轉成下巴底面，約 56°）。
        #   第一版用「往下最快往後縮」：18 老奶奶選到下巴底面深處（比 pg 後 25 mm），照片的下巴底在前面 → me 被往前拉 23 mm（2026-12-14 改）
        dy = np.gradient(ndimage.gaussian_filter1d(np.where(np.isfinite(prof), prof, np.nanmin(prof)), 2.0), 0.5)
        j = np.flatnonzero(zrange(zli - 70, zli - 12) & np.isfinite(prof))[::-1]
        hit = [a for a in j if dy[a] >= 1.5]
        k = hit[0] if hit else j[np.argmax(dy[j])]
        me = (float(zs[k]), float(prof[k])); src_me = "剖面 下唇下 12 mm 往下第一個斜率 dY/dz ≥ 1.5（沒有下巴→脖子的深度跳）"
        info["me_fallback"] = True
    P["me"] = dict(xyz=[0.0, me[1], me[0]], src=src_me)
    # pg：me 上 1 mm～下唇下 4 mm 之間，離「下唇→me 弦」最前的點；sl：pg～下唇之間，離「下唇→pg 弦」最後（最凹）的點。
    #   試過：(1) 區間內 Y 最大／最小 → 下巴後縮、沒有凸起的臉（04、18）pg 卡在區間頂端、跟 sl 重疊；
    #   (2) 弦距離＋舊 me（下巴底面深處）→ 04 pg 被拉到下巴底。me 改成斜率 1.5 規則後用弦距離（2026-12-14 定案）。
    m = zrange(me[0] + 1, zli - 4) & np.isfinite(prof); j = np.flatnonzero(m)
    k = j[np.argmax(prof[j] - np.interp(zs[j], [me[0], zli], [me[1], yli]))]
    P["pg"] = dict(xyz=[0.0, float(prof[k]), float(zs[k])], src="剖面 下唇～me 弦前最遠")
    m = zrange(zs[k] + 0.5, zli - 0.5) & np.isfinite(prof); j = np.flatnonzero(m)
    k2 = j[np.argmax(np.interp(zs[j], [zs[k], zli], [prof[k], yli]) - prof[j])]
    P["sl"] = dict(xyz=[0.0, float(prof[k2]), float(zs[k2])], src="剖面 下唇～pg 弦後最深（頦唇溝）")
    # g、nasion
    z, y = argext(zp + 5, zp + 25, np.argmax); P["g"] = dict(xyz=[0.0, y, z], src="剖面 瞳孔上 5～25 Y 最大（主角規則）")
    z, y = argext(zeye - 8, P["g"]["xyz"][2], np.argmin); P["nasion"] = dict(xyz=[0.0, y, z], src="剖面 眼角高度 −8～眉間 Y 最小")
    # ala：sn～prn 高度，沿 x 鼻翼溝（Y 對 x 二次微分最大＝最凹）最外側
    zsn = P["sn"]["xyz"][2]
    Ys = ndimage.gaussian_filter(np.where(np.isfinite(Y), Y, np.nanmin(Y)), 1.0)
    d2 = (np.roll(Ys, -2, 1) - 2 * Ys + np.roll(Ys, 2, 1)) / 1.0
    for S, sg in (("R", 1), ("L", -1)):
        best = None
        # 高度限 sn＋0.3Δ～sn＋0.7Δ（Δ＝鼻尖−鼻下高度差；主角 0.45、03 0.54）：第一版 sn−1～中點＋4 在 04 選到鼻翼根部（照片標的是鼻翼最寬處），BA 殘差 10 mm
        for z in np.arange(zsn + 0.3 * (zprn - zsn), zsn + 0.7 * (zprn - zsn) + 0.01, 0.5):
            i = int(round((z - zs[0]) / 0.5))
            jj = np.flatnonzero((sg * xs >= 8) & (sg * xs <= 32))
            k = jj[np.argmax(d2[i, jj])]
            if best is None or sg * xs[k] > sg * best[0]: best = (float(xs[k]), float(z))
        x, z = best
        P["ala_" + S] = dict(xyz=[x, near_max(D, x, z, 0.5), z], src="鼻翼溝（沿 x 最凹）sn＋0.3～0.7 鼻高 間最外側")
    # 耳朵：側面深度格，凸出量＝外側值 − 大範圍中位數背景
    for S, sg in (("R", 1), ("L", -1)):
        Sg = side_grid(V, T, zp, sg)
        A = np.where(np.isfinite(Sg.Y), Sg.Y, np.nan)
        Af = np.where(np.isfinite(A), A, np.nanmedian(A))
        bgd = ndimage.median_filter(Af, size=61)
        YY, ZZ = np.meshgrid(Sg.xs, Sg.zs)
        ear = (A - bgd > 2.5) & (YY > py - 140) & (YY < py - 40) & (ZZ > zp - 75) & (ZZ < zp + 35)
        le, ne = ndimage.label(ear)
        if ne == 0: raise RuntimeError("找不到耳朵 " + S)
        k = np.argmax(ndimage.sum(ear, le, range(1, ne + 1))) + 1
        mk = ndimage.binary_closing(le == k, iterations=2)
        zb = ZZ[mk].min(); sel = mk & (ZZ <= zb + 1.0)
        yb = float(YY[sel].mean())
        xb = sg * float(np.nanmax(A[sel]))
        P["ear_bot_" + S] = dict(xyz=[xb, yb, float(zb)], src="側面深度格耳朵凸出區最低點")
        zt = ZZ[mk].max(); Hh = zt - zb
        # 耳屏凸出很少（< 2.5 mm）→ 用比較低的門檻 1.0 mm、跟耳朵區連通（膨脹 6 mm 內）的區域找最前緣
        lo = (A - bgd > 1.0) & ndimage.binary_dilation(mk, iterations=12)
        ll, nl = ndimage.label(lo); kk = ll[mk].max() if nl else 0
        mk2 = (ll == kk) if kk else mk
        sel = mk2 & (ZZ >= zb + 0.40 * Hh) & (ZZ <= zb + 0.62 * Hh)
        yt = YY[sel].max(); sel2 = sel & (YY >= yt - 0.6)
        zt2 = float(ZZ[sel2].mean())
        i, j = gidx(Sg, yt, zt2)
        xt = sg * float(np.nanmax(A[max(i - 2, 0):i + 3, max(j - 2, 0):j + 3]))
        P["tragus_" + S] = dict(xyz=[xt, float(yt), zt2], src="側面深度格耳朵凸出區 高 40～62% 最前緣")
        info["ear_" + S] = dict(px=int(mk.sum()), z=[float(zb), float(zt)], y=[float(YY[mk].min()), float(YY[mk].max())])
        info["side_" + S] = Sg
    info["D"] = D; info["Ye"] = Ye; info["gap"] = mk if False else None
    return P, info


def fig_points(P, info, path_f, path_s, title):
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    plt.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "Noto Sans CJK JP", "DejaVu Sans"]
    D = info["D"]; zp = D.zp
    def shade(Y, xs, zs):
        gy, gx = np.gradient(np.nan_to_num(Y, nan=np.nanmin(Y)), 0.5)
        return np.clip(0.5 + 0.5 * (-gx * 0.5 + gy * 0.7) / np.sqrt(1 + gx ** 2 + gy ** 2), 0, 1)
    fig, ax = plt.subplots(1, 2, figsize=(15, 9))
    ax[0].imshow(shade(D.Y, D.xs, D.zs), origin="lower", cmap="gray", extent=[D.xs[0], D.xs[-1], D.zs[0], D.zs[-1]])
    for n, p in P.items():
        x, y, z = p["xyz"]; ax[0].plot(x, z, "r+", ms=10); ax[0].text(x + 1, z + 1, n, color="y", fontsize=8)
    ax[0].set_xlim(-85, 85); ax[0].set_ylim(zp - 130, zp + 45); ax[0].set_title(title + " 正面深度")
    band = np.abs(D.xs) <= 1.0
    with np.errstate(all="ignore"): pr = np.nanmax(D.Y[:, band], 1)
    ax[1].plot(pr, D.zs, "k-")
    for n, p in P.items():
        if abs(p["xyz"][0]) < 0.5:
            ax[1].plot(p["xyz"][1], p["xyz"][2], "ro"); ax[1].text(p["xyz"][1] + 1, p["xyz"][2], n, fontsize=8)
    ax[1].set_ylim(zp - 130, zp + 45); ax[1].set_xlim(80, 190); ax[1].set_aspect("equal"); ax[1].grid(alpha=.3); ax[1].set_title("中線剖面")
    plt.tight_layout(); plt.savefig(path_f, dpi=65); plt.close()
    fig, ax = plt.subplots(1, 2, figsize=(15, 7))
    for a, S in zip(ax, ("R", "L")):
        Sg = info["side_" + S]
        a.imshow(shade(Sg.Y, Sg.xs, Sg.zs), origin="lower", cmap="gray", extent=[Sg.xs[0], Sg.xs[-1], Sg.zs[0], Sg.zs[-1]])
        for n in ("tragus_" + S, "ear_bot_" + S, "eye_out_" + S, "mouth_" + S, "ala_" + S):
            x, y, z = P[n]["xyz"]; a.plot(y, z, "r+", ms=12); a.text(y + 1, z + 1, n, color="y", fontsize=9)
        a.set_xlim(HERO_PUPIL[1] - 150, HERO_PUPIL[1] + 40); a.set_ylim(zp - 110, zp + 50); a.set_title("側面 " + S + "（往 %sx 看）" % ("+" if S == "R" else "−"))
    plt.tight_layout(); plt.savefig(path_s, dpi=65); plt.close()


def cmd_prep(A):
    i = A["id"]; d = odir(i)
    H = load_head(i)
    P, info = model_points(H)
    D = info["D"]
    np.savez_compressed(os.path.join(d, "head.npz"), V=H["V"].astype(np.float64), T=H["T"].astype(np.int32), off=H["off"], zcut=H["zcut"], pupil=H["pupil"])
    np.savez_compressed(os.path.join(d, "probe_base.npz"), xs=D.xs, zs=D.zs, Y=D.Y, NY=np.ones_like(D.Y), zp=D.zp)
    meta = dict(defs="npc-geom", id=i, pupil_y=float(HERO_PUPIL[1]), pupil_z=float(HERO_PUPIL[2]), off_mm=H["off"].tolist(), zcut_orig=H["zcut"],
                head_verts=H["n"], note="工作座標＝原座標＋off（瞳孔搬到主角位置）；定義見 face_c2f_npc.model_points()",
                info={k: v for k, v in info.items() if k not in ("D", "Ye", "gap") and not k.startswith("side_")})
    jsave(dict(meta=meta, points=P), os.path.join(d, "model_points.json"))
    fig_points(P, info, os.path.join(d, "mp_front.png"), os.path.join(d, "mp_side.png"), i)
    print(i, "頭頸頂點", H["n"], "zcut", round(H["zcut"], 1), "off", np.round(H["off"], 1).tolist())
    for n in L12:
        print("  %-10s %s  %s" % (n, np.round(P[n]["xyz"], 1).tolist(), P[n]["src"]))


# ---------------------------------------------------------------------------------------------
# 標點：放大格線圖、clicks → labels.json、疊圖
# ---------------------------------------------------------------------------------------------
def photo(i, v):
    return os.path.join(PH, "%s-photo-%s.jpg" % (i, VFILE[v]))


def font(n):
    from PIL import ImageFont
    for f in (r"C:\Windows\Fonts\msjh.ttc", "arial.ttf"):
        try: return ImageFont.truetype(f, n)
        except OSError: pass
    return ImageFont.load_default()


def face_box(i, v):
    """OpenCV 內建 Haar 臉偵測找臉框（側面用 profile），回傳裁切框 (u0,v0,u1,v1)；找不到就用中央。只當裁切範圍，不當標點。"""
    import cv2
    im = cv2.imread(photo(i, v)); g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    casc = cv2.CascadeClassifier(cv2.data.haarcascades + ("haarcascade_profileface.xml" if v == "side" else "haarcascade_frontalface_default.xml"))
    gg = g if v == "side" else g
    f = casc.detectMultiScale(gg, 1.1, 5, minSize=(200, 200))
    if v == "side" and len(f) == 0:
        f = casc.detectMultiScale(cv2.flip(g, 1), 1.1, 4, minSize=(200, 200))
        f = [(1408 - x - w, y, w, h) for x, y, w, h in f]
    if len(f) == 0: return (300, 250, 1100, 1250)
    x, y, w, h = max(f, key=lambda r: r[2] * r[3])
    if v == "side":
        return (int(x - 0.9 * w), int(y - 0.15 * h), int(x + 1.15 * w), int(y + 1.25 * h))
    return (int(x - 0.25 * w), int(y - 0.05 * h), int(x + 1.25 * w), int(y + 1.25 * h))


def cmd_grid(A):
    """放大格線圖：裁臉、放大 --zoom 倍，每 10 px 細線、50 px 粗線＋座標（原圖 px）。可用 --box u0,v0,u1,v1 指定範圍、--tag 加檔名。"""
    from PIL import Image, ImageDraw
    i = A["id"]; d = odir(i); z0 = A.get("zoom")
    for v in A.get("views", ",".join(VIEWS)).split(","):
        box = tuple(int(x) for x in A["box"].split(",")) if "box" in A else face_box(i, v)
        box = (max(box[0], 0), max(box[1], 0), min(box[2], 1408), min(box[3], 1408))
        im = Image.open(photo(i, v)).convert("RGB").crop(box)
        z = float(z0) if z0 else min(1.6, 1350.0 / (box[2] - box[0]))     # 預設放大到寬約 1350 px
        W, Hh = im.size; im = im.resize((int(W * z), int(Hh * z)), Image.LANCZOS)
        dr = ImageDraw.Draw(im, "RGBA"); ft = font(13)
        for u in range((box[0] // 10 + 1) * 10, box[2], 10):
            X = (u - box[0]) * z; strong = u % 50 == 0
            dr.line([(X, 0), (X, im.size[1])], fill=(0, 255, 255, 110 if strong else 40), width=1)
            if u % 50 == 0:
                dr.text((X + 2, 2), str(u), fill=(255, 255, 0, 255), font=ft); dr.text((X + 2, im.size[1] - 16), str(u), fill=(255, 255, 0, 255), font=ft)
        for vv in range((box[1] // 10 + 1) * 10, box[3], 10):
            Y = (vv - box[1]) * z; strong = vv % 50 == 0
            dr.line([(0, Y), (im.size[0], Y)], fill=(0, 255, 255, 110 if strong else 40), width=1)
            if vv % 50 == 0:
                dr.text((2, Y + 1), str(vv), fill=(255, 255, 0, 255), font=ft); dr.text((im.size[0] - 34, Y + 1), str(vv), fill=(255, 255, 0, 255), font=ft)
        p = os.path.join(d, "grid_%s%s.jpg" % (v, A.get("tag", ""))); im.save(p, quality=88); print(p, box)


# 每個視角要標的點（跟主角 labels.json 同一套：rules 取自 face_pointdepth.point_defs()）
def defs():
    return F.point_defs()


def cmd_labels(A):
    """clicks_<id>.json → labels.json（格式＝主角 labels.json）＋疊圖 lab_<view>.jpg
       clicks 格式：{"note": "...", "views": {view: {點名: [u,v] | [u,v,σu,σv] | null}}, "sil": "1|0|nose",
                     "disp": {view: [u0, v0, z]}（選用：該視角的點寫的是格線圖顯示座標，自動換回原圖 px）}
       點名用 labels 的點名（eye_in_R、prn、tragus_R…）；側面也用完整點名（eye_out_R、tragus_R…）。
       σ 沒給＝照 point_defs 的規則（主角同一套：fixed／midline 7.6、側面中線 σu＝1e4 只用 v…）。"""
    from PIL import Image, ImageDraw
    i = A["id"]; d = odir(i)
    C = json.load(open(os.path.join(d, "clicks_%s.json" % i), encoding="utf-8"))
    D = defs(); sclick = 7.6; pts = {}
    for n, df in D.items():
        if n not in L12: continue
        obs = {}
        for v in VIEWS:
            c = C["views"].get(v, {}).get(n)
            if c is None or v not in df["rules"]:
                obs[v] = None; continue
            _, su, sv = df["rules"][v]
            base = sclick if df["type"] in ("fixed", "midline") else (12.0 if df["type"] == "contour" else 15.0)
            su = su if su is not None else base; sv = sv if sv is not None else base
            if len(c) >= 4: su, sv = c[2], c[3]
            uu, vv_ = float(c[0]), float(c[1])
            if v in C.get("disp", {}):
                # 這個視角的點是「格線圖上的顯示座標」：原圖 = 裁切起點 + 顯示 / 放大倍率（disp[v] = [u0, v0, z]，grid 子指令印的框）
                u0, v0, z = C["disp"][v]; uu, vv_ = u0 + uu / z, v0 + vv_ / z
            obs[v] = [round(uu, 1), round(vv_, 1), float(su), float(sv)]
        pts[n] = dict(type=df["type"], measures=df["measures"], region=df["region"], side=df["side"], mirror=df["mirror"], probe=df["probe"], obs=obs)
    lab = {"_說明": "人物 %s 的標點（face_c2f_npc labels 由 clicks_%s.json 轉出；實作者看放大格線圖標）。obs[視角]＝[u,v,σu,σv]（1408 原圖 px）；σ≥1e4＝不用。" % (i, i),
           "size": 1408, "sigma_click": sclick, "photos": {v: os.path.relpath(photo(i, v), ROOT).replace("\\", "/") for v in VIEWS},
           "note": C.get("note", ""), "points": pts}
    jsave(lab, os.path.join(d, "labels.json"))
    # 疊圖：每個視角裁「標點外框＋60 px」、放大到寬 ~1100 px，畫小十字＋σ 圓＋點名（看圖確認用）
    for v in VIEWS:
        uv = np.array([p["obs"][v][:2] for p in pts.values() if p["obs"][v] is not None])
        if not len(uv): continue
        b = [int(max(uv[:, 0].min() - 60, 0)), int(max(uv[:, 1].min() - 60, 0)), int(min(uv[:, 0].max() + 60, 1408)), int(min(uv[:, 1].max() + 60, 1408))]
        z = 1100.0 / (b[2] - b[0])
        im = Image.open(photo(i, v)).convert("RGB").crop(b); im = im.resize((int(im.size[0] * z), int(im.size[1] * z)), Image.LANCZOS)
        dr = ImageDraw.Draw(im); ft = font(15)
        for n, p in pts.items():
            o = p["obs"][v]
            if o is None: continue
            u, vv = (o[0] - b[0]) * z, (o[1] - b[1]) * z; su = min(o[2], 60) * z; sv = min(o[3], 60) * z
            col = (255, 40, 40) if o[2] < 1e3 else (255, 160, 0)
            dr.line([(u - 5, vv), (u + 5, vv)], fill=col, width=1); dr.line([(u, vv - 5), (u, vv + 5)], fill=col, width=1)
            if o[2] < 1e3: dr.ellipse([u - su, vv - sv, u + su, vv + sv], outline=(255, 255, 0))
            dr.text((u + 6, vv - 17), n, fill=(255, 255, 255), font=ft)
        im.save(os.path.join(d, "lab_%s.jpg" % v), quality=85)
    nob = {v: sum(1 for p in pts.values() if p["obs"][v] is not None) for v in VIEWS}
    print("labels.json", nob)


# ---------------------------------------------------------------------------------------------
# 相機（BA）＋由粗到細
# ---------------------------------------------------------------------------------------------
def load_case(i, sil="1"):
    from PIL import Image
    d = odir(i)
    lab = json.load(open(os.path.join(d, "labels.json"), encoding="utf-8"))
    mp = json.load(open(os.path.join(d, "model_points.json"), encoding="utf-8"))
    dm = F.DepthMap(os.path.join(d, "probe_base.npz"))
    imgs = {v: np.asarray(Image.open(photo(i, v)).convert("RGB")).astype(float) for v in VIEWS}
    # 側面剪影改讀該人物的 sideR 照片（face_pointdepth.side_silhouette 讀模組全域 PH／PHOTO）
    F.PH = PH; F.PHOTO = {v: os.path.basename(photo(i, v)) for v in VIEWS}; F._SIL.clear()
    so = lab["points"]
    vs_ = [p["obs"]["side"][1] for p in so.values() if p["obs"].get("side")]
    v0, v1 = int(min(vs_) - 60), int(max(vs_) + 40)
    eyev = so["eye_out_R"]["obs"]["side"][1] if so["eye_out_R"]["obs"].get("side") else v0 + 100
    vs, us, fl = F.side_silhouette(v0=max(v0, 0), v1=min(v1, 1400), hair_vmax=int(eyev))
    if sil == "nose":
        # 有鬍子：鼻下點以下的剪影是鬍子 → 不當約束
        vsn = so["sn"]["obs"]["side"][1] if so["sn"]["obs"].get("side") else eyev + 150
        fl = fl | (vs > vsn + 4)
    # clicks 的 sil_bad：[[v0, v1], …] 這些列的剪影不是皮膚（眼鏡鏡片、髮夾…）→ 不當約束
    cp = os.path.join(d, "clicks_%s.json" % i)
    if os.path.exists(cp):
        for a, b in json.load(open(cp, encoding="utf-8")).get("sil_bad", []):
            fl = fl | ((vs >= a) & (vs <= b))
    F._SIL["side"] = (vs, us, fl)
    return dict(h=i, imgs=imgs, lab=lab, mp=mp, dm=dm, bg=None)


def cmd_solve(A):
    import face_coarse2fine as C2
    i = A["id"]; d = odir(i); sil = A.get("sil", "1")
    case = load_case(i, sil)
    lab, mp, dm = case["lab"], case["mp"], case["dm"]
    F.PERSP_F = None
    cams0 = F.audit_cams(lab, mp)
    full = F.ba(lab, mp, list(VIEWS), cams0, dict(dm=dm, sil=sil != "0", sym=True))
    cams = full["cams"]
    cj = {v: F.cam_json(c) for v, c in cams.items()}
    jsave(cj, os.path.join(d, "cameras.json"))
    rep = dict(views=full["views"], s2=full["s2"], flipped=full["flipped"], gauge=full["gauge"], n_obs=full["n_obs"],
               cams={v: dict(yaw=cj[v]["yaw"], pitch=cj[v]["pitch"], roll=cj[v]["roll"], s=cj[v]["s_px_per_mm"]) for v in cj},
               resid_mm={v: round(float(np.sqrt(np.mean([r["e_mm"] ** 2 for r in full["resid"] if r["view"] == v]))), 2) for v in cj},
               worst=sorted([(r["view"], r["name"], round(r["e_mm"], 2)) for r in full["resid"]], key=lambda t: -t[2])[:8], sil=sil)
    jsave(rep, os.path.join(d, "ba.json"))
    print("BA", json.dumps(rep, ensure_ascii=False))
    case["cams"] = cams
    # 由粗到細：主角 hero 子指令同一組（半臉 auto、鏡射合併、先驗 4、側面 σ×2、L3 不跑）
    nlev = int(A.get("levels", 2))
    P = C2.params(dict(half="auto", fuse="1", prior="4", side_sig=A.get("side_sig", "2"), l3="0", only=str(nlev)))
    H = np.load(os.path.join(d, "head.npz"))
    off = H["off"]; V0 = H["V"] + off; T = H["T"]
    res = C2.run_levels(case, V0, T, P, gt=False)
    out = []
    for lv, V, m in res:
        np.savez_compressed(os.path.join(d, "%s_%s.npz" % (i, lv)), V=(V - off).astype(np.float64), T=T.astype(np.int32))
        out.append(m)
    jsave(dict(id=i, levels=out, ba=rep, params={k: v for k, v in P.items() if k != "levels"}, off=off, zcut=float(H["zcut"])),
          os.path.join(d, "c2f.json"))
    for m in out:
        print(m["level"], "點重投影 全部 %.2f（用過 %.2f／沒用 %.2f）翻面 %d 位移最大 %.1f" % (m["reproj_all"], m["reproj_used"], m["reproj_holdout"], m["flips"], m["disp_max"]))


def cmd_apply(A):
    """呼叫 face_gls_apply apply（--mode raw --max_ring 4 --maxit 100，同主角 c2f），zcut 用 head.npz 的（該人物瞳孔 −260 mm）"""
    import subprocess
    i = A["id"]; d = odir(i); H = np.load(os.path.join(d, "head.npz"))
    cmd = [sys.executable, "-X", "utf8", os.path.join(SRC, "face_gls_apply.py"), "apply", "--id", i,
           "--gls", os.path.relpath(os.path.join(d, "%s_L%s.npz" % (i, A.get("level", "2"))), CH), "--mode", "raw", "--max_ring", "4",
           "--maxit", "100", "--suffix", "_c2fh2", "--out", "face_coarse2fine", "--zcut", "%.4f" % float(H["zcut"])]
    r = subprocess.run(cmd, cwd=CH, capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("\n".join(l for l in r.stdout.splitlines() if not l.startswith("{"))[-1500:]); print(r.stderr[-800:] if r.returncode else "")
    if r.returncode: sys.exit(r.returncode)


def cmd_finish(A):
    """量測整合＋輸出：
       face_coarse2fine/<id>_c2fh2_measure.json（face_gls_apply 的 GLB 量測）加上 c2f（每級點重投影、BA、標點數），
       <id>_c2fh2.glb／_m.glb 複製成 <id>_c2fh.glb／_c2fh_m.glb（原檔 <id>.glb 不動），對照圖複製到 face_coarse2fine/。"""
    import shutil
    i = A["id"]; d = odir(i)
    mj = os.path.join(CH, "face_coarse2fine", "%s_c2fh2_measure.json" % i)
    M = json.load(open(mj, encoding="utf-8")); C = json.load(open(os.path.join(d, "c2f.json"), encoding="utf-8"))
    lab = json.load(open(os.path.join(d, "labels.json"), encoding="utf-8"))
    mob = M.get("mobile", {}).get(M["full"]["body_node"], {})
    summ = dict(reproj_all_mm={m["level"]: m["reproj_all"] for m in C["levels"]},
                reproj_used_holdout_mm={m["level"]: [m["reproj_used"], m["reproj_holdout"]] for m in C["levels"]},
                sil_side_rms_mm={m["level"]: m["sil_side_rms"] for m in C["levels"]},
                flips_c2f={m["level"]: m["flips"] for m in C["levels"]},
                flips_glb_before_fix=M["full"]["fix"]["flips_before"], flips_glb_after_fix=M["full"]["fix"]["flips_after"],
                flips_mobile_after_fix=mob.get("flips_after"), disp_abs_p90_mm=M["full"]["vs_orig"]["abs_p90_mm"], disp_abs_max_mm=M["full"]["vs_orig"]["abs_max_mm"],
                half=C["levels"][0].get("half"), sym_tilt_deg=C["levels"][0].get("sym_plane", {}).get("tilt_deg"),
                ba_resid_mm=C["ba"]["resid_mm"], ba_cams=C["ba"]["cams"], ba_gauge_rms_mm=round(C["ba"]["gauge"]["rms"], 2), ba_sil=C["ba"]["sil"],
                n_obs={v: sum(1 for p in lab["points"].values() if p["obs"][v] is not None) for v in VIEWS}, label_note=lab.get("note", ""))
    M["c2f_npc"] = dict(tool="src/face_c2f_npc.py", summary=summ, levels=C["levels"], params=C["params"], off_mm=C["off"], zcut=C["zcut"],
                        labels=os.path.relpath(os.path.join(d, "labels.json"), CH).replace("\\", "/"),
                        model_points=os.path.relpath(os.path.join(d, "model_points.json"), CH).replace("\\", "/"))
    jsave(M, mj)
    for s in ("", "_m"):
        src = os.path.join(CH, "%s_c2fh2%s.glb" % (i, s))
        if os.path.exists(src): shutil.copyfile(src, os.path.join(CH, "%s_c2fh%s.glb" % (i, s)))
    for k in ("compare", "closeup"):
        p = os.path.join(d, "%s_c2fh_final_%s.jpg" % (i, k))
        if os.path.exists(p): shutil.copyfile(p, os.path.join(CH, "face_coarse2fine", os.path.basename(p)))
    print(i, json.dumps({k: summ[k] for k in ("reproj_all_mm", "flips_glb_after_fix", "flips_mobile_after_fix", "disp_abs_max_mm", "half")}, ensure_ascii=False))


if __name__ == "__main__":
    a = sys.argv[1:]; mode = a[0]; A = {a[k][2:]: a[k + 1] for k in range(1, len(a) - 1, 2)}
    dict(prep=cmd_prep, grid=cmd_grid, labels=cmd_labels, solve=cmd_solve, apply=cmd_apply, finish=cmd_finish)[mode](A)
