# 手出法隨 電腦下載版（Windows／macOS）

## 🎮 立即遊玩

### 👉 **[https://thortsui.github.io/Hand-have-sword/](https://thortsui.github.io/Hand-have-sword/)** 👈

上面是網頁版（瀏覽器直接開）。**電腦下載版尚未發佈**；發佈後會放在 [GitHub Releases](https://github.com/thortsui/Hand-have-sword/releases)（標籤 `desktop-v*`）。

---

這個資料夾把網頁版遊戲包成可以下載安裝的電腦程式（Electron，內建 Chromium）。遊戲程式跟網頁版是同一份、原樣沿用；
四級畫質的模型、手部辨識程式、字型全部內建，**不用網路也能玩**（只有連機模式要連網）。

## 跟網頁版哪裡不一樣

| 項目 | 電腦下載版 |
|---|---|
| 遊戲內容、招式、模式、介面 | 完全一樣（同一份 `index.html`／`fx3d/`） |
| 裝置判斷 | 一律當電腦（觸控筆電不會被當成手機） |
| 陀螺儀 | 按鈕藏起來。轉視角用滑鼠拖曳、移動用 WASD（遊戲本來就有） |
| 選畫質 | 四級都內建，不用下載，選了直接套用 |
| 顯示卡 | 強制用獨立顯示卡；依顯示晶片與實測 FPS 自動調整反鋸齒／解析度上限／陰影預設（見下面「顯示設定等級」） |
| 鏡頭權限 | 自動允許（macOS 第一次會跳系統的相機詢問） |
| 全螢幕 | F11（macOS 也可以 Ctrl＋Cmd＋F） |
| 有新版 | 右上角版本號變成「有新版本 Vx · 點我下載」，點了開 GitHub Releases 下載頁（不會自動更新） |
| 連機邀請連結／QR | 給的是網頁版網址（手機掃了直接進網頁版，可以跟電腦版一起玩） |
| 存檔位置 | Windows：`%APPDATA%\HandHaveSword\`；macOS：`~/Library/Application Support/HandHaveSword/` |

## 安裝（給玩家看的）

### Windows
- 安裝版 `HandHaveSword-<版本>-win-x64.exe`，或免安裝版 `…-win-x64.zip`（解壓縮後執行 `HandHaveSword.exe`）。
- 沒有簽章：第一次執行會跳「Windows 已保護您的電腦」→ 按「**其他資訊**」→「**仍要執行**」。

### Mac
- Apple 晶片（M1 以後）下載 `HandHaveSword-<版本>-mac-arm64.dmg`；Intel Mac 下載 `…-mac-x64.dmg`（不確定就看「關於這台 Mac」寫的是「晶片 Apple M…」還是「處理器 Intel…」）。打開後把 HandHaveSword 拖進「應用程式」。
- 沒有 Apple 簽章，第一次打開會被擋：
  - **macOS 14 以前**：在 App 上按**右鍵 →「打開」**，跳出的視窗再按「打開」。
  - **macOS 15 以後**：先點兩下（會被擋）→ 打開「**系統設定 → 隱私權與安全性**」，往下捲 → 按「**強制打開**」。
  - 還是打不開、或顯示「已損毀」：打開「終端機」，貼上
    ```bash
    xattr -dr com.apple.quarantine /Applications/HandHaveSword.app
    ```
- 第一次開會問相機權限：按「好」。按錯了可以到「系統設定 → 隱私權與安全性 → 相機」打開。

## 架構

```
repo 根目錄（網頁版；電腦版不改它，只有幾行用 window.DESKTOP_APP 包住）
  index.html、fx3d/、net.js、assets/…
        │  node desktop/build.mjs（原樣複製＋下載外部檔）
        ▼
desktop/game/（不進 git，約 225 MB、392 個檔）
  ├─ 遊戲程式（原樣，沒有改寫）
  ├─ assets/models/：lods.json 的低／中／高／極高（98 個 .glb；手機才用的 KTX2 版不帶）
  ├─ assets/forest、ui、music、old/V0.1.26
  └─ __vendor/<網域>/<路徑>：three.js、MediaPipe 程式與模型、PeerJS／MQTT／QR、Noto Serif TC 字型＋對照表 map.json
        │  electron-builder
        ▼
desktop/dist/：Windows .exe／.zip、macOS .dmg／.zip
  resources/app.asar（main/ 三個檔）＋ resources/game/（上面那包，直接放檔案）
```

| 檔案 | 做什麼 |
|---|---|
| `build.mjs` | 複製遊戲檔、下載外部檔、檢查「遊戲裡寫死的外部網址都有內建」、同步版本號（`APP_VER` → `package.json`） |
| `main/main.cjs` | 主程序：效能旗標、`app://game` 協定、外部網址導到內建檔、權限、視窗、F11、查新版 |
| `main/preload.cjs` | 遊戲頁載入前執行：`window.DESKTOP_APP`、不用 Service Worker、假的 `caches`、藏陀螺儀、新版提示、FPS 回報 |
| `main/gfx.cjs` | 顯示設定等級（依顯示晶片／實測 FPS） |
| `electron-builder.yml` | 打包設定（NSIS、zip、dmg、ad-hoc 簽章、相機用途說明） |
| `test/` | 測試（見下面） |

### 為什麼這樣選（詳細比較在 `docs/experiments/DESKTOP_APP.md`）

- **自訂安全協定 `app://game/`，不用本機伺服器**：來源固定，存檔不會因為埠被佔走而換來源不見；別的程式連不到；跟 https 一樣能用鏡頭、ES 模組、Worker、WebAssembly。
  唯一的缺點是 Chromium 的 Cache Storage 不收自訂網址，但電腦版所有檔都內建，本來就不該再複製一份到快取 → 用假的 `caches` 回答「已經有」。
- **遊戲檔不改寫**：外部 CDN 的請求在網路層（`webRequest`）導到 App 內建檔。網頁版之後怎麼改，這裡都不用跟著改規則；多了新的外部網址時 `build.mjs` 會直接報錯提醒補上。
- **遊戲檔裡用 `DESKTOP_APP` 旗標包住的地方**（網頁版沒有這個變數，行為不變）：
  - `index.html`：`MOBILE`（App 一律電腦）、`LOWFX`／反鋸齒／解析度上限／陰影預設／預設畫質（顯示設定等級）、`coopLink`（連機連結用網頁版網址）
  - `fx3d/lod.js`：`PHONE_WHY`（App 一律電腦）
  - `net.js`：開房連結用網頁版網址

### 效能設定

| 設定 | 說明 |
|---|---|
| `force_high_performance_gpu` | 雙顯卡的電腦用獨立顯示卡（瀏覽器在筆電上預設常跑內顯） |
| `ignore-gpu-blocklist`、`enable-gpu-rasterization`、`enable-zero-copy` | 舊顯卡不退回軟體繪圖；介面也用 GPU 畫 |
| `enable-unsafe-webgpu` | 開 WebGPU（之後升級用，現在遊戲是 WebGL2） |
| 計時器不節流、渲染程序不降優先權、被蓋住不算隱藏 | 切去別的視窗不掉速；**最小化仍然會自動暫停**（跟網頁版一樣） |
| 垂直同步開、不解除幀率上限 | 上限＝螢幕更新率；解除只會多燒顯示卡、搶走手部辨識的 GPU 時間 |
| 螢幕不休眠 | 用手勢玩的時候沒有碰鍵盤滑鼠 |

### 顯示設定等級（「電腦但低階」）

網頁版對電腦只有一種設定（反鋸齒開、解析度最高 2 倍、陰影開），舊 Mac 的內顯會很吃力。下載版分四級：

| 等級 | 反鋸齒 | 解析度上限 | 陰影（預設） | 特效量 | 新玩家預設建模畫質 | 對象 |
|---|---|---|---|---|---|---|
| 3 全開 | 開 | 2 倍 | 開 | 電腦 | 高 | 獨立顯卡、Apple M 系列 Pro／Max |
| 2 均衡 | 開 | 1.5 倍 | 開 | 電腦 | 中 | Iris Xe、Apple M1～M4、AMD 內顯、舊一點的獨顯、認不出來的 |
| 1 輕量 | 關 | 1 倍 | 關 | 電腦 | 低 | 舊內顯（Intel UHD／Iris Plus／HD 5xx～6xx）、很舊的獨顯 |
| 0 最低 | 關 | 1 倍 | 關 | 手機等級 | 低 | 更舊的內顯（HD 3000～6000、Iris 5100／6100）、軟體繪圖 |

- 第一次開：讀顯示晶片名稱決定起始等級（`gfx.cjs` 的 `classify`）。
- 之後：遊戲中左上角的 FPS 每 2 秒回報一次；一場累積 1 分鐘以上，中位數低於目標（螢幕更新率，最高看 60）的 75% → **下次開啟降一級**，並記住這一級不夠順、不再自動升過去；高於 92% 且玩了 2 分鐘以上 → 升一級。
- 「不夠順」的記號不是永久的（可能只是那天電腦在忙）：降下來之後連續順 3 場會再試高一級；又被降回來，下次要連續順 6 場、12 場…才再試。
- 遊戲本來的即時自動降級（特效量、解析度最低 0.75 倍）照舊。
- 使用者在設定裡自己選的畫質、「真實 3D 光影」不會被蓋掉。
- 記錄檔：設定資料夾的 `gfx.json`（刪掉＝重新判斷）。手動指定：`HandHaveSword.exe --gfx-level=0`（0～3）。

## 開發與打包

需要 Node.js 22。

```bash
cd desktop
npm install                # 只裝在 desktop/node_modules
node build.mjs             # 建 game/（第一次會下載外部檔到 .cache/vendor/，約 35 MB）
npm run start:fast         # 開發模式直接開（改了 main/ 的檔重開就生效；改了遊戲檔要重跑 node build.mjs）
npm run pack:win           # 只打包成資料夾 dist/win-unpacked/（最快，測試用）
npm run dist:win           # Windows 安裝檔＋zip → dist/
npm run dist:mac           # macOS dmg＋zip（要在 Mac 上，或交給 GitHub Actions）
```

- 版本號跟遊戲的 `APP_VER` 走（`build.mjs` 會同步到 `package.json`）。
- 快捷鍵：F11 全螢幕；Ctrl＋Shift＋F12 開發者工具。
- 測試／除錯用參數（都接在執行檔後面）：`--hhs-devtools`、`--hhs-gpuinfo`（印出顯示卡）、`--hhs-log`（印出每個請求）、`--hhs-query="q=ultra&perf=1"`（加在遊戲網址後面）、`--gfx-level=0～3`。完整清單在 `main/main.cjs` 開頭。

### GitHub Actions：`.github/workflows/desktop-build.yml`

| 什麼時候 | 做什麼 |
|---|---|
| 手動執行（Actions → 電腦下載版 → Run workflow） | Windows＋macOS 各打包一次 → Artifacts（14 天）；勾「建立 Release 草稿」才會開草稿 |
| 推送 `desktop-v*` 標籤 | 打包＋建立 **Release 草稿**（要人到 GitHub 按 Publish 才公開） |

發佈流程：`git tag desktop-v0.3.46 && git push origin desktop-v0.3.46` → 等 Actions 跑完 → 到 Releases 檢查草稿、下載試玩 → 按 Publish。
App 裡的「有新版」提示看的就是已公開的 `desktop-v*` Release。

macOS 版只能在 Mac 上打包；這個專案是交給 GitHub 的 Mac 主機。Apple 晶片版和 Intel 版分開打包（各自比「通用版」小一半）；workflow 會順便檢查 ad-hoc 簽章、架構、相機用途說明。

## 測試

都在 `desktop/` 底下執行，一次只跑一個；預設測 `dist/win-unpacked/HandHaveSword.exe`（要測安裝後的：設環境變數 `HHS_EXE=<安裝路徑>\HandHaveSword.exe`；`--dev` 改用開發模式）。

| 指令 | 測什麼 |
|---|---|
| `node test/walkthrough.cjs` | 照使用者的角度玩一輪：開場 → 設定 → 森林／殭屍／Boss／鏡頭／練習版／御劍（各自暫停、繼續、結束）→ F11 → 新版提示 → 舊版視窗 → 劇情 → 關掉重開存檔還在；console 錯誤、404、連外請求都要是 0 |
| `node test/walkthrough.cjs --quick --q=low`（mid／high／ultra） | 指定畫質走森林／殭屍／Boss，查有沒有 404 |
| `node test/walkthrough.cjs --offline` | 擋掉所有連外再走一輪（確認離線可玩） |
| `node test/walkthrough.cjs --gfx=0` | 指定顯示設定等級走一輪 |
| `node test/walkthrough.cjs --root …`＋`node test/trace-assets.cjs` | 從 repo 根目錄提供檔案、記下實際讀過的檔，跟打包清單比對（找漏包的檔） |
| `node -r ./desktop/test/pw-app.cjs tests/<現有測試>.js …`（在 repo 根目錄） | 讓 `tests/` 底下現有的測試不改一個字就對著 App 跑（把 Playwright 的 `chromium.launch` 換成「開 App」） |
| `node test/fps-bench.cjs` | 同一台電腦 Chrome 網頁版 vs 下載版的 FPS、手部辨識次數 |
| `node test/gfx-test.cjs` | 顯示設定等級的單元測試（顯示晶片名稱 → 等級、升降規則），不用開 App |

結果（JSON、截圖）在 `test/out/`（不進 git）。量測數字與踩到的坑記在 `docs/experiments/DESKTOP_APP.md`。

## 已知限制

- **macOS 版還沒有在真的 Mac 上跑過**（這台是 Windows；打包交給 GitHub Actions）。要確認：ad-hoc 簽章開得起來、相機權限、獨顯切換、舊 Intel Mac 的顯示設定等級是否合適。
- Electron 45 需要 **macOS 12 以上**、Windows 10 以上。更舊的系統開不了（要支援得另外用舊版 Electron 打一個）。
- 沒有簽章：Windows SmartScreen、macOS Gatekeeper 第一次都會擋（見上面「安裝」）。
- 沒有自動更新：有新版只會提示，要自己下載安裝（存檔在設定資料夾，重裝不會不見）。
- 檔案大：Windows 安裝檔 241 MB、免安裝 zip 280 MB、安裝後 525 MB（Electron 本體約 300 MB＋遊戲 225 MB，其中高＋極高模型 145 MB）。
- 剛進模式的前幾秒比 Chrome 網頁版晚 4～5 秒到穩定的 FPS，原因還沒找到（`docs/experiments/DESKTOP_APP.md` 第 7 節）。

## 修改紀錄（由 Claude 協助修改）

- 2026-12-21：新增電腦下載版（`desktop/`），取代 `app/` 裡舊的 Electron 部分。Windows 版在這台電腦打包、安裝並跑過完整流程；macOS 版只寫好 workflow，尚未執行。量測與測試結果見 `docs/experiments/DESKTOP_APP.md` 第 6～10 節。已確認能開的連結：<https://thortsui.github.io/Hand-have-sword/>（網頁版）；GitHub Releases 的下載連結**尚未發佈**。
