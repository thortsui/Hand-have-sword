# 迷你手部模型接進遊戲：設定「辨識模型」（2026-12-20，分支 mini-hand-select）

> 2026-12-21（V0.3.46 合併進 batch-1220）：第三個選項原名「省電版」，跟「手部辨識」既有的「省電」（辨識頻率）撞名 → 使用者選「改名輕量版」。顯示文字、註解、文件、測試都改成「輕量版」；選項值 `lite`、網址 `?hm=lite`、`SETTINGS.handModel` 存的值不變（舊設定照樣能讀）。`setting.png` 是改名前的截圖（上面還寫省電版）。

使用者決定：「接進遊戲但可自選」（真人照片驗收結論見 `docs/experiments/mini_r4_realphoto/RESULT.md`，分支 mini-r4）。

## 做了什麼

- 模型檔（DGX `~/projects/mini-hand-model/out/`，檔名的 `+` 改成 `-`，只放 gzip 那份，跟原版 `gesture_recognizer.task.gz` 同一套）：
  | 選項 | 檔案 | 原始大小 | gzip |
  |---|---|---|---|
  | 新版（預設）＝Ab_r1 關節＋原版找手掌 | `assets/mp/gesture_recognizer_mini-Ab_r1-op.task.gz` | 4,480,384 | 4,093,241 |
  | 輕量版＝As_r2 關節＋原版找手掌 | `assets/mp/gesture_recognizer_mini-As_r2-op.task.gz` | 3,751,712 | 3,417,244 |
  | 原版（MediaPipe） | `assets/mp/gesture_recognizer.task.gz`（不變） | 8,373,440 | 6,324,487 |
- 下載／快取：跟原版一樣由遊戲頁存在 Cache Storage `rune-mp-v1`（快取名字＝不含 .gz 的網址）；Service Worker 不經手（沒帶 ?v=）。App 版（app/build.mjs）整個 `assets/mp` 都會帶進去。
- 只下載選到的那一個：開頁提早下載（mpEarly）、prepDetector 都改成照 `hmLv()`。迷你版下載失敗或瀏覽器不能解壓 gzip → 退回原版（`HMS.fell`）。
- 設定「手部辨識」底下加「辨識模型」：新版（預設）／原版（MediaPipe）／輕量版，存在 `SETTINGS.handModel`（localStorage `runeSettings`）。網址 `?hm=mini|orig|lite` 測試用（不存）。
- 切換不用重整：`hmApply()` 下載新模型 → `wkReset()` 收掉 Worker（不記成壞掉）、關掉主執行緒和「遠方的手」辨識器 → 照第一次載入的流程重建（確認過 Worker 的裝置直接建在 Worker）。重建期間（幾秒）暫時沒有辨識結果。
- `tests/run-hand-variants.js` 加環境變數 `TASK`（換掉測試頁下載的手勢模型檔，.gz 也可以）。

## 測試（DGX Docker，hand-variants-test:1.58.2）

- `tests/mini-model-select-test.js`：16／16（預設新版、只下載新版、遊戲中切原版生效、localStorage 保留、重開還是原版而且沒下載新版、切輕量版／切回新版、pageerror 0、console 錯誤 0）。
- 512 題（`tests/run-hand-variants.js`，8 手形 × 8 角度 × 8 手勢，用 `TASK` 換模型；DGX 一次一個模型、手形 2 個同時跑，`~/projects/hand-variants-test/minisel-hv.sh`）：
  | 模型 | 認對 | 沒偵測到 | MediaPipe 關節誤差中位數（px） |
  |---|---|---|---|
  | 原版 | 473／512 | 4 | 20.0 |
  | **新版 Ab_r1＋原版找手掌** | **499／512（+26）** | 0 | 18.5 |
  | 輕量版 As_r2＋原版找手掌 | 478／512（+5） | 0 | 21.1 |
  - 各手勢（每種 64 題）原版／新版／輕量版：張開 64/63/62、握拳 57/64/64、火訣 61/63/61、比一 59/62/61、四 57/62/55、三 59/62/55、雷訣 52/59/60、讚 64/64/60。
  - 注意：512 題的 3D 假手跟迷你模型的訓練資料是同一個假手模型（`mini_hand_model/TRAINING.md` 的洩漏提醒），新版 +26 題偏樂觀；真人照片（沒訓練過的 1800 張）是 +2.7 點。

![設定項](setting.png)
