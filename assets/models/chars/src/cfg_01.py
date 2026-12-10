# 01 主角（法師）設定
# ---- 角色設定（其他角色複製這段改數值即可）----
CFG = dict(
    file="01-hero",
    name="hero01",
    # 主角的衣服／配件／綁骨／貼圖是專用腳本（V0.3.1 原樣），其他角色用共用流程
    scripts=dict(clothes="hero01_clothes.py", props="hero01_props.py", rig="hero01_rig.py", tex="hero01_tex.py"),
    # 匯出減面：頭部（z > head_z）保留；依序減 body 其他部分 → 次要衣服 → 其他衣服
    head_z=1.43,
    decimate_tiers=[["pants", "boots", "shirt"], ["robe", "cape", "belt", "cuffs", "boot_metal"]],
    head_ratio_m=0.55,
    preview_views=["front", "side", "back", "q34", "face", "walk", "cast", "wave", "talk", "enter"],
    macro={"gender": 1.0, "age": 0.478, "muscle": 0.6, "weight": 0.36, "proportions": 0.8,
           "height": 0.42, "cupsize": 0.5, "firmness": 0.5,
           "race": {"asian": 0.72, "caucasian": 0.28, "african": 0.0}},
    height_m=1.70,                      # 頭頂（不含頭髮）高度；頭髮另外約 +2 cm
    # 臉部微調（目標名稱 -> 權重）。V0.3.2 重做：年輕帥氣、V 臉、杏仁眼、劍眉、高挺鼻樑
    targets={
        # 細微的自然不對稱（大部分改用 eye_small／brow_lift 直接量化控制）
        "asym/asym-mouth-1-r": 0.06,
        "asym/asym-jaw-1-l": 0.05,
        # 臉型：V 形下巴、下顎角俐落、顴骨略高、臉頰平順
        "head/head-invertedtriangular": 0.22,
        "head/head-oval": 0.15,
        "head/head-scale-vert-decr": 0.18,
        "head/head-scale-horiz-decr": 0.12,
        "head/head-fat-decr": 0.70,
        "head/head-age-decr": 0.15,
        "cheek/l-cheek-bones-incr": 0.35, "cheek/r-cheek-bones-incr": 0.35,
        "cheek/l-cheek-volume-decr": 0.60, "cheek/r-cheek-volume-decr": 0.60,
        "cheek/l-cheek-inner-decr": 0.35, "cheek/r-cheek-inner-decr": 0.35,
        "chin/chin-width-decr": 0.15,
        "chin/chin-height-decr": 0.25,
        "chin/chin-prominent-incr": 0.25,
        "chin/chin-bones-incr": 0.25,
        "chin/chin-triangle": 0.10,
        # 眼睛：杏仁眼、眼尾微揚、稍大
        "eyes/l-eye-scale-incr": 0.8, "eyes/r-eye-scale-incr": 0.8,
        "eyes/l-eye-corner2-up": 0.35, "eyes/r-eye-corner2-up": 0.35,
        "eyes/l-eye-height2-incr": 0.3, "eyes/r-eye-height2-incr": 0.3,
        "eyes/l-eye-bag-decr": 0.5, "eyes/r-eye-bag-decr": 0.5,
        # 眉毛：低一點（貼近眼睛）、平直
        "eyebrows/eyebrows-trans-down": 0.45,
        "eyebrows/eyebrows-trans-forward": 0.25,
        # 鼻子：鼻樑高挺直、鼻頭小、鼻翼窄
        "nose/nose-scale-depth-incr": 0.35,
        "nose/nose-hump-decr": 0.3,
        "nose/nose-point-width-decr": 0.45,
        "nose/nose-flaring-decr": 0.45,
        "nose/nose-nostrils-width-decr": 0.35,
        "nose/nose-scale-horiz-decr": 0.25,
        "nose/nose-volume-decr": 0.2,
        "nose/nose-width1-decr": 0.25,
        # 嘴：上唇薄、下唇略豐、嘴角微揚、唇形清楚
        "mouth/mouth-upperlip-volume-decr": 0.60,        # r01：0.35 → 0.60
        "mouth/mouth-trans-backward": 0.30,
        "mouth/mouth-trans-up": 0.35,
        "mouth/mouth-scale-vert-incr": 0.1,
        "mouth/mouth-scale-depth-decr": 0.2,
        "mouth/mouth-lowerlip-volume-decr": 0.40,        # r01：0.25 → 0.40
        "mouth/mouth-upperlip-height-decr": 0.25,
        "mouth/mouth-lowerlip-height-decr": 0.15,
        "mouth/mouth-angles-up": 0.30,
        "mouth/mouth-cupidsbow-incr": 0.35,
        
    },
    # 臉部精修（build_body 的 sculpt）：(種類, 錨點, 偏移, 半徑, 值)，座標：+X 角色右、+Y 前、+Z 上
    sculpt=[
        # V0.3.3：眉骨往前略突（眼睛深邃），只輕微下壓，不再壓到上眼皮
        ("move", "eye_r", (0.004, 0.006, 0.018), 0.020, (0, 0.0016, -0.0010)),
        ("move", "eye_l", (-0.004, 0.006, 0.018), 0.020, (0, 0.0016, -0.0010)),
        # 上眼皮中段略下垂 0.7 mm（蓋住一點虹膜上緣，眼神比較酷、不像瞪眼）
        ("move", "eye_r", (0.0, 0.010, 0.0075), 0.0095, (0, 0, -0.0007)),
        ("move", "eye_l", (0.0, 0.010, 0.0075), 0.0095, (0, 0, -0.0007)),
        # r01：下顎角往內收 4.5 mm、下顎線中段往內 2.5 mm（V 型）；原本「下顎角往外 1.8 mm」拿掉
        ("move", "head", (0.053, -0.015, -0.055), 0.032, (-0.0045, 0.0, 0.0)),
        ("move", "head", (-0.053, -0.015, -0.055), 0.032, (0.0045, 0.0, 0.0)),
        ("move", "head", (0.042, 0.040, -0.060), 0.024, (-0.0025, 0.0, 0.0)),
        ("move", "head", (-0.042, 0.040, -0.060), 0.024, (0.0025, 0.0, 0.0)),
        # r01：下巴寬度縮 15%、往前凸 2 mm
        ("scale", "chin", (0.0, -0.010, 0.0), (0.045, 0.035, 0.020), (0.82, 1.0, 1.0)),
        ("move", "chin", (0.0, -0.004, 0.0), (0.022, 0.020, 0.016), (0.0, 0.002, 0.0)),
    ],
    # 臉部循環 r02：眼周（build_body 的 eye_region）：眉骨往前 2.5 mm；眉骨下到雙眼皮折線往內壓 2 mm（內眼角上方 → 外眼角外 5 mm）；
    # 上眼皮下緣往下 1.3 mm（蓋住虹膜上緣約 20%）、下眼皮往上 0.5 mm（虹膜下方不露眼白）；眼皮繞眼球轉，睫毛一起動
    # 臉部循環 r03：上眼皮再往下 1.0 mm（1.3 → 2.3）、下眼皮再往上 0.5 mm（0.5 → 1.0）、外眼角比內眼角高 1.25 mm（corner_tilt，不夠的才補）
    # 臉部循環 r07：上眼皮中間往上抬 1 mm（lid_up 2.3 → 1.3 mm）；雙眼皮摺線照睫毛根畫，自動跟著抬；
    # 張開高 ÷ 眼寬只到 0.265／0.275（目標 0.28～0.30）→ 下眼皮也放回 0.4 mm（lid_lo 1.0 → 0.6）
    eye_region=dict(ridge=0.0025, ridge_z=(0.009, 0.0125), hollow=0.002, hollow_z=(0.0025, 0.0045, 0.0060, 0.0085),
                    lid_up=0.0013, lid_lo=0.0006, lid_full=0.004, lid_fall=0.005, corner_tilt=0.00125, tilt_out=0.15),
    # 臉部循環 r07：眼裂（build_body 的 eye_reshape，在眼周之前）。評審要「內眼角往太陽穴 右 5.8／左 6.6 mm、外眼角往內 右 4／左 2 mm」，
    # 但那是照舊特徵點頂點（鼻樑旁、外眼角外的皮膚，離眼裂 5～8 mm）量的；套圖紅線＋「看得到的眼裂」（射線先打到眼球）量：
    # 內眼角 右 |x| 19.25／左 19.0 mm，概念圖 17.5／18.2 mm → 要往鼻樑 1.75／0.8 mm（內眼角距 ÷ 瞳距 0.632 → 0.59）；
    # 眼角那圈眼皮繞球心轉、又有衰減，實際只走設定量的 30～45% → inner 設 4.0／2.5 mm（量到 19.25→17.5、19.0→18.0）；
    # 外眼角 右 42.75 跟概念圖 43.1 對齊，往外拖長的是睫毛尾端（睫毛到 |x| 50.3 mm）→ 照評審的量收睫毛尾端 右 4／左 2 mm
    eye_reshape=dict(inner=dict(R=0.0040, L=0.0025), fade_in=0.007, fade_out=0.008, z_full=0.005, z_fade=0.011, keep=(0.006, 0.010),
                     lash_trim=dict(R=0.004, L=0.002)),
    # 臉部循環 r07：左嘴角往外 3.8 mm、左唇峰往外 4.3 mm（嘴唇左半邊整片往外拉；右嘴角不動）
    # 臉部循環 r08：中線到唇峰的位移改成半線性半平滑（smooth 0.6，中線附近拉長 2.16 → 1.46 倍）；唇縫下彎依新 x 重算（resag）→ 上唇左右平順、唇縫中間不折
    mouth_shift=dict(side=-1, corner=0.0038, peak=0.0043, fade=0.012, z_full=0.006, z_fade=0.014, depth=0.020, smooth=0.6, resag=True),
    # 臉部循環 r08：側面嘴唇往前（中線 2.5、嘴角 2.8 mm；唇縫上 5→12 mm、下 13→21 mm 淡出；嘴角外 10 mm 淡出；表面往內 4→12 mm 淡出）
    lip_fwd=dict(center=0.0025, corner=0.0028, x_fade=0.010, z_up=(0.007, 0.013), z_dn=(0.013, 0.021), depth=(0.004, 0.012), corner_depth=(0.017, 0.022)),
    # 臉部循環 r08（有餘力）：鼻翼往下 3 mm（半徑 8 mm 餘弦）
    ala_down=dict(down=0.003, r=0.008),
    # 臉部循環 r08：左外眼角往太陽穴 3.5 mm（皮膚、眼球、睫毛同一個平滑位移場；瞳孔外 7 mm 起漸入、外角外 11 mm 淡出）
    eye_outer=dict(move={"L": 0.0035}, x0=0.007, fade=0.011, z_full=0.006, z_fade=0.012, y_full=0.010, y_fade=0.020, keep_center=True),
    # 臉部循環 r07（有餘力）：鼻根最深點往下 3 mm、往後 1.5 mm（橢球 x 9、y 12、z 14 mm 餘弦衰減；內眼角 |x| 17 mm 以外不動）
    nasion_sculpt=dict(down=0.003, back=0.0015, r=(0.009, 0.012, 0.014)),
    # 臉部循環 r04：下顎收窄、下巴收尖（build_body 的 jaw_reshape，在眼周之後、瀏海之前）
    # 下巴尖往前 1.5 mm、往下 1 mm；下顎角（耳垂正下方往前 10 mm、往下 33 mm 的下顎轉角）往內 4 mm、往上 3 mm（半徑 15 mm 餘弦衰減）；
    # 嘴角高度以下 X 縮放 1.00 → 下巴底 0.80（head 權重 0.5～0.9 漸入、y 0.03～0.06 漸入（耳朵後面、脖子不動）、離嘴唇 2～6 mm 漸入）
    # 臉部循環 r05：r04 改過頭（V 字尖下巴）→ X 縮放 0.80 → 0.90；下巴尖不再往下、再往前 2 mm（共 3.5 mm，前面一整片往前、不是尖點）；
    # 嘴角以下往上收 3.5 mm（lift）；下顎角往外放回 2 mm（in 4 → 2）、往下 3 mm（up 3 → 0，另扣 lift 帶上去的約 1 mm）；
    # 下顎角半徑 22 mm 內網格細分一次（densify）；下巴底中線 ±4.5 mm 平台（flat）；側面下巴底 → 下顎角拉直（line）
    jaw_reshape=dict(chin_tip=dict(fwd=0.0035, down=0.0, dy=-0.008, zt=0.5, r=(0.036, 0.022, 0.020), plateau=0.6),
                     densify=dict(r=0.022, chin_r=0.024, cuts=1),
                     lift=dict(dz=0.0035, hw=(0.5, 0.9), y=(0.03, 0.06)),
                     gonion=dict(dy=0.010, dz=-0.033, **{"in": 0.002}, up=-0.0007, r=0.015),
                     xscale=dict(end=0.90, hw=(0.5, 0.9), y=(0.03, 0.06), lip_r=(0.002, 0.006)),
                     widen=dict(s=1.10, dy=-0.006, zt=0.5, r=(0.032, 0.026, 0.024), plateau=0.4),
                     front=dict(a=0.006, x=(0.004, 0.021, 0.040), r=(0.060, 0.024, 0.020), plateau=0.6, depth=0.020),
                     flat=dict(half=0.0045, h=0.006, y=0.025),
                     # 臉部循環 r06：V 型收尖：下顎下緣往上（下巴底不動 → 下顎角 右 4／左 6 mm；正面評審要 右 4／左 7、側面左 5 → 左取 6）；
                     # 嘴角外下方（|x| 26 mm、嘴角下 6 mm）→ 下顎角這段往內收 3 mm（兩端不動）
                     vjaw=dict(up=(0.004, 0.006), band=(0.004, 0.018, 0.018), cheek=dict(a=0.003, p0=(0.026, -0.006), r=0.012)),
                     line=dict(band=0.006, nz=0.35, k=0.7, back=0.004, hw=(0.5, 0.9), y=(0.03, 0.06)),
                     smooth=dict(iters=3, k=0.5, below=0.012, top=0.006, ymin=0.035, hw=0.5, xmax=0.042)),
    jaw_reshape_r04=dict(chin_tip=dict(fwd=0.0015, down=0.0010, dy=-0.008, zt=0.5, r=(0.028, 0.022, 0.020), plateau=0.55),
                         gonion=dict(dy=0.010, dz=-0.033, **{"in": 0.004}, up=0.003, r=0.015),
                         xscale=dict(end=0.80, hw=(0.5, 0.9), y=(0.03, 0.06), lip_r=(0.002, 0.006))),
    # 臉部循環 r04：下顎線陰影（facetex.paint_jaw_shade）：耳下到下巴，朝下的面（下顎底面）＋下顎邊緣往上 4 mm 淡出，最多暗 15%
    # 臉部循環 r05：下顎骨下緣往上 6 mm 寬都暗 15%（up 4 → 6 mm、往上延伸的部分 80% → 100%）
    jaw_shade=dict(k=0.15, nz=(0.05, 0.55), up=0.006, up_k=1.0, step=2),
    # 臉部循環 r05：套圖比對的模型特徵點＝MPFB 身體網格頂點編號（face_landmarks.py 用幾何規則挑的；瞳孔、髮際線在 face_eval 另外算）
    face_landmarks={"eye_in_R": 104, "eye_out_R": 147, "eye_in_L": 6888, "eye_out_L": 6925,
                    "brow_head_R": 208, "brow_peak_R": 224, "brow_tail_R": 262, "brow_head_L": 6983, "brow_peak_L": 6998, "brow_tail_L": 7031,
                    "nose_tip": 294, "ala_R": 5069, "ala_L": 11685, "mouth_R": 561, "mouth_L": 7302, "lip_peak_R": 356, "lip_peak_L": 7117,
                    "lower_lip": 5337, "mouth_center": 540, "chin_front": 5162, "chin_bottom": 5296, "gonion_R": 739, "gonion_L": 7459,
                    "ear_top_R": 5413, "ear_bot_R": 5732, "ear_top_L": 12012, "ear_bot_L": 12329,
                    "nasion": 136},   # r06：鼻根（中線眼睛高度附近最凹的點；側面兩點對齊用）
    # 臉部循環 r05：套圖對齊（build_body 的 landmark_fit，在 jaw_reshape 之後）：概念圖特徵點換成模型座標（正面用瞳距、側面對齊瞳孔），
    # 特徵點頂點往目標移、餘弦衰減；嘴寬不動（嘴角只動 z）；嘴縫中點帶整張嘴上下（半徑 26 mm）；下顎角只對齊寬度（左右平均，高度照評審往下 3 mm）；側面嘴唇只往前走差距的 30%（側面整個下半臉比概念圖後面 5～11 mm，是構圖原點的問題還是真的差，下一輪再確認）；側面 y 只走一半、最多 3～4 mm（側面換算受構圖影響大）；下顎角乘概念點信心 0.6
    landmark_fit=dict(points={
        "chin_bottom": dict(axes="yz", r=0.022, cap=0.004),
        "gonion_R": dict(axes="x", sym=True, r=0.020, cap=0.005), "gonion_L": dict(axes="x", sym=True, r=0.020, cap=0.005),
        "mouth_center": dict(axes="yz", ky=0.3, r=0.026, cap=0.004),
        "mouth_R": dict(axes="z", r=0.007, cap=0.003), "mouth_L": dict(axes="z", r=0.007, cap=0.003),
        "lip_peak_R": dict(axes="z", r=0.0035, cap=0.002), "lip_peak_L": dict(axes="z", r=0.0035, cap=0.002),
        "lower_lip": dict(axes="y", ky=0.3, r=0.007, cap=0.003),   # 只往前；z 對齊會把下唇中間拉成 V 字、下唇變 10 mm 厚（評審要約 7 mm）
    }),
    # 臉部循環 r02：上唇唇峰（±4.5 mm 上提 0.8 mm、中間凹 0.4 mm）＋人中嵴 0.4 mm／溝 0.3 mm（加上原本人中凹 0.6 mm → 溝深約 0.9 mm）
    # 臉部循環 r05：上唇唇緣整條上提 0.3 mm（中線上唇約 4 mm）、唇峰 ±4.5 mm 上提 1.0 mm（0.8 → 1.0）、中線圓凹改成 V 字凹（深 0.5 mm、半寬 2.5 mm）；
    # 下唇往前 1 mm（唇縫下 0.8～2 mm 漸入、下唇緣下方 4 mm 淡出、嘴角 4 mm 淡出）
    lip_bow=dict(peak_x=0.0045, peak=0.0010, dip=0.0, sig=0.0022, zr=0.003, roll=0.0003, col=(0.0046, 0.0004, 0.0012, 0.012), groove=0.0003,
                 lift=0.0003, notch=(0.0005, 0.0025), lower_fwd=(0.0010, 0.004),
                 # 臉部循環 r06：下唇下緣往下 3 mm（下方 6 mm 淡出、嘴角淡出）；唇縫中間往下彎 0.5 mm（半寬 9 mm、上下 2.5 mm 淡出）
                 # 臉部循環 r07：下唇 10.8 → 9.5 mm（往下 3 → 1.7 mm），唇縫下彎保留
                 # 臉部循環 r08：下唇下緣再往下 1.2 mm（1.7 → 2.9 mm）
                 lower_down=(0.0029, 0.006), seam_sag=(0.0005, 0.009, 0.0025)),
    # V0.3.3：眼裂放大（橫 6%、縱 12%），眼球等比 4%
    eye_grow=dict(sx=1.07, sz=1.07, r=0.026, ball=1.02),
    # 臉部循環 r01：嘴寬 ×0.8、上唇高 12.4 → 6.2 mm、下唇高 11.1 → 7.8 mm、唇前凸 上 ×0.85／下 ×0.55、人中深 1 mm、頦唇溝 1.5 mm（build_body 的 mouth_reshape）
    mouth_reshape=dict(seam_dz=-0.072, width=0.80, fx=0.014, fz=0.005, follow_y=0.0, up_h=0.0062, lo_h=0.0078, fu=0.009, fl=0.012,
                       protrude=(0.85, 0.55), philtrum=(0.0006, 0.0035, 0.0015, 0.019), sulcus=(0.0015, 0.016, 0.004, 0.0045)),
    # V0.3.3：嘴唇自然閉合（上下唇往凹縫壓），凹縫補平一點避免黑縫
    lip_close=dict(dz=-0.072, win=0.0035, half_w=0.0215, r=0.007, k=0.15, depth=0.016, fill=0.005, fill_k=0.0),
    # 臉部貼圖（facetex.py）
    # 臉部循環 r02：兩頰各 6 顆痣（直徑 1.2～1.5 mm、#3a2418），位置照概念圖量（概念圖瞳距 163 px ↔ 模型 60.6 mm）
    face_moles=[(0.0532, -0.0215, 0.00070), (0.0429, -0.0297, 0.00075), (0.0535, -0.0319, 0.00060), (0.0555, -0.0397, 0.00060),
                (0.0338, -0.0438, 0.00070), (0.0473, -0.0506, 0.00060),
                (-0.0533, -0.0150, 0.00070), (-0.0430, -0.0295, 0.00065), (-0.0387, -0.0297, 0.00060), (-0.0478, -0.0343, 0.00060),
                (-0.0521, -0.0390, 0.00065), (-0.0465, -0.0477, 0.00070)],   # (x, 相對眼睛高度, 半徑 m)
    mole_col=(0.227, 0.141, 0.094), mole_a=0.85,
    face_clean=0.9, face_even=0.3, face_sharpen=0.7, face_pores=0.03,
    face_tone=(1.05, 1.02, 0.98), lip_tint=(0.745, 0.420, 0.405), face_rough=0.5,   # r07：唇色 #c48a80 → #a87068（比膚色暗、彩度低）；r08：→ #be6b67（評審要 #b87a70 左右；渲染（AgX＋膚色明暗）會把彩度吃掉、色相偏橘，#b87873 渲染出來色相 17°，改彩度高一點 → 渲染 #a27869、偏玫瑰粉）
    brow_tex=dict(alpha=1.9, color=(0.030, 0.024, 0.022)),
    # V0.3.3：雙眼皮摺線、淡淡血色、額頭清乾淨（瀏海縫隙會露出）、眼神光（兩眼同方向：往角色右上）
    # 臉部循環 r02：雙眼皮折線改照網格量到的睫毛根往上 3.5 mm，濃度 30% → 40%（往外眼角漸深）；眼周小範圍 AO（BVH 射線 12 條、半解析度）
    # 臉部循環 r07：摺線上方 0.3～2.8 mm 加一層淡陰影（最多 12%，眼窩更深）
    lid_crease=dict(h=0.0035, w=0.00045, fall=0.0014, k=(0.33, 0.44), tint=(0.15, 0.08, 0.06), above=dict(h=0.0028, k=0.12)),
    eye_ao=dict(rays=12, dist=0.015, k=0.5, step=2, x=(0.006, 0.066), z=(-0.022, 0.030)),
    # 臉部循環 r03：眼窩陰影：睫毛根上方 3.5～9.5 mm（眉骨下到雙眼皮折線，約 6 mm 高）亮度 -18%；內眼角靠鼻樑那側一團 -15%
    orbit_shade=dict(z=(0.0035, 0.0095), soft=0.0015, k=0.18, inner=dict(dx=0.002, dz=0.001, r=0.0045, k=0.15)),
    # 臉部循環 r02：眉毛改畫在臉部貼圖（MPFB 眉毛網格刪掉）：平直、尾端微揚；眉頭在內眼角正上方、中心線離眼睛 12.5 mm；
    # 前中段寬 6.5 mm、尾端收到 3 mm；#1c1712；三層細毛筆觸（底層淡粗、中層、上層細深），不畫實心線
    # 臉部循環 r03：#221c18（接近髮色）；眉頭粗 6.5 mm、往眉尾逐漸收到 2.6 mm（taper_s 0）；眉尾比眉頭高 1.5 mm；
    # 眉頭頭端圓（head_round）；邊緣羽化 1 mm、毛超出邊緣一點（v_span 1.12）
    # 臉部循環 r06：照概念圖改成微弧形（arch，左右各自）：眉頭不動；眉峰（上緣最高點）右 |x| 31.0／上緣 18.6 mm、左 32.8／19.7 mm；
    # 眉尾中心（s 0.98）右 |x| 50.0／13.1 mm、左 53.6／15.3 mm（＝概念圖特徵點換算）；眉頭到眉峰粗細照 r05，眉峰到眉尾漸細到 40%
    # 瀏海仍照 r05 眉形對齊（fringe_brow，在 CFG 後面複製），頭髮不動
    # 臉部循環 r07：眉頭往鼻樑延伸 右 4.7／左 3.3 mm（arch 的 x0 左右各自；粗細照原本 x0 算 → 眉頭一樣粗，眉峰、眉尾不動）
    brow_paint=dict(arch=dict(R=dict(xp=0.0310, top=0.0186, x1=0.05069, zt=0.0131, x0=0.0112), L=dict(xp=0.0328, top=0.0197, x1=0.05437, zt=0.0153, x0=0.01263),
                              x1_ref=0.0590, tail_k=0.4, taper_pow=1.0, fall_pow=2.0),
                    x0=0.0160, x1=0.0590, zc=0.0125, slope=0.0, rise=0.0015, rise_s=(0.3, 1.0), hw=0.00325, hw_tail=0.0013, taper_s=0.0,
                    head_round=0.06, feather=0.0010, v_span=1.12,
                    color=(0.133, 0.110, 0.094), under=0.60, amax=0.97, px=0.00022, seed=11,
                    layers=[(420, (0.0035, 0.0055), (0.00018, 0.00026), (0.40, 0.55), -0.05),
                            (520, (0.0040, 0.0060), (0.00013, 0.00019), (0.60, 0.80), 0.10),
                            (340, (0.0035, 0.0055), (0.00010, 0.00015), (0.75, 0.95), -0.20)]),
    # 臉部循環 r02：頭皮打底：髮帽底下（離髮帽 3 mm 內）的頭皮畫成 #16130f（4.5 mm 外恢復膚色）；耳朵範圍不畫
    # 臉部循環 r03：漸層 1.5 → 4 mm（髮帽下緣已貼平到頭皮，離髮帽 0.6 mm 內全暗、4.6 mm 外恢復膚色）
    scalp_dark=dict(color=(0.086, 0.075, 0.059), d=(0.0006, 0.0046), k=1.0, zmin=1.50, skip_box=((0.072, 0.2), (0.026, 0.070), (1.538, 1.602))),
    face_blush=0.45,                              # r03：0.35 → 0.45；另外鼻翼旁淡淡紅潤 (|x|, 相對眼睛高度, 半徑, 強度)
    nose_blush=(0.017, -0.046, 0.009, 0.25),
    # 臉部循環 r03：膚色貼圖亮度 ×0.78（渲染後 face_eval 178 → 約 157，AgX 下貼圖 ×0.88 只降到 167）、彩度 ×0.9（不要那麼橘）
    skin_grade=dict(lum=0.78, sat=0.90), face_forehead_clean=0.9, clean_top=0.042,
    # 臉部循環 r05：唇色 #b87a72（abs_tint：直接對準這個顏色，只保留明暗）、上下唇覆蓋 0.92、上唇（朝下）暗 8%；嘴角往外 3 mm 淡進膚色；
    # 唇縫線 #6e3f3a、寬 0.5 mm（嘴唇內側也同色，不再灰紫）；唇下陰影 3 mm 寬、亮度 -20%
    # 臉部循環 r07：唇色 #a87068 之外再 lum 0.80（評估打光下嘴唇會比貼圖亮；量到 #a87068 時下唇 ÷ 旁邊皮膚亮度 1.02、lum 0.85 時 0.93，要暗 10～15%）
    # 臉部循環 r08：r07 太暗、偏紫灰（像瘀青）→ lip_tint 見上、lum 0.80 → 0.95；下唇中間加高光（lower_hi：最多亮 22%）；唇縫線高度平滑寬度 3 → 7 格（seam_smooth）
    lip_geo=dict(lower=0.92, upper=0.92, edge=0.06, blur=3, lum=0.95, upper_lum=0.92, abs_tint=True, corner_fade=0.003,
                 lower_hi=dict(k=0.22, rx=0.0070, rz=0.0022, frac=0.50), seam_smooth=7,
                 seam_col=(0.431, 0.247, 0.227), seam_w=0.0005, under_shade=dict(w=0.003, k=0.20)),
    lip_geo_r04=dict(lower=0.70, upper=0.85, edge=0.06, blur=3, lum=0.78, upper_lum=0.78),
    eye_catchlight=[(0.0020, 0.0024, 0.00085, 0.95), (-0.0016, -0.0018, 0.0004, 0.45)],
    face_z=1.575,
    eye_iris=(0.40, 0.235, 0.125), eye_sclera=0.88, eye_pupil_lum=0.085,
    # 臉部循環 r03：虹膜平均色對準 #3a2418；眼睛反光：粗糙 0.06 → 0.25、清漆 1.0 → 0、反射強度 0.5 → 0.12（KHR specular）
    # → 補光不再在虹膜上反成一大塊灰（眼神光用貼圖畫的）
    eye_iris_mean=(0.227, 0.141, 0.094), eye_gloss=dict(rough=0.25, coat=0.0, spec=0.12),
    eye_small=0.975,
    brow_thick=1.7,
    brow_inner=(0.0012, 0.032),           # 眉頭抬 1.2 mm（不皺眉）                     # 眉毛加粗（上下方向放大）                     # 右眼小 2.5%
    brow_lift=(0.0009, 0.0004, 0.0002),  # 左眉高約 1 mm
    skin="skins/young_asian_male/young_asian_male.mhmat",
    eyes="eyes/low-poly/low-poly.mhclo",
    eye_tex="eyes/materials/brown_eye.png",
    eyebrows="eyebrows/eyebrow004/eyebrow004.mhclo",
    eyelashes="eyelashes/eyelashes01/eyelashes01.mhclo",
    # 頭髮三層：實心底層（給體積、不透光）＋ 兩組 alpha 髮片（碎髮、瀏海），最後合成一個物件
    hair="hair/short02/short02.mhclo",
    hair_cards=[],                      # 現在改用自己長的髮片（grow_hair_cards），不用 MPFB 髮片
    hair_card_push=1.015,
    # V0.3.3：細碎、有層次的黑色短髮——底層縮成貼頭皮的深色髮帽（額頭前的殼刪掉），
    # 髮片細、多、長短不一、尖髮尾；頭頂蓬鬆（離頭皮高）、兩側與後頸貼服收細；瀏海在右側分線、細碎露額頭
    # 臉部循環 r03：髮帽下緣切在 z 1.540（後頸髮片蓋到 1.533），邊緣貼平到頭皮（邊界 -0.3 mm、內一圈 +1.0 mm，只處理 z < 1.62 的下緣）
    # 臉部循環 r04：耳朵前（鬢角）髮帽下緣 1.545／1.548 → 1.562（side_clip、extend；原本是一條水平硬邊），下緣交給參差的髮尾
    hair_cap=dict(shrink=1.0, offset=0.0025, clip=(1.646, 0.035), side_clip=(1.562, 0.024), tris=1100, min_z=1.540, flush=(-0.0003, 0.0010, 1.62),
                  extend=[(0.055, 0.015, 0.088, 1.562, 1.665), (0.055, 0.088, 0.102, 1.600, 1.665)]),   # r01：鬢角、太陽穴的髮帽不再刪（不透膚色）
    # 臉部循環 r01：髮量約 2 倍（片數 ×1.2、寬度 ×1.35、貼圖髮絲 ×1.4）、整體多蓬 8～9 mm、頭頂往前往下順（不豎）、
    # 側邊蓋到耳朵上 1/3（ear_cover 往外推）、鬢角到耳垂高度（side_minz）
    # 臉部循環 r02：側面髮片變窄（9～14 mm）、離頭皮 8～15 mm、髮尾少往內收
    # r03：片數 2000 → 1940（瀏海 8 束、後頸加長後頭髮總數控制在 12,000 內）；後面／側面髮尾剛好停在下限（trunc_exact）
    hair_gen=dict(n=1880, trunc_exact=("back", "side"), seed=21, segs=4, seg_len=0.024, region_w={"front": 1.0, "top": 1.2, "side": 1.5, "back": 0.9},
                  # r03：頭頂長度 ×0.9；尖刺只在後 78%（taper_t0）→ 頭頂尖刺髮尾約短 30%；後頸髮片加長（蓋到衣領上方）
                  len={"front": (0.055, 0.085), "top": (0.063, 0.099), "side": (0.05, 0.08), "back": (0.06, 0.095)},
                  taper_t0=0.22, clump_w=0.85,
                  # r03：頭頂髮根離頭皮 10～15 mm、沿長度拱起 15～25°
                  root_h={"top": (0.010, 0.015)}, bend={"top": (15, 25)},
                  width={"front": (0.013, 0.021), "top": (0.012, 0.018), "side": (0.009, 0.014), "back": (0.013, 0.021)},
                  # 離頭皮高度：(最低, 隨機加量)，依髮根高度從 vol_z[0]（低）內插到 vol_z[1]（高）
                  vol={"front": ((0.012, 0.008), (0.019, 0.010)), "top": ((0.018, 0.010), (0.026, 0.014)),
                       "side": ((0.008, 0.004), (0.010, 0.005)), "back": ((0.011, 0.005), (0.018, 0.012))},
                  vol_z=(1.60, 1.70), root_lift=0.8, tip_hug={"top": 0.45, "front": 0.3, "side": 0.25, "back": 0.5}, hairline_z=1.652,
                  min_z={"front": 1.632, "top": 1.600, "side": 1.565, "back": 1.525}, truncate=True, fringe_shape=(1.636, 1.595, 0.06),
                  # r03：前面中間的一般髮片停在髮際線附近（瀏海交給尖髮束，額頭縫才看得到）、太陽穴照舊蓋住；
                  # 後頸／耳後髮尾到 z 1.525～1.533（髮尾透明段扣掉後，看得到的下緣約在衣領 z 1.515 上方 20 mm）
                  side_minz=[(0.062, 0.3, 1.548), (0.025, 0.062, 1.580), (-0.3, 0.025, 1.527)],
                  # r04：耳朵前（鬢角）、耳後的髮尾：每束下限隨機 ±6～10 mm（最低 1.519，不碰衣領 1.515）→ 下緣參差、不再一條水平線
                  tail_var=dict(y=(-0.03, 0.10), d=(0.006, 0.010), floor=1.519, xmin=0.04),
                  # r02：耳朵高度圖（每 2.5 mm 一格）：髮片每個頂點（含兩側邊緣）離耳朵表面至少 3.5 mm，推的量沿髮片平滑擴散
                  ear_cover=dict(mode="hmap", margin=0.0035, top_blend=0.016, xmin=0.073, cover=1 / 3),
                  # r02：側面／後面每片至少 3 段、平貼頭皮（tilt 小）、不翹；後頸 1.56 以下離皮最多 3 mm（貼脖子）
                  min_segs={"side": 3, "back": 3}, tilt_reg={"side": 4, "back": 6, "top": 8, "front": 10}, nape_hug=(1.56, 0.003), min_room=0.012,
                  minz_var={"front": 0.006, "top": 0.02, "side": 0.012, "back": 0.006},
                  flick={"top": 0.0, "front": 0.0, "side": 0.0, "back": 0.03}, flick_max=25,
                  n_clumps=150, clump_frac=0.8, clump_r=0.018, short_frac=0.2, crown_y=-0.06,
                  jitter=14, tilt=16, droop=0.35, gravity=0.9, part_x=0.004, part_side=0.6, part_fwd=1.0,
                  tip_w=0.08, taper_pow=0.9, v_tip=0.12, face_guard=(1.66, 0.075, 0.03, 0.004)),
    # 臉部循環 r02：瀏海改成 4 束髮束（hair_cards.grow_fringe_locks），取代 r01 的三角鋸齒：
    # 每束 7～9 張細髮片（髮根寬 6～9 mm → 髮尾 1～2 mm）；髮尾停在眉毛上緣上方 0～4 mm；
    # locks＝(髮尾中心 x, 往外偏角度°, 寬)：中間兩束垂直、兩側往外偏 12°／13°（髮根往內移，髮尾位置不變 → 髮尾之間的縫 < 3 mm）；22% 髮片交叉到隔壁
    # 臉部循環 r03：瀏海改成 8 束尖髮束（hair_cards.grow_fringe_bundles）：分線在 x=+12 mm（偏角色右邊分），
    # (髮根中心 x, 髮根寬, 偏角°, 髮尾在眉上緣上方)：髮根寬 9～13 mm、髮根縫 2～4 mm；偏 10～18°（從分線往外）；
    # 髮尾高度中間 +9 mm、兩側 +1～-1.5 mm（最外側斜斜蓋過一點眉尾）；每束 4 張髮片（主片＋前 2 張窄＋後 1 張）收到同一個尖
    fringe_r02=dict(locks=[(-0.0405, 12, 0.032), (-0.0135, 0, 0.032), (0.0135, 0, 0.032), (0.0405, 13, 0.032)],
                cards=(10, 10), hairline_z=1.656, root_w=(0.0075, 0.009), tip_w=(0.001, 0.002), tip_above=(0.0, 0.0025), conv=0.15, cross=0.22,
                segs=5, off_root=0.008, off_tip=0.0022, bulge=0.004, layer=(0.0, 0.003), lock_layer=0.0015, v_tip=0.75, u_span=(0.10, 0.40), edge_up=0.0015, taper_pow=0.5, seed=5),
    # 臉部循環 r04：瀏海改成兩層 22 束（hair_cards.grow_fringe_layers）；r03 的 8 束留在 fringe_r03。
    # 後層 10 束：髮根寬 12～14 mm、重疊 40%（蓋住額頭），尾端幾何寬 4～6 mm、UV 用到貼圖 v 0.25（髮絲參差的尾端）；
    # UV 的 u 範圍跟著貼圖髮束收攏（髮根 0.05～0.45 → 髮尾 0.13～0.37），髮片內部是密的髮絲、不透額頭；
    # 前層 12 束：髮根寬 6～9 mm、尾端幾何寬 2.5～3.5 mm、UV 用到 v 0.03（貼圖透明漸層收到 < 1 mm），疊在後層前 1.5 mm；
    # 整體往分線反方向（-x，角色左）偏 15°（±3°）；幾何髮尾在眉毛上緣上方 -0.5～4 mm（貼圖髮絲尾端透明，看得到的髮尾約再高 1～3 mm → 0～6 mm），
    # 4 束落在眉頭的幾何髮尾壓過眉頭 1～2.5 mm（看起來碰到／稍微壓過眉頭）；後層髮根往 +x 移（偏 15° 後髮尾正好蓋住額頭中間）
    fringe=dict(back=dict(n=10, root_w=(0.012, 0.014), overlap=0.40, x=(-0.022, None), tip_w=(0.004, 0.006), v_tip=0.25, u_span=(0.05, 0.45), u_tip=(0.13, 0.37),
                          above=(0.0, 0.004), layer=0.0, extra=1, x_jit=0.0005),
                front=dict(n=12, root_w=(0.006, 0.009), x=(-0.044, 0.054), x_jit=0.0015, tip_w=(0.0025, 0.0035), v_tip=0.03, u_span=(0.05, 0.45), u_tip=(0.15, 0.35),
                           above=(-0.0005, 0.0035), layer=0.0015, touch=True, extra=1, root_dz=-0.002),
                lean=15.0, lean_jit=3.0, brow_x=(0.012, 0.026), brow_touch=4, touch_above=(-0.0025, -0.0010),
                # 臉部循環 r07：眉峰（右 |x| 31、左 32.8 mm）正上方的髮束：髮尾往上收 4 mm、至少在實際眉形上緣上方 2 mm、寬度 60%
                peak_clear=dict(R=(0.026, 0.037), L=(0.027, 0.039), up=0.004, gap=0.002, w=0.6),
                hairline_z=1.656, segs=6, taper_pow=0.8, sweep_pow=1.35, off_root=0.008, off_tip=0.0022, bulge=0.004, seed=9),
    fringe_r03=dict(bundles=[(-0.0605, 0.010, -10, -0.0015), (-0.047, 0.013, -13, 0.0020), (-0.0305, 0.014, -18, 0.0050),
                         (-0.0135, 0.015, -15, 0.0075), (0.0035, 0.014, -11, 0.0090),
                         (0.0205, 0.014, 12, 0.0085), (0.037, 0.014, 17, 0.0045), (0.0525, 0.011, 14, -0.0010)],
                hairline_z=1.656, segs=6, tip_w=(0.001, 0.002), taper_pow=0.4, sweep_pow=1.35, off_root=0.008, off_tip=0.0022, bulge=0.004,
                front_layer=0.0012, back_layer=0.0008, v_tip=0.75, u_span=(0.10, 0.40), seed=7),
    # 臉部循環 r07：畫面右（角色左）太陽穴那塊灰色禿塊（正面看 x -61～-68 mm、z 1.559～1.62）補髮片蓋掉
    # 臉部循環 r08：下端改成 3 個尖角（髮尾寬 3～5 → 0.8～1.4 mm、UV 用到貼圖透明尖端 v 0.06；三個髮尾高低錯開 1.567／1.549／1.559，比 r07 低 5～7 mm 補回尖角兩側的空隙）
    temple_cards=dict(label="角色左太陽穴", cards=[(-0.0565, 1.650, -0.0610, 1.567, 0.012), (-0.0605, 1.648, -0.0650, 1.549, 0.012),
                                                   (-0.0645, 1.645, -0.0690, 1.559, 0.011), (-0.0590, 1.640, -0.0660, 1.580, 0.010)],
                      segs=5, extra=1, off_root=0.0045, off_tip=0.003, tip_w=(0.0008, 0.0014), v_tip=0.06, u_tip=(0.20, 0.30), seed=13),
    hair_keep_m=0.56, hair_keep_front_m=(1.64, 0.10),          # 手機版：髮片留 56%、額前瀏海全留
    # 純黑、帶一點冷色高光（不偏灰）
    # 臉部循環 r02：不要純黑 → 髮片中間色 #1b1916（貼圖中位數）、一道柔和高光帶（粗糙度 0.35）；髮帽／頭皮 #16130f
    hair_lock_tex=dict(strands=200, base=(0.097, 0.090, 0.079), hi_col=(0.075, 0.070, 0.064), band=(0.62, 0.10), band2=(0.36, 0.05, 0.0)),
    hair_spec=0.08, hair_spec_tint=(1.0, 1.0, 1.0, 1.0),
    hair_base_col=(0.080, 0.069, 0.054), hair_base_hi=(0.02, 0.019, 0.017),
    # 臉部循環 r04：髮片粗糙 0.5 → 0.65（頭頂髮旋不再有一小塊亮反光）
    # 臉部循環 r03：髮片粗糙 0.35 → 0.5；匯出時髮片法線改成從頭中心往外為主（export.py），側面不再反出灰白片
    hair_base_rough=0.74, hair_card_rough=0.65, hair_base_band=0.2,
    hair_radial_normals=dict(k=0.75, zs=0.7),
    hair_tris=9000,                      # 底層 MPFB 頭髮（縮成髮帽前）的上限
    hair_tint=(0.10, 0.09, 0.09, 1.0),
    rig="game_engine",
)
# 臉部循環 r06：瀏海對齊用的眉形＝r05 的平直眉（沒有 arch），頭髮不動
CFG["fringe_brow"] = {k: v for k, v in CFG["brow_paint"].items() if k != "arch"}
CFG["brow_paint_r05"] = CFG["fringe_brow"]          # r05 的眉形（量舊輪用：FE_BROW=brow_paint_r05）
