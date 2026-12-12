# face_tex 方法：pyramid ＝ 多頻段（Laplacian pyramid，Burt–Adelson）融合
#   每張照片投影到 UV 後各建 7 層金字塔；細的 3 層（σ≲4 貼圖格：毛孔、雀斑、睫毛線）只取最佳視角（勝者遮罩逐層模糊），
#   粗的 4 層（膚色、紅暈、陰影）用所有照片 cos 權重平均。低頻接縫被平均掉、高頻不會因平均變糊。
# 用法：python src/face_tex_pyramid.py [--no-hero] [--no-lee]
import face_tex_bench as B, face_tex_ops as O

KEY = "pyramid"


def recon(cx, obs):
    tex, den = O.pyramid_blend(cx.h, obs, figs=cx.figs)
    return B.fill_holes(cx.h, tex, den > 1e-6)


if __name__ == "__main__":
    B.main(KEY, recon)
