# App 版建置紀錄（2026-12-15，遊戲 V0.3.13）

> **2026-12-21 更新：電腦版（Electron）已搬到 `desktop/`，這裡 `app/` 只剩 iPhone（Capacitor）。** `app/electron/`、`app/test/desktop-test.cjs`、`app-desktop.yml` 已移除；下面關於電腦版的內容是 V0.3.13～V0.3.14 當時的紀錄，留著對照。新的做法、比較與量測見 [`DESKTOP_APP.md`](DESKTOP_APP.md)。

使用者：「很可能是因為建模太大，額外製作 App 版的，也製作下載版的可以直接下載成 App，之後 App 我也要上架 App Store」。
決定：iPhone App（之後上架）＋電腦版（下載安裝）；Apple 帳號／Mac「再說」→ 先做好專案和自動打包，簽章上傳先不執行。
模型：App 內建低＋中，高／極高用 App 裡的「選畫質下載」下載後存在裝置。

使用方式、上架清單：`app/README.md`。

## 選型

| 平台 | 選擇 | 理由 |
|---|---|---|
| iPhone | Capacitor 8.7.1（SPM） | 網頁遊戲直接包；WKWebView 相機（iOS 14.3+）、`allowsInlineMediaPlayback` 預設 true（看過 `CAPBridgeViewController.swift`）；`WebViewDelegationHandler` 對自己的頁面直接 `.grant` 相機（不會在系統詢問之外再跳一次網頁詢問）；SPM 不需要 CocoaPods，Windows 上也能 `cap add ios`。Capacitor 9 要 Node 24（這台 Node 22）→ 固定 8。 |
| 電腦版 | Electron 45.7.0＋electron-builder 26.18.0 | 內建 Chromium＝網頁版測試用的引擎，MediaPipe GPU／Worker／OffscreenCanvas／wasm SIMD 確定可用。Tauri 在 macOS 是 WKWebView、Windows 是 WebView2，兩套行為要各測一次，相機權限也要各自處理；Tauri 安裝檔小（約 10 MB vs 146 MB），但遊戲本身 55 MB，差距不是關鍵。 |

## 架構

- `app/build.mjs`：根目錄 → `app/www/`（不進 git）。網頁版完全不動，App 的差異都是「複製時改寫」：
  - 所有複製的 .js／.html：`https://cdn.jsdelivr.net/`、`https://unpkg.com/`、`https://storage.googleapis.com/` → `/vendor/<網域>/`（根目錄絕對路徑；`app://game/`、`capacitor://localhost/` 都通）。外部檔第一次建置時下載到 `app/.cache/vendor/`。
  - index.html 額外：插入 `app-shim.js`；拿掉 Google Fonts 和 preconnect；`MP`／`MODEL`／`GMODEL` 改成 `location.origin + '/vendor/…'`（辨識 Worker 是 blob: 網址，相對路徑解析不了）；`import(MP)` → `import(MP + '/vision_bundle.mjs')`（CDN 給資料夾會自動回主檔，本地不會）。每條規則都檢查命中次數，index.html 改到對不上就建置失敗。
  - 模型：只帶 `lods.json` 的 l／m 兩級（44 個檔）。
- `app/src/app-shim.js`（App 轉接層，最先執行）：
  - `window.RUNE_APP`＝`ios`／`desktop`、`<html data-app>`。
  - 刪掉 `Navigator.prototype.serviceWorker` → 遊戲不註冊 SW。
  - `fetch` 包一層：`assets/` 底下 App 沒帶的檔 → `https://thortsui.github.io/Hand-have-sword/…`（GitHub Pages 有 `Access-Control-Allow-Origin: *`，實測）。
  - `window.caches` 換成假的：`rune-lod-v1` 存到 App 的檔案區（iPhone：Capacitor Filesystem `Library/Caches/rune-lod-v1/`；電腦版：`userData/store/rune-lod-v1/`，經 preload IPC 寫、`app://game/__store/…` 讀）；App 內建的檔一律回「已經有」，不重複存；其他快取（`rune-mp-v1` 等）不存。
- `app/electron/main.cjs`：自訂網址 `app://game`（standard＋secure＋fetch＋cors＋stream），自己給 MIME（.mjs／.wasm／.glb）、支援 HEAD；相機權限只給自己的頁面；F11 全螢幕；外部連結開系統瀏覽器；單一視窗。
- `app/ios/`：Capacitor 產生＋改 Info.plist（相機說明中文、`ITSAppUsesNonExemptEncryption=false`、隱藏狀態列、`UIRequiresFullScreen`）、最低 iOS 16.4、圖示／啟動畫面（`app/tools/make_ios_assets.py`）。
- GitHub Actions：`.github/workflows/app-ios.yml`、`app-desktop.yml`（只在 `app/**` 或 workflow 本身改動、`app-v*` 標籤、手動時跑）。GitHub Pages 是 legacy（main 根目錄）發佈，不受影響。

## 大小

| 項目 | 大小 |
|---|---|
| 低＋中模型（44 個 .glb） | 21.6 MB |
| MediaPipe：wasm（SIMD 版）9.4＋hand_landmarker.task 7.8＋其他 | 17.6 MB |
| 手勢模型 `assets/mp/gesture_recognizer.task.gz` | 6.3 MB |
| 遊戲程式 fx3d／index.html／其他 | 約 5.0 MB |
| 貼圖、圖示、three.js、連機程式庫 | 約 3.9 MB |
| **www/ 合計** | **55.1 MB**（zip 壓縮後 29.1 MB） |

- iPhone App 預估：下載大小約 **35 MB**（網頁檔壓縮後 29 MB＋Capacitor 原生部分約 3～6 MB），安裝後約 60～65 MB。目標 < 60 MB 下載 → 達成。實際數字要等 Actions 建置（Step Summary 會印 App.app 大小）或 App Store Connect 的「App 大小報告」。
- 拿掉的：`vision_wasm_nosimd_internal.*`（9.5 MB，只有不支援 wasm SIMD 才用；iOS 16.4+／Electron 都支援）、`gesture_recognizer.task` 原檔（8.4 MB，遊戲先讀 .gz 版）。
- 電腦版：Windows 安裝檔 `app/dist/RuneSword-0.3.13-win-x64.exe` **146 MB**（Electron 本體約 90 MB）；`app.asar` 54.7 MB。

## 坑

1. **Chromium 的 Cache Storage 不收自訂網址**：`app://` 頁面 `cache.put()` 丟「Request scheme 'app' is unsupported」→ 第一次測試下載高畫質失敗。改成 Electron 自己存檔（preload IPC）。iPhone 本來就決定不用 Cache Storage（`capacitor://` 一樣是自訂網址，同樣的限制很可能也有）。
2. **Resource Timing 不記自訂網址**：`performance.getEntriesByType('resource')` 看不到 `app://` 的請求 → 測試改看 main 的紀錄（`RUNE_LOG=1` 時印 `[GET]`／`[404]`）。
3. **MediaPipe 用 `console.error` 印 `INFO: Created TensorFlow Lite XNNPACK delegate`**：不是錯誤（網頁版也有），測試排除。
4. **找不到的本地檔要先判斷，不要真的去抓**：手勢模型快取查 `gesture_recognizer.task` 原檔（沒帶）→ 404 進 console。轉接層改成：不在 App 檔案清單上的自家網址直接回「沒有」。
5. **Capacitor CLI 9 要 Node 24**：npm 會默默裝 cli 8＋core 9（版本不配）→ 全部固定 8.7.1，Capacitor 相依放 devDependencies（不然 electron-builder 會把它們包進 asar）。
6. electron-builder 用命令列指定 target 時要一起給架構（`--win nsis --x64`、`--mac dmg --universal`），不然用打包機器的架構。

## 驗證（這台 Windows，打包後的 `dist/win-unpacked/RuneSword.exe`，`node app/test/desktop-test.cjs`）

全部 13 項通過：

| 項目 | 結果 |
|---|---|
| 開場：主程式載入、標題畫面 | ✔ V0.3.13 |
| App 旗標 | ✔ `RUNE_APP=desktop` |
| 不用 SW、安全網址 | ✔ |
| 斷網（擋掉所有 http/https）：MediaPipe 從 App 內建檔建好 | ✔ lib 31 ms、wasm 50 ms、model 123 ms、create 282 ms |
| 斷網＋低：模型從 App 讀 | ✔ 21 個 .glb，全部 `/assets/models/…_l.glb` |
| 鏡頭 | ✔ 拿到筆電鏡頭「USB2.0 HD UVC WebCam」640×480；選鏡頭清單 6 個都有名稱 |
| 斷網：切到「中」（標題的畫質選單）→ 重新載入不當掉 | ✔ 中的模型全部從 App 讀 |
| 選畫質畫面：低／中顯示「已下載」 | ✔ 低「已下載」、中「目前」、高 55 MB、極高 77 MB |
| 下載「高」（GitHub Pages）→ 自動重新載入套用 | ✔（約 5 秒） |
| 高的模型存進 App 檔案區 | ✔ 22 個 |
| 斷網重開＋高 | ✔ 42 次從 `__store` 讀、沒有任何連外 |
| console 錯誤 | ✔ 0 |
| 404 | ✔ 0 |

沒測的：NSIS 安裝檔本身的安裝流程（內容跟 win-unpacked 相同，安裝會建捷徑和解除安裝項，沒有在使用者電腦上裝）；macOS 版（交給 Actions）；iPhone（Windows 不能建置；推上去後看 Actions 模擬器建置；實機要 Mac 或 TestFlight）。

## 之後

- 推上 GitHub → 看 Actions「App（iPhone）」模擬器建置、「App（電腦版）」Windows＋macOS 打包結果。
- 使用者準備 Apple Developer 帳號 → 設 4 個 Secrets → 手動執行 workflow → TestFlight 實機測。
- 1024 的 App 圖示原圖；App Store 截圖；審核備註（4.2 最低功能、沒有相機時怎麼玩）。

## GitHub Actions 第一次結果（2026-12-15，V0.3.14 c825456）
| workflow | run | 結果 |
|---|---|---|
| App（電腦版） | 49555988604 | Windows 成功；macOS 第一次「The job was not acquired by Runner」（GitHub 雲端 Mac 容量不足）→ 重跑成功 |
| App（iPhone） | 49555988527（push 觸發）×3 次 | 都是排不到雲端 Mac、15 分鐘後取消，不是程式錯誤 |
| App（iPhone） | 49566111331（手動觸發） | **成功**：不簽章的模擬器建置通過 |
- 坑：macos-15（arm64）雲端機器常排不到；失敗時看 annotation 是不是「not acquired by Runner」，是的話直接重跑或手動 `gh workflow run app-ios.yml`。
