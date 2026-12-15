#!/bin/sh
# 手指伸直判斷測試（V0.3.12）：A＝完整姿勢 3 手形×左右手×8 角度×3 距離×32 組合（依角度分 4 份同時跑）；B＝半彎 0.25／0.4
cd /game
for a in "0,1" "2,3" "4,5" "6,7"; do
  SHAPES=0,2,4 ANG=$a FRAMES=6 node tests/finger-state-test.js $((8810 + ${a%%,*})) /data/fs/A-$a.jsonl > /data/fs/A-$a.log 2>&1 &
done
wait
for a in "0,1" "2,3" "4,5" "6,7"; do
  SHAPES=0 DIST=1 IMP=0.25,0.4 ANG=$a FRAMES=6 node tests/finger-state-test.js $((8830 + ${a%%,*})) /data/fs/B-$a.jsonl > /data/fs/B-$a.log 2>&1 &
done
wait
echo ALLDONE > /data/fs/done.txt
