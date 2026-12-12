# face_tex 方法：histmatch ＝ 照片間色彩校正（Lab 每通道直方圖 CDF 匹配到正面，只用重疊區）後直接融合
#   比 Reinhard 多了非線性（伽瑪、對比曲線不同也能對上）。
# 用法：python src/face_tex_histmatch.py [--no-hero] [--no-lee]
import face_tex_bench as B, face_tex_ops as O

KEY = "histmatch"


def recon(cx, obs):
    o = O.color_match(cx.h, obs, "hist")
    tex, den = B.blend(o)
    return B.fill_holes(cx.h, tex, den > 1e-6)


if __name__ == "__main__":
    B.main(KEY, recon)
