# -*- coding: utf-8 -*-
# =====================================================================================================
# anat_rom.py — 人形怪物「解剖學關節活動範圍（ROM）」檢查工具（2026-12-13 建）
# =====================================================================================================
# 【目的】
#   使用者規則：「所有的人體結構，你都要按照生物學的骨骼這些去做編輯，避免出現不符合人體工學的姿勢（除非是特殊設計）」。
#   這支程式讀遊戲用的怪物 GLB（fx3d/glbmon.js 格式：節點 pelvis/body/head/arm_l/r/fore_l/r/leg_l/r/shin_l/r，沒有蒙皮），檢查：
#     (a) 模型本身的靜態姿勢：每個關節角度有沒有超出人體 ROM、膝／肘有沒有往反方向彎、武器有沒有握在掌心、盾有沒有綁在前臂；
#     (b) 遊戲裡 glbmon.js 的程序動畫：把 ANIM 裡人形怪物的公式照抄成 Python（見 ANIM_*），
#         四種狀態（靜止／走路／攻擊／特殊）各取樣一個週期、每格 1/30 秒，用正向運動學算出每格的關節角度，報告超出 ROM 的關節、角度、幀數。
#
# 【用法】（一般 Python 3＋numpy；不需要 Blender，筆電跑就可以，幾秒）
#   python assets/models/src_monsters/anat_rom.py <模型.glb> [<模型.glb> ...] [--info <id>_info.json] [--anat] [--json 輸出.json] [--md 輸出.md]
#   例：python anat_rom.py assets/models/knight.glb assets/models/bench/methods/body-preset/knight.glb --md rom.md
#   --anat：動畫用「解剖修正版」公式（膝蓋只往後彎、skeleton 大腿擺幅 0.5）；不加＝舊公式。
#           glbmon.js 2026-12-13 起預設就是解剖修正版（網址 ?anat=0 才是舊公式）→ 檢查現行遊戲請加 --anat
#   同資料夾有 <id>_info.json（humanoid_from_body.py 輸出）會自動讀：有骨頭端點才能量腕、踝、頸、軀幹、拇指方向；舊模型沒有 → 這幾項跳過
#   種類（skeleton/jiangshi/knight/mirror）從根節點名字判斷
#
# 【輸出】印出表格；--json／--md 另存。每筆違規：關節、項目（屈曲／伸展／外展／內收／反向彎…）、角度（度）、上限、狀態、違規幀數／總幀數。
#
# 【座標】GLB（glTF）：+Y＝上、+Z＝角色前方、+X＝角色左手邊（Blender −Y 朝前 → glTF +Z）。
#   three.js Euler 預設 'XYZ'＝矩陣 Rx·Ry·Rz；節點 rotation.x 正值＝把朝下的肢體往後擺（大腿往後＝髖伸展），負值＝往前（屈曲）。
#
# 【ROM 參考值】（度；主動活動範圍的常用正常值）
#   來源：
#   [AAOS] American Academy of Orthopaedic Surgeons, "Joint Motion: Method of Measuring and Recording", 1965（復健科、骨科最常引用的正常值表）
#   [NW]   Norkin CC, White DJ, "Measurement of Joint Motion: A Guide to Goniometry", 5th ed., F.A. Davis, 2016（各關節量角方法與正常值）
#   [Soucie] Soucie JM et al., "Range of motion measurements: reference values and a database for comparison studies", Haemophilia 17(3):500-507, 2011（美國 CDC 674 位健康人的實測）
#   數值取自上述教科書常用表（AAOS 為主，膝、肘過伸取 NW／Soucie 的一般上限）；這裡是憑既有知識整理，沒有重新上網核對原文頁碼。
#   遊戲怪物不是精確醫學模型 → 判定時另加容許誤差 TOL＝5°（量測來自低面數網格的估計點，本身有幾度誤差）。
# =====================================================================================================
import sys, os, json, math, re, struct
import numpy as np

ROM = {   # 關節: {動作: 上限度數}
    'neck':     {'屈曲': 45, '伸展': 45, '側彎': 45, '旋轉': 60},               # 頸椎 [AAOS]
    'trunk':    {'屈曲': 80, '伸展': 25, '側彎': 35, '旋轉': 45},               # 胸腰椎 [AAOS]
    'shoulder': {'屈曲': 180, '伸展': 60, '外展': 180, '內收': 30, '內旋': 70, '外旋': 90},   # 肩 [AAOS]
    'elbow':    {'屈曲': 150, '過伸': 10},                                      # 肘：屈曲 150 [AAOS]，過伸一般 ≤10（女性／過動體質可到 15）[NW]
    'forearm':  {'旋前': 80, '旋後': 80},                                       # 前臂 [AAOS]（點資料量不到，只列出）
    'wrist':    {'屈曲': 80, '伸展': 70, '橈偏': 20, '尺偏': 30, '合計': 80},   # 腕 [AAOS]；只量得到「手軸跟前臂夾角」→ 用合計 80
    'hip':      {'屈曲': 120, '伸展': 30, '外展': 45, '內收': 30, '內旋': 45, '外旋': 45},   # 髖 [AAOS]
    'knee':     {'屈曲': 135, '過伸': 10},                                      # 膝：屈曲 135 [AAOS]，過伸 ≤10 [NW/Soucie]
    'ankle':    {'背屈': 20, '蹠屈': 50},                                       # 踝 [AAOS]
}
TOL = 5.0
# 方向性：肘只能往前（掌側）彎、膝只能往後彎。允許上臂／大腿自轉讓彎曲平面偏轉：肘 = 肱骨內旋 70／外旋 90 → 偏離「前方」超過 110° 才算反向；
#         膝 = 髖內外旋 45 → 偏離「後方」超過 65° 才算反向（都含 20° 容許）
ELBOW_DIR_MAX, KNEE_DIR_MAX = 110.0, 65.0
HUMANOID = ('skeleton', 'jiangshi', 'knight', 'mirror')
D = math.degrees

# ---------------------------------------------------------------------------------------------
# GLB 讀取
# ---------------------------------------------------------------------------------------------
def load_glb(path):
    """讀 GLB：回傳 (json, 二進位區)。"""
    b = open(path, 'rb').read(); n = struct.unpack('<I', b[12:16])[0]
    j = json.loads(b[20:20 + n]); bin_ = b[20 + n + 8:]
    return j, bin_

def q2m(q):
    """四元數 (x,y,z,w) → 3×3 旋轉矩陣。"""
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])

def euler_xyz(rx, ry, rz):
    """three.js Euler 'XYZ' → 矩陣（Rx·Ry·Rz）。"""
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]]); Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]); Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Rx @ Ry @ Rz

class Model:
    """一隻怪物：節點樹（區域 T、R、S）、每個網格節點的頂點（區域座標）、名字（去掉 Blender 的 .001 尾碼）。"""
    def __init__(self, path):
        j, bin_ = load_glb(path); self.path = path; self.j = j
        self.nodes = j['nodes']; self.parent = {}
        for i, n in enumerate(self.nodes):
            for c in n.get('children', []): self.parent[c] = i
        self.name = [re.sub(r'\.\d{3}$', '', n.get('name', '')) for n in self.nodes]
        self.root = j['scenes'][0]['nodes'][0]; self.kind = self.name[self.root]
        self.T = [np.array(n.get('translation', [0, 0, 0]), float) for n in self.nodes]
        self.R = [q2m(n['rotation']) if 'rotation' in n else np.eye(3) for n in self.nodes]
        self.S = [np.array(n.get('scale', [1, 1, 1]), float) for n in self.nodes]
        self.verts = {}
        for i, n in enumerate(self.nodes):
            if 'mesh' not in n: continue
            vs = []
            for pr in j['meshes'][n['mesh']]['primitives']:
                a = j['accessors'][pr['attributes']['POSITION']]; bv = j['bufferViews'][a['bufferView']]
                o = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
                vs.append(np.frombuffer(bin_, np.float32, a['count'] * 3, o).reshape(-1, 3).astype(float))
            self.verts[i] = np.vstack(vs)
        self.idx = {}
        for i, nm in enumerate(self.name):   # 跟 glbmon 一樣：同名取第一個（深度優先）
            pass
        order = []
        def walk(i):
            order.append(i)
            for c in self.nodes[i].get('children', []): walk(c)
        walk(self.root); self.order = order
        for i in order: self.idx.setdefault(self.name[i], i)

    def world(self, anim=None):
        """每個節點的世界矩陣（4×4）。anim＝{節點名: (rx,ry,rz)}：glbmon 會直接設 rotation → 取代原本的旋轉。"""
        W = {}
        for i in self.order:
            R = self.R[i]
            if anim and self.name[i] in anim and self.idx.get(self.name[i]) == i: R = euler_xyz(*anim[self.name[i]])
            M = np.eye(4); M[:3, :3] = R * self.S[i]; M[:3, 3] = self.T[i]
            W[i] = (W[self.parent[i]] @ M) if i in self.parent else M
        return W

    def node(self, nm):
        """節點索引（找不到回傳 None）。"""
        return self.idx.get(nm)

    def subtree_verts(self, nm, W, stop=(), skip=()):
        """某節點底下所有網格的世界頂點；遇到 stop 裡的節點（下一節肢體）或名字符合 skip 的子樹就不往下。"""
        out = []
        def walk(i, top):
            if not top and (self.name[i] in stop or any(re.match(s, self.name[i]) for s in skip)): return
            if i in self.verts:
                v = self.verts[i]; out.append(v @ W[i][:3, :3].T + W[i][:3, 3])
            for c in self.nodes[i].get('children', []): walk(c, False)
        i = self.node(nm)
        if i is not None: walk(i, True)
        return np.vstack(out) if out else np.zeros((0, 3))

# ---------------------------------------------------------------------------------------------
# 向量小工具
# ---------------------------------------------------------------------------------------------
def nz(v):
    """正規化（零向量回傳原樣）。"""
    n = np.linalg.norm(v); return v / n if n > 1e-9 else v

def ang(a, b):
    """兩向量夾角（度）。"""
    return D(math.acos(max(-1.0, min(1.0, float(np.dot(nz(a), nz(b)))))))

def rot_between(a, b):
    """把單位向量 a 轉到 b 的最小旋轉矩陣（Rodrigues）。用來算「肢體擺動後」的前／後方向（不含自轉）。"""
    a, b = nz(a), nz(b); v = np.cross(a, b); c = float(np.dot(a, b))
    if c < -0.9999:
        p = nz(np.cross(a, [1, 0, 0] if abs(a[0]) < 0.9 else [0, 1, 0])); return 2 * np.outer(p, p) - np.eye(3)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K / (1 + c)

# ---------------------------------------------------------------------------------------------
# 地標：每個關節點「屬於哪個節點」＋在那個節點的區域座標（動畫時跟著節點動）
# ---------------------------------------------------------------------------------------------
WEAPON = (r'^(sword|shield|blade|guard|grip|pommel|fuller|shieldplate|shieldboss|shieldrune|nail_|mirror_)',)

def band_centroid(V, a, b, frac, width=0.06):
    """肢體末端點的估計：頂點中，沿 a→b 方向投影在 frac 位置（0＝a、1＝最遠點）附近的那圈頂點平均。"""
    if len(V) == 0: return None
    d = nz(b - a); t = (V - a) @ d; L = t.max()
    if L <= 0: return None
    m = np.abs(t - frac * L) < width * L
    if m.sum() >= 3: return V[m].mean(0)
    # 低面數稜柱（舊版骷髏的脛骨）中段沒有頂點 → 改取投影位置最接近 frac 的 8 個頂點
    return V[np.argsort(np.abs(t - frac * L))[:8]].mean(0)

def landmarks(m, info=None):
    """靜態姿勢的關節地標（世界座標）。回傳 {名: (節點名, 世界點)}。
    肩／肘／髖／膝／頸＝節點樞紐；腕、踝：有 info（新版）用骨頭端點，沒有（舊版）用肢體網格末端 80% 處那圈頂點的平均估計。"""
    W = m.world(); P = lambda nm: W[m.node(nm)][:3, 3].copy() if m.node(nm) is not None else None
    L = {}
    tog = None
    if info and 'bones' in info:   # Blender (x,y,z) → glTF (x, z+dz, -y)
        dz = info.get('dz', 0.0)
        tog = lambda p: np.array([p[0], p[2] + dz, -p[1]])
        B = {k: (tog(v[0]), tog(v[1])) for k, v in info['bones'].items()}
    for s in 'lr':
        L['shoulder_' + s] = ('arm_' + s, P('arm_' + s)); L['elbow_' + s] = ('fore_' + s, P('fore_' + s))
        L['hip_' + s] = ('leg_' + s, P('leg_' + s)); L['knee_' + s] = ('shin_' + s, P('shin_' + s))
        if tog:
            L['wrist_' + s] = ('fore_' + s, B['hand_' + s][0]); L['knuckle_' + s] = ('fore_' + s, B['middle_01_' + s][0])
            L['thumb_' + s] = ('fore_' + s, B['thumb_01_' + s][0])
            L['ankle_' + s] = ('shin_' + s, B['foot_' + s][0]); L['toe_' + s] = ('shin_' + s, B['ball_' + s][0])
        else:
            if P('fore_' + s) is not None:
                V = m.subtree_verts('fore_' + s, W, skip=WEAPON)
                far = V[np.argmax(np.linalg.norm(V - P('fore_' + s), axis=1))] if len(V) else None
                L['wrist_' + s] = ('fore_' + s, band_centroid(V, P('fore_' + s), far, 0.75) if far is not None else None)
            if P('shin_' + s) is not None:
                V = m.subtree_verts('shin_' + s, W, skip=WEAPON)
                if len(V):
                    sole = V[np.argmin(V[:, 1])]; k = P('shin_' + s); low = np.array([k[0], sole[1], k[2]])
                    # 腿被袍子蓋住、只剩鞋子的（舊版殭屍：大腿沒有網格、膝樞紐離地 15 cm）→ 量不到小腿方向，跳過（不然會把鞋尖當腳踝、誤判膝過伸）
                    thigh = m.subtree_verts('leg_' + s, W, stop=('shin_' + s,), skip=WEAPON)
                    if len(thigh) and V[:, 1].max() - V[:, 1].min() >= 0.3 * (k[1] - sole[1]):   # 大腿沒有網格＝腿整個藏在袍子裡，樞紐是假的
                        L['ankle_' + s] = ('shin_' + s, band_centroid(V, k, low, 0.8))
    L['neck'] = ('head', P('head')); L['trunk'] = ('body', P('body'))
    if tog:
        L['head_tail'] = ('head', B['head'][1]); L['neck_base'] = ('body', B['neck_01'][0]); L['spine_base'] = ('body', B['spine_01'][0])
    return {k: v for k, v in L.items() if v[1] is not None and v[0] is not None and m.node(v[0]) is not None}

def localize(m, L):
    """地標換成所屬節點的區域座標（之後套動畫的世界矩陣就能得到動畫中的位置）。"""
    W = m.world(); out = {}
    for k, (nm, p) in L.items():
        Mi = np.linalg.inv(W[m.node(nm)]); out[k] = (nm, (Mi @ np.append(p, 1))[:3])
    return out

def posed(m, Lloc, W):
    """動畫中（世界矩陣 W）各地標的世界座標。"""
    return {k: (W[m.node(nm)] @ np.append(p, 1))[:3] for k, (nm, p) in Lloc.items()}

# ---------------------------------------------------------------------------------------------
# 關節角度（解剖學定義）
# ---------------------------------------------------------------------------------------------
def frame_of(W, m, nm):
    """節點的旋轉（3×3，欄＝世界中的 +X 左、+Y 上、+Z 前）。找不到＝單位矩陣。"""
    i = m.node(nm); return W[i][:3, :3] / np.linalg.norm(W[i][:3, :3], axis=0) if i is not None else np.eye(3)

def limb_angles(u, s, kind):
    """肩／髖：u＝上臂（大腿）方向，在軀幹（骨盆）座標。回傳 dict(屈曲／伸展／外展／內收)（只回報有方向的那個）。
    屈曲＝矢狀面投影從正下方往前抬的角度；外展＝冠狀面投影往外抬的角度。只在另一個平面角度小時才判內收（手往前抬時越過中線是水平內收，不算）。"""
    sg = 1 if s == 'l' else -1
    fl = D(math.atan2(u[2], -u[1])); ab = D(math.atan2(sg * u[0], -u[1]))
    r = {}
    if fl >= 0: r['屈曲'] = fl
    else: r['伸展'] = -fl
    # 手臂往前抬超過 60° 時，冠狀面投影會變得很不穩（例如殭屍平舉 → 外展看起來像 100°）→ 這時不判外展／內收
    if abs(fl) < 60:
        if ab >= 0: r['外展'] = ab
        elif abs(fl) < 30: r['內收'] = -ab
    return r

def hinge(u, f, swing_ref, back):
    """（swing_ref 不是 None 時直接用它當正常彎曲方向）"""
    """肘／膝：u＝近端肢段方向、f＝遠端方向；回傳 (屈曲角, 彎曲方向偏離正常方向的角度)。
    正常方向＝把「站直時的前方（肘）／後方（膝）」跟著近端肢段擺過去（最小旋轉，不含自轉）。"""
    fl = ang(u, f); b = f - np.dot(f, nz(u)) * nz(u)
    if np.linalg.norm(b) < 1e-6 or fl < 8: return fl, 0.0
    ref = swing_ref if swing_ref is not None else rot_between(np.array([0, -1, 0]), u) @ np.array([0, 0, -1.0 if back else 1.0])
    return fl, ang(b, ref)

def measure(m, P, W, static_info=None, refs=None):
    """一個姿勢（P＝地標世界座標、W＝節點世界矩陣）量所有關節角度 → [(關節, 動作, 角度)]。
    refs：動畫時用——肘／膝的「正常彎曲方向」在靜態姿勢算好、存在上臂／大腿節點的區域座標，跟著節點一起轉。
    （第一版每格重新用「從正下方的最小旋轉」推參考方向，knight 舉劍到頭上那格參考方向翻掉，誤判肘反向彎；前臂明明沒動。）"""
    def ref_of(key, s, Fr):
        if not refs or (key, s) not in refs: return None
        nm = ('arm_' if key == 'elbow' else 'leg_') + s; R = frame_of(W, m, nm)
        return Fr.T @ (R @ refs[(key, s)])
    out = []
    Ft = frame_of(W, m, 'body'); Fp = frame_of(W, m, 'pelvis')
    for s in 'lr':
        if 'shoulder_' + s in P and 'elbow_' + s in P:
            u = Ft.T @ nz(P['elbow_' + s] - P['shoulder_' + s])
            for k, v in limb_angles(u, s, 'shoulder').items(): out.append(('肩_' + s, k, v))
            if 'wrist_' + s in P:
                f = Ft.T @ nz(P['wrist_' + s] - P['elbow_' + s]); fl, dv = hinge(u, f, ref_of('elbow', s, Ft), back=False)
                if dv > ELBOW_DIR_MAX: out.append(('肘_' + s, '反向彎', fl))
                else: out.append(('肘_' + s, '屈曲', fl))
                if 'knuckle_' + s in P:
                    out.append(('腕_' + s, '合計', ang(P['wrist_' + s] - P['elbow_' + s], P['knuckle_' + s] - P['wrist_' + s])))
        if 'hip_' + s in P and 'knee_' + s in P:
            t = Fp.T @ nz(P['knee_' + s] - P['hip_' + s])
            for k, v in limb_angles(t, s, 'hip').items(): out.append(('髖_' + s, k, v))
            if 'ankle_' + s in P:
                sh = Fp.T @ nz(P['ankle_' + s] - P['knee_' + s]); fl, dv = hinge(t, sh, ref_of('knee', s, Fp), back=True)
                if dv > KNEE_DIR_MAX: out.append(('膝_' + s, '反向彎（過伸）', fl))
                else: out.append(('膝_' + s, '屈曲', fl))
                if 'toe_' + s in P:
                    a = ang(P['ankle_' + s] - P['knee_' + s], P['toe_' + s] - P['ankle_' + s])   # 站直腳掌平放時約 90°
                    if a < 90: out.append(('踝_' + s, '背屈', 90 - a))
                    else: out.append(('踝_' + s, '蹠屈', a - 90))
    # 頸、軀幹：用骨頭（新版才有）量靜態；動畫的部分用 head／body 節點相對父節點的旋轉加上去
    if 'head_tail' in P and 'neck' in P:
        h = Ft.T @ nz(P['head_tail'] - P['neck']); fl = D(math.atan2(h[2], h[1])) + 2.6   # MPFB 靜止時頭骨往後 2.6°＝中立
        out.append(('頸', '屈曲' if fl >= 0 else '伸展', abs(fl))); out.append(('頸', '側彎', abs(D(math.atan2(h[0], h[1])))))
    if 'neck_base' in P and 'spine_base' in P:
        sp = Fp.T @ nz(P['neck_base'] - P['spine_base']); fl = D(math.atan2(sp[2], sp[1])) - 4.7   # MPFB 靜止時脊柱往前 4.7°＝中立
        out.append(('軀幹', '屈曲' if fl >= 0 else '伸展', abs(fl))); out.append(('軀幹', '側彎', abs(D(math.atan2(sp[0], sp[1])))))
    # 頭、軀幹的自轉（旋轉）：節點相對父節點的 yaw
    Fh = frame_of(W, m, 'head'); rel = Ft.T @ Fh @ np.array([0, 0, 1.0]); out.append(('頸', '旋轉', abs(D(math.atan2(rel[0], rel[2])))))
    rel2 = Fp.T @ Ft @ np.array([0, 0, 1.0]); out.append(('軀幹', '旋轉', abs(D(math.atan2(rel2[0], rel2[2])))))
    return out

JOINT_KEY = {'肩': 'shoulder', '肘': 'elbow', '腕': 'wrist', '髖': 'hip', '膝': 'knee', '踝': 'ankle', '頸': 'neck', '軀幹': 'trunk'}
def limit_of(joint, motion):
    """關節＋動作 → ROM 上限（度；None＝不檢查）。反向彎 → 用過伸上限。"""
    k = JOINT_KEY[joint.split('_')[0]]
    if '反向彎' in motion: return ROM[k].get('過伸', 0)
    return ROM[k].get(motion)

# ---------------------------------------------------------------------------------------------
# 武器、盾（靜態）
# ---------------------------------------------------------------------------------------------
def grip_check(m, P):
    """武器有沒有握在掌心、方向合不合理；盾有沒有綁在前臂。回傳 [(項目, 數值, 是否違規, 說明)]。"""
    W = m.world(); out = []
    for wn, side in (('sword', None), ('shield', None)):
        i = m.node(wn)
        if i is None: continue
        # 掛在哪隻前臂底下
        j = i; side = None
        while j in m.parent:
            j = m.parent[j]
            if m.name[j] in ('fore_l', 'fore_r'): side = m.name[j][-1]; break
        if side is None or 'wrist_' + side not in P: continue
        el, wr = P['elbow_' + side], P['wrist_' + side]; fa = nz(wr - el)
        if wn == 'sword':
            g = m.node('grip'); gv = m.subtree_verts('grip', W) if g is not None else np.zeros((0, 3))
            gc = gv.mean(0) if len(gv) else W[i][:3, 3]
            fist = (wr + (P['knuckle_' + side] - wr) * 0.65) if 'knuckle_' + side in P else wr + fa * 0.06
            dist = float(np.linalg.norm(gc - fist)); blade = nz(W[i][:3, :3] @ np.array([0, 1.0, 0]))   # 刃沿區域 +Y（Blender +Z）
            a = ang(fa, blade)
            out.append(('劍：握把中心到拳心距離（cm）', round(dist * 100, 1), dist > 0.05, '>5 cm＝沒握在手裡'))
            out.append(('劍：刃跟前臂延長線夾角（度）', round(a, 1), not (10 <= a <= 110), '錘握＋腕尺偏可做到約 15～110°'))
            if 'thumb_' + side in P:
                th = P['thumb_' + side] - fist; th = nz(th - np.dot(th, fa) * fa)
                out.append(('劍：刃在拇指側（cos）', round(float(np.dot(blade, th)), 2), float(np.dot(blade, th)) < 0, '負＝刃從小指側伸出（反手握）'))
        else:
            pv = m.subtree_verts('shieldplate', W)   # 盾心＝盾板本身（不含前面的符文、盾心凸起）
            if not len(pv): pv = m.subtree_verts('shield', W)
            sc = (pv.min(0) + pv.max(0)) / 2 if len(pv) else W[i][:3, 3]
            nrm = nz(W[i][:3, :3] @ np.array([0, 0, 1.0]))   # 盾板薄的方向＝區域 Z（Blender −Y）
            c = el + fa * np.dot(sc - el, fa); d = float(np.linalg.norm(sc - c)); t = float(np.dot(sc - el, fa) / max(1e-6, np.linalg.norm(wr - el)))
            a = ang(nrm, fa)
            out.append(('盾：盾心到前臂軸距離（cm）', round(d * 100, 1), d > 0.12, '>12 cm＝浮在手臂外'))
            out.append(('盾：盾心在前臂上的位置（0＝肘、1＝腕）', round(t, 2), not (-0.1 <= t <= 1.2), '超出＝沒綁在前臂'))
            out.append(('盾：盾面法線跟前臂夾角（度）', round(a, 1), abs(a - 90) > 35, '前臂要貼著盾背（約 90°）'))
    return out

# ---------------------------------------------------------------------------------------------
# glbmon.js 程序動畫（照抄 fx3d/glbmon.js 的 ANIM；anat=True＝解剖修正版＝glbmon 預設，anat=False＝?anat=0 的舊公式）
# ---------------------------------------------------------------------------------------------
def anim_frames(kind, anat=False):
    """產生 {狀態: [每格 {節點名: (rx,ry,rz)}]}。每個狀態一個週期、每格 1/30 秒。
    靜止 4 秒；走路 2 個步伐週期；攻擊 attack 0→1（1 秒）；特殊 special 0→1 後維持（1.5 秒，含 glbmon 的平滑）；殭屍另有跳一次（hop 0→1）、暴走（rage）。"""
    dt = 1 / 30.0; S = {}
    def run(state_fn, secs):
        fr = []; P = {}; t = 0.0
        for k in range(int(secs / dt) + 1):
            st = state_fn(k * dt); R = {}
            step(kind, P, st, t, dt, R, anat); fr.append(R); t += dt
        return fr
    period = {'knight': 2 * math.pi / 6, 'skeleton': 2 * math.pi / 9, 'mirror': 2 * math.pi / 3.6, 'jiangshi': 1.0}[kind]
    S['靜止'] = run(lambda x: {}, 4.0)
    S['走路'] = run(lambda x: {'moving': True, 'speed': 1}, 2 * period)
    S['攻擊'] = run(lambda x: {'attack': min(1.0, x)}, 1.0)
    S['特殊'] = run(lambda x: {'special': 1.0}, 1.5)
    if kind == 'jiangshi':
        S['跳'] = run(lambda x: {'hop': min(1.0, x / 0.8)}, 0.8)
        S['暴走'] = run(lambda x: {'rage': True}, 2.0)
    return S

def step(kind, P, s, t, dt, R, anat):
    """一格動畫：照 glbmon.js ANIM[kind] 的公式，把各節點的 rotation 寫進 R。P＝跨幀狀態（盾、防禦的平滑量）。"""
    def setr(n, x=0.0, y=0.0, z=0.0): R[n] = (x, y, z)
    mv = s.get('moving'); a = s.get('attack', 0) or 0; sp = s.get('special', 0) or 0
    # anat：膝蓋只往後彎（glbmon 原本 shin.rotation.x 用負號＝小腿往前擺＝膝過伸，見 SUMMARY）
    ks = 1.0 if anat else -1.0
    if kind == 'knight':
        w = math.sin(t * 6) if mv else 0.0
        setr('leg_l', w * 0.45); setr('leg_r', -w * 0.45)
        setr('shin_l', ks * max(0, -w) * 0.5); setr('shin_r', ks * max(0, w) * 0.5)
        arx = -w * 0.25 + ((-2.4 * a / 0.4) if a < 0.4 else (-2.4 + 3.2 * (a - 0.4) / 0.6)) if a > 0 else -w * 0.25
        setr('arm_r', arx)
        k = P['k'] = P.get('k', 0) + (sp - P.get('k', 0)) * min(1, dt * 10)
        setr('arm_l', w * 0.25 - k * 1.2, 0, k * 0.5)
        setr('body', 0, math.sin(t * 6) * (0.06 if mv else 0) - a * 0.3, 0)
        setr('head', 0, math.sin(t * 0.8) * 0.12, 0)
    elif kind == 'skeleton':
        w = math.sin(t * 9) if mv else 0.0
        la = 0.5 if anat else 0.6   # ?anat=1：髖伸展 ≤30°
        setr('leg_l', w * la); setr('leg_r', -w * la)
        setr('shin_l', ks * max(0, -w) * 0.7); setr('shin_r', ks * max(0, w) * 0.7)
        arx = -w * 0.4 + (((-2.2 * a / 0.4) if a < 0.4 else (-2.2 + 3.0 * (a - 0.4) / 0.6)) if a > 0 else 0)
        setr('arm_r', arx); setr('arm_l', w * 0.4)
        setr('body', 0, w * 0.1 - a * 0.3, math.sin(t * 4.5) * 0.04)
        setr('head', 0, math.sin(t * 1.7) * 0.2, math.sin(t * 5.3) * 0.06)
    elif kind == 'mirror':
        w = math.sin(t * 3.6) if mv else 0.0
        g = P['g'] = P.get('g', 0) + (sp - P.get('g', 0)) * min(1, dt * 8)
        setr('leg_l', w * 0.3); setr('leg_r', -w * 0.3)
        setr('arm_l', -w * 0.2 - g * 1.3, g * 0.7, 0)
        setr('arm_r', w * 0.2 - g * 1.3 - (math.sin(a * math.pi) * 1.6 if a > 0 else 0), -g * 0.7, 0)
        setr('body', 0, w * 0.05 - a * 0.25, 0)
        setr('head', 0, math.sin(t * 0.6) * 0.2, 0)
    elif kind == 'jiangshi':
        h = s.get('hop', 0) or 0; r = 1 if s.get('rage') else 0; up = math.sin(h * math.pi)
        setr('body', -up * 0.08 + a * 0.25, 0, math.sin(t * 17) * 0.03 if r else 0)
        arm = -up * 0.15 - math.sin(a * math.pi) * 0.7
        setr('arm_l', arm); setr('arm_r', arm)
        setr('head', math.sin(t * 13) * 0.08 if r else 0, 0, math.sin(t * 9) * 0.18 if r else math.sin(t * 0.9) * 0.04)

# ---------------------------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------------------------
def check(path, info=None, anat=False):
    """檢查一個 GLB：回傳 dict(kind, static＝靜態違規, grip＝握持檢查, anim＝{狀態: 違規}, n_static, n_anim, n_grip)。"""
    m = Model(path); kind = m.kind
    if info is None:
        ip = path[:-4] + '_info.json'
        if os.path.isfile(ip): info = json.load(open(ip, encoding='utf8'))
    L = landmarks(m, info); W0 = m.world(); P0 = {k: v[1] for k, v in L.items()}
    rep = dict(path=path, kind=kind, has_info=bool(info and 'bones' in info), static=[], static_all=[], grip=grip_check(m, P0), anim={})
    for j_, mo, v in measure(m, P0, W0):
        lim = limit_of(j_, mo); rep['static_all'].append((j_, mo, round(v, 1), lim))
        if lim is not None and v > lim + TOL: rep['static'].append((j_, mo, round(v, 1), lim))
    refs = {}
    for s_ in 'lr':   # 靜態的正常彎曲方向 → 存成上臂／大腿節點區域座標
        for key, a_, b_, nm, back, Fn in (('elbow', 'shoulder_', 'elbow_', 'arm_', False, 'body'), ('knee', 'hip_', 'knee_', 'leg_', True, 'pelvis')):
            if a_ + s_ in P0 and b_ + s_ in P0 and m.node(nm + s_) is not None:
                F = frame_of(W0, m, Fn); u = F.T @ nz(P0[b_ + s_] - P0[a_ + s_])
                rw = F @ (rot_between(np.array([0, -1.0, 0]), u) @ np.array([0, 0, -1.0 if back else 1.0]))
                refs[(key, s_)] = frame_of(W0, m, nm + s_).T @ rw
    if kind in HUMANOID:
        Ll = localize(m, L)
        for st, frames in anim_frames(kind, anat).items():
            agg = {}
            for R in frames:
                W = m.world(R); P = posed(m, Ll, W)
                for j_, mo, v in measure(m, P, W, refs=refs):
                    lim = limit_of(j_, mo)
                    if lim is not None and v > lim + TOL:
                        a = agg.setdefault((j_, mo), [0, 0.0, lim]); a[0] += 1; a[1] = max(a[1], v)
            rep['anim'][st] = [(j_, mo, round(a[1], 1), a[2], a[0], len(frames)) for (j_, mo), a in sorted(agg.items())]
    rep['n_static'] = len(rep['static']); rep['n_grip'] = sum(1 for g in rep['grip'] if g[2])
    rep['n_anim'] = sum(len(v) for v in rep['anim'].values()); rep['n_anim_frames'] = sum(x[4] for v in rep['anim'].values() for x in v)
    return rep

def to_md(reps):
    """報告轉 Markdown。"""
    L = ['# 解剖 ROM 檢查報告（anat_rom.py）', '', '容許誤差 %.0f°；ROM 上限見 anat_rom.py 的 ROM 表（AAOS 1965、Norkin & White 2016、Soucie 2011）。' % TOL, '']
    for r in reps:
        L += ['## %s（%s）' % (r['kind'], r['path']), '',
              '- 靜態違規 %d、握持／盾違規 %d、動畫違規 %d 項（共 %d 格）%s' % (r['n_static'], r['n_grip'], r['n_anim'], r['n_anim_frames'], '' if r['has_info'] else '；沒有 info → 腕、踝、頸、軀幹靜態不量'), '']
        L += ['| 靜態 | 動作 | 角度 | 上限 |', '|---|---|---|---|'] + ['| %s | %s | %s | %s |' % x for x in r['static_all']] + ['']
        if r['grip']: L += ['| 握持／盾 | 數值 | 違規 | 說明 |', '|---|---|---|---|'] + ['| %s | %s | %s | %s |' % (a, b, '**是**' if c else '否', d) for a, b, c, d in r['grip']] + ['']
        for st, v in r['anim'].items():
            L.append('- 動畫「%s」：' % st + ('無違規' if not v else '；'.join('%s %s 最大 %.0f°（上限 %s）%d/%d 格' % x for x in v)))
        L.append('')
    return '\n'.join(L)

if __name__ == '__main__':
    args = sys.argv[1:]; opt = {}; files = []
    i = 0
    while i < len(args):
        if args[i] in ('--json', '--md', '--info'): opt[args[i][2:]] = args[i + 1]; i += 2
        elif args[i] == '--anat': opt['anat'] = True; i += 1
        else: files.append(args[i]); i += 1
    info = json.load(open(opt['info'], encoding='utf8')) if 'info' in opt else None
    reps = [check(f, info, opt.get('anat', False)) for f in files]
    for r in reps:
        print('%-9s 靜態 %d  握持 %d  動畫 %d 項／%d 格  %s' % (r['kind'], r['n_static'], r['n_grip'], r['n_anim'], r['n_anim_frames'], r['path']))
        for x in r['static']: print('   靜態', x)
        for x in r['grip']:
            if x[2]: print('   握持', x)
        for st, v in r['anim'].items():
            for x in v: print('   動畫', st, x)
    if 'json' in opt: json.dump(reps, open(opt['json'], 'w', encoding='utf8'), ensure_ascii=False, indent=1, default=float)
    if 'md' in opt: open(opt['md'], 'w', encoding='utf8').write(to_md(reps))
