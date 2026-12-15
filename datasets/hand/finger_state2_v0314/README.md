# finger_state2_v0314：手指判斷方法研究（4,896＋1,024 題，含 21 關節原始座標）

- 日期：2026-12-15　遊戲版本：V0.3.13（V0.3.14 手指判斷方法研究的前置資料）
- 檔案：
  - `A-full.jsonl.gz`：A 完整姿勢 4,896 題＝4,608 題組合＋288 題開局校正（偵測到手 4,835 題）
  - `B-half.jsonl.gz`：B 半彎邊界 1,024 題
  - `gen/run.sh`：DGX 上跑的設定；`gen/finger-state-test2.js`：產生腳本當時的版本（專案裡的 `tests/finger-state-test2.js` 跟 V0.3.14 一起提交）
- 原始檔：DGX `~/projects/hand-variants-test/data/fs2/A-*.jsonl`、`B-*.jsonl`（依角度分 4 份：0,1／2,3／4,5／6,7，本資料依這個順序接起來）；本機打包 `docs/experiments/finger_state2/fs2_AB.tgz`。
- 用途：所有「每指伸直／彎曲」判斷方法都用這份資料在電腦上離線算（`tests/finger-methods-report.py`），不用重跑瀏覽器；也可以直接拿 21 關節座標訓練每指分類器（標準答案＝3D 手擺的姿勢）。結果寫在 `docs/experiments/FINGER_METHODS_V0314.md`（V0.3.14 上版時提交）。

## 怎麼產生的

題目跟 [finger_state_v0312](../finger_state_v0312/) 完全一樣（同樣的 3 手形 × 左右手 × 8 角度 × 3 距離 × 32 組合；B 半彎 25%／40%），每題 6 張畫面。多了：
- 每個條件（手形 × 左右手 × 角度 × 距離）先做兩題「開局校正」：`cal=open`（張開手掌）、`cal=fist`（握拳），讓方法可以用玩家自己的張開／握拳當基準。
- 存最後一張畫面 MediaPipe 的 21 個關節原始輸出，和遊戲裡這隻手的 21 個關節。

## 欄位

前面的欄位跟 finger_state_v0312 一樣（`ver`、`shape`、`hand`、`ang`、`dist`、`imp`、`combo`、`bits`、`f5s`），另外：

| 欄位 | 意思 |
|---|---|
| `combo` | 0～31，或校正題 `"open"`／`"fist"` |
| `cal` | 校正題是 `"open"`／`"fist"`，一般題 `null` |
| `bits` | 標準答案 [拇, 食, 中, 無名, 小]，1＝伸直；校正題 open＝全 1、fist＝全 0 |
| `last.f5`、`trO`、`latT`、`reach`、`pips`、`thumbX`、`ps`、`hd` | 同 finger_state_v0312 |
| `last.tipR` | 食～小 指尖離掌心距離÷手長（`trO` 的其中一種算法） |
| `last.sums` | 食～小 三個關節彎曲角總和（度） |
| `last.dors` | 遊戲估的手背朝鏡頭程度（0～1） |
| `last.gj` | 遊戲裡這隻手 21 個關節（`h.get`，畫面／場景座標，公尺），MediaPipe 編號順序，[x, y, z] |
| `last.gc` | 遊戲裡這隻手 21 個關節（`h.cget`，3D 骨架，公尺，原點約在手掌） |
| `raw.lm` | MediaPipe 最後一張畫面 21 個關節：x、y 是畫面位置（0～1，640×480 未鏡像），z 是相對手腕的深度（同 x 的比例） |
| `raw.wl` | MediaPipe 21 個關節的 3D 世界座標（公尺，原點約在手掌中心） |
| `raw.hd` | MediaPipe 判斷的左右手 |

沒偵測到手時 `last`、`raw` 是 `null`。關節編號見上層 README。
