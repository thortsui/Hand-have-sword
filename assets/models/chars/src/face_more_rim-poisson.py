# 方法 rim-poisson：輪廓生成線（rim）切平面＋差分 Poisson（第 1 批「剪影的微分幾何」，2026-12-12，Claude）
#   ① 每張照片的剪影輪廓等弧長取樣（1 mm），算 2D 切線／外法線。
#   ② 3D 法線＝Rᵀ[n2, 0]（⊥ 視線、⊥ 剪影切線），方向朝外。
#   ③ 深度：射線上取「模板最外 rim」的深度當初值；之後每輪用重建後的網格重新找 rim（反覆 it 輪）。
#   ④ Poisson（自己寫的 DST 解法）：模板頂點＋法線當低權重先驗（約束點附近 rad mm 內權重漸弱），rim 點加法線當高權重；
#      用「差分 Poisson」把結果套回模板拓樸（見 face_more_rimkit.py）。
#   地理對應：rim＝山脊線的「坡向＋位置」測量（像地形測量的斷線，但帶坡向），Poisson＝由坡向場積分成高程（像由坡度積分 DEM）。
# 用法（DGX face-more 容器，或本機設 PD_SRC／FM_WORK）：
#   python -X utf8 /fm/src/face_more_rim-poisson.py gt --set tune|test [--opts it=3,rad=8,wr=4,views=front+q34L+q34R+side] [--tag x]
#   python -X utf8 /fm/src/face_more_rim-poisson.py hero [--opts ...]
#   opts 另有：inner=1（加內部遮擋輪廓＝inner-contours）、outer=0、fp=1（加前沿點）
import os, sys, time, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_gt as M          # noqa: E402
import face_pointdepth as F       # noqa: E402
import face_more_rimkit as RK     # noqa: E402

DEF = dict(it=3, rad=12.0, wr=10.0, h=1.25, sig=1.0, dmax=12.0, smooth=10, views="front+q34L+q34R+side",
           outer=1, inner=0, ivw="q34L+q34R", isearch=12.0, iprior=8.0, irel=2.0, icheek=1, iw=1.0, fp=0, fpw=3.0)


def parse(s):
    o = dict(DEF)
    for kv in (s or "").split(","):
        if not kv: continue
        k, v = kv.split("=")
        o[k] = type(DEF[k])(v) if k in DEF and not isinstance(DEF[k], str) else v
    return o


def skin_tris(kind):
    if kind == "gt":
        H = M.G.load_head("m00")
        return H["V"].astype(float), H["T"], H["skinT"]
    raise ValueError


def build_cons(case, V, Ts, o, log):
    cons = []
    if o["outer"]:
        cs = RK.outer_cons(case, V, Ts, views=tuple(o["views"].split("+")), dmax=o["dmax"])
        cons += cs; log["outer"] = {c["view"]: [len(c["X"]), float(np.median(np.abs(c["dmm"]))) if len(c["X"]) else 0] for c in cs}
    if o["inner"]:
        cs = RK.inner_cons(case, V, Ts, views=tuple(o["ivw"].split("+")), search=o["isearch"], prior=o["iprior"], rel=o["irel"], use_cheek=bool(o["icheek"]))
        for c in cs: c["w"] = o["iw"]
        cons += cs; log["inner"] = {c["view"]: [len(c["X"]), float(np.median(np.abs(c["dmm"]))) if len(c["X"]) else 0] for c in cs}
    if o["fp"]:
        fps = RK.frontier_points(case, V, Ts)
        if fps:
            from scipy.spatial import cKDTree
            Nv = M.vert_normals(V, Ts); used = np.unique(Ts)
            X = np.array([f["X"] for f in fps]); _, j = cKDTree(V[used]).query(X)
            cons.append(dict(view="fp", kind="fp", X0=V[used][j], N0=Nv[used][j], X=X, N=np.array([f["n"] for f in fps]), dmm=np.linalg.norm(X - V[used][j], axis=1), w=o["fpw"]))
        log["fp"] = len(fps)
    return [c for c in cons if len(c["X"])]


def reconstruct(case, V0, Ts, movable, o, verbose=False):
    G = RK.face_grid(o["h"])
    V = V0.copy(); logs = []
    for it in range(int(o["it"])):
        lg = {}
        cons = build_cons(case, V, Ts, o, lg)
        if not cons: break
        V, D, info = RK.diff_poisson(V, Ts, movable, cons, G, rad=o["rad"], wr=o["wr"], sigma_vox=o["sig"], smooth_it=int(o["smooth"]))
        lg["move_med"] = float(np.median(np.abs(D[movable]))); lg["move_max"] = float(np.abs(D).max())
        logs.append(lg)
        if verbose: print("   輪 %d" % it, lg, flush=True)
    return V, logs, cons


def movable_mask(V, Ts, case):
    zme, zp = RK.face_z(case)
    m = np.zeros(len(V), bool); m[np.unique(Ts)] = True
    return m & (V[:, 2] > zme - 25) & (V[:, 2] < zp + 75)


def out_dir(key):
    return os.path.join(M.FM, "out", key)


def run_gt(key, heads, o, tag):
    Vm, Tm, Ts = skin_tris("gt")
    rows = []; t0 = time.time()
    od = out_dir(key); os.makedirs(od, exist_ok=True)
    for h in heads:
        case = M.gt_case(h)
        mv = movable_mask(Vm, Ts, case)
        V, logs, cons = reconstruct(case, Vm, Ts, mv, o)
        r = M.evaluate(V, Tm, case, key); r["log"] = logs
        rows.append(r)
        print("  %s 固定 %.2f/%.2f 中線 %.2f 面 %.2f/%.2f 偏 %+.2f ‖模型 %.2f/%.2f %.2f %.2f/%.2f  %s (%.0f s)" % (
            h, r["fixed_med"], r["fixed_p90"], r["mid_rms"], r["surf_med"], r["surf_p90"], r["surf_bias"], r["model_fixed_med"], r["model_fixed_p90"],
            r["model_mid_rms"], r["model_surf_med"], r["model_surf_p90"], {k: v for k, v in logs[-1].items() if k != "move_max"} if logs else "", time.time() - t0), flush=True)
        if h in ("t01", "v01"):
            M.save_mesh(os.path.join(od, "gt_%s_%s.npz" % (h, tag)), V, Tm)
            np.savez_compressed(os.path.join(od, "gt_%s_%s_cons.npz" % (h, tag)), **{"%s_%s_%s" % (c["kind"], c["view"], k): c[k] for c in cons for k in ("X0", "X", "N", "dmm")})
    s = M.summarize(rows)
    print(M.fmt_row(key + "/" + tag, s), flush=True)
    M.jsave(dict(opts=o, summary=s, rows=rows, cam=os.environ.get("FM_CAM", "ba")), os.path.join(od, "eval_%s.json" % tag))
    with open(os.path.join(od, "rounds.txt"), "a", encoding="utf-8") as f:
        f.write("%s cam=%s opts=%s\n" % (M.fmt_row(tag, s), os.environ.get("FM_CAM", "ba"), o))
    return s


def hero_model():
    Mg = M.read_glb(os.path.join(M.HERO, "01-hero.glb"))
    V, T = Mg["base"]; V = M.gl_to_model(V)
    Ve, Te = Mg["low-poly"]; Ve = M.gl_to_model(Ve)
    keep = V[:, 2] > 1597.5 - 260
    tk = keep[T].all(1); T = T[tk]
    used = np.unique(T); remap = -np.ones(len(V), int); remap[used] = np.arange(len(used))
    V = V[used]; T = remap[T]
    TP = np.array(["face"] * len(T) + ["eyeL"] * len(Te))
    return np.vstack([V, Ve]), np.vstack([T, Te + len(V)]), TP, len(T)


def run_hero(key, o):
    case = M.hero_case()
    Vm, Tm, TP, nskin = hero_model()
    Ts = Tm[:nskin]
    mv = movable_mask(Vm, Ts, case)
    V, logs, cons = reconstruct(case, Vm, Ts, mv, o, verbose=True)
    # 眼球跟著最近皮膚頂點的平均位移走（局部剛體）
    from scipy.spatial import cKDTree
    ne = np.unique(Tm[nskin:]); sk = np.unique(Ts)
    _, j = cKDTree(Vm[sk]).query(Vm[ne], k=8)
    V[ne] = Vm[ne] + (V[sk][j] - Vm[sk][j]).mean(1)
    od = os.path.join(out_dir(key), "hero"); os.makedirs(od, exist_ok=True)
    M.save_mesh(os.path.join(od, "hero_%s.npz" % key), V, Tm, TP)
    M.save_mesh(os.path.join(od, "hero_model.npz"), Vm, Tm, TP)
    np.savez_compressed(os.path.join(od, "hero_cons.npz"), **{"%s_%s_%s" % (c["kind"], c["view"], k): c[k] for c in cons for k in ("X0", "X", "N", "dmm", "uv")})
    dv = np.linalg.norm(V - Vm, axis=1)[:nskin]
    st = dict(opts=o, logs=logs, move_med=float(np.median(dv[mv[:nskin]])), move_p90=float(np.quantile(dv[mv[:nskin]], .9)), move_max=float(dv.max()))
    M.jsave(st, os.path.join(od, "hero_stats.json"))
    print("hero", st, flush=True)


def main(key, defaults=None):
    a = sys.argv[1:]; mode = a[0]; A = {a[i][2:]: a[i + 1] for i in range(1, len(a) - 1, 2)}
    o = parse(defaults or "")
    if A.get("opts"):
        for kv in A["opts"].split(","):
            k, v = kv.split("="); o[k] = type(DEF[k])(v) if not isinstance(DEF[k], str) else v
    if mode == "gt":
        st = A.get("set", "tune")
        heads = A["heads"].split(",") if "heads" in A else (M.HEADS_TUNE if st == "tune" else M.HEADS_TEST)
        run_gt(key, heads, o, A.get("tag", st))
    else:
        run_hero(key, o)


if __name__ == "__main__":
    main("rim-poisson")
