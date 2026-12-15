# 刪掉看不到的面 V0.3.13（CULL_HIDDEN_V0313）

2026-12-15。使用者：「去壓縮掉看不到的面 例如房子的背面不需要有之類的（所有畫質都要」＋「不要吵我」→ 一路做完、數字合格就好。
工具：`assets/models/src_scene/cull_hidden.py`（可重跑）；取樣點：`assets/models/src_scene/cull_views.json`；測試：`tests/cull-shot.js`、`tests/cull-diff.py`。

## 1. 範圍

- 遊戲裡的場景 glb 只有商店街 `street/street`（`lods.json`；`town.js` 用 `lod.js getGlb('street/street')` 載，開場 `title.js` 借用同一份）。四級：低 `street_ac_l.glb`、中 `street_ac_m.glb`、高 `street.glb`、極高 `street_u.glb`，全部做。
- 森林（`forest2.js`）、城門（`town.js buildGate`）、劇情悲劇／鏡子場景（x 200、240）都是程式產生的幾何，沒有 glb → 不在範圍（沒有可刪的檔）。
- `street_l.glb`／`street_m.glb`：只在 `lod.js` 壞掉時的舊備援（`index.html streetUrl`），不在 `lods.json`，沒動。
- 人物、怪物不做（使用者指定）。街上會動的零件（`step_broken`、`log_L`、`log_R`）、共用網格（`tree_*`，19 個節點共用一個網格）不刪。

## 2. 鏡頭到得了的地方（取樣點，`cull_views.json`，共 3,171 點）

從程式讀出來的（三個 js 的出處都寫在 `cull_hidden.py make_views()` 註解）：

| 來源 | 程式 | 位置 | 取樣 |
|---|---|---|---|
| 劇情第一人稱 | `town.js spots`、`index.html stView`（鎖住 x,z，可自由轉頭；眼高 `VR_EYE` 1.58） | bakery (0,0)、plaza (40,0.5)、shop (80,−0.6)、lane (113.5,0.4)、window (160.2,−1)、corner (154.5,3.5)、tragedy (200,−59.4)、mirror (240,−60) | 每站 水平 ±1.5 m（每 0.75）× 高 0.9／1.4／1.8／2.2 ＝100 點；第二批 高 1.2／1.58／2.0 ＝75 點 |
| VR／AR 頭部 | WebXR（`index.html` immersive-ar／vr），站位鎖住、頭可以動 | 上面每站 ±1.5 m、0.9～2.2 m（蹲下到踮腳） | 含在上面 |
| 開場動畫 | `title.js camTick`：主角 x 44→7.5、鏡頭在後方 4.3（直式 6.4）m、z＝主角 z+1.9±0.5、高 1.75（直式 2.1）；走進麵包店時鏡頭 (3.6,1.75,3.4／4.6) | x 0～41、z 1.4～4.8 | 每 0.75 m × z 4 種 × 高 1.4／1.9／2.4 ＝660 點；第二批精確路徑 每 0.5 m × z 5 種 × 高 1.75／2.1 ＋走進店鏡頭 |
| 尾聲第三人稱 | `index.html stEpi` | (161.5,1.9,1.5)、(153.2,1.8,4.6) | ±1.5 m 盒子 225 點；第二批 ±0.375 m |
| 測試鏡頭 | `tests/anime-c-shot.js CAM／PERF_CAMS` | (−3.2,1.6,1.0) 等 | 125 點 |

每個取樣點看全方位（立方體六面各 90°）→ 不管往哪轉頭都算到；不用遊戲的視角限制（保守）。遠平面 500 m（遊戲 140 m）。

## 3. 方法

1. **可見性（`vis`，Blender MCP 4.3.2 的 `gpu` 離屏渲染）**：每個三角形一個 24 bit ID 顏色（`FLAT_COLOR`），從每個取樣點畫立方體六面（深度測試；單面材質照遊戲做背面剔除，負縮放節點反轉繞序），讀回畫面上出現的 ID＝看得到。
   每面 3072×3072（0.029°/像素，約遊戲 62° 視角 720p 一個像素的 1/3）。一點約 0.37 秒（讀回 6×37 MB），一個檔 3,171 點約 20 分鐘；用 `bpy.app.timers` 排隊在背景跑、每 60 點存一次 `.vis.npz`（可中斷續跑）。
   - 不擋視線、也一律保留：`alphaMode` 不是 OPAQUE（foliage、hedge 卡片）、`win`／`water`／`potion`／`lamp_glow`／`warm_glow`（玻璃、水、發光）。這些不畫進 ID 圖 → 後面的東西算看得到（保守）。
   - 最初照建議用 mathutils BVH 逐三角形打射線：25 萬面 × 5 個取樣點 × 數百個取樣點 ≈ 數億條射線，Python 呼叫一條就要幾 µs → 一個檔要好幾小時；改成 ID 緩衝區，一個檔 20 分鐘、取樣點密度高好幾倍。
2. **保留規則（`apply`）**：看得到 ∪ 「可能被像素漏抓」的鄰居 ∪ 執行期會用到的面：
   - 鄰居：看得到的三角形的 1 圈鄰居（同節點、焊接 0.1 mm 共點）裡，從最近取樣點看最窄的高或最長邊張角 < 3 像素的（細長、很小的面）。
   - 執行期射線（`town.js`）：彩旗掛點 `makeBunting`（x −10～182 每 8 m、9 個左右偏移、±z 各 7 m 的射線）、音樂盒落點（158.4, 1→−1, −5.5）打到的**所有**三角形（不只第一個 → 刪面後第一個命中一定不變）；高／極高另外保護街道雜草落點帶（`streetWeeds`：地面材質在牆腳、路緣帶上的面）和整個 `curb`（外框決定路緣位置）。
3. **懸空保護**：刪完用 `float_fix.analyse`（跟 `float_fix.py check` 同一套）找懸空群；跟刪之前比，新出現的懸空群 → 把「跟懸空群距離 ≤ 6 mm 的被刪三角形」還原（物件底下被蓋住的地面＝原本的接觸面），還不行就把外框碰到的零件整個還原；重複到跟刪之前一樣。
4. **寫回**：只改索引（刪三角形），沒用到的頂點拿掉（每個屬性照原格式逐列 gather，量化 int16／int8、stride 4 對齊照舊），primitive 刪光就拿掉；節點、材質、名稱都不動（`town.js` 的 `plaster_\w+` 淡化、`win`／`lamp_glow` 找材質照常）。

## 4. 陰影

- 高／極高：`town.js` 的太陽 `DirectionalLight` 沒開 `castShadow`；street glb 的網格只設 `receiveShadow = true`（town.js 418 行）；技能點光源（`index.html SHADOW`）只畫 `castShadow` 的物件（怪物 `monShadow`、人物 `chars.js`）。→ 街道本來就不投影，刪面不可能漏光。森林 `forest2.js` 的陰影只用自己的物件（`castAll`），不含街道。
- 低／中（動漫 C）：影子烘在頂點色（`make_anime_c.py` 硬邊陰影旗標），刪面不改其他面的頂點色。
- 所以沒有做「只投影的擋光面」。

## 5. 前後數字

（下面數字最後填）

## 6. 坑

| # | 做法 | 結果 | 改法 |
|---|---|---|---|
| 1 | 鄰居補「看得到的三角形的 1 圈鄰居」全部 | 低面數方塊的背面跟側面共點 → 4.9 萬面補回來，只刪得掉 15.6% | 只補「可能被像素漏抓」的小／細長三角形 → 鄰居補 7 千 |
| 2 | 刪完直接寫檔 | 懸空群 0 → 239：物件（街燈底座、桌子、門框）底下被蓋住的地面三角形刪掉後，`float_fix` 量不到接觸（≤ 5 mm）。畫面上看不出來，但違反「不懸空」規則（檢查是代理指標） | 懸空保護：局部還原接觸面（距離 ≤ 6 mm 的被刪三角形），還不行整個零件還原；3～4 輪歸 0 |
| 3 | 可見性解析度 1536／面 | 截圖差異 0.037%；提高到 3072 只降到 0.0355%（差的不是解析度） | 留 3072（多抓 4%）；差異原因見坑 5 |
| 4 | 取樣高度 0.9／1.4／1.8／2.2 | 窗邊站位（眼高 1.58）有一條約 1 像素高的細條，在 1.4、1.8 兩個高度都看不到 | 第二批取樣點補遊戲的精確鏡頭高度（1.58、開場 1.75／2.1 的確切路徑）；編號排在最後（`zz_exact`），前面算過的不用重算 |
| 5 | 剩下的截圖差異 | 查 ID：差異像素多半是**兩邊都有的面**，改前多出來的是深度精度不足透出來的埋地牆腳／木板縫的側面（深度打架、MSAA 子取樣閃點），刪掉後反而乾淨；真正被刪又看得到的三角形每張只有幾個、各 1～2 像素 | 接受；數字見 5 節 |
| 6 | `write()` 直接改 `g.j` | 懸空檢查要寫第二次時索引錯亂（IndexError） | 每次寫都 deepcopy json |
| 7 | MCP 呼叫超過 180 秒會斷線（Blender 照跑） | — | 長工作用 `bpy.app.timers` 排隊、寫 log 檔，外面輪詢 |

## 7. 重跑指令

```
# 0. 備份：old/V0.3.13-pre-cull/assets/models/street/{street,street_u,street_ac_l,street_ac_m}.glb（已有就不覆蓋）
python -X utf8 assets/models/src_scene/cull_hidden.py views          # 改了站位／鏡頭才要重產 cull_views.json
# 1. 可見性（Blender MCP；一個檔約 20 分鐘，分段或用 bpy.app.timers 排隊）
import sys; sys.argv = ['cull_hidden.py', 'vis', 'assets/models/street/street.glb', '--chunk', '0:400', '--reset']   # 之後 --chunk 400:800 …（不加 --reset 會接著算）
exec(open(r'<專案>/assets/models/src_scene/cull_hidden.py', encoding='utf-8').read(), {'__name__': '__main__', '__file__': r'<同上>'})
# 2. 套用（Blender MCP；含懸空檢查，一個檔 5～15 分鐘）→ 輸出可以等於輸入
sys.argv = ['cull_hidden.py', 'apply', 'assets/models/street/street.glb', 'assets/models/street/street.glb']; exec(…)
# 3. 檢查
python -X utf8 assets/models/src_scene/coplanar_fix.py check assets/models/street/street*.glb
python -X utf8 assets/models/src_scene/float_fix.py check <檔>
python -X utf8 assets/models/src_lod/make_lods.py stats && python -X utf8 assets/models/src_lod/make_lods.py check
python -X utf8 assets/models/src_lod/make_anime_c.py check --only street/street
python -X utf8 tools/build_models_index.py
node tests/cull-shot.js <輸出> l,m,h,u both            # 改前（old/V0.3.13-pre-cull）／改後 截圖＋每格時間
python -X utf8 tests/cull-diff.py <輸出> l,m,h,u
node tests/model-load-v0312.js 8975 low,mid,high,ultra
```
重產街道的順序：產生（`make_street_hd.py`／`make_anime_c.py`）→ 共面修正（`coplanar_fix` 到 0）→（寫實）`uvfix` → `float_fix` → **刪看不到的面（這支）** → 檢查。glb 改過一定要 `vis --reset` 重算（三角形編號會變；`apply` 會檢查三角形數對不上就停）。

## 程式產生的場景（森林、城門、劇情室內；另一個 agent 做，2026-12-15）

商店街以外的場景都是執行期程式產生的幾何（沒有 glb）：森林 `fx3d/forest2.js`、城門 `fx3d/town.js buildGate`、劇情室內（深夜慘劇 x 200、晨光鏡前 x 240，`town.js buildTown`）。
做法：瀏覽器建出場景匯出三角形 → DGX 用射線算「從鏡頭到得了的位置看不看得到」→ 改產生程式，建好之後用三條保守的幾何規則把看不到的三角形拿掉（**規則刪的每一個都要在射線的「看不到」裡**，0 例外才算過）。四個畫質都做。glb、`fx3d/chars.js` 沒動。

### 鏡頭到得了的位置（`assets/models/src_scene/cull_proc.py views()`，出處都是程式）

| 場景 | 範圍 | 出處 |
|---|---|---|
| 森林 | x,z ∈ [−86.5, 86.5]、高 0.9／1.58／2.2（1 m 格點，90,828 點） | 自由模式 `VR.lim = 85`（index.html），鏡頭高固定 `VR_EYE` 1.58、不跟地形；＋VR 頭部 ±1.5 m、蹲／踮 0.9～2.2。**沒有碰撞，人可以走進木屋、牆裡** |
| 城門 | x ∈ [−10.5, 10.5]、z ∈ [−15.5, 2.7]、高 0.9～2.2（每 0.5 m，7,958 點） | 城門只在劇情森林出現（`stEnv`：`gate.root.visible = forest && STORY.on`）；第四幕 `stBattleTick` 限制 x∈[−9,9]、z∈[−14,1.2]，其他幕鎖在 (0,0)／(0,−2.5)／(0,−3)；第三人稱鏡頭 (1.3,1.85,2.0)、(−1.9,1.9,−3.6)、(1.3,1.7,1.2) 都在裡面；＋VR ±1.5 m |
| 劇情室內 | 兩間的 spot ±1.5 m、高 0.9～2.2（每 0.25 m，兩間一起算 2,366 點） | `town.js spots.tragedy (200,−59.4)`、`spots.mirror (240,−60)`，`stView` 鎖 x,z；**兩間同時在場景裡、鏡前那間沒有側牆 → 互相看得到外牆**（第一次只用各自的範圍，射線檢查抓到） |

### 方法

1. **匯出**：`node tests/cull-dump.js <資料夾> story,gate,forest 0,1,2,3` → `<場景>_d<畫質>.cull.json`（每個網格／InstancedMesh 每個實例的世界座標三角形；材質面向、會不會擋視線、共用幾何編號 gid、來源（幾何種類＋參數＋位置）；`removed`＝規則刪掉的三角形）。
2. **可見性（DGX，`~/projects/scene-cull`，Docker `scene-cull:1`＝python＋numpy＋Open3D RaycastingScene（Embree），只用 CPU）**：`cull_proc.py <名>.cull.json` → `<名>.vis.npz`（`seen` m＋1、`done`，跟 cull_hidden.py 同格式）＋`<名>.hidden.json`（每個 gid 看不到的三角形、分類）。
   - 每個三角形 7 個樣本點（重心＋頂點＋邊中點，全部往重心內縮 1%），從取樣點打射線，沒被擋就 seen。單面材質從背面看不算、也不擋（射線穿過去再找下一個）。
   - 遮擋物＝不透明、會寫深度、沒有 alphaTest、不是風吹的（樹、草的 wind 材質會動 → 不擋、不刪）。透明的（冰、法陣、光暈、陰影面片）一律保留。
   - 森林取樣點太多 → 每個樣本點只對「各方位最近的取樣點」打（距離 1.5／3／6／12／24／48 m × 12 方位 × 3 高度，看到就停）。InstancedMesh：每個實例都看不到才算可刪。
3. **改產生程式**：新模組 `fx3d/cullfaces.js`（`cullHidden(root, opt)`、`collectSolids(root)`），場景建好、還沒上傳 GPU 前把三角形從 index（非索引幾何：屬性一起壓縮）拿掉：
   - **back**：單面材質、正面背對整個可到範圍（長方體 8 個角都在三角形平面後面）→ 背面剔除本來就不畫。
   - **ground**：三個頂點都在地面下 > 5 mm（森林用實際地面三角形 `gy`；劇情室內用街道地面 −0.03）。
   - **solids**：三個頂點＋重心都在另一個不透明方塊裡面（森林 `Kit.bx` 記下每塊的矩陣，抖動 a 的往內縮 a；合併幾何裡自己那塊的三角形不算）。**外框碰到可到範圍（＋0.1 m 近平面）的方塊不算實心**：VR 頭伸得進去就看得到裡面。
   - 套用：劇情兩間（`tragedyRoom`、`mirrorRoom`、地上的音樂盒）＝back＋ground＋solids，範圍＝兩間＋街上（`REACH_ROOMS`）；城門＝back＋solids（實心方塊在動漫版 `patternize` 換幾何之前先記；門片會轉開、冰、法陣、守衛不動）；
     森林＝ground（石頭、樹樁、圓木、柵欄、路燈底座這些 InstancedMesh）＋ground＋solids（殘牆／石拱／墓碑合併網格 RU、木屋）。**森林不用 back**：可以開「真實 3D 光影」，夕陽陰影貼圖畫的是背面（three.js FrontSide 材質的 shadowSide＝BackSide）；ground／solids 刪的面在土裡、在別的實心方塊裡，光線到看得見的受光點之前不會經過 → 不影響影子。
4. **驗收**：`cull_proc.py check <改之前.cull.json> <改之後.cull.json>`（筆電，純 numpy）：`removed` 每個三角形對回改之前的三角形（頂點座標），射線必須是「看不到」。

### 前後數字（三角形；規則刪的全部在射線「看不到」裡：例外 0）

| 場景 | 畫質 | 改之前 | 射線看得到 | 射線看不到（可刪上限） | 規則刪掉 | 改之後 | 減少 | 射線耗時 |
|---|---|---|---|---|---|---|---|---|
| 劇情室內 | 低／中 | 862 | 518 | 344 | 218 | 644 | 25.3% | 1～2 秒 |
| 劇情室內 | 高／極高 | 862 | 508 | 354 | 208 | 654 | 24.1% | 1 秒 |
| 城門 | 低／中（動漫版細分石塊） | 2,972 | 2,278 | 694 | 534 | 2,438 | 18.0% | 6 秒 |
| 城門 | 高／極高 | 1,612（冰 1,180 是透明的） | 1,486 | 126 | 70 | 1,542 | 4.3% | 1 秒 |
| 森林 | 低 | 37,051 | 34,265 | 1,972 | 567 | 36,484 | 1.5% | 0.7 秒 |
| 森林 | 中 | 82,581 | 78,964 | 2,609 | 1,057 | 81,524 | 1.3% | 1.8 秒 |
| 森林 | 高 | 253,249 | 247,672 | 4,056 | 1,398 | 251,851 | 0.6% | 4.4 秒 |
| 森林 | 極高 | 726,293 | 708,813 | 11,717 | 7,626 | 718,667 | 1.0% | 12.8 秒 |

（「射線看得到」含不是候選的：透明、風吹的樹、草都算看得到。森林極高 75% 是草葉（雙面、會動）、加上樹（風吹），不透明的候選只有 12%，能刪的本來就少。）

刪掉的是哪些：劇情室內＝外牆背面／牆頂／地板底、插進地板的牆腳、地上花球埋進地板和背對鏡頭的半邊、翻倒桌子朝牆的那面；城門＝塔和門上石塊的背面（+z）、塔頂、底面、拱圈背面、門楣頂；
森林＝石頭埋在土裡的底（極高 7,120 個，共用幾何×194／46 個實例）、殘牆疊石塊互相包住的面、樹樁底面、柵欄柱腳、路燈底座底面、木屋疊在一起的木板／牆基。
沒刪（射線看不到、但規則不敢刪）：被石頭／木屋蓋住的地面（極高 2,821，需要「被物件蓋住」的規則）、人走得進去的木屋／塔裡的面、路燈零件互相包住的面（每個實例的方塊要另外記）。

### 驗收（程式場景）

- **射線比對**：12 組（3 場景 × 4 畫質）規則刪掉的三角形，射線看得到的 0、對不到原三角形的 0（`proc/check.log`）。
- **截圖**（`tests/cull-proc-shot.js`，480×300，SwiftShader，刪之前 `?cull=0`／刪之後同鏡頭）：劇情室內 84 張×4 畫質、城門（含森林）93 張×4、森林 456 張×4，**全部逐像素相同**（差 0）；
  森林開「真實 3D 光影」（高、極高各 456 張）：最大通道差 3／255、單張最多 20 像素不同（陰影貼圖 PCF 邊緣），沒有超過門檻 24 的像素、沒有破洞／漏光。
- **共面／懸空**（`tools/scene_dump_audit.py` R20／R01，改前→改後）：森林四畫質 共面 0→0、懸空 0→0；城門 0→0、0→0；劇情室內 共面 24→10 對（原本就有的：匯出時沒有 glb，街道地面還在 y＝0，跟牆腳／地板同高；刪面只會少不會多）、懸空 0→0。
- **遊戲載入**：`node tests/model-load-v0312.js 8975 low,mid,high,ultra` 四級全部通過、console 錯誤 0。
- **每格時間**（同一頁固定鏡頭 30 格，readPixels 逼畫完；SwiftShader 只看相對值）：前後差都在 ±3 ms 雜訊內（例：森林極高 89.9→88.7 ms、開陰影 143.3→142.2；城門高 69.2→68.8；室內高 22.1→21.3）；draw call 數不變；建置多 10～50 ms（刪面計算，只在進場景時一次）。

### 坑（程式場景）

| # | 做法 | 結果 | 改法 |
|---|---|---|---|
| P1 | 射線樣本點照 FORMAT.md 用頂點、邊中點 | 城垛底面的邊剛好在塔的正面上 → 邊上的樣本點「看得到」（面積 0），規則刪了就算違規 | 樣本點全部往重心內縮 1% |
| P2 | 劇情兩間各用自己的範圍算 back | 射線檢查：慘劇那間右牆外側（+x）從鏡前那間看得到（36 m、中間沒東西擋） | 範圍＝兩間＋街上（`REACH_ROOMS`） |
| P3 | 方塊裡的面一律算看不到 | 洗臉台（蹲下 0.9 m 頭在檯面裡）、城門塔（頭可以伸進塔 0.6 m）、木屋木板：鏡頭在方塊裡就看得到 | 外框碰到可到範圍（＋0.1 m）的方塊不算實心 |
| P4 | Open3D aarch64 | `embreex` 沒有 aarch64 wheel；open3d 要 libgfortran5、libgomp1、libgl1… | Dockerfile 補系統函式庫（`assets/models/src_scene/dgx_cull/`） |
| P5 | 規則刪面在建好時跑 | 動漫版 `patternize` 會用 BoxGeometry 參數重建方塊（先刪會被蓋回去）；也讀不到參數 | 城門先 `collectSolids`、patternize 之後才 `cullHidden` |

### 重跑

```
node tests/cull-dump.js <前> story,gate,forest 0,1,2,3          # 改之前（或 cullfaces.js 關掉）的匯出
（DGX）cd ~/projects/scene-cull && docker compose run --rm -T cull python cull_proc.py <名>.cull.json …   # → .vis.npz／.hidden.json
node tests/cull-dump.js <後> story,gate,forest 0,1,2,3
python -X utf8 assets/models/src_scene/cull_proc.py check <前>/story_d0.cull.json <後>/story_d0.cull.json …   # 例外要 0
node tests/cull-proc-shot.js <輸出> story,gate,forest 0,1,2,3 sh   # 刪之前（?cull=0）／之後 截圖；森林高／極高另外開陰影拍
python -X utf8 tests/cull-diff.py <輸出> story0,story1,…,forest3s
```
結果檔：`assets/models/src_lod/work/cull_hidden/proc/`（`.vis.npz`、`.hidden.json`、`rays.log`、`check.log`；森林的匯出太大沒留，用上面指令重產）。
