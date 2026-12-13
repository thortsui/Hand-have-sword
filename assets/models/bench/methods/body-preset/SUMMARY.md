# body-preset：人形怪物用預設身體（工具化）

2026-12-13 Claude。使用者：「怪物的部分，人形的身體需要用預設好的建模的身體去改顏色或調整比例，做成工具，並記錄好實驗資料」。
**只做實驗，沒有覆蓋 `assets/models/<id>.glb`**（要不要換由主控決定）。

## 1. 方法

「預設好的建模的身體」＝主角同一套 **MPFB2 寫實人體＋game_engine 骨架**（DGX 容器 `sword-chars-blender`，Blender 4.3.2＋MPFB 2.0.18）。工具 `assets/models/src_monsters/humanoid_from_body.py` 的流程：

1. **建身體**：`HumanService.create_human(macro)`＋MPFB targets（細部比例）→ 加 game_engine 骨架 → 套 MPFB 低面數代理網格（`proxy741`／`male1591`／`female1605`，或 `base`＝基本網格只留 body 群組）→ 形狀鍵烘進網格 → 等比縮到 `height_m`、腳底 z＝0。
2. **改比例**（靜止姿勢）：每個部位 `thick`（對骨軸徑向縮放＝四肢／軀幹粗細）、`s`（世界軸縮放：肩寬、胸厚）、`about: head`（整顆頭等比＝頭身比）。用骨頭權重混合，關節處平順。基本網格同步改，眼睛、嘴這些錨點才會跟著動。
3. **拆部位＋減面**：每個面歸給權重最大的骨頭所屬的部位（hip、torso、head、upper/lower、thigh/calf）。左右成對的只減左邊，右邊用鏡像產生 → 一定左右對稱（swap-v1 的 sil-deform 吃過不對稱的虧）；中間部位用 Decimate 對稱模式。`hide`＝整個部位不輸出（被頭盔、袍子蓋住的）。
4. **擺姿勢**：`pose` 用「骨頭指向的世界方向」（dir）或「繞世界軸轉幾度」（rot，例如駝背）。每個部位套用骨架蒙皮後就變成剛體零件；`cut`（Python 運算式）刪掉被蓋住的面。
5. **節點**：跟 glbmon 現有人形一樣：`<id> → pelvis → body → head、arm_l/r → fore_l/r；pelvis → leg_l/r → shin_l/r`。樞紐在姿勢擺好後的關節，節點都沒有旋轉（遊戲用 `rotation.x` 前後擺）。左右照 MPFB／解剖學：`_r`＝角色自己的右手（Blender −X）。
6. **配件**：`humanoid_cfg/<id>_acc.py` 的 `build(H)`，直接用 `bmon.py` 的 prim／empty／ramp_mat／deform，從舊的 `build_*.py` 搬來、改成對齊身體：`H.J('hand_r')`（骨頭端點）、`H.J('l-eye')`／`'mouth'`／`'head_top'`（MPFB 關節方塊）、`H.front(z, x)`／`H.back`／`H.side`（量身體表面）、`H.at(節點, 世界座標)`。
7. **上色**：身體每個面依 `zones` 的條件（Python 運算式，變數 x,y,z,part,J,d(到錨點的距離),n）從色階隨機取色，加 ±jitter 色差，朝上的面亮一點、朝下的暗一點（跟 `bmon.lowpoly_export` 同一套）；`glow` 區拆成獨立零件、標 `glow`。配件照 `lowpoly_export`：細分歸零、依高模面數分配 `acc_tris` 減面、從材質色階取色。
8. **匯出**：只有一個材質 `<id>_lp`、COLOR_0（BYTE、角點）、沒有 UV、沒有蒙皮、沒有動畫軌 → glbmon 快取鍵 `glbmon-tint-rim` 不變、flatShading。著地看腳（武器尖端碰地不算）。另存 `<id>_info.json`（三角形、大小、節點位置）；`--preview` 輸出 Cycles 正面／四分之三／側面預覽。

### 用法
```bash
# 專案根目錄（Git Bash）：推到 DGX 自己的工作區 workspace/humanoid → 容器裡跑 → 拉回本資料夾
bash assets/models/src_monsters/humanoid_dgx.sh skeleton,jiangshi,knight,mirror
# 打分
bash assets/models/bench/dgx.sh score skeleton,jiangshi,knight,mirror --model-dir assets/models/bench/methods/body-preset --tag body-preset-final
# 直接跑 Blender（要有 MPFB 外掛，不要 --factory-startup）
blender -b --python humanoid_from_body.py -- humanoid_cfg/<id>.json out/<id>.glb [--preview 資料夾] [--blend 存檔.blend]
```
新增一隻人形怪物：複製一份 `humanoid_cfg/<id>.json`＋`<id>_acc.py` 來改。glbmon 的 `TYPES`、`ANIM` 要有那個 id（這次 4 隻都是現有種類，程式沒改）。

### 設定檔欄位
| 欄位 | 意思 |
|---|---|
| `height_m`、`macro`、`targets` | 身高（頭頂）、MPFB 巨集（gender/age/muscle/weight/proportions/height/race）、MPFB targets（例 `arms/measure-lowerarm-length-incr`） |
| `source` | `proxy741`（全身約 1,480 三角形，便宜）、`male1591`（有手指）、`base` |
| `ops` | `{部位: {thick, s:[x,y,z], about:'head', move:[dx,dy,dz]}}`；部位名稱不寫 `_l/_r` 就是兩邊一起 |
| `pose` | `{骨頭: {dir:[x,y,z]} 或 {rot:[度,度,度]}}`（Blender 座標，−Y 朝前） |
| `tris`、`hide`、`cut` | 每個部位的三角形數、不輸出的部位、刪面條件 |
| `zones` | `[{name, if, ramp:[[位置,[r,g,b]]...], spread, jitter, glow}]`，後面的蓋前面 |
| `acc`、`acc_tris` | 配件腳本、配件三角形預算 |
| `node_at`、`mesh_names`、`mirror_lr`、`ground`、`seed` | 進階：手動指定節點位置、零件名稱、要不要左右鏡像、要不要自動著地、亂數種子 |

## 2. 每隻的參數（完整的在 `assets/models/src_monsters/humanoid_cfg/`）

| id | 身體 | 比例／姿勢 | 身體上色 | 配件（從哪個 build 搬） |
|---|---|---|---|---|
| skeleton 骷髏士兵 | 1.6 m、proxy741、肌肉 0、體重 0、年齡 0.62、臉頰凹 | 四肢 thick 0.40～0.45（＝骨頭）、軀幹 s 0.62/0.55、骨盆 0.75/0.6；腿張開、右手持劍外伸、左前臂舉盾、胸往前 8° | 骨色；胸腔暗色；眼窩、鼻孔、嘴暗色 | 肋骨 8 根＋胸骨、髂骨、紅眼（發光）、破鐵盔、牙齒、破腰布、鏽劍、破圓盾（build_skeleton.py） |
| jiangshi 殭屍 | 1.78 m、proxy741、年齡 0.85、亞洲人、乾瘦；前臂＋上臂加長 | 軀幹 s 1.28/1.3（袍子）、上臂 thick 1.75、前臂 1.5（大袖）、小腿 1.35（褲管）；雙手平舉、手掌下垂、膝蓋併攏；大腿和骨盆不輸出，小腿只留 0.42 m 以下 | 軀幹／手臂＝深灰藍袍子、頭和手＝青灰皮膚、袖口紅邊、褲子、黑靴、眼窩、嘴 | 長袍下襬＋紅邊＋10 條破布、補子、朝珠、領口、黃綠眼、尖牙、官帽（帽簷、紅帽頂、頂珠）、辮子、黃符（talisman 節點）、黑指甲、布鞋（build_jiangshi.py） |
| knight 暗影騎士 | 2.0 m、male1591、肌肉 0.95、體重 0.65 | 軀幹 s 1.12/1.22（胸甲）、手腳 thick 1.12～1.3（護甲）；右手持劍往外下、左手舉盾；頭不輸出（桶盔蓋住） | 板甲深鐵色、上臂／大腿／骨盆＝鎖子甲、腳＝鐵靴 | 桶盔＋頂冠＋紫光視縫＋flame_head、三層肩甲、膝甲、護手、腰帶、鎖子裙、腿甲片、碎布 4 條、披風、鳶形盾＋紫十字、長劍＋紫光血槽（build_knight.py） |
| mirror 鏡面魔像 | 2.5 m、proxy741、肌肉 1、體重 0.2、比例 1；手臂加長 | 頭 0.92、四肢 0.9～1.05；雙手長垂、微駝 | 黑曜石色 | 六角鏡片 13 片（胸、腹、肩、上臂、前臂、大腿、小腿、臉；名字 `mirror_*`，遊戲裡金屬反光＋同屬性染色）、光縫眼（build_mirror2.py） |
| golem 岩石魔像 | **沒做** | 概念圖是岩塊堆成的魔像（手腳是石塊，沒有人體肌肉、脖子、手指），套人體會變成「穿石頭的人」，照規定不硬套 | — | — |

## 3. 分數（bench-1，DGX，`results/body-preset-final/`；現版＝V0.3.7）

| id | 現版 | 新版 | 差 | IoU | 邊界 P90 | 比例誤差 | 主色 ΔE | 色塊 ΔE | 直方圖 | 細節比 | 三角形（現→新） | 檔案（現→新） |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| skeleton | 57.2 | **62.3** | +5.1 | 0.465 | 7.2% | 0.088 | 4.9 | 6.9 | 0.62 | 0.59 | 713 → 893 | 125 → 137 KB |
| jiangshi | 66.6 | **69.1** | +2.5 | 0.735 | 4.3% | 0.058 | 6.8 | 7.7 | 0.34 | 0.33 | 634 → 877 | 107 → 139 KB |
| knight | 55.5 | **66.8** | +11.3 | 0.672 | 6.1% | 0.086 | 2.5 | 3.9 | 0.37 | 0.38 | 2,338 → 2,551 | 297 → 319 KB |
| mirror | 61.7 | **63.4** | +1.7 | 0.649 | 4.5% | 0.109 | 5.6 | 8.2 | 0.18 | 0.40 | 476 → 660 | 81 → 96 KB |

- 三角形都在現版的 1.5 倍以內（bench 共同規則；最多 mirror 1.39 倍、jiangshi 1.38 倍），材質、屬性跟現版一樣。
- 重複性：final 跟各輪的分數完全一樣（每隻都打過兩次）。
- 對照圖：`results/body-preset-final/img/<id>.jpg`（概念圖｜算圖｜剪影差）；其他角度 `preview/<id>_{front,q34,side}.png`（防只對參考視角過擬合）。

## 4. 遊戲內實測（DGX `~/projects/hand-variants-test/game-hb`＝game-t13（V0.3.7）換這 4 隻；`data/monswap-test.js` 跟 swap-v1 同一支）

- **載入／錯誤**：15 種 GLB 全部載入（`GLBMON.has` 全 true），pageerror 0、console error 0、HTTP 4xx 0、glbmon update 例外 0、fx3dErr 0（`game/new/monswap.json`）。
- **動畫**：要用的節點都在（pelvis、body、head、arm_l/r、fore_l/r、leg_l/r、shin_l/r；jiangshi 另有 talisman，knight 另有 flame_head、sword、shield），沒有 NaN。四種姿勢「有動的節點數」（走路｜攻擊｜特殊）：skeleton 7/3/2（現版 7/3/2）、mirror 6/3/3（6/3/3）、knight 8/4/2（8/4/3）、jiangshi 2/5/5（0/5/5）。差的 1～2 個是頭部小搖晃（`sin(t)` 相位）：每隻怪的 t 是亂數，零件數不同時遊戲抽亂數的順序也跟著不同，剛好有一邊差太小沒被算到；動畫程式和節點名稱都一樣。照遊戲 AI 動 5 秒：都有移動／攻擊、數值正常；位置跟現版不完全一樣，原因同上（亂數順序）。
- **完整回歸**（照 swap-v1 上版前那套，對 game-hb；`data/hb-full.sh`，結果 `game/perf/hb-out/full/`）：19 項全部 exit 0、全部通過——cls-sim、cls-desk（newTotal 0、errs 10，跟現版 game-t13 一樣 10 個，是原本就有的「飛行球出錯」「yj TypeError」警告，不是模型造成的）、reg（errors 0、=== ALLDONE）、劇情 storytest3b（END、81 次點擊、ERRS []）、標題 title-reg（ALL PASS）、story-throw（PASS）、arvr、yj、coop（host／cl 錯誤都空）、seal（ERRORS []）、xr、vr-reach、shadow、forest-pack、newmon、book-box、tutorial-nomon（PASS）、stack（PAGEERRORS []）、手勢 handvar-gr（474/512，現版 473/512）。這次第一次跑就全過，沒有重跑。
- **對照圖**（上：遊戲路徑近照，下：靜止｜走路｜攻擊｜特殊；左現版、右新版）：`compare/<id>.jpg`；原始截圖 `game/{old,new}/`（old＝swap-v1 的 t13-out/new，也就是 V0.3.7）。
- **效能**（補跑，DGX `data/hb-full.sh`；`monswap-perf.js`，GPU，按模式按鈕進去、預熱後一次生 15 種×2 隻、量 6 秒（360 格）；新＝game-hb、現版＝game-t13（V0.3.7 模型，程式跟 game-hb 一樣），各 3 次）：

| 模式 | 版本 | p50（ms） | p90 | 最慢一格（生怪後 6 秒） | 含生怪瞬間最慢 | >50 ms 格數 | newProgs | draw calls／三角形（arFlat） |
|---|---|---|---|---|---|---|---|---|
| 森林 vrBtn | 現版 | 17／17／17 | 26／27／27 | 35／41／36 | 48／41／50 | 0／0／0 | 0 | — |
| 森林 vrBtn | 新 | 17／17／16 | 26／26／26 | 36／33／36 | 36／44／36 | 0／0／0 | 0 | — |
| 鏡頭打怪 arFlat | 現版 | 17／17／16 | 27／25／25 | 49／35／35 | 66／35／43 | 1／0／0 | 0 | 405／41,100 |
| 鏡頭打怪 arFlat | 新 | 17／17／17 | 27／25／27 | 37／36／49 | 47／43／80 | 0／0／1 | 0 | 415／42,740 |

  → p50、p90 一樣；最慢一格新舊都偶爾出現 1 格 >50 ms（生怪瞬間，現版 66、新版 80 各一次，同一範圍）；沒有新編著色器；30 隻同畫面時 draw call +10（+2.5%）、三角形 +1,640（+4%）。
- **載入時間＋記憶體**（`data/hb-load.js`，CPU swiftshader，森林；各 3 次）：頁面到可操作 新 572／567／583 ms、現版 589／582／659 ms；按下載入到 15 種 GLB 全到 新 1,043／950／950 ms、現版 1,049／991／1,087 ms；JS heap（每種生 2 隻跑 3 秒後）新 42.0／41.8／36.7 MB、現版 46.2／35.3／37.3 MB → 在雜訊範圍內，沒有變差。

## 5. 失敗的嘗試與原因

1. **Xvfb＋Workbench 預覽卡住**：第一次用 `blender-run`（xvfb-run）跑 Workbench 預覽，Blender 沒有任何輸出就結束、xvfb-run 一直掛著（容器要手動停掉）。改成不用 Xvfb、預覽用 Cycles CPU 24 取樣（建模一隻約 3 秒）。
2. **第 1 輪分數**（`results/body-preset/`）：skeleton 59.1、jiangshi **60.8**、knight **53.4**，後兩隻比現版低。
   - knight：右手垂在腿邊、劍沿著腿往下，概念圖是劍往外下斜 → 邊界 P90 12.6%、比例 0.239；盔甲太黑（直方圖 0.38）。第 2 輪（`body-preset-r2`）右手往外伸、劍尖改用方向向量對準「右外側前下」、肩甲縮 15%、盾放大 15%、板甲色階調亮一點 → **66.8**。
   - jiangshi：袍子太窄、手臂太短、袍子太藍（概念圖是灰的）→ 第 2 輪加粗袖子、手往外張、袍子改灰藍、下襬拉高露出褲管 → 63.4（還是低）；第 3 輪（`body-preset-r3`）前臂＋上臂加長（MPFB `measure-*-length-incr`）、軀幹加寬、下襬加寬加破布條、膝蓋併攏 → **69.1**。
   - skeleton 第 2 輪：腿張開、右手外伸、劍改方向向量、盾放大、頭盔縮小、頭不放大 → 59.1 → **62.3**。
3. **第 1 版骷髏的盾只剩一圈邊**：照 build_skeleton.py 刪頂點做缺口，連圓柱的 n 邊形蓋子一起刪掉了 → 改成把兩個角的頂點往內縮（knight 的做法）。
4. **著地**：knight 的劍尖比腳底低 1.3 cm，第一版整隻被抬高 → 改成只看腳（calf 部位）著地。
5. **jiangshi 補子第一版看不到**：`H.front` 只找 x 在 ±4 cm 內的頂點，胸口中線是凹的 → 改成 ±10 cm。

## 6. 取捨與注意

- **寫實身體 vs 概念圖**：MPFB 的臉在低面數＋平面著色下還是人臉，skeleton 的頭比較像「乾屍頭」而不是光滑頭骨（概念圖是頭骨），靠暗色眼窩、鼻孔、牙齒補。jiangshi、skeleton 的概念圖是借用的，跟遊戲設計（官服、破頭盔）不完全一樣；沒有為了分數去掉設計元素。
- **左右**：新版的 `arm_r`＝角色自己的右手（從正面看在左邊），跟概念圖一致；現版 V0.3.7 剛好相反（劍在 +X）。glbmon 照名字動（knight 舉劍＝arm_r、舉盾＝arm_l），所以劍、盾還是由對的那隻手在動。
- jiangshi 跳躍、knight 舉盾、skeleton 砍劍都是現有的 glbmon 程序動畫，程式沒改。碰撞半徑是遊戲程式裡的數字，跟模型無關。

## 7. 建議
- **建議上版**：knight（+11.3，剪影、比例、姿勢都好很多）、skeleton（+5.1）、jiangshi（+2.5，最寫實的官服＋人臉）。
- **mirror 先不換**：+1.7 低於「≥3 才算明顯」；身體從稜柱骨架變成人體肌肉，鏡片在遊戲裡比較小、不明顯。請使用者看 `compare/mirror.jpg` 再決定。
- **golem 不換**（非人體，沒做）。
- 效能、載入、記憶體已補測（第 4 節），沒有變差。bench 的「原模型」上版後會變成新版（見 swap-v1 NOTES 第 4 點）。
- **輸出不是每次逐位元相同**：同一份程式重跑，skeleton、jiangshi 完全一樣；mirror 3 次有 1 次不同；knight 每次都可能不同（肩甲、膝甲、護手、頭盔頂這些球形配件減面時頂點數會差幾個，總三角形一樣 2,551；單執行緒 `-t 1`、固定 PYTHONHASHSEED 都一樣會變）。所以 md5 只能證明「相同」，不同時用 `src/glbdiff.py` 看結構（節點名稱、位置旋轉都相同）。遊戲測過的是本資料夾這份 `knight.glb`，上版用它，不要重建。

## 8. 檔案
| 內容 | 路徑 |
|---|---|
| 工具 | `assets/models/src_monsters/humanoid_from_body.py`、DGX 執行 `assets/models/src_monsters/humanoid_dgx.sh`（副本 `src/humanoid_dgx.sh`） |
| 設定＋配件 | `assets/models/src_monsters/humanoid_cfg/{skeleton,jiangshi,knight,mirror}.json`、`*_acc.py` |
| 成品 | `<id>.glb`、`<id>_info.json`、`preview/`、`logs/` |
| 分數 | `assets/models/bench/results/body-preset{,-r2,-r3,-final}/` |
| 遊戲實測 | `game/{old,new}/`、`compare/<id>.jpg`、`src/montage.py`；DGX `~/projects/hand-variants-test/game-hb`、`data/hb-out/` |
| DGX 建模工作區 | `~/projects/sword-chars-blender/workspace/humanoid/`（src、out） |

## 9. 解剖 ROM 修正（2026-12-13 第二階段；只做實驗，沒換進遊戲）

使用者看了對照圖後的新規則：「所有的人體結構，你都要按照生物學的骨骼這些去做編輯，避免出現不符合人體工學的姿勢（除非是特殊設計）」。主控指出 knight：劍從手斜伸出去不像握在掌中、盾浮在手臂外、手臂張開角度怪。

### 9.1 工具：`assets/models/src_monsters/anat_rom.py`
- **ROM 表**（度，主動活動範圍正常值；來源 AAOS 1965《Joint Motion: Method of Measuring and Recording》、Norkin & White《Measurement of Joint Motion》5th ed. 2016、Soucie et al. 2011 Haemophilia 17:500；憑既有知識整理，沒有重新上網核對頁碼）：頸 屈 45／伸 45／側彎 45／轉 60；胸腰椎 屈 80／伸 25／側彎 35／轉 45；肩 屈 180／伸 60／外展 180／內收 30／內旋 70／外旋 90；肘 屈 150、過伸 ≤10；前臂 旋前 80／旋後 80（點資料量不到，只列出）；腕 屈 80／伸 70／橈偏 20／尺偏 30；髖 屈 120／伸 30／外展 45／內收 30／內外旋 45；膝 屈 135、過伸 ≤10；踝 背屈 20／蹠屈 50。判定加容許 5°。
- **方向性**：肘只能往前（掌側）彎、膝只能往後彎；參考方向＝站直時的前／後方跟著上臂／大腿擺過去，允許肱骨自轉（偏 ≤110°）、髖自轉（偏 ≤65°）。
- **(a) 靜態**：從 GLB 節點樞紐取肩、肘、髖、膝；腕、踝、拇指、頸、軀幹用 `<id>_info.json` 的骨頭端點（工具新輸出 `bones`）；舊模型沒有 → 用肢體網格 75～80% 處那圈頂點估計，腕、踝、頸、軀幹靜態跳過。**握持**：握把中心到拳心 ≤5 cm、刃跟前臂延長線 10～110°（錘握握把斜躺掌心＋腕尺偏）、刃在拇指側；**盾**：盾板中心到前臂軸 ≤12 cm、在肘到腕之間、盾面法線跟前臂約 90°（±35）。
- **(b) 動畫**：把 `fx3d/glbmon.js` ANIM 裡 knight／skeleton／mirror／jiangshi 的公式照抄成 Python，靜止 4 秒、走路 2 步、攻擊 0→1、特殊（殭屍另有跳、暴走）每格 1/30 秒，正向運動學算每格角度，報告超出的關節、最大角度、幀數。`--anat` 用解剖修正版公式。
- 用法：`python assets/models/src_monsters/anat_rom.py <glb...> [--anat] [--md 報告.md] [--json 報告.json]`（不用 Blender，筆電幾秒）。

### 9.2 檢查結果（違規數：靜態／握持＋盾／動畫項目，動畫括號＝違規格數）

| 版本 | skeleton | jiangshi | knight | mirror | 合計 |
|---|---|---|---|---|---|
| V0.3.7 舊模型＋現行 glbmon | 0／1／2（28 格） | 0／0／0 | 0／2／2（48 格） | 0／0／0 | **7** |
| V0.3.8 現版（第 1 版）＋現行 glbmon | 0／2／4（36 格） | 2／0／12（690 格） | 0／2／2（28 格） | 0／0／0 | **24** |
| 第 3 版（解剖修正）＋現行 glbmon | 0／0／4（36 格） | 0／0／0 | 0／0／2（29 格） | 0／0／0 | **6**（全部是 glbmon 公式） |
| **第 3 版＋glbmon `?anat=1`** | 0／0／0 | 0／0／0 | 0／0／0 | 0／0／0 | **0** |

報告：`rom/rom_{v037,v1,v2,v3}{,_anat}.{md,json,txt}`。
- **glbmon 本身的問題**（舊模型也有）：knight、skeleton 走路時 `shin.rotation.x` 用負號 → 小腿往**前**擺＝膝蓋反折 22～40°；skeleton 大腿擺 0.6 rad＝髖伸展 35°（上限 30）。
- **第 1 版模型的問題**：knight 握把離拳心 15 cm、盾面跟前臂歪 30°；skeleton 握把離拳心 9.4 cm、盾面跟前臂只差 19.5°（前臂插進盾面）；jiangshi 前臂比上臂往下、往內偏 → 肘反向彎 18.9°（過伸＋內偏）。

### 9.3 修正
- **工具**（`humanoid_from_body.py`）：新增 `H.fist`（拳心、前臂方向、拇指方向，從 MPFB 骨頭算）、`H.grip(側, phi)`（刃從拇指側、跟前臂延長線夾 phi 度）、`H.strap(側, 朝向)`（盾綁前臂外側，量前臂半徑）、`H.frame_rot`；info.json 多輸出 `bones`、`dz`。
- **knight、skeleton**（第 3 版）：右臂外展約 27°、肘往前屈約 20°，劍握把中心在拳心、刃沿前臂延長線往拇指側偏 20° → 劍尖往外下（像概念圖）；左肘屈約 90°、前臂朝前，盾綁在前臂外側、盾面朝外前；knight 護手包在拳心。
- **jiangshi**：前臂改成略往上（肘微屈約 4°）；設定檔加 `special`：雙臂平舉（肩屈曲約 92°）、手掌下垂（腕屈曲約 55°）是殭屍的招牌造型，角度本身在 ROM 內。
- **mirror**：沒有違規，只重建（多輸出 bones）。
- **glbmon.js**：加旗標 `?anat=1`（預設關，遊戲行為完全不變）：knight、skeleton 的膝改成往後彎（`KNEE = +1`）、skeleton 大腿擺幅 0.6→0.5；其他怪物不受影響。要正式採用時把 `ANAT` 改成預設 true 即可。

### 9.4 分數（bench，`results/body-preset-rom-final/`）

| id | V0.3.7 | V0.3.8 現版 | 解剖第 3 版 | 第 2 版（失敗） |
|---|---|---|---|---|
| skeleton | 57.2 | 62.3 | **64.3** | 58.6 |
| jiangshi | 66.6 | 69.1 | **70.6** | 70.6 |
| knight | 55.5 | 66.8 | **62.8** | 52.7 |
| mirror | 61.7 | 63.4 | **63.6** | 63.6 |

- knight 比 V0.3.8 低 4.0：第 1 版劍是硬擺成「往外下斜」（不握在手裡，但剪影很像概念圖），現在劍要握在拳裡、刃沿前臂延長線，劍尖離身體近一點、盾改成綁在前臂外側（從正面看是側邊），細節比 0.40→0.21。還是比 V0.3.7 高 7.3。這是「解剖正確 vs 概念圖剪影」的取捨。
- 三角形、檔案大小跟第 1 版一樣（skeleton 893、jiangshi 877、knight 2,551、mirror 660）。

### 9.5 失敗的嘗試
1. **第 2 版**：左前臂橫在身前、盾面朝正前、刃偏 40° → ROM 全部過，但 knight 52.7（−14.1）、skeleton 58.6（−3.7）：劍變成水平往前、盾擋住身體，剪影跟概念圖差很多。第 3 版改成「劍往外下、盾在身側」才把分數拉回來。
2. **ROM 工具第 1 版的誤判**：
   - 舊骷髏的脛骨是 5 邊稜柱、中段沒頂點 → 量不到腳踝；改成取投影最接近的 8 個頂點。
   - 舊殭屍的腿藏在袍子裡、只有鞋（大腿沒網格、膝樞紐離地 15 cm）→ 把鞋尖當腳踝、誤判膝過伸 30°；改成大腿沒網格就不量膝。
   - 殭屍雙手平舉時冠狀面投影不穩（外展看起來像 100°）→ 肩屈曲 >60° 時不判外展。
   - 肘方向參考每格重算（從正下方最小旋轉）→ knight 舉劍到頭上那格參考方向翻掉，誤判肘反向彎；改成靜態算好、存在上臂節點區域座標跟著轉。
   - 盾心用整個盾子樹的頂點平均（含前面的符文）→ 偏 2～4 cm；改成盾板包圍盒中心。
3. 第 1 版 v037／v1 數字是用最後版本的工具重算的（上面表格），工具修正前的初步數字不採用。

### 9.6 遊戲內實測（DGX `game-hb2`＝V0.3.8 程式＋旗標版 glbmon＋第 3 版模型；`data/hb2-full.sh`）
- `hb-monswap-anat.js`（＝monswap-test.js 網址加 `&anat=1`）：15 種全部載入、pageerror 0、console error 0、HTTP 4xx 0、glbmon 例外 0；四種姿勢有動的節點數跟 V0.3.8 現版一樣（skeleton 7/3/2、jiangshi 2/5/5、knight 8/4/2、mirror 6/3/3）、沒有 NaN、AI 5 秒正常。
- 對照圖（左 V0.3.8 現版、右解剖修正版；上近照、下靜止｜走路｜攻擊｜特殊）：`rom/compare/<id>.jpg`；原始截圖 `rom/game/{old,new}/`。
- 從正面看：knight、skeleton 的盾現在綁在前臂外側，正面看是側邊（第 1 版盾面朝前、但浮在手外）。
- **完整回歸**（game-hb2，預設不開 `anat`；`rom/game/hb2-out/full/`）：19 項全部 exit 0、全部通過——cls-sim／cls-desk（newTotal 0、errs 10，跟現版一樣是原本就有的警告）、reg（ALLDONE）、劇情（END、82 次點擊、ERRS []）、標題（ALL PASS）、story-throw（PASS）、arvr、yj、coop、seal、xr、vr-reach、shadow、forest-pack、newmon、book-box、tutorial-nomon（PASS）、stack（PAGEERRORS []）、手勢 handvar-gr 474/512（現版 473～474）。
- **還沒做**：`?anat=1` 只跑了怪物載入／姿勢測試，完整回歸是用預設（旗標關）；要正式開旗標時建議再跑一次回歸。
