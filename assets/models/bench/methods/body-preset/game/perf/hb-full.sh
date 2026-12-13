#!/bin/sh
# body-preset（4 隻人形預設身體）：效能（新 game-hb／現版 game-t13＝V0.3.7 模型）＋完整回歸（照 t13-full／t13c）
cd ~/projects/hand-variants-test; O=data/hb-out; P=$O/full; mkdir -p $P
F=~/projects/facemethods_run.sh
G() { name=$1; dir=$2; shift 2; timeout 2400 $F docker compose -f docker-compose.yml -f data/audit-gpu.yml run --rm -T -e GPU=1 -v $PWD/game-$dir:/game2 -w /game2 test "$@" > $O/$name.log 2>&1; echo "exit=$?" >> $O/$name.log; }
for r in 1 2 3; do for btn in vrBtn arFlat; do G perf-hb-$btn-$r hb node /data/monswap-perf.js /game2 8993 $btn; G perf-t13-$btn-$r t13 node /data/monswap-perf.js /game2 8993 $btn; done; done
echo DONE > $O/perfdone
timeout 3000 $F docker compose -f docker-compose.yml -f data/audit-gpu.yml run --rm -T -e GPU=1 -v $PWD/game-hb:/game2 test node /data/fixA-leak.js /game2 8981 cls-sim > $P/a-cls-sim.log 2>&1; echo "exit=$?" >> $P/a-cls-sim.log
timeout 3000 $F docker compose -f docker-compose.yml -f data/audit-gpu.yml run --rm -T -e GPU=1 -e DESK=1 -v $PWD/game-hb:/game2 test node /data/fixA-leak.js /game2 8982 cls-desk > $P/a-cls-desk.log 2>&1; echo "exit=$?" >> $P/a-cls-desk.log
timeout 3000 $F docker compose run --rm -T -v $PWD/game-hb:/game -v $PWD/reg:/reg test sh /reg/run-reg.sh > $P/a-reg.log 2>&1; echo "exit=$?" >> $P/a-reg.log
timeout 1500 $F docker compose run --rm -T -v $PWD/game-hb:/game2 test node /data/storytest3b.js /game2 8934 > $P/a-story.log 2>&1; echo "exit=$?" >> $P/a-story.log
timeout 2400 $F docker compose run --rm -T -v $PWD/game-hb:/game2 test node /data/title-reg.js /game2 8771 > $P/a-title.log 2>&1; echo "exit=$?" >> $P/a-title.log
for t in story-throw-test arvr-test yj-test coop-test seal-test xr-test vr-reach-test shadow-test forest-pack-test newmon-test book-box-test tutorial-nomon-test; do timeout 1500 $F docker compose run --rm -T -v $PWD/game-hb:/game2 -w /game2 test node tests/$t.js $( [ $t = story-throw-test -o $t = tutorial-nomon-test ] && echo /game2 ) 8986 > $P/a-$t.log 2>&1; echo "exit=$?" >> $P/a-$t.log; done
timeout 1500 $F docker compose -f docker-compose.yml -f data/audit-gpu.yml run --rm -T -e GPU=1 -v $PWD/game-hb:/game2 -w /game2 test node tests/stack-test.js 8986 > $P/a-stack-test.log 2>&1; echo "exit=$?" >> $P/a-stack-test.log
timeout 3000 $F docker compose run --rm -T -v $PWD/game-hb:/game -e MODEL=gr -e PORT=8801 test > $P/a-handvar-gr.log 2>&1; echo "exit=$?" >> $P/a-handvar-gr.log
echo DONE > $P/alldone
