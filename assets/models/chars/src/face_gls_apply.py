# -*- coding: utf-8 -*-
"""
face_gls_apply.py — 把「臉形結果」（例如 cube-fusion 的 GLS 相關誤差融合）直接換進人物 GLB（工具化）
=====================================================================================================
2026-12-13，Claude。純 numpy／scipy（＋matplotlib 畫差異圖），不需要 Blender；只讀輸入檔，輸出都是新檔。

做什麼
  輸入：臉形結果 npz（V＝人物「頭頸網格」每個頂點的新位置，模型座標 mm；頂點順序＝本工具從 GLB 身體網格取頭頸的順序，
        也就是 face_more_gt.hero_head_mesh() 的順序：身體網格所有 primitive 串起來、瞳孔下 260 mm（z > --zcut）以上的三角形用到的頂點，依原索引排序）
        ＋人物 GLB（桌機版，選用手機版 _m）。
  步驟：
    1. 對頂點：npz 頂點數要等於 GLB 頭頸頂點數；印出「沒動的頂點」比例（確認是同一個底）。
    2. 焊接：GLB 在 UV 接縫把頂點拆開（同位置多個頂點），臉形結果每個拆開的頂點各算各的 → 先依位置平均位移，避免接縫裂開。
    3. 翻面檢查：焊接後三角形「新法線 · 原法線 ≤ 0」＝翻面（原本面積 < 0.05 mm² 的退化細條不算，另外統計）。
    4. 貼上 GLS 表面（--mode lap，預設）：拉普拉斯曲面編輯＋點到平面 ICP（見 lap_fit()）。
       GLS 主角版是「沿主角法線打射線」得到的，凹處會摺、有單點尖刺、UV 接縫兩邊不一樣、眼瞼／鼻孔／唇內面是 0（沒算）；
       直接用會翻面 519 個、表面很皺（粗糙度 P90 41.7° vs 原本 6.6°）。改成：頂點可以沿 GLS 表面滑動、只管離表面多遠，
       位移的拉普拉斯（雙調和）讓原本的眼瞼、鼻孔、唇線跟著整片走；GLS 自己翻面處（＋2 圈）資料權重 0.01、內面口袋 0、外圍釘住；
       還有翻面的地方局部加硬再解（最多 6 回合）。
    4b. 剩下的翻面：只在翻面三角形的頂點（＋鄰近 N 圈）對「位移場」做拉普拉斯平滑，反覆到翻面數＝0；每 5 輪範圍多一圈。
       脖子切口附近（z < zcut＋40 mm）鎖住不動。
       （--mode raw＝直接用 GLS 位移只做 4b；--mode fit＝位移場加權平滑擬合，都是比較用，結果見 face_gls/SUMMARY.md）
    5. 配件跟著動：同一個 GLB 裡其他網格（眼球、睫毛、眼周陰影 eyeocc、淚線 tearline、頭髮、領口…）
       每個頂點找「原本頭皮表面最近點」（三角形重心座標）取位移；距離 ≤ 8 mm 全跟、8～25 mm 漸弱、更遠不動。
       眼球（節點名結尾 eyes）整顆平移、不變形（左右各一顆；從「眼球半徑＋5 mm 內頭皮頂點的平均位移」出發，
       ±4 mm 內找眼瞼穿入眼球總深度不比原本多、又最接近平均位移的平移）。
    6. 寫 GLB：只改 POSITION（與 accessor min/max）和 NORMAL（新舊焊接法線差旋轉，保留硬邊）；
       拓樸、UV、骨架、權重、動畫、材質、貼圖全部不動（GLB 沒有 morph target／shape key）。
    7. 手機版 _m（減面過、拓樸不同）：每個頂點找「桌機版同名節點原網格」最近三角形，用重心座標取桌機版最終位移；再做同樣翻面檢查／修正。
    8. 量測 json＋差異圖 png（正面：位移量、跟臉形結果的差、修正前翻面位置；中線側面剖線）。
  算圖對照（選用，要 Blender 4.2，筆電一定要包 local_run.py）：render 子指令呼叫 face_skin_render.py（同鏡頭、同燈、主角自帶膚色貼圖＋SSS），
  再 compose 拼成「上排原本｜下排新臉」三視角圖。

用法（在 assets/models/chars 底下，Windows 不要用 /tmp 路徑）
  python -X utf8 src/face_gls_apply.py apply  --id 01-hero --gls face_more/cube-fusion/hero_vgls.npz
         [--glb 01-hero.glb] [--mobile 01-hero_m.glb|none] [--suffix _gls] [--out face_gls] [--zcut 1337.5]
         [--mode lap|fit|raw] [--lam 2] [--w_bad 0.01] [--bad_ring 2] [--rounds 6] [--stiff_mul 2] [--huber 3] [--mu 0.05] [--icp 4]
         [--ring 1] [--sweeps 8] [--maxit 60] [--near 8] [--far 25]
      （預設＝本次定案參數；各參數說明見 --help）
      → <id><suffix>.glb、<id><suffix>_m.glb、face_gls/<id><suffix>_measure.json、face_gls/<id><suffix>_diff.png
  python -X utf8 src/face_gls_apply.py render --id 01-hero [--suffix _gls] [--blender "C:/Program Files/Blender Foundation/Blender 4.2/blender.exe"]
      → face_gls/skin/*.png（Blender 自動包在 LOCAL_RUN（local_run.py 防閃退閘門）裡、6 執行緒；FS_RES／FS_SAMPLES 可用環境變數改；
        local_run.py 備份在 docs/experiments/scratch_backup/local_run.py，scratchpad 被清掉時複製回去或改 LOCAL_RUN）
  python -X utf8 src/face_gls_apply.py compose --id 01-hero [--suffix _gls] [--rows _gls50,_gls]
      → face_gls/<id><第一個後綴>_compare.jpg（每列一版、欄＝正面／3/4／側面）、_closeup.jpg（眼鼻近拍，裁 1000 px 原圖）
  render／compose 的 --rows：一次比較多個版本（原主角固定在第一列）；render 只算 skin/ 裡還沒有的列。

換到其他人物：--id 03-xxx --gls <該人物的臉形 npz>（npz 的頂點要照上面「頭頸網格」順序；--zcut＝該人物瞳孔高度 − 260 mm）。

範例
  # 主角（定案參數＝預設值）
  python -X utf8 src/face_gls_apply.py apply --id 01-hero
  python -X utf8 src/face_gls_apply.py render --id 01-hero && python -X utf8 src/face_gls_apply.py compose --id 01-hero
  # 半量（使用者 2026-12-13 選的）：位移 ×0.5 → 01-hero_gls50.glb／_m.glb，再跟 100% 一起出對照圖
  python -X utf8 src/face_gls_apply.py apply --id 01-hero --amount 0.5 --suffix _gls50
  python -X utf8 src/face_gls_apply.py render --id 01-hero --rows _gls50,_gls && python -X utf8 src/face_gls_apply.py compose --id 01-hero --rows _gls50,_gls
  # 鼻翼污塊量測（不打光貼圖／簡單打光，見 src/face_gls_albedo_check.py）
  python -X utf8 src/face_gls_albedo_check.py face_gls/albedo_check.json orig=01-hero.glb gls100=01-hero_gls.glb gls50=01-hero_gls50.glb
  # 比較用：直接用 GLS 位移只修翻面／不寫手機版、另存成 _try
  python -X utf8 src/face_gls_apply.py apply --id 01-hero --mode raw --mobile none --suffix _try
  # harmonic-transfer 的結果（同樣是 MPFB 頭頸 6360 頂點順序）也可以餵進來修翻面
  python -X utf8 src/face_gls_apply.py apply --id 01-hero --gls face_more/harmonic-transfer/hero_mpfb.npz --suffix _ht

輸入格式
  --gls npz：V (N,3) float，模型座標 mm（x 左右、y 前、z 上；glTF (x,y,z) → (x, −z, y)×1000）；N＝GLB 頭頸頂點數（主角 6360）。
            其他鍵（T、TP）不用。頂點「沒動」的部分必須跟 --glb 的位置完全一樣（apply 會印「沒動的頂點比例」，主角 32.9%）。
  --glb／--mobile：three.js 用的人物 GLB（Blender 匯出、非交錯 buffer）；身體節點名結尾 body，其餘節點當附件。
輸出格式
  <id><suffix>.glb／_m.glb：跟底 GLB 一樣的 JSON／buffer 配置，只有 POSITION、NORMAL 數值與 POSITION 的 min/max 不同。
  face_gls/<id><suffix>_measure.json：full（桌機各步數字）、mobile（手機）、verify（重讀比對）、base_glb（git blob、是否等於 HEAD）、params。
  face_gls/<id><suffix>_diff.png、_compare.jpg：見上。

參數與預設值的由來（數字出自 docs/experiments/MODELING_EXPERIMENTS.md 6.7 節，同一顆主角實測）
  --amount 1      最終位移倍率（乘完再修翻面；附件、眼球、手機版用同一個最終位移所以同步）。100% 版使用者看了覺得臉變窄、眼變小、
                  鼻翼有深色塊 → 選 0.5。0.5 版：翻面 0（不用再修）、粗糙度 P90 6.9°（原 6.6）、鼻子打光高頻 3.95（原 3.84、100% 4.47）。
  --tangent 1     位移「切向」（沿表面滑）部分倍率；0＝只沿原法線。原以為鼻翼污塊是貼圖跟著滑，量了：0 時貼圖 ΔE 中位 1.89→1.35，
                  鼻子粗糙度 P90 10.97→13.64°（變皺，倍率後翻面 157 要修）→ 不用，保持 1。
  --smooth_disp 0 最終位移再全臉平滑 N 次。50% 版 10／30 次：鼻子打光高頻 3.95→3.94／3.91，幾乎沒差 → 預設 0。
  --mode lap      raw（只修翻面）粗糙度 P90 16.0°、fit（向量平滑）10.9～12.2°、fit scalar 擬合後翻面 530～708 → lap 8.4° 且翻面 0。
  --lam 2         lap 的位移雙調和權重。λ 1／5／20（不降權時）粗糙度 11.0／10.6／10.4°、表面中位 0.22／0.31／0.38 mm；
                  搭配降權後 λ 1 要修 944～1354 頂點，λ 2 只修 629 → 取 2。
  --w_bad 0.01、--bad_ring 2   GLS 自己翻面的頂點＋2 圈當不可靠。權重 0：粗糙度 7.06° 但鼻底完全不跟 GLS（z1542 164.4 vs 157.2）；
                  0.1 不擴圈：ICP 被吸進摺疊、翻面 126；0.02／0.05：12～28 → 取 0.01、2 圈。
  --rounds 6、--stiff_mul 2   每回合把還翻的地方拉普拉斯權重×2 再解。×4、15 回合不收斂（翻面 44 後回升到 59～103）。
  --icp 4         第一回合 4 輪最近點；之後每回合 2 輪。實測 4 輪後表面距離不再變（中位 0.08→0.08）。
  --mu 0.05       切向拉住，避免整片沿表面滑走（只要小值）。
  --w_outer 1000  外圍（GLS 沒動）頂點釘住。原本 10 時動到 5991 頂點、x ±94 mm（連耳後都被拉），改 1000 後 5333 頂點、x ±87 mm。
  --huber 3       點到最近點 > 3 mm 的降權（1.5 會把 1127 頂點降權，太多）。
  --ring 1、--sweeps 8、--maxit 60   最後的局部修翻面：翻面處＋1 圈、每輪平滑 8 次、每 5 輪擴 1 圈、最多 60 輪（主角 30 輪到 0）。
  --near 8、--far 25   附件離頭皮 ≤ 8 mm 全跟、25 mm 外不動（睫毛／淚線 < 1 mm、頭髮瀏海 5～20 mm、領口 20 mm 上下）。
  --zcut 1337.5   主角瞳孔 1597.5 − 260 mm＝cube-fusion／face_more_gt.hero_head_mesh 取頭頸的同一條線（頂點順序要一致）。
  --feather 10、--lam_bad、--field、--irls   只給 --mode fit 用（比較用）。注意 --field 預設 scalar；6.7 節 fit 的表格數字是 vector 跑的。

已知限制
  0. 100% GLS 版外觀：臉變窄、眼變小、鼻翼兩側打光有波浪狀深色塊（GLS 摺疊區用內插補的起伏，不是貼圖滑動）；使用者改用 50%。
  1. 底版要跟 npz 對得上：npz 是用「工作區（未 commit）的 01-hero.glb」做的；HEAD 版頭頸只有 4672 頂點，會直接報錯停下。
     換底版（例如人物重建後）就要重新產生臉形 npz，不能沿用。
  2. 眼瞼穿進眼球：眼球只做整顆平移；主角朝前眼瞼穿入眼球球面最深 0.8 mm → 右 1.7、左 2.4 mm（±4 mm 內找不到更淺的平移）。
     需要時把眼球縮小或往後移（見 6.7 節），本工具不自動做。
  3. GLS 自己摺疊的地方（鼻底、鼻翼溝、內眼角）是用周圍內插，不完全照 GLS（GLS→新臉表面 P90 3.6 mm）。
  4. 原網格嘴角 124 個面積 < 0.05 mm² 的退化細條不計翻面（方向翻了 25 個，面積≈0 看不到）。
  5. 只處理非交錯 buffer、三角形 primitive；morph target 不會跟著改（主角沒有）。
"""
import os, sys, json, struct, argparse, subprocess, hashlib
import numpy as np
from scipy import sparse
from scipy.spatial import cKDTree

CH = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))          # assets/models/chars
SRC = os.path.join(CH, "src")
LOCAL_RUN = r"C:/Users/ethan/AppData/Local/Temp/claude/s/815745965785/scratchpad/local_run.py"
BLENDER = r"C:/Program Files/Blender Foundation/Blender 4.2/blender.exe"


# ---------------------------------------------------------------------------------------------
# GLB 讀寫（只動既有 accessor 的數值，不改 buffer 配置）
# ---------------------------------------------------------------------------------------------
class GLB:
    """最小 GLB 讀寫器。只覆寫既有 accessor 的數值（長度不變），不重排 buffer → 輸出跟原檔配置一樣，three.js／Blender 都照讀。
       為什麼不用 Blender 匯出：Blender 重新匯出會改節點順序、材質、壓縮、骨架設定，遊戲的 chars.js／彈簧骨頭可能跟著變；這裡只動位置。"""
    def __init__(self, path):
        """讀 GLB：js＝JSON 塊（dict），bin＝BIN 塊（可改的 bytearray）"""
        b = open(path, "rb").read()
        assert b[:4] == b"glTF", path
        off = 12; self.js = None; self.bin = None
        while off < len(b):
            ln, ty = struct.unpack_from("<II", b, off)
            if ty == 0x4E4F534A: self.js = json.loads(b[off + 8: off + 8 + ln])
            elif ty == 0x004E4942: self.bin = bytearray(b[off + 8: off + 8 + ln])
            off += 8 + ln
        self.path = path

    def _loc(self, ai):
        """accessor ai → (BIN 內位移, numpy 型別, 每筆幾個數, 筆數)；交錯 buffer（byteStride≠元素大小）不支援，直接 assert"""
        a = self.js["accessors"][ai]; bv = self.js["bufferViews"][a["bufferView"]]
        ct = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a["componentType"]]
        nc = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}[a["type"]]
        st = bv.get("byteStride", 0)
        assert not st or st == nc * np.dtype(ct).itemsize, "不支援交錯 buffer"
        return bv.get("byteOffset", 0) + a.get("byteOffset", 0), ct, nc, a["count"]

    def get(self, ai):
        """讀 accessor ai 成 (count, ncomp) 陣列（複本）"""
        o, ct, nc, n = self._loc(ai)
        return np.frombuffer(bytes(self.bin[o:o + n * nc * np.dtype(ct).itemsize]), ct).reshape(n, nc).copy()

    def put(self, ai, arr):
        """把 arr 寫回 accessor ai 原位置（筆數、型別必須跟原本一樣）"""
        o, ct, nc, n = self._loc(ai)
        arr = np.ascontiguousarray(np.asarray(arr).reshape(n, nc).astype(ct))
        self.bin[o:o + arr.nbytes] = arr.tobytes()

    def world(self):
        """節點名 → 世界矩陣（4×4）"""
        js = self.js; W = {}
        def nmat(nd):
            """節點的本地矩陣（matrix 或 TRS）"""
            if "matrix" in nd: return np.array(nd["matrix"]).reshape(4, 4).T
            x, y, z, w = nd.get("rotation", [0, 0, 0, 1])
            R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                          [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                          [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
            M = np.eye(4); M[:3, :3] = R @ np.diag(nd.get("scale", [1, 1, 1])); M[:3, 3] = nd.get("translation", [0, 0, 0]); return M
        def walk(i, P):
            """從場景根往下累乘世界矩陣"""
            nd = js["nodes"][i]; M = P @ nmat(nd); W[i] = M
            for c in nd.get("children", []): walk(c, M)
        for r in js["scenes"][js.get("scene", 0)]["nodes"]: walk(r, np.eye(4))
        return W

    def meshes(self):
        """節點名 → dict(prims=[(pos, nrm, idx, 起點, 個數)], V＝模型座標 mm（串起來）, T, M＝世界矩陣)"""
        out = {}; W = self.world()
        for i, nd in enumerate(self.js["nodes"]):
            if "mesh" not in nd: continue
            me = self.js["meshes"][nd["mesh"]]
            prims, Vs, Ts, n0 = [], [], [], 0
            for pr in me["primitives"]:
                if pr.get("mode", 4) != 4: continue
                P = self.get(pr["attributes"]["POSITION"]).astype(float)
                T = self.get(pr["indices"]).reshape(-1, 3).astype(int) if "indices" in pr else np.arange(len(P)).reshape(-1, 3)
                prims.append((pr["attributes"]["POSITION"], pr["attributes"].get("NORMAL"), pr.get("indices"), n0, len(P)))
                Vs.append(P); Ts.append(T + n0); n0 += len(P)
                if pr.get("targets"): print("注意：%s 有 morph target，位移不會套到 target（target 是差量，仍可用）" % nd.get("name"))
            if not Vs: continue
            M = W.get(i, np.eye(4))
            G = np.vstack(Vs) @ M[:3, :3].T + M[:3, 3]
            out[nd.get("name", "node%d" % i)] = dict(prims=prims, V=gl_to_model(G), T=np.vstack(Ts), M=M)
        return out

    def set_positions(self, mesh, Vnew_model):
        """mesh＝meshes() 的一項；Vnew＝模型座標 mm（串起來）→ 寫回各 primitive 的 POSITION／NORMAL"""
        Mi = np.linalg.inv(mesh["M"])
        G = model_to_gl(Vnew_model); G = G @ Mi[:3, :3].T + Mi[:3, 3]
        G0 = model_to_gl(mesh["V"]); G0 = G0 @ Mi[:3, :3].T + Mi[:3, 3]
        for pos, nrm, idx, s, n in mesh["prims"]:
            g = G[s:s + n]; g0 = G0[s:s + n]
            if np.abs(g - g0).max() < 1e-9: continue
            self.put(pos, g)
            a = self.js["accessors"][pos]; a["min"] = g.min(0).tolist(); a["max"] = g.max(0).tolist()
            if nrm is not None and idx is not None:
                T = self.get(idx).reshape(-1, 3).astype(int)
                N = self.get(nrm).astype(float)
                self.put(nrm, rotate_normals(g0, g, T, N))

    def save(self, path):
        """組回 GLB（JSON 塊因 min/max 改了可能變長 → 重新補齊 4 bytes；BIN 塊長度不變）"""
        jb = json.dumps(self.js, separators=(",", ":")).encode(); jb += b" " * ((4 - len(jb) % 4) % 4)
        bb = bytes(self.bin); bb += b"\0" * ((4 - len(bb) % 4) % 4)
        body = struct.pack("<II", len(jb), 0x4E4F534A) + jb + struct.pack("<II", len(bb), 0x004E4942) + bb
        open(path, "wb").write(b"glTF" + struct.pack("<II", 2, 12 + len(body)) + body)


def gl_to_model(V):           # glTF（+Y 上、+Z 前）→ 模型（x, y 前, z 上）mm；跟 face_more_gt.gl_to_model 一樣
    """glTF 公尺 (x, y 上, z 前) → 模型座標 mm (x, y 前, z 上)；臉形 npz 都是這個座標"""
    return np.stack([V[:, 0], -V[:, 2], V[:, 1]], 1) * 1000.0


def model_to_gl(V):
    """gl_to_model 的反函數：模型 mm → glTF 公尺"""
    return np.stack([V[:, 0], V[:, 2], -V[:, 1]], 1) / 1000.0


def weld(V, dec=2):
    """依位置焊接（mm 四捨五入到 0.01）→ wid（每頂點的焊接編號）、代表點"""
    _, first, wid = np.unique(np.round(V, dec), axis=0, return_index=True, return_inverse=True)
    wid = wid.ravel()
    return wid, V[first]


def face_normals(V, T):
    """每個三角形的叉積（長度＝2×面積，沒正規化）"""
    return np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])


def vert_normals(V, T):
    """面積加權的頂點法線（單位長）"""
    N = np.zeros_like(V); fn = face_normals(V, T)
    for c in range(3): np.add.at(N, T[:, c], fn)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


def rotate_normals(G0, G1, T, Nold):
    """write_hero_glb 的做法：焊接後新舊頂點法線的差加到原本（含硬邊／接縫）的法線上，只改有動的頂點"""
    wid, _ = weld(G0 * 1000.0)
    n = wid.max() + 1
    def wn(G):
        """焊接後的頂點法線（接縫兩邊一起算）"""
        N = np.zeros((n, 3)); fn = face_normals(G, T)
        for c in range(3): np.add.at(N, wid[T[:, c]], fn)
        return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    N0, N1 = wn(G0), wn(G1)
    dN = (N1 - N0)[wid]
    upd = np.linalg.norm(dN, axis=1) > 1e-5
    Nn = Nold + dN; Nn /= np.maximum(np.linalg.norm(Nn, axis=1, keepdims=True), 1e-12)
    return np.where(upd[:, None], Nn, Nold).astype(np.float32)


def adjacency(T, n):
    """頂點鄰接矩陣（對稱 0／1，scipy csr）；拉普拉斯、擴圈都用它"""
    e = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    A = sparse.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)).tocsr()
    A = ((A + A.T) > 0).astype(float)
    return A


def flips(V0, V1, T, area_min=0.1):
    """翻面：新法線·原法線 ≤ 0。原本面積 < 0.05 mm²（|叉積| < 0.1）的退化細條三角形法線沒有意義，不算（另外統計）"""
    f0 = face_normals(V0, T); f1 = face_normals(V1, T)
    a0 = np.linalg.norm(f0, axis=1); a1 = np.linalg.norm(f1, axis=1)
    ok = a0 > area_min
    cos = (f0 * f1).sum(1) / np.maximum(a0 * a1, 1e-12)
    return ok & (cos <= 0), ok & (cos < 0.5), cos


def smoothstep(x):
    """0～1 的平滑階梯 3x²−2x³（跟 cube-fusion herov 的淡出同一條）"""
    x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)


def fit_field(V0, Dg, T, a):
    """把臉形結果的位移當「有雜訊的量測」，解平滑位移場（加權最小平方＋拉普拉斯正則化＋Huber 去離群）：
         min Σ wᵢ·ρ(Fᵢ − D̃ᵢ) + λ Σ_邊 |Fᵢ − Fⱼ|²
       D̃＝把 GLS 的 10 mm 淡出「除回去」的位移（只在內面口袋附近；外圍淡出保留）；
       內面口袋（眼瞼內、鼻孔內、唇內：GLS 沒算、位移 0 的背向頂點）權重 0 → 由鄰點內插；
       最後 D＝F × 外圍羽化（離「外圍沒動頂點」--feather mm smoothstep）。"""
    n = len(V0); A = adjacency(T, n); N0 = vert_normals(V0, T)
    zero = np.linalg.norm(Dg, axis=1) < 1e-4
    dmv = cKDTree(V0[~zero]).query(V0)[0]
    pocket = zero & (N0[:, 1] < -0.3) & (dmv < 12)
    outer = zero & ~pocket
    fw_all = smoothstep(cKDTree(V0[zero]).query(V0)[0] / 10.0)          # GLS 原本的淡出（對所有沒算的頂點）
    fw_out = smoothstep(cKDTree(V0[outer]).query(V0)[0] / a.feather)       # 只對外圍
    valid = (~zero) & (fw_all > 0.3)
    Dun = np.zeros_like(Dg); Dun[valid] = Dg[valid] / fw_all[valid, None]
    W0 = np.where(valid, fw_all ** 2, 0.0)
    # 自適應正則化：GLS 自己翻面／皺起來的地方（原始 GLS 三角形翻面的頂點，擴 2 圈再平滑）邊權重加到 --lam_bad
    fl_g = flips(V0, V0 + Dg, T, area_min=0.0)[0]
    bad = np.zeros(n); bad[np.unique(T[fl_g])] = 1.0
    deg0 = np.asarray(A.sum(1)).ravel(); Ar = sparse.diags(1 / np.maximum(deg0, 1)) @ A
    for _ in range(2): bad = np.maximum(bad, (A @ bad > 0).astype(float))
    for _ in range(3): bad = 0.5 * bad + 0.5 * (Ar @ bad)
    Ac = A.tocoo(); we = a.lam + (a.lam_bad - a.lam) * 0.5 * (bad[Ac.row] + bad[Ac.col]) if a.lam_bad > a.lam else np.full(len(Ac.row), a.lam)
    Aw_ = sparse.coo_matrix((we, (Ac.row, Ac.col)), shape=(n, n)).tocsr()
    Lap = sparse.diags(np.asarray(Aw_.sum(1)).ravel()) - Aw_
    from scipy.sparse.linalg import spsolve
    # scalar（預設）：只擬合「沿原法線的位移量」一個數（GLS 本來就是沿主角法線打射線得到的）→ 平滑時不會把鼻樑兩側不同方向的位移向量混在一起而起皺
    if a.field == "scalar":
        Y = (Dun * N0).sum(1)[:, None]
    else:
        Y = Dun
    W = W0.copy(); hist = []
    for it in range(a.irls + 1):
        M_ = (sparse.diags(W + 1e-4) + Lap).tocsc()
        F = np.stack([spsolve(M_, W * Y[:, k]) for k in range(Y.shape[1])], 1)
        r = np.linalg.norm(F - Y, axis=1)
        hist.append(dict(it=it, res_med=r3(np.median(r[valid])), res_p90=r3(np.percentile(r[valid], 90)), downweighted=int(((r > a.huber) & valid).sum())))
        W = W0 * np.where(r > a.huber, a.huber / np.maximum(r, 1e-9), 1.0)
    if a.field == "scalar":
        F = F[:, :1] * N0
    D = F * fw_out[:, None]
    inf = dict(field=a.field, lam=a.lam, lam_bad=a.lam_bad, bad_verts=int((bad > 0.5).sum()), huber_mm=a.huber, irls=a.irls, feather_mm=a.feather, pocket_verts=int(pocket.sum()), outer_zero_verts=int(outer.sum()),
               data_verts=int(valid.sum()), unfade_verts=int((valid & (fw_all < 0.999)).sum()), irls_hist=hist)
    print("位移場擬合 λ=%g Huber %.1f mm：口袋 %d 頂點、資料 %d 頂點；殘差 中位 %.2f／P90 %.2f mm，降權 %d" % (
        a.lam, a.huber, inf["pocket_verts"], inf["data_verts"], hist[-1]["res_med"], hist[-1]["res_p90"], hist[-1]["downweighted"]))
    return D, inf, dict(pocket=pocket, fw_all=fw_all, fw_out=fw_out, valid=valid, Dun=Dun)


def lap_fit(V0, Dg, T, a):
    """拉普拉斯曲面編輯＋點到平面 ICP（預設方法 lap）：
         min Σ wᵢ (nᵢ·(Vᵢ − Pᵢ))² + μ Σ wᵢ |Vᵢ − Pᵢ|² + λ Σ |L(V − V0)|²
       Pᵢ＝目前頂點在「GLS 表面」（GLS 自己翻面的三角形不算）上的最近點、nᵢ＝那裡的 GLS 法線；
       點到平面只管「離表面多遠」，頂點可以沿表面滑動 → 凹處（鼻翼溝、內眼角）不會像沿法線推那樣擠成皺摺；
       L(V − V0)：位移的拉普拉斯（雙調和）→ 原主角的局部細節（眼瞼、鼻孔、唇線）跟著整片走、不起皺。
       權重：內面口袋（眼瞼內、鼻孔內、唇內，GLS 沒算的背向頂點）0＝自由跟著鄰點；GLS 翻面三角形的頂點＋--bad_ring 圈 --w_bad（0.01）；
             外圍沒動的頂點 --w_outer（1000，釘住，羽化邊界不動）；其餘 1；離最近點 > --huber mm 的 Huber 降權。
       之後每回合（--rounds）把還翻的三角形頂點＋1 圈的拉普拉斯權重 ×--stiff_mul 再解。
       為什麼不用別的（6.7 節實測）：直接用 GLS＋局部平滑（raw）摺疊還在（粗糙度 P90 16°）；平滑位移向量（fit）鼻樑兩側方向不同，
       平均起來起皺（10.9～12.2°）；只平滑沿法線量更糟（沿法線推在凹處本來就摺，翻面 530～708）；
       不降權 GLS 摺疊區時 ICP 會把頂點吸進摺疊（翻面 126）；加硬 ×4、15 回合不收斂（44 → 59～103）。
       輸入：V0 焊接後原頂點、Dg 焊接後 GLS 位移、T 焊接後三角形、a 命令列參數。回傳 (位移 D, info, 輔助資料)。"""
    from scipy.sparse.linalg import spsolve
    n = len(V0); A = adjacency(T, n); N0 = vert_normals(V0, T)
    # 均勻（umbrella）拉普拉斯 L＝I − D⁻¹A；用在位移上：|L D|² 小＝位移場平滑（雙調和），原網格細節保留
    deg = np.asarray(A.sum(1)).ravel(); L = sparse.eye(n) - sparse.diags(1 / np.maximum(deg, 1)) @ A
    Vg = V0 + Dg
    zero = np.linalg.norm(Dg, axis=1) < 1e-4
    dmv = cKDTree(V0[~zero]).query(V0)[0]
    # 口袋＝GLS 沒算（位移 0）、背向（n_y < −0.3）、離有動的頂點 < 12 mm：眼瞼內、鼻孔內、唇內。
    #   不能當「位移 0」的資料，否則眼瞼外面往前 5 mm、內面不動 → 眼瞼被拉薄或翻面；權重 0 讓它跟著鄰點走。
    pocket = zero & (N0[:, 1] < -0.3) & (dmv < 12)
    outer = zero & ~pocket          # 外圍（額頭上、耳朵、後腦、脖子）：GLS 本來就不動，釘住
    # GLS 自己翻面的三角形不當目標表面（不然 ICP 最近點會落在摺回來的那一層）
    flg = flips(V0, Vg, T, area_min=0.0)[0]
    okT = T[~flg]
    Ng = vert_normals(Vg, okT)
    w0 = np.ones(n); w0[pocket] = 0.0
    badv = np.zeros(n, bool); badv[np.unique(T[flg])] = True
    # 降權：摺疊旁邊 1～2 圈的 GLS 值也被射線打歪（6.7 節：不擴圈時翻面 126），擴 2 圈、權重 0.01（給 0 則鼻底完全不跟 GLS）
    for _ in range(a.bad_ring): badv = badv | (A @ badv.astype(float) > 0)
    w0[badv & ~pocket] = a.w_bad; w0[outer] = a.w_outer
    stiff = np.ones(n); V = V0.copy(); hist = []
    # 3n×3n 稀疏矩陣的 3×3 區塊索引（每個頂點一塊 w(n nᵀ + μI)）
    rows = np.repeat(np.arange(n) * 3, 9) + np.tile(np.repeat(np.arange(3), 3), n)
    cols = np.repeat(np.arange(n) * 3, 9) + np.tile(np.tile(np.arange(3), 3), n)
    for rnd in range(a.rounds):
        # 翻面處局部加硬：L 每一列乘 stiff（該頂點的拉普拉斯權重）
        Kreg = sparse.kron((L.T @ sparse.diags(stiff) @ L).tocsr(), sparse.eye(3)).tocsr() * a.lam
        for it in range(a.icp if rnd == 0 else 2):
            if rnd == 0 and it == 0:
                P = Vg.copy(); Nt = Ng.copy()                       # 第一輪：自己的 GLS 點
            else:
                t, B, _ = closest_on_mesh(V, Vg, okT)
                P = interp(okT, t, B, Vg); Nt = interp(okT, t, B, Ng)
                Nt /= np.maximum(np.linalg.norm(Nt, axis=1, keepdims=True), 1e-12)
            P[outer] = V0[outer]; Nt[outer] = N0[outer]
            # Huber：離最近點太遠（> 3 mm）多半是 GLS 尖刺或對錯層，權重按 δ/r 降（1.5 mm 會降掉 1127 頂點，太多）
            r = np.linalg.norm(V - P, axis=1) if (rnd or it) else np.zeros(n)
            w = w0 * np.where(r > a.huber, a.huber / np.maximum(r, 1e-9), 1.0)
            blk = w[:, None, None] * (Nt[:, :, None] * Nt[:, None, :] + a.mu * np.eye(3)[None])     # w (n nᵀ + μ I)
            Kd = sparse.coo_matrix((blk.ravel(), (rows, cols)), shape=(3 * n, 3 * n)).tocsr()
            rhs_d = np.einsum("nij,nj->ni", blk, P - V0).ravel()          # 未知數＝位移 D＝V − V0
            V = V0 + spsolve((Kd + Kreg + sparse.eye(3 * n) * 1e-6).tocsc(), rhs_d).reshape(n, 3)
        fl = flips(V0, V, T)[0]
        _, _, dist = closest_on_mesh(V[~pocket & ~outer], Vg, okT)
        hist.append(dict(round=rnd, dist_med=r3(np.median(dist)), dist_p90=r3(np.percentile(dist, 90)), flips=int(fl.sum()),
                         stiff_verts=int((stiff > 1).sum()), stiff_max=r3(stiff.max())))
        if not fl.any(): break
        # 還翻的地方＋1 圈加硬（×2；×4 會讓 ICP 反覆跳進摺疊、不收斂）
        R = np.zeros(n, bool); R[np.unique(T[fl])] = True
        R = R | (A @ R.astype(float) > 0)
        stiff[R] *= a.stiff_mul
    D = V - V0
    inf = dict(method="lap", bad_ring=a.bad_ring, gls_bad_verts=int((badv & ~pocket).sum()), lam=a.lam, mu=a.mu, rounds=len(hist), stiff_mul=a.stiff_mul, stiff_verts=int((stiff > 1).sum()), w_bad=a.w_bad, huber_mm=a.huber, icp=a.icp, pocket_verts=int(pocket.sum()),
               outer_pinned_verts=int(outer.sum()), gls_flipped_tris_excluded=int(flg.sum()), hist=hist)
    print("拉普拉斯＋點到平面 ICP λ=%g μ=%g：" % (a.lam, a.mu) + " → ".join("[%d] %.2f／%.2f 翻 %d" % (h["round"], h["dist_med"], h["dist_p90"], h["flips"]) for h in hist))
    return D, inf, dict(pocket=pocket, valid=~zero, Dun=Dg)


def fix_flips(V0, D, T, lock, ring=1, sweeps=8, maxit=60, lam=0.5, tag="", max_ring=99):
    """最後保險：翻面三角形的頂點＋ring 圈，對「位移場」做局部拉普拉斯平滑（D ← (1−lam)D＋lam·鄰點平均，每輪 sweeps 次），
       每 5 輪範圍多 1 圈，直到翻面＝0 或 maxit。lock（脖子切口附近）不動，免得跟沒在頭頸網格裡的身體三角形接不起來。
       平滑的是位移不是位置 → 原本的眼瞼、鼻孔形狀保留。單獨用（--mode raw）時摺疊只是被抹開（粗糙度 P90 16°、動 1581 頂點），
       所以只拿來收拾 lap 之後剩下的個位數翻面（主角 9 → 0，動 629 頂點）。
       另外試過先「去尖刺」（鄰點差 > 1～1.5 mm 當離群、調和內插）或 Taubin 平滑：會砍掉 1774～2566 頂點、翻面還卡在 7～21，不用。
       回傳 (新位移, 每輪歷程, 動到的頂點 mask)。"""
    n = len(V0); A = adjacency(T, n)
    deg = np.asarray(A.sum(1)).ravel(); Ar = sparse.diags(1 / np.maximum(deg, 1)) @ A
    D = D.copy(); hist = []; touched = np.zeros(n, bool)
    for it in range(maxit + 1):
        fl, big, _ = flips(V0, V0 + D, T)
        hist.append(dict(it=it, flips=int(fl.sum()), over60=int(big.sum()), ring=ring, touched=int(touched.sum())))
        if not fl.any() or it == maxit: break
        R = np.zeros(n, bool); R[np.unique(T[fl])] = True
        for _ in range(ring): R = R | (A @ R.astype(float) > 0)
        R &= ~lock
        touched |= R
        for _ in range(sweeps):
            Dn = Ar @ D
            D[R] = (1 - lam) * D[R] + lam * Dn[R]
        if it % 5 == 4: ring = min(ring + 1, max_ring)      # --max_ring：範圍上限（由粗到細的結果整張臉都有位移，範圍一直擴大會把整個形狀抹掉）
    print("%s修翻面：%s" % (tag, " → ".join("%d" % h["flips"] for h in hist)), "（最後範圍 %d 圈，動到 %d 頂點）" % (ring, touched.sum()))
    return D, hist, touched


# ---------------------------------------------------------------------------------------------
# 最近三角形（Ericson 區域法，向量化）
# ---------------------------------------------------------------------------------------------
def _cp_tri(p, a, b, c):
    """點 p 到三角形 abc 的最近點（Ericson《Real-Time Collision Detection》5.1.5 的區域判斷，向量化）→ (最近點, 重心座標)"""
    ab = b - a; ac = c - a; ap = p - a; bp = p - b; cp = p - c
    d1 = (ab * ap).sum(1); d2 = (ac * ap).sum(1); d3 = (ab * bp).sum(1); d4 = (ac * bp).sum(1)
    d5 = (ab * cp).sum(1); d6 = (ac * cp).sum(1)
    va = d3 * d6 - d5 * d4; vb = d5 * d2 - d1 * d6; vc = d1 * d4 - d3 * d2
    den = va + vb + vc; den = np.where(np.abs(den) < 1e-20, 1e-20, den)
    v = vb / den; w = vc / den
    B = np.stack([1 - v - w, v, w], 1)
    def setb(m, u_, v_, w_):
        """mask m 的點把重心座標設成 (u_, v_, w_)"""
        U = np.stack(np.broadcast_arrays(u_, v_, w_, d1)[:3], 1).astype(float)
        B[m] = U[m]
    z = np.zeros_like(d1); o = np.ones_like(d1)
    # Ericson 檢查順序 A、B、AB、C、AC、BC、內部 → 反過來覆寫，先檢查的最後寫（優先）
    m = (va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0); t = (d4 - d3) / np.maximum((d4 - d3) + (d5 - d6), 1e-20); setb(m, z, 1 - t, t)
    m = (vb <= 0) & (d2 >= 0) & (d6 <= 0); t = d2 / np.maximum(d2 - d6, 1e-20); setb(m, 1 - t, z, t)
    m = (d6 >= 0) & (d5 <= d6); setb(m, z, z, o)
    m = (vc <= 0) & (d1 >= 0) & (d3 <= 0); t = d1 / np.maximum(d1 - d3, 1e-20); setb(m, 1 - t, t, z)
    m = (d3 >= 0) & (d4 <= d3); setb(m, z, o, z)
    m = (d1 <= 0) & (d2 <= 0); setb(m, o, z, z)
    X = B[:, :1] * a + B[:, 1:2] * b + B[:, 2:] * c
    return X, B


def closest_on_mesh(P, V, T, k=16):
    """每個點 → 最近三角形編號、重心座標、距離"""
    C = V[T].mean(1); tree = cKDTree(C)
    k = min(k, len(T))
    _, cand = tree.query(P, k=k)
    cand = cand.reshape(len(P), k)
    best_d = np.full(len(P), np.inf); best_t = np.zeros(len(P), int); best_b = np.zeros((len(P), 3))
    for j in range(k):
        t = cand[:, j]
        X, B = _cp_tri(P, V[T[t, 0]], V[T[t, 1]], V[T[t, 2]])
        d = np.linalg.norm(P - X, axis=1)
        m = d < best_d
        best_d[m] = d[m]; best_t[m] = t[m]; best_b[m] = B[m]
    return best_t, best_b, best_d


def interp(T, t, B, F):
    """用最近三角形 t 與重心座標 B 內插頂點量 F（位移、法線…）"""
    return (B[:, :, None] * F[T[t]]).sum(1)


# ---------------------------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------------------------
def fit_sphere(P):
    """代數最小平方球：|p|² = 2c·p + (r² − |c|²)"""
    Aq = np.c_[2 * P, np.ones(len(P))]; b = (P ** 2).sum(1)
    x = np.linalg.lstsq(Aq, b, rcond=None)[0]; c = x[:3]
    return c, float(np.sqrt(max(x[3] + c @ c, 1e-9)))


def body_key(ms):
    """身體節點：名字結尾 body 的那個（主角＝hero01_body，mesh 名是 MPFB 的 base）"""
    return next(k for k in ms if k.lower().endswith("body"))


def head_index(V, T, zcut):
    """頭頸頂點（身體全域索引，排序過）與頭頸三角形：三個頂點都在 z > zcut 的三角形。
       這個順序必須跟產生臉形 npz 的程式一樣（face_more_gt.hero_head_mesh），npz 才對得上。"""
    keep = V[:, 2] > zcut
    tk = keep[T].all(1)
    return np.unique(T[tk]), T[tk]


def git_state(path):
    """記錄底版：工作區檔案的 git blob 跟 HEAD 的是否相同（主角這次＝不同，底是未 commit 版）"""
    try:
        rel = os.path.relpath(path, os.path.dirname(os.path.dirname(os.path.dirname(CH)))).replace("\\", "/")
        root = os.path.dirname(os.path.dirname(os.path.dirname(CH)))
        h_wt = subprocess.run(["git", "hash-object", path], capture_output=True, text=True, cwd=root).stdout.strip()
        h_head = subprocess.run(["git", "rev-parse", "HEAD:" + rel], capture_output=True, text=True, cwd=root).stdout.strip()
        return dict(path=rel, worktree_blob=h_wt, head_blob=h_head, same_as_HEAD=(h_wt == h_head))
    except Exception as e:
        return dict(err=str(e))


def apply_full(glb_path, gls_path, a):
    """桌機版主流程：對頂點 → 焊接 → 貼 GLS 表面（lap／fit／raw）→ 修翻面 → 量測 → 附件跟隨 → 寫入 GLB 物件（還沒存檔）。
       回傳 (GLB 物件, 原網格 dict, {節點名: 新位置}, 量測 info, 畫圖資料)。"""
    G = GLB(glb_path); ms = G.meshes(); bk = body_key(ms); body = ms[bk]
    Vb, Tb = body["V"], body["T"]
    hidx, Th_glob = head_index(Vb, Tb, a.zcut)
    Vg = np.load(gls_path)["V"].astype(float)
    if len(Vg) != len(hidx):
        sys.exit("臉形 npz 頂點數 %d ≠ GLB 頭頸頂點數 %d：npz 不是用這個 GLB 做的（或 --zcut 不對）" % (len(Vg), len(hidx)))
    Vh = Vb[hidx]
    Dg = Vg - Vh
    moved_raw = np.linalg.norm(Dg, axis=1) > 0.01
    info = dict(body_node=bk, body_verts=len(Vb), head_verts=len(hidx), unchanged_frac=round(float((~moved_raw).mean()), 4))
    print("身體 %s：%d 頂點，頭頸 %d，臉形結果沒動的頂點 %.1f%%" % (bk, len(Vb), len(hidx), 100 * info["unchanged_frac"]))
    if info["unchanged_frac"] < 0.1:
        print("警告：幾乎每個頂點都動了，npz 可能不是用這個 GLB 做的")
    # 焊接：GLB 在 UV 接縫把同一點拆成多個頂點；cube-fusion 用「沒焊接」的頂點法線打射線，接縫兩邊各算各的
    #   → 主角 147 個接縫頂點兩側差最大 6.17 mm（直接用就會裂開）。先依位置平均位移，最後再拆回原頂點（同位置同位移）。
    wid, Vw0 = weld(Vh); nw = len(Vw0)
    cnt = np.bincount(wid, minlength=nw)
    Dw = np.zeros((nw, 3)); np.add.at(Dw, wid, Dg); Dw /= cnt[:, None]
    seam = np.linalg.norm(Dg - Dw[wid], axis=1)
    info["weld"] = dict(welded=nw, seam_split_verts=int((cnt[wid] > 1).sum()), seam_gap_max_mm=round(float(seam.max() * 2), 3),
                        seam_gap_p90_mm=round(float(np.percentile(seam[cnt[wid] > 1] * 2, 90)) if (cnt > 1).any() else 0, 3))
    print("焊接：%d → %d；接縫兩側位移差最大 %.3f mm（平均後消除）" % (len(Vh), nw, info["weld"]["seam_gap_max_mm"]))
    # 焊接後三角形（去掉焊完變成兩點重合的）
    li = -np.ones(len(Vb), int); li[hidx] = np.arange(len(hidx))
    Tw = wid[li[Th_glob]]
    Tw = Tw[(Tw[:, 0] != Tw[:, 1]) & (Tw[:, 1] != Tw[:, 2]) & (Tw[:, 0] != Tw[:, 2])]
    fl0, big0, _ = flips(Vw0, Vw0 + Dw, Tw)
    # 原始（不焊接）也數一次，跟 harmonic-transfer 的數法一樣
    fl_raw, _, _ = flips(Vh, Vg, li[Th_glob])
    info["flips_raw_unwelded"] = int(fl_raw.sum()); info["tris"] = int(len(Tw))
    degen = np.linalg.norm(face_normals(Vw0, Tw), axis=1) < 0.1
    info["degenerate_tris_lt_0_05mm2"] = int(degen.sum())
    # 退化細條（面積 < 0.05 mm²，主角嘴角 124 個）法線方向沒意義，不算翻面；另外記方向翻了幾個
    lock = Vw0[:, 2] < a.zcut + 40          # 脖子切口附近不動（頭頸網格外還有身體三角形接著）
    # 貼 GLS 表面：lap（定案）／fit／raw（比較用），理由見 lap_fit()、fix_flips() 的說明
    if a.mode == "lap":
        Dpre, info["fit"], aux = lap_fit(Vw0, Dw, Tw, a)
    elif a.mode == "fit":
        Dpre, info["fit"], aux = fit_field(Vw0, Dw, Tw, a)
    else:
        Dpre = Dw.copy(); info["fit"] = None; aux = None
    flp, bgp, _ = flips(Vw0, Vw0 + Dpre, Tw)
    info["flips_after_fit"] = int(flp.sum()); info["over60_after_fit"] = int(bgp.sum())
    # 剩下的翻面局部修到 0（lap 後主角剩 9 個）
    Dfix, hist, touched = fix_flips(Vw0, Dpre, Tw, lock, ring=a.ring, sweeps=a.sweeps, maxit=a.maxit, tag="桌機版 ", max_ring=a.max_ring)
    fl1, big1, cos1 = flips(Vw0, Vw0 + Dfix, Tw)
    fl_any, _, _ = flips(Vw0, Vw0 + Dfix, Tw, area_min=0.0)
    info["degenerate_flipped_after"] = int((fl_any & degen).sum())
    info["fix"] = dict(flips_before=int(fl0.sum()), over60_before=int(big0.sum()), flips_after=int(fl1.sum()), over60_after=int(big1.sum()),
                       touched_verts=int(touched.sum()), iterations=len(hist) - 1, hist=hist,
                       fix_shift_max_mm=round(float(np.linalg.norm(Dfix - Dw, axis=1).max()), 3),
                       fix_shift_p90_touched_mm=round(float(np.percentile(np.linalg.norm(Dfix - Dw, axis=1)[touched], 90)) if touched.any() else 0, 3))
    # --tangent：位移的「切向」（沿原表面滑動）部分乘倍率。lap 讓頂點沿 GLS 表面滑（主角切向 P90 2.3 mm、鼻子 2.7、最大 5.7），
    #   UV 不動 → 貼圖跟著滑：鼻孔／鼻翼溝的深色貼圖被拉到鼻翼外面（對照圖的鼻翼污塊）。0＝只留沿原法線的位移。
    # --amount：最終位移整體乘倍率（使用者 2026-12-13 看完 100% 對照圖覺得臉變窄、眼變小，選 50%）。
    #   乘完再修一次翻面；附件、眼球、手機版都用這個最終位移，所以會同步。
    # --smooth_disp：最終位移場再做 N 次全臉拉普拉斯平滑（λ 0.5；鎖脖子、外圍沒動的頂點保持 0）。
    #   100% 版鼻翼兩側打光後有波浪狀深色塊（鼻子 GLS 摺疊區用內插補的地方起伏），這一步把波浪抹平。
    if a.smooth_disp > 0:
        Ad = adjacency(Tw, nw); Ard = sparse.diags(1 / np.maximum(np.asarray(Ad.sum(1)).ravel(), 1)) @ Ad
        keep0 = np.linalg.norm(Dfix, axis=1) < 1e-6
        for _ in range(a.smooth_disp):
            Dn_ = Ard @ Dfix; mm_ = ~lock & ~keep0
            Dfix[mm_] = 0.5 * Dfix[mm_] + 0.5 * Dn_[mm_]
    if a.tangent != 1.0 or a.amount != 1.0 or a.smooth_disp > 0:
        dn_ = (Dfix * vert_normals(Vw0, Tw)).sum(1)[:, None] * vert_normals(Vw0, Tw)
        Dfix = (dn_ + a.tangent * (Dfix - dn_)) * a.amount
        Dfix, hist2, touched2 = fix_flips(Vw0, Dfix, Tw, lock, ring=a.ring, sweeps=a.sweeps, maxit=a.maxit, tag="倍率後 ")
        fl2, big2, _ = flips(Vw0, Vw0 + Dfix, Tw)
        info["scale"] = dict(amount=a.amount, tangent=a.tangent, smooth_disp=a.smooth_disp, flips_after_scale=hist2[0]["flips"], flips_after=int(fl2.sum()),
                             over60_after=int(big2.sum()), touched_verts=int(touched2.sum()))
        info["fix"]["flips_after"] = int(fl2.sum()); info["fix"]["over60_after"] = int(big2.sum())
    Vh_new = Vh + Dfix[wid]                  # 拆回原頂點：接縫兩邊同位移 → 不裂
    Vb_new = Vb.copy(); Vb_new[hidx] = Vh_new
    # ---- 量測 ----
    Nw0 = vert_normals(Vw0, Tw)
    Vgw = Vw0 + Dw; Vfw = Vw0 + Dfix
    mv = np.linalg.norm(Dw, axis=1) > 0.05
    core = mv & (smoothstep(cKDTree(Vw0[np.linalg.norm(Dw, axis=1) < 1e-4]).query(Vw0)[0] / 10.0) > 0.999)   # GLS 沒淡出的核心區
    e_gls = np.linalg.norm(Vfw - Vgw, axis=1)
    dn = (Dfix * Nw0).sum(1)
    mid = core & (np.abs(Vw0[:, 0]) < 0.5) & (Nw0[:, 1] > 0)
    def st(e, m):
        """距離 e 在 mask m 上的中位／P90／最大，加沿原法線 |中位|"""
        return dict(verts=int(m.sum()), med_mm=r3(np.median(e[m])), p90_mm=r3(np.percentile(e[m], 90)), max_mm=r3(e[m].max()),
                    normal_absmed_mm=r3(np.median(np.abs(((Vfw - Vgw) * Nw0).sum(1))[m])))
    info["vs_gls"] = dict(all_moved=st(e_gls, mv), core_not_faded=st(e_gls, core),
                          note="all_moved＝GLS 有動的頂點；core＝離 GLS 沒算的頂點 >10 mm（GLS 沒被淡出的地方）。距離＝同一頂點新舊位置差（3D），normal＝沿原法線")
    # 表面粗糙度：每頂點法線跟鄰點平均法線的夾角（度），核心區 P50／P90；越大越凹凸（看得出多邊形面、坑洞）
    Aw = adjacency(Tw, nw); dg_ = np.asarray(Aw.sum(1)).ravel()
    def rough(Vx):
        """粗糙度（MEASURES GA3）：頂點法線與鄰點平均法線夾角，核心區 P50／P90／P99"""
        Nx = vert_normals(Vx, Tw); Nm = (Aw @ Nx) / np.maximum(dg_, 1)[:, None]
        Nm /= np.maximum(np.linalg.norm(Nm, axis=1, keepdims=True), 1e-12)
        ang = np.degrees(np.arccos(np.clip((Nx * Nm).sum(1), -1, 1)))[core]
        return [r3(np.percentile(ang, 50)), r3(np.percentile(ang, 90)), r3(np.percentile(ang, 99))]
    info["roughness_deg_p50_p90_p99"] = dict(orig=rough(Vw0), gls_raw=rough(Vgw), new=rough(Vfw))
    # 表面距離（不管頂點有沒有沿表面滑動）：新臉頂點 → GLS 表面最近點；GLS 頂點 → 新臉表面最近點（核心區）
    okT = ~flips(Vw0, Vgw, Tw, area_min=0.0)[0]            # GLS 自己翻面的三角形不當表面
    d1 = closest_on_mesh(Vfw[core], Vgw, Tw[okT])[2]
    d2 = closest_on_mesh(Vgw[core], Vfw, Tw)[2]
    info["vs_gls"]["surface_core"] = dict(new_to_gls_med_mm=r3(np.median(d1)), new_to_gls_p90_mm=r3(np.percentile(d1, 90)), new_to_gls_max_mm=r3(d1.max()),
                                          gls_to_new_med_mm=r3(np.median(d2)), gls_to_new_p90_mm=r3(np.percentile(d2, 90)), gls_to_new_max_mm=r3(d2.max()))
    if aux is not None:
        eu = np.linalg.norm(Vw0 + aux["Dun"] - Vfw, axis=1)
        info["vs_gls_unfaded"] = st(eu, aux["valid"])
    info["midline"] = dict(note="中線＝x=0、朝前、GLS 核心區的頂點", verts=int(mid.sum()), z_range=[r3(Vw0[mid, 2].min()), r3(Vw0[mid, 2].max())] if mid.any() else None,
                           rms_normal_final_vs_gls_mm=r3(np.sqrt(((((Vfw - Vgw) * Nw0).sum(1)[mid]) ** 2).mean())) if mid.any() else None,
                           rms_gls_vs_orig_mm=r3(np.sqrt((np.linalg.norm(Dw[mid], axis=1) ** 2).mean())) if mid.any() else None, rms_final_vs_gls_mm=r3(np.sqrt((e_gls[mid] ** 2).mean())) if mid.any() else None,
                           max_final_vs_gls_mm=r3(e_gls[mid].max()) if mid.any() else None,
                           rms_final_vs_orig_mm=r3(np.sqrt((np.linalg.norm(Dfix[mid], axis=1) ** 2).mean())) if mid.any() else None)
    # 羽化：動到的範圍、從「大位移區」到 0 的過渡寬度
    D_abs = np.linalg.norm(Dfix, axis=1)
    still = cKDTree(Vw0[D_abs < 0.01])
    dist_to_still, _ = still.query(Vw0)
    band = (D_abs > 0.01)
    info["vs_orig"] = dict(moved_verts=int(band.sum()), normal_min_mm=r3(dn.min()), normal_max_mm=r3(dn.max()),
                           abs_med_mm=r3(np.median(D_abs[band])), abs_p90_mm=r3(np.percentile(D_abs[band], 90)), abs_max_mm=r3(D_abs.max()),
                           moved_x_range=[r3(Vw0[band, 0].min()), r3(Vw0[band, 0].max())],
                           moved_z_range_rel_zcut=[r3(Vw0[band, 2].min() - a.zcut), r3(Vw0[band, 2].max() - a.zcut)])
    # 過渡區：離「完全沒動的頂點」< 10 mm 的頂點，位移大小跟距離的關係
    edge = band & (dist_to_still < 10)
    grad = []
    for lo_, hi_ in ((0, 2), (2, 4), (4, 6), (6, 8), (8, 10), (10, 15), (15, 99)):
        m = band & (dist_to_still >= lo_) & (dist_to_still < hi_)
        grad.append(dict(dist=[lo_, hi_], n=int(m.sum()), abs_med_mm=r3(np.median(D_abs[m])) if m.any() else None))
    info["feather"] = dict(note="GLS 本身在選取區外 10 mm smoothstep 淡出（cube-fusion herov）；這裡量「離完全沒動頂點的距離」分段的位移中位數",
                           bands=grad, edge_verts_lt10mm=int(edge.sum()))
    # 位移梯度（每條邊 |ΔD|/邊長），看有沒有尖刺
    A = adjacency(Tw, nw).tocoo(); ee = A.row < A.col
    el = np.linalg.norm(Vw0[A.row[ee]] - Vw0[A.col[ee]], axis=1)
    gr0 = np.linalg.norm(Dw[A.row[ee]] - Dw[A.col[ee]], axis=1) / np.maximum(el, 1e-6)
    gr1 = np.linalg.norm(Dfix[A.row[ee]] - Dfix[A.col[ee]], axis=1) / np.maximum(el, 1e-6)
    info["disp_gradient"] = dict(p99_before=r3(np.percentile(gr0, 99)), max_before=r3(gr0.max()), p99_after=r3(np.percentile(gr1, 99)), max_after=r3(gr1.max()))
    # ---- 配件 ----
    # 睫毛、eyeocc、淚線、頭髮、領口是獨立網格，臉動了它們不動就會浮起來或被皮膚吞掉。
    # 做法：每個附件頂點找「原頭皮」最近三角形（重心座標）取最終位移；≤ near mm 全跟、near～far 線性變弱、更遠不動
    # （頭髮後半、衣服下擺離臉遠，不該被拉）。用最近三角形不用最近頂點：唇、眼瞼上下很近，最近頂點會抓錯邊。
    tri_b = Tw  # 原頭皮焊接網格
    acc = {}; newV = {bk: Vb_new}
    for name, m in ms.items():
        if name == bk: continue
        V = m["V"]
        if V[:, 2].max() < a.zcut: continue
        t, B, d = closest_on_mesh(V, Vw0, tri_b)
        if d.min() > a.far: continue
        Dacc = interp(tri_b, t, B, Dfix)
        if name.lower().endswith("eyes"):
            # 眼球：左右各一顆整顆平移（變形會讓虹膜／角膜歪掉）。起點＝眼球半徑＋5 mm 內頭皮的平均位移，
            #   再在 ±4 mm 內找「眼瞼穿入眼球的總深度不比原本多」又最接近起點的平移。
            #   已知限制：主角找不到比原本淺的位置（左眼朝前眼瞼最深 0.78 → 2.39 mm），工具不縮眼球、只記錄。
            Vn = V.copy(); sides = []
            for sgn in (-1, 1):
                sm = np.sign(V[:, 0]) == sgn
                if not sm.any(): continue
                c, r = fit_sphere(V[sm])
                near = np.linalg.norm(Vw0 - c, axis=1) < r + 5
                t0 = Dfix[near].mean(0) if near.any() else np.zeros(3)
                # 眼瞼不能比原本更「穿進」眼球：在 t0 附近 ±4 mm（0.5 mm 格）找穿入深度總和最小、且離 t0 最近的平移
                loc = np.linalg.norm(Vw0 - c, axis=1) < r + 6
                def pen(Vs, cc):
                    """每個頭皮頂點穿進眼球球面（半徑 r，留 0.2 mm）的深度 mm"""
                    d_ = r - 0.2 - np.linalg.norm(Vs - cc, axis=1); return np.maximum(d_, 0)
                base_pen = pen(Vw0[loc], c)
                locf = loc & (Nw0[:, 1] > 0.3)          # 朝前、看得到的皮膚（眼瞼外面）
                g = np.arange(-4, 4.01, 0.5); best = None
                for dx in g:
                    for dy in g:
                        for dz in g:
                            tt = t0 + np.array([dx, dy, dz])
                            pp = pen(Vfw[loc], c + tt)
                            sc = (max(pp.sum() - base_pen.sum(), 0), np.linalg.norm(tt - t0))
                            if best is None or sc < best[0]: best = (sc, tt)
                tvec = best[1]
                Vn[sm] = V[sm] + tvec
                # 眼瞼穿進眼球的頂點數（前後）
                fit_res = np.abs(np.linalg.norm(V[sm] - c, axis=1) - r)
                inside0 = int((np.linalg.norm(Vw0 - c, axis=1) < r - 0.2).sum())
                inside1 = int((np.linalg.norm(Vfw - (c + tvec), axis=1) < r - 0.2).sum())
                inside_g = int((np.linalg.norm(Vgw - (c + tvec), axis=1) < r - 0.2).sum())
                sides.append(dict(side="L" if sgn > 0 else "R", center=[r3(x) for x in c], radius_mm=r3(r), sphere_fit_res_p90_mm=r3(np.percentile(fit_res, 90)),
                                  shift_mm=[r3(x) for x in tvec], shift_skin_avg_mm=[r3(x) for x in t0],
                                  pen_sum_before_mm=r3(base_pen.sum()), pen_max_before_mm=r3(base_pen.max()),
                                  pen_sum_after_mm=r3(pen(Vfw[loc], c + tvec).sum()), pen_max_after_mm=r3(pen(Vfw[loc], c + tvec).max()),
                                  pen_sum_if_skin_avg_mm=r3(pen(Vfw[loc], c + t0).sum()),
                                  front_skin_pen_before=[int((pen(Vw0[locf], c) > 0).sum()), r3(pen(Vw0[locf], c).max())],
                                  front_skin_pen_after=[int((pen(Vfw[locf], c + tvec) > 0).sum()), r3(pen(Vfw[locf], c + tvec).max())],
                                  skin_inside_ball_before=inside0, after=inside1, gls_raw_with_same_shift=inside_g))
            acc[name] = dict(kind="eyes_rigid", sides=sides)
        else:
            w = np.clip((a.far - d) / (a.far - a.near), 0, 1)
            Vn = V + w[:, None] * Dacc
            dd = np.linalg.norm(Vn - V, axis=1)
            acc[name] = dict(kind="follow_skin", verts=len(V), follow_full=int((w >= 1).sum()), follow_part=int(((w > 0) & (w < 1)).sum()),
                             shift_med_mm=r3(np.median(dd[dd > 1e-3])) if (dd > 1e-3).any() else 0, shift_max_mm=r3(dd.max()))
        if np.abs(Vn - V).max() > 1e-6: newV[name] = Vn
    info["accessories"] = acc
    for name, Vn in newV.items():
        G.set_positions(ms[name], Vn)
    plot_data = dict(Vw0=Vw0, Tw=Tw, Dw=Dw, Dfix=Dfix, fl0=fl0, Nw0=Nw0, mid=mid)
    return G, ms, newV, info, plot_data


def apply_mobile(mpath, ms_full, newV_full, a):
    """手機版（減面版，頂點、拓樸跟桌機版不同；主角頭頸 2790 vs 6360）：
       每個頂點找桌機版同名節點「原網格」最近三角形（重心座標）→ 內插桌機版「最終」位移，再對手機頭頸焊接、修翻面。
       為什麼不在手機網格上重跑 lap：GLS npz 只有桌機頂點；而且這樣兩個版本的臉形一致（新手機臉到新桌機臉表面 P90 0.13 mm）。
       主角手機版投過去後只有 1 個翻面（三角形大、比較不會摺），修到 0 動 95 頂點。回傳 (GLB 物件, 每節點數字)。"""
    G = GLB(mpath); ms = G.meshes(); info = {}
    for name, m in ms.items():
        if name not in newV_full or name not in ms_full: continue
        F = ms_full[name]; Df = newV_full[name] - F["V"]
        t, B, d = closest_on_mesh(m["V"], F["V"], F["T"])
        Dm = interp(F["T"], t, B, Df)
        Vn = m["V"] + Dm
        it = dict(verts=len(Vn), map_dist_p90_mm=r3(np.percentile(d, 90)), map_dist_max_mm=r3(d.max()))
        if name.lower().endswith("body"):
            # 手機身體：同樣焊接（接縫兩邊各自投影可能差一點）→ 檢查／修翻面
            hidx, Th = head_index(m["V"], m["T"], a.zcut)
            wid, Vw0 = weld(m["V"][hidx]); nw = len(Vw0)
            cnt = np.bincount(wid, minlength=nw)
            Dw = np.zeros((nw, 3)); np.add.at(Dw, wid, Dm[hidx]); Dw /= cnt[:, None]
            li = -np.ones(len(m["V"]), int); li[hidx] = np.arange(len(hidx))
            Tw = wid[li[Th]]; Tw = Tw[(Tw[:, 0] != Tw[:, 1]) & (Tw[:, 1] != Tw[:, 2]) & (Tw[:, 0] != Tw[:, 2])]
            fl0, big0, _ = flips(Vw0, Vw0 + Dw, Tw)
            lock = Vw0[:, 2] < a.zcut + 40
            Dfix, hist, touched = fix_flips(Vw0, Dw, Tw, lock, ring=a.ring, sweeps=a.sweeps, maxit=a.maxit, tag="手機版 ")
            fl1, big1, _ = flips(Vw0, Vw0 + Dfix, Tw)
            Vn[hidx] = m["V"][hidx] + Dfix[wid]
            # 跟桌機最終表面的距離（一致性）
            Ff = newV_full[name]
            _, _, dcons = closest_on_mesh(Vn[hidx], Ff, F["T"])
            it.update(head_verts=len(hidx), flips_before=int(fl0.sum()), over60_before=int(big0.sum()), flips_after=int(fl1.sum()),
                      over60_after=int(big1.sum()), touched_verts=int(touched.sum()), iterations=len(hist) - 1,
                      dist_to_full_final_p90_mm=r3(np.percentile(dcons, 90)), dist_to_full_final_max_mm=r3(dcons.max()),
                      dist_to_full_orig_p90_mm=r3(np.percentile(closest_on_mesh(m["V"][hidx], F["V"], F["T"])[2], 90)))
        G.set_positions(m, Vn); info[name] = it
    return G, info


def r3(x):
    """json 用：轉 float 取 3 位小數"""
    return round(float(x), 3)


def plot_diff(pd, info, path, title):
    """差異圖（matplotlib，正面投影 x–z）：①新−原（沿原法線）②新−GLS（同頂點 3D）③GLS 原始翻面位置 ④中線側面剖線"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.tri as mtri
    for f in ("Microsoft JhengHei", "Noto Sans CJK TC", "Noto Sans CJK JP"):
        matplotlib.rcParams["font.sans-serif"] = [f] + matplotlib.rcParams["font.sans-serif"]
    matplotlib.rcParams["axes.unicode_minus"] = False
    import warnings; warnings.filterwarnings("ignore", message="Glyph")
    V, T = pd["Vw0"], pd["Tw"]
    front = (face_normals(V, T)[:, 1] > 0) & (V[T][:, :, 2].min(1) > V[:, 2].max() - 270)
    Tf = T[front]
    tri = mtri.Triangulation(V[:, 0], V[:, 2], Tf)
    dn = (pd["Dfix"] * pd["Nw0"]).sum(1)
    eg = np.linalg.norm(pd["Dfix"] - pd["Dw"], axis=1)
    fig, ax = plt.subplots(1, 4, figsize=(20, 6.4))
    lim = max(2.0, np.percentile(np.abs(dn), 99.5))
    h = ax[0].tripcolor(tri, dn, cmap="RdBu_r", vmin=-lim, vmax=lim, shading="gouraud"); fig.colorbar(h, ax=ax[0], shrink=0.7, label="mm")
    ax[0].set_title("新臉 − 原主角（沿法線，紅＝往外）")
    h = ax[1].tripcolor(tri, eg, cmap="magma", vmin=0, vmax=max(0.5, np.percentile(eg, 99.9)), shading="gouraud"); fig.colorbar(h, ax=ax[1], shrink=0.7, label="mm")
    ax[1].set_title("新臉 − GLS（同一頂點 3D 差，含沿表面滑動）")
    ax[2].triplot(tri, lw=0.15, color="#999999")
    fl = pd["fl0"] & front
    if fl.any():
        C = V[T[fl]].mean(1); ax[2].scatter(C[:, 0], C[:, 2], s=6, c="red")
    ax[2].set_title("GLS 原始翻面三角形（紅點，%d 個；最終 %d）" % (info["fix"]["flips_before"], info["fix"]["flips_after"]))
    for x in ax[:3]:
        x.set_aspect("equal"); x.set_xlim(-85, 85); x.set_ylim(V[:, 2].max() - 270, V[:, 2].max() + 5); x.set_xticks([]); x.set_yticks([])
    # 中線側面剖線
    m = (np.abs(V[:, 0]) < 0.5) & (pd["Nw0"][:, 1] > 0)
    o = np.argsort(V[m, 2])
    for P, lab, c in ((V, "原主角", "#888"), (V + pd["Dw"], "GLS 結果", "#1f77b4"), (V + pd["Dfix"], "新臉（修翻面後）", "#d62728")):
        ax[3].plot(P[m][o, 1], P[m][o, 2], ".-" if lab != "原主角" else "-", ms=2, lw=1, label=lab, color=c)
    ax[3].set_aspect("equal"); ax[3].legend(loc="lower left"); ax[3].set_title("中線剖面（側面，右＝前）"); ax[3].grid(alpha=0.3)
    fig.suptitle(title); fig.tight_layout()
    fig.savefig(path, dpi=110); plt.close(fig)


def cmd_apply(a):
    """apply 子指令：桌機＋手機版換臉、寫 GLB、驗證、量測 json、差異圖"""
    glb = os.path.join(CH, a.glb or a.id + ".glb")
    gls = a.gls if os.path.isabs(a.gls) else os.path.join(CH, a.gls)
    out_dir = os.path.join(CH, a.out); os.makedirs(out_dir, exist_ok=True)
    G, ms, newV, info, pd = apply_full(glb, gls, a)
    out_glb = os.path.join(CH, a.id + a.suffix + ".glb")
    G.save(out_glb)
    meta = dict(tool="src/face_gls_apply.py", id=a.id, gls=os.path.relpath(gls, CH).replace("\\", "/"), base_glb=git_state(glb),
                out_glb=os.path.relpath(out_glb, CH).replace("\\", "/"), params=vars(a), full=info)
    mob = None if a.mobile == "none" else os.path.join(CH, a.mobile or a.id + "_m.glb")
    if mob and os.path.exists(mob):
        Gm, minfo = apply_mobile(mob, ms, newV, a)
        out_m = os.path.join(CH, a.id + a.suffix + "_m.glb"); Gm.save(out_m)
        meta.update(base_glb_m=git_state(mob), out_glb_m=os.path.relpath(out_m, CH).replace("\\", "/"), mobile=minfo)
    # 再讀一次輸出檔驗證：拓樸、UV、權重沒變；位置＝預期
    meta["verify"] = verify(glb, out_glb, newV)
    if mob and os.path.exists(mob):
        meta["verify_m"] = verify(mob, os.path.join(CH, a.id + a.suffix + "_m.glb"), None)
    js = os.path.join(out_dir, a.id + a.suffix + "_measure.json")
    json.dump(meta, open(js, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=lambda x: x.tolist() if hasattr(x, "tolist") else str(x))
    plot_diff(pd, info, os.path.join(out_dir, a.id + a.suffix + "_diff.png"), "%s：GLS 臉形換進主角（%s）" % (a.id, os.path.basename(gls)))
    print("存", out_glb, js)
    print(json.dumps({k: info[k] for k in ("flips_after_fit", "fix", "vs_gls", "midline", "vs_orig", "disp_gradient")}, ensure_ascii=False, default=str)[:3000])


def verify(src, dst, newV):
    """重讀輸出 GLB 跟底 GLB 比：被改的 accessor 必須都是 POSITION／NORMAL；skins、animations 完全相同；位置寫回誤差"""
    A = GLB(src); B = GLB(dst)
    res = dict(size_src=os.path.getsize(src), size_dst=os.path.getsize(dst))
    same_other = True
    for i, (aa, bb) in enumerate(zip(A.js["accessors"], B.js["accessors"])):
        if "bufferView" not in aa: continue
        x = A.get(i); y = B.get(i)
        if x.shape != y.shape: same_other = False; continue
        if not np.array_equal(x, y):
            res.setdefault("changed_accessors", []).append(i)
    # 被改的 accessor 都應該是 POSITION／NORMAL
    pn = set()
    for me in A.js["meshes"]:
        for pr in me["primitives"]:
            pn.add(pr["attributes"]["POSITION"])
            if "NORMAL" in pr["attributes"]: pn.add(pr["attributes"]["NORMAL"])
    ch = set(res.get("changed_accessors", []))
    res["only_position_normal_changed"] = bool(ch <= pn) and same_other
    res["animations_same"] = A.js.get("animations") == B.js.get("animations")
    res["skins_same"] = A.js.get("skins") == B.js.get("skins")
    if newV is not None:
        mb = B.meshes(); err = 0.0
        for k, v in newV.items(): err = max(err, float(np.abs(mb[k]["V"] - v).max()))
        res["position_roundtrip_err_mm"] = r3(err)
    return res


# ---------------------------------------------------------------------------------------------
# 算圖對照
# ---------------------------------------------------------------------------------------------
def _rows(a):
    """對照圖的列：原主角＋--rows 列出的後綴（逗號分隔，預設＝--suffix）。列名＝後綴去掉底線（_gls50 → gls50），原主角＝orig"""
    sufs = [x for x in (a.rows or a.suffix).split(",") if x]
    # 2026-12-14：其他人物（face_c2f_npc.py）也用這個 compose → 第一列名稱主角以外寫「原本」
    return [("orig", os.path.join(CH, a.glb or a.id + ".glb"), "%s\n（%s.glb）" % ("原主角" if a.id == "01-hero" else "原本", a.id))] + \
           [(x.lstrip("_"), os.path.join(CH, a.id + x + ".glb"), "%s\n（%s%s.glb）" % (ROWLAB.get(x, x.lstrip("_")), a.id, x)) for x in sufs]


ROWLAB = {"_gls": "GLS 100%", "_gls50": "GLS 50%", "_c2fh2": "半臉鏡像 L2"}


def cmd_render(a):
    """render 子指令：寫 jobs.json，呼叫 face_skin_render.py（Blender 4.2 Cycles；固定鏡頭／燈；主角自帶膚色貼圖＋SSS）。
       列＝_rows(a)；skin/gls__<列名>__<視角>.png 已經有的列不重算（例：已有 orig、gls，只要算 gls50）。
       筆電上一定包 LOCAL_RUN（記憶體 < 3 GB 會砍掉、6 執行緒）；1000 px／128 samples 每張約 3.5 分鐘。"""
    out_dir = os.path.join(CH, a.out, "skin"); os.makedirs(out_dir, exist_ok=True)
    rows = [r for r in _rows(a) if not all(os.path.exists(os.path.join(out_dir, "gls__%s__%s.png" % (r[0], v))) for v in ("front", "q34", "side"))]
    if not rows:
        print("全部列都已經算過"); return
    jobs = dict(hero=_rows(a)[0][1], jobs=[dict(key="gls", rows=[dict(name=n, kind="hero", path=pth, skin="tex") for n, pth, _ in rows])])
    jp = os.path.join(out_dir, "jobs.json"); json.dump(jobs, open(jp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    env = dict(os.environ)
    for k, v in (("FS_VT", "Standard"), ("FS_EXPO", "-1"), ("FS_RES", "1000"), ("FS_SAMPLES", "128"), ("FS_THREADS", "6")):
        env.setdefault(k, v)
    cmd = [a.blender, "-b", "--python", os.path.join(SRC, "face_skin_render.py"), "--", jp, out_dir]
    if os.path.exists(LOCAL_RUN) and not a.no_guard:
        cmd = [sys.executable, LOCAL_RUN] + cmd               # 筆電防閃退閘門（記憶體／CPU／執行緒限制）
    print(" ".join(cmd), flush=True)
    sys.exit(subprocess.run(cmd, env=env).returncode)


def cmd_compose(a):
    """compose 子指令：
       ① <id><第一個後綴>_compare.jpg：每列一個版本（原主角＋--rows），欄＝正面／3/4／側面（整顆頭）
       ② <id><第一個後綴>_closeup.jpg：同樣的列，欄＝正面、3/4 的眼鼻近拍（1000 px 原圖直接裁切放大，不重算圖）"""
    from PIL import Image, ImageDraw, ImageFont
    src = os.path.join(CH, a.out, "skin")
    def font(n):
        """中文字型（微軟正黑體；DGX 用 Noto CJK）"""
        for f in (r"C:\Windows\Fonts\msjhbd.ttc", r"C:\Windows\Fonts\msjh.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"):
            if os.path.exists(f): return ImageFont.truetype(f, n)
        return ImageFont.load_default()
    def tile(r, v, S, box=None):
        """一格：skin/gls__<列>__<視角>.png（透明背景）→ 灰底；box＝裁切範圍（比例）"""
        im = Image.open(os.path.join(src, "gls__%s__%s.png" % (r, v))).convert("RGBA")
        if box: w, h = im.size; im = im.crop((int(box[0] * w), int(box[1] * h), int(box[2] * w), int(box[3] * h)))
        im = im.resize((S, int(S * im.size[1] / im.size[0])), Image.LANCZOS)
        b = Image.new("RGB", im.size, BG); b.paste(im, mask=im.split()[3]); return b
    L, TOP = 210, 46; BG = (186, 186, 188)
    rows = _rows(a); first = (a.rows or a.suffix).split(",")[0]
    for kind, views, S in (("compare", (("front", "正面", None), ("q34", "3/4", None), ("side", "側面", None)), 520),
                           ("closeup", (("front", "正面 眼鼻近拍", (0.30, 0.38, 0.70, 0.72)), ("q34", "3/4 眼鼻近拍", (0.28, 0.38, 0.68, 0.72))), 640)):
        Hs = tile(rows[0][0], views[0][0], S, views[0][2]).size[1]
        W = Image.new("RGB", (L + S * len(views), TOP + Hs * len(rows)), BG); d = ImageDraw.Draw(W)
        for j, (v, vl, _) in enumerate(views):
            d.text((L + j * S + 12, 8), vl, fill=(20, 20, 20), font=font(26))
        for i, (r, _, rl) in enumerate(rows):
            d.multiline_text((12, TOP + i * Hs + Hs // 2 - 40), rl, fill=(20, 20, 20), font=font(22), spacing=8)
            for j, (v, _, box) in enumerate(views):
                W.paste(tile(r, v, S, box), (L + j * S, TOP + i * Hs))
        p = os.path.join(CH, a.out, (a.name or a.id + first) + "_%s.jpg" % kind); W.save(p, quality=90); print("存", p)


def main():
    """命令列入口；參數預設值的由來見檔頭「參數與預設值的由來」"""
    ap = argparse.ArgumentParser(description="把臉形結果（GLS 等）換進人物 GLB")
    ap.add_argument("cmd", choices=["apply", "render", "compose"])
    ap.add_argument("--id", default="01-hero")
    ap.add_argument("--gls", default="face_more/cube-fusion/hero_vgls.npz")
    ap.add_argument("--glb", default=None, help="底 GLB（預設 <id>.glb，相對 assets/models/chars）")
    ap.add_argument("--mobile", default=None, help="手機版底 GLB（預設 <id>_m.glb；none＝不做）")
    ap.add_argument("--suffix", default="_gls")
    ap.add_argument("--out", default="face_gls")
    ap.add_argument("--zcut", type=float, default=1337.5, help="頭頸範圍：z（mm）大於這個（主角＝瞳孔 1597.5 − 260）")
    ap.add_argument("--max_ring", type=int, default=99, help="修翻面範圍最多擴幾圈（face_coarse2fine 的結果用 4：整臉都有位移，擴太大會抹掉形狀）")
    ap.add_argument("--ring", type=int, default=1); ap.add_argument("--sweeps", type=int, default=8); ap.add_argument("--maxit", type=int, default=60)
    ap.add_argument("--mode", default="lap", choices=["lap", "fit", "raw"], help="lap＝拉普拉斯曲面編輯＋點到平面 ICP（預設）；fit＝位移場加權平滑擬合；raw＝直接用 GLS 位移只修翻面")
    ap.add_argument("--amount", type=float, default=1.0, help="最終位移倍率（0.5＝半量；乘完再修翻面，附件／眼球／手機版同步）")
    ap.add_argument("--smooth_disp", type=int, default=0, help="最終位移場全臉拉普拉斯平滑次數（抹掉鼻翼波浪）")
    ap.add_argument("--tangent", type=float, default=1.0, help="位移切向（沿表面滑動）部分的倍率；0＝只沿原法線（避免貼圖跟著滑）")
    ap.add_argument("--mu", type=float, default=0.05, help="lap：切向拉住（避免整片滑走）")
    ap.add_argument("--w_bad", type=float, default=0.01, help="lap：GLS 翻面三角形頂點的資料權重")
    ap.add_argument("--w_outer", type=float, default=1000.0, help="lap：外圍（GLS 沒動）頂點的釘住權重")
    ap.add_argument("--bad_ring", type=int, default=2, help="lap：GLS 翻面頂點往外擴幾圈也算不可靠")
    ap.add_argument("--icp", type=int, default=4, help="lap：第一回合 ICP 輪數（之後每回合 2 輪）")
    ap.add_argument("--rounds", type=int, default=6, help="lap：翻面處加硬的回合上限")
    ap.add_argument("--stiff_mul", type=float, default=2.0, help="lap：每回合翻面處（＋1 圈）拉普拉斯權重乘幾倍")
    ap.add_argument("--lam", type=float, default=2.0, help="擬合的拉普拉斯正則化權重")
    ap.add_argument("--field", default="scalar", choices=["scalar", "vector"], help="擬合沿法線位移量（scalar）或 3D 位移向量（vector）")
    ap.add_argument("--lam_bad", type=float, default=0.0, help="GLS 自己翻面附近的正則化權重（0＝跟 --lam 一樣）")
    ap.add_argument("--huber", type=float, default=3.0, help="Huber 去離群門檻 mm")
    ap.add_argument("--irls", type=int, default=4)
    ap.add_argument("--feather", type=float, default=10.0, help="外圍羽化寬度 mm（GLS 原本也是 10）")
    ap.add_argument("--near", type=float, default=8.0); ap.add_argument("--far", type=float, default=25.0)
    ap.add_argument("--rows", default=None, help="render／compose：要比較的後綴，逗號分隔（例 _gls50,_gls）；預設＝--suffix")
    ap.add_argument("--name", default=None, help="compose 輸出檔名前綴（預設 <id><第一個後綴>；例 01-hero_c2f_evolution）")
    ap.add_argument("--blender", default=BLENDER)
    ap.add_argument("--no_guard", action="store_true", help="render 不包 local_run.py（只在 DGX／不是筆電時用）")
    a = ap.parse_args()
    dict(apply=cmd_apply, render=cmd_render, compose=cmd_compose)[a.cmd](a)


if __name__ == "__main__":
    main()
