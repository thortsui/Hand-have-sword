# face_tex 方法 1：direct ＝ 直接投影＋角度權重融合
#   每個貼圖格投到 4 張照片，看得到的（z-buffer、背面剔除）取顏色，權重 = cos(法線, 視線)^3，加權平均。
#   看不到的格子用 UV 推拉補（最陽春的補洞）。沒有去光照、沒有校色、沒有對齊。
# 用法：python src/face_tex_direct.py [--no-hero] [--no-lee]
import face_tex_bench as B

KEY = "direct"


def recon(cx, obs):
    tex, den = B.blend(obs)
    cx.figs["weight_sum"] = den
    return B.fill_holes(cx.h, tex, den > 1e-6)


if __name__ == "__main__":
    B.main(KEY, recon)
