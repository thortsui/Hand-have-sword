#!/bin/bash
# sil-deform 全部 30 隻怪物在 DGX 跑分（在專案根目錄執行：bash assets/models/bench/methods/sil-deform/src/score.sh [tag]）
# 只跑部分：GAME=bat,crow SS=ss-bat bash ...（空字串＝那組不跑）
# 注意：bench_score.py 的 --model-dir 找檔順序是「原檔名 → 原檔名把 _tex.gltf 換成 .glb → <id>.glb」，
#   劇情版 ss-bat 的第 2 候選是 bat.glb ＝ 遊戲版 bat 的新模型 → 會拿錯檔。
#   所以劇情版另外放一個只有 ss-*.glb 的資料夾 _ss/（只在 DGX 上建）再跑。
set -e
cd "$(dirname "$0")/../../../../../.."
TAG=${1:-sil-deform}; M=assets/models/bench/methods/sil-deform
GAME=${GAME-slime,boss,bat,golem,eboss,icehog,crow,knight,fairy,lizard,mole,mirror,mimic,skeleton,jiangshi}
SS=${SS-ss-slime,ss-boss,ss-bat,ss-golem,ss-eboss,ss-icehog,ss-crow,ss-knight,ss-fairy,ss-lizard,ss-mole,ss-mirror,ss-mimic,ss-skeleton,ss-jiangshi}
bash assets/models/bench/dgx.sh push
PYTHONIOENCODING=utf-8 python assets/models/bench/methods/sil-deform/src/verify.py | tail -1   # 先確認推上去的是正確的檔
ssh dgx "cd ~/projects/sword-bench/workspace/$M && rm -rf _ss && mkdir _ss && cp ss-*.glb _ss/"
if [ -n "$GAME" ]; then bash assets/models/bench/dgx.sh run run $GAME --model-dir $M --tag $TAG --jobs 2; fi
if [ -n "$SS" ]; then bash assets/models/bench/dgx.sh run run $SS --model-dir $M/_ss --tag $TAG --jobs 2; fi
bash assets/models/bench/dgx.sh pull
bash assets/models/bench/dgx.sh run compare baseline $TAG
