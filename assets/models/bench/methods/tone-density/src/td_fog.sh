cd ~/projects/sword-bench; P=assets/models/bench/methods/tone-density/src/fog_opt.py
f(){ ~/projects/facemethods_run.sh docker compose run --rm -T blender python3 $P "$@" --far-color 2>&1 | grep -a '^{' ; }
f street td-tone street-bakery,street-flower,street-lane,street-cottage,street-gate --ref 244,230,200,18,70 &
sleep 3; ( for s in bakery gate lane mirror plaza tragedy; do f ss-scene-$s td-tone2 ss-scene-$s; done ) &
sleep 3; ( for s in cottage forest; do f ss-scene-$s td-tone2d ss-scene-$s; done; f ss-scene-shop td-tone ss-scene-shop ) &
wait
