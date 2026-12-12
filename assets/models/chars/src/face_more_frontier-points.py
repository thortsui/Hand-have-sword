# 方法 frontier-points：前沿點（Cipolla & Giblin）當新測站，加進 krig 的殘差克利金（第 1 批，2026-12-12，Claude）
#   ① 6 對視角（正、3/4 左、3/4 右、側兩兩配），弱透視下每對的極平面全部平行，法線 n＝normalize(d1×d2)。
#      兩張剪影上 n·X 的區域極值（外法線跟 n 的投影平行）就是曲面法線 ∥ n 的點；兩張的 n·X 相同（容許 tol）→ 同一個表面點，
#      兩條射線三角測量。其他視角投影要落在剪影內。
#   ② σ：兩台相機各擾動（旋轉 0.4°、平移 1.5 px、尺度 0.4%）＋像素 1 px，蒙地卡羅 40 次的標準差。
#   ③ 測站：ΔY＝前沿點 Y − 趨勢面 Y(x,z)，σ²＝σY²＋(∂Y/∂z·σz)²＋(∂Y/∂x·σx)²（陡的地方 z 誤差放大），
#      直接加進 face_more_krig.py 的測站（krig 最佳參數 15/8/4＋標點），跟不加的比較。
#   地理對應：大地測量的「切線交會點」——兩個測站對同一山頭的地平線切線交會，交點就是山頂（不需要標記點）。
# 用法：python -X utf8 /fm/src/face_more_frontier-points.py gt --set tune|test [--opts tol=1.5,prom=0.8] | hero
import os, sys, time, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M          # noqa: E402
import face_pointdepth as F       # noqa: E402
import face_more_rimkit as RK     # noqa: E402
import face_more_krig as K        # noqa: E402

KEY = "frontier-points"
OUT = os.path.join(M.FM, "out", KEY)
KP = dict(lx=15.0, lz=8.0, sf=4.0, pts=True)
DEF = dict(tol=1.5, prom=0.8, step=0.5, sigmin=1.0, sigmax=6.0, xmax=60.0)


def fp_stations(fps, Dt, dm, o):
    S, info = [], []
    gz, gx = np.gradient(Dt, dm.zs, dm.xs)
    for f in fps:
        x, y, z = f["X"]
        yt = M.sample_grid(Dt, dm, x, z)
        sx, sy, sz = f["sig"]
        dyz = M.sample_grid(gz, dm, x, z); dyx = M.sample_grid(gx, dm, x, z)
        st = dict(X=f["X"].tolist(), pair=f["pair"], n=f["n"].tolist(), sig=f["sig"].tolist(), used=False, why="")
        if not np.isfinite(yt): st["why"] = "不在正面深度圖"
        elif abs(x) > o["xmax"]: st["why"] = "|x| 太大"
        elif abs(y - yt) > 15: st["why"] = "離趨勢面 >15 mm"
        else:
            sg = float(np.sqrt(sy ** 2 + (np.nan_to_num(dyz) * sz) ** 2 + (np.nan_to_num(dyx) * sx) ** 2 + 0.5 ** 2))
            if sg > o["sigmax"]: st["why"] = "σ %.1f 太大" % sg
            else:
                S.append((x, z, y - yt, max(sg, o["sigmin"]), 3)); st.update(used=True, dY=float(y - yt), sigY=sg)
        info.append(st)
    return np.array(S, float).reshape(-1, 5), info


def run_case(case, Vm, Tm, Ts, o):
    Dt = F.raster_depth(Vm, Tm, case["dm"])
    S0 = K.stations(case, Vm, Tm, Dt, pts=KP["pts"])
    fps = RK.frontier_points(case, Vm, Ts, tol_c=o["tol"], prom=o["prom"], step_mm=o["step"])
    Sf, info = fp_stations(fps, Dt, case["dm"], o)
    V0, _, _ = K.apply(Vm, Tm, S0, KP["lx"], KP["lz"], KP["sf"])
    S1 = np.vstack([S0, Sf]) if len(Sf) else S0
    V1, d1, sd1 = K.apply(Vm, Tm, S1, KP["lx"], KP["lz"], KP["sf"])
    return V0, V1, fps, info, S0, Sf


def run_gt(heads, o, tag):
    H = M.G.load_head("m00"); Vm, Tm, Ts = H["V"].astype(float), H["T"], H["skinT"]
    rows0, rows1, allfp = [], [], []; t0 = time.time()
    os.makedirs(OUT, exist_ok=True)
    for h in heads:
        case = M.gt_case(h)
        V0, V1, fps, info, S0, Sf = run_case(case, Vm, Tm, Ts, o)
        # 前沿點本身的誤差：到真值表面（gauge 對齊）的最近距離
        Va, HH = M.head_aligned(h, case["sim"])
        from scipy.spatial import cKDTree
        tr = cKDTree(Va[np.unique(HH["skinT"])])
        for f, st in zip(fps, info):
            st["err_true"] = float(tr.query(f["X"])[0]); st["h"] = h
            st["err_tpl"] = float(f["dtpl"])
        allfp += info
        r0 = M.evaluate(V0, Tm, case, "krig"); r1 = M.evaluate(V1, Tm, case, KEY)
        r1["n_fp"] = len(fps); r1["n_fp_used"] = int(len(Sf))
        rows0.append(r0); rows1.append(r1)
        ev = [i["err_true"] for i in info]
        print("  %s 前沿點 %d（用 %d）真值距離 中 %.2f ‖ krig 固定 %.2f/%.2f 中線 %.2f 面 %.2f/%.2f → +fp 固定 %.2f/%.2f 中線 %.2f 面 %.2f/%.2f (%.0f s)" % (
            h, len(fps), len(Sf), np.median(ev) if ev else np.nan, r0["fixed_med"], r0["fixed_p90"], r0["mid_rms"], r0["surf_med"], r0["surf_p90"],
            r1["fixed_med"], r1["fixed_p90"], r1["mid_rms"], r1["surf_med"], r1["surf_p90"], time.time() - t0), flush=True)
        if h in ("t01", "v01"):
            M.save_mesh(os.path.join(OUT, "gt_%s_%s.npz" % (h, tag)), V1, Tm)
    s0, s1 = M.summarize(rows0), M.summarize(rows1)
    print(M.fmt_row("krig", s0)); print(M.fmt_row("krig+fp", s1))
    ev = np.array([i["err_true"] for i in allfp]); evu = np.array([i["err_true"] for i in allfp if i["used"]])
    fs = dict(n_per_head=len(allfp) / len(heads), used_per_head=len(evu) / len(heads),
              err_med=float(np.median(ev)) if len(ev) else None, err_p90=float(np.quantile(ev, .9)) if len(ev) else None,
              used_err_med=float(np.median(evu)) if len(evu) else None,
              pairs={("%s×%s" % p): sum(1 for i in allfp if tuple(i["pair"]) == p) for p in sorted({tuple(i["pair"]) for i in allfp})},
              why={w: sum(1 for i in allfp if i["why"] == w) for w in sorted({i["why"] for i in allfp})})
    print("前沿點：", fs)
    M.jsave(dict(opts=o, krig=KP, summary_krig=s0, summary=s1, fp_stats=fs, rows=rows1, rows_krig=rows0, fps=allfp, cam=os.environ.get("FM_CAM", "ba")),
            os.path.join(OUT, "eval_%s.json" % tag))


def run_hero(o):
    case = M.hero_case()
    import importlib.util
    sp = importlib.util.spec_from_file_location("rimp", os.path.join(os.path.dirname(os.path.abspath(__file__)), "face_more_rim-poisson.py"))
    RP = importlib.util.module_from_spec(sp); sp.loader.exec_module(RP)
    Vm, Tm, TP, nskin = RP.hero_model()
    Ts = Tm[:nskin]
    Dt = F.raster_depth(Vm, Ts, case["dm"])
    V0, V1, fps, info, S0, Sf = run_case(case, Vm, Ts, Ts, o)
    from scipy.spatial import cKDTree
    ne = np.unique(Tm[nskin:]); sk = np.unique(Ts)
    _, j = cKDTree(Vm[sk]).query(Vm[ne], k=8)
    for V in (V0, V1):
        V[ne] = Vm[ne] + (V[sk][j] - Vm[sk][j]).mean(1)
    od = os.path.join(OUT, "hero"); os.makedirs(od, exist_ok=True)
    M.save_mesh(os.path.join(od, "hero_%s.npz" % KEY), V1, Tm, TP)
    M.save_mesh(os.path.join(od, "hero_krig.npz"), V0, Tm, TP)
    M.save_mesh(os.path.join(od, "hero_model.npz"), Vm, Tm, TP)
    np.save(os.path.join(od, "hero_stations_krig.npy"), S0); np.save(os.path.join(od, "hero_stations_fp.npy"), Sf)
    M.jsave(dict(opts=o, fps=info, uv=[[f["uv"][0].tolist(), f["uv"][1].tolist()] for f in fps], diff_med=float(np.median(np.linalg.norm(V1 - V0, axis=1))),
                 diff_max=float(np.linalg.norm(V1 - V0, axis=1).max())), os.path.join(od, "hero_fp.json"))
    print("hero 前沿點 %d（用 %d）；加前沿點後跟 krig 的差 最大 %.2f mm" % (len(fps), len(Sf), np.linalg.norm(V1 - V0, axis=1).max()))
    for i in info: print("  ", i)


if __name__ == "__main__":
    a = sys.argv[1:]; mode = a[0]; A = {a[i][2:]: a[i + 1] for i in range(1, len(a) - 1, 2)}
    o = dict(DEF)
    for kv in (A.get("opts") or "").split(","):
        if kv:
            k, v = kv.split("="); o[k] = float(v)
    if mode == "gt":
        st = A.get("set", "tune")
        run_gt(A["heads"].split(",") if "heads" in A else (M.HEADS_TUNE if st == "tune" else M.HEADS_TEST), o, A.get("tag", st))
    else:
        run_hero(o)
