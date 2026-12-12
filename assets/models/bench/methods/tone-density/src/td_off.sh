# 用法：bash td_off.sh <模型相對路徑> <id> <輸出前綴（相對 workspace）>
cd ~/projects/sword-bench
~/projects/facemethods_run.sh docker compose run --rm -T blender blender -b --factory-startup --python assets/models/bench/methods/tone-density/src/offview.py -- "$1" "$2" "$3" 2>&1 | grep -a "offview\|Error\|rror" | head -5
