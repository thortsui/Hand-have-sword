# 商店街造型細節 V0.3.13：收邊（R16）、UV 拉伸（R04）、窗扇、雨水槽（STREET_TRIM_V0313）

2026-12-15。接 V0.3.12 稽核留下的商店街項目（`MODEL_AUDIT_V0312.md` 第 6、9 節；`STREET_HD.md`）。使用者：「不要吵我」→ 一路做完、數字合格就好。
四個畫質都做：寫實 高 `street/street.glb`、極高 `street/street_u.glb`；動漫 C 低 `street/street_ac_l.glb`、中 `street/street_ac_m.glb`。
改前的檔都備份在 `old/V0.3.12/assets/models/street/`（四個檔）。來源照舊是 `assets/models/street/old/V0.3.11/street.glb`。

## 1. 做了什麼

| 項目 | 做法（程式：`assets/models/src_lod/anime_c_enhance.py` 第 5 節） | 參數（`anime_c_rules.json`） |
|---|---|---|
| R16 收邊 | `untrimmed_edges()`：**直接用 `scene_realism.py` 的 R16 演算法**（同一份規則表）找沒收邊的外凸稜線（`r16_trim` 多記一份稜線幾何 `C.r16_edges`）；`trim_parts()` 依材質加收邊：石牆直角＝角石（一長一短交錯咬進兩面牆，五邊形截面）、其他石稜／台階＝石條（每塊 ≤ 1 m、縫 5 mm）、灰泥＝木角柱（beam）、木板＝深色木封邊條、同一排 ≥ 6 根直立木條（柵欄）＝背面 3 條橫撐。截面＝五邊形：兩面各蓋 w 寬、各凸出 t、往牆裡插 d（d ≤ 兩面寬的 45%，薄板也不會穿出去）。第二輪用「同材質 4 mm 內不算收邊」再找一次（只補灰泥、石牆、柵欄），見 3 節坑 5 | `models.street/street.trim` |
| 花台收邊 | 窗戶的花台（V0.3.12 新加的）正面上下兩條 0.7 m 稜線包深色木封邊條（各面凸出 6～8 mm、兩端多 6 mm；花在 n 0.17～0.27，封邊條從 0.276 起 → 不共面） | `defaults.windows.rim_mat` |
| R04 UV 拉伸 | ①新零件（hd_decor）UV 改成每個三角形在自己平面上的正交座標（等距）：木頭類 v 沿零件長軸（PCA，木紋方向）、其他 v 沿面往上、朝上的面 u＝x；②原本零件：`make_street_hd.py fix_stretch()`，用 R04 同一套判斷找出拉伸的零件，每個平面片用最小平方法擬合「平面座標 → 原 UV」2×2 矩陣，取最接近的旋轉（SVD 極分解，保留原本貼圖方向／鏡像）×材質密度；原 UV 退化就用 ① 的方向；角點複製成新頂點、UV 存 float32。**共面修正之後再跑一次**（`uvfix`，見坑 4） | — |
| 窗扇 | 原本的窗（`build_street.window`：十字木框）：`sashes_existing()` 找 win 玻璃片（0.6～0.9 m 寬、0.9～1.25 m 高、朝街），射線確認十字木框在預期位置才加；新加的窗（`window_parts`）：`sash_parts_new()`。樣式：低＝每半邊多一根直／橫窗格（窗框分格，24 面）、中／高＝左右兩扇框（leaf2，每扇 32 面）、極高＝四格各一個扇框（pane4）。扇框背面插進玻璃 3 mm、正面比窗格退 9 mm、外緣插進窗框／十字框 3 mm；只做右半邊再鏡像 | `defaults.windows.sash`、`street_hd.windows.sash`、`models.street/street.sash_existing` |
| 雨水槽 | `eaves()`：屋頂斜面（roof_*、法線 y 0.3～0.95）最低的水平邊＝簷口（背街的不做）。`gutters()`：簷溝中心在簷口正下 4 cm（低＝方槽、中＝U 槽、高／極高＝半圓槽＋兩端堵頭），掛鉤每 0.8 m 往牆打射線、插進封簷板 1 cm。`pipe_path()`：落水管位置從簷溝兩端往中間每 10 cm 試；每 4 cm 高度往牆打 3 條水平射線量「最前面的面」→ 需求＝前面＋(管半徑＋12 mm)×1.45 → max-plus 膨脹（斜率 ≤ 45°）→ 往下看 0.8 m 取整平（一層樓一段直管、出挑處 45° 斜接）；路徑沿管打 5 條射線不能撞到、管後面每個高度都要是牆材質（窗台、窗、招牌、門都不行）、底下要是地面；管夾每 1.2 m 插進牆 12 mm；底部插進地上的排水石（stone_grey，埋 3 cm）。圓管用斜接掃掠（轉角沒有內部端面） | `models.street/street.gutters` |

- 四級都同一套函式；寫實（高、極高）經 `make_street_hd.py`（零件收集成 `hd_decor`、寫實材質與貼圖），動漫（低、中）經 `make_anime_c.py enhance()`（併進原網格、bake 成頂點色）。
- 不懸空：每個零件都插進支撐（牆、窗框、玻璃、簷口、地面）；不共面：所有零件前後、端面跟既有面錯開 3～9 mm，剩下的交給 `coplanar_fix.py`（重產後一定要跑到 0）。

## 2. 前後數字

改前＝`old/V0.3.12/assets/models/street/`（V0.3.12 上線版），改後＝目前的檔。

| | 低（動漫 C） | 中（動漫 C） | 高（寫實） | 極高（寫實） |
|---|---|---|---|---|
| 三角形（make_lods stats） | 164,314 → **176,835（+7.6%，上限 10%）** | 219,496 → **243,741（+11.0%，上限 15%）** | 177,916 → 218,632（+22.9%） | 193,644 → 257,808（+33.1%） |
| 檔案 | 3.57 → 3.84 MB | 4.71 → 5.17 MB | 13.09 → 15.81 MB | 13.94 → 17.98 MB |
| R16 沒收邊（稜線數／長度） | 297／439.7 m → **27／63.9 m**（−91%／−85%） | 389／468.9 m → **32／68.3 m**（−92%／−85%） | 335／408.5 m → **12／26.0 m**（−96%／−94%） | 428／473.6 m → **12／26.0 m**（−97%／−95%） |
| R04 拉伸零件 | 0 → 0（沒有 UV） | 0 → 0（沒有 UV） | **324 → 0** | **324 → 0** |
| R20 共面（scene_realism）／coplanar_fix check | 0／0 → **0／0** | 0／0 → **0／0** | 0／0 → **0／0** | 0／0 → **0／0** |
| R17 長條石材沒分塊 | 0 → 0 | 0 → 0 | 0 → 0 | 0 → 0 |
| 真懸空 | 0 → **0**（float_fix check 0 群） | 0 → **0**（float_fix check 0 群） | 0 → **0**（float_fix 1,351 群全部是樹葉卡片，改前同樣 1,351；非葉片／發光 0） | 0 → **0**（同左） |
| 每格時間（SwiftShader，3 鏡頭平均，兩輪交錯取平均） | 182.2 → **187.2 ms（+2.8%）** | 209.9 → **219.4 ms（+4.5%）** | 507.3 → 557.5 ms（+9.9%，一輪） | 698.4 → 756.6 ms（+8.3%，一輪） |
| draw call（街頭／廣場／巷口） | 175／112／125 → 176／113／125 | 175／112／126 → 176／113／126 | 587／518／417 → 591／522／421 | 同左 |
| 遊戲載入 console 錯誤（model-load-v0312） | 0 | 0 | 0 | 0 |

- 動漫版的 R16 量 `bake --audit` 的副本（材質原名；合併成 ac_* 之後 scene_realism 認不出灰泥／石頭，直接量正式檔會是 0 條稜線）；副本沒經過共面／懸空修正，幾何差 3 mm 內，R16 一樣。改前的數字也是同一種副本（V0.3.12 的 `street_ac_*_audit.glb`）。
- 每格時間參考 ANIME_C.md 的量法（`anime-c-shot.js`，鏡頭＝街頭、廣場、巷口，每個鏡頭 15 格）；上一版紀錄 低 183、中 215 ms，這次同一台同一時間改前 182.2、209.9。
- 加了多少：原窗加窗扇 93 扇（低 2,232 面、中／高 5,952、極高 11,904）；新窗的窗扇（低 90 扇 bars、中 157 扇 leaf2、高 182 扇 leaf2、極高 185 扇 pane4）；收邊 稜線 323 條（第二輪多 43 條）→ 角石／石條／角柱／封邊條 434 塊（低 202 塊：直角用整條）＋柵欄橫撐 9 條（3 排）；雨水槽 簷口 81 個（背街不算），做成 36 組簷溝＋落水管（42 個簷口找不到能落地的路徑：山牆屋頂的側簷兩邊是鄰居或空地、窗戶太密），落水管共 224 段（每根約 6 段）。
- 剩下沒收邊的 12 條（高／極高）：灰泥 10 條（2.7 m 的樓上牆角，例：x 12.45、z −4.55）＋花攤木頭 2 條（0.4 m）。查過：這些稜線在來源檔（產生收邊用的 V0.3.11 street.glb）裡**不算沒收邊**（一般、嚴格兩種判斷都沒有）；寫實版把灰泥依 7 m 一段分色（`plaster_*_t<k>`，V0.3.12 的功能）之後，R16 依材質分零件，才多出這些稜線。要補得在分色之後再找一次稜線，這次沒做。動漫版剩 27／32 條（灰泥為主、中畫質另有 6 條石頭），原因同類（動漫版 bake 前的焊接／方塊化跟寫實版不同），沒有再追。

## 3. 坑（含失敗的嘗試）

| # | 做法 | 結果 | 改法 |
|---|---|---|---|
| 1 | 落水管從簷溝端點 25 cm 開始試 | 簷口比山牆多出 0.32 m，前幾個位置下面是空的（射線打不到牆） | 從 0.45 m 開始、試到簷溝一半 |
| 2 | 管中心離最前面的面＝管半徑＋12 mm（水平） | 36 根簷溝只成功 1 根：45° 斜段的垂直間隙只有水平間隙的 1/√2，斜段擦到椽尾、樑頭（collide 1,434 次） | ×1.45 |
| 3 | 直接用膨脹結果當路徑 | 木構凸 2 cm 的地方也拐彎：8 根管 142 段；整平後 36 根 478 段；再加「往內斜就一路斜到底」 | 往下看 0.8 m 取最大、差 < 6 cm 不拐、往牆靠時不停 → 36 根 224 段（每根約 6 段：直－斜－直－斜－直） |
| 4 | UV 拉伸只在寫檔時修（寫完 R04＝0） | 跑完 coplanar_fix 又變 292：推頂點 3 mm 讓薄零件（鐵件 2～4 mm、木條側面）的 3D 形狀變了、UV 沒變。**V0.3.12 的 324 個拉伸零件，大部分就是上一版共面修正造成的** | 共面修到 0 之後再跑 `make_street_hd.py uvfix`（只換 UV、複製頂點，位置不動 → 共面維持 0） |
| 5 | 收邊只補「R16 判沒收邊」的稜線 | R16 還剩 72 條（柵欄 60、灰泥 10）：來源裡相鄰的木條／相鄰房子的灰泥牆「同材質 4 mm 內」算有收邊，coplanar_fix 推開 3 mm 後就不算了 | 第二輪 same_ok＝False 再找一次，只補灰泥、石牆、柵欄（木板縫不加，不然每條板縫都多一條封邊） |
| 6 | 柵欄橫撐的方向用「側面法線的軸」判斷 | 木條稜線兩個面一個朝 x、一個朝 z，判不出來 → 橫撐變成 2.5 cm 長的小塊 | 同高度的稜線在水平面單連結分群（0.4 m），排的方向＝分布比較長的軸 |
| 7 | 花台封邊條從 n 0.27 起 | 跟花的正面（0.27）背對背共面 | 0.276 起 |
| 8 | U 槽截面多反轉一次 | 側面法線朝內（煙霧測試抓到） | 拿掉反轉 |
| 9 | fix_stretch 遇到面積 0 的三角形 | 最小平方法 SVD 不收斂（NaN） | 退化三角形 UV 照舊 |
| 10 | 寫檔後灰泥分色從原 buffer 讀 POSITION | fix_stretch 換過的 accessor 在新資料裡，讀錯位置 | 改讀累加後的 buffer |

## 4. 改了哪些檔

| 檔 | 改了什麼 |
|---|---|
| `assets/models/src_lod/anime_c_enhance.py` | 新第 5 節：`sash_parts_new`、`sashes_existing`、`ring_tris`、`untrimmed_edges`、`trim_parts`（角石／石條／角柱／封邊條／柵欄橫撐）、`gutters`／`eaves`／`pipe_path`／`gutter_tris`／`tube`、`merge_parts`、`world_bvh`；`window_parts` 加窗扇、花台封邊條；`windows` 依畫質挑窗扇樣式 |
| `assets/models/src_lod/make_anime_c.py` | `enhance()`：加窗前先 `sashes_existing`，加完窗、木箱後 `trim_parts`、`gutters`；統計多 `v0313` |
| `assets/models/src_lod/make_street_hd.py` | Blender 段同上（收集成 hd_decor）；`meter_uv`（等距 UV、木紋沿長軸）、`fix_stretch`（R04）、新指令 `write h,u`（可只寫一級）、`uvfix <glb…>`（共面修完後再修 UV） |
| `assets/models/src_lod/anime_c_rules.json` | `defaults.windows.sash／sash_bar／rim_mat`、`models.street/street.sash_existing／trim／gutters`、`street_hd.windows.sash` |
| `assets/models/src_scene/scene_realism.py` | `r16_trim` 多記沒收邊稜線的幾何（`C.r16_edges`）、`C.r16_same_ok` 開關（判斷本身不變） |
| `tests/anime-c-shot.js` | 新模式 `trim`（四級改前／改後截圖＋效能，低中兩輪交錯）、`SHOTCAM` 截圖鏡頭 |
| `assets/models/street/street.glb`、`street_u.glb`、`street_ac_l.glb`、`street_ac_m.glb` | 重產＋共面／懸空修正＋UV 修正；備份 `old/V0.3.12/assets/models/street/` |
| `assets/models/lods.json`、`src_lod/LODS.md`、`models_index.json` | `make_lods.py stats`、`build_models_index.py` 重跑 |
| `assets/concept/anime-v1/ingame/street_收邊雨水槽_{低,中,高,極高}_對照.jpg` | 遊戲內前後對照（街上往北側麵包店看） |

工作檔（不提交）：`assets/models/src_lod/work/street_trim/`（改前／改後稽核 json、截圖、效能 run.log／trim.json、分級工作清單 jobs_l／jobs_m.json）。

## 5. 重跑指令

```
# 0. 備份（已有就不覆蓋）：old/V0.3.12/assets/models/street/{street,street_u,street_ac_l,street_ac_m}.glb
# 1. 寫實 高／極高（Blender MCP，一級約 50 秒）
import sys; sys.argv = ['blender', '--', 'blender', 'h']      # 再跑一次 'u'
exec(open(r'<專案>/assets/models/src_lod/make_street_hd.py', encoding='utf-8').read(), {'__name__': '__main__', '__file__': r'<同上>'})
sys.argv = ['blender', '--', 'write', 'h,u']; exec(…同上…)
# 2. 共面（Blender MCP）：每個檔重複跑到「修後 tri_pairs 0」（高、極高各 3～4 次 × 4 輪）
sys.argv = ['coplanar_fix.py', 'fix', f, f, '--off', '0.003', '--rounds', '4']; exec(open('assets/models/src_scene/coplanar_fix.py'…))
# 3. UV 拉伸（共面修完之後；Blender MCP）
sys.argv = ['blender', '--', 'uvfix', 'assets/models/street/street.glb', 'assets/models/street/street_u.glb']; exec(make_street_hd.py)
# 4. 動漫 低／中
python -X utf8 assets/models/src_lod/make_anime_c.py build --only street/street --levels l,m --mcp    # 產生 jobs.json（可拆成一級一個）
（Blender MCP）sys.argv = ['blender', '--', 'blender', r'<jobs_l.json>', 'mcp']; exec(make_anime_c.py)      # 一級約 55 秒
python -X utf8 assets/models/src_lod/make_anime_c.py bake --jobs <jobs_l.json> --audit                    # 一般 Python（要 Pillow，Blender 沒有）
（Blender MCP）coplanar_fix fix --off 0.003 到 0 → float_fix fix --batch（花攤的花、水果、花盆 49 群，動漫版每次重產都會冒出來）→ 再 coplanar_fix 到 0
# 5. 檢查
python -X utf8 assets/models/src_scene/coplanar_fix.py check assets/models/street/street*.glb
python -X utf8 assets/models/src_scene/float_fix.py check <檔>
python -X utf8 assets/models/src_scene/scene_realism.py audit <檔> --sem assets/models/street/street.semantic.json --skip R01,R02,R03,R06,R11,R13   # R04／R16／R20
   （動漫版的 R16 要量 bake --audit 的副本 assets/models/src_lod/work/anime_c/street_ac_*_audit.glb：合併成 ac_* 材質後 R16 認不出灰泥／石頭）
node tests/anime-c-shot.js <輸出> trim                 # 四級改前／改後截圖＋每格時間（低、中各兩輪交錯）
node tests/model-load-v0312.js 8975 low,mid,high,ultra
python -X utf8 assets/models/src_lod/make_lods.py stats && python -X utf8 assets/models/src_lod/make_lods.py check
python -X utf8 tools/build_models_index.py
```
