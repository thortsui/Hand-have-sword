# 場景寫實修正紀錄：商店街模型（street.glb 產生程式）＋通用工具（2026-12-14，尚未上版）

範圍：只改 `assets/models/street/src/*`、`assets/models/street/street*.glb`、`anchors.json`、新增 `street.semantic.json`、`street_l.glb`，
新增 `assets/models/src_scene/scene_realism.py`、`scene_realism_rules.json`、`realism_lib.py`、`stub/`，`fix_wood.py` 只加兩個木材名稱。
執行期（fx3d/town.js、forest2.js、scenesoft.js、index.html）是另一位實作者做的，見 `FIXES_RUNTIME.md`。
原檔備份：`old/V0.3.9/assets/models/street/`（原有的 street.glb／street_m.glb 沒覆蓋；這次修前的版本另存 `*_before_scene_fix.glb`、`anchors_before_scene_fix.json`、`src_before_scene_fix/`）。

## 1. 結果總表

| 項目 | 修前（HEAD 工作區的 street.glb，已含 fix_wood） | 修後 |
|---|---|---|
| scene_realism 分數 | 0／100 | **46／100** |
| 問題件數（高／中／低） | 169／724／89（R11 比例沒有語意紀錄、沒算） | **15／501／0** |
| 真懸空（R01） | 80 群（261 個零件） | **0** |
| 埋入過深（R02） | 18 | 0 |
| 錨點離地／陷地（R03） | 0（舊錨點只量物件原點；lamp 低 12 cm 是人工發現的） | 0（含新的 NPC 站位錨點） |
| 只有兩個面的板（R06） | 0（規則最後版本：兩面距離 ≤ 6 cm 且有側邊被拿掉才算；舊窗板跟窗框焊在一起量不到，doors.md 人工量到 440 面） | 0 |
| 一整塊假裝多片板（R07） | 77 | 0 |
| 實心大木塊（R08） | 20 | 0 |
| 長條石材沒分塊（R17） | 100 | 0 |
| 布太厚（R19） | 87 | 0 |
| 同一張貼圖跨功能類別（R15） | 3 張（stonewall 給牆／門框／台階／路緣，cobble 給路／人行道，slate 給石板與紅瓦，plank 給門／地板／家具／圓木牆） | 0 |
| 葉子用地面落葉貼圖（R21） | 8 | 0 |
| 直立轉角貼圖錯位（R05） | 直立轉角 97.5%、全部稜線 98.6% | 直立轉角 34.1%（每個零件 1 個接縫、放在背向街道那一角；石板路 0%、加工石 8%、台階 3%、灰泥牆 13～35%），全部稜線 59.8% |
| 轉折沒收邊（R16） | 343 條 | 280 條 |
| 共平面重疊（R20） | 246 對 | 1,716 對（**變多**：分塊石、轉角石、勒腳、木構與牆面的貼合面；大多在牆裡看不到，見第 6 節） |
| 比例（R11，語意紀錄 219 筆） | — | 0 件超出（門把 0.95 m＋地板、台階 2R＋T＝0.63／0.61、招牌淨高 ≥ 2.46 m、遮雨棚 ≥ 2.18 m、座高 0.46、桌高 0.75、層板跨距／厚 ≤ 21、花箱托架 2～3、窗板 180°＋2 鉸鏈、雜草每 10 m ≥ 10 叢） |
| 木紋方向（fix_wood audit） | — | 25,637 面，錯 0 |
| 檔案大小 | street.glb 11.87 MB、street_m 4.85 MiB | street.glb **11.67 MB**（≤ 12）、street_m **4.92 MiB**（≤ 5）、新 street_l **2.49 MiB** |
| 三角形（實例展開後） | 76,959（獨立 50,427） | 高 186,892（獨立 152,908）、中 173,638、低 160,852 |

報告原檔：`C:\Users\ethan\AppData\Local\Temp\claude\s\815745965785\scratchpad\scene_fix\audit_before.md／.json`、`audit_after.md／.json`。
對照圖（遊戲自己的 town.js＋glb、無頭 Chromium）：同資料夾 `compare_1.jpg`～`compare_3.jpg`（每張 4 組「修前｜修後」）、`overview_after.jpg`，單張在 `shots/before`、`shots/after`。

三角形為什麼變多：門、窗板、桌面、櫃台、箱子拆成真的板；木桶 20 片桶板＋6 道箍；轉角石、分塊的路緣／台階／壓頂；鉸鏈、托架；圓木牆；草與葉簇卡片。
檔案沒有變大的原因：① glb 改用 KHR_mesh_quantization（位置 int16、法線 int8、UV int16＋KHR_texture_transform，three.js 原生支援、不用解碼器，每頂點 32→16 bytes）；
② 照片法線圖高畫質縮到 512、中畫質 192；③ 舊 cobble 照片換成程式產生的小貼圖。中畫質另外刪掉 9 cm 以下的小零件（木釘、擋片、小花）、平面著色的網格不存法線（three.js 自動 flatShading，畫面相同）。

## 2. 逐項（高、中嚴重度；編號照各報告）

### doors.md
| # | 修了沒 | 怎麼修 | 修後數字 |
|---|---|---|---|
| H1 門縫透光 | ✅ | 洞內門樘框（6 cm 寬、包住整個 30 cm 牆厚）＋三邊門擋條；門板寬＝框內淨寬 − 6 mm | 每邊縫 3 mm，門擋條在後面擋光 |
| H2 窗板 0 厚、斜開、無鉸鏈 | ✅ | `RL.shutter`：2～3 片 3.2 cm 板（6 面都輸出）＋2 橫擋＋Z 斜撐，打開 180° 貼牆（石牆離 6 mm、半木造蓋在木構外 2.6 cm），2 條帶狀鉸鏈＋擋片 | R06＝0；語意 79 組全部 180°、2 鉸鏈 |
| H3 地板貼圖造成門上假橫縫 | ✅ | 門窗板換程式產生的 `grain_door`（通長木紋、沒有板縫、上下可平鋪） | — |
| H4 整塊假裝多片 | ✅ | `RL.planks`／`ledged_door`：門 7～8 片 15 cm 板、縫 1.5 mm（V 縫）；招牌 2 片；城門外層 13 片直板＋內層橫板 | R07＝0 |
| H5 花箱掛在窗台底下、端面年輪 | ✅ | 5 片 2 cm 板的空箱、背板貼牆、2～3 個 L 形扁鐵托架；箱頂在窗台底下 5 mm | 語意 63 個全部 ≥ 2 托架 |
| H6 城門門環懸空 | ✅ | `RL.ring_pull`：圓底座貼門面＋環 | 懸空 0 |
| M1 招牌太低 | ✅ | 橫臂 3.45 m、有出挑的房子固定在樓上牆面；2 片板＋鐵框＋掛環 | 板底離人行道 ≥ 2.46 m |
| M2 遮雨棚太低、硬板、缺構件 | ✅ | 布 5 mm 沿法線、每條中段下垂 1.5 cm、牆上木壓條＋前橫桿＋側臂；有出挑的房子掛在樑頭下（2.78） | 最低點離人行道 2.18 m（無出挑 2.52）；Seattle 2.13 通過，DC 2.44 只有無出挑的通過 |
| M3 橫擋錯面、無鉸鏈門閂 | ✅ | 橫擋＋斜撐在背面、正面 2 條鍛鐵長鉸鏈＋門環 | R12 門 25 扇都有 |
| M4 把手高度 | ✅ | 把手＝室內地板＋0.95 | 0.95 |
| M5 木屋門口台階 | ✅ | 2 級 0.145×0.32 石階 | 2R＋T＝0.61 |
| M6 玻璃太大、缺窗扇 | 部分 | 鉛條菱格貼圖（`leaded`，菱格約 15 cm）、十字框 8 cm、下框 8 cm、窗框只在牆裡 8 cm（不再包滿 33 cm）；沒做開啟的窗扇 | — |
| M7 窗台不洩水 | ✅ | `RL.sill`：外斜 2 cm、外伸 6 cm、滴水槽（三塊拼出 1 cm 槽），> 1.2 m 分塊 | — |
| M8 城門太厚、缺小門、門下沒鋪路 | ✅ | 兩層各 6 cm、鉸鏈帶從鉸鏈側伸出 2/3、小門框線、中線搭接壓條、門洞鋪條石 | — |
| M9 森林城門 | 不屬於 glb（執行期處理） | | |
| M10 上下截門 | ✅ | 同一門框、同一鉸鏈軸，上半往內開 100° | — |
| M11 玻璃黑洞 | ✅ | `win` 改鉛條灰藍玻璃貼圖（名稱不變，遊戲照常控制發光） | — |
| M12 對比 | 部分 | 背景貼圖降飽和、降對比；家具木頭加深；門窗板飽和提高 | R13 剩 4 對（見第 3 節） |

### furniture.md
| # | 修了沒 | 怎麼修 |
|---|---|---|
| F2 咖啡座浮 12 cm | ✅ 腳底查地面高度表 `RL.gy`（石板路 0）；桌高 0.75、椅子改 `RL.chair`（椅背接後腳延伸的立柱） |
| F3 花攤斜層板懸空 | ✅ 兩級階梯架（側板撐住）、花放在陶盆／花桶裡；地上花桶避開花店女孩站位 |
| F4 木桶箍浮、2 道 | ✅ `RL.barrel_staved`：20 片桶板、6 道有厚度的箍（內徑＝該高度桶身半徑）、3 片板拼的桶頭凹進 3 cm |
| F5 實心板 | ✅ 桌面、長椅、櫃台、工作檯、擱板全部拆板；桌面 4 mm 倒角、兩端封邊 |
| F6 轉角 UV | ✅ lib.py UV 群組框架（見第 4 節） |
| F7 齒輪浮、層板跨距 3 m | ✅ 齒輪立在層板上、齒插進輪盤；層板木托架每 ≤ 0.74 m |
| F8 柴堆浮 | ✅ 人行道上、兩根墊木、0.4 m 劈柴、上排卡在下排溝裡（內切半徑算高度） |
| F9 酒館桌跨路緣、無橫撐 | ✅ 整組移到石板路；`RL.trestle_table`（腳座＋立柱＋頂托＋長橫撐＋木楔）；長椅內緣伸進桌下 |
| F10 麵包店長椅實心 | ✅ `RL.bench` |
| F11／F12 木箱實心 | ✅ `RL.crate`：板條＋角柱＋包角鐵；水果箱 50×30×30 開口、水果坐在墊紙上；巷子木箱有蓋（遊戲酒瓶 top_y 0.6 不變） |
| F13 鐵匠桶跨路緣 | ✅ 改開口淬火水桶，放人行道 |
| F14 櫃台伸出店外離地 | ✅ 開放店面加石檻平台（0.15）、櫃台＝框＋直板＋踢腳＋前凸檯面 |
| F15 工作檯實心 | ✅ 檯面 7 cm＋4 腳＋橫撐＋下層板 |
| F16 椅背沒結構 | ✅ `RL.chair` |
| F17 牆上層板沒托架 | ✅ `RL.wall_shelf`（木 L 托架）、麵包擱板 3 支鐵托架 |
| F18 倒角 | 部分：桌面、座板、檯面、台階、門檻、加工石倒角；其他木頭 3 mm 倒角因檔案預算省略（`RL.MIN_BEVEL`） |
| F19 對比 | 部分：家具木頭色調加深（0.74,0.60,0.46） |
| F1、F21、F23 | town.js 程式物件，執行期處理 |

### stone.md
| # | 修了沒 | 怎麼修 |
|---|---|---|
| #1 轉角錯位 | ✅ UV 群組框架＋轉角石（一長一短交錯咬進兩面牆，房屋、城門塔） |
| #2 牆底懸空 2 cm | ✅ 牆、院牆、城牆、塔、基座、路緣、台階一律從 y＝−0.10 起；地面頂 0；城門洞鋪石 |
| #3 石板路石塊太大 | ✅ 程式產生小方石 `setts`（12.5 cm、塊寬 10～16 cm） |
| #4 背景太亮太花 | ✅（貼圖部分，見第 3 節） |
| #5 台階比例 | ✅ 級高 0.12、踏面 0.39（2R＋T 0.63）、每級 2 塊、前緣倒角；anchors `stairs.z` 改 [−4.0, −2.83]、加 `tread` |
| #6 路緣 | ✅ 1 m（±20%）一塊、6 mm 縫、上緣倒角、頂面跟人行道齊平 0.12 |
| #7 加工石用亂石紋 | ✅ `ashlar`（門框、壓頂、轉角石）、`limestone`（窗台）、`stepstone`（台階）、`granite`（路緣）、`citywall` 各自一張 |
| #8 烤窯圓頂 | ✅ 16×8 段、經緯度 UV（磚一圈一圈）、`ovenbrick` 燻黑磚；台面高度沒改（遊戲火焰位置用 mouth 錨點） |
| #10 紅瓦是石板 | ✅ `claytile` 魚鱗瓦 18.75×15 cm、半圓脊瓦 |
| #11 倒角 | 部分（加工石、台階、門檻；牆石不倒） |
| #12 門檻 | 部分：門檻比室內地板高 2 cm |
| #13 勒腳 | ✅ 包到兩側各 1.5 m＋頂部收邊 |
| #14 城牆兩端 | ❌ 沒做（低） |
| #16 碎石掉落太深 | ✅ 掉落位置 y 0.06→0.15；碎塊改成兩級 L 形 |

### timber_floating.md
| # | 修了沒 | 怎麼修 |
|---|---|---|
| A1 斜撐方頭插柱、共平面 | ✅ 斜撐改平行四邊形、截到柱面；橫樑比柱多凸 2 mm、斜撐退 3 mm |
| A2 木釘 | ✅ 每根斜撐上端一根 2.5 cm（中畫質省略） |
| A3 凸出 5 cm | ✅ 凸出 2 cm、插進牆 4 cm |
| A4 柱距 | ✅ > 1.6 m 補柱（目標 ≤ 1.15 m） |
| A5 斜撐太陡 | ✅ 格寬太窄（> 62°）改 45° 腳撐＋頭撐 |
| A9 出挑 | ✅ 每層都出挑、樑頭每 1.2 m、角柱下托架 |
| A10 椽 | ✅ 街道側簷下椽尾每 0.8 m |
| A14 板縫 | ✅ 見 H4 |
| A15 鉸鏈 | ✅ |
| A17 木桶 | ✅ |
| A18 木屋圓木 | ✅ ⌀28 cm 圓木一根根疊、轉角交錯伸出 25 cm、中間填縫層；屋內地板條 |
| A19 籬笆 | ✅ 立柱 10×10 每 ≤ 2 m 埋 0.6 m、斜頂；尖樁 8 cm 縫 7 cm 釘在橫樑；籬笆整個在花園內 |
| A20 院門 | ✅ 直板＋鉸鏈，往院子裡開 |
| A21 倒木 | ✅ 軸心＝半徑 − 1 cm（整條貼地） |
| A22 柴堆 | ✅ |
| 3.1 院門 17 扇懸空 | ✅ 門板貼門洞一側、鉸鏈、拇指門閂；門洞上加過樑 |
| 3.2 旗座球、咖啡杯蒸氣、齒輪 | ✅ |
| 3.3 吊燈燈罩封死 | ✅ 改鐵框燈籠（四角柱＋頂底框），看得到裡面暖光 → 執行期的位移可以停用 |
| 3.4 錨點 lamp_* y＝0 | ✅ y＝0.12（實際地面） |
| 3.4 NPC 站位 | ✅ 新增錨點（腳底位置）：`npc_baker` (−0.4, 0, −3.4)、`npc_florist` (38.6, 0, −3.1)、`npc_crafter` (80.7, 0.15, −5.6)、`npc_fiancee` (162.0, 0.39, −7.6)。town.js 的 mkNpc 要改讀這些（執行期協調） |

### vegetation_ground.md
| # | 修了沒 | 怎麼修 |
|---|---|---|
| T1 行道樹落葉貼圖 | ✅ 葉簇卡片 `leafcard`（2×2 圖集、每張 0.36～0.5 m、alpha MASK、雙面）＋暗色內殼；低畫質只留內殼 |
| T2／T3 枝幹 | ✅ 胸徑 0.2 m、根張、4 主枝＋8 次枝（截面積遞減）＋中央主枝 |
| T4 間距 4 m | ✅ 7.5 m |
| T8 花箱葉 | ✅ 葉簇卡片＋純色花（不再貼落葉照片） |
| F1 切花 | ✅ 花桶裡一枝一枝（莖＋花頭） |
| G8 街道缺草 | ✅ 牆腳、路緣兩側、林蔭段草帶、木屋花園：草叢 4～10 片窄葉（≤ 1.4 cm）；中畫質刪掉很小的、低畫質留少量高的；材質名 `grass`／`grass_dry`（執行期偵測到就不另加） |
| D1／D2 地面 | ✅（貼圖） |
| D6 落葉 | ✅ 一片片 3～5 cm 小葉堆在路緣、牆角 |

## 3. 背景貼圖（跟執行期淡化分工）
- 我只改貼圖本身的「髒、花」：`stonewall` 飽和 0.7→0.45、對比 ×0.6（亮度標準差 0.179→0.107）；`dirt` 飽和 0.8→0.5、對比 ×0.6（0.170→0.088）；
  新的地面貼圖一開始就低對比：`setts` 0.059、`flags` 0.037、`granite` 0.010；色調往中性靠（cobble 0.86/0.82/0.76 → 0.92/0.91/0.88、stone 0.97/0.91/0.81 → 0.95/0.92/0.87、灰泥飽和 ×0.65）。
- 整體淡化（往霧色、距離）由執行期 `fx3d/scenesoft.js` 做，不重複。新貼圖名稱與基準（亮度標準差、HSV 平均飽和度，跟 REF_TEX 同一個量法）要加進 REF_TEX：
  `setts_col [0.0591,0.0844]`、`flags_col [0.0368,0.1256]`、`granite_col [0.0100,0.0127]`、`citywall_col [0.0485,0.0377]`、`ashlar_col [0.0286,0.2048]`、`limestone_col [0.0069,0.0977]`、`stepstone_col [0.0095,0.0176]`、`claytile_col [0.0644,0.6513]`、`ovenbrick_col [0.0980,0.5168]`、`grain_door_col [0.0253,0.3544]`、`grain_furn_col [0.0397,0.4008]`、`grain_log_col [0.0310,0.4258]`；
  沿用舊名但數字變了：`stonewall_col [0.1069,0.0336]`、`dirt_col [0.0876,0.0846]`、`plaster_col [0.0562,0.0695]`。`cobble_col` 已不存在。
- 新材質名稱：背景類沿用前綴（`stone_sill`、`stone_*`、`plaster_*`、`roof_*`、`cobble`、`pave`、`curb`、`ground`）；新增 `oven_brick`、`chink`（圓木填縫）、`wood_dark`、`gate_wood`、`foliage_shell`、`hedge_shell`、`grass`、`grass_dry`、`litter`、`soil`、`stem`、`water`、`flower_orange`。
- R13 剩 4 對（亮度比 < 1.5 且色差 ΔE < 30）：家具木頭／城門木 vs 泥地（實際不相鄰）、白花 vs 白灰泥、米白布條 vs 石牆。

## 4. 通用工具
- `assets/models/src_scene/scene_realism.py`：`audit`（22 條規則、Markdown＋JSON、分數）、`dump`（不開 Blender 重跑產生程式）、`finalize`（alpha、雙面、量化、中畫質刪小零件、平面著色省法線）、`lowfi`（低畫質：無貼圖、代表色＋頂點色濺水帶、刪葉卡與小零件）。
- `assets/models/src_scene/scene_realism_rules.json`：規則門檻、現實來源、嚴重度、功能類別表、貼圖真實尺寸表。
- `assets/models/src_scene/realism_lib.py`：倒角方塊、多片板、直板門、窗板＋鉸鏈＋門樞＋擋片、門環、L 托架、木桶、木箱、支架桌、長椅、椅子、牆上層板、轉角石、分塊長條石、路緣、窗台（洩水＋滴水槽）、草叢、葉簇卡片、地面高度表、語意紀錄。
- `assets/models/street/src/lib.py`：UV 群組框架（側面沿凸包周長展開、頂底從正面稜線折過去、洞口側面繞稜線攤平、球體可用經緯度）、`uvgroup`、`tag`、alpha／雙面／純色貼圖材質。

## 5. 重跑流程
```
python assets/models/street/src/prep_tex.py                                  # 貼圖（含程式產生的）
python <scratchpad>/local_run.py "C:/Program Files/Blender Foundation/Blender 4.2/blender.exe" --background --factory-startup --python assets/models/street/src/build_street.py
python assets/models/src_scene/fix_wood.py fix street.glb fw.glb   ；  fix_wood.py endgrain fw.glb eg.glb assets/models/street/src/tex    （_m 用 tex512）
python assets/models/src_scene/scene_realism.py finalize eg.glb   assets/models/street/street.glb   --alpha foliage,hedge --double grass,grass_dry --quantize
python assets/models/src_scene/scene_realism.py finalize eg_m.glb assets/models/street/street_m.glb --alpha foliage,hedge --double grass,grass_dry --quantize --flat --flat-frac 0.7 --drop-small 0.09 --keep-small-mats gilt,iron
python assets/models/src_scene/scene_realism.py lowfi    eg_m.glb assets/models/street/street_l.glb --drop-small 0.12 --quantize --drop-mats litter,stem --keep-small-mats gilt,iron
python assets/models/src_scene/scene_realism.py audit assets/models/street/street.glb --anchors assets/models/street/anchors.json
```
（整段在 `scratchpad\scene_fix\pipeline.sh`。fix_wood 讀不了量化後的檔，所以量化一定放最後。）

## 6. 還沒修／限制
- R16 轉折收邊剩 280 條稜線（395 m）：多是房子背面、側面看不到的牆角、灰泥牆上層轉角、少數家具下緣；R20 共平面重疊 1,716 對（大部分在牆裡、鏡頭看不到，例如勒腳背面貼牆面）。
- R04 剩 15 個零件：烤窯圓頂極區（經緯度 UV 本來就會）、木桶頭弧邊被 fix_wood 重投影的小面。
- 窗扇（可開的玻璃窗）、城牆兩端角塔、煙囪泛水、雨水槽與落水管、水井、梯子、籃子、門口車轍與水窪、頂點色髒污（高畫質）沒做。
- 木頭 3 mm 倒角只做桌面、座板（檔案預算）；行道樹仍是同一個原型（只轉向縮放）。
- 量化後的 glb：make_lods.py 的 build（用原檔拼網格）還沒測過讀量化檔；要重做 _u 時用 scratchpad\scene_fix\new\eg.glb（未量化）當來源。
- 執行期協調：REF_TEX 新名稱（第 3 節）、NPC 站位錨點、吊燈已修、glb 內含草。

## 7. V0.3.10 整合時的修正（2026-12-14）
- 執行期 audit（town 低畫質＝street_l）抓到 **24 群真懸空**，直接 audit street_l.glb 也是 24、street_m 也有：工藝品店後牆的齒輪（gilt）靠 5 cm 的齒互相咬合、城門鐵件靠小鐵片貼門，
  `--drop-small` 把齒、鐵片刪掉 → 齒輪、鐵件跟支撐分開 5.5～8.4 mm。（只刪到 0.09 也還有 13 群。）
- `scene_realism.py` finalize／lowfi 加 `--keep-small-mats`：列出的材質不刪小零件。street_m、street_l 用 `--keep-small-mats gilt,iron` 重做（流程其他參數不變；沒加這個參數時重做結果跟原檔 md5 相同）。
- 結果：street_l 真懸空 24 → **0**（分數 56.2 → 68.2，2.49 → 2.58 MiB）；street_m 真懸空 → **0**（分數 44.5，4.92 → 5.06 MiB）；street.glb 46.0、真懸空 0（不變）。
