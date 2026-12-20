# 魔紋石巨人 v5：多岩種材質＋每塊岩石拆四塊（照 docs/experiments/boss_golem/ROCK_SPEC.md）
# 由 build_rune_golem.py exec（共用它的命名空間：bpy, bmesh, math, random, Vector, Matrix, Euler, J0, LIMB, hand_pt, ...）
import mathutils
from mathutils import noise as mnoise

TYPES = ['BASC', 'BASV', 'OBS', 'GAB', 'SLT', 'GNS', 'AMP', 'SRP']
TARGET = {'BASC': 14, 'BASV': 8, 'OBS': 10, 'GAB': 20, 'SLT': 12, 'GNS': 14, 'AMP': 12, 'SRP': 10}

def hexlin(h, a=1.0):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c) + (a,)

# ================= 節點小工具 =================
class NB:
    def __init__(self, nt): self.nt = nt; self.N = nt.nodes; self.L = nt.links
    def node(self, t, ins=None, **props):
        n = self.N.new(t)
        for k, v in props.items(): setattr(n, k, v)
        for k, v in (ins or {}).items(): self.put(self.sock(n.inputs, k), v)
        return n
    @staticmethod
    def sock(coll, k):
        """Blender 4.3：停用中的 socket（例如 FBM 的 Offset）用名字查會 KeyError，改成逐一比對名字"""
        if not isinstance(k, str): return coll[k]
        return next(s for s in coll if s.name == k)
    def put(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket): self.L.new(v, sock)
        else: sock.default_value = v
    def math(self, op, a, b=0.0, c=None, clamp=False):
        n = self.N.new('ShaderNodeMath'); n.operation = op; n.use_clamp = clamp
        self.put(n.inputs[0], a); self.put(n.inputs[1], b)
        if c is not None: self.put(n.inputs[2], c)
        return n.outputs[0]
    def vmath(self, op, a, b=None, scale=None):
        n = self.N.new('ShaderNodeVectorMath'); n.operation = op; self.put(n.inputs[0], a)
        if b is not None: self.put(n.inputs[1], b)
        if scale is not None: self.put(self.sock(n.inputs, 'Scale'), scale)
        return n.outputs['Value'] if op in ('LENGTH', 'DOT_PRODUCT', 'DISTANCE') else n.outputs['Vector']
    def mr(self, x, a, b, c, d, clamp=True):
        n = self.N.new('ShaderNodeMapRange'); n.clamp = clamp
        for s, v in zip(('Value', 'From Min', 'From Max', 'To Min', 'To Max'), (x, a, b, c, d)): self.put(n.inputs[s], v)
        return n.outputs[0]
    def noise(self, vec, scale, detail=2.0, rough=0.5, w=None, ntype='FBM', lac=2.0, offset=0.0, gain=1.0, distortion=0.0):
        n = self.node('ShaderNodeTexNoise', {'Vector': vec, 'Scale': scale, 'Detail': detail, 'Roughness': rough, 'Lacunarity': lac, 'Offset': offset, 'Gain': gain, 'Distortion': distortion}, noise_type=ntype)
        if w is not None: n.noise_dimensions = '4D'; self.put(self.sock(n.inputs, 'W'), w)
        return n
    def vor(self, vec, scale, feature='F1', w=None, rnd=1.0):
        n = self.node('ShaderNodeTexVoronoi', {'Vector': vec, 'Scale': scale, 'Randomness': rnd}, feature=feature)
        if w is not None: n.voronoi_dimensions = '4D'; self.put(self.sock(n.inputs, 'W'), w)
        return n
    def wave(self, vec, scale, wtype='BANDS', direction='Z', profile='SIN', distortion=0.0, detail=2.0, dscale=1.0, phase=0.0):
        n = self.node('ShaderNodeTexWave', {'Vector': vec, 'Scale': scale, 'Distortion': distortion, 'Detail': detail, 'Detail Scale': dscale, 'Phase Offset': phase},
                      wave_type=wtype, wave_profile=profile)
        if wtype == 'BANDS': n.bands_direction = direction
        else: n.rings_direction = direction
        return n.outputs['Fac']
    def mapping(self, vec, scale=(1, 1, 1), rot=(0, 0, 0)):
        return self.node('ShaderNodeMapping', {'Vector': vec, 'Scale': scale, 'Rotation': rot}).outputs['Vector']
    def bump(self, h, dist, normal=None, invert=False, strength=1.0):
        n = self.node('ShaderNodeBump', {'Height': h, 'Distance': dist, 'Strength': strength}, invert=invert)
        if normal is not None: self.put(n.inputs['Normal'], normal)
        return n.outputs['Normal']
    def mix(self, fac, a, b, blend='MIX'):
        n = self.node('ShaderNodeMixRGB', {'Fac': fac, 'Color1': a, 'Color2': b}, blend_type=blend); return n.outputs[0]
    def gt(self, a, b): return self.math('GREATER_THAN', a, b)
    def lt(self, a, b): return self.math('LESS_THAN', a, b)
    def attr(self, name): return self.node('ShaderNodeAttribute', attribute_type='GEOMETRY', attribute_name=name)

# ================= 八種岩石的紋路（輸出 color, rough, normal, 風化色, k_rind, 裂隙種類, 新鮮面粗糙度）=================
def rk_layers(b, t, P, W, seed, fresh, R):
    """大→中→小 Bump 串接；回傳 dict"""
    if t == 'BASC':
        base = b.mix(b.noise(P, 0.8, 2, w=W).outputs['Fac'], hexlin('#2B2C2E'), hexlin('#3C3D3F'))
        st = b.wave(P, 3.1, 'BANDS', 'Z', 'SAW', 1.5, 2, 1.0, phase=b.math('MULTIPLY', seed, 6.28))
        msk = b.mr(b.noise(P, 1.2, 2, w=W).outputs['Fac'], 0.35, 0.65, 0.3, 1.0)
        h1 = b.math('MULTIPLY', st, msk)
        jt = b.mr(b.wave(P, 0.7, 'BANDS', 'Z', 'SIN'), 0.96, 1.0, 0.0, 1.0)
        nrm = b.bump(h1, 0.012); nrm = b.bump(jt, 0.020, nrm, invert=True)
        col = b.mix(b.math('ADD', b.math('MULTIPLY', jt, 0.8), b.math('MULTIPLY', b.math('SUBTRACT', 1.0, st), b.math('MULTIPLY', msk, 0.3)), clamp=True), base, hexlin('#232425'))
        rough = b.math('ADD', 0.6, b.math('MULTIPLY', b.noise(P, 60, 4).outputs['Fac'], 0.15))
        return dict(col=col, rough=rough, nrm=nrm, rind='#45413C', k=0.5, crack=None, fresh_r=0.5)
    if t == 'BASV':
        big = b.noise(P, 4, 6, w=W, ntype='RIDGED_MULTIFRACTAL', lac=2.2, offset=1.0, gain=2.0).outputs['Fac']
        Pm = b.mapping(P, (0.55, 1, 1))
        v1 = b.vor(Pm, 9, 'F1', w=W)
        r = b.mr(b.noise(P, 3, 2, w=W).outputs['Fac'], 0.3, 0.7, 0.18, 0.38)
        pit = b.math('POWER', b.mr(v1.outputs['Distance'], 0.0, r, 1.0, 0.0), 0.5)
        pit = b.math('MULTIPLY', pit, b.gt(b.node('ShaderNodeSeparateColor', {'Color': v1.outputs['Color']}).outputs[0], 0.35))
        v2 = b.vor(Pm, 22, 'F1', w=b.math('ADD', W, 7.0))
        pit2 = b.math('POWER', b.mr(v2.outputs['Distance'], 0.0, 0.28, 1.0, 0.0), 0.5)
        nrm = b.bump(b.mr(big, 0.0, 2.0, 0.0, 1.0), 0.030); nrm = b.bump(pit, 0.040, nrm, invert=True); nrm = b.bump(pit2, 0.015, nrm, invert=True)
        col = b.mix(b.noise(P, 1.5, 3, w=W).outputs['Fac'], hexlin('#2E2623'), hexlin('#4A3631'))
        col = b.mix(b.gt(b.noise(P, 2.0, 2, w=W).outputs['Fac'], 0.68), col, hexlin('#5A3A2C'))               # 氧化邊（約 10%）
        amyg = b.math('MULTIPLY', pit, b.gt(b.node('ShaderNodeSeparateColor', {'Color': v1.outputs['Color']}).outputs[1], 0.9))
        col = b.mix(b.math('MULTIPLY', b.math('SUBTRACT', pit, amyg), 0.85), col, hexlin('#1A1514'))
        col = b.mix(amyg, col, hexlin('#6A675F'))                                                               # 杏仁體（礦脈色，上限 #6E6B64）
        rough = b.math('ADD', 0.80, b.math('MULTIPLY', b.noise(P, 30, 3).outputs['Fac'], 0.12))
        return dict(col=col, rough=rough, nrm=nrm, rind='#5A3A2C', k=0.3, crack='vor', fresh_r=0.8)
    if t == 'OBS':
        v = b.vor(P, 2.2, 'F1', w=W); d = v.outputs['Distance']
        bowl = b.math('MULTIPLY', b.math('MULTIPLY', d, d), 1.5)
        d2 = b.math('ADD', d, b.math('MULTIPLY', b.math('SUBTRACT', b.noise(P, 5, 2, w=W).outputs['Fac'], 0.5), 0.08))
        rip = b.math('MULTIPLY', b.math('ADD', b.math('SINE', b.math('MULTIPLY', d2, 105.0)), 1.0), b.math('MULTIPLY', b.mr(d, 0.0, 0.35, 1.0, 0.15), 0.5))
        ed = b.mr(b.vor(P, 2.2, 'DISTANCE_TO_EDGE', w=W).outputs['Distance'], 0.0, 0.015, 1.0, 0.0)
        nrm = b.bump(bowl, 0.05); nrm = b.bump(rip, 0.010, nrm); nrm = b.bump(ed, 0.010, nrm)
        fl = b.wave(P, 8, 'BANDS', 'X', 'SIN', 6.0, 3)
        col = b.mix(b.noise(P, 1.0, 2, w=W).outputs['Fac'], hexlin('#121116'), hexlin('#1E1C22'))
        col = b.mix(b.math('MULTIPLY', fl, 0.35), col, hexlin('#2A2830'))
        rough = b.math('ADD', 0.04, b.math('ADD', b.math('MULTIPLY', b.noise(P, 4, 2).outputs['Fac'], 0.08), b.math('MULTIPLY', fl, 0.05)))
        return dict(col=col, rough=rough, nrm=nrm, rind='#3B3A3E', k=0.7, crack=None, fresh_r=0.04, rind_rough=0.65)
    if t == 'GAB':
        big = b.noise(P, 1.5, 2, w=W).outputs['Fac']
        ring = b.wave(P, 2.6, 'RINGS', 'SPHERICAL', 'SAW', 2.0)
        outer = b.mr(b.math('DIVIDE', b.vmath('LENGTH', P), R), 0.7, 0.9, 0.0, 1.0)
        on = b.math('MULTIPLY', ring, outer)
        gv = b.vor(P, 50, 'F1', w=W); spot = b.gt(b.node('ShaderNodeSeparateColor', {'Color': gv.outputs['Color']}).outputs[0], 0.8)
        nrm = b.bump(big, 0.06); nrm = b.bump(on, 0.015, nrm); nrm = b.bump(spot, 0.003, nrm)
        col = b.mix(b.noise(P, 1.2, 3, w=W).outputs['Fac'], hexlin('#232423'), hexlin('#313331'))
        col = b.mix(spot, col, b.mix(b.noise(P, 8, 2).outputs['Fac'], hexlin('#5B5C59'), hexlin('#6A6A66')))
        up = b.gt(b.node('ShaderNodeSeparateXYZ', {'Vector': b.node('ShaderNodeNewGeometry').outputs['Normal']}).outputs[2], 0.5)
        rust = b.math('MULTIPLY', up, b.gt(b.noise(P, 1.8, 3, w=W).outputs['Fac'], 0.6))
        col = b.mix(b.math('MULTIPLY', rust, 0.7), col, hexlin('#4A3727'))
        cal = b.math('MULTIPLY', b.lt(seed, 0.3), b.mr(b.vor(b.mapping(P, (1, 3, 1)), 0.8, 'DISTANCE_TO_EDGE', w=W).outputs['Distance'], 0.0, 0.0075, 1.0, 0.0))
        col = b.mix(cal, col, hexlin('#6E6B64'))                                                               # 方解石脈（30% 的塊）
        nrm = b.bump(cal, 0.002, nrm)
        rough = b.mr(spot, 0.0, 1.0, b.math('ADD', 0.55, b.math('MULTIPLY', b.noise(P, 6, 3).outputs['Fac'], 0.15)), 0.45)
        return dict(col=col, rough=rough, nrm=nrm, rind='#4A3727', k=0.6, crack='vor', fresh_r=0.6)
    if t == 'SLT':
        nrm = b.bump(b.noise(P, 0.8, 2, w=W).outputs['Fac'], 0.01)
        ter = b.math('DIVIDE', b.math('SNAP', b.math('MULTIPLY', b.noise(b.mapping(P, (2.5, 2.5, 0.5)), 1.0, 3, w=W).outputs['Fac'], 3.0), 1.0), 3.0)
        nrm = b.bump(ter, 0.012, nrm)
        bed = b.wave(b.mapping(P, rot=(math.radians(35), 0, 0)), 3.0, 'BANDS', 'Z', 'SIN')
        qv = b.math('MULTIPLY', b.mr(b.vor(b.mapping(P, (4, 0.6, 1)), 2.5, 'DISTANCE_TO_EDGE', w=W).outputs['Distance'], 0.0, 0.01, 1.0, 0.0), b.gt(b.noise(P, 0.7, 2, w=W).outputs['Fac'], 0.6))
        nrm = b.bump(qv, 0.004, nrm)
        lam = b.wave(P, 21, 'BANDS', 'Z', 'SAW'); nrm = b.bump(lam, 0.004, nrm)
        cren = b.wave(P, 6.3, 'BANDS', 'X', 'SIN', 0.8); nrm = b.bump(cren, 0.003, nrm)
        col = b.mix(b.noise(P, 1.0, 2, w=W).outputs['Fac'], hexlin('#2A2E33'), hexlin('#394047'))
        col = b.mix(b.math('MULTIPLY', bed, 0.12), col, hexlin('#46505A'))                                     # 層理色帶 ±6%
        col = b.mix(qv, col, hexlin('#5E6062'))
        rough = b.math('ADD', 0.45, b.math('ADD', b.math('MULTIPLY', b.noise(P, 3, 2).outputs['Fac'], 0.12), b.math('MULTIPLY', lam, 0.03)))
        return dict(col=col, rough=rough, nrm=nrm, rind='#463A30', k=0.3, crack='fol', fresh_r=0.75)
    if t == 'GNS':
        B = b.wave(P, 2.6, 'BANDS', 'Z', 'SIN', 6.0, 3, 1.2, phase=b.math('MULTIPLY', seed, 6.28))
        light = b.mr(B, 0.76, 0.84, 0.0, 1.0)            # 淺色帶約 25%（不超過 35%）
        ev = b.vor(b.mapping(P, (1, 1, 2.5)), 8, 'F1', w=W)
        eye = b.math('MULTIPLY', b.lt(ev.outputs['Distance'], 0.12), b.gt(b.node('ShaderNodeSeparateColor', {'Color': ev.outputs['Color']}).outputs[0], 0.7))
        nrm = b.bump(light, 0.012); nrm = b.bump(eye, 0.010, nrm)
        dark = b.mix(b.noise(P, 1.0, 2, w=W).outputs['Fac'], hexlin('#232325'), hexlin('#2F2F32'))
        lc = b.mix(b.noise(P, 2.0, 2, w=W).outputs['Fac'], hexlin('#4F4D49'), hexlin('#625F59'))
        col = b.mix(b.math('MAXIMUM', light, eye), dark, lc)
        qv = b.math('MULTIPLY', b.mr(b.vor(b.mapping(P, (1, 1, 5)), 1.6, 'DISTANCE_TO_EDGE', w=W).outputs['Distance'], 0.0, 0.006, 1.0, 0.0), b.gt(b.noise(P, 0.9, 2, w=W).outputs['Fac'], 0.62))
        col = b.mix(qv, col, hexlin('#6A6862')); nrm = b.bump(qv, 0.002, nrm)
        rough = b.math('ADD', 0.55, b.math('MULTIPLY', b.noise(P, 5, 3).outputs['Fac'], 0.15))
        return dict(col=col, rough=rough, nrm=nrm, rind='#4A4640', k=0.4, crack='fol', fresh_r=0.6)
    if t == 'AMP':
        PA = b.mapping(P, (1, 1, 0.12))
        r1 = b.noise(PA, 2.5, 4, w=W, ntype='RIDGED_MULTIFRACTAL', offset=1.0, gain=2.0).outputs['Fac']
        r2 = b.noise(PA, 6, 5, rough=0.6, w=b.math('ADD', W, 3.0)).outputs['Fac']
        gv = b.vor(P, 30, 'F1', w=W)
        gar = b.math('MULTIPLY', b.lt(gv.outputs['Distance'], 0.1), b.gt(b.node('ShaderNodeSeparateColor', {'Color': gv.outputs['Color']}).outputs[0], 0.75))
        nrm = b.bump(b.mr(r1, 0.0, 2.0, 0.0, 1.0), 0.020); nrm = b.bump(r2, 0.008, nrm); nrm = b.bump(gar, 0.004, nrm)
        col = b.mix(b.noise(PA, 1.5, 3, w=W).outputs['Fac'], hexlin('#1E2421'), hexlin('#2C3430'))
        col = b.mix(gar, col, hexlin('#3A2224'))
        rough = b.math('ADD', 0.38, b.math('MULTIPLY', r2, 0.12))
        return dict(col=col, rough=rough, nrm=nrm, rind='#3A3A32', k=0.3, crack='fine', fresh_r=0.42)
    if t == 'SRP':
        sc_ = b.mr(b.vor(b.mapping(P, (1, 1, 3)), 4, 'DISTANCE_TO_EDGE', w=W).outputs['Distance'], 0.0, 0.03, 1.0, 0.0)
        stp = b.wave(P, 4.5, 'BANDS', 'X', 'SAW', 2.0)
        warp = b.vmath('ADD', P, b.vmath('SCALE', b.noise(P, 2, 2, w=W).outputs['Color'], scale=0.15))
        vn = b.mr(b.vor(warp, 6, 'DISTANCE_TO_EDGE', w=b.math('ADD', W, 5.0)).outputs['Distance'], 0.0, 0.012, 1.0, 0.0)
        stri = b.noise(b.mapping(P, (0.08, 1, 1)), 12, 4, w=W).outputs['Fac']
        nrm = b.bump(sc_, 0.010, invert=True); nrm = b.bump(stp, 0.006, nrm); nrm = b.bump(vn, 0.002, nrm); nrm = b.bump(stri, 0.004, nrm)
        col = b.mix(b.noise(P, 1.2, 2, w=W).outputs['Fac'], hexlin('#1B2520'), hexlin('#2B3B32'))
        col = b.mix(vn, col, hexlin('#475E4E'))
        rough = b.math('ADD', 0.25, b.math('MULTIPLY', stri, 0.15))
        return dict(col=col, rough=rough, nrm=nrm, rind='#3E4A40', k=0.2, crack=None, fresh_r=0.15)
    raise ValueError(t)

VEIN_COL = (0.42, 0.28, 0.09, 1)   # v6：暗金、細（不要蓋過岩石紋路）
VEIN_EMIT = 0.6
def add_veins(b, bsdf, col, rough, nrm):
    """RG_Veins：金紋（物件座標，可以跨岩塊連續）＋流動亮帶；v6 調暗、調細"""
    geo = b.node('ShaderNodeNewGeometry')
    tc = b.node('ShaderNodeTexCoord'); obj = tc.outputs['Object']
    wn = b.noise(obj, 0.45, 3)
    wv = b.vmath('ADD', obj, b.vmath('SCALE', b.vmath('SUBTRACT', wn.outputs['Color'], (0.5, 0.5, 0.5)), scale=1.6))
    def vl(scale, width):
        v = b.vor(wv, scale, 'DISTANCE_TO_EDGE'); return b.mr(v.outputs['Distance'], 0.0, width, 1.0, 0.0)
    l1 = vl(0.85, 0.011); l2 = vl(2.3, 0.013)
    m1 = b.mr(b.noise(obj, 0.28, 1).outputs['Fac'], 0.5 - 0.25 * 0.25, 0.5 - 0.25 * 0.25 + 0.03, 0.0, 1.0)
    m2 = b.mr(b.noise(obj, 0.5, 1).outputs['Fac'], 0.6 - 0.025, 0.63 - 0.025, 0.0, 1.0)
    veins = b.math('MAXIMUM', b.math('MULTIPLY', l1, m1), b.math('MULTIPLY', b.math('MULTIPLY', l2, m2), 0.6))
    dv = b.node('ShaderNodeVectorMath', {0: geo.outputs['Position'], 1: HEART}, operation='DISTANCE')
    phase = b.math('ADD', b.math('DIVIDE', dv.outputs['Value'], FLOW_WAVE), b.math('MULTIPLY', b.noise(obj, 0.6, 1).outputs['Fac'], 0.35))
    tn = b.node('ShaderNodeValue'); tn.label = 'flow_time'
    fc = tn.outputs[0].driver_add('default_value'); fc.driver.expression = 'frame / %g' % FLOW_FPS
    p = b.math('FRACT', b.math('SUBTRACT', phase, tn.outputs[0]))
    band = b.math('MULTIPLY', b.mr(p, 0.0, 0.12, 0.0, 1.0), b.mr(p, 0.12, 0.38, 1.0, 0.0))
    flow = b.math('ADD', 0.2, b.math('MULTIPLY', band, 3.0))
    col = b.mix(veins, col, VEIN_COL)
    b.L.new(col, bsdf.inputs['Base Color'])
    b.L.new(b.mr(veins, 0.0, 1.0, rough, 0.35), bsdf.inputs['Roughness'])
    b.L.new(b.math('MULTIPLY', veins, 0.8), bsdf.inputs['Metallic'])
    bsdf.inputs['Emission Color'].default_value = (*GOLD, 1)
    b.L.new(b.math('MULTIPLY', b.math('MULTIPLY', veins, VEIN_EMIT), flow), bsdf.inputs['Emission Strength'])
    nrm = b.bump(veins, 0.02, nrm, invert=True, strength=0.6)
    b.L.new(nrm, bsdf.inputs['Normal'])

def rock_mat(t, veins=True, name=None):
    """rg_rk_<t>：岩種紋路 → 風化／髒污／裂隙（RK_Wear）→ 金紋。veins=False＝烘混岩圖集用（不含金紋）"""
    name = name or ('rg_rk_' + t)
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear(); b = NB(nt)
    out = b.node('ShaderNodeOutputMaterial'); bsdf = b.node('ShaderNodeBsdfPrincipled'); b.L.new(bsdf.outputs[0], out.inputs[0])
    P = b.attr('rk_P').outputs['Vector']; seed = b.attr('rk_seed').outputs['Fac']; fresh = b.attr('rk_fresh').outputs['Fac']; R = b.math('MAXIMUM', b.attr('rk_R').outputs['Fac'], 0.2)
    W = b.math('MULTIPLY', seed, 100.0)
    L_ = rk_layers(b, t, P, W, seed, fresh, R)
    col, rough, nrm = L_['col'], L_['rough'], L_['nrm']
    geo = b.node('ShaderNodeNewGeometry')
    bev = b.node('ShaderNodeBevel', {'Radius': 0.04}); bev.samples = 8
    edge = b.mr(b.math('SUBTRACT', 1.0, b.vmath('DOT_PRODUCT', bev.outputs['Normal'], geo.outputs['Normal'])), 0.02, 0.15, 0.0, 1.0)
    edge = b.math('MULTIPLY', edge, b.math('SUBTRACT', 1.0, b.math('MULTIPLY', fresh, 0.8)))
    col = b.mix(b.math('MULTIPLY', edge, L_['k']), col, hexlin(L_['rind']))
    if 'rind_rough' in L_: rough = b.mr(b.math('MULTIPLY', edge, L_['k']), 0.0, 1.0, rough, L_['rind_rough'])
    else: rough = b.math('ADD', rough, b.math('MULTIPLY', edge, 0.15))
    ao = b.node('ShaderNodeAmbientOcclusion', {'Distance': 0.25}, only_local=True)
    dirt = b.mr(ao.outputs['AO'], 0.6, 0.4, 0.0, 1.0)
    col = b.mix(dirt, col, b.mix(1.0, col, (0.7, 0.7, 0.7, 1), 'MULTIPLY'))
    rough = b.math('ADD', rough, b.math('MULTIPLY', dirt, 0.1))
    if L_['crack'] in ('vor', 'fine'):
        warp = b.vmath('ADD', P, b.vmath('SCALE', b.vmath('SUBTRACT', b.noise(P, 2.0, 2, w=b.math('ADD', W, 31.0)).outputs['Color'], (0.5, 0.5, 0.5)), scale=0.3))
        cv = b.vor(warp, 3.8, 'DISTANCE_TO_EDGE', w=b.math('MULTIPLY', seed, 10.0))
        crack = b.mr(cv.outputs['Distance'], 0.0, 0.008 if L_['crack'] == 'vor' else 0.005, 1.0, 0.0)
        crack = b.math('MULTIPLY', crack, b.gt(b.noise(P, 0.8, 2, w=b.math('ADD', W, 13.0)).outputs['Fac'], 0.55))
    elif L_['crack'] == 'fol':
        crack = b.math('MULTIPLY', b.mr(b.wave(P, 1.5, 'BANDS', 'Z', 'SIN', 1.0), 0.975, 1.0, 0.0, 1.0), b.gt(b.noise(P, 0.8, 2, w=b.math('ADD', W, 13.0)).outputs['Fac'], 0.5))
    else: crack = None
    if crack is not None:
        nrm = b.bump(crack, 0.015, nrm, invert=True)
        col = b.mix(crack, col, b.mix(1.0, col, (0.5, 0.5, 0.5, 1), 'MULTIPLY'))
    col = b.mix(fresh, col, b.mix(1.0, col, (0.95, 0.95, 0.95, 1), 'MULTIPLY'))
    rough = b.mr(fresh, 0.0, 1.0, rough, L_['fresh_r'])
    if t == 'OBS': bsdf.inputs['IOR'].default_value = 1.49
    if veins: add_veins(b, bsdf, col, rough, nrm)
    else:
        b.L.new(col, bsdf.inputs['Base Color']); b.L.new(rough, bsdf.inputs['Roughness']); b.L.new(nrm, bsdf.inputs['Normal'])
    return m

RK_MAT = {t: rock_mat(t) for t in TYPES}
ATLAS_MAT = None   # build 前由主腳本設定（圖集要先烘好）

# ================= v6：混岩圖集（8 岩種 × 側面／頂面 = 16 格，4×4）=================
ATLAS_DIR = os.path.join(PREV, 'atlas')
TILE_M = 4.4          # 一格代表 4.4 m × 4.4 m 的岩面（母岩 rk_P 半徑最大約 2.2 m，整塊放得進一格）
ATLAS_TILE = 512      # 預覽用每格 512（圖集 2048²）；遊戲版建議每格 256（圖集 1024²）
def tile_index(t, top): return TYPES.index(t) * 2 + (1 if top else 0)
def tile_rect(idx): return (idx % 4) / 4.0, (idx // 4) / 4.0      # 左下角 (u0, v0)，每格 0.25

def bake_atlas(tile=ATLAS_TILE, samples=16):
    """在 Cycles 裡把 8 種岩石（不含金紋）各烘一張「側面」一張「頂面」：顏色、法線（切線空間）、粗糙度 → 拼成 4×4 圖集存檔"""
    import numpy as np
    os.makedirs(ATLAS_DIR, exist_ok=True)
    sc_ = bpy.context.scene; old_engine = sc_.render.engine
    sc_.render.engine = 'CYCLES'; sc_.cycles.samples = samples
    sc_.render.bake.use_selected_to_active = False; sc_.render.bake.margin = 4
    N = tile * 4; big = {k: np.zeros((N, N, 4), dtype=np.float32) for k in ('col', 'nor', 'rgh')}
    for t in TYPES:
        bm_ = rock_mat(t, veins=False, name='rg_rkbake_' + t)
        for top in (False, True):
            # 一格平面：rk_P＝平面上的座標（側面＝岩石座標 x-z，頂面＝x-y），rk_seed 固定
            me = bpy.data.meshes.new('atlas_tile'); bmx = bmesh.new()
            n = 48; h = TILE_M / 2; vs = []
            for j in range(n + 1):
                for i in range(n + 1):
                    x = -h + TILE_M * i / n; y = -h + TILE_M * j / n
                    vs.append(bmx.verts.new((x, 0, y) if not top else (x, y, 0)))
            for j in range(n):
                for i in range(n):
                    a = j * (n + 1) + i; f = bmx.faces.new((vs[a], vs[a + 1], vs[a + n + 2], vs[a + n + 1]) if top else (vs[a], vs[a + n + 1], vs[a + n + 2], vs[a + 1]))
            uvl = bmx.loops.layers.uv.new('UVMap'); lp = bmx.verts.layers.float_vector.new('rk_P'); ls = bmx.verts.layers.float.new('rk_seed'); lr = bmx.verts.layers.float.new('rk_R')
            bmx.faces.layers.float.new('rk_fresh')
            for v in bmx.verts: v[lp] = v.co.copy(); v[ls] = 0.37 + 0.1 * TYPES.index(t); v[lr] = 1.6
            for f in bmx.faces:
                for l in f.loops:
                    co = l.vert.co; l[uvl].uv = ((co.x + h) / TILE_M, ((co.y if top else co.z) + h) / TILE_M)
            bmx.to_mesh(me); bmx.free()
            o = bpy.data.objects.new('atlas_tile', me); link(o); o.location = (200, 0, 0)
            for p in me.polygons: p.use_smooth = False
            o.data.materials.append(bm_)
            nt = bm_.node_tree; tn = nt.nodes.new('ShaderNodeTexImage'); nt.nodes.active = tn
            for k, typ in (('col', 'DIFFUSE'), ('nor', 'NORMAL'), ('rgh', 'ROUGHNESS')):
                im = bpy.data.images.new('atlas_tmp', tile, tile, alpha=False, float_buffer=False)
                im.colorspace_settings.name = 'sRGB' if k == 'col' else 'Non-Color'; tn.image = im
                bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); bpy.context.view_layer.objects.active = o
                kw = dict(type=typ)
                if typ == 'DIFFUSE': kw['pass_filter'] = {'COLOR'}
                bpy.ops.object.bake(**kw)
                px = np.array(im.pixels[:], dtype=np.float32).reshape(tile, tile, 4)
                idx = tile_index(t, top); u0, v0 = tile_rect(idx); X0 = int(u0 * N); Y0 = int(v0 * N)
                big[k][Y0:Y0 + tile, X0:X0 + tile] = px
                bpy.data.images.remove(im)
            nt.nodes.remove(tn); bpy.data.objects.remove(o, do_unlink=True); bpy.data.meshes.remove(me)
    paths = {}
    for k in big:
        im = bpy.data.images.new('rg_atlas_' + k, N, N, alpha=False, float_buffer=False)
        im.colorspace_settings.name = 'sRGB' if k == 'col' else 'Non-Color'
        im.pixels[:] = big[k].ravel(); p = os.path.join(ATLAS_DIR, 'rock_atlas_%s.png' % k); im.filepath_raw = p; im.file_format = 'PNG'; im.save(); paths[k] = p
        bpy.data.images.remove(im)
    sc_.render.engine = old_engine
    return paths

def atlas_mat():
    """預覽／遊戲用的單一材質：混岩圖集（UVAtlas）＋金紋（程序、物件座標）"""
    m = bpy.data.materials.get('rg_atlas') or bpy.data.materials.new('rg_atlas'); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear(); b = NB(nt)
    out = b.node('ShaderNodeOutputMaterial'); bsdf = b.node('ShaderNodeBsdfPrincipled'); b.L.new(bsdf.outputs[0], out.inputs[0])
    uv = b.node('ShaderNodeUVMap', uv_map='UVAtlas').outputs['UV']
    def img(k, cs):
        p = os.path.join(ATLAS_DIR, 'rock_atlas_%s.png' % k)
        im = bpy.data.images.load(p, check_existing=True); im.reload(); im.colorspace_settings.name = cs
        n = b.node('ShaderNodeTexImage', {'Vector': uv}); n.image = im; n.interpolation = 'Linear'; n.extension = 'EXTEND'; return n
    col = img('col', 'sRGB').outputs['Color']
    rgh = b.node('ShaderNodeSeparateColor', {'Color': img('rgh', 'Non-Color').outputs['Color']}).outputs[0]
    nm = b.node('ShaderNodeNormalMap', {'Color': img('nor', 'Non-Color').outputs['Color']}, uv_map='UVAtlas').outputs['Normal']
    add_veins(b, bsdf, col, rgh, nm)
    return m

def atlas_uv_bm(bm, t, M, c, seed):
    """每個面依「岩石座標框」裡的主軸方向做方塊投影：法線接近 ±Z → 頂面格，其他 → 側面格；每塊用 seed 錯開取樣位置"""
    Minv = M.inverted(); uvl = bm.loops.layers.uv.get('UVAtlas') or bm.loops.layers.uv.new('UVAtlas')
    rs = random.Random(int(seed * 1e6)); ou, ov = rs.uniform(-0.18, 0.18), rs.uniform(-0.18, 0.18)
    m = 0.012
    for f in bm.faces:
        nl = Minv @ f.normal; ax = max(range(3), key=lambda i: abs(nl[i]))
        top = ax == 2; idx = tile_index(t, top); u0, v0 = tile_rect(idx)
        for l in f.loops:
            p = Minv @ (l.vert.co - c)
            a, b_ = (p.x, p.y) if top else ((p.y, p.z) if ax == 0 else (p.x, p.z))
            u = min(max(a / TILE_M + 0.5 + ou, m), 1 - m); v = min(max(b_ / TILE_M + 0.5 + ov, m), 1 - m)
            l[uvl].uv = (u0 + u * 0.25, v0 + v * 0.25)


# ================= 指派岩種（ROCK_SPEC 2.2）=================
SHAPE_W = {
    'shard': {'OBS': 5, 'BASV': 2, 'AMP': 1},
    'round': {'GAB': 4, 'BASV': 4, 'SRP': 3},
    'block': {'GAB': 4, 'GNS': 3, 'BASC': 2, 'SLT': 1, 'BASV': 1},
    'wedge': {'GNS': 3, 'AMP': 3, 'SRP': 2, 'GAB': 1, 'BASC': 1, 'OBS': 1, 'SLT': 1},
    'bar': {'BASC': 5, 'AMP': 3, 'GNS': 1},
    'slab': {'SLT': 8, 'GNS': 2},
    'crystal': {'BASC': 5, 'OBS': 3, 'AMP': 1},
}
PART_W = {
    'head': {'OBS': 3, 'BASC': 2, 'GAB': 2, 'SLT': 1, 'BASV': 1},
    'torso': {'GAB': 4, 'SLT': 3, 'GNS': 2, 'AMP': 1, 'BASV': 1},
    'pelvis': {'GAB': 4, 'SRP': 2, 'BASC': 1, 'GNS': 1},
    'upperarm': {'GNS': 3, 'AMP': 2, 'OBS': 1, 'BASV': 1, 'SLT': 1},
    'forearm': {'AMP': 3, 'GNS': 2, 'BASC': 2, 'OBS': 1},
    'hand': {'BASC': 2, 'AMP': 2, 'GAB': 2, 'OBS': 1},
    'thigh': {'GAB': 3, 'BASC': 3, 'GNS': 1},
    'shin': {'BASC': 4, 'GAB': 2, 'BASV': 1},
}
EPS = 0.15
BIAS = {}
OFF = {t: Vector((17.3 * i, -9.1 * i, 4.7 * i)) for i, t in enumerate(TYPES)}
JOINTS = []   # 放大／前傾前的座標（跟岩塊中心 c 同一座標系）
for k in ('upperarm_L', 'forearm_L', 'hand_L', 'thigh_L', 'shin_L'):
    v = Vector(J0[k]); JOINTS += [v, Vector((-v.x, v.y, v.z))]
JOINTS += [Vector(J0['head']), Vector(J0['torso'])]
PCENTER = {'torso': (0, 0.3, 7.5), 'pelvis': (0, 0.15, 4.1), 'head': (0, -0.9, 10.5), 'upperarm': (3.6, 0.2, 8.6), 'forearm': (4.2, -0.2, 5.0),
           'hand': tuple(hand_pt(1.3, 0, 0)), 'thigh': (1.65, 0.1, 3.1), 'shin': (1.8, 0, 1.2)}
def min_dist_to_joint(c): return min((c - j).length for j in JOINTS)
def pick_rock(part, kind, c, n_up, rs, gshift):
    w = {}
    for t in TYPES:
        x = (PART_W[part].get(t, 0) + EPS) * (SHAPE_W[kind].get(t, 0) + EPS)
        x *= math.exp(1.2 * mnoise.noise(Vector(c) * 0.4 + OFF[t] + gshift))
        if t in ('OBS', 'BASV') and c.z > 9.0 and n_up > 0.3: x *= 3
        md = min_dist_to_joint(c)
        if t == 'SRP' and md < 0.8: x *= 6
        if t == 'SRP' and md > 1.6: x *= 0.1
        if t == 'OBS' and part in ('pelvis', 'thigh', 'shin'): x *= 0.05      # 玻璃不承重
        w[t] = x * BIAS.get(t, 1.0)
    return rs.choices(TYPES, weights=[w[t] for t in TYPES])[0]

def spec_weight(sp):   # 表面積近似（比例統計用）
    a, b_, c_ = sp['radii']; return a * b_ + b_ * c_ + c_ * a

def assign_types(specs, max_try=20, base_seed=1):
    """照 ROCK_SPEC 2.3 檢查；不合格換 seed 重抽，最多 20 次，取最好的那次"""
    best = None; BIAS.clear(); BIAS.update({t: 1.0 for t in TYPES})
    for k in range(max_try):
        seed = base_seed + k; rs = random.Random(seed); gshift = Vector((seed * 3.1, seed * 1.7, seed * 2.3))
        for sp in specs:
            if sp.get('fixed'): sp['type'] = sp['fixed']; continue
            part = sp['part']; pc = Vector(PCENTER[part]); pc.x *= sp['s'] if part in LIMB else 1
            d = (sp['c'] - pc); n_up = d.normalized().z if d.length > 1e-6 else 0
            sp['type'] = pick_rock(part, sp['kind'], sp['c'], n_up, rs, gshift)
        fix_groups(specs, random.Random(seed * 31))
        st = stats(specs)
        for t in TYPES:   # 全身比例校正：偏離目標的岩種下一輪權重自動調（ROCK_SPEC 只說換 seed 重抽；這是額外加的，見 METHOD）
            BIAS[t] *= (TARGET[t] / max(st['pct'][t], 0.5)) ** 0.6
        score = sum(max(0, abs(st['pct'][t] - TARGET[t]) - 4) for t in TYPES) + 10 * len(st['fail'])
        if best is None or score < best[0]: best = (score, seed, [sp['type'] for sp in specs], st)
        if score == 0: break
    for sp, t in zip(specs, best[2]): sp['type'] = t
    return best[1], stats(specs), k + 1

def group_key(sp):
    return pname(sp['part'], sp['s']) + ('' if sp['part'] in LIMB else ('_L' if sp['c'].x >= 0 else '_R'))

def fix_groups(specs, rs):
    """小部位（例如右半個頭只有兩三塊）抽籤容易只有一種：把最多的那種改抽成第二相容的岩種，直到 ≥2 種且最大 ≤70%"""
    groups = {}
    for sp in specs: groups.setdefault(group_key(sp), []).append(sp)
    for k_, lst in groups.items():
        for _ in range(20):
            tw = sum(spec_weight(sp) for sp in lst); cnt = {}
            for sp in lst: cnt[sp['type']] = cnt.get(sp['type'], 0) + spec_weight(sp)
            top = max(cnt, key=cnt.get)
            if len(cnt) >= 2 and cnt[top] / tw <= 0.7: break
            cand = [sp for sp in lst if sp['type'] == top and not sp.get('fixed')]
            if not cand: break
            sp = min(cand, key=spec_weight)
            w = {t: (PART_W[sp['part']].get(t, 0) + EPS) * (SHAPE_W[sp['kind']].get(t, 0) + EPS) for t in TYPES if t != top}
            if sp['part'] in ('pelvis', 'thigh', 'shin'): w['OBS'] *= 0.05
            sp['type'] = rs.choices(list(w), weights=list(w.values()))[0]

def stats(specs):
    tot = sum(spec_weight(sp) for sp in specs); pct = {t: 100 * sum(spec_weight(sp) for sp in specs if sp['type'] == t) / tot for t in TYPES}
    fail = []
    if pct['OBS'] > 12: fail.append('OBS>12%')
    per = {}
    for sp in specs: per.setdefault(group_key(sp), []).append(sp)
    perpart = {}
    for k_, lst in per.items():
        tw = sum(spec_weight(sp) for sp in lst); cnt = {}
        for sp in lst: cnt[sp['type']] = cnt.get(sp['type'], 0) + spec_weight(sp)
        mx = max(cnt.values()) / tw; perpart[k_] = (len(cnt), round(100 * mx))
        if len(cnt) < 2 or mx > 0.7: fail.append('%s(%d種,最大%d%%)' % (k_, len(cnt), 100 * mx))
    front = {sp['type'] for sp in specs if sp['c'].y < 0}
    if len(front) < 6: fail.append('正面只有%d種' % len(front))
    for t in TYPES:
        if abs(pct[t] - TARGET[t]) > 4: fail.append('%s %.1f%%' % (t, pct[t]))
    return dict(pct=pct, fail=fail, perpart=perpart, front=len(front))

# ================= 岩石座標框 M（ROCK_SPEC 0.1）=================
FOL = {'torso': Vector((0, 1, 0)), 'pelvis': Vector((0, 1, 0)), 'head': Vector((0, 1, 0))}
def frame_for(t, part, s, c, rs):
    """回傳 3x3（欄＝X,Y,Z）；變質岩 Z 跟區域葉理 ±20°；柱狀玄武岩／角閃岩 Z＝肢段長軸"""
    def jit(v, deg):
        q = Euler([math.radians(rs.uniform(-deg, deg)) for _ in range(3)]).to_matrix(); return (q @ v).normalized()
    def frame_z(z, xhint=None):
        z = z.normalized(); x = (xhint - z * xhint.dot(z)) if xhint is not None else z.orthogonal()
        if x.length < 1e-4: x = z.orthogonal()
        x.normalize(); x = Matrix.Rotation(rs.uniform(-math.pi, math.pi) if xhint is None else 0, 3, z) @ x
        y = z.cross(x); return Matrix((x, y, z)).transposed()
    limb_axis = Vector((0, 0, 1))
    fol = FOL.get(part, Vector((s, 0, 0)))
    if t == 'BASC': return frame_z(jit(limb_axis, 10))
    if t in ('SLT', 'GNS'): return frame_z(jit(fol, 20))
    if t == 'AMP': return frame_z(jit(limb_axis, 20))
    if t == 'SRP':
        jn = min(JOINTS, key=lambda j: (c - j).length); r = (c - jn)
        z = r.normalized() if r.length > 1e-3 else Vector((0, 0, 1))
        sgn = 1 if (int(abs(jn.x) * 10 + jn.z * 10) % 2) else -1
        return frame_z(jit(z, 10), Vector((0, sgn, 0)))       # X（滑動方向）＝同一關節共用的 ±Y
    return Euler([rs.uniform(-math.pi, math.pi) for _ in range(3)]).to_matrix()

# ================= 拆四塊（ROCK_SPEC 4）=================
CUT = {   # gap(m) 範圍, slip 範圍, rot 度, bevel 係數
    'BASC': ((0.015, 0.025), (0.0, 0.03), (2, 6), 0.01), 'BASV': ((0.03, 0.05), (0.02, 0.06), (5, 12), 0.03),
    'OBS': ((0.005, 0.01), (0.0, 0.0), (3, 8), 0.003), 'GAB': ((0.02, 0.04), (0.0, 0.02), (0, 3), 0.05),
    'SLT': ((0.008, 0.015), (0.03, 0.08), (0, 2), 0.008), 'GNS': ((0.015, 0.03), (0.01, 0.04), (0, 4), 0.015),
    'AMP': ((0.015, 0.025), (0.01, 0.03), (0, 4), 0.012), 'SRP': ((0.005, 0.01), (0.05, 0.12), (0, 3), 0.01),
}
def bm_hull(points):
    bm = bmesh.new()
    for p in points: bm.verts.new(p)
    bmesh.ops.convex_hull(bm, input=bm.verts)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    return bm

def cut_planes(t, M, c, size, ext, rs):
    """依岩種回傳三個切面 (點, 法線)；ext＝沿 M 三軸的半長"""
    X, Y, Z = M.col[0].normalized(), M.col[1].normalized(), M.col[2].normalized()
    def tilt(n, deg): return (Euler([math.radians(rs.uniform(-deg, deg)) for _ in range(3)]).to_matrix() @ n).normalized()
    if t == 'BASC':
        L = ext[2] * 2; zs = sorted([-0.27, 0.0, 0.27]); zs = [z * L + rs.uniform(-0.04, 0.04) * L for z in zs]
        return [(c + Z * z, tilt(Z, 8)) for z in zs]
    if t == 'AMP':
        L = ext[2] * 2
        return [(c + Z * (-0.22 * L + rs.uniform(-0.05, 0.05) * L), tilt(Z, 8)), (c + Z * (0.16 * L), tilt(Z, 8)), (c + X * rs.uniform(-0.1, 0.1) * ext[0], tilt(X, 8))]
    if t == 'SLT':
        T = ext[2] * 2; ang = math.radians(rs.uniform(60, 90)); n3 = (Matrix.Rotation(ang, 3, X) @ Z).normalized()
        return [(c - Z * T / 6, tilt(Z, 3)), (c + Z * T / 6, tilt(Z, 3)), (c + X * rs.uniform(-0.2, 0.2) * ext[0], n3)]
    if t == 'GNS':
        a = math.radians(rs.uniform(70, 90)); n2 = X; n3 = (Matrix.Rotation(a, 3, Z) @ X).normalized()
        return [(c + Z * rs.uniform(-0.1, 0.1) * ext[2], tilt(Z, 10)), (c + n2 * rs.uniform(-0.15, 0.15) * ext[0], tilt(n2, 6)), (c + n3 * rs.uniform(-0.15, 0.15) * ext[1], tilt(n3, 6))]
    if t == 'GAB':
        ax = sorted(range(3), key=lambda i: -ext[i]); cols = (X, Y, Z)
        return [(c + cols[i] * rs.uniform(-0.1, 0.1) * size, tilt(cols[i], 15)) for i in ax]
    if t == 'SRP':
        out = []
        for i in range(3):
            az = i * 2 * math.pi / 3 + rs.uniform(-0.2, 0.2); tl = math.radians(rs.uniform(15, 35))
            axis = (X * math.cos(az) + Y * math.sin(az)).normalized(); n = (Matrix.Rotation(tl, 3, axis) @ Z).normalized()
            out.append((c + n * rs.uniform(-0.15, 0.15) * size * 0.5, n))
        return out
    if t == 'OBS':   # 剝片：靠外緣的平面切（ROCK_SPEC 用球面切，這裡用平面近似，見 METHOD）
        out = []
        for i in range(3):
            n = Vector((rs.uniform(-1, 1), rs.uniform(-1, 1), rs.uniform(-1, 1))).normalized()
            out.append((c + n * rs.uniform(0.15, 0.3) * size * 0.5, n))
        return out
    # BASV：完全隨機
    return [(c + Vector([rs.uniform(-0.2, 0.2) * size for _ in range(3)]), Vector((rs.uniform(-1, 1), rs.uniform(-1, 1), rs.uniform(-1, 1))).normalized()) for _ in range(3)]

def split_bm(bm, co, no):
    out = []
    for keep_inner in (True, False):
        b2 = bm.copy()
        bmesh.ops.bisect_plane(b2, geom=b2.verts[:] + b2.edges[:] + b2.faces[:], dist=1e-5, plane_co=co, plane_no=no, clear_outer=keep_inner, clear_inner=not keep_inner)
        pts = [v.co.copy() for v in b2.verts]; b2.free()
        if len(pts) < 4: return None
        h = bm_hull(pts)
        if len(h.faces) < 4: h.free(); return None
        out.append(h)
    return out

def split4(points, t, M, rs, grounded=False):
    """凸岩塊沿地質面切成四塊（失敗就三塊）；回傳 [(bmesh, [切面...]), ...]、母岩中心、size"""
    mother = bm_hull(points); c = sum((v.co for v in mother.verts), Vector()) / len(mother.verts)
    Minv = M.inverted()
    loc = [Minv @ (v.co - c) for v in mother.verts]; ext = [max(abs(p[i]) for p in loc) for i in range(3)]
    size = 2 * max((v.co - c).length for v in mother.verts); V0 = abs(mother.calc_volume())
    MP = [v.co.copy() for v in mother.verts]
    pieces = [(mother, [])]
    for pi in range(3):
        done = False
        for attempt in range(24):   # 前 8 次照規格（每塊 ≥12%）；還不行就放寬到 4%，確保每塊都真的拆成四塊
            planes = cut_planes(t, M, c, size, ext, rs if attempt == 0 else random.Random(rs.random() * 1e6 + attempt))
            co, no = planes[pi] if attempt == 0 else planes[rs.randrange(3)]
            # v6：切點往一邊偏（10～40% 的厚度）→ 四塊大小不一（一塊大、幾塊小），大主岩保留份量
            hn = max(abs((q - c).dot(no)) for q in MP)
            co = co + no * rs.choice((-1, 1)) * rs.uniform(0.1, 0.4) * hn
            order = sorted(range(len(pieces)), key=lambda i: -abs(pieces[i][0].calc_volume()))
            for i in order:
                bmp, cuts = pieces[i]
                ds = [(v.co - co).dot(no) for v in bmp.verts]
                if min(ds) > -1e-3 or max(ds) < 1e-3: continue
                r = split_bm(bmp, co, no)
                if not r: continue
                if min(abs(h.calc_volume()) for h in r) < (0.12 if attempt < 8 else (0.04 if attempt < 16 else 0.015)) * V0:
                    for h in r: h.free()
                    break
                bmp.free(); pieces[i:i + 1] = [(r[0], cuts + [(co, no, -1)]), (r[1], cuts + [(co, no, 1)])]; done = True; break
            if done: break
        # 8 次都失敗 → 少拆一塊
    return pieces, c, size, V0

PIECE_SIZES = []   # v6：每塊（拆完、削角前）的尺寸＝最大直徑，統計用
USE_ATLAS = True   # v6：預覽也用「混岩圖集」單一材質（遊戲版本的樣子）；False＝直接用 8 個程序材質
def chip_bm(bm, rs, n, size):
    """v6：敲碎小切面——隨機方向的平面把凸角削掉（每刀深 3～12% size），保持凸多面體、硬邊"""
    for i in range(n):
        d = Vector((rs.uniform(-1, 1), rs.uniform(-1, 1), rs.uniform(-1, 1)))
        if d.length < 1e-3: continue
        d.normalize(); h = max(v.co.dot(d) for v in bm.verts); co = d * (h - size * rs.uniform(0.03, 0.12))
        V0 = abs(bm.calc_volume())
        b2 = bm.copy(); bmesh.ops.bisect_plane(b2, geom=b2.verts[:] + b2.edges[:] + b2.faces[:], dist=1e-5, plane_co=co, plane_no=d, clear_outer=True)
        pts = [v.co.copy() for v in b2.verts]; b2.free()
        if len(pts) < 4: continue
        h2 = bm_hull(pts)
        if len(h2.faces) < 4 or abs(h2.calc_volume()) < 0.8 * V0: h2.free(); continue
        bm.free(); bm = h2
    return bm

def realize_piece(name, bm, cuts, t, M, c, seed, R, rs, grounded, is_bottom):
    """v6：先敲小切面 → 寫 rk_P／rk_seed／rk_R／rk_fresh、混岩圖集 UV → 錯開（gap、slip、rot；小塊按比例縮小）→ 縮 0.985"""
    psize = 2 * max((v.co - sum((w.co for w in bm.verts), Vector()) / len(bm.verts)).length for v in bm.verts)
    bm = chip_bm(bm, rs, min(12, 3 + int(psize * 5)), psize)
    Minv = M.inverted()
    lp = bm.verts.layers.float_vector.new('rk_P'); ls = bm.verts.layers.float.new('rk_seed'); lr = bm.verts.layers.float.new('rk_R')
    lf = bm.faces.layers.float.new('rk_fresh')
    for v in bm.verts: v[lp] = Minv @ (v.co - c); v[ls] = seed; v[lr] = R
    for f in bm.faces:
        f[lf] = 1.0 if any(all(abs((v.co - co).dot(no)) < 1e-3 for v in f.verts) for co, no, _ in cuts) else 0.0
    atlas_uv_bm(bm, t, M, c, seed + 0.001 * len(bm.verts))
    gap_r, slip_r, rot_r, _ = CUT[t]
    ksz = min(1.0, max(psize, 0.05) / 1.2)   # 小碎石的縫和錯位按大小縮（不然 10 cm 的碎石會被推開 5 cm）
    gap_r = (gap_r[0] * ksz, gap_r[1] * ksz); slip_r = (slip_r[0] * ksz, slip_r[1] * ksz)
    cen = sum((v.co for v in bm.verts), Vector()) / len(bm.verts); mv = Vector()
    X = M.col[0].normalized()
    for k_, (co, no, side) in enumerate(cuts):
        mv += no * side * rs.uniform(*gap_r) / 2
        if side > 0:
            if t == 'SRP': sd = (X - no * X.dot(no)).normalized(); amt = rs.uniform(*slip_r)
            elif t == 'SLT': sd = (X - no * X.dot(no)).normalized(); amt = (0.03, 0.05, 0.08)[min(k_, 2)] * ksz
            else: sd = no.orthogonal().normalized(); sd = Matrix.Rotation(rs.uniform(0, 6.28), 3, no) @ sd; amt = rs.uniform(*slip_r)
            mv += sd * amt
    if grounded:
        mv.z = 0.0
        if is_bottom: mv = Vector()
    rot = math.radians(rs.uniform(*rot_r)) * (0 if (grounded and is_bottom) else 1)
    Rm = Matrix.Rotation(rot, 3, Vector((rs.uniform(-1, 1), rs.uniform(-1, 1), rs.uniform(-1, 1))).normalized())
    for v in bm.verts: v.co = cen + (Rm @ (v.co - cen)) * 0.985 + mv
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); link(o)
    for p in me.polygons: p.use_smooth = False
    set_mat(o, ATLAS_MAT if USE_ATLAS else RK_MAT[t]); o['rk_type'] = t; o['rk_size'] = psize; PIECE_SIZES.append(psize); return o

def set_rk_attrs(o, c, M, seed, R=1.0, t=None):
    """不拆的石塊（法陣石板、頭部面罩）也要有 rk_ 屬性"""
    me = o.data; Minv = M.inverted()
    a = me.attributes.new('rk_P', 'FLOAT_VECTOR', 'POINT'); s = me.attributes.new('rk_seed', 'FLOAT', 'POINT'); r = me.attributes.new('rk_R', 'FLOAT', 'POINT')
    f = me.attributes.new('rk_fresh', 'FLOAT', 'FACE')
    for i, v in enumerate(me.vertices): a.data[i].vector = Minv @ (v.co - c); s.data[i].value = seed; r.data[i].value = R
    if t:   # v6：混岩圖集 UV＋材質
        bm = bmesh.new(); bm.from_mesh(me); atlas_uv_bm(bm, t, M, c, seed); bm.to_mesh(me); bm.free()
        if USE_ATLAS: set_mat(o, ATLAS_MAT)
        o['rk_type'] = t
