#!/bin/bash
cd ~/projects/face-more
R="/home/ethan/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8"
$R /fm/src/face_more_gp-posterior.py gt --set tune --iters 10 --grid "pca:sk=0;s05l30:sk=0.5,ell=30;s1l20:sk=1,ell=20;s1l40:sk=1,ell=40;s2l40:sk=2,ell=40;s1l40d:sk=1,ell=40,damp=0.5" > work/a5_gp_tune.log 2>&1 &
$R /fm/src/face_more_ens-assim.py gt --set tune --iters 10 --grid "c0:cloc=0;c30:cloc=30;c45:cloc=45;c60:cloc=60;n300c45:ne=300,cloc=45;n100c45:ne=100,cloc=45" > work/a5_ens_tune.log 2>&1 &
$R /fm/src/face_more_sh-geoid.py gt --set tune --iters 10 --grid "L16:L=16;L24:L=24;L32:L=32;L24k2:L=24,kscale=2;L24k05:L=24,kscale=0.5" > work/a5_sh_tune.log 2>&1 &
wait
#!/bin/bash
cd ~/projects/face-more
for cam in ba true; do
R="/home/ethan/projects/facemethods_run.sh docker compose run --rm -T -e FM_CAM=$cam fm python -X utf8"
$R /fm/src/face_more_gp-posterior.py lee --iters 10 --gate 40 --grid "pca:sk=0;s05l30:sk=0.5,ell=30;s1l20:sk=1,ell=20;s1l40:sk=1,ell=40;s2l40:sk=2,ell=40" > work/a5_gp_lee_$cam.log 2>&1 &
$R /fm/src/face_more_ens-assim.py lee --iters 10 --gate 40 --grid "c0:cloc=0;c30:cloc=30;c45:cloc=45;c60:cloc=60" > work/a5_ens_lee_$cam.log 2>&1 &
$R /fm/src/face_more_sh-geoid.py lee --iters 10 --gate 40 --grid "L16:L=16;L24:L=24;L32:L=32;L24k2:L=24,kscale=2" > work/a5_sh_lee_$cam.log 2>&1 &
done
wait
#!/bin/bash
cd ~/projects/face-more
R="/home/ethan/projects/facemethods_run.sh docker compose run --rm -T fm python -X utf8"
($R /fm/src/face_more_gp-posterior.py gt --set test --iters 10 --grid "main:sk=1,ell=40;pca:sk=0" > work/a5_gp_test.log 2>&1; $R /fm/src/face_more_gp-posterior.py hero --iters 10 --sk 1 --ell 40 > work/a5_gp_hero.log 2>&1) &
($R /fm/src/face_more_ens-assim.py gt --set test --iters 10 --grid "main:cloc=60;c0:cloc=0" > work/a5_ens_test.log 2>&1; $R /fm/src/face_more_ens-assim.py hero --iters 10 --cloc 60 > work/a5_ens_hero.log 2>&1) &
($R /fm/src/face_more_sh-geoid.py gt --set test --iters 10 --grid "main:L=24;L32:L=32" > work/a5_sh_test.log 2>&1; $R /fm/src/face_more_sh-geoid.py hero --iters 10 --L 24 > work/a5_sh_hero.log 2>&1) &
wait
