# -*- coding: utf-8 -*-
"""
face_coarse2fine.py — 由粗到細的定位點建模：先用少數定位點出大形，再逐級加點細修（實驗＋工具）
=====================================================================================================
2026-12-13，Claude。使用者原話：「嘗試改成 先從幾個定位點出一個臉部模型 再慢慢細修，把它修到越來越像要的人的樣子」。
跟 face-sketch-modeling（打草稿建模法）同一個精神：由大到小、每一級只准動該級負責的部位、每一級都量。

做什麼
  底頭（不動拓樸／UV／骨架）：標準答案驗證＝ICT 中性頭 m00；主角＝正式主角頭頸網格（工作區 01-hero.glb，跟 GLS 同一個底，6360 頂點）。
  每一級：
    1. 這一級的定位點 → 在四張照片上的標點（點深度工具 labels.json）＋解好的相機（BA，gauge 對齊到模型）
       → 加權最小平方三角測量（每個觀測有自己的 σ；加「模型位置」先驗 σ 8 mm；中線點加 x＝0 先驗 σ 1 mm）
       → 每點一個 3D 目標＋3×3 共變異數（不確定度）。主角側面照跟其他照片不一致（審查：約 6°）→ 側面觀測 σ ×--side_sig（預設 2）。
    2. 定位點在網格上的位置（model_points 的點，用「最近三角形＋重心座標」綁在網格上，網格變形時跟著走）
       → 殘差＝目標 − 目前位置。
    3. 3D 位移場＝簡單克利金（零均值高斯過程）：d(x) = K(x,P)·(K(P,P)＋Σ)⁻¹·r，每軸分開；Σ＝每點三角測量的變異數（不準的點自動少拉）。
       零均值 → 離定位點遠就回到 0（自然羽化），再加「只准動區域」遮罩：離本級定位點 > 2.5ℓ 的頂點 smoothstep 到 0（3ℓ 外完全不動）。
       前面各級用過的點一起放進去當「錨點」（殘差≈0），避免細修把大形拉歪。
    4. 剪影級（L3）：側面剪影中線剖面＋3/4 剪影臉頰輪廓（face_more_krig 的測站），只改前後（Y），朝前的面才動。
  每一級都量（見「量測」），誤差不再下降就停。

級與點（--levels 可換 json；預設見 LEVELS，跑的時候寫到 out/coarse2fine/levels.json）
  L1 大形 10 點：內外眼角×4、鼻尖 prn、嘴角×2、下巴底 me、耳屏×2          ℓ 50 mm、σf 4 mm（動整張臉＋耳前）
  L2 五官 12 點：鼻根 nasion、眉間 g、鼻下 sn、鼻翼×2、上唇 ls、口裂 sto、下唇 li、頦唇溝 sl、頦前 pg、耳垂×2   ℓ 12 mm、σf 3 mm
  L3 剪影：側面中線剖面（每 1 mm 一個測站）＋3/4 臉頰輪廓（|x| ≥ 30 mm）＋前兩級定位點當錨（σ 3 mm）
           只改 Y；lx 10、lz 6、σf 4（krig 調整組的參數）；之後局部修翻面
  點表也存在 src/face_coarse2fine_levels.json（--levels 可以換）。

參數由來（調整組 t01～t08 平均，最後一級 L3；固定點 中位／P90、中線 RMS、正面深度 中位／P90、翻面；6.9 節）
  A 起始（L1 ℓ35 σf6、先驗 8 mm、L3 不加錨、不修翻面）  1.22／4.21、2.94、1.91／5.18、翻面 172
  B L1 ℓ50 σf4                                          1.16／3.99、2.94、1.90／5.08
  C 拿掉耳屏（L1 只剩 8 點）                             1.28／4.46：耳屏雖然不準，拿掉更差（臉寬、深度沒有定位）
  D 先驗 4 mm                                            1.20／4.22、2.94、1.86／5.11
  E L2 ℓ8 σf2（更局部）                                   1.26／4.54：更差
  F＝B＋D＋L3 後修翻面                                    1.07／4.12、2.93、1.86／5.01、翻面 0
  ★ G＝F＋L3 加錨（定案）                                1.09／4.32、2.91、1.88／5.03、翻面 0；驗證點重投影 2.10→1.92 mm（L3 不再把點拉走）
  H＝D＋L3 加錨（L1 ℓ35）                                1.15／4.42
  → 預設 --prior 4、L1 ℓ50 σf4、--l3pts 1。

結果（驗收組 v01～v04 平均；L0＝中性模型）
        固定點中位／P90   中線 RMS   正面深度 中位／P90／RMS   點重投影(全部) mm   側面剪影 RMS   翻面
  L0    1.72／3.59        4.10       2.07／6.36／5.76          2.90                3.90           0
  L1    1.21／3.67        3.99       2.13／6.24／7.06          2.58                3.70           0
  L2    1.13／3.71        3.71       2.08／6.33／5.71          1.41                3.79           0
  L3    1.15／3.42        2.02       1.75／4.42／5.05          1.38                0.68           0
  每一級都比上一級準（固定點中位 L2→L3 持平 +0.02）；但比不上 GLS 融合（0.76／2.19、1.36、1.11／2.85）。
  Lee 掃描頭：L1 固定點 2.47→1.54，但正面深度、中線變差，L3 中線 3.92→6.96（Lee 解出的相機基準偏 −4.4 mm，剪影把錯的相機照搬）
  → Lee 停在 L1（跟其他方法一樣：Lee 上相機是瓶頸）。
  主角（照片是 AI 生的、互相不一致）：點重投影 5.38→4.16→2.33→3.28 mm，側面剪影 8.41→7.49→6.87→3.44 mm
  → 點的誤差在 L3 回升（剪影跟標點互相矛盾，側面照本身就偏 6°），依「不再下降就停」定案 L2 → 01-hero_c2f.glb＝L2。

失敗／限制
  - L3 只改 Y 的克利金在唇縫、鼻孔讓小三角形翻面（調整組平均 170 個）→ 加局部修翻面；主角 L2／L3 各留 1～2 個 0.063 mm² 的細條三角形翻面
    （鼻孔、嘴角；門檻 0.05 mm² 剛好以上），修翻面範圍放大到 30 圈才會 0，但會把整張臉的位移抹掉 13 mm → 不做，範圍上限 4 圈（face_gls_apply --max_ring 4）。
  - 眉毛、唇峰、下顎角、顴骨在模型上沒有對應點，眼瞼、瞳孔標點本來就標記為不準 → 沒用。
  - 主角 L1 就要動 −9～+7 mm（主角模型跟照片差很多，跟 GLS ±12 mm 同等級）。
  （眉毛 brow_*、唇峰 lip_peak、下顎角 gonion、顴骨 cheek 在模型上沒有對應點；眼瞼、瞳孔標點是 excluded（不準）→ 都不用。）

量測（每級）
  標準答案頭：face_more_gt.evaluate（固定點沿真值法線 中位／P90、中線剖面 RMS、正面深度 中位／P90／RMS）
  照片重投影：所有有標點、模型上有對應的點，投到照片跟標點差（換成 mm）——分「本級以前用過」與「還沒用（當驗證）」
  剪影：側面剖面測站殘差 RMS、3/4 輪廓測站殘差 RMS（對目前網格重新算）
  網格：翻面數（對底頭）、臉部粗糙度 P90（頂點法線跟鄰點平均夾角）、位移最大值、動到的頂點數
  （主角另外在本機用 face_gls_apply.py 做 GLB、face_gls_albedo_check.py 量鼻翼明暗鋸齒、face_skin_render 出圖。）

用法（DGX face-more 容器；一定包 ~/projects/facemethods_run.sh 閘門）
  cd ~/projects/face-more
  ~/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8 /fm/src/face_coarse2fine.py gt --set tune   （調整組 t01～t08）
  ... face_coarse2fine.py gt --set test         （驗收組 v01～v04）
  ... face_coarse2fine.py gt --heads lee         （LeePerrySmith 掃描頭）
  ... face_coarse2fine.py hero                  （主角：out/coarse2fine/hero_L<k>.npz，V＝頭頸 6360 頂點新位置，跟 hero_vgls.npz 同格式）
  參數：--l1_ell 35 --l1_sf 6 --l2_ell 12 --l2_sf 3 --l3 1 --side_sig 2（只有主角）--prior 8 --tag _x
  半臉＋鏡像（6.9.1，進行中）：--half auto|R|L（對稱面由成對點估、選不確定度小的半邊，只用那半＋中線點，每級整臉鏡像）、
    --fuse 1（另一半同名點鏡射過來合併）、--mirror_floor 1（量真值頭自己鏡像的誤差下限）；
    ... face_coarse2fine.py sym --in <主角結果 npz> --out <npz> [--half R]（把任一主角結果整臉鏡像，例如 GLS 50%）
  本機做 GLB：python -X utf8 src/face_gls_apply.py apply --id 01-hero --gls face_coarse2fine/hero_L<k>.npz --mode raw --suffix _c2f<k>
  其他人物（03～22）：用 src/face_c2f_npc.py（2026-12-14 新增的驅動程式，直接呼叫本檔 run_levels，本檔不用改；--half auto --fuse 1、停 L2）。
"""
import os, sys, time, json
import numpy as np
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M
import face_pointdepth as F
import face_gls_apply as GA            # 最近三角形、翻面、鄰接（純 numpy，跟 GLS 工具共用）

OUT = os.path.join(M.FM, "out", "coarse2fine")

LEVELS = [
    dict(name="L1", title="大形（10 點）", kind="points", ell=50.0, sf=4.0,
         points=["eye_in_R", "eye_in_L", "eye_out_R", "eye_out_L", "prn", "mouth_R", "mouth_L", "me", "tragus_R", "tragus_L"],
         why="眼、鼻、嘴、下巴、耳朵各一兩個點就定出臉的長寬深與五官位置；這些點在四張照片都清楚（點深度工具 STABLE 組）"),
    dict(name="L2", title="五官（＋12 點）", kind="points", ell=12.0, sf=3.0,
         points=["nasion", "g", "sn", "ala_R", "ala_L", "ls", "sto", "li", "sl", "pg", "ear_bot_R", "ear_bot_L"],
         why="鼻根、眉間、鼻下、鼻翼、上下唇、頦唇溝、頦前、耳垂：五官的形狀，大多是中線點（側面剪影量得準）"),
    dict(name="L3", title="剪影（側面剖面＋3/4 輪廓）", kind="silhouette", lx=10.0, lz=6.0, sf=4.0,
         why="點跟點之間的起伏（鼻樑、上唇、下巴前緣、臉頰輪廓）只有剪影量得到；只改前後 Y"),
]
MIDNAMES = set(M.MID) | {"me", "nasion", "prn", "sn", "sto"}


# ---------------------------------------------------------------------------------------------
# 定位點：三角測量（含不確定度）
# ---------------------------------------------------------------------------------------------
def triangulate(case, names, prior=8.0, side_sig=1.0):
    """每個點：照片觀測（σ）＋模型位置先驗（σ prior）＋中線 x＝0 先驗 → 3D 目標與共變異數。
       回傳 {name: (X(3,), cov(3,3), 觀測數)}。只有 1 張照片看得到的點，深度方向主要靠先驗（cov 會反映）。"""
    obs = F.load_obs(case["lab"], types=("fixed", "midline", "contour", "soft"))
    mp = case["mp"]["points"]; cams = case["cams"]; out = {}
    for n in names:
        if n not in mp: continue
        A, b, k = [], [], 0
        for (v, nn, u, vv, su, sv) in obs:
            if nn != n: continue
            c = cams[v]; f = side_sig if v == "side" else 1.0
            for ax, (val, sg) in enumerate(((u, su), (vv, sv))):
                if sg >= 1e3: continue
                sg = sg * f
                A.append(c["s"] * np.asarray(c["R"])[ax] / sg); b.append((val - c["t"][ax] + c["s"] * np.asarray(c["R"])[ax] @ F.C0) / sg); k += 1
        X0 = np.asarray(mp[n]["xyz"], float)
        for ax in range(3):
            e = np.zeros(3); e[ax] = 1 / prior; A.append(e); b.append(X0[ax] / prior)
        if n in MIDNAMES:
            A.append(np.array([1.0, 0, 0])); b.append(0.0)        # 中線點 x＝0（σ 1 mm）
        A = np.array(A); b = np.array(b)
        N = A.T @ A
        X = np.linalg.solve(N, A.T @ b)
        out[n] = (X, np.linalg.inv(N), k)
    return out


class Tracker:
    """把具名點綁在網格上（底網格最近三角形＋重心座標），網格變形後跟著走"""
    def __init__(self, V, T, mp, names):
        self.T = T; self.names = [n for n in names if n in mp]
        P = np.array([mp[n]["xyz"] for n in self.names], float)
        self.t, self.B, self.d = GA.closest_on_mesh(P, V, T)

    def pos(self, V):
        return dict(zip(self.names, GA.interp(self.T, self.t, self.B, V)))


def krig3(P, R, S, Q, ell, sf):
    """零均值高斯過程（簡單克利金）3D 位移：每軸 d_k(Q) = K(Q,P)(K(P,P)+diag(S_k²))⁻¹ R_k"""
    def K(a, b_):
        d2 = ((a[:, None, :] - b_[None, :, :]) ** 2).sum(-1)
        return sf ** 2 * np.exp(-0.5 * d2 / ell ** 2)
    Kpp = K(P, P); D = np.zeros((len(Q), 3))
    Kq = np.vstack([K(Q[i:i + 20000], P) for i in range(0, len(Q), 20000)])
    for k in range(3):
        a = np.linalg.solve(Kpp + np.diag(S[:, k] ** 2 + 1e-6), R[:, k])
        D[:, k] = Kq @ a
    return D


def region_mask(V, P, ell):
    """只准動區域：離本級定位點最近距離 ≤ 2.5ℓ 全動、3ℓ 外不動（smoothstep）"""
    d = cKDTree(P).query(V)[0]
    return GA.smoothstep((3.0 * ell - d) / (0.5 * ell))


# ---------------------------------------------------------------------------------------------
# 量測
# ---------------------------------------------------------------------------------------------
def reproj(case, pos, used):
    """所有有標點、模型有對應點的觀測：投影差（px → mm，用相機尺度 s）。回傳 (用過的點平均, 沒用過的點平均, 每點)"""
    obs = F.load_obs(case["lab"], types=("fixed", "midline", "contour", "soft"))
    per = {}
    for (v, n, u, vv, su, sv) in obs:
        if n not in pos: continue
        c = case["cams"][v]; pr = M.project(c, pos[n][None])[0]
        du = (pr[0] - u) if su < 1e3 else 0.0; dv = (pr[1] - vv) if sv < 1e3 else 0.0
        per.setdefault(n, []).append(float(np.hypot(du, dv) / c["s"]))
    pm = {n: float(np.mean(e)) for n, e in per.items()}
    us = [e for n, e in pm.items() if n in used]; ho = [e for n, e in pm.items() if n not in used]
    return (float(np.mean(us)) if us else float("nan"), float(np.mean(ho)) if ho else float("nan"), pm)


def sil_resid(case, V, T):
    """剪影殘差：face_more_krig 的測站（側面剖面、3/4 輪廓）對「目前網格」的 ΔY，RMS（mm）"""
    import face_more_krig as K
    Dt = F.raster_depth(V, T, case["dm"])
    S = K.stations(case, V, T, Dt, pts=False)
    r = {}
    for k, nm in ((0, "side"), (1, "q34")):
        s = S[S[:, 4] == k, 2] if len(S) else np.zeros(0)
        r[nm] = float(np.sqrt(np.mean(s ** 2))) if len(s) else float("nan"); r[nm + "_n"] = int(len(s))
    return r, S


def mesh_q(V0, V, T, face):
    """翻面數、臉部粗糙度 P90（度）、位移最大、動到的頂點數"""
    fl = GA.flips(V0, V, T)[0]
    A = GA.adjacency(T, len(V)); dg = np.asarray(A.sum(1)).ravel()
    Nx = GA.vert_normals(V, T); Nm = (A @ Nx) / np.maximum(dg, 1)[:, None]
    Nm /= np.maximum(np.linalg.norm(Nm, axis=1, keepdims=True), 1e-12)
    ang = np.degrees(np.arccos(np.clip((Nx * Nm).sum(1), -1, 1)))
    d = np.linalg.norm(V - V0, axis=1)
    return dict(flips=int(fl.sum()), rough_p90=round(float(np.percentile(ang[face], 90)), 2), disp_max=round(float(d.max()), 2),
                disp_p90_face=round(float(np.percentile(d[face], 90)), 2), moved=int((d > 0.05).sum()))


# ---------------------------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------------------------
# ---------------------------------------------------------------------------------------------
# 半臉建模＋鏡像（--half；2026-12-13 使用者：「先製作某一半邊的臉，並且讓另一邊與這一面的臉直接用鏡像的方式做出來」）
# ---------------------------------------------------------------------------------------------
BIL = ["eye_in", "eye_out", "mouth", "ala", "tragus", "ear_bot", "ear_top"]


def reflect(X, n, d):
    """對平面 n·x = d 鏡射（X 可以是 (3,) 或 (N,3)）"""
    X = np.asarray(X, float)
    return X - 2.0 * ((X @ n) - d)[..., None] * n


def sym_plane(tri):
    """從三角測量出來的左右成對點＋中線點估對稱面 n·x = d（不假設 x＝0）。
       n＝各對 (R − L) 的反變異數加權平均方向；d＝各對中點與中線點在 n 上投影的加權平均。
       回傳 (n, d, 報告 dict：跟 x 軸夾角、x＝0 的偏移、各對中點／中線點離平面的殘差)。"""
    pairs = [(b + "_R", b + "_L") for b in BIL if b + "_R" in tri and b + "_L" in tri]
    vec, w, mids = [], [], []
    for r, l in pairs:
        Xr, Cr, _ = tri[r]; Xl, Cl, _ = tri[l]
        wi = 1.0 / max(np.trace(Cr) + np.trace(Cl), 1e-6)
        vec.append((Xr - Xl) * wi); w.append(wi); mids.append(((Xr + Xl) / 2, wi))
    n = np.sum(vec, 0); n /= np.linalg.norm(n)
    if n[0] < 0: n = -n
    for m in MIDNAMES:
        if m in tri: mids.append((tri[m][0], 1.0 / max(tri[m][1][0, 0], 1e-6)))
    d = float(np.sum([wi * (X @ n) for X, wi in mids]) / np.sum([wi for _, wi in mids]))
    res = {nm: round(float(((tri[r][0] + tri[l][0]) / 2) @ n - d), 2) for (r, l), nm in zip(pairs, [p[0][:-2] for p in pairs])}
    res.update({m: round(float(tri[m][0] @ n - d), 2) for m in MIDNAMES if m in tri})
    ref = np.mean([tri[m][0] for m in MIDNAMES if m in tri], 0)
    x_face = (d - n[1] * ref[1] - n[2] * ref[2]) / n[0]          # 在臉中央（中線點平均的 y、z）那裡，對稱面的 x 位置
    rep = dict(n=[round(float(x), 4) for x in n], d_mm=round(d, 2), x_at_face_mm=round(float(x_face), 2), tilt_deg=round(float(np.degrees(np.arccos(min(abs(n[0]), 1.0)))), 2),
               yaw_deg=round(float(np.degrees(np.arctan2(n[1], n[0]))), 2), roll_deg=round(float(np.degrees(np.arctan2(n[2], n[0]))), 2), resid_mm=res)
    return n, d, rep


def pick_half(tri):
    """比較兩半：每一對點三角測量的不確定度（共變異數 trace 開根號）加總，小的那半邊觀測比較好。回傳 ('R'|'L', 報告)"""
    sR = sL = 0.0; per = {}
    for b in BIL:
        if b + "_R" in tri and b + "_L" in tri:
            a = float(np.sqrt(np.trace(tri[b + "_R"][1]))); c = float(np.sqrt(np.trace(tri[b + "_L"][1])))
            sR += a; sL += c; per[b] = [round(a, 2), round(c, 2)]
    return ("R" if sR <= sL else "L"), dict(sigma_R_sum=round(sR, 2), sigma_L_sum=round(sL, 2), per_pair_R_L=per)


class Mirror:
    """底網格的左右對應：同拓樸對稱（底網格對 x＝0 對稱）就用頂點對；找不到的用「鏡像位置在底網格上的最近三角形＋重心座標」。
       side＝+1（x > eps，角色右）／−1（左）／0（中線）。"""
    def __init__(self, V0, T, eps=0.05):
        M0 = V0 * np.array([-1.0, 1, 1])
        d, j = cKDTree(V0).query(M0)
        self.pair = np.where(d < eps, j, -1)
        self.side = np.where(V0[:, 0] > eps, 1, np.where(V0[:, 0] < -eps, -1, 0))
        miss = np.flatnonzero(self.pair < 0)
        self.mt, self.mB, self.md = GA.closest_on_mesh(M0[miss], V0, T) if len(miss) else (np.zeros(0, int), np.zeros((0, 3)), np.zeros(0))
        # 鏡像位置離底網格 > 1 mm 的頂點（主角／ICT 都只有個位數，多半是眼球、口內）找不到可信的對應 → 不鏡像、保持原位
        ok = self.md < 1.0
        self.far = int((~ok).sum()); self.miss = miss[ok]; self.mt, self.mB, self.md = self.mt[ok], self.mB[ok], self.md[ok]
        self.T = T
        self.rep = dict(pairs=int((self.pair >= 0).sum()), unmatched=int(len(miss)), unmatched_far_kept=self.far, unmatched_dist_p90=round(float(np.percentile(self.md, 90)), 3) if len(miss) else 0.0,
                        midline_verts=int((self.side == 0).sum()))

    def apply(self, V, keep, n, d):
        """保留 keep 那一半（+1／−1），另一半＝保留側對應點對平面鏡射，中線頂點投影到平面上"""
        out = V.copy()
        src = np.where(self.pair >= 0, self.pair, -1)
        other = np.flatnonzero(self.side == -keep)
        hasp = other[src[other] >= 0]
        out[hasp] = reflect(V[src[hasp]], n, d)
        if len(self.miss):
            mo = np.isin(self.miss, other)
            if mo.any():
                P_ = GA.interp(self.T, self.mt[mo], self.mB[mo], V)
                out[self.miss[mo]] = reflect(P_, n, d)
        mid = np.flatnonzero(self.side == 0)
        out[mid] = V[mid] - ((V[mid] @ n) - d)[:, None] * n
        return out


def run_levels(case, V0, T, P, gt=True):
    """回傳 [(級名, V, 量測 dict)]（第 0 個＝底頭）"""
    mp = case["mp"]["points"]
    allnames = [n for n in mp]
    tr = Tracker(V0, T, mp, allnames)
    N0 = GA.vert_normals(V0, T)
    zme = mp["me"]["xyz"][2]; zg = mp["g"]["xyz"][2] if "g" in mp else mp["nasion"]["xyz"][2] + 10
    face = (N0[:, 1] > 0.3) & (np.abs(V0[:, 0]) < 60) & (V0[:, 2] > zme - 5) & (V0[:, 2] < zg + 25)
    used = set(); V = V0.copy(); res = []
    def measure(lab, V, extra=None):
        m = dict(level=lab)
        if gt:
            e = M.evaluate(V, T, case, lab)
            m.update({k: round(float(e[k]), 3) for k in ("fixed_med", "fixed_p90", "mid_rms", "surf_med", "surf_p90", "surf_rms")})
        u, h, pm = reproj(case, tr.pos(V), used)
        m.update(reproj_used=round(u, 3), reproj_holdout=round(h, 3), reproj_all=round(float(np.mean(list(pm.values()))), 3))
        s, _ = sil_resid(case, V, T)
        m.update(sil_side_rms=round(s["side"], 3), sil_q34_rms=round(s["q34"], 3))
        m.update(mesh_q(V0, V, T, face))
        if extra: m.update(extra)
        return m
    res.append(("L0", V.copy(), measure("L0", V)))
    half = P.get("half")
    if half:
        # 半臉：先用全部點三角測量估對稱面、比較兩半的不確定度，選一半；之後每級只用那一半＋中線的點，做完整臉鏡像
        allp = [n for L in P["levels"] if L["kind"] == "points" for n in L["points"]]
        tri0 = triangulate(case, allp, prior=P["prior"], side_sig=P["side_sig"])
        pn, pd_, prep = sym_plane(tri0)
        hs, hrep = pick_half(tri0)
        if half in ("R", "L"): hs = half
        keep = 1 if hs == "R" else -1
        mir = Mirror(V0, T)
        res[0][2].update(sym_plane=prep, half_pick=hrep, half=hs, mirror=mir.rep)
        print("  ", case["h"], "對稱面", json.dumps(prep, ensure_ascii=False), "選", hs, json.dumps(hrep, ensure_ascii=False), "鏡像對應", mir.rep, flush=True)
        if gt and P.get("mirror_floor"):
            # 鏡像本身的誤差下限：真值頭（對齊後）用它自己的標點估對稱面、整臉鏡射後再量 → 自然不對稱造成的誤差
            Va, H = M.head_aligned(case["h"], case["sim"])
            TPt = M.ctx()["truth"]["heads"][case["h"]]["points"]
            tt = {k: (M.G.sim_apply(*case["sim"], np.array(v))[0], np.eye(3), 1) for k, v in TPt.items() if v is not None}
            tn, td, _ = sym_plane(tt)
            Vmir = Va.copy(); sm = np.sign(Va @ tn - td)
            Vmir[sm == -keep] = Va[sm == -keep]          # 底下用最近點鏡射：保留側不動、另一側＝保留側鏡射後的最近點
            kp = np.flatnonzero(sm == keep)
            R_ = reflect(Va[kp], tn, td); j = cKDTree(R_).query(Va[sm == -keep])[1]
            Vmir[sm == -keep] = R_[j]
            e = M.evaluate(Vmir, H["T"], case, "mirror_floor")
            res[0][2].update(mirror_floor={k: round(float(e[k]), 3) for k in ("fixed_med", "fixed_p90", "mid_rms", "surf_med", "surf_p90", "surf_rms")})
    for L in P["levels"]:
        if L["kind"] == "points":
            tri = triangulate(case, list(used | set(L["points"])), prior=P["prior"], side_sig=P["side_sig"])
            if half:
                # 只用保留那一半＋中線的點；--fuse 1：另一半的同名點鏡射過來，跟保留側同一點做反變異數合併（多一次觀測）
                drop = "_L" if hs == "R" else "_R"; keepsfx = "_R" if hs == "R" else "_L"
                Hm = np.eye(3) - 2 * np.outer(pn, pn)
                if P.get("fuse"):
                    for nm in list(tri):
                        if nm.endswith(keepsfx):
                            o = nm[:-2] + drop
                            if o in tri:
                                X1, C1, k1 = tri[nm]; X2, C2, k2 = tri[o]
                                X2 = reflect(X2, pn, pd_); C2 = Hm @ C2 @ Hm
                                I1, I2 = np.linalg.inv(C1), np.linalg.inv(C2)
                                Cf = np.linalg.inv(I1 + I2); tri[nm] = (Cf @ (I1 @ X1 + I2 @ X2), Cf, k1 + k2)
                tri = {k: v for k, v in tri.items() if not k.endswith(drop)}
                # 中線點的 x 改成「在對稱面上」（三角測量的先驗是 x＝0）
                for nm in list(tri):
                    if nm in MIDNAMES:
                        X, C, k = tri[nm]; tri[nm] = (X - ((X @ pn) - pd_) * pn, C, k)
            names = [n for n in tri]
            cur = tr.pos(V)
            Pc = np.array([cur[n] for n in names]); Xt = np.array([tri[n][0] for n in names])
            S = np.array([np.sqrt(np.clip(np.diag(tri[n][1]), 1e-4, None)) for n in names])
            R = Xt - Pc
            ell = P.get(L["name"] + "_ell", L["ell"]); sf = P.get(L["name"] + "_sf", L["sf"])
            D = krig3(Pc, R, S, V, ell, sf)
            lvl = np.array([n in L["points"] for n in names])
            w = region_mask(V, Pc[lvl], ell)
            V = V + D * w[:, None]
            if half: V = mir.apply(V, keep, pn, pd_)
            used |= set(L["points"])
            ex = dict(n_points=int(lvl.sum()), n_anchor=int((~lvl).sum()), resid_med_mm=round(float(np.median(np.linalg.norm(R[lvl], axis=1))), 2),
                      sigma_med_mm=round(float(np.median(S[lvl])), 2), ell=ell, sf=sf, region_verts=int((w > 0.01).sum()))
        else:
            if not P["l3"]: break
            import face_more_krig as K
            Dt = F.raster_depth(V, T, case["dm"])
            # pts：已三角測量的定位點也當測站（σ 3 mm）→ 剪影不會把前兩級對好的點拉走（調整組：不加時固定點 P90 變差）
            St = K.stations(case, V, T, Dt, pts=P["l3pts"])
            if half:      # 只留保留那一半（＋中線 |x| < 5 mm）的測站
                St = St[(np.sign(St[:, 0]) == keep) | (np.abs(St[:, 0]) < 5)]
            Vn, d, sd = K.apply(V, T, St, L["lx"], L["lz"], L["sf"])
            # 只改 Y 的克利金在唇縫、鼻孔這種很陡的地方會讓小三角形翻面（調整組平均 ~170 個）→ 局部位移平滑修到 0（同 GLS 工具）
            fl_b = int(GA.flips(V0, Vn, T)[0].sum())
            Dfix, hist, touched = GA.fix_flips(V0, Vn - V0, T, np.zeros(len(V0), bool), tag="L3 ") if fl_b else (Vn - V0, [], np.zeros(len(V0), bool))
            V = V0 + Dfix
            if half:
                V = mir.apply(V, keep, pn, pd_)
                fl_b2 = int(GA.flips(V0, V, T)[0].sum())
                if fl_b2:
                    Dfix, _, _ = GA.fix_flips(V0, V - V0, T, np.zeros(len(V0), bool), tag="L3 鏡像後 ", max_ring=4)
                    V = mir.apply(V0 + Dfix, keep, pn, pd_)
            ex = dict(n_side=int((St[:, 4] == 0).sum()), n_q34=int((St[:, 4] == 1).sum()), n_pts=int((St[:, 4] == 2).sum()),
                      flips_before_fix=fl_b, fix_touched=int(touched.sum()))
        res.append((L["name"], V.copy(), measure(L["name"], V, ex)))
        print("  ", case["h"], json.dumps(res[-1][2], ensure_ascii=False), flush=True)
    return res


def params(A):
    P = dict(half=A.get("half"), fuse=A.get("fuse", "0") == "1", mirror_floor=A.get("mirror_floor", "1") == "1", prior=float(A.get("prior", 4)), side_sig=float(A.get("side_sig", 1)), l3=A.get("l3", "1") == "1", l3pts=A.get("l3pts", "1") == "1", levels=LEVELS)
    for k in ("L1_ell", "L1_sf", "L2_ell", "L2_sf"):
        a = k.lower()
        if a in A: P[k] = float(A[a])
    if "levels" in A:                                     # 點表 json（例 src/face_coarse2fine_levels.json；list 或 {"levels": [...]}）
        j = json.load(open(A["levels"], encoding="utf-8")); P["levels"] = j["levels"] if isinstance(j, dict) else j
    if "drop" in A:                                       # 變體：拿掉某些點（逗號分隔），例 --drop tragus_R,tragus_L
        dr = set(A["drop"].split(","))
        P["levels"] = [dict(L, points=[n for n in L.get("points", []) if n not in dr]) if L["kind"] == "points" else L for L in P["levels"]]
    if "only" in A:                                       # 變體：只跑前幾級，例 --only 2
        P["levels"] = P["levels"][:int(A["only"])]
    return P


def get_case(h):
    if h == "lee":
        import importlib.util
        sp = importlib.util.spec_from_file_location("fm_lee", os.path.join(os.path.dirname(os.path.abspath(__file__)), "face_more_lee.py"))
        LE = importlib.util.module_from_spec(sp); sp.loader.exec_module(LE); return LE.lee_case()
    case = M.gt_case(h)
    return case


def run_gt(heads, P, tag):
    os.makedirs(OUT, exist_ok=True)
    json.dump(P["levels"], open(os.path.join(OUT, "levels.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    Vm, Tm = M.model_mesh(); rows = {}
    for h in heads:
        t0 = time.time()
        case = get_case(h)
        res = run_levels(case, Vm, Tm, P, gt=True)
        rows[h] = [r[2] for r in res]
        print("%s 完成 %.0f s" % (h, time.time() - t0), flush=True)
        if h in ("v01", "lee"):
            np.savez_compressed(os.path.join(OUT, "gt_%s%s.npz" % (h, tag)), T=Tm.astype(np.int32), **{r[0]: r[1].astype(np.float32) for r in res})
    # 每級平均
    levs = [r["level"] for r in next(iter(rows.values()))]
    keys = [k for k in next(iter(rows.values()))[0] if isinstance(next(iter(rows.values()))[0][k], (int, float))]
    summ = []
    for i, lv in enumerate(levs):
        summ.append(dict(level=lv, **{k: round(float(np.nanmean([rows[h][i].get(k, np.nan) for h in rows])), 3) for k in keys}))
    for s in summ: print(json.dumps(s, ensure_ascii=False))
    json.dump(dict(rows=rows, summary=summ, params={k: v for k, v in P.items() if k != "levels"}), open(os.path.join(OUT, "eval%s.json" % tag), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)


def run_hero(P, tag):
    os.makedirs(OUT, exist_ok=True)
    case = M.hero_case()
    Vt, Tt = M.hero_head_mesh()
    res = run_levels(case, Vt, Tt, P, gt=False)
    for lv, V, m in res:
        M.save_mesh(os.path.join(OUT, "hero_%s%s.npz" % (lv, tag)), V, Tt)
    json.dump(dict(levels=[r[2] for r in res], params={k: v for k, v in P.items() if k != "levels"}), open(os.path.join(OUT, "hero%s.json" % tag), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)


def run_sym(A):
    """sym 子指令：把任一個主角頭頸結果（npz，V＝6360 頂點新位置，例如 GLS 50%）用主角標點估的對稱面、選的那半邊整臉鏡像。
       --in <npz> --out <npz> [--half R|L|auto]；對稱面／半邊跟 hero 子指令同一套（側面 σ×2）。"""
    case = M.hero_case(); Vt, Tt = M.hero_head_mesh()
    allp = [n for L in LEVELS if L["kind"] == "points" for n in L["points"]]
    tri0 = triangulate(case, allp, prior=4.0, side_sig=2.0)
    pn, pd_, prep = sym_plane(tri0); hs, hrep = pick_half(tri0)
    if A.get("half", "auto") in ("R", "L"): hs = A["half"]
    V = np.load(A["in"])["V"].astype(float)
    mir = Mirror(Vt, Tt)
    Vs = mir.apply(V, 1 if hs == "R" else -1, pn, pd_)
    M.save_mesh(A["out"], Vs, Tt)
    rep = dict(sym_plane=prep, half=hs, half_pick=hrep, mirror=mir.rep, changed_p90=round(float(np.percentile(np.linalg.norm(Vs - V, axis=1), 90)), 3),
               changed_max=round(float(np.linalg.norm(Vs - V, axis=1).max()), 3))
    print(json.dumps(rep, ensure_ascii=False))
    json.dump(rep, open(os.path.splitext(A["out"])[0] + ".json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    a = sys.argv[1:]; mode = a[0]; A = {a[i][2:]: a[i + 1] for i in range(1, len(a) - 1, 2)}
    P = params(A)
    if mode == "gt":
        st = A.get("set", "tune")
        heads = A["heads"].split(",") if "heads" in A else (M.HEADS_TUNE if st == "tune" else M.HEADS_TEST if st == "test" else M.HEADS_TUNE + M.HEADS_TEST)
        run_gt(heads, P, A.get("tag", "_" + st))
    elif mode == "sym":
        run_sym(A)
    else:
        if "side_sig" not in A: P["side_sig"] = 2.0          # 主角側面照跟其他照片不一致（審查約 6°）→ 側面觀測降權
        run_hero(P, A.get("tag", ""))
