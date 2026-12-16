# 《手出法隨》（原名《符文劍》）建模方法實驗總紀錄

> 使用者（2026-12-12）：「所有的方法要記錄下來以及成果也要記錄下來，這是很重要的實驗資料」。
>
> 這份文件把 2026-12-10～12-12 為了「從 AI 生的主角照片做出準確的 3D 臉」試過的**全部方法**，以及之後套到怪物／場景的方法，整理成一份可以長期保存、別人照著能重做的紀錄。成功和失敗的都寫；失敗的原因本身就是實驗資料。
>
> - 整理：Claude，2026-12-12（第一版）、2026-12-13（最終版：全部方法都做完）。各方法的原始筆記（NOTES）沒有改，這裡是摘要＋索引；細節以各方法的 NOTES 為準。
> - 文中兩段表格（臉部總排行、怪物／場景結果）由 `docs/experiments/collect.py` 自動產生，夾在 `<!-- AUTO:... -->` 標記中間。有新方法完成時重跑：`python -X utf8 docs/experiments/collect.py`。**標記外的文字都是手寫的，重跑不會覆蓋。**
> - 路徑簡寫：`chars/`＝`assets/models/chars/`；`fm/`＝`assets/models/chars/face_more/`；`src/`＝`assets/models/chars/src/`；`img/`＝`docs/experiments/scratch_backup/facesite/img/`（臉部網頁圖的備份，原本在 scratchpad，會被清掉所以複製進專案）；`mimg/`＝`docs/experiments/scratch_backup/modelsite/img/`（怪物／場景網頁圖備份，`<key>_<id>.jpg`＝概念圖｜原模型｜新模型、`<key>_proc.jpg`＝方法步驟圖）。各方法 NOTES 裡寫的 scratchpad 路徑 `…\scratchpad\facesite\img\`、`…\scratchpad\modelsite\img\` 都對應到這兩個專案內的資料夾。

---

## 0. 一句話結論

- **2026-12-13 新增（工具化）**：工具總表見 [TOOLS.md](TOOLS.md)。人形怪物改用主角 MPFB2 身體（6.8）＋解剖關節範圍修正（6.8.1，違規 24→0，V0.3.9 上線）；GLS 臉形換進主角工具（6.7，看圖不理想）；先定位點逐級細修（6.9）；半臉＋鏡像（6.9.1，驗收組固定點 1.15／3.42→0.70／2.52，進行中）。主角臉遊戲裡仍是原版。
- **全部 50 種方法都做完了**：臉部 44 種＋怪物／場景 6 種。判定有效 12 種、部分有效 17 種、無效 21 種（臉部 9／15／20，怪物／場景 3／2／1）。
- **臉部共試了 44 種方法**（舊方法 8、切面法 1、第 1 輪 16、第 2 輪 19）：判定有效 9 種、部分有效 15 種、無效 20 種。第 5 批（ens-assim／gp-posterior／sh-geoid）12-13 補完驗收組＋NOTES：gp-posterior 有效、ens-assim 部分有效、sh-geoid 無效。
- 在 ICT 標準答案頭（驗收組 v01～v04）上最準的是 **cube-fusion 的相關誤差 GLS 融合**（固定點 0.76／2.19、中線 1.36、正面深度 1.11／2.85 mm），其次是 **ict3dmm**（0.55／2.46、1.39、1.23／2.98；偏樂觀）。直接用中性模型是 1.72／3.59、4.10、2.07／6.36。
- 能**直接改主角 MPFB 網格（拓樸、UV、骨架不變）**的：krig、featcurve-rubbersheet、rim-poisson；ICT 拓樸的結果可用 harmonic-transfer 轉成 MPFB（轉換損失中線 +0.06 mm）。
- **在不屬於 ICT 空間的 Lee 掃描頭上（真相機），gp-posterior 的整臉（正面）RMS 4.73 mm，明顯比 ict3dmm 的 7.67 好**（只用 PCA 5.27、中性模型 7.55）：PCA 先驗外再加一個小的局部高斯核，能補上 PCA 表示不了的個人差異。這是第 2 輪唯一在「臉不在先驗空間裡」時還明顯贏 ict3dmm 的做法；但換成解出的 BA 相機後，跟其他方法一樣被約 −4 mm 的相機偏差蓋過。
- 跨方法的瓶頸不是「用哪種演算法」，而是：①**照片只有 4 張、測站太少**；②**相機基準**（解出的相機在跟模型差很多的臉上整體偏 ~5 mm）；③**主角照片是 AI 生的，四張彼此不一致**（側面照疑似歪 6°、痣和紋理每張重畫）。靠照片明暗／紋理一致性的方法全部被 ③ 打敗。
- 遊戲裡的主角目前仍是「打草稿建模法」（MPFB2）做的 `chars/01-hero.glb`；以上方法都還沒換進遊戲。
- **怪物／場景**：2026-12-12 晚上建好評分基準（bench-1，54 個模型／視角），6 種方法全部完成（DGX 打分）。怪物 30 隻：**sil-deform 平均 +6.1**（退回 4 隻）、**part-axes +3.8**（沒有退回）、color-krig +1.61（26 隻，退回 golem、ss-golem）、breakline-detail +0.21（退回 12 隻，等於沒差）；場景 15 個：**tone-density +2.8**、skyline-layout +1.19（只有 ss-scene-forest +10.9、forest2 +3.7 明顯）。30 隻怪物裡 20 隻最好的是 sil-deform、9 隻是 part-axes、1 隻（ss-knight）是 color-krig；劇情人物 9 個沒有任何方法做。結果都**還沒換進遊戲**，見第 6.4 節的待決事項。

---

## 1. 目的與時間線

**目的**：主角（01 號）的臉要像概念圖／參考照片。參考照片是 AI 生成的 4 張（正面 0°、3/4 左右 ±25°、側面 88°），不是同一顆真頭拍的。使用者想知道「有沒有辦法從照片量出 1～3 mm 的臉部起伏」，以及哪種方法最好。

時間都是台灣時間；原話照抄（含錯字）。

| 日期時間 | 使用者原話（或選擇） | 做了哪一輪／哪個方法 | 紀錄 |
|---|---|---|---|
| 12-10 | （臉部精修，評審逐項打分） | 逐項修改循環 r00～r10（套圖比對＋評審，總分 28→40/80，r07 最佳） | `chars/face_loop/LOG.md` |
| 12-10～11 | 選擇：從 MPFB 中性素臉重來 | **打草稿建模法** s0～s6（輔助線→外形→大面→五官定位→五官形狀→照片投影＋細節）；校準 2a | `chars/face_sketch/METHOD.md` |
| 12-11 09:27 | 「這次的這種做法要完整的記錄下來 越完整越好 很重要」 | METHOD.md、MEASURES.md（166 個量法） | 同上 |
| 12-11 09:42 | 「要一個完整的範例並且表上為什麼這樣標 並且 不需要紀錄前面10倫的不好的建模方式 只要這個 製作成skill 下次做人體建模時必須使用」 | skill `face-sketch-modeling`（人體建模必用） | `.claude/skills/face-sketch-modeling/` |
| 12-11 16:31 | 「身體你先不要製作 你試著讓Gemini 生成這個人的臉部的等高線圖 你再按照等高線圖去對這個人的人臉進行製作試試看這樣」 | **Gemini 等高線** | `chars/face_contour/REPORT.md` |
| 12-11 16:34 | 「目前的成效沒有比較好，只是沒像之前那麼糟糕而已」 | — | — |
| 12-11 17:22 | 選擇：「除了要付費或者試用的方式 其他的都試試看」 | **單眼深度**（DA2、Depth Pro、Marigold）、**TRELLIS.2**、**法線包覆**（Hunyuan3D 因 DGX 當機沒做完） | `chars/face_depth/NOTES.txt`、`chars/face_3dgen/NOTES.txt` |
| 12-11 19:32 | 選擇：「加強形狀貼合」 | **特徵點 NICP**（6 輪） | `chars/face_3dgen/NOTES.txt` 第五節 |
| 12-11 19:41 | 「你先試試看，看能不能製作一個工具 這個工具可以讓你先從圖片中量測出每個點的深度也可以在平面坐標的方式把每一個點都打上深度之後再用建模的方式把模型上面那些點串連起來先生成一個比較低多邊形的建模再去慢慢改好…」 | **照片點深度工具**（多 agent 設計書→實作→審查） | `chars/face_pointdepth/DESIGN.txt`、`BUILD_LOG.txt`、`NOTES.txt` |
| 12-11 19:44 | 「並且去下載一個有有人臉的建模 並且對他按照每一個角度進行截圖 再用這樣的方式去向訓練AI一樣來回去比對確定他製作的是不是正確的」 | **標準答案比對**（ICT-FaceKit 12 顆頭×14 角度，調 6 輪）＝之後所有方法的驗證基礎 | `chars/face_pointdepth/gt/GT_LOG.txt` |
| 12-11 20:11 | 「有工具都生成一張圖片，並且製作一個網站把這個的方式以及他最後生產出來圖片以及原圖三張放在一起我要看」 | 網站「主角臉部建模實驗室」https://claude.ai/artifact/6MdR4PzpEtckkhNYsUtisn （私人） | 備份 `docs/experiments/scratch_backup/facesite/` |
| 12-12 下午 | 「這些其他建模方式 也貼上膚色...」 | 8 種舊方法統一燈光鏡頭膚色重算圖 | `chars/face_skin/NOTES.txt` |
| 12-12 下午 | 「用切面的方式把每一個切點給畫出來這樣一排一排把最後排出一個3D建模也試試看看」；選「從正側照量＋人臉標準切面」「找 3～4 種」 | **切面法**＋第 1 輪先做 hull、ict3dmm、krig | `chars/face_slice/NOTES.txt`、`fm/SURVEY.txt` |
| 12-12 下午 | 「盡量多…可以無限的尋找方法」「不用另外掛AI…參考地理類…地圖製作方法」 | 地理／測量候選 20 項 → **第 1 輪**再做 12 種 | `fm/CANDIDATES.md` |
| 12-12 下午 | 「盡量同時跑…」「研究人跟人之間的差異…按照那些差距去調整」 | **human-variation**（25 軸、32 個來源）；平行跑 | `fm/human-variation/` |
| 12-12 下午 | 「DGX 在硬體安全的效能內也可以盡量使用 但是不能當機」 | `~/projects/facemethods_run.sh`（最多 4 個位置、可用記憶體 ≥30 GB、負載 <18 才跑） | — |
| 12-12 傍晚 | 「其他領域都找」 | 醫學、造船、航太、牙科、法醫、雕塑、氣象、大地測量…候選 47 項 → **第 2 輪** 19 種（8 批） | `fm/SURVEY2.md` |
| 12-12 晚上 | 「實驗後去找場景的建模以及怪物的建模也都做一次類似的做法 來讓建模變得更完善」 | 建評分基準 bench（概念圖 vs 算圖）＋**怪物／場景 6 種方法**（12-12 晚上～12-13 完成） | `assets/models/bench/`、`assets/models/bench/methods/<key>/NOTES.md` |
| 12-12 晚上 | 「所有的方法要記錄下來以及成果也要記錄下來，這是很重要的實驗資料」 | 這份文件、`collect.py`、DGX 結果清點與複製 | 本文件 |
| 12-13 | （接續）第 5 批 ens-assim／gp-posterior／sh-geoid 補完驗收組＋NOTES；怪物／場景 6 種方法全部打分＋NOTES | 本文件最終版 | 本文件第 5.4、6 節 |

---

## 2. 驗證方法（怎麼知道一個方法準不準）

主角照片沒有標準答案（不知道真臉長怎樣），所以所有方法都先在**已知答案的 3D 頭**上測：把頭用 Blender 算成「照片」，用方法重建，再跟真頭比 mm。這套是 12-11「標準答案比對」建立的，12-12 的方法改用共用模組 `src/face_more_gt.py`。

### 2.1 標準答案頭
- **ICT-FaceKit**（MIT 授權，DGX `~/projects/face-groundtruth/ict`，247 MB）：
  - `m00`＝ICT 中性臉，當所有方法的「模型／模板」（角色等同主角流程裡的 MPFB 頭）。
  - 調整組 `t01～t08`、驗收組 `v01～v04`：中性臉＋100 個身分係數 ~ N(0,1)（ICT `sample_random` 做法，固定種子）。跟中性臉的差：臉部頂點中位數 2.2～9.0 mm、P90 4.8～18 mm（跟「照片人 vs MPFB 模型」差不多量級）。
  - 座標換成英雄座標（mm，+X 角色右、+Y 前、+Z 上），兩眼角中點放在主角瞳孔位置。
  - **調參只能看調整組**；驗收組最後各設定只跑一次（正式數字一律報驗收組）。
- **LeePerrySmith 掃描頭**（CC-BY 3.0，DGX `~/projects/face-groundtruth/lee`）：真人掃描，**不在 ICT 身分空間**。用 ICT 基底的方法（ict3dmm、human-variation、ens/gp/sh、vce-joint…）在 ICT 頭上會偏樂觀，所以要再用 Lee 驗一次、分開報告。程式 `src/face_more_lee.py`（剛體 ICP 對到 m00 → 用 `face_pointdepth_gt_bl.py` 算四張圖；具名點＝m00 的點投到 Lee 表面，近似）。⚠ inner-datum 發現 Lee 的中線具名點不在表面上（pg 錯 22 mm），`face_more_lee.py` 的 prep 要修。

### 2.2 算圖（「照片」）
- DGX `sword-chars-blender` 容器，Blender 4.3.2 Workbench，1408²；角度照主角照片：front 0°、q34L −25°、q34R +25°、side +88°；比例與主點照主角 r01 相機（5.63／5.49／5.34／4.68 px/mm）。另有點頭 ±6°、側傾 5°、85 mm 透視、另一組燈光等情境（點深度工具用）。
- 「照片」＝算圖疊灰背景；剪影用「跟背景 RGB 差 >40」＋次像素。
- 產生程式：`src/face_pointdepth_gt.py build`、`src/face_pointdepth_gt_bl.py`；資料 DGX `~/projects/sword-chars-blender/workspace/pointdepth/`（`gt_work/`：`truth.json`、`heads/`、`render/<頭>/`）。

### 2.3 相機：FM_CAM=ba、不用 ICP（重要）
- **正式數字一律 `FM_CAM=ba`**：真值點投影＋每軸 **7.6 px** 高斯雜訊（主角照片實測的標點誤差 σ_click）→ 用點深度工具的 BA（光束法平差）解相機。所以「相機解錯」的誤差也算進去，跟主角的處境一樣。
- `FM_CAM=true`（直接用算圖的真相機）只當參考，要另外標明（例：krig 理想相機中線 1.4、實際 2.1）。
- **不用 ICP 對齊**：早期 `face_more_gt.py` 用 ICP 把結果對到真值，會把 ICT 眼球、牙齒等內部頂點也拿去對，連沒改過的中性模型都偏 +6.5 mm → 已移除（`FM_ICP` 已無作用）。
- 真值用 **gauge 點**（眼角、鼻翼、嘴角、sn 等）相似對齊到模型座標，比的是形狀不是姿勢（跟 GT_LOG 同一套）。

### 2.4 指標（`face_more_gt.evaluate`，單位 mm）
| 指標 | 定義 |
|---|---|
| 固定點 中位／P90 | 眼角、嘴角、唇峰、鼻翼、耳屏、耳垂（共 14 點）**沿真值法線到重建表面的距離**，取中位數與第 90 百分位 |
| 中線 RMS | \|x\|≤3 mm 側面剖面（每列最前 Y）跟真值的 RMS |
| 正面深度 中位／P90（／RMS） | \|x\|<45、下巴～眼上 22 mm 範圍的正面深度格 \|ΔY\| |
| 覆蓋率 cover | 有量到的比例 |

⚠ **量法不同的兩套**：
- 12-11 的點深度工具（GT_LOG）用「具名點 ΔY」：固定點 1.02／3.03、中線 1.96（模型 1.62／3.96、4.06）。
- 12-12 的 face_more_gt 用「表面沿法線距離」（滑動不算誤差），中性模型是 1.72／3.59、4.10、2.07／6.36。
- 兩套數字**不能直接比**；每個方法都附上同一量法下「直接用中性模型」的數字當基準。切面法用的是 GT_LOG 式量法，cube-fusion 另外用 face_more_gt 重跑過一次（表上用重跑的數字）。

### 2.5 比較基準（驗收組）
| 基準 | 固定點 中位／P90 | 中線 RMS | 正面深度 中位／P90 |
|---|---|---|---|
| 中性模型 m00（不量，face_more_gt 量法） | 1.72／3.59 | 4.10 | 2.07／6.36（RMS 5.76） |
| 點深度工具 h03（GT_LOG 量法） | 1.02／3.03 | 1.96 | 點籠臉面 RMS 4.09（模型 4.4） |
| 調整組的中性模型（只跟調整組數字比） | 1.17／3.72 | 4.55 | 2.39／6.37 |

### 2.6 怎麼重做驗證
```bash
# DGX（規則見 dgx:~/projects/CLAUDE.md：只用 Docker Compose、--rm；重任務一律包 facemethods_run.sh）
cd ~/projects/face-more
~/projects/facemethods_run.sh docker compose run --rm -T -e FM_CAM=ba fm \
  python -X utf8 /fm/src/face_more_<key>.py gt --set test        # 驗收組；--set tune＝調整組
# 新方法：import face_more_gt，用 gt_case(頭) 拿到照片＋BA 相機，做完呼叫 evaluate(...)，存 eval_test_ba.json（summary＋rows）
# Lee 外部測試：face_more_<key>.py lee（或 face_more_lee.py），FM_CAM=ba 正式、true 參考
```
- 本機只跑輕量（numpy／scipy、一分鐘內）；本機重任務一律 `python <scratchpad>/local_run.py <指令>`（低優先權、限 6 執行緒、記憶體不夠回傳 99）。規則全文：`docs/experiments/scratch_backup/method_brief.txt`。
- 主角版本：用主角 4 張參考照（`chars/face_loop/ref_front.png`、`ref_side.png` 等；概念圖 `assets/concept/characters-v5/`）重建，貼膚色（`src/face_skin_render.py`，統一膚色 sRGB 181,132,107＋SSS，Standard 曝光 −1.0，正面／3/4／側面）→ `img/<key>_skin.jpg`；方法過程圖 `img/<key>_proc.jpg`。

### 2.7 怪物／場景的驗證（bench）
見第 6 節。概念圖 vs 固定視角、固定燈光的 3D 算圖，比剪影 IoU、邊界距離、比例、顏色、細節（場景比遠中近景、深度順序、結構），總分 0～100。

---

## 3. 臉部總排行表（自動產生）

所有臉部方法放同一張表。「排名」只給驗收組、三項都有的方法；量法不同或數字不能直接比的列在後面，備註欄說明。

<!-- AUTO:FACE_TABLE START -->
| 排名 | key | 方法 | 輪次 | 判定 | 數字組 | 固定點 中位／P90 | 中線 RMS | 正面深度 中位／P90 | 排序分* | 數字來源 | 備註（可比性） |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `cube-fusion` | 多方法融合（GLS 版） | R2 | 有效（目前最好） | 驗收 | 0.76／2.19 | 1.36 | 1.11／2.85 | 6.40 | json：cube-fusion/vfuse_final_test.json | CUBE／dem 平均只跟 ict3dmm 打平；Lee 上全部輸模型 |
| 2 | `ict3dmm` | ICT 3DMM 身分係數擬合 | R1 | 有效 | 驗收 | 0.55／2.46 | 1.39 | 1.23／2.98 | 6.83 | json：ict3dmm/eval_test_ba_g20.json | 偏樂觀（ICT 頭在 ICT 空間）；Lee 解出相機偏 ~5 mm；輸出是 ICT 拓樸 |
| 3 | `gp-posterior` | 高斯過程後驗（ICT PCA＋局部高斯核） | R2 | 有效 | 驗收 | 0.60／2.55 | 1.49 | 1.21／3.00 | 7.04 | json：gp-posterior/eval_test_ba_main.json | σ1 ℓ40；ICT 上跟 ict3dmm 同級（偏樂觀）；Lee 真相機整臉 RMS 4.73（ict3dmm 7.67）；附每頂點 σ；ICT 拓樸 |
| 4 | `ens-assim` | 系集資料同化（EnKF＋Gaspari-Cohn 局地化） | R2 | 部分有效 | 驗收 | 0.86／2.61 | 1.33 | 1.43／3.28 | 7.22 | json：ens-assim/eval_test_ba_main.json | c60、Ne150；偏樂觀（系集從 ICT 抽）；勝 krig、輸 ict3dmm／gp；局地化在 ICT 和 Lee 都扣分（不局地化 c0 0.62/2.21/1.52/1.34/3.37） |
| 5 | `harmonic-transfer` | 調和映射拓樸轉移（ICT→MPFB） | R2 | 有效（工具） | 驗收 | 0.69／2.87 | 1.45 | 1.30／3.35 | 7.67 | json：harmonic-transfer/eval_test_ba.json | 這是把 ict3dmm 結果轉成 MPFB 後的分數；轉換損失中線 +0.06 |
| 6 | `human-variation` | 人與人差異軸調整 | R1 | 有效 | 驗收 | 1.22／3.77 | 1.66 | 1.13／3.20 | 8.63 | json：human-variation/dgx_out/eval_test.json | 偏樂觀（GT 同 ICT 空間）；整臉形狀最好之一 |
| 7 | `vce-joint` | 方差分量估計聯合平差 | R2 | 部分有效（Lee 最穩） | 驗收 | 1.07／2.65 | 1.82 | 1.76／4.35 | 8.82 | json：vce-joint/gt_test_vce=1,sig_sil=15,sig_pri=1,pexp=2,ictb=2_test.json | ICT 上輸人工權重；Lee 正面 RMS 4.89（模型 7.37） |
| 8 | `inner-datum` | 自由網平差＋內約束基準（相機） | R2 | 無效（基準不是瓶頸） | 驗收 | 1.25／3.14 | 1.98 | 1.55／3.94 | 9.06 | json：inner-datum/eval_test.json | 這是 krig 改用新相機的分數；Lee −5 mm 偏差沒消失 |
| 9 | `featcurve-rubbersheet` | 特徵曲線＋橡皮布變換 | R1 | 有效 | 驗收 | 1.07／3.58 | 1.68 | 1.46／3.87 | 9.13 | json：cube-fusion/src_summary.json | 保留 MPFB 拓樸／UV／骨架；驗收 json 只在 cube-fusion／lines-fairing 重跑裡 |
| 10 | `krig` | 趨勢面＋殘差克利金 | R1 | 有效 | 驗收 | 1.27／3.14 | 2.08 | 1.58／4.00 | 9.22 | json：krig/eval_test_ba.json | 直接改主角 MPFB 網格 |
| 11 | `frontier-points` | 前沿點（加進 krig） | R2 | 無效（幾何退化） | 驗收 | 1.27／3.14 | 2.08 | 1.58／4.00 | 9.22 | json：frontier-points/eval_test.json | 水平環繞相機 → 0 個前沿點，結果＝krig；需要俯拍／仰拍 |
| 12 | `dental-arch` | 牙弓 Braun β 修口周 | R2 | 無效 | 驗收 | 1.24／3.18 | 2.08 | 1.56／3.97 | 9.23 | json：dental-arch/eval_test_ba.json | 調整組變差 → 判定雜訊 |
| 13 | `lines-fairing` | 型線光順（套在 krig） | R2 | 無效（只當檢查工具） | 驗收 | 1.26／3.16 | 2.08 | 1.58／4.02 | 9.26 | json：lines-fairing/sweep_final_test.json | 光順前後差都在 ±0.06 mm |
| 14 | `tissue-stiffness` | 軟組織厚度當克利金剛度 | R2 | 無效 | 驗收 | 1.23／3.22 | 2.08 | 1.64／3.98 | 9.28 | json：tissue-stiffness/eval_test_ba.json | 跟均勻核 krig 差 <0.1 mm |
| 15 | `contour-topogrid` | 等高線轉 DEM（水文強化） | R1 | 無效（主角） | 驗收 | 1.35／4.91 | 1.50 | 1.44／3.11 | 9.52 | json：contour-topogrid/dgx_out/gt_test.json | 標準答案用的是合成的規則等高線；主角 Gemini 等高線不一致 → ±14 mm |
| 16 | `profile-network` | 縱橫斷面網＋Coons 補面 | R1 | 部分有效 | 驗收 | 1.05／3.10 | 1.69 | 1.75／4.81 | 9.60 | json：profile-network/sweep_finalba_test.json | ±25° 側線無貢獻（相機誤差放大 2.4 倍） |
| 17 | `sliding-semilandmarks` | 滑動半標點＋3D TPS | R2 | 部分有效 | 驗收 | 1.20／3.40 | 1.84 | 1.59／4.46 | 9.70 | json：sliding-semilandmarks/eval_test_ba.json | 滑動有用；全域 TPS 外插讓 P90 變差 |
| 18 | `inner-contours` | 內部遮擋輪廓（加進 rim-poisson） | R2 | 無效 | 驗收 | 1.33／3.24 | 1.73 | 1.70／4.80 | 9.77 | json：inner-contours/eval_test.json | 偵測位移跟真值幾乎不相關 |
| 19 | `rim-poisson` | 輪廓生成線切平面＋差分 Poisson | R2 | 有效 | 驗收 | 1.12／3.28 | 1.71 | 1.72／4.87 | 9.86 | json：rim-poisson/eval_test.json | 保留模板拓樸；中線勝 krig |
| 20 | `conic-lofting` | Liming 圓錐曲線放樣 | R2 | 部分有效 | 驗收 | 1.78／3.84 | 1.92 | 1.70／4.16 | 9.92 | json：conic-lofting/eval_test_ba.json | 中線、臉面同 krig 級；固定點 P90 沒贏模型 |
| 21 | `leveling` | 差分深度水準網平差 | R1 | 部分有效（抓畫錯） | 驗收 | 1.11／3.71 | 1.84 | 1.61／4.45 | 10.00 | json：leveling/gt_final_test.json | 點跟點深度工具同級；閉合差抓 10 mm 畫錯 83% |
| 22 | `nonparallel-contours` | 非平行截面 HRBF 隱函數 | R2 | 部分有效 | 驗收 | 1.05／3.54 | 1.62 | 1.69／4.97 | 10.13 | json：nonparallel-contours/sweep_final_test.json | 改善幾乎全來自中線＋具名點；加水平層反而變差 |
| 23 | `support-function` | 支撐函數截面 | R2 | 部分有效 | 驗收 | 1.46／3.87 | 2.60 | 1.60／3.85 | 10.32 | json：support-function/eval_test_ba.json | 剖面加 σx18 版；純支撐函數 1.67/4.78/1.98/1.77/4.45 |
| 24 | `breakline-tin` | 骨架線＋斷裂線約束 TIN | R1 | 部分有效 | 驗收 | 1.05／3.25 | 2.59 | 1.68／4.69 | 10.53 | json：breakline-tin/gt_test.json | 有用的是描線，不是斷裂線約束 |
| 25 | `sh-geoid` | 球諧大地水準面式先驗（Kaula 律） | R2 | 無效 | 驗收 | 1.05／4.43 | 2.39 | 1.94／4.35 | 11.17 | json：sh-geoid/eval_test_ba_main.json | L24；只贏中性模型；各向同性對角先驗沒有人臉相關、只能沿半徑移 |
| 26 | `interp-bench` | 內插法大比較（最佳：殘差＋克利金） | R1 | 部分有效（結論型） | 驗收 | 0.91／3.35 | 3.80 | 1.75／4.28 | 11.43 | json：interp-bench/dgx_out/final.json | 前五名差 <0.15 mm → 瓶頸是測站少 |
| 27 | `vll` | 垂直線軌跡法（物方匹配） | R1 | 無效 | 驗收 | 1.43／4.23 | 2.33 | 1.81／4.92 | 11.48 | json：vll/gt_final_test.json | 改善靠剪影；邊緣匹配只 10～16% 格有信心 |
| 28 | `hachure-gradient` | 暈滃線→坡向場積分 | R1 | 無效 | 驗收 | 0.92／3.16 | 3.35 | 1.80／6.09 | 12.60 | json：hachure-gradient/gt_test_final.json | 改善全來自高程點；只用照片線場變差（1.85/4.19） |
| 29 | `face_slice` | 切面法（水平切層 loft） | 切面 | 部分有效 | 驗收 | 1.59／6.35 | 1.62 | 1.75／5.01 | 12.98 | json：cube-fusion/src_summary.json | 這裡是 cube-fusion 用同一套 face_more_gt 重跑的數字；切面法自己的量法（GT_LOG 式）是 1.76/5.99、中線 1.36、剖面 0.97 |
| 30 | `hillshade` | 暈渲比值反推起伏 | R1 | 部分有效（只補細節） | 驗收 | 1.44／3.41 | 3.85 | 1.78／6.28 | 13.54 | json：hillshade/gt_val_m00.json | 從中性 m00 出發；細節 RMS −7%（大形狀修好時 −16%） |
| 31 | `(中性模型 m00)` | 直接用 ICT 中性臉（不量） | 基準 | 基準 | 驗收 | 1.72／3.59 | 4.10 | 2.07／6.36 | 14.05 | json：krig/eval_test_ba.json | 所有方法要贏的底線 |
| 32 | `asaro-planes` | Asaro 頭像大面 | R2 | 無效 | 驗收 | 1.53／3.93 | 4.17 | 1.95／6.48 | 14.58 | json：asaro-planes/gt_test_m00.json | 從中性模板；疊在 krig 上 1.35/3.49/2.12/1.55/3.83 |
| 33 | `mirror-parallax` | 鏡像立體像對視差 | R1 | 無效（灰黏土） | 驗收 | 1.38／3.50 | 5.14 | 2.20／7.19 | 15.83 | json：mirror-parallax/gt_ba_tex0_test.json | 灰黏土正式；有紋理合成 0.91/2.96、中線 3.74；主角破面 |
| 34 | `hull` | 多視角剪影雕刻 | R1 | 無效 | 驗收 | 9.00／17.50 | 1.60 | 10.60／28.10 | 47.20 | 手抄（NOTES） | 凹處全填平；eval_all_ba.json 只有 12 顆合併（7.9/18.0/2.1/10.0/27.1） |
| — | `(點深度工具 h03)` | 照片點深度工具（主角可用版） | 舊 | 部分有效 | 驗收 | 1.02／3.03 | 1.96 | — | — | 手抄（NOTES） | 量法不同：固定點是具名點 ΔY（GT_LOG），不是表面距離；同量法的模型是 1.62/3.96、中線 4.06；點籠臉面 RMS 4.09；bundle-adjust 同情境重跑工具是 0.97/3.07/1.60 |
| — | `sketch (MPFB2 打草稿)` | 打草稿建模法 | 舊 | 部分有效 | — | — | — | — | — | — | 沒做標準答案驗證；主角中線剖面 vs 側面照 RMS 1.73 mm（c2a）；遊戲主角目前用這個 |
| — | `contour (Gemini 等高線)` | Gemini 等高線圖雕刻 | 舊 | 無效 | — | — | — | — | — | — | 沒做標準答案驗證；等高線換算後臉區 RMS 7.1 mm；鼻唇角變差 |
| — | `mono-depth (單眼深度)` | 單眼深度模型（DA2／Depth Pro／Marigold） | 舊 | 無效 | — | — | — | — | — | — | 沒做標準答案驗證；最好的 Depth Pro 剖面 1.94 mm，比原模型 1.84 差 |
| — | `trellis (TRELLIS.2)` | TRELLIS.2 照片轉 3D | 舊 | 無效 | — | — | — | — | — | — | 沒做標準答案驗證；生成網格側面剖面 1.43～1.68 mm（原模型 1.73） |
| — | `wrap (法線包覆)` | TRELLIS 法線貼合 ±6 mm | 舊 | 無效 | — | — | — | — | — | — | 沒做標準答案驗證；剖面 1.73→1.32 但翻面 15→159、凸度出界 |
| — | `nicp (特徵點 NICP)` | TRELLIS 特徵點非剛性貼合 | 舊 | 無效 | — | — | — | — | — | — | 沒做標準答案驗證；定版剖面 1.69 mm（目標 1.3 沒達到） |
| — | `bundle-adjust` | 光束法平差＋自率定 | R1 | 部分有效 | 驗收 | 1.14／3.50 | 1.69 | — | — | json：bundle-adjust/gt_r2_test.json | 只出點，沒有面；85 mm 透視算圖上 0.80/2.22 勝點深度工具 1.08/2.66 |
| — | `shadow-height` | 陰影測高 | R1 | 無效 | 驗收（物理太陽光算圖） | 1.72／3.59 | 3.65 | — | — | 手抄（NOTES） | 輸入不同：另外用 Cycles 太陽光重算 GT；固定點＝模板；Workbench 算圖完全失敗；AI 柔光量不到 |
| — | `terminator-line` | 明暗分界線 n·l=0 | R2 | 無效（前提不成立，停止） | — | — | — | — | — | — | GT 算圖上球諧光照已解釋 99%，分界線只多 0.1% → 沒有重建 |

\* 排序分＝固定點 P90＋中線 RMS＋正面深度 P90（mm，越小越好），只給「驗收組、三項都有」的方法排名；其他（調整組、只有點沒有面、沒做標準答案、量法不同）列在後面不排名。單位 mm；驗收組＝ICT v01～v04，FM_CAM=ba、不用 ICP。
<!-- AUTO:FACE_TABLE END -->

**Lee 掃描頭（不在 ICT 空間，解出相機 FM_CAM=ba）的重點數字**（固定點 中位／P90、中線、正面深度 中位／P90）：
| 方法 | Lee（ba） | 備註 |
|---|---|---|
| 中性模型 m00 | 2.47／3.43、3.92、4.29／7.76 | |
| ict3dmm | 3.32／4.91、5.56、3.97／7.48 | 理想相機中線 0.7、正面 1.1／5.3（明顯贏模型） |
| krig | 2.89／3.48、7.01、4.56／9.37 | 理想相機 中線 0.92、正面 2.3／6.4 |
| hull | 9.0／16.3、5.7、5.5／15.7 | |
| inner-datum（ict，修正 Lee 標點後 leefix） | 1.30／3.00、4.51、2.93／6.95 | Lee 相機姿態差 7～11° |
| cube-fusion（dem，含 ict） | 3.15／4.46、5.39、4.00／7.39 | 全部輸模型（相機基準 −4.4 mm） |
| vce-joint | 正面 RMS 4.89（模型 7.37、固定權重 9.37） | Lee 上最穩 |
| ens-assim（c60，選用） | 2.42／3.26、4.92、3.44／7.19 | 真相機 正面 1.70／6.55、RMS 7.77（不局地化 c0 1.37／5.80、RMS 5.11）；BA 最好的是 c30 1.52／2.86、4.60、4.11／7.33 |
| **gp-posterior（s1l40，選用）** | 2.35／3.33、5.72、2.71／8.35 | **真相機 正面 1.23／5.82、整臉 RMS 4.73（ict3dmm 1.14／5.32、RMS 7.67；只用 PCA RMS 5.27；中性模型 7.55）**；BA 下正面中位 2.71 勝模型 4.29、ict3dmm 3.97，P90 沒贏 |
| sh-geoid（L24，選用） | 2.64／4.15、3.72、3.78／7.46 | 真相機 正面 3.03／6.03、RMS 7.77；只有中線（1.39）比模型好 |

---

## 4. 跨方法的共同發現

1. **主角側面照疑似歪 6°**：點深度工具 BA 解出側面相機 roll −6.0°／pitch +5.7°（r02），剖面去傾斜後 RMS 4.29→2.01；切面法、breakline-tin（額頭鼻子前推 8～10 mm）、krig、profile-network 都量到同方向的「眉間鼻根前 ~7 mm、下巴後 ~7 mm」。標準答案上工具的 roll 誤差只有 1.7～2.4° RMS，6° 超過 2.5 倍，不太像單純雜訊；但也可能是 AI 照片四張不是同一顆頭。**工具分不出來**。建議：重生一組「同一顆頭」的四角度照片，或至少重生側面照。
2. **相機基準差是瓶頸**：
   - 標準答案上，理想相機 vs 解出相機差很多（krig 中線 1.4→2.1、featcurve 0.3→1.7、hull 0.36→1.6、rim-poisson 1.09→1.71）。7.6 px 標點雜訊下 yaw 錯 3° 很常見。
   - Lee 頭上（跟模型差很多的臉），用解出相機時所有方法整體偏 −4.4～−5.3 mm、反而輸模型。inner-datum 試了自由網＋內約束：ICT 上持平、Lee 偏差沒消失（−5.3→−5.0），原因是 Lee 上相機姿態差 7～11°（拿掉所有先驗也在）＋Lee 中線具名點不在表面。**結論：不是基準定義的問題，是 4 張照片＋7.6 px 標點定不準相機**。
   - 3/4 照片的深度靈敏度只有 sin25°＝0.42：輪廓換成深度要除 0.42，相機水平誤差放大 2.4 倍（krig、profile-network、leveling 都碰到）。
3. **靠照片明暗／紋理一致性的方法被 AI 照片打敗**：hillshade（主角 δD 不可靠）、shadow-height（AI 柔光量不到；連 Workbench 算圖都失敗，只有物理太陽光算圖勉強可用）、mirror-parallax（主角破面）、vll（邊緣只 10～16% 格有信心）、hachure-gradient（照片線場比模板還差）、asaro-planes（大面亮度跟真值相關只 0.32）、terminator-line（前提不成立）、inner-contours（偵測位移跟真值不相關）、Gemini 等高線（線距各區不一致，±14 mm）、痣（AI 每張重畫，排列不同）。**只有剪影和人手標的點是四張照片之間穩定的資訊。**
4. **測站太少**：interp-bench 證明 IDW、自然鄰點、張力樣條、薄板 RBF、克利金前五名差 <0.15 mm（小於雜訊）。臉上只有約 19 個具名點＋剪影；換內插法、換光順（lines-fairing ±0.06 mm）、換核（tissue-stiffness <0.1 mm）、換截面曲線（conic／support）都沒有實質進步。要進步只能**增加觀測量**。
5. **前沿點需要俯拍、仰拍**：frontier-points 在 12 顆頭上找到 0 個前沿點，因為 4 台相機都繞垂直軸水平環繞，極平面跟剪影切點退化。之後要拍照時，加一張俯拍（約 +30°）和一張仰拍（約 −20°）就能產生前沿點和新的剪影約束。
6. **融合以 GLS 最好**：cube-fusion 的 CUBE 多假設、dem-fusion（σ 加權平均）只跟 ict3dmm 打平，因為各方法共用同一套相機和剪影、**誤差是一起錯的**；改用「相關誤差」的廣義最小平方（GLS）加權才真的變好（目前全部第一）。VCE 自動估權重在 ICT 上反而輸人工權重（把相機誤差當成臉形），但在 Lee 上最穩。
7. **模型先驗不能拿掉**：點深度工具裡把模型先驗放寬會變差（7.6 px 雜訊下先驗擋掉的變異比它造成的偏差大）；只用 Laplacian、不靠 ICT 的 vce-joint 版本兩邊都不行；全域 TPS 外插（sliding-semilandmarks）讓 P90 變差。
8. **ICT 基底的方法在 ICT 頭上偏樂觀**：ict3dmm、human-variation、gp-posterior、ens-assim 在 ICT 驗收組數字最好（答案和先驗同分布），但 Lee 上優勢大部分被相機偏差蓋過。
9. **像不像主要差在髮型、眉毛、膚色**：12-11 所有幾何方法做出來的頭貼皮膚後幾乎分不出差別；跟照片的差距主要是瀏海 vs 油頭、眉毛、膚色（12-11 日誌結論）。
10. **能抓大錯、不能抓 1～3 mm**：點深度工具只能可信地改 ≥4～5 mm 且四張一致的大結構（主角耳垂高 ~13 mm、5σ 以上）；leveling 的閉合差能抓 ≥10 mm 的畫錯（83%），5～7 mm 抓不到。
11. **先驗要「PCA＋局部核」相加，不要「截斷相關」**（第 5 批）：三種同化共用同一個觀測與迭代，只換先驗共變異數。gp-posterior（PCA＋σ1 mm、ℓ40 mm 高斯核）在 Lee 真相機上整臉 RMS 4.73，勝 ict3dmm 7.67；ens-assim 的 Gaspari-Cohn 局地化（相乘、截掉長距離相關）在 ICT 和 Lee 上都扣分，因為截掉的正是真實的人臉長距離相關；sh-geoid 的各向同性球諧先驗沒有人臉相關，三種裡最差。人臉知識主要在 PCA 共變異數裡（只用核不用 PCA 時 t01 中線 4.1 mm）。
12. **Lee 外部測試本身有兩個問題**（inner-datum 發現）：Lee 頭上解出的相機姿態本身就定不準 7～11°（側面 yaw 少 9.5°，拿掉所有先驗也在）；`src/face_more_lee.py` prep 取的中線具名點不在 Lee 表面上（pg 錯 22 mm、sl 10、li 6.2、ls 4.0 mm）。所以之前「Lee 用解出相機時比模型差」的結論要打折；inner-datum 的 `lee_case_fixed()`（`--set leefix`）有不改共用程式的繞過修法，`face_more_lee.py` 本身還沒修。

---

## 5. 每一種方法

格式：key、中文名、來源領域｜原理｜實作要點｜正式數字（驗收組，FM_CAM=ba，固定點 中位／P90、中線 RMS、正面深度 中位／P90，mm）｜結論｜路徑｜重跑。
沒有特別寫的時候：程式在 `src/face_more_<key>.py`、資料在 `fm/<key>/`（NOTES.txt；從 DGX 複製回來的放 `fm/<key>/dgx_out/`）、網頁圖 `img/<key>_proc.jpg`、`img/<key>_skin.jpg`、DGX 輸出 `~/projects/face-more/work/out/<key>/`。

### 5.0 背景：逐項修改循環 r00～r10（12-10）
- 方法：正式主角逐輪改一兩個部位，每輪用 `src/face_eval.py` 拍正面／側面，跟概念圖套圖比對（`face_overlay.py`：特徵點差距 mm），評審 8 項各 0～10 分。
- 成果：總分 28→30→32→35→36→38→40→40→40／80（r07 最佳；r08 嘴唇接縫破面；r09～r10 加皮膚明暗、照片投影膚色貼圖）。
- 結論：逐項亂修會互相打架、進步很慢 → 改成「打草稿」從素臉重來。使用者指示 METHOD／skill 不要寫這 10 輪，這裡只當背景保存。紀錄：`chars/face_loop/LOG.md`（r00～r10 各節）。

### 5.1 舊方法 8 種（12-10～12-11）

這 8 種沒有用 face_more_gt 的標準答案量法評分（除了點深度工具與標準答案比對本身），比較的是「主角模型中線剖面 vs 側面照片剪影」的 RMS（模型 c2a＝1.73～1.84 mm）。貼膚色圖：`img/all_skin.jpg`（8 排）、各自 `img/<名>_skin.jpg`，設定見 `chars/face_skin/NOTES.txt`。

#### sketch — 打草稿建模法（MPFB2）｜來源：美術素描＋人體測量｜部分有效（目前遊戲用）
- 原理：像畫素描一樣由大到小、一層只做一件事：第 0 步回素臉 → 1 輔助線 → 2 外形（包覆變形）→ 3 大面 → 4 五官定位（相似變換＋調和內插）→ 5 五官形狀（5a 眼型、5b 鼻唇、5c 眼球）→ 6 照片投影＋細節質感。每一步之後跑頭部檢查 H1～H12。
- 數字：外輪廓誤差 s2→s3 下巴寬 +8.1→−0.4 mm、下顎線最大 −16.8→+1.0；校準 2a 全身在人體測量平均 ±1 SD 內；中線剖面 vs 側面照 RMS 1.73 mm（c2a）。沒做標準答案驗證。
- 結論：可控、穩定、不出怪形，但 1～3 mm 的深度靠人工判斷；是遊戲主角（`chars/01-hero.glb`）的來源，也是後面所有方法的「模板」。
- 路徑：`chars/face_sketch/METHOD.md`（第 0～15 節）、`MEASURES.md`、`example/`、`s0～s6/`；skill `.claude/skills/face-sketch-modeling/SKILL.md`；`src/face_sketch_*.py`、`src/head_check.py`；圖 `img/sketch_steps.jpg`、`sketch_skin.jpg`。
- 重跑：`python src/run_all.py 01 body export_m`（各步參數在 `src/cfg_01.py`；METHOD 第 14 節 DGX 跑法）。

#### contour — Gemini 等高線圖｜來源：地理（等高線）＋AI 生圖｜無效
- 原理：讓 Gemini 依正面＋側面照畫正面彩色等深線圖（要求每 5 mm），色相→相對深度→用側面剖面定 mm→跟模型的差當位移雕刻（低通 σ 4 mm、上限 ±4 mm）。
- 數字：前後順序 100% 對、構圖對齊 RMS 1.6 mm；但線距不是 5 mm（鼻子 1.5 mm、臉側 8 mm 一條），最好的換算臉區仍差 RMS 7.1 mm；眉毛畫成凹坑 +9.9 mm。雕 100% 版鼻唇角 102.9→109.6°（往壞的方向）、翻面 15→21。
- 結論：AI 等高線只有「前後順序」可信，不能換算成 mm；只能當定性檢查（顴骨可再前、頦唇溝可再深、鼻樑可再高）。
- 路徑：`chars/face_contour/`（REPORT.md、gemini_front_v1.jpg、params.json、field_report.json、compare_stats.json）；`src/face_contour.py`（field／compare）、`src/face_contour_bl.py`（probe／sculpt）；GLB `chars/dgx_out/contour/.../01-hero_ct050*.glb、ct100*.glb`；圖 `img/contour_*.jpg`。DGX 工作區 `sword-chars-blender/workspace/contour`（1.1 GB）。
- 重跑：`python src/face_contour.py field` → DGX `face_contour_bl.py probe/sculpt` → `face_contour.py compare`。

#### mono-depth — 單眼深度模型｜來源：AI（電腦視覺深度估計）｜無效
- 原理：Depth Anything V2（Large 518／1022、Base、Metric-Indoor）、Apple Depth Pro、Marigold v1.1 估正面照深度，用側面照剪影剖面定比例，再跟模型比。
- 數字：只有 Depth Pro 剖面殘差 ≤2 mm（1.94，留一法 2.11），**每一個深度模型的中線都比現有模型（1.84）離照片更遠**；耳屏只估到 41～77 mm（照片 113）→ 臉側被壓扁 30～60%；模型之間互相矛盾（顴骨 −5.7～+5.4）。保守雕刻（Depth Pro ∧ 等高線同號）中線 1.84→1.71，鼻唇角往目標外走 2.5°。
- 結論：單張正面照片的單眼深度不夠準，不放進流程。（DA2-Large 是 CC-BY-NC 非商用，本來就不能進遊戲。）
- 路徑：`chars/face_depth/`（NOTES.txt、raw/、report_*.json、diff_*.png、consensus_depthpro.json）；`src/face_depth.py`；DGX `~/projects/mono-depth`（33 MB）；圖 `img/depth_*.jpg`；深度雕刻 GLB 12-12 補做在 DGX contour 工作區 `glb_depth/01-hero_d100.glb`。
- 重跑：DGX `cd ~/projects/mono-depth && docker compose run --rm ... python run_depth.py`；本機 `python src/face_depth.py`。

#### trellis — TRELLIS.2 照片轉 3D｜來源：AI（圖生 3D）｜無效
- 原理：DGX 上 TRELLIS.2 從正面照單張生成半身 3D（1024，3 個種子），對齊（相似 ICP、大範圍尺度掃描）後量剖面、跟模型比。
- 數字：每個種子 208～344 秒、記憶體峰值 ~50 GB；側面剖面 vs 照片 s1 1.50、s2 1.43、s3 1.68（原模型 1.73）；生成網格臉頰比模型後 8～9 mm。
- 結論：單張正面生成的側面輪廓沒有比原模型準很多；sn、ls 兩列（原模型最大誤差）生成網格本身也錯。⚠ 同時開 TRELLIS＋Hunyuan3D＋Blender 讓 DGX 失聯 → 規則「DGX 一次只跑一個重工作」。Hunyuan3D-2.1 沒做完（授權有地區限制）。
- 路徑：`chars/face_3dgen/`（NOTES.txt、tgen.py、hgen.py、gen/、aln_*.npz、profile_stats.json）；`src/face_wrap3d.py`、`face_wrap3d_cmp.py`、`gen_peek.py`；DGX `sword-chars-blender/workspace/gen3d`（1.3 GB）；圖 `img/trellis_gen.jpg`、`trellis_skin.jpg`。
- 重跑：`face_3dgen/w3.sh`（align／wrap／eval／glb／render），生成 `tgen.py`。

#### wrap — TRELLIS 法線包覆（±6 mm）｜來源：幾何處理（網格貼合）｜無效
- 原理：MPFB 皮膚頂點沿法線射線投影到生成表面 → 純量位移、限幅 ±6 mm、拉普拉斯平滑 6 次；眼裂、唇縫、嘴角、鼻底等遮罩回原形。
- 數字（c2a → 50% → 100%）：剖面 1.73→1.47→1.32；凸度 142.0→139.5→135.3（出界）；鼻唇角 102.9→98.3；**翻面 15→56→159**。
- 結論：數字上剖面變好，但嘴唇、鼻翼出現小凹凸，看起來沒有更像；限幅擋掉大部分差異。
- 路徑：同 trellis；GLB `chars/face_3dgen/glb/01-hero_w_t_front_s1_{050,100}*.glb`；圖 `img/wrap_*.jpg`。

#### nicp — 特徵點非剛性貼合（NICP）｜來源：幾何處理｜無效
- 原理：特徵點鎖定（嘴角、下巴、pg…）＋非剛性 ICP 貼到 TRELLIS 生成網格，翻面附近局部平滑；調 6 輪。
- 數字：定版（第 5 輪）剖面 1.69（目標 ≤1.3 沒達到；最好第 3 輪 1.42 但凸度掉到 136～137、H1／H5 壞）；翻面 15（沒增加）；sn／ls 仍 +4.4／−4.8 mm。
- 結論：「中線跟生成網格」和「角度在範圍內」互相衝突；生成頭本身在鼻下、上唇就是錯的，下半臉被收窄。
- 路徑：`chars/face_3dgen/NOTES.txt` 第五節、`glb/01-hero_n_t_front_s1_{100,050}*.glb`、`nicp_*.log`；圖 `img/nicp_*.jpg`。參數：`W3_NLOCK=mouth_R:xz,mouth_L:xz,me:xyz,pg:xyz,sl:z W3_NLOCKW=40 W3_NLOCKR=8`…（NOTES 第五節全文）。

#### pointdepth — 照片點深度工具｜來源：測量學（平板儀交會、三角測量＋光束法平差）｜部分有效
- 原理：在 4 張照片上手標同名點（labels.json，27 點有深度），BA 一起解相機與點 3D 位置（模型先驗 σ 6 mm、角度先驗、Huber），把點串成低多邊形點籠（77 頂點、130 面），再慢慢改。
- 數字：合成測試九成點在 0.83 mm 內；標準答案驗收組（h03，主角可用版）固定點 1.02／3.03、中線 1.96、點籠臉面 RMS 4.09（模型 4.4）；加痣＋兩次標點平均 r03：0.92／2.63、中線 1.54。主角 σ_click 7.6 px；側面相機 roll −6.0°。
- 結論：能抓 ≥5 mm 且四張一致的大結構（主角耳垂高 ~13 mm 成立）；1～3 mm 不能靠它；只有 6～7 成的點比模型準，留一驗證挑不出哪些點是對的。主角照片的痣四個角度排列不一致，用不了。**後面所有方法的相機（FM_CAM=ba）都來自這支工具的 BA。**
- 路徑：`chars/face_pointdepth/`（DESIGN.txt 43 KB 設計書、BUILD_LOG.txt、NOTES.txt、labels.json、points.json、lowpoly_L1*.glb、out/r01、r02）；`src/face_pointdepth.py`；圖 `img/pd_*.jpg`。
- 重跑：`python -X utf8 src/face_pointdepth.py all --run r02`；合成 `python -X utf8 src/face_pointdepth.py synth-eval --run r01 --reps 20`。

#### gt — 標準答案比對（像訓練 AI 一樣來回比對）｜來源：機器學習的驗證集概念｜有效（驗證方法）
- 原理：下載有臉的 3D 頭（ICT-FaceKit、Lee），每個角度截圖當照片，跑工具，跟真值比；每輪只改一件事，連續 2 輪沒超過雜訊（~0.05 mm）就停。調整組 8 顆×8 情境×2 次＝128 次一輪。
- 數字（調整組，每輪）：r00 原工具 固定 1.10／3.29、中線 2.54 → r01 加痣 0.98／2.78、1.81 → r03 加兩次平均 0.90／2.60、1.69 → r05 停。驗收組見 pointdepth。MediaPipe 偵測點在灰黏土上差 10.7～17 px → 不用。
- 結論：建立了「同一套標準答案、mm 誤差」的比較方法，是後面 36 種方法的共同驗證基礎（共用模組 `src/face_more_gt.py`）。
- 路徑：`chars/face_pointdepth/gt/`（GT_LOG.txt、eval/<輪>_<組>.json、a_renders_*.png、b_err_*.png、c_clay_*.png、d_rounds.png）；`src/face_pointdepth_gt.py`、`face_pointdepth_gt_bl.py`；DGX `~/projects/face-groundtruth/`、`~/projects/face-pointdepth/`（compose）、`sword-chars-blender/workspace/pointdepth/`（313 MB）；圖 `img/gt_*.jpg`。
- 重跑：`cd ~/projects/face-pointdepth && docker compose run --rm -T pd python -X utf8 src/face_pointdepth_gt.py eval --round r03 --set tune --opts moles=1,avg2=1`；算圖 `cd ~/projects/sword-chars-blender && docker compose run --rm -T blender bash -c "cd /work/pointdepth && timeout 3200 blender-run -b --factory-startup --python src/face_pointdepth_gt_bl.py --"`。

### 5.2 切面法（face_slice）｜來源：工程（水平切層 loft）＋人臉標準切面｜部分有效
- 原理：從頭頂到下巴每 dz 切一層水平面（L1 8 mm×32 點、L2 2 mm×128 點）；每層只用剪影量左右寬（正面照）與前後（側面照），「形」用 ICT 中性頭同高度的切面外包絡，依量到的寬度放大、中線凸出差只加在中線附近（σx 18 mm），層與層 loft。
- 實作要點：耳朵段用寬度曲線驟減／驟增偵測後不量；主角頭髮（剪影邊緣往內暗）不量，沒量到的層外推並 exp(−d/25 mm) 回模板；主角輸出沿 z 平滑 σ 1.5 mm（避免橫紋）。
- 數字（自己的 GT_LOG 式量法，驗收組 real L2）：固定點 1.76／5.99、中線點 1.36、臉面 RMS 3.15、**側面剖面 0.97**（點深度工具 3.47）；點頭 6° 時中線 4.06（怕點頭）。face_more_gt 重跑（cube-fusion）：1.59／6.35、1.62、1.75／5.01。
- 結論：整張臉的形和側面輪廓最準之一；五官固定點量不到（P90 是工具的 2 倍）；側面照點頭就壞。主角只量到 32／124 層寬度（頭髮遮）；跟點深度工具的嘴角差 11 mm。建議當「側面輪廓＋整體臉形」的來源。
- 路徑：`src/face_slice.py`；`chars/face_slice/`（NOTES.txt、01-hero_slice_L1／L2.glb、hero_L1／L2.npz、hero_layers.json、gt/、dgx_logs/）；圖 `img/slice_layers.jpg`、`slice_gt.jpg`、`slice_skin.jpg`；DGX `sword-chars-blender/workspace/faceslice`。
- 重跑：`cd ~/projects/face-pointdepth && ~/projects/facemethods_run.sh docker compose run --rm -T -v ~/projects/sword-chars-blender/workspace/faceslice:/fs -e GT_WORK=/work/face_pointdepth/gt_work pd python -X utf8 /fs/src/face_slice.py gt --set test --scen exact,real,nod6 --reps 2 --tag _final`；主角 `python -X utf8 src/face_slice.py hero`；圖 `face_slice.py figs --web <img>`。

### 5.3 第 1 輪 16 種（12-12，地理／測量為主）

前 3 種（hull、ict3dmm、krig）來自 `fm/SURVEY.txt`；其餘 12 種來自 `fm/CANDIDATES.md`（地理製圖移植）＋使用者另外要的 human-variation。

#### hull — 多視角剪影雕刻（visual hull）｜來源：電腦視覺（地理類比：天際線）｜無效
- 原理：1 mm 體素格投影到 4 張照片，落在任何剪影外就挖掉；交集高斯平滑後 marching cubes。變體「剪影∩模型」。
- 數字：hull 9.0／17.5、中線 1.6、正面 10.6／28.1（平均偏前 +12 mm）；剪影∩模型 1.5／3.5、3.6、2.0／5.7。
- 結論：中線（側面剪影直接決定）跟點深度工具一樣準，但凹處（眼窩、鼻翼溝、嘴角）全部被填平。只能當「外形上限／檢查用」，也是「剪影能提供多少資訊」的下限基準。
- 路徑：`src/face_more_hull.py`、`face_more_figs.py`；`fm/hull/`（hero.npz、hero_masks.npz、eval_all_ba.json；dgx_out 有 lee.npz、gt_v*.npz 等）。
- 重跑（程式開頭用法）：`cd ~/projects/face-more && ~/projects/facemethods_run.sh docker compose run --rm -T -e FM_CAM=ba fm python -X utf8 /fm/src/face_more_hull.py gt --set all`；`… hero`。

#### ict3dmm — ICT-FaceKit 3DMM 身分係數擬合｜來源：電腦視覺／統計形狀模型（MIT 授權）｜有效（偏樂觀）
- 原理：ICT 100 個身分係數，擬合特徵點重投影＋剪影（每張照片的列極值）＋係數先驗。
- 數字：0.55／2.46、1.39、1.23／2.98（g20 設定；最準的單一方法）；Lee 理想相機中線 0.7，解出相機被基準偏差蓋過。
- 結論：ICT 頭上偏樂觀（GT 本身在 ICT 空間）；出完整頭（含耳朵、眼球）但是 ICT 拓樸 → 要用 harmonic-transfer 轉成 MPFB。主角係數 |w|＝13.9（有幾個 >3，AI 照片不一致被擬成較極端的臉）。
- 路徑：`src/face_more_ict3dmm.py`（ICT 基底快取 DGX `work/ict_basis.npz` 17 MB）、`face_more_lee.py`；`fm/ict3dmm/`（hero.npz ICT 拓樸 26719 頂點、eval_*.json）。
- 重跑（程式開頭用法）：`… fm python -X utf8 /fm/src/face_more_ict3dmm.py gt --set test --tag _g20`（g20 參數見 NOTES）；`… hero`。

#### krig — 趨勢面＋殘差克利金（迴歸克利金）｜來源：地理（DEM 製作）｜有效
- 原理：中性臉當趨勢面；測站＝照片量得到的高程殘差：側面剪影每列最前點（σ 1 mm）、3/4 剪影輪廓的水平差 Δ⊥/n_y（σ 1.5/0.42）、具名點三角化（σ 3 mm）；簡單克利金（ℓx 15、ℓz 8、sill 4 mm、每站 nugget＝σ²）。
- 數字：1.27／3.14、2.08、1.58／4.00（不加標點 1.51／3.52）；理想相機中線 1.4。
- 結論：中線跟點深度工具差不多，固定點與正面比中性模型好；**直接改主角自己的 MPFB 網格**，附標準差圖看得到哪裡沒量到。主角：兩頰往後 −8 mm 以上可能是 AI 照片不一致＋除以 0.42 的放大。
- 路徑：`src/face_more_krig.py`；`fm/krig/`（hero.npz、hero_field.npz、hero_stations.npy、eval_*.json）。
- 重跑（程式開頭用法）：`… fm python -X utf8 /fm/src/face_more_krig.py gt --set test --lx 15 --lz 8 --sf 4`；`… hero --lx 15 --lz 8 --sf 4`。

#### breakline-tin — 骨架線＋斷裂線約束 TIN｜來源：地理（TIN＋山脊谷線）｜部分有效
- 原理：描側面剖面、3/4 輪廓、點串線；三角形邊不跨過斷裂線（唇紅邊、鼻唇溝…），線之間保形平滑。
- 數字（RS-front）：1.05／3.25、2.59、1.68／4.69（RMS 5.47）。
- 結論：有用的是「有線」，斷裂線約束本身沒差；主角側照傾斜 6° 讓額鼻前推 8～10 mm，不建議直接用。
- 路徑：`src/face_more_breakline_tin.py`、`_bl.py`；`fm/breakline-tin/`；DGX Blender 工作區 `fm_bt`。
- 重跑：`cd ~/projects/face-more && ~/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8 /fm/src/face_more_breakline_tin.py gt --set test --variants RS-front,R`（Blender 與算圖指令見 NOTES 第 82～87 行）。

#### bundle-adjust — 光束法平差＋自率定＋控制點＋穩健權重｜來源：航測｜部分有效
- 原理：所有相機姿態、焦距（自率定）、連接點一起最佳化，控制距離固定尺度，Huber／Cauchy＋VCE 穩健權重。
- 數字：正交照片 1.14／3.50、中線 1.69（略差於工具 0.97／3.07／1.60）；**85 mm 透視算圖 0.80／2.22**（工具 1.08／2.66），焦距自己估對（83 vs 85 mm）。只出點，沒有面。
- 結論：只在照片真的有透視時有用；主角 AI 照片接近正交（等效焦距 218～453 mm）→ 退回弱透視。穩健權重抓不到 5～7 mm 的畫錯（要更多照片冗餘）。
- 路徑：`src/face_more_bundle-adjust.py`；`fm/bundle-adjust/`（gt_r1／r2_*.json、hero.json）；DGX Blender `facebundle`。
- 重跑（程式開頭用法）：`… fm python -X utf8 /fm/src/face_more_bundle-adjust.py gt --set test --scen base,persp,mix,bias5,bad,gross --reps 2`；`… hero`。

#### contour-topogrid — 等高線轉 DEM（水文強化內插）｜來源：地理（ANUDEM／TOPOGRID）｜無效（主角）
- 原理：等高線＋高程點＋谷線當排水線，薄板／調和內插，強制谷線連續、無假窪地。
- 數字（標準答案用合成的規則等高線，情境 g，topo）：1.35／4.91、1.50、1.44／3.11。平台面積 4.5%→2.2%、假窪地 ~10→~2。
- 結論：地理方法確實解決了它要解決的問題，但改善多來自「用量測點校正」；主角 Gemini 等高線線距各區不一致（殘差 6 mm）→ ±14 mm 修改不可信，不能用。需要「全臉規則一致、每條線標 mm」的等高線。
- 路徑：`src/face_more_contour-topogrid.py`；`fm/contour-topogrid/`（dgx_out 有 gt_test.json、gt_v01_*.npz、hero）；DGX 另有 `work/contour-topogrid/`。
- 重跑：本機 `python -X utf8 src/face_more_contour-topogrid.py prep-hero`；DGX `… -e FM_CAM=ba -e FM_ICP=0 fm python -X utf8 /fm/src/face_more_contour-topogrid.py gt --set test --scen g,gb,gr,ideal --tag _test`。

#### featcurve-rubbersheet — 特徵曲線＋橡皮布變換（Laplacian／ARAP）｜來源：地理（橡皮布變換、地圖接合）｜有效
- 原理：在照片上描特徵曲線（眉弓、眼瞼緣、唇紅邊、下顎線、側面剖面）三角化成 3D 曲線，加剪影，用 Laplacian／ARAP 把 MPFB 網格拉過去（lam_b=300、huber=2.5）。
- 數字：1.07／3.58、1.68、1.46／3.87；曲線上 1.30／3.09；臉部頂點 2.04／3.95；理想相機中線 0.3。
- 結論：中線、曲線、臉中央都比模板準，中線略勝點深度工具；**保留拓樸／UV／骨架，可直接接到主角**（只取臉中央，沒描到的地方會外插歪）。注意 `01-hero.glb` 跟 pointdepth model_points 差 12.4 mm。
- 路徑：`src/face_more_featcurve-rubbersheet.py`、`_bl.py`；`fm/featcurve-rubbersheet/`（dgx_out：gt/*_tune.json、hero/hero_lap.*）；DGX Blender `featcurve`。⚠ 驗收組 eval json 沒有存在本資料夾；正式數字取自 cube-fusion／lines-fairing 的同設定重跑。
- 重跑：`~/projects/facemethods_run.sh docker compose run --rm -T -e FM_CAM=ba -e FM_ICP=0 fm python -X utf8 /fm/src/face_more_featcurve-rubbersheet.py gt --set test --tag final_ba --opts lam_b=300,huber=2.5`；`… hero --opts lam_b=300,huber=2.5`；Blender＋算圖 `~/projects/facemethods_run.sh ~/projects/sword-chars-blender/workspace/featcurve/run.sh`。

#### hachure-gradient — 暈滃線／結構線→坡向場積分｜來源：地理（暈滃線、坡度坡向圖）｜無效
- 原理：照片正射化，亮度梯度方向當結構線（坡向）、色調當坡度，Poisson 積分回深度，高程點錨定。
- 數字：0.92／3.16、3.35、1.80／6.09；只用照片線場（不錨定）1.85／4.19（變差）；只用高程點 1.10／3.10。
- 結論：人臉上亮度梯度方向是曲率＋光造成的，不是坡向；改善幾乎全來自高程點。可保留「模板坡度場＋高程點 Poisson 傳播」這個簡單做法。
- 路徑：`src/face_more_hachure-gradient.py`；`fm/hachure-gradient/`。
- 重跑（程式開頭用法）：`… fm python -X utf8 /fm/src/face_more_hachure-gradient.py gt --set test --tag final`；`… sweep --set tune`；`… hero`。

#### hillshade — 暈渲比值反推起伏（hillshade-ratio）｜來源：地理（暈渲、photoclinometry）｜部分有效（只補細節）
- 原理：用模板頭算同光源暈渲，跟照片灰階相除，比值轉坡度修正，積分回深度；光照用 2 階球諧擬合。
- 數字（從中性 m00）：1.44／3.41、3.85、1.78／6.28；細節起伏 RMS −7%（大形狀先修好時 −16%）。
- 結論：只能修 0.5～1 mm 的細節，要接在其他方法後面；主角 AI 照片膚色紋理不一致、光不是物理光 → δD 不可靠。
- 路徑：`src/face_more_hillshade.py`；`fm/hillshade/`（gt_val_*.json；光照擬合被 asaro-planes、terminator-line 共用）；DGX Blender `faceskin_hillshade`。
- 重跑：`docker compose run --rm -T fm python -u -X utf8 /fm/src/face_more_hillshade.py gt --heads v01,v02,v03,v04 --relight 1 --curv 0 --iters 8 --lam 1 --mu 0.0003 --tag val_m00`（包 facemethods_run.sh）。

#### interp-bench — 內插法大比較｜來源：地理／海測（IDW、自然鄰點、張力樣條、最小曲率、RBF、克利金）｜部分有效（結論型）
- 原理：同一組測站（點、點＋剖面）、raw（直接內插高度）vs res（趨勢面＋殘差）× 7 種內插。
- 數字：最佳「點＋剖面、殘差、普通克利金」0.91／3.35、3.80、1.75／4.28；前五名差 <0.15 mm。
- 結論：**「趨勢面＋殘差」一定要做**（res 比 raw 整面 P90 好一半）；用哪種內插不是瓶頸，瓶頸是測站少（約 19 點）。
- 路徑：`src/face_more_interp-bench.py`、`_bl.py`；`fm/interp-bench/`（tune.json；dgx_out/final.json 含調整＋驗收全部組合）；DGX Blender `faceinterp`。
- 重跑：`cd ~/projects/face-more && ~/projects/facemethods_run.sh docker compose run --rm -T -e OMP_NUM_THREADS=1 fm python -X utf8 /fm/src/face_more_interp-bench.py tune --procs 6`（final／hero／figs 同支）。

#### leveling — 差分深度水準網平差｜來源：大地測量（水準測量、閉合差平差）｜部分有效（抓畫錯）
- 原理：不量絕對深度，只量相鄰點的深度差，沿路線傳遞、環線閉合，最小平方分配閉合差。
- 數字：點 1.11／3.71、中線 1.84（同輸入點深度工具 0.97／3.07／1.60）；網格正面深度 1.61／4.45。
- 結論：同級沒贏；特長是「附合閉合差」當畫錯偵測器（10 mm 畫錯 83% 抓到）。主角三張閉合差小＝AI 照片之間沒有 10 mm 等級的立體矛盾。
- 路徑：`src/face_more_leveling.py`；`fm/leveling/`（dgx_out 有 `01-hero_leveling.glb`）；DGX Blender `facelev`。
- 重跑：`cd ~/projects/face-more && ~/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8 /fm/src/face_more_leveling.py gt --set test --reps 2 --tag final`。

#### mirror-parallax — 鏡像立體像對視差測高｜來源：航測（立體像對）｜無效（灰黏土）
- 原理：把 ±25° 照片鏡射成另一側的「假像對」，OpenCV StereoSGBM 算視差 → 高度差。
- 數字：灰黏土（正式）1.38／3.50、5.14、2.20／7.19；有紋理合成 0.91／2.96、中線 3.74。
- 結論：有紋理時臉頰、下巴的中頻起伏有訊號；鼻樑遠側太斜配不起來；yaw 錯 3° ≈ 深度比例錯 10%。主角版破面不能用。
- 路徑：`src/face_more_mirror-parallax.py`；`fm/mirror-parallax/`。
- 重跑：`FM_CAM=ba FM_ICP=0 python -X utf8 src/face_more_mirror-parallax.py gt --tex 1 --heads v01,v02,v03,v04 --tag ba_tex1_test`；`… hero --asym 1.0`。

#### profile-network — 縱橫斷面網＋Coons 補面｜來源：土木（道路／河道縱橫斷面）｜部分有效
- 原理：側面中線剖面＋±25° 側線＋具名點當斷面網節點，網格之間 Coons 補面，殘差模式（res）加在模板上。
- 數字：1.05／3.10、1.69、1.75／4.81（RMS 5.31）。純斷面網（abs）理想相機中線 0.34 但正面誤差大。
- 結論：中線比點深度工具好；±25° 側線無貢獻（相機誤差放大 2.4 倍）。主角 |ΔY| 中位 2.0／P90 4.6，出現內眼角小凸點、鼻樑折痕。
- 路徑：`src/face_more_profile-network.py`、`_fig.py`；`fm/profile-network/`（hero_net.json）；DGX Blender `pn_skin`。
- 重跑：`docker compose run --rm -T -e FM_CAM=ba -e FM_ICP=0 fm python -X utf8 /fm/src/face_more_profile-network.py sweep --set test --modes res,abs --opts ";contour=0"`；`… hero`；`… figs --head v01`。

#### shadow-height — 陰影測高｜來源：遙測（陰影長度測建物高）｜無效
- 原理：鼻影、眉影長度×太陽高度角 → 鼻子、眉骨比模板高多少。
- 數字：Workbench 算圖完全失敗；另用 Cycles 物理太陽光重算 GT：驗收組中線 4.10→3.65，但鼻高 RMS 4.45（不改 4.00）、4 顆只 2 顆變準；固定點＝模板 1.72／3.59；眉骨量不到。
- 結論：光影要物理一致才能用；AI 照片是柔光 → 量不到。
- 路徑：`src/face_more_shadow-height.py`、`_bl.py`（物理太陽光 GT 算圖）；`fm/shadow-height/`。⚠ 沒有驗收組 eval json（只有 dgx_out/gt_dbg.json），數字手抄 NOTES。
- 重跑：`GT_WORK=<gt_work> FM_WORK=<fm> FM_CAM=ba FM_ICP=0 python src/face_more_shadow-height.py gt --heads v01,v02,v03,v04 --imgset sun --tag sun_test`。

#### vll — 垂直線軌跡法（物方逐格找深度）｜來源：航測（VLL 物方匹配）｜無效
- 原理：球面 DEM 每格沿深度方向試很多個值，投影到所有照片看邊緣是否一致，SGM 平滑；AI 照片用邊緣不用紋理。
- 數字：1.43／4.23、2.33、1.81／4.92。
- 結論：改善主要來自側面剪影距離場；邊緣匹配只有 10～16% 格有信心；真值頭＋真相機最好也只 ~1 mm。
- 路徑：`src/face_more_vll.py`；`fm/vll/`；圖 `img/vll-objectmatch_*.jpg`（檔名用 vll-objectmatch）。
- 重跑：`~/projects/facemethods_run.sh docker compose run --rm -T -e FM_CAM=ba -e FM_ICP=0 fm python -X utf8 /fm/src/face_more_vll.py gt --set test --run final`。

#### human-variation — 人與人差異軸調整｜來源：人體測量學（32 個來源、25 個差異軸）｜有效（偏樂觀）
- 原理：整理人與人之間最大的差異軸（鼻寬、臉深、眉眼距、唇厚…，東亞常模），只沿這些軸調模板（每軸 ≤3 SD），結果一定像一個真人。
- 數字：整臉 1.13／3.20（平均頭 2.07／6.36）；固定點 1.22／3.77；中線 1.66。
- 結論：整臉形狀最好之一，不會出怪形；但固定點細節、耳朵沒有更準；唇厚（最重要的軸）z −0.9 調完只到 +0.1。偏樂觀（GT 同 ICT 空間）。主角 z：鼻寬 +3.5、鼻尖 −2.3、眉眼距 −2.4、下巴 +1.0。
- 路徑：`src/face_more_human_variation.py`；`fm/human-variation/`（DIFFERENCES.md 34 KB 差異軸文獻整理、norms.json；dgx_out/eval_*.json、hero_fit.json）。
- 重跑：`cd ~/projects/face-more && ~/projects/facemethods_run.sh docker compose run --rm -T -e FM_CAM=ba -e FM_ICP=0 fm python -X utf8 /fm/src/face_more_human_variation.py gt --set test`（或 hero）。

### 5.4 第 2 輪 19 種（12-12，其他領域，`fm/SURVEY2.md`）

選法：前一輪學到「測站太少、相機基準、要拓樸轉移、要融合」，所以這輪優先找**能產生新觀測量**的方法。共 8 批；不選的 28 項與原因見 SURVEY2 第 3 節。

**第 1 批：剪影的微分幾何（光學／電腦視覺，Cipolla & Giblin）**——共用 `src/face_more_rimkit.py`、圖 `src/face_more_b1_figs.py`

#### rim-poisson — 輪廓生成線切平面＋差分 Poisson｜有效
- 原理：剪影輪廓上的點，3D 法線＝normalize(視線 × 剪影切線)；深度在射線上找模板最近點當初值，用自寫差分 Poisson 反覆更新；保留模板拓樸。
- 數字：1.12／3.28、1.71、1.72／4.87；理想相機中線 1.09。
- 結論：中線比 krig（2.08）和點深度工具好，正面 P90 比 krig 差；保留模板拓樸，可直接套主角。
- 重跑：`~/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8 /fm/src/face_more_rim-poisson.py gt --set test --tag test`；圖 `python -X utf8 src/face_more_b1_figs.py <img>`。DGX 算圖 `sword-chars-blender/workspace/facemore/rim-poisson/`。

#### frontier-points — 前沿點加進 krig｜無效（幾何退化）
- 原理：兩張剪影都跟同一條極平面相切的點（極線切點）可三角化成 3D 點，當新測站加進 krig。
- 數字：12 顆頭 **0 個前沿點**，結果＝krig（1.27／3.14、2.08、1.58／4.00）。
- 結論：4 台相機都繞垂直軸水平環繞 → 退化。要有俯拍／仰拍才有用（見第 4 節第 5 點）。
- 重跑：`~/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8 /fm/src/face_more_frontier-points.py gt --set test --opts prom=0.3 --tag test`。

#### inner-contours — 內部遮擋輪廓（鼻子壓在臉頰上、顴骨線）｜無效
- 原理：模板用 BA 相機預測 3/4 視角的內部遮擋輪廓，在照片梯度圖上沿法線 ±12 px 找邊，位移轉成 rim 約束加進 rim-poisson。
- 數字：灰黏土上偵測位移跟真值幾乎不相關（誤差 0.88 vs 不改 0.83）；加進 rim-poisson 1.33／3.24、1.73、1.70／4.80。
- 重跑：`~/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8 /fm/src/face_more_inner-contours.py gt --set test --tag test`。

**第 2 批：截面造型（航太、凸幾何）**——共用 `src/face_more_sections.py`

#### conic-lofting — Liming 圓錐曲線放樣｜來源：航太（飛機外形放樣）｜部分有效
- 原理：每層水平截面用 4 張剪影的 8 條支撐線（照片剪影減同相機拍的模板剪影），接觸點之間用有理二次 Bézier（圓錐曲線）差算整圈位移。每條序列扣中位數去偏（解出相機每張有 1～6 mm 基準差）。
- 數字：1.78／3.84、1.92、1.70／4.16。
- 結論：中線和臉面跟 krig 同級、遠好於模型，但固定點 P90 沒贏模型；主角有額頭、口周凹凸。
- 重跑：`cd ~/projects/face-more && ~/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8 /fm/src/face_more_conic-lofting.py gt --set test …`（完整參數見 NOTES 第七節）；圖 `python -X utf8 src/face_more_sections.py figs conic-lofting fm/conic-lofting <img>`。

#### support-function — 支撐函數截面｜來源：數學（凸幾何）｜部分有效
- 原理：每層 h(θ)＝h_模板(θ)＋低階傅立葉修正，8 個方向由剪影極值反投影；包絡 x(θ)＝h n＋h′ t，凹的部分保留模板偏移。
- 數字：剖面加 σx 18：1.46／3.87、2.60、1.60／3.85；純支撐函數 1.67／4.78、1.98、1.77／4.45。
- 結論：同 conic-lofting，整體不如 krig／ict3dmm。
- 重跑：`cd ~/projects/face-more && ~/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8 /fm/src/face_more_support-function.py gt --set test …`（NOTES 第七節）。

**第 3 批：曲線網和光順（造船、醫學截面）**

#### lines-fairing — 型線光順｜來源：造船｜無效（只當檢查工具）
- 原理：切水線（每 1 mm）、縱剖線（x＝0、±10…±40）、等深線（每 5 mm），壓條三階差分光順，BA 點與中線硬約束，鼻唇溝／唇紅邊／口裂／眼裂不光順，三方一致反覆 3 輪。
- 數字：套在 krig 1.27／3.14、2.08、1.58／4.00 → 1.26／3.16、2.08、1.58／4.02；套 featcurve、face_slice、profile-network 都在 ±0.06 mm 內；粗糙度只降 3～4%。
- 結論：這些輸出本來就平滑、誤差是低頻的；只適合當折痕檢查工具。
- 重跑：`~/projects/facemethods_run.sh docker compose run --rm -T -e FM_CAM=ba fm python -X utf8 /fm/src/face_more_lines-fairing.py prep --set all`；`… sweep --set test --tag final --opts "mu=3,wl_dz=1"`；`… hero --input pn --opt mu=3,wl_dz=1`（/fm/src 要有 face_slice.py 複本）。

#### nonparallel-contours — 非平行截面 HRBF 隱函數｜來源：醫學影像（非平行 CT 截面重建，Macêdo 2011）｜部分有效
- 原理：側面中線、正面外輪廓、±25° rim、BA 點當截面＋法向，殘差 HRBF（φ＝r³）加在模板有號距離上，模板頂點沿法向投到 Φ＝0。
- 數字：1.05／3.54、1.62、1.69／4.97；純 HRBF 中線 1.71 但固定點 2.04／4.59。
- 結論：跟 profile-network 同級；改善幾乎全來自中線＋具名點；face_slice 水平層加進去反而變差（那是模板形狀放大）。
- 重跑：`~/projects/facemethods_run.sh docker compose run --rm -T -e FM_CAM=ba fm python -X utf8 /fm/src/face_more_nonparallel-contours.py sweep --set test --tag final --opts "rings=0,lam_c=3e-2"`；`… hero --opt rings=0,lam_c=3e-2`。

**第 4 批：形態測量和解剖先驗（生物學、法醫、牙科）**——圖共用 `src/face_more_morpho_figs.py`

#### sliding-semilandmarks — 滑動半標點＋3D TPS｜來源：生物形態測量（Gunz 2005）｜部分有效
- 原理：眉弓、眼瞼緣、唇紅邊、下顎線、側面剖面等曲線等距放半標點，交替「解 3D TPS」與「半標點沿曲線滑動讓彎曲能量最小」，臉外圍淡出。
- 數字：1.20／3.40、1.84、1.59／4.46（不滑動 1.34／3.53、1.88、1.57／4.47）。
- 結論：滑動本身有用，中線和固定點中位數勝 krig；全域 TPS 外插讓 P90 變差。
- 重跑：`~/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8 /fm/src/face_more_sliding-semilandmarks.py gt --set test --opts slide=1,lam=0.3,fade1=50 --tag _test_ba`；`… hero --opts slide=1,lam=0.3,fade1=50`。

#### tissue-stiffness — 軟組織厚度當克利金「變形剛度」｜來源：法醫（軟組織厚度表）｜無效
- 原理：44 點族群平均軟組織厚度插值到網格，做成非穩態克利金核（變異數 ∝ SD²、變程隨厚度縮短）。
- 數字：1.23／3.22、2.08、1.64／3.98（均勻核 krig 1.27／3.14、2.08、1.58／4.00）。
- 結論：差 <0.1 mm，沒有實質改善；組織核留給 gp-posterior 換核用。
- 重跑：`~/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8 /fm/src/face_more_tissue-stiffness.py gt --set test --a 0.5 --b 0 --tag _test_ba`。

#### dental-arch — 牙弓形先驗（Braun β 函數）修口周｜來源：牙科｜無效
- 原理：口裂截面擬合 Braun β 弓（弓寬、弓深），再用口寬、嘴角、唇峰深度修正口周 ±15 mm 的水平截面（底面＝krig）。
- 數字：1.24／3.18、2.08、1.56／3.97；嘴角 1.43→1.38、口周 P90 2.79→2.73。
- 結論：調整組是變差的 → 判定雜訊，不放進主角流程。
- 重跑：`~/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8 /fm/src/face_more_dental-arch.py gt --set test --sp 3 --tag _test_ba`。

**第 5 批：統計同化（氣象、醫學統計形狀、大地測量）**——12-13 完成（驗收組、Lee 真相機／BA 相機、主角、NOTES 都有）。三種共用核心 `src/face_more_assim5.py`（迭代觀測空間高斯同化：ICT 中性臉＋4 台相機微調，觀測＝特徵點重投影＋每列剪影最外點，σ_sil 15 px、gate 20（Lee 40），10 輪重新線性化），**只差在先驗共變異數 P**。入口 `src/face_more_<key>.py`，網頁圖 `src/face_more_assim5_figs.py` → `img/<key>_proc.jpg`、`img/<key>_skin.jpg`；主角算圖 `fm/skin_a5/<key>__a__*.png`。資料 `fm/<key>/`（`eval_tune_ba_*.json` 調整組、`eval_test_ba_main.json` 驗收組正式、`lee_eval_{ba,true}.json`、`eval_summary.json`、`hero.npz`／`hero_extra.npz`／`hero_fit.json`、`logs/`）；`fm/<key>/dgx_out/` 是協調者較早拉回的舊快照，以資料夾本身的檔為準。核心正確性：核關掉時 t01 跟 ict3dmm 完全一樣。結果都是 ICT 拓樸，進遊戲要再做 harmonic-transfer。

#### ens-assim — 系集卡爾曼同化＋Gaspari-Cohn 局地化｜來源：氣象（EnKF 資料同化）｜部分有效
- 原理：ICT 身分係數抽 Ne 顆頭當系集，樣本共變異數 P_e 當背景誤差；Gaspari-Cohn 5 次緊支撐函數（半寬 c）做 Schur 積截掉遠距離假相關，同時讓共變異數變高秩（允許 PCA 外的局部變化）；Kalman 增益分析，10 輪迭代（IEKF 式）。相機部分先驗是解析對角，不抽樣。
- 參數（調整組 t01～t08）：c0 0.48／2.34、1.48、1.06／3.18；c30 0.89／4.07、2.19、1.65／4.38；c45 0.75／3.62；**c60（選用）0.65／3.52、1.89、1.33／3.67**；Ne 100／150／300 差 <0.1 mm。選 c60＝SURVEY2 建議範圍 30～60 mm 裡最好的；c0 等於抽樣版 PCA，只當參照。
- 正式數字（驗收組）：**0.86／2.61、1.33、1.43／3.28（RMS 4.76）**；不局地化 c0 0.62／2.21、1.52、1.34／3.37。Lee 真相機 c60 正面 1.70／6.55、RMS 7.77、中線 0.64；Lee BA c60 2.42／3.26、4.92、3.44／7.19（偏 −3.9 mm）。
- 結論：ICT 上勝中性模型、krig、點深度工具，但輸 ict3dmm／gp-posterior；**局地化越強越差**（ICT 頭的真共變異數就是全域 PCA，截掉長距離相關＝丟掉真資訊），Lee 真相機上也是 c60 比 c0 差。局地化換來的局部自由度大多被剪影雜訊用掉，臉中央沒有觀測的地方回到背景場。
- 失敗：c30（固定點 P90 4.1，太自由，剪影雜訊變形狀）；主角上 10 輪後每輪仍跳 ~4 mm（沒有完全收斂），阻尼（gp 試過 0.5）分數不變所以沒加。
- 主角：χ² 2118→315；沿法線位移 −19.8～+10.6 mm；後驗 σ 中位 2.36 mm（先驗 3.77）。
- 路徑：`fm/ens-assim/`（NOTES.txt）；網頁圖 `img/ens-assim_proc.jpg`（⑦ 鼻尖相關圖：局地化前後）、`img/ens-assim_skin.jpg`；DGX `~/projects/face-more/work/out/ens-assim/`（gt／lee 網格 npz 沒拉回）。
- 重跑（DGX，`cd ~/projects/face-more`，`R="$HOME/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8"`）：`$R /fm/src/face_more_ens-assim.py gt --set tune --iters 10 --grid "c0:cloc=0;c30:cloc=30;c45:cloc=45;c60:cloc=60;n300c45:ne=300,cloc=45;n100c45:ne=100,cloc=45"`；`$R /fm/src/face_more_ens-assim.py gt --set test --iters 10 --grid "main:cloc=60;c0:cloc=0"`；Lee：`for c in ba true; do ~/projects/facemethods_run.sh docker compose run --rm -T -e FM_CAM=$c fm python -X utf8 /fm/src/face_more_ens-assim.py lee --iters 10 --gate 40 --grid "c0:cloc=0;c30:cloc=30;c45:cloc=45;c60:cloc=60"; done`；主角 `$R /fm/src/face_more_ens-assim.py hero --iters 10 --cloc 60`。

#### gp-posterior — 高斯過程形狀模型後驗（GPMM，Lüthi 2017）｜來源：醫學統計形狀模型；大地測量的最小平方配置｜有效
- 原理：每個模板頂點的 3D 位移 δ(x) ~ GP(0, k)，k＝ICT 100 個身分模態的 PCA 共變異數（低秩）＋σ²·exp(−|x−x′|²/ℓ²)·I₃（PCA 外的局部差異）。觀測同上，用 Woodbury／觀測空間形式解析條件化（只解 m×m，m≈1000～1400），得到後驗平均（臉）和每頂點後驗 σ。
- 參數（調整組）：pca（只有 PCA）0.47／2.52、1.34、0.93／2.80；s05l30 0.53／2.49、1.37、0.99／2.84；s1l20 0.66／2.44、1.46、1.07／2.96；**s1l40（選用）0.54／2.43、1.40、1.02／2.89**；s2l40 0.60／2.45、1.49、1.13／3.12；s1l40＋阻尼 0.5 幾乎一樣。選 s1l40＝事先合理、ICT 上幾乎不吃虧；Lee 只當外部測試，不拿來選參數。
- 正式數字（驗收組）：**0.60／2.55、1.49、1.21／3.00（RMS 4.36）**；只用 PCA 0.54／2.45、1.41、1.21／2.96；ict3dmm 0.55／2.5、1.4、1.2／3.0。
- **Lee 真相機：正面 1.23／5.82、整臉 RMS 4.73、中線 0.64**（ict3dmm 1.14／5.32、RMS 7.67；只用 PCA 5.27；中性模型 4.48／8.15、7.55）——核把 PCA 外的局部差異補上，RMS 明顯降。Lee BA：2.35／3.33、5.72、2.71／8.35（偏 −3.6 mm），正面中位勝模型和 ict3dmm、P90 沒贏。
- 結論：ICT 上跟 ict3dmm 同級（加核略差是預期：答案就在 PCA 空間），**在不在先驗空間的 Lee 頭上明顯勝 ict3dmm**；附帶不確定度（主角後驗 σ 中位 1.65 mm，先驗 4.02）。主角流程候選：gp-posterior → harmonic-transfer 轉 MPFB。
- 失敗：s1l20、s2l40（局部核太自由，把剪影雜訊當形狀，正面 RMS 變大）；只用核不用 PCA（t01：1.32／2.67、中線 4.1、面 2.05／5.07，遠比 PCA 差）；加核後 IEKF 每輪在 ~1 mm 內來回跳，阻尼 0.5 沒改善。
- 主角：χ² 2118→328；沿法線位移 −39.5～+10 mm（大的負值在後腦／脖子：族群變異大、照片沒約束），臉部在 ±10 mm 內；相機微調轉 7～8°（最後 gauge 對齊回主角座標）。
- 路徑：`fm/gp-posterior/`（NOTES.txt；`logs/run_scripts.sh` 有全部指令）；網頁圖 `img/gp-posterior_proc.jpg`（④ 後驗 σ 圖）、`img/gp-posterior_skin.jpg`；DGX `~/projects/face-more/work/out/gp-posterior/`。
- 重跑（同上 `$R`）：`$R /fm/src/face_more_gp-posterior.py gt --set tune --iters 10 --grid "pca:sk=0;s05l30:sk=0.5,ell=30;s1l20:sk=1,ell=20;s1l40:sk=1,ell=40;s2l40:sk=2,ell=40;s1l40d:sk=1,ell=40,damp=0.5"`；`$R /fm/src/face_more_gp-posterior.py gt --set test --iters 10 --grid "main:sk=1,ell=40;pca:sk=0"`；Lee：`for c in ba true; do ~/projects/facemethods_run.sh docker compose run --rm -T -e FM_CAM=$c fm python -X utf8 /fm/src/face_more_gp-posterior.py lee --iters 10 --gate 40 --grid "pca:sk=0;s05l30:sk=0.5,ell=30;s1l20:sk=1,ell=20;s1l40:sk=1,ell=40;s2l40:sk=2,ell=40"; done`；主角 `$R /fm/src/face_more_gp-posterior.py hero --iters 10 --sk 1 --ell 40`。膚色算圖、網頁圖指令見 `fm/gp-posterior/NOTES.txt` 第八節。

#### sh-geoid — 頭半徑殘差球諧展開＋Kaula 先驗｜來源：大地測量（重力場／大地水準面模型）｜無效
- 原理：以頭中心為原點，只展開半徑殘差 δr(θ,φ)＝r − r_模板＝Σ c_lm Y_lm（鼻子、耳朵兩層一起移，不出錯）；係數先驗 c_lm ~ N(0, σ_l²/(2l+1))，σ_l² 用 ICT 族群的階方差擬合冪次律（L24：D_l ≈ 110.6·l^−1.33 mm²，族群半徑位移重現 94.7%）；觀測同上，在係數空間做最小平方配置。
- 參數（調整組）：L16 1.06／3.78、3.15、2.02／5.37；**L24（選用）1.18／3.61、3.11、1.99／5.32**；L32 1.20／3.73、3.04、2.00／5.32；先驗 ×2、×0.5 差 <0.15 mm。
- 正式數字（驗收組）：**1.05／4.43、2.39、1.94／4.35（RMS 6.11）**；L32 0.93／4.35、2.42、1.94／4.36。Lee 真相機 L24 正面 3.03／6.03、RMS 7.77、中線 1.39；Lee BA 2.64／4.15、3.72、3.78／7.46。
- 結論：三種裡最差，只贏中性模型，輸 krig、點深度工具、ict3dmm。原因：①各向同性、係數獨立的 Kaula 先驗沒有「人臉形狀相關」，剪影量到臉頰外緣不會帶動沒量到的眼窩、嘴角；②只能沿半徑移，眼距、嘴寬這種切向差異表示不了；③低階被剪影拉動整片、高階被先驗壓住。地球重力場大致各向同性，人臉變異集中在特定區域，不符合假設。L 和先驗倍數都試過（差 <0.15 mm），確認不是參數問題；要改進就得用 ICT 的非對角係數共變異數，等於回到 PCA。好處：全頭一致、主角結果最平滑（−16.8～+6.8 mm）。
- 主角：χ² 2118→851（三種裡最高：自由度不夠貼剪影）；後驗 σ 中位 2.18 mm（先驗 4.90）。
- 路徑：`fm/sh-geoid/`（NOTES.txt）；網頁圖 `img/sh-geoid_proc.jpg`、`img/sh-geoid_skin.jpg`；DGX `~/projects/face-more/work/out/sh-geoid/`。
- 重跑（同上 `$R`）：`$R /fm/src/face_more_sh-geoid.py gt --set tune --iters 10 --grid "L16:L=16;L24:L=24;L32:L=32;L24k2:L=24,kscale=2;L24k05:L=24,kscale=0.5"`；`$R /fm/src/face_more_sh-geoid.py gt --set test --iters 10 --grid "main:L=24;L32:L=32"`；Lee：`for c in ba true; do ~/projects/facemethods_run.sh docker compose run --rm -T -e FM_CAM=$c fm python -X utf8 /fm/src/face_more_sh-geoid.py lee --iters 10 --gate 40 --grid "L16:L=16;L24:L=24;L32:L=32;L24k2:L=24,kscale=2"; done`；主角 `$R /fm/src/face_more_sh-geoid.py hero --iters 10 --L 24`。

**第 6 批：光度、大面（雕塑、光學）**

#### asaro-planes — Asaro 頭像大面｜來源：雕塑（Asaro 頭像大面分割）｜無效
- 原理：約 30 個大面（額、眉弓、顴、頰、鼻背…），每一面在 3 張照片的平均亮度＋hillshade 擬合的 2 階球諧光照解出每面法線，差值轉低頻梯度修正，Poisson 積分。
- 數字：大面方向跟真值相關只 0.32；從中性模板 1.53／3.93、4.17、1.95／6.48；疊在 krig 上 1.35／3.49、2.12、1.55／3.83。
- 結論：量不到大面方向，正負互抵，不建議。
- 重跑：`cd ~/projects/face-more && ~/projects/facemethods_run.sh docker compose run --rm -T -e FM_CAM=ba fm python -u -X utf8 /fm/src/face_more_asaro-planes.py gt --heads v01,v02,v03,v04 --rho 0.5 [--base krig] --tag test_m00`。

#### terminator-line — 明暗分界線（n·l＝0）｜來源：光學／天文（晨昏線）｜無效（前提不成立，照規定停止）
- 原理：亮暗轉換中點的線上 n·l＝0 當約束。規定先在 GT 上確認「分界線」成立，不成立就停。
- 數字：Workbench 棚燈下平滑球諧光照已解釋 99%，加分界線只多 0.1%，每顆頭找到的燈方向都不一樣 → **沒有重建**。
- 重跑 check：`cd ~/projects/face-more && ~/projects/facemethods_run.sh docker compose run --rm -T -e FM_CAM=true fm python -u -X utf8 /fm/src/face_more_terminator-line.py check --heads t01,t02,t03,t04 --ndir 400`。

**第 7 批：融合和聯合平差（海測、大地測量、機器人）**

#### cube-fusion — CUBE 多假設測深融合＋dem-fusion＋TSDF＋相關誤差 GLS｜來源：海測（CUBE）、大地測量（GLS）｜有效（目前最好）
- 原理：8 種已做方法（ict3dmm、krig、featcurve、face_slice、profile-network、human-variation、breakline-tin、hillshade）在同一套 BA 相機下重跑，逐頂點融合；調整組算各方法分區 σ。
- 數字：CUBE／dem（σ 加權）0.85／2.84、1.50、1.24／3.18（只跟 ict3dmm 打平）；**相關誤差 GLS：0.76／2.19、1.36、1.11／2.85、正面 RMS 4.09**；正面深度格版中線 2.02；TSDF 3D 版中線 3.47（口裂、鼻底抹平）；再加 rim-poisson、sliding-semilandmarks 後 dem／CUBE 追上 GLS 但沒更好。Lee 上全部輸模型（相機基準 −4.4 mm）。
- 結論：各方法共用相機和剪影 → 誤差一起錯，只有考慮誤差相關的 GLS 真的變好。
- 路徑：`src/face_more_cube-fusion.py`、`_fig.py`；`fm/cube-fusion/`（numbers.json、src_summary.json＝各來源同一套重跑的成績、vfuse_*.json、hero_vgls.npz）。DGX 上 `out/cube-fusion/src/*.npz`（約 140 MB，各來源逐頭重跑結果）沒有複製回來，可用 collect 指令重產。
- 重跑：`cd ~/projects/face-more && ~/projects/facemethods_run.sh docker compose run --rm -T -e FM_CAM=ba fm python -X utf8 /fm/src/face_more_cube-fusion.py collect --procs 6`（之後的融合、hero 子指令見 NOTES 第 85～91 行）。

#### vce-joint — 方差分量估計（Helmert／Förstner VCE）聯合平差｜來源：大地測量｜部分有效（Lee 最穩）
- 原理：未知數＝ICT 身分＋臉部 Laplacian 模態；觀測 9 組（各張標點、剪影、剖面、先驗），每組 σ 用 VCE 反覆估。
- 數字：1.07／2.65、1.82、1.76／4.35（人工權重 0.79／3.49、1.54、1.27／3.46）；Lee 正面 RMS 4.89（模型 7.37、固定權重 9.37）。
- 結論：VCE 把剪影 σ 估成 0.2～0.4 px、把相機誤差當成臉形，ICT 上輸人工權重；但 Lee 上最穩。各組 σ 顯示**側面標點和正面剪影最不可信**。只用 Laplacian、不靠 ICT 的版本兩邊都不行。
- 重跑：`cd ~/projects/face-more && ~/projects/facemethods_run.sh docker compose run --rm -T -e FM_CAM=ba fm python -X utf8 /fm/src/face_more_vce-joint.py gt --set test --procs 4 --save 1 --opts vce=1,sig_sil=15,sig_pri=1,pexp=2,ictb=2`。

**第 8 批：拓樸轉移和相機基準（數學、大地測量）**——圖共用 `src/face_more_b8_figs.py`

#### harmonic-transfer — 調和映射拓樸轉移（ICT→MPFB）｜來源：數學（圓盤參數化、平均值座標）｜有效（工具）
- 原理：ICT 結果和 MPFB 頭的臉各切成圓盤（眼、嘴開口補成洞邊界），平均值座標調和映射＋18 個同名點 2D TPS 對齊參數域，MPFB 頂點在 ICT 結果上取樣。
- 數字：轉成 MPFB 後 0.69／2.87、1.45、1.30／3.35；轉換損失（json）固定點 +0.14／+0.41、中線 +0.06、正面 +0.07／+0.37；直接投影最近點的中線損失 +5.1 mm。
- 結論：ICT 拓樸的結果（ict3dmm、ens-assim、gp-posterior、sh-geoid）可以用它轉成遊戲網格；中位數、中線損失 <0.3 mm 達標，P90 略超。但主角版眼瞼緣、鼻孔、上唇約 9% 小三角形翻面（兩邊開口形狀不同），進遊戲前要再修；眼球、牙齒要另外對位。
- 重跑：`cd ~/projects/face-more && ~/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8 /fm/src/face_more_harmonic-transfer.py gt --heads v01,v02,v03,v04 --tag test`。

#### inner-datum — 自由網平差＋內約束基準＋Helmert 轉換｜來源：大地測量｜無效（基準不是瓶頸）
- 原理：點深度工具的 BA 改成自由網（不固定到模型點，加 7 個內約束），平差後用 gauge 點 Helmert 轉到模型座標。
- 數字：krig 用新相機 1.25／3.14、1.98、1.55／3.94；ict3dmm 0.50／2.40、1.39、1.19／2.90（持平略好）；Lee 偏差 −5.3→−5.0（沒消失）。
- 結論：Lee 偏差來自**相機姿態差 7～11°**（側面 yaw 少 9.5°；換基準、拿掉所有先驗都還在：7.6 px 標點雜訊＋Lee 跟模型差很多時，弱透視 BA 的姿態本身定不準）和 **Lee 測試頭中線具名點不在表面**（`face_more_lee.py` prep 用 `G.mesh_profile` 取的 Y 值錯：pg +22.0、sl +10.0、li +6.2、ls +4.0 mm，是 bug，還沒修；本程式 `lee_case_fixed()`／`--set leefix` 有不改共用程式的繞過修法，修正後 ict Lee 1.30／3.00、4.51、2.93／6.95）。其他方法照用 FM_CAM=ba；新相機可用 `FM_CAM=inner`＋`patch_gt()` 選用。
- 重跑：`cd ~/projects/face-more && ~/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8 /fm/src/face_more_inner-datum.py gt --set test --tag test`。

### 5.5 CANDIDATES 裡沒做的工具類
radial-dem（表示法，被 sh-geoid 用到）、drainage-check（水文校正抓錯）、dem-fusion（已併入 cube-fusion 當比較基準）、ortho-uv（正射→UV 貼圖）、layer-tint-qc（分層設色誤差檢查）、dp-generalize（Douglas-Peucker 泛化）、photometric-stereo（不可行：AI 照片沒有多光源）。不選的其他 28 項見 `fm/SURVEY2.md` 第 3 節（例：最小曲面先驗錯、虹膜定尺度因 GT 無虹膜驗證不了、MVS 需要一致紋理）。

---

## 6. 怪物／場景（bench）

使用者（12-12 晚上）：「實驗後去找場景的建模以及怪物的建模也都做一次類似的做法 來讓建模變得更完善」。做法：把臉部「多種方法、同一套標準量分數比較」用在全部怪物＋全部場景；結果先不換進遊戲，做完放網頁給使用者挑。agent 共同規則：`docs/experiments/scratch_backup/model_brief.txt`。

### 6.1 評分基準（`assets/models/bench/`，評分版本 bench-1）
- **怪物／人物**：概念圖照框裁切、BiRefNet 去背（只做一次，存 `ref/`）；參考視角在 yaw ±70°×仰角 −10～30° 搜剪影 IoU 最大（存 `views.json`，之後不改）；Blender 4.3.2 Cycles CPU 512²、128 取樣、Standard、燈跟相機；算圖剪影對概念圖剪影做相似對齊。
  - 總分＝100×（0.30 剪影 IoU＋0.20 邊界（1−P90/20%）＋0.15 比例（1−誤差/0.3）＋0.25 顏色（主色 ΔE、色塊 ΔE、直方圖交集平均）＋0.10 細節比）。
- **場景**：概念圖用 Depth Anything V2 算視差（只用在評分參考，不是建模）；相機從玩家視角出發搜尋讓深度分層最像；768×432、96 取樣；總分＝100×（0.25 遠中近景 mIoU＋0.15 深度順序 ρ＋0.20 結構（梯度方向）＋0.30 顏色＋0.10 細節）。商店街 5 個視角固定用建模時的預覽相機（借用的概念圖）。
- **解讀**：只比同一個 id；方法之間總分差 <1 當作沒差、≥3 才算明顯；重複性驗證 6 個模型重跑差 +0.00。
- **基準平均**：遊戲怪物 15 個 55.2、劇情黑魂版怪物 15 個 63.5、劇情人物 9 個 71.5、劇情場景 9 個 63.1、商店街 5 個 47.1、遊戲森林 forest2 52.7。最差：fairy 40.8、crow 45.8、mimic 48.6、street-cottage 28.6、ss-scene-forest 39.2。全部分數：`assets/models/bench/BASELINE.md`。
- 一行用法：`bash assets/models/bench/dgx.sh score <id,...> --glb <新模型> --tag <方法名>`；比較 `bash assets/models/bench/dgx.sh run compare baseline <方法名>`；**一律在 DGX 跑分**（本機 Blender 4.2 結果有細微差）。
- 共同規則（`docs/experiments/scratch_backup/model_brief.txt`）：不掛 AI 模型做重建；骨架、動畫、材質名、物件名、原點保留，三角形數 ≤ 原本 1.5 倍；新模型 `methods/<key>/<id>.glb`、程式 `methods/<key>/src/`、說明 `methods/<key>/NOTES.md`；網頁圖 `mimg/<key>_<id>.jpg`（概念圖｜原模型｜新模型）、`mimg/<key>_proc.jpg`；每個模型另外從 2 個非參考角度看有沒有破面（防過擬合），不合格就退回原模型。
- 這 30 隻怪物都**沒有骨架蒙皮也沒有動畫軌**（遊戲 `fx3d/glbmon.js` 用節點名轉部位），所以「只改頂點、節點 TRS 不動」就等於骨架／動畫保留。

### 6.2 方法（6 種，全部完成）

除了特別寫的，路徑都在 `assets/models/bench/methods/<key>/`（簡寫 `M/`）；分數 `assets/models/bench/results/<tag>/`（SCORES.md、entries、img、raw）；網頁圖 `mimg/<key>_<id>.jpg`、`mimg/<key>_proc.jpg`。重跑指令都在專案根目錄、Git Bash。平均是「該方法有分數的模型」的 Δ總分（新 − 基準）。

#### sil-deform — 剪影驅動變形（怪物 30 隻）｜有效（平均 +6.1）
- **原理**：在 bench 參考視角下，模型剪影 vs 概念圖剪影 → 每個邊界點沿法線找概念圖邊界（搜尋上限 12% 物體高，找不到就不拉，不硬長出缺的部位），反方向再補一組 → 高斯平滑 → 帶錨點的 TPS 2D 位移場（內部離邊界 >10% 的錨點位移 0）→ 套到所有頂點的螢幕座標，用原相機深度反投影回 3D。視線方向用「局部比例推估」：k＝√det J（截 0.85～1.20），某部位畫面上變寬 k 倍、厚度也跟著 k 倍。反覆最多 5 輪。只改 POSITION／NORMAL（`src/gltfio.py` 直接改二進位），拓樸、UV、材質、節點 TRS、頂點色、三角形數一個位元組都不動。
- **對應臉部**：rim-poisson（剪影 rim 點位移→平滑場→保留模板拓樸）＋featcurve-rubbersheet（TPS 橡皮布擴散）；跟臉部一樣只用剪影、不用明暗。
- **參數**：iters 5、search 0.12、step（單步上限）0.04、cap（累積上限）0.10 物體高、smooth_px 6、tps_smooth 3000、錨點 0.10／40、單步／累積 det J 下限 0.55／0.30、depth ratio 0.85～1.20；不合格時保守參數 cap 0.05、step 0.03、iters 3、累積 det ≥0.5。把關（`src/guard.py`）：翻面 ≤0.5%、翻面面積 ≤0.1%、邊長伸長 ≤4 倍、縮短 ≥0.25、外框任一軸變化 ≤20%、3D det ≥0.2。
- **分數**（tag `sil-deform`）：30 隻平均 **+6.07**（遊戲版 +4.87、劇情版 +7.27）；採用的 26 隻平均 +7.01；≥3 分的 21 隻。進步全部來自剪影 IoU、邊界 P90、比例誤差；顏色持平；細節比有幾隻下降（fairy 0.51→0.21）。
- **進步最多**：ss-golem +12.8（IoU 0.700→0.886）、ss-mimic +11.3、ss-slime +10.8（其次 ss-crow +10.7、eboss +10.5、ss-boss +10.5）。**退步最多**：只有 fairy −0.4（<1＝沒差）。
- **退回 4 隻（分數＝基準）**：golem（第一版 +11.8，但側面看腿被拉長、石塊拉扯，翻面 1.41%、邊伸長 6 倍、高 +17%；保守參數仍翻面 0.83%）、ss-knight（第一版 +8.5，劍刃幾乎正對視線方向而翻面，保守版仍可見）、ss-mole（第一版 +6.1，水平底座地台翻面 0.19%，保守版 0.17%）、ss-skeleton（第一版 +12.8，盾牌被壓扁、肋骨翻面，保守版過了自動條件但看圖盾牌仍變形 → 人工退回）。另外 bat、ss-bat、ss-jiangshi 改用保守參數（翅膜翻面；殭屍袍下擺鼓成花瓶）。退回主因：**細薄平面幾乎正對視線方向時一點點螢幕位移就翻面**。
- **失敗的嘗試**：TPS 平滑 2（場太皺，步長被縮到 0.17～0.34，bat IoU 只到 0.596；30→0.628、300→0.652、3000→0.691）；只限單步 det 不限累積（bat 累積 det 0.18、翻面 0.55%）；累積 det ≥0.45 太嚴（2 輪就停）；第一輪 4 隻（bat、crow、slime、ss-bat）用到被別人 `dgx.sh push` 蓋回的舊檔 → 加 `src/verify.py`（重投影誤差 >2 px 就報不符），已重做，`_work/score_pass1/` 那 4 隻分數無效。
- **限制／建議**：只看一個視角，視線方向只能比例推估；概念圖姿勢不同（crow 翅膀張開、fairy）只能小幅改善。建議當「最後一步修輪廓」，薄片（劍、盾、地台）先標成剛體再跑。
- **路徑**：`M/<id>.glb`（30 個，退回的＝原模型原樣打包）、`M/src/`（`sil_deform.py`、`gltfio.py`、`guard.py`、`verify.py`、`preview.py`、`make_site.py`、`score.sh`、`dgx/` compose）、`M/_work/`（`deform_report.json`、`deform_log.txt`、`guard_log.txt`、`views/<id>.jpg` 其他角度檢查圖、`<id>_2d.npz`、`score_pass1/`、`table.md`）；DGX `~/projects/sword-bench-methods/sil-deform/`。
- **重跑**：`bash assets/models/bench/dgx.sh push`；`scp M/src/dgx/* dgx:projects/sword-bench-methods/sil-deform/`；DGX 上 `~/projects/facemethods_run.sh docker compose run --rm -T deform sh -c 'python3 .../sil_deform.py monsters && python3 .../guard.py --force-redo ss-knight,ss-jiangshi && python3 .../guard.py --force-revert ss-knight,ss-skeleton && python3 .../preview.py monsters'`；馬上 tar 拉回、`python M/src/verify.py`；`bash M/src/score.sh`（完整指令見 NOTES「重跑指令」）。

#### part-axes — 部位比例差異軸（怪物 30 隻）｜有效（平均 +3.8，沒有退回）
- **原理**：依 glTF 節點名把怪物拆成部位群，每個物種定 5～11 個**有名字的比例軸**（腿長、翼展、頭大小、軀幹高、尾長、刺長、上窄下寬…），軸的操作有 S 縮放（以接點為中心，相連部位跟著接點平移）、M 移動、SP 左右張開、T 漸變。軸值 u∈[−1,1] 用座標下降（步長 0.5→0.25→0.125）搜尋，目標＝幾何分（bench 的剪影 IoU＋邊界 P90＋比例誤差，滿分 65，公式同 bench）− λ·Σu²。快速評分用自寫三角形投影剪影（跟 DGX baseline 幾何分差 ≤0.7）；最後一律用 bench 完整對齊重算，沒進步 0.3 分就把軸值縮成 1/2、1/4、0（退讓）。只改 POSITION／NORMAL，節點、材質、名字、三角形數逐字相同（自動檢查）。
- **對應臉部**：human-variation（人與人差異軸：有名字的軸＋範圍，用量測誤差解軸值）；也借用剪影驅動的想法。跟橡皮布不同，只在少數有語意的軸上動，不會破面，也容易用人話說明。
- **參數**：λ＝1.5 分（`PA_LAMBDA`）；接受門檻 +0.02 分；範圍 縮放 ×0.8～×1.25（細長部位 ×0.7～×1.5）、移動 ±6% 身高、張開 ±4～5%、漸變 ±30%（`src/specs.py`）；每隻 52～134 次評估、15～100 秒。
- **分數**（tag `part-axes`）：30 隻平均 **+3.78**（遊戲版 +3.68、劇情版 +3.88），全部 ≥0，18 隻 ≥3 分。進步幾乎全部來自剪影三項；顏色、細節大致不變。
- **進步最多**：ss-bat +10.1、bat +8.1、eboss +7.2。**進步最少**：knight +0.1、ss-icehog +0.5、boss +0.6（比例本來就對，差在姿勢或顏色）。**沒有任何一隻退步。**
- **退回**：沒有最終退回的。knight 第 1 次被退讓機制退回原模型，第 2 次用 `PA_FULL=1` 重搜只 +0.1，等於維持原模型。其他角度檢查（`check/sheet*.jpg`）沒有破面、扭曲、新穿插；包圍盒每軸 0.79～1.22 倍。
- **常見結論方向**：遊戲版人形（skeleton、mirror、jiangshi）軀幹偏長（−11～−15%）；刺蝟、鼴鼠身體偏高。**碰到或接近範圍上限的軸要看圖決定**：ss-mole 前爪 +25%、bat／fairy／ss-fairy 翼 +22%、lizard 頭 +22%、ss-mole 身體高 −20%、eboss 環繞晶石半徑 −20%、ss-bat 翼展 −18%（可能一部分在補視角／姿勢差，例如 ss-bat 概念圖翅膀半收）。每隻解出的軸值人話版見 NOTES 第 5 節、`search/<id>.json`。
- **失敗的嘗試**：快速對齊（爬山）高估 → knight 第 1 輪完整對齊後反而變差（31.9→31.0，剪影 IoU 曲面多峰）→ 加退讓、用 `PA_FULL=1`；相連部位用「重心位移」跟著走（bat 翅膀被推出去）→ 改用接點位移；只在剪影內部的軸（slime 眼睛、嘴巴，fairy 尖耳）完全不動，差異軸法只能修看得到輪廓的比例；Blender 檢查圖相對路徑存到 `C:\check\`（已搬回）。
- **小副作用**：部位放大但樞紐沒動，遊戲轉動部位時轉軸會偏離幾何中心一點（例 lizard 頭 +22%），真要接進遊戲可以連樞紐一起搬；解出的倍率也能直接乘回 `assets/models/src_monsters/build_*.py` 的尺寸參數。
- **路徑**：`M/<id>.glb`（30 個）、`M/src/`（`gltf_io.py`、`pa_core.py`、`specs.py`、`search.py`、`validate.py`、`check_views.py`、`check_sheet.py`、`make_imgs.py`、`make_proc.py`、`table.py`）、`M/search/<id>.json`、`M/search_log_*.txt`、`M/check/`、`M/dgx_score_log.txt`、`compare.txt`；ss-skeleton 原模型重打 `results/part-axes-refcheck/`（54.6＝基準，比較有效）。
- **重跑**：`cd M/src; python validate.py; python <scratchpad>/local_run.py python -u search.py slime,boss,bat`（`PA_FULL=1` 給 knight）；DGX 打分只 scp 自己的 GLB、先比 md5，再 `bash assets/models/bench/dgx.sh run run monsters --model-dir assets/models/bench/methods/part-axes --tag part-axes --jobs 4`、tar 拉回、`dgx.sh run compare baseline part-axes`（完整見 NOTES 第 11 節）。

#### color-krig — 概念圖色塊轉移（怪物 30 隻）｜部分有效（26 隻平均 +1.61，只改顏色）
- **原理**：參考視角下把三角形自己光柵化成 id 緩衝，用 bench 同一個 `concept_ref()`／`align()` 把概念圖（模糊 2 px）對到算圖；每個可見三角形＝一個「測站」，值＝Lab(概念圖) − Lab(目前算圖)（已含燈光和貼圖）。每個部位（節點＋材質）：穩健剔除（2.5×MAD）→ 加權一次趨勢面（嶺回歸、斜率截 ±0.5，往同材質平均收縮）→ 殘差用**測地距離**簡單克利金（高斯共變異、ρ＝0.15×對角線、塊金 0.6）→ 信心 exp(−d/0.30 對角線)，遠離測站回到原色。寫回**既有的 COLOR_0 頂點色**（保留每面 L* 色差，低多邊形風格不被壓扁）；幾何、材質、節點、貼圖全部不動，遊戲讀法不變、**不會多出著色器變體**（`src/verify.py`：26 個都是「只有頂點色改變」）。
- **對應臉部**：krig（測站＋趨勢面＋殘差克利金，遠離測站回到先驗）；只轉大色塊、不抄筆觸、不從明暗推形狀（臉部結論）。
- **參數**（最終版）：`mode=lab`、`blur=2.0`、`min_px=2`、`rho=0.15`、`nugget=0.6`、`lam=0.30`、`lam_mat=0.20`、`slope_max=0.5`、`ridge=4.0`、`trim=2.5`、`clampL=35`、`clampab=15`、`gain_max=6`、`keep_contrast=True`（上限 2.5）、`krige=True`、`shrink=40`。不處理：遊戲版 slime、boss（遊戲程式上色）、發光零件（`extras.glow`、emissive）、遊戲自己換色的材質名（`SKIP_RE`）；ss-slime 幾乎全是果凍，等於沒變。
- **分數**（tag `color-krig`）：有輸出的 26 隻平均 **+1.61**（30 隻全算、不處理和退回當 0 是 +1.39）；剪影、邊界、比例完全不變；顏色分項 26 隻全部持平或進步（平均 +0.060）；細節分項有升有降。≥3 分的 7 隻。
- **進步最多**：ss-knight +4.7、ss-mirror +4.4、ss-bat +4.2（原本整體太暗、色塊位置不對的劇情版）。**退步最多**：ss-crow −2.0、skeleton −0.6、crow −0.1，全部是細節分項掉（概念圖筆觸多，顏色往概念圖靠後部位間明暗差被拉近）。
- **退回 2 隻**：golem（做出來 59.3，但核心附近幾塊石頭整塊變淺青色，背面、側面像色斑）、ss-golem（做出來 72.8，右拳整塊變粉紅）。推測原因：倍率每個通道分開截在 1/6～6，很暗的頂點變亮時某一通道先撞上限 → 色相跑掉；下一步可改「三通道等比例截」。退回的檔留在 `M/work/reverted/`。
- **失敗的嘗試**：`color-krig-it1`（線性 RGB 乘法增益，+0.93，暗部把面與面的 L* 差壓扁，crow 細節比 0.50→0.23）；`-lab1`（Lab 加法，+1.60）；`-lab2`（＋保留每面色差，+1.66）；`-lab3`（不做殘差克利金，只有趨勢面，+1.12，ss-bat −3.9 → 克利金有用）；`-lab4`＝最終版（＋往材質收縮、Δa*b* 上限 25→15，分數同 lab2 但部位顏色比較不會跑掉）。另外 `--model-dir` 撞名（ss-bat 拿到 bat.glb）、ss-skeleton 的 ref 壞掉期間的 it1 可能用到壞圖（最終版是修好後重算）、自己用 `dgx.sh push` 整包推過（之後只用 tar 傳自己的資料夾，最終打分前比對 md5 一致）。
- **路徑**：`M/<id>.glb`（26 個；golem、ss-golem 退回所以沒有）、`M/src/`（`color_krig.py`、`run_batch.py`、`krig_dgx.sh`、`offview.py`、`offview_dgx.sh`、`offcheck.py`、`verify.py`、`cmp.py`、`make_imgs.py`）、`M/work/`（`cmp_*.md`、`score_*.log`、`<版本>/debug/<id>.json`、`lab4/debug/<id>_maps.npz`、`reverted/`、`off/final/` 其他角度檢查）；中間版分數 `results/color-krig-it1`、`-lab1`～`-lab4`。
- **重跑**：`bash M/src/krig_dgx.sh orig baseline final color-krig-rerun --mode lab --set shrink=40 --set clampab=15`；放到正式位置並刪掉 golem、ss-golem；`python -X utf8 M/src/verify.py`；tar 傳自己的檔、`dgx.sh run run <26 個 id> --model-dir M --tag color-krig --jobs 4`；`python -X utf8 M/src/cmp.py baseline color-krig`（完整見 NOTES）。
- **接進遊戲時**：遊戲版只換 GLB 的頂點色資料，程式不用改；劇情版建議只換 `<名>_tex.bin`（輸出的 .glb 把共用貼圖內嵌了，每隻 3～8 MB）。

#### breakline-detail — 斷線細節雕刻（怪物 30 隻）｜無效（平均 +0.21，在 1 分雜訊內；NOTES 自評「有效但效果很小」）
- **原理**：概念圖剪影內的強邊緣（Canny 8／20 L*，扣掉算圖已有邊緣的地方）追成折線，中心比兩側亮＝凸稜、其他＝刻溝；用 bench 參考相機逐點射線投到模型表面，左右鏡射一份（避免只刻看得到的那面）；每段斷線依附近邊長：切三道平行切線、中線壓下 1.0 w／推出 0.8 w（粗網格），或只切中線，或細網格不加點只吸附原頂點；溝底頂點色 ×0.55、稜 ×1.4，平面著色。三角形預估超過 1.45 倍就停。硬邊先標銳邊再焊接（避免 T 形接點）。`src/verify_glb.py` 30 隻全部通過（節點、材質、屬性、三角形 ≤1.5 倍、包圍盒 ≤2%）。
- **對應臉部**：breakline-tin（斷裂線強制成三角形邊、內插不跨線）；地形的溝谷線／山脊線。
- **參數**：Canny 8／20、內縮 7 px、已有邊緣排除 2 px、最短線 10 px、目標細節比 0.95、gain 3、w＝1.2% 對角線、溝深 1.0 w／稜高 0.8 w、溝底 ×0.55、3D 簡化 1.0 w、吸附門檻 1.5 w、折痕模式關、三角形上限 1.45、鏡射開。
- **分數**：最終版 tag **`breakline-detail-final`**（退回的是原模型轉存，分數＝基準）平均 **+0.21**；未退回的原始結果 tag `breakline-detail` 平均 +0.20；細節比平均 0.382→0.398。最終保留 18 隻、退回 12 隻；只有 ss-fairy 一隻 ≥1 分。
- **進步最多**（最終）：ss-fairy +2.55（細節比 0.48→0.70）、mole +0.72、ss-lizard +0.52。**退步最多**（未退回前）：lizard −0.73、skeleton −0.65（邊界 P90 變差：剪影邊上的刻線改了輪廓小凹凸）、ss-slime −0.21；退回後沒有任何一隻低於基準。
- **退回 12 隻**：lizard（−0.73）、skeleton（−0.65）、ss-slime（−0.21，半透明果凍看不到刻線）、bat（−0.17，模型太暗）、ss-mirror（−0.12）、slime（−0.05，200 三角形只夠刻 3 段）、ss-crow／ss-jiangshi／ss-icehog／fairy／mirror（總分微升但細節比沒升，不符合「細節比和總分都變好」）、mimic（+1.03 但概念圖是張嘴掀蓋、模型蓋子闔上，斷線投到蓋頂變一團皺摺 → 看圖退回）。boss 細節比已 1.44，不用刻。
- **為什麼沒效**：①三角形上限是瓶頸，每段斷線要 25～30 個三角形，多數模型只做完 10～40% 的段（golem 26/198、mimic 22/381）；②bench 細節門檻高（模糊後 Sobel >6），刻出的明暗差中位只有 1～2，bench 燈光柔和；③概念圖姿勢不同時線投錯地方；④劇情版細網格吸附模式溝很淺。跟臉部結論一致：明暗／紋理細節很難從畫轉成幾何，建議改做成貼圖／法線貼圖。
- **失敗的嘗試**（`results/bld-*`）：bld-test（溝太淺、線太少）；t2（不焊接 → T 形接點、非流形邊 0→454，真的破面，已修）；t3（焊接＋溝深 1.0 w＋頂點色）；t4a／t4b（3D 簡化、溝更寬，t4b 稍好）；t5 折痕模式（golem 59.5 最好但 slime −2.3：大面頂點被壓下整片傾斜、變暗）；t6 加強對比（knight 比例誤差變差）。同一組參數在測試 6 隻上有 ±1 分波動 → 效果小到跟「哪幾段先用掉三角形預算」一樣大。
- **路徑**：`M/<id>.glb`（最終 30 隻）、`M/out/`（全部 30 隻原始輸出的 stat／log／verify、退回 12 隻的刻線版 GLB、`out/views/<id>_views.jpg` 三視角）、`M/rev/`、`rev_ss/`、`M/work/<id>_lines.json|png`、`table.md`、`compare_final.txt`、`M/test/`、`M/src/`（`lines2d.py`、`carve.py`、`dgx_carve.py`、`verify_glb.py`、`holes.py`、`render_views.py`、`dgx_views.py`、`make_imgs.py`、`run_all.sh`）。
- **重跑**：`python M/src/lines2d.py monsters`；DGX `docker compose run --rm -T blender python3 M/src/dgx_carve.py M/out monsters --gain 3 --jobs 8 --w 0.012 --depth 1.0 --ridge 0.8 --cavity 0.55 --rdp 1.0`；遊戲版、劇情版分開資料夾打分（`--tag breakline-detail`）；退回的用 `--gain 0` 原樣轉存；最終版再以 `--tag breakline-detail-final` 打分（完整見 NOTES 第 10 節）。

#### skyline-layout — 天際線剖面配置（場景 15 個視角）｜部分有效（平均 +1.19，只有 2 個明顯）
- **原理**：參考視角下把概念圖（bench 的 Depth Anything 視差）和模型的深度各切近／中／遠三層，每一欄畫「近景最高點」「近＋中景最高點」兩條天際線剖面，差＝要改的地方。把場景拆成可動單元（獨立物件連同黏在上面的小東西；合併網格用頂點量化找連通區塊），動作只有沿鏡頭前後／左右移動（3 種步長）、等比縮放（貼地）、複製已有單元。每步檢查：鏡頭保護圓與走道、指定保護物件（水窪、台階、花圃）、商店街整條路面、不跟其他單元底部重疊、地面要平、縮放／位移上限（房子 0.9～1.15、≤2.5 m；路燈、燈籠、蠟燭、木桶 ±10%）、三角形 ≤1.4 倍。目標 J＝0.4 三層 mIoU＋0.4 深度順序 ρ＋0.2（1−2×剖面差）− 正則，貪婪法最多 40 輪（96×54 BVH ray cast）。forest2 是程式生成，改成搜尋 `fx3d/forest2.js` 的樹木參數，seed 12345／7／99 都要變好才採用，寫成 patch。
- **對應臉部**：profile-network（剖面網拉網格）＋hull（天際線＝剪影）；只用層的剪影／剖面，不用顏色。
- **參數**：劇情戶外 iters 40、位移 ≤4 m、鏡頭圓 2.5 m、走道 ±1.5 m、λ 0.002；室內（mirror、shop、tragedy）位移 0.8～1.2 m、圓 0.8～1 m；商店街 iters 25、≤3 m、路面帶 y −5.4～4.5、λ 0.0004（5 視角平均）、min_gain 1e-4；tri_cap 1.4。forest2 建議：樹群中心半徑 `7 + r^0.8×52` → `5 + r^0.8×40`、遠處林牆 `58 + R×45` → `50 + R×40`（數量、大小、不能擋路的規則都不動）。
- **分數**（tag `skyline-layout`）：15 個平均 **57.08→58.27（+1.19）**。對照組 `skyline-noop`（只匯入再匯出）差都 ≤0.03 → 分數變化都來自配置。
- **進步最多**：ss-scene-forest **+10.9**（原模型是素材排成一排，放大兩側的樹讓近景樹幹出來，三層 mIoU 0.29→0.46）、forest2 **+3.7**（大部分來自細節比 0.40→0.76：樹變近；三層 mIoU 只 +0.014）、street-lane +1.3。**退步最多**：ss-scene-plaza −0.2、ss-scene-cottage −0.1（目標函數進步但結構、細節比小退 → 不建議採用）。gate、mirror、tragedy 沒有任何合法動作（等於原模型）。
- **退回**：沒有退回（只做剛體移動＋等比縮放，網格不會壞；其他角度檢查 `check/<id>.jpg` 沒有破面、穿插、都貼地）。但 plaza、cottage 建議沿用原模型。
- **為什麼效果有限**：①場景是一大塊合併網格（gate、mirror、tragedy、商店街房子）就沒有能安全移動的單元；②本來構圖就對的場景只剩 1 分左右的空間；③複製從來沒被選上（三等分位是相對的，多一個近景會把原近景擠成中景）；④配置只碰得到分數的 40%（顏色 30%、結構 20%）。
- **失敗的嘗試**：v1 把 bakery 掛在牆上的雨棚移走浮在半空，分數反而 +2.4（為了衝分數做歪）→ 加「懸空」判斷（從地底往上打）；商店街路燈放大 1.32 倍換 +0.4 → 限 ±10%；房子放大 1.4 倍（門窗比人大）→ 限 0.9～1.15；單元判斷太嚴／太鬆（房子全被當結構、路燈黏到樹上）；保護區用整個外框（樹冠讓所有樹都不能動）→ 只看底部 0.8 m；商店街 5 視角平均時正則太重 → ÷5；forest2 單參數（樹變高、變多、林牆變密都變差；gN0 4 讓一棵樹長在鏡頭前，J 0.02）。
- **路徑**：`M/<id>.glb`（劇情場景 9 個）、`M/street.glb`（商店街 5 視角共用）、`M/forest2.glb`（只給評分）、**`M/forest2_tune.patch`**（`git apply --check` 可套，沒有套進遊戲）、`M/src/`（`skyline_opt.py`、`make_jobs.py`、`run_jobs.sh`、`forest2_tuned.js`、`forest_export_tune.js`、`forest_eval.py`、`forest_search.sh`、`altviews.py`、`run_alt.sh`、`make_site.py`、`dump_objs.py`）、`M/jobs/`、`M/out/<id>.json`（每一步動作、不合法原因統計）、`M/out/<id>_dbg.npz`、`M/forest/eval.jsonl`、`M/check/`、`M/v1_scores/`；對照 `results/skyline-noop/`。
- **重跑**：只傳自己的檔 `scp -rq M/src M/jobs dgx:projects/sword-bench/workspace/M/`；`ssh dgx "bash ~/.../src/run_jobs.sh 'out_*.json'"`；forest2：`forest_search.sh f11_near_wall '{"gR0":5,"gRs":40,"wallR0":50,"wallRs":40}'`（另加 `FOREST_SEED=7`、`99`）；`dgx.sh run run scenes --model-dir M/out --tag skyline-layout --jobs 3`（完整見 NOTES 第 10 節；商店街的 lam、min_gain、max_disp 是手動改進 `jobs/out_street.json` 的）。

#### tone-density — 分層設色、空氣透視、密度（場景 15 個視角）｜有效（平均 +2.8，只改顏色分佈）
- **原理**：①參考視角 384×216 逐像素 ray cast 記材質名（`src/matid.py`）；②每個材質 4 個參數（明度 v、冷暖 t、綠洋紅 q、飽和度 s），對基準算圖裡該材質的像素套「增益→繞亮度調飽和度」得到預測畫面，用 bench 同一套場景顏色分數＋正則 1.0×Σ參數² 搜尋；③**f 校正**：第一輪套到 GLB 在 DGX 算圖，估每個材質「底色影響比例」f（多數 0.2～0.4，plaster 0.8，street ~1），第二輪預測改成 c＋f·(grade(c)−c) 再搜；④直接改 glTF JSON（有貼圖的另存調色貼圖，沒貼圖的改 baseColorFactor），名字、節點、原點不變；⑤密度：只複製已有的植被／小物件（實例化、名字加 `_td01`），Poisson 圓盤撒在**整個地面**（不是只撒在視角裡），避開相機前走道、既有物件、非地面高度，三角形 ≤1.45 倍；⑥forest2 只給 `fx3d/forest2.js` 的 patch（頂點色公式）；⑦霧和燈只給建議（霧色固定為概念圖遠景層顏色）。
- **對應臉部**：gp-posterior／ens-assim（觀測空間同化＋二次先驗）；f 校正對應 inner-datum 的結論「先把前向模型校正好，方法才有意義」。臉部「靠明暗的方法沒用」是因為臉的分數量幾何；場景分數 30% 是顏色，所以直接調顏色在這裡有效——但形狀沒有變好（三層 mIoU、ρ 全都沒變）。
- **參數**：劇情場景 v ∈ [−0.5, 0.7]（第一輪上限 0.5）、t ±0.15、q ±0.05、s [−0.4, 0.15]；商店街收緊 v ±0.35、t ±0.15、q ±0.10、s [−0.3, 0.2]（借用的暗色概念圖，不能整條街壓暗）；正則 1.0；第一輪 Powell（maxfev 2500／商店街 1500），第二輪 DGX 座標下降（`--cd`）。密度：forest 撒 tree_／stump_／rock_ 間距 3 m、路寬 2 m、種子 7；lane tree_ 3.5 m；cottage tree_ 4 m。每材質參數在 `M/work/<id>_tone2.json`、`work/pass1/<id>_tone.json`、`street_tone.json`、`forest2_tone.json`。
- **分數**（最終 tag `tone-density`；各輪 `td-tone`、`td-tone2`、`td-dens`、`td-tone2d`）：15 個平均 **+2.8**，沒有任何一個退步。每個場景取「第 1 輪／第 2 輪／第 2 輪＋密度」DGX 分數最高的版本（密度要 ≥0.5 分才採用；算是輕微「看答案挑」，差 <1 分視為打平）。直方圖交集普遍上升（plaza 0.41→0.76），色塊 ΔE 降 1～5。
- **進步最多**：ss-scene-plaza +8.0、street-flower +5.6、ss-scene-bakery +4.7。**進步最少**：ss-scene-mirror +0.2、ss-scene-lane +1.0、ss-scene-shop／street-cottage +1.1。
- **退回**：沒有退回（其他角度 `offview/` 沒有破面、扭曲、穿插；cottage 新加的樹有貼地）。沒採用但不是壞掉的版本：lane 加密度（−0.2）、shop 第 2 輪（−0.3）。
- **重要發現**：第一輪沒做 f 校正時預測是實際的約 2 倍（gate 預測 +9.6、實際 +2.1）；校正後誤差 ±1 分內。**暗場景救不起來**：mirror（ΔL −20）、shop（−15）、gate（−14）底色已調到上限還是太暗，是燈的問題（`M/patches/fog_light.md`）。密度效果很小（1.5 倍三角形上限只夠 forest 多 1 棵樹）。商店街的進步代表「往借用的暗色圖靠」（壓暗、去黃），牆面偏米灰；forest2 +1.5 但亮度差反而變大（ΔL +5.9→+9.3）、v、t 頂到上限。
- **失敗的嘗試**：第一版範圍太寬（v ±0.9、t ±0.4、q ±0.25）城門木門被漂成灰綠色（預測 +14.8 但不像木頭）→ 收緊；第一輪沒 f 校正；霧色自由搜尋找出綠霧、黑霧（天空無限遠整片變霧色，拿霧冒充天空衝分）→ 改成空氣透視版；劇情森林第一次密度 0 棵（素材組沒有地面）；本機排隊太久改到 DGX；DGX 共用工作區事故（見 6.4）。
- **路徑**：`M/ss-scene-*.glb`（bakery、gate、lane、mirror、plaza、tragedy＝第 2 輪；cottage、forest＝第 2 輪＋密度；shop＝第 1 輪）、`M/street.glb`（第 1 輪）、`M/forest2.glb`（只給評分）、**`M/patches/forest2.js.patch`**、**`M/patches/fog_light.md`**、`M/src/`（`matid.py`、`tone_opt.py`、`gltfio.py`、`apply.py`、`density.py`、`forest2_opt.py`、`apply_forest2.py`、`fog_opt.py`、`offview.py`、`make_imgs.py`、`score_table.py`、`run_tone_all.sh`、`td_*.sh`）、`M/work/`、`M/offview/`。中間 GLB（約 390 MB）已刪，可從 json 重建。
- **重跑**：`matid.py`（本機 Blender，經 local_run）→ `run_tone_all.sh`（第一輪）→ `apply.py` → `dgx.sh score scenes --model-dir … --tag td-tone` → DGX `td_pass2.sh`（第二輪）→ `density.py` → `apply.py --tone … --density …` → `dgx.sh score scenes --model-dir M --tag tone-density`（完整見 NOTES 第 9 節）。

### 6.3 結果表（自動產生）

<!-- AUTO:BENCH_TABLE START -->
**方法總覽**（分數 tag＝最終版；Δ＝新總分 − 基準總分）

| key | 分數 tag | 判定 | 對應臉部方法 | NOTES.md | 新模型 GLB 數 | 有分數的模型 | 平均 Δ總分 | 進步最多 3 個 | 退步最多 3 個 | 狀態 |
|---|---|---|---|---|---|---|---|---|---|---|
| `sil-deform` | `sil-deform` | 有效 | rim-poisson／featcurve 橡皮布 | 有 | 30 | 30 | 6.07 | ss-golem +12.8、ss-mimic +11.3、ss-slime +10.8 | fairy -0.4、golem +0.0、ss-knight +0.0 | 完成 |
| `part-axes` | `part-axes` | 有效 | human-variation 差異軸 | 有 | 30 | 30 | 3.78 | ss-bat +10.1、bat +8.1、eboss +7.2 | knight +0.1、ss-icehog +0.5、boss +0.6 | 完成 |
| `color-krig` | `color-krig` | 部分有效（只改顏色，幅度小） | krig 測站內插 | 有 | 26 | 26 | 1.61 | ss-knight +4.7、ss-mirror +4.4、ss-bat +4.2 | ss-crow -2.0、skeleton -0.6、crow -0.1 | 完成 |
| `breakline-detail` | `breakline-detail-final` | 無效（平均 +0.21，在 1 分雜訊內） | breakline-tin | 有 | 30 | 30 | 0.21 | ss-fairy +2.6、mole +0.7、ss-lizard +0.5 | lizard -0.0、ss-slime -0.0、ss-jiangshi -0.0 | 完成 |
| `skyline-layout` | `skyline-layout` | 部分有效（只有 2 個場景明顯） | profile-network／hull 天際線 | 有 | 11 | 15 | 1.19 | ss-scene-forest +10.9、forest2 +3.7、street-lane +1.3 | ss-scene-plaza -0.2、ss-scene-cottage -0.1、ss-scene-gate -0.0 | 完成 |
| `tone-density` | `tone-density` | 有效（只改顏色分佈） | gp-posterior／ens-assim 同化＋先驗；inner-datum 前向校正 | 有 | 11 | 15 | 2.83 | ss-scene-plaza +8.0、street-flower +5.6、ss-scene-bakery +4.7 | ss-scene-mirror +0.2、ss-scene-lane +1.0、ss-scene-shop +1.1 | 完成 |

其他 tag（中間版、失敗版、對照組；不是最終版，說明見各方法 NOTES）：`bld-t3` 6 個 +0.28；`bld-t4a` 5 個 +0.13；`bld-t4b` 5 個 +0.42；`bld-t5` 6 個 -0.16；`bld-t6` 6 個 +0.07；`bld-test` 1 個 +0.11；`breakline-detail` 30 個 +0.20；`color-krig-it1` 28 個 +0.93；`color-krig-lab1` 28 個 +1.60；`color-krig-lab2` 28 個 +1.66；`color-krig-lab3` 28 個 +1.12；`color-krig-lab4` 28 個 +1.66；`part-axes-refcheck` 1 個 +0.00；`skyline-noop` 15 個 +0.00；`td-dens` 3 個 +0.49；`td-tone` 14 個 +2.31；`td-tone2` 10 個 +2.39；`td-tone2d` 3 個 +1.99。

**每個模型：基準總分 → 各方法新分（差）**（空白＝該方法沒做這個模型或退回時沒輸出；Δ≥3 才算明顯，<1 當作沒差；「最好」＝Δ 最大的方法，最大 Δ<1 時寫「都沒差」）

| id | 名稱 | 類別 | 基準 | `sil-deform` | `part-axes` | `color-krig` | `breakline-detail` | `skyline-layout` | `tone-density` | 最好 |
|---|---|---|---|---|---|---|---|---|---|---|
| bat | 蝙蝠 | 怪物／人物 | 49.4 | 52.1（+2.7） | 57.5（+8.1） | 49.7（+0.3） | 49.4（-0.0） |  |  | part-axes +8.1 |
| boss | 史萊姆王 | 怪物／人物 | 57.8 | 64.6（+6.8） | 58.4（+0.6） |  | 57.8（+0.0） |  |  | sil-deform +6.8 |
| crow | 骷髏烏鴉 | 怪物／人物 | 45.8 | 53.0（+7.2） | 48.1（+2.4） | 45.7（-0.1） | 46.0（+0.3） |  |  | sil-deform +7.2 |
| eboss | 元素魔像 | 怪物／人物 | 52.2 | 62.7（+10.5） | 59.4（+7.2） | 54.1（+1.8） | 52.3（+0.0） |  |  | sil-deform +10.5 |
| fairy | 治療精靈 | 怪物／人物 | 40.8 | 40.4（-0.4） | 46.8（+6.0） | 44.5（+3.7） | 40.8（-0.0） |  |  | part-axes +6.0 |
| golem | 岩石魔像 | 怪物／人物 | 58.4 | 58.4（+0.0） | 61.0（+2.7） |  | 58.7（+0.3） |  |  | part-axes +2.7 |
| icehog | 冰晶刺蝟 | 怪物／人物 | 60.5 | 68.2（+7.7） | 62.6（+2.1） | 63.8（+3.2） | 60.6（+0.1） |  |  | sil-deform +7.7 |
| jiangshi | 殭屍 | 怪物／人物 | 62.6 | 67.8（+5.2） | 66.6（+4.0） | 63.6（+1.0） | 62.7（+0.1） |  |  | sil-deform +5.2 |
| knight | 暗影騎士 | 怪物／人物 | 54.4 | 57.2（+2.8） | 54.5（+0.1） | 55.4（+1.0） | 54.4（+0.0） |  |  | sil-deform +2.8 |
| lizard | 火焰蜥蜴 | 怪物／人物 | 49.3 | 52.4（+3.0） | 52.4（+3.1） | 51.2（+1.9） | 49.3（-0.0） |  |  | part-axes +3.1 |
| mimic | 寶箱怪 | 怪物／人物 | 48.6 | 50.4（+1.8） | 52.9（+4.2） | 49.2（+0.6） | 48.6（-0.0） |  |  | part-axes +4.2 |
| mirror | 鏡面魔像 | 怪物／人物 | 57.8 | 66.6（+8.8） | 61.3（+3.5） | 58.2（+0.4） | 57.8（-0.0） |  |  | sil-deform +8.8 |
| mole | 殭屍鼴鼠 | 怪物／人物 | 68.6 | 77.0（+8.4） | 73.9（+5.3） | 69.6（+1.0） | 69.3（+0.7） |  |  | sil-deform +8.4 |
| skeleton | 骷髏士兵 | 怪物／人物 | 54.0 | 60.7（+6.7） | 57.2（+3.1） | 53.4（-0.6） | 54.0（+0.0） |  |  | sil-deform +6.7 |
| slime | 史萊姆 | 怪物／人物 | 68.1 | 70.0（+1.9） | 70.8（+2.7） |  | 68.1（-0.0） |  |  | part-axes +2.7 |
| ss-bat | 劇情蝙蝠 | 怪物／人物 | 54.2 | 61.5（+7.3） | 64.2（+10.1） | 58.4（+4.2） | 54.2（+0.0） |  |  | part-axes +10.1 |
| ss-boss | 劇情史萊姆王 | 怪物／人物 | 67.0 | 77.5（+10.5） | 71.2（+4.2） | 67.5（+0.5） | 67.1（+0.1） |  |  | sil-deform +10.5 |
| ss-char-baker | 劇情麵包師 | 怪物／人物 | 58.5 |  |  |  |  |  |  | — |
| ss-char-crafter | 劇情工藝匠 | 怪物／人物 | 63.7 |  |  |  |  |  |  | — |
| ss-char-fiancee | 劇情未婚妻 | 怪物／人物 | 71.7 |  |  |  |  |  |  | — |
| ss-char-flower-girl | 劇情花店女孩 | 怪物／人物 | 75.4 |  |  |  |  |  |  | — |
| ss-char-guard | 劇情衛兵 | 怪物／人物 | 67.7 |  |  |  |  |  |  | — |
| ss-char-hero-middle | 劇情主角中年 | 怪物／人物 | 75.2 |  |  |  |  |  |  | — |
| ss-char-hero-old | 劇情主角老年 | 怪物／人物 | 77.5 |  |  |  |  |  |  | — |
| ss-char-hero-teen | 劇情主角少年 | 怪物／人物 | 77.7 |  |  |  |  |  |  | — |
| ss-char-hero-young | 劇情主角青年 | 怪物／人物 | 76.2 |  |  |  |  |  |  | — |
| ss-crow | 劇情骷髏烏鴉 | 怪物／人物 | 59.2 | 69.8（+10.7） | 64.3（+5.2） | 57.1（-2.0） | 59.2（-0.0） |  |  | sil-deform +10.7 |
| ss-eboss | 劇情元素魔像 | 怪物／人物 | 68.9 | 77.5（+8.6） | 72.1（+3.2） | 72.3（+3.4） | 69.2（+0.3） |  |  | sil-deform +8.6 |
| ss-fairy | 劇情治療精靈 | 怪物／人物 | 60.5 | 66.6（+6.1） | 63.0（+2.5） | 64.1（+3.6） | 63.0（+2.6） |  |  | sil-deform +6.1 |
| ss-golem | 劇情岩石魔像 | 怪物／人物 | 69.0 | 81.8（+12.8） | 74.2（+5.2） |  | 69.1（+0.1） |  |  | sil-deform +12.8 |
| ss-icehog | 劇情冰晶刺蝟 | 怪物／人物 | 69.3 | 74.4（+5.1） | 69.8（+0.5） | 71.5（+2.2） | 69.3（+0.0） |  |  | sil-deform +5.1 |
| ss-jiangshi | 劇情殭屍 | 怪物／人物 | 71.1 | 79.1（+8.0） | 76.6（+5.5） | 72.8（+1.7） | 71.1（-0.0） |  |  | sil-deform +8.0 |
| ss-knight | 劇情暗影騎士 | 怪物／人物 | 63.7 | 63.7（+0.0） | 65.8（+2.1） | 68.4（+4.7） | 63.8（+0.2） |  |  | color-krig +4.7 |
| ss-lizard | 劇情火焰蜥蜴 | 怪物／人物 | 63.9 | 73.4（+9.5） | 68.0（+4.1） | 64.1（+0.2） | 64.4（+0.5） |  |  | sil-deform +9.5 |
| ss-mimic | 劇情寶箱怪 | 怪物／人物 | 63.2 | 74.5（+11.3） | 67.7（+4.5） | 66.1（+2.9） | 63.4（+0.2） |  |  | sil-deform +11.3 |
| ss-mirror | 劇情鏡面魔像 | 怪物／人物 | 59.3 | 67.9（+8.6） | 62.0（+2.7） | 63.7（+4.4） | 59.3（-0.0） |  |  | sil-deform +8.6 |
| ss-mole | 劇情殭屍鼴鼠 | 怪物／人物 | 61.4 | 61.4（+0.0） | 64.0（+2.6） | 62.3（+0.8） | 61.7（+0.3） |  |  | part-axes +2.6 |
| ss-skeleton | 劇情骷髏士兵 | 怪物／人物 | 54.6 | 54.6（+0.0） | 57.1（+2.5） | 55.6（+1.0） | 55.1（+0.5） |  |  | part-axes +2.5 |
| ss-slime | 劇情史萊姆 | 怪物／人物 | 66.7 | 77.5（+10.8） | 70.1（+3.4） | 66.7（+0.0） | 66.7（-0.0） |  |  | sil-deform +10.8 |
| forest2 | 遊戲森林（forest2.js） | 場景 | 52.7 |  |  |  |  | 56.4（+3.7） | 54.2（+1.5） | skyline-layout +3.7 |
| ss-scene-bakery | 劇情場景・麵包店 | 場景 | 69.3 |  |  |  |  | 70.4（+1.1） | 73.9（+4.7） | tone-density +4.7 |
| ss-scene-cottage | 劇情場景・她的家 | 場景 | 64.4 |  |  |  |  | 64.3（-0.1） | 67.5（+3.1） | tone-density +3.1 |
| ss-scene-forest | 劇情場景・森林 | 場景 | 39.2 |  |  |  |  | 50.1（+10.9） | 41.3（+2.0） | skyline-layout +10.9 |
| ss-scene-gate | 劇情場景・城門 | 場景 | 56.4 |  |  |  |  | 56.4（-0.0） | 59.4（+3.0） | tone-density +3.0 |
| ss-scene-lane | 劇情場景・林蔭小路 | 場景 | 67.9 |  |  |  |  | 68.5（+0.6） | 68.9（+1.0） | 都沒差 |
| ss-scene-mirror | 劇情場景・鏡子房 | 場景 | 62.7 |  |  |  |  | 62.7（+0.0） | 62.9（+0.2） | 都沒差 |
| ss-scene-plaza | 劇情場景・廣場 | 場景 | 72.5 |  |  |  |  | 72.3（-0.2） | 80.5（+8.0） | tone-density +8.0 |
| ss-scene-shop | 劇情場景・工藝品店 | 場景 | 65.0 |  |  |  |  | 65.4（+0.4） | 66.0（+1.1） | tone-density +1.1 |
| ss-scene-tragedy | 劇情場景・悲劇現場 | 場景 | 70.9 |  |  |  |  | 70.9（+0.0） | 72.5（+1.7） | tone-density +1.7 |
| street-bakery | 商店街・麵包店 | 場景 | 57.1 |  |  |  |  | 57.1（+0.1） | 60.3（+3.2） | tone-density +3.2 |
| street-cottage | 商店街・她的家窗戶 | 場景 | 28.6 |  |  |  |  | 28.6（+0.0） | 29.7（+1.1） | tone-density +1.1 |
| street-flower | 商店街・花店石階 | 場景 | 47.9 |  |  |  |  | 47.9（-0.0） | 53.6（+5.6） | tone-density +5.6 |
| street-gate | 商店街・城門 | 場景 | 53.7 |  |  |  |  | 53.7（+0.0） | 56.1（+2.4） | tone-density +2.4 |
| street-lane | 商店街・林蔭段枯木 | 場景 | 48.1 |  |  |  |  | 49.4（+1.3） | 51.9（+3.8） | tone-density +3.8 |

基準：`assets/models/bench/results/baseline/`（54 個，評分版本 bench-1）。方法分數從 `results/<tag>/entries/` 讀（tag 見上表）；DGX 上的要先 `bash assets/models/bench/dgx.sh pull`。網頁圖：`docs/experiments/scratch_backup/modelsite/img/<key>_<id>.jpg`、`<key>_proc.jpg`。
<!-- AUTO:BENCH_TABLE END -->


### 6.4 怪物／場景跨方法結論

**每隻怪物最好的是哪個方法**（第 6.3 節表的「最好」欄，自動算）：
- **sil-deform 20 隻**：boss、crow、eboss、icehog、jiangshi、knight、mirror、mole、skeleton、ss-boss、ss-crow、ss-eboss、ss-fairy、ss-golem（+12.8）、ss-icehog、ss-jiangshi、ss-lizard、ss-mimic、ss-mirror、ss-slime。
- **part-axes 9 隻**：bat（+8.1）、fairy、golem、lizard、mimic、slime、ss-bat（+10.1）、ss-mole、ss-skeleton。其中 golem、ss-mole、ss-skeleton 是 sil-deform 退回的；bat、ss-bat、fairy 是翅膀／翼展比例差很多、sil-deform 只能小幅推（或要保守參數）的。
- **color-krig 1 隻**：ss-knight（+4.7；sil-deform 退回、part-axes +2.1）。
- breakline-detail 沒有任何一隻是最好的。劇情人物 9 個（ss-char-*）沒有任何方法做。
- 場景：tone-density 最好 11 個（plaza +8.0、street-flower +5.6、bakery +4.7…）、skyline-layout 最好 2 個（ss-scene-forest +10.9、forest2 +3.7）；ss-scene-lane、ss-scene-mirror 兩種都 <1（沒差）。

**疊加的可能（推測，沒有驗證過）**：
- sil-deform 和 part-axes 都改形狀、都只優化剪影那 65% 的分數，**可能大幅重疊**：兩者都是把同一個剪影差補掉，先跑 part-axes（語意比例）再跑 sil-deform（修剩下的輪廓）理論上合理，但總分很可能不是兩者相加，而且 sil-deform 的翻面風險在比例改過的模型上要重新把關。
- color-krig 只改頂點色、完全不動形狀，**應該可以疊在任何一個形狀方法後面**（color-krig 的 NOTES 也這樣建議：形狀方法做完再用新算圖重跑一次 color-krig）；但它的測站和對齊來自算圖，所以要在形狀改完之後重新算，不能直接把舊的頂點色貼上去。
- 場景同理：skyline-layout（配置）和 tone-density（顏色）各自碰不同的分項，推測可以疊（ss-scene-forest：配置 +10.9、顏色＋密度 +2.0），但 tone-density 的密度和 skyline-layout 都會動物件，要決定先後；沒有跑過組合版。
- 以上都**沒有跑過組合版本、沒有分數**，要做的話是下一步實驗。

**場景的瓶頸**：
- **合併網格導致無法移動物件**：gate、mirror、tragedy 和商店街的房子（`street_N`）幾乎整個是一塊合併網格，skyline-layout 找不到能安全移動的單元，所以這幾個場景沒有任何動作。要讓配置類方法有用，建模腳本得把房子、道具輸出成獨立物件。
- **暗場景的問題在燈光，不在材質**：mirror（ΔL −20）、shop（−15）、gate（−14）的底色已經調到上限還是太暗；材質底色只影響 2～4 成的亮度（其餘來自鏡面和環境光反彈）。建議改燈／霧，見 `assets/models/bench/methods/tone-density/patches/fog_light.md`。
- 場景分數 30% 是顏色、20% 是結構，配置只碰得到 40%；三等分位是相對的，所以「多放近景」常常反而變差。

**這段期間 DGX 共用工作區發生的事故和修正**（都已修好）：
1. **`ref/` 硬連結損壞**：bench `ref/` 有檔案被弄壞——`ss-scene-plaza_disp.npy` 變成 plaza 概念圖 PNG 的硬連結、`ss-skeleton_concept.png` 變成 tragedy 深度 npy 的硬連結、`ss-scene-cottage_disp.npy` 裡裝的是 PNG；sil-deform 另外發現 `ss-mirror_concept.png` 在 22:52 被截斷。推測原因：Windows 的 tar 打包時 inode 撞號被當成硬連結，pull 時又帶回本機。**修法**：用內容完全相同的檔復原（street-flower_disp → ss-scene-plaza_disp、street-cottage_disp → ss-scene-cottage_disp、skeleton_concept → ss-skeleton_concept；ss-mirror 用 `tools/concept_refs.py` 同樣的方式從 `assets/concept/story-souls/mon-mirror.jpeg` 重存，md5 510a6d02…），本機和 DGX 都修了；`assets/models/bench/dgx.sh` 的 push／pull 都用 `tar --hard-dereference`（硬連結展開成實體檔），而且 push、pull 都不再傳 `ref/`（ref 只在 DGX 用 `dgx.sh refs` 產生一次）。受影響的方法都在修好後重算／重打：part-axes 的 ss-skeleton 用原模型重打（`results/part-axes-refcheck/` 54.6＝基準）、color-krig 最終版、breakline-detail 的 ss-skeleton、skyline-layout 的 plaza、cottage（結果完全相同）。
2. **`dgx.sh` 整包 push 蓋掉別人的檔**：舊版 `dgx.sh push`／`score` 會把本機整個 bench（含別人的 `methods/<key>/`、`ref/`）推上 DGX，蓋掉其他 agent 在 DGX 上剛算好的新檔（sil-deform 第一輪 bat、crow、slime、ss-bat 因此拿到舊檔，那批分數作廢已重做）。**修在** `assets/models/bench/dgx.sh` 開頭（「2026-12-12 修」註解）：push 不再推 `methods/`、`ref/`、`img/`、`results/`，只額外推 `--glb`／`--model-dir` 指到的檔；各方法 agent 之後也改成只用 scp／tar 傳自己的 `methods/<key>/`，打分前比對 md5（sil-deform 另加 `src/verify.py`）。
3. **bench `model_for` 撞名**：`--model-dir` 找檔順序原本是「原檔名 → 原檔名去 _tex.gltf 換 .glb → `<id>.glb`」，劇情版 ss-bat 的第 2 個候選是 `bat.glb`，同資料夾放了遊戲版 `bat.glb` 時劇情版會被打成遊戲版模型。**修在** `assets/models/bench/bench_score.py` 的 `model_for()`（「2026-12-12 修」註解）：`<id>.glb` 排第一個候選。修好之前各方法都把遊戲版、劇情版分兩個資料夾打分繞過，沒有用到錯的分數。
- 其他小問題（沒有影響分數）：本機 Blender 相對路徑把測試圖存到 `C:\check\`、`C:\assets\`（請使用者自己刪，安全檢查擋住刪除）；`bl_render()` 寫死 8 執行緒（超過本機 6 的上限，最後都在 DGX 跑）；DGX bench 容器沒有 scipy（color-krig、tone-density 改用純 numpy／座標下降）；bench `align()` 是局部搜尋，細長形狀（翅膀、法杖）會低估改善（對每個方法一樣，不影響公平）。

**待使用者決定的事項**（都還沒換進遊戲）：
1. **商店街色調要不要採用**（tone-density 的 `street.glb`）：分數 +1.1～+5.6，但進步代表「往借用的暗色黑魂概念圖靠」——稍微壓暗、去黃，白天慶典風還在但牆面偏米灰。請看 `mimg/tone-density_street-*.jpg`。
2. **forest2 的 patch 要不要套**：skyline-layout 的 `forest2_tune.patch`（樹群離路近一點、林牆拉到 50～90 m，+3.7，但多半來自細節比）和 tone-density 的 `patches/forest2.js.patch`（頂點色，+1.5，但亮度差變大、v／t 頂到上限）。兩個 patch 都改 `fx3d/forest2.js`、都沒套；建議在遊戲裡看過再決定，不要只看分數。
3. **part-axes 碰到範圍上限的軸要看圖**：ss-mole 前爪 +25%、bat／fairy／ss-fairy 翼 +22%、lizard 頭 +22%、ss-mole 身體高 −20%、eboss 環繞晶石半徑 −20%、ss-bat 翼展 −18%（可能是在補視角／姿勢差）。看 `mimg/part-axes_<id>.jpg`。
4. **怪物形狀選哪一個**：sil-deform（分數最高，但只看一個視角、少數有翻面風險）或 part-axes（分數較低，但有名字、好解釋、可以乘回建模腳本參數）；要不要試「part-axes → sil-deform → color-krig」的組合版。
5. **暗場景要不要改燈／霧**（mirror、shop、gate；`tone-density/patches/fog_light.md`）。
6. **plaza、cottage 的 skyline-layout 版本**建議不採用（總分 −0.2、−0.1）。
7. 想讓配置方法有用的話，要不要改建模腳本把房子、道具輸出成獨立物件。

### 6.5 換進遊戲（swap-v1）

2026-12-13，使用者選「怪物換新模型」（sil-deform＋color-krig）。遊戲版 15 隻全部換好、實測完，**還沒 commit／上版**（版本號沒改）。詳細：`assets/models/bench/methods/swap-v1/NOTES.md`。

- **做法**：把 color-krig 的 COLOR_0 搬到 sil-deform／part-axes 的 GLB 上（先確認 JSON、頂點數、索引、非顏色屬性逐位元組一致，24 組全部可疊），疊完重新在 DGX 打分。每隻從「原模型、sil、part、ck、sil+ck、part+ck」裡選總分最高、而且通過檢查的：翻面（同 sil-deform guard 門檻）、部位被埋（6 方向 z-buffer 每個節點的可見像素）、左右對稱（鏡像配對頂點 P95 ≤ 3% 身高）、參考視角以外 2 個角度、遊戲內截圖。
- **意外發現**（多做了 3 種候選來修）：①**sil-deform 15 隻全部左右不對稱**（P95 2.4～11% 身高；只看一個斜視角），knight、mole 在遊戲裡看得出歪一邊；mirror 平面鏡片被彎（法線轉 10～14°，胸口金色反光不見）；jiangshi 袍子前鼓 6.7 cm 蓋住補子 → 做了 **sil-sym**（位移場左右平均），分數保留大部分（mole 78.4→77.4），但薄片多的翻面變多。②**part-axes 的 carry 會把配件留在原處**：bat 眼睛／鼻子／尖牙埋進頭裡、mimic 正面的鎖埋進箱子、mole 鼻子 → bat 用 **part+ck+fix**（頭上配件用頭的仿射重放）修好，分數 58.4→61.0。③color-krig 把 jiangshi 的補子染成袍子色。
- **結果**：15 隻全換（沒有退回），bench 平均 **55.2→60.7（+5.5）**。part 系列 11 隻（part 5、part+ck 5、part+ck+fix 1）、sil 系列 4 隻（sil-sym：boss；sil-sym+ck：icehog、mole；sil+ck：mimic）。進步最多 bat +11.7、fairy +10.2、icehog +9.4、eboss +8.9、mole +8.8；最少 knight +1.0。
- **遊戲相容**：節點、材質、屬性集合、三角形數全部不變 → glbmon 的快取 key 不變、實測 newProgs 0。**樞紐跟著變形搬**（每個節點就近 16 個頂點的位移內插；slime／boss 的 body 不搬，果凍彈跳要用）；part-axes 縮短腿的 3 隻（jiangshi、skeleton、mirror）整隻往下平移回原著地高度。模型網址帶 `?v=APP_VER`，上版換號就會抓新檔。
- **實測**（DGX `hand-variants-test/game-t13`）：15 種全載到、錯誤 0；四種姿勢的動作節點數、5 秒 AI 行為新舊完全一樣；效能（森林、鏡頭打怪各 3～6 次）p50 16～17 ms 新舊一樣、最慢一格同範圍、newProgs 0；完整回歸（t11-d 那套＋stack、tutorial-nomon）全部通過（劇情、標題第一次載入逾時，重跑新舊都過）。
- **退回**：`old/V0.3.6/assets/models/<id>.glb` 複製回 `assets/models/`。
- **注意**：本機換成新模型後，`dgx.sh push`／`score` 會把新模型當「原模型」推上 DGX bench → 這次每次都推回舊檔；上版後 bench 的原模型要改指 `old/V0.3.6/` 或重建 baseline。
- **對照圖**：`docs/experiments/scratch_backup/monswap/<id>.jpg`（舊｜新 遊戲內近照＋四種姿勢）；其他角度 `swap-v1/work/off/final/sheet1.jpg`、`sheet2.jpg`。

---

## 6.6 臉部貼圖實驗（2026-12-13，只做實驗、沒換進遊戲）

使用者：「臉部也可以用貼圖的改善」，選「顏色貼圖」「法線／凹凸貼圖」「兩種都做並比較」、「都做實驗」。

### 6.6.1 顏色貼圖（15 種，`assets/models/chars/face_tex/`，總表 `face_tex/SUMMARY.md`）
- 標準答案：LeePerrySmith 掃描頭＋真膚色貼圖；合成 4 張照片（正面、左右 3/4、右側面），分「一致組」和模擬 AI 照片的「不一致組」（燈光、色調、伽瑪不同，五官偏 4～10 px，相機有誤差）。指標：UV／算圖 ΔE2000、分區、高頻相關、接縫比。
- **結論：組合法 combo 最好**（特徵點對齊＋球諧去光照＋Reinhard 校色＋多頻段融合＋對稱／克利金補洞）：一致組 3.72／8.36、不一致組 4.82／10.01（對照組現有流程 6.38／15.52、5.64／13.77）。
  - 去光照對膚色最有效；特徵點對齊是唯一保得住五官和痣位置的步驟（高頻相關 0.29→0.45）；克利金／對稱補洞把看不到區域從 10.0 降到 5.3～5.6。
  - procedural、deltakrig：P90 低、沒接縫，但細節不是照片上的；deltakrig（只改膚色分布、保留原貼圖質感）是風險最低的升級路線。
  - 加權中位數融合在不一致組最差（7.94／14.46）。
- 主角：照片膚色比原貼圖白（臉頰 sRGB 196,157,136 vs 188,139,115），三視角看得到下顎、脖子、耳前新舊膚色分界；換進遊戲前要決定「combo 低頻＋原貼圖高頻」或「把膚色拉回原貼圖」。主角照片和模型本來就對不準（重投影中位 10～18 px）。主角 UV 有重疊（口內、眼窩），已改外表面優先。

**Lee 掃描頭（一致組／模擬 AI 照片的不一致組）**

| # | 方法 | 一致 UV ΔE 中位／P90 | 一致 算圖 中位／P90 | 一致 高頻 能量比／相關 | 不一致 UV ΔE 中位／P90 | 不一致 算圖 中位／P90 | 不一致 高頻 能量比／相關 | 不一致 接縫比 | 不一致 看不到區 ΔE |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 對照組：現有 hero01_tex 流程 `baseline` | 6.38／15.52 | 5.17／12.99 | 0.56／-0.00 | 5.64／13.77 | 4.75／11.84 | 0.58／-0.01 | 1.03 | 12.99 |
| 1 | 直接投影＋角度權重融合 `direct` | 4.81／14.45 | 4.04／12.98 | 0.89／0.87 | 7.20／11.68 | 6.97／11.76 | 0.83／0.29 | 1.18 | 10.04 |
| 2 | 最佳視角（勝者全拿＋羽化） `bestview` | 4.89／14.46 | 4.05／12.97 | 0.90／0.87 | 6.85／12.02 | 6.33／11.80 | 1.03／0.19 | 1.20 | 9.33 |
| 3 | 加權中位數融合 `median` | 4.85／14.46 | 4.04／12.98 | 0.90／0.87 | 7.94／14.46 | 7.73／15.95 | 1.14／0.20 | 1.39 | 10.62 |
| 4 | 測地克利金補洞 `krig` | 4.52／14.39 | 4.03／12.87 | 0.87／0.85 | 6.80／11.62 | 6.95／11.70 | 0.79／0.30 | 1.12 | 5.56 |
| 5 | 左右對稱補洞 `mirror` | 4.54／14.77 | 4.03／12.90 | 0.87／0.84 | 6.85／11.86 | 6.96／11.77 | 0.80／0.30 | 1.16 | 5.26 |
| 6 | 多頻段（Laplacian）融合 `pyramid` | 4.78／13.89 | 4.01／12.55 | 0.89／0.87 | 7.39／11.73 | 7.13／11.74 | 0.95／0.23 | 1.14 | 9.21 |
| 7 | 泊松梯度域接縫融合 `poisson` | 4.87／14.47 | 4.06／13.00 | 0.90／0.86 | 7.42／12.31 | 7.20／12.38 | 0.98／0.21 | 1.13 | 10.04 |
| 8 | 球諧估光去光照 `delight` | 3.87／9.88 | 3.36／6.29 | 0.99／0.88 | 5.50／12.03 | 5.11／8.46 | 1.01／0.22 | 1.43 | 13.02 |
| 9 | 照片間校色（Reinhard） `reinhard` | 4.89／14.41 | 4.10／12.92 | 0.89／0.87 | 6.34／10.72 | 6.10／9.46 | 0.60／0.28 | 1.14 | 8.91 |
| 10 | 照片間校色（直方圖） `histmatch` | 4.84／14.41 | 4.06／12.94 | 0.89／0.87 | 6.04／10.14 | 5.69／9.12 | 0.64／0.30 | 1.12 | 8.86 |
| 11 | 特徵點對齊（重解相機＋TPS） `landmark` | 4.81／14.45 | 4.04／12.98 | 0.89／0.87 | 6.85／11.35 | 6.57／11.45 | 0.87／0.45 | 1.14 | 8.84 |
| 12 | 分區色票＋程序紋理 `procedural` | 4.08／8.72 | 3.86／7.42 | 0.46／0.06 | 5.24／9.00 | 5.12／8.36 | 0.42／0.03 | 1.13 | 4.80 |
| 13 | 色差克利金轉移（類 color-krig） `deltakrig` | 4.18／9.57 | 3.72／7.49 | 0.58／0.07 | 5.37／10.43 | 4.99／8.50 | 0.58／0.04 | 1.03 | 10.41 |
| 14 | 組合：對齊＋去光＋校色＋多頻段＋補洞 `combo` | 3.72／8.36 | 3.31／6.34 | 0.92／0.84 | 4.82／10.01 | 4.39／7.94 | 0.75／0.39 | 1.15 | 8.41 |

臉部範圍有 92% 的貼圖格至少一張照片看得到（剩下是下巴下面、左耳前）。


### 6.6.2 法線／凹凸貼圖（`assets/models/chars/face_nrm/`，總表 `face_nrm/SUMMARY.md`）
- 標準答案：ICT 驗收組 v01～v04（真值網格對底網格的位移烘成高度／法線）＋Lee 掃描頭；指標為法線角度誤差、加位移後表面誤差、分區。照片是自寫合成照（含皮膚花色），另做 AI 不一致壓力測試、Lee 拿答案調參的樂觀上限、理想明暗診斷。
- 10 種方法＋對照組：sfs-hf、retinex-sfs、multi-consensus、freqsep、featcurve、anat-lib、stat-transfer、unsharp、geo-residual、combo。
- 法線角度中位數（°）：底網格 G＝cube-fusion GLS 5.02、M＝中性臉 8.75、Lee 2.65。
  - **網格不動時（M）**：geo-residual 5.55、combo 5.48，補回約 50%；geo-residual 當位移用，表面誤差 1.13／2.87、中線 1.36，和 GLS 幾何幾乎一樣——一張位移貼圖就能把 GLS 結果帶到不動的網格上。
  - **在最好的幾何（G）上再加細節**：照片類方法最好只補回 2%（4.96°）；Lee 頭上全部變差。
  - 上限：真值位移當貼圖全頻 5.02→2.03°，只留 8 mm 以下細節可補 48%、4 mm 以下 22%、2 mm 以下 2%。GLS 剩下的誤差大多是低頻，細節貼圖本來就補不多。
  - 瓶頸是照片：單一燈光只量得到一個方向的坡度；皮膚花色（鬍渣、毛孔、痣）的明暗比凹凸大，分不開。AI 不一致只再退約 0.03°。
- 主角：殘差 ±12 mm 當凹凸會出現面感和 UV 接縫，sfs-hf 會把嘴邊鬍渣陰影做成裂紋；大起伏應該改網格或做真位移。主角 UV 有大量重疊（後腦、下巴底與臉共用貼圖格）。
- 注意：cube-fusion 的 `gt/vfinal_*.npz` 不是正式 GLS（是拿掉 ict3dmm／hv 的選項），正式要用 vgls 重算。

### 6.6.3 貼圖實驗總結
- 顏色貼圖有實際改善（combo 在模擬 AI 照片下 ΔE 5.64→4.82）；法線／凹凸貼圖對已經很好的幾何幾乎沒幫助（2%），但可以當「不改網格、只用位移貼圖帶入 GLS 幾何」的載體（補回 50%）。
- 待使用者決定：顏色要不要換進主角（combo 低頻＋原貼圖高頻，或膚色拉回原貼圖）；要不要用位移貼圖把 GLS 臉形帶進主角（需處理 UV 重疊）。

## 6.7 GLS 臉形換進主角（工具化）（2026-12-13）

使用者：「主角的臉用最準的 GLS 融合臉形（cube-fusion），做成工具，並記錄實驗資料」。做法是直接移動主角臉部頂點（不用位移貼圖），保留拓樸、UV、骨架、權重、動畫。

- **工具**：`assets/models/chars/src/face_gls_apply.py`（純 numpy／scipy；子指令 `apply`／`render`／`compose`，用法在檔頭；`--id` 換人物）。
- **輸出**：`assets/models/chars/01-hero_gls.glb`、`01-hero_gls_m.glb`；`assets/models/chars/face_gls/`：`01-hero_gls_measure.json`（全部數字＋參數＋git 底版＋驗證）、`01-hero_gls_diff.png`（差異圖＋中線剖線）、`01-hero_gls_compare.jpg`（貼膚色三視角，上排原主角、下排 GLS 版）、`skin/`（算圖原檔）。
- **底版**：工作區的 `01-hero.glb`（未 commit，blob 87f7d3c；身體 8126 頂點、頭頸 6360，有 eyeocc／tearline），不是 HEAD（e56259b；身體 6306、頭頸 4672）。`hero_vgls.npz` 就是用工作區這版做的（6360 個頂點逐一對上，沒動的 2095 個位置完全一樣），所以 GLS 版包含工作區版的所有改動。手機版同理（工作區 _m：3511／2790）。
- **遊戲換檔**（還沒換）：`fx3d/title.js` 第 78 行 `loadChar('01-hero', …)` 改 `'01-hero_gls'`（`fx3d/chars.js` 第 47～48 行會自動載 `_m`），或把兩個檔改名覆蓋。主角沒有 morph target、臉部只有 neck_01／head 兩根骨頭 → 動畫／表情不會壞；風險在附件貼合（眼球）。

**先發現的問題：cube-fusion 的主角 GLS 不是乾淨網格**（它是沿「沒焊接」的主角頂點法線打射線取各來源再融合）
1. UV 接縫兩邊位移不同（147 個接縫頂點，裂縫最大 6.17 mm、P90 2.84 mm）。
2. 凹處沿法線偏移會摺疊：焊接後翻面 **519** 個三角形（不焊接數法 573），集中在鼻樑兩側、鼻底、內眼角；法線轉 60° 以上 1391 個。
3. 單點懸崖：位移梯度最大 44.9（P99 6.96）；表面粗糙度（鄰點法線夾角）P90 **41.7°**（原主角 6.6°）。
4. 眼瞼內、鼻孔內、唇內的背向頂點沒算（位移 0，957 個），外面 10 mm 內淡出 → 鼻樑在眼睛高度凹一塊。
→ 驗收組「中線 1.36 mm」是 ICT 拓樸的數字，主角版經過這層射線轉換，沒有同等驗證。

**定案方法（`--mode lap`，預設）**：焊接平均 → 拉普拉斯曲面編輯＋點到平面 ICP（min Σw(n·(V−P))²＋μΣw|V−P|²＋λΣ|L(V−V0)|²；P＝GLS 表面（扣掉 GLS 自己翻面的三角形）最近點；頂點可沿表面滑動 → 凹處不擠；λ 2、μ 0.05、ICP 4 輪；權重：GLS 翻面處擴 2 圈 0.01、內面口袋 0、外圍 1000 釘住、Huber 3 mm）→ 還翻的地方拉普拉斯權重 ×2 重解（6 回合，翻面 13→9）→ 剩下 9 個用局部位移平滑修到 0（動 629 頂點）→ 配件跟最近頭皮位移（≤8 mm 全跟、8～25 mm 漸弱）、眼球整顆平移 → 只寫 POSITION／NORMAL。手機版用桌機版最終位移投過去，再修翻面。

| 項目 | GLS 原始 | ★ 新臉（01-hero_gls） |
|---|---|---|
| 翻面三角形（面積 ≥ 0.05 mm²）| 519 | **0**（手機版 1→0）|
| 法線轉 > 60° 的三角形 | 1391 | 87 |
| 粗糙度 P50／P90／P99（°；原主角 2.7／6.6／14.0）| 5.6／41.7／127 | 3.2／**8.4**／15.0 |
| 位移梯度 P99／最大 | 6.96／44.9 | 0.84／1.63 |
| 新臉→GLS 表面（核心區 1909 頂點）中位／P90／最大 | — | **0.30／1.35**／4.96 mm |
| GLS→新臉表面 中位／P90／最大 | — | 0.57／3.60／7.82 mm（大的在 GLS 摺疊、被降權的鼻底） |
| 中線（x＝0 朝前核心區 60 點）沿法線 RMS：新−GLS | — | **2.46 mm**（GLS−原主角 5.88、新−原主角 4.64） |
| 跟原主角：沿法線範圍、|位移| 中位／P90／最大 | −11.6～+11.8 | −6.87～+8.34；1.33／3.97／8.64 mm |
| 羽化（離完全沒動頂點 0–2／2–4／4–6／6–8／8–10／10–15／>15 mm 的位移中位）| GLS 10 mm smoothstep | 0.15／0.35／0.55／0.63／0.59／1.02／1.92 mm |
| 退化細條（< 0.05 mm²，原本 124 個在嘴角）方向翻 | — | 25（面積≈0，不算） |
| 眼瞼穿入眼球（朝前皮膚點數；最深）| — | 64→64；R 0.80→1.69、L 0.78→2.39 mm（風險：左內眼角） |
| GLB 驗證 | — | 只改 POSITION／NORMAL；skins、animations 相同；寫回誤差 0 |

中線剖面：鼻樑 z1588 原 146.6／GLS 156.1／新 152.8；鼻尖 z1551 原 164.1／GLS 170.2／新 ~169；鼻底 z1542 原 164.8／GLS 157.2／新 ~158.7；嘴唇以下跟 GLS 差 ±0.5 mm。鼻樑比 GLS 低 3 mm 是把 GLS 在眼睛高度的淡出凹痕接平滑的結果。

**試過沒採用**（同一顆主角，數字都實測；參數掃描的 json 跑完已刪，用參數可重現）
| 做法 | 結果 | 不用的原因 |
|---|---|---|
| raw：直接用 GLS 位移，只局部平滑修翻面 | 翻面 0（動 1581 頂點）；粗糙度 P90 16.0／P99 40.9°；>60° 541；梯度最大 10.3；中線 1.60 | 摺疊還在，只是被抹開 |
| 去尖刺（門檻 1.5／1.0 mm）、Taubin 5 次、兩者合用 | 當離群 1774～2566 頂點（改變 P90 4.5～6.1 mm）；翻面停在 7～21 降不下去 | 問題是整片摺疊不是零星尖刺 |
| fit：位移向量加權平滑擬合（＋GLS 淡出除回去、Huber）λ 0.3～2 | 粗糙度 P90 12.2→10.9°；表面中位 0.34→0.69；中線 1.69→2.15 | 鼻樑兩側位移方向不同，平均會起皺 |
| fit＋GLS 翻面處 λ 加大到 10／30 | 粗糙度 8.0／7.2° 很乾淨；但鼻樑只剩一半（z1588 151.6 vs 156.1）、中線 3.4／4.2 | 抹掉 GLS 最大特徵 |
| fit 只擬合沿法線位移量（scalar）| 擬合後翻面 708／626／530 | 沿法線推在凹處本來就會摺（GLS 翻面的來源） |
| lap 不處理 GLS 翻面區 λ 1／5／20 | 翻面 126／114／27；粗糙度 11.0／10.6／10.4°；表面中位 0.22～0.38 | ICP 把頂點吸進摺疊 |
| lap＋翻面處加硬 ×4、15 回合 | 126→44 後回升到 59～103 | 不收斂 |
| lap，GLS 翻面區擴 2 圈權重 0、1 回合 | 翻面 8、粗糙度 7.06°（≈原本）；但鼻底保持原樣（z1542 164.4 vs GLS 157.2）、中線 3.02 | 鼻底整塊沒跟 |
| lap，擴 2 圈權重 0.02／0.05、λ 1／2 | 擬合後翻面 12～28、局部修正動 944～1737 頂點、粗糙度 8.8～10.0° | 比定案皺、修正範圍大 |

- **結論**：GLS 臉形可以直接換進主角網格，翻面 0、表面光滑度接近原主角（粗糙度 P90 8.4° vs 6.6°），跟 GLS 表面中位 0.3 mm；代價是 GLS 自己摺疊的地方（鼻底、鼻翼溝、內眼角）用周圍內插，不完全照 GLS。這支工具也可以接在 harmonic-transfer 後面修它 ~9% 的翻面（輸入換成它的頭頸網格位置）。
- **待確認**：貼膚色近拍看左眼內眼角（眼瞼穿入最深 2.4 mm）；three.js（tests/char-view.html）看 7 個動畫；工作區 01-hero.glb（新身體）要先被接受才能換。

### 6.7.1 半量版（50%）與鼻翼污塊（2026-12-13）
看完 100% 對照圖：鼻翼兩側深色污塊、臉變窄、眼變小，整體怪 → 使用者選「改成半量（50%）再看」。
- **工具新參數**：`--amount`（最終位移倍率，乘完再修翻面；附件、眼球、手機版用同一個最終位移所以同步）、`--tangent`（切向滑動倍率）、`--smooth_disp`（最終位移全臉平滑次數）；render／compose 加 `--rows`（多版本一起比，已算過的列不重算），compose 另出眼鼻近拍。
- **新量測工具** `src/face_gls_albedo_check.py`：身體網格正交投影光柵化，每像素取最前面三角形的 UV 讀膚色貼圖（不打光 albedo）＋用 GLB 的 NORMAL 做簡單打光（主光方位 −35°、仰角 30°）；指標：鼻翼區（|x| 8～26、z 1532～1566 mm）暗像素比例、跟原主角的 ΔE，鼻子區（|x| < 22、z 1530～1580）打光明暗高頻量 `shade_hf`（明暗 − σ1.5 mm 模糊的標準差 ×100）。
- **輸出**：`01-hero_gls50.glb`、`01-hero_gls50_m.glb`；`face_gls/01-hero_gls50_measure.json`、`_diff.png`、`01-hero_gls50_compare.jpg`（原主角｜50%｜100%，正面／3/4／側面）、`01-hero_gls50_closeup.jpg`（眼鼻近拍）、`albedo_check.json`＋`albedo_check_<版本>_<視角>_{albedo,lit}.png`。

| 項目（正面） | 原主角 | 100% | ★ 50% |
|---|---|---|---|
| 鼻子打光高頻 shade_hf | 3.84 | 4.47 | **3.95** |
| 鼻翼區貼圖暗像素比例（不打光） | 5.0% | 6.1% | 5.5% |
| 貼圖 ΔE 中位／P90（跟原主角同畫面格） | 0 | 1.89／5.31 | 1.51／3.75 |
| 鼻子區粗糙度 P90（°） | 9.35 | 10.97 | 10.07 |
| 全臉粗糙度 P90（核心區，°） | 6.6 | 8.4 | **6.9** |
| 翻面（倍率後） | — | 0 | 0（乘 0.5 後本來就 0，不用修；手機版 0） |
| 跟原主角沿法線範圍／|位移| P90 | — | −6.9～+8.3／4.0 mm | −3.4～+4.2／2.0 mm |
| 跟 GLS 表面（核心區）中位／P90 | — | 0.30／1.35 | 1.14／2.88（本來就只走一半） |
| 中線 RMS（新−GLS，沿法線） | 5.88（原−GLS） | 2.46 | 3.95 |

- **污塊原因**：不是貼圖跟著頂點滑走為主。不打光的貼圖投影幾乎看不出污塊（暗像素 5.0→6.1%）；打光後鼻翼兩側明暗分界線呈鋸齒／波浪 → 是形狀：GLS 在鼻子摺疊區被降權、由周圍內插補出來的起伏。50% 時起伏減半，高頻量 4.47→3.95（原本 3.84），已接近原主角。
- **試過沒採用**：
  - `--tangent 0`（只留沿原法線的位移，不切向滑動）：100% 版貼圖 ΔE 中位 1.89→1.35，但鼻子粗糙度 P90 10.97→**13.64°**、倍率後翻面 157 個要修，打光高頻反而 4.15（50%＋tangent 0）> 3.95（50%）→ 沿法線推在凹處會皺，不用。
  - `--smooth_disp` 10／30 次（50% 版）：鼻子高頻 3.95→3.94／3.91，幾乎沒差；100%＋30 次 4.47→4.11，還是比 50% 差 → 預設 0。
  - UV 重投影（把切向滑動算進 UV）：因為量出來貼圖滑動不是主因，沒做。
- **眼睛（50%）**：朝前眼瞼皮膚穿入眼球球面（點數／最深 mm／深度總和 mm）：

| 做法 | 左眼 | 右眼 |
|---|---|---|
| 原主角 | 64／0.77／46.8 | 64／0.80／48.2 |
| 100% | 64／2.39／47.9 | 64／1.69／41.7 |
| ★ 50% | 63／**1.50**／46.8 | 64／**1.12**／45.1 |
| 50%＋眼球往後 0.5 mm | 70／1.85／72.3（更糟） | 66／1.48／70.6 |
| 50%＋眼球往前 1.0 mm | 17／0.77／3.4 | 18／0.41／2.6 |
| 50%＋眼球縮 0.96 倍 | 42／0.79／3.8 | 22／0.41／2.3 |

  最深點在眼球中心外下後方（L 相對 +10.0, −11.4, −5.1 mm），不是內眼角；往後移只會更穿。50% 的深度總和已跟原本一樣，最深多 0.7 mm。要完全回到原本可再把眼球往前 1 mm 或縮 0.96 倍（還沒做）。

## 6.8 人形怪物用預設身體（工具化）（2026-12-13，只做實驗、沒換進遊戲）

使用者：「怪物的部分，人形的身體需要用預設好的建模的身體（主角的 MPFB2 寫實身體＋遊戲骨架）去改顏色或調整比例，做成工具，並記錄好實驗資料」。詳細：`assets/models/bench/methods/body-preset/SUMMARY.md`。

- **工具**：`assets/models/src_monsters/humanoid_from_body.py`（DGX：`bash assets/models/src_monsters/humanoid_dgx.sh <id,...>`）。設定檔 `humanoid_cfg/<id>.json`：MPFB 巨集＋targets（身高、肌肉、體重、手臂長…）→ 每個部位的粗細／世界軸縮放／頭部等比（骨頭權重混合）→ 拆成 glbmon 的部位節點（pelvis/body/head/arm/fore/leg/shin，樞紐在關節）→ 左邊減面、右邊鏡像（一定對稱）→ 用骨架擺姿勢（骨頭指向方向／駝背角度）→ 依條件分區上頂點色（皮膚、骨、布、金屬，發光區拆零件）→ 配件 `humanoid_cfg/<id>_acc.py`（從舊 `build_*.py` 搬，用身體錨點對位）→ 一個材質＋COLOR_0、無 UV／蒙皮／動畫軌的 GLB。建一隻約 3 秒。
- **哪些算人形**：skeleton、jiangshi、knight、mirror（概念圖是人形機械魔像）；golem 是岩塊魔像，不硬套（沒做）。
- **分數**（bench-1，`results/body-preset-final/`，現版 V0.3.7 → 新版）：skeleton 57.2 → **62.3**（+5.1）、jiangshi 66.6 → **69.1**（+2.5）、knight 55.5 → **66.8**（+11.3）、mirror 61.7 → **63.4**（+1.7）。三角形 713→893、634→877、2,338→2,551、476→660（都 ≤1.5 倍），材質／屬性跟現版一樣。
- **失敗與修正**：第 1 輪 jiangshi 60.8、knight 53.4 比現版低（knight 的劍沿腿垂下、盔甲太黑；jiangshi 袍子太窄、手臂太短、太藍）→ 姿勢、MPFB 手臂長度、袍子寬度、色階調整後才超過；Xvfb＋Workbench 預覽卡住 → 改 Cycles；盾刪頂點連蓋子一起刪掉 → 改縮角；劍尖碰地把整隻抬高 → 只看腳著地。
- **遊戲實測**（DGX `hand-variants-test/game-hb`，monswap-test.js）：15 種全部載入、錯誤 0、節點齊全、四種姿勢都會動、無 NaN；對照圖 `assets/models/bench/methods/body-preset/compare/<id>.jpg`。效能測試沒跑（三角形每隻多 180～240，著色器不變）。
- **取捨**：寫實人臉在低面數下，骷髏頭比較像乾屍頭；新版 arm_r＝角色自己的右手（跟概念圖一致，跟現版左右相反，動畫照名字所以正確）。
- **建議**：knight、skeleton、jiangshi 可換；mirror 差距 <3，先讓使用者看圖再決定；golem 不換。

### 6.8.1 解剖 ROM 修正（2026-12-13，只做實驗、沒換進遊戲）
使用者：「所有的人體結構，你都要按照生物學的骨骼這些去做編輯，避免出現不符合人體工學的姿勢（除非是特殊設計）」。詳細：`assets/models/bench/methods/body-preset/SUMMARY.md` 第 9 節。
- **工具** `assets/models/src_monsters/anat_rom.py`：ROM 表（AAOS 1965、Norkin & White 2016、Soucie 2011 的常用正常值，容許 5°）、肘只能往前彎／膝只能往後彎、武器握在拳心（握把距拳心 ≤5 cm、刃跟前臂延長線 10～110°、刃在拇指側）、盾綁前臂；靜態姿勢＋把 glbmon.js 人形動畫照抄成 Python 每格檢查。
- **違規數**（靜態＋握持＋動畫項目）：V0.3.7 舊模型 7、V0.3.8 現版 24（jiangshi 肘反向彎、knight／skeleton 劍沒握在手裡、盾歪）→ 第 3 版模型 6（剩下全是 glbmon 公式）→ **第 3 版＋glbmon `?anat=1` 0**。
- **glbmon 的公式本身有錯**（舊模型也有）：knight、skeleton 走路 `shin.rotation.x` 負號＝膝蓋反折 22～40°；skeleton 髖伸展 35°。修在 `fx3d/glbmon.js` 的旗標 `?anat=1`（預設關、其他怪物不動）。
- **工具新功能**：`humanoid_from_body.py` 的 `H.fist／H.grip／H.strap／H.frame_rot`（照 MPFB 骨頭放武器、盾），info.json 多輸出骨頭端點；jiangshi 設定檔 `special` 註明雙手平舉是設計。
- **分數**：skeleton 62.3→64.3、jiangshi 69.1→70.6、mirror 63.4→63.6、knight 66.8→62.8（劍握回手裡、盾綁前臂，剪影離概念圖遠一點；仍高於 V0.3.7 55.5）。
- **失敗**：第 2 版前臂橫在身前、盾朝正前、刃偏 40°，ROM 全過但 knight 52.7、skeleton 58.6；ROM 工具第一版誤判 5 種（低面稜柱量不到腳踝、藏起來的腿、平舉時外展投影、肘方向參考每格重算翻掉、盾心含符文）都已修。
- **遊戲內**（DGX game-hb2，`?anat=1`）：15 種載入、錯誤 0、四種姿勢節點數跟現版一樣；對照圖 `body-preset/rom/compare/<id>.jpg`。

## 6.9 由粗到細的定位點建模（coarse-to-fine）（2026-12-13，只做實驗、沒換進遊戲）

使用者看完 GLS 50% 版：「嘗試改成 先從幾個定位點出一個臉部模型 再慢慢細修，把它修到越來越像要的人的樣子」。主角暫不換。

- **工具**：`assets/models/chars/src/face_coarse2fine.py`（DGX face-more 容器、包 facemethods_run.sh；每顆頭約 15 秒）；點表 `src/face_coarse2fine_levels.json`。
  主角 GLB 用 `face_gls_apply.py apply --mode raw --max_ring 4`（新增 `--max_ring`：修翻面範圍上限）。
- **底版**：跟 GLS 同一個——工作區（未 commit）的 `01-hero.glb`（頭頸 6360 頂點）；標準答案用 ICT 中性頭 m00。不動拓樸／UV／骨架／權重。
- **做法**：每級的定位點 → 四張照片標點（點深度工具 labels.json）＋BA 相機 → 加權最小平方三角測量（每個觀測 σ、模型位置先驗 σ 4 mm、中線點 x＝0 σ 1 mm；主角側面照 σ ×2，因為審查說側面照偏約 6°）→ 每點 3D 目標＋共變異數
  → 殘差用零均值克利金（每點變異數當 nugget：不準的點自動少拉）變成 3D 位移場，前幾級的點當錨；「只准動區域」＝離本級點 2.5ℓ 內全動、3ℓ 外不動。
  - L1 大形 10 點（內外眼角、鼻尖、嘴角、下巴底、耳屏）ℓ 50、σf 4 mm
  - L2 五官 ＋12 點（鼻根、眉間、鼻下、鼻翼、上唇、口裂、下唇、頦唇溝、頦前、耳垂）ℓ 12、σf 3 mm
  - L3 剪影：側面中線剖面＋3/4 臉頰輪廓（face_more_krig 的測站）＋前兩級點當錨，只改 Y；之後局部修翻面
  - 沒用：眉毛、唇峰、下顎角、顴骨（模型沒有對應點）；眼瞼、瞳孔（標點本來就標為不準）。

**驗收組 v01～v04 平均**（L0＝中性模型；固定點沿真值法線；點重投影＝所有有對應的標點投回照片，mm）

| 級 | 固定點 中位／P90 | 中線 RMS | 正面深度 中位／P90／RMS | 點重投影 全部／還沒用的點 | 側面剪影 RMS | 3/4 輪廓 RMS | 翻面 | 粗糙度 P90 |
|---|---|---|---|---|---|---|---|---|
| L0 | 1.72／3.59 | 4.10 | 2.07／6.36／5.76 | 2.90／2.90 | 3.90 | 4.62 | 0 | 4.72° |
| L1 | 1.21／3.67 | 3.99 | 2.13／6.24／7.06 | 2.58／3.30 | 3.70 | 4.68 | 0 | 4.78° |
| L2 | 1.13／3.71 | 3.71 | 2.08／6.33／5.71 | 1.41／2.34 | 3.79 | 4.68 | 0 | 4.74° |
| L3 | 1.15／**3.42** | **2.02** | **1.75／4.42／5.05** | 1.38／2.32 | 0.68 | 1.35 | 0 | 5.37° |

- 每一級整體都在變準（中線 4.10→3.99→3.71→2.02、正面深度 P90 6.36→4.42）；L1 的正面深度 RMS 變差（5.76→7.06，大形對了但點與點之間還是中性臉）、L2 拉回。
- **比不上 GLS 融合**（0.76／2.19、1.36、1.11／2.85）：只用標點＋剪影，沒有 ict3dmm 那種整張臉的統計形狀。
- **Lee 掃描頭**：L1 固定點 2.47→1.54，但中線 3.92→4.82、L3 6.96；正面深度 4.29→5.00→4.75→4.50 → **停在 L1**（Lee 解出的相機基準偏 −4.4 mm，跟其他方法同一個問題）。

**主角**（照片 AI 生、互相不一致；沒有標準答案，只能量跟照片的一致性）

| 級 | 點重投影 全部（mm） | 側面剪影 RMS | 3/4 輪廓 RMS | 翻面（修後） | 粗糙度 P90（核心） | 鼻子打光鋸齒 | 沿法線位移 | 眼瞼穿入眼球 朝前點數／最深 R、L |
|---|---|---|---|---|---|---|---|---|
| 原主角 L0 | 5.38 | 8.41 | 8.96 | 0 | 12.6° | 3.84 | 0 | 64／0.80、64／0.77 |
| L1 | 4.16 | 7.49 | 9.11 | 0 | 12.8° | 3.60 | −9.3～+7.4 | 45／1.06、40／1.57 |
| ★ L2 | **2.33** | 6.87 | 9.11 | 1（0.063 mm² 細條） | 12.4° | **3.51** | −10.8～+7.1 | 50／1.01、37／1.64 |
| L3 | 3.28 | **3.44** | 6.01 | 2（同上細條） | 13.1° | 3.98 | −10.6～+12.0 | 46／0.96、38／1.79 |

- **停在 L2**：L3 把剪影對好了（側面 6.87→3.44），但點重投影回升（2.33→3.28）——主角側面照的剪影跟其他照片的標點互相矛盾（側面照偏約 6°）。依「不再下降就停」→ `01-hero_c2f.glb`＝L2（另存 `01-hero_c2f1/2/3.glb`、`_m` 手機版都有，手機版翻面 0）。
- 鼻子打光鋸齒（face_gls_albedo_check `shade_hf`）：L2 3.51 比原主角 3.84、GLS 50% 3.95 都平滑；L3 回到 3.98。
- 主角跟照片本來就差很多：L1 就要動 −9～+7 mm，跟 GLS 的 ±12 mm 同等級。

**試過沒採用**（調整組 t01～t08，最後一級）
| 變體 | 固定點 中位／P90 | 中線 | 正面深度 中位／P90 | 翻面 | 結論 |
|---|---|---|---|---|---|
| A 起始（L1 ℓ35 σf6、先驗 8 mm、L3 不加錨不修翻面） | 1.22／4.21 | 2.94 | 1.91／5.18 | 172 | L3 唇縫、鼻孔翻面 |
| B L1 ℓ50 σf4 | 1.16／3.99 | 2.94 | 1.90／5.08 | 171 | 較好 → 採用 |
| C 拿掉耳屏 | 1.28／4.46 | 2.94 | 1.91／5.17 | 177 | 耳屏不準但拿掉更差（臉寬、深度沒定位） |
| D 先驗 4 mm | 1.20／4.22 | 2.94 | 1.86／5.11 | 167 | 較好 → 採用 |
| E L2 ℓ8 σf2（更局部） | 1.26／4.54 | 2.93 | 1.90／5.16 | 172 | 更差 |
| F＝B＋D＋L3 後修翻面 | 1.07／4.12 | 2.93 | 1.86／5.01 | 0 | 驗證點重投影 2.10 |
| ★ G＝F＋L3 加錨 | 1.09／4.32 | 2.91 | 1.88／5.03 | 0 | 驗證點重投影 1.92（L3 不再把點拉走）→ 定案 |
| H D＋L3 加錨（L1 ℓ35） | 1.15／4.42 | 2.91 | 1.88／5.11 | 0 | 比 G 差 |
- 修翻面擴到 30 圈可以讓主角最後 1～2 個細條翻面變 0，但位移被改掉最多 13 mm（P90 3.8 mm）→ 不用，上限 4 圈，留下 1～2 個 0.063 mm² 細條（鼻孔、嘴角，看不到）。
- **輸出**：`assets/models/chars/01-hero_c2f.glb`（＝L2）、`01-hero_c2f1/2/3.glb`＋`_m`；`face_coarse2fine/`：`dgx_out/`（hero_L0～L3.npz、hero.json、eval_test／lee／tA～tH.json、levels.json）、`01-hero_c2f*_measure.json`、`albedo_check.json`、`01-hero_c2f<k>_compare.jpg`／`_closeup.jpg`（原主角 vs 第 k 級，三視角／眼鼻近拍）、`01-hero_c2f_evolution_compare.jpg`／`_closeup.jpg`（原主角＋L1～L3 逐級演進總圖）、`skin/`。
- **重跑**：`cd ~/projects/face-more && ~/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8 /fm/src/face_coarse2fine.py gt --set test`（`--heads lee`、`hero` 同理）；本機 `python -X utf8 src/face_gls_apply.py apply --id 01-hero --gls face_coarse2fine/dgx_out/hero_L2.npz --mode raw --max_ring 4 --maxit 100 --suffix _c2f --out face_coarse2fine`。

### 6.9.1 半臉建模＋鏡像（--half）（2026-12-13，**進行中、未完成**）
使用者：「在製作的時候可以先製作某一半邊的臉，並且讓另一邊與這一面的臉直接用鏡像的方式做出來」。主角不換。
- **已做**：`face_coarse2fine.py` 加 `--half auto|R|L`、`--fuse 1`（另一半同名點鏡射過來反變異數合併）、`--mirror_floor`、`sym` 子指令（任一主角結果整臉鏡像）。
  對稱面用成對點＋中線點估（不假設 x＝0）；選半邊＝成對點三角測量不確定度加總較小的一邊；底網格左右對應用頂點對，找不到的用鏡像位置最近三角形重心座標（> 1 mm 的保持原位）；中線頂點投影到對稱面上。
- **估出的對稱面**：驗收組 v01～v04 傾斜 0.88／0.22／0.28／0.38°、臉中央 x 偏 +0.32／+0.14／+0.08／−0.09 mm；Lee 1.25°、+0.41 mm；主角 0.22°、−0.07 mm。四顆＋Lee＋主角都選**右半邊**（σ 加總 主角 15.1 vs 左 17.6，差在耳屏、耳垂、嘴角）。
- **對應**：ICT m00 26714 對、5 個找不到；主角頭頸只有 2504 對、3856 個要用重心座標（主角網格經過雕刻已不對稱）。
- **驗收組 v01～v04（最後一級 L3）**：固定點 中位／P90、中線、正面深度 中位／P90／RMS、翻面
  - 原本非對稱：1.15／3.42、2.02、1.75／4.42／5.05、0
  - 半臉鏡像 H：0.71／3.39、2.02、1.82／4.49／4.78、7
  - ★ 半臉＋鏡射合併 HF：**0.70／2.52**、2.02、1.81／4.35／5.34、14（L2 已到 0.86／2.69）
  - 鏡像下限（真值頭自己鏡像，自然不對稱造成的誤差）：0.04／1.01、0.23、0.01／0.91／1.73 → 鏡像本身的代價約 P90 1 mm。
- **Lee**：H L2 固定點 1.59（非對稱 1.85），L3 一樣變差（中線 6.94，相機基準問題）；HF L2 1.59／3.51。鏡像下限 0.16／0.99、中線 0.36。
- **主角 HF**（點重投影 全部 mm／側面剪影／3/4 輪廓／翻面 GLB 修後／鼻子鋸齒／眼瞼穿入 R、L 點數／最深）：
  - L1 4.25／7.07／8.84／0／3.55／54／1.43、46／1.40
  - L2 2.49／6.62／8.84／0（鏡像後 97 個，修 246 頂點，最多改 3.6 mm）／3.83／56／1.42、47／1.39
  - L3 3.29／3.39／6.91／3（修不掉，範圍上限 4 圈）／3.61／55／1.35、49／1.31
  - 非對稱 c2f L2 對照：2.33、鼻子鋸齒 3.51；GLS 50% 鏡像版（gls50h）：翻面 0、鋸齒 3.87（50% 原 3.95）、眼瞼 65／1.52、63／1.50。
- **輸出（已有）**：`01-hero_c2fh1/2/3.glb`（＋_m）、`01-hero_c2fh.glb`（＝HF L2）、`01-hero_gls50h.glb`（＋_m）；`face_coarse2fine/dgx_out/`（eval_testH／testHF／leeH／leeHF.json、hero_H／HF.json、hero_L*_H／HF.npz、hero_gls50_sym.npz／json）、`face_coarse2fine/01-hero_c2fh*_measure.json`、`albedo_check_half.json`。
- **失敗／問題**：主角網格本身不對稱，鏡像後 L2 翻面 97 個（L3 前沒有修翻面步驟，靠 face_gls_apply 修）；L3 留 3 個翻面。
- **還沒做**：主角每級對照圖＋眼鼻近拍（原主角｜c2f L2｜c2fh L1～L3｜gls50h，要算 12 張圖約 40 分鐘）；L1／L2 鏡像後也加修翻面；調整組 t01～t08 上調參；METHOD／MEASURES 追加半臉一節；決定停在哪一級（依點重投影是 L2）。

---

## 6.11 臉形微調工具（下巴長短、臉圓度）（2026-12-14，只做候選、沒換進遊戲）
使用者看了主角新臉（半臉＋鏡像 L2，工作區 `01-hero.glb`＝`01-hero_c2fh2.glb`）：「主角的我覺得現在不太好看，需要改成下巴再短一點，然後臉稍微圓一點的」。
- **工具**：`assets/models/chars/src/face_shape_adjust.py`（`apply`／`measure`／`render`／`compose`／`ingame`），遊戲開場近拍 `tests/face-shape-title.js`。做法、參數、坑見 METHOD 第 18 節，量法見 MEASURES「FS」節。
  - 自動定位點（中線上包絡剖面＋水平切片）→ 每個參數一塊 smoothstep 區域權重 → 眼／鼻／嘴保護遮罩 → 位移平滑 6 次 → 交給 `face_gls_apply.apply_full`（--mode raw）＋`apply_mobile`（附件、眼球、手機版、只寫 POSITION／NORMAL）。
  - `--chin_len`（mm，負＝頦部整塊上移、下唇到頦部的軟組織壓縮，嘴不動）；`--round` 0～1 ＝ `--jaw_width` 6×（下顎角／咬肌水平外擴，每邊）＋`--cheek` 3×（顴下凹陷沿平滑法線外鼓）＋`--chin_width` 2×；另有 `--zygo`、`--chin_proj`（預設 0）。
- **現在的主角（修前）**：n 1586.6、sn 1536.1、sto 1506.7、li 1501.9、me 1465.1 mm；sn–me 71.0、sto–me 41.6、sn–sto 29.4、n–me 121.5；顴寬 148.0、鼻下 125.3、口裂高度 100.4、下巴中段 60.9、下巴（me+8）38.8 mm；臉長寬比 0.821、下臉寬比 0.411。
- **候選**（輸出 `assets/models/chars/01-hero_fsA～D.glb`＋`_m.glb`，量測 `face_shape/01-hero_fs?_measure.json`、差異圖 `_diff.png`）：

| 候選 | 參數（下巴／下顎每邊／臉頰／下巴寬每邊 mm） | sn–me | n–me | 臉長寬比 | 寬度變化 鼻下／口裂／下巴中段／下巴 | 下臉寬比 | 翻面（桌機／手機） |
|---|---|---|---|---|---|---|---|
| 現在 | — | 71.0 | 121.5 | 0.821 | — | 0.411 | — |
| A 下巴−3 圓0.3 | −3／1.8／0.9／0.6 | 68.0 | 118.5 | 0.801 | +1.4／+2.6／+3.2／+2.0 | 0.433 | 0／0 |
| B 下巴−5 圓0.5 | −5／3.0／1.5／1.0 | 66.1 | 116.6 | 0.788 | +2.3／+4.4／+5.6／+3.4 | 0.449 | 0／0 |
| C 下巴−7 圓0.5 | −7／3.0／1.5／1.0 | 64.1 | 114.6 | 0.774 | +2.3／+4.4／+6.9／+4.4 | 0.458 | 0／0 |
| D 下巴−5 圓0.8 | −5／4.8／2.4／1.6 | 66.1 | 116.6 | 0.788 | +3.7／+7.1／+7.3／+4.5 | 0.460 | 0／0 |

  （寬度是在修後的相對高度量；下巴變短後同一絕對高度的下巴寬會變窄，json 的 `widths_same_z` 也有記。）
- **共同驗證**：sn–sto（上唇）、n–sn 變化 0.00；顴寬變化 ≤ 0.02 mm；五官最大位移（D）眼周 0.005、鼻 0.16、嘴 0.23 mm；眼球平移 0、眼瞼穿入不變（1.42／1.39 mm）；
  翻面修正前就是 0（位移場本身沒摺）；粗糙度 P90 11.7→11.6°；位移梯度 P99 ≤ 0.12；GLB 只改 POSITION／NORMAL、動畫與骨架相同；手機版跟桌機最終表面 P90 0.11 mm、量到的 sn–me 變化差 < 0.15 mm。
  附件：頭髮最多跟著動 0.35～0.93 mm、襯衫領 0.14～0.38 mm；耳前皮膚（耳屏前方）最多 1.5 mm（D），耳朵本身不動；脖子最多 0.75 mm。
- **圖**：Blender 對照 `face_shape/01-hero_face_shape_compare.jpg`（現在｜A｜B｜C｜D × 正面／3/4／側面；「現在」那列直接用 `face_coarse2fine/skin/gls__c2fh2__*`，同一顆模型、同設定）、近拍 `_closeup.jpg`；
  遊戲開場（three.js、動漫風 toon 材質）近拍 `face_shape/01-hero_face_shape_ingame.jpg`（各張開場動畫凍結時間點不同，頭的角度差一點）。
- **失敗／注意**：舊點表 model_points.json 是改臉前的（me 1476、瞳孔 1597.5，現在 me 1465、眼球中心 1585）→ 改自動找點；0.5 mm 一格的剖面會抓到嘴裡的點（sn、sto 錯 8 mm）→ 上包絡；
  口裂以下的臉寬會量到脖子 → 限制在中線前緣往後 45／30 mm；第一版圓度倍率（4／2.5／1.5×）圓度 0.5 只寬 2.9 mm，看不太出來 → 加大到 6／3／2×。
- **待使用者決定**：選哪一個（或再調參數，例如 B 的下巴＋D 的圓度）→ 換進 `01-hero.glb`／`_m` 前要先問。

## 6.12 盔甲貼合（工具化）（2026-12-14，輸出另存 `_armor.glb`、沒換進遊戲）
使用者規則：「大部分人體如果有穿盔甲的話，是盔甲包覆在身體外，所以要比較寬一點」。
- **工具**：`assets/models/src_char/armor_fit.py`（`audit`／`fix`／`all`，純 numpy＋scipy，不開 Blender）＋規則表 `armor_rules.json`（甲片種類門檻、每個模型的皮膚／內層／甲片、現實來源）。
- **量法**：盔甲頂點到身體表面的有向距離（精確點到三角形，穿進＝負）；甲片內面要 ≥ 內襯、外面要 ≥ 內襯＋甲厚；懸空＝離身體／內層／其他甲片 > 3 cm；內層穿出＝內層頂點往身體裡射線打到甲片外面；寬度＝骨頭切片（肩、胸、腰寬厚，上臂、前臂、大腿、小腿外半徑）；動畫每段抽 6 格（人物＝GLB 骨架動畫，怪物＝anat_rom 照抄的 glbmon 程序動畫）。
- **門檻（現實）**：板甲鋼 1～2 mm（Williams《The Knight and the Blast Furnace》；複製品 1.2～1.6 mm）＋gambeson 內襯 ≥1 cm（歷史 18～30 層亞麻，複製品 1～1.2 cm）；鎖子甲整片約 3 mm（環線徑 1.0～1.6 mm）；皮甲 4～6 mm（13～15 oz 皮革）；頭盔 2 mm＋內襯帽 1 cm；甲疊甲（knight）≥ 一片甲＋1 mm。對已經是內襯的衣物（gambeson、褲子）只要 ≥ 甲厚＋2 mm。來源全列在工具檔頭。
- **哪些模型有盔甲**：人物 13 守衛（胸甲、肩甲、護臂、膝甲＝鋼板，鎖子甲）、20 戰士（胸甲、肩甲、護臂、膝甲）、07 酒館、16 情侶男（皮護腕）；人形怪物 knight（身體本身塗成甲＋肩甲、護手、膝甲、腰帶、鎖子裙、腿甲、頭盔）、skeleton（頭盔）。jiangshi 沒有；mirror 的鏡片不是盔甲（只報告）；其他人物的 steel／iron 材質是工具、飾品。
- **重要發現**：人物皮膚在衣服下面被刪掉（守衛、戰士的 body 只剩頭頸手）→ 參考面改用內層衣物。戰士的 gambeson 是長外套、下襬蓋到膝蓋 → 膝甲只能壓在褲子＋靴子上（規則表 pieces 的 under）。

結果（穿透％／間隙不足％／最小間隙 cm／內層穿出點數／動畫平均穿透％（最大格））：

| 模型 | 修前 | 修後 |
|---|---|---|
| 13-guard | 12.9／14.8／−5.47／59／18.9（47） | **0.0／0.0／+0.03／0／0.9（9）** |
| 13-guard_m | 13.6／16.1／−5.70／23／15.0（44） | 0.0／0.0／+0.05／0／1.5（9） |
| 20-coop-warrior | 24.7／25.7／−5.61／30／33.8（71） | **0.0／0.0／+0.03／0／0.8（10）** |
| 20-coop-warrior_m | 33.7／34.7／−5.82／17／32.9（71） | 0.0／0.0／+0.04／0／0.9（10） |
| knight | 34.0／40.3／−6.00／266／28.5（47） | **0.0／0.1／+0.25／10／1.6（30）** |
| 16-couple-man_m（手機版護腕 1 點） | 0.6／0.6／−5.84／0／0.6 | 0.0／0.0／+0.49／0／0.0 |
| 07-tavern、16-couple-man、skeleton | 已合格（最小間隙 +0.77／+0.47／+0.49 cm） | 不用修 |
| mirror（鏡片，不是盔甲） | 31.5％ 嵌進身體、肩上兩片懸空 5 cm | 只報告 |

- 各甲片（修前→修後靜態穿透、動畫平均）：守衛肩甲 24→0％、動畫 20～27→0～2％；膝甲 46→0％、40→0.6～1.6％；鎖子甲 20→0％。戰士護臂 70→0％、動畫 70→0.5％；肩甲 20→0％；膝甲 33→0％、28→0％。knight 肩甲 30～41→0％、動畫 22～36→0.4～4.9％；膝甲 47→0％；腰帶 63→0％；腿甲 47～53→0％（動畫最大格 30％：走路／攻擊時大腿往前擺穿過剛體腿甲，程序動畫沒辦法讓腿甲跟著掀，要改 glbmon 才能解）。
- 寬度（每邊加寬 cm，修前→修後）：守衛肩 1.9→2.8、上臂 1.6→1.9、大腿 0.1→0.5；戰士肩 2.3→3.1、前臂 1.7→3.2、小腿 1.9→2.7。knight 身體本身相對裸身體（knight.json ops 推回）胸 +1.2～2.5、腰 +1.5～1.7、上臂 +5.2、前臂 +3.2～3.7、小腿 +1.4 → 都 ≥1.15（內襯＋甲厚），身體寬度本來就夠，只是配件甲片穿進身體。胸寬只多 0.3～0.5 cm：腋下是胸甲開口（現實也是），不算違規。
- 蒙皮：守衛胸甲、肩甲、膝甲改抄最近內層權重後動畫穿透下降（例：膝甲 10→1.1％）才採用；戰士只有肩甲採用；左右成對一起換。
- **守衛手臂外側的棕色方塊**：是 `13-guard.glb` 手套（guard13_gloves，M_glove）每邊 5 小塊、共 103 個頂點有 50％ 權重掛在不會動的 `Root` 骨 → 手臂放下時這些頂點停在 T／A 姿勢跟手臂中間（idle 時離中線 0.33～0.41 m、高 0.94～1.03 m），不是 town.js 的舊人形沒藏。`root_fix` 拿掉 Root 權重後手套範圍 ±0.41→±0.29 m，方塊消失。
  另外掃描所有人物：01、03～06、09～17、19～22 的褲子／襯衫／背心也有 50～170 個頂點掛 Root（最多 0.34～0.47），走路時會拖在後面 → 是角色產線的通病，這次沒動（只修了守衛手套）。
- anat_rom（knight_armor.glb，--anat）：靜態 0、動畫 0、握持 1（劍握把離拳心 9.4 cm）——原本 knight.glb 就是 9.5 cm 的同一項，不是這次造成的。
- **對照圖**（修前｜修後，正面、側面、動作一格、肩部近照；three.js 0.170 無頭瀏覽器算圖）：scratchpad `armor/13-guard_修前修後.jpg`、`20-coop-warrior_修前修後.jpg`、`knight_修前修後.jpg`。
- **失敗做法**：整片甲片沿法線等距 offset（曲率大處自交）；只量頂點距離（低面數怪物正負號錯）；全部甲片共用同一組內層（戰士膝甲被推 16 cm）；第二次推出時對稱步驟丟掉第一次的位移（戰士修完幾乎沒變）；用開放邊界判斷「蓋住」（封閉甲片沒有開放邊界）。細節在工具檔頭。
- **輸出（都沒換進遊戲、原檔沒動）**：`assets/models/chars/13-guard_armor.glb`、`13-guard_m_armor.glb`、`20-coop-warrior_armor.glb`、`20-coop-warrior_m_armor.glb`、`16-couple-man_m_armor.glb`、`assets/models/knight_armor.glb`。要換進遊戲需要使用者看過對照圖。


## 6.10 全人物半臉鏡像（人物 03～22，2026-12-14，只做實驗、沒換進遊戲）

使用者：「用主角定案的臉部方法『先定位點、逐級細修＋半臉＋鏡像』（停在 L2），替人物 03～22 做『高』畫質的寫實臉」。使用者看圖同意前不換原檔。

- **工具**：新增 `assets/models/chars/src/face_c2f_npc.py`（prep／grid／labels／solve／apply／finish；用法與失敗做法在檔頭）。直接呼叫 `face_coarse2fine.run_levels`（`--half auto --fuse 1`、先驗 4 mm、側面 σ×2、只跑 L1、L2）、`face_pointdepth.ba`（主角 r02 同預設），不改這兩支（主角結果不受影響）。GLB 用 `face_gls_apply.py apply --mode raw --max_ring 4 --maxit 100`。算圖在 DGX `sword-chars-blender`（`/work/c2fh_npc/render_npc.sh`，Cycles 1000 px／128 samples，每人 6 張約 80～100 秒）。
- **跟主角不同的地方**：
  1. 模型點：主角來自 probe，其他人物沒有 → 在各人物網格上用幾何規則找同名 22 點（MEASURES CF6），每人看 `mp_front.png`／`mp_side.png`。主角與人物、人物之間的 UV／頂點都不同（UV 重合 < 1%），不能轉移。
  2. 工作座標：瞳孔搬到主角位置（off＝(0, 144.5−瞳孔y, 1597.5−瞳孔z)），點深度工具寫死的投影中心 C0、深度格、角度先驗照用；小孩 14 平移 438 mm。輸出再搬回原座標。
  3. 標點：實作者看 4 張照片的放大格線圖標（每人 52～56 個觀測），疊圖檢查後修正（MEASURES CF7）。眼鏡、鬍子、瀏海遮住的點加大 σ 或不標；側面剪影非皮膚的列不用（`sil_bad`、有鬍子 `--sil nose`）。
- **全部 20 人完成、沒有失敗**。點重投影（所有有對應的標點投回照片的誤差，mm）每人每級都下降：平均 L0 4.90 → L1 3.62 → L2 2.37。GLB 翻面全部修到 0（桌機＋手機）。

| 人物 | 頭頸頂點 | 點重投影 L0 → L1 → L2（mm） | 半邊 | GLB 翻面 修前→後（手機） | 位移 P90／最大（mm） | BA 對齊殘差（mm） | 遮擋／問題 |
|---|---|---|---|---|---|---|---|
| 03-fiancee | 4631 | 5.19 → 3.58 → 2.37 | R | 2 → 0（手機 0） | 9.4／15.0 | 2.03 | 頭髮塞耳後、兩耳可見；無遮擋 |
| 04-baker | 4501 | 5.15 → 3.13 → 2.17 | R | 8 → 0（手機 0） | 7.4／9.2 | 3.19 | 八字鬍＋下巴鬍（剪影只到鼻下、me σ20～25）；胖臉 me 用斜率規則 |
| 05-flower-girl | 4628 | 5.15 → 3.62 → 2.43 | R | 0 → 0（手機 0） | 10.1／12.2 | 2.31 | 無遮擋 |
| 06-crafter | 4407 | 6.45 → 3.97 → 2.31 | R | 2 → 0（手機 0） | 10.4／12.8 | 4.52 | 圓框眼鏡（眼角 σ10、側面鏡片列不用）＋白鬍（剪影只到鼻下）；胖臉 me 規則 |
| 07-tavern | 4719 | 4.91 → 3.80 → 2.79 | R | 0 → 0（手機 0） | 6.4／8.3 | 3.36 | 四張都略帶微笑；胖臉 me 規則 |
| 08-tailor | 4487 | 4.63 → 3.47 → 2.09 | R | 0 → 0（手機 0） | 9.5／12.6 | 2.27 | 無遮擋 |
| 09-bookseller | 4264 | 4.30 → 3.28 → 1.91 | R | 0 → 0（手機 0） | 7.9／12.4 | 3.07 | 圓框眼鏡（σ10、側面鏡片列不用）；第一次算圖整隻被藏（HIDE bug，已修） |
| 10-blacksmith | 4445 | 4.10 → 3.35 → 2.29 | R | 2 → 0（手機 0） | 3.8／5.4 | 3.25 | 滿臉鬍（嘴角 σ12、me σ25、剪影只到鼻下） |
| 11-herbalist | 4588 | 4.06 → 3.12 → 2.00 | R | 0 → 0（手機 0） | 5.1／11.9 | 2.76 | 細紋多；胖臉 me 規則 |
| 12-fruit-seller | 4450 | 5.90 → 3.82 → 2.79 | R | 1 → 0（手機 0） | 8.8／11.2 | 3.32 | 八字鬍＋山羊鬍（剪影只到鼻下）；胖臉 me 規則 |
| 13-guard | 4165 | 4.25 → 3.23 → 2.13 | R | 2 → 0（手機 0） | 8.5／10.6 | 3.35 | 身體網格只剩頭頸（4165 頂點全在頭頸） |
| 14-kid | 4604 | 6.19 → 4.09 → 2.48 | R | 12 → 0（手機 0） | 11.7／13.8 | 5.10 | 花冠；小孩（工作座標平移 438 mm）；BA 對齊殘差 5.1 mm；L2 小三角翻面 12（GLB 修到 0） |
| 15-musician | 4523 | 4.04 → 3.56 → 2.13 | R | 0 → 0（手機 0） | 3.4／9.5 | 3.07 | 細八字鬍＋小山羊鬍（剪影只到鼻下） |
| 16-couple-man | 4252 | 5.02 → 4.15 → 2.68 | R | 8 → 0（手機 0） | 6.5／10.3 | 3.48 | 側面瀏海蓋眉（g 只標 v）；q34R 耳朵在畫面邊（耳屏 σ14） |
| 17-couple-woman | 4631 | 5.42 → 4.03 → 2.72 | R | 0 → 0（手機 0） | 8.7／13.0 | 2.75 | 側面瀏海碰額頭（g 只標 v）；髮夾位置不一致（不標） |
| 18-granny | 4567 | 6.47 → 3.73 → 2.63 | R | 20 → 0（手機 0） | 10.4／17.8 | 5.56 | 微笑、深皺紋；胖臉 me 規則；BA 對齊殘差 5.6 mm；L2 小三角翻面 20（GLB 修到 0） |
| 19-coop-mage | 4219 | 4.46 → 3.57 → 2.40 | R | 1 → 0（手機 0） | 3.8／7.1 | 2.91 | 短鬍＋八字鬍（剪影只到鼻下） |
| 20-coop-warrior | 4362 | 3.88 → 3.49 → 2.31 | R | 1 → 0（手機 0） | 3.1／9.3 | 3.32 | 瀏海貼眉（側面 g 不標、nasion 只標 v） |
| 21-coop-swordmaster | 4332 | 4.09 → 3.84 → 2.50 | R | 0 → 0（手機 0） | 2.4／10.6 | 2.93 | 鬢角細髮擋耳前（耳屏 σ14）；第一次算圖整隻被藏（HIDE bug，已修） |
| 22-coop-villager | 4318 | 4.33 → 3.67 → 2.32 | R | 0 → 0（手機 0） | 3.9／11.2 | 3.32 | 瀏海貼眉（側面 g 不標、nasion 只標 v） |

- **試過、改掉的**（都有實測）：ala 高度範圍太寬 → 04 選到鼻翼根部、BA 對齊殘差 10.8 mm（改 sn＋0.3～0.7 鼻高後 3.4）；pg／sl 用區間 Y 極值 → 下巴後縮的臉兩點重疊；me 備用規則「往下最快往後縮」→ 18 的 me 選在下巴底面深處（比 pg 後 25 mm），c2f 把下巴底往前拉 23 mm（改斜率 1.5 規則後最大位移 17.8 mm 在耳朵、不在下巴）；`face_skin_render.py` 配件隱藏用子字串 → 09（books09_）、21（swordm21_）整隻被藏、算出空白圖（改成只比對前綴後面）。
- **觀察**：每人最大位移都在耳朵（照片的耳屏／耳垂比模型低、往內 10～15 mm；03 耳垂往內 14 mm），跟主角「耳垂 Δz +13」同類；耳朵大多被頭髮蓋住，看圖沒有明顯變形。L1 大形一次就要動整顆頭（頭頸位移 P90 2.4～11.7 mm，頭髮、配件跟著頭皮走）。BA 側面相機 yaw 70～82°（照片說 90°，主角也是 77°，同一個現象）。
- **輸出**：`assets/models/chars/<id>_c2fh.glb`／`_c2fh_m.glb`（＝L2，原 `<id>.glb` 沒動）、`<id>_c2fh2.glb`／`_m`（同一份，對照圖用）；`face_coarse2fine/<id>_c2fh2_measure.json`（GLB 量測＋`c2f_npc`：每級點誤差、BA、標點數）、`<id>_c2fh2_diff.png`、`<id>_c2fh_final_compare.jpg`（原本｜新臉，正面／3/4／側面）、`<id>_c2fh_final_closeup.jpg`（眼鼻近拍）；`face_coarse2fine/npc/<id>/`（head.npz、probe_base.npz、model_points.json、clicks／labels.json、cameras.json、ba.json、c2f.json、L0～L2.npz、mp_*.png、grid_*.jpg、lab_*.jpg、skin/）。
- **重跑**：`python -X utf8 src/face_c2f_npc.py prep|labels|solve|apply|finish --id <id>`（solve 的 `--sil` 照 clicks 的 "sil"）；算圖見工具檔頭。
- **還沒做**：使用者看圖決定要不要換進遊戲（換的話 `fx3d/chars.js` 載入名稱改 `_c2fh` 或改名覆蓋）；L3 剪影級沒做（照主角停 L2）；眼瞼穿入眼球、鼻子打光鋸齒沒有逐人量（主角才有量）。

---

## 7. 檔案地圖

### 7.1 本機（專案內）
| 類別 | 位置 |
|---|---|
| 這份總紀錄、重新蒐集程式 | `docs/experiments/MODELING_EXPERIMENTS.md`、`docs/experiments/collect.py` |
| scratchpad 備份（會被清掉所以複製） | `docs/experiments/scratch_backup/`：`face_methods_results.md`（數字紀錄）、`facesite/`（網站 index.html、methods.json、img/ 所有臉部方法圖）、`modelsite/img/`（怪物／場景 6 種方法的三格圖＋步驟圖，152 張）、`charsite/`（人物對照網頁）、`method_brief.txt`（臉部方法 agent 共同規則）、`model_brief.txt`（怪物／場景 agent 共同規則）、`local_run.py`、`laptop_guard.py`、`agent_watchdog.py`、`user_msgs.txt` |
| 臉部方法調查 | `fm/SURVEY.txt`（第 1 輪前 3 種）、`fm/CANDIDATES.md`（地理 20 項）、`fm/SURVEY2.md`（其他領域 47 項＋第 4 節實作結果） |
| 臉部方法資料 | `fm/<key>/`（NOTES.txt、eval json、hero 結果）；`fm/<key>/dgx_out/`（2026-12-12 從 DGX 複製回來的） |
| 舊方法 | `chars/face_sketch/`、`face_contour/`、`face_depth/`、`face_3dgen/`、`face_pointdepth/`（含 `gt/GT_LOG.txt`）、`face_slice/`、`face_skin/`、`face_loop/LOG.md`、`body_measure/` |
| 程式 | `src/face_more_*.py`（共用 `face_more_gt.py`、`face_more_lee.py`、`face_more_rimkit.py`、`face_more_sections.py`、`face_more_assim5.py`）、`src/face_slice.py`、`face_pointdepth*.py`、`face_contour*.py`、`face_depth.py`、`face_wrap3d*.py`、`face_skin_render.py` |
| 網頁圖 | 臉部 `img/<key>_proc.jpg`（過程）、`img/<key>_skin.jpg`（主角貼膚色三視角）；網站 https://claude.ai/artifact/6MdR4PzpEtckkhNYsUtisn ；怪物／場景 `mimg/<key>_<id>.jpg`（概念圖｜原模型｜新模型）、`mimg/<key>_proc.jpg`（`mimg/`＝`docs/experiments/scratch_backup/modelsite/img/`） |
| 怪物／場景 | `assets/models/bench/`（README.md、BASELINE.md、bench_score.py、dgx.sh、views.json、ref/、img/、results/baseline、results/repeat、results/<tag>/、methods/<key>/（NOTES.md、新模型 GLB、src/、工作檔）） |
| 日誌 | `docs/worklog/2026-12-11.md`、`2026-12-12.md`、`docs/REQUESTS.md`、`docs/VERSIONS.md` |

### 7.2 DGX（`ssh dgx`；規則 `dgx:~/projects/CLAUDE.md`）
2026-12-12 22:40 清點（只讀，沒有刪任何東西）：

| 位置 | 大小 | 內容 |
|---|---|---|
| `~/projects/facemethods_run.sh` | — | 重任務排隊包裝（最多 4 個、可用記憶體 ≥30 GB、負載 <18） |
| `~/projects/face-more/` | 483 MB | compose 服務 `fm`（CPU 輕容器）；`work/src/`（程式複本）、`work/out/<key>/`（各方法輸出，見下表）、`work/*.log`、`work/ict_basis.npz`（17 MB）、`work/lee_gt/`、`work/hero/`（13 MB） |
| `~/projects/face-groundtruth/` | 248 MB | `ict/`（ICT-FaceKit，247 MB）、`lee/`（LeePerrySmith） |
| `~/projects/face-pointdepth/` | 16 KB | compose 設定（資料在 sword-chars-blender/workspace/pointdepth） |
| `~/projects/mono-depth/` | 33 MB | 單眼深度 compose＋data |
| `~/projects/sword-chars-blender/workspace/` | 數 GB | Blender 工作區：`pointdepth`（313 MB，標準答案算圖 gt_work）、`faceslice`、`faceskin`（75 MB）、`facemore`（79 MB，第 1、2 批算圖）、`facemore_sh`（71 MB）、`fm_bt`、`featcurve`、`facelev`、`faceinterp`、`facebundle`、`pn_skin`、`lf_skin`、`nc_skin`、`cf_skin`、`faceskin_hillshade`、`contour`（1.1 GB）、`gen3d`（1.3 GB）、`c2a`／`c2b`（~1 GB）、`calib`、`hero01`、`s6ref`、`laneA`／`laneB`（人物建模） |
| `~/projects/sword-bench/` | 343 MB（12-12 22:40 時） | bench compose；`workspace/assets/models/bench/`（results/、methods/<key>/；各方法的最終結果都已拉回本機，只有 skyline-layout 的 forest2 參數搜尋各組 GLB 只留在 DGX `methods/skyline-layout/forest/`） |
| `~/projects/sword-bench-methods/sil-deform/` | — | sil-deform 變形用 compose（沿用 face-more:1 映像） |

`~/projects/face-more/work/out/` 各方法（MB）：cube-fusion 180.6、hull 24.1、contour-topogrid 22.0、lines-fairing 18.5、inner-datum 15.0、harmonic-transfer 14.5、interp-bench 13.9、leveling 10.6、support-function 10.3、human-variation 10.1、conic-lofting 9.9、featcurve-rubbersheet 9.1、krig 8.7、vce-joint 8.4、ict3dmm 7.2、gp-posterior 6.7、vll 6.7、tissue-stiffness 6.3、nonparallel-contours 6.1、hachure-gradient 5.9、ens-assim 5.9、sh-geoid 5.5、bundle-adjust 26.1、sliding-semilandmarks 4.9、hillshade 4.4、breakline-tin 3.9、asaro-planes 2.8、profile-network 2.4、rim-poisson 2.4、dental-arch 2.2、shadow-height 1.7、inner-contours 1.6、frontier-points 1.5、mirror-parallax <0.1、terminator-line <0.1。

### 7.3 從 DGX 複製回來的東西（2026-12-12）
- 位置：`fm/<key>/dgx_out/`（保留 DGX 上的相對路徑；本機已有同名檔的沒有覆蓋）。
- 共 **649 個檔、約 139 MB**：本機缺的所有 json／txt／log、所有 `hero*`（主角結果 npz／json）、Lee 結果（`lee*.npz`、cube-fusion 的 `src/*_lee*`）、`leveling/01-hero_leveling.glb`、其他 <1.5 MB 的檔；第 5 批另外帶回 `a5_*.log`、`a5_tune.sh`、`a5_lee.sh`。ens-assim、gp-posterior、sh-geoid 本機原本沒有資料夾，這次新建（只有 dgx_out/）。
- **沒有複製**（約 230 MB，留在 DGX，可重產）：cube-fusion `src/*.npz`、`*.npy`（各來源逐頭重跑，約 139 MB）、cube-fusion `gt/tsdf_final_*.npz`（37 MB）、hull `gt_*.npz`、contour-topogrid `gt_*_tune.npz`、interp-bench `fields_v01.npz`、vll `dbg/` 等 >1.5 MB 的逐頭中間檔；`face-groundtruth`（可重新下載）、Blender 工作區的大型 .blend。

---

## 8. 缺漏與待辦

- **方法都做完了，沒有缺 NOTES 的方法**：臉部 44 種（第 5 批 12-13 補完）、怪物／場景 6 種都有 NOTES 和分數；`python -X utf8 docs/experiments/collect.py --check` 只剩下面三個「數字要手抄」的舊項目。
- **缺驗收組 eval json**（數字只能手抄 NOTES）：hull（只有 12 顆合併）、shadow-height（只有 dbg）、terminator-line（沒有重建，本來就沒有）。featcurve-rubbersheet 本資料夾沒有，正式數字靠 cube-fusion／lines-fairing 重跑的 json。
- **缺標準答案數字**：舊方法 sketch、contour、mono-depth、trellis、wrap、nicp 從來沒跑過 face_more_gt（只有主角剖面 RMS）。它們只在主角上做，目前做不到同一套驗證。
- **重跑指令**：hull、ict3dmm、krig、bundle-adjust、hachure-gradient 的 NOTES 沒寫完整重跑指令，這裡用程式開頭的「用法」組合。
- **已知 bug（沒修）**：`src/face_more_lee.py` prep 的 Lee 中線具名點不在表面（pg 錯 22 mm，inner-datum 發現；`lee_case_fixed()` 可繞過）。修好後 SURVEY.txt 和各方法的 Lee 數字要重算。`face_more_gt.py` 早期預設 FM_CAM=true 和 ICP 已修（之前的數字如果標 true／ICP 要重跑）。
- **怪物／場景沒做的**：劇情人物 9 個（ss-char-*）沒有任何方法；組合版（part-axes → sil-deform → color-krig、skyline-layout＋tone-density）沒跑過；color-krig 的「三通道等比例截」（救 golem、ss-golem）沒試；sil-deform 的「薄片當剛體」沒做；breakline-detail 改成貼圖／法線貼圖沒做。
- **待使用者決定**：見第 6.4 節最後（商店街色調、forest2 兩個 patch、part-axes 碰上限的軸、怪物形狀選哪個方法、暗場景燈光…）；臉部要不要把 gp-posterior＋harmonic-transfer 或 cube-fusion GLS 結果換進主角。
- **建議下一步**（從共同發現）：重生同一顆頭的四角度照片（或至少側面）；加俯拍、仰拍照片（產生前沿點）；主角流程候選＝krig／featcurve／rim-poisson 改 MPFB，或 ict3dmm／**gp-posterior**＋harmonic-transfer，再用 GLS 融合；先修 `face_more_lee.py` 再重算 Lee 數字。

---

## 9. 這份文件的修改紀錄
- 2026-12-12 Claude：第一版。讀過所有 NOTES、SURVEY／CANDIDATES／SURVEY2、GT_LOG、face_loop LOG、12-11／12-12 日誌、scratch_backup、bench README／BASELINE；DGX 清點與複製回 649 個檔（約 139 MB）；`collect.py` 產生第 3、6.3 節的表。
- 2026-12-13 Claude：最終版。第 5 批 ens-assim／gp-posterior／sh-geoid 改成完整三節（讀 NOTES.txt＋`eval_test_ba_main.json`），判定分別是部分有效／有效／無效，gp-posterior 的 Lee 真相機整臉 RMS 4.73（ict3dmm 7.67）寫進第 0、3、4 節；第 8 批 inner-datum（Lee 相機 7～11°、`face_more_lee.py` 中線點 bug）、harmonic-transfer 數字確認已從 json 登錄；怪物／場景 6 種方法各寫完整一節（第 6.2 節）、新增第 6.4 節跨方法結論；網頁圖改指到專案內 `docs/experiments/scratch_backup/facesite/img/`、`modelsite/img/`。`collect.py`：第 5 批改讀驗收組 json；怪物／場景改用 `BENCH_METHODS` 登記 key→tag（breakline-detail 的最終版是 `breakline-detail-final`）、加判定欄和「每個模型最好的方法」欄、中間版 tag 只列平均。`fm/SURVEY2.md` 第 4 節最後附加 19 種方法的一句話結論總表。
- 2026-12-13 Claude：新增 6.7「GLS 臉形換進主角（工具化）」（face_gls_apply.py、01-hero_gls.glb／_m、量測與失敗嘗試）。
- 2026-12-13 Claude：6.7.1 半量版（50%）、鼻翼污塊量測（face_gls_albedo_check.py）、眼睛穿入表。
- 2026-12-13 Claude：新增 6.9 由粗到細的定位點建模（face_coarse2fine.py，驗收組／Lee／主角逐級數字、調整組 8 個變體）。
- 2026-12-13 Claude：新增 6.9.1 半臉建模＋鏡像（進行中、未完成）。
- 2026-12-14 Claude：新增 6.11 臉形微調工具（face_shape_adjust.py，主角候選 A～D、量測、對照圖）。
- 2026-12-14 Claude：新增 6.12 盔甲貼合（armor_fit.py、armor_rules.json；守衛／戰士／騎士修前修後、守衛棕色方塊＝手套 Root 權重）。
