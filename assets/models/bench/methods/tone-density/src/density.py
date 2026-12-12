# -*- coding: utf-8 -*-
# 密度：只複製場景裡已經有的植被／小物件（樹、樹樁、石頭、樹根），用 Poisson 圓盤在整個場景地面上補到目標密度。
# 不是針對 bench 視角擺：候選點在整個地面範圍，只排除「路」（相機正前方 ±path_w 的走廊，概念圖都有一條路）、既有物件、彼此太近。
# 三角形總數限制在原本 1.5 倍以內（保守用 1.45 倍）。輸出新節點清單（複製哪個節點、位置、旋轉、縮放），由 apply.py 加進 glTF（同一個 mesh 實例化，不改原本任何東西）。
# 用法：blender -b --factory-startup --python density.py -- <模型> <id> <輸出.json> <名字前綴,逗號分隔> [最小間距 m] [路寬 m] [種子]
import sys, os, json, math, random
import numpy as np
import bpy
from mathutils import Vector
HERE = os.path.dirname(os.path.abspath(__file__)); BENCH = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, BENCH)
import types
_pm = types.ModuleType('PIL'); [setattr(_pm, k, None) for k in ('Image', 'ImageDraw', 'ImageFilter', 'ImageFont')]; sys.modules.setdefault('PIL', _pm)
import bench_score as B

a = sys.argv[sys.argv.index("--") + 1:]
model, vid, out, prefixes = a[0], a[1], a[2], a[3].split(",")
dmin = float(a[4]) if len(a) > 4 else 3.0; path_w = float(a[5]) if len(a) > 5 else 2.5; seed = int(a[6]) if len(a) > 6 else 7
EXT = [float(t) for t in a[7].split(',')] if len(a) > 7 else None   # 指定補植範圍 x0,y0,x1,y1（劇情森林是零件排成一排的素材組，用「排後方的林地」當範圍）
B.bl_import(model); dg = bpy.context.evaluated_depsgraph_get(); sc = bpy.context.scene
obs = [o for o in sc.objects if o.type == "MESH"]
def ntri(o): me = o.evaluated_get(dg).to_mesh(); me.calc_loop_triangles(); n = len(me.loop_triangles); o.evaluated_get(dg).to_mesh_clear(); return n
tris = {o.name: ntri(o) for o in obs}; total = sum(tris.values()); budget = int(total * 1.45) - total
veg = [o for o in obs if any(o.name.startswith(p) for p in prefixes)]
def foot(o):
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]; xs = [v.x for v in bb]; ys = [v.y for v in bb]
    return (sum(xs) / 8, sum(ys) / 8, max(max(xs) - min(xs), max(ys) - min(ys)) / 2, min(v.z for v in bb))
# 地面範圍：全部物件的 xy 包圍盒內，往下打 ray，打到「不是植被」的面且法線朝上才算地面
allbb = np.array([[ (o.matrix_world @ Vector(c))[:] for c in o.bound_box] for o in obs]).reshape(-1, 3)
x0, y0 = allbb[:, 0].min(), allbb[:, 1].min(); x1, y1 = allbb[:, 0].max(), allbb[:, 1].max(); ztop = allbb[:, 2].max() + 5
if EXT: x0, y0, x1, y1 = EXT
v = json.load(open(os.path.join(BENCH, "views.json"), encoding="utf8"))[vid]
cam = np.array(v["loc"]); fwd = B.dir_yp(v["yaw"], 0)[:2]; fwd /= np.linalg.norm(fwd); side = np.array([-fwd[1], fwd[0]])
vegset = set(o.name for o in veg)
def ground(x, y):
    hit, p, n, fi, ob, mw = sc.ray_cast(dg, Vector((x, y, ztop)), Vector((0, 0, -1)), distance=ztop + 50)
    if not hit: return GZ0 if NOGROUND else None                         # 場景沒有地面物件（例：劇情森林）→ 用既有植被底部的中位數高度
    if ob.name in vegset or n.z < 0.8 or p.z > GZ0 + 0.6: return None   # 只種在地面高度（不種到屋頂、平台上）
    return p.z
GZ0 = float(np.median([foot(o)[3] for o in veg])) if veg else 0.0
NOGROUND = not any(not any(o.name.startswith(p) for p in prefixes) and (o.dimensions.x > 8 and o.dimensions.y > 8) for o in obs)
print('沒有地面物件' if NOGROUND else '有地面物件', flush=True)
existing = [foot(o) for o in obs if o.name in vegset or tris[o.name] < 3000]   # 既有植被＋小物件的佔地
rnd = random.Random(seed); placed = []; used = 0
srcs = sorted(veg, key=lambda o: o.name)
cands = [(rnd.uniform(x0, x1), rnd.uniform(y0, y1)) for _ in range(6000)]
for (x, y) in cands:
    rel = np.array([x, y]) - cam[:2]
    if abs(rel @ side) < path_w and rel @ fwd > -2: continue             # 路（相機前方走廊）留空
    if np.hypot(*rel) < 2.0: continue                                      # 不要貼在相機上
    src = srcs[rnd.randrange(len(srcs))]; fx, fy, fr, fz = foot(src); s = rnd.uniform(0.85, 1.15)
    rr = max(dmin, fr * s * 1.1)
    if any(math.hypot(x - ex, y - ey) < rr + er * 0.6 for ex, ey, er, _ in existing): continue
    if any(math.hypot(x - px, y - py) < rr for px, py, pr in [(p["x"], p["y"], p["r"]) for p in placed]): continue
    gz = ground(x, y)
    if gz is None: continue
    if used + tris[src.name] > budget: continue
    # 原物件的原點不一定在底部：用 (原點z − 底部z) 保持貼地
    oz = src.matrix_world.translation.z - fz
    placed.append(dict(src=src.name, x=x, y=y, z=gz + oz * s - 0.05, rotz=rnd.uniform(0, 2 * math.pi), s=s, r=rr)); used += tris[src.name]
json.dump(dict(id=vid, model=model, prefixes=prefixes, dmin=dmin, path_w=path_w, seed=seed, tris_before=total, tris_added=used,
               placed=placed), open(out, "w", encoding="utf8"), ensure_ascii=False, indent=1)
print("density", vid, "原本三角形", total, "新增", used, "複製", len(placed), "個", flush=True)
