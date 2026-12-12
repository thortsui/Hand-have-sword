#!/bin/bash
cd ~/projects/face-more
R="/home/ethan/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8"
$R /fm/src/face_more_gp-posterior.py gt --set tune --iters 10 --grid "pca:sk=0;s05l30:sk=0.5,ell=30;s1l20:sk=1,ell=20;s1l40:sk=1,ell=40;s2l40:sk=2,ell=40;s1l40d:sk=1,ell=40,damp=0.5" > work/a5_gp_tune.log 2>&1 &
$R /fm/src/face_more_ens-assim.py gt --set tune --iters 10 --grid "c0:cloc=0;c30:cloc=30;c45:cloc=45;c60:cloc=60;n300c45:ne=300,cloc=45;n100c45:ne=100,cloc=45" > work/a5_ens_tune.log 2>&1 &
$R /fm/src/face_more_sh-geoid.py gt --set tune --iters 10 --grid "L16:L=16;L24:L=24;L32:L=32;L24k2:L=24,kscale=2;L24k05:L=24,kscale=0.5" > work/a5_sh_tune.log 2>&1 &
wait
