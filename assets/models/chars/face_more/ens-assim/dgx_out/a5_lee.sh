#!/bin/bash
cd ~/projects/face-more
for cam in ba true; do
R="/home/ethan/projects/facemethods_run.sh docker compose run --rm -T -e FM_CAM=$cam fm python -X utf8"
$R /fm/src/face_more_gp-posterior.py lee --iters 10 --gate 40 --grid "pca:sk=0;s05l30:sk=0.5,ell=30;s1l20:sk=1,ell=20;s1l40:sk=1,ell=40;s2l40:sk=2,ell=40" > work/a5_gp_lee_$cam.log 2>&1 &
$R /fm/src/face_more_ens-assim.py lee --iters 10 --gate 40 --grid "c0:cloc=0;c30:cloc=30;c45:cloc=45;c60:cloc=60" > work/a5_ens_lee_$cam.log 2>&1 &
$R /fm/src/face_more_sh-geoid.py lee --iters 10 --gate 40 --grid "L16:L=16;L24:L=24;L32:L=32;L24k2:L=24,kscale=2" > work/a5_sh_lee_$cam.log 2>&1 &
done
wait
