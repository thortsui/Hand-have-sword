# -*- coding: utf-8 -*-
"""
make_toon_lod.py — 《符文劍》人物「低／中」畫質的動漫風低面數模型產生工具（第一階段原型：01-hero、03-fiancee）

【用途】
  使用者（2026-12-14）：「把大部分都面數的部分改成低面數的模型配上一張貼圖，人臉從 3D 的寫實風格改成類似動漫的風格，
  就可以有效省下眼睛、睫毛這些更細節更真實的面數，來減少效能的消耗以及資訊載入的數量」。使用者選：低、中＝動漫臉；高、極高＝維持寫實。
  這支腳本把一個寫實人物 GLB（MPFB2 身體＋布料衣服＋髮片，約 20 個材質、20 張以上貼圖）變成：
    - 一個網格、一個 primitive、一個材質（＝1 個 draw call）、一張合成貼圖（WebP，含透明度給髮片用）
    - 拿掉寫實眼球、睫毛、淚線、眼窩陰影（eyeocc）、眉毛網格（03 有）；眼睛的洞用三角形補起來
    - 臉的正面另外切一塊「臉卡」：正面投影的 UV，在貼圖上直接畫動漫眼睛（大眼、虹膜漸層、兩個高光、粗上眼線）、眉毛、簡化鼻子、嘴
    - 臉部法線往「橢球」方向拉（動漫 3D 角色常用的臉部法線修正）：toon 光影下鼻子、眼窩不會出現一塊塊寫實陰影
    - 骨架節點、skin（反綁定矩陣）、動畫「原封不動」從來源檔抄過來 → chars.js 的動畫、布料彈簧骨頭照常
    - 頂點資料用 KHR_mesh_quantization 壓縮（法線 int8、UV uint16、權重 uint8），檔案更小

【2026-12-14 起 Blender 改用本機 Blender MCP（使用者規定）】
  本機 Blender 4.3.2：C:/Users/ethan/Blender/blender-4.3.2-windows-x64/blender.exe（MCP 工具 mcp__blender__execute_blender_code）。
  1. 一般 Python：加 --mcp → 只寫工作清單、印出要在 MCP 執行的程式碼，不自己開 Blender。
  2. MCP 執行印出來的程式碼：
       import sys; sys.argv = ['blender', '--', 'blender', r'<工作清單.json>', 'mcp']
       exec(open(r'<這支 .py>', encoding='utf-8').read(), {'__name__': '__main__', '__file__': r'<這支 .py>'})
     mcp 模式：清場改成刪 bpy.data（不 read_factory_settings，不然會斷 MCP），結束不 sys.exit，做完把場景清空（留給下一個人）。
     工作很多時分批（MCP 單次呼叫有時間上限）：清單 JSON 可以自己切成幾份。
  3. 回到一般 Python 做後段（見各工具的 --mcp 說明）。
  命令列仍可用（BLENDER＝4.3.2，同一時間只開一個 Blender）。
  make_toon_lod 的後段：同一行指令把 --mcp 換成 --skip-blender。

【用法】（專案根目錄；Blender 一律自動包 local_run.py 防閃退閘門；筆電同時最多 2 個重工作，開之前 tasklist 看 blender.exe 數量）
  python -X utf8 assets/models/src_lod/make_toon_lod.py build                           # 全部人物（chars/ 裡有 <id>_m.glb 的）× 低、中
  python -X utf8 assets/models/src_lod/make_toon_lod.py build --only 01-hero            # 只做主角（例：主角換臉後重產生）
  python -X utf8 assets/models/src_lod/make_toon_lod.py build --skip 01-hero --levels l # 跳過某些人、只做某一級
  python -X utf8 assets/models/src_lod/make_toon_lod.py build --out <資料夾>             # 輸出到別處（試做；預設直接寫 assets/models/chars/<id>_toon_l.glb／_toon_m.glb）
  python -X utf8 assets/models/src_lod/make_toon_lod.py check                           # 骨架／動畫跟原檔比對、三角形、材質數、大小
  做完一定要跑 python -X utf8 assets/models/src_lod/make_lods.py stats（更新 lods.json 的雜湊，玩家快取才會換新檔）
  參數：--atlas-png 另存貼圖 PNG（assets/models/src_lod/work/toon）；--skip-blender 只重跑組合（用上次的 Blender 暫存檔）；--no-guard 不包 local_run（DGX 上用）
  檔名：動漫版另外取名 _toon_l／_toon_m，不覆蓋寫實的 _m：_m 是這支工具的來源，也是臉部流程（export.py、face_gls_apply.py）會重寫的檔，
        覆蓋的話兩邊會互相蓋掉；遊戲用哪個檔由 lods.json 決定（make_lods.py level_files：人物的 低／中 優先用 _toon_l／_toon_m）。

【流程】
  1. Blender（bl_main）：匯入來源（<id>_m.glb，手機版）→ 刪眼球／睫毛／淚線／eyeocc／眉毛網格 → 身體依位置合併頂點 →
     找臉上「離眼球中心 2.5 cm 內」的破洞邊界 → triangle_fill 補起來（不加新頂點，權重照舊；UV、法線抄同一頂點的其他角落；
     面的方向依原法線翻正，因為雙面材質在 three.js 會把背面法線反過來，方向錯會整塊變暗）→
     髮片整片隔幾片刪幾片（不 decimate，會破洞）→ 其他依預算 decimate（臉部另給比例）→ 匯出暫存 GLB（只有網格＋骨架）
  2. 純 Python（assemble）：讀暫存 GLB 每個 primitive，依材質名稱找回原檔材質與貼圖：
     a. 臉卡：M_face 的三角形中，頭骨權重 > 0.5、法線朝前、在眼睛附近（以雙眼距離 ipd 為單位的方框內）的 → 另外複製頂點、UV＝正面投影
     b. 打包貼圖：每個材質一塊長方形（面積∝3D 表面積，臉卡、髮片固定比例），把原貼圖（× baseColorFactor）重新取樣進去（先模糊再取樣防鋸齒、超出 0～1 的 UV 用 wrap）
        皮膚（M_skin、M_face）先「壓平」：中位數膚色＋0.25×低頻變化 → 去掉毛孔、鬍渣、寫實眉毛／唇紋
     c. 臉卡：用光柵化把每個貼圖點對回原 UV（取壓平後的臉部膚色，跟臉卡外面接得起來）＋畫動漫五官（距離場＋抗鋸齒）
     d. 合併成一個 primitive，JOINTS 依骨頭名稱對回原檔 skin 順序，寫 GLB（EXT_texture_webp、KHR_mesh_quantization、KHR_materials_unlit 不用）
  3. check：骨頭數、動畫名稱與每條動畫資料（雜湊）跟原檔一樣；三角形、材質數、檔案大小。

【參數由來】
  - 來源用 _m（手機版，約 16,900 面）：原檔 33,800 面多出來的主要是臉和髮片，動漫風本來就要減掉；_m 的動畫、骨架跟原檔一樣。
  - 中：目標約 13,000 面（任務要求 12k～16k）；髮片留 75%；臉（M_face＋頭骨權重>0.5）比例 0.55（寫實臉的鼻翼、唇紋、眼皮皺褶動漫風用不到）。
  - 低：目標約 7,000 面（任務 5k～8k）；髮片留 45%（底下有 M_hair_base 頭皮殼同色，空隙看不出來）；臉比例 0.35。
  - 貼圖：低 1024、中 2048；臉卡佔貼圖面積 10%（中 ≈ 650 px 寬 → 約 0.2 mm／像素，眼線清楚）；髮片 10%。
  - 五官位置用 ipd（兩個眼球中心距離）當單位，從原檔眼球網格算；鼻尖＝臉正中線最前面的點；嘴＝鼻尖到下巴之間正中線上最凹的點。
  - 臉部法線：往橢球中心（雙眼中點往後 2.0 ipd、往下 0.5 ipd）方向拉 92%，|X|>0.95、額頭以上、下巴以下漸變回原法線。
  - 眼窩：眼睛周圍橢圓（0.36×0.34 ipd）內的頂點推到外圈擬合的平面上（中間往前鼓 0.035 ipd），動漫眼睛畫在平的面上，3/4 不會折進凹坑。

【已知失敗做法／注意】
  - 沒補眼洞直接拿掉眼球：雙面材質會看到頭殼內側，眼睛變兩個黑洞。
  - 臉部用原 UV 畫五官：M_face 的 UV 有 u>1（wrap）的區域，同一個貼圖點會對到兩個地方 → 改成臉卡獨立 UV。
  - 整張貼圖用 JPEG：髮片需要透明度；PNG 2048 太大（數 MB）→ WebP 有損＋透明。
"""
import os, sys, json, struct, re, io, math, hashlib, subprocess, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from make_lods import glb_read, glb_write, acc_values, acc_bytes, tri_count, compact, LOCAL_RUN, BLENDER, CT_FMT, NCOMP  # noqa: E402

MODELS = os.path.dirname(HERE)
CHARS = os.path.join(MODELS, "chars")
DEF_OUT = CHARS                                  # 輸出：assets/models/chars/<id>_toon_l.glb／_toon_m.glb（lods.json 的 低／中 指向這兩個，見 make_lods.py level_files）
SMALL_TRIS, SMALL_MIN = 400, 0.6                 # 小網格減面下限（見 bl_main 減面段）
WORK = os.path.join(HERE, "work", "toon")        # Blender 暫存檔、合成貼圖 PNG（給人看）；專案內 assets/models/src_lod/work/（.gitignore 排除）。以前在別的工作階段的 scratchpad，重開機會不見
# 人物清單：chars/ 裡有 <id>_m.glb（寫實手機版＝來源）的正式人物
def all_chars(src):
    return sorted(f[:-6] for f in os.listdir(src) if f.endswith("_m.glb") and re.match(r"^\d\d-[a-z-]+_m\.glb$", f) and "_toon" not in f)

REMOVE_RE = r"^M_(eyes|eyelashes|eyeocc|tearline|eyebrows?)(\.\d+)?$"   # 寫實眼睛相關材質：整塊刪掉
# 衣服內層（M_apron_in、M_dress_in、M_vest_in…：布料的裡子，跟外層只差幾 mm）也刪：
#   減面後裡子會從外層穿出來，toon 下變成一塊塊深淺斑（圍裙、背心最明顯）；材質是雙面的，從裡面看到的是外層的顏色，看不出少一層
REMOVE_RE = r"^M_(eyes|eyelashes|eyeocc|tearline|eyebrows?|[a-z_]+_in)(\.\d+)?$"

# 每一級的預算（見檔頭「參數由來」）
LEVELS = {
    "m": dict(target=13000, hair_keep=0.75, face_ratio=0.55, atlas=2048, webp_q=86),
    # 低：flat＝身體、衣服每個材質一個代表色（使用者 2026-12-14：「低畫質要用大面積的同一顏色代替貼圖以保證風格一致」），
    #     衣服的開口邊（下擺、袖口、領口、材質交界）用深一階的顏色收邊；臉卡（動漫五官）、髮片（要透明度）仍是貼圖 → 貼圖 512 就夠，臉卡佔 45%
    "l": dict(target=7000, hair_keep=0.45, face_ratio=0.35, atlas=512, webp_q=86, flat=True, card_frac=0.45, hair_frac=0.20, metal_tone=True),
}
# 暖色金屬（金、銅、黃銅、青銅）在低畫質的顏色（2026-12-14 使用者選「低畫質金屬改深一點」）：
#   低畫質每個材質一個代表色、貼圖 512 → 金色花紋被壓成平平的淡金（主角胸針鏈 (192,171,119)），在脖子旁邊看起來像膚色。
#   → 暖色金屬一律：色相拉到至少 40°（膚色約 15～30°，往黃金色推）、飽和度 ×1.5 且至少 0.6、亮度 ×0.62。
#   判斷：材質名稱有 gold／brass／bronze／copper，或 metallicFactor≥0.5 的金屬（METAL）而且顏色是暖色（色相 15～65°、飽和度 >0.2）。
#   皮膚、臉（M_skin／M_face）一律不動。中畫質有貼圖花紋看得出是金色 → 不改。
WARM_METAL_RE = re.compile(r"gold|brass|bronze|copper", re.I)
def is_warm_metal(name, rgb=None):
    if re.match(r"^M_(skin|face)", name):
        return False
    if WARM_METAL_RE.search(name):
        return True
    if name in METAL and rgb is not None:
        import colorsys
        h, sat, v = colorsys.rgb_to_hsv(*[float(c) for c in rgb[:3]])
        return 15 / 360 <= h <= 65 / 360 and sat > 0.2
    return False
def metal_tone(rgb):
    import colorsys
    h, sat, v = colorsys.rgb_to_hsv(*[float(min(1, max(0, c))) for c in rgb[:3]])
    h = max(h, 40 / 360); sat = min(1.0, max(sat * 1.5, 0.6)); v = v * 0.62
    import numpy
    return numpy.array(colorsys.hsv_to_rgb(h, sat, v), numpy.float32)

# 每個角色的動漫五官設定（第二階段：參考 assets/concept/characters-v5/photo/<id>-photo-front.jpg）
#   style：m＝男（眼睛較窄、眉粗、沒腮紅）、f＝女（眼睛大、外眼角睫毛翹、腮紅）
#   age：young／adult（一般）、old（加法令紋、眼下紋、魚尾紋）、kid（眼睛更大、鼻嘴更小、眉毛較高）
#   beard：True＝原臉部貼圖上畫的鬍子要留下來（壓平皮膚前先抓出來，改成一塊平塗的鬍子色）
#   iris：瞳色（sRGB 0～255）；沒寫＝讀 chars/src/cfg_NN.py 的 eye_iris（線性）→ sRGB → 動漫化（飽和 ×1.4、亮度 ×1.25）
#   01 第一階段手調（琥珀棕，使用者看過原型 OK），其他自動
CHAR_CFG = {
    "01-hero": dict(iris=(150, 92, 48), style="m", age="young"),
    "03-fiancee": dict(iris=(122, 70, 40), style="f", age="young"),
    "04-baker": dict(style="m", age="adult", beard=True),
    "05-flower-girl": dict(style="f", age="young"),
    "06-crafter": dict(style="m", age="old", beard=True),          # 白鬍子、眼鏡（眼鏡網格保留，鏡片透明度低於 0.3 → 看不到）
    "07-tavern": dict(style="f", age="adult"),
    "08-tailor": dict(style="f", age="young"),
    "09-bookseller": dict(style="m", age="adult"),                  # 眼鏡
    "10-blacksmith": dict(style="m", age="adult", beard=True),
    "11-herbalist": dict(style="f", age="old"),
    "12-fruit-seller": dict(style="m", age="old", beard=True),
    "13-guard": dict(style="m", age="young"),
    "14-kid": dict(style="f", age="kid"),
    "15-musician": dict(style="m", age="adult", beard=True),
    "16-couple-man": dict(style="m", age="young"),
    "17-couple-woman": dict(style="f", age="young"),
    "18-granny": dict(style="f", age="old"),
    "19-coop-mage": dict(style="m", age="adult", beard=True),
    "20-coop-warrior": dict(style="m", age="young"),
    "21-coop-swordmaster": dict(style="m", age="young"),
    "22-coop-villager": dict(style="m", age="young"),
}
DEFAULT_CFG = dict(style="m", age="young")


def char_cfg(cid):
    """CHAR_CFG ＋ 自動瞳色。"""
    import colorsys
    c = dict(DEFAULT_CFG, **CHAR_CFG.get(cid, {}))
    if "iris" not in c:
        iris = (0.16, 0.10, 0.06)
        f = os.path.join(CHARS, "src", "cfg_%s.py" % cid[:2])
        if os.path.exists(f):
            m = re.search(r"eye_iris=\(([^)]*)\)", open(f, encoding="utf-8").read())
            if m:
                iris = tuple(float(x) for x in m.group(1).split(","))
        rgb = srgb_from_lin(iris)
        h, sat, v = colorsys.rgb_to_hsv(*rgb)
        rgb = colorsys.hsv_to_rgb(h, min(1, sat * 1.4), min(1, v * 1.25))
        c["iris"] = tuple(int(x * 255) for x in rgb)
    return c


# =============================================================================================
# Blender 端
# =============================================================================================
def mcp_clean_scene():
    """MCP 模式用的清場：不能用 read_factory_settings／read_homefile（會關掉使用者 Blender 的外掛、連 MCP 連線一起斷；
    主角 agent 也發現同一次 MCP 呼叫裡開檔後 context 會失效）→ 直接把 bpy.data 裡的東西全部刪掉。"""
    import bpy
    for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.armatures, bpy.data.materials, bpy.data.images, bpy.data.textures,
                 bpy.data.actions, bpy.data.node_groups, bpy.data.cameras, bpy.data.lights, bpy.data.collections, bpy.data.curves):
        for d in list(coll):
            try:
                coll.remove(d)
            except Exception:
                pass
    try:
        bpy.data.orphans_purge(do_recursive=True)
    except Exception:
        pass


def bl_main(jobs_path, mcp=False):
    import bpy, bmesh
    from mathutils import Vector
    jobs = json.load(open(jobs_path, encoding="utf-8"))
    rm_re = re.compile(REMOVE_RE)

    def meshes_unique():
        seen = set(); out = []
        for o in bpy.data.objects:
            if o.type == "MESH" and o.data.name not in seen:
                seen.add(o.data.name); out.append(o)
        return out

    def ntris(me):
        return sum(len(p.vertices) - 2 for p in me.polygons)

    def prep(o):
        """存角落法線到 lod_n → 依位置合併重複頂點（同 make_lods.py）。"""
        me = o.data
        n = [c for v in me.corner_normals for c in v.vector]
        if "lod_n" in me.attributes:
            me.attributes.remove(me.attributes["lod_n"])
        a = me.attributes.new("lod_n", "FLOAT_VECTOR", "CORNER")
        a.data.foreach_set("vector", n)
        bm = bmesh.new(); bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-5)
        bm.to_mesh(me); bm.free()

    def finish(o):
        me = o.data
        a = me.attributes.get("lod_n")
        if a is None:
            return
        flat = [0.0] * (len(me.loops) * 3)
        a.data.foreach_get("vector", flat)
        nl = []
        for i in range(len(me.loops)):
            v = Vector(flat[i * 3:i * 3 + 3])
            nl.append(v.normalized() if v.length > 1e-8 else Vector((0, 0, 1)))
        me.attributes.remove(a)
        try:
            me.normals_split_custom_set(nl)
        except Exception as e:
            print("  自訂法線設定失敗", o.name, e)

    def decimate_sel(o, faces, ratio):
        if ratio >= 0.999 or not faces:
            return
        me = o.data
        for _o in bpy.context.view_layer.objects: _o.select_set(False)
        bpy.context.view_layer.objects.active = o; o.select_set(True)
        for p in me.polygons:
            p.select = p.index in faces
        for e in me.edges:
            e.select = False
        for v in me.vertices:
            v.select = False
        for p in me.polygons:
            if p.select:
                for vi in p.vertices:
                    me.vertices[vi].select = True
        # MCP 模式：外掛從計時器執行，context 沒有 active object → 一律用 temp_override 指定（命令列也一樣能用）
        with bpy.context.temp_override(active_object=o, object=o, edit_object=o, selected_objects=[o], selected_editable_objects=[o]):
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_mode(type="FACE")
            bpy.ops.mesh.decimate(ratio=max(0.05, ratio))
            bpy.ops.object.mode_set(mode="OBJECT")
        o.select_set(False)

    def drop_hair_islands(o, keep, centers=()):
        """髮片整片刪（每 1/(1-keep) 片刪 1 片）。瀏海、鬍子（重心在眼睛前方 3 cm 內以前、兩眼中間左右 ±9 cm）的髮片全部保留：
           第一版不分區，主角 低 留 45% 時瀏海稀到露出畫上去的眉毛。"""
        me = o.data
        ci = {i for i, m in enumerate(me.materials) if m and "hair_cards" in m.name}
        if not ci or keep >= 0.999:
            return
        bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table(); bm.faces.index_update()
        seen = set(); islands = []
        for f in bm.faces:
            if f.index in seen or f.material_index not in ci:
                continue
            stack = [f]; isl = []
            while stack:
                g = stack.pop()
                if g.index in seen:
                    continue
                seen.add(g.index); isl.append(g)
                for e in g.edges:
                    for g2 in e.link_faces:
                        if g2.index not in seen and g2.material_index in ci:
                            stack.append(g2)
            islands.append(isl)
        kill = []; acc = 0.0; nk = 0; nb = 0
        mw = o.matrix_world
        if centers:
            ec = sum(centers, Vector((0, 0, 0))) / len(centers)
        for isl in islands:
            if centers:
                c = Vector((0, 0, 0)); n = 0
                for f in isl:
                    c += mw @ f.calc_center_median(); n += 1
                c /= max(1, n)
                # Blender 座標：+Y＝角色前方（glTF -Z）、+Z＝上
                # 臉正前方（瀏海、鬍子、八字鬍）全部保留；第二階段起不限高度（大鬍子角色 低 的鬍子被刪一半，很稀）
                if c.y > ec.y - 0.03 and abs(c.x - ec.x) < 0.09:
                    nb += 1; continue
            acc += 1 - keep
            if acc >= 1.0:
                acc -= 1.0; kill.extend(isl); nk += 1
        bmesh.ops.delete(bm, geom=kill, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(me); bm.free()
        print("  髮片 %d → %d 片（瀏海保留 %d 片）" % (len(islands), len(islands) - nk, nb))

    def head_faces(o, thr=0.5):
        vg = o.vertex_groups.get("head")
        if vg is None:
            return set()
        gi = vg.index
        hv = {v.index for v in o.data.vertices for g in v.groups if g.group == gi and g.weight > thr}
        return {p.index for p in o.data.polygons if all(vi in hv for vi in p.vertices)}

    def remove_eye_parts():
        """刪掉寫實眼睛相關材質的面；回傳眼球中心（世界座標，依 x 分左右）。"""
        eye_pts = []
        for o in list(meshes_unique()):
            me = o.data
            kill = {i for i, m in enumerate(me.materials) if m and rm_re.match(m.name)}
            if not kill:
                continue
            for i, m in enumerate(me.materials):
                if m and re.match(r"^M_eyes(\.\d+)?$", m.name):
                    mw = o.matrix_world
                    eye_pts += [mw @ me.vertices[vi].co for p in me.polygons if p.material_index == i for vi in p.vertices]
            if all(p.material_index in kill for p in me.polygons):
                print("  刪網格", o.name, "（%d 面）" % ntris(me))
                bpy.data.objects.remove(o)
                continue
            bm = bmesh.new(); bm.from_mesh(me)
            dead = [f for f in bm.faces if f.material_index in kill]
            print("  刪面", o.name, len(dead))
            bmesh.ops.delete(bm, geom=dead, context="FACES")
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
            bm.to_mesh(me); bm.free()
        centers = []
        if eye_pts:
            for side in (-1, 1):
                pts = [p for p in eye_pts if p.x * side > 0]
                if pts:
                    c = Vector((0, 0, 0))
                    for p in pts:
                        c += p
                    centers.append(c / len(pts))
        print("  眼球中心", [tuple(round(x, 4) for x in c) for c in centers])
        return centers

    def fill_eye_holes(o, centers, radius):
        """身體網格上、離眼球中心 radius 內的破洞邊界 → triangle_fill。印出頭部所有破洞（診斷嘴巴等）。"""
        me = o.data
        fi = {i for i, m in enumerate(me.materials) if m and re.match(r"^M_face", m.name)}
        if not fi:
            return 0
        mw = o.matrix_world
        bm = bmesh.new(); bm.from_mesh(me)
        bm.verts.ensure_lookup_table(); bm.edges.ensure_lookup_table()
        uvl = bm.loops.layers.uv.active
        nl = bm.loops.layers.float_vector.get("lod_n")
        bnd = [e for e in bm.edges if len(e.link_faces) == 1 and e.link_faces[0].material_index in fi]
        # 依頂點連通分組
        adj = {}
        for e in bnd:
            a, b = e.verts[0].index, e.verts[1].index
            adj.setdefault(a, []).append(e); adj.setdefault(b, []).append(e)
        seen = set(); groups = []
        for e in bnd:
            if e.index in seen:
                continue
            st = [e]; g = []
            while st:
                x = st.pop()
                if x.index in seen:
                    continue
                seen.add(x.index); g.append(x)
                for v in x.verts:
                    for y in adj[v.index]:
                        if y.index not in seen:
                            st.append(y)
            groups.append(g)
        nfill = 0
        for g in groups:
            vs = {v.index: v for e in g for v in e.verts}
            c = Vector((0, 0, 0))
            for v in vs.values():
                c += mw @ v.co
            c /= len(vs)
            d = min(((c - ec).length for ec in centers), default=9)
            if len(g) >= 4:
                print("    破洞 邊=%3d 中心=(%.3f,%.3f,%.3f) 離眼 %.3f m" % (len(g), c.x, c.y, c.z, d))
            if d > radius:
                continue
            res = bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=False, edges=g)
            newf = [f for f in res["geom"] if isinstance(f, bmesh.types.BMFace)]
            for f in newf:
                f.material_index = min(fi)
                # 角落 UV、法線：抄同一頂點在舊面上的角落
                navg = Vector((0, 0, 0))
                for l in f.loops:
                    src = next((l2 for l2 in l.vert.link_loops if l2.face not in newf), None)
                    if src is not None:
                        if uvl is not None:
                            l[uvl].uv = src[uvl].uv
                        if nl is not None:
                            l[nl] = src[nl]
                            navg += Vector(src[nl])
                f.normal_update()
                if f.normal.dot(navg) < 0:
                    f.normal_flip()
            nfill += len(newf)
            print("      → 補 %d 個三角形" % len(newf))
        bm.to_mesh(me); bm.free()
        return nfill

    def export_tmp(path):
        kw = dict(filepath=path, export_format="GLB", use_selection=False, export_yup=True, export_apply=False,
                  export_texcoords=True, export_normals=True, export_tangents=False, export_materials="EXPORT",
                  export_skins=True, export_all_influences=False, export_animations=False, export_morph=False,
                  export_lights=False, export_cameras=False, export_extras=False, export_def_bones=False)
        for extra in ({"export_image_format": "NONE"}, {}):
            try:
                bpy.ops.export_scene.gltf(**kw, **extra); return
            except TypeError as e:
                print("  匯出參數不支援，換一組", e)
        raise RuntimeError("匯出失敗")

    for job in jobs:
        t0 = time.time()
        print("=== %s → %s" % (os.path.basename(job["src"]), os.path.basename(job["tmp"])), flush=True)
        if mcp: mcp_clean_scene()
        else: bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=job["src"], merge_vertices=False, import_shading="NORMALS")
        centers = remove_eye_parts()
        objs = meshes_unique()
        for o in objs:
            prep(o)
        for o in objs:
            nf = fill_eye_holes(o, centers, job.get("hole_r", 0.025))
            if nf:
                print("  補眼洞", o.name, nf)
        for o in objs:
            drop_hair_islands(o, job["hair_keep"], centers)
        # 減面預算：小網格、髮片不減；臉（M_face 或頭骨權重>0.5）用 face_ratio；其他用算出來的比例
        P = F = S = 0; plan = []
        for o in objs:
            me = o.data; t = ntris(me)
            hc = {i for i, m in enumerate(me.materials) if m and "hair_cards" in m.name}
            fm = {i for i, m in enumerate(me.materials) if m and re.match(r"^M_face", m.name)}
            if t < 16:
                P += t; continue
            hf = head_faces(o)
            prot, face, rest = set(), set(), set()
            for p in me.polygons:
                (prot if p.material_index in hc else face if (p.material_index in fm or p.index in hf) else rest).add(p.index)
            tri = lambda fs: sum(len(me.polygons[i].vertices) - 2 for i in fs)
            P += tri(prot); F += tri(face); S += tri(rest)
            plan.append(o)
        rf = job["face_ratio"]
        r = (job["target"] - P - F * rf) / max(1, S)
        r = min(1.0, max(0.15, r))
        print("  減面：總 %d → 目標 %d；不減 %d、臉 %d（×%.2f）、其他 %d（×%.2f）" % (P + F + S, job["target"], P, F, rf, S, r), flush=True)
        for o in plan:
            me = o.data
            def classify():
                hc = {i for i, m in enumerate(o.data.materials) if m and "hair_cards" in m.name}
                fm = {i for i, m in enumerate(o.data.materials) if m and re.match(r"^M_face", m.name)}
                hf = head_faces(o)
                face = {p.index for p in o.data.polygons if p.material_index not in hc and (p.material_index in fm or p.index in hf)}
                rest = {p.index for p in o.data.polygons if p.material_index not in hc and p.index not in face}
                return face, rest
            # 外形保護（同 make_lods.py）：減完包圍盒變 >5% → 還原、比例往 1 靠一半再試（最多 3 次，不行就不減）
            #   第一版沒有這一步：主角 低 的劍（139 面、細長）被減到只剩一小段
            def bbox():
                if not o.data.vertices:
                    return None
                xs = [v.co for v in o.data.vertices]
                return [min(c[k] for c in xs) for k in range(3)] + [max(c[k] for c in xs) for k in range(3)]
            b0 = bbox(); keep = o.data.copy(); rr, rrf = r, rf
            # 小網格（<SMALL_TRIS 面，例：主角襯衫只露出領口 167 面）減面比例至少 SMALL_MIN：
            #   2026-12-14 主角新臉臉部面數變多 → 其他部分比例掉到 0.29，襯衫被減到 29 面（領口區 45→2 面）→ 低畫質領口破洞，看得到後面的脖子皮膚和胸針鏈子（不是身體穿出）。
            nt = ntris(o.data)
            if nt < SMALL_TRIS and rr < SMALL_MIN:
                print("    %s 只有 %d 面 → 減面比例 %.2f 提高到 %.2f（小網格減太兇會破洞）" % (o.name, nt, rr, SMALL_MIN)); rr = SMALL_MIN
            for attempt in range(4):
                decimate_sel(o, classify()[1], rr)
                decimate_sel(o, classify()[0], rrf)
                b1 = bbox()
                ext = max(1e-6, max(b0[k + 3] - b0[k] for k in range(3))) if b0 else 1
                d = max(abs(b0[k] - b1[k]) + abs(b0[k + 3] - b1[k + 3]) for k in range(3)) / ext if (b0 and b1) else 0
                if d <= 0.05:
                    break
                old = o.data; o.data = keep.copy(); bpy.data.meshes.remove(old)
                if attempt == 3:
                    print("    %s 減面會變形（包圍盒 %.1f%%），不減" % (o.name, d * 100)); break
                rr, rrf = (rr + 1) / 2, (rrf + 1) / 2
                print("    %s 包圍盒變 %.1f%% → 比例改 %.2f 再試" % (o.name, d * 100, rr))
            bpy.data.meshes.remove(keep)
        for o in objs:
            finish(o)
        export_tmp(job["tmp"])
        print("  Blender 完成 %.1f 秒，暫存 %s" % (time.time() - t0, job["tmp"]), flush=True)
    if mcp:
        mcp_clean_scene(); print("MCP 工作完成，場景已清空", flush=True)


# =============================================================================================
# 純 Python 端：組合輸出
# =============================================================================================
def _np():
    import numpy as np
    return np


def srgb_from_lin(c):
    return [(12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055) for x in c]


def read_prims(t, tb, orig):
    """暫存 GLB 的每個 primitive → dict(mat=名稱, pos, nrm, uv, jt(原檔 joint 索引), wt, idx)。"""
    np = _np()
    oj = [orig["nodes"][k]["name"] for k in orig["skins"][0]["joints"]]
    oidx = {n: i for i, n in enumerate(oj)}
    out = []
    for node in t["nodes"]:
        if "mesh" not in node:
            continue
        tj = [t["nodes"][k]["name"] for k in t["skins"][node["skin"]]["joints"]]
        jm = np.array([oidx[n] for n in tj])
        for p in t["meshes"][node["mesh"]]["primitives"]:
            A = p["attributes"]
            g = lambda k, n: np.array(acc_values(t, tb, A[k]), dtype=np.float64).reshape(-1, n)
            mat = t["materials"][p["material"]]["name"]
            jt = np.array(acc_values(t, tb, A["JOINTS_0"])).reshape(-1, 4)
            wt = g("WEIGHTS_0", 4)
            if t["accessors"][A["WEIGHTS_0"]]["componentType"] != 5126:
                wt = wt / (255.0 if t["accessors"][A["WEIGHTS_0"]]["componentType"] == 5121 else 65535.0)
            out.append(dict(mat=mat, node=node.get("name", ""), pos=g("POSITION", 3), nrm=g("NORMAL", 3), uv=g("TEXCOORD_0", 2), jt=jm[jt], wt=wt,
                            idx=np.array(acc_values(t, tb, p["indices"])).reshape(-1, 3)))
    return out


METAL = set()   # 金屬材質（metallicFactor ≥ 0.5）：toon 沒有反射，整塊會變成平的色塊 → 改用「依法線取色的漸層條」（假的金屬高光，見 assemble）
SHEEN = {}   # 材質名稱 → 布料光澤色（KHR_materials_sheen）：寫實版布料靠光澤顯得比較亮，toon 沒有 → 烘進底色補回一點


def orig_textures(j, b):
    """原檔：材質名稱 → (RGBA float 陣列 0～1 或 None, baseColorFactor)。"""
    np = _np()
    from PIL import Image
    imgs = {}
    def img(ti):
        si = j["textures"][ti].get("source")
        if si is None:
            si = j["textures"][ti]["extensions"]["EXT_texture_webp"]["source"]
        if si not in imgs:
            bv = j["bufferViews"][j["images"][si]["bufferView"]]
            raw = b[bv.get("byteOffset", 0): bv.get("byteOffset", 0) + bv["byteLength"]]
            imgs[si] = np.asarray(Image.open(io.BytesIO(raw)).convert("RGBA"), dtype=np.float32) / 255.0
        return imgs[si]
    res = {}
    for m in j["materials"]:
        pbr = m.get("pbrMetallicRoughness", {})
        f = pbr.get("baseColorFactor", [1, 1, 1, 1])
        t = pbr.get("baseColorTexture")
        res[m["name"]] = (img(t["index"]) if t else None, f, m.get("alphaMode", "OPAQUE"))
        # 金屬：metallicFactor（沒寫＝1.0）≥ 0.5 而且「沒有」metallicRoughness 貼圖（有貼圖的話真正的金屬度在貼圖裡，
        #   第一版沒看這個 → 16、17 的布料上衣（metallicFactor 沒寫＋有 mr 貼圖）被當成金屬，整件變成金色漸層條）
        if pbr.get("metallicFactor", 1.0) >= 0.5 and "metallicRoughnessTexture" not in pbr:
            METAL.add(m["name"])
        sh = m.get("extensions", {}).get("KHR_materials_sheen")
        if sh:
            SHEEN[m["name"]] = sh.get("sheenColorFactor", [0, 0, 0])
    return res


def eye_info(j, b):
    """原檔眼球網格（M_eyes）→ 兩眼中心（glTF 座標）、ipd。"""
    np = _np()
    pts = []
    for m in j["meshes"]:
        for p in m["primitives"]:
            if re.match(r"^M_eyes(\.\d+)?$", j["materials"][p["material"]]["name"]):
                pts.append(np.array(acc_values(j, b, p["attributes"]["POSITION"])).reshape(-1, 3))
    P = np.concatenate(pts)
    L = P[P[:, 0] > 0].mean(0); R = P[P[:, 0] < 0].mean(0)
    front = P[:, 2].min()
    return L, R, float(np.linalg.norm(L - R)), front


def raster(tri_px, attrs, W, H):
    """三角形光柵化：tri_px (T,3,2) 像素座標、attrs (T,3,K) → (H,W,K) 內插值、(H,W) 覆蓋遮罩。"""
    np = _np()
    K = attrs.shape[2]
    out = np.zeros((H, W, K), np.float32); mask = np.zeros((H, W), bool)
    for t in range(len(tri_px)):
        p = tri_px[t]
        x0 = max(int(math.floor(p[:, 0].min())), 0); x1 = min(int(math.ceil(p[:, 0].max())), W - 1)
        y0 = max(int(math.floor(p[:, 1].min())), 0); y1 = min(int(math.ceil(p[:, 1].max())), H - 1)
        if x1 < x0 or y1 < y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        (ax, ay), (bx, by), (cx, cy) = p
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-12:
            continue
        l0 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / den
        l1 = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) / den
        l2 = 1 - l0 - l1
        ins = (l0 >= -1e-4) & (l1 >= -1e-4) & (l2 >= -1e-4)
        if not ins.any():
            continue
        v = l0[..., None] * attrs[t, 0] + l1[..., None] * attrs[t, 1] + l2[..., None] * attrs[t, 2]
        sub = out[y0:y1 + 1, x0:x1 + 1]; sm = mask[y0:y1 + 1, x0:x1 + 1]
        sub[ins] = v[ins]; sm[ins] = True
    return out, mask


def dilate_fill(img, mask):
    """沒覆蓋到的像素填最近的覆蓋像素（貼圖邊緣留邊，mipmap 不會滲進別的顏色）。"""
    np = _np()
    from scipy.ndimage import distance_transform_edt
    if mask.all() or not mask.any():
        return img
    _, (iy, ix) = distance_transform_edt(~mask, return_indices=True)
    return img[iy, ix]


def resample(src, bb, w, h, pad):
    """把 src（H,W,4）UV 範圍 bb=(u0,v0,u1,v1)（可以超出 0～1，wrap）取樣成 w×h，外圍多取 pad 像素。先依縮小倍率模糊防鋸齒。"""
    np = _np()
    from scipy.ndimage import gaussian_filter, map_coordinates
    Hs, Ws = src.shape[:2]
    u0, v0, u1, v1 = bb
    du = max(u1 - u0, 1e-6); dv = max(v1 - v0, 1e-6)
    sx = du * Ws / max(1, w - 2 * pad); sy = dv * Hs / max(1, h - 2 * pad)   # 每個目標像素涵蓋幾個來源像素
    s = src
    if max(sx, sy) > 1.3:
        s = gaussian_filter(src, sigma=(0.45 * sy, 0.45 * sx, 0), mode="wrap")
    px = (np.arange(w) + 0.5 - pad) / max(1, w - 2 * pad) * du + u0
    py = (np.arange(h) + 0.5 - pad) / max(1, h - 2 * pad) * dv + v0
    X, Y = np.meshgrid(px * Ws - 0.5, py * Hs - 0.5)
    return np.stack([map_coordinates(s[..., c], [Y, X], order=1, mode="grid-wrap") for c in range(4)], -1)


def flatten_skin(src):
    """去寫實皮膚細節：中位數膚色 ＋ 0.25 ×（大模糊 − 中位數）。"""
    np = _np()
    from scipy.ndimage import gaussian_filter
    H = src.shape[0]
    med = np.median(src[..., :3].reshape(-1, 3), 0)
    lo = gaussian_filter(src[..., :3], sigma=(H / 40, H / 40, 0), mode="wrap")
    out = src.copy()
    out[..., :3] = np.clip(med + 0.25 * (lo - med), 0, 1)
    return out, med


def pack(sizes, W):
    """長方形打包（架子法）。sizes：[(w,h)]；放不下就全部縮 0.93 再試。回傳 [(x,y,w,h)]。"""
    k = 1.0
    for _ in range(80):
        sz = [(max(8, int(w * k)), max(8, int(h * k))) for w, h in sizes]
        order = sorted(range(len(sz)), key=lambda i: -sz[i][1])
        pos = [None] * len(sz); x = y = sh = 0; ok = True
        for i in order:
            w, h = sz[i]
            if w > W:
                ok = False; break
            if x + w > W:
                y += sh; x = 0; sh = 0
            if y + h > W:
                ok = False; break
            pos[i] = (x, y, w, h); x += w + 2; sh = max(sh, h + 2)
        if ok:
            return pos
        k *= 0.93
    raise RuntimeError("貼圖放不下")


# ---------------- 動漫五官（臉卡座標：X 往觀看者右、Y 往上，單位 ipd，原點＝雙眼中點） ----------------
def beard_mask(src, qs, XY, nose_y, mouth_y, log=print):
    """原臉部貼圖上畫的鬍子 → (遮罩 H×W 0～1, 鬍子色 RGB)。沒有就回 None。
       做法：把臉部三角形依「原 UV」光柵化到 512 解析度、每個點記臉卡座標 (X,Y) → 只在鼻子以下、下巴往下 1.3 ipd 以上、|X|<1.4 的範圍找；
       亮度跟膚色中位數差很多（黑鬍子 < 0.70 倍、白鬍子 > 1.12 倍且不飽和）的點＝鬍子；嘴唇（嘴附近一小塊）只有很暗才算。
       遮罩先模糊再取 0.5 門檻 → 平塗的動漫鬍子形狀，邊緣再柔一點點。只對 CHAR_CFG beard=True 的角色做（避免把陰影當鬍子）。"""
    np = _np()
    from scipy.ndimage import gaussian_filter, zoom
    H, W_ = src.shape[:2]
    R = 512; rh, rw = int(R * H / max(H, W_)), int(R * W_ / max(H, W_))
    tris, at = [], []
    for q in qs:
        xy = XY(q["pos"])
        tris.append(q["uv"][q["idx"]]); at.append(xy[q["idx"]])
    if not tris:
        return None
    T = np.concatenate(tris); A = np.concatenate(at)
    u0 = math.floor(T[..., 0].min()); u1 = math.ceil(T[..., 0].max()); v0 = math.floor(T[..., 1].min()); v1 = math.ceil(T[..., 1].max())
    nu, nv = u1 - u0, v1 - v0
    px = np.stack([(T[..., 0] - u0) * rw, (T[..., 1] - v0) * rh], -1)
    img, m = raster(px, A, rw * nu, rh * nv)
    XYi = np.zeros((rh, rw, 2), np.float32); M_ = np.zeros((rh, rw), bool)
    for a in range(nv):          # 超出 0～1 的 UV（wrap）折回來
        for b in range(nu):
            sm = m[a * rh:(a + 1) * rh, b * rw:(b + 1) * rw]; si = img[a * rh:(a + 1) * rh, b * rw:(b + 1) * rw]
            XYi[sm] = si[sm]; M_ |= sm
    small = zoom(src[..., :3], (rh / H, rw / W_, 1), order=1)[:rh, :rw]
    lum = small @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    X, Y = XYi[..., 0], XYi[..., 1]
    region = M_ & (Y < nose_y - 0.08) & (Y > mouth_y - 1.3) & (np.abs(X) < 1.4)
    if region.sum() < 50:
        return None
    sk_l = np.median(lum[M_ & (Y > -0.2) & (Y < 0.6) & (np.abs(X) > 0.8)]) if (M_ & (np.abs(X) > 0.8)).any() else np.median(lum[M_])
    mx = small.max(-1); mn = small.min(-1); sat = (mx - mn) / np.maximum(mx, 1e-4)
    lips = (np.abs(X) < 0.33) & (np.abs(Y - mouth_y) < 0.12)
    dark = lum < sk_l * 0.70
    white = (lum > sk_l * 1.12) & (sat < 0.18)
    raw = region & (dark | white) & ~(lips & (lum > sk_l * 0.5))
    f = gaussian_filter(raw.astype(np.float32), 2.0) > 0.45
    f = gaussian_filter(f.astype(np.float32), 0.8)
    if f.sum() < 30:
        log("  鬍子：沒抓到"); return None
    col = np.median(small[f > 0.5], 0)
    col = np.clip(col * 1.12 + 0.02, 0, 1)
    log("  鬍子：%.1f%% 的臉部貼圖、顏色 %s" % (100 * (f > 0.5).mean(), tuple(int(c * 255) for c in col)))
    full = zoom(f, (H / rh, W_ / rw), order=1)
    full = np.pad(full, ((0, max(0, H - full.shape[0])), (0, max(0, W_ - full.shape[1]))))[:H, :W_]
    return np.clip(full, 0, 1).astype(np.float32), col.astype(np.float32)


def paint_face(X, Y, skin, cfg, hair_rgb, geo):
    """X,Y：(H,W) 每個貼圖點的臉卡座標；skin：(H,W,3) 底色；px：一個像素多少 ipd（抗鋸齒用）。回傳 RGB。"""
    np = _np()
    px = geo["px"]
    col = skin.copy()
    female = cfg["style"] == "f"
    age = cfg.get("age", "young"); kid = age == "kid"; old = age == "old"
    def cov(d):   # 距離場 → 覆蓋率（d<0 在內）
        return np.clip(0.5 - d / (1.2 * px), 0, 1)[..., None]
    def put(c, a):
        nonlocal col
        col = col * (1 - a) + np.array(c, np.float32)[None, None, :] / 255.0 * a
    def ell(cx, cy, rx, ry):   # 橢圓近似距離場
        q = np.sqrt(((X - cx) / rx) ** 2 + ((Y - cy) / ry) ** 2)
        return (q - 1) * min(rx, ry)
    def seg(ax, ay, bx, by):
        dx, dy = bx - ax, by - ay
        t = np.clip(((X - ax) * dx + (Y - ay) * dy) / (dx * dx + dy * dy + 1e-12), 0, 1)
        return np.sqrt((X - ax - t * dx) ** 2 + (Y - ay - t * dy) ** 2), t
    def stroke(pts, w0, w1):   # 折線筆畫，寬度從 w0 漸變到 w1（半寬）
        best = np.full(X.shape, 9.0)
        n = len(pts) - 1
        for i in range(n):
            d, t = seg(*pts[i], *pts[i + 1])
            w = w0 + (w1 - w0) * (i + t) / n
            best = np.minimum(best, d - w)
        return best
    skin_rgb = np.median(skin.reshape(-1, 3), 0)
    line = (52, 30, 26)                               # 眼線：深棕黑
    hair = tuple(int(c) for c in hair_rgb)
    brow = tuple(int(min(255, c * 1.15 + 8)) for c in hair_rgb)
    if np.mean(hair_rgb) > 150:   # 白髮／灰髮：眉毛壓暗一點，不然白眉在淺膚色上看不到
        brow = tuple(int(c * 0.72) for c in hair_rgb)
    iris = np.array(cfg["iris"], np.float32)
    ey = -0.02
    hw, hh = (0.205, 0.215) if not female else (0.215, 0.255)     # 眼睛半寬、半高
    if kid:
        hw, hh = 0.23, 0.29
    elif not female and age in ("adult", "old"):
        hh = 0.19                                                  # 大叔、老人：眼睛窄一點
    # 腮紅（女）
    if female:
        for s in (-1, 1):
            d = ell(s * 0.56, -0.47, 0.16, 0.075)
            a = np.clip(1 - (d / 0.07 + 1) * 0.5, 0, 1) * 0.35
            put((236, 140, 140), np.clip(a, 0, 0.32)[..., None])
    for s in (-1, 1):   # s：觀看者左(-1)／右(+1)
        cx = s * 0.5
        lx = (X - cx) * s                 # 往外眼角為正
        # 眼白形狀：上緣圓拱、下緣較平，外眼角略上揚
        t = np.clip(lx / hw, -1.2, 1.2)
        top = ey + hh * np.sqrt(np.clip(1 - t ** 2, 0, 1)) ** 0.75 + 0.03 * t
        bot = ey - hh * 0.80 * np.sqrt(np.clip(1 - t ** 2, 0, 1)) ** 1.3 + 0.02 * t
        inside_x = np.abs(lx) - hw
        d_eye = np.maximum(np.maximum(Y - top, bot - Y), inside_x)
        a_eye = cov(d_eye)
        put((250, 248, 246), a_eye)
        # 上眼皮陰影（眼白上方一條淡灰藍）
        sh = np.clip(1 - (top - Y) / (0.07), 0, 1) * (Y < top)
        put((190, 190, 210), (sh * 0.55)[..., None] * a_eye)
        # 虹膜：縱長橢圓，上暗下亮漸層，邊緣深一圈
        icx, icy = cx - s * 0.008, ey - 0.012
        irx, iry = (0.125, 0.175) if not female else (0.14, 0.195)
        if kid:
            irx, iry = 0.155, 0.22
        elif not female and age in ("adult", "old"):
            irx, iry = 0.12, 0.16
        di = ell(icx, icy, irx, iry)
        g = np.clip((Y - (icy - iry)) / (2 * iry), 0, 1)[..., None]   # 0 下、1 上
        ic = iris[None, None, :] * (1.35 - 0.95 * g) + 18 * (1 - g)
        ic = np.clip(ic, 0, 255) / 255.0
        a_i = cov(di) * a_eye
        col = col * (1 - a_i) + ic * a_i
        put(tuple(int(c * 0.35) for c in cfg["iris"]), cov(np.abs(di) - 0.012) * a_eye)   # 虹膜外圈
        put((24, 14, 12), cov(ell(icx, icy + 0.01, irx * 0.42, iry * 0.48)) * a_eye)   # 瞳孔
        # 上眼線（粗，往外眼角加粗、尾端上翹）
        n = 14
        pts = [((cx + s * (-hw + 2 * hw * i / n)), 0) for i in range(n + 1)]
        pts = [(x, ey + hh * max(0, 1 - ((x - cx) * s / hw) ** 2) ** 0.375 + 0.03 * ((x - cx) * s / hw)) for x, _ in pts]
        flick = (cx + s * (hw + (0.07 if female else 0.04)), pts[-1][1] + (0.06 if female else 0.025))
        d_up = stroke(pts + [flick], 0.012, 0.03 if not female else 0.036)
        put(line, cov(d_up))
        # 雙眼皮線
        crease = [(x, y + 0.075) for x, y in pts[3:-2]]
        put((150, 100, 90), cov(stroke(crease, 0.004, 0.006)) * 0.8)
        # 下眼線：外側一半細線
        bpts = [(cx + s * (hw * (0.15 + 0.85 * i / 8)), 0) for i in range(9)]
        bpts = [(x, ey - hh * 0.8 * max(0, 1 - ((x - cx) * s / hw) ** 2) ** 0.65 + 0.02 * ((x - cx) * s / hw)) for x, _ in bpts]
        put((90, 55, 45), cov(stroke(bpts, 0.003, 0.009)) * 0.9)
        # 高光：左上大、右下小（固定在觀看者左上，兩眼一致）
        put((255, 255, 255), cov(ell(icx - 0.045, icy + 0.075, 0.042, 0.048)) * a_eye)
        put((255, 255, 255), cov(ell(icx + 0.05, icy - 0.085, 0.02, 0.018)) * a_eye * 0.9)
        # 眉毛
        bw = (0.032, 0.014) if not female else (0.02, 0.008)
        by = (0.40 if not female else 0.44) + (0.04 if kid else 0)
        bp = [(cx + s * (-0.30 + 0.06 * i), by + 0.05 * math.sin(math.pi * min(1, i / 7.5)) - (0.02 if not female else 0) * (i / 9)) for i in range(10)]
        put(brow, cov(stroke(bp, bw[0], bw[1])))
    if old:
        # 老人：法令紋、眼下紋、魚尾紋（細、淡，膚色壓暗）
        wc = tuple(int(c * 255 * 0.74) for c in skin_rgb)
        ny0, my0 = geo["nose_y"], geo["mouth_y"]
        for s in (-1, 1):
            put(wc, cov(stroke([(s * 0.20, ny0 + 0.02), (s * 0.30, (ny0 + my0) / 2), (s * 0.34, my0 - 0.06)], 0.006, 0.004)) * 0.75)
            put(wc, cov(stroke([(s * 0.34, -0.30), (s * 0.5, -0.34), (s * 0.66, -0.30)], 0.004, 0.004)) * 0.6)
            for k in (-1, 0, 1):
                put(wc, cov(stroke([(s * 0.78, -0.02 + 0.05 * k), (s * 0.88, -0.02 + 0.08 * k)], 0.004, 0.003)) * 0.6)
    # 鼻子：鼻尖下緣一小筆陰影
    ny = geo["nose_y"]
    put(tuple(int(c * 255 * 0.72) for c in skin_rgb), cov(stroke([(-0.035, ny - 0.02), (0.02, ny - 0.045)], 0.008, 0.006)) * 0.9)
    # 嘴：微笑線＋下唇淡色
    my = geo["mouth_y"]; mw = (0.17 if not female else 0.14) * (0.8 if kid else 1)
    mp = [(-mw + 2 * mw * i / 8, my + 0.025 * ((i / 4 - 1) ** 2) - 0.01) for i in range(9)]
    put((120, 50, 48), cov(stroke(mp, 0.008, 0.008)))
    put((214, 120, 116) if female else tuple(int(c * 255 * 0.82) for c in skin_rgb), cov(ell(0, my - 0.06, mw * 0.45, 0.022)) * 0.45)
    return col


def assemble(src_path, tmp_path, out_path, lv, cid, atlas_png=None, log=print):
    np = _np()
    from PIL import Image
    j0, b0 = glb_read(src_path)
    t, tb = glb_read(tmp_path)
    L = LEVELS[lv]; W = L["atlas"]; cfg = char_cfg(cid)
    prims = read_prims(t, tb, j0)
    tex = orig_textures(j0, b0)
    EL, ER, ipd, eye_front = eye_info(j0, b0)
    M = (EL + ER) / 2
    jn = [j0["nodes"][k]["name"] for k in j0["skins"][0]["joints"]]
    HEAD = jn.index("head")
    # ---- 臉卡座標與五官位置 ----
    def XY(p):   # glTF 座標 → 臉卡（X 往觀看者右＝-x）
        return np.stack([-(p[:, 0] - M[0]) / ipd, (p[:, 1] - M[1]) / ipd], 1)
    CARD = (-1.2, -2.0, 1.2, 1.25)          # X0,Y0,X1,Y1（ipd）
    # 鼻尖、嘴用「來源檔」（沒減面）的 M_face 量：正中線（|X|<0.05）每 0.04 ipd 一格取最前面（z 最小）的點＝臉的正面輪廓
    #   鼻尖＝Y -0.3～-1.0 之間最前面的一格；嘴（上下唇之間的縫）＝鼻尖往下 0.40～0.62 ipd 之間最凹（z 最大）的一格
    #   （01：鼻尖 -0.52、嘴 -1.00；03：-0.56、-1.08。第一版用減過面的網格、不分格，03 低 抓到下巴 -1.38；範圍到 -0.62 時 03 抓到下唇下面的凹 -1.18）
    fp = []
    for m in j0["meshes"]:
        for p in m["primitives"]:
            if j0["materials"][p["material"]]["name"].startswith("M_face"):
                fp.append(np.array(acc_values(j0, b0, p["attributes"]["POSITION"])).reshape(-1, 3))
    fp = np.concatenate(fp); fxy = XY(fp)
    mid = np.abs(fxy[:, 0]) < 0.05
    bins = {}
    for yy, zz in zip(fxy[mid, 1], fp[mid, 2]):
        k = math.floor(yy / 0.04); bins[k] = min(bins.get(k, 9), zz)
    prof = sorted((k * 0.04 + 0.02, z) for k, z in bins.items())
    cand = [(z, y) for y, z in prof if -1.0 < y < -0.3]
    nose_y = min(cand)[1] if cand else -0.55
    cand = [(z, y) for y, z in prof if nose_y - 0.56 < y < nose_y - 0.40]
    mouth_y = max(cand)[1] if cand else nose_y - 0.48
    log("  ipd %.1f mm；鼻尖 Y=%.2f、嘴 Y=%.2f（ipd 單位）" % (ipd * 1000, nose_y, mouth_y))
    def hw_of(q):
        return np.where(q["jt"] == HEAD, q["wt"], 0).sum(1)
    # ---- 眼窩填平 ----
    # 寫實臉的眼窩是凹的、上眼皮往內捲（沒有破洞，眼球拿掉後是一個凹坑）：從正面投影畫的動漫眼睛，上半部會被往內捲的眼皮
    # （法線朝下，不算臉卡）蓋住，3/4 看眼睛會折進凹坑。→ 每隻眼睛周圍橢圓（半寬 EYE_RX、半高 EYE_RY ipd）裡的頂點，
    # 推到「外圈一環頂點擬合的平面、中間往前鼓 0.035 ipd」上（外圈 q=1～1.3 不動，q=0.75～1 漸變），法線改成曲面法線。重疊的幾層會貼在一起，顏色一樣看不出來。
    EYE_RX, EYE_RY, EY0 = 0.36, 0.34, -0.02
    for s_ in (-1, 1):
        cx = s_ * 0.5
        rows = []
        for q in prims:
            if not q["mat"].startswith("M_face"):
                continue
            xy = XY(q["pos"]); hw = hw_of(q)
            qq = np.sqrt(((xy[:, 0] - cx) / EYE_RX) ** 2 + ((xy[:, 1] - EY0) / EYE_RY) ** 2)
            ok = (hw > 0.5) & (q["pos"][:, 2] < M[2] + 0.8 * ipd)   # 前半顆頭（眼窩最深處約 +0.36 ipd；第一版只到 +0.3，眼窩後壁沒移動、從眼睛中間露出一條膚色）
            rows.append((q, xy, qq, ok))
        ring = np.concatenate([np.c_[xy[(qq > 1.0) & (qq < 1.3) & ok & (q["nrm"][:, 2] < -0.2)], q["pos"][(qq > 1.0) & (qq < 1.3) & ok & (q["nrm"][:, 2] < -0.2), 2]] for q, xy, qq, ok in rows])
        if len(ring) < 8:
            log("  !! 眼窩外圈頂點太少，不填平"); continue
        # 平面擬合（3 個參數）＋中間往前鼓 BULGE：第一版用完整二次曲面（6 參數），外圈點分布不均時往內外插失準，中心被推到眼球後面 37 mm
        BULGE = 0.035 * ipd
        basis = lambda x, y: np.stack([np.ones_like(x), x, y], 1)
        coef = np.linalg.lstsq(basis(ring[:, 0], ring[:, 1]), ring[:, 2], rcond=None)[0]
        n_moved = 0
        for q, xy, qq, ok in rows:
            m = ok & (qq < 1.0)
            if not m.any():
                continue
            x, y = xy[m, 0], xy[m, 1]
            zf = basis(x, y) @ coef - BULGE * np.clip(1 - qq[m] ** 2, 0, 1)
            w = np.clip((1.0 - qq[m]) / 0.25, 0, 1)
            q["pos"][m, 2] = q["pos"][m, 2] * (1 - w) + zf * w
            # 曲面法線：z = f(X,Y)，X＝-(x-Mx)/ipd → dz/dx = -f_X/ipd，dz/dy = f_Y/ipd；法線 ∝ (dz/dx, dz/dy, -1)
            fX = coef[1] + BULGE * 2 * (x - cx) / EYE_RX ** 2; fY = coef[2] + BULGE * 2 * (y - EY0) / EYE_RY ** 2
            nn = np.stack([-fX / ipd, fY / ipd, -np.ones_like(x)], 1); nn /= np.linalg.norm(nn, axis=1, keepdims=True)
            q["nrm"][m] = q["nrm"][m] * (1 - w[:, None]) + nn * w[:, None]
            q["nrm"][m] /= np.linalg.norm(q["nrm"][m], axis=1, keepdims=True)
            q.setdefault("eyezone", np.zeros(len(q["pos"]), bool))[m] = True
            n_moved += int(m.sum())
        zc = (basis(np.array([cx]), np.array([EY0])) @ coef)[0] - BULGE
        log("  眼窩填平 %s 眼：%d 個頂點（外圈 %d 點擬合；中心深度 %+.1f mm，外圈平均 %+.1f mm，相對眼球中心）" % ("左" if s_ < 0 else "右", n_moved, len(ring), (zc - M[2]) * 1000, (ring[:, 2].mean() - M[2]) * 1000))
    # 眼窩填平後，原本往內捲的眼皮內側變成「背面朝前」的三角形，跟正面那層疊在一起：雙面材質會把背面的法線反過來 → 光影不同，
    # 眼白上出現一塊塊灰色、虹膜有重影（z-fighting）。→ 刪掉碰到眼窩區、幾何法線朝後（+z）或面積幾乎是 0 的三角形。
    nkill = 0
    for q in prims:
        if "eyezone" not in q:
            continue
        P = q["pos"][q["idx"]]
        ng = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
        area = np.linalg.norm(ng, axis=1)
        kill = q["eyezone"][q["idx"]].any(1) & ((ng[:, 2] > 0) | (area < 1e-10))
        q["idx"] = q["idx"][~kill]; nkill += int(kill.sum())
    log("  眼窩背面三角形刪掉 %d 個" % nkill)
    # ---- 臉卡三角形挑選、法線修正 ----
    # 橢球中心（臉朝 -Z → 往後＝+z）：放在雙眼後 2.0 ipd、下 0.5 ipd → 臉部法線大多朝前，toon 光下整張臉同一個色階、只有側邊／下巴底一條乾淨的陰影
    #   （第一版放在後 0.9 ipd：臉像一顆小球，臉頰中間有一條鋸齒狀的明暗交界）
    C = np.array([M[0], M[1] - 0.5 * ipd, M[2] + 2.0 * ipd])
    card_tris = []
    for q in prims:
        q["card"] = np.zeros(len(q["idx"]), bool)
        hw = hw_of(q); xy = XY(q["pos"])
        inbox = (xy[:, 0] > CARD[0] + 0.05) & (xy[:, 0] < CARD[2] - 0.05) & (xy[:, 1] > CARD[1] + 0.05) & (xy[:, 1] < CARD[3] - 0.05)
        front = (-q["nrm"][:, 2] > 0.3) & (q["pos"][:, 2] < M[2] + 0.35 * ipd)
        # 法線修正（臉部材質＋頭骨權重高的頂點；邊緣漸變）
        if q["mat"].startswith("M_face") or q["mat"].startswith("M_skin"):
            sph = q["pos"] - C; sph /= np.linalg.norm(sph, axis=1, keepdims=True)
            # 範圍：左右 |X|<1.35（到耳前）、上到額頭、下到下巴底（嘴往下 0.9）；第一版只到 |X|<1.15、強度 0.8 → 臉頰、下顎還有一塊塊 toon 色階
            fx = np.clip((1.35 - np.abs(xy[:, 0])) / 0.4, 0, 1) * np.clip((xy[:, 1] - (mouth_y - 0.9)) / 0.3, 0, 1) * np.clip((1.4 - xy[:, 1]) / 0.3, 0, 1)
            k = (0.92 * fx * np.clip((hw - 0.4) / 0.3, 0, 1))[:, None]
            n = q["nrm"] * (1 - k) + sph * k
            q["nrm"] = n / np.linalg.norm(n, axis=1, keepdims=True)
        if not q["mat"].startswith("M_face"):
            continue
        ok_v = (hw > 0.5) & inbox & (front | q.get("eyezone", np.zeros(len(hw), bool)))
        q["card"] = ok_v[q["idx"]].all(1)
        # 2026-12-14 主角新臉：眼窩填平後，眼窩邊緣有些三角形「一個頂點在眼窩區、另外兩個不朝前」→ 沒進臉卡（低 11、中 15 個），眼睛旁邊會露出沒畫到的皮膚色。
        #   → 碰到眼窩區的三角形，只要 3 個頂點都是頭骨權重 >0.5、在臉卡方框內，就一律算臉卡（不看朝向）。
        if "eyezone" in q:
            base_ok = ((hw > 0.5) & inbox)[q["idx"]].all(1)
            q["card"] |= q["eyezone"][q["idx"]].any(1) & base_ok
        if "eyezone" in q:
            ez = q["eyezone"][q["idx"]].any(1) & ~q["card"]
            if ez.any():
                bad = q["idx"][ez].ravel()
                log("  !! 眼窩內不是臉卡的三角形 %d（頭骨權重<0.5：%d、超出方框：%d、不朝前：%d）" % (int(ez.sum()), int((hw[bad] <= 0.5).sum()), int((~inbox[bad]).sum()), int((~(front | q["eyezone"])[bad]).sum())))
    # ---- 下巴／脖子法線平滑 ----
    # 第一階段：下巴底、脖子有一條鋸齒狀的 toon 陰影（低面數網格的頂點法線一格一格跳）。
    # → 頭＋脖子骨頭權重 > 0.25 的皮膚頂點（M_face、M_skin），法線改成半徑 SMOOTH_R 內所有頂點法線的高斯加權平均（位置一樣的頂點＝UV 縫兩邊，也會一樣）
    from scipy.spatial import cKDTree
    NECK = jn.index("neck_01") if "neck_01" in jn else -1
    SMOOTH_R = 0.30 * ipd
    sk_list = []
    for qi, q in enumerate(prims):
        if q["mat"].startswith("M_face") or q["mat"].startswith("M_skin"):
            w_hn = np.where((q["jt"] == HEAD) | (q["jt"] == NECK), q["wt"], 0).sum(1)
            for vi in np.where(w_hn > 0.25)[0]:
                sk_list.append((qi, vi))
    if sk_list:
        Pp = np.array([prims[a]["pos"][b] for a, b in sk_list]); Nn = np.array([prims[a]["nrm"][b] for a, b in sk_list])
        tree = cKDTree(Pp)
        out_n = np.empty_like(Nn)
        for i, nb in enumerate(tree.query_ball_point(Pp, SMOOTH_R)):
            d2 = ((Pp[nb] - Pp[i]) ** 2).sum(1)
            w_ = np.exp(-d2 / (2 * (SMOOTH_R / 2) ** 2))
            v = (Nn[nb] * w_[:, None]).sum(0); out_n[i] = v / (np.linalg.norm(v) + 1e-9)
        for (a, b), n_ in zip(sk_list, out_n):
            prims[a]["nrm"][b] = n_
        log("  頭頸皮膚法線平滑 %d 個頂點（半徑 %.0f mm）" % (len(sk_list), SMOOTH_R * 1000))
    # 臉卡三角形另外複製頂點（UV 不一樣）
    for q in prims:
        if not q["card"].any():
            continue
        vs = np.unique(q["idx"][q["card"]])
        remap = {int(v): len(q["pos"]) + i for i, v in enumerate(vs)}
        for k in ("pos", "nrm", "uv", "jt", "wt"):
            q[k] = np.concatenate([q[k], q[k][vs]])
        q["is_card_v"] = np.zeros(len(q["pos"]), bool); q["is_card_v"][len(q["pos"]) - len(vs):] = True
        ci = q["idx"][q["card"]]
        q["idx"][q["card"]] = np.vectorize(lambda v: remap[int(v)])(ci)
    log("  臉卡三角形 %d" % sum(int(q["card"].sum()) for q in prims))
    if os.environ.get("TOON_DUMP"):   # 除錯：存每個 primitive 的資料
        import pickle; pickle.dump(dict(prims=prims, M=M, ipd=ipd), open(os.environ["TOON_DUMP"], "wb"))
    # ---- 貼圖區塊 ----
    def tri_area(q, m):
        P = q["pos"][q["idx"][m]]
        return float(np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1).sum() / 2)
    entries = {}    # 材質名稱 → dict(area, bb, src, …)
    for q in prims:
        m = ~q["card"]
        if not m.any():
            continue
        e = entries.setdefault(q["mat"], dict(area=0.0, uvs=[]))
        e["area"] += tri_area(q, m)
        e["uvs"].append(q["uv"][np.unique(q["idx"][m])])
    total = sum(e["area"] for e in entries.values())
    FLAT = L.get("flat", False)
    FIX = {"__card": L.get("card_frac", 0.10)}
    def is_flat(name):   # 低：這個材質用單一代表色（＋收邊色）
        return FLAT and not (name.startswith("M_face") or "hair_cards" in name or name in METAL)
    sizes = []; names = []
    for name, e in entries.items():
        uv = np.concatenate(e["uvs"])
        e["bb"] = (uv[:, 0].min(), uv[:, 1].min(), uv[:, 0].max(), uv[:, 1].max())
        src, fac, amode = tex.get(name, (None, [1, 1, 1, 1], "OPAQUE"))
        e["src"], e["fac"], e["amode"] = src, fac, amode
        if name in METAL:
            sizes.append((72, 12) if not FLAT else (24, 4)); names.append(name); continue
        if is_flat(name):
            sizes.append((16, 4)); names.append(name); continue
        if src is None:
            sizes.append((8, 8)); names.append(name); continue
        frac = L.get("hair_frac", 0.10) if "hair_cards" in name else (1 - 0.20) * e["area"] / total * (1.4 if re.search("skin|face", name, re.I) else 1.0)
        if FLAT and name.startswith("M_face"):
            frac = 0.08          # 低：臉部（臉卡以外：側臉、耳朵、脖子、後腦）壓平後幾乎單色，小塊就夠
        Hs, Ws = src.shape[:2]
        du = max(e["bb"][2] - e["bb"][0], 1e-3) * Ws; dv = max(e["bb"][3] - e["bb"][1], 1e-3) * Hs
        asp = min(4, max(0.25, du / dv))
        A = frac * W * W
        w = math.sqrt(A * asp); h = A / max(w, 1)
        k = min(1.0, du / w, dv / h)      # 不放大超過原貼圖解析度
        sizes.append((int(w * k) + 8, int(h * k) + 8)); names.append(name)
    cw = math.sqrt(FIX["__card"] * W * W * (CARD[2] - CARD[0]) / (CARD[3] - CARD[1]))
    ch = cw * (CARD[3] - CARD[1]) / (CARD[2] - CARD[0])
    sizes.append((int(cw), int(ch))); names.append("__card")
    rects = dict(zip(names, pack(sizes, W)))
    atlas = np.zeros((W, W, 4), np.float32); atlas[..., 3] = 1
    PAD = 4
    skin_med = None; hair_rgb = None
    for name, e in entries.items():   # 髮色先算（鬍子底色、眉毛要用）
        if "hair_cards" in name and e["src"] is not None:
            a = e["src"][..., 3] > 0.5
            hair_rgb = np.median(e["src"][a][:, :3], 0) * 255 if a.any() else np.array([60, 40, 30])
    for name, e in entries.items():
        x, y, w, h = rects[name]
        fac = np.array(e["fac"], np.float32)
        if name in METAL:
            # 金屬漸層條（左暗 → 中 → 高光 → 右邊回落），UV 依頂點法線在條上取位置（見「UV 重新對應」）
            base = np.array(srgb_from_lin(fac[:3]), np.float32)
            if e["src"] is not None:
                base = base * np.median(e["src"][..., :3].reshape(-1, 3), 0)
            if L.get("metal_tone") and is_warm_metal(name, base):
                log("  暖色金屬加深（漸層條）%s：%s → %s" % (name, tuple(int(c * 255) for c in base), tuple(int(c * 255) for c in metal_tone(base))))
                base = metal_tone(base)
            ts = (np.arange(w) + 0.5) / w
            keys = [(0.0, 0.40), (0.45, 0.85), (0.68, 1.05), (0.80, 1.6), (0.88, 1.05), (1.0, 0.9)]
            mul = np.interp(ts, [k for k, _ in keys], [v for _, v in keys])
            strip = np.clip(base[None, :] * mul[:, None] + np.where(mul > 1.3, 0.18, 0)[:, None], 0, 1)
            atlas[y:y + h, x:x + w, :3] = strip[None, :, :]; atlas[y:y + h, x:x + w, 3] = 1
            e["rect_uv"] = None; e["metal"] = (x, y, w, h); continue
        if is_flat(name):
            # 代表色＝貼圖中位數 × baseColorFactor（＋布料光澤）；收邊色＝深一階（本身很暗的反過來提亮）
            fs = np.array(srgb_from_lin(fac[:3]), np.float32)
            if e["src"] is not None:
                # 只取「真的有用到」的貼圖位置：在三角形重心＋頂點的 UV 上取樣（第一版取整張貼圖的中位數，
                #   16 的背心、17 的上衣貼圖大半是沒用到的空白 → 代表色變成灰／黃）
                Hs_, Ws_ = e["src"].shape[:2]
                uvs_ = []
                for q in prims:
                    if q["mat"] != name:
                        continue
                    tri_uv = q["uv"][q["idx"]]
                    uvs_ += [tri_uv.mean(1), tri_uv.reshape(-1, 2)]
                uu = np.concatenate(uvs_) if uvs_ else np.zeros((1, 2))
                xi = (np.mod(uu[:, 0], 1) * Ws_).astype(int).clip(0, Ws_ - 1); yi = (np.mod(uu[:, 1], 1) * Hs_).astype(int).clip(0, Hs_ - 1)
                sm = e["src"][yi, xi]
                if e["amode"] != "OPAQUE":
                    sm = sm[sm[:, 3] > 0.3] if (sm[:, 3] > 0.3).any() else sm
                main = np.median(sm[:, :3], 0) * fs
                alpha = float(np.median(e["src"][..., 3])) if e["amode"] == "BLEND" else 1.0
                if e["amode"] == "BLEND" and not any("glasses" in q["node"] for q in prims if q["mat"] == name):
                    alpha = 1.0
            else:
                main = fs; alpha = float(fac[3])
            if name in SHEEN:
                main = np.clip(main + 0.25 * np.array(SHEEN[name], np.float32), 0, 1)
            if L.get("metal_tone") and is_warm_metal(name, main):
                log("  暖色金屬加深 %s：%s → %s" % (name, tuple(int(c * 255) for c in main), tuple(int(c * 255) for c in metal_tone(main))))
                main = metal_tone(main)
            lm = float(main @ np.array([0.2126, 0.7152, 0.0722]))
            trim = np.clip(main * 1.9 + 0.07, 0, 1) if lm < 0.10 else main * 0.6
            atlas[y:y + h, x:x + 12, :3] = main; atlas[y:y + h, x + 12:x + w, :3] = trim
            atlas[y:y + h, x:x + w, 3] = alpha
            e["rect_uv"] = None; e["flatrect"] = (x, y, w, h); continue
        if e["src"] is None:
            c = np.array(srgb_from_lin(fac[:3]) + [fac[3]], np.float32)
            atlas[y:y + h, x:x + w] = c; e["rect_uv"] = None; continue
        src = e["src"]
        if re.search(r"skin|face", name, re.I):
            beard = None
            if name.startswith("M_face") and cfg.get("beard"):
                beard = beard_mask(src, [q for q in prims if q["mat"] == name], XY, nose_y, mouth_y, log)
            src, med = flatten_skin(src)
            if beard is not None:
                bm_, bcol = beard
                # 鬍子底色用髮色（鬍子本身是髮片，底下的皮膚塗成同色，髮片之間的縫才不會露出膚色）；第一版用貼圖中位數，混到皮膚變淺棕
                if hair_rgb is not None:
                    bcol = (np.asarray(hair_rgb, np.float32) / 255.0) * 0.95
                src = src.copy(); src[..., :3] = src[..., :3] * (1 - bm_[..., None]) + bcol[None, None, :] * bm_[..., None]
            if name.startswith("M_face"):
                skin_med = med; e["flat"] = src
        if "hair_cards" in name:
            if FLAT:   # 低：髮片只留透明度（髮絲形狀），顏色統一成髮色
                src = src.copy(); src[..., :3] = hair_rgb / 255.0
        u0, v0, u1, v1 = e["bb"]
        du, dv = max(u1 - u0, 1e-6), max(v1 - v0, 1e-6)
        pu, pv = PAD / max(1, w - 2 * PAD) * du, PAD / max(1, h - 2 * PAD) * dv
        img = resample(src, (u0 - pu, v0 - pv, u1 + pu, v1 + pv), w, h, 0)
        img[..., :3] *= np.array(srgb_from_lin(fac[:3]) if (fac[:3] != 1).any() else [1, 1, 1], np.float32)
        img[..., 3] *= fac[3]
        if name in SHEEN:   # 布料光澤：底色加 0.25×光澤色（不然 toon 版的長袍、裙子比寫實版暗一截）
            img[..., :3] = np.clip(img[..., :3] + 0.25 * np.array(SHEEN[name], np.float32), 0, 1)
        if e["amode"] == "OPAQUE":
            img[..., 3] = 1
        elif e["amode"] == "BLEND":
            # 單一材質是 MASK（門檻 0.3）：眼鏡鏡片保留原透明度（< 0.3 → 看不到，只剩鏡框）；
            # 其他半透明（藥草師的玻璃瓶、劍師的薄紗）alpha > 0.1 一律不透明，不然整個消失
            if not any("glasses" in q["node"] for q in prims if q["mat"] == name):
                img[..., 3] = (img[..., 3] > 0.1).astype(np.float32)
        atlas[y:y + h, x:x + w] = img
        e["rect_uv"] = (x, y, w, h, u0 - pu, v0 - pv, u1 + pu, v1 + pv)
    # ---- 臉卡：光柵化（取壓平後的臉部膚色）＋畫五官 ----
    x, y, w, h = rects["__card"]
    face_e = entries[next(n for n in entries if n.startswith("M_face"))]
    tris_px, attrs = [], []
    for q in prims:
        if not q["card"].any():
            continue
        tri = q["idx"][q["card"]]
        xy = XY(q["pos"])[tri]                        # (T,3,2)
        cu = (xy[..., 0] - CARD[0]) / (CARD[2] - CARD[0]) * w
        cv = (CARD[3] - xy[..., 1]) / (CARD[3] - CARD[1]) * h
        tris_px.append(np.stack([cu, cv], -1)); attrs.append(q["uv"][tri])
    TP = np.concatenate(tris_px); AT = np.concatenate(attrs)
    uvimg, mask = raster(TP, AT, w, h)
    uvimg = dilate_fill(uvimg, mask)
    flat = face_e["flat"]; Hs, Ws = flat.shape[:2]
    from scipy.ndimage import map_coordinates
    sk = np.stack([map_coordinates(flat[..., c], [uvimg[..., 1] * Hs - 0.5, uvimg[..., 0] * Ws - 0.5], order=1, mode="grid-wrap") for c in range(3)], -1)
    gx, gy = np.meshgrid((np.arange(w) + 0.5) / w, (np.arange(h) + 0.5) / h)
    X = CARD[0] + gx * (CARD[2] - CARD[0]); Y = CARD[3] - gy * (CARD[3] - CARD[1])
    face_rgb = paint_face(X, Y, sk, cfg, hair_rgb if hair_rgb is not None else np.array([60, 40, 30]),
                          dict(px=(CARD[2] - CARD[0]) / w, nose_y=nose_y, mouth_y=mouth_y))
    atlas[y:y + h, x:x + w, :3] = face_rgb; atlas[y:y + h, x:x + w, 3] = 1
    # ---- UV 重新對應 ----
    for q in prims:
        uv = q["uv"].copy()
        e = entries.get(q["mat"])
        if e is not None:
            if e.get("metal") is not None:
                # 假金屬高光：朝上、朝前的面取漸層條右邊（亮、高光），朝下取左邊（暗）。法線是綁定姿勢的，所以高光跟著物件走，像 matcap
                rx, ry, rw, rh = e["metal"]
                t_ = np.clip(0.5 + 0.42 * q["nrm"][:, 1] - 0.22 * q["nrm"][:, 2] + 0.1 * q["nrm"][:, 0], 0.02, 0.98)
                uv[:, 0] = (rx + 1 + t_ * (rw - 2)) / W; uv[:, 1] = (ry + rh / 2) / W
            elif e.get("flatrect") is not None:
                # 收邊：這個 primitive 的開口邊（依位置合併頂點後，只被一個三角形用到的邊）上的頂點 → 條的右端（收邊色），
                # 其他頂點 → 左邊（代表色）；三角形內插時在 12/16 處變色 → 靠邊約兩成寬的一條收邊。皮膚、小零件（<24 面）不收邊。
                rx, ry, rw, rh = e["flatrect"]
                uv[:, 0] = (rx + 2) / W; uv[:, 1] = (ry + rh / 2) / W
                if not re.search(r"skin", q["mat"], re.I) and len(q["idx"]) >= 24:
                    key = np.round(q["pos"] / 1e-5).astype(np.int64)
                    _, vid = np.unique(key, axis=0, return_inverse=True); vid = vid.ravel()
                    T = vid[q["idx"]]
                    E = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1)
                    ue, cnt = np.unique(E, axis=0, return_counts=True)
                    be = ue[cnt == 1]
                    # 只收「長的開口邊」（一圈 > 15 cm：下擺、袖口、領口、材質交界）；破洞、減面留下的小缺口不收
                    #   （第一版所有開口邊都收：藥草師的圍裙有很多小缺口，整片變成深淺斑塊）
                    par = np.arange(vid.max() + 1)
                    def find(a):
                        while par[a] != a:
                            par[a] = par[par[a]]; a = par[a]
                        return a
                    for a_, b_ in be:
                        ra, rb = find(a_), find(b_)
                        if ra != rb: par[ra] = rb
                    first = {}
                    for k_ in range(len(vid)):
                        first.setdefault(vid[k_], k_)
                    P0 = np.array([q["pos"][first[a_]] for a_ in be[:, 0]]) if len(be) else np.zeros((0, 3))
                    P1 = np.array([q["pos"][first[b_]] for b_ in be[:, 1]]) if len(be) else np.zeros((0, 3))
                    elen = np.linalg.norm(P1 - P0, axis=1) if len(be) else np.zeros(0)
                    comp = {}
                    for (a_, _), l_ in zip(be, elen):
                        r_ = find(a_); comp[r_] = comp.get(r_, 0) + l_
                    bverts = np.zeros(vid.max() + 1, bool)
                    for a_, b_ in be:
                        if comp[find(a_)] > 0.15:
                            bverts[a_] = bverts[b_] = True
                    uv[bverts[vid], 0] = (rx + rw - 0.5) / W
            elif e.get("rect_uv") is None:
                rx, ry, rw, rh = rects[q["mat"]]
                uv[:] = [(rx + rw / 2) / W, (ry + rh / 2) / W]
            else:
                rx, ry, rw, rh, a0, b0_, a1, b1 = e["rect_uv"]
                uv[:, 0] = (rx + (uv[:, 0] - a0) / (a1 - a0) * rw) / W
                uv[:, 1] = (ry + (uv[:, 1] - b0_) / (b1 - b0_) * rh) / W
        if q.get("is_card_v") is not None:
            cvm = q["is_card_v"]; xy = XY(q["pos"][cvm])
            uv[cvm, 0] = (x + (xy[:, 0] - CARD[0]) / (CARD[2] - CARD[0]) * w) / W
            uv[cvm, 1] = (y + (CARD[3] - xy[:, 1]) / (CARD[3] - CARD[1]) * h) / W
        q["uv2"] = np.clip(uv, 0, 1)
    # ---- 合併 ----
    pos = np.concatenate([q["pos"] for q in prims]).astype(np.float32)
    nrm = np.concatenate([q["nrm"] for q in prims])
    uv = np.concatenate([q["uv2"] for q in prims])
    jt = np.concatenate([q["jt"] for q in prims]).astype(np.uint8)
    wt = np.concatenate([q["wt"] for q in prims])
    off = np.cumsum([0] + [len(q["pos"]) for q in prims])
    idx = np.concatenate([q["idx"] + off[i] for i, q in enumerate(prims)])
    # 量化
    nb = np.zeros((len(nrm), 4), np.int8); nb[:, :3] = np.clip(np.round(nrm * 127), -127, 127)
    uq = np.round(uv * 65535).astype(np.uint16)
    wt = wt / np.maximum(wt.sum(1, keepdims=True), 1e-9)
    wq = np.round(wt * 255).astype(np.int32)
    fix = 255 - wq.sum(1); am = wq.argmax(1); wq[np.arange(len(wq)), am] += fix
    wq = wq.astype(np.uint8)
    ib = idx.astype(np.uint16 if len(pos) < 65536 else np.uint32)
    # ---- 貼圖編碼 ----
    a8 = np.clip(atlas * 255 + 0.5, 0, 255).astype(np.uint8)
    pil = Image.fromarray(a8, "RGBA")
    has_alpha = (a8[..., 3] < 255).any()
    bio = io.BytesIO()
    if has_alpha:
        pil.save(bio, "WEBP", quality=L["webp_q"], method=6, alpha_quality=80)
    else:
        pil.convert("RGB").save(bio, "WEBP", quality=L["webp_q"], method=6)
    img_bytes = bio.getvalue()
    if atlas_png:
        pil.save(atlas_png)
    # ---- 寫 GLB：骨架、skin、動畫照抄來源 ----
    j = json.loads(json.dumps(j0))
    bvdata = [b0[bv.get("byteOffset", 0): bv.get("byteOffset", 0) + bv["byteLength"]] for bv in j["bufferViews"]]
    keep_node = None
    for n in j["nodes"]:
        if "mesh" in n:
            if keep_node is None and "skin" in n:
                keep_node = n
            else:
                n.pop("mesh"); n.pop("skin", None)
    def add(data, acc, target=None, stride=None):
        bvdata.append(data)
        bv = {"buffer": 0, "byteLength": len(data)}
        if target: bv["target"] = target
        if stride: bv["byteStride"] = stride
        j["bufferViews"].append(bv)
        acc["bufferView"] = len(j["bufferViews"]) - 1
        j["accessors"].append(acc); return len(j["accessors"]) - 1
    n = len(pos)
    A = {
        "POSITION": add(pos.tobytes(), {"componentType": 5126, "count": n, "type": "VEC3", "min": pos.min(0).tolist(), "max": pos.max(0).tolist()}, 34962),
        "NORMAL": add(nb.tobytes(), {"componentType": 5120, "normalized": True, "count": n, "type": "VEC3"}, 34962, 4),
        "TEXCOORD_0": add(uq.tobytes(), {"componentType": 5123, "normalized": True, "count": n, "type": "VEC2"}, 34962),
        "JOINTS_0": add(jt.tobytes(), {"componentType": 5121, "count": n, "type": "VEC4"}, 34962),
        "WEIGHTS_0": add(wq.tobytes(), {"componentType": 5121, "normalized": True, "count": n, "type": "VEC4"}, 34962),
    }
    ii = add(ib.tobytes(), {"componentType": 5123 if ib.dtype == np.uint16 else 5125, "count": int(ib.size), "type": "SCALAR"}, 34963)
    j["meshes"] = [{"name": cid + "_toon", "primitives": [{"attributes": A, "indices": ii, "material": 0}]}]
    keep_node["mesh"] = 0
    bvdata.append(img_bytes); j["bufferViews"].append({"buffer": 0, "byteLength": len(img_bytes)})
    j["images"] = [{"name": cid + "_toon_" + lv, "mimeType": "image/webp", "bufferView": len(j["bufferViews"]) - 1}]
    j["samplers"] = [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}]
    j["textures"] = [{"sampler": 0, "extensions": {"EXT_texture_webp": {"source": 0}}}]
    mat = {"name": "M_toon", "doubleSided": True, "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}, "metallicFactor": 0, "roughnessFactor": 0.85}}
    if has_alpha:
        mat.update(alphaMode="MASK", alphaCutoff=0.3)
    j["materials"] = [mat]
    j["extensionsUsed"] = ["EXT_texture_webp", "KHR_mesh_quantization"]
    j["extensionsRequired"] = ["EXT_texture_webp", "KHR_mesh_quantization"]
    j.setdefault("asset", {})["generator"] = "make_toon_lod.py"
    j, out = compact(j, bvdata)
    glb_write(out_path, j, out)
    log("  輸出 %s：三角形 %d、頂點 %d、貼圖 %d KB、檔案 %.2f MB" % (os.path.basename(out_path), len(idx), n, len(img_bytes) // 1024, os.path.getsize(out_path) / 1e6))


# =============================================================================================
def cmd_build(a):
    ids = a.only.split(",") if a.only else all_chars(a.src)
    if a.skip:
        ids = [i for i in ids if i not in a.skip.split(",")]
    lvs = a.levels.split(",")
    os.makedirs(a.out, exist_ok=True)
    wd = WORK; os.makedirs(wd, exist_ok=True)
    jobs = []
    for cid in ids:
        src = os.path.join(a.src, cid + "_m.glb")
        if not os.path.exists(src):
            src = os.path.join(a.src, cid + ".glb")
        for lv in lvs:
            jobs.append(dict(src=src, tmp=os.path.join(wd, "%s_%s.tmp.glb" % (cid, lv)), cid=cid, lv=lv,
                             out=os.path.join(a.out, "%s_toon_%s.glb" % (cid, lv)), **{k: v for k, v in LEVELS[lv].items() if k in ("target", "hair_keep", "face_ratio")}))
    if a.mcp:          # 只寫清單、印 MCP 程式碼；Blender 做完再用 --skip-blender 組合
        jp = os.path.join(wd, "jobs_mcp.json"); json.dump(jobs, open(jp, "w", encoding="utf-8"), ensure_ascii=False)
        me = os.path.abspath(__file__).replace("\\", "/")
        print("共 %d 個工作。在 Blender MCP 執行：" % len(jobs))
        print("import sys; sys.argv = ['blender', '--', 'blender', r'%s', 'mcp']" % jp.replace("\\", "/"))
        print("exec(open(r'%s', encoding='utf-8').read(), {'__name__': '__main__', '__file__': r'%s'})" % (me, me))
        print("做完再跑同一行指令，把 --mcp 換成 --skip-blender（組合貼圖、輸出 _toon_*.glb）")
        return
    if not a.skip_blender:
        jp = os.path.join(wd, "jobs.json")
        json.dump(jobs, open(jp, "w", encoding="utf-8"), ensure_ascii=False)
        cmd = [BLENDER, "-b", "--factory-startup", "--python", os.path.abspath(__file__), "--", "blender", jp]
        if os.path.exists(LOCAL_RUN) and not a.no_guard:
            cmd = [sys.executable, LOCAL_RUN] + cmd
        print(" ".join(cmd), flush=True)
        rc = subprocess.run(cmd).returncode
        if rc:
            print("!! Blender 回傳", rc)
    for jb in jobs:
        print("== 組合 %s %s" % (jb["cid"], jb["lv"]), flush=True)
        assemble(jb["src"], jb["tmp"], jb["out"], jb["lv"], jb["cid"],
                 atlas_png=os.path.join(wd, "%s_toon_%s_atlas.png" % (jb["cid"], jb["lv"])) if a.atlas_png else None)


def anim_sig(j, b):
    """動畫簽章：名稱＋每個 channel 目標骨頭名稱＋關鍵格資料雜湊。"""
    out = []
    for an in j.get("animations", []):
        h = hashlib.md5()
        for c in an["channels"]:
            sp = an["samplers"][c["sampler"]]
            h.update((j["nodes"][c["target"]["node"]]["name"] + c["target"]["path"]).encode())
            h.update(acc_bytes(j, b, sp["input"])); h.update(acc_bytes(j, b, sp["output"]))
        out.append((an.get("name"), h.hexdigest()[:10]))
    return out


def cmd_check(a):
    rows = []
    for f in sorted(os.listdir(a.out)):
        m = re.match(r"^(.+)_toon_([lm])\.glb$", f)
        if not m:
            continue
        cid, lv = m.groups()
        j, b = glb_read(os.path.join(a.out, f))
        o, ob = glb_read(os.path.join(a.src, cid + ".glb"))
        bones = lambda g: [g["nodes"][k]["name"] for k in g["skins"][0]["joints"]]
        same_b = bones(j) == bones(o)
        same_a = anim_sig(j, b) == anim_sig(o, ob)
        nmat = len(j["materials"]); nprim = sum(len(mm["primitives"]) for mm in j["meshes"])
        print("%s %s：骨頭 %d（%s）動畫 %d（%s）三角形 %d 材質 %d primitive %d 貼圖 %d 張 檔案 %.2f MB" % (
            cid, lv, len(bones(j)), "同原檔" if same_b else "!! 不同", len(j.get("animations", [])), "資料同原檔" if same_a else "!! 不同",
            tri_count(j), nmat, nprim, len(j.get("images", [])), os.path.getsize(os.path.join(a.out, f)) / 1e6))


if __name__ == "__main__":
    if "--" in sys.argv and sys.argv[sys.argv.index("--") + 1:][:1] == ["blender"]:
        _a = sys.argv[sys.argv.index("--") + 1:]
        if len(_a) > 2 and _a[2] == "mcp":
            bl_main(_a[1], mcp=True)          # MCP：不 sys.exit（會關掉使用者的 Blender），下面的命令列也不跑
        else:
            bl_main(_a[1]); sys.exit(0)
if __name__ == "__main__" and not ("--" in sys.argv and sys.argv[sys.argv.index("--") + 1:][:1] == ["blender"]):
    import argparse
    ap = argparse.ArgumentParser(description="人物動漫風低面數 LOD（低／中）")
    sp = ap.add_subparsers(dest="cmd", required=True)
    for name in ("build", "check"):
        p = sp.add_parser(name)
        p.add_argument("--out", default=DEF_OUT)
        p.add_argument("--src", default=CHARS)
        if name == "build":
            p.add_argument("--only", default="", help="逗號分隔；空白＝全部人物")
            p.add_argument("--skip", default="", help="跳過（例：主角在等新臉 → --skip 01-hero）")
            p.add_argument("--levels", default="l,m")
            p.add_argument("--keep-tmp", action="store_true", help="（舊參數，暫存檔現在一律留在 assets/models/src_lod/work/toon）")
            p.add_argument("--skip-blender", action="store_true", help="只重跑組合（要先用 --keep-tmp 留暫存檔）")
            p.add_argument("--atlas-png", action="store_true")
            p.add_argument("--no-guard", action="store_true")
            p.add_argument("--mcp", action="store_true", help="不開 Blender：寫工作清單＋印 Blender MCP 要執行的程式碼（2026-12-14 起規定用 MCP）")
    a = ap.parse_args()
    {"build": cmd_build, "check": cmd_check}[a.cmd](a)
