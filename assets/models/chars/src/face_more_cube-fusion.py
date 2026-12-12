# 方法 cube-fusion：多方法結果的「CUBE 多假設測深融合」（NOAA／UNH 海測）＋ dem-fusion（σ 加權平均）＋ TSDF 3D 版
#   海測的 CUBE：一格會被好幾條測線（多個聲納、多趟）量到，每個量測帶自己的不確定度；CUBE 不直接平均，
#     而是每一格保留幾個「深度假設」，新量測只更新跟它相容的假設（差 < k·σ），不相容就開新假設；
#     最後用「支持數＋不確定度」選假設，再用鄰格一致（disambiguation）把孤立選錯的格改掉。
#   套到臉：每一種已做好的方法（ict3dmm、krig、featcurve、face_slice、profile-network、human-variation、breakline-tin、hillshade）
#     ＝一條「測線」；它們的結果都轉成同一張正面 1 mm 深度格 D(x,z)＝每格最前面的 Y（模型座標 mm）。
#     每個方法的 σ 圖＝調整組 t01～t08 上「這個方法在這個臉部分區的 RMS 誤差」（像測深的 TPU 不確定度模型）。
#   dem-fusion（CANDIDATES #15）：同樣的 σ 圖做逐格 1/σ² 加權平均（比較基準）。
#   TSDF 3D 版：每個方法的整顆頭網格轉成截斷符號距離場（KinectFusion），依 σ 權重平均，marching cubes 取面（含耳朵、後腦）。
#   所有來源都在同一套設定下跑：face_more_gt.gt_case（FM_CAM=ba、7.6 px 標點 BA 相機、同一組雜訊）、同一顆頭、評分 evaluate 不做 ICP。
#
# 用法（DGX face-more 容器，/fm/src 底下）：
#   collect  --heads t01,...  --srcs krig,ict3dmm,...      各來源方法在標準答案頭上重跑，存網格＋深度格（out/cube-fusion/src/）
#   fuse     [--opts k=v,...] [--tag x]                       σ 圖（調整組）→ 融合 → 驗收組 v01～v04 評分
#   tsdf     [--opts ...]                                     TSDF 3D 版
#   hero                                                      主角：各方法主角結果 → 同樣融合 → out/cube-fusion/hero/
import os, sys, json, math, time, copy, zlib, importlib.util
import numpy as np
from scipy import ndimage as ndi
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M            # noqa: E402
import face_pointdepth as F         # noqa: E402
import face_pointdepth_gt as G      # noqa: E402

KEY = "cube-fusion"
OUT = os.path.join(M.FM, "out", KEY)
SRCD = os.path.join(OUT, "src")
SRC_DIR = os.path.dirname(os.path.abspath(__file__))
ALL_SRCS = ["ict3dmm", "krig", "featcurve", "slice", "pn", "hv", "btin", "hillshade"]
_MOD = {}


def mod(name, fn):
    if name not in _MOD:
        sp = importlib.util.spec_from_file_location(name, os.path.join(SRC_DIR, fn))
        m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m); _MOD[name] = m
    return _MOD[name]


# ---------------------------------------------------------------------------------------------
# 1. 收集：各來源在標準答案頭上重跑（同一 gt_case 設定）
# ---------------------------------------------------------------------------------------------
def tri_points(lab, cams, mp=None):
    """弱透視線性三角測量（所有具名點；中線點加 x=0 約束；有模型點時加很弱的先驗 0.05/mm，只有側面 v 的點（pg 等）才解得出來）"""
    out = {}
    for n, p in lab["points"].items():
        if mp is not None and n in mp["points"]:
            xyz = np.asarray(mp["points"][n]["xyz"], float)
            A_, b_ = [0.05 * np.eye(3)[k] for k in range(3)], [0.05 * xyz[k] for k in range(3)]
        else:
            A_, b_ = [], []
        A, b = list(A_), list(b_)
        for v, o in p["obs"].items():
            if o is None or v not in cams: continue
            c = cams[v]; R2 = c["s"] * np.asarray(c["R"])[:2]
            for k in range(2):
                if o[2 + k] >= F.BIG: continue
                A.append(R2[k]); b.append(o[k] - c["t"][k] + R2[k] @ F.C0)
        if p.get("side") == "M":
            A.append(np.array([10.0, 0, 0])); b.append(0.0)
        if len(A) - len(A_) < 2: continue
        X, *_ = np.linalg.lstsq(np.array(A), np.array(b), rcond=None)
        out[n] = X
    return out


def run_slice(case):
    """face_slice（切面法 L2）改用 gt_case 的 BA 相機與照片；錨點用標點三角測量（不用真值點）"""
    FS = mod("face_slice", "face_slice.py")
    truth = FS.jload(os.path.join(FS.GTW, "truth.json"))
    tmpl = FS.make_template(truth, "m00")
    cams = case["cams"]
    Fm = FS.measure_front(case["imgs"]["front"], M.BG, cams["front"])
    Sm = FS.measure_side(case["imgs"]["side"], M.BG, cams["side"])
    P = tri_points(case["lab"], cams, case["mp"])
    eyes = [P[n] for n in ("eye_out_R", "eye_in_R", "eye_in_L", "eye_out_L") if n in P]
    anc = dict(top=float(Sm["z"][-1]), eye=float(np.mean([e[2] for e in eyes])), yc=float(np.mean([e[1] for e in eyes])),
               sn=float(P["sn"][2]), sto=float(P["sto"][2]), pg=float(P["pg"][2]))
    mpts = truth["heads"]["m00"]["points"]
    me = anc["pg"] - (mpts["pg"][2] - mpts["me"][2])
    rec = FS.slice_head(tmpl, dict(front=Fm, side=Sm), anc, anc["top"], me - FS.PAR["z_bot_below_me"], 2.0, 128)
    return rec["V"], np.asarray(rec["F"])


def run_src(name, h, case):
    Vm, Tm = M.model_mesh()
    if name == "krig":
        K = mod("krig", "face_more_krig.py")
        V, *_ = K.run_case(case, Vm, Tm, dict(lx=15.0, lz=8.0, sf=4.0, pts=True)); return V, Tm
    if name == "ict3dmm":
        I = mod("ict3dmm", "face_more_ict3dmm.py")
        r = I.fit(case, sigw=1.0, sigsil=15.0, use_sil=True, nw=100, camref=True, gauge=True)
        return r["V"], r["T"]           # 含眼球（沒有眼球時眼洞會看穿到後腦）
    if name == "featcurve":
        FC = mod("featcurve", "face_more_featcurve-rubbersheet.py")
        o = dict(FC.DEF); o.update(FC.parse_opts("lam_b=300,huber=2.5")); o["mode"] = "lap"; o["_want"] = True
        d = FC.run_gt_head((h, o))
        TM = d["TM"]; T = TM["T"][np.isin(TM["TP"], ["face", "head", "eyeL", "eyeR"])]
        return d["Vr"], T
    if name == "pn":
        PN = mod("pn", "face_more_profile-network.py")
        Mm = PN.gt_model(); opt = PN.parse_opt("")
        meas = PN.measure_case(case, Mm["V"], Mm["skinT"], "gt", opt)
        net = PN.build_network(meas, Mm["Hm"], case["dm"], opt, "res")
        return PN.deform(Mm["V"], Mm["Hm"], net["field"], case["dm"], opt, Mm["T"]), Mm["T"]
    if name == "hv":
        HV = mod("hv", "face_more_human_variation.py")
        c2 = HV.gt_case_hv(h)
        r = HV.fit(c2, lam=2.0, iters=6)
        return r["V"], r["T"]
    if name == "slice":
        return run_slice(case)
    if name == "btin":
        BT = mod("btin", "face_more_breakline_tin.py")
        if h != "lee": F._SIL["side"] = G.silhouette_from_render(h, G.SCEN["base"]["img"]["side"])
        F.PERSP_F = None
        ba = F.ba(case["lab"], case["mp"], list(F.VIEWS), case["cams"], dict(dm=case["dm"]))
        ba["idx"] = {n: i for i, n in enumerate(ba["names"])}
        opt = dict(BT.OPT0); opt.update(BT.VARIANTS["RS-front"])
        r = BT.run_method(case, Vm, Tm, case["dm"].Y, case["dm"], opt, ba=ba)
        return r["V"], r["T"]
    if name == "hillshade":
        HS = mod("hillshade", "face_more_hillshade.py")
        opt = dict(HS.DEF); opt.update(relight=1, curv=0, iters=8, lam=1.0, mu=0.0003)
        g = HS.gt_grid(case)
        dDg, info = HS.solve(g, case["mp"], case["imgs"], case["cams"], opt)
        return HS.apply_mesh(Vm, Tm, g, dDg), Tm
    if name == "rim":              # 第 1 批 rim-poisson（定案預設參數）
        RP = mod("rim", "face_more_rim-poisson.py")
        Vm0, Tm0, Ts = RP.skin_tris("gt")
        V, _, _ = RP.reconstruct(case, Vm0, Ts, RP.movable_mask(Vm0, Ts, case), RP.parse(""))
        return V, Tm0
    if name == "ssl":              # 第 4 批 sliding-semilandmarks（定案 slide=1,lam=0.3,fade1=50）
        SS = mod("ssl", "face_more_sliding-semilandmarks.py")
        o = dict(SS.DEF); o.update(slide=1, lam=0.3, fade1=50.0)
        TM = SS.FC.template_ict()
        ptmap = {n: np.array(p["xyz"], float) for n, p in M.ctx()["mp"]["points"].items() if n in M.FIXED}
        rng = np.random.default_rng(zlib.crc32(("fc|" + h).encode()))
        traces, _ = SS.FC.make_traces_gt(h, case, TM["curves"], dict(SS.FC.DEF), rng)
        Vn, _, _ = SS.deform(TM["V"], TM["T"], TM["curves"], case["cams"], traces, case, ptmap, o)
        return Vn, TM["T"]
    raise ValueError(name)


def get_case(h):
    """標準答案頭；'lee'＝LeePerrySmith 掃描頭（不在 ICT 空間，外部測試）"""
    if ("case_" + h) in _GRID: return _GRID["case_" + h]
    if h == "lee":
        LE = mod("lee", "face_more_lee.py"); c = LE.lee_case()
    else:
        c = M.gt_case(h)
    _GRID["case_" + h] = c
    return c


def collect_head(args):
    h, srcs = args
    os.environ.setdefault("OMP_NUM_THREADS", "2")
    case0 = get_case(h)
    out = []
    for s in srcs:
        p = os.path.join(SRCD, "%s_%s.npz" % (s, h))
        if os.path.exists(p): out.append((s, "已有")); continue
        t0 = time.time()
        try:
            case = copy.deepcopy(case0)
            V, T = run_src(s, h, case)
            D = F.raster_depth(np.asarray(V, float), np.asarray(T), case0["dm"])
            ev = M.evaluate(np.asarray(V, float), np.asarray(T), case0, s)
            np.savez_compressed(p, V=np.asarray(V, np.float32), T=np.asarray(T, np.int32), D=D.astype(np.float32))
            M.jsave(ev, p.replace(".npz", ".json"))
            msg = "固定 %.2f/%.2f 中線 %.2f 面 %.2f/%.2f (%.0fs)" % (ev["fixed_med"], ev["fixed_p90"], ev["mid_rms"], ev["surf_med"], ev["surf_p90"], time.time() - t0)
        except Exception as e:
            import traceback; traceback.print_exc()
            msg = "失敗 %r" % (e,)
        print("  %s %-10s %s" % (h, s, msg), flush=True)
        out.append((s, msg))
    return h, out


def cmd_collect(a):
    from multiprocessing import Pool
    heads = a.get("heads", ",".join(M.HEADS_TUNE + M.HEADS_TEST)).split(",")
    srcs = a.get("srcs", ",".join(ALL_SRCS)).split(",")
    os.makedirs(SRCD, exist_ok=True)
    with Pool(int(a.get("procs", 6))) as pool:
        for h, res in pool.imap_unordered(collect_head, [(h, srcs) for h in heads]):
            print("%s 完成：%s" % (h, res), flush=True)


# ---------------------------------------------------------------------------------------------
# 2. 融合（正面 1 mm 深度格）
# ---------------------------------------------------------------------------------------------
FOPT = dict(sig_s=4.0, floor=0.4, k=2.5, ref_sig=5.0, ratio=1.5, fade=8.0, w_band=12.0, ny_x=35.0, srcs=",".join(ALL_SRCS),
            model=1, bias=0, sel="cube", post=0.0)
_GRID = {}


def grid1(dm):
    """1 mm 格（深度格每 2 點取 1）"""
    return dm.xs[::2], dm.zs[::2]


def load_src(s, h):
    p = os.path.join(SRCD, "%s_%s.npz" % (s, h))
    if not os.path.exists(p): return None
    return np.load(p)["D"][::2, ::2].astype(float)


def truth_D(case):
    Va, H = M.head_aligned(case["h"], case["sim"])
    return F.raster_depth(Va, H["T"], case["dm"])[::2, ::2]


def model_D(dm):
    if "Dm" not in _GRID:
        Vm, Tm = M.model_mesh(); _GRID["Dm"] = F.raster_depth(Vm, Tm, dm)[::2, ::2]
    return _GRID["Dm"]


def face_roi(dm, case=None):
    """σ 圖／融合的範圍：模型正面 |x|<60、下巴下 20 mm 到眼上 45 mm"""
    xs, zs = grid1(dm); X, Z = np.meshgrid(xs, zs)
    Dm = model_D(dm)
    return np.isfinite(Dm) & (np.abs(X) < 60) & (Z > dm.zp - 150) & (Z < dm.zp + 45)


ZONES = None


def zone_map(dm):
    """臉部分區（模型座標；用模型的點位）：額、眉、眼窩 R/L、鼻樑、鼻尖鼻翼、頰 R/L、上唇、口、下巴、顎側 R/L、外圍"""
    xs, zs = grid1(dm); X, Z = np.meshgrid(xs, zs)
    mp = M.ctx()["mp"]["points"]; P = lambda n: np.array(mp[n]["xyz"])
    ez = np.mean([P(n)[2] for n in ("eye_in_R", "eye_in_L", "eye_out_R", "eye_out_L")])
    sn, sto = P("sn")[2], P("sto")[2]; ax = abs(P("ala_R")[0]); mx = abs(P("mouth_R")[0]); ox = abs(P("eye_out_R")[0])
    Zn = np.zeros(X.shape, int)   # 0 外圍
    ab = np.abs(X)
    Zn[(Z > ez + 12)] = 1                                                   # 額
    Zn[(Z > ez + 4) & (Z <= ez + 12)] = 2                                   # 眉弓
    Zn[(Z > ez - 10) & (Z <= ez + 4) & (ab > 9) & (ab < ox + 6)] = 3        # 眼窩
    Zn[(Z > sn + 12) & (Z <= ez + 4) & (ab <= 9)] = 4                       # 鼻樑
    Zn[(Z > sn - 2) & (Z <= sn + 12) & (ab <= ax + 4)] = 5                  # 鼻尖鼻翼
    Zn[(Z > sto + 3) & (Z <= sn - 2) & (ab <= mx + 3)] = 6                  # 上唇
    Zn[(Z > sto - 10) & (Z <= sto + 3) & (ab <= mx + 3)] = 7                # 口
    Zn[(Z <= sto - 10) & (ab <= mx + 8)] = 8                                # 下巴
    chk = (Zn == 0) & (Z <= ez - 10) & (Z > sto - 10) & (ab > 9)
    Zn[chk] = 9                                                             # 頰
    Zn[(Zn == 0) & (Z <= sto - 10)] = 10                                    # 顎側
    Zn[(Zn == 3) & (Z <= ez - 10)] = 9
    Zn[(ab > ox + 18) & (Z > sto - 10)] = 11                                # 側面（顴弓外、耳前）
    return Zn


def sigma_maps(srcs, o, verbose=True, exclude=None):
    """調整組 t01～t08：每個來源的誤差平方 → 平滑（σ_s mm）→ σ 圖；另外按分區統計（報告用）"""
    rows = {}
    errs = {s: [] for s in srcs + ["model"]}
    dm = M.ctx()["dm"]; roi = face_roi(dm); Dm = model_D(dm)
    for h in M.HEADS_TUNE:
        if h == exclude: continue
        case = M.gt_case(h) if ("case_" + h) not in _GRID else _GRID["case_" + h]
        _GRID["case_" + h] = case
        Dt = truth_D(case); ok = roi & np.isfinite(Dt) & (Dt > Dm - 25)
        for s in srcs + ["model"]:
            D = Dm if s == "model" else load_src(s, h)
            if D is None: continue
            e = np.where(ok & np.isfinite(D) & (np.abs(D - Dt) < 25), D - Dt, np.nan)
            errs[s].append(e)
    Zn = zone_map(dm)
    sig, bias, zt = {}, {}, {}
    for s, L in errs.items():
        if not L: continue
        E = np.stack(L); n = np.isfinite(E).sum(0)
        e2 = np.nansum(E ** 2, 0); e1 = np.nansum(E, 0)
        a = ndi.gaussian_filter(e2, o["sig_s"]); b = ndi.gaussian_filter(n.astype(float), o["sig_s"]); c = ndi.gaussian_filter(e1, o["sig_s"])
        with np.errstate(all="ignore"):
            sig[s] = np.sqrt(np.maximum(a / b, 0)) ; bias[s] = c / b
        sig[s] = np.where(b > 0.5, np.maximum(sig[s], o["floor"]), np.nan); bias[s] = np.where(b > 0.5, bias[s], 0.0)
        zt[s] = {int(z): round(float(np.sqrt(np.nanmean(E[:, Zn == z] ** 2))), 2) for z in range(12) if np.isfinite(E[:, Zn == z]).any()}
    return sig, bias, zt, Zn


def cube_select(Ds, Ss, o):
    """CUBE：每格依 σ 由小到大處理量測；相容（|d−h| ≤ k·√(σ²+σ_h²)）→ 卡爾曼更新該假設，不相容 → 開新假設。
    回傳 每格的假設清單（陣列：值、變異數、支持權重、支持數）"""
    S, H, W = Ds.shape
    order = np.argsort(np.where(np.isfinite(Ss) & np.isfinite(Ds), Ss, np.inf), 0)
    hv = np.full((S, H, W), np.nan); hvar = np.full((S, H, W), np.nan); hw = np.zeros((S, H, W)); hn = np.zeros((S, H, W), int)
    nh = np.zeros((H, W), int)
    ii, jj = np.meshgrid(np.arange(H), np.arange(W), indexing="ij")
    for r in range(S):
        k = order[r]
        d = Ds[k, ii, jj]; sg = Ss[k, ii, jj]
        valid = np.isfinite(d) & np.isfinite(sg)
        # 找最相容的既有假設
        best = np.full((H, W), -1); bestz = np.full((H, W), np.inf)
        for q in range(S):
            act = q < nh
            z = np.abs(d - hv[q]) / np.sqrt(sg ** 2 + hvar[q])
            better = act & valid & (z < bestz)
            best = np.where(better, q, best); bestz = np.where(better, z, bestz)
        upd = valid & (best >= 0) & (bestz <= o["k"])
        new = valid & ~upd
        # 更新
        for q in range(S):
            m = upd & (best == q)
            if not m.any(): continue
            v0, var0 = hv[q][m], hvar[q][m]; w = 1.0 / sg[m] ** 2
            K = var0 / (var0 + sg[m] ** 2)
            hv[q][m] = v0 + K * (d[m] - v0); hvar[q][m] = (1 - K) * var0; hw[q][m] += w; hn[q][m] += 1
        q = nh[new]
        hv[q, ii[new], jj[new]] = d[new]; hvar[q, ii[new], jj[new]] = sg[new] ** 2; hw[q, ii[new], jj[new]] = 1.0 / sg[new] ** 2; hn[q, ii[new], jj[new]] = 1
        nh[new] += 1
    return hv, hvar, hw, hn, nh


def nan_smooth(D, sig):
    m = np.isfinite(D)
    a = ndi.gaussian_filter(np.where(m, D, 0.0), sig); b = ndi.gaussian_filter(m.astype(float), sig)
    with np.errstate(all="ignore"):
        return np.where(b > 0.05, a / b, np.nan)


def disambiguate(hv, hvar, hw, hn, nh, o, ref=None):
    """選假設：支持權重最大的，若第一名／第二名 < ratio（不明確）→ 選最接近鄰近參考面（第一輪結果平滑）"""
    w = np.where(np.isfinite(hv), hw, -1)
    o1 = np.argsort(-w, 0)
    first = np.take_along_axis(hv, o1[:1], 0)[0]; w1 = np.take_along_axis(w, o1[:1], 0)[0]; w2 = np.take_along_axis(w, o1[1:2], 0)[0] if len(hv) > 1 else np.zeros_like(w1)
    if ref is None:
        ref = nan_smooth(first, o["ref_sig"])
    z = np.abs(hv - ref[None]) / np.sqrt(hvar + 0.5 ** 2)
    z = np.where(np.isfinite(hv), z, np.inf)
    near = np.take_along_axis(hv, np.argmin(z, 0)[None], 0)[0]
    amb = (w2 > 0) & (w1 < o["ratio"] * w2)
    out = np.where(amb, near, first)
    info = dict(amb_frac=float(np.mean(amb[np.isfinite(out)])), nh_mean=float(np.mean(nh[nh > 0])), multi_frac=float(np.mean(nh[nh > 0] > 1)))
    return out, info


def fuse_grid(Dsrc, sig, bias, o):
    """Dsrc：{來源: 1 mm 深度格}；回傳融合深度格與附帶資訊"""
    names = [s for s in Dsrc if s in sig]
    Ds = np.stack([Dsrc[s] - (bias[s] if o["bias"] else 0.0) for s in names]); Ss = np.stack([sig[s] for s in names])
    ok = np.isfinite(Ds) & np.isfinite(Ss)
    W = np.where(ok, 1.0 / np.where(ok, Ss, 1) ** 2, 0.0)
    with np.errstate(all="ignore"):
        dem = np.where(W.sum(0) > 0, (np.where(ok, Ds, 0) * W).sum(0) / W.sum(0), np.nan)
        dem_sd = np.where(W.sum(0) > 0, 1 / np.sqrt(W.sum(0)), np.nan)
    if o["sel"] == "dem":
        return dem, dict(names=names, dem_sd=dem_sd)
    hv, hvar, hw, hn, nh = cube_select(Ds, Ss, o)
    out, info = disambiguate(hv, hvar, hw, hn, nh, o)
    if o["sel"] == "cube2":           # 第二輪：參考面＝第一輪結果平滑後再選一次（CUBE 的 locale 法）
        out, info = disambiguate(hv, hvar, hw, hn, nh, o, ref=nan_smooth(out, o["ref_sig"]))
    if o["post"] > 0: out = nan_smooth(out, o["post"])
    info.update(names=names, dem=dem, dem_sd=dem_sd, nh=nh)
    return out, info


def apply_depth(Vm, Tm, Dm, Df, dm, roi, o):
    """模型網格朝前那層頂點沿 Y 推到融合深度（ROI 邊緣 fade mm 內淡出；|x|>ny_x 只動朝前的面）"""
    xs, zs = grid1(dm)
    R = np.where(np.isfinite(Df) & np.isfinite(Dm) & roi, Df - Dm, 0.0)
    wr = np.clip(ndi.distance_transform_edt(roi) / o["fade"], 0, 1)
    R = R * wr
    class _G: pass
    g = _G(); g.xs, g.zs = xs, zs
    x, y, z = Vm[:, 0], Vm[:, 1], Vm[:, 2]
    r = M.sample_grid(R, g, x, z); r = np.nan_to_num(r)
    hm = M.sample_grid(np.where(np.isfinite(Dm), Dm, -1e4), g, x, z); hm = np.nan_to_num(hm, nan=-1e4)
    w = np.clip(1 - (hm - y) / o["w_band"], 0, 1) * (hm > -1e3)
    N = M.vert_normals(Vm, Tm)
    wn = np.clip((N[:, 1] - 0.2) / 0.3, 0, 1)
    w = w * np.where(np.abs(x) > o["ny_x"], wn, 1.0)
    V2 = Vm.copy(); V2[:, 1] += r * w
    return V2


def parse_fopt(s):
    o = dict(FOPT)
    for kv in (s or "").split(","):
        if "=" in kv:
            k, v = kv.split("=", 1)
            o[k] = v if isinstance(FOPT.get(k), str) else float(v)
    return o


def cmd_fuse(a):
    sets = a.get("set", "test")
    heads = M.HEADS_TEST if sets == "test" else M.HEADS_TUNE if sets == "tune" else (M.HEADS_TUNE + M.HEADS_TEST)
    cfgs = a.get("opts", "").split(";")
    dm = M.ctx()["dm"]; roi = face_roi(dm); Dm = model_D(dm)
    Vm, Tm = M.model_mesh()
    res = {}; t0 = time.time()
    cache = {}
    for ci, c in enumerate(cfgs):
        o = parse_fopt(c); srcs = [s for s in o["srcs"].split(",") if s]
        rows = []
        for h in heads:
            ex = h if h in M.HEADS_TUNE else None          # 調整組：留一法（σ 圖不含這顆頭）
            key = (o["sig_s"], o["floor"], o["srcs"], ex)
            if key not in cache: cache[key] = sigma_maps(srcs, o, exclude=ex)
            sig, bias, zt, Zn = cache[key]
            if not o["model"]: sig = {k: v for k, v in sig.items() if k != "model"}
            case = _GRID.get("case_" + h) or M.gt_case(h); _GRID["case_" + h] = case
            Dsrc = {s: load_src(s, h) for s in srcs}; Dsrc = {s: d for s, d in Dsrc.items() if d is not None}
            if o["model"]: Dsrc["model"] = Dm
            Df, info = fuse_grid(Dsrc, sig, bias, o)
            V = apply_depth(Vm, Tm, Dm, Df, dm, roi, o)
            r = M.evaluate(V, Tm, case, "cube"); r["amb"] = info.get("amb_frac"); r["multi"] = info.get("multi_frac")
            rows.append(r)
            if a.get("save") == "1":
                M.save_mesh(os.path.join(OUT, "gt", "%s_%s.npz" % (a.get("tag", "f"), h)), V, Tm)
                np.savez_compressed(os.path.join(OUT, "gt", "%s_%s_grid.npz" % (a.get("tag", "f"), h)), Df=Df.astype(np.float32),
                                    Dt=truth_D(case).astype(np.float32), Dm=Dm.astype(np.float32), nh=info.get("nh", np.zeros(1)),
                                    dem=info.get("dem", Df).astype(np.float32))
        s_ = M.summarize(rows)
        s_["amb"] = round(float(np.mean([r["amb"] or 0 for r in rows])), 3); s_["multi"] = round(float(np.mean([r["multi"] or 0 for r in rows])), 3)
        res[c or "預設"] = dict(summary=s_, rows=rows, opts=o)
        print(M.fmt_row(("%s" % (c or "預設"))[:60], s_), "多假設格 %.0f%% 不明確 %.0f%%  (%.0fs)" % (100 * s_["multi"], 100 * s_["amb"], time.time() - t0), flush=True)
    if a.get("zones") == "1":
        print("分區 RMS（調整組）：", json.dumps(zt, ensure_ascii=False))
        res["_zones"] = zt
    M.jsave(res, os.path.join(OUT, "fuse_%s_%s.json" % (a.get("tag", "f"), sets)))


# ---------------------------------------------------------------------------------------------
# 3. 頂點空間融合（主版本）：所有 ICT 拓樸的來源（m00 變形、ICT 擬合）頂點一對一；切面法用模型法線射線找對應點。
#    深度格版（上面）在「網格 → 深度格 → 推回模型」這一步就損失很多（只能沿 Y 推：鼻底、唇下、眼周跟不上），
#    單獨 ict3dmm 走一趟深度格就從 中線 1.43 變 2.22（調整組）→ 改在頂點上融合（每個頂點一格，σ＝該頂點沿真值法線的誤差）。
# ---------------------------------------------------------------------------------------------
_VX = {}


def model_info():
    if "m" not in _VX:
        H = G.load_head("m00"); V = H["V"].astype(float); T = H["T"]
        N = M.vert_normals(V, T)
        from scipy.spatial import cKDTree
        _VX["m"] = dict(V=V, T=T, N=N, skinT=H["skinT"], kd=cKDTree(V))
    return _VX["m"]


def map_by_rays(Vr, Nr, sel, V, T, lim=20.0):
    """參考頂點 Vr[sel] 沿法線 Nr 打到網格 (V,T) 的最近交點（±lim mm）；沒打到＝nan"""
    from scipy.spatial import cKDTree
    out = np.full_like(Vr, np.nan, dtype=float)
    A, B, C = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    kd = cKDTree((A + B + C) / 3)
    for i in sel:
        o_, n_ = Vr[i], Nr[i]
        cand = kd.query_ball_point(o_, lim + 2.0)
        if not cand: continue
        cand = np.array(cand)
        e1, e2 = B[cand] - A[cand], C[cand] - A[cand]
        pv = np.cross(n_, e2); det = (e1 * pv).sum(1); ok = np.abs(det) > 1e-12
        inv = np.where(ok, 1 / np.where(ok, det, 1), 0); tv = o_ - A[cand]
        u = (tv * pv).sum(1) * inv; q = np.cross(tv, e1); v = (n_[None] * q).sum(1) * inv; t = (e2 * q).sum(1) * inv
        hit = ok & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (np.abs(t) < lim)
        if hit.any():
            tt = t[hit][np.argmin(np.abs(t[hit]))]; out[i] = o_ + tt * n_
    return out


def src_vertices(s, h, case_dm=None):
    """→ (26719,3) 頂點（模型座標）。切面法：從模型頂點沿模型法線找切面網格的交點（±20 mm，最近）；沒打到＝nan"""
    p = os.path.join(SRCD, "%s_%s.npz" % (s, h))
    if not os.path.exists(p): return None
    cp = os.path.join(SRCD, "%s_%s_vx.npy" % (s, h))
    if os.path.exists(cp): return np.load(cp)
    d = np.load(p); V = d["V"].astype(float); mi = model_info()
    if len(V) == len(mi["V"]):
        out = V
    else:
        sel = np.flatnonzero((mi["V"][:, 1] > 40) & (np.abs(mi["V"][:, 0]) < 80))     # 前半顆頭（切面法的後腦是用模板補的）
        out = map_by_rays(mi["V"], mi["N"], sel, V, d["T"])
    np.save(cp, out.astype(np.float32))
    return out


def vkernel(V, idx, rad):
    """稀疏 3D 高斯核（全部頂點 × idx 頂點），列正規化前的權重"""
    key = ("ker", len(idx), rad)
    if key in _VX: return _VX[key]
    from scipy.spatial import cKDTree
    import scipy.sparse as sp
    kd = cKDTree(V[idx]); nb = kd.query_ball_point(V, 2.5 * rad)
    rr, cc, ww = [], [], []
    for i, js in enumerate(nb):
        if not js: continue
        js = np.array(js); w = np.exp(-0.5 * (np.linalg.norm(V[idx[js]] - V[i], axis=1) / rad) ** 2)
        rr.append(np.full(len(js), i)); cc.append(js); ww.append(w)
    K = sp.csr_matrix((np.concatenate(ww), (np.concatenate(rr), np.concatenate(cc))), shape=(len(V), len(idx)))
    _VX[key] = K
    return K


def vsmooth(val, V, idx, rad):
    """頂點值（idx 上；nan＝沒有）→ 3D 高斯平滑（rad mm）到全部頂點"""
    K = vkernel(V, idx, rad)
    ok = np.isfinite(val)
    a = K @ np.where(ok, val, 0.0); b = K @ ok.astype(float)
    with np.errstate(all="ignore"):
        return np.where(b > 1e-6, a / b, np.nan)


def vsigma(srcs, o, exclude=None):
    """調整組：每個來源每個頂點沿真值法線的有號誤差 → σ²、偏差（3D 高斯平滑 sig_s mm）"""
    key = ("vs", tuple(srcs), o["sig_s"], exclude)
    if key in _VX: return _VX[key]
    mi = model_info(); Vm = mi["V"]
    E = {s: [] for s in srcs + ["model"]}
    for h in M.HEADS_TUNE:
        if h == exclude: continue
        case = _GRID.get("case_" + h) or M.gt_case(h); _GRID["case_" + h] = case
        Va, H = M.head_aligned(h, case["sim"]); Nt = M.vert_normals(Va, H["T"])
        for s in srcs + ["model"]:
            Vs = Vm if s == "model" else src_vertices(s, h)
            if Vs is None: continue
            e = ((Vs - Va) * Nt).sum(1)
            E[s].append(np.where(np.abs(e) < 25, e, np.nan))
    skin = np.unique(mi["skinT"]); out = {}
    for s, L in E.items():
        if not L: continue
        A = np.stack(L); n = np.isfinite(A).sum(0)
        with np.errstate(all="ignore"):
            e2 = np.where(n > 0, np.nansum(A ** 2, 0) / np.maximum(n, 1), np.nan); e1 = np.where(n > 0, np.nansum(A, 0) / np.maximum(n, 1), np.nan)
        sm2 = vsmooth(e2[skin], Vm, skin, o["sig_s"]); sm1 = vsmooth(e1[skin], Vm, skin, o["sig_s"])
        out[s] = dict(sig=np.maximum(np.sqrt(sm2), o["floor"]), bias=np.nan_to_num(sm1), raw=np.sqrt(e2), E=A)
    _VX[key] = out
    return out


def vneighbors():
    if "nb" not in _VX:
        mi = model_info(); T = mi["T"]; n = len(mi["V"])
        import scipy.sparse as sp
        E = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
        A = sp.coo_matrix((np.ones(2 * len(E)), (np.r_[E[:, 0], E[:, 1]], np.r_[E[:, 1], E[:, 0]])), shape=(n, n)).tocsr()
        A.data[:] = 1.0
        _VX["nb"] = A
    return _VX["nb"]


def vfuse(Vs, Ss, o):
    """Vs：S×N×3、Ss：S×N（σ）；回傳融合頂點、資訊。dem＝1/σ² 加權平均；cube＝多假設＋鄰點一致"""
    mi = model_info(); Nm = mi["N"]
    ok = np.isfinite(Vs).all(2) & np.isfinite(Ss)
    W = np.where(ok, 1 / np.where(ok, Ss, 1) ** 2, 0)
    dem = (np.where(ok[..., None], Vs, 0) * W[..., None]).sum(0) / np.maximum(W.sum(0), 1e-12)[:, None]
    dem[W.sum(0) <= 0] = np.nan            # 沒有任何來源有 σ 的頂點（眼球內側等）：交給呼叫端退回模型
    if o["sel"] == "dem": return dem, {}
    S, N = Ss.shape
    order = np.argsort(np.where(ok, Ss, np.inf), 0)
    hv = np.full((S, N, 3), np.nan); hvar = np.full((S, N), np.nan); hw = np.zeros((S, N)); nh = np.zeros(N, int)
    ar = np.arange(N)
    for r in range(S):
        k = order[r]; d = Vs[k, ar]; sg = Ss[k, ar]; valid = ok[k, ar]
        best = np.full(N, -1); bz = np.full(N, np.inf)
        for q in range(S):
            act = q < nh
            z = np.abs(((d - hv[q]) * Nm).sum(1)) / np.sqrt(sg ** 2 + hvar[q])
            b = act & valid & (z < bz); best = np.where(b, q, best); bz = np.where(b, z, bz)
        upd = valid & (best >= 0) & (bz <= o["k"]); new = valid & ~upd
        for q in range(S):
            m = upd & (best == q)
            if not m.any(): continue
            K = hvar[q][m] / (hvar[q][m] + sg[m] ** 2)
            hv[q][m] = hv[q][m] + K[:, None] * (d[m] - hv[q][m]); hvar[q][m] = (1 - K) * hvar[q][m]; hw[q][m] += 1 / sg[m] ** 2
        q = nh[new]; hv[q, ar[new]] = d[new]; hvar[q, ar[new]] = sg[new] ** 2; hw[q, ar[new]] = 1 / sg[new] ** 2; nh[new] += 1
    w = np.where(np.isfinite(hvar), hw, -1)
    o1 = np.argsort(-w, 0)
    first = hv[o1[0], ar]; w1 = w[o1[0], ar]; w2 = w[o1[1], ar] if S > 1 else np.zeros(N)
    # 鄰點參考面：第一名的位移（對模型）沿網格鄰點平滑 n 次
    A = vneighbors(); deg = np.asarray(A.sum(1)).ravel()
    disp = np.nan_to_num(first - mi["V"])
    for _ in range(int(o["ref_it"])):
        disp = 0.5 * disp + 0.5 * (A @ disp) / np.maximum(deg, 1)[:, None]
    ref = mi["V"] + disp
    z = np.abs(((hv - ref[None]) * Nm[None]).sum(2)) / np.sqrt(np.where(np.isfinite(hvar), hvar, np.inf) + 0.25)
    near = hv[np.argmin(np.where(np.isfinite(z), z, np.inf), 0), ar]
    amb = (w2 > 0) & (w1 < o["ratio"] * w2)
    out = np.where(amb[:, None], near, first)
    out = np.where(np.isfinite(out).all(1)[:, None], out, dem)
    return out, dict(multi=float(np.mean(nh[nh > 0] > 1)), amb=float(np.mean(amb)), nh=nh)


def vgls(names, Vs, sg, o):
    """相關誤差的最佳線性組合（BLUE／GLS）：每個頂點的來源誤差共變異數 C（調整組逐頂點乘積、3D 高斯平滑、往對角收縮 shrink），
    權重 w = C⁻¹1 / (1ᵀC⁻¹1)。各方法共用同一組相機、同一張剪影 → 誤差高度相關，單純 1/σ² 加權會把同一個錯重複算好幾次。"""
    mi = model_info(); Vm = mi["V"]; skin = np.unique(mi["skinT"])
    key = ("gls", tuple(names), o["sig_s"], id(sg))
    if key not in _VX:
        S = len(names); N = len(Vm)
        C = np.zeros((N, S, S))
        for i in range(S):
            for j in range(i, S):
                Ei, Ej = sg[names[i]]["E"], sg[names[j]]["E"]
                with np.errstate(all="ignore"):
                    pr = np.nanmean(Ei * Ej, 0)
                c = vsmooth(pr[skin], Vm, skin, o["sig_s"])
                C[:, i, j] = c; C[:, j, i] = c
        _VX[key] = C
    C = _VX[key].copy()
    d = np.einsum("nii->ni", C)
    C = (1 - o["shrink"]) * C + o["shrink"] * np.einsum("ni,ij->nij", d, np.eye(len(names)))
    C += np.eye(len(names))[None] * o["floor"] ** 2
    ok = np.isfinite(C).all((1, 2)) & np.isfinite(Vs).all(2).all(0)
    w = np.zeros((len(Vm), len(names)))
    one = np.ones(len(names))
    Ci = np.linalg.inv(np.where(ok[:, None, None], C, np.eye(len(names))[None]))
    a = Ci @ one; w = a / (a @ one)[:, None]
    if o["wclip"] > 0:
        w = np.clip(w, -o["wclip"], None); w = w / w.sum(1, keepdims=True)
    Vf = np.einsum("ns,snk->nk", w, np.nan_to_num(Vs))
    Vf = np.where(ok[:, None], Vf, np.nan)
    return Vf, dict(w=w, wmean={n: round(float(np.mean(w[ok & (Vm[:, 1] > 60), k])), 3) for k, n in enumerate(names)})


VOPT = dict(sig_s=4.0, floor=0.3, k=2.5, ratio=1.5, ref_it=20.0, sel="cube", bias=0, srcs=",".join(ALL_SRCS), model=1, shrink=0.2, wclip=0.0)


def cmd_vfuse(a):
    sets = a.get("set", "test")
    heads = M.HEADS_TEST if sets == "test" else M.HEADS_TUNE
    if a.get("heads"): heads = a["heads"].split(",")
    mi = model_info(); Vm, Tm = mi["V"], mi["T"]
    res = {}; t0 = time.time()
    for c in a.get("opts", "").split(";"):
        o = dict(VOPT)
        for kv in c.split(","):
            if "=" in kv:
                k, v = kv.split("=", 1); o[k] = v if isinstance(VOPT.get(k), str) else float(v)
        srcs = [s for s in o["srcs"].split(",") if s]
        rows = []
        for h in heads:
            ex = h if h in M.HEADS_TUNE else None
            sg = vsigma(srcs, o, exclude=ex)
            case = get_case(h)
            names = [s for s in srcs + (["model"] if o["model"] else []) if s in sg]
            Vs, Ss = [], []
            for s in names:
                V = Vm if s == "model" else src_vertices(s, h)
                if o["bias"]: V = V - sg[s]["bias"][:, None] * mi["N"]
                Vs.append(V); Ss.append(sg[s]["sig"])
            if o["sel"] == "gls":
                Vf, info = vgls(names, np.stack(Vs), sg, o)
            else:
                Vf, info = vfuse(np.stack(Vs), np.stack(Ss), o)
            Vf = np.where(np.isfinite(Vf).all(1)[:, None], Vf, Vm)
            r = M.evaluate(Vf, Tm, case, "vfuse"); r["n_fallback"] = int((np.abs(Vf - Vm).sum(1) == 0).sum()); r["multi"] = info.get("multi"); r["amb"] = info.get("amb"); r["wmean"] = info.get("wmean")
            rows.append(r)
            if a.get("save") == "1":
                M.save_mesh(os.path.join(OUT, "gt", "v%s_%s.npz" % (a.get("tag", "f"), h)), Vf, Tm)
        s_ = M.summarize(rows)
        res[c or "預設"] = dict(summary=s_, rows=rows, opts=o)
        wm = [r["wmean"] for r in rows if r.get("wmean")]
        extra = (" 平均權重(臉) " + json.dumps({k: round(float(np.mean([w[k] for w in wm])), 2) for k in wm[0]}, ensure_ascii=False)) if wm else ""
        print(M.fmt_row((c or "預設")[:60], s_), "(%.0fs)" % (time.time() - t0), extra, flush=True)
    M.jsave(res, os.path.join(OUT, "vfuse_%s_%s.json" % (a.get("tag", "f"), sets)))


# ---------------------------------------------------------------------------------------------
# 4. TSDF 3D 版（KinectFusion）：每個來源網格 → 截斷符號距離場（1.5 mm 體素），權重＝該來源在最近頂點的 1/σ²；
#    模型 m00 當很弱的全域預設（沒有來源覆蓋的體素用它的符號）；marching cubes 取 0 等值面 → 整顆頭（含耳朵、後腦）
# ---------------------------------------------------------------------------------------------
def mesh_samples(V, T):
    A, B, C = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    n = np.cross(B - A, C - A); ln = np.linalg.norm(n, axis=1, keepdims=True); n = n / np.maximum(ln, 1e-12)
    Nv = M.vert_normals(V, T)
    P = np.vstack([V[np.unique(T)], (A + B + C) / 3, (A + B) / 2, (B + C) / 2, (C + A) / 2])
    Nn = np.vstack([Nv[np.unique(T)], n, (n + 0) , n, n])
    vid = np.r_[np.unique(T), T[:, 0], T[:, 0], T[:, 1], T[:, 2]]
    return P, Nn, vid


def sdf_of(V, T, Q, trunc):
    from scipy.spatial import cKDTree
    P, Nn, vid = mesh_samples(V, T)
    d, i = cKDTree(P).query(Q, distance_upper_bound=trunc if trunc else np.inf, workers=4)
    ok = np.isfinite(d)
    sd = np.full(len(Q), np.nan); ii = np.where(ok, i, 0)
    sd[ok] = ((Q[ok] - P[ii[ok]]) * Nn[ii[ok]]).sum(1)
    if trunc: sd = np.clip(sd, -trunc, trunc)
    return sd, np.where(ok, vid[ii], -1)


def tsdf_fuse(meshes, o, vox=1.5):
    """meshes：[(V, T, σ_per_model_vertex 或 None, 是否 ICT 拓樸)]；回傳 marching cubes 網格"""
    from skimage.measure import marching_cubes
    mi = model_info(); Vm = mi["V"]
    sk = np.unique(mi["skinT"])
    lo = Vm[sk].min(0) - 6; hi = Vm[sk].max(0) + 6
    lo[2] = max(lo[2], M.ctx()["dm"].zp - 175)
    xs, ys, zs = [np.arange(lo[k], hi[k], vox) for k in range(3)]
    Q = np.stack(np.meshgrid(xs, ys, zs, indexing="ij"), -1).reshape(-1, 3)
    Tm_sk = mi["T"]
    sd0, _ = sdf_of(Vm, Tm_sk, Q, None)
    num = 1e-3 * np.clip(sd0, -o["trunc"], o["trunc"]); den = np.full(len(Q), 1e-3)
    from scipy.spatial import cKDTree
    kdm = mi["kd"]
    for V, T, sig, same in meshes:
        sd, vid = sdf_of(V, T, Q, o["trunc"])
        ok = np.isfinite(sd)
        if sig is None:
            w = np.ones(ok.sum())
        else:
            if same: idx = vid[ok]
            else: idx = kdm.query(Q[ok])[1]
            w = 1.0 / np.maximum(sig[idx], o["floor"]) ** 2
            w = np.where(np.isfinite(w), w, 1.0 / 9.0)
        # 表面後方超過 trunc/2 的負值權重降低（KinectFusion 的「只信表面附近」）
        if o["backw"] < 1: w = w * np.where(sd[ok] < -o["trunc"] * 0.5, o["backw"], 1.0)
        num[ok] += w * sd[ok]; den[ok] += w
    D = (num / den).reshape(len(xs), len(ys), len(zs))
    verts, faces, _, _ = marching_cubes(D, 0.0, spacing=(vox, vox, vox))
    verts = verts + lo[None]
    # marching cubes 的面朝向：法線要朝外（SDF 正＝外）
    return verts, faces.astype(np.int32)


TOPT = dict(trunc=6.0, floor=0.3, sig_s=4.0, srcs=",".join(ALL_SRCS), w="sig", vox=1.5, backw=1.0)


def cmd_tsdf(a):
    sets = a.get("set", "test"); heads = M.HEADS_TEST if sets == "test" else M.HEADS_TUNE
    if a.get("heads"): heads = a["heads"].split(",")
    res = {}; t0 = time.time()
    for c in a.get("opts", "").split(";"):
        o = dict(TOPT)
        for kv in c.split(","):
            if "=" in kv:
                k, v = kv.split("=", 1); o[k] = v if isinstance(TOPT.get(k), str) else float(v)
        srcs = [s for s in o["srcs"].split(",") if s]
        rows = []
        for h in heads:
            ex = h if h in M.HEADS_TUNE else None
            sg = vsigma(srcs, dict(VOPT, sig_s=o["sig_s"], floor=o["floor"]), exclude=ex)
            case = _GRID.get("case_" + h) or M.gt_case(h); _GRID["case_" + h] = case
            meshes = []
            for s in srcs:
                d = np.load(os.path.join(SRCD, "%s_%s.npz" % (s, h)))
                V, T = d["V"].astype(float), d["T"]
                same = len(V) == len(model_info()["V"])
                meshes.append((V, T, sg[s]["sig"] if o["w"] == "sig" else None, same))
            Vf, Tf = tsdf_fuse(meshes, o, o["vox"])
            r = M.evaluate(Vf, Tf, case, "tsdf"); rows.append(r)
            print("   %s 固定 %.2f/%.2f 中線 %.2f 面 %.2f/%.2f (%.0fs)" % (h, r["fixed_med"], r["fixed_p90"], r["mid_rms"], r["surf_med"], r["surf_p90"], time.time() - t0), flush=True)
            if a.get("save") == "1":
                M.save_mesh(os.path.join(OUT, "gt", "tsdf_%s_%s.npz" % (a.get("tag", "f"), h)), Vf, Tf)
        s_ = M.summarize(rows); res[c or "預設"] = dict(summary=s_, rows=rows, opts=o)
        print(M.fmt_row("tsdf " + (c or "預設")[:50], s_), flush=True)
    M.jsave(res, os.path.join(OUT, "tsdf_%s_%s.json" % (a.get("tag", "f"), sets)))


HERO_SRC = dict(krig="krig/hero.npz", ict3dmm="ict3dmm/hero.npz", featcurve="featcurve-rubbersheet/hero/hero_lap.npz",
                pn="profile-network/hero_mesh.npz", hv="human-variation/hero.npz", btin="breakline-tin/hero/hero_RS-front.npz",
                hillshade="hillshade/hero_hillshade.npz", slice="face_slice_hero_L2.npz")


def cmd_hero(a):
    """主角：各方法的主角網格 → 主角正面 1 mm 深度格；σ 圖（標準答案調整組，全 8 顆）用 gauge 點相似變換搬到主角座標；
    融合 → 推主角正式 MPFB 頭（拓樸、UV 不變）"""
    o = parse_fopt(a.get("opts", "")); srcs = [s for s in o["srcs"].split(",") if s]
    sig, bias, zt, Zn = sigma_maps(srcs, o)
    C = M.ctx(); dmg = C["dm"]; xg, zg = grid1(dmg)
    hc = M.hero_case(); dm = hc["dm"]; xs, zs = grid1(dm)
    Vh, Th = M.hero_head_mesh()
    Dh = F.raster_depth(Vh, Th, dm)[::2, ::2]
    # 主角 → 標準答案模型座標（gauge 點）
    mpg = C["mp"]["points"]; mph = hc["mp"]["points"]
    gn = [n for n in F.GAUGE if n in mpg and n in mph]
    s_, R_, t_ = F.umeyama(np.array([mph[n]["xyz"] for n in gn]), np.array([mpg[n]["xyz"] for n in gn]))
    X, Z = np.meshgrid(xs, zs)
    P = np.stack([X, np.nan_to_num(Dh, nan=float(np.nanmedian(Dh))), Z], -1).reshape(-1, 3)
    Q = (s_ * (R_ @ P.T)).T + t_
    class _G: pass
    gg = _G(); gg.xs, gg.zs = xg, zg
    tr = lambda A: M.sample_grid(A, gg, Q[:, 0], Q[:, 2]).reshape(X.shape)
    sigh = {k: tr(v) for k, v in sig.items()}; biash = {k: np.nan_to_num(tr(v)) for k, v in bias.items()}
    Dsrc, info_src = {}, {}
    roi = np.isfinite(Dh) & (np.abs(X) < 60) & (Z > dm.zp - 150) & (Z < dm.zp + 45)
    for s in srcs:
        p = os.path.join(M.FM, "out", HERO_SRC[s])
        if not os.path.exists(p): print("沒有主角結果：", s, p); continue
        d = np.load(p); V = d["V"].astype(float); T = d["T"]
        if "TP" in d.files and s in ("ict3dmm", "hv"):
            T = T[np.isin(d["TP"], ["face", "head", "eyeL", "eyeR"])]
        D = F.raster_depth(V, T, dm)[::2, ::2]
        dd = (D - Dh)[roi & np.isfinite(D)]
        info_src[s] = dict(med=round(float(np.median(dd)), 2), mad=round(float(np.median(np.abs(dd))), 2), cover=round(float(np.isfinite(D[roi]).mean()), 3))
        Dsrc[s] = D
    Dsrc["model"] = Dh
    print("各來源 vs 主角模型 ΔY（中位／|中位|／涵蓋）", json.dumps(info_src, ensure_ascii=False))
    res = {}
    for sel in ("dem", "cube"):
        oo = dict(o, sel=sel)
        Df, info = fuse_grid(Dsrc, sigh, biash, oo)
        _GRID["Dm"] = Dh
        V2 = apply_depth(Vh, Th, Dh, Df, dm, roi, oo)
        od = os.path.join(OUT, "hero"); os.makedirs(od, exist_ok=True)
        M.save_mesh(os.path.join(od, "hero_%s.npz" % sel), V2, Th)
        np.savez_compressed(os.path.join(od, "hero_%s_grid.npz" % sel), Df=Df.astype(np.float32), Dh=Dh.astype(np.float32), xs=xs, zs=zs,
                            nh=info.get("nh", np.zeros(1)), dem_sd=info["dem_sd"].astype(np.float32),
                            **{"D_" + k: v.astype(np.float32) for k, v in Dsrc.items()}, **{"S_" + k: v.astype(np.float32) for k, v in sigh.items()})
        dY = (V2 - Vh)[:, 1]
        res[sel] = dict(dY_min=round(float(dY.min()), 2), dY_max=round(float(dY.max()), 2), dY_absmed=round(float(np.median(np.abs(dY[dY != 0]))), 2),
                        multi=info.get("multi_frac"), amb=info.get("amb_frac"))
        print(sel, res[sel])
    M.jsave(dict(src=info_src, res=res, opts=o, zones=zt), os.path.join(OUT, "hero", "hero_info.json"))


def cmd_herov(a):
    """主角（頂點版）：主角正式 MPFB 頭每個頂點沿自己的法線打到各來源主角網格 → 每頂點一組量測；
    σ／共變異數：標準答案 8 顆調整頭算的（ICT m00 頂點），用 gauge 點相似變換＋最近頂點搬到主角頭。"""
    o = dict(VOPT)
    for kv in a.get("opts", "").split(","):
        if "=" in kv:
            k, v = kv.split("=", 1); o[k] = v if isinstance(VOPT.get(k), str) else float(v)
    srcs = [s for s in o["srcs"].split(",") if s]
    sg = vsigma(srcs, o)
    mi = model_info(); C = M.ctx(); hc = M.hero_case()
    Vh, Th = M.hero_head_mesh(); Nh = M.vert_normals(Vh, Th)
    mpg = C["mp"]["points"]; mph = hc["mp"]["points"]
    gn = [n for n in F.GAUGE if n in mpg and n in mph]
    s_, R_, t_ = F.umeyama(np.array([mph[n]["xyz"] for n in gn]), np.array([mpg[n]["xyz"] for n in gn]))
    Qh = (s_ * (R_ @ Vh.T)).T + t_                       # 主角頂點 → 標準答案模型座標
    near = mi["kd"].query(Qh)[1]
    dz = Vh[:, 2] - np.mean([mph[n]["xyz"][2] for n in ("eye_in_R", "eye_in_L")])
    sel = np.flatnonzero((Nh[:, 1] > -0.3) & (np.abs(Vh[:, 0]) < 80) & (dz > -150) & (dz < 70))
    names, Vs, Ss, info_src = [], [], [], {}
    for s in srcs:
        p = os.path.join(M.FM, "out", HERO_SRC[s])
        if not os.path.exists(p): print("沒有主角結果：", s); continue
        d = np.load(p); V = d["V"].astype(float); T = d["T"]
        if "TP" in d.files and s in ("ict3dmm", "hv"):
            T = T[np.isin(d["TP"], ["face", "head", "eyeL", "eyeR"])]
        X = map_by_rays(Vh, Nh, sel, V, T)
        dn = ((X - Vh) * Nh).sum(1)[sel]
        info_src[s] = dict(med=round(float(np.nanmedian(dn)), 2), absmed=round(float(np.nanmedian(np.abs(dn))), 2), hit=round(float(np.isfinite(dn).mean()), 3))
        names.append(s); Vs.append(X); Ss.append(sg[s]["sig"][near])
    if o["model"]:
        names.append("model"); Vs.append(Vh.copy()); Ss.append(sg["model"]["sig"][near])
    print("各來源 vs 主角頭（沿法線 中位／|中位|／打到比例）", json.dumps(info_src, ensure_ascii=False), flush=True)
    Vs = np.stack(Vs); Ss = np.stack(Ss)
    od = os.path.join(OUT, "hero"); os.makedirs(od, exist_ok=True)
    res = {}
    for sel_ in a.get("sels", "dem,cube,gls").split(","):
        oo = dict(o, sel=sel_)
        if sel_ == "gls":
            Cg = None
            _ = vgls(names, np.stack([mi["V"]] * len(names)), sg, oo)        # 建共變異數快取（標準答案模型頂點）
            key = [k for k in _VX if isinstance(k, tuple) and k[0] == "gls" and k[1] == tuple(names)][0]
            Cm = _VX[key][near]
            Cm = (1 - oo["shrink"]) * Cm + oo["shrink"] * np.einsum("ni,ij->nij", np.einsum("nii->ni", Cm), np.eye(len(names))) + np.eye(len(names))[None] * oo["floor"] ** 2
            ok = np.isfinite(Cm).all((1, 2)) & np.isfinite(Vs).all(2).all(0)
            Ci = np.linalg.inv(np.where(ok[:, None, None], Cm, np.eye(len(names))[None]))
            one = np.ones(len(names)); aa = Ci @ one; w = aa / (aa @ one)[:, None]
            # 有來源沒打到的頂點：退回 1/σ² 加權（只用有值的來源）
            W2 = np.nan_to_num(np.where(np.isfinite(Vs).all(2), 1 / Ss ** 2, 0)).T
            if oo["wclip"] > 0:
                w = np.clip(w, -oo["wclip"], None); w = w / w.sum(1, keepdims=True)
            w = np.where(ok[:, None], w, W2 / np.maximum(W2.sum(1, keepdims=True), 1e-12))
            Vf = np.einsum("ns,snk->nk", w, np.nan_to_num(Vs))
            Vf[W2.sum(1) <= 0] = np.nan
            inf = dict(wmean={n: round(float(np.nanmean(w[sel, k])), 3) for k, n in enumerate(names)})
        else:
            # vfuse 用的是「模型頂點的法線」；這裡換成主角頭（暫時替換 model_info）
            keep = _VX["m"]; _VX["m"] = dict(keep, V=Vh, N=Nh, T=Th, skinT=Th)
            _VX.pop("nb", None)
            try:
                Vf, inf = vfuse(Vs, Ss, oo)
            finally:
                _VX["m"] = keep; _VX.pop("nb", None)
            inf = {k: v for k, v in inf.items() if k != "nh"}
        Vf = np.where(np.isfinite(Vf).all(1)[:, None], Vf, Vh)
        # 只改選取區，邊緣 10 mm 淡出
        from scipy.spatial import cKDTree
        out_v = np.setdiff1d(np.arange(len(Vh)), sel)
        dist = cKDTree(Vh[out_v]).query(Vh)[0] if len(out_v) else np.full(len(Vh), 99.0)
        fw = np.clip(dist / 10.0, 0, 1); fw = fw * fw * (3 - 2 * fw)
        V2 = Vh + (Vf - Vh) * fw[:, None]
        M.save_mesh(os.path.join(od, "hero_v%s.npz" % sel_), V2, Th)
        dn = ((V2 - Vh) * Nh).sum(1)
        res[sel_] = dict(dn_min=round(float(dn.min()), 2), dn_max=round(float(dn.max()), 2), dn_absmed_sel=round(float(np.median(np.abs(dn[sel]))), 2), **inf)
        print(sel_, json.dumps(res[sel_], ensure_ascii=False), flush=True)
    M.jsave(dict(src=info_src, res=res, opts=o, names=names), os.path.join(od, "hero_v_info.json"))


def cmd_figdata(a):
    """網頁過程圖用的資料（本機畫圖）：模型網格、各來源 σ（調整組）、v01 各來源／融合沿真值法線誤差、CUBE 假設數、GLS 權重、VCE 基底與誤差"""
    h = a.get("head", "v01")
    srcs = ALL_SRCS
    o = dict(VOPT)
    sg = vsigma(srcs, o)
    mi = model_info(); Vm, Tm = mi["V"], mi["T"]
    case = get_case(h)
    Va, H = M.head_aligned(h, case["sim"]); Nt = M.vert_normals(Va, H["T"])
    D = dict(V=Vm.astype(np.float32), T=Tm.astype(np.int32), skin=np.unique(mi["skinT"]).astype(np.int32), names=np.array(srcs + ["model"]))
    for s in srcs + ["model"]:
        D["sig_" + s] = sg[s]["sig"].astype(np.float32)
        Vs = Vm if s == "model" else src_vertices(s, h)
        D["err_" + s] = ((Vs - Va) * Nt).sum(1).astype(np.float32)
    names = srcs + ["model"]
    Vs = np.stack([Vm if s == "model" else src_vertices(s, h) for s in names]); Ss = np.stack([sg[s]["sig"] for s in names])
    Vf, info = vfuse(Vs, Ss, dict(o, sel="cube")); D["nh"] = info["nh"].astype(np.int16); D["err_cube"] = ((Vf - Va) * Nt).sum(1).astype(np.float32)
    Vd, _ = vfuse(Vs, Ss, dict(o, sel="dem")); D["err_dem"] = ((Vd - Va) * Nt).sum(1).astype(np.float32)
    o8 = dict(o, sig_s=8.0, sel="gls"); sg8 = vsigma(srcs, o8)
    Vg, ig = vgls(names, Vs, sg8, o8); D["err_gls"] = ((Vg - Va) * Nt).sum(1).astype(np.float32); D["w_gls"] = ig["w"].astype(np.float32)
    # VCE 結果（有存網格的話）
    vd = os.path.join(M.FM, "out", "vce-joint", "gt")
    if os.path.isdir(vd):
        for f in sorted(os.listdir(vd)):
            if f.endswith("_%s.npz" % h):
                Vv = np.load(os.path.join(vd, f))["V"].astype(float)
                if len(Vv) == len(Vm): D["vce_" + f[:-4].replace("_" + h, "")] = ((Vv - Va) * Nt).sum(1).astype(np.float32)
    try:
        sys.path.insert(0, SRC_DIR)
        VJ = mod("vce", "face_more_vce-joint.py")
        Bs = VJ.basis(VJ.parse_opts("")); D["vce_modes"] = Bs["B"][[1, 16, 61, 199], :, 1].astype(np.float32)        # 第 1、6、21、67 個特徵向量的 Y 分量
        D["vce_vals"] = Bs["vals"].astype(np.float32)
    except Exception as e:
        print("vce 基底略過", e)
    np.savez_compressed(os.path.join(OUT, "figdata_%s.npz" % h), **D)
    print("ok", list(D))


def cmd_srcsum(a):
    """各來源（收集時存的 evaluate）在調整組／驗收組的平均"""
    out = {}
    for st, hs in (("tune", M.HEADS_TUNE), ("test", M.HEADS_TEST)):
        for s in ALL_SRCS:
            rows = [json.load(open(os.path.join(SRCD, "%s_%s.json" % (s, h)), encoding="utf-8")) for h in hs if os.path.exists(os.path.join(SRCD, "%s_%s.json" % (s, h)))]
            if not rows: continue
            sm = M.summarize(rows); out["%s/%s" % (st, s)] = sm
            print(M.fmt_row("%s/%s" % (st, s), sm))
    M.jsave(out, os.path.join(OUT, "src_summary.json"))


def parse(argv):
    a = {}; it = iter(argv)
    for k in it:
        if k.startswith("--"): a[k[2:]] = next(it)
    return a


if __name__ == "__main__":
    cmd = sys.argv[1]; a = parse(sys.argv[2:])
    dict(collect=cmd_collect, fuse=cmd_fuse, srcsum=cmd_srcsum, hero=cmd_hero, vfuse=cmd_vfuse, tsdf=cmd_tsdf, herov=cmd_herov, figdata=cmd_figdata)[cmd](a)
