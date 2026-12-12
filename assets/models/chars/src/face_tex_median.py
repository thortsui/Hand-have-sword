# face_tex 方法：median ＝ 加權中位數融合（依亮度排序、取累積權重過半的那張；只有兩張看得到時退回加權平均）
#   目的：高光、對不準的五官這種「只有一張不一樣」的離群值不會混進來。
# 用法：python src/face_tex_median.py [--no-hero] [--no-lee]
import face_tex_bench as B, face_tex_ops as O

KEY = "median"


def recon(cx, obs):
    tex, den = O.wmedian_blend(cx.h, obs)
    return B.fill_holes(cx.h, tex, den > 1e-6)


if __name__ == "__main__":
    B.main(KEY, recon)
