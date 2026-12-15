# -*- coding: utf-8 -*-
"""
make_anime_c.py — 《符文劍》畫質「低」「中」的動漫風格 C（低多邊形＋漸層平塗）模型產生工具

【用途】
  使用者（2026-12-14）：「最低的 動漫風格的場景要整個按照動漫風格重建」；選了風格 C（assets/concept/anime-v1/C_street.jpg、C_forest.jpg）：
  三角面看得出來、不用貼圖、不用描邊、顏色用頂點色；低、中兩級用動漫場景，高、極高維持寫實。
  這支工具把任一個 glb（場景、道具、怪物）變成 <key>_ac_l.glb／<key>_ac_m.glb：
    1. 減面成低多邊形（Blender Decimate collapse；能對稱的模型開 use_symmetry）
    2. 原本的材質＋貼圖烘成「每個三角形一個顏色」（貼圖在三角形範圍內取 4 點平均）→ 每個材質量化成幾個平塗色帶（k-means），
       再加一點高度漸層（下暗上亮）、粉彩化（往白色 screen）、去一點彩度 → 寫進 COLOR_0（uint8）
    3. 不存貼圖、不存 UV、不存法線（three.js GLTFLoader 遇到沒有 NORMAL 會自動 flatShading → 每個面一個平面光影，就是「看得出三角面」）
    4. 位置用 KHR_mesh_quantization（int16）壓縮；材質依類別合併（ac_ground 地面／ac_wall 牆屋頂木頭／ac_plant 植物／ac_main 重點道具，
       遊戲用名稱找的 win、lamp_glow、warm_glow…照舊保留名稱）→ draw call 少很多
    5. 節點樹（名稱、位置、錨點 keeper_*）原封不動從來源 glb 抄過來（遊戲用 getObjectByName 找 step_broken、log_L、oven…）

  6. 第二版（使用者看第一版後：陰影要明顯但不要細微光影、牆地不要整片素色、牆上多窗、木箱 X 條）→ Blender 段第二步 anime_c_enhance.py：
     加窗戶、木箱 X 斜條、紋路切格（每格色差）、硬邊陰影（BVH 射線，烘成每個三角形「亮／影」旗標）；bake 依旗標乘陰影色、格子色差、房子色盤。

【2026-12-14 起 Blender 一律用本機 Blender 4.3.2＋MCP（使用者規定）】
  1. 一般 Python：build --mcp → 寫工作清單 JSON、印出要在 MCP 執行的程式碼（不自己開 Blender）。
  2. MCP（mcp__blender__execute_blender_code）執行印出來的程式碼：
       import sys; sys.argv = ['blender', '--', 'blender', r'<工作清單.json>', 'mcp']
       exec(open(r'<這支 .py>', encoding='utf-8').read(), {'__name__': '__main__', '__file__': r'<這支 .py>'})
     Blender 段只做：匯入來源 glb（不開 .blend，所以同一次呼叫就能做）→ 焊接、刪小零件、換樹、減面 → 每個網格的三角形、材質名、UV 存成 .npz。
     做完把場景清空（刪 bpy.data，不 read_factory_settings，不然會斷 MCP）。商店街一級約 20～40 秒。
  3. 回到一般 Python：bake --jobs <工作清單.json> → 讀 .npz＋來源 glb 的貼圖 → 上色、合併、量化、寫 glb。
  不需要減面的模型（rules decimate=false，例如本來就低面數的怪物）可以直接 bake --only <key>（不經 Blender，直接讀來源 glb 的三角形）。

【用法】（專案根目錄）
  python -X utf8 assets/models/src_lod/make_anime_c.py build --only street/street --levels l,m --mcp
  （MCP 執行印出來的程式碼）
  python -X utf8 assets/models/src_lod/make_anime_c.py bake --jobs assets/models/src_lod/work/anime_c/jobs.json
  python -X utf8 assets/models/src_lod/make_anime_c.py stats            # 跟現在的 低／中 比：三角形、draw call（primitive 數）、檔案大小
  商店街（street/street）bake 之後：coplanar_fix fix --off 0.003 到 0 → float_fix fix --batch → 再 coplanar_fix 到 0 →
  V0.3.13 刪看不到的面（最後一步；順序：產生 → 共面修正 → 刪看不到的面）：Blender MCP 跑 assets/models/src_scene/cull_hidden.py vis／apply（docs/experiments/CULL_HIDDEN_V0313.md）
  做完跑 python -X utf8 assets/models/src_lod/make_lods.py stats（lods.json 的 低／中 會優先用 _ac_l／_ac_m）和 python tools/build_models_index.py

【參數】都在 anime_c_rules.json（每個模型可以覆寫），由來與結果見 docs/experiments/ANIME_C.md：
  - min_part：外框對角線小於這個（公尺）的零件刪掉（釘子、木栓）；keep_small_mats 的材質不刪
    （V0.3.10 教訓：gilt 齒輪齒、iron 鐵片刪了會讓別的零件懸空；燈、窗、花、水果是重點）。商店街其實只刪到約 2,000 面。
  - drop_mats：alpha 卡片（葉簇、樹籬、草片）整片刪掉，留下內殼（*_shell）；風格 C 是實心塊體。
  - replace：整個網格換成程式產生的風格 C 物件（樹＝錐形樹幹＋二十面體樹冠，照原本樹的外框大小放，樹幹插進樹冠、底部貼地 → 不懸空）。
  - boxify（只有低）：13～complex_tris 面、封閉、填滿率 ≥ 值的零件換成外接方向盒（倒角方塊 → 12 面）。
  - complex_tris／complex_ratio／decimate_mats：只有列在 decimate_mats 的材質、超過 complex_tris 面的零件才 collapse 減面。
    商店街設成 []（不減）：建築是 1 萬多個小方塊，整體 collapse 減面把牆拆爛（懸空 1,973 群）；只減布也會讓布上的東西懸空。
  - contact_cull：被「別的零件」貼住蓋掉的面刪掉（4 個取樣點都落在方向相反、距離 −gap_in～+gap_out 的別零件三角形裡）。
  - view_boxes：鏡頭可能在的範圍（軸對齊盒）；從每個範圍都只看到背面的三角形刪掉；雙面（開口零件）不刪、朝上的面不刪（view_keep_up）。
  - bands：每個材質幾個色帶（低 1＝純平塗、中 3）；mat_bands 給多色貼圖（布、旗子）；jitter：每個三角形亮度 ±%（中，讓大牆面也有一塊塊面感）。
  - grad：高度漸層（y0～y1 公尺，底部 ×bottom、頂部 ×top）；pastel／sat／tint：粉彩化、彩度、暖色調（依類別）。
  - symmetry：減面時左右對稱（'X'，怪物用；整條街不對稱，null）。

【坑】（詳細數字在 ANIME_C.md）
  - 來源 glb 是量化過的：網格掛在 <名稱>_q 子節點，有非等比縮放 → Blender 段先把 _q 的區域矩陣乘進頂點再處理。
  - Blender 匯入會把座標從 Y 朝上換成 Z 朝上、UV 的 v 翻轉：存 npz 時換回 glTF（x, z, -y）、v→1-v。
  - mesh.materials.clear() 會把所有面的 material_index 歸 0 → 先存、換完寫回（第一版整條街每個網格只剩一個顏色）。
  - 街道材質在來源 glb 全部 doubleSided → 不能拿來判斷雙面；改成「有邊界邊的零件＝開口＝雙面」，記在 material_index＋材質數。
  - 接觸刪面一定要排除同一個零件：薄板（2 cm）自己的上下面方向相反、距離在 gap_in 內，會被互相判成蓋住。
  - KHR_texture_transform：Blender 匯入不改 UV → bake 時用來源 glb 材質的 transform 自己套。
  - 頂點色是線性空間（glTF 規定）；調色在 sRGB 算完再轉回線性。
  - 懸空檢查要用 bake --audit 的副本（材質原名）：合併成 ac_* 之後 scene_realism.py 認不出地面／葉片／發光體。
  - 診斷開關：環境變數 AC_NO_CONTACT=1、AC_NO_VIEW=1 關掉兩種刪面。
"""
import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(MODELS))
WORK = os.path.join(HERE, 'work', 'anime_c')
RULES = os.environ.get('AC_RULES') or os.path.join(HERE, 'anime_c_rules.json')      # AC_RULES＝換一份規則（例：重做第一版當效能對照）
LEVELS = ('l', 'm')


def fnm(name, pats):
    import fnmatch
    return any(fnmatch.fnmatchcase(name or '', p) for p in pats)


def base_mat(n):
    return n[:-4] if n and n.endswith('_end') else n


def rules_for(key):
    R = json.load(open(RULES, encoding='utf-8'))
    out = json.loads(json.dumps(R['defaults']))
    over = dict(R.get('monster', {})) if ('/' not in key and key not in R.get('models', {})) else {}   # assets/models 第一層＝怪物（glbmon）：共用 monster 規則
    over.update(R.get('models', {}).get(key, {}))
    for k, v in over.items():
        if k.startswith('_'):
            continue
        if isinstance(v, dict) and isinstance(out.get(k), dict) and k not in ('tris', 'min_ratio', 'min_part', 'bands', 'jitter'):
            out[k].update(v)
        else:
            out[k] = v
    return out


def lv_val(v, lv):
    return v[lv] if isinstance(v, dict) and lv in v else v


# ═════════════════════════ Blender 段（MCP 內執行）═════════════════════════
def bl_main(jobs_path, mcp=True):
    import bpy
    import bmesh
    import numpy as np
    from mathutils import Matrix, Vector

    def clear():
        for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.textures, bpy.data.node_groups,
                     bpy.data.collections, bpy.data.actions, bpy.data.armatures, bpy.data.cameras, bpy.data.lights):
            for d in list(coll):
                try:
                    coll.remove(d)
                except Exception:
                    pass

    jobs = json.load(open(jobs_path, encoding='utf-8'))
    for job in jobs:
        t0 = time.time()
        clear()
        bpy.ops.import_scene.gltf(filepath=job['src'])
        R = rules_for(job['key'])          # 每次重讀規則檔（工作清單裡的是建立當時的副本）
        # 每個網格資料一份（實例共用）：代表物件、使用次數
        datas = {}
        for ob in bpy.data.objects:
            if ob.type == 'MESH':
                d = datas.setdefault(ob.data.name, dict(ob=ob, n=0))
                d['n'] += 1
        coll = bpy.context.scene.collection
        work = {}
        posts = {}       # 木箱立柱（glTF 父空間外框），給 anime_c_enhance.crate_x
        for mname, d in datas.items():
            ob = d['ob']
            me = ob.data.copy(); me.name = 'ac_' + mname
            me.transform(ob.matrix_local)      # _q 子節點的量化縮放乘進來 → 父節點空間（公尺）
            mats = [s.material.name if s.material else '' for s in ob.material_slots]
            bm = bmesh.new(); bm.from_mesh(me)
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=R['weld'])
            # 刪 alpha 卡片材質
            dead = [f for f in bm.faces if f.material_index < len(mats) and fnm(base_mat(mats[f.material_index]), R['drop_mats'])]
            bmesh.ops.delete(bm, geom=dead, context='FACES')
            rep = R['replace'].get(mname)
            if rep and rep.get('type') == 'tree':
                bm = make_tree(bm, mats, rep, job['lv'], np, bmesh, Vector)
                # 樹冠、樹幹材質要在 slot 裡
                for mn in (rep['crown_mat'], rep['trunk_mat']):
                    if mn not in mats:
                        mats.append(mn)
                ci, ti = mats.index(rep['crown_mat']), mats.index(rep['trunk_mat'])
                for f in bm.faces:
                    f.material_index = ci if f.material_index == 0 else ti
            cplx = set()
            if not rep:
                # 零件（焊接後的連通成分）：小的刪掉；三角形多的（布、花攤、鐵件曲面…）標成「複雜」→ 等一下單獨減面
                mp = 0 if fnm(mname, R.get('keep_small_nodes', [])) else lv_val(R['min_part'], job['lv'])   # 這些網格的小零件是連接件（花攤木栓），刪了會懸空
                nmat0 = len(mats)
                bfill = (R.get('boxify') or {}).get(job['lv'])     # 只有列出的等級才換方向盒
                boxes = []

                def obb(vs):
                    c = vs.mean(0); U, S_, Vt = np.linalg.svd(vs - c, full_matrices=False)
                    loc = (vs - c) @ Vt.T; lo, hi = loc.min(0), loc.max(0)
                    return c, Vt, lo, hi

                def boxable(isl, fill):
                    vs_ = np.array([v.co[:] for g in isl for v in g.verts])
                    c, Vt, lo, hi = obb(vs_)
                    vol = abs(sum(g.calc_area() * (g.normal.dot(g.verts[0].co)) for g in isl)) / 3.0
                    return vol / max(1e-12, float(np.prod(hi - lo))) >= fill
                bmesh.ops.triangulate(bm, faces=bm.faces)
                bm.faces.ensure_lookup_table()
                seen = set(); kill = []
                for f in bm.faces:
                    if f.index in seen:
                        continue
                    st = [f]; isl = []; seen.add(f.index)
                    while st:
                        g = st.pop(); isl.append(g)
                        for e in g.edges:
                            for h in e.link_faces:
                                if h.index not in seen:
                                    seen.add(h.index); st.append(h)
                    cnt = {}
                    for g in isl:
                        cnt[g.material_index] = cnt.get(g.material_index, 0) + 1
                    mi = max(cnt, key=cnt.get)
                    keep = mi < len(mats) and fnm(base_mat(mats[mi]), R['keep_small_mats'])
                    vs = np.array([v.co[:] for g in isl for v in g.verts])
                    if mi < len(mats) and base_mat(mats[mi]) == 'beam':     # realism_lib.crate 的 3×3 cm 立柱（Blender Z 朝上 → glTF：x, z, -y）
                        ex = vs.max(0) - vs.min(0)
                        if ex[0] <= 0.05 and ex[1] <= 0.05 and 0.15 <= ex[2] <= 1.3:
                            lo_, hi_ = vs.min(0), vs.max(0)
                            posts.setdefault(mname, []).append((float(lo_[0]), float(hi_[0]), float(lo_[2]), float(hi_[2]), float(-hi_[1]), float(-lo_[1])))
                    if not keep and mp > 0 and np.linalg.norm(vs.max(0) - vs.min(0)) < mp:
                        kill += isl
                    elif bfill and 12 < len(isl) <= R['complex_tris'] and not any(e.is_boundary for g in isl for e in g.edges) and boxable(isl, bfill):
                        # 低畫質：倒角方塊、多面木條 → 換成外接方向盒（12 面）。外框不變 → 跟別的零件的接觸不變（不懸空）
                        boxes.append((obb(vs), mi)); kill += isl
                    else:
                        # 只減「規則列出的材質」的複雜零件（布）：木板、門、圓木減面後接觸點會跑掉 → 懸空（第一次 100 群，見 ANIME_C.md）
                        if len(isl) > R['complex_tris'] and mi < len(mats) and fnm(base_mat(mats[mi]), R.get('decimate_mats', ['*'])):
                            cplx.update(g.index for g in isl)
                        # 開口的零件（有邊界邊＝單片布、紙、旗子）要雙面；記在 material_index（＋原材質數），減面也會保留
                        if any(e.is_boundary for g in isl for e in g.edges):
                            for g in isl:
                                g.material_index += nmat0
                kill_i = {g.index for g in kill}
                # 換成方向盒（先記下來，刪完舊面再加，免得索引亂掉）
                add_boxes = boxes
                bc = bm.copy(); bc.faces.ensure_lookup_table()
                bmesh.ops.delete(bc, geom=[bc.faces[i] for i in range(len(bc.faces)) if i not in cplx], context='FACES')
                bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index in cplx or f.index in kill_i], context='FACES')
                for (c, Vt, lo, hi), mi in add_boxes:
                    corners = [c + Vt.T @ np.array([(lo, hi)[i >> k & 1][k] for k in range(3)]) for i in range(8)]
                    vv = [bm.verts.new(Vector(p.tolist())) for p in corners]
                    for q in ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)):
                        try:
                            f = bm.faces.new([vv[i] for i in q]); f.material_index = mi
                        except ValueError:
                            continue
                        f.normal_update()
                        if f.normal.dot(f.calc_center_median() - Vector(c.tolist())) < 0:     # 法線朝外
                            f.normal_flip()
            bmesh.ops.triangulate(bm, faces=bm.faces)
            parts = [('s', bm)] + ([('c', bc)] if cplx else [])
            for tag, b_ in parts:
                m_ = me.copy() if tag == 'c' else me
                b_.to_mesh(m_); b_.free()
                # 坑：materials.clear() 會把每個面的 material_index 全部歸 0（第一版整條街都只剩每個網格的第一個材質色）→ 先存起來、換完再寫回
                mi_ = np.empty(len(m_.polygons), np.int32); m_.polygons.foreach_get('material_index', mi_)
                m_.materials.clear()
                for mn in mats + mats:     # 後半＝雙面版（開口零件）
                    m_.materials.append(bpy.data.materials.get(mn))
                m_.polygons.foreach_set('material_index', mi_); m_.update()
                tob = bpy.data.objects.new('ac_' + mname + '_' + tag, m_); coll.objects.link(tob)
                work[(mname, tag)] = dict(ob=tob, n=d['n'], tris=len(m_.polygons), rep=bool(rep))
        # 只有「複雜零件」減面（建築是上萬個小方塊，collapse 減面會把牆、木條拆爛、到處懸空 → 不減，改在 bake 刪看不到的面）
        ratio = lv_val(R['complex_ratio'], job['lv'])
        dg = bpy.context.evaluated_depsgraph_get()
        out = {}
        before = after = 0
        for (mname, tag), w in work.items():
            ob = w['ob']
            if R['decimate'] and tag == 'c' and ratio < 0.999:
                md = ob.modifiers.new('dec', 'DECIMATE'); md.decimate_type = 'COLLAPSE'; md.ratio = ratio; md.use_collapse_triangulate = True
                if R.get('symmetry'):
                    md.use_symmetry = True; md.symmetry_axis = R['symmetry']
                dg.update()
                me2 = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
            else:
                me2 = ob.data
            n = len(me2.loops)
            co = np.empty(len(me2.vertices) * 3, np.float32); me2.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
            lv_ = np.empty(n, np.int32); me2.loops.foreach_get('vertex_index', lv_)
            ls = np.empty(len(me2.polygons), np.int32); me2.polygons.foreach_get('loop_start', ls)
            lt = np.empty(len(me2.polygons), np.int32); me2.polygons.foreach_get('loop_total', lt)
            pm = np.empty(len(me2.polygons), np.int32); me2.polygons.foreach_get('material_index', pm)
            ok = lt == 3
            L = (ls[ok][:, None] + np.arange(3)[None]).astype(np.int64)
            P = co[lv_[L]]                                   # (m,3,3) Blender 座標
            P = np.stack([P[..., 0], P[..., 2], -P[..., 1]], -1)   # → glTF（Y 朝上）
            if me2.uv_layers:
                uv = np.empty(n * 2, np.float32); me2.uv_layers[0].data.foreach_get('uv', uv); uv = uv.reshape(-1, 2)[L]
                uv[..., 1] = 1.0 - uv[..., 1]
            else:
                uv = np.zeros(P.shape[:2] + (2,), np.float32)
            mats = [m.name if m else '' for m in ob.data.materials][:len(ob.data.materials) // 2]
            if mname in out:     # 同一個網格的簡單＋複雜兩半接回去（材質清單一樣）
                o_ = out[mname]
                o_['P'] = np.concatenate([o_['P'], P]); o_['UV'] = np.concatenate([o_['UV'], uv]); o_['M'] = np.concatenate([o_['M'], pm[ok]])
            else:
                out[mname] = dict(P=P, UV=uv, M=pm[ok], mats=mats, n=w['n'])
            before += w['tris'] * w['n']; after += len(P) * w['n']
        # 第二步（2026-12-14 使用者看第一版後）：窗戶、木箱 X 木條、紋路切格、硬邊陰影 → anime_c_enhance.py
        ex = enhance(out, R, job, posts, np)
        np.savez_compressed(job['npz'], **{f'{k}|{a}': (v[a] if a != 'mats' else np.array(v[a])) for k, v in out.items() for a in ('P', 'UV', 'M', 'mats', 'O', 'Q', 'K', 'S')},
                            **{f'{k}|n': np.array(v['n']) for k, v in out.items()})
        print('  裝飾／陰影：%s' % ex)
        after = sum(len(v['P']) * v['n'] for v in out.values())
        print('%s %s：複雜零件減面比例 %.2f，三角形（畫出來的，刪小零件後）%d → %d，%.1f 秒' % (job['key'], job['lv'], ratio, before, after, time.time() - t0))
    clear()
    print('MCP 步驟結束')


def node_worlds(src):
    """每個網格名 → 它所有實例的父節點世界矩陣（glTF 座標；網格頂點已經在父空間）"""
    import numpy as np
    import struct
    b = open(src, 'rb').read(); n = struct.unpack('<I', b[12:16])[0]; j = json.loads(b[20:20 + n])
    out = {}

    def walk(ni, W):
        nd = j['nodes'][ni]
        if 'mesh' in nd:
            out.setdefault(j['meshes'][nd['mesh']].get('name', 'mesh%d' % nd['mesh']), []).append(W)
        W2 = W @ node_local(nd, np)
        for c in nd.get('children', []):
            walk(c, W2)
    for sc in j['scenes']:
        for ni in sc['nodes']:
            walk(ni, np.eye(4))
    return out


def enhance(out, R, job, posts, np):
    sys.path.insert(0, HERE)
    import importlib
    import anime_c_enhance as E
    importlib.reload(E)
    lv = job['lv']
    WS = node_worlds(job['src'])
    for mname, o in out.items():
        nm_ = max(1, len(o['mats']))
        o['O'] = o['M'] >= nm_; o['M'] = o['M'] % nm_
        o['Ws'] = WS.get(mname, [np.eye(4)])
        o['Q'] = np.full(len(o['P']), -1, np.int32); o['K'] = np.zeros(len(o['P']), np.int64); o['S'] = np.zeros(len(o['P']), np.uint8)
    rng = np.random.default_rng(20261214)
    E.STAT.clear()
    t0 = time.time()
    # V0.3.13（STREET_TRIM_V0313.md）：原本的窗加窗扇（要在加新窗之前找，不然會找到新窗的玻璃）
    sx, nsx = E.sashes_existing(out, R, lv)
    E.merge_parts(out, sx)
    nwin = E.windows(out, R, lv, rng)
    ncr = E.crate_x(out, posts, R, lv)
    # V0.3.13：沒收邊的稜線（R16）加收邊、簷口加雨水槽（用加完窗戶的幾何找路徑）
    sys.path.insert(0, os.path.join(MODELS, 'src_scene'))
    if os.path.isdir('C:/Users/ethan/Tools/blender_py311_site'):
        sys.path.insert(0, 'C:/Users/ethan/Tools/blender_py311_site')       # Blender 沒有 scipy（R16 的 KD 樹要用）
    trims, tst = E.trim_parts(out, R, lv)
    E.merge_parts(out, trims)
    gut, gst = E.gutters(out, R, lv)
    E.merge_parts(out, gut)
    v0313 = dict(sash_existing=nsx, sash_tris=sum(len(t) for t, _, _ in sx), trim=tst, trim_tris=sum(len(t) for t, _, _ in trims), gutters=gst, gutter_tris=sum(len(t) for t, _, _ in gut))
    t1 = time.time()
    nsl = 0
    for mname, o in out.items():
        if len(o['Ws']) == 1:
            nsl += E.slice_patterns(o, R, lv, o['Ws'][0])
    t2 = time.time()
    keep = set(R['keep_names'])
    SP = (R.get('shadow') or {}).get('split_mats', ['*'])
    st = E.shadows(out, R, lv, lambda mn: base_mat(mn) in keep, lambda mn: fnm(base_mat(mn), SP))
    t3 = time.time()
    for o in out.values():
        o.pop('Ws', None)
    return dict(windows=nwin, crates=ncr, v0313=v0313, slice_added=nsl, per_pattern=dict(E.STAT), shadow=st, sec=[round(t1 - t0, 1), round(t2 - t1, 1), round(t3 - t2, 1)])


def make_tree(bm, mats, rep, lv, np, bmesh, Vector):
    """照原本樹的外框做風格 C 的樹：n 邊錐形樹幹（從地面插進樹冠 40%）＋ 2～3 個二十面體樹冠（中心一顆大的，旁邊小的，彼此重疊）。
    回傳新的 bmesh（material_index 0＝樹冠、1＝樹幹）。"""
    crown, trunk = [], []
    for f in bm.faces:
        mn = base_mat(mats[f.material_index]) if f.material_index < len(mats) else ''
        (crown if fnm(mn, rep['crown_mats']) else trunk if fnm(mn, rep['trunk_mats']) else crown).append(f)
    def box(fs):
        vs = np.array([v.co[:] for f in fs for v in f.verts]) if fs else np.zeros((1, 3))
        return vs.min(0), vs.max(0)
    allv = np.array([v.co[:] for v in bm.verts])
    clo, chi = box(crown) if crown else (allv.min(0), allv.max(0))
    tlo, thi = box(trunk) if trunk else (allv.min(0), allv.min(0) + [0.3, 0.3, 2])
    bm.free()
    nb = bmesh.new()
    # 樹冠（Blender 座標，Z 朝上）
    c = (clo + chi) / 2; ext = chi - clo
    r = float(min(ext[0], ext[1]) * 0.5)
    hz = float(ext[2])
    n = lv_val(rep['crowns'], lv); sub = lv_val(rep['ico'], lv)
    rng = np.random.default_rng(7)
    balls = [(c + np.array([0, 0, -hz * 0.05]), max(r * 0.95, hz * 0.42))]
    for k in range(1, n):
        a = 2 * math.pi * k / max(1, n - 1) + 0.6
        balls.append((c + np.array([math.cos(a) * r * 0.45, math.sin(a) * r * 0.45, hz * (0.18 if k % 2 else -0.12)]), max(r, hz * 0.45) * 0.62))
    for (p, rr) in balls:
        g = bmesh.ops.create_icosphere(nb, subdivisions=sub, radius=float(rr))
        rot = rng.uniform(0, 2 * math.pi)
        for v in g['verts']:
            x, y, z = v.co
            v.co = Vector((x * math.cos(rot) - y * math.sin(rot), x * math.sin(rot) + y * math.cos(rot), z * 0.92)) + Vector(p.tolist())
        for f in {f for v in g['verts'] for f in v.link_faces}:
            f.material_index = 0
    # 樹幹：底部在原樹幹最低點（貼地），頂端插進樹冠中心以上
    tr = float(max(0.08, min(thi[0] - tlo[0], thi[1] - tlo[1]) * 0.5))
    tc = (tlo + thi) / 2
    z0 = float(tlo[2]); z1 = float(c[2])
    g = bmesh.ops.create_cone(nb, cap_ends=True, cap_tris=True, segments=lv_val(rep['trunk_sides'], lv), radius1=tr * 1.15, radius2=tr * 0.55, depth=z1 - z0)
    for v in g['verts']:
        v.co += Vector((float(tc[0]), float(tc[1]), (z0 + z1) / 2))
    for f in {f for v in g['verts'] for f in v.link_faces}:
        f.material_index = 1
    return nb


# ═════════════════════════ 一般 Python 段 ═════════════════════════
def model_src(key, lv=None):
    """來源檔：規則 src_lv＝true 時用同一級的寫實檔（<key>_l／_m，怪物的低模），沒有就用原檔"""
    if rules_for(key).get('src'):      # 規則指定來源（商店街：寫實版 street.glb 已經加了高清窗戶 → 動漫版從改之前的備份做，不疊兩次）
        return os.path.join(MODELS, rules_for(key)['src'])
    if lv and rules_for(key).get('src_lv'):
        for l2 in ('lm' if lv == 'l' else lv):      # 低沒有 _l 就用 _m（史萊姆、殭屍道士只有 _m）
            p = os.path.join(MODELS, key + '_' + l2 + '.glb')
            if os.path.exists(p):
                return p
    return os.path.join(MODELS, key + '.glb')


def out_path(key, lv):
    if os.environ.get('AC_OUT_DIR'):       # 試做／對照：輸出到別的資料夾，不蓋掉遊戲用的檔
        return os.path.join(os.environ['AC_OUT_DIR'], key.replace('/', '__') + '_ac_' + lv + '.glb')
    return os.path.join(MODELS, key + '_ac_' + lv + '.glb')


def cmd_build(a):
    os.makedirs(WORK, exist_ok=True)
    keys = a.only.split(',')
    jobs = []
    for key in keys:
        R = rules_for(key)
        for lv in a.levels.split(','):
            jobs.append(dict(key=key, lv=lv, src=model_src(key), rules=R, npz=os.path.join(WORK, key.replace('/', '__') + '_' + lv + '.npz')))
    jp = os.path.join(WORK, 'jobs.json')
    json.dump(jobs, open(jp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    me = os.path.abspath(__file__)
    print('在 Blender MCP 執行：')
    print("import sys; sys.argv = ['blender', '--', 'blender', r'%s', 'mcp']" % jp)
    print("exec(open(r'%s', encoding='utf-8').read(), {'__name__': '__main__', '__file__': r'%s'})" % (me, me))
    print('然後：python -X utf8 %s bake --jobs %s' % (os.path.relpath(me, ROOT), os.path.relpath(jp, ROOT)))


# ---------- 顏色 ----------
def srgb2lin(c):
    import numpy as np
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin2srgb(c):
    import numpy as np
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def kmeans(X, k, it=12):
    import numpy as np
    if len(X) <= k:
        return np.arange(len(X)), X.copy()
    L = X @ np.array([0.2126, 0.7152, 0.0722])
    C = np.array([X[np.argsort(L)[int((i + 0.5) / k * len(X))]] for i in range(k)])
    for _ in range(it):
        d = ((X[:, None] - C[None]) ** 2).sum(-1); lab = d.argmin(1)
        for i in range(k):
            if (lab == i).any():
                C[i] = X[lab == i].mean(0)
    return lab, C


def tex_small(im, S=64):
    """貼圖縮成 S×S（每格＝區域平均，線性空間）"""
    import numpy as np
    from PIL import Image
    a = np.asarray(im.convert('RGB').resize((S, S), Image.BOX), np.float64) / 255.0
    return srgb2lin(a)


def bake_one(job, np, SR):
    key, lv, R = job['key'], job['lv'], job['rules']
    j, binb = SR.load_glb(job['src'])
    imgs = SR.images_for(j, binb, job['src'])
    mat_src = {base_mat(m.get('name', '')): (i, m) for i, m in enumerate(j.get('materials', []))}
    small = {}
    # 網格資料
    if os.path.exists(job['npz']) and R['decimate']:
        Z = np.load(job['npz'])
        names = sorted({k.split('|')[0] for k in Z.files})
        data = {n: dict(P=Z[n + '|P'].astype(np.float64), UV=Z[n + '|UV'].astype(np.float64), M=Z[n + '|M'], mats=[str(x) for x in Z[n + '|mats']], n=int(Z[n + '|n'])) for n in names}
        for n in names:          # 第二步的旗標：O 雙面、Q 紋路編號、K 格子 key、S 陰影
            for a in ('O', 'Q', 'K', 'S'):
                if n + '|' + a in Z.files:
                    data[n][a] = Z[n + '|' + a]
    else:
        data = mesh_tris_from_glb(j, binb, SR, np, local=not R.get('quantize', True))
    for d in data.values():       # material_index ≥ 材質數＝開口零件（雙面）
        nm_ = max(1, len(d['mats']))
        d['O'] = d['M'] >= nm_ if 'O' not in d else d['O']
        d['M'] = d['M'] % nm_
    # 每個網格的父節點世界矩陣（實例取第一個）；高度漸層、看不到的面都用世界座標算
    PW = node_parent_world(j, np)
    parent_y = {k: float(v[1, 3]) for k, v in PW.items()}
    # 刪看不到的面：①被別的面貼住蓋掉（木條背面貼牆、石塊互相貼著的面）②從所有鏡頭範圍都只看得到背面（房子背面、屋頂背坡）
    cull_stats = [0, 0, 0]
    for mname, d in data.items():
        n_tri = len(d['P'])
        if n_tri == 0:
            continue
        ds = d['O']                # 雙面（開口零件）不刪：背面也看得到
        keep = np.ones(n_tri, bool)
        if R.get('contact_cull') and not os.environ.get('AC_NO_CONTACT'):
            # 切過紋路的格子（Q ≥ 0）不刪：牆切成小石塊後，角石背後整格被「蓋住」→ 刪掉後角石跟牆沒接觸（中畫質懸空 32 群）
            sl = (d['Q'] >= 0) if 'Q' in d else np.zeros(n_tri, bool)
            keep &= ~(contact_hidden(d['P'], R['contact_cull'], np) & ~ds & ~sl)
        inst = int(d.get('n', 1)) if 'n' in d else 1
        if R.get('view_boxes') and inst <= 1 and not os.environ.get('AC_NO_VIEW'):
            W = PW.get(mname, np.eye(4))
            Pw = d['P'] @ W[:3, :3].T + W[:3, 3]
            Nw, _ = tri_normals(Pw, np)
            # 朝上的面不刪：別的零件放在它上面（城牆頂的垛口、架上的東西）；刪了雖然看不到，接觸面沒了 → 懸空檢查 42 群（第二次的坑）
            keep &= ~(back_from_all(Pw, R['view_boxes'], np) & ~ds & (Nw[:, 1] < R.get('view_keep_up', 0.5)))
        cull_stats[0] += n_tri; cull_stats[1] += int((~keep).sum())
        for k_ in ('P', 'UV', 'M', 'O', 'Q', 'K', 'S'):
            if k_ in d:
                d[k_] = d[k_][keep]
    print('  刪看不到的面：%d / %d 三角形' % (cull_stats[1], cull_stats[0]))
    cls_of = {}

    def klass(mn):
        if mn in cls_of:
            return cls_of[mn]
        b = base_mat(mn)
        c = 'keep' if b in R['keep_names'] else next((c for c, pats in R['classes'].items() if fnm(b, pats)), 'main')
        cls_of[mn] = c
        return c
    rng = np.random.default_rng(12345)
    bands = lv_val(R['bands'], lv); jit = lv_val(R['jitter'], lv)
    G = R['grad']; tint = np.array(R['tint'])
    new_meshes = {}
    stats = dict(tris=0, prims=0)
    # 先把每個材質的所有三角形顏色收集起來（跨網格一起量化 → 同材質同一組色帶）
    per_mat = {}
    for mname, d in data.items():
        P, UV, M, mats = d['P'], d['UV'], d['M'], d['mats']
        for mi in np.unique(M):
            mn = mats[mi] if mi < len(mats) else ''
            sel = np.where(M == mi)[0]
            info = imgs.get(base_mat(mn), {})
            f = np.array(info.get('factor', [1, 1, 1, 1])[:3], float)
            if base_mat(mn) not in imgs and base_mat(mn) in mat_src:
                f = np.array(mat_src[base_mat(mn)][1].get('pbrMetallicRoughness', {}).get('baseColorFactor', [1, 1, 1, 1])[:3])
            col = np.tile(f, (len(sel), 1))
            if 'VC' in d:          # 頂點色模型（怪物）：每個三角形取三個角的平均（原本的每面色差 → 等一下 k-means 成幾個平塗色）
                col = col * d['VC'][sel].mean(1)
            if info.get('col') is not None:
                nm = info['name']
                if nm not in small:
                    small[nm] = tex_small(info['col'])
                T = small[nm]; S = T.shape[0]
                uv = UV[sel]
                tt = SR.uv_transform(j, mat_src[base_mat(mn)][0]) if base_mat(mn) in mat_src else None
                if tt:
                    uv = uv * np.array(tt.get('scale', [1, 1])) + np.array(tt.get('offset', [0, 0]))
                cen = uv.mean(1)
                pts = [cen] + [cen * (2 / 3) + uv[:, k] / 3 for k in range(3)]
                acc_ = 0
                for q in pts:
                    ix = (np.floor(np.mod(q[:, 0], 1.0) * S).astype(int)) % S
                    iy = (np.floor(np.mod(q[:, 1], 1.0) * S).astype(int)) % S
                    acc_ = acc_ + T[iy, ix]
                col = col * (acc_ / len(pts))
            per_mat.setdefault(mn, []).append((mname, sel, col))
    face_col = {mname: np.zeros((len(d['P']), 3)) for mname, d in data.items()}
    for mn, parts in per_mat.items():
        c = klass(mn)
        cols = np.concatenate([p[2] for p in parts])
        if c == 'keep':
            out = cols
        else:
            nb = bands
            for pat, v in R['mat_bands'].items():
                if fnm(base_mat(mn), [pat]):
                    nb = lv_val(v, lv)
            # 每個三角形亮度抖動（平的大面也有一塊塊面感），再 k-means 成 nb 個色帶
            jt = 1.0 + rng.uniform(-jit, jit, len(cols))[:, None]
            X = cols * jt
            lab, C = kmeans(X, nb)
            out = C[lab]
        o = 0
        for mname, sel, cc in parts:
            face_col[mname][sel] = out[o:o + len(sel)]; o += len(sel)
    # 2026-12-14 第二版：相鄰的房子牆面不同色（灰泥類材質依世界 x 分段＋街道南北側，換成粉彩色盤；不用貼圖）
    HP = R.get('house_palette')
    if HP:
        pal = srgb2lin(np.array([[int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)] for h in HP['colors']]))
        for mname, d in data.items():
            if d.get('n', 1) > 1 or not len(d['P']):
                continue
            W = PW.get(mname, np.eye(4))
            cw = d['P'].mean(1) @ W[:3, :3].T + W[:3, 3]
            hm = np.array([fnm(base_mat(d['mats'][mi]), HP['mats']) for mi in d['M']])
            if not hm.any():
                continue
            side = (cw[:, 2] > 0.5).astype(int)
            k = (np.floor((cw[:, 0] - HP.get('offset', 0)) / HP['bin']).astype(int) * 2 + side * 5) % len(pal)
            face_col[mname][hm] = pal[k[hm]]
    PATS = [p for p in R.get('patterns', []) if lv_val(p.get('on', True), lv)]
    SH = R.get('shadow') or {}
    # 每個角：高度漸層 → sRGB 調色 → 線性
    for mname, d in data.items():
        P, M, mats = d['P'], d['M'], d['mats']
        y = P[..., 1] + parent_y.get(mname, 0.0)
        k = np.clip((y - G['y0']) / (G['y1'] - G['y0']), 0, 1); k = k * k * (3 - 2 * k)
        gm = G['bottom'] + (G['top'] - G['bottom']) * k                                   # (m,3)
        cls = np.array([klass(mats[mi] if mi < len(mats) else '') for mi in M])
        lin = face_col[mname][:, None, :] * np.where((cls == 'keep')[:, None], 1.0, gm)[..., None]
        s = lin2srgb(lin)
        for c in set(cls.tolist()):
            sel = cls == c
            if c == 'keep':
                continue
            L_ = (s[sel] @ np.array([0.2126, 0.7152, 0.0722]))[..., None]
            v = L_ + (s[sel] - L_) * R['sat'][c]
            p = R['pastel'][c]
            v = 1 - (1 - v) * (1 - p)
            s[sel] = v * tint
        # 紋路：每一格一個色差（石板、石塊、木板、瓦列），硬邊（整個三角形同一色）
        if 'Q' in d and PATS:
            for qi, pat in enumerate(PATS):
                sel = d['Q'] == qi
                if sel.any():
                    tones = np.array(pat['tones'], float)
                    s[sel] *= tones[(d['K'][sel] * 2654435761 % 2 ** 32) % len(tones)][:, None, None]
        # 硬邊陰影：被擋住的面整個乘陰影色（偏紫、偏冷），沒有漸層
        if 'S' in d and SH.get('tint'):
            sel = (d['S'] == 1) & (cls != 'keep')
            s[sel] *= np.array(SH['tint'], float)
        d['C'] = srgb2lin(np.clip(s, 0, 1))
        d['cls'] = cls
    # 寫 glb
    j0 = json.loads(json.dumps(j))
    write_glb(job, j, data, R, np, SR, klass, stats)
    if job.get('audit'):
        # 懸空檢查用的副本：幾何一模一樣，但材質保留原名（scene_realism.py 依材質名分地面／葉片／發光體；合併成 ac_* 會全部認不出來）
        a_job = dict(job, out=os.path.join(WORK, os.path.basename(job['out']).replace('.glb', '_audit.glb')))
        write_glb(a_job, j0, data, R, np, SR, lambda mn: 'keep', dict(tris=0, prims=0))
        stats['audit'] = a_job['out']
    return stats


def tri_normals(P, np):
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    return n / np.maximum(ln, 1e-12), ln[:, 0]


def back_from_all(Pw, boxes, np):
    """三角形（世界座標）從每個鏡頭範圍（軸對齊盒）的每個角都看到背面 → True。
    平面三角形：n·q 在盒子角上取最大值；最大值 ≤ n·c＋1 cm → 整個盒子都在三角形平面背後。"""
    N, ln = tri_normals(Pw, np)
    c = Pw.mean(1)
    nd = (N * c).sum(1)
    vis = np.zeros(len(Pw), bool)
    for b in boxes:
        lo, hi = np.array(b['lo'], float), np.array(b['hi'], float)
        mx = np.where(N > 0, N * hi, N * lo).sum(1)
        vis |= mx > nd - 0.01
    return ~vis & (ln > 1e-10)


def contact_hidden(P, cfg, np):
    """被貼住的面：三角形的 4 個取樣點（重心＋3 個往重心縮 shrink 的頂點）每一點都落在某個「方向相反、
    距離在 −gap_in～+gap_out 內」的三角形裡面（投影到那個三角形平面）→ 這個面被蓋住、看不到。
    向量化：B 三角形依外框塞進 0.5 m 格子；取樣點查同格的 B。"""
    m = len(P)
    if m < 2:
        return np.zeros(m, bool)
    N, ln = tri_normals(P, np)
    c = P.mean(1)
    sh = cfg['shrink']
    S = np.concatenate([c[:, None], P * (1 - sh) + c[:, None] * sh], 1)     # (m,4,3)
    cell = 0.5
    lo = np.floor(P.min(1) / cell).astype(np.int64); hi = np.floor(P.max(1) / cell).astype(np.int64)
    span = hi - lo + 1
    tot = span.prod(1)
    big = tot > 4000            # 超大的三角形（地面）不放進格子（不會被拿來當「蓋住別人」的面也無妨：地面上的東西底面另外看）
    bi = np.repeat(np.arange(m)[~big], tot[~big])
    # 每個 B 展開它覆蓋的格子
    offs = np.concatenate([np.arange(t) for t in tot[~big]]) if (~big).any() else np.zeros(0, np.int64)
    sp = span[bi]
    ox = offs % sp[:, 0]; oy = (offs // sp[:, 0]) % sp[:, 1]; oz = offs // (sp[:, 0] * sp[:, 1])
    cx = lo[bi, 0] + ox; cy = lo[bi, 1] + oy; cz = lo[bi, 2] + oz
    K = lambda x, y, z: (x + 100000) * 10 ** 12 + (y + 100000) * 10 ** 6 + (z + 100000)
    bk = K(cx, cy, cz)
    order = np.argsort(bk); bk = bk[order]; bi = bi[order]
    Sf = S.reshape(-1, 3)
    sc = np.floor(Sf / cell).astype(np.int64)
    sk = K(sc[:, 0], sc[:, 1], sc[:, 2])
    l_ = np.searchsorted(bk, sk, 'left'); r_ = np.searchsorted(bk, sk, 'right')
    cnt = r_ - l_
    si = np.repeat(np.arange(len(Sf)), cnt)
    pos = np.concatenate([np.arange(a, b) for a, b in zip(l_[cnt > 0], r_[cnt > 0])]) if cnt.any() else np.zeros(0, np.int64)
    bj = bi[pos]
    ta = si // 4
    lab = part_labels(P, np)
    # 只算「別的零件」：同一個零件自己的上下面（薄板 2 cm 厚）方向相反、距離又在 gap_in 內，會互相判成蓋住 → 薄板兩大面都被刪（第一版的坑，flower_stall 木條懸空）
    ok = (lab[bj] != lab[ta]) & ((N[ta] * N[bj]).sum(1) < -cfg['cos'])
    si, bj, ta = si[ok], bj[ok], ta[ok]
    q = Sf[si]
    A, B_, C = P[bj, 0], P[bj, 1], P[bj, 2]
    s = ((q - A) * N[bj]).sum(1)
    ok = (s > -cfg['gap_in']) & (s < cfg['gap_out'])
    si, bj, q, A, B_, C, s = si[ok], bj[ok], q[ok], A[ok], B_[ok], C[ok], s[ok]
    qp = q - s[:, None] * N[bj]
    v0, v1, v2 = C - A, B_ - A, qp - A
    d00 = (v0 * v0).sum(1); d01 = (v0 * v1).sum(1); d02 = (v0 * v2).sum(1); d11 = (v1 * v1).sum(1); d12 = (v1 * v2).sum(1)
    den = np.maximum(d00 * d11 - d01 * d01, 1e-18)
    u = (d11 * d02 - d01 * d12) / den; v = (d00 * d12 - d01 * d02) / den
    inside = (u >= -1e-4) & (v >= -1e-4) & (u + v <= 1 + 1e-4)
    cov = np.zeros(len(Sf), bool); cov[si[inside]] = True
    return cov.reshape(m, 4).all(1) & (ln > 1e-10)


def part_labels(P, np):
    """每個三角形屬於哪個零件（頂點 0.1 mm 焊接後的連通成分）"""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    V = P.reshape(-1, 3)
    _, inv = np.unique(np.round(V / 1e-4).astype(np.int64), axis=0, return_inverse=True)
    I = inv.ravel().reshape(-1, 3); nv = int(I.max()) + 1
    r = np.concatenate([I[:, 0], I[:, 1]]); c = np.concatenate([I[:, 1], I[:, 2]])
    _, lab = connected_components(coo_matrix((np.ones(len(r)), (r, c)), shape=(nv, nv)), directed=False)
    return lab[I[:, 0]]


def node_parent_world(j, np):
    out = {}

    def walk(ni, W):
        n = j['nodes'][ni]
        W2 = W @ node_local(n, np)
        if 'mesh' in n:
            mn = j['meshes'][n['mesh']].get('name', 'mesh%d' % n['mesh'])
            out.setdefault(mn, W)      # 父節點的世界矩陣（網格頂點已在父空間）
        for c in n.get('children', []):
            walk(c, W2)
    for sc in j['scenes']:
        for ni in sc['nodes']:
            walk(ni, np.eye(4))
    return out


def node_local(n, np):
    if 'matrix' in n:
        return np.array(n['matrix']).reshape(4, 4).T
    x, y, z, w = n.get('rotation', [0, 0, 0, 1])
    Rm = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                   [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                   [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    M = np.eye(4); M[:3, :3] = Rm @ np.diag(n.get('scale', [1, 1, 1])); M[:3, 3] = n.get('translation', [0, 0, 0])
    return M


def mesh_tris_from_glb(j, binb, SR, np, local=False):
    """不減面的模型：直接讀來源 glb 每個網格的三角形（套上 _q 節點的區域矩陣 → 父空間）。
    local＝True（怪物：網格掛在會動的零件節點上，節點變換不能動）→ 頂點留在網格自己的空間；有 COLOR_0 的另存每個角的顏色 VC。
    鍵用 '#網格編號'（怪物的網格名稱會重複）。"""
    loc = {}
    for n in j['nodes']:
        if 'mesh' in n:
            loc.setdefault(n['mesh'], node_local(n, np))
    out = {}
    for mi, me in enumerate(j['meshes']):
        Ps, UVs, Ms, mats, VCs = [], [], [], [], []
        W = np.eye(4) if local else loc.get(mi, np.eye(4))
        for p in me['primitives']:
            P = SR.acc(j, binb, p['attributes']['POSITION']) @ W[:3, :3].T + W[:3, 3]
            I = SR.acc(j, binb, p['indices']).astype(np.int64).reshape(-1, 3) if 'indices' in p else np.arange(len(P)).reshape(-1, 3)
            UV = SR.acc(j, binb, p['attributes']['TEXCOORD_0']) if 'TEXCOORD_0' in p['attributes'] else np.zeros((len(P), 2))
            mn = j['materials'][p['material']].get('name', '') if p.get('material') is not None else ''
            if mn not in mats:
                mats.append(mn)
            Ps.append(P[I]); UVs.append(UV[I]); Ms.append(np.full(len(I), mats.index(mn)))
            if 'COLOR_0' in p['attributes']:
                VCs.append(SR.acc(j, binb, p['attributes']['COLOR_0'])[:, :3][I])
            else:
                VCs.append(np.ones(I.shape + (3,)))
        out[('#%d' % mi) if local else me.get('name', 'mesh%d' % mi)] = dict(P=np.concatenate(Ps), UV=np.concatenate(UVs), M=np.concatenate(Ms), mats=mats, VC=np.concatenate(VCs))
    return out


def write_glb(job, j, data, R, np, SR, klass, stats):
    B = SR.Builder()
    # 材質：類別合併（雙面的另外一組）＋保留名稱的
    new_mats, mat_idx = [], {}
    src_m = {m.get('name', ''): m for m in j.get('materials', [])}

    def mat_for(mn, ds):
        c = klass(mn)
        sm = src_m.get(mn, {})
        if c == 'keep':          # 遊戲用名稱找的材質（win、lamp_glow…）：名稱不變、照舊雙面（面數很少）
            ds = True
        name = base_mat(mn) if c == 'keep' else 'ac_' + c + ('_ds' if ds else '')
        if name not in mat_idx:
            m = dict(name=name, pbrMetallicRoughness=dict(baseColorFactor=[1, 1, 1, 1], metallicFactor=0.0, roughnessFactor=1.0))
            if ds:
                m['doubleSided'] = True
            if c == 'keep':
                for k in ('emissiveFactor', 'extensions'):
                    if k in sm:
                        m[k] = json.loads(json.dumps(sm[k]))
            mat_idx[name] = len(new_mats); new_mats.append(m)
        return mat_idx[name]
    name2mesh = {me.get('name', 'mesh%d' % i): i for i, me in enumerate(j['meshes'])}
    qparams = {}
    for mname, d in data.items():
        mi = int(mname[1:]) if mname.startswith('#') else name2mesh[mname]
        P, C, M, mats = d['P'], d['C'], d['M'], d['mats']
        if len(P) == 0:
            j['meshes'][mi]['primitives'] = []
            continue
        lo, hi = P.reshape(-1, 3).min(0), P.reshape(-1, 3).max(0)
        qparams[mi] = (lo, hi)
        ext = np.maximum(hi - lo, 1e-6)
        groups = {}
        O = d['O']
        for t, m_ in enumerate(M):
            groups.setdefault(mat_for(mats[m_] if m_ < len(mats) else '', bool(O[t])), []).append(t)
        prims = []
        for gi, tl in groups.items():
            tl = np.array(tl)
            Pc = P[tl].reshape(-1, 3); Cc = C[tl].reshape(-1, 3)
            q = np.round((Pc - (lo + hi) / 2) / (ext / 2) * 32767).clip(-32767, 32767).astype(np.int16)
            c8 = np.round(np.clip(Cc, 0, 1) * 255).astype(np.uint8)
            key = np.concatenate([q.astype(np.int64), c8.astype(np.int64)], 1)
            uk, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
            inv = inv.ravel()
            # 用不用索引：直接比位元組（每頂點 12 B；索引 uint16 2 B／uint32 4 B）
            ib = 2 if len(uk) < 65536 else 4
            use_idx = len(uk) * 12 + len(q) * ib < len(q) * 12
            if use_idx:
                q, c8 = q[first], c8[first]
            c4 = np.full((len(c8), 4), 255, np.uint8); c4[:, :3] = c8
            if R.get('quantize', True):
                q4 = np.zeros((len(q), 4), np.int16); q4[:, :3] = q
                na = {'POSITION': B.add(q4, 5122, 'VEC3', 34962, normalized=True, stride=8)}
                B.accs[na['POSITION']]['min'] = [int(v) for v in q.min(0)]; B.accs[na['POSITION']]['max'] = [int(v) for v in q.max(0)]
            else:      # 怪物：零件節點會動（程序動畫照節點名稱），不能加量化子節點 → 位置存 float32、節點變換不動
                Pf = (Pc[first] if use_idx else Pc).astype(np.float32)
                na = {'POSITION': B.add(Pf, 5126, 'VEC3', 34962, minmax=True)}
            na['COLOR_0'] = B.add(c4, 5121, 'VEC4', 34962, normalized=True)
            pr = dict(attributes=na, material=gi, mode=4)
            if use_idx:
                idx = inv.astype(np.uint16 if len(q) < 65536 else np.uint32)
                pr['indices'] = B.add(idx, 5123 if idx.dtype == np.uint16 else 5125, 'SCALAR', 34963)
            prims.append(pr)
        j['meshes'][mi]['primitives'] = prims
    # 節點：網格掛的節點（_q）改成新的量化參數
    cnt = {}
    for n in j['nodes']:
        if 'mesh' in n:
            cnt[n['mesh']] = cnt.get(n['mesh'], 0) + 1
            if n['mesh'] in qparams and R.get('quantize', True):
                lo, hi = qparams[n['mesh']]
                for k in ('matrix', 'rotation'):
                    n.pop(k, None)
                n['translation'] = ((lo + hi) / 2).tolist(); n['scale'] = (np.maximum(hi - lo, 1e-6) / 2).tolist()
            elif not j['meshes'][n['mesh']]['primitives']:
                n.pop('mesh')
    for mi, me in enumerate(j['meshes']):
        stats['tris'] += sum(B.accs[p['indices']]['count'] // 3 if 'indices' in p else B.accs[p['attributes']['POSITION']]['count'] // 3 for p in me['primitives']) * cnt.get(mi, 0)
        stats['prims'] += len(me['primitives']) * cnt.get(mi, 0)
    j['materials'] = new_mats
    for k in ('textures', 'images', 'samplers'):
        j.pop(k, None)
    used = (['KHR_mesh_quantization'] if R.get('quantize', True) else []) + (['KHR_materials_emissive_strength'] if any('extensions' in m for m in new_mats) else [])
    j['extensionsUsed'] = used
    if R.get('quantize', True):
        j['extensionsRequired'] = ['KHR_mesh_quantization']
    else:
        j.pop('extensionsRequired', None)
    j['bufferViews'] = B.views; j['accessors'] = B.accs; j['buffers'] = [dict(byteLength=len(B.buf))]
    j.setdefault('asset', {})['generator'] = 'make_anime_c.py（動漫風格 C）'
    SR.save_glb(job['out'], j, B.buf)
    stats['bytes'] = os.path.getsize(job['out'])


def SRmod():
    sys.path.insert(0, os.path.join(MODELS, 'src_scene'))
    import scene_realism as SR
    return SR


def cmd_bake(a):
    import numpy as np
    SR = SRmod()
    jobs = json.load(open(a.jobs, encoding='utf-8')) if a.jobs else [dict(key=k, lv=lv, src=model_src(k, lv), rules=rules_for(k), npz=os.path.join(WORK, k.replace('/', '__') + '_' + lv + '.npz')) for k in a.only.split(',') for lv in a.levels.split(',')]
    for job in jobs:
        job['rules'] = rules_for(job['key'])          # 調色參數改了不用重跑 Blender
        job['out'] = out_path(job['key'], job['lv'])
        # 使用者規定：人、人形的外觀改動要先看圖 → 人形怪物先輸出到 work/anime_c/preview/（遊戲讀不到），看過再搬（AC_HUMANOID_OK=1）
        if job['key'] in job['rules'].get('humanoid_preview', []) and not os.environ.get('AC_HUMANOID_OK') and not os.environ.get('AC_OUT_DIR'):
            os.makedirs(os.path.join(WORK, 'preview'), exist_ok=True)
            job['out'] = os.path.join(WORK, 'preview', job['key'] + '_ac_' + job['lv'] + '.glb')
        t0 = time.time()
        job['audit'] = a.audit
        st = bake_one(job, np, SR)
        print('%s %s → %s：%d 三角形、%d primitive、%.2f MB（%.1f 秒）' % (job['key'], job['lv'], os.path.relpath(job['out'], ROOT), st['tris'], st['prims'], st['bytes'] / 1e6, time.time() - t0))


def cmd_check(a):
    """結構檢查（使用者：有骨架或動畫的不能壞）：動漫檔跟來源比 節點（名稱、變換、extras、父子）、網格數、骨架（skin 數、骨頭數）、
    動畫數、權重和＝1。怪物的程序動畫靠節點名稱與原點 → 節點必須一模一樣。"""
    SR = SRmod()
    import numpy as np
    bad = 0
    for key in a.only.split(','):
        R = rules_for(key)
        for lv in a.levels.split(','):
            src = model_src(key, lv)
            outp = out_path(key, lv)
            if key in R.get('humanoid_preview', []) and not os.path.exists(outp):
                outp = os.path.join(WORK, 'preview', key + '_ac_' + lv + '.glb')
            j0, _ = SR.load_glb(src); j1, b1 = SR.load_glb(outp)
            msg = []
            if len(j0['nodes']) != len(j1['nodes']):
                msg.append('節點數 %d≠%d' % (len(j0['nodes']), len(j1['nodes'])))
            else:
                for n0, n1 in zip(j0['nodes'], j1['nodes']):
                    if R.get('quantize', True) and n0.get('name', '').endswith('_q'):
                        continue
                    for k in ('name', 'translation', 'rotation', 'scale', 'matrix', 'children', 'extras', 'skin'):
                        if n0.get(k) != n1.get(k):
                            msg.append('節點 %s 的 %s 不同' % (n0.get('name'), k)); break
            for k in ('meshes', 'skins', 'animations'):
                if len(j0.get(k, [])) != len(j1.get(k, [])):
                    msg.append('%s 數 %d≠%d' % (k, len(j0.get(k, [])), len(j1.get(k, []))))
            nj = [len(s_['joints']) for s_ in j1.get('skins', [])]
            for me in j1['meshes']:
                for pr in me['primitives']:
                    if 'WEIGHTS_0' in pr['attributes']:
                        w = SR.acc(j1, b1, pr['attributes']['WEIGHTS_0'])
                        if np.abs(w.sum(1) - 1).max() > 0.01:
                            msg.append('權重和不是 1')
            bad += bool(msg)
            print('%-10s %s  節點 %d、網格 %d、骨架 %s、動畫 %d  %s' % (key, lv, len(j1['nodes']), len(j1['meshes']), nj or 0, len(j1.get('animations', [])), 'OK' if not msg else '!! ' + '；'.join(msg[:4])))
    print('結構檢查完成，問題 %d 個' % bad)


def cmd_stats(a):
    SR = SRmod()
    import numpy as np
    keys = a.only.split(',') if a.only else sorted({os.path.relpath(os.path.join(dp, f), MODELS).replace('\\', '/').rsplit('_ac_', 1)[0]
                                                    for dp, _, fs in os.walk(MODELS) if os.sep + 'work' + os.sep not in dp + os.sep for f in fs if '_ac_' in f and f.endswith('.glb') and '_audit' not in f})
    print('| 模型 | 等級 | 現在 三角形 | 動漫C 三角形 | 現在 primitive | 動漫C primitive | 現在 MB | 動漫C MB |')
    print('|---|---|---:|---:|---:|---:|---:|---:|')
    for key in keys:
        for lv in LEVELS:
            cur = os.path.join(MODELS, key + '_' + lv + '.glb')
            new = out_path(key, lv)
            r = []
            for p in (cur, new):
                if not os.path.exists(p):
                    r.append(None); continue
                j, _ = SR.load_glb(p)
                cnt = {}
                for n in j['nodes']:
                    if 'mesh' in n:
                        cnt[n['mesh']] = cnt.get(n['mesh'], 0) + 1
                tr = sum((j['accessors'][pr['indices']]['count'] if 'indices' in pr else j['accessors'][pr['attributes']['POSITION']]['count']) // 3 * cnt.get(i, 0)
                         for i, me in enumerate(j['meshes']) for pr in me['primitives'])
                pc = sum(len(me['primitives']) * cnt.get(i, 0) for i, me in enumerate(j['meshes']))
                r.append((tr, pc, os.path.getsize(p) / 1e6))
            f = lambda x, i, fm: (fm % x[i]) if x else '—'
            print('| %s | %s | %s | %s | %s | %s | %s | %s |' % (key, {'l': '低', 'm': '中'}[lv], f(r[0], 0, '{:,}'.format) if False else (('{:,}'.format(r[0][0])) if r[0] else '—'),
                                                         ('{:,}'.format(r[1][0])) if r[1] else '—', f(r[0], 1, '%d'), f(r[1], 1, '%d'), f(r[0], 2, '%.2f'), f(r[1], 2, '%.2f')))


if __name__ == '__main__':
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    if argv and argv[0] == 'blender':
        bl_main(argv[1], mcp=len(argv) > 2 and argv[2] == 'mcp')
    else:
        import argparse
        ap = argparse.ArgumentParser(description='動漫風格 C（低多邊形＋漸層平塗）模型產生工具')
        sp = ap.add_subparsers(dest='cmd', required=True)
        b = sp.add_parser('build'); b.add_argument('--only', required=True); b.add_argument('--levels', default='l,m'); b.add_argument('--mcp', action='store_true')
        k = sp.add_parser('bake'); k.add_argument('--jobs'); k.add_argument('--only'); k.add_argument('--levels', default='l,m')
        k.add_argument('--audit', action='store_true', help='另存懸空檢查用副本（材質原名）到 work/anime_c/*_audit.glb')
        s = sp.add_parser('stats'); s.add_argument('--only')
        c = sp.add_parser('check'); c.add_argument('--only', required=True); c.add_argument('--levels', default='l,m')
        a = ap.parse_args(argv)
        {'build': cmd_build, 'bake': cmd_bake, 'stats': cmd_stats, 'check': cmd_check}[a.cmd](a)
