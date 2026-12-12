# face_tex 方法：deltakrig ＝ 色差轉移（最像怪物 color-krig 的做法）
#   不換掉原本貼圖，只把「照片要的顏色 − 原本貼圖的顏色」（Lab 差）當測站，低通（σ 8 格）＋網格測地克利金補到看不到的地方，
#   再加回原本貼圖 → 原本的毛孔、細節全留著，只有低頻膚色分布照照片改。
#   主角的「原本貼圖」＝ hero01_face_c；Lee 的＝對照組的手調膚色模板。照片端先 SH 去光照。
# 用法：python src/face_tex_deltakrig.py [--no-hero] [--no-lee]
import numpy as np
import face_tex_bench as B, face_tex_ops as O, face_tex_lib as L
import face_tex_baseline as BL

KEY = "deltakrig"


def recon(cx, obs):
    h = cx.h
    prior = h.orig.copy() if h.name == "hero" else BL.template(cx, obs)
    o = O.delight(h, obs)
    tex, den = B.blend(o)
    P = L.lin2lab(np.clip(prior, 1e-6, 1)); T = L.lin2lab(np.clip(tex, 1e-6, 1))
    known = den > 0.15
    D = L.masked_blur(T - P, known, 8.0)
    Dall, _ = O.krig_fill_raw(h, np.where(known[..., None], D, 0), np.where(known, den, 0))
    cx.figs["delta_L"] = np.clip(0.5 + Dall[..., 0] / 40, 0, 1)
    return np.clip(L.lab2lin(P + Dall), 0, 1)


if __name__ == "__main__":
    B.main(KEY, recon)
