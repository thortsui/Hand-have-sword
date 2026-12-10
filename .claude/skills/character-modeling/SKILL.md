---
name: character-modeling
description: 《符文劍》寫實人物建模全流程：先生成參考圖（三視圖、配件細節、臉部正側特寫、髮際線／頭頂／後腦）給使用者確認 → MPFB2 寫實人體＋獨立布料衣服＋遊戲骨架＋布料骨頭＋動畫 → 用「套圖比對＋評審／建模循環」修臉 → 接進遊戲。要新做或重做任何人物（主角、NPC、連機職業）時使用。
---

# 符文劍人物建模流程

使用者的硬規定：**人物一定要先生成圖片給使用者看，確認之後才能建模、放進遊戲。**整套流程的回報、檔名說明、進度都用繁體中文。

## 0. 開始前
- 人物編號：照 `assets/concept/characters-v5/` 的 `NN-<代號>`（01 主角、03 她、04 麵包師……22 連機村民）。新人物接著往下編號。
- 現有成果與進度：`assets/models/chars/PROGRESS.md`、主角臉部循環 `assets/models/chars/face_loop/LOG.md`。
- 使用者筆電會過熱：**同一時間只跑一個 Blender**，不用 Cycles、不要高細分；截圖、測試一次只跑一個。
- 使用者目前要求**暫時不要用 DGX**（記憶 feedback-local-only-for-now），全部在本機跑。
- **不要用 Blender MCP**（那是使用者自己開著的 Blender）。用背景模式：`"/c/Program Files/Blender Foundation/Blender 4.2/blender.exe" -b --python <腳本>`，**不要加 `--factory-startup`**，不然 MPFB 外掛不會載入。

## 1. 先生成圖片（建模之前一定要有）
用使用者 Chrome 的 **Grok**（grok.com，已登入），額度用完換 **Gemini**，不要停下來等額度重設；換服務時開新對話，上傳前面的圖當風格參考。同一個人物、同一套風格盡量在同一個對話裡生。

每個人物要生的圖（檔名 `NN-<代號>-<種類>.jpg`，存 `assets/concept/characters-vN/`）：
| 種類 | 內容 | 為什麼需要 |
|---|---|---|
| `turnaround` | 全身**正面／正 90° 側面／背面**三視圖，**A 字站姿**（手臂往下斜 45°、手指放鬆、腳微開），不拿東西 | 身材比例、綁骨骼 |
| `details` | 配件細節網格：臉正面＋側面、雙手、衣服紋飾與布料、腰帶扣環、鞋、專屬配件 | 衣服、配件建模 |
| `face` | **臉部正面＋正側面特寫**，正交感、中性柔光、淺灰背景、頭頂到下巴完整入鏡、表情中性、嘴閉合 | 臉部套圖比對（第 3 步）的基準 |
| `hair` | 頭髮四視：**正面髮際線（瀏海撥開看得到髮際線形狀）**、**頭頂俯視（髮旋、分線）**、**後腦**、**側面鬢角與耳朵**（頭髮蓋到耳朵哪裡） | 髮片的生長方向、長度、分線；之前頭髮一直做不好就是缺這些角度 |
| `expressions`（選用） | 微笑、說話、驚訝 | 之後做表情 |

提示詞要點（每張都帶）：
- `realistic semi-photorealistic AAA fantasy RPG character, plain light-gray studio background, soft even lighting, no text, no labels, no watermark, real human proportions`
- 主角以外的人物：**東亞臉**（台灣／日本／韓國一般人的五官與膚色）。
- **自然瑕疵**（使用者：AI 生成的人物太完美）：`subtle natural facial asymmetry: one eye about 3–5% smaller, eyebrows slightly uneven, realistic skin with pores, small moles or freckles, not airbrushed`。
- 配件左右：Grok 常常把左腰／右腰弄反，**建模一律以正面圖為準**，提示詞要寫清楚「the sword on HIS LEFT hip (viewer's right in front view)」。
- 背面常會多出一片圍裙、配件換邊：生完自己逐張檢查，有問題重生一次。

下載：Grok 的「下載」按鈕（aria-label「下載」）存到 `D:/Downloads`，再用腳本搬進專案、改名。Chrome 擋連續下載時，改成逐張點下載＋搬檔。

**生完先給使用者看**：做成一頁編號圖庫（Artifact，私人），每張附「我看到的問題」，用選擇題問要不要調整；使用者說可以才建模。

## 2. 建模（MPFB2＋獨立布料衣服）
工具與腳本都在 `assets/models/chars/src/`：
- MPFB 2.0.18 已裝在 Blender 4.2 的 user_default（下載檔在 `ThorWorkSpace/還原用資料夾/mpfb-downloads/`），素材包 CC0。
- 每個人物一個設定檔 `cfg_NN.py`（身體 CFG、衣服版型、配件、布料鏈、圖案）。
- 重建：`python run_all.py <角色> [起始步驟] [結束步驟]`，步驟 body → clothes → props → rig → tex → anim → export → export_m → check → preview。主角專用腳本是 `hero01_*.py`。
- 共用模組：`garments.py`（版型、裙子、披風、布料模擬）、`hair_cards.py`（alpha 髮片、瀏海 `grow_fringe_*`、鬍子）、`facetex.py`（臉部 2048 貼圖、痣、眉毛筆觸、下顎陰影）、`texlib.py`、`animate.py`、`export.py`。

規格：
- 座標 Y 朝上、面向 three.js 的 **−Z**、原點腳底、公尺。
- 桌機 ≤ 34,000 三角形、手機 `_m.glb` ≤ 17,000；貼圖最大 2048（手機 1024）；骨頭 ≤ 110。**頭部不減面**（約 8,500），頭髮 ≤ 12,000，其他從被衣服蓋住的部位扣。
- **衣服是獨立物件**（使用者：「衣服要另外製作、要有布料的柔軟度」）：在 A 字站姿身體上跑 Cloth 模擬做出垂墜再套用，有厚度（Solidify 3～6 mm）、Sheen、布紋法線；被衣服完全蓋住的身體刪掉。
- **布料骨頭鏈** `cloth_<部位>_<n>`（披風、外袍前後擺、袖口、裙子），權重平順；遊戲裡用彈簧物理驅動。
- 動畫（Action 名稱固定）：`idle`、`walk`（原地踏步 1.3 m/s）、`wave`、`talk`、`lean_out`（探頭招呼，NPC）；主角另有 `walk_happy`、`cast`、`enter`（根骨移動 2.8 m）。
- 檢查：重新匯入看三角形、骨頭、動畫名稱、身高、NaN；Eevee 低取樣預覽 `preview/NN-<代號>-{front,q34,face,walk1..4}.png`，自己用 Read 看並跟概念圖比。進度寫進 `PROGRESS.md`。

## 3. 臉部：套圖比對＋評審／建模循環
使用者要的是「照圖片、越帥越好」，並要求「討論為什麼不好看 → 逐一修改的 agent loop」、「直接套圖比對」。

工具（`assets/models/chars/`）：
- `src/face_ref_crop.py`：把概念圖的正臉、側臉裁成 `face_loop/ref_front.png`、`ref_side.png`。
- `src/face_eval.py -- <輪次>`：同概念圖構圖與柔光渲染模型正臉、側臉，輸出 `face_loop/rNN/compare.png`（並排）、`overlay_*.png`（**套圖**：概念圖邊緣線或半透明疊在模型上）、`landmarks.png`，印出**各特徵點「模型－概念圖」的差距（公釐）**與比例（一律用「全寬 ÷ 瞳距」：嘴角全寬、下巴寬、眼睛到下巴）。概念圖特徵點存在 `face_loop/ref_landmarks.json`。
- 每輪備份 `face_loop/rNN/backup/`（兩個 GLB、src、body.blend、tex），分數變差就退回。

循環（最多 8 輪，8 項都 ≥ 8 分提早停）：
1. **評審**（每輪換一位新的 agent，只看圖不改檔）：看 `compare.png`、`overlay`、上一輪對照、概念圖，8 項各 0～10 分——眼窩深度、眉毛、眼型、鼻子、嘴、臉型、皮膚明暗、頭髮；寫出「變差」「不要再動」「本輪要改的 1～2 項＋具體數字」。比例一定要寫清楚分子分母（之前「0.52～0.55」因為定義不清，建模者無法達成）。
2. **建模**：只改那 1～2 項；**用特徵點差距當目標**，以「目標位置 → 平滑衰減移動頂點」的雕刻函式把網格對齊概念圖（這是拿概念圖當位置參考，**不是**把概念圖投影成貼圖——貼圖投影使用者沒同意）。可以用：程式化雕刻、烘焙 AO／法線（小範圍）、改貼圖、改髮片參數。改完重建、跑 `face_eval`、寫 `LOG.md`、備份。
3. 主控（我）：每輪把 `compare.png` 傳給使用者（使用者要求看圖），記分數；變差就退回。

## 4. 接進遊戲
- `fx3d/chars.js`：`loadChar(id, { mobile })` → `{ obj, play(name), update(dt), actions, spring, dispose }`；布料彈簧：相對身體的阻尼、每節最多偏 35°、最後一節沿骨頭本地 +Y、每秒超過 8 m 的瞬移直接歸位。
- `fx3d/town.js` 的 `charSwapper`＋`CHAR_OF`：寫實人物跟著舊人形的位置／旋轉走、藏舊網格（`userData.keep` 的子物件保留），走動自動播 walk；`buildGate` 的守衛。開場 `fx3d/title.js` 的主角與老闆揮手。
- `index.html` 的 **`CHARS_ON`**：使用者說「人物先不上」→ 預設用舊人形，網址 `?chars=1` 才載寫實人物。要正式上線時才改預設，並先用選擇題問使用者。

## 5. 踩過的坑
- 髮片法線朝頭內 → 補光掠射時整片灰白；要朝外＋以「從頭中心往外」為主的法線、粗糙度 ≥ 0.5。
- MPFB 短髮在鬢角、太陽穴、耳上沒有底層 → 透出膚色；要補暗色髮帽、頭皮暗色漸層 4 mm。
- 髮片穿進耳朵 → 用耳朵高度圖把頂點推到耳朵外 ≥ 3.5 mm。
- 只調 MPFB 滑桿調不出眉骨、眼窩、唇珠 → 一定要程式化雕刻＋烘焙陰影。
- 改臉型一次改太多會過頭（方下巴 → 錐子下巴），每輪幅度要小、用特徵點對齊。
- 布料彈簧：相對地面的阻尼會讓走路時下擺一直往後飛；最後一節方向取錯會整節翻上去。
- 主角在預覽打光下嘴唇看起來像微張，多半是唇縫陰影顏色（用 #6e3f3a 細線，不要灰紫）。

## 6. 回報與上版
- 每個人物／每一輪：GLB 路徑、三角形、大小、骨頭、動畫、預覽圖路徑、還差在哪。
- 改了專案就在 README 的「修改紀錄」補一筆；commit 訊息用中文；上版前用選擇題問使用者（除非使用者已經說「上版」）。
