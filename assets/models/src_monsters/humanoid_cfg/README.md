# humanoid_cfg — 人形怪物設定檔（humanoid_from_body.py 用）

每隻人形怪物兩個檔：`<id>.json`（身體、比例、姿勢、面數、上色）＋`<id>_acc.py`（配件，`build(H)`）。
JSON 不能寫註解，欄位說明寫在這裡（`humanoid_from_body.py` 檔頭也有同一份）。每個 JSON 的 `note` 欄位是那隻的一句話說明（工具不讀）。
實驗結果與失敗紀錄：`assets/models/bench/methods/body-preset/SUMMARY.md`。

## 怎麼跑
```bash
bash assets/models/src_monsters/humanoid_dgx.sh skeleton,jiangshi,knight,mirror   # 專案根目錄，DGX 上建模，結果拉回 bench/methods/body-preset/
```
新增一隻：複製最像的一組 `<id>.json`＋`<id>_acc.py` 改名、改 `id`；glbmon.js 的 `TYPES`／`ANIM` 要有這個 id。

## 欄位（單位：長度＝公尺、角度＝度、顏色＝sRGB 0～1）
| 欄位 | 型別 | 意思 |
|---|---|---|
| `id` | 字串 | 怪物種類（glbmon TYPES 的名字；根節點、材質 `<id>_lp` 也用它） |
| `note` | 字串 | 說明（工具不讀） |
| `height_m` | 公尺 | 頭頂高（不含帽子、頭盔）。整副骨架等比縮放，腳底 z＝0 |
| `source` | 字串 | 身體網格：`proxy741`（全身約 1,480 三角形、手指黏在一起）、`male1591`／`female1605`（約 3,200、有手指）、`base`（基本網格約 2.6 萬，要大量減面） |
| `macro` | 0～1 | MPFB 巨集：`gender`、`age`、`muscle`、`weight`、`proportions`、`height`、`cupsize`、`firmness`、`race{asian,caucasian,african}`；沒寫的用 0.5 |
| `targets` | {路徑: 0～1} | MPFB 形狀目標（細部比例），例 `arms/measure-lowerarm-length-incr`（前臂加長）、`head/head-fat-decr`（臉瘦）。在骨架建立前套用，骨架跟著變 |
| `ops` | {部位: {...}} | 比例：`thick`＝對骨軸徑向縮放倍數（粗細）、`s`＝[x,y,z] 世界軸縮放倍數（torso 的 [寬, 厚, 1]）、`about:"head"`＝以骨頭頭端整塊等比（頭的大小）、`move`＝[dx,dy,dz] 公尺。部位：`hip`、`torso`、`head`、`upper`、`lower`、`thigh`、`calf`（可加 `_l`／`_r` 只改一邊） |
| `pose` | {骨頭: {...}} | `dir`＝[x,y,z] 骨頭指向的世界方向；`rot`＝[x,y,z] 度，繞世界軸轉（駝背＝`spine_03` 的 x 正值）。座標：+X＝角色左手邊、−Y＝前方、+Z＝上。骨頭名用 MPFB game_engine（`upperarm_l`、`lowerarm_r`、`hand_l`、`thigh_r`、`calf_l`、`spine_03`、`neck_01`…） |
| `tris` | {部位: 數} | 每個部位的三角形上限（成對部位算一邊；左邊減面、右邊鏡像） |
| `hide` | [部位] | 不輸出的部位（被頭盔、袍子完全蓋住的） |
| `cut` | 運算式 | 刪面條件（擺好姿勢後的世界座標）。變數：`x,y,z`、`part`、`J('錨點')`、`H`（身高）、`n`（法線） |
| `zones` | [分區] | 上色，依序套用、後面蓋前面。`name`、`if`（運算式，變數同 cut 另有 `d('錨點')`＝到錨點距離；省略＝全部）、`ramp`＝[[位置, [r,g,b]], ...]、`spread`（色階取樣標準差，預設 0.2）、`jitter`（亮度隨機 ±，預設 0.07）、`glow`（true＝拆成獨立發光零件） |
| `acc` | 檔名 | 配件腳本（同資料夾） |
| `acc_tris` | 數 | 配件總三角形預算（依各配件高模面數比例分配） |
| `node_at` | {節點: [x,y,z]} | 手動指定樞紐位置（預設＝擺好姿勢後的骨頭頭端） |
| `mesh_names` | {部位: 名字} | 身體零件名（預設 `skin_<部位>`；不要取 body、head 這種節點名，glbmon 會找錯） |
| `mirror_lr` | true/false | 右邊用左邊鏡像（預設 true，保證對稱） |
| `ground` | true/false | 自動著地（預設 true；只看腳，武器碰地不算） |
| `seed` | 整數 | 亂數種子（預設 1）；同設定＋同種子輸出完全一樣 |
| `jitter` | 數 | 全域每面亮度隨機（預設 0.07） |
| `anat_note` | 字串 | 解剖修正說明（工具不讀） |
| `special` | {what, why, rom_fix} | 特殊設計（不照一般人體姿勢的造型）：是什麼、為什麼、ROM 檢查時怎麼處理（工具不讀，給人和 anat_rom 報告看） |

錨點（`J()`、`d()`、配件 `H.J()`）：骨頭名＝頭端、`骨頭.tail`＝尾端；MPFB 關節：`l-eye`、`r-eye`、`mouth`、`jaw`、`neck`…（基本網格 `joint-*` 群組去掉前綴）；另外 `head_top`、`chin`、`face_front`。

## 解剖學規則（2026-12-13）
使用者：「所有的人體結構都要按照生物學的骨骼去編輯，避免不符合人體工學的姿勢（除非是特殊設計）」。
- 改完姿勢一定跑 `python assets/models/src_monsters/anat_rom.py <glb>`（同資料夾的 `<id>_info.json` 會自動讀），靜態、握持、動畫（`--anat`）違規都要 0。
- 武器用 `H.grip`／`H.fist` 放（握把中心在拳心、刃從拇指側沿前臂延長線偏 15～60°），盾用 `H.strap`＋`H.frame_rot` 綁在前臂外側。
- 特殊設計寫在 `special`（例：jiangshi 雙手平舉）。

## 這裡的四隻
| 檔 | 重點 |
|---|---|
| `skeleton.json`／`skeleton_acc.py` | 肌肉 0、四肢粗細 ×0.4 當骨頭、軀幹縮窄塗暗當胸腔；肋骨等配件 |
| `jiangshi.json`／`jiangshi_acc.py` | 身體上袍子色、袖子加粗、手臂加長平舉；大腿／骨盆不輸出；長袍下襬、官帽、黃符等配件 |
| `knight.json`／`knight_acc.py` | 肌肉多的 2 m 身體上盔甲色、頭不輸出；桶盔、肩甲、盾、劍、披風等配件 |
| `mirror.json`／`mirror_acc.py` | 2.5 m 精瘦、手臂加長、黑曜石色；13 片 `mirror_*` 鏡片 |
| （golem） | 岩塊魔像不是人體，不做 |
