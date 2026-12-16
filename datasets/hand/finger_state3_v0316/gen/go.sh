#!/bin/sh
cd ~/projects/hand-variants-test; P=data/fs3; G=$PWD/data/v0311-gate.sh
date +%s > $P/t0
timeout 14400 $G docker compose run --rm -T -v $PWD/game-fs3:/game test sh /data/fs3/run.sh > $P/run.log 2>&1; echo "exit=$?" >> $P/run.log
date +%s > $P/t1
