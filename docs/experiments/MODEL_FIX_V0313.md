# V0.3.13 人物模型三項修正（2026-12-15）

來由：`MODEL_AUDIT_V0312.md` 第 9 節「沒修、留下來的」其中三項。使用者交代「不要吵我」，所以中途沒有提問，一路做完。
規則：Blender 一律用本機 4.3.2＋MCP。改 glb 前先把原檔備份到 `old/V0.3.12/assets/models/chars/`（同相對路徑），改完的檔共面要 0。

## 1. 主角頭髮離耳朵上緣太近（H4）

### 量法
- 標準量法 `face_sketch_detail.py hair`（在 MCP 裡開 `src/work/01-hero_new_body.blend`，設 `FACE_VARIANT=new`，直接呼叫 `hair_check`）：
  三角形 11,982、透膚 0%、穿模頂點 72／7,710、**耳上最近 0.3 mm（< 0.5 mm 的有 13 個）**、髮際線瞳孔上 30.0 mm、鬢角最低在耳上緣下 39.5 mm。
  遊戲用的 `01-hero.glb` 跟 `01-hero_new.glb` 大小相同，是 heronew 這條流程做出來的，所以量的是 `01-hero_new_*.blend`。
- 遊戲 GLB 裡耳朵已經跟皮膚合成同一個材質，所以另外寫了 `tools/hair_ear_v0313.py`：把 `.blend` 的 ears 材質頂點存成 `tools/hair_ear_ref_v0313.npz`。
  GLB 皮膚上三個頂點都在參考耳朵點 0.4 mm 內的三角形就算耳朵。
  - GLB 的綁定姿勢跟 body.blend 完全一樣（ICP 平移 T＝0）。用 Blender 匯入 GLB 看到的 1.25 mm 偏移，是匯入時套了姿勢造成的。
  - `_u`（細分過，耳朵邊緣縮了 1～2 mm）和動漫版（減過面）的頂點不在參考點上。這兩種改用「三角形重心最近的 `01-hero.glb` 皮膚三角形是不是耳朵」來判斷。
  - 一開始 `_u` 也用 ICP 對齊，結果細分過的皮膚縮了，把 T 帶偏到 −1 mm，耳朵找不到。所以預設不做 ICP。
- H4 的範圍跟 hair_check 一樣：|x| > 55 mm、耳上緣 −4～+15 mm、耳前後 ±15 mm 內的頭髮頂點，量到耳朵面的最近距離。
- H3（頭髮頂點在皮膚內）也用 hair_check 的同一套判斷：從頭中心往外打射線，先打到的皮膚面（含耳朵）如果背對射線，就算在皮膚內。量的是 GLB 全部頭髮頂點。

### 修前（V0.3.12 的遊戲檔；上一版共面修正推開的是重疊的髮片，貼耳朵的是頭皮殼 M_hair_base，所以沒有改善）

| 檔案（畫質） | 頭皮殼離耳朵最近 | < 0.5 mm 的頂點 | 髮片離耳朵最近 | H3 在皮膚內 |
|---|---|---|---|---|
| `01-hero.glb`（高） | 0.298 mm | 5 | 4.25 mm | 114／15,418 |
| `01-hero_u.glb`（極高） | 0.285 mm | 14 | 4.17 mm | 245／16,750 |
| `01-hero_toon_m.glb`（中，動漫） | 0.324 mm | 1 | （跟頭皮殼合成一個網格） | 1,062／6,354 |
| `01-hero_toon_l.glb`（低，動漫） | 13.39 mm | 0 | — | 不用修 |

### 修法：`tools/hair_ear_fix_v0313.py`（在 Blender MCP 裡跑，直接改 GLB 頭髮頂點的綁定姿勢位置，權重、UV、法線都不動）
1. **標準版 `01-hero.glb`、動漫中 `_toon_m`**（`run`）
   - 離耳朵不到 1.5 mm 的頭髮頂點，沿「耳朵最近點 → 頭髮頂點」的方向推到 1.5 mm。周圍 5 mm 內的頭髮頂點用平滑權重跟著移動。
   - 如果這個頂點本來就貼著頭皮（離頭皮 < 2.5 mm），就拿掉往頭皮法線方向的分量，只沿頭皮切線推。推完再貼回原本離頭皮的距離，所以不會穿進頭皮，也不會浮起來。
   - 推完以後，H3 新變成「在皮膚內」的頂點沿原路退回（二分法）。
2. **極高 `_u`**：`_u` 是標準版細分出來的（原頂點不動，新頂點在邊中點），所以分四步：
   1. `transfer`：把標準版修前到修後的位移，用重心座標搬到 `_u`。
   2. `run`：推開距離 1.5 mm、帶動半徑 3 mm、不貼頭皮。`_u` 的皮膚細分後離頭皮殼 2.4 mm，貼回頭皮距離的步驟反而會把頂點拉跑。
   3. `revert_h3`：跟修前比，新變成在皮膚內的頂點退回。
   4. `search_fix`：剩下還不到 1.2 mm 的頂點，試 300 個方向 × 0.1～2 mm，找最小的一個位移。
3. 同位置的分身頂點（UV 縫）位移相同，不會裂開。
4. 正式寫檔用 `HF.pipeline(<old/V0.3.12/...chars>, <assets/models/chars>, <暫存>)` 重跑，跟試做的輸出逐位元組相同（md5 一樣）。

### 修後

| 檔案 | 頭皮殼離耳朵最近 | < 0.5 mm／< 1 mm | 動到的頂點 | 最大位移 | H3 在皮膚內 | 共面 |
|---|---|---|---|---|---|---|
| `01-hero.glb` | **1.244 mm** | 0／0 | 11 | 1.23 mm | 114 → **113** | 0 |
| `01-hero_u.glb` | **1.269 mm** | 0／0 | 58 | 1.60 mm | 245 → **245** | 0 |
| `01-hero_toon_m.glb` | **1.500 mm** | 0／0 | 1 | 0.78 mm | 1,062 → **1,062** | 0 |

- 髮片離耳朵的距離不變（4.2 mm 以上）。
- 標準版裡貼著頭皮的頭皮殼頂點，修前修後離頭皮的距離一樣（0.30／0.33／0.79 mm），沒有浮起來。
- 逐 accessor 比對：每個檔只有頭髮那一個 POSITION 改了，節點、網格、材質、權重、動畫、檔案大小都跟原本一樣。所以布料（cloth_fit）和盔甲的數字一定不變。
- `float_fix check`：頭髮沒有被報懸空。皮帶、靴扣的「待修」修前就有，人物的懸空要用 cloth_fit 判斷，這不是這次造成的。
- `lods.json` 已用 `make_lods.py stats` 更新，只有 01-hero 的 高／中／極高 三個雜湊改變。
- 截圖（Blender，材質著色，右側近照）：修前 `docs/experiments/img/v0313_hair_ear_before.png`、修後 `docs/experiments/img/v0313_hair_ear_after.png`。
  頭皮殼被髮片蓋住，外觀看不出差別，沒有縫，也沒有髮片浮起來。

### 失敗的嘗試
- 直接沿「離開耳朵」的方向推、不管頭皮：頭皮殼卡在耳朵和頭皮的夾縫裡，往內推會進頭皮，H3 從 114 變 115。在 `_u` 上推到 3.3 mm 還停在 0.304 mm。
- `_u` 只做 transfer：還剩 0.292 mm。細分後耳朵邊緣也鼓起來，所以還要再推一次。
- `_u` 用貼頭皮的版本（HUG 2.5 mm）：位移 2～3 mm，太大。
- `01-hero_m.glb`（寫實手機版，是動漫版的來源，遊戲不載）也能修（0.29 → 1.49 mm），但這個檔本來就有 119 對共面，不在這次範圍內，所以**沒有改**。以後重產 `_toon_m` 的話，要對新檔重跑 `run`。

### 來源檔
`01-hero_new_body.blend` 跟 `hair_cards.py` 沒有改（`hair_cards.py` 有別的 session 還沒提交的改動）。
以後重建主角的話，匯出後要對 `01-hero.glb` 和 `_u`、`_toon_m` 重跑 `HF.pipeline`。

## 2. 守衛手機版 `13-guard_m.glb` 胸甲動畫穿透

### 原因（`armor_fit audit`，5 段動畫 × 6 格）
- 胸甲 平均 3.9%、最差 7.5%（idle、walk、talk 這三段手臂垂下）。對照：高畫質 `13-guard.glb` 的胸甲是 2.8%／6.1%，也不到 2%。
- 會穿透的有 142／993 個頂點，都在胸甲左右兩側（x ±19 cm、高 100～130 cm）。在最差的那一格，74 個穿透頂點中：
  - 62 個在 gambeson **袖子**裡（中位 4 mm、最深 1.9 cm）：手臂垂下時，袖子貼到胸甲側面。
  - 12 個是彎腰時壓進軀幹 gambeson。
  - 另外，袖子本身就有 23 個頂點插進軀幹（最深 8.7 cm，在腋下）。

### 嘗試（數字都是胸甲的動畫穿透：平均／最差）

| 做法 | 結果 |
|---|---|
| 原權重 | 3.87／7.45 |
| 權重抄 gambeson（rest 時最近 3 點），σ 2／4 cm／全部，強度 0.5／1 | 3.85～3.87／7.45（**沒效**：rest 時最近的是軀幹，不是袖子） |
| 權重抄 皮膚＋內層 | 3.87／7.45（沒效，跟 V0.3.12 一樣） |
| 權重抄「idle 姿勢下最近的袖子」 | 4.9～8.5／8.4～13.6（**更差**：其他動畫裡胸甲會被手臂拉走） |
| 只把側面往內收（袖子深度＋2～3 mm，不超過跟軀幹 gambeson 的空間），σ 1.2／2 cm | 2.70／4.13、2.43／4.03，但動到 678～902 點、最多 3 cm |
| 同上加上往外推（穿進軀幹的），上限 1.5 cm，4 輪 | 1.59／3.02，但「在袖子裡」的判斷太寬（帶號距離在開放網格上不可靠）→ **整片胸甲縮了 1.5 cm**（胸厚每邊 +2.37 → +0.91 cm，低於 1.2 cm 的規定），不採用 |
| 同上 8 輪 | 2.16／3.63（會來回震盪） |
| **採用**：只處理 audit 真的算穿透的頂點，而且「袖子深度 ≈ 穿透量」才當成袖子 → 往內收；其他的往外推；4 輪；最後 `pull_in` | **1.50／3.02** |
| 採用版改成 7 輪、多推 4 mm | 1.6／3.0（卡住：剩下 54 點側面已經沒有空間可以往內收） |

### 修法：`tools/guard_m_fit_v0313.py`（純 Python，用 `armor_fit` 的 Surface／smooth_field／pull_in，跟 armor_fit 一樣不用 Blender）
- 每一輪抽 5 段動畫 × 6 格，對「audit 算穿透」的胸甲頂點處理：
  - 穿的是袖子：往軀幹收「深度＋3 mm」。上限是 rest 時跟軀幹 gambeson 之間的空間：要留 gap_under 2 mm＋外面甲厚 1.5 mm＋1 mm。
  - 穿的不是袖子：往外推「深度＋3 mm」。
- 位移場用 `smooth_field` 處理（高斯 σ 2 cm，同時滿足下限），每個點累計最多移 1.5 cm。共 4 輪。
- 最後 `pull_in`：這次是 0 點。在不採用的那版裡，有 2 個 gambeson 點穿出胸甲。

### 修前 → 修後（`13-guard_m.glb`）

| 項目 | 修前 | 修後 |
|---|---|---|
| 胸甲 動畫穿透 平均／最差 | 3.9%／7.5% | **1.5%／3.0%** |
| 胸甲 靜止穿透／間隙不足 | 0.0%／0.0% | 0.0%／0.0% |
| 胸甲 最小間隙／接觸 | 0.30／0.30 cm | 0.30／0.30 cm |
| 內層穿出 | 0 | 0 |
| 胸甲位移 | — | 519／993 點 > 0.5 mm，中位 0.6 mm，最大 15 mm（側面腋下） |
| 腰寬（每邊加寬） | 35.0 cm（+2.20） | 33.2 cm（+1.30，還在 1.2～3 cm 的規定內） |
| 胸厚、胸寬、肩寬 | 30.1／26.3／68.7 cm | 30.1／26.3／68.7 cm（不變） |
| 其他甲片 | — | 完全不變（肩甲右 1.5／8.0、膝甲右 7.3／7.8，原本就這樣，見下面「沒做到」） |
| 共面 | 0 | **0**（收完胸甲後跟背帶 baldric 有 1 對共面，MCP 跑 `coplanar_fix.fix(off=0.003)` 把背帶 8 個頂點推開 2.9 mm） |
| 懸空（float_fix check） | 12 群（手套、長矛） | 12 群，一樣（修前就有，不是這次造成的；armor_fit 的懸空是 []） |

**沒做到**：胸甲最差 3.0%，沒有到目標的 ≤ 2%（平均 1.5% 有到）。剩下的 54 個側面頂點已經貼著軀幹 gambeson，沒有空間再往內收。
要再降，得從下面選一個：
- 待機和走路的手臂再往外張幾度（動畫在 GLB 裡，所有畫質共用）。
- 腋下的袖子往外收（袖子本身就插進軀幹 8.7 cm）。
- 胸甲的腋下開口挖深（改造型）。

另外，同一個檔的右肩甲（最差 8.0%）、右膝甲（平均 7.3%）也偏高，這次沒動。這個檔遊戲不載（中畫質用 `13-guard_toon_m`）。

## 3. 07～22 人物極高畫質 `_u` 的重複 primitive

### 名單（numpy 檢查同一網格裡「同材質、POSITION／索引完全一樣」的 primitive）

| 檔 | 重複 primitive | 多出的三角形 | 共面（修前） |
|---|---|---|---|
| 07-tavern_u | 2 | 9,088 | 12,004 對 |
| 08-tailor_u | 2 | 10,048 | 8,754 |
| 09-bookseller_u | 1 | 1,664 | 1,122 |
| 10-blacksmith_u | 1 | 3,488 | 2,814 |
| 11-herbalist_u | 2 | 4,768 | 1,476 |
| 12-fruit-seller_u | 2 | 4,016 | 1,550 |
| 18-granny_u | 2 | 8,128 | 8,964 |
| 21-coop-swordmaster_u | 1 | 3,224 | 2,925 |
| 13、14、15、17、19、20、22 | 0 | 0 | 0／65／144／153／31／0／15（不是重複，沒改） |
| 16-couple-man_u | 1（V0.3.12 去重後留下的 1 個退化三角形） | 1 | 0（已提交，沒改） |

名單跟 V0.3.12 稽核一樣（07、08、09、10、11、12、18、21）。

### 修法
- 在 Blender MCP 裡呼叫 `coplanar_fix.dedupe(in, out)`：先輸出到暫存資料夾，用 numpy 驗證通過後，再就地寫入。就地寫的檔跟暫存版 md5 相同。
- 驗證結果：節點結構一樣、primitive 數一樣（25／24／29／24／35／26／23／30）、材質順序一樣、動畫 5、skin 1。
  三角形剛好少掉重複的那些，例如 07：132,492 → 123,404。
- 去重後還有 46／12／43／12／173／6／0／356 對共面（不是重複造成的，是原本的零件疊在一起）。照規定一定要歸 0，所以接著在 MCP 裡跑 `coplanar_fix.fix(off=0.003)`。8 個檔全部 **0**。
  - 07：整塊平移 10 塊、推頂點 63＋7 組
  - 08：推 25＋4 組
  - 09：整塊 10 塊、推 47＋6 組
  - 10：整塊 8 塊
  - 11：整塊 82＋4 塊、推 85＋7 組
  - 12：整塊 1 塊、推 13 組
  - 18：只有去重留下的退化三角形 1 個
  - 21：整塊 104＋15＋1 塊、推 450＋63＋3 組
- 這 8 個檔是別的 session 還沒提交的檔：**只改硬碟，沒有 git add**。原檔備份在 `old/V0.3.12/assets/models/chars/`。

## 改了哪些檔

**要提交的（這個 session 做的）**
- `assets/models/chars/01-hero.glb`、`01-hero_u.glb`、`01-hero_toon_m.glb`（頭髮）
- `assets/models/chars/13-guard_m.glb`（胸甲）
- `assets/models/lods.json`（01-hero 三個雜湊）
- `assets/models/models_index.json`（`build_models_index.py` 重產；`models.html` 讀它）
- `tools/hair_ear_v0313.py`、`tools/hair_ear_fix_v0313.py`、`tools/hair_ear_ref_v0313.npz`、`tools/guard_m_fit_v0313.py`
- `docs/experiments/MODEL_FIX_V0313.md`（本檔）、`MODEL_AUDIT_V0312.md`（第 9 節補註）、`docs/experiments/img/v0313_hair_ear_{before,after}.png`、`README.md`（修改紀錄）
- 備份 `old/V0.3.12/assets/models/chars/`（01-hero、_u、_toon_m、_toon_l、_m、13-guard_m、13-guard_u、07～22 的 _u）；要不要提交，由上版的人決定

**別的 session 的檔（只改硬碟）**：`07-tavern_u`、`08-tailor_u`、`09-bookseller_u`、`10-blacksmith_u`、`11-herbalist_u`、`12-fruit-seller_u`、`18-granny_u`、`21-coop-swordmaster_u`（都在 `assets/models/chars/`）

## 重跑指令
```
# 1. 頭髮（Blender MCP）
import sys; sys.path.insert(0, r'<專案>/tools'); import hair_ear_fix_v0313 as HF
HF.run(r'<專案>/assets/models/chars/01-hero.glb')                                   # 只量 H4
HF.h3(r'<glb>', 10**9)                                                              # H3 在皮膚內
HF.pipeline(r'<專案>/old/V0.3.12/assets/models/chars', r'<專案>/assets/models/chars', r'<暫存>')   # 正式修
#   參考耳朵點重產：MCP 開 src/work/01-hero_new_body.blend → hair_ear_v0313.blend_ears(body) 存 npz（見 hair_ear_v0313.py）
#   標準量法：MCP 開 01-hero_new_body.blend，os.environ FACE_VARIANT=new、CHAR=01，face_sketch_detail.hair_check(load_cfg(), <out.json>)
# 2. 守衛手機版
python -X utf8 tools/guard_m_fit_v0313.py old/V0.3.12/assets/models/chars/13-guard_m.glb assets/models/chars/13-guard_m.glb
python -X utf8 assets/models/src_char/armor_fit.py audit assets/models/chars/13-guard_m.glb
# 3. _u 去重＋共面（Blender MCP；sys.path 加 C:/Users/ethan/Tools/blender_py311_site 和 assets/models/src_scene）
import coplanar_fix as CF; CF.dedupe(p, p); CF.fix(p, p, off=0.003)
# 共通
python -X utf8 assets/models/src_scene/coplanar_fix.py check <glb>
python -X utf8 assets/models/src_lod/make_lods.py stats
python -X utf8 tools/build_models_index.py
```
