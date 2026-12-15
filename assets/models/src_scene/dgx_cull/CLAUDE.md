# scene-cull — 符文劍「刪除看不到的面」可見性計算（2026-12-15 建）

- 用途：符文劍（MR Sword game）程式產生的場景（森林 forest2.js、城門 town.js buildGate、劇情室內）的可見性射線計算。
  幾何在筆電用 tests/cull-dump.js 從瀏覽器匯出（<名>_d<畫質>.cull.json），放進 work/；程式正本在專案 assets/models/src_scene/cull_proc.py（拷一份到 work/）。
- 映像：scene-cull:1（python 3.11-slim＋numpy＋scipy＋open3d，Open3D RaycastingScene＝Embree，只用 CPU；mem_limit 24g、cpus 12）。不常駐、沒有 port。
- 用法：docker compose run --rm -T cull python cull_proc.py forest_d3.cull.json …   → work/<名>.vis.npz、<名>.hidden.json
- 注意：open3d 的 aarch64 wheel 需要 libgfortran5、libgomp1、libgl1 等（Dockerfile 已裝）；embreex 沒有 aarch64 wheel。
