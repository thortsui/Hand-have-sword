# 手出法隨 App 版（iPhone＋電腦版，原名符文劍）

## 🎮 立即遊玩

### 👉 **[https://thortsui.github.io/Hand-have-sword/](https://thortsui.github.io/Hand-have-sword/)** 👈

網頁版用手機或電腦的瀏覽器直接打開就能玩；這個資料夾是「下載安裝」的 App 版（iPhone App、Windows／macOS 電腦版）。

---

## 架構

```
repo 根目錄（網頁版，GitHub Pages 直接發佈；App 版不改它）
  index.html、fx3d/、net.js、assets/…
        │  node app/build.mjs（複製＋改寫）
        ▼
app/www/（App 版共用的網頁檔，不進 git）
  ├─ 遊戲程式（原樣複製；外部 CDN 網址改成 App 裡的 /vendor/…）
  ├─ 低＋中畫質模型（assets/models/lods.json 的 l／m 兩級，44 個檔、21.6 MB）
  ├─ vendor/：three.js、MediaPipe 辨識程式（wasm）＋手部模型、peerjs／mqtt／qrcode（離線可玩）
  └─ app-shim.js：App 轉接層（插在 index.html 最前面）
        │
        ├─ npx cap sync ios → app/ios/（Capacitor，Xcode 專案）→ iPhone App
        └─ electron-builder → app/dist/（Electron）→ Windows .exe／macOS .dmg
```

- **網頁版、App 共用同一份遊戲程式**：App 需要的差異都在 `build.mjs` 複製時改寫（網址換成本地檔），或在 `src/app-shim.js` 處理；根目錄的 `index.html` 一個字都不用改。
- **App 旗標**：遊戲裡 `window.RUNE_APP` 是 `'ios'`／`'desktop'`（網頁版沒有這個變數），`<html data-app="ios">` 可以拿來寫只給 App 的樣式。
- **高／極高畫質**：App 不內建，玩家在 App 裡的「選畫質下載」畫面下載（從 GitHub Pages 抓）。
  - iPhone：存在 App 的檔案區 `Library/Caches/rune-lod-v1/`（Capacitor Filesystem）。WKWebView 的 Cache Storage 在 `capacitor://` 網址下沒有保證，所以不用；系統空間不足時 iOS 可能清掉這個資料夾，遊戲會發現「沒下載過」再讓玩家重新下載（不會壞）。
  - 電腦版：存在 `userData/store/rune-lod-v1/`（Windows 是 `%APPDATA%\RuneSword\store\`）。Chromium 的 Cache Storage 不收自訂網址 `app://`，所以由 Electron 自己存檔。
  - 內建的低／中模型在選畫質畫面直接顯示「已下載」，不會再複製一份。
- **Service Worker**：App 裡關掉（檔案本來就在裝置上）。

## 為什麼這樣選

| 平台 | 選擇 | 理由 |
|---|---|---|
| iPhone | **Capacitor 8**（SPM，不用 CocoaPods） | 網頁遊戲直接包成原生 App；WKWebView 支援相機（iOS 14.3+，`allowsInlineMediaPlayback` Capacitor 預設開）、WebGL2、WebAssembly SIMD；Capacitor 會自動允許自己頁面的相機（不會跳兩次詢問）；可上架 App Store。 |
| 電腦版 | **Electron 45**（不選 Tauri） | 內建 Chromium＝跟網頁版在 Chrome 上測過的引擎完全一樣（WebGL、MediaPipe GPU、Worker 裡的 OffscreenCanvas、wasm SIMD 都確定能用）。Tauri 在 macOS 用系統的 WKWebView、Windows 用 WebView2，兩邊行為不同，相機權限和 GPU 辨識都要再各自測；檔案小很多是優點，但這個遊戲本身就 50 MB 以上，差異沒那麼重要。 |

## 建置

需要：Node.js 22（Capacitor 9 要 Node 24，所以固定用 Capacitor 8）。

```bash
cd app
npm install                 # 只裝在 app/node_modules，不用全域安裝
node build.mjs              # 產生 www/，印出內建資源大小（也寫進 www-size.json）
```

### 電腦版

```bash
npm run desktop:start       # 開發用：直接開 Electron
npm run desktop:dist:win    # Windows 安裝檔 → dist/RuneSword-<版本>-win-x64.exe（這台 Windows 就能打包）
npm run desktop:dist:mac    # macOS .dmg（要在 Mac 上，或交給 GitHub Actions）
```

- 測試：`node test/desktop-test.cjs`（開打包好的 `dist/win-unpacked/RuneSword.exe`；`--dev` 改用開發版；`--skip-high` 不測下載高畫質）。
  會測：開場、App 旗標、斷網開啟（低／中）、MediaPipe 從 App 內建檔建好、鏡頭、切畫質、下載「高」後斷網重開、console 錯誤、404。結果寫在 `test/out/`。
- 快捷鍵：F11（macOS 也可以 Ctrl+Cmd+F）全螢幕；Ctrl+Shift+F12 開發者工具。
- 測試用參數：`RuneSword.exe --rune-query="q=mid&qpick=1"`（加在遊戲網址後面）、`--rune-devtools`。

### iPhone

iOS 只能在 Mac 上建置。沒有 Mac：推上 GitHub 後由 Actions（macOS 機器）自動做「不簽章的模擬器建置」確認能編譯。

```bash
npm run ios:sync            # build.mjs ＋ npx cap sync ios
npx cap open ios            # （Mac）用 Xcode 打開，接 iPhone 實機測試
```

- 最低版本 iOS 16.4（遊戲本來就要求；WebAssembly SIMD、DecompressionStream）。
- iOS 專案的改動（都在 `ios/App/App/` 底下，會進 git）：
  - `Info.plist`：相機用途說明（`NSCameraUsageDescription`，中文）、`ITSAppUsesNonExemptEncryption=false`（不用每次回答出口加密問題）、隱藏狀態列、全螢幕。
  - `project.pbxproj`：最低版本 16.4；`MARKETING_VERSION` 由 `build.mjs` 跟遊戲版本同步（V0.3.13 → 0.3.13）。
  - App 圖示、啟動畫面：`python tools/make_ios_assets.py` 產生（目前用 512 的圖放大成 1024，**有 1024 原圖時請換**）。

## GitHub Actions

| 檔案 | 什麼時候跑 | 做什麼 |
|---|---|---|
| `.github/workflows/app-ios.yml` | 推送 `app/**`、打 `app-v*` 標籤、手動 | 模擬器建置（不簽章）→ Artifacts；有 Secrets 時另外簽章上傳 TestFlight（只在打標籤或手動執行時） |
| `.github/workflows/app-desktop.yml` | 同上 | Windows .exe＋macOS .dmg → Artifacts；打 `app-v*` 標籤時發佈到 GitHub Releases |

網頁版的 GitHub Pages 發佈方式（main 分支根目錄）完全不受影響。

發佈電腦版給玩家下載：`git tag app-v0.3.13 && git push origin app-v0.3.13` → Releases 頁面出現安裝檔。

## 上架 App Store：使用者要準備的清單

1. **Apple Developer Program**：US$99／年（個人或公司；公司要 D-U-N-S 編號）。<https://developer.apple.com/programs/>
2. **Mac**：不一定要有。簽章和上傳可以全部交給 GitHub Actions（下面的 Secrets）。但第一次建議用 Mac＋Xcode 實機測一次。
3. **App ID／Bundle ID**：建議 `io.github.thortsui.runesword`（已經寫在 `capacitor.config.json` 和 Xcode 專案；要改的話兩邊一起改）。在 developer.apple.com → Identifiers 建立（自動簽章時 Xcode 也會自己建）。
4. **App Store Connect 建 App**：<https://appstoreconnect.apple.com> → 我的 App → ＋ 新增 App：平台 iOS、名稱「手出法隨」（名稱全世界不能重複，被用掉就換，例如「手出法隨：手勢魔法」）、主要語言 繁體中文、Bundle ID 選上面那個、SKU 隨便填（例如 runesword）。
5. **隱私權政策網址**（必填）：`https://thortsui.github.io/Hand-have-sword/privacy.html`（已經做好，推上 main 後就能開）。
6. **App 隱私（營養標籤）**：選「不收集資料」（相機影像只在裝置上辨識、不上傳；沒有帳號、廣告、分析）。
7. **截圖**（必填）：
   - iPhone 6.9 吋：1320×2868 或 1290×2796（直）／2868×1320（橫），至少 1 張、最多 10 張。6.5 吋（1284×2778 或 1242×2688）可以省略（會用 6.9 吋縮）。
   - 如果支援 iPad（目前專案有勾 iPad）：iPad 13 吋 2064×2752 或 2048×2732。**不想做 iPad 截圖**就在 Xcode 把 Targeted Device Family 改成只有 iPhone（`TARGETED_DEVICE_FAMILY = 1`）。
8. **年齡分級**：問卷照實填。有「卡通或奇幻暴力（輕微／不頻繁）」（打怪物）→ 大概是 9+；多人連機若有文字聊天要勾「使用者生成內容」（目前沒有聊天就不用）。
9. **其他欄位**：副標題、描述、關鍵字、支援網址（可以填 GitHub 專案頁）、類別（遊戲 → 動作／冒險）、版權（例如 2026 thortsui）。
10. **審核注意事項**（App Review 的備註欄寫清楚）：
    - **4.2 最低功能**：Apple 會退「只是把網站包起來」的 App。要強調：遊戲全部內建、離線可玩、用相機做手勢辨識（原生相機權限）、高畫質模型下載存在裝置上。建議 App 版再多一點原生的東西（例如觸覺回饋、Game Center 排行榜）會更穩。
    - **相機用途**：審核員可能沒辦法比手勢 → 在備註寫「沒有相機也能用觸控模式玩：開始遊戲 → …」，並附一段示範影片連結（YouTube 不公開影片即可）。
    - **2.1 完整性**：送審前用 TestFlight 實機跑過：第一次開、拒絕相機權限、斷網開、下載高畫質、切畫質。
    - **連機**：用到公開的 MQTT／PeerJS 伺服器，審核時若伺服器連不上要能正常顯示錯誤，不能當掉。
11. **GitHub Secrets**（Settings → Secrets and variables → Actions → New repository secret；**請自己輸入，不要貼給任何人**）：

    | 名稱 | 內容 | 哪裡拿 |
    |---|---|---|
    | `APPLE_TEAM_ID` | 10 碼的 Team ID | developer.apple.com → Membership |
    | `ASC_KEY_ID` | API 金鑰 ID | App Store Connect → 使用者與存取權限 → 整合 → App Store Connect API → 產生金鑰（角色選「管理」Admin，雲端簽章需要） |
    | `ASC_ISSUER_ID` | Issuer ID（UUID） | 同一頁上方 |
    | `ASC_KEY_P8` | 下載的 `AuthKey_XXXX.p8` 檔案的**全部文字內容** | 同一頁，只能下載一次，請存好 |

    設好之後：Actions → App（iPhone）→ Run workflow（或打 `app-v*` 標籤）→ 自動簽章、上傳 → 到 App Store Connect 的 TestFlight 等處理完成（約 10～30 分鐘）→ 送審。

    電腦版簽章（可選，沒有就是未簽章版本，玩家第一次開會看到警告）：
    - Windows：`WIN_CSC_LINK`（程式碼簽章憑證 .pfx 轉 base64）、`WIN_CSC_KEY_PASSWORD`。
    - macOS：`MAC_CSC_LINK`（Developer ID Application 憑證 .p12 轉 base64）、`MAC_CSC_KEY_PASSWORD`；要公證再加 `APPLE_API_KEY_P8`（可以跟 `ASC_KEY_P8` 同一個 .p8 內容）＋上面的 `ASC_KEY_ID`、`ASC_ISSUER_ID`。

## 已知限制／待辦

- iPhone 只做到「模擬器能編譯」，**還沒在 iPhone 實機測過**（需要 Mac 或 TestFlight）。要實測：相機、MediaPipe GPU 辨識速度、高畫質下載存檔、記憶體（高／極高畫質在 iPhone 上本來就有記憶體上限的問題，見 `docs/experiments/QUALITY_SWITCH_CRASH.md`）。
- 高／極高模型是從 GitHub Pages 抓「目前線上版本」的檔：App 版本比網頁舊很多時，模型可能跟 App 裡的程式對不上 → 上架後網頁版大改模型時，要一起出新版 App。
- App 圖示是 512 放大到 1024，需要 1024 原圖。
- 標題字型：App 不連 Google Fonts，用系統內建的襯線字（iPhone／Mac 是宋體、Windows 是新細明體類），跟網頁版的 Noto Serif TC 略有差別。
- 不帶 `vision_wasm_nosimd_internal.*`（不支援 WebAssembly SIMD 的舊環境才用；iOS 16.4+／Electron 都支援）。
- Windows 安裝檔未簽章：SmartScreen 會跳警告（其他資訊 → 仍要執行）。

詳細的選型、大小、坑、驗證結果：`docs/experiments/APP_BUILD.md`。

## 修改紀錄（由 Claude 協助修改）

- 2026-12-15：新增 App 版（app/）：Capacitor iPhone 專案、Electron 電腦版、`build.mjs` 建置、App 轉接層、GitHub Actions 兩個 workflow、`privacy.html` 隱私權政策。電腦版在這台 Windows 打包並實測（結果見 `docs/experiments/APP_BUILD.md`）；iPhone 只能等推上 GitHub 後看 Actions 模擬器建置結果。已確認能開的連結：<https://thortsui.github.io/Hand-have-sword/>（網頁版）；`privacy.html` 要推上 main 後才會有網址。
