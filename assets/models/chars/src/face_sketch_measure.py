# 打草稿第 0／1 步：量 MPFB 中性素臉（晶格之前）→ neutral_measure.json
#   （第 6 步補回：原本的檔案遺失，只剩 face_sketch.measure 這個量測函式；這支只是把它包成指令）
# 執行（assets/models/chars 底下）：
#   "/c/Program Files/Blender Foundation/Blender 4.2/blender.exe" -b src/work/01-hero_prelattice.blend \
#       --python src/face_sketch_measure.py -- <輸出.json> [legacy_pupil] [cmp=<比對用的 json>]
#   prelattice.blend 不存在時：SKETCH_DUMP=1 python src/run_all.py 01 body body（會另存晶格前的狀態；跑完要再正式重建 body）
# 欄位：照 face_sketch/neutral_measure.json（pupil_R/L、eye_z、ipd、vertex_z/y、_prof、prn、n、g、sn、ls、li、me、pg、sl、op、
#       head_len、ear、eu、_front_half、zy、go_lm、go、stomion_z、mouth_w、ear_bot_lm、tr）；定義見 face_sketch.measure 的註解。
# legacy_pupil：瞳孔用「眼球所有頂點平均」的 x、z（第 1 步當時的量法；s5b 起 face_sketch.measure 改成前半球擬合球心，MEASURES X1）。
#   **要重現 neutral_measure.json 一定要加 legacy_pupil**：兩種瞳孔差 0.19 mm（x）／0.08 mm（z），而後面所有掃描高度都以 eye_z 為基準，
#   格點一偏，下巴底 Me 這種「找第一個退 28 mm 的高度」會跳 0.6 mm（第 6 步實測：legacy 最大差 0.003 mm、球心 0.62 mm）。
# cmp=：跟另一個 neutral_measure.json 逐欄比對（數字差的最大值，mm），印出並寫進輸出檔的 "_cmp" 欄位。
import bpy, os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("CHAR", "01")
import numpy as np
from common import load_cfg
import face_sketch as fs

sys.stdout.reconfigure(encoding="utf-8")
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
SRC = os.path.dirname(os.path.abspath(__file__)); CHARS = os.path.dirname(SRC)
out_path = next((a for a in argv if a.endswith(".json") and not a.startswith("cmp=")), os.path.join(CHARS, "face_sketch", "s6", "neutral_measure_check.json"))
if not os.path.isabs(out_path): out_path = os.path.join(CHARS, out_path)
cmp_path = next((a[4:] for a in argv if a.startswith("cmp=")), None)
if cmp_path and not os.path.isabs(cmp_path): cmp_path = os.path.join(CHARS, cmp_path)

CFG = load_cfg()
NAME = CFG["name"]
B = bpy.data.objects[NAME + "_body"]; EY = bpy.data.objects[NAME + "_eyes"]
HAIR = bpy.data.objects.get(NAME + "_hair")
if "legacy_pupil" in argv:
    # 第 1 步當時的瞳孔：眼球所有頂點平均的 x、z＋最前 y。要在量測「之前」換掉，因為後面的掃描高度都以 eye_z 為基準
    import face_r10
    from mathutils import Vector
    def _eye_mean(eyes, sg):
        P = [eyes.matrix_world @ v.co for v in eyes.data.vertices if (eyes.matrix_world @ v.co).x * sg > 0]
        C = sum(P, Vector()) / len(P)
        return C, 0.0, max(p.y for p in P)
    face_r10.eye_fit = _eye_mean
out = fs.measure(B, EY, HAIR, CFG.get("face_landmarks"))
if "legacy_pupil" in argv: out["_pupil"] = "legacy（眼球頂點平均）"


def flat(v, pre=""):
    if isinstance(v, dict):
        for k, x in v.items(): yield from flat(x, pre + k + ".")
    elif isinstance(v, (list, tuple)):
        for i, x in enumerate(v): yield from flat(x, pre + str(i) + ".")
    elif isinstance(v, (int, float)):
        yield pre.rstrip("."), float(v)


if cmp_path:
    ref = json.load(open(cmp_path, encoding="utf-8"))
    A = dict(flat(out)); R = dict(flat(ref))
    rows = []
    for k in sorted(set(A) | set(R)):
        if k.startswith("_"): continue          # 掃描陣列另外比
        if k not in A or k not in R: rows.append((k, None)); continue
        a, r = A[k], R[k]
        if a != a and r != r: continue
        rows.append((k, abs(a - r) * 1000))
    arr = {}
    for grp in ("_prof", "_front_half"):
        da = [abs(A[k] - R[k]) * 1000 for k in A if k.startswith(grp) and k in R and A[k] == A[k] and R[k] == R[k]]
        arr[grp] = dict(n=len(da), max_mm=max(da) if da else None)
    miss = [k for k, d in rows if d is None]
    worst = max((r for r in rows if r[1] is not None), key=lambda r: r[1])
    res = dict(ref=os.path.relpath(cmp_path, CHARS), fields=len(rows), missing=miss, max_mm=worst[1], max_field=worst[0],
               over_0p1=[(k, round(d, 4)) for k, d in rows if d is not None and d > 0.1], arrays=arr)
    out["_cmp"] = res
    print("比對 %s：%d 欄、最大差 %.4f mm（%s）、>0.1 mm %d 欄、缺 %d 欄；掃描陣列 %s"
          % (res["ref"], len(rows), worst[1], worst[0], len(res["over_0p1"]), len(miss), arr))
os.makedirs(os.path.dirname(out_path), exist_ok=True)
json.dump(out, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, default=float)
print("DONE 中性素臉量測 →", out_path)
