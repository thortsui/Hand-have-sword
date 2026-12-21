# -*- coding: utf-8 -*-
"""
make_lods.py — 《符文劍》模型畫質等級（低／中／高／極高）批次產生工具

【用途】
  遊戲開始畫面左下角的「畫質」選單決定載入哪一級模型（fx3d/lod.js 依 assets/models/lods.json 挑檔案）：
    低   <name>_l.glb   新做：減面
    中   <name>_m.glb   人物／街道＝原本的手機版（不重做）；怪物原本沒有手機版 → 新做（減面）
    高   <name>.glb     原檔（電腦版）
    極高 <name>_u.glb   新做：細分（比原檔多約 2～4 倍面）
  這支腳本做三件事：
    1. build：用 Blender 4.2 產生缺的 _l／_m／_u（只改網格幾何；骨架、動畫、材質、貼圖「位元組完全照抄」原檔）
    2. stats：統計每個模型每一級的三角形數、檔案大小 → src_lod/LODS.md（給人看）＋ assets/models/lods.json（遊戲讀，含檔案雜湊當快取版本）
    3. check：檢查每個新檔的骨架、動畫數跟原檔一樣，三角形數 低<中<高<極高（中＝高 的街道例外，見下）

【用法】（都在專案根目錄執行；Blender 一律自動包 local_run.py 防閃退閘門，筆電同時最多 2 個重工作）
  python -X utf8 assets/models/src_lod/make_lods.py build                      # 全部模型、缺的等級都做
  python -X utf8 assets/models/src_lod/make_lods.py build --only bat,chars/01-hero --levels l,u
  python -X utf8 assets/models/src_lod/make_lods.py build --chars-src "D:/.../assets/models/chars"   # 人物來源改用別的資料夾（例：主目錄剛換臉的主角），輸出仍寫進本專案
  python -X utf8 assets/models/src_lod/make_lods.py build --street-src "D:/.../assets/models/street"   # 街道來源改用別的資料夾（同上）
  python -X utf8 assets/models/src_lod/make_lods.py build --force              # 已經有的也重做
  python -X utf8 assets/models/src_lod/make_lods.py stats                      # 重寫 LODS.md、lods.json（不用 Blender，幾秒）；人物只列 GAME_CHARS
  python -X utf8 assets/models/src_lod/make_lods.py stats --all-chars          # 人物全部列（07～22 還沒接進遊戲／沒提交，不要拿這個結果上線）
  python -X utf8 assets/models/src_lod/make_lods.py check                      # 驗證
  python -X utf8 assets/models/src_lod/make_lods.py drop                       # 刪掉沒比上一級少 5% 的新檔（build 最後會自動做）
  ★ 換了任何模型檔（包括原檔、_m）都要重跑 stats：lods.json 的雜湊就是玩家手機快取的版本，沒更新會一直用舊檔。

【每級比例的由來】
  人物：原檔（高）約 33,800 三角形、手機版（中）約 16,900（chars/src/export.py 的 TRI_MAX）。
        低＝從 中 再減到約 50%（約 8,500）：給舊手機；眼睛、睫毛、淚線、眼窩陰影不減；臉（M_face 材質＋頭骨權重 > 0.5 的面）最多減到 50%（其他部分約減到 44%），
            其他（身體、衣服、配件）照預算減；髮片不能減面（會破洞，export.py 的經驗）→ 改成隔一片刪一片（中 已經隔一片刪一片，低 再刪一半）。
            （第一版臉部完全不減＋髮片留 2/3：臉＋髮片就佔了 13,000 面，其他只能減到 10%，披風、書、劍整個變形 → 改成上面的分配）
        極高＝原檔用「保形細分」（每個三角形切成 4 個，原頂點不動、新頂點沿曲面補，見下）；髮片不細分（細分只多面、不會更好看）。
  怪物：原本只有一個檔（約 500～3,700 三角形，低多邊形平面著色風格）。
        中＝高 的 75%、低＝高 的 50%（「約 高 的 50%」；怪物太小，低若再從 中 減一半會變形）；
        小於 12 個三角形的零件、發光零件（眼、口、核心…）不減。
        極高＝細分；兩面夾角 > 30° 的硬邊用直線切（保留低多邊形的稜角），曲面才補成平滑。
        另外 低 的貼圖長邊縮到 512、細節法線貼圖（*_n：布紋、皮革紋）256（臉、眼睛、睫毛、淚線不縮）：人物檔案主要是貼圖（主角手機版 4.9 MB 裡貼圖約 3 MB），
            只減面的話 低 跟 中 幾乎一樣大，第一次載入省不到；縮貼圖後每個人物約省一半。（使用者要求「預設低、一開始只下載低」→ 低 要真的小）
  街道：street.glb 和 street_m.glb 三角形數一樣（手機版只縮貼圖），所以 中＝高 的面數（例外，不是嚴格遞增）。
        低＝從 street_m 減到約 50%；極高＝原檔細分（建築幾乎全是硬邊，外觀不變、只是面多）。
  森林：程式產生（fx3d/forest2.js），不經過這支腳本；等級用 forest2 的 detail 參數（樹的段數、數量）控制。

【做法】（每個模型一個 Blender 匯入 → 處理 → 匯出暫存 → 拼回原檔）
  1. 匯入原檔（不合併頂點），先把每個角落的法線存到屬性 lod_n，再用 bmesh 依位置合併重複頂點（glTF 為了 UV／法線縫把頂點拆開，不合併的話減面會在縫上裂開）。
  2. 減面：跟 chars/src/export.py 一樣用「編輯模式選面 → mesh.decimate」只減選到的面（Blender 的 collapse 減面本身會顧 UV 縫，
     現在的手機版 _m 就是這樣減的）。可選 seams=True：UV 縫／材質邊界（seam_normals＝連硬邊）旁邊的面不減——
     實測人物的衣服、手機版網格太稀，幾乎每一面都碰到縫（腰帶 464/465 面）→ 預算全部擠到少數面上、減到 12% 變形，所以預設關。
     細分：bmesh.ops.subdivide_edges(cuts=1, grid fill)，新頂點先放在邊中點，軟邊再用 Hermite 曲線（兩端頂點法線）往外補：
           mid = (a+b)/2 + ((d·nb)nb − (d·na)na)/8，d = b−a。原頂點完全不動 → 衣服和身體的相對位置不變，不會穿模。
  3. 角落法線從 lod_n 還原（減面／細分時會跟著內插），匯出暫存 GLB（只有網格＋骨架，不含貼圖、動畫）。
  4. 拼接：用純 Python 讀原檔 GLB，把每個網格節點（依節點名稱對應）、每個 primitive（依材質名稱對應）的頂點資料換成暫存檔的，
     JOINTS_0 依骨頭名稱重新對應原檔 skin 的順序；其他（骨架節點、反綁定矩陣、動畫、材質、貼圖）原封不動 → 遊戲端程式完全不用改。
     沒對應到、整個網格包圍盒差太多（減面 >6%、細分 >25%：抓座標系錯位用，錯位會差一大截）的網格保留原樣並在記錄裡印出。
     減面時 Blender 端另外有外形保護：一個網格減完包圍盒變 >5% 就還原、比例往 1 靠再試（最多 3 次，不行就不減）。
     減完幾乎沒少（>95%，例：史萊姆 200 面、零件都太小）就不輸出這一級，遊戲自動退回上一級。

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
  make_lods 的後段：python make_lods.py finish --jobs <工作清單.json>（縮貼圖、刪沒用的級）。

【已知失敗做法】（不要再試）
  - 直接 Blender 匯入 → 匯出整個 GLB：骨頭方向（bone heuristic）、動畫取樣、材質擴充（clearcoat／sheen）、貼圖重新編碼都會變，主角臉部貼圖還可能被重壓 → 改成只拼網格。
  - 匯入時用 merge_vertices：平面著色（每面法線）的怪物一個頂點都併不起來，減面完全沒作用 → 改成匯入後自己依位置合併。
  - Catmull-Clark 細分（Subdivision Surface 修改器）：三角網格會鼓包、整體縮小，衣服和身體之間會互相穿出；低多邊形怪物稜角被磨圓 → 改成保形細分。
  - 從 chars/src/work/*_anim.blend 用更高面數重新匯出極高：主角的新臉是匯出後直接改 GLB 頂點的（face_gls_apply.py），.blend 裡沒有 → 會變回舊臉。
  - 髮片用 decimate：卡片變形、破洞（export.py 註解）→ 改成整片刪。
"""
import os, sys, json, struct, re, hashlib, subprocess, tempfile, time, math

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


HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.dirname(HERE)                      # assets/models
CHARS = os.path.join(MODELS, "chars")
STREET = os.path.join(MODELS, "street")
ROOT = os.path.dirname(os.path.dirname(MODELS))    # 專案根目錄
# 筆電重任務閘門（包住命令列 Blender：最多 2 個重任務、記憶體不夠就砍）。專案內備份，不再用別的工作階段 scratchpad 的那一份（重開機會不見）。
#   注意：docs/experiments/scratch_backup/laptop_guard.py 是「常駐監看」（無窮迴圈、不吃參數），不能拿來包指令；包指令的是 local_run.py。
LOCAL_RUN = os.path.join(ROOT, "docs", "experiments", "scratch_backup", "local_run.py")
WORKDIR = os.path.join(HERE, "work", "lod")          # 工作清單、Blender 暫存（.gitignore 排除）
BLENDER = r"C:/Users/ethan/Blender/blender-4.3.2-windows-x64/blender.exe"   # 2026-12-14 起 4.3.2（同 MCP 那一個；以前 4.2）
MONSTERS = ['icehog', 'golem', 'bat', 'knight', 'crow', 'lizard', 'mole', 'mirror', 'mimic', 'fairy', 'slime', 'boss', 'eboss', 'skeleton', 'jiangshi']   # 同 fx3d/glbmon.js 的 TYPES
CHAR_RE = re.compile(r"^\d\d-[a-z-]+$")             # 正式人物檔名（01-hero…）；01-hero_c2f 這類實驗檔不算
# V0.3.10 整合：stats／check 預設只列「遊戲真的會載、而且已經提交」的人物（fx3d/title.js 主角；fx3d/town.js CHAR_OF＋victim＝03、守衛 13）。
#   為什麼：07～22 號是別的工作階段還沒提交的檔，列進 lods.json 的話，畫質下載會去抓線上不存在的檔（404 → 整個下載失敗）。
#   之後新人物接進遊戲（town.js 有用到、檔案提交了）再加進來；要看全部人物用 --all-chars。
GAME_CHARS = ["01-hero", "03-fiancee", "04-baker", "05-flower-girl", "06-crafter", "13-guard"]
SUF = {"l": "_l", "m": "_m", "h": "", "u": "_u"}
LEVEL_NAME = {"l": "低", "m": "中", "h": "高", "u": "極高", "hk": "高（手機 KTX2）", "uk": "極高（手機 KTX2）"}


# =============================================================================================
# GLB 讀寫（純 Python；Blender 內外都能用）
# =============================================================================================
def glb_read(path):
    b = open(path, "rb").read()
    assert b[:4] == b"glTF", path
    jl = struct.unpack("<I", b[12:16])[0]
    j = json.loads(b[20:20 + jl].decode("utf-8"))
    o = 20 + jl
    binb = b""
    if o < len(b):
        bl = struct.unpack("<I", b[o:o + 4])[0]
        binb = b[o + 8:o + 8 + bl]
    return j, binb


def glb_write(path, j, binb):
    js = json.dumps(j, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    js += b" " * ((4 - len(js) % 4) % 4)
    binb += b"\0" * ((4 - len(binb) % 4) % 4)
    total = 12 + 8 + len(js) + 8 + len(binb)
    with open(path, "wb") as f:
        f.write(b"glTF" + struct.pack("<II", 2, total))
        f.write(struct.pack("<I", len(js)) + b"JSON" + js)
        f.write(struct.pack("<I", len(binb)) + b"BIN\0" + binb)


CT_SIZE = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}
CT_FMT = {5120: "b", 5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}
NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def acc_bytes(j, binb, ai):
    """回傳 accessor 的資料（緊密排列，不含 stride 空隙）。"""
    a = j["accessors"][ai]
    bv = j["bufferViews"][a["bufferView"]]
    es = CT_SIZE[a["componentType"]] * NCOMP[a["type"]]
    st = bv.get("byteStride", es)
    base = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
    if st == es:
        return binb[base:base + es * a["count"]]
    return b"".join(binb[base + i * st: base + i * st + es] for i in range(a["count"]))


def acc_values(j, binb, ai):
    a = j["accessors"][ai]
    n = a["count"] * NCOMP[a["type"]]
    return list(struct.unpack("<%d%s" % (n, CT_FMT[a["componentType"]]), acc_bytes(j, binb, ai)))


def tri_count(j):
    t = 0
    for m in j.get("meshes", []):
        for p in m["primitives"]:
            if p.get("mode", 4) != 4:
                continue
            t += (j["accessors"][p["indices"]]["count"] if "indices" in p else j["accessors"][p["attributes"]["POSITION"]]["count"]) // 3
    return t


def compact(j, bvdata):
    """拿掉沒人用的 accessor／bufferView，重排 BIN。bvdata[i] = 第 i 個 bufferView 的位元組。"""
    used_acc = set()
    for m in j.get("meshes", []):
        for p in m["primitives"]:
            used_acc |= set(p["attributes"].values())
            if "indices" in p:
                used_acc.add(p["indices"])
            for t in p.get("targets", []):
                used_acc |= set(t.values())
    for s in j.get("skins", []):
        if "inverseBindMatrices" in s:
            used_acc.add(s["inverseBindMatrices"])
    for an in j.get("animations", []):
        for sp in an["samplers"]:
            used_acc |= {sp["input"], sp["output"]}
    amap = {}
    accs = []
    for i, a in enumerate(j["accessors"]):
        if i in used_acc:
            amap[i] = len(accs); accs.append(a)
    used_bv = {a["bufferView"] for a in accs if "bufferView" in a}
    for im in j.get("images", []):
        if "bufferView" in im:
            used_bv.add(im["bufferView"])
    bmap = {}
    bvs = []
    out = bytearray()
    for i, bv in enumerate(j["bufferViews"]):
        if i not in used_bv:
            continue
        while len(out) % 8:
            out += b"\0"
        nb = dict(bv); nb["buffer"] = 0; nb["byteOffset"] = len(out); nb["byteLength"] = len(bvdata[i])
        out += bvdata[i]
        bmap[i] = len(bvs); bvs.append(nb)
    for a in accs:
        if "bufferView" in a:
            a["bufferView"] = bmap[a["bufferView"]]
    for im in j.get("images", []):
        if "bufferView" in im:
            im["bufferView"] = bmap[im["bufferView"]]
    for m in j.get("meshes", []):
        for p in m["primitives"]:
            p["attributes"] = {k: amap[v] for k, v in p["attributes"].items()}
            if "indices" in p:
                p["indices"] = amap[p["indices"]]
            if "targets" in p:
                p["targets"] = [{k: amap[v] for k, v in t.items()} for t in p["targets"]]
    for s in j.get("skins", []):
        if "inverseBindMatrices" in s:
            s["inverseBindMatrices"] = amap[s["inverseBindMatrices"]]
    for an in j.get("animations", []):
        for sp in an["samplers"]:
            sp["input"] = amap[sp["input"]]; sp["output"] = amap[sp["output"]]
    j["accessors"] = accs
    j["bufferViews"] = bvs
    j["buffers"] = [{"byteLength": len(out)}]
    return j, bytes(out)


def splice(orig_path, temp_path, out_path, log=print, tol=0.03):
    """把 temp（Blender 處理過的網格）拼進 orig：只換頂點／索引資料，其他照抄。回傳 (換掉的 primitive 數, 保留原樣的)。"""
    j, binb = glb_read(orig_path)
    t, tbin = glb_read(temp_path)
    bvdata = [binb[bv.get("byteOffset", 0): bv.get("byteOffset", 0) + bv["byteLength"]] for bv in j["bufferViews"]]
    tnode = {n.get("name"): n for n in t.get("nodes", [])}
    tmat = lambda p: t["materials"][p["material"]]["name"] if "material" in p else None
    omat = lambda p: j["materials"][p["material"]]["name"] if "material" in p else None
    # 骨頭名稱 → 原檔 skin 的 joint 索引
    def joint_map(onode, tn):
        if "skin" not in onode or "skin" not in tn:
            return None
        on = [j["nodes"][k].get("name") for k in j["skins"][onode["skin"]]["joints"]]
        tnn = [t["nodes"][k].get("name") for k in t["skins"][tn["skin"]]["joints"]]
        idx = {n: i for i, n in enumerate(on)}
        return [idx.get(n, -1) for n in tnn]
    done = {}
    nrep = nkeep = 0
    for node in j.get("nodes", []):
        if "mesh" not in node or node["mesh"] in done:
            continue
        mi = node["mesh"]; done[mi] = True
        mesh = j["meshes"][mi]
        tn = tnode.get(node.get("name"))
        if tn is None or "mesh" not in tn:
            log("  !! 找不到對應節點，保留原樣：%s" % node.get("name")); nkeep += len(mesh["primitives"]); continue
        tprims = {tmat(p): p for p in t["meshes"][tn["mesh"]]["primitives"]}
        jm = joint_map(node, tn)
        if jm is not None and -1 in jm:
            log("  !! 骨頭對不上，保留原樣：%s" % node.get("name")); nkeep += len(mesh["primitives"]); continue
        # 包圍盒檢查（整個網格；用來抓座標系錯位——錯位的話會差一大截）
        def ubox(g, prims):
            mn = [min(g["accessors"][q["attributes"]["POSITION"]]["min"][k] for q in prims) for k in range(3)]
            mx = [max(g["accessors"][q["attributes"]["POSITION"]]["max"][k] for q in prims) for k in range(3)]
            return mn, mx
        (omn, omx), (tmn, tmx) = ubox(j, mesh["primitives"]), ubox(t, t["meshes"][tn["mesh"]]["primitives"])
        ext = max(1e-6, max(omx[k] - omn[k] for k in range(3)))
        dev = max(abs(omx[k] - tmx[k]) + abs(omn[k] - tmn[k]) for k in range(3)) / ext
        if dev > tol:
            log("  !! 包圍盒差 %.1f%%，保留原樣：%s" % (dev * 100, node.get("name"))); nkeep += len(mesh["primitives"]); continue
        newp = []
        ok = True
        used_t = {}     # V0.3.12 稽核修：同材質的第二個以後的 primitive（Blender 匯入時已經跟第一個合併成同一份）→ 退化三角形，不再重複塞同一份幾何
        for p in mesh["primitives"]:
            tp = tprims.get(omat(p))
            if p.get("mode", 4) != 4 or tp is None or "indices" not in tp or any(k not in tp["attributes"] for k in p["attributes"]) or p.get("targets"):
                ok = False; break
            if omat(p) in used_t:
                first = used_t[omat(p)]
                data = struct.pack("<3H", 0, 0, 0) + b"\0\0"
                bvdata.append(data); j["bufferViews"].append({"buffer": 0, "byteLength": 6, "target": 34963})
                j["accessors"].append({"bufferView": len(j["bufferViews"]) - 1, "componentType": 5123, "count": 3, "type": "SCALAR", "min": [0], "max": [0]})
                newp.append({"attributes": dict(first["attributes"]), "indices": len(j["accessors"]) - 1})
                continue
            np_ = {"attributes": {}}
            for k in list(p["attributes"].keys()):
                tai = tp["attributes"][k]
                ta = dict(t["accessors"][tai])
                data = acc_bytes(t, tbin, tai)
                if k.startswith("JOINTS_") and jm is not None:
                    vals = acc_values(t, tbin, tai)
                    vals = [jm[v] for v in vals]
                    ct = 5121 if max(vals) < 256 else 5123
                    data = struct.pack("<%d%s" % (len(vals), CT_FMT[ct]), *vals); ta["componentType"] = ct
                ta.pop("byteOffset", None); ta.pop("sparse", None)
                bvdata.append(data); j["bufferViews"].append({"buffer": 0, "byteLength": len(data), "target": 34962})
                ta["bufferView"] = len(j["bufferViews"]) - 1
                j["accessors"].append(ta); np_["attributes"][k] = len(j["accessors"]) - 1
            ia = dict(t["accessors"][tp["indices"]]); data = acc_bytes(t, tbin, tp["indices"])
            ia.pop("byteOffset", None)
            bvdata.append(data); j["bufferViews"].append({"buffer": 0, "byteLength": len(data), "target": 34963})
            ia["bufferView"] = len(j["bufferViews"]) - 1
            j["accessors"].append(ia); np_["indices"] = len(j["accessors"]) - 1
            newp.append(np_); used_t[omat(p)] = np_
        if not ok:
            log("  !! primitive 對不上，保留原樣：%s" % node.get("name")); nkeep += len(mesh["primitives"]); continue
        for p, np_ in zip(mesh["primitives"], newp):
            p["attributes"] = np_["attributes"]; p["indices"] = np_["indices"]
            nrep += 1
    j, out = compact(j, bvdata)
    glb_write(out_path, j, out)
    return nrep, nkeep


def shrink_textures(path, max_px, keep_re=r"face|eye|lash|tear"):
    """低畫質用：貼圖長邊縮到 max_px 以下（臉、眼睛、睫毛、淚線不縮），格式照舊（JPEG 品質 85、PNG 壓縮）；縮完比較大就不換。
       需要 Pillow（一般 Python，不是 Blender 內建的）。回傳 (縮了幾張, 省下位元組)。"""
    from PIL import Image
    import io
    j, binb = glb_read(path)
    bvdata = [binb[bv.get("byteOffset", 0): bv.get("byteOffset", 0) + bv["byteLength"]] for bv in j["bufferViews"]]
    n = saved = 0
    for im in j.get("images", []):
        if "bufferView" not in im or re.search(keep_re, im.get("name", ""), re.I):
            continue
        raw = bvdata[im["bufferView"]]
        try:
            img = Image.open(io.BytesIO(raw)); img.load()
        except Exception:
            continue
        w, h = img.size
        cap = max_px // 2 if re.search(r"_n$", im.get("name", "")) else max_px   # 細節法線貼圖（布紋、皮革紋，會重複鋪）再小一半：看不出來，檔案卻最大
        if max(w, h) <= cap:
            continue
        k = cap / max(w, h)
        img2 = img.resize((max(1, int(w * k)), max(1, int(h * k))), Image.LANCZOS)
        out = io.BytesIO()
        if im.get("mimeType") == "image/jpeg":
            img2.convert("RGB").save(out, "JPEG", quality=85, optimize=True)
        else:
            img2.save(out, "PNG", optimize=True)
        nb = out.getvalue()
        if len(nb) < len(raw):
            saved += len(raw) - len(nb); n += 1
            bvdata[im["bufferView"]] = nb
    if n:
        j, out = compact(j, bvdata)
        glb_write(path, j, out)
    return n, saved


# =============================================================================================
# Blender 端（blender -b --factory-startup --python make_lods.py -- blender <jobs.json>）
# =============================================================================================
def bl_main(jobs_path, mcp=False):
    import bpy, bmesh
    from mathutils import Vector
    jobs = json.load(open(jobs_path, encoding="utf-8"))

    def reset():
        if mcp: mcp_clean_scene()
        else: bpy.ops.wm.read_factory_settings(use_empty=True)

    def meshes_unique():
        seen = set(); out = []
        for o in bpy.data.objects:
            if o.type == "MESH" and o.data.name not in seen:
                seen.add(o.data.name); out.append(o)
        return out

    def ntris(me):
        return sum(len(p.vertices) - 2 for p in me.polygons)

    def prep(o):
        """存角落法線 → 依位置合併重複頂點。"""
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
        """角落法線從 lod_n 還原；拿掉暫存屬性。"""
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

    def seam_faces(o, check_normals):
        """UV 縫、材質邊界、（可選）法線不連續的邊 → 旁邊的面不減（回傳面索引集合）。"""
        me = o.data
        bm = bmesh.new(); bm.from_mesh(me)
        bm.verts.index_update(); bm.faces.index_update()
        uvl = bm.loops.layers.uv.active
        nl = bm.loops.layers.float_vector.get("lod_n")
        bad = set()
        for e in bm.edges:
            lf = e.link_faces
            if len(lf) != 2:
                continue
            f1, f2 = lf
            hit = f1.material_index != f2.material_index
            if not hit:
                for v in e.verts:
                    l1 = next(l for l in f1.loops if l.vert.index == v.index); l2 = next(l for l in f2.loops if l.vert.index == v.index)
                    if uvl is not None and (l1[uvl].uv - l2[uvl].uv).length > 1e-4:
                        hit = True; break
                    if check_normals and nl is not None and Vector(l1[nl]).normalized().dot(Vector(l2[nl]).normalized()) < 0.97:
                        hit = True; break
            if hit:
                for v in e.verts:
                    for f in v.link_faces:
                        bad.add(f.index)
        bm.free()
        return bad

    def decimate_sel(o, faces, ratio):
        """只減選到的面（同 chars/src/export.py 的 decimate_sel）。"""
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

    def drop_hair_islands(o, keep):
        """髮片：整片刪（每 1/(1-keep) 片刪 1 片），不做 decimate。"""
        me = o.data
        ci = {i for i, m in enumerate(me.materials) if m and "hair_cards" in m.name}
        if not ci:
            return 0
        bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table(); bm.faces.index_update()
        seen = set(); islands = []
        for f in bm.faces:
            if f.index in seen or f.material_index not in ci:   # （faces.index 在 from_mesh 後是正確的）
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
        kill = []; acc = 0.0; nk = 0
        for isl in islands:
            acc += 1 - keep
            if acc >= 1.0:
                acc -= 1.0; kill.extend(isl); nk += 1
        bmesh.ops.delete(bm, geom=kill, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(me); bm.free()
        print("  髮片", len(islands), "→", len(islands) - nk)
        return nk

    def head_weight_faces(o, thr=0.5):
        vg = o.vertex_groups.get("head")
        if vg is None:
            return set()
        gi = vg.index
        hv = set()
        for v in o.data.vertices:
            for g in v.groups:
                if g.group == gi and g.weight > thr:
                    hv.add(v.index)
        return {p.index for p in o.data.polygons if all(vi in hv for vi in p.vertices)}

    def do_decimate(job):
        """減面。面分三類：
             保護（不減）：太小的網格、protect 名稱（眼睛、睫毛、淚線…）、髮片、UV 縫／材質邊界（／硬邊）旁邊的面
             臉部（少減）：face 材質（M_face）或頭骨權重 > 0.5 的面，比例至少 face_min
             其他：照預算算出的比例"""
        prof = job["profile"]
        objs = meshes_unique()
        for o in objs:
            prep(o)
        if prof == "char" and job.get("hair_keep", 1) < 1:
            for o in objs:
                drop_hair_islands(o, job["hair_keep"])
        total = sum(ntris(o.data) for o in objs)
        target = job["target"]
        prot_re = re.compile(job.get("protect", r"$^"), re.I)
        face_re = re.compile(job.get("face", r"$^"), re.I)
        face_min = job.get("face_min", 0.5)
        mint = job.get("min_tris", 16)
        chk_n = job.get("seam_normals", False)
        def classify(o):
            me = o.data
            pm = {i for i, m in enumerate(me.materials) if m and (prot_re.search(m.name) or "hair_cards" in m.name)}
            fm = {i for i, m in enumerate(me.materials) if m and face_re.search(m.name)}
            bad = seam_faces(o, chk_n) if job.get("seams") else set()
            head = head_weight_faces(o) if prof == "char" else set()
            prot, face, rest = set(), set(), set()
            for p in me.polygons:
                if p.material_index in pm or p.index in bad:
                    prot.add(p.index)
                elif p.material_index in fm or p.index in head:
                    face.add(p.index)
                else:
                    rest.add(p.index)
            return prot, face, rest
        tri = lambda me, fs: sum(len(me.polygons[i].vertices) - 2 for i in fs)
        plan = []
        P = F = S = SEAM = 0
        for o in objs:
            me = o.data
            t = ntris(me)
            if t < mint or prot_re.search(o.name) or prot_re.search(me.name):
                P += t; continue
            prot, face, rest = classify(o)
            P += tri(me, prot); F += tri(me, face); S += tri(me, rest)
            if job.get("verbose"):
                print("    %-22s 不減 %5d（縫 %5d）臉 %5d 其他 %5d" % (o.name, tri(me, prot), tri(me, seam_faces(o, chk_n)), tri(me, face), tri(me, rest)))
            plan.append(o)
        r = (target - P) / max(1, S + F)
        rf = r
        if F and r < face_min:
            rf = face_min
            r = (target - P - F * rf) / max(1, S)
        r = min(1.0, max(0.12, r)); rf = min(1.0, max(0.12, rf))
        print("  減面：總 %d → 目標 %d；不減 %d、臉部 %d（比例 %.2f）、其他 %d（比例 %.2f）" % (total, target, P, F, rf, S, r))
        tol = job.get("bbox_tol", 0.05)
        def bbox(me):
            if not me.vertices:
                return None
            xs = [v.co for v in me.vertices]
            return [min(c[k] for c in xs) for k in range(3)] + [max(c[k] for c in xs) for k in range(3)]
        def drift(b0, b1):
            ext = max(1e-6, max(b0[k + 3] - b0[k] for k in range(3)))
            return max(abs(b0[k] - b1[k]) + abs(b0[k + 3] - b1[k + 3]) for k in range(3)) / ext
        for o in plan:
            # 外形保護：減完包圍盒變超過 tol → 還原、比例往 1 靠一半再試（最多 3 次；都不行就這個網格不減）
            keep = o.data.copy(); b0 = bbox(o.data); rr, rrf = r, rf
            for attempt in range(4):
                decimate_sel(o, classify(o)[2], rr)
                decimate_sel(o, classify(o)[1], rrf)        # 減過一次面索引會變 → 重新分類
                d = drift(b0, bbox(o.data)) if b0 else 0
                if d <= tol:
                    break
                old = o.data; o.data = keep.copy(); bpy.data.meshes.remove(old)
                if attempt == 3:
                    print("    %s 減面會變形（包圍盒 %.1f%%），不減" % (o.name, d * 100)); break
                rr, rrf = (rr + 1) / 2, (rrf + 1) / 2
                print("    %s 包圍盒變 %.1f%% → 比例改 %.2f 再試" % (o.name, d * 100, rr))
            bpy.data.meshes.remove(keep)
        for o in objs:
            finish(o)

    def do_subdiv(job):
        prof = job["profile"]
        hard_deg = job.get("hard_deg", 30)
        cos_hard = math.cos(math.radians(hard_deg))
        objs = meshes_unique()
        for o in objs:
            prep(o)
            me = o.data
            skip_mat = {i for i, m in enumerate(me.materials) if m and "hair_cards" in m.name}
            bm = bmesh.new(); bm.from_mesh(me)
            bm.verts.ensure_lookup_table(); bm.normal_update()
            nl = bm.loops.layers.float_vector.get("lod_n")
            # 頂點平滑法線（面積加權）
            # 注意：bmesh 的 Python 物件每次取都是新包裝，不能用 set／is 比對 → 一律用頂點索引、座標
            bm.verts.index_update()
            vn = []
            for v in bm.verts:   # 頂點平滑法線（面積加權）
                s = Vector((0, 0, 0))
                for f in v.link_faces:
                    s += f.normal * f.calc_area()
                vn.append(s.normalized() if s.length > 1e-12 else Vector((0, 0, 1)))
            edges = [e for e in bm.edges if e.link_faces and not all(f.material_index in skip_mat for f in e.link_faces)]
            mids = {}
            for e in edges:
                a, b = e.verts
                lf = e.link_faces
                hard = len(lf) != 2 or lf[0].normal.dot(lf[1].normal) < cos_hard or lf[0].material_index != lf[1].material_index
                if not hard and nl is not None:   # 原本就是硬邊（法線不連續）也直線切
                    for v in (a, b):
                        l1 = next(l for l in lf[0].loops if l.vert.index == v.index); l2 = next(l for l in lf[1].loops if l.vert.index == v.index)
                        if Vector(l1[nl]).normalized().dot(Vector(l2[nl]).normalized()) < 0.97:
                            hard = True; break
                pa, pb = a.co.copy(), b.co.copy()
                m = (pa + pb) * 0.5
                if not hard:
                    d = pb - pa; na, nb = vn[a.index], vn[b.index]
                    m = m + (nb * d.dot(nb) - na * d.dot(na)) / 8.0
                mids[(min(a.index, b.index), max(a.index, b.index))] = ((pa + pb) * 0.5, m)
            key = lambda co: (round(co.x, 6), round(co.y, 6), round(co.z, 6))
            oldpos = {key(v.co): v.index for v in bm.verts}
            bmesh.ops.subdivide_edges(bm, edges=edges, cuts=1, use_grid_fill=True, smooth=0.0)
            moved = 0
            todo = []
            for v in bm.verts:
                if key(v.co) in oldpos:
                    continue
                nb_old = [oldpos[key(e.other_vert(v).co)] for e in v.link_edges if key(e.other_vert(v).co) in oldpos]
                hit = None
                for i in range(len(nb_old)):
                    for k in range(i + 1, len(nb_old)):
                        mk = (min(nb_old[i], nb_old[k]), max(nb_old[i], nb_old[k]))
                        if mk in mids and (mids[mk][0] - v.co).length < 1e-5:
                            hit = mids[mk][1]; break
                    if hit is not None:
                        break
                if hit is not None:
                    todo.append((v, hit))
            for v, m in todo:   # 全部找完才移動（不然後面的新頂點用座標找舊鄰居會受影響——其實只看舊頂點，保險起見）
                if (v.co - m).length > 1e-9:
                    moved += 1
                v.co = m
            bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
            bm.to_mesh(me); bm.free()
            print("  細分", o.name, "新頂點補曲面", moved)
        for o in objs:
            finish(o)

    def export_tmp(path):
        kw = dict(filepath=path, export_format="GLB", use_selection=False, export_yup=True, export_apply=False,
                  export_texcoords=True, export_normals=True, export_tangents=False, export_materials="EXPORT",
                  export_skins=True, export_all_influences=False, export_animations=False, export_morph=False,
                  export_lights=False, export_cameras=False, export_extras=False, export_def_bones=False)
        for extra in ({"export_image_format": "NONE", "export_vertex_color": "ACTIVE"}, {"export_image_format": "NONE", "export_colors": True},
                      {"export_image_format": "AUTO", "export_colors": True}, {}):
            try:
                bpy.ops.export_scene.gltf(**kw, **extra); return
            except TypeError as e:
                print("  匯出參數不支援，換一組", e)
        raise RuntimeError("匯出失敗")

    for job in jobs:
        t0 = time.time()
        print("=== %s → %s（%s）" % (os.path.basename(job["src"]), os.path.basename(job["out"]), job["op"]), flush=True)
        try:
            reset()
            bpy.ops.import_scene.gltf(filepath=job["src"], merge_vertices=False, import_shading="NORMALS")
            if job["op"] == "dec":
                do_decimate(job)
            elif job["op"] == "sub":
                do_subdiv(job)
            else:   # "none"：只合併頂點＋匯出（除錯：檢查來回轉換本身有沒有誤差）
                for o in meshes_unique():
                    prep(o); finish(o)
            tmp = job["out"] + ".tmp.glb"
            export_tmp(tmp)
            nrep, nkeep = splice(job["src"], tmp, job["out"], tol=0.06 if job["op"] == "dec" else 0.25)   # 細分會把曲面往外補一點，包圍盒容許大一些
            if not job.get("keep_tmp"):
                os.remove(tmp)
            jj, _ = glb_read(job["out"]); j0, _ = glb_read(job["src"])
            if job["op"] == "dec" and tri_count(jj) > 0.95 * tri_count(j0):
                os.remove(job["out"])   # 幾乎沒減到（模型太小、零件都受保護）→ 不留這一級，遊戲自動退回上一級
                print("  做不出這一級（只減到 %d / %d），不輸出" % (tri_count(jj), tri_count(j0)), flush=True); continue
            print("  完成：三角形 %d → %d，換 %d 個 primitive、保留 %d；%.1f 秒" % (tri_count(j0), tri_count(jj), nrep, nkeep, time.time() - t0), flush=True)
        except Exception as e:
            import traceback; traceback.print_exc()
            print("  !! 失敗：", e, flush=True)
    if mcp:
        mcp_clean_scene(); print("MCP 工作完成，場景已清空", flush=True)


# =============================================================================================
# 批次（一般 Python）
# =============================================================================================
def model_list(chars_src=None, street_src=None):
    """回傳 [(key, 原檔路徑, 手機版路徑或 None, 類別)]；key 是相對 assets/models 的路徑（不含副檔名），lods.json 也用它。"""
    out = []
    srcd = chars_src or CHARS
    ids = sorted({f[:-4] for f in os.listdir(srcd) if f.endswith(".glb") and CHAR_RE.match(f[:-4])})
    for i in ids:
        m = os.path.join(srcd, i + "_m.glb")
        out.append(("chars/" + i, os.path.join(srcd, i + ".glb"), m if os.path.exists(m) else None, "char"))
    for t in MONSTERS:
        p = os.path.join(MODELS, t + ".glb")
        if os.path.exists(p):
            out.append((t, p, None, "monster"))
    sd = street_src or STREET
    out.append(("street/street", os.path.join(sd, "street.glb"), os.path.join(sd, "street_m.glb"), "street"))
    return out


def jobs_for(key, src, src_m, cat, levels, force):
    jobs = []
    tris_h = tri_count(glb_read(src)[0])
    outp = lambda lv: os.path.join(MODELS, key + SUF[lv] + ".glb")
    if cat == "char":
        base = dict(profile="char", protect=r"eye|lash|tear|occ|brow|teeth|tongue|iris|low-poly", face=r"face", face_min=0.5, min_tris=60)
        if "l" in levels:
            s = src_m or src
            jobs.append(dict(base, op="dec", src=s, out=outp("l"), target=int(tri_count(glb_read(s)[0]) * 0.5), hair_keep=0.5, texcap=512))
        if "u" in levels:
            jobs.append(dict(base, op="sub", src=src, out=outp("u"), hard_deg=35))
    elif cat == "monster":
        base = dict(profile="monster", protect=r"^(eye|iris|glint|mouth|brow|core|orb|runering|inner)", min_tris=12)
        if "m" in levels:
            jobs.append(dict(base, op="dec", src=src, out=outp("m"), target=int(tris_h * 0.75)))
        if "l" in levels:
            jobs.append(dict(base, op="dec", src=src, out=outp("l"), target=int(tris_h * 0.5)))
        if "u" in levels:
            jobs.append(dict(base, op="sub", src=src, out=outp("u"), hard_deg=30))
    else:
        base = dict(profile="street", protect=r"$^", min_tris=24, seam_normals=True)
        if "l" in levels:
            s = src_m or src
            jobs.append(dict(base, op="dec", src=s, out=outp("l"), target=int(tri_count(glb_read(s)[0]) * 0.5)))
        if "u" in levels:
            jobs.append(dict(base, op="sub", src=src, out=outp("u"), hard_deg=30))
    return [jb for jb in jobs if force or not os.path.exists(jb["out"])]


def cmd_build(args):
    only = set(args.only.split(",")) if args.only else None
    levels = set(args.levels.split(","))
    jobs = []
    for key, src, src_m, cat in model_list(args.chars_src, args.street_src):
        if only and key not in only and key.split("/")[-1] not in only:
            continue
        jobs += [dict(jb, verbose=args.verbose) for jb in jobs_for(key, src, src_m, cat, levels, args.force)]
    if not jobs:
        print("沒有要做的（已經有的不重做；要重做加 --force）"); return
    print("共 %d 個工作" % len(jobs))
    os.makedirs(WORKDIR, exist_ok=True); wd = tempfile.mkdtemp(prefix="lod_", dir=WORKDIR)
    B = args.batch
    if args.mcp:      # 只寫清單、印 MCP 程式碼；Blender 做完再跑 finish
        jp = os.path.join(wd, "jobs_mcp.json"); json.dump(jobs, open(jp, "w", encoding="utf-8"), ensure_ascii=False)
        me = os.path.abspath(__file__).replace("\\", "/")
        print("共 %d 個工作。在 Blender MCP 執行：" % len(jobs))
        print("import sys; sys.argv = ['blender', '--', 'blender', r'%s', 'mcp']" % jp.replace("\\", "/"))
        print("exec(open(r'%s', encoding='utf-8').read(), {'__name__': '__main__', '__file__': r'%s'})" % (me, me))
        print("做完再跑：python -X utf8 assets/models/src_lod/make_lods.py finish --jobs \"%s\"" % jp.replace("\\", "/"))
        return
    for bi in range(0, len(jobs), B):
        jp = os.path.join(wd, "jobs_%03d.json" % bi)
        json.dump(jobs[bi:bi + B], open(jp, "w", encoding="utf-8"), ensure_ascii=False)
        cmd = [BLENDER, "-b", "--factory-startup", "--python", os.path.abspath(__file__), "--", "blender", jp]
        if os.path.exists(LOCAL_RUN) and not args.no_guard:
            cmd = [sys.executable, LOCAL_RUN] + cmd        # 筆電防閃退閘門（記憶體／CPU／執行緒限制）
        print("批次 %d/%d：" % (bi // B + 1, (len(jobs) + B - 1) // B), " ".join(cmd), flush=True)
        rc = subprocess.run(cmd).returncode
        if rc:
            print("!! Blender 回傳", rc)
    finish_jobs(jobs)


def finish_jobs(jobs):
    """Blender 之後的後段（命令列 build 自動做；MCP 模式另外跑 finish）：減面級縮貼圖、刪沒用的級。"""
    for jb in jobs:
        if jb.get("texcap") and os.path.exists(jb["out"]):
            n, sv = shrink_textures(jb["out"], jb["texcap"])
            print("縮貼圖 %s：%d 張、省 %.2f MB" % (os.path.basename(jb["out"]), n, sv / 1e6))
    drop_useless()


def drop_useless():
    """新做的減面檔如果沒比上一級少 5% 以上（例：史萊姆 200 面、殭屍低＝中），刪掉 → 遊戲自動退回上一級。原本就有的 _m（人物、街道手機版）不動。"""
    for key, src, src_m, cat in model_list():
        for lv, up in (("l", "mh"), ("m", "h")):
            if lv == "m" and cat != "monster":
                continue
            p = os.path.join(MODELS, key + SUF[lv] + ".glb")
            if not os.path.exists(p):
                continue
            for u in up:
                q = os.path.join(MODELS, key + SUF[u] + ".glb")
                if os.path.exists(q):
                    a, b = tri_count(glb_read(p)[0]), tri_count(glb_read(q)[0])
                    if a > 0.95 * b:
                        os.remove(p); print("刪掉 %s（%d 面，沒比%s %d 面少多少）" % (os.path.basename(p), a, LEVEL_NAME[u], b))
                    break


def level_files(all_chars=False):
    """每個模型每一級實際存在的檔案（人物只算本專案 chars/ 裡的；預設只算 GAME_CHARS，all_chars=True 全部）。"""
    res = []
    for key, src, src_m, cat in model_list():
        if cat == "char" and not all_chars and key.split("/")[-1] not in GAME_CHARS:
            continue
        row = {}
        for lv in "lmhu":
            p = os.path.join(MODELS, key + SUF[lv] + ".glb")
            # 人物的 低／中 優先用動漫版（make_toon_lod.py 產生的 <id>_toon_l／_toon_m，2026-12-14 使用者：低、中＝動漫臉、高、極高＝寫實）
            if cat == "char" and lv in "lm":
                pt = os.path.join(MODELS, key + "_toon_" + lv + ".glb")
                if os.path.exists(pt):
                    p = pt
            # 場景、道具、怪物的 低／中 優先用動漫風格 C（make_anime_c.py 產生的 <key>_ac_l／_ac_m，2026-12-14 使用者：低、中＝動漫場景）
            if cat != "char" and lv in "lm":
                pa = os.path.join(MODELS, key + "_ac_" + lv + ".glb")
                if os.path.exists(pa):
                    p = pa
            if os.path.exists(p):
                row[lv] = p
        # 2026-12-15 手機用的 KTX2 壓縮貼圖版（tools/ktx2/make_ktx2.mjs 產生）：高＝<key>_k、極高＝<key>_uk；lod.js 只在手機選它（電腦照舊用 h／u）
        #   lods.json 的鍵用 hk／uk（兩個字母，不影響上面 lmhu 的表格和總大小）
        for lv, suf in (("hk", "_k"), ("uk", "_uk")):
            pk = os.path.join(MODELS, key + suf + ".glb")
            if os.path.exists(pk):
                row[lv] = pk
        res.append((key, cat, row))
    # V0.3.17 手部模型（assets/models/hand/，src/build_hand.py 產生，不經過這裡減面）：低／中＝動漫平塗 hand_anime、高／極高＝寫實 hand_real；
    #   遊戲 vrhLoad 用 getGlb('hand/hand') 載 → 選畫質下載會一起存、離線可用；App 版（app/build.mjs）也照 l／m 內建動漫版
    hd = os.path.join(MODELS, "hand")
    if os.path.exists(os.path.join(hd, "hand_real.glb")) and os.path.exists(os.path.join(hd, "hand_anime.glb")):
        res.append(("hand/hand", "hand", {lv: os.path.join(hd, "hand_anime.glb" if lv in "lm" else "hand_real.glb") for lv in "lmhu"}))
    # 2026-12-20 殭屍模式的新殭屍（src_monsters/rune_zombie_build.py 直接做四級，不經過這裡減面）：lazy＝切畫質時不整批下載，進殭屍模式才抓（fx3d/lod.js need() 跳過）
    zd = os.path.join(MODELS, "zombie")
    for zk in ("rune_zombie", "zombie_office", "zombie_guard"):   # 2026-12-21 三種混合：腐爛上班族、盔甲亡靈衛兵（同一支 build，KIND＝檔名）
        zr = {lv: os.path.join(zd, zk + SUF[lv] + ".glb") for lv in "lmhu"}
        if all(os.path.exists(p) for p in zr.values()):
            res.append(("zombie/" + zk, "lazy", zr))
    # 2026-12-20 Boss 模式「魔紋石巨人」（src_monsters/export_rune_golem.py 直接產生四級，不經過這裡減面）：lazy＝選畫質時不預先下載（只有進 Boss 模式才抓）
    if all(os.path.exists(os.path.join(MODELS, f)) for f in ("rune_golem_l.glb", "rune_golem_m.glb", "rune_golem.glb", "rune_golem_u.glb")):
        res.append(("rune_golem", "lazy", {"l": os.path.join(MODELS, "rune_golem_l.glb"), "m": os.path.join(MODELS, "rune_golem_m.glb"), "h": os.path.join(MODELS, "rune_golem.glb"), "u": os.path.join(MODELS, "rune_golem_u.glb")}))
    return res


def cmd_stats(args):
    man = {"note": "make_lods.py stats 產生；遊戲 fx3d/lod.js 讀。每個模型每一級：[檔名（相對 assets/models）, 位元組, 內容雜湊前 10 碼]", "models": {}}
    lines = ["# 模型畫質等級（make_lods.py stats 產生）", "",
             "低＝_l、中＝_m、高＝原檔、極高＝_u；人物的低／中＝動漫版 _toon_l／_toon_m（make_toon_lod.py，有的話優先）；場景／道具／怪物的低／中＝動漫風格 C _ac_l／_ac_m（make_anime_c.py，有的話優先）。「—」＝沒有這一級（遊戲會退回：低→中→高、中→高、極高→高）。", "",
             "| 模型 | 低 三角形 | 中 三角形 | 高 三角形 | 極高 三角形 | 低 MB | 中 MB | 高 MB | 極高 MB |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    tot = {lv: 0 for lv in "lmhu"}
    eff = {lv: 0 for lv in "lmhu"}   # 實際下載（含退回的檔）
    order = {"l": "lmh", "m": "mh", "h": "h", "u": "uh"}
    for key, cat, row in level_files(getattr(args, "all_chars", False)):
        ent = {}
        tr, sz = {}, {}
        for lv, p in row.items():
            b = open(p, "rb").read()
            ent[lv] = [os.path.relpath(p, MODELS).replace("\\", "/"), len(b), hashlib.sha1(b).hexdigest()[:10]]
            tr[lv] = tri_count(glb_read(p)[0]); sz[lv] = len(b)
            if cat != "lazy": tot[lv] = tot.get(lv, 0) + len(b)
        if cat == "lazy": ent["lazy"] = 1
        for lv in ("lmhu" if cat != "lazy" else ""):
            for f in order[lv]:
                if f in sz:
                    eff[lv] += sz[f]; break
        man["models"][key] = ent
        cell = lambda d, lv, f: (f(d[lv]) if lv in d else "—")
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (key, *[cell(tr, lv, lambda v: "{:,}".format(v)) for lv in "lmhu"],
                                                                        *[cell(sz, lv, lambda v: "%.2f" % (v / 1e6)) for lv in "lmhu"]))
    lines += ["", "## 每一級實際要下載的總大小（含退回的檔）", "", "| 等級 | MB |", "|---|---:|"]
    for lv in "lmhu":
        lines.append("| %s | %.1f |" % (LEVEL_NAME[lv], eff[lv] / 1e6))
    lines += ["", "森林是程式產生的（fx3d/forest2.js），等級用 detail 參數控制，不在這張表裡。", ""]
    open(os.path.join(HERE, "LODS.md"), "w", encoding="utf-8").write("\n".join(lines))
    json.dump(man, open(os.path.join(MODELS, "lods.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print("\n".join(lines))


def cmd_check(args):
    bad = 0
    for key, cat, row in level_files(getattr(args, "all_chars", False)):
        if "h" not in row:
            continue
        j0, _ = glb_read(row["h"])
        ref = (len(j0.get("skins", [])), sum(len(s["joints"]) for s in j0.get("skins", [])), len(j0.get("animations", [])), len(j0.get("materials", [])), len(j0.get("images", [])))
        tris = {}
        for lv, p in row.items():
            j, binb = glb_read(p)
            got = (len(j.get("skins", [])), sum(len(s["joints"]) for s in j.get("skins", [])), len(j.get("animations", [])), len(j.get("materials", [])), len(j.get("images", [])))
            tris[lv] = tri_count(j)
            # 動漫版本來就只有 1 個材質、1 張貼圖：只比骨架、動畫；
            # 街道 低（street_l.glb，build_street.py 的低畫質純色版，V0.3.10）刻意不帶貼圖：只比骨架、動畫、材質數
            n = 3 if ("_toon_" in os.path.basename(p) or "_ac_" in os.path.basename(p)) else (4 if (cat == "street" and lv == "l") else 5)
            if got[:n] != ref[:n]:
                print("!! %s %s 骨架/動畫/材質/貼圖數不同：%s vs 原檔 %s" % (key, LEVEL_NAME[lv], got, ref)); bad += 1
            # 權重：每個頂點的權重總和要接近 1（細分、減面內插沒壞）
            for m in j.get("meshes", []):
                for pr in m["primitives"]:
                    if "WEIGHTS_0" in pr["attributes"]:
                        a = j["accessors"][pr["attributes"]["WEIGHTS_0"]]
                        if a["componentType"] != 5126:
                            continue
                        w = acc_values(j, binb, pr["attributes"]["WEIGHTS_0"])
                        zero = sum(1 for i in range(0, len(w), 4) if sum(w[i:i + 4]) < 0.5)
                        if zero:
                            print("!! %s %s %s 有 %d 個頂點沒有骨頭權重" % (key, LEVEL_NAME[lv], m.get("name"), zero)); bad += 1
        # 動漫風格 C（_ac_）的低／中加了窗戶、紋路切格、硬邊陰影細分，三角形可能比寫實的高還多（但 draw call 少 3～4 倍、每格更快）→ 不跟高比，只比低 ≤ 中
        hu_bad = False
        if any("_ac_" in os.path.basename(row[lv]) for lv in "lm" if lv in row):
            # V0.3.12 稽核：以前這裡把 高／極高 整個丟掉不比 → 極高 沒比高多也不會報；改成 低≤中、高<極高 分開比
            if "h" in tris and "u" in tris and not tris["h"] < tris["u"]:
                print("!! %s 極高 %d 沒有比高 %d 多" % (key, tris["u"], tris["h"])); hu_bad = True
            tris = {lv: v for lv, v in tris.items() if lv in "lm"}
        # V0.3.12 稽核：同一個網格裡、同材質、POSITION 和索引完全一樣的 primitive（舊 splice bug：幾何重複 N 次、整片共面閃爍）
        for lv, p in row.items():
            j, binb = glb_read(p)
            for m in j.get("meshes", []):
                seen = set()
                for pr in m["primitives"]:
                    if "indices" not in pr or j["accessors"][pr["indices"]]["count"] <= 3:
                        continue
                    k = (pr.get("material"), hashlib.sha1(acc_bytes(j, binb, pr["attributes"]["POSITION"])).hexdigest(), hashlib.sha1(acc_bytes(j, binb, pr["indices"])).hexdigest())
                    if k in seen:
                        print("!! %s %s %s 有重複的 primitive（同材質、同幾何）" % (key, LEVEL_NAME[lv], m.get("name"))); bad += 1
                    seen.add(k)
        bad += hu_bad
        seq = [tris[lv] for lv in "lmhu" if lv in tris]
        mono = all(a < b for a, b in zip(seq, seq[1:]))
        mono_soft = all(a <= b for a, b in zip(seq, seq[1:]))
        print("%-22s %s %s" % (key, " / ".join("%s %s" % (LEVEL_NAME[lv], "{:,}".format(tris[lv])) for lv in "lmhu" if lv in tris),
                               "OK" if mono else ("（中＝高，允許）" if mono_soft else "!! 不是遞增")))
        if not mono_soft:
            bad += 1
    print("檢查完成，問題 %d 個" % bad)


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    if argv and argv[0] == "blender":
        bl_main(argv[1], mcp=len(argv) > 2 and argv[2] == "mcp")
    else:
        import argparse
        ap = argparse.ArgumentParser(description="《符文劍》模型畫質等級工具")
        sp = ap.add_subparsers(dest="cmd", required=True)
        b = sp.add_parser("build"); b.add_argument("--only"); b.add_argument("--levels", default="l,m,u"); b.add_argument("--force", action="store_true")
        b.add_argument("--chars-src"); b.add_argument("--street-src"); b.add_argument("--batch", type=int, default=6); b.add_argument("--no-guard", action="store_true"); b.add_argument("--verbose", action="store_true")
        b.add_argument("--mcp", action="store_true", help="不開 Blender：寫工作清單＋印出 Blender MCP 要執行的程式碼（2026-12-14 起規定用 MCP）")
        fz = sp.add_parser("finish"); fz.add_argument("--jobs", required=True)
        for n in ("stats", "check"):
            sp.add_parser(n).add_argument("--all-chars", action="store_true", help="人物全部列（預設只列 GAME_CHARS＝遊戲有用、已提交的）")
        sp.add_parser("drop")
        a = ap.parse_args(argv)
        {"build": cmd_build, "stats": cmd_stats, "check": cmd_check, "drop": lambda a: drop_useless(),
         "finish": lambda a: finish_jobs(json.load(open(a.jobs, encoding="utf-8")))}[a.cmd](a)
