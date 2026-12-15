#!/bin/sh
# V0.3.14 手指判斷方法研究：A 完整 3 手形×左右×8 角度×3 距離×(32 組合＋開局校正 2 題)；B 半彎 25%／40%（依角度分 4 份同時跑）
cd /game
for a in "0,1" "2,3" "4,5" "6,7"; do
  SHAPES=0,2,4 ANG=$a FRAMES=6 node tests/finger-state-test2.js $((8810 + ${a%%,*})) /data/fs2/A-$a.jsonl > /data/fs2/A-$a.log 2>&1 &
done
wait
for a in "0,1" "2,3" "4,5" "6,7"; do
  SHAPES=0 DIST=1 IMP=0.25,0.4 ANG=$a FRAMES=6 node tests/finger-state-test2.js $((8830 + ${a%%,*})) /data/fs2/B-$a.jsonl > /data/fs2/B-$a.log 2>&1 &
done
wait
echo ALLDONE > /data/fs2/done-AB.txt
