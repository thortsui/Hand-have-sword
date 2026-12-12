# face_tex 方法：landmark ＝ 用特徵點把照片對齊到 UV 再投影（應對 AI 照片五官偏移、相機不準）
#   每張照片：用標點（眼角、鼻、嘴、下巴、耳…）穩健重解透視相機，剩下的偏移（標點−投影）用薄板樣條（TPS，smoothing 4）
#   內插成整張的位移場；取樣時「模型投影位置＋位移」→ 照片上的五官落到模型的五官上。之後直接加權融合。
# 用法：python src/face_tex_landmark.py [--no-hero] [--no-lee]
import face_tex_bench as B, face_tex_ops as O

KEY = "landmark"


def recon(cx, obs):
    cams, warps, info = O.landmark_warps(cx)
    cx.figs["_info"] = info
    o = B.observe(cx.h, cx.photos, cams, warps=warps, valid=B.hero_valid({"photos": cx.photos}) if cx.h.name == "hero" else None)
    tex, den = B.blend(o)
    return B.fill_holes(cx.h, tex, den > 1e-6)


if __name__ == "__main__":
    B.main(KEY, recon)
