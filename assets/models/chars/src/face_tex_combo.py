# face_tex 方法：combo ＝ 組合（把單項實驗有效的步驟串起來）
#   特徵點對齊（重解相機＋TPS）→ SH 去光照（含通道增益對齊）→ Reinhard 校色（對其他照片的共識）
#   → 多頻段融合（低頻平均、高頻最佳視角）→ 左右對稱補洞 → 測地克利金補剩下的洞。
# 用法：python src/face_tex_combo.py [--no-hero] [--no-lee]
import face_tex_bench as B, face_tex_ops as O

KEY = "combo"


def recon(cx, obs):
    h = cx.h
    cams, warps, info = O.landmark_warps(cx)
    cx.figs["_info"] = info
    o = B.observe(h, cx.photos, cams, warps=warps, valid=B.hero_valid({"photos": cx.photos}) if h.name == "hero" else None)
    o = O.delight(h, o, figs=cx.figs)
    o = O.color_match(h, o, "reinhard")
    tex, den = O.pyramid_blend(h, o, figs=cx.figs)
    tex, den2 = O.mirror_fill(h, tex, den)
    return O.krig_fill(h, tex, den2, figs=cx.figs)


if __name__ == "__main__":
    B.main(KEY, recon)
