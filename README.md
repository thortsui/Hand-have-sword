# 符文劍（Hand-have-sword）

## 🎮 立即遊玩

### 👉 **[https://thortsui.github.io/Hand-have-sword/](https://thortsui.github.io/Hand-have-sword/)** 👈

用 MR 眼鏡或手機的瀏覽器直接開這個網址，不用下載。

一手握拳、另一手比劍指從拳頭往前滑，滑到哪裡，半透明、寫滿符文的金色光劍就長到哪裡；張開握拳的手，劍就消散。

- **MR 模式**：Quest 等 MR 眼鏡的瀏覽器開網址 → 放下手把 → 按「進入 MR」（用眼鏡內建手部追蹤）。
- **手機鏡頭模式**：iPhone／Android 用 Safari 或 Chrome 開網址 → 把手機立好、兩手入鏡 → 按「手機鏡頭模式」並允許相機（用 MediaPipe）。
- **預覽**：其他瀏覽器會看到劍自動擺動、反覆成形。

單一檔案 `index.html`，沒有建置步驟。必須用 https 網址開啟，鏡頭與 MR 才能使用。網址加 `?sim` 會開啟測試介面 `window.__sim`。

完整規格見 [符文劍 MR／手機 規格書](https://claude.ai/artifact/VTDnrztyzmB7JcZ2tvABnn)。

## 修改紀錄（由 Claude 協助修改）

- 2026-11-29：依規格書重建 `index.html`（MR 模式、手機鏡頭模式、預覽、`?sim` 測試介面）。在本機無頭 Chrome 用模擬手部資料驗證：拔劍到 0.40 m 時 reveal 0.41、放開後維持長度、貼回劍身延伸到 0.70 m 時 reveal 0.785、滑過劍尖時最多 1、張開握拳的手後 7 幀開始消散並回到 idle。修正一個問題：放開劍指後、去抖動還沒解除的幾幀內，劍的方向會跟著遠處的手轉。現在方向也只在本幀原始判定仍是劍指時更新。
- 2026-11-29：推上 GitHub 並開啟 GitHub Pages。倉庫 Website 欄位與 README「🎮 立即遊玩」都填入 https://thortsui.github.io/Hand-have-sword/ ，已確認能打開（HTTP 200），線上版的 `?sim` 測試也重跑過，結果相同。
