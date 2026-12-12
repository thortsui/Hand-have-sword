# sword-bench-methods/sil-deform

符文劍怪物「剪影驅動變形」實驗（只用 CPU，numpy／scipy）。不常駐、無 port，每次 `docker compose run --rm` 跑完就結束。
沿用 `face-more:1` 映像，不另外建映像。工作目錄掛 `~/projects/sword-bench/workspace`（bench 專案副本）。
重任務一律包在 `~/projects/facemethods_run.sh`。正本在專案 `assets/models/bench/methods/sil-deform/src/dgx/`。
