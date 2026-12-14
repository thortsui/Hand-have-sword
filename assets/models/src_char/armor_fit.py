# -*- coding: utf-8 -*-
# =====================================================================================================
# armor_fit.py — 盔甲貼合檢查＋修正工具（2026-12-14 建）
# =====================================================================================================
# 【目的】
#   使用者規則：「大部分人體如果有穿盔甲的話，是盔甲包覆在身體外，所以要比較寬一點」。
#   這支程式檢查（audit）並修正（fix）所有穿盔甲的人體模型（人物 assets/models/chars/*.glb、人形怪物 assets/models/*.glb），
#   讓盔甲確實包在身體外面：有厚度、有內襯空間、不穿進身體、比身體寬、甲片不懸空。
#   規則表（門檻、哪個模型哪些零件是盔甲）在同資料夾 armor_rules.json，之後建模時 import 這支或讀那個 JSON 調用。
#
# 【用法】（一般 Python 3＋numpy＋scipy；不需要 Blender，筆電幾秒～一分鐘）
#   python assets/models/src_char/armor_fit.py audit <模型 id 或 glb 路徑> [--anim N] [--json 輸出.json]
#   python assets/models/src_char/armor_fit.py fix   <模型 id 或 glb 路徑> [--out 輸出.glb] [--anim N] [--json 輸出.json]
#   python assets/models/src_char/armor_fit.py all   [--anim N] [--json 輸出.json]      # 規則表裡所有模型：修前 audit → fix → 修後 audit
#   模型 id＝armor_rules.json 的 models 鍵（例 13-guard、20-coop-warrior、knight、skeleton）。
#   --anim N：每段動畫抽 N 格檢查穿模（人物＝GLB 內的骨架動畫；人形怪物＝anat_rom.py 照抄的 glbmon 程序動畫）。預設 6。
#   fix 一律另存（預設 <原檔名>_armor.glb；人物另外把同樣的頂點修改套到 <id>_m.glb → <id>_m_armor.glb），絕不覆蓋原檔。
#
# 【量法】
#   有向距離 d：盔甲頂點到「身體表面」最近點的距離，帶正負號（沿最近三角形的面法線：外面＝正、穿進身體＝負）。
#     最近點是精確的點到三角形距離（Ericson《Real-Time Collision Detection》5.1.5），候選三角形用 KD 樹找最近的 24 個三角形中心。
#   身體表面（ref）：人物＝皮膚 body 網格；皮膚在那裡被刪掉（衣服下面常刪）→ 改用內層衣物（gambeson、褲子），這時內襯已經是那層衣服，門檻只要求不穿進去。
#     人形怪物 knight＝身體 skin_* 本身就塗成胸甲／鎖子甲（見 humanoid_cfg/knight.json），所以 knight 的配件（肩甲、膝甲、護手、頭盔…）是「甲疊甲」，
#     ref＝skin_*，門檻＝甲疊甲（不能穿進下層甲片，留至少一片甲的厚度）；另外 knight 身體本身相對「裸身體」的加寬倍數從 knight.json 的 ops 讀（寬度比）。
#   內面／外面：盔甲頂點法線跟身體法線反向（點積 < 0）＝貼身那一面（內面），否則外面。
#     內面要 d ≥ 內襯（liner）；外面要 d ≥ 內襯＋甲厚（shell）。單面網格（只有外面）就是外面門檻。
#   懸空：一個甲片所有頂點到「身體＋其他甲片＋內層衣物」的最近距離 > float_m（3 cm）＝沒接觸也沒綁帶 → 懸空。
#   寬度比：用骨頭位置切片（肩、胸、腰＝軀幹高度帶的左右寬；上臂、前臂、大腿、小腿＝繞骨軸的平均半徑），盔甲（含內層）外輪廓 ÷ 身體。
#
# 【修正（fix）】
#   1. 盔甲往外推：每個不夠的頂點要補 need−d（沿身體法線）。為了「平滑、保持形狀」：位移場在每個甲片上用空間高斯核（半徑 2.5 cm）平滑，
#      再跟「必要位移」取大，反覆 8 次 → 內外兩面位移幾乎一樣（甲片厚度不變）、甲片不會被擠皺。成對的左右甲片（_l／_r）最後做左右鏡像對稱。
#   2. 身體往內收（只限被盔甲完全蓋住的部位）：內層頂點（皮膚、gambeson…）跑到盔甲內面外面 → 往內收到盔甲內面下方 2 mm。
#      「完全蓋住」＝最近的盔甲點離該甲片邊界頂點 ≥ 1.5 cm（不是在甲片邊緣），而且距離 < 4 cm。邊緣附近不收（會露出縫）。
#   3. 蒙皮（有骨架的人物）：被推動的盔甲頂點，權重改成「最近 3 個皮膚頂點權重的距離加權平均」（合併後取前 4 大、正規化）。
#      之後抽動畫格比較：該甲片在動畫中的穿透比例沒有變好就退回原本的權重（保持原作者的權重）。
#   4. 法線不動（位移平滑、近似平移，法線幾乎不變）。POSITION 的 min/max 會更新。
#
# 【門檻與現實來源】（數字寫在 armor_rules.json；這裡是理由）
#   板甲鋼板厚 1～2 mm（胸甲中央可到 2～3 mm，16 世紀後期最厚約 6 mm）：A. Williams《The Knight and the Blast Furnace》(2003)；
#     Williams 會議論文〈What can scientific analysis tell us about the effectiveness of medieval arms and armour〉（wratislavia.antiqua.uwr.edu.pl）；
#     現代複製品多用 1.2～1.6 mm（18～16 號）鋼板（journals.iaepan.pl 斯洛維尼亞博物館論文）。
#   內襯（gambeson／arming doublet）：歷史上 18～30 層亞麻；現代複製品約 1～1.2 cm（Wikipedia "Gambeson"；armstreet、battlemerchant 商品規格）。
#     → 門檻取 1.0 cm（下限；厚的 jack 到 2.5 cm）。
#   鎖子甲：鉚接環線徑 1.0～1.6 mm、內徑 8～10 mm，環交疊後整片厚約 3 mm；下面一定穿內襯（10 層以上的 jack 要配鎖子甲）。
#   皮甲（cuir bouilli／護腕）：13～15 oz 皮革約 5～6 mm，Williams 測試用 5 mm；一般護腕 3～6 mm → 甲厚 4 mm、直接綁在袖子上（內襯 0）。
#   頭盔：鋼 1.5～2 mm＋內襯帽（arming cap）約 1 cm。
#   肩甲、胸甲跟身體之間要有空間：肩甲要讓手臂抬起時肩頭不頂到（甲片疊在上臂甲外面，上緣懸在肩上 1～3 cm），
#     胸甲在腋下要留開口（腋下是鎖子甲或 voider 補），肘、膝用 couter／poleyn 單片杯狀甲＋上下 lames 互相疊（上片蓋下片、像屋瓦往下疊）。
#   盔甲穿上後的加寬：每邊＝內襯＋甲厚＋空隙 ≈ 1.2～3 cm → 肩寬 +4～8 cm（含肩甲）、胸厚 +3～5 cm、腰圍 +8～15 cm（周長）；
#     肢體半徑 +1.2～2 cm。（由上面的厚度推算；美軍 Natick 研究 NATICK/TR-14/019「encumbered soldier」說明穿甲後的尺寸要另外量、不能用裸身尺寸）
#   Askew, Formenti, Minetti, "Limitations imposed by wearing armour on Medieval soldiers' locomotor performance", Proc. R. Soc. B 279:640-644 (2012)
#     （全身甲 30～50 kg、走路耗能約 2 倍 → 甲片要貼身但不能卡關節）。
#
# 【失敗做法（不要再試）】
#   - 整片甲片沿法線等距 offset：曲率大的地方（肩甲邊緣、膝甲杯緣）會自交、翻面。→ 改成「必要位移＋空間平滑」。
#   - 只看頂點到最近「身體頂點」的距離：低面數怪物三角形邊長 5～10 cm，頂點距離會高估 3～5 cm、正負號也錯。→ 改用精確點到三角形。
#   - 用皮膚當唯一參考：人物衣服下面的皮膚常被刪掉（省面數），最近皮膚點在 10 cm 外 → 看起來「間隙很大」其實是穿進 gambeson。→ 皮膚太遠時改用內層衣物。
#   - 盔甲權重一律抄最近皮膚：剛性甲片（胸甲）會跟著皮膚皺。→ 只在動畫穿模有改善時才採用；左右成對的甲片一起換或一起不換（不然左右不對稱）。
#   - 全部甲片共用同一組內層：20 戰士的 gambeson 是長外套、下襬蓋過膝蓋，膝甲被當成「穿進 gambeson」一路往外推，推了 16 cm。
#     → 規則表 pieces 可以指定自己的 under（膝甲＝褲子＋靴子）；另外每個甲片累計位移上限＝第一次量到的最大不足量＋1 cm。
#   - 推出步驟第二次呼叫時，左右對稱從「原始頂點＋這次位移」重算 → 把第一次推的量丟掉（戰士修完幾乎沒變）。→ 對稱要疊在這次呼叫開始時的位置上。
#   - 內層往內收只看「離甲片開放邊界多遠」判斷蓋住：封閉的厚甲片沒有開放邊界 → 改用射線（內層頂點往身體裡射，打到甲片外面＝穿出）。
# =====================================================================================================
import sys, os, json, math, re, struct, argparse, copy
import numpy as np
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
RULES_PATH = os.path.join(HERE, 'armor_rules.json')
sys.path.insert(0, os.path.join(ROOT, 'assets', 'models', 'src_monsters'))

# ---------------------------------------------------------------------------------------------
# GLB 讀寫（只改既有 accessor 的內容，結構、大小都不變 → 安全）
# ---------------------------------------------------------------------------------------------
CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}

class Glb:
    """GLB 檔：j＝JSON、bin＝二進位區（bytearray，可改）。"""
    def __init__(self, path):
        b = open(path, 'rb').read(); self.path = path
        n = struct.unpack('<I', b[12:16])[0]
        self.j = json.loads(b[20:20 + n])
        bl = struct.unpack('<I', b[20 + n:24 + n])[0]
        self.bin = bytearray(b[28 + n:28 + n + bl])

    def _loc(self, ai):
        a = self.j['accessors'][ai]; bv = self.j['bufferViews'][a['bufferView']]
        dt = np.dtype(CT[a['componentType']]); nc = NC[a['type']]
        off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
        stride = bv.get('byteStride', 0) or dt.itemsize * nc
        return a, dt, nc, off, stride

    def acc(self, ai):
        """讀 accessor → numpy（count×nc；正規化整數權重會轉成 0～1 浮點）。"""
        a, dt, nc, off, stride = self._loc(ai)
        if a.get('sparse'): raise ValueError('不支援 sparse accessor')
        cnt = a['count']; it = dt.itemsize * nc
        if stride == it:
            arr = np.frombuffer(bytes(self.bin[off:off + cnt * it]), dt).reshape(cnt, nc)
        else:
            arr = np.stack([np.frombuffer(bytes(self.bin[off + k * stride: off + k * stride + it]), dt) for k in range(cnt)])
        arr = arr.astype(np.float64) if dt == np.float32 else arr.copy()
        if a.get('normalized') and dt != np.float32:
            arr = arr.astype(np.float64) / np.iinfo(dt).max
        return arr

    def set_acc(self, ai, arr):
        """把 numpy 寫回 accessor（同大小、同型別）。POSITION 會順便更新 min/max。"""
        a, dt, nc, off, stride = self._loc(ai)
        arr = np.asarray(arr).reshape(a['count'], nc)
        if a.get('normalized') and dt != np.float32:
            arr = np.clip(np.round(arr * np.iinfo(dt).max), 0, np.iinfo(dt).max)
        out = arr.astype(dt); it = dt.itemsize * nc
        if stride == it:
            self.bin[off:off + a['count'] * it] = out.tobytes()
        else:
            for k in range(a['count']): self.bin[off + k * stride: off + k * stride + it] = out[k].tobytes()
        if 'min' in a and dt == np.float32:
            a['min'] = [float(x) for x in arr.min(0)]; a['max'] = [float(x) for x in arr.max(0)]

    def save(self, path):
        js = json.dumps(self.j, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        js += b' ' * ((4 - len(js) % 4) % 4)
        bn = bytes(self.bin) + b'\0' * ((4 - len(self.bin) % 4) % 4)
        tot = 12 + 8 + len(js) + 8 + len(bn)
        with open(path, 'wb') as f:
            f.write(struct.pack('<III', 0x46546C67, 2, tot))
            f.write(struct.pack('<II', len(js), 0x4E4F534A)); f.write(js)
            f.write(struct.pack('<II', len(bn), 0x004E4942)); f.write(bn)

# ---------------------------------------------------------------------------------------------
# 數學小工具
# ---------------------------------------------------------------------------------------------
def q2m(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])

def trs(t, r, s):
    M = np.eye(4); M[:3, :3] = q2m(r) * np.asarray(s, float); M[:3, 3] = t; return M

def slerp(a, b, u):
    a = np.asarray(a, float); b = np.asarray(b, float); d = float(np.dot(a, b))
    if d < 0: b = -b; d = -d
    if d > 0.9995: r = a + u * (b - a); return r / np.linalg.norm(r)
    th = math.acos(d); s = math.sin(th)
    return (math.sin((1 - u) * th) * a + math.sin(u * th) * b) / s

def nrm(v):
    n = np.linalg.norm(v, axis=-1, keepdims=True); return v / np.maximum(n, 1e-12)

def closest_on_tri(P, A, B, C):
    """點 P 到三角形 ABC 的最近點（全部 (n,3) 向量化；Ericson 5.1.5）。"""
    ab = B - A; ac = C - A; ap = P - A
    d1 = (ab * ap).sum(1); d2 = (ac * ap).sum(1)
    bp = P - B; d3 = (ab * bp).sum(1); d4 = (ac * bp).sum(1)
    cp = P - C; d5 = (ab * cp).sum(1); d6 = (ac * cp).sum(1)
    vc = d1 * d4 - d3 * d2; vb = d5 * d2 - d1 * d6; va = d3 * d6 - d5 * d4
    den = va + vb + vc; den = np.where(np.abs(den) < 1e-20, 1e-20, den)
    v = vb / den; w = vc / den
    R = A + ab * v[:, None] + ac * w[:, None]                       # 面內
    m = (va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0)               # 邊 BC
    t = np.clip((d4 - d3) / np.maximum((d4 - d3) + (d5 - d6), 1e-20), 0, 1); R = np.where(m[:, None], B + (C - B) * t[:, None], R)
    m = (vb <= 0) & (d2 >= 0) & (d6 <= 0)                             # 邊 AC
    t = np.clip(d2 / np.maximum(d2 - d6, 1e-20), 0, 1); R = np.where(m[:, None], A + ac * t[:, None], R)
    m = (vc <= 0) & (d1 >= 0) & (d3 <= 0)                             # 邊 AB
    t = np.clip(d1 / np.maximum(d1 - d3, 1e-20), 0, 1); R = np.where(m[:, None], A + ab * t[:, None], R)
    R = np.where(((d6 >= 0) & (d5 <= d6))[:, None], C, R)             # 頂點
    R = np.where(((d3 >= 0) & (d4 <= d3))[:, None], B, R)
    R = np.where(((d1 <= 0) & (d2 <= 0))[:, None], A, R)
    return R

class Surface:
    """一組三角形（世界座標）：signed(P) → (有向距離, 最近點, 該處面法線)。"""
    def __init__(self, V, F, K=24):
        self.V = V; self.F = F; self.A = V[F[:, 0]]; self.B = V[F[:, 1]]; self.C = V[F[:, 2]]
        n = np.cross(self.B - self.A, self.C - self.A); self.area2 = np.linalg.norm(n, axis=1)
        keep = self.area2 > 1e-12
        self.A, self.B, self.C, self.F = self.A[keep], self.B[keep], self.C[keep], self.F[keep]
        self.N = nrm(n[keep]); self.cen = (self.A + self.B + self.C) / 3
        self.tree = cKDTree(self.cen); self.K = min(K, len(self.cen))
        # 頂點法線（面積加權）→ 正負號在邊／頂點附近用角平均比較穩
        vn = np.zeros_like(V)
        for k in range(3): np.add.at(vn, self.F[:, k], n[keep])
        self.VN = nrm(vn)

    def signed(self, P, chunk=4000):
        P = np.asarray(P, float); n = len(P)
        D = np.full(n, np.inf); Q = np.zeros((n, 3)); NN = np.zeros((n, 3))
        if n == 0 or len(self.cen) == 0: return D, Q, NN
        for s in range(0, n, chunk):
            p = P[s:s + chunk]; _, ii = self.tree.query(p, k=self.K)
            ii = ii.reshape(len(p), -1); best = np.full(len(p), np.inf); bq = np.zeros((len(p), 3)); bn = np.zeros((len(p), 3))
            for c in range(ii.shape[1]):
                t = ii[:, c]; q = closest_on_tri(p, self.A[t], self.B[t], self.C[t])
                dd = np.linalg.norm(p - q, axis=1); m = dd < best - 1e-12
                # 同距離（共用邊／頂點）→ 法線累加，正負號用平均法線
                tie = np.abs(dd - best) <= 1e-9
                bn[tie] += self.N[t[tie]]
                best[m] = dd[m]; bq[m] = q[m]; bn[m] = self.N[t[m]]
            sgn = np.sign(((p - bq) * bn).sum(1)); sgn[sgn == 0] = 1
            D[s:s + chunk] = best * sgn; Q[s:s + chunk] = bq; NN[s:s + chunk] = nrm(bn)
        return D, Q, NN

# ---------------------------------------------------------------------------------------------
# 模型：讀節點、網格、蒙皮、動畫；擺姿勢 → 每個網格的世界頂點
# ---------------------------------------------------------------------------------------------
def base_name(s): return re.sub(r'\.\d{3}$', '', s or '')

class Prim:
    """一個 primitive（一個材質的一塊網格）。"""
    def __init__(self, model, node_i, mesh_i, k, pr):
        g = model.g; at = pr['attributes']
        self.node = node_i; self.k = k; self.node_name = base_name(model.nodes[node_i].get('name'))
        mi = pr.get('material'); self.mat = base_name(g.j['materials'][mi]['name']) if mi is not None else ''
        self.pos_acc = at['POSITION']; self.nrm_acc = at.get('NORMAL')
        self.P = g.acc(at['POSITION']); self.N = g.acc(at['NORMAL']) if 'NORMAL' in at else np.zeros_like(self.P)
        self.J = g.acc(at['JOINTS_0']).astype(int) if 'JOINTS_0' in at else None
        self.W = g.acc(at['WEIGHTS_0']) if 'WEIGHTS_0' in at else None
        self.j_acc = at.get('JOINTS_0'); self.w_acc = at.get('WEIGHTS_0')
        if 'indices' in pr: F = g.acc(pr['indices']).reshape(-1).astype(np.int64)
        else: F = np.arange(len(self.P))
        mode = pr.get('mode', 4)
        self.F = F.reshape(-1, 3) if mode == 4 else np.zeros((0, 3), int)
        self.id = f'{self.node_name}#{k}:{self.mat}'

class Model:
    def __init__(self, path):
        self.path = path; self.g = Glb(path); j = self.g.j; self.nodes = j['nodes']
        self.parent = {}
        for i, n in enumerate(self.nodes):
            for c in n.get('children', []): self.parent[c] = i
        self.name = [base_name(n.get('name')) for n in self.nodes]
        self.rest = [(np.array(n.get('translation', [0, 0, 0]), float), np.array(n.get('rotation', [0, 0, 0, 1]), float),
                      np.array(n.get('scale', [1, 1, 1]), float)) for n in self.nodes]
        if 'matrix' in str(self.nodes): raise ValueError('不支援 node.matrix')
        self.order = []
        def walk(i):
            self.order.append(i)
            for c in self.nodes[i].get('children', []): walk(c)
        for r in j['scenes'][j.get('scene', 0)]['nodes']: walk(r)
        self.prims = []
        for i in self.order:
            n = self.nodes[i]
            if 'mesh' in n:
                for k, pr in enumerate(j['meshes'][n['mesh']]['primitives']): self.prims.append(Prim(self, i, n['mesh'], k, pr))
        self.skinned = bool(j.get('skins'))
        if self.skinned:
            sk = j['skins'][0]; self.joints = sk['joints']
            self.ibm = self.g.acc(sk['inverseBindMatrices']).reshape(-1, 4, 4).transpose(0, 2, 1)
        self.anims = {}
        for a in j.get('animations', []):
            ch = []
            for c in a['channels']:
                s = a['samplers'][c['sampler']]
                ch.append((c['target']['node'], c['target']['path'], self.g.acc(s['input']).reshape(-1), self.g.acc(s['output']), s.get('interpolation', 'LINEAR')))
            dur = max(float(c[2][-1]) for c in ch) if ch else 0
            self.anims[a.get('name', f'anim{len(self.anims)}')] = (ch, dur)
        self.kind = self.name[j['scenes'][0]['nodes'][0]]

    def local_mats(self, over=None):
        """over＝{節點索引: (t,r,s)}（動畫覆蓋）。"""
        L = []
        for i in range(len(self.nodes)):
            t, r, s = (over or {}).get(i, self.rest[i]); L.append(trs(t, r, s))
        return L

    def world_mats(self, L):
        W = {}
        for i in self.order:
            W[i] = (W[self.parent[i]] @ L[i]) if i in self.parent else L[i]
        return W

    def sample(self, anim, t):
        """動畫 anim 在時間 t 的節點 TRS 覆蓋。"""
        ch, dur = self.anims[anim]; over = {}
        for node, path, inp, out, interp in ch:
            cur = list(over.get(node, self.rest[node]))
            if interp == 'CUBICSPLINE': out = out.reshape(len(inp), 3, -1)[:, 1]
            if t <= inp[0]: v = out[0]
            elif t >= inp[-1]: v = out[-1]
            else:
                k = int(np.searchsorted(inp, t) - 1); u = (t - inp[k]) / max(inp[k + 1] - inp[k], 1e-9)
                if interp == 'STEP': v = out[k]
                elif path == 'rotation': v = slerp(out[k], out[k + 1], u)
                else: v = out[k] * (1 - u) + out[k + 1] * u
            if path == 'translation': cur[0] = np.asarray(v, float)
            elif path == 'rotation': cur[1] = np.asarray(v, float)
            elif path == 'scale': cur[2] = np.asarray(v, float)
            else: continue
            over[node] = tuple(cur)
        return over

    def posed(self, over=None, glbmon_rot=None, P_override=None):
        """回傳 {prim.id: 世界頂點}。
        人物（有蒙皮）：線性混合蒙皮；over＝骨架動畫 TRS。人形怪物（剛體節點）：glbmon_rot＝{節點名: (rx,ry,rz)}（three.js Euler XYZ，取代旋轉）。
        P_override＝{prim.id: 區域頂點}（fix 中途用）。"""
        if glbmon_rot:
            from anat_rom import euler_xyz
            idx = {}
            for i in self.order: idx.setdefault(self.name[i], i)
            over = dict(over or {})
            for nm, e in glbmon_rot.items():
                i = idx.get(nm)
                if i is None: continue
                R = euler_xyz(*e); t, _, s = self.rest[i]
                over[i] = (t, mat2q(R), s)
        W = self.world_mats(self.local_mats(over))
        out = {}
        if self.skinned:
            Jm = np.stack([W[jn] @ self.ibm[k] for k, jn in enumerate(self.joints)])
        for p in self.prims:
            P = P_override.get(p.id, p.P) if P_override else p.P
            if self.skinned and p.J is not None:
                M = np.einsum('vk,vkij->vij', p.W, Jm[p.J])
                out[p.id] = np.einsum('vij,vj->vi', M[:, :3, :3], P) + M[:, :3, 3]
            else:
                M = W[p.node]; out[p.id] = P @ M[:3, :3].T + M[:3, 3]
        return out, W

def mat2q(R):
    t = np.trace(R)
    if t > 0:
        s = math.sqrt(t + 1) * 2; w = 0.25 * s; x = (R[2, 1] - R[1, 2]) / s; y = (R[0, 2] - R[2, 0]) / s; z = (R[1, 0] - R[0, 1]) / s
    elif R[0, 0] > R[1, 1] and R[0, 0] > R[2, 2]:
        s = math.sqrt(1 + R[0, 0] - R[1, 1] - R[2, 2]) * 2; w = (R[2, 1] - R[1, 2]) / s; x = 0.25 * s; y = (R[0, 1] + R[1, 0]) / s; z = (R[0, 2] + R[2, 0]) / s
    elif R[1, 1] > R[2, 2]:
        s = math.sqrt(1 + R[1, 1] - R[0, 0] - R[2, 2]) * 2; w = (R[0, 2] - R[2, 0]) / s; x = (R[0, 1] + R[1, 0]) / s; y = 0.25 * s; z = (R[1, 2] + R[2, 1]) / s
    else:
        s = math.sqrt(1 + R[2, 2] - R[0, 0] - R[1, 1]) * 2; w = (R[1, 0] - R[0, 1]) / s; x = (R[0, 2] + R[2, 0]) / s; y = (R[1, 2] + R[2, 1]) / s; z = 0.25 * s
    return np.array([x, y, z, w])

# ---------------------------------------------------------------------------------------------
# 規則、圖層
# ---------------------------------------------------------------------------------------------
def load_rules(path=RULES_PATH):
    return json.load(open(path, encoding='utf-8'))

def boundary_verts(F, n):
    """網格邊界頂點（只被一個面用到的邊）。"""
    if len(F) == 0: return np.zeros(0, int)
    E = np.sort(np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), axis=1)
    u, c = np.unique(E, axis=0, return_counts=True)
    return np.unique(u[c == 1].reshape(-1))

class Ctx:
    """一個模型＋它的規則：哪些是皮膚、內層衣物、甲片。"""
    def __init__(self, mid, rules, path=None):
        self.mid = mid; self.R = rules; self.cfg = rules['models'][mid]
        self.T = rules['types']; self.tol = rules['tol']
        self.path = path or os.path.join(ROOT, self.cfg['file'])
        self.m = Model(self.path); m = self.m
        key = lambda p: f'{p.node_name}:{p.mat}'
        sel = lambda pats: [p for p in m.prims if any(re.search(x, key(p)) for x in pats)]
        self.skin = sel(self.cfg.get('skin', [])); self.under = sel(self.cfg.get('under', []))
        self.info = sel(self.cfg.get('info_only', []))
        self.pieces = []
        for pc in self.cfg['pieces']:
            nodes = sorted({p.node_name for p in m.prims if re.fullmatch(pc['node'], p.node_name)})
            for nn in nodes:
                prims = []
                for p in m.prims:
                    if p.node_name != nn: continue
                    t = pc['types'].get(p.mat, pc['types'].get('*', 'trim')); prims.append((p, t))
                self.pieces.append({'name': nn, 'prims': prims, 'pair': pc.get('pair'), 'under': sel(pc['under']) if 'under' in pc else None})
        self.piece_of = {p.id: pc for pc in self.pieces for p, _ in pc['prims']}
        P0, W0 = m.posed(); self.W0 = W0
        h = max(np.vstack([P0[p.id] for p in self.skin + self.under]).max(0)[1], 1.0)
        self.scale = h / 1.75                                     # 怪物 2～2.5 m → 平滑半徑跟著放大
        # 內／外面：rest 時頂點法線（世界）跟身體法線的點積
        self.inner = {}
        S = self.surfaces(P0)
        for pc in self.pieces:
            for p, t in pc['prims']:
                Nw = p.N @ self._rot(p).T
                _, _, nb = self.nearest_ref(self.surf_for(S, p), P0[p.id])
                self.inner[p.id] = (nrm(Nw) * nb).sum(1) < 0

    def _rot(self, p):
        """rest 時區域→世界的 3×3（人物蒙皮 rest＝單位矩陣）。"""
        return np.eye(3) if self.m.skinned and p.J is not None else self.W0[p.node][:3, :3]

    def surfaces(self, P):
        mk = lambda prims: Surface(np.vstack([P[p.id] for p in prims]), np.vstack(
            [p.F + o for p, o in zip(prims, np.cumsum([0] + [len(q.P) for q in prims[:-1]]))])) if prims else None
        S = {'skin': mk(self.skin), 'under': mk(self.under), '_P': P}
        return S

    def surf_for(self, S, p):
        """這個甲片用的參考面：甲片有自己的 under（例：膝甲只壓在褲子、靴子上，不壓在長 gambeson 的下襬）就換掉 under。"""
        pc = self.piece_of.get(p.id)
        if pc is None or pc.get('under') is None: return S
        key = 'under:' + pc['name']
        if key not in S:
            P = S['_P']; prims = pc['under']
            S[key] = Surface(np.vstack([P[q.id] for q in prims]), np.vstack([q.F + o for q, o in zip(prims, np.cumsum([0] + [len(r.P) for r in prims[:-1]]))])) if prims else None
        return {'skin': S['skin'], 'under': S[key]}

    def nearest_ref(self, S, X):
        d = np.full(len(X), np.inf); n = np.zeros((len(X), 3)); q = np.zeros((len(X), 3))
        for k in ('skin', 'under'):
            if S[k] is None: continue
            dd, qq, nn = S[k].signed(X); m = np.abs(dd) < np.abs(d)
            d[m] = dd[m]; n[m] = nn[m]; q[m] = qq[m]
        return d, q, n

    def requirement(self, S, p, t, X):
        """回傳 (deficit＝還差多少（正＝不夠）, 方向（身體法線）, 穿透量（正＝穿進去多深）, 最近參考距離)。"""
        ty = self.T[t]; inner = self.inner[p.id]; far = self.tol['skin_far']; S = self.surf_for(S, p)
        deficit = np.full(len(X), -np.inf); dirn = np.zeros((len(X), 3)); pen = np.full(len(X), -np.inf); near = np.full(len(X), np.inf)
        for k, base in (('skin', ty['liner_skin']), ('under', ty['gap_under'])):
            if S[k] is None: continue
            d, q, n = S[k].signed(X)
            close = np.abs(d) < far
            need = base + np.where(inner, 0.0, ty['shell'])
            df = np.where(close, need - d, -np.inf)
            m = df > deficit; deficit[m] = df[m]; dirn[m] = n[m]
            pen = np.maximum(pen, np.where(close, -d, -np.inf)); near = np.minimum(near, np.abs(d))
        return deficit, dirn, pen, near

# ---------------------------------------------------------------------------------------------
# 量測
# ---------------------------------------------------------------------------------------------
def piece_stats(ctx, P, S, pc, all_armor_pts=None):
    tol = ctx.tol['pen']; out = {'n': 0, 'pen_pct': 0.0, 'pen_max_cm': 0.0, 'deficit_pct': 0.0, 'deficit_max_cm': 0.0, 'min_gap_cm': None}
    gaps = []; pens = []; defs = []; fl = []
    for p, t in pc['prims']:
        ty = ctx.T[t]
        X = P[p.id]
        if ty.get('check', True) is False and not ty.get('float_only'): continue
        if ty.get('float_only'): fl.append(X); continue
        df, dn, pn, near = ctx.requirement(S, p, t, X)
        ok = np.isfinite(df)
        if not ok.any(): fl.append(X); continue
        pens.append(pn[ok]); defs.append(df[ok]); gaps.append((-pn)[ok]); fl.append(X)
    if pens:
        pn = np.concatenate(pens); df = np.concatenate(defs); gp = np.concatenate(gaps)
        pn = np.where(np.isfinite(pn), pn, -1.0)
        out.update(n=int(len(pn)), pen_pct=float(np.mean(pn > tol) * 100), pen_max_cm=float(max(pn.max(), 0) * 100),
                   deficit_pct=float(np.mean(df > tol) * 100), deficit_max_cm=float(max(df.max(), 0) * 100), min_gap_cm=float(gp.min() * 100))
    # 懸空：到皮膚／內層／其他甲片的最近距離
    if fl and all_armor_pts is not None:
        X = np.vstack(fl); dmin = np.inf
        for k in ('skin', 'under'):
            if S[k] is not None: dmin = min(dmin, float(np.abs(S[k].signed(X)[0]).min()))
        others = [v for nm, v in all_armor_pts.items() if nm != pc['name'] and len(v[1])]
        if others:
            V = np.vstack([v[0] for v in others]); F = np.vstack([v[1] + o for v, o in zip(others, np.cumsum([0] + [len(v[0]) for v in others[:-1]]))])
            dmin = min(dmin, float(np.abs(Surface(V, F).signed(X)[0]).min()))
        out['contact_cm'] = dmin * 100; out['floating'] = bool(dmin > ctx.tol['float'] * ctx.scale)
    return out

def ray_hits(O, Dr, A, B, C, tmax):
    """射線 O+t·Dr（0<t<tmax）打到三角形 ABC 的最近 t（打不到＝inf）。Möller–Trumbore，(n 射線 × m 三角形) 分塊。"""
    best = np.full(len(O), np.inf); idx = np.full(len(O), -1)
    e1 = B - A; e2 = C - A
    for s in range(0, len(O), 256):
        o = O[s:s + 256, None]; d = Dr[s:s + 256, None]
        p = np.cross(d, e2[None]); det = (e1[None] * p).sum(-1)
        ok = np.abs(det) > 1e-12; inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
        tv = o - A[None]; u = (tv * p).sum(-1) * inv
        q = np.cross(tv, e1[None]); v = (d * q).sum(-1) * inv; t = (e2[None] * q).sum(-1) * inv
        hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-5) & (t < tmax)
        t = np.where(hit, t, np.inf); k = t.argmin(1); best[s:s + 256] = t[np.arange(len(t)), k]; idx[s:s + 256] = np.where(np.isfinite(best[s:s + 256]), k, -1)
    return best, idx

def poke_through(ctx, P, pc):
    """內層（皮膚、內層衣物）頂點穿出這個甲片外面的數量。
    判定：從內層頂點沿「負法線」（往身體裡）射線，在 cover_dist 內打到甲片的「外面」（甲片面法線跟內層法線同向）＝甲片在它底下＝內層穿出來了。
    （舊做法用「離甲片邊界多遠」判斷蓋住：封閉的厚甲片沒有開放邊界 → 甲片邊緣旁的皮膚全被誤判，見檔頭失敗做法）"""
    plates = [(p, t) for p, t in pc['prims'] if t in ('plate', 'mail', 'leather', 'plate_on_plate', 'mail_on_plate')]
    if not plates: return 0, []
    V = np.vstack([P[p.id] for p, _ in plates]); F = np.vstack([p.F + o for (p, _), o in zip(plates, np.cumsum([0] + [len(q.P) for q, _ in plates[:-1]]))])
    if len(F) == 0: return 0, []
    S = Surface(V, F); cd = ctx.tol['cover_dist'] * ctx.scale
    hits = []
    for p in ctx.skin + ctx.under:
        X = P[p.id]; d, q, n = S.signed(X); cand = np.where(np.abs(d) < cd)[0]
        if not len(cand): continue
        Nw = nrm(p.N @ ctx._rot(p).T)[cand] if not ctx.m.skinned else nrm(vertex_normals(X, p.F))[cand]
        t, k = ray_hits(X[cand], -Nw, S.A, S.B, S.C, cd)
        ok = np.isfinite(t)
        ok[ok] &= (S.N[k[ok]] * Nw[ok]).sum(1) > 0.2      # 打到的是甲片朝外的那一面
        if ok.any(): hits.append((p, cand[ok], t[ok], Nw[ok]))
    return int(sum(len(h[1]) for h in hits)), hits

def vertex_normals(X, F):
    n = np.cross(X[F[:, 1]] - X[F[:, 0]], X[F[:, 2]] - X[F[:, 0]]); vn = np.zeros_like(X)
    for k in range(3): np.add.at(vn, F[:, k], n)
    return vn

def surf_samples(P, prims, step=0.01):
    """在三角形上均勻取樣（間距約 step）＋頂點：低面數怪物只用頂點會量不到切片。"""
    out = []
    for p in prims:
        X = P[p.id]; out.append(X)
        if not len(p.F): continue
        A, B, C = X[p.F[:, 0]], X[p.F[:, 1]], X[p.F[:, 2]]
        L = np.maximum(np.linalg.norm(B - A, axis=1), np.linalg.norm(C - A, axis=1))
        for k in np.unique(np.clip(np.ceil(L / step).astype(int), 1, 12)):
            m = np.clip(np.ceil(L / step).astype(int), 1, 12) == k
            if k == 1: continue
            uv = np.array([(i / k, j / k) for i in range(k + 1) for j in range(k + 1 - i)])
            out.append((A[m][:, None] + (B[m] - A[m])[:, None] * uv[None, :, :1] + (C[m] - A[m])[:, None] * uv[None, :, 1:]).reshape(-1, 3))
    return np.vstack(out)

def bone_pos(ctx, W, nm, side_src=None):
    m = ctx.m
    for i in m.order:
        if m.name[i] == nm: return W[i][:3, 3]
    return None

def widths(ctx, P, W):
    """寬度比：肩、胸、腰（左右寬／前後厚）＋上臂、前臂、大腿、小腿（繞骨軸平均外半徑）。"""
    B = ctx.cfg.get('bones') or {}
    if not B: return {}
    body = ctx.skin if (ctx.skin and not ctx.under) else ctx.under
    body_name = '皮膚' if body is ctx.skin else '內層衣物'
    body_X = surf_samples(P, body)
    armor_X = surf_samples(P, [p for pc in ctx.pieces for p, t in pc['prims'] if t != 'crystal'])
    dressed = np.vstack([body_X, armor_X] + ([surf_samples(P, ctx.under)] if ctx.under and body is not ctx.under else []))
    def endpoint(a, b):
        pa = bone_pos(ctx, W, a)
        if not b.startswith('@'): return pa, bone_pos(ctx, W, b)
        # '@'：沒有末端節點 → 方向＝上一節樞紐→a，末端＝a 底下皮膚頂點沿這個方向投影最遠處
        ai = [i for i in ctx.m.order if ctx.m.name[i] == a][0]; sub = set()
        def walk(i):
            sub.add(i)
            for c in ctx.m.nodes[i].get('children', []): walk(c)
        walk(ai)
        X = np.vstack([P[p.id] for p in ctx.skin if p.node in sub])
        # 方向＝皮膚頂點的主軸（PCA 第一軸，朝遠離 a 的那邊）：肘彎 90° 時「上一節→a」的方向會錯
        if 'foot' in b:   # 腳：末端＝最低 5 cm 頂點的中心（腳掌往前伸，主軸會斜掉）
            Y = X[X[:, 1] < X[:, 1].min() + 0.05]; return pa, np.array([Y[:, 0].mean(), Y[:, 1].min() + 0.06, Y[:, 2].mean()])
        c = X - X.mean(0); dr = np.linalg.svd(c, full_matrices=False)[2][0]
        if (X.mean(0) - pa) @ dr < 0: dr = -dr
        return pa, pa + dr * float(((X - pa) @ dr).max())
    segs = {}
    for k, (a, b) in ((k, v) for k, v in B.items() if k != 'spine'):
        for s in ('_l', '_r'):
            aa, bb = a.replace('_l', s), b.replace('_l', s)
            try: segs[k + s] = endpoint(aa, bb)
            except Exception: pass
    sp = [bone_pos(ctx, W, n) for n in B.get('spine', [])]; sp = [x for x in sp if x is not None]
    allsegs = dict(segs)
    for i in range(len(sp) - 1): allsegs[f'spine{i}'] = (sp[i], sp[i + 1])
    def seg_d(X, a, b):
        ab = b - a; t = np.clip(((X - a) @ ab) / max(ab @ ab, 1e-9), 0, 1); return np.linalg.norm(X - (a + t[:, None] * ab), axis=1), t
    def assign(X):
        names = list(allsegs); D = np.stack([seg_d(X, *allsegs[n])[0] for n in names], 1); return np.array(names)[D.argmin(1)]
    out = {}
    lab_b = assign(body_X); lab_d = assign(dressed)
    if len(sp) >= 2:
        y0, y1 = sp[0][1], sp[-1][1]
        sh = bone_pos(ctx, W, B.get('upperarm', ['x'])[0]) if 'upperarm' in B else None
        sites = {'腰': y0 + 0.3 * (y1 - y0), '胸': y0 + 0.7 * (y1 - y0)}
        if sh is not None: sites['肩'] = sh[1]
        band = 0.025 * ctx.scale
        for nm, y in sites.items():
            def ext(X, lab):
                m = np.abs(X[:, 1] - y) < band
                if nm != '肩': m &= np.char.startswith(lab.astype(str), 'spine')
                if m.sum() < 4: return None
                return float(np.ptp(X[m, 0])), float(np.ptp(X[m, 2]))
            eb, ed = ext(body_X, lab_b), ext(dressed, lab_d)
            if eb and ed:
                out[nm + '寬'] = {'身體': eb[0], '穿甲': ed[0], '比': ed[0] / eb[0], '每邊加寬_cm': (ed[0] - eb[0]) / 2 * 100}
                if nm != '肩': out[nm + '厚'] = {'身體': eb[1], '穿甲': ed[1], '比': ed[1] / eb[1], '每邊加寬_cm': (ed[1] - eb[1]) / 2 * 100}
    for k, (a, b) in segs.items():
        def rad(X, lab):
            m = lab == k
            if m.sum() < 6: return None
            Y = X[m]; d, t = seg_d(Y, a, b); mm = (t > 0.3) & (t < 0.7)
            if mm.sum() < 6: return None
            ax = nrm(b - a); r = Y[mm] - a; r = r - np.outer(r @ ax, ax)
            u = nrm(np.cross(ax, [0, 1, 0] if abs(ax[1]) < 0.9 else [1, 0, 0])); v = np.cross(ax, u)
            ang = np.arctan2(r @ v, r @ u); bins = ((ang + np.pi) / (2 * np.pi) * 12).astype(int) % 12
            rr = np.linalg.norm(r, axis=1); mx = [rr[bins == i].max() for i in range(12) if (bins == i).any()]
            return float(np.mean(mx))
        rb, rd = rad(body_X, lab_b), rad(dressed, lab_d)
        if rb and rd:
            nm = {'upperarm': '上臂', 'forearm': '前臂', 'thigh': '大腿', 'calf': '小腿'}[k[:-2]] + ('左' if k.endswith('_l') else '右')
            out[nm + '半徑'] = {'身體': rb, '穿甲': rd, '比': rd / rb, '每邊加寬_cm': (rd - rb) * 100}
    # knight：身體本身就是甲 → 用 knight.json 的 ops 推回「裸身體」
    if ctx.cfg.get('cfg'):
        kc = json.load(open(os.path.join(ROOT, ctx.cfg['cfg']), encoding='utf-8')); ops = kc.get('ops', {})
        mp = {'上臂': ('upper', 'thick'), '前臂': ('lower', 'thick'), '大腿': ('thigh', 'thick'), '小腿': ('calf', 'thick'), '胸寬': ('torso', 0), '胸厚': ('torso', 1), '腰寬': ('hip', 0), '腰厚': ('hip', 1)}
        for nm, v in out.items():
            key = next((k for k in mp if nm.startswith(k)), None)
            if not key: continue
            part, f = mp[key]; o = ops.get(part, {})
            fac = o.get('thick', 1.0) if f == 'thick' else (o.get('s', [1, 1, 1])[f])
            bare = v['身體'] / fac
            v['裸身體估計'] = bare; v['比_對裸身體'] = v['穿甲'] / bare
            v['每邊加寬_對裸身體_cm'] = (v['穿甲'] - bare) * (100 if nm.endswith('半徑') else 50)
    out['_身體參考'] = body_name
    return out

def anim_frames(ctx, n):
    """回傳 [(名稱, P)]：人物＝每段骨架動畫抽 n 格；人形怪物＝anat_rom 的程序動畫每狀態抽 n 格。"""
    m = ctx.m; fr = []
    if m.skinned and m.anims:
        for an, (ch, dur) in m.anims.items():
            for k in range(n):
                t = dur * (k + 0.5) / n; fr.append((f'{an}@{t:.2f}s', m.posed(m.sample(an, t))[0]))
    elif ctx.cfg.get('monster'):
        import anat_rom
        S = anat_rom.anim_frames(m.kind, anat=True)
        for st, frames in S.items():
            for k in range(n):
                i = int((len(frames) - 1) * (k + 0.5) / n); fr.append((f'{st}#{i}', m.posed(glbmon_rot=frames[i])[0]))
    return fr

def audit(ctx, P=None, W=None, n_anim=6, frames=None):
    m = ctx.m
    if P is None: P, W = m.posed()
    S = ctx.surfaces(P)
    def vf(prims):
        V = np.vstack([P[p.id] for p in prims]); F = np.vstack([p.F + o for p, o in zip(prims, np.cumsum([0] + [len(q.P) for q in prims[:-1]]))])
        return V, F
    armor_pts = {pc['name']: vf([p for p, t in pc['prims']]) for pc in ctx.pieces}
    rep = {'model': ctx.mid, 'file': os.path.relpath(ctx.path, ROOT).replace('\\', '/'), 'pieces': {}, 'info': {}}
    for pc in ctx.pieces:
        st = piece_stats(ctx, P, S, pc, armor_pts)
        st['poke'] = poke_through(ctx, P, pc)[0]
        st['types'] = sorted({t for _, t in pc['prims']}); rep['pieces'][pc['name']] = st
    for p in ctx.info:
        d, _, _ = ctx.nearest_ref(S, P[p.id])
        rep['info'][p.id] = {'pen_pct': float(np.mean(d < -ctx.tol['pen']) * 100), 'min_cm': float(d.min() * 100)}
    rep['widths'] = widths(ctx, P, W)
    if n_anim:
        frames = frames if frames is not None else anim_frames(ctx, n_anim)
        agg = {pc['name']: [] for pc in ctx.pieces}; worst = {}
        for nm, Pf in frames:
            Sf = ctx.surfaces(Pf)
            for pc in ctx.pieces:
                pens = []
                for p, t in pc['prims']:
                    ty = ctx.T[t]
                    if ty.get('check', True) is False or ty.get('float_only'): continue
                    _, _, pn, _ = ctx.requirement(Sf, p, t, Pf[p.id]); pens.append(pn)
                if pens:
                    pn = np.nan_to_num(np.concatenate(pens), neginf=-1); f = float(np.mean(pn > ctx.tol['pen']))
                    agg[pc['name']].append(f)
                    if f > worst.get(pc['name'], (0, ''))[0]: worst[pc['name']] = (f, nm)
        rep['anim'] = {'frames': len(frames), 'pieces': {k: {'mean_pen_pct': float(np.mean(v) * 100) if v else 0.0,
                       'max_pen_pct': float(np.max(v) * 100) if v else 0.0, 'worst_frame': worst.get(k, (0, ''))[1]} for k, v in agg.items()}}
    return rep

def summarize(rep):
    """整體數字：盔甲頂點穿透比例、不足間隙比例、最小間隙、懸空數、穿出數、動畫平均穿透。"""
    ps = [v for v in rep['pieces'].values() if v.get('n')]
    n = sum(v['n'] for v in ps) or 1
    s = {'pen_pct': sum(v['pen_pct'] * v['n'] for v in ps) / n, 'deficit_pct': sum(v['deficit_pct'] * v['n'] for v in ps) / n,
         'min_gap_cm': min([v['min_gap_cm'] for v in ps if v['min_gap_cm'] is not None], default=None),
         'floating': [k for k, v in rep['pieces'].items() if v.get('floating')], 'poke': sum(v.get('poke', 0) for v in rep['pieces'].values())}
    if 'anim' in rep:
        a = [v for k, v in rep['anim']['pieces'].items() if rep['pieces'][k].get('n')]
        s['anim_mean_pen_pct'] = float(np.mean([v['mean_pen_pct'] for v in a])) if a else 0.0
        s['anim_max_pen_pct'] = float(np.max([v['max_pen_pct'] for v in a])) if a else 0.0
    return s

def print_rep(rep, title=''):
    print(f'\n=== {title}{rep["model"]}（{rep["file"]}）')
    print(f'  {"甲片":22s} {"頂點":>5s} {"穿透%":>6s} {"最深cm":>6s} {"間隙不足%":>8s} {"差最多cm":>7s} {"最小間隙cm":>9s} {"接觸cm":>6s} {"內層穿出":>6s} {"動畫穿透%(平均/最大)":>18s}')
    for k, v in rep['pieces'].items():
        a = rep.get('anim', {}).get('pieces', {}).get(k, {})
        mg = '-' if v.get('min_gap_cm') is None else f'{v["min_gap_cm"]:.2f}'
        print(f'  {k:22s} {v["n"]:5d} {v["pen_pct"]:6.1f} {v["pen_max_cm"]:6.2f} {v["deficit_pct"]:8.1f} {v["deficit_max_cm"]:7.2f} {mg:>9s} '
              f'{v.get("contact_cm", 0):6.2f}{"懸空" if v.get("floating") else "    "} {v.get("poke", 0):5d}   {a.get("mean_pen_pct", 0):6.1f} / {a.get("max_pen_pct", 0):5.1f}')
    w = rep.get('widths') or {}
    if w:
        print(f'  寬度（身體參考＝{w.get("_身體參考")}）：')
        for k, v in w.items():
            if k.startswith('_'): continue
            extra = f'；對裸身體 ×{v["比_對裸身體"]:.3f}、每邊 +{v["每邊加寬_對裸身體_cm"]:.2f} cm' if '比_對裸身體' in v else ''
            print(f'    {k:8s} 身體 {v["身體"]*100:6.1f} cm → 穿甲 {v["穿甲"]*100:6.1f} cm  ×{v["比"]:.3f}  每邊 +{v["每邊加寬_cm"]:.2f} cm{extra}')
    s = summarize(rep)
    print(f'  總計：穿透 {s["pen_pct"]:.1f}%、間隙不足 {s["deficit_pct"]:.1f}%、最小間隙 {s["min_gap_cm"]} cm、懸空 {s["floating"]}、內層穿出 {s["poke"]} 點'
          + (f'、動畫穿透 平均 {s["anim_mean_pen_pct"]:.2f}% 最大 {s["anim_max_pen_pct"]:.1f}%' if 'anim_mean_pen_pct' in s else ''))
    return s

# ---------------------------------------------------------------------------------------------
# 修正
# ---------------------------------------------------------------------------------------------
def smooth_field(X, req_n, req_m, sigma, iters=8):
    """位移場：每個受限頂點 i 沿 req_n[i] 至少要 req_m[i]（>0 才算受限）。空間高斯平滑＋每輪重新滿足下限。"""
    from scipy import sparse
    D = req_n * np.maximum(req_m, 0)[:, None]
    con = req_m > 0
    if not con.any(): return np.zeros_like(X)
    tree = cKDTree(X); pr = tree.query_pairs(2.5 * sigma, output_type='ndarray')
    n = len(X)
    if len(pr):
        r2 = ((X[pr[:, 0]] - X[pr[:, 1]]) ** 2).sum(1); w = np.exp(-r2 / (2 * sigma * sigma))
        Wm = sparse.coo_matrix((np.r_[w, w, np.ones(n)], (np.r_[pr[:, 0], pr[:, 1], np.arange(n)], np.r_[pr[:, 1], pr[:, 0], np.arange(n)])), shape=(n, n)).tocsr()
    else:
        Wm = sparse.identity(n, format='csr')
    Wm = sparse.diags(1 / np.asarray(Wm.sum(1)).ravel()) @ Wm
    for _ in range(iters):
        D = Wm @ D
        proj = (D * req_n).sum(1); lack = np.where(con, req_m - proj, 0)
        D += req_n * np.maximum(lack, 0)[:, None]
    return D

def mirror_match(XA, XB, tol=0.003):
    """XA 的每個點鏡像（x→−x）後在 XB 找對應點；回傳索引（找不到＝-1）。"""
    M = XA * np.array([-1, 1, 1]); d, i = cKDTree(XB).query(M)
    return np.where(d < tol, i, -1)

def push_out(ctx, over, log):
    """步驟 1：盔甲往外推（必要位移＋平滑）。over＝{prim.id: 新區域頂點}（就地更新）。"""
    m = ctx.m; sig = ctx.tol['smooth_sigma'] * ctx.scale; tol = ctx.tol['pen']
    disp = {}; base = {p.id: over.get(p.id, p.P).copy() for p in m.prims}; cap = {}   # 這次呼叫開始時的位置（對稱步驟要疊在它上面，不能從原始頂點重算）
    for rnd in range(8):
        P, _ = m.posed(P_override=over); S = ctx.surfaces(P); moved = 0
        for pc in ctx.pieces:
            prims = pc['prims']
            if not any(ctx.T[t].get('fix') for _, t in prims): continue
            X = np.vstack([P[p.id] for p, _ in prims]); rn = np.zeros_like(X); rm = np.zeros(len(X)); o = 0
            for p, t in prims:
                k = len(p.P)
                if ctx.T[t].get('fix'):
                    df, dn, _, _ = ctx.requirement(S, p, t, P[p.id])
                    ok = np.isfinite(df) & (df > 0)
                    rn[o:o + k][ok] = dn[ok]; rm[o:o + k][ok] = df[ok] + 0.0005   # 多推 0.5 mm 防數值誤差
                o += k
            if not (rm > tol * 0.25).any(): continue
            D = smooth_field(X, rn, rm, sig)
            # 安全上限：這個甲片累計位移不超過「第一次量到的最大不足量＋1 cm」（參考面方向亂跳時不會一路推飛，見失敗做法）
            lim = cap.setdefault(pc['name'], float(rm.max()) + 0.01 * ctx.scale)
            prev = np.vstack([disp.get(p.id, np.zeros((len(p.P), 3))) for p, _ in prims]); tot = prev + D
            nn_ = np.linalg.norm(tot, axis=1); sc = np.minimum(1, lim / np.maximum(nn_, 1e-9)); D = tot * sc[:, None] - prev
            o = 0
            for p, t in prims:
                k = len(p.P); d = D[o:o + k]; o += k
                R = ctx._rot(p); dl = np.linalg.solve(R, d.T).T
                over[p.id] = over.get(p.id, p.P) + dl
                disp[p.id] = disp.get(p.id, 0) + d
            moved += 1
        log.append(f'  第 {rnd + 1} 輪：推了 {moved} 個甲片')
        if not moved: break
    # 左右對稱：成對甲片（rest 時互為鏡像）→ 位移取兩邊比較大的那個、鏡像給另一邊
    done = set()
    for pc in ctx.pieces:
        if not pc.get('pair') or pc['name'] in done: continue
        q = next((x for x in ctx.pieces if x['name'] == pc['pair']), None)
        if q is None: continue
        done |= {pc['name'], q['name']}
        for (pa, ta), (pb, tb) in zip(pc['prims'], q['prims']):
            if pa.mat != pb.mat or len(pa.P) != len(pb.P): continue
            Ra, Rb = ctx._rot(pa), ctx._rot(pb)
            XA = pa.P @ Ra.T + ctx.W0[pa.node][:3, 3] * (not m.skinned); XB = pb.P @ Rb.T + ctx.W0[pb.node][:3, 3] * (not m.skinned)   # 原始位置找鏡像對應
            mi = mirror_match(XA, XB)
            if (mi < 0).mean() > 0.1: log.append(f'  {pa.id}／{pb.id} 不是鏡像（{(mi < 0).mean() * 100:.0f}% 找不到對應）→ 不做對稱'); continue
            dA = disp.get(pa.id, np.zeros_like(XA)); dB = disp.get(pb.id, np.zeros_like(XB))
            ok = mi >= 0; mir = np.array([-1, 1, 1])
            dBm = np.zeros_like(dA); dBm[ok] = dB[mi[ok]] * mir
            pick = np.linalg.norm(dBm, axis=1) > np.linalg.norm(dA, axis=1)
            newA = np.where(pick[:, None], dBm, dA)
            newB = dB.copy(); newB[mi[ok]] = newA[ok] * mir
            over[pa.id] = base[pa.id] + np.linalg.solve(Ra, newA.T).T; over[pb.id] = base[pb.id] + np.linalg.solve(Rb, newB.T).T
            disp[pa.id], disp[pb.id] = newA, newB
    return disp

def pull_in(ctx, over, log):
    """步驟 2：被盔甲完全蓋住、卻穿出盔甲外面的內層頂點（皮膚、內層衣物）往內收到甲片下 2 mm＋甲厚。"""
    P, _ = ctx.m.posed(P_override=over); n_tot = 0
    for pc in ctx.pieces:
        n, hits = poke_through(ctx, P, pc)
        for p, idx, d, nn in hits:   # d＝射線打到甲片外面的距離、nn＝內層頂點法線
            shell = max(ctx.T[t].get('shell', 0) for _, t in pc['prims'] if 'shell' in ctx.T[t])
            mv = -nn * np.minimum(d + shell + 0.002, 0.025 * ctx.scale)[:, None]
            cur = over.get(p.id, p.P).copy(); R = ctx._rot(p)
            cur[idx] += np.linalg.solve(R, mv.T).T; over[p.id] = cur; n_tot += len(idx)
    log.append(f'  內層往內收：{n_tot} 個頂點')
    return n_tot

def weights_from_body(ctx, p, X, skip_root=True):
    """盔甲頂點的權重＝最近 3 個內層／皮膚頂點權重的距離加權平均（不用 Root），取前 4 大正規化。"""
    m = ctx.m; root = {k for k, jn in enumerate(m.joints) if m.name[jn] == 'Root'} if skip_root else set()
    src = [q for q in ctx.skin + ctx.under if q.J is not None]
    SX = np.vstack([q.P for q in src]); SJ = np.vstack([q.J for q in src]); SW = np.vstack([q.W for q in src])
    d, ii = cKDTree(SX).query(X, k=3); w = 1 / np.maximum(d, 1e-4)
    J = np.zeros((len(X), 4), int); Wt = np.zeros((len(X), 4))
    for v in range(len(X)):
        acc = {}
        for c in range(3):
            for jj, ww in zip(SJ[ii[v, c]], SW[ii[v, c]]):
                if ww > 0 and int(jj) not in root: acc[int(jj)] = acc.get(int(jj), 0) + ww * w[v, c]
        top = sorted(acc.items(), key=lambda x: -x[1])[:4]; s = sum(x[1] for x in top) or 1
        for c, (jj, ww) in enumerate(top): J[v, c] = jj; Wt[v, c] = ww / s
    return J, Wt

def root_fix(ctx, log):
    """步驟 0：指定網格裡掛在 Root（不會動的根骨）上的權重拿掉、重新正規化；剩太少的改抄同網格最近的乾淨頂點。"""
    m = ctx.m; pats = ctx.cfg.get('root_fix', [])
    if not pats or not m.skinned: return {}
    root = [k for k, jn in enumerate(m.joints) if m.name[jn] == 'Root']; changed = {}
    for p in m.prims:
        if p.J is None or not any(re.search(x, f'{p.node_name}:{p.mat}') for x in pats): continue
        J, W = p.J.copy(), p.W.copy(); isr = np.isin(J, root); bad = (W * isr).sum(1) > 1e-3
        if not bad.any(): continue
        W[isr] = 0; s = W.sum(1); weak = bad & (s < 0.3)
        clean = np.where(~bad)[0]
        if weak.any() and len(clean):
            _, nn = cKDTree(p.P[clean]).query(p.P[weak]); J[weak] = J[clean[nn]]; W[weak] = W[clean[nn]]
        W = W / np.maximum(W.sum(1, keepdims=True), 1e-9); changed[p.id] = (J, W)
        log.append(f'  {p.id}：{int(bad.sum())} 個頂點拿掉 Root 權重（原本最多 {float((p.W * isr).sum(1).max()):.2f}）')
    return changed

def piece_anim_pen(ctx, frames_fn, pc):
    vals = []
    for nm, Pf in frames_fn():
        Sf = ctx.surfaces(Pf); pens = []
        for p, t in pc['prims']:
            if ctx.T[t].get('check', True) is False or ctx.T[t].get('float_only'): continue
            pens.append(ctx.requirement(Sf, p, t, Pf[p.id])[2])
        if pens: vals.append(np.mean(np.nan_to_num(np.concatenate(pens), neginf=-1) > ctx.tol['pen']))
    return float(np.mean(vals)) if vals else 0.0

def fix(ctx, out_path=None, n_anim=6, log=None):
    """完整修正 → 寫出 <檔名>_armor.glb（人物另外 _m_armor.glb）。回傳 (輸出路徑們, 紀錄)。"""
    log = log if log is not None else []; m = ctx.m; over = {}
    # 0. Root 權重
    wchg = root_fix(ctx, log)
    for pid, (J, W) in wchg.items():
        p = next(x for x in m.prims if x.id == pid); p.J, p.W = J, W
    # 1. 往外推 2. 往內收
    push_out(ctx, over, log)
    for _ in range(3):   # 收內層（每次最多 2.5 cm）↔ 再推盔甲，交替到不再穿出
        if not pull_in(ctx, over, log): break
        push_out(ctx, over, log)
    # 3. 蒙皮：試「抄最近內層權重」，動畫穿透有改善才採用
    if m.skinned and n_anim:
        def frames(): 
            fr = []
            for an, (ch, dur) in m.anims.items():
                for k in range(n_anim):
                    t = dur * (k + 0.5) / n_anim; fr.append((an, m.posed(m.sample(an, t), P_override=over)[0]))
            return fr
        cache = frames(); seen = set()
        for pc in ctx.pieces:
            if pc['name'] in seen or not any(ctx.T[t].get('fix') for _, t in pc['prims']): continue
            grp = [pc] + [q for q in ctx.pieces if pc.get('pair') and q['name'] == pc['pair']]   # 左右一組：一起換或一起不換（保持對稱）
            seen |= {g['name'] for g in grp}; nm = '／'.join(g['name'] for g in grp)
            before = np.mean([piece_anim_pen(ctx, lambda: cache, g) for g in grp])
            old = {p.id: (p.J, p.W) for g in grp for p, _ in g['prims']}
            for g in grp:
                for p, _ in g['prims']: p.J, p.W = weights_from_body(ctx, p, over.get(p.id, p.P))
            fr2 = frames(); after = np.mean([piece_anim_pen(ctx, lambda: fr2, g) for g in grp])
            if after < before * 0.8 - 0.005:
                log.append(f'  {nm}：權重改抄內層（動畫穿透 {before * 100:.1f}% → {after * 100:.1f}%）')
                for k in old:
                    p = next(x for x in m.prims if x.id == k); wchg[k] = (p.J, p.W)
                cache = fr2
            else:
                for g in grp:
                    for p, _ in g['prims']: p.J, p.W = old[p.id]
                log.append(f'  {nm}：保留原權重（抄內層 {before * 100:.1f}% → {after * 100:.1f}%，沒改善）')
    # 4. 寫檔
    outs = []
    base = os.path.splitext(ctx.path)[0]
    targets = [(ctx.path, out_path or base + '_armor.glb')]   # 手機版 _m.glb 面數不同 → main() 另外跑一次 fix
    for src, dst in targets:
        g = Glb(src) if src != ctx.path else m.g
        mm = Model(src) if src != ctx.path else m
        byid = {p.id: p for p in mm.prims}
        for p in m.prims:
            q = byid.get(p.id)
            if q is None or len(q.P) != len(p.P) or np.abs(q.P - p.P).max() > 1e-4:
                if p.id in over or p.id in wchg: log.append(f'  {os.path.basename(src)}：{p.id} 跟桌機版不同 → 不套')
                continue
            if p.id in over: g.set_acc(q.pos_acc, over[p.id])
            if p.id in wchg and q.j_acc is not None:
                g.set_acc(q.j_acc, wchg[p.id][0]); g.set_acc(q.w_acc, wchg[p.id][1])
        g.save(dst); outs.append(dst)
    return outs, log

# ---------------------------------------------------------------------------------------------
# 命令列
# ---------------------------------------------------------------------------------------------
def resolve(arg, rules):
    if arg in rules['models']: return arg, None
    ap = os.path.abspath(arg)
    for k, v in rules['models'].items():
        if os.path.abspath(os.path.join(ROOT, v['file'])) == ap: return k, None
    for k, v in rules['models'].items():   # 已修過的 _armor.glb → 用原本的規則
        if os.path.basename(ap).replace('_armor', '') == os.path.basename(v['file']): return k, ap
    # V0.3.12 稽核加：同一個模型的其他畫質（手機 _m、極高 _u、舊怪物 _l／_m）→ 用原檔的規則（節點名一樣）
    import re as _re
    for k, v in rules['models'].items():
        b0 = os.path.splitext(os.path.basename(v['file']))[0]
        if _re.fullmatch(_re.escape(b0) + r'(_m|_u|_l|_ac_l|_ac_m)(_armor)?\.glb', os.path.basename(ap)): return k, ap
    raise SystemExit(f'規則表裡找不到 {arg}（請先在 armor_rules.json 的 models 加一筆）')

def main():
    try: sys.stdout.reconfigure(encoding='utf-8')
    except Exception: pass
    ap = argparse.ArgumentParser(description='盔甲貼合檢查＋修正')
    ap.add_argument('cmd', choices=['audit', 'fix', 'all']); ap.add_argument('model', nargs='?')
    ap.add_argument('--out'); ap.add_argument('--anim', type=int, default=6); ap.add_argument('--json')
    a = ap.parse_args(); R = load_rules(); res = {}
    ids = list(R['models']) if a.cmd == 'all' else [a.model]
    jobs = []
    for x in ids:
        mid, path = resolve(x, R); jobs.append((mid, path, mid))
        if a.cmd != 'audit' and path is None and R['models'][mid].get('mobile'):   # 手機版（減面，頂點不同）各自修
            jobs.append((mid, os.path.join(ROOT, R['models'][mid]['mobile']), mid + '_m'))
    for mid, path, key in jobs:
        ctx = Ctx(mid, R, path); before = audit(ctx, n_anim=a.anim); sb = print_rep(before, '修前 ' if a.cmd != 'audit' else '')
        res[key] = {'before': before, 'before_sum': sb}
        if a.cmd == 'audit': continue
        if not any(ctx.T[t].get('fix') for pc in ctx.pieces for _, t in pc['prims']) or (sb['deficit_pct'] < 0.5 and not ctx.cfg.get('root_fix')):
            print('  （不需要修：間隙都夠／不是盔甲）'); continue
        outs, log = fix(ctx, a.out if (a.cmd == 'fix' and key == mid) else None, a.anim)
        print('\n'.join(log)); print('  輸出：' + '、'.join(os.path.relpath(o, ROOT) for o in outs))
        after = audit(Ctx(mid, R, outs[0]), n_anim=a.anim); sa = print_rep(after, '修後 ')
        res[key].update(after=after, after_sum=sa, outputs=[os.path.relpath(o, ROOT).replace('\\', '/') for o in outs], log=log)
    if a.json:
        json.dump(res, open(a.json, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=lambda o: o.tolist() if hasattr(o, 'tolist') else str(o))

if __name__ == '__main__':
    main()
