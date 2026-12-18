# 專屬迷你手部模型：怎麼訓練、怎麼壓縮（深度研究，2026-12-18）

使用者：「模型的部分……以大模型去帶小模型的形式去訓練出專屬屬於我的更小的迷你模型，這樣手機也可以輕鬆地跑動它。先深度研究如何訓練？如何壓縮 AI 模型」。

**這份只有研究和計畫，沒有訓練、沒有改遊戲。** 一頁版的執行計畫和選擇題在同資料夾的 `PLAN.md`。

標示規則：

- 【實測】＝這次或專案以前真的量到的數字（附出處）。
- 【來源】＝網路上查到的，附連結。
- 【估計】＝沒有來源、用推算的，只能當量級參考。
- 【沒查到】【不確定】＝照實寫。

---

## 0. 結論（先講）

1. **現在的模型其實不大，貴在「每張畫面跑兩個各 3.3 億次乘加的網路」。** 這次把遊戲用的 `gesture_recognizer.task` 拆開量：找手掌 113 萬參數／3.37 億次乘加（192×192），21 點關節 272 萬參數／3.31 億次乘加（224×224，每隻手一次），手勢分類兩個小網路合計 13.5 萬參數／約 10 萬次乘加（可以忽略）【實測，見 1.1】。
2. **蒸餾可行，而且「老師」最適合的就是現在這個 MediaPipe 本身**，不是更大的學術模型。理由：(a) 授權乾淨（Apache-2.0）；(b) 遊戲的手勢門檻、方向小模型全部是照 MediaPipe 的輸出調的——V0.1.36 的骨骼修正模型已經證明「關節變準，手勢反而少對幾題」；(c) 它能輸出遊戲需要的全部東西（21 點 2D＋深度、world landmarks、左右手、有沒有手），更大的模型（RTMPose、WiLoR、FAH、Sapiens）格式不同，而且權重幾乎都是「只限非商用」。
3. **學生模型的合理目標：關節網路乘加量降到 1/8～1/12（約 2,500～4,500 萬次）、參數 60～90 萬、檔案 1.2～1.8 MB（float16）**【估計】。找手掌的網路也可以用同樣方法瘦到約 1/4。
4. **最省事的部署路線是「塞回 MediaPipe 的 .task」**：MediaPipe 的原始碼是照「輸出張量的順序」讀模型，輸入大小從模型讀【來源】，所以只要學生模型的輸入輸出格式跟原本的一樣，遊戲程式幾乎不用改，手勢分類、追蹤、Worker 全部沿用。**但這條路沒有人公開寫過成功案例【沒查到】，要先花半天做實驗確認。**
5. **最大的未知是「iPhone 上現在到底花多久、瓶頸在哪」**。專案裡所有毫秒數都是 DGX（沒有顯示卡，WebGL 用 CPU 模擬）量的，實機一次都沒量過。所以計畫的第 0 階段是實機量測，不是訓練。
6. 從 DGX 的 CPU 數字反推：純 CPU（wasm）每秒大約能算 200 億次乘加【由實測推算】。迷你模型在 iPhone 上用 CPU 跑一隻手可能只要 3～6 ms【估計】——**小模型的真正好處可能是「可以不用顯示卡」**，把顯示卡留給 3D 畫面。
7. int8 量化在瀏覽器裡**只有 CPU（wasm）那條路會變快**，WebGL／WebGPU 不會，甚至更慢【來源】。float16 只省下載量，不省時間。
8. 剪枝、NAS 對這麼小的模型不划算；「直接訓練一個比較窄的網路＋蒸餾」效果一樣、流程簡單得多。
9. 「只做手勢分類、不要 21 點」行不通：3D 手、劍的朝向、丟球方向、手背判斷都要 21 點。
10. 準確度會掉多少**沒有辦法事先保證**。MediaPipe 論文自己的數字：參數砍半，誤差 +18%【來源】。驗收照專案慣例：512 題掉超過 2 題就不合格、退回。

---

## 1. 現有模型的結構與成本

### 1.1 把遊戲用的模型拆開量【實測】

方法：`assets/mp/gesture_recognizer.task.gz` 解壓（.task 是 zip，裡面還有兩個 .task，也是 zip），用 Python 的 `tflite` 套件讀每個 .tflite 的張量形狀、常數個數（＝參數）、逐層算乘加次數（MACs，卷積＝輸出高×寬×卷積核元素數）。

| 檔案 | 作用 | 輸入 | 輸出 | 參數 | 乘加次數 | 檔案大小 | 層 |
|---|---|---|---|---|---|---|---|
| `hand_detector.tflite` | 找手掌（BlazePalm） | 192×192×3 | 2016 個錨點 ×（18 個數字＋1 個分數） | 1,132,570 | **3.37 億**（一般卷積 2.72 億＋depthwise 0.65 億） | 2.34 MB | CONV 35、DW 28、PReLU 31、ADD 30、MaxPool 4、Resize 2 |
| `hand_landmarks_detector.tflite` | 21 點關節 | 224×224×3 | ① 63（21 點 x,y,z）② 有沒有手 ③ 左右手 ④ 63（world landmarks） | 2,715,682 | **3.31 億**（一般卷積 2.98 億＋depthwise 0.33 億） | 5.48 MB | CONV 31、DW 16、ADD 9、MEAN 1、FC 4、Sigmoid 2 |
| `gesture_embedder.tflite` | 手勢特徵（吃 21 點＋左右手＋world） | 21×3、1、21×3 | 128 | 133,521 | 約 10 萬 | 0.55 MB | FC 9 |
| `canned_gesture_classifier.tflite` | 8 類手勢（7 個內建＋None） | 128 | 8 | 1,288 | 約 1 千 | 7.8 KB | FC 1 |

- 權重是 float16 存檔（每個運算前面有 DEQUANTIZE 還原成 float32 才算），所以 **float16 只省檔案大小，不省計算**。
- 兩個大網路的計算量幾乎一樣。跟 `docs/experiments/hand_perf/RESULT.md` 量到的吻合：找手掌約 110～120 ms、每隻手關節約 100～120 ms（DGX、SwiftShader）。
- 手勢分類那兩個小網路不到總量的 0.02%，**不用動**。

### 1.2 官方資料【來源】

- 官方現在只提供一種：HandLandmarker (full)，輸入 192×192／224×224，float16；Pixel 6 整條流程平均 CPU 17.12 ms、GPU 12.27 ms（原生 App，不是瀏覽器）。訓練資料約 3 萬張真實照片＋合成手。[Hand landmarks detection guide](https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker)
- MediaPipe Hands 論文（2020）的三種關節模型：

  | 模型 | 參數 | 誤差（MSE，依手掌大小正規化） | Pixel 3 | Samsung S20 | iPhone 11 |
  |---|---|---|---|---|---|
  | Light | 1 M | 11.83 | 6.6 ms | 5.6 ms | 1.1 ms |
  | Full | 1.98 M | 10.05 | 16.1 ms | 11.1 ms | 5.3 ms |
  | Heavy | 4.02 M | 9.817 | 36.9 ms | 25.8 ms | 7.5 ms |

  （原生 GPU 的時間；論文的訓練資料：野外 6 千張＋室內手勢 1 萬張＋合成 10 萬張。）[MediaPipe Hands: On-device Real-time Hand Tracking](https://ar5iv.labs.arxiv.org/html/2006.10214)
  
  注意：現在 .task 裡的關節模型是 272 萬參數，比論文的 Full（198 萬）大，是後來改版過的。
- 追蹤機制：關節模型同時輸出「有沒有手」的分數；下一張畫面直接用上一張的關節算裁切框，**只有第一張或跟丟時才跑找手掌**（同一篇論文）。但 Tasks 版的實作是「追蹤中的手少於 numHands 就每張都跑找手掌」——專案的 `RESULT.md` 已經實測到這件事（numHands 1 時一次辨識 124 ms，numHands 2＋一隻手 268 ms）。

### 1.3 專案實測回顧（都是 DGX，只能比相對大小）【實測】

來源：`docs/experiments/hand_perf/RESULT.md`、`bench.json`。

- 一次辨識＝找手掌（約 110～120 ms）＋每隻手的關節（約 100～120 ms）。
- delegate＝CPU 時：一隻手 29.8 ms、沒有手 17.1 ms。DGX 的 CPU 是 NVIDIA GB10（Arm Cortex-X925 等級，這次 `ssh dgx` 確認：GB10、20 核、119 GB 記憶體）。
  - 反推：(3.37＋3.31 億) ÷ 29.8 ms ≈ **每秒 220 億次乘加**；沒有手 3.37 億 ÷ 17.1 ms ≈ 每秒 200 億次。兩個數字一致，表示 wasm（XNNPACK、單執行緒）在高階 Arm 核心上大約就是這個速度。
- 512 題（`tests/run-hand-variants.js`）基準 474～477；合格線＝掉不超過 2 題。
- **「舊版 lite 掉太多」這個結論要小心讀**：紀錄是舊版 `@mediapipe/hands` lite 388、full 386。**舊版的 full 也只有 386**，所以掉的那 90 題是「舊版整條流程／門檻不合」造成的，不是 lite 比 full 差——在那次測試裡 lite 還比 full 多對 2 題。這對迷你模型是好消息，但也表示「換了模型，門檻就可能不合」是真的風險。

### 1.4 遊戲實際需要模型輸出什麼（讀 `index.html` 的 `handsFromResult`）【實測】

| 輸出 | 遊戲怎麼用 | 能不能省 |
|---|---|---|
| 21 點畫面座標 x, y | 鏡頭骨骼、3D 手、所有手勢規則、裁切框 | 不能 |
| 21 點的 z（相對深度） | 傳下去（`hfFix` 保留 `p.z`） | 不能確定沒用到，先保留 |
| world landmarks（21×3，公尺） | `wl`：3D 手姿勢、方向小模型（`dir-model.json` 105 個特徵）、手勢分類的輸入；**沒有 21 個就整隻手丟掉**（`.filter(h => h.wl.length === 21)`） | 不能 |
| 左右手 | `hd`：決定哪一面是掌心；`dors`：手背朝鏡頭判斷 | 不能 |
| 內建手勢分數（7 類＋None，全部分數） | `ml`：跟手指組合規則各佔一半（「只看手指組合」512 題會從 477 掉到 432） | 不能（但它很便宜，吃的是 21 點） |
| 幾隻手 | `MAXH`＝電腦 10、手機 8；平衡／省電＝2；槽 0、1 是主要的一對手 | 多人同鏡頭才需要 >2 |

結論：**迷你模型要輸出跟現在一模一樣的四樣東西**（63＋1＋1＋63）。這剛好就是 `hand_landmarks_detector.tflite` 的輸出格式。

### 1.5 tasks-vision 在 iOS Safari 的執行方式

- GPU delegate＝WebGL2（不是 WebGPU）；CPU delegate＝wasm＋XNNPACK，單執行緒。官方文件：Web 上 GPU 是「WebGL and WebGPU」，依平台和模型【來源：[MediaPipe 首頁說明](https://developers.google.com/edge/mediapipe)，經搜尋摘要】。tasks-vision 0.10.14 的手部模型實際走哪個【不確定，印象是 WebGL2，沒有重新查證】。
- iOS Safari 的 GPU 路徑**有出錯的前例**：ImageSegmenter 在 iOS Safari 用 GPU delegate 結果是亂的，改 CPU 才對【來源：[mediapipe issue #6142](https://github.com/google-ai-edge/mediapipe/issues/6142)】。手部模型有沒有類似問題【沒查到】。
- 長時間用 GPU 會降頻：有人回報 iPhone 12 原生 App 連續跑 8 分鐘後從 30 fps 掉到 18 fps【來源：[DEV 文章](https://dev.to/diyoraharshit52/mediapipe-on-ios-what-the-docs-leave-out-22bl)，單一作者、原生 App、姿勢模型，只能當假設】。
- **iPhone 瀏覽器上手部辨識的實測毫秒數【沒查到】**。TF.js hand-pose-detection 的 README 現在已經沒有效能表。

### 1.6 iOS Safari 支援狀況（WebGL2／WebGPU／Worker）【來源】

| 功能 | 狀況 | 來源 |
|---|---|---|
| WebGL2 | iOS 15 起就有（這次沒有重新查證，屬常識） | — |
| **WebGPU** | **iOS 18 預設關閉**（只有功能旗標）；**iOS 26（Safari 26，2025-09）起預設開啟** | [web.dev](https://web.dev/blog/webgpu-supported-major-browsers)、[gpuweb 實作狀態](https://github.com/gpuweb/gpuweb/wiki/Implementation-Status)、[Apple 論壇](https://developer.apple.com/forums/thread/770862) |
| WebGPU 穩定度 | 有人回報 iOS 26.0.1～26.2 在 iPhone 12 Pro Max 上「完全不能用」，只好在 iOS 關掉 WebGPU 退回 WebGL | [WebKit bug 301627](https://bugs.webkit.org/show_bug.cgi?id=301627) |
| OffscreenCanvas | 16.4 起有，但**只有 2D**；Worker 裡的 WebGL 要 **iOS 17** | [caniuse](https://caniuse.com/offscreencanvas)、[WebKit bug 253431](https://bugs.webkit.org/show_bug.cgi?id=253431) |
| wasm 多執行緒 | Safari 15.2 起支援，但網頁必須「跨來源隔離」（要送 COOP／COEP 兩個標頭） | [WebKit 15.2](https://webkit.org/blog/12140/new-webkit-features-in-safari-15-2/) |
| GitHub Pages 能不能設標頭 | **不能**；只能用 service worker 補（coi-serviceworker），被形容成「很 hack、會引出其他問題」；COEP 會擋掉跨來源資源（遊戲有用 jsdelivr、storage.googleapis、Google Fonts） | [GitHub 討論 #13309](https://github.com/orgs/community/discussions/13309) |
| wasm SIMD | 印象是 Safari 16.4 起支援【這次搜尋沒有直接看到那一列，建議實機確認】；**relaxed SIMD 到 iOS 26.6 都不支援** | [caniuse wasm-simd](https://caniuse.com/wasm-simd)、[caniuse relaxed SIMD](https://caniuse.com/wf-wasm-simd-relaxed) |

對計畫的意義：

- 題目寫的 iOS 18 → **不能指望 WebGPU**，只有 WebGL2 和單執行緒 wasm。
- 多執行緒 wasm 在 GitHub Pages 上要動 service worker 而且會影響其他跨來源載入，**先當作沒有**。
- Worker 裡跑 WebGL 要 iOS 17；遊戲的 Worker 模式已經有「不支援就退回主執行緒」的檢查。

---

## 2. 壓縮方法總覽

「省多少」沒有特別標的都是【估計】或該方法論文的典型數字。

| 方法 | 原理 | 能省多少 | 準確度影響 | 工具 | 瀏覽器能不能用 | 對這個專案的建議 |
|---|---|---|---|---|---|---|
| **知識蒸餾** | 小模型（學生）不只學標準答案，也學大模型（老師）的輸出 | 不直接省；它是「讓小模型變準」的方法，要搭配小骨幹 | 通常把小模型的損失補回一部分。DWPose：學生 RTMPose-l 從 64.8 → 66.5 AP，還超過老師 RTMPose-x 的 65.3 | PyTorch 自己寫就好 | 跟瀏覽器無關 | **主方法** |
| **輕量骨幹** | 用 depthwise 卷積、較窄的寬度 | 相同輸入下 5～15 倍 | 看任務；手部關節任務比 ImageNet 簡單 | timm | 可以 | **主方法** |
| **降低輸入解析度** | 224 → 160：計算量 ×0.51；→ 128：×0.33 | 2～3 倍 | 小關節（指尖）會變差；遠方的手本來就糊，影響小 | — | 可以 | **要用**（160，再試 128） |
| **偵測改追蹤** | 用上一張的關節算裁切框，不跑找手掌 | 一隻手時省一半 | 兩手交叉時比較容易跟丟 | MediaPipe 內建（追蹤數＝numHands 才生效）或自己寫 | 可以 | 已經做了一部分（平衡／省電）；自己寫流程才能完全控制 |
| **隔格辨識＋濾波** | 每 2 張辨識一次，中間用上次的結果或外插 | 次數 −50% | 快速揮手時落後最多 33 ms | 已在遊戲（`hpGap`） | 可以 | 已經做了。外插（等速預測＋One Euro）還沒做，是便宜的加分項 |
| **float16 量化** | 權重存成 16 位元 | **檔案減半，速度不變** | 幾乎沒有 | 轉檔工具內建 | 可以 | 要用（現在的模型就是） |
| **int8 量化（PTQ）** | 訓練完直接把權重和中間值變 8 位元 | 檔案 1/4；**只有 CPU 路徑會變快** | 座標回歸對量化敏感，PTQ 可能掉明顯 | LiteRT 的 AI Edge Quantizer、ONNX Runtime quantization | wasm 可以；**WebGPU 上 int8 反而慢很多**（實測：WebGPU int8 341 ms vs fp32 52 ms） | 先不做；確定走 CPU 路徑再評估 |
| **int8 量化（QAT）** | 訓練時就模擬量化 | 同上 | 比 PTQ 好，通常可以追回大部分 | PyTorch QAT、ai-edge-torch | 同上 | 第二輪才考慮 |
| **非結構化剪枝** | 把接近 0 的權重設成 0 | 檔案（壓縮後）變小；**速度不變**（瀏覽器的運算是密集矩陣） | 小 | torch.nn.utils.prune | 沒用 | 不做 |
| **結構化剪枝** | 整個通道砍掉 | 等於換一個比較窄的網路 | 砍完要重新訓練 | Torch-Pruning | 可以 | 不做——直接訓練窄網路＋蒸餾，結果一樣、流程簡單 |
| **重參數化（RepVGG 類）** | 訓練時多分支，部署時合併成單一卷積 | 同樣速度下準確度高一點 | 正面 | 自己寫或 timm 的 RepVGG／MobileOne | 可以（合併後就是普通卷積） | 可選的加分項 |
| **NAS** | 自動搜尋結構 | 幾個百分點 | — | 很花算力 | — | 不做（用現成的 MobileNetV4，它本身就是 NAS 的成果） |

int8 的來源：[ONNX Runtime Web 效能診斷](https://onnxruntime.ai/docs/tutorials/web/performance-diagnosis.html)（量化模型建議用 uint8、走 wasm）、[Mozilla bug 1939943](https://bugzilla.mozilla.org/show_bug.cgi?id=1939943)（WebGPU 只適合 fp32）、[Xenova WebGPU benchmark 討論](https://huggingface.co/spaces/Xenova/webgpu-embedding-benchmark/discussions/50)（非官方、文字模型，但方向一致）。TF.js／WebGL 上的 int8【沒查到直接資料】；原理上 WebGL 的貼圖是浮點，不會因為 int8 變快。

### 2.1 姿態估計的蒸餾做法（文獻）

| 做法 | 重點 | 對我們有沒有用 |
|---|---|---|
| **Logit 蒸餾**（Hinton 2015，[arXiv 1503.02531](https://arxiv.org/abs/1503.02531)） | 學生學老師的機率分布（軟標籤） | 用在「左右手」「有沒有手」「手勢分數」這三個分類輸出 |
| **Heatmap 蒸餾** | 學生的熱圖去貼老師的熱圖 | MediaPipe 是直接回歸座標，沒有熱圖；可以在訓練時加一個「只在訓練用」的輔助熱圖分支 |
| **SimCC**（[arXiv 2107.03332](https://arxiv.org/abs/2107.03332)） | 把 x、y 座標各自當成一維分類（切成很多格），比熱圖省、比直接回歸準 | RTMPose 用的頭；可以當訓練時的輔助頭 |
| **RTMPose**（[arXiv 2303.07399](https://arxiv.org/abs/2303.07399)） | CSPNeXt 骨幹＋SimCC；RTMPose-t 334 萬參數、0.36 GFLOPs（256×192）、Snapdragon 865 上 9.02 ms（ncnn） | 可當「中間老師」或對照組；RTMPose-t 的計算量跟 MediaPipe 關節模型差不多，**不會比較小** |
| **DWPose**（[arXiv 2307.15880](https://arxiv.org/abs/2307.15880)） | 兩階段：① 老師的中間特徵＋最後的 logit 一起教，蒸餾損失的權重隨訓練進度遞減 ② 學生自己的頭教一個新的頭（只花 20% 時間） | 第 ① 階段要拿老師的中間特徵；MediaPipe 是 .tflite，要先轉成 PyTorch 才拿得到，第一輪先不做。第 ② 階段（自己教自己）很便宜，可以試 |
| **DistilPose**（[arXiv 2303.02455](https://arxiv.org/abs/2303.02455)） | 讓「回歸式學生」學「熱圖式老師」 | 我們的學生正是回歸式；如果之後用熱圖式的大老師可以參考 |
| **RTMW**（[arXiv 2407.08634](https://arxiv.org/abs/2407.08634)） | 全身 133 點（含手），RTMW-m 4.3 GFLOPs | 太大，只可能當離線老師 |

RTMPose 的數字來源：[mmpose projects/rtmpose README](https://github.com/open-mmlab/mmpose/blob/main/projects/rtmpose/README.md)。RTMPose-m 手部（256×256，Hand5 訓練）：PCK@0.2 96.4、AUC 83.9、EPE 5.06、2.581 GFLOPs（[rtmpose_hand5.md](https://github.com/open-mmlab/mmpose/blob/main/configs/hand_2d_keypoint/rtmpose/hand5/rtmpose_hand5.md)）——**計算量是 MediaPipe 關節模型的 8 倍**，只能離線當老師。

### 2.2 輕量骨幹比較

| 骨幹 | 參數 | 乘加（224） | 特點 | 來源 |
|---|---|---|---|---|
| MobileNetV4-Conv-S | 3.8 M | 0.2 G | 純卷積、ReLU、沒有 SE；設計目標就是「各種硬體都快」；Pixel 6 CPU 2.4 ms、ImageNet 73.8% | [arXiv 2404.10518](https://arxiv.org/abs/2404.10518) |
| MobileNetV4-Conv-S 寬度 ×0.5 | 2.2 M（含分類頭） | 【沒查到】 | ImageNet 64.8% | [timm 作者貼文](https://huggingface.co/posts/rwightman/793053396198664) |
| MobileNetV3-Small ×0.75 | 約 2 M（含分類頭） | 約 0.044 G【依論文印象，未重新查證】 | 有 hard-swish 和 SE，GPU 上運算種類比較雜 | [arXiv 1905.02244](https://arxiv.org/abs/1905.02244) |
| ShuffleNetV2 ×0.5 | 約 1.4 M | 約 0.041 G【依論文印象】 | channel shuffle 在某些轉檔工具會變成多個運算 | [arXiv 1807.11164](https://arxiv.org/abs/1807.11164) |
| GhostNet、EfficientNet-lite、RepVGG／MobileOne | — | — | 這次沒有逐一查數字 | — |
| **MediaPipe 關節模型同構瘦身**（同樣的層、寬度 ×0.5） | 約 0.7 M【估計】 | 約 0.083 G（224）【估計：3.31 億 ×0.25】 | 運算種類跟現在完全一樣（CONV、DW、ADD、MEAN、FC），**GPU delegate 一定吃得下** | 1.1 的實測推算 |

分類頭（ImageNet 的 1000 類那一層）我們不需要，拿掉以後 MobileNetV4-S ×0.5、MobileNetV3-S ×0.75 的骨幹都只剩大約 50～90 萬參數【估計】。

**重要提醒：乘加次數少不等於在 WebGL 上快。** WebGL 每一層都有固定開銷（一次繪圖呼叫），depthwise 很多、層數很多的網路省不到乘加次數的比例；影片畫面上傳貼圖、把結果讀回來也有幾毫秒的固定成本。CPU（wasm）才會大致照乘加次數等比例變快。

---

## 3. 蒸餾怎麼做（具體流程）

### 3.1 老師用誰

| 候選 | 輸出 | 權重授權 | 適不適合 |
|---|---|---|---|
| **MediaPipe HandLandmarker full（現在遊戲用的）** | 21 點 2D＋z、world、左右手、有沒有手、手勢 | **Apache-2.0**（專案 RESULT.md 已記） | **主要老師**。格式、座標定義、偏差都跟遊戲現在吃的一樣 |
| MediaPipe＋離線加強 | 同上 | 同上 | **免費變強的老師**：離線不用即時，可以對同一張圖跑好幾次（左右翻、放大、轉幾個角度）取平均；影片可以用「看得到未來」的平滑。標籤會比即時的老師穩 |
| RTMPose-m hand（mmpose） | 21 點 2D | 程式 Apache-2.0；權重是用 COCO-WholeBody、OneHand10K、FreiHAND、RHD、Halpe 訓練的，其中多個資料集只限非商用 → **權重能不能商用不明確** | 可以當「第二意見」挑出 MediaPipe 標錯的畫面（兩者差很多就丟掉）；不直接當標籤 |
| FAH（2026-10，DINOv3） | 2D＋3D（公尺）、MANO | 程式 Apache-2.0；**權重「研究與非商用」**，還要另外同意 SAM、MANO 授權 | 準（HOT3D 4.1～5.3 mm），但授權不行、格式不同。[GitHub](https://github.com/noahcao/FAH) |
| WiLoR | 3D 手網格 | **CC BY-NC-ND**（非商用、不可改作）＋MANO 非商用 | 不用。[GitHub](https://github.com/rolpotamias/WiLoR) |
| HaMeR | 3D 手網格 | 程式 MIT；要用 MANO（非商用研究授權） | 不用。[專案頁](https://geopavlakos.github.io/hamer) |
| Sapiens（Meta） | 全身含手 | **CC BY-NC 4.0**（非商用） | 不用。[LICENSE](https://github.com/facebookresearch/sapiens/blob/main/LICENSE) |
| InterHand 系列模型 | 雙手 3D | 資料 CC-BY-NC 4.0 | 不用 |
| HandRSI（2026-11） | 第一人稱 3D | 授權【沒查到】 | 第一人稱視角，跟我們（手機前鏡頭看手）不同。[arXiv 2611.22164](https://arxiv.org/abs/2611.22164) |

「用非商用模型的輸出去訓練自己的模型，自己的模型算不算受限」在法律上沒有定論；Sapiens 的授權條文本身沒提到 AI 訓練【來源】。**我不是律師，保守做法是不碰。**

還有一個比授權更實際的理由：**V0.1.36 的教訓**。當時用 FreiHAND 訓練的骨骼修正模型讓真手關節誤差從 12.9 px 降到 10.6 px，但手勢判定反而少對幾題，因為門檻是照 MediaPipe 的輸出調的，最後預設關閉。換一個「更準但習慣不同」的老師會重演這件事。所以第一目標是「學得跟 MediaPipe 一樣」，不是「比 MediaPipe 準」。

### 3.2 學生結構（三個候選）

輸入輸出都跟 `hand_landmarks_detector.tflite` 一樣（輸入一張裁好的手、輸出 63＋1＋1＋63），只是比較小。數字全部是【估計】，要等實際建出來才知道。

| 代號 | 結構 | 輸入 | 參數 | 乘加 | 相對現在 | float16 檔案 | iPhone CPU（wasm 單執行緒）每隻手 | 說明 |
|---|---|---|---|---|---|---|---|---|
| **S1（建議先做）** | MediaPipe 關節模型同構、寬度 ×0.5 | 160×160 | 約 70 萬 | 約 4,200 萬 | **1/8** | 約 1.4 MB | 約 3～6 ms | 運算種類跟原本一樣，塞回 .task 最保險 |
| S2 | MobileNetV4-Conv-S ×0.5 骨幹＋全連接頭 | 160×160 | 約 60～90 萬 | 約 2,500～3,500 萬 | 1/10～1/13 | 約 1.2～1.8 MB | 約 2～5 ms | 骨幹有 ImageNet 預訓練可用；同計算量下通常比手刻的準 |
| S3（更小，試極限） | S1 或 S2，輸入再降 | 128×128 | 同上 | 約 1,600～2,700 萬 | 1/12～1/20 | 同上 | 約 2～4 ms | 指尖精度風險最高 |
| 對照組 T2 | RTMPose-t 類（CSPNeXt＋SimCC） | 192×192 | 約 330 萬 | 約 2.7 億 | 約 1/1.2 | 約 6.6 MB | 約 15～25 ms | 不會比較小；只用來確認「我們的資料＋訓練流程」有沒有問題（它應該要幾乎追平老師） |

iPhone CPU 時間的推算：DGX 實測約每秒 200～220 億次乘加（1.3）；iPhone 13～15 的單核效能跟那顆 Arm 核心同級或略低，取每秒 100～200 億次，再加 1～2 ms 的裁切／前處理。**沒有實機數字，誤差可能到 2 倍。**

找手掌的學生（第二步才做）：

| 代號 | 結構 | 參數 | 乘加 | 說明 |
|---|---|---|---|---|
| P1 | BlazePalm 同構、寬度 ×0.5，**輸入維持 192、輸出維持 2016 個錨點** | 約 28 萬 | 約 8,400 萬（1/4） | 錨點的設定寫死在 MediaPipe 的程式裡，要塞回 .task 就不能改輸入大小和輸出格式 |

找手掌的蒸餾特別簡單：老師對每張圖輸出 2016 個錨點的分數和框，**學生直接學這 2016 組數字，完全不需要人工標註**，任何有手、沒有手的照片都能用。

### 3.3 損失函數

學生的四個輸出各自一項，加上幾個輔助項：

1. **2D 關節**：Smooth L1 或 Wing loss（[arXiv 1711.06753](https://arxiv.org/abs/1711.06753)，對小誤差比較敏感），以裁切框大小正規化。指尖可以加權（遊戲的手指伸直判斷最看指尖）。
2. **z、world landmarks**：Smooth L1。world 是公尺，先除以手掌長度再算。
3. **有沒有手、左右手**：學老師的機率（軟標籤的二元交叉熵）。
4. **輔助 SimCC 頭（只在訓練用，匯出時拿掉）**：用老師的座標做成高斯分布當目標。純回歸的小模型通常不好訓練，加一個密集的輔助監督是常見的補法。
5. **手勢分數一致（可選，專屬這個遊戲的蒸餾）**：`gesture_embedder` 只是 9 層全連接、13 萬參數，可以把權重搬進 PyTorch，讓「學生的關節 → 手勢分數」去貼「老師的關節 → 手勢分數」。這等於直接針對遊戲在意的結果做蒸餾。
6. **骨長一致（可選）**：同一隻手相鄰畫面的骨頭長度不該變。
7. **DWPose 第二階段（可選）**：訓練完以後固定骨幹，讓舊的頭教一個新的頭，花 20% 時間。

有標準答案的資料（3D 假手）可以再加一項「對真正答案的損失」，但權重要小，原因見 3.1 的 V0.1.36 教訓。

### 3.4 資料

| 來源 | 大小 | 授權 | 用途 | 備註 |
|---|---|---|---|---|
| **使用者自己的手的影片**（＝「專屬」） | 20～30 分鐘 ≈ 3.6～5.4 萬張 | 自己的 | 訓練＋驗證（留一段完全不進訓練） | 照腳本錄：遊戲的 8 種手勢 × 正面／側面／手背 × 近／中／遠 × 亮／暗／背光 × 幾種背景 × 左右手 × 快速揮動。**不要放進公開 repo**（跟 FreiHAND 那批一樣放 DGX） |
| **HaGRID v2（512 px 精簡版）** | 108.6 萬張、119.4 GB、6.6 萬人、33 種手勢 | CC BY-SA 4.0 的變體（v2 論文寫 CC-BY 4.0，兩處說法不同，**下載前要看 repo 裡的授權檔**） | 主要的公開資料；抽 15～30 萬張就夠 | 手勢跟遊戲很像（fist、palm、one、peace、rock、three、four、like）。它附的關節標註本來就是 MediaPipe 自動標的，我們反正要用同一版重標。[GitHub](https://github.com/hukenovs/hagrid)、[v2 論文](https://arxiv.org/abs/2412.01508) |
| **3D 假手 `tests/hand-rig.html`** | 想產多少就多少（現有 5 批共約 3.5 萬題） | 自己的 | ① 有標準答案的評估 ② 補真人做不出來或很少見的角度 | 現有資料只存了關節座標，**沒有存畫面**，要改產生腳本把畫面存下來。DGX 上一張要 0.12～0.25 秒（SwiftShader） |
| FreiHAND | 訓練 13 萬張（3.26 萬 ×4 種背景）、評估 3,960 張；DGX 上已有 13 GB | **只限研究、非商用** | 只當「評估用」（有真的 3D 標註） | [官網](https://lmb.informatik.uni-freiburg.de/projects/freihand/)；大小依既有知識 |
| InterHand2.6M | 260 萬張 | CC-BY-NC 4.0 | 不用（攝影棚畫面，跟手機自拍差很多） | [官網](https://mks0601.github.io/InterHand2.6M/) |
| COCO-WholeBody | COCO 的人像，每人標左右手各 21 點 | 「只限研究與非商用」 | 不用 | [GitHub](https://github.com/jin-s13/COCO-WholeBody) |
| OneHand10K、RHD | 約 1 萬張／約 4.4 萬張合成 | 【這次沒查到明確條文】，印象都是研究用途 | 不用 | — |

**標註流程（老師自動標）**：

1. 每張圖用遊戲同一份 `gesture_recognizer.task` 跑（Python 版 mediapipe 或現有的 headless Chromium 流程），IMAGE 模式、信心門檻調高。
2. 離線加強：左右翻、放大 1.0／1.3 倍、旋轉 ±15° 各跑一次，把結果轉回原圖取中位數；各次之間差太多的畫面丟掉（老師自己都不確定）。
3. 影片再做前後平滑（離線可以看未來的畫面）。
4. 照 MediaPipe 的規則算裁切框（原始碼寫的：放大 2.0 倍、往上移 0.1、取長邊成正方形，方向對齊手腕→中指根），存成 192×192 的小圖＋標籤。訓練時直接讀小圖，速度快很多。
5. 「沒有手」的負樣本：臉、手臂、物體的裁切（專案紀錄過門檻太低會把臉認成手）。

**需要多少**【估計】：MediaPipe 論文自己用 1.6 萬張真實＋10 萬張合成，官方說明寫約 3 萬張真實。蒸餾不缺標籤，建議 20～40 萬個裁切（使用者影片 4～5 萬＋HaGRID 15～30 萬＋假手 2～5 萬）。

**測試洩漏要注意**：512 題是用 3D 假手出的。如果訓練資料也用同樣 8 種手形、8 個角度的假手畫面，512 題的分數會虛高。做法：訓練用的假手抽隨機手形和角度，並且**同時報告「訓練沒用假手」和「有用假手」兩個版本的 512 題分數**；真正的把關是使用者影片裡沒進訓練的那一段。

### 3.5 資料增強

- 裁切框抖動（模擬追蹤時框不準）：縮放 ±15%、平移 ±10%、旋轉 ±30°（偶爾 ±180°，模擬找手掌剛抓到時方向不準）。
- 動態模糊（揮劍、丟球）、失焦、低解析度放大（遠方的手）。
- 亮度／對比／色溫、暗處雜訊、背光。
- **色調旋轉**（遊戲對手套是「輪流換色調」，學生最好直接學會各種顏色的手）。
- 隨機遮擋（握東西、另一隻手擋住）、換背景。
- 左右鏡射（左右手標籤要跟著換）。

### 3.6 評估指標

| 指標 | 量什麼 | 合格線（建議） |
|---|---|---|
| 跟老師的一致度：PCK@0.2、AUC、EPE（像素） | 學生跟 MediaPipe 差多少；用使用者影片保留段＋HaGRID 測試集 | PCK@0.2 ≥ 97%、EPE ≤ 老師對真值誤差的 1/3【估計的門檻，第一輪後再定】 |
| 對真值的誤差 | 3D 假手（現有測試的「MediaPipe 誤差」中位約 20 px／640×480）、FreiHAND 評估集 | 不比老師差超過 15% |
| 左右手正確率、有沒有手的誤判率 | 臉、物體被當成手的比例 | 不比老師差 |
| 抖動 | 靜止的手，關節座標的標準差 | 不比老師差超過 20% |
| **512 題**（`tests/run-hand-variants.js`） | 遊戲真正在意的 | **掉不超過 2 題**（專案慣例） |
| 方向測試、手指狀態測試（`tests/direction-test.js`、`finger-state-test*.js`） | 丟球方向、每指伸直 | 不比基準差超過誤差範圍 |
| 每次辨識毫秒數 | `tests/hand-perf-bench.js`（DGX，相對值）＋**iPhone 實機** | 實機至少快 40% 才值得換 |

### 3.7 訓練時間（DGX＝NVIDIA GB10，20 核、119 GB）【估計】

- 標註：30 萬張。用 Python 版 mediapipe（CPU，約 20～30 ms／張，加離線加強 ×5）≈ 8～12 小時單線，可以多開程序縮到 1～2 小時。**DGX 是 Arm 架構，Python 版 mediapipe 有沒有 Linux arm64 的安裝檔【不確定】**；沒有的話在 Windows 筆電標，或沿用 headless Chromium（比較慢）。
- 訓練：S1／S2 這種小網路、160×160、30 萬張 × 100 輪 = 3,000 萬個樣本；估每秒 1,500～3,000 張 → **3～6 小時一輪**。要跑 4～6 輪（不同結構、有沒有輔助頭）＝ 1～1.5 天的機器時間，照規定一次只跑一個。
- mmpose 在 Arm 上要自己編 mmcv，容易卡；**建議不用 mmpose，直接 PyTorch＋timm 自己寫**（模型很小，訓練腳本 300 行以內，專案已有 `tests/train-handfix/train.py` 的寫法可以延續）。

---

## 4. 部署到瀏覽器

### 4.1 四條路比較

| 路線 | 做法 | iOS Safari 可行性 | 效能 | 多載的東西 | 要改多少遊戲程式 | 風險 |
|---|---|---|---|---|---|---|
| **A. 塞回 MediaPipe .task（建議）** | PyTorch → TFLite（litert-torch，舊名 ai-edge-torch）→ 換掉 .task 裡的 `hand_landmarks_detector.tflite` → 重新 zip | 跟現在一樣（已經在跑） | GPU（WebGL2）或 CPU（wasm），由 delegate 決定 | 不多載；模型還變小 | 幾乎只換模型網址；另加一個設定開關 | **沒有公開的成功案例【沒查到】**；模型的中繼資料（metadata）可能要照抄原本的；不能改「幾張跑一次找手掌」的邏輯 |
| B. LiteRT.js | 同樣的 .tflite，用 `@litertjs/core` 自己跑；前後處理自己寫 | **官方文件沒寫 Safari**【沒查到】 | wasm（XNNPACK，多執行緒＋relaxed SIMD 版本）／WebGPU／WebNN；宣稱比其他網頁執行環境快最多 3 倍（M4 MacBook 上量的） | 套件大小【沒查到】 | 大：裁切框、錨點解碼、NMS、追蹤、手勢分類都要自己接 | 2026-07 才發表；Safari 不支援 relaxed SIMD；多執行緒要跨來源隔離 |
| C. ONNX Runtime Web | PyTorch → ONNX → `onnxruntime-web` | wasm ✔️；**WebGPU 官方相容表在 Safari（macOS／iOS）是 ❌**（1.27.0 的 README） | wasm 單執行緒（多執行緒要跨來源隔離）；int8 模型在 wasm 可以用 | wasm 檔約 10 MB 上下【依印象，沒查證】 | 同 B | PyTorch → ONNX 最順；但 iOS 只剩 wasm 單執行緒 |
| D. TensorFlow.js | 轉成 tfjs 格式，WebGL 後端 | 可以（WebGL 後端很成熟） | WebGL；首次要編譯著色器，會卡一下 | tfjs 核心＋WebGL 後端約數百 KB～1 MB【依印象】 | 同 B | PyTorch → TF 的轉換鏈最脆弱；Google 已把 LiteRT.js 定位成 TF.js 跑 .tflite 的接班 |

來源：[LiteRT.js 文件](https://developers.google.com/edge/litert/web)、[LiteRT.js 發表文](https://developers.googleblog.com/en/litertjs-googles-high-performance-web-ai-inference/)、[onnxruntime-web 1.27.0 README](https://unpkg.com/onnxruntime-web@1.27.0/README.md)、[ORT Web 環境設定](https://onnxruntime.ai/docs/tutorials/web/env-flags-and-session-options.html)（多執行緒只在 `crossOriginIsolated` 時啟用；proxy worker 不能跟 WebGPU 一起用）。

### 4.2 路線 A 的依據與要驗證的事

MediaPipe 原始碼 [`hand_landmarks_detector_graph.cc`](https://github.com/google-ai-edge/mediapipe/blob/master/mediapipe/tasks/cc/vision/hand_landmarker/hand_landmarks_detector_graph.cc)【來源】：

- 輸出張量**照順序**讀：第 0 個＝關節、第 1 個＝有沒有手、第 2 個＝左右手、第 3 個＝world landmarks；固定 4 個。
- 輸入大小從模型的張量規格讀（`BuildInputImageTensorSpecs`）→ **理論上 160×160 的模型可以直接用**。
- 寫死的：21 個關節、z 正規化 0.4、左右手標籤（第 0 類＝Right）、下一張的裁切框放大 2.0 倍。
- 影像前處理的設定是從模型資源（metadata）讀的；這次沒看到那個函式的內容。印象中浮點輸入的模型如果沒有正規化的 metadata 會直接報錯【不確定】→ 轉檔後要把原模型的 metadata 複製過去。

找手掌那邊：輸出是 2016 個錨點，錨點設定在 MediaPipe 的程式裡 → 學生必須維持 192×192 輸入、同樣的輸出形狀【依 1.1 的實測形狀推論，原始碼這次沒逐行確認】。

**半天的實驗就能確認這條路通不通**（計畫的階段 0）：

1. 把原本的 `hand_landmarks_detector.tflite` 原封不動拿出來再 zip 回去 → 確認重新打包本身沒問題（注意 zip 不能壓縮，要用「只儲存」）。
2. 用 PyTorch 隨便建一個輸入 160、輸出格式相同的小網路（不用訓練），轉 TFLite、補 metadata、打包 → 看 MediaPipe 能不能載入、會不會報錯、輸出的數字形狀對不對。
3. 把官方舊版的 `hand_landmark_lite.tflite`（約 100 萬參數，Apache-2.0）塞進去 → 如果它的輸出格式相容，**不用訓練就能先量到「小一半的模型在新流程裡 512 題拿幾分、快多少」**。舊版 lite 的輸出是不是同樣 4 個、同樣順序【不確定】。

路線 A 不通的話退到 B 或 C（自己寫流程），工作量多 3～5 天。

### 4.3 自己寫流程（B／C）要重做的東西

現在 MediaPipe 幫我們做掉的：影片畫面 → 192 方形（補邊）→ 找手掌 → 錨點解碼＋NMS → 算旋轉的裁切框 → 仿射裁切成 224 → 關節模型 → 把座標轉回原圖 → 判斷有沒有手、下一張的框 → 多隻手的對應 → 手勢分類。自己寫的好處是能完全控制「找手掌幾張跑一次」（例如只有一隻手時每 5 張才找一次第二隻手——專案試過用兩個辨識器輪流做這件事，掉 10 題，原因是追蹤狀態分在兩邊；自己寫流程就只有一份狀態）。壞處是每一步都可能跟 MediaPipe 有小差異，512 題要重新過。

### 4.4 Worker／OffscreenCanvas 在 iOS

- Worker 裡用 WebGL 要 iOS 17 以上；16.4～16.x 只有 2D（見 1.6）。
- 走 **CPU（wasm）就不需要 WebGL**，Worker 裡只要 `createImageBitmap` 把畫面送過去。迷你模型如果讓 CPU 路徑夠快，Worker 的相容性問題反而變少，也不會跟 three.js 搶顯示卡。這是迷你模型對 iPhone 最實際的好處，但**要實機量了才知道 CPU 和 GPU 誰快**。
- iOS 的分頁記憶體上限比較低；專案量過每個辨識器約 120～130 MB（DGX 的數字）。模型變小會省一點，但大部分是執行環境本身佔的【估計】。

---

## 5. 只做手勢分類的更省路線

**問題：只要「這是哪個手勢＋手在哪」，不要 21 點行不行？**

技術上可以做得非常小（一個輸出「框＋類別」的偵測器，HaGRID 就是為這個設計的資料集）。但跟遊戲的需求衝突：

| 遊戲功能 | 需要什麼 | 純分類做得到嗎 |
|---|---|---|
| 3D 手模型跟著動（V0.3.17 做的寫實手） | 21 點＋world | 不行 |
| 鏡頭模式的劍：大小跟手的骨骼、朝向朝虎口（V0.3.34） | 手腕、拇指、食指的關節 | 不行 |
| 丟球方向、掌心／食指方向（`dir-model.json`） | 21 點 2D＋world 共 105 個特徵 | 不行 |
| 手背朝鏡頭 | 左右手＋指根的左右順序 | 勉強（要多一類輸出） |
| 自訂手勢、每指伸直／半彎／全彎 | 每根手指的關節 | 不行 |
| 8 種固定手勢 | — | 可以 |

結論：**不能取代**。可以考慮的只有兩個小用途，都不是現在的重點：

- 當「待機偵測器」：畫面上沒有手時，用一個超小的「有沒有手」分類器代替找手掌。但 P1（瘦身的找手掌）已經涵蓋這個需求。
- 單階段模型（一次輸出框＋關節，像 YOLO-pose）：這類模型即使最小的版本計算量也比現在兩個網路加起來大（640 輸入下是幾十億次乘加【依印象】），而且 Ultralytics 是 AGPL-3.0。不建議。

---

## 6. 建議方案

### 6.1 主方案：MediaPipe 當老師，蒸餾出同格式的迷你模型，塞回 .task

| 階段 | 做什麼 | 產出 | 怎麼驗收 | 不過就 | 天數【估計】 |
|---|---|---|---|---|---|
| **0. 量實機＋驗證換模型** | ① 做一個量測頁，在使用者的 iPhone 上量：GPU／CPU delegate、有手／沒手、numHands 1／2 的每次辨識毫秒數 ② 4.2 的三個打包實驗 | 實機耗時表；「.task 能不能換」的答案；（運氣好的話）舊版 lite 在新流程的 512 題分數 | 拿到數字就算過 | 如果實機上辨識本來就 < 10 ms，**整個計畫沒有必要**，停；如果 .task 換不了，改走路線 B／C（+3～5 天） | 1 |
| **1. 資料** | 錄影腳本＋使用者錄影；下載 HaGRID 子集；假手產生腳本改成存畫面；老師標註＋離線加強；切訓練／驗證／測試 | 20～40 萬個 192×192 裁切＋標籤（放 DGX，不進 repo）；資料說明寫進 `datasets/hand/README.md` | 抽 200 張人工看標註；老師自己不一致的比例 < 5% | 標註品質不行 → 提高門檻、少用一點資料 | 2 |
| **2. 訓練關節學生** | 先跑對照組 T2 確認流程沒問題，再跑 S1、S2（160）、S3（128）；有／沒有輔助頭 | 3～4 個候選模型＋每個的指標表 | 3.6 的離線指標 | 都不達標 → 放寬到寬度 ×0.75 或輸入 192（省的比較少） | 3（含 1～1.5 天機器時間） |
| **3. 接回遊戲測試** | 轉 TFLite、打包 .task；`?mini=1` 網址開關（不改預設）；512 題、方向、手指狀態、耗時表 | 各候選的 512 題分數和相對耗時 | **512 題掉 ≤ 2**；DGX 上每次辨識至少 −30% | 掉 3～5 題 → 試「手勢分數一致」的損失、或重調門檻；掉更多 → 換大一號 | 1.5 |
| **4. 瘦身找手掌（P1）** | 用同一批圖＋負樣本蒸餾 2016 個錨點的輸出；打包 | 迷你找手掌 | 偵測率、誤判率不比老師差；512 題「沒偵測到」不增加 | 不過就只換關節模型（一隻手時少省一半） | 1.5 |
| **5. 實機驗收＋設定** | iPhone 上量；設定加「手部模型：標準／迷你」（預設標準）；給使用者實際玩 | 實機耗時對照；使用者試玩回饋 | 實機快 ≥ 40%、使用者覺得沒有變難用 | 維持標準當預設，迷你留作選項或不上 | 1 |

合計約 **10 個工作天**【估計】，其中階段 0 完就有一次「要不要繼續」的決定點。

**預估結果**（全部【估計】，階段 0、3、5 會換成實測）：

| | 現在 | 迷你（S1＋P1） |
|---|---|---|
| 模型檔案（.task） | 7.99 MB | 約 2.6 MB（關節 1.4＋找手掌 0.6＋手勢 0.55） |
| 計算量：一隻手＋每張都找手掌 | 6.7 億次乘加 | 約 1.3 億（1/5） |
| 計算量：兩隻手都追蹤中（不找手掌） | 6.6 億 | 約 0.84 億（1/8） |
| iPhone 13～15，CPU（wasm）一隻手 | 約 35～70 ms | 約 8～15 ms |
| iPhone 13～15，GPU（WebGL） | **不知道**（沒量過；原生 App 的參考值是 Pixel 6 12 ms） | 省的比例會比 CPU 少（固定開銷），可能 −30%～−60% |
| iPhone 11～12 | 上面的 1.3～1.6 倍 | 同比例 |
| 關節誤差（對真值） | 基準 | +10%～+25% |
| 512 題 | 474～477 | 目標 ≥ 472；**可能做不到** |

### 6.2 保守方案：不訓練影像模型，只把現有的東西用到極限

| 階段 | 做什麼 | 驗收 | 天數 |
|---|---|---|---|
| 0 | 同主方案階段 0（實機量測＋打包實驗） | 拿到數字 | 1 |
| A | 依實機結果，iPhone 自動選比較快的 delegate（CPU 或 GPU）；手機預設改用「平衡」（numHands 2，兩手都在時不找手掌） | 實機每次辨識變快、512 題不變 | 0.5 |
| B | 如果舊版官方 lite 關節模型能塞進新 .task：做成設定選項，512 題測 | 512 題掉 ≤ 2 | 0.5 |
| C | 兩次辨識之間用等速預測＋One Euro 濾波補畫面，讓每秒 15 次辨識看起來不卡 | 「移動中骨骼誤差」不變差；使用者試玩 | 1 |

合計約 **3 天**，沒有訓練風險，但省的幅度有限（A 最多省一半、B 的關節部分可能再省一半【估計】）。主方案階段 0 跟它完全重疊，所以**不管選哪個，第一步都一樣**。

### 6.3 需要使用者決定的事

見 `PLAN.md`（做成選擇題）。

---

## 7. 風險與不知道的事

1. **沒有任何 iPhone 實機數字。** 所有毫秒數都是 DGX 的 CPU 模擬。有可能 iPhone 上手部辨識根本不是瓶頸（3D 畫面才是），那迷你模型幫不上忙。階段 0 就是為了回答這個。
2. **「塞回 .task」沒有找到別人成功的紀錄。** 原始碼看起來可行，但 metadata、轉檔後運算種類、輸出順序都可能出狀況。
3. **512 題可能過不了。** 學生的輸出跟老師有系統性的小差異時，照老師調的門檻就會不合（V0.1.36、舊版 lite／full 都發生過）。補救：手勢分數一致的損失、重調門檻（重調要重跑所有手勢測試）。
4. **512 題跟假手訓練資料會互相洩漏**（3.4）。真正的把關要靠真手影片，但真手沒有標準答案，只能量「跟老師一不一樣」。
5. **老師的錯會傳給學生。** MediaPipe 在手背、側面 45°、握拳的弱點（專案紀錄：右轉 45° 52/64）學生會照學，還可能更差。要比老師好需要別的標註來源，而那些大多是非商用授權。
6. **「專屬」會讓模型偏向使用者的手和環境。** 別人的手（膚色、手套、小孩的手）可能變差。HaGRID 的 6.6 萬人是用來平衡這件事的，但比例要調。
7. **授權有幾處沒釐清**：HaGRID v2 的確切授權（README 和論文說法不同）；用非商用模型的輸出訓練是否受限；repo 裡沒有 LICENSE 檔，遊戲之後要不要商用還沒決定。另外，現有的 `handfix-model.json` 是用 FreiHAND（非商用）訓練的而且放在公開 repo 裡（預設不載入）——如果之後要商用，這個檔案要一起處理。
8. **WebGL 上小模型省不到等比例。** 層數、depthwise 的固定開銷、畫面上傳和讀回都不會因為模型變小而消失。
9. **iOS 版本**：題目寫 iOS 18，但今天是 2026-12，使用者的 iPhone 可能已經是 iOS 26 以上（有 WebGPU）。目標裝置要問清楚。即使有 WebGPU，Safari 上的穩定度回報不一。
10. **DGX 是 Arm 架構**：Python 版 mediapipe、litert-torch、部分套件有沒有 arm64 版【不確定】；可能要在 Windows 筆電做標註和轉檔。
11. **多隻手、雙手交叉、遠方的小手**：512 題都是一隻夠大的手，這些情況現有測試量不到，迷你模型在這些地方變差也不會被發現。要另外補測試（`tests/dual-twohand-test.js` 可以延伸）。
12. **時間估計**沒有把「卡在轉檔工具」算進去，這類問題常常一卡就是一兩天。

---

## 8. 來源清單

這次實際開過或搜尋摘要看過的：

- MediaPipe Hand Landmarker 官方說明：https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker
- MediaPipe Hands 論文：https://ar5iv.labs.arxiv.org/html/2006.10214
- MediaPipe 原始碼 hand_landmarks_detector_graph.cc：https://github.com/google-ai-edge/mediapipe/blob/master/mediapipe/tasks/cc/vision/hand_landmarker/hand_landmarks_detector_graph.cc
- MediaPipe issue #6142（iOS Safari GPU delegate 結果錯）：https://github.com/google-ai-edge/mediapipe/issues/6142
- DEV 文章（iOS 上 MediaPipe 降頻）：https://dev.to/diyoraharshit52/mediapipe-on-ios-what-the-docs-leave-out-22bl
- WebGPU 各瀏覽器支援：https://web.dev/blog/webgpu-supported-major-browsers 、https://github.com/gpuweb/gpuweb/wiki/Implementation-Status
- Apple 論壇（iOS 18 WebGPU 旗標）：https://developer.apple.com/forums/thread/770862
- WebKit bug 301627（iOS 26 WebGPU 不穩）：https://bugs.webkit.org/show_bug.cgi?id=301627
- WebKit bug 253431（OffscreenCanvas WebGL）：https://bugs.webkit.org/show_bug.cgi?id=253431 、https://caniuse.com/offscreencanvas
- Safari 15.2（SharedArrayBuffer 要跨來源隔離）：https://webkit.org/blog/12140/new-webkit-features-in-safari-15-2/
- GitHub Pages 不能設 COOP／COEP：https://github.com/orgs/community/discussions/13309
- caniuse：https://caniuse.com/wasm-simd 、https://caniuse.com/wf-wasm-simd-relaxed 、https://caniuse.com/wasm-threads
- LiteRT.js：https://developers.google.com/edge/litert/web 、https://developers.googleblog.com/en/litertjs-googles-high-performance-web-ai-inference/
- ONNX Runtime Web：https://unpkg.com/onnxruntime-web@1.27.0/README.md 、https://onnxruntime.ai/docs/tutorials/web/env-flags-and-session-options.html 、https://onnxruntime.ai/docs/tutorials/web/performance-diagnosis.html
- int8 在 WebGPU 上慢：https://bugzilla.mozilla.org/show_bug.cgi?id=1939943 、https://huggingface.co/spaces/Xenova/webgpu-embedding-benchmark/discussions/50
- RTMPose：https://github.com/open-mmlab/mmpose/blob/main/projects/rtmpose/README.md 、https://github.com/open-mmlab/mmpose/blob/main/configs/hand_2d_keypoint/rtmpose/hand5/rtmpose_hand5.md 、https://arxiv.org/abs/2303.07399
- DWPose：https://arxiv.org/abs/2307.15880
- MobileNetV4：https://arxiv.org/abs/2404.10518 、https://huggingface.co/posts/rwightman/793053396198664
- HaGRID：https://github.com/hukenovs/hagrid 、https://arxiv.org/abs/2412.01508
- COCO-WholeBody：https://github.com/jin-s13/COCO-WholeBody
- Sapiens 授權：https://github.com/facebookresearch/sapiens/blob/main/LICENSE
- WiLoR：https://github.com/rolpotamias/WiLoR 、https://arxiv.org/abs/2409.12259
- HaMeR：https://geopavlakos.github.io/hamer 、https://arxiv.org/abs/2312.05251
- FAH：https://github.com/noahcao/FAH
- HandRSI：https://arxiv.org/abs/2611.22164

這次沒有重新開、依既有知識引用的（數字請當作未查證）：

- SimCC https://arxiv.org/abs/2107.03332 、DistilPose https://arxiv.org/abs/2303.02455 、RTMW https://arxiv.org/abs/2407.08634 、知識蒸餾原始論文 https://arxiv.org/abs/1503.02531 、Wing loss https://arxiv.org/abs/1711.06753
- MobileNetV3 https://arxiv.org/abs/1905.02244 、ShuffleNetV2 https://arxiv.org/abs/1807.11164 、GhostNet https://arxiv.org/abs/1911.11907 、RepVGG https://arxiv.org/abs/2101.03697
- One Euro 濾波 https://gery.casiez.net/1euro/
- FreiHAND https://lmb.informatik.uni-freiburg.de/projects/freihand/ 、InterHand2.6M https://mks0601.github.io/InterHand2.6M/ 、RHD https://lmb.informatik.uni-freiburg.de/resources/datasets/RenderedHandposeDataset.en.html

專案內的資料：

- `docs/experiments/hand_perf/RESULT.md`、`bench.json`（耗時、512 題、記憶體）
- `datasets/hand/README.md`（現有 5 批資料、FreiHAND 那批為什麼沒進 repo）
- `docs/experiments/FINGER_METHODS_V0314.md`、`FINGER_METHODS2_V0314.md`、`FINGER_METHODS3_V0314.md`、`FINGER_STATE.md`
- `tests/hand-variants-results.md`、`tests/run-hand-variants.js`、`tests/hand-rig.html`、`tests/gen-finger-data.js`、`tests/gen-dir-data.js`、`tests/train-handfix/`
- `index.html`：`prepDetector`、`HP_CFG`、`TRACK`、`handsFromResult`、`hfFix`、`FM`、`DM`

模型拆解的做法（1.1）：解壓 `assets/mp/gesture_recognizer.task.gz` → unzip 兩層 → Python `tflite` 套件讀 flatbuffer，逐層統計。腳本在這次工作的暫存資料夾，沒有放進專案；要重跑的話大約 40 行，階段 0 會順手收進 `tests/`。
