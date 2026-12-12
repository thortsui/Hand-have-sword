# sword-bench — 符文劍模型評分基準（概念圖 vs 3D 算圖）

《符文劍》（本機專案 `D:\Documents\ThorWorkSpace\MR Sword game`）的怪物／場景模型評分。**不常駐、沒有 port**，`docker compose run --rm` 跑完就結束。
正本在專案 `assets/models/bench/`（本檔是 `assets/models/bench/dgx/CLAUDE.md` 的副本，本機 `bash assets/models/bench/dgx.sh push` 會覆蓋）。

## 服務
- `blender`：沿用 `sword-chars-blender:4.3.2` 映像（Blender 4.3.2＋numpy＋PIL），覆蓋 entrypoint（不接 MPFB）。只用 CPU、Cycles，**不用 xvfb-run**（會卡住）。cpus 8、記憶體 24g。
- `gpu`（profile gpu）：`sword-bench-gpu:1`＝`mono-depth:1`＋timm/kornia。BiRefNet 概念圖去背、Depth Anything V2 場景深度。只在建參考資料時用一次。
- `web`（profile web）：沿用 `hand-variants-test:1.58.2`（headless Chromium），把 `fx3d/forest2.js` 程式生成的森林匯出成 GLB。

## 規則
- 每個重任務都包 `~/projects/facemethods_run.sh <指令>`（最多 4 個同時、記憶體 >=30 GB、負載 <18 才開跑）。
- 不碰 magic-wand 的 wgen*、wand-train 容器。

## 用法（DGX 上直接跑）
```bash
cd ~/projects/sword-bench
~/projects/facemethods_run.sh docker compose run --rm -T blender python3 assets/models/bench/bench_score.py run all
~/projects/facemethods_run.sh docker compose --profile gpu run --rm -T gpu python assets/models/bench/tools/concept_refs.py all
~/projects/facemethods_run.sh docker compose --profile web run --rm -T web node assets/models/bench/tools/forest_export.js
```
