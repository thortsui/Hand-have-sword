# face_tex 方法：bestview ＝ 最佳視角（每格只取「最正對」的那張照片），7×7 眾數平滑去碎塊，分界羽化 3 格
#   對照 direct（全部加權平均）：細節不會被多張平均糊掉，但分界有跳色風險。
# 用法：python src/face_tex_bestview.py [--no-hero] [--no-lee]
import face_tex_bench as B, face_tex_ops as O

KEY = "bestview"


def recon(cx, obs):
    tex, den, win = O.bestview_blend(cx.h, obs)
    cx.figs["winner"] = win * (den > 0) - (den <= 0)
    return B.fill_holes(cx.h, tex, den > 1e-6)


if __name__ == "__main__":
    B.main(KEY, recon)
