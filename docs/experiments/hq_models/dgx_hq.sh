#!/bin/bash
# 高畫質人物的重計算在 DGX 跑（Blender 4.3.2 容器 sword-chars-blender；貼圖、臉型計算用 face-more:1）。本機 Git Bash 執行：
#   dgx_hq.sh push <暫存資料夾> [人物，預設 01]     傳本資料夾的腳本＋暫存資料夾裡的中間檔
#   dgx_hq.sh bl <人物> <場景.blend> <步驟…>         無頭 Blender 跑 hq_run.py
#   dgx_hq.sh py <人物> <腳本.py> <參數…>            一般 Python（S 資料夾在容器裡是 /work/hq/<人物>）
#   dgx_hq.sh pull <人物> <本機資料夾> <檔名…>       拉結果回來
# 要算圖（EEVEE）時前面加 XV=1；xvfb-run 不能當容器的第一個程序（會卡住不動），所以外面包一層 bash。逾時 LIMIT 秒（預設 240）
# 規則：可用記憶體 < 30 GB 就不開跑；每個容器上限 24 GB；不動別人的容器
set -e; c=$1; shift; HERE="$(cd "$(dirname "$0")" && pwd)"; R='projects/sword-chars-blender'; W="$R/workspace/hq"
q(){ printf '%q ' "$@"; }; G='[ $(free -g|awk "/Mem:/{print \$7}") -ge 30 ]||{ echo 記憶體不足，不開跑; exit 9; };'
case $c in
 push) S=$1; P=${2:-01}; ssh dgx "mkdir -p $W/$P $W/code"; (cd "$HERE" && tar cf - *.py)|ssh dgx "tar xf - -C $W/code"; (cd "$S" && ls -1 | grep -E '\.(blend|npz|npy)$|^(gg_|hh_|head_cam|face_|gx_|hair_|hero_|ref_|raw_|lm|rows|thick).*\.(png|jpg|json)$' | grep -v -E '^(hero_rebuild|slime_king)\.blend$' | tar cf - -T -)|ssh dgx "tar xf - -C $W/$P; du -sh $W/$P";;
 bl) P=$1; B=$2; shift 2; ssh dgx "$G cd $R && MEM_LIMIT=24g timeout ${LIMIT:-240} docker compose run --rm -T -e USE_XVFB=${XV:-0} blender bash -c 'blender-run -b \"\$@\"; exit \$?' _ /work/hq/$P/$B --python /work/hq/code/hq_run.py -- /work/hq/$P $(q "$@")" ;;
 py) P=$1; F=$2; shift 2; ssh dgx "$G docker run --rm --memory 24g --user 1000:1000 -v \$HOME/$R/workspace:/work -w /work/hq/$P --entrypoint python3 face-more:1 /work/hq/code/$F $(q "$@")";;
 pull) P=$1; O=$2; shift 2; ssh dgx "cd $W/$P && tar cf - $(q "$@")"|tar xf - -C "$O";;
esac
