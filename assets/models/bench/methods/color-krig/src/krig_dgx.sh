#!/bin/bash
# 在 DGX 的 bench 容器裡跑 run_batch.py＋跑分。只傳自己的 methods/color-krig/（src 與需要的輸入），不跑 dgx.sh push（會蓋掉別人在 DGX 共用工作區的檔）。
#   bash assets/models/bench/methods/color-krig/src/krig_dgx.sh <輸入來源 orig|work/<上一輪>> <算圖來源 tag> <輸出名稱> <跑分 tag> [run_batch 其他參數...]
#   例：bash assets/models/bench/methods/color-krig/src/krig_dgx.sh orig baseline final color-krig --mode lab
# 前提：DGX 工作區已有 bench（bench_score.py、ref/、results/<算圖來源 tag>/raw、原模型）——由 bench 的管理者維護。
# 容器沒有 scipy：color_krig.py 自動改用純 numpy／heapq 版（結果相同）。
# 輸出：assets/models/bench/methods/color-krig/work/<輸出名稱>/{game,ss,debug}；分數 results/<跑分 tag>/（只拉回這個 tag）
set -e
cd "$(dirname "$0")/../../../../../.."
B=assets/models/bench; M=$B/methods/color-krig; SRC=$1; TAG0=$2; NAME=$3; TAG=$4; shift 4
W='~/projects/sword-bench/workspace'
send=("$M/src"); [ "$SRC" != orig ] && send+=("$SRC")
tar -cf - --exclude='__pycache__' "${send[@]}" | ssh dgx "cd $W && tar -xf -"
ssh dgx "cd ~/projects/sword-bench && ~/projects/facemethods_run.sh docker compose run --rm -T blender python3 $M/src/run_batch.py $SRC $TAG0 $M/work/$NAME $*" | sed -e 's/"parts".*//'
ssh dgx "cd $W && tar -cf - $M/work/$NAME" | tar -xf -
G=bat,golem,eboss,icehog,crow,knight,fairy,lizard,mole,mirror,mimic,skeleton,jiangshi
S=ss-slime,ss-boss,ss-bat,ss-golem,ss-eboss,ss-icehog,ss-crow,ss-knight,ss-fairy,ss-lizard,ss-mole,ss-mirror,ss-mimic,ss-skeleton,ss-jiangshi
# 遊戲版、劇情版分兩個資料夾（舊版 bench --model-dir 會把 ss-bat 對到 bat.glb；新版已修，分開放也不影響）
bash $B/dgx.sh run run $G --model-dir $M/work/$NAME/game --tag $TAG --jobs 4 > $M/work/score_$NAME.log 2>&1
bash $B/dgx.sh run run $S --model-dir $M/work/$NAME/ss --tag $TAG --jobs 4 >> $M/work/score_$NAME.log 2>&1
ssh dgx "cd $W && tar -cf - $B/results/$TAG" | tar -xf -
python $M/src/cmp.py baseline $TAG --md $M/work/cmp_$NAME.md > /dev/null
tail -1 $M/work/cmp_$NAME.md
