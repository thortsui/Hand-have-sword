# face_tex 方法：reinhard ＝ 照片間色彩校正（Reinhard：Lab 每通道平均／標準差對到正面）後直接融合
#   統計只用「兩張都看得到」的貼圖格（同一塊皮膚），所以比整張照片配色準。
# 用法：python src/face_tex_reinhard.py [--no-hero] [--no-lee]
import face_tex_bench as B, face_tex_ops as O

KEY = "reinhard"


def recon(cx, obs):
    o = O.color_match(cx.h, obs, "reinhard")
    tex, den = B.blend(o)
    return B.fill_holes(cx.h, tex, den > 1e-6)


if __name__ == "__main__":
    B.main(KEY, recon)
