# 法線／凹凸貼圖實驗：對照組（不加貼圖，H＝0）＋上限參考（oracle：直接用真值位移，ICT 才有）
#   用法：python -X utf8 /fm/src/face_nrm_none.py [all|test|lee|hero]
#         python -X utf8 /fm/src/face_nrm_none.py oracle    真值位移（全頻、只留 σ=8／4／2 mm 以下的高頻）的上限
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_nrm_common as N


def predict(C, p):
    return np.zeros(C["mask"].shape), {}


def predict_oracle(C, p):
    if C.get("Dtrue") is None:      # Lee：真值法線貼圖積分成高度
        H = N.integrate_normals(C["B"], C["Ntrue"], C["B"]["m"] & (C["Ntrue"] ** 2).sum(-1).astype(bool))
        return N.highpass(H, C["mask_fit"], p["sig_h"], C["tx"]) if p["sig_h"] > 0 else H, {}
    D = C["Dtrue"]
    return (N.highpass(D, C["mask_fit"], p["sig_h"], C["tx"]) if p["sig_h"] > 0 else D), {}


if __name__ == "__main__":
    if sys.argv[1:2] == ["oracle"]:
        for key, sh in (("oracle-full", 0.0), ("oracle-hf8", 8.0), ("oracle-hf4", 4.0), ("oracle-hf2", 2.0)):
            for a in ("test", "lee"):
                N.run_method(key, predict_oracle, dict(sig_h=sh), hero=False, argv=[a])
    else:
        N.run_method("none", predict, {})
