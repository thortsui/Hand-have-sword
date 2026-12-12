#!/bin/bash
# 模型評分基準：本機（Git Bash）→ DGX 推檔／跑分／拉結果。重任務都在 DGX 跑，筆電只負責傳檔。
# 2026-12-12 修：push 不再推 methods/ 和 ref/（以前整包推會蓋掉其他 agent 在 DGX 上的方法輸出、ref 檔）；score 只額外推 --glb／--model-dir 指到的檔
# 在專案根目錄執行：
#   bash assets/models/bench/dgx.sh score <id,...|all|monsters|scenes|chars> [--glb 新模型] [--tag 方法名] [--model-dir 資料夾]
#        ＝ push（含 --glb / --model-dir 指到的檔）→ DGX 跑 bench_score.py run → pull 結果
#   bash assets/models/bench/dgx.sh push [額外檔案或資料夾...]
#   bash assets/models/bench/dgx.sh run <bench_score.py 參數...>     # 只在 DGX 跑（不推不拉）
#   bash assets/models/bench/dgx.sh pull                               # 拉回 results/、img/、views.json、ref/
#   bash assets/models/bench/dgx.sh setup                              # 第一次：建 ~/projects/sword-bench、建 gpu 映像
#   bash assets/models/bench/dgx.sh refs [id,...|all] [--force]        # 概念圖去背＋場景深度（GPU，只要做一次）
#   bash assets/models/bench/dgx.sh forest                             # 把 fx3d/forest2.js 匯出成 gen/forest2.glb（headless Chromium）
# DGX 上每個重任務都包在 ~/projects/facemethods_run.sh（最多 4 個同時跑，記憶體 >=30 GB、負載 <18 才開始）。
set -e
cd "$(dirname "$0")/../../.."
R=dgx; D='~/projects/sword-bench'; B=assets/models/bench
GATE='~/projects/facemethods_run.sh'

push() {
  ssh $R "mkdir -p $D/workspace"
  scp -q $B/dgx/docker-compose.yml $B/dgx/Dockerfile.gpu $B/dgx/CLAUDE.md "$R:projects/sword-bench/"
  # 2026-12-12 修：不再整包推 bench（methods/、ref/、img/、results/ 不推）→ 不會蓋掉其他 agent 在 DGX 上的方法輸出和 ref；--glb／--model-dir 指到的檔照樣推
  local base; base=$(ls -d $B/* | grep -v -E '/(methods|ref|img|results|_work|__pycache__)$')
  tar --hard-dereference -cf - --exclude='__pycache__' \
      $base assets/models/*.glb assets/models/story-souls/monsters assets/models/story-souls/scenes assets/models/story-souls/characters \
      assets/models/story-souls/tex assets/models/street/street.glb assets/concept/*.jpg assets/concept/story-souls/*.jpeg fx3d/forest2.js "$@" \
    | ssh $R "cd $D/workspace && tar -xf -"
  echo "已推到 DGX：$D/workspace"
}
pull() {
  mkdir -p $B/results
  ssh $R "cd $D/workspace && tar --hard-dereference -cf - $B/results $B/img $B/views.json $B/gen 2>/dev/null" | tar -xf -
  echo "已拉回 $B/results、img、views.json、ref、gen"
}
run() {
  local args=""; for a in "$@"; do args="$args '${a//\'/}'"; done
  ssh $R "cd $D && $GATE docker compose run --rm -T blender python3 $B/bench_score.py $args"
}
case "$1" in
  push) shift; push "$@" ;;
  pull) pull ;;
  run) shift; run "$@" ;;
  score)
    shift; extra=(); prev=""
    for a in "$@"; do { [ "$prev" = "--glb" ] || [ "$prev" = "--model-dir" ]; } && extra+=("$a"); prev="$a"; done
    push "${extra[@]}"; run run "$@"; pull ;;
  setup)
    ssh $R "mkdir -p $D/workspace"; push
    ssh $R "cd $D && docker compose --profile gpu build gpu" ;;
  refs)
    shift; push
    ssh $R "cd $D && $GATE docker compose --profile gpu run --rm -T gpu python $B/tools/concept_refs.py $*"; pull ;;
  forest)
    push
    ssh $R "cd $D && $GATE docker compose --profile web run --rm -T web node $B/tools/forest_export.js"; pull ;;
  *) sed -n 2,13p "$0" ;;
esac
