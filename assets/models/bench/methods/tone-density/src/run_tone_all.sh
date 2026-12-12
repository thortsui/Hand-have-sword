#!/bin/bash
# 依序跑全部群組的調色最佳化（本機、經 local_run.py 防閃退閘門；兩條並行）
cd "$(dirname "$0")"; LR=C:/Users/ethan/AppData/Local/Temp/claude/s/815745965785/scratchpad/local_run.py
BASE=${BASE:-}
run() { for g in "$@"; do python $LR python tone_opt.py $g ${BASE:+--base $BASE} > ../work/log_$g.txt 2>&1; echo "$g rc=$?"; done; }
run ss-scene-gate ss-scene-forest ss-scene-mirror ss-scene-tragedy ss-scene-cottage &
run ss-scene-shop ss-scene-lane ss-scene-plaza ss-scene-bakery street &
wait
