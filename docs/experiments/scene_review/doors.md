# 場景寫實審查：門、窗、門框、窗板、遮雨棚、招牌（2026-12-14）

審查範圍：商店街 `assets/models/street/street.glb`（產生程式 `assets/models/street/src/build_street.py`、`lib.py`）、`fx3d/town.js`（程式替代屋、森林城門 `buildGate`）、`fx3d/title.js`（開始畫面，用的是 `buildTown`，結果跟 town.js 一樣）。
只審查，**沒有改任何專案檔**。1 單位＝1 公尺。座標用 three.js（Y 朝上，北側門面 z＝−4.5、南側 z＝+5.4）。

## 0. 方法

| 項目 | 做法 | 門檻 |
|---|---|---|
| 零件切分 | 讀 glb（純 numpy），同一節點、同一材質族（`xxx_end` 併回 `xxx`）、頂點位置焊接 0.1 mm 相連的三角形＝一個零件。共 76,959 三角形 → 5,338 個零件 | — |
| 分類 | 依材質＋外框尺寸：門板（shut_*／beam，0.04–0.08 × 0.9–1.25 × 1–2.4 m）、窗板、花箱、折疊門板、玻璃（win）、遮雨棚（linen_*、y>1.8）、招牌板（beam 0.76×0.70×0.05）、城門（gate_door_*） | — |
| 懸空 | 零件取樣點（頂點＋邊中點＋面內點）到鄰近其他零件三角形的最短距離（雙向），再用「邊穿三角形」測有沒有互相插入 | 距離 > 5 mm 且沒有插入＝懸空 |
| UV 拉伸 | 每個三角形 UV 面積 ÷ 3D 面積 × tile²（1＝正常）；另外算 UV 雅可比奇異值比（單方向拉伸） | 面積比 > 2 或 < 0.5、奇異值比 > 1.5 |
| 轉角連續 | 同零件兩個不共平面的面共用頂點時，兩邊 UV 差（換成公尺、考慮貼圖週期） | > 2 cm 算斷 |
| 彎曲 | 薄板零件最薄方向上頂點的層數／偏差 | 偏差 > 5 mm |
| 板縫 | 量 `plank_col.jpg` 欄平均亮度找板縫：u＝0、0.143、0.320、0.498、0.675、0.852（每片 181 px＝0.283 m，最後一片 149 px＝0.233 m）。看零件正面兩側邊緣離最近板縫多遠（邊緣「碎板」寬）、正面 V 方向跨過幾次貼圖接縫 | 碎板 < 7 cm、V 跨接縫 ≥ 1 |
| 透光縫 | 從門板左右緣外 1 cm 往門面法線兩個方向打光線，看打到什麼、多遠 | 打到 > 1 m 外的東西＝看得穿 |
| 對比 | 貼圖平均色（線性）× glb `baseColorFactor` → 相對亮度 Y，算 WCAG 對比 (Y1+0.05)/(Y2+0.05) | 重點物件對背景建議 ≥ 3:1 |
| 近照 | 無頭 Chromium（playwright＋swiftshader）用 three.js r170 直接載 street.glb 算圖，太陽光＋陰影 | 圖在 `doors_img/`（縮圖總表 `doors_img/sheet_all.jpg`） |

工具（可重跑）：`doors_tools/doors_audit.py`（量測主程式：`python doors_audit.py street.glb out.json`）、`m2.py`（板縫）、`m3.py`（透光縫光線）、`view.html`＋`shoot.js`＋`shots.json`（近照）。`m2/m3` 讀的是 `doors_audit.py` 產生的 `doors.json` 與三角形快取 `tri.pkl`（快取在工作暫存區，重跑 probe 會重建）。

### 0.1 總量結果（先講沒問題的）

| 類別 | 數量 | 尺寸中位數（m） | 懸空 | UV 拉伸 | 彎曲 | 備註 |
|---|---|---|---|---|---|---|
| 門板（全高） | 24（＋2 片麵包店上下截） | 1.11 × 2.18 × 0.06 | 0 | 0（面積比 1.00） | 0（全是方塊） | 見問題 H1、H3、H4 |
| 窗板 | 220 片（＝440 片「單面」，見 H2）＋木屋 2 片 | 0.45 × 1.25 × 厚度 0 | 0（只靠鉸鏈邊線接觸） | 0 | 0 | 見 H2 |
| 花箱 | 61 | 1.0 × 0.24 × 0.22 | 0（頂面黏在窗台底下 4 cm） | 0（端面是年輪材質） | 0 | 見 H5 |
| 招牌板 | 21 | 0.76 × 0.70 × 0.05 | 0 | 0 | 0 | 見 M1、L1 |
| 遮雨棚條 | 168 條＋垂邊 | 條寬 0.36、出挑 1.30、垂 0.50 | 0 | 面積比 0.933（頂面投影，7% 縮） | 0 | 見 M2 |
| 玻璃 | 136 | 0.76 × 1.16（樓上窗）、1.5 × 2.64（店面） | 0 | 無貼圖 | 0 | 見 M6、M12 |
| 城門門片 | 2 | 2.5 × 6.0 × 0.30 | 0（門底離泥地 1 cm，< 真實門底縫） | 0 | 0 | 見 M8、H6 |
| 城門鐵件 | 18 | 帶 2.4 × 0.16 × 0.04 | **2（門環離門面 2 cm）** | 0 | 0 | H6 |
| 門窗招牌周邊小零件（門把、橫擋、窗櫺、窗台、鐵臂、圖案、花） | 1,534 | — | 0 | — | — | 只有咖啡杯招牌的 2 根「蒸氣」懸空 1.5 cm（L2） |

**結論**：使用者第 3 點「懸空」在這類物件只抓到 4 個小零件（城門門環 2、咖啡杯蒸氣 2）；第 1 點「UV 拉伸」沒有（fix_wood 之後面積比全部 1.00）；第 3 點「彎曲」沒有（全部是方塊）。真正的問題集中在：**第 2 點（一整塊假裝多片板、沒有接縫／框／鉸鏈）、貼圖選錯造成的假接縫、透光縫、構造邏輯（窗板、花箱、上下截門怎麼固定）、比例（招牌與遮雨棚太低、窗玻璃太大）**。

## 1. 問題表

嚴重度：高＝第一眼就看得出不真實或違反使用者硬規則；中＝走近或看第二眼會發現；低＝細節。

| # | 物件（節點名） | 現實應該怎樣（來源） | 建模現在怎樣（數字＋圖） | 差異 | 為什麼不一樣（程式位置） | 建議修法 | 嚴重度 | 自動檢查規則 |
|---|---|---|---|---|---|---|---|---|
| H1 | 全部關著的店門（street_0～5，24 扇，例：裁縫店門 x 8.945～10.055、z −4.72） | 門板跟門框的縫 2～3 mm，而且門框有門擋條（rebate／door stop，約 12 mm）擋住縫，從外面看不穿（木作常識；英國現成木門 40 mm 厚、裝在框裡，[Travis Perkins](https://www.travisperkins.co.uk/external-softwood-doors/redwood-ledged-braced-door-2032-x-813-x-40mm/p/360567)） | 門板寬 1.11、門洞 1.15 → **左右各 2.0 cm 縫，沒有門框、沒有門擋**。光線從縫往屋內打，24 扇裡 22 扇打到 5.5 m 外的後牆內面（例：裁縫店 `plaster_blue` 5.48 m）→ 看得到一條亮縫。圖 `21_door_slit_zoom.jpg`、`01_door_tailor_front.jpg` | 縫寬 ×7～10；完全沒有框 | `build_street.py` `door()` 200 行：`bx(x0 + 0.02, x1 - 0.02, 0.17, dh, ...)` 左右故意各內縮 2 cm；`house()` 用 `wall_holes` 挖洞後，門框只在牆外貼一圈 `trim`（179～181 行），洞內側面（門樘）沒有框料 | 加「門樘框」：洞內左右上三邊各一根 6×8 cm 木框（`beam`），門板寬＝框內淨寬 − 6 mm，門板後面加 1.2 cm 門擋條；或最少把縫縮到 3 mm | 高 | 門板兩側到門洞／門框的縫 > 5 mm，且從縫往門面法線打光線 1 m 內沒打到東西 → 錯 |
| H2 | 所有樓上與一樓窗戶的窗板（220 片；例：麵包店 x −2.99, y 4.68） | 外開木窗板 2.5～4 cm 厚（有側邊），每片 2～3 個鉸鏈（strap hinge＋牆上的 pintle 釘軸，36～60 吋高用 3 個），打開時**貼平牆面 180°**，用 shutter dog 在下鉸鏈高度扣住，不然風一吹就晃（[John Wright 安裝說明](https://cdn.shopify.com/s/files/1/1082/8880/files/General_Shutter_Hardware_Installation_Details.pdf)、[Hinge Outlet 選購說明](https://www.hingeoutlet.com/collections/shutter-exterior-home-hardware?page=1)） | 每片窗板**只有正反兩個面、沒有四個側邊**（glb 裡 440 片互不相連的 0 厚平面）；開角 **140～168° 隨機**（離牆面 12～40°），外緣離牆 **9～29 cm**（中位 20 cm），只靠一條邊線碰到窗框；**沒有鉸鏈、沒有擋片**。圖 `04_shutter_side_glancing.jpg`、`05_shutter_front.jpg` | 厚度 0（應 2.5～4 cm）；角度差 12～40°；鉸鏈 0（應 2～3） | `window()` 162 行 `rnd.uniform(140, 168)`；168 行 `box(c, (sw, wh, 0.04), shut, ..., skip=(0, 1, 3, 5))` 把上、下、左右四個側面都跳過（`lib.py` `hexa()` 119 行 skip 編號：0 底、1 頂、3 +x、5 −x） | 拿掉 skip（或只跳過貼牆那面）；角度固定 178～180°、背面離牆 1～2 cm；每片加 2 個鉸鏈帶（鐵 3×0.4 cm、長 0.6 × 窗板寬）＋牆上 pintle＋下方 shutter dog；窗板做成 3 片直板＋2 根橫擋＋1 根斜撐（Z 形） | 高 | ① 任一「板」零件只有兩個平行面、沒有側面（零件內三角形法線只有 ±n 兩種）→ 錯；② 窗板與牆面夾角 > 10° 且 < 170° → 錯；③ 鉸鏈邊 0.1 m 內沒有 iron 零件 → 缺鉸鏈 |
| H3 | 所有用 `plank` 貼圖的門、窗板、城門（shut_*、wood） | 門板、窗板是**整根通長的直板**（tongue-and-groove，22 mm 板厚、板寬依門寬平均分，[Venables Oak](https://www.specifiedby.com/venables-oak/ledged-and-braced-oak-doors)、[Make: 做法](https://makezine.com/projects/how-to-make-a-rustic-ledged-braced-door)），板中間不會有橫向接頭 | `plank_col.jpg` 本身是「交錯短板＋釘子列」的地板／甲板貼圖，板中間有橫向對接縫；而且 tile 1.6 m、上下接縫不連續（第一列與最後一列平均差 18.0，一般相鄰列 11.2）。**25/26 扇門、352/440 片窗板面、2 扇城門（各 3 次）**正面跨過 V 方向貼圖接縫 → 門上出現一條「全部板子同時斷開」的橫線。圖 `23_door_texture_seam.jpg`、`22_gate_bottom.jpg`、`13_gate_doors.jpg` | 門上有 1～3 條真實不存在的橫向接縫 | 材質表 `build_street.py` 33～34 行 `shut_*` 全用 `'plank'`；`lib.py` `_uv()` 355 行投影＋`TILE plank=1.6`；fix_wood 只轉木紋方向，沒管 V 接縫 | 門／窗板改用「通長直板」貼圖（另做 `door_plank`：每片 12～18 cm、無橫接頭、上下可平鋪），或至少讓 V 的 tile ≥ 零件高度＋把 V 起點對齊門板下緣 | 高 | 門、窗板、招牌等「單片木作」零件正面 V 範圍跨過整數（貼圖接縫）→ 錯；貼圖上下邊緣列差 > 1.3 × 平均相鄰列差 → 貼圖不可平鋪 |
| H4 | 門板、窗板、招牌板、城門、折疊門板 | 門 3～6 片板組成、板縫是真的凹槽（V 槽／bead），邊板寬度跟其他板相同或略窄（扣掉企口）（[Make:](https://makezine.com/projects/how-to-make-a-rustic-ledged-braced-door)） | 全部是**一個方塊**（門 10 三角形），板縫只是貼圖；而且板縫跟邊緣沒對齊：**10/26 扇門、222/440 窗板面、9/21 招牌、2/2 木屋窗板、2/6 折疊門板**的邊緣碎板 < 7 cm（例：木屋左窗板 2.9 cm、麵包店招牌 1.2 cm）；窗板 0.45 寬只裝得下 1.59 片「0.283 m 寬」的板。圖 `01_door_tailor_front.jpg`、`15_cottage_door_window.jpg` | 板數錯（窗板應 3 片 15 cm）、碎板、沒有幾何接縫 | `door()` 200 行、`window()` 168 行、`sign()` 216 行都只放一個 `bx/box`；fix_wood 修 UV 時每個零件加隨機位移（WOOD_AUDIT 4.4），所以板縫隨機落在任何位置 | ① 做 `plank_panel(w, h, t, n_boards)` 工具：真的拆成 n 片板（每片之間 3～5 mm 縫或 V 槽倒角 3 mm），UV 每片各自從 0 開始；② 或保留單塊但 UV 的 u 起點對齊板縫、u 比例讓「門寬＝整數片」 | 高 | 單片木作寬 > 0.3 m 但只有 1 個零件 → 「整塊假裝多片」；正面邊緣到最近板縫 < 0.25 × 板寬 → 碎板 |
| H5 | 花箱（61 個，shut_brown／shut_green；例：x 8.83～9.83, y 3.76～3.98, z −4.19～−3.95） | 花箱**放在窗台上**或下面用 2 個鐵托架（60 吋以上 3 個）撐、用結構螺絲鎖在牆上，箱深至少 8 吋（20 cm），底部有排水孔、底板墊高約 2 cm（[This Old House](https://www.thisoldhouse.com/windows/how-to-install-and-plant-planter-boxes)、[Walpole](https://shop.walpoleoutdoors.com/blog/how-to-install-window-boxes/)）；箱子是 2 cm 左右的板釘成的空箱 | 箱頂面黏在窗台石**底面下**，只有 4 cm 寬的接觸帶；箱背離牆 **6 cm**（離木樑 1 cm）；**下面沒有托架**；箱體是實心方塊、沒有頂面和背面，兩端被 fix_wood endgrain 貼成**整根原木的年輪＋髓心**。圖 `06_flowerbox_side.jpg`、`20_flowerbox_backgap.jpg` | 支撐方式不存在；端面材質錯（應看到 4 片 2 cm 板的邊） | `flowerbox()` 137 行 `bx(..., y - 0.22, y, zf + 0.06, zf + 0.3, ...)`，`window()` 173 行用 `y0 - 0.07`（＝窗台底面）當箱頂；`fix_wood.py endgrain` 的「端面」規則把 0.22×0.24 的短端當成實木截面 | 箱子放到窗台上（箱底＝窗台頂），背面貼牆（間隙 ≤ 5 mm）；或保留在窗台下但加 2 個 L 形鐵托架（4×0.6 cm 扁鐵）；箱體用 5 片 2 cm 板（前、後、兩端、底）拼，端面用 plank 不用年輪 | 高 | ① 零件只有「頂面」接觸、且接觸面在支撐物的**下方**（掛在東西底下）→ 錯；② 零件背面與牆面間隙 > 5 mm 又沒有托架 → 錯；③ endgrain 規則排除「空箱類」零件（端面 < 0.3 m 且零件是容器） |
| H6 | 城門門環（gate_door_L／R，iron 0.2×0.2×0.04，x 189.81, y 1.6） | 門環／門把的底座（rose／backplate）貼在門面上、用釘或貫穿螺栓固定 | 八角形鐵片從 `gx0 − 0.06` 到 `gx0 − 0.02`，**離門面 2.0 cm 懸空** | 懸空 2 cm（違反「絕對不能懸空」） | `build_gate()` 1130 行 `cyl((gx0 - 0.06, ...), (gx0 - 0.02, ...))` 起點少算 2 cm | 改成 `gx0 - 0.04`～`gx0`（底座貼門），外面再加一個鐵環（torus 半徑 0.08、粗 0.015） | 高 | 懸空規則（見第 3 節 R1）；另外 iron 小零件的最近距離 > 2 mm 就報 |
| M1 | 招牌（21 個；板底 y 2.13，伸出牆 0.33～1.09 m） | 掛在人行道上方的招牌，板底離地至少 **2.4 m**（[Woolwich 招牌條例](https://www.woolwich.ca/media/lmvncf3n/by-laws-sign-by-law-section-15.pdf)、美國多數城市 8 ft）～**2.6 m**（[North Yorkshire](https://northyorks.gov.uk/licensing-and-registration/road-licences/licences-objects-over-road)）；最低 2.1 m（[Surrey](https://www.surreycc.gov.uk/land-planning-and-development/healthy-streets/requirements-and-guidance/section?id=9.5)） | 板底離路面 2.13、**離人行道 2.01 m**；伸出 1.09 m，超過 0.9 m 寬的人行道和路緣 19 cm；9/21 個的鐵臂穿進一樓上方的出挑樓板樑。圖 `08_sign_bakery_side.jpg`、`09_sign_from_below.jpg` | 低 0.4～0.6 m（主角 1.7 m 走過會撞頭） | `house()` 598 行 `sign(sx, 3.0, 0.0, sym)`＋`sign()` 215 行 `T(lx, y - 0.52, ...)`：鐵臂高 3.0 是固定值，沒有參考樓層高、出挑樓板樑（`y0 - 0.24`～`y0`）的位置 | 鐵臂高改 `H0 + 0.0`～`H0 + 0.3`（3.2～3.5），招牌底 ≥ 人行道 + 2.5 m；有出挑樓板的房子，鐵臂固定在出挑樑正面（z＝J）而不是一樓牆面 | 中 | 伸出牆面 > 0.3 m 的物件，最低點 − 下方地面 < 2.4 m → 錯 |
| M2 | 遮雨棚（麵包店、水果攤、花店、玩具店、咖啡館、藥草店、藥水店、帽子店、甜點店） | 遮雨棚最低點（含垂邊）離人行道 ≥ **7 ft＝2.13 m**（[Seattle 建築規範 3202.2.3](https://www.seattle.gov/documents/Departments/SDCI/Codes/SeattleBuildingCode/2018SBCChapter32.pdf)），華府要 8 ft＝2.44 m（[DC 指引](https://planning.dc.gov/sites/default/files/dc/sites/op/page_content/attachments/Guidelines%20for%20Overhead%20Building%20Projections.pdf)）；構造是牆上的壓條＋前橫桿＋側臂或椽，帆布繃在框上，中間會微微下垂 | 垂邊底 y 2.20 → **離人行道 2.08 m**；布是 3 cm 厚、完全平的硬板（垂直方向加厚，不是沿法線）；只有 2 根 3 cm 斜撐從牆接到前緣，**沒有前橫桿、沒有牆上壓條、沒有側臂**；牆側直接插進牆或樑。圖 `10_awning_bakery_below.jpg`、`11_awning_side.jpg` | 低 5～36 cm；缺 3 種構件 | `awning()` 393～406 行：`P2 = (p[0], p[1] + 0.03, p[2])`（401 行）沿 Y 加厚；`house()` 474 行 `awning(a - 0.2, b + 0.2, 2.95, 0.0, ...)` 高度 2.95 固定、`drop=0.5` | 頂邊改 3.1～3.2 m、`drop` 0.4、垂邊 0.2 → 最低點 ≥ 2.45 m；加：牆上 4×6 cm 木壓條、前緣 4 cm 圓鐵橫桿、兩側各一根側臂；布改 5 mm 厚、沿法線加厚，條與條之間中段下垂 1～2 cm | 中 | 同 M1（最低點離地 < 2.13 m → 錯）；薄布零件厚度 > 1 cm → 錯 |
| M3 | 店門的橫擋、鉸鏈、門閂（24 扇） | 直板門的橫擋（ledge）和斜撐（brace）在**門的背面**（[Make:](https://makezine.com/projects/how-to-make-a-rustic-ledged-braced-door)、[B&Q 說明](https://www.diy.com/departments/ledged-braced-wood-external-door-h-1981mm-w-762mm/3663602791003_BQ.prd)）；早期木門幾乎都有鍛鐵長鉸鏈（strap hinge），可能裝在外面、裡面或兩面（[Building Conservation：Early Timber Doors](https://www.buildingconservation.com/articles/early-timber-doors/early-timber-doors.htm)）；另有門閂／門環 | 2 根 10 cm 高、2 cm 厚的 `beam` 橫擋貼在**街道那面**，沒有斜撐；**鉸鏈 0、門閂 0**；門把是 6 邊形小圓柱（半徑 4 cm，`n=6`，近看是六角柱）。圖 `01_door_tailor_front.jpg`、`23_door_texture_seam.jpg` | 橫擋位置錯面、缺斜撐／鉸鏈／門閂 | `door()` 201～203 行 | 外面改成 2～3 條鍛鐵長鉸鏈（長 0.6～0.8 m、寬 4 cm、厚 5 mm，尾端尖或捲花）＋門環或拇指門閂；橫擋與斜撐移到背面（或開著的門才看得到）；門把圓柱 `n` ≥ 12 | 中 | 門板 0.1 m 鉸鏈側內沒有 iron 零件 → 缺鉸鏈；`cyl` 半徑 > 3 cm 但 n < 10 → 多邊形太明顯 |
| M4 | 門把高度（木屋門 x 158.4、花店門 x 41.5） | 門把／把手中心離**室內地板** 0.86～1.22 m（34～48 吋，美國 ADA 2010 標準 404.2.7，依知識，未在本次搜尋開啟） | 門把固定在世界 y＝1.05：木屋地板 0.35 → 只高 **0.70 m**；花店 `floor_y=0.36` → **0.69 m**；其他店（地板 0.15）0.90 m 正常 | 低 16～17 cm | `door()` 203 行 `cyl((x1 - 0.2, 1.05, ...))` 用固定 1.05，沒有加地板高；同一函式的門板下緣 0.17、橫擋 0.6 也都是固定值 | `door()` 多一個 `floor` 參數，把手高＝floor + 0.95，門板下緣＝floor + 0.01 | 中 | 把手中心 − 門內地板高 不在 0.86～1.22 m → 錯 |
| M5 | 木屋門口（cottage，x 158.4, z −6） | 室外台階踏面深 ≥ 25.4 cm（IRC R311.7.5.2 的 10 吋，依知識）、階高 ≤ 19.6 cm | 0.17 高的門檻石只露出基礎外 **7 cm**（石階到 z +0.12、石基礎到 +0.05），上去還要再爬 0.18 到門洞底 0.35；門板下緣 0.17 埋在 0.35 的基礎裡。圖 `15_cottage_door_window.jpg` | 踏面少 18 cm | `build_cottage()` 914 行沿用 `door()`，`door()` 182 行門檻石高度與深度固定（0～0.17、伸出牆 0.12），沒有依木屋 `fy=0.35` 調整 | 木屋門外做 2 階石階：每階 0.175 高、0.30 深，上階頂＝0.35；門板下緣改 0.36 | 中 | 門洞底比外地面高 > 0.2 m 時，門外要有踏面深 ≥ 0.25 m 的台階 |
| M6 | 樓上窗戶玻璃與窗櫺（95 片 0.76×1.16 玻璃） | 中歐中世紀到近代早期的窗是鉛條鑲小片玻璃（中世紀玻璃片最大約 30×30 cm，[Helten 2018](https://glasmalerei-ev-web.de/res/pdf/2018-Helten-Ornament.pdf)），石或木做的十字窗框叫 Kreuzstockfenster（[Baunetz Wissen](https://www.baunetzwissen.de/fenster-und-tueren/fachwissen/konstruktion-funktion/fensterkreuz-7441064)）；半木造房子的窗比現代小，太大的會被要求換小（[sanier.de](https://www.sanier.de/fachwerk/fenster-im-fachwerk)）；十字木框一般 8～12 cm，另有窗扇框 5～6 cm | 0.9×1.25 窗洞用 5 cm 十字分成 4 格，**每格約 0.38×0.66 m 一整片玻璃**；沒有窗扇框（只有 7 cm 寬、33 cm 深的窗樘框包滿整個洞深），**沒有下框**（玻璃直接坐在石窗台上）；店面窗每格 0.75×1.0 m。圖 `05_shutter_front.jpg`、`18_shopwindow.jpg` | 單片玻璃面積 ×2.8～×11；缺窗扇與下框 | `window()` 151～159 行（`fw = 0.07`、十字櫺 0.05）、`house()` 店面窗 461～472 行（每 0.75 m 一根櫺） | 窗洞內加 2 扇內開窗扇（框 5 cm）＋下框 8 cm；玻璃做成鉛條菱格（法線貼圖或細格線貼圖 `leaded_col`，格子 10～15 cm）；十字框加粗到 8 cm | 中 | 單片玻璃面積 > 0.09 m²（30×30 cm）→ 不合年代（可設成風格開關）；窗洞內沒有 ≥ 5 cm 的下框 → 錯 |
| M7 | 窗台（stone_trim，每扇窗 1 塊） | 窗台要往外**斜**（至少 5°，砌石窗台常見 15°）、伸出牆面 ≥ 38 mm，下面離前緣 5～20 mm 有滴水槽，不然水沿底面流回牆上（[Designing Buildings：Drip groove](https://www.designingbuildings.co.uk/wiki/Drip_groove)、[Green Building Advisor](https://greenbuildingadvisor.com/article/how-to-look-at-a-house-like-a-building-scientist-part-4-water)、[ARH 磚窗台](https://www.arhfoundation.org/brick-sill-detail-guide)） | 完全**水平**、9 cm 厚方塊，伸出 10 cm（木造樓層樑凸出 5 cm，實際伸出樑面 5 cm），**沒有斜度、沒有滴水槽**；窗台下方牆面也沒有任何水痕 | 斜度 0°（應 5～15°）；缺滴水 | `window()` 153 行 `bx(x0 - 0.08, x1 + 0.08, y0 - 0.07, y0 + 0.02, zi, zf + 0.1, sill)` | 窗台頂面外緣比內緣低 1.5～2.5 cm（做成楔形 `prism`），底面離外緣 1.5 cm 挖 1 cm 槽；窗台下牆面加淡淡的垂直水痕（貼花） | 中 | 朝天的「窗台／簷口」零件頂面法線與 +Y 夾角 < 3° → 沒有洩水；外伸 > 3 cm 的零件底面沒有凹槽 → 缺滴水 |
| M8 | 城門（gate_door_L／R，各 2.5×6.0×0.30） | 中世紀大門：兩層橡木板交叉（外層直、內層橫），用鐵釘貫穿固定、鐵帶加強（[iforgeiron 討論引述](https://www.iforgeiron.com/topic/34909-studs-in-medieval-doors/)）；13 世紀 Gannat 雙扇門 2.56×1.83 m、**厚 12 cm**（[V&A](https://collections.vam.ac.uk/item/O128614/pair-of-doors-unknown)）；大門常有一扇可以讓人通過的小門（wicket），鉸鏈帶從鉸鏈側伸出（[Building Conservation](https://www.buildingconservation.com/articles/early-timber-doors/early-timber-doors.htm)、[V&A](https://collections.vam.ac.uk/item/O84679/door-and-doorway-unknown)） | **30 cm 厚單層實心方塊**；16 條鐵帶在兩面**都是跨滿整個門寬**（不像鉸鏈，從哪邊轉看不出來）；**沒有小門**；兩扇在中線剛好相碰、沒有搭接壓條；門底下是 3 m 寬的泥土帶（路面在 x 188.5 斷掉、191.5 才接上），門底離泥地 1 cm。圖 `13_gate_doors.jpg`、`22_gate_bottom.jpg`、`14_gate_knob_close.jpg` | 厚 ×2.5；缺小門、搭接條、門下路面 | `build_gate()` 1112 行 `bx(gx0, gx1, 0, spring, ...)` 厚 0.30；1124～1129 行鐵帶 `zz0..zz1` 跨滿；`street()` 609～619 行 `min(x1, 188.5)` 鋪路只到城牆前，城牆內只放 `ground` | 門厚改 0.12～0.15（外直板＋內橫板兩層，各 6 cm）；鐵帶只在外面、從鉸鏈側（城牆側）伸出 2/3 門寬、尾端尖；一扇門開 0.9×1.9 小門；中線加 8 cm 搭接壓條；城門洞內鋪 cobble（或石板）＋門檻石 | 中 | 門／板零件厚度 > 0.2 m → 不像木板門；「門」下方 0.05 m 內地面材質不是路面類 → 錯 |
| M9 | 森林城門（`fx3d/town.js` `buildGate`，劇情森林中玩家背後） | 城門門片要填滿門洞，上方有拱或過樑壓住，看不穿 | 門片高 **5.0 m**，上方石塊 `BoxGeometry(4.6, 2.2, 2.4)` 中心 y 6.6 → 底在 **5.5 m**：門頂到石塊之間有 **4.4 m 寬 × 0.5 m 高的透空縫**（只有兩端被半圓 torus 遮一點）；拱（torus）在門後 0.35 m、不是門洞的形狀；3 條鐵帶 2.2 m 跨滿、凸出兩面各 3.5 cm、沒有鉸鏈 | 透空縫 0.5 m（依程式數字計算，未在遊戲中截圖確認） | `town.js` 411 行（石塊 y 6.6）、413～414 行（門 5.0 高、鐵帶） | 門高改 5.5（或石塊底降到 5.0）；鐵帶改成從鉸鏈側伸出的鉸鏈帶；拱改成真的包住門頂 | 中 | 兩個「門＋門洞上緣」零件之間垂直縫 > 2 cm 且光線穿得過 → 錯（同 H1 規則） |
| M10 | 麵包店上下截馬廄門（street_0，x −2） | 上下兩截共用同一個門框、同一條鉸鏈軸（鉸鏈都在同側、同一平面） | 下半截在牆內（z＝牆面 −0.22），上半截的鉸鏈在**牆外面**（z＝牆面 +0.05）往外開 165°，上下兩截前後差 **27 cm**；上半截靠在牆外石面上，沒有鉸鏈。圖 `12_bakery_split_door.jpg` | 不在同一個門框平面 | `door()` 184～193 行：下半 `zc - 0.03`（186 行），上半 `Vector((x0, ..., zf + 0.05))`（191 行） | 上半截鉸鏈軸改在下半截同一 z（`zc`），開 90～100°（往屋內）或開 180° 時讓它轉出門洞再貼牆；加 2 組鉸鏈 | 中 | 同一門洞的兩片門板，鉸鏈軸 z 相差 > 3 cm → 錯 |
| M11 | 窗戶玻璃顏色（win，136 片） | 白天的窗玻璃會反射天空、看起來是灰藍到深灰，不是純黑洞 | `win` 底色 Y＝0.006（幾乎純黑），白天自發光 0.05，在近照裡每扇窗都是**黑色方塊**，比門還搶眼（對比 > 10:1）。圖 `05_shutter_front.jpg`、`18_shopwindow.jpg` | 太暗 | 材質表 `build_street.py` 62 行 `defmat('win', None, (0.05, 0.07, 0.09), rough=0.05, metal=0.3, ...)`；場景沒有環境貼圖可以反射 | 底色提到 (0.18, 0.21, 0.24)、metal 0、加一張簡單天空環境貼圖或在材質加 0.15 的天空色自發光 | 中 | 玻璃材質反照率 Y < 0.03 且場景沒有環境貼圖 → 會變黑洞 |
| M12 | 對比（第 4 點：背景要淡、重點要凸顯） | 重點物件對背景建議 ≥ 3:1（WCAG 圖形對比），背景低彩度、亮 | 反照率亮度：鋪面 pave 0.516、石牆 stone 0.501、泥地 ground 0.176、石板路 cobble 0.399；門窗板 shut_* 0.187～0.248、beam 0.139、紅布 0.137、白布 0.613。**門窗對路面只有 1.5～2.4:1、對石牆 1.85～2.3:1；白條紋布對牆／鋪面只有 1.2:1**（白條紋在白牆前幾乎消失）；泥地 ground 跟門窗幾乎一樣暗（1.05～1.3:1） | 對比不足 | 材質表 19～31 行地面與牆的色調（pave 0.96/0.92/0.85、stone 0.97/0.91/0.81）跟木作差太少；泥地 `ground` (0.8, 0.76, 0.62) 偏暗 | 地面（cobble、pave、ground）亮度往上提 15～25%、飽和度降 30%；門窗板色調飽和度提高（綠、藍、紅窗板），或在門周圍做較深的門框形成 3:1；白條紋布改米白＋深色外框 | 中 | 計算每個重點材質與其 1 m 內背景材質的反照率對比，< 3:1 報警 |
| L1 | 招牌板與吊掛（21 個） | 招牌：鍛鐵框＋上漆木板，用鐵環、S 鉤或短鏈掛在鐵臂上，可以擺動；鐵臂 2～3 cm 圓／方鐵，常有捲花 | 招牌是**一塊 5 cm 厚 darkwood 方塊**（沒有框、沒有板縫），用 2 根 2.4 cm 方鐵棒直接「焊」在鐵臂下；鐵臂 5 cm 方鐵（偏粗）、沒有捲花；固定板 18×77 cm。圖 `09_sign_from_below.jpg` | 吊法、框、粗細 | `sign()` 208～218 行 | 招牌板拆 2～3 片 + 2 cm 鐵框；吊件改 2 個鐵環（torus）＋S 鉤；鐵臂改 3 cm 並在斜撐與橫臂之間加 1～2 個捲花 | 低 | 「吊掛物」與支架之間只有方棒相連、沒有環／鏈 → 提示 |
| L2 | 咖啡館招牌（cup 圖案，x 50.025） | — | 杯子上方 2 根「蒸氣」細條離杯口 **1.5 cm 懸空** | 懸空（是設計上的蒸氣，但規則說要標明） | `_sym_cup()` 312～319 行最後兩行 `beam((x, 0.08, 0), ...)` | 蒸氣條下端接到杯口（y 0.04），或改用貼在招牌板上的浮雕 | 低 | 懸空規則；圖案零件允許的特殊設計要在程式註解標「刻意懸空」 |
| L3 | 工藝品店折疊門板（6 片 0.6×2.7×0.05，shut_blue） | 折疊門片之間有 2～3 個鉸鏈，上方有吊軌或下方有地軌 | 3 片用 18° 曲折連成 Z 字，片與片只靠角落重疊，**沒有鉸鏈、沒有軌道**；2/6 片邊緣碎板 < 7 cm。圖 `16_crafter_fold_panels.jpg` | 缺鉸鏈與軌道 | `build_crafter()` 823～832 行 `beam(p, q, 0.05, 2.7, 'shut_blue', ...)` | 每個轉折加 3 個小鉸鏈；門楣下加 4 cm 吊軌 | 低 | 同 H2③ |
| L4 | 木頭轉角貼圖連續性（門、招牌、城門、折疊門） | 實木板的側面是同一片板的邊材，木紋方向連續 | 量了 4,500 條轉角邊：**木紋方向（V）沿直立邊都連續**，但跨邊的位置（U）幾乎全部跳動（門板 790/794 條、城門 1,438/1,554 條）；因為側面只有 4～6 cm 寬，近看看不太出來 | 小 | `lib.py` `_uv()` 355～366 行每個面各自平面投影＋fix_wood 每零件隨機位移 | H4 拆板後每片板各自做「盒狀展開」UV（側面 u 接續正面 u） | 低 | 轉角兩側 UV 差（沿邊方向）> 2 cm → 記錄；木紋方向夾角 > 30° → 錯 |
| L5 | 木板貼圖左右平鋪接縫 | 可平鋪貼圖左右邊緣應連續 | `plank_col.jpg` 左右邊緣欄平均差 28.7（一般相鄰欄 17.8，×1.6）→ 每 1.6 m 有一條稍明顯的直縫（剛好落在板縫上，影響小） | 小 | 貼圖本身（`prep_tex.py` 只縮圖不處理平鋪） | 換貼圖時一併做平鋪修正（offset 半張＋修補） | 低 | 貼圖邊緣差 > 1.3 × 平均相鄰差 → 不可平鋪 |
| L6 | 風化與髒污 | 門下 30 cm 濺水變深、門把周圍手摸變亮、窗台下有水痕、鐵件下有鏽痕、木板邊角磨圓 | 整面同一張貼圖、同一色調；邊角全是 90° 銳角，沒有倒角 | 缺 | `lib.py` 只有一層材質，沒有頂點色或第二套 UV 做髒污遮罩 | glb 加頂點色（COLOR_0）：門板下 0.3 m 乘 0.8、門把周圍 0.15 m 乘 1.1、鐵件下方 0.2 m 帶鏽色；門板與窗板四周加 5 mm 倒角 | 低 | 木作零件所有邊都是 90° 且沒有倒角 → 提示；門板底部 0.3 m 顏色跟中段一樣 → 提示 |
| L7 | 程式替代屋（`town.js` `house()`，glb 沒載到時才看得到；開始畫面同） | 門窗在牆上的洞裡 | 門是 1.0×2.0×0.1 板**貼在牆外**凸出 9 cm、沒有門洞與框；窗是 0.9×0.8 黑色方塊貼牆面 | 像貼紙 | `town.js` 93～95 行 | 備援用，優先級最低；至少把門往牆內推、加一圈框 | 低 | — |
| L8 | 遮雨棚布面 | 帆布繃在框上，中間會微微下垂或隨風起伏 | 完全平面（偏差 0） | 太硬 | `awning()` 400 行一條布一個平面四邊形 | 每條中間加一排頂點往下 1～2 cm | 低 | 薄布零件頂點全在一個平面上 → 提示 |

## 2. 依嚴重度統計

| 嚴重度 | 數量 | 編號 |
|---|---|---|
| 高 | 6 | H1 門縫透光、H2 窗板 0 厚度＋斜開無鉸鏈、H3 地板貼圖造成門上假橫縫、H4 整塊假裝多片板＋碎板、H5 花箱掛在窗台底下無托架＋端面年輪、H6 城門門環懸空 2 cm |
| 中 | 12 | M1 招牌太低、M2 遮雨棚太低＋缺構件、M3 橫擋錯面／無鉸鏈門閂、M4 把手高度沒算地板、M5 木屋門口台階太窄、M6 玻璃片太大／缺窗扇、M7 窗台不洩水、M8 城門太厚／缺小門／門下沒鋪路、M9 森林城門門頂透空縫、M10 上下截門不同平面、M11 玻璃黑洞、M12 對比不足 |
| 低 | 8 | L1～L8 |

## 3. 完整差距清單（依類別）

每列：真實參考（數字、來源）→ 現在 → 差距。「依知識」＝沒有在本次搜尋開啟網頁核對的常識數字。

### 3.1 門（店門 24 扇＋木屋門＋鐵匠鋪門）

| 項目 | 真實 | 現在 | 差距 |
|---|---|---|---|
| 門洞尺寸 | 中世紀店門 0.9～1.1 × 1.9～2.1 m（WOOD_AUDIT 第 3 節用的 Neufert／IRC） | 洞 1.15 × 2.35、門板 1.11 × 2.18 | 寬略大、高 +5～10%（通過） |
| 門板厚 | 現成直板門 40 mm（[Travis Perkins](https://www.travisperkins.co.uk/external-softwood-doors/redwood-ledged-braced-door-2032-x-813-x-40mm/p/360567)）；板 22 mm＋橫擋（[Venables](https://www.specifiedby.com/venables-oak/ledged-and-braced-oak-doors)） | 6 cm 單塊＋前面 2 cm 橫擋 | 稍厚，可接受 |
| 板寬／片數 | 依門寬平均分，常見 4～6 片（每片 12～18 cm）（[Make:](https://makezine.com/projects/how-to-make-a-rustic-ledged-braced-door)） | 貼圖每片 28.3 cm、約 3.9 片、邊緣碎板 | H4 |
| 板長 | 整根通長 | 貼圖有交錯短接頭＋1.6 m 接縫 | H3 |
| 板縫 | V 槽或 bead，3～5 mm | 只有貼圖 | H4 |
| 橫擋＋斜撐 | 背面 2～3 根橫擋＋Z 形斜撐 | 正面 2 根橫擋、沒有斜撐 | M3 |
| 鉸鏈 | 2～3 條鍛鐵長鉸鏈（[Building Conservation](https://www.buildingconservation.com/articles/early-timber-doors/early-timber-doors.htm)） | 0 | M3 |
| 門閂／鎖／門環 | 拇指門閂或門環＋鎖孔 | 一顆 6 邊形門把 | M3 |
| 門框（門樘） | 洞內框 6～8 cm 寬＋門擋條 | 沒有；外面只貼一圈石或木飾框 | H1 |
| 門縫 | 2～3 mm（依知識） | 側邊 20 mm 透光 | H1 |
| 門檻 | 石門檻高出地面 2～5 cm、門板下緣離門檻 5～10 mm | 門檻石 0.17（露出人行道 5 cm），門板直接坐在上面（0 mm） | 通過（0 間隙可接受） |
| 把手高 | 離室內地板 0.86～1.22 m（ADA 404.2.7，依知識） | 一般店 0.90；木屋／花店 0.69～0.70 | M4 |
| 開門方向 | 歐洲店門多半往內開 | 開著的門（75°）往內開 | 通過 |
| 上下截門 | 上下共用框與鉸鏈軸 | 前後差 27 cm | M10 |
| 風化 | 門下濺水、門把周圍磨亮 | 無 | L6 |

### 3.2 窗（樓上窗 95＋一樓小窗＋店面窗 18＋木屋真窗洞）

| 項目 | 真實 | 現在 | 差距 |
|---|---|---|---|
| 窗洞尺寸 | 半木造窗偏小，太大的修復時要改小（[sanier.de](https://www.sanier.de/fachwerk/fenster-im-fachwerk)）；常見 0.6～0.9 × 0.9～1.2 m（依知識） | 0.9 × 1.25 | 上限，可接受 |
| 窗型 | 十字木框 Kreuzstockfenster（[Baunetz](https://www.baunetzwissen.de/fenster-und-tueren/fachwissen/konstruktion-funktion/fensterkreuz-7441064)），橫框約在 2/3 高 | 十字框，橫框在 58% 高 | 通過（橫框可提高到 62～66%） |
| 十字框粗細 | 8～12 cm（依知識） | 5 cm | 偏細 |
| 窗扇 | 2～4 扇內開窗扇，框 5～6 cm | 沒有 | M6 |
| 玻璃 | 鉛條小片（≤ 30×30 cm，[Helten](https://glasmalerei-ev-web.de/res/pdf/2018-Helten-Ornament.pdf)）或圓片 Butzenscheiben | 4 大片（0.38×0.66） | M6 |
| 玻璃位置 | 在窗扇裡，離外牆面 5～10 cm | 離牆面 15～17 cm | 可接受 |
| 窗樘框 | 6～8 cm 寬、深約 8～12 cm，洞內其餘是牆面抹灰 | 7 cm 寬但 33 cm 深，包滿整個洞 | 框太深（像木盒子） |
| 下框 | 有（窗扇下框較寬，8～10 cm） | 沒有，玻璃坐在石窗台上 | M6 |
| 窗台斜度 | ≥ 5°（1:12）、石窗台常見 15°（[ARH](https://www.arhfoundation.org/brick-sill-detail-guide)） | 0° | M7 |
| 窗台外伸 | ≥ 38 mm（[GBA](https://greenbuildingadvisor.com/article/how-to-look-at-a-house-like-a-building-scientist-part-4-water)） | 伸出牆面 10 cm | 通過 |
| 滴水槽 | 底面離前緣 5～20 mm（[Designing Buildings](https://www.designingbuildings.co.uk/wiki/Drip_groove)） | 無 | M7 |
| 窗台兩端 | 石窗台兩端埋進牆 5～10 cm（依知識） | 兩端各伸出洞口 8 cm、貼在牆面上 | 可接受 |
| 店面窗 | 中世紀店面是木窗板白天放下當攤台（依知識）；大片玻璃櫥窗是 19 世紀以後 | 2.8 m 寬大玻璃櫥窗、每格 0.75×1.0 | 年代不符（屬風格選擇，可問使用者） |
| 玻璃顏色 | 反射天空 | 純黑 | M11 |
| 窗框與木樑關係 | 半木造窗是開在兩根柱之間、上下有窗台橫樑與過樑 | `timber()` 有在洞口兩側加柱、窗下 X 撐 | 通過 |

### 3.3 窗板（220 片）

| 項目 | 真實 | 現在 | 差距 |
|---|---|---|---|
| 厚度 | 2.5～4 cm（依知識；WOOD_AUDIT 用 2～5 cm） | 參數 4 cm，但側面沒輸出＝看起來 0 | H2 |
| 構造 | 3 片直板＋2 橫擋（＋斜撐），或框＋百葉 | 單塊 | H2、H4 |
| 寬度 | 每片＝半個窗洞＋2～3 cm 搭接 | 0.45（剛好一半，沒有搭接） | 關起來會留縫 |
| 鉸鏈 | 36～60 吋高 3 個、36 吋以下 2 個（[Hinge Outlet](https://www.hingeoutlet.com/collections/shutter-exterior-home-hardware?page=1)），strap＋pintle | 0 | H2 |
| 開啟角度 | 貼牆 180°，用 shutter dog 扣住（[John Wright](https://cdn.shopify.com/s/files/1/1082/8880/files/General_Shutter_Hardware_Installation_Details.pdf)） | 140～168° 斜著、外緣離牆 9～29 cm | H2 |
| 擋片 shutter dog | 每片 1 個，在下鉸鏈高度 | 0 | H2 |
| 顏色 | 上漆，邊角與下緣漆面剝落 | 整片均勻上色（plank 貼圖乘色） | L6 |

### 3.4 花箱（61 個）

| 項目 | 真實 | 現在 | 差距 |
|---|---|---|---|
| 位置 | 坐在窗台上，或窗台下用托架撐 | 黏在窗台石底面下 | H5 |
| 托架 | 2 個（60 吋以上 3 個）（[This Old House](https://www.thisoldhouse.com/windows/how-to-install-and-plant-planter-boxes)） | 0 | H5 |
| 深度 | ≥ 8 吋＝20 cm（同上） | 24 cm | 通過 |
| 箱板 | 約 2 cm 板釘成空箱 | 實心方塊、端面整根年輪 | H5 |
| 貼牆 | 背板貼牆、用結構螺絲固定（[Walpole](https://shop.walpoleoutdoors.com/blog/how-to-install-window-boxes/)） | 背面離牆 6 cm | H5 |
| 排水 | 底板排水孔、底部墊高約 2 cm（This Old House） | 無；下面牆上也沒有水痕 | L6 |

### 3.5 遮雨棚（9 家）

| 項目 | 真實 | 現在 | 差距 |
|---|---|---|---|
| 最低淨高 | ≥ 2.13 m（[Seattle](https://www.seattle.gov/documents/Departments/SDCI/Codes/SeattleBuildingCode/2018SBCChapter32.pdf)）～2.44 m（[DC](https://planning.dc.gov/sites/default/files/dc/sites/op/page_content/attachments/Guidelines%20for%20Overhead%20Building%20Projections.pdf)） | 2.08（離人行道） | M2 |
| 出挑 | 常見 0.9～1.5 m（依知識），不超過人行道寬減 0.6 m | 1.30 m（人行道只有 0.9 m 寬，伸到路面上 0.4 m） | 偏長 |
| 坡度 | 常見 15～30°（依知識） | 21° | 通過 |
| 布厚 | 帆布 0.5～1 mm | 3 cm 硬板 | M2 |
| 骨架 | 牆上壓條＋前橫桿＋側臂／椽 | 只有 2 根斜撐 | M2 |
| 垂邊 | 15～25 cm、常做波浪邊（依知識） | 25 cm 直邊 | 通過 |
| 條紋 | 條寬依布款（未找到權威數字） | 36 cm | 未判定 |
| 下垂 | 有 | 無 | L8 |
| 對比 | 白條紋 vs 白牆 1.2:1 | — | M12 |

### 3.6 招牌（21 個）

| 項目 | 真實 | 現在 | 差距 |
|---|---|---|---|
| 淨高 | 2.4～2.6 m（[Woolwich](https://www.woolwich.ca/media/lmvncf3n/by-laws-sign-by-law-section-15.pdf)、[N. Yorks](https://northyorks.gov.uk/licensing-and-registration/road-licences/licences-objects-over-road)） | 2.01 m | M1 |
| 外伸 | 不超過人行道（依各地規定） | 1.09 m（超出人行道） | M1 |
| 鐵臂 | 2～3 cm 鍛鐵＋捲花 | 5 cm 方鐵、無捲花 | L1 |
| 吊法 | 鐵環／S 鉤／短鏈 | 2 根方棒焊死 | L1 |
| 招牌板 | 木板拼＋鐵框，或鐵片剪影 | 5 cm 單塊 | L1、H4 |
| 位置 | 門旁、鐵臂固定在牆或樑上 | 9/21 個鐵臂穿進出挑樓板樑 | M1 |

### 3.7 城門（街尾 gate_door_L/R、森林 buildGate）

| 項目 | 真實 | 現在 | 差距 |
|---|---|---|---|
| 厚度 | 12 cm（[V&A Gannat 門](https://collections.vam.ac.uk/item/O128614/pair-of-doors-unknown)） | 街尾 30 cm、森林 25 cm | M8 |
| 構造 | 兩層板交叉＋鐵釘貫穿（[iforgeiron](https://www.iforgeiron.com/topic/34909-studs-in-medieval-doors/)） | 單塊 | M8、H4 |
| 鉸鏈 | 鍛鐵長鉸鏈，從鉸鏈側伸出（[Building Conservation](https://www.buildingconservation.com/articles/early-timber-doors/early-timber-doors.htm)） | 跨滿門寬的鐵帶，兩面都有 | M8 |
| 小門 | 常有 wicket（同上、[V&A](https://collections.vam.ac.uk/item/O84679/door-and-doorway-unknown)） | 無 | M8 |
| 門環 | 貼門面 | 懸空 2 cm、8 邊形 | H6 |
| 門下 | 門檻石＋跟路面同材質 | 泥土帶 | M8 |
| 門頂 | 填滿門洞 | 森林城門有 0.5 m 透空縫 | M9 |

## 4. 給工具的通用規則

可以寫進一個通用的 `scene_lint.py`（讀 glb，純 numpy），每條規則都有門檻，報表輸出「零件、數字、建議修法」：

| 編號 | 規則 | 門檻 | 怎麼量 | 自動修法 |
|---|---|---|---|---|
| R1 懸空 | 零件到其他零件最短距離 > 5 mm 且沒有互相插入 | 5 mm；iron／gilt 小零件 2 mm | 第 0 節方法（點到三角形距離＋邊穿三角形） | 沿最近方向平移到接觸（< 5 cm 才自動，> 5 cm 報人工） |
| R2 掛在底下 | 零件只有「頂面」接觸，而接觸的支撐物在它上方 | 接觸面法線朝 +Y 的比例 < 10% | 接觸點的相對位置 | 報人工：加托架或移到支撐物上方 |
| R3 背面離牆 | 掛牆物件（花箱、招牌固定板、窗板）背面離牆面 | > 5 mm | 沿牆法線最短距離 | 平移貼牆 |
| R4 只有兩個面的板 | 零件三角形法線只有 ±n 兩種（側面全跳過） | — | 法線聚類 | 補側面（hexa 不用 skip） |
| R5 透光縫 | 門、窗板、城門與門洞之間的縫 | > 5 mm，且往法線打光線 1 m 內沒打到 | 光線測試 | 放大門板到縫 3 mm，或加門框＋門擋 |
| R6 整塊假裝多片 | 用「板材」貼圖、寬 > 0.3 m 的單片木作只有 1 個零件 | 0.3 m | 零件數 | 換成 `plank_panel()` 拆板 |
| R7 碎板 | 正面邊緣到最近板縫 < 0.25 × 板寬 | 0.25 | 第 0 節板縫表 | 平移 u 讓邊緣對齊板縫 |
| R8 假橫縫 | 單片木作正面 V 範圍跨過整數（貼圖上下接縫） | 跨 ≥ 1 次 | UV | v 起點對齊零件下緣，tile ≥ 零件長 |
| R9 貼圖不可平鋪 | 貼圖上下或左右邊緣差 > 1.3 × 平均相鄰差 | 1.3 | 讀貼圖 | 報人工換貼圖 |
| R10 UV 拉伸 | 面積比 > 2 或 < 0.5；奇異值比 > 1.5 | — | 第 0 節 | 重新平面投影 |
| R11 木紋方向 | 沿零件長軸，夾角 > 30° | 30° | 沿用 `fix_wood.py audit` | `fix_wood.py fix` |
| R12 端面材質 | 年輪只給「實心長條」；容器類（箱、花箱、桶）端面不給 | 零件體積 / 外框體積 > 0.8 才算實心（目前花箱是實心方塊，要先拆成空箱） | — | 改回 plank |
| R13 淨高 | 伸出牆 > 0.3 m 的物件最低點離下方地面 | < 2.4 m（遮雨棚可 2.13 m） | 往下打光線到地面材質 | 整個零件群往上移 |
| R14 把手高 | 把手中心 − 門內地板 | 0.86～1.22 m | 找門板上的 iron 小零件與門後地板 | 移到 floor + 0.95 |
| R15 鉸鏈存在 | 門、窗板、城門、折疊門：鉸鏈側 0.1 m 內沒有 iron 零件 | 0 個 → 錯 | 鉸鏈側＝門板最靠近牆／洞邊的那條邊 | 程式放 `strap_hinge()` |
| R16 窗板角度 | 打開的窗板與牆面夾角 | 10°～170° 之間 → 錯 | 法線 | 轉到 178° |
| R17 窗台洩水 | 窗台／簷口頂面與水平夾角 | < 3° → 錯 | 法線 | 頂面外緣降 2 cm |
| R18 滴水槽 | 外伸 > 3 cm 的零件底面沒有凹槽 | — | 底面頂點數 = 4 → 沒槽 | 加槽 |
| R19 單片玻璃 | 面積 > 0.09 m²（可設年代開關） | 0.09 | 玻璃零件被窗櫺切出的格 | 換鉛條法線貼圖 |
| R20 低多邊形圓柱 | 半徑 > 3 cm 的圓柱、邊數 < 10 | — | 零件頂點環 | n 改 12 |
| R21 門下地面 | 門／城門下方 5 cm 內的地面材質不是路面或門檻 | — | 往下打光線 | 鋪路 |
| R22 對比 | 重點材質與 1 m 內背景材質反照率對比 | < 3:1 | 貼圖平均 × baseColorFactor | 地面材質亮度 +15～25%、飽和 −30% |
| R23 薄布 | 布料零件厚度 > 1 cm 或頂點全共平面 | — | 外框、平面偏差 | 改 5 mm、加下垂 |
| R24 同框兩門 | 同一門洞兩片門板的鉸鏈軸 z 差 | > 3 cm | — | 對齊 |
| R25 透空縫（門頂） | 門頂與上方構件之間垂直縫 | > 2 cm 且光線穿得過 | 光線 | 加高門或降低上方構件 |

**給 `build_street.py`／`lib.py` 的根本修法（比事後修 glb 好）**：
1. `lib.py` 加 `plank_panel(origin, w, h, t, boards, gap=0.004, chamfer=0.003)`：自動拆板、每片 UV 從 0 開始、u 比例讓板寬＝貼圖一片寬；門、窗板、招牌、城門、折疊門、花箱都用它。
2. `lib.py` 加 `strap_hinge()`、`pintle()`、`shutter_dog()`、`ring_pull()`、`bracket_L()`，門窗產生器預設放上去。
3. `door()`、`window()` 多 `floor_y` 參數；高度相關常數（門檻、把手、橫擋、招牌、遮雨棚）全部用「地板＋偏移」算。
4. `hexa()` 的 `skip` 只能用在「貼著別的零件」的面；加一個斷言：被跳過的面 2 mm 內必須有別的面擋住，否則報錯（直接擋掉 H2 這類問題）。
5. 每次 build 完自動跑 R1～R25，報告跟 `check_street.py` 放在一起。

## 5. 證據圖（`doors_img/`）

| 檔名 | 看什麼 |
|---|---|
| `sheet_all.jpg` | 全部近照縮圖總表 |
| `01_door_tailor_front.jpg` | 裁縫店門：正面橫擋、貼圖短板接頭、無鉸鏈 |
| `02_door_tailor_slit_oblique.jpg` | 門邊斜看 |
| `03_door_tavern_front.jpg` | 酒館開著的門（往內開、看得到室內） |
| `04_shutter_side_glancing.jpg`、`05_shutter_front.jpg` | 窗板斜開、沒有鉸鏈、玻璃黑洞 |
| `06_flowerbox_side.jpg`、`20_flowerbox_backgap.jpg` | 花箱掛在窗台下、端面整根年輪 |
| `07_window_close.jpg` | 老闆探頭窗：深 33 cm 的窗樘框 |
| `08_sign_bakery_side.jpg`、`09_sign_from_below.jpg` | 招牌高度、吊法 |
| `10_awning_bakery_below.jpg`、`11_awning_side.jpg` | 遮雨棚 3 cm 硬板、斜撐 |
| `12_bakery_split_door.jpg` | 上下截門不在同一平面 |
| `13_gate_doors.jpg`、`14_gate_knob_close.jpg`、`22_gate_bottom.jpg` | 城門：鐵帶跨滿、門環懸空、門下泥土帶、貼圖橫接頭 |
| `15_cottage_door_window.jpg` | 木屋門、窗板、花箱 |
| `16_crafter_fold_panels.jpg` | 折疊門板沒有鉸鏈 |
| `17_street_overview.jpg` | 街景對比 |
| `18_shopwindow.jpg` | 店面大玻璃 |
| `21_door_slit_zoom.jpg` | 門板側縫 |
| `23_door_texture_seam.jpg` | 門上的假橫縫與碎板 |

## 6. 來源

- 直板門：[Make: rustic ledged braced door](https://makezine.com/projects/how-to-make-a-rustic-ledged-braced-door)、[Travis Perkins 40 mm 門](https://www.travisperkins.co.uk/external-softwood-doors/redwood-ledged-braced-door-2032-x-813-x-40mm/p/360567)、[Venables Oak](https://www.specifiedby.com/venables-oak/ledged-and-braced-oak-doors)、[B&Q](https://www.diy.com/departments/ledged-braced-wood-external-door-h-1981mm-w-762mm/3663602791003_BQ.prd)
- 早期木門、鉸鏈、小門：[Building Conservation：Early Timber Doors](https://www.buildingconservation.com/articles/early-timber-doors/early-timber-doors.htm)、[V&A Gannat 雙扇門](https://collections.vam.ac.uk/item/O128614/pair-of-doors-unknown)、[V&A 門與門框](https://collections.vam.ac.uk/item/O84679/door-and-doorway-unknown)、[iforgeiron 中世紀門釘](https://www.iforgeiron.com/topic/34909-studs-in-medieval-doors/)
- 窗板五金：[John Wright 安裝說明 PDF](https://cdn.shopify.com/s/files/1/1082/8880/files/General_Shutter_Hardware_Installation_Details.pdf)、[Hinge Outlet](https://www.hingeoutlet.com/collections/shutter-exterior-home-hardware?page=1)
- 花箱：[This Old House](https://www.thisoldhouse.com/windows/how-to-install-and-plant-planter-boxes)、[Walpole Outdoors](https://shop.walpoleoutdoors.com/blog/how-to-install-window-boxes/)
- 窗台：[Designing Buildings：Drip groove](https://www.designingbuildings.co.uk/wiki/Drip_groove)、[Green Building Advisor](https://greenbuildingadvisor.com/article/how-to-look-at-a-house-like-a-building-scientist-part-4-water)、[ARH 磚窗台](https://www.arhfoundation.org/brick-sill-detail-guide)
- 窗型與玻璃：[Baunetz Wissen：Fensterkreuz](https://www.baunetzwissen.de/fenster-und-tueren/fachwissen/konstruktion-funktion/fensterkreuz-7441064)、[Helten 2018（中世紀玻璃片大小）](https://glasmalerei-ev-web.de/res/pdf/2018-Helten-Ornament.pdf)、[sanier.de 半木造的窗](https://www.sanier.de/fachwerk/fenster-im-fachwerk)
- 招牌淨高：[Woolwich 招牌條例](https://www.woolwich.ca/media/lmvncf3n/by-laws-sign-by-law-section-15.pdf)、[North Yorkshire](https://northyorks.gov.uk/licensing-and-registration/road-licences/licences-objects-over-road)、[Surrey](https://www.surreycc.gov.uk/land-planning-and-development/healthy-streets/requirements-and-guidance/section?id=9.5)
- 遮雨棚淨高：[Seattle 建築規範第 32 章](https://www.seattle.gov/documents/Departments/SDCI/Codes/SeattleBuildingCode/2018SBCChapter32.pdf)、[DC 建築外凸物指引](https://planning.dc.gov/sites/default/files/dc/sites/op/page_content/attachments/Guidelines%20for%20Overhead%20Building%20Projections.pdf)
- 依知識（本次未開網頁核對）：門縫 2～3 mm、ADA 2010 標準 404.2.7 把手 34～48 吋、IRC R311.7.5.2 踏面 10 吋、遮雨棚出挑與坡度常見值、窗板厚度。
