#!/bin/bash
# humanoid_dgx.sh — 人形怪物工具（humanoid_from_body.py）在 DGX 跑的包裝（2026-12-13 建）
# 目的：建模（MPFB＋Blender）一律在 DGX 跑（筆電會過熱），本機只負責推檔、拉結果。
# 用法（專案根目錄，Git Bash）：
#   bash assets/models/src_monsters/humanoid_dgx.sh <id,...> [輸出資料夾]
#   例：bash assets/models/src_monsters/humanoid_dgx.sh skeleton,jiangshi,knight,mirror
# 輸入：assets/models/src_monsters/ 的 humanoid_from_body.py、bmon.py、humanoid_cfg/（<id>.json＋<id>_acc.py）
# 輸出（預設 assets/models/bench/methods/body-preset/）：<id>.glb、<id>_info.json、preview/<id>_{front,q34,side}.png、logs/<id>.log
# 做的事：
#   1. 把上面那些檔推到 dgx:~/projects/sword-chars-blender/workspace/humanoid/src（自己的工作區，不碰別人的工作區）
#   2. 每隻在容器 sword-chars-blender（Blender 4.3.2＋MPFB 2.0.18）裡用 docker compose run --rm 跑一次，
#      包在 ~/projects/facemethods_run.sh 閘門裡（最多 4 個重任務、記憶體 ≥30 GB、負載 <18 才開跑；DGX 共用規則）
#   3. 拉回 GLB、info、預覽、log；終端機只印 [HB] 開頭的進度行和錯誤
# 注意：
#   - USE_XVFB=0、直接呼叫 blender：第一版用 blender-run（xvfb-run 包一層）＋Workbench 預覽，Blender 沒輸出就結束、xvfb-run 卡住不退，
#     容器要手動停；現在預覽改用 Cycles，不需要虛擬螢幕。
#   - 失敗不會中斷其他隻（印「!! <id> 失敗」），看 logs/<id>.log。
set -e
cd "$(dirname "$0")/../../.."
IDS="${1:?要給 id}"; OUTD="${2:-assets/models/bench/methods/body-preset}"
R=dgx; WS=projects/sword-chars-blender/workspace/humanoid
ssh $R "mkdir -p $WS/src $WS/out"
tar -cf - -C assets/models/src_monsters humanoid_from_body.py bmon.py humanoid_cfg | ssh $R "cd $WS/src && tar -xf -"
mkdir -p "$OUTD/preview" "$OUTD/logs"
for id in ${IDS//,/ }; do
  echo "== $id"
  ssh $R "cd ~/projects/sword-chars-blender && ~/projects/facemethods_run.sh docker compose run --rm -T -e USE_XVFB=0 blender blender -b --python /work/humanoid/src/humanoid_from_body.py -- /work/humanoid/src/humanoid_cfg/$id.json /work/humanoid/out/$id.glb --preview /work/humanoid/out/preview" > "$OUTD/logs/$id.log" 2>&1 || echo "!! $id 失敗（看 $OUTD/logs/$id.log）"
  grep -E "^\[HB\]|Error|rror|Traceback" "$OUTD/logs/$id.log" | grep -v "^Warning" | tail -25
  scp -q "$R:$WS/out/$id.glb" "$R:$WS/out/${id}_info.json" "$OUTD/" 2>/dev/null || true
  for v in front q34 side; do scp -q "$R:$WS/out/preview/${id}_$v.png" "$OUTD/preview/" 2>/dev/null || true; done
done
