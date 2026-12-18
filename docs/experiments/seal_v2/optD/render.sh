#!/bin/sh
# 預覽截圖（在 DGX 跑）：scp -r optD dgx:projects/hand-variants-test/seal_optD 之後
#   ssh dgx 'cd ~/projects/hand-variants-test && sh seal_optD/render.sh'
./slot.sh docker compose run --rm -T -v $PWD/seal_optD:/w test sh -c 'cd /opt/pw && node /w/shot.js'
