# face_tex 對照組：baseline ＝ 現有 hero01_tex／facetex 流程
#   主角：直接用現在遊戲裡的 hero01_face_c（MPFB 皮膚貼圖＋程式畫的眉毛、唇色、眼瞼摺痕、毛孔、痣；不是從照片投影）。
#   Lee（模擬同一種做法）：「手調一個膚色模板」＝ 正面照片臉部中位色＋嘴唇區中位色＋一般毛孔雜訊；不投影照片。
# 用法：python src/face_tex_baseline.py [--no-hero] [--no-lee]
import numpy as np
import face_tex_bench as B, face_tex_ops as O, face_tex_lib as L

KEY = "baseline"


def template(cx, obs):
    h = cx.h
    v = "front"
    m = obs["vis"][v] & h.face & (obs["w"][v] > 0.3)
    base = np.median(obs["col"][v][m & (h.reg != 4) & (h.reg != 5)], 0)
    lip = np.median(obs["col"][v][m & (h.reg == 4)], 0)
    lab = np.zeros(h.cov.shape + (3,)) + L.lin2lab(base)
    lipm = L.gblur((h.reg == 4).astype(np.float32), 3.0)
    lab = lab * (1 - lipm[..., None]) + L.lin2lab(lip) * lipm[..., None]
    lab[..., 0] += O.band_noise(lab.shape[:2], np.random.default_rng(3)) * 1.2
    return np.clip(L.lab2lin(lab), 0, 1)


def recon(cx, obs):
    if cx.h.name == "hero":
        return cx.h.orig.copy()
    return template(cx, obs)


if __name__ == "__main__":
    B.main(KEY, recon)
