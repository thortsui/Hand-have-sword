#!/bin/sh
# 第三批：H 訓練池 8000 題（75% 題目有半彎，其餘完整姿勢；手轉 45° 抽兩倍）、T 半彎測試 1600 題（全部有半彎，另一個種子，完全不進訓練）；各分 8 份同時跑
cd /game
for k in 0 1 2 3 4 5 6 7; do
  SET=H SEED=3001 N=8000 FROM=$((k*1000)) TO=$((k*1000+1000)) node tests/finger-state-test3.js $((8850 + k)) /data/fs3/H-$k.jsonl > /data/fs3/H-$k.log 2>&1 &
done
wait
for k in 0 1 2 3 4 5 6 7; do
  SET=T SEED=7001 N=1600 PH=1 FROM=$((k*200)) TO=$((k*200+200)) node tests/finger-state-test3.js $((8870 + k)) /data/fs3/T-$k.jsonl > /data/fs3/T-$k.log 2>&1 &
done
wait
echo ALLDONE > /data/fs3/done.txt
