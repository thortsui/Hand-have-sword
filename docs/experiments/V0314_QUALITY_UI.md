# V0.3.14：低畫質卡片球、開遊戲選畫質下載、辨識畫面隨畫質縮小（未上版）

2026-12-15。三個功能的做法、踩到的坑、前後數字、截圖、重跑指令。

---

## 功能 1：低畫質的球狀物改成「三片交叉＋換圖」偽 3D（使用者選定）

### 做法（`fx3d/fxq/core.js`）
- **開關**：`index.html` 在載入特效前設 `globalThis.__fxqCard = FXQ_ON && QUAL === 'low'`。網址 `?fxqcard=1／0` 可以強制開關（測試用）。中畫質不受影響。
- **貼圖**：模組載入時用 canvas 畫一張 512×640 的圖集。3 欄×5 列是 5 個元素各 3 張 128 px 的圖，第 4 欄整欄白色。配色用 `pal4(el)`，也就是 `fxpalette.js` 跟精美版共用的那張表（風是綠色）。全部動漫平塗、硬邊：
  - 火：暗紅外圈 → 橘 → 黃 → 白熱核，四層火舌，每張火舌的高低、擺動都不同，旁邊再加幾顆火星。
  - 冰：六角星冰晶（長短尖交錯）、內層反轉的小星、高光切面、閃光。
  - 雷：紫色雷球（暗紫、紫、白芯），外面加鋸齒閃電，每張方向不同。
  - 風：三條綠色螺旋色帶（逗號形）繞著白芯，每張轉 40°。
  - 土：不規則岩塊（暗面、亮面兩塊切面）加外圈的小石塊。
- **形狀**：三片平面繞球心（本地 Y 軸）各轉 0°／60°／120°。每片的外形不是方形，而是「三張圖看得到的像素聯集」的外切 16 邊形（`cardHull`），所以少畫很多透明像素。
- **換圖**：第 s 個狀態時，第 i 片顯示第 (s+i)%3 張（三片相位錯開）。每個元素有 3 個預先建好的幾何，換圖就是換 `mesh.geometry`，不用上傳任何資料。換圖速度（張／秒）：火 11、冰 4、雷 14、風 8、土 4。
- **擺放**：星形的軸對準流動方向，手上時朝上、丟出去時往後拖（跟中畫質火舌一樣）。整組繞軸慢轉；火的卡片沿軸抬高 0.12，讓球心在原點。卡片大小 `CARD_SZ = [0.88, 0.9, 0.68, 0.76, 0.92]`，是照 `fxq-bench cover` 量到的畫面寬度跟中畫質對齊的。
- **涵蓋範圍**：`createOrb` 和 `createFusedOrb`。`createOrb` 包含手上的元素球、超大火球（`startMega`→`makeOrb(0)`）、丟出去的球、二合一球（`makeDuoOrb`）、三連球的衛星。融合球是核心元素的卡片，加上原本的光環碎片層。射擊的彈（`createBolt`）、隕石頭沒改。
- **材質**：MeshBasicMaterial、instancing、instanceColor、vertexColors、`map`（圖集）、`alphaTest`。卡片層的 `alphaTest` 是 0.5，所以硬邊、不用排序；融合球的光環層也用同一支程式（`alphaTest 0.002`，uv 指到白色欄）。
- **預熱**：`prewarm(renderer)` 由 `fxq/fusion.js` 轉出，`index.html` 載入 fusion 模組時呼叫。它會先編好球狀物那支程式、上傳圖集，所以第一次起手（球和手心法印同一格出現）不會一次編兩支程式。
- 命中判定、錨點都在 `index.html`，這次沒動。

### 坑（照時間順序）
1. 一開始讓「全部」快速版材質都掛圖集，想維持「整套一支程式」。量到每一招每格多 0.1～0.3 ms（SwiftShader 每個像素多一次取樣），所以改成只有球狀物用圖集程式，其他招式照舊。
2. 用 `CanvasTexture` 而且 2D canvas 一直留著時，在 SwiftShader 量到別的招式（ice.nova）每格從 1.8 ms 變成 4.8 ms，可以重現。改成畫完就 `getImageData`，換成 `DataTexture`（`flipY`），再把 canvas 縮成 1×1 釋放掉，就恢復了。
3. 方形卡片三片重疊、填色太多：火球從 1.5 ms 變成 2.2 ms。改成外切 16 邊形，再把大小對齊中畫質的畫面寬度、拿掉小碎屑層（變成 1 個 draw call），就降到跟中畫質差不多。
4. 筆電量測雜訊很大（同一招前後兩次差 0.3～0.5 ms）。最後的數字是快速版和低畫質交錯跑 3 輪、每輪先暖身（`warm=1`：兩支程式都先編）再平均。

### 數字（`tests/fxq-bench.js`，SwiftShader、CPU 降速 4 倍、360×640；中＝快速版、低＝快速版＋卡片球）
每格 ms 是 3 輪平均：

| 招式 | draw call 中/低 | 三角形 中/低 | 每格 ms 中/低 | 第一次施放 ms 中/低 | 第二次 ms 中/低 |
|---|---|---|---|---|---|
| 火球 fire.orb | 3/1 | 92/48 | 1.52/1.47 | 48.2/38.6 | 4.0/2.7 |
| 冰球 ice.orb | 3/1 | 304/48 | 1.07/1.05 | 48.5/36.8 | 3.3/3.1 |
| 雷球 thunder.orb | 3/1 | 356/48 | 0.82/**0.95** | 45.2/39.0 | 3.2/3.9 |
| 風球 wind.orb | 3/1 | 220/48 | 0.86/0.89 | 43.7/34.8 | 3.4/2.3 |
| 土球 earth.orb | 3/1 | 304/48 | 0.89/0.79 | 42.5/34.8 | 3.5/2.4 |
| 融合球 火冰 | 4/2 | 344/88 | 1.02/0.83 | 45.6/36.7 | 4.3/2.5 |
| 融合球 雷土 | 4/2 | 624/368 | 0.97/0.84 | 44.2/47.4 | 3.4/3.5 |
| 融合球 風火 | 4/2 | 204/160 | 0.88/0.81 | 46.5/46.0 | 3.0/2.5 |
| 融合球 冰雷 | 4/2 | 624/368 | 0.88/0.82 | 52.8/49.0 | 3.3/3.5 |
| 融合球 土風 | 4/2 | 416/160 | 0.92/0.81 | 50.0/50.3 | 3.4/3.4 |

- 五顆元素球平均每格 1.03 → 1.03 ms，融合球全部變快。雷球多 0.13 ms：閃電四面都有，外形幾乎是整個圓，填色比較多。
- 不是球的招式（火爆炸、冰爆炸、冰新星）另外交錯跑 3 輪：低／中 1.33/1.47、1.91/2.14、1.38/1.40 ms，都在雜訊範圍內，沒有變差。
- 第一次施放（每招開全新頁面）：低畫質有 prewarm，跟遊戲一樣在載入時做，不算在施放裡。除了雷土 +3 ms（雜訊範圍）以外都比中畫質少。
- 著色器程式：低畫質 2 支（一般招式一支、球狀物一支，球狀物那支在載入時預熱）。
- **命中**：`tests/fxq-game-test.js 240 90`（精美版高 vs 快速版低卡片）：128 招、23,564 筆命中事件，**0 招不一樣**（跟 V0.3.12 的結果一樣）；`fx3dErr` 是空的、頁面錯誤 0。
- **錨點**：`tests/fx-anchor-test.js low`：228 項全過（手機、森林、MR × 19 特效 × 4 動作），頁面錯誤 0。
- 截圖：
  - `assets/concept/anime-v1/ingame/v0314_orb_fxqlow.jpg`（低：5 顆元素球＋5 顆融合球）
  - `assets/concept/anime-v1/ingame/v0314_orb_fxq.jpg`（中，對照）
  - 遊戲內：`assets/ui/quality/low.webp`

---

## 功能 2：開遊戲就跳的「選畫質下載」畫面

### 做法（`index.html`）
- `#qPick`：幾乎全螢幕的對話框（z-index 30），字型、顏色、按鈕都照遊戲現有的魂系 UI（金色、羊皮紙字、圓角 ≤4px）。手機直拿是一欄；橫拿或桌機（寬高比 ≥ 6/5）是兩欄，左邊比較圖、右邊選擇。矮螢幕（橫拿 ≤460px 高）會再壓縮間距。
- 內容由上到下：
  1. 標題、說明。
  2. **一左一右比較圖**（低 vs 高）。
  3. 四個畫質按鈕，每個都顯示還要下載幾 MB；已經下載過的顯示「已下載」，目前用的顯示「目前」。
  4. **所選畫質的示意圖**和說明。低畫質寫「**不建議，但效能比較高**」（警告色），高畫質標「建議」。
  5. 上面是實心「下載『高』・56 MB」，下面是空心細線「略過（先用低畫質）」。
- **下載**（`qpDownload`）：
  - 先下載模型。用 `fx3d/lod.js` 的 `need`／`download`，就是 `lods.json` 列的檔，存在 Cache Storage `rune-lod-v1`，可以離線讀。
  - 再下載特效模組。低／中是 `fx3d/fxq/*`、core、fxpalette、animec；高／極高是精美版（classic／fx1／fx2 依設定）、stance、seal、dome、fxpalette。網址跟 importmap 一樣帶 `?v=`；已經在快取裡的不抓，大小用 HEAD 的 content-length。
  - 下載開始時先 `swReg()`，完成後把網址用 `keep` 訊息交給 `sw.js` 補存（Service Worker 還沒接手的第一次開，也能離線）。
  - 進度條加「12.3 / 55.7 MB」；下載中，「略過」會變成「取消下載」。
  - 失敗時顯示原因（HTTP 狀態、沒有網路），按鈕變「重試」；已下載的檔會留著，重試只抓剩下的。
  - 完成後存 `SETTINGS.quality`、`runeQPick=done:<畫質>`，然後重新載入套用。從設定裡打開、又正在遊戲中時，改成顯示「立即重新整理／稍後」。
- **略過**：記住 `runeQPick=skip`，畫質維持低，之後不再自動跳。
- **自動跳的條件**：
  - 沒有 `runeQPick` 紀錄。
  - 目前畫質不是高／極高。
  - 「高」的模型不是全部都在快取裡（已經下載過高清的玩家不跳）。
  - 網址沒有 `?q=`、`?sim`。
  - `?qpick=1` 可以強制跳（測試用），`qualReload` 會把它拿掉。
- **設定裡的入口**：畫質那一列多一個按鈕「開啟『選畫質下載』畫面（比較圖）」。
- `sw.js` 沒改：特效模組靠原本的 `verFirst`／`keep` 存；模型由 `lod.js` 自己存。

### 示意圖（`tests/qpick-shots.js`）
- `?sim&q=<畫質>` → 森林 VR → 劇情開場，跳到第一個第一人稱任務（商店街、麵包師傅旁）→ 程式產生的右手（跟 fx-anchor-test 同一套）→ 手上放火球（低畫質就是新的卡片火球）→ 藏起介面 → 截 640×480 → sharp 轉 WebP（4:3）。
- 大小：低 13.2 KB（480 寬）、中 14.7 KB（520）、高 30.3 KB（600）、極高 31.4 KB（600），上限分別是 40／60／90／90 KB，低的最小。原始 PNG 在 `docs/experiments/v0314_bench/qpick_raw/`。

### 測試（`tests/qpick-test.js`）：49 項全過
- 版面：直拿 390×844、橫拿 844×390、小手機 360×640、桌機 1280×800。
  - 都會跳出畫面、不能水平捲動（也不需要垂直捲動）。
  - 畫面占螢幕比例：0.94／0.94／0.93／0.79。
  - 按鈕高度：下載 ≥48、略過 ≥44、畫質 ≥47。
  - 比較圖和示意圖都有載到；下載是實心、略過是空心，下載在上面。
  - 選低之後，示意圖換成低、出現「不建議，但效能比較高」。
  - console 錯誤 0。
- 略過：畫面關掉、記住 skip、畫質維持低；重新整理不再跳；設定裡可以再打開。
- 取消：下載中按「取消下載」，畫面還在、顯示已取消、沒有記住。
- 失敗＋重試：模型檔回 500 時顯示「下載失敗：HTTP 500 …」加「重試」，畫質沒變；恢復後重試，就下載完成、自動重新載入、套用高、記住 `done:high`。
- 已有高清不跳：重新整理不跳；清掉紀錄、畫質改回低，因為高的模型都在快取，也不跳。
- 離線：Service Worker 啟用後斷網重新整理，頁面載入、畫質是高，`getGlb('street/street','high')`、`getGlb('chars/01-hero','high')`、`fx3d/classic/fire.js` 都讀得到；pageerror 0。
- 線上這段 console 錯誤：只有故意回 500 的那幾筆。
- 截圖：`docs/experiments/v0314_bench/qpick_ui/{portrait,landscape,small,desktop}-{high,low}.png`、`portrait-error.png`。
- `tests/ui-v0312-test.js`：改成一開始先確認新玩家會跳出畫面、按「略過」，再跑原本的項目。手機、桌機各 35 項全過（含兩項新的）。
- `node tests/model-load-v0312.js 8972 low,mid,high,ultra`：四級全部通過，錯誤 0、HTTP 失敗 0、每級 22 個 glb、沒有拿錯畫質的檔、15 種怪物和 6 個人物都建得出來。

---

## 功能 3：送進 MediaPipe 的畫面隨畫質縮小（先只做「可設定」，預設不改）

### 做法
- `index.html`：
  - `DET_SC = { low: 0.7, mid: 0.85, high: 1, ultra: 1 }`、`DET_SC_OK = { low: false, mid: false }`，量完才打開。
  - `DET_K` 是目前畫質的倍數；沒打開時是 1，等於原本的行為。
  - Worker 那條路：送出去的長邊 = min(800, 鏡頭長邊) × `DET_K`（`createImageBitmap` 縮）。
  - 主執行緒那條路：`detShrink(video)` 在 `DET_K < 1` 時先畫到一張小畫布再辨識，預設直接回傳原圖。
  - 網址 `?detq=1／0` 可以強制開關。
- `tests/hand-rig.html`：`?detsc=0.85`（或 `?game=detsc=0.85`，也就是 `run-hand-variants.js` 的第 4 個參數）時，先把 640×480 的 3D 手畫面縮小再給 MediaPipe。縮圖不算在 `detMs` 裡；landmarks 是 0～1，不受影響。
- 量法：DGX `node tests/run-hand-variants.js 8801 gr detsc=<1|0.85|0.7>`，每級 512 題，記錄認對題數和每次辨識 ms。只有認對題數比 474 少不超過 2 題的那一級，才把 `DET_SC_OK` 打開。
- 結果（DGX `data/v0314-det/hv-*.log`，game-v0314d，三組依序跑、跑完沒有殘留容器）：

| 送進去的畫面 | 認對題數 | 跟同輪基準比 | 每次辨識 ms | 開不開 |
|---|---|---|---|---|
| ×1（目前） | 474/512 | — | 240.3 | — |
| ×0.85（中） | 479/512 | +5 | 240.0 | 開 |
| ×0.7（低） | 473/512 | −1 | 239.7 | 開 |

- 判定：兩級都在同輪 ×1 基準的 −2 題以內，所以 `DET_SC_OK = { low: true, mid: true }`（只改了這一行）。今天 V0.3.13 同一套測試是 477/512，差幾題是正常起伏。
- 耗時幾乎沒變：測試畫面是 640×480，MediaPipe 本來就會先縮到模型的輸入大小。真正省到的是手機上把鏡頭畫面縮圖、傳給 Worker 的那一段；這段 DGX 量不到，要用手機實測。

---

## 改動檔案
- 新檔：
  - `tests/qpick-test.js`、`tests/qpick-shots.js`
  - `assets/ui/quality/{low,mid,high,ultra}.webp`
  - `docs/experiments/V0314_QUALITY_UI.md`
  - `docs/experiments/v0314_bench/`（量測 JSON、UI 截圖、示意圖原檔）
  - `assets/concept/anime-v1/ingame/v0314_orb_fxq{,low}.jpg`
- 修改：
  - `fx3d/fxq/core.js`（卡片球、prewarm）、`fx3d/fxq/fusion.js`（轉出 prewarm）
  - `index.html`（`__fxqCard`、prewarm 呼叫、`#qPick` 畫面、設定入口、`qualReload` 拿掉 qpick、`DET_SC`／`detShrink`）
  - `tests/fxq-bench.html`、`tests/fxq-bench.js`（`fxqlow` 組、`warm=1`、`FXQ_OUT`、`FXQ_Q`、hitch 先 prewarm）
  - `tests/fxq-game-test.js`（`FXQ_GAME_OUT`）、`tests/ui-v0312-test.js`（先略過選畫質畫面）、`tests/hand-rig.html`（detsc）
- 沒動：`fx3d/chars.js`、`sw.js`、版本號。

## 重跑指令
```
FXQ_OUT=docs/experiments/v0314_bench FXQ_WARM=1 FXQ_SETS=fxqlow node tests/fxq-bench.js life 4 fire.orb,ice.orb,thunder.orb,wind.orb,earth.orb   # 再跑 FXQ_SETS=fxq 交錯比
FXQ_OUT=docs/experiments/v0314_bench FXQ_SETS=fxqlow node tests/fxq-bench.js hitch 4 fire.orb,...
FXQ_SHEET_SETS=fxqlow FXQ_SHEET=v0314_orb_fxqlow.jpg FXQ_COLS=5 node tests/fxq-bench.js sheet 1 fire.orb,...
FXQ_GAME_OUT=docs/experiments/v0314_bench/game_test_low.json python docs/experiments/scratch_backup/local_run.py node tests/fxq-game-test.js 240 90
python docs/experiments/scratch_backup/local_run.py node tests/fx-anchor-test.js low phone,forest,mr docs/experiments/v0314_bench/anchor_low.json
python docs/experiments/scratch_backup/local_run.py node tests/qpick-shots.js
python docs/experiments/scratch_backup/local_run.py node tests/qpick-test.js
python docs/experiments/scratch_backup/local_run.py node tests/ui-v0312-test.js 8971 both
python docs/experiments/scratch_backup/local_run.py node tests/model-load-v0312.js 8972 low,mid,high,ultra
# DGX（功能 3）：docker compose run --rm -T -v $PWD/game-v0314d:/game test node tests/run-hand-variants.js 8801 gr detsc=0.85
```
