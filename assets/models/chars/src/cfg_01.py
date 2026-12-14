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
    # 打草稿 5c（三角形預算 33,800／16,900）：衣領蓋住的脖子刪掉（hero01_rig 1b）；被 robe 蓋住的 pants／boots／shirt 減面下限 0.40 → 0.22、第 2 組 0.40 → 0.36（只桌機）；手機髮片 0.56 → 0.53
    neck_cover=dict(z=1.48, dist=0.03, objs=("robe", "cape", "shirt")),
    decimate_min=dict(desktop=[None, 0.22, 0.36, None]),
    head_ratio_m=0.45,                  # r09：0.55 → 0.50（眼窩加密多的面，手機版預算 16,900 內）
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
    # 臉部循環 r10：左右都拉到 22.5 mm（原本只拉左邊 3.8 mm → 左 24.4、右 20.7）：左 1.8、右 1.85，唇峰跟著同量
    mouth_shifts=[dict(side=-1, corner=0.0018, peak=0.0018, fade=0.012, z_full=0.006, z_fade=0.014, depth=0.020, smooth=0.6, resag=True),
                  dict(side=1, corner=0.00185, peak=0.00185, fade=0.012, z_full=0.006, z_fade=0.014, depth=0.020, smooth=0.6, resag=True)],
    mouth_shift=dict(side=-1, corner=0.0038, peak=0.0043, fade=0.012, z_full=0.006, z_fade=0.014, depth=0.020, smooth=0.6, resag=True),
    # 臉部循環 r08：側面嘴唇往前（中線 2.5、嘴角 2.8 mm；唇縫上 5→12 mm、下 13→21 mm 淡出；嘴角外 10 mm 淡出；表面往內 4→12 mm 淡出）
    # 臉部循環 r09：嘴唇往後縮回 1.25 mm（中線 2.5 → 1.25、嘴角 2.8 → 1.55 mm）
    lip_fwd=dict(center=0.00125, corner=0.00155, x_fade=0.010, z_up=(0.007, 0.013), z_dn=(0.013, 0.021), depth=(0.004, 0.012), corner_depth=(0.017, 0.022)),
    # 臉部循環 r09：唇縫焊回（face_r09.lip_weld）：每 0.5 mm 一欄量唇縫（穿洞的位置／上唇蓋過下唇的跳點）→ 高斯 1.5 mm 平滑 →
    # 縫上下 0.6 mm 內全收到這條線、1.6 mm 外不動（前方 6 mm 深度內）→ 縫上下 2.8 mm 內只平滑高度 3 次
    lip_weld=dict(sigma=0.0015, band=(0.0006, 0.0016), depth=0.006, smooth_r=0.0028, smooth_iters=3, smooth_k=0.5, corner_in=0.002),
    # 臉部循環 r09：眼窩深度（face_r09.orbit_depth；左右對稱、眼球不動、眼皮邊緣不動）
    #   摺痕：睫毛根上方 5.5 mm、內凹 0.9 mm（高斯 0.8 mm）、內眼角 1/3 處起、外眼角 +3 mm、外側收淡 50%
    #   摺痕以上到眉下緣往內 1.75 mm；眉骨外側 2/3 往前 1.5、往下 0.5 mm，眉頭那 1/3（含上方）往前 1 mm
    #   鼻根（中線、摺痕高度）往內 1.5 mm；內眼角往內 0.8 mm；下眼瞼往內 0.5 mm；淚溝（眼下 6～8 mm）往內 0.8 mm
    #   上眼皮到眉毛那區先細分一次（摺痕 2 mm 寬，原本網格做不出來）
    orbit_r09=dict(densify=dict(x=(0.003, 0.004), z=(0.0025, 0.0105)),
                   crease=dict(h=0.0055, depth=0.0009, sig=0.0008, t0=1 / 3, out=0.003, out_fade=0.5),
                   sulcus=dict(depth=0.00175, ramp=0.0015, top=0.0025),
                   brow=dict(fwd_out=0.0015, down_out=0.0005, fwd_head=0.0010, below=0.0025, above=0.004, above_fade=0.006),
                   nasion=dict(back=0.0015, r=(0.010, 0.014, 0.011)),
                   inner=dict(back=0.0008, r=(0.0045, 0.0045)),
                   lower=dict(depth=0.0005, start=0.0008, ramp=0.0015, end=0.006),
                   trough=dict(depth=0.0008, h=(0.006, 0.008), sig=0.0013, len=0.020), gap=0.0008),
    # 臉部循環 r08（有餘力）：鼻翼往下 3 mm（半徑 8 mm 餘弦）
    ala_down=dict(down=0.003, r=0.008),
    # 臉部循環 r08：左外眼角往太陽穴 3.5 mm（皮膚、眼球、睫毛同一個平滑位移場；瞳孔外 7 mm 起漸入、外角外 11 mm 淡出）
    # 臉部循環 r10：兩眼裂都到 26.5～27 mm（左 3.5 → 1.5、右 +1.0）、外眼角往上 1.2 mm（眼尾上揚；眼皮、睫毛動，眼球不動）
    eye_outer=dict(move={"L": 0.0015, "R": 0.0010}, lift={"L": 0.0015, "R": 0.0012}, x0=0.007, fade=0.011, z_full=0.006, z_fade=0.012, y_full=0.010, y_fade=0.020, keep_center=True),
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
    jaw_shade_r08=dict(k=0.15, nz=(0.05, 0.55), up=0.006, up_k=1.0, step=2),
    # 臉部循環 r09：下顎下緣往內 10 mm −18%、觀者右（角色左）再 −5%
    jaw_shade=dict(k=0.18, nz=(0.05, 0.55), up=0.010, up_k=1.0, step=2, viewer_right=0.05),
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
                 lower_down=(0.0014, 0.006),   # r10：2.9 → 1.4 mm（下唇紅 11.1 → 約 9.6 mm）
                  seam_sag=(0.0005, 0.009, 0.0025)),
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
    # 臉部循環 r09：下面四個（雙眼皮折線、眼周 AO、眼窩陰影、臉頰／鼻翼紅潤）改由 skin_r09 統一做，舊設定留 *_r08
    lid_crease=None, eye_ao=None, orbit_shade=None,
    lid_crease_r08=dict(h=0.0035, w=0.00045, fall=0.0014, k=(0.33, 0.44), tint=(0.15, 0.08, 0.06), above=dict(h=0.0028, k=0.12)),
    eye_ao_r08=dict(rays=12, dist=0.015, k=0.5, step=2, x=(0.006, 0.066), z=(-0.022, 0.030)),
    # 臉部循環 r03：眼窩陰影：睫毛根上方 3.5～9.5 mm（眉骨下到雙眼皮折線，約 6 mm 高）亮度 -18%；內眼角靠鼻樑那側一團 -15%
    orbit_shade_r08=dict(z=(0.0035, 0.0095), soft=0.0015, k=0.18, inner=dict(dx=0.002, dz=0.001, r=0.0045, k=0.15)),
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
    face_blush=0.0, face_blush_r08=0.45,                              # r03：0.35 → 0.45；另外鼻翼旁淡淡紅潤 (|x|, 相對眼睛高度, 半徑, 強度)
    nose_blush=None, nose_blush_r08=(0.017, -0.046, 0.009, 0.25),
    # 臉部循環 r03：膚色貼圖亮度 ×0.78（渲染後 face_eval 178 → 約 157，AgX 下貼圖 ×0.88 只降到 167）、彩度 ×0.9（不要那麼橘）
    skin_grade=dict(lum=0.741, sat=0.90, tint=(1.0, 1.0, 1.055)),   # r09：整體 −5%（0.78 → 0.741）、B ×1.055（色相對準 #c8957a 的比例 R:G:B＝1:0.745:0.61） face_forehead_clean=0.9, clean_top=0.042,
    # 臉部循環 r05：唇色 #b87a72（abs_tint：直接對準這個顏色，只保留明暗）、上下唇覆蓋 0.92、上唇（朝下）暗 8%；嘴角往外 3 mm 淡進膚色；
    # 唇縫線 #6e3f3a、寬 0.5 mm（嘴唇內側也同色，不再灰紫）；唇下陰影 3 mm 寬、亮度 -20%
    # 臉部循環 r07：唇色 #a87068 之外再 lum 0.80（評估打光下嘴唇會比貼圖亮；量到 #a87068 時下唇 ÷ 旁邊皮膚亮度 1.02、lum 0.85 時 0.93，要暗 10～15%）
    # 臉部循環 r08：r07 太暗、偏紫灰（像瘀青）→ lip_tint 見上、lum 0.80 → 0.95；下唇中間加高光（lower_hi：最多亮 22%）；唇縫線高度平滑寬度 3 → 7 格（seam_smooth）
    lip_geo=dict(lower=0.92, upper=0.92, edge=0.06, blur=3, lum=0.95, upper_lum=0.92, abs_tint=True, corner_fade=0.003,
                 lower_hi=dict(k=0.22, rx=0.0070, rz=0.0022, frac=0.50), seam_smooth=7, lower_lum=0.92,   # r09：下唇暗 8%
                 seam_col=(0.431, 0.247, 0.227), seam_w=0.0005, under_shade=dict(w=0.003, k=0.20)),
    lip_geo_r04=dict(lower=0.70, upper=0.85, edge=0.06, blur=3, lum=0.78, upper_lum=0.78),
    # 臉部循環 r09：皮膚明暗（facetex_r09.skin_pass；數字＝albedo 亮度變化）
    skin_r09=dict(
        eye=dict(mask=-0.12, under=(-0.22, -0.18), lid=0.05, lid_h=0.0020, lid_rough=0.35, crease_h=0.0055, crease=-0.30, crease_w=0.001,
                 lash_shadow=-0.15, lash_shadow_w=0.0015, trough=-0.10, trough_h=(0.005, 0.008), trough_w=0.005, trough_len=0.020,
                 trough_tint=(-0.02, -0.03, 0.03)),
        forehead=dict(k=0.08, w=0.050, h=0.040, fe=0.015, rough=0.38),
        temple=dict(k=-0.12, tint=(-0.01, 0.0, 0.03)),
        cheekbone=dict(k=0.10, dx=0.010, dz=0.015, r=(0.0175, 0.0075), ang=15),
        hollow=dict(k=-0.15, viewer_right=-0.05, p0=(-0.004, 0.032), stop=0.010, w=0.015),
        nose=dict(side=-0.15, side_nx=(0.15, 0.45), side_x=(0.0075, 0.0105), side_w=0.0045, mid=0.12, mid_w=0.003, tip=0.15, tip_r=0.006, tip_red=0.04,
                  ala=-0.25, ala_c=(0.004, 0.0005), ala_r=(0.0050, 0.0060), ala_w=0.003, nostril=-0.60),
        mouth=dict(nl=-0.08, nl_off=0.002, nl_out=0.008, nl_w=0.004, sulcus=-0.20, sul_w=0.030, sul_z=(0.004, 0.008),
                   chin_dark=(0.016, 0.012, -0.10), chin_hi=(0.008, 0.006, 0.06)),
        stubble=dict(a=0.0, cell=0.00035, col=(0.30, 0.34, 0.35)),
        blood=dict(k=0.07, cheek=(0.040, 0.030, 0.016, 0.013), cool=0.6),
        ao=dict(rays=16, dist=0.015, k=0.35, step=4, ymin=0.02),
        light=dict(dir=(0.40, 0.69, 0.60), rays=5, cone=6.0, dist=0.25, soft_mm=10.0, k=0.20, ref_pct=75),
        keep_mid=1.0, neck_fade=(0.025, 0.006),     # 眼下到鼻翼平均亮度維持（整體 −5% 在 skin_grade）；下巴底下 6～25 mm 淡出（脖子接全身皮膚貼圖）
        cavity=dict(concave=-0.10, convex=0.05),
        rough=dict(base=0.50, groove=0.55, nose=0.37, lips=0.42),
        pores=dict(base=0.25, lid=0.10, forehead=0.20, lips=0.05, cell=0.00030, big=1.3, big_k=1.4, thr=(0.68, 0.86), bump=0.15, bump_cell=0.0012, K=2.5),
        lip_lines=dict(k=0.35, spacing=0.0008, w=0.00018, wobble=0.6),   # r10：唇紋
        wrinkle=dict(k=0.10, fh_period=0.007, fh_w=0.0006, crow_ang=(-30, -12, 6, 24), crow_w=0.00035)),
    # 臉部循環 r10（比例研究＋照片）：face_r10.sculpt 依序做的位移場（公尺）
    r10=dict(
        nasion=dict(up=0.0045, fwd=0.0040, c=0.3, x=(0.006, 0.014), z_dn=(0.008, 0.025), z_up=(-0.001, 0.004)),
        nose_tip=dict(back=0.0033, up=0.0010, r=(0.012, 0.014, 0.012)),
        nose_rot=dict(deg=7.0),
        lips=dict(up=0.0010, lo=0.0045, seam_blend=0.0015, x_full=0.55, x_out=0.35, depth=0.012, chin_keep=1.0),
        chin_down=dict(down=0.002, x=(0.025, 0.055), neck=0.020, ymin=0.05),
        zyg=dict(d=0.0025, x=(0.050, 0.064), z_ext=(0.010, -0.005), fade=0.012),
        gonion=dict(up=0.003, back=0.0015, inw=0.0010, r=(0.018, 0.018, 0.018), lm=True),
        photo_fit=None),
    # 臉部循環 r10：照片投影（face_photo_project.py）。photos＝各照片的偏好權重；skip_paint＝不再畫程序化的痣、眉毛（照片有）
    photo_r10=dict(photos=dict(front=1.0, q34L=0.75, q34R=0.75, side=0.6), step=2, f0=4200.0, tps_lam=2e-3,
                   hair_z=0.024, hair_lum=0.42, hair_rel=0.72, ear_back=0.012, hairline_cut=(0.048, 0.055), neck_fade=(0.022, 0.004), sclera_lum=0.55, delight=0.85, lo_mm=4.0, seam_mm=6.0, flat_mm=(8.0, 30.0), flat_k=0.5,
                   moles=dict(keep=5, thr=0.84, min_px=4, max_px=900), tone_match=0.6, ao_k=0.25, rough_from_photo=0.08,
                   stubble=dict(a=0.05, cell=0.00022, thr=(0.80, 0.90), col=(0.20, 0.19, 0.18)), skip_paint=True,
                   debug_dir="face_loop/r10/photo_debug"),
    face_mat=dict(spec=0.5, coat=0.05, coat_rough=0.3, normal_strength=1.0),
    eye_catchlight=[(0.0020, 0.0024, 0.00085, 0.95), (-0.0016, -0.0018, 0.0004, 0.45)],
    face_z=1.575,
    eye_iris=(0.40, 0.235, 0.125), eye_sclera=0.88, eye_pupil_lum=0.085,
    # 臉部循環 r03：虹膜平均色對準 #3a2418；眼睛反光：粗糙 0.06 → 0.25、清漆 1.0 → 0、反射強度 0.5 → 0.12（KHR specular）
    # → 補光不再在虹膜上反成一大塊灰（眼神光用貼圖畫的）
    eye_iris_mean=(0.227, 0.141, 0.094), eye_gloss=dict(rough=0.05, coat=0.0, spec=0.10),   # r10：粗糙 0.25 → 0.05（濕潤、高光清楚）；反射 0.12 → 0.10（眼球只有 172 面，太亮的反射會照出一塊塊平面）
    # 臉部循環 r10：眼白暖灰（sRGB 約 (218, 208, 199)）；tearline 寬 0.4 mm；eye occlusion（上眼皮下方最暗、眼角暗、中間透明）
    eye_sclera_tint=(1.0, 0.955, 0.915),
    eye_r10=dict(tear=dict(n=22, w=0.0004, below=0.00015, out0=0.00045, out1=0.00012, rough=0.03, spec=0.5, alpha=0.45, col=(0.95, 0.86, 0.85)),
                 occ=dict(nu=15, nv=9, ext=0.0012, r_add=0.00015, top=0.80, top_from=0.35, corner=0.35, corner_w=0.18, bottom=0.18, bottom_w=0.18,
                          max=0.85, col=(0.10, 0.06, 0.05))),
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
    hair_cap=dict(shrink=1.0, offset=0.0025, clip=(1.646, 0.035), side_clip=(1.562, 0.024), tris=800, min_z=1.540, flush=(-0.0003, 0.0010, 1.62),     # 5c：tris 1100 → 800（三角形預算）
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
    hair_keep_m=0.53, hair_keep_front_m=(1.64, 0.10),          # 手機版：髮片留 56%、額前瀏海全留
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

# ==== 打草稿模式（2026-12-10）：從 MPFB 中性素臉重新開始 ====
# 切換：環境變數 FACE_MODE＝"sketch"（預設）或 "r10"（回到前 10 輪的臉，設定完全沒動）。
#   例：FACE_MODE=r10 python run_all.py 01
# sketch：身體／臉部 MPFB 目標全部回中性，只留年齡 24、男性、東亞（MPFB asian 1.0）、身高；
#         前 10 輪的臉部雕刻、套圖、照片投影全部不套用；頭部外輪廓只用包覆晶格（sketch_lattice）變形，五官跟著整塊動。
import os as _os
FACE_MODE = (_os.environ.get("FACE_MODE") or "sketch").strip()
CFG["face_mode"] = FACE_MODE
if FACE_MODE == "sketch":
    # 第 6 步（sketch_detail）要重新打開的舊模組設定：先存一份（下面會被關掉），檔案最後的 sketch_detail 段再拿來改
    _R10_DETAIL = {k: CFG[k] for k in ("photo_r10", "skin_r09", "eye_r10")}
    CFG.update(
        macro={"gender": 1.0, "age": 0.478, "muscle": 0.5, "weight": 0.5, "proportions": 0.5,
               "height": 0.42, "cupsize": 0.5, "firmness": 0.5,
               "race": {"asian": 1.0, "caucasian": 0.0, "african": 0.0}},
        targets={},
        # 前 10 輪的臉部雕刻（r00～r10）全部關掉
        sculpt=[], eye_grow=None, mouth_reshape=None, lip_close=None, lip_bow=None,
        eye_reshape=None, eye_region=None, jaw_reshape=None, landmark_fit=None,
        mouth_shifts=None, mouth_shift=None, nasion_sculpt=None, lip_fwd=None, ala_down=None, eye_outer=None,
        lip_weld=None, orbit_r09=None, r10=None,
        eye_small=1.0, brow_thick=1.0, brow_lift=(0.0, 0.0, 0.0), brow_inner=None,
        # 套圖、照片投影、r09／r10 的皮膚與眼睛附件也關掉（臉用 MPFB 皮膚＋程序化底色）
        photo_r10=None, skin_r09=None, eye_r10=None, jaw_shade=None,
        # 第 2 步：包覆變形（只管頭的外輪廓，五官整塊跟著動）。控制點由 src/face_sketch_fit.py 解出來，寫在 face_sketch/lattice_s2.json：
        #   type="cage"＝控制網格 58 點（7 圈×8＋頂底）＋Mesh Deform（現在用這個）；沒有 type＝規則晶格 res（4×3×5＝60，太粗，誤差 10 mm 以上，留著對照）
        sketch_lattice=dict(res=(4, 3, 5), file="face_sketch/lattice_s2.json",
                            pad=(0.012, 0.012, 0.010), below_chin=0.045, neck_fade=(0.030, 0.012),
                            # 校準 2a（face_sketch.apply_ears，控制網格之後）：耳長照輔助線 63、往後貼頭（yaw None＝自動找最小角度讓外突 ≤ protrusion mm，H4）、
                            # 上半部往內折 fold°（正面看耳朵上緣不往外翻）、側面上緣修圓（上緣 round_h×耳長的帶壓到圓弧下，軟上限 round_soft mm；H10）；
                            # 周圍皮膚 fall mm 內調和內插、沿頭皮滑。lattice_s2.json＝校準 2a 重解（舊的存成 lattice_s2_v1.json）
                            ears=dict(fall=12.0, fold=8.0, yaw=None, yaw_max=25.0, protrusion=9.0, round_h=0.35, round_soft=2.0, round_k=1.0)),
    )
# 第 3 步：大面（src/face_sketch_planes.py，build_body 在包覆變形之後套用）。座標：相對瞳孔的 mm（X 角色右、Y 往前（0＝眼球前緣）、Z 往上）
#   protect：五官遮罩（橢球，核心以內固定不動，外圈漸進）；squeeze：下半臉照正面輪廓輔助線往內收；
#   jaw：下顎下緣切面（sub_len／sub_rise＝下巴底面往後到頸頦點的長度、升高；neck_lean＝脖子前面往後傾的角度，照片量到頸頦角約 105°）；
#   planes：每個大面一個橢球區域（c 中心、r 半徑），flatten＝往平均平面壓 k、offset＝沿法線推 mm；lines：評估圖上畫的大面分界線。
if FACE_MODE == "sketch":
    CFG["sketch_planes"] = dict(
        protect={
            "eye": dict(c=(31.4, -6, 0), r=(17, 16, 12), core=0.75, sym=True),
            "nose": dict(c=(0, 5, -27), r=(19, 30, 33), core=0.72),
            "mouth": dict(c=(0, -2, -79), r=(31, 24, 14), core=0.75),
        },
        squeeze=dict(k=1.0, min=0.75, max=1.10, passes=4, top=-3, upper_min=0.97, neck_margin=8, below_chin=20),
        ear_fade=12,
        jaw=dict(sub_len=44, sub_rise=3.5, neck_lean=28, floor_pow=0.35, ramus_top=-82, ramus_depth=10, ramus_k=0.6,
                 back_bias=5.0, tip_back=0, rim=7, rim_k=0.5, rim_front=5),
        planes=[
            # snap＝中心貼到皮膚（y：從正前方打、x：從側面打），depth＝貼好後再往內（−）／外移 mm
            # 額頭正面：照側面額頭輔助線（眉上 p0、往後傾 12°）壓平
            dict(name="額頭正面", op="flatten", c=(0, 8, 56), r=(26, 30, 40), core=0.75, k=0.9, n=(0, 0.9781, 0.2079), anchor=(0, 9.98, 21.0)),
            dict(name="額頭側面", op="flatten", c=(50, -25, 45), r=(14, 22, 26), core=0.65, k=0.8, sym=True, snap="x"),
            dict(name="太陽穴", op="offset", c=(60, -45, 10), r=(12, 18, 18), core=0.35, mm=-1.5, sym=True, snap="x"),
            dict(name="眉骨", op="offset", c=(24, 0, 18), r=(20, 12, 6), mm=1.8, sym=True, snap="y"),      # 校準 2a：1.2 → 1.8（H9 眉骨陰影）
            # 校準 2a（H9 鼻根立體）：鼻根中間往前、兩側（內眼角上方）往內 → 兩眼之間不是平的
            dict(name="鼻根", op="offset", c=(0, 0, 4), r=(5, 8, 7), mm=0.6, snap="y"),
            dict(name="鼻根兩側", op="offset", c=(11, 0, 3), r=(5, 8, 7), mm=-0.8, sym=True, snap="y"),
            dict(name="顴骨正面", op="flatten", c=(44, 0, -22), r=(13, 12, 12), core=0.65, k=0.85, sym=True, snap="y"),
            dict(name="顴骨側面", op="flatten", c=(60, -30, -20), r=(9, 16, 9), k=0.7, sym=True, snap="x"),
            dict(name="臉頰凹", op="offset", c=(46, 0, -58), r=(12, 14, 14), mm=-2.4, sym=True, snap="y"),
            dict(name="臉頰面", op="flatten", c=(46, 0, -58), r=(12, 14, 14), k=0.6, sym=True, snap="y"),
            dict(name="下顎側面", op="flatten", c=(40, -40, -95), r=(12, 22, 14), k=0.8, sym=True, snap="x"),
            dict(name="下巴正面", op="flatten", c=(0, 0, -109), r=(15, 12, 10), core=0.65, k=0.85, snap="y"),
            dict(name="下巴前推", op="offset", c=(0, 0, -111), r=(18, 14, 12), dir=(0, 1, 0), mm=1.6, snap="y"),
            # 校準 2a（H11 不要錐子臉）：下顎角往外撐出轉折、下巴兩側往外（下巴不尖）
            dict(name="下顎角", op="offset", c=(55, -40, -77), r=(9, 18, 11), mm=5.0, sym=True, snap="x"),     # 校準 2b：3.5 → 5.0（A8 下顎角點皮膚寬 114.2 → 目標 118）
            dict(name="下巴兩側", op="offset", c=(22, -3, -105), r=(8, 10, 8), mm=0.0, sym=True, snap="y"),     # 校準 2b：1.0 → 0（下巴寬 +2.1）
        ],
        # 校準 2a（H6 頭頂網格稜角 ≤ 15°）：頭蓋加密（face_sketch_planes.densify_crown，大面之後）
        crown=dict(z_above=4.0, front_skip=8.0, cuts=1, smooth=0.7, iters=10, lam=0.5, mu=-0.53, fix_iters=0, adapt_passes=1, adapt_deg=13.0, adapt_iters=10),
        # 校準 2b（H2b 頭頂弧形）：2a 的頭頂是平頂＋兩個圓角＋直立兩側、俯視方形帶後角 → 頭蓋往分段橢球徑向投影（face_sketch_planes.shape_crown）
        crown_shape=dict(eu_depth=60.0, az_low=120.0, op_depth=95.0, az_low_back=60.0, c_depth=70.0, back_drop=20.0, z_lo=4.0, fade_z=10.0, front0=25.0, front_fade=35.0, k=1.0, iters=10),
        smooth=dict(lam=1.0, hard=6.0, iters=800),
        lines=[
            # 大面分界線（評估圖上畫的結構線）。有 mm 的同時是雕刻：＋凸稜、−凹線（width＝影響寬度 mm）
            dict(name="顳線", proj="y", pts=[(40, 24), (38, 45), (40, 72)], sym=True, mm=0.8, width=6),
            dict(name="眉骨上緣", proj="y", pts=[(4, 25), (22, 27), (44, 21)], sym=True),
            dict(name="顴骨外緣", proj="y", pts=[(54, -10), (59, -22), (56, -34)], sym=True, mm=1.2, width=6),
            dict(name="顴骨下緣", proj="y", pts=[(61, -30), (48, -40), (36, -46)], sym=True, mm=-1.6, width=6),
            dict(name="顴骨內緣", proj="y", pts=[(26, -12), (31, -28), (36, -46)], sym=True),
            dict(name="顴弓下緣", proj="x", pts=[(-25, -36), (-45, -32), (-66, -28)], sym=True, mm=-1.0, width=6),
            dict(name="口周", proj="y", pts=[(36, -46), (33, -70), (28, -92)], sym=True),
            dict(name="下顎側面前緣", proj="y", pts=[(28, -92), (20, -108)], sym=True),
            dict(name="下巴正面", proj="y", pts=[(-14, -100), (-15, -112), (-10, -119), (10, -119), (15, -112), (14, -100)]),
            dict(name="下顎下緣", proj="x", pts=[(-17, -119.5), (-40, -110), (-70, -97)], sym=True),
            dict(name="下顎枝後緣", proj="x", pts=[(-70, -97), (-73, -80), (-76, -62)], sym=True),
            dict(name="下顎枝後凹", proj="x", pts=[(-76, -96), (-78, -80), (-80, -62)], sym=True, mm=-2.5, width=6, draw=False),
        ],
    )
# 第 4 步：五官定位（src/face_sketch_features.py，build_body 在大面之後套用）。五官整塊移動：只平移＋等比縮放（眼睛可以繞內眼角微轉），不改形狀。
#   每塊：core_r＝核心廣義橢球半徑（mm，p＝指數，越大越方）、core_off／core_dx..＝核心中心相對樞紐的偏移、fall＝外圍漸進寬度（mm）。
#   eye：w_ipd 眼寬÷瞳距、icd_ipd 內眼角距÷瞳距（量測、畫目標用；瞳孔不動時由眼型決定）、tilt 眼角傾斜（°）、pivot_dy 縮放樞紐在瞳孔前緣前方 mm（眼皮不要往前鼓）
#   nasion：側面最凹點 → 瞳孔上 2.5 mm（輔助線 nasion）；nose：ala_w 鼻翼寬 mm（鼻底留在鼻底線）；
#   mouth：half_w 嘴角半寬、sto_ratio＝sto-me ÷ sn-sto（研究 1:2，範圍 1.8～2.2；1.8 最靠近嘴線）、E-line 上／下唇目標（整塊只能對平均）；
#   ear：上緣→眉線、下緣→鼻底線、前緣→側面輔助線；brow：只記目標（眉毛畫在貼圖上，第 6 步用），iris_r＝虹膜半徑（眉峰在外側虹膜邊緣上方）
if FACE_MODE == "sketch":
    CFG["sketch_features"] = dict(
        eye=dict(w_ipd=0.45, icd_ipd=0.58, tilt=6.0, pivot_dy=4.0, rigid_mm=1.5, soft=4.0, core_dx=1.5, core_dy=-6.0, core_dz=0.0, core_r=(15.5, 14.0, 10.5), p=2.0, fall=12.0),
        nasion=dict(core_r=(7.0, 8.0, 6.0), fall=10.0, dy=0.0),
        # 校準 2b：鼻寬 al-al 目標 35.5（2a 量 33.5，−1.1 SD；5b 會再收約 0.5）→ ala_w 34 → 36；嘴寬 47.5（5b 嘴角各往外 0.45）→ half_w 22.5 → 23.3
        nose=dict(ala_w=36.0, dy=-2.0, core_off=(0, 3.0, 13.0), core_r=(21.0, 15.0, 15.0), p=3.0, fall=8.0, soft=3.0),
        mouth=dict(half_w=23.3, sto_ratio=1.8, eline_upper=-1.0, eline_lower=1.0, eline_bias=0.4, core_off=(0, 2.0, 0), core_r=(32.0, 18.0, 14.0), p=3.0, fall=10.0, soft=3.0),
        ear=dict(fall=12.0, slide=True),       # slide：耳朵周圍的皮膚只沿頭皮滑（不然耳根前面的臉輪廓會被推出去）
        brow=dict(iris_r=5.9, head_dz=0.0, peak_dz=0.0),
        lip_seal=dict(sigma=0.0015, band=(0.0006, 0.0016), depth=0.006, smooth_r=0.0028, smooth_iters=3, smooth_k=0.5, corner_in=0.002),
        fix_passes=1, slide=False,
    )
# 第 5 步：五官形狀（src/face_sketch_shapes.py，build_body 在五官定位之後套用）。5a＝眼型（eyes），5b 鼻／唇／輪廓之後加。
#   座標：每隻眼睛 u＝往外（mm，相對瞳孔）、z＝相對瞳孔（mm）
if FACE_MODE == "sketch":
    CFG["sketch_shapes"] = dict(
        eyes=dict(
            # 眼球重做：segs 一圈段數、rings 每圈離眼軸的角度（°）；iris_d＝虹膜直徑目標 mm（退掉第 4 步 ×1.36）
            ball=dict(segs=20, rings=(4, 9, 15, 22, 30, 39, 49, 60, 74, 92, 115), iris_d=11.65,       # iris_d＝水平可見虹膜直徑（HVID）
                      # 5c：眼球半徑 22.0 → radius mm（前緣、眼軸、瞳孔不動，球心往前移）。最小值的算法見 face_sketch/s5c/measures_5c.md E1：
                      #   外眼角往外 2 mm（眼皮包住眼球的那段）離眼軸 17.4 mm 要在貼合範圍 hug.max_angle 80° 以內 → R ≥ 17.4 / sin 80° = 17.7
                      radius=17.7, ref_R=22.0),     # ref_R：5a 的眼球半徑；眼皮變薄的目標加上兩球面深度差（眼皮前表面留在 5a 位置）
            # 局部加密：上眼皮 u（內角外 u_pad[0]～外角外 u_pad[1]）、z＝睫毛線上 z[0]～z[1] mm 的面，各邊切 cuts 刀
            densify=dict(u_pad=(1.0, 2.0), z=(0.5, 9.0), front=0.010, cuts=1, on=True),
            # 眼裂：上下眼皮目標曲線（控制點 (u, z) mm，兩端自動接內外眼角錨點）。內角 z 往上 inner_dz（下眼皮才有地方往下彎）、外角 x 收回 outer_retract。
            #   hold／fall_up／fall_lo：眼皮組織從睫毛線起 hold mm 內整塊照移、再往上（下）fall mm 漸弱到 0；socket＝眼球面內幾 mm 以上不動
            lids=dict(iters=4, gain=1.0, smooth=6, final_rounds=3, du_smooth=5, deadband=0.06, hold=0.6, fall_up=6.5, fall_lo=10.0, taper=3.0, socket=3.0, inner_dz=0.4, outer_dz=0.0, outer_retract=0.3,
                      upper=[(-12.3, -2.3), (-10.8, -0.4), (-8.5, 1.7), (-5.5, 3.35), (-2.5, 4.10), (-1.5, 4.13), (0.5, 4.10), (3.5, 3.80),
                             (6.5, 3.2), (9.5, 2.15), (12.0, 0.75), (13.8, -0.2)],
                      lower=[(-12.0, -3.9), (-9.5, -4.02), (-6.0, -4.15), (-2.0, -4.27), (1.5, -4.33), (5.0, -4.14), (8.5, -3.45), (11.5, -2.15), (13.8, -1.2)]),
            # 眼皮貼合：gap＝離球面 mm、deep＝球面內多深以內算「穿進去」（再深是眼窩；沿球面往外展開 unroll×深度）、reach＝內面多遠以內拉回（離睫毛線 rim mm 以外）、max_angle＝離眼軸幾度以內
            hug=dict(gap=0.05, deep=3.0, reach=2.5, max_angle=80, rim=1.5, unroll=1.0, back=2.5),
            # 淚阜：內角往外 du mm、半寬 ru、半高 rz、高 h（離球面 mm）、tilt＝鼻側那半往下 mm、sink＝邊緣埋進球面 mm
            caruncle=dict(du=1.4, dz=-0.15, ru=1.4, rz=0.9, h=0.55, tilt=0.35, sink=0.08, grid=(6, 5)),
            # 板收進去：上眼皮底下的板比前緣低就整塊沿球面往上轉（u 從 u[0] 到外角外 2 mm、睫毛線上 above mm 內、離球面 dist mm 內）
            tuck=dict(u=(2.0, 0.0), above=3.0, dist=3.0, extra=0.1),
            # 細節：雙眼皮（內雙）、眉下凹面、兩眼之間橫稜（見 face_sketch_shapes.lid_details）
            details=dict(
                crease=dict(band=1.35, band_depth=0.05, crease_depth=0.05, crease_sig=0.35, fold=0.25, fold_at=1.3, fold_w=1.4,
                            in_start=2.0, in_fade=3.0, out_ext=2.0, out_fade=3.0),
                sulcus=dict(brow_z=13.0, start=2.5, depth_in=0.0, depth_out=1.5),     # 5c：1.8 → 1.5（小眼球之後外側凹面多 0.2 mm）
                ridge=dict(rx=12.0, fade=2.5, z0=-3.0, z1=14.0, zfade=2.0, k=1.0, passes=3,
                           smooth=dict(x=(9.5, 14.5), z=(-3.8, 5.0), iters=4, lam=0.5)),     # 5c：內眼角內側小凹（小眼球之後 0.33 mm）
            ),
            # 睫毛重做：u_in／u_out＝從內／外眼角往內縮 mm（寬度 ≤ 眼裂寬）、segs 段、rows 列、len＝沿睫毛線（0 內→1 外）的長度 mm、
            #   pitch＝根部→髮尖的仰角（°，＋往上翹）、flare＝往外張開角（內、中、外）、layers＝(長度倍數, 彎曲指數, uv 位移)、root_in＝根部埋進皮膚 mm
            lashes=dict(root_in=0.08, upper_n=170, lower_n=45, tex=(1024, 512), color=(0.03, 0.024, 0.02),
                        upper=dict(u_in=1.5, u_out=0.4, segs=20, rows=3, u_repeat=1.0, len=[(0, 5.8), (0.35, 7.2), (0.75, 7.9), (1.0, 6.6)],
                                   pitch=(-8, 62), flare=(-5, 8, 28), layers=[(1.0, 1.6, 0.0), (0.82, 1.2, 0.37)]),
                        lower=dict(u_in=4.0, u_out=1.0, segs=12, rows=2, u_repeat=1.0, len=[(0, 2.2), (0.6, 3.4), (1.0, 3.0)],
                                   pitch=(-15, -50), flare=(0, 10, 25), layers=[(1.0, 1.3, 0.0)])),
            # 眼窩攤平：球面內 thr mm 以上的點 → 球面內 inset mm 的同心球面，方向調和放鬆 iters 次
            socket=dict(thr=0.3, inset=1.0, iters=300),
            # 切向放鬆：離球面 in～out mm、眼軸前方的點，只沿表面滑 lam×iters
            relax=dict(**{"in": -0.5, "out": 6.0}, lam=0.3, iters=10),
            # 修翻面：眼睛 radius mm 內翻面的頂點＋ring 圈鄰點，拉普拉斯 lam×iters，重複 rounds 輪；睫毛線 ±pin mm、離球面 pin_dist mm 內的點釘住
            flips=dict(radius=30, ring=1, lam=0.5, iters=3, rounds=12, pin=0.0, pin_dist=2.5),
            # 眼皮變薄：睫毛線正前方皮膚離球面的目標（s＝離睫毛線高度 mm → 離球面 mm），fade＝往眉毛（往下）漸弱的範圍
            thin=dict(upper=[(0, 1.3), (1.2, 1.75), (3, 3.6), (6, 6.4), (9, 7.9)], lower=[(0, 1.3), (1, 1.7), (2.5, 2.4), (5, 3.5)],
                      fade_up=(8.0, 12.0), fade_lo=(4.0, 7.0), u_pad=2.5,
                      comp=1.0, comp_lo=0.0, comp_s=(1.5, 3.5)),     # 5c：小眼球補償（上眼皮、離睫毛線 1.5→3.5 mm 漸強；下眼皮不補，邊緣厚才不會 > 2 mm）
        ),
        # ---- 5b-1 鼻型（face_sketch_shapes.apply_nose；mm）----
        nose=dict(
            # 加密：鼻頭與鼻小柱（|x| < rx、Sn 下 1.5 mm 到 Prn 上 up mm）
            densify=dict(rx=9.0, up=7.0, cuts=1, dorsum_x=12.0, groove_x=(13.0, 21.0), groove_z=(0.0, 13.0),
                         tip2=dict(rx=6.5, dz=3.5, dy=4.0, cuts=1)),      # 5c：鼻頭前表面（|x|<rx、Prn±dz、Prn 後 dy 內）再切一刀，表現點不在兩欄之間跳
            # 鼻頭往前 dy、往上 dz：核心＝Prn 周圍橢球（rx, ry, rz）；支撐＝鼻子（下半 |x| < xw）；Sn 上 sn_pin 內、|x| > ala_pin 的鼻翼根、鼻根、上唇固定
            tip=dict(dy=5.5, dz=2.4, col_dz=-0.35, col_t0=0.3, rx=7.0, ry=5.0, rz=4.5, xw=19.0, sn_pin=1.8, ala_pin=15.5),
            # 鼻頭表現點：|x| < xd 加 dy＝−β·k·xd²·(1−(x/xd)²)²（k＝鼻頭圓弧彎度，β>0.5 出現兩個表現點）；xd 外側往內收 narrow；高度 Prn−6～＋up1（＋up0 起漸弱）
            tip_shape=dict(xd=4.0, k=0.07, beta=0.6, narrow=0.6, up0=1.0, up1=5.0),
            # 鼻背（舊版解析補平，會做出一條木板狀的脊，不用了）：N 下 top ～ Prn 上 bot 之間補平凹陷＋lift；x 權重 |x| < w0 全量、w0＋fall 外 0
            dorsum=None,
            # 鼻背脊（跟鼻頭一起解調和）：|x| < w 的鼻背整排照「N−top 往前墊 lift → 移動後的鼻尖」直線移；鼻頭上方 Prn＋brk_z（σ brk_s）往後留 brk 的鼻頭上凹
            ridge=dict(w=3.0, top=5.0, bot=6.0, lift=0.5, brk=0.3, brk_z=6.0, brk_s=2.0, flat=0.0, spread=1.45, sx=(4.0, 9.0), spread_z=(15.0, 4.0)),
            # 鼻翼溝：Sn 上 z0～z1、鼻翼外緣往外 off mm，沿法線挖 depth、寬 sig
            groove=dict(z0=2.0, z1=12.0, off=1.6, depth=1.5, sig=1.2),
            # 鼻孔內收：鼻翼緣（Sn 上 rim_h 以下、|x| x0～x1）往下 down、往內 in
            nostril=dict(x0=5.0, x1=13.0, rim_h=2.5, fade=3.0, down=-2.2, **{"in": 0.0}),     # down＜0＝鼻翼緣往上（海鷗翅、鼻小柱露出）。試過往下／往內收：3/4 鼻孔面積幾乎沒變、還把鼻翼寬拉窄，見 LOG
        ),
        # ---- 5b-2 唇形（face_sketch_shapes.apply_lips；mm，z 相對唇縫 F7）----
        lips=dict(
            # 加密：唇紅上下緣 ±band 的帶切 cuts 刀；人中 |x| < phil_x 切 1 刀
            densify=dict(band=1.6, cuts=2, phil_x=8.0, corner_keep=4.0),     # cuts 3 → 2：三角形超出預算（見 LOG），白唇線因此做不細
            # 唇紅高：上緣目標 upper＝(|x|, 高) 控制點（中線 7、唇峰 5.5 mm 處 8.2 → 下凹 1.2）；下唇紅 ×lower_k；low_H＝唇縫下幾 mm 以下不動
            #   唇峰：上緣附近（σ bow_sz）|x| < bow_x 的 x 乘 bow_s（MPFB 唇峰那欄在 4.5 mm → 5.5 mm）；sn_keep＝Sn 下幾 mm 以上不拉（Sn 錨點）
            vert=dict(upper=[(0.0, 6.8), (2.6, 7.3), (5.5, 7.85), (8.0, 7.1), (11.0, 6.0), (14.0, 4.6), (17.0, 3.1), (20.0, 1.2)],
                      lower_k=0.87, low_H=30.0, sn_keep=3.5, bow_s=1.23, bow_sz=3.0, bow_x=(7.0, 11.0)),
            # 人中柱：y＋col（σ col_s），柱的 |x| 從唇峰 x_bot 到 Sn x_top；中間溝 −groove
            philtrum=dict(col=1.5, col_s=1.0, x_top=4.0, x_bot=6.3, groove=0.4, sn_fade=(8.0, 4.5)),
            # 白唇線：上緣上方／下緣下方 at mm、沿法線 h mm、σ s；下唇 ×lower_k
            roll=dict(at=1.0, h=0.6, s=0.3, lower_k=0.6),
            # 唇珠：上唇紅中段往前 fwd（x σ sx、唇縫上 z、σ sz），唇縫中線往下 down（0：往下會把唇縫錨點 F7 拉低、上唇：下唇＋下巴掉到 1.8 以下，見 LOG）
            tubercle=dict(fwd=0.9, down=0.0, sx=3.0, z=2.5, sz=1.8),
            # 嘴角：往外 out、往後 back（半徑 r）；嘴角外 dim_dx 的凹 dimple（σ dim_s）
            corner=dict(out=0.45, back=2.5, r=3.0, r_back=6.0, dimple=1.8, dim_dx=1.5, dim_s=1.2),
            # E-line：上唇往前後 up_dy（唇縫上 up_h 內）、下唇 lo_dy（唇縫下 lo_h 內）；頦唇溝 Sl 往後 sl_dy（σ sl_sz）；x 權重 x0～x1 漸弱
            # 唇縫兩端加深：嘴角內 x0→x1 mm 漸強、唇縫上下 σ seam_h 往後 depth
            seam_end=dict(x0=8.0, x1=3.0, seam_h=0.8, depth=1.5),
            eline=dict(up_dy=-1.3, up_h=12.0, lo_dy=1.2, lo_h=13.0, sl_dy=0.2, sl_sz=3.0, x0=14.0, x1=26.0),
            # 5c：唇縫再焊一次（face_r09.lip_weld，參數同第 4 步 lip_seal）→ 中線上下唇密合、唇縫兩端最深
            weld=dict(sigma=0.0015, band=(0.0004, 0.0010), depth=0.005, keep_end=7.0, smooth_r=0.0028, smooth_iters=3, smooth_k=0.5, corner_in=0.002),
        ),
        # ---- 5b-3 第 3 步殘差（face_sketch_shapes.apply_contour；mm）----
        contour=dict(
            # 顴骨到眼線：正面剪影在雙顴高度＋zy_keep～眼線＋top 之間超出臉寬線＋keep 的部分收進來（剪影往內 band mm 內的臉側點）
            # 5c：顴骨到眼線改用 C2b 量法（只量臉部皮膚，排除耳朵＋耳屏前 excl mm），超出（−keep）的地方往內收；y 從耳屏前 y0→excl mm 漸強、
            #     耳屏前 front[0]→front[1] mm 漸弱（顴骨正面不動）、剪影往內 band mm 內、眼線上 top mm 以上不動
            cheek_skin=dict(excl=10.0, keep=0.3, y0=3.0, front=(32.0, 40.0), band=16.0, top=3.0, rounds=1, gain=1.0, zy_keep=3.5, zsig=5.0, cap=1.2),
            cheek=None,     # 試過收臉側：正面剪影在眼線高度會換成耳前（耳朵固定、不能收），超出量反而變大（1.68 → 6.4），見 LOG
            # 額頭：中線比額頭輔助線後退的部分往前補 gain 倍；眉間上 z0 起漸強；|x| x0～x1 漸弱
            forehead=dict(gain=1.0, z0=4.0, x0=25.0, x1=60.0),
            # 下顎角：下顎枝後緣線繞上端（耳垂−z1）轉到 tilt°（跟垂直的夾角，負＝往上往後；s5a −23°）；Go＋below[0]～[1] 從 0 漸強（下緣不動）；離後緣線 σ sy；|x| > x_min
            gonion=dict(tilt=-11.0, z1=6.0, below=(1.0, 8.0), sy=7.0, x_min=32.0),
            # 下顎下緣：底面量法離 Me→Go 線超過 tgt mm 的點，附近（半徑 r）往線那邊移回
            jaw_floor=dict(tgt=0.8, r=3.0),
        ),
        # ---- 5b 網格（apply_mesh）：切向放鬆（嘴角、人中、鼻；唇紅頂點與嘴角 pin_r 內釘住）＋全身翻面修正（眼睛 30 mm 內不碰）----
        mesh=dict(relax=[dict(at="corners", r=15.0, iters=4, lam=0.4), dict(at="philtrum", r=9.0, iters=3, lam=0.3), dict(at="nose", r=14.0, iters=3, lam=0.3)], pin_r=3.0,
                  flip_rounds=25, flip_lam=0.5, flip_iters=3,
                  pin_columella=True),     # 5c：鼻放鬆、修翻面都不動鼻小柱下緣（s5b 正式重建時鼻唇角被放鬆拉到 101.2°）
    )
# 第 6 步：細節質感（幾何不動；src/face_sketch_detail.py＋重新打開的 face_photo_project／facetex_r09／eye_r10）
#   只改貼圖、材質與附件（tearline、eye occlusion、淚阜顏色、虹膜貼圖、頭髮），不改臉的頂點。
#   這裡把 r10 存下來的 photo_r10／skin_r09／eye_r10 複製一份、照 s5c 新幾何改參數後打開（舊的臉部雕刻 r10、r09 orbit 仍然關著）。
#   特徵點：build_body 最後用 face_sketch_detail.store_face_info 存 s5c 特徵點（face_sketch_features.measure 的 F 點），不用舊的頂點編號。
if FACE_MODE == "sketch":
    import copy as _copy
    _ph = _copy.deepcopy(_R10_DETAIL["photo_r10"])
    _ph.update(
        debug_dir="face_sketch/s6/photo_debug",
        # 眉毛：照片眉毛「中心線」拉到 brow_targets（眉頭、眉峰；眉尾保留照片眉峰→眉尾的落差），每張照片都拉到同一組 3D 目標 → 不疊影。
        # 照片特徵點的眉頭／眉峰／眉尾不是眉毛中心：正面照片逐欄量暗帶（face_sketch/s6/measures_6.md B0）→ 中心＝特徵點往上 +mm（負＝往下）
        brow_targets="face_sketch/brow_targets_s4.json", brow_lm_to_center_mm=dict(head=0.7, peak=-4.9, tail=1.0, q34L=dict(head=-2.3), q34R=dict(head=-2.3)),
        brow_w=3.0,                   # 眉毛控制點在相機擬合後的 TPS 權重（其他點 1）：用重複點加權
        moles=dict(keep=5, thr=0.84, min_px=4, max_px=900),
        stubble=dict(a=0.06, cell=0.00022, thr=(0.80, 0.90), col=(0.20, 0.19, 0.18)),
    )
    _ey = _copy.deepcopy(_R10_DETAIL["eye_r10"])
    _ey["tear"].update(n=14)                       # 22 → 14 段（三角形預算）
    _ey["occ"].update(nu=11, nv=6)                 # 15×9 → 11×6（三角形預算：每眼 100 三角形）
    CFG["sketch_detail"] = dict(
        # 虹膜貼圖（hero01_tex 的眼睛材質之後畫；虹膜範圍＝原本貼圖的虹膜遮罩，s5a 已把 uv 校正到 HVID 11.6 mm）
        #   半徑比例 r/R：瞳孔 pupil、皺褶環 collar、角膜緣暗環 limbus（寬、暗多少）、放射狀纖維 fibers（條數、對比）
        iris=dict(pupil=0.31, pupil_soft=0.03, collar=0.50, collar_k=0.18, limbus_w=0.12, limbus_k=0.50, fibers=(140, 0.22), crypt=0.10,
                  inner=(0.30, 0.20, 0.12), outer=(0.20, 0.125, 0.085), seed=5),
        # 淚阜（內眼角的小肉丘，s5c 接在眼球網格後面）：改用貼圖上一小塊粉紅（uv 移到那塊）
        caruncle=dict(col=(0.80, 0.50, 0.47), edge=(0.86, 0.66, 0.60)),
        # 給 skin_r09 眼周明暗用的眉形（平直、照 brow_targets：中心＝瞳孔上 13 mm；照片眉毛中心量到粗 ~6 mm）。不畫眉毛（photo skip_paint）
        brow_shape=dict(x0=0.0180, x1=0.0560, zc=0.0130, slope=0.0, rise=0.0, rise_s=(0.6, 1.0), hw=0.0030, hw_tail=0.0014, taper_s=0.35, head_round=0.06),
        # 頭髮檢查（face_sketch_detail.hair_check）：髮際線、鬢角、耳朵上方離皮膚距離、從外面打射線看到皮膚的比例
        hair_check=dict(max_tris=12000),
    )
    CFG["hair_keep_m"] = 0.51                      # 手機髮片 53% → 51%：tearline＋occlusion 多 252 三角形，手機版超預算 91（第 6 步第 1 次重建 16,991）
    CFG.update(photo_r10=_ph, skin_r09=_copy.deepcopy(_R10_DETAIL["skin_r09"]), eye_r10=_ey)
    CFG["brow_paint"] = dict(CFG["sketch_detail"]["brow_shape"], **{k: CFG["brow_paint"][k] for k in ("color", "under", "amax", "px", "seed", "layers", "feather", "v_span")})

# ==== 全身比例校準（2026-12-11，第一階段 B；說明、掃描結果見 body_measure/CALIB.md）====
# 目標：RESEARCH-body-proportions.md（AIST 1991-92 日本青年男性平均，P16～P84＝平均 ±1 SD），身高（不含頭髮）1715 mm。
# 只用身體部位的 MPFB targets（不用臉部 targets、不動上面的 sketch_* 打草稿設定）；macro 維持打草稿段的值（muscle／weight／proportions 0.5）。
# 參數掃描：src/body_sweep.py（DGX），每個 target 0.5 對各尺寸的影響見 CALIB.md 第 3 節。
#   torso/measure-bust-circ-decr 0.4  ：胸寬 −26、胸深 −15（胸寬 330 → 289、胸深 229 → 212 的主力；不動肩、腰）
#   torso/torso-scale-horiz-decr 0.3  ：肩峰寬 −22、胸寬 −19、頸圍 −11、腰寬 −16（肩 410 → 398）
#   （第 3 輪定案）neck/measure-neck-circ-decr 0.5 ＋ neck/neck-scale-horiz-decr 1.0 ＋ neck/neck-scale-depth-decr 0.25：
#     頸圍（垂直頸軸）402 → 361、head_check H5 406.5 → 341（門檻 330～380）；neck-back-scale-depth-decr 對 H5 幾乎沒影響，不用
#   hands/r-（l-）hand-scale-decr 0.5 ＋ hands/r-（l-）hand-fingers-distance-decr 0.5：手長 209 → 191、手寬 93 → 82
#   legs/r-（l-）upperleg-scale-vert-incr 1.0：膝高 −41（大腿長、小腿短，跨下高和身高不變）
#   legs/r-（l-）lowerleg-scale-vert-decr 0.25：小腿再短（膝高 −15、跨下高 −11，坐高比 0.532 → 0.538）
# height_m 1.7143：晶格（sketch_lattice）會讓頭頂高約 0.7 mm → 最後身高 1715。
# head_anchor：校準前（height_m 1.70、沒有身體 targets）眼球網格中心的世界座標（m）。build_body 在臉部打草稿前把整個人平移到這裡、
#   做完晶格／大面／五官／頭髮再移回去（打草稿的控制點都是舊身體的世界座標）。
# shift_z／shift_y：校準後頭部比校準前高 11.9 mm、往前 2.8 mm（DGX sweep5「C」組實測眼球中心 1597.5／136.4 vs 1585.6／133.6）→
#   build_body 之後才用到的頭部絕對高度（匯出減面分界、衣領蓋脖子、手機瀏海保留、頭皮變暗範圍、預覽臉部高度）跟著平移。
if FACE_MODE == "sketch":
    CFG["body_calib"] = dict(
        targets={
            "torso/measure-bust-circ-decr": 0.4,
            "torso/torso-scale-horiz-decr": 0.3,
            "neck/measure-neck-circ-decr": 0.5,       # 第 3 輪：1.0 → 0.5（第 2 輪脖子正面太細，像鉛筆）
            "neck/neck-scale-horiz-decr": 1.0,
            "neck/neck-scale-depth-decr": 0.25,       # 第 2 輪加：脖子前後變薄 → 前頸退到下巴後面，head_check H5 才量到真正的脖子（見 CALIB.md 4.2）
            "hands/r-hand-scale-decr": 0.5, "hands/l-hand-scale-decr": 0.5,
            "hands/r-hand-fingers-distance-decr": 0.5, "hands/l-hand-fingers-distance-decr": 0.5,
            "legs/r-upperleg-scale-vert-incr": 1.0, "legs/l-upperleg-scale-vert-incr": 1.0,
            "legs/r-lowerleg-scale-vert-decr": 0.25, "legs/l-lowerleg-scale-vert-decr": 0.25,
        },
        height_m=1.7143,
        head_anchor=(0.0, 0.13361, 1.58557),
        shift_z=0.0119, shift_y=0.0028,
    )
    _BC = CFG["body_calib"]
    if _os.environ.get("BODY_CALIB_TARGETS"):   # 開發用（參數掃描）：JSON 覆蓋部分 target，例 '{"neck/neck-back-scale-depth-decr": 0.3}'（0＝拿掉）
        import json as _json
        _BC["targets"] = {k: v for k, v in dict(_BC["targets"], **_json.loads(_os.environ["BODY_CALIB_TARGETS"])).items() if v}
    CFG["targets"] = dict(CFG["targets"], **_BC["targets"])
    CFG["height_m"] = _BC["height_m"]
    _dz = _BC["shift_z"]
    CFG["head_z"] = CFG["head_z"] + _dz
    CFG["neck_cover"] = dict(CFG["neck_cover"], z=CFG["neck_cover"]["z"] + _dz)
    CFG["hair_keep_front_m"] = (CFG["hair_keep_front_m"][0] + _dz, CFG["hair_keep_front_m"][1] + _BC["shift_y"])
    CFG["face_z"] = CFG["face_z"] + _dz
    if CFG.get("scalp_dark"):
        _sd = dict(CFG["scalp_dark"]); _sd["zmin"] = _sd["zmin"] + _dz
        if _sd.get("skip_box"):
            _b = _sd["skip_box"]; _sd["skip_box"] = (_b[0], (_b[1][0] + _BC["shift_y"], _b[1][1] + _BC["shift_y"]), (_b[2][0] + _dz, _b[2][1] + _dz))
        CFG["scalp_dark"] = _sd
    # 三角形預算：校準後頭比較大一點（身高 1700 → 1715），長出來的髮片多約 200 面 → 桌機版 33,896（> 33,800）。
    # 第 2 組衣服（robe、cape、belt、cuffs、boot_metal）減面下限 0.36 → 0.33（匯出設定，臉部不動）
    CFG["decimate_min"] = dict(CFG.get("decimate_min") or {}, desktop=[None, 0.22, 0.33, None])

# ==== 校準 2a（2026-12-11）：三角形預算 ====
# 頭蓋加密（H6，face_sketch_planes.densify_crown）多約 3,300 三角形 → 匯出前刪掉被實心底層頭髮完全蓋住的頭皮（hero01_rig.py 1c；
# 四條射線（法線、往前、往後、往下斜）都在 dist 內打到底層頭髮的頂點；整面都被蓋住才刪）。灰模檢查（head_check H6）在 body.blend 上量，不受影響。
if FACE_MODE == "sketch":
    CFG["scalp_cover"] = dict(depth=0.115, dist=0.015)

    CFG["hair_keep_m"] = 0.49                      # 校準 2a：手機髮片 51% → 49%（頭蓋加密後手機版超 118）

# ==== 主角新臉（2026-12-14，FACE_VARIANT=new）====
# 使用者：主角臉全部重做（照 characters-v5 概念圖，長相設定不變），之前要的「下巴短一點、臉圓一點」也要做到。
# 只在環境變數 FACE_VARIANT=new 時生效（預設建置完全不變）；打草稿的輔助線、晶格、每步圖與數字都放 SKETCH_DIR（預設 face_sketch/hero_new）。
#   SKETCH_UPTO＝只做到第幾步（0 素臉、2 外形、3 大面、4 五官定位、5 五官形狀、6 全部；逐步驗收用）。
# 指令：見 METHOD.md 第 19 節。
if FACE_MODE == "sketch" and _os.environ.get("FACE_VARIANT") == "new":
    _SKD = (_os.environ.get("SKETCH_DIR") or "face_sketch/hero_new").rstrip("/")
    _os.environ["SKETCH_DIR"] = _SKD
    CFG["sketch_lattice"] = dict(CFG["sketch_lattice"], file=_SKD + "/lattice_s2.json")
    CFG["photo_r10"] = dict(CFG["photo_r10"], debug_dir=_SKD + "/s6/photo_debug", brow_targets=_SKD + "/brow_targets_s4.json")
    # 第 3 步（大面）：臉圓一點 → 臉頰不凹（−2.4 → NEW_CHEEK_MM）、臉頰面少壓平；下顎角外撐維持
    _PL = {p["name"]: p for p in CFG["sketch_planes"]["planes"]}
    _PL["臉頰凹"]["mm"] = float(_os.environ.get("NEW_CHEEK_MM", "-0.8"))
    _PL["臉頰面"]["k"] = 0.4
    _PL["下巴兩側"]["mm"] = float(_os.environ.get("NEW_CHIN_SIDE_MM", "0.0"))     # 試過 1.0：下巴兩側輪廓（瞳孔下 105 mm，−3.0）沒變（offset 沿法線往前，不動正面輪廓），維持 0
    # 脖子前傾（NEW_NECK_LEAN，預設維持 28）、正面輪廓收幾次（NEW_SQ_PASSES，預設 4）：試過 22°／6 次都不採用（H5、頸頦角、輪廓變差，見 LOG「主角新臉」）
    CFG["sketch_planes"]["jaw"] = dict(CFG["sketch_planes"]["jaw"], neck_lean=float(_os.environ.get("NEW_NECK_LEAN", "28")))
    CFG["sketch_planes"]["squeeze"] = dict(CFG["sketch_planes"]["squeeze"], passes=int(_os.environ.get("NEW_SQ_PASSES", "4")))
    if _os.environ.get("NEW_PLANES_JSON"):     # 開發用：JSON 覆蓋 sketch_planes 的 jaw／squeeze 欄位，例 '{"jaw": {"sub_len": 40}}'
        import json as _json
        for _k, _v in _json.loads(_os.environ["NEW_PLANES_JSON"]).items():
            CFG["sketch_planes"][_k] = dict(CFG["sketch_planes"][_k], **_v)
    # 第 5 步（E20 眼球最小半徑，在第 4 步之後、5a 之前算）：s4 外眼角離瞳孔 u 15.53、z −0.75 mm → 外 2 mm 的離軸距離 17.55 ÷ sin 80° ＝ 17.8 mm；
    #   第 4 步把眼球 ×1.344 放大成半徑 21.66（眼球寬 43.31 mm）→ ref_R（5a 眼皮變薄的基準球）21.7
    CFG["sketch_shapes"]["eyes"]["ball"] = dict(CFG["sketch_shapes"]["eyes"]["ball"], radius=17.8, ref_R=21.7)
    if _os.environ.get("NEW_GONION_TILT"):      # 開發用：下顎角（5b-3 gonion）後緣目標傾角；"off"＝不做
        _t = _os.environ["NEW_GONION_TILT"]
        CFG["sketch_shapes"]["contour"]["gonion"] = None if _t == "off" else dict(CFG["sketch_shapes"]["contour"]["gonion"], tilt=float(_t))
    # 5b-3 下顎角（gonion，把下顎枝後緣轉到 −11°）：新臉第 4 步量到的後緣傾 +20.6°（舊臉 −23°），轉 10／0／−25° 都讓 A9 量法跳到 73／62／78°
    #   （後緣凹溝偵測換點），看灰模側面下顎角正常 → 不做（A9 量法在新臉上不可靠，見 LOG「主角新臉」）
    CFG["sketch_shapes"]["contour"]["gonion"] = None
    # 5b-2 唇：下巴變短後頦唇溝 L11 5.6 mm（4～5）→ 頦唇溝 Sl 往後 0.2 → 往前 0.6（sl_dy −0.6）
    CFG["sketch_shapes"]["lips"]["eline"] = dict(CFG["sketch_shapes"]["lips"]["eline"], sl_dy=float(_os.environ.get("NEW_SL_DY", "-0.6")))
    CFG["sketch_shapes"]["mesh"] = dict(CFG["sketch_shapes"]["mesh"], flip_ear_pass=25, flip_ear_free=True, flip_ear_restore=True)     # 第二輪耳朵四邊也放開，做完耳上緣被磨低的量用耳朵 z 等比放大補回（F9 錨點）
    if _os.environ.get("NEW_FLIP_ROUNDS"):
        CFG["sketch_shapes"]["mesh"] = dict(CFG["sketch_shapes"]["mesh"], flip_rounds=int(_os.environ["NEW_FLIP_ROUNDS"]))
    # 脖子調粗（2026-12-14，使用者：「把脖子調粗到標準內」，H5 頸圍 317.5 → 330～380）：只改全身校準的脖子 target，臉部參數不動。
    #   NEW_NECK_TARGETS＝開發用 JSON 覆蓋（0＝拿掉），例 '{"neck/measure-neck-circ-decr": 0.2}'
    #   掃描（第 3 步 body 量 H5）：原本 320.6；circ-decr 0.2 → 333.5；circ 0 → 342.1；circ 0＋horiz 0.6 → 353.5（採用，接近 AIST 平均 356）；circ 0.25＋depth 0 → 339.0
    #   掃描（DGX，第 3 步 body 量 H5）：原本 320.6；circ-decr 0.2 → 333.5；circ 0 → 342.1；circ 0＋horiz 0.6 → 353.5（採用，接近 AIST 平均 356）；circ 0.25＋depth 0 → 339.0
    _NECK = {"neck/measure-neck-circ-decr": 0, "neck/neck-scale-horiz-decr": 0.6, "neck/neck-scale-depth-decr": 0.25}
    if _os.environ.get("NEW_NECK_TARGETS"):
        import json as _json
        _NECK.update(_json.loads(_os.environ["NEW_NECK_TARGETS"]))
    for _k, _v in _NECK.items():
        if _v: CFG["targets"][_k] = _v
        else: CFG["targets"].pop(_k, None)
    # 匯出檔名（本機重建時用）：NEW_FILE=01-hero_new → export.py 寫 01-hero_new.glb／_m.glb、check_glb.py 檢查這兩個（不碰遊戲正式檔 01-hero.glb）。
    #   只在 export／export_m／check 三步設；body～anim 的 work/*.blend 檔名照舊（hero01_*.py 寫死 01-hero_*）。
    if _os.environ.get("NEW_FILE"):
        CFG["file"] = _os.environ["NEW_FILE"]
    _upto = int(_os.environ.get("SKETCH_UPTO", "6"))
    if _upto < 3: CFG["sketch_planes"] = None
    if _upto < 4: CFG["sketch_features"] = None
    if _upto < 5: CFG["sketch_shapes"] = None
    if _upto < 6: CFG["sketch_detail"] = None
