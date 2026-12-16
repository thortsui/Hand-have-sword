# 手部訓練資料集（手出法隨，原名符文劍）

《手出法隨》手勢辨識研究用的訓練／測試資料。**全部是 3D 測試手（`tests/hand-rig.html`）產生的**：3D 手擺好姿勢 → 畫成畫面 → 真的 MediaPipe（遊戲同一版 GestureRecognizer，簡稱 gr）→ 遊戲算特徵。標準答案來自 3D 手自己的關節角度／骨頭方向，不是 MediaPipe。沒有真人照片、沒有個人資料。

整理日期：2026-12-15。資料檔都是 gzip 壓縮的 JSON Lines（一行一筆），用 `gzip -dc 檔名 | head` 或 Python `gzip.open(f, 'rt', encoding='utf-8')` 讀。

| 資料集 | 筆數 | 大小（gz） | 產生日期 | 遊戲版本 | 用途 | 說明 |
|---|---|---|---|---|---|---|
| [finger_model_v0119](finger_model_v0119/) | 7,544 | 2.3 MB | 2026-12-04 | V0.1.19 | 手指小模型（每指 伸直／半彎／全彎）訓練 | 71 個特徵＋5 指標籤；隨機手形、角度、手指狀態 |
| [dir_model_v0120](dir_model_v0120/) | 5,449＋8,718 | 6.0 MB | 2026-12-04 | V0.1.20 | 方向小模型（掌心方向、食指方向）訓練，`dir-model.json` | 105 個特徵＋真的掌心／食指 3D 單位向量 |
| [finger_state_v0312](finger_state_v0312/) | 4,608＋1,024 | 0.2 MB | 2026-12-14 | V0.3.11 | 每指伸直／彎曲判斷可靠度測試（自訂手勢前置實驗） | 32 種五指組合 × 手形 × 左右手 × 8 角度 × 3 距離；遊戲每指伸直度 F5 |
| [finger_state2_v0314](finger_state2_v0314/) | 4,896＋1,024 | 3.6 MB | 2026-12-15 | V0.3.13 | 手指判斷方法研究（V0.3.14 前置） | 同上的題目，多存 MediaPipe 21 關節原始座標、遊戲 21 關節、開局校正題 |
| [finger_state3_v0316](finger_state3_v0316/) | 8,000＋1,600 | 16.4 MB | 2026-12-16 | V0.3.13（判斷程式同 V0.3.14） | 手指判斷第三批：補半彎重訓 5l（`docs/experiments/FINGER_METHODS3_V0314.md`） | 隨機抽題：8 手形、8 角度＋抖動（手轉 45° 兩倍）、每指彎曲量 0／0.2～0.4／0.6～0.8／1；H 訓練池＋T 半彎測試（不進訓練）；每張畫面的 21 點、內建手勢分數 |

總大小約 28.6 MB（含說明、產生腳本）。

## 共通說明

- **關節編號（MediaPipe 21 點）**：0 手腕；1～4 拇指（CMC、MCP、IP、指尖）；5～8 食指（MCP 指根、PIP、DIP、指尖）；9～12 中指；13～16 無名指；17～20 小指。遊戲裡的名字：`wrist`、`thumb-metacarpal`、`thumb-phalanx-proximal`、`thumb-phalanx-distal`、`thumb-tip`、`<index|middle|ring|pinky>-finger-phalanx-proximal／-phalanx-intermediate／-phalanx-distal／-tip`（依序對應上面的編號）。
- **手指順序**：五指陣列一律 [拇, 食, 中, 無名, 小]；四指陣列（`trO`、`reach` 等）是 [食, 中, 無名, 小]。
- **3D 手形參數**（`shape`）：`finger` 手指長度倍率、`palmW` 手掌寬、`palmL` 手掌長、`thumb` 拇指長、`thick` 手指粗、`size` 整隻手大小，都是相對標準手的倍率。
- **角度**（`ang`）：`rx` 往前／後倒、`ry` 左右轉（180 附近＝手背朝鏡頭）、`rz` 平面轉，單位度；`x`、`y`、`z` 手的位置偏移（公尺，z 正＝靠近鏡頭）。
- 產生環境：DGX（`dgx:~/projects/hand-variants-test`，Docker 裡的 headless Chromium＋SwiftShader，只用 CPU），畫面 640×480。

## 沒有收進來的資料

- **骨骼修正模型（handfix，V0.1.36）的資料**：`dgx:~/projects/hand-variants-test/data/hf/`（訓練 16 萬筆左右，92 MB）、`hf-try/`。這份是用公開真手照片資料集 **FreiHAND** 產生的（照片上的 MediaPipe 關節 vs 資料集標註的真關節），來源是真人照片、授權只限非商用研究，不適合放進公開 repo；原始 FreiHAND 也在 `data/freihand/`（13 GB）。產生／訓練腳本：`tests/train-handfix/gen.js`、`train.py`。
- 手勢整批回歸測試（`tests/run-hand-variants.js`、`hv-*.json`、`reg*/`、`dir*/`、`imp-*/` 等）：是測試結果，不是訓練資料；摘要在 `tests/hand-variants-results.md`、`tests/direction-results.md`。
- `dd-snap/`：`dir_model_v0120/dd.jsonl.gz` 的前半段快照（重複），見該資料夾說明。
