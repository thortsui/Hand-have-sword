# color-krig：概念圖色塊轉移（怪物 30 隻）

2026-12-12～13，Claude（怪物／場景建模新方法實驗之一）。結果**還沒有換進遊戲**，給使用者在網頁上挑。

## 一句話

在參考視角下，把概念圖每個可見三角形位置的顏色當「測站」，算出「概念圖要的顏色 − 目前算圖的顏色」（CIELAB 差），
再用「部位趨勢面＋測地距離克利金」把這個差內插到整個模型（含背面、被遮住的面），最後**只改既有的 COLOR_0 頂點色**。
幾何、材質、名字、節點、貼圖全部不動。

## 跟臉部方法的類比

| 臉部 | 這裡 |
|---|---|
| krig／測站內插（把照片量到的點當測站，克利金內插到整張臉） | 概念圖每個可見三角形＝測站，克利金內插到整隻怪物 |
| 趨勢面＋殘差 | 每個部位（glTF 節點＋材質）先算加權一次趨勢面（嶺回歸、斜率上限），殘差才用克利金 |
| 遠離測站回到先驗 | 信心 conf＝exp(−測地距離／λ)：離最近測站越遠，越回到原本顏色 |
| 臉部結論「靠照片明暗的方法沒用」 | 這裡只轉「大色塊」：概念圖先高斯模糊、測站是整個三角形的平均、克利金有大塊金效應；不抄筆觸、不從明暗推形狀 |

跟臉部最有效的「剪影驅動變形」不同，這個方法**完全不動形狀**（剪影 IoU、邊界、比例分數一模一樣），只動顏色分項，所以總分上限有限，但風險最低、可以疊在任何改形狀的方法後面用（形狀方法做完再跑一次 color-krig）。

## 做法（程式：`src/color_krig.py`）

1. **光柵化測站**：讀 glTF（自己算節點世界矩陣，glTF Y 上 → Blender Z 上），用 bench 的 `project()` 和 bench 算圖時的相機（`results/<tag>/raw/<id>/meta.json`）把三角形自己畫成「三角形 id 緩衝」512×512（跟 Cycles 算圖的剪影 IoU 0.998，bat 實測）。
2. **對齊概念圖**：直接用 bench 的 `concept_ref()`、`align()`（同一個相似變換），把概念圖（先高斯模糊 2 px）取樣到算圖的每個像素。
3. **測站值**：像素要同時在「算圖 alpha≥250 內縮 3 px」「概念圖遮罩內縮 5 px」「有三角形」裡；每個三角形 ≥2 個像素才算測站。
   值＝每像素 Lab(概念圖) − Lab(目前算圖) 的平均（已經包含燈光和貼圖的影響，所以不用另外估光照）。
4. **內插**（每個部位分開）：
   - 穩健剔除：|ΔL − 中位數| > 2.5×MAD 的測站不用。
   - 趨勢面：加權一次面（權重＝像素數），嶺回歸 0.04，斜率造成的變化截在 ±0.5（lab 模式單位是 L*／a*／b*）。
   - **收縮（最終版加的）**：部位趨勢往「同材質所有測站的平均」收縮，β＝(m·β部位＋40·β材質)/(m＋40)。
   - 殘差：簡單克利金，高斯共變異 exp(−(d/ρ)²)，ρ＝0.15×包圍盒對角線，塊金 0.6；d＝**三角形鄰接圖上的測地距離**（先把同位置的頂點焊接，因為低多邊形模型每面頂點是分開的），圖不連通的地方用 1.5×歐氏距離。
   - 信心：conf＝exp(−d最近測站／(0.30×對角線))，最後的值＝conf×趨勢＋殘差。
   - 整個部位沒有測站：用同材質趨勢 ×0.5×exp(−歐氏距離／(0.20×對角線))。
   - 上限：ΔL* ±35，Δa*、Δb* ±15（最終版；之前是 ±25）。
5. **寫回頂點色**：三角形值平均到頂點。估每個部位「算圖線性色 ÷ 頂點色」的比例 k（燈光×貼圖），頂點目前大概的算圖色 rv＝頂點色×k，
   新頂點色＝頂點色 × [Lab→線性(Lab(rv)+Δ) ÷ rv]（倍率截在 1/6～6），再截在 0～1。
   **保留每面色差**：變暗的地方把 ln Y 的偏差放大 (L0+16)/(L1+16) 倍（上限 2.5），讓面與面的 L* 差跟原本一樣（低多邊形「每面色差」的風格不被壓扁）。
6. **就地改 buffer 位元組**：只改 COLOR_0 accessor 指到的那段資料（float VEC3 或 normalized ushort VEC4 都支援），JSON 不動；
   劇情版原本是 `.gltf`＋外部貼圖（`../tex/*.jpg` 共用），輸出時把圖片內嵌進 `.glb`（只多了 bufferView，其他 JSON 不變）。

### 不改的部位

- 遊戲版 `slime`、`boss`：顏色和果凍材質由遊戲程式上（`fx3d/glbmon.js` 的 jellyMat、core 顏色），**整隻不處理**，沒有輸出檔。
- 發光零件：節點 `extras.glow`（遊戲讀這個當 emissive，而且 emissive＝頂點色平均，改顏色會改發光）、材質有 emissiveFactor（劇情版 `D_glow_*`、`E_glow_*`）。
- 遊戲程式自己上色／換材質的名字：`mirror_*`、`seam_*`、`crys_*`、`runering`、`jelly`、`inner`、`core`、`eye*`、`iris*`、`glint*`、`brow*`、`mouth`、`crowngem`、`tongue`（`SKIP_RE`）。
  劇情版 `ss-slime` 因此只剩 `bits*` 小零件可以改，而它們測站太少 → 顏色完全沒變（輸出檔等同原模型）。

## 遊戲讀不讀得到、會不會多出著色器變體（重要）

- 遊戲版怪物（`fx3d/glbmon.js` `preload()`）：每個網格都有 COLOR_0、材質沒有 map → 走「`m.vertexColors = true; m.flatShading = true`…」那條路；
  `createMonster()` 再掛 `onBeforeCompile` 和固定的 `customProgramCacheKey = 'glbmon-tint-rim'`。
  新模型**只改 COLOR_0 的數值**：屬性集合（POSITION/NORMAL/COLOR_0）、材質（同一個 `<type>_lp`，全部係數一樣）、節點名、`extras.glow` 全部一樣 → 走的是同一條路、同樣的 define，**不會多出新的著色器變體**，`mergeStatic()` 合併的也是同一組網格。
  `extras.glow` 零件沒改，所以發光顏色（頂點色平均）不變。
- 劇情版（目前遊戲沒接）：原本就有 COLOR_0，three.js GLTFLoader 本來就會開 `vertexColors` → 一樣不會多變體。
  注意：輸出成 `.glb` 時把共用貼圖內嵌了（每隻 3～8 MB）；**真的要接進遊戲時，建議只換 `<名>_tex.bin`**（只有 bin 裡 COLOR_0 那段不同，`.gltf` 和共用的 `../tex/` 不動，檔案大小不變）。
- 檢查方式：`python src/verify.py` 逐一比對原模型與新模型：節點、材質、貼圖、骨架／動畫、屬性集合、所有非顏色屬性的數值都一樣，三角形數一樣（結果 `work/verify.txt`，26 個全部「OK：只有頂點色改變」）。
- 為什麼不用材質底色或小貼圖：遊戲版 13 隻每隻只有**一個材質**（`<type>_lp`），改底色會整隻一起變、做不出部位差；加小貼圖會讓材質多出 `map` → 不但多一個著色器變體，還會讓 glbmon 走「有貼圖」那條路（envMap、不平面著色），整個風格都變了。頂點色是唯一不動遊戲程式就能逐面改色的地方。

## 分數（DGX bench，tag `color-krig`；基準＝`baseline`）

每欄是「基準→新」。幾何沒改，所以剪影 IoU、邊界、比例分項完全一樣（表裡只列 IoU）。顏色分項＝平均(1−主色ΔE/30, 1−色塊ΔE/40, 直方圖交集)；細節分項＝min(細節比, 1/細節比)。

| id | 總分 基準→新（差） | 剪影 IoU | 主色 ΔE | 色塊 ΔE | 直方圖交集 | 細節比 | 顏色分項 | 細節分項 |
|---|---|---|---|---|---|---|---|---|
| slime | 68.1（不處理：遊戲程式上色） | 0.904 | 6.1 | 9.0 | 0.02 | 0.21 | 0.529 | 0.205 |
| boss | 57.8（不處理：遊戲程式上色） | 0.825 | 21.8 | 33.9 | 0.08 | 1.44 | 0.167 | 0.696 |
| bat | 49.4→49.7（+0.3） | 0.552→0.552 | 6.2→4.4 | 6.2→3.8 | 0.90→0.97 | 0.45→0.32 | 0.846→0.910 | 0.448→0.320 |
| golem | 58.4（**退回**；做出來的版本 59.3） | 0.643 | 4.9 | 5.4 | 0.72 | 0.15 | 0.809 | 0.151 |
| eboss | 52.2→54.1（+1.8） | 0.631→0.631 | 9.5→8.6 | 11.7→8.4 | 0.28→0.40 | 0.32→0.31 | 0.556→0.633 | 0.319→0.310 |
| icehog | 60.5→63.8（+3.2） | 0.699→0.699 | 8.2→6.9 | 9.3→6.2 | 0.25→0.57 | 0.24→0.20 | 0.582→0.727 | 0.242→0.202 |
| crow | 45.8→45.7（-0.1） | 0.544→0.544 | 5.7→4.8 | 10.5→8.5 | 0.13→0.25 | 0.50→0.33 | 0.558→0.624 | 0.504→0.333 |
| knight | 54.4→55.4（+1.0） | 0.558→0.558 | 2.4→2.6 | 3.2→2.6 | 0.38→0.50 | 0.40→0.39 | 0.741→0.784 | 0.395→0.385 |
| fairy | 40.8→44.5（+3.7） | 0.347→0.347 | 7.1→6.2 | 13.5→8.6 | 0.37→0.45 | 0.51→0.68 | 0.598→0.676 | 0.509→0.679 |
| lizard | 49.3→51.2（+1.9） | 0.632→0.632 | 5.4→4.7 | 6.1→4.9 | 0.19→0.37 | 0.42→0.42 | 0.621→0.696 | 0.416→0.418 |
| mole | 68.6→69.6（+1.0） | 0.735→0.735 | 7.8→5.5 | 8.0→4.1 | 0.66→0.65 | 0.81→0.77 | 0.733→0.788 | 0.807→0.769 |
| mirror | 57.8→58.2（+0.4） | 0.516→0.516 | 5.8→6.4 | 8.1→7.0 | 0.23→0.26 | 0.35→0.35 | 0.611→0.624 | 0.349→0.355 |
| mimic | 48.6→49.2（+0.6） | 0.814→0.814 | 5.8→5.2 | 8.5→4.2 | 0.28→0.28 | 0.04→0.00 | 0.627→0.667 | 0.045→0.001 |
| skeleton | 54.0→53.4（-0.6） | 0.434→0.434 | 5.1→5.5 | 9.7→5.4 | 0.68→0.61 | 0.42→0.33 | 0.757→0.764 | 0.416→0.333 |
| jiangshi | 62.6→63.6（+1.0） | 0.704→0.704 | 9.0→7.0 | 8.6→6.5 | 0.35→0.50 | 0.31→0.19 | 0.611→0.702 | 0.312→0.189 |
| ss-slime | 66.7→66.7（+0.0，顏色沒變） | 0.904→0.904 | 6.0→6.0 | 7.3→7.3 | 0.12→0.12 | 0.00→0.00 | 0.579→0.579 | 0.000→0.000 |
| ss-boss | 67.0→67.5（+0.5） | 0.859→0.859 | 6.0→5.4 | 5.4→4.8 | 0.42→0.41 | 0.06→0.09 | 0.697→0.704 | 0.059→0.092 |
| ss-bat | 54.2→58.4（+4.2） | 0.618→0.618 | 4.1→4.6 | 3.7→5.0 | 0.65→0.77 | 0.25→0.61 | 0.806→0.830 | 0.251→0.610 |
| ss-golem | 69.0（**退回**；做出來的版本 72.8） | 0.700 | 4.7 | 3.2 | 0.65 | 0.41 | 0.803 | 0.406 |
| ss-eboss | 68.9→72.3（+3.4） | 0.686→0.686 | 4.5→5.6 | 3.3→3.5 | 0.65→0.76 | 0.42→0.70 | 0.807→0.829 | 0.419→0.701 |
| ss-icehog | 69.3→71.5（+2.2） | 0.779→0.779 | 7.2→7.1 | 13.3→7.7 | 0.26→0.54 | 0.40→0.27 | 0.564→0.703 | 0.404→0.272 |
| ss-crow | 59.2→57.1（-2.0） | 0.581→0.581 | 4.3→3.9 | 5.9→5.3 | 0.34→0.42 | 0.51→0.21 | 0.682→0.718 | 0.510→0.214 |
| ss-knight | 63.7→68.4（+4.7） | 0.687→0.687 | 3.5→2.9 | 7.9→3.5 | 0.46→0.66 | 0.34→0.54 | 0.714→0.825 | 0.339→0.535 |
| ss-fairy | 60.5→64.1（+3.6） | 0.561→0.561 | 6.9→5.0 | 8.9→6.9 | 0.30→0.59 | 0.48→0.51 | 0.615→0.750 | 0.481→0.505 |
| ss-lizard | 63.9→64.1（+0.2） | 0.641→0.641 | 5.8→5.2 | 8.1→5.9 | 0.64→0.65 | 0.48→0.43 | 0.749→0.778 | 0.483→0.435 |
| ss-mole | 61.4→62.3（+0.8） | 0.724→0.724 | 3.7→3.5 | 8.7→4.7 | 0.60→0.71 | 0.40→0.30 | 0.755→0.825 | 0.396→0.302 |
| ss-mirror | 59.3→63.7（+4.4） | 0.652→0.652 | 6.5→5.1 | 11.3→6.7 | 0.27→0.44 | 0.25→0.42 | 0.590→0.701 | 0.253→0.417 |
| ss-mimic | 63.2→66.1（+2.9） | 0.784→0.784 | 4.9→3.6 | 6.9→3.7 | 0.59→0.68 | 0.05→0.15 | 0.751→0.825 | 0.047→0.152 |
| ss-skeleton | 54.6→55.6（+1.0） | 0.470→0.470 | 4.6→6.5 | 6.9→3.5 | 0.59→0.72 | 0.41→0.39 | 0.756→0.804 | 0.408→0.385 |
| ss-jiangshi | 71.1→72.8（+1.7） | 0.768→0.768 | 3.5→2.5 | 3.1→2.6 | 0.65→0.70 | 0.44→0.53 | 0.820→0.851 | 0.439→0.533 |

- **有輸出的 26 個模型平均 +1.61 分**；30 隻全部算（slime、boss、退回的 2 隻當 0）平均 +1.39。
- 進步最多：ss-knight +4.7、ss-mirror +4.4、ss-bat +4.2（都是原本整體太暗、色塊位置不對的劇情版）。
- 退步：ss-crow −2.0、skeleton −0.6、crow −0.1。原因全部是**細節分項**掉（顏色分項都有進步），見下面「結論」。
- 依 README：差 <1 分當作沒差、≥3 分才算明顯 → 明顯進步 7 個（icehog、fairy、ss-bat、ss-eboss、ss-knight、ss-fairy、ss-mirror；ss-mimic +2.9 差一點；退回前的 ss-golem 是 +3.8），明顯退步 0 個。
- 顏色分項 26 個全部持平或進步（平均 +0.060）；細節分項有升有降（平均 +0.016）。

### 參考視角以外的檢查（防過擬合）

`src/offview.py`＋`src/offview_dgx.sh`：每個模型在 DGX 用 bench 同樣的燈光／頂點色處理，從「參考 yaw+135°（3/4 背面）」「參考 yaw+90°（側面）」仰角 10° 各算一張，原模型、新模型都算。
`src/offcheck.py` 比較：剪影差（全部 0：幾何沒變）、平均 ΔE、8×8 格最大 ΔE、細節比；總表 `work/off/final/sheet.jpg`、數字 `work/off/final/offcheck.txt`。
- 沒有破面、扭曲、穿插（幾何一模一樣，`verify.py` 也確認了）。
- 用眼睛看了全部 28 張對照和被數字標記的 8 個放大圖：
  - **golem（遊戲版）**：核心附近的幾塊石頭整塊變成淺青色，從背面、側面看像色斑 → **退回原模型**。
  - **ss-golem**：右拳整塊被推成粉紅色，背面、側面都很明顯 → **退回原模型**（加了「往材質趨勢收縮」也沒消掉）。
  - 其他標記（mimic、ss-bat、ss-eboss、ss-knight、ss-mimic、ss-mirror）是因為原本很暗、細節比算出來很大（例如 ss-bat 背面 37 倍＝原本幾乎全黑看不到邊），看圖只是變亮、紋理看得到了，沒有色斑 → 保留。
  - 退回的兩個做出來的檔案還留著：`work/reverted/golem.glb`、`work/reverted/ss-golem.glb`（含分數 json、bench 對照圖、算圖）。

## 嘗試過的版本（失敗的也記）

全部從原模型＋基準算圖出發（同一輪），只在 DGX 打分；平均是 28 隻（不含 slime、boss）的總分差。

| tag | 設定 | 平均 | 顏色分項 | 細節分項 | 退步 >0.5 的數 | 結果 |
|---|---|---|---|---|---|---|
| `color-krig-it1` | **ratio**：線性 RGB 乘法增益 log(概念/算圖)，其他同 | +0.93 | +0.043 | −0.015 | 3 | 失敗：暗的地方乘法增益把面與面的 L* 差壓扁，crow 細節比 0.50→0.23、總分 −2.0 |
| `color-krig-lab1` | **lab**：改成 Lab 加法轉移 | +1.60 | +0.060 | +0.010 | 3 | 好很多，但 crow、ss-crow 細節仍掉 |
| `color-krig-lab2` | lab＋保留每面色差（變暗時放大 ln Y 偏差） | +1.66 | +0.060 | +0.015 | 2 | crow 45.4（−0.4），其他幾乎一樣 |
| `color-krig-lab3` | lab2 但**不做殘差克利金**（只有趨勢面） | +1.12 | +0.057 | −0.030 | 2 | 失敗：ss-bat −3.9、ss-golem −2.5、ss-eboss −2.9（相對 lab2）。克利金的空間變化反而幫劇情版長出細節 |
| `color-krig-lab4`＝`color-krig` | lab2＋部位趨勢往材質收縮（m0＝40）＋Δa*b* 上限 25→15 | +1.66 | +0.060 | +0.016 | 2 | **最終版**（分數跟 lab2 一樣，但部位顏色比較不會跑掉） |

其他失敗／問題：
- golem、ss-golem 的色斑（見上）。**推測原因**：倍率是每個通道分開截在 1/6～6，很暗的頂點（某個通道接近 0）一變亮，那個通道先撞到上限、其他通道沒撞到 → 色相跑掉（拳頭變粉紅、石頭變青）。下一步可以改成「三通道等比例截」（保持色相），再看這兩隻能不能救回來。
- 對 crow／ss-crow／skeleton 沒用：概念圖的筆觸細節多（邊緣密度高），模型顏色往概念圖靠以後，部位之間的明暗差反而被拉近，細節分項掉得比顏色分項升得多。顏色是比較像了，但 bench 的細節分項扣分。
- `ss-slime` 幾乎都是果凍（不能改），沒效果。
- 一開始用 `dgx.sh score --model-dir` 一次跑全部，遊戲版資料夾裡的 `bat.glb` 會被 `ss-bat` 拿去用（bench 的檔名撞名 bug，回報給主 agent 後已修）；之後遊戲版、劇情版分兩個資料夾打分。第一次 it1 的錯誤批次中途就停掉，沒有用到它的分數。
- `ss-skeleton` 的概念圖參考 `ref/ss-skeleton_concept.png` 在 21:24～22:55 是壞的（dgx.sh tar 硬連結問題，主 agent 已修）。`it1`（22:3x 本機算測站）可能用到壞圖；最終版 `color-krig` 是修好以後重算、重打分的。
- 這段時間我用 `dgx.sh push` 推過整包 bench 幾次（22:38～23:10），可能蓋掉別人在 DGX 共用工作區的檔案；之後改成只用 tar 傳自己的 `methods/color-krig/`（`krig_dgx.sh`、`offview_dgx.sh` 已改）。最終打分前比對了本機和 DGX 的 md5（`work/final_local.md5`、`work/final_dgx.md5`，一致）。

## 結論

- **有效，但幅度有限**：只改顏色，平均 +1.6 分，顏色分項全面進步；最適合原本整體太暗、色塊位置不對的模型（劇情版騎士、鏡魔、蝙蝠、精靈、元素魔像 +3～5 分）。
- **原因**：bench 顏色分項佔 25%，這個方法把「主色」「色塊位置」「直方圖」都往概念圖拉；形狀（佔 65%）一點都沒動。
- **Lab 加法比 RGB 乘法好**（+1.60 vs +0.93）：乘法在暗部會把面與面的差壓扁（細節分項掉）；加法保留 L* 差。
- **克利金有用**（有 +1.66 vs 只有趨勢面 +1.12）：部位內的色塊位置（例如胸口亮、下擺暗）只有趨勢面做不出來。
- **風險**：每通道分開截倍率會讓很暗的零件色相跑掉（golem、ss-golem 退回）。
- **建議用法**：放在改形狀的方法（例如剪影驅動變形）後面當最後一步；接進遊戲時只換頂點色資料，遊戲程式不用改、不多著色器變體。
- 給使用者挑時要注意：這是「讓參考角度的顏色像概念圖」，從背面看顏色也會跟著變（同部位一起變），整體會比原本亮一些、色調更接近概念圖。

## 參數（最終版，`src/color_krig.py` 的 `P`）

`mode=lab`、`blur=2.0`、`min_px=2`、`rho=0.15`、`nugget=0.6`、`lam=0.30`、`lam_mat=0.20`、`slope_max=0.5`、`ridge=4.0`、`trim=2.5`、`clampL=35`、`clampab=15`、`gain_max=6`、`keep_contrast=True`、`contrast_max=2.5`、`krige=True`、`shrink=40`、`strength=1.0`（`eps`、`clamp` 只有 ratio 模式用）。

## 檔案與路徑

| 路徑 | 內容 |
|---|---|
| `assets/models/bench/methods/color-krig/<id>.glb` | 新模型 26 個（slime、boss 不處理；golem、ss-golem 退回所以沒有） |
| `src/color_krig.py` | 方法本體（單一模型） |
| `src/run_batch.py` | 批次（30 隻，slime、boss 自動略過） |
| `src/krig_dgx.sh` | 在 DGX 跑批次＋打分＋拉回（只傳自己的資料夾） |
| `src/offview.py`、`src/offview_dgx.sh`、`src/offcheck.py` | 參考視角以外的檢查算圖與比較 |
| `src/verify.py` | 確認只改了頂點色（`work/verify.txt`） |
| `src/cmp.py` | 逐模型比較兩個 tag（含子項） |
| `src/make_imgs.py` | 網頁用圖 |
| `work/cmp_*.md` | 每個版本對基準的完整比較表 |
| `work/score_*.log` | DGX 打分紀錄 |
| `work/<版本>/debug/<id>.json` | 每個模型的測站數、每個部位的趨勢、信心、參數（中間版的 GLB 已刪，md5 在 `work/<版本>/glb.md5`，可用下面的指令重跑出一模一樣的檔） |
| `work/lab4/debug/<id>_maps.npz` | 最終版的測站圖、內插圖、信心圖（做過程圖用） |
| `work/reverted/` | 退回的 golem、ss-golem：做出來的 GLB、分數、bench 對照圖、算圖 |
| `work/off/final/` | 參考視角以外的檢查算圖（orig／new）、`offcheck.txt`、`sheet.jpg` |
| `assets/models/bench/results/color-krig/` | 最終分數（SCORES.md、entries、img、raw），另有 `color-krig-it1`、`-lab1`～`-lab4` 各版本 |
| `C:/Users/ethan/AppData/Local/Temp/claude/s/815745965785/scratchpad/modelsite/img/color-krig_<id>.jpg` | 網頁三格圖（概念圖｜原模型｜新模型），26 張 |
| `C:/Users/ethan/AppData/Local/Temp/claude/s/815745965785/scratchpad/modelsite/img/color-krig_proc.jpg` | 方法步驟圖（ss-knight） |

## 重跑指令（在專案根目錄，Git Bash）

```bash
M=assets/models/bench/methods/color-krig
# 1) 在 DGX 產生模型＋打分（輸出 work/final/{game,ss}、results/color-krig-rerun）
bash $M/src/krig_dgx.sh orig baseline final color-krig-rerun --mode lab --set shrink=40 --set clampab=15
# 　 或在筆電（要經過防閃退閘門）：
python C:/Users/ethan/AppData/Local/Temp/claude/s/815745965785/scratchpad/local_run.py python $M/src/run_batch.py orig baseline $M/work/final --mode lab --set shrink=40 --set clampab=15
# 2) 放到正式位置（golem、ss-golem 退回，不要放）
cp $M/work/final/game/*.glb $M/work/final/ss/*.glb $M/ && rm $M/golem.glb $M/ss-golem.glb
# 3) 檢查只改了頂點色
python -X utf8 $M/src/verify.py
# 4) 打分（只傳自己的檔，不要 dgx.sh push）
tar -cf - $M/*.glb $M/src | ssh dgx "cd ~/projects/sword-bench/workspace && tar -xf -"
bash assets/models/bench/dgx.sh run run bat,eboss,icehog,crow,knight,fairy,lizard,mole,mirror,mimic,skeleton,jiangshi,ss-slime,ss-boss,ss-bat,ss-eboss,ss-icehog,ss-crow,ss-knight,ss-fairy,ss-lizard,ss-mole,ss-mirror,ss-mimic,ss-skeleton,ss-jiangshi --model-dir $M --tag color-krig --jobs 4
ssh dgx "cd ~/projects/sword-bench/workspace && tar -cf - assets/models/bench/results/color-krig" | tar -xf -
python -X utf8 $M/src/cmp.py baseline color-krig --md $M/work/cmp_final.md
# 5) 參考視角以外的檢查
bash $M/src/offview_dgx.sh $M final && python -X utf8 $M/src/offcheck.py $M/work/off/final
# 6) 網頁圖
python -X utf8 $M/src/make_imgs.py color-krig C:/Users/ethan/AppData/Local/Temp/claude/s/815745965785/scratchpad/modelsite/img $M/work/lab4/debug ss-knight
```

單一模型：`python $M/src/color_krig.py <id> <原模型> assets/models/bench/results/baseline/raw/<id>/render.png assets/models/bench/results/baseline/raw/<id>/meta.json <輸出.glb> --mode lab --set shrink=40 --set clampab=15 [--debug 資料夾]`。
其他版本：`--mode ratio`（it1）、不加 `--set`（lab2，但 lab1 要再加 `--set keep_contrast=0`）、`--set krige=0`（lab3）。

## 給主 agent 的 bench 問題

- `--model-dir` 的檔名撞名（`ss-bat` 會拿到 `bat.glb`）：已由主 agent 修好。
- `bl_render()` 寫死 `threads = 8`，筆電跑會超過 local_run 的 6 執行緒上限（offview.py 用代理物件改成 6；最後是在 DGX 跑）。
- DGX 的 bench 容器沒有 scipy、沒有 pip：color_krig.py 內建純 numpy／heapq 的取樣和最短路徑，結果跟 scipy 版一樣。
