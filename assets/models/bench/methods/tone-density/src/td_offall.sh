cd ~/projects/sword-bench; M=assets/models/bench/methods/tone-density; mkdir -p workspace/$M/offview
run(){ bash td_off.sh "$1" "$2" "$M/offview/$3"; }
for s in bakery cottage forest gate lane mirror plaza shop tragedy; do
  ( run assets/models/story-souls/scenes/${s}_tex.gltf ss-scene-$s ss-scene-${s}_orig; run $M/ss-scene-$s.glb ss-scene-$s ss-scene-${s}_new ) &
  sleep 3
done
( run assets/models/bench/gen/forest2.glb forest2 forest2_orig; run $M/forest2.glb forest2 forest2_new ) &
wait; ls workspace/$M/offview | wc -l
