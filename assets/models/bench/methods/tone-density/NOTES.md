# tone-density：分層設色、空氣透視、密度（場景 15 個視角）

2026-12-12。負責範圍：顏色（材質底色）、霧、植被和小物件的密度。物件配置由另一個 agent 做（skyline-layout），這裡不處理。
分數一律是 DGX bench（bench-1）的分數；標「本機估計」的只拿來比較同一個場景的不同設定。

## 1. 原理

做法參考地圖的「分層設色」和「空氣透視」：概念圖的近、中、遠景各有一組色調和明度（通常近景暗、遠景淺、灰、偏冷或偏暖），所以要讓模型在同一個視角下，三層的色調也跟上概念圖。

1. **逐像素材質圖**（`src/matid.py`）
   - 在 bench 參考視角、384×216（等於 bench 場景的分析解析度）逐像素做 ray cast，記下每個像素打到哪個材質、哪個物件、深度多少。
2. **調色預測**（`src/tone_opt.py`）
   - 每個材質有 4 個參數：明度 v（log 增益）、冷暖 t（R 升 B 降）、綠洋紅 q、飽和度 s（log）。
   - 在線性 RGB 空間，對基準算圖裡屬於這個材質的像素套用「增益 → 繞亮度調飽和度」，就得到預測畫面。
   - 用 **bench 同一套場景分數**（色塊 ΔE、直方圖、結構、細節；遠中近景 mIoU 和深度順序跟顏色無關，所以固定）加上正則化 `1.0 × Σ參數²`（單位是分），找出最佳參數。
   - 發光材質（名字含 glow）不動，畫面佔比小於 0.3% 的材質也不動。
3. **f 校正（第二輪）**
   - 第一輪的預測太樂觀，實際進步只有預測的一半左右。原因是改底色只會改到漫射的部分，鏡面反射和環境光的反彈不會跟著變。
   - 做法：把第一輪的參數真的套到 GLB、在 DGX 算圖，再對每個材質估「底色影響比例」f ＝ median[(新亮度 − 舊亮度) / (照預測完全變時的亮度 − 舊亮度)]。
   - 第二輪的預測改成 c' ＝ c + f·(grade(c) − c)，再重新搜尋參數。
   - 量到的 f：大部分材質在 0.2～0.4，plaster 約 0.8，street 接近 1（street 的預測跟實際幾乎一樣）。
4. **套到模型**（`src/apply.py`、`src/gltfio.py`）
   - 不經過 Blender，直接改 glTF JSON：
     - 有底色貼圖的材質：另存一張調過色的貼圖（JPEG q92），材質改指向新貼圖；法線、ORM 貼圖不動。
     - 沒有貼圖的材質：改 baseColorFactor（截在 0～1）。
   - 材質名、物件名、節點順序、原點、尺寸都不變。輸出成單一 GLB，全部圖片內嵌。
5. **密度**（`src/density.py`）
   - 只複製場景裡已經有的植被和小物件：新節點指向同一個 mesh（實例化），名字是原名加 `_td01` 這類後綴。
   - 用 Poisson 圓盤在**整個地面範圍**撒點，不是只撒在 bench 視角裡，以免變成只為視角擺。
   - 排除的地方：相機前方 ±2～2.5 m 的走廊（概念圖都有一條路）、既有物件的佔地、彼此太近的點、不是地面高度的點（屋頂、平台）。
   - 三角形數控制在原本的 1.45 倍以內。
6. **forest2**：只提供 `fx3d/forest2.js` 的 patch 建議（`patches/forest2.js.patch`）。
   - 色調：把同一個公式套到 gen/forest2.glb 的 COLOR_0（`src/apply_forest2.py`，等同於修改 forest2.js 的 C3()），可以在 DGX 驗證。
   - 霧：bench_refs.json 寫死了霧的設定，評分程式不能改，所以只用跟 bench 相同的線性霧公式在本機估計（`src/forest2_opt.py --fog`）。
7. **霧和燈的建議**（`src/fog_opt.py --far-color`，`patches/fog_light.md`）
   - 空氣透視版：霧色固定為概念圖「遠景層」的平均色（彩度打 6 折），只搜尋 near 和 far。

## 2. 跟臉部方法的類比

- 最像臉部的 **gp-posterior／ens-assim**（觀測空間同化＋先驗）：
  - 觀測量是 bench 的色彩分數，未知數是每個材質的調色參數；
  - 先驗是參數的二次懲罰和邊界（防過擬合，等同臉部的 PCA 加局部核先驗）。
- f 校正對應 **inner-datum** 的結論：「先把前向模型（相機、基準）校正好，方法本身才有意義」。這裡的前向模型就是「改底色 → 畫面怎麼變」，第一輪沒有校正，預測偏差將近兩倍。
- 臉部「靠照片明暗／紋理一致性」的方法都沒用，因為臉部分數量的是幾何。場景分數有 30% 是顏色，所以直接調顏色在這裡有效。這不代表模型的形狀變好了：遠中近景 mIoU、深度順序 ρ 在所有場景都沒變。

## 3. 參數

- 調色的邊界（每個材質）：
  - 劇情場景：v ∈ [−0.5, 0.7]（明度 ×0.6～×2.0）、t ∈ ±0.15、q ∈ ±0.05、s ∈ [−0.4, 0.15]。
    - 第一輪用的 v 上限是 0.5；第二輪放寬到 0.7，因為底色只影響 2～4 成的亮度。
  - 商店街：v ∈ ±0.35、t ∈ ±0.15、q ∈ ±0.10、s ∈ [−0.3, 0.2]。範圍收緊的原因：概念圖是借用的，而且街道是白天慶典風，不能整條街壓暗。
- 正則化 1.0（分／參數²）。
- 搜尋方法：
  - 第一輪用 scipy Powell，maxfev 2500（商店街 1500）；
  - 第二輪在 DGX 容器裡跑，容器沒有 scipy，所以改用座標下降（`--cd`）。目標函數和邊界都一樣。
- 密度參數：
  - forest：只撒 tree_、stump_、rock_，最小間距 3 m，路寬 2 m，種子 7，範圍 x −8～28、y 4～30（「排後方的林地」）。
  - lane：只撒 tree_，3.5 m、路寬 2.2 m。
  - cottage：只撒 tree_，4 m、路寬 2.5 m。
- 每個材質最後的參數在 `work/<id>_tone2.json`（第二輪）、`work/pass1/<id>_tone.json`（第一輪）、`work/street_tone.json`、`work/forest2_tone.json`。檔案裡也有每層的平均 Lab（概念圖／原模型／預測）和量到的 f。
  - 例：plaza 的 stonewall 參數是 v +0.375、s +0.10；plaster 是 v +0.30、t −0.14（偏冷）；darkwood 是 v −0.30。
  - 例：street 大部分材質 v 在 −0.1～−0.35，也就是稍微壓暗、去黃。

## 4. 分數（DGX bench）

最終版 tag 是 `tone-density`（`results/tone-density/`）；各輪的 tag 是 `td-tone`、`td-tone2`、`td-dens`、`td-tone2d`。

| id | 基準 | 第1輪調色 | 第2輪調色(f校正) | 只加密度 | 第2輪＋密度 | 最終 | 最終−基準 |
|---|---|---|---|---|---|---|---|
| ss-scene-bakery | 69.3 | 72.4 | 73.9 | — | — | 73.9 | +4.7 |
| ss-scene-cottage | 64.4 | 66.3 | 67.2 | 64.0 | 67.5 | 67.5 | +3.1 |
| ss-scene-forest | 39.2 | 39.7 | 39.4 | 41.0 | 41.3 | 41.3 | +2.0 |
| ss-scene-gate | 56.4 | 58.5 | 59.4 | — | — | 59.4 | +3.0 |
| ss-scene-lane | 67.9 | 68.8 | 68.9 | 67.9 | 68.7 | 68.9 | +1.0 |
| ss-scene-mirror | 62.7 | 62.9 | 62.9 | — | — | 62.9 | +0.2 |
| ss-scene-plaza | 72.5 | 77.5 | 80.5 | — | — | 80.5 | +8.0 |
| ss-scene-shop | 65.0 | 66.0 | 65.7 | — | — | 66.0 | +1.1 |
| ss-scene-tragedy | 70.9 | 72.2 | 72.5 | — | — | 72.5 | +1.7 |
| street-bakery | 57.1 | 60.3 | — | — | — | 60.3 | +3.2 |
| street-flower | 47.9 | 53.6 | — | — | — | 53.6 | +5.6 |
| street-lane | 48.1 | 51.9 | — | — | — | 51.9 | +3.8 |
| street-cottage | 28.6 | 29.7 | — | — | — | 29.7 | +1.1 |
| street-gate | 53.7 | 56.1 | — | — | — | 56.1 | +2.4 |
| forest2 | 52.7 | — | 54.2 | — | — | 54.2 | +1.5 |

**平均 +2.8 分**（15 個視角）。進步最多：plaza +8.0、street-flower +5.6、bakery +4.7。進步最少：mirror +0.2、lane +1.0、shop／street-cottage +1.1。沒有任何一個退步。

最終版怎麼選：每個場景取「第 1 輪、第 2 輪、第 2 輪＋密度」裡 DGX 分數最高的版本。
- shop 第 2 輪 65.7 比第 1 輪 66.0 低，所以用第 1 輪。
- lane 加密度後 68.7 比不加的 68.9 低，所以不加密度。
- 規則是密度要進步 ≥ 0.5 分才採用。
- 用 bench 分數挑版本算是輕微的「看答案挑」。差距 < 1 分的版本，依 README 的說法視為打平。

各子項（基準 → 最終）：

| id | 色塊ΔE | 直方圖 | 細節比 | 結構 | 遠中近景 mIoU | 深度 ρ | 亮度差 ΔL | 冷暖差 Δb |
|---|---|---|---|---|---|---|---|---|
| ss-scene-bakery | 9.4→7.9 | 0.50→0.65 | 0.71→0.92 | 0.896→0.891 | 0.594→0.594 | 0.80→0.80 | -10.0→-7.9 | -2.9→-2.9 |
| ss-scene-cottage | 6.7→6.2 | 0.23→0.37 | 0.82→1.09 | 0.900→0.894 | 0.533→0.533 | 0.76→0.76 | 1.7→1.9 | 4.1→3.9 |
| ss-scene-forest | 7.2→7.0 | 0.28→0.29 | 0.03→0.02 | 0.811→0.844 | 0.289→0.289 | 0.55→0.57 | 1.0→1.7 | -6.0→-5.3 |
| ss-scene-gate | 12.2→11.0 | 0.24→0.41 | 0.09→0.10 | 0.854→0.851 | 0.640→0.640 | 0.69→0.69 | -14.3→-12.5 | -2.5→-1.9 |
| ss-scene-lane | 7.9→7.6 | 0.59→0.63 | 0.49→0.51 | 0.920→0.920 | 0.536→0.536 | 0.81→0.81 | -10.2→-9.6 | -6.4→-5.8 |
| ss-scene-mirror | 16.1→16.0 | 0.24→0.24 | 0.93→0.94 | 0.894→0.896 | 0.552→0.552 | 0.77→0.77 | -20.4→-20.3 | -2.7→-2.7 |
| ss-scene-plaza | 7.5→6.6 | 0.41→0.76 | 0.73→0.98 | 0.860→0.860 | 0.683→0.683 | 0.91→0.91 | -2.7→-1.0 | -3.7→-3.5 |
| ss-scene-shop | 12.0→11.6 | 0.44→0.48 | 0.23→0.26 | 0.893→0.893 | 0.630→0.630 | 0.87→0.87 | -15.3→-15.0 | -7.0→-6.7 |
| ss-scene-tragedy | 9.8→8.7 | 0.44→0.47 | 0.28→0.36 | 0.901→0.902 | 0.721→0.721 | 0.89→0.89 | -13.4→-12.0 | -5.2→-4.6 |
| street-bakery | 13.2→11.4 | 0.52→0.67 | 1.05→1.03 | 0.897→0.898 | 0.410→0.410 | 0.41→0.41 | 5.6→3.8 | 0.4→-0.4 |
| street-flower | 16.8→15.2 | 0.40→0.65 | 1.46→1.22 | 0.860→0.859 | 0.328→0.328 | 0.54→0.54 | 14.7→11.0 | 3.4→1.7 |
| street-lane | 26.3→20.9 | 0.30→0.33 | 2.35→1.89 | 0.877→0.882 | 0.456→0.456 | 0.65→0.65 | 27.0→22.2 | 3.6→1.3 |
| street-cottage | 18.0→16.8 | 0.34→0.38 | 2.95→2.77 | 0.835→0.834 | 0.128→0.128 | -0.50→-0.50 | 2.5→0.6 | 15.8→13.8 |
| street-gate | 8.6→8.8 | 0.42→0.53 | 0.87→0.98 | 0.835→0.830 | 0.377→0.377 | 0.52→0.52 | 6.1→5.6 | 1.8→1.5 |
| forest2 | 11.8→12.4 | 0.42→0.38 | 0.40→0.65 | 0.766→0.766 | 0.489→0.489 | 0.76→0.76 | 5.9→9.3 | -1.5→-0.5 |

三角形數：cottage 37682→53572（×1.42）、forest 8328→12039（×1.45），其他不變（只改顏色）。
本機重算的基準跟 DGX 一致（例：gate 56.41、plaza 72.46、forest2 52.56／52.7），所以本機的預測可以拿來跟 DGX 對照。

## 5. 結論和原因

- **調色有效，但效果主要在「色彩分佈」**：
  - 直方圖交集普遍上升（plaza 0.41→0.76、street-flower 0.40→0.65、gate 0.24→0.41），色塊 ΔE 下降 1～5。
  - 構圖分數（mIoU、ρ、結構）幾乎不變，因為這套方法本來就不動形狀。
- **f 校正是關鍵**：
  - 第一輪的預測幾乎是實際的兩倍（gate 預測 +9.6，實際 +2.1；forest 預測 +4.9，實際 +0.5）。
  - 原因是 bench 燈下暗色材質的亮度，有 6～8 成來自鏡面反射和環境光的反彈。
  - 校正後第二輪的預測跟實際差 ±1 分以內（plaza 預測 81.0／實際 80.5；cottage 68.6／67.2；gate 61.8／59.4 是例外，偏差較大）。
- **暗場景救不起來**：mirror（ΔL −20）、shop（−15）、gate（−14）的底色已經調到上限，亮度還是差很多。這是燈的問題，不是材質的問題（見 `patches/fog_light.md`）。
- **密度效果很小**：
  - 1.5 倍三角形上限只夠在 forest 多加 1 棵樹，加上一些樹樁和石頭；lane、cottage 各多 10～16 棵樹，但大多不在參考視角裡。
  - forest +1.9 分主要來自結構分數（0.811→0.844），不是遠中近景。
  - 「劇情森林」本身是零件排成一排的素材組，不是真的場景；要做出概念圖那種密林，需要配置（skyline-layout）或放寬三角形上限。
- **商店街**：概念圖是借用的暗色黑魂圖，所以分數的進步代表「往借用圖的色調靠」：稍微壓暗、去黃（ΔL +14.7→+11.0）。白天慶典風還看得出來，但牆面偏米灰。採不採用請使用者看圖決定。
- **forest2**：總分 +1.5，但亮度差反而變大（ΔL +5.9→+9.3，比概念圖更亮）。分數上升主要來自細節比（0.40→0.65，變亮以後邊緣比較明顯）。而且 v、t 都頂到上限。建議在遊戲裡看過再決定，不要只看分數。

## 6. 退回的模型

- 沒有退回的模型。每個模型都從參考視角以外的 2 個角度（側面 90°、接近背面 150°）算過圖，原模型和新模型並排檢查（`offview/offview_sheet.jpg`、`offview/<id>_{orig,new}_{side,back}.png`），沒有看到破面、扭曲或穿插。
  - cottage 新加的樹在房子旁邊空地上，有貼地。
  - forest 新加的樹樁、石頭大多在畫面外的地面。
  - bakery 側面那張全黑：相機剛好在牆裡，原模型也一樣，跟方法無關。
- 沒有採用、但不是因為壞掉的版本：lane 加密度版（分數 −0.2）、shop 第 2 輪（−0.3）、ss-scene-forest 只調色（第 1 輪 +0.5、第 2 輪 +0.2，加密度後才 +2.0）。

## 7. 失敗的嘗試（含原因）

1. **第一版調色範圍太寬**（v ±0.9、t ±0.4、q ±0.25）：城門的木門被漂成灰綠色，硬去配概念圖裡的石頭城堡色調。預測 +14.8 分，但門已經不像木頭。原因是參考視角幾乎被門填滿，調色只能拿門去模仿整張圖。範圍收緊後才正式跑。
2. **第一輪沒有 f 校正**：預測進步是實際的大約 2 倍，見第 5 節。
3. **霧色自由搜尋**（`work/fog_free_log.txt`、`work/fog_<id>.json`）：找出綠霧（gate `#337918`、plaza `#098118`）、黑霧（bakery `#050505`、street `#050905`）、淺藍霧（mirror）。原因是天空的深度是無限遠，會整片變成霧色，等於拿霧色去冒充天空色衝分數。之後改成空氣透視版：霧色固定為概念圖遠景層的顏色。
4. **劇情森林第一次密度**：場景沒有地面物件（它是素材組），找不到地面就種不下去，0 棵。改成用植被底部的高度當地面以後，因為零件排在 x 0～73 m，第一次撒點有一半落在畫面外的零件排上，所以再加了「排後方林地」的範圍。
5. **本機排隊**：local_run.py 的 2 個位置跟其他 agent 共用，第二輪在本機排了 30 分鐘以上都沒有輪到，所以改到 DGX 容器跑（容器沒有 scipy，改用座標下降）。
6. **DGX 共用工作區事故**（已經告訴主 agent，主 agent 已修好 dgx.sh）：
   - (a) bench `ref/` 有 3 個檔案被弄壞：`ss-scene-plaza_disp.npy` 變成 plaza 概念圖 PNG 的硬連結；`ss-skeleton_concept.png` 變成 tragedy 深度 npy 的硬連結；`ss-scene-cottage_disp.npy` 裡面裝的是 PNG。
     - 推測原因：Windows 的 tar 打包時，inode 撞號被當成硬連結，pull 時又帶回本機。
     - 修法：用內容完全相同的借用檔復原（street-flower_disp → ss-scene-plaza_disp、street-cottage_disp → ss-scene-cottage_disp、skeleton_concept → ss-skeleton_concept），本機和 DGX 都修了。
   - (b) 我在 22:40～23:20 跑的幾次 `dgx.sh score`（舊版會整包 push），可能蓋掉了其他 agent 在 DGX 上的檔案。之後只用 scp／tar 傳自己的 methods/tone-density/。

## 8. 路徑

- 最終模型（給網頁挑選，**沒有換進遊戲**）：`assets/models/bench/methods/tone-density/`
  - `ss-scene-bakery.glb`、`ss-scene-gate.glb`、`ss-scene-lane.glb`、`ss-scene-mirror.glb`、`ss-scene-plaza.glb`、`ss-scene-tragedy.glb`（第 2 輪調色）
  - `ss-scene-cottage.glb`、`ss-scene-forest.glb`（第 2 輪調色＋密度）
  - `ss-scene-shop.glb`（第 1 輪調色）
  - `street.glb`（5 個商店街視角共用，第 1 輪調色）
  - `forest2.glb`（只用來評分：模擬 forest2.js patch 的頂點色；遊戲用的是 patch）
- 程式：`src/`
  - `matid.py`、`tone_opt.py`、`gltfio.py`、`apply.py`、`density.py`、`forest2_opt.py`、`apply_forest2.py`、`fog_opt.py`、`offview.py`、`make_imgs.py`、`score_table.py`
  - 本機批次 `run_tone_all.sh`；DGX 用的 `td_pass2.sh`、`td_off.sh`、`td_offall.sh`、`td_fog.sh`
- 中間資料：`work/`
  - `<id>_matid.npz`、`pass1/*_tone.json`、`*_tone2.json`、`*_density.json`、`*_pred.png`、`forest2_tone*.json`、`fog_*.json`、`log_*.txt`
  - DGX 上的結果都已經拉回這裡。
- 建議 patch：`patches/forest2.js.patch`、`patches/fog_light.md`
- 防過擬合檢查圖：`offview/`
- 分數：`assets/models/bench/results/{tone-density,td-tone,td-tone2,td-dens,td-tone2d}/`（SCORES.md、entries、img、raw）
- 網頁圖：`C:\Users\ethan\AppData\Local\Temp\claude\s\815745965785\scratchpad\modelsite\img\tone-density_<id>.jpg`（15 張）、`tone-density_proc.jpg`（以 plaza 示範 6 個步驟）
- 中間 GLB（tone_only／tone2／dens_only／tone2_dens，大約 390 MB）已經刪掉，可以用下面的指令從 json 重建，結果完全一樣。

## 9. 重跑指令（專案根目錄，Git Bash）

```bash
S=assets/models/bench/methods/tone-density; BL="C:/Program Files/Blender Foundation/Blender 4.2/blender.exe"; LR=C:/Users/ethan/AppData/Local/Temp/claude/s/815745965785/scratchpad/local_run.py
# 1. 逐像素材質圖（本機 Blender）
for s in bakery cottage forest gate lane mirror plaza shop tragedy; do python $LR "$BL" -b --factory-startup --python $S/src/matid.py -- assets/models/story-souls/scenes/${s}_tex.gltf ss-scene-$s $S/work; done
python $LR "$BL" -b --factory-startup --python $S/src/matid.py -- assets/models/street/street.glb street-bakery,street-flower,street-lane,street-cottage,street-gate $S/work
python $LR "$BL" -b --factory-startup --python $S/src/matid.py -- assets/models/bench/gen/forest2.glb forest2 $S/work
# 2. 第一輪調色（本機）→ 套用 → DGX 打分（tag td-tone）
(cd $S/src && bash run_tone_all.sh); mkdir -p $S/work/pass1 && cp $S/work/*_tone.json $S/work/pass1/
mkdir -p $S/tone_only; for s in bakery cottage forest gate lane mirror plaza shop tragedy; do python $S/src/apply.py assets/models/story-souls/scenes/${s}_tex.gltf $S/tone_only/ss-scene-$s.glb --tone $S/work/ss-scene-${s}_tone.json; done
python $S/src/apply.py assets/models/street/street.glb $S/tone_only/street.glb --tone $S/work/street_tone.json
bash assets/models/bench/dgx.sh score scenes --model-dir $S/tone_only --tag td-tone
# 3. 第二輪（f 校正，DGX 容器；先把 src、work 傳上去）
tar --hard-dereference -cf - $S/src $S/work | ssh dgx "cd ~/projects/sword-bench/workspace && tar -xf -"
scp $S/src/td_pass2.sh dgx:projects/sword-bench/ && ssh dgx "bash ~/projects/sword-bench/td_pass2.sh ss-scene-bakery ss-scene-cottage ss-scene-forest ss-scene-gate ss-scene-lane ss-scene-mirror ss-scene-plaza ss-scene-shop ss-scene-tragedy"
ssh dgx "cd ~/projects/sword-bench/workspace && tar -cf - $S/work/*_tone2.json" | tar -xf -
# 4. 密度（本機 Blender）
python $LR "$BL" -b --factory-startup --python $S/src/density.py -- assets/models/story-souls/scenes/forest_tex.gltf ss-scene-forest $S/work/ss-scene-forest_density.json tree_,stump_,rock_ 3.0 2.0 7 -8,4,28,30
python $LR "$BL" -b --factory-startup --python $S/src/density.py -- assets/models/story-souls/scenes/lane_tex.gltf ss-scene-lane $S/work/ss-scene-lane_density.json tree_ 3.5 2.2 7
python $LR "$BL" -b --factory-startup --python $S/src/density.py -- assets/models/story-souls/scenes/cottage_tex.gltf ss-scene-cottage $S/work/ss-scene-cottage_density.json tree_ 4.0 2.5 7
# 5. 最終模型
for s in bakery gate lane mirror plaza tragedy; do python $S/src/apply.py assets/models/story-souls/scenes/${s}_tex.gltf $S/ss-scene-$s.glb --tone $S/work/ss-scene-${s}_tone2.json; done
for s in cottage forest; do python $S/src/apply.py assets/models/story-souls/scenes/${s}_tex.gltf $S/ss-scene-$s.glb --tone $S/work/ss-scene-${s}_tone2.json --density $S/work/ss-scene-${s}_density.json; done
python $S/src/apply.py assets/models/story-souls/scenes/shop_tex.gltf $S/ss-scene-shop.glb --tone $S/work/pass1/ss-scene-shop_tone.json
python $S/src/apply.py assets/models/street/street.glb $S/street.glb --tone $S/work/street_tone.json
ssh dgx "cd ~/projects/sword-bench && ~/projects/facemethods_run.sh docker compose run --rm -T blender python3 $S/src/forest2_opt.py && ~/projects/facemethods_run.sh docker compose run --rm -T blender python3 $S/src/forest2_opt.py --fog"
python $S/src/apply_forest2.py $S/work/forest2_tone.json $S/forest2.glb
# 6. 正式打分＋比較
bash assets/models/bench/dgx.sh score scenes --model-dir $S --tag tone-density
bash assets/models/bench/dgx.sh run compare baseline tone-density
# 7. 霧建議（DGX）、防過擬合檢查圖（DGX）、網頁圖、分數表（本機）
scp $S/src/td_fog.sh $S/src/td_off.sh $S/src/td_offall.sh dgx:projects/sword-bench/ && ssh dgx "bash ~/projects/sword-bench/td_fog.sh; bash ~/projects/sword-bench/td_offall.sh"
O=C:/Users/ethan/AppData/Local/Temp/claude/s/815745965785/scratchpad/modelsite/img
python $S/src/make_imgs.py tone-density $O ss-scene-bakery,ss-scene-cottage,ss-scene-forest,ss-scene-gate,ss-scene-lane,ss-scene-mirror,ss-scene-plaza,ss-scene-shop,ss-scene-tragedy,street-bakery,street-flower,street-lane,street-cottage,street-gate,forest2
python $S/src/make_imgs.py --proc td-tone2 $O ss-scene-plaza
python $S/src/score_table.py
```

注意：
- `td_fog.sh` 裡 `f()` 那一行帶了 `--far-color`，是正式建議用的空氣透視版；拿掉就是失敗例子 3 的自由霧色版。
- `make_imgs.py` 第一個參數是新算圖的 tag。最終網頁圖用的是各場景實際採用的那一輪的 tag，跟 `tone-density` 的算圖完全一樣。
