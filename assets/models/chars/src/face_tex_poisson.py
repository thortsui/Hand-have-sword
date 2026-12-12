# face_tex 方法：poisson ＝ 泊松（梯度域）接縫融合（screened Poisson）
#   梯度取最佳視角（跨分界時取兩邊照片梯度平均），低頻用 λ=0.006 拉向所有照片的加權平均；
#   共軛梯度法解（Jacobi 前置條件，最多 500 次）。分界的色階跳動變成平滑過渡。
# 用法：python src/face_tex_poisson.py [--no-hero] [--no-lee]
import face_tex_bench as B, face_tex_ops as O

KEY = "poisson"


def recon(cx, obs):
    tex, den = O.poisson_blend(cx.h, obs, figs=cx.figs)
    return B.fill_holes(cx.h, tex, den > 1e-6)


if __name__ == "__main__":
    B.main(KEY, recon)
