# face_tex 方法：mirror ＝ 直接投影＋左右對稱補洞
#   主角照片只有右側面，左臉只有 3/4 斜看（或看不到）；信心低的格子拿 3D 鏡射（x→−x）那一格的顏色，
#   再剩下的用克利金補。臉不完全對稱（痣、光照方向）是風險。
# 用法：python src/face_tex_mirror.py [--no-hero] [--no-lee]
import face_tex_bench as B, face_tex_ops as O

KEY = "mirror"


def recon(cx, obs):
    tex, den = B.blend(obs)
    tex, den2 = O.mirror_fill(cx.h, tex, den, figs=cx.figs)
    return O.krig_fill(cx.h, tex, den2)


if __name__ == "__main__":
    B.main(KEY, recon)
