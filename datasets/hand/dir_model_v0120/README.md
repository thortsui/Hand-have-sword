# dir_model_v0120：方向小模型訓練資料（5,449＋8,718 筆）

- 日期：2026-12-04　遊戲版本：V0.1.20
- 檔案：
  - `dd.jsonl.gz`：5,449 行（第一批）。原始 `dgx:~/projects/hand-variants-test/data/dd/dd-0.jsonl`～`dd-7.jsonl`（8 份平行跑、不同亂數種子），依序接起來：675、679、680、660、697、682、677、699 行。
  - `dd2.jsonl.gz`：8,718 行（第二批，同一個腳本再跑一次）。原始 `data/dd2/dd-0～7.jsonl`：1072、1077、1092、1110、1137、1063、1082、1085 行。
- 用途：方向小模型（105 → 128 → 128 → 6）估「掌心朝哪」和「食指指哪」（3D 單位向量，含往鏡頭前後，補 MediaPipe 深度不準）。訓練腳本 `tests/train-dir/train.py`。
  - **上線的 `dir-model.json`（V0.1.20 起）**：用 `data/dd-snap/`＝第一批跑到一半的快照，共 4,548 筆（train 3,790、val 758；驗證集掌心誤差中位數 9.17°、食指 7.5°）。快照就是 dd 每一份的前幾行：dd-0～7 各取前 568、573、564、552、584、567、569、571 行，可以從 `dd.jsonl.gz` 還原。
  - `dd`＋`dd2` 全部（13,266 筆）訓練的 `dir-model-next.json` 只在 DGX（`data/dir-model-next.json`），沒有上線。
- 紀錄：`tests/direction-results.md`、README V0.1.20。

## 怎麼產生的

`node tests/gen-dir-data.js <port> <筆數> <亂數種子> <輸出.jsonl>`（DGX Docker 裡跑）：
1. 手勢：30% open、15% point、15% gun、10% sword，其餘從 3D 手的全部手勢（`POSES`）隨機挑。
2. 隨機手形（同 finger_model_v0119）；隨機角度 rx ±70°、ry ±80°（20% 手背朝鏡頭 180±50°）、rz ±150°，位置 x ±7 cm、y −5～4 cm、z −4～6 cm。
3. 餵 4 張畫面，取遊戲 `dirFeat()` 特徵；標準答案從 3D 手的骨頭算。

## 欄位

| 欄位 | 意思 |
|---|---|
| `x` | 105 個特徵（`index.html` 的 `dirFeat()`）：前 42 個＝21 個關節（MediaPipe 編號順序）在畫面上的 (x, y)，減手腕、除以畫面上手腕～中指根距離；後 63 個＝遊戲 3D 骨架 21 個關節 (x, y, z)，減手腕、除以手腕～中指根距離。左手時 x 取負號（模型只學右手）。 |
| `palm` | 真的掌心方向，3D 單位向量 |
| `idx` | 真的食指方向（食指根 → 指尖），3D 單位向量（訓練只用食指伸直的手勢：open、point、gun、sword、v、rock、three、four） |
| `pose` | 3D 手擺的手勢名 |
| `chi` | 遊戲記住的左右手值（正＝右手，負＝左手） |
| `hd` | MediaPipe 判斷的左右手（`Right`／`Left`） |
| `shape`、`ang` | 3D 手形、角度（見上層 README） |

座標：遊戲畫面座標，x 畫面右、y 上、z 朝鏡頭；畫面跟前鏡頭一樣左右鏡像。
