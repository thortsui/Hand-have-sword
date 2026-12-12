cd ~/projects/sword-bench
for s in "$@"; do
  ( ~/projects/facemethods_run.sh docker compose run --rm -T blender python3 assets/models/bench/methods/tone-density/src/tone_opt.py $s --calib td-tone --cd --out assets/models/bench/methods/tone-density/work/${s}_tone2.json > /tmp/td_$s.log 2>&1; echo "$s rc=$?" ) &
  sleep 5
done
wait
