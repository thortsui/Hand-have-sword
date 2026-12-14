# SolidCraft 試用：13 守衛左肩甲 `guard13_pauldron_l`（2026-12-14）

結論先講：**可行，適合「硬物件的形狀來源」**。參數化建模、量測、匯出 STEP／glb 全部用 CLI＋Python 就能跑完，不用 MCP、不用開視窗，一次重建約 3 秒。
但匯出的網格**沒有 UV、每個 B-rep 面頂點分開、預設精度會切出 22 萬面**，所以一定要再進 Blender 做 UV、焊點、減面、綁骨，才能進遊戲。
**第 2 輪（同日）已在 Blender 做成遊戲版**，換進守衛的候選檔 `assets/models/chars/13-guard_scpauldron.glb`／`_m.glb`（沒有覆蓋正式檔），做法與數字見第 9 節。
**第 3 輪（同日）：使用者要求「能對稱就只做一半再鏡像」**，肩甲改成只建一半、手機版動畫穿透修到比舊的好，並寫成通用規則（第 10 節）。
注意：第 1 輪後參數改過（`beta_start` -35→-28、`beta_end` 120→114、`R_top` 123→128，原因見 9.3），第 3～5 節的數字是第 1 輪的。

## 1. 安裝（不動系統 Python、不動 Claude Code 設定）

| 項目 | 內容 |
|---|---|
| 來源 | GitHub `tangency-labs/solidcraft` v0.64.0（Apache-2.0 / MIT） |
| 下載 | `gh release download v0.64.0 -R tangency-labs/solidcraft -p SHA256SUMS.txt -p solidcraft-cli-0.64.0-windows-x64.zip -p solidcraft-0.64.0-py3-none-any.whl -p solidcraft-0.64.0-windows-x64-portable.zip` → `C:\Users\ethan\Tools\solidcraft\dl\` |
| 驗證 | 三個檔的 SHA256 都跟 `SHA256SUMS.txt` 一致 |
| CLI | 解壓到新資料夾 `C:\Users\ethan\Tools\solidcraft\cli\solidcraft-cli-0.64.0-windows-x64\solidcraft-cli.exe`（單一 exe，約 165 MB zip） |
| Python | 獨立 venv `C:\Users\ethan\Tools\solidcraft\venv`（Python 3.13.7）：`solidcraft 0.64.0`、`trimesh 5.2.5`、`numpy`、`pillow`、`scipy`、`networkx` |
| 免安裝 GUI | `solidcraft-0.64.0-windows-x64-portable.zip`（208 MB）已下載驗證，**沒解壓、沒用到**（全程 CLI） |
| MCP | **沒用、沒設定**。CLI 內建 `solidcraft-cli mcp`，但 CLI 的 `run`／`eval`／`exec` 吃同格式的「指令腳本 JSON」就夠了 |

備註：Python 套件 `solidcraft` 本身是用 stdio 啟動 `solidcraft-cli mcp` 來驅動（不改 Claude Code 設定），這次也沒用它，直接用 Python 產生 JSON 腳本再叫 CLI，比較好除錯。

## 2. 用法（這次實際用的指令）

```bash
# 建模＋驗收＋匯出（改參數就改 pauldron.py 最上面的 P，或用命令列覆寫）
C:/Users/ethan/Tools/solidcraft/venv/Scripts/python.exe -I -X utf8 assets/models/src_char/solidcraft/pauldron.py
C:/Users/ethan/Tools/solidcraft/venv/Scripts/python.exe -I -X utf8 assets/models/src_char/solidcraft/pauldron.py --n 3 --R 130 --roll 4 --tag 試做
# 對照圖＋輪廓重疊數字
C:/Users/ethan/Tools/solidcraft/venv/Scripts/python.exe -I -X utf8 assets/models/src_char/solidcraft/compare.py
```

`pauldron.py` 內部呼叫的 CLI：
- `solidcraft-cli run <script.json> --out x.step --save x.sc`：建模、存 STEP 和 SolidCraft 檔
- `solidcraft-cli eval <script.json> --json-out measure.json`：每個實體的體積、外框、面數、是否封閉、失敗的 feature
- `solidcraft-cli run export.json --in x.sc`：`file.export` 分別用不同弦差（`chord`）匯出甲片和鉚釘 glb
- 檢查用：`solidcraft-cli exec --in x.sc inspect.interference {}`（干涉）、`solidcraft-cli eval x.step`（STEP 讀回）
- 查指令：`solidcraft-cli skill solidcraft-modeling reference.md`（內建給 AI 的建模指南，很好用）、`solidcraft-cli commands --id solid.revolve`

## 3. 舊肩甲量測（從 `assets/models/chars/13-guard.glb` 讀）

| 項目 | 數值 |
|---|---|
| 網格 | `guard13_pauldron_l` 240 三角形（195 頂點，材質 `M_steel.001`，有 UV）＋`guard13_pauldron_l_1` 鉚釘 80 三角形（`M_brass.001`，有 UV），合計 **320** |
| 外框（公尺，遊戲座標，角色面向 -Z） | x -0.339～-0.149、y 1.316～1.501、z -0.092～0.070 → 寬 19.0 × 高 18.4 × 前後 16.2 cm |
| 甲片 | **3 片**（每片拆成 3 塊單面片，共 9 塊開放曲面，**沒有厚度**）；由上往下依序在 y 1.40～1.50、1.36～1.47、1.32～1.43 |
| 鉚釘 | 1 顆（前方，約 (-0.212, 1.462, -0.074)） |
| 球面擬合中心 | (-0.220, 1.387, -0.011)，半徑 0.094（片的半徑 0.053～0.138，不是規則球面） |

現實參考（spaulder／pauldron）：上片蓋下片像屋瓦（刀往下滑開）、片與片用鉚釘（常是滑動鉚釘）＋內側皮帶串起、邊緣捲邊（rolled edge）加強也防刀刃滑進縫、板厚約 1.2～2 mm、前後兩端往手臂收窄。

## 4. 建模方法（`assets/models/src_char/solidcraft/pauldron.py`）

參數（全部是檔頭 `P` 的變數，改一個數字重跑即可）：
`n_lames`（層數 4）、`beta_start`／`beta_end`（正面看從脖子側 -35° 蓋到外下方 120° → 寬度）、`overlap_deg`（疊 8°）、`R_top`（弧度：最上片球半徑 123 mm）、`depth`（前後寬 160 mm）、`wrap_lat`（前後包覆角 65°）、`thickness`（板厚 2 mm）、`gap`（片間隙 0.8 mm）、`roll_r`（捲邊半徑 3 mm）、`rivet_r`／`rivet_margin`／`rivet_sink`（鉚釘 4 mm）。

每片甲片的做法：
1. XY 平面畫剖面：兩段同心圓弧（內外半徑差 = 板厚，緯度 ±`wrap_lat`）＋兩條徑向線。
2. `solid.revolve` 繞 Y 軸對稱轉「角寬 w」→ 一片球面帶。
3. 最上片脖子側、最下片下緣：XZ 平面畫小圓，繞 Z 轉成一段管子（捲邊），`solid.move` 轉到邊上，`solid.combine` 合併。
4. `solid.scale` 只壓 Y（球面 → 橢球面），讓前後寬剛好等於 `depth`。
5. 鉚釘 `solid.sphere`：每片中間前後各一顆，沿橢球法線埋 0.45 r。
6. 整組 `solid.move` 繞 Y 轉到自己的角度；每往下一片半徑縮 `thickness+gap`（上片在外）。
7. `appearance.assign` 鋼／黃銅 PBR。
8. 匯出後 `to_game_glb()`：SolidCraft glb（Y-up、公尺）繞 Y 轉 180° 再平移到肩心 (-0.220, 1.378, -0.011)，依材質合成 2 個網格。

數字驗收（每次重跑都自動檢查，不看圖）：
- 沒有捲邊的片：體積跟自己算的公式 V = w·(Ro³−Ri³)/3·2·sin(lat)·sy **比值 1.0000**；有捲邊的片 1.158／1.170（多了管子）
- 鉚釘 8 顆體積誤差 6e-16；12 個實體全部封閉、0 個失敗 feature
- 外框 X/Z 跟取樣算的相差 ≤ 3.6 mm（=捲邊外鼓）
- `inspect.interference`：8 處重疊**全部是鉚釘埋進自己那片**（刻意的），甲片之間 0
- STEP 讀回：12 個實體、全部封閉、總體積 124,265.3 mm³ 跟原本差 4e-15
- 改參數測試：`--n 3 --R 130 --roll 4`、`--n 6 --t 1.5` 都一次重建成功、驗收全過

## 5. 輸出與三角形數（`assets/models/src_char/solidcraft/out/`）

| 檔案 | 內容 |
|---|---|
| `guard13_pauldron_l.step` | STEP AP242，mm，12 個實體（精確 B-rep，460 KB） |
| `guard13_pauldron_l.sc` | SolidCraft 檔，可用 `run --in` 再改 |
| `guard13_pauldron_l.glb` | 遊戲座標、2 網格（`M_steel`／`M_brass`），甲片弦差 1 mm、鉚釘 5 mm |
| `guard13_pauldron_l_lo.glb` | 同上，甲片弦差 2 mm（省面版） |
| `_raw*_lames.glb`／`_raw*_rivets.glb` | SolidCraft 原始匯出（SolidCraft 座標，每個實體一個節點） |
| `guard13_pauldron_l_script.json`／`_measure.json` | 指令腳本、量測結果 |
| `compare.png` | 舊 vs 新，正面／外側面／3/4，同比例 |

| 版本 | 甲片 | 鉚釘 | 合計 | 對舊 320 |
|---|---|---|---|---|
| 舊（13-guard.glb） | 240（3 片、單面、無厚度） | 80（1 顆） | **320** | 1× |
| SolidCraft 預設精度 `standard` | — | — | **225,664** | 705×（不能用） |
| `quality: fine` | — | — | 587,226 | 不能用 |
| 主檔（甲片 chord 1 mm、鉚釘 5 mm） | 1,896 | 384（8 顆 × 48） | **2,280** | 7.1× |
| `_lo`（甲片 chord 2 mm） | 1,340 | 384 | **1,724** | 5.4× |
| 參考：舊版形狀（球面直接切前後）chord 1 mm | 1,532 | 384 | 1,916 | |

新的面數高，主要因為有厚度（內面＋側邊）、捲邊管子、8 顆立體鉚釘；舊的是單面片＋1 顆鉚釘。

外形對照（`compare.py`，同比例正交投影輪廓重疊 IoU）：外側面 **0.907**、3/4 **0.854**、正面 **0.633**。外框 新 19.0 × 18.3 × 16.3 cm vs 舊 19.0 × 18.4 × 16.2 cm。
正面較低是因為新甲片是空心殼（從正面看得到內側的空間，遊戲裡會被手臂擋住），舊的單面片往肩膀中心收得更裡面。

網格屬性：
- **UV：沒有**（SolidCraft 的 glb 只有 POSITION＋NORMAL）
- **法線：有**，方向全部朝外（頂點法線與面法線一致率 100%），硬邊正確（每個 B-rep 面頂點分開）
- **材質：有**，PBR 顏色＋metallic/roughness（原始檔名稱都叫 `Custom`，`to_game_glb` 改成 `M_steel`／`M_brass`），沒有貼圖
- **焊點：沒有**：每個 B-rep 面是分開的頂點，所以甲片網格看起來是 34 個不相連的塊（4 片），鉚釘每顆也有接縫
- **骨架／權重：沒有**

## 6. 之後在 Blender 要做什麼（第 1 輪寫的計畫；實際做法和計畫不同的地方見第 9 節）

1. 開 `13-guard` 的工作檔，匯入 `out/guard13_pauldron_l.glb`（已經在遊戲座標，不用再移）。跟舊 `guard13_pauldron_l` 疊在一起確認位置，再跑 `armor_fit.py audit 13-guard` 看有沒有穿進身體／披風（肩甲下方是 `guard13_gambeson`、外面有 `guard13_cloak`）。
2. **焊點**：Merge by Distance（0.01 mm）→ 每片變一個封閉網格；再 Smooth by Angle 約 30°，保留甲片邊緣的硬邊。
3. **減面**：目標約跟舊的同級。建議甲片 Decimate（Collapse）到約 600～900（高畫質 `_u`），`_m`／`_l` 用 `_lo` 再減到約 300～400；鉚釘改成 6～8 邊的低面半球（每顆 ≤ 24 面）或乾脆烘進法線貼圖。內面看不到的部分（被下一片蓋住的疊區）可以刪。
4. **UV**：每片用 Cylinder/Sphere Projection 或 Smart UV（66°），捲邊單獨一個島，打包後密度跟守衛其他鋼件一致。
5. **材質**：換成守衛原本的 `M_steel.001`／`M_brass.001`（同一張貼圖集），不要用 SolidCraft 的佔位色。
6. **綁骨**：綁到守衛的 Armature，權重用 Data Transfer 從舊 `guard13_pauldron_l` 抄（Nearest Face Interpolated），再手調：上片偏鎖骨／肩、下片偏上臂；確認抬手動畫每格不穿模（`armor_fit.py` 抽格）。
7. **右肩甲**：X 鏡像（記得翻面／重算法線）、改名 `guard13_pauldron_r`。
8. 換掉正式檔前：先給使用者看圖（NPC 外觀規則）；換完跑 `make_lods.py`、`make_toon_lod.py`、`make_lods.py stats`、`tools/build_models_index.py`。

## 7. 遇到的問題（含失敗）

| 問題 | 處理 |
|---|---|
| 預設網格精度 `standard` 匯出 225,664 面（5.4 MB），`fine` 58 萬面 | 一定要給 `chord`（mm）；甲片 1～2 mm、小鉚釘 5 mm。實測 glb：chord 0.2→7,600、0.5→4,868、1→3,324、2→2,724、5→1,192（舊版形狀） |
| 同一弦差下 OBJ 比 GLB 多 2～3 倍面（OBJ 預設 `curved_faces: shaped`） | 遊戲用 glb；要 OBJ 時加 `curved_faces: chord` |
| 小球（4 mm 鉚釘）在 chord ≤ 2 mm 時每顆 224 面 | 甲片、鉚釘分開匯出不同弦差 |
| 第一版「球面直接用 y=±80 切前後」：正面輪廓重疊只有 0.336 | 改成「緯度包覆＋Y 壓扁」（`wrap_lat`），正面 0.633、外側面 0.882→0.907、3/4 0.705→0.854 |
| 非等比 `solid.scale` 把球面變成 NURBS，STEP 115 KB → 460 KB | 可接受 |
| `run --save` 覆寫時留 `.sc.bak` | 腳本先刪舊 .sc |
| 中文輸出亂碼（`python -I` 會忽略 `PYTHONIOENCODING`） | 改用 `python -I -X utf8` |
| trimesh `split` 需要 networkx | venv 補裝 |
| SolidCraft 指令本身 | **0 次失敗**：內建 `reference.md` 寫清楚平面軸向、id 規則，第一次就建成；`solid.move` 繞 +Y 的方向先用一顆球實測（(100,0,0) 轉 90° → (0,0,-100)，右手定則） |

## 8. 優缺點、適不適合這個專案

優點：
- 真參數化：層數、弧度、厚度、捲邊改一個數字 3 秒重建，形狀乾淨（同心、等厚、對稱）
- 可以完全無頭（CLI＋JSON），Python 算位置，好寫成工具、好進 git（腳本 12 KB）
- 量測很強：體積、外框、封閉、干涉、STEP 讀回都有，能「用數字驗收」，符合專案規則
- 匯出 STEP（給 CAD）、glb（有法線、硬邊正確、PBR 材質）
- 內建給 AI 的建模指南（`solidcraft-cli skill ...`），省很多試錯

缺點：
- 匯出網格不是遊戲網格：沒 UV、頂點不焊、沒骨架，預設精度離譜；一定要 Blender 後處理
- 只適合「由幾何運算組成」的形狀，有機曲面（臉、布、怪物）做不了
- 面數天生偏高（有厚度、圓角、捲邊都會變多面），要靠 chord＋減面控制
- 執行檔大（CLI zip 165 MB、GUI 208 MB）

適合的物件（形狀明確、對稱、會重複出現的硬物件）：
- **盔甲板件**：肩甲、護膝（`guard13_knee_l`）、護腕（`vambrace`）、頭盔（revolve＋切口）、胸甲的捲邊與鉚釘排列
- **劍、槍頭**：劍身用 loft 截面＋血槽（fuller）切、護手、劍首；`guard13_sword`、`guard13_spear` 這類
- **門窗五金**：鉸鏈、門環、門閂、鎖、釘頭、窗框、招牌托架、燈籠骨架、木桶鐵箍、盾牌邊框＋盾心
不適合：人物、衣服布料、怪物、地形、植物。

建議下一步：
1. ~~等 Blender 空出來做成遊戲網格~~（第 9 節已做）：給使用者看 `out/guard_compare.png`，決定要不要換正式檔。
2. 如果流程順，把 `pauldron.py` 的「產生腳本 → CLI → 驗收 → 轉遊戲座標」抽成共用模組，下一個試劍（`guard13_sword`）或門鉸鏈。

## 9. 第 2 輪：Blender 做成遊戲版、換進守衛候選檔（2026-12-14 下午）

### 9.1 檔案
| 檔案 | 內容 |
|---|---|
| `assets/models/src_char/solidcraft/pauldron_game_blender.py` | Blender 裡跑（MCP `execute_blender_code`）：照參數重拓樸低模、加厚、捲邊、鉚釘、平滑、UV、驗收、匯出 |
| `assets/models/src_char/solidcraft/make_guard_candidate.py` | venv Python：抄權重、鏡像右肩甲、GLB 手術換進守衛（其他網格、材質、骨架、動畫位元組不動） |
| `out/guard13_pauldron_l_game_hi.glb`／`_game_lo.glb` | Blender 匯出的左肩甲遊戲網格（無骨架） |
| `assets/models/chars/13-guard_scpauldron.glb`（5.95 MB）／`13-guard_scpauldron_m.glb`（3.58 MB） | 候選檔：底＝現在的 `13-guard.glb`／`13-guard_m.glb`（c2fh 臉＋布料版），只換 `guard13_pauldron_l／_r` |
| `out/guard_compare.png` | 舊 vs 新：全身正面、全身 3/4、左肩特寫（3/4、外側面、正面），Blender Eevee 算圖 |

重跑順序：`pauldron.py`（SolidCraft）→ Blender 匯入 `out/guard13_pauldron_l.glb` 當參考 → `G.rebuild()` → `make_guard_candidate.py` → `armor_fit` audit。

### 9.2 實際做法（跟第 6 節計畫不同的地方）
1. **焊點**：Merge by Distance 0.1 mm，1,420 → 956 頂點、4 個封閉島、非流形邊 0（這步沒問題）。
2. **減面：Decimate 不能用**，改成「照參數重拓樸」：
   - Decimate（collapse）直接減：ratio 0.45 → 852 面，但 48 對三角形自交、體積 -4%；ratio 0.15 → 284 面、176 對自交、偏差 3.7 mm（2 mm 薄殼的內外兩面互相穿過）。
   - 刪內面 → Decimate 外表面 → Solidify：936 面還有 170 對自交（捲邊半徑 3 mm 處最糟）。
   - 最後：每片外表面直接用 `pauldron.py` 的同一套公式取格點（方位角 × 緯度），Solidify 2 mm 往內（補邊、等厚），捲邊另做細管、鉚釘做低面半球。頂點都在 SolidCraft 曲面上（高畫質最大離 SolidCraft 網格 2.3 mm）。
3. **平滑**：Smooth by Angle 30°（保留甲片邊緣硬邊）。
4. **UV**：Smart UV Project 66°＋打包 0～1（守衛每個鋼件本來就是自己一張 0～1 UV，共用 `guard13_steel_c` 貼圖）；材質換成 `M_steel.001`（雙面、有貼圖）／`M_brass.001`。
5. **權重**：沒在 Blender 綁（避免整隻角色重匯出把其他東西改掉）。在 Python 裡對每個新頂點找舊肩甲表面最近的三角形，用重心座標內插舊權重（JOINTS 直接沿用同一個 skin 的編號），取前 4 大。用到的骨：clavicle、upperarm、neck_01、spine_03（高畫質下緣有一點 lowerarm）。最遠的頂點離舊肩甲 2.8 cm。
   - 比較過「從身體抄」（armor_fit 的 weights_from_body）、「各半」、「身體 25%」：手機右肩甲動畫最大穿透 12.7%（舊肩甲抄）／17.1%（身體抄）／15.7%（各半）／15.0%（身體 25%）→ **舊肩甲抄最好**。桌機「身體 25%」最大值低一點（4.2% vs 6.0%）但平均差不多，為了兩版一致，都用舊肩甲抄。
6. **右肩甲**：左的 x 取負、法線 x 取負、三角形繞序反過來，權重從舊右肩甲抄。
7. **換進守衛**：直接改 GLB（新 accessor 加在 BIN 後面），舊肩甲的 accessor 留著沒人用（多約 30 KB）。

### 9.3 套上守衛後改參數（SolidCraft 參數化的好處）
第 1 版參數套上守衛：靜止就有 7.4% 頂點穿進 gambeson（最深 1.3 cm），位置在最上片脖子側（β≈-36°）和最下片下緣（β≈120°）。
用 armor_fit 的量法（`requirement()`：甲片內面要離 gambeson ≥ 2 mm、外面再加甲厚 1.5 mm）對解析曲面取樣，掃 48 組參數（R_top 123／128／133／138 × beta_end 120／114／108 × beta_start -35／-28 × wrap_lat 65／58），
`beta_start` -28 是關鍵；選改動最小、包覆角不變的 **R_top 128、beta_end 114、beta_start -28**（取樣穿透 0、間隙不足 0）。改 `pauldron.py` 的 3 個數字重跑，SolidCraft 驗收全過（體積比 1.0000、0 失敗）。

低模的兩個補償（只在 Blender 低模，SolidCraft 檔不變）：
- 高畫質：R 變大後弦的下垂量變大，片間隙 0.8 mm 時相鄰甲片 36 對三角形互穿 → 低模片間隙 1.5 mm（1.2 mm 剛好 0）。
- 低畫質：方位角只有 2 段，片間隙 2.5 mm 才不互穿；但下面幾片往內縮，手機右肩甲動畫穿透變大 → 整組半徑 +6 mm（+3 mm：12.7%，+6 mm：11.5%）。
- 鉚釘：低模的弦會凹進去，鉚釘底圈懸空最多 2.6 mm → 每顆沿法線往下移到埋進 0.5 mm（之後全部 ≤ 0）。

### 9.4 數字
| 項目 | 舊肩甲（每邊） | 新：桌機（每邊） | 新：手機 `_m`（每邊） |
|---|---|---|---|
| 三角形 鋼＋黃銅 | 240＋80＝320（手機 140＋28＝168） | **728＋144＝872**（≤ 900） | **276＋48＝324**（約 300） |
| 甲片 | 3 片單面、1 顆鉚釘 | 4 片 2 mm 厚＋2 條捲邊＋8 顆鉚釘 | 同左（捲邊 3 邊管、鉚釘 1 圈） |
| 甲片之間互穿 | — | 0 | 0 |
| 離 SolidCraft 曲面最大 | — | 2.3 mm | 6.0 mm（含 +6 mm 補償） |
| UV／法線／材質 | 有 | 有／有（30° 硬邊）／M_steel.001、M_brass.001 | 同左 |
| 外框（左，公尺） | x -0.339～-0.149、y 1.316～1.501 | x -0.338～-0.157、y 1.327～1.504 | x -0.343～-0.154、y 1.326～1.511 |

`armor_fit.py` audit（靜止＋每段動畫抽 6 格，idle／lean_out／talk／walk／wave；肩甲那兩列）：

| 檔案 | 靜止穿透 | 間隙不足 | 最小間隙 | 懸空 | 動畫穿透 左（平均／最大） | 動畫穿透 右（平均／最大） |
|---|---|---|---|---|---|---|
| `13-guard.glb`（舊肩甲） | 0% | 0% | 0.55／0.40 cm | 無 | 0.0／0.0% | 1.9／7.2% |
| `13-guard_scpauldron.glb` | 0% | 左 0.5%、右 1.2%（最多差 0.39 cm） | -0.19／-0.15 cm（在 0.2 cm 容許內） | 無 | 0.0／0.0% | **1.1／6.0%** |
| `13-guard_m.glb`（舊肩甲） | 0% | 0% | 0.39／0.40 cm | 無 | 0.3／1.5% | 2.9／9.6% |
| `13-guard_scpauldron_m.glb` | 0% | 右 0%（左 0%） | 0.43／0.13 cm | 無 | 0.0／0.0% | **3.2／11.5%**（最糟 lean_out 2.25 s） |

其他甲片（胸甲、護腕、護膝、鎖子甲）數字跟底檔一模一樣（沒動）。

### 9.5 遇到的問題
| 問題 | 處理 |
|---|---|
| Decimate 讓 2 mm 薄殼自交（見 9.2） | 改照參數重拓樸 |
| Blender 匯出用 `export_materials="PLACEHOLDER"` 不寫 materials 陣列 | 換進守衛時用節點名分材質（`*_rivets`＝黃銅） |
| trimesh 找最近點要 `rtree` | venv 補裝 |
| Blender 物件名重複變成 `.002`（舊網格資料還在） | `rebuild()` 先刪 `pauldron_*` 物件和沒人用的網格 |
| 對照圖第一次：新肩甲的外側特寫被前面的舊守衛擋住（兩隻並排、正交相機從 -X 看） | 特寫時只開要拍的那一隻 |
| 手機右肩甲動畫最大穿透 11.5%，比舊的 9.6% 高 | 試過權重 4 種、半徑 +3／+6 mm，還沒追平；平均 3.2% vs 2.9%。要再好可以：手機低模方位角 3 段（約 400 面）、或 lean_out 那格用 armor_fit 的身體內收 |

### 9.6 還沒做
- `13-guard_u.glb`（極高）、`13-guard_toon_l／_m.glb`（動漫版）沒換：候選通過再跑 `make_lods.py`／`make_toon_lod.py`。
- 沒在遊戲裡實機看過；沒跑 `build_models_index.py`（候選檔不是正式檔）。
- Blender 場景已清空。

## 10. 第 3 輪：通用規則「能對稱就只做一半再鏡像」＋手機版修正（2026-12-14 晚）

使用者看了第 2 輪的 `guard_compare.png`：「很多外型能用左右對稱，可以減少建模量，要改」，選「肩甲先改＋寫成之後的通用規則」。

### 10.1 通用規則（之後所有硬物件、盔甲、劍、頭盔、盾、門窗五金都照做）
1. **先找對稱面**：每個零件自己的對稱面（不是角色的左右）。例：肩甲＝前後（甲片的前後中線）、胸甲／頭盔／盾＝左右、劍身＝左右＋前後（兩個面 → 只做 1/4）、鉸鏈＝看形狀。
2. **SolidCraft 只建一半**：剖面只畫到對稱面為止（剖面要剛好切在對稱面上，不能留縫、不能重疊），小零件（鉚釘、螺絲、耳片）只放一半，最後用 `pauldron.py` 的 **`mirror_half(add, bodies, plane, join, copy_names)`**：
   - `join=True`：跨對稱面的件（甲片、劍身、盾面）鏡像後跟原本那一半合併成一個實體。
   - `join=False`：不跨對稱面的小零件，鏡像成另一個實體（SolidCraft 命名「原名 (2)」）。
   - 對稱面要在「最後位置」也成立：先轉到位置再鏡像也行，只要轉軸在對稱面上（肩甲繞 Y 轉，對稱面 XZ 包含 Y 軸）。
3. **Blender 低模只做一半**：格點、管子、鉚釘都只生一半 → 加厚 → 刪掉接縫上的補邊面 → 在一半上做 UV → `pauldron_game_blender.py` 的 **`mirror_half_bmesh(bm, axis, plane, merge_dist)`** 鏡像＋焊接縫（UV 照抄＝左右共用同一塊 UV，省一半貼圖空間）。
   - 坑 1：`bmesh.ops.mirror` 不會把鏡像面的繞序反過來 → 新的一半法線朝內（肩甲體積算出 -5 cm³），`mirror_half_bmesh` 已經自動翻。
   - 坑 2：Solidify 的內面頂點沿頂點法線位移，接縫那排會偏離對稱面最多 0.5 mm → 接縫補邊面刪不掉、焊不起來（16 條邊被 4 個面共用）。要先把 1 mm 內的頂點拉回對稱面。
   - 坑 3：緯度段數、管子段數要偶數（一半各一半）。
4. **本來就不對稱的部分照舊做，並寫在腳本註解裡**（不要硬拆）。
5. **左右成對的件**（左肩甲／右肩甲、左右護膝）：照舊只做左邊，右邊用鏡像（`make_guard_candidate.py`：x 取負、繞序反過來），權重各自從舊的那一邊抄。
6. `armor_rules.json` 的甲片可以加 `"symmetry"`：`front_back`／`left_right`／`none`（只是標記，armor_fit.py 不讀；跟 `pair` 不同）。

### 10.2 肩甲：哪裡對稱、哪裡不對稱
| 部分 | 對稱？ | 做法 |
|---|---|---|
| 每片甲片的前後（SolidCraft XZ 平面，y=0） | 對稱 | 只建 y≥0（後半），鏡像合併 |
| 捲邊管（最上片脖子側、最下片下緣） | 前後對稱 | 只轉 0～amax，鏡像合併 |
| 鉚釘（每片前後各一顆） | 前後對稱 | 只放後面那顆，鏡像成另一顆 |
| 上下疊層（每片半徑不同、各自的 β） | **不對稱** | 照舊每片各做（迴圈） |
| 捲邊只在最上片、最下片 | **不對稱** | 照舊 |
| 每片自己的上下（θ 方向） | 甲片本身對稱，但捲邊只在一邊 → 不拆 | 照舊 |
| 左肩甲 ↔ 右肩甲 | 對稱（pair） | 照舊：右＝左鏡像 |

### 10.3 數字：整片建 vs 只做一半
SolidCraft（`pauldron.py`，`symmetric=True`；`False` 可重現整片版）：
| 項目 | 整片建（第 2 輪） | 只做一半（第 3 輪） |
|---|---|---|
| 指令數 | 58 | **56**（球 8→4、加 2 個 mirror；鏡像的鉚釘不改名，省 4 個 rename） |
| 參數數 | 14 | 14＋`symmetric` |
| 每片剖面弧長 | 緯度 -65°～65° | 0°～65°（一半） |
| 總體積 | 120,709.14 mm³ | 120,709.14 mm³（差 3.6e-15） |
| 每個實體外框 | — | 12 個實體外框差 0.0000 mm |
| B-rep 面數（無捲邊片／有捲邊片） | 6／10 | 8／13（非等比壓扁後的 NURBS 面在接縫沒合併；鏡像後再壓扁可以合併，但每片要多 1 個 mirror） |
| STEP 大小 | 460 KB | **260 KB** |
| glb（chord 1 mm）甲片三角形 | 1,900 | **1,740** |

Blender 低模（`pauldron_game_blender.py`）：
| 項目 | 整片（第 2 輪） | 一半＋鏡像（第 3 輪） |
|---|---|---|
| 程式產生的格點／管子／鉚釘 | 全部 | 一半（另一半鏡像） |
| UV | 整片 Smart UV | 一半 Smart UV，左右共用 |
| 高畫質 lat 段數 | 7 | 6（要偶數） |
| 高畫質 每邊三角形 | 728＋144＝872 | **648＋144＝792** |
| 低畫質 每邊三角形 | 276＋48＝324 | 276＋48＝324 |
| 離 SolidCraft 曲面最大 | 2.28 mm／6.0 mm | 2.35 mm／6.1 mm |
| 甲片非流形邊（接縫焊好） | 0 | 0 |
| 甲片之間互穿 | 0 | 0 |

### 10.4 手機版修正：右肩最糟一格 ≤ 9.6%
| 試法 | 手機右肩 動畫穿透（平均／最大） |
|---|---|
| 第 2 輪（方位角 2 段、片間隙 2.5、半徑 +6） | 3.2％／11.5% |
| 方位角 3 段（404 面），片間隙 1.5 | 4.0％／14.8% |
| 方位角 3 段，半徑 +3／+6 | 3.9％／13.7%、3.6％／13.5% |
| 上面兩片改用身體權重（β<10～30° 漸變，4 種） | 最好 3.4％／12.3% |
| **方位角 2 段＋gambeson 局部內收（採用）** | **1.5％／8.0%**（舊肩甲 2.9％／9.6%） |

穿透位置：上面兩片的後端（β -29°～19°、靠背那頭）在 lean_out 時被 gambeson 頂出（彎腰時背上的 gambeson 往上），不是低模精度的問題，所以加段數、改權重都沒用。
局部內收（`make_guard_candidate.py` 的 `tuck_under()`）：靜止＋每段動畫抽 6 格，找被肩甲碰到的 gambeson 頂點，沿靜止法線往內收，高斯 2 cm 平滑、左右對稱取大、**累計上限 1.2 cm**，4 輪。
- 沒有累計上限時會一路收到 2.1 cm（桌機）／2.9 cm（手機），凹太深 → 加上限。
- 只動肩甲底下的 gambeson 外層：桌機 78 個、手機 51 個頂點（y 1.29～1.50 m），平均 4.1／5.5 mm；離身體皮膚最近仍是 49.5 mm（沒有穿進身體）；內襯（M_gambeson_in）在肩部沒有頂點，不受影響。
- 桌機也一起做（不然右肩最大 8.0%，比舊的 7.2% 差）。

### 10.5 最後的 armor_fit audit（候選檔）
| 檔案 | 靜止穿透 | 間隙不足 | 懸空 | 右肩 動畫（平均／最大） | 左肩 | 胸甲 動畫（平均／最大） |
|---|---|---|---|---|---|---|
| `13-guard.glb`（舊） | 0% | 0% | 無 | 1.9％／7.2% | 0／0 | 2.8％／6.1% |
| `13-guard_scpauldron.glb` | 0% | 0% | 無 | **0.5％／2.5%** | 0／0 | 2.8％／6.1% |
| `13-guard_m.glb`（舊） | 0% | 0% | 無 | 2.9％／9.6% | 0.3％／1.5% | 3.8％／7.5% |
| `13-guard_scpauldron_m.glb` | 0% | 0% | 無 | **1.5％／8.0%** | 0／0 | 3.9％／7.5% |

其他甲片（護腕、護膝、鎖子甲）跟底檔一樣。對照圖 `out/guard_compare.png` 重出（特寫關掉披風：披風蓋住肩甲，開著拍新舊只差 1～2% 像素）；對照圖腳本 `guard_compare_blender.py`。

### 10.6 檔案（這輪新增／改）
- `pauldron.py`：`symmetric` 參數、`mirror_half()`、`rivet_names()`
- `pauldron_game_blender.py`：只做一半、`mirror_half_bmesh()`、`_ops_ctx()`（MCP 從計時器執行時沒有作用中物件，ops 一律 temp_override）
- `make_guard_candidate.py`：`tuck_under()`
- `guard_compare_blender.py`：對照圖（新）
- `assets/models/src_char/armor_rules.json`：`guard13_pauldron_l／_r` 加 `"symmetry": "front_back"`、說明加欄位解釋
