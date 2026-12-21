# zombie_office_anim.py — 腐爛上班族：四級面數設定＋自己的動作（rune_zombie_build.py KIND='zombie_office' 讀這個檔）
# 軸：繞 X 正轉＝腿往後／手往下；繞 Y 正轉＝往角色左邊（+X）倒；繞 Z 正轉＝轉向左邊。走路 0～24 格循環、攻擊 20 格、亂揮 12 格循環（格數跟石化殭屍一樣，遊戲不用另外處理）
import math
BASE_TRIS = {"head": 170, "torso": 200, "hip": 50, "upper": 50, "lower": 90, "thigh": 70, "calf": 80}
CFGS = {
    'l': dict(source='proxy741', tk=0.5, acc_tris=400, rz=dict(seg=6, hair=6, teeth=0, cuff=0), smooth=False),
    'm': dict(source='proxy741', tk=1.0, acc_tris=700, rz=dict(seg=10, hair=16, teeth=3, cuff=1), smooth=False),
    'h': dict(source='male1591', tk=0, tris={'head': 640, 'lower': 380}, acc_tris=1200, rz=dict(seg=18, hair=80, teeth=5, cuff=1), smooth=True),
    'u': dict(source='male_generic', tk=0, tris={'head': 1500, 'torso': 1200, 'hip': 200, 'upper': 260, 'lower': 700, 'thigh': 380, 'calf': 420}, acc_tris=2200, rz=dict(seg=32, hair=230, teeth=7, cuff=1), smooth=True),
}
GROUND = ('walk', 'attack')
def tint(p, c, name):
    """高／極高：襯衫、褲子的髒污和血漬、皮膚的斑（頂點色依位置的雜訊）"""
    from mathutils import noise
    a = noise.noise(p * 8) + 0.5 * noise.noise(p * 21); lerp = lambda k, q: [x + (y - x) * k for x, y in zip(c, q)]
    if name == 'sm_haircap': return [x * (0.62 + 0.5 * noise.noise(type(p)((p.x * 70, p.y * 70, p.z * 9)))) for x in c]   # 髮絲感
    if name.startswith(('sm_tie', 'sm_knot')): return c
    if c[2] > c[0] * 1.2 and c[2] > 0.45:   # 襯衫
        k = max(0.0, min(1.0, (a - 0.12) * 3.5)); c = lerp(k * 0.6, (0.36, 0.32, 0.27)); b = noise.noise(p * 6 + p.yzx * 3); return [x + (y - x) * max(0.0, min(0.75, (b - 0.32) * 6)) for x, y in zip(c, (0.36, 0.10, 0.08))]
    if c[1] > c[0] * 1.1: k = max(0.0, min(1.0, (a - 0.1) * 3)); c = lerp(k * 0.55, (0.33, 0.24, 0.17))   # 皮膚
    return [x * (1 + 0.3 * a) for x in c]
def ss(x): x = max(0.0, min(1.0, x)); return x * x * (3 - 2 * x)
def keyseq(P, s):
    for (a, va), (b, vb) in zip(P, P[1:]):
        if s <= b: return va + (vb - va) * ss((s - a) / max(1e-9, b - a))
    return P[-1][1]
def pose_walk(f):
    """拖右腿：左腿跨大步，右腿幾乎打直、小幅度拖在後面；身體往右腿那邊垮再甩回來，頭慢半拍晃"""
    t = 2 * math.pi * f / 24; s, c = math.sin(t), math.cos(t)
    return {'pelvis': ((0.03, 0.10 * s, -0.16 * s), (0.03 * s, 0, 0)),
            'body': ((0.07 * math.sin(t - 0.5), -0.07 - 0.15 * math.sin(t + 0.5), 0.13 * s), None),
            'head': ((0.13 * math.sin(2 * t - 0.6), 0.24 * math.sin(t - 1.0), 0.12 * math.sin(t + 0.8)), None),
            'leg_l': ((-0.07 - 0.44 * s, 0, 0), None), 'shin_l': ((0.08 + 0.62 * max(0, c), 0, 0), None),
            'leg_r': ((0.16 + 0.24 * s, 0, -0.06), None), 'shin_r': ((0.10 + 0.08 * max(0, -c), 0, 0), None),
            'arm_l': ((0.14 * math.sin(t - 0.7), 0, 0.09 * c), None), 'fore_l': ((-0.10 + 0.14 * math.sin(t - 1.3), 0, 0), None),
            'arm_r': ((0.20 + 0.24 * math.sin(t + 2.2), 0, -0.05 * s), None), 'fore_r': ((-0.18 + 0.22 * math.sin(t + 1.4), 0, 0), None)}
def pose_attack(f):
    """左右手一前一後亂抓，身體往前撲"""
    s = f / 20; a = keyseq([(0, 0), (0.28, -0.8), (0.45, 0.4), (1, 0)], s); b = keyseq([(0, 0), (0.3, 0.05), (0.55, -0.95), (0.75, 0.35), (1, 0)], s)
    B = keyseq([(0, 0), (0.25, -0.08), (0.6, 0.3), (1, 0)], s); tw = keyseq([(0, 0), (0.42, -0.25), (0.75, 0.25), (1, 0)], s); st_ = keyseq([(0, 0), (0.45, 1), (0.75, 1), (1, 0)], s)
    return {'body': ((B, 0, tw), None), 'head': ((-0.6 * B, 0.2 * tw, -0.5 * tw), None), 'arm_l': ((a, 0, 0), None), 'fore_l': ((0.45 * min(0, a) - 0.05, 0, 0), None),
            'arm_r': ((b, 0, 0), None), 'fore_r': ((0.45 * min(0, b) - 0.05, 0, 0), None), 'leg_l': ((-0.34 * st_, 0, 0), None), 'shin_l': ((0.08 + 0.32 * st_, 0, 0), None), 'leg_r': ((0.2 * st_, 0, 0), None), 'shin_r': ((0.08, 0, 0), None)}
def pose_flail(f):
    """被炸飛：軟趴趴，四肢各甩各的"""
    t = 2 * math.pi * f / 12; S = math.sin
    return {'body': ((0.25 * S(t), 0.12 * S(t + 1), 0.2 * S(t + 2)), None), 'head': ((0.45 * S(t - 1), 0.35 * S(t + 0.5), 0), None),
            'arm_l': ((-0.5 + 1.0 * S(t), 0, 0.35 * S(t + 1)), None), 'arm_r': ((-0.3 + 1.0 * S(t + 2.4), 0, -0.35 * S(t)), None), 'fore_l': ((-0.45 + 0.4 * S(t - 1), 0, 0), None), 'fore_r': ((-0.45 + 0.4 * S(t + 1.2), 0, 0), None),
            'leg_l': ((-0.2 + 0.7 * S(t + 1), 0, 0.12), None), 'leg_r': ((0.7 * S(t + 3.6), 0, -0.12), None), 'shin_l': ((0.6 + 0.5 * S(t), 0, 0), None), 'shin_r': ((0.6 + 0.5 * S(t + 2.5), 0, 0), None)}
