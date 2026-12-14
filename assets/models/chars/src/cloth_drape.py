# -*- coding: utf-8 -*-
# =====================================================================================================
# cloth_drape.py — 衣服用 Blender 布料模擬（Cloth）貼合身體，烘成固定網格（2026-12-14 建）
# =====================================================================================================
# 【這支是 Blender 端】Blender 4.3.2（筆電 4.2 布料結果不同，不要混用）。
#   2026-12-14 起改用本機 Blender MCP（C:/Users/ethan/Blender/blender-4.3.2-windows-x64，同版本）；以前在 DGX 跑，之後不要再開 DGX 的 Blender。
#   MCP 執行法見 assets/models/src_char/cloth_fit.py 檔頭（sys.argv 設好再 exec 這支；drape 會清空場景，先開空檔）。
#   跟 assets/models/src_char/cloth_fit.py（純 numpy 端）搭配：
#     1. body 模式：開 work/<檔>_props.blend（綁骨前、身體還是完整的），把完整身體（含衣服底下會被刪掉的皮膚）
#        的頂點、三角形、骨頭權重匯出成 npz（glTF 座標：Y 朝上、面向 −Z），給 cloth_fit.py 當碰撞面與權重來源。
#          blender -b work/13-guard_props.blend --python cloth_drape.py -- body guard13 out/13-guard_body.npz
#     2. drape 模式：讀 cloth_fit.py prep 產生的工作檔（每件衣服的模擬層網格、釘選權重、參數，依「內層 → 外層」排序），
#        在空場景裡：身體＝碰撞物件 → 依序對每件衣服跑 Cloth（縮布 shrink＋碰撞），模擬完套用修改器（烘成固定網格），
#        再把這件衣服加成碰撞物件給下一件用（外層衣服才會疊在內層外面）。結果寫回 npz。
#          blender -b --python cloth_drape.py -- drape jobs/13-guard_job.npz out/13-guard_drape.npz
#   遊戲執行時沒有布料物理，只用烘好的形狀（＋原本的布料骨頭彈簧），效能不變。
#
# 【模擬設定的理由】
#   - 衣服是 export 之後的 GLB 網格（已減面、UV 縫拆開）。cloth_fit.py prep 已經把頂點依位置合併（不然縫會裂開）、
#     只取「模擬層」（有厚度的衣服只拿主材質那一層，另一層與側邊之後照位移搬過去，厚度不變）。
#   - 縮布：Cloth 的 shrink_min＝靜止長度縮短的比例。配合身體碰撞（collision distance＝目標間隙），布會往身體收、
#     收到碰撞距離就停 → 貼身但不穿。縮布是等向的（長度也會縮），所以上緣（腰、領口、肩）用釘選群組固定，
#     下緣不釘：褲管、衣襬變短的量由 max_drop 限制（cloth_fit.py apply 會檢查衣襬高度）。
#   - 重力：貼身衣服（襯衫、褲子、背心）重力 0.3 倍（只要往身體收、不要下垂）；寬鬆衣服（裙、外袍、披風）1 倍。
#   - 每件衣服模擬完立刻 apply 修改器；碰撞物件用「已經烘好的網格」，不會再動。
# =====================================================================================================
import bpy, bmesh, sys, os, json, time
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
MODE = argv[0] if argv else ""


def gl2bl(P):
    """glTF（x, y 上, z 前為 −）→ Blender（x, y 前, z 上）"""
    P = np.asarray(P, float); return np.stack([P[:, 0], -P[:, 2], P[:, 1]], 1)


def bl2gl(P):
    P = np.asarray(P, float); return np.stack([P[:, 0], P[:, 2], -P[:, 1]], 1)


# =====================================================================================================
# body：匯出完整身體
# =====================================================================================================
def mode_body(name, out):
    body = bpy.data.objects[name + "_body"]; rig = bpy.data.objects[name + "_rig"]
    bones = [b.name for b in rig.data.bones]
    me = body.data
    gname = {g.index: g.name for g in body.vertex_groups}
    gi_b = body.vertex_groups["body"].index if "body" in body.vertex_groups else None
    nv = len(me.vertices)
    keep = np.zeros(nv, bool)
    J = np.zeros((nv, 8), np.int32); W = np.zeros((nv, 8), np.float32)
    bidx = {b: i for i, b in enumerate(bones)}
    for v in me.vertices:
        ws = []
        for g in v.groups:
            if gi_b is not None and g.group == gi_b and g.weight > 0.5: keep[v.index] = True
            n = gname[g.group]
            if n in bidx and g.weight > 0: ws.append((g.weight, bidx[n]))
        ws.sort(reverse=True)
        for k, (w, b) in enumerate(ws[:8]): J[v.index, k] = b; W[v.index, k] = w
    if gi_b is None: keep[:] = True
    P = np.array([tuple(body.matrix_world @ v.co) for v in me.vertices])
    tris = []
    for p in me.polygons:
        vs = list(p.vertices)
        if not keep[vs].all(): continue
        for k in range(1, len(vs) - 1): tris.append((vs[0], vs[k], vs[k + 1]))
    tris = np.array(tris, np.int64)
    # 只留身體頂點、重新編號
    idx = np.cumsum(keep) - 1
    heads = np.array([tuple(rig.matrix_world @ b.head_local) for b in rig.data.bones])
    tails = np.array([tuple(rig.matrix_world @ b.tail_local) for b in rig.data.bones])
    np.savez_compressed(out, V=bl2gl(P[keep]), F=idx[tris], J=J[keep], W=W[keep], bones=np.array(bones),
                        heads=bl2gl(heads), tails=bl2gl(tails))
    print("BODY_DONE", out, "頂點", int(keep.sum()), "三角形", len(tris), "骨頭", len(bones))


# =====================================================================================================
# drape：布料模擬
# =====================================================================================================
def mk_obj(name, V, F):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(p) for p in gl2bl(V)], [], [tuple(int(i) for i in f) for f in F])
    me.validate(); me.update()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    return ob


def collider(ob, outer, inner=0.015, friction=5.0):
    ob.modifiers.new("Collision", "COLLISION")
    ob.collision.thickness_outer = outer; ob.collision.thickness_inner = inner
    ob.collision.cloth_friction = friction; ob.collision.damping = 0.5


def mode_drape(job_path, out):
    t0 = time.time()
    job = np.load(job_path, allow_pickle=True)
    meta = json.loads(str(job["meta"]))
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    sc = bpy.context.scene
    body = mk_obj("body", job["body_V"], job["body_F"])
    collider(body, meta.get("body_outer", 0.004))
    res = {}
    done = []      # 已經烘好的衣服（加成碰撞物件）
    # 不模擬、只當碰撞物件的零件（例：胸甲、肩甲 → 外層披風／罩袍要蓋在外面）
    for st in meta.get("static", []):
        so = mk_obj(st["key"], job[st["key"] + "_V"], job[st["key"] + "_F"])
        collider(so, st.get("outer", 0.01)); done.append(so)
    for gi, g in enumerate(meta["garments"]):
        key = g["key"]
        V0 = job[key + "_V"]; F = job[key + "_F"]; pinw = job[key + "_pin"]
        ob = mk_obj(key, V0, F)
        # 群組：釘選（mass 群組，1＝完全固定）、縮布量（shrink 群組）
        vg = ob.vertex_groups.new(name="pin")
        for i, w in enumerate(pinw):
            if w > 0: vg.add([i], float(min(1.0, w)), "REPLACE")
        # （試過：rest shape key 當靜止形狀＝Cloth 的 rest_shape_key，Blender 4.3 背景模式完全沒作用，連 10×10 平面測試都不縮 → 不用，見 TOOLS.md）
        # 模擬層細分（subdiv 級）：遊戲網格很粗（三角形邊 3～5 cm），直接模擬時粗三角形會切進身體凸處，碰撞把整片布往外撐（試驗：襯衫間隙 8→15 mm）。
        #   細分後布能順著身體曲面貼；結果的位移再內插回原本的粗網格頂點。細分後的靜止位置另外輸出（<key>_V0）。
        if g.get("subdiv", 0) > 0:
            sm = ob.modifiers.new("Sub", "SUBSURF"); sm.subdivision_type = "SIMPLE"; sm.levels = sm.render_levels = g["subdiv"]
            bpy.context.view_layer.objects.active = ob; ob.select_set(True)
            bpy.ops.object.modifier_apply(modifier=sm.name); ob.select_set(False)
        res[key + "_V0"] = bl2gl(np.array([tuple(v.co) for v in ob.data.vertices]))
        sc.gravity = (0, 0, -9.81 * g.get("gravity", 1.0))
        sc.frame_start = 1; sc.frame_end = g["frames"] + 2
        m = ob.modifiers.new("Cloth", "CLOTH"); s = m.settings
        s.quality = g.get("quality", 8); s.mass = g.get("mass", 0.25)
        s.tension_stiffness = s.compression_stiffness = g.get("tension", 15)
        s.shear_stiffness = g.get("tension", 15) * 0.6
        s.bending_stiffness = g.get("bend", 0.5)
        s.air_damping = g.get("air", 2.0)
        s.vertex_group_mass = "pin"; s.pin_stiffness = g.get("pin_stiff", 1.0)
        s.shrink_min = g.get("shrink", 0.0)
        cs = m.collision_settings
        cs.distance_min = g.get("dist", 0.004); cs.collision_quality = g.get("cq", 5)
        cs.use_self_collision = False
        cs.use_collision = not g.get("nocoll", False)      # 試驗用：nocoll＝關掉碰撞
        m.point_cache.frame_start = 1; m.point_cache.frame_end = g["frames"] + 1
        # 只跟指定的碰撞物件碰：身體＋這件之前烘好、列在 under／static 裡的物件
        #   （用 Cloth 的「限定碰撞集合」collision_settings.collection：每件衣服開一個集合，把允許的碰撞物件連進去）
        allow = set(g.get("under", [])) | set(g.get("static", [])) | {"body"}
        coll = bpy.data.collections.new("col_" + key); sc.collection.children.link(coll)
        for o in [body] + done:
            if o.name in allow: coll.objects.link(o)
        cs.collection = coll
        print("  碰撞物件", key, sorted(o.name for o in coll.objects), flush=True)
        for f in range(1, g["frames"] + 1): sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get(); ev = ob.evaluated_get(dg)
        P = np.array([tuple(v.co) for v in ev.data.vertices])
        # 烘成固定網格：等同「套用 Cloth 修改器」。有 shape key 時 Blender 不能直接 apply → 讀出最後一格位置、拿掉修改器與 shape key、寫回頂點
        ob.modifiers.remove(m)
        if ob.data.shape_keys: ob.shape_key_clear()
        for i, p in enumerate(P): ob.data.vertices[i].co = p
        ob.data.update()
        sc.frame_set(1)
        res[key + "_P"] = bl2gl(P)
        bad = int(np.isnan(P).any(1).sum())
        mv = np.linalg.norm(bl2gl(P) - res[key + "_V0"], axis=1)
        print("DRAPE", key, "頂點", len(P), "位移中位 %.1f mm 最大 %.1f mm NaN %d" % (np.median(mv) * 1000, mv.max() * 1000, bad), flush=True)
        collider(ob, g.get("as_under_outer", 0.003))
        done.append(ob)
    np.savez_compressed(out, **res)
    print("DRAPE_DONE", out, "%.0f 秒" % (time.time() - t0))


if MODE == "body": mode_body(argv[1], argv[2])
elif MODE == "drape": mode_drape(argv[1], argv[2])
else: print("用法見檔頭"); sys.exit(1)
