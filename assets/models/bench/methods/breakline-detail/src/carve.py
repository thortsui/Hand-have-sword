# -*- coding: utf-8 -*-
# breakline-detail 第 2 步（Blender）：把概念圖斷線從參考相機投影到模型表面，沿斷線切三道平行切線、把中線往內壓（刻溝）或往外推（凸稜）。
#   blender -b --factory-startup --python carve.py -- <id>_lines.json <輸入模型> <輸出.glb> [--w 0.008] [--depth 0.6] [--mirror 1] [--cap 1.45]
# 低多邊形：刻過的面一律平面著色（硬邊）；三角形數超過原本 cap 倍就停。
# 不改：物件名、階層、原點（每個物件在世界座標做完再轉回自己的座標）、材質、頂點色（切線時內插）、UV。
import bpy, bmesh, sys, json, math
from mathutils import Vector
from mathutils.bvhtree import BVHTree

a = sys.argv[sys.argv.index("--") + 1:]
LINES, SRC, OUT = a[0], a[1], a[2]
def opt(n, d): return float(a[a.index(n) + 1]) if n in a else d
W_FRAC, DEPTH, MIRROR, CAP = opt("--w", 0.008), opt("--depth", 1.0), opt("--mirror", 1), opt("--cap", 1.45)
RIDGE = opt("--ridge", 0.8)
GAIN = opt("--gain", 1.0)
RDP_TOL = opt("--rdp", 0.35)     # 3D 簡化容許偏差（×w）
SNAP = opt("--snap", 1.5)
CREASE = opt("--crease", 0.0)    # >0：三角形用完後剩下的斷線改用折痕（不加三角形），深度＝CREASE×w        # 附近面的平均邊長 < SNAP×w → 用「吸附」模式（不切新邊）        # 取斷線總長＝GAIN×budget_len（lines2d 估的需要量）
CAVITY = opt("--cavity", 0.55)   # 溝底頂點色乘這個（凹處變暗，像 AO）；凸稜乘 1/CAVITY 的一半效果（稜線變亮）
MIN_OBJ = opt("--minobj", 5.0)     # 物件包圍盒對角線 < MIN_OBJ×w 就不刻（眼睛、小牙齒）
STAT = {}

J = json.load(open(LINES, encoding="utf8"))
_acc, _sel = 0.0, []
for _l in J["lines"]:
    if _acc >= GAIN * J["budget_len"]: break
    _sel.append(_l); _acc += _l["len_canvas"]
J["lines"] = _sel
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC, merge_vertices=False)
objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.hide_render]

# ---- 世界座標 bmesh
data = {}
allp = []
for o in objs:
    bm = bmesh.new(); bm.from_mesh(o.data); bm.transform(o.matrix_world)
    # glTF 匯入時硬邊兩側是分開的頂點。先把「分開處」標成銳邊（硬邊），再把重疊頂點焊起來：
    # 這樣切線會同時切到相鄰的面（不會有 T 形接點、裂縫），匯出時銳邊照樣是硬邊。
    ptcol = list(bm.verts.layers.color.values()) + list(bm.verts.layers.float_color.values())
    if ptcol: print("[carve] 注意：%s 的頂點色在 POINT 層，焊接可能混色" % o.name)
    for e in bm.edges:
        if len(e.link_faces) < 2: e.smooth = False
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-6)
    bm.faces.ensure_lookup_table(); data[o.name] = dict(o=o, bm=bm)
    allp += [v.co.copy() for v in bm.verts]
mn = Vector((min(p.x for p in allp), min(p.y for p in allp), min(p.z for p in allp)))
mx = Vector((max(p.x for p in allp), max(p.y for p in allp), max(p.z for p in allp)))
DIAG = (mx - mn).length; WID = W_FRAC * DIAG
def ntris(): return sum(sum(len(f.verts) - 2 for f in d["bm"].faces) for d in data.values())
T0 = ntris(); TCAP = int(T0 * CAP)
for d in data.values():
    bb = [v.co for v in d["bm"].verts]
    ext = Vector((max(p.x for p in bb) - min(p.x for p in bb), max(p.y for p in bb) - min(p.y for p in bb), max(p.z for p in bb) - min(p.z for p in bb)))
    d["small"] = ext.length < MIN_OBJ * WID or len(d["bm"].faces) < 8


def topo_check(bm0):
    """破面檢查：複製一份、依距離合併頂點後，數「不是剛好兩個面共用」的邊（開口／非流形）和面積近 0 的面。"""
    b = bm0.copy(); bmesh.ops.remove_doubles(b, verts=b.verts[:], dist=1e-5 * DIAG)
    nm = sum(1 for e in b.edges if len(e.link_faces) != 2); dg = sum(1 for fc in b.faces if fc.calc_area() < 1e-10 * DIAG * DIAG)
    b.free(); return nm, dg
NM0 = [0, 0]
for d in data.values():
    x = topo_check(d["bm"]); NM0[0] += x[0]; NM0[1] += x[1]


def rebuild(d):
    d["bm"].faces.ensure_lookup_table(); d["bvh"] = BVHTree.FromBMesh(d["bm"])
for d in data.values(): rebuild(d)

# ---- 相機（跟 bench_score.project 同一套）
cam = J["camera"]; loc = Vector(cam["loc"]); tgt = Vector(cam["target"]); lens = cam["lens"]; RES = J["res"]
f = (tgt - loc).normalized(); r = f.cross(Vector((0, 0, 1))); r = r.normalized() if r.length > 1e-6 else Vector((1, 0, 0)); u = r.cross(f)
t = 18.0 / lens
def ray(px, py):
    return (f + ((2 * px / RES - 1) * t) * r + ((1 - 2 * py / RES) * t) * u).normalized()


def cast(o, dvec):
    best = None
    for name, d in data.items():
        h = d["bvh"].ray_cast(o, dvec)
        if h[0] is not None and (best is None or h[3] < best[3]): best = (h[0], h[1], h[2], h[3], name)
    return best


def nearest(p, maxd):
    best = None
    for name, d in data.items():
        h = d["bvh"].find_nearest(p, maxd)
        if h[0] is not None and (best is None or h[3] < best[3]): best = (h[0], h[1], h[2], h[3], name)
    return best


# ---- 斷線 → 表面 3D 折線（遇到換物件、深度跳、背面就斷開）
runs = []
for li, L in enumerate(J["lines"]):
    P = L["pts"]; samples = []
    for i in range(len(P) - 1):
        (x0, y0), (x1, y1) = P[i], P[i + 1]; n = max(1, int(math.hypot(x1 - x0, y1 - y0) / 1.5))
        for k in range(n + (1 if i == len(P) - 2 else 0)):
            s = k / n; samples.append((x0 + (x1 - x0) * s, y0 + (y1 - y0) * s))
    cur = []; prev = None
    for (px, py) in samples:
        dv = ray(px, py); h = cast(loc, dv)
        ok = h is not None and not data[h[4]]["small"] and h[1].dot(-dv) > 0.15
        if ok and prev is not None and (h[4] != prev[4] or abs(h[3] - prev[3]) > 0.02 * DIAG): ok2 = False
        else: ok2 = ok
        if not ok2:
            if len(cur) >= 2: runs.append(dict(kind=L["kind"], pts=cur, src=li))
            cur = [] if not ok else [(h[0], h[1], h[4])]
        else:
            cur.append((h[0], h[1], h[4]))
        prev = h if ok else None
    if len(cur) >= 2: runs.append(dict(kind=L["kind"], pts=cur, src=li))


def resample(pts, step):
    out = [pts[0]]; acc = 0.0
    for i in range(1, len(pts)):
        acc += (pts[i][0] - pts[i - 1][0]).length
        if acc >= step: out.append(pts[i]); acc = 0.0
    if out[-1] is not pts[-1]:
        if (pts[-1][0] - out[-1][0]).length > 0.5 * step or len(out) == 1: out.append(pts[-1])
        else: out[-1] = pts[-1]
    return out


def rdp3(pts, tol, maxlen):
    """3D 折線簡化（Douglas–Peucker）：直的地方合成一長段，少切幾刀（省三角形），段長上限 maxlen。"""
    if len(pts) <= 2: return pts
    a_, b_ = pts[0][0], pts[-1][0]; ab = b_ - a_; L = ab.length; best, bi = -1.0, 0
    for i in range(1, len(pts) - 1):
        q = pts[i][0] - a_
        dd = (q - ab * (q.dot(ab) / (L * L))).length if L > 1e-9 else q.length
        if dd > best: best, bi = dd, i
    if best > tol or L > maxlen:
        if best <= tol: bi = len(pts) // 2
        return rdp3(pts[:bi + 1], tol, maxlen)[:-1] + rdp3(pts[bi:], tol, maxlen)
    return [pts[0], pts[-1]]


segs = []
for R in runs:
    pts = rdp3(resample(R["pts"], 1.0 * WID), RDP_TOL * WID, 10 * WID)
    if len(pts) < 2: continue
    for i in range(len(pts) - 1):
        segs.append(dict(kind=R["kind"], a=pts[i][0], b=pts[i + 1][0], n=(pts[i][1] + pts[i + 1][1]).normalized(), obj=pts[i][2], src=R["src"]))
STAT["runs"] = len(runs); STAT["segs_front"] = len(segs); STAT["seg_len_w"] = round(sum((x['b'] - x['a']).length for x in segs) / max(1, len(segs)) / WID, 2)

# ---- 鏡射到另一側（怪物左右對稱，面向 −Y：x → −x），貼回最近的表面
if MIRROR:
    msegs = []
    for s in segs:
        a_ = Vector((-s["a"].x, s["a"].y, s["a"].z)); b_ = Vector((-s["b"].x, s["b"].y, s["b"].z))
        if abs(s["a"].x) < 2 * WID and abs(s["b"].x) < 2 * WID: continue   # 在中線上，不用鏡射
        ha, hb = nearest(a_, 1.5 * WID), nearest(b_, 1.5 * WID)
        if ha is None or hb is None or ha[4] != hb[4] or data[ha[4]]["small"]: continue
        nm = Vector((-s["n"].x, s["n"].y, s["n"].z))
        if ha[1].dot(nm) < 0.5: continue
        msegs.append(dict(kind=s["kind"], a=ha[0], b=hb[0], n=(ha[1] + hb[1]).normalized(), obj=ha[4], src=s["src"], mirror=True))
    STAT["segs_mirror"] = len(msegs)
    # 前後交錯（正面一段、鏡射一段），三角形預算用完時兩側一樣多
    mixed = []
    for i in range(max(len(segs), len(msegs))):
        if i < len(segs): mixed.append(segs[i])
        if i < len(msegs): mixed.append(msegs[i])
    segs = mixed


def tint(bm, v, k):
    """頂點色乘 k（溝底變暗／稜線變亮）。"""
    for lay in list(bm.loops.layers.float_color.values()) + list(bm.loops.layers.color.values()):
        for lp in v.link_loops: c = lp[lay]; lp[lay] = (min(1, c[0] * k), min(1, c[1] * k), min(1, c[2] * k), c[3])
    for lay in list(bm.verts.layers.float_color.values()) + list(bm.verts.layers.color.values()):
        c = v[lay]; v[lay] = (min(1, c[0] * k), min(1, c[1] * k), min(1, c[2] * k), c[3])


def faces_near(d, a_, b_, n, rad):
    L = (b_ - a_).length; k = max(2, int(L / (0.5 * rad)) + 1); got = {}
    for i in range(k + 1):
        p = a_ + (b_ - a_) * (i / k)
        for (co, no, idx, dist) in d["bvh"].find_nearest_range(p, rad):
            fc = d["bm"].faces[idx]
            if fc.normal.dot(n) > 0.35: got[idx] = fc
    return list(got.values())


done = 0; moved_total = 0; flat_faces = set()
_t_prev = ntris(); _add = []
for s in segs:
    _now = ntris()
    if _add: _avg = max(_add[-8:])
    else: _avg = 0
    over = _now + _avg > TCAP
    if over and not CREASE: break
    d = data[s["obj"]]; bm = d["bm"]; a_, b_, n = s["a"], s["b"], s["n"]
    ab = b_ - a_; L = ab.length
    if L < 1e-6: continue
    pn = ab.cross(n)
    if pn.length < 1e-9: continue
    pn.normalize(); tdir = ab / L
    newverts = []
    # 面比溝寬小的地方，原本的頂點就能當溝的兩側錨點 → 只切中線（省三角形）；大面才另外切兩側線
    fs0 = faces_near(d, a_, b_, n, 0.6 * WID)
    if not fs0: continue
    elen = sum(e.calc_length() for fc in fs0 for e in fc.edges) / max(1, sum(len(fc.edges) for fc in fs0))
    sign = -1.0 if s["kind"] == "groove" else 1.0
    dep = (DEPTH if s["kind"] == "groove" else RIDGE) * WID * sign
    kcol = CAVITY if s["kind"] == "groove" else min(1.35, 1.0 + 0.5 * (1.0 / CAVITY - 1.0))
    if over:
        # 三角形預算用完：不再切新邊，改成「折痕」—— 斷線附近原有頂點沿法線壓下／推出（越靠近斷線越多），頂點色同樣變暗／變亮
        mvs = 0; seen = d.setdefault("snapped", set()); half = max(0.6 * WID, 0.5 * elen)
        for fc in faces_near(d, a_, b_, n, half):
            for v in fc.verts:
                if v in seen: continue
                q = v.co - a_; tt = q.dot(tdir)
                if not (-0.2 * half <= tt <= L + 0.2 * half): continue
                fo = 1.0 - abs(q.dot(pn)) / half
                if fo <= 0: continue
                seen.add(v); v.co += n * (sign * CREASE * WID * fo); mvs += 1; tint(bm, v, 1.0 + (kcol - 1.0) * fo)
                for f2 in v.link_faces: f2.smooth = False
        STAT["crease_segs"] = STAT.get("crease_segs", 0) + 1
        if mvs: done += 1; moved_total += mvs
        bm.normal_update(); rebuild(d)
        continue
    if elen < SNAP * WID:
        # 細網格：不切新邊，把斷線附近的原有頂點吸到斷線上再壓下去／推出來（0 個新三角形，類比 TIN 的斷線強制）
        mvs = 0; seen = d.setdefault("snapped", set())
        for fc in fs0:
            for v in fc.verts:
                if v in seen: continue
                q = v.co - a_; tt = q.dot(tdir)
                if not (-0.2 * elen <= tt <= L + 0.2 * elen): continue
                dpl = q.dot(pn)
                if abs(dpl) > 0.6 * elen: continue
                seen.add(v); v.co -= pn * dpl; v.co += n * dep; mvs += 1; tint(bm, v, kcol)
                for f2 in v.link_faces: f2.smooth = False
        STAT["snap_segs"] = STAT.get("snap_segs", 0) + 1
        if mvs: done += 1; moved_total += mvs
        bm.normal_update(); rebuild(d); _add.append(0)
        continue
    offs = (-WID, WID, 0.0) if elen > 2.5 * WID else (0.0,)
    for off in offs:
        po = a_ + pn * off
        fs = []
        for fc in faces_near(d, a_, b_, n, (0.6 if off == 0.0 else 1.6) * WID):
            sd = [(v.co - po).dot(pn) for v in fc.verts]
            if min(sd) < -1e-7 and max(sd) > 1e-7:
                c = fc.calc_center_median() - a_; tt = c.dot(tdir)
                if -1.5 * WID <= tt <= L + 1.5 * WID or off == 0.0: fs.append(fc)
        if not fs: continue
        geom = list({v for fc in fs for v in fc.verts}) + list({e for fc in fs for e in fc.edges}) + fs
        res = bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-6, plane_co=po, plane_no=pn)
        if off == 0.0: newverts = [g for g in res["geom_cut"] if isinstance(g, bmesh.types.BMVert)]
        rebuild(d)
    STAT["side_cuts"] = STAT.get("side_cuts", 0) + (len(offs) > 1)
    mv = 0
    for v in newverts:
        q = v.co - a_; tt = q.dot(tdir)
        if -0.3 * WID <= tt <= L + 0.3 * WID and abs(q.dot(pn)) < 1e-4 * DIAG + 1e-6 and abs(q.dot(n)) < 0.5 * WID:
            v.co += n * dep; mv += 1; tint(bm, v, kcol)
            for fc in v.link_faces: fc.smooth = False
    if mv: done += 1; moved_total += mv
    bm.normal_update(); rebuild(d)
    _t1 = ntris(); _add.append(_t1 - _now)

# ---- 收尾：清掉退化面、寫回、檢查
NM1 = [0, 0]
for name, d in data.items():
    bm = d["bm"]; o = d["o"]
    bmesh.ops.dissolve_degenerate(bm, dist=1e-7 * DIAG, edges=bm.edges[:])
    x = topo_check(bm); NM1[0] += x[0]; NM1[1] += x[1]
    bm.transform(o.matrix_world.inverted())
    me = o.data
    bm.to_mesh(me); bm.free()
    # 自訂法線（glTF 匯入時帶的）要清掉，否則刻出來的溝不會有明暗
    bpy.context.view_layer.objects.active = o
    try:
        with bpy.context.temp_override(object=o, active_object=o): bpy.ops.mesh.customdata_custom_splitnormals_clear()
    except Exception as ex: print("clear normals", o.name, ex)
STAT.update(id=J["id"], tris0=T0, tris1=sum(sum(len(p.vertices) - 2 for p in d["o"].data.polygons) for d in data.values()),
            segs_done=done, segs_total=len(segs), verts_moved=moved_total, wid=WID, diag=DIAG,
            nonmanifold0=NM0[0], nonmanifold1=NM1[0], degen0=NM0[1], degen1=NM1[1], gain=GAIN, sel_len=_acc, n_lines=len(_sel),
            params=dict(crease=CREASE, rdp=RDP_TOL, snap=SNAP, w=W_FRAC, depth=DEPTH, ridge=RIDGE, cavity=CAVITY, mirror=MIRROR, cap=CAP))

kw = dict(filepath=OUT, export_format="GLB", export_yup=True, export_apply=False, export_animations=False, export_cameras=False,
          export_lights=False, use_selection=False)
props = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
if "export_vertex_color" in props: kw["export_vertex_color"] = "ACTIVE"
elif "export_colors" in props: kw["export_colors"] = True
if "export_all_vertex_colors" in props: kw["export_all_vertex_colors"] = True
if "export_active_vertex_color_when_no_material" in props: kw["export_active_vertex_color_when_no_material"] = True
bpy.ops.export_scene.gltf(**kw)
print("[carve] " + json.dumps(STAT))
json.dump(STAT, open(OUT[:-4] + "_stat.json", "w", encoding="utf8"))
