# 法線／凹凸貼圖方法 combo：把其他方法的高度圖疊起來（梯度域非負最小平方，權重在調整組學）
#   目標：Σ_k w_k ∇H_k ≈ ∇D（D＝真值位移；梯度域＝直接對應法線誤差），w ≥ 0（nnls）。每種底網格各學一組權重；
#   Lee 用底網格 G 的權重（拿掉 geo-residual、stat-transfer 的 ICT 部分），主角用底網格 M 的權重。
#   地理對應：多源 DEM 融合裡的「加權疊加」（像 cube-fusion，但是在坡度域、對細節層）。
#   用法：python -X utf8 /fm/src/face_nrm_combo.py [all|tune|test|lee|hero]
import os, sys, json, importlib.util
import numpy as np
from scipy.optimize import nnls
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_nrm_common as N

COMPS = ["geo-residual", "stat-transfer", "unsharp", "sfs-hf", "retinex-sfs", "multi-consensus", "freqsep", "featcurve", "anat-lib"]
_MOD = {}


def comp(name):
    if name not in _MOD:
        sp = importlib.util.spec_from_file_location(name.replace("-", "_"), os.path.join(N.SRC_DIR, "face_nrm_%s.py" % name))
        md = importlib.util.module_from_spec(sp); sp.loader.exec_module(md)
        pf = os.path.join(N.method_dir(name), "params.json")
        prm = N.jload(pf)["params"] if os.path.exists(pf) else md.DEFAULT
        _MOD[name] = (md, prm)
    return _MOD[name]


def comps(C):
    out = []
    for nm in COMPS:
        md, prm = comp(nm)
        pp = dict(prm)
        if C["h"] == "hero" and hasattr(md, "HERO"): pp.update(md.HERO)
        out.append(md.predict(C, pp)[0])
    return np.stack(out)


def grads(C, H):
    m = C["mask"]
    Hf = N.fill_nearest(np.where(C["B"]["m"], H, 0), C["B"]["m"])
    gv, gu = np.gradient(Hf)
    return np.concatenate([gu[m], gv[m]])


def learn():
    f = os.path.join(N.method_dir("combo"), "weights.json")
    W = {}
    for b in ("M", "G"):
        A = []; y = []
        for h in N.HEADS_TUNE:
            C = N.get_case(h, b)
            Hs = comps(C)
            A.append(np.stack([grads(C, Hk) for Hk in Hs], 1)); y.append(grads(C, C["Dtrue"]))
        A = np.concatenate(A); y = np.concatenate(y)
        w, _ = nnls(A, y)
        W[b] = dict(zip(COMPS, [round(float(x), 4) for x in w]))
        print("[combo] 底網格 %s 權重 %s" % (b, json.dumps(W[b], ensure_ascii=False)), flush=True)
    N.jsave(W, f)
    return W


def predict(C, p):
    W = p["W"]
    key = "M" if C["h"] == "hero" else ("G" if C["h"] == "lee" else C["base"])
    w = dict(W[key])
    if C["h"] == "lee":
        w["geo-residual"] = 0.0; w["stat-transfer"] = 0.0
    Hs = comps(C)
    H = sum(w[nm] * Hk for nm, Hk in zip(COMPS, Hs))
    return H, dict(H=H)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    D = N.method_dir("combo"); os.makedirs(D, exist_ok=True)
    if cmd in ("tune", "all"):
        W = learn(); N.jsave(dict(params=dict(W=W)), os.path.join(D, "params.json"))
    W = N.jload(os.path.join(D, "params.json"))["params"]["W"]
    if cmd != "tune":
        N.run_method("combo", predict, dict(W=W), None, argv=["test" if cmd == "all" else cmd] if cmd != "all" else ["test"])
        if cmd == "all":
            N.run_method("combo", predict, dict(W=W), None, argv=["lee"]); N.run_method("combo", predict, dict(W=W), None, argv=["hero"])
