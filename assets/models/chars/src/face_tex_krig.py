# face_tex 方法：krig ＝ 直接投影＋測地距離克利金補洞（類比怪物的 color-krig）
#   看得到的地方同 direct；信心低（cos 權重和 < 0.15）的頂點當目標，信心夠的頂點當測站，
#   在網格邊圖上算測地距離，普通克利金（指數共變異 range 14 mm、塊金 0.15、最近 24 站、60 mm 內），
#   Lab 值光柵回貼圖格，再依信心跟投影混合。UV 推拉補洞會跨 UV 島亂抓顏色，克利金沿著皮膚表面走。
# 用法：python src/face_tex_krig.py [--no-hero] [--no-lee]
import face_tex_bench as B, face_tex_ops as O

KEY = "krig"


def recon(cx, obs):
    tex, den = B.blend(obs)
    return O.krig_fill(cx.h, tex, den, figs=cx.figs)


if __name__ == "__main__":
    B.main(KEY, recon)
