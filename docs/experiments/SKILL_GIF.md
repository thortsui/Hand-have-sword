# 技能表的 3D 手勢動畫（任務 skgif，2026-12-18）

使用者：「技能列表中的所有的魔法的手改成真正的 3D 那隻手剪輯出來的 GIF 動畫去施展法術，速度要慢讓玩家看得清楚」。

## 做法
1. `tools/gesture_anim/render.html`：載 `assets/models/hand/hand_real.glb`（V0.3.17 使用者本人的手），手勢定義照 `tests/hand-rig.html` 的 POSES（遊戲辨識實測過的姿勢），另加 `relax`（每段起點）、`tri`（雙手比三角形的一隻手）。固定角度：手心朝鏡頭、往右轉 14°、往後倒 8°。暖色主光＋冷色補光＋背後金色輪廓光，透明背景。
2. `tools/gesture_anim/render-frames.js`（DGX docker、headless Chromium、`slot.sh` 排隊）：17 個手勢 × 19 格（u＝0～1，手指照順序錯開 0～0.18），存透明 PNG（480 px）＋ 手勢完成時手心／食指尖／拇指尖／虎口／中指尖的位置。
3. `tools/gesture_anim/build_webp.py`（DGX 主機 Pillow，webp_anim；沒有另外安裝東西）：全部手勢共用一個裁切框 → 縮到 256 px → 左右翻（技能表 2D 手的右手拇指在左邊）→ animated WebP（有損 q60、alpha q40、播一次）。時間軸：放鬆停 0.25 秒 → 17 格 × 50 ms → 完成停 0.35 秒＝1.45 秒。另外輸出 `manifest.json`、總覽圖 `docs/experiments/skill_gif/overview.png`。
4. `tools/gesture_anim/inject.py`：把 manifest 的位置寫進 `index.html` 的 `SKG_A`。

## 結果
- 17 段共約 1.26 MB；大部分 58～78 KB，比讚 94 KB、倒讚 90 KB、三角形 104 KB 超過 80 KB（大角度旋轉、畫面變化大）。試過 q40：總量只少 10%，畫質差很多，不採用。
- Pillow 的 animated WebP 有損壓縮，品質參數對大小影響小（q72→q40 只少 10%），alpha 品質 80→40 幾乎沒差。
- 第一次 tri（拇指 abd -60）拇指藏到手掌後面看不到 → 改用跟手槍一樣的 `TH.side`，拇指往中間伸出來。

## 遊戲裡
- 技能表示範畫布底下疊 `#skHands`，每隻手兩張 `<img>` 輪流（新一段載好淡入 0.16 秒）；每一步用新的 blob 網址，動畫才會從第一格播。
- 招式手勢（角色）→ `skgPhys`：握劍＝握拳，有換手勢（GMAP）就用換上去的實際手勢。
- 懶載入：選到哪一招才抓那幾段。網址帶 `?v=版本號`，`sw.js` 的 `isVer` 加 webp → 存一次就離線可用；也加進「選畫質下載」清單 `qpFxUrls`。
- 圖還沒到／載不到 → 那隻手照舊畫 2D 手。
