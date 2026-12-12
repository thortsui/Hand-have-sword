# 第二顆標準答案頭：LeePerrySmith 掃描頭（CC-BY 3.0，Lee Perry-Smith／triplegangers.com）
#   用途：ICT 標準答案頭本身就在 ICT 身分空間裡，ict3dmm 在 ICT 頭上會偏樂觀；Lee 是真人掃描、不在 ICT 空間 → 公平的外部測試。
#   步驟：
#     prep：讀 Lee GLB → 英雄座標（X＝−x、Y＝z、Z＝y）→ 相似 ICP 對齊到 ICT 中性 m00（臉部）→ 切掉肩膀
#           → 寫假的 gt_work（heads/lee.npz＋truth.json 只含四張 base 相機）給現成的 face_pointdepth_gt_bl.py 算圖（不改那支程式）
#           → 具名點：m00 的 iBUG 頂點投到 Lee 表面最近點（近似；定義不像 ICT 頭那麼準，只當相機標點與參考）。
#     eval：用跟 ICT 頭一樣的流程（標點＋7.6 px 雜訊 → 解相機），三種方法各跑一次。
# 用法：
#   python -X utf8 /fm/src/face_more_lee.py prep          （face-more 容器）
#   Blender（sword-chars-blender 容器）：GT_WORK=/work/facemore/lee_gt blender-run -b --factory-startup --python /work/pointdepth/src/face_pointdepth_gt_bl.py -- --heads lee --renders front,q34L,q34R,side
#   python -X utf8 /fm/src/face_more_lee.py eval
import os, sys, json, zlib, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M
import face_pointdepth as F
import face_pointdepth_gt as G

LEEGT = os.environ.get("LEE_GT", os.path.join(M.FM, "lee_gt"))


def prep():
    from scipy.spatial import cKDTree
    D = M.read_glb("/gt/lee/LeePerrySmith.glb")
    V, T = next(iter(D.values()))
    P = np.stack([-V[:, 0], V[:, 2], V[:, 1]], 1)
    C = M.ctx(); Vm, Tm = M.model_mesh(); H = G.load_head("m00")
    mpts = C["truth"]["heads"]["m00"]["points"]
    # 初始：頭頂→鼻尖距離對齊，鼻尖對鼻尖
    nose_m = np.array(mpts["prn"]); top_m = Vm[:, 2].max()
    i_n = np.argmax(P[:, 1]); top_l = P[:, 2].max()
    s = (top_m - nose_m[2]) / (top_l - P[i_n, 2])
    Q = (P - P[i_n]) * s + nose_m
    face_m = np.unique(H["faceT"])
    sel_m = Vm[face_m]
    zp = np.mean([mpts[k][2] for k in ("eye_in_R", "eye_in_L", "eye_out_R", "eye_out_L")])
    sel_m = sel_m[(np.abs(sel_m[:, 0]) < 60) & (sel_m[:, 2] > zp - 130) & (sel_m[:, 2] < zp + 60) & (sel_m[:, 1] > 60)]
    tree_m = cKDTree(sel_m)
    S = np.eye(4)
    for it in range(30):
        cand = (np.abs(Q[:, 0]) < 60) & (Q[:, 2] > zp - 130) & (Q[:, 2] < zp + 60) & (Q[:, 1] > 60)
        d, j = tree_m.query(Q[cand])
        keep = d < np.quantile(d, 0.9)
        s_, R_, t_ = F.umeyama(Q[cand][keep], sel_m[j[keep]], scale=False)      # 只做剛體：帶縮放的 ICP 會一直縮小（實測發散）
        Q = (s_ * (R_ @ Q.T)).T + t_
        if it % 10 == 0 or it == 29: print("ICP", it, "中位距離 %.2f mm" % np.median(d))
    # 切肩膀
    keepv = Q[:, 2] > zp - 260
    tk = keepv[T].all(1); T2 = T[tk]
    used = np.unique(T2); rm = -np.ones(len(Q), int); rm[used] = np.arange(len(used))
    Vl = Q[used]; Tl = rm[T2]
    # 法線朝外檢查（多數面法線跟「中心→面」同向）
    cen = Vl.mean(0); fc = Vl[Tl].mean(1); fn = np.cross(Vl[Tl[:, 1]] - Vl[Tl[:, 0]], Vl[Tl[:, 2]] - Vl[Tl[:, 0]])
    if ((fn * (fc - cen)).sum(1) > 0).mean() < 0.5: Tl = Tl[:, [0, 2, 1]]
    os.makedirs(os.path.join(LEEGT, "heads"), exist_ok=True)
    TP = np.array(["face"] * len(Tl))
    np.savez_compressed(os.path.join(LEEGT, "heads", "lee.npz"), V=Vl.astype(np.float32), T=Tl, TP=TP, faceT=Tl, skinT=Tl,
                        prof_z=np.zeros(1), prof_y=np.zeros(1))
    # 具名點：m00 的點投到 Lee 表面（最近頂點的附近平均）
    tl = cKDTree(Vl)
    pts = {}
    for n, X in mpts.items():
        if X is None: continue
        d, j = tl.query(np.array(X), k=3)
        pts[n] = Vl[j].mean(0).round(3).tolist()
    # 中線點改成 Lee 自己的剖面（|x|≤3 最前 Y）在 m00 點的高度
    zs = np.arange(zp - 160, zp + 80, 0.25)
    prof = np.nanmax([G.mesh_profile(Vl, Tl, zs, x0) for x0 in (-3, -2, -1, -0.01, 1, 2, 3)], axis=0)
    for n in M.MID:
        if n in pts: pts[n] = [0.0, float(np.interp(mpts[n][2], zs, prof)), float(mpts[n][2])]
    truth = dict(_說明="LeePerrySmith 外部測試頭（英雄座標 mm）；具名點是 m00 的點投到 Lee 表面（近似）",
                 heads=dict(lee=dict(points=pts, moles={}, weights=[], set="test")),
                 cams={k: C["truth"]["cams"][k] for k in ("front", "q34L", "q34R", "side")},
                 renders={k: C["truth"]["renders"][k] for k in ("front", "q34L", "q34R", "side")})
    F.jsave(truth, os.path.join(LEEGT, "truth.json"))
    print("Lee 頂點 %d 面 %d；縮放到 m00 臉部" % (len(Vl), len(Tl)))


def lee_case():
    """跟 gt_case 一樣的格式，但頭＝Lee（sim＝單位，因為 Lee 已經對齊在模型座標）"""
    from PIL import Image
    C = M.ctx()
    tr = F.jload(os.path.join(LEEGT, "truth.json"))
    D = np.load(os.path.join(LEEGT, "heads", "lee.npz"))
    H = dict(V=D["V"].astype(float), T=D["T"], faceT=D["T"], skinT=D["T"], TP=D["TP"])
    G._HEAD["lee"] = H
    C["truth"]["heads"]["lee"] = tr["heads"]["lee"]
    rng = np.random.default_rng(zlib.crc32(b"lee|base|0"))
    lab, cams_true, Tt = G.make_labels("lee", C["truth"], "base", rng, dict(avg2="1"), C["pat"], C["L0"])
    # 跟 ICT 頭一樣：真值用 gauge 點（眼角、鼻翼、嘴角、sn）相似對齊到模型座標（BA 相機的座標系就是這樣定的）
    gn = [n for n in F.GAUGE if n in Tt and n in C["mp"]["points"]]
    sim = F.umeyama(np.array([Tt[n] for n in gn]), np.array([C["mp"]["points"][n]["xyz"] for n in gn]))
    imgs = {}
    for v in F.VIEWS:
        im = np.asarray(Image.open(os.path.join(LEEGT, "render", "lee", v + ".png")).convert("RGBA")).astype(float)
        a = im[..., 3:4] / 255.0
        imgs[v] = im[..., :3] * a + G.BG * (1 - a)
    # 側面剪影（跟 G.silhouette_from_render 同一套，只是讀 Lee 的算圖）
    d = np.abs(imgs["side"] - G.BG).sum(2); thr = 40.0
    vs = np.arange(d.shape[0]); us = np.full(len(vs), np.nan)
    for k in vs:
        idx = np.flatnonzero(d[k, :1400] > thr)
        if len(idx) == 0: continue
        u = int(idx.max())
        us[k] = u + 0.5 + ((d[k, u] - thr) / max(d[k, u] - d[k, u + 1], 1e-6) if d[k, u] > thr >= d[k, u + 1] else 0.5)
    F._SIL["side"] = (vs, us, np.zeros(len(vs), bool)); F.PERSP_F = None
    cams0 = F.audit_cams(lab, C["mp"])
    cams = F.ba(lab, C["mp"], list(F.VIEWS), cams0, G.ba_opts(dict(avg2="1"), C["dm"]))["cams"]
    mode = os.environ.get("FM_CAM", "ba")
    if mode == "true":          # 參考：算圖真相機、真值不對齊
        cams = {v: dict(R=c["R"], s=c["s"], t=c["t"]) for v, c in cams_true.items()}; sim = (1.0, np.eye(3), np.zeros(3))
    return dict(h="lee", imgs=imgs, cams=cams, cams_true=cams_true, lab=lab, sim=sim, mp=C["mp"], dm=C["dm"], bg=G.BG, cam_mode=mode)


def run_eval(which):
    import face_more_hull as HU, face_more_ict3dmm as IC, face_more_krig as KR
    case = lee_case()
    out = {}
    Vm, Tm = M.model_mesh()
    out["model"] = M.evaluate(Vm, Tm, case, "m00")
    if "hull" in which:
        occ, xs, ys, zs, _ = HU.carve(case, 1.0)
        V, T = HU.mesh_of(occ, xs, ys, zs, 1.0)
        out["hull"] = M.evaluate(V, T, case, "hull")
        Vc, Tc = HU.carve_model(V, T, case); out["hull_model"] = M.evaluate(Vc, Tc, case, "hull_model")
        M.save_mesh(os.path.join(M.FM, "out", "hull", "lee.npz"), V, T)
    if "ict3dmm" in which:
        for tag, o in (("ict3dmm", dict(sigsil=15.0)), ("ict3dmm_lmonly", dict(use_sil=False))):
            res = IC.fit(case, gauge=case["cam_mode"] != "true", camref=case["cam_mode"] != "true", **o)
            out[tag] = M.evaluate(res["V"], res["T"], case, tag)
            if tag == "ict3dmm": M.save_mesh(os.path.join(M.FM, "out", "ict3dmm", "lee.npz"), res["V"], res["T"], res["TP"])
    if "krig" in which:
        P = json.load(open(os.path.join(M.FM, "out", "krig", "best.json")))
        V, S, d, sd = KR.run_case(case, Vm, Tm, P)
        out["krig"] = M.evaluate(V, Tm, case, "krig")
        M.save_mesh(os.path.join(M.FM, "out", "krig", "lee.npz"), V, Tm)
    for k, r in out.items():
        print(M.fmt_row(k, {kk: r.get(kk, float("nan")) for kk in r}))
    M.jsave(out, os.path.join(M.FM, "out", "lee_eval_%s_%s.json" % (case["cam_mode"], "_".join(which))))


if __name__ == "__main__":
    if sys.argv[1] == "prep": prep()
    else: run_eval(sys.argv[2].split(",") if len(sys.argv) > 2 else ["hull", "ict3dmm", "krig"])
