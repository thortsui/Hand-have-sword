# -*- coding: utf-8 -*-
"""V0.3.17 手部模型：共用程式（純 numpy；Blender 專用的部分在 build_hand.py）

座標：
  glTF 座標（公尺）＝ WebXR generic-hand right.glb 的骨架空間（手指往 -y、手腕在 y≈0.056）。
  手掌座標 LVN（毫米，原點＝wrist 關節）：
    L＝小指根 → 食指根（往拇指那側為 +）、V＝手腕 → 中指根（往指尖為 +）、N＝L×V＝手心法線（手心那面為 +，手背為 −）。
骨架完全照抄原檔：25 個 joint 名稱、平的層級（全部是 Armature 的子節點）、rest 位置與旋轉、inverseBindMatrices。
"""
import json, struct, math
import numpy as np

ROOT = r'D:/Documents/ThorWorkSpace/MR Sword game'
GLB_SRC = ROOT + '/app/.cache/vendor/cdn.jsdelivr.net/npm/@webxr-input-profiles/assets@1.0/dist/profiles/generic-hand/right.glb'
FINGERS = ['index', 'middle', 'ring', 'pinky']
SEG = ['metacarpal', 'phalanx-proximal', 'phalanx-intermediate', 'phalanx-distal', 'tip']
TSEG = ['metacarpal', 'phalanx-proximal', 'phalanx-distal', 'tip']


def jn(f, s):
    return ('thumb-' if f == 'thumb' else f + '-finger-') + s


def chain_names(f):
    return [jn(f, s) for s in (TSEG if f == 'thumb' else SEG)]


# ---------------- glb 讀寫 ----------------
def read_glb(path):
    b = open(path, 'rb').read()
    jl = struct.unpack('<I', b[12:16])[0]
    j = json.loads(b[20:20 + jl])
    return j, b[20 + jl + 8:]


def accessor(j, binb, i):
    a = j['accessors'][i]; bv = j['bufferViews'][a['bufferView']]
    n = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}[a['type']]
    dt = {5126: np.float32, 5121: np.uint8, 5123: np.uint16, 5125: np.uint32}[a['componentType']]
    return np.frombuffer(binb, dt, a['count'] * n, bv.get('byteOffset', 0) + a.get('byteOffset', 0)).reshape(a['count'], n).copy()


def q2m(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


class Ref:
    """原本的 generic-hand：骨架、IBM、原網格"""
    def __init__(self, path=GLB_SRC):
        self.j, self.bin = read_glb(path)
        j = self.j
        self.skin = j['skins'][0]
        self.jidx = self.skin['joints']
        self.names = [j['nodes'][k]['name'] for k in self.jidx]
        self.pos = {j['nodes'][k]['name']: np.array(j['nodes'][k]['translation'], float) for k in self.jidx}
        self.rot = {j['nodes'][k]['name']: np.array(j['nodes'][k]['rotation'], float) for k in self.jidx}
        self.ibm = accessor(j, self.bin, self.skin['inverseBindMatrices']).astype(float)
        pr = j['meshes'][0]['primitives'][0]
        self.P = accessor(j, self.bin, pr['attributes']['POSITION']).astype(float)
        self.idx = accessor(j, self.bin, pr['indices']).reshape(-1, 3).astype(np.int64)
        self.JI = accessor(j, self.bin, pr['attributes']['JOINTS_0']).astype(np.int64)
        self.JW = accessor(j, self.bin, pr['attributes']['WEIGHTS_0']).astype(float)
        w = self.pos['wrist']
        X = self.pos['index-finger-phalanx-proximal'] - self.pos['pinky-finger-phalanx-proximal']
        Y = self.pos['middle-finger-phalanx-proximal'] - w; Y /= np.linalg.norm(Y)
        X = X - Y * (X @ Y); X /= np.linalg.norm(X)
        self.w, self.X, self.Y, self.Z = w, X, Y, np.cross(X, Y)
        self.R = np.stack([self.X, self.Y, self.Z], 1)     # LVN(公尺) → glTF 偏移
        self.lvn = {k: self.to_lvn(v) for k, v in self.pos.items()}

    def to_g(self, lvn_mm):
        return self.w + (np.asarray(lvn_mm, float) / 1000.0) @ self.R.T

    def to_lvn(self, g):
        return ((np.asarray(g, float) - self.w) @ self.R) * 1000.0

    def check_ibm(self):
        """每個骨頭：世界矩陣 × IBM 應該 ＝ 單位矩陣（rest 時網格不動）"""
        errs = []
        for k, n in enumerate(self.names):
            M = np.eye(4); M[:3, :3] = q2m(self.rot[n]); M[:3, 3] = self.pos[n]
            I = self.ibm[k].reshape(4, 4).T     # glTF 是 column-major
            errs.append(np.abs(M @ I - np.eye(4)).max())
        return max(errs)


def write_glb(path, ref, P, N, idx, JI, JW, uv=None, col=None, tex=None, normal_tex=None, rough=0.6, name='hand'):
    """寫 glb：節點、骨架、IBM 直接照抄原檔；網格換新的。P/N 是 glTF 座標（公尺）。
    tex/normal_tex：JPEG/PNG 的 bytes（可省略）。col：COLOR_0（線性 0～1，可省略）。"""
    j0 = ref.j
    bins = []; views = []; accs = []

    def add(arr, comp, typ, target=None, minmax=False):
        a = np.ascontiguousarray(arr)
        raw = a.tobytes(); off = sum(len(x) for x in bins)
        pad = (-len(raw)) % 4
        bins.append(raw + b'\0' * pad)
        v = {'buffer': 0, 'byteOffset': off, 'byteLength': len(raw)}
        if target: v['target'] = target
        views.append(v)
        acc = {'bufferView': len(views) - 1, 'componentType': comp, 'count': int(a.shape[0]), 'type': typ}
        if minmax: acc['min'] = a.min(0).tolist(); acc['max'] = a.max(0).tolist()
        accs.append(acc); return len(accs) - 1

    def add_img(data):
        off = sum(len(x) for x in bins); pad = (-len(data)) % 4
        bins.append(data + b'\0' * pad); views.append({'buffer': 0, 'byteOffset': off, 'byteLength': len(data)})
        return len(views) - 1

    attrs = {'POSITION': add(P.astype(np.float32), 5126, 'VEC3', 34962, True),
             'NORMAL': add(N.astype(np.float32), 5126, 'VEC3', 34962)}
    if uv is not None: attrs['TEXCOORD_0'] = add(uv.astype(np.float32), 5126, 'VEC2', 34962)
    if col is not None: attrs['COLOR_0'] = add(col.astype(np.float32), 5126, 'VEC3', 34962)
    attrs['JOINTS_0'] = add(JI.astype(np.uint8), 5121, 'VEC4', 34962)
    attrs['WEIGHTS_0'] = add(JW.astype(np.float32), 5126, 'VEC4', 34962)
    ind = add(idx.reshape(-1).astype(np.uint16 if P.shape[0] < 65536 else np.uint32), 5123 if P.shape[0] < 65536 else 5125, 'SCALAR', 34963)
    ibm = add(ref.ibm.astype(np.float32), 5126, 'MAT4')
    mat = {'name': name + '_skin', 'pbrMetallicRoughness': {'baseColorFactor': [1, 1, 1, 1], 'metallicFactor': 0.0, 'roughnessFactor': rough}}
    images = []; textures = []
    if tex is not None:
        images.append({'bufferView': add_img(tex), 'mimeType': 'image/jpeg' if tex[:2] == b'\xff\xd8' else 'image/png'})
        textures.append({'source': len(images) - 1, 'sampler': 0}); mat['pbrMetallicRoughness']['baseColorTexture'] = {'index': len(textures) - 1}
    if normal_tex is not None:
        images.append({'bufferView': add_img(normal_tex), 'mimeType': 'image/jpeg' if normal_tex[:2] == b'\xff\xd8' else 'image/png'})
        textures.append({'source': len(images) - 1, 'sampler': 0}); mat['normalTexture'] = {'index': len(textures) - 1}
    nodes = [dict(n) for n in j0['nodes']]           # 0～24 骨頭、25 網格、26 Armature（照抄；骨頭位置用 ref.pos，改過長度時跟著改）
    for k in ref.jidx: nodes[k]['translation'] = [float(x) for x in ref.pos[nodes[k]['name']]]
    mesh_node = next(k for k, n in enumerate(nodes) if 'mesh' in n)
    nodes[mesh_node] = {'mesh': 0, 'name': 'r_handMeshNode', 'skin': 0}
    gl = {'asset': {'version': '2.0', 'generator': 'MR Sword game hand V0.3.17 (assets/models/hand/src)'},
          'scene': 0, 'scenes': j0['scenes'], 'nodes': nodes,
          'meshes': [{'name': name, 'primitives': [{'attributes': attrs, 'indices': ind, 'material': 0}]}],
          'materials': [mat], 'skins': [{'inverseBindMatrices': ibm, 'joints': ref.jidx, 'name': 'Armature'}],
          'accessors': accs, 'bufferViews': views}
    if images:
        gl['images'] = images; gl['textures'] = textures
        gl['samplers'] = [{'magFilter': 9729, 'minFilter': 9987, 'wrapS': 33071, 'wrapT': 33071}]
    binb = b''.join(bins)
    gl['buffers'] = [{'byteLength': len(binb)}]
    js = json.dumps(gl, separators=(',', ':')).encode()
    js += b' ' * ((-len(js)) % 4)
    out = struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(binb)) + struct.pack('<II', len(js), 0x4E4F534A) + js + struct.pack('<II', len(binb), 0x004E4942) + binb
    open(path, 'wb').write(out)
    return len(out)


# ---------------- 小工具 ----------------
def nrm(v):
    v = np.asarray(v, float); n = np.linalg.norm(v, axis=-1, keepdims=True); return v / np.maximum(n, 1e-12)


def orth(a, u):
    a = np.asarray(a, float); return nrm(a - u * np.sum(a * u, -1, keepdims=True))


def sstep(e0, e1, x):
    t = np.clip((np.asarray(x, float) - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)


def interp(x, xs, ys):
    return np.interp(x, xs, ys)


def rotm(axis, ang):
    a = nrm(axis); x, y, z = a; c, s = math.cos(ang), math.sin(ang); C = 1 - c
    return np.array([[c + x * x * C, x * y * C - z * s, x * z * C + y * s], [y * x * C + z * s, c + y * y * C, y * z * C - x * s], [z * x * C - y * s, z * y * C + x * s, c + z * z * C]])


# ---------------- V0.3.17b：手指長度照一般成人（關節到關節，毫米；指尖那節＝DIP／IP 到指尖皮膚） ----------------
# 參考（常用值，約）：指骨長 Buryanov & Kotiuk 2010（Int. J. Morphol. 28(3)：近節 I 32、II 40、III 45、IV 42、V 33；中節 II 23、III 27、IV 26、V 18；
#   遠節 I 22、II 16、III 17、IV 17、V 15；掌骨 I 46）＋指腹軟組織約 4～5 mm；男性 2D:4D ≈ 0.95～0.97（Manning 2002，無名指比食指長）；
#   小指尖約到無名指 DIP；中指最長。原 generic-hand：食指近節 45.3 太長（+11%）、拇指掌骨 32.5 太短（−29%，CMC 關節放得太靠指尖）。
FINGER_LEN = {'index': (41, 24, 21), 'middle': (46, 28, 22), 'ring': (43, 27, 22), 'pinky': (37, 20, 21), 'thumb': (46, 32, 26)}   # 拇指＝(掌骨, 近節, IP→指尖)
# V0.3.17c：改成照使用者的手（使用者：「用我的手」）——ref_private 兩張照片用 MediaPipe 標點、手心照與手背照平均，
#   以「食指 MCP～小指 MCP」換成模型的 60.7 mm（VRH_PALM 不動）；遠節＝DIP 到皮膚指尖（遮罩量），TIP_FRAC＝MediaPipe 指尖點在遠節裡的位置
#   （遊戲擺姿勢時 tip 骨頭就放在 MediaPipe 的指尖點 → rest 跟追蹤一致，網格不會被拉）。上面「一般成人」的數字保留做參考。
FINGER_LEN_ADULT = dict(FINGER_LEN)
FINGER_LEN = {'index': (37.6, 22.1, 25.6), 'middle': (40.9, 25.5, 28.1), 'ring': (38.2, 23.9, 25.8), 'pinky': (30.6, 19.1, 23.4), 'thumb': (37.5, 30.4, 26.5)}
USER_TIP_FRAC = {'index': 0.74, 'middle': 0.71, 'ring': 0.75, 'pinky': 0.73, 'thumb': 0.79}
USER_CMC_LVN = (32.0, 19.0, 12.0)   # 拇指 CMC：照片 (L, V)＝(32, 19) mm；N 照片量不到，放在大魚際裡 12 mm
THUMB_TILT = 12.0   # 度
TIP_FRAC = {'index': 0.52, 'middle': 0.52, 'ring': 0.52, 'pinky': 0.52, 'thumb': 0.6}   # 遠節裡「DIP→tip 關節」佔的比例，其餘＝tip 關節外的指尖肉（ext）


def adjust_skeleton(ref, LEN=FINGER_LEN):
    """沿原本每節的方向改長度（方向不變、MCP／手腕／掌骨根不動 → 遊戲的手掌方向 vrhFrame、大小 L0／W0 都不變）；重算 IBM"""
    ref.ext = {}
    for f in FINGERS:
        nm = chain_names(f)[1:]                     # MCP, PIP, DIP, tip
        P = [ref.pos[n].copy() for n in nm]; D = [nrm(P[k + 1] - P[k]) for k in range(3)]
        a, b, c = LEN[f]; tf = USER_TIP_FRAC.get(f, TIP_FRAC[f]) if LEN is FINGER_LEN else TIP_FRAC[f]; segs = [a, b, c * tf]
        for k in range(3): ref.pos[nm[k + 1]] = ref.pos[nm[k]] + D[k] * segs[k] / 1000.0
        ref.ext[f] = c * (1 - tf)
    nm = chain_names('thumb')                        # CMC, MCP, IP, tip
    P = [ref.pos[n].copy() for n in nm]; D = [nrm(P[k + 1] - P[k]) for k in range(3)]
    if THUMB_TILT:   # 方向：原骨架拇指整串繞 CMC 往手掌面轉 THUMB_TILT 度（原本跟手掌面夾 30°，像立在手掌前；放鬆的手約 15～20°）
        Zg = np.cross(ref.X, ref.Y); R = rotm(np.cross(Zg, P[1] - P[0]), math.radians(THUMB_TILT)); D = [R @ d for d in D]
    mc, p1, p2 = LEN['thumb']; tf = USER_TIP_FRAC['thumb'] if LEN is FINGER_LEN else TIP_FRAC['thumb']
    ref.pos[nm[0]] = ref.to_g(USER_CMC_LVN) if LEN is FINGER_LEN else P[1] - D[0] * mc / 1000.0
    ref.pos[nm[1]] = ref.pos[nm[0]] + D[0] * mc / 1000.0
    ref.pos[nm[2]] = ref.pos[nm[1]] + D[1] * p1 / 1000.0
    ref.pos[nm[3]] = ref.pos[nm[2]] + D[2] * p2 * tf / 1000.0
    ref.ext['thumb'] = p2 * (1 - tf)
    for k, n in enumerate(ref.names):
        M = np.eye(4); M[:3, :3] = q2m(ref.rot[n]); M[:3, 3] = ref.pos[n]
        ref.ibm[k] = np.linalg.inv(M).T.reshape(16)
    ref.lvn = {k: ref.to_lvn(v) for k, v in ref.pos.items()}
    ref.adjusted = True
    return ref


# ---------------- 參數（毫米；成年男性人體計測 ×0.98，手長 190 mm 跟原骨架一樣） ----------------
# 指寬：PIP（近端指節）、DIP（遠端指節）、MCP（指根）；ANSUR 男性 食指 PIP 21.4／DIP 18.6、拇指 IP 22.9、掌寬 87.3、掌厚 33
CFG = {
    'finger': {
        # V0.3.17c：照使用者照片（遮罩量的寬，mm）：PIP／DIP／指腹；V0.3.17e：MCP 改 0.95×PIP（1.05 時手背面指縫被填高）
        'index':  {'bM': 18.3, 'bP': 19.3, 'bD': 17.1, 'bPad': 16.1, 'ext': 11.1},
        'middle': {'bM': 18.6, 'bP': 19.6, 'bD': 17.1, 'bPad': 16.7, 'ext': 12.6},
        'ring':   {'bM': 18.0, 'bP': 18.9, 'bD': 15.8, 'bPad': 15.3, 'ext': 11.6},
        'pinky':  {'bM': 16.0, 'bP': 16.8, 'bD': 15.1, 'bPad': 13.9, 'ext': 9.6},
        'thumb':  {'bM': 22.9, 'bP': 21.8, 'bD': 18.6, 'ext': 9.9, 'bC': 18.0, 'bMC': 19.5},   # V0.3.17c：使用者 IP 21.8、指腹 18.6；MCP＝1.05×IP   # V0.3.17b：掌骨段變細（埋在大魚際裡）、指腹比 IP 窄（以前 21.4≈IP，像棒槌）
    },
    'depth': 0.86,          # 指頭厚／寬
    'dorsal_frac': 0.44,    # 骨軸到手背的距離佔厚度的比例（骨頭偏手背）
    'thumb_dorsal_ang': 70, # 拇指指甲方向：從手背（−N）往拇指外側（+L）轉幾度
    # 手掌：V（離手腕）→ [小指側 L, 拇指側 L, 手背厚 Dd, 手心厚 Dp]
    # V0.3.17c：小指側照使用者照片（V＝0/10/20/30/40/50/70：−23/−34/−39/−43/−46/−48.5/−50.7）；拇指側照片被大魚際＋拇指蓋住，稍微放寬
    'palm_V':  [-26, 0, 10, 20, 30, 40, 50, 70, 95],
    'palm_Lmin': [-26, -26, -33, -38, -42, -45, -47.5, -49.5, -49.5],
    'palm_Lmax': [28, 29, 31, 32, 32, 32, 32, 32, 32],
    'palm_Dd': [18, 17.5, 16.1, 14.7, 13.7, 13.1, 12.5, 12, 11.5],
    'palm_Dp': [18, 19, 18.6, 18.2, 17.6, 16.8, 16, 15, 14],
    'palm_V0': -26,
    'thenar_off': [-5, -3, -7],      # 大魚際中心：拇指掌骨中點 ＋ 這個偏移（LVN 毫米）
    'thenar_r': [30, 12, 15],   # V0.3.17c：CMC 照使用者照片移位後，30×11×13 在大魚際與虎口之間留下一條 <0.7 mm 的縫（genus 1）→ 12×15 封起來   # V0.3.17b：扁一點、寬一點（以前 31×12.5×13 跟拇指掌骨一起像一根香腸）
    'web_off': 13.0, 'web_w': 12.0, 'web_t': 4.5,   # V0.3.17e：10→13，虎口前緣往手掌退（照片虎口最低點幾乎在兩個 MCP 中點）   # 虎口：往拇指掌骨偏 10 mm、半寬 12、半厚 4.5（7／9 時下面留一個洞，genus 1）
    'pad_u': 4.0, 'pad_n': 2.0,   # V0.3.17e：7→4，手心面指蹼前緣從 16.5 mm（0.43×近節）退到 13.5 mm（照片手心 0.35～0.37、解剖 1/3～1/2）      # 指根肉墊：MCP 往指尖 pad_u、往手心 pad_n（毫米）
}


# ---------------- 第 1 層：外形（大塊體） ----------------
def ring_pts(c, u, n, half_w, dd, dp, p, K):
    """一圈剖面：c 中心、u 軸、n 手心方向、half_w 半寬、dd 手背深、dp 手心深、p 超橢圓指數"""
    s = np.cross(u, n)
    th = np.linspace(0, 2 * np.pi, K, endpoint=False)
    x, y = np.cos(th), np.sin(th)
    sx = np.sign(x) * np.abs(x) ** (2 / p); sy = np.sign(y) * np.abs(y) ** (2 / p)
    dep = np.where(sy > 0, dp, dd)
    return c + np.outer(sx * half_w, s) + np.outer(sy * dep, n)


def loft(rings, cap0=True, cap1=True):
    """一串圈 → 封閉網格（四邊形＋兩端扇形）"""
    R = len(rings); K = len(rings[0])
    V = np.concatenate(rings); F = []
    for r in range(R - 1):
        for k in range(K):
            a, b = r * K + k, r * K + (k + 1) % K
            F.append([a, b, b + K, a + K])
    V = list(V)
    if cap0:
        V.append(np.mean(rings[0], 0)); c = len(V) - 1
        for k in range(K): F.append([c, (k + 1) % K, k])
    if cap1:
        V.append(np.mean(rings[-1], 0)); c = len(V) - 1; o = (R - 1) * K
        for k in range(K): F.append([c, o + k, o + (k + 1) % K])
    return np.array(V), F


class Hand:
    """用 LVN（毫米）建模；最後轉 glTF。"""
    def __init__(self, ref, cfg=CFG):
        self.ref, self.cfg = ref, cfg
        L = ref.lvn
        self.chain = {}
        for f in FINGERS + ['thumb']:
            names = chain_names(f)
            pts = [L[n] for n in names[1:]] if f != 'thumb' else [L[n] for n in names]
            # 手指：MCP → PIP → DIP → tip（＋往外延伸 ext 到指尖皮膚）；拇指：CMC → MCP → IP → tip
            u_last = nrm(pts[-1] - pts[-2])
            ext = getattr(ref, 'ext', {}).get(f, cfg['finger'][f]['ext'])
            pts.append(pts[-1] + u_last * ext)
            self.chain[f] = np.array(pts)
        Zl = np.array([0, 0, 1.0])
        a = math.radians(cfg['thumb_dorsal_ang'])
        self.thumb_dorsal = np.array([math.sin(a), 0, -math.cos(a)])   # LVN

    def palmar_ref(self, f):
        return -self.thumb_dorsal if f == 'thumb' else np.array([0, 0, 1.0])

    # 手指的剖面尺寸（沿骨軸的弧長 s，0＝MCP／拇指 CMC）
    def finger_profile(self, f, s):
        c = self.cfg['finger'][f]; ch = self.chain[f]
        seg = np.linalg.norm(np.diff(ch, axis=0), axis=1)   # l1 l2 l3 ext
        l1, l2, l3, ext = seg
        if f == 'thumb':
            xs = [-14, 0, 0.5 * l1, l1, l1 + 0.5 * l2, l1 + l2, l1 + l2 + 0.45 * (l3 + ext), l1 + l2 + l3 + ext]
            bs = [c['bC'], c['bC'], c['bMC'], c['bM'], 0.88 * c['bP'], c['bP'], c['bD'], c['bD'] * 0.88]
            dr = [0.78, 0.78, 0.78, 0.8, 0.8, 0.8, 0.85, 0.78]
        else:
            xs = [-14, 0, 0.5 * l1, l1, l1 + 0.5 * l2, l1 + l2, l1 + l2 + 0.45 * (l3 + ext), l1 + l2 + l3 + ext]
            bs = [c['bM'], c['bM'], 0.92 * c['bP'], c['bP'], 0.88 * c['bP'], c['bD'], c.get('bPad', 0.98 * c['bD']), 0.92 * c.get('bPad', c['bD'])]
            dr = [0.92, 0.9, 0.84, 0.86, 0.82, 0.82, 0.86, 0.8]
        b = interp(s, xs, bs); d = interp(s, xs, dr) * b * self.cfg['depth'] / 0.86
        send = xs[-1]; E = 0.55 * c['bD']
        t = np.clip((s - (send - E)) / E, 0, 1)
        fp = np.sqrt(np.clip(1 - t ** 2, 0, 1))                 # 手心那半：圓
        fd = np.clip(1 - t ** 3.2, 0, 1) ** (1 / 3.2)          # 手背那半：比較鈍（指甲是平的）
        fw = np.clip(1 - t ** 2.4, 0, 1) ** (1 / 2.4)
        df = self.cfg['dorsal_frac']
        return b / 2 * fw, d * df * fd, d * (1 - df) * fp, (xs, send)

    def finger_piece(self, f, step=0.8, K=32):
        ch = self.chain[f]
        seg = np.linalg.norm(np.diff(ch, axis=0), axis=1); cum = np.concatenate([[0], np.cumsum(seg)])
        u0 = nrm(ch[1] - ch[0])
        start = -14
        ss = np.arange(start, cum[-1] + 1e-6, step); ss[-1] = cum[-1] - 0.02
        def at(s):
            if s <= 0: return ch[0] + u0 * s
            k = min(np.searchsorted(cum, s) - 1, len(seg) - 1); t = (s - cum[k]) / seg[k]
            return ch[k] + (ch[k + 1] - ch[k]) * t
        rings = []
        for s in ss:
            c = at(s); u = nrm(at(s + 2.0) - at(s - 2.0))
            n = orth(self.palmar_ref(f), u)
            hw, dd, dp, _ = self.finger_profile(f, np.array(s))
            rings.append(ring_pts(c, u, n, float(hw), float(dd), float(dp), 2.5, K))
        return loft(rings)

    def palm_piece(self, NV=70, K=56):
        c = self.cfg; L = self.ref.lvn
        mcpL = np.array([L[jn(f, 'phalanx-proximal')][0] for f in FINGERS[::-1]])   # 小指 → 食指（L 由小到大）
        mcpV = np.array([L[jn(f, 'phalanx-proximal')][1] for f in FINGERS[::-1]])
        mcpN = np.array([L[jn(f, 'phalanx-proximal')][2] for f in FINGERS[::-1]])
        def Vend(l):
            v = np.interp(l, mcpL, mcpV)
            v = np.where(l < mcpL[0], mcpV[0] - (mcpL[0] - l) * 0.5, v)
            return np.where(l > mcpL[-1], mcpV[-1] - (l - mcpL[-1]) * 0.6, v)
        self.Vend = Vend
        V0 = c['palm_V0']; rings = []
        th = np.linspace(0, 2 * np.pi, K, endpoint=False); x, y = np.cos(th), np.sin(th); p = 2.6
        sx = np.sign(x) * np.abs(x) ** (2 / p); sy = np.sign(y) * np.abs(y) ** (2 / p)
        for v in np.linspace(0, 1, NV):
            Vn = V0 + v * (Vend(0.0) - V0)
            lmin = interp(Vn, c['palm_V'], c['palm_Lmin']); lmax = interp(Vn, c['palm_V'], c['palm_Lmax'])
            f = math.sqrt(max(0, 1 - ((v - 0.86) / 0.14) ** 2)) if v > 0.86 else 1.0
            fw = f ** 0.35
            lc, wh = (lmin + lmax) / 2, (lmax - lmin) / 2 * fw
            l = lc + wh * sx
            V = V0 + v * (Vend(l) - V0)
            Dd = interp(V, c['palm_V'], c['palm_Dd']) * (1 + 0.10 * (1 - sx ** 2)) * f
            Dp = interp(V, c['palm_V'], c['palm_Dp']) * f
            Nb = np.clip(V / np.maximum(Vend(l), 1), 0, 1) * np.interp(l, mcpL, mcpN)
            N = Nb + np.where(sy > 0, Dp * sy, Dd * sy)
            rings.append(np.stack([l, V, N], 1))
        return loft(rings)

    def ellipsoid(self, c, axes, radii, nu=48, nv=32):
        e1, e2, e3 = [nrm(a) for a in axes]
        rings = []
        for i in range(1, nv):
            ph = -np.pi / 2 + np.pi * i / nv
            th = np.linspace(0, 2 * np.pi, nu, endpoint=False)
            pts = c + np.outer(np.cos(ph) * np.cos(th) * radii[1], e2) + np.outer(np.cos(ph) * np.sin(th) * radii[2], e3) + e1 * np.sin(ph) * radii[0]
            rings.append(pts)
        V, F = loft(rings, False, False)
        V = list(V); V.append(c - e1 * radii[0]); a = len(V) - 1; V.append(c + e1 * radii[0]); b = len(V) - 1
        K = nu; o = (len(rings) - 1) * K
        for k in range(K): F.append([a, (k + 1) % K, k]); F.append([b, o + k, o + (k + 1) % K])
        return np.array(V), F

    def pieces(self):
        L = self.ref.lvn; out = {}
        out['palm'] = self.palm_piece()
        for f in FINGERS + ['thumb']: out[f] = self.finger_piece(f)
        Zl = np.array([0, 0, 1.0])
        tm, tp = L['thumb-metacarpal'], L['thumb-phalanx-proximal']
        ax = nrm(tp - tm)
        # 拇指根肌肉（大魚際）：包住拇指掌骨（CMC → MCP），往手掌那側移，把拇指跟手掌連成一塊
        cth = (tm + tp) / 2 + np.array(self.cfg['thenar_off'])
        e2 = orth(Zl, ax)
        out['thenar'] = self.ellipsoid(cth, [ax, e2, np.cross(ax, e2)], self.cfg['thenar_r'])
        out['hypo'] = self.ellipsoid(np.array([-35, 36, 8.0]), [np.array([0, 1.0, 0]), Zl, np.array([1.0, 0, 0])], [27, 9.0, 7.0])
        # 指根肉墊（遠端掌紋到指根那條肉）：沿四個指根連成一條管子，不再一顆一顆（一顆一顆看起來像葡萄）
        pts = []
        for f in FINGERS[::-1]:
            m = L[jn(f, 'phalanx-proximal')]; u = nrm(L[jn(f, 'phalanx-intermediate')] - m); n = orth(Zl, u)
            pts.append(m + u * self.cfg['pad_u'] + n * self.cfg['pad_n'])
        pts = np.array(pts); d0 = nrm(pts[0] - pts[1]); d1 = nrm(pts[-1] - pts[-2])
        pts = np.concatenate([[pts[0] + d0 * 6], pts, [pts[-1] + d1 * 4]])
        out['pad'] = self.tube(pts, Zl, lambda t: (9.0 * np.sqrt(np.clip(1 - (2 * t - 1) ** 8, 0, 1)) + 0.5), lambda t: 5.5 * np.sqrt(np.clip(1 - (2 * t - 1) ** 8, 0, 1)) + 0.5)
        # 虎口（拇指和食指之間的皮膜）：從拇指 MCP 稍遠處拉到食指 MCP 的拇指側；薄片，往拇指掌骨那側（往手腕）偏，
        #   不留洞（以前用一顆橢圓球，跟拇指、手掌圍出一個穿過去的洞，網格變成 genus 1）
        ix = L['index-finger-phalanx-proximal']; td = L['thumb-phalanx-distal']
        A = tp + (td - tp) * 0.15; B = ix + np.array([7.0, -2.0, 2.0])
        u = nrm(B - A); tw = orth(tm - (A + B) / 2, u); nweb = np.cross(u, tw)
        pts = np.array([A - u * 2, B + u * 2]) + tw * self.cfg['web_off']
        prof = lambda t: np.sqrt(np.clip(1 - (2 * t - 1) ** 6, 0, 1))
        out['web'] = self.tube(pts, nweb, lambda t: self.cfg['web_w'] * prof(t) + 1.0, lambda t: self.cfg['web_t'] * prof(t) + 0.8)
        return out

    def tube(self, pts, nref, fw, fd, step=0.8, K=28):
        """沿折線的管子；剖面在前進方向 u 的垂直面裡：s 方向半寬 fw(t)、手心方向 n 半厚 fd(t)，t＝0～1"""
        seg = np.linalg.norm(np.diff(pts, axis=0), axis=1); cum = np.concatenate([[0], np.cumsum(seg)])
        def at(s):
            s = min(max(s, 0), cum[-1]); k = min(np.searchsorted(cum, s, side='right') - 1, len(seg) - 1); t = (s - cum[k]) / seg[k]
            return pts[k] + (pts[k + 1] - pts[k]) * t
        rings = []
        th = np.linspace(0, 2 * np.pi, K, endpoint=False)
        for s in np.linspace(0, cum[-1], max(8, int(cum[-1] / step))):
            u = nrm(at(s + 2) - at(s - 2)); n = orth(nref, u); sv = np.cross(u, n); t = s / cum[-1]
            rings.append(at(s) + np.outer(np.cos(th) * fw(t), sv) + np.outer(np.sin(th) * fd(t), n))
        return loft(rings)

    # ---------- 標記：每個點屬於哪一塊、在骨軸上的位置 ----------
    def chain_coords(self, f, P):
        """P（LVN 毫米）投影到手指骨軸：回傳 s（弧長，MCP＝0）、到軸的距離、手心分量 an、側向分量 al"""
        ch = self.chain[f]; u0 = nrm(ch[1] - ch[0])
        pts = np.concatenate([[ch[0] - u0 * 30], ch])
        seg = np.diff(pts, axis=0); sl = np.linalg.norm(seg, axis=1)
        cum = np.concatenate([[-30], -30 + np.cumsum(sl)])
        best = np.full(len(P), 1e9); S = np.zeros(len(P)); AN = np.zeros(len(P)); AL = np.zeros(len(P))
        for k in range(len(seg)):
            d = seg[k] / sl[k]; t = np.clip((P - pts[k]) @ d, 0, sl[k])
            q = pts[k] + np.outer(t, d); r = P - q; dist = np.linalg.norm(r, axis=1)
            m = dist < best
            n = orth(self.palmar_ref(f), d); s_ = np.cross(d, n)
            best[m] = dist[m]; S[m] = cum[k] + t[m]; AN[m] = r[m] @ n; AL[m] = r[m] @ s_
        return S, best, AN, AL

    def seglen(self, f):
        return np.linalg.norm(np.diff(self.chain[f], axis=0), axis=1)


# ---------------- 擺姿勢（FK）＋線性蒙皮（跟遊戲 vrhPose 一樣：每根骨頭繞自己的關節轉） ----------------
POSES = {
    # 四指：(MCP, PIP, DIP) 彎曲角（度，往手心為正）；拇指：cmc（彎）、add（繞手心法線，往食指靠為正）、mcp、ip
    'open':     {'f': {f: (0, 0, 0) for f in FINGERS}, 't': (0, 0, 0, 0)},
    'fist':     {'f': {f: (85, 100, 65) for f in FINGERS}, 't': (25, 10, 40, 45)},
    'sword':    {'f': {'index': (0, 0, 0), 'middle': (0, 0, 0), 'ring': (85, 100, 65), 'pinky': (85, 100, 65)}, 't': (35, 5, 35, 35)},
    'thumbsup': {'f': {f: (85, 100, 65) for f in FINGERS}, 't': (-10, 25, 0, 0)},
}
POSE_ZH = {'open': '張開手', 'fist': '握拳', 'sword': '劍指', 'thumbsup': '比讚'}


def pose_bones(H, pose):
    """回傳 {骨頭名稱: (R 3x3, 原位置, 新位置)}（LVN 毫米）"""
    L = H.ref.lvn; out = {n: (np.eye(3), L[n], L[n]) for n in H.ref.names}
    Zl = np.array([0, 0, 1.0])
    for f in FINGERS:
        ch = chain_names(f)[1:]   # prox, inter, dist, tip
        angs = [math.radians(a) for a in pose['f'][f]]
        R = np.eye(3); pnew = L[ch[0]]
        for k in range(3):
            u = nrm(L[ch[k + 1]] - L[ch[k]]); n = orth(Zl, u); ax = np.cross(u, n)
            R = R @ rotm(ax, angs[k])
            out[ch[k]] = (R.copy(), L[ch[k]], pnew.copy())
            pnew = pnew + R @ (L[ch[k + 1]] - L[ch[k]])
        out[ch[3]] = (R.copy(), L[ch[3]], pnew.copy())
    ch = chain_names('thumb')   # metacarpal(CMC), prox(MCP), distal(IP), tip
    cmc, add, mcp, ip = [math.radians(a) for a in pose['t']]
    nT = -H.thumb_dorsal
    R = rotm(Zl, add); pnew = L[ch[0]]
    for k, a in enumerate((cmc, mcp, ip)):
        u = nrm(L[ch[k + 1]] - L[ch[k]]); n = orth(nT, u); ax = np.cross(u, n)
        R = R @ rotm(ax, a)
        out[ch[k]] = (R.copy(), L[ch[k]], pnew.copy())
        pnew = pnew + R @ (L[ch[k + 1]] - L[ch[k]])
    out[ch[3]] = (R.copy(), L[ch[3]], pnew.copy())
    return out


def lbs(X, JI, JW, names, bones):
    Y = np.zeros_like(X)
    for k in range(JI.shape[1]):
        for b in np.unique(JI[:, k]):
            m = (JI[:, k] == b) & (JW[:, k] > 0)
            if not m.any(): continue
            R, p0, p1 = bones[names[b]]
            Y[m] += JW[m, k:k + 1] * ((X[m] - p0) @ R.T + p1)
    return Y


def face_normals(X, T):
    return nrm(np.cross(X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]]))


# ---------------- 顏色：sRGB ↔ Lab（D65）、ΔE ----------------
_M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]]); _WP = np.array([0.95047, 1.0, 1.08883])


def srgb2lab(c):
    c = np.clip(np.asarray(c, float), 0, 1)
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    xyz = lin @ _M.T / _WP
    f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def lab2srgb(lab):
    lab = np.asarray(lab, float); fy = (lab[..., 0] + 16) / 116; fx = fy + lab[..., 1] / 500; fz = fy - lab[..., 2] / 200
    f = np.stack([fx, fy, fz], -1); xyz = np.where(f ** 3 > 216 / 24389, f ** 3, (116 * f - 16) / (24389 / 27)) * _WP
    lin = xyz @ np.linalg.inv(_M).T
    return np.clip(np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * np.clip(lin, 0, None) ** (1 / 2.4) - 0.055), 0, 1)


def de76(a, b):
    return float(np.linalg.norm(np.asarray(a, float) - np.asarray(b, float)))


def de2000(l1, l2):
    L1, a1, b1 = l1; L2, a2, b2 = l2
    C1, C2 = math.hypot(a1, b1), math.hypot(a2, b2); Cb = (C1 + C2) / 2
    G = 0.5 * (1 - math.sqrt(Cb ** 7 / (Cb ** 7 + 25 ** 7))); a1p, a2p = a1 * (1 + G), a2 * (1 + G)
    C1p, C2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1 = math.degrees(math.atan2(b1, a1p)) % 360; h2 = math.degrees(math.atan2(b2, a2p)) % 360
    dL = L2 - L1; dC = C2p - C1p
    dh = h2 - h1 if abs(h2 - h1) <= 180 else (h2 - h1 - 360 if h2 > h1 else h2 - h1 + 360)
    dH = 2 * math.sqrt(C1p * C2p) * math.sin(math.radians(dh / 2))
    Lb = (L1 + L2) / 2; Cbp = (C1p + C2p) / 2
    hb = (h1 + h2) / 2 if abs(h1 - h2) <= 180 else ((h1 + h2 + 360) / 2 if h1 + h2 < 360 else (h1 + h2 - 360) / 2)
    T = 1 - 0.17 * math.cos(math.radians(hb - 30)) + 0.24 * math.cos(math.radians(2 * hb)) + 0.32 * math.cos(math.radians(3 * hb + 6)) - 0.20 * math.cos(math.radians(4 * hb - 63))
    SL = 1 + 0.015 * (Lb - 50) ** 2 / math.sqrt(20 + (Lb - 50) ** 2); SC = 1 + 0.045 * Cbp; SH = 1 + 0.015 * Cbp * T
    RT = -2 * math.sqrt(Cbp ** 7 / (Cbp ** 7 + 25 ** 7)) * math.sin(math.radians(60 * math.exp(-((hb - 275) / 25) ** 2)))
    return math.sqrt((dL / SL) ** 2 + (dC / SC) ** 2 + (dH / SH) ** 2 + RT * (dC / SC) * (dH / SH))


def length_table(ref):
    """骨架（關節）量出來的長度與比例；指尖＝tip 關節＋ext（皮膚）"""
    H = Hand(ref); out = {}
    for f in FINGERS + ['thumb']:
        l = H.seglen(f); out[f] = {'segs': [round(float(x), 1) for x in ([l[0], l[1], l[2] + l[3]])], 'MCP_to_tip': round(float(l[1:].sum() if f == 'thumb' else l.sum()), 1)}
        if f == 'thumb': out[f]['CMC_to_tip'] = round(float(l.sum()), 1)
        out[f]['tip_V'] = round(float(H.chain[f][-1][1]), 1)
    out['ratios'] = {
        'index/middle': round(out['index']['MCP_to_tip'] / out['middle']['MCP_to_tip'], 3),
        'ring/middle': round(out['ring']['MCP_to_tip'] / out['middle']['MCP_to_tip'], 3),
        'pinky/middle': round(out['pinky']['MCP_to_tip'] / out['middle']['MCP_to_tip'], 3),
        'thumb(MCP→tip)/index(MCP→tip)': round(out['thumb']['MCP_to_tip'] / out['index']['MCP_to_tip'], 3),
        'tipV index−ring (mm，負＝無名指比較長)': round(out['index']['tip_V'] - out['ring']['tip_V'], 1),
        'pinky tip V − ring DIP V (mm)': round(out['pinky']['tip_V'] - float(ref.lvn['ring-finger-phalanx-distal'][1]), 1),
        'middle finger(MCP→tip)/palm(wrist→MCP)': round(out['middle']['MCP_to_tip'] / float(ref.lvn['middle-finger-phalanx-proximal'][1]), 3),
        'index P1:P2:P3': [round(x / out['index']['segs'][0], 2) for x in out['index']['segs']],
        'middle P1:P2:P3': [round(x / out['middle']['segs'][0], 2) for x in out['middle']['segs']],
    }
    return out


# ---------------- V0.3.17c：使用者照片 → 模型表面（顏色、紋路高度） ----------------
REF_PRIVATE = ROOT + '/assets/models/hand/ref_private'
LM_CHAIN = {'thumb': [1, 2, 3, 4], 'index': [5, 6, 7, 8], 'middle': [9, 10, 11, 12], 'ring': [13, 14, 15, 16], 'pinky': [17, 18, 19, 20]}
LM_JOINT = {0: 'wrist', 1: 'thumb-metacarpal', 2: 'thumb-phalanx-proximal', 5: 'index-finger-phalanx-proximal', 9: 'middle-finger-phalanx-proximal', 13: 'ring-finger-phalanx-proximal', 17: 'pinky-finger-phalanx-proximal'}


def cv2_dilate(m, r):
    """不用 OpenCV 的圓形外擴（Blender 裡沒有 cv2）：逐列平移取 OR"""
    m = m.astype(bool); out = m.copy()
    for dy in range(-r, r + 1):
        w = int((r * r - dy * dy) ** 0.5)
        sh = np.roll(m, dy, axis=0)
        for dx in range(-w, w + 1, max(1, w // 4) if w > 8 else 1): out |= np.roll(sh, dx, axis=1)
    return out


class PhotoMap:
    """把模型表面的點（LVN mm）對應到一張照片的像素：
    手掌：模型 7 個關節（手腕、拇指 CMC／MCP、四指 MCP）的 (L,V) 跟照片的關節點做最小平方仿射；
    手指：沿骨軸的位置 S 照比例對到照片同一節（MCP→PIP→DIP→皮膚指尖），側向 AL（mm）用仿射的線性部分換成像素方向。
    照片不出本機：只讀 ref_private/photo_<名稱>.npz（photo_prep.py 產生）。"""
    def __init__(self, H, name):
        z = np.load(REF_PRIVATE + f'/photo_{name}.npz')
        self.alb = z['albedo'].astype(np.float32); self.hgt = z['height'].astype(np.float32); self.core = z['core'] > 0
        self.valid = cv2_dilate(z['mask'] > 0, int(2.0 / float(z['mm_px'])))   # V0.3.17d：顏色已往外補到遮罩邊，取樣範圍＝遮罩再外擴 2 mm
        self.mmpx = float(z['mm_px']); self.P = z['P'].astype(float); self.H = H
        Lv = H.ref.lvn; ks = list(LM_JOINT)
        A = np.array([[Lv[LM_JOINT[k]][0], Lv[LM_JOINT[k]][1], 1.0] for k in ks]); B = self.P[ks]
        self.Aff, *_ = np.linalg.lstsq(A, B, rcond=None)   # 3x2
        self.fit_err_px = float(np.abs(A @ self.Aff - B).max())
        # 每根手指：照片上的折線（最後一點＝DIP 往指尖方向走到遮罩外）
        self.pchain = {}
        for f, c in LM_CHAIN.items():
            pts = [self.P[i] for i in c[:3]]
            u = self.P[c[3]] - self.P[c[2]]; u /= np.linalg.norm(u)
            k = 0
            while True:
                q = self.P[c[2]] + u * k; x, y = int(q[0]), int(q[1])
                if x < 0 or y < 0 or y >= self.core.shape[0] or x >= self.core.shape[1] or not (z['mask'][y, x] > 0): break
                k += 1
            pts.append(self.P[c[2]] + u * k)
            self.pchain[f] = np.array(pts)

    def lin(self, v2):   # (L,V) 方向（mm）→ 像素向量
        return v2 @ self.Aff[:2]

    def to_px(self, X, reg_f, ch):
        """X：LVN；reg_f：每點用哪根手指的骨軸（None＝手掌）；ch：H.chain_coords 結果 dict"""
        out = np.concatenate([X[:, :2], np.ones((len(X), 1))], 1) @ self.Aff
        for f in FINGERS + ['thumb']:
            m = reg_f == f
            if not m.any(): continue
            S, dist, AN, AL = ch[f]; S, AL = S[m], AL[m]
            mc = self.H.chain[f]; ml = np.linalg.norm(np.diff(mc, axis=0), axis=1)   # 模型：l1 l2 l3 ext
            mseg = np.array([ml[0], ml[1], ml[2] + ml[3]]); mcum = np.concatenate([[0], np.cumsum(mseg)])
            pc = self.pchain[f]
            k = np.clip(np.searchsorted(mcum, S, side='right') - 1, 0, 2); t = (S - mcum[k]) / mseg[k]
            t = np.where(S < 0, S / mseg[0], t)
            base = pc[k] + (pc[k + 1] - pc[k]) * t[:, None]
            # 側向：模型這一節的 s 軸投影到 (L,V) → 像素方向；長度照 mm／像素
            seg_s = []
            for kk in range(3):
                u = nrm(mc[kk + 1] - mc[kk]); n = orth(self.H.palmar_ref(f), u); sv = np.cross(u, n)
                d = self.lin(sv[:2]); seg_s.append(d / max(np.linalg.norm(d), 1e-9) / self.mmpx)
            seg_s = np.array(seg_s)
            out[m] = base + seg_s[k] * AL[:, None]
        return out

    def sample(self, px):
        H, W = self.core.shape; x = np.clip(px[:, 0], 0, W - 1.001); y = np.clip(px[:, 1], 0, H - 1.001)
        x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int); fx, fy = (x - x0)[:, None], (y - y0)[:, None]
        def g(a): return a[y0, x0] * (1 - fx) * (1 - fy) + a[y0, x0 + 1] * fx * (1 - fy) + a[y0 + 1, x0] * (1 - fx) * fy + a[y0 + 1, x0 + 1] * fx * fy
        ok = self.valid[np.clip(np.round(y).astype(int), 0, H - 1), np.clip(np.round(x).astype(int), 0, W - 1)] & (px[:, 0] >= 0) & (px[:, 1] >= 0) & (px[:, 0] < W) & (px[:, 1] < H)
        return g(self.alb), g(self.hgt[..., None])[:, 0], ok


def pose_to_targets(H, T, at_targets=False):
    """跟遊戲 vrhPose 一樣：手掌（手腕、掌骨、MCP）不動，每根手指從 MCP 開始一節一節把骨頭轉到指向目標的下一個關節。
    T：{joint 名稱: 目標 LVN}（缺的沿用 rest）。只用方向，長度照模型（像遊戲用 rest 幾何）。回傳 pose_bones 格式。"""
    L = H.ref.lvn; out = {n: (np.eye(3), L[n], L[n]) for n in H.ref.names}
    for f in FINGERS + ['thumb']:
        ch = chain_names(f)[1:] if f != 'thumb' else chain_names(f)
        R = np.eye(3); pnew = L[ch[0]]
        for k in range(len(ch) - 1):
            a, b = ch[k], ch[k + 1]
            r0 = nrm(R @ (L[b] - L[a]))
            if a in T and b in T:
                t = nrm(T[b] - T[a]); v = np.cross(r0, t); c = float(r0 @ t)
                if np.linalg.norm(v) > 1e-9: R = rotm(v, math.atan2(np.linalg.norm(v), c)) @ R
            out[a] = (R.copy(), L[a], (T[a] if at_targets and a in T else pnew).copy())
            pnew = pnew + R @ (L[b] - L[a])
        out[ch[-1]] = (R.copy(), L[ch[-1]], (T[ch[-1]] if at_targets and ch[-1] in T else pnew).copy())
    return out
def clamp_targets(H, T, margin=1.0):
    """建議給遊戲用的修正（不在 glb 裡）：手指的 PIP／DIP／指尖追蹤點如果落在手掌表面裡面（MediaPipe 的深度常把握起的指尖估到掌心肉裡 6～11 mm），
    就沿手心法線推到「手掌表面＋該處手指半厚＋margin」。手掌表面高度用 rest 的掌心厚度表（palm_Dp）＋掌骨弓估。"""
    c = H.cfg; Lv = H.ref.lvn; out = dict(T); moved = {}
    mcpL = np.array([Lv[jn(f, 'phalanx-proximal')][0] for f in FINGERS[::-1]]); mcpN = np.array([Lv[jn(f, 'phalanx-proximal')][2] for f in FINGERS[::-1]])
    for f in FINGERS:
        for s_, frac in (('phalanx-intermediate', 0.5), ('phalanx-distal', 0.45), ('tip', 0.40)):
            n = jn(f, s_); p = np.array(T[n], float); L, V, N = p
            vend = np.interp(L, mcpL, [Lv[jn(ff, 'phalanx-proximal')][1] for ff in FINGERS[::-1]])
            if V < -5 or V > vend + 8 or L < c['palm_Lmin'][-1] - 5 or L > 45: continue
            surf = np.clip(V / max(vend, 1), 0, 1) * np.interp(L, mcpL, mcpN) + np.interp(V, c['palm_V'], c['palm_Dp'])
            need = surf + frac * c['finger'][f]['bD'] * c['depth'] + margin
            if N < need: out[n] = np.array([L, V, need]); moved[n] = round(float(need - N), 1)
    return out, moved


# at_targets=True＝跟遊戲 vrhPose 完全一樣：每根骨頭的位置＝追蹤到的關節點（loc[n]），方向＝指向下一個追蹤點；False＝長度照模型


def photo_targets(H, name):
    """照片的 21 個關節點 → LVN（照片平面＝手掌面，N 用模型 rest 的值），回傳 joint 名稱 → LVN"""
    pm = PhotoMap(H, name); A = pm.Aff[:2]; o = pm.Aff[2]; Ai = np.linalg.inv(A)
    MP = ['wrist', 'thumb-metacarpal', 'thumb-phalanx-proximal', 'thumb-phalanx-distal', 'thumb-tip'] + [f'{f}-finger-{s}' for f in FINGERS for s in ['phalanx-proximal', 'phalanx-intermediate', 'phalanx-distal', 'tip']]
    T = {}
    for k, n in enumerate(MP):
        lv = (pm.P[k] - o) @ Ai; T[n] = np.array([lv[0], lv[1], H.ref.lvn[n][2]])
    return T, pm


def measure_web(H, X, res=0.5):
    """指蹼（指縫最低點）位置：跟照片同一個定義——手心方向正投影的輪廓，從兩指 PIP 中點沿中線往兩個 MCP 中點走，第一個碰到皮膚的點。
    另外量 3D：中線平面（含手心方向）切片裡最遠的點，記它的 N（手心＋／手背−，相對兩個 MCP 的平均 N）。X＝高面數網格 LVN。"""
    Lv = H.ref.lvn
    lo = X[:, :2].min(0) - 2; ij = np.floor((X[:, :2] - lo) / res).astype(int); Wd, Ht = ij.max(0) + 3
    M = np.zeros((Wd, Ht), bool); M[ij[:, 0], ij[:, 1]] = True
    M2 = M.copy()
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1): M2 |= np.roll(np.roll(M, dx, 0), dy, 1)
    out = {}
    pairs = (('index', 'middle'), ('middle', 'ring'), ('ring', 'pinky'), ('thumb', 'index'))
    for a, b in pairs:
        ja = (jn(a, 'phalanx-proximal'), jn(a, 'phalanx-distal' if a == 'thumb' else 'phalanx-intermediate'))
        jb = (jn(b, 'phalanx-proximal'), jn(b, 'phalanx-intermediate'))
        top = (Lv[ja[1]] + Lv[jb[1]]) / 2; base = (Lv[ja[0]] + Lv[jb[0]]) / 2
        u = base[:2] - top[:2]; Ln = np.linalg.norm(u); u /= Ln; hit = None; was_out = False
        for k in np.arange(-Ln, Ln * 1.5, res / 2):   # 從 PIP 外面一點開始；要先走到皮膚外（指縫裡）再碰到皮膚才算（避免起點就落在小指上）
            q = top[:2] + u * k; c = np.floor((q - lo) / res).astype(int)
            inside = 0 <= c[0] < Wd and 0 <= c[1] < Ht and M2[c[0], c[1]]
            if not inside: was_out = True
            elif was_out and k > 0: hit = q; break
        p1 = (np.linalg.norm(Lv[ja[1]] - Lv[ja[0]]) + np.linalg.norm(Lv[jb[1]] - Lv[jb[0]])) / 2
        d = float((hit - base[:2]) @ (-u)) if hit is not None else None
        # 3D 切片：中線平面
        fd = nrm(top - base); n_pl = nrm(np.cross(fd, np.array([0, 0, 1.0])))
        sel = np.abs((X - base) @ n_pl) < 0.6; prog = (X[sel] - base) @ fd
        nz = X[sel][:, 2] - base[2]
        pal = prog[nz > 2].max() if (nz > 2).any() else None; dor = prog[nz < -2].max() if (nz < -2).any() else None
        out[f'{a}-{b}'] = {'web_from_MCP_mm(輪廓)': round(d, 1) if d is not None else None, 'ratio_to_P1': round(d / p1, 2) if d is not None else None, 'P1_mm': round(float(p1), 1),
                           '3D_palmar_mm': round(float(pal), 1) if pal is not None else None, '3D_dorsal_mm': round(float(dor), 1) if dor is not None else None}
    return out
