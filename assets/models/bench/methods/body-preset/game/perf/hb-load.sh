#!/bin/sh
cd ~/projects/hand-variants-test; O=data/hb-out
while [ ! -f $O/perfdone ]; do sleep 20; done
for r in 1 2 3; do for v in hb t13; do timeout 900 ~/projects/facemethods_run.sh docker compose run --rm -T -v $PWD/game-$v:/game2 -w /game2 test node /data/hb-load.js /game2 8975 > $O/load-$v-$r.log 2>&1; echo exit=$? >> $O/load-$v-$r.log; done; done
echo DONE > $O/loaddone
