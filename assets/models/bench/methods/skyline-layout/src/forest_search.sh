#!/bin/bash
# DGX：forest2 參數搜尋。bash forest_search.sh <名稱> '<tune JSON>' ...（成對）。每組：web 容器匯出 → blender 容器算目標函數
cd ~/projects/sword-bench
M=assets/models/bench/methods/skyline-layout
while [ $# -gt 1 ]; do
  n=$1; t=$2; shift 2
  ~/projects/facemethods_run.sh docker compose --profile web run --rm -T -e FOREST_TUNE="$t" -e FOREST_SEED="${FOREST_SEED:-12345}" -e FOREST_OUT=$M/forest/$n.glb web node $M/src/forest_export_tune.js > workspace/$M/forest/$n.log 2>&1
  echo "$n $t" >> workspace/$M/forest/configs.txt
  ~/projects/facemethods_run.sh docker compose run --rm -T blender blender -b --factory-startup --python $M/src/forest_eval.py -- $M/forest/eval.jsonl $M/forest/$n.glb 2>&1 | grep feval
done
