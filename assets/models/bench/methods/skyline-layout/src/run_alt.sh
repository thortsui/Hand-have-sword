#!/bin/bash
# DGX：所有場景的 2 個額外角度檢查圖 → methods/skyline-layout/check/<id>.jpg
cd ~/projects/sword-bench
M=assets/models/bench/methods/skyline-layout; mkdir -p workspace/$M/check
run() { ~/projects/facemethods_run.sh docker compose run --rm -T blender blender -b --factory-startup --python $M/src/altviews.py -- "$@" > /dev/null 2>&1; }
for s in bakery cottage forest gate lane plaza shop; do run ss-scene-$s assets/models/story-souls/scenes/${s}_tex.gltf $M/out/ss-scene-$s.glb $M/check/ss-scene-$s.jpg 8 & done
for s in mirror tragedy; do run ss-scene-$s assets/models/story-souls/scenes/${s}_tex.gltf $M/out/ss-scene-$s.glb $M/check/ss-scene-$s.jpg 2.5 & done
wait
for s in lane bakery; do run street-$s assets/models/street/street.glb $M/out/street.glb $M/check/street-$s.jpg 10 & done
run forest2 assets/models/bench/gen/forest2.glb $M/out/forest2.glb $M/check/forest2.jpg 12 &
wait
