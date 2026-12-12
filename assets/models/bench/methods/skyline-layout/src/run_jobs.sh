#!/bin/bash
# DGX 上跑 skyline-layout 工作檔：bash run_jobs.sh <jobs 檔名樣式...>（在 ~/projects/sword-bench 執行；每個工作一個 Blender，經 facemethods_run.sh 排隊）
cd ~/projects/sword-bench
for pat in "$@"; do for j in workspace/assets/models/bench/methods/skyline-layout/jobs/$pat; do
  n=$(basename $j .json)
  ~/projects/facemethods_run.sh docker compose run --rm -T blender blender -b --factory-startup --python assets/models/bench/methods/skyline-layout/src/skyline_opt.py -- assets/models/bench/methods/skyline-layout/jobs/$n.json \
    > workspace/assets/models/bench/methods/skyline-layout/jobs/$n.log 2>&1 &
done; done; wait
