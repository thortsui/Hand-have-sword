# -*- coding: utf-8 -*-
"""
SolidCraft 肩甲 → 遊戲用低面數網格（在 Blender 裡跑；2026-12-14）

為什麼不用 Decimate：SolidCraft 的甲片只有 2 mm 厚，Decimate（collapse）會讓內外兩面互相穿過
  （實測 ratio 0.45：852 面但 48 對三角形自交、體積 -4%；ratio 0.15：284 面、176 對自交、偏差 3.7 mm）；
  先刪內面、Decimate 外表面再 Solidify 也一樣（936 面 170 對自交，捲邊 3 mm 半徑處最糟）。
做法（遊戲常用的「CAD 高模 → 重拓樸低模」）：
  0. 通用規則「能對稱就只做一半再鏡像」（2026-12-14 第 3 輪）：甲片前後對稱 → 格點、捲邊管、鉚釘都只生一半，
     加厚、UV 在一半上做，最後 mirror_half_bmesh() 鏡像＋焊接縫，UV 左右共用。坑見 SOLIDCRAFT_TRIAL.md 10.1。
  1. 每片甲片的外表面用跟 pauldron.py 完全一樣的參數公式取格點（方位角 az 段 × 緯度 lat 段），
     頂點就在 SolidCraft 的曲面上（之後量到 SolidCraft 網格的距離驗收）。
  2. Solidify 2 mm（往內、補邊）→ 有厚度、內外不會交叉。
  3. 捲邊：4 邊（高）／3 邊（低）的細管，鉚釘：6 段低面半球（高 2 圈＝18 面／低 1 圈＝6 面）。
  4. 按角度平滑（30°）保留硬邊；Smart UV Project（66°）＋打包到 0～1（守衛每個鋼件都是自己一張 0～1 UV，共用 guard13_steel_c 貼圖）。
  5. 匯出不含骨架的 glb（Y-up、遊戲座標）；權重、右肩甲、塞進 13-guard.glb 由 make_guard_candidate.py 做。

用法（Blender MCP execute_blender_code，分兩次呼叫的規則不影響：這支不開檔）：
    先匯入 out/guard13_pauldron_l.glb（SolidCraft 高模，當驗收參考），再：
    import sys; sys.path.insert(0, r"<本資料夾>"); import pauldron_game_blender as G; print(G.rebuild())
"""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pauldron as PD  # noqa: E402  參數、lame_layout、scale_y、rivet_center 跟 SolidCraft 用同一份

OUT = os.path.join(HERE, "out")
# 兩個畫質：每片甲片 方位角段數 × 緯度段數、捲邊管邊數 × 段數、鉚釘圈數
LODS = {
    # 高畫質：R_top 改 128 後弦下垂變大，片間隙 0.8 mm 時相鄰甲片 36 對三角形互穿；1.2 mm 剛好 0，取 1.5 mm 留餘裕
    # 對稱版（只做一半再鏡像）：lat、bead_segs 要偶數（一半各 lat/2、bead_segs/2 段）；第 1 版 lat=7（872 面）→ 6
    "hi": dict(az=4, lat=6, bead_sides=4, bead_segs=6, rivet_rings=2, P=dict(gap=1.5)),   # 目標 ≤ 900 面
    # 低畫質：方位角只有 2 段，弦的下垂量（約 2～5 mm）大過片間隙 0.8 mm → 相鄰甲片互穿（實測 3 對×32 個三角形）
    #   → 低畫質把片間隙加大到 2.5 mm（只影響低畫質；下面幾片往內縮最多 3×1.7＝5.1 mm）
    #   但下面幾片往內縮 → 手機版右肩甲動畫穿透 15%（舊 9.6%）→ 整組半徑 +3 mm（右 12.7%）→ +6 mm（右 11.5%，舊肩甲 9.6%；左 0%）
    "lo": dict(az=2, lat=4, bead_sides=3, bead_segs=4, rivet_rings=1, P=dict(gap=2.5, R_top=PD.P["R_top"] + 6)),   # 目標 約 300 面
}
SMOOTH_ANGLE = 30.0


def to_blender(p):
    """SolidCraft 座標（mm；X 外、Y 後、Z 上；原點＝肩心）→ Blender 世界（m；Z 上）。
    遊戲（glTF Y-up）＝肩心 + (-X, Z, Y)/1000；Blender ＝ (gx, -gz, gy)。"""
    cx, cy, cz = PD.SHOULDER_GAME
    X, Y, Z = p
    gx, gy, gz = cx - X / 1000, cy + Z / 1000, cz + Y / 1000
    return Vector((gx, -gz, gy))


def rot_y(p, deg):
    """繞 +Y 轉（跟 SolidCraft solid.move 同方向，已實測）。"""
    a = math.radians(deg)
    x, y, z = p
    return (x * math.cos(a) + z * math.sin(a), y, -x * math.sin(a) + z * math.cos(a))


def lame_point(L, P, th_deg, phi_deg, R):
    """甲片標準位置（壓扁後）上 (方位角 θ, 緯度 φ, 半徑 R) 的點，轉到自己的 β。"""
    th, ph = math.radians(th_deg), math.radians(phi_deg)
    sy = PD.scale_y(P)
    p = (R * math.cos(ph) * math.cos(th), R * math.sin(ph) * sy, R * math.cos(ph) * math.sin(th))
    return rot_y(p, L["beta_mid"] - 90)


def _ops_ctx(ob):
    """MCP 從計時器執行時沒有作用中物件 → ops 一律用 temp_override 指定視窗、3D 區域、物件。"""
    win = bpy.context.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type == "VIEW_3D")
    region = next(r for r in area.regions if r.type == "WINDOW")
    bpy.context.view_layer.objects.active = ob
    for o in bpy.context.view_layer.objects:
        o.select_set(o is ob)
    return bpy.context.temp_override(window=win, screen=win.screen, area=area, region=region,
                                     active_object=ob, object=ob, edit_object=ob,
                                     selected_objects=[ob], selected_editable_objects=[ob])


def seam_y():
    """對稱面（SolidCraft 的 y=0，前後對稱）在 Blender 世界的 y。"""
    return -PD.SHOULDER_GAME[2]


def build(lod, P=None):
    """通用規則「能對稱就只做一半再鏡像」：甲片格子、捲邊管、鉚釘都只做 y≥0（SolidCraft 座標，後半）那一半，
    加厚、UV 都在一半上做，最後 bmesh 鏡像＋焊接縫（UV 左右共用同一塊）。
    本來就不對稱、照舊做的：每片半徑不同、各自的 β（上下疊層）、捲邊只在最上片脖子側／最下片下緣。"""
    P = P or PD.P
    cfg = LODS[lod]
    lat = P["wrap_lat"]
    hl = cfg["lat"] // 2                # 一半的緯度段數
    hb = cfg["bead_segs"] // 2          # 一半的捲邊段數
    grid_bm, tube_bm, brass = bmesh.new(), bmesh.new(), bmesh.new()
    sy = PD.scale_y(P)
    for L in PD.lame_layout(P):
        w = L["w"]
        # 1) 外表面格點：緯度 0～lat（一半）
        grid = []
        for j in range(hl + 1):
            ph = lat * j / hl
            grid.append([grid_bm.verts.new(to_blender(lame_point(L, P, -w / 2 + w * i / cfg["az"], ph, L["Ro"])))
                         for i in range(cfg["az"] + 1)])
        for j in range(hl):
            for i in range(cfg["az"]):
                grid_bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
        # 2) 捲邊細管（一半：緯度 0～amax，只封遠端；接縫那端開著，鏡像時焊起來）
        edges = []
        if P["roll_r"] > 0:
            if L["i"] == 0:
                edges.append(+w / 2)
            if L["i"] == P["n_lames"] - 1:
                edges.append(-w / 2)
        for th in edges:
            r = P["roll_r"]
            Rb = L["Ri"] + r
            amax = lat - math.degrees(math.asin(r / Rb))
            n = cfg["bead_sides"]
            rings, centers = [], []
            for s_ in range(hb + 1):
                ph = amax * s_ / hb
                ring = []
                for k in range(n):
                    a = 2 * math.pi * k / n + math.pi / n
                    Rr = Rb + r * math.cos(a)                     # 截面在（徑向, θ 切向）平面上
                    dth = math.degrees(r * math.sin(a) / Rb)
                    ring.append(tube_bm.verts.new(to_blender(lame_point(L, P, th + dth, ph, Rr))))
                rings.append(ring)
                centers.append(to_blender(lame_point(L, P, th, ph, Rb)))
            faces = []
            for s_ in range(hb):
                for k in range(n):
                    faces.append(tube_bm.faces.new((rings[s_][k], rings[s_][(k + 1) % n],
                                                    rings[s_ + 1][(k + 1) % n], rings[s_ + 1][k])))
            # 法線朝管外：看第一個面
            f0 = faces[0]
            f0.normal_update()
            if f0.normal.dot(f0.calc_center_median() - centers[0]) < 0:
                for f in faces:
                    f.normal_flip()
            cap = tube_bm.faces.new(rings[-1])                    # 遠端封口
            cap.normal_update()
            if cap.normal.dot(centers[-1] - centers[-2]) < 0:
                cap.normal_flip()
        # 3) 鉚釘：只做後面那顆（sgn=+1），前面那顆鏡像
        if P["rivet_r"] > 0:
            c = PD.rivet_center(P, L["Ro"], +1)
            c_rot = rot_y(c, L["beta_mid"] - 90)
            nx, ny = c[0] / L["Ro"] ** 2, c[1] / (L["Ro"] * sy) ** 2
            nn = math.hypot(nx, ny)
            n_rot = rot_y((nx / nn, ny / nn, 0.0), L["beta_mid"] - 90)
            C = to_blender(c_rot)
            N = (to_blender(n_rot) - to_blender((0, 0, 0))).normalized()
            T = N.orthogonal().normalized()
            B = N.cross(T)
            rr = P["rivet_r"] / 1000
            nr = cfg["rivet_rings"]
            rings_v = []
            for e in range(nr):
                el = math.pi / 2 * e / nr
                rings_v.append([brass.verts.new(C + (T * math.cos(2 * math.pi * k / 6) + B * math.sin(2 * math.pi * k / 6))
                                                * rr * math.cos(el) + N * rr * math.sin(el)) for k in range(6)])
            top = brass.verts.new(C + N * rr)
            for e in range(nr - 1):
                for k in range(6):
                    brass.faces.new((rings_v[e][k], rings_v[e][(k + 1) % 6], rings_v[e + 1][(k + 1) % 6], rings_v[e + 1][k]))
            for k in range(6):
                f = brass.faces.new((rings_v[-1][k], rings_v[-1][(k + 1) % 6], top))
                f.normal_update()
                if f.normal.dot(N) < 0:
                    f.normal_flip()

    # 4) 甲片格子：法線朝外 → 加厚（Solidify，用 evaluated mesh 套用，不用 ops）→ 刪掉接縫上的補邊面
    grid_ob = _new_obj(f"pauldron_{lod}", grid_bm, "M_steel.001")
    _orient_outward(grid_ob)
    m = grid_ob.modifiers.new("加厚", "SOLIDIFY")
    m.thickness = P["thickness"] / 1000
    m.offset = -1.0
    m.use_rim = True
    m.use_even_offset = True
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(grid_ob.evaluated_get(dg))
    grid_ob.modifiers.remove(m)
    old = grid_ob.data
    grid_ob.data = me
    bpy.data.meshes.remove(old)
    bm = bmesh.new()
    bm.from_mesh(me)
    ys = seam_y()
    # Solidify 的內面頂點沿頂點法線位移，接縫那排會偏離對稱面最多約 0.5 mm → 先拉回對稱面上（1 mm 內的都拉），
    # 不然接縫上的補邊面刪不掉、鏡像也焊不起來（實測：16 條邊被 4 個面共用）
    for v in bm.verts:
        if abs(v.co.y - ys) < 0.001:
            v.co.y = ys
    seam_faces = [f for f in bm.faces if all(abs(v.co.y - ys) < 1e-7 for v in f.verts)]
    bmesh.ops.delete(bm, geom=seam_faces, context="FACES")
    # 5) 合進捲邊管
    tmp = bpy.data.meshes.new("tmp_tube")
    tube_bm.to_mesh(tmp)
    tube_bm.free()
    bm.from_mesh(tmp)
    bpy.data.meshes.remove(tmp)
    bm.to_mesh(grid_ob.data)
    bm.free()
    brass_ob = _new_obj(f"pauldron_{lod}_rivets", brass, "M_brass.001")
    _seat_rivets(grid_ob, brass_ob)
    # 6) 一半上做 UV → 鏡像（焊接縫、UV 共用）→ 平滑、三角化
    for ob, merge in ((grid_ob, True), (brass_ob, False)):
        _uv(ob)
        _mirror(ob, merge)
        _smooth_tri(ob)
    return [grid_ob, brass_ob]


def _new_obj(name, bm, mat):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    me.materials.append(bpy.data.materials.get(mat) or bpy.data.materials.new(mat))
    return ob


def _orient_outward(ob):
    """甲片格子（開放面）的面法線一律朝「離開肩心」。"""
    cx, cy, cz = PD.SHOULDER_GAME
    C = Vector((cx, -cz, cy))
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for f in bm.faces:
        if f.normal.dot(f.calc_center_median() - C) < 0:
            f.normal_flip()
    bm.to_mesh(ob.data)
    bm.free()


def mirror_half_bmesh(bm, axis="Y", plane=0.0, merge_dist=1e-5):
    """通用：bmesh 只建了一半 → 對 axis＝plane 的平面鏡像，接縫上的頂點焊在一起。UV 照抄（左右共用同一塊 UV）。
    之後的劍、頭盔、盾、門窗五金的低模也用這個。"""
    i = "XYZ".index(axis)
    sh = Vector((0, 0, 0))
    sh[i] = plane
    bmesh.ops.translate(bm, verts=bm.verts, vec=-sh)
    old_faces = set(bm.faces)
    bmesh.ops.mirror(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces), axis=axis,
                     merge_dist=merge_dist, mirror_u=False, mirror_v=False)
    # 實測（Blender 4.3）：bmesh.ops.mirror 不會把鏡像面的繞序反過來 → 新的那一半法線全部朝內，要自己翻
    #   （沒翻時肩甲「體積」算出來 -5 cm³：兩半互相抵消）
    for f in bm.faces:
        if f not in old_faces:
            f.normal_flip()
    bmesh.ops.translate(bm, verts=bm.verts, vec=sh)


def _mirror(ob, merge):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    mirror_half_bmesh(bm, "Y", seam_y(), 1e-5 if merge else 0.0)
    bm.to_mesh(ob.data)
    bm.free()


def _seat_rivets(steel_ob, brass_ob, embed=0.0005):
    """低模甲片的弦會比真曲面往內凹（低畫質最多約 2.6 mm）→ 鉚釘底圈懸空。
    每顆鉚釘沿自己的法線往下移，讓底圈最高點埋進低模甲片外面 embed（0.5 mm）。"""
    from mathutils.bvhtree import BVHTree
    sb = bmesh.new()
    sb.from_mesh(steel_ob.data)
    t = BVHTree.FromBMesh(sb)
    bm = bmesh.new()
    bm.from_mesh(brass_ob.data)
    seen = set()
    for v in bm.verts:
        if v in seen:
            continue
        isl, st = [], [v]
        while st:
            x = st.pop()
            if x in seen:
                continue
            seen.add(x)
            isl.append(x)
            st.extend(e.other_vert(x) for e in x.link_edges)
        ring = [x for x in isl if x.is_boundary]
        top = max(isl, key=lambda x: len(x.link_edges))          # 半球頂點（連 6 條邊）
        base = sum((x.co for x in ring), Vector()) / len(ring)
        n = (top.co - base).normalized()
        worst = max((x.co - t.find_nearest(x.co)[0]).dot(t.find_nearest(x.co)[1]) for x in ring)
        if worst > -embed:
            d = -(worst + embed)
            for x in isl:
                x.co += n * d
    bm.to_mesh(brass_ob.data)
    bm.free()
    sb.free()


def _uv(ob):
    """Smart UV Project（66°）＋打包 0～1；在「一半」上做，鏡像後兩半共用。"""
    with _ops_ctx(ob):
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.01, scale_to_bounds=False)
        bpy.ops.object.mode_set(mode="OBJECT")


def _smooth_tri(ob):
    """按角度平滑（30°，保留硬邊）＋三角化（面數＝遊戲裡的面數）。"""
    with _ops_ctx(ob):
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(SMOOTH_ANGLE), keep_sharp_edges=True)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()


def export(objs, path):
    for o in bpy.context.view_layer.objects:
        o.select_set(o in objs)
    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, selected_objects=objs, active_object=objs[0]):
        bpy.ops.export_scene.gltf(
            filepath=path, use_selection=True, export_format="GLB", export_yup=True,
            export_apply=True, export_normals=True, export_texcoords=True,
            export_materials="PLACEHOLDER", export_animations=False, export_skins=False)


def run_all():
    out = []
    for lod in LODS:
        objs = build(lod, dict(PD.P, **LODS[lod].get("P", {})))
        path = os.path.join(OUT, f"guard13_pauldron_l_game_{lod}.glb")
        export(objs, path)
        out.append((lod, [(o.name, len(o.data.polygons)) for o in objs], path))
    return out


def clear_scene():
    for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.collections):
        for d in list(coll):
            try:
                coll.remove(d)
            except Exception:
                pass


def check(sc_steel="guard13_pauldron_l", sc_rivets="guard13_pauldron_l_rivets"):
    """數字驗收：面數、到 SolidCraft 網格的距離、自交（分島：捲邊管↔自己那片＝刻意，甲片↔甲片＝不行）。
    sc_*：先匯入 out/guard13_pauldron_l.glb（SolidCraft 高模）當參考。"""
    from collections import Counter
    from mathutils.bvhtree import BVHTree

    def bmof(o):
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bm.transform(o.matrix_world)
        bm.faces.ensure_lookup_table()
        return bm

    def islands(bm):
        lab, k = {}, 0
        for v in bm.verts:
            if v in lab:
                continue
            st = [v]
            while st:
                x = st.pop()
                if x in lab:
                    continue
                lab[x] = k
                st.extend(e.other_vert(x) for e in x.link_edges)
            k += 1
        return lab, k

    out = {}
    refs = {}
    for nm in (sc_steel, sc_rivets):
        if nm in bpy.data.objects:
            refs[nm] = BVHTree.FromBMesh(bmof(bpy.data.objects[nm]))
    for lod in LODS:
        for suffix, ref in (("", sc_steel), ("_rivets", sc_rivets)):
            o = bpy.data.objects[f"pauldron_{lod}{suffix}"]
            bm = bmof(o)
            t = BVHTree.FromBMesh(bm)
            lab, k = islands(bm)
            size = Counter(lab.values())
            pairs = Counter()
            for a, b in t.overlap(t):
                if a >= b or set(bm.faces[a].verts) & set(bm.faces[b].verts):
                    continue
                ia, ib = lab[bm.faces[a].verts[0]], lab[bm.faces[b].verts[0]]
                pairs[(min(ia, ib), max(ia, ib))] += 1
            big = [i for i, n in size.items() if n == max(size.values())]   # 甲片島（頂點最多的幾個）
            lame_lame = sum(n for (a, b), n in pairs.items() if a in big and b in big and a != b)
            d = max(refs[ref].find_nearest(v.co)[3] for v in bm.verts) * 1000 if ref in refs else None
            out[f"{lod}{suffix}"] = dict(tris=len(bm.faces), islands=k, lame_lame_selfx=lame_lame,
                                         intended_overlap=sum(pairs.values()) - lame_lame,
                                         max_dist_to_solidcraft_mm=round(d, 2) if d is not None else None,
                                         uv=bool(o.data.uv_layers), mats=[m.name for m in o.data.materials],
                                         nonmanifold_edges=sum(1 for e in bm.edges if not e.is_manifold),
                                         volume_cm3=round(bm.calc_volume(signed=True) * 1e6, 3) if not suffix else None)
    return out


def rebuild():
    """刪掉上一輪做的 pauldron_* 再全部重做、匯出、驗收。"""
    for o in [o for o in bpy.data.objects if o.name.startswith("pauldron_")]:
        bpy.data.objects.remove(o)
    for me in [m for m in bpy.data.meshes if m.users == 0]:
        bpy.data.meshes.remove(me)
    r = run_all()
    return r, check()
