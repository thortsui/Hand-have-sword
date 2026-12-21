# zombie_guard_anim.py — 盔甲亡靈衛兵：四級面數設定＋自己的動作（說明見 zombie_office_anim.py）
import math
BASE_TRIS = {"head": 130, "torso": 110, "hip": 50, "upper": 30, "lower": 90, "thigh": 50, "calf": 80}   # 被盔甲蓋住的部位少一點
CFGS = {
    'l': dict(source='proxy741', tk=0.5, acc_tris=500, rz=dict(seg=6, cape=3, crow=1, teeth=0, lite=1), smooth=False),
    'm': dict(source='proxy741', tk=0.95, acc_tris=900, rz=dict(seg=8, cape=5, crow=2, teeth=3, lite=0), smooth=False),
    'h': dict(source='male1591', tk=0, tris={'head': 420, 'torso': 260, 'hip': 90, 'upper': 60, 'lower': 380, 'thigh': 110, 'calf': 200}, acc_tris=2500, rz=dict(seg=13, cape=8, crow=3, teeth=5, lite=0), smooth=True),
    'u': dict(source='male_generic', tk=0, tris={'head': 1200, 'torso': 600, 'hip': 160, 'upper': 140, 'lower': 700, 'thigh': 240, 'calf': 420}, acc_tris=5000, rz=dict(seg=24, cape=16, crow=7, teeth=8, lite=0), smooth=True),
}
GROUND = ('walk', 'attack')
def tint(p, c, name):
    """高／極高：鏽斑和凹痕（頂點色依位置的雜訊；低／中是每面一色，靠色階就有斑駁感）"""
    from mathutils import noise, Vector
    a = noise.noise(p * 11) + 0.5 * noise.noise(p * 27); lerp = lambda k, q: [x + (y - x) * k for x, y in zip(c, q)]
    if name.startswith(('sm_cape', 'sm_tabard')): return [x * (1 + 0.55 * a) for x in c]
    if name == 'skin_head' or c[0] > c[2] * 1.3 and c[1] > 0.4: return [x * (1 + 0.35 * a) for x in c]
    k = max(0.0, min(1.0, (a - 0.02) * 4)); c = lerp(k * 0.62, (0.46, 0.25, 0.13)); d = noise.noise(p * 40 + Vector((9, 3, 5))); return [x * (0.65 if d < -0.3 else 1.0) for x in c]
def ss(x): x = max(0.0, min(1.0, x)); return x * x * (3 - 2 * x)
def keyseq(P, s):
    for (a, va), (b, vb) in zip(P, P[1:]):
        if s <= b: return va + (vb - va) * ss((s - a) / max(1e-9, b - a))
    return P[-1][1]
def pose_walk(f):
    """沉重跨步：抬腿慢、落地快（相位扭曲），整個上半身左右晃、肩膀跟著扭，手幾乎不擺；披風、戰裙慢半拍"""
    t0 = 2 * math.pi * f / 24; t = t0 + 0.28 * math.sin(2 * t0); s, c = math.sin(t), math.cos(t)
    return {'pelvis': ((0, 0.05 * c, 0.10 * s), (-0.045 * c, 0, 0)),
            'body': ((0.05 * math.cos(2 * t0 + 0.6), -0.17 * c, -0.20 * s), None), 'head': ((-0.04 * math.cos(2 * t0), 0.12 * c, 0.10 * s), None),
            'leg_l': ((-0.05 - 0.36 * s - 0.16 * max(0, c), 0, 0), None), 'shin_l': ((0.06 + 0.72 * max(0, c), 0, 0), None),
            'leg_r': ((-0.05 + 0.36 * s - 0.16 * max(0, -c), 0, 0), None), 'shin_r': ((0.06 + 0.72 * max(0, -c), 0, 0), None),
            'arm_l': ((0.10 + 0.13 * s, 0, 0), None), 'arm_r': ((0.10 - 0.13 * s, 0, 0), None), 'fore_l': ((0.05 * s, 0, 0), None), 'fore_r': ((-0.05 * s, 0, 0), None),
            'cape_u': ((0.05 + 0.05 * math.sin(2 * t0 - 0.8), 0.10 * math.cos(t0 - 0.7), 0), None), 'cape_l': ((0.08 + 0.09 * math.sin(2 * t0 - 1.8), 0.10 * math.cos(t0 - 1.5), 0), None),
            'tabard': ((-0.07 - 0.07 * math.cos(2 * t0 + 1.2), 0, 0.05 * s), None)}
def pose_attack(f):
    """右手高舉過頭、整個身體往下砸（一下重擊）"""
    s = f / 20; A = keyseq([(0, 0), (0.45, -1.25), (0.62, 0.55), (0.75, 0.5), (1, 0)], s); B = keyseq([(0, 0), (0.45, -0.16), (0.62, 0.34), (0.75, 0.32), (1, 0)], s); tw = keyseq([(0, 0), (0.45, -0.32), (0.62, 0.28), (1, 0)], s); st_ = keyseq([(0, 0), (0.55, 1), (0.8, 1), (1, 0)], s)
    return {'body': ((B, 0, tw), None), 'head': ((-0.5 * B, 0, -0.6 * tw), None), 'arm_r': ((A, 0, 0), None), 'fore_r': ((0.3 * min(0, A), 0, 0), None), 'arm_l': ((0.25 * st_, 0, 0), None), 'fore_l': ((-0.2 * st_, 0, 0), None),
            'leg_l': ((-0.36 * st_, 0, 0), None), 'shin_l': ((0.06 + 0.42 * st_, 0, 0), None), 'leg_r': ((0.18 * st_, 0, 0), None), 'shin_r': ((0.06 + 0.14 * st_, 0, 0), None),
            'cape_u': ((0.05 - 0.5 * min(0, B), 0, 0), None), 'cape_l': ((0.08 + 0.4 * max(0, B), 0, 0), None), 'tabard': ((-0.3 * st_ - 0.16, 0, 0), None)}
def pose_flail(f):
    """被炸飛：盔甲重，手腳張開僵硬地晃，披風大幅拍動"""
    t = 2 * math.pi * f / 12; S = math.sin
    return {'body': ((0.10 * S(t), 0, 0.10 * S(t + 1)), None), 'head': ((0.18 * S(t - 1), 0, 0), None), 'arm_l': ((-0.55 + 0.4 * S(t), 0, 0.35), None), 'arm_r': ((-0.55 - 0.4 * S(t), 0, -0.35), None),
            'fore_l': ((-0.2 + 0.2 * S(t + 1), 0, 0), None), 'fore_r': ((-0.2 - 0.2 * S(t + 1), 0, 0), None), 'leg_l': ((-0.15 + 0.35 * S(t), 0, 0.10), None), 'leg_r': ((-0.15 - 0.35 * S(t), 0, -0.10), None),
            'shin_l': ((0.45 + 0.25 * S(t + 1), 0, 0), None), 'shin_r': ((0.45 - 0.25 * S(t + 1), 0, 0), None),
            'cape_u': ((0.6 + 0.35 * S(t + 0.5), 0.1 * S(t), 0), None), 'cape_l': ((0.3 + 0.55 * S(t - 0.8), 0, 0), None), 'tabard': ((-0.6 + 0.35 * S(t + 1), 0, 0), None)}
