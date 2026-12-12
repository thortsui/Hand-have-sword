#!/bin/bash
# 在 DGX 的 bench 容器裡算「參考視角以外」的 2 個檢查角度（3/4 背面、側面），原模型和新模型各一份。
#   bash assets/models/bench/methods/color-krig/src/offview_dgx.sh <新模型資料夾（裡面 <id>.glb）> <輸出名稱>
# 結果拉回 assets/models/bench/methods/color-krig/work/off/<輸出名稱>/{orig,new}/<id>_{back,side}.png
set -e
cd "$(dirname "$0")/../../../../../.."
M=assets/models/bench/methods/color-krig; NEW=$1; NAME=$2
mkdir -p $M/work/off
python - "$NEW" "$NAME" <<'EOF'
import json, sys, os
new, name = sys.argv[1], sys.argv[2]
B = "assets/models/bench"; refs = json.load(open(B + "/bench_refs.json", encoding="utf8"))["entries"]; views = json.load(open(B + "/views.json", encoding="utf8"))
job = []
for e in refs:
    i = e["id"]; nf = os.path.join(new, i + ".glb")
    if not os.path.exists(nf): continue
    o = "%s/methods/color-krig/work/off/%s" % (B, name)
    job.append(dict(model="/work/" + e["model"], out="/work/%s/orig" % o, id=i, yaw=views[i]["yaw"]))
    job.append(dict(model="/work/" + nf.replace("\\", "/"), out="/work/%s/new" % o, id=i, yaw=views[i]["yaw"]))
json.dump(job, open("%s/methods/color-krig/work/off/job_%s.json" % (B, name), "w"), indent=0)
print(len(job) // 2, "個模型")
EOF
tar -cf - --exclude=__pycache__ $M/src "$NEW" $M/work/off/job_$NAME.json | ssh dgx "cd ~/projects/sword-bench/workspace && tar -xf -"   # 只傳自己的檔（不要 dgx.sh push）
ssh dgx "cd ~/projects/sword-bench && mkdir -p workspace/$M/work/off/$NAME/orig workspace/$M/work/off/$NAME/new && ~/projects/facemethods_run.sh docker compose run --rm -T blender blender -b --factory-startup --python $M/src/offview.py -- $M/work/off/job_$NAME.json 2>&1 | grep '\[off\]'"
ssh dgx "cd ~/projects/sword-bench/workspace && tar -cf - $M/work/off/$NAME" | tar -xf -
echo "已拉回 $M/work/off/$NAME"
