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
        "head/head-invertedtriangular": 0.35,
        "head/head-oval": 0.15,
        "head/head-scale-vert-decr": 0.10,
        "head/head-scale-horiz-decr": 0.12,
        "head/head-fat-decr": 0.70,
        "head/head-age-decr": 0.15,
        "cheek/l-cheek-bones-incr": 0.35, "cheek/r-cheek-bones-incr": 0.35,
        "cheek/l-cheek-volume-decr": 0.60, "cheek/r-cheek-volume-decr": 0.60,
        "cheek/l-cheek-inner-decr": 0.35, "cheek/r-cheek-inner-decr": 0.35,
        "chin/chin-width-decr": 0.35,
        "chin/chin-height-decr": 0.25,
        "chin/chin-prominent-incr": 0.25,
        "chin/chin-bones-incr": 0.25,
        "chin/chin-triangle": 0.25,
        # 眼睛：杏仁眼、眼尾微揚、稍大
        "eyes/l-eye-scale-incr": 0.8, "eyes/r-eye-scale-incr": 0.8,
        "eyes/l-eye-corner2-up": 0.35, "eyes/r-eye-corner2-up": 0.35,
        "eyes/l-eye-height2-incr": 0.3, "eyes/r-eye-height2-incr": 0.3,
        "eyes/l-eye-bag-decr": 0.5, "eyes/r-eye-bag-decr": 0.5,
        # 眉毛：低一點（貼近眼睛）、平直
        "eyebrows/eyebrows-trans-down": 0.65,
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
        "mouth/mouth-upperlip-volume-decr": 0.35,
        "mouth/mouth-trans-backward": 0.30,
        "mouth/mouth-trans-up": 0.35,
        "mouth/mouth-scale-vert-incr": 0.1,
        "mouth/mouth-scale-depth-decr": 0.2,
        "mouth/mouth-lowerlip-volume-decr": 0.25,
        "mouth/mouth-upperlip-height-decr": 0.25,
        "mouth/mouth-lowerlip-height-decr": 0.15,
        "mouth/mouth-angles-up": 0.30,
        "mouth/mouth-cupidsbow-incr": 0.35,
        "mouth/mouth-scale-horiz-decr": 0.30,
    },
    # 臉部精修（build_body 的 sculpt）：(種類, 錨點, 偏移, 半徑, 值)，座標：+X 角色右、+Y 前、+Z 上
    sculpt=[
        ("move", "eye_r", (0.002, 0.004, 0.017), 0.022, (0, -0.0006, -0.0028)),   # 眉骨下壓，眉眼距離近
        ("move", "eye_l", (-0.002, 0.004, 0.017), 0.022, (0, -0.0006, -0.0028)),
    ],
    # 臉部貼圖（facetex.py）
    face_moles=[(0.047, -0.032, 0.0011), (-0.036, -0.058, 0.0008)],   # (x, 相對眼睛高度, 半徑 m)：2 顆很小的痣
    face_clean=0.9, face_even=0.3, face_sharpen=0.7, face_pores=0.03,
    face_tone=(1.05, 1.02, 0.98), lip_tint=(0.62, 0.34, 0.31), face_rough=0.42,
    brow_tex=dict(alpha=1.7, color=(0.030, 0.024, 0.022)),
    face_z=1.575,
    eye_iris=(0.20, 0.115, 0.065), eye_sclera=0.93,
    eye_small=0.975,
    brow_thick=1.35,                     # 眉毛加粗（上下方向放大）                     # 右眼小 2.5%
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
    # V0.3.2：頭髮整理——髮片貼服（少扭轉、少亂翹）、瀏海在右側分線、髮尾停在眉毛上方
    hair_gen=dict(n=640, seed=3, len=(0.06, 0.105), width=(0.016, 0.026), segs=4,
                  min_z={"front": 1.603, "side": 1.555, "back": 1.50},
                  tilt=7, jitter=9, layers=(0.002, 0.004, 0.006), lift=0.002, part_x=0.022, taper=0.8, free_dist=0.045, free_front=0.02),
    hair_base_rough=0.74, hair_card_rough=0.5, hair_base_band=0.2,
    hair_tris=9000,
    hair_tint=(0.10, 0.09, 0.09, 1.0),
    rig="game_engine",
)
