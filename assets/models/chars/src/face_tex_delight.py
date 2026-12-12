# face_tex 方法：delight ＝ 球諧（SH，9 係數×3 通道）估光照後還原 albedo
#   每張照片：臉部看得到的格子，顏色 ≈ SH(法線)·L（假設大範圍膚色是常數，IRLS 把眉毛、嘴唇降權），
#   陰影 S 正規化成臉部中位數 1，albedo＝顏色／S；再把各張的通道增益對齊到正面。之後直接加權融合。
# 用法：python src/face_tex_delight.py [--no-hero] [--no-lee]
import face_tex_bench as B, face_tex_ops as O

KEY = "delight"


def recon(cx, obs):
    o = O.delight(cx.h, obs, figs=cx.figs)
    tex, den = B.blend(o)
    return B.fill_holes(cx.h, tex, den > 1e-6)


if __name__ == "__main__":
    B.main(KEY, recon)
