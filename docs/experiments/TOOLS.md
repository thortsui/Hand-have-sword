# 建模工具索引（效果好的做成工具；效果不好的也寫清楚）

2026-12-13 整理。每個方法的完整數字、失敗嘗試與原因在 [MODELING_EXPERIMENTS.md](MODELING_EXPERIMENTS.md)（括號內是章節）。
使用者規則（建模時一定要遵守）：
- 人（主角、NPC、人形怪物）的外觀改動，上版前一定先給使用者看圖。
- 所有人體照真實骨骼／關節活動範圍編輯，不做不符合人體工學的姿勢（特殊設計要在設定裡標明理由）。
- 工具都要有完整中文註解（檔頭用途、用法範例、參數由來、失敗做法）。
- **能對稱就只做一半再鏡像**（2026-12-14 使用者規定）：先找零件自己的對稱面，SolidCraft 用 `pauldron.py` 的 `mirror_half()`、Blender 低模用 `pauldron_game_blender.py` 的 `mirror_half_bmesh()`（焊接縫、UV 左右共用）；本來不對稱的部分照舊做並在註解寫明；左右成對的件只做左邊。細節與坑：[SOLIDCRAFT_TRIAL.md](SOLIDCRAFT_TRIAL.md) 第 10 節。

## 一、效果好、已做成工具（要用就用這些）

| 用途 | 工具 | 效果 | 狀態 |
|---|---|---|---|
| 人形怪物：用主角 MPFB2 身體改比例、上色、裝配件 | `assets/models/src_monsters/humanoid_from_body.py`＋`humanoid_cfg/<id>.json`（欄位說明 `humanoid_cfg/README.md`）、`humanoid_dgx.sh` | 4 隻概念圖分數都比舊身體高（6.8） | V0.3.8 上線；解剖修正版 V0.3.9 |
| 人體關節活動範圍（ROM）檢查：靜態姿勢、握劍、綁盾、遊戲動畫每一格 | `assets/models/src_monsters/anat_rom.py`（`python anat_rom.py <glb...> [--anat] [--md 報告.md]`） | 違規 24→0（6.8.1） | 上版前必跑 |
| 盔甲貼合檢查＋修正：盔甲包在身體外（有內襯空間＋甲厚、不穿進身體、不懸空、比身體寬）、動畫抽格穿模、蒙皮權重 | `assets/models/src_char/armor_fit.py`（`python armor_fit.py audit|fix|all <id>`）＋規則表 `armor_rules.json`（門檻、現實來源、每個模型哪些是甲片） | 守衛／戰士／騎士靜態穿透 →0（6.12） | 新做或改盔甲人物必跑；輸出 `<id>_armor.glb` 先給使用者看圖 |
| 硬物件參數化建模（SolidCraft CLI，不用 MCP）→ 遊戲網格：盔甲板件、劍、門窗五金；**只做一半再鏡像**；改參數 3 秒重建，自動體積／外框／干涉驗收，出 STEP；Blender 照參數重拓樸低模（加厚、捲邊、鉚釘、UV 左右共用），Python 抄權重換進角色、底下衣服局部內收 | `assets/models/src_char/solidcraft/pauldron.py`（參數＋`mirror_half()`）→ `pauldron_game_blender.py`（Blender MCP，`mirror_half_bmesh()`）→ `make_guard_candidate.py`（權重、右邊鏡像、`tuck_under()`）；對照 `compare.py`、`guard_compare_blender.py` → `out/guard_compare.png`；工具在 `C:\Users\ethan\Tools\solidcraft\`；紀錄 [SOLIDCRAFT_TRIAL.md](SOLIDCRAFT_TRIAL.md) | 13 守衛肩甲每邊 792 面（手機 324；舊 320／168）；armor_fit 靜止穿透 0、右肩動畫最大穿透 桌機 2.5%（舊 7.2%）、手機 8.0%（舊 9.6%）；Decimate 會讓薄殼自交，不要用 | 2026-12-14 候選檔 `chars/13-guard_scpauldron(_m).glb`，等使用者看圖 |
| 場景寫實度檢查＋修正：懸空、埋深、UV 拉伸、轉角貼圖、假多片板、兩面板、木板彎、倒角、比例表（門、台階、招牌、遮雨棚、座高、桌高、層板、窗板）、鉸鏈、重點／背景對比、貼圖跨類共用、收邊、長條石分塊、石塊尺寸、布厚、z-fighting；glb 後處理（量化、中畫質刪小零件、低畫質無貼圖） | `assets/models/src_scene/scene_realism.py`（`audit／dump／finalize／lowfi`）＋規則表 `scene_realism_rules.json`（22 條，門檻＋現實來源）＋構件庫 `realism_lib.py`（多片板、直板門、窗板＋鉸鏈、木桶、木箱、支架桌、椅、托架、轉角石、路緣、窗台、草、葉簇卡片、地面高度表） | 商店街：分數 0 → 46、高問題 169 → 15、真懸空 80 → 0；street.glb 11.67 MB、_m 4.92 MiB、新 _l 2.49 MiB（KHR_mesh_quantization） | 2026-12-14 完成（尚未上版）；紀錄 `docs/experiments/scene_review/FIXES.md` |
| 衣服布料貼合（Blender Cloth 烘成固定網格）＋衣服權重從身體重抄（拿掉 Root）＋垃圾碎塊縮點＋盔甲修正，任何版本 GLB（原版／_m／_c2fh／_c2fh_m）都能套 | `assets/models/src_char/cloth_fit.py`（`audit|prep|dgx|apply|all <id>`）＋`cloth_rules.json`＋Blender 端 `assets/models/chars/src/cloth_drape.py`（**改用本機 Blender MCP**，4.3.2；以前在 DGX）＋對照圖 `cloth_render.py`；紀錄 [CLOTH_FIT.md](CLOTH_FIT.md) | Root 權重頂點全部→0；層次修正（外層被內層頂到才局部外推 2.5 mm，主角外層穿內層 14→0）；13／20 盔甲靜態穿透 12.9%／24.7%→0；01／16／20 靜止穿模 −60～−90%（數字見 CLOTH_FIT.md） | 2026-12-14 輸出 `chars/<id>_cloth.glb` 等使用者看圖；寬鬆外層（裙、圍裙、罩袍、披風）多數自動退回原形狀、只改權重 |
| 畫質分級模型（低／中／極高）＋下載清單 | `assets/models/src_lod/make_lods.py`（產生 `_l`／`_m`／`_u`；`stats` 寫 `assets/models/lods.json`，白名單 `GAME_CHARS`、`--all-chars`；`check`）＋說明 `src_lod/LODS.md`；遊戲端 `fx3d/lod.js` | 每級下載 低 10.5／中 14.9／高 55.2／極高 75.8 MB | V0.3.10 上線；改模型後要重跑 `stats` |（**2026-12-14 起用本機 Blender MCP 4.3.2**：`--mcp` 印出 MCP 程式碼，`make_lods.py finish`／`make_toon_lod.py --skip-blender` 做後段；動漫版加眼窩臉卡、小網格減面下限 0.6、低畫質暖色金屬加深）
| 動漫版人物（一個網格、一個材質 `M_toon`、一張 WebP 貼圖、五官畫在臉卡上） | `assets/models/src_lod/make_toon_lod.py`；遊戲端 `fx3d/chars.js` 的 `toonMat()` 換 MeshToonMaterial（90/175/255） | 主角 toon_l 8,360 面 1.36 MB | V0.3.10 上線（01、03、04、05、06、13） |
| 木頭尺寸＋木紋方向檢查／修正、端面年輪 | `assets/models/src_scene/fix_wood.py`（`grain／audit／fix／endtex／endgrain`），報告 `docs/experiments/WOOD_AUDIT.md` | 尺寸全部在真實值 ±20% 內 | V0.3.10 上線 |
| 建模總覽網頁清單（所有模型可轉動縮放） | `tools/build_models_index.py`（`--check`）→ `assets/models/models_index.json` → `models.html`（https://thortsui.github.io/Hand-have-sword/models.html） | 22 模型、114 檔全部載入 | **每次改 .glb 都要重跑再提交** |
| 遊戲動畫解剖修正（膝蓋只往後彎） | `fx3d/glbmon.js` 的 `ANAT`（預設開，`?anat=0` 關） | 騎士、骷髏走路不再反折膝蓋 | V0.3.9 |
| 怪物：剪影驅動變形（含左右對稱版） | `assets/models/bench/methods/sil-deform/` | 平均 +6.1（6.2） | 換進 V0.3.7 |
| 怪物：部位比例差異軸 | `assets/models/bench/methods/part-axes/` | 平均 +3.8，沒有退回（6.2） | 換進 V0.3.7 |
| 場景：分層設色、空氣透視、密度 | `assets/models/bench/methods/tone-density/` | 平均 +2.8（6.2） | 只做實驗 |
| 怪物／場景評分（跟概念圖比） | `assets/models/bench/bench_score.py`、`dgx.sh score` | 同模型重打分數一樣 | 驗證用 |
| 臉形：多方法 GLS 融合（目前最準） | `face_more/cube-fusion/` | 驗收組中線 1.36 mm、正面深度 P90 2.85（5.4） | 只做實驗 |
| 臉形換進主角網格（拓樸／UV／骨架不動） | `assets/models/chars/src/face_gls_apply.py`（`--amount`、`--tangent`、`--max_ring`） | 翻面 519→0、跟 GLS 差中位 0.30 mm（6.7） | 使用者看圖：100% 怪、50% 較接近；未上版 |
| 臉形：先定位點、再逐級細修 | `assets/models/chars/src/face_coarse2fine.py`＋`face_coarse2fine_levels.json` | 標準頭每級變準（中線 4.10→2.02）；主角 L2 點誤差 5.38→2.33（6.9） | 使用者看圖後要求改「半邊臉＋鏡像」，進行中 |
| 臉形：其他人物（03～22）半臉＋鏡像（主角同方法，停 L2） | `assets/models/chars/src/face_c2f_npc.py`（prep／grid／labels／solve／apply／finish）；算圖 DGX `sword-chars-blender` `/work/c2fh_npc/render_npc.sh` | 20 人點重投影 L0 3.9～6.5 → L2 1.9～2.8 mm、GLB 翻面全部 0（6.10） | 未上版，輸出 `<id>_c2fh.glb`＋對照圖，等使用者看圖 |
| 臉形微調：下巴長短、臉圓度（下顎寬、臉頰、下巴寬、顴骨），可重複調用 | `assets/models/chars/src/face_shape_adjust.py`（`apply --chin_len -5 --round 0.5 --suffix _fsB`；`measure`、`render`／`compose`、`ingame`）＋`tests/face-shape-title.js`（遊戲開場近拍） | 自動定位點、五官不動（最大 0.23 mm）、翻面 0、手機版同步；主角 4 個候選 sn–me 71.0→64.1～68.0 mm（6.11） | 候選待使用者選 |
| ICT 拓樸轉 MPFB 拓樸 | `face_more/harmonic-transfer/` | 大面損失 <0.15 mm（5.4） | 工具 |
| 臉部顏色貼圖：組合法（對齊＋去光＋校色＋多頻段＋補洞） | `assets/models/chars/face_tex/`（`combo`） | 不一致照片 ΔE 5.64→4.82（6.6.1） | 只做實驗 |
| 位移貼圖帶入幾何（網格不動時） | `assets/models/chars/face_nrm/`（`geo-residual`、`combo`） | 補回約 50%（6.6.2） | 只做實驗 |
| 鼻子打光鋸齒量測 | `assets/models/chars/src/face_gls_albedo_check.py` | 量形狀起伏造成的污塊 | 驗證用 |
| 標準答案頭驗證流程 | `face_more_gt.py`（`gt_case`、`evaluate`） | 所有臉部方法都先在這裡證明變準（2.6） | 驗證用 |

## 二、效果不好（不要再這樣做；原因）

| 做法 | 為什麼不好 | 章節 |
|---|---|---|
| 靠照片明暗、紋理推形狀（暈渲、暈滃線、陰影測高、Asaro 大面、明暗分界線、鏡像立體、物方逐格） | AI 照片是柔光、每張重畫不一致，量不到形狀 | 5.3、5.4 |
| AI 直接生 3D／深度（TRELLIS、單眼深度、Gemini 等高線） | 形狀不準、主角版歪臉或凹凸；另外使用者規定方法實驗不用 AI 重建 | 5.1 |
| 前沿點、內部遮擋輪廓、軟組織厚度、牙弓形、型線光順 | 照片角度不夠或訊號太弱，改善 <0.1 mm | 5.4 |
| 球諧 Kaula 先驗、自由網內約束 | 先驗沒有人臉相關；基準不是瓶頸 | 5.4 |
| 剪影變形直接換進遊戲（不對稱版） | 左右歪一邊、平面彎掉、蓋掉細節 | 6.5 |
| 斷線細節雕刻（怪物） | 平均 +0.21，在雜訊內 | 6.2 |
| GLS 臉形 100% 直接套主角 | 鼻翼起伏成污塊、臉變窄；原始射線轉換有 519 翻面、接縫裂 6 mm | 6.7 |
| GLS「只沿法線推」（`--tangent 0`） | 鼻子更皺（粗糙度 P90 13.6°） | 6.7.1 |
| 眼球往後移來修眼瞼穿透 | 穿得更深（最深點在眼球外下後方） | 6.7.1 |
| 逐級細修第 3 級（對剪影） | 主角側面照跟其他照片矛盾，點誤差回升 2.33→3.28 | 6.9 |
| 在最好的幾何上再加照片推的凹凸貼圖 | 只補 2%；皮膚花色比凹凸明暗大，分不開 | 6.6.2 |
| 人形怪物第 1 版（V0.3.8）姿勢 | 劍沒握在拳心、盾浮在手外、肘反折；使用者退件 | 6.8.1 |
| 人形怪物第 2 版（前臂橫在身前、盾朝前） | ROM 全過但分數掉到 52.7／58.6 | 6.8.1 |
| 布料：Cloth 的 rest_shape_key（靜止形狀 shape key，想做「只縮圍度」） | Blender 4.3 背景模式完全沒作用（10×10 平面測試也不縮） | CLOTH_FIT 失敗 1 |
| 布料：直接拿遊戲粗網格（邊長 3～5 cm）跑 Cloth | 粗三角形切進身體凸處，碰撞把整片布往外撐（襯衫間隙 8→15 mm），要先細分 2 級 | CLOTH_FIT 失敗 2 |
| 布料：只用「3 個頂點都朝外」的面當模擬層、只釘最上面一圈 | 折角處被剔掉 → 衣服切成好幾塊，沒釘到的塊掉下去 1.7～4 m | CLOTH_FIT 失敗 3 |
| 布料：披風／斗篷整件重新垂落 | 原本設計是往外撐開蓋住肩甲；重新垂落位移 10～57 cm、輪廓大變 → 改成上方 12 cm 釘住＋位移上限 6 cm | CLOTH_FIT 失敗 4 |
| 骷髏頭用寫實人頭 | 低面數下像乾屍頭，用暗色眼窩／牙齒補 | 6.8 |

## 三、還在做／待決定（2026-12-14 V0.3.10 上線後）
- 主角臉：半臉＋鏡像 L2 已上線 V0.3.10。使用者再要「下巴短一點、臉圓一點」→ `face_shape_adjust.py` 候選 `01-hero_fsA..D.glb`（未提交、沒上線），等使用者選；選定後重做 `01-hero_toon_l／_m`、`01-hero_u`，再跑 `make_lods.py stats`、`build_models_index.py`。
- 03～22 寫實臉 `<id>_c2fh.glb`（未提交）等使用者看圖。
- 盔甲 `13-guard_armor`、`20-coop-warrior_armor`、`knight_armor`、`16-couple-man_m_armor`（未提交）等使用者看圖。
- 很多人物衣服頂點一部分綁在 Root 骨（走路拖後）：`cloth_fit.py` 已修（`<id>_cloth.glb` 系列，Root 頂點 0），等使用者看 `chars/cloth_fit/<id>_修前修後.jpg`。
- 怪物 COLOR_0 改 uint8 量化約省 560 KB，建議做、還沒做。
- 街道剩：R16 收邊 280、R20 共面重疊 1,716、R04 拉伸 15；窗扇、雨水槽、水井、梯子、籃子還沒建。`street_l／_m` 重做依賴 scratchpad 的 `eg_m.glb`，正式流程見 `scene_review/FIXES.md` 第 5、7 節。
- 別的 session 未提交的：`chars.js` 的 `patchSkin`、`chars/src/` 13 支 py、`character-modeling/SKILL.md`、07～22 人物 GLB → 不要動、不要一起提交。
