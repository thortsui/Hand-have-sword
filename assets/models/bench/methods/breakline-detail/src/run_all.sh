#!/bin/bash
# breakline-detail：對一批怪物跑「刻線 → 規格檢查」。在專案根目錄（Git Bash）執行：
#   bash assets/models/bench/methods/breakline-detail/src/run_all.sh <輸出資料夾> <id ...> [-- carve.py 參數，例如 --gain 3 --depth 1.0]
# 每隻：Blender 4.2（包在 local_run.py 防閃退）跑 carve.py → verify_glb.py 檢查節點／材質／COLOR_0／三角形／包圍盒。
# 每隻的增益可以放在 <輸出資料夾>/gains.json（{"golem": 3.0, ...}），沒寫的用命令列的 --gain。
set -e
P="$(pwd -W 2>/dev/null || pwd)"
M="$P/assets/models/bench/methods/breakline-detail"
BL="C:/Program Files/Blender Foundation/Blender 4.2/blender.exe"
LR="C:/Users/ethan/AppData/Local/Temp/claude/s/815745965785/scratchpad/local_run.py"
OUT="$1"; shift; ids=(); extra=()
while [ $# -gt 0 ]; do if [ "$1" = "--" ]; then shift; extra=("$@"); break; fi; ids+=("$1"); shift; done
mkdir -p "$OUT"
for id in "${ids[@]}"; do
  src=$(PYTHONIOENCODING=utf-8 python -c "import json;print(next(e['model'] for e in json.load(open('assets/models/bench/bench_refs.json',encoding='utf8'))['entries'] if e['id']=='$id'))")
  g=$(python -c "import json,os;f='$OUT/gains.json';print(json.load(open(f)).get('$id','') if os.path.exists(f) else '')")
  ga=(); [ -n "$g" ] && ga=(--gain "$g")
  python "$LR" "$BL" -b --factory-startup --python "$M/src/carve.py" -- "$M/work/${id}_lines.json" "$P/$src" "$OUT/$id.glb" "${ga[@]}" "${extra[@]}" > "$OUT/${id}_carve.log" 2>&1 || echo "$id carve 失敗（看 ${id}_carve.log）"
  v=$(PYTHONIOENCODING=utf-8 python "$M/src/verify_glb.py" "$P/$src" "$OUT/$id.glb" 2>&1 | tail -1)
  echo "$v" > "$OUT/${id}_verify.json"
  echo "$id $(grep -o '\[carve\].*' "$OUT/${id}_carve.log" | cut -c1-260) $v"
done
