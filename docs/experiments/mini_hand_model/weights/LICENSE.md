# 這個資料夾的權重：授權說明

這些是《手出法隨》迷你手部關節模型的**實驗權重**（2026-12-18～19 在 DGX 訓練，流程驗證用；512 題最好的是 A 第二輪 472／原版 475，差 1 題沒過合格線，**不要接進遊戲**；`_r1`＝5,000 步、`_r2`＝累計 11,000 步）。格式：TFLite（float16 權重），輸入輸出跟 MediaPipe 的 `hand_landmarks_detector.tflite` 一樣（輸入 160×160）。細節見上一層的 `TRAINING.md`。

## 檔名裡有 `A_` 的（商用乾淨版）

- 老師：MediaPipe 手部關節模型（Apache-2.0）。檔案的骨架（運算、metadata）也是從那個模型來的。
- 訓練資料：HaGRID（「Public license with attribution and conditions reserved」，CC BY-SA 4.0 的改寫版，要標示出處、改作物要用相同條件授權；沒有禁止商用；不含肖像權）＋專案自己的 3D 假手合成圖。
- HaGRID 出處：Kapitanov et al., "HaGRID – HAnd Gesture Recognition Image Dataset"，https://github.com/hukenovs/hagrid ，授權全文 https://github.com/hukenovs/hagrid/blob/master/license/en_us.pdf 。這次用的是第三方整理的抽樣包 https://huggingface.co/datasets/cj-mills/hagrid-sample-120k-384p 。
- 「用 HaGRID 訓練的模型算不算改作物」法律上沒有定論；這份說明不是法律意見，商用前請再確認。

## 檔名裡有 `_noncommercial` 的（B 版）：**不可商用**

- 在 A 版的基礎上多用了 **FreiHAND**（Zimmermann et al., ICCV 2019，https://lmb.informatik.uni-freiburg.de/resources/datasets/FreihandDataset.en.html ）。
- FreiHAND 的使用條款：「This dataset is provided for research purposes only and without any warranty. Any commercial use is prohibited.」
- 所以**這些權重只能用在研究／非商用**。把模型或權重開源**不會**解除這個限制；轉給別人時要把這段說明一起附上。
