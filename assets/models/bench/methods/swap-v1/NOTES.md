# swap-v1：怪物換新模型（遊戲版 15 隻）

2026-12-13，Claude（子 agent）。使用者選了「怪物換新模型」：剪影驅動變形（sil-deform）＋概念圖色塊轉移（color-krig）疊起來換進遊戲。
這次**只換好、實測、給使用者看**，沒有 commit、沒有上版、版本號沒改（上版由主 agent 問使用者）。

## 一句話結果

15 隻全部換新（沒有退回原模型的），bench 平均 **55.2 → 60.7（+5.5）**；遊戲裡 15 隻都載得到、0 個錯誤、動作和 AI 行為跟舊模型逐項一樣、效能沒差（p50 一樣、沒有新編著色器）。
但**原本預期的「sil-deform＋color-krig」原樣只用在 1 隻（mimic）**：sil-deform 換進遊戲後有 3 種問題（左右不對稱歪一邊、平面鏡片被彎、胸前補子被袍子蓋住），另外 3 隻用「左右對稱化後的 sil-deform」，其餘 11 隻改用 part-axes 系列。color-krig 疊色用在 9 隻。

## 每隻選了什麼

候選：原模型、sil（sil-deform）、part（part-axes）、ck（color-krig）、sil+ck、part+ck，另外為了修問題多做了 3 種：
**part+ck+fix**（part+ck 再把頭上配件黏回頭上，只有 bat）、**sil-sym**／**sil-sym+ck**（sil-deform 的位移場左右對稱化）。
分數都是 DGX bench（bench-1，tag 見下），`results/swap-v1/` 是最終檔重打的分數（跟候選分數一模一樣，搬樞紐、著地平移都不影響分數）。

| id | 最後版本 | 總分 基準→新（差） | 剪影 IoU | 邊界 P90 % | 比例誤差 | 顏色分項 | 細節比 | 為什麼 |
|---|---|---|---|---|---|---|---|---|
| bat | part+ck+fix | 49.4→61.0（+11.7） | 0.552→0.534 | 17.8→11.7 | 0.200→0.080 | 0.846→0.907 | 0.45→0.30 | part+ck 58.4 最高，但眼睛整顆埋進頭裡（遊戲裡紅眼睛不見）、尖牙鼻子也偏 → 把頭上配件用頭的變換重放（`fix_headparts.py`），分數反而 61.0（細節比 0.05→0.30＝眼睛回來了） |
| boss | sil-sym | 57.8→63.9（+6.1） | 0.825→0.896 | 10.0→6.4 | 0.061→0.030 | 0.167→0.175 | 1.44→1.80 | sil 64.6 左右不對稱（P95 4.8% 身高）→ 對稱化版 63.9；顏色由遊戲程式上，不疊色 |
| crow | part | 45.8→48.1（+2.4） | 0.544→0.561 | 13.5→12.3 | 0.220→0.214 | 0.558→0.559 | 0.50→0.53 | sil 53.0 不對稱 P95 8.6%；對稱化版翻面面積 0.31%（羽毛薄片）不合格 → part |
| eboss | part+ck | 52.2→61.1（+8.9） | 0.631→0.639 | 9.4→6.9 | 0.188→0.089 | 0.556→0.626 | 0.32→0.26 | sil+ck 64.1 不對稱 P95 4.1%；對稱化版翻面 1.88% 不合格 → part+ck |
| fairy | part+ck | 40.8→51.0（+10.2） | 0.347→0.342 | 15.6→15.2 | 0.182→0.115 | 0.598→0.703 | 0.51→0.91 | 最高、各項檢查都過 |
| golem | part | 58.4→61.0（+2.7） | 0.643→0.666 | 12.2→12.3 | 0.109→0.062 | 0.809→0.799 | 0.15→0.15 | sil、ck 在各自 NOTES 都是「退回」→ 只剩 part |
| icehog | sil-sym+ck | 60.5→70.0（+9.4） | 0.699→0.785 | 8.2→5.2 | 0.084→0.067 | 0.582→0.730 | 0.24→0.18 | sil+ck 72.0 不對稱 P95 10.2% → 對稱化＋疊色 70.0 |
| jiangshi | part | 62.6→66.6（+4.0） | 0.704→0.745 | 5.9→4.7 | 0.121→0.083 | 0.611→0.608 | 0.31→0.29 | sil+ck 68.5：袍子前面鼓出 6.7 cm 把胸前補子蓋掉、也不對稱；對稱化版補子全埋；part+ck 67.4 的 color-krig 把補子染成袍子色（補子看不見）→ part（跟 part+ck 差 0.8 < 1＝沒差，保留設計細節） |
| knight | part+ck | 54.4→55.5（+1.0） | 0.558→0.538 | 10.2→10.0 | 0.193→0.178 | 0.741→0.774 | 0.40→0.39 | sil+ck 58.2 遊戲裡看得出整隻往一邊歪（不對稱 P95 7.6%）；對稱化版翻面面積 0.109% 剛好超過 0.1% → part+ck |
| lizard | part+ck | 49.3→54.3（+5.0） | 0.632→0.662 | 15.6→12.6 | 0.176→0.179 | 0.621→0.697 | 0.42→0.35 | sil+ck 54.4 不對稱 P95 7.6%、對稱化版翻面 0.53% → part+ck（差 0.1） |
| mimic | sil+ck | 48.6→51.0（+2.3） | 0.814→0.827 | 16.4→15.7 | 0.210→0.196 | 0.627→0.665 | 0.04→0.00 | part+ck 53.3：正面的鎖整個埋進箱子（0/396 px），蓋子還被抬高露出一排牙（不動時裝寶箱會穿幫）→ sil+ck（不對稱只有 P95 2.4%） |
| mirror | part+ck | 57.8→61.7（+4.0） | 0.516→0.587 | 6.3→5.6 | 0.104→0.090 | 0.611→0.624 | 0.35→0.36 | sil+ck 66.8 不對稱；對稱化版 66.6 的平面鏡片被彎（法線轉 10～14°、最大 33°），遊戲裡胸口金色反光不見 → part+ck |
| mole | sil-sym+ck | 68.6→77.4（+8.8） | 0.735→0.819 | 10.2→6.6 | 0.093→0.078 | 0.733→0.789 | 0.81→0.87 | sil+ck 78.4 遊戲裡身體歪一邊（P95 6.6%）→ 對稱化＋疊色 77.4 |
| skeleton | part | 54.0→57.2（+3.1） | 0.434→0.474 | 10.0→9.8 | 0.141→0.100 | 0.757→0.755 | 0.42→0.39 | sil 60.7 不對稱 P95 11.1%；對稱化版翻面面積 0.34% → part |
| slime | part | 68.1→70.8（+2.7） | 0.904→0.921 | 6.2→4.7 | 0.061→0.040 | 0.529→0.511 | 0.21→0.21 | 最高；顏色由遊戲程式上，不疊色 |

平均：基準 55.22 → **60.71（+5.49）**。版本分佈：part 系列 11 隻（part 5：crow、golem、jiangshi、skeleton、slime；part+ck 5：eboss、fairy、knight、lizard、mirror；part+ck+fix 1：bat）、sil 系列 4 隻（sil-sym：boss；sil-sym+ck：icehog、mole；sil+ck：mimic）、退回原模型 0 隻。

### 全部候選的分數（`scores.json`；— ＝不能用：NOTES 退回、或 slime／boss 不疊色）

| id | orig | sil | part | ck | sil+ck | part+ck | part+ck+fix | sil-sym | sil-sym+ck |
|---|---|---|---|---|---|---|---|---|---|
| bat | 49.4 | 52.1 | 57.5 | 49.7 | 52.3 | 58.4 | **61.0** | 51.7 | 51.4 |
| boss | 57.8 | 64.6 | 58.4 | — | — | — | — | **63.9** | — |
| crow | 45.8 | 53.0 | **48.1** | 45.7 | 52.5 | 47.8 | — | 52.4 | 51.9 |
| eboss | 52.2 | 62.7 | 59.4 | 54.1 | 64.1 | **61.1** | — | 61.5 | 62.7 |
| fairy | 40.8 | 40.4 | 46.8 | 44.5 | 46.2 | **51.0** | — | 37.6 | 43.6 |
| golem | 58.4 | — | **61.0** | — | — | — | — | — | — |
| icehog | 60.5 | 68.2 | 62.6 | 63.8 | 72.0 | 66.5 | — | 66.5 | **70.0** |
| jiangshi | 62.6 | 67.8 | **66.6** | 63.6 | 68.5 | 67.4 | — | 67.0 | 68.2 |
| knight | 54.4 | 57.2 | 54.5 | 55.4 | 58.2 | **55.5** | — | 56.7 | 57.6 |
| lizard | 49.3 | 52.4 | 52.4 | 51.2 | 54.4 | **54.3** | — | 52.4 | 54.4 |
| mimic | 48.6 | 50.4 | 52.9 | 49.2 | **51.0** | 53.3 | — | 49.8 | 50.3 |
| mirror | 57.8 | 66.6 | 61.3 | 58.2 | 66.8 | **61.7** | — | 66.5 | 66.6 |
| mole | 68.6 | 77.0 | 73.9 | 69.6 | 78.4 | 75.3 | — | 76.2 | **77.4** |
| skeleton | 54.0 | 60.7 | **57.2** | 53.4 | 60.6 | 56.7 | — | 59.8 | 59.2 |
| slime | 68.1 | 70.0 | **70.8** | — | — | — | — | 69.5 | — |

tag：`baseline`、`sil-deform`、`part-axes`、`color-krig`、`swap-sil-ck`、`swap-part-ck`、`swap-part-ck-fix`、`swap-sil-sym`、`swap-sil-sym-ck`，最終 `swap-v1`。

## 選法（全部要過才算「沒有破面、翻面、扭曲」）

1. 各方法 NOTES 標「退回」的不用（golem 的 sil、ck）；slime、boss 不疊色。
2. **翻面**（`src/flips.py`，門檻同 sil-deform guard）：翻面三角形 ≤ 0.5%、面積 ≤ 0.1%。
3. **部位被埋**（`src/visible.py`）：原模型和新模型用同一台相機從 6 個方向畫 z-buffer，每個節點取原本最看得清楚的方向，新模型剩不到 45% 就標記。抓到 bat 眼睛／鼻子、jiangshi 補子、mimic 鎖、mole 鼻子（part-axes）。
4. **左右不對稱**（`src/symmetry.py`）：鏡像配對頂點的距離 P95 > 3% 身高就算「歪一邊」。sil-deform 15 隻全部在 2.4～11.1%（原模型都 < 0.4%）。
5. **參考視角以外 2 個角度**（3/4 背面、側面，bench 同燈光、含頂點色）：`work/off/final/sheet1.jpg`、`sheet2.jpg`（原｜新 並排）。每一張都看過。
6. **遊戲內截圖**：每隻新舊並排看過（見「對照圖」）。mirror 鏡片反光、jiangshi 補子顏色是在這一步抓到的。
7. 剩下的候選裡選總分最高；差 < 1 分（README 的「沒差」）時選保留原設計細節的那個（只有 jiangshi 用到）。

## 遊戲相容

- **結構**（`src/verify_final.py` → `verify_final.txt`，15 隻全部 OK）：節點名稱、階層、旋轉、縮放、extras（glow）、mesh 名、每個 primitive 的屬性集合（POSITION／NORMAL／COLOR_0）、材質、三角形數都跟原模型一樣 → glbmon.js 走同一條路（`vertexColors＋flatShading`）、同一個 `customProgramCacheKey`（`glbmon-tint-rim`／`glbmon-jelly`），**不會多出著色器變體**（實測 newProgs 0）。
- **樞紐**（`src/pivot.py`，`pivot_log.txt`）：遊戲靠節點名轉部位，形狀方法只動頂點、樞紐沒動 → 部位放大／移動後轉軸會偏。15 隻都把樞紐「跟著變形走」：每個節點在自己（含子孫）的頂點裡找離舊樞紐最近的 16 個，位移用距離平方反比加權 → 新樞紐；由上往下重算節點 translation，頂點換回新的局部座標（世界座標一個都不動，所以靜止姿勢、分數完全一樣）。
  - 根節點不搬（原點不變）。slime、boss 的 body 不搬（果凍彈跳是「以 body 樞紐壓扁、再往下補 0.77」，搬了落地時會離地）。
  - 第一版用整個部位的仿射擬合外插，離頂點遠的樞紐位移被放大到超過任何頂點的位移 → 改成就近內插。
- **原點、著地、尺寸**：原點全部不變。part-axes 把腿／下袍從上端縮短的 3 隻腳會離地（jiangshi 9.9 cm、skeleton 7.9 cm、mirror 5.6 cm）→ 整隻往下平移到最低點跟原本一樣（不影響分數）。飛行的 bat（最低點高 7.8 cm，身體縮小）、fairy（−1.1 cm）、crow 不做著地平移。
  外框變化：bat 翼展 +22%、身高 −11～−18%，fairy 翼 +22%，eboss 繞身晶石半徑 −20%（外框 −20%／−19%）、jiangshi 前後 −12%、skeleton 前後 −13%、slime 高 +12%、golem 高 +11%，其他 ≤ 8%（數字在 `verify_final.txt`、`flips_final.txt`；遊戲的碰撞半徑是程式裡的數字，不跟模型走）。
- **快取**：glbmon.js 抓模型用 `assets/models/<id>.glb?v=<APP_VER>`，sw.js 只用網址（含 ?v=）快取，**沒有**預先快取清單 → 檔名不變，上版時 APP_VER 換號，新網址就會抓到新模型；同一版號下已經玩過的手機會繼續用舊模型（所以一定要隨上版一起出）。版本號這次沒改。

## 遊戲內實測（DGX `~/projects/hand-variants-test`，新 `game-t13`、舊 `game-t13old`，腳本 `data/t13*.sh`）

- **載入／錯誤**（`src/monswap-test.js`，森林模式）：15 種 GLB 全部載到（`GLBMON.has` 全 true），pageerror 0、console error 0、HTTP 4xx 0、glbmon update 例外 0（遊戲平常會吞掉，測試裡包一層記錄）、fx3dErr 0。新舊都一樣。
- **動作**：每種 4 隻並排擺「靜止｜走路｜攻擊｜特殊」姿勢，相對靜止有轉動／移動的節點數 **新舊 15 隻完全相同**（例 lizard 10/9/9、knight 8/4/2、crow 7/7/7）、沒有 NaN。照遊戲 AI 動 5 秒（固定亂數種子）：移動距離、最大攻擊姿勢、特殊動作（鼴鼠鑽地、騎士舉盾、寶箱怪張嘴、精靈施法）、被移除的時間點新舊完全一樣；飛行的 bat、crow、fairy 高度正常。
- **效能**（`src/monswap-perf.js`，量法照 `tests/stack-perf-test.js`；GPU；真的按模式按鈕進去、預熱做完後一次生 15 種×2 隻、跑 6 秒）：

| 模式 | 版本 | 次數 | p50（ms） | p90 | 最慢一格（生怪後 6 秒） | 生怪那 1.5 秒最慢 | >50 ms 格數 | newProgs |
|---|---|---|---|---|---|---|---|---|
| 森林 vrBtn | 舊 | 4 | 16～17 | 24～28 | 32～41 | 31～38 | 0 | 0 |
| 森林 vrBtn | 新 | 6 | 17 | 23～28 | 32～46 | 30～54 | 0～1 | 0 |
| 鏡頭打怪 arFlat | 舊 | 3（第 2 次頁面載入逾時，重跑） | 16～17 | 25～26 | 34～44 | 31～62 | 0～1 | 0 |
| 鏡頭打怪 arFlat | 新 | 6 | 16～17 | 23～26 | 30～43 | 33～60 | 0～1 | 0 |

  → p50 一樣、最慢一格在同一個範圍（生怪瞬間的尖峰新舊都會出現 50～60 ms，是生怪本身，不是模型）、**沒有新編著色器**。三角形數、draw call 跟原本一樣（模型只改頂點數值）。
- **完整回歸**（照 t11-d.sh：cls-sim、cls-desk、reg、劇情 storytest3b、標題 title-reg、story-throw／arvr／yj／coop／seal／xr／vr-reach／shadow／forest-pack／newmon／book-box／stack／tutorial-nomon、手勢 handvar-gr）：見下方「回歸結果」。
- 劇情模式不用遊戲版怪物（用自己的劇情模型），這次只確認回歸沒壞。

### 回歸結果（最終模型，`data/t13-out/full3/`）

**全部通過**：cls-sim、cls-desk、reg（=== ALLDONE）、story-throw、arvr、yj、coop、seal、xr、vr-reach、shadow、forest-pack、newmon（新怪物行為）、book-box、手勢 handvar-gr 一次就過；
劇情 storytest3b（END、82 次點擊、ERRS []）、標題 title-reg（ALL PASS）、tutorial-nomon（PASS）、stack-test（PAGEERRORS []）重跑後通過，新舊（game-t13old）結果一樣。
- 第一次失敗的原因都不是模型：劇情、標題是頁面載入逾時（DGX 同時在跑效能測試），等機器空下來重跑就過；tutorial-nomon 是我把參數傳錯（第一個參數要遊戲資料夾）、stack-test 要用 GPU 跑（t12 的寫法），改正後新舊都過。

## 對照圖

每隻一張「舊模型｜新模型」：上排＝遊戲路徑近照（同一個框裁切），下排＝四種姿勢（靜止｜走路｜攻擊｜特殊）。
- `C:\Users\ethan\AppData\Local\Temp\claude\s\815745965785\scratchpad\monswap\<id>.jpg`
- 備份：`docs/experiments/scratch_backup/monswap/<id>.jpg`
- 原始截圖、數字：`work/game/{old,new}/`（`game-<id>.png`、`pose-<id>.png`、`monswap.json`）
- 其他角度：`work/off/final/sheet1.jpg`、`sheet2.jpg`

## 怎麼退回

- 舊模型備份：`old/V0.3.6/assets/models/<id>.glb`（15 個，跟 HEAD 一樣，md5 已確認）。
- 全部退回：`cp old/V0.3.6/assets/models/*.glb assets/models/`（或 `git checkout -- assets/models/*.glb`，還沒 commit 的話）。
- 單隻退回：只複製那一隻。程式完全沒改，換回來就好。

## 遇到的問題（給主 agent）

1. **sil-deform 換進遊戲不理想**：bench 只看一個斜的參考視角，遊戲裡怪物多半正面走過來。15 隻全部左右不對稱（P95 2.4～11% 身高），knight、mole 在遊戲裡看得出歪一邊；平面零件（mirror 鏡片）會被彎；jiangshi 袍子往前鼓蓋住補子。對稱化（`symmetry.py`）保留大部分分數（mole 78.4→77.4、icehog 72.0→70.0），但薄片多的（crow 羽毛、eboss、skeleton、lizard、knight）翻面變多。建議 sil-deform 下一版：左右對稱約束、薄片／平面當剛體、多視角。
2. **part-axes 的 carry 會把配件留在原處**：bat 的眼睛、鼻子、尖牙沒跟頭縮小移動 → 埋進頭裡；mimic 的鎖沒跟箱子前移 → 埋進去；mole 鼻子也是。bat 已用 `fix_headparts.py` 修好。
3. **color-krig 會把小的設計細節染掉**：jiangshi 胸前補子被染成袍子色（概念圖是借用的）。
4. **`dgx.sh push` 會把本機 `assets/models/*.glb` 當原模型推上 DGX**：本機換成新模型後，任何人跑 `dgx.sh score`／`push`，DGX bench 工作區的「原模型」就會變成新模型（baseline 重打會錯、off-view 的「原」也會錯）。這次每次跑完都用 `old/V0.3.6` 推回舊檔（最後已確認 DGX 上是舊檔）。上版後如果要繼續用 bench，建議 bench 的原模型改指 `old/V0.3.6/`，或上版後重建 baseline。
5. 舊版鏡頭模式效能測試有 1 次頁面載入逾時（120 s，DGX 同時有其他測試），重跑正常。
6. 第一輪遊戲截圖沒固定亂數（史萊姆顏色、魔像屬性、朝向每次不同）→ 第 2 輪起固定種子，新舊完全對得上。

## 檔案

| 內容 | 路徑（`M/`＝`assets/models/bench/methods/`） |
|---|---|
| 最終 15 個（已覆蓋到 `assets/models/`） | `M/swap-v1/final/<id>.glb` |
| 選擇 | `M/swap-v1/choice.json` |
| 疊加版、修正版 | `M/swap-v1/stack/{sil-ck,part-ck,part-ck-fix,sil-sym,sil-sym-ck}/`、`stack_log.txt`（頂點數／順序檢查） |
| 全部候選分數 | `M/swap-v1/scores.json`（`src/table.py`） |
| 檢查結果 | `verify_final.txt`、`flips_final.txt`、`visible_final.txt`、`symmetry_final.txt`、`pivot_log.txt` |
| 程式 | `src/stack.py`（疊色）、`fix_headparts.py`、`symmetry.py`、`pivot.py`、`assemble.py`（組最終版＝搬樞紐＋著地）、`verify_final.py`、`flips.py`、`visible.py`、`offview.py`／`offview_dgx.sh`／`offsheet.py`（其他角度）、`monswap-test.js`、`monswap-perf.js`、`montage.py` |
| DGX 測試腳本 | `dgx:~/projects/hand-variants-test/data/t13.sh`、`t13b.sh`～`t13f.sh`，輸出 `data/t13-out/` |

## 重跑

```bash
M=assets/models/bench/methods; S=$M/swap-v1; LR="python C:/Users/ethan/AppData/Local/Temp/claude/s/815745965785/scratchpad/local_run.py"
$LR python -X utf8 $S/src/stack.py                                    # sil-ck、part-ck、sil-sym-ck（sil-sym 要先做，見下一行）
for i in bat boss crow eboss fairy icehog jiangshi knight lizard mimic mirror mole skeleton slime; do python -X utf8 $S/src/symmetry.py old/V0.3.6/assets/models/$i.glb $M/sil-deform/$i.glb --fix $S/stack/sil-sym/$i.glb; done
python -X utf8 $S/src/fix_headparts.py old/V0.3.6/assets/models/bat.glb $S/stack/part-ck/bat.glb $S/stack/part-ck-fix/bat.glb head '^(ear|eye|fang|nose)'
bash assets/models/bench/dgx.sh score <ids> --model-dir $S/stack/<版本> --tag swap-<版本>   # 跑完要把 old/V0.3.6 的原模型推回 DGX（見問題 4）
$LR python -X utf8 $S/src/assemble.py && $LR python -X utf8 $S/src/verify_final.py
cp $S/final/*.glb assets/models/
```
