# 《手出法隨》專案總覽：是什麼、哪些現成、哪些自製、哪些 3D／2D

- 整理日期：2026-12-18（線上版本 V0.3.23，commit `b7f98fd`）
- 線上遊玩：https://thortsui.github.io/Hand-have-sword/
- 建模總覽頁：https://thortsui.github.io/Hand-have-sword/models.html
- GitHub：`thortsui/Hand-have-sword`
- 資料來源：只讀檔案、`git ls-files`、`git log`、grep（沒有開瀏覽器）。檔案數與大小以 **git 有追蹤的檔案**為準，另外註明本機未提交的部分。
- 判定代號：**現成**＝外部取得、直接用；**半現成**＝拿現成的再自己大幅修改；**自製**＝本專案製作（含 Claude／AI 協助寫程式、生成）。

---

## 1. 專案是什麼

**一句話**：《手出法隨》（原名《符文劍》，和「口出法隨」雙關）是一款**用手勢結印施法、拔劍戰鬥的網頁 3D 遊戲**。不用念咒、不用搖桿：手機／電腦鏡頭或 MR 眼鏡看到你的手，雙手比出法印，就能丟出火球、召喚雷雨、拔出光劍。打開網址就能玩，不用下載，也能加入主畫面離線玩。

### 1.1 玩法

| 玩法 | 說明 | 證據 |
|---|---|---|
| 結印施法 | 先比「起手式」決定屬性（火訣、冰訣、雷訣、風訣、土訣），再接手勢（張開＝球、握拳＝原地爆、手槍＝射擊、倒讚＝天降、四→張開＝結界…） | `tools/count_skills.js`、`index.html` 招式樹 |
| 五元素＋反應 | 火、冰、雷、風、土；兩種屬性相遇有元素反應（蒸氣爆炸、電漿爆、暴風雪、火龍捲、沙塵暴、雷雲…） | `fx3d/fusion.js`、`tools/count_skills.js` 的 `FUSE` |
| 雙手技 | 兩手合作的大招（雙手砲、架式、雙手雙屬性合成 V0.3.18：3 屬性 10 招、4 屬性 5 招…）、終極大招「元素崩壞・終焉」 | `fx3d/stance.js`、`fx3d/storm.js`、`fx3d/dual2*.js` |
| 拔劍 | 一手握拳、另一手劍指從拳頭滑出，光劍長出來；另有居合拔刀、握拳召喚；萬劍閣 6 把原創劍 | `index.html`（選劍分頁） |
| 劍＋魔法 | 劍上附屬性、劍氣 | `fx3d/stance.js` |
| 招式數 | **超過 1000 種**組合（單手、雙手、劍＋魔法、合成） | — |
| 魔法書 | 森林模式低頭看魔法書、翻頁查招式 | `index.html` |
| 彩蛋 | 「六七衝鋒」等 | README |

### 1.2 所有模式（照 V0.3.23 程式）

開場畫面按鈕：**開始遊戲**、**其他模式**、**鏡頭模式**、**設定**（`index.html` 的 `tStart`／`tCoop`／`tCam`／`tSet`）。

| 模式 | 入口 | 內容 | 主要檔案 |
|---|---|---|---|
| 開始遊戲＝劇情模式 | 開場「開始遊戲」 | 開場動畫：主角走在慶典商店街 → 五幕故事「為了門後的她，在同一個黃昏裡老去」（教學、修街道、城門、回溯時鐘…） | `fx3d/title.js`、`fx3d/town.js`、`assets/models/street/` |
| 鏡頭模式（手機／電腦鏡頭模式） | 開場「鏡頭模式」 | 手機立好或電腦網路攝影機，練習手勢與招式；手上元素球 V0.3.23 起為真 3D | `index.html` |
| AR 對外模式 | 其他模式 | 後鏡頭實景當背景，怪物從遠處走來；可切「VR 視角／一般 AR」 | `index.html` |
| VR 森林模式（森林模式） | 其他模式 | 站在黃昏 3D 森林裡打一波波怪物，左下搖桿移動，可開陀螺儀、可切 AR | `fx3d/forest2.js`、`fx3d/glbmon.js` |
| 森林模式（練習版） | 其他模式 | 不自動出怪，從怪物選單手動召喚 19 種（15 種怪物＋元素魔像五屬性），可設移動／無敵／位置 | `index.html`（`sbBtn`） |
| 御劍模式 | 其他模式 | 召出飛劍，手一揮斬向敵人 | `fx3d/flysword.js` |
| 連機模式 | 其他模式 | 1～8 人合作守城牆；房主權威、四職業 | `net.js`、`fx3d/avatar.js` |
| MR 模式 | 「進入 MR」（只在支援 WebXR 的裝置出現，例如 Quest） | 用眼鏡內建手部追蹤，劍與法術疊在現實上 | `index.html`（`xrBtn`） |
| 預覽 | 不支援鏡頭的瀏覽器 | 劍自動擺動、反覆成形 | `index.html` |
| 測試介面 | 網址加 `?sim` | `window.__sim` 模擬手部資料 | `index.html` |

### 1.3 平台

| 平台 | 做法 | 證據 |
|---|---|---|
| 網頁（電腦、手機） | GitHub Pages 靜態網站，Chrome／Edge／Safari；必須 https | `index.html` |
| 加入主畫面（PWA） | `manifest.webmanifest`＋Service Worker，全螢幕、可離線 | `sw.js`、`manifest.webmanifest` |
| MR 眼鏡 | WebXR（Quest 等的瀏覽器） | `index.html` |
| iPhone App | Capacitor 8.7（appId `io.github.thortsui.runesword`），GitHub Actions 建置 | `app/ios/`、`app/capacitor.config.json`、`.github/workflows/app-ios.yml` |
| Windows（及 Mac）電腦版 | Electron 45.7＋electron-builder（Windows NSIS 安裝檔；Mac dmg 腳本也有） | `app/electron/`、`app/package.json`、`.github/workflows/app-desktop.yml` |
| 隱私權政策 | 相機影像只在裝置上辨識、不上傳 | `privacy.html` |

### 1.4 技術

| 項目 | 內容 | 證據 |
|---|---|---|
| 3D 引擎 | **three.js r170**（`three@0.170.0`，jsDelivr CDN，用 importmap 對應壓縮版 `three.module.min.js`） | `index.html` 第 341～344 行 |
| 手部辨識 | **MediaPipe Tasks Vision 0.10.14**：Hand Landmarker＋Gesture Recognizer（float16 模型，Google Storage；遊戲另存一份 gzip 版 `assets/mp/gesture_recognizer.task.gz`） | `index.html` 第 5298～5331 行 |
| 自訓小模型 | 用 3D 測試手產生的資料在 DGX 訓練的小型神經網路，權重是 JSON、在瀏覽器裡自己算：**方向模型 `dir-model.json`**（掌心／食指方向，預設開）、**骨骼修正 `handfix-model.json`**、手指伸直／半彎／全彎模型（`finger-model`，預設關；V0.3.14 起手指判斷另有 m1 方法，待真人驗證） | `index.html` 第 1019～1115 行、`tests/train-dir/`、`tests/train-handfix/`、`tests/train-finger/`、`datasets/hand/` |
| 手勢判定 | 骨架式：每指三個關節角度、手的大小換算門檻、One Euro 濾波、招式樹狀判定、可自訂手勢 | `index.html` |
| 連機 | **PeerJS 1.5.4**（WebRTC 直連，PeerJS 公用 TURN）→ 8 秒連不上改 **MQTT.js 5.10.1** 經公用 broker（HiveMQ、EMQX）轉傳；**qrcode-generator 1.4.4** 產生房間 QR Code | `net.js` |
| 離線 | Service Worker：遊戲頁先抓新版、3 秒抓不到用快取；three.js、MediaPipe、帶版本號的模組與 GLB 存一次就從手機讀 | `sw.js` |
| 畫質 LOD | **建模四級**：低／中（動漫風格 C、`_ac_l`／`_ac_m`、`_toon_l`／`_toon_m`）、高（寫實）、極高（`_u`）；**特效三級**：低（快速版＋三片交叉卡片球）、中（快速版）、高（精美版）。一次下載量：低 9.7 MB、中 11.7 MB、高 55.2 MB、極高 77.1 MB（`lods.json` 加總） | `fx3d/lod.js`、`assets/models/lods.json` |
| KTX2 貼圖壓縮 | 手機高／極高用 KTX2（Basis Universal）壓縮貼圖（`hk`／`uk` 版本），瀏覽器端用 three.js 的 KTX2Loader＋basis transcoder 解碼 | `fx3d/libs/jsm/`、`tools/ktx2/make_ktx2.mjs` |
| 隱藏面刪除 | 程式產生的場景建完後刪掉看不到的三角形 | `fx3d/cullfaces.js` |
| 音效 | Web Audio 即時合成（沒有音檔）；「六七」彩蛋用瀏覽器語音合成 `speechSynthesis` | `index.html` 的 `initAudio`／`sfx` |
| 建置 | 遊戲本體**沒有建置步驟**（單一 `index.html`＋ES 模組）；App 版用 `app/build.mjs` 複製 | — |

---

## 2. 現成的 vs 自己做的

### 2.1 函式庫與執行環境（都是**現成**）

| 名稱 | 版本 | 用途 | 授權（一般公開授權，repo 內沒有另存授權檔） | 怎麼載入 |
|---|---|---|---|---|
| three.js | 0.170.0 | 3D 繪圖 | MIT | jsDelivr CDN |
| three.js GLTFLoader | 0.170.0 | 讀 GLB | MIT | CDN |
| three.js KTX2Loader、WorkerPool、ColorSpaces | r170 | KTX2 貼圖 | MIT | 本機複製 `fx3d/libs/jsm/` |
| Basis Universal transcoder（`basis_transcoder.js/.wasm`） | — | KTX2 解碼 | Apache-2.0 | `fx3d/libs/jsm/libs/basis/` |
| ktx-parse、zstddec | — | KTX2 解析、zstd 解壓 | MIT | `fx3d/libs/jsm/libs/` |
| MediaPipe Tasks Vision | 0.10.14 | 手部 21 點、手勢辨識 | Apache-2.0 | jsDelivr＋Google Storage 模型 |
| MediaPipe hand_landmarker／gesture_recognizer 模型 | float16 v1 | 同上 | Apache-2.0（Google 模型） | Google Storage；`assets/mp/` 自存 gzip 版 |
| PeerJS | 1.5.4 | WebRTC 直連 | MIT | unpkg |
| MQTT.js | 5.10.1 | 轉傳連線 | MIT | unpkg |
| qrcode-generator | 1.4.4 | 房間 QR Code | MIT | unpkg |
| 公用服務：PeerJS 雲端／TURN、HiveMQ／EMQX 公用 MQTT broker | — | 連機 | 免費公用服務 | 網路 |
| @webxr-input-profiles/assets generic-hand | 1.0 | VR 手部模型**備用**（V0.3.17 起新手載不到才用）；新手的 25 關節骨架也沿用它 | MIT | jsDelivr |
| WebXR、Web Audio、speechSynthesis、Service Worker | 瀏覽器內建 | MR、音效、語音、離線 | — | — |
| Capacitor（cli／core／ios／filesystem） | 8.7.1／8.1.6 | iPhone App 外殼 | MIT | `app/package.json` |
| Electron、electron-builder | 45.7.0、26.18.0 | 電腦版外殼 | MIT | `app/package.json` |
| glTF-Transform、ktx2-encoder、sharp | 4.2／0.6／0.33 | 產 KTX2 版 GLB（開發工具） | MIT／MIT／Apache-2.0 | `tools/ktx2/package.json` |
| Blender 4.3.2＋Blender MCP | — | 建模工具（不進遊戲） | GPL（工具） | 本機 |
| MPFB2（MakeHuman 的 Blender 外掛） | — | 產生寫實人體底模 | 程式 GPL；人體素材 CC0 | 本機 Blender |
| SolidCraft（CAD 工具，`solidcraft-cli`） | — | 參數化建盔甲肩甲 | — | 本機 |
| Python（numpy、PIL）、Node.js、Playwright／Chromium／WebKit | — | 腳本、測試 | — | 本機、DGX |

### 2.2 字型

| 字型 | 判定 | 用途 | 授權 |
|---|---|---|---|
| Noto Serif TC（600、700） | 現成 | 標題（`--ft-title`），Google Fonts | SIL OFL 1.1 |
| 系統字型（PingFang TC、微軟正黑體、Noto Sans TC…） | 現成（裝置內建） | 內文（`--ft-body`） | 各系統 |

### 2.3 素材（模型、貼圖、圖片、音效、手勢模型）逐項

| 項目 | 判定 | 說明 | 證據 |
|---|---|---|---|
| **15 種怪物 GLB**（史萊姆、蝙蝠、烏鴉、冰刺蝟、火蜥蜴、殭屍鼴鼠、治療妖精、寶箱怪、鏡面魔像、石魔像、騎士、骷髏、殭屍（清朝）、Boss、元素 Boss）＋ 每隻 5～6 個畫質檔 | **自製** | Blender bpy 腳本建模（高模細分雕刻 → 減面 → 烘焙顏色／法線／自發光）；造型依 AI 概念圖 | `assets/models/*.glb`、`assets/models/src_monsters/`、`fx3d/glbmon.js` |
| 人形怪物（騎士、骷髏、殭屍、鏡面魔像）的身體 | **半現成** | 用主角的 MPFB2 身體改比例、上色、照真實關節修姿勢 | `assets/models/src_monsters/humanoid_from_body.py`、`anat_rom.py` |
| **人物**（主角 01、未婚妻 03、麵包師 04、花店女孩 05、工藝師 06、守衛 13；本機另有 07～22 共 21 位，遊戲只用 6 位） | **半現成** | **MPFB2 生成人體底模（CC0 皮膚 `young_asian_male.mhmat`、low-poly 眼睛）→ 自己改**：臉用「打草稿建模法」重做、獨立布料衣服、頭髮卡片、遊戲骨架＋布料彈簧骨頭、動畫、貼圖、動漫版 | `assets/models/chars/src/`（`build_body.py`、`cfg_01.py`、`hair_cards.py`、`facetex.py`…）、`fx3d/chars.js` |
| 守衛肩甲 | **自製** | SolidCraft 參數化建模、只做一半再鏡像 | `assets/models/src_char/solidcraft/` |
| **新手部模型**（寫實 `hand_real.glb`、動漫 `hand_anime.glb`） | **自製** | 照**使用者本人的手**拍照量測，打草稿建模法在 Blender 建；骨架沿用 generic-hand 25 關節；手的照片在 `ref_private/` 不上傳 | `assets/models/hand/src/build_hand.py`、`photo_measure.py` |
| **商店街**（開場＋劇情第一幕，整條街 20 多間獨立商店、城門） | **自製** | Blender bpy 依佈局規格建模；寫實版＋動漫版 | `assets/models/street/src/build_street.py`、`LAYOUT.md` |
| 商店街照片風貼圖（石牆、灰泥、木頭、石板瓦、磚、鐵、黃銅、麻布、樹皮、葉、泥土…） | **自製（AI 生成）** | Gemini（Nano Banana）／Grok 生成顏色圖＋高度圖，法線／粗糙度／AO 用程式算 | `assets/models/story-souls/TEXTURE-PLAN.md`、`assets/models/street/src/prep_tex.py` |
| 商店街程式貼圖（石板路方石、人行道、花崗岩、城牆方石、陶瓦、木紋、葉簇卡片、鉛條玻璃…） | **自製** | Python FFT 週期雜訊產生，可無縫平鋪 | `assets/models/street/src/prep_tex.py` |
| **森林**（VR 森林、練習版、連機） | **自製** | 程式即時產生低多邊形幾何＋頂點色（切面雲杉、碎石、殘牆、墓碑、斷劍、營火、小屋） | `fx3d/forest2.js` |
| 森林舊版照片貼圖、連機城牆石材 | **現成** | Poly Haven（CC0）照片貼圖 16 張；新版森林已不載，**連機城牆仍用 `wall_*.jpg`**（castle_wall_slates）；舊版 V0.1.26 用 | `assets/forest/`、`index.html` 第 10543 行 |
| 劇情城鎮、城門、萬年玄冰、回溯時鐘 | **自製** | three.js 程式建 | `fx3d/town.js` |
| 開場動畫 | **自製** | 程式＋商店街 GLB＋主角 | `fx3d/title.js` |
| 連機隊友人形 | **自製** | three.js 程式組幾何 | `fx3d/avatar.js` |
| 舊程式怪物（後備） | **自製** | three.js 程式組幾何＋程式貼圖 | `fx3d/monsters1.js`、`fx3d/monsters2.js` |
| 萬劍閣 6 把劍、御劍飛劍、魔法書 | **自製** | three.js 程序建模 | `index.html`、`fx3d/flysword.js` |
| **所有招式特效** | **自製** | 程式產生：著色器（約 230 支 ShaderMaterial：`index.html` 37＋fx3d 194）、粒子、3D 折線閃電、體積光線步進火焰、canvas 法陣 | `fx3d/` 全部 |
| 概念圖（怪物、人物、場景、特效、動漫風格 A～D、Boss） | **自製（AI 生成）** | 使用者 Chrome 裡的 Gemini／Grok 生成，提示詞有記錄；只當參考，不進遊戲 | `assets/concept/`（例：`anime-v1/README.md`） |
| 選畫質示意圖 | **自製** | 遊戲畫面截圖（低 vs 高） | `assets/ui/quality/*.webp` |
| App 圖示、PWA 圖示 | **自製** | 符文劍圖示（V0.2.1 換新） | `icon-*.png`、`apple-touch-icon.png`、`app/build-res/` |
| UI（選單、技能表、設定、HUD、按鈕圖示） | **自製** | HTML＋CSS＋內嵌 SVG 圖示 | `index.html` |
| 技能表示範動畫 | **自製** | 2D canvas 畫的手勢動畫（`skDemo`） | `index.html` 第 9502 行 |
| 音效 | **自製** | Web Audio 即時合成，沒有任何音檔、沒有音樂 | `index.html` 第 5098、5136 行 |
| 手勢辨識基礎模型 | **現成** | MediaPipe（Google） | 見 2.1 |
| 自訓小模型（方向、骨骼修正、手指） | **自製** | 3D 測試手產生資料 → DGX 訓練 | `dir-model.json`、`handfix-model.json`、`datasets/hand/README.md` |
| 手部訓練資料集 | **自製** | 全部 3D 測試手產生，沒有真人照片 | `datasets/hand/`（21 檔、29.1 MB） |
| Lee Perry-Smith 掃描頭 | **現成（只用在實驗）** | CC-BY 3.0，臉部貼圖演算法比對的標準答案，不進遊戲 | `assets/models/chars/face_tex/_gt/LeePerrySmith_License.txt` |
| 劇情黑魂風模型 33 個 | **自製（未整合、未提交）** | bpy＋AI 貼圖 | `assets/models/story-souls/`（本機） |
| 工具腳本、測試 | **自製** | 見第 4 節 | `tools/`、`tests/` |

**沒有找到的**：Sketchfab、Poly Pizza、Mixamo、Quaternius、Kenney、AI 生成 3D 模型、外部音效或音樂的使用紀錄（只在研究文件的方法比較裡提到名稱）。

---

## 3. 哪些是 3D、哪些是 2D

### 3.1 畫面元素

| 元素 | 3D／2D | 說明 |
|---|---|---|
| 怪物 | 3D | GLB 網格（低中動漫平塗、高極高寫實烘焙貼圖），有骨骼／零件動畫 |
| 人物（主角、NPC） | 3D | 蒙皮 GLB＋布料彈簧骨頭 |
| 商店街、城門 | 3D | GLB；照片風貼圖是 2D 圖貼在 3D 面上 |
| 森林 | 3D | 程式產生網格；**草葉**是一片一片的 3D 平面（單片） |
| 手（MR／VR 森林／鏡頭模式的手） | 3D | GLB 手模型跟著 21 點骨架動 |
| 劍、飛劍、魔法書 | 3D | 程序網格；書頁內容是 canvas 2D 貼圖 |
| 元素球（中、高畫質） | 3D | 真 3D 網格／體積著色器；V0.3.23 起鏡頭模式手上的球也是真 3D，照骨架遮擋 |
| 元素球（**低畫質**） | **偽 3D** | **三片 2D 卡片繞球心各轉 60° 交叉成星形**，三張 canvas 圖輪流換（`fx3d/fxq/core.js` 第 117 行起） |
| 閃電 | 3D | 3D 折線帶狀網格，寬度朝向鏡頭；快速版是十字交叉兩片 |
| 爆炸、柱、漩渦、隕石、結界（半球） | 3D | 網格＋著色器＋3D 粒子 |
| **法陣**（手心法印、連印疊陣、地面法陣、大法陣） | **2D 貼圖放在 3D 平面** | canvas 畫三通道貼圖（線條／描邊／柔光），貼在 3D 空間的平面上（`fx3d/seal.js`） |
| 煙霧、火星貼圖 | 2D 貼圖 → 3D 粒子 | canvas 產生小貼圖（`index.html` 第 778、2171 行） |
| 天空、霧、背景淡化 | 3D 場景效果 | 著色器 |
| AR 模式背景 | 2D | 鏡頭實景影像 |
| UI（選單、設定、HUD、Boss 血條、對話框） | 2D | HTML＋CSS＋SVG 疊在 3D 畫面上 |
| 技能表示範動畫 | 2D | canvas 2D 手勢圖（排隊中：改成真 3D 手動畫） |
| 技能圖示、按鈕圖示 | 2D | 內嵌 SVG |
| 選畫質示意圖 | 2D | webp 截圖 |
| 概念圖 | 2D | AI 生成 jpg，不進遊戲 |
| App／PWA 圖示 | 2D | png |
| 手部骨架線（除錯） | 2D | canvas 疊加 |

### 3.2 各類檔案數與大小（git 追蹤）

全部：**5,265 個檔、834.4 MB**（`.git` 約 981 MB）。

| 類別 | 3D／2D | 檔案數 | 大小 | 位置 |
|---|---|---|---|---|
| 所有 GLB | 3D | 198 | 453.5 MB | — |
| └ 怪物 GLB（15 種 × 各畫質） | 3D | 88 | 14.2 MB | `assets/models/*.glb` |
| └ 人物 GLB（遊戲用 6 位＋候選版） | 3D | 52 | 343.6 MB | `assets/models/chars/` |
| └ 商店街 GLB（低／中／高／極高＋KTX2 版） | 3D | 8 | 75.7 MB | `assets/models/street/` |
| └ 手 GLB | 3D | 2 | 0.5 MB | `assets/models/hand/` |
| └ 建模實驗 GLB | 3D | 20 | 3.5 MB | `assets/models/bench/` |
| 所有圖片（png／jpg／webp） | 2D | 1,437 | 300.2 MB | — |
| └ 實驗紀錄截圖 | 2D | 840 | 111.0 MB | `docs/experiments/` |
| └ 建模資料夾內的貼圖／預覽圖 | 2D | 496 | 135.7 MB | `assets/models/` |
| └ 其中商店街貼圖（高＋中兩套） | 2D（貼在 3D 上） | 154 | 7.1 MB | `assets/models/street/src/tex*` |
| └ 概念圖（已提交） | 2D | 53 | 48.3 MB | `assets/concept/`（本機共 367 張、348 MB，含未提交的 story-souls、characters-v3～v5、fx-v1） |
| └ Poly Haven 照片貼圖 | 2D（貼在 3D 上） | 16 | 1.7 MB | `assets/forest/` |
| └ UI 示意圖 | 2D | 4 | 0.1 MB | `assets/ui/quality/` |
| 程式產生的 3D（森林、城鎮、劍、特效…） | 3D | 不存檔（執行時產生） | — | `fx3d/*.js`、`index.html` |
| 手勢資料集 | 資料 | 21 | 29.1 MB | `datasets/hand/` |
| MediaPipe 手勢模型（gzip） | 資料 | 1 | 6.3 MB | `assets/mp/` |
| 舊版保留（可切回） | — | 62 | 約 7.9 MB | `old/V0.1.26`、`V0.3.6`～`V0.3.8` |

**遊戲實際下載量**（`lods.json`，選一種畫質時全部模型合計）：低 9.7 MB、中 11.7 MB、高 55.2 MB、極高 77.1 MB。

---

## 4. 數字總表

| 項目 | 數字 |
|---|---|
| 主程式 `index.html` | 10,788 行、1.2 MB（單一檔案，含 HTML／CSS／JS） |
| `fx3d/` 自寫模組 | 59 個 JS、39,184 行（另有現成 `fx3d/libs/` 7 檔 7,313 行不算） |
| └ 其中頂層模組 | 26 個、15,306 行 |
| 特效風格組 | 精美版（`fx3d/*.js`）＋ classic／fx1（精緻寫實）／fx2（暗黑符文）各 7 檔＋快速版 `fxq/` 12 檔 |
| 其他網頁程式 | `net.js` 491 行、`sw.js` 93 行、`models.html` 229 行、`privacy.html` 60 行、`experiments.html` 59 行 |
| Python 腳本（多數是 Blender bpy 建模） | 338 個、78,112 行（其中 `assets/models/` 下 284 個） |
| 著色器（ShaderMaterial） | 約 230 處 |
| GLB | 198 個、453.5 MB（遊戲用：怪物 15 種、人物 6 位、商店街、手） |
| 圖片 | 1,437 張、300.2 MB |
| 測試 | `tests/` 107 檔（104 個 js／py／html、6,936 行）；另有手形×角度測試 |
| 工具腳本 | `tools/` 18 個（模型檢查、蒙皮修正、KTX2、建模總覽頁…） |
| 版本 | **93 個版號**（V0.0.1～V0.3.23，含 V0.3.13.1、V0.1.27b 這類小版；`docs/VERSIONS.md`）；commit 訊息「版本 V…」84 個 |
| commit | 252 個 |
| 開發期間 | **2026-11-29（第一個 commit `aa001c0`）～ 2026-12-18**，20 天（有 commit 的日子 19 天） |
| 工作日誌 | `docs/worklog/` 8 天（12/11～12/18） |
| 實驗紀錄 | `docs/experiments/` 1,087 檔、118.2 MB |
| 招式數 | 超過 1000 種 |
| 怪物 | 15 種（練習版可召喚 19 種，含元素魔像五屬性） |

---

## 5. 已知未完成

| 項目 | 狀態 |
|---|---|
| Boss「魔紋石巨人」 | 新模式（VR 環視、12 m 巨人、兩臂 6 處法陣要用對應屬性破陣）。外觀 Blender v6 等使用者審圖（`docs/experiments/boss_golem/`），**同意後才寫玩法程式** |
| 快速鍵設置（自訂手勢施法） | 背景 agent 實作中，預定 V0.3.24 |
| 排隊中八項 | 火球變白修正、丟球動作放寬、連線模式搬到開場、劇情前半可跳過、看過魔法書就取消箭頭、故事存檔＋所有模式暫停鍵、技能表改真 3D 手動畫、用頭的大小推算手的距離（`docs/worklog/2026-12-18.md`） |
| 人物 07～22、主角臉候選 | 本機有模型，未進遊戲 |
| 劇情黑魂風模型 33 個 | 本機，未整合、未提交 |
| 手指 m1 模型 | 待真人驗證 |
| SITCON 2027 投稿資料 | Word 第四版待寫入、PDF 待轉（`docs/sitcon2027/`） |
